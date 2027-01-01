# SPDX-FileCopyrightText: 2026 ORNel
# SPDX-License-Identifier: GPL-3.0-only
"""Regression tests for transactional loads and failed edit boundaries."""

import copy
import json
import os
import tempfile


def _engine_with_named_action(name="old"):
    from macro_core import MacroEngine

    engine = MacroEngine()
    engine.actions = {
        "a": {"id": "a", "name": name, "type": "single", "coords": [(1, 2)]}
    }
    engine.action_order = ["a"]
    engine.cycles = [{"name": "cycle", "actions": [{"action_id": "a"}]}]
    engine.conditions = [{"name": "condition", "cond_type": "variable"}]
    engine.current_cycle_idx = 0
    engine.mark_saved()
    return engine


def _fresh_server():
    import backend.server as server
    from macro_core import MacroEngine

    server.engine = MacroEngine()
    server.engine.update_status = lambda _message: None
    server.undo_history.clear()
    server._undo_loose_pending = None
    return server


def _undo_count(server, which="undo"):
    """모든 탭의 실행 취소(또는 다시 실행) 기록 수. 요청 밖에서 부른 편집은 화면 갱신 때
    기록되므로, 세기 전에 그 시점을 흉내 낸다."""
    server._settle_undo_for_display()
    return sum(len(server.undo_history.entries(scope, which)) for scope in server.UNDO_SCOPES)


def test_failed_load_rolls_back_every_persisted_field():
    engine = _engine_with_named_action()
    before = copy.deepcopy(engine.macro_data_dict())
    saved_fingerprint = engine._saved_fingerprint
    path = os.path.join(tempfile.mkdtemp(prefix="ornel_load_rollback_"), "broken.json")
    data = {
        "actions": {"new": {"id": "new", "name": "new", "type": "single", "coords": []}},
        "action_order": ["new"],
        "cycles": [{"name": "new cycle", "actions": []}],
        "global_cycle_order": 123,
    }
    with open(path, "w", encoding="utf-8") as handle:
        json.dump(data, handle)

    raised = False
    try:
        engine.load_from_file(path)
    except (AttributeError, ValueError):
        raised = True

    assert raised, "the malformed file unexpectedly loaded"
    assert engine.macro_data_dict() == before
    assert engine._saved_fingerprint == saved_fingerprint


def test_non_macro_json_is_rejected_without_changing_state():
    engine = _engine_with_named_action()
    before = copy.deepcopy(engine.macro_data_dict())
    path = os.path.join(tempfile.mkdtemp(prefix="ornel_bad_json_shape_"), "broken.json")
    with open(path, "w", encoding="utf-8") as handle:
        json.dump("not a macro", handle)

    raised = False
    try:
        engine.load_from_file(path)
    except ValueError:
        raised = True

    assert raised
    assert engine.macro_data_dict() == before


def test_legacy_list_load_does_not_keep_previous_macro_fields():
    engine = _engine_with_named_action()
    path = os.path.join(tempfile.mkdtemp(prefix="ornel_legacy_replace_"), "legacy.json")
    legacy = [{
        "name": "legacy cycle",
        "actions": [{"name": "legacy click", "type": "single", "coords": [[9, 8]]}],
    }]
    with open(path, "w", encoding="utf-8") as handle:
        json.dump(legacy, handle)

    assert engine.load_from_file(path) is True
    assert len(engine.actions) == 1
    assert {action["name"] for action in engine.actions.values()} == {"legacy click"}
    assert engine.conditions == []
    assert engine.global_sequence == []


def test_successful_load_rebuilds_same_size_action_name_cache():
    engine = _engine_with_named_action("single")
    engine.actions["a"]["name"] = "좌클릭"
    engine.invalidate_action_name_cache()
    engine._ensure_action_name_cache()
    path = os.path.join(tempfile.mkdtemp(prefix="ornel_load_cache_"), "other.json")
    other = _engine_with_named_action("different")
    other.save_to_file(path)

    assert engine.load_from_file(path) is True
    new_id = engine._create_action_entry("single", [(3, 4)])
    assert engine.actions[new_id]["name"] == "좌클릭"


def test_invalid_cycle_cannot_leave_an_orphan_action():
    engine = _engine_with_named_action()
    before_actions = copy.deepcopy(engine.actions)
    before_order = list(engine.action_order)

    assert engine.add_action_to_cycle("single", [(3, 4)], 99) is None
    engine.current_cycle_idx = 99
    assert engine.add_action("single", [(3, 4)]) is None
    assert engine.actions == before_actions
    assert engine.action_order == before_order


def test_failed_edit_requests_do_not_add_undo_entries():
    server = _fresh_server()
    server.engine.actions = {
        "a": {"id": "a", "name": "click", "type": "single", "coords": [(1, 2)]}
    }
    server.engine.action_order = ["a"]
    server.engine.cycles[0]["actions"] = [{"action_id": "a"}]
    before = copy.deepcopy(server.engine.macro_data_dict())

    create_result = server.create_action(server.ActionCreateRequest(
        action_type="single", coords=[[1, 2]], cycle_index=99))
    bad_coords = server.create_action(server.ActionCreateRequest(
        action_type="single", coords=[1], cycle_index=0))
    text_coords = server.create_action(server.ActionCreateRequest(
        action_type="single", coords=[["1", "2"]], cycle_index=0))
    infinite_coords = server.create_action(server.ActionCreateRequest(
        action_type="single", coords=[[float("inf"), 2]], cycle_index=0))
    missing_find_target = server.create_find_click(server.FindClickCreateRequest(
        cycle_index=0, target_type="text", texts=[]))
    delete_result = server.delete_action(server.ActionDeleteRequest(action_id="missing"))
    split_result = server.split_recording(server.ActionSplitRecordingRequest(
        cycle_index=0, step_index=99))
    trigger_result = server.edit_cycle_trigger(server.CycleTriggerEditRequest(
        cycle_index=0, step_index=0, timeout=1.0,
        after_trigger="resume", not_detected_action="resume"))
    variable_result = server.delete_variable(server.VariableDeleteRequest(name="missing"))

    assert create_result["status"] == "error"
    assert bad_coords["status"] == "error"
    assert text_coords["status"] == "error"
    assert infinite_coords["status"] == "error"
    assert missing_find_target["status"] == "error"
    assert delete_result["status"] == "error"
    assert split_result["status"] == "error"
    assert trigger_result["status"] == "error"
    assert variable_result["status"] == "error"
    assert _undo_count(server) == 0
    assert server.engine.macro_data_dict() == before


def test_find_click_rejects_unknown_options_before_mutation():
    """화면 인식 클릭 옵션 오타를 성공 처리하면 엔진은 다른 뜻으로 실행하고,
    내보낸 스크립트는 앱이 다시 읽지 못한다."""
    invalid_options = [
        {"target_type": "texte"},
        {"click_mode": "first"},
        {"click_button": "primary"},
        {"not_found_action": "ignore"},
        {"repeat_mode": "forever"},
    ]

    for options in invalid_options:
        server = _fresh_server()
        before = copy.deepcopy(server.engine.macro_data_dict())
        request = {
            "cycle_index": 0,
            "target_type": "text",
            "texts": ["확인"],
            **options,
        }

        result = server.create_find_click(server.FindClickCreateRequest(**request))

        assert result["status"] == "error", options
        assert _undo_count(server) == 0, options
        assert server.engine.macro_data_dict() == before, options

    server = _fresh_server()
    before = copy.deepcopy(server.engine.macro_data_dict())
    block_result = server.create_action(server.ActionCreateRequest(
        action_type="find_click", coords=[], cycle_index=0,
        target_type="text", texts=["확인"], click_mode="first"))
    assert block_result["status"] == "error"
    assert _undo_count(server) == 0
    assert server.engine.macro_data_dict() == before

    server.engine.actions = {
        "fc": {
            "id": "fc", "name": "확인", "type": "find_click", "coords": [],
            "target_type": "text", "texts": ["확인"], "click_mode": "best",
        }
    }
    server.engine.action_order = ["fc"]
    before = copy.deepcopy(server.engine.macro_data_dict())
    edit_result = server.edit_action(server.ActionEditRequest(
        action_id="fc", click_button="primary"))
    assert edit_result["status"] == "error"
    assert _undo_count(server) == 0
    assert server.engine.macro_data_dict() == before


def test_empty_screen_conditions_are_rejected_without_undo_or_partial_edit():
    """대상 없는 이미지·텍스트 조건은 영원히 통과하지 않고 스크립트 왕복도 안 된다."""
    server = _fresh_server()
    before = copy.deepcopy(server.engine.macro_data_dict())

    for request in (
        server.ConditionAddRequest(cond_type="text", texts=[]),
        server.ConditionAddRequest(cond_type="text", texts=["   "]),
        server.ConditionAddRequest(cond_type="image", images=[]),
    ):
        result = server.add_condition(request)
        assert result["status"] == "error", request
        assert _undo_count(server) == 0, request
        assert server.engine.macro_data_dict() == before, request

    server.engine.conditions = [{
        "name": "확인", "cond_type": "text", "texts": ["확인"],
        "match_mode": "any", "trigger_mode": "always",
    }]
    before = copy.deepcopy(server.engine.macro_data_dict())
    result = server.edit_condition(server.ConditionEditRequest(index=0, texts=[]))

    assert result["status"] == "error"
    assert _undo_count(server) == 0
    assert server.engine.macro_data_dict() == before

    server.engine.conditions = [{
        "name": "옛 확인", "cond_type": "text", "text_target": "옛 텍스트",
        "match_mode": "any", "trigger_mode": "always",
    }]
    before = copy.deepcopy(server.engine.macro_data_dict())
    result = server.edit_condition(server.ConditionEditRequest(index=0, texts=[]))
    assert result["status"] == "error"
    assert _undo_count(server) == 0
    assert server.engine.macro_data_dict() == before

    result = server.edit_condition(server.ConditionEditRequest(index=0, texts=["새 텍스트"]))
    assert result["status"] == "updated"
    assert server.engine.conditions[0]["texts"] == ["새 텍스트"]
    assert "text_target" not in server.engine.conditions[0]

    server.engine.conditions = [{
        "name": "옛 이미지", "cond_type": "image", "image_b64": "옛 이미지 데이터",
        "match_mode": "any", "trigger_mode": "always",
    }]
    server.undo_history.clear()
    before = copy.deepcopy(server.engine.macro_data_dict())
    result = server.edit_condition(server.ConditionEditRequest(index=0, images=[]))
    assert result["status"] == "error"
    assert _undo_count(server) == 0
    assert server.engine.macro_data_dict() == before

    result = server.edit_condition(server.ConditionEditRequest(index=0, images=["새 이미지 데이터"]))
    assert result["status"] == "updated"
    assert server.engine.conditions[0]["images"] == ["새 이미지 데이터"]
    assert "image_b64" not in server.engine.conditions[0]


def test_empty_current_variable_does_not_make_a_dynamic_text_target_invalid():
    """`${검색어}`는 실행 전에 값이 채워질 수 있으므로 저장 때 펼쳐 빈칸으로 보면 안 된다."""
    server = _fresh_server()
    server.engine.variables["검색어"] = ""

    result = server.add_condition(server.ConditionAddRequest(
        cond_type="text", texts=["${검색어}"], name="동적 검색"))

    assert result["status"] == "added", result
    assert server.engine.conditions[-1]["texts"] == ["${검색어}"]


def test_delete_action_handles_legacy_string_steps_without_partial_state():
    server = _fresh_server()
    server.engine.actions = {
        "legacy": {"id": "legacy", "name": "옛 클릭", "type": "single", "coords": [(1, 2)]},
        "keep": {"id": "keep", "name": "남길 클릭", "type": "single", "coords": [(3, 4)]},
    }
    server.engine.action_order = ["legacy", "keep"]
    marker = {"type": "record_group_start", "label": "보존"}
    cycle_trigger = {
        "type": "trigger", "cond_index": 0,
        "sequence_tasks": [
            {"target_type": "action", "target_id": "legacy"},
            {"target_type": "action", "target_id": "keep"},
        ],
    }
    server.engine.cycles[0]["actions"] = [
        "legacy", {"action_id": "legacy"}, marker, cycle_trigger, "keep",
    ]
    server.engine.global_sequence = [{
        "type": "trigger", "condition_index": 0,
        "target_type": "action", "action_id": "legacy",
        "sequence_tasks": [
            {"target_type": "action", "target_id": "legacy"},
            {"target_type": "action", "target_id": "keep"},
        ],
    }]
    server.engine.global_monitors = [{
        "type": "trigger", "cond_index": 0,
        "target_type": "action", "action_id": "legacy",
    }]

    result = server.delete_action(server.ActionDeleteRequest(action_id="legacy"))

    assert result["status"] == "deleted"
    assert "legacy" not in server.engine.actions
    assert server.engine.action_order == ["keep"]
    assert server.engine.cycles[0]["actions"] == [marker, cycle_trigger, "keep"]
    assert cycle_trigger["sequence_tasks"] == [
        {"target_type": "action", "target_id": "keep"},
    ]
    trigger = server.engine.global_sequence[0]
    assert trigger["target_type"] == "none"
    assert "action_id" not in trigger
    assert trigger["sequence_tasks"] == [
        {"target_type": "action", "target_id": "keep"},
    ]
    assert server.engine.global_monitors[0]["target_type"] == "none"
    assert _undo_count(server) == 1


def test_deleting_an_earlier_cycle_keeps_the_same_logical_cycle_selected():
    server = _fresh_server()
    server.engine.cycles = [
        {"name": "첫째", "actions": []},
        {"name": "선택한 둘째", "actions": []},
        {"name": "셋째", "actions": []},
    ]
    server.engine.current_cycle_idx = 1

    result = server.delete_cycle(server.CycleIndexRequest(cycle_index=0))

    assert result["status"] == "deleted"
    assert server.engine.current_cycle_idx == 0
    assert server.engine.cycles[server.engine.current_cycle_idx]["name"] == "선택한 둘째"


def test_cycle_delete_reindexes_trigger_targets_and_drops_deleted_chain_tasks():
    server = _fresh_server()
    server.engine.cycles = [
        {"name": "첫째", "actions": [{
            "type": "trigger", "cond_index": 0,
            "after_trigger": "change_order", "not_detected_action": "change_order",
            "new_order": "2",
            "sequence_tasks": [
                {"target_type": "cycle", "target_id": "1"},
                {"target_type": "cycle", "target_id": "2"},
            ],
        }]},
        {"name": "삭제할 둘째", "actions": []},
        {"name": "셋째", "actions": []},
    ]
    server.engine.conditions = [{"name": "조건", "cond_type": "variable"}]
    server.engine.global_sequence = [{
        "type": "trigger", "condition_index": 0,
        "target_type": "cycle", "target_index": 2,
        "after_trigger": "change_order", "new_order": "1-2-3-2",
        "sequence_tasks": [
            {"target_type": "cycle", "target_id": "0"},
            {"target_type": "cycle", "target_id": "1"},
            {"target_type": "cycle", "target_id": "2"},
            {"target_type": "action", "target_id": "keep"},
        ],
    }]
    server.engine.global_monitors = [{
        "type": "trigger", "cond_index": 0,
        "target_type": "cycle", "target_index": 1,
    }]

    result = server.delete_cycle(server.CycleIndexRequest(cycle_index=1))

    assert result["status"] == "deleted"
    trigger = server.engine.global_sequence[0]
    assert trigger["target_index"] == 1
    assert trigger["new_order"] == "1-2"
    assert trigger["after_trigger"] == "change_order"
    assert [(task["target_type"], task["target_id"])
            for task in trigger["sequence_tasks"]] == [
        ("cycle", "0"), ("cycle", "1"), ("action", "keep"),
    ]
    assert server.engine.cycles[0]["actions"][0]["sequence_tasks"] == [
        {"target_type": "cycle", "target_id": "1"},
    ]
    assert server.engine.cycles[0]["actions"][0]["after_trigger"] == "resume"
    assert server.engine.cycles[0]["actions"][0]["not_detected_action"] == "skip"
    assert server.engine.global_monitors[0]["target_type"] == "none"


def test_invalid_trigger_directive_does_not_partially_change_timeout():
    server = _fresh_server()
    server.engine.conditions = [{"name": "조건", "cond_type": "variable"}]
    server.engine.cycles[0]["actions"] = [{
        "type": "trigger", "cond_index": 0,
        "timeout": 5.0, "timeout_unit": "s",
        "after_trigger": "resume", "not_detected_action": "skip",
    }]
    before = copy.deepcopy(server.engine.macro_data_dict())

    for after_trigger, not_detected_action in (
            ("not_a_directive", "skip"), ("resume", "not_a_directive")):
        result = server.edit_cycle_trigger(server.CycleTriggerEditRequest(
            cycle_index=0, step_index=0, timeout=99.0, timeout_unit="m",
            after_trigger=after_trigger, not_detected_action=not_detected_action))

        assert result["status"] == "error"
        assert _undo_count(server) == 0
        assert server.engine.macro_data_dict() == before


def test_invalid_cycle_mode_does_not_partially_rename_cycle():
    server = _fresh_server()
    before = copy.deepcopy(server.engine.macro_data_dict())

    result = server.edit_cycle(server.CycleEditRequest(
        cycle_index=0, name="실패했는데 남을 이름", loop_mode="not_a_mode"))

    assert result["status"] == "error"
    assert _undo_count(server) == 0
    assert server.engine.macro_data_dict() == before


def test_variable_without_a_value_does_not_add_an_undo_entry():
    server = _fresh_server()
    before = copy.deepcopy(server.engine.macro_data_dict())

    result = server.add_variable(server.VariableRequest(name="값 없음"))

    assert result["status"] == "error"
    assert _undo_count(server) == 0
    assert server.engine.macro_data_dict() == before


def test_invalid_action_edit_does_not_keep_earlier_fields_or_undo():
    server = _fresh_server()
    server.engine.actions = {
        "a": {"id": "a", "name": "원래 이름", "type": "single", "coords": [(1, 2)]}
    }
    server.engine.action_order = ["a"]
    before = copy.deepcopy(server.engine.macro_data_dict())
    invalid_fields = (
        {"shell": "not_a_shell"},
        {"on_error": "not_an_action"},
        {"timeout": 0},
        {"area": "not_an_area"},
        {"list_kind": "not_a_kind"},
        {"port": 0},
        {"playback_speed": float("inf")},
        {"durations": [float("inf")]},
        {"intervals": [-1]},
        {"coords": [[float("nan"), 2]]},
        {"paths": [[[float("inf"), 2]]]},
        {"op": "not_an_operation"},
        {"on_no_match": "not_an_action"},
        {"pattern": "["},
    )

    for invalid in invalid_fields:
        result = server.edit_action(server.ActionEditRequest(
            action_id="a", name="실패했는데 남을 이름", memo="남으면 안 됨", **invalid))
        assert result["status"] == "error", (invalid, result)
        assert _undo_count(server) == 0, invalid
        assert server.engine.macro_data_dict() == before, invalid


def test_invalid_global_loop_mode_cannot_turn_a_run_infinite_or_change_other_settings():
    server = _fresh_server()
    before = copy.deepcopy(server.engine.macro_data_dict())

    result = server.update_global_settings(server.GlobalSettingsRequest(
        loop_mode="not_a_mode", hide_overlay=True))

    assert result["status"] == "error"
    assert _undo_count(server) == 0
    assert server.engine.macro_data_dict() == before


def test_invalid_change_order_loop_mode_is_rejected_before_trigger_edit():
    server = _fresh_server()
    server.engine.cycles = [{
        "name": "사이클",
        "actions": [{
            "type": "trigger", "cond_index": 0,
            "timeout": 1, "after_trigger": "resume",
            "not_detected_action": "skip",
        }],
    }]
    before = copy.deepcopy(server.engine.macro_data_dict())

    result = server.edit_cycle_trigger(server.CycleTriggerEditRequest(
        cycle_index=0, step_index=0, timeout=1,
        after_trigger="change_order", not_detected_action="skip",
        new_order="1", change_order_loop_mode="not_a_mode",
        change_order_loop_val=1,
    ))

    assert result["status"] == "error"
    assert _undo_count(server) == 0
    assert server.engine.macro_data_dict() == before


def test_invalid_trigger_timeout_is_rejected_before_mutation():
    server = _fresh_server()
    server.engine.conditions = [{"name": "조건", "cond_type": "image"}]
    server.engine.cycles = [{
        "name": "사이클",
        "actions": [{
            "type": "trigger", "cond_index": 0,
            "timeout": 1, "after_trigger": "resume",
            "not_detected_action": "skip",
        }],
    }]
    server.engine.global_sequence = [{
        "type": "trigger", "condition_index": 0, "timeout": 1,
    }]
    before = copy.deepcopy(server.engine.macro_data_dict())

    edit_result = server.edit_cycle_trigger(server.CycleTriggerEditRequest(
        cycle_index=0, step_index=0, timeout=-1,
        after_trigger="resume", not_detected_action="skip",
    ))
    sequence_result = server.update_global_sequence(server.GlobalSequenceRequest(sequence=[{
        "type": "trigger", "condition_index": 0, "timeout": float("inf"),
    }]))

    assert edit_result["status"] == "error"
    assert sequence_result["status"] == "error"
    assert _undo_count(server) == 0
    assert server.engine.macro_data_dict() == before


def test_invalid_retry_settings_are_rejected_before_action_mutation():
    server = _fresh_server()
    server.engine.conditions = [{"name": "조건", "cond_type": "variable"}]
    server.engine.actions = {"a": {
        "id": "a", "type": "single", "coords": [],
        "retry_enabled": True, "retry_cond_index": 0,
        "retry_timeout": 1, "retry_max": 2,
    }}
    server.engine.action_order = ["a"]
    before = copy.deepcopy(server.engine.macro_data_dict())

    result = server.edit_action(server.ActionEditRequest(
        action_id="a", retry_timeout=float("inf"), retry_max=-1,
    ))

    assert result["status"] == "error"
    assert _undo_count(server) == 0
    assert server.engine.macro_data_dict() == before


def test_explicit_null_retry_condition_actually_clears_reference():
    server = _fresh_server()
    server.engine.conditions = [{"name": "조건", "cond_type": "variable"}]
    server.engine.actions = {"a": {
        "id": "a", "type": "single", "coords": [],
        "retry_enabled": True, "retry_cond_index": 0,
    }}
    server.engine.action_order = ["a"]

    result = server.edit_action(server.ActionEditRequest(
        action_id="a", retry_cond_index=None,
    ))

    assert result["status"] == "updated"
    assert "retry_cond_index" not in server.engine.actions["a"]


def test_invalid_action_loop_mode_is_rejected_before_step_mutation():
    server = _fresh_server()
    server.engine.cycles = [{
        "name": "사이클",
        "actions": [{"action_id": "a", "loop_mode": "once"}],
    }]
    before = copy.deepcopy(server.engine.macro_data_dict())

    result = server.edit_cycle_step(server.CycleStepEditRequest(
        cycle_index=0, step_index=0,
        interval=0, interval_unit="s", interval_mode="fixed",
        interval_min=0, interval_max=0,
        interval_min_unit="s", interval_max_unit="s",
        loop_mode="not_a_mode", loop_count=1,
        loop_duration=1, loop_duration_unit="s",
    ))

    assert result["status"] == "error"
    assert _undo_count(server) == 0
    assert server.engine.macro_data_dict() == before


def test_loop_normalizers_reject_non_finite_and_fractional_values():
    server = _fresh_server()

    assert server._loop_duration_or_default(float("inf"), 9.0) == 9.0
    assert server._loop_duration_or_default(float("nan"), 9.0) == 9.0
    assert server._loop_count_or_1(float("inf")) == 1
    assert server._loop_count_or_1(float("nan")) == 1
    assert server._loop_count_or_1(1.5) == 1
    assert server._loop_count_or_1(True) == 1


def test_invalid_sequence_item_loop_mode_is_rejected_without_replacing_sequence():
    server = _fresh_server()
    server.engine.global_sequence = [{
        "type": "cycle", "cycle_index": 0, "loop_mode": "once",
    }]
    before = copy.deepcopy(server.engine.macro_data_dict())

    result = server.update_global_sequence(server.GlobalSequenceRequest(sequence=[{
        "type": "cycle", "cycle_index": 0, "loop_mode": "not_a_mode",
    }]))

    assert result["status"] == "error"
    assert _undo_count(server) == 0
    assert server.engine.macro_data_dict() == before


def test_invalid_global_sequence_references_are_rejected_before_replacement():
    server = _fresh_server()
    server.engine.conditions = [{"name": "조건", "cond_type": "variable"}]
    server.engine.global_sequence = [{
        "type": "cycle", "cycle_index": 0, "loop_mode": "once",
    }]
    before = copy.deepcopy(server.engine.macro_data_dict())
    invalid_items = (
        {"type": "not_an_item", "cycle_index": 0},
        {"type": "cycle", "cycle_index": 99},
        {"type": "cycle", "cycle_index": "0"},
        {"type": "trigger", "condition_index": 99},
        {"type": "trigger", "condition_index": "0"},
    )

    for item in invalid_items:
        result = server.update_global_sequence(
            server.GlobalSequenceRequest(sequence=[item]))
        assert result["status"] == "error", (item, result)
        assert _undo_count(server) == 0, item
        assert server.engine.macro_data_dict() == before, item


def test_load_endpoint_records_only_a_successful_replacement_for_undo():
    server = _fresh_server()
    server.engine = _engine_with_named_action("before")
    folder = tempfile.mkdtemp(prefix="ornel_load_endpoint_")
    loaded = _engine_with_named_action("after")
    loaded.save_to_file(os.path.join(folder, "loaded.json"))
    old_saves_dir = server.SAVES_DIR
    old_add_recent = server.add_recent_file
    server.SAVES_DIR = folder
    server.add_recent_file = lambda _filename: None
    try:
        result = server.load_macro(server.SaveRequest(filename="loaded"))
        assert result["status"] == "loaded"
        assert _undo_count(server) == 1
        assert server.engine.actions["a"]["name"] == "after"

        assert server.undo_action()["status"] == "undone"
        assert server.engine.actions["a"]["name"] == "before"
    finally:
        server.SAVES_DIR = old_saves_dir
        server.add_recent_file = old_add_recent


def test_failed_autosave_recovery_keeps_state_and_undo_history_clean():
    server = _fresh_server()
    server.engine = _engine_with_named_action("before")
    before = copy.deepcopy(server.engine.macro_data_dict())
    folder = tempfile.mkdtemp(prefix="ornel_bad_autosave_")
    path = os.path.join(folder, "_autosave_previous.json")      # 켤 때 옮겨 둔 지난번 자동 저장본
    with open(path, "w", encoding="utf-8") as handle:
        json.dump({"actions": [], "cycles": []}, handle)
    old_path = server.AUTOSAVE_PATH
    server.AUTOSAVE_PATH = os.path.join(folder, "_autosave.json")
    try:
        result = server.autosave_recover()
        assert result["status"] == "error"
        assert _undo_count(server) == 0
        assert server.engine.macro_data_dict() == before
    finally:
        server.AUTOSAVE_PATH = old_path


def test_recording_adds_undo_only_when_an_action_is_committed():
    server = _fresh_server()
    event = {
        "x": 10, "y": 20, "type": "left", "duration_ms": 10.0,
        "path": None, "timestamp": 1.0,
    }
    server.engine._pending_record_steps = [event]

    result = server.commit_record(server.RecordCommitRequest())
    assert result["status"] == "committed"
    assert _undo_count(server) == 1
    assert len(server.engine.actions) == 1

    assert server.undo_action()["status"] == "undone"
    redo_count = _undo_count(server, "redo")
    empty = server.commit_record(server.RecordCommitRequest())
    assert empty["status"] == "empty"
    assert _undo_count(server) == 0
    assert _undo_count(server, "redo") == redo_count


def test_snapshot_restore_rebuilds_name_cache_even_when_count_is_unchanged():
    server = _fresh_server()
    server.engine = _engine_with_named_action("좌클릭")
    original = server._capture_snapshot()
    server.engine._ensure_action_name_cache()
    server.engine.actions["a"]["name"] = "different"
    server.engine.invalidate_action_name_cache()
    server.engine._ensure_action_name_cache()

    server._restore_snapshot(original)
    new_id = server.engine._create_action_entry("single", [(7, 8)])
    names = [action["name"] for action in server.engine.actions.values()]
    assert len(names) == len(set(names)), (new_id, names)


def _record_editor_server(monkeypatch):
    import backend.server as server

    owner = _engine_with_named_action("recording")
    owner.actions["a"].update(type="record", buttons=["left"], intervals=[0], durations=[50])
    monkeypatch.setattr(server, "engine", owner)
    monkeypatch.setattr(server, "_OPENED_SEQ", [7])
    monkeypatch.setattr(server, "_OPENED_FILE", {"name": None, "sha": None})
    monkeypatch.setattr(server, "broadcast_state_update", lambda: None)
    monkeypatch.setattr(server, "broadcast_status", lambda *_: None)
    monkeypatch.setattr(server, "save_snapshot", lambda *_: None)
    return server, owner


def _record_edit_context(server):
    state = server.get_full_state()
    return {"opened_seq": state["opened_seq"], "macro_fingerprint": state["macro_fingerprint"]}


def test_record_editor_cannot_save_over_a_reopened_identical_macro(tmp_path, monkeypatch):
    server, owner = _record_editor_server(monkeypatch)
    filename = "record-editor.json"
    owner.save_to_file(str(tmp_path / filename))
    monkeypatch.setattr(server, "SAVES_DIR", str(tmp_path))
    monkeypatch.setattr(server, "add_recent_file", lambda *_: None)
    monkeypatch.setattr(server, "_adopt_legacy_catalog_inputs", lambda *_: None)
    load = server.SaveRequest(filename=filename)
    assert server.load_macro(load)["status"] == "loaded"
    original = _record_edit_context(server)
    assert server.load_macro(load)["status"] == "loaded"
    refreshed = _record_edit_context(server)
    assert refreshed["opened_seq"] != original["opened_seq"]
    assert refreshed["macro_fingerprint"] == original["macro_fingerprint"]

    stale = server.edit_action(server.ActionEditRequest(
        action_id="a", record_edit_context=original, coords=[[9, 8]]))
    assert getattr(stale, "status_code", None) == 409, stale
    assert json.loads(stale.body)["reason"] == "record_edit_changed"
    assert list(owner.actions["a"]["coords"][0]) == [1, 2]

    accepted = server.edit_action(server.ActionEditRequest(
        action_id="a", record_edit_context=refreshed, coords=[[9, 8]]))
    assert accepted["status"] == "updated"
    assert list(owner.actions["a"]["coords"][0]) == [9, 8]


def test_record_editor_cannot_save_over_a_newer_edit_in_the_same_macro(monkeypatch):
    server, owner = _record_editor_server(monkeypatch)
    opened = _record_edit_context(server)
    winner = server.edit_action(server.ActionEditRequest(
        action_id="a", record_edit_context=opened, coords=[[7, 5]]))
    assert winner["status"] == "updated"
    current = _record_edit_context(server)
    assert current["opened_seq"] == opened["opened_seq"]
    assert current["macro_fingerprint"] != opened["macro_fingerprint"]

    stale = server.edit_action(server.ActionEditRequest(
        action_id="a", record_edit_context=opened, coords=[[9, 8]]))
    assert getattr(stale, "status_code", None) == 409, stale
    assert json.loads(stale.body)["reason"] == "record_edit_changed"
    assert list(owner.actions["a"]["coords"][0]) == [7, 5]


def test_manual_split_is_serialized_with_a_recording_edit(monkeypatch):
    from concurrent.futures import ThreadPoolExecutor
    from threading import Event, current_thread

    server, owner = _record_editor_server(monkeypatch)
    old_context = _record_edit_context(server)
    editing, split_arrived, release_edit = Event(), Event(), Event()
    old_lock = server._RECORD_REVIEW_DOCUMENT_LOCK
    checked = server._key_input_error
    split = owner.split_record_action
    observed_points = []

    class ObservedLock:
        def __enter__(self):
            if current_thread().name.startswith("record-split"):
                split_arrived.set()
            return old_lock.__enter__()

        def __exit__(self, *args):
            return old_lock.__exit__(*args)

    def check_after_revision(req):
        editing.set()
        assert release_edit.wait(timeout=5)
        return checked(req)

    def inspect_source(cycle, index):
        observed_points.append(list(owner.actions["a"]["coords"][0]))
        split_arrived.set()
        return split(cycle, index)

    monkeypatch.setattr(server, "_RECORD_REVIEW_DOCUMENT_LOCK", ObservedLock())
    monkeypatch.setattr(server, "_key_input_error", check_after_revision)
    monkeypatch.setattr(owner, "split_record_action", inspect_source)

    with ThreadPoolExecutor(1, thread_name_prefix="record-edit") as editor:
        with ThreadPoolExecutor(1, thread_name_prefix="record-split") as splitter:
            pending_edit = editor.submit(server.edit_action, server.ActionEditRequest(
                action_id="a", record_edit_context=old_context, coords=[[9, 8]],
            ))
            try:
                assert editing.wait(timeout=5)
                pending_split = splitter.submit(server.split_recording, server.ActionSplitRecordingRequest(
                    cycle_index=0, step_index=0,
                ))
                assert split_arrived.wait(timeout=5)
            finally:
                release_edit.set()
            assert pending_edit.result(timeout=5)["status"] == "updated"
            assert pending_split.result(timeout=5)["status"] == "split"

    assert observed_points == [[9, 8]]
    step = next(item for item in owner.cycles[0]["actions"] if item.get("action_id"))
    assert list(owner.actions[step["action_id"]]["coords"][0]) == [9, 8]


def _recorded_binding_conversion(monkeypatch):
    server, owner = _record_editor_server(monkeypatch)
    owner.cycles[0]["window_binding"] = {"enabled": True, "title_pattern": "Synthetic document"}
    monkeypatch.setattr(server, "_matching_windows", lambda _binding: [{"hwnd": 1}])
    monkeypatch.setattr(server.window_utils, "get_client_rect_on_screen", lambda _hwnd: (-1000, 50, -600, 500))
    return server, owner


def test_window_binding_conversion_preserves_record_drag_and_click_checks(monkeypatch):
    server, owner = _recorded_binding_conversion(monkeypatch)
    recording = owner.actions["a"]
    recording.update(
        coords=[(-950, 100), (-904, 170), (-810, 240)],
        buttons=["drag", "drag_end", "left"],
        paths=[[(-950, 100), ("-925", "130"), (-904, 170)], None, []],
        click_snaps={"left@-810,240": "synthetic-check"},
        verify_clicks=True, verify_on_error="stop", snap_scale=125,
    )

    result = server.convert_cycle_to_relative(server.ConvertToRelativeRequest(cycle_index=0))
    assert result["status"] == "ok" and result["converted_count"] == 1
    assert recording["coord_space"] == "relative"
    assert recording["coords"] == [(50, 50), (96, 120), (190, 190)]
    assert recording["paths"] == [[(50, 50), (75, 80), (96, 120)], None, []]
    assert recording["click_snaps"] == {"left@190,190": "synthetic-check"}
    assert recording["verify_clicks"] and recording["verify_on_error"] == "stop" and recording["snap_scale"] == 125

    owner._current_bound_window_rect = (400, -200, 800, 250)
    assert owner._resolve_action_coords(recording) == [(450, -150), (496, -80), (590, -10)]
    assert owner._resolve_action_paths(recording)[0] == [(450, -150), (475, -120), (496, -80)]


def test_window_binding_conversion_keeps_a_picture_linked_to_the_input_not_its_position(monkeypatch):
    server, owner = _recorded_binding_conversion(monkeypatch)
    action = owner.actions["a"]
    action.update(coords=[(-810, 240)], click_snap_slots=["left@-807,240"],
                  click_snaps={"left@-807,240": "synthetic-check"})

    result = server.convert_cycle_to_relative(server.ConvertToRelativeRequest(cycle_index=0))

    assert result["status"] == "ok" and action["coords"] == [(190, 190)]
    assert owner._recorded_click_picture(action, (190, 190), "left", 0) == "synthetic-check"


def test_window_binding_conversion_leaves_all_actions_intact_if_a_recorded_path_is_bad(monkeypatch):
    server, owner = _recorded_binding_conversion(monkeypatch)
    first = owner._create_action_entry("single", [(-950, 100)])
    owner.cycles[0]["actions"].insert(0, {"action_id": first})
    owner.actions["a"]["paths"] = [[(-950, 100), ("bad", 130)]]
    before = copy.deepcopy(owner.actions)
    snapshots = []
    monkeypatch.setattr(server, "save_snapshot", lambda *_: snapshots.append(1))

    result = server.convert_cycle_to_relative(server.ConvertToRelativeRequest(cycle_index=0))
    assert result["status"] == "error"
    assert "드래그 경로" in result["message"]
    assert owner.actions == before
    assert not snapshots
