# SPDX-FileCopyrightText: 2026 ORNel
# SPDX-License-Identifier: GPL-3.0-only
"""조건 삭제의 연쇄 정리가 조건 라이브러리(Step B)의 삭제 확인 창과 같은 숫자를 내는가.

화면(tests/test_condition_library.js)은 tests/fixtures/condition_library_state.json으로
"트리거 N개 · 재시도 M개가 함께 정리됩니다"를 센다. 여기서는 **같은 상태**를 서버에 넣고 실제로
지워서, 서버가 돌려주는 removed_triggers / disabled_retries가 그 숫자와 같은지, 그리고 뒤쪽 번호의
트리거·재시도가 원래 보던 조건을 계속 보는지(번호 당김) 확인한다. 정리 규칙 자체는 바꾸지 않았다.
"""
import copy
import json
import os
import tempfile
from pathlib import Path

import pytest

from macro_core import MacroEngine

FIXTURE = json.loads((Path(__file__).parent / "fixtures" / "condition_library_state.json").read_text(encoding="utf-8"))


def _server():
    os.environ["ORNEL_DATA_DIR"] = tempfile.mkdtemp(prefix="ornel_test_condlib_")
    import backend.server as srv
    srv.engine = MacroEngine()
    e = srv.engine
    e.update_status = lambda m: None
    state = copy.deepcopy(FIXTURE)
    e.conditions = state["conditions"]
    e.actions = state["actions"]
    e.action_order = state["action_order"]
    e.cycles = state["cycles"]
    e.global_sequence = state["global_sequence"]
    e.global_monitors = state["global_monitors"]
    e.global_cycles = []
    e.current_cycle_idx = 0
    srv.undo_history.clear()
    return srv


def _names(srv):
    return [c.get("name") for c in srv.engine.conditions]


def _cond_of(srv, ref):
    """번호가 가리키는 조건의 이름 - 번호가 당겨져도 같은 조건을 보는지 이름으로 확인한다."""
    return srv.engine.conditions[ref]["name"]


@pytest.mark.parametrize("index", sorted(FIXTURE["expected"]["delete"], key=int))
def test_delete_counts_match_library_impact(index):
    srv = _server()
    exp = FIXTURE["expected"]["delete"][index]
    res = srv.delete_condition(srv.ConditionDeleteRequest(index=int(index)))
    assert res["status"] == "deleted"
    assert res["removed_triggers"] == exp["removed_triggers"]
    assert res["disabled_retries"] == exp["disabled_retries"]


def test_delete_first_condition_reindexes_and_removes_pairs():
    srv = _server()
    e = srv.engine
    # 지우기 전: 뒤쪽 조건을 가리키는 것들이 무엇을 보는지 이름으로 적어 둔다
    before_seq = [_cond_of(srv, it["condition_index"]) for it in e.global_sequence if it["type"] == "trigger" and it["condition_index"] != 0]
    srv.delete_condition(srv.ConditionDeleteRequest(index=0))
    assert _names(srv) == [c["name"] for c in FIXTURE["conditions"][1:]], "조건 순서가 바뀌었다"
    # 사이클: 지운 조건의 트리거와 그 짝 trigger_end가 함께 빠지고, 남은 트리거는 원래 조건을 본다
    shape = [[s.get("action_id") or (f"T:{_cond_of(srv, s['cond_index'])}" if s.get("type") == "trigger" else s.get("type"))
              for s in cyc["actions"]] for cyc in e.cycles]
    assert shape == [["a1", "a2", "T:완료 글자", "trigger_end", "a3"], ["a3", "T:준비 완료", "trigger_end"]]
    # 전체 실행: 대기·백그라운드 둘 다 빠지고, 나머지는 같은 조건을 본다
    after_seq = [_cond_of(srv, it["condition_index"]) for it in e.global_sequence if it["type"] == "trigger"]
    assert after_seq == before_seq == ["결제 확인", "준비 완료"]
    assert [it["type"] for it in e.global_sequence] == ["cycle", "trigger", "trigger", "cycle"]
    # 재시도: 지운 조건을 보던 액션은 재시도가 꺼지고, 다른 조건을 보던 액션은 그 조건을 계속 본다
    assert "retry_cond_index" not in e.actions["a1"] and e.actions["a1"]["retry_enabled"] is False
    assert _cond_of(srv, e.actions["a2"]["retry_cond_index"]) == "완료 글자"
    # 옛 형식 감시도 함께 정리된다
    assert e.global_monitors == []


def test_delete_unused_condition_touches_nothing_else():
    srv = _server()
    e = srv.engine
    snapshot = copy.deepcopy((e.cycles, e.global_sequence, e.actions, e.global_monitors))
    res = srv.delete_condition(srv.ConditionDeleteRequest(index=7))
    assert (res["removed_triggers"], res["disabled_retries"]) == (0, 0)
    assert copy.deepcopy((e.cycles, e.global_sequence, e.actions, e.global_monitors)) == snapshot
    assert len(e.conditions) == 7


def test_delete_then_undo_from_condition_tab_restores_everything():
    """알림의 [되돌리기]는 기존 탭별 실행 취소(save_snapshot)를 그대로 쓴다 - 실제 HTTP 길로 확인."""
    from tests.test_undo_per_tab_http import _post
    srv = _server()
    srv._undo_loose_pending = None
    before = copy.deepcopy((srv.engine.conditions, srv.engine.cycles, srv.engine.global_sequence,
                            srv.engine.actions, srv.engine.global_monitors))
    res = _post(srv, "/api/condition/delete", {"index": 0}, tab="condition")
    assert (res["status"], res["removed_triggers"], res["disabled_retries"]) == ("deleted", 4, 1)
    assert len(srv.engine.conditions) == 7
    undone = _post(srv, "/api/engine/undo", {"scope": "condition"}, tab="condition")
    assert undone.get("status") not in ("error", "nothing_to_undo", "conflict"), undone
    after = copy.deepcopy((srv.engine.conditions, srv.engine.cycles, srv.engine.global_sequence,
                           srv.engine.actions, srv.engine.global_monitors))
    assert after == before
