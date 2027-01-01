# SPDX-FileCopyrightText: 2026 ORNel
# SPDX-License-Identifier: GPL-3.0-only
"""🌐 브라우저 패널의 서버 목록 (backend/web_servers.py).

실제로 작은 웹 서버(python -m http.server)를 켜고 끈다:
  - ▶: 명령을 실행하고 주소가 응답하면 running
  - ■: 그 서버를 자식까지 끈다
  - 명령 없는 항목은 그냥 웹사이트 - 켤 것이 없다
  - 이미 같은 주소에 서버가 떠 있으면 또 켜지 않고, 끌 때도 남의 서버는 안 끈다
  - 목록 고치기·켜기는 Ornel 화면에서만(서버 통로)
"""
import json
import socket
import sys
import tempfile
import time
import urllib.request

import pytest

from backend.web_servers import WebServerManager, WebServerError


def _free_port():
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def _manager():
    return WebServerManager(tempfile.mkdtemp(prefix="ornel_ws_") + "/web_servers.json")


def _wait(manager, sid, states, timeout=30):
    deadline = time.time() + timeout
    while time.time() < deadline:
        s = manager.list_one(sid)
        if s["state"] in states:
            return s
        time.sleep(0.2)
    return manager.list_one(sid)


def test_주소만_적은_항목은_그냥_웹사이트다():
    m = _manager()
    s = m.save({"name": "네이버", "url": "naver.com"})
    assert s["url"] == "http://naver.com" and s["state"] == "site"
    assert m.save({"name": "포트만", "url": "3000"})["url"] == "http://localhost:3000"
    assert m.start(s["id"])["state"] == "site", "켤 명령이 없으면 아무것도 실행하지 않습니다"


def test_잘못된_입력은_거절한다():
    m = _manager()
    for entry in ({"name": "", "url": "http://a"}, {"name": "x", "url": ""},
                  {"name": "x", "url": "ftp://a"}, {"name": "x", "url": "http://a", "cwd": "Z:/없는/폴더"}):
        with pytest.raises(WebServerError):
            m.save(entry)
    assert m.list() == []


def test_명령으로_켜고_주소가_응답하면_켜짐_끄면_꺼짐():
    m = _manager()
    port = _free_port()
    s = m.save({"name": "시험 서버", "url": f"http://127.0.0.1:{port}",
                "command": f'"{sys.executable}" -m http.server {port} --bind 127.0.0.1',
                "cwd": tempfile.mkdtemp(prefix="ornel_ws_site_")})
    assert m.start(s["id"])["state"] in ("starting", "running")
    up = _wait(m, s["id"], ("running", "error"))
    assert up["state"] == "running", up
    urllib.request.urlopen(f"http://127.0.0.1:{port}/", timeout=3).read()
    down = m.stop(s["id"])
    assert down["state"] == "stopped"
    time.sleep(0.5)
    with pytest.raises(Exception):
        urllib.request.urlopen(f"http://127.0.0.1:{port}/", timeout=1)


def test_켜다가_꺼지면_실패와_기록을_보여준다():
    m = _manager()
    s = m.save({"name": "깨진 서버", "url": f"http://127.0.0.1:{_free_port()}",
                "command": f'"{sys.executable}" -c "print(\'시작 실패 메시지\'); raise SystemExit(3)"'})
    m.start(s["id"])
    failed = _wait(m, s["id"], ("error",))
    assert failed["state"] == "error" and "3" in failed["error"]
    assert any("시작 실패 메시지" in line for line in failed["log"])


def test_이미_떠_있는_서버는_또_켜지도_끄지도_않는다():
    m = _manager()
    popped = []
    m._popen = lambda *a, **k: popped.append(a) or pytest.fail("이미 열려 있는데 또 켰습니다")
    m._url_ok = lambda url: True
    s = m.save({"name": "남의 서버", "url": "http://127.0.0.1:5555", "command": "npm run dev"})
    assert m.start(s["id"])["state"] == "running"
    killed = []
    m._kill_tree = killed.append
    m.stop(s["id"])
    assert killed == [] and popped == []


def test_켜진_서버는_고치기_전에_끄라고_한다(monkeypatch):
    m = _manager()
    port = _free_port()
    s = m.save({"name": "시험", "url": f"http://127.0.0.1:{port}",
                "command": f'"{sys.executable}" -m http.server {port} --bind 127.0.0.1',
                "cwd": tempfile.mkdtemp(prefix="ornel_ws_site_")})
    m.start(s["id"])
    _wait(m, s["id"], ("running", "error"))
    try:
        with pytest.raises(WebServerError):
            m.save({**s, "name": "새 이름"})
    finally:
        m.shutdown()
    assert m.list_one(s["id"])["state"] == "stopped"


def test_목록은_파일에_남는다():
    m = _manager()
    m.save({"name": "가", "url": "http://localhost:1"})
    again = WebServerManager(m.path)
    assert [s["name"] for s in again.list()] == ["가"]
    with open(m.path, encoding="utf-8") as f:
        assert json.load(f)["version"] == 1


# ── 서버 통로: 고치기·켜기는 Ornel 화면에서만 ───────────────────────────────────

class _Req:
    def __init__(self, origin=None):
        self.headers = {"origin": origin} if origin else {}


def test_목록_고치기와_켜기는_Ornel_화면에서만(monkeypatch):
    import backend.server as server
    monkeypatch.setattr(server, "web_servers", _manager())
    body = server.WebServerSaveRequest(name="x", url="http://localhost:1", command="calc")
    blocked = server.web_servers_save(body, _Req())
    assert blocked.status_code == 403, "AI·명령줄이 목록에 명령을 추가할 수 있습니다"
    ok = server.web_servers_save(body, _Req(next(iter(server.LOCAL_ORIGINS))))
    assert ok["status"] == "ok"
    sid = ok["server"]["id"]
    assert server.web_servers_start(server.WebServerIdRequest(id=sid), _Req()).status_code == 403
    assert server.web_servers_delete(server.WebServerIdRequest(id=sid), _Req()).status_code == 403
    assert server.web_servers_list()["servers"][0]["name"] == "x"
