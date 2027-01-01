# SPDX-FileCopyrightText: 2026 ORNel
# SPDX-License-Identifier: GPL-3.0-only
import copy

from backend import simple_mode


class FakeEngine:
    def __init__(self):
        self.cycles = [{"name": "사이클 1", "actions": []}]
        self.global_sequence = []
        self.global_cycles = []
        self.current_cycle_idx = 0
        self.actions = {}
        self.action_order = []
        self.conditions = []
        self.global_monitors = []
        self.global_loop_mode = "infinite"
        self.global_loop_count = 1

    def _pending_record_steps_after_exclusion(self, _drop_indices):
        return [{}]  # The two recorder stubs exercise a commit with one kept input.

    def add_action(self, action_id, name=None):
        self.actions[action_id] = {
            "id": action_id, "name": name or action_id, "type": "single", "coords": [[10, 20]],
        }
        self.action_order.append(action_id)
        self.cycles[0]["actions"].append(simple_mode._default_step(action_id))


def test_simple_mode_a_fresh_project_prepares_normal_cycle_and_sequence():
    engine = FakeEngine()
    original_cycle = engine.cycles[0]
    result = simple_mode.prepare_flow(engine)

    assert result["compatible"] is True
    assert result["cycle_index"] == 0
    assert engine.cycles[0] is original_cycle
    assert engine.global_sequence[0]["type"] == "cycle"
    assert engine.global_sequence[0]["cycle_index"] == 0
    assert engine.global_loop_mode == "count"
    assert engine.global_loop_count == 1


def test_simple_mode_b_optional_trigger_is_inserted_before_the_same_cycle():
    engine = FakeEngine()
    engine.conditions.append({"cond_type": "text", "texts": ["완료"]})
    simple_mode.prepare_flow(engine)
    result = simple_mode.add_trigger(engine, 0)

    assert result["compatible"] is True
    assert [item["type"] for item in engine.global_sequence] == ["trigger", "cycle"]
    assert engine.global_sequence[0]["condition_index"] == 0
    assert engine.global_sequence[0]["target_type"] == "none"


def test_simple_mode_b_legacy_wait_trigger_gets_an_explicit_no_target():
    engine = FakeEngine()
    engine.conditions.append({"cond_type": "text", "texts": ["완료"]})
    engine.global_sequence = [
        {"type": "trigger", "condition_index": 0, "is_background": False},
        {"type": "cycle", "cycle_index": 0},
    ]
    engine.global_loop_mode = "count"

    result = simple_mode.prepare_flow(engine)

    assert result["compatible"] is True
    assert result["changed"] is True
    assert engine.global_sequence[0]["target_type"] == "none"
    assert engine.global_sequence[0]["target_index"] == 0


def test_simple_mode_c_duplicate_uses_a_new_action_id_without_replacing_source():
    engine = FakeEngine()
    engine.add_action("keep-id", "클릭")
    simple_mode.prepare_flow(engine)
    result = simple_mode.duplicate_step(engine, 0)

    duplicate_id = result["action_id"]
    assert duplicate_id != "keep-id"
    assert engine.cycles[0]["actions"][0]["action_id"] == "keep-id"
    assert engine.cycles[0]["actions"][1]["action_id"] == duplicate_id
    assert engine.actions["keep-id"]["name"] == "클릭"
    assert engine.actions[duplicate_id]["name"] == "클릭 복사본"


def test_simple_mode_d_reorder_moves_visible_steps_and_keeps_action_identity():
    engine = FakeEngine()
    for action_id in ("a", "b", "c"):
        engine.add_action(action_id)
    simple_mode.prepare_flow(engine)
    simple_mode.move_visible_step(engine, 0, 2)

    assert [step["action_id"] for step in engine.cycles[0]["actions"]] == ["b", "c", "a"]
    assert set(engine.actions) == {"a", "b", "c"}


def test_simple_mode_delete_cleans_only_an_unreferenced_pool_action():
    engine = FakeEngine()
    engine.add_action("shared")
    engine.cycles[0]["actions"].append(simple_mode._default_step("shared"))
    simple_mode.prepare_flow(engine)

    first = simple_mode.remove_step(engine, 0)
    assert first["removed_from_pool"] is False
    assert "shared" in engine.actions
    second = simple_mode.remove_step(engine, 0)
    assert second["removed_from_pool"] is True
    assert "shared" not in engine.actions
    assert "shared" not in engine.action_order


def test_simple_mode_e_wait_patch_preserves_unrelated_advanced_fields():
    engine = FakeEngine()
    engine.add_action("a")
    step = engine.cycles[0]["actions"][0]
    step.update({"loop_mode": "count", "loop_count": 1, "loop_duration": 17, "retry_custom": {"keep": True}})
    before_action = engine.actions["a"]
    result = simple_mode.update_wait(engine, 0, 250, "ms")

    assert result["compatible"] is True
    assert step["interval"] == 250
    assert step["interval_unit"] == "ms"
    assert step["interval_mode"] == "fixed"
    assert step["loop_mode"] == "count"
    assert step["loop_duration"] == 17
    assert step["retry_custom"] == {"keep": True}
    assert engine.actions["a"] is before_action


def test_simple_mode_f_legacy_string_step_normalizes_without_changing_action_id():
    engine = FakeEngine()
    engine.actions["legacy"] = {"id": "legacy", "name": "옛 클릭", "type": "single", "coords": [[1, 2]]}
    engine.action_order = ["legacy"]
    engine.cycles[0]["actions"] = ["legacy"]
    simple_mode.prepare_flow(engine)

    assert engine.cycles[0]["actions"][0]["action_id"] == "legacy"
    assert engine.action_order == ["legacy"]
    assert engine.actions["legacy"]["name"] == "옛 클릭"


def test_simple_mode_f_advanced_compatible_edit_returns_with_same_objects():
    engine = FakeEngine()
    engine.add_action("stable", "원래 이름")
    simple_mode.prepare_flow(engine)
    original_action = engine.actions["stable"]
    original_step = engine.cycles[0]["actions"][0]

    # Simulate a normal Advanced Mode edit without converting or copying the workflow.
    original_action["name"] = "고급 모드에서 수정"
    original_action["coords"] = [[77, 88]]
    original_step["interval"] = 0.25
    result = simple_mode.inspect_engine(engine)

    assert result["compatible"] is True
    assert engine.actions["stable"] is original_action
    assert engine.cycles[0]["actions"][0] is original_step
    assert engine.cycles[0]["actions"][0]["action_id"] == "stable"
    assert engine.actions["stable"]["coords"] == [[77, 88]]


def test_simple_mode_h_existing_save_shape_needs_no_simple_metadata():
    engine = FakeEngine()
    engine.add_action("saved", "저장된 클릭")
    engine.conditions.append({"name": "완료", "cond_type": "text", "texts": ["완료"]})
    simple_mode.prepare_flow(engine)
    simple_mode.add_trigger(engine, 0)

    persisted = copy.deepcopy({
        "actions": engine.actions,
        "action_order": engine.action_order,
        "cycles": engine.cycles,
        "conditions": engine.conditions,
        "global_sequence": engine.global_sequence,
        "global_cycles": engine.global_cycles,
        "global_loop_mode": engine.global_loop_mode,
        "global_loop_count": engine.global_loop_count,
    })
    assert "simple_mode" not in persisted

    restored = FakeEngine()
    for key, value in persisted.items():
        setattr(restored, key, value)
    result = simple_mode.inspect_engine(restored)

    assert result["compatible"] is True
    assert result["action_count"] == 1
    assert result["trigger_sequence_indices"] == [0]
    assert restored.cycles[0]["actions"][0]["action_id"] == "saved"


def test_simple_mode_g_complex_advanced_flow_is_read_only_and_unchanged():
    engine = FakeEngine()
    engine.cycles.append({"name": "두 번째", "actions": []})
    engine.global_sequence = [
        {"type": "cycle", "cycle_index": 0},
        {"type": "cycle", "cycle_index": 1},
    ]
    before = copy.deepcopy((engine.cycles, engine.global_sequence, engine.actions))
    result = simple_mode.prepare_flow(engine)

    assert result["compatible"] is False
    assert result["read_only"] is True
    assert "여러 사이클" in " ".join(result["reasons"])
    assert (engine.cycles, engine.global_sequence, engine.actions) == before


def test_simple_mode_h_internal_branch_and_advanced_trigger_target_are_rejected():
    engine = FakeEngine()
    engine.conditions.append({"cond_type": "text", "texts": ["완료"]})
    engine.cycles[0]["actions"] = [{"type": "trigger", "cond_index": 0}]
    assert simple_mode.inspect_engine(engine)["compatible"] is False

    engine.cycles[0]["actions"] = []
    engine.global_sequence = [
        {"type": "trigger", "condition_index": 0, "target_type": "action", "action_id": "a"},
        {"type": "cycle", "cycle_index": 0},
    ]
    engine.global_loop_mode = "count"
    result = simple_mode.inspect_engine(engine)
    assert result["compatible"] is False
    assert "별도의 액션" in " ".join(result["reasons"])


def test_simple_mode_rejects_advanced_repetition_instead_of_flattening_it():
    engine = FakeEngine()
    engine.add_action("repeat")
    simple_mode.prepare_flow(engine)
    engine.cycles[0]["loop_mode"] = "count"
    engine.cycles[0]["loop_count"] = 3
    before = copy.deepcopy(engine.cycles)

    result = simple_mode.prepare_flow(engine)
    assert result["compatible"] is False
    assert "반복" in " ".join(result["reasons"])
    assert engine.cycles == before


def test_simple_mode_rejects_action_retry_branch():
    engine = FakeEngine()
    engine.add_action("retry")
    engine.actions["retry"]["retry_enabled"] = True
    result = simple_mode.inspect_engine(engine)

    assert result["compatible"] is False
    assert "재시도" in " ".join(result["reasons"])


def test_simple_mode_keeps_advanced_record_group_read_only():
    engine = FakeEngine()
    engine.add_action("inside")
    engine.cycles[0]["actions"] = [
        {"type": "record_group_start", "label": "원본 녹화"},
        simple_mode._default_step("inside"),
        {"type": "record_group_end"},
    ]
    before = copy.deepcopy(engine.cycles)

    result = simple_mode.prepare_flow(engine)
    assert result["compatible"] is False
    assert "분할 녹화" in " ".join(result["reasons"])
    assert engine.cycles == before

def test_simple_mode_i_record_commit_expands_to_normal_actions_and_removes_wrapper():
    engine = FakeEngine()
    simple_mode.prepare_flow(engine)

    def commit_recording(_drop):
        engine.actions["record"] = {"id": "record", "name": "녹화", "type": "record"}
        engine.action_order.append("record")
        engine.cycles[0]["actions"].append(simple_mode._default_step("record"))
        return "record"

    def split_record_action_simple(_cycle_index, step_index):
        engine.actions["generated"] = {"id": "generated", "name": "녹화 클릭", "type": "single", "coords": [[3, 4]]}
        engine.action_order.append("generated")
        engine.cycles[0]["actions"][step_index:step_index + 1] = [
            simple_mode._default_step("generated"),
        ]
        return {"step_count": 1}

    engine.commit_recording = commit_recording
    engine.split_record_action_simple = split_record_action_simple
    result = simple_mode.commit_recording(engine, [])

    assert result["split"] is True
    assert [step["action_id"] for step in engine.cycles[0]["actions"]] == ["generated"]
    assert "record" not in engine.actions
    assert engine.action_order == ["generated"]
    assert result["compatible"] is True


def test_simple_mode_record_commit_keeps_raw_record_when_safe_split_is_refused():
    engine = FakeEngine()
    simple_mode.prepare_flow(engine)

    def commit_recording(_drop):
        engine.actions["chord"] = {"id": "chord", "name": "조합키 녹화", "type": "record"}
        engine.action_order.append("chord")
        engine.cycles[0]["actions"].append(simple_mode._default_step("chord"))
        return "chord"

    engine.commit_recording = commit_recording
    engine.split_record_action_simple = lambda _cycle, _step: None
    result = simple_mode.commit_recording(engine, [])

    assert result["split"] is False
    assert engine.cycles[0]["actions"][0]["action_id"] == "chord"
    assert engine.actions["chord"]["type"] == "record"
    assert engine.action_order == ["chord"]
    assert result["compatible"] is True


# ── 조건 빼기(remove_trigger) ────────────────────────────────────────────────
#
# 간단 모드의 아홉 함수 중 **이것만 시험이 없었다**. 사용자가 실제로 누르는
# 기능이다(frontend/main.js의 'simple/trigger/remove').
#
# 특히 중요한 것은 "트리거가 맞는지" 확인하는 부분이다. 실행 순서에는 조건과
# **실행 묶음(cycle)이 함께** 들어 있어서, 그 확인이 없으면 조건을 빼려다
# 실행 묶음을 지운다 - 매크로가 아무것도 실행하지 않게 된다. 화면에는 조건
# 하나가 사라진 것으로만 보이므로 알아채기도 어렵다.
def _engine_with_two_triggers():
    engine = FakeEngine()
    engine.add_action("a1", "클릭")
    engine.conditions.append({"cond_type": "text", "texts": ["첫째"]})
    engine.conditions.append({"cond_type": "text", "texts": ["둘째"]})
    simple_mode.prepare_flow(engine)
    simple_mode.add_trigger(engine, 0)
    simple_mode.add_trigger(engine, 1)
    return engine


def test_simple_mode_조건을_빼도_나머지_순서가_그대로다():
    engine = _engine_with_two_triggers()
    assert [item["type"] for item in engine.global_sequence] == ["trigger", "trigger", "cycle"]
    kept = engine.global_sequence[1]["condition_index"]

    result = simple_mode.remove_trigger(engine, 0)

    assert result is not None and result["compatible"] is True
    assert [item["type"] for item in engine.global_sequence] == ["trigger", "cycle"]
    assert engine.global_sequence[0]["condition_index"] == kept, "다른 조건이 삭제됐습니다"
    assert result["trigger_sequence_indices"] == [0]
    assert result["cycle_sequence_index"] == 1


def test_simple_mode_조건을_빼도_조건_자체는_남는다():
    """조건은 여러 곳에서 공유될 수 있다. 실행 순서에서 빼는 것과 조건을 지우는
    것은 다른 일이다."""
    engine = _engine_with_two_triggers()
    before = copy.deepcopy(engine.conditions)
    simple_mode.remove_trigger(engine, 0)
    assert engine.conditions == before, "실행 순서에서 제외했을 뿐인데 조건이 사라졌습니다"


def test_simple_mode_실행묶음을_조건인_줄_알고_지우지_않는다():
    """실행 순서에는 조건과 실행 묶음이 함께 들어 있다. 확인 없이 지우면 매크로가
    아무것도 실행하지 않게 되는데, 화면에는 조건이 사라진 것으로만 보인다."""
    engine = _engine_with_two_triggers()
    cycle_position = next(i for i, item in enumerate(engine.global_sequence)
                          if item.get("type") == "cycle")
    before = copy.deepcopy(engine.global_sequence)

    assert simple_mode.remove_trigger(engine, cycle_position) is None
    assert engine.global_sequence == before, "실행 묶음을 삭제했습니다"
    assert any(item.get("type") == "cycle" for item in engine.global_sequence)


def test_simple_mode_없는_자리를_빼달라면_아무것도_안_바꾼다():
    engine = _engine_with_two_triggers()
    before = copy.deepcopy(engine.global_sequence)
    for bad in (-1, len(engine.global_sequence), 999):
        assert simple_mode.remove_trigger(engine, bad) is None
    assert engine.global_sequence == before


def test_simple_mode_고급_매크로에서는_조건을_빼주지_않는다():
    """읽기 전용일 때는 손대지 않는다 - 간단 모드가 이해하지 못하는 구조를
    건드리면 고급 설정이 조용히 사라진다."""
    engine = _engine_with_two_triggers()
    engine.global_monitors.append({"cond_index": 0})      # 간단 모드가 못 다루는 구성
    status = simple_mode.inspect_engine(engine)
    assert status["compatible"] is False
    before = copy.deepcopy(engine.global_sequence)

    assert simple_mode.remove_trigger(engine, 0) is None
    assert engine.global_sequence == before, "읽기 전용인데 실행 순서를 변경했습니다"
