# SPDX-FileCopyrightText: 2026 ORNel
# SPDX-License-Identifier: GPL-3.0-only
"""설정이 잘못됐을 때, 안내가 **사용자가 아는 이름**으로 액션을 부르는가.

설정이 잘못된 액션을 만나면 엔진은 멈추지 않고 기본값으로 물러나면서 상태줄에 알린다.
그 안내가 액션을 가리키는 방식이 문제였다 - 안쪽에서 쓰는 id(UUID)를 그대로 넣어서
이렇게 떴다:

    ⚠️ '713a9019-67e9-4857-bc97-55ef4a9f8195'의 반복 횟수가 잘못되어 한 번만 실행합니다

UUID는 화면 어디에도 안 나온다. 액션 목록에는 "좌클릭1" 같은 이름만 보인다. 그래서
사용자는 **어느 액션이 문제인지 알 수 없고**, 고치러 갈 곳도 못 찾는다. 안내가 있으나
마나가 되는 것이다.

중복 방지 키는 계속 id를 써야 한다 - 이름이 같은 액션 둘이 한 번의 안내로 합쳐지면
한쪽 문제가 묻히기 때문이다. 그래서 '가리키는 이름'과 '보여줄 이름'은 서로 다르다.
"""
from macro_core import MacroEngine, action_display_name


class _엔진:
    def __enter__(self):
        self.e = MacroEngine()
        self.말한것 = []
        self.e.update_status = lambda m: self.말한것.append(str(m))
        return self

    def __exit__(self, *e):
        return False

    def 안내(self):
        return [m for m in self.말한것 if "⚠️" in m]


def _액션(**kw):
    a = {"id": "713a9019-67e9-4857-bc97-55ef4a9f8195", "name": "좌클릭1",
         "type": "single", "coords": [(10, 10)]}
    a.update(kw)
    return a


def test_안내는_액션_이름으로_부른다():
    with _엔진() as E:
        E.e._action_loop_settings(_액션(loop_mode="count", loop_count=0))
    안내 = E.안내()
    assert 안내, "잘못된 반복 횟수인데 아무 말도 안 했습니다"
    assert "좌클릭1" in 안내[0], "이름으로 안 부릅니다: %s" % 안내[0]
    assert "713a9019" not in 안내[0], (
        "안내에 UUID가 들어갑니다 - 사용자는 이게 어느 액션인지 모릅니다: %s" % 안내[0])


def test_대기_설정_안내도_마찬가지():
    with _엔진() as E:
        E.e._calculate_action_wait_time(
            _액션(interval_mode="sequence", sequence_type="custom",
                seq_custom="숫자아님"), 0)
    안내 = E.안내()
    assert 안내, "잘못된 수열인데 아무 말도 안 했습니다"
    assert "좌클릭1" in 안내[0] and "713a9019" not in 안내[0], 안내[0]


def test_이름이_없으면_id라도_보여준다():
    """이름 없는 액션은 외부에서 들어온 것뿐이지만, 그때 빈칸을 보여주면 더 나쁘다."""
    assert action_display_name({"id": "ABC", "type": "single"}) == "ABC"
    assert action_display_name({"type": "single"}) == "single"
    assert action_display_name({}) == "액션"
    assert action_display_name({}, "record") == "record"


def test_이름이_같아도_따로_알려준다():
    """중복 방지 키까지 이름으로 바꾸면, 같은 이름의 두 액션 중 한쪽 문제가 묻힌다."""
    with _엔진() as E:
        E.e._action_loop_settings(_액션(id="AAA", name="같은이름", loop_count=0,
                                     loop_mode="count"))
        E.e._action_loop_settings(_액션(id="BBB", name="같은이름", loop_count=0,
                                     loop_mode="count"))
    assert len(E.안내()) == 2, (
        "이름이 같은 다른 액션 둘인데 한 번만 알렸습니다: %s" % E.안내())


def test_같은_액션은_한_번만_알린다():
    """같은 액션이 백 번 돌 때 같은 줄이 백 번 뜨면 실행 로그가 그것으로 덮인다."""
    with _엔진() as E:
        for _ in range(5):
            E.e._action_loop_settings(_액션(loop_mode="count", loop_count=0))
    assert len(E.안내()) == 1, E.안내()
