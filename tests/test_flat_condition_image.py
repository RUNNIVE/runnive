# SPDX-FileCopyrightText: 2026 ORNel
# SPDX-License-Identifier: GPL-3.0-only
"""무늬 없는(단색) 조건 이미지가 **어디에나 맞아버리는** 것을 막는가.

조건 이미지를 잡을 때 단색 영역을 고르는 일은 흔하다 - 빈 패널, 흰 바탕, 단색 버튼
안쪽. 그런데 완전한 단색 템플릿은 **무작위 잡음 화면에서도 1.0000점**으로 맞는다.
쓰는 비교 방식(TM_CCOEFF_NORMED)이 평균을 빼고 표준편차로 나누는데, 단색이면 그
나누는 값이 0이라 계산이 무너지기 때문이다.

그러면 "이 버튼이 보이면 눌러라"가 **언제나 참**이 된다. 사용자는 조건이 일하고 있다고
믿는데 실은 아무것도 안 거른다. 화면 인식 클릭은 더 나쁘다 - '있냐 없냐'가 아니라 '어디냐'를
쓰므로 엉뚱한 자리를 누른다.

경계는 절벽이라 안전하게 그을 수 있다(실측): 픽셀 하나만 1 달라도 점수가 0.037로
떨어지고, 평범한 UI 조각은 표준편차가 40을 넘는다.
"""
import base64
import io

import macro_core
from macro_core import MacroEngine, template_has_no_pattern


def _png(만들기):
    from PIL import Image
    img = 만들기()
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    return base64.b64encode(buf.getvalue()).decode()


def _단색(색=(200, 200, 200), 크기=(80, 40)):
    from PIL import Image
    return _png(lambda: Image.new("RGB", 크기, 색))


def _무늬(크기=(80, 40)):
    from PIL import Image
    import numpy as np
    rng = np.random.default_rng(3)
    return _png(lambda: Image.fromarray(
        rng.integers(0, 255, (크기[1], 크기[0], 3), dtype=np.uint8)))


def _화면():
    from PIL import Image
    import numpy as np
    rng = np.random.default_rng(11)
    return Image.fromarray(rng.integers(0, 255, (300, 400, 3), dtype=np.uint8))


class _엔진:
    def __enter__(self):
        self.e = MacroEngine()
        self.말한것 = []
        self.e.update_status = lambda m: self.말한것.append(str(m))
        self.e.is_running = True
        return self

    def __exit__(self, *e):
        return False


def test_단색_이미지는_잡음_화면에서도_맞는다는_전제():
    """고치려는 것이 실재하는지부터 확인한다 - 이 전제가 깨지면 수정도 의미가 없다."""
    import cv2
    import numpy as np
    from PIL import Image
    단색 = cv2.cvtColor(np.array(Image.new("RGB", (80, 40), (200, 200, 200))),
                      cv2.COLOR_RGB2GRAY)
    화면 = cv2.cvtColor(np.array(_화면()), cv2.COLOR_RGB2GRAY)
    점수 = float(cv2.minMaxLoc(cv2.matchTemplate(화면, 단색, cv2.TM_CCOEFF_NORMED))[1])
    assert 점수 > 0.99, (
        "단색 템플릿이 더는 아무 데나 안 맞습니다(%.4f) - OpenCV가 변경됐다면 "
        "이 방어가 아직 필요한지 다시 보세요" % 점수)


def test_단색이면_못_찾은_것으로_둔다():
    with _엔진() as E:
        결과 = E.e._evaluate_single_condition(
            {"name": "빈칸", "cond_type": "image", "images": [_단색()]}, _화면(), "")
    assert 결과 is False, "단색 이미지가 참으로 판정됩니다 - 조건이 아무것도 안 거릅니다"


def test_왜_그런지_말해준다():
    """조용히 거짓이면 사용자는 '왜 안 찾지'로 헤맨다 - 이유와 할 일을 같이 준다."""
    with _엔진() as E:
        E.e._evaluate_single_condition(
            {"name": "빈칸", "cond_type": "image", "images": [_단색()]}, _화면(), "")
    안내 = [m for m in E.말한것 if "무늬" in m]
    assert 안내, E.말한것
    assert "다시 캡처" in 안내[0], "무엇을 해야 하는지 안 알려줍니다: %s" % 안내[0]


def test_무늬가_있으면_그대로_판정한다():
    """멀쩡한 이미지를 거절하면 이 방어가 개악이 된다."""
    무늬 = _무늬()
    with _엔진() as E:
        없는화면 = E.e._evaluate_single_condition(
            {"name": "있는것", "cond_type": "image", "images": [무늬]}, _화면(), "")
    assert 없는화면 is False, "화면에 없는데 찾았다고 합니다"
    assert not [m for m in E.말한것 if "무늬" in m], (
        "무늬가 있는 이미지를 단색으로 오해합니다: %s" % E.말한것)


def test_AND는_단색_하나로_전체가_거짓():
    """OR이면 다른 이미지가 구제할 수 있지만, AND는 그 한 장이 못 맞으면 끝이다."""
    with _엔진() as E:
        결과 = E.e._evaluate_single_condition(
            {"name": "섞임", "cond_type": "image", "match_mode": "all",
             "images": [_단색(), _무늬()]}, _화면(), "")
    assert 결과 is False


def test_찾아_클릭은_그_이미지를_건너뛴다():
    """여기서는 '어디냐'를 쓰므로, 통과시키면 엉뚱한 자리를 누른다."""
    with _엔진() as E:
        E.e._grab_screen = lambda: (_화면(), 0, 0)
        찾은것 = E.e._find_all_matches(
            {"name": "빈칸클릭", "target_type": "image", "images": [_단색()]})
    assert 찾은것 == [], "단색 이미지로 찾은 위치를 반환합니다: %s" % (찾은것,)
    assert [m for m in E.말한것 if "무늬" in m], E.말한것


def test_경계는_거의_0일_때만():
    """빡빡하게 잡아야 멀쩡한 이미지를 안 거절한다 - 한 픽셀만 달라도 안 위험하다."""
    import numpy as np
    완전단색 = np.full((40, 80), 200, dtype=np.uint8)
    한픽셀 = np.full((40, 80), 200, dtype=np.uint8)
    한픽셀[0, 0] = 201
    assert template_has_no_pattern(완전단색) is True
    assert template_has_no_pattern(한픽셀) is False
    assert macro_core.FLAT_TEMPLATE_STD < 0.02, (
        "경계가 느슨하면 멀쩡한 이미지를 거절합니다: %s" % macro_core.FLAT_TEMPLATE_STD)


def test_이상한_것이_와도_안_터진다():
    """판단하다 터지면, 막으려던 것보다 더 나쁜 일이 된다."""
    for 값 in (None, "텍스트", 5, object()):
        assert template_has_no_pattern(값) is False


def test_무늬_없음과_못_읽음은_다른_진단이다():
    """할 일이 완전히 다르다 - 다시 **등록**하기(깨진 파일) vs 다시 **오리기**(단색).

    무늬 없는 이미지를 "못 읽음"으로 세면 진단이 "이미지 데이터가 깨졌습니다"라고
    말한다. 사용자는 멀쩡한 파일을 다시 등록하며 시간을 버리고, 다시 등록해도 똑같이
    안 되니 이번엔 임계값을 낮춘다 - 그것도 소용없다.
    """
    with _엔진() as E:
        E.e._grab_screen = lambda: (_화면(), 0, 0)
        E.e._find_all_matches(
            {"name": "빈칸클릭", "target_type": "image", "images": [_단색()]})
        진단 = " ".join("%s %s" % (k, v) for k, v in E.e._last_find_diag.items())
    assert "무늬가 없습니다" in 진단, 진단
    assert "깨졌" not in 진단, "멀쩡한 파일을 깨졌다고 합니다: %s" % 진단
    assert "다시 지정" in 진단, "무엇을 해야 하는지 안 알려줍니다: %s" % 진단


def test_섞여_있으면_쓸_수_있는_쪽으로_진단한다():
    """한 장이라도 쓸 만하면 평소 진단(얼마나 가까웠는지)이 나와야 한다."""
    with _엔진() as E:
        E.e._grab_screen = lambda: (_화면(), 0, 0)
        E.e._find_all_matches(
            {"name": "섞임클릭", "target_type": "image", "images": [_단색(), _무늬()]})
        진단 = E.e._last_find_diag
    합 = " ".join("%s %s" % (k, v) for k, v in 진단.items())
    assert "유사도" in 합, "평소 진단이 사라졌습니다: %s" % 진단
    assert "무늬 없어 건너뛴 이미지" in 진단, (
        "건너뛴 장수를 안 알려줍니다 - 사용자는 한 장이 빠진 줄 모릅니다: %s" % 진단)
