# SPDX-FileCopyrightText: 2026 ORNel
# SPDX-License-Identifier: GPL-3.0-only
"""장면 사진 연결이 말없이 끊기던 길(2026-12-22 디버깅 3).

사진은 녹화 액션과 '연결표'로만 이어져 있다. 연결표에서 빠진 채 저장하면 다시 이을 방법이 없다. 그래서
- 다른 매크로를 열거나 새 매크로를 누른 뒤 실행 취소해도, 같은 파일을 다시 연 것을 실행 취소해도
- 버전 기록에서 되돌려도(녹화가 그때와 같으면)
- 사이클 좌표를 창 기준으로 바꿔도
연결이 남아야 한다.
"""
import pytest

from backend import recording_media as media


@pytest.fixture
def desk(tmp_path, monkeypatch):
    import backend.server as server
    from macro_core import MacroEngine
    engine, lib = MacroEngine(), media.Library()
    monkeypatch.setattr(server, "engine", engine)
    monkeypatch.setattr(server, "_scenes", lib)
    monkeypatch.setattr(server, "DATA_DIR", str(tmp_path))
    monkeypatch.setattr(server, "SAVES_DIR", str(tmp_path / "saves"))
    monkeypatch.setattr(server, "_loop", None)
    monkeypatch.setattr(server, "_OPENED_FILE", {"name": None, "sha": None})
    monkeypatch.setattr(server, "_OPENED_SEQ", [0])
    monkeypatch.setattr(server, "undo_history", type(server.undo_history)())
    monkeypatch.setattr(server, "_undo_loose_pending", None)
    for name in ("snapshot_version", "clear_autosave", "add_recent_file", "_mark_ai_change_seen"):
        monkeypatch.setattr(server, name, lambda *_a, **_k: None)
    (tmp_path / "saves").mkdir()
    save(server, "other.json")
    engine._pending_record_steps = [
        dict(x=10 * i, y=5, type="left", timestamp=101 + i, duration_ms=50, path=None) for i in range(3)]
    store = lib.ensure(tmp_path)
    key, part = store.reserve()
    part.write_bytes(b"private-frame")
    store.publish(key, dict(times=[0, 500, 1200], offsets=[[0, 13]] * 3, breaks=[], duration=1200, kind="photo"))
    lib.pending = [key, [0, 1, 2], None]
    review = server.get_pending_record()
    aid = server.commit_record(server.RecordCommitRequest(review_id=review["review_id"], keep_scenes=True))["action_id"]
    save(server, "mine.json")
    assert lib.links[aid][1] == [0, 1, 2]
    yield server, engine, lib, aid
    lib.close()


def save(server, name):
    assert server.save_macro(server.SaveRequest(filename=name, force=True))["status"] == "saved"


def load(server, name):
    assert server.load_macro(server.SaveRequest(filename=name))["status"] == "loaded"


def undo(server):
    assert server.undo_action(server.UndoRequest(force=True))["status"] == "undone"


def check(server, lib, aid, name="mine.json"):
    """지금 보이고, 저장한 뒤 다시 열어도 보인다."""
    assert lib.links[aid][1] == [0, 1, 2]
    save(server, name)
    load(server, name)
    assert lib.links.get(aid, [None, None])[1] == [0, 1, 2]


@pytest.mark.parametrize("away", ["다른 매크로", "새 매크로"])
def test_다른_매크로로_갔다가_실행_취소하고_저장해도_사진이_남는다(desk, away):
    server, engine, lib, aid = desk
    load(server, "other.json") if away == "다른 매크로" else server.new_macro()
    assert aid not in lib.links
    undo(server)
    assert aid in engine.actions
    check(server, lib, aid)


def test_고치던_것을_버리고_다시_열었다가_실행_취소해도_사진이_남는다(desk):
    server, engine, lib, aid = desk
    coords = [[7, 7], *map(list, engine.actions[aid]["coords"][1:])]
    assert server.edit_action(server.ActionEditRequest(action_id=aid, coords=coords))["status"] != "error"
    load(server, "mine.json")
    undo(server)
    assert list(engine.actions[aid]["coords"][0]) == [7, 7]
    check(server, lib, aid)


def test_버전을_되돌려도_그때와_같은_녹화의_사진은_남는다(desk, monkeypatch):
    server, engine, lib, aid = desk
    text = open(server.SAVES_DIR + "/mine.json", encoding="utf-8").read()
    save(server, "mine.json")
    monkeypatch.setattr(server.workflow_versions, "entry", lambda *_a: {"at": 1})
    monkeypatch.setattr(server.workflow_versions, "read", lambda *_a: text + "\n")
    restored = server.restore_macro_version(server.VersionRestoreRequest(filename="mine.json", version_id="v1"))
    assert restored["status"] == "restored"
    assert lib.links[aid][1] == [0, 1, 2]
    load(server, "mine.json")
    assert lib.links[aid][1] == [0, 1, 2], "되돌린 파일을 저장하지 않고 다시 열면 스크린샷이 없다"
    load(server, "other.json")
    restored = server.restore_macro_version(server.VersionRestoreRequest(filename="mine.json", version_id="v1"))
    assert restored["status"] == "restored"
    check(server, lib, aid)


def test_버전을_읽지_못해_원래대로_돌아가면_사진도_그대로다(desk, monkeypatch):
    server, engine, lib, aid = desk
    monkeypatch.setattr(server.workflow_versions, "entry", lambda *_a: {"at": 1})
    monkeypatch.setattr(server.workflow_versions, "read", lambda *_a: "{망가진 글")
    result = server.restore_macro_version(server.VersionRestoreRequest(filename="mine.json", version_id="v1"))
    assert result["status"] == "error"
    load(server, "mine.json")
    assert lib.links[aid][1] == [0, 1, 2]


def test_창_기준_좌표로_바꿔도_사진이_남고_되돌려도_남는다(desk, monkeypatch):
    server, engine, lib, aid = desk
    engine.cycles[0]["window_binding"] = {"enabled": True, "title_pattern": "창"}
    monkeypatch.setattr(server, "_matching_windows", lambda _wb: [{"hwnd": 1}])
    monkeypatch.setattr(server.window_utils, "get_client_rect_on_screen", lambda _h: (3, 4, 500, 400))
    result = server.convert_cycle_to_relative(server.ConvertToRelativeRequest(cycle_index=0))
    assert result["converted_count"] == 1
    assert list(engine.actions[aid]["coords"][1]) == [7, 1]
    assert lib.links[aid][2] == media.signature(engine.actions[aid]), "변경하고 나면 어느 입력의 스크린샷인지 모른다"
    undo(server)
    assert lib.links[aid][2] == media.signature(engine.actions[aid])
    server.convert_cycle_to_relative(server.ConvertToRelativeRequest(cycle_index=0))
    check(server, lib, aid)


def test_자동_저장본을_되살려_같은_이름으로_저장해도_사진이_남는다(desk, tmp_path, monkeypatch):
    server, engine, lib, aid = desk
    monkeypatch.setattr(server, "AUTOSAVE_PATH", str(tmp_path / "saves" / "_autosave.json"))
    engine.actions[aid]["name"] = "새 이름"
    assert server.write_autosave()
    # 앱이 꺼졌다 켜졌다 - 메모리의 연결과 기록은 없다.
    lib.reset()
    lib.history.clear()
    server._OPENED_FILE.update(name=None, sha=None)
    server._set_aside_previous_autosave()
    assert server.autosave_recover()["status"] == "recovered"
    assert aid in engine.actions
    check(server, lib, aid)


def test_지운_장면은_실행_취소로_되살아나지_않는다(desk):
    server, engine, lib, aid = desk
    key = lib.links[aid][0]
    load(server, "other.json")
    lib.store.delete([key])
    lib.history = {k: v for k, v in lib.history.items() if v[0] != key}     # 장면 관리의 삭제가 하는 일
    undo(server)
    assert aid not in lib.links


def _script(server):
    return server.script_format.generate_script(server._engine_state_for_script(), assets_dir=server.SCRIPT_ASSETS_DIR)


@pytest.mark.parametrize("unsaved", [False, True])
def test_스크립트로_다른_곳을_고쳐도_손대지_않은_녹화의_사진은_남는다(desk, unsaved):
    """글 형식 적용은 액션 번호를 새로 매긴다. 예전엔 한 줄만 고쳐도 모든 장면을 비웠고, 저장 안 한 장면은 파일째 지웠다."""
    server, engine, lib, aid = desk
    if unsaved:
        lib.store.db.execute("UPDATE clips SET state='draft'")
    text = _script(server)
    assert server.import_script(server.ScriptImportRequest(script=text))["status"] == "imported"
    new = next(i for i, a in engine.actions.items() if a["type"] == "record")
    assert lib.links[new][1] == [0, 1, 2] and lib.links[new][2] == media.signature(engine.actions[new])
    assert lib.store.read(lib.links[new][0])
    check(server, lib, new)


def test_스크립트_일부_적용은_그대로인_녹화의_사진을_건드리지_않는다(desk):
    server, engine, lib, aid = desk
    text = _script(server)
    block = [line for line in text.splitlines()]
    result = server.patch_script(server.ScriptPatchRequest(script="\n".join(block)))
    assert result["status"] == "patched", result
    new = next(i for i, a in engine.actions.items() if a["type"] == "record")
    check(server, lib, new)


def test_모양이_같은_녹화가_둘이고_사진이_다르면_추측해_잇지_않는다(desk):
    server, engine, lib, aid = desk
    copy_id = server.duplicate_action(server.ActionDuplicateRequest(action_id=aid))["action_id"]
    key, marks, sig = lib.links[aid]
    lib.links[copy_id] = [key, [2, 2, 2], sig]
    lib.follow({"new": dict(engine.actions[aid], name="새 이름")})      # 이름이 같으면 그 액션인 줄 안다
    assert "new" not in lib.links


def test_번호만_물려받은_다른_녹화에_옛_사진이_붙지_않는다(desk):
    server, engine, lib, aid = desk
    old = dict(engine.actions[aid])
    other = dict(old, coords=[[1, 1]] * 3)
    lib.follow({aid: other, "moved": old})
    assert aid not in lib.links and lib.links["moved"][1] == [0, 1, 2]
    lib.sync_undo({aid: old})
    assert lib.links[aid][1] == [0, 1, 2]


def _agent_store(server):
    import inspect
    from backend.agent_workflows import AgentWorkflowStore
    store = AgentWorkflowStore(server.SAVES_DIR, server.DATA_DIR + "/assets", catalog_path=server.DATA_DIR + "/c.json")
    store.after_rewrite = lambda path, old, new, actions: server._scenes.carry(server.DATA_DIR, path, old, new, actions)
    assert "workflow_store.after_rewrite = lambda path, old, new, actions: _scenes.carry(DATA_DIR," in inspect.getsource(server)
    return store


@pytest.mark.parametrize("way", ["데이터로 변경", "조각으로 수정"])
def test_AI가_다른_곳을_고친_파일을_다시_열어도_사진이_남는다(desk, way):
    server, engine, lib, aid = desk
    store = _agent_store(server)
    found = store.get_data("mine.json")
    if way == "데이터로 변경":
        found["data"]["cycles"][0]["name"] = "AI가 변경한 이름"
        store.replace_data("mine.json", found["data"], expected_fingerprint=found["fingerprint"])
    else:
        store.patch("mine.json", 'version 2\n\ncycle "AI가 더한 것":\n    click "A" at (10, 20)\n', expected_fingerprint=found["fingerprint"])
    load(server, "mine.json")
    check(server, lib, aid)


def test_AI가_고친_녹화와_앱_밖에서_바뀐_파일에는_옛_사진을_잇지_않는다(desk):
    server, engine, lib, aid = desk
    store = _agent_store(server)
    found = store.get_data("mine.json")
    found["data"]["actions"][aid]["coords"][0] = [77, 88]
    store.replace_data("mine.json", found["data"], expected_fingerprint=found["fingerprint"])
    load(server, "mine.json")
    assert engine.actions[aid]["coords"][0] in ([77, 88], (77, 88)) and aid not in lib.links
