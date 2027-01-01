# SPDX-FileCopyrightText: 2026 ORNel
# SPDX-License-Identifier: GPL-3.0-only
"""⌨️ 키보드·마우스 감시를 오래 살려 두기(4차 점검 B4).

정지 키(F10)는 keyboard 라이브러리의 저수준 훅으로 듣는다. 그런데 훅 함수가 Windows가 정한 시간
(LowLevelHooksTimeout)을 넘기면 Windows는 **말없이 훅을 뗀다** - 파이썬 훅은 OCR·그림 찾기와 GIL을 나눠 쓰므로
늦어질 수 있다. 그러면 F10이 아무 말 없이 안 먹는다. 여기 세 가지가 그 빈틈을 막는다.

1. **예비 정지 키(Raw Input)**: 메시지 전용 창으로 키보드 원시 입력을 받는다(RIDEV_INPUTSINK). 훅이 아니라
   시간 제한으로 떼이지 않고 키를 삼키지도 않는다. 정지 키만 듣는다 - 정지는 두 번 들어와도 같은 결과다
   (시작·일시정지는 두 번 들어오면 뒤집히므로 여기서 듣지 않는다). 매크로가 보낸 키는 장치가 없어(hDevice 0) 무시한다.
2. **떼인 훅 다시 걸기**: 원시 입력에는 사람 키가 연달아 오는데 훅은 한동안 아무것도 못 봤으면 훅이 떼인 것이다 -
   keyboard 라이브러리의 듣기 스레드를 끝내고 새로 띄운다(스레드가 끝나면 Windows가 그 훅을 거둔다).
3. **마우스 훅 놓기**: mouse 라이브러리의 unhook은 파이썬 목록만 비우고 OS 훅은 남긴다. 녹화·창 고르기를 한 번
   쓰면 그 뒤로 모든 마우스 움직임이 파이썬을 지났다. 쓸 사람이 없으면 듣기 스레드를 끝내 훅을 뗀다.
"""

from __future__ import annotations

import collections
import ctypes
import threading
import time
from ctypes import wintypes
from typing import Callable, Dict, Iterable, List, Optional, Set, Tuple

WM_NULL = 0x0000
WM_DESTROY = 0x0002
WM_CLOSE = 0x0010
WM_INPUT = 0x00FF
WM_KEYDOWN = 0x0100
WM_SYSKEYDOWN = 0x0104
RIM_TYPEKEYBOARD = 1
RID_INPUT = 0x10000003
RIDEV_INPUTSINK = 0x00000100
RIDEV_REMOVE = 0x00000001
RI_KEY_BREAK = 0x01
HWND_MESSAGE = wintypes.HWND(-3)

_MODIFIER_VKS = {
    "ctrl": {0x11, 0xA2, 0xA3},
    "alt": {0x12, 0xA4, 0xA5},
    "shift": {0x10, 0xA0, 0xA1},
    "win": {0x5B, 0x5C},
}
_MODIFIER_VKS["windows"] = _MODIFIER_VKS["win"]
_MODIFIER_VKS["control"] = _MODIFIER_VKS["ctrl"]
_NAMED_VKS = {
    "space": 0x20, "enter": 0x0D, "tab": 0x09, "esc": 0x1B, "escape": 0x1B, "backspace": 0x08,
    "insert": 0x2D, "delete": 0x2E, "home": 0x24, "end": 0x23, "page up": 0x21, "page down": 0x22,
    "pageup": 0x21, "pagedown": 0x22, "left": 0x25, "up": 0x26, "right": 0x27, "down": 0x28,
    "pause": 0x13, "scroll lock": 0x91,
}


def parse_combo(combo: str) -> Optional[Tuple[Tuple[frozenset, ...], int]]:
    """'ctrl+alt+q' → ((ctrl VK들, alt VK들), Q의 VK). 원시 입력으로 알아들을 수 없는 키면 None(훅 쪽은 그대로 듣는다)."""
    parts = [p.strip().lower() for p in str(combo or "").split("+") if p.strip()]
    if not parts:
        return None
    *mods, key = parts
    groups = []
    for mod in mods:
        if mod not in _MODIFIER_VKS:
            return None
        groups.append(frozenset(_MODIFIER_VKS[mod]))
    if len(key) == 1 and key.isalnum() and key.isascii():
        vk = ord(key.upper())
    elif key in _NAMED_VKS:
        vk = _NAMED_VKS[key]
    elif key.startswith("f") and key[1:].isdigit() and 1 <= int(key[1:]) <= 24:
        vk = 0x70 + int(key[1:]) - 1
    else:
        return None
    return tuple(groups), vk


# ---------------------------------------------------------------- Win32 (따로 불러 다른 모듈의 argtypes와 섞이지 않게)
_user32 = ctypes.WinDLL("user32", use_last_error=True) if hasattr(ctypes, "WinDLL") else None
_kernel32 = ctypes.WinDLL("kernel32", use_last_error=True) if hasattr(ctypes, "WinDLL") else None
LRESULT = ctypes.c_ssize_t
WNDPROC = ctypes.WINFUNCTYPE(LRESULT, wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM) \
    if hasattr(ctypes, "WINFUNCTYPE") else None


class _WNDCLASSW(ctypes.Structure):
    _fields_ = [("style", wintypes.UINT), ("lpfnWndProc", ctypes.c_void_p), ("cbClsExtra", ctypes.c_int),
                ("cbWndExtra", ctypes.c_int), ("hInstance", wintypes.HINSTANCE), ("hIcon", wintypes.HICON),
                ("hCursor", wintypes.HANDLE), ("hbrBackground", wintypes.HBRUSH),
                ("lpszMenuName", wintypes.LPCWSTR), ("lpszClassName", wintypes.LPCWSTR)]


class _RAWINPUTDEVICE(ctypes.Structure):
    _fields_ = [("usUsagePage", wintypes.USHORT), ("usUsage", wintypes.USHORT),
                ("dwFlags", wintypes.DWORD), ("hwndTarget", wintypes.HWND)]


class _RAWINPUTHEADER(ctypes.Structure):
    _fields_ = [("dwType", wintypes.DWORD), ("dwSize", wintypes.DWORD),
                ("hDevice", wintypes.HANDLE), ("wParam", wintypes.WPARAM)]


class _RAWKEYBOARD(ctypes.Structure):
    _fields_ = [("MakeCode", wintypes.USHORT), ("Flags", wintypes.USHORT), ("Reserved", wintypes.USHORT),
                ("VKey", wintypes.USHORT), ("Message", wintypes.UINT), ("ExtraInformation", wintypes.ULONG)]


class _RAWINPUT(ctypes.Structure):
    _fields_ = [("header", _RAWINPUTHEADER), ("keyboard", _RAWKEYBOARD)]


def _setup_api():
    u = _user32
    u.DefWindowProcW.argtypes = [wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM]
    u.DefWindowProcW.restype = LRESULT
    u.RegisterClassW.argtypes = [ctypes.POINTER(_WNDCLASSW)]
    u.RegisterClassW.restype = wintypes.ATOM
    u.CreateWindowExW.argtypes = [wintypes.DWORD, wintypes.LPCWSTR, wintypes.LPCWSTR, wintypes.DWORD,
                                  ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int,
                                  wintypes.HWND, wintypes.HMENU, wintypes.HINSTANCE, wintypes.LPVOID]
    u.CreateWindowExW.restype = wintypes.HWND
    u.DestroyWindow.argtypes = [wintypes.HWND]
    u.RegisterRawInputDevices.argtypes = [ctypes.POINTER(_RAWINPUTDEVICE), wintypes.UINT, wintypes.UINT]
    u.RegisterRawInputDevices.restype = wintypes.BOOL
    u.GetRawInputData.argtypes = [wintypes.HANDLE, wintypes.UINT, wintypes.LPVOID,
                                  ctypes.POINTER(wintypes.UINT), wintypes.UINT]
    u.GetRawInputData.restype = wintypes.UINT
    u.GetMessageW.argtypes = [ctypes.POINTER(wintypes.MSG), wintypes.HWND, wintypes.UINT, wintypes.UINT]
    u.GetMessageW.restype = wintypes.BOOL
    u.TranslateMessage.argtypes = [ctypes.POINTER(wintypes.MSG)]
    u.DispatchMessageW.argtypes = [ctypes.POINTER(wintypes.MSG)]
    u.PostMessageW.argtypes = [wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM]
    u.PostMessageW.restype = wintypes.BOOL
    u.PostThreadMessageW.argtypes = [wintypes.DWORD, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM]
    u.PostThreadMessageW.restype = wintypes.BOOL
    u.PostQuitMessage.argtypes = [ctypes.c_int]
    _kernel32.GetModuleHandleW.argtypes = [wintypes.LPCWSTR]
    _kernel32.GetModuleHandleW.restype = wintypes.HMODULE


if _user32 is not None:
    _setup_api()


class RawStopKeys:
    """정지 키를 원시 입력으로 듣는 예비 귀. start()가 False면 이 PC에서는 못 쓰는 것이다(훅은 그대로 듣는다).

    on_stop()은 사람이 정지 키를 눌렀을 때 부른다. is_injected(이름)은 매크로가 방금 보낸 키인지 묻는다.
    on_physical_key(시각)은 사람의 키가 내려갈 때마다 부른다(떼인 훅 알아채기용)."""

    _class_counter = 0

    def __init__(self, on_stop: Callable[[], None], *, keys: Iterable[str] = ("f10",),
                 is_injected: Optional[Callable[[str], bool]] = None,
                 on_physical_key: Optional[Callable[[float], None]] = None,
                 accept_injected: bool = False):
        self.on_stop = on_stop
        self.is_injected = is_injected
        self.on_physical_key = on_physical_key
        self.accept_injected = accept_injected      # 시험에서만 - SendInput으로 넣은 키도 사람 키처럼 받는다
        self._combos: Dict[str, Tuple[Tuple[frozenset, ...], int]] = {}
        # 쉬는 중엔 이 창이 단축키 전부를 받는다(4차 점검 B4, KeyboardHookSwitch) - 이름 → (조합, 부를 함수).
        self._idle_handlers: Dict[str, Tuple[Tuple[frozenset, ...], int, Callable[[], None]]] = {}
        self.idle_owner = False
        self._down: Set[int] = set()
        # 실제로 눌려 있나(start가 채운다). 원시 입력은 잠금 화면(Win+L, Ctrl+Alt+Del)에서 뗀 것을 못 본다.
        self.key_is_down: Optional[Callable[[int], bool]] = None
        self._lock = threading.Lock()
        self._thread: Optional[threading.Thread] = None
        self._hwnd = None
        self._ready = threading.Event()
        self._ok = False
        self._wndproc = None
        self.set_keys(keys)

    def set_keys(self, keys: Iterable[str]):
        combos = {}
        for name in keys:
            parsed = parse_combo(name)
            if parsed:
                combos[str(name).lower()] = parsed
        with self._lock:
            self._combos = combos

    def set_idle_handlers(self, handlers: Dict[str, Callable[[], None]]):
        """쉬는 중에 받을 단축키(F7·F8·F9·Pause·매크로 단축키). 정지 키는 set_keys 쪽이 늘 받는다."""
        parsed = {}
        for name, callback in (handlers or {}).items():
            combo = parse_combo(name)
            if combo and callback is not None:
                parsed[str(name).lower()] = (combo[0], combo[1], callback)
        with self._lock:
            self._idle_handlers = parsed

    @property
    def running(self) -> bool:
        return bool(self._ok and self._thread and self._thread.is_alive())

    def start(self, timeout: float = 3.0) -> bool:
        if _user32 is None:
            return False
        if self.running:
            return True
        self.key_is_down = lambda vk: bool(_user32.GetAsyncKeyState(vk) & 0x8000)
        self._ready.clear()
        self._thread = threading.Thread(target=self._run, daemon=True, name="ornel-raw-stop-keys")
        self._thread.start()
        self._ready.wait(timeout)
        return self._ok

    def stop(self):
        hwnd = self._hwnd
        if hwnd:
            _user32.PostMessageW(hwnd, WM_CLOSE, 0, 0)
        if self._thread is not None:
            self._thread.join(2.0)

    # ---------------------------------------------------------------- 창과 메시지
    def _run(self):
        try:
            hinst = _kernel32.GetModuleHandleW(None)
            RawStopKeys._class_counter += 1
            cls_name = f"OrnelRawStopKeys{RawStopKeys._class_counter}"
            self._wndproc = WNDPROC(self._proc)
            wc = _WNDCLASSW()
            wc.lpfnWndProc = ctypes.cast(self._wndproc, ctypes.c_void_p)
            wc.hInstance = hinst
            wc.lpszClassName = cls_name
            if not _user32.RegisterClassW(ctypes.byref(wc)):
                return
            hwnd = _user32.CreateWindowExW(0, cls_name, "Ornel stop keys", 0, 0, 0, 0, 0,
                                           HWND_MESSAGE, None, hinst, None)
            if not hwnd:
                return
            self._hwnd = hwnd
            device = _RAWINPUTDEVICE(0x01, 0x06, RIDEV_INPUTSINK, hwnd)    # 일반 데스크톱 · 키보드
            if not _user32.RegisterRawInputDevices(ctypes.byref(device), 1, ctypes.sizeof(_RAWINPUTDEVICE)):
                _user32.DestroyWindow(hwnd)
                return
            self._ok = True
        except Exception:
            return
        finally:
            self._ready.set()
        msg = wintypes.MSG()
        while _user32.GetMessageW(ctypes.byref(msg), None, 0, 0) > 0:
            _user32.TranslateMessage(ctypes.byref(msg))
            _user32.DispatchMessageW(ctypes.byref(msg))
        self._ok = False
        self._hwnd = None

    def _proc(self, hwnd, msg, wparam, lparam):
        if msg == WM_INPUT:
            try:
                self._on_input(lparam)
            except Exception:
                pass
        elif msg == WM_CLOSE:
            try:
                remove = _RAWINPUTDEVICE(0x01, 0x06, RIDEV_REMOVE, None)
                _user32.RegisterRawInputDevices(ctypes.byref(remove), 1, ctypes.sizeof(_RAWINPUTDEVICE))
            except Exception:
                pass
            _user32.DestroyWindow(hwnd)
            return 0
        elif msg == WM_DESTROY:
            _user32.PostQuitMessage(0)
            return 0
        return _user32.DefWindowProcW(hwnd, msg, wparam, lparam)

    def _on_input(self, lparam):
        data = _RAWINPUT()
        size = wintypes.UINT(ctypes.sizeof(data))
        got = _user32.GetRawInputData(lparam, RID_INPUT, ctypes.byref(data), ctypes.byref(size),
                                      ctypes.sizeof(_RAWINPUTHEADER))
        if got in (0, 0xFFFFFFFF) or data.header.dwType != RIM_TYPEKEYBOARD:
            return
        self.handle_key(int(data.keyboard.VKey), bool(data.keyboard.Flags & RI_KEY_BREAK),
                        injected=not data.header.hDevice)

    def _really_down(self, groups: Iterable[frozenset]) -> bool:
        """이 조합키 중 눌린 것이 있나. 기억만 믿으면 Win+L 뒤 Win이 영영 눌린 채로 남아 단축키가 먹지 않는다(5차 점검 B1)."""
        held = [vk for vk in self._down if any(vk in group for group in groups)]
        if held and self.key_is_down is not None:
            for vk in held:
                if not self.key_is_down(vk):
                    self._down.discard(vk)
            held = [vk for vk in held if vk in self._down]
        return bool(held)

    # ---------------------------------------------------------------- 키 판정(시험이 직접 부른다)
    def handle_key(self, vk: int, released: bool, *, injected: bool):
        if released:
            self._down.discard(vk)
            return
        if vk in self._down:
            return                      # 꾹 누르고 있어 반복해서 오는 것
        self._down.add(vk)
        # 쉬는 중엔 장치 없는 키도 받는다 - 원격 데스크톱은 사람 키도 장치 없이 오고(이때 Ornel은 아무것도 안 보낸다),
        # 훅도 예전부터 다른 프로그램이 보낸 키를 받아 왔다. Ornel이 방금 보낸 키는 is_injected가 거른다.
        if injected and not self.accept_injected and not self.idle_owner:
            return                      # 매크로가 보낸 키(장치 없음)
        if not injected and self.on_physical_key is not None:
            try:
                self.on_physical_key(time.monotonic())
            except Exception:
                pass
        with self._lock:
            combos = dict(self._combos)
            idle = dict(self._idle_handlers) if self.idle_owner else {}
        for name, (groups, key_vk) in combos.items():
            if vk != key_vk or not all(self._down & group for group in groups):
                continue
            if self.is_injected is not None and self.is_injected(name):
                return
            try:
                self.on_stop()
            except Exception:
                pass
            return
        # 조합이 긴 것부터(ctrl+alt+1이 alt+1보다 먼저) - 훅이 고르는 순서와 같게.
        for name, (groups, key_vk, callback) in sorted(idle.items(), key=lambda kv: -len(kv[1][0])):
            if vk != key_vk or not all(self._down & group for group in groups):
                continue
            others = [frozenset(vks) for mod, vks in _MODIFIER_VKS.items()
                      if mod in ("ctrl", "alt", "shift", "win") and frozenset(vks) not in groups]
            if self._really_down(others):
                continue                # 다른 조합키가 눌려 있다 - Ctrl+F9는 F9가 아니다
            if self.is_injected is not None and self.is_injected(name):
                return
            threading.Thread(target=_call_quietly, args=(callback,), daemon=True).start()
            return


class HookWatchdog:
    """원시 입력에는 사람 키가 연달아 오는데 키보드 훅은 그동안 아무것도 못 봤다 → 훅이 떼였다고 보고 다시 건다.

    관리자 권한 창이 맨 앞이면 훅이 그 창의 키를 못 보는데 원시 입력은 볼 수도 있다. 그래서 한 번 다시 건 뒤에는
    훅이 키를 다시 볼 때까지 또 걸지 않는다(그 창에서 타자 치는 동안 되풀이하지 않게)."""

    def __init__(self, rearm: Callable[[], bool], *, report: Optional[Callable[[str], None]] = None,
                 presses: int = 5, window: float = 10.0, slack: float = 1.5, cooldown: float = 60.0,
                 clock: Callable[[], float] = time.monotonic):
        self.rearm = rearm
        self.report = report
        self.presses = presses
        self.window = window
        self.slack = slack
        self.cooldown = cooldown
        self.clock = clock
        self._raw = collections.deque(maxlen=presses)
        self._hook_seen = clock()
        self._last_rearm = -1e9
        self._await_hook = False
        self.paused = False             # 쉬는 중 일부러 훅을 뗐다(KeyboardHookSwitch) - 다시 걸지 않는다

    def hook_saw_key(self, *_event):
        self._hook_seen = self.clock()
        self._await_hook = False

    def physical_key(self, when: Optional[float] = None):
        when = self.clock() if when is None else when
        if self.paused:
            self._raw.clear()
            return False
        self._raw.append(when)
        if self._await_hook or len(self._raw) < self.presses or self._raw[-1] - self._raw[0] > self.window:
            return False
        if self._hook_seen >= self._raw[0] - self.slack or when - self._last_rearm < self.cooldown:
            return False
        self._last_rearm = when
        self._await_hook = True
        self._raw.clear()
        ok = False
        try:
            ok = bool(self.rearm())
        except Exception:
            ok = False
        if self.report is not None:
            try:
                self.report("⌨️ 키 입력을 감지하지 못해 단축키 감시를 다시 시작했습니다(Windows가 해제했거나 관리자 권한 창이 앞에 있었습니다)."
                            if ok else "⌨️ 단축키 감시를 다시 시작하지 못했습니다. F10으로는 계속 정지할 수 있습니다 - "
                            "F9나 Pause가 작동하지 않으면 RUNNIVE를 다시 시작하세요.")
            except Exception:
                pass
        return True


def _call_quietly(callback):
    try:
        callback()
    except Exception as exc:
        print(f"[Ornel] 단축키 처리 실패: {exc}")


class KeyboardHookSwitch:
    """쉬는 중엔 keyboard 라이브러리의 OS 훅을 떼고, 단축키는 원시 입력(RawStopKeys)이 받는다(4차 점검 B4).

    훅이 걸려 있으면 쉬는 동안에도 이 PC의 모든 키가 파이썬을 지난다 - 은행 보안 프로그램이 '키 가로채기'로 보고,
    파이썬이 바쁘면 모든 타자가 늦는다. 원시 입력은 키를 지켜볼 뿐 가로채지 않는다.

    - busy()가 참이거나(실행·녹화·캡처·시험 중) 누군가 keyboard.hook()으로 새로 듣기 시작하면 바로 훅을 다시 건다.
    - 쉬는 상태가 idle_ticks번 이어지면 듣기 스레드를 끝내 훅을 뗀다(Windows는 끝난 스레드의 훅을 거둔다).
    - 원시 입력을 못 켠 PC에서는 아무것도 하지 않는다(훅이 그대로 다 받는다)."""

    def __init__(self, raw: RawStopKeys, watchdog: Optional["HookWatchdog"], busy: Callable[[], bool], *,
                 idle_ticks: int = 2, interval: float = 0.5, listener=None):
        self.raw = raw
        self.watchdog = watchdog
        self.busy = busy
        self.idle_ticks = idle_ticks
        self.interval = interval
        self._listener = listener
        self._baseline: list = []
        self._idle = 0
        self.hook_off = False
        self._lock = threading.RLock()
        self._stop = threading.Event()
        self._thread: Optional[threading.Thread] = None

    def _keyboard_listener(self):
        if self._listener is None:
            import keyboard
            self._listener = keyboard._listener
        return self._listener

    def install(self) -> bool:
        """지금 걸려 있는 듣는 쪽(단축키 감시 등)을 기준으로 잡고, 새로 듣기 시작하는 길에 '깨우기'를 끼운다."""
        try:
            listener = self._keyboard_listener()
        except Exception:
            return False
        self._baseline = list(getattr(listener, "handlers", []))
        original = listener.start_if_necessary
        if getattr(original, "_ornel_switch", False):
            return True

        def start_if_necessary(*args, **kwargs):
            self.wake()
            return original(*args, **kwargs)
        start_if_necessary._ornel_switch = True
        listener.start_if_necessary = start_if_necessary
        return True

    def _extra_listeners(self) -> bool:
        handlers = list(getattr(self._keyboard_listener(), "handlers", []))
        return any(not any(h is b for b in self._baseline) for h in handlers)

    def tick(self):
        try:
            busy = bool(self.busy()) or self._extra_listeners()
        except Exception:
            busy = True
        if busy:
            self._idle = 0
            if self.hook_off:
                self.wake()
            return
        self._idle += 1
        if not self.hook_off and self._idle >= self.idle_ticks and self.raw.running:
            self.sleep()

    def sleep(self):
        with self._lock:
            if self.hook_off:
                return
            self.raw.idle_owner = True          # 먼저 원시 입력이 받게 하고 훅을 뗀다 - 틈에 눌린 키도 받는다
            if self.watchdog is not None:
                self.watchdog.paused = True
            listener = self._keyboard_listener()
            if _end_listen_thread(getattr(listener, "listening_thread", None)):
                self.hook_off = True
            else:
                self.raw.idle_owner = False
                if self.watchdog is not None:
                    self.watchdog.paused = False

    def wake(self):
        with self._lock:
            if not self.hook_off:
                return
            self.hook_off = False
            rearm_keyboard_hook()
            self.raw.idle_owner = False
            if self.watchdog is not None:
                self.watchdog.hook_saw_key()
                self.watchdog.paused = False

    def start(self):
        if self._thread is not None:
            return
        self._thread = threading.Thread(target=self._loop, daemon=True, name="ornel-hook-switch")
        self._thread.start()

    def stop(self):
        self._stop.set()
        self.wake()

    def _loop(self):
        while not self._stop.wait(self.interval):
            try:
                self.tick()
            except Exception:
                pass


# ---------------------------------------------------------------- 라이브러리 듣기 스레드 다루기
_ENDING: Set[int] = set()
_previous_excepthook = None


def _quiet_excepthook(args):
    # 두 라이브러리는 GetMessage에 빈 포인터(LPMSG())를 넘긴다 - 메시지가 오면 ctypes가 그 접근 위반을 OSError로
    # 바꿔 스레드가 끝난다. 우리가 일부러 끝낸 스레드면 그 오류 글을 찍지 않는다.
    if args.thread is not None and args.thread.ident in _ENDING and issubclass(args.exc_type, OSError):
        _ENDING.discard(args.thread.ident)
        return
    _previous_excepthook(args)


def _end_listen_thread(thread) -> bool:
    """keyboard·mouse 라이브러리의 듣기 스레드는 `while not GetMessage(...)`로 돈다 - 메시지 하나만 받아도
    빠져나와 스레드가 끝나고, Windows는 끝난 스레드의 훅을 거둔다."""
    global _previous_excepthook
    if thread is None or not thread.is_alive() or _user32 is None:
        return True
    native = getattr(thread, "native_id", None)
    if not native:
        return False
    if _previous_excepthook is None:
        _previous_excepthook = threading.excepthook
        threading.excepthook = _quiet_excepthook
    _ENDING.add(thread.ident)
    for _ in range(20):
        _user32.PostThreadMessageW(native, WM_NULL, 0, 0)
        thread.join(0.05)
        if not thread.is_alive():
            return True
    return False


def rearm_keyboard_hook() -> bool:
    """keyboard 라이브러리의 훅을 새로 건다(처리 스레드와 등록된 단축키는 그대로)."""
    try:
        import keyboard
        listener = keyboard._listener
    except Exception:
        return False
    if not getattr(listener, "listening", False):
        return False
    old = getattr(listener, "listening_thread", None)
    if not _end_listen_thread(old):
        return False
    def listen():
        try:
            listener.listen()
        except OSError:
            pass                    # 다음 다시 걸기에서 끝낼 때(위 _quiet_excepthook과 같은 까닭)
    fresh = threading.Thread(target=listen, daemon=True, name="keyboard-listen")
    listener.listening_thread = fresh
    fresh.start()
    return True


_MOUSE_STOP = object()
_mouse_lock = threading.RLock()
_mouse_guarded = False


def guard_mouse_listener() -> bool:
    """mouse.hook()이 '듣기 시작 + 목록에 넣기'를 이 자물쇠 안에서 하게 한다. 없으면 훅을 떼는 순간과 겹쳐
    새로 넣은 듣는 쪽이 아무것도 못 받을 수 있다(녹화가 마우스를 하나도 안 잡는다)."""
    global _mouse_guarded
    try:
        import mouse
        listener = mouse._listener
    except Exception:
        return False
    if _mouse_guarded:
        return True

    def add_handler(handler):
        with _mouse_lock:
            listener.start_if_necessary()
            listener.handlers.append(handler)
    listener.add_handler = add_handler
    _mouse_guarded = True
    return True


class MouseHookJanitor:
    """듣는 쪽이 없는 마우스 훅을 두 번 연달아 보면 뗀다(녹화·창 고르기·좌표 편집이 끝난 뒤)."""

    def __init__(self, interval: float = 20.0, release: Optional[Callable[[], bool]] = None):
        self.interval = interval
        self.release = release or release_idle_mouse_hook
        self._idle_seen = False
        self._stop = threading.Event()
        self._thread: Optional[threading.Thread] = None

    def tick(self) -> bool:
        try:
            import mouse
            listener = mouse._listener
            idle = bool(getattr(listener, "listening", False)) and not listener.handlers
        except Exception:
            return False
        if not idle:
            self._idle_seen = False
            return False
        if not self._idle_seen:
            self._idle_seen = True        # 한 번 더 보고 뗀다 - 막 끝나고 곧 다시 쓰는 경우가 흔하다
            return False
        self._idle_seen = False
        return bool(self.release())

    def start(self):
        if self._thread is None or not self._thread.is_alive():
            self._thread = threading.Thread(target=self._loop, daemon=True, name="ornel-mouse-janitor")
            self._thread.start()

    def stop(self):
        self._stop.set()

    def _loop(self):
        while not self._stop.wait(self.interval):
            try:
                self.tick()
            except Exception:
                pass


def release_idle_mouse_hook() -> bool:
    """mouse 라이브러리에 듣는 쪽이 하나도 없으면 OS 마우스 훅을 뗀다. 뗐으면 True.
    다음에 mouse.hook을 부르면 라이브러리가 스스로 다시 건다(듣기·처리 스레드를 처음처럼 새로 띄운다)."""
    try:
        import mouse
        listener = mouse._listener
    except Exception:
        return False
    with _mouse_lock:
        with listener.lock:
            if not getattr(listener, "listening", False) or listener.handlers:
                return False
            if not _end_listen_thread(getattr(listener, "listening_thread", None)):
                return False
            _stop_processing_thread(listener)
            listener.listening = False
    return True


def _stop_processing_thread(listener):
    """처리 스레드도 끝낸다 - 남겨 두면 다시 걸 때 처리 스레드가 둘이 되어 녹화 이벤트 순서가 섞일 수 있다."""
    thread = getattr(listener, "processing_thread", None)
    if thread is None or not thread.is_alive():
        return
    original = listener.pre_process_event

    def pre_process(event, _original=original):
        if event is _MOUSE_STOP:
            raise SystemExit         # 그 스레드만 조용히 끝난다
        return _original(event)
    listener.pre_process_event = pre_process
    listener.queue.put(_MOUSE_STOP)
    thread.join(1.0)
    try:
        del listener.pre_process_event      # 클래스의 원래 메서드로 돌아간다
    except AttributeError:
        listener.pre_process_event = original
