# SPDX-FileCopyrightText: 2026 ORNel
# SPDX-License-Identifier: GPL-3.0-only
"""테스터 경로 점검 C1: 사람 판단에 답한 뒤 Ornel 본 창이 앞에 남아 다음 클릭이 본 창에 떨어졌다.

지키는 것:
  - 답한 뒤 실행이 이어지면 본 창을 다시 내린다(리허설·단계별 실행·끝난 실행은 그대로).
  - 그래도 누를 자리·키가 갈 곳이 본 창이면 입력하지 않고 멈추고 실패로 남긴다(창에 묶지 않은 사이클도).
  - 본창 안에 끼운 🌐 브라우저 칸을 누르는 것은 본 창을 누르는 것이 아니다.
  - AI 실행의 엔진 사본도 같은 확인을 받는다.
"""
import os
import types
from tempfile import TemporaryDirectory

import pytest

import macro_core
import window_utils
from backend import judgment_desk as jd
from macro_core import MacroEngine, MacroTriggerException


# ------------------------------------------------------------------ 답한 뒤 창 내리기
def test_질문을_낸_엔진을_알려_준다():
    desk = jd.HumanJudgmentDesk()
    eng = object()
    desk.publish(eng, {"checkpoint_id": "c", "output": {"type": "boolean"}})
    rid = desk.pending()["request_id"]
    assert desk.engine_of(rid) is eng and desk.engine_of("없음") is None


@pytest.fixture
def server(monkeypatch):
    from backend import server as srv
    tucked = []
    monkeypatch.setattr(srv, "webview_window", object())
    monkeypatch.setattr(srv, "_minimize_user_window", lambda: tucked.append(1))
    srv.tucked = tucked
    return srv


@pytest.mark.parametrize("state, want", [
    ({"is_running": True}, [1]),
    ({"is_running": True, "dry_run": True}, []),
    ({"is_running": True, "step_mode": True}, []),
    ({"is_running": False}, []),
])
def test_실행이_이어질_때만_창을_다시_내린다(server, state, want):
    server._tuck_window_after_answer(types.SimpleNamespace(**state))
    assert server.tucked == want


def test_답하는_길이_창을_다시_내린다(server, monkeypatch):
    asker = types.SimpleNamespace(is_running=True)
    desk = types.SimpleNamespace(engine_of=lambda rid: asker,
                                 answer=lambda rid, **k: {"status": "judgment_received"})
    monkeypatch.setattr(server, "judgment_desk", desk)
    monkeypatch.setattr(server, "_not_desktop_window", lambda request: None)
    res = server.local_answer_judgment("r1", server.JudgmentAnswerRequest(value=True), None)
    assert res == {"status": "judgment_received"} and server.tucked == [1]


def test_답이_거절되면_창을_건드리지_않는다(server, monkeypatch):
    def refuse(rid, **k):
        raise jd.JudgmentDeskError("no_pending_judgment", "끝난 판단", 409)
    desk = types.SimpleNamespace(engine_of=lambda rid: types.SimpleNamespace(is_running=True), answer=refuse)
    monkeypatch.setattr(server, "judgment_desk", desk)
    monkeypatch.setattr(server, "_not_desktop_window", lambda request: None)
    server.local_answer_judgment("r1", server.JudgmentAnswerRequest(value=True), None)
    assert server.tucked == []


# ------------------------------------------------------------------ 본 창이 그 자리에 있나
MAIN, CHILD = 500, 600


@pytest.fixture
def own(monkeypatch):
    from backend import server as srv
    monkeypatch.setattr(srv, "_main_window_hwnd", lambda: MAIN)
    monkeypatch.setattr(window_utils, "window_from_point", lambda x, y: MAIN)
    monkeypatch.setattr(window_utils, "foreground_window", lambda: MAIN)
    monkeypatch.setattr(window_utils, "window_rect", lambda h: (100, 100, 300, 300) if h == CHILD else None)
    monkeypatch.setattr(srv.app_browser, "embedded_window", lambda: None)
    return srv


def test_누를_자리가_본_창이면_참이다(own):
    assert own._own_main_window_at(50, 50) is True
    assert own._own_main_window_at() is True


def test_다른_창이면_거짓이다(own, monkeypatch):
    monkeypatch.setattr(window_utils, "window_from_point", lambda x, y: 77)
    monkeypatch.setattr(window_utils, "foreground_window", lambda: 77)
    assert own._own_main_window_at(50, 50) is False and own._own_main_window_at() is False


def test_본창_안의_브라우저_칸은_본_창으로_보지_않는다(own, monkeypatch):
    monkeypatch.setattr(own.app_browser, "embedded_window", lambda: CHILD)
    assert own._own_main_window_at(150, 150) is False
    assert own._own_main_window_at(50, 50) is True


def test_창이_없는_실행이면_막지_않는다(own, monkeypatch):
    monkeypatch.setattr(own, "_main_window_hwnd", lambda: None)
    assert own._own_main_window_at(50, 50) is False


# ------------------------------------------------------------------ 엔진이 멈춘다
@pytest.fixture
def engine(monkeypatch):
    eng = MacroEngine()
    eng.update_status = lambda m: None
    eng.is_running = True
    eng._current_bound_hwnd = None              # 창에 묶지 않은 사이클(점검에서 다친 경우)
    failures = []
    monkeypatch.setattr(eng, "_record_failure", lambda kind, why, **kw: failures.append((kind, why)))
    eng.failures = failures
    return eng


@pytest.mark.parametrize("point, word", [((40, 60), "클릭할 자리 (40, 60)"), (None, "키 입력")])
def test_본_창이_가리면_입력하지_않고_멈춘다(engine, point, word):
    engine.own_window_cover_callback = lambda *xy: True
    with pytest.raises(MacroTriggerException):
        engine._guard_bound_input(point)
    assert engine.is_running is False
    (kind, why), = engine.failures
    assert kind == "own_window_covers_target" and word in why


def test_가리지_않으면_그대로_간다(engine):
    engine.own_window_cover_callback = lambda *xy: False
    engine._guard_bound_input((40, 60))
    assert engine.is_running and not engine.failures


def test_확인이_실패하면_막지_않는다(engine):
    def boom(*xy):
        raise OSError("창 정보를 못 읽음")
    engine.own_window_cover_callback = boom
    engine._guard_bound_input((40, 60))
    assert engine.is_running and not engine.failures


def test_리허설은_보지_않는다(engine):
    engine.dry_run = True
    engine.own_window_cover_callback = lambda *xy: pytest.fail("리허설인데 확인했다")
    engine._guard_bound_input((40, 60))


def test_좌표_클릭이_본_창에_떨어지지_않는다(engine, monkeypatch):
    """실제 클릭 액션 길에서도 확인이 먼저다 - 확인이 참이면 pyautogui.click이 불리지 않는다."""
    clicks = []
    monkeypatch.setattr(macro_core.pyautogui, "click", lambda *a, **k: clicks.append(a or k))
    engine.own_window_cover_callback = lambda *xy: True
    engine._sleep_with_check = lambda *a, **k: None
    engine.use_antiban = False
    with pytest.raises(MacroTriggerException):
        engine._execute_single_action({"type": "single", "coords": [[40, 60]], "name": "환불 처리"})
    assert clicks == []


# ------------------------------------------------------------------ AI 실행의 엔진 사본
def test_AI_실행의_엔진_사본도_같은_확인을_받는다():
    from tests.test_ai_run_indicator import _engines_from, _MainEngine, _macro_data
    from backend.agent_runtime import AgentRuntime
    check = lambda *xy: False
    with TemporaryDirectory(prefix="ornel_c1_") as folder:
        runtime = AgentRuntime(folder, os.path.join(folder, "assets"))
        runtime.overlay_callbacks = {"show": lambda: None, "hide": lambda: None,
                                     "avoid": lambda x, y: False, "own_window": check}
        runtime.progress_broadcast = lambda p: None
        eng = _engines_from(runtime, _MainEngine(_macro_data()))[0]
    assert eng.own_window_cover_callback is check


def test_도움말이_답한_뒤_동작을_알린다():
    html = open(os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "frontend", "index.html"),
                encoding="utf-8").read()
    assert "답하면 실행을 이어 가려고 RUNNIVE 창이 다시 내려갑니다" in html
