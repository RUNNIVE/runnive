# SPDX-FileCopyrightText: 2026 ORNel
# SPDX-License-Identifier: GPL-3.0-only
"""사이클을 부분 수정할 때 **적지 않은 창 바인딩이 사라지지 않는가**.

부분 수정(patch_script)의 약속은 "적지 않은 것은 절대 건드리지 않고, 무엇도 지우지
않는다"인데, 사이클 머리에 `window=`를 다시 안 적으면 창 바인딩이 지워졌다.

결과가 특히 나빴다. 바인딩이 사라져도 그 사이클 액션들은 `relative` 표시를 그대로 갖고
있어서, 실행하면 "창 기준 좌표인데 바인딩된 창이 없습니다"로 **매크로가 멈춘다**.
AI에게 스텝 하나를 고쳐 달라고 했을 뿐인 사용자는 왜 멈추는지 알 길이 없다.

(전체 읽기 parse_script는 글에서 통째로 다시 만드는 것이라 안 적은 것이 없어지는 게 맞다.
여기서 고치는 것은 부분 수정뿐이다.)
"""
import copy

import script_format


SRC = '''
cycle "로그인" window="메모장" :
    click "버튼" at (50, 60) relative

cycle "정리" :
    click "닫기" at (10, 20)

sequence:
    run cycle "로그인"
'''


def _base():
    return script_format.parse_script(SRC, assets_dir=None)


def _바인딩(state, 이름):
    for cyc in state["cycles"]:
        if cyc.get("name") == 이름:
            return cyc.get("window_binding")
    raise AssertionError(f"사이클 '{이름}'이 없습니다")


def test_처음_상태에는_바인딩이_있다():
    """이 시험의 전제."""
    wb = _바인딩(_base(), "로그인")
    assert wb and wb.get("enabled") is True and wb.get("title_pattern") == "메모장"


def test_window를_안_적어도_바인딩이_남는다():
    base = _base()
    after = script_format.patch_script(
        'cycle "로그인" :\n    click "버튼" at (50, 60) relative',
        copy.deepcopy(base), assets_dir=None)
    assert _바인딩(after, "로그인") == _바인딩(base, "로그인")


def test_창_기준_좌표와_바인딩이_함께_남는다():
    """둘 중 하나만 남으면 실행할 때 매크로가 멈춘다."""
    after = script_format.patch_script(
        'cycle "로그인" :\n    click "버튼" at (50, 60) relative',
        copy.deepcopy(_base()), assets_dir=None)
    assert _바인딩(after, "로그인")
    상대액션 = [a for a in after["actions"].values()
              if a.get("coord_space") == "relative"]
    assert 상대액션, "창 기준 좌표 표시가 사라졌습니다"


def test_window를_다시_적으면_그_값으로_바뀐다():
    after = script_format.patch_script(
        'cycle "로그인" window="계산기" :\n    click "버튼" at (50, 60) relative',
        copy.deepcopy(_base()), assets_dir=None)
    assert _바인딩(after, "로그인").get("title_pattern") == "계산기"


def test_바인딩이_없던_사이클에는_생기지_않는다():
    """없던 것을 만들어 내면 그 사이클의 좌표 해석이 통째로 바뀐다."""
    after = script_format.patch_script(
        'cycle "정리" :\n    click "닫기" at (10, 20)',
        copy.deepcopy(_base()), assets_dir=None)
    assert not _바인딩(after, "정리")


def test_새로_만드는_사이클은_안_적으면_바인딩이_없다():
    after = script_format.patch_script(
        'cycle "새사이클" :\n    click "닫기" at (10, 20)',
        copy.deepcopy(_base()), assets_dir=None)
    assert not _바인딩(after, "새사이클")


def test_전체_읽기는_적은_대로_다시_만든다():
    """부분 수정과 달리 전체 읽기는 글이 전부다 - 안 적으면 없는 것이 맞다."""
    data = script_format.parse_script(
        'cycle "로그인" :\n    click "버튼" at (50, 60)\n', assets_dir=None)
    assert not _바인딩(data, "로그인")
