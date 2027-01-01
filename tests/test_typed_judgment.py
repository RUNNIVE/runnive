# SPDX-FileCopyrightText: 2026 ORNel
# SPDX-License-Identifier: GPL-3.0-only
"""4.0c - 실행 주체와 무관한 AI 판단 + 형식 있는 결과.

고정하는 계약:
  - 사람이 ▶로 시작한 실행(기본 엔진)에서도 AI 판단 단계가 판단 실행기(앱 질문 창)를 부른다.
  - AI가 시작한 실행은 예전처럼 MCP 체크포인트(attention_required → submit_decision)로 답한다.
  - 결과 형식 boolean/number/text/choice. 값은 변수에 담기고 뒤 단계가 `${변수}`로 쓴다 -
    같은 매크로를 사람 실행과 AI 실행으로 돌려 같은 값이 보인다.
  - choice 밖의 답, 형식이 틀린 답, 판단 못 함, 시간 초과, 물을 곳 없음은 '아니오'가 아니라 실패(매크로 정지).
  - 목록 밖 실행기로는 넘어가지 않는다. 목록 안에서는 앞 실행기가 못 하면 다음 실행기에게 묻는다(2026-10-16).
  - 옛 boolean 판단은 그대로 읽히고 같은 줄로 써진다. 새 판단은 Script v2로 왕복하고, 옛 Ornel은 읽기를 거부한다.
"""
import copy
import json
import os
import subprocess
import sys
import tempfile
import threading
import time

import pytest

import judgment
import script_format as sf
import script_v2_writer as w
from backend.agent_runtime import AgentRuntime
from backend.judgment_desk import HumanJudgmentDesk, JudgmentDeskError
from backend.simple_workflows import SimpleWorkflowCompiler
from macro_core import MacroEngine

pytestmark = pytest.mark.filterwarnings("ignore::DeprecationWarning")
REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


# ---------------------------------------------------------------- 판단 규칙(judgment)
def test_답_검사는_형식을_추측해서_바꾸지_않는다():
    num = {"type": "number", "into": "n", "min": 0, "max": 10}
    assert judgment.validate_answer(num, 3) == (3.0, None)
    assert judgment.validate_answer(num, "3")[1]          # 글자 "3"은 숫자가 아니다
    assert judgment.validate_answer(num, True)[1]         # 불리언도 숫자가 아니다
    assert judgment.validate_answer(num, 11)[1] and judgment.validate_answer(num, float("nan"))[1]
    choice = {"type": "choice", "into": "c", "options": ["#1042", "#1043"]}
    assert judgment.validate_answer(choice, "#1042") == ("#1042", None)
    assert judgment.validate_answer(choice, "#1044")[1]   # 목록 밖
    assert judgment.validate_answer(choice, " #1042")[1]  # 비슷해도 대신 고르지 않는다
    text = {"type": "text", "into": "t", "max_length": 5}
    assert judgment.validate_answer(text, "#1042") == ("#1042", None)
    assert judgment.validate_answer(text, "${비밀:pw}")[1]   # 펼쳐질 수 있는 답은 받지 않는다
    assert judgment.validate_answer(text, "")[1] and judgment.validate_answer(text, "123456")[1]
    assert judgment.validate_answer({"type": "boolean"}, False) == (False, None)
    assert judgment.validate_answer({"type": "boolean"}, "아니오")[1]


def test_결과는_4_0b_값_규칙으로_변수에_담긴다():
    assert judgment.stored_value({"type": "number"}, 12) == 12.0
    assert judgment.stored_value({"type": "boolean"}, True) == 1.0
    assert judgment.stored_value({"type": "choice"}, "#1042") == "#1042"
    variables = {"n": 0.0, "t": ""}
    assert judgment.store_problem({"type": "number", "into": "t"}, variables)
    assert judgment.store_problem({"type": "text", "into": "n"}, variables)
    assert judgment.store_problem({"type": "choice", "into": "없음", "options": ["a", "b"]}, variables)
    assert judgment.store_problem({"type": "text", "into": "t"}, variables) is None


# ---------------------------------------------------------------- 실제 엔진으로 매크로 전체를 돌린다
def _macro(steps, folder, name="판단"):
    data = SimpleWorkflowCompiler(os.path.join(folder, "assets")).compile(name, steps)["data"]
    path = os.path.join(folder, name + ".json")
    with open(path, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False)
    return data, path


def _recording_engine(seen, **kw):
    """실제 입력은 내지 않고, 단계가 받은 글자(`${변수}`를 펼친 결과)만 적는다."""
    eng = MacroEngine(**kw)
    eng.update_status = eng.update_status or (lambda m: None)

    def run(action):
        text = action.get("text")
        if text is not None:
            seen.append(eng._expand_placeholders(text, label="시험"))
    eng._execute_single_action = run
    return eng


CHOICE_STEPS = [
    {"do": "agent_decision", "prompt": "처리할 주문을 선택해라", "output": "choice",
     "options": ["#1042", "#1043", "#1044"], "into": "선택한_주문"},
    {"do": "type", "text": "주문 ${선택한_주문} 처리"},
]


def _wait(pred, timeout=5.0):
    end = time.time() + timeout
    while time.time() < end:
        value = pred()
        if value:
            return value
        time.sleep(0.02)
    raise AssertionError("대기한 상태가 오지 않았습니다")


def _human_run(steps, answer, folder, *, cannot=False, executors_override=None):
    """사람이 ▶로 돌린 실행: 기본 엔진 + 사람 판단 창구. (엔진, 받은 글자들, 창구에 뜬 것) 반환."""
    data, path = _macro(steps, folder)
    if executors_override is not None:
        data["conditions"][0]["agent_executors"] = executors_override
        with open(path, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False)
    seen = []
    eng = _recording_engine(seen)
    desk = HumanJudgmentDesk()
    eng.human_judgment_callback = desk.publisher(eng, source="사용자 실행")
    assert eng.load_from_file(path)
    eng.start_macro()
    pending = None
    if answer is not None or cannot:
        pending = _wait(desk.pending)
        desk.answer(pending["request_id"], value=answer, cannot_decide=cannot)
    _wait(lambda: not eng.is_running)
    time.sleep(0.05)
    return eng, seen, pending


def test_사람이_시작한_실행에서도_AI_판단이_판단_실행기를_부르고_결과를_뒤_단계가_쓴다():
    with tempfile.TemporaryDirectory() as folder:
        eng, seen, pending = _human_run(CHOICE_STEPS, "#1043", folder)
        assert pending["output"] == {"type": "choice", "options": ["#1042", "#1043", "#1044"]}
        assert pending["source"] == "사용자 실행"
        assert eng.variables["선택한_주문"] == "#1043"
        assert seen == ["주문 #1043 처리"]
        assert not (eng.last_failure or {}).get("kind")


def test_후보_밖의_답은_창구가_거절하고_판단은_열린_채로_남는다():
    with tempfile.TemporaryDirectory() as folder:
        data, path = _macro(CHOICE_STEPS, folder)
        seen = []
        eng = _recording_engine(seen)
        desk = HumanJudgmentDesk()
        eng.human_judgment_callback = desk.publisher(eng)
        eng.load_from_file(path)
        eng.start_macro()
        pending = _wait(desk.pending)
        with pytest.raises(JudgmentDeskError) as err:
            desk.answer(pending["request_id"], value="#9999")
        assert err.value.code == "invalid_judgment_value"
        assert desk.pending()["request_id"] == pending["request_id"]   # 고쳐서 다시 답할 수 있다
        desk.answer(pending["request_id"], value="#1042")
        _wait(lambda: not eng.is_running)
        assert seen == ["주문 #1042 처리"]


def test_엔진은_창구를_거치지_않은_후보_밖_답도_실패로_멈춘다():
    """창구 검사를 빠져나온 값(직접 receive_agent_decision)도 엔진이 최종으로 거절한다."""
    with tempfile.TemporaryDirectory() as folder:
        data, path = _macro(CHOICE_STEPS, folder)
        seen = []
        eng = _recording_engine(seen)
        got = []
        eng.human_judgment_callback = lambda p: got.append(p)
        eng.load_from_file(path)
        eng.start_macro()
        payload = _wait(lambda: next((p for p in got if p), None))
        assert eng.receive_agent_decision(payload["checkpoint_id"], value="#1045", executor="human")
        _wait(lambda: not eng.is_running)
        assert seen == []                                     # 뒤 단계로 가지 않았다
        assert eng.last_failure["kind"] == "judgment_invalid"
        assert eng.last_failure["outcome"] == "매크로 정지"


BOOL_STEPS = [
    {"do": "agent_decision", "prompt": "로그인되어 있나요?", "choices": ["예", "아니오"],
     "on_timeout": "skip"},
    {"do": "type", "text": "다음 단계"},
]


@pytest.mark.parametrize("cannot, executors, kind", [
    (True, None, "judgment_cannot_decide"),                    # 사람이 '판단할 수 없음'
    (False, ["connected_agent"], "judgment_unavailable"),      # AI에게만 묻는데 AI가 없다 - 사람에게 넘기지 않는다
])
def test_판단을_못_하면_아니오가_아니라_실패로_멈춘다(cannot, executors, kind):
    with tempfile.TemporaryDirectory() as folder:
        eng, seen, _pending = _human_run(BOOL_STEPS, None, folder, cannot=cannot,
                                         executors_override=executors)
        assert eng.last_failure["kind"] == kind
        assert eng.last_failure["outcome"] == "매크로 정지"
        assert seen == []      # '아니오' 갈래(skip → 다음 단계)로 가지 않았다


def test_시간이_지나도_아니오가_아니라_실패다():
    with tempfile.TemporaryDirectory() as folder:
        steps = [dict(BOOL_STEPS[0], timeout_seconds=0.3), BOOL_STEPS[1]]
        eng, seen, _ = _human_run(steps, None, folder)
        assert eng.last_failure["kind"] == "judgment_timeout"
        assert seen == []


def test_boolean_아니오는_예전처럼_미감지_갈래로_간다():
    with tempfile.TemporaryDirectory() as folder:
        eng, seen, pending = _human_run(BOOL_STEPS, False, folder)
        assert pending["output"] == {"type": "boolean"} and pending["choices"] == ["예", "아니오"]
        assert seen == ["다음 단계"]                  # skip = 다음으로
        assert not (eng.last_failure or {}).get("kind")


# ---------------------------------------------------------------- AI가 시작한 실행
def _agent_run(steps, folder, submit):
    data, path = _macro(steps, folder)
    seen = []
    main = MacroEngine()
    main.load_from_file(path)
    runtime = AgentRuntime(folder, os.path.join(folder, "assets"),
                           engine_factory=lambda **kw: _recording_engine(seen, **kw))
    runtime.judgment_desk = HumanJudgmentDesk()
    run = runtime.start_run("current", main)
    waiting = runtime.wait_for_run(run["run_id"], 5)
    assert waiting["status"] == "attention_required", waiting
    result = submit(runtime, run["run_id"], waiting["checkpoint"])
    done = runtime.wait_for_run(run["run_id"], 5)
    return waiting, result, done, seen


def test_AI가_시작한_실행은_MCP_체크포인트로_형식_있는_답을_받는다():
    with tempfile.TemporaryDirectory() as folder:
        waiting, result, done, seen = _agent_run(
            CHOICE_STEPS, folder,
            lambda rt, rid, cp: rt.submit_decision(rid, cp["checkpoint_id"], value="#1043"))
        cp = waiting["checkpoint"]
        assert cp["output"] == {"type": "choice", "options": ["#1042", "#1043", "#1044"]}
        assert cp["executor"] == "connected_agent"
        assert result["value"] == "#1043"
        assert done["status"] == "completed", done
        # 사람 실행과 **같은 값**이 같은 모양으로 보인다
        assert done["output_variables"]["선택한_주문"] == "#1043"
        assert seen == ["주문 #1043 처리"]


def test_AI의_형식이_틀린_답은_돌려보내고_판단_불가는_사람에게_넘기고_사람도_못하면_실패다():
    """기본 순서 '연결된 AI → 사람'은 AI가 못 정하면 사람에게 묻는다는 뜻이다(2026-10-16).
    사람도 '판단할 수 없음'이면 그때 '아니오'가 아니라 실패로 멈춘다."""
    from backend.agent_runtime import AgentRuntimeError
    with tempfile.TemporaryDirectory() as folder:
        _data, path = _macro(CHOICE_STEPS, folder)
        seen = []
        main = MacroEngine()
        main.load_from_file(path)
        runtime = AgentRuntime(folder, os.path.join(folder, "assets"),
                               engine_factory=lambda **kw: _recording_engine(seen, **kw))
        runtime.judgment_desk = desk = HumanJudgmentDesk()
        run = runtime.start_run("current", main)
        waiting = runtime.wait_for_run(run["run_id"], 5)
        cp = waiting["checkpoint"]
        with pytest.raises(AgentRuntimeError) as err:
            runtime.submit_decision(run["run_id"], cp["checkpoint_id"], value="#1045")
        assert err.value.code == "invalid_decision_value"
        with pytest.raises(AgentRuntimeError):
            runtime.submit_decision(run["run_id"], cp["checkpoint_id"], True)   # choice 판단에 detected는 안 된다
        result = runtime.submit_decision(run["run_id"], cp["checkpoint_id"], cannot_decide=True)
        assert result["result"] == "cannot_decide"
        pending = _wait(desk.pending)                                          # 사람에게 넘어왔다
        assert pending["source"] == "AI 실행"
        desk.answer(pending["request_id"], cannot_decide=True)
        done = runtime.wait_for_run(run["run_id"], 5)
        assert done["status"] == "failed", done
        assert done["failure"]["kind"] == "judgment_cannot_decide"
        assert seen == []


def test_AI_실행의_옛_boolean_응답은_그대로_통한다():
    with tempfile.TemporaryDirectory() as folder:
        _w, result, done, seen = _agent_run(
            BOOL_STEPS, folder, lambda rt, rid, cp: rt.submit_decision(rid, cp["checkpoint_id"], True, "확인"))
        assert result["detected"] is True and done["status"] == "completed"
        assert seen == ["다음 단계"]     # 예 = 감지됨(대상 없음·이어가기) → 다음 단계


def test_숫자와_글자_결과도_변수에_형식대로_담긴다():
    steps = [
        {"do": "agent_decision", "prompt": "남은 재고는?", "output": "number", "into": "재고", "min": 0},
        {"do": "agent_decision", "prompt": "받는 사람은?", "output": "text", "into": "받는사람"},
        {"do": "type", "text": "${받는사람}에게 ${재고}개"},
    ]
    with tempfile.TemporaryDirectory() as folder:
        data, path = _macro(steps, folder)
        seen = []
        eng = _recording_engine(seen)
        desk = HumanJudgmentDesk()
        eng.human_judgment_callback = desk.publisher(eng)
        eng.load_from_file(path)
        eng.start_macro()
        first = _wait(desk.pending)
        assert first["output"]["type"] == "number"
        with pytest.raises(JudgmentDeskError):
            desk.answer(first["request_id"], value="12")             # 글자 "12"는 숫자가 아니다
        desk.answer(first["request_id"], value=12)
        second = _wait(lambda: (p := desk.pending()) and p["request_id"] != first["request_id"] and p)
        desk.answer(second["request_id"], value="김철수")
        _wait(lambda: not eng.is_running)
        assert eng.variables["재고"] == 12.0 and eng.variables["받는사람"] == "김철수"
        assert seen == ["김철수에게 12개"]


# ---------------------------------------------------------------- 서버: 사람의 답은 앱 창에서만
class _Req:
    def __init__(self, origin=None):
        self.headers = {"origin": origin} if origin else {}


def test_사람_판단_답은_앱_창에서_온_요청만_받는다(monkeypatch):
    import backend.server as srv
    desk = HumanJudgmentDesk()

    class _Eng:
        def receive_agent_decision(self, *a, **k):
            self.got = k
            return True
    eng = _Eng()
    desk.publish(eng, {"checkpoint_id": "c", "prompt": "q", "output": {"type": "boolean"}})
    monkeypatch.setattr(srv, "judgment_desk", desk)
    rid = srv.local_pending_judgment()["pending"]["request_id"]
    denied = srv.local_answer_judgment(rid, srv.JudgmentAnswerRequest(value=True), _Req())
    assert getattr(denied, "status_code", 200) == 403
    ok = srv.local_answer_judgment(rid, srv.JudgmentAnswerRequest(value=True), _Req("http://127.0.0.1:8000"))
    assert ok["status"] == "judgment_received" and eng.got["value"] is True


# ---------------------------------------------------------------- Script v2
def _state_with_judgments():
    return {
        "variables": {"선택한 주문": "", "재고": 0.0, "로그인됨": 0.0},
        "variable_initial": {"선택한 주문": "", "재고": 0.0, "로그인됨": 0.0},
        "conditions": [
            {"name": "옛 판단", "cond_type": "agent", "agent_prompt": "로그인했나?",
             "agent_choices": ["예", "아니오"], "agent_checkpoint_id": "옛 판단"},
            {"name": "주문", "cond_type": "agent", "agent_prompt": "선택해라", "agent_choices": ["예", "아니오"],
             "agent_checkpoint_id": "주문", "agent_executors": ["human"],
             "agent_output": {"type": "choice", "into": "선택한 주문", "options": ["#1042", "${후보}"]}},
            {"name": "재고", "cond_type": "agent", "agent_prompt": "몇 개?", "agent_choices": ["예", "아니오"],
             "agent_checkpoint_id": "재고", "agent_output": {"type": "number", "into": "재고", "min": 0.0}},
            {"name": "저장", "cond_type": "agent", "agent_prompt": "됨?", "agent_choices": ["됨", "안됨"],
             "agent_checkpoint_id": "저장", "agent_output": {"type": "boolean", "into": "로그인됨"}},
        ],
        "cycles": [{"name": "c", "actions": []}], "actions": {}, "global_sequence": [],
    }


def test_형식_있는_판단은_v2로_손실_없이_왕복하고_옛_판단_줄은_그대로다():
    state = _state_with_judgments()
    text = sf.generate_script(copy.deepcopy(state), assets_dir=tempfile.mkdtemp())
    assert 'condition "옛 판단" agent "로그인했나?" choices ["예" "아니오"]\n' in text
    assert ('condition "주문" agent "선택해라" output=choice options ["#1042" "${후보}"] '
            'into="선택한 주문" ask=human') in text
    back = sf.parse_script(text, assets_dir=tempfile.mkdtemp())
    assert w.runtime_difference(w.runtime_view(state), w.runtime_view(back)) is None
    assert sf.generate_script(copy.deepcopy(back), assets_dir=tempfile.mkdtemp()) == text
    assert back["conditions"][1]["agent_output"]["options"] == ["#1042", "${후보}"]
    assert "agent_output" not in back["conditions"][0] and "agent_executors" not in back["conditions"][0]


def test_v1으로는_형식_있는_판단을_줄여_쓰지_않는다():
    with pytest.raises(sf.ScriptExportError):
        sf.generate_script(_state_with_judgments(), assets_dir=tempfile.mkdtemp(), version=1)


def test_간단_단계의_판단은_결과_변수를_형식에_맞게_만든다():
    data = SimpleWorkflowCompiler(tempfile.mkdtemp()).compile("t", CHOICE_STEPS)["data"]
    assert data["variables"]["선택한_주문"] == ""
    cond = data["conditions"][0]
    assert cond["agent_output"] == {"type": "choice", "into": "선택한_주문", "options": ["#1042", "#1043", "#1044"]}
    from backend.simple_workflows import SimpleWorkflowCompileError
    with pytest.raises(SimpleWorkflowCompileError):
        SimpleWorkflowCompiler(tempfile.mkdtemp()).compile("t", [
            {"do": "agent_decision", "prompt": "q", "output": "choice", "options": ["a"], "into": "x"}])


# ---------------------------------------------------------------- connected_agent = '지금 연결된 AI' (실행 시작 주체와 무관)
def _human_engine_with_both(path, *, agent_present, runtime, desk, seen):
    """서버의 기본 엔진과 같은 배선: 연결된 AI 창구(외부 판단 기록) + 사람 창구 + 연결 판정."""
    eng = _recording_engine(seen)
    eng.agent_checkpoint_callback = runtime.external_judgment_publisher(eng)
    eng.connected_agent_available = lambda: agent_present
    eng.human_judgment_callback = desk.publisher(eng, source="사용자 실행")
    eng.run_id = "human-run-1"
    assert eng.load_from_file(path)
    return eng


def test_사람이_시작한_실행도_연결된_AI가_있으면_그_AI가_기존_도구로_판단한다():
    with tempfile.TemporaryDirectory() as folder:
        _data, path = _macro(CHOICE_STEPS, folder)
        runtime = AgentRuntime(folder, os.path.join(folder, "assets"))
        desk, seen = HumanJudgmentDesk(), []
        eng = _human_engine_with_both(path, agent_present=True, runtime=runtime, desk=desk, seen=seen)
        eng.start_macro()
        active = _wait(lambda: runtime.get_active_run(include_external=True))
        assert active["status"] == "attention_required" and active["initiator"] == "사용자"
        assert active["checkpoint"]["executor"] == "connected_agent"
        assert active["checkpoint"]["output"]["options"] == ["#1042", "#1043", "#1044"]
        assert desk.pending() is None                         # 사람에게는 묻지 않았다
        assert runtime.get_active_run() is None               # AI 실행 슬롯(사람 ▶ 막기 판정)과는 섞지 않는다
        got = runtime.submit_decision(active["run_id"], active["checkpoint"]["checkpoint_id"], value="#1044")
        assert got["value"] == "#1044"
        _wait(lambda: not eng.is_running)
        assert seen == ["주문 #1044 처리"]
        assert runtime.get_run(active["run_id"])["status"] == "stopped"


def test_AI가_시작한_실행도_같은_연결_판정을_쓴다():
    """AI가 시작했어도 지금 연결된 AI가 없으면 connected_agent를 쓸 수 없다 - 기본 순서대로 사람에게."""
    with tempfile.TemporaryDirectory() as folder:
        _data, path = _macro(CHOICE_STEPS, folder)
        seen = []
        main = MacroEngine()
        main.load_from_file(path)
        runtime = AgentRuntime(folder, os.path.join(folder, "assets"),
                               engine_factory=lambda **kw: _recording_engine(seen, **kw))
        runtime.judgment_desk = desk = HumanJudgmentDesk()
        runtime.agent_presence = lambda: False
        run = runtime.start_run("current", main)
        pending = _wait(desk.pending)
        assert pending["source"] == "AI 실행"
        assert runtime.get_run(run["run_id"])["status"] != "attention_required"
        desk.answer(pending["request_id"], value="#1042")
        done = runtime.wait_for_run(run["run_id"], 5)
        assert done["status"] == "completed" and seen == ["주문 #1042 처리"]


def test_AI가_없으면_사람_대체로_가고_AI만_지정했으면_몰래_넘어가지_않는다():
    with tempfile.TemporaryDirectory() as folder:
        _data, path = _macro(CHOICE_STEPS, folder)
        runtime = AgentRuntime(folder, os.path.join(folder, "assets"))
        desk, seen = HumanJudgmentDesk(), []
        eng = _human_engine_with_both(path, agent_present=False, runtime=runtime, desk=desk, seen=seen)
        eng.start_macro()
        pending = _wait(desk.pending)                          # 기본 순서: AI 없음 → 사람
        assert runtime.get_active_run(include_external=True) is None
        desk.answer(pending["request_id"], value="#1043")
        _wait(lambda: not eng.is_running)
        assert seen == ["주문 #1043 처리"]

    with tempfile.TemporaryDirectory() as folder:
        data, path = _macro(CHOICE_STEPS, folder)
        data["conditions"][0]["agent_executors"] = ["connected_agent"]
        with open(path, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False)
        runtime = AgentRuntime(folder, os.path.join(folder, "assets"))
        desk, seen = HumanJudgmentDesk(), []
        eng = _human_engine_with_both(path, agent_present=False, runtime=runtime, desk=desk, seen=seen)
        eng.start_macro()
        _wait(lambda: not eng.is_running)
        assert desk.pending() is None and seen == []
        assert eng.last_failure["kind"] == "judgment_unavailable"
