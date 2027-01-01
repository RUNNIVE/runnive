# SPDX-FileCopyrightText: 2026 ORNel
# SPDX-License-Identifier: GPL-3.0-only
"""3차 점검의 신뢰 경계 고치기.

  - 그림을 읽는 모든 곳(조건 images, 화면 인식 클릭 image)이 그림 폴더 밖·\\\\서버 경로를 거절한다(존재 확인도 하기 전에).
  - 웹 '스크립트 실행'의 `${변수}`는 그 자리에 맞는 JS 글자로 들어간다(코드가 되지 않는다).
  - 이 PC 이름이 아닌 Host로 온 요청은 거절한다(DNS 리바인딩).
  - 알림 설정 조회는 웹훅 주소·봇 토큰을 돌려주지 않고, 비워 두고 저장하면 저장된 값을 그대로 둔다.
"""
import json
import os

import pytest

import script_format
from macro_core import MacroEngine
from tests.test_undo_per_tab_http import _server


@pytest.mark.parametrize("name", ["../밖.png", "..\\밖.png", "C:/Windows/win.ini", "\\\\attacker\\share\\a.png",
                                  "//attacker/share/a.png"])
def test_찾아_클릭도_그림_폴더_밖은_읽지_않는다(tmp_path, monkeypatch, name):
    assets = tmp_path / "assets"
    assets.mkdir()
    (tmp_path / "밖.png").write_bytes(b"x")
    real_exists = os.path.exists

    def exists(path):
        assert not str(path).startswith(("\\\\", "//")), "서버 경로는 존재 확인도 하면 안 된다"
        return real_exists(path)
    monkeypatch.setattr(script_format.os.path, "exists", exists)
    for line in (f'condition "c" image threshold=0.8 images ["{name}"]',
                 f'cycle "c":\n    find_click "x" image ["{name}"]'):
        with pytest.raises(script_format.ScriptParseError, match="이미지 폴더 안"):
            script_format.parse_script(f"version 2\n{line}\n", assets_dir=str(assets))


def test_그림_폴더_안은_그대로_읽는다(tmp_path):
    assets = tmp_path / "assets"
    (assets / "하위").mkdir(parents=True)
    (assets / "하위" / "a.png").write_bytes(b"png")
    data = script_format.parse_script('version 2\ncycle "c":\n    find_click "x" image ["하위/a.png"]\n',
                                      assets_dir=str(assets))
    (action,) = data["actions"].values()
    assert action["images"]


@pytest.mark.parametrize("script, value, expected", [
    ("document.title = '${v}';", "a';fetch('//x');'", "document.title = 'a\\';fetch(\\'//x\\');\\'';"),
    ('x = "${v}";', 'q"; alert(1); "', 'x = "q\\"; alert(1); \\"";'),
    ("x = `${v}`;", "`+${y}+`", "x = `\\`+\\${y}+\\``;"),
    ("x = ${v};", "1;alert(1)", 'x = "1;alert(1)";'),
    ("x = ${v} * 2;", "12.5", "x = 12.5 * 2;"),
    ("s = 'it\\'s ${v}';", "줄\n변경함", "s = 'it\\'s 줄\\n변경함';"),
])
def test_웹_스크립트의_값은_코드가_되지_않는다(script, value, expected):
    eng = MacroEngine()
    eng.variables["v"] = value
    assert eng._expand_js(script) == expected


def _request(srv, method, path, host):
    import asyncio
    scope = {"type": "http", "asgi": {"version": "3.0"}, "http_version": "1.1", "method": method, "path": path,
             "raw_path": path.encode(), "query_string": b"", "headers": [(b"host", host.encode())] if host else [],
             "client": ("127.0.0.1", 50000), "server": ("127.0.0.1", 8000), "scheme": "http", "root_path": ""}
    sent = []

    async def receive():
        return {"type": "http.request", "body": b"", "more_body": False}

    async def send(message):
        sent.append(message)
    asyncio.run(srv.app(scope, receive, send))
    status = next(m["status"] for m in sent if m["type"] == "http.response.start")
    body = b"".join(m.get("body", b"") for m in sent if m["type"] == "http.response.body")
    return status, json.loads(body or b"null")


@pytest.mark.parametrize("host, ok", [("127.0.0.1:8000", True), ("localhost:8010", True), ("[::1]:8000", True),
                                      (None, True), ("evil.example:8000", False), ("127.0.0.1.evil.example", False)])
def test_이_PC_이름이_아닌_Host는_거절한다(host, ok):
    srv = _server()
    status, body = _request(srv, "GET", "/api/engine/save_exists", host)
    if ok:
        assert status != 421
    else:
        assert status == 421 and body["code"] == "forbidden_host"


def test_알림_설정은_비밀을_돌려주지_않고_비우면_그대로_둔다(monkeypatch, tmp_path):
    import backend.server as srv
    from starlette.requests import Request
    monkeypatch.setattr(srv, "NOTIFY_CONFIG_PATH", str(tmp_path / "notify.json"))
    origin = sorted(srv.LOCAL_ORIGINS)[0]               # 받는 곳을 정하는 것은 앱 화면에서만 된다
    req = Request({"type": "http", "method": "POST", "path": "/", "headers": [(b"origin", origin.encode())]})
    url = "https://discord.com/api/webhooks/123/abcdefghijkl"
    srv.set_notify_config(srv.NotifyConfigRequest(
        discord={"enabled": True, "webhook_url": url},
        telegram={"enabled": True, "bot_token": "123456:SECRET-TOKEN", "chat_id": "5"}), req)
    shown = srv.get_notify_config()
    assert shown["discord"]["webhook_url"] == "" and shown["discord"]["webhook_set"] and shown["discord"]["webhook_hint"] == "●●●●ijkl"
    assert shown["telegram"]["bot_token"] == "" and shown["telegram"]["bot_token_hint"] == "●●●●OKEN"
    assert "SECRET" not in json.dumps(shown) and "abcdefgh" not in json.dumps(shown)
    # 화면은 비워 둔 비밀 칸을 보내지 않는다 - 저장된 값이 남는다
    srv.set_notify_config(srv.NotifyConfigRequest(discord={"enabled": True}, telegram={"enabled": True, "chat_id": "5"}), req)
    saved = srv._load_notify_config()
    assert saved["discord"]["webhook_url"] == url and saved["telegram"]["bot_token"] == "123456:SECRET-TOKEN"


def _no_origin():
    from starlette.requests import Request
    return Request({"type": "http", "method": "POST", "path": "/", "headers": []})


@pytest.mark.parametrize("call", ["connect", "permissions", "rotate", "repair"])
def test_AI_연결_만들기와_권한_바꾸기는_앱_화면에서만(call):
    import backend.server as srv
    req = _no_origin()
    res = {
        "connect": lambda: srv.connect_agent("claude_code", req),
        "permissions": lambda: srv.set_agent_connection_permissions(
            "claude_code", srv.AgentConnectionPermissionsRequest(permissions=["read", "capture"]), req),
        "rotate": lambda: srv.rotate_agent_connection_token("claude_code", req),
        "repair": lambda: srv.repair_agent_connections(req),
    }[call]()
    assert getattr(res, "status_code", 200) == 403


@pytest.mark.parametrize("name", ["pick_window", "api_capture_screen_region", "api_capture_search_region"])
def test_하는_일이_있는_조회는_앱_화면_표식이_있어야_한다(name):
    import backend.server as srv
    from starlette.requests import Request
    bare = Request({"type": "http", "method": "GET", "path": "/", "headers": []})
    res = getattr(srv, name)(request=bare)
    assert getattr(res, "status_code", 200) == 403


@pytest.mark.parametrize("script, expected", [
    ("// don't\nx = ${v};", "// don't\nx = \"1;alert(1)*/\";"),
    ("/* it's */ x = ${v};", "/* it's */ x = \"1;alert(1)*/\";"),
    ("/* ${v} */ x = 1;", "/* 1;alert(1)* / */ x = 1;"),
    ("s.replace(/'/g, ''); x = ${v};", "s.replace(/'/g, ''); x = \"1;alert(1)*/\";"),
    ("a = 4 / 2; b = '${v}' / 3;", "a = 4 / 2; b = '1;alert(1)*/' / 3;"),
])
def test_주석과_정규식_속_따옴표에_속지_않는다(script, expected):
    eng = MacroEngine()
    eng.variables["v"] = "1;alert(1)*/"
    assert eng._expand_js(script) == expected


def test_주석에_넣은_값이_줄을_바꿔_빠져나오지_않는다():
    eng = MacroEngine()
    eng.variables["v"] = "a\nalert(1)"
    assert eng._expand_js("// ${v}\nx = 1;") == "// a alert(1)\nx = 1;"
