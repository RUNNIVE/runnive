# SPDX-FileCopyrightText: 2026 ORNel
# SPDX-License-Identifier: GPL-3.0-only
"""옛 형식으로 적힌 백그라운드 감시가 **안 돈다는 사실을 말해 주는가**.

지금은 반사 동작("물약 아이콘이 보이면 물약 먹기")을 실행 순서 안의 `watch` 항목으로
둔다 - 화면도 .ams도 그렇게 만든다. 실행할 때 감시 목록은 그 항목들에서만 뽑으므로
(_background_monitors_for_runtime), 옛 파일의 `global_monitors`에만 적힌 감시는 파일에
멀쩡히 남아 있는 채로 **한 번도 안 돈다**. 반사 동작이 조용히 사라진 매크로가 도는 것이다.

자동으로 실행 순서에 합치지는 않는다. 옛 파일이 같은 감시를 양쪽에 적어 두었다면 **두 번
발동**하게 되는데, 물약을 두 번 먹거나 주문을 두 번 넣는 쪽이 안 도는 것보다 나쁘다.
대신 무엇이 안 도는지 알려준다.
"""
import json
import os
import tempfile

from macro_core import MacroEngine


def _파일(data):
    folder = tempfile.mkdtemp(prefix="ornel_legacy_mon_")
    path = os.path.join(folder, "시험.json")
    with open(path, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False)
    return path


def _열기(data):
    engine = MacroEngine()
    말한것 = []
    engine.update_status = lambda m: 말한것.append(str(m))
    engine.load_from_file(_파일(data))
    return engine, 말한것


_조건 = {"cond_type": "variable", "name": "체력낮음", "var_name": "체력",
        "var_operator": "<", "var_value": 30}


def _기본(**parts):
    base = {
        "schema_version": 1,
        "actions": {"a1": {"id": "a1", "name": "클릭", "type": "single",
                           "coords": [[1, 2]]}},
        "action_order": ["a1"],
        "cycles": [{"name": "사이클1", "actions": [{"action_id": "a1"}]}],
        "conditions": [_조건],
        "variables": {"체력": 100}, "variable_initial": {"체력": 100},
        "global_sequence": [{"type": "cycle", "cycle_index": 0}],
        "global_cycles": [], "global_monitors": [],
    }
    base.update(parts)
    return base


def test_옛_형식_감시를_열면_안_돈다고_알려준다():
    engine, 말한것 = _열기(_기본(global_monitors=[
        {"type": "trigger", "cond_index": 0, "is_background": True,
         "name": "물약먹기"}]))
    안내 = [m for m in 말한것 if "실행되지 않습니다" in m]
    assert 안내, 말한것
    assert "물약먹기" in 안내[0], 안내


def test_이름이_없으면_조건_이름으로_부른다():
    engine, 말한것 = _열기(_기본(global_monitors=[
        {"type": "trigger", "cond_index": 0, "is_background": True}]))
    안내 = [m for m in 말한것 if "실행되지 않습니다" in m]
    assert 안내 and "체력낮음" in 안내[0], 안내


def test_지금_형식의_파일에는_아무_말도_안_한다():
    """없는 경고는 없느니만 못하다 - 평범한 파일을 열 때마다 뜨면 아무도 안 읽는다."""
    engine, 말한것 = _열기(_기본(global_sequence=[
        {"type": "cycle", "cycle_index": 0},
        {"type": "trigger", "condition_index": 0, "is_background": True}]))
    assert not [m for m in 말한것 if "실행되지 않습니다" in m], 말한것


def test_양쪽에_다_적힌_감시는_안_돈다고_하지_않는다():
    """실행 순서에 같은 조건의 watch가 이미 있으면 그 감시는 돈다."""
    engine, 말한것 = _열기(_기본(
        global_sequence=[{"type": "cycle", "cycle_index": 0},
                         {"type": "trigger", "condition_index": 0,
                          "is_background": True}],
        global_monitors=[{"type": "trigger", "cond_index": 0,
                          "is_background": True, "name": "물약먹기"}]))
    assert not [m for m in 말한것 if "실행되지 않습니다" in m], 말한것


def test_감시가_아예_없으면_조용하다():
    engine, 말한것 = _열기(_기본())
    assert not [m for m in 말한것 if "실행되지 않습니다" in m], 말한것


def test_파일을_고쳐_쓰지는_않는다():
    """알리기만 한다 - 합치면 같은 반사 동작이 두 번 발동할 수 있다."""
    data = _기본(global_monitors=[
        {"type": "trigger", "cond_index": 0, "is_background": True, "name": "물약먹기"}])
    engine, _말 = _열기(data)
    assert len(engine.global_monitors) == 1
    assert not [i for i in engine.global_sequence if i.get("is_background")]
