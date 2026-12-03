from __future__ import annotations

from dataclasses import replace

from PySide6.QtCore import Qt
from PySide6.QtGui import QKeyEvent
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QFormLayout,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMessageBox,
    QMenu,
    QPlainTextEdit,
    QPushButton,
    QScrollArea,
    QSpinBox,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from smartmouse.hotkeys import find_duplicate_hotkeys, normalize_hotkey
from smartmouse.models import ConditionDescriptor, EventBlock, HotkeyProfile, SmartEvent
from smartmouse.platform import get_platform_adapter
from smartmouse.validation import DisplaySnapshot, format_duration



class EventEditorDialog(QDialog):
    def __init__(self, event: SmartEvent, parent=None) -> None:
        super().__init__(parent)
        self.setWindowTitle("Edit Event")
        self.resize(540, 420)
        self._event = replace(event)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(20, 20, 20, 20)
        layout.setSpacing(16)

        intro = QLabel("Tune timing, coordinates, and keyboard or mouse details for the selected step.")
        intro.setWordWrap(True)
        intro.setObjectName("DialogIntro")
        layout.addWidget(intro)

        form = QFormLayout()
        form.setSpacing(12)
        form.setLabelAlignment(Qt.AlignLeft | Qt.AlignVCenter)

        self.type_combo = QComboBox()
        self.type_combo.addItems(["mouse_move", "mouse_click", "mouse_scroll", "key_press", "key_release", "delay"])
        self.type_combo.setCurrentText(self._event.type)
        form.addRow("Type", self.type_combo)

        self.time_spin = self._spin(minimum=0, maximum=999999)
        self.time_spin.setValue(int(self._event.time_offset * 1000))
        form.addRow("Time Offset (ms)", self.time_spin)

        self.delay_spin = self._spin(minimum=0, maximum=999999)
        self.delay_spin.setValue(self._event.delay_ms)
        form.addRow("Delay (ms)", self.delay_spin)

        self.x_spin = self._spin()
        self.x_spin.setValue(self._event.x or 0)
        form.addRow("X", self.x_spin)

        self.y_spin = self._spin()
        self.y_spin.setValue(self._event.y or 0)
        form.addRow("Y", self.y_spin)

        self.dx_spin = self._spin()
        self.dx_spin.setValue(self._event.dx or 0)
        form.addRow("Scroll X", self.dx_spin)

        self.dy_spin = self._spin()
        self.dy_spin.setValue(self._event.dy or 0)
        form.addRow("Scroll Y", self.dy_spin)

        self.button_combo = QComboBox()
        self.button_combo.addItems(["left", "right", "middle"])
        self.button_combo.setCurrentText(self._event.button or "left")
        form.addRow("Button", self.button_combo)

        self.pressed_combo = QComboBox()
        self.pressed_combo.addItems(["press", "release"])
        self.pressed_combo.setCurrentText("press" if self._event.pressed else "release")
        form.addRow("Mouse State", self.pressed_combo)

        self.key_edit = QLineEdit(self._event.key or "")
        self.key_edit.setPlaceholderText("Key.a or ctrl")
        form.addRow("Key", self.key_edit)

        layout.addLayout(form)
        buttons = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)

    @staticmethod
    def _spin(minimum: int = -99999, maximum: int = 99999) -> QSpinBox:
        spin = QSpinBox()
        spin.setRange(minimum, maximum)
        spin.setButtonSymbols(QSpinBox.NoButtons)
        return spin

    def event(self) -> SmartEvent:
        self._event.type = self.type_combo.currentText()
        self._event.time_offset = self.time_spin.value() / 1000.0
        self._event.delay_ms = self.delay_spin.value()
        self._event.x = self.x_spin.value()
        self._event.y = self.y_spin.value()
        self._event.dx = self.dx_spin.value()
        self._event.dy = self.dy_spin.value()
        self._event.button = self.button_combo.currentText()
        self._event.pressed = self.pressed_combo.currentText() == "press"
        self._event.key = self.key_edit.text().strip()
        return self._event


class HotkeyCaptureEdit(QLineEdit):
    def __init__(self, value: str = "", parent=None) -> None:
        super().__init__(parent)
        self.setReadOnly(True)
        self.setPlaceholderText("Click here and press a shortcut")
        self.setToolTip("Press the desired key combination. Press Backspace or Delete to clear it.")
        self.setText(normalize_hotkey(value))

    def keyPressEvent(self, event: QKeyEvent) -> None:
        if event.isAutoRepeat():
            event.accept()
            return

        active_modifiers = event.modifiers() & ~Qt.KeyboardModifier.KeypadModifier
        if event.key() in {Qt.Key.Key_Backspace, Qt.Key.Key_Delete} and active_modifiers == Qt.KeyboardModifier.NoModifier:
            self.clear()
            event.accept()
            return

        hotkey = self._hotkey_from_event(event)
        if hotkey:
            self.setText(hotkey)
        event.accept()

    def mousePressEvent(self, event) -> None:
        super().mousePressEvent(event)
        self.selectAll()

    @staticmethod
    def _hotkey_from_event(event: QKeyEvent) -> str:
        modifiers: list[str] = []
        active_modifiers = event.modifiers()
        if active_modifiers & Qt.KeyboardModifier.ControlModifier:
            modifiers.append("ctrl")
        if active_modifiers & Qt.KeyboardModifier.AltModifier:
            modifiers.append("alt")
        if active_modifiers & Qt.KeyboardModifier.ShiftModifier:
            modifiers.append("shift")
        if active_modifiers & Qt.KeyboardModifier.MetaModifier:
            modifiers.append("cmd")

        token = HotkeyCaptureEdit._token_from_key(event.key(), event.text())
        if token and token not in modifiers:
            modifiers.append(token)
        return normalize_hotkey("+".join(modifiers))

    @staticmethod
    def _token_from_key(key: int, text: str) -> str:
        mapping = {
            Qt.Key.Key_Control: "ctrl",
            Qt.Key.Key_Alt: "alt",
            Qt.Key.Key_Shift: "shift",
            Qt.Key.Key_Meta: "cmd",
            Qt.Key.Key_Space: "space",
            Qt.Key.Key_Tab: "tab",
            Qt.Key.Key_Backtab: "tab",
            Qt.Key.Key_Return: "enter",
            Qt.Key.Key_Enter: "enter",
            Qt.Key.Key_Escape: "esc",
            Qt.Key.Key_Left: "left",
            Qt.Key.Key_Right: "right",
            Qt.Key.Key_Up: "up",
            Qt.Key.Key_Down: "down",
            Qt.Key.Key_Home: "home",
            Qt.Key.Key_End: "end",
            Qt.Key.Key_PageUp: "page_up",
            Qt.Key.Key_PageDown: "page_down",
            Qt.Key.Key_Insert: "insert",
            Qt.Key.Key_Backspace: "backspace",
            Qt.Key.Key_Delete: "delete",
        }
        if key in mapping:
            return mapping[key]
        if Qt.Key.Key_A <= key <= Qt.Key.Key_Z or Qt.Key.Key_0 <= key <= Qt.Key.Key_9:
            return chr(key).lower()
        if Qt.Key.Key_F1 <= key <= Qt.Key.Key_F24:
            return f"f{key - Qt.Key.Key_F1 + 1}"

        clean_text = text.strip().lower()
        if len(clean_text) == 1 and clean_text != "+":
            return clean_text
        return ""


class BlockEditorDialog(QDialog):
    def __init__(self, block: EventBlock, fallback_choices: list[EventBlock], parent=None) -> None:
        super().__init__(parent)
        self.setWindowTitle("Edit Block")
        self.setMinimumSize(640, 520)
        self.resize(720, 720)
        self.setWindowFlag(Qt.WindowMaximizeButtonHint, True)
        self._block = replace(block)
        self._block.condition = replace(block.condition)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(20, 20, 20, 20)
        layout.setSpacing(12)

        scroll_area = QScrollArea()
        scroll_area.setWidgetResizable(True)
        scroll_area.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        scroll_area.setFrameShape(QScrollArea.NoFrame)
        layout.addWidget(scroll_area)

        content = QWidget()
        scroll_area.setWidget(content)
        content_layout = QVBoxLayout(content)
        content_layout.setContentsMargins(0, 0, 8, 0)
        content_layout.setSpacing(16)

        intro = QLabel("Configure block behavior, gating conditions, and fallback routing for this automation segment.")
        intro.setWordWrap(True)
        intro.setObjectName("DialogIntro")
        content_layout.addWidget(intro)

        form = QFormLayout()
        form.setSpacing(12)
        form.setLabelAlignment(Qt.AlignLeft | Qt.AlignVCenter)

        self.name_edit = QLineEdit(self._block.name)
        form.addRow("Block Name", self.name_edit)

        self.enabled_check = QCheckBox("Enabled")
        self.enabled_check.setChecked(self._block.enabled)
        form.addRow("", self.enabled_check)

        self.notes_edit = QPlainTextEdit(self._block.notes)
        self.notes_edit.setPlaceholderText("Notes, warnings, or operator instructions for this block.")
        self.notes_edit.setFixedHeight(92)
        form.addRow("Notes", self.notes_edit)

        self.kind_combo = QComboBox()
        self.kind_combo.addItem("No condition (always run)", "none")
        self.kind_combo.addItem("Pixel colour matches", "pixel_color")
        self.kind_combo.addItem("Window is active", "window_title")
        self.kind_combo.addItem("Wait for pixel colour", "wait_for_pixel")
        self.kind_combo.addItem("Wait for window", "wait_for_window")
        kind_index = self.kind_combo.findData(self._block.condition.kind)
        self.kind_combo.setCurrentIndex(max(kind_index, 0))
        form.addRow("Condition Type", self.kind_combo)

        content_layout.addLayout(form)

        self.condition_heading = QLabel("CONDITION SETTINGS")
        self.condition_heading.setObjectName("InspectorTitle")
        content_layout.addWidget(self.condition_heading)

        self.condition_form = QFormLayout()
        self.condition_form.setSpacing(12)
        self.condition_form.setLabelAlignment(Qt.AlignLeft | Qt.AlignVCenter)

        self.behavior_combo = QComboBox()
        self.behavior_combo.addItems(["skip", "wait"])
        self.behavior_combo.setCurrentText(self._block.condition.behavior)
        self.condition_form.addRow("When Not Ready", self.behavior_combo)

        self.invert_check = QCheckBox("Invert condition")
        self.invert_check.setChecked(self._block.condition.invert)
        self.condition_form.addRow("", self.invert_check)

        self.pixel_x_spin = QSpinBox()
        self.pixel_x_spin.setRange(0, 10000)
        self.pixel_x_spin.setValue(self._block.condition.pixel_x or 0)
        self.pixel_y_spin = QSpinBox()
        self.pixel_y_spin.setRange(0, 10000)
        self.pixel_y_spin.setValue(self._block.condition.pixel_y or 0)
        pixel_widget = QWidget()
        pixel_row = QHBoxLayout(pixel_widget)
        pixel_row.setContentsMargins(0, 0, 0, 0)
        pixel_row.addWidget(QLabel("X"))
        pixel_row.addWidget(self.pixel_x_spin)
        pixel_row.addWidget(QLabel("Y"))
        pixel_row.addWidget(self.pixel_y_spin)
        self.condition_form.addRow("Pixel", pixel_widget)
        self.pixel_widget = pixel_widget

        self.color_edit = QLineEdit(self._block.condition.expected_color)
        self.color_edit.setPlaceholderText("#FF0000")
        self.condition_form.addRow("Expected Color", self.color_edit)

        self.tolerance_spin = QSpinBox()
        self.tolerance_spin.setRange(0, 255)
        self.tolerance_spin.setValue(self._block.condition.tolerance)
        self.condition_form.addRow("Color Tolerance", self.tolerance_spin)

        self.window_edit = QLineEdit(self._block.condition.window_title)
        self.window_edit.setPlaceholderText("Pick an open window or enter text")
        self.pick_window_button = QPushButton("Pick Window")
        self.pick_window_button.setToolTip("Choose from currently open windows. Hover a title to see it in full.")
        self.pick_window_button.clicked.connect(self._show_window_picker)
        window_widget = QWidget()
        window_row = QHBoxLayout(window_widget)
        window_row.setContentsMargins(0, 0, 0, 0)
        window_row.addWidget(self.window_edit, 1)
        window_row.addWidget(self.pick_window_button)
        self.condition_form.addRow("Window Title", window_widget)
        self.window_widget = window_widget

        self.window_mode_combo = QComboBox()
        self.window_mode_combo.addItems(["contains", "exact"])
        self.window_mode_combo.setCurrentText(self._block.condition.window_match)
        self.condition_form.addRow("Window Match", self.window_mode_combo)

        self.timeout_spin = QSpinBox()
        self.timeout_spin.setRange(0, 300000)
        self.timeout_spin.setValue(self._block.condition.timeout_ms)
        self.condition_form.addRow("Timeout (ms)", self.timeout_spin)

        self.poll_spin = QSpinBox()
        self.poll_spin.setRange(25, 10000)
        self.poll_spin.setValue(self._block.condition.poll_interval_ms)
        self.condition_form.addRow("Poll Interval (ms)", self.poll_spin)

        content_layout.addLayout(self.condition_form)

        self.condition_note = QLabel()
        self.condition_note.setObjectName("MutedText")
        self.condition_note.setWordWrap(True)
        content_layout.addWidget(self.condition_note)

        fallback_form = QFormLayout()
        fallback_form.setSpacing(12)
        fallback_form.setLabelAlignment(Qt.AlignLeft | Qt.AlignVCenter)

        self.fallback_combo = QComboBox()
        self.fallback_combo.addItem("None", "")
        for item in fallback_choices:
            self.fallback_combo.addItem(item.name, item.id)
        if self._block.fallback_block_id:
            index = self.fallback_combo.findData(self._block.fallback_block_id)
            if index >= 0:
                self.fallback_combo.setCurrentIndex(index)
        fallback_form.addRow("Else / Fallback Block", self.fallback_combo)

        content_layout.addLayout(fallback_form)
        self.kind_combo.currentIndexChanged.connect(self._refresh_condition_fields)
        self._refresh_condition_fields()

        buttons = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)

    def _refresh_condition_fields(self) -> None:
        kind = self.kind_combo.currentData() or "none"
        is_pixel = kind in {"pixel_color", "wait_for_pixel"}
        is_window = kind in {"window_title", "wait_for_window"}
        waits = kind in {"wait_for_pixel", "wait_for_window"}
        has_condition = is_pixel or is_window
        for field, visible in (
            (self.behavior_combo, has_condition and not waits),
            (self.invert_check, has_condition),
            (self.pixel_widget, is_pixel),
            (self.color_edit, is_pixel),
            (self.tolerance_spin, is_pixel),
            (self.window_widget, is_window),
            (self.window_mode_combo, is_window),
            (self.timeout_spin, waits),
            (self.poll_spin, waits),
        ):
            self.condition_form.setRowVisible(field, visible)
        self.condition_heading.setVisible(has_condition)
        self.condition_note.setVisible(has_condition)
        notes = {
            "pixel_color": "The block is skipped or run based on the sampled pixel colour.",
            "window_title": "The block is skipped or run based on the active window title.",
            "wait_for_pixel": "SmartMouse waits until the pixel colour matches, or the timeout is reached.",
            "wait_for_window": "SmartMouse waits until a matching active window is detected, or the timeout is reached.",
        }
        self.condition_note.setText(notes.get(kind, ""))

    def _show_window_picker(self) -> None:
        titles = get_platform_adapter().list_window_titles()
        menu = QMenu(self)
        if not titles:
            action = menu.addAction("No titled windows found")
            action.setEnabled(False)
        for title in titles:
            visible_title = title if len(title) <= 64 else f"{title[:61]}…"
            action = menu.addAction(visible_title)
            action.setToolTip(title)
            action.triggered.connect(lambda _checked=False, value=title: self.window_edit.setText(value))
        menu.exec(self.pick_window_button.mapToGlobal(self.pick_window_button.rect().bottomLeft()))

    def block(self) -> EventBlock:
        self._block.name = self.name_edit.text().strip() or "Block"
        self._block.enabled = self.enabled_check.isChecked()
        self._block.notes = self.notes_edit.toPlainText().strip()
        self._block.fallback_block_id = self.fallback_combo.currentData() or None
        self._block.condition = ConditionDescriptor(
            kind=self.kind_combo.currentData() or "none",
            behavior=self.behavior_combo.currentText(),
            invert=self.invert_check.isChecked(),
            timeout_ms=self.timeout_spin.value(),
            poll_interval_ms=self.poll_spin.value(),
            pixel_x=self.pixel_x_spin.value(),
            pixel_y=self.pixel_y_spin.value(),
            expected_color=self.color_edit.text().strip() or "#FFFFFF",
            tolerance=self.tolerance_spin.value(),
            window_title=self.window_edit.text().strip(),
            window_match=self.window_mode_combo.currentText(),
        )
        return self._block


class MoveStepsDialog(QDialog):
    def __init__(self, count: int, destinations: list[EventBlock], parent=None) -> None:
        super().__init__(parent)
        self.setWindowTitle("Move Steps to Block")
        self.setMinimumWidth(420)
        layout = QVBoxLayout(self)
        note = QLabel(f"Append {count} selected step(s) to another block, preserving order and relative timing.")
        note.setWordWrap(True)
        layout.addWidget(note)
        self.destination_combo = QComboBox()
        for index, block in enumerate(destinations, 1):
            self.destination_combo.addItem(f"{index}. {block.name}", block.id)
        layout.addWidget(self.destination_combo)
        buttons = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        buttons.button(QDialogButtonBox.Ok).setText("Move Steps")
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)


class ApplicationSettingsDialog(QDialog):
    """Localized application preferences and shortcuts to supporting tools."""

    def __init__(self, recording_mode: str, hud_position: str, hud_visible: bool, parent=None,
                 confirm_before_playback: bool = True) -> None:
        super().__init__(parent)
        self.setWindowTitle("SmartMouse Settings")
        self.setMinimumWidth(560)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(20, 20, 20, 20)
        layout.setSpacing(16)

        intro = QLabel("Manage recording preferences, the floating runtime indicator, hotkeys, and run logs.")
        intro.setObjectName("DialogIntro")
        intro.setWordWrap(True)
        layout.addWidget(intro)

        preferences_heading = QLabel("AUTOMATION PREFERENCES")
        preferences_heading.setObjectName("InspectorTitle")
        layout.addWidget(preferences_heading)
        preferences = QFormLayout()
        preferences.setSpacing(12)

        self.recording_mode_combo = QComboBox()
        self.recording_mode_combo.addItem("Mouse + Keyboard", "both")
        self.recording_mode_combo.addItem("Mouse only", "mouse")
        self.recording_mode_combo.addItem("Keyboard only", "keyboard")
        self.recording_mode_combo.setCurrentIndex(max(self.recording_mode_combo.findData(recording_mode), 0))
        preferences.addRow("Recording Mode", self.recording_mode_combo)

        self.hud_visible_check = QCheckBox("Show while recording or playing")
        self.hud_visible_check.setChecked(hud_visible)
        preferences.addRow("Runtime Indicator", self.hud_visible_check)

        self.hud_position_combo = QComboBox()
        for label, value in (
            ("Top right", "top_right"),
            ("Top center", "top_center"),
            ("Top left", "top_left"),
            ("Bottom right", "bottom_right"),
            ("Bottom left", "bottom_left"),
        ):
            self.hud_position_combo.addItem(label, value)
        self.hud_position_combo.setCurrentIndex(max(self.hud_position_combo.findData(hud_position), 0))
        preferences.addRow("Indicator Position", self.hud_position_combo)
        self.confirm_playback_check = QCheckBox("Show confirmation before playback")
        self.confirm_playback_check.setChecked(confirm_before_playback)
        self.confirm_playback_check.setToolTip("Applies to Play and the playback hotkey. Turn off to start without the validation dialog.")
        preferences.addRow("Playback Confirmation", self.confirm_playback_check)
        layout.addLayout(preferences)

        tools_heading = QLabel("TOOLS")
        tools_heading.setObjectName("InspectorTitle")
        layout.addWidget(tools_heading)
        tools = QHBoxLayout()
        self.hotkeys_button = QPushButton("Hotkeys…")
        self.logs_button = QPushButton("View Logs…")
        self.export_button = QPushButton("Export Logs…")
        tools.addWidget(self.hotkeys_button)
        tools.addWidget(self.logs_button)
        tools.addWidget(self.export_button)
        tools.addStretch(1)
        layout.addLayout(tools)

        buttons = QDialogButtonBox(QDialogButtonBox.Save | QDialogButtonBox.Cancel)
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)

    def preferences(self) -> tuple[str, str, bool]:
        return (
            self.recording_mode_combo.currentData() or "both",
            self.hud_position_combo.currentData() or "top_right",
            self.hud_visible_check.isChecked(),
        )


class HotkeySettingsDialog(QDialog):
    def __init__(self, global_hotkeys: HotkeyProfile, script_hotkeys: HotkeyProfile, parent=None) -> None:
        super().__init__(parent)
        self.setWindowTitle("Hotkey Settings")
        self.resize(680, 360)
        self._global_hotkeys = replace(global_hotkeys)
        self._script_hotkeys = replace(script_hotkeys)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(20, 20, 20, 20)
        layout.setSpacing(16)

        intro = QLabel("Capture keyboard shortcuts for recording, playback, emergency stop, and quick script launch.")
        intro.setWordWrap(True)
        intro.setObjectName("DialogIntro")
        layout.addWidget(intro)

        grid = QGridLayout()
        grid.setHorizontalSpacing(12)
        grid.setVerticalSpacing(12)

        labels = [
            ("Global Start Recording", "start_recording"),
            ("Global Stop / Emergency Stop", "stop_action"),
            ("Global Play / Stop", "toggle_playback"),
            ("Global Pause / Resume", "pause_playback"),
            ("Open Hotkeys", "open_hotkeys"),
            ("Script Quick Run", "quick_run"),
        ]

        self._edits: dict[str, QLineEdit] = {}
        for row, (label, name) in enumerate(labels):
            grid.addWidget(QLabel(label), row, 0)
            current_value = getattr(self._script_hotkeys, name) if name == "quick_run" else getattr(self._global_hotkeys, name)
            edit = HotkeyCaptureEdit(current_value)
            if name == "quick_run":
                edit.setPlaceholderText("Optional")
            self._edits[name] = edit
            grid.addWidget(edit, row, 1)

        layout.addLayout(grid)
        note = QLabel("Click a field and press the shortcut you want. Press Backspace or Delete to clear a hotkey.")
        note.setWordWrap(True)
        note.setObjectName("DialogNote")
        layout.addWidget(note)

        buttons = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        buttons.accepted.connect(self._on_accept)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)

    def _on_accept(self) -> None:
        self._global_hotkeys.start_recording = self._edits["start_recording"].text().strip().lower()
        self._global_hotkeys.stop_action = self._edits["stop_action"].text().strip().lower()
        self._global_hotkeys.toggle_playback = self._edits["toggle_playback"].text().strip().lower()
        self._global_hotkeys.pause_playback = self._edits["pause_playback"].text().strip().lower()
        self._global_hotkeys.open_hotkeys = self._edits["open_hotkeys"].text().strip().lower()
        self._script_hotkeys.quick_run = self._edits["quick_run"].text().strip().lower()

        merged = HotkeyProfile(
            start_recording=self._global_hotkeys.start_recording,
            stop_action=self._global_hotkeys.stop_action,
            toggle_playback=self._global_hotkeys.toggle_playback,
            pause_playback=self._global_hotkeys.pause_playback,
            open_hotkeys=self._global_hotkeys.open_hotkeys,
            quick_run=self._script_hotkeys.quick_run,
        )
        duplicates = find_duplicate_hotkeys(merged)
        if duplicates:
            lines = [f"{combo}: {', '.join(actions)}" for combo, actions in duplicates.items()]
            QMessageBox.warning(self, "Duplicate Hotkeys", "These hotkeys overlap:\n\n" + "\n".join(lines))
            return
        self.accept()

    @property
    def global_hotkeys(self) -> HotkeyProfile:
        return self._global_hotkeys

    @property
    def script_hotkeys(self) -> HotkeyProfile:
        return self._script_hotkeys


class PrePlaybackValidationDialog(QDialog):
    def __init__(
        self,
        recorded_display: DisplaySnapshot,
        current_display: DisplaySnapshot,
        expected_window: str,
        current_window: str,
        loop_duration_seconds: float,
        total_duration_seconds: float | None,
        repeat_count: int,
        parent=None,
    ) -> None:
        super().__init__(parent)
        self.setWindowTitle("Pre-playback Validation")
        self.resize(680, 430)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(24, 24, 24, 24)
        layout.setSpacing(16)

        title = QLabel("Ready to run this automation?")
        title.setStyleSheet("font-size: 20px; font-weight: 700;")
        layout.addWidget(title)

        intro = QLabel(
            "Review the recorded environment before playback. Warnings do not block the run, "
            "but coordinate-based actions may miss their targets if the environment changed."
        )
        intro.setWordWrap(True)
        intro.setObjectName("DialogIntro")
        layout.addWidget(intro)

        grid = QGridLayout()
        grid.setHorizontalSpacing(18)
        grid.setVerticalSpacing(12)
        grid.addWidget(QLabel("Check"), 0, 0)
        grid.addWidget(QLabel("Recorded / Expected"), 0, 1)
        grid.addWidget(QLabel("Current"), 0, 2)
        grid.addWidget(QLabel("Status"), 0, 3)

        display_known = recorded_display.width > 0 and recorded_display.height > 0
        display_match = display_known and recorded_display == current_display
        self._add_check_row(
            grid,
            1,
            "Display layout",
            recorded_display.label,
            current_display.label,
            "MATCH" if display_match else "NOT RECORDED" if not display_known else "CHANGED",
            display_match,
        )

        expected_clean = expected_window.strip()
        current_clean = current_window.strip()
        window_match = bool(expected_clean) and expected_clean.casefold() == current_clean.casefold()
        self._add_check_row(
            grid,
            2,
            "Target window",
            expected_clean or "Not recorded",
            current_clean or "No active title detected",
            "MATCH" if window_match else "NOT RECORDED" if not expected_clean else "CHECK TARGET",
            window_match,
        )

        total_label = "Runs until stopped" if total_duration_seconds is None else format_duration(total_duration_seconds)
        loop_label = format_duration(loop_duration_seconds)
        counter_label = "∞ loops" if repeat_count == 0 else f"{repeat_count} loop(s)"
        self._add_check_row(
            grid,
            3,
            "Estimated duration",
            f"{loop_label} per loop",
            f"{total_label} · {counter_label}",
            "READY",
            True,
        )
        layout.addLayout(grid)

        warning = QLabel(
            "Tip: If the target window is not active, use Start Delay or start playback with the global shortcut "
            "while the target application is focused."
        )
        warning.setWordWrap(True)
        warning.setStyleSheet("color: #F5A524; padding: 10px; border: 1px solid #6A4A13; border-radius: 8px;")
        layout.addWidget(warning)

        buttons = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        run_button = buttons.button(QDialogButtonBox.Ok)
        if run_button is not None:
            run_button.setText("Run Script")
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)

    @staticmethod
    def _add_check_row(
        grid: QGridLayout,
        row: int,
        check: str,
        expected: str,
        current: str,
        status: str,
        success: bool,
    ) -> None:
        grid.addWidget(QLabel(check), row, 0)
        expected_label = QLabel(expected)
        expected_label.setWordWrap(True)
        grid.addWidget(expected_label, row, 1)
        current_label = QLabel(current)
        current_label.setWordWrap(True)
        grid.addWidget(current_label, row, 2)
        status_label = QLabel(status)
        status_label.setStyleSheet(
            f"color: {'#46A758' if success else '#F5A524'}; font-weight: 700;"
        )
        grid.addWidget(status_label, row, 3)


class LogViewerDialog(QDialog):
    def __init__(self, entries: list[dict], parent=None) -> None:
        super().__init__(parent)
        self.setWindowTitle("Run Logs")
        self.resize(1080, 620)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(20, 20, 20, 20)
        layout.setSpacing(16)

        intro = QLabel("Recent automation runs, grouped by block execution and event output.")
        intro.setWordWrap(True)
        intro.setObjectName("DialogIntro")
        layout.addWidget(intro)

        self.table = QTableWidget(0, 6)
        self.table.setHorizontalHeaderLabels(["Timestamp", "Category", "Script", "Block", "Result", "Run Id"])
        self.table.setEditTriggers(QTableWidget.NoEditTriggers)
        self.table.setSelectionBehavior(QTableWidget.SelectRows)
        self.table.verticalHeader().setVisible(False)
        layout.addWidget(self.table)

        self.populate(entries)

        buttons = QDialogButtonBox(QDialogButtonBox.Close)
        buttons.rejected.connect(self.reject)
        buttons.accepted.connect(self.accept)
        layout.addWidget(buttons)

    def populate(self, entries: list[dict]) -> None:
        self.table.setRowCount(0)
        for row, entry in enumerate(entries):
            self.table.insertRow(row)
            self.table.setItem(row, 0, QTableWidgetItem(entry.get("timestamp", "")))
            self.table.setItem(row, 1, QTableWidgetItem(entry.get("category", "")))
            self.table.setItem(row, 2, QTableWidgetItem(entry.get("script", "")))
            self.table.setItem(row, 3, QTableWidgetItem(entry.get("block", "")))
            self.table.setItem(row, 4, QTableWidgetItem(entry.get("result", entry.get("event_type", ""))))
            self.table.setItem(row, 5, QTableWidgetItem(entry.get("run_id", "")))
