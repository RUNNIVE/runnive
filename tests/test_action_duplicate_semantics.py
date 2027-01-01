# SPDX-FileCopyrightText: 2026 ORNel
# SPDX-License-Identifier: GPL-3.0-only
"""액션 라이브러리의 ⋯ → 복제: 독립된 새 액션을 하나 만든다.

사이클은 액션을 **참조**한다(action_id). 복제가 그 참조를 건드리면 "한 사이클에서만 다르게 쓰려고
복제했더니 다른 사이클들이 사본을 가리키게 됐다"가 된다. 대기·반복·꺼두기는 사이클 스텝의 설정이라
액션을 복제해도 따라가지 않는다(애초에 액션에 없다).
"""
import copy

from macro_core import MacroEngine


def _server_with(engine):
    import backend.server as srv
    saved = (srv.engine, srv.save_snapshot, srv.broadcast_status, srv.broadcast_state_update)
    srv.engine = engine
    srv.save_snapshot = lambda *a, **k: None
    srv.broadcast_status = lambda *a, **k: None
    srv.broadcast_state_update = lambda *a, **k: None
    return srv, saved


def _restore(srv, saved):
    srv.engine, srv.save_snapshot, srv.broadcast_status, srv.broadcast_state_update = saved


def _engine():
    e = MacroEngine()
    e.actions = {
        "a1": {"id": "a1", "type": "single", "name": "로그인 클릭 001", "coords": [[10, 20]],
               "memo": "로그인 화면이 변경되면 다시 지정",
               "retry_enabled": True, "retry_cond_index": 0, "retry_max": 2},
        "a2": {"id": "a2", "type": "key_down", "name": "엔터", "key": "enter"},
        "a3": {"id": "a3", "type": "single", "name": "미사용", "coords": [[1, 1]]},
    }
    e.action_order = ["a1", "a2", "a3"]
    e.cycles = [
        {"name": "[로그인] 아이디", "actions": [
            {"action_id": "a1", "interval": 3, "interval_unit": "s", "loop_mode": "count", "loop_count": 5},
            {"action_id": "a2"}]},
        {"name": "정리", "actions": [{"action_id": "a1", "enabled": False}]},
    ]
    return e


def test_공유_액션을_복제하면_독립된_새_액션이_생기고_사이클은_원본을_그대로_가리킨다():
    e = _engine()
    before_cycles = copy.deepcopy(e.cycles)
    before_src = copy.deepcopy(e.actions["a1"])
    srv, saved = _server_with(e)
    try:
        res = srv.duplicate_action(srv.ActionDuplicateRequest(action_id="a1"))
    finally:
        _restore(srv, saved)
    assert res["status"] == "duplicated"
    new_id = res["action_id"]
    assert new_id not in ("a1", "a2", "a3")
    new = e.actions[new_id]
    assert new["id"] == new_id
    assert new["name"] == "로그인 클릭 001 사본"
    # 동작·메모·재시도 같은 액션 자체의 설정은 그대로 옮긴다
    for key in ("type", "coords", "memo", "retry_enabled", "retry_cond_index", "retry_max"):
        assert new[key] == before_src[key], key
    # 스텝 설정(대기·반복·꺼두기)은 액션이 아니다 - 사본에 섞여 들어가지 않는다
    for key in ("interval", "loop_mode", "loop_count", "enabled"):
        assert key not in new, key
    # 원본과 사이클 참조는 그대로, 사본은 어느 사이클에도 없다
    assert e.actions["a1"] == before_src
    assert e.cycles == before_cycles
    assert all(st.get("action_id") != new_id for c in e.cycles for st in c["actions"])
    # 원본 바로 아래
    assert e.action_order == ["a1", new_id, "a2", "a3"]
    # 서로 독립: 사본을 고쳐도 원본은 그대로
    new["coords"][0][0] = 999
    assert e.actions["a1"]["coords"] == [[10, 20]]


def test_미사용_액션_복제와_이름이_겹칠_때():
    e = _engine()
    srv, saved = _server_with(e)
    try:
        first = srv.duplicate_action(srv.ActionDuplicateRequest(action_id="a3"))
        second = srv.duplicate_action(srv.ActionDuplicateRequest(action_id="a3"))
        missing = srv.duplicate_action(srv.ActionDuplicateRequest(action_id="없음"))
    finally:
        _restore(srv, saved)
    assert first["name"] == "미사용 사본"
    assert second["name"] != first["name"] and second["name"].startswith("미사용 사본")
    assert missing["status"] == "error"
    assert len(e.actions) == 5
