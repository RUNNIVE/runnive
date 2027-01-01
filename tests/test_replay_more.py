# SPDX-FileCopyrightText: 2026 ORNel
# SPDX-License-Identifier: GPL-3.0-only
"""'할 수 있는데 안 하던 것'을 마저 옮긴다(2026-12-15 실측으로 찾음): 읽기만 한 페이지 코드, AI 자신의 일 정리,
브라우저 주소 가기, 기다리기, 셸이 빠진 Antigravity 명령, 하위 AI 기록."""
import json
import os

import pytest

from backend.computer_use import page_script, replay
from backend.computer_use.ir import make_adapter
from backend.computer_use.ir.model import TraceIR
from tests.test_replay_outside import _convert, _record


def _book(ir):
    out = replay.ledger(ir)
    assert out["missing"] == []
    return {i["id"]: i for i in out["items"]}


# ---------------------------------------------------------------- 페이지 코드
@pytest.mark.parametrize("code", [
    "document.title",
    "JSON.stringify([...document.querySelectorAll('a')].map(a => a.href).slice(0, 5))",
    "const r = document.getElementById('x').getBoundingClientRect(); [r.x, r.y]",
    "(function(){ const t = document.body.innerText; return t.includes('저장'); })()",
    "await new Promise(r => setTimeout(r, 500)); getComputedStyle(document.body).backgroundColor",
    "let n = 0; for (let i = 0; i < 3; i++) { n += i; } n",
    "({ stored: localStorage.getItem('theme') })",
])
def test_읽기만_하는_페이지_코드(code):
    assert page_script.reads_only(code)


@pytest.mark.parametrize("code", [
    "document.querySelector('button').click()",
    "document.getElementById('name').value = '홍길동'",
    "el.textContent = 'x'",
    "api.saveMacro()",
    "location.href = 'https://example.com'",
    "fetch('/api/delete', {method: 'POST'})",
    "localStorage.setItem('a', '1')",
    "document.body.classList.add('dark')",
    "window.x = 1",
    "const b = document.querySelector('b'); b.dispatchEvent(new Event('click'))",
    "`${document.title}`",
    "obj.count++",
    "스크립트표식()",                                   # 한글 이름 함수도 함수다
    "",
    None,
])
def test_바꿀_수_있는_코드는_읽기로_보지_않는다(code):
    assert not page_script.reads_only(code)


def test_Claude_페이지_코드_주소가기_창크기(tmp_path):
    ir = _record([("mcp__Claude_Browser__javascript_tool", {"action": "javascript_exec", "text": "document.title"}),
                  ("mcp__Claude_Browser__javascript_tool", {"action": "javascript_exec", "text": "api.save()"}),
                  ("mcp__Claude_Browser__navigate", {"url": "https://example.com/a"}),
                  ("mcp__Claude_Browser__navigate", {"url": "back"}),
                  ("mcp__Claude_Browser__preview_start", {"url": "http://127.0.0.1:8123/"}),
                  ("mcp__Claude_Browser__resize_window", {"preset": "mobile"}),
                  ("SendMessage", {"to": "x", "message": "해 줘"}),
                  ("AskUserQuestion", {"questions": []})], tmp_path)
    book = _book(ir)
    assert [book[f"t{i}"]["class"] for i in range(8)] == [
        replay.SKIP, replay.REASK, replay.EXACT, replay.REASK, replay.EXACT, replay.SKIP, replay.SKIP, replay.SKIP]


# ---------------------------------------------------------------- 하위 AI
def _line(**kw):
    return json.dumps({"sessionId": "s", "timestamp": "2026-12-15T00:00:01Z", **kw}, ensure_ascii=False) + "\n"


def _use(i, name, inp):
    return _line(type="assistant", cwd="C:\\w", message={"content": [{"type": "tool_use", "id": i, "name": name, "input": inp}]})


def _done(i):
    return _line(type="user", toolUseResult={}, message={"content": [{"type": "tool_result", "tool_use_id": i, "content": "ok"}]})


def test_하위_AI가_한_동작을_그_자리에_이어_읽는다(tmp_path):
    main = tmp_path / "s.jsonl"
    main.write_text(_line(type="user", uuid="u1", message={"content": "수정해 줘"})
                    + _use("a", "PowerShell", {"command": "New-Item a.txt"}) + _done("a")
                    + _use("g", "Agent", {"prompt": "b를 만들어"}) + _done("g")
                    + _use("c", "PowerShell", {"command": "New-Item c.txt"}) + _done("c"), encoding="utf-8")
    subs = tmp_path / "s" / "subagents"
    subs.mkdir(parents=True)
    (subs / "agent-x1.meta.json").write_text(json.dumps({"toolUseId": "g"}), encoding="utf-8")
    (subs / "agent-x1.jsonl").write_text(_line(type="user", uuid="u2", isSidechain=True, message={"content": "b를 만들어"})
                                         + _use("b", "PowerShell", {"command": "New-Item b.txt"}) + _done("b"), encoding="utf-8")
    ir = TraceIR("r", "claude_code", "s")
    ad = make_adapter("claude_code", ir)
    for raw in main.read_bytes().splitlines(keepends=True):
        ad.feed(json.loads(raw), str(main), 0, 1)
    ad.finish()
    assert [e["command"] for e in ir.events if e.get("command")] == ["New-Item a.txt", "New-Item b.txt", "New-Item c.txt"]
    assert len(ir.turn_order) == 1                      # 하위 AI가 받은 지시는 새 요청이 아니다
    book = _book(ir)
    assert book["g"]["class"] == replay.SKIP and book["b"]["class"] == replay.EXACT


def test_하위_AI_기록이_없으면_다시_시킬_일로_남는다(tmp_path):
    ir = _record([("Agent", {"prompt": "b를 만들어"})], tmp_path)
    assert _book(ir)["t0"]["class"] == replay.REASK


# ---------------------------------------------------------------- Antigravity
def _pb(key, value):
    body = value.encode() if isinstance(value, str) else value
    out, tag = bytearray(), key * 8 + 2
    for n in (tag, len(body)):
        while n > 127:
            out.append(n & 127 | 128)
            n >>= 7
        out.append(n)
    return bytes(out) + body


def _agy(calls):
    ir = TraceIR("r", "antigravity", "s")
    ad = make_adapter("antigravity", ir)
    for i, (name, args) in enumerate(calls, 1):
        meta = _pb(4, _pb(1, f"c{i}") + _pb(2, name) + (_pb(3, json.dumps(args)) if args is not None else b""))
        row = {"idx": i, "step_type": 132, "status": 3, "metadata": meta, "step_payload": b""}
        ad.feed(row, "p", i, i + 1)
    ad.finish()
    return ir


@pytest.mark.skipif(os.name != "nt", reason="앞의 명령이 단계가 되어야 대기가 첫 동작이 아니다")
def test_Antigravity_일_정리는_재생_불필요_기다리기는_기다리기():
    ir = _agy([("run_command", {"CommandLine": "New-Item a.txt", "Cwd": "C:\\w"}), ("update_steps", {"steps": []}), ("update_focus", None), ("manage_task", {"Action": "status", "TaskId": "1"}),
               ("manage_task", None), ("manage_task", {"Action": "kill", "TaskId": "1"}),
               ("schedule", {"DurationSeconds": 30, "Prompt": "다시 봐"}),
               ("schedule", {"DurationSeconds": 30, "Prompt": "다시 봐", "TimerCondition": "x"}),
               ("webview_browser", {"intention": "i", "observation": "o", "script": "document.title"})])
    book = _book(ir)
    assert [book[f"c{i}"]["class"] for i in range(2, 10)] == [
        replay.SKIP, replay.SKIP, replay.SKIP, replay.SKIP, replay.REASK, replay.SKIP, replay.SKIP, replay.SKIP]
    # 장부는 사람 결정 없이 변환해 보므로 앞 명령이 아직 단계가 아니다 - 명령을 고르면 기다리기도 단계가 된다.
    steps = _convert(ir)["steps"]
    assert [s["do"] for s in steps] == ["shell", "wait"] and steps[1]["seconds"] == 30.0


@pytest.mark.skipif(os.name != "nt", reason="윈도우판 Antigravity만 PowerShell로 본다")
def test_셸이_빠진_Antigravity_명령은_PowerShell로_보고_추정이라고_알린다():
    from backend.computer_use import outside
    ir = _agy([("run_command", {"CommandLine": "Get-ChildItem", "Cwd": "C:\\w"})])
    ev = ir.events[0]
    assert ev["shell"] == "powershell" and ev["shell_guessed"] is True
    assert outside.problem(ev) is None
    assert "PowerShell로 추정" in outside.shown([dict(ev, files=None)])


# ---------------------------------------------------------------- Codex
def test_Codex_웹검색은_재생_불필요_잠자기는_기다리기():
    ir = TraceIR("r", "codex", "s")
    ad = make_adapter("codex", ir, {"session_id": "s"})

    def line(kind, **payload):
        ad.feed({"type": kind, "timestamp": "2026-12-15T00:00:00Z", "payload": payload}, "p", 0, 1)
    line("event_msg", type="task_started", turn_id="t")
    line("event_msg", type="item_completed", item={"id": "i", "type": "CommandExecution", "command": ["pwsh", "-Command", "make"],
                                                  "status": "completed", "exit_code": 0})
    line("event_msg", type="item_completed", item={"id": "w", "type": "Extension", "kind": "web.search", "query": "x"})
    line("event_msg", type="item_completed", item={"id": "z", "type": "Extension", "kind": "clock.sleep", "durationMs": 1500})
    line("event_msg", type="item_completed", item={"id": "u", "type": "DynamicToolCall", "tool": "update_running_summary"})
    ad.finish()
    book = _book(ir)
    assert (book["w"]["class"], book["u"]["class"]) == (replay.SKIP, replay.SKIP)
    steps = _convert(ir)["steps"]
    assert [s["do"] for s in steps] == ["shell", "wait"] and steps[1]["seconds"] == 1.5


# ---------------------------------------------------------------- 2026-12-15 실물 점검에서 찾은 것
def test_뒤로_넘긴_Antigravity_명령은_끝나기를_기다리지_않는다():
    """서버를 켠 명령(node server.mjs)이 '끝날 때까지 기다림'으로 들어가 재생이 멈출 뻔했다. 뒤로 넘긴 명령은
    실행 기록 148.1에 작업 번호가 있다."""
    ir = TraceIR("r", "antigravity", "s")
    ad = make_adapter("antigravity", ir)
    for i, task in ((1, b""), (2, _pb(148, _pb(1, "0123abcd-0000-0000-0000-000000000000/task-77")))):
        meta = _pb(4, _pb(1, f"c{i}") + _pb(2, "run_command") + _pb(3, json.dumps({"CommandLine": "node server.mjs"})))
        ad.feed({"idx": i, "step_type": 132, "status": 3, "metadata": meta, "step_payload": task}, "p", i, i + 1)
    ad.finish()
    assert [e.get("background") for e in ir.events] == [None, True]


def test_다시_시킬_글의_초안은_바꾼_파일과_AI가_적은_요약을_쓰고_읽기는_뺀다():
    from backend.computer_use import reask
    ir = _agy([("write_to_file", {"TargetFile": "C:\\w\\a.html", "CodeContent": "x", "toolSummary": "첫 화면 만들기"}),
               ("view_file", {"AbsolutePath": "C:\\w\\b.txt", "toolSummary": "설정 읽기"}),
               ("invoke_subagent", {"Prompt": "로그를 정리해 줘", "Role": "r", "TypeName": "t"})])
    text = reask.draft({"events": ir.events, "turn_id": ir.events[0]["turn_id"]}, ir)["text"]
    assert "파일 쓰기: C:\\w\\a.html - 첫 화면 만들기" in text
    assert "맡긴 일: 로그를 정리해 줘" in text
    assert "설정 읽기" not in text and "도구로 한 일" not in text


@pytest.mark.parametrize("code", [
    'document.querySelector("a")["click"]()', 'const k = "click"; el[k]()', "(el.click)()", 'el?.["remove"]?.()', "delete localStorage.x"])
def test_이름이_안_보이는_부르기와_지우기는_읽기가_아니다(code):
    assert not page_script.reads_only(code)


def test_바로_부르는_함수는_그대로_읽기다():
    assert page_script.reads_only("(() => { return document.title })()")
