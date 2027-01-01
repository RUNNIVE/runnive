# SPDX-FileCopyrightText: 2026 ORNel
# SPDX-License-Identifier: GPL-3.0-only
"""Synthetic captures only. Never read the desktop."""
from types import SimpleNamespace

import pytest

from backend import recording_media as media


@pytest.fixture
def clock(monkeypatch):
    now = [100.]
    monkeypatch.setattr(media, "time", SimpleNamespace(monotonic=lambda: now[0]))
    yield now
    media.viewer("a"*32, False)
    media.viewer("b"*32, False)


def test_orphan_without_close_no_longer_blocks_capture(clock):
    shot = media.outside_capture(lambda: b"synthetic")
    media.viewer("a"*32, True)
    with pytest.raises(PermissionError):
        shot()
    clock[0] += 10
    assert shot() == b"synthetic"
    assert not media.preview_open()


def test_session_rotation_retires_previous_preview(clock, monkeypatch):
    from backend import session_secret
    monkeypatch.setattr(session_secret, "_secret", None)
    media.viewer("a"*32, True)
    session_secret.enable()
    assert not media.preview_open()


def test_running_macro_gets_exclusive_capture(clock, monkeypatch):
    from backend import server
    monkeypatch.setattr(server, "_any_macro_running", lambda: True)
    for op in ("info", "read", "check"):
        assert server._scene_command(dict(op=op))["status"] == "running"
    assert media.outside_capture(lambda: 1)() == 1


def test_preview_precedes_macro_start(clock, monkeypatch):
    from macro_core import MacroEngine
    engine = MacroEngine()
    monkeypatch.setattr(engine, "_start_macro_locked", lambda **kw: pytest.fail("started behind a preview"))
    media.viewer("a"*32, True)
    assert engine.start_macro() is False
    assert "장면" in engine.last_start_refusal


def test_renewal_survives_only_until_last_heartbeat(clock):
    page = media.reset_viewers(fresh_page=True)
    ticket = "a"*32
    assert media.viewer(ticket, True, page=page)
    clock[0] += 4
    assert media.viewer(ticket, True, page=page, renew=True)
    clock[0] += 4
    assert media.preview_open()
    clock[0] += 4
    assert not media.viewer(ticket, True, page=page, renew=True)
    assert not media.preview_open()


def test_frozen_renderer_requires_window_exclusion(clock, monkeypatch):
    page = media.reset_viewers(fresh_page=True)
    ticket = "a"*32
    assert media.viewer(ticket, True, page=page, hwnd=222)
    clock[0] += 10
    shot = media.outside_capture(lambda: b"synthetic")
    monkeypatch.setattr(media, "_shield", lambda hwnd: False)
    with pytest.raises(PermissionError):
        shot()
    monkeypatch.setattr(media, "_shield", lambda hwnd: hwnd == 222)
    assert shot() == b"synthetic"
    assert not media.viewer(ticket, True, page=page, renew=True)
    media.viewer(ticket, False)


def test_refresh_while_running_does_not_discard_condition(clock):
    @media.outside_capture
    def capture():
        media.reset_viewers(fresh_page=True)
        return b"condition"

    assert capture() == b"condition"


def test_scheduled_start_cannot_interrupt_a_preview(clock, tmp_path):
    from backend.agent_runtime import AgentRuntime, AgentRuntimeError
    runtime = AgentRuntime(str(tmp_path), str(tmp_path), engine_factory=lambda: pytest.fail("started"))
    runtime.preview_gate = media.preview_open
    runtime.yield_gate = lambda: pytest.fail("interrupted a watcher")
    media.viewer("a"*32, True)
    with pytest.raises(AgentRuntimeError, match="다른 작업"):
        runtime.start_run("test", SimpleNamespace(is_running=True), initiator="schedule_resume")


def test_native_exclusion_on_a_synthetic_window(clock):
    import sys
    if sys.platform != "win32":
        pytest.skip("Windows capture exclusion")
    import ctypes as c
    from ctypes import wintypes as w
    user = c.WinDLL("user32")
    user.CreateWindowExW.restype = w.HWND
    hwnd = user.CreateWindowExW(0, "STATIC", "RUNNIVE synthetic", 0x80000000,
                                0, 0, 120, 80, None, None, None, None)
    assert hwnd
    try:
        affinity = w.DWORD()
        page = media.reset_viewers(fresh_page=True)
        assert media.viewer("a"*32, True, page=page, hwnd=hwnd)
        clock[0] += 10
        if not media.preview_open():
            assert user.GetWindowDisplayAffinity(w.HWND(hwnd), c.byref(affinity))
            assert affinity.value == 0x11
        else:
            with pytest.raises(PermissionError):
                media.outside_capture(lambda: pytest.fail("unprotected capture"))()
        media.reset_viewers(fresh_page=True)
        assert user.GetWindowDisplayAffinity(w.HWND(hwnd), c.byref(affinity))
        assert affinity.value == 0
    finally:
        user.DestroyWindow(w.HWND(hwnd))


def test_expire_reopen_during_capture_discards_result(clock):
    @media.outside_capture
    def capture():
        media.viewer("b"*32, True)
        clock[0] += 10
        assert not media.preview_open()
        return b"private"

    with pytest.raises(PermissionError):
        capture()


def test_scheduled_refusal_reaches_scene_dialog(clock, monkeypatch):
    from backend import server
    sent = []
    monkeypatch.setattr(server, "broadcast_ui_command", lambda name, **kw: sent.append(name))
    monkeypatch.setattr(server, "_show_desktop_notification", lambda *a: None)
    monkeypatch.setattr(server, "broadcast_status", lambda *a: None)
    monkeypatch.setattr(server, "_agent_connection_context", SimpleNamespace(get=lambda: "local"))
    media.viewer("a"*32, True)
    from backend.agent_runtime import AgentRuntime, AgentRuntimeError
    runtime = AgentRuntime(str(server.DATA_DIR), str(server.DATA_DIR), engine_factory=lambda: pytest.fail("started"))
    runtime.preview_gate = media.preview_open
    with pytest.raises(AgentRuntimeError) as refusal:
        runtime.start_run("test", SimpleNamespace(is_running=True), initiator="schedule_resume")
    monkeypatch.setattr(server.run_journal, "record_refused", lambda *a: None)
    monkeypatch.setattr(server, "_send_notify_alert", lambda *a, **kw: None)
    server._note_refused_start("demo", refusal.value)
    server._schedule_resume_failed("demo", refusal.value.message, preview=refusal.value.preview_blocked)
    assert sent == ["scene_schedule_blocked"] * 2
