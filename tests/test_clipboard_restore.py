# SPDX-FileCopyrightText: 2026 ORNel
# SPDX-License-Identifier: GPL-3.0-only
"""붙여넣기가 사용자의 클립보드를 지우지 않고, 보통 글도 Win+V 기록에 쌓이지 않는다(4차 점검 B5).

예전엔 붙여넣기마다 클립보드를 비우고 덮기만 했다 - 실행이 끝나면 사람이 복사해 둔 것이 사라졌고,
고객 이름·주소가 Win+V 기록과 클라우드 클립보드에 쌓였다.
"""
import time

import macro_core
from macro_core import MacroEngine


def _engine(monkeypatch, clip):
    eng = MacroEngine()
    monkeypatch.setattr(macro_core, "SECRET_CLIPBOARD_CLEAR_SECONDS", 0.02)
    monkeypatch.setattr(MacroEngine, "_clipboard_sequence", staticmethod(lambda: clip["seq"]))
    monkeypatch.setattr(MacroEngine, "_get_clipboard_text", staticmethod(lambda: clip["text"]))
    monkeypatch.setattr(MacroEngine, "_clipboard_has_text", lambda self: clip["text"] is not None)

    def put(text, sensitive=False, private=False, attempts=4):
        clip["text"], clip["seq"] = text, clip["seq"] + 1
        clip.setdefault("puts", []).append((text, sensitive, private))
        return clip["seq"]
    monkeypatch.setattr(MacroEngine, "_set_clipboard_text", staticmethod(put))
    eng._clip_saved = None
    eng._clip_own_seq = None
    return eng


def _paste(eng, clip, text):
    eng._save_user_clipboard()
    eng._clip_own_seq = MacroEngine._set_clipboard_text(text, private=True)


def _settle():
    time.sleep(0.15)


def test_아무도_안_바꿨으면_실행_전_글자로_되돌린다(monkeypatch):
    clip = {"text": "내가 복사한 것", "seq": 10}
    eng = _engine(monkeypatch, clip)
    _paste(eng, clip, "홍길동")
    _paste(eng, clip, "서울시")
    eng._restore_user_clipboard()
    _settle()
    assert clip["text"] == "내가 복사한 것"
    assert clip["puts"][-1] == ("내가 복사한 것", False, True)    # 되돌린 것도 기록에 또 쌓이지 않게


def test_그사이_새로_복사했으면_그대로_둔다(monkeypatch):
    clip = {"text": "옛것", "seq": 10}
    eng = _engine(monkeypatch, clip)
    _paste(eng, clip, "홍길동")
    clip["text"], clip["seq"] = "사용자가 새로 복사", clip["seq"] + 1
    eng._restore_user_clipboard()
    _settle()
    assert clip["text"] == "사용자가 새로 복사"


def test_그림처럼_글자가_아니었으면_되돌리지_않는다(monkeypatch):
    clip = {"text": None, "seq": 10}
    eng = _engine(monkeypatch, clip)
    _paste(eng, clip, "홍길동")
    eng._restore_user_clipboard()
    _settle()
    assert clip["text"] == "홍길동"
    assert len(clip["puts"]) == 1


def test_붙여넣지_않은_실행은_건드리지_않는다(monkeypatch):
    clip = {"text": "그대로", "seq": 10}
    eng = _engine(monkeypatch, clip)
    eng._restore_user_clipboard()
    _settle()
    assert "puts" not in clip


def test_보통_글은_기록_클라우드_형식만_단다():
    calls = []

    class _U:
        def __init__(self):
            self.RegisterClipboardFormatW = lambda name: calls.append(name) or 50000 + len(calls)
            self.SetClipboardData = lambda fmt, h: 1

    class _K:
        GlobalAlloc = staticmethod(lambda flags, size: 7)
        GlobalLock = staticmethod(lambda h: None)
        GlobalUnlock = staticmethod(lambda h: True)
        GlobalFree = staticmethod(lambda h: None)

    MacroEngine._mark_clipboard_private(_U(), _K(), macro_core.HISTORY_CLIPBOARD_FORMATS)
    assert calls == ["CanIncludeInClipboardHistory", "CanUploadToCloudClipboard"]
    assert "ExcludeClipboardContentFromMonitorProcessing" not in calls   # 원격 데스크톱 클립보드 넘기기를 막지 않는다


def test_실행이_끝날_때_되돌린다():
    import inspect
    src = inspect.getsource(MacroEngine._finalize_started_run)
    assert "self._restore_user_clipboard()" in src
    paste = inspect.getsource(MacroEngine._paste_text)
    assert "self._save_user_clipboard()" in paste and "private=True" in paste
