from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Optional
from uuid import uuid4


EVENT_TYPES = (
    "mouse_move",
    "mouse_click",
    "mouse_scroll",
    "key_press",
    "key_release",
    "delay",
)

CONDITION_TYPES = (
    "none",
    "pixel_color",
    "window_title",
    "wait_for_pixel",
    "wait_for_window",
)


def utc_now_iso() -> str:
    return datetime.now(tz=timezone.utc).isoformat()


def new_id() -> str:
    return uuid4().hex


@dataclass
class ConditionDescriptor:
    kind: str = "none"
    behavior: str = "skip"
    invert: bool = False
    timeout_ms: int = 5000
    poll_interval_ms: int = 200
    pixel_x: Optional[int] = None
    pixel_y: Optional[int] = None
    expected_color: str = "#FFFFFF"
    tolerance: int = 10
    window_title: str = ""
    window_match: str = "contains"


@dataclass
class SmartEvent:
    id: str = field(default_factory=new_id)
    type: str = "mouse_move"
    time_offset: float = 0.0
    delay_ms: int = 0
    x: Optional[int] = None
    y: Optional[int] = None
    dx: Optional[int] = None
    dy: Optional[int] = None
    button: Optional[str] = None
    pressed: Optional[bool] = None
    key: Optional[str] = None


@dataclass
class EventBlock:
    id: str = field(default_factory=new_id)
    name: str = "Main Block"
    enabled: bool = True
    notes: str = ""
    condition: ConditionDescriptor = field(default_factory=ConditionDescriptor)
    fallback_block_id: Optional[str] = None
    events: list[SmartEvent] = field(default_factory=list)


@dataclass
class PlaybackOptions:
    repeat_count: int = 1
    speed_multiplier: float = 1.0
    start_delay_ms: int = 0
    delay_between_loops_ms: int = 0
    use_fixed_delay: bool = False
    fixed_delay_ms: int = 100


@dataclass
class HotkeyProfile:
    start_recording: str = "ctrl+alt+r"
    stop_action: str = "ctrl+alt+s"
    toggle_playback: str = "ctrl+alt+p"
    pause_playback: str = "ctrl+alt+space"
    open_hotkeys: str = "ctrl+alt+h"
    quick_run: str = ""


@dataclass
class Script:
    script_id: str = field(default_factory=new_id)
    name: str = "Untitled SmartMouse Script"
    description: str = ""
    tags: list[str] = field(default_factory=list)
    created_at: str = field(default_factory=utc_now_iso)
    updated_at: str = field(default_factory=utc_now_iso)
    recorded_display_width: int = 0
    recorded_display_height: int = 0
    recorded_screen_count: int = 0
    recorded_target_window: str = ""
    blocks: list[EventBlock] = field(default_factory=list)
    playback: PlaybackOptions = field(default_factory=PlaybackOptions)
    hotkeys: HotkeyProfile = field(default_factory=HotkeyProfile)


def create_default_script() -> Script:
    return Script(blocks=[EventBlock(name="Main Block")])
