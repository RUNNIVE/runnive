# SPDX-FileCopyrightText: 2026 ORNel
# SPDX-License-Identifier: GPL-3.0-only
"""Codex 화면 조작 셀의 **실제로 있었던 모양**을 지키는 회귀 시험(4.1 발견·4.2 IR·변환 다리).

실측(이 PC의 Codex 기록 0.142~0.162)에서 예전 판정(sky.*·정확히 tab.*)은 화면 조작 셀 대부분을 놓쳤다:
  - cua.createBrowserTab()으로 받은 탭을 globalThis에 담아 **뒤 셀들에서** uiTab.goto(…)처럼 쓴다
  - <탭>.playwright.getByRole(…, {name}).click() / .locator(…).fill(…) / 대상만 변수에 담아 btn.click()
  - 만든 곳이 기록에 없는 탭 변수(flowTab)도 X.playwright를 쓰면 탭이다
아래 셀들은 그 모양을 그대로 따르고 값만 가짜다. 반대로 AI가 직접 띄운 독립 Playwright(pw.chromium.launch)와
페이지 안 일반 JS(document.querySelector(…).click())는 화면 조작이 아니다.
"""
import json
import os
import tempfile

from backend.computer_use import bridge, codex_js
from backend.computer_use.library import CULibrary
from backend.computer_use.scanner import record_id_for
from backend import trace_conversion as tc

T0 = 1_790_000_000.0

# ── 실제 기록에서 본 모양(값은 가짜) ───────────────────────────────────────────
CELL_CREATE = 'globalThis.uiTab = await cua.createBrowserTab("탭", "https://example.test/", { visible: true });'
CELL_GOTO = 'await uiTab.goto("https://example.test/login");'
CELL_ROLE = ('await uiTab.playwright.getByRole("button", {name: "로그인표식", exact: true}).click();\n'
             'await uiTab.playwright.waitForTimeout(500);\n'
             'nodeRepl.write(await uiTab.playwright.domSnapshot());')
CELL_FILL = ('await uiTab.playwright.locator("#q").fill("검색어표식");\n'
             'const more = uiTab.playwright.getByText("더보기표식");\n'
             'await more.click();')
CELL_REFINED = 'await uiTab.playwright.getByRole("link", {name: "다음"}).nth(1).click();'
CELL_REGEX = 'await uiTab.playwright.getByRole("button", { name: /정규식표식/ }).click();'
CELL_PRESS = 'await uiTab.playwright.getByLabel("메모").press("Enter");'
CELL_PLAIN = 'await uiTab.click({x: 10, y: 20});'            # 탭 표지 없이 - 앞 셀에서 만든 탭이라 안다
CELL_LEGACY = ('await tab.goto("https://example.test/");\n'
               'nodeRepl.write(await tab.get_visible_dom());\n'
               'await tab.keypress({key: "Enter"});')
CELL_SIGNATURE = 'await flowTab.playwright.getByRole("button",{name:"다음",exact:true}).click();'
CELL_BROWSER = ('const b = await cua.getBrowser();\n'
                'globalThis.newTab = await b.tabs.new();\n'
                'await newTab.goto("https://example.test/a");')
CELL_SKY = 'const w = await sky.list_windows();\nawait sky.click({window: 1, x: 5, y: 6});'
CELL_STANDALONE = ('const pw = require("playwright");\n'
                   'const browser = await pw.chromium.launch();\n'
                   'const page = await browser.newPage();\n'
                   'await page.goto("https://example.test/");\n'
                   'await page.click("#x");')
CELL_DOM_JS = ('nodeRepl.write(await uiTab.playwright.evaluate(() => {\n'
               '  document.querySelector("#a").click();\n'
               '  return [1, 2].map(x => x * 2);\n'
               '}));')


def _calls(*cells):
    reader = codex_js.CellReader(keep_targets=True)
    out = []
    for code in cells:
        out.append([(c["family"], c["method"], c.get("element"), bool(c.get("complex"))) for c in reader.read(code)])
    return out, reader


def test_만든_곳으로_확인한_탭은_뒤_셀에서도_화면_조작이다():
    cells, reader = _calls(CELL_CREATE, CELL_GOTO, CELL_PLAIN)
    assert cells[0] == [("cua", "createBrowserTab", None, False)]
    assert cells[1] == [("tab", "goto", None, False)]
    assert cells[2] == [("tab", "click", None, False)]
    assert reader.state["tabs"] == ["uiTab"]


def test_playwright_대상은_역할·이름·css·글자를_그대로_둔다():
    cells, _ = _calls(CELL_CREATE, CELL_ROLE, CELL_FILL)
    role_click, wait, snap = cells[1]
    assert role_click == ("locator", "click", {"by": "role", "role": "button", "name": "로그인표식", "exact": True}, False)
    assert wait[:2] == ("tab", "waitForTimeout") and snap[:2] == ("tab", "domSnapshot")
    fill, more = cells[2]
    assert fill == ("locator", "fill", {"by": "css", "value": "#q"}, False)
    assert more == ("locator", "click", {"by": "text", "value": "더보기표식"}, False)   # 대상 변수에 담았다가 누름


def test_지금_IR로_정확히_못_적는_대상은_추측하지_않는다():
    cells, _ = _calls(CELL_CREATE, CELL_REFINED, CELL_REGEX)
    assert cells[1] == [("locator", "click", None, True)]       # nth(1)
    assert cells[2] == [("locator", "click", None, True)]       # 이름이 정규식


def test_옛_tab·sky와_표지로_확인한_탭():
    cells, reader = _calls(CELL_LEGACY, CELL_SIGNATURE, CELL_SKY, CELL_BROWSER)
    assert [c[:2] for c in cells[0]] == [("tab", "goto"), ("tab", "get_visible_dom"), ("tab", "keypress")]
    assert cells[1][0][:2] == ("locator", "click") and "flowTab" in reader.state["tabs"]
    assert [c[:2] for c in cells[2]] == [("sky", "list_windows"), ("sky", "click")]
    assert [c[:2] for c in cells[3]] == [("cua", "getBrowser"), ("cua", "createBrowserTab"), ("tab", "goto")]


def test_독립_playwright와_페이지_안_일반_JS는_화면_조작이_아니다():
    cells, _ = _calls(CELL_STANDALONE)
    assert cells == [[]]
    cells, _ = _calls(CELL_CREATE, CELL_DOM_JS)
    assert [c[:2] for c in cells[1]] == [("tab", "evaluate")]     # document…click()은 안 센다


def test_사건_종류는_예전과_같고_새_모양은_해석_못_하면_그대로_둔다():
    kinds = {m: codex_js.kind_of({"family": f, "method": m}) for f, m in
             [("tab", "goto"), ("tab", "getAXState"), ("cua", "createBrowserTab"), ("tab", "waitForTimeout")]}
    assert kinds["goto"] == ("action", "browser.navigate")
    assert kinds["getAXState"] == ("observation", "browser.read")
    assert kinds["createBrowserTab"] == ("control", "browser.new_page")
    assert kinds["waitForTimeout"] == ("control", "wait")
    assert codex_js.kind_of({"family": "locator", "method": "press"}) == ("action", "browser.press")
    assert codex_js.kind_of({"family": "tab", "method": "zzz"}) == ("action", "tab.zzz")


def test_탭_아래_묶음_API와_셀을_넘는_대상_변수():
    """0.145 실측: 대상만 앞 셀에서 globalThis에 담고 뒤 셀에서 qBoxes.nth(1).fill(…)로 칸을 채웠다.
    0.142~0.155 실측: tab.dev.logs()·tabC3.ax.get()·tab.capabilities.get() - 탭 아래 묶음의 읽기."""
    cells, reader = _calls(
        CELL_CREATE,
        'globalThis.qBoxes = uiTab.playwright.locator("input.q");',
        'await qBoxes.nth(1).fill("값표식");\nawait qBoxes.nth(1).press("Enter");',
        'nodeRepl.write(await tab.dev.logs());\nnodeRepl.write(await tabC3.ax.get());',
    )
    assert cells[1] == []                                     # 대상만 만들어 담음 - 동작은 아직 없다
    assert [c[:2] for c in cells[2]] == [("locator", "fill"), ("locator", "press")]
    assert all(c[2] is None and c[3] for c in cells[2])     # nth - 정확히 못 적으니 대상 없이
    assert [c[:2] for c in cells[3]] == [("tab", "dev.logs"), ("tab", "ax.get")]
    assert "tabC3" in reader.state["tabs"] and "qBoxes" in reader.state["locators"]
    assert codex_js.kind_of({"family": "tab", "method": "ax.get"}) == ("observation", "browser.read")
    # 0.145·0.153 실측: tab.dom_cua.get_visible_dom()·click(…)·keypress(…) - 읽기와 조작을 가른다
    cells, _ = _calls('nodeRepl.write(await tab.dom_cua.get_visible_dom());\nawait tab.dom_cua.click({node: 3});')
    assert [codex_js.kind_of({"family": f, "method": m}) for f, m, *_ in cells[0]] == [
        ("observation", "browser.read"), ("action", "pointer.click")]
    assert codex_js.kind_of({"family": "tab", "method": "cua.keypress"}) == ("action", "key.press")
    assert codex_js.kind_of({"family": "tab", "method": "mouse.click"}) == ("action", "tab.mouse.click")


def test_새_브라우저_객체_API는_탭이_아니고_읽기는_읽기다():
    """0.162 실측: globalThis.iab = await agent.browsers.getDefault() 뒤에 iab.capabilities.get(…)·iab.documentation()·
    iab.tabs.list(). capabilities를 탭 표지로 보던 첫 판정은 이 브라우저를 탭으로 묶어 읽기를 '화면 바꿈'으로 셌다."""
    cells, reader = _calls(
        'globalThis.iab = await agent.browsers.getDefault();\nnodeRepl.write(await iab.documentation());',
        'globalThis.cap = await iab.capabilities.get("viewport");\nnodeRepl.write(JSON.stringify(await iab.tabs.list()));',
        'globalThis.t1 = await iab.tabs.new();\nawait t1.goto("https://example.test/");',
        'await iab.tabs.finalize();',
    )
    assert "iab" in reader.state["browsers"] and "iab" not in reader.state["tabs"]
    assert all(codex_js.kind_of({"family": f, "method": m})[0] == "observation"
               for f, m, *_ in cells[0] + cells[1])
    assert [c[:2] for c in cells[2]] == [("cua", "createBrowserTab"), ("tab", "goto")] and "t1" in reader.state["tabs"]
    assert codex_js.kind_of({"family": "browser", "method": "tabs.finalize"}) == ("action", "browser.tabs.finalize")


def test_정규식_안의_글자는_지운다():
    b = codex_js.blank(CELL_REGEX)
    assert "정규식표식" not in b and len(b) == len(CELL_REGEX)


# ── 4.1 발견 · 4.2 열기 · 다리 ────────────────────────────────────────────────
class _Env:
    def __init__(self):
        self.root = tempfile.mkdtemp(prefix="cu_shapes_")
        self.env = {"CLAUDE_CONFIG_DIR": os.path.join(self.root, "claude"), "CODEX_HOME": os.path.join(self.root, "codex")}
        self.lib = CULibrary(os.path.join(self.root, "ornel"), env=self.env, clock=lambda: T0 + 999_999)
        self.lib.store.save_settings(dict(self.lib.settings(), enabled=True, range_days=None))

    def rollout(self, sid, cells):
        path = os.path.join(self.env["CODEX_HOME"], "sessions", "2026", "10", "09", f"rollout-2026-10-09T00-00-00-{sid}.jsonl")
        os.makedirs(os.path.dirname(path), exist_ok=True)
        t = [T0]

        def iso():
            import datetime
            return datetime.datetime.fromtimestamp(t[0], datetime.timezone.utc).isoformat().replace("+00:00", "Z")

        lines = [{"timestamp": iso(), "ordinal": 0, "type": "session_meta",
                  "payload": {"id": sid, "timestamp": iso(), "cli_version": "0.154.0", "originator": "Codex Desktop"}}]

        def ev(payload):
            lines.append({"timestamp": iso(), "ordinal": len(lines), "type": "event_msg", "payload": payload})

        ev({"type": "task_started", "turn_id": "turn-1"})
        ev({"type": "item_completed", "turn_id": "turn-1", "item": {"type": "UserMessage", "id": "u1",
                                                                   "content": [{"type": "text", "text": "요청"}]}})
        for k, code in enumerate(cells):
            t[0] += 5
            ev({"type": "item_completed", "turn_id": "turn-1", "started_at_ms": int(t[0] * 1000) - 900,
                "completed_at_ms": int(t[0] * 1000),
                "item": {"type": "McpToolCall", "id": f"call_{sid}_{k}", "server": "node_repl", "tool": "js",
                         "status": "completed", "arguments": {"code": code, "title": f"셀 {k}"},
                         "result": {"content": [{"type": "text", "text": "ok"}]}}})
        t[0] += 1
        ev({"type": "task_complete", "turn_id": "turn-1"})
        with open(path, "w", encoding="utf-8") as f:
            f.write("".join(json.dumps(x, ensure_ascii=False) + "\n" for x in lines))
        return path


def test_새_모양만_있는_세션도_발견하고_커서에는_이름만_남긴다():
    env = _Env()
    env.rollout("s-new", [CELL_CREATE, CELL_GOTO, CELL_ROLE, CELL_FILL, CELL_PLAIN])
    env.rollout("s-standalone", [CELL_STANDALONE])
    env.lib.scan_once()
    records = env.lib.store.load_index()["records"]
    entry = records[record_id_for("codex", "s-new")]
    assert entry["cu_count"] == 5 and entry["acting_count"] >= 4
    assert record_id_for("codex", "s-standalone") not in records
    with open(os.path.join(env.root, "ornel", "computer_use", "cursors.json"), encoding="utf-8") as f:
        cursors = f.read()
    assert '"uiTab"' in cursors
    for secret in ("로그인표식", "검색어표식", "더보기표식", "example.test"):
        assert secret not in cursors, f"커서 파일에 페이지 값이 남았습니다: {secret}"


def test_열면_의미_대상이_IR에_남고_변환에서도_좌표로_낮추지_않는다():
    env = _Env()
    env.rollout("s-open", [CELL_CREATE, CELL_ROLE, CELL_FILL, CELL_REFINED, CELL_PRESS, CELL_PLAIN])
    env.lib.scan_once()
    rid = record_id_for("codex", "s-open")
    env.lib.open_record(rid)
    _entry, _rec, holder = env.lib._holder(rid)
    cu = [e for e in holder["ir"].events if e.get("cu")]
    by_tool = [(e["tool"], e["kind"]) for e in cu]
    assert ("cua.createBrowserTab", "browser.new_page") in by_tool
    role = next(e for e in cu if e.get("element", {}).get("by") == "role")
    assert role["kind"] == "pointer.click" and role["element"]["name"] == "로그인표식"
    fill = next(e for e in cu if e["kind"] == "text.input")
    assert fill["mode"] == "replace_value" and fill["element"] == {"by": "css", "value": "#q"}
    refined = next(e for e in cu if e.get("target_complex"))
    assert "element" not in refined
    assert any(e["kind"] == "browser.press" for e in cu)
    plain = [e for e in cu if e["tool"] == "tab.click"]
    assert plain and plain[0]["page"] is True

    steps = [{"id": "s1", "role": "act", "events": [e for e in cu if e["cls"] != "observation"]}]
    ir02 = bridge.to_conversion_ir(steps, provider="codex", desktop=(1920, 1080))
    rows = {r["event"]: r for r in tc.convert(ir02)["actions"]}
    assert rows[role["native_id"]]["status"] in (tc.AUTO, tc.REVIEW)
    assert rows[role["native_id"]]["chosen"] == "browser_locator"       # 관리형 브라우저 의미 대상(좌표 아님)
    new_page = next(e for e in cu if e["kind"] == "browser.new_page")
    assert rows[new_page["native_id"]]["status"] == tc.REMOVED
    assert rows[plain[0]["native_id"]]["status"] == tc.UNRESOLVED       # 페이지 좌표 - 화면 좌표로 바꾸지 않는다
    press = next(e for e in cu if e["kind"] == "browser.press")
    assert rows[press["native_id"]]["status"] == tc.UNRESOLVED


def test_IR_0_4_공통_칸_데스크톱·브라우저·스크립트():
    env = _Env()
    env.rollout("s-04", [CELL_SKY, CELL_CREATE, CELL_ROLE, CELL_DOM_JS])
    env.lib.scan_once()
    entry = env.lib.store.load_index()["records"][record_id_for("codex", "s-04")]
    assert entry["cu_kinds"] == {"desktop": 1, "browser": 3}
    holder = env.lib._holder(record_id_for("codex", "s-04"))[2]
    cu = [e for e in holder["ir"].events if e.get("cu")]
    got = [(e["tool"], e["surface"], e["op"]) for e in cu]
    assert got[:2] == [("sky.list_windows", "desktop", "observe"), ("sky.click", "desktop", "act")]
    assert ("cua.createBrowserTab", "browser", "control") in got
    script = next(e for e in cu if e["op"] == "script")
    # evaluate: 0.3처럼 kind는 읽기(4.3은 관찰로 건너뜀)지만, 읽기 전용이라고 가정하지 않는다
    assert script["kind"] == "browser.read" and script["readonly"] is None and script["cls"] == "observation"
    assert all(e["how"] == "parsed_code" and e["timing"] == "item" and e["status"] == "ok" for e in cu)
    assert all(e["dur_ms"] == 900 for e in cu)                  # 셀 안 원소는 셀(항목) 시각을 같이 쓴다
    steps = [s for t in holder["analysis"]["tasks"] for s in t["steps"]]
    assert any(s["type"] == "tool" and any(e["op"] == "script" for e in s["events"]) for s in steps)
    assert not any(s["type"] == "access" for s in steps)        # 새 탭 만들기를 '권한 요청'이라 부르지 않는다
