# SPDX-FileCopyrightText: 2026 ORNel
# SPDX-License-Identifier: GPL-3.0-only
"""Derived Simple Mode view and mutations over the normal Ornel macro model.

Nothing in this module is persisted as a second format.  It only recognizes a safe,
single-path subset of the existing actions/cycles/global_sequence model and performs
small mutations on those same objects.
"""

from __future__ import annotations

import copy
import uuid


SIMPLE_CYCLE_NAME = "간단 실행"


def _as_list(value):
    return value if isinstance(value, list) else []


def _as_int(value, default=0):
    try:
        return int(value)
    except (TypeError, ValueError):
        return default


def _as_float(value, default=0.0):
    try:
        return float(value)
    except (TypeError, ValueError):
        return default


def _invalidate_names(engine):
    callback = getattr(engine, "invalidate_action_name_cache", None)
    if callable(callback):
        callback()


def _effective_sequence(engine):
    sequence = _as_list(getattr(engine, "global_sequence", []))
    if sequence:
        return sequence
    return [dict({"type": "cycle"}, **item)
            for item in _as_list(getattr(engine, "global_cycles", []))
            if isinstance(item, dict)]


def _is_action_step(step):
    return isinstance(step, str) or (isinstance(step, dict) and bool(step.get("action_id")))


def _is_marker(step):
    return isinstance(step, dict) and step.get("type") in (
        "record_group_start", "record_group_end"
    )


def visible_step_indices(engine, cycle_index):
    if not (0 <= cycle_index < len(getattr(engine, "cycles", []))):
        return []
    return [index for index, step in enumerate(
        engine.cycles[cycle_index].get("actions", [])) if _is_action_step(step)]


def inspect_engine(engine):
    """Return a read-only compatibility projection for the frontend."""
    cycles = _as_list(getattr(engine, "cycles", []))
    sequence = _effective_sequence(engine)
    reasons = []
    cycle_items = []
    trigger_indices = []

    if _as_list(getattr(engine, "global_monitors", [])):
        reasons.append("별도의 백그라운드 감시 조건이 있습니다.")

    for index, item in enumerate(sequence):
        if not isinstance(item, dict):
            reasons.append("실행 순서에 알 수 없는 항목이 있습니다.")
            continue
        kind = item.get("type", "cycle")
        if kind == "cycle":
            cycle_items.append((index, item))
            continue
        if kind != "trigger":
            reasons.append("간단 모드에서 표시할 수 없는 실행 항목이 있습니다.")
            continue
        trigger_indices.append(index)
        condition_index = _as_int(item.get("condition_index", -1), -1)
        if not (0 <= condition_index < len(_as_list(getattr(engine, "conditions", [])))):
            reasons.append("실행 조건이 존재하지 않는 조건을 참조합니다.")
        if item.get("is_background"):
            reasons.append("백그라운드 감시가 포함되어 있습니다.")
        if item.get("target_type") not in (None, "", "none") or item.get("target_id") not in (None, ""):
            reasons.append("조건이 별도의 액션이나 사이클을 호출합니다.")
        if item.get("after_trigger", "resume") != "resume":
            reasons.append("조건 감지 후 고급 실행 지시가 설정되어 있습니다.")
        if item.get("not_detected_action", "skip") not in ("skip", "stop"):
            reasons.append("조건 시간 초과 후 고급 실행 지시가 설정되어 있습니다.")
        if item.get("sequence_tasks") or item.get("nd_sequence_tasks"):
            reasons.append("조건 안에 별도의 실행 순서가 있습니다.")

    if len(cycle_items) > 1:
        reasons.append("실행 순서에 여러 사이클이 있습니다.")

    cycle_index = None
    cycle_sequence_index = None
    if len(cycle_items) == 1:
        cycle_sequence_index, cycle_item = cycle_items[0]
        try:
            cycle_index = int(cycle_item.get("cycle_index", 0))
        except (TypeError, ValueError):
            reasons.append("사이클 참조가 올바르지 않습니다.")
        if cycle_index is not None and not (0 <= cycle_index < len(cycles)):
            reasons.append("사이클을 찾을 수 없습니다.")
            cycle_index = None
        if trigger_indices and any(index > cycle_sequence_index for index in trigger_indices):
            reasons.append("실행 조건이 동작 순서 뒤에 배치되어 있습니다.")
        item_loop = cycle_item.get("loop_mode", "once")
        if item_loop not in ("once", "count") or (item_loop == "count" and _as_int(cycle_item.get("loop_count", 1), 1) != 1):
            reasons.append("전체 실행 순서에서 사이클을 반복합니다.")
        if cycle_item.get("interval_mode", "fixed") != "fixed" or _as_float(cycle_item.get("interval", 0), 0) != 0:
            reasons.append("전체 실행 순서에 고급 대기 설정이 있습니다.")
    elif not cycle_items:
        nonempty = [i for i, cycle in enumerate(cycles) if cycle.get("actions")]
        if len(nonempty) == 1:
            cycle_index = nonempty[0]
        elif not nonempty and cycles:
            current = getattr(engine, "current_cycle_idx", 0)
            cycle_index = current if isinstance(current, int) and 0 <= current < len(cycles) else 0
        elif len(nonempty) > 1:
            reasons.append("서로 다른 사이클에 동작이 있습니다.")

    if cycle_index is not None:
        cycle = cycles[cycle_index]
        cycle_loop = cycle.get("loop_mode", "once")
        if cycle_loop not in ("once", "count") or (cycle_loop == "count" and _as_int(cycle.get("loop_count", 1), 1) != 1):
            reasons.append("사이클 자체에 반복 설정이 있습니다.")
        if str(cycle.get("action_order_str", "")).strip():
            reasons.append("동작이 화면 순서와 다른 사용자 지정 순서로 실행됩니다.")
        for index, cycle in enumerate(cycles):
            if index != cycle_index and cycle.get("actions"):
                reasons.append("다른 사이클에도 동작이 있습니다.")
                break
        steps = cycles[cycle_index].get("actions", [])
        for step in steps:
            if _is_marker(step):
                reasons.append("고급 모드에서 묶어 둔 분할 녹화가 있습니다.")
                continue
            if _is_action_step(step):
                action_id = step if isinstance(step, str) else step.get("action_id") if isinstance(step, dict) else None
                action = getattr(engine, "actions", {}).get(action_id, {}) if action_id else {}
                if action_id and not action:
                    reasons.append("동작이 존재하지 않는 액션을 참조합니다.")
                if isinstance(step, dict) and step.get("action_id"):
                    wait_mode = step.get("interval_mode", "fixed")
                    step_loop = step.get("loop_mode", "count")
                    if wait_mode != "fixed":
                        reasons.append("동작에 랜덤·순차·수식 대기 설정이 있습니다.")
                    if step_loop not in ("once", "count") or (step_loop == "count" and _as_int(step.get("loop_count", 1), 1) != 1):
                        reasons.append("개별 동작에 반복 설정이 있습니다.")
                    if isinstance(action, dict) and action.get("retry_enabled"):
                        reasons.append("실패 시 조건부 재시도가 설정된 동작이 있습니다.")
                continue
            if isinstance(step, dict) and step.get("type") == "trigger":
                reasons.append("동작 사이에 조건 분기가 있습니다.")
            else:
                reasons.append("간단 모드에서 편집할 수 없는 고급 액션이 있습니다.")
            break

    # 전체 반복은 '조건을 기다렸다가 동작들'을 통째로 되풀이할 뿐이라 간단 모드의 한 줄짜리 흐름을 깨지 않는다.
    # 예전엔 이것도 잠갔다 - '매일 9시에' 매크로를 무한 반복으로 켜는 순간 간단 모드가 잠겼다(2026-11-08 처음
    # 쓰는 사람 시험). 이제 간단 모드 화면의 '반복'에서 고른다. 새 매크로의 옛 기본(무한)은 prepare_flow가 1회로 바꾼다.

    # Preserve order while removing duplicate explanations.
    reasons = list(dict.fromkeys(reasons))
    compatible = not reasons
    action_count = len(visible_step_indices(engine, cycle_index)) if cycle_index is not None else 0
    return {
        "compatible": compatible,
        "read_only": not compatible,
        "reasons": reasons,
        "cycle_index": cycle_index,
        "cycle_sequence_index": cycle_sequence_index,
        "trigger_sequence_indices": trigger_indices,
        "action_count": action_count,
        "empty": action_count == 0 and not trigger_indices,
    }


def _new_cycle():
    return {
        "name": SIMPLE_CYCLE_NAME,
        "actions": [],
        "loop_mode": "once",
        "loop_count": 1,
        "loop_duration": 1.0,
        "loop_duration_unit": "초",
        "interval_type": "uniform",
        "intervals": [{"min": 1.0, "max": 1.0, "unit": "초", "raw": "1.0"}],
        "window_binding": {
            "enabled": False, "title_pattern": "", "process_name": "",
            "align_enabled": False, "align_x": 0, "align_y": 0,
            "align_width": 1280, "align_height": 720,
        },
    }


def _default_step(action_id):
    return {
        "action_id": action_id,
        "interval": 1.0,
        "interval_unit": "s",
        "interval_mode": "fixed",
        "interval_min": 0.5,
        "interval_max": 2.0,
        "interval_min_unit": "s",
        "interval_max_unit": "s",
        "loop_mode": "count",
        "loop_count": 1,
        "loop_duration": 60.0,
        "loop_duration_unit": "s",
    }


def prepare_flow(engine):
    """Ensure an already-compatible macro has one runnable cycle. Returns changed state."""
    status = inspect_engine(engine)
    if not status["compatible"]:
        return {**status, "changed": False}

    changed = False
    cycles = getattr(engine, "cycles", None)
    if not isinstance(cycles, list):
        engine.cycles = []
        cycles = engine.cycles
    cycle_index = status["cycle_index"]
    if cycle_index is None:
        cycles.append(_new_cycle())
        cycle_index = len(cycles) - 1
        changed = True

    # Very old files may still use a bare action id as a cycle step. Simple Mode promises a
    # wait and an enable switch on every visible row, so normalize that legacy spelling to the
    # existing rich step shape without changing the referenced action id or execution meaning.
    steps = cycles[cycle_index].setdefault("actions", [])
    for index, step in enumerate(steps):
        if isinstance(step, str):
            steps[index] = _default_step(step)
            changed = True

    sequence = _effective_sequence(engine)
    # Simple Mode historically wrote wait-only triggers without target_type. The advanced
    # executor interprets that missing field as "cycle", so make Simple Mode's accepted
    # no-target meaning explicit before the sequence can run.
    for item in sequence:
        if (isinstance(item, dict) and item.get("type") == "trigger"
                and item.get("target_type") in (None, "")):
            item["target_type"] = "none"
            item.setdefault("target_index", 0)
            changed = True
    if not any(isinstance(item, dict) and item.get("type", "cycle") == "cycle" for item in sequence):
        sequence.append({
            "type": "cycle", "cycle_index": cycle_index,
            "interval_mode": "fixed", "interval": 0.0, "interval_unit": "s",
            "loop_mode": "once", "loop_count": 1, "loop_duration": 60.0,
        })
        changed = True
        # MacroEngine's long-standing advanced-mode default is infinite. Simple Mode's manual
        # Run means one run, so a newly prepared simple flow must override that default explicitly.
        engine.global_loop_mode = "count"
        engine.global_loop_count = 1
    if sequence != getattr(engine, "global_sequence", []):
        engine.global_sequence = copy.deepcopy(sequence)
        changed = True
    if getattr(engine, "current_cycle_idx", None) != cycle_index:
        engine.current_cycle_idx = cycle_index

    return {**inspect_engine(engine), "changed": changed, "cycle_index": cycle_index}


def add_trigger(engine, condition_index):
    prepared = prepare_flow(engine)
    if not prepared["compatible"]:
        return None
    if not (0 <= condition_index < len(getattr(engine, "conditions", []))):
        return None
    sequence = engine.global_sequence
    cycle_pos = next((i for i, item in enumerate(sequence)
                      if isinstance(item, dict) and item.get("type", "cycle") == "cycle"), len(sequence))
    sequence.insert(cycle_pos, {
        "type": "trigger", "condition_index": condition_index, "is_background": False,
        "target_type": "none", "target_index": 0,
        "after_trigger": "resume", "not_detected_action": "skip",
    })
    return inspect_engine(engine)


def remove_trigger(engine, sequence_index):
    status = inspect_engine(engine)
    if not status["compatible"]:
        return None
    sequence = getattr(engine, "global_sequence", [])
    if not (0 <= sequence_index < len(sequence)):
        return None
    if not isinstance(sequence[sequence_index], dict) or sequence[sequence_index].get("type") != "trigger":
        return None
    sequence.pop(sequence_index)
    return inspect_engine(engine)


def move_visible_step(engine, from_index, to_index):
    status = inspect_engine(engine)
    if not status["compatible"] or status["cycle_index"] is None:
        return None
    visible = visible_step_indices(engine, status["cycle_index"])
    if not (0 <= from_index < len(visible) and 0 <= to_index < len(visible)):
        return None
    steps = engine.cycles[status["cycle_index"]].get("actions", [])
    source_physical = visible[from_index]
    item = steps.pop(source_physical)
    visible_after = [i - (1 if i > source_physical else 0) for i in visible if i != source_physical]
    if to_index >= len(visible_after):
        target_physical = (visible_after[-1] + 1) if visible_after else len(steps)
    else:
        target_physical = visible_after[to_index]
    steps.insert(target_physical, item)
    return inspect_engine(engine)


def duplicate_step(engine, step_index):
    status = inspect_engine(engine)
    cycle_index = status.get("cycle_index")
    if not status["compatible"] or cycle_index is None:
        return None
    steps = engine.cycles[cycle_index].get("actions", [])
    if not (0 <= step_index < len(steps)):
        return None
    step = steps[step_index]
    action_id = step if isinstance(step, str) else step.get("action_id") if isinstance(step, dict) else None
    source = getattr(engine, "actions", {}).get(action_id)
    if not source:
        return None
    new_id = str(uuid.uuid4())
    new_action = copy.deepcopy(source)
    new_action["id"] = new_id
    base = source.get("name") or "동작"
    existing = {item.get("name") for item in engine.actions.values()}
    candidate = f"{base} 복사본"
    number = 2
    while candidate in existing:
        candidate = f"{base} 복사본 {number}"
        number += 1
    new_action["name"] = candidate
    engine.actions[new_id] = new_action
    engine.action_order.append(new_id)
    _invalidate_names(engine)
    new_step = new_id if isinstance(step, str) else copy.deepcopy(step)
    if isinstance(new_step, dict):
        new_step["action_id"] = new_id
    steps.insert(step_index + 1, new_step)
    return {"action_id": new_id, "source_id": action_id, **inspect_engine(engine)}


def remove_step(engine, step_index):
    status = inspect_engine(engine)
    cycle_index = status.get("cycle_index")
    if not status["compatible"] or cycle_index is None:
        return None
    steps = engine.cycles[cycle_index].get("actions", [])
    if not (0 <= step_index < len(steps)):
        return None
    step = steps[step_index]
    action_id = step if isinstance(step, str) else step.get("action_id") if isinstance(step, dict) else None
    if not action_id:
        return None
    steps.pop(step_index)

    # The action pool is shared. Remove the object only when no cycle still references it; this
    # makes Simple Mode deletion feel complete without breaking a deliberately reused action.
    still_used = any(
        (other == action_id if isinstance(other, str) else
         isinstance(other, dict) and other.get("action_id") == action_id)
        for cycle in getattr(engine, "cycles", [])
        for other in cycle.get("actions", [])
    )
    removed_from_pool = False
    if not still_used:
        getattr(engine, "actions", {}).pop(action_id, None)
        order = getattr(engine, "action_order", [])
        if action_id in order:
            order.remove(action_id)
        removed_from_pool = True
        _invalidate_names(engine)
    return {"action_id": action_id, "removed_from_pool": removed_from_pool, **inspect_engine(engine)}


def update_wait(engine, step_index, interval, interval_unit):
    status = inspect_engine(engine)
    cycle_index = status.get("cycle_index")
    if not status["compatible"] or cycle_index is None:
        return None
    steps = engine.cycles[cycle_index].get("actions", [])
    if not (0 <= step_index < len(steps)) or not isinstance(steps[step_index], dict):
        return None
    if interval_unit not in ("ms", "s", "m", "h"):
        return None
    try:
        wait = max(0.0, float(interval))
    except (TypeError, ValueError):
        return None
    step = steps[step_index]
    # Only the simple field is changed. Random/sequence/expression settings remain available in
    # Advanced Mode, but choosing a simple wait intentionally selects fixed-wait execution.
    step["interval"] = wait
    step["interval_unit"] = interval_unit
    step["interval_mode"] = "fixed"
    return inspect_engine(engine)


def commit_recording(engine, drop_indices=None, *, committed_ids=None):
    """Commit the normal recorder, then losslessly expand ordinary input for Simple Mode."""
    if not engine._pending_record_steps_after_exclusion(drop_indices):
        status = inspect_engine(engine)
        if not status["compatible"]:
            return None
        engine.commit_recording(drop_indices)
        return {"action_id": None, "split": False, **status}
    prepared = prepare_flow(engine)
    if not prepared["compatible"]:
        return None
    cycle_index = prepared["cycle_index"]
    action_id = engine.commit_recording(drop_indices or [])
    if not action_id:
        return {"action_id": None, "split": False, **inspect_engine(engine)}
    steps = engine.cycles[cycle_index].setdefault("actions", [])
    step_index = next((i for i, step in enumerate(steps)
                       if isinstance(step, dict) and step.get("action_id") == action_id), len(steps))
    if step_index == len(steps):
        # The Advanced placement preference can leave the recording in the action pool only.
        steps.append(engine._make_cycle_step(action_id))
    splitter = getattr(engine, "split_record_action_simple", None)
    result = splitter(cycle_index, step_index) if callable(splitter) else None
    split = bool(result)
    # 분할 결과의 실제 단계만 호출자에게 넘긴다.
    if committed_ids is not None:
        if split:
            committed_ids.extend(step["action_id"] for step in steps[step_index:step_index + result["step_count"]])
        else:
            committed_ids.append(action_id)
    if split:
        engine.actions.pop(action_id, None)
        if action_id in engine.action_order:
            engine.action_order.remove(action_id)
        _invalidate_names(engine)
    return {"action_id": action_id, "split": split, **inspect_engine(engine)}
