from __future__ import annotations

from dataclasses import asdict, dataclass
from typing import Any


@dataclass(frozen=True)
class RunSummary:
    """A local playback result that may optionally be consumed by integrations."""

    run_id: str
    script_id: str
    started_at: str
    finished_at: str
    duration_ms: int
    result: str
    loops_completed: int
    steps_executed: int
    error_code: str | None = None
    payload_version: int = 1

    def as_payload(self, app_version: str, os_version: str) -> dict[str, Any]:
        payload = asdict(self)
        payload["app_version"] = app_version
        payload["os_version"] = os_version
        return payload
