# SPDX-FileCopyrightText: 2026 ORNel
# SPDX-License-Identifier: GPL-3.0-only
"""2026-12-31 디버깅 - 범위를 정하지 않은 실행 취소·다시 실행(홈·실행 지도·AI 이어가기 등).

다시 실행이 편집 번호가 가장 큰 것부터 골라서, 여러 범위를 취소한 뒤 다시 실행하면 충돌 창이 뜨고
'그래도 다시 실행'을 누르면 같은 액션이 사이클에 두 번 들어갔다. 섞어 고친 것을 n번 취소하고 n번 다시 실행하면
묻지 않고 걸음마다 그때 모습 그대로여야 한다.
"""
import copy
import random

from tests.test_undo_fuzz import _무작위편집, _새상태
from tests.test_undo_per_tab_http import _add_click, _call, _post, _server, _steps
from backend.undo_history import UndoHistory

KEEP = ("actions", "action_order", "cycles", "conditions", "variables", "global_sequence", "global_settings")
MOVE = {"cycle_index": 0, "from_index": 0, "to_index": 1}


def test_섞어_고친_것을_모두_취소하고_다시_실행하면_걸음마다_그때_모습이다():
    mixed = 0
    for seed in range(200):
        rnd, history, state, seen, scopes = random.Random(seed), UndoHistory(), _새상태(), [], set()
        seen.append(copy.deepcopy(state))
        for _ in range(rnd.randrange(2, 12)):
            before = copy.deepcopy(state)
            hint = _무작위편집(state, rnd)
            entry = history.record(before, copy.deepcopy(state), hint)
            if entry:
                seen.append(copy.deepcopy(state))
                scopes.add(entry.scope)
        mixed += len(scopes) > 1
        steps = rnd.randrange(1, len(seen)) if len(seen) > 1 else 0
        for _ in range(2):              # 한 번 더 왕복해도 같다
            for at in range(len(seen) - 2, len(seen) - 2 - steps, -1):
                result = history.undo(history.latest_scope(), state)
                assert result["status"] == "ok", (seed, result)
                state = result["state"]
                assert state == seen[at], (seed, at)
            for at in range(len(seen) - steps, len(seen)):
                result = history.redo(history.latest_scope("redo"), state)
                assert result["status"] == "ok", (seed, result)
                state = result["state"]
                assert state == seen[at], (seed, at)
    assert mixed > 100


def test_취소한_뒤_새로_고친_것을_취소하면_그것부터_다시_실행한다():
    """다시 실행은 마지막에 취소한 것부터다 - 편집 번호가 작은 것부터가 아니다."""
    history, state = UndoHistory(), _새상태()

    def edit(scope, change):
        nonlocal state
        before = copy.deepcopy(state)
        change(state)
        history.record(before, copy.deepcopy(state), scope)

    def move(which):
        nonlocal state
        scope = history.latest_scope(which)
        result = getattr(history, which)(scope, state)
        assert result["status"] == "ok"
        state = result["state"]
        return scope

    edit("action", lambda s: s["actions"]["A0"].update(name="가"))
    assert move("undo") == "action"
    edit("cycle", lambda s: s["cycles"][0].update(name="나"))
    assert [move("undo"), move("redo"), move("redo")] == ["cycle", "cycle", "action"]
    # 방금 다시 실행한 것이 마지막에 한 일이다
    assert [move("undo"), move("undo")] == ["action", "cycle"]


def _macro(server):
    status, state = _call(server, "GET", "/api/state")
    assert status == 200
    return copy.deepcopy({key: state.get(key) for key in KEEP})


def test_홈에서_추가하고_옮긴_것을_두_번_취소하고_두_번_다시_실행한다():
    s = _server()
    a, b = _add_click(s), _add_click(s)
    _post(s, "/api/cycle/action/move", MOVE, tab="home")
    assert _steps(s) == [b, a]
    for path, want in (("undo", [a, b]), ("undo", [a]), ("redo", [a, b]), ("redo", [b, a])):
        result = _post(s, f"/api/engine/{path}", tab="home")
        assert result["status"] == {"undo": "undone", "redo": "redone"}[path], (path, result)
        assert _steps(s) == want


def _server_edit(s, rnd, n):
    """서버의 실제 편집 길로 액션·사이클·조건·변수·트리거·전체 순서 가운데 하나를 고친다."""
    engine, cycle = s.engine, rnd.randrange(len(s.engine.cycles))
    kinds = ["action", "cycle", "variable", "condition", "sequence", "rename"]
    if len(engine.cycles[cycle]["actions"]) > 1:
        kinds += ["move", "remove"]
    if engine.conditions:
        kinds += ["trigger"]
    kind = rnd.choice(kinds)
    if kind == "action":
        _add_click(s, tab=rnd.choice(["home", "action"]), cycle_index=cycle)
    elif kind == "cycle":
        _post(s, "/api/cycle/add", tab=rnd.choice(["home", "cycle"]))
    elif kind == "variable":
        _post(s, "/api/variables/add", {"name": f"v{n}", "value": n}, tab="condition")
    elif kind == "condition":
        _post(s, "/api/condition/add", {"cond_type": "variable", "var_name": "v", "var_operator": ">", "var_value": n,
                                        "name": f"조건{n}"}, tab="condition")
    elif kind == "sequence":
        items = copy.deepcopy(engine.global_sequence) + [{"type": "cycle", "cycle_index": cycle, "loop_mode": "once"}]
        _post(s, "/api/settings/global_sequence", {"sequence": items}, tab="global")
    elif kind == "rename":
        _post(s, "/api/cycle/edit", {"cycle_index": cycle, "name": f"이름{n}"}, tab="cycle")
    elif kind == "move":
        _post(s, "/api/cycle/action/move", dict(MOVE, cycle_index=cycle), tab="home")
    elif kind == "remove":
        _post(s, "/api/cycle/action/remove", {"cycle_index": cycle, "action_index_in_cycle": 0}, tab="cycle")
    elif kind == "trigger":
        _post(s, "/api/cycle/trigger/add", {"cycle_index": cycle, "condition_index": 0}, tab="cycle")
    return kind


def test_서버_길로_섞어_고친_것도_취소와_다시_실행이_걸음마다_맞는다():
    done, scopes = set(), set()
    for seed in range(6):
        rnd, s = random.Random(seed), _server()
        seen = [_macro(s)]
        for n in range(12):
            kind = _server_edit(s, rnd, n)
            now = _macro(s)
            if now != seen[-1]:
                seen.append(now)
                done.add(kind)
        for want in reversed(seen[:-1]):
            result = _post(s, "/api/engine/undo", tab="home")
            assert result["status"] == "undone", (seed, result)
            scopes.add(result["scope"])
            assert _macro(s) == want, seed
        for want in seen[1:]:
            result = _post(s, "/api/engine/redo", tab="home")
            assert result["status"] == "redone", (seed, result)
            assert _macro(s) == want, seed
    assert done >= {"action", "cycle", "variable", "condition", "sequence", "trigger", "move"}, done
    assert scopes >= {"action", "cycle", "condition", "global"}, scopes


def test_예약만_기다리는_리허설도_상태에_리허설이라고_나온다():
    """기다리기만 하면 실행 상태(execution_status)가 오지 않아 '예약 ON — 대기 중'으로 보였다."""
    s = _server()
    seen = []
    for running, dry in ((False, True), (True, True), (True, False)):
        s.engine.is_running, s.engine.dry_run = running, dry
        seen.append(_call(s, "GET", "/api/state")[1]["is_dry_run"])
    assert seen == [False, True, False]
