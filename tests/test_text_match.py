# SPDX-FileCopyrightText: 2026 ORNel
# SPDX-License-Identifier: GPL-3.0-only
"""글자 조건·찾아 클릭이 '포함'으로만 맞추던 것 - '완료'가 '미완료'에, '확인'이 '미확인'에 걸렸다(4차 점검 A3).

새 글자 조건은 낱말 시작부터(text_match=word), 칸이 없는 옛 조건은 예전처럼 포함(contains)으로 돈다 -
업데이트가 잘 돌던 매크로의 동작을 말없이 바꾸지 않게(4차 점검 F2).
"""

import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from PIL import Image  # noqa: E402

import macro_core  # noqa: E402
from macro_core import MacroEngine, text_appears  # noqa: E402


def test_낱말_시작부터는_앞에_다른_글자가_붙은_곳을_뺀다():
    assert text_appears("완료", "저장 완료되었습니다", "word")
    assert text_appears("완료", "완료", "word")
    assert not text_appears("완료", "미완료 3건", "word")
    assert not text_appears("확인", "미확인 주문", "word")
    assert not text_appears("complete", "incomplete", "word")
    assert text_appears("저장", "(저장)", "word"), "괄호·문장 부호 뒤는 낱말의 시작이다"
    assert text_appears("다음단계", "다음 단계", "word"), "OCR이 띄어 쓴 것은 예전처럼 붙여서 본다"


def test_포함은_예전과_똑같다():
    assert text_appears("완료", "미완료 3건", "contains")
    assert text_appears("완료", "작업완료", "contains")
    assert not text_appears("완료", "진행 중", "contains")


def _engine_with_text_condition(text_match, ocr_text, monkeypatch):
    engine = MacroEngine()
    engine.update_status = lambda *a, **k: None
    monkeypatch.setattr(macro_core, "perform_ocr", lambda img: ocr_text)
    cond = {"name": "완료 기다리기", "cond_type": "text", "texts": ["완료"],
            "search_regions": [[0, 0, 100, 50]], "match_mode": "any"}
    if text_match:
        cond["text_match"] = text_match
    return engine, cond


def test_새_조건은_미완료에_안_걸리고_옛_조건은_예전처럼_걸린다(monkeypatch):
    shot = Image.new("RGB", (200, 100), "white")
    engine, cond = _engine_with_text_condition("word", "미완료 3건", monkeypatch)
    assert engine._evaluate_single_condition(cond, shot, "", (0, 0)) is False
    engine, cond = _engine_with_text_condition("word", "저장 완료되었습니다", monkeypatch)
    assert engine._evaluate_single_condition(cond, shot, "", (0, 0)) is True
    engine, old = _engine_with_text_condition(None, "미완료 3건", monkeypatch)
    assert engine._evaluate_single_condition(old, shot, "", (0, 0)) is True, "옛 조건의 동작은 바꾸지 않는다"


def test_찾아_클릭은_낱말_그대로인_곳을_먼저_누르고_여러_곳이면_알린다(monkeypatch):
    engine = MacroEngine()
    engine.update_status = lambda *a, **k: None
    engine.run_issues = engine._new_run_issues()
    shot = Image.new("RGB", (1000, 800), "white")
    engine._grab_screen = lambda: (shot, 0, 0)
    # 위쪽 안내문 "미확인 주문"과 아래쪽 [확인] 단추
    monkeypatch.setattr(macro_core, "perform_ocr_boxes", lambda img: [
        ("미확인", 40, 30, 60, 18), ("주문", 105, 30, 40, 18), ("확인", 900, 740, 40, 18)])
    action = {"name": "확인 누르기", "type": "find_click", "target_type": "text", "texts": ["확인"]}
    matches = engine._find_all_matches(action)
    assert matches[0][:2] == (920, 749), matches
    clicks = []
    monkeypatch.setattr(macro_core.pyautogui, "click", lambda **kw: clicks.append(kw))
    engine._guard_bound_input = lambda *a, **k: None
    engine.use_antiban = False
    engine.is_running = True
    engine._find_click_do_clicks(action, None, matches)
    assert clicks and (clicks[0]["x"], clicks[0]["y"]) == (920, 749)
    assert engine.run_issue_summary()["warnings"] == 0, "점수 차가 나면 애매하지 않다"

    # 같은 낱말이 두 곳 → 누르기는 하지만 실행 끝의 '확인할 것'에 남긴다
    monkeypatch.setattr(macro_core, "perform_ocr_boxes", lambda img: [
        ("삭제", 40, 100, 40, 18), ("삭제", 40, 200, 40, 18)])
    action2 = {"name": "삭제 누르기", "type": "find_click", "target_type": "text", "texts": ["삭제"]}
    engine._find_click_do_clicks(action2, None, engine._find_all_matches(action2))
    summary = engine.run_issue_summary()
    assert summary["warnings"] == 1 and "2곳" in summary["items"][-1]["why"]


def test_저장_형식은_낱말_시작을_왕복하고_없는_것은_없는_대로_둔다():
    import script_format as sf
    text = ('version 2\n\ncondition "완료" text texts ["완료"] text_match=word\n'
            'condition "옛" text texts ["완료"]\n')
    data = sf.parse_script(text)
    conds = {c["name"]: c for c in data["conditions"]}
    assert conds["완료"]["text_match"] == "word"
    assert "text_match" not in conds["옛"]
    again = sf.parse_script(sf.generate_script(data))
    conds2 = {c["name"]: c for c in again["conditions"]}
    assert conds2["완료"]["text_match"] == "word" and "text_match" not in conds2["옛"]


def test_앱과_AI가_새로_만드는_글자_조건은_낱말_시작부터다():
    import backend.server as server
    js = open(os.path.join(ROOT, "frontend", "main.js"), encoding="utf-8").read()
    assert "document.getElementById('cond-text-match').value = 'word';" in js
    assert "cond.text_match === 'word' ? 'word' : 'contains'" in js, "옛 조건은 열어 저장해도 포함 그대로"
    assert server.CONDITION_TEXT_MATCH == ("contains", "word")
    from backend.simple_workflows import SimpleWorkflowCompiler
    compiled = SimpleWorkflowCompiler(os.path.join(ROOT, "script_assets")).compile(
        "기다리기", [{"do": "wait_for_text", "text": "완료", "timeout_seconds": 5}])
    texts = [c for c in compiled["data"]["conditions"] if c.get("cond_type") == "text"]
    assert texts and all(c.get("text_match") == "word" for c in texts)
