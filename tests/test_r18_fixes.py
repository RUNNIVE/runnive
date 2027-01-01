# SPDX-FileCopyrightText: 2026 ORNel
# SPDX-License-Identifier: GPL-3.0-only
"""처음 쓰는 사람 시험 18차(2026-11-23) 엔진 쪽 - 리허설이 무엇을 묻고 무엇을 말하는지.

a: 30초 기다리는 글자 조건의 리허설 질문이 "텍스트 조건: '전송 완료'"뿐이라 어느 창인지, '아니오'가 무엇인지 짐작했다.
b: 앞 줄에서 메모장을 여는 매크로인데 "현재 지정한 창이 없습니다"가 경고처럼 읽혔다.
실제 화면·입력은 쓰지 않는다.
"""
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

import macro_core
from macro_core import MacroEngine


def _engine():
    events = []
    engine = MacroEngine()
    engine.update_status = lambda _m: None
    engine.dry_run_event_callback = events.append
    engine.dry_run = True
    engine.is_running = True
    engine._rehearsal_binding_noted = set()
    return engine, events


def _messages(events):
    return [str((e or {}).get("message") or "") for e in events]


def test_글자_조건_설명에_찾을_창이_나온다():
    engine, _ = _engine()
    cond = {"cond_type": "text", "texts": ["전송 완료"], "search_window": {"title_pattern": "메모장"}}
    assert "‘메모장’ 창 안" in engine._describe_condition_for_dry_run(cond)
    assert "창 안" not in engine._describe_condition_for_dry_run({"cond_type": "text", "texts": ["전송 완료"]})


def test_기다리는_줄의_리허설_질문은_예_아니오가_무엇인지_말한다():
    engine, _ = _engine()
    asked = []
    engine._dry_run_ask_condition = lambda cond, note="": asked.append(note) or None
    cond = {"cond_type": "text", "texts": ["전송 완료"]}
    engine._dry_run_check_trigger(cond, {"timeout": 30, "timeout_unit": "s"})
    assert "최대 30초 대기하는 항목" in asked[-1] and "끝까지(30초) 맞지 않았다고" in asked[-1]
    engine._dry_run_check_trigger(cond, {"check_once": True, "timeout": 30})
    assert "지금 한 번 확인합니다" in asked[-1]
    engine._dry_run_check_trigger(cond, {"timeout": 0})
    assert "최대 대기가 0이라" in asked[-1] and "리허설을 종료합니다" in asked[-1]
    # 시간 조건은 원래의 시간 안내를 쓴다(덮어쓰지 않는다)
    engine._dry_run_check_trigger({"cond_type": "time", "scheduled_time": "09:00"}, {"timeout": 30})
    assert asked[-1] == ""


def test_앞에서_프로그램을_열면_창이_없어도_경고가_아니다(monkeypatch):
    engine, events = _engine()
    monkeypatch.setattr(macro_core, "windows_matching_binding", lambda wb: [])
    cycle = {"name": "메모 사용", "window_binding": {"enabled": True, "title_pattern": "메모장"}}
    engine._rehearsal_launched = True
    engine._bind_cycle_window(cycle)
    line = [m for m in _messages(events) if "창 안에서" in m][-1]
    assert "✅ 앞에서 프로그램을 여니" in line, line
    engine._rehearsal_binding_noted = set()
    engine._rehearsal_launched = False
    events.clear()
    engine._bind_cycle_window(cycle)
    line = [m for m in _messages(events) if "창 안에서" in m][-1]
    assert "⚠️ 현재 지정한 창이 없습니다" in line, line
