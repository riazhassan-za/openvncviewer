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
"""Qt user interface: a remote view that always scales to the window size."""

from pathlib import Path

from PySide6.QtCore import (QBuffer, QByteArray, QEvent, QIODevice, QObject,
                            QPoint, QRect, QRectF, QSize, QStandardPaths, Qt,
                            QTimer, QUrl, Signal)
from PySide6.QtGui import (QAction, QColor, QDesktopServices, QIcon, QImage,
                           QImageReader, QKeySequence, QPainter, QPixmap)
from PySide6.QtWidgets import (QApplication, QCheckBox, QComboBox, QDialog,
                               QFormLayout,
                               QGroupBox, QHBoxLayout, QLabel, QLineEdit,
                               QMainWindow, QMessageBox, QProgressDialog,
                               QPushButton, QSlider,
                               QSpinBox, QVBoxLayout, QWidget, QTextEdit, QRadioButton,
                               QButtonGroup, QSplitter, QStyle, QTabWidget)

from . import __version__, secretstore
from .history import PICTURE_QUALITIES, ServerHistory
from .keyhook import KeyboardHook
from .rfb import RFBClient, RFBError
from .text_input import TextSender
from .host_panel import HostListPanel
from .updates import UpdateChecker

HOMEPAGE = "https://github.com/riazhassan-za/openvncviewer"

# Verified as a valid bech32 segwit v0 mainnet address before being shipped:
# a mistyped address would send donations nowhere recoverable.
DONATION_ADDRESS = "bc1qxq4n6x3safp6wglz76gdy93zhpfcw9af29cv3g"
DONATION_MESSAGE = (
    "Tired of being ripped off for basic software that should be free? "
    "Send donations to help fund ad-free/subs-free software for great justice.")

# Separates the friendly name from the host in the recent-servers dropdown.
HISTORY_SEPARATOR = " — "


def default_history_path():
    """Where the recent-servers list lives, per platform conventions."""
    root = QStandardPaths.writableLocation(QStandardPaths.AppConfigLocation)
    return Path(root or ".") / "servers.json"


def decode_jpeg(data, width, height):
    """A Tight JPEG rectangle as width*height BGRX pixels, for RFBClient.

    Runs on the network thread, where QImage is safe to use (QPixmap is not).
    """
    buffer = QBuffer()
    buffer.setData(QByteArray(data))
    buffer.open(QIODevice.ReadOnly)
    reader = QImageReader(buffer, b"jpeg")
    # The header alone gives the size, so a JPEG that does not match its
    # rectangle is refused before any of it is decoded.
    size = reader.size()
    if size != QSize(width, height):
        raise RFBError(f"Tight JPEG is {size.width()}x{size.height()}, not the "
                       f"{width}x{height} rectangle it was sent for")
    image = reader.read()
    if image.isNull():
        raise RFBError(f"undecodable Tight JPEG ({reader.errorString()})")
    return bytes(image.convertToFormat(QImage.Format_RGB32).constBits())


# Ctrl+Alt+PgUp/PgDn switch tabs, as in Remote Desktop clients. Ctrl+Tab and
# Ctrl+W are left to the remote, where Mac and Windows apps both use them.
TAB_SWITCH_MODIFIERS = Qt.ControlModifier | Qt.AltModifier


def _is_tab_switch(event):
    return (event.key() in (Qt.Key_PageUp, Qt.Key_PageDown)
            and event.modifiers() & TAB_SWITCH_MODIFIERS == TAB_SWITCH_MODIFIERS)


# Qt key -> X11 keysym. Meta maps to Super_L, which macOS treats as Command.
KEYSYMS = {
    Qt.Key_Backspace: 0xFF08, Qt.Key_Tab: 0xFF09, Qt.Key_Return: 0xFF0D,
    Qt.Key_Enter: 0xFF8D, Qt.Key_Escape: 0xFF1B, Qt.Key_Insert: 0xFF63,
    Qt.Key_Delete: 0xFFFF, Qt.Key_Home: 0xFF50, Qt.Key_End: 0xFF57,
    Qt.Key_PageUp: 0xFF55, Qt.Key_PageDown: 0xFF56, Qt.Key_Left: 0xFF51,
    Qt.Key_Up: 0xFF52, Qt.Key_Right: 0xFF53, Qt.Key_Down: 0xFF54,
    Qt.Key_Shift: 0xFFE1, Qt.Key_Control: 0xFFE3, Qt.Key_Alt: 0xFFE9,
    Qt.Key_Meta: 0xFFEB, Qt.Key_CapsLock: 0xFFE5, Qt.Key_Space: 0x20,
}
KEYSYMS.update({getattr(Qt, f"Key_F{n}"): 0xFFBD + n for n in range(1, 13)})

BUTTONS = {Qt.LeftButton: 1, Qt.MiddleButton: 2, Qt.RightButton: 4}

# The saved-servers sidebar's share of the window width until it is dragged.
SIDEBAR_FRACTION = 0.2
# The most a saved width may take on launch. It can still be dragged wider,
# but a window should never open with the remote squeezed into a strip.
SIDEBAR_MAX_RESTORED_FRACTION = 0.5

# A text send that finishes sooner than this never shows its progress
# window, so a short one neither flashes it up nor takes the focus.
TEXT_PROGRESS_DELAY_MS = 500

# What each picture-quality choice asks a Tight server for: None is lossless,
# a number is a JPEG quality from 0 to 9. The keys are history's choices.
JPEG_QUALITY = {"lossless": None, "high": 8, "medium": 6, "low": 3}
assert set(JPEG_QUALITY) == set(PICTURE_QUALITIES)

# One notch of a standard mouse wheel, in eighths of a degree (Qt's unit).
WHEEL_NOTCH = 120
# Clicks sent per notch. The minimum is deliberately 1 - the far left of the
# slider passes the wheel through untouched - and the default sits mid-track.
WHEEL_SPEED_MIN, WHEEL_SPEED_MAX = 1, 100
WHEEL_SPEED_DEFAULT = (WHEEL_SPEED_MIN + WHEEL_SPEED_MAX) // 2
# A Retina desktop scaled into a window needs the notch count amplified to feel
# like anything; a standard VNC server on ordinary hardware does not, and the
# amplification just overshoots. So an unseen host starts in the middle for a
# Mac and raw for everything else, decided by the macOS tick in the dialog.
WHEEL_SPEED_RAW = WHEEL_SPEED_MIN
# Ceiling on the clicks one wheel event may produce, so a fast flick cannot
# flood the server. Must stay well above WHEEL_SPEED_MAX or it would quietly
# cap the top of the slider instead of just catching runaway flicks.
WHEEL_CLICK_LIMIT = 500

# RFB has no motion compression, so every mouse-move event becomes a message on
# the wire. Coalesce them to roughly one frame's worth.
POINTER_INTERVAL_MS = 16

# Auto-reconnect: how long to wait before each silent redial. The first two
# are quick, so a momentary blip is over before it is noticed; after that it
# backs off to fifteen seconds, which is both kinder to a server that is not
# there and long enough to still be trying when a real outage ends.
#
# TCP needs about fifteen seconds to report a peer that vanished without
# closing (see rfb.KEEPALIVE_IDLE_MS), so the useful measure is not the number
# of tries but how long the sequence keeps going: roughly a minute and three
# quarters after the drop is noticed.
RECONNECT_DELAYS_MS = (500, 500, 1000, 2000, 4000, 8000,
                       15000, 15000, 15000, 15000, 15000, 15000)
RECONNECT_ATTEMPTS = len(RECONNECT_DELAYS_MS)
# Derived so the tooltip and the README cannot drift from the schedule.
RECONNECT_WINDOW_S = sum(RECONNECT_DELAYS_MS) // 1000


# X11 keysyms for the two modifiers whose meaning we may swap.
SUPER_L = 0xFFEB  # macOS reads this as Command
ALT_L = 0xFFE9    # macOS reads this as Option


def _keysym(event, alt_is_command=False):
    key = event.key()
    if alt_is_command:
        # The key beside the space bar is Alt on a PC and Command on a Mac, so
        # this is the positionally faithful mapping - and the only reachable
        # one, since Windows swallows most Win+key combinations itself.
        if key == Qt.Key_Alt:
            return SUPER_L
        if key == Qt.Key_Meta:
            return ALT_L
    if key in KEYSYMS:
        return KEYSYMS[key]
    text = event.text()
    if text and text.isprintable():
        code = ord(text[0])
        return code if code < 0x100 else 0x01000000 + code
    if Qt.Key_A <= key <= Qt.Key_Z:  # e.g. Ctrl+A, whose text() is a control char
        return key + 0x20
    if 0x20 <= key <= 0xFF:
        return key
    return None


class ClientSignals(QObject):
    """Moves RFBClient callbacks from the network thread onto the UI thread."""

    resized = Signal(object, int, int)
    damaged = Signal(object, int, int, int, int)
    disconnected = Signal(object, object)
    clipboard = Signal(object, str)


class RemoteView(QWidget):
    """Draws the remote framebuffer scaled to fill the widget."""

    def __init__(self):
        super().__init__()
        # Set before touching Qt: setters below dispatch events straight into
        # our event() override, which reads these attributes.
        self._client = None
        self._image = None
        self._scaled = None
        self._buttons = 0
        self._pressed = {}
        self._pending_motion = None
        self._text_sender = None
        self._text_progress = None
        self.wheel_speed = WHEEL_SPEED_DEFAULT
        self.alt_is_command = True
        self.setFocusPolicy(Qt.StrongFocus)
        self.setMouseTracking(True)
        self.setAutoFillBackground(False)

        self._motion_timer = QTimer(self)
        self._motion_timer.setInterval(POINTER_INTERVAL_MS)
        self._motion_timer.timeout.connect(self._flush_motion)

    def attach(self, client):
        self._client = client
        self._image = None
        self._scaled = None
        self._pressed.clear()
        self._buttons = 0

    def detach(self):
        self._cancel_text_input()
        self._client = None
        self._motion_timer.stop()
        self._pending_motion = None
        # Drop the last frame. Leaving it up implies a live session, and the
        # image wraps a framebuffer whose owner has just gone away.
        self._image = None
        self._scaled = None
        self._pressed.clear()
        self._buttons = 0
        self.updateGeometry()
        self.update()

    def on_resize(self, width, height):
        if self._client is None:
            return
        # Wraps the client's framebuffer without copying, so later updates
        # to that bytearray show up on the next repaint.
        self._image = QImage(self._client.framebuffer, width, height,
                             width * 4, QImage.Format_RGB32)
        self._scaled = None
        self.updateGeometry()
        self.update()

    def resizeEvent(self, event):
        self._scaled = None  # widget size changed, so the cache is the wrong size
        super().resizeEvent(event)

    def sizeHint(self):
        return self._image.size() if self._image else super().sizeHint()

    # -------------------------------------------------------------- painting

    def target_rect(self):
        """Where the remote desktop is drawn: largest aspect-correct fit."""
        if not self._image or self._image.isNull():
            return QRect()
        remote = self._image.size()
        scale = min(self.width() / remote.width(), self.height() / remote.height())
        width = max(1, round(remote.width() * scale))
        height = max(1, round(remote.height() * scale))
        return QRect((self.width() - width) // 2, (self.height() - height) // 2,
                     width, height)

    def _rescale(self, region=None):
        """Refresh the cached scaled pixmap; return the widget rect to repaint.

        Smooth-scaling the whole desktop on every frame is the expensive part
        of painting, and almost all of it is redundant when a few hundred
        pixels changed. With a region only that part is rescaled into the
        cache, so a blinking cursor costs a tile, not a full screen.
        """
        target = self.target_rect()
        if self._image is None or self._image.isNull() or target.isEmpty():
            self._scaled = None
            return None

        # Allocate in device pixels, not logical ones. At 150% or 200% display
        # scaling a logical-sized pixmap holds well under half the pixels the
        # screen can show, and Qt stretches it - the remote desktop arrives
        # sharp and gets blurred on the way to the glass.
        #
        # Setting devicePixelRatio on the pixmap keeps every coordinate below
        # logical: QPainter scales by the ratio itself, so the destination
        # maths and the returned repaint rect need no adjustment.
        ratio = self.devicePixelRatioF()
        device_size = QSize(round(target.width() * ratio),
                            round(target.height() * ratio))
        if (self._scaled is None
                or self._scaled.size() != device_size
                or self._scaled.devicePixelRatio() != ratio):
            self._scaled = QPixmap(device_size)
            self._scaled.setDevicePixelRatio(ratio)
            region = None  # nothing valid to keep, so rebuild it all

        if region is None:
            source = QRectF(self._image.rect())
        else:
            x, y, w, h = region
            # A pixel of margin so the smooth filter sees the same neighbours
            # it would during a full rescale, which keeps seams from showing.
            left, top = max(0, x - 1), max(0, y - 1)
            right = min(self._image.width(), x + w + 1)
            bottom = min(self._image.height(), y + h + 1)
            if right <= left or bottom <= top:
                return None
            source = QRectF(left, top, right - left, bottom - top)

        scale_x = target.width() / self._image.width()
        scale_y = target.height() / self._image.height()
        destination = QRectF(source.x() * scale_x, source.y() * scale_y,
                             source.width() * scale_x, source.height() * scale_y)

        painter = QPainter(self._scaled)
        painter.setRenderHint(QPainter.SmoothPixmapTransform)
        painter.drawImage(destination, self._image, source)
        painter.end()

        return (destination.toAlignedRect()
                .translated(target.topLeft())
                .adjusted(-1, -1, 1, 1))

    def on_damage(self, x, y, w, h):
        dirty = self._rescale((x, y, w, h))
        self.update() if dirty is None else self.update(dirty)

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.fillRect(event.rect(), QColor(24, 24, 24))
        if self._scaled is None:
            self._rescale()
        if self._scaled is not None:
            # Already at widget scale, so this is a blit rather than a resample.
            painter.drawPixmap(self.target_rect().topLeft(), self._scaled)

    # ----------------------------------------------------------------- input

    def _remote_point(self, position):
        """Map a widget position back through the scale to remote pixels."""
        rect = self.target_rect()
        if rect.isEmpty():
            return None
        x = (position.x() - rect.x()) * self._image.width() / rect.width()
        y = (position.y() - rect.y()) * self._image.height() / rect.height()
        return QPoint(min(max(int(x), 0), self._image.width() - 1),
                      min(max(int(y), 0), self._image.height() - 1))

    def _send_pointer(self, position):
        point = self._remote_point(position)
        if point is not None and self._client:
            self._client.send_pointer(point.x(), point.y(), self._buttons)

    def mouseMoveEvent(self, event):
        # Send the first move straight away so tracking feels immediate, then
        # coalesce the rest: only the newest position matters, and the ones in
        # between would just be wire traffic the server has to work through.
        self._pending_motion = event.position()
        if not self._motion_timer.isActive():
            self._flush_motion()
            self._motion_timer.start()

    def _flush_motion(self):
        if self._pending_motion is None:
            self._motion_timer.stop()
            return
        position, self._pending_motion = self._pending_motion, None
        self._send_pointer(position)

    def _send_now(self, position):
        """Button changes must not be reordered behind a coalesced move."""
        self._pending_motion = None
        self._send_pointer(position)

    def mousePressEvent(self, event):
        self.setFocus()
        self._buttons |= BUTTONS.get(event.button(), 0)
        self._send_now(event.position())

    def mouseReleaseEvent(self, event):
        self._buttons &= ~BUTTONS.get(event.button(), 0)
        self._send_now(event.position())

    def wheel_clicks(self, delta):
        """How many scroll clicks one wheel event should send.

        RFB has no scroll magnitude - a wheel notch is a button press. Remote
        sessions therefore feel sluggish, so the clicks per notch are
        multiplied by the user's chosen speed. At the minimum this is the raw,
        unamplified notch count.
        """
        notches = max(1, round(abs(delta) / WHEEL_NOTCH))
        return min(notches * self.wheel_speed, WHEEL_CLICK_LIMIT)

    def wheelEvent(self, event):
        point = self._remote_point(event.position())
        if point is None or not self._client:
            return
        steps = event.angleDelta()
        for delta, down, up in ((steps.y(), 8, 16), (steps.x(), 32, 64)):
            if not delta:
                continue
            button = down if delta > 0 else up
            for _ in range(self.wheel_clicks(delta)):
                self._client.send_pointer(point.x(), point.y(),
                                          self._buttons | button)
                self._client.send_pointer(point.x(), point.y(), self._buttons)

    def event(self, event):
        # Claim the key before Qt decides it is a shortcut. Without this Alt
        # opens the menu bar and never reaches the remote at all, and Alt+F is
        # eaten as a menu mnemonic. F11 stays ours, or full screen would be a
        # one-way door with no way back, and so do the tab-switching keys.
        if (self._client and event.type() == QEvent.Type.ShortcutOverride
                and event.key() != Qt.Key_F11 and not _is_tab_switch(event)):
            event.accept()
            return True

        # Ctrl+Shift+V: open text input dialog
        if (event.type() == QEvent.Type.KeyPress and
                event.key() == Qt.Key_V and
                event.modifiers() & Qt.ControlModifier and
                event.modifiers() & Qt.ShiftModifier):
            self._prompt_text_input()
            return True

        # Handled here rather than in keyPressEvent so Tab reaches the remote
        # host instead of moving focus.
        if self._client and event.type() in (QEvent.Type.KeyPress,
                                             QEvent.Type.KeyRelease):
            if self._handle_key(event):
                return True
        return super().event(event)

    def _handle_key(self, event):
        down = event.type() == QEvent.Type.KeyPress
        if down:
            keysym = _keysym(event, self.alt_is_command)
            if keysym is None:
                return False
            self._pressed[event.key()] = keysym
        else:
            # Release the keysym we pressed: modifiers may have changed since.
            keysym = (self._pressed.pop(event.key(), None)
                      or _keysym(event, self.alt_is_command))
            if keysym is None:
                return False
        self._client.send_key(keysym, down)
        return True

    def release_all_keys(self):
        for keysym in self._pressed.values():
            if self._client:
                self._client.send_key(keysym, False)
        self._pressed.clear()

    def _prompt_text_input(self):
        """Show dialog to send text via simulated key presses (Ctrl+Shift+V)."""
        if not self._client:
            return
        if self._text_sender is not None:
            if self._text_progress is not None:
                self._text_progress.show()
                self._text_progress.raise_()
                self._text_progress.activateWindow()
            return

        # Get the window this widget belongs to for the dialog parent
        window = self.window()
        dialog = TextInputDialog(parent=window)

        if dialog.exec() == QDialog.Accepted:
            self._send_text_input(dialog.text, dialog.delay)

    def _send_text_input(self, text, delay_ms):
        """Send text to remote host by simulating key presses."""
        if not self._client or not text or self._text_sender is not None:
            return

        sender = self._text_sender = TextSender(self._client, delay_ms=delay_ms)
        progress = self._text_progress = QProgressDialog(
            "Sending text to remote...", "Stop", 0, 1, self.window())
        progress.setWindowTitle("Send Text to Remote")
        progress.setAutoClose(False)
        progress.setAutoReset(False)
        progress.setMinimumDuration(TEXT_PROGRESS_DELAY_MS)
        progress.canceled.connect(self._stop_text_input)
        # Keep the sender alive until its worker finishes, including after a
        # disconnect. Explicitly queue lambdas so UI cleanup stays on Qt's thread.
        sender.finished.connect(lambda: self._on_text_sent(sender), Qt.QueuedConnection)
        sender.error.connect(lambda msg: self._on_text_error(msg, sender), Qt.QueuedConnection)
        sender.progress.connect(self._on_text_progress)
        sender.send_text(text)

    def _on_text_progress(self, sent, total):
        if self.sender() is not self._text_sender or self._text_progress is None:
            return
        self._text_progress.setRange(0, total)
        self._text_progress.setValue(sent)
        self._text_progress.setLabelText(f"Sending text to remote: {sent} of {total} characters")

    def _close_text_progress(self):
        progress, self._text_progress = self._text_progress, None
        if progress is not None:
            progress.close()
            progress.deleteLater()

    def _cancel_text_input(self):
        if self._text_sender is not None:
            self._text_sender.stop()
            self._text_sender = None
        self._close_text_progress()

    def _stop_text_input(self):
        if self._text_sender is not None:
            self._text_sender.stop()
        self._close_text_progress()

    def _finish_text_input(self, sender):
        current = sender is self._text_sender
        if current:
            self._text_sender = None
            self._close_text_progress()
        sender.finished.disconnect()
        sender.error.disconnect()
        sender.progress.disconnect()
        sender.deleteLater()
        return current

    def _on_text_sent(self, sender):
        """Called when text sending completes."""
        if self._finish_text_input(sender):
            self.setFocus()

    def _on_text_error(self, error_msg, sender):
        """Called when text sending encounters an error."""
        if not self._finish_text_input(sender):
            return
        self.setFocus()
        # Find parent window for error dialog
        window = self.window()
        if isinstance(window, QMainWindow):
            QMessageBox.warning(window, "Text Input Error", error_msg)

    def focusOutEvent(self, event):
        self.release_all_keys()
        super().focusOutEvent(event)


class ConnectDialog(QDialog):
    def __init__(self, host="", port=5900, username="",
                 wheel_speed=WHEEL_SPEED_DEFAULT, share_clipboard=True,
                 alt_is_command=True, auto_reconnect=True,
                 send_alt_shortcuts=True, picture_quality="high",
                 history=None, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Connect to a VNC server")
        self._history = history if history is not None else ServerHistory(
            default_history_path())
        # Guards the two-way link between the host box and the fields it fills.
        self._updating = False

        self.host = QComboBox()
        self.host.setEditable(True)
        self.host.setInsertPolicy(QComboBox.NoInsert)
        self.host.lineEdit().setPlaceholderText("hostname or IP")
        self.server_name = QLineEdit()
        self.server_name.setPlaceholderText("optional label for this server")
        self.server_name.setToolTip(
            "A name of your choosing for this server. Shown in the recent list "
            "and in the window title once connected.")

        self.port = QSpinBox()
        self.port.setRange(1, 65535)
        self.port.setValue(port)
        self.username = QLineEdit(username)
        self.username.setPlaceholderText("macOS account - blank for other servers")
        self.username.setToolTip(
            "A macOS account name, for Screen Sharing.\n"
            "Leave blank for a standard VNC server, which authenticates with a "
            "password alone.")
        self.password = QLineEdit()
        self.password.setEchoMode(QLineEdit.Password)
        self.password.setToolTip(
            "The macOS account password, or the VNC password.\n"
            "Standard VNC passwords are limited to 8 characters by the "
            "protocol; anything longer is ignored.")

        self.alt_is_command = QCheckBox("Send Alt as Command (macOS)")
        self.alt_is_command.setChecked(alt_is_command)
        self.alt_is_command.setToolTip(
            "Alt sits where Command does on a Mac keyboard, so this makes\n"
            "Alt+C and Alt+V copy and paste on the remote Mac. It is also\n"
            "the only reachable choice: Windows keeps most Win+key\n"
            "combinations for itself.\n\n"
            "Untick for a non-Apple server, where Alt should stay Alt.")

        self.send_alt_shortcuts = QCheckBox(
            "Send Alt+Tab and other Alt shortcuts to the server")
        self.send_alt_shortcuts.setChecked(send_alt_shortcuts)
        self.send_alt_shortcuts.setToolTip(
            "Alt+Tab, Alt+Esc, Alt+Space and Alt+F4 go to the remote while it\n"
            "has focus, instead of being acted on by Windows. With Alt sent as\n"
            "Command, that is Command+Tab and Spotlight on a Mac.\n\n"
            "Alt+Tab then cannot switch away locally: click outside the remote,\n"
            "or use the Windows key. Ctrl+Alt+Del always stays with Windows.")

        self.share_clipboard = QCheckBox("Share clipboard with this server")
        self.share_clipboard.setChecked(share_clipboard)
        self.share_clipboard.setToolTip(
            "Copy on either machine, paste on the other.\n"
            "Note that anything you copy locally is then sent to the server, "
            "and RFB\ncarries it in the clear. Untick this when that matters."
            "\n\nmacOS Screen Sharing does not carry the clipboard over RFB, "
            "so this\nhas no effect when connected to a Mac.")

        self.picture_quality = QComboBox()
        for label, key in (("Lossless", "lossless"), ("High", "high"),
                           ("Medium", "medium"), ("Low", "low")):
            self.picture_quality.addItem(label, key)
        self.picture_quality.setCurrentIndex(
            self.picture_quality.findData(picture_quality))
        self.picture_quality.setToolTip(
            "How a server with Tight encoding, such as TightVNC, sends photos\n"
            "and video. High, Medium and Low send them as JPEG: far less data,\n"
            "so video keeps up over Wi-Fi, while text and windows stay exact.\n"
            "Lossless sends every pixel exactly.\n\n"
            "A server without Tight ignores this and stays lossless.")

        self.auto_reconnect = QCheckBox("Reconnect automatically if the link drops")
        self.auto_reconnect.setChecked(auto_reconnect)
        self.auto_reconnect.setToolTip(
            f"Silently redial when a session that was up is cut off - a Wi-Fi "
            f"roam, a\nsleeping link, a server restarting.\n\n"
            f"{RECONNECT_ATTEMPTS} attempts over about "
            f"{RECONNECT_WINDOW_S // 60}m {RECONNECT_WINDOW_S % 60}s: the "
            f"first within half a second,\nthen backing off to every 15 "
            f"seconds.\n\n"
            "Only ever retries a connection that had already succeeded, and "
            "stops at once\nif the server refuses the password.")

        self.save_password = QCheckBox("Save password for this server")
        if secretstore.available():
            self.save_password.setToolTip(
                "Encrypts the password with your Windows account key, so the "
                "saved file is useless\non another machine or to another user.\n"
                "It does not protect against programs running as you.")
        else:
            self.save_password.setEnabled(False)
            self.save_password.setToolTip(
                "Unavailable: this platform has no facility to encrypt the "
                "password with your\nlogin. It will not be stored in the clear.")

        form = QFormLayout()
        form.addRow("Host", self.host)
        form.addRow("Server name", self.server_name)
        form.addRow("Port", self.port)
        form.addRow("Username", self.username)
        form.addRow("Password", self.password)
        form.addRow("", self.save_password)

        # Laid out by hand rather than with QDialogButtonBox: the order below
        # is fixed, and a button box reorders by role per platform.
        self.connect_button = QPushButton("Connect")
        self.connect_button.setDefault(True)
        self.connect_button.clicked.connect(self.accept)
        self.cancel_button = QPushButton("Cancel")
        self.cancel_button.clicked.connect(self.reject)
        self.remove_button = QPushButton("Remove Server")
        self.remove_button.setToolTip(
            "Forget the server shown above, along with any saved password.\n"
            "Removes only that one, so click again for the next.")
        self.remove_button.clicked.connect(self.remove_selected)

        buttons = QHBoxLayout()
        buttons.addStretch()
        buttons.addWidget(self.connect_button)
        buttons.addWidget(self.cancel_button)
        buttons.addWidget(self.remove_button)

        # Built before the history is wired: filling the host box fires the
        # handler, which restores this server's saved wheel speed.
        options = self._build_options(wheel_speed)

        self.reload_history()
        self.host.setEditText(host)
        self.host.activated.connect(self._history_selected)
        self.host.editTextChanged.connect(self._host_changed)
        self.username.textChanged.connect(self._connection_type_changed)
        # A saved server still overrides the given speed during this first
        # pass; only the type default defers to it. See _apply_default_wheel_speed.
        self._honour_given_speed = True
        self._host_changed(host)
        self._honour_given_speed = False

        layout = QVBoxLayout(self)
        layout.addLayout(form)
        layout.addWidget(options)
        layout.addStretch()
        layout.addLayout(buttons)

    def _build_options(self, wheel_speed):
        """The Options group: everything that tunes the session, not the login."""
        self.wheel_speed = QSlider(Qt.Horizontal)
        self.wheel_speed.setRange(WHEEL_SPEED_MIN, WHEEL_SPEED_MAX)
        self.wheel_speed.setValue(wheel_speed)
        self.wheel_speed.setTickPosition(QSlider.TicksBelow)
        self.wheel_speed.setTickInterval((WHEEL_SPEED_MAX - WHEEL_SPEED_MIN) // 10)
        self.wheel_speed.setSingleStep(1)
        self.wheel_speed.setPageStep(10)
        self.wheel_speed.setToolTip(
            "How many scroll clicks to send per wheel notch.\n"
            "Leftmost sends the wheel untouched; move right if scrolling "
            "feels sluggish over the network.")
        # No explicit fonts anywhere here: inheriting the dialog's font is what
        # keeps this consistent with the rest of the interface.
        ends = QHBoxLayout()
        ends.addWidget(QLabel("Raw"))
        ends.addStretch()
        ends.addWidget(QLabel("Faster"))

        options = QGroupBox("Options")
        inner = QVBoxLayout(options)
        inner.addWidget(QLabel("Mouse wheel speed"))
        inner.addWidget(self.wheel_speed)
        inner.addLayout(ends)
        quality = QHBoxLayout()
        quality.addWidget(QLabel("Picture quality"))
        quality.addWidget(self.picture_quality)
        quality.addStretch()
        inner.addLayout(quality)
        inner.addWidget(self.share_clipboard)
        inner.addWidget(self.alt_is_command)
        inner.addWidget(self.send_alt_shortcuts)
        inner.addWidget(self.auto_reconnect)
        return options

    # ------------------------------------------------------------- history

    def reload_history(self):
        """Refill the dropdown. The host itself is the item data, not its text."""
        self._updating = True
        try:
            self.host.clear()
            for entry in self._history.entries():
                label = (f"{entry['name']}{HISTORY_SEPARATOR}{entry['host']}"
                         if entry["name"] else entry["host"])
                self.host.addItem(label, entry["host"])
        finally:
            self._updating = False

    def _history_selected(self, index):
        """Qt drops the decorated item text into the line edit; put the host back."""
        stored = self.host.itemData(index)
        if stored:
            self.host.setEditText(stored)

    def _host_changed(self, text):
        entry = self._history.find(text)
        # Nothing to remove unless this host is actually in the list.
        self.remove_button.setEnabled(entry is not None)
        if self._updating:
            return
        self._updating = True
        try:
            if entry is None:
                # A host never seen before carries no name; leave whatever port
                # and username were typed alone.
                self.server_name.clear()
                self.password.clear()
                self.save_password.setChecked(False)
                self._apply_default_wheel_speed()
                return
            self.server_name.setText(entry["name"])
            self.port.setValue(entry["port"])
            self.username.setText(entry["username"])
            self.share_clipboard.setChecked(entry["share_clipboard"])
            self.alt_is_command.setChecked(entry["alt_is_command"])
            self.auto_reconnect.setChecked(entry["auto_reconnect"])
            self.send_alt_shortcuts.setChecked(entry["send_alt_shortcuts"])
            self.picture_quality.setCurrentIndex(
                self.picture_quality.findData(entry["picture_quality"]))
            # None means this server predates saved wheel speeds, so fall back
            # to what its connection type implies rather than to a fixed value.
            if entry["wheel_speed"] is None:
                self._apply_default_wheel_speed()
            else:
                self.wheel_speed.setValue(entry["wheel_speed"])

            saved = secretstore.decrypt(entry.get("password", ""))
            # A token that will not decrypt - written by another user, or on
            # another machine - is treated as no saved password at all.
            self.password.setText(saved or "")
            self.save_password.setChecked(bool(saved))
        finally:
            self._updating = False

    def _apply_default_wheel_speed(self):
        """Set the speed an unseen host should start at, from its type.

        Only ever called for a host with no saved speed - once a server has
        one, that wins and toggling the tick leaves it alone. Otherwise
        changing your mind about the macOS option would silently undo a speed
        you had deliberately chosen.
        """
        if self._honour_given_speed:
            # The speed the dialog was opened with continues the last session
            # and outranks the type default. Only a host the user then selects
            # or types gets the default.
            return
        # A username means an ARD login, which means a Mac - the same signal
        # the Username field already advertises, and the one that decides the
        # security type at connect. The macOS keyboard tick is deliberately not
        # used: it defaults on, so every new connection would look like a Mac.
        is_mac = bool(self.username.text().strip())
        self.wheel_speed.setValue(
            WHEEL_SPEED_DEFAULT if is_mac else WHEEL_SPEED_RAW)

    def _connection_type_changed(self):
        """Re-decide the default when the username makes the type clearer.

        Only while the host has no saved speed - once a server has one, that
        wins, or typing a username would undo a speed you had chosen.
        """
        if self._updating:
            return  # a saved server is being restored; its own values stand
        entry = self._history.find(self.host.currentText().strip())
        if entry is None or entry["wheel_speed"] is None:
            self._apply_default_wheel_speed()

    def remove_selected(self):
        """Forget just the server currently shown, so repeated clicks work."""
        if not self._history.remove(self.host.currentText()):
            return
        self.reload_history()

        # Land on the next server so a second click removes that one, rather
        # than leaving a stale host in the box that is no longer in the list.
        remaining = self._history.hosts()
        self._updating = True
        try:
            self.host.setEditText(remaining[0] if remaining else "")
        finally:
            self._updating = False
        self._host_changed(self.host.currentText())

    def values(self):
        return (self.host.currentText().strip(), self.port.value(),
                self.username.text(), self.password.text(),
                self.wheel_speed.value(), self.server_name.text().strip(),
                self.save_password.isChecked(),
                self.share_clipboard.isChecked(),
                self.alt_is_command.isChecked(),
                self.auto_reconnect.isChecked(),
                self.send_alt_shortcuts.isChecked(),
                self.picture_quality.currentData())


class TextInputDialog(QDialog):
    """Dialog for sending text to remote via simulated key presses."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Send Text to Remote")
        self.setMinimumWidth(400)
        self._text_sender = None
        self._sending = False

        layout = QVBoxLayout(self)

        # Radio buttons for input source
        source_layout = QHBoxLayout()
        self.source_group = QButtonGroup()
        self.clipboard_radio = QRadioButton("From Clipboard")
        self.manual_radio = QRadioButton("Enter Text")
        self.clipboard_radio.setChecked(True)
        self.source_group.addButton(self.clipboard_radio, 0)
        self.source_group.addButton(self.manual_radio, 1)
        source_layout.addWidget(self.clipboard_radio)
        source_layout.addWidget(self.manual_radio)
        layout.addLayout(source_layout)

        # Text input area (initially hidden)
        self.text_input = QTextEdit()
        self.text_input.setPlaceholderText("Enter text to send...")
        self.text_input.setMaximumHeight(150)
        self.text_input.setVisible(False)
        layout.addWidget(self.text_input)

        # Info label
        self.info_label = QLabel()
        self.info_label.setStyleSheet("color: gray; font-size: 12px;")
        layout.addWidget(self.info_label)
        self._update_info()

        # Delay setting
        delay_layout = QHBoxLayout()
        delay_layout.addWidget(QLabel("Delay between keys (ms):"))
        self.delay_spin = QSpinBox()
        self.delay_spin.setMinimum(10)
        self.delay_spin.setMaximum(500)
        self.delay_spin.setValue(TextSender.DEFAULT_DELAY_MS)
        self.delay_spin.setSingleStep(10)
        delay_layout.addWidget(self.delay_spin)
        delay_layout.addStretch()
        layout.addLayout(delay_layout)

        # Buttons
        button_layout = QHBoxLayout()
        self.send_button = QPushButton("Send")
        self.send_button.clicked.connect(self._on_send)
        self.cancel_button = QPushButton("Cancel")
        self.cancel_button.clicked.connect(self.reject)
        button_layout.addStretch()
        button_layout.addWidget(self.send_button)
        button_layout.addWidget(self.cancel_button)
        layout.addLayout(button_layout)

        # Connect signals
        self.clipboard_radio.toggled.connect(self._on_source_changed)
        self.manual_radio.toggled.connect(self._on_source_changed)

    def _on_source_changed(self, checked):
        """Show/hide text input based on selected source."""
        use_manual = self.manual_radio.isChecked()
        self.text_input.setVisible(use_manual)
        if use_manual:
            self.text_input.setFocus()
        self._update_info()

    def _update_info(self):
        """Update info label based on current source."""
        if self.clipboard_radio.isChecked():
            clipboard_text = QApplication.clipboard().text()
            if clipboard_text:
                preview = clipboard_text[:50]
                if len(clipboard_text) > 50:
                    preview += "..."
                self.info_label.setText(f"Will send from clipboard:\n{preview}")
            else:
                self.info_label.setText("Clipboard is empty")
        else:
            self.info_label.setText("Enter text to be sent via key simulation")

    def _on_send(self):
        """Prepare text and close dialog."""
        if self.clipboard_radio.isChecked():
            self.text = QApplication.clipboard().text()
        else:
            self.text = self.text_input.toPlainText()

        if not self.text:
            QMessageBox.warning(self, "No Text", "Please enter or copy text first")
            return

        self.delay = self.delay_spin.value()
        self.accept()


class Session(QWidget):
    """One remote desktop: its connection, its view and its reconnect state.

    A tab holds one, and it runs as if it were a viewer of its own - a drop,
    a redial or a setting in one never touches another. What a process has
    only one of (the window, the keyboard hook, the Windows clipboard, the
    saved servers) stays with MainWindow, which hears about changes here
    through these signals.
    """

    changed = Signal()  # status, label or whether there is a client
    # ServerHistory.remember's positional and keyword arguments, sent once the
    # session first comes up: the list is of servers connected to.
    remember = Signal(object, object)
    failed = Signal(str)  # the session is over for good, and why

    def __init__(self, parent=None):
        super().__init__(parent)
        self.view = RemoteView()
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.addWidget(self.view)

        self.client = None
        self._client_token = None
        self._pending_history = None
        self.server_name = ""
        # What the window shows for this session: the status bar text, and the
        # name for the title, which stays empty until the session is up.
        self.status_text = "Not connected"
        self.label = ""
        self.connected = False
        self.send_alt_shortcuts = False
        # In front, it gets screen updates and the clipboard; the window sets
        # this. A drop that ran out of retries behind another tab waits here
        # to be reported until this one is looked at.
        self.active = False
        self.unseen_failure = ""
        self.signals = ClientSignals()
        self.signals.resized.connect(self._session_resized)
        self.signals.damaged.connect(self._session_damaged)
        self.signals.disconnected.connect(self._session_disconnected)
        self.signals.clipboard.connect(self._session_clipboard)

        self.share_clipboard = True
        # Auto-reconnect state. `_session` holds the arguments to replay, and
        # doubles as the "there is a session to go back to" flag; it is set
        # when connecting and cleared only when the user stops.
        self.auto_reconnect = False
        self._session = None
        self._reconnect_attempt = 0
        self._reconnect_timer = QTimer(self)
        self._reconnect_timer.setSingleShot(True)
        # The interval is set per attempt, from RECONNECT_DELAYS_MS.
        self._reconnect_timer.timeout.connect(self._retry_connection)

        self._clipboard_primed = False
        # Text we put on the clipboard ourselves, or last sent. Without this
        # the server's text lands locally, fires dataChanged, and goes straight
        # back - an endless round trip on every copy.
        self._clipboard_echo = None

    @property
    def host(self):
        """The server this session is for, or is redialling."""
        return self._session["host"] if self._session else ""

    @property
    def idle(self):
        """Nothing up and nothing being redialled: free for a new connection."""
        return self.client is None and not self._reconnect_timer.isActive()

    def set_active(self, active):
        """Bring this session to the front, or send it behind another.

        Behind, it stays connected but stops asking for screen updates, and it
        neither sends nor receives the clipboard. Back in front it catches up
        on the screen, and is offered whatever was copied meanwhile.
        """
        self.active = active
        if self.client is not None:
            self.client.set_paused(not active)
        if active:
            self._on_local_clipboard()

    def _set_status(self, text):
        self.status_text = text
        self.changed.emit()

    def connect_to(self, host, port, username, password,
                   wheel_speed=WHEEL_SPEED_DEFAULT, server_name="",
                   save_password=False, share_clipboard=True,
                   alt_is_command=True, auto_reconnect=False,
                   send_alt_shortcuts=True, picture_quality="high"):
        # Not `disconnect`: that is the user saying stop, and it abandons the
        # retry sequence. Dialling somewhere new only ends the current session.
        self._reconnect_timer.stop()
        # Any session begun from here is a fresh one with a full retry budget.
        # _retry_connection is the sole exception and puts the count back.
        self._reconnect_attempt = 0
        self._teardown()
        self.share_clipboard = share_clipboard
        self.auto_reconnect = auto_reconnect
        # Everything needed to dial this server again without asking. The
        # password is held for the life of the session either way - RFBClient
        # keeps its own copy - so this adds no exposure that was not there.
        self._session = {
            "host": host, "port": port, "username": username,
            "password": password, "wheel_speed": wheel_speed,
            "server_name": server_name, "save_password": save_password,
            "share_clipboard": share_clipboard,
            "alt_is_command": alt_is_command,
            "auto_reconnect": auto_reconnect,
            "send_alt_shortcuts": send_alt_shortcuts,
            "picture_quality": picture_quality,
        }
        self.view.alt_is_command = alt_is_command
        # The window installs the keyboard hook for this while the session is
        # in front, and removes it once there is no session behind it.
        self.send_alt_shortcuts = send_alt_shortcuts
        # A fresh session has seen none of our clipboard yet, so forget what we
        # told the last one and offer the current contents once it is up.
        self._clipboard_echo = None
        self._clipboard_primed = False
        self.unseen_failure = ""
        self.view.wheel_speed = wheel_speed
        # Encrypt now, while the password is still in hand. An empty token
        # means "forget whatever was saved for this server".
        token = secretstore.encrypt(password) if save_password else None
        # Held until the session actually comes up: the list is of servers
        # connected to, not of hosts typed.
        self._pending_history = ((host, port, username, server_name,
                                  token or ""),
                                 {"wheel_speed": wheel_speed,
                                  "share_clipboard": share_clipboard,
                                  "alt_is_command": alt_is_command,
                                  "auto_reconnect": auto_reconnect,
                                  "send_alt_shortcuts": send_alt_shortcuts,
                                  "picture_quality": picture_quality})
        self.server_name = server_name
        jpeg_quality = JPEG_QUALITY[picture_quality]
        # A build missing Qt's JPEG plugin must not ask for what it cannot show.
        if b"jpeg" not in [bytes(f) for f in QImageReader.supportedImageFormats()]:
            jpeg_quality = None
        token = self._client_token = object()
        self.client = RFBClient(
            host, port, username, password,
            on_resize=lambda w, h: self.signals.resized.emit(token, w, h),
            on_damage=lambda *bounds: self.signals.damaged.emit(token, *bounds),
            on_disconnect=lambda reason: self.signals.disconnected.emit(token, reason),
            on_clipboard=lambda text: self.signals.clipboard.emit(token, text),
            jpeg_quality=jpeg_quality, decode_jpeg=decode_jpeg,
        )
        self.view.attach(self.client)
        if self.active:
            self.view.setFocus()
        else:
            # A redial behind another tab: it must not take the keyboard from
            # the tab in front, nor ask for screens nobody can see.
            self.client.set_paused(True)
        self._set_status(f"Connecting to {host}:{port}...")
        self.client.start()

    def _teardown(self):
        """End the live session, leaving the reconnect sequence alone.

        Split from `disconnect` because a silent redial has to do all of this
        between attempts - the framebuffer belongs to the client that just
        died, and the view holds a pointer into it - without that counting as
        the user giving up.
        """
        # stop() silences future callbacks, but cannot retract signals already
        # queued in Qt. Invalidate them before another session can attach.
        self._client_token = None
        if self.client:
            self.client.stop()
            self.client = None
        self.view.detach()
        self.server_name = ""
        # A window still titled after the server it is no longer showing reads
        # as a live session.
        self.label = ""
        self.connected = False
        self.changed.emit()

    def disconnect(self):
        """The user asked to stop. Abandons any reconnect in flight."""
        self._reconnect_timer.stop()
        self._reconnect_attempt = 0
        self._session = None
        self._teardown()
        self._set_status("Not connected")

    # ----------------------------------------------------------- reconnecting

    def _should_reconnect(self):
        """Whether a session that just ended is worth silently redialling.

        Must be asked before the client is torn down, since it is the client
        that knows how far it got. A sequence only *starts* when a session
        that was actually up got cut off: a host that never answered is far
        more often a typo or a server that is not running, and ten silent
        retries would only delay saying so. Once started it continues on
        failed attempts too, or a link that stays down for a second would
        exhaust the budget on the first try.
        """
        if not (self.auto_reconnect and self._session):
            return False  # not wanted here, or the user has stopped
        if self.client is not None and self.client.auth_failed:
            # The password will not have improved in half a second, and
            # repeating a rejected one can lock the account out.
            return False
        return bool(self._reconnect_attempt
                    or (self.client is not None and self.client.was_connected))

    def _retry_connection(self):
        """One silent redial, on the wait set when the link went."""
        session = self._session
        if not session:
            return
        attempt = self._reconnect_attempt + 1
        host, port = session["host"], session["port"]
        self.connect_to(**session)  # zeroes the counter
        self._reconnect_attempt = attempt
        # connect_to has just announced a plain "Connecting to ...", which is
        # true but reads as a fresh session the user started. Say what this
        # actually is, and keep the count visible while the dial is in flight.
        self._set_status(f"Reconnecting to {host}:{port} "
                         f"(attempt {attempt} of {RECONNECT_ATTEMPTS})...")

    def _session_resized(self, token, width, height):
        if token is self._client_token:
            self._on_resize(width, height)

    def _session_damaged(self, token, x, y, w, h):
        if token is self._client_token:
            self.view.on_damage(x, y, w, h)

    def _session_disconnected(self, token, reason):
        if token is self._client_token:
            self._on_disconnect(reason)

    def _session_clipboard(self, token, text):
        if token is self._client_token:
            self._on_remote_clipboard(text)

    def _on_resize(self, width, height):
        # The session is up, so the retry budget is spent and replenished. Any
        # later drop starts counting from one again.
        self._reconnect_attempt = 0
        self.view.on_resize(width, height)
        if self._pending_history:
            positional, session = self._pending_history
            self._pending_history = None
            self.remember.emit(positional, session)

        # Anything copied before the session came up was never sent - there was
        # no connection to send it over - so offer it now. Otherwise you copy
        # on Windows, connect, and find the remote paste gives you nothing.
        if not self._clipboard_primed:
            self._clipboard_primed = True
            self._on_local_clipboard()

        self.label = self.server_name or (self.client.desktop_name
                                          if self.client else "")
        self.connected = self.client is not None
        where = f"Connected to {self.label}" if self.label else "Connected"
        self._set_status(f"{where} - remote desktop {width}x{height}, "
                         "scaled to window")

    def _on_remote_clipboard(self, text):
        """The server copied something; mirror it locally."""
        if not (self.share_clipboard and self.active and text):
            return
        self._clipboard_echo = text
        QApplication.clipboard().setText(text)

    def _on_local_clipboard(self):
        """We copied something; offer it to the server."""
        if not (self.share_clipboard and self.active and self.client):
            return
        text = QApplication.clipboard().text()
        if not text or text == self._clipboard_echo:
            return  # came from the server, or we already sent it
        # Only remember it as sent if it actually went. Until the handshake
        # finishes the client refuses to send, and recording it here would mean
        # that text was never offered again.
        if self.client.send_clipboard(text):
            self._clipboard_echo = text

    def _on_disconnect(self, reason):
        # Asked first: the answer depends on the client that _teardown drops.
        retrying = self._should_reconnect()
        self._teardown()
        self._pending_history = None  # never connected, so nothing to remember

        if retrying and self._reconnect_attempt < RECONNECT_ATTEMPTS:
            # The count already made indexes the wait before the next one.
            delay = RECONNECT_DELAYS_MS[self._reconnect_attempt]
            self._set_status(
                f"Connection lost - reconnecting in {delay / 1000:g}s "
                f"(attempt {self._reconnect_attempt + 1} "
                f"of {RECONNECT_ATTEMPTS})...")
            self._reconnect_timer.start(delay)
            return

        self._set_status(f"Disconnected: {reason}" if reason else "Disconnected")
        # Only now, once the retries are spent, is it worth interrupting.
        if reason:
            self.failed.emit(reason)


class MainWindow(QMainWindow):
    def __init__(self, settings=None):
        super().__init__()
        self._settings = settings
        self._windowed_geometry = None
        self._update_checker = None
        self._available_release = None
        self._manual_update_check = False
        self._closing = False
        self.setWindowTitle("OpenVNCViewer")

        # A splitter, so the sidebar can be dragged wider or narrower. It
        # collapses with its own « button, never by being dragged shut.
        self.splitter = QSplitter(Qt.Horizontal)
        self.splitter.setChildrenCollapsible(False)
        self.splitter.setHandleWidth(4)
        self.splitter.setStyleSheet("QSplitter::handle { background-color: palette(mid); }")
        self.splitter.splitterMoved.connect(self._remember_sidebar_width)
        # The sidebar's share of the window, kept so it reopens where it was.
        self._sidebar_fraction = SIDEBAR_FRACTION

        # Left sidebar with saved servers
        self.history = ServerHistory(default_history_path())
        self.host_panel = HostListPanel(self.history)
        self.host_panel.connect_requested.connect(self._on_panel_connect_requested)
        self.host_panel.add_requested.connect(self._on_panel_add_requested)
        self.host_panel.edit_requested.connect(self._on_panel_edit_requested)
        self.host_panel.disconnect_requested.connect(self._on_panel_disconnect_requested)
        self.host_panel.refresh_requested.connect(self._on_panel_refresh_requested)
        self.splitter.addWidget(self.host_panel)

        # One Session per tab. The tab bar only appears once there is a second,
        # so a single session looks the way the viewer always has.
        self.tabs = QTabWidget()
        self.tabs.setDocumentMode(True)
        self.tabs.setTabsClosable(True)
        self.tabs.setMovable(True)  # dragged into any order
        self.tabs.tabCloseRequested.connect(self.close_tab)
        self.splitter.addWidget(self.tabs)

        self.setCentralWidget(self.splitter)

        self.status = QLabel("Not connected")
        self.statusBar().addWidget(self.status)
        self.update_notice = QPushButton()
        self.update_notice.setFlat(True)
        self.update_notice.clicked.connect(self.show_available_update)
        self.statusBar().addPermanentWidget(self.update_notice)
        self.update_notice.hide()
        self.resize(1400, 800)  # Wider to accommodate sidebar

        # Takes Alt+Tab and the like from Windows while the remote has focus.
        # One per window: it serves whichever session is in front.
        self._key_hook = KeyboardHook(self._remote_has_keyboard,
                                      self._send_system_key)
        QApplication.clipboard().dataChanged.connect(self._on_local_clipboard)

        file_menu = self.menuBar().addMenu("&File")
        file_menu.addAction("&Connect...", self.prompt_connect)
        file_menu.addAction("&Disconnect", self.disconnect)
        file_menu.addSeparator()
        file_menu.addAction("E&xit", self.close)

        self._was_maximized = False
        self.fullscreen_action = QAction("&Full screen", self)
        self.fullscreen_action.setCheckable(True)
        self.fullscreen_action.setShortcut(QKeySequence(Qt.Key_F11))
        self.fullscreen_action.setShortcutContext(Qt.ApplicationShortcut)
        self.fullscreen_action.toggled.connect(self.set_fullscreen)
        view_menu = self.menuBar().addMenu("&View")
        view_menu.addAction(self.fullscreen_action)

        # Toggle sidebar action
        self.toggle_sidebar_action = QAction("Show &Sidebar", self)
        self.toggle_sidebar_action.setCheckable(True)
        self.toggle_sidebar_action.setChecked(True)
        self.toggle_sidebar_action.triggered.connect(self._toggle_sidebar)
        view_menu.addAction(self.toggle_sidebar_action)
        # The panel's own « and » buttons must keep the menu tick truthful.
        self.host_panel.collapsed_changed.connect(self._on_sidebar_collapsed)

        view_menu.addSeparator()
        self.next_tab_action = QAction("&Next Tab", self)
        self.next_tab_action.setShortcut(QKeySequence("Ctrl+Alt+PgDown"))
        self.next_tab_action.triggered.connect(lambda: self._step_tab(1))
        self.previous_tab_action = QAction("&Previous Tab", self)
        self.previous_tab_action.setShortcut(QKeySequence("Ctrl+Alt+PgUp"))
        self.previous_tab_action.triggered.connect(lambda: self._step_tab(-1))
        for action in (self.next_tab_action, self.previous_tab_action):
            action.setShortcutContext(Qt.ApplicationShortcut)
            view_menu.addAction(action)

        # Also owned by the window, so F11 still works once the menu bar is
        # hidden - otherwise full screen would be a one-way door. The same
        # goes for switching tabs.
        for action in (self.fullscreen_action, self.next_tab_action,
                       self.previous_tab_action):
            self.addAction(action)

        help_menu = self.menuBar().addMenu("&Help")
        self.check_updates_action = help_menu.addAction(
            "Check for &updates...", lambda: self.check_for_updates())
        self.check_updates_startup_action = QAction("Check for updates at &startup", self)
        self.check_updates_startup_action.setCheckable(True)
        self.check_updates_startup_action.triggered.connect(self._save_preferences)
        help_menu.addAction(self.check_updates_startup_action)
        help_menu.addSeparator()
        help_menu.addAction("&About", self.show_about)

        # Alt+F, Alt+V and Alt+H belong to the remote while a session is up.
        # The titles are restored on disconnect, so keyboard access to the
        # menus is only given up for as long as something else needs the key.
        self._menus = [(file_menu, "&File"), (view_menu, "&View"),
                       (help_menu, "&Help")]
        self.last_connection = ("", 5900, "", WHEEL_SPEED_DEFAULT)

        # Last, since bringing a session to the front updates the menus.
        self.tabs.currentChanged.connect(self._on_tab_changed)
        self._add_session()

        self._restore_preferences()
        if self.check_updates_startup_action.isChecked():
            QTimer.singleShot(0, self._check_startup_updates)

    # --------------------------------------------------------------- sessions

    @property
    def session(self):
        """The session in front: the one the menus, keys and clipboard serve."""
        return self.tabs.currentWidget()

    def sessions(self):
        return [self.tabs.widget(i) for i in range(self.tabs.count())]

    def _add_session(self):
        session = Session()
        session.changed.connect(self._sync)
        session.remember.connect(self._remember)
        session.failed.connect(
            lambda reason: self._on_session_failed(session, reason))
        self.tabs.addTab(session, "Not connected")
        return session

    def _tab_for(self, host):
        """The tab showing, redialling or last refused by host, preferring
        the one in front; None if there is none."""
        return next((session for session in [self.session] + self.sessions()
                     if session.host == host), None)

    def _step_tab(self, step):
        self.tabs.setCurrentIndex(
            (self.tabs.currentIndex() + step) % self.tabs.count())

    def close_tab(self, index):
        """End a tab's session. The last tab stays, as an empty one."""
        session = self.tabs.widget(index)
        session.disconnect()
        if self.tabs.count() > 1:
            self.tabs.removeTab(index)
            session.deleteLater()

    def _on_tab_changed(self):
        current = self.session
        for session in self.sessions():
            session.set_active(session is current)
        if current.client is not None:
            current.view.setFocus()
        reason, current.unseen_failure = current.unseen_failure, ""
        self._sync()
        if reason:
            QMessageBox.warning(self, "Disconnected", reason)

    def _sync(self):
        """Bring the window into line with its sessions after any change."""
        sessions = self.sessions()
        bar = self.tabs.tabBar()
        for index, session in enumerate(sessions):
            self.tabs.setTabText(index, session.label or session.host
                                 or "Not connected")
            # A tab behind another that gave up says so until it is looked at.
            failed = bool(session.unseen_failure)
            bar.setTabTextColor(index, QColor(Qt.red) if failed else QColor())
            self.tabs.setTabIcon(index, self.style().standardIcon(
                QStyle.SP_MessageBoxWarning) if failed else QIcon())
        # Full screen belongs to the remote desktop alone.
        bar.setVisible(len(sessions) > 1
                       and not self.fullscreen_action.isChecked())
        self.host_panel.set_connected_hosts(
            session.host for session in sessions if session.connected)

        session = self.session
        self.setWindowTitle(f"{session.label} - OpenVNCViewer" if session.label
                            else "OpenVNCViewer")
        self.status.setText(session.status_text)
        live = session.client is not None
        self._set_menu_mnemonics(not live)
        # Never left taking keys for a window with no session behind it.
        if live and session.send_alt_shortcuts:
            self._key_hook.install()
        else:
            self._key_hook.uninstall()

    def _remember(self, positional, session):
        self.history.remember(*positional, **session)
        self.host_panel.refresh_list()  # highlighted again by _sync

    def _on_session_failed(self, session, reason):
        if session is self.session:
            QMessageBox.warning(self, "Disconnected", reason)
        else:
            # Not now: it would be about a desktop you are not looking at.
            session.unseen_failure = reason
            self._sync()

    def _remote_has_keyboard(self):
        """Whether a key typed now would go to the remote session.

        Asked by the keyboard hook for every key on the machine, so the remote
        view must have focus in the active window: a key typed into the
        sidebar, a dialog or another application is none of ours.
        """
        session = self.session
        return bool(session.client and self.isActiveWindow()
                    and session.view.hasFocus())

    def _send_system_key(self, keysym, down):
        if self.session.client:
            self.session.client.send_key(keysym, down)

    def _on_local_clipboard(self):
        self.session._on_local_clipboard()

    def connect_to(self, host, port, username, password,
                   wheel_speed=WHEEL_SPEED_DEFAULT, server_name="",
                   save_password=False, share_clipboard=True,
                   alt_is_command=True, auto_reconnect=False,
                   send_alt_shortcuts=True, picture_quality="high",
                   new_tab=False):
        """Connect the session in front, replacing whatever it was showing,
        or a new tab - unless the one in front is idle, which is used rather
        than left behind empty."""
        self.last_connection = (host, port, username, wheel_speed)
        # Revoking a saved password is not a history update and must not wait
        # for the connection to succeed. Untick the box, fail to connect, and
        # deferring this would leave the old token on disk after the user asked
        # for it to be gone. Clears the token in place, so an unknown host still
        # records nothing and a known one keeps its place in the list.
        if not save_password:
            self.history.forget_password(host)
        session = self.session
        if new_tab and not session.idle:
            session = self._add_session()
            self.tabs.setCurrentWidget(session)
        session.connect_to(host, port, username, password, wheel_speed,
                           server_name, save_password, share_clipboard,
                           alt_is_command, auto_reconnect,
                           send_alt_shortcuts, picture_quality)

    def disconnect(self):
        """The user asked to stop the session in front."""
        self.session.disconnect()

    # ------------------------------------------------------------ preferences

    def _restore_preferences(self):
        if self._settings is None:
            return
        geometry = self._settings.value("window/geometry")
        if isinstance(geometry, QByteArray):
            # Qt also brings a window back onto an available screen when the
            # monitor it used to occupy has been disconnected.
            self.restoreGeometry(geometry)
        try:
            fraction = float(self._settings.value("sidebar/fraction", SIDEBAR_FRACTION))
        except (TypeError, ValueError):
            fraction = SIDEBAR_FRACTION
        if 0 < fraction < 1:
            self._sidebar_fraction = min(fraction, SIDEBAR_MAX_RESTORED_FRACTION)
        self.host_panel.sort_by_last_used.setChecked(
            self._settings.value("sidebar/sort_by_last_used", False, type=bool))
        self.host_panel.set_collapsed(
            not self._settings.value("sidebar/visible", True, type=bool))
        self.check_updates_startup_action.setChecked(
            self._settings.value("updates/check_on_startup", False, type=bool))

    def _save_preferences(self):
        if self._settings is None:
            return
        # Closing in full screen should restore the window that preceded it,
        # not reopen with hidden controls or overwrite its normal geometry.
        geometry = (self._windowed_geometry if self.isFullScreen()
                    else self.saveGeometry())
        self._settings.setValue("window/geometry", geometry)
        self._settings.setValue("sidebar/fraction", self._sidebar_fraction)
        self._settings.setValue("sidebar/visible", self.toggle_sidebar_action.isChecked())
        self._settings.setValue("sidebar/sort_by_last_used",
                                self.host_panel.sort_by_last_used.isChecked())
        self._settings.setValue("updates/check_on_startup",
                                self.check_updates_startup_action.isChecked())
        self._settings.sync()

    def _check_startup_updates(self):
        if not self._closing and self.check_updates_startup_action.isChecked():
            self.check_for_updates(manual=False)

    def check_for_updates(self, manual=True):
        if self._closing or not self.check_updates_action.isEnabled():
            return
        if self._update_checker is None:
            self._update_checker = UpdateChecker(self)
            self._update_checker.finished.connect(self._on_update_check)
        self._manual_update_check = manual
        self.check_updates_action.setEnabled(False)
        self.check_updates_action.setText("Checking for updates...")
        self._update_checker.check()

    def _on_update_check(self, release, error):
        if self._closing:
            return
        self.check_updates_action.setEnabled(True)
        self.check_updates_action.setText("Check for &updates...")
        if error:
            if self._manual_update_check:
                QMessageBox.warning(self, "Update check", error)
            return
        self._available_release = release
        self.update_notice.setVisible(release is not None)
        if release is not None:
            self.update_notice.setText(f"Version {release.version} available")
            # Startup checks never steal focus or interrupt a VNC session.
            if self._manual_update_check:
                self.show_available_update()
        elif self._manual_update_check:
            QMessageBox.information(self, "Update check",
                                    "You are running the latest stable version.")

    def show_available_update(self):
        release = self._available_release
        if release is None:
            return
        message = QMessageBox(self)
        message.setWindowTitle("Update available")
        message.setIcon(QMessageBox.Information)
        message.setTextFormat(Qt.PlainText)
        message.setText(f"OpenVNCViewer {release.version} is available.\n"
                        f"You are running {__version__}.\n\n"
                        "Open the official release page to download it.")
        if release.notes:
            message.setDetailedText(release.notes)
        open_release = message.addButton("Open release page", QMessageBox.AcceptRole)
        later = message.addButton("Later", QMessageBox.RejectRole)
        message.setDefaultButton(later)
        message.exec()
        if message.clickedButton() == open_release:
            QDesktopServices.openUrl(QUrl(release.url))

    def _set_menu_mnemonics(self, enabled):
        """Take the menu bar out of the Alt namespace while a session is up.

        RemoteView claims ShortcutOverride, but a mnemonic is matched
        application-wide rather than at the focused widget, so Alt+V could
        still open the View menu. Removing the mnemonic removes the shortcut
        entirely, which does not depend on where Qt routes the event.
        """
        for menu, title in self._menus:
            menu.setTitle(title if enabled else title.replace("&", ""))

    def set_fullscreen(self, enabled):
        """Give the whole screen to the remote desktop, chrome included.

        The framebuffer is not renegotiated - this only changes how much room
        the scaler has, so the remote desktop simply gets drawn larger.
        """
        # Whatever is held down now would otherwise stick: the remote never
        # sees the release, because the window is busy changing state.
        self.session.view.release_all_keys()

        self.menuBar().setVisible(not enabled)
        self.statusBar().setVisible(not enabled)
        if enabled:
            self._windowed_geometry = self.saveGeometry()
            self._was_maximized = self.isMaximized()
            self.showFullScreen()
        elif self._was_maximized:
            self.showMaximized()
        else:
            self.showNormal()
        self.session.view.setFocus()
        self._sync()  # the tab bar is hidden in full screen

    def show_about(self):
        # Built rather than using QMessageBox.about() so the Bitcoin address is
        # selectable for copying and the links are actually clickable.
        about = QMessageBox(self)
        about.setWindowTitle("About OpenVNCViewer")
        about.setTextFormat(Qt.RichText)
        about.setTextInteractionFlags(Qt.TextBrowserInteraction)
        about.setText(
            f"<b>OpenVNCViewer for Windows {__version__}</b>"
            "<p>A multi-tab, multi-connection VNC viewer for 64-bit Windows, "
            "for macOS Screen Sharing and standard VNC servers. Each session "
            "runs in its own tab, and each remote desktop is scaled to "
            "whatever size the client window is.</p>"
            # The GPL asks interactive programs to carry a warranty notice.
            "<p>Copyright &copy; 2026 The OpenVNCViewer contributors.<br>"
            "This program comes with ABSOLUTELY NO WARRANTY. It is free "
            "software, and you are welcome to redistribute it under the terms "
            "of the GNU General Public License, version 3 or later.</p>"
            f'<p><a href="{HOMEPAGE}">{HOMEPAGE}</a></p>'
            "<hr>"
            f"<p>{DONATION_MESSAGE}</p>"
            "<p>Send Bitcoin:<br>"
            f'<a href="bitcoin:{DONATION_ADDRESS}" '
            'style="font-family: monospace;">'
            f"{DONATION_ADDRESS}</a></p>")
        # QMessageBox does not always let its label follow links on its own.
        for label in about.findChildren(QLabel):
            label.setOpenExternalLinks(True)
        about.exec()

    def prompt_connect(self):
        dialog = ConnectDialog(*self.last_connection, history=self.history,
                               parent=self)
        self._connect_from_dialog(dialog)

    def _connect_from_dialog(self, dialog):
        """Connect with the values from an accepted standard dialog."""
        accepted = dialog.exec() == QDialog.Accepted
        # The dialog's Remove button edits history whether or not it was
        # accepted, so the sidebar must catch up either way.
        self.host_panel.refresh_list()
        self._sync()  # the refresh dropped the connected highlight
        if accepted:
            (host, port, username, password, wheel_speed, name,
             save_password, share_clipboard, alt_is_command,
             auto_reconnect, send_alt_shortcuts,
             picture_quality) = dialog.values()
            if host:
                # The server's own tab if it has one, with the settings just
                # chosen; otherwise a tab of its own.
                existing = self._tab_for(host)
                if existing is not None:
                    self.tabs.setCurrentWidget(existing)
                self.connect_to(host, port, username, password, wheel_speed,
                                name, save_password, share_clipboard,
                                alt_is_command, auto_reconnect,
                                send_alt_shortcuts, picture_quality,
                                new_tab=existing is None)

    def _on_panel_connect_requested(self, host, port, server_name, where=""):
        """Handle connection request from sidebar panel.

        `where` is "new" or "current" tab. Without one (a double-click) it is
        the server's own tab, if it has one, and otherwise a new one.
        """
        if not where:
            existing = self._tab_for(host)
            if existing is None:
                where = "new"
            else:
                self.tabs.setCurrentWidget(existing)
                if not existing.idle:
                    return  # already up, or already redialling
                where = "current"
        new_tab = where == "new"

        # Find the server entry in history
        entry = None
        for hist_entry in self.history.entries():
            if hist_entry["host"] == host and hist_entry["port"] == port:
                entry = hist_entry
                break

        if not entry:
            # Fallback: just use the host and port
            self.connect_to(host, port, "", "", server_name=server_name,
                            new_tab=new_tab)
            return

        # Use saved credentials from history
        username = entry.get("username", "")
        # History stores a DPAPI token, not a plaintext password.  The
        # connection dialog decrypts it before calling connect_to(); the
        # sidebar must follow the same path or the token itself is sent to the
        # VNC server and authentication fails.
        password = secretstore.decrypt(entry.get("password", "")) or ""
        wheel_speed = self._saved_wheel_speed(entry)

        self.connect_to(
            host, port, username, password,
            wheel_speed=wheel_speed,
            server_name=server_name or entry.get("name", ""),
            save_password=bool(password),
            share_clipboard=entry.get("share_clipboard", True),
            alt_is_command=entry.get("alt_is_command", True),
            auto_reconnect=entry["auto_reconnect"],
            send_alt_shortcuts=entry["send_alt_shortcuts"],
            picture_quality=entry["picture_quality"],
            new_tab=new_tab
        )

    @staticmethod
    def _saved_wheel_speed(entry):
        """The server's saved speed, or the type default when it has none.

        History stores None for a server saved before wheel speeds existed,
        so `.get` with a default is not enough. Same rule as ConnectDialog: a
        username means a Mac.
        """
        if entry["wheel_speed"] is not None:
            return entry["wheel_speed"]
        return WHEEL_SPEED_DEFAULT if entry["username"] else WHEEL_SPEED_RAW

    def _on_panel_edit_requested(self, host, port):
        """Open the standard Connect dialog pre-filled from a sidebar item."""
        entry = next((item for item in self.history.entries()
                      if item["host"] == host and item["port"] == port), None)
        if not entry:
            return

        dialog = ConnectDialog(
            host,
            port,
            entry.get("username", ""),
            self._saved_wheel_speed(entry),
            entry.get("share_clipboard", True),
            entry.get("alt_is_command", True),
            entry.get("auto_reconnect", True),
            entry["send_alt_shortcuts"],
            entry["picture_quality"],
            history=self.history,
            parent=self,
        )
        self._connect_from_dialog(dialog)

    def _on_panel_add_requested(self):
        """Open an empty standard connection dialog for a new server."""
        dialog = ConnectDialog(history=self.history, parent=self)
        self._connect_from_dialog(dialog)

    def _on_panel_disconnect_requested(self, host):
        """Disconnect every tab on a server, from the sidebar menu."""
        for session in self.sessions():
            if session.host == host:
                session.disconnect()

    def _on_panel_refresh_requested(self):
        """Refresh the host list panel."""
        self.host_panel.refresh_list()

    def resizeEvent(self, event):
        super().resizeEvent(event)
        # Hold the sidebar to its share whenever the window changes size. Doing
        # it only on first show missed a window restored maximized: it is first
        # shown at its normal size, where the sidebar's minimum can inflate the
        # share, and maximizing then stretched that inflated sidebar.
        if not self.host_panel.body.isHidden():
            self._apply_sidebar_width()

    def _on_sidebar_collapsed(self, collapsed):
        self.toggle_sidebar_action.setChecked(not collapsed)
        if not collapsed:
            # The splitter left it at button width; give it its share back.
            self._apply_sidebar_width()

    def _apply_sidebar_width(self):
        # The splitter's own width, not the sum of sizes(): mid-resize those
        # still describe the old layout.
        total = self.splitter.width() - self.splitter.handleWidth()
        sidebar = round(total * self._sidebar_fraction)
        self.splitter.setSizes([sidebar, total - sidebar])

    def _remember_sidebar_width(self):
        sizes = self.splitter.sizes()
        if self.host_panel.body.isVisible() and sum(sizes):
            self._sidebar_fraction = sizes[0] / sum(sizes)

    def _toggle_sidebar(self):
        """Toggle sidebar visibility."""
        self.host_panel.set_collapsed(not self.toggle_sidebar_action.isChecked())

    def closeEvent(self, event):
        live = [session for session in self.sessions() if not session.idle]
        if len(live) > 1 and QMessageBox.question(
                self, "Close OpenVNCViewer",
                f"Close all {len(live)} sessions?",
                QMessageBox.Yes | QMessageBox.No,
                QMessageBox.No) != QMessageBox.Yes:
            event.ignore()
            return
        self._closing = True
        if self._update_checker is not None:
            self._update_checker.cancel()
        self._save_preferences()
        for session in self.sessions():
            session.disconnect()
        super().closeEvent(event)
