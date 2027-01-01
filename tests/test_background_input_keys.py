# SPDX-FileCopyrightText: 2026 ORNel
# SPDX-License-Identifier: GPL-3.0-only
"""배경 입력(창에 직접 메시지 보내기)이 **못 보냈을 때 말을 하는가**, 그리고
풀릴 수 없는 창 바인딩을 저장 시점에 막는가.
"""
import asyncio
import ctypes
import os
import sys

import window_utils


class _FakeUser32:
    """PostMessageW만 기록한다. 실제 창에 아무것도 보내지 않는다."""

    def __init__(self):
        self.posted = []

    def PostMessageW(self, hwnd, msg, wparam, lparam):
        self.posted.append((hwnd, msg, wparam, lparam))
        return 1

    # 글자 -> VK 변환은 실제 OS 것을 쓴다(키보드 배열에 따라 달라지는 부분이라).
    VkKeyScanW = staticmethod(ctypes.windll.user32.VkKeyScanW) if os.name == "nt" else None


def _send(key, modifiers=None):
    fake = _FakeUser32()
    original = window_utils.user32
    window_utils.user32 = fake
    try:
        return window_utils.send_background_key(0, key, modifiers), fake.posted
    finally:
        window_utils.user32 = original


def test_보낼_수_있는_키는_보내고_True를_돌려준다():
    for key, modifiers in (("enter", []), ("f5", []), ("a", []), ("a", ["ctrl"])):
        sent, posted = _send(key, modifiers)
        assert sent is True, f"{key!r}를 전송하지 못했다고 합니다"
        assert posted, f"{key!r}에 아무 메시지도 전송하지 않았습니다"


def test_모르는_키는_조용히_넘어가지_않고_False를_돌려준다():
    """예전에는 아무것도 안 보내고 아무 말도 없었다 - 키가 하나도 안 눌렸는데
    매크로는 성공한 것처럼 계속 갔다. 앞으로 내보내는 경로는 예외를 내서 부르는
    쪽이 알려주는데(macro_core의 key_down 갈래), 배경 입력만 말이 없었다.
    도움말은 "키가 안 쳐졌으면 상태줄에 '키를 보내지 못했습니다'가 뜬다"고 한다."""
    for key in ("f13", "다른PC에서온키이름", "", "ctrl+shift+q"):
        sent, posted = _send(key)
        assert sent is False, f"{key!r}를 전송했다고 합니다"
        assert not posted, f"{key!r}로 메시지 {len(posted)}개를 전송했습니다"


def test_못_보내는_키에_수식키만_남기지_않는다():
    """Ctrl만 눌렀다 떼면 대상 앱에는 의미 없는 입력만 남는다."""
    sent, posted = _send("f13", ["ctrl"])
    assert sent is False
    assert not posted, f"수식키 메시지 {len(posted)}개가 남았습니다"


def test_엔진이_배경_키_실패를_알린다():
    """함수가 False를 돌려줘도 부르는 쪽이 무시하면 사용자는 여전히 모른다."""
    with open("macro_core.py", encoding="utf-8") as handle:
        source = handle.read()
    calls = source.count("window_utils.send_background_key(")
    guarded = source.count("if not window_utils.send_background_key(")
    # 붙여넣기의 Ctrl+V는 항상 보낼 수 있는 한 글자라 검사 대상이 아니다.
    assert guarded >= calls - 1, (
        f"send_background_key 호출 {calls}곳 중 {guarded}곳만 실패를 확인합니다 — "
        "나머지는 키가 안 눌려도 알림 없이 넘어갑니다.")
    assert "배경 입력이 모르는 키 이름입니다" in source, \
        "실패를 알리는 문구가 없습니다."


def test_창제목_없는_바인딩은_저장에서_막는다():
    """window_utils.resolve_window는 빈 제목을 아예 거절한다("아무 창이나"가 되면
    위험해서). 그런데 저장은 그대로 받아줘서, 실행할 때 "바인딩된 창을 찾을 수
    없습니다: ''"만 떴다 - 프로그램은 멀쩡히 열려 있는데 따옴표 안이 비어 있다."""
    assert window_utils.resolve_window("", "notepad.exe") is None, \
        "빈 제목을 거절하지 않습니다 — '아무 창이나'가 됩니다."

    os.environ.setdefault("ORNEL_DATA_DIR", "")
    import backend.server as server
    if server.engine is None:
        asyncio.run(server.startup_event())
    base = {"align_enabled": False, "align_x": 0, "align_y": 0,
            "align_width": 1280, "align_height": 720}

    def edit(**binding):
        return server.edit_cycle(server.CycleEditRequest(
            cycle_index=0, window_binding=dict(base, **binding)))

    blocked = edit(enabled=True, title_pattern="", process_name="notepad.exe")
    assert blocked.get("status") == "error", \
        "제목 없이 켠 바인딩을 저장했습니다 — 실행 시점에 절대 풀리지 않습니다."
    assert "창 제목" in blocked.get("message", "")

    assert edit(enabled=True, title_pattern="메모장").get("status") == "updated"
    assert edit(enabled=False, title_pattern="").get("status") == "updated"


# ── 🧪 시험 버튼이 "안 보냈다"를 감추지 않는가 ────────────────────────────────
def _시험버튼(key, modifiers=None):
    """수정 창의 🧪 테스트 버튼이 부르는 엔드포인트를 그대로 태운다."""
    import tempfile
    os.environ.setdefault("ORNEL_DATA_DIR",
                          os.path.join(tempfile.gettempdir(), "ornel_tests"))
    sys.path.insert(0, os.getcwd())
    import backend.server as srv
    if srv.engine is None:
        srv.engine = srv.MacroEngine()

    보낸것 = []
    원래 = (srv.window_utils.send_background_key, srv.window_utils.resolve_window,
          srv.window_utils.get_client_rect_on_screen, srv.window_utils.find_windows)
    원래액션 = dict(srv.engine.actions)
    원래사이클 = list(srv.engine.cycles)
    원래번호 = getattr(srv.engine, "current_cycle_idx", 0)
    try:
        srv.window_utils.find_windows = lambda *a, **k: [
            {"hwnd": 777, "title": "표적창", "process": "x.exe"}]
        srv.window_utils.get_client_rect_on_screen = lambda h: (0, 0, 800, 600)

        def _가짜키(hwnd, key_name, mods=None):
            보낸것.append((key_name, tuple(mods or ())))
            # 실제 함수와 같은 계약: 아는 이름만 True
            return bool(key_name) and (len(key_name) == 1 or key_name in
                                       ("enter", "esc", "tab", "space", "f1"))

        srv.window_utils.send_background_key = _가짜키
        srv.engine.actions = {"A": {"id": "A", "name": "키액션", "type": "key_down",
                                    "key": key, "modifiers": modifiers or [],
                                    "coords": [], "input_mode": "background"}}
        srv.engine.cycles = [{"name": "c", "actions": [{"action_id": "A"}],
                              "window_binding": {"enabled": True,
                                                 "title_pattern": "표적창"}}]
        srv.engine.current_cycle_idx = 0
        답 = srv.test_background_input(
            srv.BackgroundInputTestRequest(action_id="A"))
        return 답, 보낸것
    finally:
        (srv.window_utils.send_background_key, srv.window_utils.resolve_window,
         srv.window_utils.get_client_rect_on_screen, srv.window_utils.find_windows) = 원래
        srv.engine.actions = 원래액션
        srv.engine.cycles = 원래사이클
        srv.engine.current_cycle_idx = 원래번호


def test_모르는_키면_보냈다고_하지_않는다():
    """**이 버튼이 존재하는 이유가 "정말 닿았나"를 확인하는 것이다.**

    모르는 키 이름이면 아무것도 안 나가는데 "보냈습니다"라고 답하면, 사용자는 대상
    창에 아무 반응이 없는 것을 보고 "이 앱에는 배경 입력이 안 되는구나"라고 결론
    내린다 - 실제로는 키 이름만 고치면 될 일이었다. 진단 도구가 틀린 진단을 내리는
    것이 가장 나쁘다.
    """
    답, _ = _시험버튼("f13없는키")
    assert 답.get("status") != "sent", "전송하지 않았는데 전송했다고 합니다: %s" % 답
    말 = str(답.get("message") or "")
    assert "키" in 말, "무엇이 문제인지 안 알려줍니다: %s" % 답
    assert "배경 입력" in 말, (
        "창 탓으로 오해할 여지를 안 제거합니다 - 이 버튼은 창을 시험하는 용도입니다: %s" % 답)


def test_아는_키는_예전처럼_보냈다고_한다():
    답, 보낸것 = _시험버튼("a")
    assert 답.get("status") == "sent", 답
    assert 보낸것 == [("a", ())], 보낸것


def test_조합키도_그대로_전달된다():
    답, 보낸것 = _시험버튼("c", ["ctrl"])
    assert 답.get("status") == "sent", 답
    assert 보낸것 == [("c", ("ctrl",))], 보낸것
