# SPDX-FileCopyrightText: 2026 ORNel
# SPDX-License-Identifier: GPL-3.0-only
""""매번 조금씩 다르게 움직이기"가 **설정 화면에 적은 약속만큼만** 흔드는가.

설정 화면은 "모든 클릭 좌표가 상하좌우 3px 이내로 달라집니다"라고 말한다. 사용자는
그 숫자 하나를 보고 "작은 아이콘도 괜찮겠지"를 판단하고 이 설정을 켠 채 둔다.

그런데 실제로는 **좌/우/휠 클릭만 혼자 5px**이었다 - 가장 많이 쓰는 액션이, 하필
약속보다 격하게 빗나가고 있었다. 지름으로 치면 6px 약속에 10px 실물이다. 작은 버튼을
누르는 매크로가 "가끔 안 눌린다"가 되는데, 사용자는 흔들기를 3px로 알고 있으니 그쪽을
의심하지 않는다.

이 시험은 숫자를 손으로 베끼지 않는다. **코드의 상수와 화면의 문구에서 각각 읽어와
맞춰본다** - 한쪽만 고치면 여기서 걸린다.
"""
import io
import os
import re

import macro_core


def _읽기(*조각):
    with io.open(os.path.join(os.getcwd(), *조각), encoding="utf-8", newline="") as f:
        return f.read()


def test_설정_화면이_말하는_숫자와_코드의_상수가_같다():
    html = _읽기("frontend", "index.html")
    m = re.search(r"모든 클릭 좌표가 상하좌우 (\d+)px 이내로 달라집니다", html)
    assert m, "설정 화면에서 흔들기 약속 문구를 찾지 못했습니다 (문구가 변경됐다면 이 시험도 함께)"
    적힌숫자 = int(m.group(1))
    assert 적힌숫자 == macro_core.CLICK_JITTER_PX, (
        "설정 화면은 %dpx라고 하는데 코드는 %dpx입니다. "
        "사용자는 화면의 숫자를 믿고 이 설정을 켭니다."
        % (적힌숫자, macro_core.CLICK_JITTER_PX))


def test_어느_클릭_경로도_약속보다_더_흔들지_않는다():
    """흔들기를 적은 곳이 여럿이라, 하나만 뒤처지면 그 액션만 몰래 더 빗나간다."""
    src = _읽기("macro_core.py")
    넘는곳 = []
    for m in re.finditer(r"random\.randint\(-(\d+), (\d+)\)", src):
        폭 = max(int(m.group(1)), int(m.group(2)))
        if 폭 > macro_core.CLICK_JITTER_PX:
            넘는곳.append("%d행: ±%d" % (src[:m.start()].count("\n") + 1, 폭))
    assert not 넘는곳, (
        "약속(±%dpx)보다 크게 흔드는 곳이 있습니다:\n  %s"
        % (macro_core.CLICK_JITTER_PX, "\n  ".join(넘는곳)))


def test_흔드는_식이_한_곳에만_있다():
    """부르는 곳마다 식을 적어 두면, 약속이 바뀔 때 반드시 한 곳이 뒤처진다."""
    src = _읽기("macro_core.py")
    줄 = src.splitlines()
    도우미 = next(i for i, l in enumerate(줄) if "def _jittered_click_point" in l)
    다음함수 = next(i for i, l in enumerate(줄[도우미 + 1:], 도우미 + 1)
                 if l.startswith("    def "))
    밖에적은곳 = [i + 1 for i, l in enumerate(줄)
              if "random.randint(-CLICK_JITTER_PX" in l and not (도우미 < i < 다음함수)]
    assert not 밖에적은곳, (
        "흔드는 식을 도우미 밖에서 또 적었습니다: %s행. _jittered_click_point 하나만 사용하세요."
        % 밖에적은곳)
    부른곳 = src.count("_jittered_click_point(")
    assert 부른곳 >= 7, (
        "클릭 좌표를 정하는 곳들이 도우미를 안 사용하고 있습니다 (지금 %d군데)." % 부른곳)


def test_실제로_흔들어_보면_약속_안에_들어온다():
    """문구·상수가 맞아도 계산이 틀릴 수 있으니, 엔진을 실제로 돌려 폭을 재어 본다."""
    e = macro_core.MacroEngine()
    e.use_antiban = True
    최대 = 0
    for _ in range(400):
        x, y = e._jittered_click_point(1000, 1000)
        최대 = max(최대, abs(x - 1000), abs(y - 1000))
    assert 최대 <= macro_core.CLICK_JITTER_PX, (
        "실측 흔들림이 %dpx로 약속(%dpx)을 넘습니다" % (최대, macro_core.CLICK_JITTER_PX))
    assert 최대 >= 1, "흔들기를 켰는데 한 번도 안 흔들렸습니다 - 설정이 안 먹는 것일 수 있습니다"


def test_끄면_한_픽셀도_안_움직인다():
    """정밀한 좌표가 필요해서 끈 사람에게는 이게 이 설정의 전부다."""
    e = macro_core.MacroEngine()
    e.use_antiban = False
    for _ in range(50):
        assert e._jittered_click_point(1000, 1000) == (1000, 1000)
