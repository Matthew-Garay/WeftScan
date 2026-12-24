import unittest

from weftscan.actions import schedule


class ScheduleTests(unittest.TestCase):
    def test_frozen_command_runs_the_exe_quietly_into_history_and_a_report(self):
        command = schedule.scan_command("192.168.1.0/24", "D:\\Reports\\", "es",
                                        executable="C:\\Apps\\WeftScan.exe", frozen=True)
        self.assertEqual(command, '"C:\\Apps\\WeftScan.exe" "192.168.1.0/24" -q --save-history '
                                  '--lang es --report-dir "D:\\Reports"')

    def test_empty_target_and_folder_are_left_out(self):
        command = schedule.scan_command("", "", executable="C:\\W.exe", frozen=True)
        self.assertEqual(command, '"C:\\W.exe" -q --save-history --lang en')

    def test_create_command(self):
        args = schedule.create_command("weekly", "7:05", "x", "SAT")
        self.assertEqual(args[args.index("/SC"):], ["/SC", "WEEKLY", "/D", "SAT",
                                                     "/ST", "07:05", "/TR", "x"])
        self.assertIn("DAILY", schedule.create_command("daily", "23:59", "x"))

    def test_bad_input_is_refused(self):
        for case in (("daily", "24:00", "x"), ("daily", "8", "x"),
                                       ("hourly", "08:00", "x"), ("weekly", "08:00", "x", "XYZ"), ("daily", "08:00", "x" * 300)):
            with self.assertRaises(ValueError):
                schedule.create_command(*case)

    def test_a_range_the_scanner_would_reject_never_reaches_the_task(self):
        from unittest import mock
        with mock.patch.object(schedule, "run_command") as run:
            for target in ("not a range", '10.0.0.1" -o C:\\x.json', "--help"):
                self.assertEqual(schedule.apply("daily", "08:00", target, ""),
                                 (False, "Invalid range"))
        run.assert_not_called()


if __name__ == "__main__":
    unittest.main()
