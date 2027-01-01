# SPDX-FileCopyrightText: 2026 ORNel
# SPDX-License-Identifier: GPL-3.0-only
"""3차: 실행 결과는 사실대로 - 단계가 할 일을 못 했으면 '끝까지 돎'으로 끝나지 않는다.

예전엔 없는 프로그램을 '실행'하는 단계가 실패해도 상태줄 한 줄만 지나가고, 실행 일지·원격 알림·AI 결과·명령줄 종료
코드는 모두 '성공'이었다. 뒤따르는 글자 입력은 엉뚱한 창으로 갔다(실측). 닫을 창을 못 찾음, 계산 실패, 텍스트 가공 실패,
빈 경로, 설정이 잘못돼 기본값으로 돈 것도 같았다. 상태줄만 남기는 자리 약 150곳을 프로그램으로 세어 나눴다:
단계 실패 36곳은 실패로 기록하고 '실패하면'을 따르며, 설정 문제 82곳은 '확인할 것'에 경고로 남긴다.
"""
import os

import pytest

from macro_core import MacroEngine, MacroTriggerException
from backend.run_journal import issue_parts

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def _engine():
    engine = MacroEngine()
    engine.update_status = lambda _m: None
    engine.is_running = True
    engine.run_issues = engine._new_run_issues()
    engine.failures = []
    engine.failure_callback = engine.failures.append
    return engine


def _run_action(engine, **fields):
    aid = engine._create_action_entry("single", [(1, 1)])
    engine.actions[aid].update(fields, wait_time=0)
    engine._execute_single_action(engine.actions[aid])
    return engine.actions[aid]


@pytest.mark.parametrize("fields, word", [
    ({"type": "launch", "name": "메모장 열기", "path": r"C:\없는폴더_ornel_test\없는프로그램.exe"}, "실행 실패"),
    ({"type": "launch", "name": "빈 실행", "path": ""}, "경로가 비어"),
    ({"type": "close_window", "name": "창 닫기"}, "제목이나 프로그램 이름"),
    ({"type": "notify", "name": "알림", "message": ""}, "문구가 비어"),
    ({"type": "browser", "name": "웹", "op": "없는동작"}, "알 수 없는 브라우저 동작"),
    ({"type": "process_ctl", "name": "종료", "op": "kill", "process_name": ""}, "이름이 비어"),
])
def test_할_일을_못_한_단계는_실패로_남고_흐름은_그대로다(fields, word):
    engine = _engine()
    _run_action(engine, **fields)
    assert engine.is_running, "'실패하면' 칸이 없는 액션은 예전처럼 다음 단계로 간다"
    assert engine.run_issues["errors"] == 1, engine.run_issues
    (failure,) = engine.failures
    assert word in failure["why"] and failure["outcome"] == "계속 진행"
    assert failure["kind"] == f"{fields['type']}_failed"


def test_실패하면_멈추기로_정해_두면_멈춘다():
    engine = _engine()
    with pytest.raises(MacroTriggerException):
        _run_action(engine, type="launch", name="반드시 열기", path="", on_error="stop")
    assert engine.is_running is False
    assert engine.failures[0]["outcome"] == "매크로 정지"


def test_닫을_창_찾기에서_멈추면_찾기_실패로_한_번_더_세지_않는다(monkeypatch):
    """창 찾기를 감싼 try가 '멈추기' 신호를 삼켜 '닫을 창을 찾지 못했습니다'로 다시 기록하던 자리."""
    engine = _engine()
    with pytest.raises(MacroTriggerException):
        _run_action(engine, type="close_window", name="닫기", on_error="stop")
    assert len(engine.failures) == 1 and "제목이나 프로그램 이름" in engine.failures[0]["why"]


def test_이미_꺼진_프로그램_끝내기는_예전처럼_건너뛴다():
    engine = _engine()
    _run_action(engine, type="process_ctl", name="종료", op="kill", process_name="ornel_없는프로그램.exe")
    assert engine.run_issues["errors"] == 0 and engine.failures == []


def test_설정_문제는_경고로_한_실행에_한_번만_센다():
    engine = _engine()
    engine._notified_once_keys = set()
    for _ in range(3):
        engine._warn_step("'대기'의 고정 대기 시간이 잘못되어 엔진 기본값을 사용합니다", ValueError("x"), once_key="wait:대기")
    assert engine.run_issues["warnings"] == 1 and engine.failures == []
    (item,) = engine.run_issues["items"]
    assert item["severity"] == "warn" and "기본값" in item["why"]


def test_실행_중이_아니면_경고를_세지_않는다():
    """편집 중 미리보기·끝난 뒤 정리에서 나는 알림이 지난 실행의 '확인할 것'에 붙으면 안 된다."""
    engine = _engine()
    engine.is_running = False
    engine._warn_step("설정 문제", ValueError("x"))
    assert engine.run_issues["warnings"] == 0


def test_실제_설정_문제가_경고로_남는다():
    engine = _engine()
    engine._notified_once_keys = set()
    engine._calculate_action_wait_time({"name": "대기", "interval_mode": "fixed", "interval": "abc"}, 0)
    assert engine.run_issues["warnings"] == 1, engine.run_issues


# ---------------------------------------------------------------- 결과 문구는 한 곳에서

def test_경고를_모두_하나를_고른_클릭이라_부르지_않는다():
    skipped = {"warnings": 1, "items": [{"severity": "warn", "kind": "for_each_skipped", "why": "목록이 비어"}]}
    assert issue_parts(skipped) == ["참고할 경고 1개"]
    ambiguous = {"warnings": 2, "items": [{"severity": "warn", "kind": "ambiguous_target"}] * 2}
    assert issue_parts(ambiguous) == ["같은 대상이 여러 곳이라 하나를 선택한 클릭 2번"]
    mixed = {"errors": 1, "skips": 2, "warnings": 2,
             "items": [{"severity": "warn", "kind": "ambiguous_target"}, {"severity": "warn", "kind": "pc_slept"}]}
    assert issue_parts(mixed) == ["실패했지만 계속 실행한 액션 1번", "시간이 지나 건너뛴 대기 2번", "참고할 경고 2개"]
    assert issue_parts({}) == [] and issue_parts(None) == []


def test_결과_문구를_따로_만드는_곳이_없다():
    """상태줄·원격 알림(server)·AI 결과(agent_runtime)·명령줄(agent_cli)이 따로 적다가 어긋났다."""
    for rel in ("backend/server.py", "backend/agent_runtime.py", "agent_cli.py"):
        with open(os.path.join(ROOT, rel), encoding="utf-8") as handle:
            text = handle.read()
        assert "하나를 선택한 클릭" not in text and "실패했지만 계속 실행한 액션 {" not in text, rel
        assert "issue_parts(" in text, rel


def test_명령줄_한_줄에도_경고가_나온다():
    import agent_cli
    line = agent_cli.run_summary_line("주문", {"status": "completed", "issues": {
        "errors": 1, "warnings": 1, "items": [{"severity": "warn", "kind": "setting_problem"}]}},
        agent_cli.RUN_NEEDS_CHECK, 3)
    assert "실패했지만 계속 실행한 액션 1번" in line and "참고할 경고 1개" in line


def test_도움말():
    with open(os.path.join(ROOT, "frontend", "index.html"), encoding="utf-8") as handle:
        html = handle.read()
    assert "실패했지만 계속 실행한 액션" in html and "참고할 경고" in html
