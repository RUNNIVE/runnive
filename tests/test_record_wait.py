# SPDX-FileCopyrightText: 2026 ORNel
# SPDX-License-Identifier: GPL-3.0-only
import copy
import pytest
from tests.test_record_split_at import _engine, _record, _cycle, _step


@pytest.mark.parametrize("at", [0, 1])
def test_condition_and_wait_before_selected_input(monkeypatch, at):
    from backend import server
    engine = _engine()
    monkeypatch.setattr(server, "engine", engine)
    history = []
    monkeypatch.setattr(server, "save_snapshot", lambda state=None: history.append(state))
    monkeypatch.setattr(server, "broadcast_state_update", lambda: None)
    monkeypatch.setattr(server, "broadcast_status", lambda *_: None)
    monkeypatch.setattr(server, "_stamp_image_scale", lambda *_: None)
    aid = _record(engine, ["left", "right"])
    _cycle(engine, _step(aid), _step(aid))
    target = dict(opened_seq=server._OPENED_SEQ[0], macro_fingerprint=engine.macro_fingerprint(),
                  cycle_index=0, step_index=1, action_id=aid, at=at)
    def submit(target, images):
        return server.add_condition(server.ConditionAddRequest(cond_type="image", images=images,
                                                               record_wait=target))
    from backend import recording_media
    monkeypatch.setattr(server._scenes, 'links', {aid:['local', [8,9], recording_media.signature(engine.actions[aid])]})
    monkeypatch.setattr(server._scenes, 'history', {})
    initial = copy.deepcopy((engine.actions, engine.cycles, engine.conditions))
    for invalid in [dict(target, step_index=5), dict(target, at=2), dict(target, opened_seq=-10)]:
        assert submit(invalid, ["live"])["status"] != "added"
    assert submit(target, [])["status"] != "added"
    assert initial == (engine.actions, engine.cycles, engine.conditions)
    # 줄 번호로 순서를 정한 사이클에는 넣지 않는다 - 녹화 앞에 넣기만 해도(at=0) 번호가 밀린다.
    engine.cycles[0]["action_order_str"] = "2-1"
    refused = submit(dict(target, macro_fingerprint=engine.macro_fingerprint()), ["live"])
    assert refused["status"] == "error" and "order=" in refused["message"] and not engine.conditions
    del engine.cycles[0]["action_order_str"]
    assert not history
    assert submit(target, ["live"])["status"] == "added"
    steps = engine.cycles[0]["actions"]
    assert steps[0]["action_id"] == aid
    assert steps[1+at]["type"] == "trigger" and steps[1+at]["cond_index"] == 0
    assert steps[2+at] == {"type":"trigger_end"}
    assert engine.actions[steps[3+at]["action_id"]]["buttons"] == ["left", "right"][at:]
    assert server._scenes.links[steps[3+at]["action_id"]][1] == [8,9][at:]
    assert len(history) == 1 and history[0]["cycles"] == initial[1]
    assert engine.conditions[0]["images"] == ["live"]
    assert "record_wait" not in engine.conditions[0]
    assert submit(target, ["live"])["status"] != "added"


def test_waits_follow_the_row_repeat_and_enabled_settings(monkeypatch):
    from backend import server
    engine = _engine()
    monkeypatch.setattr(server, "engine", engine)
    monkeypatch.setattr(server, "save_snapshot", lambda state=None: None)
    monkeypatch.setattr(server, "broadcast_state_update", lambda: None)
    monkeypatch.setattr(server, "broadcast_status", lambda *_: None)
    monkeypatch.setattr(server, "_stamp_image_scale", lambda *_: None)
    aid = _record(engine, ["left", "right"])
    def submit(at):
        target = dict(opened_seq=server._OPENED_SEQ[0], macro_fingerprint=engine.macro_fingerprint(),
                      cycle_index=0, step_index=0, action_id=aid, at=at)
        return server.add_condition(server.ConditionAddRequest(cond_type="image", images=["live"], record_wait=target))
    # 되풀이하는 줄 앞에 넣은 대기는 첫 바퀴만 기다린다 - 첫 입력도 다른 자리와 같은 까닭으로 거절한다.
    for repeat in (dict(loop_mode="count", loop_count=3), dict(loop_mode="duration", loop_duration=5)):
        _cycle(engine, _step(aid, **repeat))
        before = copy.deepcopy(engine.cycles)
        first, second = submit(0), submit(1)
        assert first["status"] == "error" and first["message"] == second["message"]
        assert engine.cycles == before and not engine.conditions
    # 꺼 둔 녹화에 넣은 대기는 함께 꺼진다 - 켜진 채면 건너뛴 녹화 앞에서 그림을 끝없이 기다린다.
    _cycle(engine, _step(aid, enabled=False))
    assert submit(0)["status"] == "added"
    assert [s.get("enabled") for s in engine.cycles[0]["actions"] if s.get("type") != "trigger_end"] == [False, False]
