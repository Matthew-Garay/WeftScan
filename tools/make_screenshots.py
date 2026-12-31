"""
Draw ``docs/screenshots/*.png`` and ``docs/demo.gif`` from the fictional sample network.

Everything comes from ``docs/sample-results.json`` and invented data (history,
trusted list, Wi-Fi networks, diagnosis, monitor latency), so no real network's
addresses, names or MAC addresses end up in the repository. Nothing is sent on
the network. Windows only (it captures the window with PrintWindow); needs Pillow::

    python tools/make_screenshots.py
"""

from __future__ import annotations

import copy
import ctypes
import json
import random
import sys
import tempfile
import time
from ctypes import wintypes
from datetime import datetime, timedelta
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tests"))

from PIL import Image, ImageOps  # noqa: E402

from test_wifi import ENGLISH_NETWORKS  # noqa: E402
from weftscan.actions import history, trust  # noqa: E402
from weftscan.actions.exporter import load_json  # noqa: E402
from weftscan.core.models import Port  # noqa: E402
from weftscan.core.utils import NetworkAdapter  # noqa: E402
from weftscan.interface import settings as settings_module, ui  # noqa: E402
from weftscan.interface.compare_dialog import CompareDialog  # noqa: E402
from weftscan.interface.constants import TAB_TOOLS  # noqa: E402
from weftscan.interface.schedule_dialog import ScheduleDialog  # noqa: E402
from weftscan.interface.settings import Settings  # noqa: E402
from weftscan.nettools import diagnose as dg, monitor, wifi  # noqa: E402

SAMPLE = ROOT / "docs" / "sample-results.json"
OUT = ROOT / "docs" / "screenshots"
RANGE = {"range": "192.168.50.0/24"}

# -- fictional state: settings, a week of history, a trusted list ------------
tmp = Path(tempfile.mkdtemp())
settings_module.SETTINGS_FILE = tmp / "settings.json"
devices, _ = load_json(SAMPLE)
random.seed(3)
start = datetime(2026, 12, 10, 9, 0)
for day in range(7):
    history.save_scan(random.sample(devices, k=12 + day % 5), RANGE,
                      folder=tmp / "history", when=start + timedelta(days=day))
# The latest scan: everything, plus a file server that opened RDP, to show a change.
latest = copy.deepcopy(devices)
for device in latest:
    if device.ip_address == "192.168.50.20":
        device.open_ports.append(Port(3389, "open", "RDP"))
        device.risk_score += 15
history.save_scan(latest, RANGE, folder=tmp / "history", when=start + timedelta(days=7))

# Everything trusted except two devices, which stay UNKNOWN.
names = {"192.168.50.1": "Router", "192.168.50.10": "Reception PC", "192.168.50.11": "Office PC",
         "192.168.50.12": "MacBook", "192.168.50.20": "File server", "192.168.50.30": "Printer",
         "192.168.50.40": "Door camera"}
sample = json.loads(SAMPLE.read_text(encoding="utf-8"))["devices"]
trust.save({trust.normalize(d["mac"]): names.get(d["ip"], d.get("hostname") or d["ip"])
            for d in sample if d["ip"] not in {"192.168.50.61", "192.168.50.90"}},
           tmp / "trusted.json")

app = ui.ScannerApp(settings=Settings(appearance="light"))
app.geometry("1280x760+0+0")
app.lower()
app.update()
app.load_results(str(SAMPLE))
app._watch_chk.select()
app._tree.set_marks(app._favorites, trusted=app._trust_marks())
app._update_summary()


def pump(n=30):
    for _ in range(n):
        app.update()
        time.sleep(0.05)


def capture(widget, crop_title=True) -> Image.Image:
    """The window as Windows draws it, trimmed to its border (and title bar)."""
    pump(10)
    u, g = ctypes.windll.user32, ctypes.windll.gdi32
    hwnd = int(widget.wm_frame(), 16)
    r = wintypes.RECT()
    u.GetWindowRect(hwnd, ctypes.byref(r))
    w, h = r.right - r.left, r.bottom - r.top
    hdc = u.GetWindowDC(hwnd)
    mdc = g.CreateCompatibleDC(hdc)
    bmp = g.CreateCompatibleBitmap(hdc, w, h)
    g.SelectObject(mdc, bmp)
    u.PrintWindow(hwnd, mdc, 2)

    class BIH(ctypes.Structure):
        _fields_ = [("biSize", ctypes.c_uint32), ("biWidth", ctypes.c_int32), ("biHeight", ctypes.c_int32),
                    ("biPlanes", ctypes.c_uint16), ("biBitCount", ctypes.c_uint16),
                    ("biCompression", ctypes.c_uint32), ("biSizeImage", ctypes.c_uint32),
                    ("a", ctypes.c_int32), ("b", ctypes.c_int32), ("c", ctypes.c_uint32), ("d", ctypes.c_uint32)]
    bih = BIH(ctypes.sizeof(BIH), w, -h, 1, 32, 0, 0, 0, 0, 0, 0)
    buf = ctypes.create_string_buffer(w * h * 4)
    g.GetDIBits(mdc, bmp, 0, h, buf, ctypes.byref(bih), 0)
    g.DeleteObject(bmp)
    g.DeleteDC(mdc)
    u.ReleaseDC(hwnd, hdc)
    image = Image.frombuffer("RGB", (w, h), buf, "raw", "BGRX", 0, 1)
    image = trim(image)
    return trim(image.crop((0, 31, image.width, image.height))) if crop_title else image


def trim(image: Image.Image) -> Image.Image:
    """Cut the black margin Windows leaves around the window (its invisible border)."""
    return image.crop(ImageOps.grayscale(image).point(lambda v: 255 if v > 12 else 0).getbbox())


frames: list[Image.Image] = []


def shot(name, widget=None, crop_title=True, frame=False):
    image = capture(widget or app, crop_title)
    if name:
        image.save(OUT / name)
        print("saved", name, image.size)
    if frame:
        frames.append(image.resize((image.width * 3 // 4, image.height * 3 // 4), Image.LANCZOS))


# -- devices, map, overview, Wi-Fi --------------------------------------------
app._tabview.set(ui.TAB_SCANNER)
shot(None, frame=True)
app._select_from_map("192.168.50.30")
shot("devices.png", frame=True)
app._select_from_map("192.168.50.100")
shot(None, frame=True)
app._tabview.set(ui.TAB_OVERVIEW)
pump(20)
shot("overview.png", frame=True)
app._tabview.set(ui.TAB_MAP)
pump(20)
shot("map.png", frame=True)
app._wifi.show([wifi.Link(name="Wi-Fi", ssid="HomeNet", bssid="82:f1:a4:65:27:9c", band="2.4 GHz",
                          channel=11, radio="802.11ax", auth="WPA2-Personal", cipher="CCMP",
                          signal=92, rssi=-58, rx_mbps=286.5, tx_mbps=229.0)],
               wifi.parse_networks(ENGLISH_NETWORKS))
app._tabview.set(ui.TAB_WIFI)
pump(20)
shot("wifi.png", frame=True)

# -- tools, then a diagnosis that finds a (fictional) sign-in page ------------
app._tabview.set(TAB_TOOLS)
pump(20)
shot("tools.png")
fake = dict(_adapter=NetworkAdapter("Wi-Fi", "192.168.50.23", "255.255.255.0", "192.168.50.0/24"),
            _ip_settings_raw='{"ip":[{"a":"192.168.50.23","o":"Dhcp","i":"Wi-Fi"}],'
                             '"dns":[{"i":"Wi-Fi","s":["192.168.50.1"]}]}',
            default_gateway="192.168.50.1", _reach_ms=4.0, _resolves=True, _web_check="portal")
patches = [mock.patch.object(dg, k, return_value=v) for k, v in fake.items()]
patches.append(mock.patch.object(dg, "_tcp_ms", side_effect=lambda a, **_: 38.0 if a == dg.PUBLIC_V4 else None))
for p in patches:
    p.start()
app._open_tool("Diagnose my connection", {}, run=True)
for _ in range(60):
    pump(2)
    if not app._tools.running:
        break
shot("diagnose.png", frame=True)
for p in patches:
    p.stop()


# -- monitor with invented latency: no packet leaves the computer ------------
async def fake_probe(ip, port, timeout, known=0, first=True):
    return random.uniform(2, 9) if ip.endswith(".1") else random.uniform(15, 60), 80


with mock.patch.object(monitor, "probe", fake_probe):
    app._tabview.set(ui.TAB_MONITOR)
    app._monitor.add_host("192.168.50.1", label="Router", start=True)
    app._monitor.add_host("192.168.50.30", label="Printer", start=False)
    pump(400)  # about 20 s: enough checks for a readable latency graph
    shot("monitor.png")
    app._monitor.toggle()
    pump(10)

# -- dialogs -----------------------------------------------------------------
dialog = CompareDialog(app, tmp / "history")
pump(20)
shot("compare.png", dialog, crop_title=False)
dialog.destroy()
dialog = ScheduleDialog(app, app.settings, "192.168.50.0/24", lambda t: None)
dialog.frequency.set(dialog._labels["weekly"])
dialog._sync_day()
dialog.day.set(dialog._days["FRI"])
dialog.folder.insert(0, "D:\\WeftScan reports")
pump(20)
shot("schedule.png", dialog, crop_title=False)
dialog.destroy()

# -- dark mode ---------------------------------------------------------------
app._appearance_var.set("dark")
app._change_appearance()
app._tabview.set(ui.TAB_OVERVIEW)
pump(30)
shot("dark.png")
app.destroy()

palette = [f.convert("P", palette=Image.ADAPTIVE, colors=128) for f in frames]
gif = ROOT / "docs" / "demo.gif"
palette[0].save(gif, save_all=True, append_images=palette[1:], duration=[2200] * len(palette),
                loop=0, optimize=True)
print("saved demo.gif", gif.stat().st_size // 1024, "KB", frames[0].size)
