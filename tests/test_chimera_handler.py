"""
Chimera Multi-Handler - Unit Tests
Checks if the Chimera Handler correctly integrates with the framework:
- Session management registration
- Protocol handling (send/recv)
- Compatibility with BaseHandler
"""

import os
import sys
import unittest
from unittest.mock import MagicMock, patch

# Add project root to path
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

# Import necessary modules
from core.shared_state import shared_state
from modules.payloads.python.chimera.handler import (
    Handler,
    discover_local_modules,
    format_local_modules,
)


class TestChimeraModuleDiscovery(unittest.TestCase):
    """Operatör tarafındaki yüklenebilir modül keşfi testleri."""

    def test_discovers_modules_with_summary(self):
        import tempfile
        from pathlib import Path

        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            (base / "alpha.py").write_text(
                '"""Alpha modülü: sistem bilgisi.\n\nDetay.\n"""\n'
                "def run():\n    return 'a'\n",
                encoding="utf-8",
            )
            (base / "beta.py").write_text(
                "def helper():\n    return 'b'\n", encoding="utf-8"
            )
            (base / "_private.py").write_text("x = 1\n", encoding="utf-8")

            modules = discover_local_modules(base)
            names = [m["name"] for m in modules]

            self.assertEqual(names, ["alpha", "beta"])
            self.assertEqual(modules[0]["summary"], "Alpha modülü: sistem bilgisi.")

    def test_format_lists_usage_hints(self):
        modules = [
            {
                "name": "alpha",
                "path": "/tmp/alpha.py",
                "summary": "Alpha modülü",
                "imports": ["os"],
                "non_stdlib": [],
                "bridge": False,
                "error": "",
            }
        ]

        text = format_local_modules(modules, "/tmp")

        self.assertIn("Doğrudan yüklenebilir agent modülleri", text)
        self.assertIn("alpha", text)
        self.assertIn("loadmodule", text)
        self.assertIn("runmodule", text)
        self.assertIn("listmodules", text)

    def test_format_groups_bridge_modules_separately(self):
        modules = [
            {
                "name": "plain",
                "path": "/tmp/plain.py",
                "summary": "",
                "imports": ["os"],
                "non_stdlib": [],
                "bridge": False,
                "error": "",
            },
            {
                "name": "bridged",
                "path": "/tmp/bridged.py",
                "summary": "",
                "imports": ["core.module"],
                "non_stdlib": ["core"],
                "bridge": True,
                "error": "",
            },
        ]

        text = format_local_modules(modules, "/tmp")

        self.assertIn("Doğrudan yüklenebilir agent modülleri", text)
        self.assertIn("Framework post modülleri", text)
        self.assertIn("bridged", text)

    def test_analyze_detects_bridge_and_agent_imports(self):
        import tempfile
        from pathlib import Path

        from modules.payloads.python.chimera.handler import (
            analyze_local_module,
            module_load_blocker,
        )

        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "bridge.py"
            path.write_text(
                "from core.module import BaseModule\n"
                'AGENT_CODE = r"""\n'
                "import os\n"
                "def run():\n"
                "    return os.name\n"
                '"""\n',
                encoding="utf-8",
            )

            info = analyze_local_module(path)

            self.assertTrue(info["bridge"])
            self.assertIn("core", info["non_stdlib"])
            self.assertEqual(info["agent_imports"], ["os"])
            self.assertEqual(info["agent_non_stdlib"], [])
            self.assertIsNone(module_load_blocker(info))

    def test_blocker_rejects_third_party_import_unless_forced(self):
        from modules.payloads.python.chimera.handler import module_load_blocker

        info = {
            "name": "richmod",
            "path": "/tmp/richmod.py",
            "summary": "",
            "imports": ["rich"],
            "non_stdlib": ["rich"],
            "bridge": False,
            "error": "",
        }

        self.assertIn("standart kütüphanesi", module_load_blocker(info))
        self.assertIsNone(module_load_blocker(info, force=True))

    def test_format_handles_missing_directory(self):
        text = format_local_modules([], "/tmp/does-not-exist")

        self.assertIn("Yüklenebilir modül bulunamadı", text)
        self.assertIn("loadmodule", text)

    def test_default_directory_contains_post_modules(self):
        modules = discover_local_modules()
        names = {m["name"] for m in modules}

        self.assertIn("enum_system", names)
        self.assertIn("example_post", names)


class TestChimeraHandler(unittest.TestCase):
    def setUp(self):
        self.options = {"LHOST": "127.0.0.1", "LPORT": 4444}
        # Disable SSL cert generation for tests
        with patch(
            "modules.payloads.python.chimera.handler.Handler.check_and_generate_cert"
        ):
            self.handler = Handler(self.options)

        # Mock session manager
        self.mock_session_manager = MagicMock()
        shared_state.session_manager = self.mock_session_manager

    def test_handler_initialization(self):
        """Handler correctly initializes with options."""
        self.assertEqual(self.handler.lhost, "127.0.0.1")
        self.assertEqual(self.handler.lport, 4444)
        self.assertIsNone(self.handler.session_id)

    def test_send_data_protocol(self):
        """send_data uses HTTP Response format (Obfuscation)."""
        mock_sock = MagicMock()
        self.handler.client_sock = mock_sock

        test_msg = "test_command"
        self.handler.send_data(test_msg)

        # Verify call contains key parts
        args, _ = mock_sock.sendall.call_args
        sent_data = args[0]

        self.assertIn(b"HTTP/1.1 200 OK", sent_data)
        self.assertIn(b"Content-Length: " + str(len(test_msg)).encode(), sent_data)
        self.assertIn(test_msg.encode("utf-8"), sent_data)

    @patch("builtins.print")  # Suppress print output during tests
    def test_recv_data_protocol(self, mock_print):
        """recv_data correctly parses HTTP Request body."""
        mock_sock = MagicMock()
        self.handler.client_sock = mock_sock

        test_response = "agent_response"
        encoded_resp = test_response.encode("utf-8")

        # HTTP Request Simulation
        http_header = (
            b"POST /api/v1/sync HTTP/1.1\r\n"
            b"Host: 127.0.0.1\r\n"
            b"Content-Length: " + str(len(encoded_resp)).encode() + b"\r\n"
            b"\r\n"
        )

        # Mock socket behaviors:
        # First call to recv(1) returns the whole header (Mock ignores bufsize)
        # Second call to recv(content_length) returns the body
        mock_sock.recv.side_effect = [http_header, encoded_resp]

        result = self.handler.recv_data()
        self.assertEqual(result, test_response)

    @patch("modules.payloads.python.chimera.handler.print")
    @patch("builtins.input", side_effect=["modules", KeyboardInterrupt])
    def test_modules_command_lists_local_candidates(self, mock_input, mock_print):
        """'modules' komutu yüklenebilir yerel modülleri listeler."""
        self.handler.session_id = 7

        self.handler.interactive_session()

        output = "\n".join(str(call.args[0]) for call in mock_print.call_args_list)
        self.assertIn("Doğrudan yüklenebilir agent modülleri", output)
        self.assertIn("enum_system", output)
        self.assertIn("loadmodule", output)
        self.assertIn("runmodule", output)

    @patch("modules.payloads.python.chimera.handler.print")
    @patch("builtins.input", side_effect=["load modules", KeyboardInterrupt])
    def test_load_modules_shorthand_lists_modules(self, mock_input, mock_print):
        """'load modules' yanlış yazımı hedef shell'e gitmeden listeye yönlendirilir."""
        self.handler.session_id = 3

        self.handler.interactive_session()

        output = "\n".join(str(call.args[0]) for call in mock_print.call_args_list)
        self.assertIn("Doğrudan yüklenebilir agent modülleri", output)
        self.assertNotIn("command not found", output)

    @patch("modules.payloads.python.chimera.handler.print")
    @patch("builtins.input", side_effect=["load module enum_system", KeyboardInterrupt])
    def test_load_module_shorthand_suggests_loadmodule(self, mock_input, mock_print):
        """'load module <ad>' yanlış yazımı doğru komutu önerir."""
        self.handler.session_id = 3

        self.handler.interactive_session()

        output = "\n".join(str(call.args[0]) for call in mock_print.call_args_list)
        self.assertIn("doğrusu: loadmodule enum_system", output)

    @patch("modules.payloads.python.chimera.handler.sys.stdin")
    @patch("modules.payloads.python.chimera.handler.readline")
    def test_enable_line_editing_skips_non_tty(self, mock_readline, mock_stdin):
        """TTY olmayan akışta (test, pipe) readline'a dokunulmaz."""
        mock_stdin.isatty.return_value = False

        self.handler._enable_line_editing()

        mock_readline.read_history_file.assert_not_called()

    def test_enable_line_editing_loads_history_on_tty(self):
        """TTY oturumunda geçmiş dosyası okunur ve ok tuşları etkinleştirilir."""
        import tempfile

        with tempfile.TemporaryDirectory() as tmp:
            history = os.path.join(tmp, "chimera_history")
            with (
                patch(
                    "modules.payloads.python.chimera.handler.sys.stdin"
                ) as mock_stdin,
                patch(
                    "modules.payloads.python.chimera.handler.readline"
                ) as mock_readline,
                patch("modules.payloads.python.chimera.handler.atexit") as mock_atexit,
                patch(
                    "modules.payloads.python.chimera.handler.HISTORY_FILE", history
                ),
            ):
                mock_stdin.isatty.return_value = True

                self.handler._enable_line_editing()

            mock_readline.read_history_file.assert_called_once()
            mock_readline.parse_and_bind.assert_called_with("tab: complete")
            mock_atexit.register.assert_called_once()

    @patch("ssl.SSLContext")
    @patch("builtins.print")
    def test_handle_connection_flow(self, mock_print, mock_ssl_context):
        """handle_connection flow: SSL handshake -> recv sysinfo -> interactive session."""
        mock_client_sock = MagicMock()
        session_id = 101

        # SSL Wrappings
        mock_ssl_instance = mock_ssl_context.return_value
        mock_wrapped_sock = MagicMock()
        mock_ssl_instance.wrap_socket.return_value = mock_wrapped_sock
        mock_wrapped_sock.cipher.return_value = ("AES256-GCM", 256, "TLSv1.3")

        # Mock sysinfo response (HTTP format)
        sysinfo_msg = "OS: Linux | User: root"
        encoded_sys = sysinfo_msg.encode("utf-8")

        http_header = (
            b"POST /api/v1/sync HTTP/1.1\r\n"
            b"Content-Length: " + str(len(encoded_sys)).encode() + b"\r\n"
            b"\r\n"
        )

        # Socket recv sequence for the wrapped socket:
        # 1. Header (for sysinfo)
        # 2. Body (sysinfo)
        # 3. Header (for next interactive check - empty to break loop or input wait)
        mock_wrapped_sock.recv.side_effect = [http_header, encoded_sys, b"", b""]

        with patch("builtins.input", side_effect=KeyboardInterrupt):
            self.handler.handle_connection(mock_client_sock, session_id)

        # Verify session ID was stored
        self.assertEqual(self.handler.session_id, session_id)

        # Verify SSL wrapping happened
        mock_ssl_instance.wrap_socket.assert_called_with(
            mock_client_sock, server_side=True
        )

        # Verify session manager was updated (get_session called to add extra info)
        self.mock_session_manager.get_session.assert_called_with(session_id)


if __name__ == "__main__":
    unittest.main()
