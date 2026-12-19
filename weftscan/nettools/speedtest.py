"""Internet test: public IP, latency, jitter, download and upload speed.

Runs only when asked, against Cloudflare's public speed-test endpoints
(speed.cloudflare.com). The public IP and country come from its diagnostic
trace; its ``/meta`` page (which names the provider) only serves browsers, so
the provider is not shown rather than pretending to be one. Latency is the TCP
connect time, one round trip, so TLS handshakes do not inflate it; speeds are
bytes over wall-clock time.
"""

from __future__ import annotations

import socket
import statistics
import time
import urllib.request
from dataclasses import dataclass
from typing import Callable

from ..core.models import ToolResult

HOST = "speed.cloudflare.com"
USER_AGENT = "WeftScan internet test"
CHUNK = 65536


@dataclass
class SpeedResult:
    ip: str = ""
    country: str = ""
    datacentre: str = ""
    latency_ms: float | None = None
    jitter_ms: float | None = None
    down_mbps: float | None = None
    up_mbps: float | None = None


def _open(url: str, data: bytes | None = None, timeout: float = 15.0):
    request = urllib.request.Request(url, data=data, headers={"User-Agent": USER_AGENT})
    return urllib.request.urlopen(request, timeout=timeout)  # noqa: S310 - fixed https host


def _connect_ms(timeout: float = 3.0) -> float:
    started = time.perf_counter()
    with socket.create_connection((HOST, 443), timeout=timeout):
        pass
    return (time.perf_counter() - started) * 1000


def measure(opener: Callable = _open, connect: Callable[[], float] = _connect_ms,
            pings: int = 8, download_bytes: int = 25_000_000, upload_bytes: int = 8_000_000,
            time_limit: float = 8.0) -> SpeedResult:
    """Run the whole test; a step that fails leaves its figure as None."""
    result = SpeedResult()
    with opener(f"https://{HOST}/cdn-cgi/trace") as response:
        trace = dict(line.split("=", 1) for line in
                     response.read(4096).decode("utf-8", "replace").splitlines() if "=" in line)
    result.ip, result.country, result.datacentre = (trace.get("ip", ""), trace.get("loc", ""),
                                                    trace.get("colo", ""))

    samples = [connect() for _ in range(pings)]
    result.latency_ms = round(statistics.median(samples), 1)
    if len(samples) > 1:
        result.jitter_ms = round(statistics.mean(abs(b - a) for a, b in zip(samples, samples[1:])), 1)

    started, received = time.perf_counter(), 0
    with opener(f"https://{HOST}/__down?bytes={download_bytes}") as response:
        while chunk := response.read(CHUNK):
            received += len(chunk)
            if time.perf_counter() - started > time_limit:
                break                      # a slow line: measure what arrived so far
    elapsed = max(time.perf_counter() - started, 1e-6)
    result.down_mbps = round(received * 8 / elapsed / 1e6, 1)

    payload = b"0" * upload_bytes
    started = time.perf_counter()
    with opener(f"https://{HOST}/__up", data=payload) as response:
        response.read(1024)
    elapsed = max(time.perf_counter() - started, 1e-6)
    result.up_mbps = round(len(payload) * 8 / elapsed / 1e6, 1)
    return result


def internet_test() -> ToolResult:
    """The Tools page entry: never raises, reports what it could measure."""
    tool = ToolResult(name="Internet test")
    try:
        speed = measure()
    except Exception as exc:  # noqa: BLE001 - offline, blocked or a proxy in the way
        tool.ok, tool.error = False, f"Could not reach {HOST}: {exc}"
        return tool

    def show(value, unit):
        return f"{value:g} {unit}" if value is not None else "-"

    tool.lines = [
        f"  Public IP     {speed.ip or '-'}",
        f"  Country       {speed.country or '-'}",
        f"  Test server   {(HOST + ' (' + speed.datacentre + ')') if speed.datacentre else HOST}",
        f"  Latency       {show(speed.latency_ms, 'ms')}",
        f"  Jitter        {show(speed.jitter_ms, 'ms')}",
        f"  Download      {show(speed.down_mbps, 'Mbps')}",
        f"  Upload        {show(speed.up_mbps, 'Mbps')}",
        "",
        f"  Measured against {HOST}.",
    ]
    tool.output = "\n".join(tool.lines)
    return tool
