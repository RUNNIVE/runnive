# SPDX-FileCopyrightText: 2026 ORNel
# SPDX-License-Identifier: GPL-3.0-only
"""✋ 실패하면 물어보기(on_error=ask) - 실패한 그 자리에서 멈추고 연결된 AI → 사람 순서로 묻는다.

답은 다시 시도·건너뛰기·멈추기뿐이고, 물을 곳이 없으면 멈춘다(실패를 모른 척 넘어가지 않는다).
진짜 파일 작업(없는 파일 읽기)으로 실패를 만든다 - 전부 임시 폴더 안이다.
"""
import os
import shutil
import tempfile

import pytest

import macro_core
import script_format
from backend import simple_workflows
from macro_core import MacroEngine


def _engine():
    engine = MacroEngine()
    engine.variables = {"x": ""}
    engine.update_status = lambda _m: None
    engine.is_running = True
    engine.failures = []
    engine.failure_callback = engine.failures.append
    return engine


def _human(engine, answers, asked):
    """앱 질문 창 대신: 물을 때마다 answers에서 하나씩 꺼내 답한다(함수면 불러서)."""
    def publish(payload):
        if payload is None:
            return
        asked.append(payload)
        answer = answers.pop(0)
        if callable(answer):
            answer = answer(payload)
        engine.receive_agent_decision(payload["checkpoint_id"], None, "", value=answer,
                                      status="decided", executor="human")
    return publish


@pytest.fixture
def folder():
    path = tempfile.mkdtemp(prefix="ornel_ask_test_")
    yield path
    shutil.rmtree(path, ignore_errors=True)


def _read(path):
    return {"type": "file_op", "name": "읽기", "op": "read", "path": path, "var_name": "x",
            "on_error": "ask"}


def test_사람이_다시_시도를_고르면_같은_단계를_다시_돌아_성공한다(folder):
    engine, asked = _engine(), []
    target = os.path.join(folder, "늦게생김.txt")

    def make_then_retry(payload):
        with open(target, "w", encoding="utf-8") as f:
            f.write("생겼다")
        return "다시 시도"

    engine.human_judgment_callback = _human(engine, [make_then_retry], asked)
    engine._run_retrying(engine._file_operation, _read(target))
    assert engine.variables["x"] == "생겼다"
    assert len(asked) == 1 and asked[0]["output"]["options"] == ["다시 시도", "건너뛰기", "멈추기"]
    assert "실패했습니다" in asked[0]["prompt"]
    assert [f["outcome"] for f in engine.failures] == ["다시 시도"]
    assert engine.is_running


def test_건너뛰기는_계속하고_멈추기는_매크로를_세운다(folder):
    engine, asked = _engine(), []
    engine.human_judgment_callback = _human(engine, ["건너뛰기"], asked)
    engine._run_retrying(engine._file_operation, _read(os.path.join(folder, "없음.txt")))
    assert engine.is_running and engine.failures[-1]["outcome"] == "계속 진행"

    engine2, asked2 = _engine(), []
    engine2.human_judgment_callback = _human(engine2, ["멈추기"], asked2)
    with pytest.raises(macro_core.MacroTriggerException):
        engine2._run_retrying(engine2._file_operation, _read(os.path.join(folder, "없음.txt")))
    assert engine2.is_running is False and engine2.failures[-1]["outcome"] == "매크로 정지"


def test_다시_시도는_세_번까지만_고를_수_있다(folder):
    engine, asked = _engine(), []

    def pick(payload):
        options = payload["output"]["options"]
        return "다시 시도" if "다시 시도" in options else "건너뛰기"

    engine.human_judgment_callback = _human(engine, [pick] * 10, asked)
    engine._run_retrying(engine._file_operation, _read(os.path.join(folder, "없음.txt")))
    assert len(asked) == engine.ON_ERROR_RETRY_MAX + 1
    assert asked[-1]["output"]["options"] == ["건너뛰기", "멈추기"]
    assert "3번 다시 시도했습니다" in asked[-1]["prompt"]
    assert engine.is_running and engine._on_error_attempt == 0


def test_연결된_AI가_먼저이고_답이_없으면_사람에게_넘어간다(folder, monkeypatch):
    engine, asked, ai_asked = _engine(), [], []
    monkeypatch.setattr(MacroEngine, "AGENT_ANSWER_WAIT", 0.2)
    engine.agent_checkpoint_callback = lambda payload: payload and ai_asked.append(payload)
    engine.connected_agent_available = lambda: True
    engine.human_judgment_callback = _human(engine, ["건너뛰기"], asked)
    engine._run_retrying(engine._file_operation, _read(os.path.join(folder, "없음.txt")))
    assert len(ai_asked) == 1 and ai_asked[0]["executor"] == "connected_agent"
    assert len(asked) == 1 and asked[0]["executor"] == "human"
    assert engine.is_running


def test_AI가_답하면_사람에게_묻지_않고_판단_기록에도_남기지_않는다(folder):
    engine, asked, recorded = _engine(), [], []

    def ai(payload):
        if payload:
            engine.receive_agent_decision(payload["checkpoint_id"], None, "", value="건너뛰기",
                                          executor="connected_agent")

    engine.agent_checkpoint_callback = ai
    engine.human_judgment_callback = _human(engine, [], asked)
    engine.judgment_record_callback = recorded.append
    engine._run_retrying(engine._file_operation, _read(os.path.join(folder, "없음.txt")))
    assert asked == [] and recorded == [] and engine.is_running
    assert "x" in engine.variables and "실패 처리" not in engine.variables


def test_물을_곳이_없으면_멈추고_리허설은_묻지_않고_넘어간다(folder):
    engine = _engine()
    with pytest.raises(macro_core.MacroTriggerException):
        engine._run_retrying(engine._file_operation, _read(os.path.join(folder, "없음.txt")))
    assert engine.failures[-1]["outcome"] == "매크로 정지"

    engine2, asked = _engine(), []
    engine2.dry_run = True
    engine2.human_judgment_callback = _human(engine2, [], asked)
    assert engine2._on_error_choice({"on_error": "ask", "name": "x"}, "실패") == "continue"
    assert asked == []


def test_예전_값은_묻지_않는다():
    engine = _engine()
    engine.human_judgment_callback = lambda p: (_ for _ in ()).throw(AssertionError("물었다"))
    assert engine._on_error_choice({"on_error": "stop"}, "x") == "stop"
    assert engine._on_error_choice({}, "x") == "continue"


def test_스크립트와_간단_단계에서_ask를_쓸_수_있다(folder):
    src = '''
cycle "묻기":
    file "읽기" op=read path="C:\\\\a.txt" into="x" on_error=ask
    command "정리" "echo hi" on_error=ask

sequence:
    run cycle "묻기"
'''
    first = script_format.parse_script(src, assets_dir=None)
    got = sorted(a.get("on_error") for a in first["actions"].values())
    assert got == ["ask", "ask"]
    again = script_format.parse_script(script_format.generate_script(first, assets_dir=None), assets_dir=None)
    assert sorted(a.get("on_error") for a in again["actions"].values()) == ["ask", "ask"]

    compiled = simple_workflows.SimpleWorkflowCompiler(folder).compile(
        "묻기", [{"do": "browser", "op": "goto", "url": "https://example.com", "on_error": "ask"}])
    browser = [a for a in compiled["data"]["actions"].values() if a.get("type") == "browser"]
    assert browser and browser[0]["on_error"] == "ask"
