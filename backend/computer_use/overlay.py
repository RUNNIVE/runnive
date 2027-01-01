# SPDX-FileCopyrightText: 2026 ORNel
# SPDX-License-Identifier: GPL-3.0-only
"""덮개(사용자 편집) — 자동 나누기 위에 나누기·합치기·이름·펼침을 순서대로 얹는다.

편집은 원본 고유 ID(native_id)에 묶여 있어서 해석기·나누기 버전이 바뀌어도 남는다. 기준점이 없어진 편집은
조용히 버리지 않고 '적용 안 됨'으로 돌려준다(설계 10절). 구조 편집(나누기·합치기)을 먼저, 이름·펼침을 나중에
적용한다 - 그래야 '이름 붙인 뒤 뒤 작업을 합침'에서도 이름이 남는다.
"""

from __future__ import annotations

from typing import Any, Dict, List, Tuple

from .analysis import finish_task, task_id, task_outcome

OPS = ("split", "merge", "label", "unfold")
MAX_OPS = 500


def validate_op(op: Dict[str, Any]) -> Dict[str, Any]:
    kind = op.get("op")
    if kind not in OPS:
        raise ValueError("알 수 없는 편집입니다")
    key = "before" if kind == "split" else ("at" if kind == "merge" else "anchor")
    anchor = op.get(key)
    if not isinstance(anchor, str) or not anchor or len(anchor) > 200:
        raise ValueError("편집 기준점이 올바르지 않습니다")
    out = {"op": kind, key: anchor}
    if kind == "label":
        text = op.get("text")
        if not isinstance(text, str):
            raise ValueError("이름이 비었습니다")
        text = " ".join(text.split())
        if len(text) > 80:
            raise ValueError("이름은 80자까지입니다")
        out["text"] = text          # 빈 텍스트 = 자동 이름으로 되돌림
    if kind == "unfold":
        out["on"] = bool(op.get("on", True))
    return out


def _anchor(op):
    return op.get("before") or op.get("at") or op.get("anchor")


def apply(analysis: Dict[str, Any], record_id: str, overrides: List[Dict[str, Any]]) -> Tuple[List[dict], List[dict]]:
    """(작업 목록, 적용 안 된 편집). analysis['tasks']는 바꾸지 않고 새 목록을 만든다."""
    tasks = [dict(t, steps=list(t["steps"])) for t in analysis["tasks"]]
    aborted = {t["id"]: t["status"] == "aborted" for t in analysis["turns"]}
    not_applied: List[dict] = []
    structure = [op for op in overrides if op.get("op") in ("split", "merge")]
    others = [op for op in overrides if op.get("op") in ("label", "unfold")]
    for op in structure:
        anchor = _anchor(op)
        if op["op"] == "split":
            hit = next(((i, k) for i, t in enumerate(tasks) for k, s in enumerate(t["steps"]) if s["id"] == anchor), None)
            if hit is None:
                not_applied.append(dict(op, reason="anchor_missing"))
                continue
            i, k = hit
            if k == 0:
                continue                    # 이미 경계다
            head, tail = tasks[i], dict(tasks[i])
            tail["steps"] = head["steps"][k:]
            head["steps"] = head["steps"][:k]
            head["repeat"] = tail["repeat"] = None
            head["user_split"] = tail["user_split"] = True
            tasks[i:i + 1] = [head, tail]
        else:
            i = next((i for i, t in enumerate(tasks) if t["steps"][0]["id"] == anchor), None)
            if i is None:
                not_applied.append(dict(op, reason="anchor_missing"))
                continue
            if i == 0 or tasks[i - 1]["turn_id"] != tasks[i]["turn_id"]:
                not_applied.append(dict(op, reason="turn_boundary"))
                continue
            prev = tasks[i - 1]
            prev["steps"] = prev["steps"] + tasks[i]["steps"]
            prev["repeat"] = None
            prev["user_merged"] = True
            del tasks[i]
    # 구조가 바뀐 작업은 ID·결과·요약을 다시 계산한다(ID = 첫 단계 기준점).
    for n, task in enumerate(tasks, 1):
        task["id"] = task_id(record_id, task["steps"][0]["id"])
        same_turn = [t for t in tasks if t["turn_id"] == task["turn_id"]]
        task["outcome"] = task_outcome(task["steps"], aborted.get(task["turn_id"], False), same_turn[-1] is task)
        finish_task(task, n)
        task["user_name"] = None
        task["unfolded"] = False
    by_first = {t["steps"][0]["id"]: t for t in tasks}
    for op in others:
        task = by_first.get(_anchor(op))
        if task is None:
            not_applied.append(dict(op, reason="anchor_missing"))
            continue
        if op["op"] == "label":
            task["user_name"] = op["text"] or None
        else:
            task["unfolded"] = op.get("on", True)
    return tasks, not_applied


def anchors_exist(analysis_tasks: List[dict], op: Dict[str, Any]) -> bool:
    anchor = _anchor(op)
    if op["op"] == "split":
        return any(s["id"] == anchor for t in analysis_tasks for s in t["steps"])
    return any(t["steps"][0]["id"] == anchor for t in analysis_tasks)
