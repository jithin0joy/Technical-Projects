from __future__ import annotations

from collections.abc import Callable

from pynput import keyboard

from smartmouse.models import HotkeyProfile

MODIFIER_ORDER = ("ctrl", "alt", "shift", "cmd")
TOKEN_ALIASES = {
    "control": "ctrl",
    "option": "alt",
    "meta": "cmd",
    "super": "cmd",
    "win": "cmd",
    "windows": "cmd",
    "return": "enter",
    "escape": "esc",
    "pageup": "page_up",
    "pagedown": "page_down",
    "capslock": "caps_lock",
    "numlock": "num_lock",
    "scrolllock": "scroll_lock",
    "spacebar": "space",
}
PYNPUT_SPECIAL_KEYS = {
    "ctrl": "ctrl",
    "alt": "alt",
    "shift": "shift",
    "cmd": "cmd",
    "space": "space",
    "tab": "tab",
    "enter": "enter",
    "esc": "esc",
    "backspace": "backspace",
    "delete": "delete",
    "insert": "insert",
    "home": "home",
    "end": "end",
    "page_up": "page_up",
    "page_down": "page_down",
    "left": "left",
    "right": "right",
    "up": "up",
    "down": "down",
    "caps_lock": "caps_lock",
    "num_lock": "num_lock",
    "scroll_lock": "scroll_lock",
}


def _normalize_token(token: str) -> str:
    normalized = token.strip().lower().replace(" ", "_")
    if normalized.startswith("key."):
        normalized = normalized.split(".", 1)[1]
    return TOKEN_ALIASES.get(normalized, normalized)


def normalize_hotkey(value: str) -> str:
    modifiers: list[str] = []
    primary: list[str] = []
    for token in value.split("+"):
        normalized = _normalize_token(token)
        if not normalized:
            continue
        if normalized in MODIFIER_ORDER:
            if normalized not in modifiers:
                modifiers.append(normalized)
        elif normalized not in primary:
            primary.append(normalized)

    ordered_modifiers = sorted(modifiers, key=MODIFIER_ORDER.index)
    return "+".join([*ordered_modifiers, *primary])


def hotkey_to_pynput(value: str) -> str:
    normalized = normalize_hotkey(value)
    if not normalized:
        return ""

    parts: list[str] = []
    for token in normalized.split("+"):
        mapped = PYNPUT_SPECIAL_KEYS.get(token)
        if mapped:
            parts.append(f"<{mapped}>")
        elif len(token) == 1:
            parts.append(token)
        elif token.startswith("f") and token[1:].isdigit():
            parts.append(f"<{token}>")
        else:
            parts.append(f"<{token}>")
    return "+".join(parts)


def find_duplicate_hotkeys(profile: HotkeyProfile) -> dict[str, list[str]]:
    values: dict[str, list[str]] = {}
    for action, combo in profile.__dict__.items():
        normalized = normalize_hotkey(combo)
        if not normalized:
            continue
        values.setdefault(normalized, []).append(action)
    return {combo: actions for combo, actions in values.items() if len(actions) > 1}


class HotkeyManager:
    def __init__(self) -> None:
        self._listener: keyboard.Listener | None = None
        self._bindings: list[keyboard.HotKey] = []

    def start(self) -> None:
        if self._listener:
            return
        self._listener = keyboard.Listener(on_press=self._on_press, on_release=self._on_release)
        self._listener.start()

    def stop(self) -> None:
        if self._listener:
            self._listener.stop()
            self._listener = None

    def update_bindings(self, bindings: dict[str, Callable[[], None]]) -> None:
        self._bindings = []
        for combo, callback in bindings.items():
            pynput_combo = hotkey_to_pynput(combo)
            if not pynput_combo:
                continue
            try:
                parsed = keyboard.HotKey.parse(pynput_combo)
            except ValueError:
                continue
            self._bindings.append(keyboard.HotKey(parsed, callback))

    def _on_press(self, key: keyboard.Key | keyboard.KeyCode) -> None:
        canonical = self._canonical(key)
        if canonical is None:
            return
        for binding in list(self._bindings):
            binding.press(canonical)

    def _on_release(self, key: keyboard.Key | keyboard.KeyCode) -> None:
        canonical = self._canonical(key)
        if canonical is None:
            return
        for binding in list(self._bindings):
            binding.release(canonical)

    def _canonical(self, key: keyboard.Key | keyboard.KeyCode):
        if self._listener is None:
            return None
        return self._listener.canonical(key)
