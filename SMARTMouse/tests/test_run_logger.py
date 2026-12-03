from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

from smartmouse.run_logger import RunLogger


class RunLoggerPrivacyTests(unittest.TestCase):
    def test_keyboard_values_are_not_written_to_logs(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            logger = RunLogger(Path(temp_dir))
            logger.log_event("run-1", "Script", "Block", "key_press", {"key": "secret", "time_offset": 1.0})
            raw = logger._log_path().read_text(encoding="utf-8")
            entry = json.loads(raw)

        self.assertNotIn("secret", raw)
        self.assertNotIn("key", entry["details"])
        self.assertTrue(entry["details"]["keyboard_input_redacted"])

    def test_existing_keyboard_logs_are_scrubbed(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            path = Path(temp_dir) / "run-20260101.jsonl"
            path.write_text(
                json.dumps(
                    {
                        "category": "event",
                        "event_type": "key_press",
                        "details": {"key": "password-character", "time_offset": 0.2},
                    }
                )
                + "\n",
                encoding="utf-8",
            )

            logger = RunLogger(Path(temp_dir))
            raw = path.read_text(encoding="utf-8")
            entries = logger.read_recent_entries()

        self.assertNotIn("password-character", raw)
        self.assertNotIn("key", entries[0]["details"])
        self.assertTrue(entries[0]["details"]["keyboard_input_redacted"])


if __name__ == "__main__":
    unittest.main()
