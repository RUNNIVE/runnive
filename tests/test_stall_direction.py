# SPDX-FileCopyrightText: 2026 ORNel
# SPDX-License-Identifier: GPL-3.0-only
"""변수 정체 감시의 알림 조건(2026-12-31): 줄거나 오르지 않으면 / 줄지 않으면 / 오르지 않으면.

지키는 것: 고른 방향으로 움직이지 않을 때만 알린다 / 같은 정체는 한 번만 알린다(다른 변수가 바뀌어도) /
숫자가 아닌 값은 변경 여부로 본다 / 방향이 없는 예전 설정은 그대로 동작한다."""
import pytest

import macro_core
from macro_core import MacroEngine


class 시계:
    now = 1000.0

    def monotonic(self):
        return self.now


@pytest.fixture
def 감시(monkeypatch):
    clock = 시계()
    real = macro_core.time

    class 시간:
        def __getattr__(self, name):
            return clock.monotonic if name == "monotonic" else getattr(real, name)

    monkeypatch.setattr(macro_core, "time", 시간())
    e = MacroEngine()
    sent = []
    e.dry_run = False
    e.variables = {"개수": 10.0, "회차": 0.0}
    e._var_start_values = dict(e.variables)
    e._stall_watch_start_mono = clock.now
    watch = {"enabled": True, "var_name": "개수", "timeout_minutes": 1}
    e.notify_config_callback = lambda: {"stall_watch": watch}
    e.notify_alert_callback = lambda message, *a, **k: sent.append(message)

    def 진행(초, 값=None, 이름="개수"):
        clock.now += 초
        if 값 is not None:
            e.variables[이름] = 값
            e._mark_variable_changed(이름)
        e._check_variable_stall()
        return len(sent)

    return watch, sent, 진행


@pytest.mark.parametrize("방향, 값들, 알림, 말", [
    ("up", [9, 8, 7, 6], 1, "오르지 않았습니다"),
    ("up", [11, 12, 13, 14], 0, ""),
    ("down", [11, 12, 13, 14], 1, "줄지 않았습니다"),
    ("down", [9, 8, 7, 6], 0, ""),
    ("any", [9, 8, 7, 6], 0, ""),
    ("any", [11, 10, 11, 10], 0, ""),
    ("any", [None, None, None, None], 1, "줄거나 오르지 않았습니다"),
    (None, [None, None, None, None], 1, "줄거나 오르지 않았습니다"),
    ("엉뚱한값", [9, 8, 7, 6], 0, ""),
])
def test_고른_방향으로_움직이지_않을_때만_알린다(감시, 방향, 값들, 알림, 말):
    watch, sent, 진행 = 감시
    if 방향 is not None:
        watch["direction"] = 방향
    for 값 in 값들:
        진행(25, 값)
    assert len(sent) == 알림, sent
    assert not 알림 or 말 in sent[0]


def test_다른_변수가_바뀌어도_같은_정체는_한_번만_알린다(감시):
    _watch, sent, 진행 = 감시
    진행(61)
    for n in range(1, 6):
        진행(5, n, "회차")
    assert len(sent) == 1, sent


def test_다시_움직였다가_정지하면_다시_알린다(감시):
    watch, sent, 진행 = 감시
    watch["direction"] = "up"
    진행(61)
    진행(5, 11)
    assert 진행(30) == 1
    assert 진행(31) == 2


def test_숫자가_아닌_값은_변경_여부로_본다(감시):
    watch, sent, 진행 = 감시
    watch["direction"] = "up"
    for 값 in ("가", "나", "다", "라"):
        진행(25, 값)
    assert not sent
    assert MacroEngine._stall_ways("1,000", "999") == ("down",)
