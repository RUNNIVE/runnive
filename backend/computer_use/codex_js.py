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

import hashlib
import json
import re
from functools import lru_cache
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
               "typeText": "type_text", "paste": "paste", "setValue": "set_value", "scroll": "scroll", "drag": "drag",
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
DOM_CUA_KIND = {"click": "pointer.click", "keypress": "key.press", "type": "text.input", "scroll": "pointer.scroll",
                "drag": "pointer.drag", "paste": "text.input"}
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
            "scroll": "pointer.scroll", "drag": "pointer.drag", "paste": "text.input"}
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
# 화면을 조작하는 메서드 이름. 누구의 메서드인지 모르는 채 이 이름으로 부른 자리는 빠뜨리지 않고 알린다(_loose_acts).
ACT_NAMES = frozenset({*TAB_KIND, *LOCATOR_KIND, *APP_METHODS, *SKY_KIND, "check", "uncheck", "setChecked", "selectOption", "hover", "tap",
                       "clear", "focus", "blur", "wheel", "down", "up", "setInputFiles", "dispatchEvent", "dragTo", "dragAndDrop", "insertText", "goBack", "goForward"}) - {
    "close", "key", "move", "getAXState", "getScreenshot", "getAXStateAndScreenshot"}
_LOOSE = re.compile(r"\.\s*(" + "|".join(sorted(ACT_NAMES | {"evaluate", "evaluateAll", "evaluateHandle"}, key=len, reverse=True))
                    + r")\s*(?:\?\.\s*)?\(")
_IN_PAGE = re.compile(r"\b(?:evaluate\w*|waitForFunction|addInitScript)\s*\(")     # 이 안의 코드는 페이지에서 돈다
_LISTS = r"(?:\[|new\s+(?:Array|\w+Array|Map|Set)\b|Array\b|Buffer\b)"
_SAFE_CALLERS = re.compile(r"(?:nodeRepl|console|JSON|Object|String|Boolean|Promise|cua|agent|expect|if|while|for|switch|return|catch)\b")


# ── 코드 다루기 ────────────────────────────────────────────────────────────────
@lru_cache(maxsize=1024)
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
        # 따옴표로 시작하고 끝나는 덧셈식도 있다. 식의 일부만 글자로 옮기지 않는다.
        body = v[1:-1]
        if v[0] in re.sub(r"\\.", "", body):
            return {"expr": v[:80]}
        try:
            if v[0] == '"':
                body = json.loads(v)
            else:
                body = re.sub(r'\\.|"', lambda m: {'"': '\\"', "\\'": "'", "\\\x60": "\x60"}.get(m[0], m[0]), body)
                body = json.loads('"' + body.replace("\n", "\\n").replace("\r", "\\r").replace("\t", "\\t") + '"')
        except ValueError:
            return {"expr": v[:80]}
        return {"literal": body}
    if v in ("true", "false"):
        return {"literal": v == "true"}
    if v.startswith("[") and v.endswith("]"):
        # 좌표·경로·키 배열만 해석한다. 변수나 식이 한 곳이라도 섞이면 통째로 모름이다.
        try:
            data = json.loads(re.sub(r'([{,]\s*)([xy])\s*:', r'\1"\2":', v))
            if isinstance(data, list):
                return {"array": data}
        except (ValueError, RecursionError):
            if re.fullmatch(r"\[\s*'[\w]+'(?:\s*,\s*'[\w]+')*\s*\]", v):
                return {"array": re.findall(r"'(\w+)'", v)}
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


_STEP = r"(?:\s*\??\.\s*[A-Za-z_$][\w$]*|\s*(?:\?\.)?\[[^\[\]]*\])"
_SET = re.compile(rf"(?<![\w$.])([A-Za-z_$][\w$]*{_STEP}*)\s*(\*\*|<<|>>>?|\?\?|&&|\|\||[-+*/%&|^])?=(?![=>])|([\]}}])\s*=(?![=>])")
_CHANGE = re.compile(rf"(?<![\w$.])([A-Za-z_$][\w$]*{_STEP}*?)\s*(?:\??\.\s*(?:pop|shift|unshift|splice|reverse|sort|copyWithin)\s*\(|\+\+|--)"
                     rf"|(?:\+\+|--)\s*([A-Za-z_$][\w$]*)|\b(?:Object\s*\.\s*assign\s*\(|delete\s)\s*([A-Za-z_$][\w$]*{_STEP}*)"
                     r"|\b(?:const|let|var)\s+([A-Za-z_$][\w$]*)\s+(?:of|in)\b")
_LOCAL = re.compile(r"[^.\[]*\$\d+(?![\w$])")       # codex_helpers.rename_locals가 붙인 이름
_VALUE_PATH = re.compile(r"[A-Za-z_$][\w$]*(?:\.[A-Za-z_$][\w$]*|\[(?:\w+|'[^']*'|\"[^\"]*\")\])*")
_ID_TEST = re.compile(r"^\(?(\w+)\)?=>\(?\1\.id===?(\d+)\)?$")


class Values:
    """이름(state, state.window, ws[0])이 지금 담은 값의 열쇠. 새로 담을 때마다 열쇠가 바뀐다 - 옛 창으로 보내지 않게(2027-01-01).
    '#id:3'은 창 번호, 'find:…'(목록에서 고른 하나)·'list:…'(고른 목록)은 조건의 지문이다(같은 조건이면 같은 열쇠)."""

    def __init__(self):
        self.keys: Dict[str, str] = {}
        self.same: Dict[str, str] = {}          # 창 상태의 열쇠.window → 그 상태를 찍은 창의 열쇠
        self.finds: Dict[str, Tuple[str, List[Any]]] = {}       # find 열쇠 → ("any"|"all", 창에 있어야 하는 글·정규식)
        self._count = 0

    def fresh(self, name: str) -> str:
        self._count += 1
        return f"{name}#{self._count}"

    def put(self, name: str, key: Optional[str] = None):
        inside = max(name.rfind("."), name.rfind("["))
        if inside > 0:
            self.change(name[:inside])          # state.window = … - state를 담은 다른 이름도 함께 바뀐다
        self.drop(name)
        self.keys[name] = key or self.fresh(name)

    def change(self, name: str):
        """담은 것(배열·객체)의 속이 바뀌었다. 같은 것을 담은 이름은 모두 모르는 값이 된다."""
        held, key = self.keys.get(name, name), self.fresh(name)
        for known in {name, *(n for n, k in self.keys.items() if k == held or k.startswith((held + ".", held + "[")))}:
            self.drop(known)
            self.keys[known] = key

    def drop(self, name: str):
        for known in [k for k in self.keys if k.startswith((name + ".", name + "["))]:
            del self.keys[known]

    def key(self, text: str) -> str:
        """값 글자 → 열쇠. 이름이 아닌 식은 고른 조건이거나, 늘 새것(모르는 값)이다."""
        text = text.strip()
        while text.startswith("(") and _close_paren(blank(text), 0) == len(text):
            text = text[1:-1].strip()
        text = re.sub(r"^await\s+", "", text)
        path = re.sub(r"\s+|\?(?=\.)", "", text)
        path = re.sub(r"\.(?=\[)", "", path)
        path = re.sub(r"^globalThis\.|^window\.(?!id$|title$|app$)", "", path)
        if not _VALUE_PATH.fullmatch(path):
            return self._picked(text) or self.fresh("")
        path = re.sub(r"\[(?:'([^']*)'|\"([^\"]*)\")\]", lambda m: "." + (m[1] or m[2] or ""), path)
        path = re.sub(r"\[([A-Za-z_$]\w*)\]", lambda m: f"[{self.keys.get(m[1], m[1])}]", path)
        head = path
        while head and head not in self.keys:
            head = head[:max(head.rfind("."), head.rfind("["), 0)]
        out = self.keys[head] + path[len(head):] if head else path
        out = self.same.get(out, out)
        return out if out.startswith("#id:") else re.sub(r"(?<=.)\.id$", "", out)

    def _picked(self, text: str) -> Optional[str]:
        """….find(w => w.title.includes('메모장')) - 조건에 글자 그대로의 값만 있으면 그 조건이 열쇠다."""
        b = blank(text).rstrip()
        first = re.search(r"\)\s*\[\s*0\s*\]$", b)
        if first:
            b = b[:first.start() + 1]
        m = re.search(r"\.\s*(find|filter)\s*\($", b[:codex_helpers._around(b, len(b) - 1) + 1]) if b.endswith(")") else None
        if not m or first and m.group(1) == "find":
            return None
        text, one = text[:len(b)], m.group(1) == "find" or bool(first)
        test = text[m.end():-1]
        named = _ID_TEST.match(re.sub(f"[\\s{codex_helpers.UNSURE_OPEN}-{codex_helpers.MAYBE_CLOSE}]+", "", test))
        if named and one:
            return "#id:" + named.group(2)
        shown = re.sub(r"\.\s*[A-Za-z_$][\w$]*", "", blank(test))
        names = {n for n in _IDENT.findall(shown) if n not in ("true", "false", "RegExp", "async")}
        if len(names) > 1 or "=>" not in shown:
            return None                         # 바깥 변수로 고른 창 - 그 값은 기록에 없다
        key = hashlib.sha256(re.sub(r"\s+", "", test).encode()).hexdigest()[:16]
        marks: List[Any] = []
        for q in re.finditer(r"'((?:[^'\\\n]|\\.)*)'|\"((?:[^\"\\\n]|\\.)*)\"|`([^`$\\]*)`|(?<=[(=>&|])\s*/((?:[^/\\\n]|\\.)+)/[a-z]*", test):
            if q.group(4):
                try:
                    marks.append(re.compile(q.group(4), re.I))
                except re.error:
                    return ("find:" if one else "list:") + key
            else:
                marks.append(next(g for g in q.groups()[:3] if g is not None).lower())
        if marks and all(marks) and not re.search(r"!|\?(?!\.)", shown):
            self.finds[key] = ("any" if "||" in shown else "all", marks)
        return ("find:" if one else "list:") + key


class CellReader:
    """세션 하나의 셀들을 차례로 읽는다. state(이름 목록)는 셀을 넘어 이어지고, 4.1은 그것을 커서에 저장한다.
    memory(대상 변수 → 대상)는 4.2만 쓴다(메모리)."""

    def __init__(self, state: Optional[Dict[str, List[str]]] = None, keep_targets: bool = False):
        self.state = state if state is not None else new_state()
        for key in ("tabs", "browsers", "locators", "apps"):
            self.state.setdefault(key, [])
        self.helpers = codex_helpers.Expander(self.state.setdefault("helpers", {}), self._acts, self._kinds,
                                              lambda: tuple(tuple(self.state[k]) for k in ("tabs", "browsers", "locators", "apps")))
        self.keep_targets = keep_targets
        self.values = Values()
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
        calls = self._read(self.helpers.expand(code))
        if self.helpers.unexplained(code, sum(kind_of(c)[0] == "action" for c in calls)):
            calls.append({"family": "sky", "method": "helper", "args": {}, "positional": []})
        for key in ("tabs", "browsers", "locators", "apps"):        # 줄임 함수 안에서만 쓴 이름(btn$12)은 셀을 넘지 않는다
            self.state[key][:] = [n for n in self.state[key] if "$" not in n or not _LOCAL.match(n)]
        for known in (self.memory, self.app_windows, self.values.keys):
            for name in [n for n in known if "$" in n and _LOCAL.match(n)]:
                del known[name]
        return calls

    def _aside(self, text: str) -> List[Dict[str, Any]]:
        """기억을 바꾸지 않고 읽어 본다(줄임 함수 몸통이 무엇을 하나)."""
        reader = CellReader({k: list(v) for k, v in self.state.items() if k != "helpers"})
        return reader._read(text, follow=False)

    def _acts(self, text: str) -> bool:
        roots = ("sky", "cua", "agent", LEGACY_TAB, "playwright", *(n for k in ("tabs", "browsers", "locators", "apps") for n in self.state[k]))
        if not any(n in text for n in roots) and not _LOOSE.search(text):
            return False
        return any(kind_of(c)[0] == "action" for c in self._aside(text))

    def _kinds(self, text: str) -> List[str]:
        out: List[str] = []
        for c in self._aside(text):
            kind = f"{'sky' if c['family'] == 'sky' else LEGACY_TAB}.{c['method']}"
            if kind not in out and (kind.startswith("sky.") or kind_of(c)[0] == "action"):
                out.append(kind)
        return out

    def _read(self, code: str, follow: bool = True) -> List[Dict[str, Any]]:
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
        read, explained = [], set()
        flow = self._flow(code, b) if follow else lambda _at: None
        for root, s, segs in found:
            flow(s)
            got = self._chain(code, b, root, s, segs)
            if got or root in NOT_CU:
                explained.update(seg[2] for seg in segs)
            for call in got if follow else ():
                self._window_of(call, code, b, root, s)
            read.append((s, got))
        flow(len(b) + 1)
        read = sorted(read + self._loose_acts(code, b, explained), key=lambda x: x[0])
        unsure, maybe, at = 0, 0, 0
        for s, got in read:
            unsure += b.count(codex_helpers.UNSURE_OPEN, at, s) - b.count(codex_helpers.UNSURE_CLOSE, at, s)
            maybe += b.count(codex_helpers.MAYBE_OPEN, at, s) - b.count(codex_helpers.MAYBE_CLOSE, at, s)
            at = s
            for call in got:
                if "..." in call["args"] and call["family"] == "sky" and kind_of(call)[0] == "action":
                    # {x, y, ...opts}: opts가 무엇을 바꿨는지 모른다(누른 횟수·보조키). 적힌 값만 믿지 않는다.
                    call = {"family": "sky", "method": "helper", "args": {}, "positional": []}
                if unsure and kind_of(call)[0] == "action":
                    # 했는지·몇 번 했는지 모른다. 한 번 한 것으로 옮기면 조용히 틀린다.
                    call = {"family": "sky" if call["family"] == "sky" else "tab", "method": "repeat", "args": {}, "positional": []}
                elif maybe and kind_of(call)[0] == "action":
                    call["maybe"] = True            # if (…) 안에 바로 적은 조작. 했는지는 기록의 코드만으로 모른다
                calls.append(call)
        return calls

    # ---- 마지막 관문: 조작하는 자리는 확정한 동작이나 '해석하지 못한 동작' 가운데 하나가 된다
    def _loose_acts(self, code: str, b: str, explained: set) -> List[Tuple[int, List[Dict[str, Any]]]]:
        """사슬로 읽지 못한 조작 자리(2027-01-01). 누구의 메서드인지 몰라도 조작 이름으로 불렀거나(p.getByLabel(…).fill(…),
        el('저장').click(), (await x.all())[1].click()), 탭·대상·앱을 모르는 함수에 넘겼으면 알린다. 전에는 말없이 빠졌다."""
        held = {n for k in ("tabs", "locators", "apps") for n in self.state[k]}
        if not held and not self.state["browsers"] and not re.search(r"\b(?:sky|cua|playwright)\b", b):
            return []                           # 화면 조작을 한 적 없는 세션의 보통 코드
        pages = [(m.end(), _close_paren(b, m.end() - 1)) for m in _IN_PAGE.finditer(b)]
        lost = {"family": "sky", "method": "helper", "args": {}, "positional": []}
        out = []
        for m in _LOOSE.finditer(b):
            if m.end() in explained or any(lo <= m.start() < hi for lo, hi in pages) or self._plain_owner(b, m.start(), m.group(1)):
                continue
            script = m.group(1).startswith("evaluate")
            out.append((m.start(), [{"family": "tab", "method": m.group(1), "args": {}, "positional": []} if script else dict(lost)]))
        for name in held:
            for m in re.finditer(rf"(?<![\w$.]){re.escape(name)}(?![\w$])(?:\s*\??\.\s*playwright\b)?(?=\s*[,)}}\]])", b):
                if not any(lo <= m.start() < hi for lo, hi in pages) and self._handed_out(b, m.start(), m.end()):
                    out.append((m.start(), [dict(lost)]))
        for m in re.finditer(r"([{]([^{}]*)[}])\s*=\s*(?:globalThis\s*\.\s*)?([A-Za-z_$][\w$]*)\s*(?:\??\.\s*playwright\s*)?(?=[;,\n)]|$)", b):
            if m.group(3) in held and ACT_NAMES & set(_IDENT.findall(m.group(2))):
                out.append((m.start(), [dict(lost)]))               # const {click} = app
        return out

    @staticmethod
    def _plain_owner(b: str, dot: int, method: str) -> bool:
        """점 앞이 배열 같은 보통 값인가: [1, 2].fill(0), new Array(3).fill(''), rows.fill(0)."""
        lead = b[:dot].rstrip().rstrip("?").rstrip()
        if lead[-1:] in QUOTES:
            return True
        if lead[-1:] in (")", "]"):
            box = codex_helpers._around(b, len(lead) - 1)
            before = b[max(0, box - 200):box].rstrip()
            return before[-1:] not in (")", "]") and not re.search(r"[\w$]$", before) and b[box] == "[" \
                or bool(re.search(r"\b(?:\w*Array|Array\s*\.\s*\w+|Buffer\s*\.\s*\w+|Map|Set|split|map|slice|concat)$", before))
        root = re.search(r"([A-Za-z_$][\w$]*)(?:\s*\??\.\s*[A-Za-z_$][\w$]*)*$", lead[-200:])
        if not root:
            return False
        return root.group(1) in NOT_CU or method in ("fill", "clear") and bool(
            re.search(rf"(?<![\w$.]){re.escape(root.group(0))}\s*=\s*{_LISTS}", b))

    @staticmethod
    def _handed_out(b: str, start: int, end: int) -> bool:
        box = codex_helpers._around(b, start)
        while box >= 0 and b[box] in "[{":
            box = codex_helpers._around(b, box)
        if box < 0:
            return False
        caller = re.search(r"([A-Za-z_$][\w$]*(?:\s*\??\.\s*[A-Za-z_$][\w$]*)*)\s*$", b[max(0, box - 200):box])
        after = b[_close_paren(b, box):]
        return bool(caller) and not _SAFE_CALLERS.match(caller.group(1)) and not re.match(r"\s*(?:=>|\{)", after) \
            and not re.search(r"\bfunction\s*$", b[max(0, box - 200):box][:caller.start()])

    # ---- 이름에 담은 값을 따라간다
    def _flow(self, code: str, b: str):
        """부르면(자리) 그 자리까지의 대입을 반영한다. 했는지 모르는 갈래에서 바꾼 이름은 갈래가 끝나면 모르는 값이 된다."""
        values, todo = self.values, []          # (반영할 자리, 순서, 할 일)
        self._given: List[Tuple[int, int, str, str]] = []        # (대입 시작, 끝, 이름, 새 열쇠)

        def norm(path):
            path = re.sub(r"\s+|\?(?=[.\[])", "", path)
            path = re.sub(r"\[(?:'([^']*)'|\"([^\"]*)\")\]", lambda m: "." + (m[1] or m[2] or ""), path)
            return re.sub(r"\.(?=\[)|^globalThis\.|^window\.(?=\w)", "", path)

        doubt = list(re.finditer(f"[{codex_helpers.UNSURE_OPEN}-{codex_helpers.MAYBE_CLOSE}]", b))
        spans, opened = [], []
        for m in doubt[int(b.startswith(codex_helpers.UNSURE_OPEN)):]:      # 셀을 통째로 감싼 것은 갈래가 아니다
            if m.group() in (codex_helpers.UNSURE_OPEN, codex_helpers.MAYBE_OPEN):
                opened.append(m.start())
            elif opened:
                spans.append((opened.pop(), m.start()))

        def later(at, name, work):
            """work를 at에서 한다. 갈래 안이면 갈래 끝에서 이름을 지운다."""
            inside = codex_helpers._in_function(b, at)
            todo.append((at, len(todo), (lambda: values.put(name)) if inside else work))
            closing = [hi for lo, hi in spans if lo < at <= hi]
            if closing:
                todo.append((max(closing), len(todo), lambda: (values.put(name), self._reset(name))))

        for m in _SET.finditer(b):
            end = codex_helpers._expression_end(b, m.end())
            value = code[m.end():end]
            if m.group(3):
                close = m.start(3)
                box = codex_helpers._around(b, close)
                if box < 0 or not re.search(r"(?:\b(?:const|let|var)|[(;,\n{}]|^)\s*$", b[max(0, box - 40):box]):
                    continue
                for part in split_top(code[box + 1:close]):
                    one = re.match(r"\s*([A-Za-z_$][\w$]*)\s*(?::\s*([A-Za-z_$][\w$]*))?\s*$", part) if m.group(3) == "}" else None
                    for name in codex_helpers._pattern_names(b[box] + part + m.group(3)):
                        todo.append((m.start(), len(todo), lambda name=name: self._reset(name)))
                        if one:
                            later(end, name, lambda name=name, k=one.group(1), v=value: values.put(name, values.key(v + "." + k)
                                                                                                 if _VALUE_PATH.fullmatch(v.strip()) else None))
                        else:
                            later(end, name, lambda name=name: values.put(name))
                continue
            name = norm(code[m.start(1):m.end(1)])
            fresh = values.fresh(name)
            self._given.append((m.start(), end, name, fresh))
            todo.append((m.start(), len(todo), lambda name=name: self._reset(name)))
            plain = not m.group(2) and not re.match(r"\s*(?:await\s+)?\(?\s*(?:sky|cua)\b", b[m.end():end])
            box = {}
            if plain:
                todo.append((m.end(), len(todo), lambda box=box, v=value: box.update(key=values.key(v))))
            later(end, name, lambda name=name, fresh=fresh, box=box: values.put(name, self._made.pop(fresh, None) or box.get("key") or fresh))
            twin = norm(value.strip())
            if not m.group(2) and _IDENT.fullmatch(twin) and "." not in name:
                later(end, name, lambda name=name, twin=twin: self._same_target(name, twin))
        for m in _CHANGE.finditer(b):
            raw = next(g for g in range(1, 5) if m.group(g))
            name = norm(code[m.start(raw):m.end(raw)])
            todo.append((m.start(), len(todo), lambda name=name: self._reset(name)))
            swap = raw == 4 or m.group(0).startswith(("++", "--")) or m.group(0).endswith(("++", "--"))
            later(m.end(), name, lambda name=name, work=values.put if swap else values.change: work(name))
        self._made: Dict[str, str] = {}         # 받은 변수의 새 열쇠 → 창 번호가 적힌 부름이면 그 번호
        todo.sort(key=lambda x: x[:2])
        done = [0]

        def upto(at):
            while done[0] < len(todo) and todo[done[0]][0] <= at:
                todo[done[0]][2]()
                done[0] += 1
        return upto

    def _same_target(self, name: str, twin: str):
        """box = btn - 같은 웹 대상을 담았다."""
        if self.memory.get(twin):
            self._bind("locators", name)
            self.memory[name] = self.memory[twin]

    def _reset(self, name: str):
        """다른 것을 담기 시작했다 - 전에 담았던 대상·앱 창은 이제 믿지 않는다."""
        if name in self.memory:
            self.memory[name] = None
        self.app_windows.pop(name, None)

    def _window_of(self, call: Dict[str, Any], code: str, b: str, root: str, s: int):
        """sky 부름에 어느 창인지의 열쇠(where)와 결과를 받은 변수의 열쇠(to)를 적는다."""
        if call["family"] != "sky":
            return
        given = next(((n, fresh) for lo, hi, n, fresh in reversed(self._given) if lo <= s < hi and ("." + n).endswith("." + str(call.get("to")))), None)
        args = call["args"]
        value = next((args[k] for k in ("window", "windowId", "window_id") if k in args), None)
        if isinstance(value, dict) and "expr" in value:
            call["where"] = self.values.key(value["expr"])
        elif isinstance(value, dict) and "literal" in value:
            call["where"] = f"#id:{value['literal']}"
        elif root in self.state["apps"]:
            call["where"] = self.values.key(root)
        if not given:
            call.pop("to", None)
            return
        call["to"] = given[1]
        wanted = args.get("id") if call["method"] == "get_window" else None
        if wanted:
            self._made[given[1]] = f"#id:{wanted['literal']}" if "literal" in wanted else self.values.key(wanted.get("expr") or "")
        elif call["method"] in ("get_window_state", "get_app_state", "get_ax_state") and call.get("where"):
            self.values.same[given[1] + ".window"] = call["where"]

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
            return [{"family": "sky", "method": seg[0], "args": a, "positional": p, **({"to": name} if name else {})}]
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
                return [{"family": "sky", "method": "get_window", "args": {"id": {"literal": window}} if window is not None else {
                    "id": v for v in [a.get("windowId") or a.get("window") or a.get("id")] if v}, "positional": [], **({"to": name} if name else {})}]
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
        if seg[0] in ("click", "doubleClick", "rightClick", "typeText", "setValue", "paste"):
            first = positional[0] if positional else {}
            pair = first.get("array")
            if pair and len(pair) == 2 and all(type(n) in (int, float) for n in pair):
                args.setdefault("x", {"literal": pair[0]})
                args.setdefault("y", {"literal": pair[1]})
            elif type(first.get("literal")) is int or "expr" in first and seg[0] in ("click", "doubleClick", "rightClick"):
                args.setdefault("element_index", first)
            if seg[0] in ("typeText", "setValue", "paste") and "element_index" in args and len(positional) > 1:
                args.setdefault("value", positional[1])
            if seg[0] == "click" and lit(args, "clickCount") == 2:
                method = "double_click"
        if seg[0] in APP_WITH_IMAGE:
            args["include_screenshot"] = {"literal": True}
        window = self.app_windows.get(root)
        if window is not None:
            args["window"] = {"literal": window}
        return [{"family": "sky", "method": method, "args": args, "positional": positional}]

    def _playwright(self, code, root, segs, name):
        """<탭>.playwright 다음 사슬. 대상 고르기면 대상 동작으로, 아니면 탭 수준 메서드로."""
        if len(segs) > 1 and not segs[0][1] and segs[1][1]:
            a, p = parse_args(code[segs[1][2]:segs[1][3]])          # tab.playwright.keyboard.press('Enter')
            return [{"family": "tab", "method": f"{segs[0][0]}.{segs[1][0]}", "args": a, "positional": p}]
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
