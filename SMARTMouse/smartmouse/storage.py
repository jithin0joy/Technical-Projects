from __future__ import annotations

import json
from dataclasses import asdict
from pathlib import Path
from typing import Any

from smartmouse.models import (
    ConditionDescriptor,
    EventBlock,
    HotkeyProfile,
    PlaybackOptions,
    Script,
    SmartEvent,
    create_default_script,
    utc_now_iso,
)


def _condition_from_dict(data: dict[str, Any] | None) -> ConditionDescriptor:
    payload = data or {}
    return ConditionDescriptor(
        kind=payload.get("kind", "none"),
        behavior=payload.get("behavior", "skip"),
        invert=bool(payload.get("invert", False)),
        timeout_ms=int(payload.get("timeout_ms", 5000)),
        poll_interval_ms=int(payload.get("poll_interval_ms", 200)),
        pixel_x=payload.get("pixel_x"),
        pixel_y=payload.get("pixel_y"),
        expected_color=payload.get("expected_color", "#FFFFFF"),
        tolerance=int(payload.get("tolerance", 10)),
        window_title=payload.get("window_title", ""),
        window_match=payload.get("window_match", "contains"),
    )


def _event_from_dict(data: dict[str, Any]) -> SmartEvent:
    return SmartEvent(
        id=data.get("id") or SmartEvent().id,
        type=data.get("type", "mouse_move"),
        time_offset=float(data.get("time_offset", data.get("time", 0.0))),
        delay_ms=int(data.get("delay_ms", 0)),
        x=data.get("x"),
        y=data.get("y"),
        dx=data.get("dx"),
        dy=data.get("dy"),
        button=data.get("button"),
        pressed=data.get("pressed"),
        key=data.get("key"),
    )


def _block_from_dict(data: dict[str, Any]) -> EventBlock:
    return EventBlock(
        id=data.get("id") or EventBlock().id,
        name=data.get("name", "Block"),
        enabled=bool(data.get("enabled", True)),
        notes=data.get("notes", ""),
        condition=_condition_from_dict(data.get("condition")),
        fallback_block_id=data.get("fallback_block_id"),
        events=[_event_from_dict(item) for item in data.get("events", [])],
    )


def script_to_dict(script: Script) -> dict[str, Any]:
    script.updated_at = utc_now_iso()
    return asdict(script)


def script_from_dict(data: dict[str, Any]) -> Script:
    if "blocks" not in data and "events" in data:
        legacy = create_default_script()
        legacy.script_id = data.get("script_id") or legacy.script_id
        legacy.name = data.get("name", legacy.name)
        legacy.description = data.get("description", "")
        legacy.tags = data.get("tags", [])
        legacy.created_at = data.get("created_at", data.get("created", legacy.created_at))
        legacy.updated_at = data.get("updated_at", legacy.updated_at)
        legacy.blocks[0].events = [_event_from_dict(item) for item in data.get("events", [])]
        return legacy

    tags = data.get("tags", [])
    if isinstance(tags, str):
        tags = [item.strip() for item in tags.split(",") if item.strip()]

    playback_data = data.get("playback", {})
    hotkey_data = data.get("hotkeys", {})

    return Script(
        script_id=data.get("script_id") or create_default_script().script_id,
        name=data.get("name", "Untitled SMARTMouse Script"),
        description=data.get("description", ""),
        tags=tags,
        created_at=data.get("created_at", utc_now_iso()),
        updated_at=data.get("updated_at", utc_now_iso()),
        recorded_display_width=int(data.get("recorded_display_width", 0)),
        recorded_display_height=int(data.get("recorded_display_height", 0)),
        recorded_screen_count=int(data.get("recorded_screen_count", 0)),
        recorded_target_window=data.get("recorded_target_window", ""),
        blocks=[_block_from_dict(item) for item in data.get("blocks", [])] or create_default_script().blocks,
        playback=PlaybackOptions(
            repeat_count=int(playback_data.get("repeat_count", 1)),
            speed_multiplier=float(playback_data.get("speed_multiplier", 1.0)),
            start_delay_ms=int(playback_data.get("start_delay_ms", 0)),
            delay_between_loops_ms=int(playback_data.get("delay_between_loops_ms", 0)),
            use_fixed_delay=bool(playback_data.get("use_fixed_delay", False)),
            fixed_delay_ms=int(playback_data.get("fixed_delay_ms", 100)),
        ),
        hotkeys=HotkeyProfile(
            start_recording=hotkey_data.get("start_recording", "ctrl+alt+r"),
            stop_action=hotkey_data.get("stop_action", "ctrl+alt+s"),
            toggle_playback=hotkey_data.get("toggle_playback", "ctrl+alt+p"),
            pause_playback=hotkey_data.get("pause_playback", "ctrl+alt+space"),
            open_hotkeys=hotkey_data.get("open_hotkeys", "ctrl+alt+h"),
            quick_run=hotkey_data.get("quick_run", ""),
        ),
    )


def save_script(script: Script, path: str | Path) -> None:
    payload = script_to_dict(script)
    target = Path(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(json.dumps(payload, indent=2), encoding="utf-8")


def load_script(path: str | Path) -> Script:
    payload = json.loads(Path(path).read_text(encoding="utf-8"))
    return script_from_dict(payload)
