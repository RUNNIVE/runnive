# SPDX-FileCopyrightText: 2026 ORNel
# SPDX-License-Identifier: GPL-3.0-only
"""매크로 실행 입력 계약 (4.0b).

실행에 필요한 입력은 **매크로 자체**(Script v2의 `input` 문장 → 상태의 `inputs` 목록)에 속한다.
카탈로그의 `input_schema`는 여기서 만드는 파생값이다. 이 모듈은 그 규칙의 단일 공급원이다:

  - 선언 하나가 올바른가(형식·required/default·비밀 기본값 금지·이름 규칙)
  - 선언 전체가 매크로와 부딪히지 않는가(같은 이름 변수의 형식, 엔진·매크로가 채우는 이름)
  - 실행 전에 받은 값이 선언을 만족하는가 - 사람 실행(/api/engine/start)과 AI 실행
    (AgentRuntime.start_run)이 **같은 이 함수**를 부른다
  - 카탈로그 input_schema ↔ 선언 변환(손실 없을 때만)
  - 실행 중 값을 글자 자리·변수 시작값으로 바꾸는 규칙(형식 보존)

엔진·서버·파서 어느 것에도 기대지 않는다(서로 가져다 쓰기만 한다).
"""

from __future__ import annotations

import math
from decimal import Decimal
from typing import Any, Dict, Iterable, List, Optional, Tuple

INPUT_TYPES = ("text", "number", "boolean", "secret")
SECRET_PREFIX = "비밀:"          # macro_core.SECRET_PREFIX와 같다(보관함 참조)
MASK = "●●●●"
MAX_NAME_LENGTH = 64

# 선언 형식 → 카탈로그 형식. 기존 AI 클라이언트가 읽던 이름(`string`)을 그대로 쓴다.
_TO_CATALOG = {"text": "string", "number": "number", "boolean": "boolean", "secret": "secret"}
# 카탈로그 형식 → 선언 형식. 여기 없는 형식(integer·date·path)은 손실 없이 못 옮긴다.
_FROM_CATALOG = {"string": "text", "text": "text", "number": "number", "boolean": "boolean",
                 "secret": "secret"}


class InputDeclarationError(ValueError):
    """선언이 규칙에 어긋난다. 사람이 읽을 문장 하나를 담는다."""


# ---------------------------------------------------------------- 이름·선언 하나
def name_problem(name: Any) -> Optional[str]:
    """입력 이름으로 쓸 수 없으면 그 까닭, 쓸 수 있으면 None."""
    if not isinstance(name, str) or not name.strip():
        return "입력 이름이 비어 있습니다"
    if name != name.strip():
        return f"입력 이름 '{name}'의 앞뒤에 빈칸이 있습니다"
    if len(name) > MAX_NAME_LENGTH:
        return f"입력 이름은 {MAX_NAME_LENGTH}자까지입니다: '{name[:20]}…'"
    if any(ch in name for ch in "{}$"):
        return f"입력 이름 '{name}'에는 {{ }} $를 사용할 수 없습니다"
    if name.startswith(SECRET_PREFIX):
        return (f"입력 이름 '{name}'은 '{SECRET_PREFIX}'로 시작할 수 없습니다 — "
                f"그 형식은 🔐 보안 키 보관함 참조(${{비밀:이름}})입니다")
    return None


def _number(value: Any) -> Optional[float]:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    number = float(value)
    return number if math.isfinite(number) else None


def value_matches(type_name: str, value: Any) -> bool:
    """값 하나가 선언 형식에 맞는가(형식 변환 없이 - 추측해서 바꾸지 않는다)."""
    if type_name in ("text", "secret"):
        return isinstance(value, str)
    if type_name == "number":
        return _number(value) is not None
    if type_name == "boolean":
        return isinstance(value, bool)
    return False


def normalize_declaration(raw: Any) -> Dict[str, Any]:
    """선언 하나를 정해진 모양 `{name, type, required, [default], [note]}`으로. 어긋나면 오류."""
    if not isinstance(raw, dict):
        raise InputDeclarationError("입력 선언은 객체여야 합니다")
    name = raw.get("name")
    problem = name_problem(name)
    if problem:
        raise InputDeclarationError(problem)
    type_name = raw.get("type")
    if type_name not in INPUT_TYPES:
        raise InputDeclarationError(
            f"입력 '{name}'의 type은 text/number/boolean/secret 중 하나여야 합니다: {type_name!r}")
    required = raw.get("required")
    has_default = "default" in raw
    if not isinstance(required, bool):
        raise InputDeclarationError(f"입력 '{name}'의 required는 true 또는 false여야 합니다")
    if required == has_default:
        raise InputDeclarationError(
            f"입력 '{name}'에는 required와 default 중 정확히 하나를 입력하세요"
            + (" (둘 다 있습니다)" if has_default else " (둘 다 없습니다)"))
    out: Dict[str, Any] = {"name": name, "type": type_name, "required": required}
    if has_default:
        if type_name == "secret":
            raise InputDeclarationError(
                f"비밀 입력 '{name}'에는 기본값을 둘 수 없습니다 — 저장해 두고 사용할 값이면 "
                f"${{비밀:이름}}(🔐 보안 키 보관함)을 사용하세요")
        default = raw["default"]
        if not value_matches(type_name, default):
            raise InputDeclarationError(f"입력 '{name}'의 기본값은 {type_name} 형식이어야 합니다")
        out["default"] = float(default) if type_name == "number" else default
    note = raw.get("note")
    if note is not None:
        if not isinstance(note, str):
            raise InputDeclarationError(f"입력 '{name}'의 note는 텍스트여야 합니다")
        if note:
            out["note"] = note
    unknown = sorted(set(raw) - {"name", "type", "required", "default", "note"})
    if unknown:
        raise InputDeclarationError(f"입력 '{name}'에 모르는 항목이 있습니다: {', '.join(unknown)}")
    return out


def normalize_declarations(raw_list: Any) -> List[Dict[str, Any]]:
    """선언 목록 전체. 이름이 겹치면 오류."""
    if raw_list is None:
        return []
    if not isinstance(raw_list, list):
        raise InputDeclarationError("inputs는 선언 목록이어야 합니다")
    out, seen = [], set()
    for raw in raw_list:
        decl = normalize_declaration(raw)
        if decl["name"] in seen:
            raise InputDeclarationError(f"입력 이름이 겹칩니다: '{decl['name']}'")
        seen.add(decl["name"])
        out.append(decl)
    return out


# ---------------------------------------------------------------- 매크로와의 충돌
def conflicts(declarations: Iterable[Dict[str, Any]], *, variables: Dict[str, Any],
              filled_names: Iterable[str] = (), engine_names: Iterable[str] = ()) -> List[Tuple[str, str]]:
    """[(입력 이름, 까닭)]. 같은 이름 변수는 '입력이 시작값'이 되는 계약이라 형식이 맞아야 한다."""
    out = []
    filled, engine = set(filled_names), set(engine_names)
    for decl in declarations:
        name, type_name = decl["name"], decl["type"]
        if name in engine:
            out.append((name, f"입력 '{name}'은 엔진이 실행 중에 추가해 주는 이름이라 입력으로 사용할 수 없습니다"))
            continue
        if name not in variables:
            # 변수로 선언하지 않은 이름에 매크로가 값을 쓰면, 받은 입력이 조용히 덮어써진다.
            # (같은 이름 변수가 선언돼 있으면 '입력 = 시작값, 그 뒤로는 변수'라는 계약이라 괜찮다.)
            if name in filled:
                out.append((name, f"입력 '{name}'은 매크로 실행 중에 자동으로 저장되는 변수 이름입니다 — "
                                  f"받은 값을 시작값으로 수정해 사용하려면 같은 이름의 variable을 선언하세요"))
            continue
        current = variables[name]
        if type_name == "secret":
            out.append((name, f"비밀 입력 '{name}'과 같은 이름의 변수가 있습니다 — 변수는 파일·화면에 "
                              f"저장되는 값이라 비밀 입력을 저장할 수 없습니다"))
        elif type_name == "text" and not isinstance(current, str):
            out.append((name, f"입력 '{name}'(text)과 같은 이름의 변수가 숫자 변수입니다 — 형식을 맞추세요"))
        elif type_name in ("number", "boolean") and isinstance(current, str):
            out.append((name, f"입력 '{name}'({type_name})과 같은 이름의 변수가 텍스트 변수입니다 — 형식을 맞추세요"))
    return out


# ---------------------------------------------------------------- 실행 전 검사
def resolve_run_inputs(declarations: Iterable[Dict[str, Any]], supplied: Optional[Dict[str, Any]],
                       *, mode: str = "live") -> Tuple[Dict[str, Any], List[str], List[Dict[str, str]]]:
    """받은 값을 선언에 맞춰 확정한다. 돌려주는 것: (값, 비밀 입력 이름들, 오류들).

    - 선언에 없는 이름 → unknown_input
    - 값이 없으면 기본값, 기본값도 없으면(required) → missing_input.
      **빈 텍스트·0·false로 대신하지 않는다.** required인 text/secret의 빈 텍스트도 '없음'이다
      (빈 값을 허용하려면 default=""로 선언한다).
    - 형식이 다르면 → invalid_input_type. 추측해서 바꾸지 않는다("10"은 숫자가 아니다).
    - 리허설(mode="rehearsal")에서는 비밀 입력이 없어도 된다 - 실제 입력이 일어나지 않으므로
      AI가 리허설하려고 비밀을 넘길 필요가 없다. 그 자리는 가림표로 채운다.
    오류는 한 번에 모두 모은다(하나 고치고 다시 묻는 왕복을 줄인다)."""
    supplied = dict(supplied or {})
    decls = list(declarations or [])
    by_name = {d["name"]: d for d in decls}
    values: Dict[str, Any] = {}
    secrets: List[str] = []
    errors: List[Dict[str, str]] = []
    for name in sorted(set(supplied) - set(by_name)):
        errors.append({"code": "unknown_input", "name": str(name),
                       "message": f"이 매크로에 선언되지 않은 입력입니다: {name}"})
    for decl in decls:
        name, type_name = decl["name"], decl["type"]
        if type_name == "secret":
            secrets.append(name)
        present = name in supplied and supplied[name] is not None
        if present and type_name in ("text", "secret") and decl.get("required") \
                and isinstance(supplied[name], str) and supplied[name] == "":
            present = False
        if present:
            value = supplied[name]
            if not value_matches(type_name, value):
                errors.append({"code": "invalid_input_type", "name": name,
                               "message": f"입력 '{name}'은(는) {type_name} 형식이어야 합니다"})
                continue
            values[name] = float(value) if type_name == "number" else value
        elif "default" in decl:
            values[name] = decl["default"]
        elif type_name == "secret" and mode == "rehearsal":
            values[name] = MASK
        else:
            errors.append({"code": "missing_input", "name": name,
                           "message": f"필수 입력이 없습니다: {name}"})
    return values, secrets, errors


# ---------------------------------------------------------------- 카탈로그 ↔ 선언
def declarations_to_schema(declarations: Iterable[Dict[str, Any]]) -> Dict[str, Dict[str, Any]]:
    """선언 → 카탈로그 input_schema(파생값). 기존 AI 클라이언트가 읽던 모양을 **그대로** 지킨다
    (칸을 더하지 않는다 - 옛 클라이언트·시험이 모양 그대로 견준다)."""
    schema = {}
    for decl in declarations:
        rule: Dict[str, Any] = {"type": _TO_CATALOG[decl["type"]], "required": bool(decl["required"])}
        if "default" in decl:
            rule["default"] = decl["default"]
        if decl.get("note"):
            rule["description"] = decl["note"]
        schema[decl["name"]] = rule
    return schema


def schema_to_declarations(schema: Any) -> Tuple[Optional[List[Dict[str, Any]]], Optional[str]]:
    """카탈로그 input_schema → 선언. **손실 없이 옮길 수 있을 때만** 목록을, 아니면 (None, 까닭).

    integer·date·path 형식과 enum은 선언 문법에 아직 없어 옮기지 않는다 - 그런 매크로는
    지금처럼 카탈로그만으로 계속 동작한다."""
    if not isinstance(schema, dict) or not schema:
        return None, None
    out = []
    for name, raw in schema.items():
        rule = {"type": raw} if isinstance(raw, str) else dict(raw or {})
        type_name = _FROM_CATALOG.get(rule.get("type", "string"))
        if type_name is None:
            return None, f"입력 '{name}'의 형식 {rule.get('type')}은(는) 선언 문법에 아직 없습니다"
        if rule.get("enum"):
            return None, f"입력 '{name}'의 허용값 목록(enum)은 선언 문법에 아직 없습니다"
        decl: Dict[str, Any] = {"name": name, "type": type_name}
        if "default" in rule:
            decl["required"] = False
            decl["default"] = rule["default"]
        elif rule.get("required", False):
            decl["required"] = True
        else:
            return None, f"입력 '{name}'은 필수가 아닌데 기본값이 없습니다"
        if rule.get("description"):
            decl["note"] = str(rule["description"])
        try:
            out.append(normalize_declaration(decl))
        except InputDeclarationError as exc:
            return None, str(exc)
    return out, None


# ---------------------------------------------------------------- 실행 중 값의 표기
SIGNIFICANT_DIGITS = 12


def format_number(value: float) -> str:
    """숫자를 사람이 적었을 법한 모양으로(3.0 → "3"). macro_core.format_variable_value도 이것을 쓴다.

    1e-05나 1.23e+12 같은 표기는 쓰지 않는다 - 금액·비율 칸에 그대로 입력되면 받는 쪽이 거절한다."""
    if not math.isfinite(value):
        return repr(value)
    if float(value).is_integer():
        return str(int(value))
    text = f"{value:.{SIGNIFICANT_DIGITS}g}"
    if "e+" in text:                # 12자리로는 정수 자리도 모자란다 - 줄이지 않는다
        text = repr(float(value))
    return format(Decimal(text), "f")


def value_text(value: Any) -> str:
    """형식 있는 값을 글자 자리에 넣을 때. 불리언은 true/false."""
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, (int, float)):
        return format_number(float(value))
    if value is None:
        return ""
    return str(value)


def expression_value(value: Any) -> Any:
    """수식에 넣을 때. 숫자는 그대로, 불리언은 1/0, 글자는 글자(글자 변수와 같은 규칙)."""
    if isinstance(value, bool):
        return 1.0 if value else 0.0
    if isinstance(value, (int, float)):
        return float(value)
    return value


def seed_value(type_name: str, value: Any) -> Any:
    """같은 이름 변수의 시작값. 엔진 변수는 숫자·글자뿐이라 불리언은 1/0이 된다."""
    if type_name == "number":
        return float(value)
    if type_name == "boolean":
        return 1.0 if value else 0.0
    return str(value)
