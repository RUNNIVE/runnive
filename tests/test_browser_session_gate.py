# SPDX-FileCopyrightText: 2026 ORNel
# SPDX-License-Identifier: GPL-3.0-only
"""AI 브라우저 작업(hybrid) 중에는 AI·허락 전 시험 실행도 시작하지 않는다(2026-11-27 디버깅 r18).

실측: hybrid가 진행 중일 때 ▶ 시작·🎹 단축키·로그인 뒤 예약은 거절했는데, AI 실행(agent_start_run)은
그대로 엔진 사본 실행을 시작했다.
매크로의 웹 단계는 AI 브라우저 작업과 같은 Edge 저장소를 쓰고, 클릭은 그 Edge 창 위에 떨어진다.
진짜 입력·브라우저는 쓰지 않는다.
"""
import os
import tempfile

import pytest

from backend.agent_runtime import AgentRuntimeError
from tests.test_agent_runtime import _MainEngine, _macro_data, _runtime


def _busy():
    return "AI가 이 PC의 브라우저로 작업하는 중입니다."


def test_실제_실행은_마지막_관문에서_거절한다():
    with tempfile.TemporaryDirectory() as folder:
        runtime = _runtime(folder)
        runtime.browser_session_gate = _busy
        paused = []
        runtime.yield_gate = lambda: paused.append(1) or True
        with pytest.raises(AgentRuntimeError) as caught:
            runtime.start_run("current", _MainEngine(_macro_data()))
        assert caught.value.code == "hybrid_active" and "브라우저" in caught.value.message
        assert runtime.get_active_run() is None
        assert not paused, "거절할 실행 때문에 앱의 비켜 주는 감시를 일시정지시켰다"


def test_리허설은_입력을_쓰지_않으니_막지_않는다():
    with tempfile.TemporaryDirectory() as folder:
        runtime = _runtime(folder)
        runtime.browser_session_gate = _busy
        run = runtime.start_run("current", _MainEngine(_macro_data()), mode="rehearsal")
        assert runtime.wait_for_run(run["run_id"], 2)["status"] != "running"


def test_작업이_없으면_그대로_시작한다():
    with tempfile.TemporaryDirectory() as folder:
        runtime = _runtime(folder)
        runtime.browser_session_gate = lambda: None
        run = runtime.start_run("current", _MainEngine(_macro_data()))
        runtime.wait_for_run(run["run_id"], 2)


class _Hybrid:
    def has_active_session(self):
        return True


class _Engine:
    is_running = False
    is_recording = False
    _record_starting = False
    state = "IDLE"
    yield_to_others = False


@pytest.fixture
def server(monkeypatch):
    import backend.server as server
    monkeypatch.setattr(server, "hybrid_sessions", _Hybrid())
    monkeypatch.setattr(server, "engine", _Engine())
    monkeypatch.setattr(server, "agent_authoring", None)
    return server


def test_AI_실행_주소도_거절한다(server, monkeypatch):
    with tempfile.TemporaryDirectory() as folder:
        runtime = _runtime(folder)
        runtime.browser_session_gate = server._browser_session_refusal
        monkeypatch.setattr(server, "agent_runtime", runtime)
        monkeypatch.setattr(server, "_require_run_approval", lambda *a, **k: "fp")
        monkeypatch.setattr(server, "_validate_recovery_recipe_for_run", lambda *a, **k: None)
        monkeypatch.setattr(runtime, "check_run_inputs", lambda *a, **k: None)
        main = _MainEngine(_macro_data())
        main.state = "IDLE"
        main._record_starting = False
        monkeypatch.setattr(server, "engine", main)
        response = server.agent_start_run(server.AgentRunRequest(macro="current"))
        assert getattr(response, "status_code", None) == 409, response
        assert b"hybrid_active" in response.body
        assert runtime.get_active_run() is None


@pytest.mark.parametrize("store_name", ["_LOGIN_BROWSER", "_WEB_PICK"])
def test_로그인_창이나_웹_고르기가_열려_있으면_AI_브라우저_작업을_시작하지_않는다(monkeypatch, store_name):
    """같은 Edge 저장소를 쓰는 세 가지(AI 브라우저 작업·로그인 창·🎯 고르기) 가운데, 저 둘은 AI 작업 중에 열리지 않는데
    AI 작업은 저 둘이 열려 있어도 시작했다."""
    import threading
    import backend.server as server

    started = []

    class _Idle:
        def has_active_session(self):
            return False

        def start(self, owner=None):
            started.append(owner)
            return {"session_id": "s1"}

    monkeypatch.setattr(server, "engine", _Engine())
    monkeypatch.setattr(server, "agent_runtime", None)
    monkeypatch.setattr(server, "agent_authoring", None)
    monkeypatch.setattr(server, "hybrid_sessions", _Idle())
    monkeypatch.setattr(server, "_hybrid_or_error", lambda: server.hybrid_sessions)
    gate = threading.Event()
    holder = threading.Thread(target=gate.wait, daemon=True)
    holder.start()
    try:
        monkeypatch.setitem(getattr(server, store_name), "thread", holder)
        response = server.agent_hybrid_start()
        assert not started, "같은 Edge 저장소를 사용하는 창이 열려 있는데 AI 브라우저 작업을 시작했다"
        assert response.status_code == 409
        monkeypatch.setitem(getattr(server, store_name), "thread", None)
        server.agent_hybrid_start()
        assert started, "아무것도 열려 있지 않으면 시작해야 한다"
    finally:
        gate.set()


def test_서버는_시작할_때_관문을_건다():
    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    with open(os.path.join(root, "backend", "server.py"), encoding="utf-8") as handle:
        assert "agent_runtime.browser_session_gate = _browser_session_refusal" in handle.read()
