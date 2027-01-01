# SPDX-FileCopyrightText: 2026 ORNel
# SPDX-License-Identifier: GPL-3.0-only
"""앱 닫기 확인은 Ornel 화면 안의 대화상자로 묻고, 사용자가 고르기 전에는 닫지 않는다.

예전엔 Windows 기본 확인창("확인/취소")이라 "확인"이 저장인지 버리기인지 알 수 없었다. 이제
X·Alt+F4가 오면 main_app.on_closing이 닫기를 멈추고 화면에 "저장하고 닫기 / 저장하지 않고
닫기 / 계속 편집"을 띄운다. 화면이 없거나 응답이 없으면 예전 기본 확인창으로 넘어간다 - 어떤
경우에도 앱을 못 닫는 상태가 되면 안 된다. 진짜 창은 쓰지 않는다.
"""
import io
import os
import time

import backend.server as server

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


class _Engine:
    def __init__(self, dirty):
        self._dirty = dirty

    def is_dirty(self):
        return self._dirty


def _with(**overrides):
    names = ("engine", "active_websockets", "broadcast_ui_command", "webview_window",
             "_close_confirmed", "_close_requested_at", "_close_dialog_seen_at", "pending_prompt_schedules")
    saved = {n: getattr(server, n) for n in names}
    for k, v in overrides.items():
        setattr(server, k, v)
    return saved


def _restore(saved):
    for k, v in saved.items():
        setattr(server, k, v)


def test_화면이_연결돼_있으면_기본_확인창_대신_화면에_묻고_이번_닫기는_멈춘다():
    sent = []
    saved = _with(engine=_Engine(True), active_websockets=[object()], broadcast_ui_command=sent.append,
                  _close_confirmed=False, _close_requested_at=0.0, _close_dialog_seen_at=0.0,
                  pending_prompt_schedules=lambda now=None: [])
    try:
        state = server.closing_state()
        assert (state["dirty"], state["relays"]) == (True, 0), state
        assert server.request_close_confirmation() is True
        assert sent == ["confirm_close"]
        assert server.consume_close_confirmation() is False, "사용자가 선택하기 전인데 닫기를 통과시켰습니다"
    finally:
        _restore(saved)


def test_화면이_없거나_대답이_없으면_기본_확인창으로_넘어간다():
    saved = _with(engine=_Engine(True), active_websockets=[], broadcast_ui_command=lambda _c: None,
                  _close_confirmed=False, _close_requested_at=0.0, _close_dialog_seen_at=0.0)
    try:
        assert server.request_close_confirmation() is False, "화면이 없는데 닫기를 정지하면 앱을 못 닫습니다"
        # 화면은 연결돼 있지만 앞서 띄우라고 한 대화상자에 대답이 없다(멈춘 화면) → 다시 X를 누르면 기본 확인창
        server.active_websockets = [object()]
        server._close_requested_at = time.time() - 10
        server._close_dialog_seen_at = 0.0
        assert server.request_close_confirmation() is False
    finally:
        _restore(saved)


def test_화면에서_닫기를_고르면_한_번만_통과시켜_창을_닫는다():
    closed = []

    class Win:
        def destroy(self):
            closed.append("destroy")

    saved = _with(webview_window=Win(), _close_confirmed=False)
    try:
        res = server.confirm_app_close()
        assert res["status"] == "closing"
        deadline = time.time() + 2
        while not closed and time.time() < deadline:
            time.sleep(0.02)
        assert closed == ["destroy"]
        assert server.consume_close_confirmation() is True, "창을 닫는데 on_closing이 또 확인합니다"
    finally:
        _restore(saved)


def test_브라우저로_연_화면에서는_닫을_앱_창이_없다():
    saved = _with(webview_window=None, _close_confirmed=False)
    try:
        assert server.confirm_app_close()["status"] == "no_window"
        assert server.consume_close_confirmation() is False
    finally:
        _restore(saved)


def test_창_닫기_처리는_화면_확인을_먼저_쓰고_기본_확인창은_대비책으로만_쓴다():
    source = io.open(os.path.join(ROOT, "main_app.py"), encoding="utf-8").read()
    closing = source[source.index("def on_closing():"):source.index("window.events.closing += on_closing")]
    assert closing.index("server.consume_close_confirmation()") < closing.index("server.request_close_confirmation()")
    assert closing.index("server.request_close_confirmation()") < closing.index("create_confirmation_dialog(*notice)")
