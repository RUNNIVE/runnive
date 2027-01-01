# SPDX-FileCopyrightText: 2026 ORNel
# SPDX-License-Identifier: GPL-3.0-only
"""AI가 요청한 🎥 동작 녹화도 Pause로 잠깐 멈춘다(2026-11-26 디버깅).

실측: Pause 키(와 ⏸ 단추가 쓰는 /api/engine/toggle_pause)는 AI 실행 아니면 사람 엔진만 봤다. AI가 요청한 녹화는 따로 만든
녹화 엔진에서 돌아 사람 엔진은 '쉬는 중'이라, Pause를 눌러도 아무 일도 없었다 - 화면 위 안내는 사람 녹화와 똑같은 빨간
'녹화 중'이고 도움말은 "녹화 도중 Pause = 기록만 잠깐 멈춤"이라, 멈춘 줄 알고 친 글자·클릭이 그대로 녹화에 남았다.
멈춘 동안은 화면 위 안내도 '잠시 멈춤'으로 바뀐다(창이 내려가 있어 그것만 보인다 - 사람 녹화도 같다).
진짜 입력 훅은 열지 않는다. 실제 저장 폴더도 쓰지 않는다.
"""
import os
import sys
import tempfile
import time

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from macro_core import MacroEngine  # noqa: E402
from backend.agent_authoring import AgentAuthoringRuntime  # noqa: E402
from backend.agent_workflows import AgentWorkflowStore  # noqa: E402


class _Overlay:
    def __init__(self):
        self.prompts = []

    def set_prompt(self, text):
        self.prompts.append(text)


class _FakeRecordingEngine(MacroEngine):
    def start_recording(self):
        self.is_recording = True
        self.recording_paused = False
        self.recorded_steps = []
        self._recording_overlay = _Overlay()
        return True

    def stop_recording(self):
        self.is_recording = False
        self._pending_record_steps = list(self.recorded_steps)
        return len(self.recorded_steps)


def _runtime():
    folder = tempfile.mkdtemp(prefix="ornel_ai_rec_pause_")
    saves = os.path.join(folder, "saves")
    os.makedirs(saves)
    source = MacroEngine()
    if not source.cycles:
        source.add_cycle()
    source.save_to_file(os.path.join(saves, "wf.json"))
    store = AgentWorkflowStore(saves, os.path.join(folder, "assets"),
                               catalog_path=os.path.join(folder, "agent_workflows.json"))
    runtime = AgentAuthoringRuntime(store, os.path.join(folder, "assets"), engine_factory=_FakeRecordingEngine)
    session = runtime.begin_recording("wf.json", 0, countdown_seconds=0.0)
    runtime.approve_recording(session["session_id"], True)
    deadline = time.time() + 3
    while runtime.get_recording(session["session_id"])["state"] != "recording":
        assert time.time() < deadline, "녹화가 시작되지 않았다"
        time.sleep(0.02)
    return runtime, session["session_id"]


class _HumanEngine:
    """사람 엔진 - AI 녹화 중엔 쉬고 있다."""
    is_running = False
    is_recording = False
    is_paused = False
    recording_paused = False

    def __init__(self):
        self.toggled = 0

    def toggle_pause(self):
        self.toggled += 1
        return False


@pytest.fixture
def server(monkeypatch):
    import backend.server as server
    said = []
    monkeypatch.setattr(server, "broadcast_status", said.append)
    monkeypatch.setattr(server, "broadcast_state_update", lambda *a, **k: None)
    monkeypatch.setattr(server, "agent_runtime", None)
    human = _HumanEngine()
    monkeypatch.setattr(server, "engine", human)
    return server, said, human


def test_Pause를_누르면_AI_녹화가_잠깐_멈추고_다시_누르면_이어진다(server, monkeypatch):
    srv, said, human = server
    runtime, session_id = _runtime()
    monkeypatch.setattr(srv, "agent_authoring", runtime, raising=False)
    rec = runtime._sessions[session_id]["engine"]

    result = srv.toggle_pause_engine()          # ⏸ 단추·Pause 키가 쓰는 한 길
    assert rec.recording_paused is True, "Pause를 눌렀는데 AI 녹화가 계속 기록한다"
    assert result["status"] == "ok" and result["is_paused"] is True
    assert runtime.get_recording(session_id)["recording_paused"] is True     # AI도 멈춘 줄 안다
    assert any("정지했" in line and "기록되지 않습니다" in line for line in said), said
    assert rec._recording_overlay.prompts and "정지" in rec._recording_overlay.prompts[-1]
    assert human.toggled == 0

    srv.toggle_pause_engine()
    assert rec.recording_paused is False
    assert runtime.get_recording(session_id)["recording_paused"] is False
    assert "녹화 중" in rec._recording_overlay.prompts[-1]


def test_멈춘_채로도_F8로_끝낼_수_있다(server, monkeypatch):
    srv, said, human = server
    runtime, session_id = _runtime()
    monkeypatch.setattr(srv, "agent_authoring", runtime, raising=False)
    srv.toggle_pause_engine()
    assert runtime.end_active_by_user() == "stopped"
    assert runtime.toggle_pause_active() is None       # 끝난 뒤 Pause는 탈 없음


def test_AI_녹화가_없으면_예전처럼_사람_엔진으로(server, monkeypatch):
    srv, said, human = server
    monkeypatch.setattr(srv, "agent_authoring", None, raising=False)
    srv.toggle_pause_engine()
    assert human.toggled == 1


def test_human_recording_pause_reports_and_publishes_the_recording_state(server, monkeypatch):
    srv, _, _ = server
    engine = MacroEngine(update_status_callback=lambda _message: None)
    engine.is_recording = True
    engine.state = "RECORDING"
    engine.recorded_steps = []
    monkeypatch.setattr(srv, "engine", engine)
    monkeypatch.setattr(srv, "agent_authoring", None, raising=False)
    published = []
    monkeypatch.setattr(srv, "broadcast_state_update", lambda: published.append(engine.recording_paused))

    paused = srv.toggle_pause_engine()
    resumed = srv.toggle_pause_engine()

    assert paused == {"status": "ok", "is_paused": True}
    assert resumed == {"status": "ok", "is_paused": False}
    assert published == [True, False]


def test_recording_elapsed_time_freezes_and_excludes_each_pause(server, monkeypatch):
    import keyboard
    import mouse
    from backend import recording_overlay

    srv, _, _ = server
    engine = MacroEngine(update_status_callback=lambda _message: None)
    monkeypatch.setattr(srv, "engine", engine)
    monkeypatch.setattr(srv, "agent_authoring", None, raising=False)
    monkeypatch.setattr(recording_overlay, "RecordingOverlay", lambda _prompt: None)
    for hooks in (keyboard, mouse):
        monkeypatch.setattr(hooks, "hook", lambda _callback: object())
        monkeypatch.setattr(hooks, "unhook", lambda _handler: None)

    now = 100.0
    wall_shift = 0.0
    monkeypatch.setattr(time, "monotonic", lambda: now)
    monkeypatch.setattr(time, "time", lambda: now + wall_shift)

    def progress():
        state = srv.get_full_state()
        return state["recording_paused"], state["recording_elapsed_sec"]

    assert progress() == (False, 0.0)
    assert engine.start_recording()
    now = 104.0
    assert progress() == (False, 4.0)
    assert srv.toggle_pause_engine()["is_paused"] is True
    now = 114.0
    assert progress() == (True, 4.0)

    assert srv.toggle_pause_engine()["is_paused"] is False
    now = 117.0
    wall_shift = -2_000.0
    assert progress() == (False, 7.0)
    assert srv.toggle_pause_engine()["is_paused"] is True
    now = 137.0
    assert progress() == (True, 7.0)
    assert srv.toggle_pause_engine()["is_paused"] is False
    now = 139.0
    assert progress() == (False, 9.0)

    engine.stop_recording()
    assert progress() == (False, 0.0)
    assert engine.start_recording()
    assert progress() == (False, 0.0)
    engine.stop_recording()


def test_사람_녹화를_멈추면_화면_위_안내도_바뀐다():
    eng = MacroEngine()
    eng.is_recording = True
    eng.recording_paused = False
    eng.recorded_steps = []
    eng._recording_overlay = _Overlay()
    assert eng.toggle_recording_pause() is True
    assert "정지" in eng._recording_overlay.prompts[-1] and "Pause" in eng._recording_overlay.prompts[-1]
    eng.toggle_recording_pause()
    assert "F8" in eng._recording_overlay.prompts[-1]
