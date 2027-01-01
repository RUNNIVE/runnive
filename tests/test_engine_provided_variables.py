# SPDX-FileCopyrightText: 2026 ORNel
# SPDX-License-Identifier: GPL-3.0-only
"""엔진이 **실행 중에 넣어 주는 변수**를 호출자가 넘길 입력으로 오해하지 않는가.

대기 수식의 `반복횟수`(지금이 몇 번째 실행인지)와 변수 조작 수식의 `현재값`은 사용자가
미리 만들 수 없는 값이다. 엔진이 계산 직전에 넣어 준다.

이것을 모르면 **되는 기능이 거절당한다.** `${반복횟수} * 0.5`로 대기를 늘리는 평범한
매크로가 AI 실행에서 "필요한 입력값이 없습니다: 반복횟수"로 막혔고, 스크립트 검사는
"아무도 안 채우는 변수"라고 나무랐다.

더 나쁜 것은 그 오류를 **따랐을 때**다. 시키는 대로 값을 넘기면 `${반복횟수}`가 넘긴
숫자로 **굳어져** 회차마다 늘어나는 대기가 통째로 사라진다 - 오류를 따르면 조용히
틀리게 되는 길이다. 변수에 값 저장(capture)에서 이미 한 번 겪은 일과 같은 모양이다.
"""
import macro_core
import script_format
from backend.agent_runtime import AgentRuntime, AgentRuntimeError
from macro_core import MacroEngine


def _engine():
    engine = MacroEngine()
    engine.update_status = lambda *_a, **_k: None
    engine._log_and_notify = lambda *a, **k: None
    engine.variables = {}
    return engine


def _대기액션(engine, expression):
    aid = engine._create_action_entry("single", [(1, 2)])
    action = dict(engine.actions[aid])
    action.update({"interval": 9.0, "interval_unit": "s", "interval_mode": "expr",
                   "interval_expression": expression, "interval_expr_unit": "s"})
    return action


# ── 엔진이 실제로 넣어 준다(이 시험들의 전제) ───────────────────────────
def test_반복횟수는_맨이름으로도_자리표시자로도_통한다():
    engine = _engine()
    for expression in ("반복횟수 * 0.5", "${반복횟수} * 0.5"):
        값 = [engine._calculate_action_wait_time(_대기액션(engine, expression), i)
             for i in range(3)]
        assert 값 == [0.0, 0.5, 1.0], (expression, 값)


def test_목록에_적힌_이름이_실제로_다_통한다():
    """목록만 늘리고 엔진이 안 넣어 주면, 없는 변수를 있다고 우기는 셈이 된다."""
    engine = _engine()
    for name in macro_core.ENGINE_PROVIDED_VARIABLES:
        값 = engine._calculate_action_wait_time(_대기액션(engine, f"${{{name}}} + 1"), 2)
        assert 값 != 9.0, f"'{name}'이 수식에서 안 풀려 고정 대기로 물러났습니다"


# ── AI 실행이 입력으로 요구하지 않는다 ──────────────────────────────────
def _매크로(expression):
    return {
        "actions": {"a1": {"type": "single", "name": "클릭", "coords": [[1, 2]]}},
        "cycles": [{"name": "c", "actions": [
            {"action_id": "a1", "interval_mode": "expr",
             "interval_expression": expression}]}],
        "variables": {}, "conditions": [],
        "global_sequence": [], "global_monitors": [],
    }


def test_AI_실행이_반복횟수를_입력으로_요구하지_않는다():
    AgentRuntime._inject_inputs(_매크로("${반복횟수} * 0.5"), {})


def test_AI_실행이_진짜_입력은_여전히_요구한다():
    """엔진이 넣어 주는 것만 빼야 한다 - 다 빼면 진짜 빠진 입력을 못 잡는다."""
    try:
        AgentRuntime._inject_inputs(_매크로("${대기초} * 0.5"), {})
    except AgentRuntimeError as exc:
        assert "대기초" in str(exc), exc
    else:
        raise AssertionError("아무도 안 채우는 변수인데 입력을 요구하지 않았습니다")


# ── 스크립트 검사가 헛경고를 안 낸다 ────────────────────────────────────
def _검사(expression):
    state = {
        "schema_version": 0,
        "actions": {"a1": {"id": "a1", "name": "클릭", "type": "single",
                           "coords": [(1, 2)]}},
        "action_order": ["a1"],
        "cycles": [{"name": "c", "actions": [
            {"action_id": "a1", "interval_mode": "expr",
             "interval_expression": expression}]}],
        "conditions": [], "variables": {}, "variable_initial": {},
        "global_sequence": [{"type": "cycle", "cycle_index": 0}],
        "global_cycles": [], "global_monitors": [],
    }
    return script_format.check_state(state)


def test_검사가_반복횟수를_나무라지_않는다():
    경고 = _검사("${반복횟수} * 0.5")
    assert not [w for w in 경고 if "반복횟수" in w], 경고


def test_검사가_진짜_없는_변수는_여전히_나무란다():
    경고 = _검사("${대기초} * 0.5")
    assert [w for w in 경고 if "대기초" in w and "읽기만" in w], 경고
