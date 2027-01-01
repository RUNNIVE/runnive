# SPDX-FileCopyrightText: 2026 ORNel
# SPDX-License-Identifier: GPL-3.0-only
"""조각 합치기 — 컴파일한 상태 조각(사이클·액션·조건·변수·입력 선언)을 열린 매크로 상태에 더한다.

엔진을 모르는 순수 함수다(서버가 `_capture_snapshot()` 모양의 상태를 넘기고 결과를 엔진에 싣는다).
- 액션 ID는 새로 매기고, 액션·사이클·조건 이름이 겹치면 "(2)"를 붙인다.
- 같은 이름 변수·입력 선언은 같은 형식일 때만 함께 쓴다. 다르면 합치지 않고 멈춘다(몰래 바꾸지 않는다).
- 전체 실행 순서는 add_to_sequence일 때만 끝에 붙인다. 사이클이 여러 개거나 판단·대기(트리거)가 있으면
  순서 없이는 뜻이 없어서 반드시 붙인다(`needs_sequence`).
- 액션으로만 넣기(as_actions): 창 바인딩·트리거가 없는 조각의 액션만 액션 라이브러리에 넣는다.
"""

from __future__ import annotations

import copy
from typing import Any, Dict, List, Tuple


class FragmentError(ValueError):
    def __init__(self, code: str, message: str):
        super().__init__(message)
        self.code = code


def needs_sequence(fragment: Dict[str, Any]) -> bool:
    seq = fragment.get("global_sequence") or []
    return len(fragment.get("cycles") or []) > 1 or any(item.get("type") != "cycle" for item in seq)


def action_problems(fragment: Dict[str, Any]) -> List[str]:
    """액션으로만 넣을 수 없는 까닭들(빈 목록이면 넣을 수 있다)."""
    problems = []
    if any((c.get("window_binding") or {}).get("enabled") for c in fragment.get("cycles") or []):
        problems.append("창 기준 클릭은 ‘창 안에서’(사이클 설정)가 있어야 합니다 - 사이클로 만드세요.")
    if any(item.get("type") != "cycle" for item in fragment.get("global_sequence") or []):
        problems.append("AI 판단·대기 단계는 액션이 아니라 실행 순서의 조건입니다 - 사이클로 만드세요.")
    for cycle in fragment.get("cycles") or []:
        for step in cycle.get("actions") or []:
            if "action_id" not in step:
                problems.append("사이클 안의 조건 단계는 액션으로 변환할 수 없습니다 - 사이클로 만드세요.")
                return problems
            if float(step.get("interval") or 0) > 0:
                problems.append("단계 뒤 대기하는 시간은 사이클 액션 설정입니다 - 사이클로 만드세요.")
                return problems
    return problems


def _unique(name: str, taken: set) -> str:
    base = str(name or "가져온 항목").strip() or "가져온 항목"
    if base not in taken:
        taken.add(base)
        return base
    n = 2
    while f"{base} ({n})" in taken:
        n += 1
    out = f"{base} ({n})"
    taken.add(out)
    return out


def _value_kind(value: Any) -> str:
    return "text" if isinstance(value, str) else "number"


def merge(state: Dict[str, Any], fragment: Dict[str, Any], *, add_to_sequence: bool = False,
          as_actions: bool = False, prefix: str = "cu", cycle_name: str = None) -> Tuple[Dict[str, Any], Dict[str, Any]]:
    """(새 상태, 만든 것 요약). state는 바꾸지 않는다. 사이클이 하나면 cycle_name(사용자가 정한 이름)을 붙인다."""
    out = copy.deepcopy(state)
    frag = copy.deepcopy(fragment)
    if cycle_name and len(frag.get("cycles") or []) == 1:
        frag["cycles"][0]["name"] = str(cycle_name)
    elif cycle_name:
        for k, cycle in enumerate(frag.get("cycles") or [], 1):
            cycle["name"] = f"{cycle_name} {k}"
    if as_actions:
        problems = action_problems(frag)
        if problems:
            raise FragmentError("not_actions", problems[0])
    elif needs_sequence(frag) and not add_to_sequence:
        raise FragmentError("needs_sequence", "사이클이 여러 개거나 판단·대기 단계가 있어 전체 실행 순서에 추가해야 뜻이 있습니다.")

    # 변수·입력 선언: 같은 이름은 같은 형식일 때만 함께 쓴다.
    variables = out.setdefault("variables", {})
    initial = out.setdefault("variable_initial", {})
    for name, value in (frag.get("variables") or {}).items():
        if name in variables and _value_kind(variables[name]) != _value_kind(value):
            raise FragmentError("variable_conflict", f"변수 '{name}'이 이미 다른 형식으로 있습니다.")
        variables.setdefault(name, value)
        initial.setdefault(name, (frag.get("variable_initial") or {}).get(name, value))
    inputs = out.setdefault("inputs", [])
    by_name = {d.get("name"): d for d in inputs}
    for decl in frag.get("inputs") or []:
        same = by_name.get(decl.get("name"))
        if same is None:
            inputs.append(decl)
        elif same.get("type") != decl.get("type"):
            raise FragmentError("input_conflict", f"입력 '{decl.get('name')}'이 이미 다른 형식으로 선언돼 있습니다.")

    # 조건
    cond_names = {c.get("name") for c in out.get("conditions") or []}
    cond_offset = len(out.setdefault("conditions", []))
    for cond in frag.get("conditions") or []:
        cond["name"] = _unique(cond.get("name"), cond_names)
        out["conditions"].append(cond)

    # 액션(새 ID, 이름 겹침, 재시도 조건 번호)
    action_names = {a.get("name") for a in (out.get("actions") or {}).values()}
    taken_ids = set(out.setdefault("actions", {}))
    id_map: Dict[str, str] = {}
    n = 0
    created_actions = []
    for old_id in frag.get("action_order") or list((frag.get("actions") or {}).keys()):
        action = frag["actions"][old_id]
        while True:
            n += 1
            new_id = f"{prefix}_action_{n}"
            if new_id not in taken_ids:
                break
        taken_ids.add(new_id)
        id_map[old_id] = new_id
        action["id"] = new_id
        action["name"] = _unique(action.get("name"), action_names)
        if action.get("retry_cond_index") is not None:
            action["retry_cond_index"] = int(action["retry_cond_index"]) + cond_offset
        out["actions"][new_id] = action
        out.setdefault("action_order", []).append(new_id)
        created_actions.append(action["name"])
    if as_actions:
        return out, {"actions": created_actions, "cycles": [], "conditions": [], "sequence_items": 0}

    # 사이클
    cycle_names = {c.get("name") for c in out.get("cycles") or []}
    cycle_offset = len(out.setdefault("cycles", []))
    created_cycles = []
    for cycle in frag.get("cycles") or []:
        cycle["name"] = _unique(cycle.get("name"), cycle_names)
        for step in cycle.get("actions") or []:
            if "action_id" in step:
                step["action_id"] = id_map.get(step["action_id"], step["action_id"])
            if step.get("condition_index") is not None:
                step["condition_index"] = int(step["condition_index"]) + cond_offset
        out["cycles"].append(cycle)
        created_cycles.append(cycle["name"])
    added = 0
    if add_to_sequence:
        for item in frag.get("global_sequence") or []:
            if item.get("cycle_index") is not None:
                item["cycle_index"] = int(item["cycle_index"]) + cycle_offset
            if item.get("condition_index") is not None:
                item["condition_index"] = int(item["condition_index"]) + cond_offset
            if item.get("target_type") == "cycle" and item.get("target_index") is not None:
                item["target_index"] = int(item["target_index"]) + cycle_offset
            out.setdefault("global_sequence", []).append(item)
            added += 1
    return out, {"actions": created_actions, "cycles": created_cycles,
                 "conditions": [c["name"] for c in out["conditions"][cond_offset:]], "sequence_items": added}
