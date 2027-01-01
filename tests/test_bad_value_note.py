# SPDX-FileCopyrightText: 2026 ORNel
# SPDX-License-Identifier: GPL-3.0-only
"""잘못된 설정을 알릴 때, **무엇이 잘못됐는지**를 제대로 말하는가.

녹화 재생 배속에 0을 넣으면 이렇게 떴다:

    ⚠️ '녹화1'의 녹화 재생 배속이 잘못되어 1배속으로 실행합니다: invalid int

0은 엄연한 정수다. "invalid int"를 본 사용자는 **타입이 틀린 줄 알고** 엉뚱한 곳을
고치러 간다. 하고 싶었던 말은 "0은 배속이 될 수 없다"였다.

이 저장소의 다른 안내 스무 곳은 이미 잘못된 **값**을 보여주고 있었다. 타입 이름만
보여주던 대여섯 곳이 뒤처져 있었던 것이다 - 이번에도 "형제는 지키는데 한쪽만 안
지킨다"였다.

다만 값을 그대로 쏟으면 안 된다. 좌표 500개짜리 녹화가 잘못됐을 때 그 목록이 통째로
상태줄에 찍히면 안내가 데이터에 파묻힌다.
"""
from macro_core import MacroEngine, bad_value_note


class _엔진:
    def __enter__(self):
        self.e = MacroEngine()
        self.말한것 = []
        self.e.update_status = lambda m: self.말한것.append(str(m))
        return self

    def __exit__(self, *e):
        return False


def test_범위가_틀린_값은_그_값을_보여준다():
    """0은 정수다 - "invalid int"로는 무엇이 문제인지 알 수 없다."""
    with _엔진() as E:
        E.e._recording_playback_speed({"id": "A", "name": "녹화1", "playback_speed": 0})
    안내 = [m for m in E.말한것 if "배속" in m]
    assert 안내, "배속 0인데 아무 말도 안 했습니다"
    assert "0" in 안내[0], "잘못된 값을 표시하지 않습니다: %s" % 안내[0]
    assert "invalid int" not in 안내[0], (
        "타입 이름만 말합니다 - 사용자가 타입을 의심하게 됩니다: %s" % 안내[0])


def test_음수_대기도_그_값을_보여준다():
    with _엔진() as E:
        E.e._recording_delay({"id": "A", "name": "녹화1"}, -50, "ms", 1.0, 100.0, "간격")
    안내 = [m for m in E.말한것 if "간격" in m]
    assert 안내, E.말한것
    assert "-50" in 안내[0], 안내[0]


def test_덩어리는_쏟지_않고_크기로_말한다():
    """좌표 500개짜리 녹화가 잘못됐을 때 목록이 통째로 찍히면 안내가 파묻힌다."""
    큰것 = list(range(500))
    말 = bad_value_note(큰것)
    assert len(말) < 40, "덩어리를 그대로 쏟습니다: %d자" % len(말)
    assert "500" in 말 and "list" in 말, 말
    assert bad_value_note({"a": 1, "b": 2}) == "dict 2개"


def test_긴_글자도_잘라서_보여준다():
    말 = bad_value_note("가" * 500)
    assert len(말) <= 70, len(말)
    assert 말.endswith("..."), 말


def test_짧은_값은_그대로():
    assert bad_value_note(0) == "0"
    assert bad_value_note(-3.5) == "-3.5"
    assert bad_value_note("빠름") == "빠름"
    assert bad_value_note(None) == "None"


def test_타입이_진짜_문제일_때도_알아볼_수_있다():
    """목록이어야 하는 칸에 사전이 들어온 경우 - 종류를 말해야 한다."""
    with _엔진() as E:
        E.e._recording_list({"id": "A", "name": "녹화1", "buttons": {"x": 1}}, "buttons")
    안내 = [m for m in E.말한것 if "목록이 아니" in m]
    assert 안내, E.말한것
    assert "dict" in 안내[0], 안내[0]


def test_어떤_값이_와도_여기서_터지지_않는다():
    """이 함수가 불리는 자리는 **이미 실패를 알리는 중**이다.

    여기서 예외가 나가면 곱게 물러나던 실패가 매크로를 죽이는 실패로 바뀐다. 파이썬은
    자릿수 4300이 넘는 정수를 str()로 바꾸려 하면 예외를 낸다 - 저장 파일이나 AI가 쓴
    매크로에 그런 숫자가 들어올 수 있다. 타입 이름만 쓰던 예전 코드는 이 문제를 피해
    갔으므로, 값을 보여주게 바꾸면서 그 안전함을 잃으면 개악이다.
    """
    class _터지는것:
        def __str__(self):
            raise RuntimeError("일부러 터뜨림")

    class _길이가_터지는것:
        def __len__(self):
            raise RuntimeError("일부러 터뜨림")

    for 값 in (10 ** 5000, -(10 ** 5000), _터지는것(), _길이가_터지는것(),
              float("inf"), float("nan"), b"\xff\xfe", object()):
        말 = bad_value_note(값)          # 예외가 나면 여기서 터진다
        assert isinstance(말, str) and 말, "빈 안내를 돌려줬습니다: %r" % (값,)


def test_자릿수_큰_정수가_와도_안내는_나간다():
    """실패 안내 자체가 사라지면 사용자는 아무 단서도 못 받는다."""
    엔진 = MacroEngine()
    말한것 = []
    엔진.update_status = lambda m: 말한것.append(str(m))
    결과 = 엔진._recording_playback_speed(
        {"id": "A", "name": "녹화1", "playback_speed": 10 ** 5000})
    assert 결과 == 1.0, "안전한 기본값으로 안 물러났습니다: %s" % 결과
    assert [m for m in 말한것 if "배속" in m], "아무 말도 못 했습니다"
