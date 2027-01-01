# SPDX-FileCopyrightText: 2026 ORNel
# SPDX-License-Identifier: GPL-3.0-only
"""트리거 동작의 **목록이 네 곳에서 같은가**, 그리고 모르는 값을 조용히 넘기지 않는가.

"조건이 맞으면 무엇을 할까"의 답은 닫힌 목록이다(계속/정지/재시작/순서변경/...). 그런데
그 목록이 네 군데에 따로 적혀 있다:
  1. macro_core.TRIGGER_DIRECTIVES          <- 기준
  2. macro_core._apply_trigger_directive의 분기  <- 실제로 일하는 곳
  3. script_format._TRIGGER_DIRECTIVES      <- .ams 파서가 막는 목록
  4. backend/server.TRIGGER_DIRECTIVES      <- API가 막는 목록

새 동작을 더하면서 한 곳을 빠뜨리면, 그 동작은 어떤 길로 들어왔느냐에 따라 되기도 하고
거절당하기도 한다. 그래서 이 시험은 목록을 손으로 베끼지 않고 **각자에게서 읽어와**
맞춰본다.

그리고 더 중요한 것: 목록에 없는 값이 엔진에 닿았을 때다. 예전에는 모든 분기를 지나쳐
**아무 말 없이 "계속 진행"**이 됐다. 사용자는 "정지"를 걸어뒀다고 믿는데 매크로는 계속
클릭을 뿌린다 - 멈춰야 할 때 안 멈추는 쪽의 실패다. .ams 파서와 API는 이미 막지만,
앱이 실제로 읽고 쓰는 .json을 불러올 때는 아무도 안 본다.
"""
import io
import os
import re

import macro_core
from macro_core import MacroEngine


def _엔진():
    e = MacroEngine()
    e.말한것 = []
    e.update_status = lambda m: e.말한것.append(str(m))
    e.is_running = True
    e.pending_stop_level = None
    return e


def _분기에_적힌_동작들():
    """_apply_trigger_directive 본문에서 `directive == "..."`를 모두 긁는다."""
    with io.open(os.path.join(os.getcwd(), "macro_core.py"),
                 encoding="utf-8", newline="") as f:
        src = f.read()
    시작 = src.index("def _apply_trigger_directive")
    끝 = src.index("\n    def ", 시작 + 10)
    본문 = src[시작:끝]
    return set(re.findall(r'directive == "([a-z_]+)"', 본문))


def test_분기와_상수가_같다():
    """상수만 고치고 분기를 빠뜨리면, 그 동작은 통과는 하는데 아무 일도 안 한다."""
    분기 = _분기에_적힌_동작들()
    상수 = set(macro_core.TRIGGER_DIRECTIVES_WITH_SKIP)
    # resume/skip은 "아무것도 안 함"이라 분기가 없다 - 그것만 빼고 견준다.
    말없는것 = {"resume", "skip"}
    assert 분기 == 상수 - 말없는것, (
        "분기와 상수가 다릅니다. 분기에만=%s, 상수에만=%s"
        % (sorted(분기 - (상수 - 말없는것)), sorted((상수 - 말없는것) - 분기)))


def test_스크립트_파서의_목록과_같다():
    import script_format
    assert set(script_format._TRIGGER_DIRECTIVES) == set(macro_core.TRIGGER_DIRECTIVES), (
        ".ams 파서가 아는 동작이 엔진과 다릅니다: 파서에만=%s, 엔진에만=%s"
        % (sorted(set(script_format._TRIGGER_DIRECTIVES) - set(macro_core.TRIGGER_DIRECTIVES)),
           sorted(set(macro_core.TRIGGER_DIRECTIVES) - set(script_format._TRIGGER_DIRECTIVES))))


def test_API가_막는_목록과도_같다():
    import backend.server as srv
    assert set(srv.TRIGGER_DIRECTIVES) == set(macro_core.TRIGGER_DIRECTIVES), (
        "API가 아는 동작이 엔진과 다릅니다: API에만=%s, 엔진에만=%s"
        % (sorted(set(srv.TRIGGER_DIRECTIVES) - set(macro_core.TRIGGER_DIRECTIVES)),
           sorted(set(macro_core.TRIGGER_DIRECTIVES) - set(srv.TRIGGER_DIRECTIVES))))


def test_모르는_값은_조용히_넘어가지_않는다():
    """"정지"라고 적었다고 믿는 사람에게 아무 말 없이 계속 도는 것이 가장 나쁘다."""
    for 값 in ("stopp", "정지", "STOP", "halt", "resume ", "", None, 0):
        e = _엔진()
        e._apply_trigger_directive({}, 값)
        안내 = [m for m in e.말한것 if "알 수 없어" in m]
        assert 안내, "%r 을(를) 알림 없이 넘겼습니다" % (값,)
        assert "계속 진행" in 안내[0], "무엇을 하는지 안 알려줍니다: %s" % 안내[0]


def test_쓸_수_있는_값을_같이_알려준다():
    """무엇이 잘못됐는지만 말하고 무엇을 써야 하는지 안 말하면 고치러 갈 수가 없다."""
    e = _엔진()
    e._apply_trigger_directive({}, "halt")
    안내 = [m for m in e.말한것 if "알 수 없어" in m][0]
    for 동작 in ("stop", "restart", "resume"):
        assert 동작 in 안내, "사용할 수 있는 값에 %s가 없습니다: %s" % (동작, 안내)


def test_아는_값은_말없이_제_일을_한다():
    """검사를 넣느라 멀쩡한 실행에 경고가 끼면 실행 로그가 쓸모없어진다."""
    from macro_core import MacroTriggerException
    e = _엔진()
    e._apply_trigger_directive({}, "resume")
    e._apply_trigger_directive({}, "stop_after_cycle")
    assert e.pending_stop_level == "cycle"
    try:
        e._apply_trigger_directive({}, "stop")
    except MacroTriggerException:
        pass
    assert e.is_running is False
    assert not e.말한것, "멀쩡한 동작에 헛경고가 붙습니다: %s" % e.말한것


def test_같은_오타는_한_번만_알린다():
    """트리거는 0.5초마다 도는 폴링 안에서 불린다 - 매번 알리면 로그가 그것으로 덮인다."""
    e = _엔진()
    for _ in range(10):
        e._apply_trigger_directive({}, "stopp")
    assert len([m for m in e.말한것 if "알 수 없어" in m]) == 1, e.말한것
