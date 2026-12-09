"""Guards the packaging entry point.

PyInstaller runs its entry script as top-level ``__main__`` with no package
context. Pointing it straight at ``openvncviewer/__main__.py`` therefore builds
an executable that dies instantly on ``from . import __version__`` — and only a
full build would reveal it. Running the entry script as a subprocess reproduces
that context cheaply.
"""

import os
import pathlib
import subprocess
import sys
import unittest

ROOT = pathlib.Path(__file__).resolve().parent.parent
ENTRY = ROOT / "packaging" / "entry.py"


class PackagingEntryPointTest(unittest.TestCase):
    def test_entry_script_runs_without_a_package_context(self):
        self.assertTrue(ENTRY.is_file(), f"missing entry script: {ENTRY}")
        # --version exits inside argparse, before any GUI is created.
        result = subprocess.run([sys.executable, str(ENTRY), "--version"],
                                capture_output=True, text=True, timeout=120)
        self.assertEqual(result.returncode, 0,
                         f"entry script failed:\n{result.stderr}")
        self.assertIn("openvncviewer", result.stdout.lower())

    def test_spec_uses_the_entry_script(self):
        spec = (ROOT / "packaging" / "openvncviewer.spec").read_text()
        self.assertIn('"entry.py"', spec,
                      "the spec must build from packaging/entry.py")


class IconTest(unittest.TestCase):
    """The icon must load, and travel with both the exe and the package."""

    def test_the_icon_has_every_size_it_was_drawn_at(self):
        os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
        from PySide6.QtGui import QIcon
        from PySide6.QtWidgets import QApplication

        from openvncviewer.__main__ import ICON

        QApplication.instance() or QApplication([])
        sizes = {size.width() for size in QIcon(str(ICON)).availableSizes()}
        self.assertEqual(sizes, {16, 20, 24, 32, 40, 48, 64, 128, 256})

    def test_the_build_and_the_package_both_carry_it(self):
        spec = (ROOT / "packaging" / "openvncviewer.spec").read_text()
        self.assertIn("icon=ICON", spec, "the exe would get no icon")
        self.assertIn('datas=[(ICON, "openvncviewer")]', spec,
                      "the window would get no icon in the exe")
        pyproject = (ROOT / "pyproject.toml").read_text()
        self.assertIn('openvncviewer = ["app.ico"]', pyproject)


if __name__ == "__main__":
    unittest.main()
