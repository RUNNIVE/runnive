# SPDX-FileCopyrightText: 2026 ORNel
# SPDX-License-Identifier: GPL-3.0-only
"""⌨️ 쉬는 중엔 키보드 훅을 떼고 단축키는 원시 입력으로(개선_계획_4차.md B4 남은 것).

훅이 걸려 있으면 쉬는 동안에도 이 PC의 모든 키가 파이썬을 지난다. 이제 실행·녹화·캡처가 없으면 keyboard 라이브러리의
듣기 스레드를 끝내 훅을 떼고, F7·F8·F9·Pause·매크로 단축키는 원시 입력 창이 받는다. 진짜 Windows로 확인한다(F24 사용).
"""
import ctypes
import sys
import time

import pytest

from backend import input_watch
from backend.input_watch import KeyboardHookSwitch, RawStopKeys

WINDOWS = sys.platform == "win32"
VK_F24, VK_CTRL = 0x87, 0x11


def _wait(pred, timeout=2.0):
    end = time.monotonic() + timeout
    while time.monotonic() < end:
        if pred():
            return True
        time.sleep(0.02)
    return pred()


# ---------------------------------------------------------------- 키 판정(가짜 키)
def test_쉬는_중엔_단축키_전부를_받고_다른_조합키가_눌려_있으면_안_받는다():
    fired = []
    raw = RawStopKeys(lambda: fired.append("stop"), keys=["f10"])
    raw.set_idle_handlers({"f9": lambda: fired.append("f9"), "ctrl+alt+1": lambda: fired.append("macro")})
    raw.handle_key(0x78, False, injected=False)
    raw.handle_key(0x78, True, injected=False)
    time.sleep(0.1)
    assert fired == []                                   # 훅이 있을 때는 원시 입력이 F9를 받지 않는다
    raw.idle_owner = True
    raw.handle_key(0x78, False, injected=True)           # 원격 데스크톱처럼 장치 없는 사람 키도
    raw.handle_key(0x78, True, injected=True)
    assert _wait(lambda: fired == ["f9"])
    raw.handle_key(VK_CTRL, False, injected=False)
    raw.handle_key(0x78, False, injected=False)          # Ctrl+F9는 F9가 아니다
    raw.handle_key(0x78, True, injected=False)
    raw.handle_key(0x12, False, injected=False)          # Ctrl+Alt+1
    raw.handle_key(0x31, False, injected=False)
    assert _wait(lambda: fired == ["f9", "macro"])


def test_엔진이_방금_보낸_키는_쉬는_중에도_무시한다():
    fired = []
    raw = RawStopKeys(lambda: None, keys=["f10"], is_injected=lambda name: name == "f9")
    raw.set_idle_handlers({"f9": lambda: fired.append(1)})
    raw.idle_owner = True
    raw.handle_key(0x78, False, injected=True)
    time.sleep(0.1)
    assert fired == []


class _Listener:
    def __init__(self):
        self.handlers = ["감시"]
        self.listening = True
        self.listening_thread = None
        self.started = 0

    def start_if_necessary(self):
        self.started += 1


def test_실행이_없으면_두_번째에_떼고_일이_생기면_다시_건다(monkeypatch):
    rearmed, ended = [], []
    monkeypatch.setattr(input_watch, "rearm_keyboard_hook", lambda: rearmed.append(1) or True)
    monkeypatch.setattr(input_watch, "_end_listen_thread", lambda thread: ended.append(thread) or True)

    class _Raw:
        running = True
        idle_owner = False
    busy = {"v": False}
    watchdog = input_watch.HookWatchdog(lambda: True)
    listener = _Listener()
    switch = KeyboardHookSwitch(_Raw(), watchdog, lambda: busy["v"], listener=listener)
    assert switch.install()
    switch.tick()
    assert not switch.hook_off
    switch.tick()
    assert switch.hook_off and switch.raw.idle_owner and watchdog.paused and len(ended) == 1
    assert watchdog.physical_key() is False                   # 일부러 뗀 훅을 '떼였다'고 다시 걸지 않는다
    busy["v"] = True
    switch.tick()
    assert not switch.hook_off and rearmed == [1] and not switch.raw.idle_owner and not watchdog.paused


def test_누가_새로_듣기_시작하면_바로_깨우고_듣는_동안은_떼지_않는다(monkeypatch):
    monkeypatch.setattr(input_watch, "rearm_keyboard_hook", lambda: True)
    monkeypatch.setattr(input_watch, "_end_listen_thread", lambda thread: True)

    class _Raw:
        running = True
        idle_owner = False
    listener = _Listener()
    switch = KeyboardHookSwitch(_Raw(), None, lambda: False, listener=listener)
    switch.install()
    switch.tick()
    switch.tick()
    assert switch.hook_off
    listener.start_if_necessary()                              # keyboard.hook()·add_hotkey가 부르는 길
    listener.handlers.append("키 캡처")
    assert not switch.hook_off and listener.started == 1
    for _ in range(3):
        switch.tick()
    assert not switch.hook_off                                 # 캡처가 듣는 동안은 그대로
    listener.handlers.remove("키 캡처")
    switch.tick()
    switch.tick()
    assert switch.hook_off


# ---------------------------------------------------------------- 진짜 Windows
@pytest.mark.skipif(not WINDOWS, reason="Windows 저수준 훅·원시 입력")
def test_진짜로_훅을_떼면_원시_입력이_받고_다시_걸면_훅이_받는다():
    import keyboard
    hook_saw, raw_saw = [], []

    def saw(event):
        if event.event_type == "down" and event.name == "f24":
            hook_saw.append(1)
    keyboard.hook(saw)
    raw = RawStopKeys(lambda: None, keys=["f10"])
    raw.set_idle_handlers({"f24": lambda: raw_saw.append(1)})
    assert raw.start()
    busy = {"v": False}
    switch = KeyboardHookSwitch(raw, None, lambda: busy["v"])
    assert switch.install()
    u = ctypes.windll.user32
    try:
        switch.tick()
        switch.tick()
        assert switch.hook_off and not keyboard._listener.listening_thread.is_alive()
        u.keybd_event(VK_F24, 0x76, 0, 0)
        u.keybd_event(VK_F24, 0x76, 2, 0)
        assert _wait(lambda: raw_saw == [1])
        time.sleep(0.2)
        assert hook_saw == []                                  # 훅이 없다 - 키가 파이썬을 지나지 않았다
        busy["v"] = True
        switch.tick()
        time.sleep(0.3)
        assert keyboard._listener.listening_thread.is_alive()
        u.keybd_event(VK_F24, 0x76, 0, 0)
        u.keybd_event(VK_F24, 0x76, 2, 0)
        assert _wait(lambda: hook_saw == [1])
        time.sleep(0.2)
        assert raw_saw == [1]                                  # 훅이 받을 땐 원시 입력은 단축키를 안 받는다
    finally:
        switch.stop()
        raw.stop()
        keyboard.unhook(saw)
        listener = keyboard._listener
        original = listener.start_if_necessary
        if getattr(original, "_ornel_switch", False):
            del listener.start_if_necessary                    # 시험이 끼운 길을 떼어 다른 시험에 남기지 않는다


def test_서버가_앱_단축키를_원시_입력에도_적어_둔다():
    import inspect
    import backend.server as server
    src = inspect.getsource(server)
    for key in ("'f8'", "'f7'", "'f9'", "'pause'"):
        assert f"_add_app_hotkey({key}" in src
    assert "input_watch.KeyboardHookSwitch(raw, watchdog, _keyboard_hook_needed)" in src
    assert 'ORNEL_KEEP_KEYBOARD_HOOK' in src
