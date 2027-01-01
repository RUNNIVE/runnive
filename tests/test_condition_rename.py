# SPDX-FileCopyrightText: 2026 ORNel
# SPDX-License-Identifier: GPL-3.0-only
"""조건 이름을 바꿔도 연결은 그대로인가 (Step B: 조건 편집 창의 "조건 이름" 칸).

이름은 저장 데이터의 cond.name 그대로이고, 트리거·재시도·전체 실행은 조건을 **번호로** 가리킨다.
그래서 이름만 바꾸면 그 번호와 다른 모든 데이터는 그대로여야 한다. AI 판단 조건의 답을 돌려받는
이름(agent_checkpoint_id)도 이미 있으면 바꾸지 않는다(돌고 있는 에이전트의 답이 엉뚱한 곳으로 가지 않게).
실제 화면이 쓰는 HTTP 길(/api/condition/edit, X-Ornel-Tab: condition)로 확인한다.
"""
import copy
import json
from pathlib import Path

import pytest

from tests.test_condition_library_delete import _server
from tests.test_undo_per_tab_http import _post

FIXTURE = json.loads((Path(__file__).parent / "fixtures" / "condition_library_state.json").read_text(encoding="utf-8"))


def _links(e):
    return copy.deepcopy((e.cycles, e.global_sequence, e.actions, e.global_monitors))


@pytest.mark.parametrize("index", range(len(FIXTURE["conditions"])))
def test_rename_keeps_every_reference_and_other_fields(index):
    srv = _server()
    srv._undo_loose_pending = None
    e = srv.engine
    links, before = _links(e), copy.deepcopy(e.conditions)
    res = _post(srv, "/api/condition/edit", {"index": index, "name": "변경한 이름"}, tab="condition")
    if not FIXTURE["conditions"][index].get("images", True):
        # 찾을 이미지가 없는 고장 난 조건은 서버가 원래부터 저장을 거절한다(이미지를 넣어야 고칠 수 있다).
        # 거절하면 아무것도 바뀌지 않는다.
        assert res["status"] == "error"
        assert e.conditions == before and _links(e) == links
        return
    assert res["status"] == "updated", res
    assert e.conditions[index]["name"] == "변경한 이름"
    # 조건 수·순서·나머지 필드는 그대로, 이름만 바뀐다
    expected = copy.deepcopy(before)
    expected[index]["name"] = "변경한 이름"
    assert e.conditions == expected
    # 트리거(사이클·전체 실행)·재시도·옛 감시가 가리키는 번호는 그대로
    assert _links(e) == links


def test_rename_agent_keeps_checkpoint_id():
    srv = _server()
    e = srv.engine
    assert e.conditions[5]["agent_checkpoint_id"] == "결제 확인"
    _post(srv, "/api/condition/edit", {"index": 5, "name": "결제 끝났나"}, tab="condition")
    assert e.conditions[5]["name"] == "결제 끝났나"
    assert e.conditions[5]["agent_checkpoint_id"] == "결제 확인"


def test_edit_without_name_keeps_existing_name():
    """화면은 이름을 안 바꾸면 name을 보내지 않는다 - 그때 서버는 기존 이름을 둔다."""
    srv = _server()
    e = srv.engine
    _post(srv, "/api/condition/edit", {"index": 2, "var_value": 5}, tab="condition")
    assert e.conditions[2]["name"] == "준비 완료"


def test_rename_is_undoable_in_condition_tab():
    srv = _server()
    srv._undo_loose_pending = None
    before = copy.deepcopy(srv.engine.conditions)
    _post(srv, "/api/condition/edit", {"index": 1, "name": "새 이름"}, tab="condition")
    undone = _post(srv, "/api/engine/undo", {"scope": "condition"}, tab="condition")
    assert undone.get("status") not in ("error", "nothing_to_undo", "conflict"), undone
    assert srv.engine.conditions == before
