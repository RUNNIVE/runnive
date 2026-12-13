# SPDX-FileCopyrightText: 2026 ORNel
# SPDX-License-Identifier: GPL-3.0-only
"""🎬 녹화 확정이 실패해도 녹화한 내용이 남아 있는가.

`stop_recording`은 "대기 버퍼는 확정/폐기 전까지 남으므로 중간에 창을 닫아도 내용이
사라지지 않는다"고 약속한다. 그런데 `commit_recording`이 **먼저 비우고 나서** 액션을
만들었다 - 만드는 중에 오류가 나면 방금 녹화한 것이 통째로 사라지고, 다시 확정할
방법이 없었다.

사용자가 시간을 들여 몸으로 만든 데이터라 잃으면 되돌릴 방법이 아예 없다.
"""
import os
import tempfile

os.environ.setdefault("ORNEL_DATA_DIR", os.path.join(tempfile.gettempdir(), "ornel_tests"))

from macro_core import MacroEngine


def _engine(steps):
    notices = []
    engine = MacroEngine(update_status_callback=notices.append)
    engine._pending_record_steps = list(steps)
    return engine, notices


def _step(x, y):
    return {"x": x, "y": y, "type": "single", "duration_ms": 10, "path": None}


def test_확정이_실패해도_녹화가_남는다():
    engine, _ = _engine([_step(1, 2), _step(3, 4)])

    def boom(_steps):
        raise KeyError("end_x")
    engine._build_record_action_from_steps = boom

    try:
        engine.commit_recording()
    except KeyError:
        pass
    else:
        raise AssertionError("오류가 안 났다 - 시험 전제가 틀렸다")

    assert len(engine._pending_record_steps) == 2, \
        "확정하다 실패했는데 녹화가 사라졌다 - 다시 확정할 방법이 없다"


def test_확정에_성공하면_대기_버퍼를_비운다():
    """실패에 대비한다고 성공했을 때까지 남겨두면 다음 녹화에 옛 것이 섞인다."""
    engine, _ = _engine([_step(1, 2)])
    engine._build_record_action_from_steps = lambda steps: "aid-1"
    assert engine.commit_recording() == "aid-1"
    assert engine._pending_record_steps == []


def test_미리보기에서_지운_것은_빠진다():
    engine, _ = _engine([_step(1, 1), _step(2, 2), _step(3, 3)])
    seen = {}
    engine._build_record_action_from_steps = lambda steps: seen.setdefault("steps", steps) and "aid"
    engine.commit_recording(drop_indices=[1])
    assert [s["x"] for s in seen["steps"]] == [1, 3], seen["steps"]


def test_전부_지우면_액션을_만들지_않고_그렇게_말한다():
    engine, notices = _engine([_step(1, 1)])
    engine._build_record_action_from_steps = lambda steps: None
    assert engine.commit_recording() is None
    assert any("남은 이벤트가 없어" in n for n in notices), notices
    assert engine._pending_record_steps == []


def test_control_alias_exclusion_removes_only_the_matching_physical_pair():
    owner, _ = _engine([
        {"type": "key_down", "key": "Ctrl"},
        {"type": "key_down", "key": "right ctrl"},
        {"type": "key_up", "key": "left control"},
        {"type": "key_up", "key": "right control"},
    ])
    kept = []
    owner._build_record_action_from_steps = kept.extend

    owner.commit_recording(drop_indices=[0])

    assert [step["key"] for step in kept] == ["right ctrl", "right control"]


def test_key_auto_repeat_exclusion_removes_the_entire_first_press_only():
    owner, _ = _engine([
        {"type": "key_down", "key": "a"},
        {"type": "key_down", "key": "a"},
        {"type": "left"},
        {"type": "key_up", "key": "a"},
        {"type": "key_down", "key": "a"},
        {"type": "key_up", "key": "a"},
    ])
    kept = []
    owner._build_record_action_from_steps = kept.extend

    owner.commit_recording(drop_indices=[3])

    assert [step["type"] for step in kept] == ["left", "key_down", "key_up"]


def test_먼저_비우는_방식으로_돌아가지_않는다():
    """순서가 뒤집히면 같은 사고가 그대로 돌아온다."""
    import inspect
    import textwrap
    src = textwrap.dedent(inspect.getsource(MacroEngine.commit_recording))
    build = src.index("_build_record_action_from_steps(steps)")
    clear = src.index("self._pending_record_steps = []")
    assert build < clear, "액션을 만들기 전에 대기 버퍼를 비우고 있습니다."
