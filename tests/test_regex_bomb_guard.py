# SPDX-FileCopyrightText: 2026 ORNel
# SPDX-License-Identifier: GPL-3.0-only
"""폭주하는 정규식을 실행 전에 막는가.

이것이 중요한 이유: 파이썬의 정규식은 도는 동안 인터프리터를 놓지 않는다. 폭주하는 식
하나가 **앱 전체를 얼린다 - F10(정지)도 안 먹고 창도 안 그려진다.** 시간 제한을 걸
방법이 없으므로(macro_core의 실측 주석 참고) 유일한 방어는 실행 전에 거절하는 것이다.

막는 선은 실측으로 그었다. 너무 느슨하면 앱이 얼고, 너무 빡빡하면 멀쩡한 식을 거절해
사용자가 쓸 수 없게 된다. 양쪽 다 나쁘다.

여기서 **폭탄을 실제로 돌려보지는 않는다** - 돌리면 이 시험이 그대로 얼어붙는다.
"거절하는가"만 본다. 진짜 폭주하는지는 개발 중 별도 프로세스에서 확인했고, 그 결과를
아래 목록에 적어 둔다.
"""
from macro_core import MacroEngine


def _받아들이나(패턴):
    """진짜 길로 물어본다 - 방어가 두 겹이라 한쪽만 부르면 잘못 읽는다."""
    try:
        MacroEngine()._compile_user_pattern(패턴, {"case_sensitive": True})
        return True
    except Exception:
        return False


# 전부 별도 프로세스에서 3초 제한으로 실측한 것들이다(재료 30~40자에 몇 분씩 돈다).
폭탄 = [
    "(a+)+$",
    "(a*)*b",
    "(x+x+)+y",
    "([a-z]+)+$",
    r"^(\d+)*$",
    r"(\w+\s?)*$",      # 재료가 전부 낱말 글자일 때 터진다
    "(a{1,10})+$",      # 횟수로 묶여 있어도 갈래가 셋 이상이면 터진다
    "(a{1,3})+$",
    "(a|a)*$",          # 똑같은 갈래 둘
    "(a|a)+$",
]

# 전부 실측에서 정상이었다. 막으면 사용자가 쓸 수 없게 되는 흔한 식들이다.
멀쩡한것 = [
    r"(\d+)",
    r"([A-Z]{2,4}-\d+)",
    r"(\w+)@(\w+)\.com",
    r"^\s*(.+?)\s*$",
    "(cat|dog)+$",
    "(a|b)*$",
    r"(\s|\t)+$",
    "(a|aa)+$",
    "(a|ab)+$",
    r"(\d|\d\d)+$",
    "(a{1,2})+$",                    # 갈래 둘 - 안 터진다
    "(a{2,3})+$",
    "(a{3})+$",                      # 고정 횟수 - 갈래가 없다
    r"(\d{1,3}\.){1,4}$",            # 바깥이 횟수로 묶여 있어 갈래가 81가지에서 멈춘다
    r"(\d{1,3}\.){3}\d{1,3}$",       # 흔한 IP 주소 식 - 반드시 통과해야 한다
    "[0-9]+",
    "(abc)+",
]


def test_폭주하는_식은_전부_막는다():
    새는것 = [p for p in 폭탄 if _받아들이나(p)]
    assert not 새는것, (
        "이 식들은 앱 전체를 얼립니다(F10도 안 먹습니다). 실행 전에 차단해야 합니다:\n  "
        + "\n  ".join(새는것))


def test_멀쩡한_식은_하나도_막지_않는다():
    """헛거절은 조용한 고장이 아니라 '쓸 수 없음'이다 - 사용자는 이유도 모른 채 막힌다."""
    막힌것 = [p for p in 멀쩡한것 if not _받아들이나(p)]
    assert not 막힌것, (
        "실측에서 멀쩡했던 식을 차단합니다 - 사용자가 이 식을 사용할 수 없게 됩니다:\n  "
        + "\n  ".join(막힌것))


def test_거절할_때_고치는_법을_알려준다():
    """"정규식 오류"만 띄우면 자기 식의 어디가 문제인지 알 방법이 없다."""
    for 패턴, 있어야할말 in (("(a+)+$", "반복"), ("(a|a)*$", "선택지")):
        try:
            MacroEngine()._compile_user_pattern(패턴, {"case_sensitive": True})
            raise AssertionError("%s 를 차단하지 않았습니다" % 패턴)
        except AssertionError:
            raise
        except Exception as exc:
            말 = str(exc)
            assert 있어야할말 in 말, "%s: %s" % (패턴, 말)
            assert "예:" in 말, "수정하는 예를 표시하지 않습니다: %s" % 말


def test_바깥이_횟수로_묶여_있으면_통과시킨다():
    """갈래가 아무리 많아도 바깥이 유한하면 전체도 유한하다 - IP 주소 식이 여기 속한다."""
    assert MacroEngine()._nested_quantifier(r"(\d{1,3}\.){1,4}$") is None
    assert MacroEngine()._nested_quantifier(r"(\d{1,3}\.){3}") is None


def test_안쪽_갈래가_셋_이상일_때만_센다():
    """실측 경계다 - 둘이면 안 터지고 셋부터 터진다."""
    assert MacroEngine()._nested_quantifier("(a{1,2})+$") is None
    assert MacroEngine()._nested_quantifier("(a{1,3})+$") is not None


def test_반복이_안_붙은_겹친_갈래는_안_막는다():
    """`(a|a)` 자체는 느릴 이유가 없다 - 바깥 반복과 곱해질 때만 문제다."""
    assert MacroEngine()._duplicate_alternation("(a|a)") is None
    assert MacroEngine()._duplicate_alternation("(a|a)*") is not None
