# SPDX-FileCopyrightText: 2026 ORNel
# SPDX-License-Identifier: GPL-3.0-only
"""탭별 실행 취소가 다른 탭이 나중에 만든 연결을 끊지 않는가 (backend/undo_history.py).

무작위 편집 시험에서 찾은 것들:
  A. 조건을 만들고(조건 탭) 사이클에 그 조건의 트리거를 넣은 뒤(사이클 탭) 조건 탭에서 실행 취소 →
     조건만 사라지고 트리거가 없는 조건을 가리켰다. 경고도 없었다.
  B. 강제로 되돌린 뒤 다시 실행하면 되돌리기 직전 모습이 아니라 그 편집의 옛 결과가 되살아났다.
  C. 사이클을 만들고(사이클 탭) 실행 순서에 넣은 뒤(전체 실행 탭) 사이클 탭에서 실행 취소 →
     실행 순서가 없는 사이클을 가리켰다.
  D. 강제로 되돌리면 actions는 옛 모습으로 통째로 바뀌는데 action_order는 그대로라 둘이 어긋났다.
"""
import copy

from backend.undo_history import UndoHistory


def _base():
    return {"actions": {}, "action_order": [], "cycles": [{"name": "c0", "actions": []}],
            "conditions": [], "global_sequence": []}


def _edit(history, state, scope, change):
    before = copy.deepcopy(state)
    change(state)
    history.record(before, copy.deepcopy(state), scope)


def test_A_조건을_되돌리면_그_조건을_쓰는_트리거가_있으면_먼저_묻는다():
    h, s = UndoHistory(), _base()
    _edit(h, s, "condition", lambda st: st["conditions"].append({"name": "조건"}))
    _edit(h, s, "cycle", lambda st: st["cycles"][0]["actions"].append({"type": "trigger", "cond_index": 0}))
    result = h.undo("condition", copy.deepcopy(s))
    assert result["status"] == "conflict" and result["reason"] == "condition_orphan", result
    forced = h.undo("condition", copy.deepcopy(s), force=True)
    assert forced["status"] == "ok"              # 사용자가 고르면 되돌리기는 된다


def test_A_재시도와_전체순서_감시도_같이_본다():
    h, s = UndoHistory(), _base()
    _edit(h, s, "condition", lambda st: st["conditions"].append({"name": "조건"}))
    _edit(h, s, "global", lambda st: st["global_sequence"].append(
        {"type": "trigger", "condition_index": 0, "is_background": True}))
    assert h.undo("condition", copy.deepcopy(s))["reason"] == "condition_orphan"

    h, s = UndoHistory(), _base()
    s["actions"]["a"] = {"name": "a"}; s["action_order"] = ["a"]
    _edit(h, s, "condition", lambda st: st["conditions"].append({"name": "조건"}))
    _edit(h, s, "action", lambda st: st["actions"]["a"].update({"retry_enabled": True, "retry_cond_index": 0}))
    assert h.undo("condition", copy.deepcopy(s))["reason"] == "condition_orphan"


def test_B_강제로_되돌리고_다시_실행하면_되돌리기_직전_모습이다():
    h, s = UndoHistory(), _base()
    s["cycles"].append({"name": "c1", "actions": []})
    _edit(h, s, "global", lambda st: st["global_sequence"].append({"type": "cycle", "cycle_index": 1}))

    def delete_cycle(st):                        # 사이클을 지우면 실행 순서 항목도 같이 빠진다
        st["cycles"].pop(1)
        st["global_sequence"] = []
    _edit(h, s, "cycle", delete_cycle)
    before_undo = copy.deepcopy(s)
    first = h.undo("global", copy.deepcopy(s))
    assert first["status"] == "conflict"
    forced = h.undo("global", copy.deepcopy(s), force=True)
    assert forced["status"] == "ok"
    state = forced["state"]
    redo = h.redo("global", copy.deepcopy(state))
    if redo["status"] == "ok":
        state = redo["state"]
    assert state == before_undo, "다시 실행이 삭제된 사이클의 옛 번호를 복원했습니다"


def test_C_사이클을_되돌리면_그_사이클을_쓰는_실행순서가_있으면_먼저_묻는다():
    h, s = UndoHistory(), _base()
    _edit(h, s, "cycle", lambda st: st["cycles"].append({"name": "c1", "actions": []}))
    _edit(h, s, "global", lambda st: st["global_sequence"].append({"type": "cycle", "cycle_index": 1}))
    result = h.undo("cycle", copy.deepcopy(s))
    assert result["status"] == "conflict" and result["reason"] == "cycle_orphan", result


def test_D_강제로_되돌려도_액션과_표시순서가_어긋나지_않는다():
    h, s = UndoHistory(), _base()
    _edit(h, s, "action", lambda st: (st["actions"].update({"a": {"name": "a"}}), st["action_order"].append("a")))
    # 조건 탭 편집이 actions까지 건드린 다음(조건 삭제가 재시도를 끄는 것처럼), 액션 탭이 액션을 더 만든다.
    def cond_edit(st):
        st["conditions"].append({"name": "조건"})
        st["actions"]["a"]["memo"] = "조건 탭에서 변경됨"
    _edit(h, s, "condition", cond_edit)
    _edit(h, s, "action", lambda st: (st["actions"].update({"b": {"name": "b"}}), st["action_order"].append("b"),
                                      st["actions"]["a"].update({"memo": "액션 탭에서 또 변경됨"})))
    forced = h.undo("condition", copy.deepcopy(s), force=True)
    assert forced["status"] == "ok"
    state = forced["state"]
    assert set(state["action_order"]) == set(state["actions"]), (state["action_order"], list(state["actions"]))
    assert len(state["action_order"]) == len(set(state["action_order"]))


def test_연결이_안_끊기면_예전처럼_바로_되돌린다():
    h, s = UndoHistory(), _base()
    _edit(h, s, "condition", lambda st: st["conditions"].append({"name": "조건"}))
    assert h.undo("condition", copy.deepcopy(s))["status"] == "ok"
