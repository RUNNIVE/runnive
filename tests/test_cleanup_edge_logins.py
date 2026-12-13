# SPDX-FileCopyrightText: 2026 ORNel
# SPDX-License-Identifier: GPL-3.0-only
"""라운드 12: 🧹 지우기 전 정리는 Ornel Edge(관리형) 로그인도 치운다.

예전엔 앱 안 브라우저의 로그인만 지워, 'Ornel Edge에 로그인해 두기'로 만든 프로필(로그인 쿠키·저장된 비밀번호)이
앱을 지운 뒤에도 데이터 폴더에 남았다. 지우기는 휴지통으로(안전 기본값).
"""
import os

import pytest


@pytest.fixture
def server(monkeypatch, tmp_path):
    import backend.managed_browser as managed_browser
    import backend.server as server
    profile = tmp_path / "browser_profile"
    (profile / "Default").mkdir(parents=True)
    (profile / "Default" / "Cookies").write_text("쿠키", encoding="utf-8")
    monkeypatch.setattr(managed_browser, "_profile_dir", lambda: str(profile))
    recycled = []
    monkeypatch.setattr(server.MacroEngine, "_send_to_recycle_bin", staticmethod(recycled.append))
    monkeypatch.setattr(server, "broadcast_status", lambda *_a, **_k: None)
    monkeypatch.setattr(server.agent_connections, "disconnect_all", lambda: {"count": 0})
    monkeypatch.setattr(server.startup_launch, "set_enabled", lambda *_a: {})
    monkeypatch.setattr(server, "_remove_all_agent_skills", lambda: "")
    monkeypatch.setattr(server, "_forget_notify_secrets", lambda: "")
    monkeypatch.setattr(server.app_browser, "clear_data", lambda: None)
    server._recycled, server._profile = recycled, str(profile)
    return server


def _edge_step(result):
    return next(s for s in result["steps"] if "RUNNIVE Edge" in s["what"])


def test_정리하면_Ornel_Edge_로그인을_휴지통으로_보낸다(server):
    step = _edge_step(server.cleanup_before_uninstall())
    assert step["ok"] and "휴지통" in step["detail"]
    assert server._recycled == [server._profile]


def test_로그인_창이_열려_있으면_건드리지_않고_까닭을_말한다(server, monkeypatch):
    monkeypatch.setattr(server, "_login_browser_active", lambda: True)
    step = _edge_step(server.cleanup_before_uninstall())
    assert not step["ok"] and "닫은 뒤" in step["detail"] and server._recycled == []



def test_정리_단추가_부르는_것은_전체_정리다(server):
    """실물 확인(2026-11-06)에서 드러남: Edge 단계를 데코레이터와 정리 함수 사이에 끼워 넣어, 🧹 단추(이 주소)가
    전체 정리 대신 Edge 단계만 불렀다. 위 시험들은 함수를 직접 불러 못 잡았다 - 주소가 무엇을 부르는지 본다."""
    routes = [r for r in server.app.routes
              if getattr(r, "path", "") == "/api/settings/cleanup-before-uninstall" and "POST" in r.methods]
    assert [r.endpoint for r in routes] == [server.cleanup_before_uninstall]


def test_남은_프로필이_없으면_없다고_한다(server, monkeypatch):
    import backend.managed_browser as managed_browser
    monkeypatch.setattr(managed_browser, "_profile_dir", lambda: os.path.join(server._profile, "없음"))
    step = _edge_step(server.cleanup_before_uninstall())
    assert step["ok"] and "없습니다" in step["detail"] and server._recycled == []
