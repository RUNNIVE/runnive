# SPDX-FileCopyrightText: 2026 ORNel
# SPDX-License-Identifier: GPL-3.0-only
"""그대로 재생할 수 없는 동작을 AI에게 다시 시키기(2026-12-15).

검토의 '다시 시키기…' → 🤖 AI에게 일 시키기 단계(ai_task) → 실행할 때마다 사람이 보낼 글을 확인 → 창 없는 AI.
"""
import json
import os
import threading
import types

import pytest

import script_format as sf
import script_v2_writer as w
from backend import headless_judge as hj
from backend.computer_use import reask, replay
from backend.simple_workflows import SimpleWorkflowCompileError, SimpleWorkflowCompiler
from macro_core import MacroEngine, MacroTriggerException


# ------------------------------------------------------------------ 검토 화면
def _reask_record(env):
    from tests.test_replay_outside import _mixed
    rid, out = _mixed(env, "w1", [("mcp__mail__send", {"to": "a@b.c", "body": "안녕"}), ("Bash", {"command": "make a"})])
    return rid, {"task_id": out["tasks"][-1]["id"]}


def test_다시_시키기는_초안을_보고_고친_글로만_단계가_된다():
    from tests.test_cu_promote import Env
    from backend.computer_use import review as rv
    env = Env()
    rid, select = _reask_record(env)
    view = env.lib.review(rid, select)
    step = next(s for s in view["steps"] if "reask" in s["options"])
    assert step["blocking"]
    # 초안을 열지 않고는 못 고른다
    with pytest.raises(rv.ReviewError) as caught:
        env.lib.review_decide(rid, select, step["id"], {"reask": {"text": "아무거나", "ai": "codex_cli", "folder": "C:\\a", "seen": "x"}})
    assert caught.value.code == "reask_unseen"
    shown = env.lib.review_reveal(rid, step["id"], "reask")
    assert "send 도구" in shown["text"] and "make a" in shown["text"] and shown["ai"] == "claude_cli"
    assert shown["folder"] == os.path.normpath(env.root)                 # 그 기록에서 명령이 돈 폴더
    assert json.dumps(shown, ensure_ascii=False) not in json.dumps(env.lib.store.load_record(rid), ensure_ascii=False)
    with pytest.raises(rv.ReviewError):                                     # 비밀처럼 보이는 글은 받지 않는다
        env.lib.review_decide(rid, select, step["id"], {"reask": {
            "text": "토큰 ghp_" + "a" * 30, "ai": "codex_cli", "folder": "C:\\a", "seen": shown["seen"]}})
    with pytest.raises(rv.ReviewError):                                     # 다른 결정과 섞지 않는다
        env.lib.review_decide(rid, select, step["id"], {"keep": "accept", "reask": {
            "text": "x", "ai": "codex_cli", "folder": "C:\\a", "seen": shown["seen"]}})
    view = env.lib.review_decide(rid, select, step["id"], {"reask": {
        "text": "메일 앱에서 a에게 '안녕'을 전송해 주세요", "ai": "codex_cli", "folder": "C:\\일터", "edits": True,
        "seen": shown["seen"]}})
    after = next(s for s in view["steps"] if s["id"] == step["id"])
    assert not after["blocking"] and after["how"] == "reask" and after["decision"]["reask"]["ai"] == "codex_cli"
    env.decide_all(rid, select)
    built = env.lib.review_build(rid, select, "이름", env.store)
    tasks = [a for a in built["data"]["actions"].values() if a["type"] == "ai_task"]
    assert tasks == [dict(tasks[0], provider="codex_cli", prompt="메일 앱에서 a에게 '안녕'을 전송해 주세요",
                          working_dir="C:\\일터", allow_edits=True)]
    rows = built["conversion"]["actions"]
    assert any(r["chosen"] == "reask" and r["replay"] == replay.REASK for r in rows)


def test_그대로_재생할_수_있는_단계에는_다시_시키기가_없다():
    from tests.test_cu_promote import Env
    env = Env()
    rid, select = _reask_record(env)
    view = env.lib.review(rid, select)
    assert all("reask" not in s["options"] for s in view["steps"] if s.get("how") in ("window_relative", "key"))


def test_초안은_요청과_동작을_담고_비밀은_뺀다():
    ir = types.SimpleNamespace(provider="codex", turns={"t": {"request": "보고서를 전송해 줘"}},
                               events=[{"turn_id": "t", "cwd": "D:\\일"}])
    step = {"turn_id": "t", "value_source": "secret_like", "events": [
        {"cls": "action", "kind": "text.input", "text": "비번123", "description": "암호 칸에 입력"},
        {"cls": "action", "kind": "pointer.click", "target_name": "전송", "app": "Outlook"},
        {"cls": "context", "kind": "shell", "command": "curl -H 'Authorization: Bearer " + "x" * 30 + "'"},
        {"cls": "observation", "kind": "screenshot", "description": "화면 보기"},
    ]}
    got = reask.draft(step, ir)
    assert got["ai"] == "codex_cli" and got["folder"] == "D:\\일"
    assert "비번123" not in got["text"] and "Bearer" not in got["text"]
    assert "'전송' 누르기 (Outlook)" in got["text"] and "보고서를 전송해 줘" in got["text"]
    assert "화면 보기" not in got["text"]


def test_글의_달러_표시는_변수가_되지_않는다(tmp_path):
    spec = reask.step_spec({"text": "값 ${이름} 추가", "ai": "claude_cli", "folder": "C:\\a"})
    data = SimpleWorkflowCompiler(str(tmp_path)).compile("x", [spec])["data"]
    action = next(iter(data["actions"].values()))
    assert action["prompt"] == "값 ${}{이름} 추가"
    eng = MacroEngine()
    assert eng._expand_placeholders(action["prompt"]) == "값 ${이름} 추가"


# ------------------------------------------------------------------ 저장 형식
def test_저장_형식을_오간다(tmp_path):
    data = SimpleWorkflowCompiler(str(tmp_path)).compile("x", [
        {"do": "ai_task", "ai": "codex_cli", "prompt": "\"따옴표\"\n둘째 줄", "folder": "C:\\일", "edits": True,
         "into": "답", "timeout_seconds": 600}])["data"]
    text = w.render(data, str(tmp_path))
    assert 'ai_task "AI에게 작업 요청" "\\"따옴표\\"\\n둘째 줄" ai=codex dir="C:\\\\일" edits into="답" timeout=600s' in text
    back = sf.parse_script(text, str(tmp_path))
    assert w.runtime_difference(w.runtime_view(data), w.runtime_view(back)) is None
    read = sf.parse_script('version 2\ncycle "c":\n    ai_task "a" "글" ai=claude dir="C:\\\\x"\n', str(tmp_path))
    action = next(iter(read["actions"].values()))
    assert action["allow_edits"] is False and action["provider"] == "claude_cli"


@pytest.mark.parametrize("line", ['ai_task "a" "글" dir="C:\\\\x"', 'ai_task "a" "글" ai=gemini dir="C:\\\\x"',
                                  'ai_task "a" "글" ai=codex'])
def test_저장_형식의_빠진_칸은_거절한다(line, tmp_path):
    with pytest.raises(sf.ScriptParseError):
        sf.parse_script(f'version 2\ncycle "c":\n    {line}\n', str(tmp_path))


@pytest.mark.parametrize("step", [
    {"do": "ai_task", "ai": "gemini", "prompt": "x", "folder": "C:\\a"},
    {"do": "ai_task", "ai": "codex_cli", "prompt": "", "folder": "C:\\a"},
    {"do": "ai_task", "ai": "codex_cli", "prompt": "x", "folder": ""},
    {"do": "ai_task", "ai": "codex_cli", "prompt": "암호 ${비밀:회사}", "folder": "C:\\a"},
])
def test_간단_단계의_잘못된_칸은_거절한다(step, tmp_path):
    with pytest.raises(SimpleWorkflowCompileError):
        SimpleWorkflowCompiler(str(tmp_path)).compile("x", [step])


# ------------------------------------------------------------------ 엔진
class _Runner:
    def __init__(self, answer="다 했습니다\n둘째 줄", error=None, hang=False):
        self.calls, self.answer, self.error, self.hang = [], answer, error, hang
        self.cancelled = threading.Event()

    def __call__(self, provider, folder, text, allow_edits, timeout):
        self.calls.append((provider, folder, text, allow_edits, timeout))
        run = types.SimpleNamespace(done=threading.Event(), answer=self.answer, error=self.error,
                                    cancel=lambda: (self.cancelled.set(), run.done.set()))
        if not self.hang:
            run.done.set()
        return run


def _engine(tmp_path, runner, answer="전송", human=True):
    eng = MacroEngine()
    eng.is_running = True
    eng.failures, eng.asked = [], []
    eng._record_failure = lambda kind, message, **k: eng.failures.append((kind, message))
    eng._log_and_notify = lambda *a, **k: None
    eng.update_status = None
    eng.ai_task_runner = runner
    eng.cli_judgment_available = lambda name: True
    eng.cli_judgment_callbacks = {"claude_cli": lambda p: None, "codex_cli": lambda p: None}
    eng.human_judgment_callback = (lambda p: None) if human else None

    def judged(cond, timeout=0.0, *, internal_output=None):
        eng.asked.append((cond, internal_output))
        return {"status": "decided", "value": answer} if answer else None
    eng._request_judgment = judged
    return eng


def _action(tmp_path, **extra):
    return {"type": "ai_task", "name": "다시", "provider": "codex_cli", "prompt": "할 일 ${값}",
            "working_dir": str(tmp_path), "output_var": "답", **extra}


def test_보내기_전에_매번_사람에게_글을_보이고_묻는다(tmp_path):
    runner = _Runner()
    eng = _engine(tmp_path, runner)
    eng.variables["값"] = "가나"
    for _ in range(2):
        eng._run_ai_task(_action(tmp_path))
    assert len(eng.asked) == 2 and len(runner.calls) == 2
    cond, output = eng.asked[0]
    assert "할 일 가나" in cond["agent_prompt"] and cond["agent_executors"] == ["human"]
    assert cond["remote_exclude"] == ["전송"] and output["options"] == ["전송", "정지"]
    assert runner.calls[0] == ("codex_cli", str(tmp_path), "할 일 가나", False, 1800.0)
    assert eng.variables["답"] == "다 했습니다\n둘째 줄" and not eng.failures
    assert eng._ai_steered["what"] == "다시"         # 뒤의 되돌릴 수 없는 액션은 사람이 확인한다


@pytest.mark.parametrize("answer, kind", [("정지", "ai_task_declined"), (None, None)])
def test_보내지_않기로_하면_보내지_않고_멈춘다(tmp_path, answer, kind):
    runner = _Runner()
    eng = _engine(tmp_path, runner, answer=answer)
    with pytest.raises(MacroTriggerException):
        eng._run_ai_task(_action(tmp_path))
    assert not runner.calls and not eng.is_running
    assert [f[0] for f in eng.failures] == ([kind] if kind else [])


@pytest.mark.parametrize("change, kind", [
    ({"human": False}, "ai_task_no_human"),
    ({"prompt": "암호 ${비밀:회사}"}, "ai_task_secret"),
    ({"working_dir": "Z:\\없는\\폴더"}, "ai_task_folder"),
    ({"provider": "local_ai"}, "ai_task_setting"),
    ({"runner": None}, "ai_task_unavailable"),
])
def test_보낼_수_없으면_묻지도_않고_멈춘다(tmp_path, change, kind):
    runner = _Runner()
    eng = _engine(tmp_path, runner, human=change.pop("human", True))
    if "runner" in change:
        eng.ai_task_runner = change.pop("runner")
    with pytest.raises(MacroTriggerException):
        eng._run_ai_task(_action(tmp_path, **change))
    assert not runner.calls and not eng.asked and eng.failures[0][0] == kind


def test_AI가_실패하면_매크로를_멈춘다(tmp_path):
    runner = _Runner(answer=None, error=hj.JudgeError("provider_error", "로그인 안 됨"))
    eng = _engine(tmp_path, runner)
    with pytest.raises(MacroTriggerException):
        eng._run_ai_task(_action(tmp_path))
    assert eng.failures[0][0] == "ai_task_failed" and "답" not in eng.variables


def test_정지하면_돌던_AI를_끝내고_실패로_남기지_않는다(tmp_path):
    runner = _Runner(hang=True)
    eng = _engine(tmp_path, runner)
    threading.Timer(0.3, lambda: setattr(eng, "is_running", False)).start()
    eng._run_ai_task(_action(tmp_path))
    assert runner.cancelled.is_set() and not eng.failures


def test_상한에_닿으면_보내지_않는다(tmp_path):
    runner = _Runner()
    eng = _engine(tmp_path, runner)
    eng._ai_call_allowed = lambda: False
    with pytest.raises(MacroTriggerException):
        eng._run_ai_task(_action(tmp_path))
    assert not runner.calls and eng.failures[0][0] == "ai_task_cap"


def test_리허설은_보내지_않는다(tmp_path):
    runner = _Runner()
    eng = _engine(tmp_path, runner)
    eng.dry_run = True
    text = eng._describe_action_for_dry_run(_action(tmp_path))
    assert "전송하지 않습니다" in text and "Codex" in text
    eng._execute_single_action(_action(tmp_path))
    assert not runner.calls and not eng.asked


def test_실제_엔진에서_사람이_보내기를_눌러야_간다(tmp_path):
    from backend.judgment_desk import HumanJudgmentDesk
    from tests.test_typed_judgment import _macro, _wait
    work = tmp_path / "macro"
    work.mkdir()
    _data, path = _macro([{"do": "ai_task", "ai": "claude_cli", "prompt": "정리해 줘", "folder": str(tmp_path)}], str(work))
    runner = _Runner()
    eng = MacroEngine()
    eng.update_status = lambda m: None
    eng.ai_task_runner = runner
    eng.cli_judgment_available = lambda name: True
    eng.cli_judgment_callbacks = {"claude_cli": lambda p: None}
    desk = HumanJudgmentDesk()
    eng.human_judgment_callback = desk.publisher(eng, source="시험")
    assert eng.load_from_file(path)
    eng.start_macro()
    asked = _wait(desk.pending, 20)
    assert not runner.calls and "정리해 줘" in json.dumps(asked, ensure_ascii=False)
    desk.answer(asked["request_id"], value="전송")
    _wait(lambda: not eng.is_running, 20)
    assert [c[2] for c in runner.calls] == ["정리해 줘"]


# ------------------------------------------------------------------ 창 없는 AI
def _judge(monkeypatch, enabled=True):
    monkeypatch.setattr(hj, "find_executable", lambda *a: "ai.exe")
    judge = hj.HeadlessJudge(lambda: {"claude_cli": {"enabled": enabled}, "codex_cli": {"enabled": enabled}})
    monkeypatch.setattr(judge, "_cached_status", lambda p: {"installed": True, "logged_in": True})
    return judge


@pytest.mark.parametrize("provider, out, want", [
    ("claude_cli", json.dumps({"type": "result", "result": "종료했습니다", "is_error": False}), "종료했습니다"),
    ("codex_cli", "종료했습니다\n", "종료했습니다"),
])
def test_새_대화로_그_폴더에서_글을_입력으로_넘긴다(monkeypatch, tmp_path, provider, out, want):
    from backend import outbound_log
    judge = _judge(monkeypatch)
    seen, logged = {}, []
    monkeypatch.setattr(outbound_log, "record", lambda who, what, **k: logged.append(what))

    def run(job, cmd, data, cwd, timeout):
        seen.update(cmd=cmd, data=data, cwd=cwd, timeout=timeout)
        return 0, out.encode("utf-8"), b""
    monkeypatch.setattr(hj, "_run", run)
    task = judge.start_task(provider, str(tmp_path), "새 일 & 해줘", True, 60)
    assert task.done.wait(5) and task.error is None and task.answer == want
    assert seen["cwd"] == str(tmp_path) and seen["data"] == "새 일 & 해줘".encode("utf-8") and seen["timeout"] == 60
    assert "--continue" not in seen["cmd"] and "resume" not in seen["cmd"], "지난 대화를 이으면 안 된다"
    assert "새 일" not in " ".join(seen["cmd"]) and logged and "작업 요청" in logged[0]


def test_켜_두지_않은_AI에게는_일을_보내지_않는다(monkeypatch, tmp_path):
    judge = _judge(monkeypatch, enabled=False)
    monkeypatch.setattr(hj, "_run", lambda *a: pytest.fail("전송했다"))
    task = judge.start_task("codex_cli", str(tmp_path), "글")
    assert task.done.wait(5) and isinstance(task.error, hj.JudgeError)


def test_일_시키기의_권한은_이어가기와_같다():
    for provider in hj.TASK_PROVIDERS:
        for edits in (False, True):
            cont, task = hj.continue_args(provider, edits), hj.task_args(provider, edits)
            assert [a for a in cont if a not in ("--continue", "resume", "--last")] == task


# ------------------------------------------------------------------ 목록에서 고치기
def test_앱에서_글_폴더_AI를_고치고_비밀은_거절한다(monkeypatch):
    from tests.test_edit_keeps_action_valid import _srv
    srv = _srv()
    monkeypatch.setattr(srv, "broadcast_status", lambda *a, **k: None)
    monkeypatch.setattr(srv, "broadcast_state_update", lambda *a, **k: None)
    monkeypatch.setattr(srv, "save_snapshot", lambda *a, **k: None, raising=False)
    srv.engine.actions = {"a1": {"type": "ai_task", "name": "다시", "provider": "claude_cli", "prompt": "글",
                                 "working_dir": "C:\\a", "allow_edits": False}}
    res = srv.edit_action(srv.ActionEditRequest(action_id="a1", provider="codex_cli", prompt="새 글",
                                                working_dir="D:\\b", allow_edits=True, output_var="답"))
    assert res["status"] == "updated"
    assert srv.engine.actions["a1"] == dict(srv.engine.actions["a1"], provider="codex_cli", prompt="새 글",
                                            working_dir="D:\\b", allow_edits=True, output_var="답")
    assert srv.engine.variables.get("답") == ""
    for bad in ({"prompt": "암호 ${비밀:회사}"}, {"provider": "local_ai"}, {"working_dir": "  "}):
        res = srv.edit_action(srv.ActionEditRequest(action_id="a1", **bad))
        assert res["status"] == "error", bad
    assert srv.engine.actions["a1"]["prompt"] == "새 글"


def test_폴더_이름_속_빈칸을_줄이지_않는다():
    got = reask.clean({"text": "x", "ai": "codex_cli", "folder": " C:\\내  폴더 ", "seen": "s"}, "s")
    assert got["folder"] == "C:\\내  폴더"
