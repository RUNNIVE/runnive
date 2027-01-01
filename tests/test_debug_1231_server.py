# SPDX-FileCopyrightText: 2026 ORNel
# SPDX-License-Identifier: GPL-3.0-only
"""서버·저장 디버깅(2026-12-31): 예약 중복 전송, 남아 있던 매크로 이름, 앱 파일 이름, 보안 키 삭제, BOM, 거짓 변경 안내 등."""
import ast
import inspect
import json
import os
import time
from datetime import datetime

import pytest

import backend.server as server
from backend import data_backup
from backend.agent_workflows import AgentWorkflowStore, WorkflowStoreError
from backend.credentials import CredentialError, CredentialStore
from backend.prompt_scheduler import PromptScheduler, PromptScheduleError, PromptScheduleStore
from macro_core import MacroEngine

CLICK = {"id": "a1", "name": "클릭", "type": "single", "coords": [[1, 2]], "loop_mode": "count", "loop_count": 1}


@pytest.fixture
def srv(tmp_path, monkeypatch):
    saves = tmp_path / "saves"
    saves.mkdir()
    engine = MacroEngine()
    engine.update_status = lambda message: None
    for name, value in {"SAVES_DIR": str(saves), "RECENT_FILES_PATH": str(saves / "recent_files.json"),
                        "SCRIPT_ASSETS_DIR": str(saves / "assets"), "AUTOSAVE_PATH": str(saves / "_autosave.json"),
                        "AI_UNSEEN_CHANGES_PATH": str(tmp_path / "unseen.json"), "DATA_DIR": str(tmp_path),
                        "workflow_store": None, "engine": engine}.items():
        monkeypatch.setattr(server, name, value)
    monkeypatch.setattr(server.workflow_versions, "root", str(tmp_path / "versions"), raising=False)
    monkeypatch.setattr(server, "broadcast_status", lambda *a, **k: None)
    monkeypatch.setattr(server, "broadcast_state_update", lambda *a, **k: None)
    monkeypatch.setattr(server, "_not_desktop_window", lambda request: None)
    monkeypatch.setitem(server._OPENED_FILE, "name", None)
    monkeypatch.setitem(server._OPENED_FILE, "sha", None)
    monkeypatch.setattr(server, "_undo_loose_pending", None)
    server.undo_history.clear()
    yield server
    server.undo_history.clear()


def _put(srv, name="클릭"):
    srv.engine.actions = {"a1": dict(CLICK, name=name)}
    srv.engine.action_order = ["a1"]
    srv.engine.cycles[0]["actions"] = [{"action_id": "a1"}]


def _save(srv, name):
    return srv.save_macro(srv.SaveRequest(filename=name))


# ── 1·6·① 프롬프트 예약 ────────────────────────────────────────────────
BASE = {"name": "새벽", "kind": "prime", "time": "03:03", "repeat": "daily", "window_title": "Codex", "text": "안녕"}


def _scheduler(store, sent, via):
    now = datetime.now().replace(hour=3, minute=3, second=10, microsecond=0)
    made = PromptScheduler(store, now_callback=lambda: now, sender=lambda **k: sent.append(k) or {"sent": True},
                           terminal_sender=lambda schedule, job: sent.append(schedule) or "끝")
    made._set_awake = lambda on: None
    return made


def _finish(scheduler):
    end = time.time() + 5
    while scheduler.running_ids() and time.time() < end:
        time.sleep(0.01)
    assert not scheduler.running_ids()


def _old(store):
    """어제 만든 예약으로 - 방금 만든 예약의 지난 시각은 원래 보내지 않는다."""
    store._cache = [dict(item, armed_at=1.0, created_at=1.0) for item in store.list()]
    store._save_unlocked(store._cache)


@pytest.mark.parametrize("via", ["window", "codex_cli"])
def test_보낸_뒤_바로_다시_켜도_한_번만_보낸다(tmp_path, via):
    path, sent = str(tmp_path / "s.json"), []
    store = PromptScheduleStore(path)
    store.create(dict(BASE, via=via))
    _old(store)
    for _restart in range(2):
        scheduler = _scheduler(PromptScheduleStore(path), sent, via)
        scheduler.tick()
        _finish(scheduler)
    assert len(sent) == 1
    assert PromptScheduleStore(path).list()[0]["last_result"] == "sent"


@pytest.mark.parametrize("via", ["window", "codex_cli"])
def test_보낸_기록을_남기지_못하면_보내지_않는다(tmp_path, monkeypatch, via):
    sent = []
    store = PromptScheduleStore(str(tmp_path / "s.json"))
    store.create(dict(BASE, via=via))
    _old(store)
    scheduler = _scheduler(store, sent, via)

    def full(schedules):
        raise OSError(28, "No space left on device")
    monkeypatch.setattr(store, "_save_unlocked", full)
    assert scheduler.tick()[0]["result"] == "failed"
    assert not sent and not scheduler.running_ids()


def test_터미널_길은_회차와_실행_중을_한_번에_저장한다(tmp_path, monkeypatch):
    """따로 저장하면 둘째만 실패했을 때 보내지 않았는데 목록에는 어제의 '전송됨'이 남는다."""
    store, saves, sent = PromptScheduleStore(str(tmp_path / "s.json")), [], []
    store.create(dict(BASE, via="codex_cli"))
    _old(store)
    real = store._save_unlocked
    monkeypatch.setattr(store, "_save_unlocked", lambda items: (saves.append(dict(items[0])), real(items)))
    scheduler = _scheduler(store, sent, "codex_cli")
    scheduler.tick()
    _finish(scheduler)
    assert saves[0]["last_result"] == "running" and saves[0]["handled_occurrence"] and len(sent) == 1


def test_꺼_둔_예약을_고쳐도_켜지지_않고_켜기_끄기는_따로_한다(tmp_path):
    store = PromptScheduleStore(str(tmp_path / "s.json"))
    made = store.create(server.PromptScheduleRequest(**BASE).model_dump())
    assert made["enabled"] is True
    assert store.set_enabled(made["id"], False)["enabled"] is False
    changed = store.update(made["id"], server.PromptScheduleRequest(**dict(BASE, time="04:04")).model_dump())
    assert changed["time"] == "04:04" and changed["enabled"] is False
    before = changed["armed_at"]
    on = store.set_enabled(made["id"], True)
    assert on["enabled"] is True and on["armed_at"] >= before
    with pytest.raises(PromptScheduleError):
        store.set_enabled("없음", True)


def test_작업_폴더가_없어진_예약도_끌_수_있다(tmp_path):
    folder = tmp_path / "일"
    folder.mkdir()
    store = PromptScheduleStore(str(tmp_path / "s.json"))
    made = store.create(dict(BASE, kind="prompt", via="codex_cli", folder=str(folder)))
    folder.rmdir()
    assert store.set_enabled(made["id"], False)["enabled"] is False


def test_예약_주소는_모두_앱_창에서만_받는다():
    posts = [node for node in ast.walk(ast.parse(inspect.getsource(server))) if isinstance(node, ast.FunctionDef)
             and any(ast.unparse(d).startswith("app.post('/api/prompt-schedules") for d in node.decorator_list)]
    assert len(posts) == 6
    assert not [node.name for node in posts if "_not_desktop_window(request)" not in ast.unparse(node)]


# ── 2 매크로 이름 ─────────────────────────────────────────────────────
def test_새_매크로와_복구는_앞_매크로의_이름과_실패를_남기지_않는다(srv):
    _put(srv)
    assert _save(srv, "정산")["status"] == "saved"
    assert srv.engine.macro_name == "정산"
    srv.engine.last_failure = {"macro_name": "정산", "why": "x"}
    srv.new_macro()
    assert srv.engine.macro_name == "" and srv.engine.last_failure is None
    # 자동 저장본 복구
    _put(srv, "살릴 것")
    srv.engine.save_to_file(srv._previous_autosave_path())
    srv.load_macro(srv.SaveRequest(filename="정산"))
    assert srv.autosave_recover()["status"] == "recovered"
    assert srv._OPENED_FILE["name"] is None and srv.engine.macro_name == ""
    assert srv.engine.is_dirty()


@pytest.mark.parametrize("name", ["출근", "출근.ams"])
def test_저장하면_매크로_이름도_그_파일_이름이다(srv, name):
    _put(srv)
    _save(srv, "정산")
    assert _save(srv, name)["status"] == "saved"
    assert srv.engine.macro_name == "출근"


def test_열린_파일과_매크로_이름은_한_곳에서만_바꾼다():
    """따로 적는 자리가 생기면 또 한쪽을 잊는다. 되돌리기는 그때의 두 값을 함께 되돌린다."""
    found = {node.name for node in ast.walk(ast.parse(inspect.getsource(server)))
             if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef))
             and ("engine.macro_name = " in ast.unparse(node) or "_OPENED_FILE.update(" in ast.unparse(node))}
    assert found == {"_remember_opened_file", "_restore_snapshot"}


# ── 4 앱이 쓰는 파일 이름 ──────────────────────────────────────────────
@pytest.mark.parametrize("name", ["app_settings", "APP_Settings.json", "_autosave", "_autosave_previous", "recent_files",
                                  "notify_config", "_agent_run_x", "_script_import_tmp.ams"])
def test_앱이_쓰는_파일_이름으로는_저장하지_않는다(srv, name):
    path = os.path.join(srv.SAVES_DIR, "app_settings.json")
    with open(path, "w", encoding="utf-8") as handle:
        handle.write('{"theme": "dark"}')
    _put(srv)
    res = _save(srv, name)
    assert res["status"] == "error" and "RUNNIVE가 사용하는 파일 이름" in res["message"]
    asked = srv.save_exists(name)
    assert asked["valid"] is False and asked["message"] == res["message"]
    with open(path, encoding="utf-8") as handle:
        assert handle.read() == '{"theme": "dark"}'


def test_AI_저장소도_앱_설정_파일을_읽거나_덮지_않는다(tmp_path):
    (tmp_path / "notify_config.json").write_text('{"telegram": {"bot_token": "가짜"}}', encoding="utf-8")
    store = AgentWorkflowStore(str(tmp_path), str(tmp_path / "assets"), catalog_path=str(tmp_path / "c.json"))
    for call in (lambda: store.get_data("notify_config.json"), lambda: store.get_source("Notify_Config.json"),
                 lambda: store.create("app_settings.json", "version 2\n")):
        with pytest.raises(WorkflowStoreError) as caught:
            call()
        assert caught.value.code == "invalid_workflow_name"


def test_나중에를_고른_자동_저장본은_매크로_목록에_보이지_않는다(srv):
    with open(srv._previous_autosave_path(), "w", encoding="utf-8") as handle:
        handle.write("{}")
    assert srv._list_macro_files() == []


# ── 5·8 저장 실패 ─────────────────────────────────────────────────────
def test_최근_목록을_못_적어도_저장은_저장이다(srv, monkeypatch):
    _put(srv)
    real = srv._atomic_write_json

    def locked(path, *args, **kwargs):
        if path == srv.RECENT_FILES_PATH:
            raise PermissionError(13, "잠김")
        return real(path, *args, **kwargs)
    monkeypatch.setattr(srv, "_atomic_write_json", locked)
    assert _save(srv, "정산")["status"] == "saved"
    assert srv.load_macro(srv.SaveRequest(filename="정산"))["status"] == "loaded"


def test_설정을_못_쓰면_이유를_말한다(srv, tmp_path, monkeypatch):
    def full(*args, **kwargs):
        raise OSError(28, "No space left on device")
    # 보안 키
    store = CredentialStore(str(tmp_path / "cred.json"))
    store.set("회사/메일", "값")
    with monkeypatch.context() as m:
        m.setattr("backend.credentials.os.replace", full)
        with pytest.raises(CredentialError) as caught:
            store.delete("회사/메일")
        assert "저장하지 못했습니다" in caught.value.message
    assert store.names() == ["회사/메일"]
    # 예약
    schedules = PromptScheduleStore(str(tmp_path / "s.json"))
    monkeypatch.setattr(srv, "prompt_schedules", schedules)
    monkeypatch.setattr(schedules, "_save_unlocked", full)
    res = srv.local_create_prompt_schedule(srv.PromptScheduleRequest(**BASE), None)
    assert res.status_code == 500 and "저장하지 못했습니다" in json.loads(res.body)["message"]
    # 창 없이 질문
    monkeypatch.setattr(srv, "_load_headless_judge_settings", dict)
    monkeypatch.setattr(srv, "_atomic_write_json", full)
    res = srv.headless_judge_save(srv.HeadlessJudgeSettingsRequest(timeout_seconds=60), None)
    assert res["status"] == "error" and "저장하지 못했습니다" in res["message"]


# ── 7 이름에 /가 든 보안 키 ────────────────────────────────────────────
def test_이름에_빗금이_든_보안_키도_삭제_주소가_받는다():
    from starlette.routing import Match
    scope = {"type": "http", "method": "DELETE", "path": "/api/settings/credentials/회사/메일", "headers": []}
    matched = [r for r in server.app.routes if r.matches(scope)[0] == Match.FULL and r.name == "delete_credential"]
    assert matched and matched[0].matches(scope)[1]["path_params"]["name"] == "회사/메일"


# ── 10 BOM ───────────────────────────────────────────────────────────
def test_메모장이_붙인_BOM과_다른_인코딩의_ams(srv):
    _put(srv)
    _save(srv, "원본.ams")
    path = os.path.join(srv.SAVES_DIR, "원본.ams")
    with open(path, encoding="utf-8") as handle:
        text = handle.read()
    with open(path, "w", encoding="utf-8-sig") as handle:
        handle.write(text)
    assert srv.load_macro(srv.SaveRequest(filename="원본.ams"))["status"] == "loaded"
    assert [a["name"] for a in srv.engine.actions.values()] == ["클릭"]
    with open(path, "w", encoding="utf-16") as handle:
        handle.write(text)
    res = srv.load_macro(srv.SaveRequest(filename="원본.ams"))
    assert res["status"] == "error" and "UTF-8" in res["message"]


# ── ② 복원 → 실행 취소 → 저장 ───────────────────────────────────────────
@pytest.mark.parametrize("name", ["정산", "정산.ams"])
def test_복원을_실행_취소하고_저장하면_다른_곳에서_변경됐다고_하지_않는다(srv, name):
    _put(srv, "첫째")
    _save(srv, name)
    _put(srv, "둘째")
    filename = _save(srv, name)["filename"]
    version = srv.workflow_versions.list(filename)[0]["id"]
    srv._undo_loose_pending = None
    assert srv.restore_macro_version(srv.VersionRestoreRequest(filename=filename, version_id=version))["status"] == "restored"
    assert [a["name"] for a in srv.engine.actions.values()] == ["첫째"]
    undo_to, srv._undo_loose_pending = srv._undo_loose_pending, None      # 복원이 실행 취소에 건넨 '직전 모습'
    srv._restore_snapshot(undo_to)
    assert [a["name"] for a in srv.engine.actions.values()] == ["둘째"]
    with open(os.path.join(srv.SAVES_DIR, filename), "a", encoding="utf-8") as handle:
        handle.write(" ")                                    # 그 뒤에 밖에서 바꾼 것은 여전히 알아챈다
    assert _save(srv, name)["code"] == "changed_on_disk"
    srv.restore_macro_version(srv.VersionRestoreRequest(filename=filename, version_id=version))
    srv._restore_snapshot(srv._undo_loose_pending)
    assert _save(srv, name)["status"] == "saved"


# ── ③ 요약 ───────────────────────────────────────────────────────────
def test_요약에_변수_조작이_나온다():
    step = {"type": "variable_edit", "var_edit_name": "횟수", "var_edit_operator": "add", "var_edit_value": 1}
    data = {"cycles": [{"actions": [step]}], "actions": {}, "global_loop_mode": "count",
            "global_sequence": [{"type": "cycle", "cycle_index": 0}]}
    assert server.macro_summary(data) == "변수 '횟수' 변경"
    data["cycles"][0]["actions"] = [dict(step, enabled=False)]
    assert "횟수" not in server.macro_summary(data)


# ── ④ 파일 이름 ───────────────────────────────────────────────────────
def test_백업과_실행_로그의_기본_이름은_RUNNIVE이고_옛_이름의_백업도_열린다(srv, tmp_path, monkeypatch):
    asked = []
    monkeypatch.setattr(srv, "_pick_path", lambda kind, **options: asked.append(options.get("save_filename")))
    monkeypatch.setattr(srv, "execution_log", [{"message": "x"}])
    srv.save_execution_log()
    srv.backup_create()
    assert asked[0].startswith("RUNNIVE-실행로그-") and asked[1].startswith("RUNNIVE-백업-")
    old = tmp_path / "old"
    (old / "saves").mkdir(parents=True)
    (old / "saves" / "정산.json").write_text("{}", encoding="utf-8")
    zipped = str(tmp_path / "Ornel-백업-20261209.zip")
    data_backup.build(str(old), zipped)
    new = tmp_path / "new"
    new.mkdir()
    data_backup.restore(zipped, str(new))
    assert (new / "saves" / "정산.json").is_file()
