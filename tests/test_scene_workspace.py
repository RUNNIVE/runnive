# SPDX-FileCopyrightText: 2026 ORNel
# SPDX-License-Identifier: GPL-3.0-only
import importlib
import importlib.util
from dataclasses import replace
from threading import Lock
from types import SimpleNamespace

import pytest
from fastapi import HTTPException
from starlette.requests import Request


def _workspace():
    assert importlib.util.find_spec("backend.rehearsal_workspace") is not None, "장면 리허설 연결이 필요합니다"
    return importlib.import_module("backend.rehearsal_workspace")


@pytest.mark.parametrize("variant,verdict", [("fast", "passed"), ("slow", "passed"), ("none", "expected_stop")])
def test_example_uses_synthetic_values_without_accessing_the_current_macro(variant, verdict):
    service = _workspace()
    result = service.preview_scene(
        service.PreviewRequest(source="example", response=variant),
        snapshot=lambda: pytest.fail("합성 예제는 열린 매크로에 접근하면 안 됩니다"),
    )
    assert result["outcome"]["verdict"] == verdict
    assert result["initial"]["cells"] == (("B4", ""), ("B5", "유지"))
    assert ("B4", "" if variant == "none" else "DEMO-001") in result["outcome"]["final_state"]["cells"]


def _snapshot():
    model = importlib.import_module("backend.rehearsal_model")
    return model.MacroSnapshot("rev-2", {"a": {"type": "browser", "url": "private-value"}},
                               ({"name": "주문", "actions": [{"action_id": "a", "interval": 0}]},))


def test_a_changed_revision_cannot_run_the_older_selection():
    service = _workspace()
    with pytest.raises(HTTPException) as failure:
        service.preview_scene(service.PreviewRequest(source="cycle", revision="rev-1"), snapshot=_snapshot)
    assert failure.value.status_code == 409


def test_macro_changed_while_calculating_does_not_publish_an_older_result(monkeypatch):
    service = _workspace()
    current = service._example()
    request = service.PreviewRequest(source="cycle", revision=current.revision, ready_condition=0)
    calculate = service.run_rehearsal
    seen = []

    def edit_before_returning_result(*args):
        nonlocal current
        outcome = calculate(*args)
        seen.append(outcome.verdict)
        current = replace(current, revision="replacement")
        return outcome

    monkeypatch.setattr(service, "run_rehearsal", edit_before_returning_result)
    with pytest.raises(HTTPException) as failure:
        service.preview_scene(request, snapshot=lambda: current)
    assert failure.value.status_code == 409
    assert seen == ["passed"]


def test_unsupported_saved_actions_are_reported_without_operational_parameters():
    service = _workspace()
    output = service.preview_scene(service.PreviewRequest(source="cycle", revision="rev-2"), snapshot=_snapshot)
    assert output["outcome"]["verdict"] == "unverified"
    assert output["outcome"]["first_difference"]["step"]["action_id"] == "a"
    assert "private-value" not in repr(output)


def _request(*, method="POST", origin="http://127.0.0.1:8000", host="127.0.0.1:8000", auth=None):
    headers = [(b"host", host.encode())]
    if origin:
        headers.append((b"origin", origin.encode()))
    if auth:
        headers.append((b"x-ornel-session", auth.encode()))
    return Request({
        "type": "http", "method": method, "headers": headers, "path": "/api/rehearsal/workspace",
        "client": ("127.0.0.1", 34852), "scheme": "http", "server": ("127.0.0.1", 8000),
    })


def test_scene_route_checks_the_desktop_session_and_the_app_origin():
    service = _workspace()
    secret = importlib.import_module("backend.session_secret")
    secret.disable()
    origins = ["http://127.0.0.1:8000"]
    with pytest.raises(HTTPException):
        service.require_desktop(_request(), origins)
    token = secret.enable()
    try:
        service.require_desktop(_request(auth=token), origins)
        service.require_desktop(_request(method="GET", origin=None, auth=token), origins)
        for request in (
            _request(auth="missing-session"),
            _request(auth=token, host="other.local"),
            _request(auth=token, origin="https://other.local"),
            _request(auth=token, origin=None),
        ):
            with pytest.raises(HTTPException) as failure:
                service.require_desktop(request, origins)
            assert failure.value.status_code == 403
    finally:
        secret.disable()


@pytest.fixture
def installed_scene(monkeypatch, tmp_path):
    # Suppress the startup migration of existing saves even when this file runs on its own.
    (tmp_path / "saves").mkdir()
    (tmp_path / "saves" / ".synthetic-test-only").write_text("synthetic", encoding="utf-8")
    monkeypatch.setenv("ORNEL_DATA_DIR", str(tmp_path))
    server = importlib.import_module("backend.server")
    service = _workspace()
    macro = service._example()
    engine = SimpleNamespace(
        lock=Lock(), actions=macro.actions, cycles=list(macro.cycles), interval=1,
        conditions=[{"cond_type": "text", "trigger_mode": "appear", "text_target": "ready"}],
    )
    monkeypatch.setattr(server, "engine", engine)
    return service, server._scene_rehearsal_snapshot, engine


def test_reopening_identical_macro_expires_a_cycle_rehearsal(installed_scene, monkeypatch):
    service, snapshot, _ = installed_scene
    server = importlib.import_module("backend.server")
    monkeypatch.setattr(server, "_OPENED_SEQ", [12])
    monkeypatch.setattr(server, "_OPENED_FILE", {"name": "fixture.ams", "sha": "same-synthetic-content"})
    request = service.PreviewRequest(source="cycle", revision=snapshot().revision, ready_condition=0)
    assert service.preview_scene(request, snapshot=snapshot)["outcome"]["verdict"] == "passed"

    server._count_opened()

    with pytest.raises(HTTPException) as failure:
        service.preview_scene(request, snapshot=snapshot)
    assert failure.value.status_code == 409


def test_condition_definition_edit_expires_an_open_scene(installed_scene):
    service, snapshot, engine = installed_scene
    before = snapshot()
    engine.conditions[0]["text_target"] = "edited"
    with pytest.raises(HTTPException) as failure:
        service.preview_scene(
            service.PreviewRequest(source="cycle", revision=before.revision, ready_condition=0),
            snapshot=snapshot,
        )
    assert failure.value.status_code == 409


@pytest.mark.parametrize("conditions", [
    [],
    [{"cond_type": "agent", "trigger_mode": "always"}],
    [{"cond_type": "image", "trigger_mode": "disappear"}],
    [{"cond_type": "image", "trigger_mode": "appear", "images": []}],
    [{"trigger_mode": "appear"}],
    [{"cond_type": "text", "trigger_mode": "appear", "text": "legacy unused key"}],
    [{"cond_type": "text", "trigger_mode": "appear", "texts": [" \t "], "text_target": "shadowed"}],
    [{"cond_type": "text", "trigger_mode": "appear", "texts": "not a list"}],
    [{"cond_type": "image", "trigger_mode": "appear", "images": "not a list"}],
])
def test_only_an_existing_compatible_condition_can_stand_for_the_ready_signal(installed_scene, conditions):
    service, snapshot, engine = installed_scene
    request = service.PreviewRequest(source="cycle", revision=snapshot().revision, ready_condition=0)
    assert service.preview_scene(request, snapshot=snapshot)["outcome"]["verdict"] == "passed"

    engine.conditions = conditions
    request = request.model_copy(update={"revision": snapshot().revision})
    result = service.preview_scene(request, snapshot=snapshot)["outcome"]
    assert result["verdict"] == "unverified"
    assert result["first_difference"]["details"]["reason"] == "condition"


@pytest.mark.parametrize("fields", [{"texts": [" ready "]}, {"texts": [], "text_target": "ready"}])
def test_legacy_and_current_text_targets_can_stand_for_scene_readiness(installed_scene, fields):
    service, snapshot, engine = installed_scene
    engine.conditions = [{"cond_type": "text", "trigger_mode": "appear", **fields}]
    request = service.PreviewRequest(source="cycle", revision=snapshot().revision, ready_condition=0)
    assert service.preview_scene(request, snapshot=snapshot)["outcome"]["verdict"] == "passed"


def test_legacy_enabled_values_follow_live_rules_without_editing_the_saved_steps(installed_scene):
    service, snapshot, engine = installed_scene
    steps = engine.cycles[0]["actions"]
    steps[0]["enabled"] = "yes"
    disabled = {"type": "variable_edit", "enabled": " OFF "}
    steps.insert(1, disabled)
    request = service.PreviewRequest(source="cycle", revision=snapshot().revision, ready_condition=0)
    assert service.preview_scene(request, snapshot=snapshot)["outcome"]["verdict"] == "passed"
    assert steps[0]["enabled"] == "yes" and disabled["enabled"] == " OFF "


def _recorded_order_copy(query_twice: bool):
    """녹화기가 만드는 모양 그대로: 클릭마다 확인 그림, verify_clicks 켜짐, 초 단위 간격."""
    from macro_core import MacroEngine

    # 주문 조회 → (목록 기다림) → 주문 클릭 → Ctrl+C → Alt+Tab → B4 클릭 → Ctrl+V
    coords = [[25, 15], [45, 60], [0, 0], [0, 0], [0, 0], [0, 0], [0, 0], [0, 0],
              [30, 20], [0, 0], [0, 0], [0, 0]]
    buttons = ["left", "left", "key_down", "key_tap", "key_up", "key_down", "key_tap", "key_up",
               "left", "key_down", "key_tap", "key_up"]
    keys = ["", "", "ctrl", "c", "ctrl", "alt", "tab", "alt", "", "ctrl", "v", "ctrl"]
    intervals = [1.2, 0.3, 0.05, 0.05, 0.4, 0.05, 0.05, 0.6, 0.3, 0.05, 0.05, 0.0]
    durations = [80, 90, 0, 60, 0, 0, 50, 0, 70, 0, 40, 0]
    if query_twice:
        # 조회 단추를 한 번 더 누른 녹화. 같은 자리를 두 번 누르면 녹화기가 입력 칸마다 그림을 따로 단다.
        coords.insert(0, [25, 15]); buttons.insert(0, "left"); keys.insert(0, "")
        intervals.insert(0, 0.2); durations.insert(0, 70)
    action = {
        "name": "화면 녹화 1", "type": "record", "coord_space": "absolute", "coords": coords,
        "buttons": buttons, "keys": keys, "intervals": intervals,
        "interval_units": ["s"] * len(coords), "durations": durations, "paths": [None] * len(coords),
        "interval": 1.0, "interval_unit": "초", "loop_mode": "once", "loop_count": 1, "id": "rec-1",
    }
    pictures = {i: f"synthetic-picture-{i}" for i, button in enumerate(buttons) if button == "left"}
    MacroEngine._store_record_click_pictures(MacroEngine, action, pictures)
    action["verify_clicks"] = True
    action["verify_on_error"] = "stop"
    return action


@pytest.mark.parametrize("query_twice", [False, True])
def test_a_real_shaped_recording_with_click_pictures_runs_the_cycle_to_the_end(query_twice):
    # 2026-12-05 고침: 예전에는 첫 클릭에서 click_verification으로 멈춰 사이클 모드가 늘 '확인하지 못함'이었다.
    service = _workspace()
    model = importlib.import_module("backend.rehearsal_model")
    action = _recorded_order_copy(query_twice)
    if query_twice:
        assert action["click_snap_slots"][:3] == ["slot:0", "slot:1", "slot:2"]
    else:
        assert "click_snap_slots" not in action and "left@45,60" in action["click_snaps"]
    snapshot = lambda: model.MacroSnapshot(
        "rec-rev", {"rec-1": action}, ({"name": "주문 복사", "actions": [{"action_id": "rec-1", "interval": 0}]},),
    )
    request = service.PreviewRequest(source="cycle", revision="rec-rev")
    outcome = service.preview_scene(request, snapshot=snapshot)["outcome"]
    kinds = [event["kind"] for event in outcome["trace"]]
    clicks = 4 if query_twice else 3
    assert outcome["verdict"] == "passed", outcome["first_difference"]
    assert outcome["stop_reason"] == "finished"
    assert outcome["location_only_checks"] == clicks
    assert kinds.count("picture_location_only") == clicks
    assert "unsupported" not in kinds
    assert ("B4", "DEMO-001") in outcome["final_state"]["cells"]
    assert ("B5", "유지") in outcome["final_state"]["cells"]


def test_a_picture_click_on_two_overlapping_targets_is_not_verified():
    # 위치만 확인하는 것도 모의 대상이 하나로 정해질 때만이다.
    service = _workspace()
    model = importlib.import_module("backend.rehearsal_model")
    action = _recorded_order_copy(False)
    snapshot = lambda: model.MacroSnapshot(
        "rec-rev", {"rec-1": action}, ({"actions": [{"action_id": "rec-1", "interval": 0}]},),
    )
    layout = service.SceneLayout(order=(10, 5, 90, 40))
    outcome = service.preview_scene(
        service.PreviewRequest(source="cycle", revision="rec-rev", layout=layout), snapshot=snapshot,
    )["outcome"]
    assert outcome["verdict"] == "unverified"
    assert outcome["first_difference"]["details"]["reason"] == "target"
    assert outcome["location_only_checks"] == 0
