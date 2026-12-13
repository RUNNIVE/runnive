# SPDX-FileCopyrightText: 2026 ORNel
# SPDX-License-Identifier: GPL-3.0-only
"""스캐너 빠른 길(덩어리 안 위치 찾기·첫머리 거르기·그림 글자 비우기)이 예전 길(줄마다 prefilter → json)과
**같은 결과**를 낸다. 덩어리를 아주 작게 해서 경계가 줄 한가운데·줄바꿈 바로 앞뒤로 수없이 지나가게 한다.

실측(이 PC 기록 6.75GB, 같은 조건 번갈아 3번씩): 예전 76~100초 → 46~66초, 결과 지문 같음.
"""
import json
import os
import random
import tempfile

import pytest

from backend.computer_use import scanner as scan_mod
from backend.computer_use import sources as src
from backend.computer_use.scanner import Scanner
from backend.computer_use.store import CUStore
from tests import cu_fixtures as fx

B64 = "QUJD" * 2000          # 8KB짜리 그림 글자(base64)


class Slow:
    """빠른 찾기(candidates)를 숨긴 출처 - 스캐너가 줄마다 prefilter를 부르는 예전 길로 간다."""

    def __init__(self, inner):
        self._inner = inner

    def __getattr__(self, name):
        if name == "candidates":
            raise AttributeError(name)
        return getattr(self._inner, name)


def _tricky_files(root):
    claude = os.path.join(root, "claude", "projects", "p")
    codex = os.path.join(root, "codex", "sessions", "2026", "10", "09")
    steps = fx.expand([{"turn": "요청"}, {"shot": 1}, {"click": [10, 20], "desc": "Click"}, {"type": "hello"},
                       {"shell": True}, {"key": "Return"}, {"shot": 2}, {"turn": "둘째"}, {"click": [1, 2]}, {"shot": 3}])
    built = fx.claude("s1", steps)
    lines = []
    for obj in built.lines:
        lines.append(obj)
        # 표지가 '글자 안에만' 든 줄(따옴표가 이스케이프됨), 생각만 든 줄, 큰 그림 줄
        lines.append({"type": "assistant", "sessionId": "s1", "timestamp": obj["timestamp"],
                      "message": {"role": "assistant", "content": [{"type": "text",
                                  "text": 'mention "tool_use" and "type":"user" and mcp__computer-use__ in text'}]}})
    lines.append({"type": "assistant", "sessionId": "s1", "message": {"content": [{"type": "thinking", "thinking": "x" * 500}]}})
    lines.append({"type": "user", "sessionId": "s1", "timestamp": fx.iso(fx.T0 + 50), "toolUseResult": {},
                  "message": {"role": "user", "content": [{"type": "tool_result", "tool_use_id": "toolu_s1_002",
                              "content": [{"type": "image", "source": {"type": "base64", "data": B64 * 20}}]}]}})
    fx.write(os.path.join(claude, "s1.jsonl"), lines)
    # 줄바꿈이 CRLF인 Claude 기록
    crlf = fx.claude("s2", steps)
    os.makedirs(claude, exist_ok=True)
    with open(os.path.join(claude, "s2.jsonl"), "w", encoding="utf-8", newline="") as f:
        for obj in crlf.lines:
            f.write(json.dumps(obj, ensure_ascii=False, separators=(",", ":")) + "\r\n")
    cx = fx.codex("x1", steps, window={"id": 7, "app": "notepad.exe", "title": "메모장"})
    extra = []
    for obj in cx.lines:
        extra.append(obj)
        extra.append({"timestamp": obj["timestamp"], "ordinal": 0, "type": "event_msg",
                      "payload": {"type": "item_completed", "item": {"type": "Reasoning", "id": "r", "summary_text": ["node_repl"]}}})
        extra.append({"timestamp": obj["timestamp"], "ordinal": 0, "type": "token_usage_record",
                      "payload": {"usage": "item_completed function_call node_repl"}})
    extra.append({"timestamp": fx.iso(fx.T0 + 90), "ordinal": 99, "type": "compacted",
                  "payload": {"message": "x", "replacement_history": [{"type": "function_call", "name": "js", "arguments": "await sky.click({x:1})"}]}})
    fx.write(os.path.join(codex, "rollout-2026-10-09T00-00-00-x1.jsonl"), extra)
    # 띄어쓰기가 있는 JSON(첫머리 무늬가 공백을 견디는지)
    spaced = fx.codex("x2", steps)
    with open(os.path.join(codex, "rollout-2026-10-09T00-00-00-x2.jsonl"), "w", encoding="utf-8") as f:
        for obj in spaced.lines:
            f.write(json.dumps(obj, ensure_ascii=False, indent=None, separators=(", ", ": ")) + "\n")
    return {"CLAUDE_CONFIG_DIR": os.path.join(root, "claude"), "CODEX_HOME": os.path.join(root, "codex")}


def _scan(env, sources_list, data_dir):
    sc = Scanner(CUStore(os.path.join(data_dir, "computer_use")), env=env, clock=lambda: fx.T0 + 10_000,
                 sources_list=sources_list)
    settings = {"providers": {"claude_code": True, "codex": True}, "range_days": None}
    while sc.scan(settings=settings, budget_bytes=1 << 40, budget_seconds=1e9)["unfinished"]:
        pass
    index = sc.store.load_index()
    out = {}
    for rid, e in index["records"].items():
        rec = sc.store.load_record(rid)
        out[rid] = (e["session_id"], e["cu_count"], e["acting_count"], sorted(e["apps"]),
                    sorted(rec.get("seen_cu_ids", {})), sorted((k, v) for k, v in rec.get("islands", {}).items()),
                    sorted(rec.get("pending", [])))
    return out, index.get("cu_owner")


@pytest.mark.parametrize("chunk", [7, 61, 256, 4096, 8 << 20])
def test_빠른_길과_예전_길이_덩어리_크기와_상관없이_같은_결과(chunk, monkeypatch):
    root = tempfile.mkdtemp(prefix="cu_fast_")
    env = _tricky_files(root)
    monkeypatch.setattr(scan_mod, "READ_CHUNK", chunk)
    monkeypatch.setattr(scan_mod, "MIN_CHUNK", 1)
    fast = _scan(env, list(src.all_sources()), os.path.join(root, "fast"))
    slow = _scan(env, [Slow(s) for s in src.all_sources()], os.path.join(root, "slow"))
    assert fast == slow
    assert len(fast[0]) == 4 and all(v[1] for v in fast[0].values())


def test_거대한_줄은_양쪽_모두_풀지_않고_건너뛴다(monkeypatch):
    root = tempfile.mkdtemp(prefix="cu_fast_huge_")
    env = _tricky_files(root)
    path = os.path.join(env["CLAUDE_CONFIG_DIR"], "projects", "p", "s1.jsonl")
    with open(path, "a", encoding="utf-8") as f:
        f.write(json.dumps({"type": "assistant", "sessionId": "s1", "message": {"content": [
            {"type": "tool_use", "id": "toolu_huge", "name": "mcp__computer-use__left_click", "input": {"pad": "y" * 9000}}]}}) + "\n")
        f.write(json.dumps({"type": "assistant", "sessionId": "s1", "timestamp": fx.iso(fx.T0 + 99), "message": {"content": [
            {"type": "tool_use", "id": "toolu_after", "name": "mcp__computer-use__left_click", "input": {}}]}}) + "\n")
    monkeypatch.setattr(scan_mod, "HUGE_LINE", 4096)
    for chunk in (100, 5000):
        monkeypatch.setattr(scan_mod, "READ_CHUNK", chunk)
        monkeypatch.setattr(scan_mod, "MIN_CHUNK", 1)
        fast = _scan(env, list(src.all_sources()), os.path.join(root, f"f{chunk}"))
        slow = _scan(env, [Slow(s) for s in src.all_sources()], os.path.join(root, f"s{chunk}"))
        assert fast == slow
        seen = next(v[4] for v in fast[0].values() if v[0] == "s1")
        assert "toolu_after" in seen and "toolu_huge" not in seen


def test_줄마다_빠른_찾기와_prefilter가_같다():
    rnd = random.Random(7)
    pieces = [b'{"type":"user","message":{"content":"hi"}}', b'{"type":"assistant","message":{"content":[{"type":"thinking"}]}}',
              b'{"a":"mention \\"tool_use\\" here"}', b'{"x":1}', b'',
              b'{"timestamp":"t","ordinal":1,"type":"event_msg","payload":{"type":"item_completed","item":{"type":"Reasoning"}}}',
              b'{"timestamp":"t","ordinal":1,"type":"event_msg","payload":{"type":"item_completed","item":{"type":"McpToolCall","server":"node_repl"}}}',
              b'{"timestamp":"t","ordinal":1,"type":"event_msg","payload":{"type":"task_started"}}',
              b'{"timestamp":"t","ordinal":1,"type":"compacted","payload":{"message":"function_call"}}',
              b'{"timestamp":"t","ordinal":1,"type":"response_item","payload":{"type":"function_call_output"}}',
              b'{"type":"assistant","message":{"content":[{"type":"tool_use","name":"mcp__computer-use__key"}]}}']
    for source in src.all_sources():
        for _ in range(50):
            lines = [rnd.choice(pieces) for _ in range(rnd.randrange(1, 30))]
            buf = b"\n".join(lines) + b"\n"
            slow = []
            at = 0
            for line in buf.split(b"\n")[:-1]:
                if line and source.prefilter(line):
                    slow.append((at, at + len(line), line))
                at += len(line) + 1
            assert list(source.candidates(buf, 1 << 20)) == slow
