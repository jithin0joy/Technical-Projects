from __future__ import annotations

import tempfile
import unittest
from pathlib import Path
import os
from unittest.mock import patch

from smartmouse.settings import AppSettings, load_settings, save_settings


class SettingsTests(unittest.TestCase):
    def test_recording_mode_hud_preferences_round_trip(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            target = Path(temp_dir) / "settings.json"
            with patch("smartmouse.settings.settings_file", return_value=target):
                save_settings(AppSettings(recording_mode="keyboard", hud_position="bottom_right", hud_visible=False))
                loaded = load_settings()

        self.assertEqual(loaded.recording_mode, "keyboard")
        self.assertEqual(loaded.hud_position, "bottom_right")
        self.assertFalse(loaded.hud_visible)

    def test_legacy_unconfirmed_recording_mode_resets_to_both_once(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            target = Path(temp_dir) / "settings.json"
            target.write_text('{"recording_mode": "keyboard"}', encoding="utf-8")
            with patch("smartmouse.settings.settings_file", return_value=target):
                loaded = load_settings()
                save_settings(loaded)
                loaded_again = load_settings()

        self.assertEqual(loaded.recording_mode, "both")
        self.assertTrue(loaded.recording_mode_confirmed)
        self.assertEqual(loaded_again.recording_mode, "both")
        self.assertTrue(loaded.confirm_before_playback)

    def test_corrupt_settings_fall_back_to_defaults(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            target = Path(temp_dir) / "settings.json"
            target.write_text("{not valid json", encoding="utf-8")
            with patch("smartmouse.settings.settings_file", return_value=target):
                loaded = load_settings()

        self.assertEqual(loaded.recording_mode, "both")
        self.assertEqual(loaded.hud_position, "top_right")

    def test_playback_confirmation_round_trip(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            target = Path(temp_dir) / "settings.json"
            settings = AppSettings(confirm_before_playback=False)
            with patch("smartmouse.settings.settings_file", return_value=target):
                save_settings(settings)
                loaded = load_settings()

            serialized = target.read_text(encoding="utf-8")

        self.assertFalse(loaded.confirm_before_playback)
        self.assertNotIn("device_token", serialized)
        self.assertNotIn("enrollment_code", serialized)

    def test_localized_settings_omit_all_telemetry_fields(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            target = Path(temp_dir) / "settings.json"
            target.write_text('{"telemetry_enabled":true,"recording_mode":"both"}', encoding="utf-8")
            with patch.dict(os.environ, {"SMARTMOUSE_EDITION": "localized"}), patch(
                "smartmouse.settings.settings_file", return_value=target
            ):
                save_settings(load_settings())

            serialized = target.read_text(encoding="utf-8")

        self.assertNotIn("telemetry_", serialized)


if __name__ == "__main__":
    unittest.main()
