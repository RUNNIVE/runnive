# SPDX-FileCopyrightText: 2026 ORNel
# SPDX-License-Identifier: GPL-3.0-only
"""AI 기록 재생 실사용 시험의 뒤처리(2026-11-01).

  - 사진 가리기: 가릴 창이 다른 창 뒤에 있으면 앞 창까지 까매져 AI가 아무것도 못 봤다. 겹침을 보되, 확실하지 않으면 칠한다
  - 판단 사진: 고정 좌표는 창이 옮겨지면 빗나갔다. 방금 다룬 창을 그때 찾아 찍고, 못 찾으면 전체 화면으로 넓히지 않는다
  - 검토 화면에서 판단을 물을 곳을 고른다
  - 대화 상자 안의 클릭: 사람이 제목을 적으면 그 창 기준으로 누른다
  - 결과 파일 확인: 저장이 안 됐는데 '끝까지 돎'으로 끝나던 것을 실패로
  - 키가 안 눌리면 멈춘다
"""
import json
import os

import pytest
from PIL import Image

import script_format
import window_utils
from backend import notifier, trace_conversion as tc
from backend.computer_use import bridge, review
from backend.simple_workflows import SimpleWorkflowCompiler
from macro_core import MacroEngine

NOTE = {"title": "제목 없음 - 메모장", "app": "Microsoft.WindowsNotepad_8wekyb3d8bbwe!App"}
CAL = {"scale": 1.25, "border_px": 1, "caption_px": 38, "measured": True, "basis": "시험"}
HIDE = {"screenshot_hide_programs": ["숨김.exe"]}
SECRET = (0, 0, 100, 100, True)


def _white(w=200, h=200):
    return Image.new("RGB", (w, h), "white")


def _paint(monkeypatch, stack_now, stack_before, config=HIDE):
    monkeypatch.setattr(window_utils, "window_rects_of_processes", lambda names: [e[:4] for e in stack_now if e[4]])
    monkeypatch.setattr(window_utils, "window_stack", lambda names: stack_now)
    img = _white()
    notifier.paint_hidden_areas(img, 0, 0, config, stack_before=stack_before)
    return img


BLACK, WHITE = (0, 0, 0), (255, 255, 255)


# ------------------------------------------------------------------ 1. 가리기와 창 겹침
def test_가릴_창을_다른_창이_덮으면_덮은_칸은_보인다(monkeypatch):
    stack = [SECRET, (0, 0, 100, 100, False)]
    img = _paint(monkeypatch, stack, stack)
    assert img.getpixel((50, 50)) == WHITE


def test_덮은_창의_테두리_칸은_칠한_채로_둔다(monkeypatch):
    """창 사각형에는 안 보이는 테두리가 있어 그 칸으로는 뒤 창이 비친다."""
    stack = [SECRET, (0, 0, 100, 100, False)]
    img = _paint(monkeypatch, stack, stack)
    assert img.getpixel((window_utils.COVER_INSET - 1, 50)) == BLACK


def test_가릴_창이_맨_위면_칠한다(monkeypatch):
    stack = [(0, 0, 100, 100, False), SECRET]
    assert _paint(monkeypatch, stack, stack).getpixel((50, 50)) == BLACK


def test_찍는_사이_겹침이_바뀌면_통째로_칠한다(monkeypatch):
    before = [SECRET, (0, 0, 100, 100, False)]
    now = [(0, 0, 100, 100, False), SECRET]
    assert _paint(monkeypatch, now, before).getpixel((50, 50)) == BLACK


def test_겹침을_모르면_통째로_칠한다(monkeypatch):
    stack = [SECRET, (0, 0, 100, 100, False)]
    assert _paint(monkeypatch, stack, None).getpixel((50, 50)) == BLACK


def test_겹침을_못_읽으면_통째로_칠한다(monkeypatch):
    stack = [SECRET, (0, 0, 100, 100, False)]
    monkeypatch.setattr(window_utils, "window_rects_of_processes", lambda names: [SECRET[:4]])

    def boom(_names):
        raise OSError("창 목록 실패")
    monkeypatch.setattr(window_utils, "window_stack", boom)
    img = _white()
    notifier.paint_hidden_areas(img, 0, 0, HIDE, stack_before=stack)
    assert img.getpixel((50, 50)) == BLACK


def test_칠할_창_목록과_겹침이_다르면_통째로_칠한다(monkeypatch):
    """겹침에 없는 가릴 창이 하나라도 있으면 그 창이 안 가린 채로 나간다."""
    stack = [SECRET, (0, 0, 100, 100, False)]
    monkeypatch.setattr(window_utils, "window_rects_of_processes", lambda names: [SECRET[:4], (120, 120, 180, 180)])
    monkeypatch.setattr(window_utils, "window_stack", lambda names: stack)
    img = _white()
    notifier.paint_hidden_areas(img, 0, 0, HIDE, stack_before=stack)
    assert img.getpixel((50, 50)) == BLACK and img.getpixel((150, 150)) == BLACK


def test_직접_지정한_가릴_영역은_창이_덮어도_칠한다(monkeypatch):
    stack = [SECRET, (0, 0, 100, 100, False)]
    img = _paint(monkeypatch, stack, stack, dict(HIDE, screenshot_masks=[[40, 40, 60, 60]]))
    assert img.getpixel((50, 50)) == BLACK and img.getpixel((20, 20)) == WHITE


def test_좌표_원점이_음수여도_맞는_칸을_칠한다(monkeypatch):
    stack = [(-100, 0, 0, 100, True)]
    monkeypatch.setattr(window_utils, "window_rects_of_processes", lambda names: [stack[0][:4]])
    monkeypatch.setattr(window_utils, "window_stack", lambda names: stack)
    img = _white()
    notifier.paint_hidden_areas(img, -100, 0, HIDE, stack_before=stack)
    assert img.getpixel((50, 50)) == BLACK and img.getpixel((150, 50)) == WHITE


def test_실패_자료는_겹침을_믿지_않는다(monkeypatch):
    """미리 찍어 둔 사진이라 그때의 겹침을 알 수 없다."""
    monkeypatch.setattr(window_utils, "window_rects_of_processes", lambda names: [SECRET[:4]])
    monkeypatch.setattr(window_utils, "virtual_screen_origin", lambda: (0, 0))
    called = []
    monkeypatch.setattr(window_utils, "window_stack", lambda names: called.append(1) or [])
    assert notifier.masked_copy_of_full_screen(_white(), HIDE).getpixel((50, 50)) == BLACK
    assert not called


# ------------------------------------------------------------------ 2. 판단 사진 창
def _engine_box(monkeypatch, found):
    monkeypatch.setattr(window_utils, "find_windows", lambda title, process=None: [{"hwnd": i + 1} for i in range(len(found))])
    monkeypatch.setattr(window_utils, "window_rect", lambda hwnd: found[hwnd - 1])
    return MacroEngine._judgment_window_box({"title": "계산기", "process": ""})


def test_판단_사진은_그_창의_지금_위치를_찍는다(monkeypatch):
    assert _engine_box(monkeypatch, [(5, 6, 300, 400)]) == ({"hwnd": 1, "box": (5, 6, 300, 400)}, None)


@pytest.mark.parametrize("found", [[], [None], [(-25600, -25600, -25000, -25000)], [(0, 0, 9, 9), (1, 1, 9, 9)]])
def test_창을_못_정하면_전체_화면으로_넓히지_않는다(monkeypatch, found):
    box, problem = _engine_box(monkeypatch, found)
    assert box is None and "계산기" in problem


def _key(native, chord, call, window=None):
    ev = {"native_id": native, "kind": "key.press", "cls": "action", "keys": chord, "call": call}
    if window:
        ev["window"] = window
    return ev


def _ir(events):
    return bridge.to_conversion_ir([{"id": "s", "role": "act", "events": events}], provider="codex")


def _flat(steps):
    out = []
    for step in steps:
        out.extend(step["steps"] if step.get("do") == "in_window" else [step])
    return out


JUDGE = {"as": "agent", "prompt": "짝수?", "output": "boolean"}


def test_AI_판단은_바로_앞에서_다룬_창만_찍는다():
    calc = {"title": "계산기", "app": "x!App"}
    ir = _ir([_key("k1", "1", "c1", calc), _key("k2", "2", "c2", NOTE)])
    steps = _flat(tc.convert(ir, decisions={"k2": {"judge": dict(JUDGE)}})["steps"])
    judge = next(s for s in steps if s["do"] == "agent_decision")
    assert judge["photo_window"]["title"] == "계산기"


def test_앞에_창이_없으면_사진_창을_적지_않는다():
    steps = _flat(tc.convert(_ir([_key("k1", "1", "c1", NOTE)]), decisions={"k1": {"judge": dict(JUDGE)}})["steps"])
    assert "photo_window" not in next(s for s in steps if s["do"] == "agent_decision")


def _compile(tmp_path, steps, **kw):
    return SimpleWorkflowCompiler(str(tmp_path)).compile("시험", steps, inputs={}, metadata={}, **kw)["data"]


def test_사진_창이_저장_형식을_오간다(tmp_path):
    data = _compile(tmp_path, [{"do": "agent_decision", "prompt": "짝수?", "choices": ["예", "아니오"],
                                "photo_window": {"title": "계산 기", "process": "a.exe"}},
                               {"do": "key", "key": "a"}])
    cond = data["conditions"][0]
    assert cond["agent_photo_window"] == {"title": "계산 기", "process": "a.exe"}
    text = script_format.generate_script(data, assets_dir=str(tmp_path), include_preserve=False)
    assert 'photo_window="계산 기"' in text
    again = script_format.parse_script(text, assets_dir=str(tmp_path))
    assert again["conditions"][0]["agent_photo_window"] == {"title": "계산 기", "process": "a.exe"}


def _photo(monkeypatch, config, grabbed, process="calc.exe"):
    monkeypatch.setattr(window_utils, "process_name_of_window", lambda hwnd: process)
    monkeypatch.setattr(window_utils, "grab_window_image", lambda hwnd: grabbed)
    monkeypatch.setattr(window_utils, "window_rect", lambda hwnd: (100, 100, 300, 300))
    return notifier._window_only_image(config, 7)


def test_창만_찍으면_그_창의_그림이다(monkeypatch):
    image = _white()
    assert _photo(monkeypatch, {}, image) is image


def test_가릴_프로그램의_창은_찍지_않는다(monkeypatch):
    assert _photo(monkeypatch, {"screenshot_hide_programs": ["CALC.exe"]}, _white()) is None


def test_창만_찍어도_직접_지정한_영역은_칠한다(monkeypatch):
    image = _photo(monkeypatch, {"screenshot_masks": [[140, 140, 160, 160]]}, _white())
    assert image.getpixel((50, 50)) == BLACK and image.getpixel((5, 5)) == WHITE


def test_창을_못_찍으면_영역을_가려서_찍는다(monkeypatch):
    monkeypatch.setattr(notifier, "_window_only_image", lambda config, hwnd: None)
    seen = []
    monkeypatch.setattr(notifier, "masked_grab_screen", lambda config, region: seen.append(region) or (_white(), (0, 0)))
    assert notifier.capture_judgment_png({}, {"window": 7, "region": [1, 2, 3, 4]})
    assert seen == [[1, 2, 3, 4]]


def test_사진_대상은_창이_있을_때만_창이다():
    import judgment
    assert judgment.photo_target({"capture_region": [1, 2, 3, 4]}) == [1, 2, 3, 4]
    assert judgment.photo_target({}) is None
    assert judgment.photo_target({"capture_window": 9, "capture_region": [1, 2, 3, 4]}) == {"window": 9, "region": [1, 2, 3, 4]}


# ------------------------------------------------------------------ 3. 물을 곳 고르기
def test_판단을_물을_곳을_고른다():
    judge = dict(JUDGE, ask="codex_cli")
    steps = _flat(tc.convert(_ir([_key("k1", "1", "c1", NOTE)]), decisions={"k1": {"judge": judge}})["steps"])
    assert next(s for s in steps if s["do"] == "agent_decision")["ask"] == ["codex_cli", "human"]


def test_기본은_연결된_AI에_맡긴다():
    steps = _flat(tc.convert(_ir([_key("k1", "1", "c1", NOTE)]), decisions={"k1": {"judge": dict(JUDGE)}})["steps"])
    assert "ask" not in next(s for s in steps if s["do"] == "agent_decision")


def test_검토_화면은_정해진_곳만_받는다():
    good = review.clean_decision(None, {"judge": dict(JUDGE, ask="codex_cli")})
    assert good["judge"]["ask"] == "codex_cli"
    with pytest.raises(review.ReviewError):
        review.clean_decision(None, {"judge": dict(JUDGE, ask="human; rm")})
    assert "ask" not in review.clean_decision(None, {"judge": {"as": "human", "prompt": "됐나요?", "ask": "codex_cli"}})["judge"]


# ------------------------------------------------------------------ 4. 대화 상자 클릭
def _dialog_click(native="d1", call="c1"):
    return {"native_id": native, "kind": "pointer.click", "cls": "action", "call": call, "window": NOTE,
            "other_shot": True, "point": {"x": 100, "y": 200, "fw": 700, "fh": 500}}


def _convert(events, decisions=None, calibration=None):
    return tc.convert(_ir(events), decisions=decisions, window_calibration=calibration)


def test_제목을_안_적으면_변환_불가로_어떻게_할지_알려_준다():
    row = _convert([_dialog_click()], calibration=CAL)["actions"][0]
    assert row["status"] == tc.UNRESOLVED and "대화 상자 제목" in row["reason"]


def test_제목을_적으면_그_창_기준으로_누른다():
    result = _convert([_dialog_click()], {"d1": {"dialog_title": "다른 이름으로 저장"}}, CAL)
    block = result["steps"][0]
    assert block["window"] == {"title": "다른 이름으로 저장", "process": ""}
    assert block["steps"][0]["at"] == [124, 212] and block["steps"][0]["relative"] is True
    assert result["ready"]


def test_대화_상자는_앱_창의_제목_표시줄_값을_쓰지_않는다():
    """Windows 11 메모장은 0으로 재지지만 그 위에 뜬 저장 창에는 제목 표시줄이 있다."""
    result = _convert([_dialog_click()], {"d1": {"dialog_title": "저장"}}, dict(CAL, caption_px=0))
    assert result["steps"][0]["steps"][0]["at"] == [124, 212]


def test_창에_맞추기_전에는_누르지_않고_맞추라고_한다():
    row = _convert([_dialog_click()], {"d1": {"dialog_title": "다른 이름으로 저장"}})["actions"][0]
    assert row["status"] == tc.UNRESOLVED and "창에 맞추기" in row["reason"]


def test_대화_상자를_누른_뒤_입력은_대화_상자로_간다():
    events = [_dialog_click(), _key("k1", "ctrl+a", "c2", NOTE)]
    steps = _convert(events, {"d1": {"dialog_title": "다른 이름으로 저장"}}, CAL)["steps"]
    assert len(steps) == 1 and [s["do"] for s in steps[0]["steps"]] == ["click", "key"]


def test_대화_상자_선택지는_그_단계에만_보인다():
    step = {"role": "act", "events": [{"kind": "pointer.click", "other_shot": True}]}
    assert "dialog_title" in review._options(step, "unconvertible", [], set(), None)
    assert "dialog_title" not in review._options({"role": "act", "events": [{"kind": "pointer.click"}]}, "review", [], set(), None)


def test_세_번_누르기는_여전히_옮기지_않는다():
    click = dict(_dialog_click(), count=3)
    assert _convert([click], {"d1": {"dialog_title": "x"}}, CAL)["actions"][0]["status"] == tc.UNRESOLVED


# ------------------------------------------------------------------ 5. 결과 파일 확인
def test_결과_파일_확인이_그_동작_뒤에_들어간다():
    steps = _flat(_convert([_key("k1", "ctrl+s", "c1", NOTE)], {"k1": {"check_file": "C:/a.txt"}})["steps"])
    assert [s["do"] for s in steps] == ["key", "check_file"] and steps[1]["path"] == "C:/a.txt"


def test_뺀_동작에는_결과_확인을_넣지_않는다():
    events = [_key("k1", "a", "c1", NOTE), _key("k2", "b", "c2", NOTE)]
    steps = _flat(_convert(events, {"k1": {"drop": True, "check_file": "C:/a.txt"}})["steps"])
    assert [s["do"] for s in steps] == ["key"]


def test_결과_확인이_저장_형식을_오간다(tmp_path):
    data = _compile(tmp_path, [{"do": "key", "key": "a"}, {"do": "check_file", "path": "C:/폴더/결과.txt"}])
    action = next(a for a in data["actions"].values() if a["type"] == "file_op")
    assert action["must_exist"] is True and action["on_error"] == "stop"
    text = script_format.generate_script(data, assets_dir=str(tmp_path), include_preserve=False)
    assert "must_exist" in text
    again = script_format.parse_script(text, assets_dir=str(tmp_path))
    back = next(a for a in again["actions"].values() if a["type"] == "file_op")
    assert back["must_exist"] is True and back["on_error"] == "stop"


class _Stub(MacroEngine):
    dry_run = False

    def __init__(self):        # 엔진 전체를 띄우지 않는다
        self.failures, self.after = [], []
        self._is_running_value = True

    def _record_failure(self, kind, why, *, detail=None, outcome="계속", action=None):
        self.failures.append((kind, why, outcome))

    def _after_on_error(self, choice):
        self.after.append(choice)


def test_파일이_늦게_생겨도_기다린다(tmp_path, monkeypatch):
    engine = _Stub()
    target = tmp_path / "결과.txt"
    import macro_core
    ticks = []

    def later(_seconds):
        ticks.append(1)
        if len(ticks) == 3:
            target.write_text("x")
    monkeypatch.setattr(macro_core.time, "sleep", later)
    assert engine._file_appears(str(target)) is True


def test_끝내_없으면_거짓이고_정지는_실패가_아니다(tmp_path, monkeypatch):
    import macro_core
    monkeypatch.setattr(macro_core.time, "sleep", lambda _s: None)
    engine = _Stub()
    assert engine._file_appears(str(tmp_path / "없음.txt")) is False
    engine._is_running_value = False
    assert engine._file_appears(str(tmp_path / "없음.txt")) is True


# ------------------------------------------------------------------ 6. 키가 안 눌리면 멈춘다
def test_키가_안_눌리면_실패로_남기고_계속_간다():
    engine = _Stub()
    engine._key_not_sent({"name": "곱하기"}, "multiply")
    assert engine.after == ["continue"] and engine.failures[0][0] == "key_not_sent"


def test_실패하면_정지로_정한_액션은_멈춘다():
    engine = _Stub()
    engine._key_not_sent({"name": "곱하기", "on_error": "stop"}, "multiply")
    assert engine.after == ["stop"]


def test_키_실패_두_자리_모두_멈춤을_부른다():
    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    with open(os.path.join(root, "macro_core.py"), encoding="utf-8") as handle:
        assert handle.read().count("self._key_not_sent(action, combo)") == 2
