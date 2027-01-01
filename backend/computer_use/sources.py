# SPDX-FileCopyrightText: 2026 ORNel
# SPDX-License-Identifier: GPL-3.0-only
"""출처 등록부 — provider마다 '어디를 읽나'와 '줄 하나가 어느 세션의 CU 호출인가'만 안다.

어댑터는 Trace IR을 만들지 않는다(4.2). 줄에서 꺼내는 것은 세션 ID·호출 고유 번호·시각·도구 **이름**·
화면을 바꾸는 동작인지·구조화된 칸의 앱 표시 이름뿐이다. 입력 글자·좌표·코드·결과 글·창 제목은 꺼내지 않는다.

판정은 반드시 JSON을 풀어 **실제 호출**로 한다. 바이트에 도구 이름이 있는 것만으로는 안 된다 - 실측:
이름이 든 Claude 기록 4개 중 실제 사용은 1개(나머지는 대화 글·도구 목록 속 언급).
"""

from __future__ import annotations

import glob
import json
import os
import re
from datetime import datetime
from typing import Any, Dict, Iterable, List, Optional

from . import zipped

CLAUDE_PREFIX = "mcp__computer-use__"
# 화면을 바꾸는 Claude CU 도구. 관찰(screenshot·zoom·cursor_position…)과 권한·설정 도구는 빠진다.
CLAUDE_ACTING = frozenset({
    "left_click", "right_click", "middle_click", "double_click", "triple_click", "type", "key", "hold_key",
    "scroll", "left_click_drag", "left_mouse_down", "left_mouse_up", "open_application", "write_clipboard",
})
# Claude 앱 안 브라우저(mcp__Claude_Browser__*) - 데스크톱이 아니라 browser surface의 화면 조작이다. 좌표·화면 캡처가
# 데스크톱 도구와 모양이 같아도 데스크톱으로 세지 않는다. 4.1 발견과 4.2 IR이 같은 표(browser_op)를 쓴다.
# 표는 실측 기록의 도구 이름 그대로다(2.1.28x~: computer·browser_batch·navigate·form_input·find·read_page·…).
CLAUDE_BROWSER_PREFIX = "mcp__Claude_Browser__"
# Claude in Chrome(사용자의 진짜 크롬)도 도구 이름·입력 모양이 앱 안 브라우저와 같다(실측 기록의 도구로 확인).
CLAUDE_CHROME_PREFIX = "mcp__claude-in-chrome__"
_BROWSER_PREFIXES = (CLAUDE_BROWSER_PREFIX, CLAUDE_CHROME_PREFIX)
# 앱 하나를 창 뒤에서 다루는 새 도구(app_click …). 이름·입력은 도구 설명서로 알지만 **이 PC에 실제 기록이 없다** -
# 조작으로 세고 보이되, 확인할 때까지 실행 단계로 옮기지 않는다(ir/claude.py).
CLAUDE_APP_ACTING = frozenset({"app_click", "app_type", "app_key", "app_scroll", "app_menu"})


def claude_browser_tool(name: str) -> Optional[str]:
    """브라우저 도구면 접두사를 뗀 이름, 아니면 None."""
    prefix = next((p for p in _BROWSER_PREFIXES if name.startswith(p)), None)
    return name[len(prefix):] if prefix else None


def claude_app_acting(tool: str, inp: Any) -> bool:
    if tool == "app_batch":
        actions = inp.get("actions") if isinstance(inp, dict) and isinstance(inp.get("actions"), list) else []
        return any(isinstance(a, dict) and a.get("action") in ("click", "type", "key", "scroll") for a in actions)
    if tool == "app_menu":
        return bool(isinstance(inp, dict) and inp.get("path"))          # list는 메뉴를 읽기만 한다
    return tool in CLAUDE_APP_ACTING
_PANE_COMPUTER = {
    "left_click": ("act", "pointer.click"), "right_click": ("act", "pointer.click"),
    "middle_click": ("act", "pointer.click"), "double_click": ("act", "pointer.click"),
    "triple_click": ("act", "pointer.click"), "type": ("act", "text.input"), "key": ("act", "key.press"),
    "scroll": ("act", "pointer.scroll"), "scroll_to": ("act", "pointer.scroll"),
    "left_click_drag": ("act", "pointer.drag"), "hover": ("act", "pointer.move"),
    "screenshot": ("observe", "screenshot"), "zoom": ("observe", "zoom"), "wait": ("control", "wait"),
}
_PANE_TOOLS = {
    "navigate": ("act", "browser.navigate"), "form_input": ("act", "text.input"),
    "find": ("observe", "browser.read"), "read_page": ("observe", "browser.read"),
    "get_page_text": ("observe", "browser.read"), "read_console_messages": ("observe", "browser.read"),
    "read_network_requests": ("observe", "browser.read"), "preview_logs": ("observe", "browser.read"),
    "tabs_context": ("observe", "window_list"), "preview_list": ("observe", "window_list"),
    "tabs_context_mcp": ("observe", "window_list"), "list_connected_browsers": ("observe", "window_list"),
    "tabs_create_mcp": ("control", "browser.new_page"), "tabs_close_mcp": ("control", "browser.close"),
    "file_upload": ("act", "browser.upload"), "upload_image": ("act", "browser.upload"),
    "tabs_create": ("control", "browser.new_page"), "tabs_close": ("control", "browser.close"),
    "tabs_select": ("control", "browser.tab_select"), "resize_window": ("control", "browser.resize"),
    "preview_start": ("control", "browser.preview_start"), "preview_stop": ("control", "browser.preview_stop"),
    # 페이지 안 코드 실행. 화면·상태를 바꿀 수 있으나 무엇을 했는지 구조로 모른다 - 읽기 전용이라고 보지 않는다.
    "javascript_tool": ("script", "browser.script"),
}


def browser_op(tool: str, inp: Any):
    """앱 안 브라우저 도구 하나 → (op, kind). 모르는 도구·동작은 제어(control)로 둔다 - 조작으로 부풀리지 않는다."""
    if tool == "computer":
        action = inp.get("action") if isinstance(inp, dict) else None
        return _PANE_COMPUTER.get(action if isinstance(action, str) else "", ("control", f"browser.computer.{action}"[:40]))
    return _PANE_TOOLS.get(tool, ("control", f"browser.{tool}"[:40]))


def browser_batch_members(inp: Any) -> List[tuple]:
    """browser_batch 입력 → [(도구 이름, 입력)]. 원소 모양은 실측 그대로 {name, input}."""
    actions = inp.get("actions") if isinstance(inp, dict) and isinstance(inp.get("actions"), list) else []
    return [(str(a.get("name") or ""), a.get("input") if isinstance(a.get("input"), dict) else {})
            for a in actions if isinstance(a, dict)]
# Codex 화면 조작(어떤 호출이 무엇인지)은 codex_js가 정한다 - 4.1 발견과 4.2 IR이 같은 판정을 쓴다.
# 생각 글·AI 문장·압축 요약 항목 줄은 풀지 않는다(4.2 열기도 같은 규칙). 문자열 안의 따옴표는 \" 로 적혀
# 있어서 이 무늬는 진짜 칸 이름에만 맞는다.
CODEX_SKIP_ITEM = re.compile(rb'"type":\s*"(Reasoning|AgentMessage|ContextCompaction|reasoning)"')
_THINKING = re.compile(rb'"type":\s*"(thinking|redacted_thinking)"')
# Codex 줄의 첫머리: {"timestamp":…,"ordinal":…,"type":…,"payload":{"type":"…"  (실측: 기록 23만 줄 모두 첫 200바이트 안)
_PAYLOAD_HEAD = re.compile(rb'"payload":\s*\{\s*"type":\s*"([A-Za-z_]+)"')
_CODEX_WANTED = frozenset({b"item_completed", b"function_call", b"function_call_output",
                           b"custom_tool_call", b"custom_tool_call_output",
                           b"task_started", b"task_complete", b"turn_aborted"})
HEAD_WINDOW = 240


def _line_bounds(buf: bytes, i: int, start: int, end: int):
    """buf[start:end] 안의 위치 i가 든 줄의 (시작, 줄바꿈 위치). 줄바꿈이 없으면 (시작, -1)."""
    r = buf.rfind(b"\n", start, i)
    return (r + 1 if r >= 0 else start), buf.find(b"\n", i, end)


def _line_spans(buf: bytes, markers, start: int = 0, end: int = None):
    """markers 중 하나라도 든 줄의 (시작, 줄바꿈 위치). 줄로 다 쪼개지 않고 C 수준 find로만 찾는다
    (수 MB짜리 그림 줄·압축 줄을 매번 복사·검사하지 않게). 한 줄에서 표지를 찾으면 그 줄 끝으로 건너뛴다."""
    end = len(buf) if end is None else end
    found = set()
    for marker in markers:
        i = buf.find(marker, start, end)
        while i >= 0:
            s, e = _line_bounds(buf, i, start, end)
            if e < 0:
                break
            found.add((s, e))
            i = buf.find(marker, e, end)
    return sorted(found)
_USER_LINE = re.compile(rb'"type":\s*"user"')


def _epoch(text: Any) -> Optional[float]:
    if not isinstance(text, str) or not text:
        return None
    try:
        return datetime.fromisoformat(text.replace("Z", "+00:00")).timestamp()
    except ValueError:
        return None


class Fact(dict):
    """줄 하나에서 꺼낸 사실 하나. kind: "cu" | "result" | "turn_start" | "turn_end" | "prompt" | "context".

    prompt(사용자 요청 줄)·context(CU가 아닌 도구 호출 줄)는 개수에 들어가지 않는다. 4.2 열기가 건너뛰며 읽을
    '섬'(바이트 구간)을 남기는 데만 쓴다 - 글은 꺼내지 않는다.
    """


class ClaudeCodeSource:
    provider = "claude_code"
    label = "Claude Code"
    # 2: 사용자 요청·다른 도구 줄도 섬으로 남긴다(4.2)
    # 3: 앱 안 브라우저(Claude_Browser) 호출도 화면 조작 기록(browser)으로 센다 - 브라우저만 쓴 세션도 기록이 된다
    # 4: Claude in Chrome과 앱 하나를 다루는 도구(app_*)도 화면 조작으로 센다
    parser_version = 4
    reads_identity_from_head = False

    def roots(self, env=os.environ) -> List[str]:
        base = env.get("CLAUDE_CONFIG_DIR") or os.path.join(os.path.expanduser("~"), ".claude")
        return [os.path.join(base, "projects")]

    def list_files(self, root: str) -> List[str]:
        # 프로젝트 폴더 바로 아래의 대화 파일만. tool-results 같은 하위 폴더는 열지 않는다.
        return [p for p in glob.glob(os.path.join(glob.escape(root), "*", "*.jsonl")) if os.path.isfile(p)]

    def own_session(self, path: str, identity: Optional[dict]) -> Optional[str]:
        return os.path.splitext(os.path.basename(path))[0]

    def identify(self, head_line: bytes) -> Optional[dict]:
        return None

    @staticmethod
    def prefilter(line: bytes) -> bool:
        if _THINKING.search(line) and b'"tool_use"' not in line:
            return False            # 생각 글만 든 줄
        return (b"mcp__computer-use__" in line or b'"tool_result"' in line or b'"tool_use"' in line
                or _USER_LINE.search(line) is not None)

    _MARKERS = (b"mcp__computer-use__", b'"tool_result"', b'"tool_use"', b'"user"')

    def candidates(self, buf: bytes, max_len: int, start: int = 0, end: int = None):
        """buf[start:end](완성된 줄들) 안에서 prefilter를 통과하는 줄만 (시작, 끝, 줄). 결과는 줄마다 prefilter와 같다 -
        prefilter의 통과 조건에는 늘 이 표지 중 하나가 들어 있다(_USER_LINE은 '"user"'를 품는다)."""
        for s, e in _line_spans(buf, self._MARKERS, start, end):
            if 0 < e - s < max_len:
                line = buf[s:e]
                if self.prefilter(line):
                    yield s, e, line

    @staticmethod
    def is_prompt(obj: dict) -> bool:
        """사람이 친 요청 줄인가(도구 결과·명령 출력·압축 요약·끼워 넣은 안내는 아니다)."""
        if obj.get("type") != "user" or obj.get("isMeta") or obj.get("isCompactSummary") \
                or obj.get("isVisibleInTranscriptOnly") or obj.get("toolUseResult") is not None:
            return False
        content = (obj.get("message") or {}).get("content") if isinstance(obj.get("message"), dict) else None
        if isinstance(content, str):
            texts = [content]
        elif isinstance(content, list):
            if any(isinstance(b, dict) and b.get("type") == "tool_result" for b in content):
                return False
            texts = [b.get("text") for b in content if isinstance(b, dict) and b.get("type") == "text"]
        else:
            return False
        texts = [t for t in texts if isinstance(t, str) and t.strip()]
        return bool(texts) and not all(t.lstrip().startswith(("<command-", "<local-command", "<system-reminder",
                                                                "<task-notification", "Caveat:")) for t in texts)

    def classify(self, obj: dict, identity: Optional[dict], own: Optional[str], state: Optional[dict] = None) -> List[Fact]:
        session = obj.get("sessionId")
        if not isinstance(session, str) or not session:
            return []
        at = _epoch(obj.get("timestamp"))
        message = obj.get("message") if isinstance(obj.get("message"), dict) else {}
        content = message.get("content")
        if self.is_prompt(obj):
            return [Fact(kind="prompt", session=session, at=at)]
        if not isinstance(content, list):
            return []
        facts: List[Fact] = []
        if obj.get("type") == "assistant":
            for block in content:
                if not isinstance(block, dict) or block.get("type") != "tool_use":
                    continue
                name = block.get("name")
                native = block.get("id")
                if not isinstance(name, str) or not isinstance(native, str):
                    continue
                tool = claude_browser_tool(name)
                if tool is not None:
                    inp = block.get("input") if isinstance(block.get("input"), dict) else {}
                    members = browser_batch_members(inp) if tool == "browser_batch" else [(tool, inp)]
                    acting = any(browser_op(t, i)[0] == "act" for t, i in members)
                    facts.append(Fact(kind="cu", session=session, native=native, at=at, tool=tool,
                                      cu_kind="browser", acting=acting, apps=[]))
                    continue
                if not name.startswith(CLAUDE_PREFIX):
                    facts.append(Fact(kind="context", session=session, native=native, at=at))
                    continue
                tool = name[len(CLAUDE_PREFIX):]
                inp = block.get("input") if isinstance(block.get("input"), dict) else {}
                acting = tool in CLAUDE_ACTING or claude_app_acting(tool, inp)
                if tool == "computer_batch":
                    actions = inp.get("actions") if isinstance(inp.get("actions"), list) else []
                    acting = any(isinstance(a, dict) and a.get("action") in CLAUDE_ACTING for a in actions)
                apps = []
                if tool in ("request_access", "open_application"):
                    raw = inp.get("apps") if tool == "request_access" else [inp.get("app")]
                    apps = [a for a in (raw or []) if isinstance(a, str) and 0 < len(a) <= 60]
                facts.append(Fact(kind="cu", session=session, native=native, at=at, tool=tool,
                                  cu_kind="desktop", acting=acting, apps=apps))
        elif obj.get("type") == "user":
            for block in content:
                if isinstance(block, dict) and block.get("type") == "tool_result" and isinstance(block.get("tool_use_id"), str):
                    facts.append(Fact(kind="result", session=session, native=block["tool_use_id"], at=at))
        return facts

    @staticmethod
    def product(obj: dict) -> Optional[str]:
        version = obj.get("version")
        return version if isinstance(version, str) and len(version) < 40 else None


class CodexSource:
    provider = "codex"
    label = "Codex"
    # 2: 사용자 요청·다른 도구 줄도 섬으로 남긴다(4.2)
    # 3: 화면 조작 판정을 codex_js로(cua.*·만든 곳으로 확인한 탭 변수·Playwright 대상). 예전 판정(sky.*·정확히 tab.*)은
    #    실측 Codex 기록의 화면 조작 셀 대부분을 놓쳤다 - 이미 읽은 파일도 한 번 다시 읽어야 한다.
    # 4: Codex 0.166의 데스크톱 앱 변수(cua.getApp)를 브라우저 탭으로 세던 것을 데스크톱으로 - 다시 읽어야 한다
    parser_version = 7          # 7: 줄임말을 푸는 방법을 고침(2026-12-31)  6: Codex가 만든 줄임말로 한 조작도 센다(codex_helpers.py). 읽는 방법이 바뀌면 올려야 이미 센 기록을 다시 센다
    reads_identity_from_head = True

    def roots(self, env=os.environ) -> List[str]:
        base = env.get("CODEX_HOME") or os.path.join(os.path.expanduser("~"), ".codex")
        return [os.path.join(base, "sessions"), os.path.join(base, "archived_sessions")]

    def list_files(self, root: str) -> List[str]:
        # 등록부가 허용한 대화 파일만 연다. sqlite·인증·임시 파일은 열지 않는다.
        # Codex는 오래된 대화를 .jsonl.zst로 압축해 둔다. 압축하거나 푸는 사이 둘 다 있으면 풀린 쪽만 본다.
        # 폴더를 한 번만 돈다(os.walk). 실측(2026-12-15): 기록 836개(sessions/연/월/일)에서 glob 두 번이 2초를 넘겨
        # 찾기 한 번의 예산을 목록 만들기에 다 썼다.
        plain, packed = [], []
        for folder, _dirs, names in os.walk(root):
            for name in names:
                if not name.startswith("rollout-"):
                    continue
                if name.endswith(".jsonl"):
                    plain.append(os.path.join(folder, name))
                elif name.endswith(".jsonl" + zipped.SUFFIX):
                    packed.append(os.path.join(folder, name))
        have = set(plain)
        return plain + [p for p in packed if zipped.plain_name(p) not in have]

    def identify(self, head_line: bytes, *, for_open=False) -> Optional[dict]:
        """첫 줄 session_meta에서 필요한 칸만 꺼낸다. cwd는 열 때만 읽고 커서에는 남기지 않는다."""
        try:
            obj = json.loads(head_line)
        except ValueError:
            return None
        if not isinstance(obj, dict) or obj.get("type") != "session_meta":
            return None
        p = obj.get("payload") if isinstance(obj.get("payload"), dict) else {}
        sid = p.get("id")
        if not isinstance(sid, str) or not sid:
            return None
        source = p.get("source")
        subagent = isinstance(source, dict) and "subagent" in source
        parent = p.get("parent_thread_id")
        if not parent and subagent and isinstance(source.get("subagent"), dict):
            spawn = source["subagent"].get("thread_spawn")
            if isinstance(spawn, dict):
                parent = spawn.get("parent_thread_id")
        version = p.get("cli_version")
        originator = p.get("originator")
        fork_ord = p.get("forked_from_ordinal_exclusive")
        return {
            # 갈라진(fork) 세션이 만들어진 시각. 이보다 앞선 줄은 부모 이력의 사본이다 - 실측: 경계 번호
            # (forked_from_ordinal_exclusive)가 비어 있고 부모 이력 전체가 1번부터 복사된 fork가 있다.
            "forked_at": _epoch(p.get("timestamp")),
            "session_id": sid,
            **({"cwd": p["cwd"]} if for_open and isinstance(p.get("cwd"), str) else {}),
            "kind": "subagent" if subagent else "main",
            "parent": parent if isinstance(parent, str) else None,
            "forked_from": p.get("forked_from_id") if isinstance(p.get("forked_from_id"), str) else None,
            "forked_before": fork_ord if isinstance(fork_ord, int) and not isinstance(fork_ord, bool) else None,
            "product": originator if isinstance(originator, str) and len(originator) < 40 else "Codex",
            "version": version if isinstance(version, str) and len(version) < 40 else None,
        }

    def own_session(self, path: str, identity: Optional[dict]) -> Optional[str]:
        return (identity or {}).get("session_id")

    @staticmethod
    def _wanted_head(buf: bytes, s: int, e: int) -> bool:
        """줄 buf[s:e]를 풀어 볼 가치가 있나 - 첫머리의 payload 종류만 본다(classify가 사실을 만드는 종류뿐).
        압축 줄·토큰 기록·환경 줄은 payload 종류가 이 목록에 없어서 첫머리에서 바로 떨어진다."""
        if buf.find(b'"turn_context"', s, min(e, s + HEAD_WINDOW)) >= 0:
            return True
        m = _PAYLOAD_HEAD.search(buf, s, min(e, s + HEAD_WINDOW + 60))
        if not m or m.start() - s > HEAD_WINDOW or m.group(1) not in _CODEX_WANTED:
            return False
        if m.group(1) != b"item_completed":
            return True
        # 생각 글·AI 문장·압축 항목은 풀지 않는다(McpToolCall 줄은 예외 - 결과 글에 그 낱말이 들어 있을 수 있다).
        if not CODEX_SKIP_ITEM.search(buf, s, min(e, s + 4096)):
            return True
        return buf.find(b'"McpToolCall"', s, e) >= 0

    @classmethod
    def prefilter(cls, line: bytes) -> bool:
        return cls._wanted_head(line, 0, len(line))

    def candidates(self, buf: bytes, max_len: int, start: int = 0, end: int = None):
        """줄마다 prefilter와 같은 판정. '"payload"' 자리만 C 수준 find로 찾고, 통과한 줄만 잘라 낸다."""
        end = len(buf) if end is None else end
        i = buf.find(b'"payload"', start, end)
        while i >= 0:
            s, e = _line_bounds(buf, i, start, end)
            if e < 0:
                break
            if 0 < e - s < max_len and self._wanted_head(buf, s, e):
                yield s, e, buf[s:e]
            i = buf.find(b'"payload"', e, end)

    def classify(self, obj: dict, identity: Optional[dict], own: Optional[str], state: Optional[dict] = None) -> List[Fact]:
        """state: 이 파일(세션)에서 지금까지 확인한 탭·대상 변수 이름(codex_js.new_state). 스캐너가 커서에 둔다 -
        앞 셀에서 만든 탭을 뒤 셀에서 쓰기 때문이다. 이름 목록뿐이고 글자 값은 없다."""
        if not identity:
            return []
        session = identity["session_id"]
        ordinal = obj.get("ordinal")
        at = _epoch(obj.get("timestamp"))
        parent = identity.get("forked_from")
        if parent and ((identity.get("forked_before") is not None and isinstance(ordinal, int)
                        and ordinal < identity["forked_before"])
                       or (identity.get("forked_at") and at is not None and at < identity["forked_at"])):
            # fork 사본: 부모 세션의 이력이다. 부모 기록에 '사본 출처'로 붙이고, 같은 호출 번호는 한 번만 센다.
            session = parent
        p = obj.get("payload") if isinstance(obj.get("payload"), dict) else {}
        ptype = p.get("type")
        if obj.get("type") == "turn_context":
            return [Fact(kind="context", session=session, at=at)]
        if obj.get("type") == "event_msg" and ptype in ("task_started",):
            return [Fact(kind="turn_start", session=session, at=at)]
        if obj.get("type") == "event_msg" and ptype in ("task_complete", "turn_aborted"):
            return [Fact(kind="turn_end", session=session, at=at)]
        code = None
        native = None
        if obj.get("type") == "event_msg" and ptype == "item_completed":
            item = p.get("item") if isinstance(p.get("item"), dict) else {}
            itype = item.get("type")
            if itype == "McpToolCall" and item.get("server") in ("node_repl", "cua_repl") and item.get("tool") == "js":
                args = item.get("arguments") if isinstance(item.get("arguments"), dict) else {}
                code, native = args.get("code"), item.get("id")
            elif itype == "UserMessage":
                return [Fact(kind="prompt", session=session, at=at)]
            elif isinstance(itype, str) and itype not in ("Reasoning", "AgentMessage", "ContextCompaction"):
                return [Fact(kind="context", session=session, native=str(item.get("id") or ""), at=at,
                             work=itype in ("CommandExecution", "FileChange"))]
        elif obj.get("type") == "response_item" and ptype == "function_call" and p.get("name") == "js" and (
                p.get("namespace") in ("mcp__cua_repl", "mcp__node_repl")):
            code, native = p.get("arguments"), p.get("call_id")     # 옛 형식(Phase 0 9월 기록)
        elif obj.get("type") == "response_item" and ptype in (
                "function_call", "function_call_output", "custom_tool_call", "custom_tool_call_output"):
            return [Fact(kind="context", session=session, native=str(p.get("call_id") or ""), at=at,
                         work=ptype.endswith("_call") and p.get("name") in
                         ("shell", "shell_command", "exec_command", "apply_patch"))]
        if isinstance(code, dict):
            code = code.get("code")
        if not isinstance(code, str) or not isinstance(native, str):
            return [Fact(kind="context", session=session, at=at)] if ptype in ("item_completed", "function_call") else []
        from . import codex_js
        if isinstance(code, str) and code.lstrip().startswith("{") and '"code"' in code:
            try:                                # 옛 function_call 형식: arguments가 JSON 글이다
                code = json.loads(code).get("code") or ""
            except (ValueError, AttributeError):
                pass
        calls = codex_js.CellReader(state if state is not None else codex_js.new_state()).read(code)
        if not calls:
            return [Fact(kind="context", session=session, native=native, at=at)]
        acting = any(codex_js.kind_of(c)[0] == "action" for c in calls)
        desktop = any(c["family"] == "sky" for c in calls)
        return [Fact(kind="cu", session=session, native=native, at=at, tool=codex_js.tool_name(calls[0]),
                     cu_kind="desktop" if desktop else "browser", acting=acting, apps=[])]

    @staticmethod
    def product(obj: dict) -> Optional[str]:
        return None


from .antigravity import AntigravitySource

SOURCES = {s.provider: s for s in (ClaudeCodeSource(), CodexSource(), AntigravitySource())}


def source(provider: str):
    return SOURCES[provider]


def all_sources() -> Iterable:
    return SOURCES.values()
