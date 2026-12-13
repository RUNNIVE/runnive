# SPDX-FileCopyrightText: 2026 ORNel
# SPDX-License-Identifier: GPL-3.0-only
"""쉬는 중 F9·F10이 Ornel 창을 끌어내지 않는다(4차 점검 B1).

F키는 삼키지 않아 엑셀·ERP에도 그대로 간다. 예전엔 거기서 F10을 누를 때마다 Ornel이 튀어나왔고,
AI 실행을 F10으로 멈춰도 창을 내린 적 없는 Ornel이 하던 화면을 가렸다.
"""
import os

import backend.server as server

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


class _Window:
    def __init__(self):
        self.events = []

    def minimize(self):
        self.events.append("minimize")

    def restore(self):
        self.events.append("restore")

    def show(self):
        self.events.append("show")


class _Engine:
    is_running = False
    is_recording = False
    _record_starting = False
    state = "IDLE"


class _Agent:
    def __init__(self, active):
        self.active = active

    def has_active_run(self):
        return self.active


def _with(monkeypatch, engine=None, agent=None, hybrid=None):
    monkeypatch.setattr(server, "engine", engine or _Engine())
    monkeypatch.setattr(server, "agent_runtime", agent)
    monkeypatch.setattr(server, "hybrid_sessions", hybrid)


def test_쉬는_중이면_F10이_멈출_것이_없다(monkeypatch):
    _with(monkeypatch)
    assert server._something_to_stop() is False


def test_실행_녹화_캡처_AI_실행_중이면_멈출_것이_있다(monkeypatch):
    for field, value in (("is_running", True), ("is_recording", True), ("_record_starting", True),
                         ("state", "WAITING_DRAG_START")):
        eng = _Engine()
        setattr(eng, field, value)
        _with(monkeypatch, engine=eng)
        assert server._something_to_stop() is True, field
    _with(monkeypatch, agent=_Agent(True))
    assert server._something_to_stop() is True


def test_Ornel이_내린_창만_되살릴_표시가_남는다(monkeypatch):
    window = _Window()
    monkeypatch.setattr(server, "webview_window", window)
    monkeypatch.setattr(server, "window_hidden_from_user", False)
    monkeypatch.setattr(server, "_WINDOW_MINIMIZED_BY_ORNEL", False)
    server._minimize_user_window()
    assert server._WINDOW_MINIMIZED_BY_ORNEL is True
    assert server._restore_user_window() is True
    assert server._WINDOW_MINIMIZED_BY_ORNEL is False
    assert window.events == ["minimize", "restore", "show"]


def test_창_내리기는_모두_한_곳을_지난다():
    src = open(os.path.join(ROOT, "backend", "server.py"), encoding="utf-8").read()
    assert src.count("webview_window.minimize()") == 1     # _minimize_user_window 안의 한 줄뿐
    f10 = src[src.index("    def on_f10():"):src.index("    def on_f9(by_extra=False):")]
    assert "if not _something_to_stop():" in f10
    assert "if _WINDOW_MINIMIZED_BY_ORNEL:" in f10
    f9 = src[src.index("    def on_f9(by_extra=False):"):src.index("    def on_pause_key():")]
    assert "window_hidden_from_user" in f9 and "own_process_is_foreground()" in f9


def test_F9_범위는_두_가지만_받는다(monkeypatch, tmp_path):
    saved = {}
    monkeypatch.setattr(server, "_save_app_settings", lambda cfg: saved.update(cfg))
    monkeypatch.setattr(server, "_load_app_settings", lambda: dict(server._APP_SETTINGS_DEFAULT))
    monkeypatch.setattr(server, "_apply_app_settings_to_engine", lambda cfg: None)
    monkeypatch.setattr(server, "broadcast_state_update", lambda: None)
    bad = server.set_app_settings(server.AppSettingsRequest(f9_scope="everywhere"))
    assert bad["status"] == "error"
    ok = server.set_app_settings(server.AppSettingsRequest(f9_scope="ornel_front"))
    assert ok["status"] == "ok" and saved["f9_scope"] == "ornel_front"
    assert server._APP_SETTINGS_DEFAULT["f9_scope"] == "anywhere"


def test_맨_앞_창_확인은_참거짓을_돌려준다():
    import window_utils
    assert window_utils.own_process_is_foreground() in (True, False)


def test_설정과_도움말이_F9_범위를_말한다():
    html = open(os.path.join(ROOT, "frontend", "index.html"), encoding="utf-8").read()
    assert 'id="set-f9-scope"' in html
    assert "쉬는 중 F10은 아무 일도 하지 않습니다" in html
    js = open(os.path.join(ROOT, "frontend", "main.js"), encoding="utf-8").read()
    assert "f9_scope:" in js and "set-f9-scope" in js
