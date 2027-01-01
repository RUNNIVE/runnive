# SPDX-FileCopyrightText: 2026 ORNel
# SPDX-License-Identifier: GPL-3.0-only
"""창 찾기·프로세스 찾기. 이 파일은 함수 33개 중 12개만 시험이 부르던 곳이다(36%).

여기가 틀리면 사용자에게는 "창을 못 찾는다"로만 보인다 - 제목이 틀린 건지,
프로그램 이름이 틀린 건지, 창이 숨어 있는 건지 알 방법이 없다.
"""
import os
import subprocess
import sys
import time

import window_utils


# ── 창 찾기: 진짜 창 없이 거르는 규칙만 확인한다 ─────────────────────────────
_WINDOWS = [   # (hwnd, 보이는가, 제목, pid)
    (101, True,  "메모장 - 제목없음", 1000),
    (102, True,  "Chrome - 뉴스",     2000),
    (103, False, "숨은 메모장",        1000),   # 안 보이는 창
    (104, True,  "",                  3000),   # 제목 없는 창
    (105, True,  "메모장 복사본",       4000),
]
_PROCESS_OF = {1000: "notepad.exe", 2000: "chrome.exe", 3000: "x.exe",
               4000: "NOTEPAD.EXE"}      # 대소문자가 섞여 있어도 같은 프로그램이다


class _FakeUser32:
    _visible = {w[0]: w[1] for w in _WINDOWS}
    _title = {w[0]: w[2] for w in _WINDOWS}
    _pid = {w[0]: w[3] for w in _WINDOWS}

    def IsWindowVisible(self, hwnd):
        return 1 if self._visible[hwnd] else 0

    def GetWindowTextLengthW(self, hwnd):
        return len(self._title[hwnd])

    def GetWindowTextW(self, hwnd, buffer, size):
        buffer.value = self._title[hwnd]
        return len(buffer.value)

    def GetWindowThreadProcessId(self, hwnd, pid_ref):
        pid_ref._obj.value = self._pid[hwnd]
        return 1

    def EnumWindows(self, callback, lparam):
        for hwnd, *_rest in _WINDOWS:
            if not callback(hwnd, lparam):
                break
        return 1


def _with_fake_windows():
    original_user32 = window_utils.user32
    original_process_name = window_utils._process_name
    window_utils.user32 = _FakeUser32()
    window_utils._process_name = lambda pid: _PROCESS_OF.get(pid, "")

    def restore():
        window_utils.user32 = original_user32
        window_utils._process_name = original_process_name

    return restore


def _hwnds(**kwargs):
    return [item["hwnd"] for item in window_utils.find_windows(**kwargs)]


def test_안_보이는_창과_제목_없는_창은_빼고_찾는다():
    """숨은 창을 잡으면 배경 입력이 보이지도 않는 창으로 날아간다."""
    restore = _with_fake_windows()
    try:
        assert _hwnds(title_substring="메모장") == [101, 105], "숨은 창(103)이 섞였습니다"
        assert 104 not in _hwnds(title_substring=""), "제목 없는 창(104)이 섞였습니다"
    finally:
        restore()


def test_제목은_일부만_맞아도_되고_대소문자를_가리지_않는다():
    restore = _with_fake_windows()
    try:
        assert _hwnds(title_substring="메모") == [101, 105]
        assert _hwnds(title_substring="CHROME") == [102]
        assert _hwnds(title_substring="chrome") == [102]
    finally:
        restore()


def test_프로그램_이름으로_좁힐_때도_대소문자를_가리지_않는다():
    """같은 프로그램인데 대소문자가 다르다고 못 찾으면 원인을 알 수 없다."""
    restore = _with_fake_windows()
    try:
        assert _hwnds(title_substring="메모장", process_name="notepad.exe") == [101, 105]
        assert _hwnds(title_substring="메모장", process_name="NOTEPAD.EXE") == [101, 105]
        assert _hwnds(title_substring="메모장", process_name="chrome.exe") == []
    finally:
        restore()


def test_특정_프로세스를_빼고_찾을_수_있다():
    """Ornel 자신의 창을 대상으로 잡으면 자기 자신을 조작한다."""
    restore = _with_fake_windows()
    try:
        assert _hwnds(title_substring="메모장", exclude_pid=1000) == [105]
    finally:
        restore()


def test_빈_제목은_아무_창이나가_되므로_거절한다():
    """resolve_window는 실행 시점의 유일한 진입점이다. 빈 제목을 통과시키면
    '아무 창이나'가 되어 엉뚱한 창을 조작한다."""
    restore = _with_fake_windows()
    try:
        assert window_utils.resolve_window("메모장")["hwnd"] == 101
        assert window_utils.resolve_window("") is None
        assert window_utils.resolve_window("   ") is None
        assert window_utils.resolve_window(None) is None
    finally:
        restore()


# ── 프로세스 찾기: 진짜로 돌고 있는 것으로 확인한다 ──────────────────────────
def test_지금_돌고_있는_프로세스를_찾는다():
    own = os.path.basename(sys.executable)
    pids = window_utils.find_processes(own)
    assert os.getpid() in pids, f"자기 자신({own}, pid {os.getpid()})을 못 찾습니다"
    assert os.getpid() in window_utils.find_processes(own.upper()), "대소문자를 가립니다"


def test_없는_이름과_빈_이름은_빈_목록이다():
    assert window_utils.find_processes("없는프로그램12345.exe") == []
    assert window_utils.find_processes("") == []
    assert window_utils.find_processes(None) == []


def test_끝난_프로세스를_끝났다고_말한다():
    child = subprocess.Popen([sys.executable, "-c", "pass"])
    try:
        assert window_utils.process_is_gone(os.getpid()) is False, \
            "살아 있는 자기 자신을 끝났다고 합니다"
        child.wait(timeout=30)
        for _ in range(20):                 # 종료가 반영될 짧은 여유
            if window_utils.process_is_gone(child.pid):
                break
            time.sleep(0.1)
        assert window_utils.process_is_gone(child.pid) is True, \
            "끝난 프로세스를 아직 돈다고 합니다 - 매크로가 영영 대기합니다"
    finally:
        if child.poll() is None:
            child.kill()


# ── 확장자를 빼먹으면 조용히 넘어가던 것 ─────────────────────────────────────
def test_프로그램_이름에_확장자가_없으면_알려준다():
    """Windows 프로그램 이름은 거의 다 .exe로 끝난다. 빼먹으면 find_processes가
    빈 목록을 주는데, wait_exit는 그것을 '이미 끝나 있습니다'로 읽어 **성공 처리하고
    넘어간다**(결과 변수도 1.0). 정작 그 프로그램은 화면에 멀쩡히 떠 있다.
    실측: find_processes("python")은 0개, find_processes("python.exe")는 5개."""
    from macro_core import MacroEngine

    messages = []
    engine = MacroEngine(update_status_callback=messages.append)
    engine._process_control({
        "type": "process_ctl", "name": "확인", "op": "wait_exit",
        "process_name": "python", "timeout": 1,
    })
    hint = [m for m in messages if "확장자" in m]
    assert hint, f"확장자 빠짐을 알려주지 않습니다: {messages}"
    assert "python.exe" in hint[0], f"무엇으로 수정해야 하는지 안 알려줍니다: {hint[0]}"


def test_확장자를_제대로_적었으면_괜한_경고를_하지_않는다():
    from macro_core import MacroEngine

    messages = []
    engine = MacroEngine(update_status_callback=messages.append)
    engine._process_control({
        "type": "process_ctl", "name": "확인", "op": "running",
        "process_name": "없는것12345.exe",
    })
    assert not [m for m in messages if "확장자" in m], \
        f"확장자를 적었는데 경고합니다: {messages}"
