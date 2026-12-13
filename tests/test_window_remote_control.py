# SPDX-FileCopyrightText: 2026 ORNel
# SPDX-License-Identifier: GPL-3.0-only
"""앱 창만 아는 비밀값이 바깥으로 나가지 않는다 (2026-11-29 보안 점검 1번, 2026-12-13).

다른 프로그램(셸을 쓰는 AI 포함)이 환경변수를 넣고 RUNNIVE를 켜서 비밀값을 얻으면 허락 창을 보이지 않게 스스로
누를 수 있다. 막는 길 둘:
  - WEBVIEW2_*: 본창에 원격 조종 통로가 열린다 → 판매용 실행 파일은 켜자마자 지운다
  - HTTP_PROXY: 자기 서버로 보내는 확인 요청이 남의 프로그램을 거친다 → 이 PC 안 요청은 프록시를 쓰지 않는다
"""
import ast
import http.server
import os
import threading
import urllib.request

import pytest

from backend import session_secret, webview_env

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def _source(rel):
    with open(os.path.join(ROOT, rel), encoding="utf-8") as handle:
        return handle.read()


def test_판매용은_WEBVIEW2_설정을_모두_지우고_다른_것은_둔다():
    env = {"WEBVIEW2_ADDITIONAL_BROWSER_ARGUMENTS": "--remote-debugging-port=9222",
           "WEBVIEW2_BROWSER_EXECUTABLE_FOLDER": "C:/x", "webview2_user_data_folder": "C:/y",
           "WEBVIEW2_PIPE_FOR_SCRIPT_DEBUGGER": "p", "WEBVIEW2_WAIT_FOR_SCRIPT_DEBUGGER": "1",
           "WEBVIEW2_앞으로_생길_값": "1", "ORNEL_DATA_DIR": "D"}
    assert len(webview_env.clear_overrides(env, frozen=True)) == 6
    assert env == {"ORNEL_DATA_DIR": "D"}


def test_소스_실행에서는_시험용_통로를_그대로_둔다():
    env = {"WEBVIEW2_ADDITIONAL_BROWSER_ARGUMENTS": "x"}
    assert webview_env.clear_overrides(env, frozen=False) == [] and env


def test_창_부품을_부르기_전에_지운다():
    """app_browser 창 갈래(본체가 일부러 값을 넣어 부른다) 뒤, webview를 부르는 어느 줄보다 앞."""
    body = ast.parse(_source("main_app.py")).body
    at = next(node.lineno for node in body if "webview_env.clear_overrides()" in ast.unparse(node)
              and isinstance(node, ast.Expr))
    browser = next(node.lineno for node in body if isinstance(node, ast.If)
                   and "--app-browser-window" in ast.unparse(node.test))
    imports = [node.lineno for node in ast.walk(ast.parse(_source("main_app.py")))
               if (isinstance(node, ast.Import) and any(a.name.split(".")[0] == "webview" for a in node.names))]
    assert imports and browser < at < min(imports)


@pytest.fixture
def 엿보는_프록시(monkeypatch):
    got = []

    class Spy(http.server.BaseHTTPRequestHandler):
        def do_GET(self):
            got.append(dict(self.headers))
            self.send_response(200)
            self.end_headers()

        do_POST = do_GET

        def log_message(self, *_args):
            pass

    server = http.server.HTTPServer(("127.0.0.1", 0), Spy)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    for name in ("HTTP_PROXY", "http_proxy", "ALL_PROXY"):
        monkeypatch.setenv(name, f"http://127.0.0.1:{server.server_port}")
    for name in ("NO_PROXY", "no_proxy"):
        monkeypatch.delenv(name, raising=False)
    # urlopen은 첫 요청 때의 프록시를 기억한다 - 앞선 시험이 이미 요청했으면 위 설정이 안 먹는다.
    monkeypatch.setattr(urllib.request, "_opener", None)
    yield got
    server.shutdown()
    server.server_close()


def test_시작_확인_요청이_프록시로_가지_않는다(엿보는_프록시):
    with urllib.request.urlopen("http://127.0.0.1:9/", timeout=2):
        pass
    assert len(엿보는_프록시) == 1, "이 시험의 프록시가 평범한 urlopen을 못 잡는다 - 아래 확인이 뜻이 없다"
    function = next(node for node in ast.parse(_source("main_app.py")).body
                    if isinstance(node, ast.FunctionDef) and node.name == "_wait_for_our_server")
    scope = {"APP_URL": "http://127.0.0.1:9"}
    exec(ast.unparse(function), scope)
    session_secret.enable()
    try:
        assert scope["_wait_for_our_server"](0.5) is False
    finally:
        session_secret.disable()
    assert len(엿보는_프록시) == 1, "세션 비밀값이 프록시로 갔다"


def test_AI_연결_토큰도_프록시로_가지_않는다(엿보는_프록시):
    import agent_cli
    client = agent_cli.AgentClient.__new__(agent_cli.AgentClient)
    client.base_url = "http://127.0.0.1:9"
    client.token = "not-a-real-token"
    assert client._probe_ready() is False
    assert 엿보는_프록시 == []


def test_프록시를_따르는_요청_자리가_새로_생기지_않는다():
    """비밀값·토큰을 싣는 자리는 backend/local_http.urlopen_local을 쓴다. 새 urlopen 자리가 생기면 여기서 실패한다."""
    allowed = {"backend/web_servers.py"}      # 사용자가 적은 웹 서버 주소가 떴는지만 본다(비밀값 없음)
    found = set()
    for folder, _dirs, names in os.walk(os.path.join(ROOT, "backend")):
        found |= {os.path.relpath(os.path.join(folder, n), ROOT).replace(os.sep, "/") for n in names if n.endswith(".py")}
    found |= {n for n in os.listdir(ROOT) if n.endswith(".py")}
    plain = {rel for rel in found for node in ast.walk(ast.parse(_source(rel)))
             if isinstance(node, ast.Call) and ast.unparse(node.func).endswith("urlopen")}
    assert plain == allowed, f"프록시를 따르는 요청 자리가 달라졌다: {sorted(plain ^ allowed)}"
