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
JS를 다 흉내 내지 않는다: 아는 꼴이 아니면(_unfamiliar) 그 셀의 조작을 모두 '변환 불가'로 두고, 거기서 만든 이름도
모르는 함수로 적어 둔다(2026-12-31). 새 꼴을 맞게 읽고 싶으면 _unfamiliar에서 빼기 전에 node와 맞대는 시험을 먼저 늘린다.
"""

from __future__ import annotations

import re
from functools import lru_cache
from typing import Any, Callable, Dict, List, Optional, Tuple

UNSURE_OPEN, UNSURE_CLOSE = "\ue000", "\ue001"      # 이 사이의 조작은 했는지·몇 번 했는지 모른다
MAYBE_OPEN, MAYBE_CLOSE = "\ue002", "\ue003"        # 셀에 바로 적은 갈림길: 값은 알지만 했는지는 모른다(확인 필요)
UNREAD = ";sky.helper();"                            # 풀지 못한 줄임 함수 부름
MAX_DEPTH = 10
MAX_OUTPUT = 400_000
MAX_TURNS = 200
MAX_NESTED = 60
MAX_LOOPED = 3000                                    # 셀 하나에서 펴는 되풀이 횟수의 합. 넘으면 '몇 번인지 모름'으로 둔다

_NAME = r"[A-Za-z_$][\w$]*"
_IDENT = re.compile(_NAME)
_PATH = re.compile(rf"(?<![\w$.]){_NAME}(?:\s*\.\s*{_NAME})*")
_EACH_NAMES = r"(?:forEach|map|flatMap|reduce|some|every|filter|find)"
_EACH = re.compile(rf"\.\s*{_EACH_NAMES}\s*\(")
_EACH_PATH = re.compile(rf"\.\s*{_EACH_NAMES}$")
_TOKEN = re.compile(rf"(?P<path>{_PATH.pattern})|(?P<each>{_EACH.pattern})")
_GLOBAL = re.compile(r"^(?:globalThis|window|self)\.")
_ASSIGN = re.compile(r"\s*(\?\?|\|\|)?=(?![=>])\s*")
_PRINTS = re.compile(r"(?:nodeRepl|console|JSON|Object|String)\b")
_CALL = re.compile(r"\s*(?:\?\.\s*)?\(")
_ASSIGN_BEFORE = re.compile(r"=\s*(?:globalThis\s*\.\s*)?$")
_UNDEFINED = object()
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
    if "?." in b:                                       # ui?.press('a') → ui.press('a')
        for m in reversed(list(re.finditer(rf"\?\.(?=\s*{_NAME}\s*(?:\?\.\s*)?\()", b))):
            code = code[:m.start()] + code[m.start() + 1:]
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


def _changed(b: str, name: str) -> bool:
    """이 글에서 name이 담은 값을 고치나: 칸 대입·지우기·배열을 바꾸는 메서드·구조 분해 대입·Object.assign·다른 이름으로 가리키기."""
    n = rf"(?<![\w$.]){re.escape(name)}(?![\w$])"
    step = rf"(?:\s*\??\.\s*{_NAME}|\s*\[[^\]]*\])"
    sign = r"(?:\*\*|<<|>>>?|\?\?|&&|\|\||[-+*/%&|^])?=(?![=>])"
    return bool(re.search("|".join((
        rf"{n}{step}+\s*{sign}", rf"{n}{step}*\s*(?:\+\+|--)", rf"(?:\+\+|--)\s*{n}", rf"\bdelete\s+{n}",
        rf"{n}\s*\??\.\s*(?:push|pop|shift|unshift|splice|reverse|sort|fill|copyWithin)\s*\(",
        rf"\bObject\s*\.\s*(?:assign|define\w+|setPrototypeOf)\s*\(\s*{n}", rf"(?<![=!<>])=\s*{n}\s*(?:[;,\n)}}]|$)",
        rf"[\[{{,:]\s*(?:\.\.\.\s*)?{n}[^;=()]*[\]}}]\s*=(?![=>])")), b))


@lru_cache(maxsize=16)
def _parents(b: str) -> List[int]:
    out, opened = [], []
    for k, ch in enumerate(b):
        out.append(opened[-1] if opened else -1)
        if ch in "([{":
            opened.append(k)
        elif ch in ")]}" and opened:
            opened.pop()
    return out + [opened[-1] if opened else -1]


def _around(b: str, at: int) -> int:
    """at을 바로 감싼 여는 괄호의 자리. 없으면 -1."""
    return _parents(b)[at]


def _lead(b: str, at: int) -> str:
    """at 바로 앞의 글. 긴 셀에서 자리마다 처음부터 다시 훑지 않게 300자까지만 본다."""
    return b[max(0, at - 300):at]


def _in_function(b: str, at: int) -> bool:
    """at이 이 글 안에 따로 적힌 함수의 몸통에 있나."""
    k = _around(b, at)
    while k >= 0:
        outer = _around(b, k)
        if b[k] == "{" and outer >= 0 and b[outer] == "(" and re.match(r"\s*\)\s*\(", b[_js()._close_paren(b, k):][:300]) \
                and not re.search(r"[\w$)\]]$", re.sub(rf"\b(?:{'|'.join(_KEYWORDS)})\s*$", "", _lead(b, outer)).rstrip()):
            k = outer                                               # (async () => {…})() - 그 자리에서 돈다
            continue
        if b[k] == "{" and re.search(r"=>\s*$|\bfunction\b[^(){}]*\([^{}]*\)\s*$", b[max(0, k - 300):k]):
            return True
        end = len(_lead(b, k).rstrip()) - len(_lead(b, k)) + k
        if b[k] == "{" and b[end - 1:end] == ")":                    # press(k) { … } - 묶음·클래스의 짧은 꼴
            named = re.search(rf"({_NAME})\s*$", _lead(b, max(_around(b, end - 1), 0)))
            if named and named.group(1) not in _KEYWORDS:
                return True
        k = _around(b, k)
    return False


def _pattern_names(pattern: str) -> List[str]:
    """구조 분해 글이 새로 정하는 이름들: {a, b: c, ...d} → a, c, d."""
    pattern = pattern.strip()
    if pattern[:1] not in ("{", "["):
        m = _IDENT.match(pattern[3:].strip() if pattern.startswith("...") else pattern)
        return [m.group(0)] if m else []
    out = []
    for part in _js().split_top(pattern[1:-1]):
        key = re.match(rf"\s*(?:{_NAME}|'[^']*'|\"[^\"]*\"|\d+)\s*:", part) if pattern[0] == "{" else None
        out += _pattern_names(part[key.end():] if key else part)
    return out


def _declared(b: str) -> List[Tuple[str, int, int, str]]:
    """const·let·var·function·class로 새로 정한 이름과 그 이름이 보이는 범위 (이름, 시작, 끝, 낱말)."""
    js, out = _js(), []
    for m in re.finditer(rf"\b(const|let|var)\s+(?=[\w$\[{{])|\b(function|class)\s*\*?\s+({_NAME})", b):
        word = m.group(1) or m.group(2)
        box = _around(b, m.start())
        start, end = (-1, len(b)) if box < 0 or word == "var" else (box, js._close_paren(b, box))
        if box >= 0 and b[box] == "(" and word != "var":
            end = _statement_end(b, end)                    # for (const k of …) 문장
        if m.group(3):
            out.append((m.group(3), start, end, word))
            continue
        i = m.end()
        while i < len(b):
            stop = js._close_paren(b, i) if b[i] in "[{" else (_IDENT.match(b, i) or m).end()
            out += [(n, start, end, word) for n in _pattern_names(b[i:max(stop, i)])]
            i = _expression_end(b, max(stop, i))
            if b[i:i + 1] != ",":
                break
            i = _skip(b, i + 1)
    return out


def rename_locals(code: str, mark: Callable[[], int], cell: bool = False) -> str:
    """안에서 정한 이름을 겹치지 않는 이름(k → k$3)으로 바꾼다. 풀어 넣은 글에서 바깥의 같은 이름과 섞이면
    다른 값·다른 창이 된다. cell: 셀 글 - 맨 바깥 이름은 다음 셀에서도 쓰므로 두고, { … } 안의 이름만 바꾼다."""
    b = _js().blank(code)
    if not re.search(r"\b(?:const|let|var|function|class)\b", b):
        return code
    spans: Dict[str, List[Tuple[int, int, str]]] = {}
    for name, start, end, word in _declared(b):
        if cell and (start < 0 or _in_function(b, start + 1)):
            continue
        known = spans.setdefault(name, [])
        if not any(x[:2] == (start, end) for x in known):
            known.append((start, end, f"{name.split('$')[0] or name}${mark()}"))
    if not spans:
        return code

    def new(name, at):
        found = [x for x in spans.get(name, ()) if x[0] <= at < x[1]]
        return min(found, key=lambda x: x[1] - x[0])[2] if found else None
    return _replace_names(code, b, new)


def _replace_names(code: str, b: str, new: Callable[[str, int], Optional[str]], member=None) -> str:
    """이름 자리(칸 이름·점 뒤는 빼고)를 새 글로. new(이름, 자리) → 새 글 또는 None."""
    out, i = [], 0
    for m in _IDENT.finditer(b):
        if m.start() < i or m.start() and (b[m.start() - 1].isalnum() or b[m.start() - 1] in "_$"):
            continue
        value = new(m.group(0), m.start())
        if value is None:
            continue
        before, after = _lead(b, m.start()).rstrip(), b[m.end():m.end() + 300].lstrip()
        if before.endswith(".") and not before.endswith("..."):
            continue
        box = _around(b, m.start())
        in_object = box >= 0 and b[box] == "{" and before[-1:] in ("{", ",")
        if in_object and after[:1] == ":":
            continue                                # 칸 이름이다
        short = in_object and after[:1] in (",", "}")
        picked = member(value, m.end()) if member and not short else None
        out.append(code[i:m.start()] + (picked[0] if picked else f"{m.group(0)}:{value}" if short else value))
        i = picked[1] if picked else m.end()
    return "".join(out) + code[i:]


def _names_in(pattern: str) -> List[str]:
    """매개변수·구조 분해 글에 나오는 이름들."""
    return [n for n in _IDENT.findall(_js().blank(pattern)) if n not in _KEYWORDS]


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
            if not made or b[made.end():made.end() + 1] != "{":
                continue
            end = js._close_paren(b, made.end())
            # 고친 객체와, 돌았는지 모르는 안쪽({ … }·갈림길)에서 정한 객체는 값을 모른다.
            if end > m.start() or _changed(b[end:m.start()], m.group(1)) or not _same_group(b, end, m.start()):
                continue
            out.append(code[i:m.start(1)] + code[made.end():end])
            i = m.end()
        if not out:
            return code
        code = "".join(out) + code[i:]
        if len(code) > MAX_OUTPUT:
            break
    return code


def _same_group(b: str, start: int, end: int) -> bool:
    """start에서 정한 값이 end에서도 보이나 - 그 사이에 start를 감싼 괄호·갈림길이 닫히지 않았다."""
    depth = 0
    for ch in b[start:end]:
        depth += (ch in "([{" or ch in UNSURE_OPEN + MAYBE_OPEN) - (ch in ")]}" or ch in UNSURE_CLOSE + MAYBE_CLOSE)
        if depth < 0:
            return False
    return True


class _Names(frozenset):
    """조작하는 이름들. heads: 그런 함수가 든 묶음 이름(ui.press → ui)."""
    def __init__(self, names):
        self.heads = {n[:k] for n in names for k in range(len(n)) if n[k] == "."}


class Expander:
    """세션 하나의 줄임 함수를 기억하고(bodies - 메모리에만) 셀을 풀어 쓴 글로 바꾼다.

    summaries: {함수 이름: ["sky.press_key", …]} - 몸통을 갖고 있지 않은 4.1 발견이 커서에 저장하는 것. 동작 종류뿐이고
    글자 값은 없다. acts(글): 그 글에 화면을 바꾸는 호출이 있나 / summarize(글): 그 글의 동작 종류 목록.
    known(): acts의 답을 바꾸는 것(아는 탭·대상 이름들). 그대로면 같은 글을 다시 훑지 않는다."""

    def __init__(self, summaries: Dict[str, List[str]], acts: Callable[[str], bool], summarize: Callable[[str], List[str]],
                 known: Callable[[], Any] = lambda: None):
        self.bodies: Dict[str, Tuple[str, str]] = {}
        self.summaries = summaries
        self.acts = acts
        self.summarize = summarize
        self._state, self._seen_state, self._facts = known, None, {}
        self._acting_kinds: Dict[str, bool] = {}
        self.arrays: Dict[str, str] = {}
        self._made = 0
        self._size = 0
        self._looped = 0
        self._folded = False                    # 하지 않은 것이 분명해 뺀 갈래가 있나
        self._left: Optional[str] = None        # 이 함수가 return으로 끝났나: None | "maybe"(모른다) | "sure"
        self._unsure = 0                        # 했는지 모르는 갈래 안인가

    def _mark(self) -> int:
        self._made += 1
        return self._made

    # ------------------------------------------------------------ 입구
    def expand(self, code: str) -> str:
        self.arrays, self._size, self._looped, self._left, self._unsure, self._folded = {}, 0, 0, None, 0, False
        if self._seen_state != self._state() or len(self._facts) > 4000:
            self._seen_state, self._facts = self._state(), {}
        known = self.bodies or self.summaries
        if not known and not re.search(r"=>|\b(?:function|class|for|while|do|if|switch)\b|\)\s*\{|[{;]\s*(?:const|let)\b|\?|&&|\|\||\$\{"
                                       r"|\bsky\b(?!\s*\.\s*\w+\s*\()", code):
            return code
        try:
            strange = self._unfamiliar(code)
            text = self._run(rename_locals(code, self._mark, cell=True), (), False)
            if strange is None:
                return text
            for name in strange[0]:
                self._forget(name)
                self.summaries[name] = self.summaries[name + ".*"] = ["sky.helper"]
            return UNSURE_OPEN + text + UNSURE_CLOSE + (UNREAD if strange[1] else "")
        except RecursionError:
            return UNREAD if self.acts(plain_members(code, last=True)) or self._acting(code, self._actors()) else ""
        finally:
            for known in (self.bodies, self.summaries):
                for name in [n for n in known if n.startswith("__fn")]:
                    del known[name]

    def unexplained(self, code: str, found: int) -> bool:
        """마지막 관문: 셀에 바로 적은 조작 자리(sky.…(…)·조작 함수 부름)보다 찾은 동작이 적은데, 줄어든 까닭(답이 정해진 갈림길·
        return·0번 도는 반복)이 없었나. 새 꼴을 잘못 풀어 말없이 빠진 것을 여기서 잡는다."""
        if self._folded:
            return False
        names, b = self._actors(), _js().blank(plain_members(code))
        arrows = [(m.end(), _expression_end(b, m.end())) for m in re.finditer(r"=>\s*(?!\{)", b)]
        sites = 0
        for m in _PATH.finditer(b):
            path = _GLOBAL.sub("", re.sub(r"\s+", "", m.group(0)))
            acting = self._kind_acts(path) if path.startswith("sky.") else path in names
            sites += bool(acting and _CALL.match(b, m.end()) and not _in_function(b, m.start())
                          and not any(lo <= m.start() < hi for lo, hi in arrows)
                          and not re.search(r"\bfunction\s*\*?\s*$", _lead(b, m.start())))
        return sites > found

    # ------------------------------------------------------------ 아는 꼴인가
    def _actors(self) -> List[str]:
        """화면을 조작하는 것으로 아는 이름(함수, 또는 '묶음.*')."""
        names = {n for n in self.summaries if not n.startswith("class ") and self._name_acts(n)}
        return self._spread_acting(names, {n: body for n, (_p, body) in self.bodies.items()})

    def _spread_acting(self, names, bodies) -> "_Names":
        names = _Names(names)
        left = {n: b for n, b in bodies.items() if n not in names}
        while True:
            more = {n for n, body in left.items() if self._acting(body, names, n.rpartition(".")[0])}
            if not more:
                return names
            names = _Names(names | more)
            left = {n: b for n, b in left.items() if n not in more}

    def _look(self, text: str) -> Tuple[bool, frozenset, bool]:
        """이 글이 (화면을 직접 조작하나, 나오는 이름들, this를 통째로 쓰나)."""
        got = self._facts.get(text)
        if got is None:
            b = _js().blank(text)
            holes = [self._look(x) for q in re.findall(r"`[^`]*`", text) for x in re.findall(r"\$\{(.*?)\}", q, re.S)]      # `… ${await hit('a')} …`
            got = self._facts[text] = (any(x[0] for x in holes) or
                bool(re.search(r"(?<![\w$.])(?:(?:globalThis|window)\s*\.\s*)?sky\b(?!\s*\??\.\s*(?:get_|list_|find_|screenshot|documentation))", b))
                or self.acts(plain_members(text, last=True)), frozenset(self._paths(text)).union(*(x[1] for x in holes)),
                bool(re.search(r"(?<![\w$.])this\b(?!\s*\??\.\s*[\w$])", b)))
        return got

    def _acting(self, text: str, names, owner: str = "") -> bool:
        """이 글에 화면 조작이나 조작하는 이름이 나오나(부르지 않았어도). owner: 이 글이 몸통인 함수가 든 묶음 - this가 가리킨다."""
        direct, paths, whole = self._look(text)
        if direct or owner and whole and (owner in names.heads or owner + ".*" in names):
            return True
        return any(self._actor(owner + p[4:] if owner and p.startswith("this.") else p, names) for p in paths)

    @staticmethod
    def _paths(text: str) -> List[str]:
        return [_GLOBAL.sub("", re.sub(r"\s+", "", p)) for p in _PATH.findall(_js().blank(text))]

    @staticmethod
    def _actor(path: str, names) -> Optional[str]:
        """이 이름이 가리키는 조작 함수나 묶음. 함수가 든 묶음 이름만 적었으면 그 묶음."""
        head = path
        while head:
            if head in names or head + ".*" in names:
                return head
            head = head.rpartition(".")[0]
        return path if path in names.heads else None

    @staticmethod
    def _classes(code: str, b: str) -> List[Tuple[str, int, int]]:
        """(이름, 몸통 시작, 끝). 이름이 없으면 담은 변수 이름."""
        out = []
        for m in re.finditer(rf"\bclass\b(?:\s+(?!extends\b)({_NAME}))?[^{{}};=()]*\{{", b):
            left = re.search(rf"({_NAME})\s*=\s*$", _lead(b, m.start()))
            out.append(((m.group(1) or (left.group(1) if left else "class")), m.end(), _js()._close_paren(b, m.end() - 1)))
        return out

    @staticmethod
    def _whole_value(b: str, at: int, end: int) -> Optional[str]:
        """맨 바깥의 `이름 = 이것;`에서 이것(at~end)이 값 전체이면 그 이름."""
        left = re.search(rf"({_PATH.pattern})\s*(?:\?\?|\|\|)?=\s*(?:globalThis\s*\.\s*)?$", _lead(b, at))
        if not left or _around(b, at) >= 0 or not re.match(r"[ \t\r]*(?:[;,]|$|\n\s*(?![.?(\[+*/&|=-]))", b[end:end + 300]):
            return None
        return _GLOBAL.sub("", re.sub(r"\s+", "", left.group(1)))

    def _kept_global(self, b: str, at: int, end: int) -> bool:
        """Object.assign(globalThis, {press, click}) - 이름 그대로 전역에 둔 것이라 달라지는 것이 없다."""
        box = _around(b, at)
        if box < 0 or b[box] != "{" or _lead(b, at).rstrip()[-1:] not in ("{", ",") or b[end:end + 300].lstrip()[:1] not in (",", "}"):
            return False
        return bool(re.search(r"\bObject\s*\.\s*assign\s*\(\s*(?:globalThis|window)\s*,\s*$", _lead(b, box)))

    def _sky_mention(self, b: str, s: int, e: int) -> bool:
        """부르지 않은 sky가 아는 꼴인가: 가져와 전역에 두기, 있는지 보기."""
        before, after = _lead(b, s).rstrip(), b[e:e + 300].lstrip()
        if re.search(r"(?:\btypeof|!|\b(?:let|var|const))$", before) or self._printed(b, s) or self._kept_global(b, s, e):
            return True
        if re.match(r"\??\.\s*[\w$]+\s*(?:\?(?!\.)|&&|[!=]==?|\.\s*(?:toString|name|length)\b)", after):
            return True                                             # sky?.click ? … : …
        if re.match(r"(?:[!=]==?|&&|\?(?![.?])|=(?![=>])|\?\?=|\|\|=)", after):
            return True
        if after[:1] == ")" and re.search(r"\b(?:if|Boolean)\s*\($", before):
            return True
        box = _around(b, s)
        if box >= 0 and b[box] == "{" and after[:1] in (",", "}") and re.match(r"\s*=(?![=>])", b[_js()._close_paren(b, box):]):
            return True                                             # const {sky} = await import(…)
        left = re.search(rf"(?<![\w$.])(?:globalThis\s*\.\s*|window\s*\.\s*)?sky\s*(?:\?\?|\|\|)?=\s*$", before)
        return bool(left) and (not after or after[0] in ";,)}" or after[:2] in ("??", "||") or b[e:].lstrip(" \t\r")[:1] == "\n")

    def _unfamiliar(self, code: str) -> Optional[Tuple[set, bool]]:
        """화면을 조작하는 함수를 아는 꼴로만 만들고 불렀나. 아니면 (이제 믿지 못하는 이름들, 이 셀에서 불렀을 수 있나)."""
        js = _js()
        code = plain_members(code)
        b = js.blank(code)
        old = self._actors()
        if not self._acting(code, old):
            return None
        made: Dict[str, List[Tuple[int, str, str, bool]]] = {}         # 이름 → [(자리, 매개변수, 몸통, function 선언인가)]
        literals = []                                                # (시작, 끝, 매개변수, 몸통)
        for m in re.finditer(rf"\bfunction\b|=>|(?<![\w$.])({_NAME})\s*(\([^()]*(?:\([^()]*\)[^()]*)*\))\s*(?={{)", b):
            if m.group(1):
                if m.group(1) in _KEYWORDS or re.search(r"\bfunction\s*\*?\s*$", _lead(b, m.start())):
                    continue
                end = js._close_paren(b, m.end())
                literals.append((m.start(), end, m.group(2)[1:-1], code[m.end():end]))
                continue
            start = m.start()
            if m.group(0) == "=>":
                k = start - len(_lead(b, start)) + len(_lead(b, start).rstrip())
                k = _around(b, k - 1) if b[k - 1:k] == ")" else k - len(re.search(r"[\w$]*$", _lead(b, k)).group(0))
                start = max(k, 0)
            before = re.search(r"\basync\s*$", _lead(b, start))
            start -= len(before.group(0)) if before else 0
            got = self._function(code, b, start)
            if not got:
                if self._acting(code, old):
                    return self._bound(code, b, old, True), True      # 함수인데 어디까지인지 모른다
                continue
            literals.append((start, got[2], got[0], got[1]))
        owners: Dict[int, str] = {}                                  # 함수의 자리 → 그 함수가 든 묶음·클래스 이름
        classes = self._classes(code, b)
        for start, end, params, body in literals:
            named = re.match(rf"(?:async\s+)?function\s*\*?\s*({_NAME})", b[start:start + 300])
            left = re.search(rf"({_PATH.pattern})\s*(?:\?\?|\|\|)?=\s*$", _lead(b, start))
            owners[start] = next((n for n, at, stop in reversed(classes) if at <= start < stop), "")
            if named and re.search(r"(?:^|[;}\n{])\s*$", _lead(b, start)):
                made.setdefault(named.group(1), []).append((start, params, body, True))
            elif left:
                made.setdefault(_GLOBAL.sub("", re.sub(r"\s+", "", left.group(1))), []).append((start, params, body, False))
            else:
                box = _around(b, start)
                owner = re.search(rf"({_PATH.pattern})\s*(?:\?\?|\|\|)?=\s*$", _lead(b, box)) if box >= 0 and b[box] == "{" else None
                key = re.search(rf"[{{,]\s*({_NAME})\s*:\s*$", _lead(b, start)) or re.match(rf"(?:async\s+)?({_NAME})\s*\(", b[start:start + 300])
                if owner and key and not key.group(1) in _KEYWORDS:
                    owners[start] = _GLOBAL.sub("", re.sub(r"\s+", "", owner.group(1)))
                    name = owners[start] + "." + key.group(1)
                    made.setdefault(name, []).append((start, params, body, False))
        bodies = {n: "\n".join(x[2] for x in items) for n, items in made.items()}
        # 줄임 함수에 넘긴 함수를 부르는 것(retry(() => …))은 그 줄임 함수가 푼다 - 이름만 안다.
        bodies.update({n + ".*": code[at:stop - 1] for n, at, stop in classes})
        for m in _PATH.finditer(b):                                  # press2 = press
            twin = self._whole_value(b, m.start(), m.end()) if _ASSIGN_BEFORE.search(b, max(0, m.start() - 40), m.start()) else None
            path = _GLOBAL.sub("", re.sub(r"\s+", "", m.group(0)))
            if twin and twin not in ("sky", path):
                bodies.setdefault(twin, path)
        names = self._spread_acting(old, bodies)
        helpers = set(made) | set(self.bodies)
        ran, odd = False, any(n + ".*" in names for n, _s, _e in classes)      # ran: 이름에 담기만 한 것이 아니라 불렀을 수 있다
        aliased = [m for m in re.finditer(r"(?<![\w$.])(?:(?:globalThis|window)\s*\.\s*)?sky\b", b)
                   if not re.match(rf"\s*(?:\?\.|\.)\s*{_NAME}\s*(?:\?\.\s*)?\(|\s*\[[^\]]*\]\s*\(", b[m.end():])
                   and not self._sky_mention(b, m.start(), m.end())]
        if aliased:
            odd, ran = True, not all(self._stored(b, m.start()) for m in aliased)
        if not names and not odd and not any(self._acting(x[3], names, owners[x[0]]) for x in literals):
            return None
        for m in re.finditer(r"`[^`]*`", b):                         # `… ${await hit('a')} …`
            hole = code[m.start():m.end()]
            if "${" in hole and any(self._acting(x, names) for x in re.findall(r"\$\{(.*?)\}", hole, re.S)):
                odd, ran = True, ran or not _in_function(b, m.start())
        for start, end, params, body in literals:
            if any(self._actor(p, names) for p in _names_in(params)):
                odd = True                                           # 매개변수가 함수 이름을 가린다
            if not self._acting(body, names, owners[start]):
                continue
            inner = js.blank(body)
            if re.search(r"(?<![\w$.])(?:this|arguments|yield|super)\b", inner) or re.match(r"(?:async\s+)?function\s*\*", b[start:]):
                odd = True
            if any(start == x[0] for items in made.values() for x in items):
                continue
            box = _around(b, start)
            if box >= 0 and b[box] == "(":
                called = re.search(rf"({_NAME}|[)\]])\s*$", _lead(b, box))
                if re.match(r"\s*\)\s*\(", b[end:]) and (not called or called.group(1) in _KEYWORDS):
                    gone = re.search(r"\breturn\b", inner)           # (async () => {…})()
                    if not gone or not self._acting(body[gone.end():], names):
                        continue
                caller = re.search(rf"({_PATH.pattern})\s*$", _lead(b, box))
                if _EACH.search(b[:box + 1][-40:]) and _EACH.search(b[:box + 1][-40:]).end() == len(b[:box + 1][-40:]) \
                        or caller and _GLOBAL.sub("", re.sub(r"\s+", "", caller.group(1))) in helpers:
                    continue
            odd, ran = True, ran or not self._stored(b, start)       # 어디로 갔는지 모르는 함수(돌려줌·setTimeout·then …)
        seen: Dict[str, int] = {}
        for m in _PATH.finditer(b):
            path = _GLOBAL.sub("", re.sub(r"\s+", "", m.group(0)))
            actor = self._actor(path, names)
            if not actor or path.split(".")[0] in _KEYWORDS and path not in names:
                continue
            before, after = _lead(b, m.start()).rstrip(), b[m.end():m.end() + 300].lstrip()
            if re.search(r"\b(?:let|var)$", before) and after[:1] in (";", ",") or self._kept_global(b, m.start(), m.end()):
                continue                                             # let press; … press = … / Object.assign(globalThis, {press})
            twin = self._whole_value(b, m.start(), m.end())
            if twin == path or twin and path in names and twin in names:
                continue                                             # globalThis.press = press
            if after[:1] == ":" and before[-1:] in ("{", ","):
                continue                                             # 칸 이름
            sets = _ASSIGN.match(b, m.end())
            if sets and _GLOBAL.sub("", re.sub(r"\s+", "", b[sets.end():_expression_end(b, sets.end())])) == path:
                continue
            if sets or re.search(r"\bfunction\s*\*?$|\bclass$", before):
                seen[path] = seen.get(path, 0) + 1
                fresh = next((x for x in made.get(path, ()) if x[0] >= m.start() or x[3]), None)
                inside = before.endswith(")") or _around(b, m.start()) >= 0
                if path in old and inside and not (fresh and self.bodies.get(path) == (fresh[1], fresh[2])) and not (sets and sets.group(1)):
                    odd = True                                       # 갈림길 안에서 다른 함수로 바꿨을 수 있다
                if path != actor and path in names or path in names or path in made or any(n.startswith(path + ".") for n in made):
                    continue
                odd = True
            elif _CALL.match(b, m.end()) and path in names and not before.endswith("new"):
                late = [x for x in made.get(path, ()) if x[0] > m.start()]
                if late and not _in_function(b, m.start()) or any(x[3] for x in late):
                    odd = ran = True                                 # 만들기 전에 불렀다
            elif re.search(r"(?:\btypeof|!)$", before) or re.match(r"(?:[!=]==?|&&|\?(?!\.))", after) or self._printed(b, m.start()) \
                    or before.endswith("if (") or before.endswith("if(") and after[:1] == ")":
                continue                                             # 있는지 보기만 했다
            elif before[-1:] in ("(", ",") and after[:1] in (",", ")") and path in names and self._handed(b, m.start(), helpers):
                continue                                             # 함수째 넘김 - 부르는 쪽이 푼다(못 풀면 UNREAD)
            else:
                odd, ran = True, ran or not self._stored(b, m.start())
        reached = [b] + [js.blank(x[1]) for n, x in self.bodies.items() if n in names]
        if any(re.search(r"\bthrow\b", x) for x in reached) and any(re.search(r"\bcatch\b", x) for x in reached):
            odd = True                                               # 던지고 잡았으면 어디까지 돌았는지 모른다
        for n in {x for _s, _e, params, _b in literals for x in _names_in(params)} | set(
                re.findall(rf"\b(?:const|let|var)\s+({_NAME})\s+(?:of|in)\b", b)):
            if n in seen:
                seen[n] += 1
        if any(count > 1 for count in seen.values()):
            odd = True                                               # 같은 이름을 두 번 정했다 - 어느 것인지 모른다
        for m in re.finditer(r"\bPromise\s*\.\s*\w+\s*\(", b):
            inside = code[m.end():js._close_paren(b, m.end() - 1) - 1]
            if len([p for p in self._paths(inside) if p in names or p.startswith("sky.")]) > 1:
                odd = True                                           # 한꺼번에 시작했다 - 순서를 모른다
        every = [*self.bodies.items(), *((n, (x[1], x[2])) for n, items in made.items() for x in items)]
        unread = [(n, ("x", "x.y = 0")) for n in names if n not in dict(every) and not n.endswith(".*")]       # 몸통을 모르면 고친다고 본다
        for name, (params, body) in every + unread:
            if any(_changed(js.blank(body), p) for p in _names_in(params)) \
                    and re.search(rf"(?<![\w$.]){re.escape(name)}\s*\([^)]*(?<![\w$.'\"]){_NAME}\s*[,)]", b):
                odd = True                                           # 넘긴 배열·객체를 고치는 함수
        if not odd:
            return None
        lost = self._bound(code, b, names, bool(aliased)) | {n for n in made if self._actor(n, names)} \
            | {n for n, _s, _e in classes if n + ".*" in names}
        outside = b
        for start, end, _p, _b in literals:
            outside = outside[:start] + " " * (end - start) + outside[end:]
        used = any(self._actor(_GLOBAL.sub("", re.sub(r"\s+", "", m.group(0))), _Names(names | lost))
                   and re.match(r"\s*(?:\?\.\s*)?[(\[`]", outside[m.end():]) for m in _PATH.finditer(outside))
        return lost, ran or used

    @staticmethod
    def _stored(b: str, at: int) -> bool:
        """at의 함수·이름을 변수나 묶음에 담기만 했나(함수 몸통 안이면 그 함수를 불러야 돈다)."""
        box = _around(b, at)
        if _in_function(b, at) or box >= 0 and b[box] == "{" and re.search(r"\bclass\b[^{};=()]*$", _lead(b, box)):
            return True
        while box >= 0 and (b[box] == "{" and re.search(r"[=:(,\[]\s*$", b[:box]) or b[box] == "["
                            or b[box] == "(" and re.search(r"(?:=|\|\||\?\?|\bObject\s*\.\s*assign)\s*$", b[:box])):
            at, box = box, _around(b, box)
        lead = b[box + 1:at]
        lead = lead[max(lead.rfind(";"), lead.rfind("\n")) + 1:]
        return bool(re.search(r"(?<![=!<>])=(?![=>])|\bObject\s*\.\s*assign\s*$", lead))

    def _printed(self, b: str, at: int) -> bool:
        box = _around(b, at)
        while box >= 0:
            owner = re.search(rf"({_PATH.pattern})\s*$", _lead(b, box))
            if b[box] == "(" and owner:
                return bool(_PRINTS.match(owner.group(1))) and not re.match(r"Object\s*\.\s*assign", owner.group(1))
            box = _around(b, box)
        return False

    @staticmethod
    def _handed(b: str, at: int, helpers) -> bool:
        box = _around(b, at)
        owner = re.search(rf"({_PATH.pattern})\s*$", _lead(b, box)) if box >= 0 and b[box] == "(" else None
        return bool(owner) and (_GLOBAL.sub("", re.sub(r"\s+", "", owner.group(1))) in helpers or bool(_EACH_PATH.search(owner.group(1))))

    def _bound(self, code: str, b: str, names, aliased: bool) -> set:
        """조작 함수가 든 값을 받은 이름들: const {hit} = tools · tools = {hit} · Object.assign(globalThis, {hit: …})."""
        out = set()
        for m in re.finditer(r"(?:\?\?|\|\|)?=(?![=>])", b):
            if b[m.start() - 1:m.start()] in ("=", "!", "<", ">"):
                continue
            value = code[m.end():_expression_end(b, m.end())]
            if not self._acting(value, names) and not (aliased and re.search(r"\bsky\b", value)):
                continue
            k = len(b[:m.start()].rstrip())
            if b[k - 1:k] in ("}", "]"):
                start = _around(b, k - 1)
                left = b[start:k]
                if b[k - 1:k] == "]" and re.search(rf"({_PATH.pattern})\s*$", b[:start]):
                    left = re.search(rf"({_PATH.pattern})\s*$", b[:start]).group(1).split(".")[0]      # m['a'] = hit
                out |= set(_names_in(left))
            else:
                left = re.search(rf"({_PATH.pattern})$", b[:k])
                if left:
                    out.add(_GLOBAL.sub("", re.sub(r"\s+", "", left.group(1))))
        for m in re.finditer(r"\bObject\s*\.\s*assign\s*\(", b):
            inside = code[m.end():_js()._close_paren(b, m.end() - 1) - 1]
            if self._acting(inside, names):
                out |= set(_names_in(re.sub(r"=>[^,]*", "", inside)))
        return {n for n in out if n and n not in ("sky", "globalThis", "window", "self") and not n.startswith("sky.")}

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
            if self._left:                              # return을 지났다: 뒤는 돌지 않았거나, 돌았는지 모른다
                if self._left == "maybe":
                    self._left, self._unsure = None, self._unsure + 1
                    out.append(UNSURE_OPEN + self._run(code[i:], stack, helper) + UNSURE_CLOSE)
                    self._left, self._unsure = "maybe", self._unsure - 1
                self._folded = True
                break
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
                inside, left = code[e:close - 1], self._left
                handed = [self._known(_GLOBAL.sub("", x.strip())) for x in js.split_top(inside)]
                if any(n and self._name_acts(n) for n in handed):       # keys.forEach(hit) - 함수째 넘겼다
                    inside = "0" + UNREAD
                out.append(self._perhaps(inside, stack, True))
                self._left = left                       # 넘긴 함수 안의 return은 그 함수만 끝낸다
                i = close - 1
                continue
            path = re.sub(r"\s+", "", m.group("path"))
            first = path.split(".", 1)[0]
            if first in _KEYWORDS:
                e = s + len(first)
                left = self._left
                done = self._keyword(code, b, s, e, first, stack, helper)
                if first == "class" or done and _in_function(b, s):
                    self._left = left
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
                if assign.group(1) and self._known(name):
                    end = _expression_end(b, assign.end())      # hit ??= … - 이미 있어 새로 만들지 않았다
                else:
                    end = self._assignment(code, b, name, assign.end(), stack)
                if end is not None:
                    upto(s)
                    out.append("0")
                    i = end
                    continue
            if call and s and branch_before(b, s):
                end = max(_expression_end(b, s), e)
                upto(s)
                out.append(self._perhaps(code[s:end], stack, helper))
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

    def _perhaps(self, code: str, stack: Tuple[str, ...], helper: bool) -> str:
        """했는지 모르는 갈래. 셀에 바로 적은 것은 값이 그대로 있어 MAYBE(확인 필요), 줄임 함수·되풀이 안이면 UNSURE(변환 불가)."""
        self._unsure += 1
        if self._unsure > MAX_NESTED:
            raise RecursionError                # else if 수백 개 - 겹칠 때마다 글 전체를 다시 훑어 몇십 초가 걸린다
        text = self._run(code, stack, helper)
        self._unsure -= 1
        return UNSURE_OPEN + text + UNSURE_CLOSE if helper else MAYBE_OPEN + text + MAYBE_CLOSE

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

    def _define(self, name: str, params: str, body: str, stack: Tuple[str, ...] = ()):
        self.bodies[name] = (params, body)
        # 무엇을 하는 함수인지만 본다. 몸통은 아직 돌지 않았다 - 그 안에서 정한 이름과 return은 남기지 않는다.
        kept, left, unsure = (dict(self.bodies), dict(self.summaries), dict(self.arrays)), self._left, self._unsure
        self._left, self._unsure = None, 0
        kinds = self.summarize(self._run(body, stack + (name,), True))[:8]
        self._left, self._unsure = left, unsure
        self._restore(kept)
        self.summaries.pop(name, None)
        if kinds:
            self.summaries[name] = kinds
            while len(self.summaries) > 200:
                del self.summaries[next(iter(self.summaries))]

    def _known(self, name: str) -> Optional[str]:
        """기억한 이름. 안을 못 푼 묶음(class로 만든 것)은 '이름.*' 하나로 적어 둔다."""
        if name in self.bodies or name in self.summaries:
            return name
        while "." in name:
            name = name.rsplit(".", 1)[0]
            if name + ".*" in self.summaries:
                return name + ".*"
        return None

    def _restore(self, kept, only=None):
        for known, old in zip((self.bodies, self.summaries, self.arrays), kept):
            for name in [n for n in {*known, *old} if only is None or n.split(".", 1)[0] in only]:
                if name in old:
                    known[name] = old[name]
                else:
                    known.pop(name, None)

    def _forget(self, name: str):
        for known in (self.bodies, self.summaries):
            for key in [k for k in known if k == name or k.startswith(name + ".")]:
                del known[key]

    def _assignment(self, code: str, b: str, name: str, at: int, stack: Tuple[str, ...] = ()) -> Optional[int]:
        """이름 = 함수·함수 묶음·다른 이름. 기억했으면 끝 위치, 보통 값이면 None(원래 글을 그대로 읽는다)."""
        made = self._function(code, b, at)
        if made:
            self._forget(name)
            self._define(name, made[0], made[1], stack)
            return made[2]
        end = _expression_end(b, at)
        value = _GLOBAL.sub("", code[at:end].strip())
        if value == name:
            return end                                  # globalThis.press = press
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
                self._define(f"{name}.{key}", made[0], made[1], stack)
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
        # 이 글에서 한 번만 정하고 고치지 않은 배열만 믿는다. 갈림길 안에서 정했거나 모르는 함수에 넘긴 것은 바뀌었을 수 있다.
        n, rest = re.escape(name), b[end:]
        if value.startswith("[") and "(" not in _js().blank(value) and not self._unsure and not _changed(rest, name) \
                and len(re.findall(rf"(?<![\w$.]){n}\s*=(?![=>])|\b(?:const|let|var)\s+{n}\b(?!\s*=)|[(,]\s*{n}\s*(?:,[^()]*)?\)\s*=>", b)) == 1 \
                and all(self._printed(rest, m.start(1)) for m in re.finditer(rf"[(,]\s*({n})\s*[,)]", rest)):
            self.arrays[name] = value
        return None

    def _body_acts(self, name: str) -> bool:
        """몸통이나 몸통이 부르는 함수에 화면 조작이 있나(폴더를 뒤지는 되부름까지 화면 조작으로 세지 않게)."""
        body = self.bodies.get(name, ("", ""))[1]
        words = set(_PATH.findall(body))
        return self._name_acts(name) or self.acts(plain_members(body, last=True)) \
            or any(k in words and self._name_acts(k) for k in self.summaries)

    def _name_acts(self, name: str) -> bool:
        return any(self._kind_acts(kind) for kind in self.summaries.get(name, ()))

    def _kind_acts(self, kind: str) -> bool:
        if kind not in self._acting_kinds:
            self._acting_kinds[kind] = self.acts(kind + "()")
        return self._acting_kinds[kind]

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
        body = rename_locals(body, self._mark)
        if any(self._known(n) for n in _names_in(params)):
            return before + (UNREAD if self._body_acts(name) else "0")      # 매개변수가 다른 함수 이름을 가린다
        args = [self.arrays.get(a, a) for a in args]
        values: Dict[str, str] = {}
        spread = next((k for k, a in enumerate(args) if a.startswith("...")), None)
        for k, param in enumerate(js.split_top(params)):
            param = param.strip()
            if spread is not None and k >= spread:
                break                                   # hit(...keys): 어느 칸에 무엇이 갔는지 모른다
            if param.startswith("..."):
                values[param[3:].strip()] = "[" + ",".join(args[k:]) + "]"
                break
            self._bind(param, args[k] if k < len(args) else None, values, stack)
        blanked = js.blank(body)
        own = {g for m in re.finditer(rf"\b(?:const|let|var|class|function)\b\s*\*?\s*({_NAME})", blanked) for g in m.groups()}
        kept, left = (dict(self.bodies), dict(self.summaries), dict(self.arrays)), self._left
        self.arrays, self._left = {}, None
        body = self._substitute(body, values)
        chosen = _choose(body)
        self._folded = self._folded or chosen != body
        inside = self._run(chosen, stack + (name,), True)
        self._left = left
        self._restore(kept, own)
        self.arrays = {n: v for n, v in kept[2].items() if not re.search(rf"(?<![\w$.]){re.escape(n)}(?![\w$])", blanked)}
        return f"{before}(;{inside};)"

    def _bind(self, pattern: str, value: Optional[str], values: Dict[str, str], stack: Tuple[str, ...] = ()):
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
                    self._bind((m.group(2) or m.group(1)) + (m.group(3) or ""), given.get(m.group(1)), values, stack)
            return
        if pattern.startswith("[") and pattern.endswith("]"):
            if not (value.startswith("[") and value.endswith("]")):
                return
            items = _js().split_top(value[1:-1])
            for k, part in enumerate(_js().split_top(pattern[1:-1])):
                if part.strip() and not part.strip().startswith("..."):
                    self._bind(part.strip(), items[k].strip() if k < len(items) else None, values, stack)
            return
        if not _IDENT.fullmatch(pattern):
            return
        made = self._function(value, _js().blank(value), 0)
        if made:
            fresh = f"__fn{self._mark()}"
            self._define(fresh, made[0], made[1], stack)
            value = fresh
        elif "(" in _js().blank(value):
            value = "__value__"                         # 부른 결과 - 값은 모른다(부름 자체는 앞에 적었다)
        elif not (_LITERAL.match(value) or value[:1] in "{[" or _PATH.fullmatch(value)):
            value = f"({value})"
        values[pattern] = value

    def _hands_to_changer(self, b: str, name: str) -> bool:
        """이 배열·객체를 고치는(또는 무엇을 하는지 모르는) 함수에 넘기나."""
        for m in re.finditer(rf"(?<![\w$.]){re.escape(name)}(?=\s*[,)])", b):
            box = _around(b, m.start())
            owner = re.search(rf"({_PATH.pattern})\s*(?:\?\.\s*)?$", _lead(b, box)) if box >= 0 and b[box] == "(" else None
            path = _GLOBAL.sub("", re.sub(r"\s+", "", owner.group(1))) if owner else ""
            if not path or path.split(".")[0] in _KEYWORDS or re.match(r"(?:sky|cua|Array|Math|Number|Boolean)\b", path) or _PRINTS.match(path):
                continue
            params, body = self.bodies.get(path, ("x", "x.y = 0"))
            if any(_changed(_js().blank(body), p) for p in _names_in(params)):
                return True
        return False

    def _substitute(self, body: str, values: Dict[str, str]) -> str:
        js = _js()
        b = js.blank(body)
        # 넘긴 글에 든 이름을 몸통이 새로 정하면(안쪽 함수의 매개변수 등) 끼워 넣은 자리에서 다른 값이 된다.
        inner = {d[0] for d in _declared(b)} | {n for m in re.finditer(rf"({_NAME}|\([^()]*\))\s*=>", b) for n in _names_in(m.group(1))}
        for name, value in list(values.items()):
            text = " ".join(self.bodies.get(value, (value,)))
            if inner & {p.split(".", 1)[0] for p in _PATH.findall(js.blank(text))}:
                values = {**values, name: "sky.helper" if value.startswith("__fn") and self._name_acts(value) else "__value__"}
        # 몸통에서 다시 정하는 이름은 넘긴 값 그대로가 아니다. 바꾸지 않으면 '모르는 값'으로 남는다.
        safe = {}
        for name, value in values.items():
            n = re.escape(name)
            changed = re.search(rf"(?<![\w$.]){n}\s*(?:\*\*|<<|>>|\?\?|&&|\|\||[-+*/%&|^])?=(?![=>])|(?<![\w$.]){n}\s*(?:\+\+|--)"
                                rf"|(?:\+\+|--)\s*{n}\b|\b(?:const|let|var|function|class)\s+{n}\b|(?<![\w$.]){n}\s*=>|[(,]\s*{n}\s*(?:,[^()]*)?\)\s*=>"
                                rf"|\b(?:const|let|var)\s*[\[{{][^=;]*(?<![\w$.]){n}(?![\w$])[^=;]*=|\bcatch\s*\(\s*{n}\b", b)
            if not changed and not _changed(b, name) and not (value[:1] in ("[", "{") and self._hands_to_changer(b, name)):
                safe[name] = value
        if not safe:
            return body
        return _replace_names(body, b, lambda name, _at: safe.get(name), lambda value, at: _member(value, body, b, at))

    # ------------------------------------------------------------ 반복·갈림길
    def _keyword(self, code, b, s, e, word, stack, helper) -> Optional[Tuple[str, int]]:
        js = _js()
        if word in ("async", "function"):
            m = re.compile(rf"(?:async\s+)?function\b\s*\*?\s*({_NAME})\s*\(").match(b, s)
            made = self._function(code, b, s) if m else None
            if made:
                self._forget(m.group(1))
                self._define(m.group(1), made[0], made[1], stack)
                return "0", made[2]
            return None
        if word == "return" and helper:
            if _in_function(b, s):
                return None
            end = _expression_end(b, e) if re.match(r"[ \t]*[^\s;}]", b[e:]) else e
            text = self._run(code[e:end], stack, helper)
            self._left = "maybe" if self._unsure else "sure"
            return f"return {text};", end
        if word == "try":
            # finally는 return 뒤에도 돈다. try…catch를 먼저 읽고, 거기서 끝났어도 finally의 조작은 뒤에 붙인다.
            p, last = _skip(b, e), e
            while b[p:p + 1] == "{":
                last = js._close_paren(b, p)
                after = re.compile(r"\s*catch\s*(?:\([^()]*\)\s*)?(?=\{)").match(b, last)
                if not after:
                    break
                p = after.end()
            fin = re.compile(r"\s*finally\s*(?=\{)").match(b, last)
            if not fin or last == e:
                return None
            text = self._run(code[s:last], stack, helper)
            left, self._left = self._left, None
            end = js._close_paren(b, fin.end())
            text += "\n" + self._run(code[fin.end() + 1:end - 1], stack, helper) + "\n"
            self._left = self._left or left
            return text, end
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
            return code[s:start] + self._perhaps(code[start:end], stack, True), end
        if word == "if":
            p = _skip(b, e)
            if b[p:p + 1] != "(":
                return None
            start = js._close_paren(b, p)
            end = _statement_end(b, start)
            other = _skip(b, end)
            has_else = bool(re.match(r"else\b", b[other:other + 5]))
            last = _statement_end(b, other + 4) if has_else else end
            truth = _truth(code[p + 1:start - 1])
            head = f";{self._run(code[p + 1:start - 1], stack, helper)};"
            if truth is not None:
                self._folded = True
                chosen = code[start:end] if truth else code[other + 4:last] if has_else else ""
                return f"{head}{self._run(chosen, stack, helper)};", last
            yes, one = self._perhaps(code[start:end], stack, helper), self._left
            self._left = None
            no = self._perhaps(code[other + 4:last], stack, helper) if has_else else ""
            self._left = one or self._left
            return f"{head}{yes};{no};", last
        if word in ("switch", "catch"):
            p = b.find("{", e)
            if p < 0:
                return None
            end = js._close_paren(b, p)
            return code[s:p] + self._perhaps(code[p + 1:end - 1], stack, helper), end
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
        inner = js.blank(body)
        escapes = re.search(r"\b(?:break|continue|return)\b", inner)
        moved = re.match(rf"\s*(?:let|var)\s+({_NAME})\s*=", head)      # 도는 횟수를 세는 변수를 몸통에서도 고친다
        if moved and re.search(rf"(?<![\w$.]){re.escape(moved.group(1))}\s*(?:[-+*/%]?=(?![=>])|\+\+|--)|(?:\+\+|--)\s*{re.escape(moved.group(1))}\b", inner):
            turns = None
        self._looped += len(turns or ())
        if turns is None or escapes or len(turns) > MAX_TURNS or self._looped > MAX_LOOPED:
            return f";{self._run(head, stack, True) if '(' in js.blank(head) else ''};{self._perhaps(body, stack, True)};", end
        out = []
        self._folded = self._folded or not turns
        for pattern, value in turns:
            values: Dict[str, str] = {}
            self._bind(pattern, value, values, stack)
            turn = self._substitute(rename_locals(_inner(body), self._mark), values)
            self._folded = self._folded or _choose(turn) != turn
            out.append(self._run(_choose(turn), stack, True))
            if self._size > MAX_OUTPUT:
                return UNREAD, end
        return ";" + ";".join(out) + ";", end

    def _turns(self, head: str) -> Optional[List[Tuple[str, str]]]:
        """글자 그대로 적힌 되풀이만: [(변수, 값)…]."""
        m = re.match(r"\s*(?:const|let|var)\s+(.+?)\s+of\s+(.+?)\s*$", head, re.S)
        if m:
            pattern, source = m.group(1), m.group(2)
            source = self.arrays.get(source, source)
            text = re.fullmatch(r"""(?:\[\s*\.\.\.\s*)?((['"])(?:(?!\2)[^\\])*\2)(?:\s*\]|\s*\.split\(\s*(?:''|"")\s*\))?""", source, re.S)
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
        if ch == "}" and not depth and b[k:k + 40].lstrip()[:1] not in (".", "[", "=", "!", "?", "&", "|", "<", ">"):
            return k                                        # { … } 블록 뒤에 세미콜론 없이 이어진 문장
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
    if value is None or value is _UNDEFINED:
        return "object" if value is None else "undefined"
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
        return True, None if text == "null" else _UNDEFINED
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
        (known_a, a), (known_b, c) = _value(m.group(1)), _value(m.group(3))
        # null == undefined, 5 == '5'처럼 느슨한 비교가 갈리는 값은 짐작하지 않는다.
        if known_a and known_b and (len(m.group(2)) == 3 or type(a) is type(c)):
            same = type(a) is type(c) and a == c
            return same if m.group(2)[0] == "=" else not same
        return None
    if text.startswith("!"):
        inner = _truth(text[1:])
        return None if inner is None else not inner
    if text[:1] in ("[", "{") and _js()._close_paren(b, 0) == len(text):
        return True
    m = re.fullmatch(r"(\[.*\])\s*\.\s*includes\s*\((.*)\)", text, re.S)
    if m and _js()._close_paren(b, 0) == m.end(1):                # ['Enter', 'Tab'].includes('a')
        items, (known, want) = [_value(x) for x in _js().split_top(m.group(1)[1:-1])], _value(m.group(2))
        return any(type(v) is type(want) and v == want for _k, v in items) if known and all(k for k, _v in items) else None
    known, value = _value(text)
    return (value is not _UNDEFINED and bool(value)) if known else None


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
        elif ch in (";", "\n", "{", UNSURE_OPEN, UNSURE_CLOSE, MAYBE_OPEN, MAYBE_CLOSE):
            return False
        elif ch == "?" and b[k + 1:k + 2] != "." and "?" not in (b[k + 1:k + 2], b[k - 1:k]):
            return True
        elif b[k - 1:k + 1] in ("&&", "||", "??"):
            return True
        k -= 1
    return False
