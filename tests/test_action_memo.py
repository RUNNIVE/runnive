# SPDX-FileCopyrightText: 2026 ORNel
# SPDX-License-Identifier: GPL-3.0-only
"""📝 액션 메모: 사람이 "왜 이게 여기 있는지" 남기는 자리.

실행에는 아무 영향이 없어야 하고, 저장(.json)과 스크립트(.ams) 양쪽에서 살아남아야 한다.
사이클 100개짜리 매크로를 몇 달 뒤에 다시 열면 이름만으로는 아무것도 기억나지 않는다.
"""
import os
import sys
import tempfile

import script_format


def _state(memo=None):
    action = {"type": "single", "name": "로그인 버튼", "coords": [[100, 200]]}
    if memo is not None:
        action["memo"] = memo
    return {
        "actions": {"a1": action},
        "action_order": ["a1"],
        "cycles": [{"index": 0, "name": "사이클 1",
                    "actions": [{"type": "action", "action_id": "a1"}],
                    "loop_mode": "once", "loop_count": 1}],
        "conditions": [], "variables": {}, "variable_initial": {},
        "global_sequence": [{"type": "cycle", "cycle_index": 0}],
    }


def _only_action(state):
    actions = state.get("actions") or {}
    assert len(actions) == 1, actions
    return list(actions.values())[0]


def test_메모가_스크립트_왕복에서_살아남는다():
    """.ams는 액션 id가 아니라 이름이 식별자라 왕복하면 id가 바뀐다.
    메모 같은 추가 필드가 그때 조용히 사라지면 아무도 모른다."""
    memo = "비밀번호 자동완성이 표시되면 이 버튼이 아래로 밀린다"
    back = script_format.parse_script(script_format.generate_script(_state(memo)))
    assert _only_action(back).get("memo") == memo, _only_action(back)


def test_메모가_없으면_키를_만들지_않는다():
    """빈 메모가 파일에 쌓이면 옛 파일과 모양이 달라지고 diff가 지저분해진다."""
    back = script_format.parse_script(script_format.generate_script(_state()))
    assert "memo" not in _only_action(back), _only_action(back)


def test_메모는_실행에_영향을_주지_않는다():
    """메모 때문에 클릭 위치나 동작이 달라지면 안 된다."""
    import macro_core
    from macro_core import MacroEngine

    class _Recorder:
        def __init__(self): self.calls = []
        def __getattr__(self, name):
            if name.startswith("_"): raise AttributeError(name)
            def record(*a, **k): self.calls.append((name, a, k))
            return record

    def run(action):
        engine = MacroEngine()
        engine.is_running = True
        engine.use_antiban = False
        engine._sleep_with_check = lambda *a, **k: None
        saved = macro_core.pyautogui
        rec = _Recorder()
        macro_core.pyautogui = rec
        try:
            engine._execute_single_action(action)
        finally:
            macro_core.pyautogui = saved
        return rec.calls

    plain = run({"type": "single", "coords": [(300, 400)]})
    with_memo = run({"type": "single", "coords": [(300, 400)], "memo": "아무 말"})
    assert plain == with_memo, (plain, with_memo)


def test_메모를_지우면_파일에서도_사라진다():
    """빈 메모를 보내면 키 자체가 없어져야 한다. 남으면 .ams에 빈 메모가 따라다니고,
    메모를 한 번도 안 쓴 파일과 모양이 달라진다."""
    os.environ.setdefault("ORNEL_DATA_DIR", os.path.join(tempfile.gettempdir(), "ornel_tests"))
    sys.path.insert(0, os.getcwd())
    import backend.server as srv

    assert srv._apply_action_memo({"type": "single"}, "  적어둘 말  ")["memo"] == "적어둘 말"
    assert "memo" not in srv._apply_action_memo({"type": "single", "memo": "옛 메모"}, "")
    assert "memo" not in srv._apply_action_memo({"type": "single", "memo": "옛 메모"}, "   ")
    assert "memo" not in srv._apply_action_memo({"type": "single", "memo": "옛 메모"}, None)


def test_편집요청이_메모를_받아준다():
    """모델에 필드가 없으면 화면이 보내도 조용히 버려진다."""
    os.environ.setdefault("ORNEL_DATA_DIR", os.path.join(tempfile.gettempdir(), "ornel_tests"))
    sys.path.insert(0, os.getcwd())
    import backend.server as srv
    assert srv.ActionEditRequest(action_id="a1", memo="메모").memo == "메모"
    assert srv.ActionEditRequest(action_id="a1").memo is None
