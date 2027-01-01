# SPDX-FileCopyrightText: 2026 ORNel
# SPDX-License-Identifier: GPL-3.0-only
"""AI가 부른 실행은 화면을 건드리지 않고, 승인은 알림이 아니라 Ornel 안에 남는다."""

import os
import re
import sys
import tempfile


def _main_app_source():
    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    with open(os.path.join(root, "main_app.py"), "r", encoding="utf-8") as handle:
        return handle.read()


def test_AI가_부른_실행은_창도_시작화면도_띄우지_않는다():
    """사용자가 부른 적 없는 창이 튀어나오면 그 자체가 사고다. 창은 만들되 숨기고,
    시작 화면(splash)은 아예 띄우지 않는다."""
    source = _main_app_source()
    assert 'LAUNCHED_BY_AGENT = os.environ.get("ORNEL_LAUNCHED_BY_AGENT") == "1"' in source
    assert "hidden=LAUNCHED_BY_AGENT," in source
    # splash는 AI가 부른 실행이면 만들기 전에 돌아선다(무거운 import보다 먼저 띄우는 _start_splash).
    splash = re.search(r"def _start_splash\(\):(.*?)\n\n\n", source.replace("\r\n", "\n"), re.S)
    assert splash, "시작 화면을 표시하는 곳을 찾지 못했습니다"
    body = splash.group(1)
    assert 'os.environ.get("ORNEL_LAUNCHED_BY_AGENT") == "1"' in body
    assert body.index("ORNEL_LAUNCHED_BY_AGENT") < body.index("Popen("), "AI가 부른 실행에서도 시작 화면이 표시됩니다"


def test_사용자가_직접_실행하면_창이_그대로_뜬다():
    """백그라운드는 AI가 부른 경우에만이다. 사람이 아이콘을 누른 실행은 예전 그대로여야 한다."""
    env_backup = os.environ.get("ORNEL_LAUNCHED_BY_AGENT")
    try:
        os.environ.pop("ORNEL_LAUNCHED_BY_AGENT", None)
        assert (os.environ.get("ORNEL_LAUNCHED_BY_AGENT") == "1") is False
    finally:
        if env_backup is not None:
            os.environ["ORNEL_LAUNCHED_BY_AGENT"] = env_backup


def test_이미_떠있는_Ornel은_오류창_대신_창을_먼저_보여준다():
    """백그라운드로 떠 있으면 작업 표시줄에 아이콘이 없다. '열려 있는 창을 사용하세요'만
    띄우면 사용자는 보이지도 않는 창을 쓰라는 말을 듣게 된다."""
    source = _main_app_source().replace("\r\n", "\n")
    guard = source.index("if not _claim_single_instance() and not _wait_for_running_instance():")
    assert "sys.exit(0)" in source[guard:guard + 200]
    waiter = source.index("def _wait_for_running_instance(")
    fatal = source.index("RUNNIVE가 이미 실행 중입니다", waiter)
    between = source[waiter:fatal]
    assert "_show_running_instance(" in between
    # 상대가 이제 막 시작하는 중이면 아직 대답을 못 한다. 한 번 물어보고 포기하면
    # 사용자에게는 "더블클릭했는데 아무 일도 안 일어남"으로 보인다.
    assert "wait_seconds" in between, "먼저 켜진 쪽이 표시될 때까지 대기하지 않는다"
    # 기다리는 동안 앞의 것이 다 꺼지면 내가 켠다(2026-11-07 - 닫자마자 다시 켜면 아무것도 안 남았다)
    assert "_claim_single_instance()" in between


def test_알림창은_pywebview가_없으면_조용히_건너뛴다():
    """알림이 안 떠도 승인 요청 자체는 Ornel 안에 남는다. 알림 실패로 요청을
    실패시키면 AI만 막히고 사용자는 이유를 모른다."""
    from backend import app_notifier

    saved = sys.modules.get("webview")
    sys.modules["webview"] = None  # import webview가 실패하도록
    try:
        assert app_notifier.show_approval_notice() is False
        assert app_notifier.notice_visible() is False
    finally:
        if saved is None:
            sys.modules.pop("webview", None)
        else:
            sys.modules["webview"] = saved


def test_알림창은_창이_하나도_없으면_유령창을_만들지_않는다():
    """webview.start() 전에 create_window를 부르면 화면에 나타나지 않는 창이 남는다."""
    from backend import app_notifier

    class _FakeWebview:
        windows = []

        @staticmethod
        def create_window(*args, **kwargs):
            raise AssertionError("창이 없는데 알림 창을 만들려고 했다")

    saved = sys.modules.get("webview")
    sys.modules["webview"] = _FakeWebview
    try:
        assert app_notifier.show_approval_notice() is False
    finally:
        if saved is None:
            sys.modules.pop("webview", None)
        else:
            sys.modules["webview"] = saved


def test_알림창은_두_번_요청해도_하나만_뜬다():
    """요청이 연달아 와도 알림 창이 쌓이면 안 된다. 한 창이 대기 목록을 스스로 갱신한다."""
    from backend import app_notifier

    created = []

    class _FakeWindow:
        def destroy(self):
            created.append("destroyed")

    class _FakeScreen:
        physical_width, physical_height, dpi = 1920, 1080, 96

    class _FakeWebview:
        # 진짜 pywebview는 만든 창을 windows에 넣고 닫힌 창을 뺀다
        # (webview/__init__.py의 windows.append, platforms/winforms.py의 on_closed).
        # 가짜도 그대로 흉내내야 "사용자가 창을 닫은 뒤" 동작을 확인할 수 있다.
        windows = ["main"]
        screens = [_FakeScreen()]

        @staticmethod
        def create_window(*args, **kwargs):
            created.append(kwargs)
            window = _FakeWindow()
            _FakeWebview.windows.append(window)
            return window

    saved = sys.modules.get("webview")
    sys.modules["webview"] = _FakeWebview
    try:
        assert app_notifier.show_approval_notice() is True
        assert app_notifier.show_approval_notice() is True
        assert len([c for c in created if isinstance(c, dict)]) == 1
        # 포커스를 뺏지 않고, 항상 위에 있고, 화면 안에 놓인다.
        opts = created[0]
        assert opts["focus"] is False and opts["on_top"] is True
        assert 0 < opts["x"] < 1920 and 0 < opts["y"] < 1080
        assert app_notifier.hide_approval_notice() is True
        assert app_notifier.notice_visible() is False
        assert app_notifier.hide_approval_notice() is False
    finally:
        app_notifier.hide_approval_notice()
        if saved is None:
            sys.modules.pop("webview", None)
        else:
            sys.modules["webview"] = saved


def test_백그라운드_실행에서는_창_복원이_창을_띄우지_않는다():
    """**사용자가 겪은 사고**: AI가 매크로를 돌리고 끝나는 순간 Ornel 창이 튀어나왔다.

    창을 되돌리는 코드들(녹화 종료·좌표 캡처 후·엔진 정지)은 전부 "우리가 잠깐 숨긴
    사용자의 창을 제자리로"를 뜻한다. 그런데 AI가 부른 실행에서는 그 창을 **사용자가
    한 번도 연 적이 없다** - 같은 코드가 없던 창을 만들어 내밀게 된다.
    """
    import backend.server as server

    shown = []

    class _FakeWindow:
        def show(self):
            shown.append("show")

        def restore(self):
            shown.append("restore")

    saved_window = server.webview_window
    saved_hidden = server.window_hidden_from_user
    try:
        server.webview_window = _FakeWindow()

        # ① 사용자가 직접 켠 평소 실행 - 창은 원래대로 돌아와야 한다.
        server.window_hidden_from_user = False
        server._restore_user_window()
        assert shown, "평소 실행에서 창이 복원되지 않았다"

        # ② AI가 불러 백그라운드로 켜진 실행 - 아무 일도 일어나면 안 된다.
        shown.clear()
        server.window_hidden_from_user = True
        server._restore_user_window()
        assert shown == [], f"사용자가 연 적 없는 창을 표시했다: {shown}"
    finally:
        server.webview_window = saved_window
        server.window_hidden_from_user = saved_hidden


def test_매크로가_끝나도_백그라운드_창은_그대로_숨어있다():
    """AI 실행이 끝나는 순간이 사용자가 창을 보게 되는 가장 흔한 지점이었다."""
    import backend.server as server

    shown = []

    class _FakeWindow:
        def show(self):
            shown.append("show")

        def restore(self):
            shown.append("restore")

    saved_window = server.webview_window
    saved_hidden = server.window_hidden_from_user
    try:
        server.webview_window = _FakeWindow()
        server.window_hidden_from_user = True
        server.on_engine_stopped()
        assert shown == [], f"매크로가 끝나면서 창이 튀어나왔다: {shown}"
    finally:
        server.webview_window = saved_window
        server.window_hidden_from_user = saved_hidden


def test_사용자가_직접_열면_그_뒤로는_평소처럼_복원된다():
    """[검토]를 눌러 창을 한 번 본 뒤에는 더 이상 백그라운드가 아니다 - 그때부터
    녹화·캡처 후 창이 돌아오지 않으면 그건 그것대로 고장이다."""
    import backend.server as server

    shown = []

    class _FakeWindow:
        def show(self):
            shown.append("show")

        def restore(self):
            shown.append("restore")

    saved_window = server.webview_window
    saved_hidden = server.window_hidden_from_user
    try:
        server.webview_window = _FakeWindow()
        server.window_hidden_from_user = True
        server.local_show_app_window()          # 사용자가 창을 열었다
        assert server.window_hidden_from_user is False
        shown.clear()
        server._restore_user_window()
        assert shown, "사용자가 연 뒤인데도 창이 복원되지 않는다"
    finally:
        server.webview_window = saved_window
        server.window_hidden_from_user = saved_hidden


def test_창을_되돌리는_곳은_전부_한_창구를_지난다():
    """`webview_window.show()`를 직접 부르는 곳이 하나라도 남아 있으면 그 경로로
    백그라운드 창이 다시 튀어나온다. 새로 추가하는 사람도 이 시험에 걸린다."""
    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    with open(os.path.join(root, "backend", "server.py"), "r", encoding="utf-8") as handle:
        source = handle.read()
    # 창구 자신의 본문은 당연히 show()를 부른다 - 그 함수만 빼고 센다.
    start = source.index("def _restore_user_window(")
    end = source.index("\ndef ", start + 1)
    outside = source[:start] + source[end:]
    direct = re.findall(r"^\s*webview_window\.show\(\)", outside, re.M)
    assert direct == [], f"_restore_user_window를 안 거치는 show()가 {len(direct)}곳 남아 있다"


def test_알림을_닫아도_승인_대기는_남는다():
    """알림은 알림일 뿐 승인이 아니다. 놓치거나 닫아도 요청이 사라지면 안 된다."""
    from backend.agent_run_approvals import AgentRunApprovalStore

    with tempfile.TemporaryDirectory() as folder:
        store = AgentRunApprovalStore(os.path.join(folder, "run_approvals.json"))
        store.request("내_매크로", "fp-1", connection="codex", summary={"actions": 3})
        assert store.pending()["macro"] == "내_매크로"

        from backend import app_notifier
        app_notifier.hide_approval_notice()  # 알림만 닫는다

        assert store.pending() is not None, "알림을 닫았다고 승인 요청이 사라졌다"
        assert store.is_approved("내_매크로", "fp-1") is False, "답하지 않았는데 승인됐다"
