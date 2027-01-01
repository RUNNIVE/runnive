# SPDX-FileCopyrightText: 2026 ORNel
# SPDX-License-Identifier: GPL-3.0-only
import copy
import io
from PIL import Image
import pytest
from tests.test_rehearsal_recording import recording


def test_frame_gaps_and_first_difference(recording):
    service, engine, aid = recording
    store = service.library.ensure(service.root())
    key, part = store.reserve()
    raw = io.BytesIO()
    offsets = []
    for n in [0, 0, 1, 0, 0, 0]:
        start = raw.tell()
        image = Image.new("RGB", (40, 30))
        image.paste(("white" if not n else "black"), (8, 6, 20, 18))
        image.save(raw, "PNG")
        offsets.append((start, raw.tell()-start))
    part.write_bytes(raw.getvalue())
    store.publish(key, dict(kind="photo", times=[0,100,200,300,400,500], offsets=offsets, breaks=[350],
        geometry={"1":dict(identity="test",bounds=[0,0,80,60],window=[0,0,80,60],scale=125,pixels=[40,30])}))
    service.library.links[aid] = [key, [1], "x"]
    ctx = service.call("scenarios", {"op":"context"})["context"]
    args = dict(op="scan", **ctx, approved=True, action=aid, key=key, first=1, last=5,
                reference=1, old=[8,6,20,18], new=[8,6,32,18], threshold=0.9,
                hold=90, mode="visible", timeout=5000, failure="stop")
    before = copy.deepcopy(engine.actions)
    with pytest.raises(ValueError):
        service.call("scenarios", dict(args, approved=False))
    with pytest.raises(ValueError):
        service.call("scenarios", dict(args, reference=0))
    result = service.call("scenarios", args)
    assert result["tested"] == 5 and result["gaps"] == [[300,400]]
    assert [r["index"] for r in result["rows"]] == [1,2,3,4,5]
    assert result["rows"][0]["old"]["at"] == [8,6]
    assert [r["old"]["held"] for r in result["rows"]] == [False,False,False,False,True]
    assert result["rows"][2]["old"]["reappeared"]
    assert not result["rows"][3]["old"]["reappeared"]
    assert result["draft"]["timeout"] == 5000
    preview=dict(args,wait_preview=True,first=0,last=1,new=args["old"],_masks=[])
    matches=service.call("scenarios",preview)
    assert [r["index"] for r in matches["rows"] if r["new"]["visible"]]==[0,1]
    assert service.call("scenarios",dict(preview,_masks=[[17,13,20,15]]))=={"status":"masked"}
    assert before == engine.actions and not store.practice.list()
    store.delete([key])
    with pytest.raises((LookupError,ValueError)):
        service.call("scenarios", args)


def test_geometry_window_scale_and_duplicates():
    from backend.rehearsal_compare import map_point, candidates
    saved = dict(bounds=[-200,0,0,100], window=[-195,10,-15,100], scale=125, pixels=[100,50], identity="w")
    shown = dict(saved, box=[0,25,200,125])
    assert map_point(saved, shown, [100,75]) == [-100,50]
    for bad in ({"scale":100}, {"identity":"other"}, {"window":[0,0,10,10]}, {"box":[0,0,50,50]}):
        with pytest.raises(ValueError):
            map_point(saved, dict(shown, **bad), [100,75])
    for p in ([50,5],[198,75],[0,75]):
        with pytest.raises(ValueError):
            map_point(saved, shown, p)
    assert len(candidates([{"label":"OK","rect":[1,2,3,4]}, {"label":"OK","rect":[5,6,7,8]}], "OK")) == 2


def test_shared_action_draft_and_one_use_only(recording, monkeypatch):
    from backend import server
    from backend.rehearsal_compare import apply
    service, engine, aid = recording
    engine.cycles.append(copy.deepcopy(engine.cycles[0]))
    monkeypatch.setattr(server, "engine", engine)
    monkeypatch.setattr(server, "_scenes", service.library)
    calls = []
    monkeypatch.setattr(server, "save_snapshot", lambda: calls.append(1))
    monkeypatch.setattr(server, "broadcast_state_update", lambda: None)
    ctx = service.call("scenarios", {"op":"context"})["context"]
    count = len(engine.actions[aid]["coords"])
    engine.actions[aid]["click_snap_slots"] = ["이미지"] + [None] * (count - 1)
    ctx = service.call("scenarios", {"op":"context"})["context"]
    src = copy.deepcopy(engine.actions)
    args = dict(op="draft", **ctx, scope={"cycle":0}, index=0, point=[35,16], only=True)
    draft = service.call("runs",args)
    assert draft["uses"] == [[0,0],[1,0]] and draft["before"] == [25,15]
    assert src == engine.actions and not calls
    with pytest.raises(ValueError):
        apply(service,server,dict(args, approval=draft["approval"], only=False))
    assert src == engine.actions and not calls
    draft = service.call("runs",args)
    apply(service,server,dict(args, approval=draft["approval"]))
    new = engine.cycles[0]["actions"][0]["action_id"]
    assert new != aid and engine.cycles[1]["actions"][0]["action_id"] == aid
    assert engine.actions[aid] == src[aid] and engine.actions[new]["coords"][0] == [35,16]
    assert engine.actions[new]["click_snap_slots"] == [None] * count  # 옮긴 클릭은 옛 그림을 찾지 않는다
    assert calls == [1]
    with pytest.raises(ValueError):
        apply(service,server,dict(args, approval=draft["approval"]))


def test_same_start_skip_wait_step_example_and_unknown(recording):
    service, engine, aid = recording
    ctx = service.call("scenarios", {"op":"context"})["context"]
    sid = service.call("scenarios", dict(op="approve", **ctx, setup={}, approved=True))["id"]
    args = dict(op="compare", **ctx, scope={"cycle":0}, scenario_revision=sid)
    probe = service.call("runs", dict(args, index=0, point=[25,15], probe=True))
    assert len(probe["points"]) == 5 and probe["points"][0]["verified"]
    assert not service.call("runs",dict(args,index=0,point=[400,400],probe=True))["points"][0]["verified"]
    original = copy.deepcopy(engine.actions)
    result = service.call("runs", dict(args, skip=0))
    assert result["before"]["verdict"] == "passed" and result["after"]["verdict"] != "passed"
    assert result["difference"] is not None and result["same_start"]
    partial = service.call("runs", dict(args, through=0, wait_ms=400))
    assert partial["after"]["verdict"] == "unverified" and partial["remaining"] > 0
    assert partial["after"]["duration_ms"] == 430
    assert original == engine.actions
    engine.actions[aid]["keys"][3] = "z"
    args.update(service.call("scenarios", {"op":"context"})["context"])
    rows = service.call("runs", dict(args,op="timeline"))["rows"]
    index = next(i for i,r in enumerate(rows) if r["ref"]["slot"] == 3)
    unverified = service.call("runs", dict(args, example=dict(index=index,value="DEMO-001",approved=True)))
    assert unverified["before"]["verdict"] == unverified["after"]["verdict"] == "unverified"
    assert unverified["after"]["assertions"][0]["status"] == "example_only"
    assert any(e["kind"]=="example_clipboard" for e in unverified["after"]["trace"])
    engine.cycles[0]["actions"].insert(0, {"type":"unknown"})
    args.update(service.call("scenarios", {"op":"context"})["context"])
    assert service.call("runs",args)["after"]["verdict"] == "unverified"

def test_wait_scan_blocks_mask_even_on_reduced_photo():
    from backend.rehearsal_compare import wait_region_allowed
    geom=dict(bounds=[-1600,0,0,900],window=[-1600,0,0,900],identity="a",scale=125,pixels=[800,450])
    assert not wait_region_allowed(geom,[10,10,30,30],[[-1541,30,-1500,70]])
    assert wait_region_allowed(geom,[10,10,30,30],[[-1500,30,-1400,70]])
    assert not wait_region_allowed({},[10,10,30,30],[])


# Claude Code: 2026-12-20 실사용 시험 — 사진 검사가 앱 잠금을 쥔 채 60장을 비교해 장면 칸의
# 4초 신호가 막히고 사진이 닫혔다. 비교하는 동안에는 잠금이 풀려 있어야 한다.
def test_wait_scan_compares_outside_the_scene_lock(recording, monkeypatch):
    import threading
    from backend import rehearsal_compare
    service, engine, aid = recording
    store = service.library.ensure(service.root())
    key, part = store.reserve()
    raw, offsets = io.BytesIO(), []
    for _ in range(3):
        start = raw.tell()
        Image.new("RGB", (40, 30), "white").save(raw, "JPEG")
        offsets.append((start, raw.tell()-start))
    part.write_bytes(raw.getvalue())
    store.publish(key, dict(kind="photo", times=[0,100,200], offsets=offsets, breaks=[],
        geometry={"2":dict(identity="t",bounds=[0,0,40,30],window=[0,0,40,30],scale=100,pixels=[40,30])}))
    service.library.links[aid] = [key, [2], "x"]
    ctx = service.call("scenarios", {"op":"context"})["context"]
    seen = []
    real = rehearsal_compare.run_scan

    def probe(job):
        free = []
        t = threading.Thread(target=lambda: free.append(service.library.lock.acquire(timeout=1) and
                                                         (service.library.lock.release() or True)))
        t.start(); t.join()
        seen.append(free == [True])
        return real(job)

    monkeypatch.setattr(rehearsal_compare, "run_scan", probe)
    result = service.call("scenarios", dict(op="scan", **ctx, approved=True, action=aid, key=key,
        first=0, last=2, reference=2, old=[5,5,20,20], new=[5,5,20,20], threshold=0.9, hold=0,
        mode="visible", timeout=5000, failure="stop", wait_preview=True, _masks=[]))
    assert seen == [True]
    assert result["tested"] == 3 and all(r["new"]["visible"] and r["old"] == r["new"] for r in result["rows"])


# Claude Code (2026-12-22): 실제 사진 60장은 한 장에 0.15초라 8초 제한에 걸려 늘 "검사가 끝나지 않았습니다"였다.
def test_unchanged_photos_are_compared_once_and_keep_their_own_rows(recording, monkeypatch):
    import cv2
    service, _, aid = recording
    store = service.library.ensure(service.root())
    key, part = store.reserve()
    raw, offsets = io.BytesIO(), []
    for n in range(60):
        start = raw.tell()
        image = Image.new("RGB", (40, 30), "black")
        if n >= 58:
            image.paste("white", (8, 6, 20, 18))
        image.save(raw, "PNG")
        offsets.append((start, raw.tell()-start))
    part.write_bytes(raw.getvalue())
    store.publish(key, dict(kind="photo", times=[n*100 for n in range(60)], offsets=offsets, breaks=[],
        geometry={"59":dict(identity="t",bounds=[0,0,40,30],window=[0,0,40,30],scale=100,pixels=[40,30])}))
    service.library.links[aid] = [key, [59], "x"]
    ctx = service.call("scenarios", {"op":"context"})["context"]
    calls, real = [], cv2.matchTemplate
    monkeypatch.setattr(cv2, "matchTemplate", lambda *a: (calls.append(1), real(*a))[1])
    area = [5,3,23,21]
    result = service.call("scenarios", dict(op="scan", **ctx, approved=True, action=aid, key=key,
        first=0, last=59, reference=59, old=area, new=area, threshold=0.95, hold=0,
        mode="visible", timeout=5000, failure="stop", wait_preview=True, _masks=[]))
    assert len(calls) == 2
    assert [r["index"] for r in result["rows"]] == list(range(60)) and not result["gaps"]
    assert [r["index"] for r in result["rows"] if r["new"]["visible"]] == [58, 59]


def _photo_scan(frames, area, threshold):
    from backend.rehearsal_compare import run_scan
    raw = {}
    for i, image in enumerate(frames):
        out = io.BytesIO()
        image.save(out, "JPEG", quality=75)
        raw[i] = out.getvalue()
    last = len(frames)-1
    body = dict(old=area, new=area, hold=0, timeout=5000, mode="visible", failure="stop", threshold=threshold)
    rows = run_scan(dict(body=body, times=[i*550 for i in raw], kind="photo", breaks=[], first=0, last=last,
                         reference=last, frames=raw))["rows"]
    return [r["new"]["visible"] for r in rows]


# Claude Code (2026-12-24): 색 차이의 평균으로 재면 넉넉한 네모 안에 방금 나타난 글자를 '이미 보이던 화면'이라며 거절했다.
@pytest.mark.parametrize("threshold", [0.8, 0.95, 1.0])
def test_wide_box_sees_text_that_just_appeared_like_the_running_condition(threshold):
    from PIL import ImageDraw
    before = Image.new("RGB", (640, 360), "white")
    ImageDraw.Draw(before).text((20, 20), "ORDER 2026", fill="black")
    after = before.copy()
    ImageDraw.Draw(after).text((400, 200), "SAVED", fill="#777777")
    assert _photo_scan([before]*4+[after]*2, [300,130,560,280], threshold) == [False]*4+[True]*2
    # 무늬가 없는 네모는 그 비교가 뜻이 없다(어디에나 맞거나 어디에도 안 맞는다) - 색으로 견준다.
    assert _photo_scan([before]*4+[after]*2, [300,20,360,60], threshold) == [True]*6
    dark = before.copy()
    dark.paste("#303030", (300,20,360,60))
    assert _photo_scan([before]*2+[dark], [305,25,350,55], threshold) == [False,False,True]
