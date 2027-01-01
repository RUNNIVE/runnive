# SPDX-FileCopyrightText: 2026 ORNel
# SPDX-License-Identifier: GPL-3.0-only
"""비밀값 붙여넣기를 클립보드에 남기지 않는다 (3차 점검 F2).

비밀값 붙여넣기가 클립보드에 평문으로 남아 Win+V 기록·클라우드 클립보드·휴대폰 동기화로 퍼졌고, 뒤이은
'변수에 값 저장(클립보드)'이 그 비밀을 변수에 담는 우회로였다. 지키는 것:
  - 비밀값이 든 붙여넣기만 '기록·동기화하지 말 것' 형식을 달아 넣는다(보통 붙여넣기는 예전 그대로)
  - 붙여넣은 뒤 잠시 지나 그사이 아무도 안 바꿨으면 비운다 - 사용자가 그 틈에 복사한 것은 지우지 않는다
  - 그때까지 '변수에 값 저장(클립보드)'은 담지 않고 알린다
(실제 클립보드는 건드리지 않는다 - Windows 함수를 가짜로 바꿔 본다.)
"""
import pytest
from macro_core import MacroTriggerException
import threading

import macro_core
from macro_core import MacroEngine


class _FakeKeyboard:
    def press_and_release(self, combo):
        pass


def _engine(monkeypatch):
    engine = MacroEngine()
    engine.update_status = lambda _m: None
    notes = []
    engine._log_and_notify = lambda message, *a, **k: notes.append(message)
    engine._guard_bound_input = lambda *a, **k: None
    engine.secret_resolver = lambda text: text.replace("${비밀:사내}", "S3cret-pw!")
    monkeypatch.setattr(macro_core, "keyboard", _FakeKeyboard())
    put = []
    engine._set_clipboard_text = lambda text, sensitive=False, private=False: put.append((text, sensitive, private)) or 41
    engine._save_user_clipboard = lambda: None
    return engine, put, notes


def test_비밀값_붙여넣기만_기록하지_말라고_표시하고_비운다(monkeypatch):
    engine, put, _notes = _engine(monkeypatch)
    # 붙여넣기는 실행 중에만 일어난다 - 멈춘 엔진은 입력을 내보내지 않는다(_send_input, 라운드 4)
    engine.is_running = True
    forgotten = []
    engine._forget_secret_clipboard = lambda seq: forgotten.append(seq)
    engine._paste_text({"type": "paste", "source": "text", "text": "안녕하세요"}, None)
    engine._paste_text({"type": "paste", "source": "text", "text": "${비밀:사내}"}, None)
    # 보통 글도 Win+V 기록·클라우드에서는 뺀다(private, 4차 점검 B5). 감시 프로그램까지 건너뛰게 하는 것은 비밀값만.
    assert put == [("안녕하세요", False, True), ("S3cret-pw!", True, False)]
    assert forgotten == [41]


def test_비밀_입력도_비밀값으로_본다():
    engine = MacroEngine()
    engine._run_secret_inputs = {"암호": "x"}
    assert engine._mentions_secret("${암호}") and engine._mentions_secret("id ${비밀:사내}")
    assert not engine._mentions_secret("${이름} 님")


def test_그사이_바뀌지_않았을_때만_비운다(monkeypatch):
    engine = MacroEngine()
    sequence = {"now": 41}
    emptied = []
    monkeypatch.setattr(MacroEngine, "_clipboard_sequence", staticmethod(lambda: sequence["now"]))
    monkeypatch.setattr(macro_core, "SECRET_CLIPBOARD_CLEAR_SECONDS", 0.05)

    class _User32:
        def OpenClipboard(self, _h): return True
        def EmptyClipboard(self): emptied.append(1); return True
        def CloseClipboard(self): return True

    class _Windll:
        user32 = _User32()

    monkeypatch.setattr(macro_core.ctypes, "windll", _Windll(), raising=False)
    done = threading.Event()
    real_timer = threading.Timer

    def timer(seconds, fn):
        def run():
            fn()
            done.set()
        return real_timer(seconds, run)

    monkeypatch.setattr(macro_core.threading, "Timer", timer)
    engine._forget_secret_clipboard(41)
    assert engine._clipboard_holds_secret()
    assert done.wait(2)
    assert emptied == [1] and not engine._clipboard_holds_secret()

    done.clear()
    engine._forget_secret_clipboard(41)
    sequence["now"] = 42                                    # 사용자가 그사이 다른 것을 복사했다
    assert done.wait(2)
    assert emptied == [1]                                   # 지우지 않는다


def test_비밀값이_남아_있으면_값_담기가_담지_않는다(monkeypatch):
    engine, _put, notes = _engine(monkeypatch)
    engine._secret_clipboard_seq = 41
    monkeypatch.setattr(MacroEngine, "_clipboard_sequence", staticmethod(lambda: 41))
    monkeypatch.setattr(MacroEngine, "_get_clipboard_text", staticmethod(lambda: "S3cret-pw!"))
    engine.variables = {}
    with pytest.raises(MacroTriggerException):     # 거절하면 그 액션에서 멈춘다(4차 점검 A5)
        engine._capture_value({"type": "capture_value", "source": "clipboard", "var_name": "v", "name": "저장"})
    assert "v" not in engine.variables or engine.variables.get("v") != "S3cret-pw!"
    assert any("보안 키가 있어" in str(n) for n in notes), notes


def test_기록하지_말라는_형식_세_개를_단다():
    calls = []

    class _U:
        def __init__(self):
            self.RegisterClipboardFormatW = self._reg
            self.SetClipboardData = lambda fmt, h: calls.append(("set", fmt)) or 1

        @staticmethod
        def _reg(name):
            calls.append(("reg", name))
            return 50000 + len(calls)

    class _K:
        GlobalAlloc = staticmethod(lambda flags, size: 7)
        GlobalLock = staticmethod(lambda h: None)
        GlobalUnlock = staticmethod(lambda h: True)
        GlobalFree = staticmethod(lambda h: None)

    user32 = _U()
    user32.RegisterClipboardFormatW.argtypes = None
    MacroEngine._mark_clipboard_private(user32, _K())
    assert [c[1] for c in calls if c[0] == "reg"] == list(macro_core.SECRET_CLIPBOARD_FORMATS)
    assert len([c for c in calls if c[0] == "set"]) == 3
