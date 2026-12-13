# SPDX-FileCopyrightText: 2026 ORNel
# SPDX-License-Identifier: GPL-3.0-only
"""⏰ 시간 조건이 1초 창을 놓쳐도 그 회차를 잃지 않는다 (3차 점검 U9).

예전 조건은 정한 시각 직후 1초에만 참이라, 그때 엔진이 다른 일(같은 차례의 캡처·전체 화면 글자 읽기·긴 대기)을
하고 있으면 그 회차가 말없이 지나갔다. 지키는 것:
  - 그 시각 전부터 지켜보던 실행이면 3분 안에서 한 번 늦게 걸린다(회차마다 한 번)
  - 늦게 시작한 실행은 지난 회차를 곧바로 실행하지 않는다(예전과 같다)
  - 3분보다 늦으면 놓쳤다고 남긴다(한 번만)
  - 1초 창 안에서 잡으면 예전과 같고, 늦게 잡기가 겹쳐 두 번 걸리지 않는다
"""
from datetime import datetime, timedelta

import macro_core
from macro_core import MacroEngine

TARGET = datetime(2026, 10, 18, 9, 0, 0)


def _engine(clock):
    notices = []
    engine = MacroEngine(update_status_callback=notices.append)
    engine.is_running = True
    engine._time_watch = {}
    engine._precise_spin_wait = lambda s: None
    engine._get_effective_now = lambda cond: clock["now"]
    return engine, notices


def _daily(name="매일 9시"):
    return {"cond_type": "time", "time_mode": "daily", "name": name, "scheduled_time": "09:00:00"}


def _check(engine, cond):
    return engine._evaluate_single_condition(cond, None, "")


def test_지켜보던_실행은_늦게라도_한_번_걸린다():
    clock = {"now": TARGET - timedelta(minutes=5)}
    engine, notices = _engine(clock)
    cond = _daily()
    assert _check(engine, cond) is False                     # 9시 전부터 지켜본다
    clock["now"] = TARGET + timedelta(seconds=40)            # 1초 창을 놓쳤다(다른 단계가 돌고 있었다)
    assert _check(engine, cond) is True
    assert any("40초 늦게" in str(m) for m in notices), notices
    clock["now"] = TARGET + timedelta(seconds=41)
    assert _check(engine, cond) is False                     # 같은 회차는 한 번만


def test_늦게_시작한_실행은_지난_회차를_곧바로_실행하지_않는다():
    clock = {"now": TARGET + timedelta(seconds=30)}
    engine, _ = _engine(clock)
    assert _check(engine, _daily()) is False


def test_한도보다_늦으면_놓쳤다고_한_번_남긴다():
    clock = {"now": TARGET - timedelta(seconds=10)}
    engine, notices = _engine(clock)
    cond = _daily()
    _check(engine, cond)
    clock["now"] = TARGET + timedelta(seconds=macro_core.TIME_CATCHUP_SECONDS + 5)
    assert _check(engine, cond) is False
    clock["now"] += timedelta(seconds=1)
    assert _check(engine, cond) is False
    missed = [m for m in notices if "놓쳤습니다" in str(m)]
    assert len(missed) == 1 and "내일 같은 시각" in str(missed[0]), notices


def test_1초_창에서_잡으면_늦게_잡기가_겹치지_않는다():
    clock = {"now": TARGET - timedelta(seconds=3)}
    engine, notices = _engine(clock)
    cond = _daily()
    _check(engine, cond)
    clock["now"] = TARGET + timedelta(seconds=0.2)
    assert _check(engine, cond) is True                       # 예전과 같은 정시 발동
    clock["now"] = TARGET + timedelta(seconds=20)
    assert _check(engine, cond) is False
    assert not [m for m in notices if "늦게" in str(m) or "놓쳤" in str(m)], notices


def test_한_번만_예약도_지켜보던_중이면_이미_지났다고_하지_않는다():
    clock = {"now": TARGET - timedelta(seconds=5)}
    engine, notices = _engine(clock)
    cond = {"cond_type": "time", "time_mode": "once", "name": "한번", "scheduled_date": "2026-10-18",
            "scheduled_time": "09:00:00"}
    _check(engine, cond)
    clock["now"] = TARGET + timedelta(seconds=15)
    assert _check(engine, cond) is True
    assert not [m for m in notices if "이미 지났습니다" in str(m)], notices
