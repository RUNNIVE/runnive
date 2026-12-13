# SPDX-FileCopyrightText: 2026 ORNel
# SPDX-License-Identifier: GPL-3.0-only
"""⚙️ 설정 → 📊 AI 활동의 "AI가 저장한 작업 / 저장된 복구 방법" (/api/settings/agent-library).

둘 다 AI 도구로만 읽혀서 사람은 무엇이 저장돼 있는지 볼 수 없었다. 목록은 읽기만 하고,
복구 패치 본문처럼 길고 사람이 읽을 일 없는 것은 싣지 않는다.
"""
import os
import tempfile
import time

from backend.agent_recovery import RecoveryRecipeStore


def test_복구_방법은_최근_것부터_패치_없이_나온다():
    store = RecoveryRecipeStore(os.path.join(tempfile.mkdtemp(prefix="ornel_recipes_"), "r.json"))
    first = store.save(failure_signature="sig-a", workflow_id="a.ams", patch="x", title="옛것")
    time.sleep(0.01)
    store.save(failure_signature="sig-b", workflow_id="b.ams", patch="y", title="새것")
    listed = store.recent(10)
    assert listed["count"] == 2
    assert [r["title"] for r in listed["recipes"]] == ["새것", "옛것"]
    assert all("patch" not in r for r in listed["recipes"])
    assert store.get(first["recipe_id"])["patch"] == "x\n", "목록이 원본을 건드렸습니다"


def test_설정_목록은_작업과_복구_방법을_함께_준다(monkeypatch):
    import backend.server as server

    class FakeWorkflows:
        def find(self, query, limit):
            assert query == ""
            return {"workflows": [{"id": "주문.ams", "name": "주문", "description": "주문서 처리",
                                   "aliases": ["주문 처리해줘"], "input_schema": {"거래처": {}},
                                   "safety": "confirmation_required", "updated_at": 1.0}]}

    store = RecoveryRecipeStore(os.path.join(tempfile.mkdtemp(prefix="ornel_recipes_"), "r.json"))
    store.save(failure_signature="sig", workflow_id="주문.ams", patch="p", title="팝업 닫기")
    monkeypatch.setattr(server, "workflow_store", FakeWorkflows())
    monkeypatch.setattr(server, "recovery_recipe_store", store)

    res = server.local_agent_library()
    (wf,) = res["workflows"]
    assert wf["name"] == "주문" and wf["aliases"] == ["주문 처리해줘"] and wf["inputs"] == ["거래처"]
    assert wf["safety"] == "confirmation_required"
    (recipe,) = res["recipes"]
    assert recipe["title"] == "팝업 닫기" and "patch" not in recipe
    assert "errors" not in res


def test_작업_저장소가_아직_없어도_복구_방법은_보인다(monkeypatch):
    import backend.server as server
    store = RecoveryRecipeStore(os.path.join(tempfile.mkdtemp(prefix="ornel_recipes_"), "r.json"))
    store.save(failure_signature="sig", workflow_id="", patch="p")
    monkeypatch.setattr(server, "workflow_store", None)
    monkeypatch.setattr(server, "recovery_recipe_store", store)
    res = server.local_agent_library()
    assert res["workflows"] == [] and len(res["recipes"]) == 1
