from __future__ import annotations

import importlib
import sys
import types
import unittest
from unittest.mock import patch

from smartmouse.models import SmartEvent


class _FakeKeyCode:
    def __init__(self, char=None, vk=None) -> None:
        self.char = char
        self.vk = vk

    def __str__(self) -> str:
        return f"KeyCode(char={self.char!r}, vk={self.vk!r})"


class _FakeSpecialKey:
    def __init__(self, name: str) -> None:
        self.name = name
        self.char = None
        self.vk = None

    def __str__(self) -> str:
        return f"Key.{self.name}"


def _load_recorder_class():
    fake_keyboard = types.SimpleNamespace(Key=types.SimpleNamespace(), KeyCode=_FakeKeyCode, Listener=object)
    fake_mouse = types.SimpleNamespace(Listener=object, Button=types.SimpleNamespace())
    fake_pynput = types.SimpleNamespace(keyboard=fake_keyboard, mouse=fake_mouse)

    with patch.dict(
        sys.modules,
        {
            "pynput": fake_pynput,
            "pynput.keyboard": fake_keyboard,
            "pynput.mouse": fake_mouse,
        },
    ):
        sys.modules.pop("smartmouse.recorder", None)
        module = importlib.import_module("smartmouse.recorder")
        return module.Recorder


class RecorderTests(unittest.TestCase):
    def test_recording_mode_rejects_unknown_value(self) -> None:
        recorder_class = _load_recorder_class()
        with self.assertRaises(ValueError):
            recorder_class().start(mode="screen")

    def test_mouse_only_mode_ignores_keyboard_callbacks(self) -> None:
        recorder_class = _load_recorder_class()
        recorder = recorder_class()
        recorder._recording = True
        recorder._mode = "mouse"

        recorder._on_press(_FakeKeyCode(char="a", vk=65))
        recorder._on_release(_FakeKeyCode(char="a", vk=65))

        self.assertEqual(recorder._events, [])

    def test_keyboard_only_mode_ignores_mouse_callbacks(self) -> None:
        recorder_class = _load_recorder_class()
        recorder = recorder_class()
        recorder._recording = True
        recorder._mode = "keyboard"

        recorder._on_move(10, 20)
        recorder._on_click(10, 20, types.SimpleNamespace(__str__=lambda _self: "Button.left"), True)
        recorder._on_scroll(10, 20, 0, 1)

        self.assertEqual(recorder._events, [])

    def test_start_shortcut_releases_are_not_recorded(self) -> None:
        recorder_class = _load_recorder_class()
        recorder = recorder_class()
        recorder._recording = True
        recorder._mode = "both"
        recorder._initial_hotkey_releases = {"ctrl", "alt", "r"}
        recorder._initial_hotkey_deadline = 100.0

        with patch("smartmouse.recorder.time.perf_counter", return_value=1.0):
            recorder._on_release(_FakeSpecialKey("ctrl_l"))
            recorder._on_release(_FakeSpecialKey("alt_l"))
            recorder._on_release(_FakeKeyCode(char="r", vk=82))

        self.assertEqual(recorder._events, [])

    def test_stop_hotkey_is_removed_from_recorded_events(self) -> None:
        recorder_class = _load_recorder_class()
        events = [
            SmartEvent(type="key_press", time_offset=0.1, key="a"),
            SmartEvent(type="key_release", time_offset=0.2, key="a"),
            SmartEvent(type="key_press", time_offset=1.0, key="Key.ctrl_l"),
            SmartEvent(type="key_press", time_offset=1.1, key="Key.alt_l"),
            SmartEvent(type="key_press", time_offset=1.2, key="s"),
            SmartEvent(type="key_release", time_offset=1.3, key="s"),
            SmartEvent(type="key_release", time_offset=1.4, key="Key.alt_l"),
            SmartEvent(type="key_release", time_offset=1.5, key="Key.ctrl_l"),
        ]

        cleaned = recorder_class._without_trailing_hotkey(events, "ctrl+alt+s")

        self.assertEqual([(event.type, event.key) for event in cleaned], [("key_press", "a"), ("key_release", "a")])

    def test_incomplete_hotkey_does_not_remove_legitimate_keys(self) -> None:
        recorder_class = _load_recorder_class()
        events = [
            SmartEvent(type="key_press", time_offset=0.1, key="s"),
            SmartEvent(type="key_release", time_offset=0.2, key="s"),
        ]

        self.assertEqual(recorder_class._without_trailing_hotkey(events, "ctrl+alt+s"), events)

    def test_hotkey_cleanup_trims_events_captured_during_ui_queue_delay(self) -> None:
        recorder_class = _load_recorder_class()
        events = [
            SmartEvent(type="mouse_click", time_offset=0.1, x=10, y=20, button="left", pressed=True),
            SmartEvent(type="key_press", time_offset=2.0, key="Key.ctrl"),
            SmartEvent(type="key_press", time_offset=2.1, key="Key.alt"),
            SmartEvent(type="key_press", time_offset=2.2, key="s"),
            SmartEvent(type="mouse_move", time_offset=2.3, x=50, y=60),
        ]

        cleaned = recorder_class._without_trailing_hotkey(events, "ctrl+alt+s")

        self.assertEqual(len(cleaned), 1)
        self.assertEqual(cleaned[0].type, "mouse_click")

    def test_ctrl_combo_control_character_maps_to_letter(self) -> None:
        recorder_class = _load_recorder_class()
        self.assertEqual(recorder_class._key_to_string(_FakeKeyCode(char="\x03", vk=67)), "c")

    def test_virtual_key_maps_when_character_is_missing(self) -> None:
        recorder_class = _load_recorder_class()
        self.assertEqual(recorder_class._key_to_string(_FakeKeyCode(char=None, vk=86)), "v")

    def test_regular_character_is_normalized(self) -> None:
        recorder_class = _load_recorder_class()
        self.assertEqual(recorder_class._key_to_string(_FakeKeyCode(char="A", vk=65)), "a")


if __name__ == "__main__":
    unittest.main()
