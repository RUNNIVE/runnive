# SPDX-FileCopyrightText: 2026 ORNel
# SPDX-License-Identifier: GPL-3.0-only
"""매크로 실행 입력 계약 (Phase 4.0b).

실행에 필요한 입력은 매크로 자체(Script v2 `input` 문장)에 속한다. 지키는 것:
  - 선언 문법: text/number/boolean/secret, required 또는 default 중 하나, secret 기본값 금지, 왕복
  - 빠진 필수 입력은 빈 값·0·false로 대신하지 않고 **시작 전에** 거절 - 사람 실행·AI 실행 같은 규칙
  - 공용 값 조회기: 변수 → 실행 입력. 같은 이름 변수는 입력이 시작값, 그 뒤로는 변수가 앞선다.
    글자 펼치기·변수 조건·수식·목록 반복이 모두 같은 규칙을 쓰고, 형식(숫자·불리언·글자)을 지킨다
  - 비밀 입력은 파일·변수·실행 기록·로그·수식·리허설 설명 어디에도 남지 않는다
  - 카탈로그 input_schema는 선언의 파생값. 옛 카탈로그 전용 매크로는 깨지지 않고, 손실 없을 때만 옮긴다
실제 마우스·키보드는 쓰지 않는다(리허설과 엔진 함수만 쓴다).
"""
import json
import os
import tempfile
import time
import types

import script_format as sf
import workflow_inputs as wi
from backend.agent_runtime import AgentRuntime, AgentRuntimeError
from backend.agent_workflows import AgentWorkflowStore, WorkflowStoreError
from backend.simple_workflows import SimpleWorkflowCompiler
from macro_core import MacroEngine

비밀값 = "Zx9-test-secret"

DOC = '''version 2
input "검색어" type=text required note="찾을 상품 이름"
input "최대개수" type=number default=10
input "새창으로열기" type=boolean default=off
input "관리자비밀번호" type=secret required
input "메모" type=text default=""
variable "결과" text=""

cycle "저장" step_wait=0s:
    capture "저장" into="결과" from=literal value="${검색어}/${최대개수}/${새창으로열기}/${메모}"
    paste "비밀 추가" text "${관리자비밀번호}"

sequence repeat 1:
    run cycle "저장"
'''


def _parse_error(text):
    try:
        sf.parse_script(text)
    except sf.ScriptParseError as exc:
        return str(exc)
    raise AssertionError("오류가 나야 합니다:\n" + text)


def _engine(decls, variables=None):
    e = MacroEngine(update_status_callback=lambda m: None)
    e.inputs = wi.normalize_declarations(decls)
    e.variables = dict(variables or {})
    return e


# ---------------------------------------------------------------- 문법·왕복
def test_선언은_같은_글로_왕복한다():
    data = sf.parse_script(DOC)
    assert [d["name"] for d in data["inputs"]] == ["검색어", "최대개수", "새창으로열기", "관리자비밀번호", "메모"]
    assert data["inputs"][1] == {"name": "최대개수", "type": "number", "required": False, "default": 10.0}
    assert data["inputs"][2]["default"] is False and data["inputs"][4]["default"] == ""
    text = sf.generate_script(data)
    assert 'input "검색어" type=text required note="찾을 상품 이름"' in text
    assert 'input "최대개수" type=number default=10' in text
    assert 'input "새창으로열기" type=boolean default=off' in text
    assert 'input "관리자비밀번호" type=secret required' in text
    assert sf.generate_script(sf.parse_script(text)) == text
    assert text.index("input ") < text.index("variable "), "입력은 변수보다 위에 적힌다"


def test_잘못된_선언은_줄과_까닭을_알린다():
    head = "version 2\n"
    cases = {
        'input "x" type=secret default="a"': "기본값을 둘 수 없습니다",
        'input "x" type=text': "둘 다 없습니다",
        'input "x" type=text required default="a"': "둘 다 있습니다",
        'input "x" type=text required colour=red': "모르는 옵션",
        'input "비밀:x" type=text required': "'비밀:'로 시작할 수 없습니다",
        'input "x" type=date required': "text/number/boolean/secret",
        'input "x" type=number default=abc': "숫자여야",
        'input "x" type=boolean default=maybe': "on 또는 off",
        'input "반복횟수" type=number required': "엔진이 실행 중에 추가해 주는 이름",
        'input "x" type=text required\ninput "x" type=text required': "겹칩니다",
    }
    for line, words in cases.items():
        message = _parse_error(head + line + "\n")
        assert words in message, (line, message)
        assert "행" in message


def test_같은_이름_변수와의_충돌():
    body = 'cycle "c":\n    capture "저장" into="x" from=literal value="1"\nsequence repeat 1:\n    run cycle "c"\n'
    assert "자동으로 저장되는 변수 이름" in _parse_error('version 2\ninput "x" type=text required\n' + body)
    # 같은 이름의 variable을 선언하면 '입력 = 시작값' 계약이라 괜찮다
    ok = sf.parse_script('version 2\ninput "x" type=text required\nvariable "x" text=""\n' + body)
    assert ok["inputs"][0]["name"] == "x"
    assert "텍스트 변수" in _parse_error('version 2\ninput "n" type=number required\nvariable "n" text=""\n')
    assert "숫자 변수" in _parse_error('version 2\ninput "t" type=text required\nvariable "t" value=1\n')
    assert "저장할 수 없습니다" in _parse_error('version 2\ninput "s" type=secret required\nvariable "s" text=""\n')


def test_v1에는_입력_선언이_없다():
    assert "v2 문법" in _parse_error('input "x" type=text required\n')
    try:
        sf.generate_script(sf.parse_script(DOC), version=1)
    except ValueError as exc:
        assert "v1" in str(exc)
    else:
        raise AssertionError("입력이 있는 상태를 v1로 사용해 버렸습니다(선언이 사라집니다)")


def test_입력이_없는_매크로는_모양과_지문이_그대로다():
    data = sf.parse_script('version 2\ncycle "c":\n    key "k" enter\nsequence repeat 1:\n    run cycle "c"\n')
    assert "inputs" not in data
    engine = MacroEngine(update_status_callback=lambda m: None)
    assert "inputs" not in engine.macro_data_dict()
    engine.inputs = wi.normalize_declarations([{"name": "a", "type": "text", "required": True}])
    assert engine.macro_data_dict()["inputs"][0]["name"] == "a"


def test_부분_수정은_입력을_바꾸거나_더하고_지우지_않는다():
    base = sf.parse_script(DOC)
    patched = sf.patch_script('version 2\ninput "최대개수" type=number default=20\ninput "새것" type=text default="x"\n', base)
    by_name = {d["name"]: d for d in patched["inputs"]}
    assert by_name["최대개수"]["default"] == 20.0 and "새것" in by_name
    assert len(patched["inputs"]) == len(base["inputs"]) + 1, "적지 않은 입력이 사라졌습니다"
    assert [d["name"] for d in patched["inputs"]][:5] == [d["name"] for d in base["inputs"]], "위치가 변경됐습니다"


def test_실행_의미_비교에_입력이_들어간다():
    import script_v2_writer
    a = sf.parse_script(DOC)
    b = sf.parse_script(DOC.replace("default=10", "default=11"))
    assert script_v2_writer.runtime_difference(
        script_v2_writer.runtime_view(a), script_v2_writer.runtime_view(b)) is not None


# ---------------------------------------------------------------- 실행 전 검사(공용 함수)
def test_빠진_필수_입력은_대신하지_않고_모두_한번에_알린다():
    decls = sf.parse_script(DOC)["inputs"]
    values, secrets, errors = wi.resolve_run_inputs(decls, {"검색어": "", "최대개수": "10", "모름": 1})
    codes = sorted((e["code"], e["name"]) for e in errors)
    assert codes == [("invalid_input_type", "최대개수"), ("missing_input", "검색어"),
                     ("missing_input", "관리자비밀번호"), ("unknown_input", "모름")], codes
    values, secrets, errors = wi.resolve_run_inputs(decls, {"검색어": "ab1", "관리자비밀번호": 비밀값})
    assert not errors and secrets == ["관리자비밀번호"]
    assert values == {"검색어": "ab1", "최대개수": 10.0, "새창으로열기": False,
                      "관리자비밀번호": 비밀값, "메모": ""}
    _v, _s, errors = wi.resolve_run_inputs(decls, {"검색어": "ab1"}, mode="rehearsal")
    assert not errors, "리허설은 비밀 입력 없이도 된다"


# ---------------------------------------------------------------- 공용 값 조회기
def _started(engine, supplied, dry_run=False):
    prepared = engine._prepare_run_inputs(supplied, dry_run)
    assert prepared is not None
    engine._apply_run_inputs(*prepared)
    return engine


def test_변수가_입력보다_앞서고_같은_이름_변수는_입력이_시작값이다():
    e = _started(_engine([{"name": "횟수", "type": "number", "required": True},
                          {"name": "이름", "type": "text", "required": True}],
                         variables={"횟수": 0.0}), {"횟수": 5, "이름": "가"})
    assert e.variables["횟수"] == 5.0, "같은 이름 변수의 시작값이 입력이 아닙니다"
    e.variables["횟수"] = 6.0          # 실행 중 변수가 바뀌면
    assert e._expand_placeholders("${횟수}/${이름}") == "6/가", "변수가 앞서야 합니다"
    assert e._expression_names()["횟수"] == 6.0
    assert "이름" not in e.variables, "입력이 변수로 새어 들어갔습니다(저장되면 값이 굳는다)"


def test_형식을_지켜_자리마다_맞게_쓴다():
    e = _started(_engine([{"name": "n", "type": "number", "required": False, "default": 3},
                          {"name": "b", "type": "boolean", "required": False, "default": True},
                          {"name": "t", "type": "text", "required": False, "default": "a\nb"}]), {})
    assert e._expand_placeholders("${n}|${b}") == "3|true"
    names = e._expression_names()
    assert names["n"] == 3.0 and names["b"] == 1.0
    from variable_expressions import evaluate_variable_expression
    assert evaluate_variable_expression("${n} * 2 + b", names) == 7.0
    cond = {"cond_type": "variable", "var_operator": "=="}
    for var, value, want in (("b", 1, True), ("b", "on", True), ("b", "off", False), ("b", 0, False),
                             ("n", "${n}", True), ("n", 3, True), ("t", "a\nb", True)):
        got = e._evaluate_single_condition(dict(cond, var_name=var, var_value=value), None, "")
        assert got is want, (var, value, got)
    assert e._evaluate_single_condition(
        {"cond_type": "variable", "var_operator": ">=", "var_name": "n", "var_value": 2}, None, "") is True
    # 목록마다 반복도 같은 조회기로 목록을 읽는다
    items = e._for_each_items({"for_each_var": "t", "name": "c"})
    assert items == ["a", "b"], items


def test_대기_수식과_변수_조작도_입력을_읽는다():
    from macro_core import expression_wait_seconds
    e = _started(_engine([{"name": "기본대기", "type": "number", "required": False, "default": 2}],
                         variables={"합": 1.0}), {})
    assert expression_wait_seconds("${기본대기} * 1.5", e._expression_names(), 0) == 3.0
    e._apply_var_edit({"var_edit_name": "합", "var_edit_operator": "expr",
                       "var_edit_expression": "현재값 + ${기본대기}"})
    assert e.variables["합"] == 3.0


def test_비밀_입력은_실제_입력_동작에서만_펼친다():
    e = _started(_engine([{"name": "pw", "type": "secret", "required": True}]), {"pw": 비밀값})
    assert e._expand_placeholders("${pw}", secret_inputs=True) == 비밀값
    assert e._expand_placeholders("${pw}", allow_secrets=True) == "${pw}", (
        "값을 입력하는 동작이 아닌 칸(알림·파일·창 찾기 등)에서 펼쳤습니다")
    assert e._expand_placeholders("${pw}", allow_secrets=False, secret_inputs=True) == "${pw}", (
        "설명·로그 쪽에서 펼쳤습니다")
    assert "pw" not in e._expression_names()
    assert e._refuses_secret_into_variable("${pw}", var_name="v", label="v", once_key="k") is True
    assert e._runtime_lookup("pw") == (False, None), "변수 조건이 비밀 입력을 읽었습니다"
    assert 비밀값 not in json.dumps(e.macro_data_dict(), ensure_ascii=False)
    assert e.run_secret_values() == [비밀값]


def _runnable(decls_text):
    return sf.parse_script(
        "version 2\n" + decls_text + 'variable "결과" text=""\n'
        'cycle "c" step_wait=0s:\n    capture "저장" into="결과" from=literal value="${q}"\n'
        "sequence repeat 1:\n    run cycle \"c\"\n")


def _engine_from(data):
    folder = tempfile.mkdtemp(prefix="ornel_inputs_")
    path = os.path.join(folder, "m.json")
    with open(path, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False)
    e = MacroEngine(update_status_callback=lambda m: None)
    assert e.load_from_file(path)
    e.stop_on_user_input = False
    e._sleep_with_check = lambda *_a, **_k: None
    return e


def test_필수_입력이_없으면_엔진도_시작하지_않는다():
    e = _engine_from(_runnable('input "q" type=text required\n'))
    said = []
    e.update_status = said.append
    assert e.start_macro(dry_run=True, run_inputs={}) is False
    assert not e.is_running and getattr(e, "macro_thread", None) is None
    assert any("시작하지 않았습니다" in s for s in said), said


def test_실행이_끝나면_입력을_비운다():
    e = _engine_from(_runnable('input "q" type=text required\ninput "pw" type=secret required\n'))
    assert e.start_macro(dry_run=True, run_inputs={"q": "ab1"}) is not False
    e.macro_thread.join(timeout=30)
    assert not e.macro_thread.is_alive()
    assert e._run_inputs == {} and e._run_secret_inputs == {}
    assert e.run_secret_values() == []


# ---------------------------------------------------------------- AI 실행기
EDITOR = types.SimpleNamespace(is_running=False, is_recording=False, state="IDLE")


def _store():
    root = tempfile.mkdtemp(prefix="ornel_inputs_store_")
    return AgentWorkflowStore(os.path.join(root, "saves"), os.path.join(root, "assets"), script_module=sf)


def test_AI_실행도_선언으로_검사하고_허락_전에_거절한다():
    store = _store()
    created = store.create("검색", DOC)
    runtime = AgentRuntime(store.saves_dir, store.assets_dir)
    for call in (lambda: runtime.check_run_inputs(created["id"], EDITOR, {"검색어": "ab1"}),
                 lambda: runtime.start_run(created["id"], EDITOR, inputs={"검색어": "ab1"})):
        try:
            call()
        except AgentRuntimeError as exc:
            assert exc.code == "missing_input" and "관리자비밀번호" in exc.message
        else:
            raise AssertionError("빠진 필수 입력으로 실행을 시작했습니다")
    assert runtime.get_active_run() is None


def test_AI_리허설은_비밀을_치환하지_않고_기록에서_가린다():
    store = _store()
    created = store.create("검색", DOC)
    runtime = AgentRuntime(store.saves_dir, store.assets_dir)
    run = runtime.start_run(created["id"], EDITOR, mode="rehearsal",
                            inputs={"검색어": "ab1", "관리자비밀번호": 비밀값})
    record = runtime.wait_for_run(run["run_id"], 60)
    assert record["status"] in ("completed", "succeeded"), record.get("last_message")
    assert record["inputs"]["관리자비밀번호"] == wi.MASK
    assert record["inputs"]["검색어"] == "ab1"
    assert 비밀값 not in json.dumps(record, ensure_ascii=False), "비밀 입력이 실행 기록에 남았습니다"
    runtime._append_status(run["run_id"], f"대상 프로그램 오류: {비밀값} 거부")
    assert 비밀값 not in json.dumps(runtime.get_run(run["run_id"]), ensure_ascii=False)


def test_옛_매크로_실행은_예전과_같다():
    """선언이 없는 매크로는 본문 참조로 필요한 입력을 판단하던 옛 동작 그대로."""
    data = sf.parse_script('version 2\nvariable "결과" text=""\ncycle "c" step_wait=0s:\n'
                           '    capture "저장" into="결과" from=literal value="${q}"\n'
                           'sequence repeat 1:\n    run cycle "c"\n')
    assert "inputs" not in data
    try:
        AgentRuntime._inject_inputs(data, {})
    except AgentRuntimeError as exc:
        assert exc.code == "missing_inputs"
    else:
        raise AssertionError
    replaced, _ = AgentRuntime._inject_inputs(data, {"q": "x"})
    assert next(iter(replaced["actions"].values()))["value"] == "x"


# ---------------------------------------------------------------- 저장소·카탈로그
def test_간단_단계의_입력은_본문_선언이_되고_카탈로그는_예전_모양이다():
    store = _store()
    saved = store.save_simple("검색", [{"do": "type", "text": "${검색어} ${개수}"}],
                              inputs={"검색어": {"type": "string", "required": True},
                                      "개수": {"type": "number", "default": 3}})
    text = open(os.path.join(store.saves_dir, saved["id"]), encoding="utf-8").read()
    assert 'input "검색어" type=text required' in text and 'input "개수" type=number default=3' in text
    assert store.metadata_for(saved["id"])["input_schema"] == {
        "검색어": {"type": "string", "required": True},
        "개수": {"type": "number", "required": False, "default": 3.0}}
    assert saved["quality"]["input_declarations"] == "workflow"


def test_손실_없이_못_옮기는_옛_규칙은_카탈로그에만_남는다():
    store = _store()
    saved = store.save_simple("경로", [{"do": "type", "text": "${파일}"}],
                              inputs={"파일": {"type": "path", "required": True}})
    assert saved["quality"]["input_declarations"].startswith("catalog_only")
    assert not store.get_data(saved["id"])["data"].get("inputs")
    meta = store.metadata_for(saved["id"])
    try:
        store.validate_inputs_for_run(meta, {})
    except WorkflowStoreError as exc:
        assert exc.code == "missing_input"
    assert store.validate_inputs_for_run(meta, {"파일": "C:/a.txt"}) == {"파일": "C:/a.txt"}


def test_카탈로그만_있던_매크로는_다음_저장에서_선언으로_옮긴다():
    store = _store()
    body = sf.generate_script(sf.parse_script(
        'version 2\nvariable "결과" text=""\ncycle "c" step_wait=0s:\n'
        '    capture "저장" into="결과" from=literal value="${q}"\nsequence repeat 1:\n    run cycle "c"\n'))
    created = store.create("옛것", body, metadata={"input_schema": {"q": {"type": "string", "required": True}}})
    assert created.get("input_migration") == "migrated"
    text = open(os.path.join(store.saves_dir, created["id"]), encoding="utf-8").read()
    assert 'input "q" type=text required' in text
    # 이미 선언이 있으면 메타데이터로 다르게 바꿀 수 없다(두 군데가 갈라지지 않게)
    try:
        store.set_metadata(created["id"], {"input_schema": {"q": {"type": "number", "required": True}}})
    except WorkflowStoreError as exc:
        assert exc.code == "input_schema_is_derived"
    else:
        raise AssertionError
    same = store.set_metadata(created["id"], {"input_schema": {"q": {"type": "string", "required": True}}})
    assert same["input_schema"]["q"]["type"] == "string"


def test_본문과_다른_메타데이터_입력은_거절한다():
    store = _store()
    try:
        store.create("충돌", DOC, metadata={"input_schema": {"검색어": {"type": "number", "required": True}}})
    except WorkflowStoreError as exc:
        assert exc.code == "input_schema_is_derived"
    else:
        raise AssertionError


def test_비밀_입력에는_기본값을_줄_수_없다_간단_단계():
    try:
        SimpleWorkflowCompiler(tempfile.mkdtemp()).compile(
            "x", [{"do": "type", "text": "${pw}"}], inputs={"pw": {"type": "secret", "default": "a"}})
    except Exception as exc:
        assert "기본값을 둘 수 없습니다" in str(exc)
    else:
        raise AssertionError


# ---------------------------------------------------------------- 사람 실행 입구(서버)
class _StubEngine:
    def __init__(self, decls):
        self.inputs = decls
        self.is_running = False
        self.is_recording = False
        self._record_starting = False
        self.state = "IDLE"
        self.started = None

    def start_macro(self, **kwargs):
        self.started = kwargs
        # 실제로 시작하지 않고 여기서 끊는다 - 넘어온 값만 확인한다(창·스레드·후처리를 건드리지 않게).
        raise _Reached()


class _Reached(Exception):
    pass


def test_사람_실행_입구도_시작_전에_거절하고_값을_엔진에_넘긴다():
    import backend.server as server
    real_engine, real_window = server.engine, server.webview_window
    stub = _StubEngine(sf.parse_script(DOC)["inputs"])
    server.engine, server.webview_window = stub, None
    try:
        response = server.start_engine(server.EngineStartRequest(inputs={"검색어": "ab1"}))
        body = json.loads(response.body)
        assert response.status_code == 400 and body["reason"] == "inputs_required"
        assert [e["name"] for e in body["errors"]] == ["관리자비밀번호"]
        assert stub.started is None, "빠진 입력으로 엔진을 불렀습니다"
        try:
            server.start_engine(server.EngineStartRequest(
                inputs={"검색어": "ab1", "관리자비밀번호": 비밀값}))
        except _Reached:
            pass
        assert stub.started and stub.started["run_inputs"]["검색어"] == "ab1"
    finally:
        server.engine, server.webview_window = real_engine, real_window


def test_로그_가리기는_실행_중인_비밀_입력도_가린다():
    import backend.server as server
    real_engine = server.engine
    e = _started(_engine([{"name": "pw", "type": "secret", "required": True}]), {"pw": 비밀값})
    server.engine = e
    try:
        assert 비밀값 not in server.scrub_secrets(f"오류: {비밀값} 거부")
        assert 비밀값 not in json.dumps(server.scrub_secrets({"m": [비밀값]}), ensure_ascii=False)
    finally:
        server.engine = real_engine


# ---------------------------------------------------------------- 4.0b 마무리: 짧은 비밀 입력
# 서로 다른 길이. 글자는 평범한 문구에 우연히 들어가지 않는 것을 고른다(새면 바로 보이도록).
짧은_비밀들 = ["Ж", "Ж9", "Ж9ß", "Ж9ß-pw!"]


def _secret_case(secret):
    """비밀 입력이 닿는 모든 동작을 한 번씩 돌리고, 나온 문구(상태·로그·print)를 모은다."""
    import contextlib
    import io
    import subprocess
    import macro_core
    said = []
    e = _engine([{"name": "pw", "type": "secret", "required": True}])
    e.update_status = said.append
    _started(e, {"pw": secret})
    delivered = {}
    real_clip = e._set_clipboard_text
    real_keyboard = macro_core.keyboard.press_and_release
    real_popen = subprocess.Popen
    e._set_clipboard_text = lambda text, **_k: delivered.setdefault("paste", text)
    macro_core.keyboard.press_and_release = lambda *_a, **_k: None

    def fake_popen(args, *a, **k):
        delivered.setdefault("command", args)
        raise OSError(f"시작 실패: {args}")       # 원문 오류에 명령(=비밀)이 섞이는 경우

    out = io.StringIO()
    try:
        with contextlib.redirect_stdout(out):
            e.is_running = True     # 붙여넣기는 실행 중에만 일어난다(_send_input, 라운드 4)
            e._paste_text({"name": "붙여넣기", "source": "text", "text": "${pw}"}, None)
            e.is_running = False
            e._launch_program({"name": "실행", "path": "C:/없는폴더_ornel/${pw}.exe", "args": "--p=${pw}"})
            subprocess.Popen = fake_popen
            e._run_command({"name": "명령", "command": "echo ${pw}", "shell": "cmd", "wait": True})
            subprocess.Popen = real_popen
            e._browser_failed({"name": "웹", "value": "${pw}", "on_error": "continue"}, "웹", "fill",
                              RuntimeError(f"fill failed: {secret}"))
            notice = e._expand_placeholders("전송할 문구 ${pw}", label="알림")
            described = e._describe_action_for_dry_run({"type": "paste", "source": "text", "text": "${pw}"})
    finally:
        subprocess.Popen = real_popen
        e._set_clipboard_text = real_clip
        macro_core.keyboard.press_and_release = real_keyboard
    return e, said, out.getvalue(), delivered, notice, described


def test_짧은_비밀도_필요한_동작에는_전달되고_문구에는_없다(monkeypatch):
    import window_utils
    monkeypatch.setattr(window_utils, "foreground_window", lambda: 7)      # 화면이 잠겨 있으면 맨 앞 창이 없다
    for secret in 짧은_비밀들:
        e, said, printed, delivered, notice, described = _secret_case(secret)
        assert delivered.get("paste") == secret, (secret, "붙여넣기에 실제 값이 안 갔습니다")
        assert secret in str(delivered.get("command")), (secret, "명령에 실제 값이 안 갔습니다")
        everything = "\n".join(said) + printed + str(e._last_browser_error) + str(described)
        assert secret not in everything, (secret, [m for m in said if secret in m], printed[-300:])
        assert notice == "전송할 문구 ${pw}", "값을 입력하는 동작이 아닌 칸에서 비밀 입력을 펼쳤습니다"
        assert any("비밀 입력" in m for m in said), "펼치지 않은 이유를 알리지 않았습니다"
        assert secret not in json.dumps(e.macro_data_dict(), ensure_ascii=False)


def test_짧은_비밀_때문에_평범한_로그가_망가지지_않는다():
    import backend.server as server
    for secret in 짧은_비밀들:
        평범한문구 = f"버튼 {secret}{secret} 옆을 눌렀습니다"
        runtime = AgentRuntime(tempfile.mkdtemp(), tempfile.mkdtemp())
        runtime._runs["r"] = {"_secret_values": [secret], "logs": []}
        runtime._append_status("r", 평범한문구)
        logged = runtime._runs["r"]["logs"][-1]["message"]
        real_engine = server.engine
        server.engine = _started(_engine([{"name": "pw", "type": "secret", "required": True}]), {"pw": secret})
        try:
            scrubbed = server.scrub_secrets(평범한문구)
        finally:
            server.engine = real_engine
        if len(secret) < 4:
            # 짧은 값은 처음부터 문구에 넣지 않는 것으로 막는다 - 문구 전체 바꿔치기를 하지 않는다.
            assert logged == 평범한문구 and scrubbed == 평범한문구, (secret, logged, scrubbed)
        else:
            assert secret not in logged and secret not in scrubbed, "긴 값은 마지막 그물로도 가린다"


def test_짧은_비밀은_AI_실행_기록에도_없다():
    store = _store()
    created = store.create("짧은비밀", DOC)
    for secret in 짧은_비밀들:
        runtime = AgentRuntime(store.saves_dir, store.assets_dir)
        run = runtime.start_run(created["id"], EDITOR, mode="rehearsal",
                                inputs={"검색어": "검색", "관리자비밀번호": secret})
        record = runtime.wait_for_run(run["run_id"], 60)
        assert record["inputs"]["관리자비밀번호"] == wi.MASK
        assert secret not in json.dumps(record, ensure_ascii=False), secret


def test_AI_실행과_사람_실행이_같은_표기로_값을_쓴다():
    """선언한 입력은 AI 경로도 사본 치환 대신 공용 값 조회기로 푼다(10.0·True가 아니라 10·true).
    키보드·마우스를 안 쓰는 '변수에 값 저장'만 있는 매크로를 실제로 돌려 담긴 값을 비교한다."""
    body = DOC.replace('    paste "비밀 추가" text "${관리자비밀번호}"\n', "").replace(
        'input "관리자비밀번호" type=secret required\n', "")
    store = _store()
    created = store.create("표기", body)
    runtime = AgentRuntime(store.saves_dir, store.assets_dir)
    run = runtime.start_run(created["id"], EDITOR, inputs={"검색어": "ab1", "새창으로열기": True})
    record = runtime.wait_for_run(run["run_id"], 60)
    assert record["status"] in ("completed", "succeeded"), record.get("last_message")
    ai_value = record["output_variables"]["결과"]
    human = _started(_engine_from(sf.parse_script(body)), {"검색어": "ab1", "새창으로열기": True})
    human_value = human._expand_placeholders("${검색어}/${최대개수}/${새창으로열기}/${메모}")
    assert ai_value == human_value == "ab1/10/true/", (ai_value, human_value)


# ---------------------------------------------------------------- 4.0b 마무리: 옛 매크로를 앱에서 열기
LEGACY_BODY = ('version 2\nvariable "결과" text=""\ncycle "c" step_wait=0s:\n'
               '    capture "저장" into="결과" from=literal value="${q}/${n}"\nsequence repeat 1:\n    run cycle "c"\n')


def _legacy_workflow(schema, name):
    """본문엔 선언이 없고 카탈로그에만 규칙이 있는 옛 매크로를 서버의 (시험용) 저장 폴더에 만든다."""
    import backend.server as server
    store = AgentWorkflowStore(server.SAVES_DIR, server.SCRIPT_ASSETS_DIR,
                               catalog_path=os.path.join(tempfile.mkdtemp(), "catalog.json"), script_module=sf)
    os.makedirs(server.SAVES_DIR, exist_ok=True)
    path = os.path.join(server.SAVES_DIR, name)
    text = sf.generate_script(sf.parse_script(LEGACY_BODY))
    with open(path, "w", encoding="utf-8", newline="\n") as f:
        f.write(text)
    store._save_normalized_metadata(store._normalize_metadata(name, {"input_schema": schema}))
    return store, path


def test_옛_매크로를_앱에서_열면_입력창이_뜨고_파일은_그대로다():
    import backend.server as server
    real_engine, real_store = server.engine, server.workflow_store
    name = "옛작업_%d.ams" % int(time.time() * 1000)
    store, path = _legacy_workflow(
        {"q": {"type": "string", "required": True, "description": "찾을 말"},
         "n": {"type": "number", "default": 3}}, name)
    before = open(path, "rb").read()
    server.engine, server.workflow_store = MacroEngine(update_status_callback=lambda m: None), store
    try:
        result = server.load_macro(server.SaveRequest(filename=name))
        assert result["status"] == "loaded" and result.get("input_migration") == "pending_save", result
        assert [(d["name"], d["type"]) for d in server.engine.inputs] == [("q", "text"), ("n", "number")]
        assert server.engine.inputs[0]["note"] == "찾을 말"
        assert open(path, "rb").read() == before, "여는 것만으로 파일이 변경됐습니다"
        assert not server.engine.is_dirty(), "열기만 했는데 '저장 안 한 변경'이 되었습니다"
        assert server.get_full_state()["inputs"] == server.engine.inputs, "시작 창이 사용할 선언이 화면 상태에 없습니다"
        # 시작 입구(▶·F9·여기부터·재개가 모두 이 입구를 지난다)가 그 선언으로 묻는다
        response = server.start_engine(server.EngineStartRequest(inputs={}))
        assert json.loads(response.body)["reason"] == "inputs_required"
        # 사용자가 저장하면 그때 input 줄로 기록된다
        server.save_macro(server.SaveRequest(filename=name))
        saved = open(path, encoding="utf-8").read()
        assert 'input "q" type=text required note="찾을 말"' in saved, saved
        assert 'input "n" type=number default=3' in saved, saved
    finally:
        server.engine, server.workflow_store = real_engine, real_store
        if os.path.exists(path):
            os.remove(path)


def test_손실_없이_못_옮기는_옛_규칙은_앱에서도_낮추지_않는다():
    import backend.server as server
    real_engine, real_store = server.engine, server.workflow_store
    name = "옛경로_%d.ams" % int(time.time() * 1000)
    store, path = _legacy_workflow({"q": {"type": "path", "required": True},
                                    "n": {"type": "number", "default": 3}}, name)
    before = open(path, "rb").read()
    server.engine, server.workflow_store = MacroEngine(update_status_callback=lambda m: None), store
    try:
        result = server.load_macro(server.SaveRequest(filename=name))
        assert result.get("input_migration") == "catalog_only", result
        assert server.engine.inputs == [], "path를 text 등으로 알림 없이 낮췄습니다"
        assert open(path, "rb").read() == before
        assert store.metadata_for(name)["input_schema"]["q"]["type"] == "path", "카탈로그 규칙이 변경됐습니다"
    finally:
        server.engine, server.workflow_store = real_engine, real_store
        if os.path.exists(path):
            os.remove(path)
