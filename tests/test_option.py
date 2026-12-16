import unittest

from core.option import Option


class TestOptionChoicesValidation(unittest.TestCase):
    """§8.8 regresyonu: choices tanımlıysa set_value() üyelik kontrolü yapmalı."""

    def _make(self):
        return Option(
            name="ACTION",
            value="list",
            required=False,
            description="Test seçeneği",
            choices=["list", "run", "stop"],
        )

    def test_valid_choice_accepted(self):
        opt = self._make()
        self.assertTrue(opt.set_value("run"))
        self.assertEqual(opt.value, "run")

    def test_invalid_choice_rejected(self):
        opt = self._make()
        self.assertFalse(opt.set_value("saçmaşey"))
        # Reddedildiğinde mevcut değer korunmalı
        self.assertEqual(opt.value, "list")

    def test_none_bypasses_choices(self):
        # 'unset' akışı: None, choices kontrolünden muaf olmalı
        opt = self._make()
        self.assertTrue(opt.set_value(None))
        self.assertIsNone(opt.value)

    def test_no_choices_allows_any_value(self):
        # choices boşsa eski davranış: her değer kabul
        opt = Option(
            name="RHOST",
            value="",
            required=False,
            description="Serbest değer",
        )
        self.assertTrue(opt.set_value("herhangi-bir-sey"))
        self.assertEqual(opt.value, "herhangi-bir-sey")

    def test_bool_choices_accept_string_values(self):
        opt = Option(
            name="OBFUSCATE",
            value=False,
            required=False,
            description="Obfuscation seçeneği",
            choices=[True, False],
        )
        for raw, expected in [
            ("True", True),
            ("true", True),
            ("False", False),
            ("false", False),
            (True, True),
            (False, False),
        ]:
            self.assertTrue(opt.set_value(raw))
            self.assertIs(opt.value, expected)

        self.assertFalse(opt.set_value("gecersiz"))
        self.assertIs(opt.value, False)

    def test_string_choices_case_insensitive_normalized(self):
        opt = Option(
            name="FLAG",
            value="false",
            required=False,
            description="String bool seçeneği",
            choices=["true", "false"],
        )
        self.assertTrue(opt.set_value("True"))
        self.assertEqual(opt.value, "true")
        self.assertTrue(opt.set_value(False))
        self.assertEqual(opt.value, "false")


if __name__ == "__main__":
    unittest.main()
