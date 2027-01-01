# SPDX-FileCopyrightText: 2026 ORNel
# SPDX-License-Identifier: GPL-3.0-only
"""🔍 "화면 인식 클릭"이 글자를 찾을 때 **어디를** 누르는가.

OCR은 화면의 글자를 단어 단위로 돌려준다. 대상이 여러 단어에 걸칠 수 있어서
(예: "다음 단계") 단어를 이어붙여 가며 부분일치를 찾는데, 이어붙이기를 멈출
조건이 없었다. 그래서 시작 단어마다 화면 끝까지 이어붙이다가 저 멀리 있는
대상을 만나 **그 사이 모든 단어를 한 덩어리로** 잡았다.

실측(고치기 전): 왼쪽 위에 안내문 26단어, 오른쪽 아래 (925,712)에 [확인] 버튼
하나뿐인 화면에서 "확인"을 찾게 하니 후보가 12개 나왔고, 그중 첫째의 중심이
(480,367) - 버튼에서 563px 떨어진 빈 공간이었다. 점수가 전부 1.0이라 정렬해도
그것이 맨 앞에 남아, "가장 잘 맞는 하나를 클릭"이 바로 그 빈 곳을 눌렀다.
"""
from PIL import Image

import macro_core


def _engine_seeing(words):
    """OCR이 이 단어들을 봤다고 치고 엔진을 하나 만든다."""
    macro_core.perform_ocr_boxes = lambda pil, w=words: list(w)
    engine = macro_core.MacroEngine()
    engine._grab_screen = lambda: (Image.new("RGB", (1000, 800), "white"), 0, 0)
    return engine


def _find(engine, target):
    return engine._find_all_matches(
        {"name": "찾기", "target_type": "text", "texts": [target]})


# 왼쪽 위 안내문 + 오른쪽 아래 진짜 버튼 하나.
_BUSY_SCREEN = (
    [("설정을", 10, 10, 60, 20), ("저장하려면", 80, 10, 90, 20),
     ("아래", 180, 10, 40, 20), ("버튼을", 230, 10, 60, 20),
     ("눌러", 300, 10, 40, 20), ("주세요", 350, 10, 60, 20)]
    + [(f"항목{i}", 10, 40 + i * 20, 60, 20) for i in range(20)]
    + [("확인", 900, 700, 50, 24)]
)
_BUTTON_CENTER = (925, 712)


def test_글자_대상은_그_글자_위를_누른다():
    matches = _find(_engine_seeing(_BUSY_SCREEN), "확인")
    assert matches, "화면에 있는 '확인'을 찾지 못했습니다"
    x, y = matches[0][:2]
    distance = ((x - _BUTTON_CENTER[0]) ** 2 + (y - _BUTTON_CENTER[1]) ** 2) ** 0.5
    assert distance < 30, (
        f"버튼은 {_BUTTON_CENTER}에 있는데 {(x, y)}를 누릅니다 ({distance:.0f}px 떨어짐) — "
        "떨어진 단어들을 한 덩어리로 잡아 그 한가운데를 눌렀습니다.")


def test_하나뿐인_글자를_여러_개로_세지_않는다():
    """후보가 여러 개면 '전부 클릭' 모드에서 빈 곳까지 누른다."""
    matches = _find(_engine_seeing(_BUSY_SCREEN), "확인")
    assert len(matches) == 1, f"'확인'은 화면에 하나뿐인데 {len(matches)}개로 셌습니다"


def test_여러_단어에_걸친_대상은_계속_찾는다():
    """멈추는 조건을 넣느라 원래 되던 것을 죽이지 않았는지."""
    words = [("설정을", 10, 10, 60, 20), ("다음", 200, 300, 40, 20), ("단계", 245, 300, 40, 20)]
    matches = _find(_engine_seeing(words), "다음 단계")
    assert matches, "두 단어에 걸친 대상을 찾지 못했습니다"
    x, y = matches[0][:2]
    assert abs(x - 242) <= 3 and abs(y - 310) <= 3, f"두 단어의 한가운데가 아닙니다: {(x, y)}"


def test_서로_다른_줄의_단어를_한_버튼으로_묶지_않는다():
    """설명문의 '다음'과 멀리 있는 버튼의 '단계'를 묶으면 그 사이 빈 곳을 누른다."""
    words = [
        ("다음", 10, 10, 40, 20),
        ("다음", 500, 300, 40, 20),
        ("단계", 545, 300, 40, 20),
        ("단계", 900, 700, 40, 20),
    ]
    matches = _find(_engine_seeing(words), "다음 단계")

    assert len(matches) == 1, (
        f"실제 '다음 단계' 버튼은 하나인데 떨어진 단어까지 묶어 {len(matches)}개로 셌습니다: "
        f"{matches}")
    x, y = matches[0][:2]
    assert abs(x - 542) <= 3 and abs(y - 310) <= 3, (
        f"실제 버튼은 (542, 310) 근처인데 {(x, y)}를 누릅니다")


def test_한_단어_안에_들어_있어도_찾는다():
    words = [("안내문", 10, 10, 60, 20), ("확인하기", 500, 400, 80, 24)]
    matches = _find(_engine_seeing(words), "확인")
    assert matches and abs(matches[0][0] - 540) <= 3, matches


def test_없는_글자는_찾았다고_하지_않는다():
    words = [("안내문", 10, 10, 60, 20), ("취소", 500, 400, 40, 24)]
    assert _find(_engine_seeing(words), "확인") == []


def test_이어붙이기를_언제_멈출지_판단한다():
    """뿌리에 있는 판단. 여기가 틀리면 위 시험들이 왜 실패하는지 알기 어렵다."""
    can = macro_core._tail_can_lead_to
    assert can("확", "확인") is True          # 다음 단어가 "인..."일 수 있다
    assert can("눌러확", "확인") is True       # 끝이 "확"이면 이어질 수 있다
    assert can("설정을", "확인") is False      # 무엇을 붙여도 "확인"이 안 나온다
    assert can("다음단", "다음단계") is True
    assert can("", "확인") is False
    assert can("확인", "") is False
