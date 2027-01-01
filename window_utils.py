# SPDX-FileCopyrightText: 2026 ORNel
# SPDX-License-Identifier: GPL-3.0-only
"""Win32 창 탐색/기하 유틸 (창 바인딩 + 상대 좌표 기능의 기반).

이 저장소의 관례대로 pywin32/psutil 없이 ctypes.windll만 쓴다 (macro_core.py:80대의
GetWindowLongW 설정과 같은 방식). 64비트에서 HWND/HANDLE이 32비트로 잘리는 사고를 막기 위해
모든 함수의 argtypes/restype을 모듈 로드 시점에 명시한다.

핵심 규칙: **HWND를 절대 오래 들고 있지 않는다.** 대상 프로그램이 재시작되면 HWND는 무효가
되므로, 실행 시점마다 resolve_window()로 새로 찾는 것이 이 모듈의 사용 계약이다
(macro_core의 _bind_cycle_window가 사이클 실행마다 새로 부른다).

DPI: 이 모듈이 돌려주는 좌표는 "호출한 프로세스의 DPI 인식 상태" 기준이다. 본 앱은
**main_app.py 최상단에서 모니터별 인식(PER_MONITOR_AWARE_V2)으로 잡는다** - pyautogui(import
시)와 pywebview(winforms 초기화 시)가 각자 SetProcessDPIAware()로 시스템 인식(레벨 1)을
걸려고 하는데, 먼저 잡은 쪽이 이기므로 그보다 앞서 설정하는 것이다. 덕분에 여기의 rect,
F8 캡처 좌표(pyautogui.position), 실행 클릭 좌표(pyautogui.click)가 전부 같은 물리 픽셀
공간이라 변환이 필요 없다.

125% 배율 단일 화면 실측: 상대 (150,100) 저장 -> 재생 클릭이 대상 창 클라이언트 (150,100)에
정확히 도달. 단일 모니터에서는 레벨 1과 2의 결과가 동일하므로(창 크기·화면 크기 A/B 일치
확인) 이 설정은 배율이 다른 모니터가 둘 이상일 때만 차이를 만든다.
"""
import ctypes
from ctypes import wintypes
import os
import re
import uuid

user32 = ctypes.windll.user32
kernel32 = ctypes.windll.kernel32

_WNDENUMPROC = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)

user32.EnumWindows.argtypes = [_WNDENUMPROC, wintypes.LPARAM]
user32.EnumWindows.restype = wintypes.BOOL
user32.IsWindowVisible.argtypes = [wintypes.HWND]
user32.IsWindowVisible.restype = wintypes.BOOL
user32.GetWindowTextLengthW.argtypes = [wintypes.HWND]
user32.GetWindowTextLengthW.restype = ctypes.c_int
user32.GetWindowTextW.argtypes = [wintypes.HWND, wintypes.LPWSTR, ctypes.c_int]
user32.GetWindowTextW.restype = ctypes.c_int
user32.GetWindowThreadProcessId.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.DWORD)]
user32.GetWindowThreadProcessId.restype = wintypes.DWORD
user32.GetClientRect.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.RECT)]
user32.GetClientRect.restype = wintypes.BOOL
user32.ClientToScreen.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.POINT)]
user32.ClientToScreen.restype = wintypes.BOOL
user32.SetWindowPos.argtypes = [wintypes.HWND, wintypes.HWND, ctypes.c_int, ctypes.c_int,
                                ctypes.c_int, ctypes.c_int, wintypes.UINT]
user32.SetWindowPos.restype = wintypes.BOOL
user32.WindowFromPoint.argtypes = [wintypes.POINT]
user32.WindowFromPoint.restype = wintypes.HWND
user32.GetAncestor.argtypes = [wintypes.HWND, wintypes.UINT]
user32.GetAncestor.restype = wintypes.HWND
user32.IsIconic.argtypes = [wintypes.HWND]
user32.IsIconic.restype = wintypes.BOOL
user32.ShowWindow.argtypes = [wintypes.HWND, ctypes.c_int]
user32.ShowWindow.restype = wintypes.BOOL
user32.IsWindow.argtypes = [wintypes.HWND]
user32.IsWindow.restype = wintypes.BOOL
# 창 닫기(WM_CLOSE)와 "지금 맨 앞 창" 용. restype을 안 적으면 64비트에서 HWND가 int로
# 잘려 엉뚱한 창을 가리킨다 - 이 모듈이 모든 함수의 시그니처를 명시하는 이유다.
user32.GetForegroundWindow.argtypes = []
user32.GetForegroundWindow.restype = wintypes.HWND
# 대상 탐색기(Target Inspector)용: 포인터 아래에 무엇이 있는지 알려면 클래스 이름과
# 창 사각형이 필요하다. GetWindowRect는 테두리를 포함한 창 전체(하이라이트를 그릴 때 쓴다).
user32.GetClassNameW.argtypes = [wintypes.HWND, wintypes.LPWSTR, ctypes.c_int]
user32.GetClassNameW.restype = ctypes.c_int
user32.GetWindowRect.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.RECT)]
user32.GetWindowRect.restype = wintypes.BOOL

kernel32.OpenProcess.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.DWORD]
kernel32.OpenProcess.restype = wintypes.HANDLE
kernel32.CloseHandle.argtypes = [wintypes.HANDLE]
kernel32.CloseHandle.restype = wintypes.BOOL
kernel32.QueryFullProcessImageNameW.argtypes = [wintypes.HANDLE, wintypes.DWORD,
                                                wintypes.LPWSTR, ctypes.POINTER(wintypes.DWORD)]
kernel32.QueryFullProcessImageNameW.restype = wintypes.BOOL

# --- 배경 입력(비활성 창) 메시지 전송용 (기능 #2) ---
user32.PostMessageW.argtypes = [wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM]
user32.PostMessageW.restype = wintypes.BOOL
user32.ScreenToClient.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.POINT)]
user32.ScreenToClient.restype = wintypes.BOOL
user32.RealChildWindowFromPoint.argtypes = [wintypes.HWND, wintypes.POINT]
user32.RealChildWindowFromPoint.restype = wintypes.HWND
user32.VkKeyScanW.argtypes = [wintypes.WCHAR]
user32.VkKeyScanW.restype = wintypes.SHORT

PROCESS_QUERY_LIMITED_INFORMATION = 0x1000
SWP_NOZORDER = 0x0004
SWP_NOACTIVATE = 0x0010
SW_RESTORE = 9
SW_MINIMIZE = 6
SW_MAXIMIZE = 3
GA_ROOT = 2
GA_ROOTOWNER = 3


def _window_title(hwnd):
    length = user32.GetWindowTextLengthW(hwnd)
    if length <= 0:
        return ""
    buf = ctypes.create_unicode_buffer(length + 1)
    user32.GetWindowTextW(hwnd, buf, length + 1)
    return buf.value


def _window_pid(hwnd):
    pid = wintypes.DWORD(0)
    user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
    return pid.value


def _process_name(pid):
    """pid의 실행파일 basename (예: "notepad.exe"), 실패 시 "". 권한이 낮은 우리 프로세스가
    관리자 권한 프로세스를 열 수 없는 경우가 있어(OpenProcess 실패) 빈 문자열 폴백이 필수다 -
    그런 창도 제목으로는 여전히 바인딩할 수 있어야 한다."""
    handle = kernel32.OpenProcess(PROCESS_QUERY_LIMITED_INFORMATION, False, pid)
    if not handle:
        return ""
    try:
        size = wintypes.DWORD(1024)
        buf = ctypes.create_unicode_buffer(size.value)
        if kernel32.QueryFullProcessImageNameW(handle, 0, buf, ctypes.byref(size)):
            return os.path.basename(buf.value)
        return ""
    finally:
        kernel32.CloseHandle(handle)


# 창 제목 후보를 가르는 '|'. **양옆에 띄어쓰기가 없을 때만** 가른다 - 웹 페이지 제목의 "GitHub | Home"처럼
# 띄어 쓴 '|'는 제목의 일부라 글자 그대로 본다(갈라 버리면 " Home"만 맞는 엉뚱한 창도 잡힌다).
_TITLE_ALT_SPLIT = re.compile(r"(?<!\s)\|(?!\s)")


def title_needles(title_substring):
    """창 제목 후보들(소문자). `메모장|Notepad`처럼 띄어쓰기 없이 '|'로 이으면 **어느 하나만 맞아도** 그 창이다 -
    같은 프로그램이 한국어 Windows에선 '메모장', 영어 Windows에선 'Notepad'라서, 하나만 적은 매크로는
    다른 언어 PC에서 '창을 찾을 수 없습니다'로 멈췄다. 원래 글자 그대로도 후보로 남긴다."""
    full = (title_substring or "").lower()
    parts = [part.strip() for part in _TITLE_ALT_SPLIT.split(full)]
    parts = [part for part in parts if part]
    if len(parts) < 2:
        return [full]
    return list(dict.fromkeys([full] + parts))


def find_windows(title_substring, process_name=None, exclude_pid=None):
    """title_substring을 (대소문자 무시) 부분 포함하는 모든 '보이는 + 제목 있는' 최상위 창.
    `메모장|Notepad`처럼 후보를 이으면 어느 하나만 포함해도 된다(title_needles).
    process_name(예: "chrome.exe")을 주면 실행파일 이름까지 일치해야 한다.
    반환: [{"hwnd": int, "title": str, "process_name": str, "pid": int}, ...]

    매 호출마다 전체 열거한다 - HWND 캐싱은 이 모듈의 계약 위반이다 (모듈 docstring 참고)."""
    needles = title_needles(title_substring)
    want_proc = (process_name or "").lower()
    results = []

    @_WNDENUMPROC
    def _enum(hwnd, _lparam):
        if not user32.IsWindowVisible(hwnd):
            return True
        title = _window_title(hwnd)
        if not title:
            return True
        lowered = title.lower()
        if not any(needle in lowered for needle in needles):
            return True
        pid = _window_pid(hwnd)
        if exclude_pid is not None and pid == exclude_pid:
            return True
        proc = _process_name(pid)
        if want_proc and proc.lower() != want_proc:
            return True
        results.append({"hwnd": int(hwnd) if hwnd else 0, "title": title,
                        "process_name": proc, "pid": pid})
        return True

    user32.EnumWindows(_enum, 0)
    return results


def find_shown_windows(title_substring, process_name=None, exclude_pid=None):
    """find_windows에서 **Windows가 숨겨 둔 창**을 뺀 것. '창 표시 대기'가 쓴다 - 닫은 설정 앱처럼 쉬고 있는 창은
    '보이는 창'으로 나오지만 화면에는 없어서, 기다리지 않고 바로 지나갔다."""
    return [w for w in find_windows(title_substring, process_name, exclude_pid) if not hidden_by_windows(w["hwnd"])]


def hidden_by_windows(hwnd):
    """**지금 데스크톱의 창인데도** Windows가 가려 둔(cloaked) 창인가. 다른 가상 데스크톱의 창도 cloaked라 그것은 아니라고 답한다.
    확인하지 못하면 False - 숨겨졌다고 믿지 않는다."""
    value = ctypes.c_int(0)
    try:
        if ctypes.windll.dwmapi.DwmGetWindowAttribute(wintypes.HWND(hwnd), _DWMWA_CLOAKED, ctypes.byref(value),
                                                      ctypes.sizeof(value)) != 0 or not value.value:
            return False
        return _on_current_desktop(hwnd) is True
    except Exception:
        return False


def _on_current_desktop(hwnd):
    """이 창이 지금 보고 있는 가상 데스크톱의 창인가(IVirtualDesktopManager). 모르면 None."""
    ole32 = ctypes.windll.ole32

    def guid(text):
        return (ctypes.c_byte * 16).from_buffer_copy(uuid.UUID(text).bytes_le)

    entered = ole32.CoInitializeEx(None, 0) >= 0       # 이미 다른 방식으로 켠 스레드면 음수 - 그대로 쓰고 끄지 않는다
    try:
        manager = ctypes.c_void_p()
        if ole32.CoCreateInstance(ctypes.byref(guid("aa509086-5ca9-4c25-8f95-589d3c07b48a")), None, 1,
                                  ctypes.byref(guid("a5cd92ff-29be-454c-8d04-d82879fb3f1b")), ctypes.byref(manager)) != 0:
            return None
        table = ctypes.cast(ctypes.cast(manager, ctypes.POINTER(ctypes.c_void_p))[0], ctypes.POINTER(ctypes.c_void_p))
        try:
            answer = wintypes.BOOL()
            ask = ctypes.WINFUNCTYPE(ctypes.c_long, ctypes.c_void_p, wintypes.HWND, ctypes.POINTER(wintypes.BOOL))(table[3])
            return bool(answer.value) if ask(manager, hwnd, ctypes.byref(answer)) == 0 else None
        finally:
            ctypes.WINFUNCTYPE(ctypes.c_ulong, ctypes.c_void_p)(table[2])(manager)
    finally:
        if entered:
            ole32.CoUninitialize()


_SIMILAR_SPLIT = re.compile(r"[\s\-–—_.|:()\[\]]+")
_SIMILAR_SKIP = {"excel", "word", "microsoft", "chrome", "edge", "notepad", "windows"}


def similar_window_titles(title_substring, process_name=None, limit=3):
    """'창 안에서' 창을 못 찾았을 때 보여 줄 **지금 열린 비슷한 창** 제목들(최대 limit개). 적은 제목의 낱말
    (두 글자 이상, 프로그램 이름처럼 흔한 말은 빼고)이 들어 있는 창, 없으면 같은 프로그램의 창. 맞는 창은 넣지 않는다.
    예: '주간보고서 - Excel'을 못 찾았는데 '주간보고서.xlsx - Excel'이 열려 있으면 그것을 알려 준다(13차 시험)."""
    exact = {w["hwnd"] for w in find_windows(title_substring, process_name)} if (title_substring or "").strip() else set()
    words = [w for w in _SIMILAR_SPLIT.split((title_substring or "").lower()) if len(w) >= 2 and w not in _SIMILAR_SKIP]
    seen, out = set(), []

    def add(found):
        for w in found:
            if w["hwnd"] in exact or w["title"] in seen:
                continue
            seen.add(w["title"])
            out.append(w["title"])
            if len(out) >= limit:
                return True
        return False

    for word in words:
        if add(find_windows(word)):
            return out
    if process_name and not out:
        add([w for w in _all_titled_windows() if w["process_name"].lower() == process_name.lower()])
    return out[:limit]


def _all_titled_windows():
    found = []

    @_WNDENUMPROC
    def _enum(hwnd, _lparam):
        if user32.IsWindowVisible(hwnd):
            title = _window_title(hwnd)
            if title:
                found.append({"hwnd": int(hwnd) if hwnd else 0, "title": title,
                              "process_name": _process_name(_window_pid(hwnd))})
        return True
    user32.EnumWindows(_enum, 0)
    return found


def resolve_window(title_substring, process_name=None):
    """첫 번째 일치 창 또는 None. 실행 시점의 모든 호출부가 쓰는 유일한 진입점 -
    빈 title_substring은 '아무 창이나'가 되어 위험하므로 None을 돌려준다."""
    if not (title_substring or "").strip():
        return None
    found = find_windows(title_substring, process_name)
    return found[0] if found else None


def window_class(hwnd):
    """창/컨트롤의 클래스 이름(예: "Button", "Edit", "#32770"). 실패하면 ""."""
    if not hwnd:
        return ""
    buf = ctypes.create_unicode_buffer(256)
    if user32.GetClassNameW(hwnd, buf, 256):
        return buf.value
    return ""


def control_from_point(x, y):
    """화면 좌표 아래의 **자식 컨트롤** 정보. 없으면 None.

    window_from_point는 일부러 최상위 창까지 올라간다(클릭-선택 플로우가 프로그램 창을
    골라야 하기 때문). 여기서는 반대로 **그 자리에 실제로 뭐가 있는지**를 보려는 것이라
    올라가지 않고 그 hwnd를 그대로 쓴다.

    반환: {"hwnd", "class_name", "text", "bounds"(화면 좌표 l,t,r,b)} 또는 None"""
    pt = wintypes.POINT(int(x), int(y))
    hwnd = user32.WindowFromPoint(pt)
    if not hwnd:
        return None
    rect = wintypes.RECT()
    bounds = None
    if user32.GetWindowRect(hwnd, ctypes.byref(rect)):
        bounds = (rect.left, rect.top, rect.right, rect.bottom)
    return {
        "hwnd": int(hwnd),
        "class_name": window_class(hwnd),
        "text": _window_title(hwnd),
        "bounds": bounds,
    }


def foreground_window():
    """지금 맨 앞에 있는 창의 hwnd. 없으면 None."""
    hwnd = user32.GetForegroundWindow()
    return hwnd or None


def foreground_window_rect():
    """맨 앞 창의 사각형(화면 좌표 left, top, right, bottom, 창 전체). 없거나 최소화면 None."""
    hwnd = foreground_window()
    if not hwnd or user32.IsIconic(hwnd):
        return None
    rect = wintypes.RECT()
    if not user32.GetWindowRect(hwnd, ctypes.byref(rect)) or rect.right <= rect.left or rect.bottom <= rect.top:
        return None
    return (rect.left, rect.top, rect.right, rect.bottom)


def own_process_is_foreground():
    """맨 앞 창이 이 프로세스(Ornel 본 창·떠 있는 창)의 것이면 True."""
    hwnd = foreground_window()
    return bool(hwnd) and _window_pid(hwnd) == os.getpid()


# ── 화면 배율(3차 점검 F6) ─────────────────────────────────────────────────
_shcore = None
_MONITOR_DEFAULTTOPRIMARY = 1
_MONITOR_DEFAULTTONEAREST = 2


def scale_percent_at(x, y, *, primary=False):
    """그 점(primary면 주 모니터)이 있는 모니터의 배율(%) - 100·125·150…, 모르면 None."""
    global _shcore
    try:
        if _shcore is None:
            _shcore = ctypes.WinDLL("shcore")
        monitor_user32 = ctypes.WinDLL("user32")
        monitor_user32.MonitorFromPoint.argtypes = [wintypes.POINT, wintypes.DWORD]
        monitor_user32.MonitorFromPoint.restype = wintypes.HANDLE
        handle = monitor_user32.MonitorFromPoint(
            wintypes.POINT(int(x), int(y)), _MONITOR_DEFAULTTOPRIMARY if primary else _MONITOR_DEFAULTTONEAREST)
        dpi_x, dpi_y = ctypes.c_uint(), ctypes.c_uint()
        if not handle or _shcore.GetDpiForMonitor(handle, 0, ctypes.byref(dpi_x), ctypes.byref(dpi_y)) != 0:
            return None
        return int(round(dpi_x.value / 96 * 100)) or None
    except Exception:
        return None


def virtual_screen_origin():
    """모든 모니터를 담은 사진(ImageGrab all_screens)의 왼쪽 위가 화면 좌표로 어디인가."""
    try:
        return int(user32.GetSystemMetrics(76)), int(user32.GetSystemMetrics(77))
    except Exception:
        return 0, 0


class _MONITORINFO(ctypes.Structure):
    _fields_ = [("cbSize", wintypes.DWORD), ("rcMonitor", wintypes.RECT),
                ("rcWork", wintypes.RECT), ("dwFlags", wintypes.DWORD)]


def monitor_rect_at_cursor():
    """마우스가 있는 모니터 한 대의 사각형(화면 좌표 left, top, right, bottom). 모르면 None."""
    try:
        monitor_user32 = ctypes.WinDLL("user32")
        monitor_user32.MonitorFromPoint.argtypes = [wintypes.POINT, wintypes.DWORD]
        monitor_user32.MonitorFromPoint.restype = wintypes.HANDLE
        monitor_user32.GetMonitorInfoW.argtypes = [wintypes.HANDLE, ctypes.POINTER(_MONITORINFO)]
        monitor_user32.GetMonitorInfoW.restype = wintypes.BOOL
        point = wintypes.POINT()
        if not monitor_user32.GetCursorPos(ctypes.byref(point)):
            return None
        handle = monitor_user32.MonitorFromPoint(point, _MONITOR_DEFAULTTONEAREST)
        info = _MONITORINFO()
        info.cbSize = ctypes.sizeof(_MONITORINFO)
        if not handle or not monitor_user32.GetMonitorInfoW(handle, ctypes.byref(info)):
            return None
        r = info.rcMonitor
        return (r.left, r.top, r.right, r.bottom)
    except Exception:
        return None


def window_rects_of_processes(names):
    """그 프로그램들(실행 파일 이름)의 보이는 창 사각형 - 창 전체, 화면 좌표. 알림 사진에서 가릴 곳(4차 점검 A7)."""
    wanted = {str(n).strip().lower() for n in (names or []) if str(n).strip()}
    if not wanted:
        return []
    rects = []

    @_WNDENUMPROC
    def _enum(hwnd, _lparam):
        if not user32.IsWindowVisible(hwnd) or user32.IsIconic(hwnd):
            return True
        if _process_name(_window_pid(hwnd)).lower() not in wanted:
            return True
        rect = wintypes.RECT()
        if user32.GetWindowRect(hwnd, ctypes.byref(rect)) and rect.right > rect.left and rect.bottom > rect.top:
            rects.append((rect.left, rect.top, rect.right, rect.bottom))
        return True

    user32.EnumWindows(_enum, 0)
    return rects


_WS_CAPTION = 0x00C00000
_WS_EX_TRANSPARENT = 0x00000020
_WS_EX_TOOLWINDOW = 0x00000080
_WS_EX_LAYERED = 0x00080000
_DWMWA_CLOAKED = 14
COVER_INSET = 10            # 창 사각형에는 안 보이는 테두리·그림자가 있다 - 덮었다고 믿는 칸은 안쪽으로 줄인다


def _is_cloaked(hwnd):
    try:
        value = ctypes.c_int(0)
        ctypes.windll.dwmapi.DwmGetWindowAttribute(wintypes.HWND(hwnd), _DWMWA_CLOAKED, ctypes.byref(value),
                                                   ctypes.sizeof(value))
        return bool(value.value)
    except Exception:
        return True         # 모르면 '안 보이는 창'으로 친다 - 덮었다고 믿지 않는다


def window_stack(names):
    """맨 아래 창부터 위로 [(left, top, right, bottom, 가릴 프로그램인가)].

    가릴 창 위에 **확실히 불투명한 보통 창**이 있어야 그 칸을 덮였다고 본다. 반투명·클릭 통과·도구 창, 제목 표시줄
    없는 창, 숨겨진(cloaked) 창은 뒤가 비칠 수 있어 목록에 넣지 않는다. 가릴 창은 그런 것을 따지지 않고 다 넣는다."""
    wanted = {str(n).strip().lower() for n in (names or []) if str(n).strip()}
    stack = []

    @_WNDENUMPROC
    def _enum(hwnd, _lparam):
        if not user32.IsWindowVisible(hwnd) or user32.IsIconic(hwnd):
            return True
        rect = wintypes.RECT()
        if not user32.GetWindowRect(hwnd, ctypes.byref(rect)) or rect.right <= rect.left or rect.bottom <= rect.top:
            return True
        box = (rect.left, rect.top, rect.right, rect.bottom)
        if _process_name(_window_pid(hwnd)).lower() in wanted:
            stack.append(box + (True,))
            return True
        style = user32.GetWindowLongW(hwnd, -16)
        ex_style = user32.GetWindowLongW(hwnd, -20)
        if (style & _WS_CAPTION) == _WS_CAPTION and not ex_style & (_WS_EX_LAYERED | _WS_EX_TRANSPARENT | _WS_EX_TOOLWINDOW) \
                and not _is_cloaked(hwnd):
            stack.append(box + (False,))
        return True

    user32.EnumWindows(_enum, 0)        # 맨 위 창부터 돈다
    stack.reverse()
    return stack


def program_popups_over(hwnd):
    """hwnd와 같은 프로그램이 따로 띄운 보이는 창(대화 상자·팝업) 중 hwnd와 겹치는 것의 사각형 목록.
    창 자체만 찍으면(PrintWindow) 이런 창이 빠진다 - 판단할 대화 상자가 사진에 없게 된다."""
    pid, box = _window_pid(hwnd), window_rect(hwnd)
    found = []
    if not pid or not box:
        return found

    @_WNDENUMPROC
    def _enum(other, _lparam):
        if other == hwnd or not user32.IsWindowVisible(other) or user32.IsIconic(other) or _is_cloaked(other):
            return True
        if _window_pid(other) != pid:
            return True
        rect = wintypes.RECT()
        if not user32.GetWindowRect(other, ctypes.byref(rect)) or rect.right <= rect.left or rect.bottom <= rect.top:
            return True
        if rect.left < box[2] and rect.right > box[0] and rect.top < box[3] and rect.bottom > box[1]:
            found.append((rect.left, rect.top, rect.right, rect.bottom))
        return True

    user32.EnumWindows(_enum, 0)
    return found


def process_name_of_window(hwnd):
    return _process_name(_window_pid(hwnd)) or ""


def grab_window_image(hwnd):
    """창 **자체의** 그림(PIL RGB). 위를 덮은 다른 창은 찍히지 않는다 - 판단 사진에 볼 필요 없는 창이 섞여 AI 회사로
    나가지 않게. 못 찍거나 온통 한 색이면(찍히지 않는 창) None."""
    from PIL import Image
    box = window_rect(hwnd)
    if not box:
        return None
    width, height = box[2] - box[0], box[3] - box[1]
    gdi = ctypes.WinDLL("gdi32")
    user = ctypes.WinDLL("user32")
    handle = ctypes.c_void_p
    user.GetWindowDC.argtypes, user.GetWindowDC.restype = [wintypes.HWND], handle
    user.ReleaseDC.argtypes = [wintypes.HWND, handle]
    user.PrintWindow.argtypes = [wintypes.HWND, handle, wintypes.UINT]
    gdi.CreateCompatibleDC.argtypes, gdi.CreateCompatibleDC.restype = [handle], handle
    gdi.CreateCompatibleBitmap.argtypes, gdi.CreateCompatibleBitmap.restype = [handle, ctypes.c_int, ctypes.c_int], handle
    gdi.SelectObject.argtypes, gdi.SelectObject.restype = [handle, handle], handle
    gdi.GetDIBits.argtypes = [handle, handle, wintypes.UINT, wintypes.UINT, ctypes.c_void_p, ctypes.c_void_p, wintypes.UINT]
    gdi.DeleteObject.argtypes = [handle]
    gdi.DeleteDC.argtypes = [handle]

    class _Header(ctypes.Structure):
        _fields_ = [("size", ctypes.c_uint32), ("width", ctypes.c_int32), ("height", ctypes.c_int32),
                    ("planes", ctypes.c_uint16), ("bits", ctypes.c_uint16), ("compression", ctypes.c_uint32),
                    ("image_size", ctypes.c_uint32), ("x_ppm", ctypes.c_int32), ("y_ppm", ctypes.c_int32),
                    ("used", ctypes.c_uint32), ("important", ctypes.c_uint32)]

    window_dc = user.GetWindowDC(hwnd)
    if not window_dc:
        return None
    memory_dc = bitmap = None
    try:
        memory_dc = gdi.CreateCompatibleDC(window_dc)
        bitmap = gdi.CreateCompatibleBitmap(window_dc, width, height)
        if not memory_dc or not bitmap:
            return None
        gdi.SelectObject(memory_dc, bitmap)
        if not user.PrintWindow(hwnd, memory_dc, 2):      # 2 = PW_RENDERFULLCONTENT(최신 앱도 찍힌다)
            return None
        header = _Header(ctypes.sizeof(_Header), width, -height, 1, 32, 0, 0, 0, 0, 0, 0)
        pixels = ctypes.create_string_buffer(width * height * 4)
        if not gdi.GetDIBits(memory_dc, bitmap, 0, height, pixels, ctypes.byref(header), 0):
            return None
        image = Image.frombuffer("RGB", (width, height), pixels.raw, "raw", "BGRX", 0, 1).copy()
        low, high = image.convert("L").getextrema()
        return image if low != high else None
    finally:
        if bitmap:
            gdi.DeleteObject(bitmap)
        if memory_dc:
            gdi.DeleteDC(memory_dc)
        user.ReleaseDC(hwnd, window_dc)


def window_rect(hwnd):
    """창 사각형(화면 좌표). 없거나 최소화됐으면 None."""
    if not hwnd or user32.IsIconic(hwnd):
        return None
    rect = wintypes.RECT()
    if not user32.GetWindowRect(hwnd, ctypes.byref(rect)) or rect.right <= rect.left or rect.bottom <= rect.top:
        return None
    return (rect.left, rect.top, rect.right, rect.bottom)


def display_look():
    """그림 모양을 바꾸는 화면 설정(4차 점검 C6): {"dark": 다크 모드(모르면 None), "high_contrast": 고대비, "text_scale": 텍스트 크기 %}.
    레지스트리·시스템 값을 읽기만 한다(스토어판에서도 된다)."""
    look = {"dark": None, "high_contrast": False, "text_scale": 100}
    try:
        import winreg
        try:
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER,
                                r"Software\Microsoft\Windows\CurrentVersion\Themes\Personalize") as key:
                look["dark"] = int(winreg.QueryValueEx(key, "AppsUseLightTheme")[0]) == 0
        except OSError:
            pass
        try:
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, r"Software\Microsoft\Accessibility") as key:
                look["text_scale"] = int(winreg.QueryValueEx(key, "TextScaleFactor")[0])
        except (OSError, TypeError, ValueError):
            pass
    except ImportError:
        pass

    class _HIGHCONTRASTW(ctypes.Structure):
        _fields_ = [("cbSize", wintypes.UINT), ("dwFlags", wintypes.DWORD), ("lpszDefaultScheme", wintypes.LPWSTR)]
    hc = _HIGHCONTRASTW()
    hc.cbSize = ctypes.sizeof(_HIGHCONTRASTW)
    try:
        if user32.SystemParametersInfoW(0x0042, hc.cbSize, ctypes.byref(hc), 0):   # SPI_GETHIGHCONTRAST
            look["high_contrast"] = bool(hc.dwFlags & 0x1)                          # HCF_HIGHCONTRASTON
    except Exception:
        pass
    return look


def look_differences(then, now):
    """그림을 잡을 때와 지금 화면 설정이 다른 점을 사람 말로. 모르는 값은 견주지 않는다."""
    if not isinstance(then, dict) or not isinstance(now, dict):
        return []
    out = []
    if isinstance(then.get("dark"), bool) and isinstance(now.get("dark"), bool) and then["dark"] != now["dark"]:
        out.append(f"{'다크' if then['dark'] else '라이트'} 모드에서 캡처한 이미지입니다(지금은 {'다크' if now['dark'] else '라이트'} 모드)")
    if bool(then.get("high_contrast")) != bool(now.get("high_contrast")) and "high_contrast" in then:
        out.append("고대비를 켠 화면에서 캡처한 이미지입니다" if then.get("high_contrast") else "지금은 고대비가 켜져 있습니다")
    try:
        a, b = int(then.get("text_scale") or 100), int(now.get("text_scale") or 100)
    except (TypeError, ValueError):
        a = b = 100
    if a != b:
        out.append(f"텍스트 크기 {a}%에서 캡처한 이미지입니다(지금은 {b}%)")
    return out


def scale_percent_for_regions(regions):
    """검색 영역이 있으면 첫 영역 가운데, 없으면 주 모니터의 배율(%). 그림을 잡을 때와 찾을 때 **같은 규칙**으로 잰다."""
    try:
        x1, y1, x2, y2 = [float(v) for v in (regions or [])[0][:4]]
        return scale_percent_at((x1 + x2) / 2, (y1 + y2) / 2)
    except (IndexError, TypeError, ValueError):
        return scale_percent_at(0, 0, primary=True)


# ── 한/영 입력 상태(3차 점검 F4) ─────────────────────────────────────────────
# 대상 창의 입력기 창(ImmGetDefaultIMEWnd)에 WM_IME_CONTROL로 묻고 바꾼다 - 다른 프로그램의 창에도 통하는
# 오래된 방법이다. 공용 user32의 argtypes를 건드리지 않게 따로 연다(다른 모듈이 같은 함수를 다르게 쓴다).
_ime_user32 = ctypes.WinDLL("user32")
_imm32 = ctypes.WinDLL("imm32")
_imm32.ImmGetDefaultIMEWnd.argtypes = [wintypes.HWND]
_imm32.ImmGetDefaultIMEWnd.restype = wintypes.HWND
_ime_user32.SendMessageTimeoutW.argtypes = [wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM,
                                            wintypes.UINT, wintypes.UINT, ctypes.POINTER(ctypes.c_size_t)]
_ime_user32.SendMessageTimeoutW.restype = ctypes.c_size_t
_ime_user32.GetWindowThreadProcessId.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.DWORD)]
_ime_user32.GetWindowThreadProcessId.restype = wintypes.DWORD
_ime_user32.GetKeyboardLayout.argtypes = [wintypes.DWORD]
_ime_user32.GetKeyboardLayout.restype = ctypes.c_void_p
_WM_IME_CONTROL = 0x0283
_IMC_GETCONVERSIONMODE = 0x0001
_IMC_SETCONVERSIONMODE = 0x0002
_IME_CMODE_NATIVE = 0x0001
_LANG_KOREAN = 0x0412
_SMTO_ABORTIFHUNG = 0x0002
IME_TIMEOUT_MS = 200


class _GUITHREADINFO(ctypes.Structure):
    _fields_ = [("cbSize", wintypes.DWORD), ("flags", wintypes.DWORD), ("hwndActive", wintypes.HWND),
                ("hwndFocus", wintypes.HWND), ("hwndCapture", wintypes.HWND), ("hwndMenuOwner", wintypes.HWND),
                ("hwndMoveSize", wintypes.HWND), ("hwndCaret", wintypes.HWND), ("rcCaret", wintypes.RECT)]


_ime_user32.GetGUIThreadInfo.argtypes = [wintypes.DWORD, ctypes.POINTER(_GUITHREADINFO)]
_ime_user32.GetGUIThreadInfo.restype = wintypes.BOOL
_ime_user32.IsChild.argtypes = [wintypes.HWND, wintypes.HWND]
_ime_user32.IsChild.restype = wintypes.BOOL


def _typing_window(hwnd, thread):
    """그 창 안에서 글자를 받는 칸(포커스 창). 없거나 다른 창이면 그 창.

    Windows 11 메모장처럼 글자 칸이 따로 있는 프로그램은 바깥 창의 입력기에 물으면 **옛 값**을 답하고, 바꿔도
    실제 입력은 그대로였다(2026-11-08 실측: 바깥 창에 '한글'로 바꾸고 r을 치면 r). 글자 칸의 입력기는 맞게 답하고 바뀐다."""
    info = _GUITHREADINFO()
    info.cbSize = ctypes.sizeof(info)
    try:
        if thread and _ime_user32.GetGUIThreadInfo(thread, ctypes.byref(info)):
            focus = info.hwndFocus
            if focus and (focus == hwnd or _ime_user32.IsChild(hwnd, focus)):
                return focus
    except Exception:
        pass
    return hwnd


def _ime_window(hwnd):
    """→ 한국어 자판 창의 입력기 창, 아니면 None(한국어가 아니면 한/영이라는 것이 없다)."""
    if not hwnd:
        return None
    thread = _ime_user32.GetWindowThreadProcessId(hwnd, None)
    layout = _ime_user32.GetKeyboardLayout(thread) or 0
    if (int(layout) & 0xFFFF) != _LANG_KOREAN:
        return None
    return _imm32.ImmGetDefaultIMEWnd(_typing_window(hwnd, thread)) or None


def _ime_mode(ime):
    out = ctypes.c_size_t(0)
    ok = _ime_user32.SendMessageTimeoutW(ime, _WM_IME_CONTROL, _IMC_GETCONVERSIONMODE, 0,
                                         _SMTO_ABORTIFHUNG, IME_TIMEOUT_MS, ctypes.byref(out))
    return int(out.value) if ok else None


def ime_hangul(hwnd=None):
    """창(기본: 맨 앞 창)의 한/영 상태 → True(한글)·False(영문)·None(한국어 자판이 아니거나 알 수 없음)."""
    try:
        ime = _ime_window(hwnd or foreground_window())
        mode = _ime_mode(ime) if ime else None
    except Exception:
        return None
    return None if mode is None else bool(mode & _IME_CMODE_NATIVE)


def _key_state(vk, bit):
    try:
        state = ctypes.windll.user32.GetKeyState if bit == 1 else ctypes.windll.user32.GetAsyncKeyState
        return bool(state(vk) & bit)
    except Exception:
        return None


def caps_lock_on():
    """Caps Lock이 켜져 있는가 → True·False·None(알 수 없음)."""
    return _key_state(0x14, 1)


def shift_is_down():
    return bool(_key_state(0x10, 0x8000))


def set_ime_hangul(hwnd, hangul):
    """창의 한/영을 바꾼다. 바꾼 뒤 다시 읽어 맞으면 True."""
    try:
        ime = _ime_window(hwnd)
        mode = _ime_mode(ime) if ime else None
        if mode is None:
            return False
        wanted = (mode | _IME_CMODE_NATIVE) if hangul else (mode & ~_IME_CMODE_NATIVE)
        out = ctypes.c_size_t(0)
        _ime_user32.SendMessageTimeoutW(ime, _WM_IME_CONTROL, _IMC_SETCONVERSIONMODE, wanted,
                                        _SMTO_ABORTIFHUNG, IME_TIMEOUT_MS, ctypes.byref(out))
        return ime_hangul(hwnd) == bool(hangul)
    except Exception:
        return False


def close_window(hwnd):
    """창에 "닫아 달라"고 **부탁한다**(WM_CLOSE). 성공하면 True.

    **프로세스를 죽이지 않는다.** WM_CLOSE는 사용자가 창의 X를 누른 것과 같아서, 저장하지
    않은 내용이 있으면 그 프로그램이 평소처럼 "저장할까요?" 창을 띄운다. TerminateProcess로
    끊으면 그 물음이 사라지고 사용자의 작업이 조용히 사라진다 - 자동화 도구가 저질러서는
    안 되는 종류의 손실이다.

    그래서 이 액션은 "창이 닫혔다"를 보장하지 않는다. 저장 여부를 묻는 창이 떠서 기다릴 수도
    있고, 프로그램이 닫기를 거절할 수도 있다. 확실히 닫혔는지가 중요하면 뒤에 조건을 걸어
    확인해야 한다."""
    if not hwnd:
        return False
    return bool(user32.PostMessageW(hwnd, WM_CLOSE, 0, 0))


def window_is_gone(hwnd):
    """그 창이 정말 사라졌는가.

    close_window는 "닫아 달라"는 **부탁**이라, 보냈다고 닫힌 것이 아니다. 저장 여부를
    묻느라 그대로 있을 수도 있고, 프로그램이 거절할 수도 있다. 실제로 봐야 안다.

    "앞에 모달이 떴는가"로는 판별할 수 없다. Windows 11 기본 앱들은 저장 여부를 **창
    안에** 그리는데(WinUI), 그건 별도 창도 아니고 메인 창을 비활성으로 만들지도 않는다.
    실측: 그림판에 WM_CLOSE를 보내면 "작업을 저장하시겠습니까?"가 창 안에 뜨지만
    IsWindowEnabled는 계속 True다. 그래서 확실히 말할 수 있는 것 하나만 본다 - 사라졌는가."""
    return not hwnd or not user32.IsWindow(hwnd) or not user32.IsWindowVisible(hwnd)


def get_window_info(hwnd):
    """이미 아는 hwnd의 제목/프로세스명 (클릭으로 창 선택 플로우용). 죽은 hwnd면 None."""
    if not hwnd or not user32.IsWindow(hwnd):
        return None
    pid = _window_pid(hwnd)
    return {"hwnd": int(hwnd), "title": _window_title(hwnd),
            "process_name": _process_name(pid), "pid": pid}


def get_client_rect_on_screen(hwnd):
    """hwnd의 **클라이언트 영역**을 화면 좌표 (left, top, right, bottom)로. 실패 시 None.

    GetWindowRect가 아니라 GetClientRect+ClientToScreen을 쓰는 이유: 상대 좌표의 원점은
    제목줄/테두리를 뺀 실제 내용 영역이어야 한다. 창 테두리 두께는 OS 테마/버전에 따라
    달라져서 창 rect 기준으로 저장한 좌표는 다른 환경에서 어긋난다."""
    if not hwnd or not user32.IsWindow(hwnd):
        return None
    rect = wintypes.RECT()
    if not user32.GetClientRect(hwnd, ctypes.byref(rect)):
        return None
    origin = wintypes.POINT(0, 0)
    if not user32.ClientToScreen(hwnd, ctypes.byref(origin)):
        return None
    return (origin.x, origin.y,
            origin.x + (rect.right - rect.left), origin.y + (rect.bottom - rect.top))


def align_window(hwnd, x, y, width, height):
    """창의 **바깥(창) 사각형**을 지정 위치/크기로 이동+리사이즈. Z순서/포커스는 건드리지 않는다.
    (클라이언트가 아니라 창 rect 기준인 건 의도: 사용자가 정렬값으로 지정하는 것은 눈에 보이는
    창 자체의 위치다. 상대 좌표 원점은 정렬 후 get_client_rect_on_screen으로 다시 읽는다.)"""
    if not hwnd or not user32.IsWindow(hwnd):
        return False
    return bool(user32.SetWindowPos(hwnd, None, int(x), int(y), int(width), int(height),
                                    SWP_NOZORDER | SWP_NOACTIVATE))


def is_minimized(hwnd):
    return bool(hwnd and user32.IsIconic(hwnd))


def is_maximized(hwnd):
    """창이 화면 가득 커져 있는가. minimize/maximize/restore가 **정말 먹혔는지**를
    눈으로 확인할 때 is_minimized와 짝으로 쓴다 - ShowWindow의 반환값은 "이전에 보이던
    창이면 0이 아님"이라 '먹혔다'와 '안 먹혔다'를 가르는 데 쓰기 애매하기 때문이다."""
    return bool(hwnd and user32.IsZoomed(hwnd))


def restore_window(hwnd):
    """최소화된 창 복원. 최소화 상태의 클라이언트 rect는 (-32000,-32000) 근처의 쓰레기값이라,
    바인딩 실행 전에 반드시 복원해야 상대 좌표가 성립한다."""
    if not hwnd or not user32.IsWindow(hwnd):
        return False
    return bool(user32.ShowWindow(hwnd, SW_RESTORE))


def minimize_window(hwnd):
    """창을 작업 표시줄로 내린다. restore_window의 짝이다."""
    if not hwnd or not user32.IsWindow(hwnd):
        return False
    return bool(user32.ShowWindow(hwnd, SW_MINIMIZE))


def maximize_window(hwnd):
    """창을 화면 가득 키운다."""
    if not hwnd or not user32.IsWindow(hwnd):
        return False
    return bool(user32.ShowWindow(hwnd, SW_MAXIMIZE))


def focus_window(hwnd):
    """창을 맨 앞으로 가져오고 키 입력을 받게 한다.

    **Windows는 아무 프로그램이나 남의 창을 앞으로 끌어오게 두지 않는다**(그러면 타이핑
    중에 창이 튀어나와 비밀번호가 엉뚱한 곳에 들어간다). SetForegroundWindow는 부르는
    쪽이 지금 포그라운드이거나 사용자 입력 직후일 때만 듣는다. 그래서 실패가 정상적으로
    있을 수 있고, 부르는 쪽은 성공 여부를 확인해야 한다.

    최소화된 창은 먼저 복원한다 - 최소화 상태로 SetForegroundWindow만 하면 작업
    표시줄에서 깜빡이기만 하고 화면에는 안 나온다."""
    if not hwnd or not user32.IsWindow(hwnd):
        return False
    if user32.IsIconic(hwnd):
        user32.ShowWindow(hwnd, SW_RESTORE)
    return bool(user32.SetForegroundWindow(hwnd))


def bring_own_window_front(hwnd):
    """**사용자가 Ornel 단축키를 눌러** Ornel의 질문이 필요할 때만 본 창을 앞으로. 그 밖에는 부르지 않는다.

    다른 프로그램을 쓰다가 F9를 누르면 Ornel이 '실행 설정' 질문을 띄우는데, Windows는 남의 창이 앞으로 오는 것을 막아
    (SetForegroundWindow 실패) 질문이 다른 창 뒤에 숨었다 - F9가 안 먹는 것처럼 보였다(2026-11-07 실제 화면).
    그때는 지금 맨 앞 창의 입력에 잠깐 붙어(AttachThreadInput) 앞으로 가져온다 - 사용자가 방금 그 키를 누른 바로 그 일이다."""
    if not hwnd or not user32.IsWindow(hwnd):
        return False
    if user32.IsIconic(hwnd):
        user32.ShowWindow(hwnd, SW_RESTORE)
    if user32.SetForegroundWindow(hwnd) and user32.GetForegroundWindow() == hwnd:
        return True
    foreground = user32.GetForegroundWindow()
    fg_thread = user32.GetWindowThreadProcessId(foreground, None) if foreground else 0
    me = kernel32.GetCurrentThreadId()
    attached = bool(fg_thread and fg_thread != me and user32.AttachThreadInput(me, fg_thread, True))
    try:
        user32.BringWindowToTop(hwnd)
        user32.SetForegroundWindow(hwnd)
    finally:
        if attached:
            user32.AttachThreadInput(me, fg_thread, False)
    return user32.GetForegroundWindow() == hwnd


# ⌨ 한/영 키(2026-11-08 실측). 한국어 자판에서는 오른쪽 Alt가 한/영 키다 - 키보드 훅은 그 키를 'right alt'라고 부른다.
# 그런데 프로그램이 'right alt'를 보내면 한/영이 바뀌지 않고 Alt로 들어가(메모장이 메뉴·창을 띄웠다) 녹화한 한/영
# 전환이 재생되지 않았다. 한/영 전용 키(VK_HANGUL)를 보내면 실제로 바뀐다.
HANGUL_KEY_NAMES = frozenset({"hangul", "hanguel", "hangeul", "han/yeong", "한/영", "ime hangul mode"})
_VK_HANGUL = 0x15


def is_hangul_toggle_key(name, layout=None):
    """이 키 이름이 한/영 전환인가. 'right alt'는 한국어 자판일 때만(layout을 주지 않으면 맨 앞 창의 자판)."""
    key = str(name or "").strip().lower()
    if key in HANGUL_KEY_NAMES:
        return True
    if key != "right alt":
        return False
    return (layout if layout is not None else keyboard_layout()) == "0412"


def tap_hangul_key():
    """한/영 전용 키를 한 번 눌렀다 뗀다(맨 앞 창으로 간다)."""
    user32.keybd_event(_VK_HANGUL, 0, 0, 0)
    user32.keybd_event(_VK_HANGUL, 0, 0x0002, 0)


def find_processes(process_name):
    """이름이 같은 프로세스의 pid 목록. 창이 없는 프로그램도 잡힌다.

    **창 목록(find_windows)으로는 못 잡는 것들이 있다** - 백그라운드 작업, 콘솔 없이
    도는 변환 도구, 창을 아직 안 띄운 시작 직후. "그 프로그램이 아직 도는가"를 묻는
    데는 창이 아니라 프로세스를 봐야 한다.

    새 의존성(psutil)을 쓰지 않고 ToolHelp32 스냅샷을 직접 읽는다."""
    class _PROCESSENTRY32W(ctypes.Structure):
        _fields_ = [
            ("dwSize", wintypes.DWORD),
            ("cntUsage", wintypes.DWORD),
            ("th32ProcessID", wintypes.DWORD),
            ("th32DefaultHeapID", ctypes.POINTER(ctypes.c_ulong)),
            ("th32ModuleID", wintypes.DWORD),
            ("cntThreads", wintypes.DWORD),
            ("th32ParentProcessID", wintypes.DWORD),
            ("pcPriClassBase", ctypes.c_long),
            ("dwFlags", wintypes.DWORD),
            ("szExeFile", ctypes.c_wchar * 260),
        ]

    wanted = (process_name or "").strip().casefold()
    if not wanted:
        return []
    TH32CS_SNAPPROCESS = 0x00000002
    INVALID_HANDLE_VALUE = ctypes.c_void_p(-1).value

    kernel32.CreateToolhelp32Snapshot.restype = wintypes.HANDLE
    snapshot = kernel32.CreateToolhelp32Snapshot(TH32CS_SNAPPROCESS, 0)
    if not snapshot or snapshot == INVALID_HANDLE_VALUE:
        return []
    found = []
    try:
        entry = _PROCESSENTRY32W()
        entry.dwSize = ctypes.sizeof(_PROCESSENTRY32W)
        if not kernel32.Process32FirstW(snapshot, ctypes.byref(entry)):
            return []
        while True:
            if (entry.szExeFile or "").casefold() == wanted:
                found.append(int(entry.th32ProcessID))
            if not kernel32.Process32NextW(snapshot, ctypes.byref(entry)):
                break
    finally:
        kernel32.CloseHandle(snapshot)
    return found


def process_is_gone(pid):
    """그 pid가 끝났으면 True. 열 수 없는 프로세스(권한 부족)는 **살아 있는 것으로 본다** -
    확인 못 한 것을 "끝났다"고 하면 매크로가 다음 단계로 잘못 넘어간다."""
    STILL_ACTIVE = 259
    PROCESS_QUERY_INFORMATION = 0x0400
    handle = kernel32.OpenProcess(
        PROCESS_QUERY_LIMITED_INFORMATION | PROCESS_QUERY_INFORMATION, False, int(pid))
    if not handle:
        # 못 열었다. 정말 끝나서일 수도, 권한이 없어서일 수도 있다. 스냅샷으로 한 번 더 본다.
        return not any(p == int(pid) for p in _all_pids())
    try:
        code = wintypes.DWORD(0)
        if not kernel32.GetExitCodeProcess(handle, ctypes.byref(code)):
            return False
        return code.value != STILL_ACTIVE
    finally:
        kernel32.CloseHandle(handle)


def _all_pids():
    return [pid for pid, _name in _process_entries()]


def running_process_names():
    """지금 도는 프로그램들의 실행 파일 이름(소문자) 집합. 못 읽으면 빈 집합."""
    try:
        return {name.lower() for _pid, name in _process_entries() if name}
    except Exception:
        return set()


# 은행·관공서 키보드 보안 프로그램의 상주 프로세스(4차 점검 C2). 보호 칸에서는 드라이버가 키를 가로채 암호화하고
# 보이는 칸엔 다른 글자를 넣어, Ornel이 보낸 키·붙여넣기가 안 들어가거나 다른 값이 간다.
# 확인된 것만 적는다 - TouchEn nxKey. 나머지는 테스터 PC에서 확인해 더한다.
# 은행·관공서 키보드 보안의 상주 프로그램(4차 점검 C2). 공개 자료로 이름을 확인한 것만 넣는다:
# 라온시큐어 TouchEn nxKey의 CKAgentNXE.exe(palant.info 2023), 잉카인터넷 nProtect KeyCrypt 서비스 npkcmsvc.exe,
# 안랩 세이프 트랜잭션 StSess.exe·StSess32.exe(안랩·증권사 설치 안내). 테스터 PC에서 더 찾으면 여기에 더한다.
KEYBOARD_SECURITY_PROCESSES = frozenset({"ckagentnxe.exe", "npkcmsvc.exe", "stsess.exe", "stsess32.exe"})
_KEYSEC_CACHE = {"at": -1e9, "found": ""}


def retry_locked(replace, source, target, delays=(0.05, 0.1, 0.2, 0.4, 0.8)):
    """파일 갈아끼우기 - 백신·검색 색인이 잠깐 잡고 있으면(PermissionError) 조금 있다 다시 한다(5차 점검 B4).
    끝내 안 되면 그 오류를 그대로 올린다. 잡지 않은 평소에는 비용이 없다."""
    import time as _time
    for delay in delays:
        try:
            return replace(source, target)
        except PermissionError:
            _time.sleep(delay)
    return replace(source, target)


def names_a_folder(source, dest):
    """파일을 옮길 목적지가 아직 없을 때, 그 글이 폴더를 뜻하는가. 예전엔 늘 파일 이름으로 봐서, 없는 폴더 '보관'으로 여러 파일을
    옮기면 '보관'이라는 파일 하나에 차례로 덮어써져 마지막 것만 남았다(2027-01-02). 확장자가 없거나 숫자뿐이면(2026.01) 폴더다."""
    if str(dest).endswith(("\\", "/")):
        return True
    stem, extension = os.path.splitext(os.path.basename(source).casefold())
    name = os.path.basename(dest).casefold()
    wanted = os.path.splitext(name)[1]
    if not extension or extension == wanted:
        return False
    if name == stem or name.startswith((stem + extension, ".")):     # README.md → README, app.log → app.log.1, .env
        return False
    return not wanted.strip(".") or wanted[1:].isdigit()


def real_file_name(folder, name):
    """이 폴더에 있는 파일의 진짜 이름('T.AMS' → 't.ams'). 없거나 폴더 밖을 가리키면 name 그대로."""
    path = os.path.join(folder, name)
    if not os.path.isfile(path):
        return name
    real = os.path.realpath(path)
    if os.path.normcase(os.path.dirname(real)) != os.path.normcase(os.path.realpath(folder)):
        return name
    return os.path.basename(real)


def downloads_folder():
    """Windows가 아는 진짜 '다운로드' 폴더(D 드라이브·OneDrive로 옮겼어도, 5차 점검 B5). 못 찾으면 ~/Downloads."""
    fallback = os.path.join(os.path.expanduser("~"), "Downloads")
    try:
        class _GUID(ctypes.Structure):
            _fields_ = [("a", ctypes.c_uint32), ("b", ctypes.c_uint16), ("c", ctypes.c_uint16),
                        ("d", ctypes.c_ubyte * 8)]
        folder_id = _GUID(0x374DE290, 0x123F, 0x4565, (ctypes.c_ubyte * 8)(0x91, 0x64, 0x39, 0xC4, 0x92, 0x5E, 0x46, 0x7B))
        found = ctypes.c_wchar_p()
        get_path = ctypes.windll.shell32.SHGetKnownFolderPath
        get_path.argtypes = [ctypes.POINTER(_GUID), wintypes.DWORD, wintypes.HANDLE, ctypes.POINTER(ctypes.c_wchar_p)]
        get_path.restype = ctypes.c_long
        if get_path(ctypes.byref(folder_id), 0, None, ctypes.byref(found)) != 0:
            return fallback
        try:
            return found.value or fallback
        finally:
            free = ctypes.windll.ole32.CoTaskMemFree
            free.argtypes = [ctypes.c_void_p]
            free(ctypes.cast(found, ctypes.c_void_p))
    except Exception:
        return fallback


def keys_held():
    """지금 눌려 있는 키·마우스 단추(가상 키 번호)."""
    try:
        state = ctypes.windll.user32.GetAsyncKeyState
        state.restype = ctypes.c_short
        return {vk for vk in range(1, 255) if state(vk) & 0x8000}
    except Exception:
        return set()


def keyboard_security_running(max_age=60.0):
    """키보드 보안 프로그램이 돌고 있으면 그 이름, 아니면 "". 프로세스 목록은 60초까지 다시 쓴다(키마다 훑지 않게)."""
    import time as _time
    now = _time.monotonic()
    if now - _KEYSEC_CACHE["at"] < max_age:
        return _KEYSEC_CACHE["found"]
    found = sorted(running_process_names() & KEYBOARD_SECURITY_PROCESSES)
    _KEYSEC_CACHE.update(at=now, found=found[0] if found else "")
    return _KEYSEC_CACHE["found"]


def _process_entries():
    class _PE(ctypes.Structure):
        _fields_ = [("dwSize", wintypes.DWORD), ("cntUsage", wintypes.DWORD),
                    ("th32ProcessID", wintypes.DWORD),
                    ("th32DefaultHeapID", ctypes.POINTER(ctypes.c_ulong)),
                    ("th32ModuleID", wintypes.DWORD), ("cntThreads", wintypes.DWORD),
                    ("th32ParentProcessID", wintypes.DWORD),
                    ("pcPriClassBase", ctypes.c_long), ("dwFlags", wintypes.DWORD),
                    ("szExeFile", ctypes.c_wchar * 260)]

    TH32CS_SNAPPROCESS = 0x00000002
    kernel32.CreateToolhelp32Snapshot.restype = wintypes.HANDLE
    snapshot = kernel32.CreateToolhelp32Snapshot(TH32CS_SNAPPROCESS, 0)
    if not snapshot or snapshot == ctypes.c_void_p(-1).value:
        return []
    entries = []
    try:
        entry = _PE()
        entry.dwSize = ctypes.sizeof(_PE)
        if kernel32.Process32FirstW(snapshot, ctypes.byref(entry)):
            while True:
                entries.append((int(entry.th32ProcessID), entry.szExeFile))
                if not kernel32.Process32NextW(snapshot, ctypes.byref(entry)):
                    break
    finally:
        kernel32.CloseHandle(snapshot)
    return entries


def terminate_process(pid):
    """**강제 종료한다. 저장하지 않은 내용은 사라진다.**

    close_window(창의 X를 누르는 것)와 일부러 다른 함수로 둔 이유가 여기 있다 - 그쪽은
    프로그램에게 물어보고 이쪽은 묻지 않는다. 부르는 쪽이 사용자에게 그 차이를
    분명히 알린 뒤에만 써야 한다."""
    PROCESS_TERMINATE = 0x0001
    handle = kernel32.OpenProcess(PROCESS_TERMINATE, False, int(pid))
    if not handle:
        return False
    try:
        return bool(kernel32.TerminateProcess(handle, 1))
    finally:
        kernel32.CloseHandle(handle)


# ── 권한 차이로 입력이 막히는 창 알아내기 ─────────────────────────────────
# Windows는 **낮은 권한 프로그램이 관리자 권한 프로그램에 클릭·키 입력을 보내는 것을 막는다**(UIPI).
# 문제는 조용히 막는다는 것이다 - SendInput은 "보냈다"고 답하고, 매크로는 성공한 것처럼 흘러가는데
# 대상 프로그램에는 아무 일도 일어나지 않는다. 사용자는 좌표나 매크로를 의심한다.
#
# 압축본 사용자는 Ornel을 "관리자 권한으로 실행"해서 피할 수 있었지만, 마이크로소프트 스토어판은
# 그 방법이 없다(allowElevation 제한 기능은 거의 승인되지 않는다). 그래서 **막힐 창을 미리 알아내
# 이유를 말해 준다.**
#
# 방법: 받는 쪽이 모르는 **등록 메시지** 하나를 PostMessage로 보내 본다. UIPI가 막는 창이면 Windows가
# ERROR_ACCESS_DENIED(5)로 거절한다. 받는 앱은 모르는 메시지라 그냥 버린다.
# 실측(2026-09-14): 관리자 권한으로 켜진 작업 관리자 → 거절(5), 일반 창 10개(Claude·크롬·탐색기·
# 설정·cmd 등) → 전부 통과. 토큰을 열어 권한을 비교하는 방법보다 "실제로 막히는가"를 직접 잰다.
_user32_err = ctypes.WinDLL("user32", use_last_error=True)
_user32_err.PostMessageW.argtypes = [wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM]
_user32_err.PostMessageW.restype = wintypes.BOOL
_user32_err.RegisterWindowMessageW.argtypes = [wintypes.LPCWSTR]
_user32_err.RegisterWindowMessageW.restype = wintypes.UINT
_ERROR_ACCESS_DENIED = 5
_UIPI_PROBE_MESSAGE = None


def input_blocked_by_privilege(hwnd):
    """이 창(의 최상위 창)에 보내는 클릭·키 입력을 Windows가 권한 차이로 막는가.
    창이 없거나 알 수 없으면 False - 모르는 것을 막힌다고 말하면 멀쩡한 매크로에 겁을 준다."""
    global _UIPI_PROBE_MESSAGE
    if not hwnd:
        return False
    root = user32.GetAncestor(hwnd, GA_ROOT) or hwnd
    if _UIPI_PROBE_MESSAGE is None:
        _UIPI_PROBE_MESSAGE = _user32_err.RegisterWindowMessageW("Ornel.InputPrivilegeProbe") or 0
    if not _UIPI_PROBE_MESSAGE:
        return False
    ctypes.set_last_error(0)
    if _user32_err.PostMessageW(root, _UIPI_PROBE_MESSAGE, 0, 0):
        return False
    return ctypes.get_last_error() == _ERROR_ACCESS_DENIED


def window_process_name(hwnd):
    """창을 가진 프로그램의 실행 파일 이름(예: "taskmgr.exe"). 모르면 ""."""
    if not hwnd:
        return ""
    return _process_name(_window_pid(hwnd))


# ---------------------------------------------------------------- 절전·화면 잠금
ES_CONTINUOUS = 0x80000000
ES_SYSTEM_REQUIRED = 0x00000001
ES_DISPLAY_REQUIRED = 0x00000002
UOI_NAME = 2
DESKTOP_READOBJECTS = 0x0001
kernel32.SetThreadExecutionState.argtypes = [wintypes.DWORD]
kernel32.SetThreadExecutionState.restype = wintypes.DWORD
user32.OpenInputDesktop.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.DWORD]
user32.OpenInputDesktop.restype = wintypes.HANDLE
user32.GetUserObjectInformationW.argtypes = [wintypes.HANDLE, ctypes.c_int, ctypes.c_void_p, wintypes.DWORD,
                                             ctypes.POINTER(wintypes.DWORD)]
user32.GetUserObjectInformationW.restype = wintypes.BOOL
user32.CloseDesktop.argtypes = [wintypes.HANDLE]
user32.CloseDesktop.restype = wintypes.BOOL


def keep_awake(display=False):
    """**이 스레드가 살아 있는 동안** PC가 절전에 들지 않게 한다(display=True면 화면도 켜 둔다).

    대기만 하는 매크로(시간 조건·감시·답 기다리기)는 입력을 만들지 않아 Windows 기본 절전에 들었고,
    깨어나면 절전한 시간까지 세서 엉뚱하게 끝났다. 스토어판에서도 권한 없이 된다. 실패해도 조용히 넘어간다."""
    flags = ES_CONTINUOUS | ES_SYSTEM_REQUIRED | (ES_DISPLAY_REQUIRED if display else 0)
    try:
        return bool(kernel32.SetThreadExecutionState(flags))
    except Exception:
        return False


def legacy_encoding(oem=False):
    """이 PC의 옛 글자 코드표 이름 - 한국어 Windows는 cp949, 일본어는 cp932(4차 점검 다른 나라 Windows).
    oem=True면 콘솔(명령 출력)용. UTF-8로 설정된 PC(65001)나 모르면 cp949."""
    try:
        page = int(kernel32.GetOEMCP() if oem else kernel32.GetACP())
    except Exception:
        page = 0
    if page in (0, 65001):
        return "cp949"
    return f"cp{page}"


_DECIMAL_SEPARATOR = []


def decimal_separator():
    """이 PC(사용자 지역 설정)의 소수점 기호 - "." 또는 ",". 모르면 "."(한 번 읽어 둔다)."""
    if _DECIMAL_SEPARATOR:
        return _DECIMAL_SEPARATOR[0]
    value = "."
    try:
        buf = ctypes.create_unicode_buffer(8)
        if kernel32.GetLocaleInfoEx(None, 0x0000000E, buf, len(buf)):      # LOCALE_SDECIMAL
            value = "," if buf.value.strip() == "," else "."
    except Exception:
        value = "."
    _DECIMAL_SEPARATOR.append(value)
    return value


class _LASTINPUTINFO(ctypes.Structure):
    _fields_ = [("cbSize", wintypes.UINT), ("dwTime", wintypes.DWORD)]


def keyboard_layout(hwnd=None):
    """그 창(없으면 맨 앞 창)이 쓰는 자판의 언어 ID(예: '0412' 한국어, '0411' 일본어, '0409' 미국 영어). 모르면 None.
    녹화한 키를 다른 자판의 PC에서 재생하면 기호 자리가 달라 다른 글자가 들어간다(4차 점검 - 다른 나라 Windows)."""
    try:
        hwnd = hwnd or foreground_window()
        tid = user32.GetWindowThreadProcessId(hwnd, None) if hwnd else 0
        layout_user32 = ctypes.WinDLL("user32")
        layout_user32.GetKeyboardLayout.argtypes = [wintypes.DWORD]
        layout_user32.GetKeyboardLayout.restype = ctypes.c_void_p
        hkl = layout_user32.GetKeyboardLayout(tid) or 0
        return f"{int(hkl) & 0xFFFF:04x}" if hkl else None
    except Exception:
        return None


LAYOUT_NAMES = {"0412": "한국어", "0411": "일본어", "0409": "미국 영어", "0809": "영국 영어", "0804": "중국어(간체)",
                "0404": "중국어(번체)", "0407": "독일어", "040c": "프랑스어"}


def last_input_tick():
    """Windows가 마지막으로 입력(키·마우스·휠)을 받은 때(GetTickCount 기준 ms). 모르면 None.
    '마우스를 잡으면 멈추기'가 키보드·클릭도 알아채는 데 쓴다(4차 점검 B6)."""
    try:
        info = _LASTINPUTINFO()
        info.cbSize = ctypes.sizeof(_LASTINPUTINFO)
        if not ctypes.WinDLL("user32").GetLastInputInfo(ctypes.byref(info)):
            return None
        return int(info.dwTime)
    except Exception:
        return None


def cursor_position():
    """지금 커서 자리 (x, y). 읽지 못하면 None - 잠긴 화면·UAC 보안 화면에서는 (0, 0)으로 읽히기도 해서 구석일 때 screen_usable과 함께 본다."""
    point = wintypes.POINT()
    try:
        if not ctypes.WinDLL("user32").GetCursorPos(ctypes.byref(point)):
            return None
    except Exception:
        return None
    return (int(point.x), int(point.y))


def on_battery():
    """배터리로 돌고 있으면 True, 전원에 꽂혀 있거나 모르면 False(4차 점검 C5).

    배터리 노트북(모던 스탠바이)에서는 keep_awake의 요청이 '절전 시간 + 5분' 뒤 Windows가 거둔다(PowerSetRequest 문서) -
    입력 없이 기다리는 매크로는 그때 잠든다."""
    class _SPS(ctypes.Structure):
        _fields_ = [("ACLineStatus", ctypes.c_ubyte), ("BatteryFlag", ctypes.c_ubyte),
                    ("BatteryLifePercent", ctypes.c_ubyte), ("SystemStatusFlag", ctypes.c_ubyte),
                    ("BatteryLifeTime", wintypes.DWORD), ("BatteryFullLifeTime", wintypes.DWORD)]
    status = _SPS()
    try:
        if not kernel32.GetSystemPowerStatus(ctypes.byref(status)):
            return False
    except Exception:
        return False
    return status.ACLineStatus == 0


def awake_seconds():
    """PC가 깨어 있던 시간(초) - 잠든 동안은 늘지 않는다(QueryUnbiasedInterruptTime). 모르면 None.
    벽시계와 견주면 그사이 잠들었는지 안다."""
    value = ctypes.c_ulonglong(0)
    try:
        if not kernel32.QueryUnbiasedInterruptTime(ctypes.byref(value)):
            return None
    except Exception:
        return None
    return value.value / 10_000_000


def allow_sleep():
    """keep_awake를 거둔다(이 스레드)."""
    try:
        kernel32.SetThreadExecutionState(ES_CONTINUOUS)
    except Exception:
        pass


def input_desktop_name():
    """지금 키보드·마우스를 받는 데스크톱 이름. 평소는 'Default', 잠금·UAC 화면이면 'Winlogon' 등,
    열 수조차 없으면(잠금 중 흔함) None."""
    try:
        hdesk = user32.OpenInputDesktop(0, False, DESKTOP_READOBJECTS)
    except Exception:
        return "Default"            # 확인할 수 없는 환경 - 막지 않는다(예전 동작)
    if not hdesk:
        return None
    try:
        buf = ctypes.create_unicode_buffer(256)
        needed = wintypes.DWORD(0)
        if user32.GetUserObjectInformationW(hdesk, UOI_NAME, buf, ctypes.sizeof(buf), ctypes.byref(needed)):
            return buf.value
        return None
    finally:
        user32.CloseDesktop(hdesk)


def screen_usable():
    """화면에 입력하고 화면을 찍을 수 있는 상태인가 - 잠금 화면·UAC 보안 화면이면 False."""
    name = input_desktop_name()
    return bool(name) and name.lower() == "default"


def same_program_window(hwnd, target):
    """hwnd가 target 창이거나 **같은 프로그램의 창**(대화상자·팝업 메뉴·드롭다운·자식 컨트롤)인가.

    창에 연결된 사이클의 입력이 정말 그 창으로 가는지 볼 때 쓴다. 최상위 창이 같아야만 맞다고 하면
    "다른 이름으로 저장" 대화상자나 메뉴처럼 그 프로그램이 띄운 별도 창에서 매크로가 멈춘다 -
    그래서 주인 창(GA_ROOTOWNER)이 target이거나 같은 프로세스면 같은 프로그램으로 본다."""
    if not hwnd or not target:
        return False
    hwnd, target = int(hwnd), int(target)
    if hwnd == target:
        return True
    root = int(user32.GetAncestor(hwnd, GA_ROOT) or hwnd)
    owner = int(user32.GetAncestor(hwnd, GA_ROOTOWNER) or root)
    if target in (root, owner):
        return True
    target_pid = _window_pid(target)
    return bool(target_pid) and target_pid in (_window_pid(hwnd), _window_pid(root), _window_pid(owner))


def window_title(hwnd):
    """창 제목(없으면 ""). 안내 문구용."""
    try:
        return _window_title(hwnd) if hwnd else ""
    except Exception:
        return ""


# ---------------------------------------------------------------- Ornel 자기 창 (4차 점검 A6)
WDA_EXCLUDEFROMCAPTURE = 0x00000011
# 영어 화면에서는 영어 제목으로 뜬다(backend/native_text.py) - 사전의 영어와 같아야 한다(tests/test_native_text.py).
OWN_FLOATING_TITLES = ("RUNNIVE 실행 상태", "RUNNIVE 승인 요청", "RUNNIVE run status", "RUNNIVE approval request")


def own_window_by_title(title):
    """이 프로세스가 만든 최상위 창 중 제목이 title인 것(없으면 0)."""
    hwnd = user32.FindWindowW(None, title)
    if not hwnd:
        return 0
    pid = wintypes.DWORD()
    user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
    return hwnd if pid.value == os.getpid() else 0


def exclude_from_capture(hwnd):
    """화면 캡처에서 이 창을 뺀다(Windows 10 2004+). 상태 바·알림 글자가 그림·글자 조건에 찍혀
    '저장' 화면 인식 클릭이 상태 바의 "'저장' 클릭"을 누르거나 '오류' 감시가 자기 글자에 걸리지 않게.
    안 되는 Windows에서는 조용히 False(그때는 클릭 피하기만 한다)."""
    if not hwnd:
        return False
    try:
        return bool(user32.SetWindowDisplayAffinity(wintypes.HWND(hwnd), WDA_EXCLUDEFROMCAPTURE))
    except Exception:
        return False


def own_floating_window_at(x, y, margin=6):
    """그 화면 좌표가 Ornel의 떠 있는 창(실행 상태 바·승인 알림) 위면 (hwnd, (l, t, r, b)), 아니면 None."""
    for title in OWN_FLOATING_TITLES:
        hwnd = own_window_by_title(title)
        if not hwnd or not user32.IsWindowVisible(hwnd):
            continue
        rect = wintypes.RECT()
        if not user32.GetWindowRect(hwnd, ctypes.byref(rect)):
            continue
        if rect.left - margin <= x <= rect.right + margin and rect.top - margin <= y <= rect.bottom + margin:
            return hwnd, (rect.left, rect.top, rect.right, rect.bottom)
    return None


def move_window_away(hwnd, rect, x, y):
    """창을 (x, y)에서 비키게 같은 모니터의 반대쪽 끝(위↔아래)으로 옮긴다. 포커스는 건드리지 않는다."""
    SWP_NOSIZE, SWP_NOZORDER, SWP_NOACTIVATE = 0x0001, 0x0004, 0x0010
    left, top, right, bottom = rect
    height = bottom - top
    mon = user32.MonitorFromPoint(wintypes.POINT(int(x), int(y)), 2)

    class MONITORINFO(ctypes.Structure):
        _fields_ = [("cbSize", wintypes.DWORD), ("rcMonitor", wintypes.RECT),
                    ("rcWork", wintypes.RECT), ("dwFlags", wintypes.DWORD)]
    info = MONITORINFO()
    info.cbSize = ctypes.sizeof(MONITORINFO)
    if not user32.GetMonitorInfoW(mon, ctypes.byref(info)):
        return False
    work = info.rcWork
    middle = (work.top + work.bottom) // 2
    new_top = (work.bottom - height - 24) if y < middle else (work.top + 24)
    return bool(user32.SetWindowPos(wintypes.HWND(hwnd), None, int(left), int(new_top), 0, 0,
                                    SWP_NOSIZE | SWP_NOZORDER | SWP_NOACTIVATE))


def window_from_point(x, y):
    """화면 좌표 (x,y) 아래의 **최상위** 창 hwnd (없으면 0). WindowFromPoint는 자식 컨트롤
    hwnd를 돌려주므로 GetAncestor(GA_ROOT)로 최상위까지 올라간다 - 버튼을 클릭해도 그 버튼이
    속한 프로그램 창을 골라야 하는 클릭-선택 플로우의 핵심."""
    pt = wintypes.POINT(int(x), int(y))
    hwnd = user32.WindowFromPoint(pt)
    if not hwnd:
        return 0
    root = user32.GetAncestor(hwnd, GA_ROOT)
    return int(root or hwnd)


# ======================================================================
# 배경 입력 (기능 #2) — 커서를 옮기지 않고 특정 창에 직접 메시지 전송
#
# **동작 범위를 분명히**: 이건 표준 윈도우 메시지 큐를 읽는 클래식 Win32 컨트롤
# (버튼/에디트박스/일반 대화상자)에서만 안정적으로 된다. DirectX/OpenGL로 그리는
# 게임, Chromium 계열(크롬 페이지 내용/Electron), BlueStacks 같은 안드로이드 에뮬레이터는
# 원시 입력 경로를 따로 읽으므로 이 방식이 통하지 않는다. 게임 안티치트 우회와는 무관하다.
# 성공/실패를 프로그램적으로 감지할 방법이 없어서, UI의 🧪 테스트 버튼으로 사용자가 직접
# 확인하는 게 이 기능의 사용 계약이다.
#
# PostMessageW(비차단)를 쓴다: 멈춘 대상 창에 blocking SendMessage를 걸면 우리 실행
# 스레드까지 같이 멈추는데, PostMessage는 큐에 넣고 바로 돌아온다.
# ======================================================================
WM_MOUSEMOVE = 0x0200
WM_LBUTTONDOWN = 0x0201; WM_LBUTTONUP = 0x0202
WM_RBUTTONDOWN = 0x0204; WM_RBUTTONUP = 0x0205
WM_MBUTTONDOWN = 0x0207; WM_MBUTTONUP = 0x0208
WM_MOUSEWHEEL = 0x020A
WM_KEYDOWN = 0x0100; WM_KEYUP = 0x0101; WM_CHAR = 0x0102
WM_CLOSE = 0x0010
MK_LBUTTON = 0x0001; MK_RBUTTON = 0x0002; MK_MBUTTON = 0x0010
WHEEL_DELTA = 120

_BTN_MSGS = {
    "left":   (WM_LBUTTONDOWN, WM_LBUTTONUP, MK_LBUTTON),
    "right":  (WM_RBUTTONDOWN, WM_RBUTTONUP, MK_RBUTTON),
    "middle": (WM_MBUTTONDOWN, WM_MBUTTONUP, MK_MBUTTON),
}

# keyboard 라이브러리가 쓰는 키 이름 -> 가상 키 코드(VK). 인쇄되는 단일 문자는 여기 없고
# WM_CHAR로 따로 보낸다(아래). 조합키(ctrl+c 등)와 기능키만 VK가 필요하다.
_VK_NAMED = {
    "enter": 0x0D, "return": 0x0D, "tab": 0x09, "space": 0x20, "backspace": 0x08,
    "esc": 0x1B, "escape": 0x1B, "delete": 0x2E, "del": 0x2E, "insert": 0x2D,
    "up": 0x26, "down": 0x28, "left": 0x25, "right": 0x27,
    "home": 0x24, "end": 0x23, "page up": 0x21, "pageup": 0x21,
    "page down": 0x22, "pagedown": 0x22,
    "ctrl": 0x11, "control": 0x11, "shift": 0x10, "alt": 0x12, "win": 0x5B, "windows": 0x5B,
    "f1": 0x70, "f2": 0x71, "f3": 0x72, "f4": 0x73, "f5": 0x74, "f6": 0x75,
    "f7": 0x76, "f8": 0x77, "f9": 0x78, "f10": 0x79, "f11": 0x7A, "f12": 0x7B,
}


def _lparam_xy(x, y):
    """마우스 메시지 lParam = MAKELPARAM(x, y). client 좌표(휠은 예외 - 아래 참고)."""
    return (int(x) & 0xFFFF) | ((int(y) & 0xFFFF) << 16)


ROUTE_MAX_DEPTH = 16


def _route_to_child(hwnd, x_client, y_client):
    """top-level 창의 client 좌표를, 실제 그 지점을 차지한 **가장 안쪽** 컨트롤과 그 컨트롤
    기준 좌표로 바꾼다. 자식이 없으면 (hwnd, x, y) 그대로. 메모장처럼 실제 입력을 top-level
    프레임이 아니라 자식 에디트 컨트롤이 받는 앱에서, 클릭이 정확한 컨트롤에 도달하게 하는
    핵심이다.

    **한 겹만 내려가면 안 된다.** RealChildWindowFromPoint는 문서에 적힌 대로 "바로 아래
    자식까지만" 찾는다(grandchildren are not searched). 그런데 창 > 패널 > 버튼처럼 컨트롤이
    두 겹 안쪽에 있는 앱이 흔하다 - WinForms의 중첩 Panel, MFC 그룹 박스, 델파이 VCL의
    TPanel 안 TButton이 전부 이 모양이다. 그때 클릭은 **중간 패널이 삼켜서** 버튼은 눌린
    줄도 모른다. 배경 입력은 커서가 안 움직이니 사용자에게는 "아무 일도 안 일어난다"로만
    보이고, 어디서 막혔는지 알 길이 없다(중첩 표적으로 실측 확인).

    그래서 더 내려갈 자식이 없을 때까지 반복한다. 진짜 마우스 입력도 가장 안쪽 창으로
    가므로(WindowFromPoint의 의미), 이 쪽이 실제 클릭과 더 같아진다. 자식이 없는 평면 앱
    에서는 첫 호출에서 바로 끝나 **동작이 한 톨도 안 바뀐다**(실측 확인).

    ChildWindowFromPointEx가 아니라 Real쪽을 그대로 반복하는 이유: Real은 그룹 박스를
    건너뛰고 그 아래 컨트롤을 돌려주는 특수 처리를 갖고 있다. 지금 잘 되던 앱의 동작을
    유지한 채 깊이만 더하려면 이 함수를 계속 써야 한다.

    ROUTE_MAX_DEPTH는 안전장치다 - 자기 자신을 자식으로 돌려주는 괴상한 컨트롤을 만나도
    매크로가 그 자리에서 영원히 도는 일은 없어야 한다."""
    if not hwnd:
        return hwnd, int(x_client), int(y_client)
    sp = wintypes.POINT(int(x_client), int(y_client))
    user32.ClientToScreen(hwnd, ctypes.byref(sp))      # top-level client -> screen
    현재 = hwnd
    for _ in range(ROUTE_MAX_DEPTH):
        q = wintypes.POINT(sp.x, sp.y)
        user32.ScreenToClient(현재, ctypes.byref(q))   # screen -> 지금 층의 client
        자식 = user32.RealChildWindowFromPoint(현재, q)
        if not 자식 or int(자식) == int(현재):
            break
        현재 = 자식
    if int(현재) == int(hwnd):
        return hwnd, int(x_client), int(y_client)
    q = wintypes.POINT(sp.x, sp.y)
    user32.ScreenToClient(현재, ctypes.byref(q))       # screen -> 가장 안쪽 컨트롤 기준
    return 현재, q.x, q.y


def send_background_mouse_down(hwnd, x_client, y_client, button="left"):
    down, _up, mk = _BTN_MSGS.get(button, _BTN_MSGS["left"])
    target, cx, cy = _route_to_child(hwnd, x_client, y_client)
    lp = _lparam_xy(cx, cy)
    user32.PostMessageW(target, WM_MOUSEMOVE, 0, lp)
    user32.PostMessageW(target, down, mk, lp)


def send_background_mouse_up(hwnd, x_client, y_client, button="left"):
    _down, up, _mk = _BTN_MSGS.get(button, _BTN_MSGS["left"])
    target, cx, cy = _route_to_child(hwnd, x_client, y_client)
    user32.PostMessageW(target, up, 0, _lparam_xy(cx, cy))


def send_background_click(hwnd, x_client, y_client, button="left"):
    """down + up을 즉시 한 쌍으로. 홀드 시간이 필요한 곳(녹화 재생 등)은 down/up을 따로 쓴다."""
    send_background_mouse_down(hwnd, x_client, y_client, button)
    send_background_mouse_up(hwnd, x_client, y_client, button)


def send_background_double_click(hwnd, x_client, y_client):
    """왼쪽 더블클릭. 앱은 두 번째 누름을 WM_LBUTTONDBLCLK로 받는다 - 눌렀다 떼기 두 번으로는 더블클릭이 안 된다."""
    target, cx, cy = _route_to_child(hwnd, x_client, y_client)
    send_background_click(hwnd, x_client, y_client)
    user32.PostMessageW(target, 0x0203, _BTN_MSGS["left"][2], _lparam_xy(cx, cy))    # WM_LBUTTONDBLCLK
    send_background_mouse_up(hwnd, x_client, y_client)


def send_background_scroll(hwnd, x_screen, y_screen, notches):
    """WM_MOUSEWHEEL — **실제 함정**: 다른 마우스 메시지와 달리 이 lParam만은 client가 아니라
    SCREEN 좌표다(Win32 문서 명시). 그래서 여기 x/y는 화면 좌표를 그대로 받는다. wParam의
    상위 워드가 휠 델타(위로 +, 한 노치=120), 하위 워드는 키 상태(0)."""
    delta = int(notches) * WHEEL_DELTA
    wparam = (delta & 0xFFFF) << 16
    user32.PostMessageW(hwnd, WM_MOUSEWHEEL, wparam, _lparam_xy(int(x_screen), int(y_screen)))


def _vk_from_char(ch):
    res = user32.VkKeyScanW(ch)
    if res == -1:
        return None
    return res & 0xFF  # 하위 바이트가 VK, 상위 바이트는 shift 상태(여기선 안 씀)


def send_background_key(hwnd, key, modifiers=None):
    """key(예: "a", "enter", "f5")와 선택적 modifiers(["ctrl","shift"])를 대상 창에 보낸다.
    **실제로 보냈으면 True, 보낼 수 없는 키 이름이면 False.**

    - modifier 없는 단일 인쇄 문자 -> WM_CHAR(유니코드). WM_KEYDOWN만으로는 많은 에디트
      컨트롤에 실제 글자가 안 찍혀서 이게 가장 확실하다.
    - 기능키/조합키 -> WM_KEYDOWN/UP(VK 코드), modifier로 감싼다.

    **왜 True/False를 돌려주는가**: 아는 이름 표(_VK_NAMED)에 없고 한 글자도 아닌 키는
    보낼 방법이 없다(f13, 다른 PC에서 만든 매크로의 키 이름, AI가 쓴 .ams의 오타 등).
    예전에는 그때 조용히 아무것도 안 보내고 넘어갔다 - 키가 하나도 안 눌렸는데 매크로는
    성공한 것처럼 계속 갔다. 앞으로 내보내는 경로(keyboard.press_and_release)는 예외를
    내서 부르는 쪽이 알려주는데, 배경 입력만 말이 없었다. 도움말은 "키가 안 쳐졌으면
    상태줄에 '키를 보내지 못했습니다'가 뜬다"고 하는데 배경 입력에서는 안 떴다.

    **한계**(도움말에 명시): 조합키는 대상 앱이 GetKeyState로 modifier 실제 눌림을 확인하면
    PostMessage로는 상태가 안 바뀌어 잘 안 먹는다. 배경 입력의 근본 제약이다."""
    modifiers = modifiers or []
    mod_vks = [_VK_NAMED[m.lower()] for m in modifiers if m.lower() in _VK_NAMED]

    key_l = (key or "").lower()
    # 보낼 수 없는 키면 modifier도 누르지 않는다. 눌렀다 떼기만 하면 대상 앱에
    # 의미 없는 Ctrl 눌림/뗌만 남는다.
    if key_l not in _VK_NAMED and len(key or "") != 1:
        return False

    for vk in mod_vks:
        user32.PostMessageW(hwnd, WM_KEYDOWN, vk, 0)
    try:
        if key_l in _VK_NAMED:
            vk = _VK_NAMED[key_l]
            user32.PostMessageW(hwnd, WM_KEYDOWN, vk, 0)
            user32.PostMessageW(hwnd, WM_KEYUP, vk, 0)
            return True
        if mod_vks:
            # 조합키는 VK가 필요하다. 현재 키보드 배열에 없는 글자면 VkKeyScanW가 -1을
            # 돌려주고, 그때도 조용히 넘어가면 안 된다.
            vk = _vk_from_char(key)
            if vk is None:
                return False
            user32.PostMessageW(hwnd, WM_KEYDOWN, vk, 0)
            user32.PostMessageW(hwnd, WM_KEYUP, vk, 0)
            return True
        user32.PostMessageW(hwnd, WM_CHAR, ord(key), 0)
        return True
    finally:
        for vk in reversed(mod_vks):
            user32.PostMessageW(hwnd, WM_KEYUP, vk, 0)


def send_background_drag(hwnd, start_client, end_client, steps=8):
    """왼쪽 버튼 down(시작) -> 경로 따라 여러 번 MOUSEMOVE -> up(끝). 클래식 컨트롤의
    드래그 선택/슬라이더 등에 쓴다. 홀드 타이밍은 호출자가 down/up 사이에 sleep을 넣는
    대신, 여기선 이동만 촘촘히 보낸다(배경 드래그는 정밀 타이밍보다 경로가 중요)."""
    sx, sy = int(start_client[0]), int(start_client[1])
    ex, ey = int(end_client[0]), int(end_client[1])
    send_background_mouse_down(hwnd, sx, sy, "left")
    target, _, _ = _route_to_child(hwnd, sx, sy)
    for i in range(1, steps + 1):
        mx = sx + (ex - sx) * i // steps
        my = sy + (ey - sy) * i // steps
        # 드래그 중에는 라우팅을 시작점 자식으로 고정(중간에 다른 자식으로 튀지 않게)
        _t, cx, cy = _route_to_child(hwnd, mx, my)
        user32.PostMessageW(target, WM_MOUSEMOVE, MK_LBUTTON, _lparam_xy(cx if _t == target else mx, cy if _t == target else my))
    _t2, ux, uy = _route_to_child(hwnd, ex, ey)
    user32.PostMessageW(target, WM_LBUTTONUP, 0, _lparam_xy(ux if _t2 == target else ex, uy if _t2 == target else ey))
