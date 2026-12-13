# SPDX-FileCopyrightText: 2026 ORNel
# SPDX-License-Identifier: GPL-3.0-only
"""웹 단계 실패를 영어 원문 대신 무엇을 하면 되는지로 알린다(4차 점검 C4).

회사 정책(RemoteDebuggingAllowed=0)이 Edge 원격 디버깅을 끄면 🧭 Ornel이 여는 Edge가 영어 오류로만 실패했다.
"""
import backend.managed_browser as managed_browser
from macro_core import MacroEngine


def _plain(exc, backend="managed", blocked=False, monkeypatch=None):
    if monkeypatch is not None:
        monkeypatch.setattr(managed_browser, "edge_remote_debugging_blocked", lambda: blocked)
    return str(MacroEngine()._plain_browser_error({"backend": backend}, exc))


def test_회사_정책으로_막혔으면_그렇게_말한다(monkeypatch):
    text = _plain(RuntimeError("BrowserType.launch_persistent_context: Target page, context or browser has been closed"),
                  blocked=True, monkeypatch=monkeypatch)
    assert "회사 정책" in text and "🌐 RUNNIVE 안 브라우저" in text and "원문:" in text


def test_정책이_없으면_흔한_오류를_한국어로(monkeypatch):
    monkeypatch.setattr(managed_browser, "edge_remote_debugging_blocked", lambda: False)
    assert "Edge를 찾지 못했습니다" in _plain(RuntimeError("Chromium distribution 'msedge' is not found at C:/x"))
    assert "인터넷에 연결" in _plain(RuntimeError("page.goto: net::ERR_INTERNET_DISCONNECTED at https://a"))
    assert "주소를 찾지 못했습니다" in _plain(RuntimeError("net::ERR_NAME_NOT_RESOLVED"), backend="app")


def test_시간_초과는_초로_말한다(monkeypatch):
    monkeypatch.setattr(managed_browser, "edge_remote_debugging_blocked", lambda: True)

    class TimeoutError(Exception):        # Playwright의 TimeoutError는 이름만 같다 - '못 찾음'처럼 가벼운 실패
        pass
    text = _plain(TimeoutError("Timeout 30000ms exceeded."))
    assert "30초" in text and "회사 정책" not in text      # 가벼운 실패는 정책 탓으로 돌리지 않는다


def test_모르는_오류는_그대로_둔다(monkeypatch):
    monkeypatch.setattr(managed_browser, "edge_remote_debugging_blocked", lambda: False)
    original = RuntimeError("뭔가 다른 일")
    assert MacroEngine()._plain_browser_error({"backend": "managed"}, original) is original


def test_정책_확인은_레지스트리를_읽기만_하고_답한다():
    assert managed_browser.edge_remote_debugging_blocked() in (True, False)
