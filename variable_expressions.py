# SPDX-FileCopyrightText: 2026 ORNel
# SPDX-License-Identifier: GPL-3.0-only
"""Safe numeric expressions for Ornel variable-edit steps.

Expressions intentionally support a small numeric language rather than Python itself.  Macro
files are user data and may be shared, so accepting attribute access, imports, comprehensions, or
arbitrary callables here would turn loading/running a macro into code execution.
"""

from __future__ import annotations

import ast
import math
import re
from decimal import ROUND_HALF_UP, Decimal
from typing import Mapping


class VariableExpressionError(ValueError):
    """Raised when an expression is invalid, unsafe, or cannot produce a finite number."""


_PLACEHOLDER_RE = re.compile(r"\$\{([^{}]+)\}")
_MAX_EXPRESSION_LENGTH = 1000
_MAX_AST_NODES = 128


def _clamp(value, minimum, maximum):
    if minimum > maximum:
        raise VariableExpressionError("clamp의 최솟값은 최댓값보다 클 수 없습니다.")
    return max(minimum, min(maximum, value))


def _ifelse(condition, when_true, when_false):
    return when_true if condition else when_false


# 아래 세 함수는 **반드시 실수(float)를 돌려준다.**
#
# 파이썬의 round/floor/ceil은 정수를 돌려주는데, 정수끼리의 거듭제곱은 자릿수 제한이
# 없다. 그래서 짧은 수식 하나가 끝나지 않는 계산이 됐다. 실측:
#     floor(9) ** floor(9) ** floor(99)      ← 33글자
# 이 식은 9의 (9의 99제곱)제곱이라 25초를 줘도 안 끝났고, 메모리도 계속 먹었다.
# 길이 제한(1000자)과 노드 수 제한(128개)을 둘 다 여유롭게 통과한다.
#
# 실수로 계산하면 같은 식이 즉시 OverflowError가 되어 "결과가 너무 큽니다"로 거절된다
# (실측: 2.0 ** 100000.0 → 0.00초에 거절).
#
# **매크로를 여는 것만으로도 걸린다.** script_format이 .ams를 읽으면서 수식을 검증할 때
# 같은 계산을 하므로, 이런 식이 든 파일은 실행하기도 전에 앱이 멈춘다 - .ams는 서로
# 주고받고 AI도 만든다.
def _round(value, digits=None):
    """엑셀처럼 반올림한다(5는 0에서 먼 쪽: 2.5 → 3, -2.5 → -3). 파이썬의 round는 2.5를 2로, 2.675를 2.67로 만들어
    금액이 1원·0.01씩 어긋났다(2027-01-02)."""
    if not math.isfinite(value):
        raise OverflowError("round of a non-finite number")
    digits = 0.0 if digits is None else float(digits)
    if not digits.is_integer():
        raise VariableExpressionError("round의 자릿수는 정수여야 합니다.")
    exact = Decimal(repr(float(round(value, 400))))      # 사람이 보는 숫자 그대로(2.675)를 반올림한다
    if -digits <= exact.as_tuple().exponent:
        return float(exact)                                     # 그 자리 아래에 숫자가 없다
    if exact.adjusted() < -digits - 1:
        return 0.0
    return float(exact.quantize(Decimal(1).scaleb(-int(digits)), rounding=ROUND_HALF_UP))


def _floor(value):
    return float(math.floor(value))


def _ceil(value):
    return float(math.ceil(value))


def _power(base, exponent):
    """거듭제곱은 항상 실수로. 정수끼리면 파이썬이 자릿수 제한 없이 계산해 멈추지 않는다."""
    return float(base) ** float(exponent)


_FUNCTIONS = {
    "abs": abs,
    "min": min,
    "max": max,
    "round": _round,
    "floor": _floor,
    "ceil": _ceil,
    "sqrt": math.sqrt,
    "pow": pow,
    "clamp": _clamp,
    "ifelse": _ifelse,
}
_FUNCTION_ARITIES = {
    "abs": (1, 1),
    "min": (1, None),
    "max": (1, None),
    "round": (1, 2),
    "floor": (1, 1),
    "ceil": (1, 1),
    "sqrt": (1, 1),
    "pow": (2, 2),
    "clamp": (3, 3),
    "ifelse": (3, 3),
}
_CONSTANTS = {"pi": math.pi, "e": math.e}
_BINARY_OPERATORS = {
    ast.Add: lambda a, b: a + b,
    ast.Sub: lambda a, b: a - b,
    ast.Mult: lambda a, b: a * b,
    ast.Div: lambda a, b: a / b,
    ast.FloorDiv: lambda a, b: a // b,
    ast.Mod: lambda a, b: a % b,
    ast.Pow: _power,
}
_UNARY_OPERATORS = {
    ast.UAdd: lambda value: value,
    ast.USub: lambda value: -value,
    ast.Not: lambda value: not value,
}
_COMPARATORS = {
    ast.Eq: lambda a, b: a == b,
    ast.NotEq: lambda a, b: a != b,
    ast.Lt: lambda a, b: a < b,
    ast.LtE: lambda a, b: a <= b,
    ast.Gt: lambda a, b: a > b,
    ast.GtE: lambda a, b: a >= b,
}


def _prepare_expression(expression: str, variables: Mapping[str, float]):
    expression = str(expression or "").strip()
    if not expression:
        raise VariableExpressionError("수식이 비어 있습니다.")
    if len(expression) > _MAX_EXPRESSION_LENGTH:
        raise VariableExpressionError(f"수식은 {_MAX_EXPRESSION_LENGTH}자 이하로 입력하세요.")

    values = {}

    def _as_number(value, name):
        """계산식에 쓸 숫자. 글자가 든 변수면 **왜** 안 되는지 분명히 말한다.

        예전에는 여기서 float()이 raw ValueError를 냈다. 부르는 쪽은
        VariableExpressionError만 잡으므로 그 예외가 그대로 올라가 매크로가 통째로 멈췄고,
        화면에는 "could not convert string to float"라는 영어만 남았다."""
        if isinstance(value, str):
            stripped = value.strip()
            try:
                return float(stripped)
            except ValueError:
                raise VariableExpressionError(
                    f"변수 '{name}'에는 텍스트(\"{value}\")가 들어 있어 계산에 사용할 수 없습니다. "
                    f"숫자 변수를 사용하거나, 텍스트는 '같다/포함' 조건으로 비교하세요.") from None
        try:
            return float(value)
        except (TypeError, ValueError):
            raise VariableExpressionError(
                f"변수 '{name}'의 값을 숫자로 읽을 수 없습니다: {value!r}") from None

    def replace_placeholder(match):
        name = match.group(1).strip()
        if not name:
            raise VariableExpressionError("${...} 안의 변수명이 비어 있습니다.")
        if name not in variables:
            raise VariableExpressionError(f"등록되지 않은 변수입니다: {name}")
        # 사용자가 마침 같은 이름의 변수를 갖고 있으면 그것을 비켜간다.
        # 예전에는 무조건 __ornel_var_0부터 썼고, 사용자 변수가 그 이름이면
        # 아래 루프의 setdefault가 밀려나 **사용자 변수 자리에 다른 값이 들어갔다.**
        # 실측: ${진짜}(10) + __ornel_var_0(999)이 오류 없이 20을 냈다(1009이 맞다).
        index = len(values)
        while True:
            internal_name = f"__ornel_var_{index}"
            if internal_name not in values and internal_name not in variables:
                break
            index += 1
        values[internal_name] = _as_number(variables[name], name)
        return internal_name

    prepared = _PLACEHOLDER_RE.sub(replace_placeholder, expression)
    for name, value in variables.items():
        # Simple identifiers can be written directly. ${이름에 공백} remains the unambiguous
        # spelling for every variable name and also avoids collisions with functions/constants.
        if (isinstance(name, str) and name.isidentifier()
                and name not in _FUNCTIONS and name not in _CONSTANTS
                and name not in {"현재값", "current"}):
            # 이름만 적어 쓰는 경로. 여기서는 숫자로 못 읽는 값을 **조용히 건너뛴다** -
            # 식에서 실제로 쓰지 않았다면 막을 이유가 없고, 쓰면 "알 수 없는 이름"으로 걸린다.
            #
            # None·목록·딕셔너리도 여기로 온다. 매크로 파일은 사용자 데이터라 손으로
            # 고칠 수도, AI가 쓸 수도 있다. 예전에는 float(value)가 raw TypeError를 냈고
            # 아무도 그것을 잡지 않았다 - 게다가 **그 변수를 식에서 쓰지 않아도** 터졌다.
            # 변수 목록에 있기만 하면 이 루프를 지나므로, 잘못된 변수 하나가 그 매크로의
            # 모든 수식을 멈췄다.
            try:
                values.setdefault(name, float(value.strip() if isinstance(value, str) else value))
            except (TypeError, ValueError):
                continue
    return prepared, values


def _evaluate_node(node, names):
    if isinstance(node, ast.Expression):
        return _evaluate_node(node.body, names)
    if isinstance(node, ast.Constant):
        if isinstance(node.value, bool):
            return node.value
        if not isinstance(node.value, (int, float)):
            raise VariableExpressionError("숫자 이외의 상수는 사용할 수 없습니다.")
        return float(node.value)
    if isinstance(node, ast.Name):
        if node.id in names:
            return names[node.id]
        if node.id in _CONSTANTS:
            return _CONSTANTS[node.id]
        raise VariableExpressionError(f"알 수 없는 이름입니다: {node.id}")
    if isinstance(node, ast.BinOp) and type(node.op) in _BINARY_OPERATORS:
        left = _evaluate_node(node.left, names)
        right = _evaluate_node(node.right, names)
        return _BINARY_OPERATORS[type(node.op)](left, right)
    if isinstance(node, ast.UnaryOp) and type(node.op) in _UNARY_OPERATORS:
        return _UNARY_OPERATORS[type(node.op)](_evaluate_node(node.operand, names))
    if isinstance(node, ast.BoolOp) and isinstance(node.op, (ast.And, ast.Or)):
        if isinstance(node.op, ast.And):
            for value in node.values:
                if not _evaluate_node(value, names):
                    return False
            return True
        for value in node.values:
            if _evaluate_node(value, names):
                return True
        return False
    if isinstance(node, ast.Compare):
        left = _evaluate_node(node.left, names)
        for operator, comparator in zip(node.ops, node.comparators):
            op_type = type(operator)
            if op_type not in _COMPARATORS:
                raise VariableExpressionError("지원하지 않는 비교 연산자입니다.")
            right = _evaluate_node(comparator, names)
            if not _COMPARATORS[op_type](left, right):
                return False
            left = right
        return True
    if isinstance(node, ast.IfExp):
        branch = node.body if _evaluate_node(node.test, names) else node.orelse
        return _evaluate_node(branch, names)
    if isinstance(node, ast.Call):
        if not isinstance(node.func, ast.Name) or node.func.id not in _FUNCTIONS:
            raise VariableExpressionError("허용되지 않은 함수 호출입니다.")
        if node.keywords:
            raise VariableExpressionError("함수의 이름 붙은 인자는 지원하지 않습니다.")
        minimum, maximum = _FUNCTION_ARITIES[node.func.id]
        argument_count = len(node.args)
        if argument_count < minimum or (maximum is not None and argument_count > maximum):
            expected = f"{minimum}개 이상" if maximum is None else (
                f"{minimum}개" if minimum == maximum else f"{minimum}~{maximum}개")
            raise VariableExpressionError(
                f"{node.func.id} 함수는 인자가 {expected} 필요합니다.")
        args = [_evaluate_node(arg, names) for arg in node.args]
        return _FUNCTIONS[node.func.id](*args)
    raise VariableExpressionError(f"지원하지 않는 수식 요소입니다: {type(node).__name__}")


def evaluate_variable_expression(expression, variables, current_value=0.0):
    """Evaluate *expression* using Ornel variables and return a finite float.

    Variables may be referenced as normal identifiers or with ``${any variable name}``.
    ``현재값`` and ``current`` always mean the target variable's value before this edit.
    """
    prepared, names = _prepare_expression(expression, variables or {})
    names["현재값"] = float(current_value)
    names["current"] = float(current_value)
    try:
        tree = ast.parse(prepared, mode="eval")
    except SyntaxError as exc:
        raise VariableExpressionError(f"수식 문법이 올바르지 않습니다: {exc.msg}") from exc
    if sum(1 for _ in ast.walk(tree)) > _MAX_AST_NODES:
        raise VariableExpressionError("수식이 너무 복잡합니다. 더 작은 단계로 나눠주세요.")
    try:
        result = _evaluate_node(tree, names)
        result = float(result)
    except VariableExpressionError:
        raise
    except ZeroDivisionError as exc:
        raise VariableExpressionError("0으로 나눌 수 없습니다.") from exc
    except OverflowError as exc:
        # 예전 문구는 "(34, 'Result too large')"였다. 파이썬이 낸 오류 코드 그대로라
        # 화면에서 읽어도 무슨 말인지 알 수 없다.
        raise VariableExpressionError(
            "계산 결과가 너무 커서 다룰 수 없습니다. 거듭제곱(**)의 지수를 줄여보세요.") from exc
    except (ArithmeticError, TypeError, ValueError) as exc:
        raise VariableExpressionError(f"수식을 계산할 수 없습니다: {exc}") from exc
    if not math.isfinite(result):
        raise VariableExpressionError("수식 결과는 유한한 숫자여야 합니다.")
    return result


def validate_variable_expression(expression):
    """Validate expression syntax/safety while allowing variables to be added later.

    Placeholder and identifier values are replaced with harmless dummy numbers. Runtime still
    performs the authoritative missing-variable and arithmetic checks against current state.
    """
    expression = str(expression or "").strip()
    placeholder_names = {match.group(1).strip(): 1.0 for match in _PLACEHOLDER_RE.finditer(expression)}
    prepared, names = _prepare_expression(expression, placeholder_names)
    try:
        tree = ast.parse(prepared, mode="eval")
    except SyntaxError as exc:
        raise VariableExpressionError(f"수식 문법이 올바르지 않습니다: {exc.msg}") from exc
    if sum(1 for _ in ast.walk(tree)) > _MAX_AST_NODES:
        raise VariableExpressionError("수식이 너무 복잡합니다. 더 작은 단계로 나눠주세요.")
    # Register otherwise-unknown identifiers as dummy variables, except call targets. The node
    # evaluator will still reject unsafe syntax such as attributes, subscripts and comprehensions.
    call_names = {node.func.id for node in ast.walk(tree)
                  if isinstance(node, ast.Call) and isinstance(node.func, ast.Name)}
    for node in ast.walk(tree):
        if isinstance(node, ast.Name) and node.id not in call_names:
            names.setdefault(node.id, 1.0)
    names.update({"현재값": 1.0, "current": 1.0})
    try:
        _evaluate_node(tree, names)
    except ZeroDivisionError:
        # A literal/runtime denominator may legitimately be zero only for the dummy validation
        # values. Runtime reports the real error without mutating the target variable.
        pass
    except VariableExpressionError:
        raise
    except (ArithmeticError, TypeError, ValueError, OverflowError):
        # Domain/value issues depend on live numbers; the syntax and allowed-node checks passed.
        pass
    return True
