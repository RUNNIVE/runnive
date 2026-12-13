# SPDX-FileCopyrightText: 2026 ORNel
# SPDX-License-Identifier: GPL-3.0-only
"""사이클 트리거 설정 창(Step C)이 쓰는 서버 요청 - 저장 모양·실행 의미는 그대로다.

- 추가할 때 조건·설정·자리를 **한 요청**으로 보낼 수 있다 → 실행 취소 한 번에 통째로 되돌아간다.
  (설정 없이 보내면 예전과 똑같이 맨 끝에 기본값으로 붙는다.)
- 수정할 때 감시할 조건을 바꿀 수 있다(cond_index - 처음 넣을 때와 같은 칸). 없는 조건·잘못된 값은 거절한다.
- 트리거와 짝 trigger_end는 언제나 함께 다닌다.
실제 화면이 쓰는 HTTP 길(X-Ornel-Tab 포함)로 확인한다.
"""
import copy

from tests.test_condition_library_delete import _server
from tests.test_undo_per_tab_http import _post


def _shape(srv, cycle=0):
    out = []
    for s in srv.engine.cycles[cycle]["actions"]:
        if s.get("type") == "trigger":
            out.append(f"T{s['cond_index']}")
        elif s.get("type") == "trigger_end":
            out.append("END")
        else:
            out.append(s.get("action_id"))
    return out


SETTINGS = dict(timeout=5, timeout_unit="s", after_trigger="stop", not_detected_action="restart",
                remote_alert_on_trigger=True)


def test_add_with_settings_places_pair_before_chosen_step_and_undoes_in_one_step():
    srv = _server()
    srv._undo_loose_pending = None
    before = copy.deepcopy(srv.engine.cycles)
    # 로그인 사이클: [a1, T0, END, a2, T1, END, a3] - a2(3번 자리) 앞에 조건 2를 기다리는 트리거
    res = _post(srv, "/api/cycle/trigger/add",
                dict(cycle_index=0, condition_index=2, target_step_index=3, **SETTINGS), tab="cycle")
    assert res["status"] == "added"
    assert _shape(srv) == ["a1", "T0", "END", "T2", "END", "a2", "T1", "END", "a3"]
    new = srv.engine.cycles[0]["actions"][3]
    assert (new["timeout"], new["after_trigger"], new["not_detected_action"], new["remote_alert_on_trigger"]) == (5, "stop", "restart", True)
    undone = _post(srv, "/api/engine/undo", {"scope": "cycle"}, tab="cycle")
    assert undone.get("status") not in ("error", "nothing_to_undo", "conflict"), undone
    assert srv.engine.cycles == before, "실행 취소 한 번에 추가가 통째로 되돌아가지 않았다"


def test_add_without_settings_is_unchanged_legacy_behavior():
    srv = _server()
    res = _post(srv, "/api/cycle/trigger/add", {"cycle_index": 1, "condition_index": 4}, tab="cycle")
    assert res["status"] == "added"
    assert srv.engine.cycles[1]["actions"][-2:] == [{"type": "trigger", "cond_index": 4}, {"type": "trigger_end"}]


def test_add_with_bad_settings_is_rejected_and_adds_nothing():
    srv = _server()
    before = copy.deepcopy(srv.engine.cycles)
    res = _post(srv, "/api/cycle/trigger/add",
                dict(cycle_index=0, condition_index=1, after_trigger="explode"), tab="cycle")
    assert res["status"] == "error"
    assert srv.engine.cycles == before, "거절했는데 트리거가 생겼다"


def test_edit_can_change_condition_and_keeps_pair_and_settings():
    srv = _server()
    srv._undo_loose_pending = None
    res = _post(srv, "/api/cycle/trigger/edit",
                dict(cycle_index=0, step_index=1, condition_index=5, **SETTINGS), tab="cycle")
    assert res["status"] == "edited"
    assert _shape(srv) == ["a1", "T5", "END", "a2", "T1", "END", "a3"]
    # 조건을 안 보내면 그대로 둔다
    res = _post(srv, "/api/cycle/trigger/edit",
                dict(cycle_index=0, step_index=1, timeout=1, after_trigger="resume", not_detected_action="skip"), tab="cycle")
    assert res["status"] == "edited" and _shape(srv)[1] == "T5"


def test_edit_rejects_missing_or_bad_condition():
    srv = _server()
    before = copy.deepcopy(srv.engine.cycles)
    # (참/거짓은 요청 검사가 숫자로 바꿔 받는다 - 추가 요청의 condition_index와 같은 규칙이라 여기선 보지 않는다)
    for bad in (99, -1, len(srv.engine.conditions)):
        res = _post(srv, "/api/cycle/trigger/edit",
                    dict(cycle_index=0, step_index=1, condition_index=bad, **SETTINGS), tab="cycle")
        assert res["status"] == "error", bad
    assert srv.engine.cycles == before


def test_condition_library_usage_follows_trigger_reference():
    """사용처는 번호로 센다 - 조건을 바꾸면 옛 조건의 사용처는 줄고 새 조건은 는다(조건 순서는 그대로)."""
    srv = _server()
    names = [c["name"] for c in srv.engine.conditions]

    def uses(ci):
        return sum(1 for cyc in srv.engine.cycles for s in cyc["actions"]
                   if s.get("type") == "trigger" and s.get("cond_index") == ci)
    u0, u5 = uses(0), uses(5)
    _post(srv, "/api/cycle/trigger/edit", dict(cycle_index=0, step_index=1, condition_index=5, **SETTINGS), tab="cycle")
    assert (uses(0), uses(5)) == (u0 - 1, u5 + 1)
    assert [c["name"] for c in srv.engine.conditions] == names
