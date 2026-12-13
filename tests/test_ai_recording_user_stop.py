# SPDX-FileCopyrightText: 2026 ORNel
# SPDX-License-Identifier: GPL-3.0-only
"""AI가 요청한 🎥 동작 녹화도 사람이 언제든 끝낼 수 있어야 한다(2026-11-26 디버깅).

예전엔 녹화를 허락한 뒤로는 AI가 stop을 부르기 전까지 끝낼 길이 없었다:
- 화면 안내문은 '종료하려면 F8'인데 F8은 사람 엔진의 녹화만 봤다(좌표 캡처로 가서 아무 일도 안 함).
- F10의 '멈출 것이 있나'에 AI 녹화가 없어 쉬는 중으로 보고 그냥 돌아왔다.
- 🛑 전부 끊기는 AI 실행만 멈췄다.
- 15분 만료는 '마지막 입력' 기준이라 사용자가 계속 치면 끝없이 밀렸다 - AI가 대화를 끝내도 친 글자가 계속 쌓였다.
진짜 입력 훅은 열지 않는다(녹화 엔진을 '녹화 중' 표시만 켜는 가짜로 바꾼다). 실제 저장 폴더도 쓰지 않는다.
"""
import json
import os
import sys
import tempfile
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from macro_core import MacroEngine  # noqa: E402
from backend.agent_authoring import AgentAuthoringRuntime  # noqa: E402
from backend.agent_workflows import AgentWorkflowStore  # noqa: E402


class _FakeRecordingEngine(MacroEngine):
    def start_recording(self):
        self.is_recording = True
        self.recorded_steps = []
        return True

    def stop_recording(self):
        self.is_recording = False
        self._pending_record_steps = list(self.recorded_steps)
        return len(self.recorded_steps)


def _runtime(countdown=0.0):
    folder = tempfile.mkdtemp(prefix="ornel_ai_rec_stop_")
    saves = os.path.join(folder, "saves")
    os.makedirs(saves)
    source = MacroEngine()
    if not source.cycles:
        source.add_cycle()
    source.save_to_file(os.path.join(saves, "wf.json"))
    store = AgentWorkflowStore(saves, os.path.join(folder, "assets"),
                               catalog_path=os.path.join(folder, "agent_workflows.json"))
    runtime = AgentAuthoringRuntime(store, os.path.join(folder, "assets"), engine_factory=_FakeRecordingEngine)
    session = runtime.begin_recording("wf.json", 0, countdown_seconds=countdown)
    runtime.approve_recording(session["session_id"], True)
    return runtime, session["session_id"]


def _wait_state(runtime, session_id, state):
    deadline = time.time() + 3
    while time.time() < deadline:
        if runtime.get_recording(session_id)["state"] == state:
            return
        time.sleep(0.02)
    raise AssertionError(f"{state} 상태가 되지 않았다: {runtime.get_recording(session_id)['state']}")


def test_사람이_끝내면_녹화가_멈추고_저장_전_미리보기로_남는다():
    runtime, session_id = _runtime()
    _wait_state(runtime, session_id, "recording")
    engine = runtime._sessions[session_id]["engine"]
    engine.recorded_steps.append({"type": "key", "key": "a"})
    assert runtime.has_active_input_session()
    assert runtime.end_active_by_user() == "stopped"
    assert engine.is_recording is False
    assert not runtime.has_active_input_session()
    after = runtime.get_recording(session_id)
    assert after["state"] == "preview" and after["stopped_by"] == "user"
    assert runtime.end_active_by_user() is None          # 두 번 눌러도 탈 없음


def test_준비_시간_중에_끝내면_녹화를_시작하지_않는다():
    runtime, session_id = _runtime(countdown=0.3)
    assert runtime.get_recording(session_id)["state"] == "countdown"
    assert runtime.end_active_by_user() == "cancelled"
    time.sleep(0.5)
    assert runtime.get_recording(session_id)["state"] == "discarded"
    assert getattr(runtime._sessions[session_id]["engine"], "is_recording", False) is False


def test_전부_끊기는_녹화한_내용까지_버린다():
    runtime, session_id = _runtime()
    _wait_state(runtime, session_id, "recording")
    assert runtime.discard_active() is True
    assert runtime.get_recording(session_id)["state"] == "discarded"
    assert runtime._sessions[session_id]["engine"].is_recording is False
    assert runtime.discard_active() is False


def _server(monkeypatch, runtime):
    os.environ.setdefault("ORNEL_DATA_DIR", tempfile.mkdtemp(prefix="ornel_ai_rec_srv_"))
    import backend.server as server

    class _Engine:
        is_running = is_recording = _record_starting = False
        state = "IDLE"

    monkeypatch.setattr(server, "engine", _Engine())
    monkeypatch.setattr(server, "agent_runtime", None)
    monkeypatch.setattr(server, "hybrid_sessions", None)
    monkeypatch.setattr(server, "agent_authoring", runtime)
    said = []
    monkeypatch.setattr(server, "broadcast_status", said.append)
    monkeypatch.setattr(server, "broadcast_state_update", lambda *a, **k: None)
    return server, said


def test_F10은_AI_녹화를_멈출_것으로_보고_끝낸다(monkeypatch):
    runtime, session_id = _runtime()
    _wait_state(runtime, session_id, "recording")
    server, said = _server(monkeypatch, runtime)
    assert server._something_to_stop() is True           # 예전엔 False - F10이 그냥 돌아왔다
    assert server._end_agent_recording("F10") is True
    assert runtime.get_recording(session_id)["state"] == "preview"
    assert any("녹화를 끝냈습니다(F10)" in line for line in said)
    assert server._something_to_stop() is False


def test_F8과_F10_단축키가_AI_녹화를_끝내는_길을_부른다():
    src = open(os.path.join(ROOT, "backend", "server.py"), encoding="utf-8").read()
    f8 = src[src.index("    def on_f8():"):src.index("    _add_app_hotkey('f8', on_f8)")]
    assert '_end_agent_recording("F8")' in f8 and "_agent_authoring_input_active()" in f8
    f10 = src[src.index("    def on_f10():"):src.index("    def on_f9(by_extra=False):")]
    assert '_end_agent_recording("F10")' in f10
    stop_button = src[src.index("def stop_engine():"):src.index("webview_window = None", src.index("def stop_engine():"))]
    assert '_end_agent_recording("■ 정지")' in stop_button


def test_전부_끊기_버튼이_AI_녹화와_AI_브라우저_작업도_끝낸다(monkeypatch):
    runtime, session_id = _runtime()
    _wait_state(runtime, session_id, "recording")
    server, said = _server(monkeypatch, runtime)

    class _Connections:
        def disconnect_all(self):
            return {"count": 1, "failed": []}

    class _Hybrid:
        stopped = 0

        def has_active_session(self):
            return self.stopped == 0

        def stop_active(self):
            self.stopped += 1

    hybrid = _Hybrid()
    monkeypatch.setattr(server, "agent_connections", _Connections())
    monkeypatch.setattr(server, "hybrid_sessions", hybrid)

    class _Request:
        headers = {}

    monkeypatch.setattr(server, "_not_desktop_window", lambda _request: None)
    # 전부 끊기는 명령줄 열쇠를 잠그고 새로 만든다(앱 설정·열쇠 파일) - 이 시험에서는 진짜 파일을 건드리지 않게 막는다.
    monkeypatch.setattr(server, "_set_local_key", lambda **_k: None)
    monkeypatch.setattr(server, "_rotate_agent_token", lambda: None)
    result = server.disconnect_all_agent_connections(_Request())
    assert result["dropped_recording"] is True and result["stopped_browser"] is True
    assert hybrid.stopped == 1
    assert runtime.get_recording(session_id)["state"] == "discarded"
    assert any("AI 녹화" in line and "AI 브라우저 작업" in line for line in said)
    json.dumps(result)                                   # 화면으로 돌려줄 수 있는 모양
