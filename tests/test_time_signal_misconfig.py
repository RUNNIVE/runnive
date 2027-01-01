# SPDX-FileCopyrightText: 2026 ORNel
# SPDX-License-Identifier: GPL-3.0-only
"""시간·신호 조건의 **설정이 깨졌을 때** 왜 안 걸리는지 말해주는가.

둘 다 "영영 안 걸린다"로 끝나는데, 화면의 조건 목록에는 멀쩡히 적혀 있다. 그래서
사용자에게는 **"트리거가 왜 안 먹지"**만 남고 짚을 단서가 없다.

가장 흔한 실수는 시간 조건에서 '한 번만'을 고르고 날짜를 안 적는 것이다. 신호 쪽은
기대 상태에 모르는 값이 들어간 경우인데, 신호는 이미 도착해 보관함에 들어와 있으므로
사용자는 보낸 쪽(다른 프로그램)을 의심하게 된다 - 엉뚱한 곳을 뒤지는 셈이다.

형제들은 이미 말해주고 있었다: 없는 변수, 화면 밖 검색 범위, 이미 지난 예약 시각.
"""
from datetime import datetime, timedelta

import macro_core
from macro_core import MacroEngine


def _엔진():
    e = MacroEngine()
    e.말 = []
    e.update_status = lambda m: e.말.append(str(m))
    return e


def _시간판정(설정):
    e = _엔진()
    c = dict(설정, name="시간조건", cond_type="time")
    결과 = e._evaluate_single_condition(c, None, "")
    return 결과, [m for m in e.말 if "사용할 수 없어" in m]


# ── 시간 조건 ────────────────────────────────────────────────────────────────
def test_한_번만인데_날짜를_안_적으면_알려준다():
    """가장 흔한 실수다 - '매일'을 고르려다 '한 번만'인 채로 저장하는 경우."""
    결과, 안내 = _시간판정({"time_mode": "once", "scheduled_time": "10:00"})
    assert 결과 is False
    assert 안내, "알림 없이 안 걸립니다 - 사용자는 이유를 알 수 없습니다"
    assert "날짜가 비어" in 안내[0], 안내[0]
    assert "매일" in 안내[0], "어떻게 수정하면 되는지 안 알려줍니다: %s" % 안내[0]


def test_날짜_모양이_깨지면_알려준다():
    결과, 안내 = _시간판정({"time_mode": "once", "scheduled_date": "2026/13/45",
                      "scheduled_time": "10:00"})
    assert 결과 is False and 안내, 안내
    assert "YYYY-MM-DD" in 안내[0], "올바른 형식을 표시하지 않습니다: %s" % 안내[0]


def test_시각_모양이_깨지면_알려준다():
    결과, 안내 = _시간판정({"time_mode": "daily", "scheduled_time": "25시"})
    assert 결과 is False and 안내, 안내
    assert "HH:MM" in 안내[0], 안내[0]


def test_시각이_범위를_벗어나면_알려준다():
    결과, 안내 = _시간판정({"time_mode": "daily", "scheduled_time": "99:99:99"})
    assert 결과 is False and 안내, 안내
    assert "범위" in 안내[0], 안내[0]


def test_모르는_반복_방식을_알려준다():
    결과, 안내 = _시간판정({"time_mode": "가끔", "scheduled_time": "10:00"})
    assert 결과 is False and 안내, 안내
    assert "once" in 안내[0] and "daily" in 안내[0], 안내[0]


def test_멀쩡한_설정에는_헛경고가_없다():
    """조건은 0.5초마다 도는 폴링 안에서 판정된다 - 헛경고 하나가 로그를 덮는다."""
    내일 = (datetime.now() + timedelta(days=1)).strftime("%Y-%m-%d")
    for 설정 in ({"time_mode": "daily", "scheduled_time": "23:59"},
               {"time_mode": "once", "scheduled_date": 내일, "scheduled_time": "08:30"},
               {"time_mode": "daily"}):          # 시각을 비우면 자정이다 - 멀쩡한 설정
        결과, 안내 = _시간판정(설정)
        assert not 안내, "%s 에 헛경고: %s" % (설정, 안내)


def test_같은_조건은_한_번만_알린다():
    e = _엔진()
    c = {"name": "c", "cond_type": "time", "time_mode": "once", "scheduled_time": "10:00"}
    for _ in range(6):
        e._evaluate_single_condition(c, None, "")
    assert len([m for m in e.말 if "사용할 수 없어" in m]) == 1, e.말


# ── 신호 조건 ────────────────────────────────────────────────────────────────
def _신호엔진():
    e = _엔진()
    e.conditions = [{"name": "s", "cond_type": "signal", "signal_name": "작업끝"}]
    return e


def test_모르는_기대_상태를_알려준다():
    e = _신호엔진()
    e.receive_signal("작업끝", "ok")
    e._consume_signal("작업끝", "완료")
    안내 = [m for m in e.말 if "기대 상태" in m]
    assert 안내, "알림 없이 안 걸립니다 - 전송한 쪽을 의심하게 됩니다"
    assert "ok" in 안내[0] and "any" in 안내[0], "사용할 수 있는 값을 안 알려줍니다: %s" % 안내[0]


def test_모르는_기대_상태는_기본값으로_물러난다():
    """신호는 이미 와 있다 - 영영 안 걸리는 것보다 기본으로 돌아가는 쪽이 낫다."""
    e = _신호엔진()
    e.receive_signal("작업끝", "ok")
    assert e._consume_signal("작업끝", "완료") is True


def test_아는_기대_상태는_말없이_동작한다():
    for 기대 in macro_core.SIGNAL_EXPECT:
        e = _신호엔진()
        e.receive_signal("작업끝", "ok")
        결과 = e._consume_signal("작업끝", 기대)
        assert not [m for m in e.말 if "기대 상태" in m], (기대, e.말)
        assert 결과 is (기대 in ("ok", "any")), (기대, 결과)


def test_기대와_다른_상태는_여전히_안_걸린다():
    """완료를 기다리는데 오류가 왔으면 아직 아니다 - 이 동작을 바꾸면 안 된다."""
    e = _신호엔진()
    e.receive_signal("작업끝", "error")
    assert e._consume_signal("작업끝", "ok") is False


def test_꺼내면_없어진다():
    """반복 사이클이 같은 신호로 매번 발동하면 안 된다."""
    e = _신호엔진()
    e.receive_signal("작업끝", "ok")
    assert e._consume_signal("작업끝", "ok") is True
    assert e._consume_signal("작업끝", "ok") is False
