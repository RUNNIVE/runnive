# SPDX-FileCopyrightText: 2026 ORNel
# SPDX-License-Identifier: GPL-3.0-only
"""Tk 창에 다른 스레드가 할 일을 넘기는 우편함(녹화 표시·좌표 편집기 오버레이가 같이 쓴다).

**다른 스레드에서 root.after(...)를 부르지 않는다.** 그 호출은 Tk 스레드가 받아 줄 때까지 부른 쪽을
붙잡아 두는데, 한 프로세스에서 Tk 창을 수십 번 만들고 닫다 보면 그 깨움이 사라져 **영영 돌아오지
않는 때가 있다**(실측: 오버레이를 거듭 열고 닫다가 16~43바퀴째 EditorOverlay.stop()·RecordingOverlay.close()의
root.after에서 40초 넘게 멈췄다 - close()의 3초 제한도 그 앞에서 막혀 소용이 없다). 부르는 쪽이 녹화
정지·마우스 기록 스레드라 앱이 통째로 굳는다.

그래서 다른 스레드는 할 일을 큐에 넣고 Tk 창에 **빈 윈도우 메시지(WM_NULL)를 PostMessage로 던지고 바로
돌아온다** - PostMessage는 받는 쪽을 기다리지 않는다. Tk 스레드는 mainloop 대신 run()에서 이벤트가 올 때까지
자다가(dooneevent), 그 메시지에 깨어 큐를 비운다. Tk를 부르는 스레드는 언제나 Tk 스레드 하나뿐이다.
주기적으로 들여다보지 않으므로 일이 없을 때 CPU를 쓰지 않고, 깨어나는 데 0.1ms 남짓이다(실측: 예전 방식 0.26ms,
10ms 간격으로 들여다보는 방식은 7.5ms·쉬는 동안 CPU 17배였다)."""
import ctypes
import queue
import sys

_WM_NULL = 0


def _post_message():
    fn = ctypes.windll.user32.PostMessageW
    fn.argtypes = [ctypes.c_void_p, ctypes.c_uint, ctypes.c_void_p, ctypes.c_void_p]
    return fn


class TkInbox:
    def __init__(self):
        self._queue = queue.SimpleQueue()
        self._hwnd = None
        self._stop = False
        self._post_message = _post_message() if hasattr(ctypes, "windll") else None

    def post(self, fn):
        """아무 스레드에서나 부른다. 기다리지 않는다."""
        self._queue.put(fn)
        self._wake()

    def request_stop(self):
        """run()을 끝내 달라고 한다(mainloop의 quit에 해당). 아무 스레드에서나 부른다."""
        self._stop = True
        self._wake()

    def _wake(self):
        hwnd = self._hwnd
        if hwnd and self._post_message:
            self._post_message(hwnd, _WM_NULL, 0, 0)       # 0 - 다른 모듈이 같은 함수의 argtypes를 WPARAM으로 바꿔도 통한다

    def run(self, root, hwnd):
        """Tk 스레드에서 mainloop 대신 부른다. request_stop()이 오면 돌아온다.
        hwnd: 이 Tk 스레드가 만든 창 - 깨우는 메시지를 받을 곳."""
        self._hwnd = hwnd
        try:
            self._drain(root)                 # 문을 열기 전에 넘어온 일
            while not self._stop:
                root.tk.dooneevent(0)         # 화면 이벤트·타이머 또는 깨우는 메시지가 올 때까지 잔다
                self._drain(root)
        finally:
            self._hwnd = None

    def _drain(self, root):
        while True:
            try:
                fn = self._queue.get_nowait()
            except queue.Empty:
                return
            try:
                fn()
            except Exception:
                root.report_callback_exception(*sys.exc_info())   # 예외는 Tk가 평소처럼 알리고, 우편함은 계속 돈다
