# SPDX-FileCopyrightText: 2026 ORNel
# SPDX-License-Identifier: GPL-3.0-only
"""라운드 5: 저장한 자격증명(${비밀:이름})의 값은 AI에게 가는 실행 기록과 화면의 실패 카드에 남지 않는다.

엔진은 '알림' 문구와 실패 자세히('없는 프로그램 실행'의 경로, 명령, 파일 경로)에 펼친 값을 그대로 쓴다. 사람 실행은
서버가 상태줄·실패 자료 파일·원격 알림·실행 일지에서 가렸지만, 두 출구가 빠져 있었다(실측):
  - AI가 시작한 실행의 기록(AgentRuntime) - 실행이 실패하면 기본 읽기(compact)로도 AI에게 비밀번호가 갔다.
  - 화면의 실패 카드(WebSocket execution_failure)와 다시 읽기(/api/engine/failure).
"""
import json
import os
import tempfile
import time

import pytest

from backend.agent_runtime import AgentRuntime
from backend.credentials import _scrub_value
from macro_core import MacroEngine

SECRET = "S3cret-pw!"


class _Main:
    is_running = False
    is_recording = False


def _workflow():
    return {
        "schema_version": 1,
        "actions": {
            "a1": {"id": "a1", "name": "알림", "type": "notify", "message": "암호는 ${비밀:사내}",
                   "remote": False, "coords": []},
            "a2": {"id": "a2", "name": "없는 프로그램", "type": "launch",
                   "path": "C:/없는폴더_ornel_test/${비밀:사내}.exe", "coords": []},
            "a3": {"id": "a3", "name": "반드시 닫기", "type": "close_window", "on_error": "stop", "coords": []},
        },
        "action_order": ["a1", "a2", "a3"],
        "cycles": [{"name": "업무", "actions": [{"action_id": a} for a in ("a1", "a2", "a3")]}],
        "conditions": [], "variables": {}, "variable_initial": {},
        "global_sequence": [{"type": "cycle", "cycle_index": 0}], "global_cycles": [],
        "global_cycle_order": "1", "global_loop_mode": "count", "global_loop_count": 1,
        "global_loop_duration": 60, "global_loop_duration_unit": "s",
    }


def _run_ai(scrub):
    folder = tempfile.mkdtemp(prefix="ornel_secret_")
    with open(os.path.join(folder, "업무.json"), "w", encoding="utf-8") as handle:
        json.dump(_workflow(), handle, ensure_ascii=False)
    runtime = AgentRuntime(folder, os.path.join(folder, "script_assets"), engine_factory=MacroEngine)
    runtime.scrub = scrub
    runtime.secret_resolver = lambda text: text.replace("${비밀:사내}", SECRET)
    run = runtime.start_run("업무.json", _Main())
    run_id = run.get("run_id")
    for _ in range(150):
        if runtime.get_run(run_id).get("status") not in ("running", "starting", "queued"):
            break
        time.sleep(0.1)
    return runtime, run_id


def test_AI_실행_기록에는_자격증명_값이_없다():
    runtime, run_id = _run_ai(lambda value: _scrub_value(value, [SECRET]))
    for detail in ("compact", "full"):
        got = runtime.get_run(run_id, 80, detail)
        assert got["status"] == "failed"
        text = json.dumps(got, ensure_ascii=False, default=str)
        assert SECRET not in text, detail
        assert "●" in text or "${비밀:사내}" in text        # 무엇이 있었는지는 보인다(값만 가린다)


def test_가리기가_없으면_자격증명을_풀지_않는다():
    """서버가 scrub을 연결하지 않은 채 secret_resolver만 주면 - 풀 수는 있는데 가릴 수 없는 상태 - 풀지 않는다."""
    runtime, run_id = _run_ai(None)
    text = json.dumps(runtime.get_run(run_id, 80, "full"), ensure_ascii=False, default=str)
    assert SECRET not in text and "${비밀:사내}" in text


def test_가리다_터지면_글_기록을_빼고_보낸다():
    runtime = AgentRuntime(".", ".", engine_factory=MacroEngine)

    def broken(_value):
        raise RuntimeError("자격증명 파일을 읽지 못함")
    runtime.scrub = broken
    record = {"run_id": "r", "status": "failed", "last_message": SECRET, "logs": [{"message": SECRET}],
              "failure": {"detail": SECRET}}
    public = runtime._public(record)
    assert SECRET not in json.dumps(public, ensure_ascii=False)
    assert public["status"] == "failed"


# ---------------------------------------------------------------- 화면의 실패 카드

@pytest.fixture
def server_scrubbing(monkeypatch):
    import backend.server as server
    monkeypatch.setattr(server.credentials, "scrub", lambda value, **_k: _scrub_value(value, [SECRET]))
    return server


def test_실패_카드는_가린_내용으로_화면에_간다(server_scrubbing, monkeypatch):
    server = server_scrubbing
    sent = []

    class _Socket:
        def send_text(self, payload):
            sent.append(payload)

    class _Future:
        def add_done_callback(self, _fn):
            pass

    monkeypatch.setattr(server, "_loop", object())
    monkeypatch.setattr(server, "active_websockets", [_Socket()])
    monkeypatch.setattr(server.asyncio, "run_coroutine_threadsafe", lambda _coro, _loop: _Future())
    server.broadcast_execution_failure({"dry_run": True, "why": "실행 실패",
                                        "detail": f"C:/없는폴더/{SECRET}.exe"})
    assert sent and SECRET not in sent[0] and "C:/없는폴더/" in sent[0]


def test_마지막_실패_다시_읽기도_가린다(server_scrubbing, monkeypatch):
    server = server_scrubbing
    fake = type("E", (), {"last_failure": {"why": "명령 실패", "detail": f"echo {SECRET}"}})()
    monkeypatch.setattr(server, "engine", fake)
    got = server.get_last_failure()
    assert SECRET not in json.dumps(got, ensure_ascii=False) and "echo" in got["failure"]["detail"]
