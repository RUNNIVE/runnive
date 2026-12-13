# SPDX-FileCopyrightText: 2026 ORNel
# SPDX-License-Identifier: GPL-3.0-only
"""📥 화면 글자를 담을 때 줄·칸을 살린다(4차 점검 D2).

예전엔 OCR 결과를 줄 사이 공백으로 이어 담아, 목록은 한 줄이 되고 3칸 표는 "10231 10232 10233 상품명 …"처럼 섞였다.
"""
import macro_core
import script_format
from macro_core import MacroEngine, ocr_layout_text

WORDS = [("주문", 0, 0, 40, 20), ("번호", 45, 0, 40, 20), ("상품", 200, 0, 40, 20),
         ("10231", 0, 40, 50, 20), ("무선", 200, 41, 40, 20), ("마우스", 245, 40, 60, 20),
         ("10232", 0, 80, 50, 20), ("키보드", 200, 79, 60, 20)]


def test_줄마다_나눈다():
    assert ocr_layout_text(WORDS, "lines") == "주문 번호 상품\n10231 무선 마우스\n10232 키보드"


def test_표는_칸을_탭으로():
    assert ocr_layout_text(WORDS, "table") == "주문 번호\t상품\n10231\t무선 마우스\n10232\t키보드"


def test_붙은_글자는_띄우지_않고_빈_것은_빈_글자():
    assert ocr_layout_text([("パ", 0, 0, 20, 20), ("ケ", 21, 0, 20, 20)], "lines") == "パケ"
    assert ocr_layout_text([], "lines") == "" and ocr_layout_text([("", 0, 0, 1, 1)], "table") == ""


def _read(monkeypatch, action):
    from PIL import Image
    eng = MacroEngine()
    monkeypatch.setattr(eng, "_grab_screen", lambda: (Image.new("RGB", (400, 200)), 0, 0))
    monkeypatch.setattr(eng, "_warn_if_korean_unreadable", lambda *a, **k: None)
    monkeypatch.setattr(macro_core, "perform_ocr", lambda img: "주문 번호 상품 10231 무선 마우스")
    monkeypatch.setattr(macro_core, "perform_ocr_boxes", lambda img: WORDS)
    return eng._read_screen_text(action)


def test_옛_값_담기는_예전처럼_한_줄(monkeypatch):
    assert _read(monkeypatch, {"name": "읽기"}) == "주문 번호 상품 10231 무선 마우스"


def test_새_값_담기는_줄을_살린다(monkeypatch):
    assert _read(monkeypatch, {"name": "읽기", "ocr_layout": "lines"}).count("\n") == 2
    assert "\t" in _read(monkeypatch, {"name": "읽기", "ocr_layout": "table",
                                       "search_regions": [[0, 0, 400, 200]]})


def test_스크립트로_쓰고_읽는다():
    action = {"type": "capture_value", "name": "목록", "var_name": "줄들", "source": "screen_text",
              "ocr_layout": "table"}
    line = script_format._format_action_line("목록", action)
    assert line.endswith("layout=table")
    assert "layout=" not in script_format._format_action_line("클립", dict(action, source="clipboard"))


def test_새로_만들면_줄마다가_기본(monkeypatch):
    import backend.server as server
    eng = MacroEngine()
    eng.cycles = [{"name": "c", "actions": []}]
    monkeypatch.setattr(server, "engine", eng)
    monkeypatch.setattr(server, "save_snapshot", lambda: None)
    monkeypatch.setattr(server, "broadcast_state_update", lambda: None)
    made = server.create_capture_value(server.CaptureValueCreateRequest(
        cycle_index=0, var_name="줄들", source="screen_text"))
    assert eng.actions[made["action_id"]]["ocr_layout"] == "lines"
