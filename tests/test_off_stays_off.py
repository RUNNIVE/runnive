# SPDX-FileCopyrightText: 2026 ORNel
# SPDX-License-Identifier: GPL-3.0-only
"""라운드 10: 꺼 둔 것은 꺼진 채로.

실측(2026-11-05):
  - 🛟 안전 모드(매크로 단축키를 끈 채 켬)에서 단축키 하나를 정하거나 지우면 **모든** 매크로 단축키가 다시 걸렸다.
  - 실행 중 구조 편집 잠금(EDIT_LOCKED_PATHS)에 처음 안내의 '예제로 돌려 보기'가 빠져, 녹화·좌표 캡처 중에 누르면
    열린 매크로가 예제로 바뀌고 녹화가 예제에 붙었다(그 함수는 실행 중만 봤다).
"""
import pytest


@pytest.fixture
def server(monkeypatch):
    import backend.server as server
    saved, registered = [], []
    monkeypatch.setattr(server, "_not_desktop_window", lambda request: None)
    monkeypatch.setattr(server, "_load_app_settings", lambda: {"macro_hotkeys": {"ctrl+alt+2": "다른.json"}})
    monkeypatch.setattr(server, "_save_app_settings", saved.append)
    monkeypatch.setattr(server, "_register_macro_hotkeys", lambda mapping: registered.append(dict(mapping)))
    server._registered = registered
    return server


@pytest.mark.parametrize("safe", [True, False])
def test_안전_모드에서는_단축키를_저장만_하고_걸지_않는다(server, monkeypatch, safe):
    monkeypatch.setattr(server, "SAFE_MODE", safe)
    res = server.set_macro_hotkey(server.MacroHotkeyRequest(macro="업무.json", combo="ctrl+alt+1"), None)
    assert res["status"] == "ok" and res["hotkeys"] == {"ctrl+alt+2": "다른.json", "ctrl+alt+1": "업무.json"}
    if safe:
        assert server._registered == [] and "안전 모드" in res["message"]
    else:
        assert server._registered == [res["hotkeys"]]


def test_녹화_중에는_예제_열기도_막힌다(monkeypatch):
    import backend.server as server
    from types import SimpleNamespace
    assert "/api/onboarding/example" in server.EDIT_LOCKED_PATHS
    monkeypatch.setattr(server, "engine", SimpleNamespace(is_running=False, is_recording=True, state="IDLE"))
    assert server._structural_edit_is_locked("/api/onboarding/example")
