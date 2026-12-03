from __future__ import annotations

import time
from dataclasses import replace
from datetime import datetime, timezone
from threading import Event as ThreadEvent
from threading import Lock, Thread
from typing import Callable, Optional

from pynput import keyboard, mouse

from smartmouse.conditions import ConditionEvaluator
from smartmouse.models import EventBlock, PlaybackOptions, Script, SmartEvent
from smartmouse.run_logger import RunLogger
from smartmouse.run_summary import RunSummary


StatusCallback = Callable[[str], None]


class Player:
    def __init__(self, evaluator: ConditionEvaluator | None = None, run_logger: RunLogger | None = None) -> None:
        self._mouse = mouse.Controller()
        self._keyboard = keyboard.Controller()
        self._evaluator = evaluator or ConditionEvaluator()
        self._logger = run_logger or RunLogger()
        self._stop_flag = ThreadEvent()
        self._pause_flag = ThreadEvent()
        self._thread: Thread | None = None
        self._lock = Lock()
        self._current_loop = 0
        self._total_loops = 0
        self._steps_executed = 0
        self._status = "Idle"
        self._on_status: StatusCallback | None = None
        self._on_finished: Callable[[str], None] | None = None
        self._on_run_summary: Callable[[RunSummary], None] | None = None

    @property
    def is_playing(self) -> bool:
        return self._thread is not None and self._thread.is_alive()

    @property
    def is_paused(self) -> bool:
        return self._pause_flag.is_set()

    @property
    def current_loop(self) -> int:
        return self._current_loop

    @property
    def total_loops(self) -> int:
        return self._total_loops

    @property
    def steps_executed(self) -> int:
        return self._steps_executed

    def set_callbacks(self, on_status: StatusCallback | None, on_finished: Callable[[str], None] | None) -> None:
        self._on_status = on_status
        self._on_finished = on_finished

    def set_run_summary_callback(self, callback: Callable[[RunSummary], None] | None) -> None:
        self._on_run_summary = callback

    def play(self, script: Script, options: PlaybackOptions) -> bool:
        if self.is_playing:
            return False

        frozen_options = replace(options)
        self._stop_flag.clear()
        self._pause_flag.clear()
        self._current_loop = 0
        self._steps_executed = 0
        self._total_loops = frozen_options.repeat_count if frozen_options.repeat_count > 0 else 0
        self._thread = Thread(target=self._run_script, args=(script, frozen_options), daemon=True)
        self._thread.start()
        return True

    def stop(self) -> None:
        self._stop_flag.set()
        self._pause_flag.clear()

    def pause(self) -> None:
        if self.is_playing:
            self._pause_flag.set()
            self._set_status("Paused")

    def resume(self) -> None:
        if self.is_playing:
            self._pause_flag.clear()
            self._set_status("Playing")

    def _set_status(self, value: str) -> None:
        with self._lock:
            self._status = value
        if self._on_status:
            self._on_status(value)

    def _run_script(self, script: Script, options: PlaybackOptions) -> None:
        loops_completed = 0
        result = "success"
        error_code: str | None = None
        started_at = datetime.now(timezone.utc)
        started_monotonic = time.perf_counter()
        run_id = self._logger.start_run(script.name, options.__dict__)
        try:
            if options.start_delay_ms > 0 and not self._sleep_ms(options.start_delay_ms):
                result = "cancelled"
                return

            total_loops = options.repeat_count if options.repeat_count > 0 else float("inf")
            while loops_completed < total_loops and not self._stop_flag.is_set():
                self._current_loop = loops_completed + 1
                label_total = "∞" if total_loops == float("inf") else str(int(total_loops))
                self._set_status(f"Playing ({self._current_loop}/{label_total})")
                handled_fallbacks: set[str] = set()

                for block in script.blocks:
                    if self._stop_flag.is_set():
                        result = "cancelled"
                        break
                    if block.id in handled_fallbacks or not block.enabled:
                        continue

                    should_run = self._should_execute_block(script, block)
                    if should_run:
                        self._logger.log_block(run_id, script.name, block.name, "executed")
                        self._execute_block(run_id, script, block, options)
                    else:
                        self._logger.log_block(run_id, script.name, block.name, "skipped", {"condition": block.condition.__dict__})
                        fallback = self._find_block(script, block.fallback_block_id)
                        if fallback and fallback.enabled:
                            handled_fallbacks.add(fallback.id)
                            self._logger.log_block(run_id, script.name, fallback.name, "fallback")
                            self._execute_block(run_id, script, fallback, options)

                loops_completed += 1
                if self._stop_flag.is_set():
                    result = "cancelled"
                    break
                if loops_completed < total_loops and options.delay_between_loops_ms > 0:
                    if not self._sleep_ms(options.delay_between_loops_ms):
                        result = "cancelled"
                        break
        except Exception as exc:
            result = f"failed: {exc}"
            error_code = f"player.{type(exc).__name__}"
        finally:
            finished_at = datetime.now(timezone.utc)
            self._logger.end_run(run_id, script.name, result, loops_completed, self._steps_executed)
            if self._on_run_summary:
                summary = RunSummary(
                    run_id=run_id,
                    script_id=script.script_id,
                    started_at=started_at.isoformat(timespec="milliseconds"),
                    finished_at=finished_at.isoformat(timespec="milliseconds"),
                    duration_ms=max(0, round((time.perf_counter() - started_monotonic) * 1000)),
                    result=(
                        "CANCELLED"
                        if result == "cancelled"
                        else "FAILED"
                        if result.startswith("failed")
                        else "SUCCESS"
                    ),
                    loops_completed=loops_completed,
                    steps_executed=self._steps_executed,
                    error_code=error_code,
                )
                try:
                    self._on_run_summary(summary)
                except Exception:
                    # Telemetry is best-effort and must never affect playback completion.
                    pass
            self._set_status("Idle")
            if self._on_finished:
                self._on_finished(result)

    def _should_execute_block(self, script: Script, block: EventBlock) -> bool:
        condition = block.condition
        if condition.kind == "none":
            return True
        if condition.kind.startswith("wait_") or condition.behavior == "wait":
            return self._evaluator.wait_until(condition, self._stop_flag)
        return self._evaluator.evaluate(condition)

    def _execute_block(self, run_id: str, script: Script, block: EventBlock, options: PlaybackOptions) -> None:
        events = sorted(block.events, key=lambda item: item.time_offset)
        if not events:
            return

        # Event offsets are relative to the first recorded event in each block.
        # Using the raw first offset after loop one made later loops replay the
        # recorder's initial idle time, so loop two and beyond appeared slower.
        previous_time = events[0].time_offset
        deadline = time.monotonic()
        for event_index, event in enumerate(events):
            if self._stop_flag.is_set():
                return
            if options.use_fixed_delay and self._steps_executed > 0:
                if not self._sleep_ms(options.fixed_delay_ms):
                    return
                deadline = time.monotonic()
            elif event.type == "delay":
                deadline += max(event.delay_ms, 0) / 1000.0
                completed, deadline = self._sleep_until(deadline)
                if not completed:
                    return
            else:
                delta_seconds = 0.0 if event_index == 0 else max(
                    (event.time_offset - previous_time) / max(options.speed_multiplier, 0.1),
                    0.0,
                )
                deadline += delta_seconds
                completed, deadline = self._sleep_until(deadline)
                if not completed:
                    return

            self._execute_event(event)
            previous_time = event.time_offset
            self._steps_executed += 1
            self._logger.log_event(
                run_id,
                script.name,
                block.name,
                event.type,
                {
                    "time_offset": event.time_offset,
                    "delay_ms": event.delay_ms,
                    "x": event.x,
                    "y": event.y,
                    "dx": event.dx,
                    "dy": event.dy,
                    "button": event.button,
                    "pressed": event.pressed,
                    "key": event.key,
                },
            )

    def _sleep_ms(self, milliseconds: int) -> bool:
        completed, _ = self._sleep_until(time.monotonic() + (max(milliseconds, 0) / 1000.0))
        return completed

    def _sleep_until(self, deadline: float) -> tuple[bool, float]:
        """Wait until an absolute deadline without accumulating execution overhead."""
        while True:
            if self._stop_flag.is_set():
                return False, deadline
            paused_for = self._wait_if_paused()
            deadline += paused_for
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                return True, deadline
            time.sleep(min(0.01, remaining))

    def _wait_if_paused(self) -> float:
        if not self._pause_flag.is_set():
            return 0.0
        paused_at = time.monotonic()
        while self._pause_flag.is_set() and not self._stop_flag.is_set():
            time.sleep(0.05)
        return time.monotonic() - paused_at

    def _execute_event(self, event: SmartEvent) -> None:
        if event.type == "mouse_move" and event.x is not None and event.y is not None:
            self._mouse.position = (event.x, event.y)
        elif event.type == "mouse_click":
            button = self._button_from_name(event.button)
            if button is None:
                return
            if event.x is not None and event.y is not None:
                self._mouse.position = (event.x, event.y)
            if event.pressed:
                self._mouse.press(button)
            else:
                self._mouse.release(button)
        elif event.type == "mouse_scroll":
            self._mouse.scroll(event.dx or 0, event.dy or 0)
        elif event.type == "key_press" and event.key:
            self._keyboard.press(self._key_from_string(event.key))
        elif event.type == "key_release" and event.key:
            self._keyboard.release(self._key_from_string(event.key))

    @staticmethod
    def _button_from_name(name: Optional[str]) -> Optional[mouse.Button]:
        value = (name or "").lower()
        if value == "left":
            return mouse.Button.left
        if value == "right":
            return mouse.Button.right
        if value == "middle":
            return mouse.Button.middle
        return None

    @staticmethod
    def _key_from_string(value: str):
        if len(value) == 1:
            return value
        if value.startswith("Key."):
            attr = value.split(".", 1)[1]
            return getattr(keyboard.Key, attr, value)
        return value

    @staticmethod
    def _find_block(script: Script, block_id: str | None) -> EventBlock | None:
        if not block_id:
            return None
        for block in script.blocks:
            if block.id == block_id:
                return block
        return None
