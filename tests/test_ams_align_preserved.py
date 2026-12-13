# SPDX-FileCopyrightText: 2026 ORNel
# SPDX-License-Identifier: GPL-3.0-only
"""창 정렬을 **잠시 꺼두면** .ams 왕복에서 자리·크기가 사라지던 문제.

읽는 줄의 `align=`은 정렬을 켰을 때만 적힌다. 그래서 정렬을 꺼두면 헤더에는 숫자가
없고, 다시 읽을 때 기본값(0,0,1280x720)이 들어간다 - **preserve= 에는 정확한 값이
실려 있는데도** 헤더 해석이 그것을 통째로 덮어썼다.

그냥 숫자 몇 개가 아니다. 창 정렬의 존재 이유가 "좌표를 잡았을 때와 같은 크기로 창을
고정하는 것"이라, 다시 켤 때 크기가 달라지면 **그 사이클의 상대 좌표가 전부 어긋난다.**

"잠시 꺼두고 저장"은 흔한 일이다 - 다른 크기로 작업하려고, 또는 정렬이 방해될 때.
JSON 저장은 이 값을 지키고 있었다. .ams만 잃었다.

같은 자리의 loop_* 처리는 이미 "헤더가 실제로 말한 것만 덮어쓴다"로 되어 있었다 -
형제는 지키는데 이 한 줄만 안 지킨 경우다.
"""
import os
import tempfile

import script_format
from macro_core import MacroEngine


def _왕복(align_enabled, x=100, y=50, w=800, h=600, **덧):
    e = MacroEngine()
    e.actions = {"A0": {"id": "A0", "name": "액션", "type": "single", "coords": [(5, 5)]}}
    e.action_order = ["A0"]
    wb = {"enabled": True, "title_pattern": "메모장", "align_enabled": align_enabled,
          "align_x": x, "align_y": y, "align_width": w, "align_height": h}
    wb.update(덧)
    e.cycles = [{"name": "사이클", "actions": [e._make_cycle_step("A0")],
                 "window_binding": wb}]
    e.conditions = []
    e.variables = {}
    e.variable_initial = {}
    e.global_sequence = [{"type": "cycle", "cycle_index": 0}]
    자산 = tempfile.mkdtemp(prefix="ornel_t_")
    글 = script_format.generate_script(e.macro_data_dict(), assets_dir=자산)
    다시 = script_format.parse_script(글, assets_dir=자산)
    return 글, (다시["cycles"][0].get("window_binding") or {})


def test_정렬을_꺼둬도_자리와_크기가_남는다():
    _글, 뒤 = _왕복(False, x=100, y=50, w=800, h=600)
    assert (뒤.get("align_x"), 뒤.get("align_y"),
            뒤.get("align_width"), 뒤.get("align_height")) == (100, 50, 800, 600), 뒤
    assert 뒤.get("align_enabled") is False, "꺼둔 것을 켜버렸습니다: %s" % 뒤


def test_정렬을_켰을_때는_예전처럼_그대로():
    _글, 뒤 = _왕복(True, x=-10, y=-20, w=1920, h=1080)
    assert (뒤.get("align_x"), 뒤.get("align_y"),
            뒤.get("align_width"), 뒤.get("align_height")) == (-10, -20, 1920, 1080), 뒤
    assert 뒤.get("align_enabled") is True, 뒤


def test_읽는_줄에는_꺼진_정렬이_안_적힌다():
    """사람이 읽는 부분은 그대로여야 한다 - 안 쓰는 설정이 줄을 어지럽히면 안 된다."""
    글, _뒤 = _왕복(False)
    사이클줄 = [l for l in 글.splitlines() if l.startswith("cycle")]
    assert 사이클줄, 글
    assert "align=" not in 사이클줄[0], (
        "정렬을 껐는데 읽는 줄에 적혔습니다: %s" % 사이클줄[0])


def test_창_제목과_프로세스는_헤더가_이긴다():
    """preserve를 살리느라 헤더의 실제 값을 무시하면 반대 방향의 고장이 된다."""
    _글, 뒤 = _왕복(False, process_name="notepad.exe")
    assert 뒤.get("title_pattern") == "메모장", 뒤
    assert 뒤.get("process_name") == "notepad.exe", 뒤


def test_preserve가_없는_손글씨_스크립트도_읽힌다():
    """사람이나 AI가 직접 적은 .ams에는 preserve=가 없다 - 그때도 막히면 안 된다."""
    글 = 'cycle "손글씨" window="메모장":\n    click "한번" at (10, 20)\n'
    다시 = script_format.parse_script(글)
    wb = 다시["cycles"][0].get("window_binding") or {}
    assert wb.get("enabled") is True and wb.get("title_pattern") == "메모장", wb
    assert wb.get("align_enabled") is False, wb


def test_손글씨에_align이_있으면_그것을_쓴다():
    글 = 'cycle "손글씨" window="메모장" align=1,2,300,400:\n    click "한번" at (10, 20)\n'
    wb = script_format.parse_script(글)["cycles"][0].get("window_binding") or {}
    assert (wb.get("align_enabled"), wb.get("align_x"), wb.get("align_width")) == (True, 1, 300), wb
