"""PTY yardımcıları — hedefli regresyon testleri."""

import socket
import threading
import unittest
from unittest.mock import MagicMock, patch

from core.pty_handler import PTYSession, detect_shell_type


class TestDetectShellType(unittest.TestCase):
    def test_parses_shell_path_and_restores_timeout(self):
        client, server = socket.socketpair()
        self.addCleanup(client.close)
        self.addCleanup(server.close)
        client.settimeout(7.0)

        def fake_shell():
            server.recv(4096)
            server.sendall(
                b"echo __MAH_SHELL_DETECT__${SHELL}__MAH_END__\n"
                b"__MAH_SHELL_DETECT__/bin/bash__MAH_END__\n"
            )

        worker = threading.Thread(target=fake_shell, daemon=True)
        worker.start()

        self.assertEqual(detect_shell_type(client, timeout=1.0), "/bin/bash")
        self.assertEqual(client.gettimeout(), 7.0)
        worker.join(timeout=1.0)

    def test_timeout_returns_none_and_restores_timeout(self):
        client, server = socket.socketpair()
        self.addCleanup(client.close)
        self.addCleanup(server.close)
        client.settimeout(5.0)

        self.assertIsNone(detect_shell_type(client, timeout=0.1))
        self.assertEqual(client.gettimeout(), 5.0)


class TestIOLoopLocalKeys(unittest.TestCase):
    """_io_loop yerel tuş yorumu — Ctrl+Z / Ctrl+] davranışı korunmalı."""

    def _run_loop(self, reads: list[bytes], session: PTYSession) -> None:
        with (
            patch("core.pty_handler.sys.stdin") as mock_stdin,
            patch("core.pty_handler.sys.stdout") as mock_stdout,
            patch("core.pty_handler.select.select", return_value=([0], [], [])),
            patch("core.pty_handler.os.read", side_effect=reads),
            patch("core.pty_handler.os.write"),
        ):
            mock_stdin.fileno.return_value = 0
            mock_stdout.fileno.return_value = 1
            session.running = True
            session._io_loop()

    def test_ctrl_z_backgrounds_and_sends_nothing(self):
        client, server = socket.socketpair()
        client.settimeout(0.2)
        self.addCleanup(client.close)
        self.addCleanup(server.close)
        session = PTYSession(server)

        self._run_loop([b"\x1a"], session)

        self.assertTrue(session._backgrounded)
        self.assertFalse(session.running)
        with self.assertRaises(TimeoutError):
            client.recv(1)

    def test_ctrl_c_is_forwarded_to_remote(self):
        client, server = socket.socketpair()
        client.settimeout(1.0)
        self.addCleanup(client.close)
        self.addCleanup(server.close)
        session = PTYSession(server)

        self._run_loop([b"\x03", b""], session)

        self.assertEqual(client.recv(1), b"\x03")
        self.assertTrue(session._backgrounded)

    def test_ctrl_bracket_opens_escape_menu(self):
        client, server = socket.socketpair()
        client.settimeout(0.2)
        self.addCleanup(client.close)
        self.addCleanup(server.close)
        session = PTYSession(server)
        session._print_escape_menu = MagicMock()

        self._run_loop([b"\x1d", b""], session)

        session._print_escape_menu.assert_called_once()
        with self.assertRaises(TimeoutError):
            client.recv(1)


if __name__ == "__main__":
    unittest.main()
