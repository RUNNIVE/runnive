# SPDX-FileCopyrightText: 2026 ORNel
# SPDX-License-Identifier: GPL-3.0-only
"""🔋 배터리 노트북의 절전과 잠들었다 깬 실행(4차 점검 C5).

배터리로 돌 때 Windows는 절전 막기 요청을 '절전 시간 + 5분' 뒤 거둔다. 입력 없이 기다리는 매크로는 그때 잠들었고,
깨어나서는 아무 기록도 없이 이어 갔다(그 사이 예약 시각은 놓친 채).
"""
import threading
import time

import window_utils
from macro_core import MacroEngine


def test_전원_상태와_깨어_있던_시간을_읽는다():
    assert window_utils.on_battery() in (True, False)
    first = window_utils.awake_seconds()
    assert first is not None and first > 0
    time.sleep(0.05)
    assert window_utils.awake_seconds() >= first


def _engine(monkeypatch, battery, clock):
    eng = MacroEngine()
    eng.is_running = True
    eng.run_issues = eng._new_run_issues()
    notes = []
    eng.update_status = notes.append
    monkeypatch.setattr(window_utils, "on_battery", lambda: battery)
    monkeypatch.setattr(window_utils, "awake_seconds", lambda: clock["awake"])
    monkeypatch.setattr(MacroEngine, "SLEEP_WATCH_SECONDS", 0.02)
    return eng, notes


def test_배터리면_앱을_켜_둔_동안_한_번_알린다(monkeypatch):
    clock = {"awake": 100.0}
    eng, notes = _engine(monkeypatch, True, clock)
    eng._start_sleep_watch().set()
    eng._start_sleep_watch().set()
    assert len([n for n in notes if "배터리" in n]) == 1


def test_전원에_꽂혀_있으면_알리지_않는다(monkeypatch):
    eng, notes = _engine(monkeypatch, False, {"awake": 100.0})
    eng._start_sleep_watch().set()
    assert notes == []


def test_잠들었다_깨면_확인할_것에_남긴다(monkeypatch):
    clock = {"awake": 100.0}
    eng, notes = _engine(monkeypatch, False, clock)
    wall = {"t": 1000.0}
    monkeypatch.setattr("macro_core.time.time", lambda: wall["t"])
    stop = eng._start_sleep_watch()
    try:
        time.sleep(0.06)
        wall["t"] += 600.0          # 벽시계는 10분 흘렀는데 깨어 있던 시간은 그대로 = 잠들었다
        deadline = time.monotonic() + 2
        while not any("잠들었다가" in n for n in notes) and time.monotonic() < deadline:
            time.sleep(0.02)
    finally:
        stop.set()
    assert any("약 10분 동안 절전 모드였습니다" in n for n in notes)
    assert eng.run_issue_summary()["warnings"] == 1


def test_깨어_있었으면_조용하다(monkeypatch):
    clock = {"awake": 100.0}
    eng, notes = _engine(monkeypatch, False, clock)
    wall = {"t": 1000.0}
    monkeypatch.setattr("macro_core.time.time", lambda: wall["t"])
    stop = eng._start_sleep_watch()
    try:
        for _ in range(5):
            wall["t"] += 30.0
            clock["awake"] += 30.0
            time.sleep(0.03)
    finally:
        stop.set()
    assert notes == []


def test_실행이_감시를_켜고_끈다():
    import inspect
    src = inspect.getsource(MacroEngine._macro_thread_entry)
    assert "self._start_sleep_watch()" in src and "sleep_watch.set()" in src
