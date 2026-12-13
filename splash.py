# SPDX-FileCopyrightText: 2026 ORNel
# SPDX-License-Identifier: GPL-3.0-only
"""Ornel 시작 화면(로딩 화면).

본체(main_app)가 무거운 import와 서버·화면 준비를 하는 동안 **별도 프로세스**로 뜬다. 본체와는
표준 입력 한 줄씩으로 이야기한다:

    STAGE engine | STAGE window   지금 실제로 하고 있는 준비 단계
    PROGRESS <n>                  예전 형식 - 받아도 무시한다(숫자에 실제 의미가 없었다)
    CLOSE                         스스로 닫는다
    (입력이 끊김)                  부모가 사라졌다 - 스스로 닫는다

진행률 막대 대신 **실제 단계**를 보여 준다. 예전 막대의 10/30/50/80/100은 코드에 박힌 숫자였고,
30→50 구간은 서버를 기다리는 동안 1씩 올리기만 했다 - 실제 진행과 무관했다.

로고는 공식 아이콘(assets/ornel.png)을 그대로 쓴다. 이 아이콘은 레이어가 나뉜 원본이 없는
한 장짜리 그림이라, 색 영역을 오려 내는 대신 **아이콘 전체의 반투명 사본**을 쓴다: 사본마다
부드러운 원형 가림막으로 그 색이 있는 자리만 남겨(파랑=왼쪽 위, 주황=오른쪽 아래, 뒤쪽 연보라=
오른쪽 위, 뒤쪽 연하늘=왼쪽 아래) 조금 어긋나고 흐린 채 시작해 제자리로 모이며 초점이 맞는다.
마지막 장면은 원본 그림 그대로다 - 모양·색·비율이 바뀌지 않는다.

애니메이션은 시작을 늦추지 않는다. 본체가 준비되면 애니메이션 도중이라도 바로 닫힌다.
"""
import sys
import threading
import time

STAGES = (
    ("start", "RUNNIVE를 시작하는 중…"),
    ("engine", "자동화 엔진 준비 중…"),
    ("window", "화면 준비 중…"),
)
STAGE_KEYS = tuple(key for key, _ in STAGES)

ANIM_SECONDS = 1.0           # 모이는 애니메이션 한 번의 길이(한 번만 돈다)
FPS = 30
STAGE_MIN_DWELL = 0.35       # 단계 문구가 너무 빨리 깜빡이지 않게 최소 이만큼 보여 준다
MAX_LIFETIME = 120.0         # 안전망: 본체가 닫는 것을 잊어도 이 시간이 지나면 스스로 닫는다

# 논리 크기(96 DPI 기준 px). 실제 배율(125%·150%)에 맞춰 곱한다.
WIN_W, WIN_H = 340, 262        # 위아래 여백이 같도록(로고 위 34 · 단계 막대 아래 34)
ICON_SIZE = 88

COLOR_BG = "#FFFFFF"
COLOR_BORDER = "#DDE2E8"     # --border-color
COLOR_TEXT = "#1D1D1F"       # --text-primary
COLOR_TEXT_2 = "#62676F"     # --text-secondary
COLOR_TEXT_3 = "#8A919C"     # --text-tertiary
COLOR_ACCENT = "#0071E3"     # --accent-blue
COLOR_TRACK = "#E6E9EE"
COLOR_SHIMMER = "#8DBDF3"

# 🌙 어두운 화면(⚙️ 설정 → 화면 밝기, 2026-12-05). 값은 frontend/style.css :root[data-theme="dark"]와 같다.
# 시작 화면은 본체보다 먼저 뜨는 따로 된 프로세스라 설정 파일을 직접 읽는다(못 읽으면 밝게).
PALETTES = {
    "light": {"bg": COLOR_BG, "border": COLOR_BORDER, "text": COLOR_TEXT, "text2": COLOR_TEXT_2,
              "text3": COLOR_TEXT_3, "accent": COLOR_ACCENT, "track": COLOR_TRACK, "shimmer": COLOR_SHIMMER},
    "dark": {"bg": "#202123", "border": "#3B3D41", "text": "#F3F3F4", "text2": "#B9BBC2",
             "text3": "#B9BBC2", "accent": "#98C5FF", "track": "#35373B", "shimmer": "#4E7FC0"},
}


def _data_dir():
    import os
    import tempfile
    # 데이터 폴더 지정(ORNEL_DATA_DIR)을 따른다 - backend/server.py와 짝.
    override = os.environ.get("ORNEL_DATA_DIR") or os.environ.get("AUTOMOUSE_DATA_DIR")
    return (os.path.abspath(override) if override
            else os.path.join(os.environ.get("LOCALAPPDATA") or tempfile.gettempdir(), "Ornel"))


def _windows_prefers_dark():
    """Windows 설정 → 개인 설정 → 색 → '앱 모드'가 어둡게인가. 못 읽으면 False(밝게)."""
    try:
        import winreg
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER,
                            r"Software\Microsoft\Windows\CurrentVersion\Themes\Personalize") as key:
            return winreg.QueryValueEx(key, "AppsUseLightTheme")[0] == 0
    except Exception:
        return False


def read_theme():
    """설정의 화면 밝기: 'light' | 'dark' | 'system'. 파일이 없거나 깨졌으면 'light'."""
    import json
    import os
    try:
        with open(os.path.join(_data_dir(), "saves", "app_settings.json"), encoding="utf-8") as handle:
            theme = json.load(handle).get("theme")
    except Exception:
        return "light"
    return theme if theme in ("light", "dark", "system") else "light"


def theme_palette(theme=None):
    """시작 화면 색. theme을 주지 않으면 설정에서 읽고, 'system'이면 Windows의 앱 모드를 따른다."""
    theme = theme or read_theme()
    if theme == "system":
        theme = "dark" if _windows_prefers_dark() else "light"
    return PALETTES["dark" if theme == "dark" else "light"]

# 사본(가림막 중심 x, y · 어긋나는 방향 dx, dy · 세기). 좌표는 아이콘 한 변에 대한 비율.
GHOSTS = (
    ("blue",     0.42, 0.41, -1.0, -1.0, 1.0),
    ("orange",   0.61, 0.62,  1.0,  1.0, 1.0),
    ("lavender", 0.71, 0.36,  0.6, -0.6, 0.6),
    ("sky",      0.33, 0.69, -0.6,  0.6, 0.6),
)
# 초반에는 "흐린 한 덩어리"가 아니라 "어긋난 여러 층"으로 읽혀야 한다 - 그래서 흐림은 약하게,
# 사본은 제 색 자리에만 또렷하게 남기고(가림막 대비), 바탕 원본은 흐리지 않고 조금 옅게 둔다.
OFFSET_RATIO = 0.07          # 가장 많이 어긋날 때 아이콘 한 변의 7% (88px 기준 약 6px)
BLUR_AT_88 = 0.8             # 시작할 때 사본의 흐림(88px 기준 px) - 윤곽이 읽힐 만큼만
GHOST_ALPHA = 0.64           # 시작할 때 사본의 불투명도
MASK_CONTRAST = 2.8          # 가림막 가장자리의 또렷함(클수록 사본이 제 색 자리에만 남는다)
BASE_BLUR_FACTOR = 0.0       # 바탕(원본)은 흐리지 않는다
BASE_OPACITY_START = 0.7     # 시작할 때 바탕(원본)의 불투명도


# ── 시간 곡선 ──────────────────────────────────────────────────────
def _bezier(t, p1x, p1y, p2x, p2y):
    """CSS cubic-bezier(p1x, p1y, p2x, p2y)의 t(시간) → 진행도."""
    lo, hi = 0.0, 1.0
    for _ in range(30):
        mid = (lo + hi) / 2
        x = 3 * (1 - mid) ** 2 * mid * p1x + 3 * (1 - mid) * mid ** 2 * p2x + mid ** 3
        if x < t:
            lo = mid
        else:
            hi = mid
    u = (lo + hi) / 2
    return 3 * (1 - u) ** 2 * u * p1y + 3 * (1 - u) * u ** 2 * p2y + u ** 3


def converge_progress(t):
    """0~15% 흩어진 채로 알아볼 수 있게 머물고, 15~92%에 모이고, 끝부분은 제자리에 맞는다.
    처음엔 부드럽게 출발해 끝으로 갈수록 천천히 정확히 자리 잡는 곡선(튕김·되돌아옴 없음)."""
    if t <= 0.15:
        return 0.0
    if t >= 0.92:
        return 1.0
    return _bezier((t - 0.15) / 0.77, 0.4, 0.0, 0.2, 1.0)


def _smoothstep(a, b, x):
    if x <= a:
        return 0.0
    if x >= b:
        return 1.0
    x = (x - a) / (b - a)
    return x * x * (3 - 2 * x)


# ── 로고 장면 만들기(PIL) ───────────────────────────────────────────
def _blur(image, radius):
    """투명도를 곱한 상태(RGBa)에서 흐린다. 그냥 흐리면 투명한 자리의 검은 색이 번져
    둥근 사각형 가장자리가 회색 테처럼 보인다(줄인 그림의 투명 픽셀은 색이 검정이다)."""
    from PIL import ImageFilter
    if radius < 0.25:
        return image
    return image.convert("RGBa").filter(ImageFilter.GaussianBlur(radius)).convert("RGBA")


def _with_opacity(image, k):
    if k >= 0.999:
        return image
    out = image.copy()
    out.putalpha(image.getchannel("A").point(lambda v: int(v * k + 0.5)))
    return out


def prepare_logo(icon, size):
    """아이콘을 화면 크기로 줄이고 사본용 가림막을 만든다. 무거운 준비는 한 번만 한다."""
    from PIL import Image, ImageChops
    base = icon.convert("RGBA").resize((size, size), Image.LANCZOS)
    radial = Image.radial_gradient("L")          # 256x256, 가운데 0 → 바깥 255
    ghosts = []
    for name, cx, cy, dx, dy, strength in GHOSTS:
        # 가운데가 진하고 바깥으로 부드럽게 사라지는 가림막. 반지름은 한 변의 0.34 정도.
        span = int(size * 0.34 * 2)
        spot = radial.resize((span, span), Image.BILINEAR).point(
            lambda v: max(0, min(255, int((255 - v) * MASK_CONTRAST))))
        mask = Image.new("L", (size, size), 0)
        mask.paste(spot, (int(cx * size - span / 2), int(cy * size - span / 2)))
        ghost = base.copy()
        ghost.putalpha(ImageChops.multiply(base.getchannel("A"), mask))
        ghosts.append((name, ghost, dx, dy, strength))
    return {"base": base, "ghosts": ghosts, "size": size}


def render_frame(logo, t):
    """애니메이션 시각 t(0~1)의 로고 한 장(RGBA). t가 끝이면 **원본 그대로**를 돌려준다."""
    from PIL import Image
    base, size = logo["base"], logo["size"]
    if t >= 0.95:
        return base
    p = converge_progress(t)
    rest = 1.0 - p
    blur = BLUR_AT_88 * size / 88.0 * rest ** 1.2
    offset = OFFSET_RATIO * size * rest
    ghost_alpha = GHOST_ALPHA * (1.0 - _smoothstep(0.55, 0.93, t))
    pad = int(OFFSET_RATIO * size) + 8
    canvas = Image.new("RGBA", (size + 2 * pad, size + 2 * pad), (0, 0, 0, 0))

    # 바탕(원본)은 제자리에서 거의 또렷하게 - 크게 흐리면 둥근 사각형 가장자리가 회색 테처럼 번진다.
    under = _blur(base, blur * BASE_BLUR_FACTOR)
    canvas.alpha_composite(_with_opacity(under, BASE_OPACITY_START + (1 - BASE_OPACITY_START) * p), (pad, pad))
    if ghost_alpha > 0.01:
        for _name, ghost, dx, dy, strength in logo["ghosts"]:
            layer = _blur(ghost, blur)
            x = pad + int(round(dx * offset * strength))
            y = pad + int(round(dy * offset * strength))
            canvas.alpha_composite(_with_opacity(layer, ghost_alpha * (0.55 + 0.45 * strength)), (x, y))
    return canvas.crop((pad, pad, pad + size, pad + size))


def build_frames(icon, size, seconds=ANIM_SECONDS, fps=FPS):
    """애니메이션 전체 장면. 마지막 장은 원본 아이콘을 그 크기로 줄인 것과 똑같다."""
    logo = prepare_logo(icon, size)
    count = max(2, int(round(seconds * fps)))
    return [render_frame(logo, i / (count - 1)) for i in range(count)]


# ── 만든 장면 저장(다음 실행부터 PIL 없이 바로) ─────────────────────────
# 장면을 만들려면 PIL을 불러와야 하는데(0.3초 안팎, 시작 중 바쁠 때는 더) 그동안 로고 자리가 비었다.
# 한 번 만든 장면은 PNG로 남겨 두고, 다음부터는 Tk가 직접 읽는다(PIL을 안 부른다). 아이콘 파일이나
# 애니메이션 값·크기가 바뀌면 이름(열쇠)이 달라져 새로 만든다.
def _anim_signature():
    import zlib
    values = (GHOSTS, OFFSET_RATIO, BLUR_AT_88, GHOST_ALPHA, MASK_CONTRAST, BASE_BLUR_FACTOR,
              BASE_OPACITY_START, ANIM_SECONDS, FPS)
    return f"{zlib.crc32(repr(values).encode('utf-8')):08x}"


def frame_cache_dir(asset_path, size):
    import os
    import tempfile
    try:
        st = os.stat(asset_path)
    except OSError:
        return None
    # 데이터 폴더 지정(ORNEL_DATA_DIR)을 따른다 - 시험·격리 실행이 실제 폴더에 캐시를 남기지 않게(backend/server.py와 짝).
    override = os.environ.get("ORNEL_DATA_DIR") or os.environ.get("AUTOMOUSE_DATA_DIR")
    base = (os.path.abspath(override) if override
            else os.path.join(os.environ.get("LOCALAPPDATA") or tempfile.gettempdir(), "Ornel"))
    key = f"{_anim_signature()}-{size}-{st.st_size}-{int(st.st_mtime)}"
    return os.path.join(base, "cache", "splash", key)


def read_frame_cache(folder):
    """다 적힌 저장소면 장면 파일 목록, 아니면 None. 다 적었다는 표시(done)를 마지막에 쓴다."""
    import os
    try:
        with open(os.path.join(folder, "done"), encoding="ascii") as handle:
            count = int(handle.read().strip())
        files = [os.path.join(folder, f"{i:03d}.png") for i in range(count)]
        return files if count >= 2 and all(os.path.exists(f) for f in files) else None
    except (OSError, ValueError, TypeError):
        return None


def write_frame_cache(folder, pngs):
    """장면들을 적는다. 반쯤 적힌 저장소를 읽지 않게 임시 폴더에 다 쓴 뒤 이름을 바꾼다."""
    import os
    import shutil
    if not folder or os.path.exists(folder):
        return
    tmp = f"{folder}.tmp{os.getpid()}"
    try:
        os.makedirs(tmp, exist_ok=True)
        # 이미 있는 저장소는 다시 쓰지 않으므로(위), 속이 빈 채로 이름만 바뀌면 영영 못 고친다.
        # 그래서 이름을 바꾸기 전에 한 장씩 디스크에 밀어 넣는다(fsync).
        for i, data in enumerate(pngs):
            with open(os.path.join(tmp, f"{i:03d}.png"), "wb") as handle:
                handle.write(data)
                handle.flush()
                os.fsync(handle.fileno())
        with open(os.path.join(tmp, "done"), "w", encoding="ascii") as handle:
            handle.write(str(len(pngs)))
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(tmp, folder)
        # 애니메이션 값이 바뀌어 더는 안 쓰는 옛 저장소는 지운다(크기만 다른 것은 남긴다).
        parent, mine = os.path.dirname(folder), _anim_signature()
        for name in os.listdir(parent):
            if not name.startswith(mine):
                shutil.rmtree(os.path.join(parent, name), ignore_errors=True)
    except OSError:
        shutil.rmtree(tmp, ignore_errors=True)


def _png_bytes(image):
    import io
    buf = io.BytesIO()
    image.save(buf, format="PNG", compress_level=1)
    return buf.getvalue()


# ── 본체와 주고받는 말 ─────────────────────────────────────────────
def parse_line(line):
    """한 줄 → ('stage', key) | ('close', None) | None. 모르는 말은 조용히 무시한다."""
    text = (line or "").strip()
    if text.startswith("STAGE "):
        key = text[6:].strip()
        return ("stage", key) if key in STAGE_KEYS else None
    if text == "CLOSE":
        return ("close", None)
    return None      # PROGRESS 등 예전 형식


def _tr(text):
    """🌐 영어 화면이면 영어로(backend/native_text.py). 못 옮기면 그대로 - 시작 화면은 어떤 경우에도 뜬다."""
    try:
        from backend.native_text import tr
        return tr(text)
    except Exception:
        return text


def stage_text(key):
    return _tr(dict(STAGES).get(key, STAGES[0][1]))


# ── 창 ───────────────────────────────────────────────────────────
def _asset_path():
    import os
    roots = [getattr(sys, "_MEIPASS", None), os.path.dirname(os.path.abspath(__file__))]
    for root in filter(None, roots):
        for name in ("ornel.png", "ornel.ico"):
            path = os.path.join(root, "assets", name)
            if os.path.exists(path):
                return path
    return None


def _load_icon(path):
    from PIL import Image
    image = Image.open(path)
    if path.lower().endswith(".ico"):
        sizes = sorted(image.info.get("sizes") or [image.size])
        image.size = sizes[-1]          # .ico 안의 가장 큰 그림
        image.load()
    return image


def _set_dpi_awareness():
    """글자와 로고가 배율(125%·150%)에서 흐려지지 않게 모니터 배율을 직접 다룬다.
    exe로 불릴 때는 main_app이 이미 정했으므로 여기 호출은 조용히 실패한다(무해)."""
    try:
        import ctypes
        if not ctypes.windll.user32.SetProcessDpiAwarenessContext(ctypes.c_void_p(-4)):
            ctypes.windll.shcore.SetProcessDpiAwareness(2)
    except Exception:
        pass


_SPLASH_MUTEX = None


def _claim_only_splash():
    """시작 화면은 한 번에 하나만. 아이콘을 빠르게 두 번 눌러 두 번째 Ornel이 뜨는 중이면
    (곧 "이미 실행 중"으로 물러날 쪽이다) 두 번째 시작 화면은 아예 그리지 않는다."""
    global _SPLASH_MUTEX
    try:
        import ctypes
        from ctypes import wintypes
        kernel32 = ctypes.windll.kernel32
        kernel32.CreateMutexW.restype = wintypes.HANDLE
        handle = kernel32.CreateMutexW(None, False, "Local\\Ornel-splash-screen")
        if not handle:
            return True
        if kernel32.GetLastError() == 183:          # ERROR_ALREADY_EXISTS
            kernel32.CloseHandle(handle)
            return False
        _SPLASH_MUTEX = handle                      # 프로세스가 끝나면 OS가 놓아 준다
    except Exception:
        pass
    return True


def _colorref(hex_color):
    """'#RRGGBB' → Windows COLORREF(0x00BBGGRR)."""
    value = hex_color.lstrip("#")
    r, g, b = int(value[0:2], 16), int(value[2:4], 16), int(value[4:6], 16)
    return (b << 16) | (g << 8) | r


def _style_native_window(root, radius=True, border_color=COLOR_BORDER):
    """둥근 모서리·얇은 옅은 테두리(Windows 11), 작업 표시줄·포커스를 가져가지 않게."""
    try:
        import ctypes
        user32 = ctypes.windll.user32
        hwnd = user32.GetAncestor(root.winfo_id(), 2) or root.winfo_id()   # GA_ROOT
        GWL_EXSTYLE, WS_EX_TOOLWINDOW, WS_EX_NOACTIVATE = -20, 0x80, 0x08000000
        user32.SetWindowLongW(hwnd, GWL_EXSTYLE,
                              user32.GetWindowLongW(hwnd, GWL_EXSTYLE) | WS_EX_TOOLWINDOW | WS_EX_NOACTIVATE)
        if not radius:
            return False
        dwm = ctypes.windll.dwmapi
        corner = ctypes.c_int(2)                    # DWMWCP_ROUND
        ok = dwm.DwmSetWindowAttribute(hwnd, 33, ctypes.byref(corner), 4) == 0
        border = ctypes.c_uint(_colorref(border_color))     # 테두리 색(밝게 #DDE2E8, 어둡게 #3B3D41)
        dwm.DwmSetWindowAttribute(hwnd, 34, ctypes.byref(border), 4)
        return ok
    except Exception:
        return False


class SplashWindow:
    def __init__(self, preview=None):
        import tkinter as tk
        self.tk = tk
        self.preview = preview or {}
        pal = self.pal = theme_palette(self.preview.get("theme"))
        self.root = root = tk.Tk()
        root.withdraw()
        root.title(_tr("RUNNIVE 시작 화면"))
        root.overrideredirect(True)
        # 맨 위 고정은 **뜨는 순간에만** 쓴다(2026-12-10). 예전에는 닫힐 때까지 맨 위라, 켜지는 동안 다른 창을
        # 눌러도 이 창이 그 위에 계속 떠 있었다(사용자: "짜증난다"). 아예 안 쓰면 이번엔 쓰던 창 **뒤에** 떠서
        # 안 보였다(실측: 이 창은 포커스를 받지 않으므로 Windows가 지금 쓰는 창 아래에 둔다). 그래서 맨 위로
        # 띄운 뒤 보이자마자 고정을 푼다(show → _release_topmost). 풀면 Windows가 이 창을 보통 창들의 맨 앞에
        # 두고, 그 뒤로 다른 창을 누르면 보통 창처럼 그 뒤로 간다. 오류 창을 가리지 않게 하는 장치
        # (main_app._fatal이 먼저 닫음, 안전 모드 질문은 MB_TOPMOST)는 그대로 둔다.
        root.attributes("-topmost", True)
        if self.preview.get("scale"):
            # 검수용: 이 PC의 배율과 다른 배율(예: 150%)에서 어떻게 보이는지 그린다.
            root.tk.call("tk", "scaling", 96.0 * float(self.preview["scale"]) / 72.0)
        self.scale = float(self.preview.get("scale") or (root.winfo_fpixels("1i") / 96.0))
        s = self.scale
        self.w, self.h = int(WIN_W * s), int(WIN_H * s)
        x = (root.winfo_screenwidth() - self.w) // 2
        y = (root.winfo_screenheight() - self.h) // 2
        root.geometry(f"{self.w}x{self.h}+{x}+{y}")
        root.configure(bg=pal["bg"])

        c = self.canvas = tk.Canvas(root, width=self.w, height=self.h, bg=pal["bg"],
                                    highlightthickness=0, bd=0)
        c.pack(fill="both", expand=True)
        cx = self.w // 2
        self.icon_px = int(ICON_SIZE * s)
        self.icon_center = (cx, int(34 * s) + self.icon_px // 2)
        self.icon_item = c.create_image(*self.icon_center, anchor="center")
        top = int(34 * s) + self.icon_px
        c.create_text(cx, top + int(24 * s), text="RUNNIVE", fill=pal["text"],
                      font=("Segoe UI Semibold", 15))
        c.create_text(cx, top + int(52 * s), text=_tr("앱을 준비하고 있습니다"), fill=pal["text2"],
                      font=("Malgun Gothic", 10))
        self.stage_item = c.create_text(cx, top + int(80 * s), text=stage_text("start"),
                                        fill=pal["text3"], font=("Malgun Gothic", 9))
        # 단계 표시: 실제 단계 수만큼의 짧은 막대. 끝난 단계는 파랑, 지금 단계는 은은하게 움직인다.
        seg_w, gap, bar_y = int(46 * s), int(8 * s), top + int(104 * s)
        total = seg_w * len(STAGES) + gap * (len(STAGES) - 1)
        self.seg_width = max(2, int(3 * s))
        self.segments = []
        for i in range(len(STAGES)):
            x0 = cx - total // 2 + i * (seg_w + gap)
            item = c.create_line(x0, bar_y, x0 + seg_w, bar_y, fill=pal["track"],
                                 width=self.seg_width, capstyle="round")
            self.segments.append((x0, x0 + seg_w, item))
        self.bar_y = bar_y
        self.shimmer = c.create_line(0, bar_y, 0, bar_y, fill=pal["shimmer"],
                                     width=self.seg_width, capstyle="round")

        self.stage = "start"
        self.pending_stage = None
        self.stage_changed_at = time.monotonic()
        self.encoded = []                  # 장면 PNG(작업 스레드가 한 장씩 채운다)
        self.frame_total = None
        self.photos = []
        self.logo_done = False
        self.anim_started = None
        self.started_at = time.monotonic()
        self.cached_files = None
        self.logo = None
        self.cache_folder = None
        self._render_segments()
        self._first_frame()

    # ── 로고 ──
    def _first_frame(self):
        """창이 보이는 첫 순간부터 로고가 있어야 한다(빈 자리가 잠깐이라도 보이면 안 된다).
        저장된 장면이 있으면 Tk가 첫 장을 바로 읽고(PIL 없이, 수 ms), 없으면(처음 켤 때·배율이
        바뀌었을 때) 첫 장 **한 장만** 여기서 만든다. 나머지는 창을 띄운 뒤에 준비한다."""
        path = _asset_path()
        if not path:
            self.logo_done = True
            return
        try:
            if self.preview.get("t") is None:
                self.cache_folder = frame_cache_dir(path, self.icon_px)
                cached = read_frame_cache(self.cache_folder) if self.cache_folder else None
                if cached:
                    self.cached_files = cached
                    self.frame_total = len(cached)
                    self.photos.append(self.tk.PhotoImage(file=cached[0]))
                    self.canvas.itemconfigure(self.icon_item, image=self.photos[0])
                    return
            import base64
            self.logo = prepare_logo(_load_icon(path), self.icon_px)
            t = float(self.preview["t"]) if self.preview.get("t") is not None else 0.0
            first = _png_bytes(render_frame(self.logo, t))
            self.encoded.append(first)
            self.photos.append(self.tk.PhotoImage(data=base64.b64encode(first), format="png"))
            self.canvas.itemconfigure(self.icon_item, image=self.photos[0])
            if self.preview.get("t") is not None:
                self.frame_total = 1
        except Exception:
            self.logo_done = True           # 로고를 못 그려도 시작 화면 자체는 떠야 한다

    def start_logo(self):
        """나머지 장면은 창을 띄운 뒤에. 저장된 장면이면 Tk가 조금씩 읽고(_tick_logo), 아니면
        작업 스레드가 만들어 **만들어지는 대로 한 장씩** 넘긴 뒤 다음 실행을 위해 저장해 둔다.
        애니메이션 시계는 창이 보인 때부터 가고, 뒤 장면이 늦으면 그 자리에서 잠깐 기다린다."""
        if self.logo_done or self.cached_files or self.frame_total == 1 or self.logo is None:
            return

        def work():
            try:
                count = max(2, int(round(ANIM_SECONDS * FPS)))
                self.frame_total = count
                for i in range(1, count):
                    self.encoded.append(_png_bytes(render_frame(self.logo, i / (count - 1))))
                write_frame_cache(self.cache_folder, list(self.encoded))
            except Exception:
                self.frame_total = len(self.encoded)
        threading.Thread(target=work, daemon=True).start()

    def _tick_logo(self):
        if self.logo_done:
            return
        if self.cached_files:
            # 저장된 장면: 한 번에 몇 장씩만 읽어 화면이 멈칫하지 않게 한다(한 장에 1~2ms).
            for _ in range(6):
                if len(self.photos) >= len(self.cached_files):
                    break
                self.photos.append(self.tk.PhotoImage(file=self.cached_files[len(self.photos)]))
        else:
            import base64
            while len(self.photos) < len(self.encoded):
                data = base64.b64encode(self.encoded[len(self.photos)])
                self.photos.append(self.tk.PhotoImage(data=data, format="png"))
        if not self.photos:
            return
        if self.anim_started is None:
            self.anim_started = time.monotonic()
        total = self.frame_total or len(self.photos)
        elapsed = time.monotonic() - self.anim_started
        target = int(elapsed / ANIM_SECONDS * (total - 1)) if total > 1 else 0
        index = min(target, len(self.photos) - 1)
        self.canvas.itemconfigure(self.icon_item, image=self.photos[index])
        if len(self.photos) == total and index == total - 1:
            # 끝났다. 완성된 아이콘 한 장만 남기고 나머지는 놓아 준다(반복하지 않는다).
            self.photos = [self.photos[-1]]
            self.encoded = []
            self.cached_files = None
            self.logo_done = True

    # ── 단계 ──
    def set_stage(self, key):
        self.pending_stage = key

    def _apply_stage(self):
        key = self.pending_stage
        if key is None or key == self.stage:
            self.pending_stage = None
            return
        if STAGE_KEYS.index(key) < STAGE_KEYS.index(self.stage):
            self.pending_stage = None       # 뒤로 가지 않는다
            return
        if time.monotonic() - self.stage_changed_at < STAGE_MIN_DWELL:
            return                          # 방금 바뀌었다 - 조금 뒤에 바꾼다
        self.stage, self.pending_stage = key, None
        self.stage_changed_at = time.monotonic()
        self.canvas.itemconfigure(self.stage_item, text=stage_text(key))
        self._render_segments()

    def _render_segments(self):
        current = STAGE_KEYS.index(self.stage)
        for i, (_x0, _x1, item) in enumerate(self.segments):
            self.canvas.itemconfigure(item, fill=self.pal["accent"] if i < current else self.pal["track"])

    def _tick_shimmer(self):
        # 지금 단계의 막대 위를 짧은 빛이 천천히 지나간다(진행률이 아니라 "진행 중"이라는 표시).
        x0, x1, _item = self.segments[STAGE_KEYS.index(self.stage)]
        span = x1 - x0
        phase = ((time.monotonic() - self.started_at) % 1.2) / 1.2
        head = x0 + span * min(1.0, phase * 1.4)
        tail = x0 + span * max(0.0, phase * 1.4 - 0.45)
        self.canvas.coords(self.shimmer, tail, self.bar_y, max(tail + 1, head), self.bar_y)

    # ── 돌리기 ──
    def loop(self):
        try:
            self._tick_logo()
            if self.preview.get("stage") is None:
                self._apply_stage()
            self._tick_shimmer()
            if not self.preview and time.monotonic() - self.started_at > MAX_LIFETIME:
                self.root.quit()
                return
            hold = self.preview.get("hold")
            if hold and time.monotonic() - self.started_at > float(hold):
                self.root.quit()
                return
        except Exception:
            pass
        self.root.after(int(1000 / FPS), self.loop)

    def show(self):
        if self.preview.get("stage"):
            self.stage = self.preview["stage"]
            self.canvas.itemconfigure(self.stage_item, text=stage_text(self.stage))
            self._render_segments()
        self.root.deiconify()
        self.root.update()
        # 모양(둥근 모서리·테두리·작업 표시줄 제외)은 **보인 뒤에** 입힌다. Tk는 테두리 없는 창을
        # 처음 보일 때 창을 새로 만들어서, 숨긴 채로 입힌 모양은 사라진다(실측: 모서리가 각졌다).
        if not _style_native_window(self.root, border_color=self.pal["border"]):
            self.canvas.configure(highlightthickness=1, highlightbackground=self.pal["border"])
        self._release_topmost()
        self.start_logo()
        self.root.after(0, self.loop)

    def _release_topmost(self):
        """맨 위 고정을 푼다 - 보통 창들의 맨 앞에 남고, 다른 창을 누르면 그 뒤로 간다(위 __init__ 주석).
        Tk의 -topmost False는 SetWindowPos(HWND_NOTOPMOST)라 포커스는 건드리지 않는다."""
        try:
            self.root.attributes("-topmost", False)
        except Exception:
            pass

    def listen(self, stream):
        """부모가 보내는 줄을 읽는다. 입력이 끊기면(부모가 사라졌다) 스스로 닫는다."""
        def read():
            while True:
                line = stream.readline()
                if not line:
                    break
                message = parse_line(line)
                if message is None:
                    continue
                kind, value = message
                if kind == "stage":
                    self.set_stage(value)
                elif kind == "close":
                    break
            # **여기까지 왔다는 것은 부모가 닫으라고 했거나 사라졌다는 뜻이다**(파이프가 닫혔다).
            # 예전에는 읽기만 멈추고 mainloop는 계속 돌아서, 이 창이 화면에 **영원히
            # 남았다.** 테두리가 없어 닫기 버튼도 없고, 작업 표시줄에도 안 나오므로(그때는
            # 맨 위 고정이기까지 했다) 작업 관리자로 죽이는 수밖에 없었다.
            #
            # destroy가 아니라 quit이다. 다른 스레드에서 Tcl 인터프리터를 정리하면
            # "async handler deleted by the wrong thread"로 프로세스가 죽는다
            # (backend/recording_overlay.py의 close 주석 참고).
            try:
                self.root.after(0, self.root.quit)
            except Exception:
                pass
        threading.Thread(target=read, daemon=True).start()


def _parse_preview(argv):
    """검수용: splash.py --preview [t=0.4] [stage=engine] [scale=1.5] [hold=5] [theme=dark]"""
    if "--preview" not in argv:
        return None
    opts = {"hold": 30}
    for arg in argv:
        if "=" in arg:
            key, value = arg.lstrip("-").split("=", 1)
            opts[key] = value
    return opts


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    preview = _parse_preview(argv)
    if not preview and not _claim_only_splash():
        return
    _set_dpi_awareness()
    window = SplashWindow(preview)
    window.show()
    if not preview:
        window.listen(sys.stdin)
    window.root.mainloop()


if __name__ == "__main__":
    main()
