# SPDX-FileCopyrightText: 2026 ORNel
# SPDX-License-Identifier: GPL-3.0-only
"""AI가 켠 숨은 Ornel은 할 일이 없으면 스스로 꺼진다(4차 점검 B7).

사용자가 연 적이 없는 프로그램이 전역 단축키 감시를 건 채 트레이도 없이 계속 떠 있었다.
일이 남아 있으면(실행·대기 중인 승인·예약·최근 AI 연결) 끄지 않는다.
"""
import time

import backend.server as server


class _Window:
    def __init__(self):
        self.destroyed = 0

    def destroy(self):
        self.destroyed += 1


class _Engine:
    is_running = False
    is_recording = False
    _record_starting = False
    state = "IDLE"

    def is_dirty(self):
        return False


def _quiet(monkeypatch, **over):
    monkeypatch.setattr(server, "window_hidden_from_user", True)
    monkeypatch.setattr(server, "engine", _Engine())
    monkeypatch.setattr(server, "agent_runtime", None)
    monkeypatch.setattr(server, "hybrid_sessions", None)
    monkeypatch.setattr(server, "judgment_desk", None)
    monkeypatch.setattr(server, "pending_prompt_schedules", lambda now=None: [])
    monkeypatch.setattr(server.app_notifier, "notice_visible", lambda: False)
    monkeypatch.setattr(server.agent_run_approvals, "pending", lambda: None)
    monkeypatch.setattr(server, "_agent_authoring_input_active", lambda: False)
    monkeypatch.setattr(server, "_LAST_AGENT_API_AT", 0.0)
    monkeypatch.setattr(server, "_LAST_AGENT_WORK_AT", 0.0)
    monkeypatch.setattr(server, "agent_authoring", None)
    monkeypatch.setattr(server, "agent_write_approvals", server.AgentWriteApprovalStore())
    monkeypatch.setattr(server, "_PROCESS_STARTED_AT", 0.0)
    monkeypatch.setattr(server, "_append_execution_log", lambda msg: None)
    for name, value in over.items():
        monkeypatch.setattr(server, name, value)


def test_할_일이_없으면_두_번_확인한_뒤_끈다(monkeypatch):
    _quiet(monkeypatch)
    window = _Window()
    monkeypatch.setattr(server, "webview_window", window)
    assert server._hidden_instance_busy_reason() is None
    state = {}
    assert server._hidden_idle_tick(state) is False and window.destroyed == 0
    assert server._hidden_idle_tick(state) is True and window.destroyed == 1


def test_사용자가_연_창은_끄지_않는다(monkeypatch):
    _quiet(monkeypatch, window_hidden_from_user=False)
    assert server._hidden_instance_busy_reason() == "창이 보입니다"


def test_AI가_최근에_썼으면_기다린다(monkeypatch):
    _quiet(monkeypatch, _LAST_AGENT_WORK_AT=time.time() - 60)
    assert server._hidden_instance_busy_reason() == "AI 연결이 최근에 사용했습니다"
    assert server._hidden_instance_busy_reason(now=time.time() + server.HIDDEN_IDLE_EXIT_SECONDS) is None


def test_남은_일이_있으면_끄지_않는다(monkeypatch):
    eng = _Engine()
    eng.is_recording = True
    _quiet(monkeypatch, engine=eng)
    assert server._hidden_instance_busy_reason() == "녹화·캡처 중"
    _quiet(monkeypatch, pending_prompt_schedules=lambda now=None: [{"id": 1}])
    assert server._hidden_instance_busy_reason() == "AI 이어가기 예약"
    _quiet(monkeypatch)
    monkeypatch.setattr(server.app_notifier, "notice_visible", lambda: True)
    assert server._hidden_instance_busy_reason() == "승인 대기"


def test_확인하다_오류가_나면_켜_둔다(monkeypatch):
    def boom():
        raise RuntimeError("x")
    _quiet(monkeypatch, _agent_authoring_input_active=boom)
    assert server._hidden_instance_busy_reason() == "AI 녹화 중"


def test_일이_생기면_세던_것을_처음부터_다시_센다(monkeypatch):
    _quiet(monkeypatch)
    window = _Window()
    monkeypatch.setattr(server, "webview_window", window)
    state = {}
    server._hidden_idle_tick(state)
    monkeypatch.setattr(server, "window_hidden_from_user", False)
    server._hidden_idle_tick(state)
    monkeypatch.setattr(server, "window_hidden_from_user", True)
    assert server._hidden_idle_tick(state) is False and window.destroyed == 0


def _agent_call(monkeypatch, path):
    """AI 연결(claude)이 보낸 요청 하나를 진짜 문(_protect_agent_api)으로 지나가게 한다."""
    import asyncio
    monkeypatch.setattr(server.agent_connections, "connection_for_token", lambda token: "claude")
    monkeypatch.setattr(server.agent_connections, "permissions_for_token",
                        lambda token: set(server._AGENT_ALL_PERMISSIONS))
    monkeypatch.setattr(server.agent_connections, "note_direct_call", lambda connection_id: None)

    class _Url:
        pass

    class _Req:
        headers = {"authorization": "Bearer test-connection"}
        method = "POST"
        url = _Url()
        scope = {"path": path}
    _Url.path = path

    async def ok(_request):
        return "ok"
    assert asyncio.run(server._protect_agent_api(_Req(), ok)) == "ok"


def test_AI_앱이_켜져_있다는_신호만으로는_미루지_않는다(monkeypatch):
    """연결 도구는 30초마다 heartbeat를 보낸다. 예전엔 그것도 'AI가 썼다'로 세서, Claude가 켜져 있으면 영영 안 꺼졌다."""
    _quiet(monkeypatch)
    _agent_call(monkeypatch, "/api/agent/connections/heartbeat")
    assert server._hidden_instance_busy_reason() is None
    assert server._connected_agent_present(), "AI 판단이 사용하는 '지금 연결됨'은 신호도 그대로 센다"


def test_AI가_실제로_시키면_10분을_다시_센다(monkeypatch):
    _quiet(monkeypatch)
    _agent_call(monkeypatch, "/api/agent/runs/active")
    assert server._hidden_instance_busy_reason() == "AI 연결이 최근에 사용했습니다"


def test_꺼지면_사라질_AI_요청이_있으면_끄지_않는다(monkeypatch):
    """저장 허락과 AI 녹화는 메모리에만 있다 - 사람이 답하기 전에 꺼지면 요청이 말없이 사라진다."""
    _quiet(monkeypatch)
    server.agent_write_approvals.request(kind="save", workflow="업무.ams", connection="claude", summary={},
                                         perform=lambda: {})
    assert server._hidden_instance_busy_reason() == "저장 승인 대기"

    class _Authoring:
        def has_open_session(self):
            return True

        def has_active_input_session(self):
            return False
    _quiet(monkeypatch)
    monkeypatch.setattr(server, "agent_authoring", _Authoring())
    assert server._hidden_instance_busy_reason() == "AI 녹화 승인·저장 대기"
