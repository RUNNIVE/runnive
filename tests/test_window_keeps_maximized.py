# SPDX-FileCopyrightText: 2026 ORNel
# SPDX-License-Identifier: GPL-3.0-only
"""최대화해 둔 Ornel 창은 실행이 끝나도 최대화 그대로다(2026-11-07 실제 화면으로 재현).

Windows의 '되살리기'(restore)는 최소화된 창을 돌려놓지만, **최대화된 창에 부르면 최대화를 푼다.** 예전엔 실행이 끝날 때
(on_engine_stopped) 언제나 되살리기를 불러, 창을 내리지 않는 리허설·단계별 실행·AI 실행이 끝나면 최대화한 창이 작아졌다.
떠 있는 Ornel을 다시 열 때(local_show_app_window)도 같았다.
"""
import pytest

import backend.server as server


class _Window:
    def __init__(self):
        self.events = []

    def show(self):
        self.events.append("show")

    def restore(self):
        self.events.append("restore")

    def minimize(self):
        self.events.append("minimize")

    def maximize(self):
        self.events.append("maximize")


@pytest.fixture
def win(monkeypatch):
    window = _Window()
    state = {"minimized": False, "maximized": False}
    monkeypatch.setattr(server, "webview_window", window)
    monkeypatch.setattr(server, "window_hidden_from_user", False)
    monkeypatch.setattr(server, "_WINDOW_MINIMIZED_BY_ORNEL", False)
    monkeypatch.setattr(server, "_main_window_hwnd", lambda: 4242)
    monkeypatch.setattr(server.window_utils, "is_minimized", lambda hwnd: state["minimized"])
    monkeypatch.setattr(server.window_utils, "is_maximized", lambda hwnd: state["maximized"])
    monkeypatch.setattr(server, "_WINDOW_WAS_MAXIMIZED", False)
    monkeypatch.setattr(server, "broadcast_state_update", lambda *a, **k: None)
    return window, state


def test_최소화되지_않은_창은_되살리기를_부르지_않는다(win):
    window, _state = win
    assert server._restore_user_window() is True
    assert window.events == ["show"]


def test_최소화된_창은_되살린다(win):
    window, state = win
    state["minimized"] = True
    server._restore_user_window()
    assert window.events == ["restore", "show"]


def test_창을_내리지_않은_실행이_끝나도_창을_건드리지_않는다(win):
    window, _state = win
    server.on_engine_stopped()                      # 리허설·단계별 실행·AI 실행
    assert window.events == []


def test_Ornel이_내린_창은_실행이_끝나면_돌아온다(win):
    window, state = win
    server._minimize_user_window()
    state["minimized"] = True
    server.on_engine_stopped()
    assert window.events == ["minimize", "restore", "show"]
    assert server._WINDOW_MINIMIZED_BY_ORNEL is False


def test_떠_있는_최대화_창을_다시_열어도_최대화를_풀지_않는다(win, monkeypatch):
    window, _state = win
    monkeypatch.setattr(server, "app_closing", False)
    monkeypatch.setattr(server, "hide_tray", lambda: None)
    server.local_show_app_window()
    assert "restore" not in window.events and "show" in window.events

def test_최대화해_둔_창은_Ornel이_내렸다_되살려도_최대화로_돌아온다(win):
    """pywebview의 되살리기는 늘 '보통 크기'다 - 최대화해 두고 ▶ 실행·좌표 잡기를 하면 끝난 뒤 창이 작아졌다(실제 화면)."""
    window, state = win
    state["maximized"] = True
    server._minimize_user_window()
    state.update(minimized=True, maximized=False)
    server._restore_user_window()
    assert window.events == ["minimize", "restore", "maximize", "show"]
    assert server._WINDOW_WAS_MAXIMIZED is False


def test_보통_크기였던_창은_보통_크기로_돌아온다(win):
    window, state = win
    server._minimize_user_window()
    state["minimized"] = True
    server._restore_user_window()
    assert window.events == ["minimize", "restore", "show"]
