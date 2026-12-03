from __future__ import annotations

import unittest
from threading import Event as ThreadEvent

from smartmouse.conditions import ConditionEvaluator, ConditionProvider
from smartmouse.models import ConditionDescriptor


class ConditionTests(unittest.TestCase):
    def test_pixel_color_condition_matches(self) -> None:
        evaluator = ConditionEvaluator(ConditionProvider(pixel_reader=lambda x, y: "#AA0000", window_reader=lambda: ""))
        condition = ConditionDescriptor(kind="pixel_color", pixel_x=100, pixel_y=200, expected_color="#AA0001", tolerance=1)
        self.assertTrue(evaluator.evaluate(condition))

    def test_window_title_wait_condition(self) -> None:
        calls = {"count": 0}

        def window_reader() -> str:
            calls["count"] += 1
            return "Payroll Console" if calls["count"] > 1 else "Loading"

        evaluator = ConditionEvaluator(ConditionProvider(pixel_reader=lambda x, y: "#000000", window_reader=window_reader))
        condition = ConditionDescriptor(kind="wait_for_window", window_title="Payroll", timeout_ms=200, poll_interval_ms=25)
        self.assertTrue(evaluator.wait_until(condition, ThreadEvent()))


if __name__ == "__main__":
    unittest.main()
