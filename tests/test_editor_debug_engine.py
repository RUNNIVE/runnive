# SPDX-FileCopyrightText: 2026 ORNel
# SPDX-License-Identifier: GPL-3.0-only
"""녹화 편집 디버깅 5(2026-12-24)에서 찾은 엔진·서버 쪽 잘못."""
import pytest

from macro_core import MacroEngine


def _engine(aid="rec", step=None, **record):
    engine = MacroEngine()
    engine.update_status = lambda *_a, **_k: None
    n = len(record["buttons"])
    action = {"id": aid, "name": "녹화", "type": "record", "coord_space": "absolute",
              "coords": [[10 * i, 5 * i] for i in range(n)], "keys": [""] * n, "durations": [80.0] * n,
              "intervals": [0.2] * n, "interval_units": ["s"] * n, "paths": [None] * n, **record}
    engine.actions, engine.action_order = {aid: action}, [aid]
    engine.cycles = [{"name": "사이클1", "actions": [
        {**engine._make_cycle_step(aid), "interval": 0.0, "loop_mode": "once", "loop_count": 1, **(step or {})}]}]
    return engine


def _split_steps(engine, simple=False):
    split = engine.split_record_action_simple if simple else engine.split_record_action
    result = split(0, 0)
    assert result
    return result, [step for step in engine.cycles[0]["actions"] if step.get("action_id")]


# --- 동작으로 분할 ---

def test_분할한_연타의_고르지_않은_대기는_원래_순서대로_남는다():
    from script_format import generate_script, parse_script

    engine = _engine(buttons=["key_tap", "key_tap", "left"], keys=["enter", "enter", ""],
                     intervals=[0.4, 16.0, 1.0], playback_speed=2)
    result, steps = _split_steps(engine)
    assert result["dropped"] == []
    # 저장하고 다시 열어도 같다.
    data = parse_script(generate_script(engine.macro_data_dict()))
    reopened = next(step for step in data["cycles"][0]["actions"] if step.get("loop_count") == 2)
    for step in (steps[0], reopened):
        assert step["loop_count"] == 2
        assert [engine._calculate_action_wait_time(step, i) for i in range(2)] == [0.2, 8.0]


@pytest.mark.parametrize("simple", [False, True])
@pytest.mark.parametrize("button", ["left", "right", "middle"])
def test_분할해도_길게_누른_클릭은_그만큼_누른다(simple, button):
    engine = _engine(buttons=[button, "scroll_up"], durations=[2000, 0], intervals=[0.5, 1.0], playback_speed=2)
    _, steps = _split_steps(engine, simple)
    child = engine.actions[steps[0]["action_id"]]
    assert (child["type"], child["buttons"], child["durations"]) == ("record", [button], [2000])
    assert engine._recording_playback_speed(child) == 2
    assert child["intervals"] == [0.0] and steps[0]["interval"] == 0.25


def test_분할해도_길게_누른_키는_그만큼_누른다():
    engine = _engine(buttons=["key_tap", "key_tap", "key_down", "key_tap", "key_up"], keys=["w", "w", "ctrl", "c", "ctrl"],
                     durations=[80, 3000, 0, 40, 0], intervals=[0.5, 0.7, 0, 0, 0], ime_hangul=False)
    _, steps = _split_steps(engine)
    held = engine.actions[steps[0]["action_id"]]
    assert held["buttons"] == ["key_tap"] * 2 and held["durations"] == [80, 3000]
    assert held["intervals"] == [0.5, 0.7] and held["ime_hangul"] is False


@pytest.mark.parametrize("simple", [False, True])
def test_보통_길이로_누른_클릭은_지금처럼_블록에서_쓰는_액션이_된다(simple):
    engine = _engine(buttons=["left", "scroll_up"], durations=[180, 0])
    _, steps = _split_steps(engine, simple)
    assert engine.actions[steps[0]["action_id"]]["type"] == "single"


def test_키_하나짜리_녹화의_줄_반복도_옮긴다():
    engine = _engine(buttons=["key_tap"], keys=["enter"], step={"loop_mode": "count", "loop_count": 3, "interval": 5})
    result, (step,) = _split_steps(engine)
    assert result["carried"] == ["3번 반복"] and result["dropped"] == []
    assert (step["loop_mode"], step["loop_count"], step["interval"]) == ("count", 3, 5.2)


# --- 다른 탭에서 또 고친 녹화를 되돌리기 ---

ROW = ("coords", "buttons", "intervals", "interval_units", "keys", "durations", "paths")


def _inputs(*rows):
    record = {"type": "record", **{field: [row[n] for row in rows] for n, field in enumerate(ROW)}}
    return {"actions": {"r": record}, "action_order": ["r"], "cycles": [], "conditions": []}


def _clicks(n):
    return [[[100 + 10 * i, 50 + i], "left", 0.5 + i / 1000, "s", "", 100.0, None] for i in range(n)]


def _undone(before, after, later):
    from backend.undo_history import UndoHistory

    history, now = UndoHistory(), _inputs(*later)
    history.record(_inputs(*before), _inputs(*after), "action")
    history.record(_inputs(*after), now, "cycle")
    result = history.undo("action", now)
    if result["status"] == "ok":
        assert history.redo("action", result["state"])["state"]["actions"] == now["actions"]
    return result


def test_녹화를_되돌려도_단추와_누름_시간이_다른_입력으로_옮겨_가지_않는다():
    import copy

    before = _clicks(5)
    after = copy.deepcopy(before[1:])
    later = copy.deepcopy(after)
    later[-1][1], later[0][5] = "right", 900.0
    want = copy.deepcopy(before)
    want[-1][1], want[1][5] = "right", 900.0
    result = _undone(before, after, later)
    assert result["status"] == "ok" and result["state"]["actions"] == _inputs(*want)["actions"]

    # 지우면서 대기를 얹은 바로 그 입력을 그 뒤에 또 고쳤으면 말없이 정하지 않고 묻는다.
    after = copy.deepcopy(before)
    after[1][2] += after.pop(2)[2]
    later = copy.deepcopy(after)
    later[1][1] = "right"
    assert _undone(before, after, later)["status"] == "conflict"
    # 똑같은 입력이 이어져 어느 것을 지웠는지 알 수 없을 때도 묻는다.
    same = [_clicks(1)[0]] * 3
    assert _undone([same[0], _clicks(2)[1], *same[1:]], same, same[:2])["status"] == "conflict"


def test_녹화를_어떻게_고쳤든_되돌린_뒤의_입력은_원래_칸을_그대로_가진다():
    import copy
    import random

    rng = random.Random(5)
    undone = 0
    for _ in range(400):
        before = _clicks(rng.randint(2, 8))
        after = copy.deepcopy(before)
        gone = after.pop(rng.randrange(len(after)))
        later = copy.deepcopy(after)
        changed = rng.choice(later)
        changed[rng.choice([1, 5])] = "right" if rng.random() < 0.5 else 900.0
        if rng.random() < 0.5:
            later.remove(rng.choice([row for row in later if row is not changed] or [changed]))
        result = _undone(before, after, later)
        if result["status"] == "ok":
            undone += 1
            record = result["state"]["actions"]["r"]
            rows = [list(row) for row in zip(*(record[field] for field in ROW), strict=True)]
            assert sorted(rows, key=repr) == sorted([gone, *later], key=repr)
    assert undone > 250


# --- 나누기·편집 요청 검사 ---

@pytest.fixture
def desk(monkeypatch):
    from backend import server

    engine = _engine(buttons=["left", "right", "left"])
    monkeypatch.setattr(server, "engine", engine)
    monkeypatch.setattr(server, "broadcast_status", lambda *_a, **_k: None)
    monkeypatch.setattr(server, "broadcast_state_update", lambda *_a, **_k: None)
    return server, engine


@pytest.mark.parametrize("route,extra", [("split_recording", {}), ("split_recording_at", {"at": 1})])
def test_나누기는_보낸_녹화가_그_자리에_없으면_다른_녹화를_나누지_않는다(desk, route, extra):
    import copy

    server, engine = desk
    model = server.ActionSplitRecordingAtRequest if extra else server.ActionSplitRecordingRequest
    split = lambda **sent: getattr(server, route)(model(cycle_index=0, step_index=0, **extra, **sent))
    before = copy.deepcopy((engine.actions, engine.cycles))
    for sent in ({"action_id": "다른 녹화"}, {"action_id": "rec", "opened_seq": server._OPENED_SEQ[0] - 1}):
        assert split(**sent)["status"] == "error" and (engine.actions, engine.cycles) == before
    assert split(action_id="rec", opened_seq=server._OPENED_SEQ[0])["status"] == "split"
    engine.actions, engine.cycles = before
    assert split()["status"] == "split"         # 두 칸을 안 보내는 화면은 예전 그대로


def test_편집은_좌표보다_긴_목록과_모르는_종류를_거절하고_짧은_옛_녹화는_받는다(desk):
    import copy

    server, engine = desk
    edit = lambda **sent: server.edit_action(server.ActionEditRequest(action_id="rec", **sent))
    before = copy.deepcopy(engine.actions)
    for sent in ({"intervals": [0.1] * 4}, {"keys": [""] * 4}, {"coords": [[1, 2]]},
                 {"buttons": ["left", "<img src=x>", "left"]}, {"buttons": ["left", None]}):
        assert edit(**sent)["status"] == "error" and engine.actions == before
    assert "2번째" in edit(buttons=["left", "boom", "left"])["message"]
    assert edit(buttons=["left"], durations=[10.0])["status"] == "updated"
    # 이미 이상한 옛 녹화도 메모는 고칠 수 있다.
    engine.actions["rec"]["buttons"] = ["left", "옛 이름", "left", "left"]
    assert edit(memo="메모", buttons=["left", "옛 이름", "left", "left"])["status"] == "updated"


def test_글자로_적힌_숫자_좌표는_숫자로_저장하고_틀린_좌표는_자리를_알린다(desk):
    server, engine = desk
    edit = lambda **sent: server.edit_action(server.ActionEditRequest(action_id="rec", **sent))
    assert edit(coords=[["10", "-20"], [3, " 4.5 "], [5, 6]], paths=[[["1", "2"], [3, 4]], None, None])["status"] == "updated"
    assert [list(point) for point in engine.actions["rec"]["coords"]] == [[10, -20], [3, 4.5], [5, 6]]
    assert [list(point) for point in engine.actions["rec"]["paths"][0]] == [[1, 2], [3, 4]]
    for bad in ("nan", "inf", "", "${x}", None):
        assert "3번째 입력의 좌표" in edit(coords=[[1, 2], [3, 4], [5, bad]])["message"]
    assert "2번째 입력의 드래그 경로" in edit(paths=[None, [[1, "x"]], None])["message"]


def test_AI가_저장하는_모든_길은_모르는_입력_종류를_거절하고_옛_파일은_읽는다(tmp_path):
    import json
    import script_format
    from backend.agent_workflows import AgentWorkflowStore, WorkflowStoreError

    def text(kind):
        record = {"coords": [[1, 2], [3, 4]], "buttons": ["left", kind]}
        return ('version 2\n\ncycle "c":\n    raw_action "녹화" type=record ' + json.dumps(record)
                + '\n\nsequence repeat 1:\n    run cycle "c"\n')

    store = AgentWorkflowStore(str(tmp_path / "saves"), str(tmp_path / "assets"), script_module=script_format,
                               catalog_path=str(tmp_path / "catalog.json"))
    for kind in sorted(MacroEngine.RECORD_INPUT_KINDS):
        store.validate(text(kind))
    good = store.create("good.ams", text("right"))
    bad = store.get_data("good.ams")["data"]
    next(iter(bad["actions"].values()))["buttons"][1] = "<b>"
    patch = text("<b>").split("sequence")[0]
    saved = (tmp_path / "saves" / "good.ams").read_bytes()
    for write in (lambda: store.validate(text("<b>")),
                  lambda: store.create("bad.ams", text("<b>")),
                  lambda: store.review_write("bad.ams", text=text("<b>")),
                  lambda: store.replace_data("good.ams", bad, expected_fingerprint=good["fingerprint"]),
                  lambda: store.patch("good.ams", patch, expected_fingerprint=good["fingerprint"]),
                  lambda: store.review_write("good.ams", patch=patch, expected_fingerprint=good["fingerprint"])):
        with pytest.raises(WorkflowStoreError, match="2번째 입력 종류"):
            write()
    assert (tmp_path / "saves" / "good.ams").read_bytes() == saved and not (tmp_path / "saves" / "bad.ams").exists()
    (tmp_path / "saves" / "old.ams").write_text(text("옛 이름"), encoding="utf-8")
    old = store.get_source("old.ams")
    assert old["script"] and store.get_data("old.ams")["data"]["actions"]

    # 전부터 있던 이상한 종류는 다른 곳을 고치는 일을 막지 않고, 하나라도 새로 늘리면 거절한다(2026-12-25).
    other, at = 'version 2\n\ncycle "d":\n    click "새" at (5, 6)\n', old["fingerprint"]
    worse = store.get_data("old.ams")["data"]
    next(iter(worse["actions"].values()))["buttons"][0] = "옛 이름"
    for write in (lambda: store.patch("old.ams", text("<b>").split("sequence")[0], expected_fingerprint=at),
                  lambda: store.replace_data("old.ams", worse, expected_fingerprint=at)):
        with pytest.raises(WorkflowStoreError, match="입력 종류"):
            write()
    whole = text("옛 이름").replace("repeat 1", "repeat 2")
    assert store.preview_patch("old.ams", other)["valid"]
    assert store.review_write("old.ams", patch=other, expected_fingerprint=at)["after"]
    assert store.review_write("old.ams", text=whole, overwrite=True, expected_fingerprint=at)["after"]
    assert store.validate(whole, before=store.get_data("old.ams")["data"])["valid"]
    at = store.patch("old.ams", other, expected_fingerprint=at)["fingerprint"]
    at = store.replace_data("old.ams", store.get_data("old.ams")["data"], expected_fingerprint=at)["fingerprint"]
    assert store.create("old.ams", whole, overwrite=True, expected_fingerprint=at)["fingerprint"]


# --- 장면 사진 ---

LAYOUT = (("one", 91, (0, 0, 1920, 1080)),)


@pytest.fixture
def camera(tmp_path, monkeypatch):
    """진짜 화면 대신 grab()이 돌려주는 그림을 찍는 장면 녹화."""
    import time
    from types import SimpleNamespace
    from PIL import Image
    import window_utils
    from backend import recording_media as media
    from backend.recording_video_store import Store

    monkeypatch.setattr(media, "displays", lambda: LAYOUT)
    monkeypatch.setattr(window_utils, "foreground_window", lambda: 777)
    monkeypatch.setattr(window_utils, "foreground_window_rect", lambda: (100, 100, 900, 700))
    monkeypatch.setattr(window_utils, "scale_percent_for_regions", lambda *_: 100)
    shot = SimpleNamespace(image=lambda: Image.new("RGB", (640, 360), "red"))
    monkeypatch.setattr("backend.screen_capture.grab_screen", lambda box: (shot.image(), box[:2]))
    overlay = SimpleNamespace(is_running=True, thread=SimpleNamespace(is_alive=lambda: True),
                              confirm_prompt=lambda *_: None, set_prompt=lambda *_: None)
    lib = media.Library()

    def start():
        capture = media.Photos(lib.ensure(tmp_path), LAYOUT, 0, overlay)
        capture.resume()
        shot.wait(capture, 1)
        return capture

    def wait(capture, n):
        end = time.monotonic() + 3
        while len(capture.frames) < n and time.monotonic() < end:
            time.sleep(.005)
        assert len(capture.frames) >= n

    shot.start, shot.wait, shot.lib, shot.media, shot.Store = start, wait, lib, media, Store
    shot.event = lambda **extra: SimpleNamespace(time=time.time(), **extra)
    yield shot
    lib.close()


def test_타이핑과_휠은_최소_간격을_두고_클릭과_놓기는_바로_찍는다(camera, monkeypatch):
    import time
    from PIL import Image

    monkeypatch.setattr(camera.media.Photos, "min_gap", 5, raising=False)
    camera.image = lambda: Image.effect_noise((64, 36), 80).convert("RGB")      # 찍을 때마다 다른 화면
    capture = camera.start()
    for _ in range(10):
        capture.event(camera.event(), keyboard=True)
        capture.event(camera.event(delta=-1))
        time.sleep(.03)
    assert len(capture.frames) == 1
    click = camera.event()
    capture.event(click)
    camera.wait(capture, 2)
    time.sleep(.05)
    capture.event(camera.event(), drag_start=click.time)
    camera.wait(capture, 3)
    began = time.monotonic()
    capture.halt()
    assert time.monotonic() - began < 2 and capture.thread is None
    assert capture.offsets == sorted(set(capture.offsets))      # 다른 화면은 저마다 저장


def test_그대로인_화면은_시각만_더하고_사진은_한_번만_저장한다(camera):
    capture = camera.start()
    for n in (2, 3, 4):
        capture.event(camera.event())
        camera.wait(capture, n)
    click = camera.event()
    capture.event(click)
    camera.wait(capture, 5)
    key, marks, _ = capture.finish([dict(type="left", x=5, y=5, timestamp=click.time)])
    store = camera.lib.store
    info = store.read(key)
    assert marks[0] == 3 and len(info["times"]) == len(info["offsets"]) >= 5
    assert store.path(key).stat().st_size == info["offsets"][0][1]
    assert len({store.read(key, i) for i in range(len(info["times"]))}) == 1


@pytest.mark.parametrize("window,seen,mark", [
    ((-9, -9, 1929, 1029), (0, 0, 1920, 1020), "scene"),              # 최대화
    ((-7, 0, 967, 1027), (0, 0, 960, 1020), "scene"),                 # 왼쪽 반쪽 맞춤
    ((1500, 100, 2500, 700), (1507, 100, 2493, 693), "unknown"),     # 정말로 두 화면에 걸친 창
    ((1920, 0, 3000, 700), (1920, 0, 3000, 700), "outside"),
])
def test_꽉_찬_창에_친_키도_보이는_테두리로_장면을_잇는다(camera, monkeypatch, window, seen, mark):
    from types import SimpleNamespace
    import window_utils

    def visible(_hwnd, attribute, out, _size):
        assert attribute == 9
        out._obj.left, out._obj.top, out._obj.right, out._obj.bottom = seen
        return 0

    monkeypatch.setattr(window_utils, "foreground_window_rect", lambda: window)
    capture = camera.start()
    real = camera.media.c.WinDLL
    monkeypatch.setattr(camera.media.c, "WinDLL", lambda name, *a, **k: (
        SimpleNamespace(DwmGetWindowAttribute=visible) if name == "dwmapi" else real(name, *a, **k)))
    capture.event(camera.event())
    camera.wait(capture, 2)
    key = camera.event()
    capture.event(key, keyboard=True)
    name, marks, _ = capture.finish([dict(type="key_tap", key="a", x=0, y=0, timestamp=key.time)])
    assert ("scene" if isinstance(marks[0], int) else marks[0]) == mark
    if mark == "scene":
        assert camera.lib.store.read(name)["geometry"][str(marks[0])]["window"] == list(seen)


def test_입력_없이_끝낸_녹화는_장면_실패로_남지_않는다(camera):
    capture = camera.start()
    camera.lib.finish(capture, [])
    assert not camera.lib.failed and camera.lib.pending is None
    assert not camera.lib.store.list() and camera.lib.store.usage() == 0 and not capture.part.exists()
    camera.lib.finish(camera.start(), [dict(type="left", x=1, y=1, timestamp=0)])
    assert camera.lib.pending and not camera.lib.failed


def test_깨진_장면_목록은_치우고_새로_만들며_다른_일을_막지_않는다(tmp_path, monkeypatch):
    from backend import recording_media as media

    folder = tmp_path / "recording_video"
    folder.mkdir()
    (folder / "index.sqlite").write_bytes(b"broken" * 500)
    lib = media.Library()
    lib.invalidate(tmp_path, tmp_path / "a.json")
    assert not lib.failed and lib.store.list() == []
    assert (folder / "index.sqlite.broken").read_bytes() == b"broken" * 500
    # 다른 까닭으로 못 열어도 백업 되살리기·꾸러미 가져오기는 이어 간다.
    monkeypatch.setattr(type(lib.store), "invalidate", lambda *_: (_ for _ in ()).throw(OSError()))
    lib.invalidate(tmp_path, tmp_path / "a.json")
    assert lib.failed
    lib.close()


def test_끝맺지_못한_장면_자리는_다음에_치우고_찍는_중인_자리는_둔다(tmp_path, monkeypatch):
    import sqlite3
    from backend.recording_video_store import LIMIT, Store

    store = Store(tmp_path / "recording_video")
    key, part = store.reserve()
    part.write_bytes(b"photo")
    with monkeypatch.context() as broken:          # 디스크가 가득 차 목록에 못 썼다
        real = store.db

        class Full:
            def __getattr__(self, name):
                return getattr(real, name)

            def __enter__(self):
                raise sqlite3.OperationalError("database or disk is full")

            def __exit__(self, *_):
                return False

        broken.setattr(store, "db", Full())
        for step in (lambda: store.publish(key, {"times": [0]}), lambda: store.delete([key])):
            with pytest.raises(sqlite3.OperationalError):
                step()
    assert store.has_room() and store.usage() == 0 and not part.exists()
    live, part = store.reserve()
    store.retry()
    assert part.exists() and store.usage() == LIMIT
    store.close()
