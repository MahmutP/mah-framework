import unittest
from unittest.mock import MagicMock

from core.console import Console
from core.hooks import HookType
from core.shared_state import shared_state


class TestConsoleShutdown(unittest.TestCase):
    """§8.1 regresyonu: shutdown() running zaten False olsa da kapanış
    adımlarını çalıştırmalı ve ikinci çağrıda tekrarlamamalı (idempotent)."""

    def setUp(self):
        # Console'u ağır __init__ (FileHistory, prompt session) olmadan kur.
        self.console = Console.__new__(Console)
        self.console.command_manager = MagicMock()
        self.console.running = False  # EOF/ardışık hata senaryosu: zaten False
        self.console._shutdown_done = False

        self.plugin_manager = MagicMock()
        self.session_manager = MagicMock()
        self._old_pm = shared_state.plugin_manager
        self._old_sm = shared_state.session_manager
        self._old_rec = shared_state.is_recording
        shared_state.plugin_manager = self.plugin_manager
        shared_state.session_manager = self.session_manager
        shared_state.is_recording = False

    def tearDown(self):
        shared_state.plugin_manager = self._old_pm
        shared_state.session_manager = self._old_sm
        shared_state.is_recording = self._old_rec

    def test_shutdown_runs_even_when_not_running(self):
        # Eski hata: running False iken erken return → kapanış atlanıyordu.
        self.console.shutdown()
        self.plugin_manager.trigger_hook.assert_called_once_with(HookType.ON_SHUTDOWN)
        self.session_manager.shutdown_all.assert_called_once()

    def test_shutdown_is_idempotent(self):
        self.console.shutdown()
        self.console.shutdown()  # ikinci çağrı hiçbir şeyi tekrarlamamalı
        self.plugin_manager.trigger_hook.assert_called_once_with(HookType.ON_SHUTDOWN)
        self.session_manager.shutdown_all.assert_called_once()


if __name__ == "__main__":
    unittest.main()
