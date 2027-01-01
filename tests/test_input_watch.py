# SPDX-FileCopyrightText: 2026 ORNel
# SPDX-License-Identifier: GPL-3.0-only
"""⌨️ 정지 키 예비 감지·떼인 훅 다시 걸기·안 쓰는 마우스 훅 떼기(4차 점검 B4).

진짜 Windows로 확인하는 것: 원시 입력 창이 키를 받는다(F24 - 아무 프로그램도 쓰지 않는 키), 키보드 훅을 새로 걸어도
키가 들어온다, 마우스 훅을 뗐다가 다시 걸어도 움직임이 들어온다.
"""
import ctypes
import os
import sys
import threading
import time

import pytest

from backend import input_watch
from backend.input_watch import HookWatchdog, MouseHookJanitor, RawStopKeys, parse_combo

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
WINDOWS = sys.platform == "win32"
VK_F24 = 0x87


def _wait(pred, timeout=2.0):
    end = time.monotonic() + timeout
    while time.monotonic() < end:
        if pred():
            return True
        time.sleep(0.02)
    return pred()


def test_조합_키를_원시_입력_키_번호로_바꾼다():
    assert parse_combo("f10") == ((), 0x79)
    groups, vk = parse_combo("ctrl+alt+q")
    assert vk == ord("Q") and 0x11 in groups[0] and 0x12 in groups[1]
    assert parse_combo("shift+f24")[1] == VK_F24
    assert parse_combo("ctrl+알") is None and parse_combo("hyper+q") is None and parse_combo("") is None


def test_사람이_누른_정지_키만_한_번_받는다():
    stops = []
    raw = RawStopKeys(lambda: stops.append(1), keys=["f10", "ctrl+alt+q"])
    raw.handle_key(0x79, False, injected=False)
    raw.handle_key(0x79, False, injected=False)            # 꾹 누른 반복
    raw.handle_key(0x79, True, injected=False)
    assert stops == [1]
    raw.handle_key(0x79, False, injected=True)             # 매크로가 보낸 F10
    raw.handle_key(0x79, True, injected=True)
    assert stops == [1]
    for vk in (0xA2, 0xA4):
        raw.handle_key(vk, False, injected=False)
    raw.handle_key(ord("Q"), False, injected=False)
    assert stops == [1, 1]
    raw.handle_key(ord("Q"), True, injected=False)
    raw.handle_key(0xA4, True, injected=False)
    raw.handle_key(ord("Q"), False, injected=False)        # alt를 뗐다 - ctrl+q는 정지가 아니다
    assert stops == [1, 1]


def test_엔진이_방금_보낸_키면_원시_입력이어도_무시한다():
    stops = []
    raw = RawStopKeys(lambda: stops.append(1), keys=["f10"], is_injected=lambda name: name == "f10")
    raw.handle_key(0x79, False, injected=False)
    assert stops == []


@pytest.mark.skipif(not WINDOWS, reason="Windows 원시 입력")
def test_진짜_원시_입력_창이_키를_받는다():
    stops = []
    raw = RawStopKeys(lambda: stops.append(1), keys=["f24"], accept_injected=True)
    try:
        assert raw.start() is True and raw.running
        u = ctypes.windll.user32
        u.keybd_event(VK_F24, 0, 0, 0)
        u.keybd_event(VK_F24, 0, 2, 0)
        assert _wait(lambda: stops == [1])
    finally:
        raw.stop()
    assert not raw.running


@pytest.mark.skipif(not WINDOWS, reason="Windows 원시 입력")
def test_보낸_키는_장치가_없어_사람_키로_치지_않는다():
    stops, physical = [], []
    raw = RawStopKeys(lambda: stops.append(1), keys=["f24"], on_physical_key=physical.append)
    try:
        assert raw.start()
        u = ctypes.windll.user32
        u.keybd_event(VK_F24, 0, 0, 0)
        u.keybd_event(VK_F24, 0, 2, 0)
        time.sleep(0.4)
    finally:
        raw.stop()
    assert stops == [] and physical == []


def test_훅이_못_본_사람_키가_이어지면_한_번_다시_건다():
    clock = {"t": 100.0}
    rearms, reports = [], []
    dog = HookWatchdog(lambda: rearms.append(1) or True, report=reports.append, clock=lambda: clock["t"])
    for i in range(5):
        clock["t"] = 110.0 + i
        dog.physical_key()
    assert rearms == [1] and "다시 시작했습니다" in reports[0]
    for i in range(10):                                   # 다시 건 뒤 훅이 볼 때까지는 되풀이하지 않는다
        clock["t"] = 200.0 + i
        dog.physical_key()
    assert rearms == [1]
    dog.hook_saw_key()
    for i in range(5):
        clock["t"] = 300.0 + i
        dog.physical_key()
    assert rearms == [1, 1]


def test_훅도_키를_봤으면_다시_걸지_않는다():
    clock = {"t": 100.0}
    rearms = []
    dog = HookWatchdog(lambda: rearms.append(1) or True, clock=lambda: clock["t"])
    for i in range(8):
        clock["t"] = 110.0 + i
        dog.hook_saw_key()
        dog.physical_key()
    assert rearms == []


@pytest.mark.skipif(not WINDOWS, reason="Windows 저수준 훅")
def test_키보드_훅을_새로_걸어도_키가_들어온다():
    import keyboard
    got = []

    def saw(event):
        if event.scan_code and event.event_type == "down":
            got.append(event.name)
    keyboard.hook(saw)
    u = ctypes.windll.user32
    try:
        assert input_watch.rearm_keyboard_hook() is True
        time.sleep(0.3)
        u.keybd_event(VK_F24, 0x76, 0, 0)
        u.keybd_event(VK_F24, 0x76, 2, 0)
        assert _wait(lambda: got)
        time.sleep(0.3)
        assert got == ["f24"]          # 한 번만 - 옛 훅이 남아 있으면 두 번 들어온다
    finally:
        keyboard.unhook(saw)


@pytest.mark.skipif(not WINDOWS, reason="Windows 저수준 훅")
def test_안_쓰는_마우스_훅을_떼고_다시_쓸_수_있다():
    import mouse
    input_watch.guard_mouse_listener()
    cb = mouse.hook(lambda e: None)
    old = mouse._listener.listening_thread
    mouse.unhook(cb)
    assert input_watch.release_idle_mouse_hook() is True
    assert not old.is_alive() and mouse._listener.listening is False
    got = []
    mouse.hook(got.append)
    try:
        time.sleep(0.2)
        u = ctypes.windll.user32
        u.mouse_event(1, 1, 0, 0, 0)
        u.mouse_event(1, -1, 0, 0, 0)
        assert _wait(lambda: got)
    finally:
        mouse.unhook(got.append)
    assert input_watch.release_idle_mouse_hook() is True


def test_듣는_쪽이_있으면_떼지_않고_두_번_연달아_비었을_때만_뗀다(monkeypatch):
    import mouse
    released = []
    janitor = MouseHookJanitor(release=lambda: released.append(1) or True)
    monkeypatch.setattr(mouse._listener, "listening", True, raising=False)
    monkeypatch.setattr(mouse._listener, "handlers", [lambda e: None])
    assert janitor.tick() is False and janitor.tick() is False
    monkeypatch.setattr(mouse._listener, "handlers", [])
    assert janitor.tick() is False
    assert janitor.tick() is True and released == [1]


def test_서버가_켤_때_예비_정지_키를_건다():
    src = open(os.path.join(ROOT, "backend", "server.py"), encoding="utf-8").read()
    assert "_start_input_watch()" in src
    assert 'lambda: _forget_recorded_combo(_EXTRA_STOP_HOTKEY["combo"], _HOTKEY_HANDLERS["stop"])()' in src
    assert '_INPUT_WATCH["raw"].set_keys(' in src     # '정지 키 하나 더'를 바꾸면 따라간다
