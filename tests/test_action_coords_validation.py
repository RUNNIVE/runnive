# SPDX-FileCopyrightText: 2026 ORNel
# SPDX-License-Identifier: GPL-3.0-only
from macro_core import MacroEngine


def test_malformed_action_coords_are_skipped_as_one_unit():
    engine = MacroEngine(update_status_callback=lambda _message: None)

    malformed = (
        "1,2", [1], [[1]], [[1, 2, 3]], [[True, 2]],
        [[float("nan"), 2]], [[float("inf"), 2]], [[10 ** 10000, 2]],
    )
    for coords in malformed:
        assert engine._normalized_action_coords({
            "id": "action", "type": "single", "coords": coords,
        }) == []


def test_numeric_action_coords_are_normalized_and_relative_coords_translate():
    engine = MacroEngine(update_status_callback=lambda _message: None)
    action = {"id": "action", "type": "single", "coords": [["-10", "2.5"]]}

    assert engine._normalized_action_coords(action) == [(-10.0, 2.5)]
    action["coord_space"] = "relative"
    engine._current_bound_window_rect = (100, 200, 500, 600)
    assert engine._resolve_action_coords(action) == [(90, 202)]


def test_malformed_recording_paths_stop_before_input():
    engine = MacroEngine(update_status_callback=lambda _message: None)

    malformed = (
        "path", ["path"], [[[1]]], [[[True, 2]]],
        [[[float("nan"), 2]]], [[[float("inf"), 2]]], [[[10 ** 10000, 2]]],
    )
    for paths in malformed:
        assert engine._resolve_action_paths({
            "id": "recording", "type": "record", "paths": paths,
        }) is None


def test_recording_paths_normalize_and_translate_relative_points():
    engine = MacroEngine(update_status_callback=lambda _message: None)
    action = {
        "id": "recording", "type": "record",
        "paths": [None, [], [["-10", "2.5"], [20, 30]]],
    }

    assert engine._resolve_action_paths(action) == [
        None, [], [(-10.0, 2.5), (20.0, 30.0)],
    ]
    action["coord_space"] = "relative"
    engine._current_bound_window_rect = (100, 200, 500, 600)
    assert engine._resolve_action_paths(action) == [
        None, [], [(90, 202), (120, 230)],
    ]
