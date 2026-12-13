# SPDX-FileCopyrightText: 2026 ORNel
# SPDX-License-Identifier: GPL-3.0-only
"""편집을 이어서 해도 참조가 엉뚱한 대상을 가리키면 안 된다.

Ornel은 액션은 id로, 조건과 사이클은 **번호로** 참조한다. 번호 참조는 목록 중간에서
하나가 빠지면 뒤쪽이 전부 밀리므로, 지울 때 같이 당겨주지 않으면 조용히 다른 것을
가리키게 된다. 실행해 보기 전에는 알 방법이 없는 종류의 고장이다.

여기 시험은 무작위 조합 탐색에서 실제로 깨졌던 순서만 뽑아 고정해 둔 것이다.
실제 입력·실제 저장 폴더는 쓰지 않는다.
"""
import os
import tempfile


def _server(tmpdir):
    os.environ["ORNEL_DATA_DIR"] = tmpdir
    import backend.server as srv
    from macro_core import MacroEngine
    srv.engine = MacroEngine()
    srv.engine.update_status = lambda m: None
    srv.engine.actions = {}
    srv.engine.action_order = []
    srv.engine.cycles = [{"name": "사이클1", "actions": []}]
    srv.engine.conditions = []
    srv.engine.global_sequence = []
    srv.engine.global_cycles = []
    srv.engine.global_monitors = []
    srv.engine.current_cycle_idx = 0
    return srv


def test_조건을_지우면_뒤쪽_트리거가_밀린_번호를_따라간다():
    srv = _server(tempfile.mkdtemp(prefix="ornel_test_ref1_"))
    e = srv.engine
    e.conditions = [
        {"cond_type": "text", "name": "광고창", "texts": ["광고"]},
        {"cond_type": "text", "name": "체력낮음", "texts": ["HP"]},
        {"cond_type": "text", "name": "보스등장", "texts": ["BOSS"]},
    ]
    e.actions = {"a1": {"id": "a1", "name": "물약", "type": "single", "coords": [[1, 1]],
                        "retry_enabled": True, "retry_cond_index": 1}}
    e.action_order = ["a1"]
    e.cycles = [{"name": "사냥", "actions": [
        {"action_id": "a1", "interval": 0, "interval_mode": "fixed"},
        {"type": "trigger", "cond_index": 1},   # 체력낮음
        {"type": "trigger", "cond_index": 2},   # 보스등장
    ]}]
    e.global_sequence = [
        {"type": "cycle", "cycle_index": 0},
        {"type": "trigger", "condition_index": 2},                        # 보스등장
        {"type": "trigger", "condition_index": 1, "is_background": True},  # 체력낮음
    ]

    srv.delete_condition(srv.ConditionDeleteRequest(index=0))   # 맨 앞 '광고창'을 지운다

    이름 = lambda i: e.conditions[i]["name"]
    스텝 = [s for s in e.cycles[0]["actions"] if s.get("type") == "trigger"]
    assert [이름(s["cond_index"]) for s in 스텝] == ["체력낮음", "보스등장"]
    순서 = [t for t in e.global_sequence if t.get("type") == "trigger"]
    assert [이름(t["condition_index"]) for t in 순서] == ["보스등장", "체력낮음"]
    assert 이름(e.actions["a1"]["retry_cond_index"]) == "체력낮음"


def test_쓰이고_있던_조건을_지우면_그_트리거는_함께_사라진다():
    """가리킬 조건이 없는 트리거는 엔진이 어차피 건너뛴다(_execute_trigger_block).
    화면에만 남겨두면 "왜 안 걸리지"가 되므로 같이 정리하고, 몇 개인지 알려준다."""
    srv = _server(tempfile.mkdtemp(prefix="ornel_test_ref2_"))
    e = srv.engine
    e.conditions = [{"cond_type": "text", "name": "광고창", "texts": ["광고"]},
                    {"cond_type": "text", "name": "체력낮음", "texts": ["HP"]}]
    e.actions = {"a1": {"id": "a1", "name": "물약", "type": "single", "coords": [[1, 1]],
                        "retry_enabled": True, "retry_cond_index": 0}}
    e.action_order = ["a1"]
    e.cycles = [{"name": "사냥", "actions": [
        {"type": "trigger", "cond_index": 0},   # 지울 조건을 가리킨다
        {"type": "trigger", "cond_index": 1},
    ]}]
    e.global_sequence = [{"type": "trigger", "condition_index": 0}]

    결과 = srv.delete_condition(srv.ConditionDeleteRequest(index=0))

    assert 결과["removed_triggers"] == 2, 결과
    assert 결과["disabled_retries"] == 1, 결과
    남은 = [s for s in e.cycles[0]["actions"] if s.get("type") == "trigger"]
    assert [s["cond_index"] for s in 남은] == [0]
    assert e.conditions[남은[0]["cond_index"]]["name"] == "체력낮음"
    assert e.global_sequence == []
    assert "retry_cond_index" not in e.actions["a1"]
    assert e.actions["a1"]["retry_enabled"] is False


def test_되돌리기가_선택된_사이클도_되돌린다():
    """사이클 추가는 선택을 새 사이클로 옮긴다. 되돌리기가 목록만 되돌리면 선택이
    범위 밖에 남아, F8 좌표 캡처가 액션을 만들고도 어느 사이클에도 붙이지 못한다."""
    srv = _server(tempfile.mkdtemp(prefix="ornel_test_ref3_"))
    e = srv.engine
    e.mark_saved()
    시작_지문 = e.macro_fingerprint()

    srv.add_cycle()
    assert e.current_cycle_idx == 1, "시험 전제가 깨졌다 - 추가하면 새 사이클이 선택돼야 한다"

    srv.undo_action()

    assert 0 <= e.current_cycle_idx < len(e.cycles), \
        f"선택된 사이클이 범위 밖이다: {e.current_cycle_idx}, 사이클 {len(e.cycles)}개"
    assert e._append_action_to_current_cycle("a1"), "F8 캡처가 사이클에 붙지 못한다"
    e.cycles[e.current_cycle_idx]["actions"].clear()
    assert e.macro_fingerprint() == 시작_지문, \
        "내용은 원래대로인데 '저장 안 한 변경'으로 남는다"
