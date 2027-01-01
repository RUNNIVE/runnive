# SPDX-FileCopyrightText: 2026 ORNel
# SPDX-License-Identifier: GPL-3.0-only
"""'이 사용처에만'은 녹화가 어떤 모양이든 사본을 만들어야 한다(2026-12-25 디버깅 2차).

입력 자리를 모의 실행 목록에서 찾아서, 드래그·우클릭·반복·꺼 둔 줄처럼 모의 실행이 멈추는 것이 하나라도 있으면
"장면을 다시 확인하세요."만 나왔다(보통 녹화 16가지 중 14가지).
"""
import copy
import json

import pytest

from backend import recording_media as media


def rec(*buttons, **more):
    n = len(buttons)
    return dict(dict(type="record", name="녹화", buttons=list(buttons), keys=[""] * n, coords=[[100 + i * 10, 200] for i in range(n)],
                     intervals=[.2] * n, interval_units=["s"] * n, durations=[50] * n, paths=[None] * n), **more)


CASES = {      # 녹화, 줄에 더할 것, 사이클에 더할 것, 옮길 입력
    "왼클릭만": (rec("left", "left", "left"), {}, {}, 2),
    "앞에 이동": (rec("move", "left"), {}, {}, 1),
    "앞에 우클릭": (rec("left", "right", "left"), {}, {}, 2),
    "우클릭 자체": (rec("left", "right"), {}, {}, 1),
    "더블클릭 자체": (rec("double"), {}, {}, 0),
    "휠 클릭 자체": (rec("left", "middle"), {}, {}, 1),
    "앞에 드래그": (rec("drag", "drag_end", "left"), {}, {}, 2),
    "앞에 스크롤": (rec("scroll_down", "left"), {}, {}, 1),
    "앞에 키": (rec("key_tap", "left", keys=["a", ""]), {}, {}, 1),
    "꺼 둔 줄": (rec("left", "left"), {"enabled": False}, {}, 1),
    "3번 반복 줄": (rec("left", "left"), {"loop_mode": "count", "loop_count": 3}, {}, 1),
    "줄 뒤 무작위 대기": (rec("left", "left"), {"interval_mode": "random", "interval_min": .5, "interval_max": 2}, {}, 1),
    "성공 확인 켠 녹화": (rec("left", "left", retry_enabled=True, retry_cond_index=0), {}, {}, 1),
    "배경 입력": (rec("left", "left", input_mode="background"), {}, {}, 1),
    "순서 정한 사이클": (rec("left", "left"), {}, {"action_order_str": "2-1"}, 1),
    "사이클 5번 반복": (rec("left", "left"), {}, {"loop_mode": "count", "loop_count": 5}, 1),
    "창 바인딩 켠 사이클": (rec("left", "left"), {}, {"window_binding": {"enabled": True, "title_pattern": "메모장"}}, 1),
}


@pytest.fixture
def desk(tmp_path, monkeypatch):
    import backend.server as server
    from backend.rehearsal_api import Service
    from macro_core import MacroEngine
    engine, lib = MacroEngine(), media.Library()
    for name, value in dict(engine=engine, _scenes=lib, DATA_DIR=str(tmp_path), SAVES_DIR=str(tmp_path / "saves"), _loop=None,
                            _OPENED_SEQ=[0], undo_history=type(server.undo_history)(), _undo_loose_pending=None).items():
        monkeypatch.setattr(server, name, value)
    yield server, engine, Service(lib, lambda: server._scene_rehearsal_snapshot(stable=True, locked=True), lambda: server.DATA_DIR)
    lib.close()


def place(desk, name):
    """첫 줄은 트리거, 둘째 줄과 다른 사이클이 같은 녹화를 쓴다. 입력마다 사진과 확인 그림이 있다."""
    server, engine, service = desk
    action, step, cycle, slot = copy.deepcopy(CASES[name])
    n = len(action["coords"])
    action.update(id="a", click_snaps={"이미지": "x"}, click_snap_slots=["이미지" if b in ("left", "right", "middle") else None for b in action["buttons"]])
    engine.actions, engine.action_order = {"a": action}, ["a"]
    engine.conditions = [{"cond_type": "image", "images": ["x"]}]
    row = lambda more: dict(dict(action_id="a", interval=0.0, interval_unit="s", interval_mode="fixed", loop_mode="once", loop_count=1), **more)
    engine.cycles = [dict(dict(name="A", loop_mode="once", loop_count=1), actions=[
                        {"type": "trigger", "cond_index": 0, "after_trigger": "resume"}, {"type": "trigger_end"}, row(step)], **cycle),
                     dict(name="B", actions=[row({})])]
    store = service.library.ensure(server.DATA_DIR)
    key, part = store.reserve()
    part.write_bytes(b"private-frame")
    geometry = dict(identity="w", scale=100, bounds=[0, 0, 1000, 800], window=[0, 0, 1000, 800], pixels=[1000, 800])
    store.publish(key, dict(kind="photo", times=[i * 100 for i in range(n)], offsets=[[0, 13]] * n, breaks=[], duration=n * 100,
                            geometry={str(i): geometry for i in range(n)}))
    service.library.links["a"] = [key, list(range(n)), media.signature(action)]
    context = service.call("scenarios", {"op": "context"})["context"]
    shown = dict(geometry, action="a", key=key, index=slot, box=[0, 0, 500, 400])
    return slot, dict(op="draft", **context, scope={"cycle": 0}, step=2, action="a", slot=slot, point=[556, 444], only=True,
                      shown=shown, pointer=[278, 222])


@pytest.mark.parametrize("name", CASES)
def test_어떤_녹화든_고른_줄만_사본을_쓴다(desk, name):
    from backend.rehearsal_compare import apply
    server, engine, service = desk
    slot, args = place(desk, name)
    before = copy.deepcopy(engine.actions["a"])
    draft = service.call("runs", args)
    assert draft["uses"] == [[0, 2], [1, 0]] and draft["slot"] == slot and draft["before"] == before["coords"][slot]
    assert list(engine.actions) == ["a"]
    assert apply(service, server, dict(args, approval=draft["approval"])) == {"status": "updated"}
    new = engine.cycles[0]["actions"][2]["action_id"]
    copied = engine.actions[new]
    assert new != "a" and engine.actions["a"] == before and engine.cycles[1]["actions"][0]["action_id"] == "a"
    assert copied["coords"][slot] == [556, 444] and copied["coords"][:slot] == before["coords"][:slot]
    assert copied["click_snap_slots"] == [None if i == slot else k for i, k in enumerate(before["click_snap_slots"])]
    same = set(before) - {"id", "name", "coords", "click_snap_slots"}
    assert {k: copied[k] for k in same} == {k: before[k] for k in same}
    assert service.library.links[new][1:] == [list(range(len(before["coords"]))), media.signature(copied)]
    undone = server.undo_action(server.UndoRequest(force=True))
    assert undone["status"] == "undone" and list(engine.actions) == ["a"] and engine.cycles[0]["actions"][2]["action_id"] == "a"


def test_연_뒤에_바뀌었거나_가리키는_곳이_다르면_거절한다(desk):
    from backend.rehearsal_compare import apply
    server, engine, service = desk
    slot, args = place(desk, "앞에 드래그")
    bad = [dict(step=0), dict(step=9), dict(step=-1), dict(slot=0), dict(slot=9), dict(action="b"), dict(scope={"cycle": 5}),
           dict(scope={"action": "a"}), dict(point=[1, 1]), dict(macro_revision="old")]
    for change in bad:
        with pytest.raises((ValueError, KeyError, LookupError)):
            service.call("runs", dict(args, **change))
    draft = service.call("runs", args)
    engine.actions["a"]["coords"][0] = [1, 2]                       # 묻는 동안 다른 곳에서 바뀜
    state = json.dumps([engine.actions, engine.cycles], ensure_ascii=False)
    with pytest.raises(ValueError):
        apply(service, server, dict(args, approval=draft["approval"]))
    engine.actions["a"]["coord_space"] = "relative"
    args.update(service.call("scenarios", {"op": "context"})["context"])
    with pytest.raises(ValueError):
        service.call("runs", args)
    engine.actions["a"].pop("coord_space")
    assert json.dumps([engine.actions, engine.cycles], ensure_ascii=False) == state


def test_실행_중에는_사본을_만들지_않는다(desk, monkeypatch):
    from fastapi import FastAPI
    from fastapi.testclient import TestClient
    from backend import rehearsal_api
    server, engine, service = desk
    _, args = place(desk, "앞에 드래그")
    monkeypatch.setattr(server, "_scene_session", lambda _r: True)
    monkeypatch.setattr(rehearsal_api, "require_desktop", lambda *_: None)
    monkeypatch.setattr(server, "_main_window_hwnd", lambda: 3)
    monkeypatch.setattr(server.recording_media, "viewer", lambda *_a, **_k: True)
    app = FastAPI()
    app.include_router(rehearsal_api.desktop_router(server))
    client = TestClient(app)
    body = dict(args, ticket="a" * 32, page="p")
    engine.is_running = True
    assert client.post("/api/rehearsal/runs", json=body).json() == {"status": "blocked"}
    engine.is_running = False
    draft = client.post("/api/rehearsal/runs", json=body).json()
    engine.is_running = True
    assert client.post("/api/rehearsal/apply", json=dict(body, approval=draft["approval"])).json() == {"status": "blocked"}
    assert list(engine.actions) == ["a"]
    engine.is_running = False
    assert client.post("/api/rehearsal/apply", json=dict(body, approval=draft["approval"])).json() == {"status": "updated"}
    assert len(engine.actions) == 2
