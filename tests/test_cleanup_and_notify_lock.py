# SPDX-FileCopyrightText: 2026 ORNel
# SPDX-License-Identifier: GPL-3.0-only
"""원격 알림 비밀 잠그기와 🧹 지우기 전 정리 (3차 점검 A4).

스토어판은 지울 때 앱 코드를 돌리지 않고 데이터 폴더는 남는다. 평문 봇 토큰, AI 연결 토큰과 Claude·Codex 설정의
Ornel 항목, AI용 설명서, 앱 브라우저 로그인이 PC에 그대로 남았다. 지키는 것:
  - 웹훅 주소·봇 토큰은 파일에 잠가(DPAPI) 쓰고, 읽을 때 풀어 쓴다. 예전 평문 파일은 읽은 김에 잠근다
  - 정리는 연결 끊기·설명서·알림 비밀·브라우저 데이터를 치우고, 한 단계가 실패해도 나머지를 한다
  - 정리는 데이터 폴더(매크로)를 지우지 않고, 앱 화면에서만·실행 중이 아닐 때만 한다
"""
import json
import os

import pytest

from backend.credentials import dpapi_available


class _Req:
    headers = {"origin": "http://127.0.0.1:8000"}


@pytest.fixture
def srv(monkeypatch, tmp_path):
    import backend.server as server
    from macro_core import MacroEngine
    monkeypatch.setattr(server, "NOTIFY_CONFIG_PATH", str(tmp_path / "notify.json"))
    monkeypatch.setattr(server, "LOCAL_ORIGINS", {"http://127.0.0.1:8000"})
    monkeypatch.setattr(server, "engine", MacroEngine())
    return server


def test_알림_비밀은_잠가_쓰고_풀어_읽는다(srv):
    if not dpapi_available():
        return
    cfg = srv._load_notify_config()
    cfg["telegram"].update(enabled=True, bot_token="123456:ABC-secret", chat_id="77")
    cfg["discord"].update(enabled=True, webhook_url="https://discord.com/api/webhooks/1/secret")
    srv._save_notify_config(cfg)
    raw = open(srv.NOTIFY_CONFIG_PATH, encoding="utf-8").read()
    assert "ABC-secret" not in raw and "webhooks/1/secret" not in raw
    again = srv._load_notify_config()
    assert again["telegram"]["bot_token"] == "123456:ABC-secret"
    assert again["discord"]["webhook_url"].endswith("/secret")
    assert "bot_token_protected" not in again["telegram"]


def test_예전_평문_파일은_읽은_김에_잠근다(srv):
    if not dpapi_available():
        return
    with open(srv.NOTIFY_CONFIG_PATH, "w", encoding="utf-8") as handle:
        json.dump({"telegram": {"enabled": True, "bot_token": "999:PLAIN", "chat_id": "1"}}, handle)
    assert srv._load_notify_config()["telegram"]["bot_token"] == "999:PLAIN"
    assert "999:PLAIN" not in open(srv.NOTIFY_CONFIG_PATH, encoding="utf-8").read()


def test_정리는_네_가지를_치우고_실패해도_끝까지_간다(srv, monkeypatch):
    calls = []

    class _Conn:
        def disconnect_all(self):
            calls.append("disconnect")
            return {"count": 2}

    class _Skills:
        def status(self):
            return {"installed": {"작업.ams": {"claude_code": {}, "codex": {}}}}

        def uninstall(self, ids, targets):
            calls.append(("skills", tuple(ids), tuple(targets)))
            return {"removed": [1, 2]}

    class _Browser:
        def clear_data(self):
            raise RuntimeError("브라우저를 켤 수 없습니다")

    monkeypatch.setattr(srv, "agent_connections", _Conn())
    monkeypatch.setattr(srv, "_agent_skills", lambda: _Skills())
    monkeypatch.setattr(srv, "app_browser", _Browser())
    # 진짜 레지스트리를 건드리지 않는다(보안 점검 L2로 '로그인하면 켜기 끄기' 단계가 생겼다).
    monkeypatch.setattr(srv.startup_launch, "set_enabled",
                        lambda root, enabled: calls.append(("startup", enabled)) or {"enabled": False})
    cfg = srv._load_notify_config()
    cfg["telegram"].update(enabled=True, bot_token="1:x", chat_id="5")
    srv._save_notify_config(cfg)
    result = srv.cleanup_before_uninstall(_Req())
    assert result["status"] == "ok" and result["data_dir"] == srv.DATA_DIR
    oks = [s["ok"] for s in result["steps"]]
    assert oks == [True, True, True, True, False, True]        # 브라우저만 실패, 나머지는 했다(마지막은 Ornel Edge 로그인 - 라운드 12)
    assert "disconnect" in calls and ("skills", ("작업.ams",), ("claude_code", "codex")) in calls
    assert ("startup", False) in calls
    after = srv._load_notify_config()
    assert after["telegram"]["bot_token"] == "" and after["telegram"]["enabled"] is False
    assert after["telegram"]["chat_id"] == "5"


def test_정리는_앱_화면에서만_실행_중이_아닐_때만(srv):
    class _NoOrigin:
        headers = {}
    assert getattr(srv.cleanup_before_uninstall(_NoOrigin()), "status_code", None) == 403
    srv.engine.is_running = True
    try:
        assert srv.cleanup_before_uninstall(_Req())["code"] == "run_active"
    finally:
        srv.engine.is_running = False


def test_백업과_복원은_창이_없으면_이유를_말한다(srv, monkeypatch):
    monkeypatch.setattr(srv, "webview_window", None)
    for fn in (srv.backup_create, srv.backup_restore):
        result = fn(_Req())
        assert result["status"] == "error" and result["code"] == "dialog_failed"
