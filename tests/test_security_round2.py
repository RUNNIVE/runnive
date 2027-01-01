# SPDX-FileCopyrightText: 2026 ORNel
# SPDX-License-Identifier: GPL-3.0-only
"""2026-12-01 보안 검토(Gemini 지적 대조) - 높은 5건.

1. 화면 코드 조립: onclick 안의 글자 인자는 jsq()로(작은따옴표 안 esc는 &#39;가 '로 풀려 빠져나갔다), 불러온 매크로의
   액션 이름표·변수 이름에 화면 코드를 깨는 글자가 있으면 열지 않는다, 서버 목록 id는 정해진 글자만.
2. 명령줄 열쇠(agent_token): 화면 보기는 처음에 묻고, 🛑 전부 끊기는 이 열쇠도 잠근다.
3. 매크로의 웹 주소 이동은 http·https·about:blank만(file:// 로 PC 파일 읽기).
4. 셸·스크립트 판정은 이름 끝의 마침표로 피할 수 없다.
5. RUNNIVE 브라우저 창: file:// 이동은 사람이 '파일 열기'로 고른 주소만.
"""
import asyncio
import json
import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

import pytest


# ---------------------------------------------------------------- 1
def _frontend(name):
    with open(os.path.join(ROOT, "frontend", name), encoding="utf-8") as handle:
        return handle.read()


@pytest.mark.parametrize("name", ["main.js", "app_browser.js", "onelist.js", "flowchart.js", "blocks.js"])
def test_onclick_안에_따옴표로_감싼_값을_넣지_않는다(name):
    """onclick="f('${…}')"는 값에 ' \\ 가 있으면 빠져나간다(esc를 써도 &#39;가 '로 풀린다). jsq(값)를 쓴다."""
    bad = [i + 1 for i, line in enumerate(_frontend(name).splitlines())
           if "onclick=" in line and re.search(r"onclick=\"[^\"]*'\$\{", line)]
    assert not bad, f"{name}: onclick 안에 '${{…}}' 모양이 남았습니다(jsq를 사용하세요): {bad[:10]}행"


def test_jsq는_JSON_글자를_HTML용으로_바꾼다():
    js = _frontend("main.js")
    start = js.index("function jsq(value)")
    body = js[start:js.index("\n}", start)]
    assert "JSON.stringify(String(" in body and "&quot;" in body and "&#39;" in body


def test_액션_id를_속성에_그대로_넣지_않는다():
    js = _frontend("main.js")
    assert 'data-aid="${aid}"' not in js and '<option value="${aid}">' not in js


def _macro(actions, variables=None):
    return {"actions": actions, "action_order": list(actions), "cycles": [{"name": "c", "actions": []}],
            "conditions": [], "variables": variables or {}}


@pytest.mark.parametrize("bad", ['x" autofocus onfocus="alert(1)', "a');alert(1);//", "<img>", "a\\b", "a&#39;b"])
def test_화면을_깨는_액션_이름표가_든_매크로는_열지_않는다(bad):
    from macro_core import MacroEngine
    with pytest.raises(ValueError, match="액션 이름표"):
        MacroEngine._validate_loaded_macro_shape(_macro({bad: {"type": "click", "id": bad}}))


def test_보통_이름표와_한글_변수_이름은_연다():
    from macro_core import MacroEngine
    MacroEngine._validate_loaded_macro_shape(
        _macro({"script_action_1": {"type": "click", "id": "script_action_1"}, "act-2.x:y": {"type": "click"}},
               {"주문 번호": "1", "A&B": "2"}))


def test_따옴표가_든_변수_이름은_연다():
    """변수 이름의 따옴표·\\는 정식 지원이다(tests/test_script_v2_writer.py) - 화면은 jsq로 넣는다."""
    from macro_core import MacroEngine
    MacroEngine._validate_loaded_macro_shape(_macro({}, {"x');alert(1);//": "v", 'q"uote': "w"}))


def test_서버_목록은_정해진_글자의_id만_받는다(tmp_path):
    from backend.web_servers import WebServerManager, WebServerError
    path = tmp_path / "web_servers.json"
    path.write_text(json.dumps({"servers": [
        {"id": "good_1", "name": "a", "url": "http://127.0.0.1:3000", "command": ""},
        {"id": "x');alert(1);//", "name": "b", "url": "http://127.0.0.1:3001", "command": ""}]}), encoding="utf-8")
    manager = WebServerManager(str(path))
    assert [s["id"] for s in manager._load()] == ["good_1"]
    with pytest.raises(WebServerError):
        manager.save({"id": "a'b", "name": "c", "url": "http://127.0.0.1:3002"})


# ---------------------------------------------------------------- 2
@pytest.fixture
def server(monkeypatch, tmp_path):
    import backend.server as srv
    settings = {}
    monkeypatch.setattr(srv, "_load_app_settings", lambda **_k: dict(settings))
    monkeypatch.setattr(srv, "_save_app_settings", lambda cfg: settings.update(cfg))
    monkeypatch.setattr(srv, "_CAPTURE_REQUESTS", {})
    monkeypatch.setattr(srv, "_CAPTURE_DENIED", {})
    monkeypatch.setattr(srv, "broadcast_status", lambda *a, **k: None)
    monkeypatch.setattr(srv.app_notifier, "show_approval_notice", lambda *a, **k: None)
    # 전부 끊기는 열쇠 파일을 새로 쓴다 - 시험 폴더로 돌리고, 끝나면 원래 열쇠 값으로 되돌린다.
    monkeypatch.setattr(srv, "AGENT_TOKEN_PATH", str(tmp_path / "agent_token"))
    monkeypatch.setattr(srv, "_AGENT_TOKEN", srv._AGENT_TOKEN)
    srv._test_settings = settings
    return srv


def _agent_call(srv, path):
    from starlette.requests import Request
    request = Request({"type": "http", "method": "POST", "path": path,
                       "headers": [(b"authorization", f"Bearer {srv._AGENT_TOKEN}".encode())]})

    async def call_next(_request):
        from starlette.responses import JSONResponse
        return JSONResponse({"status": "passed"})
    return asyncio.run(srv._protect_agent_api(request, call_next))


def test_명령줄_열쇠도_화면_보기는_처음에_묻는다(server):
    res = _agent_call(server, "/api/agent/authoring/observe")
    assert res.status_code == 403 and json.loads(res.body)["code"] == "capture_permission_requested"
    assert "local" in server._CAPTURE_REQUESTS
    done = server.local_answer_capture_request(
        server.CaptureRequestAnswer(connection="local", approved=True), _desktop_req(server))
    assert done["status"] == "approved" and server._test_settings["local_key_capture"] is True
    assert json.loads(_agent_call(server, "/api/agent/authoring/observe").body)["status"] == "passed"


def _desktop_req(srv):
    from starlette.requests import Request
    origin = sorted(srv.LOCAL_ORIGINS)[0]
    return Request({"type": "http", "method": "POST", "path": "/", "headers": [(b"origin", origin.encode())]})


def test_전부_끊기는_명령줄_열쇠를_잠그고_앱_창에서만_다시_연다(server, monkeypatch):
    monkeypatch.setattr(server.agent_connections, "disconnect_all", lambda: {"disconnected": [], "count": 0})
    monkeypatch.setattr(server, "agent_runtime", None)
    server._test_settings["local_key_capture"] = True
    old_token = server._AGENT_TOKEN
    server.disconnect_all_agent_connections(_desktop_req(server))
    assert server._AGENT_TOKEN != old_token, "전체 연결 해제는 명령줄 연결 키를 새로 만든다"
    with open(server.AGENT_TOKEN_PATH, encoding="utf-8") as handle:
        assert handle.read().strip() == server._AGENT_TOKEN
    assert server._test_settings.get("local_key_locked") is True and server._test_settings["local_key_capture"] is False
    res = _agent_call(server, "/api/agent/workflows")
    assert res.status_code == 403 and json.loads(res.body)["code"] == "local_key_locked"
    from starlette.requests import Request
    ai = Request({"type": "http", "method": "POST", "path": "/", "headers": []})
    assert getattr(server.update_local_key(server.LocalKeyRequest(unlock=True), ai), "status_code", 200) == 403
    assert server.update_local_key(server.LocalKeyRequest(unlock=True), _desktop_req(server))["local_key"]["locked"] is False
    assert json.loads(_agent_call(server, "/api/agent/workflows").body)["status"] == "passed"


def test_설정을_못_읽으면_명령줄_열쇠는_잠긴_쪽으로_본다(server, monkeypatch):
    def broken(**_k):
        raise OSError("읽기 실패")
    monkeypatch.setattr(server, "_load_app_settings", broken)
    assert server._local_key_state() == {"locked": True, "capture": False}


def test_다른_사이트가_앱_화면을_틀에_넣지_못한다():
    import backend.server as srv
    from starlette.requests import Request
    from starlette.responses import JSONResponse

    async def call_next(_request):
        return JSONResponse({"ok": True})
    res = asyncio.run(srv._no_framing(Request({"type": "http", "method": "GET", "path": "/", "headers": []}), call_next))
    assert res.headers["X-Frame-Options"] == "DENY"
    assert "frame-ancestors 'none'" in res.headers["Content-Security-Policy"]


# ---------------------------------------------------------------- 3
@pytest.mark.parametrize("url, ok", [
    ("https://a.com", True), ("naver.com", True), ("localhost:3000/x", True), ("about:blank", True),
    ("file:///C:/Users/x/agent_token", False), ("FILE:///c:/x", False), ("data:text/html,hi", False),
    ("javascript:alert(1)", False), ("edge://settings", False), ("view-source:https://a.com", False)])
def test_매크로_웹_이동은_http_https만(url, ok):
    from macro_core import web_url_refusal
    assert (web_url_refusal(url) is None) is ok


def test_세_방식_모두_주소_검사를_지난다(monkeypatch):
    from macro_core import MacroEngine
    eng = MacroEngine()
    eng.update_status = lambda m: None
    failed = []
    monkeypatch.setattr(eng, "_browser_failed", lambda action, label, op, exc: failed.append(str(exc)))
    for backend in ("cdp", "managed", "app"):
        eng._browser_control({"type": "browser", "op": "goto", "backend": backend, "url": "file:///C:/secret.txt"})
    assert len(failed) == 3 and all("http·https" in why for why in failed)


# ---------------------------------------------------------------- 4
@pytest.mark.parametrize("path", [r"C:\Windows\System32\cmd.exe.", "evil.bat.", "powershell.exe .."])
def test_끝_마침표로_셸_판정을_피하지_못한다(path):
    from backend.launch_safety import launch_script_reason
    assert launch_script_reason({"path": path})


# ---------------------------------------------------------------- 5
def test_RUNNIVE_브라우저_창은_허락한_파일만_연다():
    import backend.app_browser_window as w
    w._ALLOWED_FILE_URIS.clear()
    assert w.navigation_allowed("https://a.com") and w.navigation_allowed("about:blank")
    assert not w.navigation_allowed("file:///C:/Users/x/agent_token")
    assert not w.navigation_allowed("edge://settings") and not w.navigation_allowed("chrome://version")
    w._ALLOWED_FILE_URIS.add("file:///c:/docs/page.html")
    assert w.navigation_allowed("file:///C:/docs/page.html")
    assert not w.navigation_allowed("file:///C:/docs/other.html")
    w._ALLOWED_FILE_URIS.clear()


def test_파일_열기는_허락한_뒤_간다():
    src = open(os.path.join(ROOT, "backend", "server.py"), encoding="utf-8").read()
    assert "app_browser.open_local_file(Path(path).resolve().as_uri())" in src
    assert 'app_browser.navigate("goto", Path(path)' not in src
