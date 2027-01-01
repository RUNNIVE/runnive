# SPDX-FileCopyrightText: 2026 ORNel
# SPDX-License-Identifier: GPL-3.0-only
"""🪟 그림·글자 조건을 '그 창 안에서만' 찾기 (2026-11-22, 대리 사용자 9차 a 남긴 것).

r9a는 계산기 결과 '46'을 화면 글자 조건으로 찾았는데, 범위를 지정하는 길밖에 없어 계산기 창이 옮겨지면 빗나가고
다른 창(Ornel 화면 포함)의 '46'에도 걸릴 수 있었다. 지키는 선:
  - 찾을 창을 정하면 지금 그 창의 자리만 본다(창이 옮겨져도 따라간다)
  - 창이 없거나 최소화면 화면 전체로 넓히지 않고 '못 찾음' + 경고 한 번
  - 검색 영역도 있으면 그 영역 중 창 안쪽만
  - 화면 전체를 글자로 읽을지 정하는 판단은 한 곳(condition_needs_full_ocr)뿐 - 옛 식이 다시 생기면 실패
  - 저장했다 열어도 남는다(v1·v2), 화면을 안 보는 조건에는 남지 않는다
"""
import pathlib
import re

import macro_core
import script_format
from macro_core import MacroEngine, condition_needs_full_ocr, search_window_of

ROOT = pathlib.Path(__file__).resolve().parents[1]


class _Shot:
    width, height = 1920, 1080


def _engine():
    engine = MacroEngine()
    engine.update_status = lambda _m: None
    return engine


def _fake_windows(monkeypatch, rects):
    """rects: {hwnd: (l, t, r, b) or None}. 진짜 창을 열거하지 않는다."""
    import window_utils
    monkeypatch.setattr(macro_core, "windows_matching_binding",
                        lambda wb: [{"hwnd": h, "title": "계산기"} for h in rects] if (wb or {}).get("title_pattern") else [])
    monkeypatch.setattr(window_utils, "window_rect", lambda hwnd: rects.get(hwnd))


def _text_cond(**extra):
    return {"cond_type": "text", "name": "결과", "texts": ["46"], **extra}


def test_찾을_창이_있으면_화면_전체를_읽지_않는다():
    assert condition_needs_full_ocr(_text_cond()) is True
    assert condition_needs_full_ocr(_text_cond(search_window={"title_pattern": "계산기"})) is False
    assert condition_needs_full_ocr(_text_cond(search_window={"title_pattern": "  "})) is True
    assert search_window_of({"cond_type": "variable", "search_window": {"title_pattern": "x"}}) is None


def test_그_창의_자리만_본다(monkeypatch):
    _fake_windows(monkeypatch, {11: (100, 200, 500, 600)})
    engine = _engine()
    regions = engine._search_window_regions(_text_cond(search_window={"title_pattern": "계산기"}), [])
    assert regions == [[100, 200, 500, 600]]


def test_창이_옮겨지면_따라간다(monkeypatch):
    engine = _engine()
    cond = _text_cond(search_window={"title_pattern": "계산기"})
    _fake_windows(monkeypatch, {11: (100, 200, 500, 600)})
    first = engine._search_window_regions(cond, [])
    _fake_windows(monkeypatch, {11: (900, 100, 1300, 500)})
    assert engine._search_window_regions(cond, []) == [[900, 100, 1300, 500]] != first


def test_창이_없거나_최소화면_못_찾음이고_한_번_알린다(monkeypatch):
    engine = _engine()
    warned = []
    engine._warn_step = lambda context, exc, once_key=None: warned.append(once_key)
    cond = _text_cond(search_window={"title_pattern": "계산기"})
    _fake_windows(monkeypatch, {})
    assert engine._search_window_regions(cond, []) == []
    _fake_windows(monkeypatch, {11: (-32000, -32000, -31840, -31972)})      # 최소화된 창의 자리
    assert engine._search_window_regions(cond, []) == []
    assert len(set(warned)) == 1, warned


def test_창이_없으면_조건은_거짓이다_화면_전체로_넓히지_않는다(monkeypatch):
    _fake_windows(monkeypatch, {})
    engine = _engine()
    engine._warn_step = lambda *a, **k: None
    called = []
    monkeypatch.setattr(macro_core, "perform_ocr", lambda img: called.append(img) or "46")
    cond = _text_cond(search_window={"title_pattern": "계산기"})
    assert engine._evaluate_single_condition(cond, _Shot(), "46 다른 창의 텍스트") is False
    assert called == [], "창이 없는데 화면을 읽었다"


def test_검색_영역도_있으면_창_안쪽만(monkeypatch):
    _fake_windows(monkeypatch, {11: (100, 100, 500, 500)})
    engine = _engine()
    warned = []
    engine._warn_step = lambda context, exc, once_key=None: warned.append(context)
    cond = _text_cond(search_window={"title_pattern": "계산기"})
    assert engine._search_window_regions(cond, [[0, 0, 300, 300]]) == [[100, 100, 300, 300]]
    assert engine._search_window_regions(cond, [[600, 600, 800, 800]]) == []
    assert warned and "밖" in warned[0]


def test_맞는_창이_여럿이면_모두_본다(monkeypatch):
    _fake_windows(monkeypatch, {11: (0, 0, 100, 100), 12: (200, 200, 300, 300)})
    regions = _engine()._search_window_regions(_text_cond(search_window={"title_pattern": "계산기"}), [])
    assert regions == [[0, 0, 100, 100], [200, 200, 300, 300]]


def test_창_안의_글자만_읽는다(monkeypatch):
    """찾을 창이 있으면 그 자리를 잘라 읽고, 미리 읽어 둔 화면 전체 글자는 쓰지 않는다."""
    _fake_windows(monkeypatch, {11: (100, 200, 500, 600)})
    engine = _engine()
    crops = []

    class Shot(_Shot):
        def crop(self, box):
            crops.append(box)
            return box
    monkeypatch.setattr(macro_core, "perform_ocr", lambda img: "결과 12")
    cond = _text_cond(search_window={"title_pattern": "계산기"})
    assert engine._evaluate_single_condition(cond, Shot(), "46") is False
    assert crops == [(100, 200, 500, 600)]


def test_화면_전체를_읽을지는_한_곳에서만_정한다():
    """'글자 조건 + 영역 없음'을 자리마다 따로 적으면 찾을 창을 잊는다(만들 때 여섯 곳이었다)."""
    pattern = re.compile(r'''cond_type["']?\)?\s*==\s*["']text["']\s+and\s+not\s+\w+\.get\(["']search_regions["']\)''')
    offenders = []
    for path in [ROOT / "macro_core.py", *sorted((ROOT / "backend").rglob("*.py"))]:
        text = path.read_text(encoding="utf-8")
        for match in pattern.finditer(text):
            line = text.count("\n", 0, match.start()) + 1
            offenders.append(f"{path.name}:{line}")
    assert offenders == ["macro_core.py:%d" % _helper_line()], offenders


def _helper_line():
    text = (ROOT / "macro_core.py").read_text(encoding="utf-8")
    start = text.index("def condition_needs_full_ocr")
    return text.count("\n", 0, text.index('cond.get("cond_type") == "text"', start)) + 1


def test_저장했다_열어도_남는다():
    src = ('condition "결과" text texts ["46"] window="계산기" window_process="CalculatorApp.exe"\n'
           'condition "버튼" image threshold=0.8 images [] window="메모장|Notepad"\n'
           'condition "옛" text texts ["완료"]\n\n'
           'cycle "c":\n    notify "a" "b" remote=false\n\nsequence:\n    run cycle "c"\n')
    first = script_format.parse_script(src, assets_dir=None)
    by_name = {c["name"]: c for c in first["conditions"]}
    assert by_name["결과"]["search_window"] == {"title_pattern": "계산기", "process_name": "CalculatorApp.exe"}
    assert by_name["버튼"]["search_window"] == {"title_pattern": "메모장|Notepad", "process_name": ""}
    assert "search_window" not in by_name["옛"]
    text = script_format.generate_script(first, assets_dir=None, version=1)
    assert 'window="계산기" window_process="CalculatorApp.exe"' in text, text
    again = {c["name"]: c for c in script_format.parse_script(text, assets_dir=None)["conditions"]}
    assert again["결과"]["search_window"] == by_name["결과"]["search_window"]
    assert again["버튼"]["search_window"] == by_name["버튼"]["search_window"]


def test_v2로_저장해도_남는다():
    import script_v2_writer
    data = script_format.parse_script(
        'condition "결과" text texts ["46"] window="계산기"\n\ncycle "c":\n    notify "a" "b" remote=false\n\nsequence:\n    run cycle "c"\n',
        assets_dir=None)
    text = script_v2_writer.render(data, assets_dir=None)
    assert 'window="계산기"' in text, text
    back = script_format.parse_script(text, assets_dir=None)
    assert back["conditions"][0]["search_window"] == {"title_pattern": "계산기", "process_name": ""}


def test_서버는_화면을_보는_조건에만_남긴다():
    from backend.server import _apply_search_window
    cond = {"cond_type": "text"}
    _apply_search_window(cond, {"title_pattern": " 계산기 ", "process_name": None})
    assert cond["search_window"] == {"title_pattern": "계산기", "process_name": ""}
    _apply_search_window(cond, {})
    assert "search_window" not in cond
    var = {"cond_type": "variable", "search_window": {"title_pattern": "x"}}
    _apply_search_window(var, {"title_pattern": "계산기"})
    assert "search_window" not in var


def test_조건_창에_찾을_창_칸이_있다():
    html = (ROOT / "frontend" / "index.html").read_text(encoding="utf-8")
    js = (ROOT / "frontend" / "main.js").read_text(encoding="utf-8")
    assert 'id="cond-search-window-title"' in html and 'id="cond-search-window-list"' in html
    assert "show('cond-search-window-row', type === 'image' || type === 'text');" in js
    assert "body.search_window = (type === 'image' || type === 'text') && winTitle" in js
    assert "this._setCondSearchWindow(cond.search_window);" in js
    pane = html[html.index('id="help-condition-pane"'):html.index('id="help-variable-pane"')]
    assert "찾을 창" in pane
