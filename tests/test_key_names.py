# SPDX-FileCopyrightText: 2026 ORNel
# SPDX-License-Identifier: GPL-3.0-only
"""⌨️ 키 이름이 **어디서 들어오든 매크로가 실제로 누를 수 있는 이름**이 되는가.

키 이름이 들어오는 길이 셋이고, 셋이 서로 다른 말을 썼다.
  1. 홈의 ⌨️ 키보드 캡처 - 키보드 라이브러리 이름("esc", "up").
  2. 액션 편집 창의 "키" 칸 - **브라우저** 이름("Escape", "ArrowUp", "Meta", " ").
  3. 매크로를 누르는 keyboard 라이브러리 - 1번 이름만 안다.

그래서 생긴 일(전부 실측):
  - 편집 창에서 ↑를 넣은 액션은 저장은 되는데 돌리면 "키를 보내지 못했습니다"만 뜨고 안 눌렸다.
  - 캡처를 안내대로 ESC로 끝내면 "esc" 키 액션이 하나 더 생겼다(무시 목록이 없는 이름 "escape"였다).
  - F7·Pause(앱 단축키)는 액션으로 들어가고, 아무도 안 쓰는 F11·F12는 캡처가 안 됐다.
  - 편집 창의 키 칸에서 ESC를 누르면 편집 창 자체가 닫혀서 ESC 액션을 만들 수 없었다.

진짜 키보드·마우스는 쓰지 않는다.
"""
import io
import os
import re
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

import keyboard
import macro_core
from macro_core import KEY_CAPTURE_RESERVED_KEYS, RECORDING_RESERVED_KEYS, normalize_key_name


def _pressable(name):
    try:
        keyboard.key_to_scan_codes(name)
        return True
    except ValueError:
        return False


# ── 브라우저 이름 → 누를 수 있는 이름 ─────────────────────────────────────
BROWSER_KEYS = ["ArrowUp", "ArrowDown", "ArrowLeft", "ArrowRight", " ", "Escape", "Meta",
                "Control", "PrintScreen", "ContextMenu", "HangulMode", "HanjaMode",
                "PageUp", "PageDown", "ScrollLock", "NumLock", "CapsLock", "AltGraph",
                "Spacebar", "OS", "Del"]


def test_편집_창이_받는_브라우저_키_이름은_전부_누를_수_있는_이름이_된다():
    못누름 = [(k, normalize_key_name(k)) for k in BROWSER_KEYS if not _pressable(normalize_key_name(k))]
    assert not 못누름, f"변경해도 누를 수 없는 이름: {못누름}"
    # 이 시험이 헛돌지 않게: 바꾸기 전에는 정말 못 누르던 이름이 섞여 있다
    assert not _pressable("ArrowUp") and not _pressable("Meta")


def test_이미_맞는_이름과_모르는_이름은_건드리지_않는다():
    """"up"·"enter"·"a"를 바꾸면 멀쩡하던 매크로가 깨진다. 모르는 이름은 실행 때 오류로 알려야
    하므로 조용히 다른 키로 바꾸지도 않는다."""
    for name in ["up", "enter", "a", "A", "f11", "ctrl", "space", "esc", "page down", "+", "1"]:
        assert normalize_key_name(name) == name, name
    assert normalize_key_name("없는키이름") == "없는키이름"
    assert normalize_key_name("") == "" and normalize_key_name(None) is None


# ── 실행: 이미 저장된 매크로도 ────────────────────────────────────────────
def _run_key_action(action):
    from tests.test_input_translation import _run
    return _run(action)


def test_브라우저_이름으로_저장된_키_액션도_실제로_눌린다():
    """편집 창으로 이미 만들어 저장해 둔 매크로에는 "ArrowUp"이 그대로 들어 있다. 실행하는 쪽에서도 바꾼다."""
    _, key_board, _, _ = _run_key_action({"type": "key_down", "key": "ArrowUp"})
    assert key_board.only("press_and_release")[0][0][0] == "up", key_board.calls
    _, key_board, _, _ = _run_key_action({"type": "key_down", "key": "ArrowLeft", "modifiers": ["shift"]})
    assert key_board.only("press_and_release")[0][0][0] == "shift+left", key_board.calls


def test_녹화_액션의_키_칸에_브라우저_이름이_있어도_눌린다():
    from tests.test_input_translation import _run
    _, key_board, _, _ = _run({"type": "record", "coords": [(0, 0), (0, 0)],
                               "buttons": ["key_down", "key_up"], "keys": ["ArrowDown", "ArrowDown"],
                               "intervals": [0, 0], "interval_units": ["s", "s"], "durations": [0, 0],
                               "paths": [None, None]})
    pressed = [call[0][0] for call in key_board.only("press")]
    assert pressed == ["down"], key_board.calls


def test_배경_입력도_Windows_키_이름을_안다():
    import window_utils
    assert window_utils._VK_NAMED.get(normalize_key_name("Meta")) == 0x5B


# ── 저장: 편집 창에서 넣은 키 ─────────────────────────────────────────────
def _server():
    import backend.server as server
    from macro_core import MacroEngine
    server.engine = MacroEngine()
    server.engine.update_status = lambda _message: None
    return server


def test_편집_창에서_넣은_키는_누를_수_있는_이름으로_저장된다():
    s = _server()
    res = s.create_action(s.ActionCreateRequest(action_type="key_down", coords=[[1, 2]], key="ArrowRight"))
    aid = res.get("action_id") or s.engine.action_order[-1]
    assert s.engine.actions[aid]["key"] == "right", s.engine.actions[aid]
    s.edit_action(s.ActionEditRequest(action_id=aid, key="Escape"))
    assert s.engine.actions[aid]["key"] == "esc", s.engine.actions[aid]


def test_편집_창의_키_칸에서_누른_ESC가_창을_닫지_않는다():
    """키 칸이 받은 키를 앱 전체 단축키(ESC=창 닫기)로 흘려보내면 ESC 액션을 만들 수 없다."""
    js = io.open(os.path.join(ROOT, "frontend", "main.js"), encoding="utf-8").read()
    start = js.index("getElementById('edit-key-value')")
    listener = js[start:js.index("}, 100);", start)]
    assert "stopPropagation()" in listener, listener


# ── ⌨️ 키보드 캡처 ─────────────────────────────────────────────────────────
def _capture(names):
    import mouse
    s = _server()
    s.engine.state = "WAITING_KEY"
    s._reset_key_capture_held()          # 잡기를 시작할 때처럼(_sync_capture_hooks) 눌린 키 기억을 비운다
    real = mouse.get_position
    mouse.get_position = lambda: (5, 5)
    try:
        for name in names:
            s._on_key_press_capture_locked(keyboard.KeyboardEvent("down", 0, name=name))
    finally:
        mouse.get_position = real
    return [s.engine.actions[a]["key"] for a in s.engine.action_order]


def test_캡처를_ESC로_끝내도_esc_키_액션이_생기지_않는다():
    assert _capture(["a", "esc"]) == ["a"]


def test_캡처는_앱_단축키를_빼고_나머지_키는_넣는다():
    got = _capture(["f7", "f8", "f9", "f10", "pause", "f11", "f12", "enter", "up"])
    assert got == ["f11", "f12", "enter", "up"], got


def test_캡처_무시_목록은_서버가_거는_단축키와_같다():
    """같은 목록을 두 곳에 두면 어긋난다(이번 사고가 그것이다). 단축키를 하나 더 걸거나 지우면 여기서 걸린다.
    캡처 중의 ESC는 캡처를 끝내는 키라 목록에 들어간다(녹화 목록과 다른 점은 그것 하나다)."""
    source = io.open(os.path.join(ROOT, "backend", "server.py"), encoding="utf-8").read()
    names = re.findall(r"(?:keyboard\.add_hotkey|_add_app_hotkey)\(\s*['\"]([^'\"]+)['\"]", source)
    from keyboard import _canonical_names
    registered = {_canonical_names.normalize_name(n) for n in names}
    assert registered, "server.py에서 단축키를 못 읽었다"
    assert set(KEY_CAPTURE_RESERVED_KEYS) == registered, (sorted(KEY_CAPTURE_RESERVED_KEYS), sorted(registered))
    assert set(KEY_CAPTURE_RESERVED_KEYS) - set(RECORDING_RESERVED_KEYS) == {"esc"}
    assert "KEY_CAPTURE_RESERVED_KEYS" in source[source.index("def _on_key_press_capture_locked"):
                                                 source.index("def _sync_capture_hooks")]


def test_녹화_액션의_키_칸을_고쳐도_누를_수_있는_이름으로_저장된다():
    s = _server()
    aid = "rec"
    s.engine.actions[aid] = {"id": aid, "name": "녹화", "type": "record", "coords": [(0, 0)],
                             "buttons": ["key_tap"], "keys": ["a"], "intervals": [0],
                             "interval_units": ["s"], "durations": [0], "paths": [None]}
    s.engine.action_order.append(aid)
    res = s.edit_action(s.ActionEditRequest(action_id=aid, keys=["ArrowUp"]))
    assert s.engine.actions[aid]["keys"] == ["up"], (res, s.engine.actions[aid])
