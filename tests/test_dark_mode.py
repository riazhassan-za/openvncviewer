"""Windows 10's default style ignores dark mode, so the viewer swaps it."""

import os
import unittest
from unittest import mock

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import Qt  # noqa: E402

from openvncviewer.__main__ import follow_dark_mode  # noqa: E402


def fake_app(style, scheme):
    """Just enough of QApplication, so no test changes the real app's style."""
    app = mock.Mock()
    app.style.return_value.name.return_value = style
    app.styleHints.return_value.colorScheme.return_value = scheme
    return app


def scheme_changed(app):
    """The slot follow_dark_mode connected to colorSchemeChanged."""
    return app.styleHints.return_value.colorSchemeChanged.connect.call_args[0][0]


class FollowDarkModeTest(unittest.TestCase):
    def test_windows_10_in_dark_mode_switches_to_fusion(self):
        app = fake_app("windowsvista", Qt.ColorScheme.Dark)
        follow_dark_mode(app)
        app.setStyle.assert_called_once_with("Fusion")

    def test_windows_10_in_light_mode_keeps_the_native_style(self):
        app = fake_app("windowsvista", Qt.ColorScheme.Light)
        follow_dark_mode(app)
        app.setStyle.assert_called_once_with("windowsvista")

    def test_changing_the_windows_setting_while_open_switches_both_ways(self):
        app = fake_app("windowsvista", Qt.ColorScheme.Light)
        follow_dark_mode(app)
        scheme_changed(app)(Qt.ColorScheme.Dark)
        scheme_changed(app)(Qt.ColorScheme.Light)
        self.assertEqual([c.args[0] for c in app.setStyle.call_args_list],
                         ["windowsvista", "Fusion", "windowsvista"])

    def test_styles_that_already_follow_dark_mode_are_left_alone(self):
        for style in ("windows11", "fusion"):
            with self.subTest(style=style):
                app = fake_app(style, Qt.ColorScheme.Dark)
                follow_dark_mode(app)
                app.setStyle.assert_not_called()
                app.styleHints.return_value.colorSchemeChanged.connect \
                    .assert_not_called()


if __name__ == "__main__":
    unittest.main()
