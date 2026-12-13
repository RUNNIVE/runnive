# SPDX-FileCopyrightText: 2026 ORNel
# SPDX-License-Identifier: GPL-3.0-only
"""구조 B 3단계(2026-11-17) 화면 기억 칸: '세부 편집' 펼침, 옮겼다는 알림을 했는지, 홈 '액션 추가' 펼침.

셋 다 기본 꺼짐(새로 쓰는 사람은 홈만 보인다)이고, 일반 설정 저장으로 저장된다 - 화면이 보내는데 서버가 버리면
껐다 켤 때마다 알림이 다시 뜨고 펼친 것이 접힌다. 화면 쪽 동작은 tests/test_fold_tabs.js.
"""
import backend.server as server

KEYS = ("detail_nav_open", "detail_nav_intro_done", "home_add_open")


def test_기본은_꺼짐이고_요청에_칸이_있다():
    for key in KEYS:
        assert server._APP_SETTINGS_DEFAULT[key] is False
        assert key in server.AppSettingsRequest.model_fields
        assert key not in server._DESKTOP_ONLY_APP_SETTINGS


def test_저장된다(monkeypatch):
    saved = {}
    monkeypatch.setattr(server, "_save_app_settings", lambda cfg: saved.update(cfg))
    monkeypatch.setattr(server, "_load_app_settings", lambda: dict(server._APP_SETTINGS_DEFAULT))
    monkeypatch.setattr(server, "broadcast_state_update", lambda *a, **k: None)
    monkeypatch.setattr(server, "_apply_app_settings_to_engine", lambda cfg: None)
    res = server.set_app_settings(server.AppSettingsRequest(detail_nav_open=True, detail_nav_intro_done=True, home_add_open=True))
    assert res["status"] == "ok"
    assert all(saved[key] is True for key in KEYS)


def test_열_때만_번호가_오르고_저장은_세지_않는다(monkeypatch, tmp_path):
    """홈 '액션 추가'는 내용 있는 매크로를 **열면** 접는다. 화면은 이 번호(state의 opened_seq)로 '열었다'를 안다 -
    열린 파일 이름은 새로 만든 것을 처음 저장할 때도 바뀌어, 그것만 보면 만들던 중에 단추가 접혔다."""
    from macro_core import MacroEngine
    saves = tmp_path / "saves"
    saves.mkdir()
    eng = MacroEngine(update_status_callback=lambda message: None)
    eng._create_action_entry("single", [[1, 2]])
    monkeypatch.setattr(server, "engine", eng)
    monkeypatch.setattr(server, "SAVES_DIR", str(saves))
    monkeypatch.setattr(server, "_OPENED_FILE", {"name": None, "sha": None})
    monkeypatch.setattr(server, "_OPENED_SEQ", [0])
    for name in ("snapshot_version", "add_recent_file", "_mark_ai_change_seen", "clear_autosave", "broadcast_status",
                 "broadcast_state_update", "_drop_failure_of_other_macro"):
        monkeypatch.setattr(server, name, lambda *a, **k: None)
    monkeypatch.setattr(server, "_ai_contract_warning", lambda filename: None)
    monkeypatch.setattr(server, "_adopt_legacy_catalog_inputs", lambda filename: None)
    server.undo_history.clear()

    assert server.save_macro(server.SaveRequest(filename="처음.json"))["status"] == "saved"
    assert server._OPENED_SEQ[0] == 0, "처음 저장은 '열었다'가 아니다"
    assert server.load_macro(server.SaveRequest(filename="처음.json"))["status"] == "loaded"
    assert server._OPENED_SEQ[0] == 1
    assert server.new_macro()["status"] == "new"
    assert server._OPENED_SEQ[0] == 2
    # 열린 파일이 바뀌는 실행 취소(새 매크로를 되돌림)도 '열었다'
    assert server.undo_action(server.UndoRequest(force=True))["status"] not in ("error", "nothing_to_undo")
    assert server._OPENED_FILE["name"] == "처음.json" and server._OPENED_SEQ[0] == 3


def test_자동_저장본_복구도_열기로_센다(monkeypatch, tmp_path):
    """복구 창에서 되살리면 내용 있는 매크로가 열린 것이다 - 번호가 안 오르면 홈 '액션 추가'가 펼친 채 남는다."""
    from macro_core import MacroEngine
    saves = tmp_path / "saves"
    saves.mkdir()
    monkeypatch.setattr(server, "AUTOSAVE_PATH", str(saves / "_autosave.json"))
    old = MacroEngine(update_status_callback=lambda message: None)
    old._create_action_entry("single", [[1, 2]])
    old.save_to_file(server._previous_autosave_path())               # 지난번 실행이 남긴 자동 저장본
    monkeypatch.setattr(server, "engine", MacroEngine(update_status_callback=lambda message: None))
    monkeypatch.setattr(server, "_OPENED_SEQ", [0])
    for name in ("save_snapshot", "broadcast_status", "broadcast_state_update"):
        monkeypatch.setattr(server, name, lambda *a, **k: None)

    assert server.autosave_recover()["status"] == "recovered"
    assert server._OPENED_SEQ[0] == 1
    assert server.autosave_recover()["status"] == "error"            # 없으면 세지 않는다
    assert server._OPENED_SEQ[0] == 1
