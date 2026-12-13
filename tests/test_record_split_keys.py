# SPDX-FileCopyrightText: 2026 ORNel
# SPDX-License-Identifier: GPL-3.0-only
"""Splitting a recording must preserve held modifier transitions."""
import macro_core
from tests.test_input_translation import _Recorder


def _transitions(calls):
    result = []
    for name, args, _ in calls:
        if name == "press_and_release":
            result.extend([("press", args[0]), ("release", args[0])])
        else:
            result.append((name, args[0]))
    return result


def test_split_keeps_ctrl_held_while_typing_c():
    engine = macro_core.MacroEngine()
    engine.actions = {"record": {"id": "record", "name": "copy", "type": "record",
        "coords": [[0, 0]] * 3, "buttons": ["key_down", "key_tap", "key_up"],
        "keys": ["ctrl", "c", "ctrl"], "intervals": [0, 0, 0]}}
    engine.action_order = ["record"]
    engine.cycles = [{"actions": [{"action_id": "record"}]}]
    engine.is_running = True
    engine.use_antiban = False
    engine._sleep_with_check = lambda *args: None
    keyboard = _Recorder()
    previous = macro_core.keyboard
    macro_core.keyboard = keyboard
    try:
        engine._execute_cycle_logic(0)
        before = _transitions(keyboard.calls)
        assert before == [("press", "ctrl"), ("press", "c"),
                          ("release", "c"), ("release", "ctrl")]
        keyboard.calls.clear()
        assert engine.split_record_action(0, 0)
        engine._execute_cycle_logic(0)
        assert _transitions(keyboard.calls) == before, (before, keyboard.calls)
    finally:
        macro_core.keyboard = previous
