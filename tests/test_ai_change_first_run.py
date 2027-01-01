# SPDX-FileCopyrightText: 2026 ORNel
# SPDX-License-Identifier: GPL-3.0-only
"""🤖 오토 모드에서 AI가 바꾼 매크로를 사람이 처음 ▶할 때 한 번 보여 준다(개선_계획_4차.md A1 남은 것).

직접 승인 모드는 허락 창에서 이미 봤다. 오토 모드는 묻지 않고 저장하므로, 다음 날 사람이 ▶를 누르면 AI가 넣은
단계가 아무 확인 없이 돌았다. 이제 그 파일을 처음 돌릴 때 무엇이 바뀌었는지 보여 주고 [확인했고 실행]을 받는다.
"""
import json
import os
import sys
import types

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

import pytest

STEPS = [{"do": "key", "key": "enter"}]


@pytest.fixture()
def env(monkeypatch, tmp_path):
    import backend.server as server
    from backend.agent_workflows import AgentWorkflowStore
    saves = tmp_path / "saves"
    saves.mkdir()
    store = AgentWorkflowStore(str(saves), str(tmp_path / "assets"))
    monkeypatch.setattr(server, "SAVES_DIR", str(saves))
    monkeypatch.setattr(server, "AI_UNSEEN_CHANGES_PATH", str(saves / "ai_changes_unseen.json"))
    monkeypatch.setattr(server, "workflow_store", store)
    monkeypatch.setattr(server, "broadcast_status", lambda *a, **k: None)
    monkeypatch.setattr(server, "_agent_write_mode", lambda: "auto")
    monkeypatch.setattr(server, "engine", types.SimpleNamespace(is_running=False, macro_name=""))
    monkeypatch.setitem(server._OPENED_FILE, "name", None)
    monkeypatch.setitem(server._OPENED_FILE, "sha", None)
    door = server._agent_write_door.set(True)
    conn = server._agent_connection_context.set("Claude")
    try:
        yield server, store, saves
    finally:
        server._agent_connection_context.reset(conn)
        server._agent_write_door.reset(door)


def _ai_create(server, name="정산", steps=STEPS, **kw):
    return server.agent_save_simple_workflow(server.AgentSimpleWorkflowSaveRequest(name=name, steps=steps, **kw))


def test_오토로_AI가_만들면_처음_실행_때_보여줄_것을_남긴다(env):
    server, _store, saves = env
    _ai_create(server)
    data = json.loads((saves / "ai_changes_unseen.json").read_text(encoding="utf-8"))
    change = data["정산.ams"]["changes"][0]
    assert change["connection"] == "Claude" and change["lines"] and change["sha"]


def test_처음_실행은_바뀐_내용을_보여_주고_확인하면_다시_묻지_않는다(env, monkeypatch):
    server, _store, saves = env
    _ai_create(server)
    server._remember_opened_file("정산.ams")          # 사람이 연다
    monkeypatch.setattr(server, "engine", types.SimpleNamespace(is_running=False))
    first = server.start_engine(server.EngineStartRequest())
    body = json.loads(first.body.decode("utf-8"))
    assert first.status_code == 409 and body["reason"] == "ai_change_unseen"
    assert body["changes"][0]["connection"] == "Claude"
    # 확인했다고 하면 표시를 지운다(시작 자체는 이 시험에서 막는다 - 엔진을 실제로 돌리지 않게)
    monkeypatch.setattr(server, "_auxiliary_input_conflict", lambda: None)
    server._mark_ai_change_seen("정산.ams", server._OPENED_FILE["sha"])
    assert server._ai_changes_unseen("정산.ams", server._OPENED_FILE["sha"]) == []


def test_리허설은_묻지_않는다(env):
    server, _store, _saves = env
    _ai_create(server)
    server._remember_opened_file("정산.ams")
    assert server._ai_changes_unseen("정산.ams", server._OPENED_FILE["sha"])
    import inspect
    src = inspect.getsource(server.start_engine)
    assert "if not req.dry_run:" in src and "ai_change_seen" in src


def test_연_뒤에_AI가_또_바꾸면_지금_실린_내용까지만_보여준다(env):
    server, store, _saves = env
    _ai_create(server)
    server._remember_opened_file("정산.ams")
    loaded_sha = server._OPENED_FILE["sha"]
    fp = store.get_source("정산.ams")["fingerprint"]
    _ai_create(server, steps=[{"do": "key", "key": "tab"}], overwrite=True, expected_fingerprint=fp)
    assert len(server._ai_changes_unseen("정산.ams")) == 2
    assert len(server._ai_changes_unseen("정산.ams", loaded_sha)) == 1
    server._mark_ai_change_seen("정산.ams", loaded_sha)
    assert len(server._ai_changes_unseen("정산.ams")) == 1     # 두 번째 변경은 다시 열어 돌릴 때 보인다


def test_사람이_저장하면_기록이_끝난다(env):
    server, _store, _saves = env
    _ai_create(server)
    server._mark_ai_change_seen("정산.ams")
    assert server._ai_changes_unseen("정산.ams") == []
    import inspect
    assert "_mark_ai_change_seen(filename)" in inspect.getsource(server.save_macro)
    assert "_mark_ai_change_seen(fname)" in inspect.getsource(server.export_script_to_file)


def test_직접_승인으로_허락한_것은_남기지_않는다(env, monkeypatch):
    server, _store, saves = env
    monkeypatch.setattr(server, "_agent_write_mode", lambda: "approve")
    from backend.agent_write_approvals import AgentWriteApprovalStore
    monkeypatch.setattr(server, "agent_write_approvals", AgentWriteApprovalStore())
    monkeypatch.setattr(server.app_notifier, "show_approval_notice", lambda *a, **k: None)
    _ai_create(server)
    assert not (saves / "ai_changes_unseen.json").exists()


def test_단축키로는_확인_전까지_시작하지_않는다(env, monkeypatch):
    server, _store, _saves = env
    _ai_create(server)
    said = []
    monkeypatch.setattr(server, "broadcast_status", said.append)
    monkeypatch.setattr(server, "window_hidden_from_user", False)
    started = []

    class _Runtime:
        def has_active_run(self):
            return False

        def start_run(self, *a, **k):
            started.append(a)
    monkeypatch.setattr(server, "agent_runtime", _Runtime())
    monkeypatch.setattr(server, "engine", types.SimpleNamespace(is_running=False))
    server._start_hotkey_macro("정산.ams", "ctrl+alt+1")
    assert started == [] and "AI가 변경한 뒤" in said[-1]


def test_화면_문구():
    js = open(os.path.join(ROOT, "frontend", "main.js"), encoding="utf-8").read()
    assert "ai_change_unseen" in js and "확인했고 실행" in js
    html = open(os.path.join(ROOT, "frontend", "index.html"), encoding="utf-8").read()
    assert '처음 <span class="ui-icon ui-icon-play" aria-hidden="true"></span>로 실행할 때' in html   # ▶는 아이콘(2026-12-17)
