# SPDX-FileCopyrightText: 2026 ORNel
# SPDX-License-Identifier: GPL-3.0-only
"""AI가 한 동작을 **줄여서 '확정'하지 않는다** — 키 반복·누르고 있기·보조키·버튼·누른 횟수.

실측(2026-12-13): 'Tab 5번'이 한 번으로, 'w 3초 누르기'가 한 번 누르기로, Ctrl+클릭이 보통 클릭으로 바뀌면서 모두
✓ 확정으로 보였다. 정확히 옮기거나(키 반복), 못 옮기면 변환 불가로 보여야 한다.
"""
import pytest

from backend import trace_conversion as tc
from backend.computer_use import bridge
from backend.computer_use.ir.codex import CodexAdapter
from backend.computer_use.ir.model import TraceIR
from tests.test_cu_claude_shapes import B, TREE, _click, _ctx, _Env, _review

D = "mcp__computer-use__"
SHOT = (D + "screenshot", {}, (64, 40))


def _acts(env, sid, calls):
    rid, select, view, store = _review(env, sid, calls)
    return rid, select, [v for v in view["steps"] if v["role"] == "act"], view["conversion"]["steps"], store


def test_같은_키_여러_번은_그_횟수대로_옮긴다():
    env = _Env()
    rid, select, acts, steps, store = _acts(env, "hk1", [
        (D + "key", {"text": "Tab", "repeat": 5}, False), (D + "key", {"text": "ctrl+v", "repeat": 3}, False),
        (D + "key", {"text": "Return"}, False)])
    assert [a["status"] for a in acts] == ["confirmed"] * 3
    keys = [s for s in steps if s["do"] == "key"]
    assert [(s["key"], s.get("modifiers"), s.get("repeat")) for s in keys] == \
        [("tab", None, 5), ("v", ["ctrl"], 3), ("enter", None, None)]
    assert acts[0]["label"] == "키 Tab ×5"
    made = env.lib.review_build(rid, select, "키 반복", store)
    loops = [(i.get("loop_mode"), i.get("loop_count")) for c in made["data"]["cycles"] for i in c["actions"]
             if i.get("loop_mode") == "count"]
    assert loops == [("count", 5), ("count", 3)]          # 실제로 돌 매크로에도 횟수가 들어간다


def test_묶음_안의_반복도_같다():
    _r, _s, _a, steps, _st = _acts(_Env(), "hk2", [(D + "computer_batch", {"actions": [
        {"action": "key", "text": "down", "repeat": 4}, {"action": "key", "text": "Return"}]}, False)])
    assert [(s["key"], s.get("repeat")) for s in steps if s["do"] == "key"] == [("down", 4), ("enter", None)]


@pytest.mark.parametrize("call, why", [
    ((D + "hold_key", {"text": "w", "duration": 3}, False), "누르고 있는"),
    ((D + "key", {"text": "Tab", "repeat": "여러 번"}, False), "몇 번"),
    ((D + "left_click", {"coordinate": [10, 10], "text": "ctrl"}, False), "보조키"),
    ((D + "left_click", {"coordinate": [10, 10], "modifiers": "ctrl"}, False), "보조키"),
    ((D + "scroll", {"coordinate": [10, 10], "scroll_direction": "up", "scroll_amount": 3, "text": "ctrl"}, False), "보조키"),
    ((D + "left_click_drag", {"start_coordinate": [1, 1], "coordinate": [9, 9], "text": "shift"}, False), "보조키"),
])
def test_못_옮기는_것은_줄이지_않고_변환_불가로_보인다(call, why):
    _r, _s, acts, steps, _st = _acts(_Env(), "hk3", [SHOT, call])
    assert [a["status"] for a in acts] == ["unconvertible"] and steps == []
    assert why in acts[0]["reasons"][0]


@pytest.mark.parametrize("extra", [{"modifiers": "ctrl"}, {"text": "shift"}])
def test_앱_안_브라우저의_보조키_클릭은_보통_클릭이_되지_않는다(extra):
    read = (B + "read_page", {}, False, {"text": TREE + _ctx("seed", "http://localhost:1/a")})
    name, inp, *rest = _click("ref_3")
    _r, _s, acts, steps, _st = _acts(_Env(), "hk4", [read, (name, dict(inp, **extra), *rest)])
    assert acts[0]["status"] == "unconvertible" and not [s for s in steps if s.get("op") == "click"]


def _codex(code):
    ir = TraceIR("r", "codex", "s")
    ad = CodexAdapter(ir, {"session_id": "s"})
    ad._cell("c1", 'globalThis.t = await cua.createBrowserTab("a", "https://example.test/");', None, 1.0)
    evs = ad._cell("c2", code, None, 2.0)
    for e in evs:
        e["outcome"] = "ok"
    step = {"id": "c2", "role": "act", "events": evs}
    return tc.convert(bridge.to_conversion_ir([step], provider="codex"))


TARGET = 't.playwright.getByRole("button", {name: "저장", exact: true})'


@pytest.mark.parametrize("args", [
    '{modifiers: ["Control"]}', "{modifiers: mods}", "{modifiers}", "opts", '{button: "right"}', "{button: which}",
    "{clickCount: 2}", "{clickCount: 3}"])
def test_Codex_웹_대상을_다르게_누른_것은_보통_클릭이_되지_않는다(args):
    out = _codex(f"await {TARGET}.click({args});")
    assert out["steps"] == [] and out["actions"][0]["status"] == tc.UNRESOLVED


@pytest.mark.parametrize("args", ["", "{}", "{timeout: 5000}", '{button: "left"}', "{modifiers: []}", "{clickCount: 1}"])
def test_Codex_보통_클릭은_예전처럼_옮긴다(args):
    out = _codex(f"await {TARGET}.click({args});")
    assert [s["op"] for s in out["steps"]] == ["click"] and out["actions"][0]["status"] == tc.AUTO
