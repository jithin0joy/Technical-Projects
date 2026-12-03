from __future__ import annotations

import importlib
import os
import sys
import time
import types
import tempfile
from pathlib import Path
from contextlib import ExitStack
import unittest
from unittest.mock import patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtWidgets import QApplication
from PySide6.QtCore import QItemSelectionModel, QEvent

from smartmouse.models import SmartEvent, EventBlock


class _FakeMouseController:
    def __init__(self) -> None:
        self.position = (0, 0)

    def press(self, _button) -> None:
        return None

    def release(self, _button) -> None:
        return None

    def scroll(self, _dx: int, _dy: int) -> None:
        return None


class _FakeKeyboardController:
    def press(self, _key) -> None:
        return None

    def release(self, _key) -> None:
        return None


class _FakeListener:
    def __init__(self, *args, **kwargs) -> None:
        self._args = args
        self._kwargs = kwargs

    def start(self) -> None:
        return None

    def stop(self) -> None:
        return None

    def canonical(self, key):
        return key


class _FakeHotKey:
    def __init__(self, _parsed, callback) -> None:
        self.callback = callback

    @staticmethod
    def parse(value: str):
        return value

    def press(self, _canonical) -> None:
        return None

    def release(self, _canonical) -> None:
        return None


def _load_v2_window_class():
    fake_keyboard = types.SimpleNamespace(
        Controller=_FakeKeyboardController,
        Listener=_FakeListener,
        HotKey=_FakeHotKey,
        Key=types.SimpleNamespace(),
        KeyCode=types.SimpleNamespace(),
    )
    fake_mouse = types.SimpleNamespace(
        Controller=_FakeMouseController,
        Listener=_FakeListener,
        Button=types.SimpleNamespace(left="left", right="right", middle="middle"),
    )
    fake_pynput = types.SimpleNamespace(keyboard=fake_keyboard, mouse=fake_mouse)

    with patch.dict(
        sys.modules,
        {
            "pynput": fake_pynput,
            "pynput.keyboard": fake_keyboard,
            "pynput.mouse": fake_mouse,
        },
    ):
        for name in (
            "smartmouse.player",
            "smartmouse.recorder",
            "smartmouse.hotkeys",
            "smartmouse.ui.main_window",
        ):
            sys.modules.pop(name, None)
        module = importlib.import_module("smartmouse.ui.main_window")
        module.SmartMouseWindow._setup_tray = lambda self: None
        # patch.dict restores sys.modules on exit, including modules imported
        # inside it. Keep application modules addressable so subsequent mocks
        # patch the same module objects used by this window (not a fresh import).
        app_modules = {name: value for name, value in sys.modules.items()
                       if name.startswith("smartmouse.")}
    sys.modules.update(app_modules)
    return module.SmartMouseWindow


class _DummyPlayer:
    def __init__(self) -> None:
        self.is_playing = False
        self.is_paused = False
        self.current_loop = 0
        self.total_loops = 0
        self.steps_executed = 0
        self.play_calls: list[tuple[object, object]] = []

    def play(self, script, options) -> bool:
        self.play_calls.append((script, options))
        return True

    def stop(self) -> None:
        return None

    def pause(self) -> None:
        self.is_paused = True

    def resume(self) -> None:
        self.is_paused = False


class SmartMouseWindowTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls._app = QApplication.instance() or QApplication([])
        cls.window_class = _load_v2_window_class()
        cls.window_class._confirm_preplay_validation = lambda self: True

    def setUp(self) -> None:
        self.test_context = ExitStack()
        self.addCleanup(self.test_context.close)
        temp_dir = self.test_context.enter_context(tempfile.TemporaryDirectory())
        self.test_context.enter_context(patch("smartmouse.settings.app_data_dir", return_value=Path(temp_dir)))
        self.test_context.enter_context(patch("smartmouse.run_logger.app_data_dir", return_value=Path(temp_dir)))
        self.window = self.window_class()
        self.window.player = _DummyPlayer()
        self.window.current_script.blocks[0].events = [
            SmartEvent(type="mouse_move", time_offset=0.0, x=10, y=20),
            SmartEvent(type="mouse_click", time_offset=1.0, x=30, y=40, button="left", pressed=True),
            SmartEvent(type="key_press", time_offset=2.0, key="a"),
        ]
        self.window._refresh_all()

    def tearDown(self) -> None:
        self.window.timer.stop()
        self.window.close()
        self.window.deleteLater()
        QApplication.sendPostedEvents(None, QEvent.DeferredDelete)

    def test_repeat_count_syncs_from_ui_to_playback(self) -> None:
        self.window.repeat_spin.setValue(3)
        self.window.on_play()

        self.assertEqual(len(self.window.player.play_calls), 1)
        _script, options = self.window.player.play_calls[0]
        self.assertEqual(options.repeat_count, 3)
        self.assertEqual(self.window.current_script.playback.repeat_count, 3)

    def test_disabled_confirmation_bypasses_dialog_for_buttons_and_hotkey(self) -> None:
        self.window.settings.confirm_before_playback = False
        with patch.object(self.window, "_confirm_preplay_validation") as confirmation:
            self.window.btn_play.click()
            self.window.btn_landing_play.click()
            self.window.ui_queue.put(("action", "play"))
            self.window._process_ui_queue()
        confirmation.assert_not_called()
        self.assertEqual(len(self.window.player.play_calls), 3)

    def test_enabled_confirmation_can_cancel_hotkey(self) -> None:
        self.window.settings.confirm_before_playback = True
        with patch.object(self.window, "_confirm_preplay_validation", return_value=False) as confirmation:
            self.window.ui_queue.put(("action", "play"))
            self.window._process_ui_queue()
        confirmation.assert_called_once()
        self.assertEqual(self.window.player.play_calls, [])

    def test_move_selected_rows_appends_and_cancel_changes_nothing(self) -> None:
        source = self.window.current_script.blocks[0]
        originals = list(source.events)
        destination = EventBlock(name="Destination", events=[SmartEvent(time_offset=5)])
        self.window.current_script.blocks.append(destination)
        selection = self.window.events_table.selectionModel()
        selection.clearSelection()
        for row in (0, 2):
            selection.select(self.window.events_table.model().index(row, 0),
                             QItemSelectionModel.Select | QItemSelectionModel.Rows)
        self.assertEqual(len(selection.selectedRows()), 2)
        with patch("smartmouse.ui.main_window.MoveStepsDialog") as dialog:
            dialog.return_value.exec.return_value = False
            self.window.on_move_to_block()
            self.assertEqual(source.events, originals)
            dialog.return_value.exec.return_value = True
            dialog.return_value.destination_combo.currentData.return_value = destination.id
            self.window.on_move_to_block()
        self.assertEqual(source.events, [originals[1]])
        self.assertEqual(destination.events[1:], [originals[0], originals[2]])
        self.assertEqual([e.time_offset for e in destination.events], [5, 5, 7])

    def test_move_is_blocked_during_playback(self) -> None:
        self.window.player.is_playing = True
        with patch("smartmouse.ui.main_window.QMessageBox.information") as message, \
                patch("smartmouse.ui.main_window.MoveStepsDialog") as dialog:
            self.window.on_move_to_block()
        message.assert_called_once()
        dialog.assert_not_called()

    def test_recording_indicator_is_visible_and_shows_stop_hotkey(self) -> None:
        self.window.recorder._recording = True

        self.window._update_runtime_status()

        self.assertEqual(self.window.runtime_indicator.mode, "recording")
        self.assertIn("RECORDING", self.window.runtime_indicator.label.text())
        self.assertIn("CTRL+ALT+S", self.window.runtime_indicator.label.text())

    def test_playback_indicator_shows_current_loop_and_total(self) -> None:
        self.window.player.is_playing = True
        self.window.player.current_loop = 3
        self.window.player.total_loops = 7

        self.window._update_runtime_status()

        self.assertEqual(self.window.runtime_indicator.mode, "playing")
        self.assertIn("Loop 3 of 7", self.window.runtime_indicator.label.text())

    def test_infinite_playback_indicator_uses_infinity_counter(self) -> None:
        self.window.player.is_playing = True
        self.window.player.current_loop = 4
        self.window.player.total_loops = 0

        self.window._update_runtime_status()

        self.assertIn("Loop 4 of ∞", self.window.runtime_indicator.label.text())

    def test_stop_hotkey_events_are_not_added_to_recorded_block(self) -> None:
        block = self.window.current_script.blocks[0]
        original_count = len(block.events)
        self.window._recording_block_id = block.id
        self.window.recorder._recording = True
        self.window.recorder._events = [
            SmartEvent(type="key_press", time_offset=0.1, key="x"),
            SmartEvent(type="key_release", time_offset=0.2, key="x"),
            SmartEvent(type="key_press", time_offset=1.0, key="Key.ctrl_l"),
            SmartEvent(type="key_press", time_offset=1.1, key="Key.alt_l"),
            SmartEvent(type="key_press", time_offset=1.2, key="s"),
        ]

        self.window.on_stop(from_hotkey=True)

        added = block.events[original_count:]
        self.assertEqual([(event.type, event.key) for event in added], [("key_press", "x"), ("key_release", "x")])

    def test_hotkey_queue_uses_filtered_stop_path(self) -> None:
        calls: list[bool] = []
        self.window.on_stop = lambda from_hotkey=False: calls.append(from_hotkey)
        self.window.ui_queue.put(("action", "stop_hotkey"))

        self.window._process_ui_queue()

        self.assertEqual(calls, [True])

    def test_start_hotkey_passes_recording_mode_and_exclusion_to_recorder(self) -> None:
        captured: dict[str, str] = {}
        self.window.recording_mode_combo.setCurrentIndex(self.window.recording_mode_combo.findData("mouse"))
        self.window.recorder.start = lambda mode, excluded_start_hotkey: captured.update(
            mode=mode, excluded_start_hotkey=excluded_start_hotkey
        )

        self.window.on_record(from_hotkey=True)

        self.assertEqual(captured["mode"], "mouse")
        self.assertEqual(captured["excluded_start_hotkey"], self.window.settings.global_hotkeys.start_recording)

    def test_empty_keyboard_only_recording_resets_to_both_with_explanation(self) -> None:
        self.window.recording_mode_combo.setCurrentIndex(
            self.window.recording_mode_combo.findData("keyboard")
        )

        with patch("smartmouse.ui.main_window.QMessageBox.warning") as warning:
            self.window.on_record()
            self.window.on_stop()

        self.assertEqual(self.window.recording_mode_combo.currentData(), "both")
        self.assertEqual(self.window.settings.recording_mode, "both")
        self.assertIn("Keyboard only", warning.call_args.args[2])
        self.assertIn("reset to Mouse + Keyboard", warning.call_args.args[2])

    def test_hud_position_selection_is_applied_and_remembered(self) -> None:
        self.window.hud_position_combo.setCurrentIndex(self.window.hud_position_combo.findData("bottom_left"))
        self.window._on_hud_position_changed()

        self.assertEqual(self.window.settings.hud_position, "bottom_left")
        self.assertEqual(self.window.runtime_indicator.position, "bottom_left")

    def test_cancelled_preplay_validation_does_not_start_player(self) -> None:
        self.window._confirm_preplay_validation = lambda: False

        self.window.on_play()

        self.assertEqual(self.window.player.play_calls, [])

    def test_typed_repeat_count_syncs_before_play(self) -> None:
        line_edit = self.window.repeat_spin.lineEdit()
        self.assertIsNotNone(line_edit)
        line_edit.setText("2")

        self.window.on_play()

        self.assertEqual(len(self.window.player.play_calls), 1)
        _script, options = self.window.player.play_calls[0]
        self.assertEqual(options.repeat_count, 2)
        self.assertEqual(self.window.current_script.playback.repeat_count, 2)

    def test_localized_edition_has_no_telemetry_controls_or_worker(self) -> None:
        with patch.dict(os.environ, {"SMARTMOUSE_EDITION": "localized"}):
            localized = self.window_class()
            try:
                self.assertEqual(localized.windowTitle(), "SmartMouse")
                self.assertTrue(localized.localized_edition)
                self.assertIsNone(localized.telemetry)
                self.assertIsNone(localized.btn_telemetry)
                self.assertIsNone(localized.btn_landing_telemetry)
            finally:
                localized.close()

    def test_blank_repeat_count_matches_main_app_behavior(self) -> None:
        line_edit = self.window.repeat_spin.lineEdit()
        self.assertIsNotNone(line_edit)
        line_edit.clear()

        self.window._sync_script_from_ui()

        self.assertEqual(self.window.current_script.playback.repeat_count, 0)

    def test_live_player_repeats_exact_number_of_loops_from_ui(self) -> None:
        live_window = self.window_class()
        try:
            executed: list[str] = []
            live_window.current_script.blocks[0].events = [SmartEvent(type="mouse_move", time_offset=0.0, x=10, y=20)]
            live_window.player._execute_event = lambda event: executed.append(event.type)
            live_window._refresh_all()

            line_edit = live_window.repeat_spin.lineEdit()
            self.assertIsNotNone(line_edit)
            line_edit.setText("2")

            live_window.on_play()

            deadline = time.time() + 3
            while live_window.player.is_playing and time.time() < deadline:
                QApplication.processEvents()
                time.sleep(0.01)

            self.assertFalse(live_window.player.is_playing)
            self.assertEqual(executed, ["mouse_move", "mouse_move"])
            self.assertEqual(live_window.current_script.playback.repeat_count, 2)
        finally:
            live_window.close()

    def test_main_and_landing_play_buttons_share_behavior(self) -> None:
        self.window.repeat_spin.setValue(2)
        self.window.btn_play.click()
        self.window.btn_landing_play.click()

        self.assertEqual(len(self.window.player.play_calls), 2)
        self.assertEqual(self.window.player.play_calls[0][1].repeat_count, 2)
        self.assertEqual(self.window.player.play_calls[1][1].repeat_count, 2)

    def test_pause_button_toggles_resume_when_player_is_paused(self) -> None:
        self.window.player.is_playing = True
        self.window.on_pause()

        self.assertTrue(self.window.player.is_paused)

        self.window.player.is_playing = False
        self.window._update_runtime_status()
        self.assertTrue(self.window.btn_pause.isEnabled())
        self.assertTrue(self.window.btn_landing_pause.isEnabled())

        self.window.on_pause()

        self.assertFalse(self.window.player.is_paused)

    def test_hotkey_pause_then_button_resume_continues_playback(self) -> None:
        live_window = self.window_class()
        try:
            executed: list[str] = []
            live_window.current_script.blocks[0].events = [
                SmartEvent(type="delay", time_offset=0.0, delay_ms=800),
                SmartEvent(type="mouse_move", time_offset=1.0, x=10, y=20),
            ]
            live_window.player._execute_event = lambda event: executed.append(event.type)
            live_window._refresh_all()

            live_window.on_play()
            time.sleep(0.15)
            live_window.ui_queue.put(("action", "pause"))
            live_window._process_ui_queue()

            self.assertTrue(live_window.player.is_paused)
            self.assertTrue(live_window.btn_pause.isEnabled())

            live_window.btn_pause.click()

            deadline = time.time() + 3
            while live_window.player.is_playing and time.time() < deadline:
                QApplication.processEvents()
                time.sleep(0.02)

            self.assertFalse(live_window.player.is_playing)
            self.assertFalse(live_window.player.is_paused)
            self.assertEqual(executed, ["delay", "mouse_move"])
        finally:
            live_window.close()

    def test_delete_event_uses_selected_row(self) -> None:
        self.window.selected_event_id = self.window.current_script.blocks[0].events[0].id
        self.window.events_table.selectRow(1)

        self.window.on_delete_event()

        remaining_types = [event.type for event in self.window.current_script.blocks[0].events]
        self.assertEqual(remaining_types, ["mouse_move", "key_press"])

    def test_delete_event_keeps_next_visible_row_selected(self) -> None:
        target_id = self.window.current_script.blocks[0].events[1].id
        expected_next_id = self.window.current_script.blocks[0].events[2].id
        self.window.selected_event_id = target_id
        self.window.events_table.selectRow(1)

        self.window.on_delete_event()

        self.assertEqual(self.window.selected_event_id, expected_next_id)
        self.assertEqual(self.window.events_table.currentRow(), 1)

    def test_delete_event_preserves_scroll_position(self) -> None:
        self.window.current_script.blocks[0].events = [
            SmartEvent(type="mouse_move", time_offset=float(index), x=index, y=index)
            for index in range(40)
        ]
        self.window._refresh_all()
        self.window.show()
        self.window.events_table.setMinimumHeight(120)
        QApplication.processEvents()

        scroll_bar = self.window.events_table.verticalScrollBar()
        self.assertGreater(scroll_bar.maximum(), 0)
        scroll_bar.setValue(max(1, scroll_bar.maximum() // 2))
        previous_scroll = scroll_bar.value()
        self.window.events_table.selectRow(20)
        QApplication.processEvents()

        self.window.on_delete_event()

        self.assertGreater(self.window.events_table.verticalScrollBar().value(), 0)
        self.assertLessEqual(
            abs(self.window.events_table.verticalScrollBar().value() - previous_scroll),
            self.window.events_table.verticalHeader().defaultSectionSize(),
        )

    def test_duplicate_event_uses_selected_row(self) -> None:
        self.window.selected_event_id = self.window.current_script.blocks[0].events[0].id
        self.window.events_table.selectRow(1)

        self.window.on_duplicate_event()

        events = self.window.current_script.blocks[0].events
        self.assertEqual(len(events), 4)
        duplicates = [event for event in events if event.type == "mouse_click"]
        self.assertEqual(len(duplicates), 2)

    def test_move_event_uses_selected_row(self) -> None:
        self.window.selected_event_id = self.window.current_script.blocks[0].events[0].id
        self.window.events_table.selectRow(1)

        self.window.on_move_event(-1)

        ordered_types = [event.type for event in self.window._ordered_events()]
        self.assertEqual(ordered_types, ["mouse_click", "mouse_move", "key_press"])


if __name__ == "__main__":
    unittest.main()
