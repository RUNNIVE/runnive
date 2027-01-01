# SPDX-FileCopyrightText: 2026 ORNel
# SPDX-License-Identifier: GPL-3.0-only
"""음량·재생 키가 글자로 녹화되거나, 대문자가 음량 키로 재생되지 않는가(2026-12-25 실제 신고).

Fn+F8(음량 올림)이 대문자 'B'로 녹화됐다. 두 키는 번호가 같고(0x30) 앞의 E0만 다른데, keyboard 라이브러리가 번호로
이름을 물어서다. 거꾸로 대문자 'B'를 누르라고 하면 음량 키가 먼저 골라졌다. 진짜 키보드는 쓰지 않는다.
"""
import os
import subprocess
import sys

import pytest

import keyboard
import keyboard._winkeyboard as winkb
import macro_core
from macro_core import MacroEngine, normalize_key_name

MEDIA = {0xAD: ("volume mute", 0x20), 0xAE: ("volume down", 0x2E), 0xAF: ("volume up", 0x30),
         0xB0: ("next track", 0x19), 0xB1: ("previous track", 0x10), 0xB2: ("stop media", 0x24),
         0xB3: ("play/pause media", 0x22), 0xAC: ("browser start and home", 0x32), 0xB7: ("start application 2", 0x21)}


def _sent(monkeypatch, action):
    """keyboard가 Windows에 보내려던 (가상 키, 떼기인가)."""
    sent = []

    class User32:
        def __getattr__(self, name):
            return getattr(real, name)

        def keybd_event(self, vk, scan, flags, extra):
            sent.append((vk, bool(flags & 2)))
    real = winkb.user32
    monkeypatch.setattr(winkb, "user32", User32())
    action()
    return sent


@pytest.mark.parametrize("vk", MEDIA)
def test_특수_키는_제_이름으로_들어온다(vk):
    name, scan = MEDIA[vk]
    for modifiers in ((), ("shift",), ("caps lock",)):
        assert next(iter(winkb.get_event_names(scan, vk, 1, modifiers))) == name


@pytest.mark.parametrize("letter", list("ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz"))
def test_글자는_그_글자_키로_나간다(monkeypatch, letter):
    engine = MacroEngine()
    engine._guard_bound_input = lambda *a, **k: None
    engine._send_input = lambda func, *a, **k: func(*a, **k)

    def tap():
        engine._press_replay_key(letter)
        engine._release_replay_key(letter)
    assert _sent(monkeypatch, tap) == [(ord(letter.upper()), False), (ord(letter.upper()), True)]


@pytest.mark.parametrize("vk", MEDIA)
def test_특수_키는_특수_키로_나간다(monkeypatch, vk):
    assert _sent(monkeypatch, lambda: keyboard.press_and_release(MEDIA[vk][0])) == [(vk, False), (vk, True)]


def test_이름표가_먼저_만들어져_있어도_고쳐진다():
    """keyboard를 먼저 쓴 뒤 macro_core를 불러와도 같다."""
    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    code = ("import keyboard; keyboard.key_to_scan_codes('B'); import macro_core;"
            "assert keyboard.key_to_scan_codes('B') == (48,), keyboard.key_to_scan_codes('B')")
    done = subprocess.run([sys.executable, "-c", code], cwd=root, stdin=subprocess.DEVNULL, capture_output=True, text=True,
                          encoding="utf-8", errors="replace")
    assert done.returncode == 0, done.stderr


def test_편집_창에서_누른_음량_키도_같은_이름이다():
    for browser, name in (("AudioVolumeUp", "volume up"), ("AudioVolumeMute", "volume mute"), ("MediaPlayPause", "play/pause media")):
        assert normalize_key_name(browser) == name
        assert keyboard.key_to_scan_codes(name)
