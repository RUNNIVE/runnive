# SPDX-FileCopyrightText: 2026 ORNel
# SPDX-License-Identifier: GPL-3.0-only
"""실제 입력 시험의 채점 창 - 앱과 다른 프로세스에서 '내가 무엇을 받았는지'만 적는다(run.py가 띄운다).

앱의 코드를 하나도 쓰지 않는다. 앱이 스스로 계산한 값으로 채점하면 규칙이 통째로 틀려도 통과하기 때문이다.
받는 명령(표준 입력 한 줄): reset | caps | dump <파일> | quit
--hidden: 화면 밖에, 앞으로 나오지 않게 띄운다(채점 창 자체를 확인할 때).
"""
import ctypes
import json
import random
import sys
import threading
import time
from ctypes import wintypes as w

user32, gdi32, kernel32 = (ctypes.WinDLL(n, use_last_error=True) for n in ("user32", "gdi32", "kernel32"))
LRESULT = ctypes.c_ssize_t
WNDPROC = ctypes.WINFUNCTYPE(LRESULT, w.HWND, w.UINT, w.WPARAM, w.LPARAM)
HOOKPROC = ctypes.WINFUNCTYPE(LRESULT, ctypes.c_int, w.WPARAM, w.LPARAM)


def api(dll, name, res, *args):
    f = getattr(dll, name)
    f.restype, f.argtypes = res, args
    return f


DefWindowProc = api(user32, "DefWindowProcW", LRESULT, w.HWND, w.UINT, w.WPARAM, w.LPARAM)
CallWindowProc = api(user32, "CallWindowProcW", LRESULT, ctypes.c_void_p, w.HWND, w.UINT, w.WPARAM, w.LPARAM)
CreateWindowEx = api(user32, "CreateWindowExW", w.HWND, w.DWORD, w.LPCWSTR, w.LPCWSTR, w.DWORD, *[ctypes.c_int] * 4,
                     w.HWND, w.HMENU, w.HINSTANCE, w.LPVOID)
SetWindowLongPtr = api(user32, "SetWindowLongPtrW", ctypes.c_void_p, w.HWND, ctypes.c_int, ctypes.c_void_p)
SetWindowsHookEx = api(user32, "SetWindowsHookExW", w.HHOOK, ctypes.c_int, HOOKPROC, w.HINSTANCE, w.DWORD)
CallNextHookEx = api(user32, "CallNextHookEx", LRESULT, w.HHOOK, ctypes.c_int, w.WPARAM, w.LPARAM)
PostMessage = api(user32, "PostMessageW", w.BOOL, w.HWND, w.UINT, w.WPARAM, w.LPARAM)
SendMessage = api(user32, "SendMessageW", LRESULT, w.HWND, w.UINT, w.WPARAM, w.LPARAM)
CreateSolidBrush = api(gdi32, "CreateSolidBrush", w.HBRUSH, w.DWORD)
DeleteObject = api(gdi32, "DeleteObject", w.BOOL, w.HGDIOBJ)
FillRect = api(user32, "FillRect", ctypes.c_int, w.HDC, ctypes.POINTER(w.RECT), w.HBRUSH)
GetModuleHandle = api(kernel32, "GetModuleHandleW", w.HMODULE, w.LPCWSTR)
SetFocus = api(user32, "SetFocus", w.HWND, w.HWND)
ImmGetVirtualKey = api(ctypes.WinDLL("imm32"), "ImmGetVirtualKey", w.UINT, w.HWND)
GetKeyState = api(user32, "GetKeyState", ctypes.c_short, ctypes.c_int)


class PAINTSTRUCT(ctypes.Structure):
    _fields_ = [("hdc", w.HDC), ("fErase", w.BOOL), ("rcPaint", w.RECT), ("r1", w.BOOL), ("r2", w.BOOL), ("rgb", ctypes.c_byte * 32)]


class WNDCLASS(ctypes.Structure):
    _fields_ = [("style", w.UINT), ("proc", WNDPROC), ("a", ctypes.c_int), ("b", ctypes.c_int), ("inst", w.HINSTANCE),
                ("icon", w.HICON), ("cursor", w.HANDLE), ("back", w.HBRUSH), ("menu", w.LPCWSTR), ("name", w.LPCWSTR)]


BeginPaint = api(user32, "BeginPaint", w.HDC, w.HWND, ctypes.POINTER(PAINTSTRUCT))
EndPaint = api(user32, "EndPaint", w.BOOL, w.HWND, ctypes.POINTER(PAINTSTRUCT))

KEYS = {0x100: "down", 0x101: "up", 0x104: "down", 0x105: "up"}
MOUSE = {0x201: ("left", "down"), 0x202: ("left", "up"), 0x203: ("left", "double"), 0x204: ("right", "down"), 0x205: ("right", "up"),
         0x206: ("right", "double"), 0x207: ("middle", "down"), 0x208: ("middle", "up"), 0x209: ("middle", "double"),
         0x20B: ("side", "down"), 0x20C: ("side", "up")}
WM_COMMAND_LINE = 0x8000 + 1
events, human, commands, edits, old_procs = [], [], [], [], {}
main = None


def screen_point(hwnd, lparam):
    p = w.POINT(ctypes.c_short(lparam & 0xFFFF).value, ctypes.c_short((lparam >> 16) & 0xFFFF).value)
    user32.ClientToScreen(w.HWND(hwnd), ctypes.byref(p))
    return p.x, p.y


def note(hwnd, msg, wp, lp):
    """받은 것을 적는다. 창이 처리하면 안 되는 것이면 True."""
    where = "edit%d" % (edits.index(hwnd) + 1) if hwnd in edits else "board"
    now = time.perf_counter()
    mods = {"ctrl": GetKeyState(0x11) < 0, "shift": GetKeyState(0x10) < 0, "alt": GetKeyState(0x12) < 0}
    if msg in KEYS:
        vk = wp
        if vk == 0xE5:
            vk = ImmGetVirtualKey(hwnd)   # 한글을 조합하는 동안에는 진짜 키를 따로 물어야 한다
        events.append({"t": now, "kind": "key", "act": KEYS[msg], "vk": vk, "scan": (lp >> 16) & 0xFF, "ext": bool(lp >> 24 & 1),
                       "repeat": bool(msg in (0x100, 0x104) and lp >> 30 & 1), "where": where, **mods})
        # 메뉴를 열거나(Alt) 음량을 바꾸거나 앱을 띄우지 않게 여기서 끝낸다.
        return msg in (0x104, 0x105) or 0xA6 <= wp <= 0xB7
    if msg in (0x102, 0x106):
        if msg == 0x106 or (wp < 32 and wp not in (8, 9, 13)):
            return True                 # Ctrl+C 같은 것이 사용자의 클립보드를 바꾸지 않게
        events.append({"t": now, "kind": "char", "char": chr(wp), "where": where})
    elif msg in MOUSE:
        button, act = MOUSE[msg]
        x, y = screen_point(hwnd, lp)
        events.append({"t": now, "kind": "mouse", "button": button, "act": act, "x": x, "y": y, "where": where, **mods})
        return button != "left"
    elif msg in (0x20A, 0x20E):
        events.append({"t": now, "kind": "wheel", "axis": "v" if msg == 0x20A else "h", "delta": ctypes.c_short((wp >> 16) & 0xFFFF).value,
                       "x": ctypes.c_short(lp & 0xFFFF).value, "y": ctypes.c_short((lp >> 16) & 0xFFFF).value, **mods})
        return True
    elif msg == 0x200 and wp & 0x13:
        x, y = screen_point(hwnd, lp)
        events.append({"t": now, "kind": "path", "x": x, "y": y, "held": wp & 0x13})
    elif msg in (0x7B, 0x319):          # 오른쪽 단추 메뉴, 음량 같은 앱 명령
        return True
    return False


def text_of(hwnd):
    n = SendMessage(hwnd, 0x0E, 0, 0)
    buffer = ctypes.create_unicode_buffer(n + 1)
    SendMessage(hwnd, 0x0D, n + 1, ctypes.addressof(buffer))
    return buffer.value


def do_command(line):
    if line == "reset":
        for hwnd in edits:
            empty = ctypes.create_unicode_buffer("")
            SendMessage(hwnd, 0x0C, 0, ctypes.addressof(empty))
        SetFocus(main)
        events.clear()
        human.clear()
    elif line == "clear":
        events.clear()
    elif line.startswith("dump "):
        path = line[5:]
        with open(path, "w", encoding="utf-8") as handle:
            json.dump({"events": events, "human": human, "text": [text_of(h) for h in edits]}, handle, ensure_ascii=False)
    elif line == "quit":
        user32.PostQuitMessage(0)
        return
    print("ok " + line.split(" ")[0] + (" 1" if line in ("caps", "num") and GetKeyState(0x14 if line == "caps" else 0x90) & 1 else ""), flush=True)


@WNDPROC
def main_proc(hwnd, msg, wp, lp):
    if msg == WM_COMMAND_LINE:
        do_command(commands.pop(0))
        return 0
    if note(hwnd, msg, wp, lp):
        return 0
    if msg == 0x0F:
        ps = PAINTSTRUCT()
        dc = BeginPaint(hwnd, ctypes.byref(ps))
        rnd = random.Random(7)          # 늘 같은 무늬 - 클릭 확인 그림이 자리마다 달라야 채점이 된다
        for gy in range(24, 66):
            for gx in range(0, 110):
                shade = rnd.randrange(40, 256)
                brush = CreateSolidBrush(shade | (shade << 8) | (rnd.randrange(120, 256) << 16))
                FillRect(dc, ctypes.byref(w.RECT(gx * 10, gy * 10, gx * 10 + 10, gy * 10 + 10)), brush)
                DeleteObject(brush)
        EndPaint(hwnd, ctypes.byref(ps))
        return 0
    if msg == 0x02:
        user32.PostQuitMessage(0)
        return 0
    return DefWindowProc(hwnd, msg, wp, lp)


@WNDPROC
def edit_proc(hwnd, msg, wp, lp):
    if note(hwnd, msg, wp, lp):
        return 0
    return CallWindowProc(old_procs[hwnd], hwnd, msg, wp, lp)


def hook(kind, injected_bit):
    """사람이 누른 것인지 - 시험이 보낸 신호에는 '보낸 것' 표시가 붙는다."""
    @HOOKPROC
    def proc(code, wp, lp):
        if code >= 0:
            data = ctypes.cast(lp, ctypes.POINTER(ctypes.c_uint32))
            flags = data[2] if kind == 13 else data[3]
            if not flags & injected_bit:
                human.append("key" if kind == 13 else ("move" if wp == 0x200 else "click"))
        return CallNextHookEx(None, code, wp, lp)
    SetWindowsHookEx(kind, proc, GetModuleHandle(None), 0)
    return proc


def read_commands():
    for line in sys.stdin:
        commands.append(line.rstrip("\r\n"))
        PostMessage(main, WM_COMMAND_LINE, 0, 0)
    PostMessage(main, 0x02, 0, 0)


def run():
    global main
    user32.SetProcessDpiAwarenessContext(ctypes.c_void_p(-4))
    inst = GetModuleHandle(None)
    cls = WNDCLASS(style=0x8, proc=main_proc, inst=inst, cursor=api(user32, "LoadCursorW", w.HANDLE, w.HINSTANCE, w.LPVOID)(None, 32512),
                   back=CreateSolidBrush(0xF0F0F0), name="RunniveRealInputTarget")
    user32.RegisterClassW(ctypes.byref(cls))
    hidden = "--hidden" in sys.argv
    main = CreateWindowEx(0x8 | (0x08000000 if hidden else 0), cls.name, "실제 입력 시험 - 마우스와 키보드를 만지지 마세요", 0x10CF0000 & ~0x00050000, -4000 if hidden else 200, 120, 1120, 720,
                          None, None, inst, None)
    for y in (10, 125):
        h = CreateWindowEx(0x200, "EDIT", "", 0x50001044 | 0x40, 20, y, 1040, 100, main, None, inst, None)
        old_procs[h] = SetWindowLongPtr(h, -4, ctypes.cast(edit_proc, ctypes.c_void_p))
        edits.append(h)
    keep = [] if hidden else [hook(13, 0x10), hook(14, 0x01)]
    user32.UpdateWindow(w.HWND(main))
    if not hidden:
        api(user32, "SetForegroundWindow", w.BOOL, w.HWND)(main)
    origin = w.POINT(0, 0)
    user32.ClientToScreen(w.HWND(main), ctypes.byref(origin))
    print(json.dumps({"hwnd": main, "x": origin.x, "y": origin.y}), flush=True)
    threading.Thread(target=read_commands, daemon=True).start()
    msg = w.MSG()
    while user32.GetMessageW(ctypes.byref(msg), None, 0, 0) > 0:
        user32.TranslateMessage(ctypes.byref(msg))
        user32.DispatchMessageW(ctypes.byref(msg))
    return keep


if __name__ == "__main__":
    run()
