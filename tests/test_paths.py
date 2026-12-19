import tempfile
import unittest
from pathlib import Path

from weftscan.core.paths import PORTABLE_FOLDER, data_dir


class DataDirTests(unittest.TestCase):
    def test_portable_folder_next_to_the_exe_wins(self):
        with tempfile.TemporaryDirectory() as folder:
            exe = str(Path(folder, "WeftScan.exe"))
            self.assertEqual(data_dir(exe, frozen=True), Path.home() / ".weftscan")
            Path(folder, PORTABLE_FOLDER).mkdir()
            self.assertEqual(data_dir(exe, frozen=True),
                             Path(folder, PORTABLE_FOLDER).resolve())

    def test_running_from_source_never_goes_portable(self):
        with tempfile.TemporaryDirectory() as folder:
            Path(folder, PORTABLE_FOLDER).mkdir()
            self.assertEqual(data_dir(str(Path(folder, "python.exe")), frozen=False),
                             Path.home() / ".weftscan")


if __name__ == "__main__":
    unittest.main()
