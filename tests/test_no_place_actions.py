# SPDX-FileCopyrightText: 2026 ORNel
# SPDX-License-Identifier: GPL-3.0-only
"""사이클에 넣지 않고 액션만 만들기(2026-11-08 처음 쓰는 사람 시험: 트리거의 '액션 하나 실행'에서만 부를 🔔 알림을
만들면 실행 순서 끝에도 들어가 두 번 실행됐다).

홈의 '새 액션을 사이클에 넣기'(이번 실행만, 기본 켬)를 끄면 새 액션은 액션 탭에만 생긴다. 지키는 것:
  - 설정 창 액션(create_*)은 전부 _place_new_action_step 한 관문으로 사이클에 붙는다 - 새 만들기 길이 관문을
    건너뛰면 이 시험이 실패한다
  - 좌표 캡처(add_action)·녹화 확정·키 캡처도 엔진의 should_place_new_action을 본다
  - 끄면 화면 인식 클릭의 '뜰 때까지 대기' 트리거도 걸지 않는다(붙일 액션이 없는데 트리거만 남는다)
  - 켜면 예전과 같다, 저장 파일에 남지 않는다, 블록 모드(자리를 정해 넣기)는 영향 없음
  - 트리거 창의 '＋ 새 액션 만들기'는 스위치를 건드리지 않고 요청마다 place=False를 싣는다(2026-11-22 시험).
    만들기 창 전부가 프런트의 post 한 곳에서 표시를 받는다 - 새 만들기 길이 생기면 고르기 종류도 늘려야 한다
"""
import ast
import os

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SERVER_SRC = open(os.path.join(ROOT, "backend", "server.py"), encoding="utf-8").read()
CORE_SRC = open(os.path.join(ROOT, "macro_core.py"), encoding="utf-8").read()
JS = open(os.path.join(ROOT, "frontend", "main.js"), encoding="utf-8").read()
HTML = open(os.path.join(ROOT, "frontend", "index.html"), encoding="utf-8").read()


def _fresh_server():
    import backend.server as server
    from macro_core import MacroEngine

    server.engine = MacroEngine()
    server.engine.update_status = lambda _message: None
    server.undo_history.clear()
    server._undo_loose_pending = None
    return server


def _post_paths(func):
    out = []
    for dec in func.decorator_list:
        if isinstance(dec, ast.Call) and getattr(dec.func, "attr", "") == "post" and dec.args \
                and isinstance(dec.args[0], ast.Constant):
            out.append(dec.args[0].value)
    return out


def test_설정_창_액션은_모두_한_관문으로_붙는다():
    tree = ast.parse(SERVER_SRC)
    creators = {}
    for node in tree.body:
        if isinstance(node, ast.FunctionDef):
            for path in _post_paths(node):
                if path.startswith("/api/action/create_"):
                    creators[path] = ast.get_source_segment(SERVER_SRC, node)
    # 알려진 자리 - 새로 생기면 여기에 더하고 관문을 지나게 한다
    assert sorted(creators) == sorted([
        "/api/action/create_paste", "/api/action/create_close_window", "/api/action/create_capture_value",
        "/api/action/create_launch", "/api/action/create_browser", "/api/action/create_window_ctl",
        "/api/action/create_process_ctl", "/api/action/create_screenshot", "/api/action/create_notify",
        "/api/action/create_file_op", "/api/action/create_run_command", "/api/action/create_text_edit",
        "/api/action/create_find_click", "/api/action/create_key", "/api/action/create_ui_element"]), sorted(creators)
    for path, body in creators.items():
        assert "_place_new_action_step(req.cycle_index," in body, path
        assert '}, place=req.place)' in body, f"{path}이 요청의 place(트리거 창에서 만들기)를 무시한다"
        assert '.setdefault("actions", []).append(' not in body, f"{path}이 관문을 건너뛰고 사이클에 붙인다"
    fc = creators["/api/action/create_find_click"]
    assert "and placing:" in fc and fc.count('cyc["actions"].append(') == 2   # 트리거·끝 표시는 placing 안에서만
    assert "placing = req.place and engine.should_place_new_action()" in fc
    # 만들기 요청 모양은 전부 place 칸을 물려받는다
    import backend.server as server
    for path in creators:
        func = getattr(server, path.rsplit("/", 1)[1])
        model = func.__annotations__["req"]
        assert issubclass(model, server.NewActionRequest), path


def test_엔진의_다른_길도_본다():
    assert CORE_SRC.count("if self.should_place_new_action():") == 1             # add_action
    assert "if self.should_place_new_action() and getattr(self, \"current_cycle_idx\"" in CORE_SRC  # 녹화 확정
    assert "if not engine.should_place_new_action():" in SERVER_SRC              # 키 캡처
    # 사이클 끝에 붙이는 함수를 부르는 곳이 늘면 그 길도 관문을 보는지 확인해야 한다
    assert CORE_SRC.count("self._append_action_to_current_cycle(aid)") == 2
    assert SERVER_SRC.count("engine._append_action_to_current_cycle(aid)") == 1


def test_끄면_액션_탭에만_생기고_켜면_예전과_같다():
    server = _fresh_server()
    eng = server.engine
    before = len(eng.cycles[0]["actions"])
    assert server.set_action_placement(server.ActionPlacementRequest(place=False))["place"] is False
    res = server.create_notify(server.NotifyCreateRequest(cycle_index=0, message="실패했습니다"))
    assert res["status"] == "created" and res["action_id"] in eng.actions
    assert len(eng.cycles[0]["actions"]) == before
    aid = eng.add_action("single", [(1, 1)])
    assert aid in eng.actions and len(eng.cycles[0]["actions"]) == before
    fc = server.create_find_click(server.FindClickCreateRequest(
        cycle_index=0, target_type="text", texts=["확인"], attach_trigger=True))
    assert fc["status"] == "created" and fc["cond_index"] is None
    assert len(eng.cycles[0]["actions"]) == before
    assert server.get_full_state()["place_new_actions"] is False

    server.set_action_placement(server.ActionPlacementRequest(place=True))
    server.create_notify(server.NotifyCreateRequest(cycle_index=0, message="끝"))
    assert len(eng.cycles[0]["actions"]) == before + 1


def test_트리거_창에서_만들면_스위치와_상관없이_넣지_않는다():
    server = _fresh_server()
    eng = server.engine
    assert eng.should_place_new_action() is True
    before = len(eng.cycles[0]["actions"])
    res = server.create_notify(server.NotifyCreateRequest(cycle_index=0, message="46이 없습니다", place=False))
    assert res["status"] == "created" and res["action_id"] in eng.actions
    key = server.create_key(server.KeyCreateRequest(cycle_index=0, text="enter", place=False))
    assert key["status"] == "created" and key["action_id"] in eng.actions
    fc = server.create_find_click(server.FindClickCreateRequest(
        cycle_index=0, target_type="text", texts=["46"], attach_trigger=True, place=False))
    assert fc["status"] == "created" and fc["cond_index"] is None   # 붙일 자리가 없으니 기다리기도 안 건다
    assert len(eng.cycles[0]["actions"]) == before
    assert all(st.get("action_id") not in (res["action_id"], key["action_id"], fc["action_id"])
               for cyc in eng.cycles for st in cyc.get("actions", []))
    assert eng.should_place_new_action() is True                      # 사용자 스위치는 그대로
    server.create_notify(server.NotifyCreateRequest(cycle_index=0, message="평소"))
    assert len(eng.cycles[0]["actions"]) == before + 1                 # 표시 없는 요청은 예전과 같다


def test_트리거_창의_만들기는_한_관문에서_표시를_싣는다():
    assert "const picking = !!this._pickNewAction && String(endpoint).startsWith('action/create_');" in JS
    assert "if (picking) body = { ...body, place: false };" in JS
    # 고르기 창은 홈의 스위치를 건드리지 않는다
    start = JS.index("    openNewActionPicker(selectId) {")
    end = JS.index("    async _finishNewActionPick() {")
    body = JS[start:JS.index("\n    }\n", end)]
    assert "setActionPlacement" not in body and "actions/placement" not in body


def test_저장_파일에_남지_않는다():
    from macro_core import MacroEngine
    eng = MacroEngine()
    eng.place_new_actions = False
    assert "place_new_actions" not in repr(eng._macro_data_base())


def test_화면():
    assert 'id="home-order-place"' in JS and "api.setActionPlacement(this.checked)" in JS
    assert "if (steps || any('conditions', 'place_new_actions', 'global_sequence', 'global_cycles', 'global_settings')) this.renderHomeOrder(s);" in JS
    assert "mode === 'simple' && this.appState && this.appState.place_new_actions === false" in JS
    start = HTML.index('id="help-start-pane"')
    assert "새 액션을 목록에 추가" in HTML[start:HTML.index('id="help-simple-pane"')]
