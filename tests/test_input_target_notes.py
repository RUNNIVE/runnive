# SPDX-FileCopyrightText: 2026 ORNel
# SPDX-License-Identifier: GPL-3.0-only
"""키보드 보안 브라우저·원격 PC 창에 입력할 때 한 번 알린다(4차 점검 C2·C3).

은행·관공서 키보드 보안 칸은 Ornel이 보낸 키를 받지 않거나 다른 값으로 바꾸는데 "붙여넣었습니다"만 떴다.
원격·가상 PC가 클립보드 넘기기를 막아 두면 붙여넣기에 원격 쪽 옛 내용이 들어갔다.
"""
import window_utils
from macro_core import MacroEngine


def _engine(monkeypatch, proc, guard=""):
    eng = MacroEngine()
    eng.dry_run = False
    eng.run_issues = eng._new_run_issues()
    eng._input_target_noted = set()
    notes = []
    eng.update_status = notes.append
    monkeypatch.setattr(window_utils, "foreground_window", lambda: 123)
    monkeypatch.setattr(window_utils, "window_process_name", lambda hwnd: proc)
    monkeypatch.setattr(window_utils, "keyboard_security_running", lambda: guard)
    return eng, notes


def test_키보드_보안이_돌면_브라우저_입력에서_한_번_알린다(monkeypatch):
    eng, notes = _engine(monkeypatch, "msedge.exe", guard="ckagentnxe.exe")
    eng._note_input_target()
    eng._note_input_target(paste=True)
    assert len(notes) == 1 and "키보드 보안" in notes[0] and "직접 입력" in notes[0]
    assert eng.run_issue_summary()["warnings"] == 1


def test_키보드_보안이_없거나_브라우저가_아니면_조용하다(monkeypatch):
    eng, notes = _engine(monkeypatch, "msedge.exe", guard="")
    eng._note_input_target()
    eng2, notes2 = _engine(monkeypatch, "notepad.exe", guard="ckagentnxe.exe")
    eng2._note_input_target()
    assert notes == [] and notes2 == []


def test_원격_PC_창에_붙여넣을_때만_한_번_알린다(monkeypatch):
    eng, notes = _engine(monkeypatch, "mstsc.exe")
    eng._note_input_target()                 # 키는 원격으로도 잘 간다 - 알리지 않는다
    assert notes == []
    eng._note_input_target(paste=True)
    eng._note_input_target(paste=True)
    assert len(notes) == 1 and "원격·가상 PC" in notes[0]


def test_리허설에서는_알리지_않는다(monkeypatch):
    eng, notes = _engine(monkeypatch, "mstsc.exe")
    eng.dry_run = True
    eng._note_input_target(paste=True)
    assert notes == []


def test_키보드_보안_확인은_프로세스_목록을_자주_훑지_않는다(monkeypatch):
    calls = []
    monkeypatch.setattr(window_utils, "running_process_names", lambda: calls.append(1) or {"ckagentnxe.exe"})
    monkeypatch.setitem(window_utils._KEYSEC_CACHE, "at", -1e9)
    assert window_utils.keyboard_security_running() == "ckagentnxe.exe"
    assert window_utils.keyboard_security_running() == "ckagentnxe.exe"
    assert calls == [1]


def test_붙여넣기와_키_입력이_알림을_거친다():
    import inspect
    assert "self._note_input_target(bg[0] if bg else None, paste=True)" in inspect.getsource(MacroEngine._paste_text)
    assert "self._note_input_target()" in inspect.getsource(MacroEngine)
