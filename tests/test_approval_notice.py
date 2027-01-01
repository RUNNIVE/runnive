# SPDX-FileCopyrightText: 2026 ORNel
# SPDX-License-Identifier: GPL-3.0-only
"""승인 알림 창이 "떠 있다"는 기억을 언제 버려야 하는가.

이 창은 **사람이 답해야 한다는 것을 알리는 유일한 수단**이다. 알림이 안 뜨면
승인 요청은 Ornel 안에 그대로 남지만 사용자는 그런 것이 있는 줄도 모르고, AI는
답을 기다리며 멈춰 있다.
"""
import sys

from backend import app_notifier


class _FakeWindow:
    def __init__(self):
        self.destroyed = 0

    def destroy(self):
        self.destroyed += 1


class _FakeScreen:
    physical_width, physical_height, dpi = 1920, 1080, 96


def _install_fake_webview():
    """진짜 pywebview처럼 만든 창을 windows에 넣고 닫힌 창을 뺀다."""
    created = []

    class _FakeWebview:
        windows = ["main"]
        screens = [_FakeScreen()]

        @staticmethod
        def create_window(*_args, **kwargs):
            created.append(kwargs)
            window = _FakeWindow()
            _FakeWebview.windows.append(window)
            return window

    saved_module = sys.modules.get("webview")
    saved_window = app_notifier._window
    sys.modules["webview"] = _FakeWebview
    app_notifier._window = None

    def restore():
        if saved_module is None:
            sys.modules.pop("webview", None)
        else:
            sys.modules["webview"] = saved_module
        app_notifier._window = saved_window

    return _FakeWebview, created, restore


def test_사용자가_알림창을_직접_닫으면_다음_요청에_다시_뜬다():
    """알림 창에는 닫기 버튼이 없지만 Alt+F4로는 닫힌다. 그때 "떠 있다"는 기억을
    그대로 두면 **그 뒤로 영영 알림이 안 뜬다** - 승인 요청은 남아 있는데 사용자는
    모르고, AI는 답을 기다리며 멈춰 있다.

    pywebview는 닫힌 창을 webview.windows에서 뺀다(platforms/winforms.py의
    on_closed). 거기 없으면 이미 사라진 창이다."""
    fake, created, restore = _install_fake_webview()
    try:
        assert app_notifier.show_approval_notice() is True
        assert len(created) == 1
        window = app_notifier._window

        fake.windows.remove(window)          # 사용자가 Alt+F4로 닫았다

        assert app_notifier.show_approval_notice() is True
        assert len(created) == 2, "닫힌 줄 모르고 새로 표시하지 않았습니다"
    finally:
        restore()


def test_떠_있는_동안에는_거듭_요청해도_하나다():
    """멀쩡히 떠 있는 창까지 다시 만들면 알림이 쌓인다."""
    _fake, created, restore = _install_fake_webview()
    try:
        for _ in range(4):
            assert app_notifier.show_approval_notice() is True
        assert len(created) == 1, f"창이 {len(created)}개 만들어졌습니다"
    finally:
        restore()


def test_직접_닫고_다시_뜬_창도_숨길_수_있다():
    fake, created, restore = _install_fake_webview()
    try:
        app_notifier.show_approval_notice()
        fake.windows.remove(app_notifier._window)
        app_notifier.show_approval_notice()
        assert app_notifier.hide_approval_notice() is True
        assert app_notifier.notice_visible() is False
    finally:
        restore()


def test_webview가_없으면_기억도_남기지_않는다():
    """창을 띄울 수 없는 실행(테스트·CLI·서버만)에서는 조용히 False다. 그런데
    기억이 남아 있으면 그 뒤로 계속 "이미 떠 있다"고 답한다."""
    saved_module = sys.modules.get("webview")
    saved_window = app_notifier._window
    try:
        app_notifier._window = _FakeWindow()      # 이전 실행의 잔재
        sys.modules["webview"] = None             # import webview가 실패하는 상태
        assert app_notifier.show_approval_notice() is False
        assert app_notifier._window is None, "표시할 수 없는데 열려 있다고 기억합니다"
    finally:
        if saved_module is None:
            sys.modules.pop("webview", None)
        else:
            sys.modules["webview"] = saved_module
        app_notifier._window = saved_window


# ── 주소 ────────────────────────────────────────────────────────────────────
def test_쓸_수_없는_포트는_기본값으로_돌아간다():
    """형제인 execution_overlay_window._overlay_url과 같은 규칙이어야 한다 -
    이 모듈의 주석도 "같은 방식이다"라고 적어두고 있다."""
    import os

    saved = os.environ.get("ORNEL_PORT")
    default = "http://127.0.0.1:8000/static/approval_toast.html"
    try:
        os.environ["ORNEL_PORT"] = "8137"
        assert app_notifier._notice_url() == \
            "http://127.0.0.1:8137/static/approval_toast.html"
        for value in ("0", "99999", "-1", "이상한값", ""):
            os.environ["ORNEL_PORT"] = value
            assert app_notifier._notice_url() == default, value
    finally:
        if saved is None:
            os.environ.pop("ORNEL_PORT", None)
        else:
            os.environ["ORNEL_PORT"] = saved


def test_두_알림창_모듈이_같은_포트_규칙을_쓴다():
    """한쪽만 고치면 다음 사람이 둘이 다르다는 것을 모른 채 한쪽만 또 고친다."""
    import os

    from backend import execution_overlay_window

    saved = os.environ.get("ORNEL_PORT")
    try:
        for value in ("0", "99999", "이상한값"):
            os.environ["ORNEL_PORT"] = value
            assert "127.0.0.1:8000" in app_notifier._notice_url(), value
            assert "127.0.0.1:8000" in execution_overlay_window._overlay_url(), value
    finally:
        if saved is None:
            os.environ.pop("ORNEL_PORT", None)
        else:
            os.environ["ORNEL_PORT"] = saved
