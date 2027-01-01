# SPDX-FileCopyrightText: 2026 ORNel
# SPDX-License-Identifier: GPL-3.0-only
"""장면 사진 연결은 '그때 그 모습'의 것이어야 한다(2026-12-25 디버깅 2차).

- 고친 뒤 비정상 종료 → 복구 → 저장해도 남는다(자동 저장할 때 지금 연결을 장면 목록에 함께 적는다).
- 같은 자리를 누른 입력을 바꾼 뒤 실행 취소·다시 실행해도 그때의 짝이다.
- 어느 녹화의 사진인지 모르면 비워 둔다. 다른 녹화에 붙이지 않는다.
- 장면 목록 파일이 깨져도 읽히는 줄은 살리고, 줄을 잃은 사진은 관리 창에 보인다.
"""
import copy
import shutil
import sqlite3

import pytest

from backend import recording_media as media
from backend.recording_video_store import Store
from tests.test_scene_links_survive import _agent_store, _script, desk, load, save, undo  # noqa: F401


def record(server, times, photos=True, at=(10, 10)):
    """같은 자리를 여러 번 누른 녹화. 사진 번호는 0부터 차례대로."""
    server.engine._pending_record_steps = [
        dict(x=at[0], y=at[1], type="left", timestamp=100 + t, duration_ms=80, path=None) for t in times]
    lib = server._scenes
    if photos:
        key, part = lib.store.reserve()
        part.write_bytes(b"private-frame")
        lib.store.publish(key, dict(times=[t * 1000 for t in times], offsets=[[0, 13]] * len(times), breaks=[],
                                    duration=times[-1] * 1000, kind="photo"))
        lib.pending = [key, list(range(len(times))), None]
    review = server.get_pending_record()
    return server.commit_record(server.RecordCommitRequest(review_id=review["review_id"], keep_scenes=photos))["action_id"]


def edit(server, aid, order, wait=1.0, **over):
    """편집 창 저장. order의 None은 새로 넣은 입력."""
    a = server.engine.actions[aid]
    new = dict(coords=[10, 10], buttons="left", intervals=wait, interval_units="초", keys="", durations=80, paths=None)
    body = {f: [a[f][i] if i is not None else v for i in order] for f, v in new.items()}
    body.update(over)
    context = dict(opened_seq=server._OPENED_SEQ[0], macro_fingerprint=server.engine.macro_fingerprint())
    result = server.edit_action(server.ActionEditRequest(action_id=aid, original_slots=order, record_edit_context=context, **body))
    assert result["status"] == "updated", result


def redo(server):
    assert server.redo_action(server.UndoRequest(force=True))["status"] == "redone"


def marks(server, aid):
    link = server._scenes.links.get(aid)
    return link and link[1]


def kept(server, aid, expected, name="mine.json"):
    """지금 보이고, 저장한 뒤 다시 열어도 그대로다."""
    assert marks(server, aid) == expected
    save(server, name)
    load(server, name)
    assert marks(server, aid) == expected


# ── 비정상 종료와 복구 ─────────────────────────────────────────────────

@pytest.fixture
def auto(desk, tmp_path, monkeypatch):
    monkeypatch.setattr(desk[0], "AUTOSAVE_PATH", str(tmp_path / "saves" / "_autosave.json"))
    monkeypatch.setattr(desk[0], "_LAST_AUTOSAVE_FP", None)
    return desk


def crash(server):
    """앱이 꺼졌다 켜졌다 - 메모리의 연결과 기록은 없다."""
    lib = server._scenes
    server.engine.actions, server.engine.action_order = {}, []
    lib.close()
    lib.__init__()
    lib.ensure(server.DATA_DIR)
    server._OPENED_FILE.update(name=None, sha=None)
    server._set_aside_previous_autosave()


@pytest.mark.parametrize("change", ["이동함", "삭제함", "추가함", "대기만"])
def test_고친_녹화를_복구해_저장해도_사진이_남는다(auto, change):
    server, engine, lib, aid = auto
    order, expected = {"삭제함": ([0, 2], [0, 2]), "추가함": ([0, None, 1, 2], [0, None, 1, 2])}.get(change, ([0, 1, 2], [0, 1, 2]))
    over = {"이동함": dict(coords=[[7, 7], [10, 5], [20, 5]]), "대기만": dict(intervals=[3, 3, 3])}.get(change, {})
    edit(server, aid, order, **over)
    assert server.write_autosave()
    crash(server)
    assert server.autosave_recover()["status"] == "recovered"
    kept(server, aid, expected)
    assert lib.store.list()[0]["documents"] == 1


def test_저장_안_한_변경이_있는_동안_AI가_같은_파일을_고쳐도_복구하면_사진이_있다(auto):
    server, engine, lib, aid = auto
    edit(server, aid, [0, 1, 2], coords=[[7, 7], [10, 5], [20, 5]])
    assert server.write_autosave()
    store = _agent_store(server)
    found = store.get_data("mine.json")
    found["data"]["cycles"][0]["name"] = "AI"
    store.replace_data("mine.json", found["data"], expected_fingerprint=found["fingerprint"])
    crash(server)
    assert server.autosave_recover()["status"] == "recovered"
    kept(server, aid, [0, 1, 2])


def test_나중에를_고르고_다른_일을_해도_지난번_자동_저장본의_사진이_남는다(auto):
    server, engine, lib, aid = auto
    edit(server, aid, [0, 2])
    assert server.write_autosave()
    crash(server)
    load(server, "mine.json")
    for name in ("이번 실행", "또 수정함"):
        engine.actions[aid]["name"] = name
        assert server.write_autosave()
    assert lib.store.db.execute("SELECT count(DISTINCT sha) FROM autosaves").fetchone()[0] == 2, "옛 자동 저장 몫이 쌓인다"
    assert server.autosave_recover()["status"] == "recovered"
    kept(server, aid, [0, 2])


def test_저장한_적_없는_장면은_복구해도_되살리지_않는다(auto):
    """저장 안 한 사진은 앱이 꺼지면 지운다는 약속. 자동 저장이 사진을 '저장됨'으로 올리면 안 된다."""
    server, engine, lib, _ = auto
    new = record(server, (0, 1))
    key = lib.links[new][0]
    assert server.write_autosave()
    assert [c["draft"] for c in lib.store.list() if c["key"] == key] == [True]
    crash(server)
    assert server.autosave_recover()["status"] == "recovered"
    assert new in engine.actions and new not in lib.links and not lib.store.path(key).exists()


def test_지운_장면은_자동_저장본에서도_되살아나지_않는다(auto):
    server, engine, lib, aid = auto
    edit(server, aid, [0, 2])
    assert server.write_autosave()
    lib.store.delete([lib.links[aid][0]])
    crash(server)
    assert server.autosave_recover()["status"] == "recovered"
    assert not lib.links and not lib.store.list()


def test_AI가_녹화를_고친_파일을_새로_켜서_열고_버전을_되돌려도_사진이_있다(auto, monkeypatch):
    server, engine, lib, aid = auto
    text = open(server.SAVES_DIR + "/mine.json", encoding="utf-8").read()
    store = _agent_store(server)
    found = store.get_data("mine.json")
    found["data"]["actions"][aid]["coords"][0] = [77, 88]
    store.replace_data("mine.json", found["data"], expected_fingerprint=found["fingerprint"])
    crash(server)
    load(server, "mine.json")
    assert aid not in lib.links                       # 바뀐 녹화에는 옛 사진을 잇지 않는다
    monkeypatch.setattr(server.workflow_versions, "entry", lambda *_a: {"at": 1})
    monkeypatch.setattr(server.workflow_versions, "read", lambda *_a: text + "\n")
    request = server.VersionRestoreRequest(filename="mine.json", version_id="v1")
    assert server.restore_macro_version(request)["status"] == "restored"
    kept(server, aid, [0, 1, 2])


# ── 실행 취소·다시 실행 ────────────────────────────────────────────────

def test_같은_자리_클릭을_지우고_새로_넣은_뒤_실행_취소하면_사진도_그때_것이다(desk):
    server, engine, lib, _ = desk
    aid = record(server, (0, 2, 4))
    edit(server, aid, [0, None, 2])
    assert marks(server, aid) == [0, None, 2]
    undo(server)
    assert marks(server, aid) == [0, 1, 2]
    redo(server)
    assert marks(server, aid) == [0, None, 2]
    undo(server)
    kept(server, aid, [0, 1, 2])


def test_같은_자리_클릭의_순서를_바꾼_뒤_실행_취소하면_사진도_돌아온다(desk):
    server, engine, lib, _ = desk
    aid = record(server, (0, 5, 7))
    edit(server, aid, [2, 0, 1])
    undo(server)
    kept(server, aid, [0, 1, 2])


def test_두_번에_나눠_고쳐_모습이_처음과_똑같아져도_한_걸음씩_제_사진이다(desk):
    server, engine, lib, _ = desk
    aid = record(server, (0, 2, 4))
    first = copy.deepcopy(engine.actions[aid])
    edit(server, aid, [0, 1])
    edit(server, aid, [0, 1, None], wait=first["intervals"][2])
    assert media.shape(engine.actions[aid]) == media.shape(first)
    seen = []
    for move in (undo, undo, redo, redo, undo):
        move(server)
        seen.append(marks(server, aid))
    assert seen == [[0, 1], [0, 1, 2], [0, 1], [0, 1, None], [0, 1]]
    edit(server, aid, [1, 0, None], wait=first["intervals"][2])   # 되돌린 뒤 새로 고친다
    undo(server)
    assert marks(server, aid) == [0, 1]
    undo(server)
    kept(server, aid, [0, 1, 2])


def test_어느_때의_사진인지_모르면_비워_둔다(desk):
    """기다린 시간까지 본 모습이 기록에 없고 같은 자리의 후보가 엇갈리면 추측하지 않는다."""
    server, engine, lib, _ = desk
    aid = record(server, (0, 2, 4))
    edit(server, aid, [0, None, 2])
    lib.sync_undo({aid: dict(engine.actions[aid], intervals=[9, 9, 9])})
    assert aid not in lib.links


# ── 글 적용 ─────────────────────────────────────────────────────────

@pytest.mark.parametrize("later", [9, 2])
def test_장면_없는_녹화에_같은_자리_다른_녹화의_사진이_붙지_않는다(desk, later):
    """기다린 시간까지 같아도 글에서는 이름이 곧 그 액션이라 제 녹화에만 남는다."""
    server, engine, lib, aid = desk
    with_photo, without = record(server, (0, 2)), record(server, (0, later), photos=False)
    names = [engine.actions[i]["name"] for i in (with_photo, without)]
    assert server.import_script(server.ScriptImportRequest(script=_script(server)))["status"] == "imported"
    ids = [next(i for i, a in engine.actions.items() if a["name"] == n) for n in names]
    assert [marks(server, i) for i in ids] == [[0, 1], None]


# ── 깨진 장면 목록 ────────────────────────────────────────────────────

@pytest.fixture(scope="module")
def shelf(tmp_path_factory):
    root = tmp_path_factory.mktemp("shelf").resolve()
    store = Store(root / "recording_video")
    for i in range(6):
        key, part = store.reserve()
        part.write_bytes(b"x" * 5000)
        store.publish(key, dict(kind="photo", times=list(range(400)), offsets=[[0, 10]] * 400, breaks=[], duration=400))
        store.bind(root / f"m{i}.json", f"s{i}", {f"a{i}": [key, list(range(300)), "sig"]})
    pages = dict(store.db.execute("SELECT name, rootpage FROM sqlite_master"))
    size = store.db.execute("PRAGMA page_size").fetchone()[0]
    store.close()
    return root, pages, size


def broken(shelf, tmp_path, table):
    root, pages, size = shelf
    shutil.copytree(root / "recording_video", tmp_path / "recording_video")
    index = tmp_path / "recording_video" / "index.sqlite"
    data = bytearray(index.read_bytes())
    data[(pages[table] - 1) * size:pages[table] * size] = b"\0" * size
    index.write_bytes(data)
    return tmp_path / "recording_video"


@pytest.mark.parametrize("table", ["practice", "links", "clips"])
def test_목록의_한_표만_깨져도_낫고_사진은_모두_관리_창에_있다(shelf, tmp_path, table):
    folder = broken(shelf, tmp_path, table)
    for _ in range(2):                               # 다음에 켤 때도 그대로다
        store = Store(folder)
        items = store.list()
        assert len(items) == len(list(folder.glob("*.media"))) == 6
        assert store.usage() == 30000
        links = [store.db.execute("SELECT count(*) FROM links").fetchone()[0], sum(c["documents"] for c in items)]
        assert links == ([6, 6] if table == "practice" else [0, 0])
        store.close()
    store = Store(folder)
    key, part = store.reserve()
    part.write_bytes(b"new")
    store.publish(key, dict(kind="photo", times=[0], offsets=[[0, 3]], breaks=[], duration=0))
    store.bind(tmp_path / "new.json", "s", {"z": [key, [0], "sig"]})
    assert store.links(tmp_path / "new.json", "s") == {"z": [key, [0], "sig"]}
    store.delete([c["key"] for c in store.list()])   # 사용자가 지우면 파일까지 지워진다
    assert not list(folder.glob("*.media"))
    store.close()


def test_예전에_목록이_새로_만들어져_주인을_잃은_사진도_보인다(tmp_path):
    folder = tmp_path / "recording_video"
    Store(folder).close()
    (folder / ("a" * 32 + ".media")).write_bytes(b"old-photo")
    (folder / "notes.media").write_bytes(b"x")
    store = Store(folder)
    assert [(c["key"], c["size"], c["pending"], c["draft"]) for c in store.list()] == [("a" * 32, 9, False, False)]
    assert store.has_room() and (folder / ("a" * 32 + ".media")).exists()
    store.close()
    con = sqlite3.connect(folder / "index.sqlite")
    assert con.execute("PRAGMA quick_check").fetchone() == ("ok",)
    con.close()
