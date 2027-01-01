# SPDX-FileCopyrightText: 2026 ORNel
# SPDX-License-Identifier: GPL-3.0-only
"""재생 갈래의 약속: 기록에 남은 도구 호출은 하나도 조용히 사라지지 않는다(backend/computer_use/replay.py).

등록된 모든 어댑터(ir.ADAPTERS)에 같은 검사를 한다. 새 AI를 더하면 SAMPLES에 그 AI의 기록 예를 넣어야 한다.
예에는 아는 도구뿐 아니라 **모르는 도구·모양이 깨진 호출·실패·거절**이 들어 있어야 뜻이 있다.
"""
import pytest

from backend import trace_conversion as tc
from backend.computer_use import replay
from backend.computer_use.ir import ADAPTERS, make_adapter
from backend.computer_use.ir.model import TraceIR
from tests.test_cu_antigravity import samples as _antigravity

T = "2026-12-15T00:00:%02dZ"


def _claude():
    tools = [
        ("a1", "mcp__computer-use__left_click", {"coordinate": [5, 5]}),
        ("a2", "mcp__computer-use__screenshot", {}),
        ("a3", "mcp__computer-use__새로_나온_동작", {"x": 1}),
        ("a4", "mcp__computer-use__computer_batch", {"actions": []}),
        ("a5", "mcp__Claude_Browser__navigate", {"url": "https://example.com"}),
        ("a6", "mcp__Claude_Browser__browser_batch", {"actions": []}),
        ("a7", "mcp__claude-in-chrome__computer", {"action": "left_click", "coordinate": [1, 2]}),
        ("a8", "Bash", {"command": "git status"}),
        ("a9", "PowerShell", {"command": "Get-Date"}),
        ("a10", "Write", {"file_path": "C:/x.txt", "content": "가"}),
        ("a11", "Read", {"file_path": "C:/x.txt"}),
        ("a12", "TodoWrite", {"todos": []}),
        ("a13", "ToolSearch", {"query": "x"}),
        ("a14", "AskUserQuestion", {}),
        ("a15", "처음_보는_도구", {"무엇": 1}),
        ("a16", "mcp__누군가의_서버__send_mail", {"to": "x"}),
        ("a17", None, {}),
        ("a18", "Agent", {"prompt": "x"}),
    ]
    yield {"type": "user", "sessionId": "s", "uuid": "u", "timestamp": T % 0, "message": {"content": "해 줘"}}
    for i, (native, name, inp) in enumerate(tools):
        yield {"type": "assistant", "sessionId": "s", "timestamp": T % (i + 1),
               "message": {"content": [{"type": "tool_use", "id": native, "name": name, "input": inp}]}}
        text, bad = ("The user doesn't want to proceed", True) if native == "a9" else ("ok", native == "a1")
        yield {"type": "user", "sessionId": "s", "timestamp": T % (i + 1), "toolUseResult": {},
               "message": {"content": [{"type": "tool_result", "tool_use_id": native, "is_error": bad,
                                        "content": text}]}}


_CLAUDE_IDS = {f"a{i}" for i in range(1, 19)}


def _codex():
    items = [
        {"id": "b1", "type": "McpToolCall", "server": "node_repl", "tool": "js", "arguments": {"code": "await sky.click({x: 1, y: 2})"}},
        {"id": "b2", "type": "McpToolCall", "server": "node_repl", "tool": "js", "arguments": {"code": "1 + 1"}},
        {"id": "b3", "type": "McpToolCall", "server": "node_repl", "tool": "js", "arguments": {}},
        {"id": "b4", "type": "McpToolCall", "server": "node_repl", "tool": "js_reset"},
        {"id": "b5", "type": "CommandExecution", "command": ["pwsh.exe", "-Command", "Get-Date"], "exit_code": 0},
        {"id": "b6", "type": "CommandExecution", "command": ["cmd.exe", "/c", "dir"], "status": "declined"},
        {"id": "b7", "type": "FileChange", "changes": {}},
        {"id": "b8", "type": "WebSearch"},
        {"id": "b9", "type": "McpToolCall", "server": "메일", "tool": "send", "arguments": {}},
        {"id": "b10", "type": "처음보는항목"},
        {"id": "b11", "type": "SubAgentActivity"},
    ]
    for i, item in enumerate(items):
        yield {"type": "event_msg", "timestamp": T % i,
               "payload": {"type": "item_completed", "turn_id": "t", "item": {"status": "completed", **item}}}


# provider → (기록 줄들, 장부에 반드시 있어야 할 호출 ID, 어댑터에 줄 세션 정보)
SAMPLES = {
    "antigravity": (_antigravity, {f"g{i}" for i in range(1, 9)}, None),
    "claude_code": (_claude, _CLAUDE_IDS, None),
    "codex": (_codex, {f"b{i}" for i in range(1, 12)}, {"session_id": "s"}),
}


def _read(provider):
    lines, ids, identity = SAMPLES[provider]
    ir = TraceIR("r", provider, "s")
    adapter = make_adapter(provider, ir, identity)
    for k, obj in enumerate(lines()):
        adapter.feed(obj, "p", k, k + 1)
    adapter.finish()
    return ir, ids


def test_등록된_AI마다_기록_예가_있다():
    assert set(SAMPLES) == set(ADAPTERS), "새 어댑터를 추가했으면 SAMPLES에 그 AI의 기록 예를 추가하세요."


@pytest.mark.parametrize("provider", sorted(ADAPTERS))
def test_모든_호출이_갈래와_이유를_가진다(provider):
    ir, ids = _read(provider)
    book = replay.ledger(ir)
    assert book["missing"] == []
    seen = {i["id"].split("#")[0] for i in book["items"]}
    assert ids <= seen, f"알림 없이 사라진 호출: {sorted(ids - seen)}"
    for item in book["items"]:
        assert item["class"] in replay.CLASSES and item["reason"].strip()
    assert sum(book["counts"].values()) == book["total"] == len(book["items"])


@pytest.mark.parametrize("provider,native,expected", [
    ("claude_code", "a1", replay.SKIP),            # AI도 실패한 클릭
    ("claude_code", "a2", replay.SKIP),            # 화면 읽기
    ("claude_code", "a9", replay.SKIP),            # 사용자가 거절한 명령 - 실행된 적이 없다
    ("claude_code", "a15", replay.REASK),          # 모르는 도구라도 이름은 있다
    ("claude_code", "a17", replay.IMPOSSIBLE),     # 이름조차 없다
    ("codex", "b2", replay.REASK),
    ("codex", "b3", replay.IMPOSSIBLE),
    ("codex", "b6", replay.SKIP),
    ("codex", "b10", replay.IMPOSSIBLE),
])
def test_갈래(provider, native, expected):
    ir, _ids = _read(provider)
    assert {i["id"]: i["class"] for i in replay.ledger(ir)["items"]}[native] == expected


def test_변환_결과의_모든_줄에_갈래가_있고_넣은_것은_그대로_재생이다():
    ir, _ids = _read("claude_code")
    for row in replay._rows(ir, {}):
        assert row["replay"] in replay.CLASSES
        if row["outcome"] == "included":
            assert row["replay"] == replay.EXACT
        elif row["replay"] == replay.EXACT:         # 사람이 내용을 보고 고르기를 기다리는 명령·파일 고치기
            assert row["blocking"] and row["class"] == "context"


def test_사람이_뺀_동작은_재생할_필요_없음이다():
    ir02 = {"frames": {}, "events": [
        {"id": "k", "seq": 1, "class": "action", "kind": "key.press", "chord": "tab", "repeat": 1},
        {"id": "x", "seq": 2, "class": "context", "kind": "other_tool", "tool": "무엇"}]}
    rows = tc.convert(ir02, {"k": {"drop": True}, "x": {"drop": True}})["actions"]
    assert [r["replay"] for r in rows] == [replay.SKIP, replay.SKIP]


def test_사라진_사건은_장부가_드러낸다():
    """갈래를 못 받은 사건을 missing으로 보이는가 - 이 시험이 없으면 위 검사가 늘 통과해도 모른다."""
    ir, _ids = _read("codex")
    assert "b5" in replay.ledger(ir, conversion_rows=[])["missing"]
