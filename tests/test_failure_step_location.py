# SPDX-FileCopyrightText: 2026 ORNel
# SPDX-License-Identifier: GPL-3.0-only
"""Failure edit links use saved step indices; flowcharts use execution indices."""
from tests.test_cycle_break_repetition import _engine


def test_failure_location_keeps_disabled_and_marker_steps_in_index():
    engine, _ = _engine("once")
    engine.cycles[0]["actions"] = [
        {"action_id": "later", "enabled": False},
        {"type": "record_group_start"},
        {"action_id": "first"},
        {"type": "record_group_end"},
    ]
    engine._execute_cycle_logic(0)
    assert engine.last_failure["action_index"] == 2, engine.last_failure
    assert engine.execution_status["step_index"] == 0, "Flowchart execution index changed"
    step = engine.cycles[0]["actions"][engine.last_failure["action_index"]]
    assert step["action_id"] == "first"
