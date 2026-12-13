# SPDX-FileCopyrightText: 2026 ORNel
# SPDX-License-Identifier: GPL-3.0-only
"""매크로 개요가 **쓰이고 있는 액션을 안 쓴다고** 말하지 않는가.

개요는 AI가 큰 매크로를 고치기 전에 먼저 읽는 목록이다. 거기 "안 쓰임"으로 실린 액션은
지워도 되는 것으로 읽힌다 - 그런데 "체력이 낮으면 물약 키 누르기"의 그 액션이 사이클
스텝에 없다는 이유로 안 쓰인다고 보고됐다. 지우면 반사 동작이 죽는다.

액션을 가리키는 자리는 액션을 지울 때 참조를 걷어내는 곳과 같아야 한다
(backend/server.py의 _remove_trigger_action_references).
"""
import script_format


_조건 = {"cond_type": "variable", "name": "체력낮음", "var_name": "v",
        "var_operator": "<", "var_value": 30}


def _state(**parts):
    base = {
        "actions": {
            "a1": {"id": "a1", "name": "평범한클릭", "type": "single", "coords": [(1, 2)]},
            "a2": {"id": "a2", "name": "물약먹기", "type": "key_down", "coords": [], "key": "1"},
        },
        "cycles": [{"name": "사이클1", "actions": [{"action_id": "a1"}]}],
        "conditions": [_조건],
        "variables": {"v": 0},
        "global_sequence": [{"type": "cycle", "cycle_index": 0}],
        "global_monitors": [],
    }
    base.update(parts)
    return base


def _쓰임(state, 이름):
    for a in script_format.outline_state(state)["액션"]:
        if a["이름"] == 이름:
            return a["쓰임"]
    raise AssertionError(f"개요에 '{이름}'이 없습니다")


def test_사이클_스텝의_액션은_쓰인다():
    assert _쓰임(_state(), "평범한클릭") is True


def test_반사_동작이_누르는_액션도_쓰인다():
    state = _state(global_sequence=[
        {"type": "cycle", "cycle_index": 0},
        {"type": "trigger", "condition_index": 0, "is_background": True,
         "target_type": "action", "action_id": "a2"}])
    assert _쓰임(state, "물약먹기") is True


def test_사이클_안_트리거가_부르는_액션도_쓰인다():
    state = _state()
    state["cycles"][0]["actions"].append({
        "type": "trigger", "cond_index": 0,
        "target_type": "action", "action_id": "a2"})
    assert _쓰임(state, "물약먹기") is True


def test_지정_시퀀스의_액션도_쓰인다():
    state = _state(global_sequence=[
        {"type": "cycle", "cycle_index": 0},
        {"type": "trigger", "condition_index": 0, "after_trigger": "sequence",
         "sequence_tasks": [{"target_type": "action", "target_id": "a2"}]}])
    assert _쓰임(state, "물약먹기") is True


def test_백그라운드_감시가_부르는_액션도_쓰인다():
    state = _state(global_monitors=[
        {"type": "trigger", "cond_index": 0,
         "target_type": "action", "action_id": "a2"}])
    assert _쓰임(state, "물약먹기") is True


def test_진짜_안_쓰는_액션은_여전히_안_쓰인다고_한다():
    """다 "쓰인다"고 하면 만들어만 두고 잊은 액션을 못 찾는다."""
    assert _쓰임(_state(), "물약먹기") is False


def test_트리거가_사이클을_부르는_것은_액션으로_세지_않는다():
    """target_type이 cycle이면 action_id가 남아 있어도 액션 참조가 아니다."""
    state = _state(global_sequence=[
        {"type": "cycle", "cycle_index": 0},
        {"type": "trigger", "condition_index": 0,
         "target_type": "cycle", "target_index": 0, "action_id": "a2"}])
    assert _쓰임(state, "물약먹기") is False
