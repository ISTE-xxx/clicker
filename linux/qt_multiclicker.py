#!/usr/bin/env python3
import json
import os
import queue
import re
import sys
import threading
import time
from dataclasses import dataclass
from pathlib import Path

from PyQt6.QtCore import (
    QEasingCurve,
    QPropertyAnimation,
    QPointF,
    QRectF,
    QStandardPaths,
    Qt,
    QTimer,
)
from PyQt6.QtGui import QColor, QKeySequence, QPainter, QPen, QRadialGradient
from PyQt6.QtWidgets import (
    QAbstractItemView,
    QApplication,
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QFormLayout,
    QFrame,
    QGraphicsDropShadowEffect,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QKeySequenceEdit,
    QMainWindow,
    QMessageBox,
    QPushButton,
    QSpinBox,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

MIN_INTERVAL_MS = 1
MAX_INTERVAL_MS = 600_000
FOCUS_CHECK_INTERVAL_MS = 10
STOP_KEYS = {"esc", "f12"}
MODIFIER_ORDER = ("ctrl", "alt", "alt_gr", "shift", "cmd")
MODIFIER_ALIASES = {
    "ctrl": "ctrl",
    "control": "ctrl",
    "alt": "alt",
    "altgr": "alt_gr",
    "alt_gr": "alt_gr",
    "shift": "shift",
    "cmd": "cmd",
    "command": "cmd",
    "meta": "cmd",
    "super": "cmd",
    "win": "cmd",
    "windows": "cmd",
}
KEY_ALIASES = {
    "ctrl_l": "ctrl",
    "ctrl_r": "ctrl",
    "alt_l": "alt",
    "alt_r": "alt",
    "shift_l": "shift",
    "shift_r": "shift",
    "cmd_l": "cmd",
    "cmd_r": "cmd",
    "escape": "esc",
    "return": "enter",
    "spacebar": "space",
    "pageup": "page_up",
    "pgup": "page_up",
    "pagedown": "page_down",
    "pgdown": "page_down",
    "pgdn": "page_down",
    "capslock": "caps_lock",
    "numlock": "num_lock",
    "scrolllock": "scroll_lock",
    "print": "print_screen",
    "printscreen": "print_screen",
    "medianext": "media_next",
    "medianexttrack": "media_next",
    "mediaplaypause": "media_play_pause",
    "mediaprevious": "media_previous",
    "mediaprev": "media_previous",
    "mediastop": "media_stop",
    "volumeup": "media_volume_up",
    "volumedown": "media_volume_down",
    "volumemute": "media_volume_mute",
    "backspace": "backspace",
    "delete": "delete",
    "del": "delete",
    "insert": "insert",
    "ins": "insert",
    "plus": "+",
    "comma": ",",
    "period": ".",
    "dot": ".",
    "minus": "-",
    "hyphen": "-",
    "equal": "=",
    "equals": "=",
    "slash": "/",
    "backslash": "\\",
    "semicolon": ";",
    "apostrophe": "'",
    "quote": "'",
    "bracketleft": "[",
    "bracketright": "]",
    "grave": "`",
    "tilde": "~",
}
SPECIAL_KEYS = {
    "backspace",
    "caps_lock",
    "delete",
    "down",
    "end",
    "enter",
    "esc",
    "home",
    "insert",
    "left",
    "menu",
    "media_next",
    "media_play_pause",
    "media_previous",
    "media_stop",
    "media_volume_down",
    "media_volume_mute",
    "media_volume_up",
    "num_lock",
    "page_down",
    "page_up",
    "pause",
    "print_screen",
    "right",
    "scroll_lock",
    "space",
    "tab",
    "up",
}
ACTION_LABELS = {
    "mouse_left": "Левый клик",
    "mouse_right": "Правый клик",
    "mouse_middle": "Средний клик",
    "keyboard": "Повтор клавиши",
}


@dataclass
class Profile:
    binding: str
    action: str
    interval_ms: int
    mode: str
    key: str = ""
    active: bool = False
    next_action_at: float = 0.0
    trigger_latched: bool = False


def split_binding(value):
    value = value.strip()
    if value == "+":
        return ["+"]
    if value.endswith("++"):
        return value[:-2].split("+") + ["+"]
    return value.split("+")


def canonical_key_token(value):
    token = value.strip().lower().replace(" ", "_")
    token = MODIFIER_ALIASES.get(token, KEY_ALIASES.get(token, token))
    if token in MODIFIER_ORDER:
        return token
    if len(token) == 1 and token.isprintable():
        return token
    if token in SPECIAL_KEYS or re.fullmatch(r"f(?:[1-9]|[12][0-9]|3[0-5])", token):
        return token
    raise ValueError(f"Неподдерживаемая клавиша: {value}")


def normalize_binding(value: str, reserve_stop=True) -> str:
    parts = split_binding(value)
    if not parts or any(not part.strip() for part in parts):
        raise ValueError("Нажмите комбинацию клавиш для бинда.")

    tokens = [canonical_key_token(part) for part in parts]
    if len(set(tokens)) != len(tokens):
        raise ValueError("В комбинации есть повторяющиеся клавиши.")
    modifiers = [token for token in MODIFIER_ORDER if token in tokens]
    keys = [token for token in tokens if token not in MODIFIER_ORDER]
    if len(keys) != 1:
        raise ValueError("Комбинация должна содержать одну основную клавишу.")
    if reserve_stop and any(token in STOP_KEYS for token in tokens):
        raise ValueError("Esc и F12 зарезервированы для аварийной остановки.")
    return "+".join(modifiers + keys)


def binding_to_portable_text(binding):
    display_names = {
        "alt_gr": "AltGr",
        "cmd": "Meta",
        "ctrl": "Ctrl",
        "esc": "Esc",
        "enter": "Return",
        "media_next": "MediaNext",
        "media_play_pause": "MediaPlay",
        "media_previous": "MediaPrevious",
        "media_stop": "MediaStop",
        "media_volume_down": "VolumeDown",
        "media_volume_mute": "VolumeMute",
        "media_volume_up": "VolumeUp",
        "page_down": "PageDown",
        "page_up": "PageUp",
        "print_screen": "Print",
        "shift": "Shift",
        "space": "Space",
        "tab": "Tab",
        "+": "+",
        ",": "Comma",
        ".": "Period",
        "/": "Slash",
        "\\": "Backslash",
        ";": "Semicolon",
        "'": "Apostrophe",
        "[": "BracketLeft",
        "]": "BracketRight",
        "`": "QuoteLeft",
        "-": "Minus",
        "=": "Equal",
    }
    return "+".join(
        display_names.get(token, token.upper() if token.startswith("f") else token.upper())
        for token in split_binding(binding)
    )


def sequence_edit_binding(editor, reserve_stop=True):
    sequence = editor.keySequence()
    if sequence.isEmpty():
        raise ValueError("Нажмите комбинацию клавиш для бинда.")
    if sequence.count() != 1:
        raise ValueError("Укажите одну комбинацию, без последовательности.")
    return normalize_binding(
        sequence.toString(QKeySequence.SequenceFormat.PortableText),
        reserve_stop=reserve_stop,
    )


def update_profile_bindings(profiles, pressed_keys):
    for profile in profiles:
        chord_active = set(split_binding(profile.binding)).issubset(pressed_keys)
        if profile.mode == "hold":
            profile.active = chord_active
        elif chord_active and not profile.trigger_latched:
            profile.active = not profile.active
        profile.trigger_latched = chord_active


def create_profile(binding, action, interval, mode, key="") -> Profile:
    binding = normalize_binding(binding)
    if action not in ACTION_LABELS:
        raise ValueError("Выберите поддерживаемое действие.")
    try:
        interval_ms = int(interval)
    except (TypeError, ValueError) as error:
        raise ValueError(
            f"Интервал должен быть целым числом от {MIN_INTERVAL_MS} "
            f"до {MAX_INTERVAL_MS} мс."
        ) from error
    if not MIN_INTERVAL_MS <= interval_ms <= MAX_INTERVAL_MS:
        raise ValueError(
            f"Интервал должен быть от {MIN_INTERVAL_MS} до {MAX_INTERVAL_MS} мс."
        )
    if mode not in ("hold", "toggle"):
        raise ValueError("Выберите режим удержания или переключения.")

    key = normalize_binding(key, reserve_stop=False) if action == "keyboard" else ""
    return Profile(binding, action, interval_ms, mode, key)


def binding_is_unique(profiles, binding, editing_index=None):
    return not any(
        index != editing_index and profile.binding == binding
        for index, profile in enumerate(profiles)
    )


def key_token(key):
    char = getattr(key, "char", None)
    if char == " ":
        return "space"
    if char and len(char) == 1 and char.isprintable():
        return canonical_key_token(char)
    name = getattr(key, "name", None)
    if name:
        try:
            return canonical_key_token(name)
        except ValueError:
            return None
    return None


def is_wayland_session():
    return (
        os.environ.get("XDG_SESSION_TYPE", "").lower() == "wayland"
        or bool(os.environ.get("WAYLAND_DISPLAY"))
    )


def minecraft_is_foreground(display):
    from Xlib import X

    root = display.screen().root
    active = root.get_full_property(
        display.intern_atom("_NET_ACTIVE_WINDOW"),
        X.AnyPropertyType,
    )
    if active is None or not len(active.value):
        return False

    window = display.create_resource_object("window", int(active.value[0]))
    name = window.get_full_property(
        display.intern_atom("_NET_WM_NAME"),
        display.intern_atom("UTF8_STRING"),
    )
    title = name.value.decode("utf-8", errors="replace") if name else window.get_wm_name()
    if isinstance(title, bytes):
        title = title.decode("utf-8", errors="replace")
    return bool(title) and "minecraft" in title.casefold()


def default_profiles():
    return [
        create_profile("R", "mouse_left", 100, "hold"),
        create_profile("T", "keyboard", 100, "hold", "E"),
    ]


def load_profiles(path):
    if not path.exists():
        return default_profiles()
    data = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(data, list):
        raise ValueError("Профили должны храниться в виде списка.")
    profiles = [
        create_profile(
            item["binding"],
            item["action"],
            item["interval_ms"],
            item["mode"],
            item.get("key", ""),
        )
        for item in data
    ]
    if any(not binding_is_unique(profiles, profile.binding, index)
           for index, profile in enumerate(profiles)):
        raise ValueError("В настройках есть повторяющиеся клавиши.")
    return profiles


class EyeBadge(QWidget):
    def __init__(self):
        super().__init__()
        self.setFixedSize(56, 56)
        self.phase = 0
        self.pulse_timer = QTimer(self)
        self.pulse_timer.timeout.connect(self.animate_pulse)
        self.pulse_timer.start(45)

    def animate_pulse(self):
        self.phase = (self.phase + 4) % 360
        self.update()

    def paintEvent(self, _):
        from math import cos, radians

        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        center = QPointF(self.rect().center())
        glow = int(35 + (cos(radians(self.phase)) + 1) * 28)
        gradient = QRadialGradient(center, 28)
        gradient.setColorAt(0, QColor(220, 38, 63, glow))
        gradient.setColorAt(1, QColor(12, 13, 18, 0))
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(gradient)
        painter.drawEllipse(self.rect())
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.setPen(QPen(QColor("#dc263f"), 2))
        painter.drawEllipse(QRectF(8, 8, 40, 40))
        painter.setPen(QPen(QColor("#f04b60"), 1.5))
        painter.drawEllipse(QRectF(15, 15, 26, 26))
        painter.save()
        painter.translate(28, 28)
        painter.setPen(QPen(QColor("#f04b60"), 1.4))
        painter.setBrush(QColor("#dc263f"))
        for angle in (0, 120, 240):
            painter.save()
            painter.rotate(angle)
            painter.drawEllipse(QRectF(-2, -17, 4, 4))
            painter.drawLine(0, -13, 0, -9)
            painter.restore()
        painter.restore()
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor("#dc263f"))
        painter.drawEllipse(QRectF(23, 23, 10, 10))


class ProfileDialog(QDialog):
    def __init__(self, parent, profile=None):
        super().__init__(parent)
        self.setWindowTitle("Настройка профиля")
        self.setModal(True)
        self.setMinimumWidth(360)
        self.result_profile = None

        layout = QVBoxLayout(self)
        form = QFormLayout()
        form.setVerticalSpacing(12)
        self.binding = QKeySequenceEdit()
        self.binding.setMaximumSequenceLength(1)
        if profile:
            self.binding.setKeySequence(
                QKeySequence(
                    binding_to_portable_text(profile.binding),
                    QKeySequence.SequenceFormat.PortableText,
                )
            )
        self.action = QComboBox()
        for key, label in ACTION_LABELS.items():
            self.action.addItem(label, key)
        if profile:
            self.action.setCurrentIndex(
                self.action.findData(profile.action)
            )
        self.key = QKeySequenceEdit()
        self.key.setMaximumSequenceLength(1)
        self.key.setKeySequence(
            QKeySequence(
                binding_to_portable_text(profile.key if profile else "e"),
                QKeySequence.SequenceFormat.PortableText,
            )
        )
        self.interval = QSpinBox()
        self.interval.setRange(MIN_INTERVAL_MS, MAX_INTERVAL_MS)
        self.interval.setSingleStep(50)
        self.interval.setSuffix(" ms")
        self.interval.setValue(profile.interval_ms if profile else 100)
        self.mode = QComboBox()
        self.mode.addItem("Пока удерживается", "hold")
        self.mode.addItem("Переключатель", "toggle")
        if profile:
            self.mode.setCurrentIndex(self.mode.findData(profile.mode))

        form.addRow("Бинд запуска", self.binding)
        form.addRow("Действие", self.action)
        self.key_label = QLabel("Повторять клавишу/комбинацию")
        form.addRow(self.key_label, self.key)
        form.addRow("Интервал", self.interval)
        form.addRow("Режим", self.mode)
        layout.addLayout(form)

        self.action.currentIndexChanged.connect(self.update_key_visibility)
        self.update_key_visibility()
        buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Cancel
            | QDialogButtonBox.StandardButton.Save
        )
        buttons.accepted.connect(self.save)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)

    def update_key_visibility(self):
        visible = self.action.currentData() == "keyboard"
        self.key_label.setVisible(visible)
        self.key.setVisible(visible)

    def save(self):
        try:
            self.result_profile = create_profile(
                sequence_edit_binding(self.binding),
                self.action.currentData(),
                self.interval.value(),
                self.mode.currentData(),
                sequence_edit_binding(self.key, reserve_stop=False),
            )
        except ValueError as error:
            QMessageBox.warning(self, "Проверьте профиль", str(error))
            return
        self.accept()


class MainWindow(QMainWindow):
    def __init__(self, keyboard, mouse, display, wayland, config_path):
        super().__init__()
        self.keyboard = keyboard
        self.mouse = mouse
        self.display = display
        self.wayland = wayland
        self.config_path = config_path
        self.events = queue.Queue()
        self.pressed_keys = set()
        self.active_keys = set()
        self.pressed_keys_lock = threading.Lock()
        self.listener = None
        self.running = False
        self.last_focus = None
        self.mouse_controller = mouse.Controller() if mouse else None
        self.keyboard_controller = keyboard.Controller() if keyboard else None
        try:
            self.profiles = load_profiles(config_path)
        except (OSError, ValueError, KeyError, TypeError) as error:
            self.profiles = default_profiles()
            QMessageBox.warning(
                self,
                "Настройки сброшены",
                f"Не удалось прочитать профили: {error}",
            )

        self.setWindowTitle("SHINOBI // CLICKER")
        self.setFixedSize(470, 560)
        self.setObjectName("mainWindow")
        self.build_ui()
        self.timer = QTimer(self)
        self.timer.timeout.connect(self.process_events)
        self.timer.setTimerType(Qt.TimerType.PreciseTimer)
        self.timer.start(10)

        if wayland:
            self.status.setText("Wayland: глобальный ввод ограничен системой")
            self.start_button.setToolTip(
                "На Wayland глобальные нажатия работают только через разрешённый порталом ввод."
            )

    def build_ui(self):
        root = QWidget()
        self.setCentralWidget(root)
        outer = QVBoxLayout(root)
        outer.setContentsMargins(22, 18, 22, 18)
        outer.setSpacing(14)

        header = QHBoxLayout()
        self.badge = EyeBadge()
        glow = QGraphicsDropShadowEffect(self.badge)
        glow.setColor(QColor("#dc263f"))
        glow.setOffset(0, 0)
        self.badge.setGraphicsEffect(glow)
        self.glow_animation = QPropertyAnimation(glow, b"blurRadius", self)
        self.glow_animation.setDuration(1500)
        self.glow_animation.setStartValue(8)
        self.glow_animation.setEndValue(24)
        self.glow_animation.setEasingCurve(QEasingCurve.Type.InOutSine)
        self.glow_animation.setLoopCount(-1)
        self.glow_animation.start()
        header.addWidget(self.badge)
        title_box = QVBoxLayout()
        title = QLabel("SHINOBI")
        title.setObjectName("title")
        subtitle = QLabel("MINECRAFT  /  X11")
        subtitle.setObjectName("subtitle")
        title_box.addWidget(title)
        title_box.addWidget(subtitle)
        header.addLayout(title_box)
        header.addStretch()
        self.state_pill = QLabel("READY")
        self.state_pill.setObjectName("pill")
        self.state_pill.setAlignment(Qt.AlignmentFlag.AlignCenter)
        header.addWidget(self.state_pill, alignment=Qt.AlignmentFlag.AlignTop)
        outer.addLayout(header)

        card = QFrame()
        card.setObjectName("card")
        card_layout = QVBoxLayout(card)
        card_layout.setContentsMargins(12, 12, 12, 12)
        card_layout.setSpacing(10)
        section_header = QHBoxLayout()
        section_title = QLabel("ПРОФИЛИ")
        section_title.setObjectName("sectionTitle")
        section_header.addWidget(section_title)
        section_header.addStretch()
        hint = QLabel("Esc / F12 — стоп")
        hint.setObjectName("hint")
        section_header.addWidget(hint)
        card_layout.addLayout(section_header)

        self.table = QTableWidget(0, 4)
        self.table.setHorizontalHeaderLabels(("БИНД", "ДЕЙСТВИЕ", "МС", "РЕЖИМ"))
        self.table.verticalHeader().hide()
        self.table.setSelectionBehavior(
            QAbstractItemView.SelectionBehavior.SelectRows
        )
        self.table.setSelectionMode(
            QAbstractItemView.SelectionMode.SingleSelection
        )
        self.table.setEditTriggers(
            QAbstractItemView.EditTrigger.NoEditTriggers
        )
        self.table.setShowGrid(False)
        self.table.horizontalHeader().setSectionResizeMode(
            1, QHeaderView.ResizeMode.Stretch
        )
        for column, width in ((0, 68), (2, 60), (3, 92)):
            self.table.setColumnWidth(column, width)
        self.table.setMinimumHeight(190)
        card_layout.addWidget(self.table)

        controls = QHBoxLayout()
        self.add_button = QPushButton("＋ Добавить")
        self.add_button.setToolTip("Добавить ещё один профиль (лимита нет)")
        self.edit_button = QPushButton("Изменить")
        self.edit_button.setObjectName("iconButton")
        self.remove_button = QPushButton("Удалить")
        self.remove_button.setObjectName("iconButton")
        for button in (self.add_button, self.edit_button, self.remove_button):
            button.setCursor(Qt.CursorShape.PointingHandCursor)
            controls.addWidget(button)
        card_layout.addLayout(controls)
        outer.addWidget(card)

        status_card = QFrame()
        status_card.setObjectName("statusCard")
        status_layout = QVBoxLayout(status_card)
        status_layout.setContentsMargins(14, 11, 14, 11)
        self.status = QLabel("Остановлено")
        self.status.setObjectName("status")
        status_layout.addWidget(self.status)
        outer.addWidget(status_card)

        self.start_button = QPushButton("ЗАПУСТИТЬ ПРОФИЛИ")
        self.start_button.setObjectName("primaryButton")
        self.start_button.setMinimumHeight(48)
        self.start_button.setCursor(Qt.CursorShape.PointingHandCursor)
        outer.addWidget(self.start_button)
        footer = QLabel(
            "Ввод отправляется только в активное окно Minecraft. "
            "На Wayland система ограничивает глобальные клавиши."
        )
        footer.setObjectName("footer")
        footer.setWordWrap(True)
        outer.addWidget(footer)

        self.add_button.clicked.connect(self.add_profile)
        self.edit_button.clicked.connect(self.edit_profile)
        self.remove_button.clicked.connect(self.remove_profile)
        self.start_button.clicked.connect(self.toggle_running)
        self.refresh_profiles()

        if self.wayland:
            self.state_pill.setText("WAYLAND")
            self.state_pill.setObjectName("pillWarning")

    def refresh_profiles(self):
        self.table.setRowCount(len(self.profiles))
        for row, profile in enumerate(self.profiles):
            action = ACTION_LABELS[profile.action]
            if profile.action == "keyboard":
                action = f"Клавиша {profile.key.upper()}"
            values = (
                profile.binding.upper(),
                action,
                str(profile.interval_ms),
                "держать" if profile.mode == "hold" else "перекл.",
            )
            for column, value in enumerate(values):
                item = QTableWidgetItem(value)
                item.setTextAlignment(Qt.AlignmentFlag.AlignCenter)
                self.table.setItem(row, column, item)

    def selected_index(self):
        rows = self.table.selectionModel().selectedRows()
        return rows[0].row() if rows else None

    def open_profile_dialog(self, profile=None):
        dialog = ProfileDialog(self, profile)
        return dialog.result_profile if dialog.exec() == QDialog.DialogCode.Accepted else None

    def add_profile(self):
        profile = self.open_profile_dialog()
        if profile is None:
            return
        if not binding_is_unique(self.profiles, profile.binding):
            QMessageBox.warning(self, "Повтор клавиши", "У профилей должны быть разные бинды.")
            return
        self.profiles.append(profile)
        if not self.persist_profiles():
            self.profiles.pop()
            self.refresh_profiles()

    def edit_profile(self):
        index = self.selected_index()
        if index is None:
            return
        profile = self.open_profile_dialog(self.profiles[index])
        if profile is None:
            return
        if not binding_is_unique(self.profiles, profile.binding, index):
            QMessageBox.warning(self, "Повтор клавиши", "У профилей должны быть разные бинды.")
            return
        previous = self.profiles[index]
        self.profiles[index] = profile
        if not self.persist_profiles():
            self.profiles[index] = previous
            self.refresh_profiles()

    def remove_profile(self):
        index = self.selected_index()
        if index is None:
            return
        removed = self.profiles.pop(index)
        if not self.persist_profiles():
            self.profiles.insert(index, removed)
            self.refresh_profiles()

    def persist_profiles(self):
        try:
            self.config_path.parent.mkdir(parents=True, exist_ok=True)
            data = [
                {
                    "binding": profile.binding,
                    "action": profile.action,
                    "interval_ms": profile.interval_ms,
                    "mode": profile.mode,
                    "key": profile.key,
                }
                for profile in self.profiles
            ]
            temporary = self.config_path.with_suffix(".tmp")
            temporary.write_text(json.dumps(data, indent=2), encoding="utf-8")
            temporary.replace(self.config_path)
        except OSError as error:
            QMessageBox.critical(self, "Не удалось сохранить", str(error))
            return False
        self.refresh_profiles()
        return True

    def set_editing_enabled(self, enabled):
        for button in (self.add_button, self.edit_button, self.remove_button):
            button.setEnabled(enabled)
        self.table.setEnabled(enabled)

    def toggle_running(self):
        if self.wayland:
            QMessageBox.information(
                self,
                "Wayland ограничивает ввод",
                "Меню работает в Wayland, но глобальные клики и клавиши "
                "заблокированы композитором. Для полного управления выбери "
                "сеанс X11; обходить защиту системы приложение не будет.",
            )
            return
        if self.running:
            self.stop_all()
        else:
            self.start()

    def start(self):
        if not self.profiles:
            QMessageBox.warning(self, "Нет профилей", "Добавь хотя бы один профиль.")
            return
        with self.pressed_keys_lock:
            self.pressed_keys.clear()
        self.active_keys.clear()
        listener = self.keyboard.Listener(
            on_press=self.on_key_press,
            on_release=self.on_key_release,
        )
        try:
            listener.start()
        except Exception as error:
            self.status.setText(f"Ошибка глобальных клавиш: {error}")
            QMessageBox.critical(self, "Не удалось запустить", str(error))
            return

        self.listener = listener
        self.running = True
        self.next_focus_check_at = 0.0
        self.timer.start(1)
        self.start_button.setText("ОСТАНОВИТЬ")
        self.set_editing_enabled(False)
        self.state_pill.setText("ACTIVE")
        self.status.setText("Ожидание окна Minecraft • Esc/F12 — стоп")

    def stop_all(self):
        self.running = False
        self.next_focus_check_at = 0.0
        self.timer.start(10)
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
            profile.trigger_latched = False
        self.active_keys.clear()
        self.start_button.setText("ЗАПУСТИТЬ ПРОФИЛИ")
        self.set_editing_enabled(True)
        self.state_pill.setText("READY")
        self.status.setText("Остановлено")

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
            if event == "press":
                self.active_keys.add(token)
            elif event == "release":
                self.active_keys.discard(token)
            update_profile_bindings(self.profiles, self.active_keys)

        if self.running:
            now = time.monotonic()
            if now >= self.next_focus_check_at:
                try:
                    focused = minecraft_is_foreground(self.display)
                except Exception as error:
                    self.stop_all()
                    QMessageBox.critical(
                        self,
                        "Не удалось проверить окно Minecraft",
                        str(error),
                    )
                    return
                self.next_focus_check_at = (
                    now + FOCUS_CHECK_INTERVAL_MS / 1000
                )
                if focused != self.last_focus:
                    self.last_focus = focused
                    self.status.setText(
                        "Minecraft активно • Esc/F12 — стоп"
                        if focused
                        else "Пауза • активируй окно Minecraft"
                    )
            else:
                focused = self.last_focus is True
            for profile in self.profiles:
                if not profile.active or now < profile.next_action_at:
                    continue
                profile.next_action_at = now + profile.interval_ms / 1000
                if focused:
                    try:
                        self.perform_action(profile)
                    except Exception as error:
                        self.stop_all()
                        QMessageBox.critical(self, "Ошибка ввода", str(error))
                        break

    def perform_action(self, profile):
        if profile.action.startswith("mouse_"):
            button = getattr(self.mouse.Button, profile.action.removeprefix("mouse_"))
            self.mouse_controller.click(button, 1)
        else:
            keys = []
            for token in split_binding(profile.key):
                key = getattr(self.keyboard.Key, token, None)
                if key is None:
                    key = self.keyboard.KeyCode.from_char(token)
                keys.append(key)
            pressed = []
            try:
                for key in keys:
                    self.keyboard_controller.press(key)
                    pressed.append(key)
            finally:
                for key in reversed(pressed):
                    self.keyboard_controller.release(key)

    def closeEvent(self, event):
        self.stop_all()
        if self.display is not None:
            self.display.close()
        event.accept()


def stylesheet_path():
    if getattr(sys, "frozen", False):
        return Path(sys._MEIPASS) / "theme.qss"
    return Path(__file__).with_name("theme.qss")


def main():
    app = QApplication(sys.argv)
    app.setApplicationName("CrimsonClicker")
    app.setOrganizationName("ISTE")
    app.setStyle("Fusion")
    try:
        app.setStyleSheet(stylesheet_path().read_text(encoding="utf-8"))
    except OSError as error:
        QMessageBox.critical(None, "Ошибка темы", str(error))
        return 1

    wayland = is_wayland_session()
    keyboard = mouse = display_connection = None
    if not wayland:
        try:
            from pynput import keyboard, mouse
            from Xlib import display

            display_connection = display.Display()
        except Exception as error:
            QMessageBox.critical(
                None,
                "X11 недоступен",
                f"Установи зависимости из linux/requirements.txt и запусти "
                f"приложение в X11-сессии.\n\n{error}",
            )
            return 1

    config_path = Path(
        QStandardPaths.writableLocation(
            QStandardPaths.StandardLocation.AppConfigLocation
        )
    ) / "profiles.json"
    window = MainWindow(
        keyboard,
        mouse,
        display_connection,
        wayland,
        config_path,
    )
    window.show()
    result = app.exec()
    return result


if __name__ == "__main__":
    raise SystemExit(main())
