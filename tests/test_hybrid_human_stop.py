# SPDX-FileCopyrightText: 2026 ORNel
# SPDX-License-Identifier: GPL-3.0-only
"""AI 브라우저 작업(hybrid)을 사람이 끝낼 수 있고, ▶ 시작과 겹치지 않는다 (3차 점검 D6).

hybrid 세션은 편집·캡처·예약을 막으면서 F10으로는 안 멈췄고 앱 단추도 없었다. 반대로 ▶ 시작은 hybrid를 확인하지
않아 같은 Edge 저장소에서 충돌했다. 지키는 것:
  - 관리자가 주인(AI 연결)을 따지지 않고 진행 중인 세션을 끝낸다(사람이 끝내는 길)
  - hybrid가 진행 중이면 ▶ 시작이 이유와 함께 거절된다
  - 앱 화면의 끝내기 요청은 끝내고, 앱 화면이 아니면 받지 않는다
  - F10 처리기가 hybrid도 끝낸다, 시작 화면이 '끝내고 시작'을 묻는다
"""
import os
import tempfile

from backend.hybrid_sessions import HybridSessionManager
from backend.hybrid_trace import TraceStore
from tests.test_hybrid_sessions import _Browser


class _Req:
    def __init__(self, origin="http://127.0.0.1:8000"):
        self.headers = {"origin": origin} if origin else {}


def _manager(root):
    browser = _Browser()
    return HybridSessionManager(TraceStore(os.path.join(root, "traces")), runner_factory=lambda: browser), browser


def test_사람이_주인과_상관없이_끝낸다():
    with tempfile.TemporaryDirectory() as root:
        manager, browser = _manager(root)
        assert manager.stop_active() is None
        manager.start(owner="agent-1")
        assert manager.has_active_session()
        result = manager.stop_active()
        assert result and not manager.has_active_session() and browser.closed


def test_hybrid_중이면_시작을_거절하고_앱에서_끝낼_수_있다(monkeypatch):
    import backend.server as srv
    from macro_core import MacroEngine
    with tempfile.TemporaryDirectory() as root:
        manager, _browser = _manager(root)
        monkeypatch.setattr(srv, "hybrid_sessions", manager)
        monkeypatch.setattr(srv, "engine", MacroEngine())
        monkeypatch.setattr(srv, "LOCAL_ORIGINS", {"http://127.0.0.1:8000"})
        manager.start(owner="agent-1")
        refused = srv.start_engine(srv.EngineStartRequest(), None)
        assert refused.status_code == 409 and b"hybrid_active" in refused.body
        assert srv.local_stop_hybrid_session(_Req(origin=None)).status_code == 403
        assert manager.has_active_session()
        assert srv.local_stop_hybrid_session(_Req())["stopped"] is True
        assert not manager.has_active_session()
        assert srv.local_stop_hybrid_session(_Req())["stopped"] is False


def test_F10과_시작_화면이_hybrid를_다룬다():
    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    server = open(os.path.join(root, "backend", "server.py"), encoding="utf-8").read()
    f10 = server[server.index("    def on_f10():"):server.index("    def on_f9(by_extra=False):")]
    assert "hybrid_sessions.stop_active()" in f10
    js = open(os.path.join(root, "frontend", "main.js"), encoding="utf-8").read()
    assert "res?.reason === 'hybrid_active'" in js and "settings/agent-hybrid/stop" in js
