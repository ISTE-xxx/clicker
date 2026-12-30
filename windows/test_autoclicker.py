import unittest

from autoclicker import create_profile, key_token, normalize_binding


class ProfileTests(unittest.TestCase):
    def test_normalizes_bindings(self):
        self.assertEqual(normalize_binding("R"), "r")
        self.assertEqual(normalize_binding("F12"), "f12")

    def test_rejects_reserved_or_multi_key_bindings(self):
        for value in ("", "ctrl+r", "F13"):
            with self.subTest(value=value), self.assertRaises(ValueError):
                normalize_binding(value)

    def test_creates_keyboard_spam_profile(self):
        profile = create_profile("T", "keyboard", "100", "hold", "E")
        self.assertEqual(profile.binding, "t")
        self.assertEqual(profile.key, "e")
        self.assertEqual(profile.interval_ms, 100)

    def test_enforces_interval_and_key_constraints(self):
        with self.assertRaises(ValueError):
            create_profile("R", "mouse_left", "10", "hold")
        with self.assertRaises(ValueError):
            create_profile("T", "keyboard", "100", "hold", "Enter")

    def test_key_token_supports_characters_and_function_keys(self):
        self.assertEqual(key_token(type("Key", (), {"char": "R"})()), "r")
        self.assertEqual(key_token(type("Key", (), {"name": "f12"})()), "f12")


if __name__ == "__main__":
    unittest.main()
