# SPDX-FileCopyrightText: 2026 ORNel
# SPDX-License-Identifier: GPL-3.0-only
"""실제 입력 시험(tools/real_input)이 찾은 것 - 진짜 신호를 앱이 다르게 적거나 다르게 내보내던 것(2026-12-26).

여기서는 진짜 키보드·마우스를 쓰지 않는다. 진짜 신호로 하는 확인은 tools/real_input/run.py다.
"""
import time

import pytest

import keyboard
import keyboard._winkeyboard as winkb
import mouse
import mouse._winmouse as winmouse
import window_utils
from macro_core import MacroEngine


@pytest.fixture
def sent(monkeypatch):
    """Windows에 보내려던 (가상 키, 확장 키 표시, 떼기)."""
    out, real = [], winkb.user32

    class User32:
        def __getattr__(self, name):
            return getattr(real, name)

        def keybd_event(self, vk, scan, flags, extra):
            out.append((vk, bool(flags & 1), bool(flags & 2)))
    monkeypatch.setattr(winkb, "user32", User32())
    return out


def _engine():
    engine = MacroEngine()
    engine.update_status = lambda *_a, **_k: None
    engine._guard_bound_input = lambda *a, **k: None
    engine._send_input = lambda func, *a, **k: func(*a, **k)
    return engine


def _recorder(monkeypatch, position=(0, 0)):
    engine = _engine()
    engine.is_recording = True
    engine._record_ime_checked = True
    engine.record_click_snaps = False
    monkeypatch.setattr(mouse, "get_position", lambda: position)
    return engine


def _key(engine, kind, name, scan, at):
    engine._on_keyboard_recorded_event(keyboard.KeyboardEvent(kind, scan, name=name, time=at))


# ── 마우스 자리 ─────────────────────────────────────────────────────

def test_단추_신호에_그_순간의_자리가_담긴다(monkeypatch):
    monkeypatch.setattr(winmouse, "get_position", lambda: (120, 45))
    event = winmouse.ButtonEvent("down", "left", 1.0)
    assert isinstance(event, mouse.ButtonEvent) and event.point == (120, 45) and event == ("down", "left", 1.0)
    assert isinstance(winmouse.WheelEvent(1.0, 2.0), mouse.WheelEvent)


def test_처리가_밀려도_누른_자리로_적고_끌기로_바꾸지_않는다(monkeypatch):
    engine = _recorder(monkeypatch, position=(900, 700))            # 처리할 때 커서는 이미 딴 데 있다
    monkeypatch.setattr(winmouse, "get_position", lambda: (100, 100))
    for kind, at in (("down", 10.0), ("up", 10.05)):
        engine._on_mouse_recorded_event(winmouse.ButtonEvent(kind, "left", at))
    assert [(s["type"], s["x"], s["y"]) for s in engine.recorded_steps] == [("left", 100, 100)]


def test_늦게_처리한_클릭은_그림을_찍지_않는다(monkeypatch):
    engine = _recorder(monkeypatch)
    engine.record_click_snaps = True
    monkeypatch.setattr(engine, "_grab_click_snap", lambda x, y: "이미지")
    now = time.time()
    for button, at in (("left", now), ("right", now - 1)):
        engine._on_mouse_recorded_event(mouse.ButtonEvent("down", button, at))
        engine._on_mouse_recorded_event(mouse.ButtonEvent("up", button, at + .01))
    assert [s.get("snap") for s in engine.recorded_steps] == ["이미지", None]


# ── 누르고 있는 키 ──────────────────────────────────────────────────

def test_누르고_있는_지우개는_되풀이된_만큼_적는다(monkeypatch):
    engine = _recorder(monkeypatch)
    for i in range(5):
        _key(engine, "down", "backspace", 14, 1 + i * .03)
    _key(engine, "up", "backspace", 14, 1.2)
    assert [s["type"] for s in engine.recorded_steps] == ["key_down"] * 5 + ["key_up"]


def test_짧게_누른_키는_여전히_한_줄이다(monkeypatch):
    engine = _recorder(monkeypatch)
    _key(engine, "down", "a", 30, 1.0)
    _key(engine, "up", "a", 30, 1.05)
    assert [s["type"] for s in engine.recorded_steps] == ["key_tap"]


@pytest.mark.parametrize("name,scan", [("shift", 42), ("ctrl", 29), ("caps lock", 58)])
def test_누른_채_두는_키의_되풀이는_적지_않는다(monkeypatch, name, scan):
    engine = _recorder(monkeypatch)
    for i in range(4):
        _key(engine, "down", name, scan, 1 + i * .03)
    _key(engine, "up", name, scan, 1.2)
    assert len(engine.recorded_steps) == 1


# ── 내보내는 키 ─────────────────────────────────────────────────────

@pytest.mark.parametrize("name,vk", [("left", 0x25), ("home", 0x24), ("delete", 0x2E), ("page down", 0x22), ("volume up", 0xAF),
                                     ("left windows", 0x5B)])
def test_확장_키에는_확장_표시를_붙인다(sent, name, vk):
    keyboard.press_and_release(name)
    assert sent == [(vk, True, False), (vk, True, True)]


@pytest.mark.parametrize("name", ["a", "1", "enter", "space", "shift", "f5", "backspace"])
def test_보통_키에는_확장_표시를_붙이지_않는다(sent, name):
    keyboard.press_and_release(name)
    assert [ext for _vk, ext, _up in sent] == [False, False]


@pytest.mark.parametrize("key,shift,vk", [("-", False, 0xBD), ("/", False, 0xBF), ("+", True, 0xBB), ("*", True, 0x38),
                                          ("+", False, 0x6B), ("*", False, 0x6A)])
def test_기호는_글자판의_키로_나간다(monkeypatch, sent, key, shift, vk):
    """Shift 없이 적힌 '+'·'*'만 숫자판이다 - 글자판에서는 Shift 없이 나올 수 없다."""
    monkeypatch.setattr(window_utils, "shift_is_down", lambda: shift)
    engine = _engine()
    engine._press_replay_key(key)
    monkeypatch.setattr(window_utils, "shift_is_down", lambda: False)       # Shift를 먼저 뗐다
    engine._release_replay_key(key)
    assert [(v, up) for v, _ext, up in sent] == [(vk, False), (vk, True)]
    assert not engine._held_keys and not engine._held_key_codes


# ── Caps Lock ──────────────────────────────────────────────────────

@pytest.mark.parametrize("recorded,now,taps", [(True, False, 1), (False, True, 1), (True, True, 0), (False, False, 0),
                                               (None, True, 0), (True, None, 0)])
def test_재생은_Caps_Lock을_녹화할_때처럼_맞춘다(monkeypatch, recorded, now, taps):
    engine, pressed = _engine(), []
    monkeypatch.setattr(window_utils, "caps_lock_on", lambda: now)
    monkeypatch.setattr(window_utils, "foreground_window", lambda: None)
    monkeypatch.setattr(keyboard, "press_and_release", pressed.append)
    engine._match_recorded_ime({"caps_lock": recorded} if recorded is not None else {})
    assert pressed == ["caps lock"] * taps


def _recorded(engine, keys, caps):
    n = len(keys)
    engine.actions = {"r": {"id": "r", "name": "녹화", "type": "record", "coord_space": "absolute", "coords": [[5, 5]] * n,
                            "buttons": ["key_tap"] * n, "keys": keys, "intervals": [.1] * n, "interval_units": ["s"] * n,
                            "durations": [30.0] * n, "paths": [None] * n, "keyboard_layout": "0409", "caps_lock": caps}}
    engine.action_order = ["r"]
    engine.cycles = [{"name": "c", "actions": [engine._make_cycle_step("r")]}]


def test_나눈_녹화의_뒤쪽은_앞쪽에서_바꾼_Caps_Lock을_따른다():
    engine = _engine()
    _recorded(engine, ["caps lock", "A", "B"], False)
    assert engine.split_record_action_at(0, 0, 2)[0]
    head, tail = (engine.actions[s["action_id"]] for s in engine.cycles[0]["actions"])
    assert (head["caps_lock"], tail["caps_lock"]) == (False, True)


@pytest.mark.parametrize("simple", [False, True])
def test_동작으로_나눠도_중간에_바꾼_Caps_Lock을_되돌리지_않는다(monkeypatch, simple):
    engine = _engine()
    _recorded(engine, ["a", "caps lock", "B", "c"], False)
    assert (engine.split_record_action_simple if simple else engine.split_record_action)(0, 0)
    marked = [bool("caps_lock" in engine.actions[s["action_id"]]) for s in engine.cycles[0]["actions"] if s.get("action_id")]
    assert marked[0] and not any(marked[1:]), marked


def test_녹화에_Caps_Lock_상태가_남고_글로_옮겨도_남는다(monkeypatch, tmp_path):
    import script_format
    engine = _recorder(monkeypatch)
    engine._record_caps_lock = True
    _key(engine, "down", "B", 48, 1.0)
    _key(engine, "up", "B", 48, 1.05)
    engine._pending_record_steps = list(engine.recorded_steps)
    engine.is_recording = False
    engine.commit_recording()
    data = engine.macro_data_dict()
    assert [a["caps_lock"] for a in data["actions"].values()] == [True]
    back = script_format.parse_script(script_format.generate_script(data, assets_dir=str(tmp_path)), assets_dir=str(tmp_path))
    assert [a.get("caps_lock") for a in back["actions"].values()] == [True]
