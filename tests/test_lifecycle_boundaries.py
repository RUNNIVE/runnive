# SPDX-FileCopyrightText: 2026 ORNel
# SPDX-License-Identifier: GPL-3.0-only
"""Regression tests for ninth-pass input ownership and helper lifecycle fixes."""

import json
import inspect
import threading
import time


def _runnable_engine(with_background_monitor=False):
    from macro_core import MacroEngine

    engine = MacroEngine()
    action = {"id": "a", "name": "one", "type": "single", "coords": [[1, 1]]}
    engine.actions = {"a": action}
    engine.action_order = ["a"]
    engine.cycles = [{
        "name": "cycle",
        "actions": [{"action_id": "a", "interval": 0}],
        "loop_mode": "once",
    }]
    engine.global_sequence = [{
        "type": "cycle", "cycle_index": 0, "interval": 0,
        "loop_mode": "once", "loop_count": 1,
    }]
    engine.global_loop_mode = "count"
    engine.global_loop_count = 1
    engine.use_antiban = False
    if with_background_monitor:
        engine.conditions = [{
            "name": "flag", "cond_type": "variable", "var_name": "x",
            "var_operator": "==", "var_value": 1,
        }]
        engine.variables = {"x": 0}
        engine.global_sequence.append({
            "type": "trigger", "condition_index": 0, "is_background": True,
            "after_trigger": "resume",
        })
    return engine


def test_old_condition_monitor_cannot_attach_to_a_new_run():
    engine = _runnable_engine(with_background_monitor=True)
    monitor_events = []
    monitor_exits = []

    def monitor(stop_event):
        monitor_events.append(stop_event)
        stop_event.wait(3)
        monitor_exits.append(stop_event)

    def block_action(_action):
        while engine.is_running:
            time.sleep(0.005)

    engine._condition_monitor_loop = monitor
    engine._execute_single_action = block_action
    assert engine.start_macro() is True
    deadline = time.time() + 1
    while not monitor_events and time.time() < deadline:
        time.sleep(0.005)
    first_thread = engine.condition_thread
    first_event = monitor_events[0]

    engine.stop_macro()
    assert first_event.is_set()
    assert not first_thread.is_alive()

    engine._execute_single_action = lambda _action: None
    assert engine.start_macro() is True
    engine.macro_thread.join(timeout=2)
    engine.condition_thread.join(timeout=2)
    assert len(monitor_events) == 2
    assert monitor_events[1] is not first_event
    assert len(monitor_exits) == 2


def test_macro_worker_start_failure_does_not_leave_running_state():
    import macro_core

    engine = _runnable_engine()
    stopped = []
    engine.on_stop_callback = lambda: stopped.append(True)

    class BrokenThread:
        def __init__(self, *args, **kwargs):
            pass

        def start(self):
            raise RuntimeError("thread unavailable")

        def is_alive(self):
            return False

    real_thread = macro_core.threading.Thread
    macro_core.threading.Thread = BrokenThread
    try:
        assert engine.start_macro() is False
    finally:
        macro_core.threading.Thread = real_thread

    assert engine.is_running is False
    assert engine._condition_stop_event.is_set()
    assert stopped == [True]


def test_recording_rejects_total_hook_failure():
    import keyboard
    import mouse

    engine = _runnable_engine()
    real_mouse_hook = mouse.hook
    real_keyboard_hook = keyboard.hook
    mouse.hook = lambda *_a, **_k: (_ for _ in ()).throw(RuntimeError("mouse hook"))
    keyboard.hook = lambda *_a, **_k: (_ for _ in ()).throw(RuntimeError("keyboard hook"))
    try:
        assert engine.start_recording() is False
    finally:
        mouse.hook = real_mouse_hook
        keyboard.hook = real_keyboard_hook

    assert engine.is_recording is False
    assert engine.mouse_hook_handler is None
    assert engine.keyboard_hook_handler is None


def test_recording_cleanup_continues_after_overlay_failure():
    import keyboard
    import mouse

    engine = _runnable_engine()
    released = []

    class BrokenOverlay:
        def close(self):
            raise RuntimeError("overlay close")

    engine.is_recording = True
    engine.recorded_steps = []
    engine._recording_overlay = BrokenOverlay()
    engine.mouse_hook_handler = object()
    engine.keyboard_hook_handler = object()
    real_mouse_unhook = mouse.unhook
    real_keyboard_unhook = keyboard.unhook
    mouse.unhook = lambda _handler: released.append("mouse")
    keyboard.unhook = lambda _handler: released.append("keyboard")
    try:
        assert engine.stop_recording() == 0
    finally:
        mouse.unhook = real_mouse_unhook
        keyboard.unhook = real_keyboard_unhook

    assert released == ["mouse", "keyboard"]
    assert engine._recording_overlay is None
    assert engine.mouse_hook_handler is None
    assert engine.keyboard_hook_handler is None


def test_overlay_thread_startup_errors_reach_the_caller():
    import backend.editor_overlay as editor_overlay
    import backend.recording_overlay as recording_overlay

    def fail_tk():
        raise RuntimeError("tk unavailable")

    for module, cls in (
        (editor_overlay, editor_overlay.EditorOverlay),
        (recording_overlay, recording_overlay.RecordingOverlay),
    ):
        real_tk = module.tk.Tk
        module.tk.Tk = fail_tk
        try:
            raised = False
            try:
                cls()
            except RuntimeError:
                raised = True
            assert raised is True
        finally:
            module.tk.Tk = real_tk


def test_recording_overlay_names_the_actual_stop_hotkey():
    from backend.recording_overlay import RecordingOverlay

    default = inspect.signature(RecordingOverlay.__init__).parameters["prompt_text"].default
    assert "F8" in default
    assert "F10" not in default


class _Window:
    def __init__(self):
        self.events = []

    def minimize(self):
        self.events.append("minimize")

    def restore(self):
        self.events.append("restore")

    def show(self):
        self.events.append("show")


class _LogEngine:
    def __init__(self):
        self.logs = []
        self.actions = {}
        self.is_running = False
        self.is_recording = False
        self._record_starting = False

    def _log_and_notify(self, context, exc, **_kwargs):
        self.logs.append((context, str(exc)))


def test_capture_failure_always_restores_the_main_window():
    import backend.screen_capture as screen_capture
    import backend.server as server

    real_engine = server.engine
    real_window = server.webview_window
    real_capture = screen_capture.capture_region_base64
    real_sleep = time.sleep
    window = _Window()
    server.engine = _LogEngine()
    server.webview_window = window
    screen_capture.capture_region_base64 = lambda: (_ for _ in ()).throw(RuntimeError("tk"))
    time.sleep = lambda _seconds: None
    try:
        response = server.api_capture_screen_region()
    finally:
        time.sleep = real_sleep
        screen_capture.capture_region_base64 = real_capture
        server.webview_window = real_window
        server.engine = real_engine

    assert response["status"] == "error"
    assert window.events == ["minimize", "restore", "show"]


def test_editor_hook_failure_rolls_back_overlay_and_state():
    import backend.editor_overlay as editor_overlay
    import backend.server as server

    stopped = []

    class Overlay:
        is_running = True

        def update_points(self, *_args, **_kwargs):
            pass

        def stop(self):
            stopped.append(True)

    real_cls = editor_overlay.EditorOverlay
    real_hook = server.mouse.hook
    real_engine = server.engine
    old_state = (
        server.editor_overlay_instance,
        server.editor_mouse_hook_handler,
        server.editor_active,
        server.editor_current_points,
    )
    editor_overlay.EditorOverlay = Overlay
    server.mouse.hook = lambda *_a, **_k: (_ for _ in ()).throw(RuntimeError("hook"))
    server.engine = _LogEngine()
    server.editor_overlay_instance = None
    server.editor_mouse_hook_handler = None
    server.editor_active = False
    server.editor_current_points = []
    try:
        response = server.start_editor(server.EditorStartRequest(action_type="single", points=[[1, 2]]))
    finally:
        editor_overlay.EditorOverlay = real_cls
        server.mouse.hook = real_hook
        server.engine = real_engine
        (server.editor_overlay_instance,
         server.editor_mouse_hook_handler,
         server.editor_active,
         server.editor_current_points) = old_state

    assert response["status"] == "error"
    assert stopped == [True]


def test_record_countdown_blocks_main_and_agent_starts():
    import backend.server as server
    from backend.agent_runtime import AgentRuntime, AgentRuntimeError

    class Engine(_LogEngine):
        def start_macro(self, **_kwargs):
            raise AssertionError("start must be rejected before reaching the engine")

    real_engine = server.engine
    real_runtime = server.agent_runtime
    engine = Engine()
    engine._record_starting = True
    server.engine = engine
    server.agent_runtime = None
    try:
        response = server.start_engine(server.EngineStartRequest())
        body = json.loads(response.body)
        assert response.status_code == 409
        assert body["reason"] == "recording_active"

        runtime = AgentRuntime(saves_dir=".", script_assets_dir=".")
        rejected = None
        try:
            runtime.start_run("current", engine)
        except AgentRuntimeError as exc:
            rejected = exc
        assert rejected is not None
        assert rejected.code == "recording"
    finally:
        server.engine = real_engine
        server.agent_runtime = real_runtime


def test_action_test_thread_failure_releases_input_reservation():
    import backend.server as server

    class BrokenThread:
        def __init__(self, *args, **kwargs):
            pass

        def start(self):
            raise RuntimeError("thread unavailable")

    engine = _LogEngine()
    engine.actions = {"a": {"id": "a"}}
    real_engine = server.engine
    real_runtime = server.agent_runtime
    real_thread = server.threading.Thread
    server.engine = engine
    server.agent_runtime = None
    server.threading.Thread = BrokenThread
    server._ACTION_TEST_ACTIVE.clear()
    try:
        response = server.test_run_action(server.ActionTestRunRequest(action_id="a"))
    finally:
        server._ACTION_TEST_ACTIVE.clear()
        server.threading.Thread = real_thread
        server.agent_runtime = real_runtime
        server.engine = real_engine

    assert response["reason"] == "thread_start_failed"
    assert server._ACTION_TEST_ACTIVE.is_set() is False


def test_coordinate_capture_blocks_every_macro_start_path_and_action_test():
    import backend.server as server
    from backend.agent_runtime import AgentRuntime, AgentRuntimeError

    called = threading.Event()

    class Engine(_LogEngine):
        state = "WAITING_SINGLE"

        def start_macro(self, **_kwargs):
            raise AssertionError("capture session must reject main start")

        def test_run_action(self, *_args, **_kwargs):
            called.set()
            return {"status": "ok"}

    real_engine = server.engine
    real_runtime = server.agent_runtime
    real_window = server.webview_window
    engine = Engine()
    engine.actions = {"a": {"id": "a"}}
    server.engine = engine
    server.agent_runtime = None
    server.webview_window = None
    server._ACTION_TEST_ACTIVE.clear()
    try:
        response = server.start_engine(server.EngineStartRequest())
        assert response.status_code == 409
        assert json.loads(response.body)["reason"] == "capture_active"

        runtime = AgentRuntime(saves_dir=".", script_assets_dir=".")
        rejected = None
        try:
            runtime.start_run("current", engine)
        except AgentRuntimeError as exc:
            rejected = exc
        assert rejected is not None
        assert rejected.code == "capture_active"

        action_response = server.test_run_action(server.ActionTestRunRequest(action_id="a"))
        assert action_response["reason"] == "capture_active"
        assert called.is_set() is False
    finally:
        server._ACTION_TEST_ACTIVE.clear()
        server.webview_window = real_window
        server.agent_runtime = real_runtime
        server.engine = real_engine


def test_structural_edits_are_locked_during_recording_and_coordinate_capture():
    import backend.server as server

    real_engine = server.engine
    engine = _LogEngine()
    server.engine = engine
    try:
        engine.is_recording = True
        assert server._structural_edit_is_locked("/api/action/edit") is True

        engine.is_recording = False
        engine.state = "WAITING_SCROLL"
        assert server._structural_edit_is_locked("/api/action/edit") is True
        assert server._structural_edit_is_locked("/api/engine/set_state") is False

        engine.state = "IDLE"
        assert server._structural_edit_is_locked("/api/action/edit") is False
    finally:
        server.engine = real_engine


def test_capture_state_api_rejects_internal_state_without_committing_pending_points():
    import backend.server as server
    from macro_core import MacroEngine

    real_engine = server.engine
    real_window = server.webview_window
    engine = MacroEngine()
    engine.state = "WAITING_MULTI"
    engine._temp_multi_coords = [(10, 20)]
    engine._temp_capture_relative = False
    server.engine = engine
    server.webview_window = None
    try:
        response = server.set_engine_state(server.SetStateRequest(state="WAITING_DRAG_END"))
        assert response.status_code == 400
        assert json.loads(response.body)["reason"] == "invalid_capture_state"
        assert engine.state == "WAITING_MULTI"
        assert engine.actions == {}
        assert engine._temp_multi_coords == [(10, 20)]
    finally:
        server.webview_window = real_window
        server.engine = real_engine


def test_f10_style_stop_cancels_recording_countdown_before_hooks_start():
    import backend.server as server

    started = []

    class Engine(_LogEngine):
        state = "IDLE"
        record_countdown_sec = 1

        def start_recording(self):
            started.append(True)
            self.is_recording = True
            return True

        def stop_macro(self):
            self.is_running = False

    real_engine = server.engine
    real_runtime = server.agent_runtime
    real_window = server.webview_window
    real_broadcast = server.broadcast_state_update
    engine = Engine()
    window = _Window()
    server.engine = engine
    server.agent_runtime = None
    server.webview_window = window
    server.broadcast_state_update = lambda: None
    try:
        response = server.toggle_record()
        assert response["status"] == "starting"
        assert engine._record_starting is True
        server.stop_engine()
        time.sleep(1.15)
    finally:
        server.broadcast_state_update = real_broadcast
        server.webview_window = real_window
        server.agent_runtime = real_runtime
        server.engine = real_engine

    assert started == []
    assert engine._record_starting is False
    assert engine.state == "IDLE"
    assert window.events[:1] == ["minimize"]
    assert "restore" in window.events and "show" in window.events
