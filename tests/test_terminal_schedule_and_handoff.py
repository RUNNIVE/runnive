# SPDX-FileCopyrightText: 2026 ORNel
# SPDX-License-Identifier: GPL-3.0-only
"""⏰ 창 없이 보내는 예약, AI끼리 넘기기, 저장된 판단 한꺼번에 바꾸기, 더블클릭 재생(2026-11-03).

  - 창에 붙여넣기는 화면이 잠기면 못 보낸다. 터미널로 보내면 잠겨 있어도 되고 키보드를 안 쓴다
  - 사람이 없는 동안 도는 일이라 권한을 좁혀 돌린다(넓히는 인자는 test_promises_hold가 막는다)
  - '사람에게만' 묻는 판단은 한꺼번에 바꿀 때도 AI 회사로 넘기지 않는다
"""
import json
import os
import tempfile
import threading
import time
import types

import pytest

import macro_core
import script_format
from backend import headless_judge as hj
from backend import prompt_scheduler as ps
from backend.simple_workflows import SimpleWorkflowCompiler
from macro_core import MacroEngine
from tests.test_ai_replay_followups import CAL, _convert, _dialog_click

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
BASE = {"name": "밤 일", "kind": "prompt", "time": "00:03", "repeat": "daily", "text": "이어서 해줘"}


def _store():
    return ps.PromptScheduleStore(os.path.join(tempfile.mkdtemp(prefix="ornel_t_"), "s.json"))


def _wait(scheduler, seconds=5):
    end = time.time() + seconds
    while scheduler.running_ids() and time.time() < end:
        time.sleep(0.01)
    time.sleep(0.02)
    assert not scheduler.running_ids()


# ------------------------------------------------------------------ 1. 예약 저장
def test_터미널_예약은_창이_없어도_되고_폴더가_필요하다(tmp_path):
    store = _store()
    made = store.create(dict(BASE, via="codex_cli", folder=str(tmp_path)))
    assert made["via"] == "codex_cli" and made["folder"] == str(tmp_path)
    with pytest.raises(ps.PromptScheduleError) as caught:
        store.create(dict(BASE, via="codex_cli"))
    assert caught.value.code == "folder_required"
    with pytest.raises(ps.PromptScheduleError) as caught:
        store.create(dict(BASE, via="codex_cli", folder=str(tmp_path / "없음")))
    assert caught.value.code == "folder_missing"


def test_한도_켜기는_폴더가_없어도_된다():
    assert _store().create(dict(BASE, kind="prime", via="claude_cli"))["folder"] == ""


def test_창으로_보내는_예약은_여전히_창이_필요하다():
    with pytest.raises(ps.PromptScheduleError) as caught:
        _store().create(dict(BASE))
    assert caught.value.code == "window_required"
    with pytest.raises(ps.PromptScheduleError) as caught:
        _store().create(dict(BASE, via="local_ai", window_title="x"))
    assert caught.value.code == "invalid_via"


# ------------------------------------------------------------------ 2. 예약 보내기
def _scheduler(sender, busy="매크로 실행 중"):
    store = _store()
    windows = []
    scheduler = ps.PromptScheduler(store, sender=lambda **k: windows.append(k) or {"sent": True},
                                   busy_callback=lambda: busy, terminal_sender=sender)
    scheduler._set_awake = lambda on: scheduler.__dict__.setdefault("awake", []).append(on)
    schedule = store.create(dict(BASE, kind="prime", via="codex_cli"))
    return scheduler, store, schedule, windows


def test_터미널_예약은_매크로가_돌아도_보내고_결과를_남긴다():
    scheduler, store, schedule, windows = _scheduler(lambda s, job: "다 했습니다")
    assert scheduler.fire(schedule)["result"] == "running"
    _wait(scheduler)
    saved = store.list()[0]
    assert saved["last_result"] == "sent" and saved["last_detail"] == "다 했습니다"
    assert windows == [], "터미널 예약이 창으로 나갔다"
    assert scheduler.awake == [True, False], "실행되는 동안 PC가 잠들면 안 된다"


def test_창_예약은_바쁘면_여전히_건너뛴다():
    store = _store()
    scheduler = ps.PromptScheduler(store, sender=lambda **k: pytest.fail("쳤다"), busy_callback=lambda: "바쁨")
    assert scheduler.fire(store.create(dict(BASE, window_title="x")))["result"] == "skipped_busy"


def test_터미널_예약이_실패하면_이유를_남긴다():
    def sender(schedule, job):
        raise hj.JudgeError("provider_error", "로그인이 필요합니다")
    scheduler, store, schedule, _ = _scheduler(sender)
    scheduler.fire(schedule)
    _wait(scheduler)
    saved = store.list()[0]
    assert saved["last_result"] == "failed" and "로그인" in saved["last_detail"]


def _blocking():
    started, release = threading.Event(), threading.Event()

    def sender(schedule, job):
        started.set()
        while not (release.is_set() or job.cancelled.is_set()):
            time.sleep(0.01)
        if job.cancelled.is_set():
            raise hj.JudgeError("provider_error", "판단이 취소되었습니다.")
        return "끝"
    return sender, started, release


def test_같은_예약이_돌고_있으면_겹쳐_보내지_않는다():
    sender, started, release = _blocking()
    scheduler, _, schedule, _ = _scheduler(sender)
    scheduler.fire(schedule)
    started.wait(3)
    assert scheduler.fire(schedule)["result"] == "skipped_running"
    release.set()
    _wait(scheduler)


def test_멈추면_멈췄다고_남긴다():
    sender, started, _ = _blocking()
    scheduler, store, schedule, _ = _scheduler(sender)
    scheduler.fire(schedule)
    started.wait(3)
    assert scheduler.cancel(schedule["id"]) is True
    _wait(scheduler)
    saved = store.list()[0]
    assert saved["last_result"] == "cancelled"
    assert "판단" not in saved["last_detail"]
    assert scheduler.cancel(schedule["id"]) is False


def test_앱이_닫히면_돌던_일도_끝낸다():
    sender, started, _ = _blocking()
    scheduler, _, schedule, _ = _scheduler(sender)
    scheduler.fire(schedule)
    started.wait(3)
    scheduler.stop()
    _wait(scheduler)


def test_터미널_길이_없으면_실패로_남긴다():
    store = _store()
    scheduler = ps.PromptScheduler(store, sender=lambda **k: {"sent": True})
    assert scheduler.fire(store.create(dict(BASE, kind="prime", via="codex_cli")))["result"] == "failed"


# ------------------------------------------------------------------ 3. 이어서 일 시키기
def _judge(monkeypatch, enabled=True):
    monkeypatch.setattr(hj, "find_executable", lambda *a: "ai.exe")
    judge = hj.HeadlessJudge(lambda: {"claude_cli": {"enabled": enabled}, "codex_cli": {"enabled": enabled}})
    monkeypatch.setattr(judge, "_cached_status", lambda p: {"installed": True, "logged_in": True})
    return judge


def test_켜_두지_않은_AI에게는_보내지_않는다(monkeypatch, tmp_path):
    judge = _judge(monkeypatch, enabled=False)
    monkeypatch.setattr(hj, "_run", lambda *a: pytest.fail("전송했다"))
    with pytest.raises(hj.JudgeError):
        judge.continue_work("codex_cli", str(tmp_path), "글")


def test_폴더가_사라졌으면_보내지_않는다(monkeypatch, tmp_path):
    judge = _judge(monkeypatch)
    monkeypatch.setattr(hj, "_run", lambda *a: pytest.fail("전송했다"))
    with pytest.raises(hj.JudgeError):
        judge.continue_work("codex_cli", str(tmp_path / "없음"), "글")


@pytest.mark.parametrize("provider, out, want", [
    ("claude_cli", json.dumps({"type": "result", "result": "종료했습니다", "is_error": False}), "종료했습니다"),
    ("codex_cli", "종료했습니다\n", "종료했습니다"),
])
def test_그_폴더에서_글을_입력으로_넘기고_기록을_남긴다(monkeypatch, tmp_path, provider, out, want):
    from backend import outbound_log
    judge = _judge(monkeypatch)
    seen, logged = {}, []
    monkeypatch.setattr(outbound_log, "record", lambda who, what, **k: logged.append(who))

    def run(job, cmd, data, cwd, timeout):
        seen.update(cmd=cmd, data=data, cwd=cwd)
        return 0, out.encode("utf-8"), b""
    monkeypatch.setattr(hj, "_run", run)
    assert judge.continue_work(provider, str(tmp_path), "이어서 & 해줘") == want
    assert seen["cwd"] == str(tmp_path) and seen["data"] == "이어서 & 해줘".encode("utf-8")
    assert "이어서" not in " ".join(seen["cmd"]), "글이 명령줄로 갔다"
    assert logged and "AI 회사" in logged[0]


def test_Claude_한도는_한도라고_알린다(monkeypatch, tmp_path):
    judge = _judge(monkeypatch)
    body = json.dumps({"is_error": True, "result": "usage limit reached"}).encode("utf-8")
    monkeypatch.setattr(hj, "_run", lambda *a: (1, body, b""))
    with pytest.raises(hj.QuotaError):
        judge.continue_work("claude_cli", str(tmp_path), "글")


def test_Codex의_질문을_오류로_읽지_않는다(monkeypatch, tmp_path):
    judge = _judge(monkeypatch)
    monkeypatch.setattr(hj, "_run", lambda *a: (1, b"", "user\nquota login\nERROR: boom\n".encode("utf-8")))
    with pytest.raises(hj.JudgeError) as caught:
        judge.continue_work("codex_cli", str(tmp_path), "quota login")
    assert not isinstance(caught.value, hj.QuotaError) and "boom" in caught.value.message


def test_한도_켜기는_도구를_끈_길로_간다(monkeypatch):
    judge = _judge(monkeypatch)
    judge.json_askers = dict(judge.json_askers)
    seen = {}

    def asker(exe, prompt, schema, png, workdir, timeout, job, model=""):
        seen.update(prompt=prompt, png=png)
        return {"reply": "안녕"}
    judge.json_askers["claude_cli"] = asker
    monkeypatch.setattr(judge, "available", lambda p: True)
    judge.prime("claude_cli", "안녕")
    assert seen == {"prompt": "안녕", "png": None}


# ------------------------------------------------------------------ 4. AI끼리 넘기기
def test_앞_AI가_실패하면_다음_AI가_답한다():
    from tests.test_ai_safety_gaps import _judge_engine
    engine, cond = _judge_engine(["claude_cli", "codex_cli", "human"])
    asked = []

    def ai(name, answer):
        def publish(payload):
            if payload:
                asked.append(name)
                if answer is None:
                    engine.receive_agent_decision(payload["checkpoint_id"], None, "한도", status="provider_error", executor=name)
                else:
                    engine.receive_agent_decision(payload["checkpoint_id"], answer, "", executor=name)
        return publish
    engine.cli_judgment_callbacks = {"claude_cli": ai("claude_cli", None), "codex_cli": ai("codex_cli", True)}
    engine.cli_judgment_available = lambda name: True
    engine.human_judgment_callback = lambda p: pytest.fail("사용자에게 질문했다") if p else None
    result = engine._request_judgment(cond)
    assert result["value"] is True and result["executor"] == "codex_cli" and asked == ["claude_cli", "codex_cli"]


def test_넘기기_순서가_메뉴에_있다():
    html = open(os.path.join(ROOT, "frontend", "index.html"), encoding="utf-8").read()
    assert 'value="claude_cli,codex_cli,human"' in html and 'value="codex_cli,claude_cli,human"' in html


# ------------------------------------------------------------------ 5. 한꺼번에 바꾸기
@pytest.fixture
def server_conditions(monkeypatch):
    from backend import server
    conds = [
        {"name": "기본", "cond_type": "agent"},
        {"name": "AI만", "cond_type": "agent", "agent_executors": ["connected_agent"]},
        {"name": "사용자만", "cond_type": "agent", "agent_executors": ["human"]},
        {"name": "이미", "cond_type": "agent", "agent_executors": ["codex_cli", "human"]},
        {"name": "이미지", "cond_type": "image"},
    ]
    snaps = []
    monkeypatch.setattr(server, "engine", types.SimpleNamespace(conditions=conds))
    monkeypatch.setattr(server, "_not_desktop_window", lambda request: None)
    monkeypatch.setattr(server, "save_snapshot", lambda: snaps.append(1))
    monkeypatch.setattr(server, "broadcast_status", lambda *a, **k: None)
    monkeypatch.setattr(server, "broadcast_state_update", lambda *a, **k: None)
    return server, conds, snaps


def test_AI_판단을_한꺼번에_바꾸되_사람만은_그대로_둔다(server_conditions):
    server, conds, snaps = server_conditions
    res = server.set_all_agent_executors(server.ConditionExecutorsRequest(executors=["codex_cli", "human"]), None)
    assert res == {"status": "updated", "changed": 2, "human_only": 1}
    assert conds[0]["agent_executors"] == ["codex_cli", "human"] and conds[1]["agent_executors"] == ["codex_cli", "human"]
    assert conds[2]["agent_executors"] == ["human"]
    assert "agent_executors" not in conds[4]
    assert snaps == [1], "되돌릴 수 있어야 한다"


def test_바꿀_것이_없으면_되돌리기를_쌓지_않는다(server_conditions):
    server, conds, snaps = server_conditions
    del conds[:2]
    res = server.set_all_agent_executors(server.ConditionExecutorsRequest(executors=["codex_cli", "human"]), None)
    assert res["changed"] == 0 and snaps == []


@pytest.mark.parametrize("executors", [["human"], ["없는것"], []])
def test_잘못된_목록은_받지_않는다(server_conditions, executors):
    server, conds, snaps = server_conditions
    res = server.set_all_agent_executors(server.ConditionExecutorsRequest(executors=executors), None)
    assert res["status"] == "error" and snaps == [] and "agent_executors" not in conds[0]


def test_앱_화면에서만_바꾼다(monkeypatch, server_conditions):
    server, conds, _ = server_conditions
    monkeypatch.setattr(server, "_not_desktop_window", lambda request: {"status": "blocked"})
    res = server.set_all_agent_executors(server.ConditionExecutorsRequest(executors=["codex_cli"]), None)
    assert res == {"status": "blocked"} and "agent_executors" not in conds[0]


# ------------------------------------------------------------------ 6. 더블클릭
def _click(action, bound=None):
    engine = MacroEngine(update_status_callback=lambda m: None)
    engine.is_running = True
    engine.use_antiban = False
    engine._sleep_with_check = lambda *a, **k: None
    engine._guard_bound_input = lambda *a, **k: None
    calls = []
    saved = macro_core.pyautogui
    macro_core.pyautogui = types.SimpleNamespace(
        click=lambda **k: calls.append(("click", k)), doubleClick=lambda **k: calls.append(("double", k)))
    try:
        engine._execute_single_action(dict(action, name="누르기"))
    finally:
        macro_core.pyautogui = saved
    return calls


def test_더블클릭은_두_번_누름으로_돈다():
    assert _click({"type": "single", "coords": [[5, 6]], "double": True}) == [("double", {"x": 5, "y": 6})]


@pytest.mark.parametrize("action", [
    {"type": "single", "coords": [[5, 6]]},
    {"type": "single", "coords": [[5, 6]], "double": "true"},
])
def test_보통_클릭은_그대로다(action):
    assert _click(action)[0][0] == "click"


def _parsed_actions(src):
    warnings = []
    data = script_format.parse_script(src, assets_dir=None, warnings=warnings)
    return data, data["actions"], warnings


def test_더블클릭이_저장했다_열어도_남는다():
    first, actions, warnings = _parsed_actions('cycle "c":\n    click "둘" at (1, 2) double\n    click "하나" at (3, 4)\n')
    assert actions["script_action_1"].get("double") is True and "double" not in actions["script_action_2"]
    assert not warnings, warnings
    for version in (1, 2):
        text = script_format.generate_script(first, assets_dir=None, version=version)
        _, again, _ = _parsed_actions(text)
        assert again["script_action_1"].get("double") is True, version
        assert "double" not in again["script_action_2"], version


def test_우클릭에_double을_적으면_더블클릭이_되지_않는다():
    _, actions, warnings = _parsed_actions('cycle "c":\n    right_click "x" at (1, 2) double\n')
    assert "double" not in actions["script_action_1"]
    assert any("double" in str(w) for w in warnings)


def test_대화_상자의_더블클릭을_그대로_옮긴다():
    result = _convert([dict(_dialog_click(), count=2)], {"d1": {"dialog_title": "저장"}}, CAL)
    assert result["steps"][0]["steps"][0]["double"] is True


def test_세_번_누르기는_변환_불가다():
    row = _convert([dict(_dialog_click(), count=3)], {"d1": {"dialog_title": "저장"}}, CAL)["actions"][0]
    assert row["status"] == "unresolved" or "3번" in row["reason"]


def test_간단_단계가_더블클릭을_받는다():
    ok = SimpleWorkflowCompiler(tempfile.mkdtemp()).compile("x", [{"do": "click", "at": [1, 2], "double": True}],
                                                            inputs={}, metadata={})
    assert '"double": true' in json.dumps(ok, ensure_ascii=False, default=str)


# ------------------------------------------------------------------ 7. 2026-11-03 두 번째: 기다렸다 다시·파일 고치기·닫기
def test_파일_고치기는_켜야만_저장된다(tmp_path):
    store = _store()
    assert store.create(dict(BASE, via="codex_cli", folder=str(tmp_path)))["allow_edits"] is False
    assert store.create(dict(BASE, via="codex_cli", folder=str(tmp_path), allow_edits=True))["allow_edits"] is True
    assert store.create(dict(BASE, kind="prime", via="codex_cli", allow_edits=True))["allow_edits"] is False
    assert store.create(dict(BASE, window_title="x", allow_edits=True))["allow_edits"] is False


@pytest.mark.parametrize("allow", [False, True])
def test_파일_고치기_설정이_명령까지_간다(monkeypatch, tmp_path, allow):
    judge = _judge(monkeypatch)
    seen = {}
    monkeypatch.setattr(hj, "_run", lambda job, cmd, *a: seen.setdefault("cmd", cmd) and (0, b"ok", b""))
    judge.continue_work("codex_cli", str(tmp_path), "글", allow_edits=allow)
    assert ('sandbox_mode="workspace-write"' if allow else 'sandbox_mode="read-only"') in seen["cmd"]


def test_서버가_예약의_파일_고치기를_넘긴다(monkeypatch):
    from backend import server
    seen = {}
    fake = types.SimpleNamespace(continue_work=lambda *a, **k: seen.update(k) or "끝")
    monkeypatch.setattr(server, "_headless_judge", lambda: fake)
    server._send_schedule_by_terminal({"via": "codex_cli", "kind": "prompt", "folder": "f", "text": "t", "allow_edits": True}, None)
    assert seen["allow_edits"] is True
    server._send_schedule_by_terminal({"via": "codex_cli", "kind": "prompt", "folder": "f", "text": "t", "allow_edits": "yes"}, None)
    assert seen["allow_edits"] is False, "true가 아닌 값은 허용으로 보지 않는다"


def test_한도에_걸리면_기다렸다_다시_보낸다(monkeypatch):
    calls = []

    def sender(schedule, job):
        calls.append(1)
        if len(calls) < 3:
            raise hj.QuotaError("codex_cli", "한도")
        return "끝"
    scheduler, store, schedule, _ = _scheduler(sender)
    monkeypatch.setattr(ps, "QUOTA_RETRY_EVERY", 0.01)
    notes = []
    real_note = store.note_result
    store.note_result = lambda *a, **k: notes.append(a[1]) or real_note(*a, **k)
    scheduler.fire(schedule)
    _wait(scheduler)
    assert len(calls) == 3 and notes.count("waiting") == 2 and store.list()[0]["last_result"] == "sent"


def test_한도가_계속이면_네_번까지만_기다린다(monkeypatch):
    calls = []

    def sender(schedule, job):
        calls.append(1)
        raise hj.QuotaError("codex_cli", "한도")
    scheduler, store, schedule, _ = _scheduler(sender)
    monkeypatch.setattr(ps, "QUOTA_RETRY_EVERY", 0.01)
    scheduler.fire(schedule)
    _wait(scheduler)
    assert len(calls) == ps.QUOTA_RETRY_ROUNDS + 1 and store.list()[0]["last_result"] == "failed"


def test_한도_아닌_실패는_다시_보내지_않는다():
    calls = []

    def sender(schedule, job):
        calls.append(1)
        raise hj.JudgeError("provider_error", "로그인")
    scheduler, store, schedule, _ = _scheduler(sender)
    scheduler.fire(schedule)
    _wait(scheduler)
    assert calls == [1]


def test_풀리는_시각을_알면_그때까지_기다린다():
    now = 1000.0
    assert ps._quota_wait_seconds(hj.QuotaError("x", "m", reset_at=now + 600), 0, now) == 600 + ps.QUOTA_RETRY_SLACK
    assert ps._quota_wait_seconds(hj.QuotaError("x", "m", reset_at=now + 9 * 3600), 0, now) is None
    assert ps._quota_wait_seconds(hj.QuotaError("x", "m"), ps.QUOTA_RETRY_ROUNDS, now) is None
    assert ps._quota_wait_seconds(ValueError("x"), 0, now) is None


def test_기다리는_중에_멈추면_멈췄다고_남긴다(monkeypatch):
    calls = []

    def sender(schedule, job):
        calls.append(1)
        raise hj.QuotaError("codex_cli", "한도")
    scheduler, store, schedule, _ = _scheduler(sender)
    monkeypatch.setattr(ps, "QUOTA_RETRY_EVERY", 30)
    scheduler.fire(schedule)
    end = time.time() + 3
    while store.list()[0]["last_result"] != "waiting" and time.time() < end:
        time.sleep(0.01)
    scheduler.cancel(schedule["id"])
    _wait(scheduler)
    assert store.list()[0]["last_result"] == "cancelled"
    assert store.list()[0]["last_detail"] == "한도를 기다리다 정지했습니다."
    assert calls == [1], "정지한 뒤에 AI에게 다시 전송했다"


def test_닫을_때_도는_AI_일을_알린다(monkeypatch):
    from backend import server
    monkeypatch.setattr(server, "engine", types.SimpleNamespace(is_dirty=lambda: False))
    monkeypatch.setattr(server, "pending_prompt_schedules", lambda now=None: [])
    monkeypatch.setattr(server, "_any_macro_running", lambda: False)
    monkeypatch.setattr(server.prompt_scheduler, "running_ids", lambda: ["a"])
    title, body = server.closing_notice()
    assert "AI 작업" in title and "정지합니다" in body
    assert server.closing_state()["ai_running"] == 1
    monkeypatch.setattr(server.prompt_scheduler, "running_ids", lambda: [])
    assert server.closing_notice() is None


def test_검토_화면에서_AI끼리_넘긴다():
    from tests.test_ai_replay_followups import JUDGE, _flat, _ir, _key, NOTE
    from backend import trace_conversion as tc
    from backend.computer_use import review
    judge = dict(JUDGE, ask="claude_cli,codex_cli")
    assert review.clean_decision(None, {"judge": judge})["judge"]["ask"] == "claude_cli,codex_cli"
    steps = _flat(tc.convert(_ir([_key("k1", "1", "c1", NOTE)]), decisions={"k1": {"judge": judge}})["steps"])
    assert next(s for s in steps if s["do"] == "agent_decision")["ask"] == ["claude_cli", "codex_cli", "human"]
    with pytest.raises(review.ReviewError):
        review.clean_decision(None, {"judge": dict(JUDGE, ask="claude_cli,human")})


# ------------------------------------------------------------------ 8. 2026-11-04 독립 검토에서 나온 것
def test_Claude_결과_앞뒤에_다른_줄이_있어도_결과를_찾는다():
    out = ("업데이트가 있습니다\n" + json.dumps({"type": "result", "result": "다 했습니다", "is_error": False})).encode("utf-8")
    assert hj._claude_work_answer(0, out, b"") == "다 했습니다"


@pytest.mark.parametrize("provider, out", [
    ("claude_cli", json.dumps({"type": "result", "result": "", "is_error": False})),
    ("codex_cli", ""),
])
def test_답_없이_끝나면_그렇게_적는다(provider, out):
    data = out.encode("utf-8")
    answer = hj._claude_work_answer(0, data, b"") if provider == "claude_cli" else hj._codex_work_answer(0, data, b"", "q")
    assert answer == hj.NO_LAST_ANSWER


def test_예약이_한도에_걸리면_판단도_그_AI를_쉰다(monkeypatch, tmp_path):
    judge = _judge(monkeypatch)
    body = json.dumps({"type": "result", "is_error": True, "result": "usage limit reached"}).encode("utf-8")
    monkeypatch.setattr(hj, "_run", lambda *a: (1, body, b""))
    with pytest.raises(hj.QuotaError):
        judge.continue_work("claude_cli", str(tmp_path), "글")
    assert judge.limited_until("claude_cli")


def test_결과를_적은_뒤에야_도는_중에서_뺀다():
    scheduler, store, schedule, _ = _scheduler(lambda s, job: "끝")
    order = []
    real_note = store.note_result
    store.note_result = lambda sid, state, detail="", **k: (order.append((state, sid in scheduler.running_ids())),
                                                            real_note(sid, state, detail, **k))
    scheduler.fire(schedule)
    _wait(scheduler)
    assert order[-1] == ("sent", True), "옛 결과가 새로 시작한 차례를 덮을 수 있다"


def test_멀리_풀리는_한도는_다시_묻지_않고_지난_한도는_곧_다시():
    now = 1000.0
    assert ps._quota_wait_seconds(hj.QuotaError("x", "m", reset_at=now + 3 * 86400), 0, now) is None
    assert ps._quota_wait_seconds(hj.QuotaError("x", "m", reset_at=now - 30), 0, now) == ps.QUOTA_RETRY_SLACK


def test_배경_입력_시험도_더블클릭은_더블클릭이다():
    src = open(os.path.join(ROOT, "backend", "server.py"), encoding="utf-8").read()
    assert 'if atype == "single" and action.get("double") is True:\n                window_utils.send_background_double_click(hwnd, cx, cy)' in src.replace("\r\n", "\n")


def test_목록에_더블클릭이라고_보인다():
    src = open(os.path.join(ROOT, "frontend", "main.js"), encoding="utf-8").read()
    assert "typeLabel = action.double === true ? '더블클릭' : '좌클릭';" in src


def test_그_프로그램이_띄운_대화_상자가_있으면_창만_찍지_않는다(monkeypatch):
    import window_utils
    from backend import notifier
    monkeypatch.setattr(window_utils, "process_name_of_window", lambda h: "app.exe")
    monkeypatch.setattr(window_utils, "program_popups_over", lambda h: [(0, 0, 10, 10)])
    monkeypatch.setattr(window_utils, "grab_window_image", lambda h: pytest.fail("대화 상자를 제외하고 창만 캡처했다"))
    assert notifier._window_only_image({}, 7) is None


def test_AI가_읽는_문법_안내에_더블클릭이_있다():
    doc = open(os.path.join(ROOT, "SCRIPT_FORMAT.md"), encoding="utf-8").read()
    assert '`click "이름" at (x, y) [double]`' in doc


def test_시작_화면_캐시도_데이터_폴더_지정을_따른다(monkeypatch, tmp_path):
    import splash
    asset = tmp_path / "a.png"
    asset.write_bytes(b"x")
    monkeypatch.setenv("ORNEL_DATA_DIR", str(tmp_path / "data"))
    assert splash.frame_cache_dir(str(asset), 100).startswith(str(tmp_path / "data"))


def test_오래된_Claude_Code가_묶는_옵션을_모르면_업데이트를_안내한다():
    """--restricted를 모르는 예전 Claude Code - 묶지 못한 채 돌지 않고, 까닭을 알아들을 말로 알린다(r27)."""
    with pytest.raises(hj.JudgeError) as info:
        hj._claude_work_answer(1, b"", b"error: unknown option '--restricted'")
    assert "claude update" in info.value.message
