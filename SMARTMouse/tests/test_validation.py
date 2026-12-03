from __future__ import annotations

import unittest

from smartmouse.models import EventBlock, PlaybackOptions, Script, SmartEvent
from smartmouse.validation import estimate_loop_duration_seconds, estimate_total_duration_seconds, format_duration


class PlaybackValidationTests(unittest.TestCase):
    def test_estimates_recorded_timing_and_repeats(self) -> None:
        script = Script(
            blocks=[
                EventBlock(
                    events=[
                        SmartEvent(type="mouse_move", time_offset=1.0),
                        SmartEvent(type="mouse_move", time_offset=2.0),
                        SmartEvent(type="delay", time_offset=2.1, delay_ms=500),
                    ]
                )
            ],
            playback=PlaybackOptions(repeat_count=3, start_delay_ms=1000, delay_between_loops_ms=250),
        )

        self.assertAlmostEqual(estimate_loop_duration_seconds(script), 1.5)
        self.assertAlmostEqual(estimate_total_duration_seconds(script), 6.0)

    def test_infinite_run_has_no_total_duration(self) -> None:
        script = Script(playback=PlaybackOptions(repeat_count=0))
        self.assertIsNone(estimate_total_duration_seconds(script))

    def test_fixed_delay_counts_the_first_event_only_on_later_loops(self) -> None:
        script = Script(
            blocks=[EventBlock(events=[SmartEvent(), SmartEvent(), SmartEvent()])],
            playback=PlaybackOptions(repeat_count=2, use_fixed_delay=True, fixed_delay_ms=100),
        )
        self.assertAlmostEqual(estimate_loop_duration_seconds(script), 0.2)
        self.assertAlmostEqual(estimate_total_duration_seconds(script), 0.5)

    def test_duration_formatting(self) -> None:
        self.assertEqual(format_duration(5.25), "5.2 seconds")
        self.assertEqual(format_duration(125), "2m 05s")


if __name__ == "__main__":
    unittest.main()
