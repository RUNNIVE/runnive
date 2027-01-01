# SPDX-FileCopyrightText: 2026 ORNel
# SPDX-License-Identifier: GPL-3.0-only
"""실제 기록 대신 손으로 만든 Codex 줄과 셀로 시험한다."""

import json

from backend.computer_use import replay
from backend.computer_use.ir.codex import CodexAdapter
from backend.computer_use.ir.model import TraceIR
from backend.computer_use.library import CULibrary


def _item(native, kind, **body):
    return {"type": "event_msg", "payload": {"type": "item_completed", "turn_id": "t",
            "item": {"type": kind, "id": native, "status": "completed", **body}}}


def _request(native, name, **args):
    return {"type": "response_item", "payload": {"type": "function_call", "call_id": native,
                                                 "name": name, "arguments": json.dumps(args)}}


def _custom(native, patch):
    return {"type": "response_item", "payload": {"type": "custom_tool_call", "call_id": native,
                                                 "name": "apply_patch", "input": patch}}


def _cell(native, code, output=""):
    return _item(native, "McpToolCall", server="cua_repl", tool="js", arguments={"code": code},
                 result={"content": [{"type": "text", "text": output}]})


def _parse(*rows):
    ir = TraceIR("r", "codex", "s")
    a = CodexAdapter(ir, {"session_id": "s"})
    for i, row in enumerate(rows):
        a.feed(row, "p", i, i + 1)
    a.finish()
    return ir


def test_번호와_붙여넣기와_키_이름을_읽고_다른_창의_번호는_쓰지_않는다():
    ir = _parse(_cell("a", "const w = await cua.getApp({windowId:7}); await w.getAXState();",
                      json.dumps({"content": [{"type": "text", "text": "6 버튼 저장\n7 편집 이름"}]})),
                _cell("b", "await w.click(6); await w.setValue(7,'새 값'); await w.paste('가\\n나');"
                           "await w.pressKey('Control+Return'); await sky.hotkey({keys:['Ctrl','Page_Down']});"),
                _cell("c", "await sky.click({window:8,element_index:6});"),
                _cell("d", "await w.getAXState(); await w.click(6);"))
    assert ir.by_native["b"]["ax"]["name"] == "저장"
    assert ir.by_native["b#1"]["ax"]["name"] == "이름"
    assert ir.by_native["b#1"]["mode"] == "replace_value" and ir.by_native["b#1"]["text"] == "새 값"
    assert ir.by_native["b#2"]["delivery"] == "paste" and ir.by_native["b#2"]["text"] == "가\n나"
    assert ir.by_native["b#3"]["keys"] == "ctrl+enter"
    assert ir.by_native["b#4"]["keys"] == "Ctrl+Page_Down"
    for ev in [ir.by_native["c"], ir.by_native["d#1"]]:
        assert ev["ax_wanted"] and "ax" not in ev


def test_스크롤_좌표와_양_끌기_양끝과_중간점을_구분한다():
    ir = _parse(_cell("a", "await tab.scroll([0,11],'down',1.5); await tab.drag([1,2],[3,4]);"
                      "await sky.scroll({x:10,y:20,direction:'up',amount:5,modifiers:['Ctrl']});"
                      "await tab.cua.drag({path:[{x:1,y:2},{x:5,y:4},{x:3,y:4}]});"
                      "await sky.drag({start_x:1,start_y:2,end_x:3,end_y:4});"
                      "await tab.cua.scroll({x:4,y:3,scrollX:2,scrollY:12});"))
    browser, drag, sky, path, desktop, pixel = ir.events
    assert browser["page"] and browser["amount"] == 1.5 and browser["point"]["x"] == 0
    assert sky["point"]["y"] == 20 and sky["amount"] == 5 and sky["modifiers"] == "Ctrl"
    for ev in (drag, path, desktop):
        assert ev["kind"] == "pointer.drag" and ev["point"]["x"] == 1 and ev["point2"]["y"] == 4
    assert path["path_points"][1]["x"] == 5
    assert (pixel["delta_x"], pixel["delta_y"], pixel["unit"]) == (2, 12, "pixel")
    assert "amount" not in pixel


def test_명령_인자와_완료가_어느_순서로_와도_한_번만_센다():
    request = _request("a", "shell_command", command="요청", workdir="a", timeout_ms=1350)
    done = _item("a", "CommandExecution", command=["C:/x/pwsh.exe", "-NoProfile", "-Command", "실제"], cwd="b")
    for rows in ((request, done), (done, request)):
        ir = _parse(*rows)
        ev, = ir.events
        assert ev["command"] == "실제" and ev["cwd"] == "b" and ev["shell"] == "pwsh"
        assert ev["timeout_s"] == 1.35
    ir = _parse(_request("b", "exec_command", cmd="명령", workdir="c", yield_time_ms=200),
                _item("c", "CommandExecution", command=["bash", "-lc", "글", "인자"]),
                _item("d", "CommandExecution", command=["cmd.exe", "/c", "dir"], status="declined"))
    b, c, d = ir.events
    assert b["command"] == "명령" and b["cwd"] == "c" and b["shell"] == "?" and "timeout_s" not in b
    assert c["shell"] == "?" and "command" not in c
    assert d["status"] == "denied" and d["command"] == "dir"


PATCH = ("*** Begin Patch\n*** Add File: 새 글\n+가\n+\n*** Update File: a\n*** Move to: b\n"
         "@@\n 앞\n-옛 글\n+새 글\n*** Delete File: c\n*** End Patch\n")


def test_통째로_쓰기와_찾아_바꾸기와_옮기기와_삭제_하나라도_깨지면_보류한다():
    changes = {"새 글": {"type": "add", "content": "가\n\n"},
               "a": {"type": "update", "unified_diff": "@@ -1,2 +1,2 @@\n 앞\n-옛 글\n+새 글\n", "move_path": "b"},
               "c": {"type": "delete", "content": "원래 글"}}
    ir = _parse(_item("a", "FileChange", changes=changes), _custom("b", PATCH),
                _custom("c", PATCH[:-8]), _item("d", "FileChange", changes={**changes, "x": {"type": "add"}}),
                _custom("e", PATCH), _item("e", "FileChange", changes={}))
    expected = [{"op": "write", "path": "새 글", "content": "가\n\n"},
                {"op": "edit", "path": "a", "edits": [{"old": "앞\n옛 글\n", "new": "앞\n새 글\n", "all": False}]},
                {"op": "move", "path": "a", "dest": "b"}, {"op": "delete", "path": "c"}]
    assert len(ir.events) == 5
    for k in "abe":
        assert ir.by_native[k]["files"] == expected
    assert ir.by_native["c"]["files"] == ir.by_native["d"]["files"] == []


def test_짝_없는_도구와_망가진_셀도_장부에_남는다():
    bad = _request("a", "js")
    bad["payload"].update(arguments="{", namespace="mcp__node_repl")
    ir = _parse(bad, _request("b", "unknown", x=1), _request("c", "update_plan", plan=[]),
                _custom("d", PATCH), _request("e", "wait"), _item("f", "WebSearch"))
    book = replay.ledger(ir)
    assert not book["missing"] and book["total"] == 6
    assert {r["id"] for r in book["items"]} == set("abcdef")
    assert next(r["class"] for r in book["items"] if r["id"] == "a") == "impossible"


def test_화면_없이_일한_대화는_원할_때만_보인다(tmp_path):
    env = {"CODEX_HOME": str(tmp_path), "CLAUDE_CONFIG_DIR": str(tmp_path)}
    lib = CULibrary(str(tmp_path / "out"), env=env)
    rows = [{"type": "session_meta", "payload": {"id": "s"}},
            _custom("a", PATCH), _item("a", "FileChange", changes={}), _custom("b", PATCH),
            _request("c", "exec_command", cmd="가짜 명령"), _item("d", "ImageView")]
    claude = [{"type": "assistant", "sessionId": "c", "message": {"content": [
        {"type": "tool_use", "id": name, "name": name, "input": {}} for name in ("Bash", "Read", "Write")]}}]
    for name, data in (("sessions/rollout-s.jsonl", rows), ("projects/p/c.jsonl", claude)):
        path = tmp_path / name
        path.parent.mkdir(parents=True)
        path.write_text("".join(json.dumps(r) + "\n" for r in data), encoding="utf8")
    assert not lib.scan_once() and lib._last_error is None
    assert lib.status()["hidden_work"] == 2
    assert lib.list()["total"] == 0
    entries = lib.list(include_work=True)["records"]
    assert {r["provider"]: r["work_count"] for r in entries} == {"codex": 3, "claude_code": 2}
    codex = next(e for e in entries if e["provider"] == "codex")
    ir = lib._holder(codex["record_id"])[2]["ir"]
    assert ir.by_native["b"]["files"][0]["content"] == "가\n\n"


def test_상대_경로의_기준은_요청_당시_폴더이고_커서에는_남기지_않는다():
    from backend.computer_use.sources import CodexSource
    head = json.dumps({"type": "session_meta", "payload": {"id": "s", "cwd": "처음"}}).encode()
    assert "cwd" not in CodexSource().identify(head)
    assert CodexSource().identify(head, for_open=True)["cwd"] == "처음"
    ir = _parse({"type": "turn_context", "payload": {"cwd": "가"}}, _custom("a", PATCH),
                {"type": "turn_context", "payload": {"cwd": "나"}}, _custom("b", PATCH))
    assert [e["cwd"] for e in ir.events] == ["가", "나"]


def test_안의_일이_따로_적힌_묶음_실행은_겉포장이고_아니면_다시_시킬_일이다():
    from backend.computer_use import replay
    from backend.computer_use.ir import make_adapter
    from backend.computer_use.ir.model import TraceIR
    ir = TraceIR("r", "codex", "s")
    ad = make_adapter("codex", ir, {"session_id": "s"})

    def line(kind, **payload):
        ad.feed({"type": kind, "timestamp": "2026-12-15T00:00:00Z", "payload": payload}, "p", 0, 1)
    line("event_msg", type="task_started", turn_id="t")
    line("response_item", type="custom_tool_call", call_id="a", name="exec", input="묶음")
    line("event_msg", type="item_completed", item={"id": "i", "type": "CommandExecution", "command": ["pwsh", "-Command", "make"],
                                                  "status": "completed", "exit_code": 0})
    line("response_item", type="custom_tool_call_output", call_id="a", output="ok")
    line("response_item", type="custom_tool_call", call_id="b", name="exec", input="묶음")
    line("response_item", type="custom_tool_call_output", call_id="b", output="ok")
    ad.finish()
    book = {i["id"]: i["class"] for i in replay.ledger(ir)["items"]}
    assert book["a"] == replay.SKIP and book["b"] == replay.REASK and book["i"] == replay.EXACT


def test_명령만_한_기록_개수는_눌렀을_때_나올_것만_센다(tmp_path):
    env = {"CODEX_HOME": str(tmp_path), "CLAUDE_CONFIG_DIR": str(tmp_path)}
    lib = CULibrary(str(tmp_path / "out"), env=env)
    for sid in ("s1", "s2"):
        path = tmp_path / "sessions" / f"rollout-{sid}.jsonl"
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("".join(json.dumps(r) + "\n" for r in (
            {"type": "session_meta", "payload": {"id": sid}}, _custom("a" + sid, PATCH))), encoding="utf8")
    lib.scan_once()
    first = lib.list(include_work=True)["records"][0]["record_id"]
    lib.update(first, hidden=True)
    for options in ({}, {"provider": "codex"}, {"provider": "claude_code"}, {"hidden": True}):
        assert lib.list(**options)["hidden_work"] == lib.list(include_work=True, **options)["total"], options
    lib.update(first, hidden=False)
    assert lib.list()["hidden_work"] == 2
