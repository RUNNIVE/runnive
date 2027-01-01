# SPDX-FileCopyrightText: 2026 ORNel
# SPDX-License-Identifier: GPL-3.0-only
"""🌐 웹페이지 조작·앱 브라우저에서 찾은 결함(2027-01-02)이 되살아나지 않게.

시험 페이지는 127.0.0.1에 띄우고, 진짜 Edge를 화면 없이(headless) 쓴다 - Edge·Playwright가 없으면 건너뛴다.
"""
import http.server
import json
import os
import threading
import time
import urllib.request

import pytest

from backend import app_browser, managed_browser, web_picker
from backend.managed_browser import ManagedBrowserRunner
from macro_core import MacroEngine

PAGES = {
    "/": """<title>홈</title><ul><li id=li1>사과 1,200원</li></ul><button id=b1>주문 번호 77</button>
<select id=sel aria-label=지역><option value=01>서울</option><option value=02 selected>부산</option></select>
<button>저장</button><button>저장</button><button>둘</button>
<div style="display:none">완료</div><div>완료</div>
<a id=nt href=/two target=_blank rel=noopener>새탭</a>
<button id=del onclick="document.title = confirm('지울까요?') ? '지움' : '취소됨'">삭제</button>
<button id=al onclick="alert('안녕하세요')">알림</button>
<button id=late onclick="setTimeout(() => confirm('늦은 질문'), 300)">늦게</button>
<button id=dis disabled onclick="document.title='눌림'">잠김</button><input id=num type=number aria-label=수량>
<div id=ce contenteditable>옛글</div><input id=ck type=checkbox><input id=ro readonly value=옛값>
<input id=react><p id=seen>없음</p><iframe src=/inner></iframe>
<a id=slow href=/slow.csv>느린파일</a> <a id=a href=/a.csv>파일A</a> <a id=stall href=/stall.csv>멈춘파일</a>
<a id=drip href=/drip.csv>천천히</a>
<script>(() => {   // react-dom inputValueTracking과 같은 방식: 칸의 value를 가로채 마지막 값을 기억한다
  const n = document.getElementById('react'), d = Object.getOwnPropertyDescriptor(HTMLInputElement.prototype, 'value');
  let last = '';
  Object.defineProperty(n, 'value', {configurable: true, get() { return d.get.call(this); },
    set(v) { last = '' + v; d.set.call(this, v); }});
  n.addEventListener('input', () => { const v = d.get.call(n); if (v !== last) { last = v; document.getElementById('seen').textContent = v; } });
})()</script>""",
    "/two": "<title>둘째</title><h1>둘째 제목</h1><button>둘째버튼</button><button>둘</button>",
    "/inner": "<button onclick=\"this.textContent='눌렸음'\">안쪽버튼</button>",
    "/erp": "<title>ERP</title><iframe name=menu src=/menu></iframe><iframe name=main src=/blank></iframe>",
    "/menu": """<a id=m href=/work target=main>작업</a> <a id=t href=/two target=_top>전체</a> <a id=n href=/work target=_blank>새 창</a>
<a id=j href=/two target=_blank onclick="parent.document.title='레이어'; return false">레이어</a>""",
    # 본문의 '로그인'은 1.2초 뒤에 나온다. 광고 iframe에는 같은 이름이 처음부터 있다.
    "/ad": """<title>본문</title><div id=m></div><iframe src=/adframe></iframe><script>setTimeout(() => {
m.innerHTML = '<button onclick="document.title=&quot;본문 누름&quot;">로그인</button>' }, 1200)</script>""",
    "/adframe": "<button onclick=\"parent.document.title='광고 누름'\">로그인</button>",
    "/hidden": "<title>본문</title>" + "".join(f"<iframe src=/adframe style='{style}'></iframe>" for style in (
        "width:0;height:0;border:0", "visibility:hidden", "display:none", "opacity:0", "position:absolute;left:-9999px")),
    "/low": "<title>본문</title><div style='height:3000px'></div><iframe src=/adframe></iframe>",
    "/many": "<title>본문</title><iframe src=/adframe></iframe><iframe src=/adframe></iframe>",
    "/ask": "<title>열림</title><p id=p>본문글</p><script>setTimeout(() => confirm('앱을 설치할까요?'), 0)</script>",
    "/asklate": """<title>열림</title><p id=p>본문글</p><button id=b disabled onclick="document.title='누름'">저장</button>
<script>setTimeout(() => { confirm('알림을 받을까요?'); b.disabled = false }, 500)</script>""",
    "/blank": "빈 화면", "/work": "<h1>작업</h1>",
}


class _Handler(http.server.BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def do_GET(self):
        path = self.path.split("?")[0]
        try:
            if path.endswith(".csv"):
                self.send_response(200)
                self.send_header("Content-Type", "text/csv")
                self.send_header("Content-Disposition", f"attachment; filename={path[1:]}")
                if path == "/stall.csv":
                    self.send_header("Content-Length", "1000")
                self.end_headers()
                if path == "/drip.csv":
                    for _ in range(14):
                        self.wfile.write(b"x" * 300_000)
                        self.wfile.flush()
                        time.sleep(.5)
                    return
                self.wfile.write(b"1,2\n")
                self.wfile.flush()
                time.sleep({"/slow.csv": 2, "/stall.csv": 20}.get(path, 0))
                return
            if path == "/late":
                time.sleep(8)
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.end_headers()
            self.wfile.write(("<!doctype html><meta charset=utf-8>" + PAGES.get(path, "없음")).encode("utf-8"))
        except OSError:
            pass


@pytest.fixture(scope="module")
def base():
    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), _Handler)
    server.daemon_threads = True
    threading.Thread(target=server.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{server.server_port}"
    server.shutdown()


@pytest.fixture()
def web(base, tmp_path, monkeypatch):
    """(엔진, 실행기, 한 단계 실행). 실행기는 시험 폴더의 프로필로 켠 화면 없는 Edge다."""
    runner = ManagedBrowserRunner(profile_dir=str(tmp_path / "edge"), headless=True)
    runner.download_dir = str(tmp_path / "받은 곳")
    try:
        runner._page().goto(base + "/")
    except Exception as exc:
        pytest.skip(f"Edge를 켤 수 없다: {exc}")
    engine = MacroEngine()
    engine.is_running = True
    engine.said = []
    engine.update_status = lambda text: engine.said.append(str(text))
    engine._managed_browser_runner = runner

    def step(op, css=None, text=None, **more):
        engine.last_failure = None
        action = {"type": "browser", "backend": "managed", "name": "단계", "op": op, "timeout": 3, "on_error": "continue", **more}
        if css or text:
            action.update(target_kind="css" if css else "text", target_value=css or text)
        engine._browser_control(action)
        return str((engine.last_failure or {}).get("detail") or "")
    yield engine, runner, step
    engine._condition_stop_event.set()
    try:
        runner.close()
    except Exception:
        pass


def _stop_after(engine, seconds):
    def stop():
        engine._condition_stop_event.set()
        engine.is_running = False
    timer = threading.Timer(seconds, stop)
    timer.start()
    return timer


# ── 2: 사이트의 확인 창 ─────────────────────────────────────────────────
def test_확인_창이_취소되면_성공이라고_하지_않고_알림_창은_기록만_한다(web):
    engine, runner, step = web
    assert "사이트가 확인 창을 표시해 취소했습니다: '지울까요?'" in step("click", css="#del")
    assert runner._page().title() == "취소됨" and engine._managed_browser_runner is runner, "창은 그대로 둔다"
    assert step("click", css="#al") == ""
    assert any("사이트가 알림 창을 표시해 닫았습니다: '안녕하세요'" in said for said in engine.said)


def test_액션이_끝난_뒤_늦게_뜬_확인_창은_다음_액션_전에_알린다(web):
    engine, _runner, step = web
    assert step("click", css="#late") == ""
    time.sleep(1)
    assert step("read", css="#li1", var_name="값") == "", "앞 액션의 창 때문에 이 액션이 실패하지 않는다"
    assert any("앞 액션 뒤에 사이트가 확인 창을 표시해 취소했습니다: '늦은 질문'" in said for said in engine.said)
    assert engine.run_issue_summary()["errors"] == 1


class _Dialog:
    def __init__(self, kind="confirm"):
        self.type, self.message, self.did = kind, "지울까요?", []

    def dismiss(self):
        self.did.append("취소")

    def accept(self):
        self.did.append("확인")


def test_사람이_쓰는_창에서는_확인_창을_닫지_않는다(tmp_path):
    human = ManagedBrowserRunner(profile_dir="x", playwright_factory=lambda: None)
    human.human = True
    asked, leaving = _Dialog(), _Dialog("beforeunload")
    human._on_dialog(asked)
    human._on_dialog(leaving)
    assert asked.did == [] and leaving.did == ["확인"]

    panel = app_browser.AppBrowser(profile_dir=str(tmp_path), windows=object())
    opened = _Dialog()
    panel._leave_dialog = True
    panel._on_dialog(opened)
    assert opened.did == [] and panel._open_dialog is opened
    notes = []
    panel.on_note = lambda text, cancelled=False: notes.append((text, cancelled))
    during = _Dialog()
    panel._last_op = "click"
    with panel._macro_dialogs(None) as runner:
        runner._acting = True
        panel._on_dialog(during)
    assert opened.did == ["취소"] and during.did == ["취소"] and "지울까요?" in runner._asked
    assert notes == [("앞 액션 뒤에 사이트가 확인 창을 표시해 취소했습니다: '지울까요?'", True)]
    panel._pool.shutdown(wait=False)


def test_사이트의_확인_창_문구는_밖으로_나갈_때_가린다():
    from backend.value_mask import mask_shown_values
    for line in ("⚠️ 앞 액션 뒤에 사이트가 확인 창을 표시해 취소했습니다: '홍길동 님을 지울까요?'",
                 "🌐 사이트가 알림 창을 표시해 닫았습니다: '홍길동 님 환영합니다'"):
        masked = mask_shown_values(line)
        assert "홍길동" not in masked and "(텍스트 " in masked and mask_shown_values(masked) == masked


# ── 3: 여러 개·맞지 않는 칸 ───────────────────────────────────────────────
def test_여러_개거나_넣을_수_없는_칸이면_한국어로_알리고_페이지를_지킨다(web):
    engine, runner, step = web
    runner._page().evaluate("document.title = '하던 일'")
    assert "맞는 대상이 여러 개입니다(2개)" in step("click", text="저장")
    assert "숫자만 입력하는 칸" in step("fill", css="#num", value="1,200원")
    assert "텍스트 입력란이 아닙니다" in step("fill", css="#sel", value="서울")
    step("click", css="bad[[")
    assert engine._managed_browser_runner is runner and runner._page().title() == "하던 일"


# ── 5: 읽기 ─────────────────────────────────────────────────────────────
def test_목록_항목과_버튼은_보이는_글을_읽는다(web):
    engine, runner, step = web
    page = runner._page()
    engine._cdp_evaluate = lambda _connection, script: page.evaluate(script)
    for css, want in (("#li1", "사과 1,200원"), ("#b1", "주문 번호 77"), ("#sel", "02"), ("#ro", "옛값")):
        step("read", css=css, var_name="값")
        assert engine.variables["값"] == want
        assert engine._run_browser_op(None, "read", css, "", {}) == (True, want)


# ── 6·7·16: 파일 받기 ────────────────────────────────────────────────────
def test_멈춘_받기는_정지와_시간_제한을_듣는다(web, monkeypatch):
    engine, runner, step = web
    monkeypatch.setattr(ManagedBrowserRunner, "DOWNLOAD_STALL_SECONDS", 2.0, raising=False)
    step("click", css="#stall")
    began = time.monotonic()
    assert "받은 파일이 없습니다" in step("wait_download", timeout=1)
    assert time.monotonic() - began < 8
    step("click", css="#stall")
    monkeypatch.setattr(ManagedBrowserRunner, "DOWNLOAD_STALL_SECONDS", 60.0, raising=False)
    _stop_after(engine, 1)
    began = time.monotonic()
    step("wait_download", timeout=1)
    assert time.monotonic() - began < 5


def test_천천히라도_계속_오는_파일은_취소하지_않는다(web, monkeypatch):
    engine, _runner, step = web
    monkeypatch.setattr(ManagedBrowserRunner, "DOWNLOAD_STALL_SECONDS", 2.5)
    step("click", css="#drip")
    assert step("wait_download", var_name="가", timeout=2.5) == "", engine.said
    assert os.path.getsize(engine.variables["가"]) == 14 * 300_000


def test_두_번째_받기에_첫_파일을_주지_않는다(web):
    engine, _runner, step = web
    step("click", css="#a")
    step("wait_download", var_name="가", timeout=8)
    step("click", css="#slow")
    step("wait_download", var_name="나", timeout=8)
    assert [os.path.basename(engine.variables[n]) for n in "가나"] == ["a.csv", "slow.csv"]
    step("wait_download", var_name="다", timeout=2)
    assert engine.variables["다"] == engine.variables["나"], "웹 액션 없이 대기만 거듭하면 예전처럼 같은 파일"


def test_받기_뒤에_다른_곳을_눌러도_그_파일을_준다(web):
    engine, _runner, step = web
    step("click", css="#a")
    time.sleep(.5)
    step("click", css="#b1")
    step("wait_download", var_name="가", timeout=8)
    assert os.path.basename(engine.variables["가"]) == "a.csv"


def test_폴더를_지켜보는_방식도_이미_준_파일은_다시_주지_않는다(tmp_path):
    engine = MacroEngine()
    engine.is_running = True
    engine.update_status = lambda _text: None
    engine._downloads_folder = lambda: str(tmp_path)
    engine._last_browser_op_at = time.time()
    (tmp_path / "첫째.csv").write_text("1")
    engine._browser_wait_download({"op": "wait_download", "timeout": 5, "var_name": "가"}, "받기", "app")
    engine._last_browser_op_at = time.time()
    threading.Timer(1.5, lambda: (tmp_path / "둘째.csv").write_text("22")).start()
    engine._browser_wait_download({"op": "wait_download", "timeout": 6, "var_name": "나"}, "받기", "app")
    assert [os.path.basename(engine.variables[n]) for n in "가나"] == ["첫째.csv", "둘째.csv"]


def test_파일_주소로_이동하면_받기로_본다(web, base):
    engine, runner, step = web
    assert step("goto", url=base + "/a.csv") == "" and engine._managed_browser_runner is runner
    step("wait_download", var_name="가", timeout=8)
    assert os.path.basename(engine.variables["가"]) == "a.csv"


# ── 9: 정지 ─────────────────────────────────────────────────────────────
@pytest.mark.parametrize("what", ["click", "goto"])
def test_기다리는_중에_정지하면_바로_멈춘다(web, base, what):
    engine, _runner, step = web
    _stop_after(engine, .5)
    began = time.monotonic()
    step("click", css="#dis", timeout=7) if what == "click" else step("goto", url=base + "/late", timeout=7)
    assert time.monotonic() - began < 3


# ── 10·11·12: 어디에서 찾나 ────────────────────────────────────────────────
def test_새_탭과_iframe에서도_찾고_옛_탭으로_돌아올_수_있다(web):
    engine, runner, step = web
    step("exists", text="안쪽버튼", var_name="안쪽")
    assert engine.variables["안쪽"] == 0.0, "있는지 확인은 본문만 본다(광고 iframe의 '닫기'에 1이라고 하지 않게)"
    assert any("페이지에 포함된 다른 페이지(iframe)에 1개 있습니다" in said for said in engine.said)
    assert step("click", text="안쪽버튼") == ""
    assert runner._page().frames[1].inner_text("button") == "눌렸음"
    assert step("click", css="#nt") == ""
    assert step("read", css="h1", var_name="제목") == "" and engine.variables["제목"] == "둘째 제목"
    assert runner._page().title() == "둘째" and any("다른 탭에서 대상을 찾아" in said for said in engine.said)
    assert step("read", css="#li1", var_name="옛탭") == "" and engine.variables["옛탭"] == "사과 1,200원"


def test_지금_탭에_있으면_새_탭을_보지_않는다(web):
    _engine, runner, step = web
    step("click", css="#nt")
    time.sleep(.5)
    assert step("click", text="둘") == "" and runner._page().title() == "홈"


def test_늦게_나오는_본문_버튼_대신_먼저_뜬_곳을_누르지_않는다(web, base):
    _engine, runner, step = web
    step("goto", url=base + "/ad")
    assert step("click", text="로그인") == "" and runner._page().title() == "본문 누름"


def test_숨은_iframe은_빼고_아래쪽_iframe은_찾으며_여러_곳이면_고르지_않는다(web, base):
    _engine, runner, step = web
    step("goto", url=base + "/hidden")
    assert "현재 페이지에 맞는 대상이 없습니다" in step("click", text="로그인", timeout=1)
    step("goto", url=base + "/low")
    assert step("click", text="로그인", timeout=1) == "" and runner._page().title() == "광고 누름"
    step("goto", url=base + "/many")
    assert "다른 곳에 여러 개 있습니다(페이지에 포함된 다른 페이지(iframe)에 2개)" in step("click", text="로그인", timeout=1)
    assert runner._page().title() == "본문"


def test_주소_이동은_팝업이_아니라_처음_탭에서_한다(web, base):
    _engine, runner, step = web
    step("click", css="#nt")
    step("read", css="h1", var_name="제목", timeout=1)
    assert runner._page().title() == "둘째"
    step("goto", url=base + "/low")
    assert runner._page() is runner._context.pages[0] and runner._page().title() == "본문"


def test_페이지가_스스로_띄운_확인_창은_이동과_읽기를_실패로_만들지_않는다(web, base):
    engine, runner, step = web
    assert step("goto", url=base + "/ask") == ""
    assert step("read", css="#p", var_name="값") == "" and engine.variables["값"] == "본문글"
    assert any("사이트가 확인 창을 표시해 취소했습니다: '앱을 설치할까요?'" in said for said in engine.said)
    step("goto", url=base + "/asklate")
    # 누르기를 기다리는 동안 페이지가 띄운 창이다 - 누른 것은 누른 것이다(실패라고 하면 다시 시도로 두 번 누른다).
    assert step("click", css="#b") == "" and runner._page().title() == "누름"
    step("goto", url=base + "/ask")
    time.sleep(.5)
    step("read", css="#p", var_name="값")
    assert engine.run_issue_summary()["errors"] == 0


def test_숨은_복사본이_앞에_있어도_보이는_것을_기다린다(web):
    _engine, _runner, step = web
    assert step("wait_for", text="완료", timeout=2) == ""


def test_고르는_동안_iframe_안은_눌리지_않고_까닭을_알린다(web):
    _engine, runner, _step = web
    page = runner._page()
    box = page.query_selector("iframe").bounding_box()
    seen, turns = [], [0]

    def go_on():
        turns[0] += 1
        if turns[0] == 2:
            page.mouse.move(box["x"] + 30, box["y"] + 20)
            page.mouse.click(box["x"] + 30, box["y"] + 20)
            seen.append(page.inner_text("#__ornel_pick_tip"))
        return turns[0] < 4
    assert web_picker.pick_on_page(page, should_continue=go_on) is None
    assert page.frames[1].inner_text("button") == "안쪽버튼" and "선택할 수 없습니다" in seen[0]
    page.mouse.click(box["x"] + 30, box["y"] + 20)
    assert page.frames[1].inner_text("button") == "눌렸음", "고르기가 끝나면 다시 눌린다"


# ── 13: 디버깅 포트 방식 ─────────────────────────────────────────────────
def test_디버깅_방식은_하지_못한_일을_성공이라고_하지_않는다(web):
    engine, runner, _step = web
    page = runner._page()
    engine._cdp_evaluate = lambda _connection, script: page.evaluate(script)
    for op, css, value in (("click", "#dis", ""), ("fill", "#ce", "새글"), ("fill", "#ck", "1"), ("fill", "#sel", "서울"),
                           ("fill", "#num", "1,200")):
        with pytest.raises(ValueError):
            engine._run_browser_op(None, op, css, value, {})
    assert page.evaluate("document.getElementById('sel').value") == "02", "고른 것이 풀리지 않는다"
    for css, value in (("#sel", "01"), ("#ro", "새값"), ("#num", "12"), ("#react", "홍길동"), ("#num", "")):
        assert engine._run_browser_op(None, "fill", css, value, {}) == (True, None)
        assert page.input_value(css) == value
    assert page.inner_text("#seen") == "홍길동"


# ── 4: 새 창 링크 ────────────────────────────────────────────────────────
@pytest.mark.parametrize("link, want", [("m", ("/erp", "/menu", "/work")), ("t", ("/two",)),
                                        ("j", ("/erp", "/menu", "/blank")), ("n", ("/erp", "/work", "/blank"))])
def test_틀로_나뉜_사이트의_링크는_제자리에_열린다(web, base, link, want):
    _engine, runner, _step = web
    page = runner._page()
    page.add_init_script(app_browser._LINKS_HERE_SCRIPT)
    page.goto(base + "/erp")
    page.frame(name="menu").click("#" + link)
    page.wait_for_timeout(700)
    assert tuple(f.url.replace(base, "") for f in page.frames) == want and len(runner._context.pages) == 1


# ── 1: 로그인해 두기 ───────────────────────────────────────────────────────
def test_로그인_창을_닫으면_매크로를_다시_시작할_수_있다(base, tmp_path, monkeypatch):
    import backend.server as server
    from websockets.sync.client import connect
    start, port = managed_browser._start_playwright, app_browser._free_port()

    def headless():
        driver = start()
        launch = driver.chromium.launch_persistent_context
        driver.chromium.launch_persistent_context = lambda *a, **k: launch(
            *a, **{**k, "headless": True}, args=[f"--remote-debugging-port={port}"])
        return driver
    monkeypatch.setattr(managed_browser, "_start_playwright", headless)
    monkeypatch.setattr(managed_browser, "_profile_dir", lambda: str(tmp_path / "edge"))
    monkeypatch.setattr(server, "_not_desktop_window", lambda _request: None)
    monkeypatch.setattr(server, "broadcast_event", lambda *a, **k: None)
    opened = server.local_managed_browser_login(server.ManagedLoginRequest(url=base + "/two"), None)
    if opened["status"] != "ok":
        pytest.skip(str(opened))
    try:
        assert server._login_browser_active()
        info = json.load(urllib.request.urlopen(f"http://127.0.0.1:{port}/json/version"))
        with connect(info["webSocketDebuggerUrl"]) as browser:
            browser.send('{"id": 1, "method": "Browser.close"}')        # 사람이 Edge 창을 닫았다
            time.sleep(.5)
        deadline = time.monotonic() + 10
        while server._login_browser_active() and time.monotonic() < deadline:
            time.sleep(.2)
        assert not server._login_browser_active()
    finally:
        server._LOGIN_BROWSER["stop"].set()


# ── 8·15·17·18 ─────────────────────────────────────────────────────────
def test_파일_받기_대기는_변수_없이도_글_형식으로_오간다():
    import script_format
    state = {"actions": {"a": {"id": "a", "type": "browser", "op": "wait_download", "backend": "managed", "name": "받기", "timeout": 60}},
             "action_order": ["a"], "cycles": [{"name": "사이클 1", "actions": [{"action_id": "a"}]}],
             "conditions": [], "global_sequence": [{"type": "cycle", "cycle_index": 0}]}
    (back,) = script_format.parse_script(script_format.generate_script(state))["actions"].values()
    assert back["op"] == "wait_download" and not back.get("var_name") and back["timeout"] == 60


def test_주소에_든_보안_키는_잘리기_전에_가린다():
    engine, key = MacroEngine(), "AIzaSyD-9f8K3mQ2xW7vB1nT5pL0rE6uH4jG8c"
    engine._resolved_secrets = {key}
    url = "http://127.0.0.1:59999/" + "a" * 70 + "?serviceKey=" + key
    told = str(engine._plain_browser_error({"backend": "managed"}, Exception(f"Page.goto: net::ERR_CONNECTION_REFUSED at {url}")))
    assert "연결 거부" in told and key[:8] not in told


def test_쓰지_않는_옛_입력값이_다른_동작을_막지_않는다(web, base):
    engine, _runner, step = web
    assert step("goto", url=base + "/two", value="${지운변수}") == ""
    assert engine._cdp_carries_secret({"op": "fill", "selector": "#a", "value": "${비밀:회사}"})
    assert not engine._cdp_carries_secret({"op": "click", "selector": "#a", "value": "${비밀:회사}"})


def test_동작을_바꾸면_그_동작이_쓰지_않는_칸을_지운다():
    import backend.server as server
    server.engine = MacroEngine()
    server.engine.update_status = lambda _text: None
    base = {"backend": "managed", "target_kind": "text", "target_value": "저장"}
    aid = server.create_browser(server.BrowserCreateRequest(cycle_index=0, op="read", var_name="글", **base))["action_id"]
    assert server.edit_action(server.ActionEditRequest(action_id=aid, op="fill", value="가", **base))["status"] == "updated"
    assert "var_name" not in server.engine.actions[aid]
    server.edit_action(server.ActionEditRequest(action_id=aid, op="click", **base))
    assert "value" not in server.engine.actions[aid]


def test_서버_목록은_고치면_옛_오류를_지우고_깨진_파일을_남긴다(tmp_path):
    from backend.web_servers import WebServerManager
    path = tmp_path / "web_servers.json"
    manager = WebServerManager(str(path), url_check=lambda _url: False)
    entry = manager.save({"name": "가", "url": "18978", "command": "exit 3"})
    manager._runs[entry["id"]] = {"proc": None, "state": "error", "error": "꺼졌습니다", "log": []}
    assert manager.save({"id": entry["id"], "name": "가", "url": "18978", "command": "echo"})["error"] == ""
    path.write_text('{"servers": [{"id": "x1", "name": "중요', encoding="utf-8")
    assert manager.list() == [] and "손상" in manager.notice
    manager.save({"name": "새것", "url": "1"})
    (kept,) = tmp_path.glob("*.broken")
    assert "중요" in kept.read_text(encoding="utf-8")
