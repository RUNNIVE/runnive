# SPDX-FileCopyrightText: 2026 ORNel
# SPDX-License-Identifier: GPL-3.0-only
"""전체 실행 화면(Step D)이 쓰는 서버 요청 - 저장 모양과 실행 취소 단위가 예전과 같다.

화면은 실행 흐름과 백그라운드 감시를 따로 보여 주지만 저장은 global_sequence 한 줄 그대로다.
- 한 구역 안에서 순서를 바꾸면 그 구역이 쓰던 칸에만 다시 채운다 → 다른 구역 항목의 자리·내용은 그대로.
- 사이클 하나 추가, 순서 바꾸기, 반복 설정 바꾸기는 각각 요청 한 번 → 실행 취소 한 번에 돌아간다.
실제 화면이 쓰는 HTTP 길(X-Ornel-Tab 포함)로 확인한다.
"""
import copy

from tests.test_condition_library_delete import _server
from tests.test_undo_per_tab_http import _post


def _cycle(i):
    return {"type": "cycle", "cycle_index": i, "interval_mode": "fixed", "interval": 0.0, "interval_unit": "s",
            "loop_mode": "once", "loop_count": 1, "loop_duration": 60.0}


def _setup():
    srv = _server()
    e = srv.engine
    e.cycles = [{"name": f"사이클 {i}", "actions": []} for i in range(3)]
    e.global_sequence = [
        _cycle(0),
        {"type": "trigger", "condition_index": 0, "is_background": True, "target_type": "none"},
        {"type": "trigger", "condition_index": 1, "is_background": False, "target_type": "none", "timeout": 5},
        _cycle(1),
        {"type": "trigger", "condition_index": 2, "is_background": True, "target_type": "none"},
    ]
    e.global_loop_mode, e.global_loop_count = "count", 3
    srv.undo_history.clear()
    srv._undo_loose_pending = None
    return srv


def _undo(srv):
    res = _post(srv, "/api/engine/undo", {"scope": "global"}, tab="global")
    assert res.get("status") not in ("error", "nothing_to_undo", "conflict"), res


def test_reorder_inside_flow_keeps_background_slots_and_undoes_once():
    srv = _setup()
    before = copy.deepcopy(srv.engine.global_sequence)
    # 화면에서 실행 흐름 [사이클0, 대기, 사이클1]을 [사이클1, 사이클0, 대기]로 끌어 놓았을 때 보내는 줄
    flow_slots = [0, 2, 3]
    new_flow = [before[3], before[0], before[2]]
    seq = copy.deepcopy(before)
    for slot, item in zip(flow_slots, new_flow):
        seq[slot] = copy.deepcopy(item)
    res = _post(srv, "/api/settings/global_sequence", {"sequence": seq}, tab="global")
    assert res["status"] == "updated"
    got = srv.engine.global_sequence
    assert got[1] == before[1] and got[4] == before[4], "백그라운드 감시의 칸이 움직였다"
    assert [got[i] for i in flow_slots] == new_flow
    _undo(srv)
    assert srv.engine.global_sequence == before, "순서 바꾸기가 실행 취소 한 번에 돌아가지 않았다"


def test_add_cycle_at_end_undoes_once():
    srv = _setup()
    before = copy.deepcopy(srv.engine.global_sequence)
    seq = copy.deepcopy(before) + [_cycle(2)]
    assert _post(srv, "/api/settings/global_sequence", {"sequence": seq}, tab="global")["status"] == "updated"
    assert srv.engine.global_sequence[-1] == _cycle(2) and srv.engine.global_sequence[:-1] == before
    _undo(srv)
    assert srv.engine.global_sequence == before


def test_repeat_change_undoes_once():
    srv = _setup()
    assert _post(srv, "/api/settings/global", {"loop_mode": "duration", "loop_duration": 30, "loop_duration_unit": "m"},
                 tab="global")["status"] == "success"
    assert (srv.engine.global_loop_mode, srv.engine.global_loop_duration, srv.engine.global_loop_duration_unit) == ("duration", 30, "m")
    _undo(srv)
    assert (srv.engine.global_loop_mode, srv.engine.global_loop_count) == ("count", 3)


def test_background_position_has_no_runtime_meaning():
    """백그라운드 감시를 실행 흐름 사이 어디에 두든 엔진이 실행 흐름을 도는 순서와 감시 목록은 같다(Case A의 근거)."""
    from macro_core import MacroEngine

    def run(sequence):
        engine = MacroEngine()
        engine.cycles = [{"name": f"사이클 {i}", "actions": []} for i in range(3)]
        engine.conditions = [{"cond_type": "variable", "name": f"조건{i}", "var_name": "v", "var_operator": "==", "var_value": 1}
                             for i in range(3)]
        engine.global_sequence = sequence
        engine.global_loop_mode, engine.global_loop_count = "count", 1
        engine._is_running_value = True
        order = []
        engine._execute_cycle_logic = lambda i: order.append(("cycle", i))
        engine._execute_sequence_trigger = lambda item: order.append(("wait", item["condition_index"]))
        engine._sleep_with_check = lambda *_a: None
        engine._now = lambda: 0.0
        engine._check_global_duration = lambda: None
        engine._complete_run = lambda _m: setattr(engine, "_is_running_value", False)
        engine._macro_loop()
        return order

    bg0 = {"type": "trigger", "condition_index": 0, "is_background": True}
    bg2 = {"type": "trigger", "condition_index": 2, "is_background": True}
    wait1 = {"type": "trigger", "condition_index": 1, "is_background": False}
    a = run([_cycle(0), bg0, wait1, _cycle(1), bg2])
    b = run([bg0, bg2, _cycle(0), wait1, _cycle(1)])
    c = run([_cycle(0), wait1, _cycle(1), bg2, bg0])
    assert a == b == c == [("cycle", 0), ("wait", 1), ("cycle", 1)]
