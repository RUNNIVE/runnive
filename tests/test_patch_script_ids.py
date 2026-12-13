# SPDX-FileCopyrightText: 2026 ORNel
# SPDX-License-Identifier: GPL-3.0-only
"""부분 수정이 **아무것도 지우지 않는가**.

`patch_script`의 약속은 한 줄이다: "적지 않은 것은 절대 건드리지 않고, 무엇도 지우지
않는다." AI 에이전트가 액션 하나를 더하려고 보낸 조각 때문에 매크로가 줄어들면,
사용자는 자기가 시키지 않은 손실을 입는다.

실제로 그랬다. 부분 수정은 기존 매크로를 그대로 얹고 시작하는데 새 액션 번호는 1번부터
다시 셌다. 그래서 `action key "새키" key=esc` 한 줄이 **첫 번째 액션을 덮어썼고**, 그
액션을 가리키던 사이클 스텝은 갑자기 엉뚱한 일을 했다 - 지운 적도, 고친 적도 없는데.
"""
import copy

import script_format


BASE_SRC = '''
variable "횟수" value=3 initial=3

condition "완료화면" variable 횟수 >= 5

cycle "로그인" repeat 2:
    click "로그인버튼" at (100, 200)
    key "엔터" key=enter

cycle "정리" :
    close_window "창닫기" target=match title="메모장"

sequence:
    run cycle "로그인"
    run cycle "정리"
'''


def _base():
    return script_format.parse_script(BASE_SRC, assets_dir=None)


def _이름들(state):
    return sorted(a.get("name") for a in (state.get("actions") or {}).values())


def _스텝이_가리키는것(state):
    actions = state.get("actions") or {}
    return [[actions.get(s.get("action_id"), {}).get("name", "<없음>")
             for s in (c.get("actions") or []) if s.get("action_id")]
            for c in (state.get("cycles") or [])]


def test_액션을_더해도_있던_액션이_안_사라진다():
    base = _base()
    전_이름, 전_스텝 = _이름들(base), _스텝이_가리키는것(base)

    after = script_format.patch_script(
        'action key "새키" key=esc', copy.deepcopy(base), assets_dir=None)

    for name in 전_이름:
        assert name in _이름들(after), f"'{name}'이(가) 사라졌습니다: {_이름들(after)}"
    assert "새키" in _이름들(after)


def test_액션을_더해도_사이클_스텝이_딴_것을_가리키지_않는다():
    """번호가 겹치면 스텝은 그대로인데 그 번호가 가리키는 액션이 바뀐다 - 매크로가
    조용히 다른 일을 하게 되는 가장 나쁜 모양이다."""
    base = _base()
    전 = _스텝이_가리키는것(base)
    after = script_format.patch_script(
        'action key "새키" key=esc', copy.deepcopy(base), assets_dir=None)
    assert _스텝이_가리키는것(after) == 전, f"{전} -> {_스텝이_가리키는것(after)}"


def test_여러_번_겹쳐_더해도_안_사라진다():
    base = _base()
    전_이름 = _이름들(base)
    state = copy.deepcopy(base)
    for i in range(1, 8):
        state = script_format.patch_script(
            f'action key "추가{i}" key=esc', state, assets_dir=None)

    for name in 전_이름:
        assert name in _이름들(state), f"'{name}'이(가) 사라졌습니다"
    assert len(state["actions"]) == len(base["actions"]) + 7

    순서 = state.get("action_order") or []
    assert len(순서) == len(set(순서)), f"action_order에 같은 것이 두 번: {순서}"
    assert sorted(순서) == sorted(state["actions"]), "순서 목록과 액션 목록이 어긋납니다"


def test_저장했다_연_뒤에_더해도_안_사라진다():
    """저장 파일은 preserve=로 액션 번호를 되살린다. 그 번호와도 안 부딪혀야 한다."""
    base = _base()
    다시연것 = script_format.parse_script(
        script_format.generate_script(base, assets_dir=None), assets_dir=None)
    전_이름 = _이름들(다시연것)

    after = script_format.patch_script(
        'action key "왕복뒤추가" key=f1', copy.deepcopy(다시연것), assets_dir=None)
    for name in 전_이름:
        assert name in _이름들(after), f"'{name}'이(가) 사라졌습니다"


def test_같은_이름으로_보내면_그_액션만_바뀐다():
    """이름이 곧 식별자다. 덮어쓰는 것은 의도된 동작이므로 막지 않는다."""
    base = _base()
    after = script_format.patch_script(
        'action click "로그인버튼" at (300, 400)', copy.deepcopy(base), assets_dir=None)

    assert _이름들(after) == _이름들(base), "액션이 늘거나 줄었습니다"
    assert _스텝이_가리키는것(after) == _스텝이_가리키는것(base)
    바뀐것 = [a for a in after["actions"].values() if a.get("name") == "로그인버튼"][0]
    assert [list(c) for c in 바뀐것["coords"]] == [[300, 400]]
