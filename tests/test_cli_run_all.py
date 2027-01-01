# SPDX-FileCopyrightText: 2026 ORNel
# SPDX-License-Identifier: GPL-3.0-only
"""밤마다 점검: 여러 매크로를 차례로 끝까지 돌리고 한 줄씩 요약한다(4차 점검 D5).

'다른 매크로 실행' 액션도 차례 실행 묶음도 없어, 작업 스케줄러에 매크로마다 따로 걸고 결과는 종료 코드로만 봤다.
"""
import agent_cli
from agent_cli import AgentClientError, run_all, run_exit_code, write_run_report


class _Client:
    def __init__(self, outcomes):
        self.outcomes = dict(outcomes)
        self.started = []
        self.notes = []

    def start_run(self, macro):
        self.started.append(macro)
        outcome = self.outcomes[macro]
        if isinstance(outcome, Exception):
            raise outcome
        return {"run_id": macro}

    def wait(self, run_id, timeout):
        assert timeout == 0                       # 차례 실행은 끝날 때까지 기다린다
        return self.outcomes[run_id]

    def notify(self, message):
        self.notes.append(message)


def test_하나가_실패해도_다음으로_가고_가장_나쁜_것을_돌려준다():
    client = _Client({"정리": {"status": "completed"}, "보고": {"status": "failed", "message": "창을 찾지 못함"},
                      "백업": {"status": "completed", "issues": {"errors": 1}}})
    result = run_all(client, ["정리", "보고", "백업"], sleep=lambda s: None)
    assert client.started == ["정리", "보고", "백업"]
    assert [r["exit_code"] for r in result["runs"]] == [0, 1, 4]
    assert result["exit_code"] == 1
    assert "3개 중 1개 끝까지" in result["summary"] and "❌ 보고: 실패" in result["summary"]
    assert "창을 찾지 못함" in result["summary"]


def test_실패하면_멈추기와_시작_못_함():
    client = _Client({"정리": AgentClientError("앱에서 매크로가 이미 실행 중입니다."), "보고": {"status": "completed"}})
    result = run_all(client, ["정리", "보고"], stop_on_fail=True, sleep=lambda s: None)
    assert client.started == ["정리"] and result["exit_code"] == 2
    assert "⛔ 정리: 시작하지 못함" in result["summary"] and "1개는 실행하지 않음" in result["summary"]


def test_종료_코드와_보고_파일(tmp_path):
    class _Args:
        command = "run-all"
    assert run_exit_code(_Args(), {"exit_code": 4}) == 4
    report = tmp_path / "밤점검.txt"
    write_run_report(str(report), "Ornel 차례 실행: 1개 중 1개 끝까지\n✅ 정리: 끝까지 실행됨(3초)")
    write_run_report(str(report), "두 번째")
    text = report.read_text(encoding="utf-8")
    assert text.count("[20") == 2 and "✅ 정리" in text


def test_명령줄이_run_all과_notify를_안다(monkeypatch):
    client = _Client({"a": {"status": "completed"}})
    monkeypatch.setattr(agent_cli, "AgentClient", lambda: client)
    code = agent_cli.main(["run-all", "a", "--notify"])
    assert code == 0 and client.notes and "1개 중 1개 끝까지" in client.notes[0]


def test_알림_보내기는_명령줄만(monkeypatch):
    import backend.server as server
    sent = []
    monkeypatch.setattr(server, "_send_notify_alert", lambda msg, include_screenshot=None: sent.append((msg, include_screenshot)))
    monkeypatch.setattr(server, "broadcast_status", lambda msg: None)
    token = server._agent_connection_context.set("claude-1")
    try:
        denied = server.agent_notify(server.AgentNotifyRequest(message="hi"))
    finally:
        server._agent_connection_context.reset(token)
    assert denied.status_code == 403 and sent == []
    token = server._agent_connection_context.set("local")
    try:
        assert server.agent_notify(server.AgentNotifyRequest(message="요약\n둘째 줄"))["status"] == "ok"
    finally:
        server._agent_connection_context.reset(token)
    assert sent == [("요약\n둘째 줄", False)]
