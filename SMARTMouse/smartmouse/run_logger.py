from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path
from threading import Lock
from typing import Any
from uuid import uuid4

from smartmouse.settings import app_data_dir


def _utc_now() -> str:
    return datetime.now(tz=timezone.utc).isoformat()


class RunLogger:
    def __init__(self, log_dir: Path | None = None) -> None:
        self.log_dir = log_dir or (app_data_dir() / "logs")
        self.log_dir.mkdir(parents=True, exist_ok=True)
        self._lock = Lock()
        self._redact_existing_logs()

    def _log_path(self) -> Path:
        return self.log_dir / f"run-{datetime.now():%Y%m%d}.jsonl"

    def _write_entry(self, payload: dict[str, Any]) -> None:
        line = json.dumps(self._sanitize_entry(payload), ensure_ascii=True)
        with self._lock:
            with self._log_path().open("a", encoding="utf-8") as handle:
                handle.write(line + "\n")

    def start_run(self, script_name: str, playback_options: dict[str, Any]) -> str:
        run_id = uuid4().hex
        self._write_entry(
            {
                "timestamp": _utc_now(),
                "category": "run_started",
                "run_id": run_id,
                "script": script_name,
                "playback": playback_options,
            }
        )
        return run_id

    def log_block(self, run_id: str, script_name: str, block_name: str, result: str, details: dict[str, Any] | None = None) -> None:
        self._write_entry(
            {
                "timestamp": _utc_now(),
                "category": "block",
                "run_id": run_id,
                "script": script_name,
                "block": block_name,
                "result": result,
                "details": details or {},
            }
        )

    def log_event(self, run_id: str, script_name: str, block_name: str, event_type: str, details: dict[str, Any]) -> None:
        self._write_entry(
            {
                "timestamp": _utc_now(),
                "category": "event",
                "run_id": run_id,
                "script": script_name,
                "block": block_name,
                "event_type": event_type,
                "details": details,
            }
        )

    def end_run(self, run_id: str, script_name: str, result: str, loops_completed: int, steps_executed: int) -> None:
        self._write_entry(
            {
                "timestamp": _utc_now(),
                "category": "run_finished",
                "run_id": run_id,
                "script": script_name,
                "result": result,
                "loops_completed": loops_completed,
                "steps_executed": steps_executed,
            }
        )

    def read_recent_entries(self, limit: int = 300) -> list[dict[str, Any]]:
        files = sorted(self.log_dir.glob("*.jsonl"), reverse=True)
        entries: list[dict[str, Any]] = []
        for file in files:
            for line in reversed(file.read_text(encoding="utf-8").splitlines()):
                if not line.strip():
                    continue
                try:
                    entries.append(self._sanitize_entry(json.loads(line)))
                except json.JSONDecodeError:
                    continue
                if len(entries) >= limit:
                    return entries
        return entries

    @staticmethod
    def _sanitize_entry(payload: dict[str, Any]) -> dict[str, Any]:
        sanitized = dict(payload)
        details = sanitized.get("details")
        if isinstance(details, dict) and "key" in details:
            clean_details = dict(details)
            keyboard_event = str(sanitized.get("event_type", "")).startswith("key_")
            had_keyboard_value = clean_details.get("key") not in {None, ""}
            clean_details.pop("key", None)
            if keyboard_event or had_keyboard_value:
                clean_details["keyboard_input_redacted"] = True
            sanitized["details"] = clean_details
        return sanitized

    def _redact_existing_logs(self) -> None:
        """Remove historical key values so old logs cannot leak through telemetry later."""
        for path in self.log_dir.glob("*.jsonl"):
            original_lines = path.read_text(encoding="utf-8").splitlines()
            rewritten: list[str] = []
            changed = False
            for line in original_lines:
                if not line.strip():
                    continue
                try:
                    payload = json.loads(line)
                except json.JSONDecodeError:
                    rewritten.append(line)
                    continue
                sanitized = self._sanitize_entry(payload)
                changed = changed or sanitized != payload
                rewritten.append(json.dumps(sanitized, ensure_ascii=True))
            if changed:
                temporary = path.with_suffix(path.suffix + ".tmp")
                temporary.write_text("\n".join(rewritten) + ("\n" if rewritten else ""), encoding="utf-8")
                temporary.replace(path)
