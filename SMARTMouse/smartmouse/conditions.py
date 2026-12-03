from __future__ import annotations

import time
from dataclasses import dataclass
from threading import Event as ThreadEvent
from typing import Callable

from smartmouse.models import ConditionDescriptor
from smartmouse.platform import get_platform_adapter


def _normalize_hex(value: str) -> str:
    cleaned = (value or "").strip().lstrip("#")
    if len(cleaned) != 6:
        return "000000"
    return cleaned.upper()


def _hex_to_rgb(value: str) -> tuple[int, int, int]:
    clean = _normalize_hex(value)
    return int(clean[0:2], 16), int(clean[2:4], 16), int(clean[4:6], 16)


def _within_tolerance(actual: str, expected: str, tolerance: int) -> bool:
    ar, ag, ab = _hex_to_rgb(actual)
    er, eg, eb = _hex_to_rgb(expected)
    return all(abs(a - e) <= tolerance for a, e in ((ar, er), (ag, eg), (ab, eb)))


def get_pixel_color(x: int, y: int) -> str:
    return get_platform_adapter().get_pixel_color(x, y)


def get_active_window_title() -> str:
    return get_platform_adapter().get_active_window_title()


@dataclass
class ConditionProvider:
    pixel_reader: Callable[[int, int], str] = get_pixel_color
    window_reader: Callable[[], str] = get_active_window_title


class ConditionEvaluator:
    def __init__(self, provider: ConditionProvider | None = None) -> None:
        self.provider = provider or ConditionProvider()

    def evaluate(self, condition: ConditionDescriptor) -> bool:
        if condition.kind == "none":
            return True

        if condition.kind in {"pixel_color", "wait_for_pixel"}:
            if condition.pixel_x is None or condition.pixel_y is None:
                return False
            actual = self.provider.pixel_reader(condition.pixel_x, condition.pixel_y)
            matched = _within_tolerance(actual, condition.expected_color, condition.tolerance)
        elif condition.kind in {"window_title", "wait_for_window"}:
            current = self.provider.window_reader()
            expected = condition.window_title or ""
            if condition.window_match == "exact":
                matched = current.strip().lower() == expected.strip().lower()
            else:
                matched = expected.strip().lower() in current.strip().lower()
        else:
            matched = True

        return not matched if condition.invert else matched

    def wait_until(self, condition: ConditionDescriptor, stop_flag: ThreadEvent | None = None) -> bool:
        if condition.kind == "none":
            return True

        timeout = max(condition.timeout_ms, 0) / 1000.0
        poll = max(condition.poll_interval_ms, 25) / 1000.0
        started = time.monotonic()

        while True:
            if stop_flag and stop_flag.is_set():
                return False
            if self.evaluate(condition):
                return True
            if timeout and (time.monotonic() - started) >= timeout:
                return False
            time.sleep(poll)
