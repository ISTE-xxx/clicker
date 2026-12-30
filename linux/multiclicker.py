#!/usr/bin/env python3
import queue
import re
import threading
import time
import tkinter as tk
from dataclasses import dataclass
from tkinter import messagebox, ttk

from Xlib import X

MIN_INTERVAL_MS = 50
MAX_INTERVAL_MS = 600_000
STOP_KEYS = {"esc", "f12"}
ACTION_LABELS = {
    "mouse_left": "Левый клик",
    "mouse_right": "Правый клик",
    "mouse_middle": "Средний клик",
    "keyboard": "Клавиша",
}
LABEL_ACTIONS = {label: action for action, label in ACTION_LABELS.items()}
MODE_LABELS = {"hold": "Удержание", "toggle": "Переключатель"}
LABEL_MODES = {label: mode for mode, label in MODE_LABELS.items()}

BACKGROUND = "#0c0d12"
PANEL = "#171922"
PANEL_HOVER = "#20222d"
ACCENT = "#dc263f"
ACCENT_HOVER = "#f03c54"
TEXT = "#f3f1f2"
MUTED = "#9c9eaa"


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
    if token in STOP_KEYS:
        raise ValueError("Esc и F12 оставлены для аварийной остановки.")
    if re.fullmatch(r"[a-z0-9]", token) or re.fullmatch(r"f(?:[1-9]|1[0-1])", token):
        return token
    raise ValueError("Назначьте одну букву, цифру или клавишу F1–F11.")


def create_profile(binding, action, interval, mode, key="") -> Profile:
    binding = normalize_binding(binding)
    if action not in ACTION_LABELS:
        raise ValueError("Выберите действие мыши или клавиатуры.")
    try:
        interval_ms = int(interval)
    except (TypeError, ValueError) as error:
        raise ValueError(
            f"Интервал должен быть целым числом от {MIN_INTERVAL_MS} "
            f"до {MAX_INTERVAL_MS} мс."
        ) from error
    if not MIN_INTERVAL_MS <= interval_ms <= MAX_INTERVAL_MS:
        raise ValueError(
            f"Интервал должен быть целым числом от {MIN_INTERVAL_MS} "
            f"до {MAX_INTERVAL_MS} мс."
        )
    if mode not in ("hold", "toggle"):
        raise ValueError("Выберите режим удержания или переключения.")

    key = key.strip().lower()
    if action == "keyboard" and not re.fullmatch(r"[a-z0-9]", key):
        raise ValueError("Клавиша для повтора — одна буква или цифра.")
    return Profile(binding, action, interval_ms, mode, key)


def binding_is_unique(profiles, binding, editing_index=None):
    return not any(
        index != editing_index and profile.binding == binding
        for index, profile in enumerate(profiles)
    )


def key_token(key):
    char = getattr(key, "char", None)
    if char and len(char) == 1 and char.isascii() and char.isalnum():
        return char.lower()
    name = getattr(key, "name", None)
    if name:
        token = name.lower()
        if token in STOP_KEYS or re.fullmatch(r"f(?:[1-9]|1[0-1])", token):
            return token
    return None


def minecraft_is_foreground(display):
    root = display.screen().root
    active_atom = display.intern_atom("_NET_ACTIVE_WINDOW")
    active = root.get_full_property(active_atom, X.AnyPropertyType)
    if active is None or not len(active.value):
        return False

    window = display.create_resource_object("window", int(active.value[0]))
    name_atom = display.intern_atom("_NET_WM_NAME")
    utf8_atom = display.intern_atom("UTF8_STRING")
    name = window.get_full_property(name_atom, utf8_atom)
    title = name.value.decode("utf-8", errors="replace") if name else window.get_wm_name()
    if isinstance(title, bytes):
        title = title.decode("utf-8", errors="replace")
    return bool(title) and "minecraft" in title.casefold()


class ProfileDialog:
    def __init__(self, parent, profile=None):
        self.result = None
        self.window = tk.Toplevel(parent)
        self.window.title("Профиль")
        self.window.resizable(False, False)
        self.window.transient(parent)
        self.window.grab_set()

        self.binding = tk.StringVar(value=profile.binding.upper() if profile else "")
        self.action = tk.StringVar(
            value=ACTION_LABELS[profile.action] if profile else ACTION_LABELS["mouse_left"]
        )
        self.interval = tk.StringVar(value=str(profile.interval_ms) if profile else "100")
        self.mode = tk.StringVar(
            value=MODE_LABELS[profile.mode] if profile else MODE_LABELS["hold"]
        )
        self.key = tk.StringVar(value=profile.key.upper() if profile else "E")

        frame = ttk.Frame(self.window, padding=14)
        frame.grid(sticky="nsew")
        fields = (
            ("Бинд", ttk.Entry(frame, textvariable=self.binding, width=20)),
            (
                "Действие",
                ttk.Combobox(
                    frame,
                    textvariable=self.action,
                    values=tuple(ACTION_LABELS.values()),
                    state="readonly",
                    width=20,
                ),
            ),
            ("Клавиша", ttk.Entry(frame, textvariable=self.key, width=20)),
            ("Интервал, мс", ttk.Entry(frame, textvariable=self.interval, width=20)),
            (
                "Режим",
                ttk.Combobox(
                    frame,
                    textvariable=self.mode,
                    values=tuple(MODE_LABELS.values()),
                    state="readonly",
                    width=20,
                ),
            ),
        )
        for row, (label, widget) in enumerate(fields):
            ttk.Label(frame, text=label).grid(row=row, column=0, sticky="w", pady=4)
            widget.grid(row=row, column=1, sticky="ew", pady=4)

        self.key_entry = fields[2][1]

        def update_key_state(*_):
            self.key_entry.configure(
                state="normal" if self.action.get() == ACTION_LABELS["keyboard"] else "disabled"
            )

        self.action.trace_add("write", update_key_state)
        update_key_state()

        buttons = ttk.Frame(frame)
        buttons.grid(row=5, column=0, columnspan=2, sticky="e", pady=(10, 0))
        ttk.Button(buttons, text="Отмена", command=self.window.destroy).grid(
            row=0, column=0, padx=(0, 6)
        )
        ttk.Button(buttons, text="Сохранить", command=self.save).grid(row=0, column=1)
        self.window.bind("<Return>", lambda _: self.save())
        self.window.bind("<Escape>", lambda _: self.window.destroy())

    def save(self):
        try:
            self.result = create_profile(
                self.binding.get(),
                LABEL_ACTIONS.get(self.action.get()),
                self.interval.get(),
                LABEL_MODES.get(self.mode.get()),
                self.key.get(),
            )
        except ValueError as error:
            messagebox.showerror("Проверьте профиль", str(error), parent=self.window)
            return
        self.window.destroy()


class MultiClicker:
    def __init__(self, root, keyboard, mouse, display):
        self.root = root
        self.keyboard = keyboard
        self.mouse = mouse
        self.display = display
        self.events = queue.Queue()
        self.pressed_keys = set()
        self.pressed_keys_lock = threading.Lock()
        self.listener = None
        self.running = False
        self.last_focus = None
        self.mouse_controller = mouse.Controller()
        self.keyboard_controller = keyboard.Controller()
        self.profiles = [
            create_profile("R", "mouse_left", 100, "hold"),
            create_profile("T", "keyboard", 100, "hold", "E"),
        ]

        root.title("CRIMSON // CLICKER")
        root.geometry("480x370")
        root.resizable(False, False)
        root.configure(background=BACKGROUND)
        self.configure_style()

        outer = ttk.Frame(root, padding=18, style="App.TFrame")
        outer.grid(sticky="nsew")
        outer.columnconfigure(0, weight=1)

        header = ttk.Frame(outer, style="App.TFrame")
        header.grid(row=0, column=0, sticky="ew", pady=(0, 15))
        self.draw_emblem(header)
        title_box = ttk.Frame(header, style="App.TFrame")
        title_box.grid(row=0, column=1, sticky="w", padx=(11, 0))
        ttk.Label(title_box, text="CRIMSON", style="Title.TLabel").grid(
            row=0, column=0, sticky="w"
        )
        ttk.Label(title_box, text="MINECRAFT • X11", style="Subtitle.TLabel").grid(
            row=1, column=0, sticky="w", pady=(2, 0)
        )

        card = ttk.Frame(outer, padding=10, style="Card.TFrame")
        card.grid(row=1, column=0, sticky="ew")
        card.columnconfigure(0, weight=1)
        self.table = ttk.Treeview(
            card,
            columns=("binding", "action", "interval", "mode"),
            show="headings",
            height=5,
            style="Dark.Treeview",
            selectmode="browse",
        )
        for column, title, width in (
            ("binding", "КЛАВИША", 78),
            ("action", "ДЕЙСТВИЕ", 162),
            ("interval", "МС", 68),
            ("mode", "РЕЖИМ", 92),
        ):
            self.table.heading(column, text=title)
            self.table.column(column, width=width, anchor="center")
        self.table.grid(row=0, column=0, columnspan=4, sticky="ew")

        self.add_button = ttk.Button(
            card, text="＋", style="Icon.TButton", command=self.add_profile
        )
        self.add_button.grid(row=1, column=0, sticky="ew", pady=(9, 0), padx=(0, 3))
        self.edit_button = ttk.Button(
            card, text="Изменить", style="Icon.TButton", command=self.edit_profile
        )
        self.edit_button.grid(row=1, column=1, sticky="ew", pady=(9, 0), padx=3)
        self.remove_button = ttk.Button(
            card, text="Удалить", style="Icon.TButton", command=self.remove_profile
        )
        self.remove_button.grid(row=1, column=2, sticky="ew", pady=(9, 0), padx=3)
        self.start_button = ttk.Button(
            card, text="СТАРТ", style="Accent.TButton", command=self.toggle_running
        )
        self.start_button.grid(row=1, column=3, sticky="ew", pady=(9, 0), padx=(3, 0))

        self.status = tk.StringVar(value="Остановлено")
        ttk.Label(outer, textvariable=self.status, style="Status.TLabel").grid(
            row=2, column=0, sticky="w", pady=(13, 3)
        )
        ttk.Label(
            outer,
            text="Работает только в окне Minecraft • Esc или F12 — стоп",
            style="Subtitle.TLabel",
        ).grid(row=3, column=0, sticky="w")

        root.protocol("WM_DELETE_WINDOW", self.close)
        self.refresh_profiles()
        root.after(10, self.process_events)

    def configure_style(self):
        style = ttk.Style(self.root)
        style.theme_use("clam")
        style.configure("App.TFrame", background=BACKGROUND)
        style.configure("Card.TFrame", background=PANEL)
        style.configure("TLabel", background=BACKGROUND, foreground=TEXT)
        style.configure(
            "Title.TLabel",
            background=BACKGROUND,
            foreground=TEXT,
            font=("TkDefaultFont", 17, "bold"),
        )
        style.configure(
            "Subtitle.TLabel",
            background=BACKGROUND,
            foreground=MUTED,
            font=("TkDefaultFont", 9),
        )
        style.configure(
            "TEntry",
            fieldbackground=PANEL_HOVER,
            background=PANEL_HOVER,
            foreground=TEXT,
            padding=6,
        )
        style.configure(
            "TCombobox",
            fieldbackground=PANEL_HOVER,
            background=PANEL_HOVER,
            foreground=TEXT,
            arrowcolor=ACCENT_HOVER,
            padding=5,
        )
        style.map(
            "TCombobox",
            fieldbackground=[("readonly", PANEL_HOVER)],
            foreground=[("readonly", TEXT)],
        )
        style.configure(
            "Status.TLabel",
            background=BACKGROUND,
            foreground=ACCENT_HOVER,
            font=("TkDefaultFont", 10, "bold"),
        )
        style.configure(
            "Dark.Treeview",
            background=PANEL,
            fieldbackground=PANEL,
            foreground=TEXT,
            borderwidth=0,
            rowheight=27,
            font=("TkDefaultFont", 9),
        )
        style.configure(
            "Dark.Treeview.Heading",
            background=PANEL,
            foreground=MUTED,
            relief="flat",
            font=("TkDefaultFont", 8, "bold"),
        )
        style.map(
            "Dark.Treeview",
            background=[("selected", "#4b1823")],
            foreground=[("selected", TEXT)],
        )
        style.configure(
            "Icon.TButton",
            background=PANEL_HOVER,
            foreground=TEXT,
            borderwidth=0,
            padding=(8, 7),
        )
        style.map("Icon.TButton", background=[("active", "#30323e")])
        style.configure(
            "Accent.TButton",
            background=ACCENT,
            foreground="#ffffff",
            borderwidth=0,
            padding=(10, 7),
            font=("TkDefaultFont", 9, "bold"),
        )
        style.map("Accent.TButton", background=[("active", ACCENT_HOVER)])

    def draw_emblem(self, parent):
        emblem = tk.Canvas(
            parent,
            width=42,
            height=42,
            background=BACKGROUND,
            highlightthickness=0,
        )
        emblem.grid(row=0, column=0)
        emblem.create_oval(5, 5, 37, 37, outline=ACCENT, width=2)
        emblem.create_oval(11, 11, 31, 31, outline=ACCENT_HOVER, width=1)
        emblem.create_oval(17, 17, 25, 25, fill=ACCENT, outline="")
        emblem.create_line(21, 7, 21, 13, fill=ACCENT_HOVER, width=2)
        emblem.create_line(8, 21, 14, 21, fill=ACCENT_HOVER, width=2)
        emblem.create_line(28, 21, 34, 21, fill=ACCENT_HOVER, width=2)
        emblem.create_line(21, 29, 21, 35, fill=ACCENT_HOVER, width=2)

    def refresh_profiles(self):
        self.table.delete(*self.table.get_children())
        for index, profile in enumerate(self.profiles):
            action = ACTION_LABELS[profile.action]
            if profile.action == "keyboard":
                action = f"Клавиша {profile.key.upper()}"
            self.table.insert(
                "",
                "end",
                iid=str(index),
                values=(
                    profile.binding.upper(),
                    action,
                    profile.interval_ms,
                    "держать" if profile.mode == "hold" else "перекл.",
                ),
            )

    def add_profile(self):
        dialog = ProfileDialog(self.root)
        self.root.wait_window(dialog.window)
        if dialog.result is None:
            return
        if not binding_is_unique(self.profiles, dialog.result.binding):
            messagebox.showerror(
                "Повтор клавиши", "У каждого профиля должна быть своя клавиша.", parent=self.root
            )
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
        if not binding_is_unique(self.profiles, dialog.result.binding, index):
            messagebox.showerror(
                "Повтор клавиши", "У каждого профиля должна быть своя клавиша.", parent=self.root
            )
            return
        self.profiles[index] = dialog.result
        self.refresh_profiles()

    def remove_profile(self):
        selected = self.table.selection()
        if selected:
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
                "Нет профилей", "Добавьте хотя бы один профиль.", parent=self.root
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
            self.status.set(f"Глобальные клавиши недоступны: {error}")
            messagebox.showerror("Ошибка запуска", str(error), parent=self.root)
            return

        self.listener = listener
        self.running = True
        self.last_focus = None
        self.start_button.configure(text="СТОП")
        self.set_configuration_enabled(False)
        self.status.set("Запущено — переключись в Minecraft")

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
        self.start_button.configure(text="СТАРТ")
        self.set_configuration_enabled(True)
        self.last_focus = None
        self.status.set("Остановлено")

    def on_key_press(self, key):
        token = key_token(key)
        if token is None:
            return
        with self.pressed_keys_lock:
            if token in self.pressed_keys:
                return
            self.pressed_keys.add(token)
        if token in STOP_KEYS:
            self.events.put(("stop", token))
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
                    profile.active = True if profile.mode == "hold" else not profile.active
                elif event == "release" and profile.mode == "hold":
                    profile.active = False

        if self.running:
            try:
                focused = minecraft_is_foreground(self.display)
            except Exception as error:
                self.stop_all()
                messagebox.showerror(
                    "Не удалось проверить окно Minecraft", str(error), parent=self.root
                )
                self.root.after(10, self.process_events)
                return

            if focused != self.last_focus:
                self.last_focus = focused
                self.status.set(
                    "Minecraft активно • Esc/F12 — стоп"
                    if focused
                    else "Пауза • активируй окно Minecraft"
                )
            now = time.monotonic()
            for profile in self.profiles:
                if not profile.active or now < profile.next_action_at:
                    continue
                profile.next_action_at = now + profile.interval_ms / 1000
                if focused:
                    try:
                        self.perform_action(profile)
                    except Exception as error:
                        self.stop_all()
                        messagebox.showerror("Ошибка ввода", str(error), parent=self.root)
                        break

        self.root.after(10, self.process_events)

    def perform_action(self, profile):
        if profile.action.startswith("mouse_"):
            button = getattr(self.mouse.Button, profile.action.removeprefix("mouse_"))
            self.mouse_controller.click(button, 1)
        else:
            key = self.keyboard.KeyCode.from_char(profile.key)
            self.keyboard_controller.press(key)
            self.keyboard_controller.release(key)

    def close(self):
        self.stop_all()
        self.display.close()
        self.root.destroy()


def main():
    try:
        from pynput import keyboard, mouse
        from Xlib import display
        display_connection = display.Display()
    except (ImportError, OSError) as error:
        raise SystemExit(
            "Установи linux/requirements.txt и запусти приложение в X11-сессии."
        ) from error

    root = tk.Tk()
    MultiClicker(root, keyboard, mouse, display_connection)
    root.mainloop()


if __name__ == "__main__":
    main()
