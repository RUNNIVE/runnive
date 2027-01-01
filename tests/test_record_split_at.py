# SPDX-FileCopyrightText: 2026 ORNel
# SPDX-License-Identifier: GPL-3.0-only
"""녹화 편집기의 '지운 자리'에서 녹화를 앞뒤 둘로 나누기(MacroEngine.split_record_action_at, 2026-12-15).

클릭·키를 지운 자리는 재생 때 화면이 녹화 때와 달라질 수 있다. 사용자가 그 사이에 기다리기·AI 판단을
넣을 수 있게 녹화를 두 스텝으로 가른다. 약속:
- 앞뒤를 이으면 원래 녹화와 같다(이벤트·대기·클릭 사진). 스텝 뒤 대기는 뒤쪽으로 간다.
- 다른 곳이 같은 녹화를 쓰면 그쪽은 그대로 두고, 이 스텝만 새 두 액션으로 바꾼다.
- 반복 스텝, 드래그 짝 사이, 누른 채인 키 사이는 나누지 않는다(한쪽만 남으면 다르게 돈다).
"""
from macro_core import MacroEngine


def _engine():
    engine = MacroEngine()
    engine.update_status = lambda *_a, **_k: None
    return engine


def _record(engine, buttons, keys=None, name="화면 녹화"):
    n = len(buttons)
    aid = engine._create_action_entry("record", [[10 * i, 20 * i] for i in range(n)])
    engine.actions[aid].update({
        "name": name,
        "buttons": list(buttons),
        "intervals": [0.1 * (i + 1) for i in range(n)],
        "interval_units": ["s"] * n,
        "durations": [50] * n,
        "keys": list(keys or [""] * n),
        "paths": [None] * n,
    })
    return aid


def _step(aid, **extra):
    step = {"action_id": aid, "interval": 2.0, "interval_unit": "s", "interval_mode": "fixed",
            "loop_mode": "once", "loop_count": 1, "memo": "메모"}
    step.update(extra)
    return step


def _cycle(engine, *steps):
    engine.cycles = [{"name": "사이클 1", "actions": list(steps)}]


def test_나누면_앞뒤를_이은_것이_원래_녹화와_같다():
    engine = _engine()
    aid = _record(engine, ["left", "move", "left", "key_tap"], keys=["", "", "", "a"])
    original = {k: list(v) for k, v in engine.actions[aid].items() if isinstance(v, list)}
    _cycle(engine, _step(aid))

    result, refusal = engine.split_record_action_at(0, 0, 2)

    assert refusal is None
    steps = engine.cycles[0]["actions"]
    assert [s["action_id"] for s in steps] == [result["head_id"], result["tail_id"]]
    assert result["head_id"] == aid, "이 스텝만 사용하는 녹화면 앞쪽은 원래 액션에 남는다(액션 목록에 고아가 안 남게)"
    head, tail = engine.actions[aid], engine.actions[result["tail_id"]]
    for field, values in original.items():
        assert head[field] + tail[field] == values, field
    assert tail["name"] == "화면 녹화 (뒤)"
    assert engine.action_order.index(result["tail_id"]) == engine.action_order.index(aid) + 1
    # 스텝 뒤 대기는 뒤쪽 스텝으로 가고, 앞쪽은 기다리지 않고 바로 다음(사이에 넣을 액션)으로 간다.
    assert steps[0]["interval"] == 0.0 and steps[1]["interval"] == 2.0
    assert steps[0]["memo"] == "메모" and "memo" not in steps[1]


def test_다른_곳도_쓰는_녹화는_그대로_두고_이_스텝만_새_두_액션으로():
    engine = _engine()
    aid = _record(engine, ["left", "left", "left"])
    _cycle(engine, _step(aid), _step(aid))
    before = dict(engine.actions[aid])

    result, refusal = engine.split_record_action_at(0, 1, 1)

    assert refusal is None and result["copied"]
    assert engine.actions[aid] == before, "다른 스텝이 사용하는 원래 녹화가 변경됐다"
    ids = [s["action_id"] for s in engine.cycles[0]["actions"]]
    assert ids == [aid, result["head_id"], result["tail_id"]]
    assert engine.actions[result["head_id"]]["name"] == "화면 녹화 (앞)"
    assert len(engine.actions[result["head_id"]]["coords"]) == 1
    assert len(engine.actions[result["tail_id"]]["coords"]) == 2


def test_나눌_수_없는_자리는_까닭을_말하고_아무것도_바꾸지_않는다():
    cases = [
        (["left", "drag", "drag_end", "left"], None, 2, {}, "드래그"),
        (["key_down", "left", "key_up", "left"], ["shift", "", "shift", ""], 1, {}, "누른 채"),
        (["left", "left"], None, 1, {"loop_mode": "count", "loop_count": 3}, "반복"),
        (["left", "left"], None, 1, {"loop_mode": "duration"}, "반복"),
        (["left", "left"], None, 0, {}, "처음이나 끝"),
        (["left", "left"], None, 2, {}, "처음이나 끝"),
    ]
    for buttons, keys, at, extra, word in cases:
        engine = _engine()
        aid = _record(engine, buttons, keys=keys)
        _cycle(engine, _step(aid, **extra))
        snapshot = (repr(engine.actions), repr(engine.cycles), list(engine.action_order))
        result, refusal = engine.split_record_action_at(0, 0, at)
        assert result is None and word in refusal, (buttons, at, refusal)
        assert (repr(engine.actions), repr(engine.cycles), list(engine.action_order)) == snapshot


def test_키를_뗀_뒤의_자리는_나눌_수_있다():
    engine = _engine()
    aid = _record(engine, ["key_down", "left", "key_up", "left"], keys=["left ctrl", "", "ctrl", ""])
    _cycle(engine, _step(aid))
    result, refusal = engine.split_record_action_at(0, 0, 3)
    assert refusal is None and result


def test_클릭_사진은_남은_이벤트가_쓰는_것만_따라간다():
    engine = _engine()
    aid = _record(engine, ["left", "left", "left"])
    action = engine.actions[aid]
    action["click_snaps"] = {engine._click_snap_key("left", *action["coords"][i]): f"pic{i}" for i in range(3)}
    _cycle(engine, _step(aid))
    result, _ = engine.split_record_action_at(0, 0, 1)
    assert list(engine.actions[aid]["click_snaps"].values()) == ["pic0"]
    assert sorted(engine.actions[result["tail_id"]]["click_snaps"].values()) == ["pic1", "pic2"]
    # 같은 자리를 여러 번 누른 녹화(칸마다 열쇠)도 칸 열쇠를 따라간다.
    engine = _engine()
    aid = _record(engine, ["left", "left"])
    engine.actions[aid].update({"click_snap_slots": ["slot:0", "slot:1"],
                                "click_snaps": {"slot:0": "a", "slot:1": "b"}})
    _cycle(engine, _step(aid))
    result, _ = engine.split_record_action_at(0, 0, 1)
    assert engine.actions[aid]["click_snaps"] == {"slot:0": "a"}
    assert engine.actions[result["tail_id"]]["click_snaps"] == {"slot:1": "b"}
    assert engine.actions[result["tail_id"]]["click_snap_slots"] == ["slot:1"]


def test_꺼둔_스텝은_둘_다_꺼진_채로():
    engine = _engine()
    aid = _record(engine, ["left", "left"])
    _cycle(engine, _step(aid, enabled=False))
    engine.split_record_action_at(0, 0, 1)
    assert [s.get("enabled") for s in engine.cycles[0]["actions"]] == [False, False]


def test_서버_길은_되돌리기를_남기고_실행_중에는_막힌다():
    import backend.server as server
    assert "/api/action/split_recording_at" in server.EDIT_LOCKED_PATHS
    source = open(server.__file__, encoding="utf-8").read()
    body = source[source.index("def split_recording_at"):]
    body = body[:body.index("\n@app.")]
    assert "save_snapshot(before)" in body and "_record_review_document_change" in source[
        source.index('@app.post("/api/action/split_recording_at")'):source.index("def split_recording_at")]


# Claude Code (2026-12-22): '자르기'로 나누면 뒤 녹화의 장면 사진이 사라지고 앞 녹화는 입력과 짝이 풀렸다.
def _scene_server(monkeypatch, buttons):
    import copy
    from backend import recording_media, server
    engine = _engine()
    monkeypatch.setattr(server, "engine", engine)
    monkeypatch.setattr(server, "_capture_snapshot", lambda: {"actions": copy.deepcopy(engine.actions)})
    for name in ("save_snapshot", "broadcast_state_update", "broadcast_status"):
        monkeypatch.setattr(server, name, lambda *_a, **_k: None)
    aid = _record(engine, buttons)
    link = ["local", list(range(5, 5 + len(buttons))), recording_media.signature(engine.actions[aid])]
    monkeypatch.setattr(server._scenes, "links", {aid: link})
    monkeypatch.setattr(server._scenes, "history", {})
    monkeypatch.setattr(server._scenes, "at", {})
    server._scenes._keep(aid, recording_media.shape(engine.actions[aid]))
    return server, engine, aid, recording_media.signature


def test_자르면_장면_사진도_앞뒤로_나뉜다(monkeypatch):
    for shared in (False, True):
        server, engine, aid, signature = _scene_server(monkeypatch, ["left", "right", "left"])
        _cycle(engine, *[_step(aid)] * (2 if shared else 1))
        original = {"actions": __import__("copy").deepcopy(engine.actions)}
        result = server.split_recording_at(server.ActionSplitRecordingAtRequest(cycle_index=0, step_index=0, at=1))
        assert result["status"] == "split"
        links = server._scenes.links
        for part, marks in ((result["head_id"], [5]), (result["tail_id"], [6, 7])):
            assert links[part] == ["local", marks, signature(engine.actions[part])]
        engine.actions = original["actions"]              # 되돌리기
        server._scenes.sync_undo(engine.actions)
        assert links[aid][1] == [5, 6, 7] and links[aid][2] == signature(engine.actions[aid])


def test_복제한_녹화도_같은_장면을_본다(monkeypatch):
    server, engine, aid, _ = _scene_server(monkeypatch, ["left", "right"])
    copied = server.duplicate_action(server.ActionDuplicateRequest(action_id=aid))["action_id"]
    assert server._scenes.links[copied] == server._scenes.links[aid]


# Claude Code (2026-12-22): 나누기 네 번째 점검.
def test_꾹_누른_키는_뗀_뒤에_나눌_수_있다():
    """자동 반복으로 key_down이 여러 번 와도 뗌은 하나다 - 뗀 뒤인데도 '누른 채'라며 막았다."""
    engine = _engine()
    aid = _record(engine, ["key_down", "key_down", "key_down", "key_up", "left", "left"], keys=["down"] * 4 + ["", ""])
    _cycle(engine, _step(aid))
    assert engine.split_record_action_at(0, 0, 2)[0] is None
    result, refusal = engine.split_record_action_at(0, 0, 5)
    assert refusal is None and result


def test_성공_확인은_뒤쪽에만_남는다():
    """앞쪽에도 남으면 아직 나올 수 없는 결과를 기다리다 앞쪽 클릭을 되풀이한다('보내기'가 네 번 나갔다)."""
    for copies in (1, 2):
        engine = _engine()
        engine.conditions = [{"name": "완료", "cond_type": "image"}]
        aid = _record(engine, ["left", "left"])
        engine.actions[aid].update(retry_enabled=True, retry_cond_index=0, retry_max=3, retry_timeout=0)
        _cycle(engine, *[_step(aid)] * copies)
        result, _ = engine.split_record_action_at(0, 0, 1)
        head, tail = engine.actions[result["head_id"]], engine.actions[result["tail_id"]]
        assert result["retry_moved"] and not any(k.startswith("retry_") for k in head)
        assert tail["retry_enabled"] and tail["retry_cond_index"] == 0 and tail["retry_max"] == 3
        ran = []
        engine._execute_single_action = lambda action: ran.append(action["id"])
        engine._wait_for_retry_success = lambda *_a: False
        engine.is_running = True
        engine._run_action_with_retry(head)
        assert ran == [head["id"]]


def test_앞쪽에서_한영을_바꿨으면_뒤쪽은_바뀐_상태로_시작한다():
    cases = [
        (["key_tap", "key_tap", "key_tap", "left", "key_tap"], ["a", "hangul", "b", "", "c"], 4, True),
        (["key_tap", "key_tap", "key_tap", "left", "key_tap"], ["a", "right alt", "hangul", "", "c"], 4, False),
        (["key_down", "key_down", "key_up", "left", "key_tap"], ["hangul"] * 3 + ["", "c"], 4, True),
        (["key_tap", "left", "key_tap", "key_tap"], ["a", "", "hangul", "c"], 2, False),
    ]
    for buttons, keys, at, expected in cases:
        engine = _engine()
        aid = _record(engine, buttons, keys=keys)
        engine.actions[aid]["ime_hangul"] = False
        _cycle(engine, _step(aid))
        result, _ = engine.split_record_action_at(0, 0, at)
        assert engine.actions[result["head_id"]]["ime_hangul"] is False
        assert engine.actions[result["tail_id"]]["ime_hangul"] is expected, (keys, at)
    engine = _engine()                                   # 상태를 모르는 녹화는 계속 모른다
    aid = _record(engine, ["key_tap", "left"], keys=["hangul", ""])
    _cycle(engine, _step(aid))
    result, _ = engine.split_record_action_at(0, 0, 1)
    assert "ime_hangul" not in engine.actions[result["tail_id"]]


def test_동작으로_분할해도_되돌릴_수_없음_표시는_남고_성공_확인이_빠지면_알린다():
    engine = _engine()
    aid = _record(engine, ["left", "right"])
    engine.actions[aid].update(irreversible=True, retry_enabled=True, retry_cond_index=0)
    _cycle(engine, _step(aid))
    result = engine.split_record_action(0, 0)
    children = [engine.actions[s["action_id"]] for s in engine.cycles[0]["actions"] if "action_id" in s]
    assert children and all(child["irreversible"] is True for child in children)
    assert "성공 확인" in result["dropped"]


def test_줄_번호로_순서를_정한_사이클에서는_나누지_않는다():
    """order="1-2-1"은 줄 번호다. 줄이 하나 늘면 2번이 '뒤 녹화'가 되어 다음 액션이 조용히 빠졌다(2026-12-22)."""
    for split in (lambda e: e.split_record_action_at(0, 0, 1)[0], lambda e: e.split_record_action(0, 0)):
        engine = _engine()
        a, b = _record(engine, ["left", "key_tap"], keys=["", "a"]), _record(engine, ["left"], name="다음")
        _cycle(engine, _step(a), _step(b))
        engine.cycles[0]["action_order_str"] = "1-2-1"
        assert not split(engine)
        assert [s["action_id"] for s in engine.cycles[0]["actions"]] == [a, b] and set(engine.actions) == {a, b}
        engine.cycles[0]["action_order_str"] = " "           # 비어 있으면 위에서 아래로 - 나눌 수 있다
        assert split(engine)
    assert "order=" in engine.CUSTOM_ORDER_REFUSAL
