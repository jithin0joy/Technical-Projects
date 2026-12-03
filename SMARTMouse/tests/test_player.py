from __future__ import annotations

import importlib
import sys
import time
import types
import unittest
from unittest.mock import patch

from smartmouse.models import EventBlock, PlaybackOptions, Script, SmartEvent


class _FakeMouseController:
    def __init__(self) -> None:
        self.position = (0, 0)

    def press(self, _button) -> None:
        return None

    def release(self, _button) -> None:
        return None

    def scroll(self, _dx: int, _dy: int) -> None:
        return None


class _FakeKeyboardController:
    def press(self, _key) -> None:
        return None

    def release(self, _key) -> None:
        return None


class _AlwaysReadyEvaluator:
    def evaluate(self, _condition) -> bool:
        return True

    def wait_until(self, _condition, _stop_flag) -> bool:
        return True


class _RunLoggerStub:
    def __init__(self) -> None:
        self.end_calls: list[dict[str, int | str]] = []

    def start_run(self, _script_name: str, _options: dict) -> str:
        return "run-1"

    def log_block(self, *_args, **_kwargs) -> None:
        return None

    def log_event(self, *_args, **_kwargs) -> None:
        return None

    def end_run(self, _run_id: str, _script_name: str, result: str, loops_completed: int, steps_executed: int) -> None:
        self.end_calls.append(
            {
                "result": result,
                "loops_completed": loops_completed,
                "steps_executed": steps_executed,
            }
        )


def _load_player_class():
    fake_keyboard = types.SimpleNamespace(Controller=_FakeKeyboardController, Key=types.SimpleNamespace())
    fake_mouse = types.SimpleNamespace(
        Controller=_FakeMouseController,
        Button=types.SimpleNamespace(left="left", right="right", middle="middle"),
    )
    fake_pynput = types.SimpleNamespace(keyboard=fake_keyboard, mouse=fake_mouse)

    with patch.dict(
        sys.modules,
        {
            "pynput": fake_pynput,
            "pynput.keyboard": fake_keyboard,
            "pynput.mouse": fake_mouse,
        },
    ):
        sys.modules.pop("smartmouse.player", None)
        module = importlib.import_module("smartmouse.player")
        return module.Player


class PlayerRepeatTests(unittest.TestCase):
    def test_event_logging_overhead_does_not_accumulate_into_mouse_timing(self) -> None:
        player_class = _load_player_class()
        clock = {"now": 0.0}

        class SlowLogger(_RunLoggerStub):
            def log_event(self, *_args, **_kwargs) -> None:
                clock["now"] += 0.04

        player = player_class(evaluator=_AlwaysReadyEvaluator(), run_logger=SlowLogger())
        executed_at: list[float] = []
        player._execute_event = lambda _event: executed_at.append(clock["now"])
        block = EventBlock(
            events=[
                SmartEvent(type="mouse_move", time_offset=0.0, x=10, y=20),
                SmartEvent(type="mouse_move", time_offset=0.1, x=20, y=30),
                SmartEvent(type="mouse_move", time_offset=0.2, x=30, y=40),
            ]
        )

        def advance(seconds: float) -> None:
            clock["now"] += seconds

        with (
            patch("smartmouse.player.time.monotonic", side_effect=lambda: clock["now"]),
            patch("smartmouse.player.time.sleep", side_effect=advance),
        ):
            player._execute_block("run-1", Script(), block, PlaybackOptions())

        self.assertEqual([round(value, 3) for value in executed_at], [0.0, 0.1, 0.2])

    def test_each_loop_uses_the_same_relative_mouse_timing(self) -> None:
        player_class = _load_player_class()
        logger = _RunLoggerStub()
        player = player_class(evaluator=_AlwaysReadyEvaluator(), run_logger=logger)
        sleep_calls: list[float] = []

        def complete_immediately(deadline: float) -> tuple[bool, float]:
            sleep_calls.append(deadline)
            return True, deadline

        player._sleep_until = complete_immediately
        script = Script(
            blocks=[
                EventBlock(
                    events=[
                        SmartEvent(type="mouse_move", time_offset=2.0, x=10, y=20),
                        SmartEvent(type="mouse_move", time_offset=2.1, x=20, y=30),
                        SmartEvent(type="mouse_move", time_offset=2.2, x=30, y=40),
                    ]
                )
            ]
        )

        with patch("smartmouse.player.time.monotonic", side_effect=[100.0, 200.0]):
            player._run_script(script, PlaybackOptions(repeat_count=2))

        first_loop = [round(value - 100.0, 3) for value in sleep_calls[:3]]
        second_loop = [round(value - 200.0, 3) for value in sleep_calls[3:]]
        self.assertEqual(first_loop, [0.0, 0.1, 0.2])
        self.assertEqual(second_loop, first_loop)

    def test_play_method_runs_exact_number_of_loops(self) -> None:
        player_class = _load_player_class()
        logger = _RunLoggerStub()
        player = player_class(evaluator=_AlwaysReadyEvaluator(), run_logger=logger)

        executed: list[str] = []
        player._execute_event = lambda event: executed.append(event.type)

        script = Script(blocks=[EventBlock(events=[SmartEvent(type="mouse_move", time_offset=0.0, x=10, y=20)])])
        started = player.play(script, PlaybackOptions(repeat_count=2))

        self.assertTrue(started)
        deadline = time.time() + 3
        while player.is_playing and time.time() < deadline:
            time.sleep(0.01)

        self.assertFalse(player.is_playing)
        self.assertEqual(executed, ["mouse_move", "mouse_move"])
        self.assertEqual(logger.end_calls[-1]["loops_completed"], 2)
        self.assertEqual(logger.end_calls[-1]["result"], "success")

    def test_repeat_count_runs_exact_number_of_loops(self) -> None:
        player_class = _load_player_class()
        logger = _RunLoggerStub()
        player = player_class(evaluator=_AlwaysReadyEvaluator(), run_logger=logger)

        executed: list[str] = []
        player._execute_event = lambda event: executed.append(event.type)

        script = Script(blocks=[EventBlock(events=[SmartEvent(type="mouse_move", time_offset=0.0, x=10, y=20)])])
        player._run_script(script, PlaybackOptions(repeat_count=2))

        self.assertEqual(executed, ["mouse_move", "mouse_move"])
        self.assertEqual(logger.end_calls[-1]["loops_completed"], 2)
        self.assertEqual(logger.end_calls[-1]["result"], "success")

    def test_zero_repeat_count_runs_until_stopped(self) -> None:
        player_class = _load_player_class()
        logger = _RunLoggerStub()
        player = player_class(evaluator=_AlwaysReadyEvaluator(), run_logger=logger)

        executions = {"count": 0}

        def execute_and_stop(event) -> None:
            executions["count"] += 1
            if executions["count"] == 3:
                player.stop()

        player._execute_event = execute_and_stop
        script = Script(blocks=[EventBlock(events=[SmartEvent(type="mouse_move", time_offset=0.0, x=10, y=20)])])
        player._run_script(script, PlaybackOptions(repeat_count=0))

        self.assertEqual(executions["count"], 3)
        self.assertEqual(logger.end_calls[-1]["loops_completed"], 3)
        self.assertEqual(logger.end_calls[-1]["result"], "cancelled")

    def test_completed_playback_emits_privacy_minimal_run_summary(self) -> None:
        player_class = _load_player_class()
        logger = _RunLoggerStub()
        player = player_class(evaluator=_AlwaysReadyEvaluator(), run_logger=logger)
        summaries = []
        player.set_run_summary_callback(summaries.append)
        script = Script(
            script_id="script-telemetry-01",
            name="Sensitive script name",
            blocks=[EventBlock(events=[SmartEvent(type="key_press", time_offset=0.0, key="secret")])],
        )

        player._run_script(script, PlaybackOptions(repeat_count=1))

        self.assertEqual(len(summaries), 1)
        self.assertEqual(summaries[0].script_id, "script-telemetry-01")
        self.assertEqual(summaries[0].result, "SUCCESS")
        self.assertEqual(summaries[0].steps_executed, 1)
        self.assertNotIn("Sensitive", repr(summaries[0]))
        self.assertNotIn("secret", repr(summaries[0]))


if __name__ == "__main__":
    unittest.main()
