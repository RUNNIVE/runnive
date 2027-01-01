# SPDX-FileCopyrightText: 2026 ORNel
# SPDX-License-Identifier: GPL-3.0-only
"""↩ AI 기록을 매크로로 만들 때 고른 것 되돌리기와 '갇히지 않기'(2026-12-27 사용자 시험).

- 이 단계 빼기·그대로 쓰기·한꺼번에 빼기는 되돌리기 한 번에 하나씩 돌아온다.
- 변환 불가 단계에는 눌러도 저장이 풀리지 않는 단추(AI·나에게 묻기)를 주지 않는다.
"""
import pytest

from backend.computer_use import review as rv
from tests.test_cu_promote import LOGIN, NOTE, env  # noqa: F401  (env는 pytest 고정물)


def _step(view, **want):
    return next(s for s in view["steps"] if all(s[k] == v for k, v in want.items()))


def test_고른_것을_하나씩_되돌리고_다시_한다(env):
    rid, select = env.first(env.claude("u1", LOGIN)[0])
    first = env.lib.review(rid, select)
    assert not first["can_undo"] and not first["can_redo"]
    launch = _step(first, status="unconvertible")["id"]
    env.lib.review_decide(rid, select, launch, {"keep": "drop"})
    other = next(s for s in first["steps"] if s["status"] == "review")["id"]
    view = env.lib.review_decide(rid, select, other, {"keep": "accept"})
    assert view["can_undo"] and not view["can_redo"]

    view = env.lib.review_undo(rid, select)
    assert view["moved"] and view["can_redo"]
    assert _step(view, id=other)["blocking"] and _step(view, id=launch)["status"] == "removed"
    view = env.lib.review_undo(rid, select)
    assert [s["status"] for s in view["steps"]] == [s["status"] for s in first["steps"]] and not view["can_undo"]
    assert not env.lib.review_undo(rid, select)["moved"]
    view = env.lib.review_undo(rid, select, backwards=False)
    assert _step(view, id=launch)["status"] == "removed"
    # 되돌린 뒤 새로 고르면 '다시 실행'할 것은 없다
    assert not env.lib.review_decide(rid, select, other, {"keep": "accept"})["can_redo"]


def test_한꺼번에_정한_것은_되돌리기_한_번에_모두_돌아온다(env):
    rid, select = env.first(env.codex("u2", NOTE)[0])
    view = env.lib.review(rid, select)
    waiting = [s["id"] for s in view["steps"] if s["why"] == "window_guess"]
    assert waiting and view["remaining"] == len(waiting)
    view = env.lib.review_accept_positions(rid, select)
    assert view["accepted"] == len(waiting) and view["ready"]
    assert env.lib.review_undo(rid, select)["remaining"] == len(waiting)


def test_위치_한꺼번에_쓰기는_옮길_수_없는_단계를_건드리지_않는다(env):
    rid, select = env.first(env.claude("u3", LOGIN)[0])
    before = _step(env.lib.review(rid, select), status="unconvertible")
    view = env.lib.review_accept_positions(rid, select)
    after = _step(view, id=before["id"])
    assert after["blocking"] and not after["decision"] and not view["ready"]


def test_옮길_수_없는_단계에는_저장이_안_풀리는_단추를_주지_않는다(env):
    rid, select = env.first(env.claude("u4", LOGIN)[0])
    step = _step(env.lib.review(rid, select), status="unconvertible")
    assert not {"judge_agent", "judge_human", "judge_fixed"} & set(step["options"])
    assert "drop" in step["options"] and step["why"] == "no_program"


@pytest.mark.parametrize("reason, code", [
    ("이 좌표를 화면 좌표로 변경할 근거가 기록에 없습니다.", "position_unknown"),
    ("3번 연달아 누르기는 간단 단계에 없습니다.", "click_kind"),
    ("처음 보는 이유입니다.", "other"),       # 모르는 까닭은 지어내지 않고 그대로 보인다
])
def test_까닭_갈래(reason, code):
    row = {"reason": reason, "blocking": True, "status": "unresolved"}
    assert rv._why_code({"role": "act", "events": [{"kind": "pointer.click"}]}, ["unconvertible"], [row], None, None, False) == code
