# SPDX-FileCopyrightText: 2026 ORNel
# SPDX-License-Identifier: GPL-3.0-only
"""🪟 Ornel 앱 브라우저 - 진짜 Edge(WebView2) 창을 Ornel 안에 붙이거나 따로 띄운다.

예전 방식은 화면 없는 Edge의 모습을 사진으로 찍어 날랐다. 움직이는 페이지에서 초당 1.4장,
클릭 반응 0.24초였다. 이제는 **진짜 브라우저 창**을 쓴다(실측 초당 60장, 클릭 0.012초):

  - 창은 별도 프로세스다(backend/app_browser_window.py, `Ornel.exe --app-browser-window`).
    조종 통로(--remote-debugging-port)를 그 프로세스에만 연다 - Ornel 본창은 노출되지 않는다.
    번호는 켤 때마다 새로 고른다.
  - "Ornel 안에 붙이기"(embedded): 그 창을 Ornel 창의 자식 창으로 만들어(SetParent) 앱 브라우저
    탭의 칸 위에 정확히 겹쳐 둔다. 칸의 위치·크기·보이기는 화면(frontend/app_browser.js)이 알려 준다.
  - "창으로 분리"(window): 보통 창으로 되돌린다. 켜 둔 채로 오가며 페이지·로그인은 그대로다.
  - 매크로와 사용자 조작은 Playwright(connect_over_cdp)로 한다. 진짜 마우스·키보드를 쓰지 않는다.

Playwright 객체는 만든 스레드에서만 쓸 수 있어 **일꾼 스레드 하나**가 브라우저 조종을 도맡는다.
창 옮기기·숨기기(Win32)는 일꾼을 거치지 않는다 - 매크로가 긴 기다리기를 하는 중에도 탭을 바꾸면
칸이 바로 따라와야 하기 때문이다.
"""

import ctypes
import ctypes.wintypes as wt
import json
import os
import queue
import socket
import subprocess
import sys
import threading
import time
from concurrent.futures import ThreadPoolExecutor, wait as futures_wait
from contextlib import contextmanager

from .managed_browser import ManagedBrowserRunner, OPS, open_until_dialog


# 리허설에서 **실제로 해도 되는** 동작 - 페이지를 읽거나 기다리거나 옮겨 갈 뿐 사이트에 무언가를
# 보내지 않는다. 클릭·입력은 글을 올리거나 결제를 누를 수 있으므로 "전부 실제로"일 때만 한다.
READ_ONLY_OPS = ("goto", "read", "exists", "wait_for")
REHEARSAL_MODES = ("read_only", "all")
MODES = ("embedded", "window")

CALL_TIMEOUT_SECONDS = 20.0
START_TIMEOUT_SECONDS = 45.0
# "로그인 유지: Ornel 끌 때까지"에서 브라우저를 닫을 때 사이트 세션 데이터를 지우는 데 기다리는 시간.
# 앱 종료를 무한정 막지 않으려는 상한이다 - 못 지우면 표시 파일을 남겨 다음에 켤 때 먼저 지운다.
SESSION_CLEAR_TIMEOUT_SECONDS = 8.0
SESSION_MARKER = ".ornel_clear_site_session"

# 리허설 표시. 앞 표시는 지우고 하나만 둔다. 색은 앱의 "일시정지(주황)" 색 - 아직 하지 않은 일이다.
_MARK_SCRIPT = """(el, label) => {
  document.querySelectorAll('[data-ornel-mark]').forEach(n => n.remove());
  const r = el.getBoundingClientRect();
  const box = document.createElement('div');
  box.setAttribute('data-ornel-mark', '');
  Object.assign(box.style, {position: 'fixed', left: (r.left - 4) + 'px', top: (r.top - 4) + 'px',
    width: (r.width + 8) + 'px', height: (r.height + 8) + 'px', border: '3px solid #A15C00',
    borderRadius: '6px', background: 'rgba(161,92,0,.12)', zIndex: 2147483647,
    pointerEvents: 'none', boxSizing: 'border-box'});
  const tag = document.createElement('div');
  tag.textContent = label;
  Object.assign(tag.style, {position: 'absolute', left: '-3px', top: r.top > 30 ? '-28px' : '100%',
    background: '#A15C00', color: '#fff', font: '12px sans-serif', padding: '3px 8px',
    borderRadius: '4px', whiteSpace: 'nowrap'});
  box.appendChild(tag);
  document.documentElement.appendChild(box);
  setTimeout(() => box.remove(), 6000);
}"""


# "새 창 링크도 이 브라우저에서 열기": target=_blank 링크와 window.open을 지금 칸에서 연다.
# 새 창이 따로 뜨면 Ornel 패널 밖에 주인 없는 창이 생기고, 매크로도 그 창을 모른다.
# _top·_parent와 이미 있는 틀(frame)의 이름은 새 창이 아니다 - 예전엔 이것까지 가로채서, 틀로 나뉜 사이트의 메뉴를
# 누르면 본문이 아니라 메뉴 칸이 바뀌었다. 링크는 누르는 동안만 target을 _self로 바꾼다 - 사이트가 이동을 막은
# 링크(return false)는 막힌 채로 둔다.
_LINKS_HERE_SCRIPT = """(() => {
  if (window.__ornelLinksHere) return;
  window.__ornelLinksHere = true;
  const go = u => { try { if (u) location.href = new URL(String(u), location.href).href; } catch (e) {} };
  const hasFrame = (w, name, depth) => {
    try { if (w.name === name) return true; } catch (e) {}
    for (let i = 0; depth < 6 && i < w.length; i++) if (hasFrame(w[i], name, depth + 1)) return true;
    try { return !!w[name] && w[name].window === w[name] && w[name].parent === w; } catch (e) { return false; }
  };
  const isNew = name => {
    const t = String(name || '').toLowerCase();
    return t === '_blank' || (!!t && !['_self', '_top', '_parent'].includes(t) && !hasFrame(window.top, String(name), 0));
  };
  const nativeOpen = window.open;
  window.open = function (u, name, ...rest) {
    if (name && !isNew(name)) return nativeOpen.call(window, u, name, ...rest);
    go(u); return null;
  };
  document.addEventListener('click', e => {
    const a = e.target && e.target.closest ? e.target.closest('a[target]') : null;
    if (!a || !a.href || typeof a.target !== 'string' || e.button !== 0 || !isNew(a.target)) return;
    if (e.ctrlKey || e.shiftKey || e.metaKey) { e.preventDefault(); go(a.href); return; }
    const before = a.getAttribute('target');
    a.target = '_self';
    setTimeout(() => a.setAttribute('target', before), 0);
  }, true);
})();"""

VIEWPORTS = {
    "responsive": None,
    "mobile": {"width": 390, "height": 844, "mobile": True},
    "tablet": {"width": 820, "height": 1180, "mobile": True},
}


def _pictures_dir():
    home = os.environ.get("USERPROFILE") or os.path.expanduser("~")
    return os.path.join(home, "Pictures", "Ornel")


def _default_storage():
    data_dir = os.environ.get("ORNEL_DATA_DIR") or os.environ.get("AUTOMOUSE_DATA_DIR")
    if not data_dir:
        local = os.environ.get("LOCALAPPDATA")
        if local and os.path.isdir(local):
            data_dir = os.path.join(local, "Ornel")
        else:
            data_dir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    return os.path.join(os.path.abspath(data_dir), "app_browser_webview")


def _free_port():
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.bind(("127.0.0.1", 0))
        return sock.getsockname()[1]


class AppBrowserError(RuntimeError):
    def __init__(self, code, message):
        super().__init__(message)
        self.code = code
        self.message = message


# ── 창 프로세스 띄우기 ────────────────────────────────────────────────────────

class ProcessLauncher:
    """`Ornel.exe --app-browser-window`(소스 실행이면 `python main_app.py ...`)를 띄우고 HWND를 받는다."""

    def launch(self, port, storage):
        env = dict(os.environ)
        # 가려짐 판단을 끈다. Ornel 창 안에 끼워진 브라우저를 Edge가 "다른 창에 가려졌다"고 잘못 보고
        # 그리기를 초당 1.3장으로 줄였다(실측). 그러면 페이지가 멈춘 듯 보이고, Playwright의 클릭은
        # "대상이 움직이지 않는지" 확인하다 시간이 다 된다(50번 중 50번 실패). 두 설정 모두 필요했다.
        env["WEBVIEW2_ADDITIONAL_BROWSER_ARGUMENTS"] = (
            f"--remote-debugging-port={port} --disable-features=CalculateNativeWinOcclusion"
            " --disable-backgrounding-occluded-windows")
        if getattr(sys, "frozen", False):
            cmd = [sys.executable, "--app-browser-window", str(os.getpid()), storage]
        else:
            main_app = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "main_app.py")
            cmd = [sys.executable, main_app, "--app-browser-window", str(os.getpid()), storage]
        # 표준 입력은 명령 통로다(app_browser_window._serve_commands) - 지금은 "데이터 지우기"뿐이다.
        proc = subprocess.Popen(
            cmd, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, stdin=subprocess.PIPE,
            env=env, text=True, encoding="utf-8", creationflags=0x08000000)  # CREATE_NO_WINDOW
        box = {}
        reader = threading.Thread(target=lambda: box.setdefault("line", proc.stdout.readline()), daemon=True)
        reader.start()
        reader.join(START_TIMEOUT_SECONDS)
        line = (box.get("line") or "").strip()
        try:
            data = json.loads(line) if line else {}
        except ValueError:
            data = {}
        if not data.get("hwnd"):
            proc.kill()
            detail = data.get("error") or "창이 제시간에 표시되지 않았습니다"
            raise AppBrowserError("start_failed", f"RUNNIVE 앱 브라우저를 켜지 못했습니다: {detail}")
        # 첫 줄 뒤에 나오는 출력도 계속 비워 준다 - 아무도 안 읽는 통로가 차면 창 프로세스가 멈춘다.
        # 그중 명령의 답(JSON)은 command()가 받아 가도록 모아 둔다.
        proc.ornel_replies = queue.Queue()

        def pump():
            for out in proc.stdout:
                try:
                    proc.ornel_replies.put(json.loads(out))
                except ValueError:
                    pass
        threading.Thread(target=pump, daemon=True).start()
        return proc, int(data["hwnd"])

    def command(self, proc, name, timeout=90.0, **args):
        """창 프로세스에 명령 하나를 보내고 답을 기다린다(args는 명령에 함께 보낸다)."""
        replies = getattr(proc, "ornel_replies", None)
        if replies is None or proc.stdin is None:
            raise AppBrowserError("unsupported", "이 브라우저 창은 명령을 받을 수 없습니다. 브라우저를 껐다 켜 주세요.")
        command_id = os.urandom(4).hex()
        try:
            proc.stdin.write(json.dumps({**args, "id": command_id, "cmd": name}, ensure_ascii=False) + "\n")
            proc.stdin.flush()
        except (OSError, ValueError) as exc:
            raise AppBrowserError("closed", "RUNNIVE 앱 브라우저가 닫혀 있습니다.") from exc
        deadline = time.monotonic() + timeout
        while True:
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                raise AppBrowserError("timeout", "RUNNIVE 앱 브라우저가 응답하지 않습니다.")
            try:
                reply = replies.get(timeout=min(remaining, 0.5))
            except queue.Empty:
                if proc.poll() is not None:
                    raise AppBrowserError("closed", "RUNNIVE 앱 브라우저가 도중에 닫혔습니다.")
                continue
            if reply.get("id") == command_id:
                return reply


# ── Win32: 창 붙이기·떼기·옮기기 ──────────────────────────────────────────────

class Win32Windows:
    GWL_STYLE = -16
    WS_CHILD, WS_POPUP, WS_CAPTION = 0x40000000, 0x80000000, 0x00C00000
    WS_THICKFRAME, WS_SYSMENU, WS_MINIMIZEBOX, WS_MAXIMIZEBOX = 0x00040000, 0x00080000, 0x00020000, 0x00010000
    SWP_NOSIZE, SWP_NOMOVE, SWP_NOACTIVATE, SWP_FRAMECHANGED, SWP_SHOWWINDOW = 0x1, 0x2, 0x10, 0x20, 0x40
    SW_HIDE, SW_SHOWNA, SW_RESTORE = 0, 8, 9

    def __init__(self):
        u = ctypes.WinDLL("user32", use_last_error=True)
        u.SetParent.restype = wt.HWND
        u.SetParent.argtypes = [wt.HWND, wt.HWND]
        u.GetWindowLongPtrW.restype = ctypes.c_ssize_t
        u.GetWindowLongPtrW.argtypes = [wt.HWND, ctypes.c_int]
        u.SetWindowLongPtrW.restype = ctypes.c_ssize_t
        u.SetWindowLongPtrW.argtypes = [wt.HWND, ctypes.c_int, ctypes.c_ssize_t]
        u.SetWindowPos.argtypes = [wt.HWND, wt.HWND, ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int, wt.UINT]
        u.ShowWindow.argtypes = [wt.HWND, ctypes.c_int]
        u.IsWindow.argtypes = [wt.HWND]
        u.IsIconic.argtypes = [wt.HWND]
        u.GetWindowRect.argtypes = [wt.HWND, ctypes.POINTER(wt.RECT)]
        u.SetForegroundWindow.argtypes = [wt.HWND]
        self.u = u

    def is_window(self, hwnd):
        return bool(hwnd) and bool(self.u.IsWindow(hwnd))

    def is_minimized(self, hwnd):
        return bool(hwnd) and bool(self.u.IsIconic(hwnd))

    def embed(self, child, host):
        """보통 창 → host의 자식 창. 원래 모양(style)을 돌려준다(떼어 낼 때 되돌리려고)."""
        style = self.u.GetWindowLongPtrW(child, self.GWL_STYLE)
        frame = (self.WS_POPUP | self.WS_CAPTION | self.WS_THICKFRAME | self.WS_SYSMENU
                 | self.WS_MINIMIZEBOX | self.WS_MAXIMIZEBOX)
        self.u.ShowWindow(child, self.SW_HIDE)
        self.u.SetWindowLongPtrW(child, self.GWL_STYLE, (style & ~frame) | self.WS_CHILD)
        self.u.SetParent(child, host)
        return style

    def detach(self, child, style, near=None):
        """자식 창 → 보통 창. near(본창)가 있으면 그 옆에, 없으면 화면 왼쪽 위 근처에 둔다."""
        self.u.SetParent(child, None)
        if style:
            self.u.SetWindowLongPtrW(child, self.GWL_STYLE, style & ~self.WS_CHILD)
        x, y, w, h = 120, 120, 1100, 760
        if near and self.is_window(near):
            r = wt.RECT()
            self.u.GetWindowRect(near, ctypes.byref(r))
            x, y = r.left + 48, r.top + 48
            w, h = max(720, r.right - r.left - 96), max(480, r.bottom - r.top - 96)
        self.u.SetWindowPos(child, None, x, y, w, h, self.SWP_FRAMECHANGED | self.SWP_SHOWWINDOW)
        self.u.ShowWindow(child, self.SW_RESTORE)

    def place(self, child, x, y, w, h):
        # HWND_TOP(0): 본창의 WebView2 칸보다 위에 둔다(안 그러면 Ornel 화면 뒤에 깔린다).
        self.u.SetWindowPos(child, 0, int(x), int(y), max(1, int(w)), max(1, int(h)),
                            self.SWP_NOACTIVATE | self.SWP_SHOWWINDOW)

    def hide(self, child):
        """숨긴다 - 단, **감추지(SW_HIDE) 않고 본창 밖으로 옮긴다.** 감춘 창은 Edge가 그리기를 멈춰서,
        사용자가 다른 탭을 보는 동안 매크로가 이 브라우저를 누르면 클릭이 실패한다(Playwright는 대상이
        그려지고 멈춰 있는지 확인한 뒤 누른다). 자식 창이라 본창 밖은 잘려서 보이지 않는다."""
        r = wt.RECT()
        self.u.GetWindowRect(child, ctypes.byref(r))
        w, h = max(1, r.right - r.left), max(1, r.bottom - r.top)
        self.u.SetWindowPos(child, 0, -w - 400, -h - 400, w, h, self.SWP_NOACTIVATE | self.SWP_SHOWWINDOW)

    def bring_front(self, child):
        self.u.ShowWindow(child, self.SW_RESTORE)
        self.u.SetForegroundWindow(child)


class _PageRunner(ManagedBrowserRunner):
    """관리형 브라우저와 **같은 동작·같은 규칙**을 이미 붙어 있는 페이지에서 쓴다."""

    def __init__(self, page):
        self._page_obj = page

    def _page(self):
        return self._page_obj

    _live_page = _page


# ── 앱 브라우저 ──────────────────────────────────────────────────────────────

class AppBrowser:
    def __init__(self, profile_dir=None, launcher=None, connector=None, windows=None,
                 host_hwnd_provider=None):
        self._storage = profile_dir or _default_storage()
        self._launcher = launcher or ProcessLauncher()
        self._connector = connector          # (port) -> (cdp_browser, page). 시험에서 바꿔 끼운다.
        self._win = windows or Win32Windows()
        self.host_hwnd_provider = host_hwnd_provider
        # ⚙️ 설정 → 실행 → RUNNIVE 브라우저 쓰기(2026-11-29 보안 점검 3번). 이 브라우저는 조종 통로(디버깅 포트)를
        # 이 PC의 127.0.0.1에 연다 - 같은 PC의 **다른 Windows 계정** 프로그램도 붙어 로그인된 사이트를 쓰거나 쿠키를 꺼낼 수
        # 있다(포트에는 잠금이 없다). 공용 PC에서는 꺼 두게 한다. 끄면 창을 띄우지 않는다 = 통로를 열지 않는다.
        self.enabled = True
        self._pool = ThreadPoolExecutor(max_workers=1, thread_name_prefix="ornel-app-browser")
        self._lock = threading.RLock()
        # 창 쪽 상태(어느 스레드에서든 _lock 안에서)
        self._proc = None
        self._hwnd = None
        self._mode = "embedded"
        self._embedded_now = False
        self._orig_style = None
        self._placement = None               # (x, y, w, h) 본창 기준 물리 픽셀
        self._visible = False
        self._status = {"url": "", "title": "", "error": ""}
        # 매크로(실행·리허설)가 이 브라우저를 쓴 횟수. 화면은 이 수가 늘면 닫혀 있던 🌐 패널을 연다 -
        # 안 그러면 매크로가 보이지 않는 곳에서 페이지를 움직인다.
        self._macro_uses = 0
        # 브라우저 조종 쪽 상태(일꾼 스레드만)
        self._pw = None
        self._cdp = None
        self._page_obj = None
        self._runner = None                  # 지금 매크로 액션을 하는 중이면 그 실행기(_on_dialog)
        self._leave_dialog = False           # 사람이 연 페이지를 기다리는 중 - 확인 창이 뜨면 닫지 않는다
        self._last_op = None                 # 앞 매크로 액션의 동작(실행기를 액션마다 새로 만들어 여기 적어 둔다)
        self._open_dialog = None             # 사람이 답하게 둔 확인 창
        self.on_note = None                  # 매크로 중 페이지가 한 일을 알리는 곳(엔진이 채운다)
        self._session = None                 # 페이지의 CDP 통로(화면 크기·데이터 삭제·링크 스크립트)
        self._links_script_id = None
        # ⋮ 메뉴 설정(서버가 앱 설정에서 채운다)
        self.links_here = True
        # 로그인 유지 - True "계속", False "Ornel 끌 때까지". 서버가 앱 설정에서 채운다(keep_cookies 참고).
        self._keep_cookies = True
        self.log = None                      # (메시지) -> None. 서버가 실행 로그(진단 로그)로 잇는다.
        self._viewport = "responsive"

    # ── 창 ─────────────────────────────────────────────────────────────────
    def _host(self):
        try:
            host = self.host_hwnd_provider() if self.host_hwnd_provider else None
        except Exception:
            host = None
        return host if host and self._win.is_window(host) else None

    def _alive(self):
        with self._lock:
            return (self._proc is not None and self._proc.poll() is None
                    and self._win.is_window(self._hwnd))

    def _apply_window_state(self):
        """지금 모드·칸 위치·보이기를 실제 창에 맞춘다. 어느 스레드에서 불러도 된다."""
        with self._lock:
            if not (self._proc is not None and self._proc.poll() is None and self._win.is_window(self._hwnd)):
                return
            host = self._host()
            if self._mode == "embedded" and host:
                if not self._embedded_now:
                    self._orig_style = self._win.embed(self._hwnd, host)
                    self._embedded_now = True
                if (self._visible and self._placement and self._placement[2] > 20 and self._placement[3] > 20
                        and not self._win.is_minimized(host)):
                    self._win.place(self._hwnd, *self._placement)
                else:
                    self._win.hide(self._hwnd)
            elif self._embedded_now or self._orig_style is None:
                # 창 모드로 가거나(붙어 있다 떼기), 처음 켰는데 붙일 본창이 없을 때(화면 밖에서 데려오기)
                self._win.detach(self._hwnd, self._orig_style, near=host)
                self._embedded_now = False
                self._orig_style = self._orig_style or 0

    def _kill_process(self):
        with self._lock:
            proc, self._proc, self._hwnd = self._proc, None, None
            self._embedded_now = False
            self._orig_style = None
        if proc is not None and proc.poll() is None:
            proc.kill()

    # ── 일꾼 스레드 ─────────────────────────────────────────────────────────
    def _call(self, fn, timeout=CALL_TIMEOUT_SECONDS, should_continue=None):
        future = self._pool.submit(fn)
        deadline = time.monotonic() + timeout
        while True:
            # 기다림이 끝났는지는 done()으로 본다. result(timeout=)의 "아직 안 끝남"(FutureTimeout)은
            # 파이썬 3.11부터 내장 TimeoutError와 **같은 것**이라, 일 자체가 TimeoutError로 끝나면
            # ("대상이 3초 안에 나타나지 않았습니다") 아직 도는 줄 알고 이 자리의 상한(수십 초)까지 기다렸다.
            futures_wait([future], timeout=0.1)
            if future.done():
                return future.result()
            if should_continue is not None:
                began = time.monotonic()
                if not should_continue():
                    raise AppBrowserError("stopped", "매크로가 정지되어 브라우저 작업을 기다리지 않습니다.")
                deadline += time.monotonic() - began     # 일시정지로 붙잡혀 있던 동안은 세지 않는다(라운드 7)
            if time.monotonic() >= deadline:
                raise AppBrowserError("timeout", "RUNNIVE 앱 브라우저가 응답하지 않습니다.")

    def _drop_connection(self):
        self._session, self._links_script_id = None, None
        cdp, self._cdp, self._page_obj = self._cdp, None, None
        if cdp is not None:
            try:
                cdp.close()   # CDP로 붙은 것은 연결만 끊는다(창은 안 닫힌다)
            except Exception:
                pass

    def _connect(self, port):
        if self._connector is not None:
            return self._connector(port)
        if self._pw is None:
            try:
                from playwright.sync_api import sync_playwright
            except ImportError as exc:
                raise AppBrowserError(
                    "start_failed", "RUNNIVE 앱 브라우저를 켤 수 없습니다 — 필요한 부품(Playwright)이 설치되어 있지 않습니다.") from exc
            self._pw = sync_playwright().start()
        deadline = time.monotonic() + START_TIMEOUT_SECONDS
        last = None
        while time.monotonic() < deadline:
            try:
                cdp = self._pw.chromium.connect_over_cdp(f"http://127.0.0.1:{port}", timeout=5000)
                for ctx in cdp.contexts:
                    if ctx.pages:
                        return cdp, ctx.pages[0]
                cdp.close()
            except Exception as exc:
                last = exc
            time.sleep(0.2)
        raise AppBrowserError("start_failed", f"RUNNIVE 앱 브라우저에 연결하지 못했습니다: {last}")

    def _page(self):
        """일꾼 스레드 안에서만 부른다. 창이 없으면 띄우고 붙는다."""
        if self._page_obj is not None and self._alive():
            if self._runner is None:
                self._close_open_dialog()
            return self._page_obj
        self._drop_connection()
        self._kill_process()
        if not self.enabled:
            raise AppBrowserError(
                "app_browser_disabled",
                "RUNNIVE 브라우저를 꺼 두었습니다. ⚙️ 설정 → 실행 → RUNNIVE 브라우저에서 켜세요.")
        port = _free_port()
        try:
            proc, hwnd = self._launcher.launch(port, self._storage)
        except AppBrowserError as exc:
            with self._lock:
                self._status["error"] = exc.message
            raise
        with self._lock:
            self._proc, self._hwnd = proc, hwnd
            self._embedded_now, self._orig_style = False, None
        self._apply_window_state()
        try:
            self._cdp, self._page_obj = self._connect(port)
        except Exception:
            self._kill_process()
            raise
        try:
            self._page_obj.on("dialog", self._on_dialog)
        except AttributeError:
            pass                             # 시험용 가짜 페이지
        self._viewport = "responsive"
        self._apply_links_here()
        self._settle_session_data()
        self._refresh_status(self._page_obj)
        return self._page_obj

    # ── 사이트의 확인 창 ─────────────────────────────────────────────────────
    # 듣는 곳이 없으면 Playwright가 뜨자마자 취소해서, 사람이 패널에서 '삭제'를 눌러도 끝낼 수 없었다. 사람이 페이지를
    # 쓰다 뜬 창은 그대로 둔다 - 사람이 답한다. 매크로 액션 중이거나 패널의 다른 일을 해야 하면 취소한다.
    def _on_dialog(self, dialog):
        if self._runner is not None:
            self._runner._on_dialog(dialog)
            return
        if self._leave_dialog and dialog.type != "beforeunload":
            self._open_dialog = dialog
            return
        try:
            dialog.accept() if dialog.type == "beforeunload" else dialog.dismiss()
        except Exception:
            pass                             # 사람이 이미 답했다

    def _close_open_dialog(self):
        """열린 채 둔 확인 창을 취소한다 - 떠 있으면 페이지가 멈춰 있어 제목 읽기·이동이 끝나지 않는다."""
        dialog, self._open_dialog = self._open_dialog, None
        if dialog is not None:
            self._on_dialog(dialog)
        try:
            self._page_obj.wait_for_timeout(1)     # 쉬는 동안 밀린 신호를 받는다 → _on_dialog
        except Exception:
            pass

    def _human_go(self, page, method, **args):
        """사람이 시킨 이동. 여는 중에 사이트가 확인 창을 띄우면 그대로 두고 돌아온다."""
        impl_args = {("waitUntil" if k == "wait_until" else k): v for k, v in args.items()}
        self._leave_dialog = True
        try:
            open_until_dialog(page, lambda: getattr(page, method)(**args),
                              lambda: getattr(page._impl_obj, method)(**impl_args),
                              lambda: self._open_dialog is not None)
        finally:
            self._leave_dialog = False

    # ── "로그인 유지: Ornel 끌 때까지" ────────────────────────────────────────────
    # 브라우저를 닫을 때(앱 종료 포함) WebView2 공식 기능으로 **사이트 세션 데이터만** 지운다 -
    # 쿠키와 사이트 저장소(localStorage·IndexedDB·캐시 저장소·서비스 워커 등). 방문 기록·자동 완성·
    # 설정은 그대로 둔다(그건 "브라우저 데이터 지우기"의 몫). 지울 것이 남아 있을 수 있는 동안에는 저장 폴더에
    # 표시 파일을 두고, 다 지운 뒤에 없앤다 - 지우다 실패하거나 Ornel이 갑자기 꺼지면 다음에 켤 때
    # 사이트를 열기 전에 먼저 지운다.
    @property
    def keep_cookies(self):
        return self._keep_cookies

    @keep_cookies.setter
    def keep_cookies(self, value):
        self._keep_cookies = bool(value)
        if self._keep_cookies:
            self._set_session_marker(False)   # "계속"을 골랐다 - 남은 지우기 예약도 거둔다
        elif self._alive():
            self._set_session_marker(True)

    def _session_marker(self):
        return os.path.join(self._storage, SESSION_MARKER)

    def _set_session_marker(self, on):
        path = self._session_marker()
        try:
            if on:
                os.makedirs(self._storage, exist_ok=True)
                with open(path, "w", encoding="utf-8") as f:
                    f.write("RUNNIVE 끌 때까지: 다음에 켤 때 사이트 세션 데이터를 먼저 삭제한다\n")
            elif os.path.exists(path):
                os.remove(path)
        except OSError as exc:
            self._log(f"로그인 유지 표시 파일을 수정하지 못했습니다: {exc}")

    def _log(self, message):
        text = f"🌐 RUNNIVE 브라우저: {message}"
        try:
            if self.log is not None:
                self.log(text)
                return
        except Exception:
            pass
        print(f"[Ornel] {text}")

    def _clear_site_session(self):
        """사이트 세션 데이터를 지운다(창 프로세스가 살아 있을 때). 성공하면 True."""
        with self._lock:
            proc = self._proc
        if proc is None or not self._alive():
            return False
        try:
            reply = self._launcher.command(proc, "clear-browsing-data", kinds="site-session",
                                           timeout=SESSION_CLEAR_TIMEOUT_SECONDS)
        except Exception as exc:
            self._log(f"로그인·사이트 세션 정보를 삭제하지 못했습니다(다음에 켤 때 다시 삭제합니다): {exc}")
            return False
        if not reply.get("ok"):
            self._log(f"로그인·사이트 세션 정보를 삭제하지 못했습니다(다음에 켤 때 다시 삭제합니다): "
                      f"{reply.get('error') or '알 수 없는 오류'}")
            return False
        self._set_session_marker(False)
        return True

    def _settle_session_data(self):
        """막 켠 브라우저에서: 지난번에 못 지운 세션 데이터가 있으면 먼저 지우고, "Ornel 끌 때까지"면
        이번 실행에서 생길 데이터를 위해 표시를 단다."""
        if os.path.exists(self._session_marker()):
            self._clear_site_session()
        if not self._keep_cookies:
            self._set_session_marker(True)

    def _cdp_session(self):
        """페이지의 CDP 통로. 일꾼 스레드에서만."""
        if self._session is None:
            page = self._page_obj
            self._session = page.context.new_cdp_session(page)
        return self._session

    def _apply_links_here(self):
        try:
            session = self._cdp_session()
            if self.links_here and self._links_script_id is None:
                self._links_script_id = session.send(
                    "Page.addScriptToEvaluateOnNewDocument", {"source": _LINKS_HERE_SCRIPT})["identifier"]
                session.send("Runtime.evaluate", {"expression": _LINKS_HERE_SCRIPT})
            elif not self.links_here and self._links_script_id is not None:
                session.send("Page.removeScriptToEvaluateOnNewDocument",
                             {"identifier": self._links_script_id})
                self._links_script_id = None
        except Exception:
            pass   # 시험용 가짜 페이지나 오래된 런타임 - 링크 처리가 없어도 브라우저는 쓸 수 있다

    def _refresh_status(self, page):
        try:
            title = page.title() if self._open_dialog is None else ""     # 확인 창이 떠 있으면 답할 때까지 안 돌아온다
        except Exception:
            title = ""
        with self._lock:
            self._status.update(url=getattr(page, "url", "") or "", title=title or "", error="")

    # ── 화면 쪽에서 부르는 것 ────────────────────────────────────────────────
    def embedded_window(self):
        """본창 안에 끼워 보이는 중인 브라우저 창(없으면 None). 이 칸을 누르는 것은 Ornel 창을 누르는 것이 아니다."""
        with self._lock:
            if self._hwnd and self._embedded_now and self._visible:
                return self._hwnd
        return None

    def status(self):
        with self._lock:
            open_ = self._proc is not None and self._proc.poll() is None and self._win.is_window(self._hwnd)
            return {"open": open_, "mode": self._mode,
                    "embedded": open_ and self._embedded_now,
                    "embed_available": self._host() is not None,
                    "viewport": self._viewport,
                    "macro_uses": self._macro_uses,
                    "enabled": bool(self.enabled),
                    **self._status}

    def _note_macro_use(self):
        with self._lock:
            self._macro_uses += 1

    def open(self, url=""):
        def work():
            page = self._page()
            if url:
                self._human_go(page, "goto", url=url, wait_until="domcontentloaded", timeout=15000)
            self._refresh_status(page)
            return self.status()
        return self._call(work, timeout=START_TIMEOUT_SECONDS + CALL_TIMEOUT_SECONDS)

    def close(self, clear_session=True):
        # "Ornel 끌 때까지"면 창을 끄기 **전에**(WebView2가 살아 있을 때) 세션 데이터를 지운다.
        if clear_session and not self._keep_cookies:
            self._clear_site_session()

        def work():
            self._drop_connection()
            self._kill_process()
            with self._lock:
                self._status.update(url="", title="")
            return self.status()
        return self._call(work)

    def open_local_file(self, uri):
        """사람이 🌐 패널의 '파일 열기'로 고른 HTML을 연다. 창은 file:// 이동을 막으므로(app_browser_window.navigation_allowed)
        그 주소 하나를 먼저 허락하게 한 뒤 간다 - 매크로·조종 통로는 이 길을 쓰지 못한다."""
        def work():
            page = self._page()
            with self._lock:
                proc = self._proc
            reply = self._launcher.command(proc, "allow-file", timeout=10.0, uri=str(uri))
            if not reply.get("ok"):
                raise AppBrowserError("open_failed", f"파일을 열지 못했습니다: {reply.get('error') or '알 수 없는 오류'}")
            self._human_go(page, "goto", url=str(uri), wait_until="domcontentloaded", timeout=15000)
            self._refresh_status(page)
            return self.status()
        return self._call(work, timeout=START_TIMEOUT_SECONDS + CALL_TIMEOUT_SECONDS)

    def navigate(self, action, url=""):
        def work():
            page = self._page()
            if action == "goto":
                target = str(url or "").strip()
                if not target:
                    raise AppBrowserError("empty_url", "이동할 주소를 입력해 주세요.")
                if "://" not in target and not target.startswith(("about:", "data:")):
                    target = "https://" + target
                self._human_go(page, "goto", url=target, wait_until="domcontentloaded", timeout=15000)
            elif action == "back":
                self._human_go(page, "go_back", timeout=10000)
            elif action == "forward":
                self._human_go(page, "go_forward", timeout=10000)
            elif action == "reload":
                self._human_go(page, "reload", timeout=15000)
            else:
                raise AppBrowserError("bad_action", f"알 수 없는 이동입니다: {action}")
            self._refresh_status(page)
            return self.status()
        return self._call(work, timeout=START_TIMEOUT_SECONDS + CALL_TIMEOUT_SECONDS)

    def set_mode(self, mode):
        """"Ornel 안에 붙이기" ↔ "창으로 분리". 켜 둔 채로 바꾼다(페이지·로그인 그대로)."""
        if mode not in MODES:
            raise AppBrowserError("bad_mode", f"알 수 없는 앱 브라우저 방식입니다: {mode}")
        with self._lock:
            self._mode = mode
            self._apply_window_state()
            if mode == "window" and self._win.is_window(self._hwnd):
                self._win.bring_front(self._hwnd)
        return self.status()

    def place(self, x, y, w, h, visible):
        """화면의 칸 위치(본창 기준 물리 픽셀)와 보일지 여부. 붙어 있을 때만 뜻이 있다."""
        with self._lock:
            self._placement = (int(x), int(y), int(w), int(h))
            self._visible = bool(visible)
            if self._embedded_now:
                self._apply_window_state()
        return {"embedded": self._embedded_now}

    def bring_to_front(self):
        with self._lock:
            if self._win.is_window(self._hwnd) and not self._embedded_now:
                self._win.bring_front(self._hwnd)

    # ── ⋮ 메뉴 ───────────────────────────────────────────────────────────
    def current_url(self):
        with self._lock:
            return self._status.get("url") or ""

    def screenshot(self, folder=None):
        """지금 페이지를 그림으로 저장하고 경로를 돌려준다(사진\\Ornel 폴더)."""
        folder = folder or _pictures_dir()

        def work():
            if not self._alive():
                raise AppBrowserError("not_open", "브라우저가 꺼져 있습니다.")
            os.makedirs(folder, exist_ok=True)
            path = os.path.join(folder, time.strftime("앱브라우저_%Y%m%d_%H%M%S.png"))
            self._page().screenshot(path=path)
            return path
        return self._call(work)

    def set_viewport(self, preset):
        if preset not in VIEWPORTS:
            raise AppBrowserError("bad_viewport", f"알 수 없는 화면 크기입니다: {preset}")

        def work():
            self._page()
            session = self._cdp_session()
            size = VIEWPORTS[preset]
            if size is None:
                session.send("Emulation.clearDeviceMetricsOverride")
                session.send("Emulation.setTouchEmulationEnabled", {"enabled": False})
            else:
                session.send("Emulation.setDeviceMetricsOverride", {
                    "width": size["width"], "height": size["height"], "deviceScaleFactor": 0,
                    "mobile": size["mobile"]})
                session.send("Emulation.setTouchEmulationEnabled", {"enabled": True})
            self._viewport = preset
            return self.status()
        return self._call(work)

    def set_links_here(self, enabled):
        self.links_here = bool(enabled)

        def work():
            if self._page_obj is not None and self._alive():
                self._close_open_dialog()
                self._apply_links_here()
        try:
            self._call(work)
        except Exception:
            pass

    def clear_data(self):
        """🧹 이 브라우저 전용 프로필의 로그인·사이트 데이터를 **전부** 지운다.

        WebView2 공식 기능(Profile.ClearBrowsingDataAsync, app_browser_window._clear_browsing_data)을
        창 프로세스에 시킨다. 예전에는 Playwright(CDP)로 쿠키·캐시와 **지금 보던 사이트 하나**의 저장소만
        지웠다 - 다른 사이트의 localStorage에 남은 로그인은 그대로였다. 평소 Edge·Chrome과 Ornel의 다른
        데이터는 다른 폴더라 건드리지 않는다.

        꺼져 있으면 잠깐 켜서 지우고 다시 끈다. 켜져 있었으면 보던 페이지를 새로 읽어 로그아웃된 모습을
        바로 보여 준다."""
        was_open = self._alive()
        self._call(lambda: bool(self._page()), timeout=START_TIMEOUT_SECONDS + CALL_TIMEOUT_SECONDS)
        with self._lock:
            proc = self._proc
        reply = self._launcher.command(proc, "clear-browsing-data")
        if not reply.get("ok"):
            raise AppBrowserError("clear_failed", f"브라우저 데이터를 삭제하지 못했습니다: {reply.get('error') or '알 수 없는 오류'}")
        if not was_open:
            return self.close(clear_session=False)   # 방금 전부 지웠다

        def reload():
            page = self._page()
            if str(page.url or "").startswith(("http://", "https://")):
                try:
                    page.reload(wait_until="domcontentloaded", timeout=15000)
                except Exception:
                    pass   # 지우기는 끝났다 - 사이트가 늦게 뜨는 것까지 실패로 알리지 않는다
            self._refresh_status(page)
            return self.status()
        return self._call(reload)

    # ── 매크로 엔진이 부르는 것 ──────────────────────────────────────────────
    def run(self, *, op, target_kind=None, target_value=None, target_role=None,
            value="", url="", timeout=10.0, should_continue=None):
        """관리형 브라우저와 **같은 동작·같은 규칙**(ManagedBrowserRunner.run)을 이 브라우저에서."""
        self._note_macro_use()

        def work():
            page = self._page()
            with self._macro_dialogs(page) as runner:
                result = runner.run(
                    op=op, target_kind=target_kind, target_value=target_value,
                    target_role=target_role, value=value, url=url, timeout=timeout,
                    should_continue=should_continue)
                self._refresh_status(page)
            return result
        return self._call(work, timeout=float(timeout) + START_TIMEOUT_SECONDS + CALL_TIMEOUT_SECONDS,
                          should_continue=should_continue)

    @contextmanager
    def _macro_dialogs(self, page):
        """이 안에서 뜨는 사이트의 창은 매크로 액션의 것이다(취소하고 알린다)."""
        runner = _PageRunner(page)
        runner.on_note = self.on_note
        runner._last_op = self._last_op
        self._runner = runner
        try:
            dialog, self._open_dialog = self._open_dialog, None
            if dialog is not None:
                runner._between = True             # 액션 전에 떠 있던 창
                try:
                    runner._on_dialog(dialog)
                finally:
                    runner._between = False
            yield runner
        finally:
            self._last_op = runner._last_op
            self._runner = None

    def login_state(self):
        """지금 페이지가 로그인 화면처럼 보이나(managed_browser.login_state). 꺼져 있으면 켜지 않고 None."""
        from .managed_browser import login_state

        def work():
            page = self._page_obj
            return login_state(page) if page is not None and self._alive() else None
        try:
            return self._call(work, timeout=5)
        except Exception:
            return None

    def highlight(self, *, target_kind, target_value, target_role=None, op="click",
                  timeout=10.0, should_continue=None):
        """리허설(조회·이동만 실제로)에서 "여기를 누를 예정"을 페이지에 표시한다. 누르지는 않는다.

        대상은 **실제 실행과 같은 규칙으로** 기다린다(ManagedBrowserRunner.preview - 같은 제한 시간
        동안 나타나기를 기다리고, 딱 하나인지, 눌리거나 입력할 수 있는 상태인지). 못 찾으면 실제
        실행과 같은 예외를 그대로 올린다. 찾으면 1을 돌려준다.

        Playwright의 locator.highlight()는 쓰지 않는다 - `getByRole('button', ...)` 같은 개발자용
        글자가 붙고 오래 남는다. 대신 대상 위에 테두리와 한국어 이름표를 잠깐 얹는다."""
        label = "리허설: 여기에 입력할 예정" if op == "fill" else "리허설: 여기를 누를 예정"
        self._note_macro_use()

        def work():
            with self._macro_dialogs(self._page()) as runner:
                locator = runner.preview(
                    op=op, target_kind=target_kind, target_value=target_value, target_role=target_role,
                    timeout=timeout, should_continue=should_continue)
                locator.scroll_into_view_if_needed(timeout=3000)
                locator.evaluate(_MARK_SCRIPT, label)
            return 1
        return self._call(work, timeout=float(timeout) + START_TIMEOUT_SECONDS + CALL_TIMEOUT_SECONDS,
                          should_continue=should_continue)

    def shutdown(self):
        try:
            self.close()   # "Ornel 끌 때까지"면 여기서 세션 데이터를 지운 뒤 창을 끈다
        except Exception:
            self._kill_process()

        def stop_driver():
            pw, self._pw = self._pw, None
            if pw is not None:
                try:
                    pw.stop()
                except Exception:
                    pass
        try:
            self._pool.submit(stop_driver).result(timeout=5)
        except Exception:
            pass
        self._pool.shutdown(wait=False, cancel_futures=True)


__all__ = ["AppBrowser", "AppBrowserError", "READ_ONLY_OPS", "REHEARSAL_MODES", "MODES", "OPS"]
