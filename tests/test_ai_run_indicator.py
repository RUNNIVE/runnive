# SPDX-FileCopyrightText: 2026 ORNel
# SPDX-License-Identifier: GPL-3.0-only
"""AI가 이 PC를 움직이거나 화면을 볼 때 사람이 안다(4차 점검 B2).

예전엔 AI 실행 엔진이 상태 바를 강제로 숨겼고, 연결된 AI가 모든 모니터를 찍어 가도 기록·표시가 없었다.
"""
import os
from tempfile import TemporaryDirectory

import backend.server as server
from backend.agent_runtime import AgentRuntime
from tests.test_agent_runtime import _FakeRuntimeEngine, _MainEngine, _macro_data

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def _engines_from(runtime, main):
    made = []

    class _Recorder(_FakeRuntimeEngine):
        def __init__(self, *a, **kw):
            super().__init__(*a, **kw)
            made.append(self)
    runtime.engine_factory = _Recorder
    run = runtime.start_run("current", main)
    runtime.wait_for_run(run["run_id"], 2)
    return made


def test_상태_바가_연결되면_AI_실행도_띄우고_진행을_보낸다():
    shown, sent = [], []
    with TemporaryDirectory(prefix="ornel_b2_") as folder:
        runtime = AgentRuntime(folder, os.path.join(folder, "assets"))
        runtime.overlay_callbacks = {"show": lambda: shown.append(1), "hide": lambda: None,
                                     "avoid": lambda x, y: False}
        runtime.progress_broadcast = sent.append
        engines = _engines_from(runtime, _MainEngine(_macro_data()))
    eng = engines[0]
    assert eng.hide_overlay is False
    assert eng.overlay_show_callback is runtime.overlay_callbacks["show"]
    assert eng.overlay_avoid_callback is runtime.overlay_callbacks["avoid"]
    assert sent and sent[0]["cycle_name"] == "업무"       # 상태 바에도 진행이 간다


def test_상태_바가_없으면_예전처럼_숨긴다():
    with TemporaryDirectory(prefix="ornel_b2_") as folder:
        runtime = AgentRuntime(folder, os.path.join(folder, "assets"))
        engines = _engines_from(runtime, _MainEngine(_macro_data()))
    assert engines[0].hide_overlay is True


def test_실행_상태에_누가_움직이는지_담긴다():
    from macro_core import MacroEngine
    eng = MacroEngine()
    eng.run_initiator = "AI 에이전트"
    eng._report_execution_status("업무", 0, 1, "", "클릭", "", "")
    assert eng.execution_status["run_initiator"] == "AI 에이전트"


def test_AI가_화면을_보면_기록하고_알림을_남긴다(monkeypatch):
    statuses = []
    monkeypatch.setattr(server, "broadcast_status", statuses.append)
    monkeypatch.setattr(server, "_run_in_progress", lambda: True)    # 상태 바는 이미 떠 있다
    server._note_ai_screen_look(None)
    assert statuses == ["👁 연결된 AI가 화면을 봤습니다(모든 모니터)"]
    assert "모든 모니터" in server._overlay_notice_now()["text"]
    server._note_ai_screen_look({"x": 0, "y": 0, "width": 10, "height": 10})
    assert "선택한 영역" in statuses[-1]
    monkeypatch.setitem(server._AI_LOOK_NOTICE, "until", 0.0)
    assert server._overlay_notice_now() is None


def test_화면_보기_두_곳이_모두_알린다():
    src = open(os.path.join(ROOT, "backend", "server.py"), encoding="utf-8").read()
    assert src.count("_note_ai_screen_look(") == 3       # 정의 + observe + observe_checkpoint
    assert 'kind="agent_execution_status"' in src


def test_상태_바가_AI_배지와_알림_줄을_그린다():
    html = open(os.path.join(ROOT, "frontend", "overlay.html"), encoding="utf-8").read()
    js = open(os.path.join(ROOT, "frontend", "overlay.js"), encoding="utf-8").read()
    assert 'id="ai-badge"' in html and 'id="notice-label"' in html
    assert "agent_execution_status" in js and "overlay_notice" in js
    main = open(os.path.join(ROOT, "frontend", "main.js"), encoding="utf-8").read()
    assert "agent_execution_status" not in main     # 본 창은 AI 진행으로 순서도를 칠하지 않는다
