# SPDX-FileCopyrightText: 2026 ORNel
# SPDX-License-Identifier: GPL-3.0-only
"""🩹 복구 방법의 '통함 N회'는 그 복구 방법을 실제로 적용한 내용으로 돈 실행만 센다(2026-11-28 디버깅 r25).

실측: AI가 이미 허락된 매크로를 돌리면서 recovery_recipe_id만 붙이면, 한 번도 적용하지 않은 복구 방법이
'통함 +1'이 됐다. 작업 칸이 빈 복구 방법은 어느 매크로에든 붙일 수 있어, 세 번 돌리면 사람의 실패 카드에
'통함 3회'로 떴다 - 사람은 그 성적을 보고 복구 방법을 고른다.
"""
import ast
import os
import tempfile

import pytest

from backend.agent_recovery import RecoveryRecipeStore

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


@pytest.fixture
def server(monkeypatch):
    import backend.server as server
    store = RecoveryRecipeStore(os.path.join(tempfile.mkdtemp(prefix="ornel_recipe_"), "r.json"))
    monkeypatch.setattr(server, "recovery_recipe_store", store)
    monkeypatch.setattr(server.agent_metrics_store, "record_run", lambda run: None)
    monkeypatch.setattr(server, "_record_run_verification", lambda run: None)
    monkeypatch.setattr(server, "broadcast_status", lambda *a, **k: None)
    monkeypatch.setattr(server, "broadcast_state_update", lambda *a, **k: None)
    return server


def _finish(server, recipe_id, fingerprint, status="succeeded"):
    server._on_agent_lifecycle("finished", {
        "run_id": "r", "macro": "업무.ams", "mode": "live", "status": status, "initiator": "agent",
        "recovery_recipe_id": recipe_id, "workflow_fingerprint": fingerprint})


def test_적용하지_않은_복구_방법은_실행에_붙여도_성적이_오르지_않는다(server):
    rid = server.recovery_recipe_store.save(failure_signature="sig", workflow_id="", patch="@@ x")["recipe_id"]
    for _ in range(3):
        _finish(server, rid, "f" * 64)
    recipe = server.recovery_recipe_store.get(rid)
    assert (recipe["success_count"], recipe["failure_count"]) == (0, 0), recipe


def test_적용해_만든_내용으로_돈_실행은_센다(server):
    rid = server.recovery_recipe_store.save(failure_signature="sig", workflow_id="업무.ams", patch="@@ x")["recipe_id"]
    server.recovery_recipe_store.note_applied(rid, "a" * 64)
    _finish(server, rid, "a" * 64)
    _finish(server, rid, "a" * 64, status="failed")
    _finish(server, rid, "b" * 64)                  # 그 뒤에 내용이 또 바뀐 실행은 이 복구 방법의 결과가 아니다
    recipe = server.recovery_recipe_store.get(rid)
    assert (recipe["success_count"], recipe["failure_count"]) == (1, 1), recipe


def test_성적을_올리는_자리와_적용하는_자리는_정해진_것뿐이다():
    """성적(mark_result)은 사람 시험(_settle_recipe_trial)이나 '적용한 지문인가'를 본 뒤에만 올리고,
    복구 패치를 쓰는 자리는 모두 적용한 지문을 남긴다. 새 자리가 생기면 실패한다."""
    with open(os.path.join(ROOT, "backend", "server.py"), encoding="utf-8") as handle:
        tree = ast.parse(handle.read())
    marks, applies = [], []
    for fn in ast.walk(tree):
        if not isinstance(fn, (ast.FunctionDef, ast.AsyncFunctionDef)):
            continue
        text = ast.unparse(fn)
        if "recovery_recipe_store.mark_result" in text and fn.name != "_on_agent_lifecycle" or (
                fn.name == "_on_agent_lifecycle" and "recovery_recipe_store.was_applied" not in text):
            marks.append(fn.name)
        if ".patch(" in text and "recipe['patch']" in text and "note_applied" not in text:
            applies.append(fn.name)
    nested = {"perform"}                    # agent_apply_recovery_recipe 안의 perform은 바깥 함수와 함께 본다
    assert set(marks) <= {"_settle_recipe_trial"}, "적용 여부를 안 보고 성적을 올리는 곳: " + ", ".join(marks)
    assert not [name for name in applies if name not in nested], "적용한 지문을 안 남기는 적용 자리: " + ", ".join(applies)
