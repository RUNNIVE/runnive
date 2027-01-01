# SPDX-FileCopyrightText: 2026 ORNel
# SPDX-License-Identifier: GPL-3.0-only
"""보안 점검 M5: 옛 방식 🌐 웹 단계(디버깅 포트)가 포트의 답을 그대로 믿었다.

브라우저가 꺼진 사이 다른 프로그램(다른 Windows 계정 포함)이 9222번을 먼저 열면 Chrome인 척 답해 웹 입력값을 받을 수
있었고, 연결 주소를 PC 밖으로 돌려도 몰랐다. 이제 연결 주소가 이 PC의 같은 포트일 때만 붙고, 이 방식에는
🔐 자격증명·비밀 입력을 넣지 않는다. 진짜 브라우저는 띄우지 않는다.
"""
import pytest

from macro_core import MacroEngine
from tests.test_browser import _FakeConnection, _engine, _run


class _Answer:
    def __init__(self, targets):
        self._targets = targets

    def raise_for_status(self):
        pass

    def json(self):
        return self._targets


def _page(url):
    return [{"type": "page", "url": "https://example.com", "webSocketDebuggerUrl": url}]


@pytest.mark.parametrize("url", [
    "ws://127.0.0.1:9222/devtools/page/A1",
    "ws://localhost:9222/devtools/page/A1",
])
def test_이_PC의_같은_포트면_붙는다(monkeypatch, url):
    import requests
    monkeypatch.setattr(requests, "get", lambda *a, **k: _Answer(_page(url)))
    assert MacroEngine()._cdp_page_target(9222, "")["webSocketDebuggerUrl"] == url


@pytest.mark.parametrize("url", [
    "ws://198.51.100.7:9222/devtools/page/A1",        # PC 밖
    "ws://127.0.0.1:9333/devtools/page/A1",           # 다른 포트
    "wss://127.0.0.1:9222/devtools/page/A1",
    "ws://127.0.0.1.evil.example:9222/devtools/page/A1",
    "ws://127.0.0.1:notaport/x",
])
def test_다른_곳으로_연결하라는_답에는_붙지_않는다(monkeypatch, url):
    import requests
    monkeypatch.setattr(requests, "get", lambda *a, **k: _Answer(_page(url)))
    with pytest.raises(ConnectionError, match="같은 포트가 아닌 곳"):
        MacroEngine()._cdp_page_target(9222, "")


def test_붙는_길은_검사를_지난다(monkeypatch):
    """_cdp_connection이 검사를 건너뛰고 곧장 연결하면 위 시험이 의미가 없다."""
    import requests
    monkeypatch.setattr(requests, "get", lambda *a, **k: _Answer(_page("ws://203.0.113.9:9222/x")))
    engine = MacroEngine()
    engine.update_status = lambda _m: None
    engine.is_running = True
    seen = []
    engine._log_and_notify = lambda ctx, exc, **k: seen.append(str(exc))
    engine._browser_control({"type": "browser", "name": "붙기", "op": "click", "selector": "#x", "port": 9222})
    assert any("같은 포트가 아닌 곳" in m for m in seen), seen


@pytest.mark.parametrize("field, text", [
    ("value", "${비밀:회사암호}"),
    ("script", "login('${비밀:회사암호}')"),
    ("value", "${암호}"),          # 비밀 입력
])
def test_옛_방식에는_비밀을_넣지_않는다(field, text):
    conn = _FakeConnection({"evaluate": {"found": True}})
    engine = _engine(conn)
    engine._run_secret_inputs = {"암호": "s3cret"}
    seen = []
    engine._log_and_notify = lambda ctx, exc, **k: seen.append(str(exc))
    action = {"op": "fill" if field == "value" else "eval", "selector": "#pw", field: text}
    _run(engine, **action)
    assert conn.sent == [], "비밀이 든 단계가 디버깅 포트로 나갔다"
    assert any("Edge 창" in m and "앱 안 브라우저" in m for m in seen), seen


def test_관리형과_앱_안_브라우저는_예전처럼_비밀을_쓴다():
    engine = MacroEngine()
    engine._run_secret_inputs = {}
    for backend in ("managed", "app"):
        assert not (backend == "cdp" and engine._cdp_carries_secret({"op": "fill", "value": "${비밀:x}"}))
    assert engine._cdp_carries_secret({"op": "fill", "value": "${비밀:x}"}) is True
    assert engine._cdp_carries_secret({"op": "fill", "value": "${이름}"}) is False


def test_비밀이_없는_옛_방식_단계는_그대로_돈다():
    conn = _FakeConnection({"evaluate": {"found": True}})
    engine = _engine(conn, 이름="홍길동")
    _run(engine, op="fill", selector="#name", value="${이름}")
    assert conn.sent, "비밀이 없는데도 차단했다"
