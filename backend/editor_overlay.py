# SPDX-FileCopyrightText: 2026 ORNel
# SPDX-License-Identifier: GPL-3.0-only
import tkinter as tk
import threading
import ctypes

from backend.tk_inbox import TkInbox
from backend.native_text import tr

class EditorOverlay:
    STARTUP_TIMEOUT = 6.0

    def __init__(self):
        self.root = None
        self.canvas = None
        self.origin = (0, 0)
        self.is_running = False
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
                    self._abandoned = True      # 늦게 준비를 마친 Tk 스레드가 창을 띄우지 않고 끝난다
                    raise RuntimeError("editor overlay startup timed out")
        if self._startup_error is not None:
            raise RuntimeError("editor overlay startup failed") from self._startup_error
        if not self.is_running:
            raise RuntimeError("editor overlay did not become ready")
        
    def _run(self):
        try:
            self._run_inner()
        except BaseException as e:
            self._startup_error = e
            self.is_running = False
        finally:
            # If Tk fails before the normal ready point, wake the constructor instead of making
            # the API wait and then retain a permanently unusable overlay object.
            self._ready_event.set()

    def _run_inner(self):
        self.root = tk.Tk()
        self.root.attributes("-alpha", 0.0)   # 준비가 끝날 때까지 완전 투명(recording_overlay.py와 같은 이유·방법)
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
        
        # **모든 모니터를 덮어야 한다.** winfo_screenwidth/height는 **주 모니터** 크기고,
        # +0+0은 주 모니터 왼쪽 위다. 그런데 여기 찍히는 점들은 전부 **화면 절대 좌표**라
        # (_resolve_action_coords가 "실제 클릭될 화면 위치"를 준다), 보조 모니터의 좌표는
        # 캔버스 밖으로 나가 **아무것도 안 보였다**:
        #   - 단계 실행의 "다음 클릭은 여기" 표시가 안 뜬다 - 그 표시가 이 기능의 전부다
        #   - 좌표 편집기의 번호 마커가 안 보인다 - F8로 그 모니터에서 찍은 좌표인데도
        # 주 모니터 **왼쪽**에 모니터가 있으면 원점이 음수라 주 모니터 좌표까지 어긋난다.
        # backend/screen_capture.py의 ScreenCaptureTool이 같은 문제를 이미 이렇게 풀었다 -
        # 같은 함수를 쓴다(따로 두면 언젠가 한쪽만 고친다).
        from backend.screen_capture import virtual_screen_rect
        rect = virtual_screen_rect()
        if rect:
            vx, vy, w, h = rect
        else:
            vx, vy = 0, 0
            w, h = self.root.winfo_screenwidth(), self.root.winfo_screenheight()
        # 화면 좌표 -> 캔버스 좌표로 바꿀 때 뺄 값. 모니터가 1대면 (0, 0)이라 예전과 같다.
        self.origin = (vx, vy)
        self.root.geometry(f"{w}x{h}+{vx}+{vy}")
        
        self.canvas = tk.Canvas(self.root, width=w, height=h, bg="black", highlightthickness=0)
        self.canvas.pack()
        # 처음 그리기를 준비 신호 전에(아직 투명할 때) 끝낸다. 안 그러면 열자마자 닫을 때 닫기가 그 그리기를
        # 기다려 늦어졌다(실측: 바로 닫기 +13ms). 열기에 그만큼 붙지만 사용자는 다 그려진 창을 처음부터 본다.
        self.root.update()

        with self._state_lock:
            abandoned = self._abandoned
        if not abandoned:
            self.root.attributes("-alpha", 1.0)   # 보이게 한 뒤에 준비를 알린다
        if abandoned or not self._mark_ready():
            # 포기된 시작: 이미 화면에 올라간 창을 만든 스레드에서 직접 닫는다(recording_overlay와 같은 이유 -
            # 스레드 끝에 맡기면 PC가 바쁠 때 주인 없는 창이 한동안 남는다).
            try:
                self.root.destroy()
            except tk.TclError:
                pass
            self.root = None
            return
        self._inbox.run(self.root, hwnd)    # mainloop 대신 - 다른 스레드가 넘긴 일을 깨우는 메시지로 받는다

    def _post(self, fn):
        """Tk 스레드에 할 일을 넘긴다 - 이 스레드에서 Tk를 직접 부르지 않는다(이유: backend/tk_inbox.py)."""
        inbox = getattr(self, "_inbox", None)
        if inbox is None:            # Tk 없이 그리기만 시험하려고 만든 객체
            self.root.after(0, fn)
        else:
            inbox.post(fn)

    def _quit(self):
        """Tk 스레드의 루프를 끝내 달라고 한다(root.quit에 해당). 기다리지 않는다."""
        inbox = getattr(self, "_inbox", None)
        if inbox is None:            # Tk 없이 그리기만 시험하려고 만든 객체
            self.root.after(0, self.root.quit)
        else:
            inbox.request_stop()

    def _mark_ready(self):
        """준비 완료를 알린다. 생성자가 이미 기다리다 포기했으면 False - 그때는 창을 띄우지
        않고 스레드를 끝내야 한다(recording_overlay.py와 같은 이유: 주인 없는 창이 남는다)."""
        with self._state_lock:
            if self._abandoned:
                return False
            self.is_running = True
            self._ready_event.set()
            return True

    # 화면 녹화 편집기의 "실제 화면에서 확인" 중에만 위쪽에 띄우는 안내(편집 창은 그동안 내려가
    # 있어서, 어떻게 돌아가는지를 화면에서 알려야 한다). None이면 안 그린다.
    banner_text = None

    def set_banner(self, text):
        self.banner_text = text or None
        last = getattr(self, "_last_draw", None)
        if last is not None:
            self.update_points(*last)
        elif self.is_running and self.root:
            self._post(lambda: (self.canvas.delete("all"), self._draw_banner()))

    def _draw_banner(self):
        if not self.banner_text:
            return
        # 주 모니터(화면 좌표 0,0에서 시작) 위쪽 가운데. 캔버스는 가상 화면 원점에 놓여 있다.
        ox, oy = self.origin
        w = self.root.winfo_screenwidth()
        text_id = self.canvas.create_text(w // 2 - ox, 30 - oy, text=self.banner_text, fill="#1d4ed8",
                                          font=("Malgun Gothic", 13, "bold"))
        bbox = self.canvas.bbox(text_id)
        if bbox:
            rect_id = self.canvas.create_rectangle(bbox[0] - 12, bbox[1] - 6, bbox[2] + 12, bbox[3] + 6,
                                                   fill="white", outline="#2563eb", width=2)
            self.canvas.tag_lower(rect_id, text_id)

    def update_points(self, points, action_type, labels=None, hide_markers=False, shapes=None):
        if not self.is_running or not self.root: return
        if labels is None: labels = []
        self._last_draw = (points, action_type, labels, hide_markers, shapes)
        
        def _draw():
            self.canvas.delete("all")
            self._draw_banner()
            if hide_markers: return
            if shapes is not None:
                self._draw_shapes(shapes)
                return
            if not points: return
            # 들어오는 점은 화면 절대 좌표, 캔버스는 가상 화면 원점에 놓여 있다.
            ox, oy = self.origin
            
            # If action type is directly drag, draw line
            if action_type == "drag" and len(points) >= 2:
                sx, sy = points[0][0] - ox, points[0][1] - oy
                ex, ey = points[1][0] - ox, points[1][1] - oy
                self.canvas.create_line(sx, sy, ex, ey, fill="#ff9500", width=4, dash=(6, 4))
            
            # If action type is multi or record, we might have drag and drag_end pairs
            if labels:
                for i in range(len(labels) - 1):
                    if labels[i] == "drag" and labels[i+1] == "drag_end" and i + 1 < len(points):
                        if len(points[i]) >= 2 and len(points[i+1]) >= 2:
                            sx, sy = points[i][0] - ox, points[i][1] - oy
                            ex, ey = points[i+1][0] - ox, points[i+1][1] - oy
                            self.canvas.create_line(sx, sy, ex, ey, fill="#ff9500", width=4, dash=(6, 4))
                
            btn_labels = {
                "left": "Click (left)",
                "right": "Click (right)",
                "double": "Double Click",
                "drag": "Drag Start",
                "drag_end": "Drag End",
                "scroll_up": "Scroll (up)",
                "scroll_down": "Scroll (down)",
                "key_down": "Key Down",
                "key_up": "Key Up"
            }
                
            for idx, pt in enumerate(points):
                if len(pt) < 2: continue
                x, y = pt[0] - ox, pt[1] - oy
                
                label_val = labels[idx] if idx < len(labels) else None
                lbl_lower = (label_val or "").lower()
                
                r = 15
                color = "#ff3b30" # Default Red
                if "right" in lbl_lower: color = "#007aff"
                elif "drag" in lbl_lower: color = "#ff9500"
                elif "scroll" in lbl_lower: color = "#34c759"
                elif "key" in lbl_lower: color = "#8e8e93"
                elif not label_val:
                    if action_type == "drag":
                        color = "#ff9500" if idx == 0 else "#9c27b0"
                    elif action_type == "scroll_up" or action_type == "scroll_down":
                        color = "#34c759"
                    elif action_type == "key_down":
                        color = "#8e8e93"
                    elif action_type == "right":
                        color = "#007aff"
                    else:
                        color = "#ff3b30"
                
                self.canvas.create_oval(x-r, y-r, x+r, y+r, fill="white", stipple="gray50", outline=color, width=3)
                self.canvas.create_text(x, y, text=str(idx+1), fill="#010101", font=("Arial", 10, "bold"))
                
                if label_val:
                    text_str = f"{idx+1}. {btn_labels.get(label_val, label_val)}"
                    text_id = self.canvas.create_text(x, y+25, text=text_str, fill=color, font=("Arial", 10, "bold"))
                    bbox = self.canvas.bbox(text_id)
                    if bbox:
                        rect_id = self.canvas.create_rectangle(bbox[0]-2, bbox[1]-2, bbox[2]+2, bbox[3]+2, fill="white", stipple="gray50", outline=color, width=1)
                        self.canvas.tag_lower(rect_id, text_id)
                elif action_type != "multi" and action_type != "record":
                    # Single point actions can also have labels for clarity
                    text_str = f"{idx+1}. {btn_labels.get(action_type, action_type)}"
                    text_id = self.canvas.create_text(x, y+25, text=text_str, fill=color, font=("Arial", 10, "bold"))
                    bbox = self.canvas.bbox(text_id)
                    if bbox:
                        rect_id = self.canvas.create_rectangle(bbox[0]-2, bbox[1]-2, bbox[2]+2, bbox[3]+2, fill="white", stipple="gray50", outline=color, width=1)
                        self.canvas.tag_lower(rect_id, text_id)
                
        self._post(_draw)

    # 화면 녹화 편집기의 표시(frontend/record_review.js의 overlayPayload). 예전처럼 이벤트마다
    # 번호 원을 찍으면 100개짜리 녹화는 화면이 원으로 덮여 읽을 수 없었다. 이동은 가는 선,
    # 휠은 한 자리에 방향과 ×N, 고른 것만 굵게·번호, 나머지는 회색으로 흐리게.
    # 색은 앱 안 위치판(style.css의 --rk-*)과 맞춘다.
    KIND_COLORS = {"click": "#2563eb", "right": "#7c3aed", "drag": "#d97706",
                   "scroll": "#0d9488", "dot": "#6b7280", "path": "#6b7280"}
    DIM_COLOR = "#a8aeb8"

    def _draw_shapes(self, shapes):
        ox, oy = self.origin
        c = self.canvas

        def pt(x, y):
            return float(x) - ox, float(y) - oy

        for shape in shapes:
            if not isinstance(shape, dict):
                continue
            kind = shape.get("kind")
            emphasis = shape.get("emphasis") or "normal"
            color_key = "right" if kind == "click" and shape.get("button") == "right" else kind
            color = self.DIM_COLOR if emphasis == "dim" else self.KIND_COLORS.get(color_key, "#6b7280")
            width = 3 if emphasis == "selected" else (1 if emphasis == "dim" else 2)
            try:
                points = [pt(p[0], p[1]) for p in (shape.get("points") or [])
                          if isinstance(p, (list, tuple)) and len(p) >= 2]
                x, y = pt(shape["x"], shape["y"]) if "x" in shape else (None, None)
            except (TypeError, ValueError, KeyError):
                continue
            if kind == "path":
                # 마우스 이동: 점선 + 끝 화살촉(방향). 고른 경로는 가운데에도 화살표.
                if len(points) >= 2:
                    flat = [v for p in points for v in p]
                    c.create_line(*flat, fill=color, width=width, dash=(3, 3), arrow="last", arrowshape=(10, 12, 4))
                    if shape.get("ends"):
                        self._mid_arrow(points, color)
                continue
            if kind == "handle":
                self._draw_handle(shape.get("role"), x, y, shape.get("path"))
                continue
            if x is None:
                continue
            if kind == "drag":
                # 드래그: 실선 + 끝 화살촉. 고른 드래그는 시작·끝을 손잡이가 그리므로 시작 원은 생략.
                if len(points) >= 2:
                    flat = [v for p in points for v in p]
                    c.create_line(*flat, fill=color, width=width + 1, arrow="last", arrowshape=(12, 14, 5))
                    if shape.get("ends"):
                        self._mid_arrow(points, color)
                if not shape.get("ends"):
                    r = 9
                    c.create_oval(x - r, y - r, x + r, y + r, outline=color, width=width + 1, fill="white", stipple="gray50")
            elif kind == "click":
                r = 10
                c.create_oval(x - r, y - r, x + r, y + r, outline=color, width=width + 1, fill="white", stipple="gray50")
                if shape.get("double"):
                    c.create_oval(x - 16, y - 16, x + 16, y + 16, outline=color, width=max(1, width - 1))
            elif kind == "scroll":
                r = 12
                c.create_oval(x - r, y - r, x + r, y + r, outline=color, width=width + 1, fill="white", stipple="gray50")
                c.create_text(x, y, text="↑" if shape.get("dir") == "up" else "↓", fill=color,
                              font=("Segoe UI", 11, "bold"))
                count = shape.get("count") or 0
                if count > 1:
                    c.create_text(x + r + 4, y, text=f"×{count}", fill=color, anchor="w",
                                  font=("Segoe UI", 10, "bold"))
            elif kind == "dot":
                r = 4 if emphasis == "selected" else 3
                c.create_oval(x - r, y - r, x + r, y + r, outline=color, fill=color)
            number = shape.get("number")
            if number:
                text_id = c.create_text(x + 14, y - 14, text=str(number), fill="#111111", anchor="sw",
                                        font=("Segoe UI", 10, "bold"))
                bbox = c.bbox(text_id)
                if bbox:
                    rect_id = c.create_rectangle(bbox[0] - 3, bbox[1] - 1, bbox[2] + 3, bbox[3] + 1,
                                                 fill="white", outline=color, width=1)
                    c.tag_lower(rect_id, text_id)

    def _mid_arrow(self, points, color):
        """경로의 30%·70% 지점에 진행 방향 화살표(굽은 긴 경로에서도 방향이 보이게). 절반 지점은
        "전체 이동" 손잡이, 끝은 "끝" 표시가 있어 거기 두면 가린다(위치판과 같은 자리)."""
        import math
        total = sum(math.hypot(points[k][0] - points[k - 1][0], points[k][1] - points[k - 1][1])
                    for k in range(1, len(points)))
        if total <= 0:
            return
        for frac in (0.3, 0.7):
            walked = 0.0
            for k in range(1, len(points)):
                (x0, y0), (x1, y1) = points[k - 1], points[k]
                seg = math.hypot(x1 - x0, y1 - y0)
                if walked + seg >= total * frac and seg > 0:
                    f = (total * frac - walked) / seg
                    mx, my = x0 + (x1 - x0) * f, y0 + (y1 - y0) * f
                    ux, uy = (x1 - x0) / seg, (y1 - y0) / seg
                    self.canvas.create_line(mx - ux * 10, my - uy * 10, mx + ux * 10, my + uy * 10, fill=color,
                                            width=3, arrow="last", arrowshape=(12, 14, 5))
                    break
                walked += seg

    def _draw_handle(self, role, x, y, path_kind):
        """고른 경로의 손잡이. 시작 = 원 + "시작", 끝 = 네모 + "끝", 가운데 = 마름모 + "전체 이동".
        색만이 아니라 모양과 글자로 구분한다. 끌면 편집기가 좌표를 고친다."""
        if x is None:
            return
        c = self.canvas
        color = self.KIND_COLORS.get("drag" if path_kind == "drag" else "path", "#6b7280")
        if role == "start":
            c.create_oval(x - 8, y - 8, x + 8, y + 8, outline=color, width=3, fill="white")
            label, ly = "시작", y - 20
        elif role == "end":
            c.create_rectangle(x - 7, y - 7, x + 7, y + 7, outline=color, width=3, fill=color)
            label, ly = "끝", y + 20
        else:
            c.create_polygon(x, y - 9, x + 9, y, x, y + 9, x - 9, y, outline="#1d4ed8", width=2, fill="white")
            label, ly = "전체 이동", y + 21
        text_id = c.create_text(x, ly, text=tr(label), fill="#111111", font=("Malgun Gothic", 9, "bold"))
        bbox = c.bbox(text_id)
        if bbox:
            rect_id = c.create_rectangle(bbox[0] - 3, bbox[1] - 1, bbox[2] + 3, bbox[3] + 1,
                                         fill="white", outline=color, width=1)
            c.tag_lower(rect_id, text_id)

    def stop(self):
        if self.is_running and self.root:
            self.is_running = False
            self._quit()
