"""'Diagnose my connection': why is there no Internet, in plain words.

Walks the path a request takes, from the network adapter to the Internet, and
stops at the first broken link: adapter, IP address, router, DNS, Internet
(including a hotel-style sign-in page), latency and IPv6. Every step comes
back as ok / warn / fail / info with a fix a non-expert can follow.

Reads only: one ping or TCP connect to the router, a DNS lookup, the same
connectivity check Windows itself uses (msftconnecttest.com) and a TCP connect
to a public resolver. Nothing on the computer is changed.
"""

from __future__ import annotations

import ipaddress
import json
import socket
import statistics
import textwrap
import time
import urllib.request
from dataclasses import dataclass
from typing import Callable

from ..core.models import ToolResult
from ..core.ping import ping_once, run_command
from ..core.utils import NetworkAdapter, default_gateway, list_adapters
from ..i18n import tr

OK, WARN, FAIL, INFO = "ok", "warn", "fail", "info"
#: Plain ASCII: symbol glyphs come from fallback fonts and break the console's columns.
SYMBOL = {OK: "OK", WARN: "!!", FAIL: "XX", INFO: "--"}

#: Windows' own connectivity probe: a fixed body, so a sign-in page that
#: answers instead of it is easy to tell apart.
PROBE_HOST = "www.msftconnecttest.com"
PROBE_URL = f"http://{PROBE_HOST}/connecttest.txt"
PROBE_BODY = "Microsoft Connect Test"
PUBLIC_V4 = ("1.1.1.1", 443)
PUBLIC_V6 = ("2606:4700:4700::1111", 443)
SLOW_MS = 150
#: Every step name, so the console columns line up before all steps are known.
STEP_NAMES = ("Network adapter", "IP address", "Router", "DNS servers", "Name resolution",
              "Internet", "Latency", "IPv6")

_PS_SETTINGS = (
    "$ip=@(Get-NetIPAddress -AddressFamily IPv4 | ForEach-Object "
    "{@{a=$_.IPAddress;o=[string]$_.PrefixOrigin;i=$_.InterfaceAlias}});"
    "$dns=@(Get-DnsClientServerAddress -AddressFamily IPv4 | ForEach-Object "
    "{@{i=$_.InterfaceAlias;s=@($_.ServerAddresses)}});"
    "@{ip=$ip;dns=$dns} | ConvertTo-Json -Depth 4 -Compress"
)


@dataclass(frozen=True)
class Step:
    name: str
    status: str
    detail: str
    fix: str = ""


# --------------------------------------------------------------------------- #
# Probes (patched in the tests)
# --------------------------------------------------------------------------- #
def _adapter() -> NetworkAdapter | None:
    """The adapter the default route uses, else the best connected one."""
    adapters = [a for a in list_adapters() if a.is_up and a.address and not a.is_loopback]
    gateway = default_gateway()
    for adapter in adapters:
        try:
            if gateway and ipaddress.ip_address(gateway) in ipaddress.ip_network(adapter.network):
                return adapter
        except ValueError:
            continue
    physical = [a for a in adapters if not a.is_virtual]
    return (physical or adapters or [None])[0]


def _ip_settings_raw() -> str:
    _code, stdout, _err = run_command(
        ["powershell", "-NoProfile", "-NonInteractive", "-Command", _PS_SETTINGS], timeout=20)
    return stdout


def parse_ip_settings(text: str, address: str) -> tuple[str, list[str]]:
    """``(origin, dns servers)`` of ``address``: origin is Dhcp, Manual, WellKnown..."""
    try:
        data = json.loads(text)
    except ValueError:
        return "", []
    if not isinstance(data, dict):
        return "", []
    entry = next((e for e in data.get("ip") or [] if e.get("a") == address), None)
    if entry is None:
        return "", []
    servers = next((d.get("s") or [] for d in data.get("dns") or []
                    if d.get("i") == entry.get("i")), [])
    return entry.get("o") or "", [servers] if isinstance(servers, str) else list(servers)


def _reach_ms(host: str, timeout: float = 1.5) -> float | None:
    """Ping, or a TCP connect when ping is blocked; a refusal still means "it answered"."""
    rtt = ping_once(host, timeout)
    if rtt is not None:
        return rtt
    for port in (80, 443, 53):
        started = time.perf_counter()
        try:
            with socket.create_connection((host, port), timeout):
                pass
        except ConnectionRefusedError:
            pass
        except OSError:
            continue
        return (time.perf_counter() - started) * 1000
    return None


def _resolves(name: str) -> bool:
    try:
        return bool(socket.getaddrinfo(name, 80, type=socket.SOCK_STREAM))
    except OSError:
        return False


def _tcp_ms(address: tuple[str, int], tries: int = 3, timeout: float = 3.0) -> float | None:
    """Median TCP connect time, or None when nothing connects."""
    samples = []
    for _ in range(tries):
        started = time.perf_counter()
        try:
            with socket.create_connection(address, timeout):
                samples.append((time.perf_counter() - started) * 1000)
        except OSError:
            pass
    return statistics.median(samples) if samples else None


def _web_check() -> str:
    """"ok", "portal" (something else answered) or "" (nothing answered)."""
    try:
        request = urllib.request.Request(PROBE_URL, headers={"User-Agent": "WeftScan"})
        with urllib.request.urlopen(request, timeout=5) as response:  # noqa: S310 - fixed URL
            body = response.read(256).decode("utf-8", "replace").strip()
    except Exception:  # noqa: BLE001 - offline, blocked or a proxy in the way
        return ""
    return "ok" if body == PROBE_BODY else "portal"


# --------------------------------------------------------------------------- #
# The checklist
# --------------------------------------------------------------------------- #
def diagnose(on_step: Callable[[Step], None] | None = None) -> list[Step]:
    """Every step in order; stops early when a later one cannot work anyway.

    ``on_step`` hears about each step as soon as it is decided, so the page
    can show progress during the slower probes.
    """
    steps: list[Step] = []

    def add(step: Step) -> None:
        steps.append(step)
        if on_step:
            on_step(step)

    adapter = _adapter()
    if adapter is None:
        add(Step("Network adapter", FAIL, tr("No network adapter is connected."),
                 tr("Plug in the network cable or connect to a Wi-Fi network, "
                    "and check that airplane mode is off.")))
        return steps
    add(Step("Network adapter", OK, adapter.name))

    if adapter.is_link_local:
        add(Step("IP address", FAIL,
                          tr("{0}: Windows did not get an address from the router.")
                          .format(adapter.address),
                          tr("Restart the router, then run \"ipconfig /renew\" "
                             "in a command prompt.")))
        return steps
    origin, dns = parse_ip_settings(_ip_settings_raw(), adapter.address)
    how = {"Dhcp": tr("assigned by the router (DHCP)"), "Manual": tr("set by hand")}.get(origin)
    add(Step("IP address", OK, f"{adapter.address}, {how}" if how else adapter.address))

    gateway = default_gateway()
    if not gateway:
        add(Step("Router", FAIL, tr("No router (default gateway) is configured."),
                          tr("Set the adapter to get its address automatically (DHCP), "
                             "or add the router's address as the gateway.")))
        return steps
    router_ms = _reach_ms(gateway)
    if router_ms is None:
        add(Step("Router", FAIL, tr("The router ({0}) does not answer.").format(gateway),
                          tr("Restart the router and check the cable or the Wi-Fi signal.")))
        return steps
    add(Step("Router", OK, tr("{0} answers in {1:.0f} ms").format(gateway, router_ms)))

    if dns:
        add(Step("DNS servers", OK, ", ".join(dns)))
    elif origin:   # only when the settings could be read at all
        add(Step("DNS servers", WARN, tr("No DNS servers are configured."),
                          tr("Set the adapter's DNS to automatic, or use 1.1.1.1 and 8.8.8.8.")))

    resolves = _resolves(PROBE_HOST)
    internet_ms = _tcp_ms(PUBLIC_V4)
    if resolves:
        add(Step("Name resolution", OK, tr("Names resolve to addresses.")))
    elif internet_ms is not None:
        add(Step("Name resolution", FAIL,
                          tr("Names do not resolve, but the Internet answers by address."),
                          tr("Change the DNS servers to 1.1.1.1 and 8.8.8.8 in the adapter "
                             "settings, or restart the router.")))
    else:
        add(Step("Name resolution", FAIL, tr("Names do not resolve.")))

    web = _web_check() if resolves else ""
    if web == "portal":
        add(Step("Internet", WARN,
                          tr("A sign-in page intercepts the connection "
                             "(hotel, café or airport Wi-Fi)."),
                          tr("Open a web browser and accept the network's terms or sign in.")))
    elif web == "ok" or internet_ms is not None:
        add(Step("Internet", OK, tr("Connected to the Internet.")))
    else:
        add(Step("Internet", FAIL, tr("The router works but there is no Internet past it."),
                          tr("Restart the modem and the router; if it persists, "
                             "call your Internet provider.")))
        return steps

    if internet_ms is not None:
        slow = internet_ms > SLOW_MS
        add(Step("Latency", WARN if slow else OK,
                          tr("{0:.0f} ms to the Internet").format(internet_ms),
                          tr("Close large downloads, move closer to the router "
                             "or use a cable.") if slow else ""))

    add(Step("IPv6", OK, tr("Available.")) if _tcp_ms(PUBLIC_V6, tries=1) is not None
                 else Step("IPv6", INFO, tr("Not available (normal on many home networks).")))
    return steps


def _lines(step: Step) -> list[str]:
    width = max(len(tr(name)) for name in STEP_NAMES) + 2
    indent = " " * (6 + width)
    detail = textwrap.wrap(step.detail, 64) or [""]
    lines = [f"  {SYMBOL[step.status]}  {tr(step.name).ljust(width)}{detail[0]}"]
    lines += [indent + line for line in detail[1:]]
    if step.fix:
        lines += textwrap.wrap(step.fix, 64 + len(indent), initial_indent=indent + "-> ",
                               subsequent_indent=indent + "   ")
    return lines


def diagnosis(say: Callable[[str], None] | None = None) -> ToolResult:
    """The Tools page entry. With ``say`` each step is printed as it finishes and
    the result holds only the summary; without it, everything comes at the end."""
    result = ToolResult(name="Diagnose my connection")
    steps = diagnose((lambda step: say("\n".join(_lines(step)))) if say else None)
    if not say:
        for step in steps:
            result.lines += _lines(step)
    problems = sum(step.status in (WARN, FAIL) for step in steps)
    result.lines += ["", "  " + (tr("Everything looks fine.") if not problems else
                                 tr("{0} problem(s) found: follow the arrows above.")
                                 .format(problems))]
    result.output = "\n".join(result.lines)
    return result
