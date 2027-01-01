# SPDX-FileCopyrightText: 2026 ORNel
# SPDX-License-Identifier: GPL-3.0-only
"""녹화를 재생하는 도중에 끼어드는 백그라운드 트리거 (2026-12-25 2차 디버깅 6-2·6-4).

가짜 시계와 가짜 입력으로 재생한다. 진짜 마우스·키보드는 쓰지 않는다.
"""
import os
import sys
import types

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

import macro_core
import window_utils
from macro_core import MacroEngine


@pytest.fixture
def player(monkeypatch):
    clock, ime, log, held = [100.0], [False], [], set()
    for name in ("time", "monotonic", "perf_counter"):
        monkeypatch.setattr(macro_core.time, name, lambda: clock[0])
    monkeypatch.setattr(macro_core.time, "sleep", lambda s: clock.__setitem__(0, clock[0] + max(s, 0.0005)))
    monkeypatch.setattr(window_utils, "foreground_window", lambda: 77)
    monkeypatch.setattr(window_utils, "keyboard_layout", lambda *_a: "0412")
    monkeypatch.setattr(window_utils, "ime_hangul", lambda *_a: ime[0])
    monkeypatch.setattr(window_utils, "set_ime_hangul", lambda _h, value: ime.__setitem__(0, value) or True)

    def note(what):
        log.append((round(clock[0] - 100, 2), what, tuple(sorted(held))))
    monkeypatch.setattr(macro_core, "keyboard", types.SimpleNamespace(
        press=lambda key: (held.add(key), note(f"{key}:{'한' if ime[0] else '영'}")), release=held.discard))
    monkeypatch.setattr(window_utils, "tap_hangul_key", lambda: ime.__setitem__(0, not ime[0]))
    monkeypatch.setattr(macro_core.pyautogui, "mouseDown", lambda x=None, y=None, **_k: note("클릭"))
    monkeypatch.setattr(macro_core.pyautogui, "mouseUp", lambda *_a, **_k: None)

    engine = MacroEngine(update_status_callback=lambda _m: None)
    engine.is_running, engine.use_antiban, engine.human_takeover = True, False, False
    for name in ("_guard_bound_input", "_wait_for_usable_screen", "_warn_if_coords_offscreen",
                 "_warn_if_input_blocked", "_fire_trigger_alert"):
        monkeypatch.setattr(engine, name, lambda *_a, **_k: None)

    def on_trigger(_cond):
        note("트리거")
        ime[0] = True                       # 트리거가 한글로 바꿔 놓았다
    monkeypatch.setattr(engine, "_execute_trigger_target", on_trigger)
    real = engine._check_and_handle_trigger

    def play(steps, fire_at, trigger=None, start=False, **fields):
        """steps: (단추, 키, 누른 ms, 뒤 간격 초)"""
        ime[0] = start

        def check():
            if fire_at and clock[0] - 100 >= fire_at[0] and not getattr(engine, "_is_handling_trigger", False):
                fire_at.pop(0)
                engine.triggered_condition = {"cond_index": 0, "after_trigger": "resume", **(trigger or {})}
            return real()
        monkeypatch.setattr(engine, "_check_and_handle_trigger", check)
        engine._execute_single_action({
            "type": "record", "name": "녹화", "coords": [(10, 10)] * len(steps), "buttons": [s[0] for s in steps],
            "keys": [s[1] for s in steps], "durations": [s[2] for s in steps], "intervals": [s[3] for s in steps],
            "interval_units": ["초"] * len(steps), "paths": [None] * len(steps), "loop_mode": "once",
            "interval": 1.0, "interval_unit": "초", "ime_hangul": False, "verify_clicks": False, **fields})
        return log
    return play


def _at(log, what):
    return [(t, held) for t, name, held in log if name == what]


@pytest.mark.parametrize("key", ["ctrl", "right shift"])
def test_녹화가_조합_키를_누른_동안에는_트리거를_미룬다(player, key):
    log = player([("key_down", key, 0, 0.3), ("left", "", 50, 0.5), ("left", "", 50, 0.3), ("key_up", key, 0, 0.5),
                  ("left", "", 50, 1.0)], [0.5])
    (when, held), = _at(log, "트리거")
    assert held == () and 1.2 <= when <= 1.25, log
    assert [h for _t, h in _at(log, "클릭")] == [(key,), (key,), ()]


def test_글자_키를_꾹_누른_동안에는_예전처럼_바로_처리한다(player):
    log = player([("key_down", "w", 0, 2.0), ("key_up", "w", 0, 0.5)], [0.5])
    assert _at(log, "트리거") == [(0.5, ("w",))]


def test_뗌이_없는_녹화는_끝나면_더_막지_않는다(player):
    log = player([("key_down", "ctrl", 0, 1.0)], [0.5])
    (when, _held), = _at(log, "트리거")
    assert when == pytest.approx(1.0, abs=0.03)


def test_앞_액션이_누른_채_둔_키는_막지_않는다(player):
    player([("key_down", "ctrl", 0, 0.1)], [])
    log = player([("left", "", 50, 2.0)], [1.6])
    (when, _held), = _at(log, "트리거")
    assert when == pytest.approx(1.6, abs=0.03)


def test_트리거가_바꾼_한영을_되돌린다(player):
    log = player([("key_tap", k, 10, 1.0) for k in "abcd"], [1.5])
    assert [name for _t, name, _h in log] == ["a:영", "b:영", "트리거", "c:영", "d:영"]


HOLD = [("key_down", "shift", 0, 0.1), *[("left", "", 10, 1.0)] * 6, ("key_up", "shift", 0, 0.1)]


@pytest.mark.parametrize("after", ["stop", "restart"])
def test_할_일이_없는_정지는_조합_키를_눌러도_바로_듣는다(player, after):
    with pytest.raises(macro_core.MacroTriggerException):
        player(HOLD, [0.5], {"target_type": "none", "after_trigger": after})
    assert macro_core.time.monotonic() - 100 < 0.7


def test_오래_누른_조합_키는_잠깐_떼고_처리한_뒤_다시_누른다(player):
    log = player(HOLD, [0.5])
    (when, held), = _at(log, "트리거")
    assert held == () and 1.5 <= when <= 1.6, log
    assert [h for _t, h in _at(log, "클릭")] == [("shift",)] * 6


def test_alt는_그것만_떼면_메뉴가_열리므로_누른_채_처리한다(player):
    log = player([("key_down", "alt", 0, 3.0), ("key_up", "alt", 0, 0.1)], [0.5])
    (when, held), = _at(log, "트리거")
    assert held == ("alt",) and 1.5 <= when <= 1.6


@pytest.mark.parametrize("fields", [{"ime_hangul": None}, {"type": "multi"}])
def test_녹화가_한영을_맞춘_적이_없으면_트리거가_바꾼_대로_둔다(player, fields):
    log = player([("key_tap", k, 10, 1.0) for k in "abc"], [1.5], **{**fields, "ime_hangul": None})
    assert [name for _t, name, _h in log] == ["a:영", "b:영", "트리거", "c:한"]


def test_첫_키를_맞추기_전에_트리거가_바꾼_것은_되돌리지_않는다(player):
    log = player([("left", "", 10, 1.0), ("left", "", 10, 1.0)], [0.5])
    assert [name for _t, name, _h in log] == ["클릭", "트리거", "클릭"]
