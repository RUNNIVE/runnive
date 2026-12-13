# SPDX-FileCopyrightText: 2026 ORNel
# SPDX-License-Identifier: GPL-3.0-only
"""🤖 AI 판단 조건을 조건 만들기 창(/api/condition/add, /edit)으로 만들고 고친다.

예전엔 .ams로만 만들 수 있었고, 이 API는 "알 수 없는 조건 종류"로 거절했다. 창에서 만든 조건이
스크립트로 만든 것과 **같은 모양**이어야 AI가 실행할 때 똑같이 멈추고 답을 기다린다.
"""
import copy
import tempfile

import script_format


def _fresh_server():
    import backend.server as server
    from macro_core import MacroEngine

    server.engine = MacroEngine()
    server.engine.update_status = lambda _message: None
    server.undo_history.clear()
    server._undo_loose_pending = None
    return server


def _add(server, **kw):
    base = {"cond_type": "agent", "agent_prompt": "결제 완료 안내가 보이나요?",
            "agent_choices": ["예", "아니오"], "search_regions": [[0, 0, 100, 100]]}
    base.update(kw)
    return server.add_condition(server.ConditionAddRequest(**base))


def test_AI_판단_조건을_만든다():
    server = _fresh_server()
    res = _add(server)
    assert res["status"] == "added", res
    cond = server.engine.conditions[0]
    assert cond["cond_type"] == "agent"
    assert cond["agent_prompt"] == "결제 완료 안내가 보이나요?"
    assert cond["agent_choices"] == ["예", "아니오"]
    assert cond["search_regions"] == [[0, 0, 100, 100]]
    assert cond["agent_checkpoint_id"]
    assert "trigger_mode" not in cond and "poll_interval" not in cond


def test_질문과_답이_제대로_아니면_거절한다():
    server = _fresh_server()
    for kw in ({"agent_prompt": " "}, {"agent_choices": ["예"]}, {"agent_choices": ["예", "예"]},
               {"agent_choices": ["예", ""]}):
        assert _add(server, **kw)["status"] == "error", kw
    assert server.engine.conditions == []


def test_두_조건이_같은_답_이름을_나눠_쓰지_않는다():
    server = _fresh_server()
    _add(server)
    _add(server)
    ids = [c["agent_checkpoint_id"] for c in server.engine.conditions]
    assert len(set(ids)) == 2, ids


def test_고치면_질문이_바뀌고_답_이름은_그대로다():
    server = _fresh_server()
    _add(server)
    checkpoint = server.engine.conditions[0]["agent_checkpoint_id"]
    res = server.edit_condition(server.ConditionEditRequest(
        index=0, agent_prompt="로그인 화면인가요?", agent_choices=["네", "아니요"]))
    assert res["status"] == "updated", res
    cond = server.engine.conditions[0]
    assert cond["agent_prompt"] == "로그인 화면인가요?" and cond["agent_choices"] == ["네", "아니요"]
    assert cond["agent_checkpoint_id"] == checkpoint


def test_빈_질문으로_고치면_거절하고_그대로_둔다():
    server = _fresh_server()
    _add(server)
    before = copy.deepcopy(server.engine.conditions)
    res = server.edit_condition(server.ConditionEditRequest(index=0, agent_prompt=""))
    assert res["status"] == "error"
    assert server.engine.conditions == before


def test_창에서_만든_AI_판단은_스크립트를_다녀와도_같다():
    server = _fresh_server()
    _add(server, name="결제확인")
    state = {"actions": {}, "action_order": [], "cycles": [{"name": "c", "actions": []}],
             "conditions": server.engine.conditions, "variables": {}, "variable_initial": {},
             "global_sequence": []}
    assets = tempfile.mkdtemp(prefix="ornel_agent_cond_")
    text = script_format.generate_script(copy.deepcopy(state), assets_dir=assets)
    back = script_format.parse_script(text, assets_dir=assets)
    cond = back["conditions"][0]
    assert cond["cond_type"] == "agent"
    assert cond["agent_prompt"] == "결제 완료 안내가 보이나요?"
    assert cond["agent_choices"] == ["예", "아니오"]
    assert cond["search_regions"] == [[0, 0, 100, 100]]
