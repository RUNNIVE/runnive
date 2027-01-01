# SPDX-FileCopyrightText: 2026 ORNel
# SPDX-License-Identifier: GPL-3.0-only
"""AI 판단 단계 계약 (4.0c).

AI 판단 조건(`cond_type == "agent"`)이 **누구에게 묻고**(판단 실행기), **어떤 형식의 답을 받고**
(출력 형식), **답을 어떻게 검사해 어디에 담는지**(결과·저장)의 규칙을 한 곳에 둔다.
엔진·서버(사람 판단 창구)·AI 실행(MCP submit_decision)·Script v2가 모두 이 모듈을 쓴다.

  - 판단 실행기: 단계에 적힌 순서대로, **지금 연결된** 실행기에게 차례로 묻는다. 앞 실행기가 답을 못 하면
    (판단 못 함·실행기 오류·형식 틀림, 연결된 AI는 정해진 시간 안에 답이 없을 때) 목록의 다음 실행기에게
    묻는다. 목록에 없는 실행기로는 몰래 넘어가지 않는다. 실행을 누가 시작했는지는 보지 않는다.
  - 출력 형식: boolean / number / text / choice. 옛 이진 판단은 boolean의 특수한 경우다.
  - 결과: JudgmentResult 하나(`decided`일 때만 값이 있다). 판단 못 함·실행기 없음·형식 틀림·
    시간 초과·제공자 오류는 '아니오'가 아니라 실패다.

엔진·서버·파서 어느 것에도 기대지 않는다(workflow_inputs의 값 규칙만 가져다 쓴다).
"""

from __future__ import annotations

import math
from typing import Any, Dict, List, Optional, Tuple

import workflow_inputs

OUTPUT_TYPES = ("boolean", "number", "text", "choice")
# claude_cli·codex_cli: 창 없이 터미널 AI에게 화면을 보내 묻는다(backend/headless_judge.py). ⚙️ 설정에서 켜고
# 판단 단계에 이름을 **직접 적어야만** 쓴다 - 기본 목록에 넣지 않는다(화면이 AI 회사로 나가기 때문).
# local_ai: 이 PC 안에서 도는 AI(Ollama 방식 주소)에게 묻는다. 화면이 PC 밖으로 나가지 않는다 - 그래도 켜야 쓰고
# 판단 단계에 직접 적어야 쓴다(모델마다 판단 품질이 다르다).
EXECUTORS = ("connected_agent", "human", "claude_cli", "codex_cli", "local_ai")
# 옛 파일(실행기를 적지 않은 판단)의 뜻: 연결된 AI가 있으면 AI에게, 없으면 앱에서 사람에게.
DEFAULT_EXECUTORS = ("connected_agent", "human")
EXECUTOR_LABELS = {"connected_agent": "연결된 AI", "human": "사용자(앱 질문 창)",
                   "claude_cli": "Claude Code(창 없이)", "codex_cli": "Codex(창 없이)",
                   "local_ai": "PC 안 AI"}
DEFAULT_CHOICES = ("예", "아니오")
DEFAULT_PROMPT = "이 조건이 충족되었습니까?"
TEXT_MAX_LENGTH = 500
MAX_OPTIONS = 50

# 판단 결과 상태. decided만 값이 있다.
STATUSES = ("decided", "unavailable", "cannot_decide", "invalid", "timeout", "provider_error")
STATUS_LABELS = {
    "unavailable": "판단 실행기를 사용할 수 없음",
    "cannot_decide": "판단하지 못함",
    "invalid": "판단 결과 형식이 맞지 않음",
    "timeout": "판단 제한 시간 초과",
    "provider_error": "판단 실행기 오류",
}


class JudgmentSpecError(ValueError):
    """판단 단계 설정이 규칙에 어긋난다. 사람이 읽을 문장 하나를 담는다."""


def _finite(value: Any) -> Optional[float]:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    number = float(value)
    return number if math.isfinite(number) else None


# ---------------------------------------------------------------- 설정(조건 → 판단 명세)
def output_of(cond: Dict[str, Any]) -> Dict[str, Any]:
    """조건에 저장된 출력 설정. 없으면 옛 이진 판단(`{"type": "boolean"}`)."""
    raw = cond.get("agent_output")
    return dict(raw) if isinstance(raw, dict) and raw.get("type") else {"type": "boolean"}


def executors_of(cond: Dict[str, Any]) -> List[str]:
    raw = cond.get("agent_executors")
    if isinstance(raw, (list, tuple)) and raw:
        return [str(x) for x in raw]
    return list(DEFAULT_EXECUTORS)


def photo_label(payload: Dict[str, Any]) -> str:
    """📤 밖으로 보낸 기록에 적을 사진 종류. 창만 찍었는데 '모든 모니터'로 적히면 기록이 거짓이 된다."""
    if payload.get("capture_window"):
        return "창 하나"
    return "영역" if payload.get("capture_region") else "모든 모니터"


def photo_target(payload: Dict[str, Any]) -> Any:
    """판단 사진을 어디서 찍나. 판단 단계가 창을 정했으면 그 창, 아니면 예전처럼 영역(또는 전체 화면 = None)."""
    window = payload.get("capture_window")
    region = payload.get("capture_region")
    return {"window": window, "region": region} if window else region


def choices_of(cond: Dict[str, Any]) -> List[str]:
    """boolean 판단의 두 답 표시(첫째=참). 다른 형식에는 쓰지 않는다."""
    raw = list(cond.get("agent_choices") or DEFAULT_CHOICES)
    return [str(x) for x in raw[:2]] if len(raw) >= 2 else list(DEFAULT_CHOICES)


def normalize_output(raw: Any) -> Dict[str, Any]:
    """출력 설정 하나를 정해진 모양으로. 어긋나면 JudgmentSpecError.

    boolean: {type, [into]}       number: {type, into, [min], [max]}
    text: {type, into, [max_length]}   choice: {type, into, options[2..50]}
    number/text/choice는 결과를 담을 변수(into)가 꼭 있어야 한다 - 담지 않을 값이면 물을 까닭이 없다."""
    if raw is None:
        return {"type": "boolean"}
    if not isinstance(raw, dict):
        raise JudgmentSpecError("AI 판단의 출력 설정은 객체여야 합니다")
    kind = raw.get("type", "boolean")
    if kind not in OUTPUT_TYPES:
        raise JudgmentSpecError(f"AI 판단의 출력 형식은 {', '.join(OUTPUT_TYPES)} 중 하나여야 합니다: {kind!r}")
    allowed = {"boolean": {"type", "into"}, "number": {"type", "into", "min", "max"},
               "text": {"type", "into", "max_length"}, "choice": {"type", "into", "options"}}[kind]
    extra = sorted(set(raw) - allowed)
    if extra:
        raise JudgmentSpecError(f"{kind} 판단에는 사용할 수 없는 설정입니다: {', '.join(extra)}")
    out: Dict[str, Any] = {"type": kind}
    into = raw.get("into")
    if into is not None and into != "":
        if not isinstance(into, str) or not into.strip() or into != into.strip() or any(c in into for c in "{}$"):
            raise JudgmentSpecError(f"결과를 저장할 변수 이름이 올바르지 않습니다: {into!r}")
        out["into"] = into
    elif kind != "boolean":
        raise JudgmentSpecError(f"{kind} 판단에는 결과를 저장할 변수(into)가 필요합니다")
    if kind == "number":
        for key in ("min", "max"):
            if raw.get(key) is not None:
                value = _finite(raw[key])
                if value is None:
                    raise JudgmentSpecError(f"숫자 판단의 {key}는 유한한 숫자여야 합니다")
                out[key] = value
        if "min" in out and "max" in out and out["min"] > out["max"]:
            raise JudgmentSpecError("숫자 판단의 min이 max보다 큽니다")
    if kind == "text" and raw.get("max_length") is not None:
        length = raw["max_length"]
        if isinstance(length, bool) or not isinstance(length, int) or not 1 <= length <= TEXT_MAX_LENGTH:
            raise JudgmentSpecError(f"텍스트 판단의 max_length는 1~{TEXT_MAX_LENGTH} 사이 정수여야 합니다")
        out["max_length"] = length
    if kind == "choice":
        options = raw.get("options")
        if not isinstance(options, (list, tuple)) or not 2 <= len(options) <= MAX_OPTIONS:
            raise JudgmentSpecError(f"선택 판단에는 후보가 2~{MAX_OPTIONS}개 필요합니다")
        if any(not isinstance(o, str) or not o.strip() for o in options):
            raise JudgmentSpecError("선택 판단의 후보는 비어 있지 않은 텍스트여야 합니다")
        if len(set(options)) != len(options):
            raise JudgmentSpecError("선택 판단의 후보에 같은 값이 두 번 있습니다")
        out["options"] = list(options)
    return out


def normalize_executors(raw: Any) -> List[str]:
    if raw is None:
        return list(DEFAULT_EXECUTORS)
    if not isinstance(raw, (list, tuple)) or not raw:
        raise JudgmentSpecError("판단 실행기는 하나 이상의 목록이어야 합니다")
    names = [str(x) for x in raw]
    unknown = [n for n in names if n not in EXECUTORS]
    if unknown:
        raise JudgmentSpecError(f"알 수 없는 판단 실행기입니다: {', '.join(unknown)} (사용할 수 있는 값: {', '.join(EXECUTORS)})")
    if len(set(names)) != len(names):
        raise JudgmentSpecError("판단 실행기 목록에 같은 실행기가 두 번 있습니다")
    return names


def store_problem(output: Dict[str, Any], variables: Dict[str, Any]) -> Optional[str]:
    """결과를 담을 변수가 매크로에 있고 형식이 맞는가. 엔진 변수는 숫자·글자뿐이다(4.0b 규칙):
    number·boolean(1/0) → 숫자 변수, text·choice → 글자 변수."""
    name = output.get("into")
    if not name:
        return None
    if name not in variables:
        return f"결과를 저장할 변수 '{name}'이(가) 매크로에 없습니다"
    current = variables[name]
    wants_text = output["type"] in ("text", "choice")
    if wants_text and not isinstance(current, str):
        return f"{output['type']} 판단의 결과는 텍스트 변수에 저장해야 합니다: '{name}'은(는) 숫자 변수입니다"
    if not wants_text and isinstance(current, str):
        return f"{output['type']} 판단의 결과는 숫자 변수에 저장해야 합니다: '{name}'은(는) 텍스트 변수입니다"
    return None


def public_output(output: Dict[str, Any], *, options: Optional[List[str]] = None) -> Dict[str, Any]:
    """판단 실행기에게 보여 줄 출력 계약(펼친 선택 후보 포함)."""
    out = {k: v for k, v in output.items() if k != "into"}
    if options is not None:
        out["options"] = list(options)
    return out


# ---------------------------------------------------------------- 답 검사(형식 변환 없이)
def validate_answer(output: Dict[str, Any], value: Any) -> Tuple[Any, Optional[str]]:
    """(정규화한 값, None) 또는 (None, 문제). **추측해서 바꾸지 않는다** - 4.0b 입력 규칙과 같다:
    숫자 판단에 글자 "12"가 오면 거절한다. choice는 후보 목록과 정확히 같은 값만 받는다."""
    kind = output.get("type", "boolean")
    if kind == "boolean":
        if not isinstance(value, bool):
            return None, "참/거짓(boolean) 답이 필요합니다"
        return value, None
    if kind == "number":
        number = _finite(value)
        if number is None:
            return None, "유한한 숫자 답이 필요합니다(텍스트로 입력한 숫자는 받지 않습니다)"
        if "min" in output and number < output["min"]:
            return None, f"답 {workflow_inputs.format_number(number)}이(가) 최솟값 {workflow_inputs.format_number(output['min'])}보다 작습니다"
        if "max" in output and number > output["max"]:
            return None, f"답 {workflow_inputs.format_number(number)}이(가) 최댓값 {workflow_inputs.format_number(output['max'])}보다 큽니다"
        return number, None
    if kind == "text":
        if not isinstance(value, str) or not value.strip():
            return None, "비어 있지 않은 텍스트 답이 필요합니다"
        limit = output.get("max_length", TEXT_MAX_LENGTH)
        if len(value) > limit:
            return None, f"텍스트 답이 {limit}자를 넘습니다"
        if "${" in value:
            # 답이 변수에 들어간 뒤 다른 단계에서 `${...}`로 다시 펼쳐지면(특히 `${비밀:...}`)
            # AI가 고른 글자가 자격증명을 꺼내는 길이 된다. 그런 답은 받지 않는다.
            return None, "텍스트 답에는 ${ 를 사용할 수 없습니다"
        return value, None
    if kind == "choice":
        options = output.get("options") or []
        if not isinstance(value, str) or value not in options:
            return None, "후보 목록에 없는 답입니다(가장 비슷한 후보를 대신 선택하지 않습니다)"
        return value, None
    return None, f"알 수 없는 출력 형식입니다: {kind}"


def stored_value(output: Dict[str, Any], value: Any) -> Any:
    """변수에 넣을 모양. 4.0b seed_value와 같은 규칙(불리언은 1/0, 숫자는 실수, 글자는 글자)."""
    kind = output.get("type", "boolean")
    return workflow_inputs.seed_value({"choice": "text"}.get(kind, kind), value)


def answer_label(output: Dict[str, Any], value: Any, choices: Optional[List[str]] = None) -> str:
    """사람이 읽는 답 표기 - 상태줄·실행 기록·앱 창이 같은 글자를 쓴다."""
    if output.get("type", "boolean") == "boolean":
        labels = choices or list(DEFAULT_CHOICES)
        return labels[0] if value else labels[1]
    return workflow_inputs.value_text(value)


# ---------------------------------------------------------------- 결과
def result(status: str, *, value: Any = None, executor: Optional[str] = None,
           message: str = "", problem: str = "") -> Dict[str, Any]:
    """판단 결과 하나(JudgmentResult). status가 decided일 때만 value가 뜻이 있다."""
    if status not in STATUSES:
        raise ValueError(status)
    return {"status": status, "value": value if status == "decided" else None,
            "executor": executor, "message": str(message or ""), "problem": str(problem or "")}


def failure_text(res: Dict[str, Any], prompt: str) -> str:
    label = STATUS_LABELS.get(res["status"], res["status"])
    tail = f" - {res['problem']}" if res.get("problem") else ""
    return f"AI 판단 '{prompt}': {label}{tail}"
