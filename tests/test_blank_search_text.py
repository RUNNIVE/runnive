# SPDX-FileCopyrightText: 2026 ORNel
# SPDX-License-Identifier: GPL-3.0-only
"""찾을 **글자가 공백뿐일 때** 조건이 언제나 참이 되지 않는가.

글자 조건은 양쪽 다 소문자로 바꾸고 공백을 지운 뒤 견준다 - OCR이 띄어쓰기를 자주
틀리기 때문이다. 그런데 **공백만 적힌 말**은 지우고 나면 빈 텍스트가 되고, 빈 텍스트는
어떤 글자 안에도 들어 있다.

그러면 "이 글자가 보이면 눌러라"가 **화면과 상관없이 언제나 참**이 된다. 무늬 없는
이미지가 화면 아무 데나 맞던 것과 같은 모양이다. 화면 인식 클릭은 더 나쁘다 - 아무 글자에나
맞아 엉뚱한 자리를 누른다.

어떻게 들어오나: 글자 칸에 공백을 하나 눌렀거나, 낱말을 지우면서 뒤 공백이 남았거나,
AI가 쓴 매크로에 " "가 들어간 경우. **전부 눈에 안 보이는 실수다.**
"""
from PIL import Image

from macro_core import MacroEngine, normalized_search_texts

_화면 = Image.new("RGB", (200, 100), (250, 250, 250))


def _판정(찾을것, 화면글자, 모드="any"):
    e = MacroEngine()
    말 = []
    e.update_status = lambda m: 말.append(str(m))
    e._ocr_full_screen = lambda img: 화면글자
    cond = {"name": "텍스트조건", "cond_type": "text", "texts": 찾을것, "match_mode": 모드}
    결과 = e._evaluate_single_condition(cond, _화면, 화면글자)
    return 결과, [m for m in 말 if "공백뿐" in m]


def test_공백만_적으면_언제나_참이_되지_않는다():
    결과, 안내 = _판정(["   "], "화면에 아무 텍스트나 있음")
    assert 결과 is False, "화면과 상관없이 참이 됩니다 - 조건이 아무것도 안 거릅니다"
    assert 안내, "알림 없이 건너뛰었습니다"
    assert "항상 감지" in 안내[0], "왜 문제인지 안 알려줍니다: %s" % 안내[0]


def test_탭만_적어도_마찬가지():
    결과, 안내 = _판정(["\t"], "아무 텍스트")
    assert 결과 is False and 안내, (결과, 안내)


def test_멀쩡한_글자와_섞여_있어도_공백이_구제하지_않는다():
    """OR이면 공백 하나가 전체를 참으로 만든다 - 멀쩡한 쪽이 없는데도 발동한다."""
    결과, 안내 = _판정(["확인", "  "], "취소만 있는 화면")
    assert 결과 is False, "없는 텍스트인데 공백이 대신 일치합니다"
    assert 안내, 안내


def test_AND에서도_공백이_통과시키지_않는다():
    결과, _ = _판정(["   "], "아무 텍스트", 모드="all")
    assert 결과 is False


def test_멀쩡한_글자는_예전처럼_찾는다():
    """방어를 넣느라 정상 동작을 망가뜨리면 안 된다."""
    for 찾을것, 화면, 기대 in ((["확인"], "확인 버튼입니다", True),
                          (["취소"], "확인 버튼입니다", False),
                          (["확인 버튼"], "확인버튼입니다", True),   # 띄어쓰기 달라도
                          (["OK"], "ok 입니다", True)):             # 대소문자 달라도
        결과, 안내 = _판정(찾을것, 화면)
        assert 결과 is 기대, (찾을것, 화면, 결과)
        assert not 안내, "멀쩡한 텍스트에 헛경고: %s" % 안내


def test_찾아_클릭도_공백을_건너뛴다():
    """여기서는 '어디냐'를 쓰므로, 통과시키면 아무 자리나 누른다."""
    e = MacroEngine()
    말 = []
    e.update_status = lambda m: 말.append(str(m))
    e._grab_screen = lambda: (_화면, 0, 0)
    찾은것 = e._find_all_matches(
        {"name": "빈글자클릭", "target_type": "text", "texts": ["  "]})
    assert 찾은것 == [], "공백으로 찾은 위치를 반환합니다: %s" % (찾은것,)
    assert [m for m in 말 if "공백뿐" in m], 말


def test_정규화_규칙_자체():
    """빈 목록과 '전부 공백'은 결과가 같아야 한다 - 둘 다 쓸 것이 없다."""
    assert normalized_search_texts(["확인", "  ", "", None, "\t", "OK 눌러"]) == [
        "확인", "ok눌러"]
    assert normalized_search_texts([]) == []
    assert normalized_search_texts(None) == []
    걸러낸것 = []
    normalized_search_texts(["  ", "확인"], on_blank=걸러낸것.append)
    assert 걸러낸것 == ["  "], 걸러낸것
