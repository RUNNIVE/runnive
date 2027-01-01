# SPDX-FileCopyrightText: 2026 ORNel
# SPDX-License-Identifier: GPL-3.0-only
"""🔴 녹화할 때 **앱 단축키는 기록하지 않고, 나머지는 기록한다.**

녹화는 사용자가 대상 프로그램에 한 입력을 그대로 담는다. 그런데 녹화 도중 사용자가
**Ornel의 전역 단축키**를 누르면 그건 대상 프로그램에 한 입력이 아니다 - 그걸 담아두면
재생할 때 매크로가 제 손으로 그 명령을 누른다. Pause가 들어가면 재생 도중 스스로
일시정지하고, F10이 들어가면 스스로 정지한다.

예전 무시 목록은 `["f10","f9","f11","f12","f8","escape"]`였고, 실제로 거는 단축키와 어긋나 있었다.

  - **Pause·F7은 앱이 거는데 목록에 없었다.** 녹화 중 일시정지를 하려고 누른 Pause가
    녹화에 그대로 들어갔다(실측: a · pause · c).
  - **F11·F12는 아무도 안 건다**(예전 기능이 지워졌다). 그런데 목록에 남아서, 대상
    프로그램에서 누른 전체화면(F11)·개발자도구(F12)가 조용히 녹화에서 빠졌다.
  - **"escape"는 실제 키 이름이 "esc"라서** 애초에 한 번도 걸린 적이 없었다.

ESC는 일부러 기록한다. 좌표 캡처 중에만 뜻이 있고 녹화 중엔 앱이 아무것도 안 하므로,
그때 누른 ESC는 사용자가 대상 프로그램에서 팝업을 닫는 등 **기록해야 하는** 동작이다.

진짜 훅은 걸지 않는다. 진짜 마우스 위치도 읽지 않는다.
"""
import io
import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

import keyboard
import mouse
import pytest
from macro_core import RECORDING_RESERVED_KEYS, MacroEngine


def _engine():
    engine = MacroEngine(update_status_callback=lambda _m: None)
    engine.is_recording = True
    engine.recording_paused = False
    engine.recorded_steps = []
    engine._pending_key_downs = {}
    engine._last_move_sample = None
    engine._record_button_presses.clear()
    return engine


_시각 = [0.0]


def _key(engine, kind, name):
    _시각[0] += 0.1
    원래 = mouse.get_position
    mouse.get_position = lambda: (100, 100)
    try:
        engine._on_keyboard_recorded_event(keyboard.KeyboardEvent(kind, 0, name=name, time=_시각[0]))
    finally:
        mouse.get_position = 원래


def _tap(engine, name):
    _key(engine, "down", name)
    _key(engine, "up", name)


def _keys(engine):
    return [s.get("key") for s in engine.recorded_steps]


# ── 앱 단축키는 빠진다 ─────────────────────────────────────────────────────
def test_녹화를_멈추려고_누른_Pause가_녹화에_들어가지_않는다():
    """**실측으로 잡은 문제.** 재생하면 매크로가 제 손으로 Pause를 눌러 스스로 멈춘다.
    훅과 일시정지 토글 중 무엇이 먼저 불려도 새면 안 된다."""
    for 토글이_먼저 in (False, True):
        engine = _engine()
        _tap(engine, "a")
        if 토글이_먼저:
            engine.toggle_recording_pause(); _tap(engine, "pause")
        else:
            _key(engine, "down", "pause"); engine.toggle_recording_pause(); _key(engine, "up", "pause")
        _tap(engine, "b")                       # 멈춘 동안 - 기록되면 안 됨
        if 토글이_먼저:
            engine.toggle_recording_pause(); _tap(engine, "pause")
        else:
            _key(engine, "down", "pause"); engine.toggle_recording_pause(); _key(engine, "up", "pause")
        _tap(engine, "c")
        assert _keys(engine) == ["a", "c"], (토글이_먼저, _keys(engine))


@pytest.mark.parametrize("capture_key_up", [False, True])
@pytest.mark.parametrize("release_while_paused", [False, True])
def test_key_holds_across_pause_are_excluded(capture_key_up, release_while_paused):
    engine = _engine()
    engine.record_capture_key_up = capture_key_up
    _tap(engine, "a")
    _key(engine, "down", "ctrl")
    _key(engine, "down", "ctrl")  # Auto-repeat before the boundary.
    assert engine.toggle_recording_pause()
    if release_while_paused:
        _key(engine, "up", "ctrl")
    _key(engine, "down", "b")
    assert engine.toggle_recording_pause()
    if not release_while_paused:
        _key(engine, "down", "ctrl")  # Auto-repeat after resume.
        _key(engine, "up", "ctrl")
    _key(engine, "down", "b")
    _key(engine, "up", "b")

    _tap(engine, "b")  # A fresh press after the interrupted hold.
    _tap(engine, "c")
    expected = ["a", "a", "b", "b", "c", "c"] if capture_key_up else ["a", "b", "c"]
    assert _keys(engine) == expected
    assert engine.stop_recording() == len(expected)
    assert [step["key"] for step in engine._pending_record_steps] == expected


@pytest.mark.parametrize("capture_key_up", [False, True])
def test_stopping_balances_keys_held_past_the_last_input(monkeypatch, capture_key_up):
    engine = _engine()
    engine.record_capture_key_up = capture_key_up
    _key(engine, "down", "right ctrl")
    _tap(engine, "c")
    _key(engine, "down", "left alt")
    stop_time = _시각[0] + 0.4
    monkeypatch.setattr("macro_core.time.time", lambda: stop_time)

    assert engine.stop_recording() > 0
    pending = engine._pending_record_steps
    assert [(step["key"], step["type"]) for step in pending[-2:]] == [
        ("left alt", "key_up"), ("right ctrl", "key_up"),
    ]
    assert [step["timestamp"] for step in pending[-2:]] == [stop_time, stop_time]
    assert all(step["synthetic_release"] for step in pending[-2:])
    assert pending[0]["type"] == "key_down"
    assert all("녹화 종료" in event["label"] for event in engine.get_pending_record_events()[-2:])

    action_id = engine.commit_recording()
    saved = engine.actions[action_id]
    assert saved["keys"][-2:] == ["left alt", "right ctrl"]
    assert saved["buttons"][-2:] == ["key_up", "key_up"]


def test_first_retained_key_after_pause_supplies_the_recorded_ime(monkeypatch):
    engine = _engine()
    engine._record_ime_checked = False
    ime_states = iter([True, False])
    layouts = iter(["before-pause", "after-pause"])
    monkeypatch.setattr("window_utils.ime_hangul", lambda: next(ime_states))
    monkeypatch.setattr("window_utils.keyboard_layout", lambda: next(layouts))

    _key(engine, "down", "ctrl")
    assert engine.toggle_recording_pause()
    _key(engine, "up", "ctrl")
    assert engine.toggle_recording_pause()
    _tap(engine, "a")

    assert engine.stop_recording() == 1
    context = engine.get_pending_record_input_context()
    assert context["ime_hangul"] is False
    assert context["keyboard_layout"] == "after-pause"


def test_drag_across_pause_discards_path_and_suppresses_the_tail(monkeypatch):
    engine = _engine()
    engine.record_capture_mouse_move = True
    position = (120, 100)
    monkeypatch.setattr(mouse, "get_position", lambda: position)
    snapshots = []

    def snap(x, y):
        snapshots.append((x, y))
        return f"synthetic-{x}"

    monkeypatch.setattr(engine, "_grab_click_snap", snap)
    monkeypatch.setattr(engine, "CLICK_SNAP_MAX_DELAY", float("inf"))      # 여기 시각은 지어낸 것이다
    mouse_event = engine._on_mouse_recorded_event
    mouse_event(mouse.ButtonEvent("down", "left", 1.0))
    mouse_event(mouse.ButtonEvent("up", "left", 1.1))
    position = (200, 200)
    mouse_event(mouse.ButtonEvent("down", "left", 2.0))
    mouse_event(mouse.MoveEvent(250, 220, 2.1))

    assert engine.toggle_recording_pause()
    mouse_event(mouse.MoveEvent(900, 900, 3.0))
    mouse_event(mouse.ButtonEvent("down", "right", 3.1))
    assert engine.toggle_recording_pause()
    mouse_event(mouse.MoveEvent(960, 910, 4.0))
    mouse_event(mouse.ButtonEvent("up", "left", 4.1))
    mouse_event(mouse.MoveEvent(990, 920, 4.2))
    mouse_event(mouse.ButtonEvent("up", "right", 4.3))

    position = (320, 230)
    mouse_event(mouse.MoveEvent(*position, 5.0))
    mouse_event(mouse.ButtonEvent("down", "left", 5.1))
    mouse_event(mouse.ButtonEvent("up", "left", 5.2))

    assert engine.stop_recording() == 3
    assert [(step["type"], step["x"], step["y"], step.get("snap")) for step in engine._pending_record_steps] == [
        ("left", 120, 100, "synthetic-120"),
        ("move", 320, 230, None),
        ("left", 320, 230, "synthetic-320"),
    ]
    assert snapshots == [(120, 100), (200, 200), (320, 230)]


def test_앱_단축키는_하나도_녹화되지_않는다():
    engine = _engine()
    for 키 in ("f7", "f8", "f9", "f10", "pause", "F7", "Pause"):
        _tap(engine, 키)
    assert _keys(engine) == [], _keys(engine)


# ── 대상 프로그램에 누른 키는 기록된다 ──────────────────────────────────────
def test_대상_프로그램에서_누른_F11과_F12는_녹화된다():
    """예전에는 아무도 안 쓰는 F11·F12가 무시 목록에 남아 조용히 빠졌다. 브라우저의
    전체화면·개발자도구를 여는 매크로는 녹화로 만들 수가 없었다."""
    engine = _engine()
    _tap(engine, "f11")
    _tap(engine, "f12")
    assert _keys(engine) == ["f11", "f12"], _keys(engine)


def test_녹화_중_ESC는_대상_프로그램의_입력이라_기록된다():
    """녹화 중엔 앱이 ESC로 아무것도 안 한다(좌표 캡처 중에만 쓴다). 그러니 그때의 ESC는
    팝업을 닫는 등 사용자가 대상 프로그램에 한 입력이다. 빼면 재생에서 팝업이 안 닫힌다."""
    engine = _engine()
    for 이름 in ("esc", "Esc"):
        _tap(engine, 이름)
    # 키보드 라이브러리가 이름을 표준형("esc")으로 맞춰 준다 - 두 번 다 **기록됐는지**가 요점이다.
    assert [k.lower() for k in _keys(engine)] == ["esc", "esc"], _keys(engine)


# ── 서버가 거는 단축키와 어긋나지 않는다 ────────────────────────────────────
def _registered_hotkeys():
    """backend/server.py가 실제로 거는 전역 단축키를 코드에서 읽는다."""
    소스 = io.open(os.path.join(ROOT, "backend", "server.py"), encoding="utf-8").read()
    이름들 = re.findall(r"(?:keyboard\.add_hotkey|_add_app_hotkey)\(\s*['\"]([^'\"]+)['\"]", 소스)
    from keyboard import _canonical_names
    return {_canonical_names.normalize_name(n) for n in 이름들}


def test_무시_목록이_서버가_거는_단축키와_같다():
    """**같은 목록이 두 파일에 따로 있으면 언젠가 어긋난다** - 이번 사고가 바로 그것이다.
    서버에 새 단축키를 걸고 여기를 안 고치면 그 키가 녹화에 새기 시작하고, 반대로 단축키를
    지우고 여기를 안 고치면 대상 프로그램의 입력이 조용히 빠진다. 여기서 둘 다 걸린다."""
    걸린것 = _registered_hotkeys()
    assert 걸린것, "server.py에서 단축키를 하나도 못 읽었다 - 읽는 규칙이 낡았다"
    # ESC는 좌표 캡처 전용이라 녹화 중엔 대상 프로그램의 입력이다(위 시험 참고).
    녹화중_앱이_가로채는것 = 걸린것 - {"esc"}
    assert 녹화중_앱이_가로채는것 == set(RECORDING_RESERVED_KEYS), (
        f"server.py가 거는 단축키 {sorted(녹화중_앱이_가로채는것)}와 "
        f"녹화 무시 목록 {sorted(RECORDING_RESERVED_KEYS)}가 다르다")


def test_무시_목록의_이름은_실제_키_이름이다():
    """"escape"처럼 실제로 안 오는 이름을 적으면 그 줄은 영영 안 걸린다(실측으로 그랬다).
    키보드 라이브러리의 표준 이름과 같아야 한다."""
    from keyboard import _canonical_names
    for 이름 in RECORDING_RESERVED_KEYS:
        assert _canonical_names.normalize_name(이름) == 이름, 이름
