"""Changing the interface language without restarting and without losing state.

Settings › Language used to save the choice and restart the program, which
stopped the monitor and dropped the results. The window now rebuilds its
widgets in place; these tests pin what must survive the rebuild.
"""

import queue
import tempfile
import tkinter as tk
import unittest
from pathlib import Path

from weftscan import i18n

try:
    from weftscan.interface import theme
    from weftscan.interface.monitor_tab import MonitorTab
    from weftscan.interface.tools_tab import ToolsTab
    _GUI = True
except Exception:  # pragma: no cover - no tkinter, no interface
    _GUI = False


@unittest.skipUnless(_GUI, "the interface needs tkinter")
class TabTestCase(unittest.TestCase):

    def setUp(self):
        try:
            self.root = tk.Tk()
        except tk.TclError as exc:  # pragma: no cover - CI without a display
            self.skipTest(f"no display: {exc}")
        self.root.withdraw()
        theme.setup_style(self.root)
        self.icons = theme.Icons()

    def tearDown(self):
        i18n.set_language("en")
        self.root.destroy()


class MonitorHandover(TabTestCase):

    def test_engine_log_and_hosts_survive(self):
        old = MonitorTab(self.root, self.icons)
        old.add_host("10.0.0.9", label="NAS", start=False, category="storage")
        old._log_line("first check")
        state = old.handover()
        old_job = old._job
        old.destroy()

        new = MonitorTab(self.root, self.icons, state=state)
        try:
            self.assertIs(new.monitor, state["monitor"])
            self.assertIs(new._events, state["events"])
            self.assertEqual([row["ip"] for row in new.monitor.snapshot()], ["10.0.0.9"])
            self.assertEqual(new._categories, {"10.0.0.9": "storage"})
            self.assertIn("first check", new._log.get("1.0", "end"))
            # The destroyed tab's refresh job must not fire on dead widgets.
            self.assertNotIn(old_job, self.root.tk.call("after", "info"))
        finally:
            new.shutdown()


class ToolsHandover(TabTestCase):

    def test_running_tool_reports_to_the_new_tab(self):
        from weftscan.nettools.tools import ToolResult

        old = ToolsTab(self.root)
        old.select_tool("Subnet calculator")
        old._write("earlier output\n")
        old._running = True                       # a tool still working in its thread
        state = old.handover()
        old.destroy()

        new = ToolsTab(self.root, state=state)
        self.assertEqual(new._tool.name, "Subnet calculator")
        self.assertTrue(new.running)
        self.assertIn("earlier output", new.console_text())
        tool = new._tool
        state["results"].put((tool, ToolResult(name=tool.name, output="late result"), 0.1))
        new._poll()
        self.assertIn("late result", new.console_text())
        self.assertFalse(new.running)
        new.destroy()


if __name__ == "__main__":
    unittest.main()
