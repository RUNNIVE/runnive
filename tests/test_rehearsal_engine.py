# SPDX-FileCopyrightText: 2026 ORNel
# SPDX-License-Identifier: GPL-3.0-only
import importlib
import importlib.util
from dataclasses import replace

import pytest


def _modules():
    assert importlib.util.find_spec("backend.rehearsal_engine") is not None, "장면 리허설 실행기가 필요합니다"
    return (
        importlib.import_module("backend.rehearsal_model"),
        importlib.import_module("backend.rehearsal_engine"),
    )


def _exercise(delay, *, query=True, cell="B4", fixed_wait=None, copy_key="c",
              sample=False, limits=None, cancelled=None, transfer_step=None,
              transfer_action=None, cycle_fields=None, later_step=None, trigger_fields=None,
              start_fields=None, lookup_action=None, expected_value="DEMO-001"):
    model, runner = _modules()
    wrong_click = (30, 20 if cell == "B4" else 60)
    data = {
        "lookup": {"type": "single", "coords": [[25, 15]]},
        "transfer": {
            "type": "record",
            "buttons": ["left", "key_down", "key_tap", "key_up", "key_down",
                        "key_tap", "key_up", "left", "key_down", "key_tap", "key_up"],
            "keys": ["", "ctrl", copy_key, "ctrl", "alt", "tab", "alt",
                     "", "ctrl", "v", "ctrl"],
            "coords": [[45, 60], [0, 0], [0, 0], [0, 0], [0, 0],
                       [0, 0], [0, 0], list(wrong_click), [0, 0], [0, 0], [0, 0]],
            "intervals": [0] * 11,
            "interval_units": ["ms"] * 11,
            "durations": [0] * 11,
        },
    }
    if fixed_wait is None:
        steps = (
            [{"action_id": "lookup", "interval": 0}] if query else []
        ) + [{
            "type": "trigger", "cond_index": 0, "timeout": 3000, "timeout_unit": "ms",
            "not_detected_action": "stop",
            **(trigger_fields or {}),
        }, {"action_id": "transfer", "interval": 0}, {"type": "trigger_end"}]
    else:
        steps = [
            {"action_id": "lookup", "interval": fixed_wait, "interval_unit": "ms"},
            {"action_id": "transfer", "interval": 0},
        ]
    initial = model.InitialState(cells=(("B4", ""), ("B5", "keep")))
    expectations = (
        model.CellExpectation("B4", "" if delay is None else expected_value, 0 if delay is None else 1),
        model.CellExpectation("B5", "keep", 0),
    )
    scene = model.ScenarioVersion(
        revision="orders-v1",
        targets=(
            model.Target("query", "browser", (10, 5, 90, 40)),
            model.Target("order", "browser", (10, 45, 90, 90)),
            model.Target("B4", "sheet", (15, 5, 70, 39)),
            model.Target("B5", "sheet", (15, 46, 70, 91)),
        ),
        initial=initial,
        response_ms=delay,
        order_value="DEMO-001",
        ready_condition=0,
        expectations=expectations,
        expect_timeout=delay is None,
        examples=(model.ExampleOutput("transfer", 2, "DEMO-001"),) if sample else (),
    )
    data["lookup"].update(lookup_action or {})
    data["transfer"].update(transfer_action or {})
    next(step for step in steps if step.get("action_id") == "transfer").update(transfer_step or {})
    if later_step:
        steps.append(later_step)
    snapshot = model.MacroSnapshot(
        "edit-37", data, ({"actions": steps, **(cycle_fields or {})},), ready_condition_indices=frozenset({0}),
    )
    program = runner.compile_rehearsal(snapshot, scene, model.StepScope(0))
    start = replace(initial, **(start_fields or {}))
    return runner.run_rehearsal(program, scene, start, limits=limits, cancelled=cancelled)


@pytest.mark.parametrize("delay", [300, 2400])
def test_writes_only_the_expected_cell_after_a_response(delay):
    result = _exercise(delay)
    assert result.verdict == "passed"
    assert dict(result.final_state.cells) == {"B4": "DEMO-001", "B5": "keep"}
    writes = [event for event in result.trace if event.kind == "cell_write"]
    assert [(event.virtual_ms, event.details["cell"]) for event in writes] == [(delay, "B4")]
    assert writes[0].step.slot == 9
    assert all(assertion.status == "passed" for assertion in result.assertions)


def test_response_requires_query():
    result = _exercise(300, query=False)
    assert result.verdict == "failed"
    assert result.stop_reason == "condition_timeout"
    assert "response_ready" not in {event.kind for event in result.trace}
    assert dict(result.final_state.cells) == {"B4": "", "B5": "keep"}


@pytest.mark.parametrize(("response_ms", "page", "trace"), [
    (0, "ready", [("query", 0), ("response_ready", 0)]),
    (1, "loading", [("query", 0)]),
])
def test_final_query_includes_only_responses_due_at_the_end_time(response_ms, page, trace):
    model, runner = _modules()
    initial = model.InitialState()
    scene = model.ScenarioVersion(
        "fixture", (model.Target("query", "browser", (10, 5, 90, 40)),),
        initial, response_ms, "DEMO-001", None, (model.CellExpectation("B4", "", 0),),
    )
    macro = model.MacroSnapshot(
        "edit-37", {"lookup": {"type": "single", "coords": [[25, 15]]}},
        ({"actions": [{"action_id": "lookup", "interval": 0}]},),
    )

    program = runner.compile_rehearsal(macro, scene, model.StepScope(0))
    result = runner.run_rehearsal(program, scene, initial)

    assert result.verdict == "passed"
    assert result.duration_ms == 0
    assert result.final_state.page == page
    assert [(event.kind, event.virtual_ms) for event in result.trace] == trace


def test_trigger_alert_is_unverified_without_hiding_the_confirmed_cell_writes():
    result = _exercise(300, trigger_fields={"remote_alert_on_trigger": True})
    assert result.verdict == "unverified"
    assert result.stop_reason == "finished"
    difference = result.first_difference
    assert difference is not None and difference.details["reason"] == "trigger_alert"
    condition_met = next(event for event in result.trace if event.kind == "condition_met")
    assert (difference.step, difference.virtual_ms) == (condition_met.step, condition_met.virtual_ms)
    assert condition_met.sequence < difference.sequence
    assert dict(result.final_state.cells) == {"B4": "DEMO-001", "B5": "keep"}
    assert all(assertion.status == "passed" for assertion in result.assertions)


def test_trigger_alert_does_not_make_an_expected_no_response_timeout_unverified():
    result = _exercise(None, trigger_fields={"remote_alert_on_trigger": True})
    assert result.verdict == "expected_stop"
    assert result.stop_reason == "condition_timeout"
    assert result.first_difference is None
    assert not any(event.details.get("reason") == "trigger_alert" for event in result.trace)


def test_unverified_trigger_alert_does_not_displace_a_later_observed_wrong_write():
    result = _exercise(300, cell="B5", trigger_fields={"remote_alert_on_trigger": True})
    assert result.verdict == "failed"
    alert = next(event for event in result.trace if event.details.get("reason") == "trigger_alert")
    wrong_write = next(event for event in result.trace if event.kind == "cell_write")
    assert alert.sequence < wrong_write.sequence
    assert result.first_difference == wrong_write


def test_oracle_is_independent_of_macro():
    result = _exercise(300, cell="B5")
    assert result.verdict == "failed"
    assert dict(result.final_state.cells) == {"B4": "", "B5": "DEMO-001"}
    assert result.first_difference.step.action_id == "transfer"
    assert {a.cell: a.status for a in result.assertions} == {"B4": "failed", "B5": "failed"}


def test_a_fixed_wait_can_be_too_short():
    result = _exercise(2400, fixed_wait=1000)
    assert result.verdict == "failed"
    assert result.first_difference.step.slot == 0
    assert result.first_difference.virtual_ms == 1000


def test_wait_shorter_than_response_by_less_than_one_millisecond_stays_short():
    result = _exercise(300, fixed_wait=299.6)
    assert result.verdict == "failed"
    assert result.first_difference.details["reason"] == "target_not_ready"
    assert result.first_difference.virtual_ms == 299.6


def test_fractional_recorded_waits_count_towards_the_response_time():
    result = _exercise(300, fixed_wait=299.4, lookup_action={
        "type": "record", "coords": [[25, 15], [0, 0], [0, 0]],
        "buttons": ["left", "key_down", "key_up"], "keys": ["", "ctrl", "ctrl"],
        "intervals": [0.3, 0.3, 0], "interval_units": ["ms"] * 3, "durations": [0] * 3,
    })
    assert result.verdict == "passed"
    assert next(event.virtual_ms for event in result.trace if event.kind == "order_selected") == 300


def test_no_response_stops_without_changing_cells():
    result = _exercise(None)
    assert result.verdict == "expected_stop"
    assert result.stop_reason == "condition_timeout"
    assert result.trace[-1].virtual_ms == 3000
    assert all(event.kind != "cell_write" for event in result.trace)


def test_wait_end_and_event_order_are_deterministic():
    result = _exercise(3000)
    assert result.verdict == "passed"
    events = [event.kind for event in result.trace if event.virtual_ms == 3000]
    assert events.index("response_ready") < events.index("condition_met")
    assert result == _exercise(3000)


def test_unknown_or_injected_output_keeps_scope():
    unsupported = _exercise(300, copy_key="x")
    assert unsupported.verdict == "unverified"
    assert dict(unsupported.final_state.cells)["B4"] == ""
    with_sample = _exercise(300, copy_key="x", sample=True)
    assert with_sample.verdict == "unverified"
    assert dict(with_sample.final_state.cells)["B4"] == "DEMO-001"
    assert {a.cell: a.status for a in with_sample.assertions}["B4"] == "example_only"


def test_cancel_and_limits_are_not_pass():
    model, _ = _modules()
    assert _exercise(300, cancelled=lambda: True).verdict == "cancelled"
    limited = _exercise(300, limits=model.RunLimits(max_steps=2))
    assert limited.verdict == "limit"
    assert all(event.kind != "cell_write" for event in limited.trace)


@pytest.mark.parametrize("count", [1, " 1 ", 1.0])
def test_saved_count_one_step_remains_executable(count):
    result = _exercise(300, transfer_step={"loop_mode": "count", "loop_count": count})
    assert result.verdict == "passed"


@pytest.mark.parametrize("count", ["2", True, 1.25])
def test_other_count_shapes_are_not_silently_confirmed_as_one_run(count):
    result = _exercise(300, transfer_step={"loop_mode": "count", "loop_count": count})
    assert result.verdict == "unverified"
    assert result.first_difference.details["reason"] == "timing_rule"


@pytest.mark.parametrize("order", ["3-1-2", None])
def test_unmodeled_order_cannot_produce_a_pass(order):
    result = _exercise(300, cycle_fields={"action_order_str": order})
    assert result.verdict == "unverified"
    assert result.first_difference.details["reason"] == "cycle_order"
    assert dict(result.final_state.cells)["B4"] == ""


@pytest.mark.parametrize("cycle_fields", [
    {"loop_mode": "count", "loop_count": 2},
    {"loop_mode": "duration", "loop_duration": 3},
    {"loop_mode": "for_each", "for_each_var": "rows"},
])
def test_repeated_cycles_do_not_pass_as_a_single_scene_run(cycle_fields):
    result = _exercise(300, cycle_fields=cycle_fields)
    assert result.verdict == "unverified"
    assert result.first_difference.details["reason"] == "cycle_repeat"
    assert not any(event.kind == "cell_write" for event in result.trace)


def test_saved_count_one_cycle_still_runs_in_the_scene():
    assert _exercise(300, cycle_fields={"loop_mode": "count", "loop_count": 1}).verdict == "passed"


def _location_only(result):
    return [event for event in result.trace if event.kind == "picture_location_only"]


def test_a_recorded_click_picture_linked_to_an_input_slot_checks_only_the_location():
    # 2026-12-05: 그림이 붙은 클릭에서 멈추지 않고, 위치만 확인했다고 남긴 채 끝까지 간다.
    result = _exercise(300, transfer_action={
        "click_snaps": {"slot:0": "synthetic-sample"}, "click_snap_slots": ["slot:0"],
    })
    assert result.verdict == "passed"
    assert result.location_only_checks == 1
    [event] = _location_only(result)
    assert (event.step.slot, event.details["target"]) == (0, "order")
    assert dict(result.final_state.cells)["B4"] == "DEMO-001"


def test_active_recorded_click_verification_checks_only_the_location():
    result = _exercise(300, transfer_action={"click_snaps": {"left@45,60": "synthetic-sample"}})
    assert result.verdict == "passed"
    assert result.location_only_checks == 1
    assert _location_only(result)[0].step.slot == 0
    assert result.final_state.selected_order


def test_a_picture_click_outside_the_scene_target_is_not_verified():
    # 위치만 확인한다고 했으니, 위치가 모의 영역을 벗어나면 확인됨이 될 수 없다.
    coords = [[500, 60], [0, 0], [0, 0], [0, 0], [0, 0], [0, 0],
              [0, 0], [30, 20], [0, 0], [0, 0], [0, 0]]
    result = _exercise(300, transfer_action={"coords": coords, "click_snaps": {"left@500,60": "synthetic"}})
    assert result.verdict == "unverified"
    assert result.first_difference.details["reason"] == "target"
    assert result.location_only_checks == 0


def test_unreadable_click_pictures_still_stop_the_scene():
    result = _exercise(300, transfer_action={"click_snaps": ["synthetic-sample"]})
    assert result.verdict == "unverified"
    assert result.first_difference.details["reason"] == "click_verification"
    assert not result.final_state.selected_order


@pytest.mark.parametrize("fields", [
    {"click_snaps": {"left@45,60": "synthetic-sample"}, "verify_clicks": False},
    {"click_snaps": {"left@500,60": "synthetic-sample"}},
])
def test_disabled_or_unrelated_click_checks_do_not_block_the_scene(fields):
    result = _exercise(300, transfer_action=fields)
    assert result.verdict == "passed"
    assert result.location_only_checks == 0


def test_wrong_cell_stays_proven_if_a_later_step_is_unsupported():
    result = _exercise(300, cell="B5", later_step={"type": "variable_edit", "action_id": "lookup"})
    assert result.verdict == "failed"
    assert result.stop_reason == "unsupported"
    assert result.first_difference.details["cell"] == "B5"


def test_a_wrong_final_write_cannot_become_unverified_when_a_later_step_is_unsupported():
    result = _exercise(300, expected_value="OTHER-ORDER",
                       later_step={"type": "variable_edit", "action_id": "lookup"})
    assert result.verdict == "failed"
    assert result.stop_reason == "unsupported"
    assert result.first_difference.details["cell"] == "B4"
    b4 = next(check for check in result.assertions if check.cell == "B4")
    assert b4.status == "failed"
    assert b4.observed_writes == b4.expected_writes == 1
    assert (b4.expected, b4.observed) == ("OTHER-ORDER", "DEMO-001")


@pytest.mark.parametrize("point", [(89.9, 15.5), ("89.9", "15.5")])
def test_scene_uses_the_same_pixel_as_a_saved_single_click(point):
    result = _exercise(300, lookup_action={"coords": [point]})
    assert result.verdict == "passed"
    assert dict(result.final_state.cells)["B4"] == "DEMO-001"


@pytest.mark.parametrize("picture", [False, True])
def test_scene_resolves_legacy_recorded_clicks_and_their_picture_keys(picture):
    coords = [["89.9", 60.75], [0, 0], [0, 0], [0, 0], [0, 0], [0, 0],
              [0, 0], [30, 20], [0, 0], [0, 0], [0, 0]]
    snaps = {"left@89,60": "synthetic-picture"} if picture else {}
    result = _exercise(300, transfer_action={"coords": coords, "click_snaps": snaps})
    assert result.location_only_checks == (1 if picture else 0)
    if picture:
        # 소수 좌표도 실제 재생과 같은 그림 이름(left@89,60)으로 찾았다는 뜻이다.
        assert _location_only(result)[0].step.slot == 0
    assert result.verdict == "passed"
    assert dict(result.final_state.cells)["B4"] == "DEMO-001"


def test_invalid_saved_coordinate_modes_are_reported_as_unsupported():
    result = _exercise(300, transfer_action={"coord_space": []})
    assert result.verdict == "unverified"
    assert dict(result.final_state.cells)["B4"] == ""


@pytest.mark.parametrize(("fields", "reason"), [
    ({"coords": [[45, 60], [], [0, 0], [0, 0], [0, 0], [0, 0],
                 [0, 0], [30, 20], [0, 0], [0, 0], [0, 0]]}, "coordinates"),
    ({"paths": "broken"}, "recorded_path"),
    ({"paths": [[[0, 0], [1]]]}, "recorded_path"),
])
def test_rehearsal_cannot_confirm_recorded_actions_that_playback_skips(fields, reason):
    result = _exercise(300, transfer_action=fields)
    assert result.verdict == "unverified"
    assert result.first_difference.details["reason"] == reason
    assert not result.final_state.selected_order
    assert not any(event.kind == "cell_write" for event in result.trace)


def test_valid_legacy_placeholder_coordinates_still_allow_rehearsal():
    coords = [[45, 60], ["0", "0.5"], [0, 0], [0, 0], [0, 0], [0, 0],
              [0, 0], [30, 20], [0, 0], [0, 0], [0, 0]]
    result = _exercise(300, transfer_action={"coords": coords, "paths": [None, [], [["1", "2.5"]]]})
    assert result.verdict == "passed"


def test_invalid_click_duration_cannot_trigger_a_scene_transition():
    result = _exercise(300, transfer_action={"durations": ["broken"]})
    assert result.verdict == "unverified"
    assert result.final_state.selected_order is False


def test_recorded_wait_and_hold_follow_the_action_playback_speed():
    result = _exercise(300, transfer_action={
        "durations": [120], "intervals": [80], "playback_speed": 2,
    })
    hold, gap = [event for event in result.trace if event.kind in {"click_hold", "wait"} and event.step.slot == 0]
    assert (hold.virtual_ms, hold.details["duration_ms"]) == (300, 60)
    assert (gap.virtual_ms, gap.details["duration_ms"]) == (360, 40)


def test_virtual_duration_includes_wait_after_the_last_input():
    result = _exercise(300, transfer_step={"interval": 0.75, "interval_unit": "s"})
    assert result.trace[-1].virtual_ms == 300
    assert result.duration_ms == 1050


def test_default_saved_trigger_continues_when_the_condition_is_met():
    result = _exercise(300, trigger_fields={"cond_index": 0, "after_trigger": "resume"})
    assert result.verdict == "passed"


def test_trigger_uses_the_same_condition_reference_as_the_macro_engine():
    result = _exercise(300, trigger_fields={"cond_index": 1, "condition_index": 0})
    assert result.verdict == "unverified"
    assert result.first_difference.details["reason"] == "condition"


def test_check_once_trigger_cannot_be_rehearsed_as_a_wait_for_readiness():
    result = _exercise(300, trigger_fields={"check_once": True})
    assert result.verdict == "unverified"
    assert result.first_difference.details["reason"] == "condition"


def test_timeout_without_a_query_does_not_confirm_the_no_response_scenario():
    result = _exercise(None, query=False)
    assert result.verdict == "failed"
    assert result.stop_reason == "condition_timeout"
    assert result.first_difference.details["reason"] == "query_not_started"


def test_click_while_a_modifier_is_held_does_not_run_as_a_regular_click():
    result = _exercise(300, transfer_action={
        "buttons": ["key_down", "left", "key_tap", "key_up", "key_down",
                    "key_tap", "key_up", "left", "key_down", "key_tap", "key_up"],
        "keys": ["ctrl", "", "c", "ctrl", "alt", "tab", "alt", "", "ctrl", "v", "ctrl"],
        "coords": [[0, 0], [45, 60], [0, 0], [0, 0], [0, 0], [0, 0],
                   [0, 0], [30, 20], [0, 0], [0, 0], [0, 0]],
    })
    assert result.verdict == "unverified"
    assert result.first_difference.details["reason"] == "modified_click"
    assert dict(result.final_state.cells)["B4"] == ""


def test_retries_are_not_silently_collapsed_to_a_single_attempt():
    result = _exercise(300, transfer_action={"retry_enabled": True})
    assert result.verdict == "unverified"
    assert result.first_difference.details["reason"] == "retry_rule"


def test_run_rejects_a_start_state_that_differs_from_the_confirmed_scene():
    with pytest.raises(ValueError, match="시작할 상태"):
        _exercise(300, start_fields={"cells": (("B4", "wrong starting value"), ("B5", "keep"))})


def test_saved_numeric_string_condition_reference_is_supported():
    result = _exercise(300, trigger_fields={"cond_index": "0"})
    assert result.verdict == "passed"


def test_recorded_button_activates_on_release_and_starts_the_response_clock_then():
    result = _exercise(300, lookup_action={
        "type": "record", "intervals": [0], "durations": [400],
    })
    assert result.verdict == "passed"
    assert [(event.kind, event.virtual_ms) for event in result.trace
            if event.kind in {"query", "response_ready"}] == [("query", 400), ("response_ready", 700)]


def _recorded(*steps):
    return {
        "buttons": [kind for kind, _ in steps],
        "keys": [value if kind != "left" else "" for kind, value in steps],
        "coords": [value if kind == "left" else [0, 0] for kind, value in steps],
        "durations": [0] * len(steps),
        "intervals": [0] * len(steps),
    }


def test_releasing_one_control_key_does_not_turn_a_modified_click_into_a_plain_click():
    result = _exercise(300, transfer_action=_recorded(
        ("key_down", "left ctrl"), ("key_down", "right ctrl"), ("key_up", "left ctrl"),
        ("left", [45, 60]), ("key_up", "right ctrl"), ("key_tap", "ctrl+c"),
        ("key_tap", "alt+tab"), ("left", [30, 20]), ("key_tap", "ctrl+v"),
    ))
    assert result.verdict == "unverified"
    assert result.first_difference.details["reason"] == "modified_click"


@pytest.mark.parametrize(("held", "chord"), [
    ("left ctrl", "ctrl+c"), ("control", "left ctrl+c"), ("right ctrl", "right control+c"),
])
def test_tap_releases_an_explicitly_named_control_key_before_the_next_key(held, chord):
    result = _exercise(300, transfer_action=_recorded(
        ("left", [45, 60]), ("key_down", held), ("key_tap", chord), ("key_tap", "c"),
        ("key_up", held), ("key_tap", "alt+tab"), ("left", [30, 20]), ("key_tap", "ctrl+v"),
    ))
    assert [event.step.slot for event in result.trace if event.kind == "copy"] == [2]
    assert result.verdict == "unverified"
    assert result.first_difference.step.slot == 3


@pytest.mark.parametrize(("held", "tap"), [
    ("right ctrl", "ctrl+c"), ("left ctrl", "right ctrl+c"), ("left ctrl", "c"),
])
def test_tap_keeps_control_held_when_that_side_is_absent(held, tap):
    result = _exercise(300, transfer_action=_recorded(
        ("left", [45, 60]), ("key_down", held), ("key_tap", tap), ("key_tap", "c"),
        ("key_up", held), ("key_tap", "alt+tab"), ("left", [30, 20]), ("key_tap", "ctrl+v"),
    ))
    assert [event.step.slot for event in result.trace if event.kind == "copy"] == [2, 3]
    assert result.verdict == "passed"


@pytest.mark.parametrize("tap", ["ctrl+not-a-real-key", "not-a-real-key+ctrl+c"])
def test_tap_with_an_unknown_key_preserves_a_hold_when_an_example_is_used(tap):
    result = _exercise(300, sample=True, transfer_action=_recorded(
        ("left", [45, 60]), ("key_down", "left ctrl"), ("key_tap", tap), ("left", [45, 60]),
    ))
    assert result.verdict == "unverified"
    assert [(event.step.slot, event.details["reason"]) for event in result.trace
            if event.kind == "unsupported"] == [(2, "key"), (3, "modified_click")]


@pytest.mark.parametrize("tap", ["ctrl+v", "ctrl"])
def test_mapped_tap_releases_control_before_continuing_with_an_example(tap):
    result = _exercise(300, sample=True, transfer_action=_recorded(
        ("left", [45, 60]), ("key_down", "left ctrl"), ("key_tap", tap),
        ("key_tap", "alt+tab"), ("left", [30, 20]), ("key_tap", "ctrl+v"),
    ))
    assert result.verdict == "unverified"
    assert result.first_difference.step.slot == 2
    assert result.assertions[0].status == "example_only"
    assert dict(result.final_state.cells)["B4"] == "DEMO-001"


def test_releasing_a_saved_chord_does_not_create_a_paste():
    result = _exercise(300, transfer_action=_recorded(
        ("left", [45, 60]), ("key_tap", "ctrl+c"), ("key_tap", "alt+tab"),
        ("left", [30, 20]), ("key_up", "ctrl+v"),
    ))
    assert result.verdict == "unverified"
    assert not any(event.kind == "cell_write" for event in result.trace)


def test_right_alt_cannot_switch_the_scene_when_its_layout_behavior_is_unknown():
    action = _recorded(
        ("left", [45, 60]), ("key_tap", "ctrl+c"), ("key_down", "right alt"),
        ("key_tap", "tab"), ("key_up", "right alt"), ("left", [30, 20]),
        ("key_tap", "ctrl+v"),
    )
    result = _exercise(300, transfer_action={**action, "keyboard_layout": "0412"})
    assert result.verdict == "unverified"
    assert result.final_state.active_window == "browser"


@pytest.mark.parametrize("capacity", [0, 2, 4, 5, 6, 7, 8])
def test_event_cap_preserves_only_observable_transitions(capacity):
    model, _ = _modules()
    result = _exercise(300, limits=model.RunLimits(max_events=capacity))
    assert result.verdict == "limit"
    assert len(result.trace) == capacity
    observed = {event.kind: event.details for event in result.trace}
    assert result.final_state.page == ("ready" if "response_ready" in observed else
                                       "loading" if "query" in observed else "idle")
    assert result.final_state.selected_order == ("order_selected" in observed)
    assert result.final_state.clipboard == observed.get("copy", {}).get("value")
    assert result.final_state.active_window == observed.get("window", {}).get("name", "browser")
    assert result.final_state.focused_cell == observed.get("cell_focus", {}).get("cell")
    assert dict(result.final_state.cells)["B4"] == ""
    assert result.assertions[0].observed_writes == 0


def test_event_cap_does_not_apply_an_unlogged_example_clipboard():
    model, _ = _modules()
    result = _exercise(300, sample=True, copy_key="x", limits=model.RunLimits(max_events=6))
    assert result.verdict == "limit"
    assert result.trace[-1].kind == "unsupported"
    assert result.final_state.clipboard is None


def test_background_input_is_not_confirmed_as_foreground_input():
    result = _exercise(300, transfer_action={"input_mode": "background"})
    assert result.verdict == "unverified"
    assert result.first_difference.details["reason"] == "background_input"
    assert dict(result.final_state.cells)["B4"] == ""


def test_window_bound_cycle_does_not_assume_the_synthetic_window_is_bound():
    result = _exercise(300, cycle_fields={
        "window_binding": {"enabled": True, "title_pattern": "Fixture window"},
    })
    assert result.verdict == "unverified"
    assert result.first_difference.details["reason"] == "window_binding"
    assert result.final_state.page == "idle"


@pytest.mark.parametrize("action", [
    {"type": "key_down", "key": "tab", "modifiers": ["alt"]},
    {"type": "record", **_recorded(("key_tap", "alt+tab"))},
])
def test_window_relative_keyboard_input_is_unverified_without_an_origin(action):
    model, runner = _modules()
    initial = model.InitialState()
    scene = model.ScenarioVersion(
        "fixture", (), initial, 300, "DEMO-001", None, (model.CellExpectation("B4", "", 0),),
    )
    macro = model.MacroSnapshot(
        "edit-37", {"switch": {**action, "coord_space": "relative"}},
        ({"actions": [{"action_id": "switch", "interval": 0}]},),
    )

    program = runner.compile_rehearsal(macro, scene, model.StepScope(0))
    result = runner.run_rehearsal(program, scene, initial)

    assert result.verdict == "unverified"
    assert result.first_difference.details["reason"] == "coordinates"
    assert result.final_state.active_window == "browser"
    assert not any(event.kind == "window" for event in result.trace)


@pytest.mark.parametrize(("cap", "page"), [(299, "loading"), (300, "ready"), (500, "ready")])
def test_virtual_time_cap_preserves_response_events_at_or_before_the_boundary(cap, page):
    model, _ = _modules()
    result = _exercise(300, fixed_wait=900, limits=model.RunLimits(max_virtual_ms=cap))
    assert result.verdict == "limit" and result.duration_ms == cap
    assert result.final_state.page == page
    assert [event.virtual_ms for event in result.trace if event.kind == "response_ready"] == (
        [300] if page == "ready" else []
    )


def test_virtual_time_cap_stops_during_a_hold_without_releasing_the_button():
    model, _ = _modules()
    result = _exercise(
        300, lookup_action={"type": "record", "durations": [400], "intervals": [0]},
        limits=model.RunLimits(max_virtual_ms=250),
    )
    assert result.verdict == "limit" and result.duration_ms == 250
    assert result.final_state.page == "idle"
    assert [event.kind for event in result.trace] == ["click_hold"]
