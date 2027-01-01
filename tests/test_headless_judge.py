# SPDX-FileCopyrightText: 2026 ORNel
# SPDX-License-Identifier: GPL-3.0-only
"""창 없이 터미널 AI에게 묻는 판단 실행기(backend/headless_judge.py).

진짜 CLI 대신 tests/fixtures/fake_ai_cli.py를 띄운다 - 진짜 CLI가 받을 인자 모양(도구 끔·MCP 없음·읽기 전용·
그림 첨부·답 스키마)을 그 가짜가 검사한다. 실제 화면 캡처·실제 입력은 하지 않는다."""
import contextlib
import json
import os
import tempfile
import threading
import time

import judgment
import script_format as sf
from backend.headless_judge import (
    HeadlessJudge, JudgeError, _Job, answer_schema, ask_claude, ask_codex, build_prompt, find_executable,
)
from backend.simple_workflows import SimpleWorkflowCompiler
from macro_core import MacroEngine

FAKE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "fixtures", "fake_ai_cli.py")
PNG = b"\x89PNG\r\n\x1a\nfake"


@contextlib.contextmanager
def _env(**values):
    old = {k: os.environ.get(k) for k in values}
    os.environ.update({k: str(v) for k, v in values.items()})
    try:
        yield
    finally:
        for key, value in old.items():
            if value is None:
                os.environ.pop(key, None)
            else:
                os.environ[key] = value


def _judge(enabled=("claude_cli", "codex_cli"), timeout=30):
    settings = {name: {"enabled": name in enabled, "path": FAKE} for name in ("claude_cli", "codex_cli")}
    settings["timeout_seconds"] = timeout
    return HeadlessJudge(lambda: settings, capture=lambda region: PNG)


def _wait(pred, timeout=10.0):
    end = time.time() + timeout
    while time.time() < end:
        value = pred()
        if value:
            return value
        time.sleep(0.02)
    raise AssertionError("대기한 상태가 오지 않았습니다")


# ---------------------------------------------------------------- 계약
def test_새_실행기는_적어야만_쓰고_기본_목록은_그대로다():
    assert judgment.normalize_executors(["codex_cli", "human"]) == ["codex_cli", "human"]
    assert judgment.normalize_executors(None) == ["connected_agent", "human"]
    assert "claude_cli" not in judgment.DEFAULT_EXECUTORS and "codex_cli" not in judgment.DEFAULT_EXECUTORS
    assert judgment.EXECUTOR_LABELS["codex_cli"] == "Codex(창 없이)"


def test_스크립트_v2에_ask로_적고_그대로_왕복한다():
    text = ('version 2\n\nvariable "재고" value=0 initial=0\n\n'
            'condition "재고 읽기" agent "남은 재고는?" output=number into=재고 ask=codex_cli,human\n\n'
            'cycle "c" repeat 1:\n    var 재고 += 1\n\nsequence repeat 1:\n    run cycle "c"\n')
    data = sf.parse_script(text)
    cond = data["conditions"][0]
    assert cond["agent_executors"] == ["codex_cli", "human"]
    written = sf.generate_script(data)
    assert "ask=codex_cli,human" in written
    again = sf.parse_script(written)
    assert again["conditions"][0]["agent_executors"] == ["codex_cli", "human"]


def test_답_스키마는_형식마다_엄격하고_질문에는_적힌_변수만_실린다():
    choice = answer_schema({"type": "choice", "options": ["#1", "#2"]})
    assert choice["properties"]["answer"] == {"type": "string", "enum": ["#1", "#2"]}
    assert choice["additionalProperties"] is False and set(choice["required"]) == {"answer", "cannot_decide", "reason"}
    assert answer_schema({"type": "number"})["properties"]["answer"] == {"type": "number"}
    prompt = build_prompt({"prompt": "주문 ${주문번호}가 화면에 있나?", "output": {"type": "boolean"},
                           "choices": ["예", "아니오"],
                           "variables": {"주문번호": "A-1", "고객전화": "010-0000-0000"}})
    assert "A-1" in prompt and "010-0000-0000" not in prompt
    assert "Do not run commands" in prompt


# ---------------------------------------------------------------- 가짜 CLI로 실제 호출 경로
def test_Claude는_도구_없이_그림을_붙여_묻고_구조화된_답을_읽는다():
    with tempfile.TemporaryDirectory() as work, _env(FAKE_AI_MODE="ok", FAKE_AI_ANSWER="true",
                                                       FAKE_AI_LOG=os.path.join(work, "log.jsonl")):
        payload = {"prompt": "완료됐나?", "output": {"type": "boolean"}, "choices": ["예", "아니오"]}
        answer = ask_claude(FAKE, payload, PNG, work, 30, _Job())
        assert answer == {"answer": True, "cannot_decide": False, "reason": "가짜 답"}
        with open(os.path.join(work, "log.jsonl"), encoding="utf-8") as handle:
            call = json.loads(handle.readline())
        assert call["files"] == []          # 빈 임시 폴더에서 돈다(그림은 표준 입력으로 넘긴다)


def test_Codex는_읽기_전용으로_그림_파일과_스키마를_주고_마지막_답_파일을_읽는다():
    with tempfile.TemporaryDirectory() as work, _env(FAKE_AI_MODE="ok", FAKE_AI_ANSWER='"#2"'):
        payload = {"prompt": "어느 주문?", "output": {"type": "choice", "options": ["#1", "#2"]}}
        answer = ask_codex(FAKE, payload, PNG, work, 30, _Job())
        assert answer["answer"] == "#2"


def test_로그인_안_됨_엉뚱한_답_시간_초과는_판단_실패로_돌아온다():
    payload = {"prompt": "?", "output": {"type": "boolean"}, "choices": ["예", "아니오"]}
    for asker in (ask_claude, ask_codex):
        with tempfile.TemporaryDirectory() as work, _env(FAKE_AI_MODE="notlogged"):
            try:
                asker(FAKE, payload, PNG, work, 30, _Job())
                raise AssertionError("로그인 안 됨이 통과했다")
            except JudgeError as exc:
                assert exc.status == "provider_error" and "로그인" in exc.message
        with tempfile.TemporaryDirectory() as work, _env(FAKE_AI_MODE="garbage"):
            try:
                asker(FAKE, payload, PNG, work, 30, _Job())
                raise AssertionError("JSON이 아닌 답이 통과했다")
            except JudgeError as exc:
                assert exc.status == "provider_error"
    with tempfile.TemporaryDirectory() as work, _env(FAKE_AI_MODE="slow"):
        started = time.time()
        try:
            ask_codex(FAKE, payload, PNG, work, 2, _Job())
            raise AssertionError("시간 초과가 통과했다")
        except JudgeError as exc:
            assert exc.status == "timeout"
        assert time.time() - started < 20


def test_켜고_설치_로그인돼야_쓸_수_있다():
    with _env(FAKE_AI_MODE="ok"):
        judge = _judge(enabled=("codex_cli",))
        assert judge.available("codex_cli") is True
        assert judge.available("claude_cli") is False          # 꺼져 있다
        status = judge.status()["providers"]
        assert status["claude_cli"]["installed"] and status["claude_cli"]["logged_in"]
        assert status["codex_cli"]["version"].startswith("9.9.9")
    with _env(FAKE_AI_MODE="notlogged"):
        judge = _judge()
        assert judge.available("claude_cli") is False and judge.available("codex_cli") is False
        assert "claude auth login" in judge.status()["providers"]["claude_cli"]["detail"]
    missing = HeadlessJudge(lambda: {"codex_cli": {"enabled": True, "path": r"C:\없는\codex.exe"}})
    assert missing.available("codex_cli") is False
    assert find_executable("codex_cli", r"C:\없는\codex.exe") is None


# ---------------------------------------------------------------- 실제 엔진으로 매크로를 돌린다
def _engine_with(path, judge, seen):
    eng = MacroEngine()
    eng.update_status = lambda m: None

    def run(action):
        text = action.get("text")
        if text is not None:
            seen.append(eng._expand_placeholders(text, label="시험"))
    eng._execute_single_action = run
    judge.attach(eng)
    assert eng.load_from_file(path)
    return eng


def _macro(folder, ask, output="number"):
    steps = [{"do": "agent_decision", "prompt": "남은 재고는?", "output": output, "into": "재고", "ask": ask},
             {"do": "type", "text": "재고 ${재고}"}]
    data = SimpleWorkflowCompiler(os.path.join(folder, "assets")).compile("창없이", steps)["data"]
    path = os.path.join(folder, "m.json")
    with open(path, "w", encoding="utf-8") as handle:
        json.dump(data, handle, ensure_ascii=False)
    return path


def test_판단_단계가_창_없이_Codex에게_묻고_답을_변수에_담아_다음_단계가_쓴다():
    with tempfile.TemporaryDirectory() as folder, _env(FAKE_AI_MODE="ok", FAKE_AI_ANSWER="42"):
        seen = []
        eng = _engine_with(_macro(folder, ["codex_cli"]), _judge(), seen)
        eng.start_macro()
        _wait(lambda: not eng.is_running, 30)
        assert seen == ["재고 42"] and eng.variables["재고"] == 42.0


def test_판단_못_함은_아니오가_아니라_실패로_멈춘다():
    with tempfile.TemporaryDirectory() as folder, _env(FAKE_AI_MODE="cannot", FAKE_AI_ANSWER="0"):
        seen = []
        eng = _engine_with(_macro(folder, ["claude_cli"]), _judge(), seen)
        eng.start_macro()
        _wait(lambda: not eng.is_running, 30)
        assert seen == []
        assert eng.last_failure["kind"] == "judgment_cannot_decide"


def test_꺼진_실행기는_묻기_전에_다음_실행기로_넘어가고_목록_밖으로는_가지_않는다():
    with tempfile.TemporaryDirectory() as folder, _env(FAKE_AI_MODE="ok", FAKE_AI_ANSWER="7"):
        seen, human = [], []
        eng = _engine_with(_macro(folder, ["claude_cli", "human"]), _judge(enabled=()), seen)
        eng.human_judgment_callback = lambda payload: human.append(payload)
        eng.start_macro()
        payload = _wait(lambda: next((p for p in human if p), None))
        assert payload["executor"] == "human"
        eng.receive_agent_decision(payload["checkpoint_id"], value=7, executor="human")
        _wait(lambda: not eng.is_running, 30)
        assert seen == ["재고 7"]
        # 사람 없이 claude_cli만 적었는데 꺼져 있으면 묻을 곳이 없어 멈춘다
        seen2 = []
        eng2 = _engine_with(_macro(folder, ["claude_cli"]), _judge(enabled=()), seen2)
        eng2.start_macro()
        _wait(lambda: not eng2.is_running, 30)
        assert seen2 == [] and eng2.last_failure["kind"] == "judgment_unavailable"


def test_매크로를_멈추면_돌던_CLI를_끝낸다():
    with tempfile.TemporaryDirectory() as folder, _env(FAKE_AI_MODE="slow"):
        seen = []
        judge = _judge(timeout=120)
        eng = _engine_with(_macro(folder, ["codex_cli"]), judge, seen)
        eng.start_macro()
        job = _wait(lambda: next(iter(judge._jobs.values()), None), 15)   # 가짜 CLI를 여러 번 띄운다 - 바쁜 PC에선 5초가 빠듯하다
        _wait(lambda: job.process is not None and job.process.poll() is None)
        started = time.time()
        threading.Thread(target=eng.stop_macro, daemon=True).start()
        _wait(lambda: job.process.poll() is not None, 15)
        assert time.time() - started < 15 and job.cancelled.is_set()
        _wait(lambda: not eng.is_running, 15)
        assert seen == []


def test_켜지는_순간에_멈춰도_AI가_남아_돌지_않는다(monkeypatch):
    import sys
    import pytest
    from backend import headless_judge as hj
    job, real = hj._Job(), hj.subprocess.Popen

    def popen(cmd, **kwargs):
        process = real(cmd, **kwargs)
        if cmd[0] == sys.executable:
            job.kill()                  # 프로세스는 켜졌지만 job은 아직 모른다
        return process
    monkeypatch.setattr(hj.subprocess, "Popen", popen)
    began = time.monotonic()
    with pytest.raises(hj.JudgeError):
        hj._run(job, [sys.executable, "-c", "import time; time.sleep(20)"], b"", ".", 30)
    assert time.monotonic() - began < 10
