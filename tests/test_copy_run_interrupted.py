# SPDX-FileCopyrightText: 2026 ORNel
# SPDX-License-Identifier: GPL-3.0-only
"""🎹 단축키·⏰ 다시 켠 예약 실행도 앱이 꺼지면 '끝나지 못함'으로 남는다(2026-11-26 디버깅).

실측: 이 실행들(엔진 사본)은 끝날 때만 일지에 적었다 -
- 도는 중에 정전·강제 종료로 앱이 꺼지면 일지에 아무 흔적이 없었다(▶ 실행은 다음에 켤 때 '끝나지 못함').
- Windows 종료·업데이트로 닫히면 닫기 정리가 실행을 멈춰 '직접 정지'로 남았고, 다음에 켤 때 안내도 없었다.
도움말은 "앱이 꺼져 끝나지 못한 실행은 다음에 켜면 알리고 주간 일지에 '끝나지 못함'으로 남는다"고 약속한다.
진짜 실행·입력은 내지 않는다. 일지는 시험 폴더에만 쓴다.
"""
import json
import os
import time

import pytest

from backend.run_journal import RunJournal


@pytest.fixture
def server(monkeypatch, tmp_path):
    import backend.server as server
    said = []
    monkeypatch.setattr(server, "broadcast_status", said.append)
    monkeypatch.setattr(server, "broadcast_state_update", lambda *a, **k: None)
    monkeypatch.setattr(server, "_resume_yielded_watch", lambda: None)
    monkeypatch.setattr(server, "_show_desktop_notification", lambda *a, **k: None)
    monkeypatch.setattr(server, "_alert_run_failure", lambda *a, **k: None)
    monkeypatch.setattr(server, "SESSION_END_NOTE_PATH", str(tmp_path / "session_end_note.json"))
    journal = RunJournal(str(tmp_path))
    monkeypatch.setattr(server, "run_journal", journal)
    server._SESSION_ENDING.clear()
    yield server, journal, said, tmp_path
    server._SESSION_ENDING.clear()


def _run(initiator, status="running", run_id="abcd1234ef", **extra):
    return dict({"initiator": initiator, "macro": "주문 입력", "run_id": run_id, "status": status, "mode": "live",
                 "started_at": time.time() - 30}, **extra)


def _lines(journal):
    return [(e["outcome"], e["initiator"]) for e in journal.entries(0, time.time() + 10)]


@pytest.mark.parametrize("initiator,label", [("hotkey", "사용자(단축키)"),
                                             ("schedule_resume", "사용자(로그인 뒤 예약 다시 켜기)")])
def test_도는_중에_앱이_꺼지면_다음에_켤_때_끝나지_못함으로_남는다(server, initiator, label):
    srv, journal, said, folder = server
    srv._on_agent_lifecycle("started", _run(initiator))
    assert os.path.exists(journal.copies_path), "시작했다는 표시가 디스크에 없다 - 꺼지면 흔적이 사라진다"
    # 정전: 끝 보고 없이 앱이 꺼졌다 → 다음에 켤 때 새 일지 객체가 확인한다
    srv.run_journal = RunJournal(str(folder))

    class _Eng:
        def load_resume_point(self):
            return None
    srv._recover_interrupted_run(_Eng())
    assert _lines(srv.run_journal) == [("interrupted", label)]
    assert any("주문 입력" in line and "끝나지 못했습니다" in line and "▶" not in line for line in said), said
    assert not os.path.exists(journal.copies_path)


def test_정상으로_끝나면_표시를_지우고_다음에_켜도_거짓_안내가_없다(server):
    srv, journal, said, folder = server
    srv._on_agent_lifecycle("started", _run("hotkey"))
    srv._on_agent_lifecycle("finished", _run("hotkey", "completed", finished_at=time.time()))
    assert not os.path.exists(journal.copies_path)
    assert RunJournal(str(folder)).recover_interrupted_copies() == []
    assert _lines(journal) == [("done", "사용자(단축키)")]


def test_Windows_종료로_닫히면_직접_정지가_아니라_끝나지_못함이다(server):
    srv, journal, said, folder = server
    srv._on_agent_lifecycle("started", _run("hotkey"))
    srv.prepare_for_session_end()
    # 닫기 정리가 이어서 실행을 멈춘다 - 그 '정지' 보고가 일지를 덮으면 안 된다
    srv._on_agent_lifecycle("finished", _run("hotkey", "stopped", finished_at=time.time()))
    assert _lines(journal) == [("interrupted", "사용자(단축키)")]
    with open(srv.SESSION_END_NOTE_PATH, encoding="utf-8") as handle:
        note = json.load(handle)
    assert note["macro"] == "주문 입력" and note["resumable"] is False
    said.clear()
    srv._announce_quiet_launch()
    assert any("주문 입력" in line and "정지한 위치를 저장하지 않습니다" in line for line in said), said


def test_다음에_켤_때_확인보다_새_실행이_먼저_시작돼도_지난번_것이_남는다(server):
    srv, journal, said, folder = server
    srv._on_agent_lifecycle("started", _run("hotkey", run_id="old0000001"))
    reopened = RunJournal(str(folder))                     # 꺼졌다 켜짐
    reopened.begin_copy("new0000002", "아침 예약", initiator="사용자(로그인 뒤 예약 다시 켜기)")
    recovered = reopened.recover_interrupted_copies()
    assert [e["macro"] for e in recovered] == ["주문 입력"]
    assert [e["macro"] for e in reopened.open_copies()] == ["아침 예약"]
    assert os.path.exists(reopened.copies_path), "지금 진행 중인 실행의 표시까지 삭제했다"


def test_리허설은_표시하지_않는다(server):
    srv, journal, said, folder = server
    srv._on_agent_lifecycle("started", _run("hotkey", mode="rehearsal"))
    assert not os.path.exists(journal.copies_path)


def test_시작하지_못하고_끝난_실행도_예전처럼_한_줄_남는다(server):
    srv, journal, said, folder = server
    srv._on_agent_lifecycle("finished", _run("hotkey", "failed", failure={"message": "창 없음"},
                                             finished_at=time.time()))
    assert _lines(journal) == [("failed", "사용자(단축키)")]


def test_재생_실행은_예전처럼_멈춘_자리부터_이어_가기를_권한다(server):
    srv, journal, said, folder = server
    journal.begin("정산")
    srv.prepare_for_session_end()
    said.clear()
    srv._announce_quiet_launch()
    assert any("▶를 누르면 정지한 위치부터" in line for line in said), said
