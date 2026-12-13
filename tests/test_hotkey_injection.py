# SPDX-FileCopyrightText: 2026 ORNel
# SPDX-License-Identifier: GPL-3.0-only
"""⌨️ Ornel 단축키는 사람이 누른 것만 받는다 + 정지 키를 하나 더 정할 수 있다.

keyboard 라이브러리는 프로그램이 보낸 키도 단축키로 처리해서, 매크로 단계의 F10(ERP 메뉴 등)이 매크로를
멈추고 일지엔 '사용자가 정지'로 남았다. 노트북은 F10이 음량 키라 Fn 없이 정지가 안 됐다.
"""
import time

import pytest

import macro_core
from macro_core import MacroEngine, hotkey_injected_recently, note_injected_keys


def test_엔진이_방금_보낸_키로_눌린_단축키는_무시한다(monkeypatch):
    import backend.server as srv
    calls = []
    handler = srv._unless_injected("f10", lambda: calls.append("stop"))
    handler()
    assert calls == ["stop"]                         # 사람이 눌렀다
    note_injected_keys("f10")
    handler()
    assert calls == ["stop"]                         # 매크로가 보낸 F10 - 무시
    monkeypatch.setattr(macro_core, "INJECTED_HOTKEY_WINDOW", 0.6)
    assert hotkey_injected_recently("f10")
    assert not hotkey_injected_recently("f10", within=-1)


def test_조합키는_모든_키를_엔진이_보냈을_때만_무시한다():
    note_injected_keys("ctrl+alt+q")
    assert hotkey_injected_recently("ctrl+alt+q")
    assert not hotkey_injected_recently("ctrl+alt+zzz_never_sent")


def test_키_액션이_보낸_키를_기록한다(monkeypatch):
    eng = MacroEngine()
    eng.is_running = True
    eng.update_status = lambda m: None
    monkeypatch.setattr(eng, "_check_global_duration", lambda: None)
    monkeypatch.setattr(eng, "_wait_for_usable_screen", lambda: None)
    monkeypatch.setattr(macro_core.keyboard, "press_and_release", lambda combo: None)
    before = time.monotonic()
    eng._execute_single_action({"type": "key_down", "key": "f9", "name": "다시 계산"})
    assert macro_core._INJECTED_KEYS["f9"] >= before


@pytest.mark.parametrize("value, ok", [
    ("", True), ("ctrl+alt+q", True), ("Ctrl + Alt + Q", True), ("f12", True), ("shift+f11", True),
    ("q", False), ("f10", False), ("pause", False), ("ctrl+alt+없는키", False), ("alt", False),
])
def test_정지_키_설정은_안전한_조합만_받는다(value, ok):
    import backend.server as srv
    normalized, problem = srv._check_extra_stop_hotkey(value)
    assert (problem is None) == ok, (value, problem)
    if ok and value:
        assert normalized == " ".join(value.lower().split()).replace(" + ", "+")


def test_설정_저장이_틀린_정지_키를_거절한다(monkeypatch, tmp_path):
    import backend.server as srv
    monkeypatch.setattr(srv, "_save_app_settings", lambda cfg: None)
    res = srv.set_app_settings(srv.AppSettingsRequest(extra_stop_hotkey="q"))
    assert res["status"] == "error"
