"""
Chimera In-Memory Module Loading Tests
Agent'ın modül yükleme, listeleme ve çalıştırma yeteneklerini test eder.
"""

import base64
import os
import sys
import types
import unittest

# Proje kökünü path'e ekle
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))


def _load_chimera_agent_class():
    """chimera agent sınıfını yükle"""
    from modules.payloads.python.chimera.generate import Payload

    gen = Payload()
    gen.set_option_value("LHOST", "127.0.0.1")
    gen.set_option_value("LPORT", 9999)
    code = gen.generate()["code"]

    module = types.ModuleType("chimera_agent_test")
    exec(compile(code, "<chimera_agent>", "exec"), module.__dict__)
    return module.ChimeraAgent


ChimeraAgent = _load_chimera_agent_class()


def _b64(source: str) -> str:
    return base64.b64encode(source.encode()).decode()


class TestModuleLoading(unittest.TestCase):
    """In-Memory Module Loading testleri"""

    def setUp(self):
        self.agent = ChimeraAgent("127.0.0.1", 9999)

    def test_loadmodule_basic(self):
        """Modül yüklenir ve public fonksiyonlar raporlanır."""
        result = self.agent.execute_command(
            "loadmodule testmod "
            + _b64(
                "def hello():\n"
                "    return 'Hello from module!'\n"
                "def add(a, b):\n"
                "    return a + b\n"
            )
        )

        self.assertIn("başarıyla yüklendi", result)
        self.assertIn("add, hello", result)
        self.assertIn("Çalıştır: runmodule testmod add <a> <b>", result)
        self.assertIn("testmod", self.agent.loaded_modules)

    def test_loadmodule_without_public_functions(self):
        """Sadece üst seviye kod içeren modül de yüklenebilir."""
        result = self.agent.execute_command(
            "loadmodule sideeffect " + _b64("VALUE = 42\n")
        )

        self.assertIn("başarıyla yüklendi", result)
        self.assertIn("Public fonksiyon yok", result)

    def test_loadmodule_invalid_base64(self):
        """Geçersiz base64 yükleme hatası döndürür."""
        result = self.agent.execute_command("loadmodule badmod invalid_base64!!!")

        self.assertIn("Modül yükleme hatası", result)

    def test_loadmodule_syntax_error(self):
        """Syntax hatası olan modül yüklenemez."""
        result = self.agent.execute_command(
            "loadmodule broken " + _b64("def broken(\n    return 'oops'")
        )

        self.assertIn("Modül yükleme hatası", result)
        self.assertNotIn("broken", self.agent.loaded_modules)

    def test_runmodule_success(self):
        """Yüklenmiş modülün fonksiyonu çalıştırılır (sondaki virgül tolere edilir)."""
        self.agent.execute_command(
            "loadmodule greeter "
            + _b64("def greet(name):\n    return f'Merhaba, {name}!'\n")
        )

        result = self.agent.execute_command("runmodule greeter, greet Chimera,")

        self.assertEqual(result, "Merhaba, Chimera!")

    def test_runmodule_default_function(self):
        """Fonksiyon verilmezse 'run' çağrılır; modül adındaki virgül tolere edilir."""
        self.agent.execute_command(
            "loadmodule runner " + _b64("def run():\n    return 'default'\n")
        )

        self.assertEqual(self.agent.execute_command("runmodule runner,"), "default")

    def test_runmodule_module_not_loaded(self):
        """Yüklenmemiş modül çalıştırma hatası yol gösterir."""
        result = self.agent.execute_command("runmodule nonexistent func")

        self.assertIn("yüklü değil", result)
        self.assertIn("listmodules", result)
        self.assertIn("Örnek   : loadmodule nonexistent", result)
        self.assertIn("runmodule nonexistent run", result)

    def test_runmodule_without_arguments_shows_usage(self):
        """Argümansız runmodule kullanım örneği döndürür."""
        result = self.agent.execute_command("runmodule")

        self.assertIn("Kullanım: runmodule <modül_adı> [fonksiyon]", result)
        self.assertIn("runmodule example_post run", result)

    def test_runmodule_function_not_found_lists_available(self):
        """Olmayan fonksiyon çağrısında mevcut fonksiyonlar listelenir."""
        self.agent.execute_command(
            "loadmodule testmod " + _b64("def foo():\n    return 'bar'\n")
        )

        result = self.agent.execute_command("runmodule testmod nonexistent")

        self.assertIn("fonksiyonu bulunamadı", result)
        self.assertIn("Mevcut fonksiyonlar: foo", result)
        self.assertIn("Örnek   : runmodule testmod foo", result)

    def test_runmodule_argument_mismatch_shows_signature(self):
        """Eksik argümanda traceback yerine imzaya dayalı örnek verilir."""
        self.agent.execute_command(
            "loadmodule greeter " + _b64("def greet(name):\n    return name\n")
        )

        result = self.agent.execute_command("runmodule greeter greet")

        self.assertIn("argümanları uyuşmuyor", result)
        self.assertIn("Doğru kullanım: runmodule greeter greet <name>", result)

    def test_listmodules_empty(self):
        """Hiç modül yüklenmemişken yol gösterilir."""
        result = self.agent.execute_command("listmodules")

        self.assertIn("Yüklü modül yok", result)
        self.assertIn("loadmodule", result)

    def test_listmodules_with_modules(self):
        """Yüklü modüller fonksiyonlarıyla birlikte listelenir."""
        self.agent.execute_command(
            "loadmodule mod1 " + _b64("def func1():\n    pass\ndef func2():\n    pass\n")
        )
        self.agent.execute_command(
            "loadmodule mod2 " + _b64("def helper():\n    pass\n")
        )

        result = self.agent.execute_command("listmodules")

        self.assertIn("Yüklü Modüller:", result)
        self.assertIn("mod1: func1, func2", result)
        self.assertIn("mod2: helper", result)
        self.assertIn("runmodule", result)

    def test_module_isolation(self):
        """Modüller birbirinden izole olmalı"""
        self.agent.execute_command(
            "loadmodule mod1 " + _b64("x = 10\ndef get_x():\n    return x\n")
        )
        self.agent.execute_command(
            "loadmodule mod2 " + _b64("x = 20\ndef get_x():\n    return x\n")
        )

        result1 = self.agent.execute_command("runmodule mod1 get_x")
        result2 = self.agent.execute_command("runmodule mod2 get_x")

        self.assertIn("10", result1)
        self.assertIn("20", result2)

    def test_module_can_import_stdlib(self):
        """Modül içinden stdlib import edilebilmeli"""
        self.agent.execute_command(
            "loadmodule sysinfo "
            + _b64(
                "import os\n"
                "import platform\n"
                "def get_info():\n"
                "    return f'{platform.system()} - PID: {os.getpid()}'\n"
            )
        )

        result = self.agent.execute_command("runmodule sysinfo get_info")

        self.assertIn("PID:", result)


if __name__ == "__main__":
    unittest.main()
