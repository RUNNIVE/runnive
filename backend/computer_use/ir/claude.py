# SPDX-FileCopyrightText: 2026 ORNel
# SPDX-License-Identifier: GPL-3.0-only
"""Claude Code 어댑터 — computer-use MCP 호출 + 앱 안 브라우저(Claude_Browser) 호출 + 맥락 도구 + 턴 → IR.

- 생각 블록(thinking)은 IR에 넣지 않는다. 생각만 든 줄은 풀지도 않는다.
- 어시스턴트 글(text 블록)도 넣지 않는다(이름 재료로 쓰지 않기로 했다 - 설계 3.6).
- 턴 = 사람이 친 요청 줄 하나(sources.ClaudeCodeSource.is_prompt). 요청 글은 메모리에만.
- 좌표는 가장 최근 화면 캡처의 좌표 기준(coordinate frame)이다. 결과 글에 기준 크기가 없으면 그림 크기로 본다.
- 앱 안 브라우저(mcp__Claude_Browser__*)는 데스크톱이 아니라 surface=browser 사건이다. 좌표는 페이지 좌표(page),
  요소 번호(ref)는 임시 번호라 ref_id로만 둔다(풀지 않는다). 이 단계에서는 4.3이 옮기지 않는다(promote=False).
  브라우저 캡처는 데스크톱 좌표 기준(frame)을 바꾸지 않는다.
- ref는 같은 탭·같은 페이지 세대의 read_page·find 결과로 증명될 때만 element로 푼다(browser_refs.RefBook).
- 시간은 호출 줄·결과 줄 시각이다(timing=line - 권한 대기 시간이 들어 있을 수 있다).
"""

from __future__ import annotations

import re
from typing import Any, Dict, List, Optional

from ..sources import CLAUDE_BROWSER_PREFIX, CLAUDE_PREFIX, ClaudeCodeSource, _epoch, browser_batch_members, browser_op
from . import media
from .browser_refs import RefBook
from .model import READONLY_PREFIXES, TraceIR, settle

POINTER = {"left_click": ("left", 1), "right_click": ("right", 1), "middle_click": ("middle", 1),
           "double_click": ("left", 2), "triple_click": ("left", 3)}
_FRAME = re.compile(r"(\d{2,5})\s*[x×]\s*(\d{2,5})")
# 읽기만 하는 도구 - 재생할 동작이 아니다(4.3 변환에서 자동으로 뺀다).
_READONLY_TOOLS = {"Read", "Glob", "Grep", "LS", "WebFetch", "WebSearch", "NotebookRead", "BashOutput"}
_READONLY_PREFIXES = READONLY_PREFIXES
_OP_CLS = {"act": "action", "observe": "observation", "control": "control", "script": "control"}
_REJECTED = ("doesn't want to proceed", "tool use was rejected", "user rejected")
_IGNORED_TOOLS = {"ToolSearch", "Skill", "SendUserFile", "ListAgents", "ScheduleWakeup", "ReportFindings"}


def context_kind(name: str) -> str:
    if name in ("Bash", "PowerShell", "BashOutput", "KillShell") or name.startswith("mcp__terminal__"):
        return "shell"
    if name in ("Read", "Write", "Edit", "MultiEdit", "Glob", "Grep", "NotebookEdit", "LS"):
        return "file"
    if name in ("WebFetch", "WebSearch"):
        return "web"
    if name.startswith("mcp__ornel__"):
        return "ornel"
    if name.startswith(("mcp__Claude_Browser__", "mcp__claude-in-chrome__", "mcp__playwright__")):
        return "browser_pane"
    return "other_tool"


def context_surface(name: str, kind: str) -> str:
    if kind in ("shell", "file"):
        return kind
    if kind == "browser_pane":
        return "browser"
    if kind == "ornel" or name.startswith("mcp__"):
        return "mcp"
    return "other"


def context_op(name: str, kind: str, readonly: bool, inp: dict) -> str:
    """맥락 도구의 성격. 셸 명령은 코드 실행(script)이다 - 무엇을 바꿨는지 구조로 모른다."""
    if kind == "shell":
        return "script" if name in ("Bash", "PowerShell") or name.startswith("mcp__terminal__run") else "control"
    if kind == "browser_pane":
        return browser_op(name.split("__")[-1], inp)[0]
    if readonly or kind == "web":
        return "observe"
    return "act" if kind in ("file", "ornel") or name.startswith("mcp__") else "control"


class ClaudeAdapter:
    provider = "claude_code"
    version = 4          # 2: IR 0.4 공통 칸 + 앱 안 브라우저(browser surface)  3: ref → element(증명될 때만)
    #                      4: 키 반복 횟수(repeat)·누르고 있기·보조키(modifiers) 칸을 버리지 않는다

    def __init__(self, ir: TraceIR):
        self.ir = ir
        self.turn_id = "start"
        self.frame: Optional[tuple] = None         # (w, h) - 지금 좌표 기준
        self.app: Optional[str] = None
        self.pending: Dict[str, List[Dict[str, Any]]] = {}   # tool_use_id → 사건들(결과를 기다림)
        self.cwd: Optional[str] = None                      # 셸 도구가 돈 폴더(메모리, 4.3 셸 승격 검토용)
        self.line: Dict[str, Any] = {}
        self.seen: set = set()                              # 받은 tool_use ID
        self.refs = RefBook()                               # 앱 안 브라우저 ref 장부(메모리)
        self.batches: set = set()                           # browser_batch 호출 ID

    @staticmethod
    def wanted(line: bytes) -> bool:
        return ClaudeCodeSource.prefilter(line)

    # ---------------------------------------------------------------- 줄 하나
    def feed(self, obj: dict, path: str, start: int, end: int):
        if obj.get("sessionId") != self.ir.session_id:
            if obj.get("sessionId"):
                self.ir.stats["copies_dropped"] += 1
            return
        at = _epoch(obj.get("timestamp"))
        message = obj.get("message") if isinstance(obj.get("message"), dict) else {}
        content = message.get("content")
        if ClaudeCodeSource.is_prompt(obj):
            self.turn_id = str(obj.get("uuid") or f"turn@{start}")
            turn = self.ir.turn(self.turn_id, at)
            text = content if isinstance(content, str) else "\n".join(
                b.get("text", "") for b in content if isinstance(b, dict) and b.get("type") == "text")
            turn["request"] = (turn["request"] + "\n" + text)[-20_000:]
            turn["status"] = "ok"
            return
        if not isinstance(content, list):
            return
        if obj.get("type") == "assistant":
            self.cwd = obj.get("cwd") if isinstance(obj.get("cwd"), str) else self.cwd
            # 원본 줄 위치·하위 에이전트 표지(실측 기록엔 0건). 이 줄의 사건마다 같은 값을 붙인다.
            self.line = {"src": [path, start, end],
                         "agent": "subagent" if obj.get("isSidechain") or obj.get("agentId") else None}
            for block in content:
                if isinstance(block, dict) and block.get("type") == "tool_use":
                    self._tool_use(block, at)
        elif obj.get("type") == "user":
            for block in content:
                if isinstance(block, dict) and block.get("type") == "tool_result":
                    self._result(block, at, path, start, end, obj.get("toolUseResult"))

    # ---------------------------------------------------------------- 호출
    def _tool_use(self, block: dict, at):
        name, native = block.get("name"), block.get("id")
        if not isinstance(name, str) or not isinstance(native, str):
            return
        if native in self.seen:
            return              # 같은 호출 줄이 한 파일에 다시 적힌 것(실측: 재개·재시도 때) - 한 번만 받는다
        self.seen.add(native)
        inp = block.get("input") if isinstance(block.get("input"), dict) else {}
        if name.startswith(CLAUDE_BROWSER_PREFIX):
            tool = name[len(CLAUDE_BROWSER_PREFIX):]
            self.refs.issue(native)
            if tool == "browser_batch":
                self.batches.add(native)
                members = browser_batch_members(inp)
                evs = [self._pane(t, i, native if k == 0 else f"{native}#{k}", at, call=native)
                       for k, (t, i) in enumerate(members)]
            else:
                evs = [self._pane(tool, inp, native, at)]
            self.pending[native] = evs
            return
        if not name.startswith(CLAUDE_PREFIX):
            self._context(name, native, inp, at)
            return
        tool = name[len(CLAUDE_PREFIX):]
        if tool == "computer_batch":
            actions = [a for a in (inp.get("actions") or []) if isinstance(a, dict)]
            evs = []
            for k, action in enumerate(actions):
                sub = dict(action)
                sub_tool = str(sub.pop("action", "") or "")
                evs.append(self._cu(sub_tool, native if k == 0 else f"{native}#{k}", sub, at, call=native,
                                    batch=len(actions)))
            self.pending[native] = [e for e in evs if e]
            return
        ev = self._cu(tool, native, inp, at)
        self.pending[native] = [ev] if ev else []

    def _cu(self, tool: str, native: str, inp: dict, at, call: str = None, batch: int = None):
        ir = self.ir
        base = dict(native_id=native, turn_id=self.turn_id, at=at, call=call, tool=tool, cu=True,
                    description=_short(inp.get("action_summary")), app=self.app, surface="desktop", **self.line)
        point = _point(inp.get("coordinate"), self.frame)
        if tool in POINTER:
            button, count = POINTER[tool]
            return ir.add(cls="action", kind="pointer.click", button=button, count=count, point=point,
                          modifiers=_held_keys(inp), **base)
        if tool == "type":
            return ir.add(cls="action", kind="text.input", text=inp.get("text") if isinstance(inp.get("text"), str) else "",
                          **base)
        if tool in ("key", "hold_key"):
            keys = inp.get("text") or inp.get("key") or ""
            return ir.add(cls="action", kind="key.press", keys=str(keys)[:40], hold=tool == "hold_key",
                          repeat=_repeat(inp), **base)
        if tool == "scroll":
            return ir.add(cls="action", kind="pointer.scroll", point=point,
                          direction=str(inp.get("scroll_direction") or inp.get("direction") or "")[:10],
                          amount=inp.get("scroll_amount") if isinstance(inp.get("scroll_amount"), int) else None,
                          modifiers=_held_keys(inp), **base)
        if tool == "left_click_drag":
            return ir.add(cls="action", kind="pointer.drag", point=_point(inp.get("start_coordinate"), self.frame),
                          point2=point, modifiers=_held_keys(inp), **base)
        if tool in ("left_mouse_down", "left_mouse_up", "mouse_move"):
            return ir.add(cls="action", kind="pointer." + tool.replace("left_mouse_", "").replace("mouse_", ""),
                          point=point, **base)
        if tool == "open_application":
            app = inp.get("app") if isinstance(inp.get("app"), str) else None
            self.app = app[:60] if app else self.app
            base["app"] = self.app
            return ir.add(cls="action", kind="app.open", target_app=self.app, **base)
        if tool == "write_clipboard":
            return ir.add(cls="action", kind="clipboard.write", text=str(inp.get("text") or ""), **base)
        if tool in ("screenshot", "zoom"):
            return ir.add(cls="observation", kind=tool, **base)
        if tool in ("cursor_position", "read_clipboard", "list_granted_applications"):
            kind = {"cursor_position": "cursor", "read_clipboard": "clipboard.read"}.get(tool, "access.list")
            return ir.add(cls="observation", kind=kind, **base)
        if tool in ("request_access", "request_teach_access"):
            apps = [a for a in (inp.get("apps") or []) if isinstance(a, str)][:12]
            if apps and not self.app:
                self.app = apps[0][:60]
            return ir.add(cls="control", kind="access.request", apps=apps, **base)
        if tool in ("teach_step", "teach_batch"):
            return ir.add(cls="control", kind="teach", **base)
        if tool == "wait":
            return ir.add(cls="control", kind="wait", seconds=inp.get("duration"), **base)
        if tool == "switch_display":
            self.frame = None
            return ir.add(cls="control", kind="display.switch", **base)
        return ir.add(cls="action", kind="claude." + tool[:40], **base)

    def _pane(self, tool: str, inp: dict, native: str, at, call: str = None):
        """앱 안 브라우저 호출 하나(묶음이면 원소 하나) → surface=browser 사건. 요소 번호(ref)는 풀지 않는다."""
        op, kind = browser_op(tool, inp)
        action = inp.get("action") if tool == "computer" and isinstance(inp.get("action"), str) else None
        tab = inp.get("tabId")
        base = dict(native_id=native, turn_id=self.turn_id, at=at, call=call, cu=True, surface="browser", op=op,
                    tool=(f"computer.{action}" if action else tool)[:40], description=_short(inp.get("action_summary")),
                    app="브라우저", page=True, promote=False,
                    ref_id=inp.get("ref") if isinstance(inp.get("ref"), str) else None,
                    tab=tab if isinstance(tab, (int, str)) and not isinstance(tab, bool) else None, **self.line)
        if op == "script":
            base["readonly"] = None          # 무엇을 바꿨는지 구조로 모른다 - 읽기 전용이라고 보지 않는다
        elif op == "control":
            base["readonly"] = False
        point = _point(inp.get("coordinate"), None)
        ir = self.ir
        if kind == "pointer.click":
            button, count = POINTER.get(action, ("left", 1))
            return ir.add(cls="action", kind=kind, button=button, count=count, point=point,
                          modifiers=_held_keys(inp), **base)
        if kind == "text.input":
            value = inp.get("value") if tool == "form_input" else inp.get("text")
            return ir.add(cls="action", kind=kind, text=value if isinstance(value, str) else None,
                          text_unknown=not isinstance(value, str),
                          mode=("replace_value" if isinstance(value, str) else "set_value") if tool == "form_input" else None,
                          **base)
        if kind == "key.press":
            return ir.add(cls="action", kind=kind, keys=str(inp.get("text") or "")[:40], repeat=_repeat(inp), **base)
        if kind == "pointer.scroll":
            return ir.add(cls="action", kind=kind, point=point,
                          direction=str(inp.get("scroll_direction") or "")[:10] or None,
                          amount=inp.get("scroll_amount") if isinstance(inp.get("scroll_amount"), int) else None, **base)
        if kind == "pointer.drag":
            return ir.add(cls="action", kind=kind, point=_point(inp.get("start_coordinate"), None), point2=point, **base)
        if kind == "browser.navigate":
            url = inp.get("url")
            return ir.add(cls="action", kind=kind, url=url if isinstance(url, str) else None, **base)
        if kind == "wait":
            seconds = inp.get("duration")
            return ir.add(cls="control", kind=kind, seconds=seconds if isinstance(seconds, (int, float)) else None, **base)
        return ir.add(cls=_OP_CLS[op], kind=kind, point=point, **base)

    def _context(self, name: str, native: str, inp: dict, at):
        if name in _IGNORED_TOOLS:
            return
        if name == "TodoWrite":
            items = [{"text": str(t.get("content") or t.get("activeForm") or "")[:200], "status": t.get("status")}
                     for t in (inp.get("todos") or []) if isinstance(t, dict)]
            self.ir.plans.append({"at": at, "items": items, "turn_id": self.turn_id})
            return
        if name == "AskUserQuestion":
            ev = self.ir.add(native_id=native, turn_id=self.turn_id, cls="control", kind="ask_user", at=at,
                             tool=name, app=self.app, surface="other", readonly=True, **self.line)
            self.pending[native] = [ev]
            return
        kind = context_kind(name)
        label = name.split("__")[-1] if name.startswith("mcp__") else name
        # 셸 명령 글자는 메모리에만 둔다. 4.3 검토에서 사람이 보고 고를 때만 Ornel 셸 단계가 된다.
        shell = {"PowerShell": "powershell", "Bash": "bash"}.get(name)
        command = inp.get("command") if shell and isinstance(inp.get("command"), str) else None
        timeout = inp.get("timeout") if isinstance(inp.get("timeout"), (int, float)) else None
        readonly = name in _READONLY_TOOLS or label.startswith(_READONLY_PREFIXES)
        ev = self.ir.add(native_id=native, turn_id=self.turn_id, cls="context", kind=kind, at=at, tool=label[:40],
                         app=self.app, shell=shell, command=command, cwd=self.cwd if shell else None,
                         timeout_s=(timeout / 1000.0) if timeout else (120.0 if shell else None),
                         readonly=readonly, surface=context_surface(name, kind),
                         op=context_op(name, kind, readonly, inp), **self.line)
        self.pending[native] = [ev]

    # ---------------------------------------------------------------- 결과
    def _result(self, block: dict, at, path, start, end, tool_result=None):
        evs = self.pending.pop(block.get("tool_use_id"), None)
        if not evs:
            return
        outcome = "error" if block.get("is_error") else "ok"
        content = block.get("content")
        blocks = content if isinstance(content, list) else ([{"type": "text", "text": content}]
                                                            if isinstance(content, str) else [])
        texts = [b.get("text", "") for b in blocks if isinstance(b, dict) and b.get("type") == "text"]
        text = "\n".join(t for t in texts if isinstance(t, str))
        error_kind = _error_kind(text) if outcome == "error" else None
        status = None                   # 결과 글은 판정에만 쓰고 남기지 않는다
        if isinstance(tool_result, dict) and tool_result.get("interrupted"):
            status = "interrupted"
        elif outcome == "error" and (error_kind == "permission" or any(w in text.lower() for w in _REJECTED)):
            status = "denied"
        for ev in evs:
            settle(ev, outcome, at, "line", status)
            if outcome == "error":
                ev["error_kind"] = error_kind
        if evs[0].get("surface") == "browser" and evs[0].get("cu"):
            self.refs.feed(evs, text, block.get("tool_use_id") in self.batches)
        images = media.images_in(blocks)
        if images:
            # 묶음이면 그림을 캡처 동작에 차례로, 남는 그림은 마지막 사건에 붙인다.
            shots = [e for e in evs if e["kind"] in ("screenshot", "zoom")] or [evs[-1]]
            for i, data in enumerate(images):
                target = shots[min(i, len(shots) - 1)]
                h, size = media.dhash(data)
                target["media"].append({"path": path, "start": start, "end": end, "index": i, "hash": h,
                                        "w": size[0] if size else None, "h": size[1] if size else None})
                if target["kind"] == "screenshot" and size and target["surface"] == "desktop":
                    m = _FRAME.search(text or "")
                    self.frame = (int(m.group(1)), int(m.group(2))) if m else size
        if text and outcome == "ok" and evs[-1]["cls"] in ("observation", "context"):
            self.ir.observe_text(text)

    def finish(self):
        self.pending.clear()            # 결과를 못 찾은 호출은 outcome·status가 unknown 그대로다


def _point(coord, frame) -> Optional[Dict[str, Any]]:
    if isinstance(coord, (list, tuple)) and len(coord) == 2 and all(isinstance(v, (int, float)) for v in coord):
        return {"x": coord[0], "y": coord[1], "fw": frame[0] if frame else None, "fh": frame[1] if frame else None}
    return None


def _held_keys(inp: dict) -> Optional[str]:
    """누른 채로 있던 보조키. 데스크톱 도구는 text 칸, 앱 안 브라우저는 modifiers 칸(예전 판은 text)에 적는다.
    클릭·스크롤·끌기에서 이것을 놓치면 Ctrl+클릭이 '확정된 보통 클릭'이 된다."""
    for key in ("modifiers", "text"):
        value = inp.get(key)
        if isinstance(value, (list, tuple)):
            value = "+".join(str(v) for v in value)
        if isinstance(value, str) and value.strip():
            return value.strip()[:40]
    return None


def _repeat(inp: dict) -> int:
    """같은 키를 이어서 몇 번 눌렀나(칸이 없으면 한 번). 알아볼 수 없는 값은 0 - 변환기가 옮기지 않는다."""
    value = inp.get("repeat")
    if value is None:
        return 1
    if isinstance(value, float) and value.is_integer():
        value = int(value)
    return value if isinstance(value, int) and not isinstance(value, bool) and value >= 1 else 0


def _short(text) -> Optional[str]:
    if not isinstance(text, str) or not text.strip():
        return None
    return text.strip()[:160]


def _error_kind(text: str) -> str:
    low = (text or "").lower()
    if "denied" in low or "not granted" in low or "permission" in low or "거부" in low:
        return "permission"
    if "timeout" in low or "timed out" in low or "시간 초과" in low:
        return "timeout"
    if "not found" in low or "no such" in low or "찾을 수" in low:
        return "not_found"
    return "error"
