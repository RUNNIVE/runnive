# SPDX-FileCopyrightText: 2026 ORNel
# SPDX-License-Identifier: GPL-3.0-only
"""📰 업데이트로 바뀐 규칙 때문에 실패했으면 첫 실패에서 짚어 준다(개선_계획_4차.md F2 남은 것)."""
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

import release_notes
from macro_core import MacroEngine


def test_규칙마다_실패할_수_있는_단계_종류가_있다():
    by_id = {c["id"]: c for c in release_notes.BEHAVIOR_CHANGES}
    assert "key_down" in by_id["symbol-key-typed"]["affects"]
    assert not by_id["idle-f10"].get("affects")                     # 실패와 상관없는 규칙은 짚지 않는다
    assert [c["id"] for c in release_notes.changes_for_failure("", "key_down")] == ["symbol-key-typed"]
    assert release_notes.changes_for_failure("9.9.9", "key_down") == []   # 그 판 뒤에 저장한 매크로면 없다


def test_첫_실패에서만_실패_카드와_상태줄에_짚는다():
    said = []
    eng = MacroEngine(update_status_callback=said.append)
    eng.saved_with = ""                 # 판 기록이 없는 옛 매크로
    eng.macro_name = "정산"
    eng.dry_run = False
    eng._behavior_hint_given = False
    eng._record_failure("action_failed", "기호가 다르게 들어감", action={"type": "key_down", "name": "@ 누르기"})
    first = eng.last_failure
    assert first["behavior_changes"] and "기호 한 글자" in first["detail"]["변경된 규칙"]
    assert any("변경된 규칙 때문일 수 있습니다" in s for s in said)
    eng._record_failure("action_failed", "또 실패", action={"type": "key_down", "name": "@ 누르기"})
    assert "behavior_changes" not in eng.last_failure                # 실행마다 한 번


def test_상관없는_단계의_실패는_짚지_않는다():
    eng = MacroEngine()
    eng.saved_with = ""
    eng.macro_name = "정산"
    eng.dry_run = False
    eng._behavior_hint_given = False
    eng._record_failure("action_failed", "창 없음", action={"type": "launch", "name": "열기"})
    assert "behavior_changes" not in eng.last_failure


def test_새_실행은_다시_한_번_짚을_수_있다():
    import inspect
    assert "self._behavior_hint_given = False" in inspect.getsource(MacroEngine._start_macro_locked)


def test_글로_된_실패_내용도_그대로_남긴다():
    eng = MacroEngine()
    eng.saved_with = ""
    eng.macro_name = "정산"
    eng.dry_run = False
    eng._behavior_hint_given = False
    eng._record_failure("text_edit_no_match", "찾지 못함", detail="찾을 텍스트: 원", action={"type": "text_edit", "name": "손질"})
    assert eng.last_failure["detail"]["내용"] == "찾을 텍스트: 원" and "변경된 규칙" in eng.last_failure["detail"]
