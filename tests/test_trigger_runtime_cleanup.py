# SPDX-FileCopyrightText: 2026 ORNel
# SPDX-License-Identifier: GPL-3.0-only
"""조건·트리거·전체 실행의 런타임/데이터 불일치 6가지 (UI 개편 전 정리, Step A).

  1. 트리거 설정을 위치와 무관하게 고쳐 저장해도 트리거가 옮겨지지 않는다.
  2. 트리거와 짝 trigger_end는 옮기기·지우기에서 함께 다닌다(고아가 생기지 않는다).
  3. "이 사이클 중단"은 끊을 사이클이 없을 때 매크로 전체 정지로 바뀌지 않는다.
  4. 변수 조건은 검색 범위와 완전히 무관하다(옛 파일의 범위·화면 밖 범위도).
  5. 백그라운드 감시는 조건마다의 확인 주기를 지킨다(느린 것이 빠른 것을 늦추지 않는다).
  6. AI 판단 조건은 백그라운드 감시로 새로 만들 수 없고, 옛 파일의 조합은 안전하게 건너뛴다.

실제 마우스를 움직이는 시험은 없다 - 엔진은 변수 조작 스텝과 가짜 액션으로만 돌린다.
"""
import os
import tempfile
import threading
import time

import pytest

from macro_core import MacroEngine


# ── 서버 준비 ────────────────────────────────────────────────────────────────

def _server():
    os.environ["ORNEL_DATA_DIR"] = tempfile.mkdtemp(prefix="ornel_test_step_a_")
    import backend.server as srv
    srv.engine = MacroEngine()
    e = srv.engine
    e.update_status = lambda m: None
    e.actions, e.action_order = {}, []
    e.cycles = [{"name": "사이클1", "actions": []}, {"name": "사이클2", "actions": []}]
    e.conditions, e.global_sequence, e.global_cycles, e.global_monitors = [], [], [], []
    e.current_cycle_idx = 0
    srv.undo_history.clear()
    return srv


def _action(srv, name, cycle=0):
    e = srv.engine
    aid = e._create_action_entry("single", [[1, 1]])
    e.actions[aid]["name"] = name
    e.cycles[cycle]["actions"].append(e._make_cycle_step(aid))
    return aid


def _condition(srv, name="조건", **kw):
    body = dict(cond_type="variable", name=name, var_name="v", var_operator="==", var_value=1)
    body.update(kw)
    assert srv.add_condition(srv.ConditionAddRequest(**body))["status"] == "added"
    return len(srv.engine.conditions) - 1


def _shape(srv, cycle=0):
    """사이클 스텝을 읽기 쉬운 이름으로: 액션 이름 / T조건번호 / END."""
    e = srv.engine
    out = []
    for s in e.cycles[cycle]["actions"]:
        if s.get("type") == "trigger":
            out.append(f"T{s['cond_index']}")
        elif s.get("type") == "trigger_end":
            out.append("END")
        else:
            out.append(e.actions[s["action_id"]]["name"])
    return out


def _edit_trigger(srv, step_index, target=-1, cycle=0, **kw):
    body = dict(cycle_index=cycle, step_index=step_index, target_step_index=target, timeout=3,
                timeout_unit="s", after_trigger="resume", not_detected_action="skip")
    body.update(kw)
    return srv.edit_cycle_trigger(srv.CycleTriggerEditRequest(**body))


# ── 1. 위치와 무관한 저장은 트리거를 옮기지 않는다 ─────────────────────────────────

@pytest.mark.parametrize("where", ["first", "middle", "last"])
def test_위치를_안_바꾸고_저장하면_트리거는_제자리다(where):
    srv = _server()
    c0 = _condition(srv)
    for n in "ABC":
        _action(srv, n)
    assert srv.add_trigger_to_cycle(srv.CycleTriggerAddRequest(cycle_index=0, condition_index=c0))["status"] == "added"
    # 원하는 자리로 옮겨 둔다(첫/중간/마지막)
    target = {"first": 0, "middle": 2, "last": 3}[where]
    if where != "last":
        assert _edit_trigger(srv, 3, target)["status"] == "edited"
    before = _shape(srv)
    t_idx = before.index("T0")
    for kw in ({"timeout": 9}, {"after_trigger": "stop"}, {"remote_alert_on_trigger": True}):
        assert _edit_trigger(srv, t_idx, -1, **kw)["status"] == "edited"
        assert _shape(srv) == before, f"{kw}만 변경했는데 트리거가 옮겨졌다"


def test_트리거가_여럿이어도_다른_설정만_고치면_아무도_안_움직인다():
    srv = _server()
    c0, c1 = _condition(srv, "가"), _condition(srv, "나")
    _action(srv, "A")
    srv.add_trigger_to_cycle(srv.CycleTriggerAddRequest(cycle_index=0, condition_index=c0))
    _action(srv, "B")
    srv.add_trigger_to_cycle(srv.CycleTriggerAddRequest(cycle_index=0, condition_index=c1))
    before = _shape(srv)
    assert before == ["A", "T0", "END", "B", "T1", "END"]
    for idx in (1, 4):
        _edit_trigger(srv, idx, -1, timeout=7)
        assert _shape(srv) == before


def test_다른_위치를_고르면_짝과_함께_그_액션_바로_앞으로_간다():
    srv = _server()
    c0 = _condition(srv)
    for n in "ABC":
        _action(srv, n)
    srv.add_trigger_to_cycle(srv.CycleTriggerAddRequest(cycle_index=0, condition_index=c0))
    assert _shape(srv) == ["A", "B", "C", "T0", "END"]
    _edit_trigger(srv, 3, 1)                           # B 앞으로
    assert _shape(srv) == ["A", "T0", "END", "B", "C"]
    _edit_trigger(srv, 1, 5)                           # (맨 끝)
    assert _shape(srv) == ["A", "B", "C", "T0", "END"]


# ── 2. 트리거와 짝 trigger_end ─────────────────────────────────────────────────

def test_조건을_지우면_그_트리거와_짝이_함께_사라지고_남의_짝은_그대로다():
    srv = _server()
    c0, c1 = _condition(srv, "가"), _condition(srv, "나")
    _action(srv, "A")
    srv.add_trigger_to_cycle(srv.CycleTriggerAddRequest(cycle_index=0, condition_index=c0))
    srv.add_trigger_to_cycle(srv.CycleTriggerAddRequest(cycle_index=0, condition_index=c1))
    _action(srv, "B")
    assert _shape(srv) == ["A", "T0", "END", "T1", "END", "B"]
    srv.delete_condition(srv.ConditionDeleteRequest(index=c0))
    assert _shape(srv) == ["A", "T0", "END", "B"], "다른 트리거의 짝을 삭제했거나 고아를 남겼다"


def test_몸통이_있는_트리거를_지우면_몸통은_남고_짝만_사라진다():
    """스크립트·블록으로 만든 트리거는 몸통(when: 아래 스텝)을 가진다. 엔진에게 몸통은 원래
    트리거와 무관하게 도는 형제라, 트리거를 지워도 남아야 한다. 안쪽 트리거의 짝도 지키다."""
    srv = _server()
    c0, c1 = _condition(srv, "바깥"), _condition(srv, "안쪽")
    a = _action(srv, "A")
    steps = srv.engine.cycles[0]["actions"]
    step_a = steps.pop()
    steps.extend([{"type": "trigger", "cond_index": c0}, step_a,
                  {"type": "trigger", "cond_index": c1}, {"type": "trigger_end"}, {"type": "trigger_end"}])
    srv.delete_condition(srv.ConditionDeleteRequest(index=c0))
    assert _shape(srv) == ["A", "T0", "END"]
    assert a in srv.engine.actions


def test_사이클에서_트리거를_빼면_짝도_빠진다():
    srv = _server()
    c0 = _condition(srv)
    _action(srv, "A")
    srv.add_trigger_to_cycle(srv.CycleTriggerAddRequest(cycle_index=0, condition_index=c0))
    _action(srv, "B")
    srv.remove_action_from_cycle(srv.CycleActionRemoveRequest(cycle_index=0, action_index_in_cycle=1))
    assert _shape(srv) == ["A", "B"]


def test_끌어_옮겨도_짝이_따라간다():
    srv = _server()
    c0 = _condition(srv)
    for n in "AB":
        _action(srv, n)
    srv.add_trigger_to_cycle(srv.CycleTriggerAddRequest(cycle_index=0, condition_index=c0))
    _action(srv, "C")
    assert _shape(srv) == ["A", "B", "T0", "END", "C"]
    # 화면 끌기: 보이는 이웃(A) 자리로 위로
    srv.move_action_in_cycle(srv.CycleActionMoveRequest(cycle_index=0, from_index=2, to_index=0))
    assert _shape(srv) == ["T0", "END", "A", "B", "C"]
    # ⬇️ 버튼: 바로 아래 칸(= 자기 짝)을 가리켜도 다음 액션 아래로 간다
    srv.move_action_in_cycle(srv.CycleActionMoveRequest(cycle_index=0, from_index=0, to_index=1))
    assert _shape(srv) == ["A", "T0", "END", "B", "C"]
    # 끌기 아래로: 보이는 이웃(C) 아래
    srv.move_action_in_cycle(srv.CycleActionMoveRequest(cycle_index=0, from_index=1, to_index=4))
    assert _shape(srv) == ["A", "B", "C", "T0", "END"]


def test_되돌리기로_옮기기_전_구조가_돌아온다():
    srv = _server()
    c0 = _condition(srv)
    for n in "AB":
        _action(srv, n)
    srv.add_trigger_to_cycle(srv.CycleTriggerAddRequest(cycle_index=0, condition_index=c0))
    before = _shape(srv)
    _edit_trigger(srv, 2, 0)
    assert _shape(srv) != before
    srv.undo_action()
    assert _shape(srv) == before


def test_짝이_없는_옛_트리거는_트리거만_다룬다():
    srv = _server()
    c0 = _condition(srv)
    for n in "AB":
        _action(srv, n)
    srv.engine.cycles[0]["actions"].insert(1, {"type": "trigger", "cond_index": c0})
    assert _shape(srv) == ["A", "T0", "B"]
    _edit_trigger(srv, 1, 0)
    assert _shape(srv) == ["T0", "A", "B"], "없는 짝을 지어내거나 다른 것을 이동했다"


def test_옮긴_구조가_스크립트를_다녀와도_같다():
    import script_format
    srv = _server()
    c0 = _condition(srv)
    for n in "ABC":
        _action(srv, n)
    srv.add_trigger_to_cycle(srv.CycleTriggerAddRequest(cycle_index=0, condition_index=c0))
    _edit_trigger(srv, 3, 1)
    state = srv.engine.macro_data_dict()
    assets = tempfile.mkdtemp(prefix="ornel_step_a_assets_")
    parsed = script_format.parse_script(script_format.generate_script(state, assets_dir=assets), assets_dir=assets)
    kinds = [s.get("type") or "action" for s in parsed["cycles"][0]["actions"]]
    assert kinds == ["action", "trigger", "trigger_end", "action", "action"], kinds


# ── 3. "이 사이클 중단" ────────────────────────────────────────────────────

def _var(name, op, val):
    return {"type": "variable_edit", "var_edit_name": name, "var_edit_operator": op, "var_edit_value": val}


TRUE = {"cond_type": "variable", "name": "참", "var_name": "on", "var_operator": "==", "var_value": 1}


def _engine(cycles, sequence, conds, variables):
    e = MacroEngine()
    e.update_status = lambda m: None
    e.notes = []
    e._log_and_notify = lambda msg, *a, **k: e.notes.append(str(msg))
    e.conditions = conds
    e.cycles = [{"name": f"C{i}", "actions": acts, "loop_mode": lm, "loop_count": lc}
                for i, (acts, lm, lc) in enumerate(cycles)]
    e.global_sequence = sequence
    e.global_loop_mode, e.global_loop_count = "count", 1
    e.variables = dict(variables)
    return e


def _run(e, limit=15):
    t0 = time.monotonic()
    assert e.start_macro() is not False
    while e.is_running and time.monotonic() - t0 < limit:
        time.sleep(0.02)
    if e.is_running:
        e.stop_macro()
    if e.macro_thread:
        e.macro_thread.join(2)
    return time.monotonic() - t0


def test_사이클_트리거의_사이클_중단은_예전과_같다():
    e = _engine([([_var("v", "+", 1), {"type": "trigger", "cond_index": 0, "after_trigger": "break_cycle"},
                   {"type": "trigger_end"}, _var("v", "+", 10)], "count", 2),
                 ([_var("v", "+", 1000)], "once", 1)],
                [{"type": "cycle", "cycle_index": 0}, {"type": "cycle", "cycle_index": 1}],
                [TRUE], {"v": 0, "on": 1})
    _run(e)
    assert e.variables["v"] == 1001     # A만 하고 이 사이클(남은 반복 포함)을 끝낸 뒤 다음 항목


def test_옛_파일의_대기_트리거_사이클_중단은_매크로를_멈추지_않는다():
    e = _engine([([_var("v", "+", 1)], "once", 1)],
                [{"type": "trigger", "condition_index": 0, "is_background": False, "target_type": "none",
                  "after_trigger": "break_cycle"},
                 {"type": "cycle", "cycle_index": 0}],
                [TRUE], {"v": 0, "on": 1})
    _run(e)
    assert e.variables["v"] == 1, "끊을 사이클이 없는데 매크로 전체가 정지했다"
    assert any("실행 중인 사이클이 없어" in n for n in e.notes)


def _slow_action_engine(sequence, cycle_steps, loop_count=3):
    e = _engine([(cycle_steps, "count", loop_count), ([_var("v", "+", 1000)], "once", 1)],
                sequence, [TRUE], {"v": 0, "on": 1})
    e.actions = {"wait": {"id": "wait", "name": "대기", "type": "single"}}
    # 실제 클릭 대신 간격 대기만 한다 - 배경 트리거는 이 대기(_sleep_with_check)에서 처리된다.
    e._execute_single_action = lambda action: e._sleep_with_check(0.6, False)
    return e


def test_배경_트리거의_사이클_중단은_돌던_사이클만_끝낸다():
    bg = {"type": "trigger", "condition_index": 0, "is_background": True, "trigger_mode": "appear",
          "target_type": "none", "after_trigger": "break_cycle"}
    e = _slow_action_engine([bg, {"type": "cycle", "cycle_index": 0}, {"type": "cycle", "cycle_index": 1}],
                            [{"action_id": "wait"}, _var("v", "+", 10)])
    _run(e)
    assert e.variables["v"] == 1000, e.variables["v"]   # 사이클0은 첫 대기에서 끊기고, 사이클1은 돈다


def test_사이클_사이에_걸린_배경_사이클_중단은_건너뛴다():
    bg = {"type": "trigger", "condition_index": 0, "is_background": True, "trigger_mode": "appear",
          "target_type": "none", "after_trigger": "break_cycle"}
    e = _engine([([_var("v", "+", 1)], "once", 1), ([_var("v", "+", 1000)], "once", 1)],
                [bg, {"type": "cycle", "cycle_index": 0, "interval_mode": "fixed", "interval": 1.0},
                 {"type": "cycle", "cycle_index": 1}],
                [TRUE], {"v": 0, "on": 1})
    _run(e)
    assert e.variables["v"] == 1001, "사이클 사이에서 매크로 전체가 정지했다"
    assert any("실행 중인 사이클이 없어" in n for n in e.notes)


def test_대기_트리거에_사이클_중단을_새로_저장할_수_없다():
    srv = _server()
    c0 = _condition(srv)
    item = {"type": "trigger", "condition_index": c0, "is_background": False, "target_type": "none",
            "after_trigger": "break_cycle"}
    res = srv.update_global_sequence(srv.GlobalSequenceRequest(sequence=[item]))
    assert res["status"] == "error" and "이 사이클 중단" in res["message"]
    nd = dict(item, after_trigger="resume", not_detected_action="break_cycle")
    assert srv.update_global_sequence(srv.GlobalSequenceRequest(sequence=[nd]))["status"] == "error"
    bg = dict(item, is_background=True)
    assert srv.update_global_sequence(srv.GlobalSequenceRequest(sequence=[bg]))["status"] == "updated"


def test_옛_파일에_있던_조합은_다른_것을_고쳐_저장할_때_막지_않는다():
    srv = _server()
    c0 = _condition(srv)
    legacy = {"type": "trigger", "condition_index": c0, "is_background": False, "target_type": "none",
              "after_trigger": "break_cycle"}
    srv.engine.global_sequence = [legacy]                      # 옛 파일을 연 상태
    edited = [dict(legacy, timeout=5), {"type": "cycle", "cycle_index": 0}]
    assert srv.update_global_sequence(srv.GlobalSequenceRequest(sequence=edited))["status"] == "updated"


def test_AI_작성도구도_대기_트리거에_사이클_중단을_넣지_못한다():
    from backend.agent_authoring import AgentAuthoringRuntime, AuthoringError
    from tests.test_agent_authoring import _Engine, _Store
    with tempfile.TemporaryDirectory() as folder:
        store = _Store(folder)
        store.data["variables"]["v"] = 0
        runtime = AgentAuthoringRuntime(store, os.path.join(folder, "assets"),
                                        engine_factory=_Engine, capture_module=object())
        with pytest.raises(AuthoringError):
            runtime.create_condition(
                "업무.ams", expected_fingerprint="fp-1", name="대기", condition_type="variable",
                variable_name="v", variable_operator="==", variable_value=1,
                attach_to="global", is_background=False, after_trigger="break_cycle")
        assert store.data["conditions"] == []


# ── 4. 변수 조건과 검색 범위 ────────────────────────────────────────────────

class _Shot:
    width, height = 100, 100


def test_변수_조건은_화면_밖_범위가_있어도_정상_판정한다():
    e = MacroEngine()
    e._log_and_notify = lambda *a, **k: pytest.fail("변수 조건에 범위 검사를 했다")
    e.variables = {"v": 3}
    for regions in (None, [[0, 0, 50, 50]], [[5000, 5000, 5100, 5100]]):
        cond = {"cond_type": "variable", "name": "변수", "var_name": "v", "var_operator": ">=",
                "var_value": 1, "search_regions": regions}
        # 배경 감시에서 다른 화면 조건 때문에 스크린샷이 있는 바퀴를 흉내 낸다.
        assert e._evaluate_single_condition(cond, _Shot(), "") is True, regions


def test_이미지_조건의_화면_밖_범위는_예전처럼_못_찾음이다():
    e = MacroEngine()
    notes = []
    e._log_and_notify = lambda msg, *a, **k: notes.append(msg)
    e._region_to_image = lambda r, shot, origin: None       # 화면 밖
    cond = {"cond_type": "image", "name": "이미지", "images": ["x"], "search_regions": [[5000, 5000, 5100, 5100]]}
    assert e._evaluate_single_condition(cond, _Shot(), "") is False
    assert any("화면 밖" in n for n in notes)


def test_변수_조건은_검색_범위를_저장하지_않는다():
    srv = _server()
    c0 = _condition(srv, search_regions=[[0, 0, 10, 10]])
    assert "search_regions" not in srv.engine.conditions[c0]
    srv.engine.conditions[c0]["search_regions"] = [[1, 1, 2, 2]]   # 옛 파일에 남은 값
    srv.edit_condition(srv.ConditionEditRequest(index=c0, search_regions=[[3, 3, 4, 4]]))
    assert "search_regions" not in srv.engine.conditions[c0]
    img = _condition(srv, "텍스트", cond_type="text", texts=["완료"], search_regions=[[0, 0, 10, 10]])
    assert srv.engine.conditions[img]["search_regions"] == [[0, 0, 10, 10]], "텍스트 조건 범위를 변경했다"


# ── 5. 백그라운드 감시의 조건별 확인 주기 ────────────────────────────────────

def _monitor_engine(conds, seconds):
    """조건마다 백그라운드 감시를 걸고, 매크로를 seconds 동안 대기만 시키며 평가 횟수를 센다."""
    seq = [{"type": "trigger", "condition_index": i, "is_background": True, "target_type": "none",
            "trigger_mode": "appear", "after_trigger": "resume"} for i in range(len(conds))]
    seq.append({"type": "cycle", "cycle_index": 0, "interval_mode": "fixed", "interval": seconds})
    e = _engine([([_var("x", "+", 1)], "once", 1)], seq, conds, {"x": 0, "v": 0})
    counts = {c["name"]: 0 for c in conds}
    captures = []
    real = e._evaluate_single_condition

    def counting(cond, *a, **k):
        counts[cond["name"]] += 1
        return real(cond, *a, **k) if cond["cond_type"] == "variable" else False
    e._evaluate_single_condition = counting
    e._capture_for_conditions = lambda shot, ocr: (captures.append((shot, ocr)) or (None, "", (0, 0)))
    return e, counts, captures


def test_백그라운드_감시는_조건마다의_주기를_지킨다():
    conds = [dict(TRUE, name=n, var_name="v", poll_interval=p) for n, p in
             (("빠름", 0.25), ("보통", 1), ("느림", 5))]
    e, counts, _ = _monitor_engine(conds, 3.0)
    _run(e)
    assert 10 <= counts["빠름"] <= 14, counts      # 3초 / 0.25초 ≈ 12
    assert 3 <= counts["보통"] <= 4, counts        # 0초, 1초, 2초, (3초)
    assert counts["느림"] == 1, counts             # 0초 한 번 - 예전엔 0.5초마다(≈6번)


def test_느린_글자_조건은_빠른_조건_때문에_더_읽히지_않고_같은_때는_한_장을_나눈다():
    conds = [{"cond_type": "image", "name": "빠른그림", "images": ["x"], "poll_interval": 0.25},
             {"cond_type": "text", "name": "느린글자", "texts": ["완료"], "poll_interval": 5}]
    e, counts, captures = _monitor_engine(conds, 2.0)
    _run(e)
    assert counts["느린글자"] == 1, counts
    assert 6 <= counts["빠른그림"] <= 10, counts
    assert captures[0] == (True, True), "처음엔 둘 다 차례라 한 장을 분리해야 한다"
    assert all(c == (True, False) for c in captures[1:]), "느린 텍스트 조건 때문에 화면 전체를 다시 읽었다"


def test_같은_때_둘이_참이면_목록_앞_항목이_먼저다():
    a = {"type": "trigger", "condition_index": 0, "is_background": True, "trigger_mode": "appear",
         "target_type": "none", "after_trigger": "variable_edit", "var_edit_name": "order",
         "var_edit_operator": "expr", "var_edit_expression": "${order} * 10 + 1"}
    b = dict(a, var_edit_expression="${order} * 10 + 2")
    e = _engine([([_var("x", "+", 1)], "once", 1)],
                [a, b, {"type": "cycle", "cycle_index": 0, "interval_mode": "fixed", "interval": 1.5}],
                [TRUE], {"x": 0, "on": 1, "order": 0})
    _run(e)
    assert e.variables["order"] == 12


def test_정지하면_감시_스레드가_곧바로_끝난다():
    conds = [dict(TRUE, name="느림", var_name="v", poll_interval=30)]
    e, _counts, _ = _monitor_engine(conds, 20.0)
    assert e.start_macro() is not False
    time.sleep(0.5)
    t0 = time.monotonic()
    e.stop_macro()
    e.condition_thread.join(2)
    assert not e.condition_thread.is_alive() and time.monotonic() - t0 < 1.5


# ── 6. AI 판단 조건과 백그라운드 ─────────────────────────────────────────────

AGENT = {"cond_type": "agent", "name": "AI", "agent_prompt": "됐나요?", "agent_choices": ["예", "아니오"],
         "agent_checkpoint_id": "AI"}


def test_AI_판단을_백그라운드로_새로_저장할_수_없다():
    srv = _server()
    srv.engine.conditions.append(dict(AGENT))
    bg = {"type": "trigger", "condition_index": 0, "is_background": True, "target_type": "none"}
    res = srv.update_global_sequence(srv.GlobalSequenceRequest(sequence=[bg]))
    assert res["status"] == "error" and "AI 판단 조건은 백그라운드 감시에 사용할 수 없습니다" in res["message"]
    fg = dict(bg, is_background=False)
    assert srv.update_global_sequence(srv.GlobalSequenceRequest(sequence=[fg]))["status"] == "updated"
    srv.engine.global_sequence = [bg]                          # 옛 파일
    assert srv.update_global_sequence(srv.GlobalSequenceRequest(
        sequence=[bg, {"type": "cycle", "cycle_index": 0}]))["status"] == "updated"


def test_백그라운드에_쓰이는_조건을_AI_판단으로_바꿀_수_없다():
    srv = _server()
    c0 = _condition(srv)
    srv.engine.global_sequence = [{"type": "trigger", "condition_index": c0, "is_background": True}]
    res = srv.edit_condition(srv.ConditionEditRequest(index=c0, cond_type="agent", agent_prompt="됐나요?"))
    assert res["status"] == "error"
    assert srv.engine.conditions[c0]["cond_type"] == "variable"


def test_옛_파일의_AI_백그라운드_감시는_시작하지_않고_알린다():
    e = _engine([([_var("v", "+", 1)], "once", 1)],
                [{"type": "trigger", "condition_index": 0, "is_background": True, "target_type": "none"},
                 {"type": "cycle", "cycle_index": 0}],
                [dict(AGENT)], {"v": 0})
    _run(e)
    assert e.variables["v"] == 1, "매크로가 제대로 실행되지 않았다"
    assert e._active_global_monitors == []
    assert any("백그라운드 감시에 사용할 수 없어" in n for n in e.notes)
