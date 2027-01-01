# SPDX-FileCopyrightText: 2026 ORNel
# SPDX-License-Identifier: GPL-3.0-only
"""⏰ 서머타임(4차 점검 A4) - 영어권 사용자의 '매일 01:30'이 가을에 두 번 돌고, 봄의 '02:30'은 틀린 이유로 놓쳤다.

한국·일본에는 서머타임이 없어 이 PC에서는 '없는 시각'을 만들 수 없다 - 그 판정(_dst_gap_seconds)만 바꿔 끼워 본다.
"""
from datetime import datetime, timedelta

import macro_core
from macro_core import MacroEngine


def _engine(clock):
    notices = []
    engine = MacroEngine(update_status_callback=notices.append)
    engine.is_running = True
    engine._time_watch = {}
    engine._precise_spin_wait = lambda s: None
    engine._get_effective_now = lambda cond: clock["now"]
    return engine, notices


def _daily(at):
    return {"cond_type": "time", "time_mode": "daily", "name": "보고서", "scheduled_time": at}


def _check(engine, cond):
    return engine._evaluate_single_condition(cond, None, "")


def test_가을에_같은_시각이_두_번_와도_한_번만_돈다():
    target = datetime(2026, 11, 1, 1, 30, 0)
    clock = {"now": target - timedelta(minutes=5)}
    engine, _ = _engine(clock)
    cond = _daily("01:30:00")
    assert _check(engine, cond) is False
    clock["now"] = target + timedelta(seconds=0.5)
    assert _check(engine, cond) is True                       # 첫 번째 01:30
    clock["now"] = target - timedelta(minutes=10)             # 시계가 한 시간 뒤로 돌아갔다(벽시계는 다시 01:20)
    assert _check(engine, cond) is False
    clock["now"] = target + timedelta(seconds=0.5)            # 두 번째 01:30
    assert _check(engine, cond) is False, "같은 회차를 또 실행됐다 - 보고서가 두 번 나간다"


def test_봄에_없는_시각은_뛰어넘은_뒤_한_번_돌고_이유를_바르게_말한다(monkeypatch):
    target = datetime(2026, 3, 8, 2, 30, 0)                   # 미국: 02:00~03:00이 없다
    monkeypatch.setattr(macro_core, "_dst_gap_seconds", lambda dt: 3600 if dt == target else 0)
    clock = {"now": datetime(2026, 3, 8, 1, 55, 0)}
    engine, notices = _engine(clock)
    cond = _daily("02:30:00")
    assert _check(engine, cond) is False
    clock["now"] = datetime(2026, 3, 8, 3, 0, 1)              # 01:59:59 다음이 03:00:00
    assert _check(engine, cond) is True
    assert any("서머타임" in str(m) for m in notices), notices
    assert not any("다른 액션이 끝나지 않아" in str(m) for m in notices), notices
    clock["now"] = datetime(2026, 3, 8, 3, 0, 2)
    assert _check(engine, cond) is False                      # 한 번만


def test_이_PC처럼_서머타임이_없으면_없는_시각도_없다():
    assert macro_core._dst_gap_seconds(datetime(2026, 3, 8, 2, 30)) in (0, 3600)
    assert macro_core._dst_gap_seconds(datetime(2026, 10, 24, 9, 0)) == 0
