# SPDX-FileCopyrightText: 2026 ORNel
# SPDX-License-Identifier: GPL-3.0-only
"""🔢 고급 모드의 변수 조작 스텝 (/api/cycle/var_step/add, /edit).

엔진·블록 모드·.ams에는 처음부터 있던 스텝인데 고급 모드에는 만들 곳도 보이는 곳도 없었다.
여기서 만든 스텝이 스크립트·블록과 **같은 모양**이어야 어느 방식으로 오가도 그대로 남는다.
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
    server.engine.actions = {"a": {"id": "a", "name": "클릭", "type": "single", "coords": [(1, 2)]}}
    server.engine.action_order = ["a"]
    server.engine.cycles = [{"name": "c", "actions": [{"action_id": "a"}]}]
    return server


def _req(server, **kw):
    base = {"cycle_index": 0, "var_edit_name": "횟수", "var_edit_operator": "+", "var_edit_value": 1}
    base.update(kw)
    return server.CycleVarStepRequest(**base)


def test_더하기_스텝을_사이클_끝에_넣는다():
    server = _fresh_server()
    assert server.add_var_step_to_cycle(_req(server))["status"] == "added"
    step = server.engine.cycles[0]["actions"][-1]
    assert step == {"type": "variable_edit", "var_edit_name": "횟수",
                    "var_edit_operator": "+", "var_edit_value": 1.0}


def test_수식_스텝은_수식을_검사해서_넣는다():
    server = _fresh_server()
    ok = server.add_var_step_to_cycle(_req(server, var_edit_operator="expr",
                                           var_edit_expression="${횟수} * 2"))
    assert ok["status"] == "added"
    assert server.engine.cycles[0]["actions"][-1]["var_edit_expression"] == "${횟수} * 2"
    bad = server.add_var_step_to_cycle(_req(server, var_edit_operator="expr", var_edit_expression="(1 +"))
    assert bad["status"] == "error"


def test_잘못된_입력은_아무것도_안_바꾸고_되돌리기_기록도_없다():
    server = _fresh_server()
    before = copy.deepcopy(server.engine.cycles)
    for kw in ({"var_edit_name": ""}, {"var_edit_name": "두 단어"}, {"var_edit_operator": "settext"},
               {"var_edit_operator": "/", "var_edit_value": 0}, {"cycle_index": 5}):
        assert server.add_var_step_to_cycle(_req(server, **kw))["status"] == "error", kw
    assert server.engine.cycles == before
    server._settle_undo_for_display()
    assert all(not server.undo_history.entries(s, "undo") for s in server.UNDO_SCOPES)


def test_고치면_꺼둔_상태는_그대로_남는다():
    server = _fresh_server()
    server.engine.cycles[0]["actions"].append(
        {"type": "variable_edit", "var_edit_name": "횟수", "var_edit_operator": "+",
         "var_edit_value": 1, "enabled": False})
    res = server.edit_var_step_in_cycle(_req(server, step_index=1, var_edit_operator="=", var_edit_value=5))
    assert res["status"] == "edited"
    step = server.engine.cycles[0]["actions"][1]
    assert step["var_edit_operator"] == "=" and step["var_edit_value"] == 5.0
    assert step["enabled"] is False


def test_액션_스텝은_변수_조작으로_덮어쓰지_않는다():
    server = _fresh_server()
    res = server.edit_var_step_in_cycle(_req(server, step_index=0))
    assert res["status"] == "error"
    assert server.engine.cycles[0]["actions"][0] == {"action_id": "a"}


def test_새_경로는_실행_중_편집_잠금에_들어_있다():
    import backend.server as server
    assert "/api/cycle/var_step/add" in server.EDIT_LOCKED_PATHS
    assert "/api/cycle/var_step/edit" in server.EDIT_LOCKED_PATHS


def test_여기서_만든_스텝은_스크립트를_다녀와도_같다():
    server = _fresh_server()
    server.add_var_step_to_cycle(_req(server))
    server.add_var_step_to_cycle(_req(server, var_edit_operator="expr", var_edit_expression="${횟수} + 2"))
    state = {"actions": server.engine.actions, "action_order": server.engine.action_order,
             "cycles": server.engine.cycles, "conditions": [], "variables": {}, "variable_initial": {},
             "global_sequence": [{"type": "cycle", "cycle_index": 0}]}
    assets = tempfile.mkdtemp(prefix="ornel_var_step_")
    back = script_format.parse_script(script_format.generate_script(copy.deepcopy(state), assets_dir=assets),
                                      assets_dir=assets)
    steps = [s for s in back["cycles"][0]["actions"] if s.get("type") == "variable_edit"]
    assert steps[0]["var_edit_operator"] == "+" and steps[0]["var_edit_value"] == 1.0
    assert steps[1]["var_edit_operator"] == "expr" and steps[1]["var_edit_expression"] == "${횟수} + 2"
