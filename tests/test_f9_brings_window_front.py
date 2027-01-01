# SPDX-FileCopyrightText: 2026 ORNel
# SPDX-License-Identifier: GPL-3.0-only
"""F9로 Ornel이 질문해야 하면 본 창을 앞으로 가져온다(2026-11-07 실제 화면).

메모장을 쓰다가 F9를 누르자 Ornel이 '실행 설정' 질문을 띄웠지만 창을 되살리기만 해서, Windows가 남의 창이
앞으로 오는 것을 막아 질문이 메모장 뒤에 숨었다 - F9가 안 먹는 것처럼 보였다.
"""
import inspect
import os

import backend.server as server
import window_utils

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def test_F9가_질문을_띄우는_자리는_모두_창을_앞으로_가져온다():
    whole = inspect.getsource(server.startup_event)          # on_f9는 켤 때 만드는 안쪽 함수다
    start = whole.index("    def on_f9(by_extra=False):")
    src = whole[start:whole.index("    def on_pause_key():", start)]
    questions = src.count("broadcast_ui_command(")
    assert questions >= 3
    assert src.count("_show_window_for_hotkey_question()") == questions
    assert "_restore_user_window()" not in src


def test_앞으로_가져오기는_창이_없으면_아무것도_안_한다():
    assert window_utils.bring_own_window_front(None) is False
    assert window_utils.bring_own_window_front(0) is False


def test_되살릴_수_없으면_앞으로_가져오지_않는다(monkeypatch):
    called = []
    monkeypatch.setattr(server, "_restore_user_window", lambda *a, **k: False)
    monkeypatch.setattr(window_utils, "bring_own_window_front", lambda h: called.append(h) or True)
    assert server._show_window_for_hotkey_question() is False and called == []


# ── '묻지 않음'으로 둔 매크로를 F9로 바로 시작하다 거절되면(2026-11-08) ──
# 까닭이 상태 줄에만 남아 다른 프로그램을 쓰던 사용자 눈엔 F9가 안 먹은 것으로 보였다.
def _f9_source():
    whole = inspect.getsource(server.startup_event)
    start = whole.index("    def on_f9(by_extra=False):")
    return whole[start:whole.index("    def on_pause_key():", start)]


def test_F9가_바로_시작하는_길도_거절되면_알린다():
    assert "_report_hotkey_start_failure(start_engine(EngineStartRequest()))" in _f9_source()
    js = open(os.path.join(ROOT, "frontend", "main.js"), encoding="utf-8").read()
    assert "data.command === 'start_failed'" in js and "this.notify(data.message" in js


def test_거절_까닭을_창으로_보낸다(monkeypatch):
    shown, sent = [], []
    monkeypatch.setattr(server, "_show_window_for_hotkey_question", lambda: shown.append(1) or True)
    monkeypatch.setattr(server, "broadcast_ui_command", lambda c, **k: sent.append((c, k)))
    assert server._report_hotkey_start_failure({"status": "started"}) is False
    assert shown == [] and sent == []
    assert server._report_hotkey_start_failure(
        {"status": "error", "message": "실행할 사이클이 없습니다."}) is True
    assert sent[-1] == ("start_failed", {"message": "실행할 사이클이 없습니다."}) and shown == [1]
    blocked = server.JSONResponse(status_code=409, content={"status": "error", "message": "AI가 변경했습니다"})
    assert server._report_hotkey_start_failure(blocked) is True
    assert sent[-1][1]["message"] == "AI가 변경했습니다"
