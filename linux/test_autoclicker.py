import unittest
from types import SimpleNamespace

from autoclicker import AutoClickerApp, normalize_hotkey, validate_hotkeys


class Value:
    def __init__(self, value):
        self.value = value

    def get(self):
        return self.value


class ClickLifecycleTests(unittest.TestCase):
    def test_start_is_idempotent_while_clicking(self):
        app = AutoClickerApp.__new__(AutoClickerApp)
        app.clicking = True
        app.click_run_id = 4
        app.start_clicking()
        self.assertEqual(app.click_run_id, 4)

    def test_start_waits_for_previous_worker_to_exit(self):
        app = AutoClickerApp.__new__(AutoClickerApp)
        app.clicking = False
        app.interval = Value("1000")
        app.button_name = Value("left")
        app.mouse = SimpleNamespace(Button=SimpleNamespace(left=object()))
        app.click_thread = SimpleNamespace(is_alive=lambda: True)
        app.pending_start = False
        app.status = SimpleNamespace(set=lambda _: None)
        app.start_clicking()
        self.assertTrue(app.pending_start)
        self.assertEqual(app.click_run_id, 0)


class HotkeyTests(unittest.TestCase):
    def test_normalizes_modifiers_and_function_keys(self):
        self.assertEqual(normalize_hotkey("Ctrl+Alt+C"), "<ctrl>+<alt>+c")
        self.assertEqual(normalize_hotkey("F6"), "<f6>")

    def test_rejects_empty_or_modifier_only_shortcuts(self):
        for value in ("", "ctrl+", "ctrl+alt"):
            with self.subTest(value=value), self.assertRaises(ValueError):
                normalize_hotkey(value)

    def test_rejects_duplicate_or_unsupported_keys(self):
        for value in ("ctrl+ctrl+c", "ctrl+spacebar"):
            with self.subTest(value=value), self.assertRaises(ValueError):
                normalize_hotkey(value)

    def test_toggle_and_stop_must_differ(self):
        with self.assertRaises(ValueError):
            validate_hotkeys("F6", "f6")


if __name__ == "__main__":
    unittest.main()
