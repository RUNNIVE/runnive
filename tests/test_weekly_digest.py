# SPDX-FileCopyrightText: 2026 ORNel
# SPDX-License-Identifier: GPL-3.0-only
"""📅 실행 일지와 주간 일지.

지키는 것:
  - 사람의 실제 실행만 한 줄씩(끝까지/실패/직접 정지, 실패 이유는 짧게·비밀 가림). 시작 못 한 실행은 안 남긴다.
  - 한 주는 이 PC 시각 월요일 0시부터 7일. 그 주의 사람 실행·AI 실행·AI 판단만 센다.
  - 같은 이유로 여러 번 멈춘 곳, 늘 같은 답인 판단을 '해 볼 일'로 알려 준다.
"""
import datetime as dt
import json
import tempfile

from backend.run_journal import RunJournal, build_digest, digest_text, week_range


def _ts(y, m, d, h=12):
    return dt.datetime(y, m, d, h).timestamp()


def test_한_주는_월요일부터_7일():
    start, end = week_range(_ts(2026, 10, 17))         # 토요일
    assert dt.datetime.fromtimestamp(start) == dt.datetime(2026, 10, 12)
    assert end - start == 7 * 86400
    last, _ = week_range(_ts(2026, 10, 17), 1)
    assert dt.datetime.fromtimestamp(last) == dt.datetime(2026, 10, 5)


def test_실행_일지는_결과와_짧은_이유를_남기고_비밀을_가린다():
    folder = tempfile.mkdtemp()
    now = [_ts(2026, 10, 13)]
    journal = RunJournal(folder, scrub=lambda v: str(v).replace("pw123", "***"), clock=lambda: now[0])
    journal.begin("정리")
    now[0] += 60
    journal.end("failed", why="로그인   실패 pw123")
    journal.begin("정리")
    journal.discard()                                      # 시작 못 함
    assert journal.end("done") is None
    (entry,) = journal.entries(*week_range(now[0]))
    assert entry["outcome"] == "failed" and entry["why"] == "로그인 실패 ***" and entry["ended_at"] - entry["started_at"] == 60
    assert journal.entries(*week_range(now[0], 1)) == []


def test_주간_일지는_자주_멈춘_곳과_굳혀도_될_판단을_알려_준다():
    start, end = week_range(_ts(2026, 10, 17))
    t = _ts(2026, 10, 14)
    human = [{"macro": "정리", "started_at": t, "ended_at": t + 120, "outcome": "failed", "why": "창을 찾지 못함"},
             {"macro": "정리", "started_at": t + 500, "ended_at": t + 560, "outcome": "failed", "why": "창을 찾지 못함"},
             {"macro": "보고", "started_at": t + 900, "ended_at": t + 960, "outcome": "done"}]
    agent = [{"workflow_id": "보고.ams", "status": "failed", "failure_category": "timeout", "started_at": t},
             {"workflow_id": "보고.ams", "status": "done", "started_at": _ts(2026, 10, 1), "decision_count": 9}]
    slots = [{"macro": "보고", "condition": "팝업", "answers": [
        {"at": t + i, "executor": "human", "kind": "boolean", "value": True, "label": "예"} for i in range(6)]}]
    d = build_digest(start=start, end=end, human_runs=human, agent_runs=agent, judgment_slots=slots,
                     executor_labels={"human": "사용자"})
    assert d["runs"] == {"done": 1, "failed": 2, "stopped": 0, "total": 3, "minutes": 4.0, "done_with_issues": 0, "timed_out": 0, "interrupted": 0,
                         "refused": 0, "stopped_by": {}}
    assert d["top_failures"][0] == {"macro": "정리", "why": "창을 찾지 못함", "count": 2}
    assert d["ai_runs"]["total"] == 1                       # 지난달 실행은 빼고
    assert d["judgments"] == {"total": 6, "by_executor": {"사용자": 6},
                              "graduation_ready": [{"macro": "보고", "condition": "팝업", "recent": 6}]}
    assert any("2번 정지했습니다" in s for s in d["suggestions"]) and any("📌" in s for s in d["suggestions"])
    text = digest_text(d)
    assert "실행 3번" in text and "창을 찾지 못함" in text


def test_실행이_없는_주():
    start, end = week_range(_ts(2026, 10, 17))
    d = build_digest(start=start, end=end, human_runs=[])
    assert d["runs"]["total"] == 0 and d["suggestions"] == ["이번 주에는 실행 기록이 없습니다."]


def test_대기_시간_초과는_직접_정지로_세지_않는다():
    start, end = week_range(_ts(2026, 10, 17))
    runs = [{"macro": "주문", "outcome": "stopped", "stopped_by": who, "started_at": start + i, "ended_at": start + i + 1}
            for i, who in enumerate(["대기 시간 초과"] * 4 + ["F10"])]
    d = build_digest(start=start, end=end, human_runs=runs)
    assert (d["runs"]["stopped"], d["runs"]["timed_out"], d["runs"]["stopped_by"]) == (1, 4, {"F10": 1})
    assert "직접 정지 1 (F10 1) · 대기 시간 초과로 정지 4" in digest_text(d)
    assert not any("직접 세운" in s for s in d["suggestions"])


def test_서버는_실제_실행의_끝을_일지에_남긴다(monkeypatch, tmp_path):
    import backend.server as srv
    from macro_core import MacroEngine
    journal = RunJournal(str(tmp_path))
    monkeypatch.setattr(srv, "run_journal", journal)
    monkeypatch.setattr(srv, "engine", MacroEngine())
    monkeypatch.setattr(srv, "_USER_STOP_AT", 0.0)
    journal.begin("정리")
    srv.engine.last_failure = {"why": "창 없음", "outcome": "매크로 정지", "dry_run": False}
    srv._settle_run_journal()
    srv._settle_run_journal()                               # 두 번 불려도 한 줄
    journal.begin("정리")
    srv.engine.last_failure = None
    monkeypatch.setattr(srv, "_USER_STOP_AT", journal.started_at() + 1)
    srv._settle_run_journal()
    lines = [json.loads(l) for l in (tmp_path / "run_journal.jsonl").read_text(encoding="utf-8").splitlines()]
    assert [l["outcome"] for l in lines] == ["failed", "stopped"]
    digest = srv.weekly_digest(0)
    assert digest["runs"]["total"] == 2 and "text" in digest
