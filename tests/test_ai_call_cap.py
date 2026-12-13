# SPDX-FileCopyrightText: 2026 ORNel
# SPDX-License-Identifier: GPL-3.0-only
"""🧮 AI 질문 상한(2026-11-24) - '무한 반복 + AI 판단' 매크로가 사용자의 Claude·Codex 사용 한도를 태우지 않게.

약속: 매크로가 실행 중에 AI(연결된 AI 앱·창 없이 묻는 Claude Code·Codex)에게 묻는 것은 **언제나** 실행 한 번에·하루에
정한 횟수까지다. 닿으면 끊지 않고 사람에게 'N번 더 / 멈추기'를 묻고, 물을 사람이 없으면 더 묻지 않는다.

자리 조사(CLAUDE.md '제품의 약속을 건드릴 때'): Ornel이 실행 중에 AI에게 판단을 내보내는 길은
macro_core._ask_judgment_executor → _publish_agent_checkpoint 하나뿐이다(연결된 AI·창 없는 CLI 모두 같은 창구 표 -
headless_judge.attach가 cli_judgment_callbacks로 붙인다). 실패하면 물어보기도 _request_judgment를 거친다.
사람이 누르는 '시험 질문'·'말로 만들기'(ask·ask_text)는 실행이 아니라 사람이 한 번씩 부르는 것이라 세지 않는다.
그 자리가 늘면 tests/test_promises_hold.py의 자리 시험이 실패한다. 실제 AI·화면은 쓰지 않는다.
"""
import os
import re
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

import macro_core  # noqa: E402
from macro_core import MacroEngine  # noqa: E402
from backend import ai_call_budget  # noqa: E402


def _engine(per_run=2, budget=None, human=None):
    engine = MacroEngine()
    engine.update_status = lambda *_a, **_k: None
    engine.run_issues = engine._new_run_issues()
    engine.is_running = True
    engine.ai_call_limits = lambda: {"per_run": per_run, "per_day": 100}
    engine.ai_call_budget = budget
    engine.human_judgment_callback = human
    engine._ai_calls_this_run = 0
    engine._ai_run_extra = 0
    return engine


def test_엔진과_설정의_기본값이_같다():
    assert MacroEngine.AI_CALLS_PER_RUN_DEFAULT == ai_call_budget.DEFAULT_PER_RUN
    assert MacroEngine.AI_CALL_EXTEND_STEP == ai_call_budget.EXTEND_STEP
    assert tuple(MacroEngine.AI_CALL_COUNTED_EXECUTORS) == tuple(ai_call_budget.COUNTED_EXECUTORS)
    assert "local_ai" not in MacroEngine.AI_CALL_COUNTED_EXECUTORS


def test_서버를_연결하지_않아도_실행_한_번_몫은_지킨다():
    engine = _engine()
    engine.ai_call_limits = None                     # 상한을 잊고 연결해도 끝없이 묻지 않는다
    allowed = [engine._ai_call_allowed() for _ in range(MacroEngine.AI_CALLS_PER_RUN_DEFAULT + 1)]
    assert allowed[:-1] == [True] * MacroEngine.AI_CALLS_PER_RUN_DEFAULT
    assert allowed[-1] is False                      # 물을 사람이 없다 → 더 묻지 않는다


def test_상한에_닿으면_사람에게_묻고_더를_고르면_10번_더():
    engine = _engine(per_run=2, human=lambda payload: None)
    asked = []

    def fake_request(cond, timeout, internal_output=None):
        asked.append((cond, internal_output))
        return {"status": "decided", "value": internal_output["options"][0]}
    engine._request_judgment = fake_request
    assert [engine._ai_call_allowed() for _ in range(2)] == [True, True]
    assert engine._ai_call_allowed() is True
    cond, output = asked[0]
    assert cond["agent_executors"] == ["human"], "연장 여부는 사람만 정한다"
    assert output["options"] == ["이번 실행만 10번 더", "멈추기"]
    assert "Claude·Codex 쪽 사용 한도와는 다른" in cond["agent_prompt"], "💳 회사 한도와 말을 갈라야 한다"
    assert engine._ai_run_extra == 10
    assert all(engine._ai_call_allowed() for _ in range(9))
    assert len(asked) == 1                            # 늘린 몫 안에서는 다시 묻지 않는다


def test_멈추기를_고르면_매크로를_멈춘다():
    engine = _engine(per_run=1, human=lambda payload: None)
    engine._request_judgment = lambda cond, timeout, internal_output=None: {"status": "decided", "value": "멈추기"}
    assert engine._ai_call_allowed() is True
    assert engine._ai_call_allowed() is None
    assert engine.is_running is False


def test_하루_몫은_실행과_엔진을_가로지르고_껐다_켜도_이어진다(tmp_path):
    path = str(tmp_path / "ai_call_budget.json")
    day = {"v": "2026-11-24"}
    budget = ai_call_budget.DailyBudget(path, lambda: 3, today=lambda: day["v"])
    a, b = _engine(per_run=100, budget=budget), _engine(per_run=100, budget=budget)
    assert [a._ai_call_allowed(), b._ai_call_allowed(), a._ai_call_allowed()] == [True, True, True]
    assert b._ai_call_allowed() is False              # 사람이 없는 사본 엔진 - 하루 몫이 찼다
    again = ai_call_budget.DailyBudget(path, lambda: 3, today=lambda: day["v"])   # 껐다 켬
    assert again.status()["used"] == 3
    day["v"] = "2026-11-25"
    assert again.status()["used"] == 0                # 날이 바뀌면 0부터
    # 사람이 '오늘만 10번 더'를 고르면 몫이 늘어난다
    day["v"] = "2026-11-24"
    c = _engine(per_run=100, budget=again, human=lambda payload: None)
    c._request_judgment = lambda cond, timeout, internal_output=None: {"status": "decided", "value": "오늘만 10번 더"}
    assert c._ai_call_allowed() is True
    assert again.status()["limit"] == 13


def test_관문은_AI_실행기만_센다():
    engine = _engine(per_run=1)
    published = []
    engine._publish_agent_checkpoint = lambda payload, executor=None: payload is not None and published.append(executor)
    engine._ai_calls_this_run = 1                     # 이미 다 썼다
    out = engine._ask_judgment_executor({"prompt": "?"}, "connected_agent", "c1", engine._now(), 0.0, None)
    assert out[0] == "answered" and out[1]["status"] == "unavailable" and "🧮" in out[1]["message"]
    assert published == [], "상한을 넘었는데 AI에게 보냈다"
    for free in ("human", "local_ai"):
        engine.is_running = False                      # 보낸 뒤 기다리지 않게 - 보냈는지만 본다
        engine._ask_judgment_executor({"prompt": "?"}, free, "c2", engine._now(), 0.0, None)
    assert published == ["human", "local_ai"]


def test_상한은_앱_창에서만_바꾼다(monkeypatch):
    os.environ.setdefault("ORNEL_DATA_DIR", tempfile.mkdtemp(prefix="ornel_cap_"))
    import backend.server as srv
    assert {"ai_calls_per_run", "ai_calls_per_day"} <= srv._DESKTOP_ONLY_APP_SETTINGS
    assert "ai_calls_per_run" not in srv.AppSettingsRequest.model_fields

    class _Req:
        def __init__(self, origin):
            self.headers = {"origin": origin}
    saved = {}
    monkeypatch.setattr(srv, "_save_app_settings", lambda cfg: saved.update(cfg))
    monkeypatch.setattr(srv, "_load_app_settings", lambda: dict(saved))
    blocked = srv.local_set_ai_call_limits(srv.AiCallLimitsRequest(per_run=9999), _Req("https://evil.example"))
    assert not (isinstance(blocked, dict) and blocked.get("status") == "ok") and "ai_calls_per_run" not in saved
    res = srv.local_set_ai_call_limits(srv.AiCallLimitsRequest(per_run=5, per_day=40), _Req("http://127.0.0.1:8000"))
    assert res["status"] == "ok" and res["per_run"] == 5 and res["per_day"] == 40
    bad = srv.local_set_ai_call_limits(srv.AiCallLimitsRequest(per_run=0), _Req("http://127.0.0.1:8000"))
    assert bad["status"] == "error"


def _limited_engine(quota_wait, per_run=20):
    """💳 Claude CLI가 한 시간 쉬는 중. 창구는 붙었고 설치·로그인도 돼 있다. 실제 AI·화면은 쓰지 않는다."""
    import time
    engine = _engine(per_run=per_run)
    published = []
    engine.cli_judgment_callbacks = {"claude_cli": lambda payload: published.append(payload) if payload else None}
    engine.cli_judgment_available = lambda name: True
    engine.cli_judgment_limited = lambda name: time.time() + 3600 if name == "claude_cli" else None
    cond = {"name": "버튼 보임", "agent_prompt": "버튼이 보이나?", "agent_executors": ["claude_cli"],
            "agent_output": {"type": "boolean"}, "agent_quota_wait": quota_wait}
    return engine, cond, published


def test_사용_한도로_쉬는_AI는_묻지도_세지도_않는다():
    """2026-11-25 디버깅 실측: 한도로 쉬는 동안 판단 5번 → 실제 호출 0번인데 상한은 5번 셌다(오늘 몫도 줄었다)."""
    budget = ai_call_budget.DailyBudget(os.path.join(tempfile.mkdtemp(), "b.json"), lambda: 100)
    engine, cond, published = _limited_engine(quota_wait=False)
    engine.ai_call_budget = budget
    notes = []
    engine._note_run_issue = lambda level, code, message: notes.append((code, message))
    for _ in range(5):
        res = engine._request_judgment(dict(cond), 1.0)
        assert res["status"] == "unavailable" and "사용 한도" in res["problem"] and "다시 묻기" in res["problem"]
    assert published == [] and engine._ai_calls_this_run == 0 and budget.status()["used"] == 0
    assert any(code == "judge_executor_unavailable" and "세지 않습니다" in message for code, message in notes)


def test_풀릴_때까지_기다리기를_켠_판단은_그_AI에게_맡기고_한_번만_센다():
    engine, cond, published = _limited_engine(quota_wait=True)
    # 창구는 기다렸다 물은 뒤 답한다 - 여기서는 바로 답한다(실제 기다림은 headless_judge 시험이 본다).
    send = engine.cli_judgment_callbacks["claude_cli"]
    engine.cli_judgment_callbacks["claude_cli"] = lambda payload: (send(payload), payload and engine.receive_agent_decision(
        payload["checkpoint_id"], value=True, status="decided", message="", executor="claude_cli"))
    res = engine._request_judgment(dict(cond), 5.0)
    assert res["status"] == "decided", res
    assert len(published) == 1 and published[0]["executor"] == "claude_cli" and published[0]["quota_wait"] is True
    assert engine._ai_calls_this_run == 1



def test_하루_몫은_파일을_못_써도_못_읽어도_늘어난_채로_센다(monkeypatch):
    """r23(2026-11-28): 저장이 말없이 실패하면(백신·동기화 프로그램이 파일을 잡음) 쓴 수가 늘지 않아 하루 상한이 영영
    안 걸렸고, 읽기가 한 번 실패하면 0부터 다시 세어 파일까지 덮었다 - 상한이 열린 쪽으로 무너졌다."""
    import json
    from backend import ai_call_budget
    folder = tempfile.mkdtemp(prefix="ornel_budget_")
    path = os.path.join(folder, "ai_call_budget.json")
    with open(path, "w", encoding="utf-8") as handle:
        json.dump({"date": "2026-11-28", "used": 98, "extra": 0}, handle)
    budget = ai_call_budget.DailyBudget(path, lambda: 100, today=lambda: "2026-11-28")

    def locked(src, dst):
        raise PermissionError(32, "다른 프로세스가 파일을 사용 중입니다", dst)
    monkeypatch.setattr(ai_call_budget.os, "replace", locked)
    monkeypatch.setattr("time.sleep", lambda _s: None)      # 다시 해 보기(retry_locked)를 기다리지 않게
    taken = [budget.try_take()[0] for _ in range(5)]
    assert taken == [True, True, False, False, False], taken
    monkeypatch.undo()

    # 읽기가 한 번 실패해도(파일을 잠깐 못 엶) 0으로 돌아가지 않는다 - 이 프로세스가 아는 몫을 쓴다.
    fresh = ai_call_budget.DailyBudget(path, lambda: 100, today=lambda: "2026-11-28")
    with open(path, "w", encoding="utf-8") as handle:
        json.dump({"date": "2026-11-28", "used": 99, "extra": 0}, handle)
    assert fresh.try_take() == (True, 100, 100)
    real_open = open

    def unreadable(name, *args, **kwargs):
        if os.path.abspath(str(name)) == os.path.abspath(path):
            raise PermissionError(13, "Permission denied", name)
        return real_open(name, *args, **kwargs)
    monkeypatch.setattr("builtins.open", unreadable)
    assert fresh.try_take()[0] is False, "읽기 한 번 실패로 하루 몫이 0부터 다시 시작했다"
    monkeypatch.undo()
    with open(path, encoding="utf-8") as handle:
        assert json.load(handle)["used"] == 100
