# SPDX-FileCopyrightText: 2026 ORNel
# SPDX-License-Identifier: GPL-3.0-only
"""라운드 9: 한 번에 하나만 마우스·키보드를 쓴다.

실측(2026-11-05):
  - ⏰ AI 이어가기가 남의 창에 글을 넣는 동안(창을 앞으로 가져와 붙여넣고 Enter) 어떤 시작도 그것을 '입력을 쓰는 중'으로
    보지 않았다 - 같은 시각의 ▶·단축키·예약 작업이 시작해 겹쳐 칠 수 있었다. 보내도 되는지 확인만 하고
    잡지 않아, 확인과 붙여넣기 사이도 비어 있었다.
  - ⌨ 매크로 단축키는 좌표 편집기·화면 영역 선택·로그인 Edge 창을 보지 않아, 편집기를 연 채 누르면 매크로가 시작했다.
"""
import os
import tempfile
import threading
from datetime import datetime

import pytest

from backend.prompt_scheduler import PromptScheduler, PromptScheduleStore


def _store():
    store = PromptScheduleStore(os.path.join(tempfile.mkdtemp(prefix="ornel_owner_"), "s.json"))
    return store, store.create({"name": "이어가기", "time": "00:03", "window_title": "메모장", "text": "이어서"})


@pytest.mark.parametrize("sender_breaks", [False, True])
def test_보내기를_잡았으면_끝나면_언제나_놓는다(sender_breaks):
    store, schedule = _store()
    held, released = [], []

    def sender(**_kw):
        assert held == ["잡음"] and released == [], "잡지 않고 쳤다"
        if sender_breaks:
            raise RuntimeError("창을 앞으로 못 가져옴")
        return {"sent": True}
    scheduler = PromptScheduler(store, sender=sender, busy_callback=lambda: held.append("잡음"),
                                release_callback=lambda: released.append("놓음"),
                                now_callback=lambda: datetime(2026, 9, 13, 0, 3, 5))
    scheduler.fire(schedule)
    assert released == ["놓음"]


def test_바빠서_못_잡았으면_놓지도_않는다():
    store, schedule = _store()
    released = []
    scheduler = PromptScheduler(store, sender=lambda **_: {"sent": True}, busy_callback=lambda: "매크로 실행 중",
                                release_callback=lambda: released.append("놓음"))
    assert scheduler.fire(schedule)["result"] == "skipped_busy" and released == []


@pytest.fixture
def server(monkeypatch):
    import backend.server as server
    said = []
    monkeypatch.setattr(server, "broadcast_status", said.append)
    monkeypatch.setattr(server, "broadcast_state_update", lambda *a, **k: None)
    server._said = said
    yield server
    server._PROMPT_SEND_ACTIVE.clear()


def test_이어가기_글을_넣는_동안은_다른_시작이_비켜_선다(server, monkeypatch):
    inside, release = threading.Event(), threading.Event()

    def slow_sender(**_kw):
        inside.set()
        release.wait(5)
        return {"sent": True}
    monkeypatch.setattr(server.prompt_scheduler, "sender", slow_sender)
    monkeypatch.setattr(server.prompt_schedules, "note_result", lambda *a, **k: None)
    thread = threading.Thread(target=lambda: server.prompt_scheduler.fire(
        {"id": "x", "name": "이어가기", "window_title": "메모장", "text": "이어서"}))
    thread.start()
    assert inside.wait(5)
    try:
        assert (server._auxiliary_input_conflict() or [None])[0] == "prompt_sending"      # ▶·AI·중앙·녹화가 본다
        assert (server._input_owner_conflict() or [None])[0] == "prompt_sending"          # 캡처·편집기·AI 녹화가 본다
    finally:
        release.set()
        thread.join(5)
    assert server._auxiliary_input_conflict() is None and server._input_owner_conflict() is None


class _Runtime:
    def __init__(self):
        self.started = []

    def has_active_run(self):
        return False

    def start_run(self, macro, _engine, **_kw):
        self.started.append(macro)
        return {}


@pytest.mark.parametrize("busy", ["editor", "screen_capture", "prompt_send"])
def test_단축키도_다른_입력_세션이_있으면_시작하지_않는다(server, monkeypatch, busy):
    runtime = _Runtime()
    monkeypatch.setattr(server, "agent_runtime", runtime)
    monkeypatch.setattr(server, "_agent_runtime_or_error", lambda: runtime)
    monkeypatch.setattr(server, "_ai_changes_unseen", lambda *_a: [])
    monkeypatch.setattr(server, "window_hidden_from_user", False)
    if busy == "editor":
        monkeypatch.setattr(server, "editor_active", True, raising=False)
    elif busy == "screen_capture":
        server._SCREEN_CAPTURE_ACTIVE.set()
    else:
        server._PROMPT_SEND_ACTIVE.set()
    try:
        server._start_hotkey_macro("업무.json", "ctrl+alt+1")
    finally:
        server._SCREEN_CAPTURE_ACTIVE.clear()
        server._PROMPT_SEND_ACTIVE.clear()
    assert runtime.started == [], f"{busy} 중에 단축키가 매크로를 시작했다"
    assert "시작하지 않았습니다" in server._said[-1]


def test_아무것도_없으면_단축키는_시작한다(server, monkeypatch):
    runtime = _Runtime()
    monkeypatch.setattr(server, "agent_runtime", runtime)
    monkeypatch.setattr(server, "_agent_runtime_or_error", lambda: runtime)
    monkeypatch.setattr(server, "_ai_changes_unseen", lambda *_a: [])
    monkeypatch.setattr(server, "window_hidden_from_user", False)
    monkeypatch.setattr(server, "editor_active", False, raising=False)
    server._start_hotkey_macro("업무.json", "ctrl+alt+1")
    assert runtime.started == ["업무.json"]
