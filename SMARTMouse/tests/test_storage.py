from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from smartmouse.models import EventBlock, Script, SmartEvent
from smartmouse.storage import load_script, save_script, script_from_dict


class StorageTests(unittest.TestCase):
    def test_storage_round_trip(self) -> None:
        script = Script(
            name="Round Trip",
            description="Storage check",
            tags=["qa", "automation"],
            recorded_display_width=1920,
            recorded_display_height=1080,
            recorded_screen_count=1,
            recorded_target_window="Finance Console",
            blocks=[
                EventBlock(
                    name="Main",
                    events=[
                        SmartEvent(type="mouse_move", time_offset=0.1, x=10, y=20),
                        SmartEvent(type="delay", time_offset=0.2, delay_ms=250),
                    ],
                )
            ],
        )
        with tempfile.TemporaryDirectory() as temp_dir:
            target = Path(temp_dir) / "sample.smscript"
            save_script(script, target)
            loaded = load_script(target)
        self.assertEqual(loaded.name, script.name)
        self.assertEqual(loaded.script_id, script.script_id)
        self.assertEqual(loaded.tags, script.tags)
        self.assertEqual(loaded.blocks[0].events[1].delay_ms, 250)
        self.assertEqual(loaded.recorded_display_width, 1920)
        self.assertEqual(loaded.recorded_target_window, "Finance Console")

    def test_legacy_script_is_migrated(self) -> None:
        legacy = {
            "name": "Legacy",
            "description": "Older format",
            "events": [{"type": "key_press", "time": 0.5, "key": "a"}],
        }
        migrated = script_from_dict(legacy)
        self.assertTrue(migrated.blocks)
        self.assertEqual(migrated.blocks[0].events[0].type, "key_press")
        self.assertGreaterEqual(len(migrated.script_id), 8)


if __name__ == "__main__":
    unittest.main()
