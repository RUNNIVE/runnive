# SPDX-FileCopyrightText: 2026 ORNel
# SPDX-License-Identifier: GPL-3.0-only
"""Breaking a cycle must leave its repetition loop, not only its step loop."""
from macro_core import MacroEngine, MacroTriggerException


def _engine(mode):
    engine = MacroEngine(update_status_callback=lambda message: None)
    engine.is_running = True
    engine.variables = {"items": "a\nb\nc", "ok": 0}
    engine.conditions = [{"name": "ok", "cond_type": "variable",
                          "var_name": "ok", "var_operator": "==", "var_value": 1}]
    engine.actions = {
        "first": {"id": "first", "name": "first", "type": "single",
                  "retry_enabled": True, "retry_cond_index": 0,
                  "retry_timeout": 0, "retry_max": 0, "retry_on_fail": "break_cycle"},
        "later": {"id": "later", "name": "later", "type": "single"},
    }
    engine.cycles = [{"name": "repeat", "loop_mode": mode, "loop_count": 3,
                      "for_each_var": "items",
                      "actions": [{"action_id": "first"}, {"action_id": "later"}]}]
    seen = []
    engine._execute_single_action = lambda action: seen.append(action["id"])
    return engine, seen


def test_retry_break_exits_count_cycle():
    engine, seen = _engine("count")
    engine._execute_cycle_logic(0)
    assert seen == ["first"], seen
    assert engine.is_running


def test_retry_break_exits_for_each_cycle():
    engine, seen = _engine("for_each")
    engine._execute_cycle_logic(0)
    assert seen == ["first"], seen
    assert engine.variables["항목"] == "a"


def test_trigger_break_exits_repeated_cycle():
    engine, seen = _engine("count")
    engine.variables["ok"] = 1
    engine.cycles[0]["actions"] = [
        {"action_id": "later"},
        {"type": "trigger", "cond_index": 0, "after_trigger": "break_cycle"},
        {"action_id": "first"},
    ]
    engine._execute_cycle_logic(0)
    assert seen == ["later"], seen


def test_break_continues_to_next_global_cycle():
    engine, seen = _engine("count")
    engine.cycles.append({"name": "next", "actions": [{"action_id": "later"}]})
    engine.global_sequence = [{"type": "cycle", "cycle_index": 0},
                              {"type": "cycle", "cycle_index": 1}]
    engine.global_loop_mode = "count"
    engine.global_loop_count = 1
    engine._macro_loop()
    assert seen == ["first", "later"], seen


def test_break_preserves_pending_stop_after_cycle():
    engine, seen = _engine("count")
    engine.pending_stop_level = "cycle"
    try:
        engine._execute_cycle_logic(0)
    except MacroTriggerException:
        pass
    assert not engine.is_running
    assert engine.pending_stop_level is None
    assert seen == ["first"]
