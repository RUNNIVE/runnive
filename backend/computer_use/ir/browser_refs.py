# SPDX-FileCopyrightText: 2026 ORNel
# SPDX-License-Identifier: GPL-3.0-only
"""Claude 앱 안 브라우저의 요소 번호(ref_N) → 의미 대상(element). 메모리 전용, 확실할 때만 푼다.

실측(이 PC의 Claude_Browser 기록 9세션)에서 확인한 것:
- ref는 read_page·find 결과 줄 `역할 "이름" [ref_N] type="…" placeholder="…"`로만 생긴다(find는 read_page가 만든
  트리를 다시 찾는다 - 'no read_page tree cached'). 클릭 결과의 `[ref_N]`은 되풀이일 뿐 새 정보가 없다.
- 모든 결과 끝에 `Tab Context: - Executed on tabId: X` 와 그 탭의 `• tabId X: "제목" (주소)`가 붙는다. 입력에 tabId가
  없어도 실행된 탭과 페이지 주소를 안다(묶음은 결과 끝에 한 번).
- 같은 ref 번호는 페이지가 그대로면 같은 요소다(662번 같음). 다른 요소를 가리킨 230번은 모두 이동·탭 변화 뒤였다.
  예외 3번은 칸 채우기 뒤 같은 입력칸의 **이름이 값으로 바뀐** 것 - 입력칸·선택칸 이름에는 값이 섞일 수 있다.
- 이름은 100자 근처에서 잘린다.

규칙(탭마다 '지금 페이지 세대'의 ref 표 하나):
- 표는 (실행된 탭)에 묶인다. 탭을 증명할 수 없으면 정의도 풀기도 하지 않는다.
- 결과에 보인 그 탭의 주소가 바뀌면, 이동(navigate)·미리보기 서버 켜기·끄기면, 표를 비운다(옛 번호는 '지난 페이지').
  주소가 안 보이면 바뀐 것으로 본다.
- 동작의 ref는 **동작 앞 상태**의 표로 푼다(동작 결과의 주소는 동작 뒤 상태다). 동작 자체가 실패했으면 풀지 않는다.
- 묶음은 원소 순서대로: 관찰은 표에 더하고, 조작은 그 자리의 표로 푼다. 묶음 앞뒤 주소가 다르면 조작 원소마다
  그 뒤에서 표를 비운다(어느 조작이 페이지를 바꿨는지 모른다). 실행되지 않은 원소(앞 원소 실패)는 풀지 않는다.
- 같은 세대에서 같은 번호가 다른 뜻으로 다시 정의됐으면 애매함으로 둔다.
- 의미 대상은 기존 IR 모양 그대로: 역할+이름 {by: role}, 입력칸 안내 글 {by: placeholder}, 글자 {by: text}.
  입력칸·선택칸은 이름으로 풀지 않는다(값일 수 있다). 이름이 없거나·잘렸거나·비밀처럼 보이면 풀지 않는다.
  입력 값(value)은 어디에도 쓰지 않는다.
"""

from __future__ import annotations

import hashlib
import re
from typing import Any, Dict, List, Optional, Tuple

LINE = re.compile(r'^\s*(?:- )?([a-zA-Z]+)(?: "((?:[^"\\]|\\.)*)")? \[(ref_\d+)\](.*)$')
ATTR = re.compile(r'([a-zA-Z_-]+)="((?:[^"\\]|\\.)*)"')
SECTION = re.compile(r"^\[([a-z_]+)(?::([a-z_]+))?\]")
EXECUTED = re.compile(r"Executed on tabId:\s*(\S+)")
TAB_LINE = re.compile(r'^\s*•\s*tabId\s+(\S+?):\s*"(?:[^"\\]|\\.)*"\s*\((.*)\)\s*$')
NAME_LIMIT = 100                 # 실측: 이름이 이 길이 근처에서 잘린다
# 이름으로 부를 수 있는 역할(Playwright getByRole과 같은 이름). 구조 역할(region·list·table…)은 풀지 않는다.
NAMED_ROLES = frozenset({"button", "link", "checkbox", "radio", "switch", "tab", "menuitem", "menuitemcheckbox",
                         "menuitemradio", "option", "heading", "listitem", "treeitem", "cell", "row", "img"})
# 이름에 입력값·고른 값이 섞일 수 있는 칸 - placeholder로만 푼다.
FIELD_ROLES = frozenset({"textbox", "combobox", "searchbox", "spinbutton", "slider", "listbox"})
TEXT_ROLES = frozenset({"generic", "label", "paragraph", "text", "strong", "emphasis"})
CHECK_ROLES = frozenset({"checkbox", "radio", "switch", "menuitemcheckbox", "menuitemradio"})
SELECT_ROLES = frozenset({"combobox", "listbox", "option"})
OBSERVE_TOOLS = frozenset({"read_page", "find"})
RESET_TOOLS = frozenset({"navigate", "preview_start", "preview_stop"})


def _unescape(text: Optional[str]) -> Optional[str]:
    return text.replace('\\"', '"').replace("\\\\", "\\") if isinstance(text, str) else None


def _secretish(text: str) -> bool:
    """토큰·비밀번호 모양 글자(띄어쓰기 없는 긴 영숫자 섞임)."""
    if " " in text or len(text) < 12:
        return False
    kinds = sum(bool(re.search(p, text)) for p in (r"[a-z]", r"[A-Z]", r"\d", r"[^\w\s]"))
    return kinds >= 3 or (len(text) >= 20 and re.fullmatch(r"[A-Za-z0-9_\-+/=.]+", text) is not None)


def element_of(role: str, name: Optional[str], attrs: Dict[str, str]) -> Tuple[Optional[Dict[str, Any]], str]:
    """트리 줄 하나 → (의미 대상, 이유). 못 풀면 (None, 이유)."""
    name = (name or "").strip()
    placeholder = (attrs.get("placeholder") or "").strip()
    if role in FIELD_ROLES:
        if placeholder and len(placeholder) < NAME_LIMIT - 5 and not _secretish(placeholder):
            return {"by": "placeholder", "value": placeholder, "exact": True}, "placeholder"
        return None, "field_without_placeholder"
    if not name:
        return None, "no_name"
    if len(name) >= NAME_LIMIT - 5 or name.endswith(("…", "...")):
        return None, "truncated_name"
    if _secretish(name):
        return None, "secret_like"
    if role in NAMED_ROLES:
        return {"by": "role", "role": role, "name": name, "exact": True}, "role_name"
    if role in TEXT_ROLES and "\n" not in name and '"' not in name:
        return {"by": "text", "value": name, "exact": True}, "text"
    return None, "structural_role"


def parse_tree(text: str) -> List[Tuple[str, str, Optional[str], Dict[str, str]]]:
    """[(ref, 역할, 이름, 속성)] - read_page·find 결과 글에서."""
    out = []
    for line in (text or "").splitlines():
        m = LINE.match(line)
        if m:
            attrs = {k: _unescape(v) for k, v in ATTR.findall(m.group(4))}
            out.append((m.group(3), m.group(1), _unescape(m.group(2)), attrs))
    return out


def tab_context(text: str) -> Tuple[Optional[str], Optional[str]]:
    """(실행된 탭, 그 탭 주소의 지문). 주소 글은 남기지 않는다."""
    m = EXECUTED.search(text or "")
    if not m:
        return None, None
    tab = m.group(1)
    for line in text[m.end():].splitlines():
        t = TAB_LINE.match(line)
        if t and t.group(1) == tab:
            return tab, hashlib.sha1(t.group(2).encode("utf-8", "replace")).hexdigest()[:12]
    return tab, None


def split_batch(text: str, members: int) -> List[Optional[str]]:
    """묶음 결과 → 원소별 구역. 구역 머리 '[도구]'·'[도구:동작]'는 원소 순서대로 나오고, 실패하면 거기서 끊긴다."""
    lines = (text or "").splitlines()
    heads = [i for i, ln in enumerate(lines) if SECTION.match(ln)]
    parts: List[Optional[str]] = []
    for j, i in enumerate(heads[:members]):
        end = heads[j + 1] if j + 1 < len(heads) else len(lines)
        parts.append("\n".join(lines[i:end]))
    return parts + [None] * (members - len(parts))


class _Tab:
    __slots__ = ("url", "refs", "gone")

    def __init__(self):
        self.url: Optional[str] = None
        self.refs: Dict[str, Dict[str, Any]] = {}     # ref → {element, why, source, unstable}
        self.gone: set = set()                        # 지난 페이지에서 정의됐던 번호(낡음 판정용)

    def reset(self):
        self.gone |= set(self.refs)
        self.refs = {}


class RefBook:
    """한 기록(IR)의 ref 장부. 어댑터가 앱 안 브라우저 결과를 받을 때마다 차례로 부른다."""

    def __init__(self):
        self.tabs: Dict[str, _Tab] = {}
        self.tick = 0                    # 받은 결과 수
        self.issued: Dict[str, int] = {}     # 호출 ID → 그 호출을 낼 때까지 받은 결과 수

    def issue(self, call: str):
        """호출을 낸 순간. 이 뒤에 도착한 관찰 결과는 이 호출이 볼 수 없었다(같은 메시지의 병렬 호출)."""
        self.issued[call] = self.tick

    def _tab(self, tab: str) -> _Tab:
        return self.tabs.setdefault(tab, _Tab())

    def _reset_all(self):
        for t in self.tabs.values():
            t.reset()

    def _touch(self, tab: str, url: Optional[str]):
        t = self._tab(tab)
        if url is None or (t.url is not None and t.url != url):
            t.reset()
        t.url = url

    def _define(self, tab: str, text: str, source: str):
        t = self._tab(tab)
        for ref, role, name, attrs in parse_tree(text):
            element, why = element_of(role, name, attrs)
            # 입력칸 이름은 값으로 바뀐다(실측) - 칸은 안내 글로 같은 요소인지 본다
            ident = (role, attrs.get("placeholder") if role in FIELD_ROLES else name)
            old = t.refs.get(ref)
            unstable = bool(old) and (old["unstable"] or old["ident"] != ident)
            t.refs[ref] = {"element": element, "why": why, "source": source, "ident": ident, "unstable": unstable,
                           "role": role,
                           "tick": self.tick}
            t.gone.discard(ref)

    def _resolve(self, ev: dict, tab: Optional[str], executed: bool):
        ref = ev.get("ref_id")
        if not ref:
            return
        if not executed:
            ev["ref_state"] = "action_failed"
            return
        if tab is None:
            ev["ref_state"] = "no_context"
            return
        t = self.tabs.get(tab)
        entry = t.refs.get(ref) if t else None
        if entry is None:
            ev["ref_state"] = "stale" if t and ref in t.gone else "no_observation"
            return
        if entry["tick"] > self.issued.get(ev["call"], self.tick) and entry["tick"] != self.tick:
            ev["ref_state"] = "no_observation"     # 그 관찰 결과는 이 동작을 낸 뒤에 왔다
            return
        if entry["unstable"]:
            ev["ref_state"] = "ambiguous"
            return
        if entry["element"] is None:
            ev["ref_state"] = "weak:" + entry["why"]
            return
        ev["element"] = dict(entry["element"])
        ev["ref_role"] = entry["role"]
        if ev.get("tool") == "form_input":
            # form_input은 칸 종류에 따라 뜻이 다르다: 글자 칸은 값 바꾸기(fill), 체크·선택 칸은 상태 고르기 -
            # 상태 고르기는 fill과 같지 않다(변환기가 '옮길 표현 없음'으로 막는다).
            if entry["role"] in CHECK_ROLES:
                ev["mode"] = "set_checked"
            elif entry["role"] in SELECT_ROLES:
                ev["mode"] = "select_option"
        ev["ref_from"] = entry["source"]          # 이 대상을 보여 준 관찰 사건(native_id)
        ev["how"] = "resolved_ref"
        ev["ref_state"] = "resolved"

    # ---------------------------------------------------------------- 결과 하나
    def feed(self, evs: List[dict], text: str, batch: bool):
        """한 호출(묶음이면 원소 사건들)의 결과 글. 사건들의 outcome은 이미 붙어 있다."""
        self.tick += 1
        tab, url = tab_context(text)
        explicit = {str(e["tab"]) for e in evs if e.get("tab") is not None}
        if tab is None and len(explicit) == 1:
            tab = next(iter(explicit))
            url = None
        elif tab is not None and explicit - {tab}:
            tab = None                              # 입력 탭과 실행된 탭이 다르다 - 증명할 수 없다
        for e in evs:
            if tab is not None:
                e["tab"] = tab
        if not batch:
            ev = evs[0]
            tool = ev.get("tool") or ""
            if ev.get("ref_id"):
                self._resolve(ev, tab, ev.get("outcome") != "error")
            if tool in RESET_TOOLS:
                if tab is None:
                    self._reset_all()
                else:
                    self._tab(tab).reset()
            if tab is None:
                return
            self._touch(tab, url)
            if tool in OBSERVE_TOOLS and ev.get("outcome") == "ok":
                self._define(tab, text, ev["native_id"])
            return
        parts = split_batch(text, len(evs))
        before = self.tabs.get(tab).url if tab is not None and tab in self.tabs else None
        changed = tab is None or url is None or before != url
        for ev, part in zip(evs, parts):
            tool = ev.get("tool") or ""
            if ev.get("ref_id"):
                self._resolve(ev, tab, part is not None)      # 구역이 없으면 앞 원소가 실패해 실행되지 않았다
            if part is None:
                continue
            if tool in RESET_TOOLS:
                if tab is None:
                    self._reset_all()
                else:
                    self._tab(tab).reset()
            elif tab is not None and ev.get("op") == "act" and changed:
                self._tab(tab).reset()             # 이 조작이 페이지를 바꿨을 수 있다
            if tab is not None and tool in OBSERVE_TOOLS:
                self._define(tab, part, ev["native_id"])
        if tab is not None:
            t = self._tab(tab)
            if url is None:
                t.reset()
            t.url = url
