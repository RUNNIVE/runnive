# SPDX-FileCopyrightText: 2026 ORNel
# SPDX-License-Identifier: GPL-3.0-only
"""🔁 실패하면 다시 시도 (`macro_core._run_action_with_retry`).

실제 클릭은 하지 않는다. `_execute_single_action`을 "몇 번 불렸는지 세는 가짜"로 바꿔치기하고,
성공 판정에는 변수 조건을 쓴다(화면을 안 봐도 되고 결과를 마음대로 정할 수 있어서).
"""
from macro_core import MacroEngine, MacroTriggerException, CycleBreakException


def _engine(succeed_on, on_fail="continue", expect="appear", max_retry=3):
    """succeed_on번째 실행 뒤에 조건이 참이 되는 엔진과 액션을 만든다.

    반환: (엔진, 액션, 실행횟수 카운터, 로그 목록)
    """
    logs = []
    eng = MacroEngine(update_status_callback=logs.append)
    eng.is_running = True
    eng.conditions = [{"name": "다음화면", "cond_type": "variable",
                       "var_name": "ok", "var_operator": "==", "var_value": 1}]
    eng.variables = {"ok": 0}
    runs = {"n": 0}

    def fake_exec(action):
        runs["n"] += 1
        if runs["n"] >= succeed_on:
            eng.variables["ok"] = 1

    eng._execute_single_action = fake_exec

    act = {"type": "single", "name": "로그인버튼", "retry_enabled": True,
           "retry_cond_index": 0, "retry_expect": expect,
           "retry_timeout": 0.3, "retry_timeout_unit": "s",
           "retry_max": max_retry, "retry_on_fail": on_fail}
    return eng, act, runs, logs


def test_첫시도에_성공하면_재시도도_로그도_없다():
    eng, act, runs, logs = _engine(succeed_on=1)
    eng._run_action_with_retry(act)
    assert runs["n"] == 1, f"1번만 실행해야 하는데 {runs['n']}번"
    assert logs == [], f"조용해야 하는데 로그가 남음: {logs}"


def test_세번째에_성공하면_두번_재시도한다():
    eng, act, runs, logs = _engine(succeed_on=3)
    eng._run_action_with_retry(act)
    assert runs["n"] == 3, f"3번 실행해야 하는데 {runs['n']}번"
    # 몇 번 실행했는지 사실대로 말한다(같은 일이 여러 번 일어났을 수 있다 - 4차 점검 A4).
    assert any("모두 3번 실행했습니다" in m for m in logs), f"성공 로그가 없음: {logs}"


def test_끝까지_실패하고_그냥_계속이면_예외가_안_난다():
    eng, act, runs, logs = _engine(succeed_on=999, max_retry=2)
    eng._run_action_with_retry(act)   # 예외가 나면 실패
    assert runs["n"] == 3, f"최초 1 + 재시도 2 = 3번이어야 하는데 {runs['n']}번"
    assert any("그대로 진행" in m for m in logs), f"최종 실패 로그가 없음: {logs}"


def test_끝까지_실패하고_정지_선택이면_매크로가_멈춘다():
    eng, act, runs, logs = _engine(succeed_on=999, on_fail="stop", max_retry=1)
    try:
        eng._run_action_with_retry(act)
        raise AssertionError("정지 예외가 나야 하는데 안 났다")
    except MacroTriggerException:
        pass
    assert eng.is_running is False, "정지했는데 is_running이 True로 남음"


def test_끝까지_실패하고_사이클중단_선택이면_그_예외가_난다():
    eng, act, runs, logs = _engine(succeed_on=999, on_fail="break_cycle", max_retry=1)
    try:
        eng._run_action_with_retry(act)
        raise AssertionError("사이클 중단 예외가 나야 하는데 안 났다")
    except CycleBreakException:
        pass


def test_사라지면_성공_모드는_판정이_뒤집힌다():
    # 조건이 참이 되면(=화면에 남아 있으면) 실패로 봐야 한다.
    eng, act, runs, logs = _engine(succeed_on=1, expect="disappear", max_retry=1)
    eng._run_action_with_retry(act)
    assert runs["n"] == 2, f"조건이 계속 참이라 재시도해야 하는데 {runs['n']}번만 실행"
    assert any("안 사라짐" in m for m in logs), f"사라짐 기준 로그가 아님: {logs}"


def test_재시도를_안_켜면_예전과_똑같이_한번만_실행한다():
    eng, act, runs, logs = _engine(succeed_on=999)
    act["retry_enabled"] = False
    eng._run_action_with_retry(act)
    assert runs["n"] == 1, f"1번만 실행해야 하는데 {runs['n']}번"
    assert logs == [], f"조용해야 하는데 로그가 남음: {logs}"


def test_가리키던_조건이_사라졌으면_알리고_한번만_실행한다():
    # 조건을 지웠는데 액션에 번호가 남아 있는 상황. 조용히 넘어가면 사용자는
    # 재시도가 도는 줄 알고 있으므로 반드시 알려야 한다.
    eng, act, runs, logs = _engine(succeed_on=999)
    act["retry_cond_index"] = 99
    eng._run_action_with_retry(act)
    assert runs["n"] == 1, f"1번만 실행해야 하는데 {runs['n']}번"
    assert any("찾을 수 없어" in m for m in logs), f"경고가 없음: {logs}"


def test_손상된_재시도_시간과_횟수는_무한대기나_변환오류를_내지_않는다():
    invalid_fields = [
        ("retry_timeout", "wrong"),
        ("retry_timeout", float("inf")),
        ("retry_timeout", -1),
        ("retry_max", "wrong"),
        ("retry_max", float("inf")),
        ("retry_max", 1.5),
        ("retry_max", -1),
        ("retry_max", True),
    ]

    for field, value in invalid_fields:
        eng, act, runs, logs = _engine(succeed_on=999)
        act[field] = value
        eng._run_action_with_retry(act)
        assert runs["n"] == 1, (field, value, runs)
        assert any("재시도 설정이 잘못" in message for message in logs), (
            field, value, logs)


def test_재시도_숫자문자열은_기존처럼_정상동작한다():
    eng, act, runs, _ = _engine(succeed_on=1)
    act["retry_cond_index"] = "0"
    act["retry_timeout"] = "0.5"
    act["retry_max"] = "2"

    eng._run_action_with_retry(act)

    assert runs["n"] == 1


def test_결과가_늦게_뜨면_다시_누르지_않는다():
    """확인 시간이 지난 뒤에야 결과가 뜨는 느린 날 - 예전엔 바로 다시 눌러 '보내기'가 두 번 나갔다(4차 점검 A4)."""
    import threading
    eng, act, runs, logs = _engine(succeed_on=999)
    act["retry_timeout"] = 1.0

    def fake_exec(action):
        runs["n"] += 1
        threading.Timer(1.3, lambda: eng.variables.__setitem__("ok", 1)).start()   # 확인 시간(1초)이 지난 뒤에야 결과
    eng._execute_single_action = fake_exec
    eng._run_action_with_retry(act)
    assert runs["n"] == 1, f"한 번만 눌러야 하는데 {runs['n']}번"
    assert any("늦게 확인됐습니다" in m for m in logs), logs


def test_붙여넣기는_확인에_실패해도_다시_붙여넣지_않는다():
    eng, act, runs, logs = _engine(succeed_on=999, max_retry=3)
    act["type"] = "paste"
    eng._run_action_with_retry(act)
    assert runs["n"] == 1, f"붙여넣기를 {runs['n']}번 했다 - 글이 겹친다"
    assert any("붙여넣기는 다시 하지 않습니다" in m for m in logs), logs
