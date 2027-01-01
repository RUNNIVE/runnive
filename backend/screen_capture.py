# SPDX-FileCopyrightText: 2026 ORNel
# SPDX-License-Identifier: GPL-3.0-only
import tkinter as tk
from backend.recording_media import outside_capture
from PIL import ImageGrab, Image
import base64
import io
import hashlib

def virtual_screen_rect():
    """가상 화면(모든 모니터를 합친 사각형) (x, y, w, h). 실패하면 None.

    주 모니터 왼쪽/위에 다른 모니터가 있으면 x나 y가 음수다."""
    try:
        import ctypes
        u = ctypes.windll.user32
        return (u.GetSystemMetrics(76), u.GetSystemMetrics(77),   # SM_XVIRTUALSCREEN / Y
                u.GetSystemMetrics(78), u.GetSystemMetrics(79))   # SM_CXVIRTUALSCREEN / CY
    except Exception:
        return None


class ScreenCaptureTool:
    def __init__(self):
        self.root = tk.Tk()
        # 예전에는 '-fullscreen'이었는데 그건 **주 모니터만** 덮는다. 그래서 보조 모니터의
        # 영역은 아예 고를 수가 없었다(조건의 검색 범위, 화면 인식 클릭의 범위 모두). 가상 화면
        # 전체를 덮는 창을 직접 만들어 어느 모니터든 드래그할 수 있게 한다.
        #
        # 여기서 고른 좌표는 **화면 좌표**로 돌려준다 - 캔버스 좌표에 창 원점을 더한다.
        # 모니터가 1개면 원점이 (0,0)이라 예전과 완전히 같은 값이 나온다.
        rect = virtual_screen_rect()
        if rect:
            vx, vy, vw, vh = rect
            self.origin = (vx, vy)
            self.root.overrideredirect(True)
            self.root.geometry(f"{vw}x{vh}+{vx}+{vy}")
        else:
            self.origin = (0, 0)
            self.root.attributes('-fullscreen', True)
        self.root.attributes('-alpha', 0.3)
        self.root.config(cursor="cross")
        self.root.attributes("-topmost", True)
        # overrideredirect 창은 자동으로 키보드 포커스를 못 받는다 - ESC 취소가 먹으려면
        # 직접 가져와야 한다('-fullscreen'일 때는 필요 없던 처리다).
        self.root.focus_force()
        
        self.canvas = tk.Canvas(self.root, bg="black", highlightthickness=0)
        self.canvas.pack(fill=tk.BOTH, expand=True)
        
        self.start_x = None
        self.start_y = None
        self.rect = None
        self.captured_bbox = None
        
        self.canvas.bind("<ButtonPress-1>", self.on_press)
        self.canvas.bind("<B1-Motion>", self.on_drag)
        self.canvas.bind("<ButtonRelease-1>", self.on_release)
        self.root.bind("<Escape>", self.on_escape)
        
    def on_press(self, event):
        self.start_x = self.canvas.canvasx(event.x)
        self.start_y = self.canvas.canvasy(event.y)
        self.rect = self.canvas.create_rectangle(self.start_x, self.start_y, self.start_x, self.start_y, outline="red", width=3, fill="")
        
    def on_drag(self, event):
        cur_x, cur_y = (self.canvas.canvasx(event.x), self.canvas.canvasy(event.y))
        self.canvas.coords(self.rect, self.start_x, self.start_y, cur_x, cur_y)
        
    def on_release(self, event):
        end_x, end_y = (self.canvas.canvasx(event.x), self.canvas.canvasy(event.y))
        
        x1 = min(self.start_x, end_x)
        y1 = min(self.start_y, end_y)
        x2 = max(self.start_x, end_x)
        y2 = max(self.start_y, end_y)
        
        if x2 - x1 > 5 and y2 - y1 > 5:
            # 캔버스 좌표 -> 화면 좌표. 창이 가상 화면 원점에 놓여 있으므로 그만큼 더한다.
            ox, oy = self.origin
            self.captured_bbox = (int(x1) + ox, int(y1) + oy, int(x2) + ox, int(y2) + oy)
            
        self.root.quit()
        
    def on_escape(self, event):
        self.captured_bbox = None
        self.root.quit()
        
    def run(self):
        try:
            self.root.mainloop()
            return self.captured_bbox
        finally:
            try:
                self.root.destroy()
            except Exception:
                pass

@outside_capture
def capture_region_base64():
    tool = ScreenCaptureTool()
    bbox = tool.run()
    if not bbox:
        return None
        
    try:
        # all_screens=True가 필요하다: bbox는 화면 좌표라 보조 모니터 영역이면 좌표가
        # 주 모니터 밖(음수일 수도 있다)인데, 이 옵션이 없으면 주 모니터 공간으로만
        # 해석해 엉뚱한 곳이 잘린다.
        img = ImageGrab.grab(bbox=bbox, all_screens=True)
        buffered = io.BytesIO()
        img.save(buffered, format="PNG")
        img_str = base64.b64encode(buffered.getvalue()).decode("utf-8")
        return img_str
    except Exception as e:
        raise RuntimeError(f"선택한 화면 영역을 이미지로 가져오지 못했습니다: {e}") from e

def capture_region_coords():
    tool = ScreenCaptureTool()
    bbox = tool.run()
    return bbox


@outside_capture
def grab_screen(region=None):
    """Capture once and return the image plus its absolute desktop origin.

    ``region`` is an absolute ``(left, top, right, bottom)`` rectangle.  Keeping the
    origin beside the bitmap lets an agent crop a scaled observation without inventing
    screen coordinates.

    **화면 밖 영역은 거절한다.** PIL은 캡처 이미지 밖을 자르면 조용히 **검은색으로
    채워** 돌려준다. 그래서 좌표가 화면 밖이면 "검은 화면"이라는 그럴듯한 그림이
    나오고, 아무 오류도 안 난다. 실측: 가상 화면이 (0,0,1920,1080)일 때
    (2420,10)-(2620,110)을 달라고 하면 200x100짜리 **100% 검은 이미지**가 오류 없이
    돌아왔다. AI가 화면을 관찰하는 경로(observe_screen)와 조건 이미지를 저장하는
    경로(capture_trigger_asset)가 이 함수를 쓰는데, 둘 다 그 검은 그림을 진짜
    화면으로 읽는다 - "앱이 아직 안 떴다"는 엉뚱한 결론으로 이어진다.

    겹치기만 하면 받아준다(창이 화면 가장자리에 걸쳐 있는 경우가 실제로 있다).
    아예 안 겹치는 것만 막는다 - 그때는 검은색 말고 나올 것이 없다.
    """
    if region is not None:
        left, top, right, bottom = (int(value) for value in region)
        if right <= left or bottom <= top:
            raise ValueError("캡처 영역의 너비와 높이는 1픽셀 이상이어야 합니다.")
        rect = virtual_screen_rect()
        if rect:
            vx, vy, vw, vh = rect
            if right <= vx or bottom <= vy or left >= vx + vw or top >= vy + vh:
                raise ValueError(
                    f"캡처 영역이 화면 밖입니다: ({left}, {top})-({right}, {bottom}). "
                    f"현재 화면은 ({vx}, {vy})-({vx + vw}, {vy + vh})입니다.")
        image = ImageGrab.grab(bbox=(left, top, right, bottom), all_screens=True)
        return image.convert("RGB"), (left, top)
    image = ImageGrab.grab(all_screens=True)
    rect = virtual_screen_rect()
    origin = (int(rect[0]), int(rect[1])) if rect else (0, 0)
    return image.convert("RGB"), origin


def image_png_bytes(image):
    buffer = io.BytesIO()
    image.save(buffer, format="PNG", optimize=True)
    return buffer.getvalue()


def perceptual_hash(image):
    """Return a stable 64-bit difference hash for visually equivalent screenshots."""
    resampling = getattr(Image, "Resampling", Image)
    gray = image.convert("L").resize((9, 8), resampling.LANCZOS)
    pixels = list(gray.getdata())
    bits = 0
    for row in range(8):
        offset = row * 9
        for col in range(8):
            bits = (bits << 1) | int(pixels[offset + col] > pixels[offset + col + 1])
    return f"{bits:016x}"


def image_fingerprints(image):
    raw = image_png_bytes(image)
    return {
        "perceptual_hash": perceptual_hash(image),
        "content_hash": hashlib.sha256(raw).hexdigest(),
        "png": raw,
    }

if __name__ == "__main__":
    res = capture_region_base64()
    if res:
        print("Captured successfully.")
    else:
        print("Capture cancelled.")
