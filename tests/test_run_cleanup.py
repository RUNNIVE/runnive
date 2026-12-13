# SPDX-FileCopyrightText: 2026 ORNel
# SPDX-License-Identifier: GPL-3.0-only
"""Regression tests for run startup, completion, and recorded-input cleanup."""


def _engine_with_actions(actions):
    from macro_core import MacroEngine

    statuses = []
    engine = MacroEngine(update_status_callback=statuses.append)
    engine.actions = {action["id"]: action for action in actions}
    engine.action_order = [action["id"] for action in actions]
    engine.cycles = [{
        "name": "cleanup cycle",
        "actions": [{"action_id": action["id"], "interval": 0} for action in actions],
        "loop_mode": "once",
    }]
    engine.global_sequence = [{
        "type": "cycle", "cycle_index": 0, "interval": 0,
        "loop_mode": "once", "loop_count": 1,
    }]
    engine.global_loop_mode = "count"
    engine.global_loop_count = 1
    engine.use_antiban = False
    return engine, statuses


def _join_run(engine):
    assert engine.macro_thread is not None
    engine.macro_thread.join(timeout=3)
    assert not engine.macro_thread.is_alive(), "macro worker did not finish"


def test_natural_completion_cleans_up_once_without_resume_checkpoint():
    action = {"id": "a", "name": "one", "type": "single", "coords": [[1, 1]]}
    engine, _ = _engine_with_actions([action])
    executed = []
    shown = []
    hidden = []
    stopped = []
    engine._execute_single_action = lambda current: executed.append(current["id"])
    engine.overlay_show_callback = lambda: shown.append(True)
    engine.overlay_hide_callback = lambda: hidden.append(True)
    engine.on_stop_callback = lambda: stopped.append(True)
    engine.last_stop_point = {"sequence_item_index": 0, "label": "stale"}

    assert engine.start_macro() is True
    _join_run(engine)

    assert executed == ["a"]
    assert engine.is_running is False
    assert engine.last_stop_point is None
    assert shown == [True]
    assert hidden == [True]
    assert stopped == [True]
    assert engine._finalize_started_run() is False


def test_start_resets_a_pending_stop_directive_from_the_previous_run():
    actions = [
        {"id": "a", "name": "one", "type": "single", "coords": [[1, 1]]},
        {"id": "b", "name": "two", "type": "single", "coords": [[2, 2]]},
    ]
    engine, _ = _engine_with_actions(actions)
    executed = []
    engine._execute_single_action = lambda current: executed.append(current["id"])
    engine.pending_stop_level = "action"

    assert engine.start_macro() is True
    _join_run(engine)

    assert executed == ["a", "b"]
    assert engine.pending_stop_level is None


def test_recorded_key_is_released_when_run_ends_without_key_up():
    import macro_core

    action = {
        "id": "key", "name": "held key", "type": "multi", "coords": [[0, 0]],
        "buttons": ["key_down"], "keys": ["shift"], "durations": [0],
        "intervals": [0], "interval_units": ["s"], "playback_speed": 1,
    }
    engine, _ = _engine_with_actions([action])
    events = []
    real_press = macro_core.keyboard.press
    real_release = macro_core.keyboard.release
    macro_core.keyboard.press = lambda key: events.append(("down", key))
    macro_core.keyboard.release = lambda key: events.append(("up", key))
    try:
        assert engine.start_macro() is True
        _join_run(engine)
    finally:
        macro_core.keyboard.press = real_press
        macro_core.keyboard.release = real_release

    assert events == [("down", "shift"), ("up", "shift")]
    assert engine._held_keys == set()


def test_recorded_mouse_button_is_released_when_hold_is_interrupted():
    import macro_core

    action = {
        "id": "mouse", "name": "held mouse", "type": "multi", "coords": [[3, 4]],
        "buttons": ["left"], "durations": [100], "intervals": [0],
        "interval_units": ["s"], "playback_speed": 1,
    }
    engine, _ = _engine_with_actions([action])
    events = []
    real_down = macro_core.pyautogui.mouseDown
    real_up = macro_core.pyautogui.mouseUp
    macro_core.pyautogui.mouseDown = lambda *a, **k: events.append("down")
    macro_core.pyautogui.mouseUp = lambda *a, **k: events.append("up")
    engine._is_running_value = True
    engine._sleep_with_check = lambda *a, **k: (_ for _ in ()).throw(
        macro_core.MacroTriggerException())
    try:
        raised = False
        try:
            engine._execute_single_action(action)
        except macro_core.MacroTriggerException:
            raised = True
    finally:
        macro_core.pyautogui.mouseDown = real_down
        macro_core.pyautogui.mouseUp = real_up
        engine._is_running_value = False

    assert raised is True
    assert events == ["down", "up"]


def test_start_endpoint_restores_window_and_reports_engine_rejection():
    import backend.server as server

    class RejectingEngine:
        is_running = False
        on_stop_callback = None

        def start_macro(self, **kwargs):
            return False

    class Window:
        def __init__(self):
            self.events = []

        def minimize(self):
            self.events.append("minimize")

        def restore(self):
            self.events.append("restore")

        def show(self):
            self.events.append("show")

    real_engine = server.engine
    real_runtime = server.agent_runtime
    real_window = server.webview_window
    real_broadcast = server.broadcast_state_update
    window = Window()
    server.engine = RejectingEngine()
    server.agent_runtime = None
    server.webview_window = window
    server.broadcast_state_update = lambda: None
    try:
        response = server.start_engine(server.EngineStartRequest())
    finally:
        server.engine = real_engine
        server.agent_runtime = real_runtime
        server.webview_window = real_window
        server.broadcast_state_update = real_broadcast

    assert response["status"] == "error"
    assert response["reason"] == "not_started"
    assert window.events == ["minimize", "restore", "show"]
