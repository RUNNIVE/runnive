# SPDX-FileCopyrightText: 2026 ORNel
# SPDX-License-Identifier: GPL-3.0-only
"""🟦 숨은 Ornel의 알림 영역(트레이) 아이콘(4차 점검 B7).

AI 앱이 부르면 Ornel은 본 창 없이 켜진다(main_app.py). 그동안 작업 표시줄에도 아무것도 없어, 사용자는 Ornel이 켜져
있는 줄도 모르고 '왜 F10이 먹지?'·'왜 이 프로그램이 돌지?'를 묻게 된다. 숨어 있는 동안만 알림 영역에 아이콘을 두고,
누르면 본 창을 연다(오른쪽 단추: 열기 / 끝내기). 창이 보이면 아이콘은 내린다.

💻 PC 화면 알림(🔔 알림 액션, 2026-11-22)도 여기서 띄운다 - balloon()은 알림 영역 아이콘의 풍선 알림이고,
Windows 10·11은 이것을 보통 알림(오른쪽 아래 카드, 알림 센터)으로 보여 준다. 새 패키지 없이 되고 포커스를 뺏지 않는다.

pywin32 없이 ctypes만 쓴다(window_utils와 같은 관례). 아이콘과 메뉴는 자기 스레드의 숨은 창이 받는다.
탐색기가 다시 켜지면(TaskbarCreated) 아이콘을 다시 올린다.
"""
from __future__ import annotations

import ctypes
import sys
import threading
from ctypes import wintypes
from typing import Callable, Optional

from .native_text import tr

WM_APP_TRAY = 0x8000 + 41
WM_CLOSE, WM_DESTROY, WM_COMMAND = 0x0010, 0x0002, 0x0111
WM_LBUTTONUP, WM_RBUTTONUP, WM_LBUTTONDBLCLK = 0x0202, 0x0205, 0x0203
NIM_ADD, NIM_MODIFY, NIM_DELETE = 0, 1, 2
NIF_MESSAGE, NIF_ICON, NIF_TIP, NIF_INFO = 1, 2, 4, 0x10
NIIF_INFO, NIIF_NOSOUND = 0x1, 0x10
NIN_BALLOONUSERCLICK = 0x0400 + 5
MENU_OPEN, MENU_QUIT = 1001, 1002
TPM_RIGHTBUTTON, TPM_RETURNCMD = 0x0002, 0x0100

LRESULT = ctypes.c_ssize_t
WNDPROC = ctypes.WINFUNCTYPE(LRESULT, wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM)


class _WNDCLASSW(ctypes.Structure):
    _fields_ = [("style", wintypes.UINT), ("lpfnWndProc", ctypes.c_void_p), ("cbClsExtra", ctypes.c_int),
                ("cbWndExtra", ctypes.c_int), ("hInstance", wintypes.HINSTANCE), ("hIcon", wintypes.HICON),
                ("hCursor", wintypes.HANDLE), ("hbrBackground", wintypes.HBRUSH),
                ("lpszMenuName", wintypes.LPCWSTR), ("lpszClassName", wintypes.LPCWSTR)]


class _NOTIFYICONDATAW(ctypes.Structure):
    _fields_ = [("cbSize", wintypes.DWORD), ("hWnd", wintypes.HWND), ("uID", wintypes.UINT),
                ("uFlags", wintypes.UINT), ("uCallbackMessage", wintypes.UINT), ("hIcon", wintypes.HICON),
                ("szTip", wintypes.WCHAR * 128), ("dwState", wintypes.DWORD), ("dwStateMask", wintypes.DWORD),
                ("szInfo", wintypes.WCHAR * 256), ("uVersion", wintypes.UINT), ("szInfoTitle", wintypes.WCHAR * 64),
                ("dwInfoFlags", wintypes.DWORD), ("guidItem", ctypes.c_byte * 16), ("hBalloonIcon", wintypes.HICON)]


try:
    _user32 = ctypes.WinDLL("user32", use_last_error=True)
    _shell32 = ctypes.WinDLL("shell32", use_last_error=True)
    _kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    _user32.CreateWindowExW.restype = wintypes.HWND
    _user32.CreateWindowExW.argtypes = [wintypes.DWORD, wintypes.LPCWSTR, wintypes.LPCWSTR, wintypes.DWORD,
                                        ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int,
                                        wintypes.HWND, wintypes.HMENU, wintypes.HINSTANCE, wintypes.LPVOID]
    _user32.DefWindowProcW.restype = LRESULT
    _user32.DefWindowProcW.argtypes = [wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM]
    _user32.PostMessageW.argtypes = [wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM]
    _user32.TrackPopupMenu.argtypes = [wintypes.HMENU, wintypes.UINT, ctypes.c_int, ctypes.c_int, ctypes.c_int,
                                       wintypes.HWND, wintypes.LPVOID]
    _user32.LoadIconW.restype = wintypes.HICON
    _user32.LoadIconW.argtypes = [wintypes.HINSTANCE, wintypes.LPVOID]
    _user32.RegisterWindowMessageW.restype = wintypes.UINT
    _shell32.ExtractIconW.restype = wintypes.HICON
    _shell32.ExtractIconW.argtypes = [wintypes.HINSTANCE, wintypes.LPCWSTR, wintypes.UINT]
    _shell32.Shell_NotifyIconW.argtypes = [wintypes.DWORD, ctypes.POINTER(_NOTIFYICONDATAW)]
    _kernel32.GetModuleHandleW.restype = wintypes.HMODULE
except Exception:          # 윈도가 아닌 곳(시험 도구 등)
    _user32 = None


class TrayIcon:
    """show()로 올리고 hide()로 내린다. 둘 다 몇 번 불러도 같다."""

    _counter = 0

    def __init__(self, *, on_open: Callable[[], None], on_quit: Optional[Callable[[], None]],
                 tooltip: str = "RUNNIVE - 백그라운드에서 켜져 있습니다"):
        self.on_open = on_open
        self.on_quit = on_quit
        self.tooltip = tooltip[:127]
        self._thread: Optional[threading.Thread] = None
        self._hwnd = None
        self._ready = threading.Event()
        self._wndproc = None
        self._taskbar_created = 0
        self._show_lock = threading.Lock()     # 알림(balloon)은 실행 스레드에서 와서 show()가 겹칠 수 있다

    @property
    def visible(self) -> bool:
        return bool(self._hwnd and self._thread and self._thread.is_alive())

    def show(self, timeout: float = 3.0) -> bool:
        if _user32 is None:
            return False
        with self._show_lock:
            if self.visible:
                return True
            self._ready.clear()
            self._thread = threading.Thread(target=self._run, daemon=True, name="ornel-tray")
            self._thread.start()
            self._ready.wait(timeout)
            return self.visible

    def hide(self):
        hwnd = self._hwnd
        if hwnd and _user32 is not None:
            _user32.PostMessageW(hwnd, WM_CLOSE, 0, 0)
        if self._thread is not None and self._thread is not threading.current_thread():
            self._thread.join(2.0)

    def balloon(self, title: str, text: str) -> bool:
        """오른쪽 아래에 Windows 알림을 띄운다(아이콘이 없으면 먼저 올린다). 소리는 내지 않는다 -
        소리는 🔔 알림 액션의 '소리 내기'가 따로 정한다. 알림을 누르면 on_open(본 창 열기).
        Windows의 '방해 금지'·알림 끄기 중이면 화면에는 안 뜨고 알림 센터에만 남을 수 있다(Windows가 정한다)."""
        if _user32 is None or not self.show():
            return False
        data = self._data()
        data.uFlags = NIF_INFO
        data.szInfoTitle = (str(title or "RUNNIVE").strip() or "RUNNIVE")[:63]
        data.szInfo = (str(text or "").strip() or " ")[:255]
        data.dwInfoFlags = NIIF_INFO | NIIF_NOSOUND
        try:
            return bool(_shell32.Shell_NotifyIconW(NIM_MODIFY, ctypes.byref(data)))
        except Exception:
            return False

    # ---------------------------------------------------------------- 창·아이콘
    def _icon(self):
        try:
            icon = _shell32.ExtractIconW(_kernel32.GetModuleHandleW(None), sys.executable, 0)
            if icon and int(icon) > 1:
                return icon
        except Exception:
            pass
        return _user32.LoadIconW(None, ctypes.c_void_p(32512))       # IDI_APPLICATION

    def _data(self):
        data = _NOTIFYICONDATAW()
        data.cbSize = ctypes.sizeof(_NOTIFYICONDATAW)
        data.hWnd = self._hwnd
        data.uID = 1
        data.uFlags = NIF_MESSAGE | NIF_ICON | NIF_TIP
        data.uCallbackMessage = WM_APP_TRAY
        data.hIcon = self._icon()
        data.szTip = tr(self.tooltip)[:127]          # 🌐 화면 언어로(backend/native_text.py)
        return data

    def _add(self):
        return bool(_shell32.Shell_NotifyIconW(NIM_ADD, ctypes.byref(self._data())))

    def _run(self):
        try:
            hinst = _kernel32.GetModuleHandleW(None)
            TrayIcon._counter += 1
            cls_name = f"OrnelTray{TrayIcon._counter}"
            self._wndproc = WNDPROC(self._proc)
            wc = _WNDCLASSW()
            wc.lpfnWndProc = ctypes.cast(self._wndproc, ctypes.c_void_p)
            wc.hInstance = hinst
            wc.lpszClassName = cls_name
            if not _user32.RegisterClassW(ctypes.byref(wc)):
                return
            # 메시지 전용 창이 아니라 숨은 보통 창 - TaskbarCreated 방송을 받으려면 그래야 한다.
            hwnd = _user32.CreateWindowExW(0, cls_name, "Ornel tray", 0, 0, 0, 0, 0, None, None, hinst, None)
            if not hwnd:
                return
            self._hwnd = hwnd
            self._taskbar_created = _user32.RegisterWindowMessageW("TaskbarCreated")
            if not self._add():
                _user32.DestroyWindow(hwnd)
                self._hwnd = None
                return
        except Exception:
            self._hwnd = None
            return
        finally:
            self._ready.set()
        msg = wintypes.MSG()
        while _user32.GetMessageW(ctypes.byref(msg), None, 0, 0) > 0:
            _user32.TranslateMessage(ctypes.byref(msg))
            _user32.DispatchMessageW(ctypes.byref(msg))
        self._hwnd = None

    def _menu(self, hwnd):
        menu = _user32.CreatePopupMenu()
        _user32.AppendMenuW(menu, 0, MENU_OPEN, tr("RUNNIVE 열기"))
        if self.on_quit is not None:
            _user32.AppendMenuW(menu, 0, MENU_QUIT, tr("RUNNIVE 끝내기"))
        point = wintypes.POINT()
        _user32.GetCursorPos(ctypes.byref(point))
        _user32.SetForegroundWindow(hwnd)              # 이게 없으면 메뉴 밖을 눌러도 메뉴가 안 닫힌다(공식 문서)
        choice = _user32.TrackPopupMenu(menu, TPM_RIGHTBUTTON | TPM_RETURNCMD, point.x, point.y, 0, hwnd, None)
        _user32.DestroyMenu(menu)
        return choice

    def _call(self, fn):
        threading.Thread(target=lambda: _safe(fn), daemon=True).start()

    def _proc(self, hwnd, msg, wparam, lparam):
        if msg == WM_APP_TRAY:
            if lparam in (WM_LBUTTONUP, WM_LBUTTONDBLCLK, NIN_BALLOONUSERCLICK):
                self._call(self.on_open)
            elif lparam == WM_RBUTTONUP:
                choice = self._menu(hwnd)
                if choice == MENU_OPEN:
                    self._call(self.on_open)
                elif choice == MENU_QUIT and self.on_quit is not None:
                    self._call(self.on_quit)
            return 0
        if self._taskbar_created and msg == self._taskbar_created:
            self._add()                                   # 탐색기가 다시 켜졌다 - 아이콘을 다시 올린다
            return 0
        if msg == WM_CLOSE:
            try:
                data = _NOTIFYICONDATAW()
                data.cbSize = ctypes.sizeof(_NOTIFYICONDATAW)
                data.hWnd = hwnd
                data.uID = 1
                _shell32.Shell_NotifyIconW(NIM_DELETE, ctypes.byref(data))
            except Exception:
                pass
            _user32.DestroyWindow(hwnd)
            return 0
        if msg == WM_DESTROY:
            _user32.PostQuitMessage(0)
            return 0
        return _user32.DefWindowProcW(hwnd, msg, wparam, lparam)


def _safe(fn):
    try:
        fn()
    except Exception as exc:
        print(f"[Ornel] 트레이 메뉴 처리 실패: {exc}")
