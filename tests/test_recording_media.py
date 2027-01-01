# SPDX-FileCopyrightText: 2026 ORNel
# SPDX-License-Identifier: GPL-3.0-only
import hashlib
import io
import zipfile

import pytest

from backend import recording_media as media
from backend.recording_video_store import Store
from backend import data_backup


def test_only_matching_path_bytes_and_slots_reopen(tmp_path):
    store = Store(tmp_path / "recording_video")
    doc = tmp_path / "a.json"
    sha = hashlib.sha256(b"first").hexdigest()
    key, part = store.reserve()
    part.write_bytes(b"private-frame")
    store.publish(key, dict(times=[0], breaks=[], kind="photo"))
    link = {"a": [key, [0], "signature"]}
    store.bind(doc, sha, link)
    store.bind(tmp_path / "b.json", sha, link)
    assert store.load(doc, sha) == link
    assert not store.load(doc, "other")
    assert not store.load(tmp_path / "copy.json", sha)
    store.invalidate(doc)
    assert not store.load(doc, sha)
    assert store.list()[0]["documents"] == 1
    store.delete([key])
    assert not store.load(tmp_path / "b.json", sha)
    assert store.list() == []
    store.close()


def test_limits_include_reservations_and_pending_deletes(tmp_path, monkeypatch):
    store = Store(tmp_path / "recording_video")
    key, part = store.reserve()
    part.write_bytes(b"private")
    monkeypatch.setattr(type(part), "unlink", lambda *_, **kwargs: (_ for _ in ()).throw(PermissionError()))
    store.delete([key])
    assert store.usage() >= 7
    assert store.list()[0]["pending"]
    with pytest.raises(Exception):
        store.read(key)
    for _ in range(7):
        store.reserve()
    with pytest.raises(OSError):
        store.reserve()
    monkeypatch.undo()
    store.close()
    store = Store(tmp_path / "recording_video")
    assert store.usage() == 0
    store.close()


def test_backups_exclude_entire_tree(tmp_path):
    root = tmp_path / "data"
    (root / "saves").mkdir(parents=True)
    (root / "saves" / "a.json").write_bytes(b"{}")
    for name in ("Recording_VIDEO", "recording_video"):
        folder = root / name
        folder.mkdir(exist_ok=True)
        (folder / "private").write_bytes(b"private-frame")
    (root / "saves" / "alias.json").hardlink_to(folder / "private")
    target = tmp_path / "backup.zip"
    data_backup.build(str(root), str(target))
    with zipfile.ZipFile(target) as z:
        assert "saves/a.json" in z.namelist()
        assert not any("recording_video" in n.lower() or b"recording_video" in z.read(n)
                       or b"private-frame" in z.read(n) for n in z.namelist())

def test_capture_has_a_real_preceding_frame_and_no_pause_or_secret_frames(tmp_path, monkeypatch):
    from types import SimpleNamespace
    import time
    from PIL import Image
    layout = (("one", 91, (-100, 0, 0, 80)),)
    monkeypatch.setattr(media, "displays", lambda: layout)
    frames = []

    def grab(box):
        assert box == layout[0][2]
        frames.append(box)
        return Image.new("RGB", (100, 80), "red" if len(frames) == 1 else "blue"), box[:2]

    def wait_frame(n):
        end = time.monotonic() + 2
        while len(capture.frames) < n and time.monotonic() < end:
            time.sleep(.005)
        assert len(capture.frames) >= n

    monkeypatch.setattr("backend.screen_capture.grab_screen", grab)
    overlay = SimpleNamespace(is_running=True, thread=SimpleNamespace(is_alive=lambda: True),
                              confirm_prompt=lambda *_: None, set_prompt=lambda *_: None)
    store = Store(tmp_path / "recording_video")
    capture = media.Photos(store, layout, 0, overlay)
    capture.resume()
    wait_frame(1)
    event = SimpleNamespace(time=time.time())
    capture.event(event)
    wait_frame(2)
    capture.event(SimpleNamespace(time=time.time()), drag_start=event.time)
    wait_frame(3)
    capture.pause()
    count = len(frames)
    capture.event(SimpleNamespace(time=time.time()))
    time.sleep(.65)
    assert len(frames) == count
    capture.resume()
    wait_frame(count + 1)
    step = dict(type="left", x=-4, y=9, timestamp=event.time)
    drag = dict(step, type="drag", path=[(-4, 9), (-2, 0)])
    key, marks, ends = capture.finish([step, dict(drag, path=[(-4, 9), (1, 0)]), drag])
    assert marks == [0, "outside", 0] and ends[event.time] == 1
    lib = media.Library()
    lib.pending = [key, [0], ends]
    lib.commit([drag], [drag], {"drag": {}}, ["drag"], True)
    assert lib.links["drag"][1] == [0, 1]
    moves = [dict(step, type="move"), dict(step, type="move"), step]
    lib.pending = [key, [1, 2, 0], {}]
    lib.commit(moves, moves, {"move": {}, "click": {}}, ["move", "click"], True)
    assert lib.links["move"][1] == [1, 2] and lib.links["click"][1] == [0]
    assert Image.open(io.BytesIO(store.read(key, 0))).getpixel((10, 10))[0] > 200
    assert len(store.read(key)["breaks"]) == 1

    capture = media.Photos(store, layout, 0, overlay)
    capture.resume()
    wait_frame(1)
    media.secret_boundary()
    count = len(frames)
    capture.resume()
    assert capture.invalid and len(frames) == count
    with pytest.raises(PermissionError):
        capture.finish([step])
    store.close()


def test_egress_capture_overlap_even_if_viewer_closes(monkeypatch):
    from backend import notifier
    from macro_core import MacroEngine
    @media.outside_capture
    def overlap():
        media.viewer("synthetic", True)
        media.viewer("synthetic", False)
        return b"never"
    with pytest.raises(PermissionError):
        overlap()
    media.viewer("synthetic", True)
    try:
        monkeypatch.setattr(notifier.ImageGrab, "grab", lambda **kw: pytest.fail("real capture"))
        assert notifier.capture_alert_png() == (None, None)
        with pytest.raises(PermissionError):
            MacroEngine()._grab_screen()
        with pytest.raises(PermissionError):
            notifier.masked_grab_screen({})
        assert MacroEngine._grab_click_snap(0, 0) is None
    finally:
        media.viewer("synthetic", False)


@pytest.mark.parametrize("simple", [True, False])
def test_commit_and_document_roundtrip_never_exports_scenes(tmp_path, monkeypatch, simple):
    import json
    import backend.server as server
    from macro_core import MacroEngine
    engine = MacroEngine()
    lib = media.Library()
    monkeypatch.setattr(server, "_scenes", lib)
    monkeypatch.setattr(server, "engine", engine)
    monkeypatch.setattr(server, "DATA_DIR", str(tmp_path))
    monkeypatch.setattr(server, "SAVES_DIR", str(tmp_path / "saves"))
    monkeypatch.setattr(server, "_loop", None)
    monkeypatch.setattr(server, "save_snapshot", lambda *_: None)
    monkeypatch.setattr(server, "_OPENED_FILE", {"name": None, "sha": None})
    monkeypatch.setattr(server, "_OPENED_SEQ", [0])
    for fn in ("snapshot_version", "clear_autosave", "add_recent_file", "_mark_ai_change_seen"):
        monkeypatch.setattr(server, fn, lambda *a, **kw: None)
    engine._pending_record_steps = [
        dict(x=i, y=i, type="left", timestamp=101 + i, duration_ms=50, path=None) for i in range(3)]
    store = lib.ensure(tmp_path)
    key, part = store.reserve()
    part.write_bytes(b"private-frame")
    store.publish(key, dict(times=[0, 500, 1200], offsets=[[0, 13]] * 3, breaks=[], duration=1200, kind="photo"))
    lib.pending = [key, [0, 1, 2], None]
    review = server.get_pending_record()
    assert key not in json.dumps(review)
    commit = server.commit_simple_recording if simple else server.commit_record
    result = commit(server.RecordCommitRequest(review_id=review["review_id"], keep_scenes=True, drop_indices=[1]))
    assert result["status"] == "committed"
    assert list(lib.links) == engine.action_order
    assert [m for _, marks, _ in lib.links.values() for m in marks] == [0, 2]
    assert key not in json.dumps(server.get_full_state(), default=str)
    assert key not in json.dumps(engine.macro_data_dict())
    req = server.SaveRequest(filename="local.json", force=True)
    assert server.save_macro(req)["status"] == "saved"
    path = tmp_path / "saves/local.json"
    assert key not in path.read_text(encoding="utf8")
    if simple:
        _check_exports(tmp_path, monkeypatch, server, engine, key, path)
    assert server.load_macro(req)["status"] == "loaded"
    assert set(lib.links) == set(engine.action_order)
    assert [n for aid in engine.action_order for n in lib.links[aid][1]] == [0, 2]
    assert server._scene_command(dict(op="info", action=engine.action_order[0], seq=0))["status"] == "expired"
    path.write_bytes(path.read_bytes() + b" ")
    assert server.load_macro(req)["status"] == "loaded"
    assert not lib.links
    lib.close()


def _check_exports(root, monkeypatch, server, engine, key, path):
    import json
    import script_format
    from backend import diagnostics, workflow_bundle, failure_package, workflow_versions
    from backend.agent_runtime import AgentRuntime
    from agent_cli import MCPServer

    def clean(blob):
        assert blob
        for marker in (b"private-frame", b"recording_video", key.encode()):
            assert marker not in blob

    def archive(blob):
        with zipfile.ZipFile(io.BytesIO(blob)) as z:
            assert z.namelist()
            for name in z.namelist():
                clean(name.encode() + z.read(name))

    data = AgentRuntime._snapshot_current(engine)
    clean(json.dumps(MCPServer._tool_result(data)).encode())
    clean(script_format.generate_script(data).encode())
    archive(workflow_bundle.build(data, name="test")[0])
    monkeypatch.setattr(server, "AUTOSAVE_PATH", str(root / "auto.json"))
    monkeypatch.setattr(server, "_LAST_AUTOSAVE_FP", None)
    monkeypatch.setattr(server, "_dirty_from", lambda _: True)
    assert server.write_autosave()
    assert workflow_versions.VersionStore(str(root / "versions")).snapshot("test", path=str(path))
    assert server._backup_saves_before_update("1", "2")
    monkeypatch.setattr(diagnostics, "_self_checks", lambda *_: ({}, None))
    media.viewer("synthetic-test", True)
    try:
        archive(diagnostics.build_diagnostic_bundle(engine, [], str(root), include_macro=True,
                                                    include_screenshot=True))
        assert failure_package.build({}, engine=engine, execution_log=[], data_dir=str(root))
    finally:
        media.viewer("synthetic-test", False)
    for file in root.rglob("*"):
        if file.is_file() and "recording_video" not in file.parts:
            clean(file.name.encode() + file.read_bytes())


def test_reset_and_shutdown_remove_uncommitted_scenes(tmp_path):
    lib = media.Library()
    store = lib.ensure(tmp_path)
    key, part = store.reserve()
    part.write_bytes(b"private-frame")
    store.publish(key, {"times": [0]})
    lib.pending = [key, [0], None]
    lib.reset()
    assert lib.pending is None and not store.list()
    _, part = store.reserve()
    lib.close()
    assert not part.exists()


def test_private_endpoint_requires_desktop_and_fresh_visible_choice(monkeypatch, tmp_path):
    from backend import server
    from macro_core import MacroEngine
    from types import SimpleNamespace
    lib = media.Library()
    monkeypatch.setattr(server, "engine", MacroEngine())
    monkeypatch.setattr(server, "_scenes", lib)
    monkeypatch.setattr(server, "DATA_DIR", str(tmp_path))
    monkeypatch.setattr(server, "webview_window", object())
    monkeypatch.setattr(server, "_visible_scene_window", lambda: True)
    monkeypatch.setattr(server, "_main_window_hwnd", lambda: 3)
    monkeypatch.setattr(server.session_secret, "enforced", lambda: True)
    monkeypatch.setattr(server.session_secret, "matches", lambda s: s == "test")
    monkeypatch.setattr(media, "displays", lambda: (("fake", 1, (0, 0, 300, 200)),))
    calls = []
    monkeypatch.setattr(server, "_toggle_record_locked", lambda *a: calls.append(a) or {"status": "starting"})
    req = SimpleNamespace(headers={"origin": server.LOCAL_ORIGINS[0], "host": server.LOCAL_ORIGINS[0][7:]})
    assert server.desktop_scenes(req, {"op": "choose"}).status_code == 403
    req.headers[server.session_secret.HEADER] = "test"
    monkeypatch.setattr(media, "identify", lambda *_: None)
    for reason in ("expired", "canceled", "window", "monitor"):
        choice = server._scene_command({"op": "choose"})
        token = choice["token"]
        with monkeypatch.context() as patch:
            if reason == "expired":
                patch.setattr(server.time, "monotonic", lambda: lib.choice[2] + 1)
            elif reason == "canceled":
                server._scene_command(dict(op="cancel", token=token))
            elif reason == "window":
                patch.setattr(server, "_main_window_hwnd", lambda: 4)
            else:
                patch.setattr(media, "displays", lambda: (("changed", 2, (0, 0, 300, 200)),))
            assert server._scene_command(dict(op="start", token=token, index=0,
                                              kind="photo", confirm=True))["status"] == "expired"
    assert not calls and not lib.store
    choice = server._scene_command({"op": "choose"})
    assert server._scene_command(dict(op="identify", token=choice["token"]))["status"] == "identified"
    args = dict(op="start", token=choice["token"], index=0, kind="photo", confirm=True)
    with monkeypatch.context() as patch:
        patch.setattr(Store, "has_room", lambda *_: False)
        assert server._scene_command(args)["status"] == "no_space" and not calls
    args["token"] = server._scene_command({"op": "choose"})["token"]
    assert server._scene_command(args)["status"] == "starting"
    assert server._scene_command(args)["status"] == "expired"
    monkeypatch.setattr(server, "_visible_scene_window", lambda: False)
    assert server._scene_command(args)["status"] == "unavailable"
    assert len(calls) == 1
    monkeypatch.setattr(server, "_structural_edit_is_locked", lambda _: True)
    assert server._scene_command({"op": "list"})["status"] == "unavailable"
    assert server._scene_command({"op": "close", "ticket": "test"})["status"] == "closed"
    lib.close()


# Claude Code: 2026-12-20 실사용 시험 — 메뉴를 닫는 Esc 장면에서 "창과 배율을 확인할 수 없어"가 떠
# 대기 영역을 고를 수 없었다. 키 입력 장면도 창 자리가 같으면 위치 정보를 남긴다.
def test_key_scene_keeps_geometry_only_when_the_focused_window_matches(tmp_path, monkeypatch):
    from types import SimpleNamespace
    import time
    from PIL import Image
    import window_utils
    layout = (("one", 100, (0, 0, 200, 100)),)
    monkeypatch.setattr(media, "displays", lambda: layout)
    rect = {"now": (10, 10, 150, 90)}
    monkeypatch.setattr(window_utils, "foreground_window", lambda: 7)
    monkeypatch.setattr(window_utils, "foreground_window_rect", lambda: rect["now"])
    monkeypatch.setattr(window_utils, "scale_percent_for_regions", lambda _: 100)
    monkeypatch.setattr("backend.screen_capture.grab_screen", lambda box: (Image.new("RGB", (200, 100)), box[:2]))
    overlay = SimpleNamespace(is_running=True, thread=SimpleNamespace(is_alive=lambda: True),
                              confirm_prompt=lambda *_: None, set_prompt=lambda *_: None)
    store = Store(tmp_path / "recording_video")
    capture = media.Photos(store, layout, 0, overlay)
    capture.resume()

    def wait_frame(n):
        end = time.monotonic() + 2
        while len(capture.frames) < n and time.monotonic() < end:
            time.sleep(.005)
        assert len(capture.frames) >= n

    wait_frame(1)
    same = SimpleNamespace(time=time.time())
    capture.event(same, keyboard=True)
    wait_frame(2)
    rect["now"] = (20, 20, 160, 95)          # the key below was pressed in another window position
    moved = SimpleNamespace(time=time.time() + 1)
    capture.event(moved, keyboard=True)
    rect["now"] = (10, 10, 150, 90)
    wait_frame(3)
    keys = [dict(type="key_down", key="esc", timestamp=same.time),
            dict(type="key_down", key="a", timestamp=moved.time)]
    key, marks, _ = capture.finish(keys)
    geometry = store.read(key)["geometry"]
    assert str(marks[0]) in geometry and geometry[str(marks[0])]["window"] == [10, 10, 150, 90]
    if marks[1] != marks[0]:
        assert str(marks[1]) not in geometry   # frame window (10,10,…) disagrees with the key's window
    store.close()
