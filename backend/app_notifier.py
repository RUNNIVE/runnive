# SPDX-FileCopyrightText: 2026 ORNel
# SPDX-License-Identifier: GPL-3.0-only
"""사람이 답해야 할 때만 화면 구석에 뜨는 작은 알림 창.

AI가 Ornel을 부르면 Ornel이 백그라운드로 켜진다(main_app.py 참고). 그 상태에서
승인이 필요한 요청이 오면 큰 창을 사용자 앞에 들이밀 수 없다 - 하던 일을 가리고
포커스를 뺏는 것은 그 자체로 사고다. 대신 구석에 작은 알림만 띄우고, 사용자가
[검토]를 눌렀을 때에만 본 창을 연다.

**이 창은 알림 수단일 뿐 승인 자체가 아니다.** 실제 승인 요청은 Ornel 안에
pending으로 남아 있고(agent_run_approvals / agent_authoring), 알림을 놓치거나
이 창이 아예 뜨지 못해도 요청은 사라지지 않는다. 사용자가 나중에 Ornel을 직접
열면 그대로 남아 있다. 시간이 지난다고 자동 승인되는 경로는 어디에도 없다.

왜 Windows 기본 토스트가 아닌가: 토스트에 동작하는 버튼을 달려면 앱이 고유
AppUserModelID와 COM 활성화 서버를 가져야 하는데, Ornel은 아직 MSIX로 설치되지
않아서 둘 다 없다. 버튼 없는 토스트는 [검토]/[거부]를 담을 수 없다. 창을 뺏지
않는 작은 창이 지금 구조에서 그 요구를 실제로 만족하는 유일한 방법이다.
MSIX로 넘어가면 이 모듈만 교체하면 된다 - 승인 상태는 여기 있지 않기 때문이다.
"""

import threading

NOTICE_WIDTH = 400
NOTICE_HEIGHT = 232
NOTICE_MARGIN = 24
def _notice_url():
    """승인 알림 창이 열 주소. 포트를 박아두지 않는다 - 8000이 이미 쓰이는 PC에서는
    앱이 다른 포트로 열리고, 그때 이 주소가 고정돼 있으면 승인 창이 안 뜨거나 남의
    페이지를 띄운다. main_app.py가 실제 포트를 ORNEL_PORT로 알려준다.
    (execution_overlay_window._overlay_url과 같은 방식이다.)"""
    import os
    try:
        port = int(os.environ.get("ORNEL_PORT") or 8000)
    except (TypeError, ValueError):
        port = 8000
    if not (1 <= port <= 65535):
        port = 8000
    # 앱 창 세션 비밀값(backend/session_secret.py) - 주소의 # 뒤는 서버로 가지 않고 이 창만 안다.
    from backend import session_secret
    return f"http://127.0.0.1:{port}/static/approval_toast.html{session_secret.fragment()}"

_lock = threading.Lock()
_window = None
# 사람이 ▶로 돌리는 실행 중이면 알림을 띄우지 않고 그 실행이 끝난 뒤에 띄운다(4차 점검 A6) - 항상 위 창이
# 오른쪽 아래(확인·저장·보내기 단추 자리)를 가려 사람의 실행이 엉뚱한 곳을 누른다. 서버가 판단 함수를 넣어 준다.
human_run_active = lambda: False   # noqa: E731
_deferred = False


def show_approval_notice(urgent: bool = False) -> bool:
    """승인 대기 알림을 띄운다. 사람 실행 중이면 미뤄 두고 False - 끝나면 flush_deferred_notice()가 띄운다.
    urgent: 그 실행 자신이 사람의 답을 기다린다(판단 질문) - 미루면 서로 기다리므로 바로 띄운다."""
    global _deferred
    try:
        busy = not urgent and bool(human_run_active())
    except Exception:
        busy = False
    if busy:
        _deferred = True
        return False
    return _show_now()


def flush_deferred_notice() -> bool:
    """미뤄 둔 알림이 있으면 지금 띄운다(사람 실행이 끝났을 때)."""
    global _deferred
    if not _deferred:
        return False
    _deferred = False
    return show_approval_notice()


def _show_now() -> bool:
    """승인 대기 알림 창을 띄운다. 이미 떠 있으면 아무것도 하지 않는다.

    창 하나가 대기 중인 요청을 스스로 폴링해서 보여주므로, 요청이 연달아 와도
    알림 창이 쌓이지 않는다. 창을 만들 수 없는 실행(테스트, CLI, 서버만 띄운
    경우)에서는 조용히 False를 돌려준다 - 알림이 안 떠도 승인 요청 자체는
    Ornel 안에 그대로 남으므로 실패시킬 이유가 없다."""
    global _window
    with _lock:
        try:
            import webview
        except Exception:
            # webview가 없으면 우리가 띄운 창도 있을 수 없다. 기억만 남아 있으면
            # 그 뒤로 영영 "이미 떠 있다"고 답하게 되므로 지운다.
            _window = None
            return False
        if _window is not None:
            # **사용자가 알림 창을 직접 닫았을 수 있다**(Alt+F4). pywebview는 닫힌 창을
            # webview.windows에서 빼므로(platforms/winforms.py의 on_closed), 거기 없으면
            # 이미 사라진 것이다. 기억을 그대로 두면 "이미 떠 있다"고 답하며 **그 뒤로
            # 영영 알림이 안 뜬다** - 승인 요청은 Ornel 안에 그대로 남아 있는데 사용자는
            # 그런 것이 있는 줄도 모르고, AI는 답을 기다리며 멈춰 있다.
            if _window in getattr(webview, "windows", ()):
                return True
            _window = None
        # 창이 하나도 없다면 pywebview가 안 돌고 있다는 뜻이다. 이때 create_window를
        # 부르면 webview.start()가 시작될 때까지 화면에 나타나지 않는 유령 창이 남는다.
        if not getattr(webview, "windows", None):
            return False
        x = y = None
        try:
            screen = webview.screens[0]
            # screen이 주는 값은 물리 픽셀인데 창 좌표는 논리 좌표다. 배율 200% 화면에서
            # 물리 픽셀을 그대로 쓰면 창이 화면 밖으로 나가 보이지 않는다.
            scale = (getattr(screen, "dpi", None) or 96) / 96.0
            x = int(screen.physical_width / scale) - NOTICE_WIDTH - NOTICE_MARGIN
            y = int(screen.physical_height / scale) - NOTICE_HEIGHT - NOTICE_MARGIN * 3
        except Exception:
            pass
        from .native_text import tr
        title = tr("RUNNIVE 승인 요청")      # 🌐 window_utils.OWN_FLOATING_TITLES에 두 언어 제목이 다 있다
        try:
            _window = webview.create_window(
                title,
                _notice_url(),
                width=NOTICE_WIDTH,
                height=NOTICE_HEIGHT,
                x=x,
                y=y,
                resizable=False,
                frameless=True,
                easy_drag=True,
                on_top=True,
                transparent=False,
                background_color="#FFFFFF",
                # 포커스를 가져오지 않는다. 사용자가 타자를 치고 있는데 키 입력이
                # 이 창으로 빨려 들어가면 알림이 아니라 방해다.
                focus=False,
            )
        except Exception as exc:
            print(f"[Ornel] 승인 알림 창을 표시하지 못했습니다: {exc}")
            _window = None
            return False
        try:
            # 화면 캡처에서 뺀다 - 사람 실행 중에 뜬 알림 글자가 그림·글자 조건에 걸리지 않게(4차 점검 A6).
            from .execution_overlay_window import _exclude_own_window_from_capture
            _window.events.shown += lambda: _exclude_own_window_from_capture(title)
        except Exception:
            pass
    return True


def hide_approval_notice() -> bool:
    """알림 창을 닫는다. 안 떠 있으면 아무것도 하지 않는다."""
    global _window, _deferred
    _deferred = False          # 답이 끝났다 - 미뤄 둔 알림도 필요 없다
    with _lock:
        win = _window
        _window = None
    if win is None:
        return False
    try:
        win.destroy()
    except Exception:
        pass
    return True


def notice_visible() -> bool:
    with _lock:
        return _window is not None
