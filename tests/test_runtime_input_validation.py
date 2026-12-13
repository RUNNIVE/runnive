# SPDX-FileCopyrightText: 2026 ORNel
# SPDX-License-Identifier: GPL-3.0-only
"""구성 점검이 **워크플로 실행 입력**과 **일반 변수**를 구분하는가 (Phase 4.0a B2).

`${검색어}`는 두 가지일 수 있다. 워크플로 입력이면 실행 전에 run_workflow가 카탈로그의
input_schema대로 값을 받아 바꿔 넣는다(backend/agent_runtime._inject_inputs). 변수면
실행 중에 그 순간의 값으로 바뀐다. 예전 점검은 이 둘을 가리지 않아서, 입력을 제대로 선언한
워크플로에도 "읽기만 하고 어디에도 만들어 두지 않았습니다"가 붙었다(Phase 3 실측).

지키는 것:
  - 입력 출처(input_schema)가 확실할 때 그 이름만 뺀다. 모든 `${...}`를 입력으로 치지 않는다
  - 출처를 모르는 곳(편집기 직접 실행)은 예전과 똑같다 - 거기서는 아무도 값을 안 넣는다
  - 같은 이름이 변수로도 선언돼 있으면 변수로 본다(엔진에서 입력은 시작값만 바꾼다)
"""
import json
import os
import tempfile

import script_format as sf
from backend import trace_conversion as tc
from backend.agent_runtime import AgentRuntime
from backend.agent_workflows import AgentWorkflowStore

빠짐 = "읽기만 하고 어디에도 만들어 두지 않았습니다"
안씀 = "아무 데서도 쓰지 않습니다"


def _state(text, variables=None, read_condition=None):
    st = {
        "actions": {"a": {"type": "paste", "name": "붙여넣기", "source": "text", "text": text}},
        "cycles": [{"name": "작업", "actions": [{"action_id": "a"}]}],
        "global_sequence": [{"type": "cycle", "cycle_index": 0}],
        "conditions": [], "variables": dict(variables or {}),
    }
    if read_condition:
        st["conditions"].append({"name": "비교", "cond_type": "variable", "var_name": read_condition,
                                 "var_operator": ">=", "var_value": 1})
        st["global_sequence"].append({"type": "trigger", "condition_index": 0})
    return st


def _변수경고(warnings, 이름=None):
    return [w for w in warnings if (빠짐 in w or 안씀 in w) and (이름 is None or f"'{이름}'" in w)]


def _store():
    root = tempfile.mkdtemp(prefix="ornel_b2_")
    return AgentWorkflowStore(os.path.join(root, "saves"), os.path.join(root, "assets"),
                              script_module=sf), root


# ---------------------------------------------------------------- 점검 함수 자체
def test_선언된_실행_입력은_빠진_변수로_알리지_않는다():
    st = _state("${검색어}")
    assert _변수경고(sf.check_state(st, runtime_inputs=["검색어"])) == []


def test_입력_출처를_모르면_예전과_똑같이_알린다():
    """편집기의 직접 실행은 입력을 채울 길이 없다 - 거기서는 경고가 맞다."""
    st = _state("${검색어}")
    예전 = sf.check_state(st)
    assert _변수경고(예전, "검색어"), 예전
    assert sf.check_state(st, runtime_inputs=None) == 예전
    assert sf.check_state(st, runtime_inputs=[]) == 예전


def test_선언_안_된_자리표시자는_입력이_있어도_여전히_알린다():
    """'모든 ${...}는 입력'으로 치면 진짜 빠진 값(오타)이 조용히 통과한다."""
    st = _state("${검색어} ${검샥어}")
    경고 = sf.check_state(st, runtime_inputs=["검색어"])
    assert _변수경고(경고, "검샥어"), 경고
    assert not _변수경고(경고, "검색어"), 경고


def test_일반_변수_점검은_그대로다():
    for st in (_state("${횟수}", variables={"횟수": 0}),
               _state("고정 글", variables={"안쓰는값": 0}),
               _state("${미정의}"),
               _state("고정 글", read_condition="점수")):
        assert sf.check_state(st, runtime_inputs=["검색어"]) == sf.check_state(st), st
    assert _변수경고(sf.check_state(_state("${횟수}", variables={"횟수": 0}))) == []
    assert _변수경고(sf.check_state(_state("고정 글", variables={"안쓰는값": 0})), "안쓰는값")
    assert _변수경고(sf.check_state(_state("고정 글", read_condition="점수")), "점수")


def test_입력과_변수_이름이_같으면_변수로_본다():
    # 읽는 변수: 입력이 있든 없든 경고 없음
    읽음 = _state("${검색어}", variables={"검색어": 0})
    assert _변수경고(sf.check_state(읽음, runtime_inputs=["검색어"])) == []
    # 선언만 하고 안 쓰는 변수: 입력 이름이어도 "안 쓴다"는 그대로(변수 쪽 점검이 앞선다)
    안읽음 = _state("고정 글", variables={"검색어": 0})
    assert _변수경고(sf.check_state(안읽음, runtime_inputs=["검색어"]), "검색어") == \
        _변수경고(sf.check_state(안읽음), "검색어") != []
    # 실행 경로의 우선순위도 같다: 선언된 변수 이름의 입력은 자리표시자를 굳히지 않고 시작값만 준다
    data = _state("${검색어}", variables={"검색어": 0})
    바뀐것, 변수값 = AgentRuntime._inject_inputs(data, {"검색어": 7})
    assert 바뀐것["actions"]["a"]["text"] == "${검색어}" and 변수값 == {"검색어": 7}


def test_비밀값_자리표시자는_이번_수정의_영향을_받지_않는다():
    st = _state("${비밀:회사토큰} ${검색어}")
    전 = _변수경고(sf.check_state(st), "비밀:회사토큰")
    후 = _변수경고(sf.check_state(st, runtime_inputs=["검색어"]), "비밀:회사토큰")
    assert 전 == 후, (전, 후)


# ---------------------------------------------------------------- 저장소 경로
def test_간단_단계로_저장한_입력_워크플로는_저장_읽기_고치기에서_경고가_없다():
    store, _ = _store()
    saved = store.save_simple("검색", [{"do": "type", "text": "${검색어}"}],
                              inputs={"검색어": {"type": "string", "required": True}})
    assert not _변수경고(saved["warnings"], "검색어"), saved["warnings"]
    source = store.get_source(saved["id"])
    assert not _변수경고(source["warnings"], "검색어"), source["warnings"]
    replaced = store.replace_data(saved["id"], store.get_data(saved["id"])["data"],
                                  expected_fingerprint=source["fingerprint"])
    assert not _변수경고(replaced["warnings"], "검색어"), replaced["warnings"]


def test_카탈로그에_입력이_없는_파일은_경고가_남는다():
    """출처가 없는 `${검색어}`는 실행해도 아무도 안 채운다."""
    store, _ = _store()
    text = sf.generate_script(_state("${검색어}"), include_preserve=False)
    created = store.create("입력없음", text)
    assert _변수경고(created["warnings"], "검색어"), created["warnings"]
    assert _변수경고(store.get_source(created["id"])["warnings"], "검색어")


def test_미리보기_검증은_넘겨받은_입력만_인정한다():
    store, _ = _store()
    text = sf.generate_script(_state("${검색어}"), include_preserve=False)
    assert _변수경고(store.validate(text)["warnings"], "검색어")
    assert not _변수경고(store.validate(text, input_names=["검색어"])["warnings"], "검색어")


def test_입력_인자를_모르는_점검_모듈도_그대로_쓸_수_있다():
    """저장소는 같은 이름의 함수만 있으면 어떤 스크립트 모듈이든 끼워 쓴다는 약속이 있다."""
    class 옛모듈:
        @staticmethod
        def check_state(data):
            return ["옛 점검"]
    store, _ = _store()
    store.script = 옛모듈
    assert store._check_state({}, ["검색어"]) == ["옛 점검"]


# ---------------------------------------------------------------- Phase 3 변환 결과
def test_AI_기록에서_만든_매개변수_워크플로도_경고가_없다():
    ir = {
        "ir_version": "0.2-draft", "source": {"family": "t"},
        "frames": {"F1": {"kind": "page_viewport_css", "to_desktop": {"status": "unknown"}}},
        "events": [
            {"id": "E1", "seq": 1, "class": "control", "kind": "page.setup", "api": "goto",
             "url": "http://127.0.0.1:8765/search"},
            {"id": "E2", "seq": 2, "class": "action", "kind": "text.input", "mode": "replace_value",
             "text": {"value": "ab1", "length": 3},
             "target": {"element": {"by": "label", "value": "검색어", "exact": True}}},
        ],
    }
    store, root = _store()
    conv = tc.convert(ir, {})
    pv = tc.preview(conv, "기록변환", store)
    assert not _변수경고(pv["warnings"], "검색어"), pv["warnings"]
    saved = tc.save(conv, "기록변환", store, preview_token=pv["preview_token"],
                    session_dir=os.path.join(root, "imports"))
    assert not _변수경고(saved["warnings"], "검색어"), saved["warnings"]
    assert not _변수경고(store.get_source(saved["id"])["warnings"], "검색어")


# ---------------------------------------------------------------- AI용 매크로 목록
def test_AI용_매크로_목록도_카탈로그_입력을_안다():
    """카탈로그에만 입력이 있는 옛 워크플로(형식 path라 본문 선언으로 못 옮긴다)로 본다.
    4.0b 뒤 새 워크플로는 본문에 input 선언이 있어 연결 없이도 경고가 없다."""
    store, _ = _store()
    saved = store.save_simple("검색", [{"do": "type", "text": "${검색어}"}],
                              inputs={"검색어": {"type": "path", "required": True}})
    assert not store.get_data(saved["id"])["data"].get("inputs"), "path는 본문 선언으로 못 옮깁니다"
    선언됨 = store.save_simple("새검색", [{"do": "type", "text": "${검색어}"}],
                            inputs={"검색어": {"type": "string", "required": True}})
    선언목록 = {m["id"]: m for m in AgentRuntime(store.saves_dir, store.assets_dir).list_macros(None)}
    assert not _변수경고(선언목록[선언됨["id"]]["warnings"], "검색어"), 선언목록[선언됨["id"]]["warnings"]
    plain = store.create("입력없음", sf.generate_script(_state("${모름}"), include_preserve=False))
    runtime = AgentRuntime(store.saves_dir, store.assets_dir)
    없음 = {m["id"]: m for m in runtime.list_macros(None)}
    assert _변수경고(없음[saved["id"]]["warnings"], "검색어"), "연결 전에는 예전과 같아야 합니다"
    runtime.workflow_input_names = store.runtime_input_names
    목록 = {m["id"]: m for m in runtime.list_macros(None)}
    assert not _변수경고(목록[saved["id"]]["warnings"], "검색어"), 목록[saved["id"]]["warnings"]
    assert _변수경고(목록[plain["id"]]["warnings"], "모름")
    runtime.workflow_input_names = lambda name: (_ for _ in ()).throw(RuntimeError("x"))
    고장 = {m["id"]: m for m in runtime.list_macros(None)}
    assert _변수경고(고장[saved["id"]]["warnings"], "검색어"), "입력을 모르면 경고를 남겨야 합니다"
    assert json.dumps(고장, ensure_ascii=False)
