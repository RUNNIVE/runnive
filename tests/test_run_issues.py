# SPDX-FileCopyrightText: 2026 ORNel
# SPDX-License-Identifier: GPL-3.0-only
"""⚠️ '끝까지 돎'이 거짓말을 하지 않게 - 멈추지 않은 문제를 세어 일지·알림·AI 결과·종료 코드로 알린다(4차 점검 A2).

예전엔 기다리기 시간 초과·'실패해도 계속'·값 못 읽음이 상태줄 한 줄로만 지나가고 실행은 '끝까지 돎'이었다.
ERP가 느린 날 200행 중 40행이 저장 안 된 채 성공처럼 보였다.
"""

import os
import sys
import tempfile
import types

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from macro_core import MacroEngine  # noqa: E402


def _engine():
    engine = MacroEngine()
    engine.update_status = lambda *a, **k: None
    engine.run_issues = engine._new_run_issues()
    return engine


def test_멈추지_않은_실패는_세고_멈춘_실패는_안_센다():
    engine = _engine()
    engine._record_failure("web_failed", "버튼을 찾지 못함", outcome="계속 진행", action={"name": "전송"})
    engine._record_failure("window_not_found", "창 없음", outcome="이 액션을 건너뜀")
    engine._record_failure("bound_window_not_target", "다른 창", outcome="매크로 정지")
    summary = engine.run_issue_summary()
    assert summary["errors"] == 2 and summary["skips"] == 0
    assert summary["items"][0]["action_name"] == "전송"
    assert "버튼을 찾지 못함" in summary["items"][0]["why"]


def test_다시_시도를_고른_실패는_아직_세지_않는다():
    """다시 해서 되면 문제가 아니다 - 또 실패하면 그때의 기록(계속 진행·정지)이 센다."""
    engine = _engine()
    engine._record_failure("web_failed", "버튼을 찾지 못함", outcome=engine.ON_ERROR_OUTCOME["retry"])
    assert engine.run_issue_summary()["errors"] == 0


def test_기다리기가_시간이_지나_넘어가면_센다():
    engine = _engine()
    engine.conditions = [{"name": "저장되었습니다", "cond_type": "text", "trigger_mode": "always"}]
    engine.is_running = True
    clock = [100.0]

    def now():
        clock[0] += 1.0
        return clock[0]
    engine._now = now
    engine._check_global_duration = lambda: None
    engine._capture_for_conditions = lambda *a: (None, "", (0, 0))
    engine._evaluate_single_condition = lambda *a: False
    engine._interruptible_poll_sleep = lambda *a, **k: None
    engine._execute_trigger_block({"cond_index": 0, "timeout": 3, "timeout_unit": "s",
                                   "not_detected_action": "skip", "name": "저장 대기"})
    summary = engine.run_issue_summary()
    assert summary["skips"] == 1 and summary["errors"] == 0
    assert "저장되었습니다" in summary["items"][0]["why"] and "넘어갔습니다" in summary["items"][0]["why"]


def test_목록이_길어도_항목은_상한까지만_남기고_수는_다_센다():
    engine = _engine()
    for i in range(engine.RUN_ISSUE_ITEMS + 5):
        engine._note_run_issue("error", "x", f"{i}번째")
    summary = engine.run_issue_summary()
    assert summary["errors"] == engine.RUN_ISSUE_ITEMS + 5
    assert len(summary["items"]) == engine.RUN_ISSUE_ITEMS


def test_일지는_문제_수를_남기고_주간_요약이_센다():
    from backend.run_journal import RunJournal, build_digest, digest_text
    tmp = tempfile.mkdtemp(prefix="ornel_issues_")
    journal = RunJournal(tmp, clock=lambda: 1000.0)
    journal.begin("정산")
    entry = journal.end("done", issues={"errors": 2, "skips": 1, "items": [{"why": "버튼을 찾지 못함"}]})
    assert entry["issues"] == {"errors": 2, "skips": 1, "first": "버튼을 찾지 못함"}
    journal.begin("깨끗")
    clean = journal.end("done", issues={"errors": 0, "skips": 0, "items": []})
    assert "issues" not in clean
    digest = build_digest(start=0, end=2000, human_runs=journal.entries(0, 2000))
    assert digest["runs"]["done"] == 2 and digest["runs"]["done_with_issues"] == 1
    assert "문제 있던 1" in digest_text(digest)
    assert any("문제가 있던 실행" in s for s in digest["suggestions"])


def test_명령줄은_실패했지만_계속_간_실행을_성공으로_보지_않는다():
    import agent_cli
    args = types.SimpleNamespace(command="run", wait=True)
    assert agent_cli.run_exit_code(args, {"status": "completed"}) == 0
    assert agent_cli.run_exit_code(args, {"status": "completed", "issues": {"errors": 0, "skips": 3}}) == 0
    assert agent_cli.run_exit_code(args, {"status": "completed", "issues": {"errors": 1, "skips": 0}}) == 4
    assert agent_cli.run_exit_code(args, {"status": "completed_unverified"}) == 4
    assert agent_cli.run_exit_code(args, {"status": "failed"}) == 1


def test_끝까지_돌았지만_문제가_있으면_상태줄에_남기고_오류면_글로만_알린다(monkeypatch):
    import backend.server as server
    said, sent = [], []
    monkeypatch.setattr(server, "broadcast_status", lambda m: said.append(m))
    monkeypatch.setattr(server, "_load_notify_config", lambda: {
        "notify_on_failure": True, "telegram": {"enabled": True}, "discord": {"enabled": False}})
    monkeypatch.setattr(server, "_send_notify_alert",
                        lambda m, include_screenshot=None: sent.append((m, include_screenshot)))
    server._report_run_issues({}, {"errors": 0, "skips": 2, "items": [{"why": "안 나타남"}]})
    assert said and "시간이 지나 건너뛴 대기 2번" in said[-1]
    assert sent == [], "건너뛰기만 있으면 알림은 전송하지 않는다"
    server._report_run_issues({}, {"errors": 1, "skips": 0, "items": [{"why": "버튼을 찾지 못함"}]})
    assert sent and sent[-1][1] is False, "끝난 뒤의 스크린샷은 붙이지 않는다"
    assert "실패했지만 계속 실행한 액션 1번" in sent[-1][0]


def test_새로_만드는_기다리기는_시간이_지나면_정지가_기본이다():
    js = open(os.path.join(ROOT, "frontend", "main.js"), encoding="utf-8").read()
    # 테스터 점검 H3·H4부터 새 기다리기는 최대 대기 30초도 함께 둔다(0이면 그 정지가 일어나지 않는다).
    assert "this._fillCycleTriggerFields({ not_detected_action: 'stop', timeout: ApiClient.NEW_TRIGGER_TIMEOUT_SECONDS" in js
    assert "this._seqTriggerDraft.not_detected_action = 'stop';" in js
    assert "this._seqTriggerDraft.timeout = ApiClient.NEW_TRIGGER_TIMEOUT_SECONDS;" in js
