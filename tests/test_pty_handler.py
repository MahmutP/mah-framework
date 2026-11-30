"""PTY yardımcıları — hedefli regresyon testleri."""

import socket
import threading
import unittest

from core.pty_handler import detect_shell_type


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


if __name__ == "__main__":
    unittest.main()
