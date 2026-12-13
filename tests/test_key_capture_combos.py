# SPDX-FileCopyrightText: 2026 ORNel
# SPDX-License-Identifier: GPL-3.0-only
"""⌨ 키보드 잡기는 조합키를 하나로 잡는다(2026-11-07 실제 화면).

홈 화면은 'Enter·Ctrl+C 같은 키는 키보드를 사용합니다'라고 안내하는데, 예전엔 Ctrl+C를 누르면 'ctrl'과 'c' 두 액션이
생겨 돌리면 Ctrl을 눌렀다 뗀 뒤 C를 쳤다(복사가 안 됨). 꾹 누르면 자동 반복으로 액션이 수십 개 생겼다.
"""
import keyboard
import pytest


@pytest.fixture
def capture(monkeypatch):
    import mouse
    import backend.server as srv
    from macro_core import MacroEngine
    if srv.engine is None:
        srv.engine = MacroEngine()
    e = srv.engine
    saved = (e.actions, e.action_order, getattr(e, "state", "IDLE"))
    e.actions, e.action_order = {}, []
    e.state = "WAITING_KEY"
    srv._reset_key_capture_held()
    monkeypatch.setattr(mouse, "get_position", lambda: (5, 5))
    monkeypatch.setattr(srv, "save_snapshot", lambda *a, **k: None)
    monkeypatch.setattr(srv, "broadcast_state_update", lambda *a, **k: None)
    said = []
    monkeypatch.setattr(srv, "broadcast_status", lambda m, *a, **k: said.append(str(m)))
    monkeypatch.setattr(e, "_append_action_to_current_cycle", lambda aid: True)

    def press(*events):
        for kind, name in events:
            srv._on_key_press_capture_locked(keyboard.KeyboardEvent(kind, 0, name=name))
        return [(e.actions[a]["key"], e.actions[a].get("modifiers", [])) for a in e.action_order]
    press.said = said
    yield press
    e.actions, e.action_order, e.state = saved
    srv._reset_key_capture_held()


def test_Ctrl_C는_조합키_하나로_잡힌다(capture):
    got = capture(("down", "ctrl"), ("down", "c"), ("up", "c"), ("up", "ctrl"))
    assert got == [("c", ["ctrl"])]
    assert any("ctrl+c" in m for m in capture.said)


def test_여러_조합키도_순서대로_붙는다(capture):
    got = capture(("down", "left ctrl"), ("down", "shift"), ("down", "s"), ("up", "s"), ("up", "shift"),
                  ("up", "left ctrl"))
    assert got == [("s", ["ctrl", "shift"])]


def test_조합키만_눌렀다_떼면_그_키_하나(capture):
    got = capture(("down", "left windows"), ("up", "left windows"))
    assert got == [("windows", [])]


def test_꾹_누르면_한_번만(capture):
    got = capture(("down", "a"), ("down", "a"), ("down", "a"), ("up", "a"), ("down", "a"), ("up", "a"))
    assert got == [("a", []), ("a", [])]                 # 반복은 걸러지고, 떼고 다시 누른 것은 따로


def test_조합키를_누른_채_ESC는_넣지_않는다(capture):
    got = capture(("down", "ctrl"), ("down", "esc"), ("up", "esc"), ("up", "ctrl"))
    assert got == []
