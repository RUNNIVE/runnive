# SPDX-FileCopyrightText: 2026 ORNel
# SPDX-License-Identifier: GPL-3.0-only
"""2026-12-31 디버깅 - 화면에서 누른 것이 맞는 것을 바꾸는가. 실제 화면 파일과 서버의 실제 길(ASGI)을 창 없는 Edge로 잇는다.

- 스크립트·블록 편집 탭의 실행 취소는 편집란 밖에서 눌러도 그 편집기의 내용을 되돌리고 매크로 기록은 건드리지 않는다.
- 블록 모드는 열었다 닫기만 하면 매크로·수정됨 표시·실행 취소 기록을 바꾸지 않는다.
- AI Computer Use의 작업 내역에서 누른 다시 실행이 안 보이는 매크로를 바꾸지 않는다.
- 떠 있는 알림은 아래 버튼을 막지 않고, 앞서 선택해 둔 글자는 버튼 누름을 막지 않는다.
"""
import json
import mimetypes
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import pytest

from tests.test_undo_per_tab_http import _call, _post, _server

ROOT = Path(__file__).resolve().parents[1]
SITE = "http://runnive.test"
# 서버까지 잇는 길 - 매크로를 읽고 고치는 것만. 나머지(연결·기록 찾기 등)는 빈 답을 준다.
REAL_API = ("/api/state", "/api/engine/undo", "/api/engine/redo", "/api/action/", "/api/cycle/", "/api/condition/",
            "/api/settings/global", "/api/script/", "/api/settings/app")


@pytest.fixture(scope="module")
def browser():
    sync = pytest.importorskip("playwright.sync_api")
    with sync.sync_playwright() as playwright:
        edge = Path("C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe")
        bundled = Path(playwright.chromium.executable_path)
        executable = edge if edge.is_file() else bundled
        if not executable.is_file():
            pytest.skip("Headless Edge or Playwright Chromium is required.")
        browser = playwright.chromium.launch(executable_path=str(executable), timeout=20_000)
        try:
            yield browser
        finally:
            browser.close()


class App:
    """화면 하나와 서버 하나. 소켓은 없으므로 서버가 바꾼 뒤에는 sync()로 상태를 다시 읽는다."""

    def __init__(self, browser, size=(1280, 860), lang=""):
        self.server = _server()
        self.pool = ThreadPoolExecutor(1)       # asyncio.run은 Playwright가 도는 스레드에서 부를 수 없다
        self.page = browser.new_page(viewport={"width": size[0], "height": size[1]})
        self.page.set_default_timeout(10_000)
        self.lang = lang
        self.posts = []
        self.page.add_init_script("window.WebSocket = class { constructor() {} send() {} close() {} };")
        self.page.route("**/*", self._answer)
        self.page.goto(SITE + "/", wait_until="load", timeout=30_000)
        self.page.wait_for_function("window.api && window.OrnelBlocks")
        self.sync()                             # 첫 상태는 원래 소켓으로 온다
        self.page.wait_for_function("window.api.appState?.cycles")
        self.page.wait_for_timeout(300)

    def _answer(self, route):
        request = route.request
        path = request.url.split(SITE, 1)[-1].split("?")[0] if request.url.startswith(SITE) else ""
        if path == "/":
            html = (ROOT / "frontend/index.html").read_text(encoding="utf-8")
            return route.fulfill(body=html.replace("<html", f'<html data-lang="{self.lang}"', 1) if self.lang else html,
                                 content_type="text/html; charset=utf-8")
        if path.startswith("/static/"):
            file = ROOT / "frontend" / path[len("/static/"):]
            if file.is_file():
                return route.fulfill(body=file.read_bytes(), content_type=mimetypes.guess_type(file.name)[0] or "text/plain")
        if path.startswith("/api/") and not path.startswith(REAL_API):
            return route.fulfill(body="{}", content_type="application/json")
        if path.startswith("/api/"):
            body = json.loads(request.post_data) if request.post_data else None
            self.posts += [path] if request.method == "POST" else []
            status, data = self.pool.submit(
                _call, self.server, request.method, path, body, request.headers.get("x-ornel-tab")).result(30)
            return route.fulfill(status=status, body=json.dumps(data), content_type="application/json")
        return route.abort()

    def sync(self):
        self.page.evaluate("api.getAppState()")

    def tab(self, name):
        self.page.evaluate("name => document.querySelector(`.nav-item[data-tab=${name}]`).click()", name)
        self.page.wait_for_timeout(100)

    def mode(self, name):
        self.page.evaluate("name => api.setUiMode(name)", name)
        self.page.wait_for_timeout(1500)            # 블록 저장은 0.6초 뒤에 돈다

    def keys(self, text):
        for key in text:
            self.pool.submit(_post, self.server, "/api/action/create_key", {"cycle_index": 0, "text": key}, "home").result(30)
        self.sync()

    def macro(self):
        engine, history = self.server.engine, self.server.undo_history
        return json.loads(json.dumps([engine.actions, engine.action_order, engine.cycles, engine.global_sequence,
                                      {k: (v["undo_count"], v["redo_count"]) for k, v in history.summary().items()}]))

    def toasts(self):
        return self.page.locator(".toast.show").all_inner_texts()

    def close(self):
        self.page.close()
        self.pool.shutdown()


@pytest.fixture
def app(browser, request):
    app = App(browser, **getattr(request, "param", {}))
    try:
        yield app
    finally:
        app.close()


def test_블록_모드는_열었다_닫기만_하면_아무것도_바꾸지_않는다(app):
    app.keys("ab")
    steps = app.server.engine.cycles[0]["actions"]
    steps[0].update(loop_mode="count", loop_count=1)        # '한 번'의 다른 적는 법 - 열기만 해서는 바뀌지 않는다
    steps[1].update(loop_mode="once")
    for path, body in (("condition/add", {"cond_type": "variable", "var_name": "v", "var_operator": ">", "var_value": 1}),
                       ("cycle/trigger/add", {"cycle_index": 0, "condition_index": 0})):
        app.pool.submit(_post, app.server, "/api/" + path, body, "home").result(30)
    app.server.engine.cycles[0]["actions"][-1].update(remote_alert_on_trigger=True)      # 블록에 칸이 없는 설정
    app.server.engine.global_sequence = [{"type": "cycle", "cycle_index": 0, "interval": 0.0, "loop_mode": "once",
                                          "loop_count": 1, "loop_duration": 60.0, "after_loop_wait": 2.0}]
    app.sync()
    before = app.macro()
    app.mode("block")
    canvas = app.page.evaluate("[OrnelBlocks.getWorkspace().getAllBlocks().length, OrnelBlocks.getWorkspace().getUndoStack().length]")
    assert canvas[0] >= 5 and canvas[1] == 0, "그린 블록이 작업 공간의 실행 취소 기록에 들어갔다"
    app.mode("advanced")
    assert app.macro() == before
    assert not [path for path in app.posts if path.startswith(("/api/action/", "/api/cycle/", "/api/condition/", "/api/settings/global"))]


def test_블록_모드의_실행_취소는_작업_공간_밖에서_눌러도_블록을_되돌린다(app):
    app.keys("ab")
    app.mode("block")
    before = app.macro()
    count = "OrnelBlocks.getWorkspace().getBlocksByType('automouse_key').length"
    app.page.evaluate("Blockly.getFocusManager().focusNode(OrnelBlocks.getWorkspace().getBlocksByType('automouse_key')[1])")
    app.page.keyboard.press("Delete")
    app.page.evaluate("document.activeElement.blur()")
    app.page.wait_for_timeout(1500)
    assert len(app.macro()[2][0]["actions"]) == 1
    assert app.page.evaluate(count) == 1
    app.page.keyboard.press("Control+z")
    app.page.wait_for_timeout(100)
    assert app.page.evaluate(count) == 2
    app.page.keyboard.press("Control+y")
    app.page.wait_for_timeout(100)
    assert app.page.evaluate(count) == 1
    app.page.evaluate("api.undo()")                          # Ctrl+K 목록도 이 함수를 부른다
    app.page.wait_for_timeout(1500)
    assert app.page.evaluate(count) == 2
    after = app.macro()
    assert [step["action_id"] for step in after[2][0]["actions"]] == [step["action_id"] for step in before[2][0]["actions"]]
    assert after[1] == before[1], "되살린 블록이 액션을 새로 만들었다"
    app.page.evaluate("OrnelBlocks.getWorkspace().clearUndo()")
    app.page.keyboard.press("Control+z")
    assert "되돌릴 것이 없습니다." in app.toasts()


def test_스크립트_편집의_실행_취소는_편집란_밖에서_눌러도_쓴_글을_되돌린다(app):
    app.keys("ab")
    app.mode("script")
    before, editor = app.macro(), app.page.locator("#script-editor")
    base = editor.input_value()
    editor.click()
    app.page.keyboard.press("Control+End")
    app.page.keyboard.insert_text("#")
    app.page.keyboard.press("Tab")
    app.page.keyboard.insert_text("memo")
    assert editor.input_value() == base + "#\tmemo"
    for _ in range(3):
        app.page.keyboard.press("Control+z")
    assert editor.input_value() == base, "Tab 앞에 쓴 글을 되돌리지 못한다"
    app.page.keyboard.insert_text("# memo")
    app.page.locator("#script-tab .panel-title").first.click()
    app.page.keyboard.press("Control+z")
    assert editor.input_value() == base
    app.page.locator("#script-tab .panel-title").first.click()
    app.page.keyboard.press("Control+y")
    assert editor.input_value() == base + "# memo"
    app.page.evaluate("document.activeElement.blur(); api.openCommandPalette()")
    app.page.locator("#command-palette-input").fill("실행 취소")
    app.page.keyboard.press("Enter")
    assert editor.input_value() == base
    assert app.macro() == before and not app.page.evaluate("api.scriptConflict")


def test_실행_취소_버튼은_지금_탭을_기준으로_보인다(app):
    app.keys("a")
    hidden = "document.getElementById('topbar-undo').hidden"
    app.mode("script")
    assert app.page.evaluate(hidden)
    app.tab("cu")
    assert not app.page.evaluate(hidden) and app.page.evaluate("!document.getElementById('topbar-undo').disabled")
    app.tab("home")
    before = app.macro()
    app.page.evaluate("api.undo()")
    app.page.wait_for_timeout(300)
    assert app.macro() != before, "스크립트 모드에서도 홈에서는 매크로를 되돌린다"


def test_작업_내역의_다시_실행은_매크로를_바꾸지_않는다(app):
    app.keys("ab")
    app.page.evaluate("api.undo()")                          # 매크로 쪽에 다시 실행할 것이 있다
    app.page.wait_for_timeout(300)
    app.sync()
    app.tab("cu")
    before = app.macro()
    app.page.evaluate("""() => { api._cuSelected = 'r'; api._cuAnalysis = { record_id: 'r', edit_count: 1 };
        api.cuEdit = async (op, undo) => { if (undo) api._cuAnalysis.edit_count -= 1; };
        api.renderUndoButtons(); }""")
    buttons = "['undo', 'redo'].map(id => !document.getElementById('topbar-' + id).disabled)"
    assert app.page.evaluate(buttons) == [True, False]
    for key, count in (("Control+z", 0), ("Control+y", 0), ("Control+z", 0)):
        app.page.keyboard.press(key)
        app.page.wait_for_timeout(200)
        assert app.page.evaluate("api._cuAnalysis.edit_count") == count
        assert app.macro() == before, key
    app.page.evaluate("api._cuDone = {}; api.undo()")        # 매크로에 추가한 직후에는 그 추가를 되돌린다
    app.page.wait_for_timeout(300)
    assert app.macro() != before


def test_체크_상자를_누른_뒤에도_Ctrl_Z가_듣는다(app):
    app.keys("a")
    before = app.macro()
    app.page.evaluate("document.querySelector('#home-tab input[type=checkbox]:not([disabled])').focus()")
    assert app.page.evaluate("document.activeElement.type") == "checkbox"
    app.page.keyboard.press("Control+z")
    app.page.wait_for_timeout(300)
    assert app.macro() != before
    typing = app.page.evaluate("""() => ['text', 'number', 'date', 'password', 'checkbox', 'radio', 'range'].map(type => {
        const el = document.createElement('input'); el.type = type; return _typesText(el); })""")
    assert typing == [True, True, True, True, False, False, False]


@pytest.mark.parametrize("app", [{"size": (900, 640)}], indirect=True)
def test_버튼_없는_알림은_아래_버튼을_막지_않는다(app):
    app.page.evaluate("""() => { for (let i = 0; i < 12; i++) api.showToast('알림 ' + i);
        api.showToast('버튼 있는 알림', { actionLabel: '실행 취소', onAction() { window.acted = true; } }); }""")
    app.page.wait_for_timeout(500)
    tops = app.page.evaluate("""() => [...document.querySelectorAll('.toast.show')].map(t => { const b = t.getBoundingClientRect();
        const hit = document.elementFromPoint(b.x + 5, b.y + b.height / 2); return !!(hit && t.contains(hit)); })""")
    assert not any(tops[:-1]) and tops[-1]
    app.page.locator(".toast-action").click()
    assert app.page.evaluate("window.acted")


def test_앞서_선택한_글자가_아이콘_누름을_막지_않는다(app):
    mouse, page = app.page.mouse, app.page

    def drag(box, start, end):
        y = box["y"] + box["height"] / 2
        mouse.move(box["x"] + start, y)
        mouse.down()
        mouse.move(box["x"] + end, y, steps=4)
        mouse.up()

    opened = "document.getElementById('notice-modal').style.display === 'flex'"
    icon, label = page.locator("#topbar-notices .ui-icon").bounding_box(), page.locator("#topbar-notices .topbar-settings-label").bounding_box()
    page.locator("#home-tab .panel-title:visible").first.click(click_count=3)
    drag(icon, 4, 11)
    assert page.evaluate("getSelection().toString().trim()"), "아이콘은 앞서 선택한 글자를 풀지 않는다"
    assert page.evaluate(opened)
    page.evaluate("NoticeBox.close()")
    drag(label, 2, label["width"] - 2)                       # 이번에 버튼의 글자를 선택했으면 눌리지 않는다
    assert page.evaluate("getSelection().toString().trim()") and not page.evaluate(opened)


def test_리허설_질문은_정지하면_닫히고_리허설은_예약_ON이_아니다(app):
    result = app.page.evaluate("""() => {
        const s = api.appState, modal = document.getElementById('dryrun-question-modal'), out = [];
        s.is_running = s.is_dry_run = true; api.renderRunStatus(); api.handleDryRunEvent({ kind: 'question', message: '?' });
        out.push(modal.style.display, api._scheduleStatusText(s));
        s.is_running = s.is_dry_run = false; api.renderRunStatus();
        out.push(modal.style.display, api._scheduleStatusText(s));
        s.is_running = true; api.renderRunStatus();
        out.push(api._scheduleStatusText(s), document.getElementById('run-status-text').textContent);
        return out; }""")
    assert result[0] == "flex" and result[1].startswith("⏰ OFF — 리허설 중")
    assert result[2] == "none" and result[3].startswith("⏰ OFF — ▶")
    assert result[4].startswith("⏰ ON") and result[5] == "실행 중", "앞 리허설의 표시가 다음 실제 실행에 남았다"



def test_사이클_관리의_글자가_쌓이거나_잘리지_않는다(app):
    app.keys("a")
    app.server.engine.actions[app.server.engine.action_order[0]]["name"] = "월말 정산 보고서를 저장하고 메일로 보내기 전에 확인"
    app.pool.submit(_post, app.server, "/api/cycle/add", {}, "cycle").result(30)
    app.sync()
    app.tab("cycle")
    result = app.page.evaluate("""() => { const meta = document.querySelector('.cnav-row.is-unplaced .cnav-meta');
        const range = document.createRange(); range.selectNodeContents(meta);
        const lines = new Set([...range.getClientRects()].map(r => Math.round(r.top))).size;
        const name = document.querySelector('#cycle-action-list .action-type');
        return [lines, name.scrollWidth <= name.clientWidth + 1, name.textContent.includes('확인')]; }""")
    assert result == [1, True, True]


@pytest.mark.parametrize("app", [{"lang": "en"}], indirect=True)
def test_영어_화면에서_굵은_글씨_뒤_낱말이_붙지_않는다(app):
    assert "press F8 to stop recording." in " ".join(app.page.locator(".home-record-text").inner_text().split())
    joined = app.page.evaluate(r"""() => { const out = [], walk = document.createTreeWalker(document.body, NodeFilter.SHOW_TEXT);
        for (let node; (node = walk.nextNode());) { const before = node.previousSibling;
            if (before && /^(B|STRONG|EM|I|CODE|A|SPAN)$/.test(before.tagName) && !node.parentElement.closest('.modal-overlay#help-tab, script, style')
                && /[A-Za-z0-9)%]$/.test(before.textContent) && /^[A-Za-z0-9(]/.test(node.nodeValue)) out.push(before.textContent + '|' + node.nodeValue); }
        return out; }""")
    assert joined == []


# ── 2027-01-01 재검토 ─────────────────────────────────────────────

SET_WAIT = """value => { const b = OrnelBlocks.getWorkspace().getBlocksByType('automouse_wait')[0]; b.setFieldValue(value, 'SECONDS'); }"""


def test_블록에서_고치고_바로_저장해도_고친_값이_저장된다(app):
    """블록은 0.6초 뒤에 보내는데 저장은 기다리지 않아, '저장 완료'인데 파일에는 옛 값이 남았다."""
    app.keys("a")
    app.mode("block")
    seen = []
    real = app._answer

    def answer(route):
        if route.request.url.endswith(("/api/engine/save", "/api/engine/start")):
            seen.append(app.server.engine.cycles[0]["actions"][0]["interval"])
        return real(route)
    app.page.unroute("**/*")
    app.page.route("**/*", answer)
    for path, value in (("engine/save", 9), ("engine/start", 7)):
        app.page.evaluate(SET_WAIT, value)
        app.page.wait_for_timeout(50)
        app.page.evaluate("path => api.post(path, {})", path)
    assert seen == [9, 7]


def test_하나뿐인_사이클_블록을_지웠다_되살려도_하나다(app):
    app.keys("a")
    app.mode("block")
    app.page.evaluate("OrnelBlocks.getWorkspace().getBlocksByType('automouse_cycle_start')[0].dispose(false)")
    app.page.wait_for_timeout(1500)
    app.page.evaluate("OrnelBlocks.undo(false)")
    app.page.wait_for_timeout(1500)
    assert len(app.server.engine.cycles) == 1
    assert app.page.evaluate("OrnelBlocks.getWorkspace().getBlocksByType('automouse_cycle_start').length") == 1


def test_원본을_다시_불러온_스크립트에_버린_글이_되살아나지_않는다(app):
    app.keys("a")
    app.mode("script")
    box = app.page.locator("#script-editor")
    original = box.input_value()
    box.press("Control+End")
    app.page.keyboard.type("# memo")
    app.page.keyboard.press("Control+z")
    app.page.keyboard.press("Control+y")
    assert box.input_value().endswith("# memo"), "직접 쓴 글의 취소·다시 실행은 그대로 된다"
    assert app.page.evaluate("api.exportScript()") and box.input_value() == original
    for key in ("Control+z", "Control+y", "Control+y"):
        app.page.keyboard.press(key)
        app.page.evaluate("key => api[key === 'Control+z' ? 'undo' : 'redo']()", key)
    assert box.input_value() == original


def test_확인_창_뒤의_스크립트는_되돌려지지_않는다(app):
    app.keys("a")
    app.mode("script")
    box = app.page.locator("#script-editor")
    box.press("Control+End")
    app.page.keyboard.type("# memo")
    written = box.input_value()
    app.page.evaluate("void api.confirmDialog('확인', {})")
    app.page.wait_for_timeout(200)
    app.page.keyboard.press("Control+z")
    assert box.input_value() == written
