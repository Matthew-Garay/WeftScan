"""Regression tests for the main window.

The bug that started this file: the window listened for event phases the
engine never emits ("device", "done") instead of the real ones ("Device",
"Finished"). The scan finished fine, but no device ever reached the table and
the Scan button stayed disabled forever.

The engine is replaced by events pushed straight onto the queue, exactly as
``NetworkScanner`` emits them, so no network traffic is involved. Settings
are redirected to a temporary folder so the user's own file is never touched.
"""

import json
import tempfile
import unittest
from pathlib import Path

from weftscan.core.models import Device, Port, ScannerEvent

try:
    from weftscan.interface import settings as settings_module
    from weftscan.interface import ui
    from weftscan.interface.settings import Settings
    from weftscan.interface.widgets import COL_PORTS, COL_TRUST, COL_TYPE
    _GUI = True
except Exception:  # pragma: no cover - no tkinter, no interface
    _GUI = False


def _device(ip, hostname="", ports=(), vendor="", mac="AA:BB:CC:00:00:01"):
    return Device(
        ip_address=ip, hostname=hostname, vendor=vendor, mac_address=mac,
        open_ports=[Port(number, "open", "http" if number == 80 else "") for number in ports]
        + [Port(9999, "closed")],
    )


@unittest.skipUnless(_GUI, "the interface needs tkinter")
class WindowTestCase(unittest.TestCase):

    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self._saved_path = settings_module.SETTINGS_FILE
        settings_module.SETTINGS_FILE = Path(self._tmp.name) / "settings.json"
        try:
            self.app = ui.ScannerApp(settings=Settings(last_range="10.0.0.0/24"))
        except Exception as exc:  # pragma: no cover - CI without a display
            settings_module.SETTINGS_FILE = self._saved_path
            self._tmp.cleanup()
            self.skipTest(f"no display: {exc}")
        self.app.withdraw()

    def tearDown(self):
        try:
            self.app.destroy()
        except Exception:
            pass
        settings_module.SETTINGS_FILE = self._saved_path
        self._tmp.cleanup()

    def _pump(self, *events):
        for event in events:
            self.app._events.put(event)
        self.app._poll_queue()
        self.app.update_idletasks()

    def _finish(self, *devices):
        self.app._scanning = True
        self.app._set_buttons(scanning=True)
        self._pump(*(ScannerEvent("Device", device=d) for d in devices),
                   ScannerEvent("Finished", f"{len(devices)} devices found"),
                   ScannerEvent(ui.WORKER_DONE))


class EventContract(WindowTestCase):

    def test_phases_match_the_engine(self):
        """The constants must be the strings core/network.py emits."""
        import inspect
        from weftscan.core import network
        source = inspect.getsource(network)
        for phase in (ui.PHASE_DEVICE, ui.PHASE_FINISHED, ui.PHASE_CANCELLED,
                      ui.PHASE_ERROR, *ui.PROGRESS_PHASES):
            if phase == ui.PHASE_CHECKS:
                continue          # posted by the window's worker after the engine is done
            self.assertIn(f'ScannerEvent("{phase}"', source, phase)

    def test_devices_reach_the_table_and_the_scan_finishes(self):
        self.app._scanning = True
        self.app._set_buttons(scanning=True)
        self._pump(
            ScannerEvent("Discovery", "Scanning 254 addresses", 0, 254),
            ScannerEvent("Device", device=_device("192.168.1.10", "pc", (80, 445))),
            ScannerEvent("Device", device=_device("192.168.1.2", "router", (53,))),
            ScannerEvent("Ports", "", 50, 100),
            ScannerEvent("Finished", "2 devices found"),
            ScannerEvent(ui.WORKER_DONE),
        )
        self.assertEqual(self.app._tree.row_count(), 2)
        self.assertFalse(self.app._scanning)
        self.assertEqual(str(self.app._scan_btn.cget("state")), "normal")
        self.assertEqual(str(self.app._stop_btn.cget("state")), "disabled")
        self.assertIn("Scan finished", self.app._status_label.cget("text"))

    def test_stop_keeps_scan_disabled_until_the_worker_exits(self):
        """Stop used to re-enable Scan while the old scan was still running."""
        self.app._scanning = True
        self.app._set_buttons(scanning=True)
        self.app._on_stop_click()
        self.assertTrue(self.app._stop_event.is_set())
        self.assertEqual(str(self.app._scan_btn.cget("state")), "disabled")
        self._pump(ScannerEvent("Cancelled", "Scan stopped by user"),
                   ScannerEvent(ui.WORKER_DONE))
        self.assertEqual(str(self.app._scan_btn.cget("state")), "normal")
        self.assertIn("Scan stopped", self.app._status_label.cget("text"))

    def test_an_engine_crash_still_releases_the_buttons(self):
        self.app._scanning = True
        self.app._set_buttons(scanning=True)
        self.app._handle_event(ScannerEvent(ui.WORKER_DONE))
        self.assertEqual(str(self.app._scan_btn.cget("state")), "normal")


class Table(WindowTestCase):

    def test_rows_sort_by_numeric_ip(self):
        self._pump(*(ScannerEvent("Device", device=_device(ip))
                     for ip in ("10.0.0.20", "10.0.0.3", "10.0.0.100")))
        self.assertEqual(self.app._tree.visible_ips(), ["10.0.0.3", "10.0.0.20", "10.0.0.100"])

    def test_updating_a_device_keeps_the_selection(self):
        self._pump(ScannerEvent("Device", device=_device("10.0.0.1")),
                   ScannerEvent("Device", device=_device("10.0.0.2")))
        self.app._tree.select("10.0.0.2")
        self._pump(ScannerEvent("Device", device=_device("10.0.0.2", "new-name", (22,))))
        self.assertEqual(self.app._tree.get_selected_ip(), "10.0.0.2")
        self.assertEqual(self.app._tree.row_values("10.0.0.2")[0], "new-name")
        self.assertEqual(self.app._tree.row_values("10.0.0.2")[COL_PORTS], "22")

    def test_only_open_ports_become_service_rows(self):
        self._pump(ScannerEvent("Device", device=_device("10.0.0.1", ports=(80, 443))))
        self.assertEqual(len(self.app._tree._tree.get_children("dev:10.0.0.1")), 2)

    def test_filter_hides_and_restores_rows(self):
        self._pump(ScannerEvent("Device", device=_device("10.0.0.1", "printer")),
                   ScannerEvent("Device", device=_device("10.0.0.2", "laptop")))
        self.app._tree.set_filter("print")
        self.assertEqual(self.app._tree.row_count(), 1)
        self.app._tree.set_filter("")
        self.assertEqual(self.app._tree.row_count(), 2)

    def test_only_open_hides_silent_hosts(self):
        self._pump(ScannerEvent("Device", device=_device("10.0.0.1", ports=(22,))),
                   ScannerEvent("Device", device=_device("10.0.0.2")))
        self.app._tree.set_filter("", only_open=True)
        self.assertEqual(self.app._tree.visible_ips(), ["10.0.0.1"])

    def test_headings_are_english_text(self):
        for i, (label, *_rest) in enumerate(ui.TREE_COLUMNS):
            heading = self.app._tree._tree.heading(f"c{i}", "text")
            self.assertTrue(heading.startswith(label))
            self.assertNotIn("col.", heading.lower())


class NewDevices(WindowTestCase):

    def test_first_scan_is_the_baseline_and_later_newcomers_are_flagged(self):
        self._finish(_device("10.0.0.1", mac="AA:00:00:00:00:01"))
        self.assertEqual(self.app._new_devices, set())
        self.app._start_scan = lambda *a, **k: None   # keep the table, no thread
        self._finish(_device("10.0.0.1", mac="AA:00:00:00:00:01"),
                     _device("10.0.0.9", mac="AA:00:00:00:00:09"))
        self.assertEqual(self.app._new_devices, {"10.0.0.9"})
        self.assertIn("new", self.app._summary_label.cget("text"))


class Changes(WindowTestCase):

    def test_devices_missing_from_the_previous_scan_are_reported_gone(self):
        self.app._last_range = "10.0.0.0/24"
        self._finish(_device("10.0.0.1", mac="AA:00:00:00:00:01"),
                     _device("10.0.0.2", mac="AA:00:00:00:00:02"))
        self.assertEqual(self.app._gone, [])
        self.app._devices.clear()
        self._finish(_device("10.0.0.1", mac="AA:00:00:00:00:01"))
        self.assertEqual([g["ip"] for g in self.app._gone], ["10.0.0.2"])
        self.assertIn("1 no longer answering", self.app._summary_label.cget("text"))

    def test_a_different_range_is_not_compared(self):
        self.app._last_range = "10.0.0.0/24"
        self._finish(_device("10.0.0.1", mac="AA:00:00:00:00:01"))
        self.app._devices.clear()
        self.app._last_range = "10.0.1.0/24"
        self._finish(_device("10.0.1.5", mac="AA:00:00:00:00:05"))
        self.assertEqual(self.app._gone, [])


class Labels(WindowTestCase):

    def test_custom_name_shows_in_the_table_and_persists(self):
        self._pump(ScannerEvent("Device", device=_device("10.0.0.3", "dlink-cam",
                                                         mac="AA:00:00:00:00:03")))
        self.app.set_label("10.0.0.3", "Garage camera", "check firmware")
        self.assertEqual(self.app._tree.row_values("10.0.0.3")[0], "Garage camera")
        saved = Settings.load().device_labels["AA:00:00:00:00:03"]
        self.assertEqual(saved, {"name": "Garage camera", "note": "check firmware"})
        self.app._tree.set_filter("garage")
        self.assertEqual(self.app._tree.row_count(), 1)

    def test_the_name_follows_the_mac_to_a_new_ip(self):
        self.app.settings.device_labels["AA:00:00:00:00:04"] = {"name": "Printer", "note": ""}
        self._pump(ScannerEvent("Device", device=_device("10.0.0.44", mac="AA:00:00:00:00:04")))
        self.assertEqual(self.app._tree.row_values("10.0.0.44")[0], "Printer")

    def test_a_corrected_type_sticks_to_the_mac_across_scans(self):
        # A sleeping TV answers only ARP and is guessed "phone" from its vendor.
        tv = _device("10.0.0.79", mac="AA:00:00:00:00:79")
        tv.category = "phone"
        self._pump(ScannerEvent("Device", device=tv))
        self.app.set_label("10.0.0.79", "", "", category="tv")
        self.assertEqual(self.app._devices["10.0.0.79"].category, "tv")
        self.assertEqual(Settings.load().device_labels["AA:00:00:00:00:79"],
                         {"name": "", "note": "", "type": "tv"})
        again = _device("10.0.0.80", mac="AA:00:00:00:00:79")      # next scan, new IP
        again.category = "phone"
        self._pump(ScannerEvent("Device", device=again))
        self.assertEqual(self.app._devices["10.0.0.80"].category, "tv")
        self.assertEqual(self.app._tree.row_values("10.0.0.80")[COL_TYPE], "TV")

    def test_clearing_both_fields_removes_the_label(self):
        self._pump(ScannerEvent("Device", device=_device("10.0.0.3", "cam")))
        self.app.set_label("10.0.0.3", "Cam")
        self.app.set_label("10.0.0.3", "", "")
        self.assertEqual(self.app._tree.row_values("10.0.0.3")[0], "cam")
        self.assertEqual(Settings.load().device_labels, {})


class WatchMode(WindowTestCase):
    """Watch mode: rescans every N minutes and warns once about each unknown device."""

    def _watch(self, minutes="15 min"):
        self.app._auto_menu.set(minutes)
        self.app._watch_chk.select()

    def test_a_complete_scan_schedules_the_next_one(self):
        self._watch()
        self._finish(_device("10.0.0.1"))
        self.assertIsNotNone(self.app._auto_job)
        self.assertIn("next scan at", self.app._status_label.cget("text"))

    def test_switching_off_cancels_the_pending_scan(self):
        self._watch()
        self._finish(_device("10.0.0.1"))
        self.app._watch_chk.deselect()
        self.app._on_auto_change()
        self.assertIsNone(self.app._auto_job)
        self.assertFalse(Settings.load().watch)

    def test_off_does_not_schedule(self):
        self.app._auto_menu.set("15 min")
        self._finish(_device("10.0.0.1"))
        self.assertIsNone(self.app._auto_job)

    def test_old_auto_rescan_setting_turns_into_watch_mode(self):
        settings_module.SETTINGS_FILE.write_text('{"auto_rescan": 30}', encoding="utf-8")
        loaded = Settings.load()
        self.assertTrue(loaded.watch)
        self.assertEqual(loaded.watch_minutes, 30)

    def test_unknown_devices_are_announced_once(self):
        sent = []
        original = ui.theme.notify
        ui.theme.notify = lambda title, text: sent.append(text)
        try:
            self._watch()
            self._finish(_device("10.0.0.1", "cam", mac="AA:BB:CC:00:00:01"))
            self._finish(_device("10.0.0.1", "cam", mac="AA:BB:CC:00:00:01"))
            self._finish(_device("10.0.0.1", "cam", mac="AA:BB:CC:00:00:01"),
                         _device("10.0.0.2", "tv", mac="AA:BB:CC:00:00:02"))
        finally:
            ui.theme.notify = original
        self.assertEqual(len(sent), 2)
        self.assertIn("cam (10.0.0.1)", sent[0])
        self.assertIn("tv (10.0.0.2)", sent[1])
        self.assertNotIn("cam", sent[1])

    def test_trust_marks_the_row_and_survives_a_restart(self):
        self._finish(_device("10.0.0.1", "cam", mac="AA:BB:CC:00:00:01"))
        self.assertEqual(self.app._tree.row_values("10.0.0.1")[COL_TRUST], "")
        self.app._watch_chk.select()
        self.app._update_summary()
        self.app._trusted["aa-bb-cc-00-00-01"] = "Door camera"
        self.app.set_label("10.0.0.1", "Door camera")
        self.assertEqual(self.app._tree.row_values("10.0.0.1")[COL_TRUST], "Trusted")
        self.assertEqual(self.app._tree.row_values("10.0.0.1")[0], "Door camera")
        saved = settings_module.SETTINGS_FILE.parent / "trusted.json"
        self.assertEqual(json.loads(saved.read_text(encoding="utf-8")),
                         {"aa-bb-cc-00-00-01": "Door camera"})
        self.app._forget_trust("10.0.0.1")
        self.assertEqual(self.app._tree.row_values("10.0.0.1")[COL_TRUST], "UNKNOWN")
        self.assertEqual(self.app._tree.row_values("10.0.0.1")[0], "Door camera")
        self.assertEqual(json.loads(saved.read_text(encoding="utf-8")), {})

    def test_this_computer_is_never_reported(self):
        sent = []
        original = ui.theme.notify
        ui.theme.notify = lambda title, text: sent.append(text)
        me = _device("10.0.0.9", "my-pc", mac="AA:BB:CC:00:00:09")
        me.category = "this_computer"
        try:
            self._watch()
            self._finish(me)
        finally:
            ui.theme.notify = original
        self.assertEqual(sent, [])
        self.assertEqual(self.app._tree.row_values("10.0.0.9")[COL_TRUST], "")

    def test_a_copied_vigia_list_names_the_devices(self):
        (settings_module.SETTINGS_FILE.parent / "trusted.json").write_text(
            '{"aa-bb-cc-00-00-01": "Living room TV"}', encoding="utf-8")
        self.app.destroy()
        self.app = ui.ScannerApp(settings=Settings(last_range="10.0.0.0/24"))
        self.app.withdraw()
        self._finish(_device("10.0.0.1", "tv", mac="AA:BB:CC:00:00:01"))
        self.assertEqual(self.app._tree.row_values("10.0.0.1")[0], "Living room TV")
        self.assertEqual(self.app._tree.row_values("10.0.0.1")[COL_TRUST], "Trusted")

    def test_renaming_a_trusted_device_renames_it_in_the_list(self):
        self._finish(_device("10.0.0.1", "cam", mac="AA:BB:CC:00:00:01"))
        self.app._trusted["aa-bb-cc-00-00-01"] = "Cam"
        self.app.set_label("10.0.0.1", "Garden camera")
        self.assertEqual(self.app._trusted, {"aa-bb-cc-00-00-01": "Garden camera"})


class AutomaticRange(WindowTestCase):
    """The range follows this computer's network until the user types one."""

    def setUp(self):
        super().setUp()
        self.app._range_is_auto = True
        self.app._detected_range = ""

    def test_detected_network_fills_the_range(self):
        self.app._on_network_detected("192.168.7.0/24")
        self.assertEqual(self.app._range_entry.get(), "192.168.7.0/24")
        self.assertIn("detected", self.app._range_info.cget("text"))

    def test_moving_to_another_network_updates_the_range(self):
        self.app._on_network_detected("192.168.7.0/24")
        self.app._on_network_detected("10.20.0.0/24")
        self.assertEqual(self.app._range_entry.get(), "10.20.0.0/24")
        self.assertIn("Network changed", self.app._status_label.cget("text"))

    def test_a_typed_range_is_never_overwritten(self):
        self.app._on_network_detected("192.168.7.0/24")
        self.app._range_entry.set("10.9.9.0/24")
        self.app._on_range_typed()
        self.app._on_network_detected("10.20.0.0/24")
        self.assertEqual(self.app._range_entry.get(), "10.9.9.0/24")

    def test_typing_the_detected_range_back_resumes_auto_mode(self):
        self.app._on_network_detected("192.168.7.0/24")
        self.app._range_entry.set("10.9.9.0/24")
        self.app._on_range_typed()
        self.app._range_entry.set("192.168.7.0/24")
        self.app._on_range_typed()
        self.app._on_network_detected("10.20.0.0/24")
        self.assertEqual(self.app._range_entry.get(), "10.20.0.0/24")

    def test_no_change_while_scanning(self):
        self.app._on_network_detected("192.168.7.0/24")
        self.app._scanning = True
        self.app._on_network_detected("10.20.0.0/24")
        self.assertEqual(self.app._range_entry.get(), "192.168.7.0/24")
        self.app._scanning = False


class Options(WindowTestCase):

    def test_custom_profile_builds_a_request_with_typed_ports(self):
        self.app._profile_menu.set("Custom ports")
        self.app._on_profile_change()
        self.app._ports_entry.delete(0, "end")
        self.app._ports_entry.insert(0, "22, 80, 8000-8002")
        request = self.app._build_request("10.0.0.1")
        self.assertEqual(request.ports, (22, 80, 8000, 8001, 8002))
        self.assertTrue(request.scan_ports_enabled)

    def test_ping_sweep_profile_skips_ports(self):
        self.app._profile_menu.set("Ping sweep only")
        self.app._on_profile_change()
        request = self.app._build_request("10.0.0.0/24")
        self.assertFalse(request.scan_ports_enabled)

    def test_favorites_persist(self):
        self._pump(ScannerEvent("Device", device=_device("10.0.0.7")))
        self.app._toggle_favorite("10.0.0.7")
        self.assertEqual(Settings.load().favorites, ["10.0.0.7"])
        self.assertEqual(len(self.app._favs_list.get_children()), 1)


class NativeWindow(WindowTestCase):
    """The window is plain Tk/ttk now: no customtkinter, native theme."""

    def test_no_customtkinter_anywhere(self):
        import sys as _sys
        self.assertNotIn("customtkinter", _sys.modules)
        self.assertIsInstance(self.app, __import__("tkinter").Tk)

    def test_property_grid_shows_the_selected_device(self):
        self._pump(ScannerEvent("Device", device=_device("10.0.0.5", "nas", (445,),
                                                         vendor="Synology")))
        self.app._tree.select("10.0.0.5")
        self.app._on_device_selected("10.0.0.5")
        self.assertEqual(self.app._detail.value_of("Manufacturer"), "Synology")
        self.assertEqual(self.app._detail.value_of("IP address"), "10.0.0.5")

    def test_properties_panel_can_be_hidden_and_restored(self):
        self.app._toggle_detail()
        self.assertNotIn(str(self.app._detail), self.app._paned.panes())
        self.app._toggle_detail()
        self.assertIn(str(self.app._detail), self.app._paned.panes())

    def test_shares_appear_under_the_device(self):
        self._pump(ScannerEvent("Device", device=_device("10.0.0.5", ports=(445,))))
        self.app._show_shares("10.0.0.5", [("Public", "Disk", ""), ("Scans", "Disk", "")], "")
        children = self.app._tree._tree.get_children("dev:10.0.0.5")
        self.assertIn("share:10.0.0.5:Public", children)
        self.assertEqual(sum(c.startswith("svc:") for c in children), 1)
        # a later update of the device keeps its shares
        self._pump(ScannerEvent("Device", device=_device("10.0.0.5", "nas", (445,))))
        self.assertIn("share:10.0.0.5:Scans", self.app._tree._tree.get_children("dev:10.0.0.5"))

    def test_copy_selected_rows_as_tab_separated_text(self):
        self._pump(ScannerEvent("Device", device=_device("10.0.0.1", "a")),
                   ScannerEvent("Device", device=_device("10.0.0.2", "b")))
        self.app._select_all()
        self.app._copy_selected()
        lines = self.app.clipboard_get().splitlines()
        self.assertEqual(len(lines), 3)
        self.assertTrue(lines[0].startswith("Name\tTrust\tIP"))
        self.assertEqual(self.app._tree.get_selected_ips(), ["10.0.0.1", "10.0.0.2"])

    def test_bulk_context_menu_for_several_devices(self):
        self._pump(ScannerEvent("Device", device=_device("10.0.0.1")),
                   ScannerEvent("Device", device=_device("10.0.0.2")))
        menu = __import__("tkinter").Menu(self.app, tearoff=0)
        self.app._fill_device_menu(menu, ["10.0.0.1", "10.0.0.2"])
        labels = [menu.entrycget(i, "label") for i in range(menu.index("end") + 1)
                  if menu.type(i) != "separator"]
        self.assertIn("Rescan 2 devices", labels)
        self.assertIn("Copy 2 rows", labels)

    def test_single_device_menu_disables_what_does_not_apply(self):
        self._pump(ScannerEvent("Device", device=_device("10.0.0.1", ports=(22,))))
        menu = __import__("tkinter").Menu(self.app, tearoff=0)
        self.app._fill_device_menu(menu, ["10.0.0.1"])
        open_with = self.app.nametowidget(menu.entrycget("Open with", "menu"))
        self.assertEqual(str(open_with.entrycget("SSH", "state")), "normal")
        self.assertEqual(str(open_with.entrycget("Remote Desktop (RDP)", "state")), "disabled")

    def test_saved_results_can_be_reopened(self):
        from weftscan.actions.exporter import export_json
        path = Path(self._tmp.name) / "results.json"
        export_json([_device("10.0.0.8", "printer", (9100,))], path,
                    {"range": "10.0.0.0/24"})
        self.assertTrue(self.app.load_results(str(path)))
        self.assertEqual(self.app._tree.visible_ips(), ["10.0.0.8"])
        self.assertEqual(self.app._range_entry.get(), "10.0.0.0/24")

    def test_range_history_is_remembered(self):
        self.app._range_entry.set("10.9.0.0/24")
        self.app._save_options()
        self.assertEqual(Settings.load().range_history[0], "10.9.0.0/24")
        self.assertIn("10.9.0.0/24", self.app._range_entry.cget("values"))


@unittest.skipUnless(_GUI, "the interface needs tkinter")
class PureHelpers(unittest.TestCase):

    def test_device_row_has_one_cell_per_column(self):
        self.assertEqual(len(ui.device_row(_device("10.0.0.1"))), len(ui.TREE_COLUMNS))

    def test_filter_searches_vendor_and_ports(self):
        device = _device("10.0.0.1", vendor="Hikvision", ports=(554,))
        self.assertTrue(ui.matches_filter(device, "hikv"))
        self.assertTrue(ui.matches_filter(device, "554"))
        self.assertFalse(ui.matches_filter(device, "cisco"))


@unittest.skipUnless(_GUI, "the interface needs tkinter")
class Weave(WindowTestCase):
    """The address map drawn as a weave: hits follow the drawn stitches."""

    def _weave(self, count):
        from weftscan.interface.widgets import AddressMap

        weave = AddressMap(self.app)
        weave.place(x=0, y=0, width=1280)
        self.app.update_idletasks()
        addresses = [f"10.0.{i // 256}.{i % 256}" for i in range(count)]
        weave.set_range(addresses)
        return weave, addresses

    def test_a_raised_stitch_picks_its_own_row(self):
        weave, addresses = self._weave(256)
        upper, lower = addresses[0], addresses[weave.PER_ROW]
        weave.set_device(upper, "online")
        weave.set_device(lower, "risk")
        x0, y0, x1, _y1 = weave.coords(weave._cells[lower])
        # The top edge of the lower stitch stands out into the row above.
        self.assertEqual(weave._address_at((x0 + x1) / 2, y0 + 0.5), lower)

    def test_answering_raises_and_dyes_the_stitch(self):
        weave, addresses = self._weave(16)
        ip = addresses[1]
        before = weave.coords(weave._cells[ip])
        weave.set_device(ip, "danger")
        after = weave.coords(weave._cells[ip])
        self.assertLess(after[1], before[1])
        self.assertGreater(after[3], before[3])
        from weftscan.interface import theme
        self.assertEqual(weave.itemcget(weave._cells[ip], "fill"), theme.PALETTE.danger)


if __name__ == "__main__":
    unittest.main()


class ScheduleAndRouter(WindowTestCase):

    def test_schedule_dialog_creates_the_task_and_remembers_the_choice(self):
        from unittest import mock
        from weftscan.interface import schedule_dialog
        with mock.patch.object(schedule_dialog.schedule, "apply",
                               return_value=(True, "")) as apply:
            dialog = schedule_dialog.ScheduleDialog(self.app, self.app.settings, "10.0.0.0/24",
                                                    self.app._set_status)
            dialog.frequency.set(dialog._labels["daily"])
            dialog.time.delete(0, "end")
            dialog.time.insert(0, "07:30")
            dialog.save()
        apply.assert_called_once_with("daily", "07:30", "10.0.0.0/24", "", "en", "MON")
        self.assertEqual((self.app.settings.schedule, self.app.settings.schedule_time),
                         ("daily", "07:30"))

    def test_weekly_scan_on_a_chosen_day(self):
        from unittest import mock
        from weftscan.interface import schedule_dialog
        with mock.patch.object(schedule_dialog.schedule, "apply", return_value=(True, "")) as apply:
            dialog = schedule_dialog.ScheduleDialog(self.app, self.app.settings, "", lambda _t: None)
            self.assertIn("disabled", dialog.day.state())          # off: no day to pick
            dialog.frequency.set(dialog._labels["weekly"])
            dialog._sync_day()
            self.assertNotIn("disabled", dialog.day.state())
            dialog.day.set(dialog._days["FRI"])
            dialog.save()
        self.assertEqual(apply.call_args.args[-1], "FRI")
        self.assertEqual(self.app.settings.schedule_day, "FRI")

    def test_refused_schedule_keeps_the_dialog_open(self):
        from unittest import mock
        from weftscan.interface import schedule_dialog
        with mock.patch.object(schedule_dialog.schedule, "apply", return_value=(False, "bad")), \
                mock.patch.object(schedule_dialog.messagebox, "showerror") as error:
            dialog = schedule_dialog.ScheduleDialog(self.app, self.app.settings, "", lambda _t: None)
            dialog.frequency.set(dialog._labels["weekly"])
            dialog.save()
        error.assert_called_once()
        self.assertTrue(dialog.winfo_exists())
        self.assertEqual(self.app.settings.schedule, "off")

    def test_router_page_prefers_the_announced_admin_address(self):
        from unittest import mock
        from weftscan.interface import menus
        router = _device("10.0.0.1", ports=(80,))
        router.details["Admin page"] = "http://10.0.0.1:8080/admin"
        self._finish(router)
        with mock.patch.object(menus, "default_gateway", return_value="10.0.0.1"), \
                mock.patch.object(menus.webbrowser, "open") as browser:
            self.app._open_router_page()
        browser.assert_called_once_with("http://10.0.0.1:8080/admin")
        with mock.patch.object(menus, "default_gateway", return_value="10.0.0.1"), \
                mock.patch.object(menus, "open_web") as web:
            router.details.clear()
            self.app._open_router_page()
        web.assert_called_once_with("10.0.0.1", 80)


class HelpMenu(WindowTestCase):

    def test_update_found_offers_the_download_page(self):
        from unittest import mock
        from weftscan.interface import menus
        with mock.patch.object(menus.messagebox, "askyesno", return_value=True) as ask, \
                mock.patch.object(menus.webbrowser, "open") as browser:
            self.app._show_update("9.9.9", quiet=True)
        self.assertIn("9.9.9", ask.call_args.args[1])
        browser.assert_called_once_with(menus.RELEASES_PAGE)

    def test_quiet_check_says_nothing_without_news(self):
        from unittest import mock
        from weftscan.interface import menus
        with mock.patch.object(menus.messagebox, "showinfo") as info, \
                mock.patch.object(menus.messagebox, "askyesno") as ask:
            self.app._show_update("", quiet=True)
            self.app._show_update(None, quiet=True)
            ask.assert_not_called()
            info.assert_not_called()
            self.app._show_update(None, quiet=False)       # asked by hand: say it failed
        self.assertIn("GitHub", info.call_args.args[1])

    def test_bug_report_has_version_and_log_tail(self):
        from unittest import mock
        from weftscan.interface import menus
        from weftscan.core.models import APP_VERSION
        log_dir = Path(self._tmp.name)
        (log_dir / menus.LOG_NAME).write_text("line 1\nERROR boom\n", encoding="utf-8")
        with mock.patch.object(menus, "data_dir", return_value=log_dir):
            text = self.app.bug_report_text()
        self.assertIn(f"WeftScan {APP_VERSION}", text)
        self.assertTrue(text.endswith("ERROR boom"))

    def test_an_error_in_a_callback_is_logged_not_fatal(self):
        try:
            raise ValueError("boom")
        except ValueError as exc:
            with self.assertLogs("weftscan.interface.ui", "ERROR"):
                self.app.report_callback_exception(type(exc), exc, exc.__traceback__)
