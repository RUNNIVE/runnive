# SPDX-FileCopyrightText: 2026 ORNel
# SPDX-License-Identifier: GPL-3.0-only
"""브라우저 Trace API는 연결 권한과 실제 사용자 승인을 지킨다."""

import json
import os
import tempfile


def _dict(value):
    if hasattr(value, "body"):
        return json.loads(bytes(value.body).decode("utf-8"))
    return value


def test_하이브리드_경로의_관찰과_실행_권한은_분리된다():
    import backend.server as srv
    assert srv._required_agent_permission("/api/agent/hybrid/sessions/x/observe", "POST") == "capture"
    assert srv._required_agent_permission("/api/agent/hybrid/sessions/x/actions", "POST") == "run"
    assert srv._required_agent_permission("/api/agent/hybrid/sessions", "POST") == "run"
    assert srv._required_agent_permission("/api/agent/hybrid/sessions/x/stop", "POST") == "run"
    assert srv._required_agent_permission("/api/agent/hybrid/traces/x/save", "POST") == "author"


def test_연결된_ai의_브라우저_클릭은_사용자_승인_전에는_실행되지_않는다():
    import backend.server as srv
    from backend.agent_run_approvals import AgentRunApprovalStore

    class FakeSession:
        calls = []

        def get(self, session_id, *, owner):
            return {"session_id": session_id, "last_observation_id": "obs-1"}

        def has_command(self, session_id, *, owner, command_id):
            return False

        def act(self, session_id, **kwargs):
            self.calls.append((session_id, kwargs))
            return {"status": "completed"}

    with tempfile.TemporaryDirectory() as root:
        old = srv.hybrid_sessions, srv.agent_run_approvals
        old_notice = srv.app_notifier.show_approval_notice
        notices = []
        srv.app_notifier.show_approval_notice = lambda: notices.append(True)
        srv.hybrid_sessions = FakeSession()
        srv.agent_run_approvals = AgentRunApprovalStore(
            os.path.join(root, "approvals.json"))
        token = srv._agent_connection_context.set("codex-test")
        try:
            request = srv.AgentHybridActionRequest(
                op="click", command_id="click-1", by="role", role="button",
                target="검색", expected_observation_id="obs-1")
            denied = _dict(srv.agent_hybrid_action("session-1", request))
            assert denied["code"] == "user_approval_required"
            assert not srv.hybrid_sessions.calls
            pending = srv.agent_run_approvals.pending()
            assert "검색" in pending["summary"]["browser_targets"][0]
            assert notices == [True]
            srv.agent_run_approvals.answer(pending["request_id"], True)
            allowed = _dict(srv.agent_hybrid_action("session-1", request))
            assert allowed["status"] == "completed"
            assert len(srv.hybrid_sessions.calls) == 1
        finally:
            srv._agent_connection_context.reset(token)
            srv.hybrid_sessions, srv.agent_run_approvals = old
            srv.app_notifier.show_approval_notice = old_notice


def test_기본_mcp_토큰도_브라우저_클릭을_승인없이_우회하지_못한다():
    import backend.server as srv
    from backend.agent_run_approvals import AgentRunApprovalStore

    class FakeSession:
        def get(self, session_id, *, owner):
            return {"last_observation_id": "obs-1"}

        def has_command(self, session_id, *, owner, command_id):
            return False

    with tempfile.TemporaryDirectory() as root:
        old = srv.hybrid_sessions, srv.agent_run_approvals
        srv.hybrid_sessions = FakeSession()
        srv.agent_run_approvals = AgentRunApprovalStore(os.path.join(root, "approvals.json"))
        token = srv._agent_connection_context.set("local")
        try:
            request = srv.AgentHybridActionRequest(
                op="click", command_id="click-1", by="text", target="전송",
                expected_observation_id="obs-1")
            try:
                srv._require_hybrid_action_approval("session-1", request)
            except srv.HybridSessionError as exc:
                assert exc.code == "user_approval_required"
            else:
                raise AssertionError("기본 MCP 토큰이 사용자 승인을 우회했습니다")
        finally:
            srv._agent_connection_context.reset(token)
            srv.hybrid_sessions, srv.agent_run_approvals = old


def test_사람_화면_판단을_요청하면_앱_알림을_띄운다():
    import backend.server as srv

    class FakeSession:
        def decide(self, session_id, **kwargs):
            return {"status": "attention_required", "provider": "human",
                    "checkpoint_id": "check-1"}

    old_session = srv.hybrid_sessions
    old_notice = srv.app_notifier.show_approval_notice
    notices = []
    srv.hybrid_sessions = FakeSession()
    srv.app_notifier.show_approval_notice = lambda: notices.append(True)
    try:
        request = srv.AgentHybridDecideRequest(
            question="계속할까요?", choices=["계속", "중단"],
            expected_observation_id="obs-1", providers=["human"])
        result = srv.agent_hybrid_decide("session-1", request)
        assert result["provider"] == "human"
        assert notices == [True]
    finally:
        srv.hybrid_sessions = old_session
        srv.app_notifier.show_approval_notice = old_notice
