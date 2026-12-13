# SPDX-FileCopyrightText: 2026 ORNel
# SPDX-License-Identifier: GPL-3.0-only
"""긴 저장 이름·저장 실패는 알아들을 수 있는 말로 거절한다(2026-11-07 실측).

예전에는 300자 이름으로 저장하면 임시 파일을 만들다 처리하지 못한 오류로 끝났고, 화면에는 '서버 응답을 읽지
못했습니다. 앱을 다시 시작한 뒤 재시도하세요'가 떴다. 디스크가 찼을 때·백신이 붙잡았을 때도 같았다.
길이 제한은 **새 이름**에만 건다 - 예전에 긴 이름으로 저장해 둔 매크로는 그대로 열고 다시 저장할 수 있어야 한다.
"""
import json
import os

import pytest

from macro_core import MacroEngine


@pytest.fixture
def server(monkeypatch, tmp_path):
    import backend.server as server
    saves = tmp_path / "saves"
    saves.mkdir()
    engine = MacroEngine(update_status_callback=lambda message: None)
    engine._create_action_entry("single", [[1, 2]])
    monkeypatch.setattr(server, "engine", engine)
    monkeypatch.setattr(server, "SAVES_DIR", str(saves))
    for name in ("snapshot_version", "add_recent_file", "_remember_opened_file", "_mark_ai_change_seen",
                 "clear_autosave", "broadcast_status", "broadcast_state_update"):
        monkeypatch.setattr(server, name, lambda *a, **k: None)
    monkeypatch.setattr(server, "_ai_contract_warning", lambda filename: None)
    monkeypatch.setattr(server, "_changed_on_disk", lambda *a, **k: None)
    server._saves = saves
    return server


def test_너무_긴_새_이름은_까닭을_말하고_아무것도_만들지_않는다(server):
    for name in ("길" * (server.SAVED_NAME_MAX_CHARS + 1), "길" * 300):
        res = server.save_macro(server.SaveRequest(filename=name))
        assert res["status"] == "error" and "너무 깁니다" in res["message"]
    assert os.listdir(server._saves) == []


def test_한도_안의_이름은_저장된다(server):
    name = "길" * server.SAVED_NAME_MAX_CHARS
    res = server.save_macro(server.SaveRequest(filename=name))
    assert res["status"] == "saved" and os.path.isfile(os.path.join(server._saves, name + ".json"))


def test_예전에_긴_이름으로_저장한_매크로는_다시_저장할_수_있다(server):
    name = "옛" * 120 + ".json"
    with open(os.path.join(server._saves, name), "w", encoding="utf-8") as handle:
        json.dump(server.engine.macro_data_dict(), handle)
    assert server._new_saved_name_problem(name) is None
    res = server.save_macro(server.SaveRequest(filename=name, force=True))
    assert res["status"] == "saved", res
    assert server._safe_saved_filename(name, ".json") == name      # 열기·버전 쪽 검사도 막지 않는다


def test_디스크에_못_쓰면_원래_파일이_그대로라고_알린다(server, monkeypatch):
    def 디스크_꽉참(path):
        raise OSError(28, "No space left on device")
    monkeypatch.setattr(server.engine, "save_to_file", 디스크_꽉참)
    res = server.save_macro(server.SaveRequest(filename="보통"))
    assert res["status"] == "error" and "그대로" in res["message"]


def test_스크립트_파일과_꾸러미_가져오기도_긴_새_이름을_거절한다(server):
    res = server.export_script_to_file(server.ScriptExportToFileRequest(filename="길" * 150))
    assert res["status"] == "error" and "너무 깁니다" in res["message"]
    src = open(server.__file__, encoding="utf-8").read()
    start = src.index("def bundle_import(")
    assert "_new_saved_name_problem(filename)" in src[start:src.index("\ndef ", start + 10)]
