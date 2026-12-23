# SPDX-FileCopyrightText: 2026 ORNel
# SPDX-License-Identifier: GPL-3.0-only
"""Codex js 셀 코드 → 화면 조작 호출. 4.1 발견(sources.CodexSource)과 4.2 IR(ir.codex.CodexAdapter)이 같이 쓴다.

**변수 이름이 아니라 '어디서 왔나'와 '무엇을 하나'로 고른다.** Codex는 버전마다 화면 조작 API의 모양이 달랐다
(실측, 이 PC의 기록 0.142~0.162):
  - sky.*                  데스크톱 조작(0.147·0.160)
  - cua.getApp({windowId}) 데스크톱 앱 변수(0.166). 그 변수의 click([x,y],{screenshotId})·pressKey·paste·typeText·
                           getScreenshot은 sky와 같은 데스크톱 조작이다. 메서드 이름이 탭과 겹쳐(pressKey 등)
                           만든 곳을 먼저 본다. cua.listWindows·listApps·computer.launch_app도 데스크톱이다
  - cua.*                  탭 관리(createBrowserTab·getTab·getBrowser·getState)(0.153~0.162)
  - tab.*                  옛 전역 탭
  - <아무 이름>.*           cua.createBrowserTab()·getTab()·browser.newPage()·browser.tabs.new()로 받은 탭.
                           앞 셀에서 globalThis에 담아 뒤 셀들에서 쓴다 - 그래서 세션 안에서 셀을 넘어 기억한다
  - agent.browsers.getDefault()·getForUrl()  새 버전의 '브라우저' 객체(iab 등). 그 아래 tabs.new()가 탭을 주고,
                           documentation()·capabilities.*·tabs.list()·user.openTabs()는 읽기다(실측 0.162)
  - <탭>.playwright.<대상>(…).<동작>(…)   Playwright 대상(getByRole·getByText·locator…)과 동작(click·fill…).
                           대상만 변수에 담아 두고(const btn = …) 뒤에서 btn.click() 하기도 한다
그 밖의 변수는 탭으로 '확인'될 때만 센다: X.playwright를 쓰거나, 탭에만 있는 메서드(getAXState 등)를 부르는 경우.
일반 JS(document·Math·JSON·nodeRepl·배열 메서드)는 화면 조작이 아니다.

Codex가 스스로 만든 줄임 함수(hitCalc('8') 같은 것, 0.179)는 codex_helpers가 먼저 풀어 놓는다. 했는지·몇 번 했는지 모르는
조작은 짐작하지 않고 '<갈래>.repeat', 풀지 못한 함수는 'sky.helper'라는 모르는 동작으로 남긴다(검토에서 변환 불가).

상태(state)는 변수 이름 목록과 줄임 함수의 동작 종류뿐이다(4.1이 커서 파일에 저장한다 - 페이지 글자·입력값은 넣지 않는다).
대상의 실제 이름(역할 이름·글자)은 4.2가 메모리에서만 쓰는 memory 사전에 둔다.
"""

from __future__ import annotations

import json
import re
from typing import Any, Dict, List, Optional, Tuple

from . import codex_helpers

QUOTES = "'\"`"
_IDENT = re.compile(r"[A-Za-z_$][\w$]*")
_REGEX_BEFORE = set("(,=:[!&|?{};+-*%<>~^")
_REGEX_KEYWORDS = ("return", "typeof", "case", "in", "of", "void", "delete", "throw", "yield", "await")
_ASSIGN = re.compile(r"(?:(?:\b(?:const|let|var)\s+)|(?:\bglobalThis\s*\.\s*)|(?:\bwindow\s*\.\s*))?"
                     r"([A-Za-z_$][\w$]*)\s*=\s*(?:await\s+)?\(?\s*$")

CU_GLOBALS = ("sky", "cua")
LEGACY_TAB = "tab"
# 탭을 돌려주는 호출(받은 변수는 탭이다). getBrowser는 브라우저(그 아래 tabs.new()·newPage()가 탭을 준다).
TAB_FACTORIES = frozenset({"createBrowserTab", "getTab", "newPage", "newTab"})
BROWSER_FACTORIES = frozenset({"getBrowser"})
# 데스크톱 앱 변수를 돌려주는 호출과 그 변수의 메서드 → sky 이름(0.166 실측). 표에 없는 메서드는 해석 못 한 동작이 된다.
APP_FACTORIES = frozenset({"getApp"})
APP_METHODS = {"click": "click", "doubleClick": "double_click", "rightClick": "right_click", "pressKey": "press_key",
               "typeText": "type_text", "paste": "paste", "setValue": "type_text", "scroll": "scroll", "drag": "drag",
               "getAXState": "get_ax_state", "getScreenshot": "screenshot", "getAXStateAndScreenshot": "get_ax_state"}
APP_WITH_IMAGE = frozenset({"getScreenshot", "getAXStateAndScreenshot"})
CUA_DESKTOP = {"listWindows": "list_windows", "listApps": "list_apps"}
_POINT_LIST = re.compile(r"^\[\s*(-?\d+(?:\.\d+)?)\s*,\s*(-?\d+(?:\.\d+)?)\s*\]$")
# 탭에만 있는 메서드 - 이것을 부르는 변수는 만든 곳을 못 봤어도 탭이다(실측 기록의 탭 API).
TAB_SIGNATURE = frozenset({"getAXState", "getScreenshot", "markDeliverable", "setValue", "typeText", "pressKey",
                           "get_visible_dom", "domSnapshot"})
# 탭 아래 묶음 API(실측: tab.dev.logs()·tabC3.ax.get()·tab.capabilities.get()). 모두 읽기다 - 이 묶음을 부르는 변수도 탭이다.
TAB_READ_NAMESPACES = frozenset({"dev", "ax", "capabilities"})
# 이 중 '탭이다'의 표지로 쓰는 것. capabilities는 브라우저 객체(agent.browsers.*)에도 있어 표지로 쓰지 않는다
# (실측: browser.capabilities.get()을 보고 브라우저를 탭으로 잘못 묶어, 읽기가 '모르는 탭 동작'으로 세어졌다).
TAB_MARK_NAMESPACES = frozenset({"dev", "ax", "dom_cua", "cua"})
# 탭 아래 조작 묶음(실측: tab.dom_cua.get_visible_dom()·click(…)·keypress(…), tab.cua.click(…)·keypress(…)) - DOM 기반 조작.
# 인자 모양은 기록으로 확인하지 못했다 - 종류만 붙이고 대상·좌표는 채우지 않는다(변환에서 '대상 없음'이 된다).
DOM_CUA_KIND = {"click": "pointer.click", "keypress": "key.press", "type": "text.input", "scroll": "pointer.scroll"}
DOM_CUA_OBS = frozenset({"get_visible_dom"})
TAB_ACT_NAMESPACES = frozenset({"dom_cua", "cua"})
# 브라우저 객체의 읽기(실측). 여기 없는 브라우저 메서드는 '해석하지 못한 동작'으로 둔다.
BROWSER_READS = frozenset({"documentation", "capabilities.get", "capabilities.list", "tabs.list", "tabs.get",
                           "user.openTabs", "browsers.getDefault", "browsers.getForUrl", "browsers.get",
                           "browsers.list"})
# 화면 조작이 아닌 흔한 전역 - 탭으로 묶지 않는다.
NOT_CU = frozenset({"document", "window", "Math", "JSON", "console", "nodeRepl", "Promise", "Object", "Array",
                    "Number", "String", "Date", "globalThis", "require", "process", "fs", "path", "Buffer"})

# Playwright 대상 고르기(사슬 중간)
_BUILDERS = {"getByRole": "role", "getByText": "text", "getByLabel": "label", "getByTestId": "test_id",
             "getByPlaceholder": "placeholder", "getByAltText": "alt_text", "getByTitle": "title", "locator": "css"}
_REFINERS = frozenset({"nth", "first", "last", "filter", "frameLocator", "and", "or"})

# ── 사건 종류(IR 0.3). sky는 4.2 그대로 ─────────────────────────────────────────
SKY_KIND = {
    "click": "pointer.click", "double_click": "pointer.click", "right_click": "pointer.click",
    "type_text": "text.input", "type": "text.input", "paste": "text.input", "press_key": "key.press", "key": "key.press",
    "hotkey": "key.press", "scroll": "pointer.scroll", "drag": "pointer.drag", "launch_app": "app.open",
    "open_app": "app.open", "move": "pointer.move", "set_clipboard": "clipboard.write",
    # 번호로 고른 입력칸의 값을 통째로 바꾼다(sky.set_value({element_index, value})). 칸 입력이다.
    "set_value": "text.input",
}
SKY_OBS = {"get_window_state": "window_state", "list_windows": "window_list", "get_window": "window_list",
           "find_windows": "window_list", "list_apps": "app_list", "documentation": "docs",
           "screenshot": "screenshot", "get_app_state": "window_state", "get_ax_state": "window_state"}
TAB_KIND = {"goto": "browser.navigate", "reload": "browser.reload", "close": "browser.close",
            "click": "pointer.click", "fill": "text.input", "type": "text.input", "press": "key.press",
            "setValue": "text.input", "typeText": "text.input", "pressKey": "key.press", "keypress": "key.press",
            "scroll": "pointer.scroll"}
TAB_OBS = {"getAXState": "browser.read", "screenshot": "screenshot", "getScreenshot": "screenshot",
           "url": "browser.read", "title": "browser.read", "content": "browser.read", "read": "browser.read",
           "getText": "browser.read", "evaluate": "browser.read", "evaluateAll": "browser.read",
           "get_visible_dom": "browser.read", "domSnapshot": "browser.read", "logs": "browser.read",
           "markDeliverable": "browser.read", "waitForLoadState": "browser.read", "waitForEvent": "browser.read",
           "waitForSelector": "browser.read", "waitForURL": "browser.read", "waitForNavigation": "browser.read",
           "expectNavigation": "browser.read", "bringToFront": "browser.read", "setViewportSize": "browser.read"}
CUA_KIND = {"scroll": "pointer.scroll", "drag": "pointer.drag"}
CUA_OBS = {"getTab": "window_state", "getBrowser": "window_state", "getState": "window_state",
           "rewriteDocumentation": "docs", "documentation": "docs"}
# 대상에 키 누르기(.press)는 '그 요소에 포커스 + 키'다. 지금 커서 위치 키 단계로 옮기면 엉뚱한 곳에 누른다 -
# 해석하지 못한 동작(browser.press)으로 둔다. type·pressSequentially(덧붙여 치기)는 mode로 갈라 둔다.
LOCATOR_KIND = {"click": "pointer.click", "dblclick": "pointer.click", "fill": "text.input",
                "type": "text.input", "pressSequentially": "text.input", "press": "browser.press"}
LOCATOR_OBS = frozenset({"innerText", "textContent", "innerHTML", "getAttribute", "isVisible", "isHidden",
                         "isEnabled", "isDisabled", "isChecked", "isEditable", "count", "allTextContents",
                         "allInnerTexts", "inputValue", "boundingBox", "screenshot", "evaluate", "evaluateAll",
                         "waitFor", "all", "elementHandle", "elementHandles", "scrollIntoViewIfNeeded"})


# ── 코드 다루기 ────────────────────────────────────────────────────────────────
def blank(code: str) -> str:
    """문자열·템플릿·정규식·주석의 **내용**을 공백으로 바꾼다. 길이·위치는 그대로라 원래 코드와 위치가 맞는다
    (사슬은 지운 코드에서 찾고, 인자의 글자 값은 원래 코드의 같은 자리에서 읽는다)."""
    out = list(code)
    i, n = 0, len(code)
    prev = ""            # 직전의 의미 있는 글자(정규식인지 나눗셈인지 가르기)
    prev_word = ""

    def fill(a, b):
        for k in range(a, min(b, n)):
            if out[k] != "\n":
                out[k] = " "

    while i < n:
        c = code[i]
        if c in QUOTES:
            j = i + 1
            while j < n:
                if code[j] == "\\":
                    j += 2
                    continue
                if code[j] == c or (c != "`" and code[j] == "\n"):
                    break
                j += 1
            fill(i + 1, j)
            prev, prev_word = '"', ""
            i = j + 1
            continue
        if c == "/" and i + 1 < n and code[i + 1] == "/":
            j = code.find("\n", i)
            j = n if j < 0 else j
            fill(i, j)
            i = j
            continue
        if c == "/" and i + 1 < n and code[i + 1] == "*":
            j = code.find("*/", i + 2)
            j = n if j < 0 else j + 2
            fill(i, j)
            i = j
            continue
        if c == "/" and (prev == "" or prev in _REGEX_BEFORE or prev_word in _REGEX_KEYWORDS):
            j, in_class = i + 1, False
            while j < n and code[j] != "\n":
                if code[j] == "\\":
                    j += 2
                    continue
                if code[j] == "[":
                    in_class = True
                elif code[j] == "]":
                    in_class = False
                elif code[j] == "/" and not in_class:
                    break
                j += 1
            fill(i + 1, j)
            i = j + 1
            while i < n and code[i].isalpha():
                i += 1
            prev, prev_word = '"', ""
            continue
        if not c.isspace():
            if c.isalnum() or c in "_$":
                m = _IDENT.match(code, i) if not c.isdigit() else None
                if m:
                    prev_word = m.group(0)
                    prev = "a"
                    i = m.end()
                    continue
                prev_word = ""
                prev = "a"
            else:
                prev, prev_word = c, ""
        i += 1
    return "".join(out)


def _close_paren(code: str, i: int) -> int:
    """code[i] == '(' 의 짝 ')' 다음 위치."""
    depth, p = 0, i
    while p < len(code):
        ch = code[p]
        if ch in "([{":
            depth += 1
        elif ch in ")]}":
            depth -= 1
            if depth == 0:
                return p + 1
        p += 1
    return len(code)


def chains(blanked: str) -> List[Tuple[str, int, List[Tuple[str, bool, int, int]]]]:
    """'식별자(.멤버 | .메서드(…))+' 사슬. (뿌리, 뿌리 위치, [(이름, 불렀나, 인자 시작, 인자 끝)])."""
    out = []
    code = blanked
    for m in _IDENT.finditer(code):
        s = m.start()
        if s > 0 and (code[s - 1].isalnum() or code[s - 1] in "_$"):
            continue
        k = s - 1
        while k >= 0 and code[k] in " \t\r\n":
            k -= 1
        if k >= 0 and code[k] == "." and not code.startswith("...", max(0, k - 2)):
            continue
        root = m.group(0)
        i = m.end()
        segs = []
        while True:
            j = i
            while j < len(code) and code[j] in " \t\r\n":
                j += 1
            if j < len(code) and code[j] == "?" and code.startswith("?.", j):
                j += 1
            if j < len(code) and code[j] == "." and not code.startswith("...", j):
                mm = _IDENT.match(code, j + 1)
                if not mm:
                    break
                name, i = mm.group(0), mm.end()
                k2 = i
                while k2 < len(code) and code[k2] in " \t":
                    k2 += 1
                if k2 < len(code) and code[k2] == "(":
                    end = _close_paren(code, k2)
                    segs.append((name, True, k2 + 1, end - 1))
                    i = end
                else:
                    segs.append((name, False, -1, -1))
                continue
            break
        if segs:
            out.append((root, s, segs))
    return out


def split_top(s: str, sep: str = ",") -> List[str]:
    out, depth, cur, quote = [], 0, "", None
    i = 0
    while i < len(s):
        ch = s[i]
        if quote:
            cur += ch
            if ch == "\\" and i + 1 < len(s):
                cur += s[i + 1]
                i += 2
                continue
            if ch == quote:
                quote = None
            i += 1
            continue
        if ch in QUOTES:
            quote = ch
        elif ch in "([{":
            depth += 1
        elif ch in ")]}":
            depth -= 1
        if ch == sep and depth == 0:
            out.append(cur)
            cur = ""
        else:
            cur += ch
        i += 1
    if cur.strip():
        out.append(cur)
    return out


def literal(v: str) -> Dict[str, Any]:
    v = v.strip()
    if re.fullmatch(r"-?\d+(\.\d+)?", v):
        return {"literal": float(v) if "." in v else int(v)}
    if len(v) >= 2 and v[0] == v[-1] and v[0] in QUOTES and "${" not in v:
        body = v[1:-1]
        try:
            body = json.loads('"' + body.replace('"', '\\"').replace("\\'", "'") + '"')
        except ValueError:
            pass
        return {"literal": body}
    if v in ("true", "false"):
        return {"literal": v == "true"}
    return {"expr": v[:80]}


def parse_args(text: str) -> Tuple[Dict[str, Any], List[Dict[str, Any]]]:
    """인자 글 → ({키: literal|expr}, [위치 인자]). 첫 인자가 { … }면 키 인자로 본다."""
    text = text.strip()
    args: Dict[str, Any] = {}
    positional: List[Dict[str, Any]] = []
    if not text:
        return args, positional
    parts = split_top(text)
    for idx, part in enumerate(parts):
        p = part.strip()
        if p.startswith("{") and p.endswith("}"):
            # {modifiers} 줄임 표기와 {...opts}는 값은 모르지만 칸은 있다('...' 칸). undefined는 없는 칸과 같다.
            for key, val in (codex_helpers.properties(p) or {}).items():
                if val != "undefined":
                    args.setdefault(key, literal(val))
            if idx == 0 and len(parts) == 1:
                continue
        positional.append(literal(p))
    return args, positional


def lit(args: Dict[str, Any], *keys):
    for k in keys:
        v = args.get(k)
        if isinstance(v, dict) and "literal" in v:
            return v["literal"]
    return None


# ── 셀 읽기 ───────────────────────────────────────────────────────────────────
def new_state() -> Dict[str, List[str]]:
    return {"tabs": [], "browsers": [], "locators": [], "apps": [], "helpers": {}}


class CellReader:
    """세션 하나의 셀들을 차례로 읽는다. state(이름 목록)는 셀을 넘어 이어지고, 4.1은 그것을 커서에 저장한다.
    memory(대상 변수 → 대상)는 4.2만 쓴다(메모리)."""

    def __init__(self, state: Optional[Dict[str, List[str]]] = None, keep_targets: bool = False):
        self.state = state if state is not None else new_state()
        for key in ("tabs", "browsers", "locators", "apps"):
            self.state.setdefault(key, [])
        self.helpers = codex_helpers.Expander(self.state.setdefault("helpers", {}), self._acts, self._kinds)
        self.keep_targets = keep_targets
        self.memory: Dict[str, Optional[Dict[str, Any]]] = {}
        self.app_windows: Dict[str, Any] = {}       # 앱 변수 → 창 번호(메모리. 셀을 넘어 쓴다)

    def _bind(self, key: str, name: str):
        if name and name not in NOT_CU and name not in self.state[key]:
            self.state[key].append(name)
            if len(self.state[key]) > 200:
                del self.state[key][0]

    def read(self, code: str) -> List[Dict[str, Any]]:
        """코드 순서대로 화면 조작 호출 목록. 호출: {family, method, args, positional, element?, complex?}.
        family: sky | cua | tab | locator."""
        if not isinstance(code, str) or not code:
            return []
        return self._read(self.helpers.expand(code))

    def _aside(self, text: str) -> List[Dict[str, Any]]:
        """기억을 바꾸지 않고 읽어 본다(줄임 함수 몸통이 무엇을 하나)."""
        reader = CellReader({k: list(v) for k, v in self.state.items() if k != "helpers"})
        return reader._read(text)

    def _acts(self, text: str) -> bool:
        return any(kind_of(c)[0] == "action" for c in self._aside(text))

    def _kinds(self, text: str) -> List[str]:
        out: List[str] = []
        for c in self._aside(text):
            kind = f"{'sky' if c['family'] == 'sky' else LEGACY_TAB}.{c['method']}"
            if kind not in out and (kind.startswith("sky.") or kind_of(c)[0] == "action"):
                out.append(kind)
        return out

    def _read(self, code: str) -> List[Dict[str, Any]]:
        code = codex_helpers.spread_objects(codex_helpers.plain_members(code, last=True))
        b = blank(code)
        found = chains(b)
        # 앱 변수는 탭과 메서드 이름이 겹치므로 탭 표지보다 먼저 가린다.
        for root, s, segs in found:
            if root == "cua" and segs[0][1] and segs[0][0] in APP_FACTORIES:
                name = self._assigned_name(b, s)
                if name:
                    self._bind("apps", name)
                    if name in self.state["tabs"]:
                        self.state["tabs"].remove(name)
        # 먼저 이 셀 안의 탭 표지를 모은다(같은 셀 위쪽에서 만든 탭을 아래에서 쓰기 전에 썼을 수도 있다).
        for root, _s, segs in found:
            if root in NOT_CU or root in CU_GLOBALS or root in self.state["apps"]:
                continue
            if segs[0][0] == "playwright" and not segs[0][1]:
                self._bind("tabs", root)
            elif segs[0][1] and segs[0][0] in TAB_SIGNATURE:
                self._bind("tabs", root)
            elif (len(segs) >= 2 and not segs[0][1] and segs[0][0] in TAB_MARK_NAMESPACES and segs[1][1]
                  and root not in self.state["browsers"]):
                self._bind("tabs", root)
        calls: List[Dict[str, Any]] = []
        unsure, at = 0, 0
        for root, s, segs in found:
            unsure += b.count(codex_helpers.UNSURE_OPEN, at, s) - b.count(codex_helpers.UNSURE_CLOSE, at, s)
            at = s
            for call in self._chain(code, b, root, s, segs):
                if "..." in call["args"] and call["family"] == "sky" and kind_of(call)[0] == "action":
                    # {x, y, ...opts}: opts가 무엇을 바꿨는지 모른다(누른 횟수·보조키). 적힌 값만 믿지 않는다.
                    call = {"family": "sky", "method": "helper", "args": {}, "positional": []}
                if unsure and kind_of(call)[0] == "action":
                    # 했는지·몇 번 했는지 모른다. 한 번 한 것으로 옮기면 조용히 틀린다.
                    call = {"family": "sky" if call["family"] == "sky" else "tab", "method": "repeat", "args": {}, "positional": []}
                calls.append(call)
        return calls

    def _assigned_name(self, b: str, s: int) -> Optional[str]:
        m = _ASSIGN.search(b[max(0, s - 120):s])
        return m.group(1) if m else None

    def _chain(self, code, b, root, s, segs):
        tabs, browsers, locators = self.state["tabs"], self.state["browsers"], self.state["locators"]
        name = self._assigned_name(b, s)

        def args_of(seg):
            return parse_args(code[seg[2]:seg[3]]) if seg[1] else ({}, [])

        if root == "sky":
            seg = next((g for g in segs if g[1]), None)
            if seg is None:
                return []
            a, p = args_of(seg)
            return [{"family": "sky", "method": seg[0], "args": a, "positional": p}]
        if root in self.state["apps"]:
            return self._app_call(code, root, segs)
        if root == "cua":
            seg = next((g for g in segs if g[1]), None)
            if seg is None:
                return []
            if segs[0][0] == "computer" and not segs[0][1]:      # cua.computer.launch_app(…)
                a, p = args_of(seg)
                return [{"family": "sky", "method": seg[0], "args": a, "positional": p}]
            if seg[0] in CUA_DESKTOP:
                a, p = args_of(seg)
                return [{"family": "sky", "method": CUA_DESKTOP[seg[0]], "args": a, "positional": p}]
            if seg[0] in APP_FACTORIES:
                a, _p = args_of(seg)
                window = lit(a, "windowId", "window", "id")
                if name:
                    self.app_windows[name] = window
                return [{"family": "sky", "method": "get_window",
                         "args": {"id": {"literal": window}} if window is not None else {}, "positional": []}]
            if name and seg[0] in TAB_FACTORIES:
                self._bind("tabs", name)
            elif name and seg[0] in BROWSER_FACTORIES:
                self._bind("browsers", name)
            a, p = args_of(seg)
            return [{"family": "cua", "method": seg[0], "args": a, "positional": p}]
        if root == "agent" and segs[0] == ("browsers", False, -1, -1) and len(segs) >= 2 and segs[1][1]:
            # agent.browsers.getDefault() / getForUrl(…) → 브라우저 객체
            if name:
                self._bind("browsers", name)
            a, p = args_of(segs[1])
            return [{"family": "browser", "method": f"browsers.{segs[1][0]}", "args": a, "positional": p}]
        if root in browsers:
            # browser.newPage() / browser.tabs.new() → 탭
            called = [g for g in segs if g[1]]
            if called and (called[0][0] in TAB_FACTORIES or (called[0][0] == "new" and segs[0][0] == "tabs")):
                if name:
                    self._bind("tabs", name)
                return [{"family": "cua", "method": "createBrowserTab", "args": {}, "positional": []}]
            if not called:
                return []
            path = [g[0] for g in segs[:segs.index(called[0]) + 1]]
            a, p = args_of(called[0])
            return [{"family": "browser", "method": ".".join(path)[:60], "args": a, "positional": p}]
        if root == LEGACY_TAB or root in tabs:
            if segs[0][0] == "playwright" and not segs[0][1]:
                return self._playwright(code, root, segs[1:], name)
            if not segs[0][1] and len(segs) >= 2 and segs[1][1]:
                # 탭 아래 묶음: tab.dev.logs() → 메서드 "dev.logs"(무엇인지는 kind_of가 정한다)
                a, p = args_of(segs[1])
                return [{"family": "tab", "method": f"{segs[0][0]}.{segs[1][0]}", "args": a, "positional": p}]
            seg = segs[0] if segs[0][1] else None
            if seg is None:
                return []
            if name and seg[0] in TAB_FACTORIES:
                self._bind("tabs", name)
            a, p = args_of(seg)
            return [{"family": "tab", "method": seg[0], "args": a, "positional": p}]
        if root in locators:
            base = self.memory.get(root) if self.keep_targets else None
            complex_ = root not in self.memory or self.memory.get(root) is None
            return self._locator_tail(code, segs, base, complex_, name)
        return []

    def _app_call(self, code, root, segs):
        """데스크톱 앱 변수의 메서드 → sky 호출. click의 [x,y]는 x·y 칸으로 옮긴다."""
        seg = next((g for g in segs if g[1]), None)
        if seg is None:
            return []
        args, positional = parse_args(code[seg[2]:seg[3]])
        method = APP_METHODS.get(seg[0], seg[0])
        if seg[0] == "click":
            m = _POINT_LIST.match(str(positional[0].get("expr") or "")) if positional else None
            if m:
                args.setdefault("x", literal(m.group(1)))
                args.setdefault("y", literal(m.group(2)))
            if lit(args, "clickCount") == 2:
                method = "double_click"
        if seg[0] in APP_WITH_IMAGE:
            args["include_screenshot"] = {"literal": True}
        window = self.app_windows.get(root)
        if window is not None:
            args["window"] = {"literal": window}
        return [{"family": "sky", "method": method, "args": args, "positional": positional}]

    def _playwright(self, code, root, segs, name):
        """<탭>.playwright 다음 사슬. 대상 고르기면 대상 동작으로, 아니면 탭 수준 메서드로."""
        if not segs or not segs[0][1]:
            return []
        first = segs[0][0]
        if first in _BUILDERS or first in _REFINERS:
            return self._locator_tail(code, segs, None, False, name)
        a, p = parse_args(code[segs[0][2]:segs[0][3]])
        if first == "waitForTimeout":
            return [{"family": "tab", "method": "waitForTimeout", "args": a, "positional": p}]
        return [{"family": "tab", "method": first, "args": a, "positional": p}]

    def _locator_tail(self, code, segs, base, complex_, name):
        """대상 고르기 사슬을 따라 대상을 만들고, 끝의 동작을 하나 돌려준다. 동작이 없으면(대상만 만들어 담음) 기억만."""
        element = dict(base) if base else None
        complex_now = complex_
        i = 0
        while i < len(segs) and segs[i][1] and (segs[i][0] in _BUILDERS or segs[i][0] in _REFINERS):
            seg = segs[i]
            if seg[0] in _REFINERS or element is not None or complex_now:
                complex_now = True          # 두 번째 고르기·nth·first·filter - 지금 IR로 정확히 못 적는다
                element = None
            else:
                a, p = parse_args(code[seg[2]:seg[3]])
                element = _element(seg[0], a, p)
                if element is None:
                    complex_now = True
            i += 1
        if i >= len(segs) or not segs[i][1]:
            if name:
                self._bind("locators", name)
                self.memory[name] = element if not complex_now else None
            return []
        seg = segs[i]
        a, p = parse_args(code[seg[2]:seg[3]])
        call = {"family": "locator", "method": seg[0], "args": a, "positional": p, "complex": complex_now}
        if element is not None and not complex_now and self.keep_targets:
            call["element"] = element
        return [call]


def _element(builder: str, args: Dict[str, Any], positional: List[Dict[str, Any]]) -> Optional[Dict[str, Any]]:
    """Playwright 대상 → IR 0.2 대상 모양({by, role?, name?, value?, exact?}). 글자 그대로의 값일 때만."""
    by = _BUILDERS[builder]
    first = positional[0].get("literal") if positional and "literal" in positional[0] else None
    exact = lit(args, "exact")
    if by == "role":
        if not isinstance(first, str):
            return None
        el = {"by": "role", "role": first}
        if "name" in args:
            nm = lit(args, "name")
            if not isinstance(nm, str):
                return None             # 정규식·변수 이름 - 정확히 적을 수 없다
            el["name"] = nm
        if isinstance(exact, bool):
            el["exact"] = exact
        return el
    if not isinstance(first, str):
        return None
    el = {"by": by, "value": first}
    if isinstance(exact, bool):
        el["exact"] = exact
    return el


# ── 호출 → 사건 종류 ───────────────────────────────────────────────────────────
def kind_of(call: Dict[str, Any]) -> Tuple[str, str]:
    """(cls, kind). cls: action | observation | control. 모르는 탭·대상 메서드는 action(화면을 바꿀 수 있다고 본다)."""
    fam, m = call["family"], call["method"]
    if fam == "sky":
        if m in SKY_OBS:
            return "observation", SKY_OBS[m]
        return "action", SKY_KIND.get(m, f"sky.{m}"[:40])
    if fam == "cua":
        if m == "createBrowserTab":
            return "control", "browser.new_page"
        if m in CUA_OBS:
            return "observation", CUA_OBS[m]
        return "action", CUA_KIND.get(m, f"cua.{m}"[:40])
    if fam == "browser":
        if m in BROWSER_READS:
            return "observation", "window_state" if m.startswith("browsers.") else "browser.read"
        return "action", f"browser.{m}"[:40]           # 모르는 브라우저 메서드(예: tabs.finalize) - 해석 못 한 동작
    if fam == "tab":
        if "." in m:
            ns, sub = m.split(".", 1)
            if ns in TAB_READ_NAMESPACES:
                return "observation", "browser.read"
            if ns in TAB_ACT_NAMESPACES:
                if sub in DOM_CUA_OBS:
                    return "observation", "browser.read"
                if sub in DOM_CUA_KIND:
                    return "action", DOM_CUA_KIND[sub]
            return "action", f"tab.{m}"[:40]        # 모르는 묶음(예: keyboard·mouse) - 해석하지 못한 동작으로 둔다
        if m == "waitForTimeout":
            return "control", "wait"
        if m in TAB_OBS:
            return "observation", TAB_OBS[m]
        return "action", TAB_KIND.get(m, f"tab.{m}"[:40])
    if m in LOCATOR_OBS:
        return "observation", "browser.read"
    return "action", LOCATOR_KIND.get(m, f"browser.{m}"[:40])


# 페이지 안 코드 실행(evaluate). 0.3까지는 읽기(browser.read)로만 봤다 - 화면·상태를 바꿀 수 있어 IR 0.4에서는
# op=script(효과 모름)로 둔다. kind는 그대로 둬서 4.3 변환(관찰로 건너뜀)은 바뀌지 않는다.
SCRIPT_METHODS = frozenset({"evaluate", "evaluateAll", "evaluateHandle"})


def op_of(call: Dict[str, Any]) -> str:
    """IR 0.4 op: act | observe | control | script."""
    if call["family"] in ("tab", "locator") and call["method"] in SCRIPT_METHODS:
        return "script"
    return {"action": "act", "observation": "observe", "control": "control"}[kind_of(call)[0]]


def tool_name(call: Dict[str, Any]) -> str:
    """사건의 tool 칸. 변수 이름은 넣지 않는다(탭은 늘 'tab', 대상 동작은 'playwright')."""
    fam = {"locator": "playwright"}.get(call["family"], call["family"])
    return f"{fam}.{call['method']}"[:60]
