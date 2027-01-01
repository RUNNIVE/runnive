# SPDX-FileCopyrightText: 2026 ORNel
# SPDX-License-Identifier: GPL-3.0-only
"""화면 밖 영역을 달라고 하면, 검은 그림 대신 이유를 말하는가.

PIL은 캡처 이미지 밖을 자르면 조용히 **검은색으로 채워** 돌려준다. 그래서 좌표가
화면 밖이면 "검은 화면"이라는 그럴듯한 그림이 나오고 아무 오류도 안 났다.

실측(고치기 전): 가상 화면이 (0,0,1920,1080)일 때 (2420,10)-(2620,110)을 달라고
하면 200x100짜리 **100% 검은 이미지**가 오류 없이 돌아왔다. AI가 화면을 관찰하는
경로(observe_screen)와 조건 이미지를 저장하는 경로(capture_trigger_asset)가 이
함수를 쓰는데, 둘 다 그 검은 그림을 진짜 화면으로 읽는다.
"""
from PIL import Image

from backend import screen_capture


class _FakeGrab:
    """진짜 화면을 찍지 않는다. PIL이 범위 밖을 어떻게 다루는지만 그대로 흉내낸다."""

    def __init__(self, width, height, origin=(0, 0)):
        self.canvas = Image.new("RGB", (width, height), "white")
        self.origin = origin

    def grab(self, bbox=None, all_screens=False):
        if bbox is None:
            return self.canvas.copy()
        ox, oy = self.origin
        left, top, right, bottom = bbox
        # PIL과 같은 동작: 범위를 벗어난 부분은 검은색으로 채운다.
        return self.canvas.crop((left - ox, top - oy, right - ox, bottom - oy))


def _patched(width, height, origin=(0, 0)):
    fake = _FakeGrab(width, height, origin)
    original_grab = screen_capture.ImageGrab
    original_rect = screen_capture.virtual_screen_rect
    screen_capture.ImageGrab = fake
    screen_capture.virtual_screen_rect = lambda: (origin[0], origin[1], width, height)
    return original_grab, original_rect


def _restore(saved):
    screen_capture.ImageGrab, screen_capture.virtual_screen_rect = saved


def _black_ratio(image):
    data = image.convert("RGB").tobytes()
    black = sum(1 for i in range(0, len(data), 3)
                if data[i] == data[i + 1] == data[i + 2] == 0)
    return black * 3 / len(data)


def test_완전히_화면_밖이면_검은_그림_대신_이유를_말한다():
    saved = _patched(1920, 1080)
    try:
        for region in ((2420, 10, 2620, 110), (-900, -900, -700, -700),
                       (10, 2000, 110, 2100)):
            try:
                image, _origin = screen_capture.grab_screen(region)
            except ValueError as exc:
                assert "화면 밖" in str(exc), str(exc)
                assert "1920" in str(exc), f"현재 화면 범위를 안 알려줍니다: {exc}"
            else:
                assert False, (
                    f"{region}를 받아들였습니다 — 검은 픽셀 {_black_ratio(image):.0%}짜리 "
                    "이미지가 진짜 화면으로 읽힙니다.")
    finally:
        _restore(saved)


def test_화면_안이나_가장자리에_걸친_영역은_그대로_받는다():
    """막느라 멀쩡한 사용을 죽이지 않았는지. 창이 화면 가장자리에 걸쳐 있는 경우가 있다."""
    saved = _patched(1920, 1080)
    try:
        inside, origin = screen_capture.grab_screen((10, 10, 110, 110))
        assert inside.size == (100, 100) and origin == (10, 10)
        edge, origin = screen_capture.grab_screen((1820, 10, 2020, 110))
        assert edge.size == (200, 100) and origin == (1820, 10)
    finally:
        _restore(saved)


def test_음수_원점_모니터에서도_기준이_맞는다():
    """주 모니터 왼쪽에 모니터가 있으면 가상 화면 원점이 음수다."""
    saved = _patched(3840, 1080, origin=(-1920, 0))
    try:
        image, origin = screen_capture.grab_screen((-1900, 10, -1800, 110))
        assert image.size == (100, 100) and origin == (-1900, 10)
        try:
            screen_capture.grab_screen((-3000, 10, -2900, 110))
        except ValueError:
            pass
        else:
            assert False, "왼쪽 모니터보다 더 왼쪽인데 받아들였습니다"
    finally:
        _restore(saved)


def test_크기가_0인_영역은_그대로_거절한다():
    saved = _patched(1920, 1080)
    try:
        for region in ((10, 10, 10, 110), (10, 10, 110, 10)):
            try:
                screen_capture.grab_screen(region)
            except ValueError:
                pass
            else:
                assert False, f"{region}를 받아들였습니다"
    finally:
        _restore(saved)


def test_AI가_받는_답이_500이_아니라_이유다():
    """observe_screen이 ValueError를 그대로 올리면 AI는 서버 오류만 본다."""
    with open("backend/agent_authoring.py", encoding="utf-8") as handle:
        source = handle.read()
    start = source.index("self.capture.grab_screen(absolute_region")
    window = source[max(0, start - 400):start + 400]
    assert "except ValueError" in window and "invalid_region" in window, \
        "화면 밖 오류가 AI에게 서버 오류(500)로 갑니다."
