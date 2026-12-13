# SPDX-FileCopyrightText: 2026 ORNel
# SPDX-License-Identifier: GPL-3.0-only
"""🎯 페이지에서 눌러 고르기의 서버 창구와 화면 연결.

지키는 것:
  - 🧭·🪟에서만 된다(🔌 디버깅 포트는 대상을 CSS로 적는 고급 방식이라 고르기 창을 띄우지 않는다)
  - 매크로가 도는 중이거나 이미 고르는 중이면 시작하지 않는다
  - 고르는 동안은 매크로를 시작할 수 없다(고르기 창과 실행이 같은 브라우저를 붙잡지 않게)
  - 결과는 웹 단계 창의 찾는 방법·종류·이름 칸에 그대로 채운다
"""
import os
import threading
import types

import backend.server as server

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
HTML = open(os.path.join(ROOT, "frontend", "index.html"), encoding="utf-8").read()
JS = open(os.path.join(ROOT, "frontend", "main.js"), encoding="utf-8").read()


def test_디버깅_포트_방식이나_도는_중이면_시작하지_않는다(monkeypatch):
    monkeypatch.setattr(server, "engine", types.SimpleNamespace(is_running=False))
    assert server.browser_pick_start(server.BrowserPickRequest(backend="cdp"))["status"] == "error"
    monkeypatch.setattr(server, "engine", types.SimpleNamespace(is_running=True))
    assert server.browser_pick_start(server.BrowserPickRequest(backend="managed"))["status"] == "error"


def test_고르는_동안은_실행을_막는다(monkeypatch):
    alive = threading.Event()
    thread = threading.Thread(target=alive.wait, daemon=True)
    thread.start()
    monkeypatch.setitem(server._WEB_PICK, "thread", thread)
    try:
        assert server._auxiliary_input_conflict()[0] == "web_pick_open"
        monkeypatch.setattr(server, "engine", types.SimpleNamespace(is_running=False))
        assert server.browser_pick_start(server.BrowserPickRequest(backend="app"))["status"] == "error"
    finally:
        alive.set()
        thread.join(2)


def test_화면은_버튼과_결과_채우기가_이어져_있다():
    rows = HTML[HTML.index('id="br-target-rows"'):HTML.index('id="br-target-role-row"')]
    assert 'onclick="api.pickWebTarget()"' in rows
    assert "data.type === 'browser_pick_result'" in JS and "this.onWebPickResult(data)" in JS
    body = JS[JS.index("    onWebPickResult(data) {"):]
    body = body[:body.index("\n    }\n")]
    for field in ("'br-target-kind'", "'br-target-role'", "'br-target-value'"):
        assert field in body
    start = JS[JS.index("    async pickWebTarget() {"):]
    assert "this.post('browser/pick', { backend, url })" in start[:800]
