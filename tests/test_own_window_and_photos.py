# SPDX-FileCopyrightText: 2026 ORNel
# SPDX-License-Identifier: GPL-3.0-only
"""4차 점검 A6·A7 남은 것.

A6: 1ms 타이머는 시간 조건의 마지막 몇 초에만, 사람이 ▶로 돌리는 동안 구석 승인 알림은 실행 뒤로.
A7: 알림 사진은 '실패한 액션 주변 화면만'(모르면 모니터 한 대), 가릴 프로그램·영역은 검게, 밖으로 보낸 기록(내용 없이).
"""
import json
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from PIL import Image


# ---------------------------------------------------------------- A6 타이머
def test_1ms_타이머는_시간_조건이_다가올_때만_건다(monkeypatch):
    import macro_core
    eng = macro_core.MacroEngine()
    asked = []

    class _Boost:
        def want(self, fine):
            asked.append(fine)
    monkeypatch.setattr(eng, "_interruptible_poll_sleep", lambda _d: None)
    delays = iter([5.0, 0.3, 0.1, 0.01, 30.0])
    monkeypatch.setattr(eng, "_next_poll_delay", lambda _c: next(delays))
    for _ in range(5):
        eng._wait_poll_sleep({"cond_type": "time"}, _Boost())
    assert asked == [False, False, True, True, False]
    monkeypatch.setattr(eng, "_next_poll_delay", lambda _c: 0.05)
    eng._wait_poll_sleep({"cond_type": "text"}, _Boost())          # 글자 조건은 짧게 봐도 걸지 않는다
    assert asked[-1] is False


def test_타이머_요청은_짝을_맞춰_풀린다(monkeypatch):
    import macro_core
    calls = []

    class _Winmm:
        def timeBeginPeriod(self, n):
            calls.append(("begin", n))

        def timeEndPeriod(self, n):
            calls.append(("end", n))

    class _Windll:
        winmm = _Winmm()
    monkeypatch.setattr(macro_core.ctypes, "windll", _Windll())
    eng = macro_core.MacroEngine()
    with eng._timer_resolution_for_wait() as boost:
        boost.want(True)
        boost.want(True)
        boost.want(False)
        boost.want(True)
    assert calls == [("begin", 1), ("end", 1), ("begin", 1), ("end", 1)]


# ---------------------------------------------------------------- A6 구석 알림
def test_사람_실행_중엔_구석_알림을_미뤘다가_끝나면_띄운다(monkeypatch):
    from backend import app_notifier
    shown = []
    monkeypatch.setattr(app_notifier, "_show_now", lambda: shown.append(1) or True)
    monkeypatch.setattr(app_notifier, "_deferred", False)
    busy = {"v": True}
    monkeypatch.setattr(app_notifier, "human_run_active", lambda: busy["v"])
    assert app_notifier.show_approval_notice() is False and shown == []
    busy["v"] = False
    assert app_notifier.flush_deferred_notice() is True and shown == [1]
    assert app_notifier.flush_deferred_notice() is False                # 한 번만


def test_답이_끝나면_미뤄_둔_알림도_버린다(monkeypatch):
    from backend import app_notifier
    monkeypatch.setattr(app_notifier, "_show_now", lambda: True)
    monkeypatch.setattr(app_notifier, "human_run_active", lambda: True)
    app_notifier.show_approval_notice()
    app_notifier.hide_approval_notice()
    monkeypatch.setattr(app_notifier, "human_run_active", lambda: False)
    assert app_notifier.flush_deferred_notice() is False


def test_서버는_사람_실행만_사람_실행으로_본다(monkeypatch):
    import types
    import backend.server as server
    from backend import app_notifier
    assert app_notifier.human_run_active is server._human_run_active
    monkeypatch.setattr(server, "engine", types.SimpleNamespace(is_running=True, run_initiator="사용자"))
    assert server._human_run_active() is True
    monkeypatch.setattr(server, "engine", types.SimpleNamespace(is_running=True, run_initiator="AI 에이전트"))
    assert server._human_run_active() is False


# ---------------------------------------------------------------- A7 사진 범위·가리기
def _fake_screen(monkeypatch, *, cursor_monitor=(0, 0, 100, 100), hide_windows=()):
    import window_utils
    from backend import notifier
    img = Image.new("RGB", (300, 100), "white")
    monkeypatch.setattr(notifier.ImageGrab, "grab", lambda **_k: img.copy())
    monkeypatch.setattr(window_utils, "virtual_screen_origin", lambda: (0, 0))
    monkeypatch.setattr(window_utils, "monitor_rect_at_cursor", lambda: cursor_monitor)
    monkeypatch.setattr(window_utils, "window_rects_of_processes", lambda names: list(hide_windows) if names else [])


def _png(data):
    import io
    return Image.open(io.BytesIO(data)).convert("RGB")


def test_찾던_곳만_둘레를_붙여_보낸다(monkeypatch):
    from backend import notifier
    _fake_screen(monkeypatch)
    monkeypatch.setattr(notifier, "FOCUS_PADDING", 10)
    png, kind = notifier.capture_alert_png({"screenshot_scope": "focus"}, focus=[150, 40, 170, 60])
    assert kind == "focus" and _png(png).size == (40, 40)


def test_찾던_곳을_모르면_마우스가_있는_모니터_한_대만(monkeypatch):
    from backend import notifier
    _fake_screen(monkeypatch, cursor_monitor=(100, 0, 200, 100))
    png, kind = notifier.capture_alert_png({})                         # 범위를 안 정했으면 focus가 기본
    assert kind == "monitor" and _png(png).size == (100, 100)
    png, kind = notifier.capture_alert_png({"screenshot_scope": "all"})
    assert kind == "all" and _png(png).size == (300, 100)


def test_가릴_프로그램과_영역은_검게_칠한다(monkeypatch):
    from backend import notifier
    _fake_screen(monkeypatch, hide_windows=[(200, 0, 300, 100)])
    png, _kind = notifier.capture_alert_png({"screenshot_scope": "all", "screenshot_masks": [[0, 0, 50, 50]],
                                             "screenshot_hide_programs": ["KakaoTalk.exe"]})
    shot = _png(png)
    assert shot.getpixel((10, 10)) == (0, 0, 0)                     # 가릴 영역
    assert shot.getpixel((250, 50)) == (0, 0, 0)                    # 가릴 프로그램의 창
    assert shot.getpixel((120, 50)) == (255, 255, 255)              # 나머지는 그대로


def test_실패는_묶은_창이나_찾던_영역을_기억한다():
    import macro_core
    eng = macro_core.MacroEngine()
    assert eng._failure_focus_rect({"search_regions": [[10, 20, 30, 40], [50, 5, 60, 25]]}) == [10, 5, 60, 40]
    eng._current_bound_hwnd, eng._current_bound_window_rect = 123, (1, 2, 3, 4)
    assert eng._failure_focus_rect({"search_regions": [[10, 20, 30, 40]]}) == [1, 2, 3, 4]
    eng._current_bound_hwnd = None
    assert eng._failure_focus_rect({}) is None


def test_두_채널엔_같은_사진_한_장을_보내고_기록은_내용_없이(monkeypatch, tmp_path):
    from backend import notifier, outbound_log
    _fake_screen(monkeypatch)
    log = tmp_path / "outbound_log.jsonl"
    monkeypatch.setattr(outbound_log, "_path", str(log))
    grabs = []
    real = notifier.capture_alert_png
    monkeypatch.setattr(notifier, "capture_alert_png", lambda *a, **k: grabs.append(1) or real(*a, **k))

    class _Resp:
        status_code = 200

        def json(self):
            return {"ok": True}
    monkeypatch.setattr(notifier.requests, "post", lambda *a, **k: _Resp(), raising=False)
    config = {"include_screenshot": True, "screenshot_focus": [10, 10, 20, 20], "send_kind": "실패 알림",
              "discord": {"enabled": True, "webhook_url": "https://discord.com/api/webhooks/1/abc"},
              "telegram": {"enabled": True, "bot_token": "1:a", "chat_id": "5"}}
    results = notifier.send_all_configured_alerts_sync(config, "고객 홍길동 010-1234-5678 실패")
    assert [r["ok"] for r in results] == [True, True] and grabs == [1]
    entries = outbound_log.recent()
    assert {e["to"] for e in entries} == {"Discord", "Telegram"}
    assert all(e["kind"] == "실패 알림" and e["photo"] == "실패한 액션 주변 화면" and e["bytes"] > 0 for e in entries)
    assert "홍길동" not in log.read_text(encoding="utf-8")


def test_기록은_커지면_한_벌만_넘기고_새것부터_돌려준다(monkeypatch, tmp_path):
    from backend import outbound_log
    monkeypatch.setattr(outbound_log, "_path", str(tmp_path / "o.jsonl"))
    monkeypatch.setattr(outbound_log, "MAX_BYTES", 200)
    for i in range(20):
        outbound_log.record("Telegram", f"알림 {i}")
    assert os.path.exists(str(tmp_path / "o.jsonl.1"))
    assert outbound_log.recent(1)[0]["kind"] == "알림 19"


def test_설정되기_전엔_아무것도_안_쓴다(monkeypatch):
    from backend import outbound_log
    monkeypatch.setattr(outbound_log, "_path", None)
    outbound_log.record("x", "y")
    assert outbound_log.recent() == []


def test_사진을_넓히거나_가림을_빼는_것은_앱_화면에서만(monkeypatch, tmp_path):
    import backend.server as srv
    from starlette.requests import Request
    monkeypatch.setattr(srv, "NOTIFY_CONFIG_PATH", str(tmp_path / "notify.json"))

    def req(origin=None):
        headers = [(b"origin", origin.encode())] if origin else []
        return Request({"type": "http", "method": "POST", "path": "/", "headers": headers})
    origin = sorted(srv.LOCAL_ORIGINS)[0]
    saved = srv.set_notify_config(srv.NotifyConfigRequest(
        screenshot_hide_programs=["KakaoTalk", "bad/na:me.exe"], screenshot_masks=[[0, 0, 10, 10], [5, 5, 1, 1]]), req())
    assert saved["status"] == "saved"                                  # 가림을 더하는 것은 누구나
    cfg = srv._load_notify_config()
    assert cfg["screenshot_hide_programs"] == ["KakaoTalk.exe"] and cfg["screenshot_masks"] == [[0, 0, 10, 10]]
    assert cfg["screenshot_scope"] == "focus"
    for widen in (srv.NotifyConfigRequest(screenshot_scope="all"),
                  srv.NotifyConfigRequest(screenshot_hide_programs=[]),
                  srv.NotifyConfigRequest(screenshot_masks=[])):
        assert getattr(srv.set_notify_config(widen, req()), "status_code", 200) == 403
    assert srv.set_notify_config(srv.NotifyConfigRequest(screenshot_scope="all"), req(origin))["status"] == "saved"


def test_밖으로_보낸_기록은_앱_화면만_본다(monkeypatch, tmp_path):
    import backend.server as srv
    from backend import outbound_log
    from starlette.requests import Request
    monkeypatch.setattr(outbound_log, "_path", str(tmp_path / "o.jsonl"))
    outbound_log.record("Telegram", "알림")
    plain = Request({"type": "http", "method": "GET", "path": "/", "headers": []})
    assert getattr(srv.get_outbound_log(plain), "status_code", 200) == 403
    app = Request({"type": "http", "method": "GET", "path": "/", "headers": [(b"x-ornel-app", b"1")]})
    assert srv.get_outbound_log(app)["entries"][0]["to"] == "Telegram"


def test_화면_문구와_문서():
    html = open(os.path.join(ROOT, "frontend", "index.html"), encoding="utf-8").read()
    assert 'value="focus"' in html and "notify-hide-programs" in html and "외부 전송 기록" in html
    privacy = open(os.path.join(ROOT, "packaging", "PRIVACY.md"), encoding="utf-8").read()
    assert "외부 전송 기록" in privacy and "종류와 길이" in privacy and "첨부 안 함" in privacy
