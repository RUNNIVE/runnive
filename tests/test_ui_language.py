# SPDX-FileCopyrightText: 2026 ORNel
# SPDX-License-Identifier: GPL-3.0-only
"""🌐 화면 언어(2026-11-24, 첫 출시 한국어·영어).

지키는 것:
  - 설정은 auto/ko/en만 받고 기본은 auto. auto는 Windows 표시 언어가 한국어면 ko, 아니면 en
  - 언어를 못 알아내면 한국어(지금까지와 같은 화면)
  - 영어면 서버가 <html lang="en" data-lang="en">으로 보내 frontend/i18n.js가 번역한다. 한국어는 예전 그대로
  - 화면 언어는 화면 취향이라 앱 창 밖(AI·원격)에서 못 바꾸는 설정 목록이나 토글 상한과 얽히지 않는다
"""
import backend.server as server
from backend import ui_language


def test_고르는_값과_기본값():
    assert ui_language.CHOICES == ("auto", "ko", "en")
    assert server._APP_SETTINGS_DEFAULT["ui_language"] == "auto"
    assert ui_language.resolve("ko", detect=lambda: "en") == "ko"
    assert ui_language.resolve("en", detect=lambda: "ko") == "en"
    assert ui_language.resolve(None, detect=lambda: "ko") == "ko"
    assert ui_language.resolve("fr", detect=lambda: "ko") == "ko"     # 모르는 값은 자동으로


def test_영어가_다_옮겨지기_전에는_자동도_한국어(monkeypatch):
    """영어 Windows인 스토어 심사 PC에 반쪽 영어 화면이 기본으로 뜨지 않게(출시_전_할일 §1-1 영어 기본 켜기 관문)."""
    assert ui_language.AUTO_ENGLISH_READY is False
    assert ui_language.resolve("auto", detect=lambda: "en") == "ko"
    assert ui_language.resolve(None, detect=lambda: "en") == "ko"
    monkeypatch.setattr(ui_language, "AUTO_ENGLISH_READY", True)
    assert ui_language.resolve("auto", detect=lambda: "en") == "en"
    assert ui_language.resolve("auto", detect=lambda: "ko") == "ko"


def test_영어가_준비되기_전에는_고르는_칸을_숨기라고_알린다(monkeypatch):
    monkeypatch.setattr(server, "_cycles_using_window_binding", lambda: [])
    assert server.get_app_settings()["ui_language_choosable"] is False
    monkeypatch.setattr(ui_language, "AUTO_ENGLISH_READY", True)
    assert server.get_app_settings()["ui_language_choosable"] is True


def test_Windows_언어를_못_읽으면_한국어(monkeypatch):
    import ctypes

    class Broken:
        def __getattr__(self, name):
            raise OSError("no kernel32")

    monkeypatch.setattr(ctypes, "windll", Broken(), raising=False)
    assert ui_language.windows_language() == "ko"


def test_설정은_세_가지만_받는다(monkeypatch, tmp_path):
    monkeypatch.setattr(server, "APP_SETTINGS_PATH", str(tmp_path / "app_settings.json"))
    monkeypatch.setattr(server, "_apply_app_settings_to_engine", lambda cfg: None)
    monkeypatch.setattr(server, "broadcast_state_update", lambda: None)
    assert server.set_app_settings(server.AppSettingsRequest(ui_language="fr"))["status"] == "error"
    ok = server.set_app_settings(server.AppSettingsRequest(ui_language="en"))
    assert ok["status"] == "ok" and ok["settings"]["ui_language"] == "en"


def test_영어면_화면에_언어를_실어_보낸다(monkeypatch):
    monkeypatch.setattr(server, "_load_app_settings", lambda: dict(server._APP_SETTINGS_DEFAULT, ui_language="en", theme="light"))
    assert b'<html lang="en" data-lang="en" data-theme="light">' in server.serve_frontend().body
    monkeypatch.setattr(server, "_load_app_settings", lambda: dict(server._APP_SETTINGS_DEFAULT, ui_language="en", theme="dark"))
    assert b'<html lang="en" data-lang="en" data-theme="dark">' in server.serve_frontend().body
    # 한국어 + 밝게는 파일 그대로(번역기는 data-lang이 없으면 아무것도 안 한다).
    monkeypatch.setattr(server, "_load_app_settings", lambda: dict(server._APP_SETTINGS_DEFAULT, ui_language="ko", theme="light"))
    assert server.serve_frontend().__class__.__name__ == "FileResponse"
