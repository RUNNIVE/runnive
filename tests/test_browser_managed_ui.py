# SPDX-FileCopyrightText: 2026 ORNel
# SPDX-License-Identifier: GPL-3.0-only
"""🌐 웹페이지 조작 창에서 관리형 브라우저(Ornel이 여는 Edge)를 만들고 고친다.

예전엔 .ams(backend=managed)로만 만들 수 있었다. 창에서 만든 액션이 스크립트와 **같은 모양**이어야
스크립트 모드를 다녀와도 그대로 남고, 방식을 바꿔 고치면 다른 방식의 칸이 남지 않아야 한다.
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


def _create(server, **kw):
    base = {"cycle_index": 0, "op": "click", "backend": "managed", "target_kind": "role",
            "target_role": "button", "target_value": "검색"}
    base.update(kw)
    return server.create_browser(server.BrowserCreateRequest(**base))


def _only_action(server):
    (action,) = server.engine.actions.values()
    return action


def test_관리형_클릭을_만들면_연결_칸은_저장하지_않는다():
    server = _fresh_server()
    res = _create(server, port=9333, url_filter="naver", selector="#x")
    assert res["status"] == "created", res
    action = _only_action(server)
    assert action["backend"] == "managed"
    assert (action["target_kind"], action["target_role"], action["target_value"]) == ("role", "button", "검색")
    for field in ("port", "url_filter", "selector"):
        assert field not in action, field


def test_관리형은_대상과_종류를_요구하고_자바스크립트를_거절한다():
    server = _fresh_server()
    assert _create(server, target_value="")["status"] == "error"
    assert _create(server, target_role="")["status"] == "error"
    assert _create(server, target_kind="xpath")["status"] == "error"
    assert _create(server, op="eval", script="1")["status"] == "error"
    assert _create(server, backend="firefox")["status"] == "error"
    assert server.engine.actions == {}


def test_글자로_찾기에는_종류가_필요없다():
    server = _fresh_server()
    assert _create(server, target_kind="text", target_role=None, target_value="로그인")["status"] == "created"
    assert "target_role" not in _only_action(server)


def test_방식을_바꿔_고치면_다른_방식의_칸이_지워진다():
    server = _fresh_server()
    server.create_browser(server.BrowserCreateRequest(cycle_index=0, op="click", selector="#go", port=9333))
    aid = next(iter(server.engine.actions))
    res = server.edit_action(server.ActionEditRequest(
        action_id=aid, backend="managed", target_kind="label", target_value="아이디"))
    assert res["status"] == "updated", res
    action = server.engine.actions[aid]
    assert action["backend"] == "managed" and action["target_kind"] == "label"
    assert "selector" not in action and "port" not in action

    res = server.edit_action(server.ActionEditRequest(action_id=aid, backend="cdp", selector="#back"))
    assert res["status"] == "updated", res
    action = server.engine.actions[aid]
    assert action["selector"] == "#back"
    for field in ("backend", "target_kind", "target_value", "target_role"):
        assert field not in action, field


def test_대상을_비워_고치면_거절하고_그대로_둔다():
    server = _fresh_server()
    _create(server)
    aid = next(iter(server.engine.actions))
    before = copy.deepcopy(server.engine.actions[aid])
    res = server.edit_action(server.ActionEditRequest(action_id=aid, backend="managed", target_value=""))
    assert res["status"] != "updated"
    assert server.engine.actions[aid] == before


def test_창에서_만든_관리형_액션은_스크립트를_다녀와도_같다():
    server = _fresh_server()
    _create(server, timeout=5, timeout_unit="s")
    state = {"actions": server.engine.actions, "action_order": server.engine.action_order,
             "cycles": server.engine.cycles, "conditions": [], "variables": {}, "variable_initial": {},
             "global_sequence": [{"type": "cycle", "cycle_index": 0}]}
    assets = tempfile.mkdtemp(prefix="ornel_managed_ui_")
    text = script_format.generate_script(copy.deepcopy(state), assets_dir=assets)
    assert "backend=managed" in text and 'role="button"' in text and 'target="검색"' in text
    back = script_format.parse_script(text, assets_dir=assets)
    (action,) = back["actions"].values()
    assert action["backend"] == "managed"
    assert (action["target_kind"], action["target_role"], action["target_value"]) == ("role", "button", "검색")
    assert action["timeout"] == 5
