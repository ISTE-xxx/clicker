#!/usr/bin/env python3
import ctypes
import queue
import re
import threading
import time
import tkinter as tk
from ctypes import wintypes
from dataclasses import dataclass
from tkinter import messagebox, ttk

MIN_INTERVAL_MS = 50
MAX_INTERVAL_MS = 600_000
EMERGENCY_STOP_KEY = "f12"

ACTION_LABELS = {
    "mouse_left": "Left mouse click",
    "mouse_right": "Right mouse click",
    "mouse_middle": "Middle mouse click",
    "keyboard": "Press keyboard key",
}
LABEL_ACTIONS = {label: action for action, label in ACTION_LABELS.items()}


@dataclass
class Profile:
    binding: str
    action: str
    interval_ms: int
    mode: str
    key: str = ""
    active: bool = False
    next_action_at: float = 0.0


def normalize_binding(value: str) -> str:
    token = value.strip().lower()
    if re.fullmatch(r"[a-z0-9]", token) or re.fullmatch(r"f(?:[1-9]|1[0-2])", token):
        return token
    raise ValueError("Use one letter, one digit, or a function key from F1 to F12.")


def create_profile(binding, action, interval, mode, key="") -> Profile:
    binding = normalize_binding(binding)
    if action not in ACTION_LABELS:
        raise ValueError("Choose a supported mouse or keyboard action.")
    try:
        interval_ms = int(interval)
    except (TypeError, ValueError) as error:
        raise ValueError(
            f"Interval must be a whole number from {MIN_INTERVAL_MS} "
            f"to {MAX_INTERVAL_MS} ms."
        ) from error
    if not MIN_INTERVAL_MS <= interval_ms <= MAX_INTERVAL_MS:
        raise ValueError(
            f"Interval must be a whole number from {MIN_INTERVAL_MS} "
            f"to {MAX_INTERVAL_MS} ms."
        )
    if mode not in ("hold", "toggle"):
        raise ValueError("Choose hold or toggle mode.")

    key = key.strip().lower()
    if action == "keyboard" and not re.fullmatch(r"[a-z0-9]", key):
        raise ValueError("The repeated keyboard key must be one letter or digit.")
    return Profile(binding, action, interval_ms, mode, key)


def key_token(key):
    char = getattr(key, "char", None)
    if char and len(char) == 1 and char.isascii() and char.isalnum():
        return char.lower()
    name = getattr(key, "name", None)
    if name and re.fullmatch(r"f(?:[1-9]|1[0-2])", name.lower()):
        return name.lower()
    return None


def load_user32():
    user32 = ctypes.WinDLL("user32", use_last_error=True)
    user32.GetForegroundWindow.restype = wintypes.HWND
    user32.GetWindowTextLengthW.argtypes = [wintypes.HWND]
    user32.GetWindowTextLengthW.restype = ctypes.c_int
    user32.GetWindowTextW.argtypes = [
        wintypes.HWND,
        wintypes.LPWSTR,
        ctypes.c_int,
    ]
    user32.GetWindowTextW.restype = ctypes.c_int
    return user32


def minecraft_is_foreground(user32) -> bool:
    window = user32.GetForegroundWindow()
    if not window:
        return False
    length = user32.GetWindowTextLengthW(window)
    title = ctypes.create_unicode_buffer(length + 1)
    user32.GetWindowTextW(window, title, len(title))
    return "minecraft" in title.value.casefold()


class ProfileDialog:
    def __init__(self, parent, profile=None):
        self.result = None
        self.window = tk.Toplevel(parent)
        self.window.title("Clicker profile")
        self.window.resizable(False, False)
        self.window.transient(parent)
        self.window.grab_set()

        binding = profile.binding.upper() if profile else ""
        action = ACTION_LABELS[profile.action] if profile else ACTION_LABELS["mouse_left"]
        interval = str(profile.interval_ms) if profile else "100"
        mode = profile.mode if profile else "hold"
        key = profile.key.upper() if profile else "E"

        self.binding = tk.StringVar(value=binding)
        self.action = tk.StringVar(value=action)
        self.interval = tk.StringVar(value=interval)
        self.mode = tk.StringVar(value=mode)
        self.key = tk.StringVar(value=key)

        frame = ttk.Frame(self.window, padding=14)
        frame.grid(sticky="nsew")
        ttk.Label(frame, text="Binding").grid(row=0, column=0, sticky="w", pady=4)
        ttk.Entry(frame, textvariable=self.binding, width=18).grid(
            row=0, column=1, sticky="ew", pady=4
        )
        ttk.Label(frame, text="Action").grid(row=1, column=0, sticky="w", pady=4)
        action_box = ttk.Combobox(
            frame,
            textvariable=self.action,
            values=tuple(ACTION_LABELS.values()),
            state="readonly",
            width=22,
        )
        action_box.grid(row=1, column=1, sticky="ew", pady=4)
        ttk.Label(frame, text="Key to press").grid(
            row=2, column=0, sticky="w", pady=4
        )
        self.key_entry = ttk.Entry(frame, textvariable=self.key, width=18)
        self.key_entry.grid(row=2, column=1, sticky="ew", pady=4)
        ttk.Label(frame, text="Interval (ms)").grid(
            row=3, column=0, sticky="w", pady=4
        )
        ttk.Entry(frame, textvariable=self.interval, width=18).grid(
            row=3, column=1, sticky="ew", pady=4
        )
        ttk.Label(frame, text="Activation").grid(
            row=4, column=0, sticky="w", pady=4
        )
        ttk.Combobox(
            frame,
            textvariable=self.mode,
            values=("hold", "toggle"),
            state="readonly",
            width=18,
        ).grid(row=4, column=1, sticky="ew", pady=4)

        buttons = ttk.Frame(frame)
        buttons.grid(row=5, column=0, columnspan=2, sticky="e", pady=(10, 0))
        ttk.Button(buttons, text="Cancel", command=self.window.destroy).grid(
            row=0, column=0, padx=(0, 6)
        )
        ttk.Button(buttons, text="Save", command=self.save).grid(row=0, column=1)

        def update_key_state(*_):
            state = "normal" if self.action.get() == ACTION_LABELS["keyboard"] else "disabled"
            self.key_entry.configure(state=state)

        self.action.trace_add("write", update_key_state)
        update_key_state()
        self.window.bind("<Return>", lambda _: self.save())
        self.window.bind("<Escape>", lambda _: self.window.destroy())

    def save(self):
        try:
            self.result = create_profile(
                self.binding.get(),
                LABEL_ACTIONS.get(self.action.get()),
                self.interval.get(),
                self.mode.get(),
                self.key.get(),
            )
        except ValueError as error:
            messagebox.showerror("Invalid profile", str(error), parent=self.window)
            return
        self.window.destroy()


class WindowsAutoClicker:
    def __init__(self, root, keyboard, mouse):
        self.root = root
        self.keyboard = keyboard
        self.mouse = mouse
        self.user32 = load_user32()
        self.events = queue.Queue()
        self.pressed_keys = set()
        self.pressed_keys_lock = threading.Lock()
        self.listener = None
        self.running = False
        self.last_focus_state = None
        self.profiles = [
            create_profile("R", "mouse_left", 100, "hold"),
            create_profile("T", "keyboard", 100, "hold", "E"),
        ]
        self.mouse_controller = mouse.Controller()
        self.keyboard_controller = keyboard.Controller()

        root.title("AutoClicker for Minecraft")
        root.resizable(False, False)
        frame = ttk.Frame(root, padding=14)
        frame.grid(sticky="nsew")
        frame.columnconfigure(0, weight=1)

        self.table = ttk.Treeview(
            frame,
            columns=("binding", "action", "interval", "mode"),
            show="headings",
            height=6,
        )
        for column, title, width in (
            ("binding", "Key", 65),
            ("action", "Action", 190),
            ("interval", "Interval (ms)", 100),
            ("mode", "Mode", 75),
        ):
            self.table.heading(column, text=title)
            self.table.column(column, width=width, anchor="center")
        self.table.grid(row=0, column=0, columnspan=4, sticky="ew")

        self.add_button = ttk.Button(frame, text="Add", command=self.add_profile)
        self.add_button.grid(row=1, column=0, sticky="ew", pady=(8, 0), padx=(0, 3))
        self.edit_button = ttk.Button(frame, text="Edit", command=self.edit_profile)
        self.edit_button.grid(row=1, column=1, sticky="ew", pady=(8, 0), padx=3)
        self.remove_button = ttk.Button(
            frame, text="Remove", command=self.remove_profile
        )
        self.remove_button.grid(row=1, column=2, sticky="ew", pady=(8, 0), padx=3)
        self.toggle_button = ttk.Button(
            frame, text="Start", command=self.toggle_running
        )
        self.toggle_button.grid(row=1, column=3, sticky="ew", pady=(8, 0), padx=(3, 0))

        self.status = tk.StringVar(value="Stopped")
        ttk.Label(frame, textvariable=self.status).grid(
            row=2, column=0, columnspan=4, sticky="w", pady=(10, 4)
        )
        ttk.Label(
            frame,
            text="Input is sent only to a foreground window with Minecraft in its title. F12 stops all.",
            wraplength=430,
        ).grid(row=3, column=0, columnspan=4, sticky="w")

        root.protocol("WM_DELETE_WINDOW", self.close)
        self.refresh_profiles()
        root.after(10, self.process_events)

    def refresh_profiles(self):
        self.table.delete(*self.table.get_children())
        for index, profile in enumerate(self.profiles):
            action = ACTION_LABELS[profile.action]
            if profile.action == "keyboard":
                action = f"Press {profile.key.upper()}"
            self.table.insert(
                "",
                "end",
                iid=str(index),
                values=(
                    profile.binding.upper(),
                    action,
                    profile.interval_ms,
                    profile.mode,
                ),
            )

    def add_profile(self):
        dialog = ProfileDialog(self.root)
        self.root.wait_window(dialog.window)
        if dialog.result is None:
            return
        if not self.check_binding_available(dialog.result.binding):
            return
        self.profiles.append(dialog.result)
        self.refresh_profiles()

    def edit_profile(self):
        selected = self.table.selection()
        if not selected:
            return
        index = int(selected[0])
        dialog = ProfileDialog(self.root, self.profiles[index])
        self.root.wait_window(dialog.window)
        if dialog.result is None:
            return
        if not self.check_binding_available(dialog.result.binding, index):
            return
        self.profiles[index] = dialog.result
        self.refresh_profiles()

    def check_binding_available(self, binding, editing_index=None):
        if binding == EMERGENCY_STOP_KEY:
            messagebox.showerror(
                "Reserved key", "F12 is reserved for the emergency stop.", parent=self.root
            )
            return False
        if any(
            index != editing_index and profile.binding == binding
            for index, profile in enumerate(self.profiles)
        ):
            messagebox.showerror(
                "Duplicate binding",
                "Each profile must have its own binding key.",
                parent=self.root,
            )
            return False
        return True

    def remove_profile(self):
        selected = self.table.selection()
        if not selected:
            return
        del self.profiles[int(selected[0])]
        self.refresh_profiles()

    def set_configuration_enabled(self, enabled):
        state = "normal" if enabled else "disabled"
        for button in (self.add_button, self.edit_button, self.remove_button):
            button.configure(state=state)
        self.table.configure(selectmode="browse" if enabled else "none")

    def toggle_running(self):
        if self.running:
            self.stop_all()
        else:
            self.start()

    def start(self):
        if not self.profiles:
            messagebox.showerror(
                "No profiles", "Add at least one profile before starting.", parent=self.root
            )
            return

        with self.pressed_keys_lock:
            self.pressed_keys.clear()
        listener = self.keyboard.Listener(
            on_press=self.on_key_press,
            on_release=self.on_key_release,
        )
        try:
            listener.start()
        except Exception as error:
            self.status.set(f"Keyboard listener unavailable: {error}")
            messagebox.showerror(
                "Could not start",
                f"Could not start the global keyboard listener: {error}",
                parent=self.root,
            )
            return

        self.listener = listener
        self.running = True
        self.last_focus_state = None
        self.toggle_button.configure(text="Stop")
        self.set_configuration_enabled(False)
        self.status.set("Running — switch to Minecraft; F12 stops all")

    def stop_all(self):
        self.running = False
        listener = self.listener
        self.listener = None
        if listener is not None:
            listener.stop()
            listener.join(timeout=1)
        with self.pressed_keys_lock:
            self.pressed_keys.clear()
        while True:
            try:
                self.events.get_nowait()
            except queue.Empty:
                break
        for profile in self.profiles:
            profile.active = False
            profile.next_action_at = 0.0
        self.toggle_button.configure(text="Start")
        self.set_configuration_enabled(True)
        self.last_focus_state = None
        self.status.set("Stopped")

    def on_key_press(self, key):
        token = key_token(key)
        if token is None:
            return
        with self.pressed_keys_lock:
            if token in self.pressed_keys:
                return
            self.pressed_keys.add(token)
        if token == EMERGENCY_STOP_KEY:
            self.events.put(("stop", None))
        else:
            self.events.put(("press", token))

    def on_key_release(self, key):
        token = key_token(key)
        if token is None:
            return
        with self.pressed_keys_lock:
            self.pressed_keys.discard(token)
        self.events.put(("release", token))

    def process_events(self):
        while True:
            try:
                event, token = self.events.get_nowait()
            except queue.Empty:
                break

            if event == "stop":
                self.stop_all()
                break
            if not self.running:
                continue
            for profile in self.profiles:
                if profile.binding != token:
                    continue
                if event == "press":
                    if profile.mode == "hold":
                        profile.active = True
                    else:
                        profile.active = not profile.active
                elif event == "release" and profile.mode == "hold":
                    profile.active = False

        if self.running:
            now = time.monotonic()
            focused = minecraft_is_foreground(self.user32)
            if focused != self.last_focus_state:
                self.last_focus_state = focused
                self.status.set(
                    "Running — Minecraft focused; F12 stops all"
                    if focused
                    else "Paused — focus the Minecraft window; F12 stops all"
                )
            for profile in self.profiles:
                if not profile.active or now < profile.next_action_at:
                    continue
                profile.next_action_at = now + profile.interval_ms / 1000
                if focused:
                    try:
                        self.perform_action(profile)
                    except Exception as error:
                        self.stop_all()
                        messagebox.showerror(
                            "Input failed", str(error), parent=self.root
                        )
                        break

        self.root.after(10, self.process_events)

    def perform_action(self, profile):
        if profile.action.startswith("mouse_"):
            button_name = profile.action.removeprefix("mouse_")
            self.mouse_controller.click(getattr(self.mouse.Button, button_name), 1)
        else:
            key = self.keyboard.KeyCode.from_char(profile.key)
            self.keyboard_controller.press(key)
            self.keyboard_controller.release(key)

    def close(self):
        self.stop_all()
        self.root.destroy()


def main():
    if not hasattr(ctypes, "WinDLL"):
        raise SystemExit("This app runs on Windows only.")
    try:
        from pynput import keyboard, mouse
    except (ImportError, OSError) as error:
        raise SystemExit(
            "Could not load pynput. Install windows/requirements.txt and retry."
        ) from error

    root = tk.Tk()
    WindowsAutoClicker(root, keyboard, mouse)
    root.mainloop()


if __name__ == "__main__":
    main()
