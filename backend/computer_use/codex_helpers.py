# SPDX-FileCopyrightText: 2026 ORNel
# SPDX-License-Identifier: GPL-3.0-only
"""Codex가 스스로 만든 줄임 함수를 풀어, 실제로 부른 화면 조작이 코드에 드러나게 한다(2026-12-24).

GPT-6.3 Astra(Codex 0.179)는 조작을 직접 부르지 않고 한 번 만들어 둔 함수로 부른다(실측):
    globalThis.hitCalc = async key => {…; await sky.press_key({window: win, key}); …}
    await hitCalc('8')                 ← 다음 셀. sky가 보이지 않아 통째로 놓쳤다
    globalThis.act = async (method, args) => {…; await sky[method]({window: s.window, ...args}); …}
그래서 계산기 키 8번 중 1번, 양식 입력은 0번만 가져오면서 아무 경고도 하지 않았다.

글자 그대로 바꿔 끼운다: 부른 자리에 함수 몸통을 넣고 매개변수를 넘긴 글자로 바꾼다. JS를 실행하지 않는다.
**짐작하지 않는다.** 몇 번 도는지 모르는 반복, 참인지 모르는 갈림길, 되부름은 UNSURE로 감싸거나 UNREAD를 넣는다 -
읽는 쪽(codex_js)이 '해석하지 못한 동작'으로 만들어 검토 화면에서 '변환 불가'가 된다. 조용히 빠지는 것보다 낫다.
"""

from __future__ import annotations

import re
from typing import Callable, Dict, List, Optional, Tuple

UNSURE_OPEN, UNSURE_CLOSE = "\ue000", "\ue001"      # 이 사이의 조작은 했는지·몇 번 했는지 모른다
UNREAD = ";sky.helper();"                            # 풀지 못한 줄임 함수 부름
MAX_DEPTH = 10
MAX_OUTPUT = 400_000
MAX_TURNS = 200

_NAME = r"[A-Za-z_$][\w$]*"
_IDENT = re.compile(_NAME)
_PATH = re.compile(rf"(?<![\w$.]){_NAME}(?:\s*\.\s*{_NAME})*")
_EACH_NAMES = r"(?:forEach|map|flatMap|reduce|some|every|filter|find)"
_EACH = re.compile(rf"\.\s*{_EACH_NAMES}\s*\(")
_EACH_PATH = re.compile(rf"\.\s*{_EACH_NAMES}$")
_TOKEN = re.compile(rf"(?P<path>{_PATH.pattern})|(?P<each>{_EACH.pattern})")
_GLOBAL = re.compile(r"^(?:globalThis|window|self)\.")
_ASSIGN = re.compile(r"\s*=(?![=>])\s*")
_CALL = re.compile(r"\s*(?:\?\.\s*)?\(")
_COMPUTED = re.compile(rf"(?<![\w$.])({_NAME})\s*\[")
_KEYWORDS = frozenset("if for while do switch try catch finally else return await async function const let var new typeof "
                      "throw case break continue in of void delete yield class".split())
_LITERAL = re.compile(r"""^(?:-?\d+(?:\.\d+)?|true|false|null|undefined|'(?:[^'\\]|\\.)*'|"(?:[^"\\]|\\.)*"|`(?:[^`\\$]|\\.)*`)$""", re.S)


def _js():
    from . import codex_js              # codex_js가 이 모듈을 부른다 - 서로 부르는 고리를 늦게 푼다
    return codex_js


def _skip(b: str, i: int) -> int:
    while i < len(b) and b[i] in " \t\r\n":
        i += 1
    return i


def _expression_end(b: str, i: int) -> int:
    """값 하나의 끝. 쉼표·세미콜론·닫는 괄호, 또는 이어지지 않는 줄 바꿈."""
    start = i
    while i < len(b):
        ch = b[i]
        if ch in "([{":
            i = _js()._close_paren(b, i)
            continue
        if ch in ",;)]}":
            return i
        if ch == "\n" and b[start:i].strip():
            nxt = _skip(b, i)
            if (nxt >= len(b) or b[nxt] not in ".?:+-*/&|=,<>") and b[start:i].rstrip()[-1] not in "=>+-*/&|?:,(":
                return i
        i += 1
    return i


def _statement_end(b: str, i: int) -> int:
    """문장 하나의 끝(블록이면 닫는 중괄호 뒤)."""
    i = _skip(b, i)
    if i >= len(b):
        return i
    if b[i] == "{":
        return _js()._close_paren(b, i)
    m = _IDENT.match(b, i)
    word = m.group(0) if m else ""
    if word in ("if", "for", "while"):
        p = b.find("(", m.end())
        end = _statement_end(b, _js()._close_paren(b, p)) if p >= 0 else len(b)
        nxt = _skip(b, end)
        if word == "if" and re.match(r"else\b", b[nxt:nxt + 5]):
            end = _statement_end(b, nxt + 4)
        return end
    while True:
        i = _expression_end(b, i)
        if i < len(b) and b[i] == ",":
            i += 1
            continue
        return i + 1 if i < len(b) and b[i] == ";" else i


def _inner(text: str) -> str:
    text = text.strip()
    return text[1:-1] if text[:1] == "{" and text[-1:] == "}" else text


def properties(text: str) -> Optional[Dict[str, str]]:
    """객체 글자 → {이름: 값 글자}. 펼치기(...{…})는 합치고 뒤엣것이 이긴다. 모르는 펼치기는 '...' 칸으로 남긴다."""
    text = text.strip()
    if not (text.startswith("{") and text.endswith("}")):
        return None
    out: Dict[str, str] = {}
    for part in _js().split_top(text[1:-1]):
        part = part.strip()
        if not part:
            continue
        if part.startswith("..."):
            more = properties(part[3:])
            if more is None:
                out["..."] = part[3:].strip()
            else:
                for key, value in more.items():
                    out.pop(key, None)
                    out[key] = value
            continue
        m = re.match(rf"""\s*(?:({_NAME})|'([^']*)'|"([^"]*)"|(\d+))\s*:""", part)
        if m:
            key = next(g for g in m.groups() if g is not None)
            out.pop(key, None)
            out[key] = part[m.end():].strip()
        elif _IDENT.fullmatch(part):
            out.pop(part, None)
            out[part] = part
    return out


def plain_members(code: str, last: bool = False) -> str:
    """sky['press_key'](…) → sky.press_key(…). last: 이름을 끝내 모르는 sky[m](…)을 풀지 못한 부름으로 바꾼다."""
    js = _js()
    b = js.blank(code)
    out, i = [], 0
    for m in _COMPUTED.finditer(b):
        if m.start() < i or m.group(1) in _KEYWORDS:
            continue
        close = js._close_paren(b, m.end() - 1)
        word = re.fullmatch(rf"""(['"`])({_NAME})\1""", code[m.end():close - 1].strip())
        if word:
            out.append(code[i:m.start()] + f"{m.group(1)}.{word.group(2)}")
        elif last and m.group(1) in js.CU_GLOBALS and re.match(r"\s*(?:\?\.\s*)?\(", b[close:]):
            out.append(code[i:m.start()] + f"{m.group(1)}.helper")
        else:
            continue
        i = close
    return "".join(out) + code[i:]


def spread_objects(code: str) -> str:
    """{...p, x: 1}의 p가 같은 글에서 글자 그대로의 객체로 정해졌으면 그 글자를 넣는다(p={window,screenshotId:…}).
    나중에 고친 객체(p.x = …)와 어디서 왔는지 모르는 것은 그대로 둔다 - 읽는 쪽이 풀지 못한 조작으로 본다."""
    js = _js()
    for _ in range(4):
        b = js.blank(code)
        out, i = [], 0
        for m in re.finditer(rf"\.\.\.\s*({_NAME})(?![\w$.\[(])", b):
            name = re.escape(m.group(1))
            made = None
            for made in re.finditer(rf"(?<![\w$.]){name}\s*=(?![=>])\s*", b[:m.start()]):
                pass
            if not made or b[made.end():made.end() + 1] != "{" \
                    or re.search(rf"(?<![\w$.]){name}\s*(?:\.\s*{_NAME}|\[[^\]]*\])\s*=(?!=)", b[made.end():m.start()]):
                continue
            end = js._close_paren(b, made.end())
            if end > m.start():
                continue
            out.append(code[i:m.start(1)] + code[made.end():end])
            i = m.end()
        if not out:
            return code
        code = "".join(out) + code[i:]
        if len(code) > MAX_OUTPUT:
            break
    return code


class Expander:
    """세션 하나의 줄임 함수를 기억하고(bodies - 메모리에만) 셀을 풀어 쓴 글로 바꾼다.

    summaries: {함수 이름: ["sky.press_key", …]} - 몸통을 갖고 있지 않은 4.1 발견이 커서에 저장하는 것. 동작 종류뿐이고
    글자 값은 없다. acts(글): 그 글에 화면을 바꾸는 호출이 있나 / summarize(글): 그 글의 동작 종류 목록."""

    def __init__(self, summaries: Dict[str, List[str]], acts: Callable[[str], bool], summarize: Callable[[str], List[str]]):
        self.bodies: Dict[str, Tuple[str, str]] = {}
        self.summaries = summaries
        self.acts = acts
        self.summarize = summarize
        self.arrays: Dict[str, str] = {}
        self._made = 0
        self._size = 0

    # ------------------------------------------------------------ 입구
    def expand(self, code: str) -> str:
        self.arrays, self._size = {}, 0
        known = self.bodies or self.summaries
        if not known and not re.search(r"=>|\b(?:function|class|for|while|do)\b|\)\s*\{", code):
            return code
        try:
            return self._run(code, (), False)
        finally:
            for known in (self.bodies, self.summaries):
                for name in [n for n in known if n.startswith("__fn")]:
                    del known[name]

    # ------------------------------------------------------------ 한 덩이
    def _run(self, code: str, stack: Tuple[str, ...], helper: bool) -> str:
        js = _js()
        code = plain_members(code)
        b = js.blank(code)
        out: List[str] = []
        i = 0

        def upto(end):
            out.append(code[i:end])

        while True:
            m = _TOKEN.search(b, i)
            if not m:
                upto(len(code))
                break
            s, e = m.start(), m.end()
            call = _CALL.match(b, e)
            if m.group("each") or (call and _EACH_PATH.search(m.group())):
                # 배열 메서드에 준 함수: 몇 번 도는지 모른다(글자 그대로의 배열이어도 순서·대기가 달라 짐작하지 않는다).
                e = e if m.group("each") else call.end()
                close = js._close_paren(b, e - 1)
                upto(e)
                inside = code[e:close - 1]
                handed = [self._known(_GLOBAL.sub("", x.strip())) for x in js.split_top(inside)]
                if any(n and self._name_acts(n) for n in handed):       # keys.forEach(hit) - 함수째 넘겼다
                    inside = "0" + UNREAD
                out.append(UNSURE_OPEN + self._run(inside, stack, helper) + UNSURE_CLOSE)
                i = close - 1
                continue
            path = re.sub(r"\s+", "", m.group("path"))
            first = path.split(".", 1)[0]
            if first in _KEYWORDS:
                e = s + len(first)
                done = self._keyword(code, b, s, e, first, stack, helper)
                if done is None:
                    upto(e)
                    i = e
                else:
                    upto(s)
                    out.append(done[0])
                    i = done[1]
                continue
            name = _GLOBAL.sub("", path)
            assign = _ASSIGN.match(b, e)
            if assign:
                end = self._assignment(code, b, name, assign.end())
                if end is not None:
                    upto(s)
                    out.append("0")
                    i = end
                    continue
            if helper and call and s and branch_before(b, s):
                end = max(_expression_end(b, s), e)
                upto(s)
                out.append(UNSURE_OPEN + self._run(code[s:end], stack, helper) + UNSURE_CLOSE)
                i = end
                continue
            name = self._known(name) or name
            if call and self._known(name):
                close = js._close_paren(b, call.end() - 1)
                upto(s)
                out.append(self._call(name, code[call.end():close - 1], stack, helper))
                i = close
                continue
            if not call and not assign and self._known(name):
                before, after = b[:s].rstrip()[-1:], b[e:].lstrip()[:1]
                if before and before in "(," and after and after in ",)" and self._name_acts(name):
                    out.append(code[i:s] + "0" + UNREAD)    # keys.forEach(hit)처럼 함수째 넘겼다 - 몇 번 불렸는지 모른다
                    i = e
                    continue
            upto(e)
            i = e
        text = "".join(out)
        self._size += len(text)
        return text

    # ------------------------------------------------------------ 만들기
    def _function(self, code: str, b: str, i: int) -> Optional[Tuple[str, str, int]]:
        """i에서 시작하는 함수 값 → (매개변수 글, 몸통 글, 끝)."""
        js = _js()
        i = _skip(b, i)
        m = re.compile(r"async\b\s*").match(b, i)
        if m:
            i = m.end()
        m = re.compile(rf"function\b\s*\*?\s*(?:{_NAME})?\s*\(").match(b, i)
        if m:
            close = js._close_paren(b, m.end() - 1)
            start = _skip(b, close)
            if b[start:start + 1] != "{":
                return None
            end = js._close_paren(b, start)
            return code[m.end():close - 1], code[start + 1:end - 1], end
        if b[i:i + 1] == "(":
            close = js._close_paren(b, i)
            params = code[i + 1:close - 1]
        else:
            m = _IDENT.match(b, i)
            if not m or m.group(0) in _KEYWORDS:
                return None
            close, params = m.end(), m.group(0)
        arrow = re.compile(r"\s*=>\s*").match(b, close)
        if not arrow:
            return None
        start = arrow.end()
        if b[start:start + 1] == "{":
            end = js._close_paren(b, start)
            return params, code[start + 1:end - 1], end
        end = _expression_end(b, start)
        return params, code[start:end], end

    def _define(self, name: str, params: str, body: str):
        self.bodies[name] = (params, body)
        kinds = self.summarize(self._run(body, (name,), True))[:8]
        self.summaries.pop(name, None)
        if kinds:
            self.summaries[name] = kinds
            while len(self.summaries) > 200:
                del self.summaries[next(iter(self.summaries))]

    def _known(self, name: str) -> Optional[str]:
        """기억한 이름. 안을 못 푼 묶음(class로 만든 것)은 '이름.*' 하나로 적어 둔다."""
        if name in self.bodies or name in self.summaries:
            return name
        group = name.rsplit(".", 1)[0] + ".*" if "." in name else ""
        return group if group in self.summaries else None

    def _forget(self, name: str):
        for known in (self.bodies, self.summaries):
            for key in [k for k in known if k == name or k.startswith(name + ".")]:
                del known[key]

    def _assignment(self, code: str, b: str, name: str, at: int) -> Optional[int]:
        """이름 = 함수·함수 묶음·다른 이름. 기억했으면 끝 위치, 보통 값이면 None(원래 글을 그대로 읽는다)."""
        made = self._function(code, b, at)
        if made:
            self._forget(name)
            self._define(name, made[0], made[1])
            return made[2]
        end = _expression_end(b, at)
        value = code[at:end].strip()
        if b[at:at + 1] == "{":
            functions = {}
            for key, text in (properties(value) or {}).items():
                made = self._function(text, _js().blank(text), 0)
                if made:
                    functions[key] = made
            for part in _js().split_top(value[1:-1]):               # {async tap(x) {…}} 짧은 꼴
                short = re.match(rf"\s*(?:async\s+)?({_NAME})\s*(\(.*)$", part, re.S)
                if short and short.group(1) not in _KEYWORDS:
                    text = "function" + short.group(2)
                    made = self._function(text, _js().blank(text), 0)
                    if made:
                        functions[short.group(1)] = made
            if not functions:
                return None
            self._forget(name)
            for key, made in functions.items():
                self._define(f"{name}.{key}", made[0], made[1])
            return end
        if value in self.bodies or value in self.summaries:
            if value in self.bodies:
                self.bodies[name] = self.bodies[value]
            if value in self.summaries:
                self.summaries[name] = list(self.summaries[value])
            return end
        self._forget(name)
        kind = re.match(rf"new\s+({_NAME})\b", value)
        if kind and "class " + kind.group(1) in self.summaries:
            self.summaries[name + ".*"] = ["sky.helper"]
        self.arrays.pop(name, None)
        if value.startswith("[") and "(" not in _js().blank(value):
            self.arrays[name] = value
        return None

    def _body_acts(self, name: str) -> bool:
        """몸통이나 몸통이 부르는 함수에 화면 조작이 있나(폴더를 뒤지는 되부름까지 화면 조작으로 세지 않게)."""
        body = self.bodies.get(name, ("", ""))[1]
        words = set(_PATH.findall(body))
        return self._name_acts(name) or self.acts(plain_members(body, last=True)) \
            or any(k in words and self._name_acts(k) for k in self.summaries)

    def _name_acts(self, name: str) -> bool:
        return any(self.acts(kind + "()") for kind in self.summaries.get(name, ()))

    # ------------------------------------------------------------ 부르기
    def _call(self, name: str, text: str, stack: Tuple[str, ...], helper: bool) -> str:
        js = _js()
        args = [a.strip() for a in js.split_top(text)]
        # 인자 안의 부름은 함수보다 먼저 돈다. 인자로 준 함수는 몸통에서 부를 때 돈다.
        before = ",".join(self._run(a, stack, helper) for a in args if not self._function(a, js.blank(a), 0))
        before = f";{before};" if js.chains(js.blank(before)) else ""
        if name not in self.bodies:
            return before + "".join(f";{kind}();" for kind in self.summaries[name])
        if name in stack or len(stack) >= MAX_DEPTH or self._size > MAX_OUTPUT:
            return before + (UNREAD if any(self._body_acts(n) for n in (name, *stack)) else "0")
        params, body = self.bodies[name]
        values: Dict[str, str] = {}
        spread = next((k for k, a in enumerate(args) if a.startswith("...")), None)
        for k, param in enumerate(js.split_top(params)):
            param = param.strip()
            if spread is not None and k >= spread:
                break                                   # hit(...keys): 어느 칸에 무엇이 갔는지 모른다
            if param.startswith("..."):
                values[param[3:].strip()] = "[" + ",".join(args[k:]) + "]"
                break
            self._bind(param, args[k] if k < len(args) else None, values)
        inside = self._run(_choose(self._substitute(body, values)), stack + (name,), True)
        return f"{before}(;{inside};)"

    def _bind(self, pattern: str, value: Optional[str], values: Dict[str, str]):
        """매개변수 하나에 넘긴 글자를 묶는다. 함수를 넘겼으면 이름을 새로 붙여 둔다(몸통에서 부르면 풀린다)."""
        b = _js().blank(pattern)
        cut = re.search(r"=(?![=>])", b) if pattern[:1] not in "{[" else re.search(r"[}\]]\s*(=)", b)
        default = None
        if cut:
            at = cut.start(1) if cut.lastindex else cut.start()
            pattern, default = pattern[:at].strip(), pattern[at + 1:].strip()
        if value is None or value == "undefined":
            value = default if default is not None else "undefined"
        if pattern.startswith("{") and pattern.endswith("}"):
            given = properties(value)
            if given is None or "..." in given:
                return
            for part in _js().split_top(pattern[1:-1]):
                part = part.strip()
                m = re.match(rf"({_NAME})\s*(?::\s*({_NAME}))?\s*(=.*)?$", part, re.S)
                if m:
                    self._bind((m.group(2) or m.group(1)) + (m.group(3) or ""), given.get(m.group(1)), values)
            return
        if pattern.startswith("[") and pattern.endswith("]"):
            if not (value.startswith("[") and value.endswith("]")):
                return
            items = _js().split_top(value[1:-1])
            for k, part in enumerate(_js().split_top(pattern[1:-1])):
                if part.strip() and not part.strip().startswith("..."):
                    self._bind(part.strip(), items[k].strip() if k < len(items) else None, values)
            return
        if not _IDENT.fullmatch(pattern):
            return
        made = self._function(value, _js().blank(value), 0)
        if made:
            self._made += 1
            fresh = f"__fn{self._made}"
            self._define(fresh, made[0], made[1])
            value = fresh
        elif "(" in _js().blank(value):
            value = "__value__"                         # 부른 결과 - 값은 모른다(부름 자체는 앞에 적었다)
        elif not (_LITERAL.match(value) or value[:1] in "{[" or _PATH.fullmatch(value)):
            value = f"({value})"
        values[pattern] = value

    @staticmethod
    def _substitute(body: str, values: Dict[str, str]) -> str:
        js = _js()
        b = js.blank(body)
        # 몸통에서 다시 정하는 이름은 넘긴 값 그대로가 아니다. 바꾸지 않으면 '모르는 값'으로 남는다.
        safe = {}
        for name, value in values.items():
            n = re.escape(name)
            changed = re.search(rf"(?<![\w$.]){n}\s*(?:\*\*|<<|>>|\?\?|&&|\|\||[-+*/%&|^])?=(?![=>])|(?<![\w$.]){n}\s*(?:\+\+|--)"
                                rf"|(?:\+\+|--)\s*{n}\b|\b(?:const|let|var)\s+{n}\b|(?<![\w$.]){n}\s*=>|[(,]\s*{n}\s*(?:,[^()]*)?\)\s*=>", b)
            if not changed:
                safe[name] = value
        if not safe:
            return body
        out, i = [], 0
        opened: List[str] = []
        at = 0
        for m in _IDENT.finditer(b):
            for ch in b[at:m.start()]:
                if ch in "([{":
                    opened.append(ch)
                elif ch in ")]}" and opened:
                    opened.pop()
            at = m.start()
            name = m.group(0)
            if name not in safe or (m.start() and (b[m.start() - 1].isalnum() or b[m.start() - 1] in "_$")):
                continue
            before, after = b[:m.start()].rstrip(), b[m.end():].lstrip()
            if before.endswith(".") and not before.endswith("..."):
                continue
            in_object = bool(opened) and opened[-1] == "{" and before[-1:] in ("{", ",")
            if in_object and after[:1] == ":":
                continue                                # 칸 이름이다
            value = safe[name]
            if not in_object or after[:1] not in (",", "}"):
                picked = _member(value, body, b, m.end())
                if picked:
                    out.append(body[i:m.start()] + picked[0])
                    i = picked[1]
                    continue
            out.append(body[i:m.start()] + (f"{name}:{value}" if in_object and after[:1] in (",", "}") else value))
            i = m.end()
        return "".join(out) + body[i:]

    # ------------------------------------------------------------ 반복·갈림길
    def _keyword(self, code, b, s, e, word, stack, helper) -> Optional[Tuple[str, int]]:
        js = _js()
        if word in ("async", "function"):
            m = re.compile(rf"(?:async\s+)?function\b\s*\*?\s*({_NAME})\s*\(").match(b, s)
            made = self._function(code, b, s) if m else None
            if made:
                self._forget(m.group(1))
                self._define(m.group(1), made[0], made[1])
                return "0", made[2]
            return None
        if word == "class":
            m = re.compile(rf"class\s+({_NAME})[^{{]*\{{").match(b, s)
            if not m:
                return None
            end = js._close_paren(b, m.end() - 1)
            if self.acts(self._run(code[m.end():end - 1], stack, True)):
                self.summaries["class " + m.group(1)] = ["sky.helper"]
            return "0", end
        if word == "for":
            return self._for(code, b, s, e, stack, helper)
        if word in ("while", "do"):
            if word == "while":
                p = _skip(b, e)
                if b[p:p + 1] != "(":
                    return None
                start = js._close_paren(b, p)
                if b[_skip(b, start):][:1] in (";", ""):
                    return None                         # do … while (…); 의 뒤쪽
            else:
                start = e
            end = _statement_end(b, start)
            return code[s:start] + UNSURE_OPEN + self._run(code[start:end], stack, helper) + UNSURE_CLOSE, end
        if not helper:
            return None                                 # 셀에 바로 적은 갈림길은 예전처럼 읽는다
        if word == "if":
            p = _skip(b, e)
            if b[p:p + 1] != "(":
                return None
            start = js._close_paren(b, p)
            end = _statement_end(b, start)
            other = _skip(b, end)
            has_else = bool(re.match(r"else\b", b[other:other + 5]))
            last = _statement_end(b, other + 4) if has_else else end
            yes = self._run(code[start:end], stack, helper)
            no = self._run(code[other + 4:last], stack, helper) if has_else else ""
            truth = _truth(code[p + 1:start - 1])
            head = f";{self._run(code[p + 1:start - 1], stack, helper)};"
            if truth is None:
                return f"{head}{UNSURE_OPEN}{yes};{no}{UNSURE_CLOSE}", last
            return f"{head}{yes if truth else no};", last
        if word in ("switch", "catch"):
            p = b.find("{", e)
            if p < 0:
                return None
            end = js._close_paren(b, p)
            return UNSURE_OPEN + self._run(code[p + 1:end - 1], stack, helper) + UNSURE_CLOSE, end
        return None

    def _for(self, code, b, s, e, stack, helper):
        js = _js()
        m = re.compile(r"\s*(?:await\s*)?\(").match(b, e)
        if not m:
            return None
        close = js._close_paren(b, m.end() - 1)
        head = code[m.end():close - 1]
        end = _statement_end(b, close)
        body = code[close:end]
        turns = self._turns(head)
        escapes = re.search(r"\b(?:break|continue|return)\b", js.blank(body))
        if turns is None or escapes or len(turns) > MAX_TURNS:
            return f";{UNSURE_OPEN}{self._run(body, stack, helper)}{UNSURE_CLOSE};", end
        out = []
        for pattern, value in turns:
            values: Dict[str, str] = {}
            self._bind(pattern, value, values)
            out.append(self._run(self._substitute(_inner(body), values), stack, helper))
            if self._size > MAX_OUTPUT:
                return UNREAD, end
        return ";" + ";".join(out) + ";", end

    def _turns(self, head: str) -> Optional[List[Tuple[str, str]]]:
        """글자 그대로 적힌 되풀이만: [(변수, 값)…]."""
        m = re.match(r"\s*(?:const|let|var)\s+(.+?)\s+of\s+(.+?)\s*$", head, re.S)
        if m:
            pattern, source = m.group(1), m.group(2)
            source = self.arrays.get(source, source)
            text = re.fullmatch(r"""(?:\[\s*\.\.\.\s*)?((['"])(?:[^\\]*?)\2)(?:\s*\]|\s*\.split\(\s*(?:''|"")\s*\))?""", source, re.S)
            if text:
                return [(pattern, repr(ch) if ch not in "'\\" else f'"{ch}"') for ch in text.group(1)[1:-1]]
            if source.startswith("[") and source.endswith("]"):
                items = [x.strip() for x in _js().split_top(source[1:-1])]
                if all(x and not x.startswith("...") for x in items):
                    return [(pattern, x) for x in items]
            return None
        m = re.match(rf"\s*(?:let|var)\s+({_NAME})\s*=\s*(\d+)\s*;\s*\1\s*(<=?)\s*(\d+)\s*;\s*(?:\1\s*\+\+|\+\+\s*\1|\1\s*\+=\s*1)\s*$", head)
        if m:
            stop = int(m.group(4)) + (m.group(3) == "<=")
            if stop - int(m.group(2)) > MAX_TURNS:
                return None
            return [(m.group(1), str(k)) for k in range(int(m.group(2)), stop)]
        return None


def _member(value: str, body: str, b: str, at: int) -> Optional[Tuple[str, int]]:
    """v가 [928, 119]일 때 v[0]·v.length, o가 {x: 1}일 때 o.x → (그 값의 글자, 끝)."""
    js = _js()
    m = re.compile(r"\s*(?:\?\.)?\s*\[\s*(\d+)\s*\]").match(b, at)
    if value.startswith("[") and value.endswith("]"):
        items = [x.strip() for x in js.split_top(value[1:-1]) if x.strip()]
        if any(x.startswith("...") for x in items):
            return None
        if m:
            k = int(m.group(1))
            return (items[k] if k < len(items) else "undefined"), m.end()
        m = re.compile(r"\s*\??\.\s*length\b").match(b, at)
        return (str(len(items)), m.end()) if m else None
    m = re.compile(rf"\s*\??\.\s*({_NAME})(?!\s*\()").match(b, at)
    if m and value.startswith("{"):
        fields = properties(value)
        if fields is None or "..." in fields or re.match(r"\s*=(?![=>])", b[m.end():]):
            return None
        got = fields.get(m.group(1), "undefined")
        return (got if _LITERAL.match(got) or _PATH.fullmatch(got) or got[:1] in "{[" else f"({got})"), m.end()
    return None


def _choose(code: str) -> str:
    """넘긴 값으로 답이 정해진 `조건 ? a : b`를 한쪽만 남긴다: typeof x === 'string' ? press_key(…) : click(…)."""
    js = _js()
    code = re.sub(r"(?<![\w$.])(?:undefined|null)\s*\?\?\s*", "", code)       # o.n ?? 1에서 n을 안 넘겼다
    code = re.sub(r"(?<![\w$.])(-?\d+(?:\.\d+)?)\s*\?\?\s*[\w$.]+(?=\s*[,)}])", r"\1", code)
    at = 0
    for _ in range(60):
        b = js.blank(code)
        m = re.compile(r"(?<!\?)\?(?![.?])").search(b, at)
        if not m:
            break
        at = m.end()
        start = _condition_start(b, m.start())
        lead = re.match(r"\s*(?:(?:return|await)\b\s*)*", b[start:m.start()])
        start += lead.end()
        truth = _truth(code[start:m.start()])
        if truth is None:
            continue
        depth, k = 0, m.end()
        while k < len(b):                       # 짝이 되는 ':'
            if b[k] in "([{":
                k = js._close_paren(b, k)
                continue
            if b[k] == "?" and b[k + 1:k + 2] not in (".", "?") and b[k - 1] != "?":
                depth += 1
            elif b[k] == ":":
                if not depth:
                    break
                depth -= 1
            elif b[k] in ",;)]}":
                k = len(b)
            k += 1
        if k >= len(b):
            continue
        end = _expression_end(b, k + 1)
        code = code[:start] + (code[m.end():k] if truth else code[k + 1:end]) + code[end:]
        at = start
    return code


def _condition_start(b: str, k: int) -> int:
    """'?' 앞 조건 식이 시작하는 자리."""
    depth = 0
    while k > 0:
        ch = b[k - 1]
        if ch in ")]}":
            depth += 1
        elif ch in "([{":
            if not depth:
                return k
            depth -= 1
        elif not depth and (ch in ",;\n:?" or (ch == "=" and b[k - 2:k - 1] not in ("=", "!", "<", ">") and b[k:k + 1] != "=")
                            or (ch == ">" and b[k - 2:k - 1] == "=")):
            return k
        k -= 1
    return 0


def _type_of(text: str) -> Optional[str]:
    text = text.strip()
    while text.startswith("(") and text.endswith(")"):
        text = text[1:-1].strip()
    if text[:1] in ("{", "["):
        return "object"
    known, value = _value(text)
    if not known:
        return None
    if value is None:
        return "undefined" if text == "undefined" else "object"
    return "boolean" if isinstance(value, bool) else "number" if isinstance(value, (int, float)) else "string"


def _value(text: str):
    """글자 그대로의 값 → (참, 파이썬 값). 아니면 (거짓, None)."""
    text = text.strip()
    while text.startswith("(") and text.endswith(")"):
        text = text[1:-1].strip()
    if text.startswith("typeof"):
        kind = _type_of(text[len("typeof"):])
        return kind is not None, kind
    if not _LITERAL.match(text):
        return False, None
    if text in ("null", "undefined"):
        return True, None
    if text in ("true", "false"):
        return True, text == "true"
    return True, _js().literal(text).get("literal")


def _truth(text: str) -> Optional[bool]:
    """갈림길의 조건이 글자 그대로면 참·거짓, 아니면 None."""
    text = text.strip()
    b = _js().blank(text)
    if text.startswith("(") and _js()._close_paren(b, 0) == len(text):
        return _truth(text[1:-1])
    for sign, stop in (("||", True), ("&&", False)):
        parts = _split_sign(text, b, sign)
        if len(parts) > 1:
            answers = [_truth(p) for p in parts]
            return stop if stop in answers else None if None in answers else not stop
    m = re.fullmatch(r"Array\s*\.\s*isArray\s*\((.*)\)", text, re.S)
    if m:
        inside = m.group(1).strip()
        return True if inside[:1] == "[" else False if inside[:1] == "{" or _value(inside)[0] else None
    m = re.fullmatch(r"(.+?)\s*([!=]==?)\s*(.+)", text, re.S)
    if m:
        # null == undefined처럼 느슨한 비교가 갈리는 값은 짐작하지 않는다.
        if len(m.group(2)) == 2 and "null" in (m.group(1).strip(), m.group(3).strip()):
            return None
        (known_a, a), (known_b, c) = _value(m.group(1)), _value(m.group(3))
        if known_a and known_b:
            same = type(a) is type(c) and a == c
            return same if m.group(2)[0] == "=" else not same
        return None
    if text.startswith("!"):
        inner = _truth(text[1:])
        return None if inner is None else not inner
    if text[:1] in ("[", "{"):
        return True
    known, value = _value(text)
    return bool(value) if known else None


def _split_sign(text: str, b: str, sign: str) -> List[str]:
    out, last, k = [], 0, 0
    while k < len(b):
        if b[k] in "([{":
            k = _js()._close_paren(b, k)
            continue
        if b[k:k + 2] == sign:
            out.append(text[last:k])
            last = k = k + 2
            continue
        k += 1
    return out + [text[last:]]


def branch_before(b: str, s: int) -> bool:
    """풀어 넣은 몸통에서, 이 호출이 `조건 ? a : b`·`조건 && a`의 한쪽인가(실제로 돌았는지 모른다)."""
    k = s - 1
    close = {")": "(", "]": "[", "}": "{"}
    while k >= 0:
        ch = b[k]
        if ch in close:
            depth = 0
            while k >= 0:
                if b[k] in ")]}":
                    depth += 1
                elif b[k] in "([{":
                    depth -= 1
                    if depth == 0:
                        break
                k -= 1
        elif ch in (";", "\n", "{", UNSURE_OPEN, UNSURE_CLOSE):
            return False
        elif ch == "?" and b[k + 1:k + 2] != "." and "?" not in (b[k + 1:k + 2], b[k - 1:k]):
            return True
        elif b[k - 1:k + 1] in ("&&", "||", "??"):
            return True
        k -= 1
    return False
