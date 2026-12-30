import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace

from PyQt6.QtCore import QKeyCombination, Qt
from PyQt6.QtGui import QKeySequence
from PyQt6.QtWidgets import QApplication, QKeySequenceEdit

from qt_multiclicker import (
    MainWindow,
    binding_is_unique,
    binding_to_portable_text,
    create_profile,
    default_profiles,
    key_token,
    load_profiles,
    minecraft_is_foreground,
    normalize_binding,
    sequence_edit_binding,
    update_profile_bindings,
)


class QtProfileTests(unittest.TestCase):
    def test_defaults_match_requested_bindings(self):
        profiles = default_profiles()
        self.assertEqual(
            [(item.binding, item.action, item.key) for item in profiles],
            [("r", "mouse_left", ""), ("t", "keyboard", "e")],
        )

    def test_binding_validation_and_uniqueness(self):
        self.assertEqual(normalize_binding("F24"), "f24")
        self.assertEqual(normalize_binding("Ctrl+Shift+R"), "ctrl+shift+r")
        self.assertEqual(normalize_binding("Ctrl+Alt+Delete"), "ctrl+alt+delete")
        self.assertEqual(normalize_binding("Ctrl+Plus"), "ctrl++")
        self.assertEqual(normalize_binding("MediaNext"), "media_next")
        for value in ("", "F12", "Esc", "ctrl+shift", "r+t", "ctrl+ctrl+r"):
            with self.subTest(value=value), self.assertRaises(ValueError):
                normalize_binding(value)

        profiles = [create_profile("R", "mouse_left", 100, "hold")]
        self.assertFalse(binding_is_unique(profiles, "r"))
        self.assertTrue(binding_is_unique(profiles, "r", editing_index=0))
        self.assertTrue(binding_is_unique(profiles, "t"))

    def test_many_profiles_and_chord_activation_modes(self):
        profiles = [
            create_profile(f"F{index}", "mouse_left", 100, "hold")
            for index in range(1, 12)
        ] + [
            create_profile(chr(ord("A") + index), "mouse_left", 100, "hold")
            for index in range(9)
        ]
        self.assertEqual(len(profiles), 20)
        self.assertTrue(binding_is_unique(profiles, "f21"))

        hold = create_profile("Ctrl+Shift+R", "mouse_left", 100, "hold")
        toggle = create_profile("Alt+T", "mouse_right", 100, "toggle")
        update_profile_bindings([hold, toggle], {"ctrl", "shift"})
        self.assertFalse(hold.active)
        update_profile_bindings([hold, toggle], {"ctrl", "shift", "r"})
        self.assertTrue(hold.active)
        update_profile_bindings([hold, toggle], {"ctrl", "shift"})
        self.assertFalse(hold.active)

        update_profile_bindings([toggle], {"alt", "t"})
        self.assertTrue(toggle.active)
        update_profile_bindings([toggle], {"alt", "t"})
        self.assertTrue(toggle.active)
        update_profile_bindings([toggle], {"alt"})
        update_profile_bindings([toggle], {"alt", "t"})
        self.assertFalse(toggle.active)

    def test_rejects_bad_interval_and_key_action(self):
        with self.assertRaises(ValueError):
            create_profile("R", "mouse_left", 0, "hold")
        with self.assertRaises(ValueError):
            create_profile("T", "keyboard", 100, "hold", "F36")

    def test_keyboard_action_accepts_special_key_combinations(self):
        profile = create_profile(
            "Ctrl+F24", "keyboard", 100, "hold", "Ctrl+Shift+Space"
        )
        self.assertEqual(profile.binding, "ctrl+f24")
        self.assertEqual(profile.key, "ctrl+shift+space")

    def test_key_capture_preserves_modifier_chords(self):
        app = QApplication.instance()
        if app is None:
            app = QApplication([])
        editor = QKeySequenceEdit()
        editor.setMaximumSequenceLength(1)
        editor.setKeySequence(
            QKeySequence(
                "Ctrl+Alt+Delete",
                QKeySequence.SequenceFormat.PortableText,
            )
        )
        self.assertEqual(sequence_edit_binding(editor), "ctrl+alt+delete")
        editor.setKeySequence(
            QKeySequence(
                QKeyCombination(
                    Qt.KeyboardModifier.ControlModifier,
                    Qt.Key.Key_Plus,
                )
            )
        )
        self.assertEqual(sequence_edit_binding(editor), "ctrl++")
        editor.setKeySequence(
            QKeySequence(
                binding_to_portable_text("ctrl++"),
                QKeySequence.SequenceFormat.PortableText,
            )
        )
        self.assertEqual(sequence_edit_binding(editor), "ctrl++")

    def test_accepts_one_millisecond_click_interval(self):
        profile = create_profile("R", "mouse_left", 1, "hold")
        self.assertEqual(profile.interval_ms, 1)

    def test_profiles_round_trip_from_config(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "profiles.json"
            path.write_text(
                '[{"binding":"r","action":"mouse_left","interval_ms":100,'
                '"mode":"hold","key":""}]',
                encoding="utf-8",
            )
            profiles = load_profiles(path)
        self.assertEqual(profiles[0].binding, "r")
        self.assertEqual(profiles[0].interval_ms, 100)

    def test_key_token_normalizes_character_and_stop_key(self):
        self.assertEqual(key_token(SimpleNamespace(char="T")), "t")
        self.assertEqual(key_token(SimpleNamespace(char=" ")), "space")
        self.assertEqual(key_token(SimpleNamespace(char="!")), "!")
        self.assertEqual(key_token(SimpleNamespace(name="ctrl_l")), "ctrl")
        self.assertEqual(key_token(SimpleNamespace(name="esc")), "esc")

    def test_active_window_guard(self):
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

    def test_wayland_menu_opens_without_global_input_backend(self):
        app = QApplication.instance() or QApplication([])
        with tempfile.TemporaryDirectory() as directory:
            window = MainWindow(None, None, None, True, Path(directory) / "profiles.json")
            self.assertTrue(window.start_button.isEnabled())
            self.assertIn("Wayland", window.start_button.toolTip())
            window.close()
        app.processEvents()


if __name__ == "__main__":
    unittest.main()
