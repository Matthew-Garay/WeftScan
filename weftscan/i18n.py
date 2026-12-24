"""User-facing text catalogue (English).

Findings and labels are produced by the engine with a stable key (for
example ``exp.title.port``) plus parameters, and rendered here. Keeping the
wording in one table means a phrase is changed in one place, and reports,
the window and exports always say the same thing.

English is the source language. Other languages live in
``locales/<code>.json`` as ``{"English text": "translation"}``; :func:`tr`
looks a phrase up and falls back to the English text, so a missing entry
never breaks the window.
"""

from __future__ import annotations

import json
import logging
import sys
from pathlib import Path

DEFAULT_LANGUAGE = "en"

#: Language code -> name shown in Settings › Language (in its own language).
LANGUAGES: dict[str, str] = {
    "en": "English", "es": "Español", "pt": "Português", "fr": "Français", "de": "Deutsch",
}

#: Windows primary language id (LANGID & 0x3FF) -> our code.
_WINDOWS_LANGUAGES = {0x09: "en", 0x0A: "es", 0x16: "pt", 0x0C: "fr", 0x07: "de"}

_language = DEFAULT_LANGUAGE
_catalog: dict[str, str] = {}


def system_language(langid: int | None = None) -> str:
    """The Windows display language when WeftScan speaks it, else English."""
    if langid is None:
        try:
            import ctypes

            langid = ctypes.windll.kernel32.GetUserDefaultUILanguage()
        except (AttributeError, OSError):   # not Windows
            return DEFAULT_LANGUAGE
    return _WINDOWS_LANGUAGES.get(langid & 0x3FF, DEFAULT_LANGUAGE)


def _locales_dir() -> Path:
    here = Path(__file__).resolve().parent / "locales"
    bundled = Path(getattr(sys, "_MEIPASS", "")) / "weftscan" / "locales"
    return here if here.is_dir() or not bundled.is_dir() else bundled


def tr(text: str) -> str:
    """``text`` in the current language (English when no translation exists)."""
    return _catalog.get(text, text) if text else text


#: key -> English text. ``{name}`` placeholders are filled by :func:`t`.
CATALOG: dict[str, str] = {
    'app.language': 'Language',
    'app.tagline': 'Network discovery  ·  Port analysis  ·  Security auditing',
    'btn.audit.all': 'Audit All',
    'btn.audit.quick': 'Quick check',
    'btn.audit.selected': 'Audit Selected',
    'btn.audit.target': 'Audit Target',
    'btn.calculate': 'Calculate',
    'btn.clear': 'Clear',
    'btn.close': 'Close',
    'btn.copy.path': 'Copy path',
    'btn.resolve': 'Resolve',
    'btn.start': 'Start Scan',
    'btn.stop': 'Stop',
    'btn.summary': 'Overview',
    'btn.trace': 'Trace',
    'btn.whois': 'WHOIS',
    'col.alerts': 'Alerts',
    'col.detail': 'Detail',
    'col.finding': 'Finding',
    'col.hostname': 'Hostname',
    'col.icon': '',
    'col.ip': 'IP',
    'col.latency': 'Ping',
    'col.level': 'Level',
    'col.mac': 'MAC',
    'col.method': 'Method',
    'col.model': 'Model',
    'col.ports': 'Ports',
    'col.risk': 'Risk',
    'col.severity': 'Severity',
    'col.status': 'Status',
    'col.target': 'Target',
    'col.ttl': 'TTL',
    'col.type': 'Type',
    'col.vendor': 'Vendor',
    'col.vpn': 'VPN',
    'ctx.audit': 'Audit this device',
    'ctx.copy': 'Copy IP',
    'ctx.export': 'Export row',
    'ctx.latency': 'Track latency live',
    'ctx.monitor': 'Add to monitor',
    'ctx.ping': 'Ping (4 packets)',
    'ctx.ping_sent': 'Ping sent to {ip} (see the console)',
    'ctx.ports': 'Show all ports ({count})',
    'ctx.rdp': 'Remote Desktop',
    'ctx.web': 'Open in browser',
    'ctx.wol': 'Wake-on-LAN',
    'detail.empty': 'Select a row to see the full device record.',
    'detail.title': 'Detail',
    'empty.hint': 'Run a scan to see the devices on this network',
    'exp.admin.exposed.detail': 'One of the device types brute-forced first because their firmware is rarely patched ({ports}).',
    'exp.admin.exposed.title': 'Remote administration on {device_type}',
    'exp.admin.gateway.detail': 'This is the device that routes the whole network, and its console is the crown jewel: {ports} accept remote sessions.',
    'exp.admin.gateway.title': 'Remote administration on a gateway',
    'exp.combo.netbios.detail': 'SMB is served together with the legacy NetBIOS session service, which keeps the old attack surface alive.',
    'exp.combo.netbios.title': 'SMB with legacy NetBIOS',
    'exp.combo.smb_rdp.detail': 'A stolen credential gets file access over SMB first and an interactive session over RDP second, which is a complete remote takeover.',
    'exp.combo.smb_rdp.title': 'SMB and RDP open together',
    'exp.combo.telnet_ssh.detail': 'Telnet is still enabled although SSH is available: the obsolete path is the one an attacker tries first.',
    'exp.combo.telnet_ssh.title': 'Telnet open despite SSH',
    'exp.public.detail': 'This host is routable on the internet ({ports}). Anything open on it is scanned continuously, so treat every port below as public.',
    'exp.public.title': 'Public address with management services exposed',
    'exp.reason.cache': 'A cache or queue without authentication. Redis and Memcached have no protocol-level auth at all, and both have known remote-code-execution paths.',
    'exp.reason.db': 'A database engine is reachable from the network. If it listens on 0.0.0.0 it usually accepts connections without a password.',
    'exp.reason.ftp': 'FTP sends credentials in clear text. Move to SFTP, or at least to FTPS.',
    'exp.reason.netbios': 'The legacy NetBIOS session service is enabled, which is what WannaCry and EternalBlue used to spread.',
    'exp.reason.nfs': 'NFS exports a filesystem to whoever asks, often with host-based trust that any spoofed address satisfies.',
    'exp.reason.other': '{reason}',
    'exp.reason.proxy': 'An open proxy can be used to reach the rest of the network from outside and to disguise the origin of traffic.',
    'exp.reason.rdp': 'Remote Desktop is reachable, the most brute-forced service there is. Network Level Authentication plus a lockout policy is the minimum.',
    'exp.reason.rsh': 'rexec and rlogin authenticate by source address alone: anyone who can spoof an IP on the path gets a shell.',
    'exp.reason.rsync': 'rsync is usually exported with a module name and no password, which turns it into a read or write filesystem.',
    'exp.reason.smb': 'SMB shares are the usual entry point for ransomware and lateral movement. Keep them inside the LAN and require modern SMB.',
    'exp.reason.ssh': 'A remote shell is reachable. On this host it is the usual entry point for password attacks; restrict it to a VPN or an allow list.',
    'exp.reason.syslog': 'A syslog listener without TLS leaks the logs of every device that reports to it, and often accepts forged entries.',
    'exp.reason.telnet': 'Telnet is obsolete: user name, password and the whole session travel in clear text, and nothing is ever written to a log.',
    'exp.reason.tftp': 'TFTP has no authentication at all: anyone can read or overwrite files on the device.',
    'exp.reason.vnc': 'VNC is usually a thin password over an unencrypted channel: a remote desktop with no confidentiality at all.',
    'chk.old_version.title': 'Outdated software: {product}',
    'chk.old_version.detail': "Port {port} runs {product}, a release with known security flaws. Update the device's firmware or software.",
    'chk.gateway_mac.title': 'Router MAC address changed',
    'chk.gateway_mac.detail': 'The router answered from {new}; the previous scan saw {old}. A new router explains it; otherwise another device may be impersonating it (ARP spoofing).',
    'chk.ip_conflict.title': 'IP address conflict',
    'chk.ip_conflict.detail': '{macs} all answer for {ip}. Two devices with the same address cut each other off at random. Give one of them another address, or let the router assign both (DHCP).',
    'chk.shared_mac.title': 'One MAC address on several IPs',
    'chk.shared_mac.detail': '{mac} answers for {ips}. Some routers do this on purpose (proxy ARP), but it is also a sign of ARP spoofing.',
    'chk.tls_old.title': 'Obsolete TLS on port {port}',
    'chk.tls_old.detail': 'The service still negotiates {protocol}, which is no longer considered secure.',
    'chk.tls_expired.title': 'Expired certificate on port {port}',
    'chk.tls_expired.detail': 'The certificate expired {days} days ago; browsers warn and users learn to click through warnings.',
    'chk.tls_self_signed.title': 'Self-signed certificate on port {port}',
    'chk.tls_self_signed.detail': 'Normal on home and office equipment, but the connection cannot prove whose device it is.',
    'chk.http_login.title': 'Login page without encryption on port {port}',
    'chk.http_login.detail': 'The page asks for a password over plain HTTP: anyone on the network can read it. Use HTTPS if the device offers it.',
    'chk.ftp_anon.title': 'Anonymous FTP allowed',
    'chk.ftp_anon.detail': 'Anyone can log in to the FTP server on port {port} without a password.',
    'chk.smb1.title': 'SMBv1 enabled',
    'chk.smb1.detail': 'The host still accepts SMB version 1, the protocol used by WannaCry. Disable SMBv1 in Windows features.',
    'chk.upnp_maps.title': 'Router opened {count} port(s) through UPnP',
    'chk.upnp_maps.detail': 'Devices asked the router to open ports to the internet: {mappings}. Disable UPnP if you do not need it.',
    'chk.dns.title': 'Device answers DNS queries',
    'chk.dns.detail': 'It resolves names for anyone on the network (port {port}). Expected for a Pi-hole or a second router; otherwise check what it is.',
    'chk.snmp.title': 'SNMP open with the default community',
    'chk.snmp.detail': 'The device answers SNMP on port {port} with the factory community "public", so anyone on the network can read its configuration details. Change the community or turn SNMP off.',
    'exp.title.port': 'Port {port} open',
    'exp.title.port_public': 'Port {port} open on a public address',
    'export.csv': 'CSV',
    'export.done': '{count} devices exported to {path}',
    'export.json': 'JSON',
    'hint.busy': 'Wait for the current operation to finish',
    'hint.host': 'Enter a host to probe',
    'hint.range': 'Enter a target range first',
    'hint.scanfirst': 'Run a scan first',
    'hint.scanfirst.device': 'Run a scan first, then audit a device',
    'hint.target': 'Enter a target to audit',
    'hint.tool': 'Enter a target first',
    'kpi.devices': 'Devices',
    'kpi.ports': 'Open ports',
    'kpi.risk': 'At risk (>=15)',
    'kpi.routers': 'Routers / GW',
    'kpi.vpn': 'VPN / Tunnel',
    'label.filter': 'Filter',
    'label.ports': 'Ports',
    'label.range': 'Target range',
    'label.target': 'Target',
    'link.vpn': 'VPN tunnel',
    'link.wifi': 'Wi-Fi',
    'link.wired': 'Wired',
    'mon.add': 'Add host',
    'mon.added': '{ip} added to the monitor',
    'mon.clear': 'Clear log',
    'mon.col.avg': 'Avg',
    'mon.col.checks': 'Checks',
    'mon.col.host': 'Host',
    'mon.col.latency': 'Latency',
    'mon.col.since': 'Since',
    'mon.col.spark': 'Trend',
    'mon.col.status': 'Status',
    'mon.col.uptime': 'Uptime',
    'mon.hint': 'IP or host to watch',
    'mon.interval': 'Interval',
    'mon.label': 'Label',
    'mon.log': 'Alert log',
    'mon.log.empty': 'No alerts yet. Add a host and start monitoring.',
    'mon.port': 'Port',
    'mon.remove': 'Remove',
    'mon.start': 'Start monitoring',
    'mon.stop': 'Stop',
    'mon.stopped': 'Monitoring stopped',
    'mon.watching': 'Watching {count} hosts',
    'msg.devices.found': '{count} devices found',
    'msg.exported': 'Row exported to {path}',
    'msg.identifying': 'Identifying {count} devices',
    'msg.invalid.range': 'Invalid or empty target range',
    'msg.portscan.done': 'Port scan complete',
    'msg.probing': 'Probing {count} ports',
    'msg.scan.error': 'Unexpected scan error',
    'msg.scanning.addrs': 'Scanning {count} addresses',
    'msg.stopped': 'Scan stopped by user',
    'net.gateway': 'Gateway {gateway}',
    'ph.audit': 'IP, hostname or http(s)://url',
    'ph.cidr': '192.168.1.0/24',
    'ph.domain': 'domain.com or 1.2.3.4',
    'ph.filter': 'ip, hostname, vendor, type or port',
    'ph.host': 'IP or hostname',
    'ph.ports': '22,80,443,445,3389',
    'ph.range': '192.168.1.0/24',
    'ph.tool': 'IP, hostname or CIDR',
    'phase.analysis': 'Analysis',
    'phase.banner': 'Banner',
    'phase.cancelled': 'Cancelled',
    'phase.device': 'Device',
    'phase.discovery': 'Discovery',
    'phase.finished': 'Finished',
    'phase.models': 'Models',
    'phase.ports': 'Ports',
    'phase.vpn': 'VPN',
    'ports.count': '{count} ports to scan',
    'ports.empty': 'Leave empty for the common ports',
    'ports.invalid': 'Not a port: {items}',
    'profile.custom': 'Custom',
    'profile.custom.desc': 'Using the port list typed in the toolbar',
    'profile.deep': 'Deep',
    'profile.deep.desc': 'Full range 1-1024 with deep banner grabbing. Slow, but exhaustive',
    'profile.hint': 'Scan profile',
    'profile.iot': 'IoT / Cameras',
    'profile.iot.desc': 'RTSP/ONVIF/UPnP ports; identifies camera make and model',
    'profile.ports': 'Ports: {ports}',
    'profile.quick': 'Quick',
    'profile.quick.desc': 'ARP sweep plus the four ports that answer "is this host up"',
    'qt.copied': 'Path copied to the clipboard',
    'qt.latency.avg': 'Avg',
    'qt.latency.every': 'Every',
    'qt.latency.idle': 'Enter a host and press Start to plot its latency over time',
    'qt.latency.jitter': 'Jitter',
    'qt.latency.last': 'Last',
    'qt.latency.loss': 'Loss',
    'qt.latency.lost': '{host} has not answered a single probe yet',
    'qt.latency.max': 'Max',
    'qt.latency.min': 'Min',
    'qt.latency.running': 'Pinging {host} every {interval:g}s',
    'qt.latency.start': 'Start',
    'qt.latency.stop': 'Stop',
    'qt.latency.stopped': 'Latency capture stopped',
    'qt.latency.title': 'Latency (live ping)',
    'qt.latency.window': '{count} probes   ·   loss {loss:g} %',
    'qt.lookup.empty': 'Resolve a domain or check the owner of an IP',
    'qt.lookup.title': 'DNS lookup / WHOIS',
    'qt.subnet.invalid': 'That is not a valid CIDR block',
    'qt.subnet.plan.hint': 'Pick a split size to divide this block into equal subnets',
    'qt.subnet.title': 'Subnet calculator (CIDR)',
    'qt.trace.dest': 'destination',
    'qt.trace.empty': 'Run a trace to plot the path to a destination',
    'qt.trace.hops': 'Max hops',
    'qt.trace.noreply': 'no response',
    'qt.trace.running': 'Tracing the path to {target}...',
    'qt.trace.split': 'Split into',
    'qt.trace.summary': '{hops} hops   ·   {answered} answered   ·   average {average} ms',
    'qt.trace.title': 'Traceroute (visual path)',
    'qt.whois.abuse': 'Abuse contact',
    'qt.whois.country': 'Country',
    'qt.whois.created': 'Created',
    'qt.whois.domain': 'Domain',
    'qt.whois.expires': 'Expires',
    'qt.whois.nameservers': 'Name servers',
    'qt.whois.org': 'Organisation',
    'qt.whois.registrar': 'Registrar',
    'qt.whois.status': 'Status',
    'qt.whois.updated': 'Updated',
    'report.html': 'Export HTML report',
    'report.inventory': 'Devices',
    'report.pdf': 'Export PDF report',
    'report.range': 'Scope',
    'report.saved': 'Report written to {path}',
    'report.subtitle': 'Network report',
    'report.vpn': 'VPN posture',
    'sev.critical': 'CRIT',
    'sev.high': 'HIGH',
    'sev.info': 'INFO',
    'sev.low': 'LOW',
    'sev.medium': 'MED',
    'state.offline': 'Offline',
    'state.online': 'Online',
    'status.audit.done': 'Audit complete',
    'status.audit.quick': '{count} hosts checked without touching the network',
    'status.error': 'Error: {message}',
    'status.findings': '{count} findings   ·   {high} critical or high   ·   risk score {score}/100',
    'status.found': '{count} active devices',
    'status.matching': '{shown} of {total} match',
    'status.progress': '{percent}%  ·  {done} of {total}',
    'status.ready': 'Ready',
    'status.scanning': 'Scanning...',
    'status.shown': '{count} shown',
    'status.sorted': 'sorted by {column} {arrow}',
    'status.stopping': 'Stopping...',
    'sub.broadcast': 'Broadcast',
    'sub.first': 'First host',
    'sub.last': 'Last host',
    'sub.mask': 'Subnet mask',
    'sub.network': 'Network',
    'sub.private': 'private',
    'sub.public': 'public',
    'sub.scope': 'Scope',
    'sub.total': 'Addresses',
    'sub.usable': 'Usable hosts',
    'sub.wildcard': 'Wildcard mask',
    'sw.ports': 'Scan ports',
    'tab.audit': 'Security Audit',
    'tab.monitor': 'Monitor',
    'tab.quick': 'Quick Tools',
    'tab.scan': 'Network Scan',
    'tab.tools': 'Tools',
    'target.capped': '{asked} requested: only the first {limit} will be scanned',
    'target.count': '{count} addresses',
    'target.empty': 'Type a block (192.168.1.0/24), a span (10-50) or both',
    'target.excluded': '{count} reserved dropped (network and broadcast)',
    'target.ignoring': 'ignoring {items}',
    'target.partial': 'Scanning what parsed; ignored: {items}',
    'target.problem': 'Not a valid block: {items}',
    'tool.dmarc': 'SPF/DMARC',
    'tool.dns': 'DNS',
    'tool.error': 'ERROR',
    'tool.exposure': 'Local exposure',
    'tool.http': 'HTTP audit',
    'tool.listening': 'Listening ports',
    'tool.ok': 'OK',
    'tool.ping': 'Ping',
    'tool.ptr': 'PTR',
    'tool.subnet': 'Subnet',
    'tool.tls': 'TLS certificate',
    'tool.traceroute': 'Traceroute',
    'tool.whois': 'WHOIS',
    'tool.zone': 'Zone Xfer',
    'type.apple': 'Apple Device',
    'type.camera': 'IP Camera',
    'type.iot': 'IoT Device',
    'type.linux': 'Linux Server',
    'type.mobile': 'Mobile / Tablet',
    'type.netdev': 'Network Device',
    'type.printer': 'Printer',
    'type.raspberry': 'Raspberry Pi',
    'type.router': 'Router',
    'type.server': 'Server',
    'type.windows': 'Windows PC',
    'value.unknown': 'Unknown',
    'value.unknown.vendor': 'Unknown vendor',
    'value.vpn': 'VPN',
    'wol.sent': 'Wake-on-LAN packet sent to {mac}',
}

#: Engine fingerprints and the label shown for each.
DEVICE_TYPE_KEYS: dict[str, str] = {
 'Router': 'type.router',
 'Windows PC': 'type.windows',
 'Linux Server': 'type.linux',
 'Printer': 'type.printer',
 'IoT Device': 'type.iot',
 'Apple Device': 'type.apple',
 'Raspberry Pi': 'type.raspberry',
 'IP Camera': 'type.camera',
 'Server': 'type.server',
 'Network Device': 'type.netdev',
 'Mobile / Tablet': 'type.mobile',
 'Mac / Apple': 'type.apple'}

#: Short severity labels used in the findings table.
SEVERITY_KEYS: dict[str, str] = {'critical': 'sev.critical',
 'high': 'sev.high',
 'medium': 'sev.medium',
 'low': 'sev.low',
 'info': 'sev.info'}


def t(key: str, **kwargs: object) -> str:
    """Text for a catalogue key, with ``{placeholders}`` filled in.

    An unknown key is returned as-is, so a missing entry shows up in the UI
    instead of raising.
    """
    text = tr(CATALOG.get(key, key))
    if not kwargs:
        return text
    try:
        return text.format(**kwargs)
    except (KeyError, IndexError, ValueError):
        return text


def device_type_label(device_type: str) -> str:
    """Display label of an engine device type."""
    key = DEVICE_TYPE_KEYS.get(device_type)
    if key:
        return t(key)
    if device_type in ("Unknown", ""):
        return t("value.unknown")
    return device_type


def severity_label(severity: str) -> str:
    """Short severity badge."""
    key = SEVERITY_KEYS.get(severity)
    return t(key) if key else severity.upper()


def initialize() -> str:
    """Kept for compatibility; the window calls :func:`set_language`."""
    return _language


def set_language(language: str) -> str:
    """Switch the catalogue; unknown or unreadable languages fall back to English."""
    global _language, _catalog
    _language, _catalog = DEFAULT_LANGUAGE, {}
    if language in LANGUAGES and language != DEFAULT_LANGUAGE:
        try:
            data = json.loads((_locales_dir() / f"{language}.json").read_text(encoding="utf-8"))
            _catalog = {str(k): str(v) for k, v in data.items() if v}
            _language = language
        except (OSError, ValueError):
            logging.getLogger(__name__).warning("Could not load language %s", language,
                                                exc_info=True)
    return _language


def get_language() -> str:
    return _language
