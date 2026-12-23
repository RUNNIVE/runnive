# SPDX-FileCopyrightText: 2026 ORNel
# SPDX-License-Identifier: GPL-3.0-only
"""🧩 앱 화면 요소 — Windows UI Automation(접근성)으로 창 안의 버튼·입력칸을 **이름으로** 찾는다.

좌표 대신 "단추 '보내기'"처럼 요소의 종류와 이름으로 찾아 누르거나 값을 넣는다. 창이 옮겨지거나 크기가
바뀌어도 같은 요소를 찾는다. 두 부분이 있다.

1. **기록 읽기**(`parse_codex_tree`): Codex 데스크톱 computer use는 화면을 이런 줄로 읽고
   (`294 콤보 상자 (settable, string) Message input`, `296 단추 Add context ID: base-ui-:r1g1:`)
   그 번호로 누른다(`sky.click({element_index: 294})`). 번호는 그 순간에만 맞으므로, 줄에서 종류·이름·ID를
   꺼내 다시 찾을 수 있는 모양으로 바꾼다. 파이썬만 쓴다(.NET 없이 시험할 수 있다).
2. **실행**(`locate`, `UiaBackend`): Windows에 들어 있는 System.Windows.Automation을 pythonnet으로 부른다.
   pythonnet은 pywebview가 이미 쓰는 것이라 **새 패키지가 아니다**(Ornel.spec hiddenimports의 clr).

**찾기 규칙 — 확실할 때만 누른다.**
- 저장하는 것은 종류(그 PC 언어의 이름, 예: "단추")·이름·ID(선택)다. 비교는 "종류 이름" 한 줄로 한다 -
  기록 줄에서 종류와 이름의 경계를 잘못 나눠도 같은 요소를 찾는다(종류가 "전환 버튼"처럼 두 낱말일 때).
- 같은 종류·이름이 여럿이면 ID가 같은 것만 남긴다. 그래도 여럿이면 화면에 보이는 것이 하나뿐일 때만 그것을
  쓰고, 아니면 **누르지 않고** '여러 개'로 실패한다. 위치로 고르지 않는다.
- ID만으로는 찾지 않는다(이름이 없는 요소만 예외). 웹 기술로 만든 앱의 ID(`base-ui-:r18k:`)는 앱을 켤 때마다
  바뀌는 값이라, ID만 맞는 엉뚱한 요소를 누를 수 있다.
- 값은 신원에 쓰지 않는다(입력칸 값은 쓰는 동안 바뀐다).

**한계(도움말에도 적는다).** 접근성 정보를 내놓지 않는 앱(게임, 직접 그리는 앱, tkinter 등)은 찾지 못한다.
크롬·Electron 앱은 처음 읽을 때 트리를 만드는 데 몇 초 걸릴 수 있다 - 그래서 기다리는 시간을 둔다.
관리자 권한으로 도는 앱은 Windows가 조작을 막는다.
"""

from __future__ import annotations

import re
import threading
import time
from typing import Any, Callable, Dict, List, Optional

# ── 1. 기록 읽기 ─────────────────────────────────────────────────────────────

# 접근성 '종류' 이름(LocalizedControlType). 기록 줄에서 종류와 이름을 나누는 데만 쓴다 - 실행 때의 비교는
# "종류 이름" 한 줄이라 여기 없는 종류도 찾을 수 있다. 긴 것부터 맞춘다("메뉴 항목"이 "메뉴"보다 먼저).
KNOWN_ROLES = tuple(sorted({
    # Windows 한국어 UIA 이름
    "단추", "분할 단추", "라디오 단추", "확인란", "콤보 상자", "편집", "하이퍼링크", "텍스트", "창", "그룹",
    "문서", "이미지", "메뉴", "메뉴 항목", "메뉴 모음", "목록", "목록 항목", "탭", "탭 항목", "트리", "트리 항목",
    "스크롤 막대", "슬라이더", "진행률 표시줄", "도구 모음", "상태 표시줄", "데이터 그리드", "데이터 항목",
    "머리글", "머리글 항목", "표", "제목 표시줄", "도구 설명", "스피너", "달력", "구분 기호", "창 영역",
    # 크롬·Electron이 직접 붙이는 한국어 이름(Codex 기록에서 본 것)
    "전환 버튼", "버튼", "영역", "그래픽", "탐색", "제목", "링크", "텍스트 필드", "검색 상자", "대화 상자",
    "목록 상자", "옵션", "기본", "배너", "양식", "섹션",
    # 영어
    "button", "split button", "radio button", "check box", "checkbox", "combo box", "edit", "hyperlink", "link",
    "text", "window", "pane", "group", "document", "image", "graphic", "menu", "menu item", "menu bar", "list",
    "list item", "tab", "tab item", "tree", "tree item", "scroll bar", "slider", "progress bar", "tool bar",
    "status bar", "data grid", "data item", "header", "header item", "table", "title bar", "tool tip",
    "spinner", "calendar", "separator", "toggle button", "heading", "navigation", "region", "dialog",
    "text field", "search box",
}, key=len, reverse=True))

_KNOWN_LOWER = frozenset(r.lower() for r in KNOWN_ROLES)
_LINE = re.compile(r"^(\t*)(\d+) (.*?)\s*$")
_TAIL = re.compile(r"^(?P<head>.*?)(?: Value: (?P<value>.*?))?(?: ID: (?P<id>.*?))?"
                   r"(?: Secondary Actions: (?P<sec>.*?))?$")
_FOCUS_TAIL = re.compile(r' Window: ".*", App: [^ ]*\.$')
_STATES = re.compile(r"^\(([a-z][a-z ,_-]*)\)\s*")
TRUNCATED = "..."


_LOCAL_ROLE = re.compile(r"^\(([^()]{1,30})\)(?:\s+|$)")


def split_role(head: str, localized: bool = False):
    """'콤보 상자 (settable, string) Message input' → ('콤보 상자', ['settable','string'], 'Message input').
    localized: Codex 0.179는 영어 종류 뒤에 이 PC 언어의 종류를 적는다('text field (편집) (settable, string) 이름').
    다시 찾을 때 견주는 것은 이 PC 언어의 종류라 그것을 쓴다."""
    head = head.strip()
    role = None
    lowered = head.lower()
    for known in KNOWN_ROLES:
        k = known.lower()
        if lowered == k or lowered.startswith(k + " "):
            role = head[:len(known)]
            break
    if role is None:
        role = head.split(" ", 1)[0]
    rest = head[len(role):].strip()
    local = _LOCAL_ROLE.match(rest) if localized else None
    if local and (local.group(1).lower() in _KNOWN_LOWER or not _STATES.match(rest)):
        role, rest = local.group(1), rest[local.end():].strip()
    states: List[str] = []
    m = _STATES.match(rest)
    if m:
        states = [s.strip() for s in m.group(1).split(",") if s.strip()]
        rest = rest[m.end():].strip()
    return role, states, rest


def _has_local_roles(lines: List[str]) -> bool:
    """종류를 두 번 적는 꼴인가: '15 button (단추) 저장'. 이름이 괄호로 시작하는 옛 꼴('단추 (주)회사')과 가른다."""
    for line in lines:
        m = _LINE.match(line)
        if not m:
            continue
        role, _states, rest = split_role(m.group(3))
        local = _LOCAL_ROLE.match(rest)
        if role.isascii() and role.lower() in _KNOWN_LOWER and local and local.group(1).lower() in _KNOWN_LOWER:
            return True
    return False


def parse_tree_line(line: str, localized: bool = False) -> Optional[Dict[str, Any]]:
    """기록의 한 줄 → {index, role, name, id, states}. 요소 줄이 아니면 None. 값(Value)은 버린다 -
    신원이 아니고, 입력한 글자나 개인 정보가 들어 있을 수 있다."""
    m = _LINE.match(line.rstrip("\r"))
    if not m:
        return None
    rest = _FOCUS_TAIL.sub("", m.group(3))
    tail = _TAIL.match(rest)
    head = (tail.group("head") if tail else rest).strip()
    if not head:
        return None
    role, states, name = split_role(head, localized)
    element_id = (tail.group("id") or "").strip() if tail else ""
    return {"index": int(m.group(2)), "role": role, "name": name, "id": element_id, "states": states}


def parse_codex_tree(text: Any) -> Dict[int, Dict[str, Any]]:
    """Codex가 출력한 접근성 글(전체 트리든 걸러 낸 몇 줄이든) → {번호: 요소}. 같은 번호가 두 번 나오면 뒤의 것."""
    out: Dict[int, Dict[str, Any]] = {}
    if not isinstance(text, str) or not text:
        return out
    lines = text.splitlines()
    localized = _has_local_roles(lines)
    for raw in lines:
        item = parse_tree_line(raw, localized)
        if item is not None:
            out[item["index"]] = item
    return out


def identity_of(element: Dict[str, Any]) -> Optional[Dict[str, str]]:
    """다시 찾을 수 있는 신원 {role, name, id}. 이름도 ID도 없으면 None(같은 종류 어느 것인지 모른다)."""
    role = str(element.get("role") or "").strip()
    name = str(element.get("name") or "").strip()
    element_id = str(element.get("id") or "").strip()
    if not role or not (name or element_id):
        return None
    out = {"role": role, "name": name}
    if element_id:
        out["id"] = element_id
    return out


def label_of(role: str, name: str) -> str:
    return f"{role} {name}".strip() if name else role.strip()


def name_candidates(role: str, name: str, max_role_words: int = 4):
    """"종류 이름" 한 줄을 (종류, 이름)으로 나누는 후보들 - 종류가 낱말 1~4개인 경우를 모두 본다.
    기록 줄에서 경계를 잘못 나눴어도('전환' + '버튼 Good response') 실제 요소('전환 버튼' + 'Good response')를 찾는다."""
    parts = label_of(role, name).split(" ")
    return [(" ".join(parts[:k]), " ".join(parts[k:])) for k in range(1, min(max_role_words + 1, len(parts)))]


def describe(spec: Dict[str, Any]) -> str:
    """사람이 읽는 한 줄: 단추 '보내기'."""
    role = str(spec.get("element_role") or spec.get("role") or "요소").strip()
    name = str(spec.get("element_name") or spec.get("name") or "").strip()
    element_id = str(spec.get("element_id") or spec.get("id") or "").strip()
    if name:
        return f"{role} '{name}'"
    return f"{role} (ID {element_id})" if element_id else role


# ── 2. 실행 ──────────────────────────────────────────────────────────────────

class UiaUnavailable(RuntimeError):
    """이 PC에서 UI Automation을 불러오지 못했다(.NET·pythonnet 문제)."""


_ASSEMBLIES = (
    "UIAutomationClient, Version=4.0.0.0, Culture=neutral, PublicKeyToken=31bf3856ad364e35",
    "UIAutomationTypes, Version=4.0.0.0, Culture=neutral, PublicKeyToken=31bf3856ad364e35",
)
_load_lock = threading.Lock()
_ns: Optional[Dict[str, Any]] = None


def _automation():
    """System.Windows.Automation 이름표들. 처음 한 번만 불러온다(약 1초). 짧은 이름("UIAutomationClient")으로는
    .NET Framework가 GAC에서 찾지 못해 전체 이름을 쓴다(실측)."""
    global _ns
    if _ns is not None:
        return _ns
    with _load_lock:
        if _ns is not None:
            return _ns
        try:
            import clr  # type: ignore  # pythonnet - pywebview가 이미 쓴다
            for name in _ASSEMBLIES:
                clr.AddReference(name)
            from System.Windows.Automation import (  # type: ignore
                AutomationElement, InvokePattern, PropertyCondition, TreeScope, Condition, ValuePattern,
                ScrollItemPattern)
            from System import IntPtr  # type: ignore
        except Exception as exc:  # pythonnet·.NET이 없거나 깨졌다
            raise UiaUnavailable(f"{type(exc).__name__}: {exc}") from exc
        _ns = {"AutomationElement": AutomationElement, "InvokePattern": InvokePattern,
               "PropertyCondition": PropertyCondition, "TreeScope": TreeScope, "Condition": Condition,
               "ValuePattern": ValuePattern, "ScrollItemPattern": ScrollItemPattern, "IntPtr": IntPtr}
        return _ns


class UiaElement:
    """찾은 요소 하나. 메서드는 모두 그 앱에 묻는 호출이라 느릴 수 있다 - 부르는 쪽(locate·엔진)이 시간을 잰다."""

    def __init__(self, raw):
        self.raw = raw

    def _pattern(self, pattern_cls):
        ok, pattern = self.raw.TryGetCurrentPattern(pattern_cls.Pattern, None)
        return pattern if ok else None

    @property
    def offscreen(self) -> bool:
        try:
            return bool(self.raw.Current.IsOffscreen)
        except Exception:
            return True

    @property
    def enabled(self) -> bool:
        try:
            return bool(self.raw.Current.IsEnabled)
        except Exception:
            return False

    def key(self):
        try:
            return tuple(int(v) for v in self.raw.GetRuntimeId())
        except Exception:
            return id(self.raw)

    def element_id(self) -> str:
        try:
            return str(self.raw.Current.AutomationId or "")
        except Exception:
            return ""

    def invoke(self) -> bool:
        """'누르기' 명령(InvokePattern)이 있으면 그것으로 누른다 - 마우스를 쓰지 않는다. 없으면 False."""
        ns = _automation()
        pattern = self._pattern(ns["InvokePattern"])
        if pattern is None:
            return False
        pattern.Invoke()
        return True

    def center(self):
        """화면 좌표의 가운데(물리 픽셀). 화면 밖이면 먼저 스크롤해 본다. 보이지 않으면 None."""
        ns = _automation()
        if self.offscreen:
            scroll = self._pattern(ns["ScrollItemPattern"])
            if scroll is not None:
                try:
                    scroll.ScrollIntoView()
                except Exception:
                    pass
        rect = self.raw.Current.BoundingRectangle
        if rect.IsEmpty or rect.Width <= 0 or rect.Height <= 0 or self.offscreen:
            return None
        return (int(rect.X + rect.Width / 2), int(rect.Y + rect.Height / 2))

    def set_value(self, text: str) -> str:
        """값 넣기(ValuePattern). 결과: ok / mismatch(넣었는데 다시 읽으니 다름) / unverified(비밀번호 칸이라
        다시 읽지 않음) / readonly / unsupported."""
        ns = _automation()
        pattern = self._pattern(ns["ValuePattern"])
        if pattern is None:
            return "unsupported"
        if bool(pattern.Current.IsReadOnly):
            return "readonly"
        pattern.SetValue(text)
        try:
            if bool(self.raw.Current.IsPassword):
                return "unverified"
        except Exception:
            return "unverified"
        try:
            now = str(pattern.Current.Value or "")
        except Exception:
            return "unverified"
        return "ok" if now == text else "mismatch"


class UiaBackend:
    """창(hwnd) 안에서 요소를 찾는다. 시험은 같은 모양의 가짜(find 하나)로 바꿔 끼운다."""

    def find(self, hwnd: int, role: str, name: str, element_id: str = "",
             should_stop: Callable[[], bool] = lambda: False) -> List[UiaElement]:
        ns = _automation()
        root = ns["AutomationElement"].FromHandle(ns["IntPtr"](int(hwnd)))
        if root is None:
            return []
        AE, PC, scope = ns["AutomationElement"], ns["PropertyCondition"], ns["TreeScope"].Descendants
        found: Dict[Any, UiaElement] = {}

        def keep(raw, want_role):
            try:
                if str(raw.Current.LocalizedControlType or "").strip().lower() != want_role.strip().lower():
                    return
            except Exception:
                return
            el = UiaElement(raw)
            found.setdefault(el.key(), el)

        if name and not name.endswith(TRUNCATED):
            # "종류 이름" 한 줄을 종류 낱말 1~4개로 나눠 본다 - 이름 조건은 그 앱 안에서 걸러져 빠르다.
            for want_role, want_name in name_candidates(role, name):
                if should_stop():
                    break
                for raw in root.FindAll(scope, PC(AE.NameProperty, want_name)):
                    keep(raw, want_role)
        elif name:
            # 기록이 이름을 '...'로 줄였다: 앞부분이 같은 것을 훑는다(느리다 - 부르는 쪽 시간 제한 안에서).
            prefix = label_of(role, name[:-len(TRUNCATED)]).lower()
            for raw in root.FindAll(scope, ns["Condition"].TrueCondition):
                if should_stop():
                    break
                try:
                    whole = label_of(str(raw.Current.LocalizedControlType or ""), str(raw.Current.Name or ""))
                except Exception:
                    continue
                if whole.lower().startswith(prefix):
                    el = UiaElement(raw)
                    found.setdefault(el.key(), el)
        elif element_id:
            # 이름이 없는 요소만 ID로 찾는다.
            for raw in root.FindAll(scope, PC(AE.AutomationIdProperty, element_id)):
                keep(raw, role)
        return list(found.values())


BACKEND: Any = UiaBackend()


def choose(candidates: List[Any], element_id: str = ""):
    """후보 → (고른 것 또는 None, 이유). 이유: found / missing / ambiguous."""
    if not candidates:
        return None, "missing"
    if len(candidates) > 1 and element_id:
        same = [c for c in candidates if c.element_id() == element_id]
        if same:
            candidates = same
    if len(candidates) > 1:
        visible = [c for c in candidates if not c.offscreen]
        if len(visible) == 1:
            candidates = visible
    if len(candidates) > 1:
        return None, "ambiguous"
    return candidates[0], "found"


class LocateResult:
    def __init__(self, status: str, element: Any = None, count: int = 0, error: str = ""):
        self.status = status        # found / missing / ambiguous / unavailable / stopped / error
        self.element = element
        self.count = count
        self.error = error


def call_bounded(fn: Callable[[], Any], timeout: float, should_stop: Callable[[], bool]):
    """앱에 묻는 호출을 다른 스레드에서 돌리고 timeout까지만 기다린다. 멈춘 앱에 걸려도 실행 스레드(F10 정지)가
    같이 멈추지 않게 한다. pythonnet은 .NET 호출 동안 GIL을 놓는다(실측: 검색 중에도 다른 스레드가 돈다).
    (끝남?, 값, 예외). 시간이 넘으면 그 스레드는 버린다(데몬)."""
    box: Dict[str, Any] = {}

    def run():
        try:
            box["value"] = fn()
        except BaseException as exc:  # noqa: BLE001 - 그대로 돌려준다
            box["error"] = exc

    worker = threading.Thread(target=run, name="ornel-uia", daemon=True)
    worker.start()
    end = time.monotonic() + max(0.05, timeout)
    while worker.is_alive():
        if should_stop() or time.monotonic() >= end:
            return False, None, None
        worker.join(0.05)
    return True, box.get("value"), box.get("error")


def locate(hwnd: int, role: str, name: str, element_id: str = "", *, timeout: float = 10.0,
           should_stop: Callable[[], bool] = lambda: False, poll: float = 0.4,
           backend: Any = None) -> LocateResult:
    """timeout 안에 하나로 정해지는 요소를 찾는다. 없거나 여럿이면 다시 본다(화면이 아직 준비 중일 수 있다)."""
    backend = backend or BACKEND
    end = time.monotonic() + max(0.0, timeout)
    last = LocateResult("missing")
    while True:
        if should_stop():
            return LocateResult("stopped")
        remaining = max(0.5, end - time.monotonic())
        done, value, error = call_bounded(
            lambda: backend.find(hwnd, role, name, element_id, should_stop), remaining, should_stop)
        if should_stop():
            return LocateResult("stopped")
        if error is not None:
            if isinstance(error, UiaUnavailable):
                return LocateResult("unavailable", error=str(error))
            last = LocateResult("error", error=f"{type(error).__name__}: {error}")
        elif done:
            element, why = choose(list(value or []), element_id)
            if element is not None:
                return LocateResult("found", element, 1)
            last = LocateResult(why, count=len(value or []))
        if time.monotonic() >= end:
            return last
        time.sleep(min(poll, max(0.0, end - time.monotonic())))
