# SPDX-FileCopyrightText: 2026 ORNel
# SPDX-License-Identifier: GPL-3.0-only
"""스크립트 검사가 **변수를 어디서 읽는지** 제대로 세는가.

`${변수}`를 실제로 펼치는 칸인데 검사가 모르면, 멀쩡히 쓰고 있는 변수에 "아무 데서도
쓰지 않습니다"라는 거짓 경고가 붙는다. 사용자는 멀쩡한 매크로를 고치려 들고, AI는
그 경고를 보고 변수를 지워 **진짜로 망가뜨린다**.

반대 방향도 함께 지킨다: 매크로가 실행 중에 스스로 채우는 변수(화면에서 읽어 담기,
텍스트 가공 결과, 목록마다 반복의 항목)를 "아무도 안 채운다"고 알리면 안 된다 - 읽어서
다음 액션이 꺼내 쓰는 것이 자리표시자의 본래 쓰임이다.
"""
import script_format


def _state(action):
    return {
        "variables": {"사용하는변수": ""},
        "variable_initial": {"사용하는변수": ""},
        "actions": {"a1": dict(action, name="액션")},
        "cycles": [{"name": "사이클", "actions": [{"action_id": "a1"}]}],
        "conditions": [],
        "global_sequence": [],
    }


def _안쓴다고_하는가(state):
    return [w for w in script_format._check_variable_use(state)
            if "사용하는변수" in w and "아무 데서도" in w]


# 엔진이 ${변수}를 펼치는 칸들. macro_core에서 _expand_placeholders를 부르는 자리와
# 짝이 맞아야 한다 - 한쪽만 늘어나면 그 칸에 쓴 변수가 거짓 경고를 받는다.
펼치는_칸 = [
    ("paste", "text"), ("paste", "path"),
    ("launch", "path"), ("launch", "args"),
    ("close_window", "title_pattern"), ("close_window", "process_name"),
    ("capture_value", "value"),
    ("text_edit", "source_text"), ("text_edit", "find"),
    ("text_edit", "replace_with"), ("text_edit", "pattern"),
    ("file_op", "path"), ("file_op", "dest"), ("file_op", "content"),
    ("file_op", "name_pattern"),
    ("run_command", "command"), ("run_command", "working_dir"),
    ("browser", "selector"), ("browser", "url"), ("browser", "value"),
    ("browser", "script"), ("browser", "url_filter"),
    ("window_ctl", "title_pattern"), ("window_ctl", "process_name"),
    ("process_ctl", "process_name"),
    ("screenshot", "path"), ("notify", "message"),
]


def test_변수를_쓰는_칸마다_읽는_것으로_센다():
    for atype, field in 펼치는_칸:
        state = _state({"type": atype, field: "값은 ${사용하는변수}"})
        assert not _안쓴다고_하는가(state), (
            f"{atype}.{field}에 사용한 변수를 '아무 데서도 사용하지 않은다'고 합니다")


def test_찾아_클릭과_글자_조건의_찾을_글자도_센다():
    """찾을 대상이 실행할 때마다 달라지는 것이 이 기능의 본래 쓰임이다."""
    액션 = _state({"type": "find_click", "texts": ["${사용하는변수}"], "target_type": "text"})
    assert not _안쓴다고_하는가(액션)

    조건 = {"variables": {"사용하는변수": ""}, "variable_initial": {"사용하는변수": ""},
           "actions": {}, "cycles": [], "global_sequence": [],
           "conditions": [{"cond_type": "text", "name": "조건",
                           "texts": ["${사용하는변수}"]}]}
    assert not _안쓴다고_하는가(조건)


def test_변수_조건의_견줄_값도_센다():
    """"이번에 읽은 값이 아까 읽은 값과 같은가"를 조건 하나로 물을 수 있어야 한다."""
    state = {"variables": {"사용하는변수": ""}, "variable_initial": {"사용하는변수": ""},
             "actions": {}, "cycles": [], "global_sequence": [],
             "conditions": [{"cond_type": "variable", "var_name": "다른변수",
                             "operator": "==", "var_value": "${사용하는변수}"}]}
    assert not _안쓴다고_하는가(state)


def test_매크로가_채우는_변수를_안_채운다고_하지_않는다():
    """화면에서 읽어 담고 그 값을 붙여넣는 것이 자리표시자의 본래 쓰임이다."""
    state = {
        "variables": {}, "variable_initial": {},
        "actions": {
            "a1": {"type": "capture_value", "name": "저장",
                   "source": "screen_text", "var_name": "주문번호"},
            "a2": {"type": "paste", "name": "붙이기", "text": "주문 ${주문번호}"},
        },
        "cycles": [{"name": "사이클", "actions": [{"action_id": "a1"},
                                               {"action_id": "a2"}]}],
        "conditions": [], "global_sequence": [],
    }
    경고 = script_format._check_variable_use(state)
    assert not [w for w in 경고 if "주문번호" in w], 경고


# ── 경고가 사라지기만 하면 안 된다 ───────────────────────────────────────
def test_정말_안_만든_변수는_여전히_알려준다():
    state = {"variables": {}, "variable_initial": {},
             "actions": {"a1": {"type": "paste", "name": "p", "text": "${안만든변수}"}},
             "cycles": [{"name": "c", "actions": [{"action_id": "a1"}]}],
             "conditions": [], "global_sequence": []}
    경고 = script_format._check_variable_use(state)
    assert [w for w in 경고 if "안만든변수" in w and "읽기만" in w], 경고


def test_정말_아무_데서도_안_쓰는_변수는_여전히_알려준다():
    state = {"variables": {"안쓰는변수": 0}, "variable_initial": {"안쓰는변수": 0},
             "actions": {"a1": {"type": "single", "name": "클릭"}},
             "cycles": [{"name": "c", "actions": [{"action_id": "a1"}]}],
             "conditions": [], "global_sequence": []}
    경고 = script_format._check_variable_use(state)
    assert [w for w in 경고 if "안쓰는변수" in w and "아무 데서도" in w], 경고


def test_안_펼치는_칸은_읽는_것으로_세지_않는다():
    """구분자는 엔진이 안 펼친다(macro_core._split_separator). 세면 거짓으로 '쓰고 있다'가
    되어, 정작 아무 데서도 안 쓰는 변수를 놓친다."""
    state = _state({"type": "text_edit", "op": "split", "separator": "${사용하는변수}"})
    assert _안쓴다고_하는가(state)
