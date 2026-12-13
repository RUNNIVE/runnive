# SPDX-FileCopyrightText: 2026 ORNel
# SPDX-License-Identifier: GPL-3.0-only
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]


def _read(path):
    return (ROOT / path).read_text(encoding="utf-8")


def test_simple_mode_frontend_and_help_contract():
    html = _read("frontend/index.html")
    main = _read("frontend/main.js")
    css = _read("frontend/style.css")

    assert 'id="mode-simple-btn"' in html
    assert 'data-tab="simple"' in html
    assert 'id="simple-record-btn"' in html
    assert 'id="simple-trigger-list"' in html
    assert 'id="simple-action-list"' in html
    assert 'id="help-simple-pane"' in html
    assert '/static/main.js?v=' in html          # 번호는 캐시용이라 박아 두지 않는다
    assert '/static/style.css?v=' in html        # 번호는 캐시용이라 박아 두지 않는다
    assert "renderSimpleMode(s)" in main
    assert "simple/record/commit" in main
    assert "simple/step/move" in main
    assert "simple/step/duplicate" in main
    assert "simple/step/remove" in main
    assert "simple/step/wait" in main
    assert "simple/trigger/add" in main
    assert ".simple-mode-shell" in css
    assert ".simple-readonly" in css


def test_simple_mode_backend_reuses_full_state_and_existing_model():
    server = _read("backend/server.py")
    module = _read("backend/simple_mode.py")
    core = _read("macro_core.py")
    spec = _read("Ornel.spec")

    for path in (
        "/api/simple/prepare", "/api/simple/record/commit", "/api/simple/step/duplicate", "/api/simple/step/remove",
        "/api/simple/step/move", "/api/simple/step/wait", "/api/simple/trigger/add",
        "/api/simple/trigger/remove",
    ):
        assert path in server
    assert '"simple_mode": simple_mode.inspect_engine(engine)' in server
    assert "engine.cycles" in module
    assert "engine.global_sequence" in module
    assert "engine.actions" in module
    assert "'backend.simple_mode'" in spec
    assert "def split_record_action_simple" in core
    assert 'ev.get("btn") in ("key_down", "key_up")' in core
