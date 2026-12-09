# OpenVNCViewer - multi-tab VNC viewer for macOS Screen Sharing and VNC servers.
# Copyright (C) 2026 The OpenVNCViewer contributors
#
# This program is free software: you can redistribute it and/or modify it
# under the terms of the GNU General Public License as published by the Free
# Software Foundation, either version 3 of the License, or (at your option)
# any later version.
#
# This program is distributed in the hope that it will be useful, but WITHOUT
# ANY WARRANTY; without even the implied warranty of MERCHANTABILITY or
# FITNESS FOR A PARTICULAR PURPOSE. See the GNU General Public License for
# more details.
#
# You should have received a copy of the GNU General Public License along
# with this program. If not, see <https://www.gnu.org/licenses/>.
"""Entry point: python -m openvncviewer [--host HOST] [--port PORT] [--user USER]"""

import argparse
from pathlib import Path
import sys

from PySide6.QtCore import QSettings, Qt
from PySide6.QtGui import QIcon
from PySide6.QtWidgets import QApplication

from . import __version__
from .ui import WHEEL_SPEED_DEFAULT, MainWindow, default_history_path

DEFAULT_PORT = 5900
# Drawn by tools/make-icon.ps1. Beside this file both from source and in the
# PyInstaller build, which bundles it as data.
ICON = Path(__file__).with_name("app.ico")


def follow_dark_mode(app):
    """Use Fusion while Windows is in dark mode, where Qt would stay light.

    windowsvista, Qt's default style on Windows 10, draws with the native
    theme, which has no dark variant, so it ignores dark mode. Fusion has a
    dark palette. windows11, the default on Windows 11, already follows dark
    mode, and so does any style chosen with -style, so those are left alone.
    """
    native = app.style().name()
    if native != "windowsvista":
        return

    def apply(scheme):
        app.setStyle("Fusion" if scheme == Qt.ColorScheme.Dark else native)

    apply(app.styleHints().colorScheme())
    # Follows the Windows setting when it is changed while the viewer is open.
    app.styleHints().colorSchemeChanged.connect(apply)


def main():
    parser = argparse.ArgumentParser(
        prog="openvncviewer",
        description="Multi-tab VNC viewer for macOS Screen Sharing and "
                    "standard VNC servers, scaled to the window")
    parser.add_argument("--host", default="", help="hostname or IP of the Mac")
    parser.add_argument("--port", type=int, default=DEFAULT_PORT,
                        help=f"VNC port (default: {DEFAULT_PORT})")
    parser.add_argument("--user", default="", help="macOS account name")
    parser.add_argument("--version", action="version",
                        version=f"openvncviewer {__version__}")
    args = parser.parse_args()

    # The password is deliberately not a command-line option: it would end up
    # in shell history and in the process list.
    app = QApplication(sys.argv)
    app.setApplicationName("OpenVNCViewer")
    app.setApplicationVersion(__version__)
    app.setWindowIcon(QIcon(str(ICON)))
    follow_dark_mode(app)

    settings = QSettings(str(default_history_path().with_name("interface.ini")),
                         QSettings.IniFormat)
    window = MainWindow(settings=settings)
    window.last_connection = (args.host, args.port, args.user,
                              WHEEL_SPEED_DEFAULT)
    window.show()
    return app.exec()


if __name__ == "__main__":
    sys.exit(main())
