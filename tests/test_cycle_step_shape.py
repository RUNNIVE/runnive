# SPDX-FileCopyrightText: 2026 ORNel
# SPDX-License-Identifier: GPL-3.0-only
"""사이클 스텝의 기본 모양이 **만드는 길마다 같은가**.

`_make_cycle_step`에 "이것이 그 모양의 단일 진실 공급원이다 - server.py가 따라 적으니
바뀌면 함께 고쳐야 한다"고 적혀 있다. 그런데 서버의 만들기 엔드포인트들은 같은 dict를
**손으로 베껴** 쓴다. 지금은 열두 군데가 전부 같지만, 그 규칙을 지키는 것은 사람의
기억뿐이었다.

스텝 칸이 하나 빠지면 그 액션은 화면에 "대기: undefined"로 뜨고, 스텝 편집 창에서도
값이 비어 보인다. 만드는 길에 따라 달라지므로 "어떤 액션만 이상하다"가 되어 원인을
찾기 어렵다.

이 시험은 규칙을 기억이 아니라 코드로 지킨다 - 새 액션을 더하면서 스텝 리터럴을
베낄 때 칸을 빠뜨리면 바로 걸린다.
"""
import io
import os
import re

from macro_core import MacroEngine


def _서버소스():
    with io.open(os.path.join(os.getcwd(), "backend", "server.py"),
                 encoding="utf-8", newline="") as f:
        return f.read()


def _손으로_적은_스텝들(src):
    """`setdefault("actions", []).append({...})` 또는 새 액션 관문 `_place_new_action_step(req.cycle_index, {...})`로
    적힌 스텝 리터럴들(2026-11-09부터 설정 창 액션은 관문을 지난다 - tests/test_no_place_actions.py). 관문 호출 끝의
    `, place=req.place`(트리거 창에서 만들기)는 스텝 모양이 아니다."""
    결과 = []
    for m in re.finditer(r'(?:setdefault\("actions", \[\]\)\.append\(|_place_new_action_step\(req\.cycle_index, )\{(.*?)\}(?:, place=req\.place)?\)',
                         src, re.S):
        줄번호 = src[:m.start()].count("\n") + 1
        칸 = set(re.findall(r'"([a-z_]+)":', m.group(1)))
        결과.append((줄번호, 칸))
    return 결과


def test_서버가_적는_스텝이_엔진의_모양과_같다():
    기준 = set(MacroEngine()._make_cycle_step("AID"))
    적은것 = _손으로_적은_스텝들(_서버소스())
    assert len(적은것) >= 10, f"스텝 리터럴을 거의 찾지 못했습니다: {len(적은것)}"

    어긋남 = []
    for 줄번호, 칸 in 적은것:
        빠진것 = sorted(기준 - 칸)
        더한것 = sorted(칸 - 기준)
        if 빠진것 or 더한것:
            어긋남.append(f"server.py:{줄번호} 빠짐={빠진것} 더함={더한것}")
    assert not 어긋남, (
        "사이클 스텝을 손으로 입력한 곳이 엔진의 모양과 다릅니다:\n  "
        + "\n  ".join(어긋남)
        + "\n(_make_cycle_step이 그 형식의 단일 진실 공급원입니다)")


def test_손으로_적은_것들끼리도_서로_같다():
    """하나만 고치고 나머지를 빠뜨리면 만드는 길에 따라 스텝이 달라진다."""
    적은것 = _손으로_적은_스텝들(_서버소스())
    조합 = {}
    for 줄번호, 칸 in 적은것:
        조합.setdefault(frozenset(칸), []).append(줄번호)
    assert len(조합) == 1, (
        "스텝 리터럴이 서로 다른 칸 조합을 사용합니다: "
        + "; ".join(f"{sorted(칸)} @ {줄}" for 칸, 줄 in 조합.items()))


def test_엔진이_만드는_스텝에_꼭_있어야_할_칸들():
    """빠지면 화면에 "대기: undefined"가 뜨고 스텝 편집 창의 값이 비어 보인다."""
    step = MacroEngine()._make_cycle_step("AID")
    for 칸 in ("action_id", "interval", "interval_unit", "interval_mode",
               "interval_min", "interval_max", "interval_min_unit",
               "interval_max_unit", "loop_mode", "loop_count",
               "loop_duration", "loop_duration_unit"):
        assert 칸 in step, f"'{칸}'이 빠졌습니다"
    assert step["action_id"] == "AID"
