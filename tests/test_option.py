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


if __name__ == "__main__":
    unittest.main()
