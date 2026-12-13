# SPDX-FileCopyrightText: 2026 ORNel
# SPDX-License-Identifier: GPL-3.0-only
"""Manages the floating execution-status window shown while a macro is running - a small,
frameless, always-on-top pywebview window loading frontend/overlay.html. Replaces the old
Tkinter ExecutionOverlay - content and live updates come entirely from the frontend connecting
to the same WebSocket the main window uses (see execution_status / broadcast_execution_status
in backend/server.py); this module only owns the window's lifecycle (create/position/destroy).
"""

OVERLAY_WIDTH = 560
OVERLAY_HEIGHT = 190
OVERLAY_TOP_MARGIN = 24
def _overlay_url():
    """오버레이 창이 열 주소. 포트를 박아두지 않는다 - 8000이 이미 쓰이는 PC에서는
    앱이 다른 포트로 열리고, 그때 이 주소가 고정돼 있으면 오버레이만 엉뚱한 곳(또는
    남의 페이지)을 띄운다. main_app.py가 실제 포트를 ORNEL_PORT로 알려준다."""
    import os
    try:
        port = int(os.environ.get("ORNEL_PORT") or 8000)
    except (TypeError, ValueError):
        port = 8000
    # 쓸 수 없는 번호면 기본값으로 돌아간다. 0이나 99999가 들어오면 주소 자체가
    # 성립하지 않아 오버레이가 빈 화면이나 오류 페이지를 띄우는데, 창에는 아무
    # 설명도 안 나와서 사용자는 "실행 상태 바가 깨졌다"로만 본다.
    # (agent_cli._default_base_url이 같은 이유로 같은 범위를 본다.)
    if not (1 <= port <= 65535):
        port = 8000
    # 앱 창 세션 비밀값(backend/session_secret.py) - 주소의 # 뒤는 서버로 가지 않고 이 창만 안다.
    from backend import session_secret
    return f"http://127.0.0.1:{port}/static/overlay.html{session_secret.fragment()}"

_overlay_window = None


def show_overlay():
    global _overlay_window
    if _overlay_window is not None:
        return
    import webview

    x = None
    try:
        screen = webview.screens[0]
        # screen이 주는 폭은 물리 픽셀인데 창 좌표는 논리 좌표다(pywebview가 배율을 곱한다). 예전엔 물리 폭을 그대로 써서
        # 배율 150% 노트북에서 가운데가 아니라 오른쪽으로 밀렸다(4차 점검 A6). app_notifier와 같은 계산.
        scale = (getattr(screen, "dpi", None) or 96) / 96.0
        x = int((screen.physical_width / scale - OVERLAY_WIDTH) // 2)
    except Exception:
        pass

    from .native_text import tr
    title = tr("RUNNIVE 실행 상태")      # 🌐 window_utils.OWN_FLOATING_TITLES에 두 언어 제목이 다 있다
    _overlay_window = webview.create_window(
        title,
        _overlay_url(),
        width=OVERLAY_WIDTH,
        height=OVERLAY_HEIGHT,
        x=x,
        y=OVERLAY_TOP_MARGIN,
        resizable=False,
        frameless=True,
        easy_drag=True,
        on_top=True,
        # transparent=True looked promising in isolated tests, but on Windows/WebView2 it
        # doesn't reliably show the desktop through - the "transparent" area instead paints
        # an opaque gray, showing up as ugly corners around overlay.html's rounded card. An
        # opaque window with its background matched to the card's own --sidebar-bg (#FFFFFF)
        # avoids that entirely - the card's rounded corners just blend into the window edge.
        transparent=False,
        background_color="#FFFFFF",
        focus=False,
    )
    try:
        _overlay_window.events.shown += lambda: _exclude_own_window_from_capture(title)
    except Exception:
        pass


def _exclude_own_window_from_capture(title):
    """창이 실제로 뜬 뒤 화면 캡처에서 뺀다 - 그림·글자 조건이 상태 바·알림 글자에 걸리지 않게(4차 점검 A6)."""
    try:
        import window_utils
        window_utils.exclude_from_capture(window_utils.own_window_by_title(title))
    except Exception:
        pass


def avoid_point(x, y):
    """곧 (x, y)를 누를 참이다 - 그 자리에 Ornel의 떠 있는 창(상태 바·승인 알림)이 있으면 반대쪽 끝으로 비킨다.
    예전엔 브라우저 탭·리본을 누르는 단계가 상태 바(⏸·⏹ 포함)를 눌렀다(4차 점검 A6). 비켰으면 True."""
    try:
        import window_utils
        found = window_utils.own_floating_window_at(int(x), int(y))
        if not found:
            return False
        hwnd, rect = found
        return window_utils.move_window_away(hwnd, rect, x, y)
    except Exception:
        return False


def hide_overlay():
    global _overlay_window
    win = _overlay_window
    _overlay_window = None
    if win is not None:
        try:
            win.destroy()
        except Exception:
            pass
