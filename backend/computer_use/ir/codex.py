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
import os
import re
from typing import Any, Dict, List, Optional

import ui_elements

from .. import codex_js
from ..codex_js import lit as _lit
from ..sources import CODEX_SKIP_ITEM, CodexSource, _epoch
from . import media
from .model import READONLY_PREFIXES, TraceIR, settle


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


class CodexAdapter:
    provider = "codex"
    version = 7          # 2: codex_js로 셀 추출(cua.*·탭 변수·Playwright 대상)  3: IR 0.4 공통 칸  4: 데스크톱 앱 변수(0.166)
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
        self.listed: List[Any] = []             # 마지막으로 출력한 창 목록의 창 id
        self.cells: Dict[str, List[Dict[str, Any]]] = {}
        self.js = codex_js.CellReader(keep_targets=True)      # 셀을 넘어 기억하는 탭·대상 변수(메모리)
        self.timing = "item"
        # 마지막 창 상태(get_window_state)에서 AI가 출력한 접근성 줄: 번호 → {role, name, id}. 번호는 그 상태에서만
        # 맞으므로 새 창 상태를 찍으면 통째로 바꾼다(출력하지 않았으면 비운다 - 옛 번호로 엉뚱한 요소를 고르지 않게).
        self.ax: Dict[int, Dict[str, Any]] = {}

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
        if obj.get("type") not in ("event_msg", "response_item"):
            return
        session = self.line_session(obj)
        if session != self.ir.session_id:
            self.ir.stats["copies_dropped"] += 1
            return
        p = obj.get("payload") if isinstance(obj.get("payload"), dict) else {}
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
            self._item(item, t0, t1, path, start, end)
        elif obj.get("type") == "response_item" and ptype == "function_call":
            self._function_call(p, at, path, start, end)
        elif obj.get("type") == "response_item" and ptype == "function_call_output":
            cell = self.cells.get(str(p.get("call_id")))
            if cell and all(e["outcome"] == "unknown" for e in cell):
                for ev in cell:             # 옛 형식: 끝 시각은 두지 않는다(0.3과 같은 작업 경계)
                    settle(ev, "ok", ev["end"], "line")

    def _item(self, item: dict, t0, t1, path, start, end):
        itype = item.get("type")
        if itype in ("Reasoning", "AgentMessage", "ContextCompaction"):
            return
        if itype == "UserMessage":
            turn = self.ir.turn(self.turn_id, t0)
            texts = [c.get("text", "") for c in item.get("content") or [] if isinstance(c, dict)]
            turn["request"] = (turn["request"] + "\n" + "\n".join(t for t in texts if isinstance(t, str)))[-20_000:]
            return
        if itype == "McpToolCall" and item.get("server") in ("node_repl", "cua_repl") and item.get("tool") == "js":
            args = item.get("arguments") if isinstance(item.get("arguments"), dict) else {}
            native = str(item.get("id") or "")
            if not native:
                return
            evs = self.cells.get(native)
            if evs is None:
                evs = self._cell(native, args.get("code"), args.get("title"), t0, [path, start, end])
            if evs is None:
                return
            self._cell_result(evs, item, t1, path, start, end)
            return
        if itype == "McpToolCall" and item.get("server") == "node_repl":
            return                          # js_reset 등 셀 관리
        kind = context_kind(itype, item)
        if kind is None:
            return
        native = str(item.get("id") or f"item@{start}")
        tool = {"CommandExecution": "셸 명령", "FileChange": "파일 바꾸기", "ImageView": "그림 파일 보기",
                "WebSearch": "웹 검색"}.get(itype) or str(item.get("tool") or itype)[:40]
        failed = item.get("status") in ("failed", "declined") or (isinstance(item.get("exit_code"), int) and item["exit_code"] != 0) \
            or (isinstance(item.get("result"), dict) and item["result"].get("isError"))
        readonly = itype in ("ImageView", "WebSearch") or (
            itype == "McpToolCall" and str(item.get("tool") or "").startswith(READONLY_PREFIXES))
        surface, op = context_surface_op(itype, item, readonly)
        shell = command = None
        if itype == "CommandExecution" and isinstance(item.get("command"), list) and item["command"]:
            exe = os.path.basename(str(item["command"][0])).lower()
            shell = {"pwsh.exe": "pwsh", "pwsh": "pwsh", "powershell.exe": "powershell", "cmd.exe": "cmd"}.get(exe, exe)
            command = str(item["command"][-1])
        ev = self.ir.add(native_id=native, turn_id=self.turn_id, cls="context", kind=kind, at=t0, tool=tool,
                         app=self.app, shell=shell, command=command,
                         cwd=item.get("cwd") if isinstance(item.get("cwd"), str) else None,
                         readonly=itype in ("ImageView", "WebSearch"), surface=surface, op=op, src=[path, start, end])
        settle(ev, "error" if failed else "ok", t1, self.timing, "denied" if item.get("status") == "declined" else None)
        if not failed and isinstance(item.get("result"), dict):
            for c in item["result"].get("content") or []:
                if isinstance(c, dict) and c.get("type") == "text":
                    self.ir.observe_text(c.get("text"))
        if itype == "CommandExecution" and not failed:
            self.ir.observe_text(item.get("aggregated_output") if isinstance(item.get("aggregated_output"), str) else None)

    def _function_call(self, p: dict, at, path=None, start=None, end=None):
        name = p.get("name")
        if p.get("namespace") == "mcp__cua_repl" and name == "js":
            try:
                args = json.loads(p.get("arguments") or "{}")
            except ValueError:
                args = {"code": p.get("arguments")}
            native = str(p.get("call_id") or "")
            if native and native not in self.cells and isinstance(args, dict):
                self._cell(native, args.get("code"), args.get("title"), at, [path, start, end])
            return
        if name == "update_plan":
            try:
                plan = json.loads(p.get("arguments") or "{}").get("plan") or []
            except (ValueError, AttributeError):
                plan = []
            items = [{"text": str(x.get("step") or "")[:200], "status": x.get("status")} for x in plan if isinstance(x, dict)]
            self.ir.plans.append({"at": at, "items": items, "turn_id": self.turn_id})
            return
        if name == "wait":
            self.ir.add(native_id=str(p.get("call_id") or f"wait@{at}"), turn_id=self.turn_id, cls="context",
                        kind="shell", at=at, tool="명령 기다리기", app=self.app, surface="shell", op="control",
                        readonly=True, src=[path, start, end])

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
                if window is not None and window in self.windows:
                    self.app = self.windows[window]
                if window is not None and window in self.window_info:
                    self.cur_window = self.window_info[window]
                elif method == "get_window" and _lit(args, "id") in self.window_info:
                    self.cur_window = self.window_info[_lit(args, "id")]
                elif self.cur_window is None:
                    # 창 인자가 변수(w)면 코드에 글자 그대로 적힌 창 제목으로 고른다(Phase 1 규칙).
                    named = [w for w in self.window_info.values() if w["title"] and w["title"] in code]
                    if len(named) == 1:
                        self.cur_window = named[0]
                    elif window is None and len(self.listed) == 1 and method in ("get_window", "activate_window"):
                        # Codex가 목록을 창 하나로 좁혀 출력한 뒤 변수로 그 창을 골랐다(0.179: matches[0]).
                        self.cur_window = self.window_info[self.listed[0]]
                base["window"] = self.cur_window
                base["app"] = self.app
            else:
                base["app"] = self.app or "브라우저"
                base["page"] = True           # 탭 안 좌표는 페이지 좌표다(창 캡처 좌표가 아니다)
            want = _lit(args, "id") if fam == "sky" and method == "get_window" else None
            if fam == "sky" and "element_index" in args:
                self._attach_ax(base, args, state_in_cell)
            ev = self._call_event(call, base)
            if fam == "sky" and codex_js.SKY_OBS.get(method) == "window_state":
                state_in_cell = True
            if want is not None:
                ev["want_window"] = want         # 같은 셀의 창 목록 결과를 읽은 뒤 고른다
            evs.append(ev)
        self.cells[native] = evs
        return evs

    def _attach_ax(self, base: Dict[str, Any], args: Dict[str, Any], state_in_cell: bool):
        """번호로 고른 요소(element_index) → 그 번호의 종류·이름·ID. 근거가 확실할 때만 ax를 붙인다:
        번호가 글자 그대로이고, 이 셀 안에서 새로 찍은 창 상태가 아니며, 지난 상태 출력에 그 번호 줄이 있을 때.
        ax_wanted는 늘 붙인다 - 변환기가 이 동작을 '지금 포커스에 입력'·'좌표 없음'으로 잘못 옮기지 않게."""
        base["ax_wanted"] = True
        index = _lit(args, "element_index")
        if isinstance(index, bool) or not isinstance(index, int) or state_in_cell:
            return
        line = self.ax.get(index)
        identity = ui_elements.identity_of(line) if line else None
        if identity:
            base["ax"] = identity

    def _remember_ax(self, evs, content, error: bool):
        """창 상태를 찍은 셀이면, 그 출력의 접근성 줄로 번호 표를 바꾼다(없으면 비운다)."""
        if not any(e.get("surface") == "desktop" and e.get("kind") == "window_state" for e in evs):
            return
        table: Dict[int, Dict[str, Any]] = {}
        if not error:
            for c in content:
                if c.get("type") == "text" and isinstance(c.get("text"), str):
                    table.update(ui_elements.parse_codex_tree(c["text"]))
        self.ax = table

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
        if kind == "pointer.click":
            x, y = _lit(args, "x"), _lit(args, "y")
            shot = _lit(args, "screenshotId") or self._shot_at(args.get("screenshotId"))
            size = self.shots.get(shot) or self.frame
            point = {"x": x, "y": y, "fw": size[0] if size and fam == "sky" else None,
                     "fh": size[1] if size and fam == "sky" else None} \
                if isinstance(x, (int, float)) and isinstance(y, (int, float)) else None
            count = 2 if method in ("double_click", "dblclick") else 1
            clicks = _lit(args, "clickCount", "click_count")
            if isinstance(clicks, int) and not isinstance(clicks, bool) and clicks > count:
                count = clicks
            how = _modifiers(args, positional if fam == "locator" else ())
            if clicks is None and ("clickCount" in args or "click_count" in args):
                how = "?"                       # 누른 횟수를 변수로 넘겼다 - 한 번이라고 짐작하지 않는다
            button = "right" if method == "right_click" else _lit(args, "button") or "left"
            if "button" in args and _lit(args, "button") is None:
                button = "?"                    # 변수로 넘긴 버튼 - 왼쪽이라고 짐작하지 않는다
            if isinstance(shot, str) and self.main_shot and shot != self.main_shot:
                base["other_shot"] = True       # 앱 창이 아니라 뜬 대화 상자 그림 위의 좌표다 - 창 기준으로 옮길 수 없다
            return ir.add(cls="action", kind=kind, point=point, button=str(button)[:10],
                          count=count, modifiers=how, target_name=_name(args), **base)
        if kind == "text.input":
            if fam == "locator":
                text = pos(0)
                mode = "replace_value" if method == "fill" else "type_into"
            elif fam == "sky" and method == "set_value":
                text = _lit(args, "value")
                mode = "replace_value"          # 번호로 고른 칸의 값을 통째로 바꾼다
            else:
                text = _lit(args, "text", "value")
                if text is None:
                    strings = [p.get("literal") for p in positional if isinstance(p.get("literal"), str)]
                    text = strings[-1] if strings else None
                mode = None
            return ir.add(cls="action", kind=kind, text=text if isinstance(text, str) else None,
                          text_unknown=not isinstance(text, str), target_name=_name(args), mode=mode, **base)
        if kind == "key.press":
            keys = _lit(args, "key", "keys", "combo") or pos(0)
            return ir.add(cls="action", kind=kind, keys=str(keys)[:40] if keys is not None else None, **base)
        if kind == "pointer.scroll":
            return ir.add(cls="action", kind=kind, direction=str(_lit(args, "direction") or "")[:10] or None, **base)
        if kind == "app.open":
            return ir.add(cls="action", kind=kind, target_app=self.app, **base)
        if kind == "browser.navigate":
            url = _lit(args, "url") or pos(0)
            return ir.add(cls="action", kind=kind, url=url if isinstance(url, str) else None, **base)
        return ir.add(cls="action", kind=kind, **base)

    def _cell_result(self, evs, item: dict, t1, path, start, end):
        result = item.get("result") if isinstance(item.get("result"), dict) else {}
        error = bool(result.get("isError")) or item.get("status") == "failed"
        content = [c for c in result.get("content") or [] if isinstance(c, dict)]
        done_before = _ran_before_failure(evs, content) if error else 0
        for k, ev in enumerate(evs):
            failed = error and k >= done_before
            settle(ev, "error" if failed else "ok", t1, self.timing)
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
                    elif after and ev.get("point") and ev["point"].get("fw") is None:
                        ev["point"].update(fw=size[0], fh=size[1])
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
                            self.windows[w.get("id")] = _app_label(w)
                            if isinstance(w.get("title"), str):
                                self.window_info[w.get("id")] = {"title": w["title"][:200], "app": w["app"][:60]}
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
        for c in content:
            text = c.get("text") if c.get("type") == "text" else None
            if not isinstance(text, str):
                continue
            head = _STATE_HEAD.match(text)
            if head and "get_window_state" in methods:
                before = self.cur_window
                self.cur_window = self._full_title(_window_info(head.group(1), head.group(2)))
                # 이 셀에서 창을 몰랐던 조작은 하나뿐인 이 창에서 한 것이다. 창을 이미 알면 건드리지 않는다.
                if before is None and sum(e.get("method") == "get_window_state" for e in evs) == 1:
                    for ev in evs:
                        if ev.get("surface") == "desktop" and ev.get("window") is None:
                            ev["window"] = self.cur_window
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
            if ev.get("kind") == "key.press" and ev.get("keys") == m.group(1):
                return k
    return 0


def _modifiers(args: Dict[str, Any], options=()) -> Optional[str]:
    """클릭하며 누르고 있던 보조키(modifiers: ['Control']). 값을 글자로 못 읽어도 칸이 비어 있지 않으면 있다고 본다.
    options: 웹 대상 click(…)의 위치 인자 - 변수로 넘긴 설정(click(opts))이면 보조키가 있었는지 모르므로 '?'다."""
    if any("expr" in p for p in options):
        return "?"
    value = args.get("modifiers")
    if not isinstance(value, dict):
        return None
    raw = value.get("literal") if "literal" in value else value.get("expr")
    words = re.findall(r"[A-Za-z]\w*", str(raw or ""))
    return "+".join(words)[:40] or None if words not in (["null"], ["undefined"], ["None"]) else None


def _name(args: Dict[str, Any]) -> Optional[str]:
    """요소 이름 칸(label·name·role 이름)이 글자 그대로 있을 때만."""
    v = _lit(args, "label", "name", "element", "target", "selector")
    return v[:60] if isinstance(v, str) else None
