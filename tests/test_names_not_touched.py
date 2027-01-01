# SPDX-FileCopyrightText: 2026 ORNel
# SPDX-License-Identifier: GPL-3.0-only
"""사용자가 정한 이름은 다른 사이클·액션을 바꾸지 않는다 / 새 액션의 기본 이름은 사람 말이다(2026-11-07 실제 앱 확인).

실제 앱에서 본 것:
  - 두 번째 사이클 이름을 첫 사이클과 같은 '로그인'으로 바꾸자 **첫 사이클이 '로그인 1'**이 됐다(손대지 않은 것).
  - 액션도 같았다('좌클릭' → '좌클릭 1'). '붙여넣기 1'만 있어도 비어 있는 '붙여넣기'를 쓸 수 없었다('붙여넣기 2').
  - 붙여넣기·알림·명령·웹·텍스트 가공 등 12종은 기본 이름이 'PASTE'·'RUN_COMMAND' 같은 영어 내부 이름이었다.
  - 사이클 단계 설정 창 맨 위에 그 12종은 내부 고유번호(UUID)가 보였다.
"""
import os
import re

import pytest

from macro_core import DEFAULT_ACTION_NAMES, MacroEngine

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


@pytest.fixture
def server(monkeypatch):
    import backend.server as server
    engine = MacroEngine(update_status_callback=lambda message: None)
    monkeypatch.setattr(server, "engine", engine)
    monkeypatch.setattr(server, "save_snapshot", lambda *a, **k: None)
    monkeypatch.setattr(server, "broadcast_state_update", lambda *a, **k: None)
    monkeypatch.setattr(server, "broadcast_status", lambda *a, **k: None)
    return server


def _names(server):
    return [server.engine.actions[aid]["name"] for aid in server.engine.action_order]


def test_사이클_이름을_같게_바꿔도_다른_사이클은_그대로다(server):
    server.engine.cycles[0]["name"] = "로그인"
    assert server.add_cycle()["status"] == "added"
    res = server.edit_cycle(server.CycleEditRequest(cycle_index=1, name="로그인"))
    assert res["status"] == "updated", res
    assert [c["name"] for c in server.engine.cycles] == ["로그인", "로그인 2"]


def test_액션_이름을_같게_바꿔도_다른_액션은_그대로다(server):
    for _ in range(2):
        server.create_notify(server.NotifyCreateRequest(cycle_index=0, message="끝"))
    first, second = server.engine.action_order
    server.edit_action(server.ActionEditRequest(action_id=first, name="물약 먹기"))
    server.edit_action(server.ActionEditRequest(action_id=second, name="물약 먹기"))
    assert server.engine.actions[first]["name"] == "물약 먹기"
    assert server.engine.actions[second]["name"] == "물약 먹기 2"
    # 이름을 그대로 두고 저장해도(자기 자신과는 겹치지 않는다) 번호가 붙지 않는다
    server.edit_action(server.ActionEditRequest(action_id=first, name="물약 먹기"))
    assert server.engine.actions[first]["name"] == "물약 먹기"


def test_비어_있는_이름은_적은_그대로_쓴다(server):
    for _ in range(2):
        server.create_notify(server.NotifyCreateRequest(cycle_index=0, message="끝"))
    first, second = server.engine.action_order
    server.edit_action(server.ActionEditRequest(action_id=first, name="붙여넣기 1"))
    server.edit_action(server.ActionEditRequest(action_id=second, name="붙여넣기"))
    assert _names(server) == ["붙여넣기 1", "붙여넣기"]


def test_만들_때_적은_이름도_있는_액션을_바꾸지_않는다(server):
    server.create_paste(server.PasteCreateRequest(cycle_index=0, text="a", name="인사"))
    server.create_paste(server.PasteCreateRequest(cycle_index=0, text="b", name="인사"))
    assert _names(server) == ["인사", "인사 2"]


def test_사이클을_지운_뒤_더해도_있는_사이클_이름을_바꾸지_않는다(server):
    for _ in range(2):
        server.add_cycle()
    assert [c["name"] for c in server.engine.cycles] == ["사이클 1", "사이클 2", "사이클 3"]
    server.delete_cycle(server.CycleIndexRequest(cycle_index=1))
    server.add_cycle()
    assert [c["name"] for c in server.engine.cycles] == ["사이클 1", "사이클 3", "사이클 4"]


def test_엔진이_실행하는_모든_종류에_사람_말_기본_이름이_있다():
    """종류 목록은 손으로 베끼지 않고 엔진의 실행 분기에서 읽는다(test_action_descriptions_cover_engine.js와 같은 방법)."""
    src = open(os.path.join(ROOT, "macro_core.py"), encoding="utf-8").read()
    body = src[src.index("def _execute_single_action"):src.index("def _dry_run_simulate_action")]
    kinds = set(re.findall(r'atype\s*==\s*"([a-z_]+)"', body))
    for group in re.findall(r"atype\s+in\s*\(([^)]*)\)", body):
        kinds |= set(re.findall(r'"([a-z_]+)"', group))
    assert len(kinds) >= 20, kinds
    missing = sorted(k for k in kinds if k not in DEFAULT_ACTION_NAMES)
    assert not missing, "기본 이름이 없는 종류(영어 내부 이름이 이름이 된다): " + ", ".join(missing)
    engine = MacroEngine(update_status_callback=lambda message: None)
    for kind in sorted(kinds):
        aid = engine._create_action_entry(kind, [])
        name = engine.actions[aid]["name"]
        assert re.search(r"[가-힣]", name) and kind.upper() not in name, (kind, name)


def test_단계_설정_창은_고유번호_대신_이름과_종류를_보인다():
    js = open(os.path.join(ROOT, "frontend", "main.js"), encoding="utf-8").read()
    start = js.index("    openCycleStepModal(")
    body = js[start:js.index("\n    }\n", start)]
    assert "cycle-step-action-name" in body and "describeAction(action)" in body
    assert "|| step.action_id" not in body


def test_클릭_편집_창도_액션_목록과_같은_종류_이름을_쓴다():
    """예전 표에는 휠 클릭(middle)이 없어 편집 창 맨 위에 'middle'이 그대로 보였다."""
    js = open(os.path.join(ROOT, "frontend", "main.js"), encoding="utf-8").read()
    start = js.index("    async openEditActionModal(")
    body = js[start:js.index("\n    async ", start + 10)]
    assert "getElementById('edit-action-type').innerText = this.describeAction(action).typeLabel" in body
