# SPDX-FileCopyrightText: 2026 ORNel
# SPDX-License-Identifier: GPL-3.0-only
"""처음 쓰는 사람 시험 16차(2026-11-23) 서버 쪽: 🎹 단축키 실행 안내에 정한 정지 키를 적는다."""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from backend import server


def test_stop_keys_text_follows_extra_stop_hotkey(monkeypatch):
    monkeypatch.setattr(server, "_load_app_settings", lambda: {"extra_stop_hotkey": "ctrl+alt+q"})
    assert server._stop_keys_text() == "F10 또는 ctrl+alt+q"
    monkeypatch.setattr(server, "_load_app_settings", lambda: {"extra_stop_hotkey": ""})
    assert server._stop_keys_text() == "F10"

    def broken():
        raise OSError("설정 파일을 못 읽음")
    monkeypatch.setattr(server, "_load_app_settings", broken)
    assert server._stop_keys_text() == "F10"   # 못 읽어도 안내는 나간다


def test_hotkey_run_messages_use_piano_icon_and_stop_keys():
    src = open(server.__file__, encoding="utf-8").read()
    assert 'f"🎹 단축키로 시작했습니다: {name} — 정지하려면 {stop_keys} 또는 ■ 정지"' in src
    assert '"⌨ 단축키로 시작했습니다' not in src and '"⌨ 단축키 실행"' not in src
    assert "■ 정지({_stop_keys_text()})로 정지한 뒤 시작하세요." in src
