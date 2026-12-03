from __future__ import annotations

import math
import time

from pynput import keyboard, mouse

from smartmouse.models import SmartEvent
from smartmouse.platform import get_platform_adapter


_MODIFIER_ALIASES = {
    "ctrl": "ctrl",
    "ctrl_l": "ctrl",
    "ctrl_r": "ctrl",
    "control": "ctrl",
    "alt": "alt",
    "alt_l": "alt",
    "alt_r": "alt",
    "alt_gr": "alt",
    "shift": "shift",
    "shift_l": "shift",
    "shift_r": "shift",
    "cmd": "cmd",
    "cmd_l": "cmd",
    "cmd_r": "cmd",
    "win": "cmd",
    "windows": "cmd",
}


class Recorder:
    def __init__(self) -> None:
        self._mouse_listener: mouse.Listener | None = None
        self._keyboard_listener: keyboard.Listener | None = None
        self._start_time = 0.0
        self._events: list[SmartEvent] = []
        self._recording = False
        self._last_move_time = 0.0
        self._last_position: tuple[int, int] | None = None
        self._mode = "both"
        self._initial_hotkey_releases: set[str] = set()
        self._initial_hotkey_deadline = 0.0
        self.recording_target_window = ""

    @property
    def is_recording(self) -> bool:
        return self._recording

    def start(self, mode: str = "both", excluded_start_hotkey: str = "") -> None:
        if self._recording:
            return
        if mode not in {"both", "mouse", "keyboard"}:
            raise ValueError(f"Unsupported recording mode: {mode}")
        self._events = []
        self._recording = True
        self._mode = mode
        self._start_time = time.perf_counter()
        self._last_move_time = 0.0
        self._last_position = None
        self.recording_target_window = ""
        self._initial_hotkey_releases = {
            self._canonical_key(token) for token in excluded_start_hotkey.split("+") if token.strip()
        }
        self._initial_hotkey_deadline = self._start_time + 2.0

        if mode in {"both", "mouse"}:
            self._mouse_listener = mouse.Listener(
                on_move=self._on_move,
                on_click=self._on_click,
                on_scroll=self._on_scroll,
            )
            self._mouse_listener.start()
        if mode in {"both", "keyboard"}:
            self._keyboard_listener = keyboard.Listener(
                on_press=self._on_press,
                on_release=self._on_release,
            )
            self._keyboard_listener.start()

    def stop(self, excluded_hotkey: str = "") -> list[SmartEvent]:
        if not self._recording:
            return []
        self._recording = False
        if self._mouse_listener:
            self._mouse_listener.stop()
            self._mouse_listener = None
        if self._keyboard_listener:
            self._keyboard_listener.stop()
            self._keyboard_listener = None
        events = list(self._events)
        if excluded_hotkey:
            events = self._without_trailing_hotkey(events, excluded_hotkey)
        return events

    @classmethod
    def _without_trailing_hotkey(cls, events: list[SmartEvent], hotkey: str) -> list[SmartEvent]:
        """Remove the shortcut used to stop recording and anything after it.

        The global hotkey callback is processed by the UI queue, so modifier
        releases can arrive after the shortcut has already fired. We locate a
        complete trailing activation and trim from its first modifier press.
        """
        tokens = [cls._canonical_key(token) for token in hotkey.split("+") if token.strip()]
        tokens = [token for token in tokens if token]
        if not tokens or not events:
            return events

        trigger = tokens[-1]
        trigger_index = next(
            (
                index
                for index in range(len(events) - 1, -1, -1)
                if events[index].type == "key_press" and cls._canonical_key(events[index].key or "") == trigger
            ),
            None,
        )
        if trigger_index is None:
            return events

        trigger_time = events[trigger_index].time_offset
        activation_indices = [trigger_index]
        for modifier in tokens[:-1]:
            modifier_index = next(
                (
                    index
                    for index in range(trigger_index - 1, -1, -1)
                    if events[index].type == "key_press"
                    and cls._canonical_key(events[index].key or "") == modifier
                    and trigger_time - events[index].time_offset <= 5.0
                ),
                None,
            )
            if modifier_index is None:
                return events
            activation_indices.append(modifier_index)

        return events[: min(activation_indices)]

    @staticmethod
    def _canonical_key(value: str) -> str:
        token = (value or "").strip().lower().replace(" ", "_")
        if token.startswith("key."):
            token = token.split(".", 1)[1]
        return _MODIFIER_ALIASES.get(token, token)

    def _now(self) -> float:
        return round(time.perf_counter() - self._start_time, 4)

    def _append_event(self, event: SmartEvent) -> None:
        if self._recording:
            if not self._events:
                self.recording_target_window = get_platform_adapter().get_active_window_title()
            self._events.append(event)

    def _on_move(self, x: int, y: int) -> None:
        if not self._recording or self._mode not in {"both", "mouse"}:
            return

        now = self._now()
        if self._last_position is not None:
            distance = math.dist(self._last_position, (x, y))
            if distance < 2 and (now - self._last_move_time) < 0.03:
                return

        self._last_move_time = now
        self._last_position = (int(x), int(y))
        self._append_event(SmartEvent(type="mouse_move", time_offset=now, x=int(x), y=int(y)))

    def _on_click(self, x: int, y: int, button: mouse.Button, pressed: bool) -> None:
        if self._mode not in {"both", "mouse"}:
            return
        self._append_event(
            SmartEvent(
                type="mouse_click",
                time_offset=self._now(),
                x=int(x),
                y=int(y),
                button=str(button).split(".")[-1],
                pressed=bool(pressed),
            )
        )

    def _on_scroll(self, x: int, y: int, dx: int, dy: int) -> None:
        if self._mode not in {"both", "mouse"}:
            return
        self._append_event(
            SmartEvent(
                type="mouse_scroll",
                time_offset=self._now(),
                x=int(x),
                y=int(y),
                dx=int(dx),
                dy=int(dy),
            )
        )

    def _on_press(self, key: keyboard.Key | keyboard.KeyCode) -> None:
        if self._mode not in {"both", "keyboard"}:
            return
        self._expire_initial_hotkey_filter()
        self._append_event(
            SmartEvent(
                type="key_press",
                time_offset=self._now(),
                key=self._key_to_string(key),
            )
        )

    def _on_release(self, key: keyboard.Key | keyboard.KeyCode) -> None:
        if self._mode not in {"both", "keyboard"}:
            return
        token = self._canonical_key(self._key_to_string(key))
        if time.perf_counter() <= self._initial_hotkey_deadline and token in self._initial_hotkey_releases:
            self._initial_hotkey_releases.discard(token)
            return
        self._expire_initial_hotkey_filter()
        self._append_event(
            SmartEvent(
                type="key_release",
                time_offset=self._now(),
                key=self._key_to_string(key),
            )
        )

    def _expire_initial_hotkey_filter(self) -> None:
        if time.perf_counter() > self._initial_hotkey_deadline:
            self._initial_hotkey_releases.clear()

    @staticmethod
    def _key_to_string(key: keyboard.Key | keyboard.KeyCode) -> str:
        char = getattr(key, "char", None)
        if isinstance(char, str) and char:
            if char.isprintable():
                return char.lower()
            control_char = Recorder._control_char_to_key(char)
            if control_char:
                return control_char

        vk = getattr(key, "vk", None)
        vk_key = Recorder._vk_to_key(vk)
        if vk_key:
            return vk_key
        return str(key)

    @staticmethod
    def _control_char_to_key(value: str) -> str:
        if len(value) != 1:
            return ""
        code = ord(value)
        if 1 <= code <= 26:
            return chr(code + 96)
        control_map = {
            27: "[",
            28: "\\",
            29: "]",
            30: "^",
            31: "_",
        }
        return control_map.get(code, "")

    @staticmethod
    def _vk_to_key(value: int | None) -> str:
        if value is None:
            return ""
        if 48 <= value <= 57:
            return chr(value)
        if 65 <= value <= 90:
            return chr(value).lower()
        punctuation = {
            186: ";",
            187: "=",
            188: ",",
            189: "-",
            190: ".",
            191: "/",
            192: "`",
            219: "[",
            220: "\\",
            221: "]",
            222: "'",
        }
        return punctuation.get(value, "")
