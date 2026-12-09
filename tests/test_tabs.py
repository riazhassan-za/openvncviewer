"""Tabs: each session runs on its own, and the window serves the one in front.

What a process has one of - the keyboard hook, the Windows clipboard, error
dialogs - must follow the tab in front, and nothing one tab does (a drop, a
redial, a disconnect) may reach another.
"""

import os
from pathlib import Path
import tempfile
import threading
import unittest
from unittest import mock

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QEvent, Qt  # noqa: E402
from PySide6.QtGui import QKeyEvent  # noqa: E402
from PySide6.QtWidgets import QApplication, QMessageBox  # noqa: E402

from openvncviewer import ui as ui_module  # noqa: E402
from openvncviewer.history import ServerHistory  # noqa: E402
from openvncviewer.rfb import RFBClient  # noqa: E402
from openvncviewer.ui import RECONNECT_DELAYS_MS, MainWindow  # noqa: E402

REMOTE_W, REMOTE_H = 64, 48


def setUpModule():
    # The real hook is system-wide; test_keyhook covers it.
    patcher = mock.patch("openvncviewer.ui.KeyboardHook")
    patcher.start()
    unittest.addModuleCleanup(patcher.stop)


class FakeClient:
    """Opens no socket; records what the window asks of it."""

    def __init__(self, host, port, username, password, **callbacks):
        self.host = host
        self.desktop_name = f"{host} desktop"
        self.width, self.height = REMOTE_W, REMOTE_H
        self.framebuffer = bytearray(REMOTE_W * REMOTE_H * 4)
        self.was_connected = False
        self.auth_failed = False
        self.stopped = False
        self.paused = False
        self.clipboard = []

    def start(self):
        pass

    def stop(self):
        self.stopped = True

    def set_paused(self, paused):
        self.paused = paused

    def send_clipboard(self, text):
        self.clipboard.append(text)
        return True


class TabsTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.history = ServerHistory(Path(directory.name) / "servers.json")

        original = ui_module.RFBClient
        ui_module.RFBClient = FakeClient
        self.addCleanup(setattr, ui_module, "RFBClient", original)

        self.warning = self.patch(QMessageBox, "warning")
        self.question = self.patch(QMessageBox, "question",
                                   return_value=QMessageBox.Yes)
        self.clipboard = self.patch(QApplication, "clipboard")
        self.clipboard.return_value.text.return_value = ""

        self.window = MainWindow()
        self.window.history = self.history
        self.window.host_panel.history = self.history
        self.window._key_hook = self.hook = mock.Mock()
        self.addCleanup(self.window.close)

    def patch(self, target, name, **kwargs):
        patcher = mock.patch.object(target, name, **kwargs)
        self.addCleanup(patcher.stop)
        return patcher.start()

    def open(self, host, new_tab=True, **settings):
        """Connect host in a new tab and bring it up."""
        self.window.connect_to(host, 5900, "", "", new_tab=new_tab, **settings)
        session = self.window.session
        session.client.was_connected = True
        session._on_resize(REMOTE_W, REMOTE_H)
        return session

    # ----------------------------------------------------------- independence

    def test_a_new_tab_leaves_the_first_session_running(self):
        first = self.open("one.local")
        second = self.open("two.local")
        self.assertIsNot(first, second)
        self.assertEqual(self.window.tabs.count(), 2)
        self.assertFalse(first.client.stopped)
        self.assertIs(self.window.session, second)

    def test_an_idle_tab_in_front_is_used_rather_than_left_empty(self):
        session = self.open("one.local")
        self.assertIs(session, self.window.sessions()[0])
        self.assertEqual(self.window.tabs.count(), 1)

    def test_opening_in_the_current_tab_replaces_its_session(self):
        first = self.open("one.local")
        old_client = first.client
        self.open("two.local", new_tab=False)
        self.assertEqual(self.window.tabs.count(), 1)
        self.assertTrue(old_client.stopped)
        self.assertEqual(first.host, "two.local")

    def test_a_drop_in_one_tab_redials_only_that_tab(self):
        first = self.open("one.local", auto_reconnect=True)
        second = self.open("two.local", auto_reconnect=True)
        first._on_disconnect("link lost")
        self.assertTrue(first._reconnect_timer.isActive())
        self.assertEqual(first._reconnect_timer.interval(), RECONNECT_DELAYS_MS[0])
        self.assertFalse(second._reconnect_timer.isActive())
        self.assertFalse(second.client.stopped)

    def test_a_background_redial_stays_paused(self):
        first = self.open("one.local", auto_reconnect=True)
        self.open("two.local")
        first._on_disconnect("link lost")
        first._retry_connection()
        self.assertTrue(first.client.paused)

    # ---------------------------------------------------- the tab in front

    def test_only_the_tab_in_front_gets_screen_updates(self):
        first = self.open("one.local")
        second = self.open("two.local")
        self.assertTrue(first.client.paused)
        self.assertFalse(second.client.paused)

        self.window.tabs.setCurrentWidget(first)
        self.assertFalse(first.client.paused)
        self.assertTrue(second.client.paused)

    def test_the_clipboard_goes_only_to_the_tab_in_front(self):
        first = self.open("one.local")
        second = self.open("two.local")
        self.clipboard.return_value.text.return_value = "copied"
        self.window._on_local_clipboard()
        self.assertEqual(first.client.clipboard, [])
        self.assertEqual(second.client.clipboard, ["copied"])

    def test_a_tab_brought_to_the_front_is_offered_the_clipboard(self):
        first = self.open("one.local")
        self.open("two.local")
        self.clipboard.return_value.text.return_value = "copied meanwhile"
        self.window.tabs.setCurrentWidget(first)
        self.assertEqual(first.client.clipboard, ["copied meanwhile"])

    def test_a_tab_behind_does_not_write_the_clipboard(self):
        first = self.open("one.local")
        self.open("two.local")
        first._on_remote_clipboard("from the background")
        self.clipboard.return_value.setText.assert_not_called()

    def test_the_keyboard_hook_follows_the_tab_in_front(self):
        first = self.open("one.local", send_alt_shortcuts=False)
        self.open("two.local", send_alt_shortcuts=True)
        self.assertTrue(self.hook.install.called)

        self.hook.reset_mock()
        self.window.tabs.setCurrentWidget(first)
        self.hook.uninstall.assert_called()
        self.hook.install.assert_not_called()

    def test_title_and_status_follow_the_tab_in_front(self):
        first = self.open("one.local")
        self.open("two.local")
        self.assertIn("two.local", self.window.windowTitle())
        self.window.tabs.setCurrentWidget(first)
        self.assertIn("one.local", self.window.windowTitle())
        self.assertIn("one.local", self.window.status.text())

    # ---------------------------------------------------------- failures

    def test_a_background_failure_waits_until_its_tab_is_seen(self):
        first = self.open("one.local")
        self.open("two.local")
        first._on_disconnect("refused")
        self.warning.assert_not_called()
        bar = self.window.tabs.tabBar()
        self.assertFalse(self.window.tabs.tabIcon(0).isNull())
        self.assertEqual(bar.tabTextColor(0), Qt.red)

        self.window.tabs.setCurrentWidget(first)
        self.warning.assert_called_once()
        self.assertIn("refused", self.warning.call_args.args)
        self.assertTrue(self.window.tabs.tabIcon(0).isNull())

    def test_a_failure_in_front_is_shown_at_once(self):
        session = self.open("one.local")
        session._on_disconnect("refused")
        self.warning.assert_called_once()

    # ------------------------------------------------------------ sidebar

    def test_double_click_switches_to_the_servers_tab(self):
        first = self.open("one.local")
        second = self.open("two.local")
        client = first.client
        self.window._on_panel_connect_requested("one.local", 5900, "")
        self.assertIs(self.window.session, first)
        self.assertIs(first.client, client, "reconnected instead of switching")
        self.assertEqual(self.window.tabs.count(), 2)
        self.assertFalse(second.client.stopped)

    def test_double_click_redials_its_tab_if_that_has_ended(self):
        first = self.open("one.local")
        self.open("two.local")
        first._on_disconnect("refused")  # retries spent; the tab remains
        self.window._on_panel_connect_requested("one.local", 5900, "")
        self.assertIs(self.window.session, first)
        self.assertIsNotNone(first.client)
        self.assertEqual(self.window.tabs.count(), 2)

    def test_double_click_opens_a_new_tab_for_a_server_without_one(self):
        self.open("one.local")
        self.window._on_panel_connect_requested("two.local", 5900, "")
        self.assertEqual(self.window.tabs.count(), 2)
        self.assertEqual(self.window.session.host, "two.local")

    def test_open_in_new_tab_allows_a_second_tab_on_one_server(self):
        self.open("one.local")
        self.window._on_panel_connect_requested("one.local", 5900, "", "new")
        self.assertEqual(self.window.tabs.count(), 2)
        self.assertEqual([s.host for s in self.window.sessions()],
                         ["one.local", "one.local"])

    def test_every_connected_server_is_highlighted(self):
        self.history.remember("one.local", 5900)
        self.history.remember("two.local", 5900)
        self.open("one.local")
        self.open("two.local")
        panel = self.window.host_panel
        styles = {panel.list_widget.item(i).data(Qt.UserRole)["host"]:
                  panel.list_widget.item(i).background().style()
                  for i in range(panel.list_widget.count())}
        self.assertEqual(styles, {"one.local": Qt.SolidPattern,
                                  "two.local": Qt.SolidPattern})

    # ----------------------------------------------------- closing, the bar

    def test_closing_a_tab_ends_its_session(self):
        first = self.open("one.local")
        client = first.client
        self.open("two.local")
        self.window.close_tab(0)
        self.assertTrue(client.stopped)
        self.assertEqual(self.window.tabs.count(), 1)
        self.assertEqual(self.window.session.host, "two.local")

    def test_the_last_tab_stays_as_an_empty_one(self):
        session = self.open("one.local")
        client = session.client
        self.window.close_tab(0)
        self.assertTrue(client.stopped)
        self.assertEqual(self.window.tabs.count(), 1)
        self.assertEqual(self.window.status.text(), "Not connected")

    def test_closing_the_window_with_several_sessions_asks_first(self):
        first = self.open("one.local")
        self.open("two.local")
        self.question.return_value = QMessageBox.No
        self.assertFalse(self.window.close())
        self.assertFalse(first.client.stopped)

        self.question.return_value = QMessageBox.Yes
        client = first.client
        self.assertTrue(self.window.close())
        self.assertTrue(client.stopped)

    def test_closing_with_one_session_does_not_ask(self):
        self.open("one.local")
        self.window.close()
        self.question.assert_not_called()

    def test_the_tab_bar_shows_only_for_several_tabs_outside_full_screen(self):
        bar = self.window.tabs.tabBar()
        self.open("one.local")
        self.assertTrue(bar.isHidden())
        self.open("two.local")
        self.assertFalse(bar.isHidden())
        self.window.fullscreen_action.setChecked(True)
        self.assertTrue(bar.isHidden())
        self.window.fullscreen_action.setChecked(False)
        self.assertFalse(bar.isHidden())

    def test_a_reordered_tab_keeps_its_session_and_its_failure_mark(self):
        first = self.open("one.local")
        second = self.open("two.local")
        first._on_disconnect("refused")
        self.window.tabs.tabBar().moveTab(0, 1)
        self.assertEqual(self.window.sessions(), [second, first])
        self.assertFalse(self.window.tabs.tabIcon(1).isNull())
        self.window.close_tab(1)
        self.assertEqual(self.window.sessions(), [second])

    def test_ctrl_alt_page_keys_step_through_the_tabs(self):
        first = self.open("one.local")
        second = self.open("two.local")
        self.window.next_tab_action.trigger()
        self.assertIs(self.window.session, first)
        self.window.previous_tab_action.trigger()
        self.assertIs(self.window.session, second)

    def test_the_remote_view_leaves_the_tab_keys_to_the_window(self):
        session = self.open("one.local")
        both = Qt.ControlModifier | Qt.AltModifier
        switch = QKeyEvent(QEvent.ShortcutOverride, Qt.Key_PageDown, both)
        self.assertFalse(session.view.event(switch) and switch.isAccepted())
        other = QKeyEvent(QEvent.ShortcutOverride, Qt.Key_PageDown,
                          Qt.ControlModifier)
        self.assertTrue(session.view.event(other))


class PauseTest(unittest.TestCase):
    """RFBClient stops asking for updates while paused, and catches up."""

    def client(self):
        instance = RFBClient.__new__(RFBClient)
        instance._pause_lock = threading.Lock()
        instance._paused = False
        instance._update_missed = False
        instance._ready = True
        instance.requests = []
        instance.request_update = (
            lambda incremental=True: instance.requests.append(incremental))
        return instance

    def test_unpaused_requests_go_out(self):
        client = self.client()
        client._request_next(incremental=True)
        self.assertEqual(client.requests, [True])

    def test_paused_requests_are_held_back_and_resuming_asks_for_everything(self):
        client = self.client()
        client.set_paused(True)
        client._request_next(incremental=True)
        self.assertEqual(client.requests, [])
        client.set_paused(False)
        self.assertEqual(client.requests, [False])

    def test_resuming_with_nothing_missed_sends_nothing(self):
        client = self.client()
        client.set_paused(True)
        client.set_paused(False)
        self.assertEqual(client.requests, [])


if __name__ == "__main__":
    unittest.main()
