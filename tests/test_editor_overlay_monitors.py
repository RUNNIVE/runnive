# SPDX-FileCopyrightText: 2026 ORNel
# SPDX-License-Identifier: GPL-3.0-only
"""좌표 표시 오버레이가 **모든 모니터**를 덮는가.

여기 찍히는 점들은 전부 화면 절대 좌표다(_resolve_action_coords가 "실제 클릭될
화면 위치"를 준다). 그런데 오버레이 창은 winfo_screenwidth/height 크기로 +0+0에
놓여 있었다 - 그건 **주 모니터**다. 그래서 보조 모니터의 좌표는 캔버스 밖으로
나가 아무것도 안 보였다:
  - 단계 실행의 "다음 클릭은 여기" 표시가 안 뜬다 - 그 표시가 그 기능의 전부다
  - 좌표 편집기의 번호 마커가 안 보인다 - F8로 그 모니터에서 찍은 좌표인데도
주 모니터 **왼쪽**에 모니터가 있으면 원점이 음수라, 주 모니터 좌표까지 어긋난다.

backend/screen_capture.py의 ScreenCaptureTool이 같은 문제를 이미 풀어뒀다
(그 주석: "예전에는 '-fullscreen'이었는데 그건 주 모니터만 덮는다").
"""
from backend import editor_overlay


class _FakeCanvas:
    def __init__(self):
        self.ovals = []
        self.lines = []

    def delete(self, _what):
        self.ovals.clear()
        self.lines.clear()

    def create_oval(self, x0, y0, x1, y1, **_kw):
        self.ovals.append(((x0 + x1) / 2, (y0 + y1) / 2))
        return len(self.ovals)

    def create_line(self, sx, sy, ex, ey, **_kw):
        self.lines.append((sx, sy, ex, ey))
        return len(self.lines)

    def create_text(self, *_a, **_kw):
        return 0

    def create_rectangle(self, *_a, **_kw):
        return 0

    def bbox(self, _id):
        return None

    def tag_lower(self, *_a):
        pass


class _ImmediateRoot:
    """root.after(0, fn)을 그 자리에서 실행한다."""

    @staticmethod
    def after(_delay, fn):
        fn()


def _overlay(origin):
    """Tk를 띄우지 않고 그리기 부분만 만든다."""
    overlay = object.__new__(editor_overlay.EditorOverlay)
    overlay.root = _ImmediateRoot()
    overlay.canvas = _FakeCanvas()
    overlay.origin = origin
    overlay.is_running = True
    return overlay


def test_모니터가_한_대면_예전과_똑같이_찍힌다():
    overlay = _overlay((0, 0))
    overlay.update_points([(300, 400)], "single", ["left"])
    assert overlay.canvas.ovals == [(300, 400)], overlay.canvas.ovals


def test_왼쪽_모니터_때문에_원점이_음수여도_제자리에_찍힌다():
    """가상 화면이 (-1920, 0)에서 시작하는 배치. 주 모니터의 (300, 400)은
    캔버스에서 (2220, 400)이어야 한다."""
    overlay = _overlay((-1920, 0))
    overlay.update_points([(300, 400)], "single", ["left"])
    assert overlay.canvas.ovals == [(2220, 400)], overlay.canvas.ovals


def test_왼쪽_모니터_위의_점도_캔버스_안에_들어온다():
    """예전에는 x가 음수라 캔버스 밖 - 아무것도 안 보였다."""
    overlay = _overlay((-1920, 0))
    overlay.update_points([(-1600, 500)], "single", ["left"])
    (x, y), = overlay.canvas.ovals
    assert (x, y) == (320, 500), (x, y)
    assert x >= 0, "왼쪽 모니터의 점이 여전히 캔버스 밖입니다"


def test_오른쪽_모니터_위의_점도_그대로_옮겨진다():
    overlay = _overlay((0, 0))
    overlay.update_points([(2500, 300)], "single", ["left"])
    assert overlay.canvas.ovals == [(2500, 300)]


def test_드래그_선도_같이_옮겨진다():
    """점만 옮기고 선을 빼먹으면 화살표가 엉뚱한 데서 시작한다."""
    overlay = _overlay((-1920, -100))
    overlay.update_points([(-1600, 200), (-1400, 400)], "drag")
    assert overlay.canvas.lines == [(320, 300, 520, 500)], overlay.canvas.lines


def test_녹화_드래그쌍의_선도_옮겨진다():
    overlay = _overlay((-1920, 0))
    overlay.update_points(
        [(-1600, 200), (-1400, 400)], "record", ["drag", "drag_end"])
    assert overlay.canvas.lines == [(320, 200, 520, 400)], overlay.canvas.lines


def test_같은_가상화면_함수를_쓴다():
    """오버레이와 영역 선택이 서로 다른 방법으로 화면 크기를 재면 언젠가 어긋난다."""
    with open("backend/editor_overlay.py", encoding="utf-8") as handle:
        source = handle.read()
    assert "virtual_screen_rect" in source, \
        "주 모니터 크기(winfo_screenwidth)만 보고 창을 만듭니다 — 보조 모니터가 안 덮입니다."
    assert 'geometry(f"{w}x{h}+{vx}+{vy}")' in source, \
        "창을 여전히 +0+0에 놓습니다 — 원점이 음수인 배치에서 어긋납니다."
