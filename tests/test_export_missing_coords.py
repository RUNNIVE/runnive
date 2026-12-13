# SPDX-FileCopyrightText: 2026 ORNel
# SPDX-License-Identifier: GPL-3.0-only
"""좌표가 모자란 액션이 하나 있어도 **매크로를 저장할 수 있는가**.

엔진은 모자란 좌표를 만나면 그 액션을 건너뛴다(드래그는 `len(coords) < 2`면 break).
내보내는 쪽에는 그 선이 없어서 `coords[0]`을 그냥 집었고, 좌표를 비운 클릭이나 점이
하나뿐인 드래그가 액션 목록에 **하나라도** 있으면 .ams 저장이 통째로 터졌다(IndexError).

사용자에게는 "저장이 안 되는데 이유를 모르겠다"만 남는다. 좌표를 비우는 것은 화면에서
흔한 일은 아니지만 /api/action/edit가 받아주고, 블록 모드와 AI도 그렇게 만들 수 있다.

문장으로 못 적으면 raw_action(base64 JSON)으로 적는다 - 읽기는 덜 좋아도 값은 하나도
안 잃고, 무엇보다 **저장이 된다**.
"""
import script_format


def _state(action):
    return {
        "schema_version": 0,
        "actions": {"a1": dict(action, id="a1")},
        "action_order": ["a1"],
        "cycles": [], "conditions": [],
        "variables": {}, "variable_initial": {},
        "global_sequence": [], "global_cycles": [],
    }


def _roundtrip(action):
    text = script_format.generate_script(_state(action), assets_dir=None)
    back = script_format.parse_script(text, assets_dir=None)
    살아남음 = [a for a in back["actions"].values() if a.get("name") == action["name"]]
    assert 살아남음, f"왕복 후 액션이 사라졌습니다: {action['name']}"
    return 살아남음[0]


def _좌표(action):
    return [list(c) for c in (action.get("coords") or [])]


# (액션 종류, 문장으로 적으려면 필요한 좌표 수)
좌표가_필요한_액션 = [
    ("single", 1), ("right", 1), ("middle", 1),
    ("scroll_up", 1), ("scroll_down", 1), ("multi", 1), ("drag", 2),
]


def _만든다(atype, coords):
    action = {"type": atype, "name": f"{atype}_{len(coords)}", "coords": coords}
    if atype == "multi":
        action["buttons"] = ["left"] * max(1, len(coords))
    if atype == "drag":
        action["drag_duration"] = 0.5
    return action


def test_좌표가_모자라도_저장이_안_터진다():
    for atype, 필요 in 좌표가_필요한_액션:
        for 개수 in range(필요):          # 필요한 것보다 적은 모든 경우
            coords = [[10, 20]] * 개수
            action = _만든다(atype, coords)
            # 터지면 여기서 예외가 그대로 올라온다 - 그게 이 시험이 막으려는 것이다.
            text = script_format.generate_script(_state(action), assets_dir=None)
            assert text, f"{atype}({개수}개): 내보낸 것이 비었습니다"


def test_좌표가_모자란_액션도_다시_열리고_값이_그대로다():
    for atype, 필요 in 좌표가_필요한_액션:
        for 개수 in range(필요):
            coords = [[10, 20]] * 개수
            action = _만든다(atype, coords)
            돌아온것 = _roundtrip(action)
            assert 돌아온것.get("type") == atype, f"{atype}({개수}개): 종류가 바뀌었습니다"
            assert _좌표(돌아온것) == coords, (
                f"{atype}({개수}개): 좌표가 {_좌표(돌아온것)}로 바뀌었습니다")


def test_좌표가_넉넉하면_읽기_좋은_문장으로_적는다():
    """못 적을 때만 raw_action으로 물러나야 한다. 늘 그러면 .ams가 읽을 수 없게 된다."""
    text = script_format.generate_script(
        _state(_만든다("single", [[100, 200]])), assets_dir=None)
    assert "click " in text and "raw_action" not in text, text

    text = script_format.generate_script(
        _state(_만든다("drag", [[1, 2], [3, 4]])), assets_dir=None)
    assert "drag " in text and "raw_action" not in text, text


def test_좌표가_모자라면_raw_action으로_적는다():
    text = script_format.generate_script(_state(_만든다("drag", [[1, 2]])), assets_dir=None)
    assert "raw_action" in text, text
