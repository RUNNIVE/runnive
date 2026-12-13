# SPDX-FileCopyrightText: 2026 ORNel
# SPDX-License-Identifier: GPL-3.0-only
"""⌨ 한/영 키와 한/영 상태(2026-11-08 실제 키보드 시험).

사용자가 녹화 중 '안녕'(한글) → 한/영 → 'hello'를 쳤다. 실측으로 드러난 것:
  - 이 키보드의 한/영 키는 키보드 훅에 'right alt'로 잡힌다. 프로그램이 'right alt'를 보내면 한/영이 안 바뀌고
    Alt로 들어가 메모장이 창을 띄웠다 → 재생에서 한/영 전환이 사라지고 'hello'가 한글 자모로 들어간다.
    한/영 전용 키(VK_HANGUL)를 보내면 실제로 바뀐다.
  - Windows 11 메모장은 바깥 창의 입력기에 물으면 옛 한/영 값을 답하고, 바꿔도 실제 입력은 그대로였다(바꿨다고
    알리기까지 했다). 글자 칸(포커스 창)의 입력기는 맞게 답하고 바뀐다.
  - ⌨ 키보드 잡기는 한/영 키를 Alt 조합키로 잡았다.
"""
import inspect

import keyboard
import pytest

import window_utils


def test_한_영_키_판정():
    for name in ("hangul", "한/영", "ime hangul mode", "HANGUL"):
        assert window_utils.is_hangul_toggle_key(name, layout="0409")
    assert window_utils.is_hangul_toggle_key("right alt", layout="0412")
    assert not window_utils.is_hangul_toggle_key("right alt", layout="0409")    # 다른 자판의 오른쪽 Alt는 Alt(AltGr)
    assert not window_utils.is_hangul_toggle_key("left alt", layout="0412")
    assert not window_utils.is_hangul_toggle_key("a", layout="0412")


def test_입력기는_글자_칸의_것을_쓴다(monkeypatch):
    def fake_info(thread, info):
        info._obj.hwndFocus = 222                              # byref로 받은 구조체
        return True
    monkeypatch.setattr(window_utils._ime_user32, "GetGUIThreadInfo", fake_info)
    monkeypatch.setattr(window_utils._ime_user32, "IsChild", lambda parent, child: parent == 111 and child == 222)
    assert window_utils._typing_window(111, 7) == 222
    assert window_utils._typing_window(333, 7) == 333          # 다른 창의 포커스면 그 창 그대로
    assert "_typing_window(hwnd, thread)" in inspect.getsource(window_utils._ime_window)


@pytest.fixture
def engine(monkeypatch):
    from macro_core import MacroEngine
    e = MacroEngine()
    e.is_running = True
    sent = []
    monkeypatch.setattr(window_utils, "keyboard_layout", lambda hwnd=None: "0412")
    monkeypatch.setattr(window_utils, "tap_hangul_key", lambda: sent.append("VK_HANGUL"))
    monkeypatch.setattr(keyboard, "press", lambda k: sent.append(("press", k)))
    monkeypatch.setattr(keyboard, "release", lambda k: sent.append(("release", k)))
    monkeypatch.setattr(e, "_guard_bound_input", lambda *a, **k: None)
    e.sent = sent
    yield e
    e.is_running = False


def test_재생에서_한_영_키는_한_영_전용_키로_보낸다(engine):
    engine._press_replay_key("right alt")
    engine._release_replay_key("right alt")
    assert engine.sent == ["VK_HANGUL"]                       # Alt로 누르지도, 떼지도 않는다
    assert "right alt" not in engine._held_keys
    engine._press_replay_key("a")
    engine._release_replay_key("a")
    assert engine.sent[1:] == [("press", "a"), ("release", "a")]


def test_키보드_액션도_한_영_키는_한_영_전용_키로():
    import macro_core
    src = inspect.getsource(macro_core.MacroEngine)
    start = src.index('elif atype == "key_down":')
    body = src[start:src.index("self._sleep_with_check(interval, self.use_antiban)", start)]
    assert body.index("is_hangul_toggle_key(key_val)") < body.index("types_as_character(key_val)")
    assert "self._send_input(window_utils.tap_hangul_key)" in body


def test_키보드_잡기는_한국어_자판의_오른쪽_Alt를_한_영_키로_잡는다(monkeypatch):
    import backend.server as srv
    monkeypatch.setattr(window_utils, "keyboard_layout", lambda hwnd=None: "0412")
    srv._reset_key_capture_held()
    step = lambda kind: srv._key_capture_step(keyboard.KeyboardEvent(kind, 0, name="right alt"))
    assert step("down") == ("right alt", [])                  # 조합키로 기다리지 않고 바로 그 키 하나
    assert step("up") is None
    srv._reset_key_capture_held()


def test_녹화_검토에_자판과_시작_한_영을_준다():
    import backend.server as srv
    src = inspect.getsource(srv.get_pending_record)
    assert '"keyboard_layout"' in src and '"ime_hangul"' in src
