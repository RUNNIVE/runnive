# SPDX-FileCopyrightText: 2026 ORNel
# SPDX-License-Identifier: GPL-3.0-only
"""변수 계산식이 계산기로만 남고, 파이썬 실행기로 열리지 않는지 확인한다."""

import math

from macro_core import MacroEngine
from variable_expressions import (
    VariableExpressionError,
    evaluate_variable_expression,
    validate_variable_expression,
)


def _rejects(call, *, message=None):
    """VariableExpressionError가 나야 통과한다. 안 나면 그게 실패다."""
    try:
        call()
    except VariableExpressionError as exc:
        if message is not None:
            assert message in str(exc), f"오류 문구에 '{message}'가 없다: {exc}"
        return
    raise AssertionError("VariableExpressionError가 나야 하는데 그냥 통과했다")


def test_expression_supports_variables_arithmetic_functions_and_conditionals():
    variables = {"위력": 120, "필요 에너지": 40, "보너스": 3}
    result = evaluate_variable_expression(
        "round((${위력} * 1.5) / max(${필요 에너지}, 1), 2) + 보너스",
        variables,
    )
    assert result == 7.5
    assert evaluate_variable_expression("10 if ${위력} >= 100 else 1", variables) == 10
    approx = evaluate_variable_expression("clamp(-3, 0, 5) + sqrt(9) + pi", variables)
    assert abs(approx - (3 + math.pi)) < 1e-9


def test_expression_can_reference_target_current_value():
    assert evaluate_variable_expression("현재값 * 2 + 1", {}, current_value=4) == 9
    assert evaluate_variable_expression("current % 3", {}, current_value=8) == 2


def test_expression_rejects_python_escape_hatches():
    """계산식은 계산만 해야 한다. 여기 하나라도 통과하면 매크로 파일 하나로
    남의 PC에서 아무 코드나 돌릴 수 있게 된다."""
    for expression in (
        "__import__('os').system('echo unsafe')",
        "(1).__class__",
        "[x for x in (1, 2)]",
        "unknown_function(1)",
        "sqrt(1, 2)",
    ):
        _rejects(lambda exp=expression: validate_variable_expression(exp))


def test_expression_reports_missing_variable_and_zero_division():
    _rejects(lambda: evaluate_variable_expression("${없음} + 1", {}),
             message="등록되지 않은 변수")
    _rejects(lambda: evaluate_variable_expression("1 / ${영}", {"영": 0}),
             message="0으로 나눌")


def test_macro_engine_applies_legacy_and_expression_operations_without_corrupting_on_error():
    engine = MacroEngine()
    engine.variables = {"값": 10, "배수": 3}

    engine._apply_var_edit({"var_edit_name": "값", "var_edit_operator": "*", "var_edit_value": 2})
    assert engine.variables["값"] == 20
    engine._apply_var_edit({"var_edit_name": "값", "var_edit_operator": "/", "var_edit_value": 4})
    assert engine.variables["값"] == 5
    engine._apply_var_edit({
        "var_edit_name": "값",
        "var_edit_operator": "expr",
        "var_edit_expression": "현재값 ** 2 + ${배수}",
    })
    assert engine.variables["값"] == 28

    # 계산식이 실패해도 값이 반쯤 바뀐 채로 남으면 안 된다.
    engine._apply_var_edit({
        "var_edit_name": "값", "var_edit_operator": "expr", "var_edit_expression": "1 / 0",
    })
    assert engine.variables["값"] == 28


# ── 짧은 수식 하나가 앱을 멈춰 세우던 것 ─────────────────────────────────────
#
# round/floor/ceil이 파이썬 정수를 돌려줬고, 정수끼리의 거듭제곱은 자릿수 제한이
# 없다. 실측(고치기 전): `floor(9) ** floor(9) ** floor(99)` — 33글자짜리 이 식은
# 25초를 줘도 안 끝났고 메모리도 계속 먹었다. 길이 제한(1000자)과 노드 수
# 제한(128개)을 둘 다 여유롭게 통과한다.
#
# **매크로를 여는 것만으로도 걸린다.** script_format이 .ams를 읽으면서 수식을
# 검증하며 같은 계산을 하기 때문이다 - .ams는 서로 주고받고 AI도 만든다.
def _timed(call, *args):
    import time
    started = time.perf_counter()
    try:
        call(*args)
        outcome = "통과"
    except VariableExpressionError:
        outcome = "거절"
    return outcome, time.perf_counter() - started


_HANGING_EXPRESSIONS = (
    "floor(9) ** floor(9) ** floor(99)",
    "round(2) ** round(2) ** round(1000000)",
    "ceil(2) ** ceil(2) ** ceil(100000)",
    "round(2) ** round(200000000)",
)


def test_거대한_거듭제곱이_계산을_멈춰_세우지_않는다():
    for expression in _HANGING_EXPRESSIONS:
        outcome, elapsed = _timed(evaluate_variable_expression, expression, {})
        assert outcome == "거절", f"{expression} 을(를) 거절하지 않았습니다"
        assert elapsed < 1.0, f"{expression} 계산에 {elapsed:.1f}초가 걸렸습니다"


def test_매크로를_여는_것만으로_멈추지_않는다():
    """검증은 .ams를 읽을 때도 돈다(script_format). 여기서 멈추면 실행하기도 전에
    앱이 멎는다."""
    for expression in _HANGING_EXPRESSIONS:
        _, elapsed = _timed(validate_variable_expression, expression)
        assert elapsed < 1.0, f"{expression} 검증에 {elapsed:.1f}초가 걸렸습니다"


def test_반올림_함수들은_실수를_돌려준다():
    """이것이 위 문제의 뿌리다. 정수가 나오면 거듭제곱이 자릿수 제한 없이 커진다."""
    from variable_expressions import _FUNCTIONS
    for name in ("round", "floor", "ceil"):
        result = _FUNCTIONS[name](2.7)
        assert isinstance(result, float), f"{name}이 {type(result).__name__}를 돌려줍니다"


def test_거듭제곱_연산자_자체가_실수로_계산한다():
    """반올림 함수들이 실수를 돌려주는 것만으로도 지금은 막히지만, 연산자에도
    같은 자물쇠를 건다. 나중에 정수를 돌려주는 함수가 하나라도 추가되면 자물쇠가
    하나뿐인 쪽은 곧바로 다시 뚫린다."""
    import ast
    from variable_expressions import _BINARY_OPERATORS
    power = _BINARY_OPERATORS[ast.Pow]
    assert isinstance(power(2, 3), float), "거듭제곱이 정수를 돌려줍니다"
    try:
        power(9, 9 ** 99)
    except OverflowError:
        pass
    else:
        assert False, "정수 지수를 자릿수 제한 없이 계산했습니다"


def test_큰_수_오류를_사람이_읽을_수_있게_말한다():
    """예전 문구는 파이썬 오류 코드 그대로인 \"(34, 'Result too large')\"였다."""
    try:
        evaluate_variable_expression("2 ** 100000", {})
    except VariableExpressionError as exc:
        assert "너무 커서" in str(exc), str(exc)
        assert "Result too large" not in str(exc), str(exc)
    else:
        assert False, "거절하지 않았습니다"


# ── 변수 하나가 잘못되면 그 매크로의 모든 수식이 터지던 것 ───────────────────
def test_숫자가_아닌_변수값이_수식을_터뜨리지_않는다():
    """매크로 파일은 사용자 데이터다 - 손으로 고칠 수도, AI가 쓸 수도 있다.
    예전에는 float(None)이 raw TypeError를 냈고 아무도 잡지 않았다. 게다가
    **그 변수를 식에서 쓰지 않아도** 터졌다 - 변수 목록에 있기만 하면 되므로,
    잘못된 변수 하나가 그 매크로의 모든 수식을 멈췄다."""
    for broken in (None, [1, 2], {"a": 1}, object()):
        assert evaluate_variable_expression("1 + 1", {"멀쩡한변수": 2.0, "깨진변수": broken}) == 2.0


def test_깨진_변수를_실제로_쓰면_이유를_말해준다():
    """조용히 넘기는 것은 '쓰지 않았을 때'만이다. 실제로 쓰면 알려줘야 한다."""
    for expression in ("깨진변수 + 1", "${깨진변수} + 1"):
        try:
            evaluate_variable_expression(expression, {"깨진변수": None})
        except VariableExpressionError:
            pass
        else:
            assert False, f"{expression} 을(를) 조용히 넘겼습니다"


# ── 내부 이름이 사용자 변수를 밀어내 조용히 틀리던 것 ────────────────────────
def test_내부이름과_같은_변수명이_있어도_값이_섞이지_않는다():
    """${...}는 내부적으로 __ornel_var_0 같은 이름으로 바뀐다. 사용자가 마침 그
    이름의 변수를 갖고 있으면 그 자리에 다른 값이 들어갔다.
    실측(고치기 전): ${진짜}(10) + __ornel_var_0(999)이 **오류 없이 20**을 냈다."""
    result = evaluate_variable_expression(
        "${진짜} + __ornel_var_0", {"진짜": 10.0, "__ornel_var_0": 999.0})
    assert result == 1009.0, f"사용자 변수가 밀려났습니다: {result}"

    # 여러 개가 겹쳐도 마찬가지
    result = evaluate_variable_expression(
        "${가} + ${나} + __ornel_var_0 + __ornel_var_1",
        {"가": 1.0, "나": 2.0, "__ornel_var_0": 100.0, "__ornel_var_1": 200.0})
    assert result == 303.0, result


def test_평범한_수식은_그대로_돈다():
    """멈춤을 막느라 계산기를 망가뜨리지 않았는지."""
    variables = {"에너지": 3.0, "대기시간": 2.5}
    cases = {
        "1 + 2 * 3": 7.0, "7 / 2": 3.5, "7 // 2": 3.0, "7 % 3": 1.0,
        "2 ** 10": 1024.0, "sqrt(16)": 4.0, "abs(-3)": 3.0,
        "round(2.567, 2)": 2.57, "floor(2.7)": 2.0, "ceil(2.1)": 3.0,
        "min(3, 5)": 3.0, "max(${에너지}, 1)": 3.0,
        "clamp(${대기시간} * 2, 1, 10)": 5.0,
        "ifelse(에너지 > 2, 100, 0)": 100.0,
        "1 < 2 < 3": 1.0, "1 < 5 < 3": 0.0,
    }
    for expression, expected in cases.items():
        got = evaluate_variable_expression(expression, variables, current_value=5.0)
        assert abs(got - expected) < 1e-9, f"{expression} = {got} (기대 {expected})"
    assert evaluate_variable_expression("현재값 + 1", variables, current_value=5.0) == 6.0
