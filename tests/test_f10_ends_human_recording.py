# SPDX-FileCopyrightText: 2026 ORNel
# SPDX-License-Identifier: GPL-3.0-only
"""F10·■ 정지가 사람이 하는 🔴 녹화·좌표 잡기도 끝낸다(2026-11-28 디버깅 r26).

도움말 단축키 표: "F10 - 실행·녹화·캡처 중에만 멈추며". 실측: 정지 길은 stop_macro만 불러, 녹화·잡기는 그대로(is_recording=True,
state=WAITING_SINGLE) 둔 채 Ornel이 내린 창만 되살렸다 - 녹화 중이면 그 뒤 클릭이 Ornel 창 위에 녹화됐다.
AI가 요청한 녹화는 이미 F10으로 끝났다(test_ai_recording_user_stop). 진짜 키·훅·창은 쓰지 않는다.
"""
import ast
import os
import threading
import time

import pytest

import backend.server as server
from macro_core import MacroEngine

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def _on_f10(ns):
    src = open(os.path.join(ROOT, "backend", "server.py"), encoding="utf-8").read()
    startup = next(n for n in ast.parse(src).body
                   if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef)) and n.name == "startup_event")
    fn = next(n for n in ast.walk(startup) if isinstance(n, ast.FunctionDef) and n.name == "on_f10")
    exec(compile(ast.Module(body=[fn], type_ignores=[]), "on_f10", "exec"), ns)
    return ns["on_f10"]


@pytest.fixture
def scene(monkeypatch):
    restored = []
    for name in ("_restore_user_window", "_restore_window_after_record_cancel"):
        monkeypatch.setattr(server, name, lambda *a, **k: restored.append(1))
    for name in ("broadcast_status", "broadcast_state_update", "broadcast_ui_command"):
        monkeypatch.setattr(server, name, lambda *a, **k: None)
    for name in ("agent_runtime", "hybrid_sessions", "agent_authoring"):
        monkeypatch.setattr(server, name, None)
    monkeypatch.setattr(server, "_WINDOW_MINIMIZED_BY_ORNEL", True)

    def make(state):
        engine = MacroEngine()
        engine.update_status = lambda *_: None
        engine.is_recording = state == "RECORDING"
        engine.state = state
        monkeypatch.setattr(server, "engine", engine)
        return engine
    return make


def _press_f10():
    ns = dict(vars(server))
    ns["_f10_stopping"] = threading.Event()
    _on_f10(ns)()
    deadline = time.time() + 3
    while ns["_f10_stopping"].is_set() and time.time() < deadline:
        time.sleep(0.02)


@pytest.mark.parametrize("state", ["RECORDING", "WAITING_SINGLE", "WAITING_MULTI", "WAITING_KEY"])
@pytest.mark.parametrize("press", ["F10", "■ 정지"])
def test_정지는_녹화와_좌표_잡기도_끝낸다(scene, state, press):
    engine = scene(state)
    if press == "F10":
        _press_f10()
    else:
        server.stop_engine()
    assert not engine.is_recording and engine.state == "IDLE", (press, state, engine.state)


def test_stop_observed_during_recording_cannot_toggle_a_finished_session_back_on(scene, monkeypatch):
    engine = scene("RECORDING")
    toggled = []

    class FinishedBeforeLock:
        def __enter__(self):
            engine.is_recording = False
            engine.state = "IDLE"

        def __exit__(self, *_args):
            pass

    monkeypatch.setattr(server, "_RUN_START_LOCK", FinishedBeforeLock())
    monkeypatch.setattr(server, "_toggle_record_locked", lambda: toggled.append(engine.is_recording))
    assert server._end_human_input_session("synthetic stop") is None
    assert not toggled


def test_recording_is_published_before_other_commands_can_observe_start_lock_release(scene, monkeypatch):
    engine = scene("IDLE")
    engine.state = "RECORDING"
    engine.record_countdown_sec = 0
    engine._record_starting = True
    cancel_event = threading.Event()
    engine._record_cancel_event = cancel_event
    boundaries = []

    def start_recording():
        engine.is_recording = True
        return True

    class ObserveFirstRelease:
        def __enter__(self):
            pass

        def __exit__(self, *_args):
            if not boundaries:
                boundaries.append((engine._record_starting, server._cancel_recording_start()))

    monkeypatch.setattr(engine, "start_recording", start_recording)
    monkeypatch.setattr(server, "_RUN_START_LOCK", ObserveFirstRelease())
    server._begin_record_after_countdown(cancel_event)

    assert boundaries == [(False, False)]
    assert engine.is_recording and not cancel_event.is_set()


def test_쉬는_중_F10은_여전히_아무것도_안_한다(scene):
    engine = scene("IDLE")
    called = []
    engine.stop_macro = lambda: called.append(1)
    _press_f10()
    assert not called
