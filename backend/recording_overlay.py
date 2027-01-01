# SPDX-FileCopyrightText: 2026 ORNel
# SPDX-License-Identifier: GPL-3.0-only
import tkinter as tk
import threading
import ctypes

from backend.tk_inbox import TkInbox
from backend.native_text import tr

class RecordingOverlay:
    # 창이 뜨기를 기다리는 시간. 안내문 맨 앞의 🔴 때문에 Tk가 새 창마다 이모지 대체 글꼴을
    # 찾느라 1초 가까이 쓴다(실측: 창 하나에 1.1~2.7초, PC가 바쁘면 더). 예전 2초 제한은 자주
    # 넘겨서, 그 녹화는 클릭 표시 없이 진행되고 늦게 뜬 안내문 창이 주인 없이 남았다.
    # 지금은 그 🔴/🔵를 원으로 그려(LEADING_DOTS) 그 비용이 없지만, 다른 이모지가 든 안내문과
    # 바쁜 PC를 위해 제한은 그대로 둔다.
    STARTUP_TIMEOUT = 6.0
    # 안내문 맨 앞에 붙는 동그라미 이모지와 그 색. 이것들은 글자 대신 원으로 그린다(_draw_prompt).
    # 둘 다 글자색(빨강)이다 - 예전에도 이모지가 글자색으로 칠해져 🔵도 빨간 원으로 보였다(보이는 모습 유지).
    LEADING_DOTS = {"🔴": "#ff3b30", "🔵": "#ff3b30"}

    def __init__(self, prompt_text="🔴 실시간 녹화 중 (종료하려면 F8 키를 누르세요)"):
        self.prompt_text = prompt_text
        self.root = None
        self.canvas = None
        self.origin = (0, 0)
        self.is_running = False
        self.action_count = 0
        self._ready_event = threading.Event()
        self._startup_error = None
        self._abandoned = False
        self._state_lock = threading.Lock()
        self._inbox = TkInbox()          # 다른 스레드는 Tk를 직접 부르지 않고 여기에 넣는다(tk_inbox.py)
        self.thread = threading.Thread(target=self._run, daemon=True)
        self.thread.start()
        if not self._ready_event.wait(timeout=self.STARTUP_TIMEOUT):
            with self._state_lock:
                if not self._ready_event.is_set():
                    # **포기했다고 적어 두고 나간다.** 예전에는 그냥 예외만 던져서, 호출한 쪽은
                    # "오버레이 없음"으로 넘어가는데 Tk 스레드는 계속 돌아 조금 뒤 안내문 창을
                    # 띄웠다. 그 창은 아무도 붙잡고 있지 않아 녹화가 끝나도 **영영 안 닫혔다.**
                    # Tk 스레드는 준비를 마치는 순간 이 표시를 보고 창을 띄우지 않고 끝난다.
                    self._abandoned = True
                    raise RuntimeError("recording overlay startup timed out")
        if self._startup_error is not None:
            raise RuntimeError("recording overlay startup failed") from self._startup_error
        if not self.is_running:
            raise RuntimeError("recording overlay did not become ready")
        
    def _run(self):
        try:
            self._run_inner()
        except BaseException as e:
            self._startup_error = e
            self.is_running = False
        finally:
            self._ready_event.set()

    def _run_inner(self):
        self.root = tk.Tk()
        # 준비가 끝날 때까지 완전 투명으로 둔다 - 생성자가 기다리다 포기한 시작은 창이 보이지 않는다
        # (예전엔 아래 update()에서 이미 화면에 올라가, PC가 바쁘면 닫히기 전 몇 초 동안 보였다).
        # withdraw로 숨기면 창을 처음 그리는 일이 준비 신호 뒤로 밀려 시작이 약 70ms 늦어졌다(측정) -
        # 창은 예전처럼 일찍 올리고 투명도만 바꾼다.
        self.root.attributes("-alpha", 0.0)
        self.root.overrideredirect(True)
        self.root.attributes("-topmost", True)
        self.root.attributes("-transparentcolor", "black")
        self.root.configure(bg="black")
        
        self.root.update()
        hwnd = ctypes.windll.user32.GetParent(self.root.winfo_id())
        if not hwnd:
            hwnd = self.root.winfo_id()
            
        GWL_EXSTYLE = -20
        WS_EX_TRANSPARENT = 0x00000020
        WS_EX_LAYERED = 0x00080000
        WS_EX_NOACTIVATE = 0x08000000
        WS_EX_TOOLWINDOW = 0x00000080
        style = ctypes.windll.user32.GetWindowLongW(hwnd, GWL_EXSTYLE)
        ctypes.windll.user32.SetWindowLongW(hwnd, GWL_EXSTYLE, style | WS_EX_TRANSPARENT | WS_EX_LAYERED | WS_EX_NOACTIVATE | WS_EX_TOOLWINDOW)
        # 화면 캡처에서 뺀다 - 클릭 자리 그림(4차 점검 D8)에 앞서 찍은 녹화 표시가 찍히면 재생 때 안 맞는다.
        # (window_utils를 여기서 불러오지 않는다 - 공용 user32 함수의 argtypes를 바꿔 tk_inbox의 깨움이 틀어진다.)
        try:
            ctypes.WinDLL("user32").SetWindowDisplayAffinity(ctypes.c_void_p(hwnd), 0x00000011)   # WDA_EXCLUDEFROMCAPTURE
        except Exception:
            pass
        
        # **모든 모니터를 덮어야 한다.** winfo_screenwidth/height는 주 모니터 크기고
        # +0+0은 그 왼쪽 위다. 그런데 add_marker/draw_path가 받는 좌표는 전부 **화면
        # 절대 좌표**라(backend/server.py의 녹화 처리부가 마우스 훅의 x, y를 그대로
        # 넘긴다), 보조 모니터에서 찍은 클릭의 표시가 캔버스 밖으로 나가 **아무것도
        # 안 보였다**. 녹화 중에는 그 번호 표시가 "방금 것이 잡혔다"를 알리는 유일한
        # 수단이라, 사용자는 녹화가 고장 난 줄 안다.
        # backend/screen_capture.py의 ScreenCaptureTool과 backend/editor_overlay.py가
        # 같은 문제를 이미 이렇게 풀었다 - 같은 함수를 쓴다(세 벌로 두면 또 한쪽만 고친다).
        from backend.screen_capture import virtual_screen_rect
        rect = virtual_screen_rect()
        if rect:
            vx, vy, w, h = rect
        else:
            vx, vy = 0, 0
            w, h = self.root.winfo_screenwidth(), self.root.winfo_screenheight()
        self.origin = (vx, vy)
        self.root.geometry(f"{w}x{h}+{vx}+{vy}")
        
        self.canvas = tk.Canvas(self.root, width=w, height=h, bg="black", highlightthickness=0)
        self.canvas.pack()
        
        self.prompt_text_id = None
        self.prompt_rect_id = None
        self.prompt_dot_id = None
        self._draw_prompt()
        # 처음 그리기를 준비 신호 전에(아직 투명할 때) 끝낸다. 안 그러면 열자마자 닫을 때 닫기가 그 그리기를
        # 기다려 늦어졌다(실측: 바로 닫기 +13ms). 열기에 그만큼 붙지만 사용자는 다 그려진 창을 처음부터 본다.
        self.root.update()

        with self._state_lock:
            abandoned = self._abandoned
        if not abandoned:
            # 보이게 한 뒤에 준비를 알린다(알린 뒤에 하면 깨어나는 생성자와 겹쳐 시작이 늦어진다).
            self.root.attributes("-alpha", 1.0)
            with self._state_lock:
                abandoned = self._abandoned
                if not abandoned:
                    self.is_running = True
                    self._ready_event.set()
        if abandoned:
            # 생성자가 이미 기다리다 포기했다 - 주인 없는 창을 남기지 않고 끝낸다. 창은 위 update()로
            # 이미 화면에 올라가 있어서, 스레드가 끝나기만 기다리면 정리가 쓰레기 수거에 달린다 -
            # PC가 바쁘면 '실시간 녹화 중' 창이 한동안 남았다(부하 시험에서 재현). 만든 스레드에서 직접 닫는다.
            self._dispose_root()
            return
        self._scene_hwnd = ctypes.c_void_p(hwnd)
        self._scene_monitor = None
        try:
            self._inbox.run(self.root, hwnd)    # mainloop 대신 - 다른 스레드가 넘긴 일을 깨우는 메시지로 받는다
        finally:
            if self._scene_monitor:
                ctypes.windll.wtsapi32.WTSUnRegisterSessionNotification(self._scene_hwnd)
                ctypes.windll.comctl32.RemoveWindowSubclass(self._scene_hwnd, self._scene_monitor, 1)
                self._scene_monitor = None

    def _dispose_root(self):
        try:
            self.root.destroy()
        except tk.TclError:
            pass
        self.root = None

    def _post(self, fn):
        """Tk 스레드에 할 일을 넘긴다 - 이 스레드에서 Tk를 직접 부르지 않는다(이유: backend/tk_inbox.py)."""
        inbox = getattr(self, "_inbox", None)
        if inbox is None:            # Tk 없이 그리기만 시험하려고 만든 객체
            self.root.after(0, fn)
        else:
            inbox.post(fn)

    def _draw_prompt(self):
        if self.prompt_text_id:
            self.canvas.delete(self.prompt_text_id)
        if self.prompt_rect_id:
            self.canvas.delete(self.prompt_rect_id)
        if getattr(self, "prompt_dot_id", None):
            self.canvas.delete(self.prompt_dot_id)
        self.prompt_dot_id = None
            
        # 가상 화면 한가운데는 모니터 **사이 경계**라 안내문이 두 화면에 걸쳐 잘린다.
        # 주 모니터(화면 좌표 0,0에서 시작한다)의 가운데에 놓고 캔버스 좌표로 옮긴다.
        ox, oy = self.origin
        w = self.root.winfo_screenwidth()
        # 맨 앞의 🔴/🔵는 글자로 그리지 않고 같은 색 원으로 그린다. 이모지 글자 하나 때문에 Tk가 새 창마다
        # 대체 글꼴을 찾느라 0.8~0.9초를 썼다(실측: 이모지 없이 0.01초, Segoe UI Emoji로 따로 그려도 0.9초).
        text, dot = tr(self.prompt_text), None       # 🌐 안내문은 엔진이 한국어로 준다 - 그릴 때 화면 언어로
        for mark, color in self.LEADING_DOTS.items():
            if text.startswith(mark):
                text, dot = text[len(mark):].lstrip(), color
                break
        cx, cy = w // 2 - ox, 30 - oy
        if getattr(self, "scene_bounds", None):
            left, top, right, _ = self.scene_bounds
            cx, cy = (left + right) // 2 - ox, top + 30 - oy
        self.prompt_text_id = self.canvas.create_text(cx, cy, text=text, fill="#ff3b30", font=("Malgun Gothic", 16, "bold"))
        bbox = self.canvas.bbox(self.prompt_text_id)
        if bbox and dot:
            # 원과 글을 한 덩어리로 가운데에 둔다(예전 이모지+공백 자리와 같은 배치).
            d = max(8, round((bbox[3] - bbox[1]) * 0.7))
            gap = max(4, d // 2)
            left = cx - (d + gap + bbox[2] - bbox[0]) // 2
            self.canvas.move(self.prompt_text_id, left + d + gap - bbox[0], 0)
            self.prompt_dot_id = self.canvas.create_oval(left, cy - d // 2, left + d, cy - d // 2 + d, fill=dot, outline=dot)
            bbox = self.canvas.bbox(self.prompt_text_id, self.prompt_dot_id)
        if bbox:
            self.prompt_rect_id = self.canvas.create_rectangle(bbox[0]-10, bbox[1]-5, bbox[2]+10, bbox[3]+5, fill="white", outline="#ff3b30", width=2)
            # 글이 원보다 먼저 만들어져 맨 아래라, 글 밑으로만 내리면 원과 글 모두 배경 위에 온다.
            self.canvas.tag_lower(self.prompt_rect_id, self.prompt_text_id)

    def _monitor_changes(self):
        # Observe transitions during Pause as well as while frames are arriving.
        c = ctypes
        common = c.WinDLL("comctl32")
        common.DefSubclassProc.restype = c.c_ssize_t
        self.scene_invalid = False

        @c.WINFUNCTYPE(c.c_ssize_t, c.c_void_p, c.c_uint, c.c_size_t, c.c_ssize_t, c.c_size_t, c.c_size_t)
        def watch(hwnd, msg, wp, lp, subclass, data):
            if msg in (0x7E, 0x2B1) or (msg == 0x218 and wp in (4, 7, 18)):
                self.scene_invalid = True
            return common.DefSubclassProc(c.c_void_p(hwnd), msg, c.c_size_t(wp), c.c_ssize_t(lp))

        if not common.SetWindowSubclass(self._scene_hwnd, watch, 1, 0):
            raise PermissionError
        self._scene_monitor = watch
        if not c.windll.wtsapi32.WTSRegisterSessionNotification(self._scene_hwnd, 0):
            self.scene_invalid = True
            raise PermissionError

    def confirm_prompt(self, text):
        drawn = threading.Event()

        def show():
            if not self._scene_monitor:
                self._monitor_changes()
            self.prompt_text = text
            self._draw_prompt()
            self.root.update_idletasks()
            drawn.set()

        self._post(show)
        if not drawn.wait(1):
            raise TimeoutError

    def update_prompt(self, new_prompt):
        if not self.is_running or not self.root: return
        self.prompt_text = new_prompt
        self.action_count = 0 # Reset count when switching modes
        
        def _update():
            self.canvas.delete("all")
            self._draw_prompt()
        self._post(_update)

    def set_prompt(self, new_prompt):
        """안내문만 바꾼다 - 지금까지 찍힌 클릭 표시는 그대로 둔다(녹화 잠시 멈춤·이어 가기)."""
        if not self.is_running or not self.root: return
        self.prompt_text = new_prompt
        self._post(self._draw_prompt)

    def draw_path(self, path, color="#ff9500"):
        if not self.is_running or not self.root or not path or len(path) < 2: return
        def _draw():
            ox, oy = self.origin          # 화면 좌표 -> 캔버스 좌표
            for i in range(len(path)-1):
                x1, y1 = path[i][0] - ox, path[i][1] - oy
                x2, y2 = path[i+1][0] - ox, path[i+1][1] - oy
                self.canvas.create_line(x1, y1, x2, y2, fill=color, width=3, dash=(5, 2))
                
            # Draw Drag End marker
            ex, ey = path[-1][0] - ox, path[-1][1] - oy
            r = 12
            self.canvas.create_rectangle(ex-r, ey-r, ex+r, ey+r, fill="white", outline="#9c27b0", width=3)
            text_id = self.canvas.create_text(ex, ey+25, text="Drag End", fill="#9c27b0", font=("Arial", 10, "bold"))
            bbox = self.canvas.bbox(text_id)
            if bbox:
                rect_id = self.canvas.create_rectangle(bbox[0]-2, bbox[1]-2, bbox[2]+2, bbox[3]+2, fill="white", outline="#9c27b0", width=1)
                self.canvas.tag_lower(rect_id, text_id)
                
        self._post(_draw)

    def add_marker(self, x, y, label=""):
        if not self.is_running or not self.root: return
        self.action_count += 1
        number = self.action_count   # 그리기는 조금 뒤라, 번호는 부른 순간에 정한다
        
        def _draw():
            cx, cy = x - self.origin[0], y - self.origin[1]   # 화면 -> 캔버스
            r = 15
            color = "#ff3b30" # Default Red (Left click)
            lbl_lower = label.lower()
            if "right" in lbl_lower: color = "#007aff" # Blue
            elif "drag" in lbl_lower: color = "#ff9500" # Orange
            elif "scroll" in lbl_lower: color = "#34c759" # Green
            elif "key" in lbl_lower: color = "#8e8e93" # Gray
            
            self.canvas.create_oval(cx-r, cy-r, cx+r, cy+r, fill="white", stipple="gray50", outline=color, width=3)
            self.canvas.create_text(cx, cy, text=str(number), fill="#010101", font=("Arial", 10, "bold"))
            
            if label:
                text_id = self.canvas.create_text(cx, cy+25, text=label, fill=color, font=("Arial", 10, "bold"))
                bbox = self.canvas.bbox(text_id)
                if bbox:
                    rect_id = self.canvas.create_rectangle(bbox[0]-2, bbox[1]-2, bbox[2]+2, bbox[3]+2, fill="white", stipple="gray50", outline=color, width=1)
                    self.canvas.tag_lower(rect_id, text_id)
                
        self._post(_draw)

    def close(self, timeout=3.0):
        """녹화를 끝낼 때 이 창을 치운다.

        **destroy가 아니라 quit이다.** destroy는 Tcl 인터프리터를 통째로 정리하는데,
        이 창은 자기 스레드에서 돌기 때문에 그 정리가 다른 스레드와 부딪힌다. 그러면
        Tcl이 "async handler deleted by the wrong thread"로 **프로세스를 죽인다**
        (Tcl_Panic - 파이썬 예외가 아니라 즉시 종료다).

        실측: 만들고 닫기를 반복하면 **두 번째에서 프로세스가 죽었다**(종료코드 3).
        앱은 녹화를 시작할 때마다 이 창을 새로 만들고 끝낼 때 닫으므로
        (backend/server.py의 녹화 상태 전환), **녹화 → 정지 → 다시 녹화**에서 그대로
        걸린다. 같은 구조인 backend/editor_overlay.py는 처음부터 quit을 써서 5번을
        반복해도 멀쩡했다.

        quit으로 바꿔도 사용자가 보는 결과는 같다 - mainloop가 끝나면서 창도 사라진다
        (실측: 두 방식 모두 IsWindow=False).

        **그리고 끝날 때까지 기다린다.** quit은 "끝내 달라"고 부탁만 하고 바로 돌아오므로,
        예전에는 close()가 끝난 뒤에도 Tk 스레드가 살아 있었다(실측: 거의 매번 True).
        그런데 녹화를 정지하면 이 창을 닫고 바로 None으로 지우고, 사용자가 다시 녹화를
        누르면 **새 Tk를 만든다.** 앞의 Tk가 아직 정리 중인데 두 번째가 생기면 위에서
        말한 그 충돌이다 - 파이썬 예외가 아니라 **앱이 통째로 즉시 종료된다.** 사용자는
        "녹화를 다시 켰더니 프로그램이 사라졌다"만 겪고 이유를 알 길이 없다.

        평소에는 바로 끝나서 기다리는 티가 안 난다. PC가 바쁠 때만 조금 걸리는데,
        하필 그때가 위험한 때다(시험 묶음을 여럿 돌리던 중에 실제로 한 번 죽었다).

        돌려주는 값: 정말 끝났으면 True. 제한 시간 안에 못 끝냈으면 False - 그래도
        영원히 붙잡고 있지는 않는다(녹화 정지가 안 끝나는 것이 더 나쁘다)."""
        if self.is_running and self.root:
            self._quit()
            self.is_running = False
        t = getattr(self, "thread", None)
        if t is None or t is threading.current_thread():
            # Tk 스레드 자신이 부른 경우 - 자기를 기다리면 영영 안 끝난다.
            return True
        t.join(timeout)
        return not t.is_alive()

    def _quit(self):
        """Tk 스레드의 루프를 끝내 달라고 한다(root.quit에 해당). 기다리지 않는다."""
        inbox = getattr(self, "_inbox", None)
        if inbox is None:            # Tk 없이 그리기만 시험하려고 만든 객체
            self.root.after(0, self.root.quit)
        else:
            inbox.request_stop()
