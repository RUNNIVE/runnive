# SPDX-FileCopyrightText: 2026 ORNel
# SPDX-License-Identifier: GPL-3.0-only
"""Failures in helper threads must not strand global state or report false success."""


class _Window:
    def __init__(self):
        self.events = []

    def minimize(self):
        self.events.append("minimize")

    def restore(self):
        self.events.append("restore")

    def show(self):
        self.events.append("show")


class _RecordEngine:
    def __init__(self, start_error=None):
        self.is_recording = False
        self.is_running = False
        self._record_starting = False
        self.state = "IDLE"
        self.record_countdown_sec = 0
        self.start_error = start_error
        self.logs = []

    def start_recording(self):
        if self.start_error:
            raise self.start_error
        self.is_recording = True

    def stop_recording(self):
        self.is_recording = False
        return []

    def _log_and_notify(self, context, exc, **kwargs):
        self.logs.append((context, str(exc)))


def test_녹화_api는_내부카운트다운이_아닌_토글함수에_연결된다():
    import backend.server as server

    matches = [route for route in server.app.routes
               if getattr(route, "path", None) == "/api/engine/toggle_record"]
    assert len(matches) == 1
    assert matches[0].endpoint is server.toggle_record


def test_녹화스레드_시작실패가_창과_시작상태를_복구한다():
    import backend.server as server

    class BrokenThread:
        def __init__(self, *args, **kwargs):
            pass

        def start(self):
            raise RuntimeError("thread unavailable")

    real_engine = server.engine
    real_window = server.webview_window
    real_snapshot = server.save_snapshot
    real_broadcast = server.broadcast_state_update
    real_thread = server.threading.Thread
    engine = _RecordEngine()
    window = _Window()
    server.engine = engine
    server.webview_window = window
    server.save_snapshot = lambda: None
    server.broadcast_state_update = lambda: None
    server.threading.Thread = BrokenThread
    try:
        response = server.toggle_record()
    finally:
        server.engine = real_engine
        server.webview_window = real_window
        server.save_snapshot = real_snapshot
        server.broadcast_state_update = real_broadcast
        server.threading.Thread = real_thread

    assert response["status"] == "error"
    assert engine._record_starting is False
    assert engine.state == "IDLE"
    assert window.events == ["minimize", "restore", "show"]


def test_실행중에는_녹화준비나_창최소화를_시작하지_않는다():
    import backend.server as server

    real_engine = server.engine
    real_runtime = server.agent_runtime
    real_window = server.webview_window
    engine = _RecordEngine()
    engine.is_running = True
    window = _Window()
    server.engine = engine
    server.agent_runtime = None
    server.webview_window = window
    try:
        response = server.toggle_record()
    finally:
        server.engine = real_engine
        server.agent_runtime = real_runtime
        server.webview_window = real_window

    assert response["status"] == "error"
    assert response["reason"] == "macro_running"
    assert engine._record_starting is False
    assert window.events == []


def test_카운트다운뒤_녹화실패도_창과_상태를_복구한다():
    import backend.server as server

    real_engine = server.engine
    real_window = server.webview_window
    real_broadcast = server.broadcast_state_update
    broadcasts = []
    engine = _RecordEngine(RuntimeError("hook startup failed"))
    engine._record_starting = True
    engine.state = "RECORDING"
    window = _Window()
    server.engine = engine
    server.webview_window = window
    server.broadcast_state_update = lambda: broadcasts.append(True)
    try:
        server._begin_record_after_countdown()
    finally:
        server.engine = real_engine
        server.webview_window = real_window
        server.broadcast_state_update = real_broadcast

    assert engine._record_starting is False
    assert engine.is_recording is False
    assert engine.state == "IDLE"
    assert window.events == ["restore", "show"]
    assert broadcasts == [True]


def test_알림스레드_시작실패가_동시전송슬롯을_반납한다():
    import backend.notifier as notifier

    class BrokenThread:
        def __init__(self, *args, **kwargs):
            pass

        def start(self):
            raise RuntimeError("thread unavailable")

    real_thread = notifier.threading.Thread
    old_inflight = notifier._inflight
    notifier.threading.Thread = BrokenThread
    notifier._inflight = 0
    try:
        assert notifier.send_all_configured_alerts({}, "test") is False
        assert notifier._inflight == 0
        assert notifier.send_all_configured_alerts({}, "test again") is False
        assert notifier._inflight == 0
    finally:
        notifier.threading.Thread = real_thread
        notifier._inflight = old_inflight
