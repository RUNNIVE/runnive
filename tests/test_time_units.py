# SPDX-FileCopyrightText: 2026 ORNel
# SPDX-License-Identifier: GPL-3.0-only
"""⏱ 시간 단위 글자를 초로 옮기는 자리.

모든 대기 시간이 여기를 지난다 — 액션 사이 간격, 사이클 반복, 조건 확인 주기, 시간 제한.
**틀려도 아무 소리가 안 난다.** 모르는 단위는 초로 읽히므로, "5 minutes"라고 적어둔
매크로가 5초만 기다리고 넘어간다. 사용자에게는 *매크로가 고장난 것*으로 보이지,
단위 철자를 의심할 일은 없다.

macro_core의 그 함수 주석은 이 위험을 이미 알고 있었다.

    "an unlisted spelling is silently 60x or 3600x wrong ... scripts and agent payloads are
     typed by hand and those are the obvious spellings to reach for."

그러면서 `min`/`hr`만 넣고 `minutes`·`hours`·`M`·`"m "`는 빠뜨렸다. 손으로 타이핑하는
곳에서 똑같이 떠오르는 철자들인데(실측: `interval_unit: "minutes"`인 매크로 파일이
아무 말 없이 읽히고 5분을 5초로 기다렸다).

실제 입력은 내지 않는다. 실제 저장 폴더도 쓰지 않는다.
"""
import json
import os
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

import script_format
from macro_core import KNOWN_TIME_UNITS, MacroEngine, unit_to_seconds_multiplier


def test_손으로_적을_법한_철자를_모두_알아듣는다():
    """UI는 s/ms/m/h만 쓰지만, 스크립트와 AI가 보내는 값은 사람이 손으로 적는다."""
    기대 = {
        0.001: ["ms", "밀리초", "msec", "msecs", "millisecond", "milliseconds"],
        1.0: ["s", "초", "sec", "secs", "second", "seconds", ""],
        60.0: ["m", "min", "mins", "minute", "minutes", "분"],
        3600.0: ["h", "hr", "hrs", "hour", "hours", "시간"],
    }
    for 배수, 철자들 in 기대.items():
        for 철자 in 철자들:
            assert unit_to_seconds_multiplier(철자) == 배수, (철자, 배수)


def test_대소문자와_앞뒤_공백에_속지_않는다():
    """`"M"`이나 `"m "`가 1초로 읽히면 1분을 1초로 기다린다 - 60배 짧다."""
    for 철자 in ("M", "Min", "MINUTES", "  m", "m  ", chr(9) + "m"):
        assert unit_to_seconds_multiplier(철자) == 60.0, 철자
    for 철자 in ("H", "HR", "Hours", " h "):
        assert unit_to_seconds_multiplier(철자) == 3600.0, 철자
    for 철자 in ("MS", "Ms", " ms "):
        assert unit_to_seconds_multiplier(철자) == 0.001, 철자


def test_모르는_단위는_초로_읽되_막지는_않는다():
    """옛 저장 파일을 못 열게 만들지 않는다. 대신 경고로 알려 준다(아래 시험)."""
    assert unit_to_seconds_multiplier("틱") == 1.0
    assert unit_to_seconds_multiplier(None) == 1.0
    assert unit_to_seconds_multiplier(12) == 1.0


def _macro(unit):
    return {
        "schema_version": 1,
        "actions": {"a": {"id": "a", "name": "클릭", "type": "single", "coords": [[1, 1]]}},
        "action_order": ["a"],
        "cycles": [{"name": "본문", "loop_mode": "once", "actions": [
            {"action_id": "a", "interval_mode": "fixed", "interval": 5,
             "interval_unit": unit}]}],
        "conditions": [],
        "global_sequence": [{"type": "cycle", "cycle_index": 0}],
        "global_loop_mode": "count", "global_loop_count": 1,
        "variables": {}, "variable_initial": {},
    }


def test_매크로_파일의_긴_철자도_제_시간만큼_기다린다():
    """**실측으로 잡은 사고.** 이 파일은 검증을 그대로 통과해서 읽히므로, 여기서
    틀리면 막아 주는 곳이 없다. 5분짜리 대기가 5초가 되어도 오류 한 줄 안 난다."""
    folder = tempfile.mkdtemp(prefix="ornel_test_units_")
    os.environ["ORNEL_DATA_DIR"] = folder
    path = os.path.join(folder, "시험.json")
    with open(path, "w", encoding="utf-8") as handle:
        json.dump(_macro("minutes"), handle, ensure_ascii=False)

    engine = MacroEngine()
    engine.update_status = lambda _m: None
    engine.load_from_file(path)

    스텝 = engine.cycles[0]["actions"][0]
    액션 = dict(engine.actions["a"])
    액션.update({"interval": 스텝["interval"], "interval_unit": 스텝["interval_unit"],
                "interval_mode": "fixed"})
    assert engine._calculate_action_wait_time(액션, 0) == 300.0


def test_모르는_단위는_경고로_드러난다():
    """막지 않기로 했으면 최소한 보이기는 해야 한다. 조용히 초로 읽히는 것이
    이 사고의 본체였다."""
    경고 = [w for w in script_format.check_state(_macro("틱")) if "단위" in w]
    assert 경고, script_format.check_state(_macro("틱"))
    assert "초로 읽힙니다" in 경고[0], 경고[0]


def test_알아듣는_단위에는_경고하지_않는다():
    """멀쩡한 매크로에 경고가 뜨면 사용자는 경고를 통째로 무시하게 된다."""
    for 단위 in ("s", "ms", "m", "h", "minutes", "HOURS", " m "):
        경고 = [w for w in script_format.check_state(_macro(단위)) if "단위" in w]
        assert not 경고, (단위, 경고)


def test_경고_목록과_실제_해석이_같은_곳에서_온다():
    """목록과 함수가 따로 놀면 경고가 거짓말을 한다 - "알아듣는다"고 해놓고 초로 읽거나,
    멀쩡한 단위에 경고를 띄우거나. 같은 실수를 macro_core의 시작 지점 변환표에서 한 번
    했으므로 여기서는 처음부터 묶어 둔다."""
    for 철자 in KNOWN_TIME_UNITS:
        assert unit_to_seconds_multiplier(철자) in (0.001, 1.0, 60.0, 3600.0), 철자
    # 목록에 없는 철자는 초로 떨어진다 - 그 둘의 경계가 곧 경고의 경계다.
    for 철자 in ("틱", "주", "day", "days"):
        assert 철자 not in KNOWN_TIME_UNITS
        assert unit_to_seconds_multiplier(철자) == 1.0


def test_단위_칸은_이름_규칙으로_찾는다():
    """새 단위 칸이 생겨도 자동으로 걸려야 한다. 목록을 따로 적어두면 그 목록이 낡는다."""
    state = _macro("s")
    state["cycles"][0]["loop_duration_unit"] = "틱"
    state["conditions"] = [{"name": "대기", "cond_type": "text", "texts": ["완료"],
                            "poll_interval_unit": "주"}]
    경고 = [w for w in script_format.check_state(state) if "단위" in w]
    assert len(경고) == 2, 경고
