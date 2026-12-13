# SPDX-FileCopyrightText: 2026 ORNel
# SPDX-License-Identifier: GPL-3.0-only
from macro_core import MacroEngine


def test_invalid_recording_playback_speeds_fall_back_to_one():
    engine = MacroEngine(update_status_callback=lambda _message: None)

    for value in (-1, 0, float("nan"), float("inf"), "fast", True, 10 ** 10000):
        assert engine._recording_playback_speed({
            "id": "recording", "type": "record", "playback_speed": value,
        }) == 1.0


def test_numeric_recording_playback_speed_is_preserved():
    engine = MacroEngine(update_status_callback=lambda _message: None)

    assert engine._recording_playback_speed({
        "id": "recording", "type": "record", "playback_speed": "1.5",
    }) == 1.5


def test_invalid_recording_delays_use_finite_defaults():
    engine = MacroEngine(update_status_callback=lambda _message: None)
    action = {"id": "recording", "type": "record"}

    for value in (-1, float("nan"), float("inf"), "slow", True, 10 ** 10000):
        assert engine._recording_delay(
            action, value, "ms", 2.0, 100.0, "누름 시간") == 0.05
    assert engine._recording_delay(
        action, "250", "ms", 2.0, 100.0, "누름 시간") == 0.125
    assert engine._recording_delay(
        action, 0, "s", 1.0, 1.0, "지점 간격") == 0.0


def test_non_list_recording_arrays_fall_back_to_empty_lists():
    engine = MacroEngine(update_status_callback=lambda _message: None)
    action = {"id": "recording", "type": "record", "durations": "100,200"}

    assert engine._recording_list(action, "durations") == []
    assert engine._recording_list(action, "missing") == []
    assert engine._recording_list({"durations": (100, 200)}, "durations") == (100, 200)
