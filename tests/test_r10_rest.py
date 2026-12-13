# SPDX-FileCopyrightText: 2026 ORNel
# SPDX-License-Identifier: GPL-3.0-only
"""처음 쓰는 사람 시험 10차(2026-11-22)에서 남겨 둔 셋.

- r10a#2 '평일 9시마다'를 한 번에: ⏰ 정해진 시각마다 실행(/api/schedule/quick)
- r10a#5 🧪 검사가 시각을 기다리는 무한 반복을 실수처럼 세지 않는다(참고로만)
- 알림 창 📱는 연결돼 있을 때만 처음부터 켜짐 - 화면 쪽은 tests/test_r10_rest_ui.js
"""
import script_format
from tests.test_one_list_edit import _server, run, step


def _quick(srv, time="09:00", weekdays=None):
    return srv.quick_schedule(srv.QuickScheduleRequest(time=time, weekdays=weekdays))


def test_한_번에_시간_조건_맨_앞_기다리기_무한_반복을_맞춘다():
    srv = _server([{"actions": [step("a")]}], [run(0)])
    n = len(srv.engine.conditions)
    res = _quick(srv, "09:00", [0, 1, 2, 3, 4])
    assert res["status"] == "added" and res["label"] == "평일 09:00", res
    cond = srv.engine.conditions[n]
    assert cond["cond_type"] == "time" and cond["time_mode"] == "daily"
    assert cond["scheduled_time"] == "09:00:00" and cond["weekdays"] == [0, 1, 2, 3, 4]
    first = srv.engine.global_sequence[0]
    assert first["type"] == "trigger" and first["condition_index"] == n and not first["is_background"]
    assert first["timeout"] == 0 and first["target_type"] == "none" and first["after_trigger"] == "resume"
    assert srv.engine.global_sequence[1] == run(0)
    assert srv.engine.global_loop_mode == "infinite"
    assert srv.engine._sequence_item_problem(first) is None


def test_다시_누르면_새로_넣지_않고_시각만_바꾼다():
    srv = _server([{"actions": [step("a")]}], [run(0)])
    _quick(srv, "09:00", ["평일"])
    n_cond, n_seq = len(srv.engine.conditions), len(srv.engine.global_sequence)
    res = _quick(srv, "18:30", [])
    assert res["status"] == "updated" and res["label"] == "매일 18:30"
    assert (len(srv.engine.conditions), len(srv.engine.global_sequence)) == (n_cond, n_seq)
    cond = srv.engine.conditions[srv.engine.global_sequence[0]["condition_index"]]
    assert cond["scheduled_time"] == "18:30:00" and "weekdays" not in cond
    assert cond["name"] == "매일 18:30 예약", "이 단추가 지은 이름은 새 시각을 따른다"
    cond["name"] = "아침 계산"
    _quick(srv, "07:00", ["주말"])
    assert cond["name"] == "아침 계산", "사용자가 지은 이름은 그대로"


def test_틀린_시각과_요일은_받지_않고_아무것도_바꾸지_않는다():
    srv = _server([{"actions": [step("a")]}], [run(0)])
    before = (len(srv.engine.conditions), list(srv.engine.global_sequence), srv.engine.global_loop_mode)
    for time, days in (("25:00", None), ("아홉시", None), ("9", None), ("09:00", ["월요일쯤"])):
        assert _quick(srv, time, days)["status"] == "error", (time, days)
    assert (len(srv.engine.conditions), list(srv.engine.global_sequence), srv.engine.global_loop_mode) == before


def test_옛_형식_순서는_새_형식으로_옮겨_그_앞에_넣는다():
    srv = _server([{"actions": [step("a")]}, {"actions": [step("b")]}], [])
    srv.engine.global_cycles = [{"cycle_index": 1, "loop_mode": "once"}, {"cycle_index": 0, "loop_mode": "once"}]
    assert _quick(srv, "07:05")["status"] == "added"
    seq = srv.engine.global_sequence
    assert seq[0]["type"] == "trigger"
    assert [it["cycle_index"] for it in seq[1:]] == [1, 0], seq


def test_빈_순서면_지금_사이클을_뒤에_둔다():
    srv = _server([{"actions": [step("a")]}], [])
    assert _quick(srv)["status"] == "added"
    assert srv.engine.global_sequence[1] == {"type": "cycle", "cycle_index": 0}


def test_저장했다_열어도_남는다():
    srv = _server([{"actions": [step("a")]}], [run(0)])
    _quick(srv, "09:00", [0, 1, 2, 3, 4])
    data = {name: getattr(srv.engine, name) for name in ("actions", "conditions", "cycles", "global_sequence")}
    data.update(global_loop_mode="infinite", action_order=srv.engine.action_order)
    back = script_format.parse_script(script_format.generate_script(data, assets_dir=None), assets_dir=None)
    first = back["global_sequence"][0]
    assert first["type"] == "trigger"
    cond = back["conditions"][first["condition_index"]]
    assert cond["time_mode"] == "daily" and cond["weekdays"] == [0, 1, 2, 3, 4]
    assert back["global_loop_mode"] == "infinite"


def test_검사는_시각을_기다리는_무한_반복을_실수로_세지_않는다():
    import backend.server as srv
    conds = [{"cond_type": "time", "name": "평일 09:00 예약", "time_mode": "daily", "scheduled_time": "09:00:00"}]
    sched = {"conditions": conds, "global_loop_mode": "infinite", "cycles": [{"actions": [step("a")]}],
             "global_sequence": [{"type": "trigger", "condition_index": 0}, run(0)]}
    assert not any("무한 반복" in n for n in srv._check_macro_notices(sched))
    assert any("평일 09:00 예약" in i for i in srv._check_macro_info(sched))
    # 사이클 안의 트리거(조건 칸 cond_index)로 기다려도 같다
    in_cycle = dict(sched, global_sequence=[run(0)],
                    cycles=[{"actions": [{"type": "trigger", "cond_index": 0}, step("a")]}])
    assert not any("무한 반복" in n for n in srv._check_macro_notices(in_cycle))
    # 시각을 기다리지 않는 무한 반복·백그라운드 감시·'한 번만' 시간 조건은 그대로 알린다
    plain = dict(sched, global_sequence=[run(0)])
    background = dict(sched, global_sequence=[{"type": "trigger", "condition_index": 0, "is_background": True}, run(0)])
    once = dict(sched, conditions=[dict(conds[0], time_mode="once")])
    for data in (plain, background, once):
        assert any("무한 반복" in n for n in srv._check_macro_notices(data))
        assert srv._check_macro_info(data) == []


def test_새_요청은_실행_중_편집_잠금에_있다():
    import backend.server as srv
    assert "/api/schedule/quick" in srv.EDIT_LOCKED_PATHS
