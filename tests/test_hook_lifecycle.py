# SPDX-FileCopyrightText: 2026 ORNel
# SPDX-License-Identifier: GPL-3.0-only
"""Input-hook transitions must be transactional and recording shutdown lossless."""

import json
import asyncio
import threading
import time
import pytest


class _Window:
    def __init__(self):
        self.events = []

    def minimize(self):
        self.events.append("minimize")

    def restore(self):
        self.events.append("restore")

    def show(self):
        self.events.append("show")


def _response_body(response):
    return json.loads(response.body)


def test_toggling_multi_capture_off_commits_pending_points():
    import backend.server as server
    from macro_core import MacroEngine

    real_engine = server.engine
    real_window = server.webview_window
    engine = MacroEngine()
    engine.state = "WAITING_MULTI"
    engine._temp_multi_coords = [(10, 20), (30, 40)]
    engine._temp_capture_relative = False
    server.engine = engine
    server.webview_window = None
    try:
        response = server.set_engine_state(
            server.SetStateRequest(state="WAITING_MULTI"))
    finally:
        server.undo_history.clear()
        server.webview_window = real_window
        server.engine = real_engine

    assert response["status"] == "success"
    assert response["state"] == "IDLE"
    assert engine.state == "IDLE"
    assert engine._temp_multi_coords == []
    assert len(engine.actions) == 1
    action = next(iter(engine.actions.values()))
    assert action["type"] == "multi"
    assert action["coords"] == [(10, 20), (30, 40)]
    assert len(engine.cycles[0]["actions"]) == 1


def test_key_capture_hook_failure_keeps_idle_state_and_visible_window():
    import backend.server as server
    import keyboard
    from macro_core import MacroEngine

    real_engine = server.engine
    real_window = server.webview_window
    real_keyboard_hook = keyboard.hook
    old_keyboard_handler = server._capture_keyboard_hook
    engine = MacroEngine()
    engine.state = "IDLE"
    window = _Window()
    server.engine = engine
    server.webview_window = window
    server._capture_keyboard_hook = None
    keyboard.hook = lambda *_a, **_k: (_ for _ in ()).throw(
        RuntimeError("keyboard hook unavailable"))
    try:
        response = server.set_engine_state(
            server.SetStateRequest(state="WAITING_KEY"))
    finally:
        keyboard.hook = real_keyboard_hook
        server._capture_keyboard_hook = old_keyboard_handler
        server.webview_window = real_window
        server.engine = real_engine

    assert response.status_code == 503
    assert _response_body(response)["reason"] == "capture_hook_failed"
    assert engine.state == "IDLE"
    assert window.events == []


def test_switch_hook_failure_preserves_previous_capture_session():
    import backend.server as server
    import keyboard
    import mouse
    from macro_core import MacroEngine

    token = object()
    unhooked = []
    real_engine = server.engine
    real_window = server.webview_window
    real_keyboard_hook = keyboard.hook
    real_mouse_unhook = mouse.unhook
    old_mouse_handler = server._capture_mouse_hook
    old_keyboard_handler = server._capture_keyboard_hook
    engine = MacroEngine()
    engine.state = "WAITING_SCROLL"
    server.engine = engine
    server.webview_window = None
    server._capture_mouse_hook = token
    server._capture_keyboard_hook = None
    keyboard.hook = lambda *_a, **_k: (_ for _ in ()).throw(
        RuntimeError("keyboard hook unavailable"))
    mouse.unhook = lambda handler: unhooked.append(handler)
    try:
        response = server.set_engine_state(
            server.SetStateRequest(state="WAITING_KEY"))
        retained_handler = server._capture_mouse_hook
    finally:
        mouse.unhook = real_mouse_unhook
        keyboard.hook = real_keyboard_hook
        server._capture_keyboard_hook = old_keyboard_handler
        server._capture_mouse_hook = old_mouse_handler
        server.webview_window = real_window
        server.engine = real_engine

    assert response.status_code == 503
    assert engine.state == "WAITING_SCROLL"
    assert retained_handler is token
    assert unhooked == []


def test_capture_cancel_finishes_even_if_old_hook_cannot_be_removed():
    import backend.server as server
    import mouse
    from macro_core import MacroEngine

    class Overlay:
        def __init__(self):
            self.closed = False

        def close(self):
            self.closed = True

    token = object()
    overlay = Overlay()
    window = _Window()
    real_engine = server.engine
    real_window = server.webview_window
    real_mouse_unhook = mouse.unhook
    old_mouse_handler = server._capture_mouse_hook
    engine = MacroEngine()
    engine.state = "WAITING_SCROLL"
    engine._recording_overlay = overlay
    server.engine = engine
    server.webview_window = window
    server._capture_mouse_hook = token
    mouse.unhook = lambda _handler: (_ for _ in ()).throw(
        RuntimeError("unhook unavailable"))
    try:
        server.on_esc_pressed()
        retained_handler = server._capture_mouse_hook
    finally:
        mouse.unhook = real_mouse_unhook
        server._capture_mouse_hook = old_mouse_handler
        server.webview_window = real_window
        server.engine = real_engine

    assert engine.state == "IDLE"
    assert overlay.closed is True
    assert engine._recording_overlay is None
    assert window.events == ["restore", "show"]
    assert retained_handler is token


def test_capture_stop_waits_for_inflight_wheel_event_before_returning():
    import backend.server as server
    import mouse
    from macro_core import MacroEngine

    real_engine = server.engine
    real_window = server.webview_window
    real_get_position = mouse.get_position
    old_mouse_handler = server._capture_mouse_hook
    engine = MacroEngine()
    engine.state = "WAITING_SCROLL"
    server.engine = engine
    server.webview_window = None
    server._capture_mouse_hook = None

    entered = threading.Event()
    release = threading.Event()
    stopped = threading.Event()
    result = {}

    def delayed_position():
        entered.set()
        release.wait(timeout=3)
        return 10, 20

    mouse.get_position = delayed_position
    event_thread = threading.Thread(
        target=server._on_mouse_scroll_capture,
        args=(mouse.WheelEvent(1, 1.0),),
        daemon=True,
    )
    stop_thread = threading.Thread(
        target=lambda: (
            result.setdefault("response", server.set_engine_state(
                server.SetStateRequest(state="WAITING_SCROLL"))),
            stopped.set(),
        ),
        daemon=True,
    )
    stopped_before_release = None
    try:
        event_thread.start()
        assert entered.wait(timeout=2)
        stop_thread.start()
        time.sleep(0.05)
        stopped_before_release = stopped.is_set()
        release.set()
    finally:
        release.set()
        event_thread.join(timeout=3)
        stop_thread.join(timeout=3)
        mouse.get_position = real_get_position
        server.undo_history.clear()
        server._capture_mouse_hook = old_mouse_handler
        server.webview_window = real_window
        server.engine = real_engine

    assert stopped_before_release is False
    assert stopped.is_set()
    assert result["response"]["state"] == "IDLE"
    assert engine.state == "IDLE"
    assert len(engine.actions) == 1


def test_recording_stop_waits_for_inflight_event_before_copying_preview():
    import mouse
    from macro_core import MacroEngine

    engine = MacroEngine()
    engine.is_recording = True
    engine.recording_paused = False
    engine.recorded_steps = []
    engine._recording_overlay = None
    engine.mouse_hook_handler = None
    engine.keyboard_hook_handler = None
    engine._record_button_presses["left"] = {"timestamp": 1.0, "path": [(10, 20)], "snap": None}

    entered = threading.Event()
    release = threading.Event()
    stopped = threading.Event()
    stop_result = {}
    real_get_position = mouse.get_position

    def delayed_position():
        entered.set()
        release.wait(timeout=3)
        return 10, 20

    mouse.get_position = delayed_position
    event_thread = threading.Thread(
        target=engine._on_mouse_recorded_event,
        args=(mouse.ButtonEvent("up", "left", 1.2),),
        daemon=True,
    )
    stop_thread = threading.Thread(
        target=lambda: (
            stop_result.setdefault("count", engine.stop_recording()),
            stopped.set(),
        ),
        daemon=True,
    )
    try:
        event_thread.start()
        assert entered.wait(timeout=2)
        stop_thread.start()
        time.sleep(0.05)
        release.set()
        event_thread.join(timeout=3)
        stop_thread.join(timeout=3)
    finally:
        release.set()
        mouse.get_position = real_get_position

    assert stopped.is_set()
    assert stop_result["count"] == 1
    assert len(engine._pending_record_steps) == 1
    assert engine._pending_record_steps[0]["type"] == "left"


@pytest.mark.parametrize("boundary", ["overlay", "mouse_hook"])
def test_cancelling_a_recording_start_does_not_replace_the_previous_review(monkeypatch, boundary):
    import backend.server as server
    from backend import recording_overlay
    import keyboard
    import mouse
    from macro_core import MacroEngine

    engine = MacroEngine(update_status_callback=lambda _message: None)
    engine.state = "RECORDING"
    engine.record_countdown_sec = 0
    engine._record_starting = True
    cancel_event = threading.Event()
    engine._record_cancel_event = cancel_event
    prior = [{"type": "left", "x": 10, "y": 20, "timestamp": 1.0, "duration_ms": 0}]
    engine._pending_record_steps = prior
    marker = object()
    calls = []

    class Overlay:
        def close(self):
            calls.append("close_overlay")

    def make_overlay(_message):
        if boundary == "overlay":
            server._cancel_recording_start()
        return Overlay()

    def hook_mouse(callback):
        calls.append("hook_mouse")
        if boundary == "mouse_hook":
            server._cancel_recording_start()
            callback(mouse.WheelEvent(1, 2.0))
        return marker

    monkeypatch.setattr(server, "engine", engine)
    for name in ("broadcast_state_update", "broadcast_status", "_restore_user_window"):
        monkeypatch.setattr(server, name, lambda *_args: None)
    monkeypatch.setattr(engine, "_current_cycle_record_origin", lambda: None)
    monkeypatch.setattr(recording_overlay, "RecordingOverlay", make_overlay)
    monkeypatch.setattr(mouse, "hook", hook_mouse)
    monkeypatch.setattr(mouse, "get_position", lambda: (50, 60))
    monkeypatch.setattr(mouse, "unhook", lambda token: calls.append(("unhook_mouse", token)))
    monkeypatch.setattr(keyboard, "hook", lambda _callback: calls.append("hook_keyboard") or object())
    monkeypatch.setattr(keyboard, "unhook", lambda _token: calls.append("unhook_keyboard"))

    server._begin_record_after_countdown(cancel_event)

    assert engine._pending_record_steps is prior
    assert not engine.is_recording and not engine._record_starting
    assert engine.state == "IDLE"
    assert engine._record_cancel_event is None
    expected = ["close_overlay"] if boundary == "overlay" else [
        "hook_mouse", "close_overlay", ("unhook_mouse", marker),
    ]
    assert calls == expected


@pytest.fixture
def captured_recording_hooks(monkeypatch):
    from types import SimpleNamespace

    import keyboard
    import mouse
    from backend import recording_overlay
    from macro_core import MacroEngine

    mouse_hooks, key_hooks = [], []

    def register(hooks):
        def add(callback):
            hooks.append(callback)
            return callback
        return add

    monkeypatch.setattr(mouse, "hook", register(mouse_hooks))
    monkeypatch.setattr(keyboard, "hook", register(key_hooks))
    monkeypatch.setattr(mouse, "get_position", lambda: (10, 20))
    monkeypatch.setattr(mouse, "unhook", lambda _hook: None)
    monkeypatch.setattr(keyboard, "unhook", lambda _hook: None)
    monkeypatch.setattr(recording_overlay, "RecordingOverlay", lambda _: SimpleNamespace(
        close=lambda: None, add_marker=lambda *_args: None, set_prompt=lambda _prompt: None,
        draw_path=lambda _points: None,
    ))
    monkeypatch.setattr("window_utils.ime_hangul", lambda: None)
    monkeypatch.setattr("window_utils.keyboard_layout", lambda: None)
    owner = MacroEngine(update_status_callback=lambda _message: None)
    monkeypatch.setattr(owner, "_current_cycle_record_origin", lambda: None)
    return owner, mouse_hooks, key_hooks


def test_delayed_hooks_from_a_previous_recording_cannot_write_into_the_next(captured_recording_hooks):
    import keyboard
    import mouse

    owner, mouse_hooks, key_hooks = captured_recording_hooks
    assert owner.start_recording()
    assert owner.stop_recording() == 0
    assert owner.start_recording()
    current = time.time()

    mouse_hooks[0](mouse.WheelEvent(1, current + 0.1))
    key_hooks[0](keyboard.KeyboardEvent("down", 0, name="x", time=current + 0.2))
    key_hooks[0](keyboard.KeyboardEvent("up", 0, name="x", time=current + 0.3))
    mouse_hooks[1](mouse.WheelEvent(-1, current + 1))
    key_hooks[1](keyboard.KeyboardEvent("down", 0, name="a", time=current + 1.1))
    key_hooks[1](keyboard.KeyboardEvent("up", 0, name="a", time=current + 1.2))

    assert owner.stop_recording() == 2
    assert [(step["type"], step.get("key")) for step in owner._pending_record_steps] == [
        ("scroll_down", None), ("key_tap", "a"),
    ]


def test_overlapping_mouse_buttons_keep_each_press_and_the_full_left_drag(monkeypatch, captured_recording_hooks):
    import mouse

    owner, mouse_hooks, _ = captured_recording_hooks
    owner.record_click_snaps = False
    position = [(10, 20)]
    monkeypatch.setattr(mouse, "get_position", lambda: position[0])
    assert owner.start_recording()
    hook, = mouse_hooks
    start = time.time()

    hook(mouse.ButtonEvent("down", "left", start + 0.1))
    position[0] = (50, 60)
    hook(mouse.MoveEvent(*position[0], start + 0.2))
    hook(mouse.ButtonEvent("down", "right", start + 0.3))
    position[0] = (70, 80)
    hook(mouse.MoveEvent(*position[0], start + 0.4))
    hook(mouse.ButtonEvent("up", "right", start + 0.5))
    position[0] = (100, 110)
    hook(mouse.ButtonEvent("up", "left", start + 0.7))

    assert owner.stop_recording() == 2
    click, drag = owner._pending_record_steps
    assert (click["type"], click["x"], click["y"]) == ("right", 50, 60)
    assert click["duration_ms"] == pytest.approx(200, abs=0.01)
    assert drag["type"] == "drag"
    assert drag["path"] == [(10, 20), (50, 60), (70, 80), (100, 110)]
    assert drag["duration_ms"] == pytest.approx(600, abs=0.01)


def test_hooks_delivered_after_resume_exclude_paused_inputs_and_click_pictures(monkeypatch, captured_recording_hooks):
    import keyboard
    import mouse

    owner, mouse_hooks, key_hooks = captured_recording_hooks
    owner.record_capture_key_up = True
    owner.record_click_snaps = True
    pictures_taken = []
    clock = [10.0]
    monkeypatch.setattr(time, "time", lambda: clock[0])
    monkeypatch.setattr(owner, "_grab_click_snap", lambda *coords: pictures_taken.append(coords))

    assert owner.start_recording()
    mouse_hook, = mouse_hooks
    key_hook, = key_hooks
    key_hook(keyboard.KeyboardEvent("down", 0, name="t", time=9.9))
    key_hook(keyboard.KeyboardEvent("up", 0, name="t", time=10.3))
    clock[0] = 11.0
    assert owner.toggle_recording_pause()
    clock[0] = 20.0
    assert owner.toggle_recording_pause()

    mouse_hook(mouse.ButtonEvent("down", "left", 12.0))
    mouse_hook(mouse.WheelEvent(1, 13.0))
    mouse_hook(mouse.ButtonEvent("up", "left", 20.1))
    key_hook(keyboard.KeyboardEvent("down", 0, name="p", time=14.0))
    key_hook(keyboard.KeyboardEvent("up", 0, name="p", time=20.2))
    key_hook(keyboard.KeyboardEvent("up", 0, name="q", time=20.3))

    mouse_hook(mouse.WheelEvent(-1, 20.4))
    key_hook(keyboard.KeyboardEvent("down", 0, name="a", time=20.5))
    key_hook(keyboard.KeyboardEvent("up", 0, name="a", time=20.6))

    assert owner.stop_recording() == 3
    assert not pictures_taken
    assert [(step["type"], step.get("key")) for step in owner._pending_record_steps] == [
        ("scroll_down", None), ("key_down", "a"), ("key_up", "a"),
    ]


@pytest.mark.parametrize(("delta", "expected"), [
    (2, ["scroll_up", "scroll_up"]),
    (-3, ["scroll_down", "scroll_down", "scroll_down"]),
    (0, []),
])
def test_recording_hook_keeps_whole_wheel_notches(captured_recording_hooks, delta, expected):
    import mouse

    owner, mouse_hooks, _ = captured_recording_hooks
    assert owner.start_recording()
    hook, = mouse_hooks
    hook(mouse.WheelEvent(delta, time.time() + 0.1))

    assert owner.stop_recording() == len(expected)
    assert [event["type"] for event in owner.get_pending_record_events()] == expected
    action_id = owner.commit_recording()
    if expected:
        action = owner.actions[action_id]
        assert action["buttons"] == expected
        assert action["coords"] == [(10, 20)] * len(expected)
    else:
        assert action_id is None


def test_recording_hook_accumulates_signed_high_resolution_wheel_units(captured_recording_hooks):
    import mouse

    owner, mouse_hooks, _ = captured_recording_hooks
    assert owner.start_recording()
    hook, = mouse_hooks
    start = time.time() + 0.1

    hook(mouse.WheelEvent(0.5, start))
    for offset in range(1, 180):
        hook(mouse.WheelEvent(-1 / 120, start + offset / 1000))
    assert owner.get_recording_progress()["recorded_event_count"] == 0
    hook(mouse.WheelEvent(-1 / 120, start + 0.180))

    assert owner.stop_recording() == 1
    assert [event["type"] for event in owner.get_pending_record_events()] == ["scroll_down"]


def test_recording_hook_drops_partial_wheel_movement_at_pause(monkeypatch, captured_recording_hooks):
    import mouse

    owner, mouse_hooks, _ = captured_recording_hooks
    clock = [10.0]
    monkeypatch.setattr(time, "time", lambda: clock[0])
    assert owner.start_recording()
    hook, = mouse_hooks

    hook(mouse.WheelEvent(0.75, 10.5))
    clock[0] = 11.0
    assert owner.toggle_recording_pause()
    hook(mouse.WheelEvent(0.75, 12.0))
    clock[0] = 20.0
    assert owner.toggle_recording_pause()
    hook(mouse.WheelEvent(0.75, 13.0))  # Queued during Pause, delivered after resume.
    hook(mouse.WheelEvent(0.5, 20.1))
    assert owner.get_recording_progress()["recorded_event_count"] == 0
    hook(mouse.WheelEvent(0.5, 20.2))

    assert owner.stop_recording() == 1
    assert [event["type"] for event in owner.get_pending_record_events()] == ["scroll_up"]


def test_recording_hook_drops_partial_wheel_movement_between_recordings(captured_recording_hooks):
    import mouse

    owner, mouse_hooks, _ = captured_recording_hooks
    assert owner.start_recording()
    mouse_hooks[0](mouse.WheelEvent(-0.75, time.time() + 0.1))
    first_count = owner.stop_recording()

    assert owner.start_recording()
    mouse_hooks[1](mouse.WheelEvent(-0.5, time.time() + 0.1))
    second_count = owner.stop_recording()

    assert (first_count, second_count) == (0, 0)


def test_server_shutdown_closes_pending_and_active_input_sessions():
    import backend.server as server
    import keyboard
    import mouse
    from macro_core import MacroEngine

    class Overlay:
        def __init__(self):
            self.closed = False

        def close(self):
            self.closed = True

    class EditorOverlay:
        def __init__(self):
            self.stopped = False

        def stop(self):
            self.stopped = True

    class StepOverlay:
        def __init__(self):
            self.stopped = False

        def stop(self):
            self.stopped = True

    real_engine = server.engine
    real_runtime = server.agent_runtime
    real_window = server.webview_window
    old_editor = (
        server.editor_overlay_instance, server.editor_mouse_hook_handler,
        server.editor_active, server.editor_current_points, server.editor_drag_index,
    )
    old_capture_hooks = (
        server._capture_mouse_hook, server._capture_keyboard_hook,
    )
    old_step_overlay = server._step_highlight_overlay
    old_screen_capture = server._SCREEN_CAPTURE_ACTIVE.is_set()
    real_mouse_unhook = mouse.unhook
    real_mouse_unhook_all = mouse.unhook_all
    real_keyboard_unhook_all = keyboard.unhook_all

    engine = MacroEngine()
    engine.state = "RECORDING"
    engine.is_recording = True
    engine.recorded_steps = []
    engine.mouse_hook_handler = None
    engine.keyboard_hook_handler = None
    engine._record_starting = True
    engine._record_cancel_event = threading.Event()
    recording_overlay = Overlay()
    engine._recording_overlay = recording_overlay
    editor_overlay = EditorOverlay()
    step_overlay = StepOverlay()
    calls = []

    server.engine = engine
    server.agent_runtime = None
    server.webview_window = None
    server.editor_overlay_instance = editor_overlay
    server.editor_mouse_hook_handler = object()
    server.editor_active = True
    server.editor_current_points = [[1, 2]]
    server.editor_drag_index = 0
    server._capture_mouse_hook = object()
    server._capture_keyboard_hook = object()
    server._step_highlight_overlay = step_overlay
    server._SCREEN_CAPTURE_ACTIVE.set()
    mouse.unhook = lambda _handler: calls.append("editor_unhook")
    mouse.unhook_all = lambda: calls.append("mouse_all")
    keyboard.unhook_all = lambda: calls.append("keyboard_all")
    cancel_event = engine._record_cancel_event
    try:
        asyncio.run(server.shutdown_event())
        capture_hooks_after = (
            server._capture_mouse_hook, server._capture_keyboard_hook,
        )
        screen_capture_after = server._SCREEN_CAPTURE_ACTIVE.is_set()
    finally:
        keyboard.unhook_all = real_keyboard_unhook_all
        mouse.unhook_all = real_mouse_unhook_all
        mouse.unhook = real_mouse_unhook
        if old_screen_capture:
            server._SCREEN_CAPTURE_ACTIVE.set()
        else:
            server._SCREEN_CAPTURE_ACTIVE.clear()
        server._step_highlight_overlay = old_step_overlay
        (server._capture_mouse_hook,
         server._capture_keyboard_hook) = old_capture_hooks
        (server.editor_overlay_instance, server.editor_mouse_hook_handler,
         server.editor_active, server.editor_current_points,
         server.editor_drag_index) = old_editor
        server.webview_window = real_window
        server.agent_runtime = real_runtime
        server.engine = real_engine

    assert cancel_event.is_set()
    assert engine._record_starting is False
    assert engine.is_recording is False
    assert engine.state == "IDLE"
    assert recording_overlay.closed is True
    assert editor_overlay.stopped is True
    assert step_overlay.stopped is True
    assert capture_hooks_after == (None, None)
    assert screen_capture_after is False
    assert calls == ["editor_unhook", "mouse_all", "keyboard_all"]
