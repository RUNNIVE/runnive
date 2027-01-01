# SPDX-FileCopyrightText: 2026 ORNel
# SPDX-License-Identifier: GPL-3.0-only
"""변수를 지울 때 **무엇이 그걸 쓰고 있는지** 알려주는가.

조건·사이클·액션을 지울 때는 딸려 가는 것을 알려준다(조건 삭제는 "이 조건을 쓰던 트리거
N개도 정리했습니다"라고 말한다). 변수만 아무 말이 없었다.

변수는 딸려 지울 수가 없다 - 변수가 없어졌다고 그 조건까지 지울 수는 없다. 그래서 할 수
있는 최선은 **무엇이 조용히 멈출지 미리 말해 주는 것**이다. 안 알려주면 사용자는 안 쓰는
줄 알고 지우고, 그 조건은 실행할 때마다 거짓이 되어 트리거가 영영 안 걸린다.
"""
import os
import sys
import tempfile

import script_format


def _srv():
    os.environ.setdefault("ORNEL_DATA_DIR",
                          os.path.join(tempfile.gettempdir(), "ornel_tests"))
    sys.path.insert(0, os.getcwd())
    import backend.server as srv
    if srv.engine is None:
        srv.engine = srv.MacroEngine()
    srv.engine.cycles = [{"name": "사이클1", "actions": []}]
    srv.engine.actions = {}
    srv.engine.conditions = []
    srv.engine.variables = {}
    srv.engine.variable_initial = {}
    srv.engine.global_sequence = []
    srv.engine.global_monitors = []
    return srv


# ── 어디서 쓰는지 찾아내는가 ────────────────────────────────────────────
def _state(**parts):
    base = {"conditions": [], "actions": {}, "cycles": [],
            "global_sequence": [], "global_monitors": [],
            "variables": {"횟수": 0}, "variable_initial": {"횟수": 0}}
    base.update(parts)
    return base


def test_조건이_쓰면_찾아낸다():
    state = _state(conditions=[{"cond_type": "variable", "name": "횟수확인",
                                "var_name": "횟수", "var_operator": ">=",
                                "var_value": 5}])
    assert script_format.variable_usage_places(state, "횟수") == ["조건 '횟수확인'"]


def test_글자에_적어둔_것도_찾아낸다():
    """붙여넣을 글자에 ${변수}를 쓰는 것이 자리표시자의 본래 쓰임이다."""
    state = _state(actions={"a1": {"type": "paste", "name": "붙이기",
                                   "text": "지금 ${횟수}번째"}})
    assert script_format.variable_usage_places(state, "횟수") == ["액션 '붙이기'"]


def test_결과를_담는_곳도_찾아낸다():
    state = _state(actions={"a1": {"type": "text_edit", "name": "손질",
                                   "var_name": "횟수"}})
    assert script_format.variable_usage_places(state, "횟수") == [
        "액션 '손질'(결과를 저장하는 곳)"]


def test_목록마다_반복의_목록_변수도_찾아낸다():
    state = _state(cycles=[{"name": "돌기", "loop_mode": "for_each",
                            "for_each_var": "횟수", "actions": []}])
    assert script_format.variable_usage_places(state, "횟수") == [
        "사이클 '돌기'(반복할 목록)"]


def test_변수_조작도_찾아낸다():
    state = _state(global_sequence=[{"var_edit_name": "횟수"}])
    assert script_format.variable_usage_places(state, "횟수") == [
        "전체 실행 순서의 변수 조작"]


def test_아무_데서도_안_쓰면_빈_목록이다():
    """안 쓰는데 경고하면 사용자는 경고를 안 읽게 된다."""
    state = _state(actions={"a1": {"type": "single", "name": "클릭"}})
    assert script_format.variable_usage_places(state, "횟수") == []
    assert script_format.variable_usage_places(state, "") == []


def test_같은_곳은_한_번만_센다():
    state = _state(actions={"a1": {"type": "file_op", "name": "파일",
                                   "path": "${횟수}/a.txt", "dest": "${횟수}/b.txt"}})
    assert script_format.variable_usage_places(state, "횟수") == ["액션 '파일'"]


# ── 서버가 실제로 알려주는가 ────────────────────────────────────────────
def test_지우기_전에_어디서_쓰는지_물어볼_수_있다():
    srv = _srv()
    srv.engine.variables["횟수"] = 0
    srv.engine.variable_initial["횟수"] = 0
    srv.engine.conditions.append({"cond_type": "variable", "name": "횟수확인",
                                  "var_name": "횟수", "var_operator": ">=",
                                  "var_value": 5})
    assert srv.variable_usage("횟수")["used_by"] == ["조건 '횟수확인'"]
    assert srv.variable_usage("없는변수")["used_by"] == []


def test_지울_때_쓰는_곳을_돌려준다():
    srv = _srv()
    srv.engine.variables["횟수"] = 0
    srv.engine.variable_initial["횟수"] = 0
    srv.engine.conditions.append({"cond_type": "variable", "name": "횟수확인",
                                  "var_name": "횟수", "var_operator": ">=",
                                  "var_value": 5})
    out = srv.delete_variable(srv.VariableDeleteRequest(name="횟수"))
    assert out["status"] == "success"
    assert out["used_by"] == ["조건 '횟수확인'"]
    assert "횟수" not in srv.engine.variables          # 막는 것이 아니라 알리는 것이다


def test_화면이_지우기_전에_먼저_물어본다():
    """서버가 알려줘도 화면이 안 보여주면 사용자에게는 없는 것과 같다."""
    with open(os.path.join(os.getcwd(), "frontend", "main.js"), encoding="utf-8") as f:
        js = f.read()
    start = js.index("async deleteVariable(")
    body = js[start:js.index("\n    }", start)]
    assert "variables/usage" in body, "삭제하기 전에 사용하는 곳을 안 읽습니다"
    assert "confirmDialog" in body, "확인하지 않고 삭제합니다"
    assert body.index("variables/usage") < body.index("confirmDialog"), (
        "확인한 뒤에 읽으면 그 안내가 창에 안 실립니다")
