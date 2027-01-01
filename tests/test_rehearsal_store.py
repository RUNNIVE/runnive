# SPDX-FileCopyrightText: 2026 ORNel
# SPDX-License-Identifier: GPL-3.0-only
import io
import pytest
from PIL import Image
from backend import rehearsal_store as rs, rehearsal_assets as assets, recording_video_store as media


@pytest.fixture
def shelf(tmp_path):
    store = media.Store(tmp_path / "recording_video")
    buf = io.BytesIO()
    Image.new("RGB", (1600, 800), "green").save(buf, "JPEG")
    key, part = store.reserve()
    part.write_bytes(buf.getvalue())
    store.publish(key, dict(kind="photo", times=[70], offsets=[[0, buf.tell()]]))
    source = dict(action="a", key=key, index=0, pts=70)
    yield store, source
    store.close()


def test_asset_requires_approval_and_source_generation(shelf, monkeypatch):
    store, frame = shelf
    links = {"a": [frame["key"], [0], "sig"]}
    with pytest.raises(ValueError):
        assets.approve(store, links, frame, False)
    for bad in ({**frame, "pts": 71}, {**frame, "index": -1}, {**frame, "key": "elsewhere"}):
        with pytest.raises(ValueError):
            assets.approve(store, links, bad, True)
    with pytest.raises(ValueError):
        assets.approve(store, {}, frame, True)
    png = assets.approve(store, links, frame, True)
    im = Image.open(io.BytesIO(png))
    assert im.format == "PNG" and im.size == (1280, 640)
    for raw in [b"<svg/>", b"x" * (8 * 1024**2 + 1)]:
        with pytest.raises(ValueError):
            assets.encode(raw)
    huge = io.BytesIO()
    Image.new("1", (2048, 2049)).save(huge, "PNG")
    with pytest.raises(ValueError):
        assets.encode(huge.getvalue())
    monkeypatch.setattr(Image.Image, "save", lambda *a, **k: (_ for _ in ()).throw(OSError()))
    with pytest.raises(OSError):
        assets.approve(store, links, frame, True)
    assert not store.practice.list()


def test_source_delete_revokes_derived_assets_only(shelf, tmp_path, monkeypatch):
    store, frame = shelf
    p = store.practice
    png = assets.approve(store, {"a": [frame["key"]]}, frame, True)
    doc = tmp_path / "a.json"
    for key in ("one", "two"):
        p.put(key, "frame", {"value": "sample"}, frame["key"], png)
    p.put("manual", "manual", {"value": "sample"})
    p.put("record", "run", {"scenario_revision": "one", "trace": ["seen"]})
    store.bind(doc, "sha", {"a": [frame["key"], [0], "sig"]})
    store.load(doc, "other")
    with pytest.raises(LookupError):
        p.get("one")
    store.load(doc, "sha")
    assert p.image("two") == png
    store.delete([frame["key"]])
    for key in ("one", "two"):
        with pytest.raises(LookupError):
            p.image(key)
        assert p.get(key)["missing"] and p.get(key)["value"] == "sample"
    assert p.get("record")["missing"] and p.get("record")["trace"] == ["seen"]
    assert not p.get("manual")["missing"]
    monkeypatch.setattr(media, "TOTAL", 1)
    with pytest.raises(OSError):
        p.put("new", "manual", {})
    p.delete("record")
    assert len(p.list()) == 3
    assert not store.db.execute("SELECT 1 FROM practice WHERE png IS NOT NULL").fetchall()


def test_rehearsal_artifacts_do_not_leave_local_outputs(tmp_path, monkeypatch):
    import backend.server as server
    from macro_core import MacroEngine
    from tests.test_recording_media import _check_exports
    engine = MacroEngine()
    monkeypatch.setattr(server, "engine", engine)
    monkeypatch.setattr(server, "DATA_DIR", str(tmp_path))
    monkeypatch.setattr(server, "SAVES_DIR", str(tmp_path / "saves"))
    doc = tmp_path / "saves/local.json"
    doc.parent.mkdir()
    doc.write_text("{}", encoding="utf8")
    root = tmp_path / "recording_video"
    store = media.Store(root)
    store.practice.put("private-frame", "manual", {"sample": "private-value"})
    store.bind(doc, "digest", {})
    store.close()
    store = media.Store(root)
    try:
        store.load(doc, "digest")
        assert store.practice.get("private-frame")["sample"] == "private-value"
        import json
        assert "private-" not in json.dumps(server.get_full_state(), default=str)
        _check_exports(tmp_path, monkeypatch, server, engine, "private-value", doc)
    finally:
        store.close()
