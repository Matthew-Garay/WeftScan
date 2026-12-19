"""Passive security checks run after the port sweep.

Each probe is small, read-only and bounded by a short timeout: it never
guesses a password and never changes a device. ``anonymous`` FTP is the
standard public login, SMB gets one negotiate request, UPnP is only asked
to list its mappings and web pages get one GET. A probe that fails for any
reason simply reports nothing. Offline rules read what the scan already has.
"""

from __future__ import annotations

import ftplib
import re
import socket
import struct
import threading
import urllib.parse
import urllib.request
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor
from typing import Callable, Iterable
from xml.etree import ElementTree

from .. import i18n
from ..core.models import Device, SecurityFinding, Severity
from .audit import _SEVERITY_WEIGHTS, WEAK_PROTOCOLS, inspect_tls

TIMEOUT = 3.0
USER_AGENT = "WeftScan security check"
TLS_PORTS = (443, 8443)
HTTP_PORTS = (80, 8080, 8000, 8081)
#: Mappings read from a router at most; a list longer than this is summarised.
MAX_MAPPINGS = 32

#: (pattern on banner/version, product label, version test, severity).
_OUTDATED: tuple[tuple[re.Pattern[str], Callable[[re.Match], tuple[str, bool]], Severity], ...] = (
    (re.compile(r"vsftpd\s*2\.3\.4", re.I),
     lambda m: ("vsFTPd 2.3.4", True), "high"),                 # the backdoored release
    (re.compile(r"OpenSSH[_-](\d+)\.(\d+)", re.I),
     lambda m: (f"OpenSSH {m[1]}.{m[2]}", (int(m[1]), int(m[2])) < (8, 0)), "medium"),
    (re.compile(r"dropbear[_-](\d{4})\.(\d+)", re.I),
     lambda m: (f"Dropbear {m[1]}.{m[2]}", int(m[1]) < 2020), "medium"),
    (re.compile(r"ProFTPD\s+(\d+)\.(\d+)\.(\d+)", re.I),
     lambda m: (f"ProFTPD {m[1]}.{m[2]}.{m[3]}",
                (int(m[1]), int(m[2]), int(m[3])) < (1, 3, 6)), "medium"),
    (re.compile(r"Apache/(\d+)\.(\d+)", re.I),
     lambda m: (f"Apache {m[1]}.{m[2]}", (int(m[1]), int(m[2])) < (2, 4)), "medium"),
    (re.compile(r"Microsoft-IIS/(\d+)\.(\d+)", re.I),
     lambda m: (f"IIS {m[1]}.{m[2]}", int(m[1]) < 8), "medium"),
)


def _finding(target: str, severity: Severity, key: str, **params: object) -> SecurityFinding:
    """A finding worded by the ``chk.*`` catalogue, English by default."""
    title_key, detail_key = f"{key}.title", f"{key}.detail"
    return SecurityFinding(severity, i18n.CATALOG[title_key].format(**params),
                           i18n.CATALOG[detail_key].format(**params), target,
                           title_key=title_key, detail_key=detail_key, params=params)


def _open(device: Device) -> set[int]:
    return {p.number for p in device.open_ports if p.is_open}


# --------------------------------------------------------------------------- #
# Offline rules
# --------------------------------------------------------------------------- #
def banner_findings(device: Device) -> list[SecurityFinding]:
    """Outdated server software, from the greeting each open port gave."""
    findings = []
    for port in device.open_ports:
        if not port.is_open:
            continue
        text = f"{port.banner} {port.version}"
        for pattern, describe, severity in _OUTDATED:
            match = pattern.search(text)
            if match:
                product, outdated = describe(match)
                if outdated:
                    findings.append(_finding(device.ip_address, severity, "chk.old_version",
                                             product=product, port=port.number))
                break
    return findings


def arp_findings(devices: Iterable[Device], gateway: str,
                 previous_gateway_mac: str) -> dict[str, list[SecurityFinding]]:
    """Signs of ARP trouble: the router's MAC changed, one MAC answers for several
    IPs (spoofing), or several MACs answer for one IP (a conflict)."""
    found: dict[str, list[SecurityFinding]] = defaultdict(list)
    by_mac: dict[str, list[str]] = defaultdict(list)
    for device in devices:
        mac = (device.mac_address or "").upper()
        if not mac:
            continue
        by_mac[mac].append(device.ip_address)
        if device.details.get("IP conflict"):
            found[device.ip_address].append(_finding(device.ip_address, "high", "chk.ip_conflict",
                                                     ip=device.ip_address,
                                                     macs=device.details["IP conflict"]))
        if (gateway and device.ip_address == gateway and previous_gateway_mac
                and mac != previous_gateway_mac.upper()):
            found[gateway].append(_finding(gateway, "high", "chk.gateway_mac",
                                           old=previous_gateway_mac.upper(), new=mac))
    for mac, ips in by_mac.items():
        if len(ips) > 1:
            for ip in ips:
                found[ip].append(_finding(ip, "medium", "chk.shared_mac", mac=mac,
                                          ips=", ".join(sorted(ips))))
    return dict(found)


# --------------------------------------------------------------------------- #
# Probes (each returns [] on any failure)
# --------------------------------------------------------------------------- #
def check_tls(ip: str, port: int, timeout: float = TIMEOUT) -> list[SecurityFinding]:
    report = inspect_tls(ip, port, timeout=timeout)
    if not report.supported:
        return []
    findings = []
    if report.protocol in WEAK_PROTOCOLS:
        findings.append(_finding(ip, "medium", "chk.tls_old", port=port, protocol=report.protocol))
    if report.days_remaining is not None and report.days_remaining < 0:
        findings.append(_finding(ip, "medium", "chk.tls_expired", port=port,
                                 days=-report.days_remaining))
    if report.issuer and report.issuer == report.subject:
        findings.append(_finding(ip, "low", "chk.tls_self_signed", port=port))
    return findings


_PASSWORD_FIELD = re.compile(r"<input[^>]+type\s*=\s*[\"']?password", re.I)


def check_http_login(ip: str, port: int, timeout: float = TIMEOUT) -> list[SecurityFinding]:
    """A password form served over plain HTTP (no redirect to HTTPS)."""
    request = urllib.request.Request(f"http://{ip}:{port}/", headers={"User-Agent": USER_AGENT})
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:  # noqa: S310
            final = response.geturl()
            body = response.read(65536).decode("utf-8", "replace")
    except Exception:  # noqa: BLE001 - a page we cannot read reports nothing
        return []
    if final.startswith("http://") and _PASSWORD_FIELD.search(body):
        return [_finding(ip, "medium", "chk.http_login", port=port)]
    return []


def check_ftp_anonymous(ip: str, port: int = 21, timeout: float = TIMEOUT) -> list[SecurityFinding]:
    ftp = ftplib.FTP(timeout=timeout)
    try:
        ftp.connect(ip, port)
        ftp.login()                                  # anonymous / anonymous@
    except Exception:  # noqa: BLE001 - refused, closed or slow: no finding
        return []
    finally:
        ftp.close()                                  # also when the login is refused
    return [_finding(ip, "high", "chk.ftp_anon", port=port)]


def _smb1_negotiate() -> bytes:
    dialects = b"\x02NT LM 0.12\x00"
    header = (b"\xffSMB\x72" + b"\x00" * 4 + b"\x18" + b"\x01\x28" + b"\x00" * 12
              + b"\x00\x00" + b"\xff\xfe" + b"\x00\x00" + b"\x00\x00")
    body = header + b"\x00" + struct.pack("<H", len(dialects)) + dialects
    return b"\x00" + len(body).to_bytes(3, "big") + body


def check_smb1(ip: str, port: int = 445, timeout: float = TIMEOUT) -> list[SecurityFinding]:
    """Does the host still accept the SMB1 dialect (the one WannaCry used)?"""
    try:
        with socket.create_connection((ip, port), timeout=timeout) as sock:
            sock.settimeout(timeout)
            sock.sendall(_smb1_negotiate())
            reply = sock.recv(1024)
    except OSError:
        return []
    # NBSS(4) + "\xffSMB" + command 0x72, status 0, then the chosen dialect index.
    if (len(reply) >= 39 and reply[4:9] == b"\xffSMB\x72" and reply[9:13] == b"\x00" * 4
            and reply[36] > 0 and struct.unpack("<H", reply[37:39])[0] != 0xFFFF):
        return [_finding(ip, "high", "chk.smb1", port=port)]
    return []


def _local(tag: str) -> str:
    return tag.rsplit("}", 1)[-1]


def check_upnp_mappings(ip: str, location: str, timeout: float = TIMEOUT) -> list[SecurityFinding]:
    """Ports the router opened to the internet on request of LAN devices (UPnP IGD)."""
    if not location.startswith("http://"):
        return []
    try:
        with urllib.request.urlopen(location, timeout=timeout) as response:  # noqa: S310
            root = ElementTree.fromstring(response.read(65536))
    except Exception:  # noqa: BLE001
        return []
    service = control = ""
    for element in root.iter():
        if _local(element.tag) != "service":
            continue
        values = {_local(child.tag): (child.text or "").strip() for child in element}
        if re.search(r"WAN(IP|PPP)Connection", values.get("serviceType", "")):
            service, control = values["serviceType"], values.get("controlURL", "")
            break
    if not service or not control:
        return []
    url = urllib.parse.urljoin(location, control)
    mappings = []
    for index in range(MAX_MAPPINGS):
        envelope = (
            '<?xml version="1.0"?><s:Envelope xmlns:s="http://schemas.xmlsoap.org/soap/envelope/"'
            ' s:encodingStyle="http://schemas.xmlsoap.org/soap/encoding/"><s:Body>'
            f'<u:GetGenericPortMappingEntry xmlns:u="{service}">'
            f"<NewPortMappingIndex>{index}</NewPortMappingIndex>"
            "</u:GetGenericPortMappingEntry></s:Body></s:Envelope>").encode()
        request = urllib.request.Request(url, data=envelope, headers={
            "Content-Type": 'text/xml; charset="utf-8"', "User-Agent": USER_AGENT,
            "SOAPAction": f'"{service}#GetGenericPortMappingEntry"'})
        try:
            with urllib.request.urlopen(request, timeout=timeout) as response:  # noqa: S310
                reply = response.read(16384).decode("utf-8", "replace")
        except Exception:  # noqa: BLE001 - a SOAP fault marks the end of the list
            break
        # Read the fields by tag name: some routers answer with undeclared
        # namespace prefixes that a strict XML parser rejects.
        entry = dict(re.findall(r"<(New\w+)>([^<]*)</\1>", reply))
        if not entry:
            break
        description = entry.get("NewPortMappingDescription", "")
        mappings.append(f"{entry.get('NewExternalPort', '?')}/{entry.get('NewProtocol', '?')}"
                        f" → {entry.get('NewInternalClient', '?')}:{entry.get('NewInternalPort', '?')}"
                        + (f" ({description})" if description else ""))
    if not mappings:
        return []
    return [_finding(ip, "medium", "chk.upnp_maps", count=len(mappings),
                     mappings="; ".join(mappings[:5]) + ("; …" if len(mappings) > 5 else ""))]


def _dns_query(name: str = "example.com") -> bytes:
    question = b"".join(bytes([len(part)]) + part.encode() for part in name.split(".")) + b"\x00"
    return struct.pack("!HHHHHH", 0x5753, 0x0100, 1, 0, 0, 0) + question + b"\x00\x01\x00\x01"


def check_dns_resolver(ip: str, port: int = 53, timeout: float = TIMEOUT) -> list[SecurityFinding]:
    """A device other than the router that resolves names for anyone who asks."""
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sock:
            sock.settimeout(timeout)
            sock.sendto(_dns_query(), (ip, port))
            reply, _ = sock.recvfrom(512)
    except OSError:
        return []
    if len(reply) >= 12:
        _ident, flags, _qd, answers = struct.unpack("!HHHH", reply[:8])
        if flags & 0x8000 and flags & 0x0080 and answers:      # a response, recursion available
            return [_finding(ip, "low", "chk.dns", port=port)]
    return []


# --------------------------------------------------------------------------- #
# SNMP (read-only GetRequest v2c with the default community)
# --------------------------------------------------------------------------- #
SYS_DESCR = "1.3.6.1.2.1.1.1.0"
SYS_NAME = "1.3.6.1.2.1.1.5.0"
SNMP_REQUEST_ID = 0x5753
SNMP_TIMEOUT = 1.5


def _tlv(tag: int, payload: bytes) -> bytes:
    """BER tag-length-value, short or long length form."""
    size = len(payload)
    if size < 0x80:
        return bytes([tag, size]) + payload
    length = size.to_bytes((size.bit_length() + 7) // 8, "big")
    return bytes([tag, 0x80 | len(length)]) + length + payload


def _int(value: int) -> bytes:
    return _tlv(0x02, value.to_bytes(max(1, (value.bit_length() + 8) // 8), "big", signed=True))


def _oid(dotted: str) -> bytes:
    parts = [int(p) for p in dotted.split(".")]
    body = bytearray([40 * parts[0] + parts[1]])
    for part in parts[2:]:
        chunk = [part & 0x7F]
        while part > 0x7F:
            part >>= 7
            chunk.insert(0, 0x80 | (part & 0x7F))
        body += bytes(chunk)
    return _tlv(0x06, bytes(body))


def _snmp_get(community: str = "public") -> bytes:
    varbinds = b"".join(_tlv(0x30, _oid(oid) + b"\x05\x00") for oid in (SYS_DESCR, SYS_NAME))
    pdu = _int(SNMP_REQUEST_ID) + _int(0) + _int(0) + _tlv(0x30, varbinds)
    return _tlv(0x30, _int(1) + _tlv(0x04, community.encode()) + _tlv(0xA0, pdu))


def _read(data: bytes, offset: int) -> tuple[int, bytes, int]:
    """(tag, value, next offset); IndexError/ValueError on truncated input."""
    tag, size = data[offset], data[offset + 1]
    offset += 2
    if size & 0x80:
        count = size & 0x7F
        size = int.from_bytes(data[offset:offset + count], "big")
        offset += count
    value = data[offset:offset + size]
    if len(value) != size:
        raise ValueError("truncated")
    return tag, value, offset + size


def _snmp_values(reply: bytes) -> dict[bytes, bytes] | None:
    """OID (encoded) -> value of a successful GetResponse, None otherwise."""
    _tag, message, _ = _read(reply, 0)
    _t, _version, at = _read(message, 0)
    _t, _community, at = _read(message, at)
    tag, pdu, _ = _read(message, at)
    if tag != 0xA2:
        return None
    _t, request_id, at = _read(pdu, 0)
    _t, error, at = _read(pdu, at)
    _t, _index, at = _read(pdu, at)
    if int.from_bytes(request_id, "big") != SNMP_REQUEST_ID or any(error):
        return None
    _t, varbinds, _ = _read(pdu, at)
    values, at = {}, 0
    while at < len(varbinds):
        _t, pair, at = _read(varbinds, at)
        _t, oid, inner = _read(pair, 0)
        tag, value, _ = _read(pair, inner)
        if tag == 0x04:
            values[oid] = value
    return values


def check_snmp(ip: str, port: int = 161, timeout: float = SNMP_TIMEOUT) -> list[SecurityFinding]:
    """Does the device answer SNMP with the factory community "public"?"""
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sock:
            sock.settimeout(timeout)
            sock.sendto(_snmp_get(), (ip, port))
            reply, _ = sock.recvfrom(4096)
        values = _snmp_values(reply)
    except (OSError, IndexError, ValueError):
        return []
    if not values:
        return []

    def text(oid: str) -> str:
        return values.get(_oid(oid)[2:], b"").decode("utf-8", "replace").strip()[:200]

    return [_finding(ip, "medium", "chk.snmp", port=port, name=text(SYS_NAME),
                     description=text(SYS_DESCR))]


# --------------------------------------------------------------------------- #
# The phase
# --------------------------------------------------------------------------- #
def run_checks(devices: list[Device], gateway: str = "", previous_gateway_mac: str = "",
               stop: threading.Event | None = None, workers: int = 16,
               progress: Callable[[int, int], None] | None = None) -> None:
    """Add check findings to each device and recompute its risk score."""
    jobs: list[tuple[Device, Callable[[], list[SecurityFinding]]]] = []
    for device in devices:
        ip, ports = device.ip_address, _open(device)
        jobs += [(device, lambda ip=ip, p=p: check_tls(ip, p)) for p in TLS_PORTS if p in ports]
        jobs += [(device, lambda ip=ip, p=p: check_http_login(ip, p))
                 for p in HTTP_PORTS if p in ports]
        if 21 in ports:
            jobs.append((device, lambda ip=ip: check_ftp_anonymous(ip)))
        if 445 in ports:
            jobs.append((device, lambda ip=ip: check_smb1(ip)))
        if 53 in ports and ip != gateway:
            jobs.append((device, lambda ip=ip: check_dns_resolver(ip)))
        # SNMP answers over UDP, which the TCP sweep never sees: ask every device once.
        jobs.append((device, lambda ip=ip: check_snmp(ip)))
        if device.upnp_location and "InternetGatewayDevice" in device.details.get("UPnP device", ""):
            jobs.append((device, lambda ip=ip, loc=device.upnp_location:
                         check_upnp_mappings(ip, loc)))

    def run(job):
        if stop is not None and stop.is_set():
            return job[0], []
        try:
            return job[0], job[1]()
        except Exception:  # noqa: BLE001 - one probe never breaks the phase
            return job[0], []

    extra: dict[str, list[SecurityFinding]] = defaultdict(list)
    if jobs:
        with ThreadPoolExecutor(max_workers=max(1, min(workers, len(jobs))),
                                thread_name_prefix="checks") as pool:
            for done, (device, findings) in enumerate(pool.map(run, jobs), start=1):
                extra[device.ip_address] += findings
                if progress:
                    progress(done, len(jobs))
    for ip, findings in arp_findings(devices, gateway, previous_gateway_mac).items():
        extra[ip] += findings
    for device in devices:
        added = extra.get(device.ip_address, []) + banner_findings(device)
        for finding in added:
            if finding.title_key == "chk.snmp.title":
                # What the device says about itself: often the exact model and firmware.
                for label, key in (("SNMP name", "name"), ("SNMP description", "description")):
                    if finding.params.get(key):
                        device.details[label] = str(finding.params[key])
        if added:
            device.findings = list(device.findings) + added
            device.risk_score = min(100, sum(_SEVERITY_WEIGHTS.get(f.severity, 0)
                                             for f in device.findings))
