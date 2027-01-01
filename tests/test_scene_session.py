# SPDX-FileCopyrightText: 2026 ORNel
# SPDX-License-Identifier: GPL-3.0-only
"""Synthetic desktop authorization and cleanup. No desktop pixels or real inputs."""
import os
import subprocess
import sys

import pytest


def test_secret_paste_closes_before_resolving(monkeypatch):
    from backend import recording_media as media
    from macro_core import MacroEngine
    from types import SimpleNamespace

    engine = MacroEngine()
    trace = []
    monkeypatch.setattr(media, "_active", SimpleNamespace(abort=lambda: trace.append("abort")))
    engine.secret_resolver = lambda name: trace.append("resolve") or "mock"
    assert engine._expand_placeholders("plain") == "plain" and not trace
    assert engine._expand_placeholders("${비밀:test}", secret_inputs=True) == "mock"
    assert trace == ["abort", "resolve"]


def test_desktop_session_and_deleted_read(monkeypatch, tmp_path):
    from fastapi.testclient import TestClient
    from backend import recording_media as media, server
    from macro_core import MacroEngine

    lib = media.Library()
    monkeypatch.setattr(server, "_scenes", lib)
    monkeypatch.setattr(server, "DATA_DIR", str(tmp_path))
    monkeypatch.setattr(server, "webview_window", object())
    monkeypatch.setattr(server, "engine", MacroEngine())
    monkeypatch.setattr(server.session_secret, "enforced", lambda: True)
    monkeypatch.setattr(server.session_secret, "matches", lambda value: value == "desktop")
    origin = server.LOCAL_ORIGINS[0]
    client = TestClient(server.app, base_url=origin, client=("127.0.0.1", 51031))
    url = "/api/record/scenes"
    headers = {"origin": origin, server.session_secret.HEADER: "desktop"}
    for override in ({"origin": "https://example.invalid"}, {"host": "invalid"},
                     {"sec-fetch-site": "cross-site"}, {server.session_secret.HEADER: "agent"}):
        res = client.post(url, headers={**headers, **override}, json={"op": "list"})
        assert res.status_code >= 400
    assert client.post(url, headers={"Authorization": "Bearer agent"}, json={"op": "list"}).status_code >= 400
    assert not lib.store

    def post(op, **kw):
        return client.post(url, headers=headers, json={"op": op, **kw})

    key, part = lib.ensure(tmp_path).reserve()
    part.write_bytes(b"private")
    lib.store.publish(key, dict(kind="photo", times=[0], offsets=[[0, 7]], duration=0, breaks=[]))
    server.engine.actions["a"] = {}
    lib.links["a"] = [key, [0], media.signature({})]
    monkeypatch.setattr(server, "_main_window_hwnd", lambda: 123)
    args = dict(seq=server._OPENED_SEQ[0], action="a", index=0, ticket="z"*32, key=key,
                page=post("page").json()["page"])
    try:
        assert post("read", **{**args, "seq": -1}).json()["status"] == "expired"
        assert post("read", **{**args, "action": "other"}).json()["status"] == "empty"
        result = post("read", **args)
        assert result.content == b"private" and "no-store" in result.headers["Cache-Control"]
        assert media.preview_open()
        assert post("check", **args).json()["status"] == "ok"
        replacement = post("page").json()["page"]
        assert not media.preview_open()
        assert post("check", **args).json()["status"] == "expired"
        assert post("read", **args).json()["status"] == "expired"
        args["page"] = replacement
        server.engine.is_running = True
        assert post("read", **args).json()["status"] == "running"
        assert not media.preview_open()
        server.engine.is_running = False
        assert post("read", **args).content == b"private"
        assert post("delete", keys=[key]).json()["status"] == "deleted"
        assert post("read", **args).json()["status"] == "empty"
        assert post("close", ticket=args["ticket"]).json()["status"] == "closed"
        assert not media.preview_open()
    finally:
        media.viewer(args["ticket"], False)
        lib.close()


@pytest.mark.skipif(sys.platform != "win32", reason="Windows session notifications")
def test_native_prompt_acknowledgment(tmp_path):
    script = """
from backend.recording_overlay import RecordingOverlay
from backend.recording_media import identify
identify((("test", 1, (0, 0, 800, 600)),))
for i in range(2):
    overlay = RecordingOverlay()
    try:
        overlay.scene_bounds = (0, 0, 800, 600)
        overlay.confirm_prompt('RUNNIVE TEST')
        assert overlay._scene_monitor and not overlay.scene_invalid
    finally:
        assert overlay.close()
"""
    subprocess.run([sys.executable, "-B", "-X", "utf8", "-c", script],
                   env={**os.environ, "ORNEL_DATA_DIR": str(tmp_path)}, timeout=35, check=True)
