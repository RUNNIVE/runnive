# SPDX-FileCopyrightText: 2026 ORNel
# SPDX-License-Identifier: GPL-3.0-only
"""📰 '만든 뒤 바뀐 규칙' 안내는 그 매크로가 쓰는 기능에 걸리는 것만 알린다(2026-11-07 실제 화면으로 확인).

.ams 작업(AI가 만든 것·내장 예제·꾸러미)은 판 기록이 없어 '가장 옛 판'으로 보인다. 예전엔 그래서 처음 써 보는 사람이
내장 예제(메모장에 인사하기)를 돌리자마자 변수 조건 '007'·'숫자만 뽑기'·기호 키·검은 화면·F10까지 다섯 줄 안내를 봤다 -
예제는 그중 아무것도 쓰지 않는다.
"""
import os

import release_notes
import script_format
from macro_core import MacroEngine

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def _notes(eng):
    notes, seen = [], set()
    eng.update_status = notes.append
    eng.behavior_notice_seen = lambda macro, cid: (macro, cid) in seen or seen.add((macro, cid))
    return eng._note_behavior_changes(), notes


def test_내장_예제는_처음_돌려도_바뀐_규칙_안내가_없다():
    path = os.path.join(ROOT, "examples", "예제 - 메모장에 인사하기.ams")
    data = script_format.parse_script(open(path, encoding="utf-8").read())
    eng = MacroEngine()
    eng.macro_name = "예제 - 메모장에 인사하기"
    eng.actions, eng.conditions = data["actions"], data["conditions"]
    assert eng.saved_with == ""                                    # 판 기록이 없는 .ams
    fresh, notes = _notes(eng)
    assert fresh == [] and notes == []


def test_쓰는_기능에_걸리는_규칙만_알린다():
    eng = MacroEngine()
    eng.macro_name = "정산"
    eng.actions = {"a": {"type": "key_down", "key": "@"}, "b": {"type": "key_down", "key": "enter"}}
    eng.conditions = [{"cond_type": "image"}]
    fresh, notes = _notes(eng)
    assert {c["id"] for c in fresh} == {"symbol-key-typed", "black-screen-wait"}
    assert "F10" not in notes[0] and "007" not in notes[0]


def test_녹화의_기호_키도_걸린다():
    state = {"actions": {"r": {"type": "record", "events": [{"type": "key_down", "key": "!"}]}}, "conditions": []}
    assert release_notes.macro_uses("symbol-key-typed", state)
    state["actions"]["r"]["events"] = [{"type": "key_down", "key": "a"}]
    assert not release_notes.macro_uses("symbol-key-typed", state)


def test_규칙마다_어느_매크로에_걸리는지_정해_두었다():
    """새 규칙을 더하면 release_notes._USES에도 더한다 - 안 정하면 모든 매크로에 알리게 된다(모르는 규칙은 알리는 쪽)."""
    missing = [c["id"] for c in release_notes.BEHAVIOR_CHANGES if c["id"] not in release_notes._USES]
    assert missing == [], missing
