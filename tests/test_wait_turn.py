# SPDX-FileCopyrightText: 2026 ORNel
# SPDX-License-Identifier: GPL-3.0-only
"""다른 실행이 돌고 있을 때 '멈추고 시작 / 끝나면 이어서 시작'(4차 점검 D1).

예전엔 감시 매크로를 켜 둔 채 다른 것을 시작하면 "이미 실행 중"으로 끝났고, 명령줄·예약은 그냥 실패했다.
"""
import os

import pytest

from agent_cli import AgentClientError, _waiting_for_turn

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def _busy():
    return AgentClientError("Ornel API 오류 (409): 앱에서 매크로가 이미 실행 중입니다.", code="run_conflict")


def test_자리가_나면_시작한다():
    calls = {"n": 0}
    slept = []

    def call():
        calls["n"] += 1
        if calls["n"] < 3:
            raise _busy()
        return {"run_id": "r1"}
    clock = {"t": 0.0}
    result = _waiting_for_turn(call, 600, sleep=lambda s: slept.append(s) or clock.update(t=clock["t"] + s),
                               clock=lambda: clock["t"])
    assert result == {"run_id": "r1"} and slept == [10.0, 10.0]


def test_기다리지_않기로_했거나_시간이_다_되면_실패():
    with pytest.raises(AgentClientError):
        _waiting_for_turn(lambda: (_ for _ in ()).throw(_busy()), 0, sleep=lambda s: None)
    clock = {"t": 0.0}
    with pytest.raises(AgentClientError):
        _waiting_for_turn(lambda: (_ for _ in ()).throw(_busy()), 30,
                          sleep=lambda s: clock.update(t=clock["t"] + s), clock=lambda: clock["t"])


def test_다른_오류는_기다리지_않는다():
    def call():
        raise AgentClientError("모르는 매크로", code="invalid_macro")
    with pytest.raises(AgentClientError):
        _waiting_for_turn(call, 600, sleep=lambda s: (_ for _ in ()).throw(AssertionError("대기했다")))


def test_앱은_멈추고_시작과_끝나면_시작을_고르게_한다():
    js = open(os.path.join(ROOT, "frontend", "main.js"), encoding="utf-8").read()
    assert "res?.reason === 'agent_run_active'" in js
    assert "정지하고 지금 시작" in js and "끝나면 시작" in js
    assert "_queueStartAfterRun(body, inputs)" in js
    stop = js[js.index("    stopEngine() {"):js.index("    stopEngine() {") + 200]
    assert "_cancelQueuedStart()" in stop        # ■ 정지가 기다리던 시작을 취소한다
