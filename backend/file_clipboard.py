# SPDX-FileCopyrightText: 2026 ORNel
# SPDX-License-Identifier: GPL-3.0-only
"""📎 파일을 클립보드에 '복사'해 둔다 - 탐색기에서 파일을 Ctrl+C 한 것과 같다(2026-11-28).

🧯 오류 보고가 쓴다. 보고 파일을 만든 뒤 복사해 두면, 메일 쓰는 칸에서 Ctrl+V 한 번으로 첨부된다 - 예전에는 폴더를
열어 파일을 찾고, 메일 창의 '첨부'에서 다시 그 파일을 찾아가야 했다.
(어느 메일 프로그램·웹메일이 Ctrl+V로 파일을 받는지는 실물 확인 대상이다 - 출시_전_할일.md §4-1.)
"""

from __future__ import annotations

import ctypes
import os
import struct
import time
from ctypes import wintypes

CF_HDROP = 15
GMEM_MOVEABLE = 0x0002
GMEM_ZEROINIT = 0x0040
DROPEFFECT_COPY = 1


def _api():
    user32 = ctypes.windll.user32
    kernel32 = ctypes.windll.kernel32
    user32.OpenClipboard.argtypes = [wintypes.HWND]
    user32.OpenClipboard.restype = wintypes.BOOL
    user32.SetClipboardData.argtypes = [wintypes.UINT, wintypes.HANDLE]
    user32.SetClipboardData.restype = wintypes.HANDLE
    user32.RegisterClipboardFormatW.argtypes = [wintypes.LPCWSTR]
    user32.RegisterClipboardFormatW.restype = wintypes.UINT
    kernel32.GlobalAlloc.argtypes = [wintypes.UINT, ctypes.c_size_t]
    kernel32.GlobalAlloc.restype = wintypes.HGLOBAL
    kernel32.GlobalLock.argtypes = [wintypes.HGLOBAL]
    kernel32.GlobalLock.restype = wintypes.LPVOID
    kernel32.GlobalUnlock.argtypes = [wintypes.HGLOBAL]
    kernel32.GlobalFree.argtypes = [wintypes.HGLOBAL]
    kernel32.GlobalFree.restype = wintypes.HGLOBAL
    return user32, kernel32


def drop_files_payload(paths) -> bytes:
    """CF_HDROP 내용 - DROPFILES 머리(20바이트, 넓은 글자) 뒤에 NUL로 나눈 경로들, 끝은 NUL 두 개."""
    names = "".join(os.path.abspath(path) + "\0" for path in paths) + "\0"
    return struct.pack("<Iiiii", 20, 0, 0, 0, 1) + names.encode("utf-16-le")


def _put(user32, kernel32, fmt, payload) -> bool:
    handle = kernel32.GlobalAlloc(GMEM_MOVEABLE | GMEM_ZEROINIT, len(payload))
    if not handle:
        return False
    pointer = kernel32.GlobalLock(handle)
    if not pointer:
        kernel32.GlobalFree(handle)
        return False
    ctypes.memmove(pointer, payload, len(payload))
    kernel32.GlobalUnlock(handle)
    if not user32.SetClipboardData(fmt, handle):
        kernel32.GlobalFree(handle)       # 넘기지 못했으면 우리가 치운다(넘겼으면 클립보드 것)
        return False
    return True


def copy_files(paths, *, attempts: int = 10) -> bool:
    """파일들을 클립보드에 복사해 둔다. 됐으면 True. 다른 프로그램이 클립보드를 잡고 있으면 잠깐씩 다시 해 본다."""
    paths = [path for path in paths if path and os.path.isfile(path)]
    if not paths:
        return False
    try:
        user32, kernel32 = _api()
    except Exception:
        return False
    for attempt in range(max(1, attempts)):
        if user32.OpenClipboard(None):
            break
        time.sleep(0.05 * (attempt + 1))
    else:
        return False
    try:
        user32.EmptyClipboard()
        if not _put(user32, kernel32, CF_HDROP, drop_files_payload(paths)):
            return False
        # '잘라내기'가 아니라 '복사'라고 알린다 - 붙여 넣은 쪽이 원본을 옮겨 가지 않게.
        effect = user32.RegisterClipboardFormatW("Preferred DropEffect")
        if effect:
            _put(user32, kernel32, effect, struct.pack("<I", DROPEFFECT_COPY))
        return True
    finally:
        user32.CloseClipboard()
