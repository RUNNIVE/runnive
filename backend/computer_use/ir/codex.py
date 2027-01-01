# SPDX-FileCopyrightText: 2026 ORNel
# SPDX-License-Identifier: GPL-3.0-only
"""Codex 어댑터 — node_repl/js 셀(옛 cua_repl 포함)의 화면 조작 호출 + 맥락 항목 + 턴 → IR.

- 기본 동작은 JS 코드 글자 안에만 있다. 무엇이 화면 조작인지는 4.1 발견과 같은 codex_js가 정한다(sky.*·cua.*·
  만든 곳으로 확인한 탭 변수·Playwright 대상). 호출은 **코드 순서대로**, 인자는 글자 그대로(literal)일 때만 값을 쓰고
  변수·식이면 '모름'으로 둔다. 탭 변수는 앞 셀에서 만들어 뒤 셀에서 쓰므로 셀을 넘어 기억한다(self.js).
- Playwright 대상(getByRole·getByText·getByLabel·getByTestId·locator)은 IR 0.2 대상 모양 그대로 element로 둔다 -
  좌표로 낮추지 않는다. 두 번 고르기·nth·first처럼 지금 IR로 정확히 못 적는 대상은 element 없이 둔다(추측하지 않는다).
- Reasoning·AgentMessage·압축 줄은 풀지 않는다(sources.CODEX_SKIP_ITEM).
- fork 사본 줄(부모 이력)은 부모 세션 몫이다 - 4.1 스캐너와 같은 규칙(line_session).
- 셀 제목(title)은 모델이 쓴 짧은 설명이다. 이름 재료로만 쓰고 사실로 믿지 않는다.
- IR 0.4 공통 칸: sky.*는 surface=desktop, 탭·대상·cua·agent.browsers는 surface=browser(how=parsed_code).
  셀 안 원소의 시각은 셀(항목)의 시작·끝을 같이 쓴다(timing=item - 원소별 시각은 원본에 없다).
  evaluate는 op=script(효과 모름)다. 맥락 항목: 명령=shell/script, 파일 바꾸기=file/act, MCP=mcp.
"""

from __future__ import annotations

import json
import re
from typing import Any, Dict, List, Optional
from urllib.parse import unquote

import ui_elements

from .. import codex_js
from ..codex_js import lit as _lit
from ..sources import CODEX_SKIP_ITEM, CodexSource, _epoch
from . import media
from .model import READONLY_PREFIXES, SECRET_HINT, TraceIR, settle


def context_surface_op(itype: str, item: dict, readonly: bool):
    """맥락 항목 → (surface, op). 명령 실행은 코드 실행(script)이다 - 무엇을 바꿨는지 구조로 모른다."""
    if itype == "CommandExecution":
        return "shell", "script"
    if itype == "FileChange":
        return "file", "act"
    if itype == "ImageView":
        return "file", "observe"
    if itype == "WebSearch":
        return "other", "observe"
    if itype == "McpToolCall":
        return "mcp", "observe" if readonly else "act"
    return "other", "control"


def context_kind(itype: str, item: dict) -> Optional[str]:
    if itype == "CommandExecution":
        return "shell"
    if itype in ("FileChange", "ImageView"):
        return "file"
    if itype == "WebSearch":
        return "web"
    if itype == "McpToolCall":
        return "ornel" if item.get("server") == "ornel" else "other_tool"
    if itype in ("CollabAgentToolCall", "SubAgentActivity", "DynamicToolCall", "Extension"):
        return "other_tool"
    return None


# AI가 자기 일을 정리하는 도구(실측 0.177).
_SELF_TOOLS = frozenset({"update_running_summary", "load_workspace_dependencies"})


def _folder(value):
    """작업 폴더. 새 Codex(0.177 실측)는 완료 기록에 `file:///C:/…` 주소로 적는다 - 그대로 두면 명령을 돌릴 수 없다."""
    if not isinstance(value, str) or not value:
        return None
    if not value.lower().startswith("file:"):
        return value
    host, _, rest = unquote(value[5:]).removeprefix("//").partition("/")
    if host and host.lower() != "localhost":
        return f"//{host}/{rest}"
    return rest if re.match(r"[A-Za-z]:", rest) else "/" + rest


def _args(p):
    raw = p.get("arguments")
    if isinstance(raw, str):
        try:
            raw = json.loads(raw)
        except (ValueError, RecursionError):
            return {}
    return raw if isinstance(raw, dict) else {}


def _shell(value):
    if not isinstance(value, str):
        return "?"
    exe = value.replace("\\", "/").split("/")[-1].lower().removesuffix(".exe")
    return exe if exe in ("bash", "pwsh", "powershell", "cmd") else "?"


def _command(item, args):
    raw = item.get("command", args.get("cmd", args.get("command")))
    shell = _shell(item.get("shell", args.get("shell")))
    command = raw if isinstance(raw, str) else None
    if isinstance(raw, list) and raw and all(isinstance(v, str) for v in raw):
        shell = _shell(raw[0])
        # 인자 배열의 마지막 조각만 떼어 명령으로 만들지 않는다.
        switches = [v.lower() for v in raw[1:-1]]
        if ((shell in ("pwsh", "powershell") and switches[-1:] in (["-command"], ["-c"])
             and all(s in ("-noprofile", "-noninteractive", "-nologo") for s in switches[:-1]))
                or (shell == "cmd" and switches == ["/c"])
                or (shell == "bash" and raw[1:-1] in (["-c"], ["-lc"]))):
            command = raw[-1]
        else:
            shell = "?"
    data = {"shell": shell, "command": command}
    for source in (item, args):
        for key, scale in (("timeout_s", 1), ("timeout_ms", 1000)):
            value = source.get(key)
            if "timeout_s" not in data and type(value) in (int, float) and value >= 0:
                data["timeout_s"] = value / scale
        if "background" not in data and isinstance(source.get("background"), bool):
            data["background"] = source["background"]
    return data


def _edits(lines, *, unified):
    """한 덩이의 앞뒤 문맥까지 포함해 찾을 글과 바꿀 글로 옮긴다. 줄 수가 다르면 전부 보류한다."""
    result = []
    pos = 0
    while pos < len(lines):
        header = lines[pos]
        match = re.fullmatch(r"@@ -\d+(?:,(\d+))? \+\d+(?:,(\d+))? @@.*", header)
        if unified and not match:
            return []
        if header.startswith("@@"):
            if not unified and re.match(r"@@ -\d", header) and not match:
                return []
            pos += 1
        elif not unified and pos:
            return []
        old, new = [], []
        prev = None
        while pos < len(lines) and not lines[pos].startswith("@@"):
            line = lines[pos]
            pos += 1
            if line == r"\ No newline at end of file" and prev:
                for side in prev:
                    side[-1] = side[-1][:-1]
                prev = None
                continue
            if not line or line[0] not in " +-":
                return []
            prev = [old, new] if line[0] == " " else [old] if line[0] == "-" else [new]
            for side in prev:
                side.append(line[1:] + "\n")
        if match and (len(old), len(new)) != tuple(int(v or 1) for v in match.groups()):
            return []
        before, after = "".join(old), "".join(new)
        if not before or before == after:
            return []
        result.append({"old": before, "new": after, "all": False})
    return result


def _change(path, kind, content=None, diff=None, dest=None):
    if not isinstance(path, str) or not path:
        return []
    if kind == "add" and isinstance(content, str):
        return [{"op": "write", "path": path, "content": content}]
    if kind == "delete":
        return [{"op": "delete", "path": path}]
    if kind != "update":
        return []
    ops = []
    if isinstance(diff, str) and diff:
        if not diff.endswith("\n"):
            return []  # 잘린 마지막 줄을 완성된 줄로 보지 않는다
        edits = _edits(diff.removesuffix("\n").split("\n"), unified=True)
        if not edits:
            return []
        ops.append({"op": "edit", "path": path, "edits": edits})
    elif diff not in (None, ""):
        return []
    if dest is not None:
        if not isinstance(dest, str) or not dest:
            return []
        ops.append({"op": "move", "path": path, "dest": dest})
    return ops


def _changes(changes):
    files = []
    if not isinstance(changes, dict):
        return []
    for path, change in changes.items():
        if not isinstance(change, dict):
            return []
        ops = _change(path, change.get("type"), change.get("content"), change.get("unified_diff"),
                      change.get("move_path"))
        if not ops:
            return []
        files.extend(ops)
    return files


def _patch(text):
    """apply_patch 한 묶음. 끝이 없거나 한 파일이라도 해석하지 못하면 일부만 실행하지 않는다."""
    if not isinstance(text, str):
        return []
    lines = text.replace("\r\n", "\n").removesuffix("\n").split("\n")
    if lines[0] != "*** Begin Patch" or lines[-1] != "*** End Patch":
        return []
    files = []
    i = 1
    while i < len(lines) - 1:
        header = re.fullmatch(r"\*\*\* (Add|Delete|Update) File: (.+)", lines[i])
        if not header:
            return []
        kind, path = header.groups()
        i += 1
        dest = None
        if kind == "Update" and lines[i].startswith("*** Move to: "):
            dest = lines[i][13:]
            if not dest:
                return []
            i += 1
        start = i
        while not lines[i].startswith("*** "):
            i += 1
        body = lines[start:i]
        if kind == "Add" and all(line.startswith("+") for line in body):
            files.extend(_change(path, "add", "".join(line[1:] + "\n" for line in body)))
        elif kind == "Delete" and not body:
            files.extend(_change(path, "delete"))
        elif kind == "Update":
            if lines[i] == "*** End of File":
                i += 1
            if body:
                edits = _edits(body, unified=False)
                if not edits:
                    return []
                files.append({"op": "edit", "path": path, "edits": edits})
            elif not dest:
                return []
            if dest:
                files.extend(_change(path, "update", dest=dest))
        else:
            return []
    return files


def _details(item, p):
    args = _args(p)
    cwd = item.get("cwd") or args.get("workdir") or args.get("cwd")
    data = {"cwd": _folder(cwd)}
    if item.get("type") == "CommandExecution":
        data.update(_command(item, args))
    if item.get("type") == "FileChange":
        data["files"] = _changes(item.get("changes")) or _patch(p.get("input", args.get("patch")))
    return data


def _tree_lines(value, depth=0):
    """셀 결과가 다시 JSON으로 싸인 경우가 있다. 본문 칸만 따라가고 그림·다른 숫자는 보지 않는다."""
    if depth > 6:
        return
    if isinstance(value, str):
        if value.lstrip().startswith(("[", "{", '"')):
            try:
                obj = json.loads(value)
            except (ValueError, RecursionError):
                pass
            else:
                yield from _tree_lines(obj, depth + 1)
                return
        lines = [line.lstrip(" ") for line in value.splitlines()]
        localized = ui_elements._has_local_roles(lines)         # 0.179: 종류를 두 언어로 적는다(button (단추) 저장)
        for line in lines:
            parsed = ui_elements.parse_tree_line(line, localized)
            if parsed:
                yield parsed
    elif isinstance(value, list):
        for part in value:
            yield from _tree_lines(part, depth + 1)
    elif isinstance(value, dict):
        for key in ("text", "tree", "ax", "content"):
            if key in value:
                yield from _tree_lines(value[key], depth + 1)


def _pair(value):
    if isinstance(value, dict):
        value = [value.get("x"), value.get("y")]
    if isinstance(value, (tuple, list)) and len(value) == 2 and all(type(n) in (int, float) for n in value):
        return tuple(value)


def _array(args, *names):
    for name in names:
        if name in args:
            return args[name].get("array")


def _keys(value):
    if isinstance(value, list) and value and all(isinstance(k, str) and k for k in value):
        value = "+".join(value)
    if not isinstance(value, str) or not value:
        return None
    aliases = {"return": "enter", "escape": "esc", "back_space": "backspace", "control": "ctrl",
               "control_l": "ctrl", "control_r": "ctrl", "shift_l": "shift", "shift_r": "shift",
               "alt_l": "alt", "alt_r": "alt", "super_l": "windows", "super_r": "windows",
               "win": "windows", "arrowleft": "left", "arrowright": "right", "arrowup": "up",
               "arrowdown": "down", "pageup": "page_up", "pagedown": "page_down", "spacebar": "space",
               "kp_enter": "enter", "kp_add": "plus", "kp_subtract": "-", "kp_decimal": ".",
               "kp_divide": "/", "kp_multiply": "*", "multiply": "*", "divide": "/", "subtract": "-",
               "add": "plus", "minus": "-", "equal": "=", "period": ".", "comma": ",", "slash": "/",
               "backslash": "\\", "semicolon": ";", "bracketleft": "[", "bracketright": "]",
               "grave": "\x60", "apostrophe": "'"}
    if value == " ":
        return "space"
    if value.endswith("+"):
        value = value[:-1] + "plus" if value == "+" or value.endswith("++") else "?"
    return "+".join(aliases.get(k.strip().lower(), k.strip()) for k in value.split("+"))



def name_of(p):
    return p.get("name") if p.get("type") == "custom_tool_call" else None



def _named_to_skip(code: str, title: str) -> bool:
    """코드가 이 제목을 **빼려고** 적었나: title !== '하나', !w.title.includes('하나'), find('하나') ? ws[1] : ws[0].
    제목이 적혀 있다는 것만으로 그 창이라고 하면 반대 창에 묶인다."""
    t = re.escape(title)
    return bool(re.search(rf"!==?\s*['\"`]{t}|['\"`]{t}['\"`]\s*!==?|!\s*\(?\s*[\w$.?\s]*\.\s*\w+\(\s*['\"`/][^'\"`/\n]*{t}"
                          rf"|!\s*/[^/\n]*{t}|{t}[^;\n?]*\)\s*\?(?![.?])", code))


class CodexAdapter:
    provider = "codex"
    version = 12          # 12: 창마다 변수를 기억하고 모르는 창·모르는 칸을 짐작하지 않는다, 두 언어 요소 이름
    #                      7: 짝이 없는 호출, 명령·파일 내용, 번호·키·끌기·스크롤
    #                     11: Codex가 만든 줄임 함수(0.179)를 풀고, 앱 목록·창 상태 출력으로 창을 안다
    #                     10: 웹 검색·자기 정리는 재생 불필요, clock.sleep은 기다리기
    #                      9: 안의 일이 따로 적힌 묶음 실행(exec)은 겉포장으로
    #                      8: file:// 주소로 적힌 작업 폴더를 경로로
    #                      5: 번호로 고른 데스크톱 요소(element_index) → 접근성 줄의 종류·이름·ID(ax)
    #                      6: 클릭의 보조키·버튼·누른 횟수 칸(modifiers·button·clickCount)을 버리지 않는다
    #                      7: Codex가 만든 줄임 함수(0.179)를 풀고, 앱 목록·창 상태 출력으로 창을 안다

    def __init__(self, ir: TraceIR, identity: Optional[dict]):
        self.ir = ir
        self.identity = identity or {}
        self.turn_id = "start"
        self.frame: Optional[tuple] = None
        self.shots: Dict[str, tuple] = {}       # 지난 캡처의 screenshotId → 크기. 맨 앞이 앱 창, 뒤는 뜬 대화 상자 등이다
        self.main_shot: Optional[str] = None
        self.app: Optional[str] = None
        self.windows: Dict[Any, str] = {}
        self.window_info: Dict[Any, Dict[str, str]] = {}    # 창 id → {title, app}(메모리. 4.3 창 바인딩용)
        self.cur_window: Optional[Dict[str, str]] = None
        self.win_vars: Dict[str, Any] = {}      # 창이 담긴 식(w·state.window) → 창 id 또는 {title, app}. None은 어느 창인지 모름
        self.used: List[Any] = []               # 지금까지 조작하거나 본 창(id, 모르면 앱 이름)
        self.secret_apps: Dict[str, bool] = {}  # 앱 → 마지막으로 읽은 화면에 비밀번호 칸이 있었나
        self.listed: List[Any] = []             # 마지막으로 출력한 창 목록의 창 id
        self.cells: Dict[str, List[Dict[str, Any]]] = {}
        self.js = codex_js.CellReader(keep_targets=True)      # 셀을 넘어 기억하는 탭·대상 변수(메모리)
        self.timing = "item"
        # 마지막 창 상태(get_window_state)에서 AI가 출력한 접근성 줄: 번호 → {role, name, id}. 번호는 그 상태에서만
        # 맞으므로 새 창 상태를 찍으면 통째로 바꾼다(출력하지 않았으면 비운다 - 옛 번호로 엉뚱한 요소를 고르지 않게).
        self.ax: Dict[int, Dict[str, Any]] = {}
        self.ax_window = None
        self.ax_info = None                     # 그 번호들이 있던 창 {title, app}
        self.pending = {}
        self.open_exec = set()      # 결과가 아직 안 온 묶음 실행(exec)
        self.wrapped = set()        # 그 사이 안에서 한 일이 완료 기록으로 따로 적힌 exec
        self.completed = set()
        self.cwd = _folder(self.identity.get("cwd"))

    @staticmethod
    def wanted(line: bytes) -> bool:
        return CodexSource.prefilter(line)

    def line_session(self, obj: dict) -> Optional[str]:
        ident = self.identity
        session = ident.get("session_id")
        parent = ident.get("forked_from")
        ordinal = obj.get("ordinal")
        at = _epoch(obj.get("timestamp"))
        if parent and ((ident.get("forked_before") is not None and isinstance(ordinal, int)
                        and ordinal < ident["forked_before"])
                       or (ident.get("forked_at") and at is not None and at < ident["forked_at"])):
            return parent
        return session

    # ---------------------------------------------------------------- 줄 하나
    def feed(self, obj: dict, path: str, start: int, end: int):
        if obj.get("type") not in ("event_msg", "response_item", "turn_context"):
            return
        session = self.line_session(obj)
        if session != self.ir.session_id:
            self.ir.stats["copies_dropped"] += 1
            return
        p = obj.get("payload") if isinstance(obj.get("payload"), dict) else {}
        if obj.get("type") == "turn_context":
            if isinstance(p.get("cwd"), str):
                self.cwd = _folder(p["cwd"])
            return
        ptype = p.get("type")
        at = _epoch(obj.get("timestamp"))
        if ptype in ("task_started", "task_complete", "turn_aborted"):
            turn_id = str(p.get("turn_id") or self.turn_id)
            if ptype == "task_started":
                self.turn_id = turn_id
                self.ir.turn(turn_id, at)
            else:
                turn = self.ir.turn(turn_id, at)
                turn["status"] = "aborted" if ptype == "turn_aborted" else "ok"
            return
        if ptype == "item_completed":
            item = p.get("item") if isinstance(p.get("item"), dict) else {}
            if p.get("turn_id"):
                self.turn_id = str(p["turn_id"])
            t0 = p.get("started_at_ms") / 1000 if isinstance(p.get("started_at_ms"), (int, float)) else at
            t1 = p.get("completed_at_ms") / 1000 if isinstance(p.get("completed_at_ms"), (int, float)) else at
            self.timing = "item" if isinstance(p.get("completed_at_ms"), (int, float)) else "line"
            native = str(item.get("id") or f"item@{start}")
            if item.get("type") in ("Reasoning", "AgentMessage", "ContextCompaction", "UserMessage"):
                self._item(item, t0, t1, path, start, end)
                return
            if native in self.completed:
                return
            self.completed.add(native)
            self.wrapped |= self.open_exec
            request = self.pending.pop(native, None)
            self._item(item, t0, t1, path, start, end, request[0] if request else {})
        elif obj.get("type") == "response_item" and ptype in ("function_call", "custom_tool_call"):
            native = str(p.get("call_id") or f"call@{start}")
            if native in self.completed:
                # 완료 줄이 먼저 온 경우에도 요청에만 있는 제한 시간 등을 보충한다.
                ev = self.ir.by_native.get(native)
                if ev and ev["kind"] in ("shell", "file"):
                    args = _args(p)
                    if not ev.get("cwd") and isinstance(args.get("workdir") or args.get("cwd"), str):
                        ev["cwd"] = _folder(args.get("workdir") or args.get("cwd"))
                    if ev["kind"] == "shell":
                        for key, value in _command({}, args).items():
                            if value is not None:
                                ev.setdefault(key, value)
                    elif not ev.get("files") and p.get("name") == "apply_patch":
                        ev["files"] = _patch(p.get("input", args.get("patch")))
                return
            if native not in self.pending:
                if name_of(p) == "exec":
                    self.open_exec.add(native)
                self.pending[native] = (p, self.turn_id, at, path, start, end, len(self.ir.events), self.cwd)
                self._function_call(p, at, path, start, end)
        elif obj.get("type") == "response_item" and ptype in ("function_call_output", "custom_tool_call_output"):
            self.open_exec.discard(str(p.get("call_id")))
            cell = self.cells.get(str(p.get("call_id")))
            if cell and all(e["outcome"] == "unknown" for e in cell):
                output = p.get("output")
                if isinstance(output, list):
                    self._remember_ax(cell, [c for c in output if isinstance(c, dict)], False)
                elif isinstance(output, str):
                    self._remember_ax(cell, [{"type": "text", "text": output}], False)
                # 출력이 있다는 사실만으로 성공했다고 정하지 않는다.

    def _item(self, item: dict, t0, t1, path, start, end, request=None):
        itype = item.get("type")
        if itype in ("Reasoning", "AgentMessage", "ContextCompaction"):
            return
        if itype == "UserMessage":
            turn = self.ir.turn(self.turn_id, t0)
            texts = [c.get("text", "") for c in item.get("content") or [] if isinstance(c, dict)]
            turn["request"] = (turn["request"] + "\n" + "\n".join(t for t in texts if isinstance(t, str)))[-20_000:]
            return
        if itype == "McpToolCall" and item.get("server") in ("node_repl", "cua_repl") and item.get("tool") == "js":
            args = _args(item) or _args(request or {})
            native = str(item.get("id") or f"item@{start}")
            evs = self.cells.get(native)
            if evs is None:
                evs = self._cell(native, args.get("code"), args.get("title"), t0, [path, start, end])
            if evs is None:
                if isinstance(args.get("code"), str) and args["code"].strip():
                    self.ir.skip(native, "js", "화면 조작이 아닌 코드 실행입니다. RUNNIVE에 같은 실행기가 없습니다.", "reask",
                                 self.turn_id)
                else:
                    self.ir.unreadable(native, "js", self.turn_id)
                return
            self._cell_result(evs, item, t1, path, start, end)
            return
        native = str(item.get("id") or f"item@{start}")
        if itype == "McpToolCall" and item.get("server") == "node_repl":
            self.ir.skip(native, str(item.get("tool") or itype), "코드 실행기를 다시 켠 것이라 재생할 동작이 아닙니다.",
                         turn_id=self.turn_id)          # js_reset 등 셀 관리
            return
        if itype == "Extension" and item.get("kind") == "web.search":
            self.ir.skip(native, "web.search", "웹을 검색한 것이라 재생할 동작이 아닙니다.", turn_id=self.turn_id)
            return
        if itype == "Extension" and item.get("kind") == "clock.sleep" and isinstance(item.get("durationMs"), (int, float)):
            ev = self.ir.add(native_id=native, turn_id=self.turn_id, cls="control", kind="wait", at=t0, tool="clock.sleep",
                             seconds=max(0.0, float(item["durationMs"]) / 1000.0), surface="other", op="control",
                             src=[path, start, end])
            settle(ev, "ok", t1, self.timing, None)
            return
        if str(item.get("tool") or "") in _SELF_TOOLS:
            self.ir.skip(native, str(item["tool"]), "AI가 자기 일을 정리한 것이라 재생할 동작이 아닙니다.", turn_id=self.turn_id)
            return
        kind = context_kind(itype, item)
        if kind is None:
            self.ir.unreadable(native, str(itype or "?"), self.turn_id)
            return
        tool = {"CommandExecution": "셸 명령", "FileChange": "파일 변경", "ImageView": "이미지 파일 보기",
                "WebSearch": "웹 검색"}.get(itype) or str(item.get("tool") or itype)[:40]
        denied = item.get("status") in ("declined", "denied", "rejected")
        failed = denied or item.get("status") in ("failed", "error", "cancelled", "aborted") or (isinstance(item.get("exit_code"), int) and item["exit_code"] != 0) \
            or (isinstance(item.get("result"), dict) and item["result"].get("isError"))
        readonly = itype in ("ImageView", "WebSearch") or (
            itype == "McpToolCall" and str(item.get("tool") or "").startswith(READONLY_PREFIXES))
        surface, op = context_surface_op(itype, item, readonly)
        details = _details(item, request or {})
        if itype in ("CommandExecution", "FileChange") and not details["cwd"]:
            details["cwd"] = self.cwd
        ev = self.ir.add(native_id=native, turn_id=self.turn_id, cls="context", kind=kind, at=t0, tool=tool,
                         app=self.app, readonly=readonly, surface=surface, op=op, src=[path, start, end],
                         **details)
        outcome = "error" if failed else "unknown" if item.get("status") == "unknown" else "ok"
        settle(ev, outcome, t1, self.timing, "denied" if denied else None)
        if not failed and isinstance(item.get("result"), dict):
            for c in item["result"].get("content") or []:
                if isinstance(c, dict) and c.get("type") == "text":
                    self.ir.observe_text(c.get("text"))
        if itype == "CommandExecution" and not failed:
            self.ir.observe_text(item.get("aggregated_output") if isinstance(item.get("aggregated_output"), str) else None)

    def _function_call(self, p: dict, at, path=None, start=None, end=None):
        name = p.get("name")
        if p.get("namespace") in ("mcp__cua_repl", "mcp__node_repl") and name == "js":
            args = _args(p)
            if not args and isinstance(p.get("arguments"), str) and not p["arguments"].lstrip().startswith("{"):
                args = {"code": p["arguments"]}
            native = str(p.get("call_id") or "")
            if native and native not in self.cells and isinstance(args, dict):
                self._cell(native, args.get("code"), args.get("title"), at, [path, start, end])
            return
        if name == "update_plan":
            plan = _args(p).get("plan")
            if not isinstance(plan, list):
                return
            items = [{"text": str(x.get("step") or "")[:200], "status": x.get("status")} for x in plan if isinstance(x, dict)]
            self.ir.plans.append({"at": at, "items": items, "turn_id": self.turn_id})
            return

    # ---------------------------------------------------------------- 셀
    def _cell(self, native: str, code, title, at, src=None) -> Optional[List[Dict[str, Any]]]:
        if not isinstance(code, str):
            return None
        calls = self.js.read(code)
        if not calls:
            return None
        title = title.strip()[:160] if isinstance(title, str) and title.strip() else None
        evs = []
        state_in_cell = False       # 이 셀 안에서 먼저 창 상태를 찍었나(그 뒤의 번호는 이 셀 출력 기준이라 모른다)
        for k, call in enumerate(calls):
            fam, method, args, positional = call["family"], call["method"], call["args"], call["positional"]
            nid = native if k == 0 else f"{native}#{k}"
            op = codex_js.op_of(call)
            base = dict(native_id=nid, turn_id=self.turn_id, at=at, call=native, tool=codex_js.tool_name(call),
                        cu=True, description=title, call_title=title, surface="desktop" if fam == "sky" else "browser",
                        op=op, how="parsed_code", src=src)
            if op == "script":
                base["readonly"] = None          # 페이지 코드가 무엇을 바꿨는지 모른다
            elif op == "control":
                base["readonly"] = False
            if fam == "sky":
                window = _lit(args, "window", "windowId", "window_id")
                where = call.get("where")               # 창 값의 열쇠(codex_js.Values). 이름이 같아도 새로 담았으면 다르다
                held = self._held(where) if window is None else None
                if window is None and isinstance(held, (int, str)):
                    window = held
                if method in ("launch_app", "open_app"):
                    app = _lit(args, "app", "name") or (positional[0].get("literal") if positional else None)
                    if isinstance(app, str):
                        self.app = app[:60]
                if method == "get_window":
                    app = _lit(args, "app")
                    if isinstance(app, str):
                        self.app = app[:60]
                        if _lit(args, "id") is not None:
                            self.windows[_lit(args, "id")] = self.app
                if window is not None and window in self.windows and (held is None or self._several()):
                    self.app = self.windows[window]
                if window is not None and window in self.window_info:
                    self.cur_window = self.window_info[window]
                elif method == "get_window" and _lit(args, "id") in self.window_info:
                    self.cur_window = self.window_info[_lit(args, "id")]
                elif isinstance(held, dict):
                    self.cur_window = held
                elif self.cur_window is None:
                    # 창 인자가 변수(w)면 코드에 글자 그대로 적힌 창 제목으로 고른다(Phase 1 규칙).
                    named = [w for w in self.window_info.values() if w["title"] and w["title"] in code
                             and not _named_to_skip(code, w["title"])]
                    if len(named) == 1:
                        self.cur_window = named[0]
                    elif window is None and len(self.listed) == 1 and method in ("get_window", "activate_window"):
                        # Codex가 목록을 창 하나로 좁혀 출력한 뒤 변수로 그 창을 골랐다(0.179: matches[0]).
                        self.cur_window = self.window_info[self.listed[0]]
                self._use(_lit(args, "id") if method == "get_window" else window)
                base["window"] = self.cur_window
                base["window_id"] = window
                base["window_expr"] = where
                blind = window is None and held is None and "window" in args and self.cur_window is None \
                    and len(self.window_info) > 1       # 창이 여럿인 목록만 봤고 어느 것을 넘겼는지 모른다
                if codex_js.kind_of(call)[0] == "action" and (blind or self._window_unknown(window, where, held)):
                    base["window"], base["window_lost"] = None, True        # 마지막 창이라고 짐작하지 않는다
                base["app"] = self.app
            else:
                base["app"] = self.app or "브라우저"
                base["page"] = True           # 탭 안 좌표는 페이지 좌표다(창 캡처 좌표가 아니다)
            want = _lit(args, "id") if fam == "sky" and method == "get_window" else None
            if fam == "sky" and ("element_index" in args or "elementIndex" in args):
                self._attach_ax(base, args, state_in_cell)
            if call.get("maybe"):
                base["maybe"] = True             # 셀에 바로 적은 if (…) 안의 조작
            ev = self._call_event(call, base)
            if fam == "sky" and codex_js.SKY_OBS.get(method) == "window_state":
                state_in_cell = True
                self.ax = {}
            if want is not None:
                ev["want_window"] = want         # 같은 셀의 창 목록 결과를 읽은 뒤 고른다
            evs.append(ev)
        self.cells[native] = evs
        return evs

    # ---- 창이 여럿일 때: 어느 창에서 한 동작인가
    def _held(self, where: Optional[str]) -> Any:
        """창 값의 열쇠 → 창 번호나 창. 글에 적힌 번호, 상태 출력에서 알게 된 것, 목록에서 고른 조건 순서로 본다."""
        if not where:
            return None
        if where.startswith("#id:"):
            return int(where[4:]) if re.fullmatch(r"-?\d+", where[4:]) else where[4:]
        found = re.fullmatch(r"(?:find:(\w+)|list:(\w+)\[0\])", where)
        test = self.js.values.finds.get(found.group(1) or found.group(2)) if found else None
        if where in self.win_vars or not test:
            return self.win_vars.get(where)
        rule = any if test[0] == "any" else all
        hits = [k for k, w in self.window_info.items() if rule(
            m in f"{w['title']}\n{w['app']}".lower() if isinstance(m, str) else m.search(f"{w['title']}\n{w['app']}") for m in test[1])]
        return hits[0] if len(hits) == 1 else None

    def _use(self, window: Any):
        """본 창을 적어 둔다. 창 id를 모르면 앱 이름으로 센다(같은 창의 제목은 자주 바뀐다)."""
        if isinstance(window, dict):
            window = next((k for k, w in self.window_info.items() if w == window), None) or window["app"]
        if window is not None and window not in self.used:
            self.used.append(window)

    def _several(self) -> bool:
        ids = [w for w in self.used if w in self.window_info or isinstance(w, int)]
        apps = {self.window_info[w]["app"] for w in ids if w in self.window_info}
        return len(ids) + len([w for w in self.used if w not in ids and w not in apps]) > 1

    def _window_unknown(self, window: Any, where: Optional[str], held: Any) -> bool:
        if window is not None:
            return window not in self.window_info and self._several()
        if held is not None or where is None:
            return False
        # 다른 창은 아는데 이 변수가 어느 창인지는 모른다. 창이 하나뿐일 때만 그 창이라고 본다.
        return self._several() or bool(self.used or self.win_vars) and len(self.window_info) != 1

    def _attach_ax(self, base: Dict[str, Any], args: Dict[str, Any], state_in_cell: bool):
        """번호로 고른 요소(element_index) → 그 번호의 종류·이름·ID. 근거가 확실할 때만 ax를 붙인다:
        번호가 글자 그대로이고, 이 셀 안에서 새로 찍은 창 상태가 아니며, 지난 상태 출력에 그 번호 줄이 있을 때.
        ax_wanted는 늘 붙인다 - 변환기가 이 동작을 '지금 포커스에 입력'·'좌표 없음'으로 잘못 옮기지 않게."""
        base["ax_wanted"] = True
        index = _lit(args, "element_index", "elementIndex")
        if type(index) is not int:
            return
        base["element_index"] = index
        window = base.get("window_id")
        if state_in_cell or (self.ax_window != window and None not in (self.ax_window, window)) \
                or (self._several() and base.get("window") != self.ax_info):
            return
        line = self.ax.get(index)
        identity = ui_elements.identity_of(line) if line else None
        if identity:
            base["ax"] = identity

    def _remember_ax(self, evs, content, error: bool):
        """창 상태를 찍은 셀이면, 그 출력의 접근성 줄로 번호 표를 바꾼다(없으면 비운다)."""
        states = [e for e in evs if e.get("surface") == "desktop" and e.get("kind") == "window_state"]
        if not states:
            return
        self.ax_window, self.ax_info = states[-1].get("window_id"), self.cur_window
        table: Dict[int, Dict[str, Any]] = {}
        if not error and len(states) == 1:
            conflicts = set()
            for c in content:
                if c.get("type") in ("text", "output_text") and isinstance(c.get("text"), str):
                    for line in _tree_lines(c["text"]):
                        idx = line["index"]
                        if idx in table and ui_elements.identity_of(table[idx]) != ui_elements.identity_of(line):
                            conflicts.add(idx)
                        table[idx] = line
            for idx in conflicts:
                table.pop(idx, None)
        self.ax = table
        if table and self.cur_window:           # 이 앱의 지금 화면에 비밀번호 칸이 있나(어느 칸인지 모르고 친 글을 가린다)
            self.secret_apps[self.cur_window["app"]] = any(SECRET_HINT.search(str(line.get("name") or "")) for line in table.values())

    def _call_event(self, call, base):
        ir = self.ir
        fam, method, args, positional = call["family"], call["method"], call["args"], call["positional"]
        cls, kind = codex_js.kind_of(call)
        pos = lambda i: positional[i].get("literal") if len(positional) > i and "literal" in positional[i] else None  # noqa: E731
        element = call.get("element")
        if element:
            base["element"] = element
        if call.get("complex"):
            base["target_complex"] = True     # 대상은 있었으나 지금 IR로 정확히 못 적는다
        if cls == "observation":
            ev = ir.add(cls="observation", kind=kind, **base)
            ev["wants_image"] = (fam != "sky" and kind == "screenshot") or bool(_lit(args, "include_screenshot"))
            ev["method"] = method
            return ev
        if cls == "control":
            if kind == "wait":
                ms = pos(0) if pos(0) is not None else _lit(args, "timeout", "ms")
                seconds = ms / 1000.0 if isinstance(ms, (int, float)) and not isinstance(ms, bool) else None
                return ir.add(cls="control", kind="wait", seconds=seconds, **base)
            return ir.add(cls="control", kind=kind, **base)
        if kind in ("pointer.click", "pointer.scroll", "pointer.drag"):
            shot = _lit(args, "screenshotId", "screenshot_id") or self._shot_at(args.get("screenshotId"))
            size = self.shots.get(shot) if shot is not None else self.frame
            if shot is not None and shot != self.main_shot:
                base["other_shot"] = True

            def point_of(pair):
                if pair:
                    return {"x": pair[0], "y": pair[1], "fw": size[0] if size and fam == "sky" else None,
                            "fh": size[1] if size and fam == "sky" else None}

            first = _pair((_lit(args, "x"), _lit(args, "y"))) or _pair(_array(args, "coordinate", "position"))
            if positional:
                first = first or _pair(positional[0].get("array"))
            point = point_of(first)
        if kind == "pointer.click":
            count = 2 if method in ("double_click", "dblclick") else 1
            clicks = _lit(args, "clickCount", "click_count", "clicks", "num_clicks", "count")
            if isinstance(clicks, (int, float)) and not isinstance(clicks, bool) and clicks > count:
                count = int(clicks) if clicks == int(clicks) else clicks
            how = _modifiers(args, positional if fam == "locator" else ())
            if fam == "locator" and any(args.get(k, {"literal": 0}).get("literal", "?") != 0 for k in ("delay", "position")):
                how = "?"                       # 길게 누르기·대상 안의 다른 자리 누르기 - 그냥 누르는 것과 결과가 다르다
            if clicks is None and any(k in args for k in ("clickCount", "click_count", "clicks", "num_clicks", "count")) \
                    or _unread_options(args, ("clickCount", "click_count", "clicks", "num_clicks", "count", "button", "mouse_button",
                                              "modifiers")):
                how = "?"                       # 누른 횟수를 변수로 넘겼거나, 뜻을 모르는 칸이 있다 - 보통 클릭이라고 짐작하지 않는다
            button = "right" if method == "right_click" else _lit(args, "button", "mouse_button") or "left"
            if ("button" in args or "mouse_button" in args) and _lit(args, "button", "mouse_button") is None:
                button = "?"                    # 변수로 넘긴 버튼 - 왼쪽이라고 짐작하지 않는다
            return ir.add(cls="action", kind=kind, point=point, button=str(button),
                          count=count, modifiers=how, target_name=_name(args), **base)
        if kind == "text.input":
            if fam == "locator":
                text = pos(0)
                mode = "replace_value" if method == "fill" else "type_into"
            elif fam == "sky" and method == "set_value":
                text = _lit(args, "value", "text") if args.get("value") or args.get("text") else pos(0)
                mode = "replace_value"          # 번호로 고른 칸의 값을 통째로 바꾼다
            else:
                text = _lit(args, "text", "value")
                if not ("text" in args or "value" in args):
                    text = pos(0)
                mode = None
            if method in ("paste", "cua.paste", "dom_cua.paste"):
                base["delivery"] = "paste"
            if _unread_options(args, ("modifiers",), _TEXT_OPTION):
                mode = "?"                      # 글 뒤에 Enter를 누르거나 칸을 비우는 설정 - 글만 넣으면 다른 결과가 된다
            if fam == "sky" and self.secret_apps.get((base.get("window") or {}).get("app")):
                base["secret_near"] = True
            return ir.add(cls="action", kind=kind, text=text if isinstance(text, str) else None,
                          text_unknown=not isinstance(text, str), target_name=_name(args), mode=mode, **base)
        if kind == "key.press":
            keys = _lit(args, "key", "keys", "combo") or _array(args, "keys", "combo") or pos(0)
            if keys is None and positional:
                keys = positional[0].get("array")
            if method == "hotkey" and len(positional) > 1:
                keys = [p.get("literal") for p in positional]
            chord = _keys(keys)
            modifiers = _modifiers(args)
            if modifiers and chord:
                chord = _keys(modifiers) + "+" + chord
            if "repeat" in args:
                repeat = _lit(args, "repeat")
                base["repeat"] = repeat if type(repeat) is int else "?"
            elif _unread_options(args, ("key", "keys", "combo", "modifiers")):
                base["repeat"] = "?"            # count·hold_ms처럼 몇 번·얼마나 눌렀는지 정하는 칸
            return ir.add(cls="action", kind=kind, keys=chord, raw_keys=keys, **base)
        if kind == "pointer.scroll":
            direction = _lit(args, "direction", "scroll_direction") or pos(1)
            amount = _lit(args, "amount", "scroll_amount", "clicks")
            if amount is None:
                amount = pos(2)
            if type(amount) not in (int, float) and (len(positional) > 2 or any(
                    k in args for k in ("amount", "scroll_amount", "clicks", "pages", "lines", "ticks", "distance"))) \
                    or _lit(args, "unit", "units", "by") not in (None, "click", "clicks", "tick", "ticks", "wheel") \
                    or any(k in args and _lit(args, k) is None for k in ("unit", "units", "by")):
                amount = "?"                    # 양을 적었는데 읽지 못했거나 단위가 다르다 - 기본 칸 수로 짐작하지 않는다
            dx, dy = _lit(args, "scrollX", "deltaX"), _lit(args, "scrollY", "deltaY")
            if dx is not None or dy is not None:
                # 페이지의 픽셀 이동량을 휠 눈금으로 바꾸지 않는다.
                base.update(delta_x=dx, delta_y=dy, unit="pixel")
            return ir.add(cls="action", kind=kind, point=point, modifiers=_modifiers(args),
                          direction=direction if isinstance(direction, str) else None,
                          amount=amount if type(amount) in (int, float) or amount == "?" else None, **base)
        if kind == "pointer.drag":
            a = _pair(_array(args, "from", "start", "start_coordinate")) or _pair(
                (_lit(args, "start_x", "startX", "x1", "from_x", "fromX"), _lit(args, "start_y", "startY", "y1", "from_y", "fromY")))
            b = _pair(_array(args, "to", "end", "end_coordinate")) or _pair(
                (_lit(args, "end_x", "endX", "x2", "to_x", "toX"), _lit(args, "end_y", "endY", "y2", "to_y", "toY")))
            if len(positional) > 1:
                b = b or _pair(positional[1].get("array"))
            points = _array(args, "path")
            if points and len(points) >= 2 and all(_pair(p) for p in points):
                base["path_points"] = [point_of(_pair(p)) for p in points]
                a, b = _pair(points[0]), _pair(points[-1])
            how = _modifiers(args)
            if _unread_options(args, ("button", "mouse_button", "modifiers")) or any(
                    k in args and _lit(args, k) not in ("left", 0) for k in ("button", "mouse_button")):
                how = how or "?"                # 오른쪽 버튼·보조키·길게 누르기 - 보통 끌기라고 짐작하지 않는다
            return ir.add(cls="action", kind=kind, point=point_of(a) or point, point2=point_of(b), modifiers=how, **base)
        if kind == "app.open":
            return ir.add(cls="action", kind=kind, target_app=self.app, **base)
        if kind == "browser.navigate":
            url = _lit(args, "url") or pos(0)
            return ir.add(cls="action", kind=kind, url=url if isinstance(url, str) else None, **base)
        return ir.add(cls="action", kind=kind, **base)

    def _cell_result(self, evs, item: dict, t1, path, start, end):
        result = item.get("result") if isinstance(item.get("result"), dict) else {}
        denied = item.get("status") in ("declined", "denied", "rejected")
        error = bool(result.get("isError")) or denied or item.get("status") in ("failed", "error", "cancelled")
        content = [c for c in result.get("content") or [] if isinstance(c, dict)]
        done_before = _ran_before_failure(evs, content) if error else 0
        for k, ev in enumerate(evs):
            failed = error and k >= done_before
            settle(ev, "error" if failed else "ok", t1, self.timing, "denied" if denied else None)
            if failed:
                ev["error_kind"] = "error"
        images = media.images_in(content)
        shots = [e for e in evs if e.get("wants_image")] or [evs[-1]]
        ids = _shot_ids(content)
        for i, data in enumerate(images):
            target = shots[min(i, len(shots) - 1)]
            h, size = media.dhash(data)
            target["media"].append({"path": path, "start": start, "end": end, "index": i, "hash": h,
                                    "w": size[0] if size else None, "h": size[1] if size else None})
            if size and target["cls"] == "observation":
                if i == 0:
                    self.shots, self.main_shot = {}, None
                shot = ids[i] if i < len(ids) else f"screenshot-{i}"
                self.shots[shot] = size
                self.main_shot = self.main_shot or shot
                if i == 0:
                    self.frame = size       # 그림이 여럿이면 앱 창(맨 앞)이 기준이다
                elif not ids:
                    self.frame = size
                # 셀 안에서 이 캡처 뒤에 오는 클릭은 이 그림 좌표다.
                after = False
                for ev in evs:
                    if ev is target:
                        after = True
                    elif after and not ev.get("page") and not ev.get("other_shot"):
                        for key in ("point", "point2"):
                            if ev.get(key) and ev[key].get("fw") is None:
                                ev[key].update(fw=size[0], fh=size[1])
        if not error:
            self._seen_windows(evs, content)
        for c in content:
            if c.get("type") != "text" or not isinstance(c.get("text"), str):
                continue
            text = c["text"]
            if any(e.get("method") == "list_windows" for e in evs) and text.lstrip().startswith("["):
                try:
                    for w in json.loads(text):
                        if isinstance(w, dict) and isinstance(w.get("app"), str):
                            info = _window_info(str(w.get("title") or ""), w["app"])
                            self.windows[w.get("id")] = _app_label({**w, "app": info["app"]})
                            if isinstance(w.get("title"), str):
                                self.window_info[w.get("id")] = info
                    for ev in evs:
                        if ev.get("want_window") in self.window_info:
                            self.cur_window = self.window_info[ev["want_window"]]
                except ValueError:
                    pass
            if not error:
                self.ir.observe_text(text)
        self._remember_ax(evs, content, error)

    def _shot_at(self, value) -> Optional[str]:
        """screenshotId: state.screenshots[0].id - 지난 창 상태의 몇 번째 그림인가(맨 앞이 앱 창)."""
        m = re.search(r"\bscreenshots\s*(?:\?\.)?\[(\d+)\]\s*\??\.\s*id\s*$", str((value or {}).get("expr") or ""))
        names = list(self.shots)
        return names[int(m.group(1))] if m and int(m.group(1)) < len(names) else None

    def _seen_windows(self, evs, content):
        """셀이 출력한 글에서 창을 안다: 앱·창 목록의 JSON({app, id, title})과 창 상태의 첫 줄(Window: "제목", App: …)."""
        methods = {e.get("method") for e in evs}
        if not methods & {"list_apps", "get_window", "get_window_state"}:
            return
        looks = [e for e in evs if e.get("method") == "get_window_state"]
        heads = [c for c in content if isinstance(c.get("text"), str) and _STATE_HEAD.match(c["text"])]
        for c in content:
            text = c.get("text") if c.get("type") == "text" else None
            if not isinstance(text, str):
                continue
            head = _STATE_HEAD.match(text)
            if head and "get_window_state" in methods:
                before = self.cur_window
                self.cur_window = self._full_title(_window_info(head.group(1), head.group(2)))
                same = len({e.get("window_expr") for e in looks}) == 1
                if same or len(heads) == len(looks):    # 몇 번째 상태인지 안다 → 그때 쓴 변수는 이 창이다
                    look = looks[-1 if same else next(k for k, h in enumerate(heads) if h is c)]
                    known = look.get("window_id")
                    if self.window_info.get(known, {}).get("app") == self.cur_window["app"]:
                        self.window_info[known] = self.cur_window          # 같은 창의 제목이 바뀌었다
                    elif look.get("window_expr"):
                        self.win_vars[look["window_expr"]] = self.cur_window
                self._use(self.cur_window)
                # 이 셀에서 창을 몰랐던 조작은 하나뿐인 이 창에서 한 것이다. 창을 이미 알면 건드리지 않는다.
                if before is None and sum(e.get("method") == "get_window_state" for e in evs) == 1:
                    for ev in evs:
                        if ev.get("surface") == "desktop" and ev.get("window") is None and not ev.get("window_lost"):
                            ev["window"] = self.cur_window
                for ev in evs:                  # 이 셀의 조작이 쓴 변수가 어느 창인지 이제 안다
                    if ev["cls"] == "action" and isinstance(self.win_vars.get(ev.get("window_expr")), dict):
                        ev["window"] = self.win_vars[ev["window_expr"]]
                        ev.pop("window_lost", None)
                continue
            if len(text) > 200_000 or text.lstrip()[:1] not in ("[", "{"):
                continue
            try:
                found = _windows_in(json.loads(text))
            except (ValueError, RecursionError):
                continue
            for w in found:
                self.windows[w["id"]] = _app_label({**w, "app": _window_info(w["title"], w["app"])["app"]})
                self.window_info[w["id"]] = _window_info(w["title"], w["app"])
            if found and "list_apps" in methods:
                self.listed = [w["id"] for w in found]
            elif len(found) == 1 and "get_window_state" in methods:
                self.cur_window = self.window_info[found[0]["id"]]

    def _full_title(self, seen: Dict[str, str]) -> Dict[str, str]:
        """창 상태의 첫 줄은 긴 제목을 '…'로 자른다(Minecraft World Manager A...). 아는 창이면 온전한 제목을 쓴다."""
        cut = re.sub(r"(?:\.\.\.|…)$", "", seen["title"])
        if cut == seen["title"]:
            return seen
        for w in [self.cur_window, *self.window_info.values()]:
            if w and w["title"].startswith(cut):
                return w
        return {**seen, "title": cut.strip() or seen["title"]}

    def finish(self):
        # 요청과 완료가 서로 멀리 떨어져 있어도 한 번만 센다. 짝 없는 사건은 요청 위치에 끼운다.
        extra = {}
        for native, (p, turn, at, path, start, end, pos, cwd) in self.pending.items():
            if native in self.cells:
                continue
            self.turn_id = turn
            self.cwd = cwd
            name = p.get("name")
            if not isinstance(name, str) or not name:
                self.ir.unreadable(native, "?", turn)
            elif name == "wait":
                self.ir.add(native_id=native, turn_id=turn, cls="context", kind="shell", at=at,
                            tool="명령 대기", surface="shell", op="control", readonly=True, src=[path, start, end])
            elif name == "exec" and native in self.wrapped:
                # 실측(0.17x): 명령 여러 개를 코드 한 덩이로 묶어 부른다. 안에서 한 일은 완료 기록으로 따로 있다.
                self.ir.skip(native, name, "여러 일을 묶은 겉포장입니다. 안에서 한 일은 따로 적혀 있습니다.", turn_id=turn)
            elif name == "update_plan" and isinstance(_args(p).get("plan"), list):
                self.ir.skip(native, name, "계획을 적은 기록입니다.", turn_id=turn)
            elif name in ("exec_command", "shell_command", "shell", "apply_patch"):
                kind = "FileChange" if name == "apply_patch" else "CommandExecution"
                args = _args(p)
                if ((kind == "FileChange" and not isinstance(p.get("input", args.get("patch")), str))
                        or (kind == "CommandExecution" and not isinstance(args.get("command", args.get("cmd")), (str, list)))):
                    self.ir.unreadable(native, name, turn)
                    continue
                self.timing = "line"
                status = p.get("status")
                if status not in ("failed", "declined", "denied", "rejected", "cancelled", "error"):
                    status = "unknown"
                self._item({"id": native, "type": kind, "status": status}, at, None, path, start, end, p)
            elif p.get("type") == "custom_tool_call" and not isinstance(p.get("input"), str):
                self.ir.unreadable(native, name, turn)
            elif p.get("type") == "function_call" and not _args(p) and p.get("arguments") not in ({}, "{}"):
                self.ir.unreadable(native, name, turn)
            elif name == "js" and not isinstance(_args(p).get("code"), str):
                self.ir.unreadable(native, name, turn)
            else:
                self.ir.skip(native, name, "요청만 남아 실행 결과를 확인할 수 없습니다.", "reask", turn)
            if native in self.ir.by_native:
                extra[native] = pos
        if extra:
            self.ir.events.sort(key=lambda ev: extra.get(ev["native_id"], ev["seq"] - 0.5))
            positions = {}
            for seq, ev in enumerate(self.ir.events, 1):
                positions[ev["seq"]] = seq
                ev["seq"] = seq
            self.ir.observed = [(positions.get(seq, seq), text) for seq, text in self.ir.observed]
        self.pending.clear()
        self.cells.clear()


_STATE_HEAD = re.compile(r'\s*Window: "(.+?)", App: (.+?)\.\s*(?:\n|$)')


def _window_info(title: str, app: str) -> Dict[str, str]:
    if app.startswith("process:"):
        app = app[len("process:"):].replace("\\", "/").rsplit("/", 1)[-1]      # 실행 파일 이름만 - 폴더는 남기지 않는다
    return {"title": title[:200], "app": app[:60]}


def _windows_in(value: Any, depth: int = 0) -> List[Dict[str, Any]]:
    """JSON 안의 창 {app, id, title}들(앱마다 windows 칸에 든 꼴도)."""
    if isinstance(value, dict):
        if isinstance(value.get("app"), str) and isinstance(value.get("title"), str) and value["title"].strip() \
                and isinstance(value.get("id"), (int, str)):
            return [value]
        value = list(value.values())
    if not isinstance(value, list) or depth > 4:
        return []
    out: Dict[Any, Dict[str, Any]] = {}
    for item in value[:500]:
        for w in _windows_in(item, depth + 1):
            out[w["id"]] = w
    return list(out.values())


def _app_label(window: Dict[str, Any]) -> str:
    """화면에 보일 앱 이름. 스토어 앱의 앱 번호(Microsoft.WindowsCalculator_…!App) 대신 창 제목의 프로그램 이름을 쓴다."""
    app, title = window["app"], window.get("title")
    if "!" in app and isinstance(title, str) and title.strip():
        return title.rsplit(" - ", 1)[-1].strip()[:60]
    return app[:60]


def _shot_ids(content) -> List[str]:
    """'Image 2: screenshotId="screenshot-1"' 안내(0.166) → 그림 순서대로의 번호."""
    text = " ".join(c.get("text") or "" for c in content if c.get("type") == "text")
    return re.findall(r'Image \d+: screenshotId="([^"]+)"', text)


def _ran_before_failure(evs, content) -> int:
    """셀은 앞에서부터 돌다 한 줄에서 멈춘다. 'unsupported key: X'처럼 멈춘 호출을 글이 가리키면 그 앞은 실제로
    눌린 것이다 - 전부 실패로 두면 재생에서 빠져 결과가 달라진다. 가리키지 못하면 예전처럼 전부 실패로 둔다."""
    text = " ".join(c.get("text") or "" for c in content if c.get("type") == "text")
    m = re.search(r"unsupported key:\s*(\S+)", text)
    if m:
        for k, ev in enumerate(evs):
            if ev.get("kind") == "key.press" and ev.get("raw_keys", ev.get("keys")) == m.group(1):
                return k
    return 0


_CHANGES = re.compile(r"(?i)click|count|times|repeat|hold|duration|press|button|modif|shift|ctrl|control|alt|meta|^keys?$")
_TEXT_OPTION = re.compile(r"(?i)enter|submit|clear|replace|append|repeat|times|^[xy]$|coordinate|position")


def _unread_options(args: Dict[str, Any], known, pattern=_CHANGES) -> bool:
    """동작의 결과를 바꿀 수 있는데 읽는 법을 모르는 칸이 있나. 끈 값(0·1번·false·빈 값)은 없는 것과 같다."""
    return any(pattern.search(k) and k not in known and v.get("literal", v.get("array", "?")) not in (0, 1, "", None, [])
               or pattern.search(k) and k not in known and v.get("literal") is True for k, v in args.items() if isinstance(v, dict))


def _modifiers(args: Dict[str, Any], options=()) -> Optional[str]:
    """클릭하며 누르고 있던 보조키(modifiers: ['Control']). 값을 글자로 못 읽어도 칸이 비어 있지 않으면 있다고 본다.
    options: 웹 대상 click(…)의 위치 인자 - 변수로 넘긴 설정(click(opts))이면 보조키가 있었는지 모르므로 '?'다."""
    if any("expr" in p for p in options):
        return "?"
    value = args.get("modifiers")
    if not isinstance(value, dict):
        return None
    if "array" in value:
        return _keys(value["array"]) if value["array"] else None
    raw = value.get("literal") if "literal" in value else value.get("expr")
    words = re.findall(r"[A-Za-z]\w*", str(raw or ""))
    return "+".join(words)[:40] or None if words not in (["null"], ["undefined"], ["None"]) else None


def _name(args: Dict[str, Any]) -> Optional[str]:
    """요소 이름 칸(label·name·role 이름)이 글자 그대로 있을 때만."""
    v = _lit(args, "label", "name", "element", "target", "selector")
    return v[:60] if isinstance(v, str) else None
