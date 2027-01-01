# SPDX-FileCopyrightText: 2026 ORNel
# SPDX-License-Identifier: GPL-3.0-only
"""IR 0.4 — 사건·턴·호출 묶음. Phase 1 `ir_common.py`(0.2)를 정식화하고 4.2에 필요한 칸만 더했다.

사건(event) 칸:
- native_id   원본 고유 ID(Claude tool_use.id, Codex 항목 id). 묶음 안 k번째는 `id#k`. 덮개의 기준점이다.
- turn_id     사용자 요청 하나. call: 같은 도구 호출(Claude computer_batch·browser_batch·Codex 셀) 묶음 ID.
- cls         action | observation | control | context(비GUI 도구) - 0.3 칸. 4.3 다리(bridge)가 읽는다.
- kind        pointer.click / text.input / key.press / pointer.scroll / pointer.drag / app.open / browser.navigate …
- outcome     ok | error | unknown(결과를 못 찾음), error_kind(결과 종류만)
- media       그림 참조 [{path, start, end, index, w, h, hash}] - 픽셀은 두지 않는다(근거 패널이 그때 다시 읽는다)
- text        입력 글자. **메모리에만** 있고 화면에는 가린 모양으로만 나간다.

0.4 공통 근거 칸(모든 사건, 메모리 전용 - 값 없이 종류·상태·시간·위치만). 4.2 분석은 provider 이름이 아니라 이 칸을 본다:
- surface     desktop | browser | shell | file | mcp | other  (어디서 했나. 관찰은 surface가 아니라 op다)
- op          act | observe | control | script  (사건의 성격. script = 페이지·REPL 코드 실행 - 효과를 모른다)
- verb        click · type · key · scroll · drag · navigate · read · capture · wait · run · edit … (kind의 동사)
- status      ok | error | denied(권한 거부) | interrupted(중단) | unknown
- readonly    True(바꾸지 않음) | False(바꿈) | None(모름 - script는 늘 None. 읽기 전용이라고 가정하지 않는다)
- timing      시간의 뜻: line(호출 줄·결과 줄 시각 - 권한 대기 포함) | item(provider가 잰 항목 시작·끝. 셀 안 원소는
              셀 시각을 같이 쓴다) | None. dur_ms: end - at.
- how         structured(도구 입력 칸) | parsed_code(코드 글자를 풀어 냄)
- src         [path, start, end] 원본 줄 위치(바이트). 원문은 필요할 때 다시 읽는다.
- agent       하위 에이전트 줄이면 "subagent"(없으면 칸 없음)
- 대상        point(좌표)·window(창)·page(페이지 좌표)·element(브라우저 의미 대상)·ref_id·tab(임시 번호, 아래)
- promote     False면 4.3이 실행 단계로 옮기지 않는다(다리가 맥락 사건으로 넘긴다).
묶음 관계는 call(묶음 ID)과 native_id의 `#k`(묶음 안 순서)가 그대로 맡는다.

ref_id·tab: Claude 앱 안 브라우저의 요소 번호(ref_N)와 탭 번호. 페이지를 다시 읽으면 바뀌는 **임시 번호**다 -
그대로 두기만 하고 의미 대상(element)으로 풀지 않는다. 나중에 풀 때도 같은 탭의 근거 관찰을 증명할 수 있을 때만 푼다.

턴(turn): {id, index, start, end, status(ok|aborted|open), request(메모리 - 이름 거르기·값 출처 계산용)}.
"""

from __future__ import annotations

import re
from typing import Any, Dict, List, Optional

IR_VERSION = "0.4"

# 화면을 바꾸지 않는 사건 종류(관찰). 여기에 없는 action은 화면을 바꾸려는 동작이다.
OBSERVE_KINDS = frozenset({"screenshot", "zoom", "window_state", "window_list", "app_list", "docs", "cursor",
                           "clipboard.read", "browser.read", "access.list"})
# 입력란의 이름·설명이 이렇게 보이면 그 값은 비밀이다. 검토 화면·다시 요청 초안·값 보기와 변환기가 같은 판정을 쓴다.
SECRET_HINT = re.compile(
    r"(?i)(password|passwd|passcode|비밀번호|암호(?!화)|otp|인증\s*번호|인증\s*코드|token|토큰|"
    r"secret|api[\s_-]?key|cookie|authorization|(?<![a-z])(?:pin|cvc|cvv)(?![a-z])|카드\s*번호|card\s*number|계좌)")
_EDIT_ROLE = re.compile(r"(?i)편집|입력|문서|콤보|edit|text|document|combo|search|spin")
_MOVES_FOCUS = re.compile(r"(?i)\b(?:tab|enter|return)\b")


def typed_field(events: List[Dict[str, Any]], i: int, names_of, key_of) -> tuple:
    """events[i]의 글이 들어간 칸 → (칸 이름, 어느 칸인지 아나, 그 칸을 고른 동작). 커서 자리에 친 글이면 마지막으로 고른 칸까지
    거슬러 본다 - 사이의 ctrl+a 같은 키 누르기는 칸을 바꾸지 않는다. Tab·Enter 뒤와 좌표로 누른 곳은 모르는 칸이다
    (좌표로 눌렀으면 그 동작은 돌려준다 - '비밀번호 입력란 클릭'이라는 AI의 설명이 유일한 단서다)."""
    for k in range(i, -1, -1):
        e = events[k]
        role, names = names_of(e)
        if names:
            return names, k == i or not role or bool(_EDIT_ROLE.search(role)), e
        if k < i and (e.get("kind") == "key.press" and _MOVES_FOCUS.search(str(key_of(e) or ""))
                      or e.get("kind") not in ("key.press", "text.input", "pointer.scroll", "wait.explicit")):
            return "", False, e if e.get("kind") == "pointer.click" else None
    return "", False, None
SURFACES = ("desktop", "browser", "shell", "file", "mcp", "other")
OPS = ("act", "observe", "control", "script")
# 이름이 이렇게 시작하는 도구는 읽기만 한다(MCP 도구 이름 관례 - Claude·Codex 공통).
READONLY_PREFIXES = ("get_", "find_", "list_", "observe_", "read_", "health_check", "search_")
_OP_OF_CLS = {"action": "act", "observation": "observe", "control": "control"}
_VERBS = {"pointer.click": "click", "text.input": "type", "key.press": "key", "pointer.scroll": "scroll",
          "pointer.drag": "drag", "pointer.move": "move", "pointer.down": "press", "pointer.up": "release",
          "app.open": "launch", "clipboard.write": "copy", "browser.navigate": "navigate", "screenshot": "capture",
          "zoom": "capture", "browser.read": "read", "window_state": "read", "window_list": "read", "docs": "read",
          "cursor": "read", "clipboard.read": "read", "access.list": "read", "wait": "wait",
          "access.request": "ask", "ask_user": "ask", "shell": "run", "browser.script": "run"}


def verb_of(kind: str, op: str, mode: str = None) -> str:
    if kind == "text.input" and mode == "replace_value":
        return "fill"
    if kind in _VERBS:
        return _VERBS[kind]
    if kind == "file":
        return "read" if op == "observe" else "edit"
    return kind.rsplit(".", 1)[-1][:24] if op != "control" else "control"


def settle(ev: Dict[str, Any], outcome: str, end: Optional[float], timing: Optional[str], status: str = None):
    """결과를 사건에 붙인다(0.3 outcome + 0.4 status·시간). status를 안 주면 outcome에서 정한다."""
    ev["outcome"], ev["end"], ev["timing"] = outcome, end, timing
    ev["status"] = status or ("ok" if outcome == "ok" else "error" if outcome == "error" else "unknown")
    at = ev.get("at")
    ev["dur_ms"] = int(round((end - at) * 1000)) if isinstance(at, (int, float)) and isinstance(end, (int, float))         and end >= at else None


class TraceIR:
    def __init__(self, record_id: str, provider: str, session_id: str):
        self.record_id = record_id
        self.provider = provider
        self.session_id = session_id
        self.events: List[Dict[str, Any]] = []
        self.turns: Dict[str, Dict[str, Any]] = {}
        self.turn_order: List[str] = []
        self.calls: Dict[str, Dict[str, Any]] = {}
        self.plans: List[Dict[str, Any]] = []          # {at, items:[{text, status}]} - AI가 스스로 쓴 계획
        self.secrets: set = set()                       # 비밀로 본 입력 값(메모리) - AI에게 보일 글에서 뺀다
        self.observed: List[tuple] = []                # (seq, 글) - 앞선 결과에 보인 글(값 출처 계산용, 메모리)
        self.by_native: Dict[str, Dict[str, Any]] = {}
        # 사건이 되지 않은 도구 호출. 조용히 버리지 않고 이유와 함께 남긴다(computer_use/replay.py의 약속).
        self.skipped: List[Dict[str, Any]] = []
        self.stats = {"lines": 0, "bytes": 0, "skipped_thinking": 0, "skipped_huge": 0, "copies_dropped": 0}
        self._seq = 0

    # ---------------------------------------------------------------- 턴
    def turn(self, turn_id: str, at: Optional[float] = None) -> Dict[str, Any]:
        t = self.turns.get(turn_id)
        if t is None:
            t = self.turns[turn_id] = {"id": turn_id, "index": len(self.turn_order) + 1, "start": at, "end": at,
                                       "status": "open", "request": "", "session": None}
            self.turn_order.append(turn_id)
        if at is not None:
            t["start"] = at if t["start"] is None else min(t["start"], at)
            t["end"] = at if t["end"] is None else max(t["end"], at)
        return t

    # ---------------------------------------------------------------- 사건
    def add(self, *, native_id: str, turn_id: str, cls: str, kind: str, at: Optional[float], call: str = None,
            **body) -> Dict[str, Any]:
        self._seq += 1
        ev = {"seq": self._seq, "native_id": native_id, "turn_id": turn_id, "call": call or native_id,
              "cls": cls, "kind": kind, "at": at, "end": None, "outcome": "unknown", "error_kind": None,
              "media": [], "description": None, "app": None,
              "surface": "other", "op": _OP_OF_CLS.get(cls, "act"), "status": "unknown", "timing": None,
              "dur_ms": None, "how": "structured", "readonly": None}
        ev.update({k: v for k, v in body.items() if v is not None})
        if "readonly" not in body:              # 성격에서 알 수 있을 때만(관찰 True, 실행 False). 제어·코드 실행은 모름
            ev["readonly"] = {"observe": True, "act": False}.get(ev["op"]) if cls != "context" else None
        ev["verb"] = verb_of(kind, ev["op"], ev.get("mode"))
        self.events.append(ev)
        self.by_native[native_id] = ev
        call_id = ev["call"]
        group = self.calls.setdefault(call_id, {"id": call_id, "members": [], "title": body.get("call_title")})
        group["members"].append(native_id)
        self.turn(turn_id, at)
        return ev

    def skip(self, native_id: str, tool: str, reason: str, cls: str = "skip", turn_id: str = None):
        """사건으로 만들지 않는 도구 호출. cls는 재생 갈래(replay.CLASSES) - 기본은 '재생할 필요 없음'."""
        self.skipped.append({"native_id": native_id, "turn_id": turn_id or (self.turn_order[-1] if self.turn_order else None),
                             "tool": str(tool)[:60], "reason": reason, "class": cls})

    def unreadable(self, native_id: str, tool: str, turn_id: str = None):
        self.skip(native_id, tool, "기록의 형식을 읽지 못해 무엇을 했는지 알 수 없습니다.", "impossible", turn_id)

    def observe_text(self, text: Any):
        if isinstance(text, str) and text.strip():
            self.observed.append((self._seq, text[:200_000]))

    def drop_turns(self, keep):
        """keep(turn_id) → False인 턴의 사건을 버린다(fork 사본·CU 없는 요청)."""
        dropped = [t for t in self.turn_order if not keep(t)]
        if not dropped:
            return
        gone = set(dropped)
        self.events = [e for e in self.events if e["turn_id"] not in gone]
        self.skipped = [r for r in self.skipped if r["turn_id"] not in gone]
        self.turn_order = [t for t in self.turn_order if t not in gone]
        for t in gone:
            self.turns.pop(t, None)
        self.by_native = {e["native_id"]: e for e in self.events}
        live_calls = {e["call"] for e in self.events}
        self.calls = {k: v for k, v in self.calls.items() if k in live_calls}
        for i, t in enumerate(self.turn_order, 1):
            self.turns[t]["index"] = i
