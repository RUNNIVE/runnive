# SPDX-FileCopyrightText: 2026 ORNel
# SPDX-License-Identifier: GPL-3.0-only
import os
from pathlib import Path
import time

import pytest
from backend.recording_video import Worker, validate_mp4

ROOT = Path(__file__).resolve().parents[1]
SYNTHETIC = ROOT / "build/recording_video/ornel_record_video_selftest.exe"


@pytest.mark.skipif(os.name != "nt" or not SYNTHETIC.is_file(), reason="build the synthetic WGC worker")
def test_native_pipe_synthetic_only(tmp_path):
    import cv2
    worker = Worker(SYNTHETIC, 0, (0, 0, 320, 240))
    path = tmp_path / "synthetic.mp4"
    stamps = []
    try:
        for i in range(2):
            start = time.perf_counter_ns()
            assert worker.send("resume" if i else "start", "capture_open") == (i,)
            until = time.monotonic() + 4
            while worker.count < (i+1)*15 and time.monotonic() < until:
                count, when, ms, submit = worker.send("frame", "frame")
                if count > worker.count:
                    assert start <= when <= submit <= time.perf_counter_ns()
                    assert not stamps or ms > stamps[-1]
                    stamps.append(ms)
                    worker.count = count
                time.sleep(.03)
            assert worker.count == (i+1)*15
            assert worker.send("stop" if i else "pause", "capture_closed") == (i,)
            time.sleep(.27)
        duration = worker.finalize(path)
        assert 0 < duration < 10000 and stamps[15] - stamps[14] == 67
        validate_mp4(path.read_bytes(), stamps, 320, 240)
        with pytest.raises(ValueError):
            validate_mp4(path.read_bytes().replace(b"vide", b"soun"), stamps, 320, 240)
        # 승인된 PNG가 Pause 양쪽에서 같은 프레임인지 검사.
        import io
        from PIL import Image
        from backend.rehearsal_assets import approve
        from backend.recording_video_store import Store
        store = Store(tmp_path / "recording_video")
        try:
            key, part = store.reserve()
            part.write_bytes(path.read_bytes())
            store.publish(key, dict(kind="video", times=stamps))
            for index in (0, 14, 15, 29):
                frame = dict(key=key, action="click", index=index, pts=stamps[index])
                raw = approve(store, {"click": [key]}, frame, True)
                image = Image.open(io.BytesIO(raw))
                assert image.format == "PNG" and image.size == (320, 240)
                r, g, b = image.resize((1, 1)).getpixel((0, 0))
                assert b < 40 and (r > 200 > g if index < 15 else g > 160 > r)
        finally:
            store.close()
        cap = cv2.VideoCapture(str(path))
        try:
            for i in range(30):
                ok, image = cap.read()
                assert ok and image.shape[:2] == (240, 320)
                assert abs(cap.get(cv2.CAP_PROP_POS_MSEC) - stamps[i]) < 6
                b, g, r = image.mean(axis=(0, 1))
                assert b < 40 and (r > 200 > g if i < 15 else g > 160 > r)
            assert not cap.read()[0]
        finally:
            cap.release()
    finally:
        worker.close()

@pytest.mark.skipif(os.name != "nt" or not SYNTHETIC.is_file(), reason="build the synthetic WGC worker")
def test_worker_through_library_and_edge(tmp_path, monkeypatch):
    """An explicit synthetic target (handle zero). Never select a real desktop."""
    from types import SimpleNamespace
    from backend import recording_media as media, recording_video
    from backend.recording_video_store import Store
    import base64
    sync = pytest.importorskip("playwright.sync_api")
    edge = Path("C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe")
    if not edge.is_file():
        pytest.skip("Edge required")
    layout = (("fixture", 0, (0, 0, 320, 240)),)
    monkeypatch.setattr(media, "displays", lambda: layout)
    monkeypatch.setattr(recording_video, "approved_worker", lambda: SYNTHETIC)
    store = Store(tmp_path / "recording_video")
    overlay = SimpleNamespace(is_running=True, thread=SimpleNamespace(is_alive=lambda: True),
                              confirm_prompt=lambda *_: None, set_prompt=lambda *_: None)
    replies = []
    send = Worker.send

    def observe(worker, op, *args, **kwargs):
        try:
            result = send(worker, op, *args, **kwargs)
        except Exception as exc:
            replies.append((op, repr(exc), worker.proc.poll()))
            raise
        replies.append((op, result))
        return result

    monkeypatch.setattr(Worker, "send", observe)
    capture = recording_video.Video(store, layout, 0, overlay)
    steps = []

    def wait_frames(n):
        end = time.monotonic() + 8
        while len(capture.frames) < n and time.monotonic() < end and not capture.invalid:
            time.sleep(.005)
        assert not capture.invalid and len(capture.frames) >= n, replies[-5:]

    try:
        for i in range(2):
            n = len(capture.times)
            capture.resume()
            wait_frames(n + 3)
            event = SimpleNamespace(time=time.time())
            capture.event(event)
            steps.append(dict(type="left", x=100, y=50, timestamp=event.time))
            wait_frames(n + 7)
            if i == 0:
                capture.pause()
                assert not capture.opened and not capture.invalid
                time.sleep(.25)
        key, marks, _ = capture.finish(steps)
        info = store.read(key)
        assert all(isinstance(mark, int) for mark in marks)
        assert info["times"][marks[0]] < info["breaks"][0] < info["times"][marks[1]]
        assert capture.worker is None
        blob = base64.b64encode(store.read(key, 0)).decode()
    finally:
        capture.abort()
        store.close()
    with sync.sync_playwright() as pw:
        browser = pw.chromium.launch(executable_path=str(edge))
        page = browser.new_page()
        page.set_default_timeout(6000)
        page.route("**/*", lambda route: route.abort())
        page.set_content('<div id="player"></div>')
        page.add_script_tag(path=str(ROOT / "frontend/record_scenes.js"))
        page.evaluate("""({info, blob}) => {
            window.ornelSessionProtocols = () => ['test'];
            window.fetch = async (url, init) => JSON.parse(init.body).op === 'read'
                ? new Response(Uint8Array.from(atob(blob), c => c.charCodeAt(0)), {headers:{'Content-Type':'application/octet-stream'}})
                : new Response(JSON.stringify(info));
            window.view = {selected:new Set([0])};
            return RecordScenes.mount('player', {seq:0,action:'x'}, view, null, true);
        }""", dict(info=dict(info, marks=marks, key=key, status="ok"), blob=blob))
        for index in (0, 1, 0):
            page.evaluate("i => { view.selected = new Set([i]); RecordScenes.follow('player'); }", index)
            page.wait_for_function("""seconds => {
              const v = document.querySelector('video');
              return v && !v.seeking && v.paused && v.readyState >= 2 && Math.abs(v.currentTime - seconds)<.02;
            }""", arg=info["times"][marks[index]]/1000)
            assert page.evaluate("RecordScenes.selectedFrame('player')") == dict(
                action="x", key=key, index=marks[index], pts=info["times"][marks[index]])
        page.locator("select").select_option("0.5")
        assert page.locator("video").evaluate("v => v.playbackRate") == .5
        page.evaluate("RecordScenes.dispose('player')")
        assert page.locator("video").count() == 0
        browser.close()


def test_forbid_unvalidated_worker_and_bad_container(tmp_path, monkeypatch):
    import hashlib
    import sys
    from backend import recording_video
    monkeypatch.setattr(sys, "frozen", True, raising=False)
    monkeypatch.setattr(sys, "_MEIPASS", tmp_path, raising=False)
    folder = tmp_path / "recording_video"
    folder.mkdir()
    exe = folder / "ornel_record_video.exe"
    exe.write_bytes(b"test")
    assert recording_video.approved_worker() is None
    (folder / "validated.sha256").write_text(hashlib.sha256(b"test").hexdigest())
    assert recording_video.approved_worker() == exe
    exe.write_bytes(b"changed")
    assert recording_video.approved_worker() is None
    with pytest.raises(ValueError):
        validate_mp4(b"not an mp4", [0, 60], 320, 240)
