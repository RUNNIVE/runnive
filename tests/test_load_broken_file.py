# SPDX-FileCopyrightText: 2026 ORNel
# SPDX-License-Identifier: GPL-3.0-only
"""**깨진 저장 파일**을 먹였을 때 파이썬 원문 오류가 새지 않는가.

손으로 고친 .json, 옛 버전이 쓴 파일, AI가 만든 워크플로, 동기화 중에 잘린 파일 -
이번 세션에서 찾은 버그 상당수가 이 길로 들어왔다.

불러오기는 이미 대부분을 한국어로 거절한다("매크로 파일의 actions 항목 형식이
올바르지 않습니다"처럼). 그런데 **두 자리만** 파이썬 원문이 그대로 나갔다:

    coords가 숫자        -> 'int' object is not iterable
    형식 번호가 글자       -> '>' not supported between instances of 'str' and 'int'

사용자에게는 뜻을 알 수 없는 영어 한 줄이고, 그 파일이 왜 안 열리는지도 알 수 없다.
둘 다 매크로를 통째로 못 열게 만들 일도 아니다 - 그 칸만 비우고 열되 말을 해야 한다.
"""
import copy
import json
import os
import tempfile

from macro_core import MacroEngine

_기본 = {
    "schema_version": 1,
    "actions": {"A0": {"id": "A0", "name": "클릭", "type": "single", "coords": [[10, 20]],
                       "interval": 1.0, "interval_unit": "s", "loop_mode": "once",
                       "loop_count": 1}},
    "action_order": ["A0"],
    "cycles": [{"name": "사이클1", "actions": [{"action_id": "A0", "interval": 1.0,
                                            "interval_unit": "s", "loop_mode": "count",
                                            "loop_count": 1}]}],
    "conditions": [],
    "variables": {}, "variable_initial": {},
    "global_sequence": [{"type": "cycle", "cycle_index": 0}],
    "current_cycle_idx": 0,
}


def _읽는다(고치기):
    d = copy.deepcopy(_기본)
    고치기(d)
    바탕 = tempfile.mkdtemp(prefix="ornel_t_")
    길 = os.path.join(바탕, "m.json")
    with open(길, "w", encoding="utf-8") as f:
        json.dump(d, f, ensure_ascii=False, default=str)
    e = MacroEngine()
    말 = []
    e.update_status = lambda m: 말.append(str(m))
    터짐 = None
    try:
        e.load_from_file(길)
    except Exception as exc:
        터짐 = "%s: %s" % (type(exc).__name__, exc)
    return e, 말, 터짐


def test_좌표가_목록이_아니어도_파일은_열린다():
    e, 말, 터짐 = _읽는다(lambda d: d["actions"]["A0"].__setitem__("coords", 5))
    assert 터짐 is None, "파일이 통째로 안 열립니다: %s" % 터짐
    assert len(e.cycles) == 1 and len(e.actions) == 1, (e.cycles, e.actions)
    안내 = [m for m in 말 if "좌표를 읽을 수 없어" in m]
    assert 안내, "조용히 넘어갔습니다: %s" % 말
    assert "클릭" in 안내[0], "어느 액션인지 안 알려줍니다: %s" % 안내[0]
    assert "iterable" not in 안내[0], "파이썬 원문이 샙니다: %s" % 안내[0]
    assert e.actions["A0"]["coords"] == [], e.actions["A0"]["coords"]


def test_형식_번호가_숫자가_아니어도_파일은_열린다():
    e, 말, 터짐 = _읽는다(lambda d: d.__setitem__("schema_version", "새것"))
    assert 터짐 is None, "파일이 통째로 안 열립니다: %s" % 터짐
    안내 = [m for m in 말 if "형식 번호" in m]
    assert 안내, 말
    assert "not supported between" not in 안내[0], "파이썬 원문이 샙니다: %s" % 안내[0]
    assert e.loaded_schema_version == 0, e.loaded_schema_version


def test_멀쩡한_파일은_아무_말도_안_한다():
    e, 말, 터짐 = _읽는다(lambda d: None)
    assert 터짐 is None, 터짐
    assert not [m for m in 말 if "⚠️" in m], 말
    assert e.actions["A0"]["coords"] == [(10, 20)], e.actions["A0"]["coords"]


def test_미래_형식_번호는_여전히_경고한다():
    """새 버전에서 저장한 파일을 옛 앱으로 열면 모르는 설정이 조용히 사라진다."""
    e, 말, 터짐 = _읽는다(lambda d: d.__setitem__("schema_version", 9999))
    assert 터짐 is None, 터짐
    assert [m for m in 말 if "더 새로운 버전" in m], 말


def test_읽을_수_없는_구조는_한국어로_거절한다():
    """전부 거절해야 하는 것들이다 - 다만 이유가 사람 말이어야 한다."""
    경우 = [
        ("actions가 목록", lambda d: d.__setitem__("actions", [1, 2])),
        ("cycles가 사전", lambda d: d.__setitem__("cycles", {"0": {}})),
        ("conditions가 None", lambda d: d.__setitem__("conditions", None)),
        ("variables가 목록", lambda d: d.__setitem__("variables", ["v"])),
        ("cycles 칸이 없음", lambda d: d.pop("cycles")),
    ]
    for 이름, 고치기 in 경우:
        _e, _말, 터짐 = _읽는다(고치기)
        assert 터짐, "%s: 거절해야 하는데 그냥 읽었습니다" % 이름
        assert 터짐.startswith("ValueError"), "%s: %s" % (이름, 터짐)
        뜻 = 터짐.split(":", 1)[1]
        assert any(글 in 뜻 for 글 in ("매크로 파일", "항목", "형식")), (
            "%s: 사람이 읽을 수 없는 오류입니다: %s" % (이름, 터짐))


def test_아예_JSON이_아니면_읽기에서_막힌다():
    바탕 = tempfile.mkdtemp(prefix="ornel_t_")
    for 이름, 내용 in (("빈 파일", ""), ("잘린 것", '{"actions": {"A0": {"id"'),
                    ("JSON 아님", "{이건 JSON이 아니다")):
        길 = os.path.join(바탕, "x.json")
        with open(길, "w", encoding="utf-8") as f:
            f.write(내용)
        e = MacroEngine()
        e.update_status = lambda m: None
        try:
            e.load_from_file(길)
            raise AssertionError("%s: 그냥 읽었습니다" % 이름)
        except AssertionError:
            raise
        except Exception:
            pass      # 읽기에서 막히는 것이 맞다
