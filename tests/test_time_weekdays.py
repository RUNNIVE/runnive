# SPDX-FileCopyrightText: 2026 ORNel
# SPDX-License-Identifier: GPL-3.0-only
"""⏰ 시간 조건 '매일'에 요일 고르기(r9 테스터: '평일 아침 9시'를 만들 길이 없었다).

지키는 것:
  - 칸 weekdays(0=월~6=일, datetime.weekday()와 같다). 없거나 비었으면 매일 - 옛 조건은 그대로 매일 돈다.
  - 고른 요일이 아닌 날에는 다음 고른 요일의 그 시각을 기다린다(토요일의 '평일 09:00' → 월요일 09:00).
    금요일 09:00 뒤의 다음 회차는 월요일 09:00. 고른 요일이면 예전 '매일'과 똑같다(감지 창·늦게 잡기·놓침).
  - 리허설 기록·화면 요약: '평일 09:00:00' / '월·수·금 …' / '매일 …'.
  - .ams: `days=mon,tue,wed,thu,fri`(v1·v2 둘 다), `월,화`·`weekdays`·`weekend`도 읽는다. 틀린 요일은 그 줄 오류.
  - 서버(조건 만들기·고치기): 이상한 요일은 거절, 빈 목록이면 매일로 되돌린다.
"""
import copy
import os
import tempfile
from datetime import datetime, timedelta

import pytest

os.environ.setdefault("ORNEL_DATA_DIR", os.path.join(tempfile.gettempdir(), "ornel_tests"))

import macro_core
import script_format as sf
import script_v2_writer as w
from macro_core import MacroEngine, next_daily_run, parse_weekdays, weekday_label

# 2026-11-20은 금요일, 21 토, 22 일, 23 월.
FRI_10 = datetime(2026, 11, 20, 10, 0, 0)
SAT_09 = datetime(2026, 11, 21, 9, 0, 0)
MON_09 = datetime(2026, 11, 23, 9, 0, 0)
WEEKDAYS = [0, 1, 2, 3, 4]


def _engine(now):
    engine = MacroEngine(update_status_callback=lambda m: None)
    engine.is_running = True
    engine._precise_spin_wait = lambda s: None
    engine._get_effective_now = lambda cond: now
    return engine


def _daily(days=None, clock="09:00:00", name="출근"):
    cond = {"cond_type": "time", "time_mode": "daily", "name": name, "scheduled_time": clock,
            "scheduled_date": None, "sync_url": None, "trigger_mode": "always", "search_regions": None}
    if days is not None:
        cond["weekdays"] = days
    return cond


def test_날짜_가정이_맞다():
    assert (FRI_10.weekday(), SAT_09.weekday(), MON_09.weekday()) == (4, 5, 0)


# ── 엔진 ──────────────────────────────────────────────────────────────
def test_토요일의_평일_조건은_월요일_9시를_기다린다():
    engine = _engine(SAT_09)
    assert engine._get_time_condition_target(_daily(WEEKDAYS), SAT_09) == MON_09
    assert engine._evaluate_single_condition(_daily(WEEKDAYS), None, "") is False
    # 이틀 남았으니 촘촘히 돌지 않는다(평소 주기)
    assert engine._next_poll_delay(_daily(WEEKDAYS)) >= 0.5


def test_자정을_넘어_일요일에도_월요일을_본다():
    sun_late = datetime(2026, 11, 22, 23, 59, 59)
    assert _engine(sun_late)._get_time_condition_target(_daily(WEEKDAYS), sun_late) == MON_09


def test_고른_요일의_그_시각에는_걸린다():
    assert _engine(MON_09)._evaluate_single_condition(_daily(WEEKDAYS), None, "") is True
    wed = datetime(2026, 11, 25, 9, 0, 0)
    assert _engine(wed)._evaluate_single_condition(_daily([0, 2, 4]), None, "") is True
    assert _engine(datetime(2026, 11, 24, 9, 0, 0))._evaluate_single_condition(_daily([0, 2, 4]), None, "") is False


def test_금요일_9시_뒤의_다음_회차는_월요일():
    assert next_daily_run(FRI_10, 9, 0, 0, tuple(WEEKDAYS)) == MON_09
    # 오늘이 고른 요일이면 예전 '매일'처럼 오늘 회차(이미 지남)를 본다 - 놓침·늦게 잡기가 그것을 쓴다
    assert _engine(FRI_10)._get_time_condition_target(_daily(WEEKDAYS), FRI_10) == FRI_10.replace(hour=9)
    # 매일이면 다음 날
    assert next_daily_run(FRI_10, 9, 0, 0, None) == SAT_09
    # 9시 전이면 오늘
    assert next_daily_run(FRI_10.replace(hour=8), 9, 0, 0, tuple(WEEKDAYS)) == FRI_10.replace(hour=9)


def test_요일이_없거나_비었거나_일곱개면_예전_매일과_같다():
    for days in (None, [], [0, 1, 2, 3, 4, 5, 6]):
        engine = _engine(SAT_09)
        assert engine._get_time_condition_target(_daily(days), SAT_09) == SAT_09
        assert engine._evaluate_single_condition(_daily(days), None, "") is True


def test_놓친_회차_안내는_다음_고른_요일을_말한다():
    messages = []
    engine = _engine(FRI_10)
    engine._warn_step = lambda msg, exc=None, once_key=None: messages.append(msg)
    cond = _daily(WEEKDAYS)
    engine._time_watch = {cond["name"]: {"since": FRI_10.replace(hour=8), "done": set()}}
    target = FRI_10.replace(hour=9)
    assert engine._time_catch_up(cond, target, FRI_10, (target - FRI_10).total_seconds()) is False
    assert messages and "11-23(월) 09:00:00" in messages[0] and "평일" in messages[0], messages


def test_요일_말():
    assert weekday_label(None) == weekday_label([]) == weekday_label(range(7)) == "매일"
    assert weekday_label(WEEKDAYS) == "평일"
    assert weekday_label([5, 6]) == "주말"
    assert weekday_label([4, 0, 2]) == "월·수·금"


def test_리허설_기록에_요일이_나온다():
    engine = _engine(SAT_09)
    assert engine._describe_condition_for_dry_run(_daily(WEEKDAYS)) == "⏰ 시간 조건: 평일 09:00:00 — 출근"
    assert engine._describe_condition_for_dry_run(_daily([0, 2, 4])) == "⏰ 시간 조건: 월·수·금 09:00:00 — 출근"
    assert engine._describe_condition_for_dry_run(_daily()) == "⏰ 시간 조건: 매일 09:00:00 — 출근"


@pytest.mark.parametrize("raw, days", [
    ([0, 4], [0, 4]), ("월,화", [0, 1]), ("mon,WED,fri", [0, 2, 4]), ("평일", WEEKDAYS),
    ("weekdays", WEEKDAYS), ("weekend", [5, 6]), ("월·수·금", [0, 2, 4]), ("매일", []),
    (list(range(7)), []), ("0,6", [0, 6]),
])
def test_요일_적기를_읽는다(raw, days):
    assert parse_weekdays(raw) == days


@pytest.mark.parametrize("raw", ["xyz", [7], [-1], "월,금요일", [True]])
def test_모르는_요일은_거절한다(raw):
    with pytest.raises(ValueError):
        parse_weekdays(raw)


# ── .ams ──────────────────────────────────────────────────────────────
def _state(cond):
    return {"actions": {}, "action_order": [], "conditions": [cond], "cycles": [], "global_sequence": [],
            "global_loop_mode": "infinite", "global_loop_count": 1, "global_loop_duration": 60,
            "global_loop_duration_unit": "s", "variables": {}, "variable_initial": {}, "current_cycle_idx": 0}


@pytest.mark.parametrize("version", [1, 2])
def test_ams_왕복(version):
    cond = _daily(WEEKDAYS)
    text = sf.generate_script(_state(copy.deepcopy(cond)), version=version)
    assert "time daily at 09:00:00 days=mon,tue,wed,thu,fri" in text, text
    out = sf.parse_script(text)["conditions"][0]
    assert out["weekdays"] == WEEKDAYS and out["time_mode"] == "daily"
    # 요일 없는 매일은 예전 글 그대로(days= 없음)
    plain = sf.generate_script(_state(_daily()), version=version)
    assert "days=" not in plain
    assert "weekdays" not in sf.parse_script(plain)["conditions"][0]


def test_ams_한글_요일과_틀린_요일():
    out = sf.parse_script('condition "운동" time daily at 07:00:00 days=월,수,금\n')
    assert out["conditions"][0]["weekdays"] == [0, 2, 4]
    with pytest.raises(sf.ScriptParseError):
        sf.parse_script('condition "운동" time daily at 07:00:00 days=월,몰라\n')


def test_한번만_조건의_days는_안_쓰인다고_알린다():
    warnings = []
    out = sf.parse_script('condition "a" time once at 2026-12-01 09:00:00 days=mon\n', warnings=warnings)
    assert "weekdays" not in out["conditions"][0]
    assert any("days" in str(x) for x in warnings), warnings


def test_실행_모습이_요일을_구별한다():
    a = w.runtime_view(_state(_daily()))
    b = w.runtime_view(_state(_daily(WEEKDAYS)))
    assert w.runtime_difference(a, b) is not None
    assert w.runtime_difference(a, w.runtime_view(_state(_daily([])))) is None


def test_v1_preserve에서_days를_지우면_매일로_돌아간다():
    text = sf.generate_script(_state(_daily(WEEKDAYS)), version=1)
    assert "days=mon,tue,wed,thu,fri" in text
    out = sf.parse_script(text.replace(" days=mon,tue,wed,thu,fri", ""))
    assert "weekdays" not in out["conditions"][0]


# ── 서버 ──────────────────────────────────────────────────────────────
def test_서버_조건_만들기와_고치기():
    from tests.test_condition_library_delete import _server
    from tests.test_undo_per_tab_http import _post
    srv = _server()
    base = {"cond_type": "time", "name": "평일출근", "time_mode": "daily", "scheduled_time": "09:00:00"}
    assert _post(srv, "/api/condition/add", dict(base, weekdays=[0, 1, 2, 3, 4]))["status"] == "added"
    cond = srv.engine.conditions[-1]
    assert cond["weekdays"] == WEEKDAYS
    idx = len(srv.engine.conditions) - 1
    bad = _post(srv, "/api/condition/add", dict(base, name="x", weekdays=[9]))
    assert bad["status"] == "error" and "요일" in bad["message"]
    assert _post(srv, "/api/condition/edit", {"index": idx, "weekdays": ["월", "수"]})["status"] == "updated"
    assert cond["weekdays"] == [0, 2]
    # 다른 칸만 고치면 요일은 그대로
    assert _post(srv, "/api/condition/edit", {"index": idx, "scheduled_time": "08:30:00"})["status"] == "updated"
    assert cond["weekdays"] == [0, 2]
    # 빈 목록 = 매일
    assert _post(srv, "/api/condition/edit", {"index": idx, "weekdays": []})["status"] == "updated"
    assert "weekdays" not in cond
    # 한 번만으로 바꾸면 요일은 뜻이 없다
    _post(srv, "/api/condition/edit", {"index": idx, "weekdays": [0]})
    _post(srv, "/api/condition/edit", {"index": idx, "time_mode": "once", "scheduled_date": "2026-12-01"})
    assert "weekdays" not in cond
    # 요일 없이 만든 매일은 옛 모양(칸 없음)
    _post(srv, "/api/condition/add", dict(base, name="매일출근"))
    assert "weekdays" not in srv.engine.conditions[-1]
