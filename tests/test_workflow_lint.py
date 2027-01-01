# SPDX-FileCopyrightText: 2026 ORNel
# SPDX-License-Identifier: GPL-3.0-only
"""🧪 실행하기 전에 잡을 수 있는 것들.

`check_state`는 "문법은 맞는데 실행하면 아무 일도 안 일어나는" 매크로를 찾는다. 여기 시험의
절반은 **없는 경고를 만들지 않는지**를 본다 - 틀린 경고가 섞이면 사용자는 경고 전체를
무시하게 되고, 그러면 진짜 경고도 같이 죽는다.
"""
import script_format


def _state(**over):
    base = {
        "actions": {}, "action_order": [], "conditions": [],
        "cycles": [], "global_sequence": [],
        "variables": {}, "variable_initial": {},
    }
    base.update(over)
    return base


def _warnings(state, keyword=None):
    found = script_format.check_state(state)
    return [w for w in found if keyword is None or keyword in w]


# ── 변수 ─────────────────────────────────────────────────────────────────────

def test_없는_변수를_읽으면_알려준다():
    """엔진은 등록되지 않은 변수를 0으로 보고 조용히 계속 간다. 실행해도 아무도
    잘못을 눈치채지 못하므로 여기서 잡아야 한다."""
    state = _state(
        conditions=[{"name": "확인", "cond_type": "variable", "var_name": "없는변수",
                     "var_operator": "==", "var_value": 1}],
        cycles=[{"index": 0, "name": "c", "loop_mode": "once",
                 "actions": [{"type": "trigger", "cond_index": 0}]}],
        global_sequence=[{"type": "cycle", "cycle_index": 0}])
    hits = _warnings(state, "없는변수")
    # '0으로 취급'은 옛말 - 지금은 값을 넣는 단계는 멈추고 조건은 늘 '아님'(2026-11-11 처음 쓰는 사람 시험 4차)
    assert hits and "항상 '아님'" in hits[0] and "0으로" not in hits[0], hits


def test_만들어만_두고_안_쓰는_변수를_알려준다():
    state = _state(variables={"안쓰는변수": 0})
    assert _warnings(state, "안쓰는변수"), "사용하지 않는 변수를 못 잡았다"


def test_담기_액션이_채우는_변수는_안_쓴다고_하지_않는다():
    """capture_value가 값을 넣는 변수는 '쓰이는' 변수다."""
    state = _state(
        actions={"a1": {"type": "capture_value", "name": "저장",
                        "source": "clipboard", "var_name": "값"}},
        action_order=["a1"],
        cycles=[{"index": 0, "name": "c", "loop_mode": "once",
                 "actions": [{"action_id": "a1"}]}],
        global_sequence=[{"type": "cycle", "cycle_index": 0}],
        variables={"값": ""})
    assert not _warnings(state, "'값'"), _warnings(state, "'값'")


def test_수식_안의_변수도_쓰는_것으로_센다():
    state = _state(
        actions={"a1": {"type": "single", "name": "클릭", "coords": [[1, 2]]}},
        action_order=["a1"],
        cycles=[{"index": 0, "name": "c", "loop_mode": "once",
                 "actions": [{"action_id": "a1", "interval_mode": "expr",
                              "interval_expression": "${지연} * 2"}]}],
        global_sequence=[{"type": "cycle", "cycle_index": 0}],
        variables={"지연": 1})
    assert not _warnings(state, "'지연'"), _warnings(state, "'지연'")


def test_변수_조작이_채우는_변수도_쓰는_것으로_센다():
    state = _state(
        actions={"a1": {"type": "single", "name": "클릭", "coords": [[1, 2]]}},
        action_order=["a1"],
        cycles=[{"index": 0, "name": "c", "loop_mode": "once",
                 "actions": [{"action_id": "a1"},
                             {"type": "trigger", "cond_index": None,
                              "var_edit_name": "횟수", "var_edit_operator": "+",
                              "var_edit_value": 1}]}],
        global_sequence=[{"type": "cycle", "cycle_index": 0}],
        variables={"횟수": 0})
    assert not _warnings(state, "'횟수'"), _warnings(state, "'횟수'")


# ── 성능 ─────────────────────────────────────────────────────────────────────

def _repeating(action=None, condition=None, loop_mode="count"):
    steps = []
    actions = {}
    conditions = []
    if action:
        actions["a1"] = action
        steps.append({"action_id": "a1"})
    if condition:
        conditions.append(condition)
        steps.append({"type": "trigger", "cond_index": 0})
    return _state(
        actions=actions, action_order=list(actions), conditions=conditions,
        cycles=[{"index": 0, "name": "c", "loop_mode": loop_mode, "loop_count": 100,
                 "actions": steps}],
        global_sequence=[{"type": "cycle", "cycle_index": 0}],
        variables={"글": ""} if action else {})


def test_반복_안에서_화면_전체를_읽으면_알려준다():
    state = _repeating(
        action={"type": "capture_value", "name": "화면읽기",
                "source": "screen_text", "var_name": "글"},
        condition={"name": "텍스트조건", "cond_type": "text", "texts": ["확인"]})
    hits = _warnings(state, "빨라집니다")
    assert len(hits) == 2, hits


def test_한_번만_도는_곳은_성능_경고를_하지_않는다():
    """한 번이면 티가 안 난다. 여기까지 경고하면 경고가 소음이 된다."""
    state = _repeating(
        action={"type": "capture_value", "name": "화면읽기",
                "source": "screen_text", "var_name": "글"},
        condition={"name": "텍스트조건", "cond_type": "text", "texts": ["확인"]},
        loop_mode="once")
    assert not _warnings(state, "빨라집니다"), _warnings(state, "빨라집니다")


def test_영역을_정해두면_성능_경고를_하지_않는다():
    state = _repeating(
        action={"type": "capture_value", "name": "화면읽기", "source": "screen_text",
                "var_name": "글", "search_regions": [[0, 0, 100, 50]]},
        condition={"name": "텍스트조건", "cond_type": "text", "texts": ["확인"],
                   "search_regions": [[0, 0, 100, 50]]})
    assert not _warnings(state, "빨라집니다"), _warnings(state, "빨라집니다")


def test_이미지_조건은_성능_경고_대상이_아니다():
    """이미지 매칭은 OCR보다 훨씬 싸다. 같이 경고하면 소음이 된다."""
    state = _repeating(
        condition={"name": "이미지조건", "cond_type": "image", "images": ["abc"]})
    assert not _warnings(state, "빨라집니다"), _warnings(state, "빨라집니다")


# ── 멀쩡한 매크로에는 조용해야 한다 ──────────────────────────────────────────

def test_제대로_만든_매크로에는_경고가_없다():
    """이 시험이 가장 중요하다. 멀쩡한 것에 경고가 붙으면 사용자는 경고를 안 읽게 된다."""
    state = _state(
        actions={"a1": {"type": "single", "name": "클릭", "coords": [[10, 20]]}},
        action_order=["a1"],
        conditions=[{"name": "버튼", "cond_type": "image", "images": ["abc"]}],
        cycles=[{"index": 0, "name": "사이클 1", "loop_mode": "once",
                 "actions": [{"type": "trigger", "cond_index": 0}, {"action_id": "a1"}]}],
        global_sequence=[{"type": "cycle", "cycle_index": 0}])
    assert script_format.check_state(state) == [], script_format.check_state(state)
