# SPDX-FileCopyrightText: 2026 ORNel
# SPDX-License-Identifier: GPL-3.0-only
"""⏰ 시간 조건이 **이미 지난 시각**을 기다릴 때 CPU를 태우던 문제.

`_next_poll_delay`는 목표가 코앞이면 간격을 0으로 줄여 정확한 순간을 놓치지 않는다.
그런데 판단이 `remaining <= 0.05` 하나뿐이라, **한참 지나간** 시각도 같은 가지로 들어와
간격 0을 받았다. 폴링 루프가 쉬지 않고 돈다.

이상한 설정이 아니라 아주 평범한 경우가 그렇다: **"매일 09시" 트리거를 10시에 시작**하면
자정까지 CPU 한 코어를 태운다. 실측으로 0.5초에 84,500번 확인했다(정상은 10번).
"""
import os
import tempfile
from datetime import datetime, timedelta

os.environ.setdefault("ORNEL_DATA_DIR", os.path.join(tempfile.gettempdir(), "ornel_tests"))

from macro_core import MacroEngine

NOW = datetime(2026, 8, 23, 14, 30, 0)


def _engine():
    notices = []
    engine = MacroEngine(update_status_callback=notices.append)
    engine.is_running = True
    engine._precise_spin_wait = lambda s: None
    engine._get_effective_now = lambda cond: NOW
    return engine, notices


def _daily(time_str, name="매일"):
    return {"cond_type": "time", "time_mode": "daily", "name": name,
            "scheduled_time": time_str}


def _once(date_str, time_str, name="한번"):
    return {"cond_type": "time", "time_mode": "once", "name": name,
            "scheduled_date": date_str, "scheduled_time": time_str}


def test_이미_지난_시각은_쉬지_않고_돌지_않는다():
    engine, _ = _engine()
    # "매일 09시"를 14시 30분에 보고 있는 상황 - 내일까지 기다린다
    assert engine._next_poll_delay(_daily("09:00:00")) >= 0.5, \
        "지나간 시각인데 간격 0으로 돈다 - 자정까지 CPU를 태운다"
    assert engine._next_poll_delay(_once("2020-01-01", "09:00:00")) >= 0.5


def test_목표가_코앞이면_여전히_촘촘히_본다():
    """고친다고 정확도를 잃으면 이 기능의 존재 이유가 사라진다."""
    engine, _ = _engine()
    assert engine._next_poll_delay(_once("2026-08-23", "14:30:00")) == 0.0, "지금 이 순간"
    assert engine._next_poll_delay(_once("2026-08-23", "14:30:01")) <= 0.01, "1초 뒤"
    assert engine._next_poll_delay(_once("2026-08-23", "14:30:05")) <= 0.1, "5초 뒤"


def test_감지_창_안에서는_아직_촘촘하다():
    """감지 창은 목표 시각부터 1초 뒤까지다. 그 안은 아직 '지금'이다."""
    engine, _ = _engine()
    assert engine._next_poll_delay(_once("2026-08-23", "14:29:59.5".split(".")[0])) == 0.0


def test_그_순간에는_실제로_걸린다():
    engine, _ = _engine()
    assert engine._evaluate_single_condition(_once("2026-08-23", "14:30:00"), None, "") is True
    assert engine._evaluate_single_condition(_daily("14:30:00"), None, "") is True


def test_아직_안_온_시각은_안_걸린다():
    engine, _ = _engine()
    assert engine._evaluate_single_condition(_once("2026-08-23", "14:35:00"), None, "") is False
    assert engine._evaluate_single_condition(_daily("23:59:00"), None, "") is False


def test_한번짜리_예약이_지났으면_알려준다():
    """영영 안 걸리는데 조용히 두면 기다리는 중인지 고장인지 알 수 없다."""
    engine, notices = _engine()
    engine._evaluate_single_condition(_once("2020-01-01", "09:00:00", "옛날예약"), None, "")
    said = " ".join(notices)
    assert "이미 지났습니다" in said, said
    assert "옛날예약" in said, "어느 조건인지 안 알려준다: " + said
    assert "매일" in said, "무엇을 하면 되는지 안 알려준다: " + said


def test_매일_예약은_지났다고_알리지_않는다():
    """내일 다시 오므로 정상이다. 매일 알리면 그게 소음이다."""
    engine, notices = _engine()
    engine._evaluate_single_condition(_daily("09:00:00"), None, "")
    assert not any("이미 지났습니다" in n for n in notices), notices


def test_같은_조건을_반복해도_한_번만_알린다():
    engine, notices = _engine()
    cond = _once("2020-01-01", "09:00:00", "옛날예약")
    for _ in range(20):
        engine._evaluate_single_condition(cond, None, "")
    past = [n for n in notices if "이미 지났습니다" in n]
    assert len(past) == 1, f"{len(past)}번 알렸다 - 상태줄이 이걸로 가득 찬다"


def test_잘못_적은_설정은_조용히_넘어간다():
    """없는 날짜·시각은 걸리지 않는다. 다만 CPU를 태우지도 않아야 한다."""
    engine, _ = _engine()
    for cond in (_once("", "14:30:00"), _once("2026-13-45", "14:30:00"),
                 _once("2026-08-23", "25:99:99"), _once("2026-08-23", "아무거나")):
        assert engine._evaluate_single_condition(cond, None, "") is False
        assert engine._next_poll_delay(cond) >= 0.5, "설정이 깨졌는데 간격 0으로 돈다"


def test_비유한_확인주기는_cpu를_태우거나_한시간_멈추지_않는다():
    engine, _ = _engine()
    for value in (float("nan"), float("inf"), -float("inf"), "wrong"):
        cond = {"cond_type": "image", "poll_interval": value}
        assert engine._cond_poll_interval(cond) == 0.5
        assert engine._next_poll_delay(cond) == 0.5

    assert engine._cond_poll_interval({
        "cond_type": "image", "poll_interval": "500",
        "poll_interval_unit": "ms",
    }) == 0.5


def test_백그라운드_시간예약은_같은_예약시각에_한번만_발동한다():
    """시간 조건의 1초 감지 창 동안 빠른 대상 작업이 여러 번 실행되면 안 된다."""
    engine, _ = _engine()
    engine.conditions = [_daily("14:30:00", "정시 예약")]
    engine.global_monitors = [{
        "id": "seq_0", "cond_index": 0, "trigger_mode": "always",
        "after_trigger": "resume",
    }]

    class FakeStopEvent:
        def __init__(self):
            self.stopped = False
            self.wait_calls = 0
            self.fires = 0

        def is_set(self):
            return self.stopped

        def wait(self, _seconds):
            self.wait_calls += 1
            if engine.triggered_condition is not None:
                self.fires += 1
                engine.triggered_condition = None
            if self.wait_calls >= 8:
                self.stopped = True
            return self.stopped

    stop = FakeStopEvent()
    engine._condition_monitor_loop(stop)

    assert stop.fires == 1, f"같은 14:30 예약이 {stop.fires}번 발동했습니다"

    engine._get_effective_now = lambda cond: NOW + timedelta(days=1)
    next_day = FakeStopEvent()
    engine._condition_monitor_loop(next_day)
    assert next_day.fires == 1, "다음 날의 새 예약까지 이전 발생으로 취급했습니다"
