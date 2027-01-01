# SPDX-FileCopyrightText: 2026 ORNel
# SPDX-License-Identifier: GPL-3.0-only
"""스크립트 모드를 한 번 다녀와도 고급 모드에서 기억해 둔 값이 그대로 남는가.

"1회 실행" 사이클의 헤더에는 반복 횟수가 적히지 않는다. 예전에는 가져올 때 그 횟수를 1로 덮어써서,
고급 모드에서 "횟수 지정 3번"으로 두었다가 "1회"로 바꿔 둔 사이클이 스크립트 모드를 다녀오면 3을 잃었다.
"""
import copy
import tempfile

import script_format


def _state(cycle):
    return {
        "actions": {"a1": {"id": "a1", "type": "single", "name": "클릭", "coords": [[1, 2]]}},
        "action_order": ["a1"],
        "cycles": [dict(cycle, actions=[{"action_id": "a1", "interval": 1.0, "interval_unit": "s"}])],
        "conditions": [], "variables": {}, "variable_initial": {},
        "global_sequence": [{"type": "cycle", "cycle_index": 0}],
    }


def _roundtrip(state):
    assets = tempfile.mkdtemp(prefix="ornel_rt_hidden_")
    text = script_format.generate_script(copy.deepcopy(state), assets_dir=assets)
    return script_format.parse_script(text, assets_dir=assets)


def test_1회_사이클이_기억한_횟수와_시간은_그대로():
    back = _roundtrip(_state({"name": "사이클", "loop_mode": "once", "loop_count": 3,
                              "loop_duration": 1.0, "loop_duration_unit": "초"}))
    cyc = back["cycles"][0]
    assert cyc["loop_mode"] == "once"
    assert cyc["loop_count"] == 3
    assert cyc["loop_duration"] == 1.0


def test_횟수_지정_사이클은_스크립트에_적힌_횟수를_쓴다():
    back = _roundtrip(_state({"name": "사이클", "loop_mode": "count", "loop_count": 5}))
    assert back["cycles"][0]["loop_mode"] == "count"
    assert back["cycles"][0]["loop_count"] == 5


def test_스크립트에서_횟수를_고치면_그_값이_적용된다():
    state = _state({"name": "사이클", "loop_mode": "once", "loop_count": 3})
    assets = tempfile.mkdtemp(prefix="ornel_rt_hidden_")
    text = script_format.generate_script(copy.deepcopy(state), assets_dir=assets)
    # v2: "1회" 사이클이 기억해 둔 횟수 3은 실행과 무관하므로 맨 아래 meta 줄에 있다.
    assert 'meta cycle "사이클" {"loop_count":3}' in text, text
    edited = text.replace('cycle "사이클"', 'cycle "사이클" repeat 7', 1)
    assert edited != text, text
    # 본문을 고쳐 횟수가 실행에 쓰이게 됐는데 meta가 옛 값을 들고 있으면, 조용히 고르지 않고 멈춰 알린다.
    try:
        script_format.parse_script(edited, assets_dir=assets)
        assert False, "실행에 사용되게 된 meta 칸이 알림 없이 받아들여졌습니다"
    except script_format.ScriptParseError as exc:
        assert "loop_count" in exc.raw_message and "삭제하면" in exc.raw_message
    edited = edited.replace('meta cycle "사이클" {"loop_count":3}\n', "")
    back = script_format.parse_script(edited, assets_dir=assets)
    assert back["cycles"][0]["loop_mode"] == "count"
    assert back["cycles"][0]["loop_count"] == 7
    # 옛 v1 글에서는 preserve=가 있어도 본문의 repeat이 이긴다(지금까지와 같다)
    v1 = script_format.generate_script(copy.deepcopy(state), assets_dir=assets, version=1)
    back = script_format.parse_script(v1.replace('cycle "사이클"', 'cycle "사이클" repeat 7', 1),
                                      assets_dir=assets)
    assert back["cycles"][0]["loop_count"] == 7
