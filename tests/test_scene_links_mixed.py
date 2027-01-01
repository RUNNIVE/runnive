# SPDX-FileCopyrightText: 2026 ORNel
# SPDX-License-Identifier: GPL-3.0-only
"""장면 사진 연결: 글 적용·실행 취소·복사·이름 바꾸기·저장·복구를 섞어도 (2026-12-25 재검토)

- 다른 녹화의 사진이 붙지 않는다.
- 이번 일과 상관없는 녹화의 사진은 떨어지지 않는다.
"""
import copy
import json
import os
import random
import sqlite3

import pytest

from backend import recording_media as media
from backend.recording_video_store import Store
from tests.test_scene_links_states import auto, broken, crash, desk, edit, load, marks, record, redo, save, shelf, undo  # noqa: F401
from tests.test_scene_links_survive import _script


def apply(server, change=lambda data: None):
    """글을 읽어 고친 뒤 다시 적용한다. 액션 번호는 글 차례대로 새로 매겨진다."""
    data = server.script_format.parse_script(_script(server), assets_dir=server.SCRIPT_ASSETS_DIR)
    change(data)
    text = server.script_format.generate_script(data, assets_dir=server.SCRIPT_ASSETS_DIR)
    result = server.import_script(server.ScriptImportRequest(script=text))
    assert result["status"] == "imported", result


def named(server, name):
    return next(aid for aid, action in server.engine.actions.items() if action["name"] == name)


def row(data, name):
    return next(action for action in data["actions"].values() if action["name"] == name)


def swap(data):
    steps = data["cycles"][0]["actions"]
    steps.reverse()
    data["actions"] = dict(reversed(data["actions"].items()))


def duplicate(data, name, new):
    aid = next(aid for aid, action in data["actions"].items() if action["name"] == name)
    data["actions"] = {"dup": dict(copy.deepcopy(data["actions"][aid]), id="dup", name=new), **data["actions"]}
    steps = data["cycles"][0]["actions"]
    steps.insert(0, {"action_id": "dup"})


def rename(server, aid, name):
    assert server.edit_action(server.ActionEditRequest(action_id=aid, name=name))["status"] == "updated"


@pytest.mark.parametrize("later", [9, 2])
def test_글에서_두_녹화의_차례를_바꿔도_제_사진을_본다(desk, later):
    """번호(script_action_N)가 서로 바뀐다. 예전엔 같은 자리를 눌렀으면 번호만 보고 남의 사진을 그대로 두었다."""
    server, engine, lib, _ = desk
    one, two = record(server, (0, 2)), record(server, (0, later))
    owner = {engine.actions[aid]["name"]: lib.links[aid][0] for aid in (one, two)}
    for _ in range(3):
        apply(server, swap)
        assert {name: lib.links[named(server, name)][0] for name in owner} == owner
    for _ in range(3):
        undo(server)
        assert {name: lib.links[named(server, name)][0] for name in owner} == owner


def test_글에서_대기만_바꾼_녹화의_사진이_무관한_실행_취소로_떨어지지_않는다(desk):
    server, engine, lib, _ = desk
    aid = record(server, (0, 2, 4))
    name = engine.actions[aid]["name"]
    apply(server)
    edit(server, named(server, name), [0, None, 2])      # 같은 자리 클릭을 지우고 다시 넣음 - 사진 짝이 두 가지가 된다
    apply(server, lambda data: row(data, name).update(intervals=[3.0] * 3))
    rename(server, next(i for i, a in engine.actions.items() if a["name"] != name), "딴 이름")
    undo(server)
    assert marks(server, named(server, name)) == [0, None, 2]
    save(server, "mine.json")
    load(server, "mine.json")
    assert marks(server, named(server, name)) == [0, None, 2]


def test_글에서_녹화를_베껴_넣어도_원래_녹화의_사진은_남는다(desk):
    server, engine, lib, aid = desk
    name = engine.actions[aid]["name"]
    apply(server, lambda data: duplicate(data, name, "사본"))
    assert marks(server, named(server, name)) == marks(server, named(server, "사본")) == [0, 1, 2]


def test_이름만_바꾼_녹화는_따라가고_장면_없는_쌍둥이가_있으면_비운다(desk):
    server, engine, lib, aid = desk
    name = engine.actions[aid]["name"]
    apply(server, lambda data: row(data, name).update(name="새 이름"))
    assert marks(server, named(server, "새 이름")) == [0, 1, 2]
    record(server, (0, 2)), record(server, (0, 2), photos=False)
    twins = [a["name"] for a in engine.actions.values() if a["type"] == "record"][-2:]
    apply(server, lambda data: row(data, twins[0]).update(name="어느 쪽"))
    assert marks(server, named(server, "어느 쪽")) is None and marks(server, named(server, twins[1])) is None
    undo(server)
    assert marks(server, named(server, twins[0])) == [0, 1]


def test_기록이_1000개를_넘어도_고치고_되돌릴_수_있다(desk):
    server, engine, lib, aid = desk
    for x in (7, 8):
        edit(server, aid, [0, 1, 2], coords=[[x, x], [10, 5], [20, 5]])
    undo(server), undo(server)
    other = copy.deepcopy(engine.actions[aid])
    lib.links["other"] = list(lib.links[aid])
    for x in range(1500):
        lib.edit("other", dict(other, coords=[[x, 1]] * 3), None)
    edit(server, aid, [0, 1, 2], coords=[[9, 9], [10, 5], [20, 5]])
    undo(server)
    assert marks(server, aid) == [0, 1, 2] and lib.links[aid][2] == media.signature(engine.actions[aid])
    # 한 번에 1100개로 나눠 담은 녹화의 첫 동작
    many = {str(i): dict(other, name=str(i), coords=[[i, 2]] * 3) for i in range(1100)}
    lib.links = {i: [lib.links[aid][0], [0], media.signature(a)] for i, a in many.items()}
    lib.note(many)
    changed = dict(many, **{"0": dict(many["0"], coords=[[5, 5]] * 3)})
    lib.edit("0", changed["0"], None)
    lib.sync_undo(many, True, changed)
    assert lib.links["0"][2] == media.signature(many["0"])


@pytest.mark.parametrize("왜", ["옛 판이 남김", "이을 것이 없었음"])
def test_연결을_적지_않은_자동_저장본은_고치던_파일의_연결을_쓴다(auto, 왜):
    server, engine, lib, aid = auto
    rename(server, aid, "이름만")
    if 왜 != "옛 판이 남김":
        lib.links = {}
    assert server.write_autosave()
    if 왜 == "옛 판이 남김":
        lib.store.db.execute("DELETE FROM autosaves")
        lib.store.db.commit()
    crash(server)
    assert server.autosave_recover()["status"] == "recovered"
    assert marks(server, aid) == ([0, 1, 2] if 왜 == "옛 판이 남김" else None)


def test_되살리기는_표마다_한_번에_확정하고_도중에_꺼지면_이어서_한다(shelf, tmp_path, monkeypatch):
    folder = broken(shelf, tmp_path, "practice")
    real, tables = sqlite3.connect, []

    class Old:
        """깨진 목록을 읽다가 두 번째 표에서 전원이 꺼진다."""
        def __init__(self, db):
            self.db = db

        def execute(self, sql):
            tables.append(sql.rsplit(" ", 1)[-1])
            if tables == ["clips", "links"]:
                raise SystemExit
            return self.db.execute(sql)

        def close(self):
            self.db.close()

    monkeypatch.setattr(sqlite3, "connect", lambda *a, **k: Old(real(*a, **k)) if k.get("uri") else real(*a, **k))
    with pytest.raises(SystemExit):
        Store(folder)
    import gc
    gc.collect()                                      # 꺼진 앱이 쥐고 있던 잠금과 파일
    store = Store(folder)
    assert len(store.list()) == 6 and store.db.execute("SELECT count(*) FROM links").fetchone()[0] == 6
    assert not (folder / "index.sqlite.rescuing").exists()
    commits = []
    store.db.set_trace_callback(lambda sql: commits.append(sql) if sql == "COMMIT" else None)
    store._rescue()
    store.db.set_trace_callback(None)
    assert len(commits) <= 3
    store.close()


# ── 무작위로 섞기 ────────────────────────────────────────────────────

class World:
    """무엇이 맞는지 따로 적어 둔다: 녹화 이름 → 그 녹화가 봐야 할 (장면, 짝). 되돌리면 그때의 표로 돌아간다."""
    def __init__(self, server, seed):
        self.server, self.lib, self.r = server, server._scenes, random.Random(seed)
        self.truth = {a["name"]: self.seen(i) for i, a in server.engine.actions.items() if a["type"] == "record"}
        self.log, self.past, self.at = [], [], 0
        self.undos = 0
        self.wrong, self.lost = [], []

    def seen(self, aid):
        link = self.lib.links.get(aid)
        return link and (link[0], tuple(link[1]))

    def recordings(self):
        return {a["name"]: i for i, a in self.server.engine.actions.items() if a["type"] == "record"}

    def check(self, touched=()):
        """touched: 이번 일이 건드려 어느 것인지 헷갈릴 수 있는 녹화 - 비어도 되지만 남의 것이 붙으면 안 된다."""
        now = self.recordings()
        assert set(now) == set(self.truth), str((now, self.truth, self.log[-14:]))
        for name, aid in now.items():
            seen, right = self.seen(aid), self.truth[name]
            if seen == right:
                continue
            if seen is None and name in touched:
                self.truth[name] = None
            else:
                (self.lost if seen is None else self.wrong).append((name, seen, right, list(self.log)))
                self.truth[name] = seen

    def look(self):
        return json.dumps([self.server.engine.actions, self.server.engine.cycles], sort_keys=True, default=str)

    def twins(self, *names):
        actions = {a["name"]: media.signature(a) for a in self.server.engine.actions.values()}
        return {n for n, sig in actions.items() if any(actions.get(name) == sig for name in names)}

    def step(self):
        server, r, now = self.server, self.r, self.recordings()
        what = r.choice(["record", "edit", "edit", "rename", "copy", "apply", "apply", "apply", "apply", "other", "undo", "undo", "undo",
                         "redo", "redo", "save", "away", "delete"] * 4 + ["crash"])
        if what in ("edit", "rename", "copy", "delete") and not now:
            return
        self.log.append(what)
        if what in ("undo", "redo"):
            return self.back(what)
        before = self.look(), dict(self.truth)
        touched = ()
        if what == "record":
            aid = record(server, r.choice([(0, 2), (0, 2, 4), (0, 9)]), photos=r.random() < .7, at=r.choice([(10, 10), (30, 30)]))
            # 둘째가 생기면 엔진이 '화면 녹화'를 '화면 녹화 1'로 바꿔 부른다.
            self.truth = {server.engine.actions[i]["name"]: self.truth[old] for old, i in now.items()}
            self.truth[server.engine.actions[aid]["name"]] = self.seen(aid)
        elif what == "edit":
            name = r.choice(list(now))
            n = len(server.engine.actions[now[name]]["coords"])
            order = r.choice([list(range(n)), [*range(n - 1), None], [None, *range(1, n)], list(range(n - 1)) or [0]])
            edit(server, now[name], order, wait=r.choice([1.5, 2.5]))     # 녹화의 마지막 대기(1.0)와 같으면 바뀐 것이 없다
            if self.truth[name]:
                key, was = self.truth[name]
                self.truth[name] = key, tuple(was[i] if i is not None else None for i in order)
        elif what == "rename":
            name, new = r.choice(list(now)), "이름" + str(len(self.log))
            rename(server, now[name], new)
            self.truth[new] = self.truth.pop(name)
        elif what == "copy":
            name = r.choice(list(now))
            aid = server.duplicate_action(server.ActionDuplicateRequest(action_id=now[name]))["action_id"]
            self.truth[server.engine.actions[aid]["name"]] = self.truth[name]
        elif what == "delete":
            name = r.choice(list(now))
            server.delete_action(server.ActionDeleteRequest(action_id=now[name]))
            del self.truth[name]
        elif what == "other":
            other = next((i for i, a in server.engine.actions.items() if a["type"] != "record"), None)
            if other:
                rename(server, other, "딴 것" + str(len(self.log)))
        elif what == "apply":
            touched = self.apply(now)
        elif what == "save":
            save(server, "mix.json")
        elif what == "away":
            save(server, "mix.json")
            load(server, "other.json")
            self.push(before)
            before, self.truth = (self.look(), {}), dict(before[1])
            load(server, "mix.json")
        elif what == "crash":
            save(server, "mix.json")                    # 저장 안 한 장면은 앱이 꺼지면 지우는 것이 약속이다
            rename(server, next(iter(server.engine.actions)), "앞" + str(len(self.log))) if now else None
            self.truth = {server.engine.actions[i]["name"]: self.truth[n] for n, i in now.items()}
            if server.write_autosave():
                crash(server)
                assert server.autosave_recover()["status"] == "recovered"
                server.undo_history.__init__()
                self.past, self.at = [], 0
                return self.check()
        self.check(touched)
        self.push(before)

    def apply(self, now):
        r, server = self.r, self.server
        how = r.choice(["그대로", "차례", "대기", "이름", "베낌", "삭제", "더함"]) if now else "더함"
        self.log.append(how)
        name = r.choice(list(now)) if now else None
        new, touched = "글" + str(len(self.log)), ()
        if how == "대기":
            wait = r.choice([1.0, 2.0, 5.0])
            touched = self.twins(name)
            apply(server, lambda d: row(d, name).update(intervals=[wait] * len(row(d, name)["coords"])))
        elif how == "이름":
            touched = {new} if len(self.twins(name)) > 1 else ()
            apply(server, lambda d: row(d, name).update(name=new))
            self.truth[new] = self.truth.pop(name)
        elif how == "베낌":
            touched = {new} if len(self.twins(name)) > 1 else ()
            apply(server, lambda d: duplicate(d, name, new))
            self.truth[new] = self.truth[name]
        elif how == "삭제":
            def drop(d):
                aid = next(i for i, a in d["actions"].items() if a["name"] == name)
                del d["actions"][aid]
                for cycle in d["cycles"]:
                    cycle["actions"] = [s for s in cycle["actions"] if s.get("action_id") != aid]
            apply(server, drop)
            del self.truth[name]
        elif how == "더함":
            def add(d):
                d["actions"] = {"n": {"id": "n", "name": new, "type": "single", "coords": [[1, 1]]}, **d["actions"]}
                d["cycles"][0]["actions"].insert(0, {"action_id": "n"})
            apply(server, add)
        else:
            apply(server, swap if how == "차례" else lambda d: None)
        return touched

    def push(self, before):
        """바뀐 것이 없으면 실행 취소 기록도 없다."""
        after = self.look()
        if before[0] != after:
            self.past = self.past[:self.at] + [before]
            self.at += 1
        self.head = after, dict(self.truth)

    def back(self, what):
        server = self.server
        now = self.look(), dict(self.truth)
        handler = server.undo_action if what == "undo" else server.redo_action
        if handler(server.UndoRequest(force=True))["status"] not in ("undone", "redone"):
            return
        states = self.past + [self.head] if self.at == len(self.past) else self.past
        if self.at < len(self.past):
            states = self.past
        else:
            self.past = states
        look = self.look()
        order = range(self.at - 1, -1, -1) if what == "undo" else range(self.at + 1, len(states))
        at = next((i for i in order if states[i][0] == look), None)
        if at is None:                                   # 탭마다 따로 되돌아가 지나온 적 없는 모습이 됐다
            self.truth = {n: self.seen(i) for n, i in self.recordings().items()}
            self.odd = getattr(self, "odd", 0) + 1
            self.past, self.at = [], 0
            self.head = look, dict(self.truth)
            return
        self.past[self.at] = now if self.at < len(self.past) else self.past[self.at]
        self.at, self.truth = at, dict(states[at][1])
        self.undos += 1
        self.check()


@pytest.mark.parametrize("seed", range(int(os.environ.get("ORNEL_SCENE_SEEDS", 6))))
def test_무작위로_섞어도_남의_사진이_붙거나_무관한_일로_떨어지지_않는다(auto, seed):
    server, engine, lib, _ = auto
    save(server, "mix.json")
    server.undo_history.__init__()
    world = World(server, seed)
    world.head = world.look(), dict(world.truth)
    for _ in range(60):
        world.step()
    print("MIX", seed, world.undos, getattr(world, "odd", 0), len(world.wrong), len(world.lost))
    assert world.undos > 3, world.log
    assert not world.wrong and not world.lost, (world.wrong[:1], world.lost[:1])
