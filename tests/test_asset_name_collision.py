# SPDX-FileCopyrightText: 2026 ORNel
# SPDX-License-Identifier: GPL-3.0-only
"""이미지 파일 이름이 겹쳐 **다른 조건의 그림을 쓰게** 되지 않는가.

이미지 파일 이름은 조건·액션의 **이름**에서 만든다. 그런데 조건 이름과 액션 이름은 서로
다른 목록이라 같은 이름을 쓸 수 있다 - "확인" 버튼을 찾는 조건과 "확인"을 찾아 클릭하는
액션은 **가장 자연스러운 이름 조합이다.**

둘 다 `확인.png`를 쓰면 뒤에 쓴 것이 앞의 것을 덮고, 스크립트의 두 줄이 같은 파일을
가리킨다. 그러면 화면 인식 클릭이 조건의 그림을 찾는다 - 오류도 경고도 없이 엉뚱한 곳을
누르거나 영영 못 찾는다.
"""
import base64
import io
import os
import tempfile

import script_format


def _png(color):
    from PIL import Image
    buf = io.BytesIO()
    Image.new("RGB", (1, 1), color).save(buf, format="PNG")
    return base64.b64encode(buf.getvalue()).decode()


def _색(path):
    from PIL import Image
    with open(path, "rb") as f:
        return Image.open(io.BytesIO(f.read())).getpixel((0, 0))


빨강, 파랑 = _png((255, 0, 0)), _png((0, 0, 255))


def _state(조건이름, 액션이름):
    return {
        "schema_version": 0,
        "actions": {"a1": {"id": "a1", "name": 액션이름, "type": "find_click",
                           "target_type": "image", "images": [파랑], "coords": []}},
        "action_order": ["a1"],
        "cycles": [{"name": "c", "actions": [{"action_id": "a1"}]}],
        "conditions": [{"cond_type": "image", "name": 조건이름,
                        "images": [빨강], "threshold": 0.8}],
        "variables": {}, "variable_initial": {},
        "global_sequence": [{"type": "cycle", "cycle_index": 0}],
        "global_cycles": [],
    }


def _내보내기(state, folder=None):
    folder = folder or tempfile.mkdtemp(prefix="ornel_asset_test_")
    return script_format.generate_script(state, assets_dir=folder), folder


def _참조된파일(text):
    이름들 = []
    for line in text.splitlines():
        for part in line.split('"'):
            if part.lower().endswith(".png"):
                이름들.append(part)
    return 이름들


겹치는_이름 = [
    ("똑같은 이름", "확인", "확인"),
    ("못 사용하는 텍스트를 바꾸다 같아짐", "로그인/버튼", "로그인_버튼"),
    ("뒤 공백만 다름", "확인", "확인 "),
]


def test_이름이_겹쳐도_서로_다른_파일을_가리킨다():
    for 설명, 조건이름, 액션이름 in 겹치는_이름:
        text, folder = _내보내기(_state(조건이름, 액션이름))
        # 화면 인식 클릭은 액션 선언과 사이클 스텝에서 **두 번** 적히므로 참조는 셋이다.
        # 중요한 것은 조건과 액션이 **서로 다른 파일**을 가리키는가다.
        줄 = text.splitlines()
        조건참조 = _참조된파일(chr(10).join(
            l for l in 줄 if l.startswith("condition")))
        액션참조 = _참조된파일(chr(10).join(
            l for l in 줄 if "find_click" in l))
        assert 조건참조 and 액션참조, f"{설명}: 참조를 찾지 못했습니다"
        assert not (set(조건참조) & set(액션참조)), (
            f"{설명}: 조건과 액션이 같은 파일을 가리킵니다 — "
            f"조건={조건참조} 액션={액션참조}")
        assert len(os.listdir(folder)) == 2, f"{설명}: {os.listdir(folder)}"


def test_각자의_그림이_그대로_남는다():
    """덮어쓰면 한쪽 그림이 아예 사라진다 - 그게 이 시험이 막는 것이다."""
    text, folder = _내보내기(_state("확인", "확인"))
    색들 = {_색(os.path.join(folder, fn)) for fn in os.listdir(folder)}
    assert 색들 == {(255, 0, 0), (0, 0, 255)}, 색들


def test_다시_내보내도_이름이_안_흔들린다():
    """내용이 같으면 같은 이름을 그대로 써야 한다 - 안 그러면 파일이 계속 늘고
    스크립트도 매번 달라져 무엇이 바뀐 건지 알 수 없다."""
    state = _state("확인", "확인")
    첫번째, folder = _내보내기(state)
    두번째, _ = _내보내기(state, folder)
    assert 첫번째 == 두번째
    assert len(os.listdir(folder)) == 2, os.listdir(folder)


def test_내보낸_것을_다시_읽으면_양쪽_다_그림이_있다():
    text, folder = _내보내기(_state("확인", "확인"))
    back = script_format.parse_script(text, assets_dir=folder)
    assert len(back["conditions"][0].get("images") or []) == 1
    찾아클릭 = [a for a in back["actions"].values() if a.get("type") == "find_click"][0]
    assert len(찾아클릭.get("images") or []) == 1


def test_이름이_안_겹치면_꾸밈없는_이름을_쓴다():
    """늘 덧붙이면 자산 폴더를 사람이 알아볼 수 없게 된다."""
    _text, folder = _내보내기(_state("조건그림", "액션그림"))
    assert sorted(os.listdir(folder)) == sorted(["조건그림.png", "액션그림.png"]), (
        os.listdir(folder))
