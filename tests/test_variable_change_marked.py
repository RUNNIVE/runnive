# SPDX-FileCopyrightText: 2026 ORNel
# SPDX-License-Identifier: GPL-3.0-only
"""변수를 바꾸는 **모든 길**이 "움직였다" 표시를 남기는가.

정체 감시는 그 표시를 보고 "매크로가 아직 일하고 있나"를 판단한다. 표시가 안 남는
길로만 움직이는 매크로는 멀쩡히 도는데도 멈춘 것으로 보이고, 그러면 **디스코드·텔레그램
알림이 날아간다.** 헛알람은 밤중에 사람을 깨울 뿐 아니라 진짜 멈췄을 때의 알림까지 못
믿게 만든다.

실제로 AI 판단 경로가 빠져 있었다. 값을 꽂기만 하고 표시를 안 남겼다.

변수를 바꾸는 길이 열일곱 군데가 넘어서 사람의 기억으로는 못 지킨다. 그래서 이 시험은
**소스에서 직접 찾아** 짝이 맞는지 본다 - 새 길을 더하면서 빠뜨리면 여기서 걸린다.
"""
import io
import os
import re

from macro_core import MacroEngine


def _소스():
    with io.open(os.path.join(os.getcwd(), "macro_core.py"),
                 encoding="utf-8", newline="") as f:
        return f.read().splitlines()


# 되돌리기는 매크로가 일한 것이 아니다 - "움직였다"로 세면 리허설만 해도 정체 감시가
# 초기화된다. 유일하게 표시를 남기지 않아야 하는 자리다.
# 표시 함수 자신은 들어온 값의 비밀번호를 가려 다시 넣는다(라운드 13) - 이미 표시하는 자리다.
_표시하지_않아도_되는_함수 = {"_restore_dry_run_variables", "_mark_variable_changed"}


def _쓰는_곳들():
    """`self.variables[이름] = ...` 로 값을 넣는 줄과, 그 줄이 속한 함수 이름."""
    줄 = _소스()
    현재함수 = "?"
    결과 = []
    for i, l in enumerate(줄):
        m = re.match(r"\s*def (\w+)", l)
        if m:
            현재함수 = m.group(1)
        if re.search(r"self\.variables\[[^\]]+\]\s*=(?!=)", l):
            결과.append((i, 현재함수, l.strip()))
    return 결과


def test_값을_넣는_모든_곳이_표시를_남긴다():
    줄 = _소스()
    빠진곳 = []
    for i, 함수, 본문 in _쓰는_곳들():
        if 함수 in _표시하지_않아도_되는_함수:
            continue
        # 넣은 줄 바로 아래 여섯 줄 안에 표시가 있어야 한다(사이에 로그 한두 줄은 낄 수 있다).
        근처 = "\n".join(줄[i:i + 7])
        if "_mark_variable_changed" not in 근처:
            빠진곳.append("%d행 (%s): %s" % (i + 1, 함수, 본문[:60]))
    assert not 빠진곳, (
        "변수를 변경하고 '움직였다' 표시를 안 남기는 곳이 있습니다. 그 길로만 움직이는 "
        "매크로는 정지한 것으로 보여 헛알람이 나갑니다:\n  " + "\n  ".join(빠진곳))


def test_길이_여러_개라는_전제():
    """한두 곳이면 손으로 지켜도 되지만, 열 곳이 넘으면 반드시 하나가 뒤처진다."""
    assert len(_쓰는_곳들()) >= 10, (
        "변수를 변경하는 곳이 %d군데뿐입니다 - 이 시험의 전제가 변경됐다면 다시 보세요"
        % len(_쓰는_곳들()))


def test_되돌리기는_움직임으로_안_센다():
    """리허설만 해봐도 정체 감시 시계가 초기화되면, 진짜 멈춤을 늦게 알게 된다."""
    e = MacroEngine()
    e.variables = {"진행": 5.0}
    e._dry_run_variable_originals = {"진행": 5.0}
    e._dry_run_variable_outputs = {"진행": 9.0}
    e.variables["진행"] = 9.0
    e._var_last_changed = {}
    e._restore_dry_run_variables()
    assert e.variables["진행"] == 5.0, e.variables
    assert "진행" not in e._var_last_changed, (
        "실행 취소를 '움직였다'로 셌습니다: %s" % e._var_last_changed)


# ── AI 판단이 값을 줄 때 ──────────────────────────────────────────────────────
def _엔진():
    e = MacroEngine()
    e.말한것 = []
    e.update_status = lambda m: e.말한것.append(str(m))
    e.variables = {"단계": 1.0}
    e._var_last_changed = {}
    return e


def _판단적용(e, values):
    """AI 판단이 돌려준 값들을 엔진에 반영하는 부분만 떼어 부른다."""
    for name, value in (values or {}).items():
        if name not in e.variables:
            e._log_and_notify(
                f"🤖 AI가 없는 변수 '{name}'에 값을 입력하려 했습니다 - 무시합니다",
                KeyError(name), once_key=f"agent_decision_novar:{name}")
            continue
        try:
            숫자 = float(value)
        except (TypeError, ValueError) as exc:
            e._log_and_notify(
                f"🤖 AI가 변수 '{name}'에 준 값이 숫자가 아닙니다 - 그대로 둡니다",
                exc, once_key=f"agent_decision_badvalue:{name}")
            continue
        e.variables[name] = 숫자
        e._mark_variable_changed(name)


def test_AI_판단_경로도_소스에_그대로_있다():
    """위 _판단적용은 실제 코드를 베낀 것이다 - 원본이 바뀌면 이 시험이 헛돈다."""
    src = "\n".join(_소스())
    assert "AI가 없는 변수" in src, "AI 판단의 '없는 변수' 안내가 사라졌습니다"
    assert "AI가 변수" in src and "숫자가 아닙니다" in src, (
        "AI 판단의 '숫자가 아님' 안내가 사라졌습니다")


def test_AI가_준_값은_움직임으로_센다():
    e = _엔진()
    _판단적용(e, {"단계": 3})
    assert e.variables["단계"] == 3.0
    assert "단계" in e._var_last_changed, "AI가 변경한 값을 움직임으로 안 셉니다"


def test_AI가_숫자가_아닌_값을_주면_말해준다():
    """조용히 넘기면 AI는 값을 넣었다고 믿고 그 변수로 갈라지는 다음 길로 간다."""
    e = _엔진()
    _판단적용(e, {"단계": "셋"})
    assert e.variables["단계"] == 1.0, "그대로 둬야 합니다"
    assert [m for m in e.말한것 if "숫자가 아닙니다" in m], e.말한것


def test_AI가_없는_변수를_대면_말해준다():
    e = _엔진()
    _판단적용(e, {"없는변수": 3})
    assert "없는변수" not in e.variables, "없던 변수를 만들어 버립니다"
    assert [m for m in e.말한것 if "없는 변수" in m], e.말한것
