# SPDX-FileCopyrightText: 2026 ORNel
# SPDX-License-Identifier: GPL-3.0-only
"""녹화 검토 창과 화면 녹화 편집기가 서버에 기대는 것들.

- 검토 창은 원본 이벤트를 행동 단위로 묶고 위치판에 찍는다. 그러려면 이벤트마다 좌표와
  녹화 시작으로부터의 시각이 필요하다. 원본 대기 버퍼는 건드리지 않아야 한다.
- 편집기는 이벤트 수백 개를 번호 원 대신 모양(경로·×N 스크롤·클릭)으로 실제 화면에 그린다.
  숨겨 둔 이동 점이 여전히 클릭을 가로채면 빈 곳을 눌렀는데 목록이 튄다.
"""
import copy

import mouse
import json
from concurrent.futures import ThreadPoolExecutor
from threading import Barrier, Event, current_thread

import pytest
from fastapi.testclient import TestClient

import backend.server as server
from macro_core import MacroEngine


def _engine_with_pending(steps):
    engine = MacroEngine()
    engine.update_status = lambda *_a, **_k: None
    engine._pending_record_steps = steps
    return engine


def _steps():
    path = [(10 + k, 20 + k) for k in range(100)]
    return [
        {"type": "move", "x": 1, "y": 2, "duration_ms": 0.0, "path": None, "timestamp": 100.0},
        {"type": "left", "x": 5, "y": 6, "duration_ms": 80.0, "path": None, "timestamp": 100.5},
        {"type": "key_tap", "key": "a", "x": 5, "y": 6, "duration_ms": 0, "path": None, "timestamp": 101.25},
        {"type": "drag", "x": 10, "y": 20, "end_x": 109, "end_y": 119, "duration_ms": 400.0,
         "path": path, "timestamp": 102.0},
    ]


def test_녹화_검토_목록에_위치와_시각이_붙고_원본은_그대로다():
    engine = _engine_with_pending(_steps())
    before = copy.deepcopy(engine._pending_record_steps)
    real = server.engine
    server.engine = engine
    try:
        res = server.get_pending_record()
    finally:
        server.engine = real

    events = res["events"]
    assert [e["t"] for e in events] == [0.0, 0.5, 1.25, 2.0]
    assert (events[1]["x"], events[1]["y"]) == (5, 6)
    assert events[2]["key"] == "a"
    assert (events[3]["end_x"], events[3]["end_y"]) == (109, 119)
    # 드래그 경로는 표시용이라 솎는다. 양끝은 반드시 남는다.
    assert len(events[3]["path"]) == 40
    assert events[3]["path"][0] == [10, 20] and events[3]["path"][-1] == [109, 119]
    # 예전 요약 칸도 그대로 있다.
    assert events[1]["label"].startswith("좌클릭")
    assert "screen" in res
    assert engine._pending_record_steps == before, "검토용 값을 만들다가 원본을 변경했습니다"
    # AI 에이전트의 녹화 미리보기에도 나가는 요약에는 좌표·경로를 싣지 않는다.
    assert set(engine.get_pending_record_events()[0]) == {"index", "type", "label", "duration_ms"}


def test_위치_정리가_실패해도_녹화_목록은_나온다():
    engine = _engine_with_pending(_steps())
    notes = []

    def broken():
        raise RuntimeError("boom")

    engine.get_pending_record_timeline = broken
    engine._log_and_notify = lambda msg, exc=None, **_k: notes.append(msg)
    real = server.engine
    server.engine = engine
    try:
        res = server.get_pending_record()
    finally:
        server.engine = real
    assert len(res["events"]) == 4, "보기 좋게 하는 값 때문에 방금 녹화한 것을 확정할 수 없게 되면 안 됩니다"
    assert notes


def test_pending_timeline_starts_at_the_earliest_input_even_if_it_finishes_later(monkeypatch):
    _, click, key, drag = _steps()
    drag["timestamp"] = 100.0
    drag["duration_ms"] = 1500.0
    click["timestamp"] = 102.0
    pending = [key, drag, click]  # The key can finish while the drag is still held.
    owner = _engine_with_pending(pending)
    monkeypatch.setattr(server, "engine", owner)

    events = server.get_pending_record()["events"]
    assert [(event["index"], event["type"], event["t"]) for event in events] == [
        (0, "key_tap", 1.25), (1, "drag", 0.0), (2, "left", 2.0),
    ]
    assert owner._pending_record_steps == pending


@pytest.mark.parametrize("path", [
    "/api/record/commit", "/api/simple/record/commit", "/api/record/discard",
])
def test_stale_recording_review_cannot_consume_a_replacement(monkeypatch, path):
    owner = _engine_with_pending(_steps())
    monkeypatch.setattr(server, "engine", owner)
    monkeypatch.setattr(server, "_loop", None)
    monkeypatch.setattr(server, "save_snapshot", lambda *_: None)
    origin = server.LOCAL_ORIGINS[0]
    client = TestClient(server.app, base_url=origin, client=("127.0.0.1", 51031))

    old = client.get("/api/record/pending").json()
    old_id = old.get("review_id") or "older-review"
    replacement = [copy.deepcopy(_steps()[1])]
    replacement[0]["x"] = 401
    owner.recorded_steps = replacement
    owner.is_recording = True        # Synthetic buffer only, with no installed hooks.
    owner.stop_recording()

    reply = client.post(path, json={"review_id": old_id, "drop_indices": [0]})
    assert reply.status_code == 409, reply.json()
    assert reply.json()["reason"] == "record_review_changed"
    assert owner._pending_record_steps == replacement and not owner.actions

    opened = client.get("/api/record/pending").json()
    assert opened["review_id"] and opened["review_id"] != old_id
    assert opened["events"][0]["x"] == 401
    accepted = client.post(path, json={"review_id": opened["review_id"], "drop_indices": []})
    assert accepted.status_code == 200, accepted.json()
    assert accepted.json()["status"] == ("discarded" if path.endswith("/discard") else "committed")
    assert not owner._pending_record_steps
    assert client.post(path, json={"review_id": opened["review_id"]}).status_code == 409


@pytest.mark.parametrize("transition", ["new", "load"])
def test_reopening_the_same_macro_content_expires_a_recording_review(monkeypatch, tmp_path, transition):
    owner = _engine_with_pending(_steps())
    monkeypatch.setattr(server, "engine", owner)
    monkeypatch.setattr(server, "_loop", None)
    monkeypatch.setattr(server, "_OPENED_FILE", {"name": None, "sha": None})
    monkeypatch.setattr(server, "SAVES_DIR", str(tmp_path))
    monkeypatch.setattr(server, "_count_opened", lambda: None)
    monkeypatch.setattr(server, "add_recent_file", lambda *_: None)
    monkeypatch.setattr(server, "save_snapshot", lambda *_: None)
    client = TestClient(server.app, base_url=server.LOCAL_ORIGINS[0], client=("127.0.0.1", 51031))

    if transition == "new":
        body, success = {}, "new"
    else:
        filename = "synthetic-review.json"
        (tmp_path / filename).write_text(json.dumps(owner.macro_data_dict()), encoding="utf-8")
        body, success = {"filename": filename}, "loaded"
    endpoint = "/api/engine/" + transition
    assert client.post(endpoint, json=body).json()["status"] == success
    draft = client.get("/api/record/pending").json()
    first_destination = (server._OPENED_FILE["name"], owner.macro_fingerprint())
    if transition == "load":
        assert client.post(endpoint, json={"filename": "missing-review.json"}).json()["status"] == "error"
        assert client.get("/api/record/pending").json()["review_id"] == draft["review_id"]
    assert client.post(endpoint, json=body).json()["status"] == success
    assert (server._OPENED_FILE["name"], owner.macro_fingerprint()) == first_destination

    late = client.post("/api/record/commit", json={"review_id": draft["review_id"]})
    assert late.status_code == 409, late.json()
    assert late.json()["reason"] == "record_review_changed"
    assert not owner.actions

    refreshed = client.get("/api/record/pending").json()
    assert refreshed["events"] == draft["events"]
    assert refreshed["review_id"] != draft["review_id"]
    accepted = client.post("/api/record/commit", json={"review_id": refreshed["review_id"]})
    assert accepted.json()["status"] == "committed"
    assert len(owner.actions) == 1


@pytest.mark.parametrize("path", ["/api/record/commit", "/api/simple/record/commit"])
def test_changing_the_selected_cycle_expires_the_recording_review(monkeypatch, path):
    owner = _engine_with_pending([_steps()[1]])
    owner.cycles.append(copy.deepcopy(owner.cycles[0]))
    owner.cycles[1]["name"] = "다른 사이클"
    monkeypatch.setattr(server, "engine", owner)
    monkeypatch.setattr(server, "_loop", None)
    monkeypatch.setattr(server, "save_snapshot", lambda *_: None)
    client = TestClient(server.app, base_url=server.LOCAL_ORIGINS[0], client=("127.0.0.1", 51031))

    opened = client.get("/api/record/pending").json()
    select = "/api/cycle/select"
    assert client.post(select, json={"cycle_index": 0}).json()["status"] == "selected"
    assert client.get("/api/record/pending").json()["review_id"] == opened["review_id"]
    assert client.post(select, json={"cycle_index": 1}).json()["status"] == "selected"

    late = client.post(path, json={"review_id": opened["review_id"]})
    assert late.status_code == 409, late.json()
    assert late.json()["reason"] == "record_review_changed"
    assert not owner.actions
    refreshed = client.get("/api/record/pending").json()
    assert refreshed["events"] == opened["events"]
    assert refreshed["review_id"] != opened["review_id"]

    accepted = client.post(path, json={"review_id": refreshed["review_id"]})
    assert accepted.json()["status"] == "committed"
    assert not owner.cycles[0]["actions"]
    assert len(owner.cycles[1]["actions"]) == 1


@pytest.mark.parametrize("operation", ["add", "delete"])
def test_replacing_the_recording_destination_cycle_expires_the_review(monkeypatch, operation):
    owner = _engine_with_pending([_steps()[1]])
    original = owner.cycles[0]
    owner.cycles.append(copy.deepcopy(original))
    owner.cycles[1]["name"] = "남은 사이클"
    monkeypatch.setattr(server, "engine", owner)
    monkeypatch.setattr(server, "_loop", None)
    monkeypatch.setattr(server, "save_snapshot", lambda *_: None)
    client = TestClient(server.app, base_url=server.LOCAL_ORIGINS[0], client=("127.0.0.1", 51031))
    draft = client.get("/api/record/pending").json()

    if operation == "delete":
        assert client.post("/api/cycle/delete", json={"cycle_index": 0}).json()["status"] == "deleted"
        assert owner.current_cycle_idx == 0  # Same index, different destination.
    else:
        assert client.post("/api/cycle/add").json()["status"] == "added"
    destination = owner.cycles[owner.current_cycle_idx]
    assert destination is not original

    stale = client.post("/api/record/commit", json={"review_id": draft["review_id"]})
    assert stale.status_code == 409, stale.json()
    assert not owner.actions and not destination["actions"]

    refreshed = client.get("/api/record/pending").json()
    assert refreshed["events"] == draft["events"]
    accepted = client.post("/api/record/commit", json={"review_id": refreshed["review_id"]})
    assert accepted.json()["status"] == "committed"
    assert len(destination["actions"]) == 1


def test_changing_the_simple_sequence_destination_expires_the_review(monkeypatch):
    owner = _engine_with_pending([_steps()[1]])
    owner.cycles.append(copy.deepcopy(owner.cycles[0]))
    owner.global_sequence = [{"type": "cycle", "cycle_index": 0}]
    monkeypatch.setattr(server, "engine", owner)
    monkeypatch.setattr(server, "_loop", None)
    monkeypatch.setattr(server, "save_snapshot", lambda *_: None)
    client = TestClient(server.app, base_url=server.LOCAL_ORIGINS[0], client=("127.0.0.1", 51031))

    draft = client.get("/api/record/pending").json()
    changed = client.post("/api/settings/global_sequence",
                          json={"sequence": [{"type": "cycle", "cycle_index": 1}]})
    assert changed.json()["status"] == "updated", changed.json()
    assert owner.current_cycle_idx == 0
    assert server.simple_mode.inspect_engine(owner)["cycle_index"] == 1

    path = "/api/simple/record/commit"
    stale = client.post(path, json={"review_id": draft["review_id"]})
    assert stale.status_code == 409, stale.json()
    assert stale.json()["reason"] == "record_review_changed"
    assert not owner.actions

    refreshed = client.get("/api/record/pending").json()
    assert refreshed["events"] == draft["events"]
    assert refreshed["review_id"] != draft["review_id"]
    assert client.post(path, json={"review_id": refreshed["review_id"]}).json()["status"] == "committed"
    assert not owner.cycles[0]["actions"]
    assert len(owner.cycles[1]["actions"]) == 1


def test_changing_action_placement_expires_the_recording_review(monkeypatch):
    owner = _engine_with_pending([_steps()[1]])
    monkeypatch.setattr(server, "engine", owner)
    monkeypatch.setattr(server, "_loop", None)
    monkeypatch.setattr(server, "save_snapshot", lambda *_: None)
    client = TestClient(server.app, base_url=server.LOCAL_ORIGINS[0], client=("127.0.0.1", 51031))

    draft = client.get("/api/record/pending").json()
    assert client.post("/api/actions/placement", json={"place": False}).json()["status"] == "ok"

    path = "/api/record/commit"
    stale = client.post(path, json={"review_id": draft["review_id"]})
    assert stale.status_code == 409, stale.json()
    assert stale.json()["reason"] == "record_review_changed"
    assert not owner.actions

    refreshed = client.get("/api/record/pending").json()
    assert refreshed["events"] == draft["events"]
    assert refreshed["review_id"] != draft["review_id"]
    assert client.post(path, json={"review_id": refreshed["review_id"]}).json()["status"] == "committed"
    assert len(owner.actions) == 1
    assert not owner.cycles[0]["actions"]


def test_simple_recording_adds_a_step_when_advanced_placement_is_off(monkeypatch):
    owner = _engine_with_pending([_steps()[1]])
    owner.cycles.append(copy.deepcopy(owner.cycles[0]))
    owner.global_sequence = [{"type": "cycle", "cycle_index": 1}]
    monkeypatch.setattr(server, "engine", owner)
    monkeypatch.setattr(server, "_loop", None)
    monkeypatch.setattr(server, "save_snapshot", lambda *_: None)
    client = TestClient(server.app, base_url=server.LOCAL_ORIGINS[0], client=("127.0.0.1", 51031))

    placement = client.post("/api/actions/placement", json={"place": False})
    assert placement.json() == {"status": "ok", "place": False}
    assert owner.current_cycle_idx == 0
    draft = client.get("/api/record/pending").json()

    reply = client.post("/api/simple/record/commit", json={"review_id": draft["review_id"]})
    result = reply.json()
    assert reply.status_code == 200 and result["status"] == "committed", result
    assert result["cycle_index"] == 1 and result["action_count"] == 1, result
    assert result["split"] is True
    assert not owner.cycles[0]["actions"]
    step, = owner.cycles[1]["actions"]
    action = owner.actions[step["action_id"]]
    assert action["type"] == "single" and action["coords"] == [(5, 6)]
    assert owner.place_new_actions is False


def test_simple_recording_keeps_each_click_verification_when_it_splits(monkeypatch):
    first = {**_steps()[1], "snap": "synthetic-click-sample"}
    other = {**_steps()[1], "x": 60, "y": 40, "timestamp": 102.0}
    owner = _engine_with_pending([first, other])
    monkeypatch.setattr(server, "engine", owner)
    monkeypatch.setattr(server, "_loop", None)
    monkeypatch.setattr(server, "save_snapshot", lambda *_: None)
    monkeypatch.setattr("window_utils.scale_percent_for_regions", lambda _regions: 125)
    draft = server.get_pending_record()
    saved = server.commit_simple_recording(server.RecordCommitRequest(review_id=draft["review_id"]))

    assert saved["status"] == "committed" and saved["split"] is True
    first_step, other_step = owner.cycles[0]["actions"]
    checked = owner.actions[first_step["action_id"]]
    plain = owner.actions[other_step["action_id"]]
    assert checked["click_snaps"] == {"left@5,6": "synthetic-click-sample"}
    assert checked["verify_clicks"] is True and checked["verify_on_error"] == "stop"
    assert checked["snap_scale"] == 125 and checked["durations"] == [80.0]
    assert plain["type"] == "single" and not plain.get("click_snaps")


def test_simple_recording_keeps_a_curved_drag_and_the_following_click(monkeypatch):
    stroke = [[10, 20], [50, 91], [109, 119]]
    drag = {**_steps()[3], "path": stroke, "timestamp": 100.0}
    click = {**_steps()[1], "timestamp": 101.0}
    owner = _engine_with_pending([drag, click])
    monkeypatch.setattr(server, "engine", owner)
    monkeypatch.setattr(server, "_loop", None)
    monkeypatch.setattr(server, "save_snapshot", lambda *_: None)
    draft = server.get_pending_record()

    saved = server.commit_simple_recording(server.RecordCommitRequest(review_id=draft["review_id"]))

    assert saved["status"] == "committed" and saved["split"] is True
    drag_step, click_step = owner.cycles[0]["actions"]
    drag_action = owner.actions[drag_step["action_id"]]
    assert drag_action["buttons"] == ["drag", "drag_end"]
    assert drag_action["paths"][0] == stroke
    assert drag_action["durations"] == [400.0, 0]
    assert drag_step["interval"] == pytest.approx(0.6)
    assert owner.actions[click_step["action_id"]]["coords"] == [(5, 6)]


def test_record_action_edit_keeps_pictures_on_the_submitted_click_slots(monkeypatch):
    owner = _engine_with_pending([])
    aid = owner._create_action_entry("record", [(5, 6), (5, 6), (5, 6)])
    action = owner.actions[aid]
    action.update(
        buttons=["left", "left", "left"], click_snap_slots=["slot:0", None, "slot:2"],
        click_snaps={"slot:0": "first", "slot:2": "third"},
    )
    monkeypatch.setattr(server, "engine", owner)
    monkeypatch.setattr(server, "save_snapshot", lambda: None)
    monkeypatch.setattr(server, "_loop", None)

    invalid = server.edit_action(server.ActionEditRequest(
        action_id=aid, coords=[[5, 6]], buttons=["left"], click_snap_slots=["nonexistent"],
    ))
    assert invalid["status"] == "error"
    assert action["click_snap_slots"] == ["slot:0", None, "slot:2"]

    accepted = server.edit_action(server.ActionEditRequest(
        action_id=aid, coords=[[5, 6], [5, 6]], buttons=["left", "left"], click_snap_slots=["slot:2", None],
    ))
    assert accepted["status"] == "updated"
    assert action["click_snap_slots"] == ["slot:2", None]
    assert action["click_snaps"] == {"slot:2": "third"}


def test_record_action_edit_keeps_a_legacy_picture_after_moving_its_click(monkeypatch):
    owner = _engine_with_pending([])
    aid = owner._create_action_entry("record", [(-10, 20), (30, 40)])
    action = owner.actions[aid]
    action.update(buttons=["right", "move"], verify_clicks=True,
                  click_snaps={"right@-10,20": "synthetic-picture", "left@30,40": "orphaned"})
    monkeypatch.setattr(server, "engine", owner)
    monkeypatch.setattr(server, "save_snapshot", lambda: None)
    monkeypatch.setattr(server, "_loop", None)

    accepted = server.edit_action(server.ActionEditRequest(
        action_id=aid, coords=[[-18, 20], [30, 40]], buttons=["right", "move"],
        click_snap_slots=["right@-10,20", None],
    ))

    assert accepted["status"] == "updated"
    assert owner._recorded_click_picture(action, (-18, 20), "right", 0) == "synthetic-picture"
    assert owner._recorded_click_picture(action, (30, 40), "left", 1) is None
    assert list(action["click_snaps"].values()) == ["synthetic-picture"]
    assert action["verify_clicks"] is True


def test_split_multi_click_edit_keeps_its_middle_button_and_picture(monkeypatch):
    from script_format import generate_script, parse_script

    owner = _engine_with_pending([{
        **_steps()[1], "type": "middle", "snap": "synthetic-middle-picture",
    }])
    monkeypatch.setattr(server, "engine", owner)
    monkeypatch.setattr(server, "save_snapshot", lambda *_args: None)
    monkeypatch.setattr(server, "_loop", None)
    draft = server.get_pending_record()
    saved = server.commit_simple_recording(server.RecordCommitRequest(review_id=draft["review_id"]))
    assert saved["status"] == "committed" and saved["split"] is True
    aid = owner.cycles[0]["actions"][0]["action_id"]
    action = owner.actions[aid]
    assert action["type"] == "multi"
    assert action["click_snaps"] == {"middle@5,6": "synthetic-middle-picture"}

    accepted = server.edit_action(server.ActionEditRequest(
        action_id=aid, coords=[[8, 9]], buttons=["middle"], click_snap_slots=["middle@5,6"],
    ))

    assert accepted["status"] == "updated"
    assert action["buttons"] == ["middle"]
    assert owner._recorded_click_picture(action, (8, 9), "middle", 0) == "synthetic-middle-picture"
    restored = parse_script(generate_script(owner.macro_data_dict()))
    restored_id = restored["cycles"][0]["actions"][0]["action_id"]
    restored_action = restored["actions"][restored_id]
    assert restored_action["coords"] == [[8, 9]]
    assert restored_action["buttons"] == ["middle"]
    assert owner._recorded_click_picture(restored_action, (8, 9), "middle", 0) == "synthetic-middle-picture"


def test_script_round_trip_keeps_split_click_pictures(monkeypatch):
    from script_format import generate_script, parse_script

    owner = _engine_with_pending([{
        **_steps()[1], "duration_ms": 100.0, "snap": "synthetic-left-picture",
    }])
    monkeypatch.setattr(server, "engine", owner)
    monkeypatch.setattr(server, "save_snapshot", lambda *_args: None)
    monkeypatch.setattr(server, "_loop", None)
    draft = server.get_pending_record()
    saved = server.commit_simple_recording(server.RecordCommitRequest(review_id=draft["review_id"]))
    assert saved["status"] == "committed" and saved["split"] is True
    aid = owner.cycles[0]["actions"][0]["action_id"]
    action = owner.actions[aid]
    assert action["type"] == "multi"
    assert action["click_snaps"] == {"left@5,6": "synthetic-left-picture"}

    restored = parse_script(generate_script(owner.macro_data_dict()))
    restored_id = restored["cycles"][0]["actions"][0]["action_id"]
    restored_action = restored["actions"][restored_id]
    assert owner._recorded_click_picture(restored_action, (5, 6), "left", 0) == "synthetic-left-picture"
    assert restored_action["verify_on_error"] == "stop"


def test_advanced_review_survives_simple_eligibility_changing_on_the_same_cycle(monkeypatch):
    owner = _engine_with_pending([_steps()[1]])
    owner.global_sequence = [{"type": "cycle", "cycle_index": 0}]
    monkeypatch.setattr(server, "engine", owner)
    monkeypatch.setattr(server, "_loop", None)
    monkeypatch.setattr(server, "save_snapshot", lambda *_: None)
    client = TestClient(server.app, base_url=server.LOCAL_ORIGINS[0], client=("127.0.0.1", 51031))

    draft = client.get("/api/record/pending").json()
    changed = client.post("/api/settings/global_sequence",
                          json={"sequence": [{"type": "cycle", "cycle_index": 0,
                                              "loop_mode": "count", "loop_count": 2}]})
    assert changed.json()["status"] == "updated", changed.json()
    assert not server.simple_mode.inspect_engine(owner)["compatible"]
    assert client.get("/api/record/pending").json()["review_id"] == draft["review_id"]

    accepted = client.post("/api/record/commit", json={"review_id": draft["review_id"]})
    assert accepted.json()["status"] == "committed", accepted.json()
    assert len(owner.cycles[0]["actions"]) == 1


def test_simple_trigger_preparation_cannot_move_the_destination_during_commit(monkeypatch):
    owner = _engine_with_pending([_steps()[1]])
    owner.cycles.append(copy.deepcopy(owner.cycles[0]))
    owner.global_sequence = [{"type": "cycle", "cycle_index": 1}]
    owner.conditions = [{"name": "준비 확인"}]
    monkeypatch.setattr(server, "engine", owner)
    monkeypatch.setattr(server, "_loop", None)
    monkeypatch.setattr(server, "save_snapshot", lambda *_: None)
    draft = server.get_pending_record()["review_id"]

    checking, trigger_reached_lock, release = Event(), Event(), Event()
    original_commit = owner.commit_recording
    document_lock = server._RECORD_REVIEW_DOCUMENT_LOCK

    class ObservedLock:
        def __enter__(self):
            if current_thread().name.startswith("simple-trigger"):
                trigger_reached_lock.set()
            return document_lock.__enter__()

        def __exit__(self, *exc):
            return document_lock.__exit__(*exc)

    def pause_before_append(indices):
        checking.set()
        assert release.wait(timeout=5)
        return original_commit(indices)

    def add_trigger():
        try:
            return server.add_simple_trigger(server.SimpleTriggerRequest(condition_index=0))
        finally:
            # Before the lock fix this route finishes, including its cycle reselection.
            trigger_reached_lock.set()

    monkeypatch.setattr(server, "_RECORD_REVIEW_DOCUMENT_LOCK", ObservedLock())
    monkeypatch.setattr(owner, "commit_recording", pause_before_append)
    with (ThreadPoolExecutor(max_workers=1) as recorder,
          ThreadPoolExecutor(max_workers=1, thread_name_prefix="simple-trigger") as editor):
        committed = recorder.submit(server.commit_record, server.RecordCommitRequest(review_id=draft))
        try:
            assert checking.wait(timeout=5)
            trigger = editor.submit(add_trigger)
            assert trigger_reached_lock.wait(timeout=5)
        finally:
            release.set()
        assert committed.result(timeout=8)["status"] == "committed"
        trigger.result(timeout=8)

    assert len(owner.cycles[0]["actions"]) == 1
    assert not owner.cycles[1]["actions"]


def test_recording_commit_cannot_cross_a_document_change_in_progress(monkeypatch):
    owner = _engine_with_pending([_steps()[1]])
    monkeypatch.setattr(server, "engine", owner)
    monkeypatch.setattr(server, "_loop", None)
    monkeypatch.setattr(server, "_OPENED_FILE", {"name": None, "sha": None})
    monkeypatch.setattr(server, "_count_opened", lambda: None)
    monkeypatch.setattr(server, "save_snapshot", lambda *_: None)
    draft_id = server.get_pending_record()["review_id"]
    replaced, submitted, release = Event(), Event(), Event()
    restore = owner._restore_macro_data

    def pause_during_restore(data):
        restore(data)
        replaced.set()
        assert release.wait(timeout=5)

    def commit():
        submitted.set()
        return server.commit_record(server.RecordCommitRequest(review_id=draft_id))

    monkeypatch.setattr(owner, "_restore_macro_data", pause_during_restore)
    with ThreadPoolExecutor(max_workers=2) as pool:
        new_document = pool.submit(server.new_macro)
        try:
            assert replaced.wait(timeout=5)
            late_commit = pool.submit(commit)
            assert submitted.wait(timeout=5)
        finally:
            release.set()
        assert new_document.result(timeout=8)["status"] == "new"
        response = late_commit.result(timeout=8)

    assert getattr(response, "status_code", None) == 409, response
    assert owner._pending_record_steps and not owner.actions


def test_recording_publishes_its_undo_state_before_another_document_can_open(monkeypatch):
    owner = _engine_with_pending([_steps()[1]])
    monkeypatch.setattr(server, "engine", owner)
    monkeypatch.setattr(server, "_loop", None)
    monkeypatch.setattr(server, "_OPENED_FILE", {"name": None, "sha": None})
    monkeypatch.setattr(server, "_count_opened", lambda: None)
    monkeypatch.setattr(server, "save_snapshot", lambda *_: None)
    draft_id = server.get_pending_record()["review_id"]
    opened_during_publish = []

    def try_opening_another_document():
        gate = server._RECORD_REVIEW_DOCUMENT_LOCK
        if not gate.acquire(blocking=False):
            return False
        try:
            return server.new_macro()["status"] == "new"
        finally:
            gate.release()

    def publish():
        if owner.actions:
            # A competing document operation must wait until this publication completes.
            with ThreadPoolExecutor(max_workers=1) as pool:
                opened_during_publish.append(pool.submit(try_opening_another_document).result(timeout=5))

    monkeypatch.setattr(server, "broadcast_state_update", publish)
    result = server.commit_record(server.RecordCommitRequest(review_id=draft_id))

    assert result["status"] == "committed"
    assert opened_during_publish == [False]
    assert result["action_id"] in owner.actions


def test_simultaneous_advanced_and_simple_requests_consume_the_review_once(monkeypatch):
    owner = _engine_with_pending([_steps()[1]])
    monkeypatch.setattr(server, "engine", owner)
    monkeypatch.setattr(server, "_loop", None)
    undo_writes = []
    monkeypatch.setattr(server, "save_snapshot", undo_writes.append)
    origin = server.LOCAL_ORIGINS[0]
    review_id = server.get_pending_record()["review_id"]
    ready = Barrier(2)

    def submit(path):
        client = TestClient(server.app, base_url=origin, client=("127.0.0.1", 51031))
        try:
            ready.wait(timeout=5)
            return client.post(path, json={"review_id": review_id})
        finally:
            client.close()

    with ThreadPoolExecutor(max_workers=2) as pool:
        advanced = pool.submit(submit, "/api/record/commit")
        simple = pool.submit(submit, "/api/simple/record/commit")
        responses = [advanced.result(timeout=12), simple.result(timeout=12)]

    assert sorted(reply.status_code for reply in responses) == [200, 409]
    assert next(reply.json()["status"] for reply in responses if reply.status_code == 200) == "committed"
    assert next(reply.json()["reason"] for reply in responses if reply.status_code == 409) == "record_review_changed"
    assert len(owner.actions) == len(undo_writes) == 1
    assert not owner._pending_record_steps


@pytest.mark.parametrize("has_previous_recording", [True, False])
def test_empty_new_capture_reopens_any_previous_review(monkeypatch, has_previous_recording):
    owner = _engine_with_pending(_steps() if has_previous_recording else [])
    monkeypatch.setattr(server, "engine", owner)
    monkeypatch.setattr(server, "broadcast_state_update", lambda: None)
    monkeypatch.setattr(server, "_restore_user_window", lambda *_: None)
    commands = []
    monkeypatch.setattr(server, "broadcast_ui_command", commands.append)
    before = server.get_pending_record()
    owner.is_recording = True
    owner.recorded_steps = []
    owner.state = "RECORDING"

    assert server.toggle_record()["status"] == "stopped"

    after = server.get_pending_record()
    assert after["events"] == before["events"]
    assert after["review_id"] == before["review_id"]
    assert commands == (["open_record_preview"] if has_previous_recording else [])


def test_failed_new_capture_preserves_the_pending_recording_metadata(monkeypatch):
    owner = _engine_with_pending([])
    owner.recorded_steps = _steps()[1:3]
    owner.is_recording = True
    owner._record_relative_origin = (3, 4)
    owner._record_ime_hangul = True
    owner._record_keyboard_layout = "00000412"
    monkeypatch.setattr(server, "engine", owner)
    monkeypatch.setattr(server, "_loop", None)
    monkeypatch.setattr(server, "save_snapshot", lambda *_: None)
    owner.stop_recording()
    opened = server.get_pending_record()

    monkeypatch.setattr(owner, "_current_cycle_record_origin", lambda: (100, 200))
    monkeypatch.setattr("backend.recording_overlay.RecordingOverlay", lambda *_: None)
    monkeypatch.setattr("mouse.hook", lambda *_: None)
    monkeypatch.setattr("keyboard.hook", lambda *_: None)
    assert owner.start_recording() is False

    reopened = server.get_pending_record()
    assert reopened["review_id"] == opened["review_id"]
    assert reopened["keyboard_layout"] == "00000412"
    assert reopened["ime_hangul"] is True
    result = server.commit_record(server.RecordCommitRequest(review_id=opened["review_id"]))
    action = owner.actions[result["action_id"]]
    assert list(action["coords"][0]) == [2, 2]
    assert action["ime_hangul"] is True
    assert action["keyboard_layout"] == "00000412"


def test_simple_recording_with_every_input_excluded_does_not_change_the_macro(monkeypatch):
    down, up = (dict(_steps()[2], type=kind, key="ctrl") for kind in ("key_down", "key_up"))
    owner = _engine_with_pending([down, up])
    owner.mark_saved()
    monkeypatch.setattr(server, "engine", owner)
    monkeypatch.setattr(server, "_loop", None)
    undo_writes = []
    monkeypatch.setattr(server, "save_snapshot", undo_writes.append)
    before = server._capture_snapshot()
    client = TestClient(server.app, base_url=server.LOCAL_ORIGINS[0], client=("127.0.0.1", 51031))
    opened = client.get("/api/record/pending").json()

    accepted = client.post("/api/simple/record/commit", json={
        "review_id": opened["review_id"], "drop_indices": [0],
    })

    assert accepted.status_code == 200 and accepted.json()["status"] == "empty"
    assert not owner._pending_record_steps and not undo_writes
    assert server._capture_snapshot() == before
    assert not owner.is_dirty()


def test_화면녹화_편집기에서는_보이는_표시만_눌러_고르고_끄는_표시가_따라온다():
    saved = (server.editor_active, server.editor_current_points, server.editor_drag_index,
             server.editor_overlay_instance, getattr(server, "editor_interactive", None),
             getattr(server, "editor_last_shapes", None), server.broadcast_event, mouse.get_position)
    sent = []
    pos = [(100, 100)]
    try:
        server.editor_active = True
        server.editor_overlay_instance = None
        server.editor_current_points = [[100, 100], [300, 300]]
        server.editor_drag_index = -1
        # 0번(이동 점)은 "중요 행동" 보기에서 감춰져 있고, 1번(스크롤 ×12)만 보인다.
        server.editor_interactive = {1}
        server.editor_last_shapes = [{"kind": "scroll", "index": 1, "x": 300, "y": 300, "count": 12}]
        server.broadcast_event = lambda evt: sent.append(evt)
        mouse.get_position = lambda: pos[0]

        server._editor_mouse_click_handler(mouse.ButtonEvent("down", "left", 0.0))
        assert not sent and server.editor_drag_index == -1, "감춘 이동 점이 클릭을 가로챘습니다"

        pos[0] = (302, 298)
        server._editor_mouse_click_handler(mouse.ButtonEvent("down", "left", 0.1))
        assert sent[-1] == {"type": "point_clicked", "index": 1}

        pos[0] = (340, 320)
        server._editor_mouse_click_handler(mouse.ButtonEvent("up", "left", 0.2))
        assert sent[-1]["type"] == "point_drag_end" and sent[-1]["index"] == 1
        # 프론트가 다시 그려 보내기 전에도 처음 잡은 오프셋만큼 떨어진 자리에 표시가 있다.
        assert (server.editor_last_shapes[0]["x"], server.editor_last_shapes[0]["y"]) == (338, 322)
    finally:
        (server.editor_active, server.editor_current_points, server.editor_drag_index,
         server.editor_overlay_instance, server.editor_interactive,
         server.editor_last_shapes, server.broadcast_event, mouse.get_position) = saved


@pytest.fixture
def desktop_marker_editor(monkeypatch):
    cursor = [(100, 100)]
    events = []
    fields = {
        "editor_active": True, "editor_screen_check": False, "editor_mouse_hook_handler": None,
        "editor_overlay_instance": None, "editor_current_points": [[100, 100], [117, 100]],
        "editor_drag_index": -1, "editor_last_hide_markers": False, "editor_last_shapes": None,
        "editor_interactive": None, "editor_last_action_type": "record", "editor_last_labels": [],
        "editor_session_id": None, "editor_screen_check_id": None, "editor_last_screen_check_id": None,
    }
    for name, value in fields.items():
        monkeypatch.setattr(server, name, value)
    monkeypatch.setattr(mouse, "get_position", lambda: cursor[0])
    monkeypatch.setattr(server, "broadcast_event", events.append)
    monkeypatch.setattr(server, "broadcast_ui_command", lambda *_: None)
    monkeypatch.setattr(server._editor_mouse_click_handler, "last_drag_time", 0.0, raising=False)
    return cursor, events


@pytest.fixture
def window_relative_editor(desktop_marker_editor, monkeypatch):
    cursor, events = desktop_marker_editor
    owner = _engine_with_pending([])
    aid = owner._create_action_entry("record", [(25.9, 45.5), (90.9, 110.9)])
    owner.actions[aid]["coord_space"] = "relative"
    owner.cycles = [{
        "name": "Synthetic cycle", "actions": [{"action_id": aid}],
        "window_binding": {"enabled": True, "title_pattern": "Synthetic target"},
    }]
    positions = {41: (-1210, 90, -610, 600)}
    windows = [{"hwnd": 41, "title": "Synthetic target"}]
    drawings, restored = [], []

    class Overlay:
        is_running = True

        def update_points(self, points, action_type, labels, hide, shapes):
            drawings.append((copy.deepcopy(points), copy.deepcopy(shapes), hide))

        def set_banner(self, _text):
            pass

    monkeypatch.setattr(server, "engine", owner)
    monkeypatch.setattr(server, "_OPENED_SEQ", [7])
    monkeypatch.setattr(server, "editor_overlay_instance", Overlay())
    monkeypatch.setattr(server, "editor_mouse_hook_handler", object())
    monkeypatch.setattr(server, "editor_window_context", None, raising=False)
    monkeypatch.setattr(server, "editor_window_anchor", None, raising=False)
    monkeypatch.setattr(server, "_input_owner_conflict", lambda **_: None)
    monkeypatch.setattr(server, "_matching_windows", lambda _: windows)
    monkeypatch.setattr(server.window_utils, "get_client_rect_on_screen", positions.get)
    monkeypatch.setattr(server.window_utils, "is_minimized", lambda _: False)
    monkeypatch.setattr(server, "webview_window", object())
    monkeypatch.setattr(server, "_minimize_user_window", lambda: None)
    monkeypatch.setattr(server, "_restore_user_window", restored.append)
    monkeypatch.setattr(server, "broadcast_status", lambda *_: None)
    monkeypatch.setattr("backend.screen_capture.virtual_screen_rect", lambda: (-1920, -200, 3840, 1280))
    payload = {
        "action_type": "record",
        "points": [[25.9, 45.5], [90.9, 110.9], [56, 67]],
        "shapes": [
            {"kind": "drag", "index": -1, "points": [[25.9, 45.5], [50, 77], [90.9, 110.9]]},
            {"kind": "handle", "index": 0, "x": 25.9, "y": 45.5},
        ],
        "interactive": [0, 1, 2],
        "window_context": {"action_id": aid, "opened_seq": 7},
    }
    return owner, cursor, events, positions, windows, drawings, restored, payload


def test_relative_record_markers_draw_on_the_target_and_return_window_coordinates(window_relative_editor):
    _, cursor, events, _, _, drawings, _, payload = window_relative_editor
    request = server.EditorStartRequest.model_validate({**payload, "hide_markers": True})
    started = server.start_editor(request)
    assert started["status"] == "started"
    assert started["screen"] == {"x": -710, "y": -290, "w": 3840, "h": 1280}

    visible = server.EditorStartRequest.model_validate(payload)
    assert server.update_editor(visible)["status"] == "updated"
    points, shapes, hidden = drawings[-1]
    assert points == [[-1185, 135], [-1120, 200], [-1154, 157]]
    assert shapes[0]["points"] == [[-1185, 135], [-1160, 167], [-1120, 200]]
    assert (shapes[1]["x"], shapes[1]["y"]) == (-1185, 135)
    assert hidden is False
    assert visible.points[0] == [25.9, 45.5]

    cursor[0] = (-1183, 136)
    server._editor_mouse_click_handler(mouse.ButtonEvent("down", "left", 0))
    cursor[0] = (-1171, 143)
    server._editor_mouse_click_handler(mouse.ButtonEvent("up", "left", 0.1))
    assert events[-1] == {"type": "point_drag_end", "index": 0, "x": 37, "y": 52,
                          "window_context": payload["window_context"]}


@pytest.mark.parametrize("extra_points", [[], [[]]])
def test_absolute_record_marker_and_drag_use_the_same_pixels_as_playback(window_relative_editor, extra_points):
    _, cursor, events, _, _, drawings, _, _ = window_relative_editor
    request = server.EditorStartRequest.model_validate({
        "action_type": "record", "points": [[-25.9, 45.9], *extra_points], "interactive": [0],
        "shapes": [{"kind": "click", "index": 0, "x": -25.9, "y": 45.9}],
    })
    assert server.start_editor(request)["status"] == "started"
    points, shapes, _ = drawings[-1]
    assert points == [[-25, 45], *extra_points]
    assert (shapes[0]["x"], shapes[0]["y"]) == (-25, 45)

    cursor[0] = (-25, 45)
    server._editor_mouse_click_handler(mouse.ButtonEvent("down", "left", 0.0))
    cursor[0] = (-24, 44)
    server._editor_mouse_click_handler(mouse.ButtonEvent("up", "left", 0.1))
    assert events[-1] == {"type": "point_drag_end", "index": 0, "x": -24, "y": 44}


@pytest.mark.parametrize("matching", [0, 2])
def test_relative_record_remains_editable_with_an_unresolved_target(window_relative_editor, matching):
    _, cursor, events, _, windows, drawings, _, payload = window_relative_editor
    windows[:] = [{"hwnd": n, "title": f"Synthetic target {n}"} for n in range(41, 41 + matching)]

    hidden = server.EditorStartRequest.model_validate({**payload, "hide_markers": True})
    assert server.start_editor(hidden)["status"] == "started"
    visible = server.EditorStartRequest.model_validate(payload)
    refused = server.update_editor(visible)

    assert refused["status"] == "error"
    assert drawings[-1][2] is True
    cursor[0] = (26, 46)
    server._editor_mouse_click_handler(mouse.ButtonEvent("down", "left", 0))
    assert not events


@pytest.mark.parametrize("new_rect", [(-1160, 90, -560, 600), None])
def test_relative_record_screen_check_ends_when_its_target_changes_before_release(
        window_relative_editor, new_rect):
    _, cursor, events, positions, _, drawings, restored, payload = window_relative_editor
    visible = server.EditorStartRequest.model_validate(payload)
    assert server.start_editor(visible)["status"] == "started"
    check = server.EditorScreenCheckRequest.model_validate({"on": True, "window_context": payload["window_context"]})
    assert server.editor_screen_check_endpoint(check)["status"] == "checking"
    cursor[0] = (-1185, 135)
    server._editor_mouse_click_handler(mouse.ButtonEvent("down", "left", 0))
    assert events and events[-1]["type"] == "point_clicked"
    positions[41] = new_rect

    cursor[0] = (-1171, 143)
    server._editor_mouse_click_handler(mouse.ButtonEvent("up", "left", 0.1))

    assert server.editor_screen_check is False
    assert drawings[-1][2] is True
    assert len(restored) == 1
    assert [event["type"] for event in events] == ["point_clicked"]


def test_relative_record_overlay_uses_the_cycle_requested_for_a_shared_action(window_relative_editor, monkeypatch):
    owner, _, _, positions, _, drawings, _, payload = window_relative_editor
    aid = payload["window_context"]["action_id"]
    positions[42] = (400, 70, 940, 620)
    owner.cycles.append({
        "actions": [{"action_id": aid}],
        "window_binding": {"enabled": True, "title_pattern": "Second target"},
    })
    monkeypatch.setattr(server, "_matching_windows", lambda binding: [
        {"hwnd": 42 if binding["title_pattern"] == "Second target" else 41},
    ])
    payload["window_context"]["cycle_index"] = 1
    request = server.EditorStartRequest.model_validate(payload)

    assert server.start_editor(request)["status"] == "started"
    assert drawings[-1][0][0] == [425, 115]



def test_editor_requests_from_an_old_opening_leave_the_new_overlay_alone(window_relative_editor, monkeypatch):
    _, cursor, events, _, _, drawings, restored, payload = window_relative_editor
    commands = []
    monkeypatch.setattr(server, "broadcast_ui_command", lambda name, **fields: commands.append((name, fields)))
    client = TestClient(server.app, base_url=server.LOCAL_ORIGINS[0], client=("127.0.0.1", 51031))
    previous = {**payload, "editor_id": "first-opening"}
    current = {**payload, "editor_id": "second-opening"}

    def request(route, body):
        response = client.post("/api/editor/" + route, json=body)
        assert response.status_code == 200
        return response.json()["status"]

    context = {"window_context": current["window_context"]}
    active_check = {**context, "editor_id": current["editor_id"], "check_id": 1}
    assert request("start", previous) == "started"
    assert request("start", current) == "started"
    assert request("screen_check", {"on": True, **active_check}) == "checking"
    assert request("update", {**previous, "hide_markers": True}) == "ignored"
    assert request("stop", {"editor_id": previous["editor_id"]}) == "ignored"
    assert request("stop", {}) == "ignored"
    assert request("screen_check", {"on": False, **active_check, "editor_id": previous["editor_id"]}) == "ignored"
    assert server.editor_screen_check and not restored
    assert drawings[-1][2] is False

    cursor[0] = (-1185, 135)
    server._editor_mouse_click_handler(mouse.ButtonEvent("down", "left", 0.0))
    assert events[-1]["editor_id"] == current["editor_id"]
    assert events[-1]["check_id"] == 1
    server._end_editor_screen_check()
    assert commands == [("editor_screen_check_ended", {"editor_id": current["editor_id"], "check_id": 1})]

    assert request("update", current) == "updated"
    assert request("screen_check", {"on": True, **active_check, "check_id": 2}) == "checking"
    assert request("screen_check", {"on": False, **active_check}) == "ignored"
    assert server.editor_screen_check
    assert request("screen_check", {"on": False, **active_check, "check_id": 2}) == "ended"



def test_late_marker_updates_cannot_reopen_a_finished_screen_check(window_relative_editor, monkeypatch):
    _, _, _, _, _, drawings, _, payload = window_relative_editor
    monkeypatch.setattr(server, "broadcast_ui_command", lambda *_, **__: None)
    overlay = {**payload, "editor_id": "scoped-check"}
    toggle = {"editor_id": overlay["editor_id"], "window_context": overlay["window_context"]}

    def redraw(check_id, hide=False):
        return server.update_editor(server.EditorStartRequest.model_validate({
            **overlay, "check_id": check_id, "hide_markers": hide,
        }))["status"]

    def check(on, check_id):
        return server.editor_screen_check_endpoint(server.EditorScreenCheckRequest.model_validate({
            **toggle, "on": on, "check_id": check_id,
        }))["status"]

    assert server.start_editor(server.EditorStartRequest.model_validate({**overlay, "hide_markers": True}))["status"] == "started"
    assert redraw(1) == "updated"
    assert redraw(None, hide=True) == "ignored"
    assert check(True, 1) == "checking"
    assert check(False, 1) == "ended"
    assert redraw(1) == "ignored"
    assert check(True, 1) == "ignored"
    assert drawings[-1][2] is True and not server.editor_screen_check

    assert check(False, 2) == "idle"  # A cancel arrived before that check's marker update.
    assert redraw(2) == "ignored"
    assert redraw(3) == "updated"
    assert check(True, 3) == "checking"
    assert redraw(1) == "ignored"
    assert check(False, 3) == "ended"


def test_relative_screen_check_toggles_from_an_older_editor_leave_the_current_check_alone(window_relative_editor):
    _, _, _, _, _, _, restored, payload = window_relative_editor
    assert server.start_editor(server.EditorStartRequest.model_validate(payload))["status"] == "started"
    active = payload["window_context"]
    obsolete = {**active, "opened_seq": active["opened_seq"] - 1}

    def toggle(on, context):
        request = server.EditorScreenCheckRequest.model_validate({"on": on, "window_context": context})
        return server.editor_screen_check_endpoint(request)["status"]

    assert toggle(True, obsolete) == "ignored"
    assert server.editor_screen_check is False
    assert toggle(True, active) == "checking"
    assert toggle(False, obsolete) == "ignored"
    assert server.editor_screen_check is True
    assert not restored


def test_relative_record_cannot_resolve_an_overlay_request_after_reopening_its_document(window_relative_editor):
    _, _, _, _, _, drawings, _, payload = window_relative_editor
    assert server.start_editor(server.EditorStartRequest.model_validate({
        **payload, "hide_markers": True,
    }))["status"] == "started"
    server._OPENED_SEQ[0] = 8

    assert server.update_editor(server.EditorStartRequest.model_validate(payload))["status"] == "error"
    assert drawings[-1][2] is True


def test_marker_click_selects_the_nearest_visible_point(desktop_marker_editor):
    cursor, events = desktop_marker_editor
    cursor[0] = (115, 100)
    server._editor_mouse_click_handler(mouse.ButtonEvent("down", "left", 0.0))
    assert events == [{"type": "point_clicked", "index": 1}]


def test_marker_click_without_drag_leaves_the_point_unchanged(desktop_marker_editor):
    cursor, events = desktop_marker_editor
    cursor[0] = (98, 103)
    server._editor_mouse_click_handler(mouse.ButtonEvent("down", "left", 0.0))
    server._editor_mouse_click_handler(mouse.MoveEvent(98, 103, 0.1))
    server._editor_mouse_click_handler(mouse.ButtonEvent("up", "left", 0.2))
    assert server.editor_current_points[0] == [100, 100]
    assert events == [{"type": "point_clicked", "index": 0}]


def test_marker_drag_keeps_its_grab_offset_and_finishes_at_the_moved_position(desktop_marker_editor):
    cursor, events = desktop_marker_editor
    cursor[0] = (102, 98)
    server._editor_mouse_click_handler(mouse.ButtonEvent("down", "left", 0.0))
    cursor[0] = (150, 140)
    server._editor_mouse_click_handler(mouse.MoveEvent(*cursor[0], 0.1))
    server._editor_mouse_click_handler(mouse.ButtonEvent("up", "left", 0.2))
    assert server.editor_current_points[0] == [148, 142]
    assert events[-1] == {"type": "point_drag_end", "index": 0, "x": 148, "y": 142}


def test_clicking_a_hidden_marker_cannot_change_the_recording(desktop_marker_editor):
    cursor, events = desktop_marker_editor
    server.update_editor(server.EditorStartRequest(action_type="multi", points=[[100, 100]],
                                                   hide_markers=True))
    server._editor_mouse_click_handler(mouse.ButtonEvent("down", "left", 0))
    cursor[0] = (120, 160)
    server._editor_mouse_click_handler(mouse.ButtonEvent("up", "left", 0.1))
    assert not events
    assert server.editor_current_points == [[100, 100]]


@pytest.mark.parametrize("exit_path", ["hide", "deselect", "return"])
def test_releasing_a_marker_after_it_has_been_hidden_does_not_change_the_recording(
        desktop_marker_editor, exit_path):
    cursor, events = desktop_marker_editor
    server._editor_mouse_click_handler(mouse.ButtonEvent("down", "left", 0))
    if exit_path == "return":
        server.editor_screen_check = True
        assert server._end_editor_screen_check(restore=False)
    else:
        server.update_editor(server.EditorStartRequest(
            action_type="record", points=[[100, 100], [117, 100]],
            hide_markers=exit_path == "hide", interactive=[1],
        ))
    cursor[0] = (130, 150)
    server._editor_mouse_click_handler(mouse.ButtonEvent("up", "left", 0.1))
    assert server.editor_current_points == [[100, 100], [117, 100]]
    assert events == [{"type": "point_clicked", "index": 0}]


def test_screen_check_reports_a_failure_to_minimize_and_hides_its_markers(
        desktop_marker_editor, monkeypatch):
    restored = []
    monkeypatch.setattr(server, "webview_window", object())
    monkeypatch.setattr(server, "_restore_user_window", restored.append)
    owner = _engine_with_pending([])
    monkeypatch.setattr(server, "engine", owner)
    monkeypatch.setattr(owner, "_log_and_notify", lambda *_: None)

    def minimize():
        raise RuntimeError("synthetic minimize failure")

    monkeypatch.setattr(server, "_minimize_user_window", minimize)
    result = server.editor_screen_check_endpoint(server.EditorScreenCheckRequest(on=True))

    assert result["status"] == "error"
    assert server.editor_screen_check is False
    assert server.editor_last_hide_markers
    assert not server.editor_interactive
    assert len(restored) == 1


def test_stopping_a_screen_check_editor_restores_the_window(desktop_marker_editor, monkeypatch):
    restored = []
    server.editor_screen_check = True
    monkeypatch.setattr(server, "_restore_user_window", restored.append)

    assert server.stop_editor()["status"] == "stopped"
    assert server.editor_screen_check is False
    assert len(restored) == 1


class _Canvas:
    def __init__(self):
        self.calls = []

    def _add(self, kind, args, kw):
        self.calls.append((kind, args, kw))
        return len(self.calls)

    def create_line(self, *a, **k): return self._add("line", a, k)
    def create_oval(self, *a, **k): return self._add("oval", a, k)
    def create_text(self, *a, **k): return self._add("text", a, k)
    def create_rectangle(self, *a, **k): return self._add("rect", a, k)
    def create_polygon(self, *a, **k): return self._add("polygon", a, k)
    def bbox(self, _item): return (0, 0, 10, 10)
    def tag_lower(self, *_a): pass


def test_화면_위_표시는_모양대로_그리고_고른_것에만_번호를_단다():
    from backend.editor_overlay import EditorOverlay
    overlay = EditorOverlay.__new__(EditorOverlay)
    overlay.origin = (-1920, 0)      # 주 모니터 왼쪽에 모니터가 하나 더 있다
    overlay.canvas = _Canvas()
    overlay._draw_shapes([
        {"kind": "path", "index": 0, "points": [[0, 0], [10, 10], [20, 5]], "emphasis": "dim"},
        {"kind": "scroll", "index": 31, "x": 100, "y": 50, "dir": "down", "count": 12,
         "emphasis": "selected", "number": "32"},
        {"kind": "click", "index": 44, "x": 200, "y": 60, "double": True, "emphasis": "dim"},
        {"kind": "drag", "index": 90, "x": 5, "y": 5, "points": [[5, 5], [50, 50]], "emphasis": "dim"},
        {"kind": "click", "index": "bad", "x": "nope", "y": 1},     # 망가진 값은 건너뛴다
    ])
    texts = [k["text"] for kind, _a, k in overlay.canvas.calls if kind == "text"]
    assert "×12" in texts and "↓" in texts
    assert "32" in texts
    assert not any(t.isdigit() and t != "32" for t in texts), "선택하지 않은 표시에 번호가 붙었습니다"
    lines = [a for kind, a, _k in overlay.canvas.calls if kind == "line"]
    assert lines[0][:2] == (1920.0, 0.0), "화면 좌표를 캔버스 좌표로 이동하지 않았습니다"
    ovals = [k for kind, _a, k in overlay.canvas.calls if kind == "oval"]
    assert any(o.get("outline") == EditorOverlay.DIM_COLOR for o in ovals)


def _commit(steps, drop):
    engine = _engine_with_pending(steps)
    engine.cycles = [{"name": "c", "actions": []}]
    engine.current_cycle_idx = 0
    aid = engine.commit_recording(drop)
    return engine.actions[aid]


def _st(type_, t, **kw):
    base = {"type": type_, "x": 1, "y": 1, "duration_ms": 0.0, "path": None, "timestamp": 1000.0 + t}
    base.update(kw)
    return base


def test_검토에서_제외해도_남은_동작의_시각은_녹화_그대로다():
    """저장할 때 간격은 남은 이벤트들의 실제 시각 차이로 다시 잰다. 가운데를 빼도 뒤 클릭이
    앞당겨지지 않고, 맨 앞을 빼면 녹화가 그만큼 늦게 시작한 것과 같다."""
    steps = [
        _st("left", 0.0, duration_ms=100.0),
        _st("move", 0.3), _st("move", 0.5), _st("move", 0.7),
        _st("left", 1.0, duration_ms=100.0),
        _st("left", 1.6, duration_ms=100.0),
    ]
    act = _commit(steps, [1, 2, 3])
    # 첫 클릭은 0.1초 누르고 떼므로 뗀 뒤 0.9초 기다려야 1.0초에 다음 클릭이 눌린다.
    assert act["intervals"][0] == 0.9 or abs(act["intervals"][0] - 0.9) < 1e-9
    act = _commit(steps, [0, 1])
    assert act["buttons"] == ["move", "move", "left", "left"]
    assert abs(act["intervals"][0] - 0.2) < 1e-9 and abs(act["intervals"][1] - 0.3) < 1e-9


def test_키_탭은_누른_시간을_간격에서_뺀다():
    """재생은 키 탭을 누른 시간만큼 누르고 있다가 뗀다. 그 시간을 간격에도 넣으면 글자마다
    두 번 기다려 타이핑이 녹화보다 느려진다."""
    act = _commit([_st("key_tap", 0.0, key="a", duration_ms=80.0),
                   _st("key_tap", 0.2, key="b", duration_ms=80.0)], [])
    assert abs(act["intervals"][0] - 0.12) < 1e-9, act["intervals"]


def test_키_누름_뗌은_한쪽만_제외할_수_없다():
    steps = [
        _st("key_down", 0.0, key="ctrl"),
        _st("left", 0.1, duration_ms=50.0),
        _st("key_up", 0.3, key="ctrl"),
        _st("left", 0.8, duration_ms=50.0),
    ]
    act = _commit(steps, [2])       # 뗌만 빼려 한다 → 누르고 안 떼는 녹화가 된다
    assert act["buttons"] == ["left", "left"], act["buttons"]
    act = _commit(steps, [0])       # 누름만 빼도 짝째로
    assert act["buttons"] == ["left", "left"]


def test_실제_화면에서_확인은_편집창을_내리고_ESC로_되돌린다():
    """편집기 위에 좌표가 덧그려져 목록·편집칸을 가리던 문제. 확인 중에는 창을 내리고 안내문을
    띄우며, ESC(전역)로 끝내면 표시를 거두고 창을 되살린 뒤 프론트에 알린다."""
    calls = []

    class Win:
        def minimize(self): calls.append("minimize")
        def restore(self): calls.append("restore")
        def show(self): calls.append("show")

    class Overlay:
        def set_banner(self, text): calls.append(("banner", text))
        def update_points(self, points, action_type, labels, hide, shapes): calls.append(("draw", hide))

    names = ("editor_active", "editor_overlay_instance", "webview_window", "window_hidden_from_user",
             "editor_screen_check", "broadcast_ui_command", "editor_current_points", "editor_last_shapes")
    saved = {n: getattr(server, n, None) for n in names}
    try:
        server.editor_active = True
        server.editor_overlay_instance = Overlay()
        server.webview_window = Win()
        server.window_hidden_from_user = False
        server.editor_screen_check = False
        server.editor_current_points = [[1, 2]]
        server.editor_last_shapes = [{"kind": "drag", "index": 0, "x": 1, "y": 2}]
        server.broadcast_ui_command = lambda cmd: calls.append(("ui", cmd))

        res = server.editor_screen_check_endpoint(server.EditorScreenCheckRequest(on=True))
        assert res["status"] == "checking"
        assert "minimize" in calls, "확인 중에도 편집 창이 열려 있어 표시가 그 위에 그려집니다"
        assert ("banner", server.EDITOR_SCREEN_CHECK_BANNER) in calls
        assert "ESC" in server.EDITOR_SCREEN_CHECK_BANNER, "돌아가는 방법이 화면에 안 보입니다"
        assert "클릭은 실제 앱에 전달" in server.EDITOR_SCREEN_CHECK_BANNER

        calls.clear()
        server._on_esc_pressed_locked()
        assert server.editor_screen_check is False
        assert ("banner", None) in calls and ("draw", True) in calls, "확인을 종료했는데 표시가 남습니다"
        assert "restore" in calls, "ESC로 종료했는데 편집 창이 안 돌아옵니다"
        assert ("ui", "editor_screen_check_ended") in calls
        assert server.editor_interactive == set(), "끝난 뒤에도 보이지 않는 표시가 클릭을 가로챕니다"

        # 끌 게 없으면 아무 일도 하지 않는다(창을 괜히 올리지 않는다).
        calls.clear()
        assert server.editor_screen_check_endpoint(server.EditorScreenCheckRequest(on=False))["status"] == "idle"
        assert calls == []
    finally:
        for n, v in saved.items():
            setattr(server, n, v)
        server.editor_interactive = None


def test_실제_화면의_경로는_시작_끝_방향을_모양과_글자로_보인다():
    from backend.editor_overlay import EditorOverlay
    overlay = EditorOverlay.__new__(EditorOverlay)
    overlay.origin = (0, 0)
    overlay.canvas = _Canvas()
    overlay._draw_shapes([
        {"kind": "path", "index": -1, "ends": True, "emphasis": "selected",
         "points": [[0, 0], [100, 0], [100, 100], [200, 100]]},
        {"kind": "handle", "role": "start", "index": 0, "x": 0, "y": 0, "path": "path"},
        {"kind": "handle", "role": "end", "index": 3, "x": 200, "y": 100, "path": "path"},
        {"kind": "handle", "role": "whole", "index": 9, "x": 100, "y": 50, "path": "path"},
        {"kind": "drag", "index": 5, "x": 10, "y": 10, "points": [[10, 10], [60, 10]], "emphasis": "dim"},
    ])
    texts = [k.get("text") for kind, _a, k in overlay.canvas.calls if kind == "text"]
    assert {"시작", "끝", "전체 이동"} <= set(texts), texts
    arrows = [k for kind, _a, k in overlay.canvas.calls if kind == "line" and k.get("arrow") == "last"]
    assert len(arrows) >= 3, "이동 경로·가운데·드래그 모두 방향 화살표가 있어야 합니다"
