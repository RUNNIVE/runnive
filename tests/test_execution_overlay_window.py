# SPDX-FileCopyrightText: 2026 ORNel
# SPDX-License-Identifier: GPL-3.0-only
"""실행 중 뜨는 플로팅 바(실행 상태 창)의 수명 주기.

**macro_core가 이 모듈의 두 가지 약속에 기대고 있다.** 일시중지 처리부의 주석:
    "show_overlay는 이미 떠 있으면 그대로 두므로(멱등) '이미 나타나 있었다면
     그대로' 요구가 자동으로 만족된다."
그 멱등성이 깨지면 일시중지할 때마다 창이 하나씩 더 생기고, 재개할 때 하나만
치워져 나머지가 화면에 남는다. 그런데 그 약속을 확인하는 시험이 없었다
(이 파일은 함수 3개 중 1개만 시험이 부르던 곳이다).

진짜 창은 띄우지 않는다 - webview를 가짜로 바꿔 호출만 센다.
"""
import os
import sys
import types

from backend import execution_overlay_window as overlay_window


class _FakeWindow:
    def __init__(self, **kwargs):
        self.kwargs = kwargs
        self.destroyed = 0

    def destroy(self):
        self.destroyed += 1


class _FakeScreen:
    physical_width = 1920


def _install_fake_webview(fail=False):
    """webview 모듈을 가짜로 바꾸고 (만들어진 창 목록, 되돌리기)를 준다."""
    created = []
    module = types.ModuleType("webview")
    module.screens = [_FakeScreen()]

    def create_window(title, url, **kwargs):
        if fail:
            raise RuntimeError("창 생성 실패")
        window = _FakeWindow(title=title, url=url, **kwargs)
        created.append(window)
        return window

    module.create_window = create_window
    saved_module = sys.modules.get("webview")
    saved_window = overlay_window._overlay_window
    sys.modules["webview"] = module
    overlay_window._overlay_window = None

    def restore():
        if saved_module is None:
            sys.modules.pop("webview", None)
        else:
            sys.modules["webview"] = saved_module
        overlay_window._overlay_window = saved_window

    return created, restore


def test_여러_번_띄워도_창은_하나다():
    """macro_core의 일시중지 처리가 이 멱등성에 기대고 있다."""
    created, restore = _install_fake_webview()
    try:
        for _ in range(4):
            overlay_window.show_overlay()
        assert len(created) == 1, f"창이 {len(created)}개 만들어졌습니다"
    finally:
        restore()


def test_숨겼다_다시_띄울_수_있다():
    """매크로를 여러 번 실행하면 이 왕복이 매번 일어난다."""
    created, restore = _install_fake_webview()
    try:
        overlay_window.show_overlay()
        overlay_window.hide_overlay()
        assert created[0].destroyed == 1
        overlay_window.show_overlay()
        assert len(created) == 2, "숨긴 뒤에는 다시 띄워지지 않습니다"
    finally:
        restore()


def test_안_떠_있는데_숨겨도_탈이_없다():
    created, restore = _install_fake_webview()
    try:
        overlay_window.hide_overlay()          # 띄운 적 없음
        overlay_window.show_overlay()
        overlay_window.hide_overlay()
        overlay_window.hide_overlay()          # 두 번째 숨김
        assert created[0].destroyed == 1, "창을 두 번 치우려 했습니다"
    finally:
        restore()


def test_창을_못_만들어도_다음에_다시_시도할_수_있다():
    """부르는 쪽(macro_core)이 예외를 잡아 로그만 남기므로, 상태가 어중간하게
    남으면 그 뒤로 영영 안 뜬다."""
    _created, restore = _install_fake_webview(fail=True)
    try:
        try:
            overlay_window.show_overlay()
        except RuntimeError:
            pass
        assert overlay_window._overlay_window is None, \
            "만들다 실패했는데 열려 있는 것으로 기억합니다 - 그 뒤로 영영 표시되지 않습니다"
    finally:
        restore()

    created, restore = _install_fake_webview()
    try:
        overlay_window.show_overlay()
        assert len(created) == 1
    finally:
        restore()


# ── 주소 ────────────────────────────────────────────────────────────────────
def test_실제_포트를_따라간다():
    """8000이 이미 쓰이는 PC에서는 앱이 다른 포트로 열린다. 주소를 박아두면
    오버레이만 엉뚱한 곳(또는 남의 페이지)을 띄운다."""
    saved = os.environ.get("ORNEL_PORT")
    try:
        os.environ["ORNEL_PORT"] = "8137"
        assert overlay_window._overlay_url() == "http://127.0.0.1:8137/static/overlay.html"
    finally:
        if saved is None:
            os.environ.pop("ORNEL_PORT", None)
        else:
            os.environ["ORNEL_PORT"] = saved


def test_쓸_수_없는_포트는_기본값으로_돌아간다():
    """0이나 99999면 주소 자체가 성립하지 않아 빈 화면이 뜨는데, 창에는 아무
    설명도 안 나와 사용자는 "실행 상태 바가 깨졌다"로만 본다."""
    saved = os.environ.get("ORNEL_PORT")
    default = "http://127.0.0.1:8000/static/overlay.html"
    try:
        for value in ("0", "99999", "-1", "이상한값", ""):
            os.environ["ORNEL_PORT"] = value
            assert overlay_window._overlay_url() == default, value
        os.environ.pop("ORNEL_PORT", None)
        assert overlay_window._overlay_url() == default
    finally:
        if saved is None:
            os.environ.pop("ORNEL_PORT", None)
        else:
            os.environ["ORNEL_PORT"] = saved
