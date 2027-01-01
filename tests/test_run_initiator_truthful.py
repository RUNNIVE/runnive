# SPDX-FileCopyrightText: 2026 ORNel
# SPDX-License-Identifier: GPL-3.0-only
"""라운드 8: 실행 기록은 누가 시작했는지 사실대로 남긴다.

실측(2026-11-05): ⌨ 매크로 단축키로 **사람이** 시작한 실행이 AI 실행 갈래로 떨어졌다 -
  - 상태줄: "🤖 AI 에이전트가 매크로를 시작했습니다"
  - AI 활동 통계(agent_metrics)와 주간 일지의 'AI 실행'으로 세였고, 실패하면 'AI 실행 실패'로 보였다
  - 사람 실행 일지·실패 원격 알림에는 없었다(같은 매크로를 ▶로 돌리면 있다)
"""
import time

import pytest

from backend.run_journal import RunJournal, build_digest


@pytest.fixture
def server(monkeypatch, tmp_path):
    import backend.server as server
    said, metrics, verified, alerts = [], [], [], []
    monkeypatch.setattr(server, "broadcast_status", said.append)
    monkeypatch.setattr(server, "broadcast_state_update", lambda *a, **k: None)
    monkeypatch.setattr(server, "_resume_yielded_watch", lambda: None)

    class _Metrics:
        def record_run(self, run):
            metrics.append(run.get("initiator"))
    monkeypatch.setattr(server, "agent_metrics_store", _Metrics())
    monkeypatch.setattr(server, "_record_run_verification", lambda run: verified.append(run.get("initiator")))
    monkeypatch.setattr(server, "_alert_run_failure", lambda entry, failure, name=None: alerts.append((entry, failure, name)))
    journal = RunJournal(str(tmp_path))
    monkeypatch.setattr(server, "run_journal", journal)
    server._test = {"said": said, "metrics": metrics, "verified": verified, "alerts": alerts, "journal": journal}
    return server


def _run(initiator, status="completed", **extra):
    now = time.time()
    return dict({"initiator": initiator, "macro": "업무", "run_id": "abcd1234ef", "status": status, "mode": "live",
                 "started_at": now - 30, "finished_at": now}, **extra)


def _journal(server):
    return server._test["journal"].entries(0, time.time() + 10)


def test_단축키_실행은_사람이_시작한_실행으로_보인다(server):
    run = _run("hotkey")
    server._on_agent_lifecycle("started", run)
    server._on_agent_lifecycle("finished", run)
    said = " / ".join(server._test["said"])
    assert "AI" not in said and "🎹" in said, said   # 16차부터 단축키 아이콘은 🎹(⌨는 명령 복사와 겹쳤다)
    assert server._test["metrics"] == [] and server._test["verified"] == [], "AI 활동 통계에 추가했다"
    [entry] = _journal(server)
    assert entry["initiator"] == "사용자(단축키)" and entry["outcome"] == "done" and entry["macro"] == "업무"


def test_단축키_실행이_실패하면_일지와_실패_알림에_남는다(server):
    run = _run("hotkey", "failed", failure={"message": "창을 찾을 수 없습니다", "action_name": "저장 누르기"})
    server._on_agent_lifecycle("finished", run)
    [entry] = _journal(server)
    assert entry["outcome"] == "failed" and "창을 찾을 수 없습니다" in entry["why"]
    [(alert_entry, failure, name)] = server._test["alerts"]
    assert name == "업무" and failure["why"] and failure["action_name"] == "저장 누르기"


def test_AI_실행은_그대로_AI_통계에만_남는다(server):
    server._on_agent_lifecycle("finished", _run(None))
    assert server._test["metrics"] == [None] and _journal(server) == []
    assert any("AI 에이전트" in m for m in server._test["said"])


def test_리허설은_일지에_남기지_않는다(server):
    server._on_agent_lifecycle("finished", _run("hotkey", mode="rehearsal"))
    assert _journal(server) == []


def test_주간_일지는_단축키_실행을_사람_실행으로_센다(server):
    server._on_agent_lifecycle("finished", _run("hotkey", "failed", failure={"message": "정지"}))
    digest = build_digest(start=0, end=time.time() + 10, human_runs=_journal(server), agent_runs=[])
    assert digest["runs"]["total"] == 1 and digest["runs"]["failed"] == 1
    assert digest["ai_runs"]["total"] == 0


def test_끝난_뒤_한_줄은_열려_있는_실행을_덮지_않는다(tmp_path):
    """'비켜 주는 감시'가 ▶로 도는 중에 단축키 실행이 끼어들어 끝나도 감시의 줄이 남는다."""
    journal = RunJournal(str(tmp_path))
    journal.begin("감시")
    journal.record_finished("업무", initiator="사용자(단축키)", started_at=time.time() - 5, ended_at=time.time(),
                            outcome="done")
    journal.end("stopped", stopped_by="F10")
    names = [(e["macro"], e["outcome"]) for e in journal.entries(0, time.time() + 10)]
    assert names == [("업무", "done"), ("감시", "stopped")]
