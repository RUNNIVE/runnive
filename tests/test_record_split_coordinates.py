# SPDX-FileCopyrightText: 2026 ORNel
# SPDX-License-Identifier: GPL-3.0-only
"""Splitting a window-relative recording must not move its input targets."""
from macro_core import MacroEngine


def _split_and_resolve(method):
    engine = MacroEngine()
    engine.actions = {"record": {"id": "record", "name": "relative recording",
        "type": "record", "coord_space": "relative", "coords": [[10, 20]],
        "buttons": ["left"], "durations": [100], "intervals": [0],
        "interval_units": ["s"]}}
    engine.action_order = ["record"]
    engine.cycles = [{"name": "bound", "actions": [{"action_id": "record"}]}]
    engine._current_bound_hwnd = 123
    engine._current_bound_window_rect = (100, 200, 500, 600)
    expected = engine._resolve_action_coords(engine.actions["record"])
    assert expected == [(110, 220)], expected
    assert getattr(engine, method)(0, 0)
    actions = [engine.actions[step["action_id"]] for step in engine.cycles[0]["actions"]
               if "action_id" in step]
    assert len(actions) == 1
    assert engine._resolve_action_coords(actions[0]) == expected, actions[0]


def test_general_split_preserves_relative_coordinates():
    _split_and_resolve("split_record_action")


def test_simple_split_preserves_relative_coordinates():
    _split_and_resolve("split_record_action_simple")


def test_splitting_disabled_recording_keeps_its_steps_disabled():
    for method in ("split_record_action", "split_record_action_simple"):
        engine = MacroEngine()
        engine.actions = {"record": {"id": "record", "type": "record",
            "name": "disabled recording", "coords": [[10, 20]], "buttons": ["left"]}}
        engine.action_order = ["record"]
        engine.cycles = [{"actions": [{"action_id": "record", "enabled": False}]}]
        assert getattr(engine, method)(0, 0)
        engine.is_running = True
        seen = []
        engine._execute_single_action = lambda action: seen.append(action)
        engine._execute_cycle_logic(0)
        assert not seen, f"{method} re-enabled a disabled recording"
