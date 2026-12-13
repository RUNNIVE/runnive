# SPDX-FileCopyrightText: 2026 ORNel
# SPDX-License-Identifier: GPL-3.0-only
"""4.2 시험용 합성 기록 만들기 — 실제 대화 없이 Claude Code·Codex 기록의 **구조**만 흉내 낸다.

시나리오는 짧은 목록이다(사람이 읽고 정답 경계를 적을 수 있게):
    {"turn": "요청 글"}                새 요청(Claude 사람 줄 / Codex task_started + UserMessage)
    {"shot": 3}                        화면 캡처(같은 숫자 = 같은 화면 그림)
    {"click": [x, y], "desc": "…"}     클릭("err": True면 오류 결과)
    {"type": "글자", "desc": "…"}      입력
    {"key": "Return"} / {"scroll": "down"} / {"open": "앱"}
    {"batch": [ {...}, {...} ]}        한 호출 안 여러 동작(Claude computer_batch / Codex 셀 하나)
    {"shell": True}                    Ornel 밖 도구(Claude Bash / Codex 셸 명령)
    {"access": ["앱"], "wait": 12}     권한 요청(결과까지 wait초)
    {"pause": 초}                      시계만 흐름
    {"abort": True}                    (Codex) 사용자가 턴을 끊음
    {"plan": [["항목", "completed"]]}  AI가 쓴 계획
    {"cut": True}                      정답: 다음 실행 단계에서 새 작업이 시작된다(평가용)
    {"fold": True}가 붙은 동작          정답: 정리된 경로에서 접혀야 한다(평가용)
"""

import base64
import io
import json
import os
import random
import time

T0 = 1791500000.0
SCREEN = (1280, 800)
IMG = (64, 40)


def iso(t):
    return time.strftime("%Y-%m-%dT%H:%M:%S", time.gmtime(t)) + f".{int((t % 1) * 1000):03d}Z"


def png(seed):
    """seed마다 다른 무늬(지각 해시가 크게 다르다). 같은 seed는 같은 그림."""
    from PIL import Image
    rnd = random.Random(seed)
    img = Image.new("L", (8, 5))
    img.putdata([rnd.randrange(256) for _ in range(40)])
    img = img.resize(IMG, Image.NEAREST)
    out = io.BytesIO()
    img.convert("RGB").save(out, format="PNG")
    return base64.b64encode(out.getvalue()).decode("ascii")


class Built:
    def __init__(self):
        self.lines = []
        self.cuts = []          # 정답 작업 시작(첫 동작 native_id)
        self.acts = []          # (native_id, 접혀야 하나)
        self.typed = []


def expand(scenario):
    """{"loop": n, "body": [...]}를 펼친다. 글자 안 {i}는 회차(1부터), shot의 "{i}"는 숫자로."""
    out = []
    for item in scenario:
        if "loop" not in item:
            out.append(item)
            continue
        for i in range(1, item["loop"] + 1):
            for body in expand(item["body"]):
                out.append(_subst(body, i))
    return out


def _subst(node, i):
    if isinstance(node, dict):
        out = {k: _subst(v, i) for k, v in node.items()}
        if isinstance(out.get("shot"), str):                         # "100+{i}" → 100 + 회차
            base, _, _rest = out["shot"].partition("+")
            out["shot"] = int(base) + i if _rest else int(base)
        return out
    if isinstance(node, list):
        return [_subst(v, i) for v in node]
    if isinstance(node, str):
        return node.replace("{i}", str(i))
    return node


def _is_act(item):
    return any(k in item for k in ("click", "type", "key", "scroll", "open", "batch", "shell"))


# ---------------------------------------------------------------- Claude Code
def claude(session, scenario, t0=T0, step=4.0, prefix="toolu"):
    b = Built()
    t = [t0]
    n = [0]
    cut_next = [False]

    def nid():
        n[0] += 1
        return f"{prefix}_{session[:6]}_{n[0]:03d}"

    def line(obj):
        obj.setdefault("sessionId", session)
        obj.setdefault("timestamp", iso(t[0]))
        obj.setdefault("uuid", f"u-{session[:6]}-{len(b.lines)}")
        b.lines.append(obj)

    def tick(s=step):
        t[0] += s

    def call(tool, inp, native=None):
        native = native or nid()
        line({"type": "assistant", "message": {"role": "assistant", "content": [
            {"type": "thinking", "thinking": "생각표식_내부추론_4410"},
            {"type": "tool_use", "id": native, "name": tool, "input": inp}]}})
        return native

    def result(native, content=None, err=False, wait=None):
        tick(wait if wait is not None else 1.0)
        block = {"type": "tool_result", "tool_use_id": native, "content": content or [{"type": "text", "text": "ok"}]}
        if err:
            block["is_error"] = True
        line({"type": "user", "toolUseResult": {}, "message": {"role": "user", "content": [block]}})

    def cu_input(item):
        if "click" in item:
            return "left_click", {"coordinate": item["click"], "action_summary": item.get("desc")}
        if "type" in item:
            b.typed.append(item["type"])
            return "type", {"text": item["type"], "action_summary": item.get("desc")}
        if "key" in item:
            return "key", {"text": item["key"], "action_summary": item.get("desc")}
        if "scroll" in item:
            return "scroll", {"coordinate": [640, 400], "scroll_direction": item["scroll"], "scroll_amount": 3}
        if "open" in item:
            return "open_application", {"app": item["open"]}
        if "shot" in item:
            return "screenshot", {}
        raise ValueError(item)

    for item in scenario:
        if item.get("cut"):
            cut_next[0] = True
            continue
        if "turn" in item:
            tick(2)
            line({"type": "user", "message": {"role": "user", "content": item["turn"]}})
            continue
        if "pause" in item:
            tick(item["pause"])
            continue
        if item.get("abort"):
            continue            # Claude Code 기록에는 '끊음' 표지가 없다
        if "plan" in item:
            native = call("TodoWrite", {"todos": [{"content": c, "status": s} for c, s in item["plan"]]})
            result(native)
            continue
        if "access" in item:
            native = call("mcp__computer-use__request_access", {"apps": item["access"], "reason": "작업"})
            result(native, wait=item.get("wait", 1.0))
            tick()
            continue
        if "shell" in item:
            native = call("Bash", {"command": "echo 셸표식"})
            if cut_next[0]:
                b.cuts.append(native)
                cut_next[0] = False
            b.acts.append((native, bool(item.get("fold"))))
            result(native, [{"type": "text", "text": "셸결과"}])
            tick()
            continue
        if "batch" in item:
            native = nid()
            actions = []
            for sub in item["batch"]:
                tool, inp = cu_input(sub)
                actions.append(dict(inp, action=tool))
            call("mcp__computer-use__computer_batch", {"actions": actions}, native)
            if cut_next[0]:
                b.cuts.append(native)
                cut_next[0] = False
            b.acts.append((native, bool(item.get("fold"))))
            content = [{"type": "text", "text": "done"}]
            for sub in item["batch"]:
                if "shot" in sub:
                    content += [{"type": "text", "text": f"coordinate frame: {SCREEN[0]}x{SCREEN[1]}"},
                                {"type": "image", "source": {"type": "base64", "media_type": "image/png",
                                                             "data": png(sub["shot"])}}]
            result(native, content, err=item.get("err", False))
            tick()
            continue
        tool, inp = cu_input(item)
        native = call("mcp__computer-use__" + tool, {k: v for k, v in inp.items() if v is not None})
        if tool == "screenshot":
            result(native, [{"type": "text", "text": f"coordinate frame: {SCREEN[0]}x{SCREEN[1]}"},
                            {"type": "image", "source": {"type": "base64", "media_type": "image/png",
                                                         "data": png(item["shot"])}}])
        else:
            if _is_act(item):
                if cut_next[0]:
                    b.cuts.append(native)
                    cut_next[0] = False
                b.acts.append((native, bool(item.get("fold"))))
            result(native, [{"type": "text", "text": "error: no target" if item.get("err") else "ok"}],
                   err=item.get("err", False))
        tick()
    return b


# ---------------------------------------------------------------- Codex
def codex(session, scenario, t0=T0, step=4.0, forked_from=None, window=None):
    """window={"id", "app", "title"}면 요청마다 창 목록·창 고르기 셀을 먼저 둔다(4.3 창 기준 좌표)."""
    b = Built()
    t = [t0]
    n = [0]
    turn = [None]
    cut_next = [False]
    b.lines.append({"timestamp": iso(t0), "ordinal": 0, "type": "session_meta", "payload": {
        "id": session, "timestamp": iso(t0), "cli_version": "0.170.0", "originator": "Codex Desktop",
        "source": "vscode", "forked_from_id": forked_from, "base_instructions": "기본지시문표식_BASE_INSTRUCTIONS"}})

    def tick(s=step):
        t[0] += s

    def ev(payload, kind="event_msg"):
        b.lines.append({"timestamp": iso(t[0]), "ordinal": len(b.lines), "type": kind, "payload": payload})

    def item(it, dur=1.0):
        start = t[0]
        tick(dur)
        ev({"type": "item_completed", "turn_id": turn[0], "started_at_ms": int(start * 1000),
            "completed_at_ms": int(t[0] * 1000), "item": it})

    def code_of(sub):
        img_x = lambda v: round(v * IMG[0] / SCREEN[0])  # noqa: E731
        img_y = lambda v: round(v * IMG[1] / SCREEN[1])  # noqa: E731
        if "click" in sub:
            x, y = sub["click"]
            return f"await sky.click({{window: w, x: {img_x(x)}, y: {img_y(y)}, screenshotId: s.id}});", False
        if "type" in sub:
            b.typed.append(sub["type"])
            return f"await sky.type_text({{window: w, text: {json.dumps(sub['type'], ensure_ascii=False)}}});", False
        if "key" in sub:
            return f"await sky.press_key({{window: w, key: '{sub['key']}'}});", False
        if "scroll" in sub:
            return f"await sky.scroll({{window: w, direction: '{sub['scroll']}'}});", False
        if "open" in sub:
            return f"await sky.launch_app({{app: '{sub['open']}'}});", False
        if "shot" in sub:
            return "const s = await sky.get_window_state({window: w, include_screenshot: true, include_text: false});", True
        raise ValueError(sub)

    def cell(subs, desc=None, err=False):
        n[0] += 1
        native = f"call_{session[:6]}_{n[0]:03d}"
        codes, content = [], []
        for sub in subs:
            code, shot = code_of(sub)
            codes.append(code)
            if shot:
                content.append({"type": "image", "mimeType": "image/png", "data": png(sub["shot"])})
        item({"type": "McpToolCall", "id": native, "server": "node_repl", "tool": "js",
              "arguments": {"code": "\n".join(codes), "title": desc}, "status": "failed" if err else "completed",
              "result": {"content": content or [{"type": "text", "text": "ok"}], "isError": bool(err)}})
        tick()
        return native

    def close_turn(kind="task_complete"):
        if turn[0]:
            ev({"type": kind, "turn_id": turn[0]})
            turn[0] = None

    for it in scenario:
        if it.get("cut"):
            cut_next[0] = True
            continue
        if "turn" in it:
            close_turn()
            tick(2)
            turn[0] = f"turn-{session[:6]}-{len(b.lines)}"
            ev({"type": "task_started", "turn_id": turn[0]})
            item({"type": "UserMessage", "id": f"um-{len(b.lines)}", "content": [{"type": "text", "text": it["turn"]}]})
            if window:
                n[0] += 1
                item({"type": "McpToolCall", "id": f"call_{session[:6]}_{n[0]:03d}", "server": "node_repl", "tool": "js",
                      "arguments": {"code": "const ws = await sky.list_windows(); "
                                            f"const w = await sky.get_window({{app: '{window['app']}', id: {window['id']}}});",
                                    "title": None}, "status": "completed",
                      "result": {"content": [{"type": "text", "text": json.dumps([window], ensure_ascii=False)}],
                                 "isError": False}})
                tick()
            continue
        if it.get("abort"):
            close_turn("turn_aborted")
            continue
        if "pause" in it:
            tick(it["pause"])
            continue
        if "plan" in it:
            ev({"type": "function_call", "name": "update_plan", "call_id": f"plan-{len(b.lines)}",
                "arguments": json.dumps({"plan": [{"step": c, "status": s} for c, s in it["plan"]]}, ensure_ascii=False)},
               kind="response_item")
            continue
        if "access" in it:
            continue            # Codex에는 권한 요청 도구가 없다
        if "shell" in it:
            n[0] += 1
            native = f"cmd_{session[:6]}_{n[0]:03d}"
            item({"type": "CommandExecution", "id": native, "command": ["echo"], "status": "completed", "exit_code": 0,
                  "aggregated_output": "셸결과"})
            if cut_next[0]:
                b.cuts.append(native)
                cut_next[0] = False
            b.acts.append((native, bool(it.get("fold"))))
            tick()
            continue
        subs = it["batch"] if "batch" in it else [it]
        desc = it.get("desc") or next((s.get("desc") for s in subs if s.get("desc")), None)
        native = cell(subs, desc, it.get("err", False))
        if any(_is_act(s) for s in subs):
            # 셀 첫 사건이 관찰이면 실행 단계는 #1부터 - 정답은 첫 실행 사건 번호로 적는다
            k = next(i for i, s in enumerate(subs) if _is_act(s))
            first = native if k == 0 else f"{native}#{k}"
            if cut_next[0]:
                b.cuts.append(first)
                cut_next[0] = False
            b.acts.append((first, bool(it.get("fold"))))
    close_turn()
    return b


def score(built, analysis_tasks):
    """정답 경계와 비교: (경계 F1, 정리된 경로 정확도). 작업 시작 = 첫 실행 단계(사람 표지 제외)."""
    predicted = set()
    for task in analysis_tasks[1:]:
        first = next((s for s in task["steps"] if s["role"] in ("act", "failed", "external", "retry")), None)
        if first is not None:
            predicted.add(first["id"])
    truth = set(built.cuts)
    if not truth and not predicted:
        f1 = 1.0
    else:
        hit = len(truth & predicted)
        precision = hit / len(predicted) if predicted else 0.0
        recall = hit / len(truth) if truth else 0.0
        f1 = 0.0 if hit == 0 else 2 * precision * recall / (precision + recall)
    step_of = {}
    for task in analysis_tasks:
        for st in task["steps"]:
            for nid in st["natives"]:
                step_of[nid] = st
    right = 0
    for native, fold in built.acts:
        st = step_of.get(native)
        clean = st is not None and st["role"] in ("act", "failed", "external")
        right += int(clean == (not fold))
    accuracy = right / len(built.acts) if built.acts else 1.0
    return f1, accuracy


def write(path, lines, mode="w"):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, mode, encoding="utf-8", newline="\n") as f:
        for obj in lines:
            f.write(json.dumps(obj, ensure_ascii=False) + "\n")
