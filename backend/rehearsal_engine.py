# SPDX-FileCopyrightText: 2026 ORNel
# SPDX-License-Identifier: GPL-3.0-only
"""Run a bounded, simulated scene. The live macro engine is never imported."""
from __future__ import annotations

import math
import time
from collections import Counter
from collections.abc import Callable, Mapping, Sequence
from dataclasses import replace

from backend.rehearsal_model import (
    AssertionResult, InitialState, Instruction, MacroSnapshot, Point, Program,
    RehearsalState, RunLimits, RunResult, Scalar, ScenarioVersion, StepRef,
    StepScope, TraceEvent,
)

_UNITS = {
    **dict.fromkeys(("ms", "밀리초", "millisecond", "milliseconds", "msec", "msecs"), 1),
    **dict.fromkeys(("", "s", "sec", "secs", "second", "seconds", "초"), 1_000),
    **dict.fromkeys(("m", "min", "mins", "minute", "minutes", "분"), 60_000),
    **dict.fromkeys(("h", "hr", "hrs", "hour", "hours", "시간"), 3_600_000),
}
# Right Alt can be AltGr or a Hangul toggle, so it has no plain Alt fallback here.
_MODIFIERS = {"left ctrl": "ctrl", "right ctrl": "ctrl", "left alt": "alt"}
# keyboard sends unsided modifiers with the first scan code, which is the left side.
_MODIFIER_ALIASES = {
    "control": "left ctrl", "ctrl": "left ctrl", "left control": "left ctrl",
    "right control": "right ctrl", "alt": "left alt",
}
_SCENE_KEYS = {"c", "v", "tab"}
_MAX_COMPILED = 2_000
_MICROSECONDS_PER_MILLISECOND = 1_000


def _microseconds(value: object, unit: object = "ms", *, speed: float = 1.0) -> int:
    multiplier = _UNITS.get(str(unit or "").strip().lower())
    if multiplier is None or isinstance(value, bool):
        raise ValueError("time")
    number = float(value) * multiplier / speed
    if not math.isfinite(number) or number < 0 or number > 86_400_000:
        raise ValueError("time")
    return round(number * _MICROSECONDS_PER_MILLISECOND)


def _as_milliseconds(microseconds: int) -> int | float:
    milliseconds, remainder = divmod(microseconds, _MICROSECONDS_PER_MILLISECOND)
    return milliseconds if not remainder else microseconds / _MICROSECONDS_PER_MILLISECOND


def _saved_integer(value: object) -> int | None:
    if isinstance(value, bool):
        return None
    try:
        number = int(value)
    except (TypeError, ValueError, OverflowError):
        return None
    if isinstance(value, float) and value != number:
        return None
    return number


def _saved_point(value: object) -> tuple[float, float] | None:
    if not isinstance(value, (list, tuple)) or len(value) != 2:
        return None
    x, y = value
    if isinstance(x, bool) or isinstance(y, bool):
        return None
    try:
        x, y = float(x), float(y)
    except (TypeError, ValueError, OverflowError):
        return None
    return (x, y) if math.isfinite(x) and math.isfinite(y) else None


def _point(value: object) -> Point:
    point = _saved_point(value)
    if point is None:
        raise ValueError("point")
    # Foreground playback truncates the saved coordinates to screen pixels.
    x, y = int(point[0]), int(point[1])
    if abs(x) > 100_000 or abs(y) > 100_000:
        raise ValueError("point")
    return x, y


def _valid_saved_points(points: object) -> bool:
    """Validate all coordinate pairs before simulating any part of the action."""
    return isinstance(points, (list, tuple)) and all(_saved_point(point) is not None for point in points)


def _at(action: Mapping[str, object], name: str, index: int, default: object) -> object:
    data = action.get(name)
    return data[index] if isinstance(data, (tuple, list)) and len(data) > index else default


def _key_name(value: object) -> str:
    if not isinstance(value, str) or not 0 < len(value) <= 32:
        return ""
    return value.lower().strip()


def _unsupported(ref: StepRef, reason: str) -> Instruction:
    return Instruction(ref, "unsupported", reason=reason)


def _action_instructions(action: Mapping[str, object], ref: StepRef, default_wait: float):
    coords = action.get("coords", ())
    coord_space = action.get("coord_space", "absolute")
    if coord_space not in ("absolute", "relative"):
        yield _unsupported(ref, "coordinates")
        return
    relative = coord_space == "relative"
    kind = action.get("type")
    if kind == "single":
        if action.get("double") is True:
            yield _unsupported(ref, "recorded_input")
            return
        try:
            if not _valid_saved_points(coords):
                raise ValueError("coordinates")
            yield Instruction(ref, "click", point=_point(coords[0]), relative=relative)
        except (ValueError, TypeError, IndexError, KeyError):
            yield _unsupported(ref, "coordinates")
        return
    if kind == "key_down":
        mods = action.get("modifiers") or []
        key = _key_name(action.get("key"))
        if not isinstance(mods, (list, tuple)) or len(mods) > 3 or not key:
            yield _unsupported(ref, "key")
        else:
            yield Instruction(ref, "key_tap", key="+".join([*map(_key_name, mods), key]))
        return
    if kind not in ("record", "multi") or not isinstance(coords, (list, tuple)) or not coords:
        yield _unsupported(ref, "action_type")
        return

    # Live playback resolves the whole coordinate list and every saved path before
    # sending its first input. Invalid data elsewhere must not yield a simulated pass.
    if not _valid_saved_points(coords):
        yield _unsupported(ref, "coordinates")
        return
    paths = action.get("paths")
    if paths is not None and (
        not isinstance(paths, (list, tuple))
        or any(path is not None and not _valid_saved_points(path) for path in paths)
    ):
        yield _unsupported(ref, "recorded_path")
        return

    raw_speed = action.get("playback_speed", 1.0)
    try:
        speed = float(raw_speed)
        if isinstance(raw_speed, bool) or not math.isfinite(speed) or speed <= 0:
            raise ValueError("speed")
    except (TypeError, ValueError, OverflowError):
        yield _unsupported(ref, "timing_rule")
        return

    for slot, coord in enumerate(coords):
        slot_ref = replace(ref, slot=slot)
        button = _at(action, "buttons", slot, "left")
        try:
            gap = _microseconds(
                _at(action, "intervals", slot, default_wait), _at(action, "interval_units", slot, "s"),
                speed=speed,
            )
            duration = (
                _microseconds(_at(action, "durations", slot, 100), speed=speed)
                if button in ("left", "key_tap") else 0
            )
            if button == "left":
                point = _point(coord)
                snaps = action.get("click_snaps")
                if isinstance(action.get("click_snap_slots"), (list, tuple)):
                    picture_key = _at(action, "click_snap_slots", slot, None)
                else:
                    picture_key = f"left@{point[0]},{point[1]}"
                checking = snaps and action.get("verify_clicks") is not False
                if checking and not isinstance(snaps, Mapping):
                    # 어느 클릭에 그림이 붙었는지 읽을 수 없으면 실제 재생도 예측할 수 없다.
                    yield _unsupported(slot_ref, "click_verification")
                    return
                picture = bool(checking and isinstance(picture_key, str) and snaps.get(picture_key))
                # 그림이 있는 클릭도 모의 화면에서는 위치로 진행한다. 그림은 실제 화면에서만
                # 볼 수 있으므로 _SceneRun.click이 '위치만 확인'으로 남긴다(확인됨으로 세지 않음).
                operation = Instruction(
                    slot_ref, "click", duration_us=duration, point=point, relative=relative,
                    picture_check=picture,
                )
            elif button in ("key_down", "key_up", "key_tap"):
                operation = Instruction(slot_ref, button, key=_key_name(_at(action, "keys", slot, "")))
            else:
                yield _unsupported(slot_ref, "recorded_input")
                return
        except (TypeError, ValueError, OverflowError):
            yield _unsupported(slot_ref, "recorded_value")
            return
        yield operation
        remaining_wait = gap + (duration if button == "key_tap" else 0)
        if remaining_wait:
            yield Instruction(slot_ref, "wait", duration_us=remaining_wait)


def compile_rehearsal(macro: MacroSnapshot, scenario: ScenarioVersion, scope: StepScope) -> Program:
    """Translate selected saved cycle steps into the small set of simulated operations."""
    if type(scope.cycle) is not int or not 0 <= scope.cycle < len(macro.cycles):
        raise ValueError("연습할 사이클을 선택하세요.")
    cycle = macro.cycles[scope.cycle]
    if not isinstance(cycle, Mapping):
        raise ValueError("선택한 사이클의 형식을 확인해 주세요.")
    entries = cycle.get("actions", ())
    if not isinstance(entries, (list, tuple)) or len(entries) > _MAX_COMPILED:
        raise ValueError("연습할 동작 범위를 줄여 주세요.")
    end = len(entries) if scope.end is None else scope.end
    if not 0 <= scope.start < end <= len(entries):
        raise ValueError("연습할 동작 범위에 입력이 없습니다.")

    cycle_ref = StepRef(macro.revision, None, scope.cycle, scope.start)
    order = cycle.get("action_order_str", "")
    if not isinstance(order, str) or order.strip():
        return Program((_unsupported(cycle_ref, "cycle_order"),), scenario.revision)

    binding = cycle.get("window_binding") or {}
    if not isinstance(binding, Mapping) or binding.get("enabled"):
        return Program((_unsupported(cycle_ref, "window_binding"),), scenario.revision)

    loop_mode = cycle.get("loop_mode", "once")
    count = cycle.get("loop_count", 1)
    counted_once = loop_mode == "count" and type(count) in (int, float) and count == 1
    if loop_mode != "once" and not counted_once:
        return Program((_unsupported(cycle_ref, "cycle_repeat"),), scenario.revision)

    instructions: list[Instruction] = []

    def add(item: Instruction) -> None:
        if len(instructions) >= _MAX_COMPILED:
            raise ValueError("연습할 동작 범위를 줄여 주세요.")
        instructions.append(item)

    for step_index in range(scope.start, end):
        step = entries[step_index]
        if not isinstance(step, Mapping):
            add(_unsupported(StepRef(macro.revision, None, scope.cycle, step_index), "step"))
            continue
        if step.get("enabled") is False:
            continue
        kind = step.get("type")
        action_id = step.get("action_id")
        ref = StepRef(macro.revision, action_id if isinstance(action_id, str) else None, scope.cycle, step_index)
        if step.get("enabled") is not None and step.get("enabled") is not True:
            add(_unsupported(ref, "step_enabled"))
            continue
        if kind in ("trigger_end", "record_group_start", "record_group_end"):
            continue
        if kind == "trigger":
            try:
                index = _saved_integer(step.get("cond_index"))
                if (
                    index is None or index != scenario.ready_condition or index not in macro.ready_condition_indices
                    or step.get("is_background") or step.get("check_once")
                    or step.get("after_trigger", "resume") != "resume" or step.get("not_detected_action") != "stop"
                ):
                    raise ValueError("condition")
                duration = _microseconds(step.get("timeout", 0), step.get("timeout_unit", "s"))
                if not duration:
                    raise ValueError("condition")
                add(Instruction(ref, "wait_ready", duration_us=duration))
            except (TypeError, ValueError, OverflowError):
                add(_unsupported(ref, "condition"))
            else:
                if step.get("remote_alert_on_trigger"):
                    # The alert runs only when the wait detects readiness. A timeout exits first.
                    add(Instruction(ref, "unverified_effect", reason="trigger_alert"))
            continue

        if kind not in (None, "", "action"):
            add(_unsupported(ref, "step"))
            continue
        action = macro.actions.get(ref.action_id) if ref.action_id is not None else None
        if not isinstance(action, Mapping):
            add(_unsupported(ref, "action_missing"))
            continue
        if action.get("input_mode") == "background":
            add(_unsupported(ref, "background_input"))
            continue
        if action.get("retry_enabled"):
            add(_unsupported(ref, "retry_rule"))
            continue
        # Playback resolves relative coordinates before dispatching any input, including keys.
        if action.get("coord_space") == "relative" and not scenario.initial.window_origins:
            add(_unsupported(ref, "coordinates"))
            continue
        loop_mode = step.get("loop_mode", "count")
        once = loop_mode == "once" or (loop_mode == "count" and _saved_integer(step.get("loop_count", 1)) == 1)
        if (
            not once or step.get("interval_mode", "fixed") != "fixed"
            or step.get("interval_expression") or step.get("interval_expr")
        ):
            add(_unsupported(ref, "timing_rule"))
            continue
        try:
            wait = _microseconds(
                step.get("interval", 1.0), step.get("interval_unit", "s"),
            )
        except (TypeError, ValueError, OverflowError):
            add(_unsupported(ref, "timing_rule"))
            continue
        for item in _action_instructions(action, ref, macro.default_wait):
            add(item)
            if item.kind == "unsupported":
                break
        if wait:
            add(Instruction(ref, "wait", duration_us=wait))
    return Program(tuple(instructions), scenario.revision)


class _Stopped(Exception):
    pass


class _SceneRun:
    def __init__(
        self, scenario: ScenarioVersion, start: InitialState, limits: RunLimits,
        cancelled: Callable[[], bool],
    ):
        self.scenario = scenario
        self.limits = limits
        self.cancelled = cancelled
        self.deadline = time.monotonic() + limits.max_wall_seconds
        self.now_us = 0
        self.max_virtual_us = limits.max_virtual_ms * _MICROSECONDS_PER_MILLISECOND
        self.response_at_us: int | None = None
        self.page = "idle"
        self.window = start.active_window
        self.origins = dict(start.window_origins)
        self.cells = dict(start.cells)
        self.focus: str | None = None
        self.selected = False
        self.clipboard = start.clipboard
        self.clipboard_example = start.clipboard is not None
        self.example_cells: set[str] = set()
        self.used_example = False
        self.writes: Counter[str] = Counter()
        self.held: set[str] = set()
        self.trace: list[TraceEvent] = []
        self.first_difference: TraceEvent | None = None
        self.first_unverified_effect: TraceEvent | None = None
        self.location_only_checks = 0
        self.examples = {(item.action_id, item.slot): item.clipboard for item in scenario.examples}

    def checkpoint(self):
        # Explicit allowlist. Wall clocks, callbacks and live inputs are never saved.
        return dict(now_us=self.now_us, response_at_us=self.response_at_us, page=self.page,
                    window=self.window, cells=dict(self.cells), focus=self.focus, selected=self.selected,
                    clipboard=self.clipboard, clipboard_example=self.clipboard_example,
                    example_cells=sorted(self.example_cells), used_example=self.used_example,
                    writes=dict(self.writes), held=sorted(self.held), location_only_checks=self.location_only_checks,
                    uncertain=self.first_unverified_effect is not None)

    def restore(self, state):
        self.now_us, self.response_at_us = state["now_us"], state["response_at_us"]
        self.page, self.window = state["page"], state["window"]
        self.cells, self.focus, self.selected = dict(state["cells"]), state["focus"], state["selected"]
        self.clipboard, self.clipboard_example = state["clipboard"], state["clipboard_example"]
        self.example_cells, self.used_example = set(state["example_cells"]), state["used_example"]
        self.writes, self.held = Counter(state["writes"]), set(state["held"])
        self.location_only_checks = state["location_only_checks"]
        if state["uncertain"]:
            self.first_unverified_effect = self.emit("unsupported", reason="prefix")

    def check(self) -> None:
        if self.cancelled():
            raise _Stopped("cancelled")
        if time.monotonic() >= self.deadline:
            raise _Stopped("limit")

    def emit(self, kind: str, step: StepRef | None = None, **details: Scalar) -> TraceEvent:
        if len(self.trace) >= self.limits.max_events:
            raise _Stopped("limit")
        event = TraceEvent(_as_milliseconds(self.now_us), len(self.trace), kind, step, details)
        self.trace.append(event)
        return event

    def advance(self, until_us: int) -> None:
        self.check()
        boundary = min(until_us, self.max_virtual_us)
        if self.response_at_us is not None and self.response_at_us <= boundary:
            self.now_us = self.response_at_us
            self.emit("response_ready")
            self.response_at_us = None
            self.page = "ready"
        self.now_us = boundary
        if boundary < until_us:
            raise _Stopped("limit")

    def stop_at(self, ref: StepRef, reason: str, status: str = "action_failed") -> None:
        event = self.emit(status, ref, reason=reason)
        self.first_difference = self.first_difference or event
        raise _Stopped(reason)

    def unsupported(self, ref: StepRef, reason: str) -> None:
        sample = self.examples.get((ref.action_id, ref.slot))
        event = self.emit("unsupported", ref, reason=reason)
        self.first_difference = self.first_difference or event
        if sample is None:
            raise _Stopped("unsupported")
        self.emit("example_clipboard", ref, value=sample)
        self.clipboard = sample
        self.clipboard_example = self.used_example = True

    def click(self, item: Instruction) -> None:
        if self.held:
            self.unsupported(item.ref, "modified_click")
            return
        point = item.point
        if point is None or (item.relative and self.window not in self.origins):
            self.unsupported(item.ref, "coordinates")
            return
        if item.relative:
            offset = self.origins[self.window]
            point = (point[0] + offset[0], point[1] + offset[1])
        targets = [target for target in self.scenario.targets if target.window == self.window and target.contains(point)]
        if len(targets) != 1:
            self.unsupported(item.ref, "target")
            return
        target = targets[0].name
        if item.picture_check:
            # 모의 영역에 맞은 것만 확인했다. 그림이 실제 화면에 있는지는 알 수 없다.
            self.emit("picture_location_only", item.ref, target=target)
            self.location_only_checks += 1
        if self.window == "browser" and target == "order" and self.page != "ready":
            self.stop_at(item.ref, "target_not_ready")
        if item.duration_us:
            self.emit("click_hold", item.ref, duration_ms=_as_milliseconds(item.duration_us))
            self.advance(self.now_us + item.duration_us)
        if self.window == "sheet":
            if target not in self.cells:
                self.unsupported(item.ref, "cell")
                return
            self.emit("cell_focus", item.ref, cell=target)
            self.focus = target
        elif target == "query":
            self.emit("query", item.ref)
            self.page = "loading"
            self.selected = False
            delay = self.scenario.response_ms
            self.response_at_us = (
                self.now_us + delay * _MICROSECONDS_PER_MILLISECOND if delay is not None else None
            )
            if delay == 0:
                self.advance(self.now_us)
        else:
            self.emit("order_selected", item.ref)
            self.selected = True

    def key(self, item: Instruction) -> None:
        parts = [_MODIFIER_ALIASES.get(name, name) for name in item.key.split("+")]
        key = parts[-1]
        if item.kind in ("key_down", "key_up") and len(parts) != 1:
            self.unsupported(item.ref, "key")
            return
        if key in _MODIFIERS and item.kind in ("key_down", "key_up"):
            if item.kind == "key_down":
                self.held.add(key)
            else:
                self.held.discard(key)
            return
        if item.kind == "key_up":
            if key not in _SCENE_KEYS:
                self.unsupported(item.ref, "key")
            return
        explicit_modifiers = parts[:-1]
        if (key not in _SCENE_KEYS and key not in _MODIFIERS) or any(
            name not in _MODIFIERS for name in explicit_modifiers
        ):
            self.unsupported(item.ref, "key")
            return
        modifiers = {_MODIFIERS[name] for name in self.held.union(explicit_modifiers)}
        if item.kind == "key_tap":
            # The tap uses the currently held keys but releases only the keys it names.
            self.held.difference_update(parts)
        if key == "tab" and modifiers == {"alt"}:
            window = "sheet" if self.window == "browser" else "browser"
            self.emit("window", item.ref, name=window)
            self.window = window
        elif key == "c" and modifiers == {"ctrl"} and self.window == "browser":
            if not self.selected:
                self.stop_at(item.ref, "order_not_selected")
            value = self.scenario.order_value
            self.emit("copy", item.ref, value=value)
            self.clipboard = value
            self.clipboard_example = False
        elif key == "v" and modifiers == {"ctrl"} and self.window == "sheet":
            self.paste(item.ref)
        else:
            self.unsupported(item.ref, "key")

    def paste(self, ref: StepRef) -> None:
        cell, value = self.focus, self.clipboard
        if cell is None or value is None:
            self.stop_at(ref, "clipboard_or_focus_missing")
            return
        event = self.emit("cell_write", ref, cell=cell, value=value, sample=self.clipboard_example)
        self.cells[cell] = value
        self.writes[cell] += 1
        if self.clipboard_example:
            self.example_cells.add(cell)
        else:
            self.example_cells.discard(cell)
        if any(
            expected.cell == cell and (
                self.writes[cell] > expected.writes
                or self.writes[cell] == expected.writes and value != expected.value
            )
            for expected in self.scenario.expectations
        ):
            self.first_difference = self.first_difference or event

    def wait_ready(self, item: Instruction) -> None:
        self.emit("condition_wait", item.ref, maximum_ms=_as_milliseconds(item.duration_us))
        if self.page != "ready":
            end = self.now_us + item.duration_us
            if self.response_at_us is not None:
                end = min(end, self.response_at_us)
            self.advance(end)
        if self.page != "ready":
            reason = None if self.page == "loading" else "query_not_started"
            event = self.emit("condition_timeout", item.ref, reason=reason)
            if not self.scenario.expect_timeout or reason is not None:
                self.first_difference = self.first_difference or event
            raise _Stopped("condition_timeout")
        self.emit("condition_met", item.ref)

    def execute(self, item: Instruction) -> None:
        self.advance(self.now_us)
        if item.kind == "click":
            self.click(item)
        elif item.kind in ("key_down", "key_up", "key_tap"):
            self.key(item)
        elif item.kind == "wait_ready":
            self.wait_ready(item)
        elif item.kind == "unverified_effect":
            event = self.emit("unsupported", item.ref, reason=item.reason)
            self.first_unverified_effect = self.first_unverified_effect or event
        elif item.kind == "wait":
            self.emit("wait", item.ref, duration_ms=_as_milliseconds(item.duration_us))
            self.advance(self.now_us + item.duration_us)
        else:
            self.unsupported(item.ref, item.reason or "instruction")

    def result(self, reason: str) -> RunResult:
        complete = reason in {"finished", "condition_timeout"}
        checks = []
        for item in self.scenario.expectations:
            value, writes = self.cells.get(item.cell, ""), self.writes[item.cell]
            wrong_value = value != item.value
            # Correcting the last allowed write now would violate the expected count.
            wrong_final_write = (
                0 < writes == item.writes and wrong_value and item.cell not in self.example_cells
            )
            if writes > item.writes or wrong_final_write or (complete and (wrong_value or writes != item.writes)):
                status = "failed"
            elif not complete:
                status = "unverified"
            elif item.cell in self.example_cells:
                status = "example_only"
            else:
                status = "passed"
            checks.append(AssertionResult(item.cell, item.value, value, item.writes, writes, status))

        if reason in {"cancelled", "limit"}:
            verdict = reason
        elif any(check.status == "failed" for check in checks):
            verdict = "failed"
        elif reason in {"unsupported", "partial"}:
            verdict = "unverified"
        elif self.first_unverified_effect or self.used_example or any(check.status == "example_only" for check in checks):
            verdict = "unverified"
        elif reason == "condition_timeout" and self.scenario.expect_timeout and self.page == "loading":
            verdict = "expected_stop"
        elif reason == "finished" and not self.scenario.expect_timeout:
            verdict = "passed"
        else:
            verdict = "failed"
        state = RehearsalState(
            self.window, self.page, self.focus, self.selected, self.clipboard, tuple(self.cells.items()),
        )
        first = self.first_difference
        if verdict in {"passed", "expected_stop"}:
            first = None
        elif first is None:
            first = self.trace[-1] if verdict == "failed" and self.trace else self.first_unverified_effect
        return RunResult(
            verdict, reason, _as_milliseconds(self.now_us), tuple(checks), first, tuple(self.trace), state,
            self.location_only_checks,
        )


def run_rehearsal(
    program: Program, scenario: ScenarioVersion, start: InitialState, *,
    limits: RunLimits | None = None, cancelled: Callable[[], bool] | None = None,
) -> RunResult:
    if program.scenario_revision != scenario.revision:
        raise ValueError("연습 장면이 변경됐습니다. 다시 준비해 주세요.")
    if start != scenario.initial:
        raise ValueError("연습을 시작할 상태를 확인하지 못했습니다.")
    run = _SceneRun(scenario, start, limits or RunLimits(), cancelled or (lambda: False))
    reason = "finished"
    try:
        run.check()
        if not program.instructions:
            raise _Stopped("unsupported")
        for index, item in enumerate(program.instructions):
            if index >= run.limits.max_steps:
                raise _Stopped("limit")
            run.execute(item)
    except _Stopped as exc:
        reason = str(exc)
    return run.result(reason)
