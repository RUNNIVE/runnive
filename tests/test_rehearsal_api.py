# SPDX-FileCopyrightText: 2026 ORNel
# SPDX-License-Identifier: GPL-3.0-only
import pytest
from backend import recording_media, rehearsal_api as api
from backend.rehearsal_workspace import _example
from dataclasses import replace


@pytest.fixture
def desk(tmp_path):
    library = recording_media.Library()
    current = [_example()]
    service = api.Service(library, lambda: current[0], lambda: tmp_path)
    yield service, current
    library.close()


def create(service, **opts):
    context = service.call("scenarios", {"op": "context"})["context"]
    info = service.call("scenarios", dict(op="approve", **context, approved=True,
                                          setup={"ready_condition": 0, **opts}))
    return dict(**context, scenario_revision=info["id"], scope={"cycle": 0})


def test_revision_change_does_not_reuse_old_run(desk, monkeypatch):
    service, current = desk
    with pytest.raises(ValueError):
        create(service, extra="file://")
    args = create(service)
    out = service.call("runs", dict(op="start", **args))
    assert out["outcome"]["verdict"] == "passed"
    assert service.call("runs", dict(op="start", **args))["outcome"] == out["outcome"]
    retry = dict(op="start", **args, previous=out["id"], first=1, last=out["starts"][-1])
    assert service.call("runs", retry)["outcome"]["verdict"] == "passed"
    assert service.call("runs", dict(**retry, stop_first=False))["initial_state"]["page"] == "loading"
    for bad in (dict(retry, previous="missing"), dict(retry, first=9999),
                dict(retry, scenario_revision=create(service, response="slow")["scenario_revision"])):
        with pytest.raises((LookupError, ValueError)):
            service.call("runs", bad)
    monkeypatch.setattr(api, "ENGINE", "future")
    with pytest.raises(ValueError):
        service.call("runs", retry)
    current[0] = replace(current[0], revision="changed")
    with pytest.raises(ValueError):
        service.call("runs", dict(op="start", **args))


def test_stale_run_cannot_publish_into_new_document(desk, monkeypatch):
    service, _ = desk
    args = create(service)
    original = api.simulate

    def change(*a, **kw):
        result = original(*a, **kw)
        service.library.reset()
        return result

    monkeypatch.setattr(api, "simulate", change)
    with pytest.raises(ValueError):
        service.call("runs", dict(op="start", **args))
    with pytest.raises(ValueError):
        service.call("scenarios", dict(op="approve", approved=True, **args))
    assert not service.library.store.practice.list()


def test_cancel_and_no_live_fallback(desk, monkeypatch):
    service, current = desk
    args = create(service)
    original = api.simulate

    def cancel(*a, **kw):
        service.call("runs", dict(op="cancel", request_id="a"*32))
        return original(*a, **kw)

    with monkeypatch.context() as m:
        m.setattr(api, "simulate", cancel)
        out = service.call("runs", dict(op="start", request_id="a"*32, **args))
        assert out["outcome"]["verdict"] == "cancelled"
    current[0].actions["query"]["type"] = "web"
    out = service.call("runs", dict(op="start", **args))
    assert out["outcome"]["verdict"] == "unverified"
    assert out["starts"] == [0]


def test_desktop_lease_and_source_loss(tmp_path, monkeypatch):
    from backend import server
    from macro_core import MacroEngine
    from fastapi import FastAPI
    from fastapi.testclient import TestClient
    import io
    from PIL import Image
    lib = recording_media.Library()
    engine = MacroEngine()
    engine.actions = {"a": {"type": "single", "coords": [[25, 15]]}}
    monkeypatch.setattr(server, "engine", engine)
    monkeypatch.setattr(server, "_scenes", lib)
    monkeypatch.setattr(server, "DATA_DIR", str(tmp_path))
    monkeypatch.setattr(server, "webview_window", object())
    monkeypatch.setattr(server, "_main_window_hwnd", lambda: 3)
    monkeypatch.setattr(server.session_secret, "enforced", lambda: True)
    monkeypatch.setattr(server.session_secret, "matches", lambda s: s == "test")
    app = FastAPI()
    app.include_router(api.desktop_router(server))
    origin = next(iter(server.LOCAL_ORIGINS))
    client = TestClient(app, base_url=origin, client=("127.0.0.1", 12456),
                        headers={"origin": origin, server.session_secret.HEADER: "test"})
    page = recording_media.reset_viewers(fresh_page=True)
    path = "/api/rehearsal/scenarios"
    ticket = "1" * 32

    def post(op, **args):
        return client.post(path, json=dict(op=op, ticket=ticket, page=page, **args))

    try:
        assert post("context").json()["status"] == "blocked"
        assert post("view").json()["status"] == "ok"
        context = post("context").json()["context"]
        store = lib.store
        key, part = store.reserve()
        buf = io.BytesIO()
        Image.new("RGB", (8, 8)).save(buf, "JPEG")
        part.write_bytes(buf.getvalue())
        store.publish(key, dict(kind="photo", times=[70], offsets=[[0, buf.tell()]]))
        lib.links["a"] = [key, [0], "sig"]
        frame = dict(action="a", key=key, index=0, pts=70)
        args = dict(**context, approved=True, setup={}, frame=frame)
        sid = post("approve", **args).json()["id"]
        assert post("image", id=sid, **context).content.startswith(b"\x89PNG")
        store.delete([key])
        assert post("image", id=sid, **context).json()["status"] == "unavailable"
        assert not post("read", id=sid, **context).json()["compatible"]
        lib.reset()
        assert post("approve", **args).json()["status"] == "unavailable"
    finally:
        recording_media.viewer(ticket, False)
        lib.close()


def test_private_routes_require_desktop():
    from backend import server
    from fastapi.testclient import TestClient
    client = TestClient(server.app, base_url=next(iter(server.LOCAL_ORIGINS)))
    for name in ("scenarios", "runs"):
        assert client.post("/api/rehearsal/" + name, json={"op": "list"}).status_code == 403
