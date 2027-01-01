# SPDX-FileCopyrightText: 2026 ORNel
# SPDX-License-Identifier: GPL-3.0-only
"""↩ 탭마다 따로 도는 실행 취소 (backend/undo_history.py).

사용자 요청: 실행 취소·다시 실행·전체 삭제를 액션/사이클/조건/전체 실행 관리 탭에 각각 두고,
**그 탭에서 한 일만** 되돌리게. 예전엔 어느 탭에서 누르든 매크로 전체의 가장 최근 편집이 되돌아가서,
사이클 탭에서 누른 실행 취소가 액션 탭에서 방금 지운 액션을 되살렸다.

엔진 없이 상태 dict만으로 시험한다(모양은 server._capture_snapshot과 같다).
"""
import copy
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from backend.undo_history import UndoHistory, classify, diff


def _state():
    return {
        "actions": {"a1": {"name": "로그인"}, "a2": {"name": "검색"}},
        "action_order": ["a1", "a2"],
        "cycles": [
            {"name": "사이클 1", "actions": [{"action_id": "a1"}, {"action_id": "a2"}]},
            {"name": "사이클 2", "actions": [{"action_id": "a2"}]},
        ],
        "current_cycle_idx": 0,
        "conditions": [{"name": "버튼", "cond_type": "image"}],
        "variables": {"횟수": 0},
        "variable_initial": {"횟수": 0},
        "global_sequence": [{"type": "cycle", "cycle_index": 0}],
        "global_loop_count": 1,
    }


class _Macro:
    """편집할 때마다 기록을 남기는 흉내 앱."""

    def __init__(self):
        self.state = _state()
        self.history = UndoHistory()

    def edit(self, tab, fn):
        before = copy.deepcopy(self.state)
        fn(self.state)
        return self.history.record(before, copy.deepcopy(self.state), tab)

    def undo(self, scope, force=False):
        res = self.history.undo(scope, self.state, force)
        if res["status"] == "ok":
            self.state = res["state"]
        return res

    def redo(self, scope, force=False):
        res = self.history.redo(scope, self.state, force)
        if res["status"] == "ok":
            self.state = res["state"]
        return res


def _delete_action(state, aid):
    del state["actions"][aid]
    state["action_order"].remove(aid)
    for cycle in state["cycles"]:
        cycle["actions"] = [s for s in cycle["actions"] if s.get("action_id") != aid]


# ── 핵심: 탭마다 따로 ─────────────────────────────────────────────────────
def test_사이클_탭의_실행_취소는_액션_탭에서_한_일을_되돌리지_않는다():
    """**사용자가 겪은 문제.** 이름 바꾸기(사이클) → 액션 삭제(액션) → 사이클 탭에서 실행 취소."""
    m = _Macro()
    m.edit("cycle", lambda s: s["cycles"][1].update(name="보스전"))
    m.edit("action", lambda s: _delete_action(s, "a1"))

    assert m.undo("cycle")["status"] == "ok"
    assert m.state["cycles"][1]["name"] == "사이클 2", "사이클 탭의 이름 변경이 안 되돌아갔다"
    assert "a1" not in m.state["actions"], "사이클 탭의 실행 취소가 액션 탭에서 삭제한 액션을 복원했다"


def test_액션을_지운_것을_되돌리면_사이클_속_자리까지_돌아온다():
    """범위마다 자기 칸만 되돌리면 액션은 돌아와도 사이클 스텝은 빈 채로 남는다."""
    m = _Macro()
    original = copy.deepcopy(m.state)
    m.edit("action", lambda s: _delete_action(s, "a2"))
    assert m.undo("action")["status"] == "ok"
    assert m.state == original


def test_다른_탭에서_다른_자리를_바꾼_것은_그대로_남는다():
    m = _Macro()
    m.edit("action", lambda s: _delete_action(s, "a1"))            # 사이클 1의 스텝 목록이 바뀜
    m.edit("cycle", lambda s: s["cycles"][1].update(name="보스전"))  # 사이클 2의 이름
    m.edit("global", lambda s: s.update(global_loop_count=5))
    assert m.undo("action")["status"] == "ok"
    assert "a1" in m.state["actions"] and m.state["cycles"][0]["actions"][0] == {"action_id": "a1"}
    assert m.state["cycles"][1]["name"] == "보스전"
    assert m.state["global_loop_count"] == 5


def test_다시_실행은_같은_탭_안에서만():
    m = _Macro()
    m.edit("condition", lambda s: s["conditions"].append({"name": "텍스트", "cond_type": "text"}))
    m.edit("global", lambda s: s.update(global_loop_count=3))
    assert m.undo("condition")["status"] == "ok"
    assert len(m.state["conditions"]) == 1
    assert not m.history.can_redo("global") and m.history.can_redo("condition")
    assert m.redo("condition")["status"] == "ok"
    assert len(m.state["conditions"]) == 2 and m.state["global_loop_count"] == 3


def test_같은_탭에서_새로_편집하면_그_탭의_다시_실행만_사라진다():
    m = _Macro()
    m.edit("cycle", lambda s: s["cycles"][0].update(name="A"))
    m.edit("action", lambda s: s["actions"]["a1"].update(name="B"))
    m.undo("cycle")
    m.undo("action")
    m.edit("cycle", lambda s: s["cycles"][1].update(name="C"))
    assert not m.history.can_redo("cycle")
    assert m.history.can_redo("action"), "사이클 편집이 액션 탭의 다시 실행까지 삭제했다"


# ── 겹칠 때는 말없이 덮어쓰지 않는다 ─────────────────────────────────────────
def test_같은_목록을_다른_탭이_더_고쳐도_겹치지_않으면_합쳐서_되돌린다():
    """사이클 추가(사이클 탭) 뒤 스텝 편집(액션 탭)은 흔한 순서다. 목록 전체를 한 자리로 보면
    되돌릴 때마다 충돌 창이 뜬다. 그 편집이 넣은 것만 빼고, 뺀 것만 제자리에 넣는다."""
    m = _Macro()
    m.edit("action", lambda s: _delete_action(s, "a1"))                     # 사이클 1 스텝: [a2]
    m.edit("cycle", lambda s: s["cycles"][0]["actions"].append({"action_id": "a2"}))  # [a2, a2]
    res = m.undo("action")
    assert res["status"] == "ok", res
    assert m.state["cycles"][0]["actions"] == [{"action_id": "a1"}, {"action_id": "a2"}, {"action_id": "a2"}]

    m2 = _Macro()
    m2.edit("cycle", lambda s: s["cycles"].append({"name": "사이클 3", "actions": []}))
    m2.edit("action", lambda s: _delete_action(s, "a2"))                   # 사이클 1·2의 스텝이 바뀜
    res = m2.undo("cycle")
    assert res["status"] == "ok", res
    assert [c["name"] for c in m2.state["cycles"]] == ["사이클 1", "사이클 2"]
    assert m2.state["cycles"][0]["actions"] == [{"action_id": "a1"}], "나중에 액션 탭에서 한 일이 삭제됐다"


def test_그_뒤에_다른_탭이_같은_자리를_바꿨으면_멈추고_알린다():
    m = _Macro()
    m.edit("action", lambda s: _delete_action(s, "a1"))                     # 사이클 1 스텝: [a2]
    # 사이클 탭이 남은 스텝(a2)까지 지웠다 - 되살릴 a1이 들어갈 자리의 이웃이 없다
    m.edit("cycle", lambda s: s["cycles"][0].update(actions=[]))
    res = m.undo("action")
    assert res["status"] == "conflict", res
    assert res["fields"] == ["cycles"] and res["later_scopes"] == ["cycle"], res
    assert "a1" not in m.state["actions"], "충돌인데 일부만 되돌렸다"
    assert m.history.can_undo("action"), "충돌로 정지했는데 기록이 사라졌다"

    # 사용자가 그래도 하겠다고 하면: 겹친 칸은 그 편집 직전 모습으로
    res = m.undo("action", force=True)
    assert res["status"] == "ok" and res["forced_fields"] == ["cycles"]
    assert m.state["actions"] == _state()["actions"]
    assert m.state["cycles"] == _state()["cycles"], "겹친 칸은 그 편집 직전 모습이어야 한다"


def test_사이클_선택만_바뀐_것은_충돌이_아니다():
    m = _Macro()
    m.edit("cycle", lambda s: (s["cycles"].append({"name": "사이클 3", "actions": []}),
                               s.update(current_cycle_idx=2)))
    m.state["current_cycle_idx"] = 1            # 사용자가 다른 사이클을 골라 봄(편집 아님)
    assert m.undo("cycle")["status"] == "ok"
    assert len(m.state["cycles"]) == 2


def test_실행해서_변수_값이_바뀌어도_변수_추가는_되돌릴_수_있다():
    m = _Macro()
    m.edit("condition", lambda s: (s["variables"].update(점수=0), s["variable_initial"].update(점수=0)))
    m.state["variables"]["점수"] = 7             # 매크로를 한 번 돌렸다
    res = m.undo("condition")
    assert res["status"] == "ok", res
    assert "점수" not in m.state["variables"] and "점수" not in m.state["variable_initial"]


# ── 기록 자체 ────────────────────────────────────────────────────────────
def test_아무것도_안_바뀐_편집은_기록하지_않는다():
    """실패한 요청이 되돌리기 칸을 먹으면, 사용자는 실행 취소를 눌러도 아무 일이 없다고 느낀다."""
    m = _Macro()
    assert m.edit("action", lambda s: None) is None
    assert m.edit("cycle", lambda s: s.update(current_cycle_idx=1)) is None
    assert not any(m.history.can_undo(scope) for scope in ("action", "cycle", "condition", "global"))


def test_탭을_모르는_편집은_바뀐_칸으로_범위를_정한다():
    """홈 탭의 캡처, AI 편집 같은 것. 액션을 만들면 사이클에도 붙지만 그건 액션을 만든 일이다."""
    def add(state):
        state["actions"]["a3"] = {"name": "새"}
        state["action_order"].append("a3")
        state["cycles"][0]["actions"].append({"action_id": "a3"})
    assert classify(diff(_state(), (lambda s: (add(s), s)[1])(_state()))) == "action"
    m = _Macro()
    assert m.edit("home", lambda s: s["conditions"].pop()).scope == "condition"
    assert m.edit(None, lambda s: s.update(global_loop_count=9)).scope == "global"


def test_요청이_끝난_뒤_최종_모습으로_고친다():
    """화면 갱신이 편집 중간에 나가면 그때까지의 차이만 잡힌다. 끝난 뒤 다시 맞춘다."""
    h = UndoHistory()
    before = _state()
    middle = copy.deepcopy(before)
    middle["actions"]["a3"] = {"name": "새"}
    entry = h.record(before, middle, "action")
    final = copy.deepcopy(middle)
    final["action_order"].append("a3")
    fresh = h.refresh(entry, before, final, "action")
    res = h.undo("action", final)
    assert res["status"] == "ok" and res["state"] == before
    assert fresh is not None

    # 끝나고 보니 아무것도 안 바뀌었으면 기록을 지운다
    h2 = UndoHistory()
    e2 = h2.record(before, middle, "action")
    assert h2.refresh(e2, before, copy.deepcopy(before), "action") is None
    assert not h2.can_undo("action")


def test_범위마다_최대_개수를_지킨다():
    h = UndoHistory(max_entries=3)
    state = _state()
    for i in range(5):
        new = copy.deepcopy(state)
        new["global_loop_count"] = i + 10
        h.record(state, new, "global")
        state = new
    assert len(h.entries("global")) == 3
    h.record(_state(), dict(_state(), global_loop_count=99), "cycle")
    assert len(h.entries("global")) == 3, "다른 범위의 기록이 이 범위의 칸을 먹었다"


def test_범위를_말하지_않으면_가장_최근_편집의_범위():
    """예전 API(범위 없이 /api/engine/undo)를 쓰는 쪽을 깨지 않으려고."""
    m = _Macro()
    m.edit("cycle", lambda s: s["cycles"][0].update(name="A"))
    m.edit("condition", lambda s: s["conditions"].clear())
    assert m.history.latest_scope() == "condition"


# ── 되돌리기가 "없는 액션을 가리키는 스텝"을 만들지 않는가 ──────────────
#
# **무작위 편집 시험에서 나온 것.** 맨 위 설명이 말하는 반대 방향(액션을 지우면 스텝도
# 같이 빠진다)은 한 편집 안에 두 칸이 같이 들어 있어 저절로 지켜진다. 그런데 **나중에
# 다른 탭이 그것을 쓰기 시작한** 경우는 편집이 둘로 나뉘어 있어서 아무 충돌도 안 잡혔다.

def test_쓰고_있는_액션을_없애는_되돌리기는_먼저_묻는다():
    """액션을 만들고(액션 탭) 사이클에 넣은 뒤(사이클 탭) 액션 탭에서 실행 취소.

    그냥 되돌리면 액션만 사라지고 스텝은 그 액션을 계속 가리킨 채 남아, 실행할 때
    그 스텝만 조용히 빠진다."""
    m = _Macro()
    m.edit("action", lambda s: (s["actions"].__setitem__("a9", {"name": "새 액션"}),
                                s["action_order"].append("a9")))
    m.edit("cycle", lambda s: s["cycles"][0]["actions"].append({"action_id": "a9"}))

    res = m.undo("action")
    assert res["status"] == "conflict", res
    assert res.get("reason") == "orphan", res
    assert res.get("orphans") == ["a9"], res
    # 아직 아무것도 바뀌지 않았어야 한다.
    assert "a9" in m.state["actions"]


def test_그래도_되돌리겠다면_되돌린다():
    """묻는 것이지 막는 것이 아니다. 사용자가 고르면 그대로 한다."""
    m = _Macro()
    m.edit("action", lambda s: (s["actions"].__setitem__("a9", {"name": "새 액션"}),
                                s["action_order"].append("a9")))
    m.edit("cycle", lambda s: s["cycles"][0]["actions"].append({"action_id": "a9"}))

    res = m.undo("action", force=True)
    assert res["status"] == "ok", res
    assert "a9" not in m.state["actions"]


def test_이미_끊겨_있던_참조는_되돌리기를_막지_않는다():
    """손으로 고친 파일이나 예전 사고로 이미 끊긴 것까지 막으면 되돌리기가 영영 안 된다."""
    m = _Macro()
    m.state["cycles"][0]["actions"].append({"action_id": "처음부터없음"})
    m.edit("action", lambda s: s["actions"]["a1"].update(name="이름 변경함"))

    res = m.undo("action")
    assert res["status"] == "ok", res
    assert m.state["actions"]["a1"]["name"] == "로그인"


def test_액션을_지운_것을_되돌리는_길은_그대로_열려_있다():
    """이건 한 편집 안에 두 칸이 같이 들어 있어 원래부터 지켜지던 경우다 - 새 검사가
    이 길까지 막으면 안 된다."""
    m = _Macro()
    m.edit("action", lambda s: _delete_action(s, "a2"))
    res = m.undo("action")
    assert res["status"] == "ok", res
    assert "a2" in m.state["actions"]
    assert {s["action_id"] for s in m.state["cycles"][0]["actions"]} == {"a1", "a2"}
