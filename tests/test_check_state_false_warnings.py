# SPDX-FileCopyrightText: 2026 ORNel
# SPDX-License-Identifier: GPL-3.0-only
"""스크립트 검사가 **쓰이고 있는 것**을 안 쓴다고 나무라지 않는가.

없는 경고는 없느니만 못하다. 사용자는 멀쩡한 매크로를 고치려 들고, AI는 경고가 가리키는
것을 지워 진짜로 망가뜨린다 - 이 검사 결과는 AI가 자기가 만든 워크플로를 확인하는 자리다.

둘이 걸렸다:
  - 백그라운드 감시(반사 동작)에만 걸어 둔 조건 → "아무 데서도 쓰지 않습니다"
  - 트리거의 "감지 시 실행할 대상"으로만 부르는 사이클 → "실행되지 않습니다"

둘째가 특히 나쁘다. "물약 아이콘이 보이면 물약 사이클 실행"은 이 기능의 본래 쓰임인데,
그 사이클을 "실행되지 않습니다"라고 알린 셈이다.
"""
import script_format


def _state(**parts):
    base = {
        "schema_version": 0,
        "actions": {"a1": {"id": "a1", "name": "클릭", "type": "single",
                           "coords": [(1, 2)]}},
        "action_order": ["a1"],
        "cycles": [{"name": "주사이클", "actions": [{"action_id": "a1"}]}],
        "conditions": [], "variables": {}, "variable_initial": {},
        "global_sequence": [{"type": "cycle", "cycle_index": 0}],
        "global_cycles": [], "global_monitors": [],
    }
    base.update(parts)
    return base


_조건 = {"cond_type": "variable", "name": "반사조건", "var_name": "v",
        "var_operator": ">=", "var_value": 1}


def _경고(state, 이름, 말):
    return [w for w in script_format.check_state(state) if 이름 in w and 말 in w]


def _두사이클(**parts):
    return _state(cycles=[{"name": "주사이클", "actions": [{"action_id": "a1"}]},
                          {"name": "반응사이클", "actions": [{"action_id": "a1"}]}],
                  conditions=[_조건], variables={"v": 0}, variable_initial={"v": 0},
                  **parts)


# ── 쓰이고 있는 것은 안 나무란다 ────────────────────────────────────────
def test_백그라운드_감시만_쓰는_조건을_안_나무란다():
    state = _state(conditions=[_조건], variables={"v": 0}, variable_initial={"v": 0},
                   global_monitors=[{"type": "trigger", "cond_index": 0,
                                     "is_background": True}])
    assert not _경고(state, "반사조건", "아무 데서도")


def test_트리거가_부르는_사이클을_안_나무란다():
    state = _두사이클(global_sequence=[
        {"type": "cycle", "cycle_index": 0},
        {"type": "trigger", "condition_index": 0,
         "target_type": "cycle", "target_index": 1}])
    assert not _경고(state, "반응사이클", "실행되지 않습니다")


def test_사이클_안_트리거가_부르는_사이클도_안_나무란다():
    state = _두사이클()
    state["cycles"][0]["actions"].append({
        "type": "trigger", "cond_index": 0,
        "target_type": "cycle", "target_index": 1})
    assert not _경고(state, "반응사이클", "실행되지 않습니다")


def test_지정_시퀀스가_부르는_사이클도_안_나무란다():
    state = _두사이클(global_sequence=[
        {"type": "cycle", "cycle_index": 0},
        {"type": "trigger", "condition_index": 0, "after_trigger": "sequence",
         "sequence_tasks": [{"target_type": "cycle", "target_id": 1}]}])
    assert not _경고(state, "반응사이클", "실행되지 않습니다")


def test_실행_순서_변경이_부르는_사이클도_안_나무란다():
    """순서 변경은 사이클 번호를 1부터 센 글자다("2-1")."""
    state = _두사이클(global_sequence=[
        {"type": "cycle", "cycle_index": 0},
        {"type": "trigger", "condition_index": 0, "after_trigger": "change_order",
         "new_order": "2-1"}])
    assert not _경고(state, "반응사이클", "실행되지 않습니다")


def test_백그라운드_감시가_부르는_사이클도_안_나무란다():
    state = _두사이클(global_monitors=[{"type": "trigger", "cond_index": 0,
                                    "target_type": "cycle", "target_index": 1}])
    assert not _경고(state, "반응사이클", "실행되지 않습니다")


# ── 진짜로 안 쓰는 것은 여전히 잡는다 ───────────────────────────────────
def test_진짜_안_쓰는_조건은_여전히_잡는다():
    """다 빼 버리면 "만들어만 두고 잊은 것"을 못 잡는다."""
    state = _state(conditions=[dict(_조건, name="진짜안씀")],
                   variables={"v": 0}, variable_initial={"v": 0})
    assert _경고(state, "진짜안씀", "아무 데서도")


def test_진짜_닿지_않는_사이클은_여전히_잡는다():
    state = _state(cycles=[{"name": "주사이클", "actions": [{"action_id": "a1"}]},
                           {"name": "버려진사이클", "actions": [{"action_id": "a1"}]}])
    assert _경고(state, "버려진사이클", "실행되지 않습니다")


def test_트리거가_액션을_부르는_것은_사이클로_세지_않는다():
    """target_type이 action이면 사이클 번호가 아니다 - 잘못 세면 엉뚱한 사이클이 살아난다."""
    state = _두사이클(global_sequence=[
        {"type": "cycle", "cycle_index": 0},
        {"type": "trigger", "condition_index": 0,
         "target_type": "action", "action_id": "a1", "target_index": 1}])
    assert _경고(state, "반응사이클", "실행되지 않습니다")
