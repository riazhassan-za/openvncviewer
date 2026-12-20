"""Tests for the text input feature."""

import threading
import time
import unittest
from unittest.mock import Mock

from openvncviewer.text_input import SHIFT_L, TextSender


class TestTextSenderCharConversion(unittest.TestCase):
    """Test character to keysym conversion."""

    def test_char_to_keysym_printable_ascii(self):
        """Test conversion of printable ASCII characters."""
        test_cases = [
            ('A', ord('A')),
            ('z', ord('z')),
            ('0', ord('0')),
            ('9', ord('9')),
            (' ', 0x20),
            ('!', ord('!')),
            ('~', ord('~')),
        ]
        for char, expected_sym in test_cases:
            with self.subTest(char=char):
                result = TextSender._char_to_keysym(char)
                self.assertEqual(result, expected_sym)

    def test_char_to_keysym_special_chars(self):
        """Test conversion of special characters."""
        test_cases = [
            ('\n', 0xFF0D),  # Return
            ('\r', 0xFF0D),  # Return
            ('\t', 0xFF09),  # Tab
        ]
        for char, expected_sym in test_cases:
            with self.subTest(char=repr(char)):
                result = TextSender._char_to_keysym(char)
                self.assertEqual(result, expected_sym)

    def test_char_to_keysym_unicode(self):
        """Test characters above Latin-1 use Unicode keysyms."""
        test_cases = [
            (chr(0x0100), 0x01000100),  # A with macron
            (chr(0x20AC), 0x010020AC),  # Euro sign
            (chr(0x201C), 0x0100201C),  # Left smart quote
        ]
        for char, expected_sym in test_cases:
            with self.subTest(char=char):
                result = TextSender._char_to_keysym(char)
                self.assertEqual(result, expected_sym)

    def test_char_to_keysym_latin1(self):
        """Test Latin-1 characters map to their code point."""
        self.assertEqual(TextSender._char_to_keysym(chr(0xE9)), 0xE9)

    def test_char_to_keysym_control_chars(self):
        """Test unmapped control characters return None."""
        for code in (0x00, 0x1B, 0x7F, 0x85, 0x9F):
            with self.subTest(code=hex(code)):
                self.assertIsNone(TextSender._char_to_keysym(chr(code)))

    def test_char_to_keysym_ascii_range(self):
        """Test that all ASCII printable characters map correctly."""
        # Test the full printable ASCII range
        for i in range(32, 127):  # Space to ~
            char = chr(i)
            keysym = TextSender._char_to_keysym(char)
            self.assertIsNotNone(
                keysym,
                f"Character {repr(char)} (ord={i}) should have a keysym"
            )
            self.assertEqual(
                keysym, i,
                f"Character {repr(char)} should map to its ASCII code"
            )


class TestTextSenderInit(unittest.TestCase):
    """Test TextSender initialization."""

    def test_init_defaults(self):
        """Test initialization with default parameters."""
        mock_client = Mock()
        sender = TextSender(mock_client)

        self.assertEqual(sender._client, mock_client)
        self.assertEqual(sender._delay_ms, TextSender.DEFAULT_DELAY_MS)
        self.assertIsNone(sender._thread)

    def test_init_custom_delay(self):
        """Test initialization with custom delay."""
        mock_client = Mock()
        sender = TextSender(mock_client, delay_ms=100)

        self.assertEqual(sender._client, mock_client)
        self.assertEqual(sender._delay_ms, 100)


class TestTextSenderSendText(unittest.TestCase):
    """Test TextSender send_text functionality."""

    def setUp(self):
        """Set up test fixtures."""
        self.mock_client = Mock()
        self.sender = TextSender(self.mock_client, delay_ms=5)

    def test_send_text_empty(self):
        """Test sending empty text completes immediately."""
        finished = []
        self.sender.finished.connect(lambda: finished.append(True))

        self.sender.send_text("")

        self.assertEqual(finished, [True])

    def test_send_text_no_client(self):
        """Test sending text without a client returns error."""
        self.sender._client = None
        errors = []
        self.sender.error.connect(errors.append)

        self.sender.send_text("test")

        self.assertEqual(errors, ["No active connection"])

    def test_send_text_single_character(self):
        """Test sending a single character."""
        self.sender.send_text("A")

        # Give thread time to process
        if self.sender._thread:
            self.sender._thread.join(timeout=1.0)

        # Verify key was pressed and released
        self.mock_client.send_key.assert_called()
        # Should be called at least twice: press and release
        self.assertGreaterEqual(self.mock_client.send_key.call_count, 2)

    def test_send_text_multiple_characters(self):
        """Test sending multiple characters."""
        text = "Test123"
        self.sender.send_text(text)

        if self.sender._thread:
            self.sender._thread.join(timeout=2.0)

        # Each character should generate at least 2 calls (press + release)
        self.assertGreaterEqual(
            self.mock_client.send_key.call_count,
            len(text) * 2
        )

    def test_send_text_with_special_chars(self):
        """Test sending text with special characters."""
        text = "Hello\tWorld\n"
        self.sender.send_text(text)

        if self.sender._thread:
            self.sender._thread.join(timeout=2.0)

        # All characters should be processed
        self.mock_client.send_key.assert_called()

    def test_stop(self):
        """Test stopping text transmission."""
        self.sender.send_text("A" * 100)
        time.sleep(0.1)  # Let some characters be sent
        self.sender.stop()

        if self.sender._thread:
            self.sender._thread.join(timeout=2.0)

        # Should have sent at least one but not all characters
        call_count = self.mock_client.send_key.call_count
        self.assertGreater(call_count, 0)
        self.assertLess(call_count, 100 * 2)  # Not all characters


class TestTextSenderPassword(unittest.TestCase):
    """Test sending password-like strings."""

    def test_send_password_format(self):
        """Test sending a password-like string."""
        mock_client = Mock()
        sender = TextSender(mock_client, delay_ms=5)

        password = "P@ss123"
        sender.send_text(password)

        if sender._thread:
            sender._thread.join(timeout=2.0)

        # Password should be sent successfully
        self.assertGreater(mock_client.send_key.call_count, 0)

    def test_send_complex_password(self):
        """Test sending a complex password with special characters."""
        mock_client = Mock()
        sender = TextSender(mock_client, delay_ms=5)

        password = "P@ss!123#"
        sender.send_text(password)

        if sender._thread:
            sender._thread.join(timeout=2.0)

        # All characters should be processed: press + release for each, and
        # the same again for Shift around P, @, ! and #
        expected_calls = len(password) * 2 + 4 * 2
        self.assertEqual(mock_client.send_key.call_count, expected_calls)


class TestTextSenderShift(unittest.TestCase):
    """Shifted characters need Shift held: QEMU types the bare key otherwise."""

    def send(self, text):
        client = Mock()
        sender = TextSender(client, delay_ms=0)
        sender.send_text(text)
        sender._thread.join(timeout=2.0)
        return [call.args for call in client.send_key.call_args_list]

    def test_shift_is_held_around_a_shifted_character_only(self):
        self.assertEqual(self.send("1!a"), [
            (ord("1"), True), (ord("1"), False),
            (SHIFT_L, True), (ord("!"), True),
            (ord("!"), False), (SHIFT_L, False),
            (ord("a"), True), (ord("a"), False),
        ])

    def test_every_us_keyboard_character_is_typed_with_its_real_shift_state(self):
        plain = "`1234567890-=[]\\;',./abcdefghijklmnopqrstuvwxyz \n\t"
        shifted = '~!@#$%^&*()_+{}|:"<>?ABCDEFGHIJKLMNOPQRSTUVWXYZ'
        # Between them, all of printable ASCII: nothing is left unclassified.
        self.assertEqual(set(plain + shifted) - set("\n\t"),
                         {chr(code) for code in range(0x20, 0x7F)})
        for char in plain:
            with self.subTest(char=char):
                self.assertNotIn((SHIFT_L, True), self.send(char))
        for char in shifted:
            with self.subTest(char=char):
                self.assertEqual(self.send(char)[0], (SHIFT_L, True))
                self.assertEqual(self.send(char)[-1], (SHIFT_L, False))

    def test_stopping_mid_character_releases_shift(self):
        pressed = threading.Event()
        calls = []

        def send_key(keysym, down):
            calls.append((keysym, down))
            if (keysym, down) == (ord("!"), True):
                pressed.set()

        client = Mock()
        client.send_key.side_effect = send_key
        sender = TextSender(client, delay_ms=5000)
        sender.send_text("!!")
        self.assertTrue(pressed.wait(2.0))
        sender.stop()
        sender._thread.join(timeout=2.0)
        self.assertFalse(sender._thread.is_alive())
        self.assertEqual(calls, [(SHIFT_L, True), (ord("!"), True),
                                 (ord("!"), False), (SHIFT_L, False)])


if __name__ == '__main__':
    unittest.main()
