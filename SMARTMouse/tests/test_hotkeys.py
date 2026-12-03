from __future__ import annotations

import unittest

from pynput import keyboard

from smartmouse.hotkeys import hotkey_to_pynput, normalize_hotkey
from smartmouse.models import HotkeyProfile


class HotkeyTests(unittest.TestCase):
    def test_normalize_hotkey_orders_modifiers(self) -> None:
        self.assertEqual(normalize_hotkey("alt+ctrl+r"), "ctrl+alt+r")

    def test_normalize_hotkey_keeps_special_keys(self) -> None:
        self.assertEqual(normalize_hotkey("Ctrl+Alt+Space"), "ctrl+alt+space")

    def test_hotkey_is_convertible_for_pynput(self) -> None:
        combo = hotkey_to_pynput("ctrl+alt+r")
        self.assertEqual(combo, "<ctrl>+<alt>+r")
        self.assertTrue(keyboard.HotKey.parse(combo))

    def test_space_hotkey_is_convertible_for_pynput(self) -> None:
        combo = hotkey_to_pynput(HotkeyProfile().pause_playback)
        self.assertEqual(combo, "<ctrl>+<alt>+<space>")
        self.assertTrue(keyboard.HotKey.parse(combo))


if __name__ == "__main__":
    unittest.main()
