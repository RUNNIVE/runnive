# SPDX-FileCopyrightText: 2026 ORNel
# SPDX-License-Identifier: GPL-3.0-only
"""명령줄·예약 작업의 시작이 다른 실행 때문에 막히면 흔적을 남긴다(4차 점검 D1).

예전엔 하루 종일 켜 둔 감시 매크로 때문에 밤 예약 작업이 "이미 실행 중"으로 거절돼도 일지·알림이 없었다.
"""
import backend.server as server
from backend.agent_runtime import AgentRuntimeError
from backend.run_journal import RunJournal, build_digest, digest_text


def test_일지에_시작_못_함을_남기되_실행으로는_세지_않는다(tmp_path):
    journal = RunJournal(str(tmp_path), clock=lambda: 1000.0)
    journal.begin("감시")
    journal.end("done")
    journal.record_refused("정산.json", "앱에서 매크로가 이미 실행 중입니다.")
    entries = journal.entries(0, 2000)
    assert [e["outcome"] for e in entries] == ["done", "refused"]
    digest = build_digest(start=0, end=2000, human_runs=entries)
    assert digest["runs"]["total"] == 1 and digest["runs"]["refused"] == 1
    assert any("시작하지 못한" in s and "정산.json" in s for s in digest["suggestions"])
    assert "시작 못 함 1" in digest_text(digest)


def _capture(monkeypatch, connection):
    seen = {"journal": [], "status": [], "alert": []}
    monkeypatch.setattr(server.run_journal, "record_refused", lambda m, why: seen["journal"].append((m, why)))
    monkeypatch.setattr(server, "broadcast_status", seen["status"].append)
    monkeypatch.setattr(server, "_send_notify_alert", lambda msg, include_screenshot=None: seen["alert"].append(msg))
    token = server._agent_connection_context.set(connection)
    return seen, token


def test_명령줄의_거절은_일지와_알림에_남는다(monkeypatch):
    seen, token = _capture(monkeypatch, "local")
    try:
        server._note_refused_start("정산.json", AgentRuntimeError("run_conflict", "앱에서 매크로가 이미 실행 중입니다.", 409))
    finally:
        server._agent_connection_context.reset(token)
    assert seen["journal"] == [("정산.json", "앱에서 매크로가 이미 실행 중입니다.")]
    assert "정산.json" in seen["status"][0] and seen["alert"]


def test_AI_연결의_거절이나_다른_오류는_남기지_않는다(monkeypatch):
    seen, token = _capture(monkeypatch, "claude-1")
    try:
        server._note_refused_start("a", AgentRuntimeError("run_conflict", "x", 409))
    finally:
        server._agent_connection_context.reset(token)
    seen2, token = _capture(monkeypatch, "local")
    try:
        server._note_refused_start("a", AgentRuntimeError("invalid_macro", "x", 400))
    finally:
        server._agent_connection_context.reset(token)
    assert seen["journal"] == [] and seen2["journal"] == []
