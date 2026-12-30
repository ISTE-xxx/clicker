import unittest
from types import SimpleNamespace

from multiclicker import (
    binding_is_unique,
    create_profile,
    key_token,
    minecraft_is_foreground,
    normalize_binding,
)


class MultiProfileTests(unittest.TestCase):
    def test_default_style_profiles_are_supported(self):
        click_profile = create_profile("R", "mouse_left", 100, "hold")
        key_profile = create_profile("T", "keyboard", 100, "hold", "E")
        self.assertEqual((click_profile.binding, click_profile.action), ("r", "mouse_left"))
        self.assertEqual((key_profile.binding, key_profile.key), ("t", "e"))

    def test_binding_validation_and_uniqueness(self):
        self.assertEqual(normalize_binding("F11"), "f11")
        for value in ("", "ctrl+r", "F12", "Esc", "F13"):
            with self.subTest(value=value), self.assertRaises(ValueError):
                normalize_binding(value)

        profiles = [create_profile("R", "mouse_left", 100, "hold")]
        self.assertFalse(binding_is_unique(profiles, "r"))
        self.assertTrue(binding_is_unique(profiles, "r", editing_index=0))
        self.assertTrue(binding_is_unique(profiles, "t"))

    def test_profile_rejects_bad_interval_or_keyboard_action(self):
        with self.assertRaises(ValueError):
            create_profile("R", "mouse_left", 10, "hold")
        with self.assertRaises(ValueError):
            create_profile("T", "keyboard", 100, "hold", "Enter")

    def test_keyboard_token_normalizes_character_and_escape(self):
        self.assertEqual(key_token(SimpleNamespace(char="R")), "r")
        self.assertEqual(key_token(SimpleNamespace(name="esc")), "esc")
        self.assertEqual(key_token(SimpleNamespace(name="f12")), "f12")
        self.assertIsNone(key_token(SimpleNamespace(char=" ")))

    def test_active_window_guard_matches_only_minecraft_title(self):
        class FakeWindow:
            def __init__(self, title):
                self.title = title

            def get_full_property(self, *_):
                return SimpleNamespace(value=self.title.encode("utf-8"))

        class FakeRoot:
            def get_full_property(self, *_):
                return SimpleNamespace(value=[7])

        class FakeDisplay:
            def __init__(self, title):
                self.window = FakeWindow(title)

            def screen(self):
                return SimpleNamespace(root=FakeRoot())

            def intern_atom(self, name):
                return name

            def create_resource_object(self, *_):
                return self.window

        self.assertTrue(minecraft_is_foreground(FakeDisplay("Minecraft 1.21")))
        self.assertFalse(minecraft_is_foreground(FakeDisplay("Terminal")))
