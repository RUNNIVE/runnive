# SPDX-FileCopyrightText: 2026 ORNel
# SPDX-License-Identifier: GPL-3.0-only
"""앱 창 세션 비밀값 (3차 점검 S1).

127.0.0.1은 같은 PC의 모든 Windows 계정이 같이 쓴다. 다른 계정의 프로그램이 이 주소로 매크로를 시작하거나
상태를 읽지 못하게, 데스크톱 앱이 켤 때마다 만든 비밀값을 앱 창에만 준다. 지키는 것:
  - 켜면 /api/ 요청은 비밀값이 있어야 한다(조회도) - 없거나 틀리면 403
  - AI 연결(/api/agent/*)·신호(/api/signal)·창 보이기(/api/app/show)·화면 파일은 그대로 열려 있다
  - 소켓은 하위 프로토콜로 비밀값을 내야 열린다
  - 앱이 여는 창 주소는 # 뒤에 비밀값을 싣는다(서버로 가지 않는 자리)
  - 켜지 않으면(시험·개발 미리보기) 예전과 같다
  - 파일에 쓰지 않는다
"""
import asyncio
import json
import os

import pytest

from backend import session_secret
from tests.test_undo_per_tab_http import _server


def _call(server, method, path, headers=None, body=None):
    payload = json.dumps(body if body is not None else {}).encode("utf-8")
    raw = [(b"content-type", b"application/json"), (b"host", b"127.0.0.1:8000")]
    raw += [(k.lower().encode(), v.encode()) for k, v in (headers or {}).items()]
    scope = {
        "type": "http", "asgi": {"version": "3.0"}, "http_version": "1.1",
        "method": method, "path": path, "raw_path": path.encode(), "query_string": b"",
        "headers": raw, "client": ("127.0.0.1", 50000), "server": ("127.0.0.1", 8000),
        "scheme": "http", "root_path": "",
    }
    incoming = [{"type": "http.request", "body": payload, "more_body": False}]
    out = []

    async def receive():
        return incoming.pop(0) if incoming else {"type": "http.disconnect"}

    async def send(message):
        out.append(message)

    asyncio.run(server.app(scope, receive, send))
    status = next(m["status"] for m in out if m["type"] == "http.response.start")
    data = b"".join(m.get("body", b"") for m in out if m["type"] == "http.response.body")
    try:
        return status, json.loads(data.decode("utf-8")) if data else None
    except ValueError:
        return status, None


def _ws(server, protocols=None):
    """소켓을 열어 보고 → 'accepted' 또는 'closed'."""
    headers = [(b"host", b"127.0.0.1:8000")]
    if protocols:
        headers.append((b"sec-websocket-protocol", ", ".join(protocols).encode()))
    scope = {"type": "websocket", "asgi": {"version": "3.0"}, "path": "/ws", "raw_path": b"/ws",
             "query_string": b"", "headers": headers, "client": ("127.0.0.1", 50001),
             "server": ("127.0.0.1", 8000), "scheme": "ws", "root_path": "", "subprotocols": list(protocols or [])}
    incoming = [{"type": "websocket.connect"}]
    out = []

    async def receive():
        if incoming:
            return incoming.pop(0)
        await asyncio.sleep(0.05)
        return {"type": "websocket.disconnect", "code": 1000}

    async def send(message):
        out.append(message)

    try:
        asyncio.run(server.app(scope, receive, send))
    except Exception:
        pass
    kinds = [m["type"] for m in out]
    if "websocket.accept" in kinds:
        accept = next(m for m in out if m["type"] == "websocket.accept")
        return "accepted", accept.get("subprotocol")
    return "closed", None


@pytest.fixture
def srv():
    server = _server()
    secret = session_secret.enable()
    server._test_secret = secret
    yield server
    session_secret.disable()


def test_켜면_비밀값_없는_요청은_막힌다(srv):
    for method, path in (("GET", "/api/state"), ("POST", "/api/engine/start"), ("POST", "/api/cycle/add"),
                         ("GET", "/api/settings/credentials")):
        status, data = _call(srv, method, path)
        assert status == 403 and data["code"] == "session_required", (path, status, data)
        status, _ = _call(srv, method, path, {"X-Ornel-Session": "틀린값".encode().hex()})
        assert status == 403, path


def test_비밀값이_맞으면_통과한다(srv):
    status, data = _call(srv, "GET", "/api/state", {"X-Ornel-Session": srv._test_secret})
    assert status == 200, data


def test_따로_지키는_곳과_화면_파일은_열려_있다(srv):
    # AI 연결은 자기 토큰으로 막힌다(세션 비밀값 때문이 아니다)
    status, data = _call(srv, "GET", "/api/agent/health")
    assert (data or {}).get("code") != "session_required", (status, data)
    status, data = _call(srv, "POST", "/api/signal", body={"name": "없는신호", "status": "ok"})
    assert (data or {}).get("code") != "session_required", (status, data)
    status, data = _call(srv, "POST", "/api/app/show")
    assert (data or {}).get("code") != "session_required", (status, data)
    status, _ = _call(srv, "GET", "/static/session.js")
    assert status == 200


def test_소켓은_비밀값을_내야_열린다(srv):
    assert _ws(srv)[0] == "closed"
    assert _ws(srv, ["ornel.v1", "ornel.s.틀림"])[0] == "closed"
    state, chosen = _ws(srv, ["ornel.v1", "ornel.s." + srv._test_secret])
    assert state == "accepted" and chosen == "ornel.v1"


def test_켜지_않으면_예전과_같다():
    server = _server()
    session_secret.disable()
    status, _ = _call(server, "GET", "/api/state")
    assert status == 200
    assert _ws(server)[0] == "accepted"


def test_앱이_여는_창_주소는_샵_뒤에_싣는다(srv):
    from backend import app_notifier, execution_overlay_window
    for url in (app_notifier._notice_url(), execution_overlay_window._overlay_url()):
        assert url.endswith("#s=" + srv._test_secret), url
        assert "?" not in url                         # 서버로 가는 자리(쿼리)에는 싣지 않는다
    session_secret.disable()
    assert not execution_overlay_window._overlay_url().endswith("#s=")


def test_비밀값은_파일에_쓰지_않는다():
    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    source = open(os.path.join(root, "backend", "session_secret.py"), encoding="utf-8").read()
    assert "open(" not in source and ".write" not in source
    main = open(os.path.join(root, "main_app.py"), encoding="utf-8").read()
    assert "session_secret.enable()" in main
    assert main.index("session_secret.enable()") < main.index("target=start_server")


def test_실행_중_편집_막기도_문지기를_먼저_지난다(srv, monkeypatch):
    """'실행 중엔 편집 금지'(409)가 출처·세션 검사보다 먼저 돌아 아무 사이트에나 답하던 것(2026-11-29 보안 점검 4번).
    문지기를 통과하지 못할 요청은 409도, 그 사이트 출처를 허락하는 CORS 머리도 받지 않는다."""
    monkeypatch.setattr(srv, "_structural_edit_is_locked", lambda path: True)
    shown = []
    monkeypatch.setattr(srv, "broadcast_status", lambda message: shown.append(message))
    good = {"X-Ornel-Session": srv._test_secret}

    status, data = _call(srv, "POST", "/api/cycle/add", dict(good, Origin="https://evil.example"))
    assert status == 403 and data["code"] == "forbidden_origin", (status, data)
    status, data = _call(srv, "POST", "/api/cycle/add")
    assert status == 403 and data["code"] == "session_required", (status, data)
    assert shown == [], "문지기에 차단된 요청이 앱 화면에 안내 문구를 표시했다"

    status, data = _call(srv, "POST", "/api/cycle/add", good)
    assert status == 409 and shown, (status, data)
