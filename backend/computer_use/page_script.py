# SPDX-FileCopyrightText: 2026 ORNel
# SPDX-License-Identifier: GPL-3.0-only
"""AI가 페이지 안에서 돌린 코드(javascript_tool·preview_eval·Antigravity webview_browser)가 읽기만 했는지.

읽기만 했으면 재생할 필요가 없다. **틀리면 조용히 빠지는 것**이라 거꾸로 짠다: 아는 읽기 호출과 지역 변수 선언만
있을 때만 '읽기만'이다. 모르는 함수 하나, 속성에 값 넣기 하나라도 있으면 바꿨을 수 있다고 본다.
(추측으로 넣은 규칙이다. 2026-12-15 이 PC의 Claude 기록 javascript_tool 호출로 재 봤다.)
"""

from __future__ import annotations

import re
from typing import Any

# 부르기만 해서는 페이지·저장소·서버를 바꾸지 않는 이름. 문자열의 replace·배열의 push처럼 지역 값만 바꾸는 것도 넣는다.
_READ_CALLS = frozenset("""
querySelector querySelectorAll getElementById getElementsByClassName getElementsByTagName getElementsByName
getComputedStyle getBoundingClientRect getClientRects closest matches contains getAttribute hasAttribute
getAttributeNames getPropertyValue elementFromPoint elementsFromPoint item namedItem
map filter find findIndex findLast some every forEach reduce flat flatMap slice concat join split trim trimStart
trimEnd toLowerCase toUpperCase includes startsWith endsWith indexOf lastIndexOf replace replaceAll match matchAll
search test exec substring substr padStart padEnd repeat at charAt charCodeAt codePointAt localeCompare normalize
push pop shift unshift sort reverse keys values entries has get from isArray of fromEntries assign_never
stringify parse toFixed toString toISOString toLocaleString toLocaleDateString toLocaleTimeString valueOf getTime
round floor ceil max min abs sqrt pow trunc sign random now
Number String Boolean Array Object Math JSON Date Set Map RegExp parseInt parseFloat isNaN isFinite Symbol
log info warn error table dir
getItem key
setTimeout Promise resolve then
checkVisibility getAnimations
""".split())

# 앞에 점이 없는 이름 중 문장 구조인 것.
_KEYWORDS = frozenset("if for while switch catch return typeof new await async function of in do else void".split())

# 이름만 보고 바꾼다고 볼 것(목록에 없으니 어차피 막히지만, 이유를 분명히 하려고 둔다).
_WRITES = re.compile(r"\b(location|history|document\.cookie|localStorage\.(setItem|removeItem|clear)|sessionStorage|"
                     r"indexedDB|navigator\.clipboard|window\.open|document\.write|execCommand)\b")

_STRING = re.compile(r"'(?:\\.|[^'\\\n])*'|\"(?:\\.|[^\"\\\n])*\"", re.S)
_TEMPLATE = re.compile(r"`(?:\\.|[^`\\])*`", re.S)
_COMMENT = re.compile(r"//[^\n]*|/\*.*?\*/", re.S)
_CALL = re.compile(r"(\.?)\s*((?:[^\W\d]|\$)[\w$]*)\s*(?:\?\.)?\(")
_ASSIGN = re.compile(r"(?<![=!<>+\-*/%&|^?])([+\-*/%&|^]|\?\?|\|\||&&)?=(?![=>])")
_DECLARE = re.compile(r"\b(const|let|var)\s+[^;=]*$")
_STEP = re.compile(r"(\+\+|--)")


def _strip(code: str) -> str:
    # 틀 글자(`…${…}…`) 안의 ${} 부분은 코드다 - 틀 글자가 있으면 판단하지 않는다(보수적으로).
    code = _COMMENT.sub(" ", _STRING.sub('""', code))
    return code


def reads_only(code: Any) -> bool:
    """페이지 코드가 확실히 읽기만 하면 True. 모르면 False."""
    if not isinstance(code, str) or not code.strip() or len(code) > 20_000:
        return False
    if "`" in code and "${" in code:
        return False
    body = _strip(_TEMPLATE.sub('""', code))
    if _WRITES.search(body) or re.search(r"\bfetch\s*\(|XMLHttpRequest|\bimport\s*\(|\beval\s*\(|\bFunction\s*\(", body):
        return False
    # 이름이 안 보이는 부르기(el["click"]()·el[k]()·(el.click)())와 지우기(delete localStorage.x)는 무엇인지 알 수 없다.
    if re.search(r"\]\s*(?:\?\.\s*)?\(|[\w$]\s*\)\s*(?:\?\.\s*)?\(\s*\)|\bdelete\b", body):
        return False
    for dot, name in _CALL.findall(body):
        if name in _KEYWORDS:
            continue
        if name not in _READ_CALLS:
            # 이 코드 안에서 만든 지역 함수(const f = (…) => …, function f(…))는 그 안의 호출로 판단된다.
            if not dot and re.search(rf"\b(function\s+{re.escape(name)}\b|(const|let|var)\s+{re.escape(name)}\s*=)", body):
                continue
            return False
    for m in _ASSIGN.finditer(body):
        start = body.rfind(";", 0, m.start()) + 1
        start = max(start, body.rfind("\n", 0, m.start()) + 1, body.rfind("{", 0, m.start()) + 1,
                    body.rfind("(", 0, m.start()) + 1)
        left = body[start:m.start()]
        if m.group(1) is None and _DECLARE.search(left):
            continue
        # 매개변수 기본값 (a = 1) => … 나 for (let i = 0 …)은 위 검사에서 '(' 다음 선언으로 걸린다.
        target = left.strip()
        if re.fullmatch(r"(?:[^\W\d]|\$)[\w$]*", target) and re.search(rf"\b(let|var)\s+{re.escape(target)}\b", body):
            continue        # 이 코드 안에서 선언한 지역 변수에 다시 넣기
        return False
    for m in _STEP.finditer(body):
        before = re.search(r"([\w$.\[\]'\"]+)\s*$", body[:m.start()])
        after = re.match(r"\s*([\w$.\[\]'\"]+)", body[m.end():])
        target = (before.group(1) if before else "") or (after.group(1) if after else "")
        # 이 코드 안에서 선언한 지역 변수(let i·var n)의 ++/--만 읽기로 본다. 속성(obj.count++)·바깥 변수는 바꾸는 것이다.
        if not re.fullmatch(r"(?:[^\W\d]|\$)[\w$]*", target) or not re.search(rf"\b(let|var)\s+{re.escape(target)}\b", body):
            return False
    return True
