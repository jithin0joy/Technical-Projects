from __future__ import annotations

from dataclasses import dataclass

from smartmouse.models import Script


@dataclass(frozen=True)
class DisplaySnapshot:
    width: int
    height: int
    screen_count: int

    @property
    def label(self) -> str:
        if self.width <= 0 or self.height <= 0:
            return "Unknown"
        suffix = "display" if self.screen_count == 1 else "displays"
        return f"{self.width} × {self.height} ({self.screen_count} {suffix})"


def estimate_loop_duration_seconds(script: Script) -> float:
    options = script.playback
    enabled_events = [
        sorted(block.events, key=lambda event: event.time_offset)
        for block in script.blocks
        if block.enabled and block.events
    ]
    if options.use_fixed_delay:
        event_count = sum(len(events) for events in enabled_events)
        return max(event_count - 1, 0) * max(options.fixed_delay_ms, 0) / 1000.0

    duration = 0.0
    speed = max(options.speed_multiplier, 0.1)
    for events in enabled_events:
        previous_time = events[0].time_offset
        for index, event in enumerate(events):
            if event.type == "delay":
                duration += max(event.delay_ms, 0) / 1000.0
            elif index > 0:
                duration += max(event.time_offset - previous_time, 0.0) / speed
            previous_time = event.time_offset
    return duration


def estimate_total_duration_seconds(script: Script) -> float | None:
    repeat_count = script.playback.repeat_count
    if repeat_count == 0:
        return None
    loop_duration = estimate_loop_duration_seconds(script)
    if script.playback.use_fixed_delay:
        event_count = sum(len(block.events) for block in script.blocks if block.enabled)
        later_loop_duration = event_count * max(script.playback.fixed_delay_ms, 0) / 1000.0
    else:
        later_loop_duration = loop_duration
    return (
        max(script.playback.start_delay_ms, 0) / 1000.0
        + loop_duration
        + later_loop_duration * max(repeat_count - 1, 0)
        + max(repeat_count - 1, 0) * max(script.playback.delay_between_loops_ms, 0) / 1000.0
    )


def format_duration(seconds: float) -> str:
    seconds = max(seconds, 0.0)
    if seconds < 60:
        return f"{seconds:.1f} seconds"
    minutes, remaining = divmod(int(round(seconds)), 60)
    if minutes < 60:
        return f"{minutes}m {remaining:02d}s"
    hours, minutes = divmod(minutes, 60)
    return f"{hours}h {minutes:02d}m"
