#!/usr/bin/env python3
import queue
import re
import threading
import tkinter as tk
from tkinter import messagebox, ttk

MIN_INTERVAL_MS = 50
MAX_INTERVAL_MS = 600_000
MODIFIERS = {
    "ctrl": "ctrl",
    "control": "ctrl",
    "alt": "alt",
    "shift": "shift",
    "cmd": "cmd",
    "super": "cmd",
    "meta": "cmd",
}
SPECIAL_KEYS = {
    "esc": "esc",
    "escape": "esc",
    "space": "space",
    "enter": "enter",
    "return": "enter",
    "tab": "tab",
    "backspace": "backspace",
    "delete": "delete",
    "up": "up",
    "down": "down",
    "left": "left",
    "right": "right",
}


def normalize_hotkey(value: str) -> str:
    parts = [part.strip().lower() for part in value.split("+")]
    if not parts or any(not part for part in parts):
        raise ValueError("Use a key such as F6 or a combination such as ctrl+alt+c.")

    normalized = []
    for part in parts:
        token = MODIFIERS.get(part, part)
        if token in MODIFIERS.values():
            token = f"<{token}>"
        elif token in SPECIAL_KEYS:
            token = f"<{SPECIAL_KEYS[token]}>"
        elif re.fullmatch(r"f(?:[1-9]|1[0-2])", token):
            token = f"<{token}>"
        elif len(token) != 1 or not token.isprintable():
            raise ValueError(f"Unsupported key: {part}")
        if token in normalized:
            raise ValueError(f"Duplicate key: {part}")
        normalized.append(token)

    if all(token.startswith("<") and token[1:-1] in MODIFIERS.values()
           for token in normalized):
        raise ValueError("A shortcut must include a non-modifier key.")
    return "+".join(normalized)


def validate_hotkeys(toggle: str, stop: str) -> tuple[str, str]:
    toggle_key = normalize_hotkey(toggle)
    stop_key = normalize_hotkey(stop)
    if toggle_key == stop_key:
        raise ValueError("Toggle and stop shortcuts must be different.")
    return toggle_key, stop_key


class AutoClickerApp:
    def __init__(self, root: tk.Tk, keyboard, mouse):
        self.root = root
        self.keyboard = keyboard
        self.mouse = mouse
        self.commands = queue.Queue()
        self.click_stop = None
        self.click_thread = None
        self.clicking = False
        self.pending_start = False
        self.click_run_id = 0
        self.hotkey_listener = None
        self.hotkey_objects = []

        root.title("AutoClicker for Linux (legacy Tk)")
        root.resizable(False, False)
        frame = ttk.Frame(root, padding=16)
        frame.grid()

        ttk.Label(frame, text="Click interval (ms)").grid(
            row=0, column=0, sticky="w", pady=4
        )
        self.interval = tk.StringVar(value="1000")
        ttk.Entry(frame, textvariable=self.interval, width=12).grid(
            row=0, column=1, sticky="ew", pady=4
        )

        ttk.Label(frame, text="Mouse button").grid(
            row=1, column=0, sticky="w", pady=4
        )
        self.button_name = tk.StringVar(value="left")
        ttk.Combobox(
            frame,
            textvariable=self.button_name,
            values=("left", "right", "middle"),
            state="readonly",
            width=10,
        ).grid(row=1, column=1, sticky="ew", pady=4)

        ttk.Label(frame, text="Toggle shortcut").grid(
            row=2, column=0, sticky="w", pady=4
        )
        self.toggle_shortcut = tk.StringVar(value="F6")
        ttk.Entry(frame, textvariable=self.toggle_shortcut, width=18).grid(
            row=2, column=1, sticky="ew", pady=4
        )

        ttk.Label(frame, text="Stop shortcut").grid(
            row=3, column=0, sticky="w", pady=4
        )
        self.stop_shortcut = tk.StringVar(value="ctrl+F6")
        ttk.Entry(frame, textvariable=self.stop_shortcut, width=18).grid(
            row=3, column=1, sticky="ew", pady=4
        )

        self.status = tk.StringVar(value="Stopped")
        ttk.Label(frame, textvariable=self.status).grid(
            row=4, column=0, columnspan=2, sticky="w", pady=(8, 4)
        )
        ttk.Label(
            frame,
            text=f"Toggle: {self.toggle_shortcut.get()}  |  Esc always stops",
        ).grid(row=5, column=0, columnspan=2, sticky="w", pady=(0, 8))

        ttk.Button(frame, text="Apply shortcuts", command=self.apply_hotkeys).grid(
            row=6, column=0, sticky="ew", padx=(0, 4)
        )
        self.start_button = ttk.Button(
            frame, text="Start clicking", command=self.start_clicking
        )
        self.start_button.grid(row=6, column=1, sticky="ew", padx=(4, 0))
        ttk.Button(frame, text="Stop", command=self.stop_clicking).grid(
            row=7, column=0, columnspan=2, sticky="ew", pady=(6, 0)
        )

        root.protocol("WM_DELETE_WINDOW", self.close)
        self.apply_hotkeys(show_errors=False)
        root.after(50, self.process_commands)

    def apply_hotkeys(self, show_errors=True):
        try:
            toggle, stop = validate_hotkeys(
                self.toggle_shortcut.get(), self.stop_shortcut.get()
            )
            toggle_keys = self.keyboard.HotKey.parse(toggle)
            stop_keys = self.keyboard.HotKey.parse(stop)
            escape_keys = self.keyboard.HotKey.parse("<esc>")
            if toggle_keys == escape_keys or stop_keys == escape_keys:
                raise ValueError("Esc is reserved as an emergency stop key.")
            if toggle_keys == stop_keys:
                raise ValueError("Toggle and stop shortcuts must be different.")
        except ValueError as error:
            if show_errors:
                messagebox.showerror("Invalid shortcut", str(error), parent=self.root)
            return

        self.stop_hotkey_listener()

        toggle_hotkey = self.keyboard.HotKey.parse(toggle)
        stop_hotkey = self.keyboard.HotKey.parse(stop)
        escape_hotkey = self.keyboard.HotKey.parse("<esc>")
        self.hotkey_objects = [
            self.keyboard.HotKey(toggle_hotkey, lambda: self.commands.put("toggle")),
            self.keyboard.HotKey(stop_hotkey, lambda: self.commands.put("stop")),
            self.keyboard.HotKey(escape_hotkey, lambda: self.commands.put("stop")),
        ]
        listener = None

        def on_press(key):
            canonical_key = listener.canonical(key)
            for hotkey in self.hotkey_objects:
                hotkey.press(canonical_key)

        def on_release(key):
            canonical_key = listener.canonical(key)
            for hotkey in self.hotkey_objects:
                hotkey.release(canonical_key)

        listener = self.keyboard.Listener(on_press=on_press, on_release=on_release)
        try:
            listener.start()
        except Exception as error:
            self.status.set(f"Global keyboard shortcuts unavailable: {error}")
            if show_errors:
                messagebox.showerror(
                    "Keyboard shortcuts unavailable",
                    f"Could not start the global keyboard listener: {error}",
                    parent=self.root,
                )
            return

        self.hotkey_listener = listener
        self.status.set(f"Ready — toggle {self.toggle_shortcut.get()}, Esc stops")

    def start_clicking(self):
        if self.clicking:
            return

        try:
            interval_ms = int(self.interval.get())
            if not MIN_INTERVAL_MS <= interval_ms <= MAX_INTERVAL_MS:
                raise ValueError
        except ValueError:
            messagebox.showerror(
                "Invalid interval",
                f"Enter a whole number from {MIN_INTERVAL_MS} to "
                f"{MAX_INTERVAL_MS} milliseconds.",
                parent=self.root,
            )
            return

        button = getattr(self.mouse.Button, self.button_name.get(), None)
        if button is None:
            messagebox.showerror("Invalid mouse button", "Choose a mouse button.")
            return

        if self.click_thread is not None and self.click_thread.is_alive():
            self.pending_start = True
            self.status.set("Waiting for the previous click loop to stop")
            return

        self.pending_start = False
        click_stop = threading.Event()
        self.click_stop = click_stop
        self.clicking = True
        self.click_run_id += 1
        run_id = self.click_run_id
        self.status.set("Clicking — move the pointer to choose the target")
        self.start_button.configure(text="Clicking")
        self.click_thread = threading.Thread(
            target=self.click_loop,
            args=(run_id, interval_ms / 1000, button, click_stop),
            daemon=True,
        )
        self.click_thread.start()

    def click_loop(self, run_id, interval_seconds, button, click_stop):
        try:
            controller = self.mouse.Controller()
            while not click_stop.is_set():
                controller.click(button, 1)
                if click_stop.wait(interval_seconds):
                    break
        except (OSError, RuntimeError) as error:
            self.commands.put(("error", run_id, str(error)))
        finally:
            self.commands.put(("stopped", run_id))

    def stop_clicking(self):
        self.pending_start = False
        if self.click_stop is not None:
            self.click_stop.set()
        self.clicking = False
        self.start_button.configure(text="Start clicking")
        self.status.set("Stopped")

    def process_commands(self):
        while True:
            try:
                command = self.commands.get_nowait()
            except queue.Empty:
                break

            if command == "toggle":
                if self.clicking:
                    self.stop_clicking()
                else:
                    self.start_clicking()
            elif command == "stop":
                self.stop_clicking()
            elif isinstance(command, tuple) and command[0] == "stopped":
                if command[1] == self.click_run_id:
                    self.click_thread = None
                    if self.clicking:
                        self.stop_clicking()
                    if self.pending_start:
                        self.pending_start = False
                        self.start_clicking()
            elif isinstance(command, tuple) and command[0] == "error":
                if command[1] == self.click_run_id and self.clicking:
                    self.stop_clicking()
                    messagebox.showerror(
                        "Clicking failed", command[2], parent=self.root
                    )

        self.root.after(50, self.process_commands)

    def stop_hotkey_listener(self):
        if self.hotkey_listener is not None:
            self.hotkey_listener.stop()
            self.hotkey_listener.join(timeout=1)
            self.hotkey_listener = None

    def close(self):
        self.stop_clicking()
        self.stop_hotkey_listener()
        if self.click_thread is not None:
            self.click_thread.join(timeout=1)
        self.root.destroy()


def main():
    try:
        from pynput import keyboard, mouse
    except (ImportError, OSError) as error:
        raise SystemExit(
            "Could not load pynput. Install linux/requirements.txt and run "
            "this app in an X11 session."
        ) from error

    root = tk.Tk()
    AutoClickerApp(root, keyboard, mouse)
    root.mainloop()


if __name__ == "__main__":
    main()
