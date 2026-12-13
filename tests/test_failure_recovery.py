# SPDX-FileCopyrightText: 2026 ORNel
# SPDX-License-Identifier: GPL-3.0-only
"""🩹 실패 복구 한 번에 - 실패 카드에서 같은 실패에 저장된 복구 방법을 AI 없이 쓴다.

지키는 것:
  - 같은 지문(같은 실패 이유)·같은 매크로의 복구 방법만 보이고 쓸 수 있다.
  - 미리 보기는 아무것도 바꾸지 않는다. 적용은 저장된 매크로에, 저장 안 한 변경이 없을 때만 - 직전 모습은 🕘.
  - 적용 뒤 첫 실제 실행이 끝까지 돌면 통함 +1, 다시 멈추면 안 통함 +1, 사용자가 세우면 세지 않는다.
"""
import os
import tempfile

import pytest

from backend.agent_recovery import RecoveryRecipeStore
from backend.agent_runtime import AgentRuntime
from backend.agent_workflows import AgentWorkflowStore

SOURCE = ('version 2\ncycle "열기":\n    launch "열기" "notepad.exe"\n    wait 1s\n'
          'sequence repeat 1:\n    run cycle "열기"\n')
PATCH = 'version 2\ncycle "열기":\n    launch "열기" "notepad.exe"\n    wait 3s\n'
WHY = "창 '메모장'을(를) 찾지 못했습니다"


@pytest.fixture
def env(monkeypatch):
    import backend.server as srv
    from macro_core import MacroEngine
    folder = tempfile.mkdtemp(prefix="ornel_recover_")
    with open(os.path.join(folder, "작업.ams"), "w", encoding="utf-8") as handle:
        handle.write(SOURCE)
    snapshots = []
    store = AgentWorkflowStore(folder, os.path.join(folder, "assets"), catalog_path=os.path.join(folder, "c.json"))
    store.before_write = lambda name: snapshots.append(name)
    recipes = RecoveryRecipeStore(os.path.join(folder, "recipes.json"))
    monkeypatch.setattr(srv, "SAVES_DIR", folder)
    monkeypatch.setattr(srv, "SCRIPT_ASSETS_DIR", os.path.join(folder, "assets"), raising=False)
    monkeypatch.setattr(srv, "engine", MacroEngine())
    monkeypatch.setattr(srv, "workflow_store", store)
    monkeypatch.setattr(srv, "recovery_recipe_store", recipes)
    monkeypatch.setattr(srv, "_not_desktop_window", lambda request: None)
    monkeypatch.setattr(srv, "add_recent_file", lambda _name: None)
    monkeypatch.setattr(srv, "_RECIPE_TRIAL", {})
    assert srv.load_macro(srv.SaveRequest(filename="작업.ams"))["status"] == "loaded"
    srv.engine.last_failure = {"why": WHY, "outcome": "매크로 정지", "dry_run": False, "action_name": "메모장 앞으로"}
    signature = AgentRuntime._failure_details(WHY)["signature"]
    recipe = recipes.save(failure_signature=signature, workflow_id="작업.ams", patch=PATCH, title="더 기다리기")
    return srv, folder, recipes, recipe, snapshots


def _file(folder):
    with open(os.path.join(folder, "작업.ams"), encoding="utf-8") as handle:
        return handle.read()


def test_같은_실패의_복구_방법이_보이고_미리보기는_바꾸지_않는다(env):
    srv, folder, recipes, recipe, _snapshots = env
    options = srv.failure_recovery_options()
    assert [r["recipe_id"] for r in options["recipes"]] == [recipe["recipe_id"]]
    assert "patch" not in options["recipes"][0]
    res = srv.failure_recovery(srv.FailureRecoveryRequest(recipe_id=recipe["recipe_id"]), None)
    assert res["status"] == "preview" and res["valid"]
    assert res["summary"]["바뀜"]["사이클"][0]["이름"] == "열기"
    assert _file(folder) == SOURCE


def test_적용하면_저장하고_버전을_남기고_다시_연다(env):
    srv, folder, recipes, recipe, snapshots = env
    res = srv.failure_recovery(srv.FailureRecoveryRequest(recipe_id=recipe["recipe_id"], action="apply"), None)
    assert res["status"] == "applied", res
    assert "3s" in _file(folder) and "1s" not in _file(folder) and snapshots   # 저장 글은 step_wait=3s로 정리된다
    assert srv.engine.last_failure["why"] == WHY                 # 실패 카드는 남아 다음 할 일을 보여 준다
    assert srv._RECIPE_TRIAL["recipe_id"] == recipe["recipe_id"]


def test_다른_실패나_다른_매크로의_복구_방법은_쓰지_않는다(env):
    srv, folder, recipes, _recipe, _snapshots = env
    other = recipes.save(failure_signature="다른지문", workflow_id="작업.ams", patch=PATCH)
    elsewhere = recipes.save(failure_signature=AgentRuntime._failure_details(WHY)["signature"],
                             workflow_id="다른 작업.ams", patch=PATCH + "\n")
    for rid in (other["recipe_id"], elsewhere["recipe_id"]):
        res = srv.failure_recovery(srv.FailureRecoveryRequest(recipe_id=rid, action="apply"), None)
        assert res["code"] == "recipe_mismatch"
    assert _file(folder) == SOURCE


def test_저장_안_한_변경이나_리허설_실패에는_적용하지_않는다(env):
    srv, folder, recipes, recipe, _snapshots = env
    srv.engine.variables["새 변수"] = 1
    srv.engine.cycles.append({"name": "새 사이클", "actions": []})
    res = srv.failure_recovery(srv.FailureRecoveryRequest(recipe_id=recipe["recipe_id"], action="apply"), None)
    assert res["code"] == "unsaved_changes" and _file(folder) == SOURCE
    srv.engine.last_failure = dict(srv.engine.last_failure, dry_run=True)
    assert srv.failure_recovery_options()["recipes"] == []


@pytest.mark.parametrize("ending, stopped_by_user, expected", [
    (None, False, ("success_count", 1)),
    ({"why": WHY, "outcome": "매크로 정지", "dry_run": False}, False, ("failure_count", 1)),
    (None, True, None),
])
def test_적용_뒤_첫_실행의_결과를_성적에_남긴다(env, monkeypatch, ending, stopped_by_user, expected):
    srv, folder, recipes, recipe, _snapshots = env
    srv.failure_recovery(srv.FailureRecoveryRequest(recipe_id=recipe["recipe_id"], action="apply"), None)
    srv._RECIPE_TRIAL["started_at"] = 1000.0
    monkeypatch.setattr(srv, "_USER_STOP_AT", 2000.0 if stopped_by_user else 0.0)
    srv.engine.last_failure = ending
    srv._settle_recipe_trial()
    saved = recipes.get(recipe["recipe_id"], include_patch=False)
    if expected is None:
        assert saved["success_count"] == 0 and saved["failure_count"] == 0
    else:
        assert saved[expected[0]] == expected[1]
    assert srv._RECIPE_TRIAL == {}


def test_적용_뒤_매크로가_바뀌면_그_실행은_성적에_세지_않는다(env):
    """3차 점검 D9: 🩹 적용을 실행 취소하거나 고친 뒤 돌린 결과가 그 복구 방법의 성적으로 남았다."""
    srv, folder, recipes, recipe, _snapshots = env
    srv.failure_recovery(srv.FailureRecoveryRequest(recipe_id=recipe["recipe_id"], action="apply"), None)
    assert srv._RECIPE_TRIAL.get("fingerprint")
    srv.engine.cycles[0]["name"] = "고친 사이클"          # 적용 뒤 바뀜(되돌리기와 같은 효과)
    srv._arm_recipe_trial(False)
    assert srv._RECIPE_TRIAL == {}
    srv._settle_recipe_trial()
    saved = recipes.get(recipe["recipe_id"], include_patch=False)
    assert saved["success_count"] == 0 and saved["failure_count"] == 0


def test_적용한_그대로_돌리면_시작을_적는다(env):
    srv, _folder, _recipes, recipe, _snapshots = env
    srv.failure_recovery(srv.FailureRecoveryRequest(recipe_id=recipe["recipe_id"], action="apply"), None)
    srv._arm_recipe_trial(True)                           # 리허설은 세지 않는다
    assert not srv._RECIPE_TRIAL.get("started_at")
    srv._arm_recipe_trial(False)
    assert srv._RECIPE_TRIAL.get("started_at")


@pytest.mark.parametrize("status, expected", [
    ("succeeded", ("success_count", 1)),
    ("completed", ("success_count", 1)),
    ("completed_unverified", ("success_count", 1)),   # 끝까지는 돌았다(결과 조건 확인 중 오류)
    ("failed", ("failure_count", 1)),
    ("verification_failed", ("failure_count", 1)),
    ("stopped", None),                                 # ■·F10·마우스 움직임 - 복구 방법 탓이 아니다
])
def test_AI가_복구_방법을_쓴_실행도_사람_실행과_같은_규칙으로_센다(env, monkeypatch, status, expected):
    """2026-11-26 디버깅: AI 실행 길만 '사람이 멈춤'·'검증 불가'를 안 통함 +1로 세어, 멀쩡한 복구 방법이
    AI가 고를 때 뒤로 밀렸다(도움말은 '직접 정지한 실행은 세지 않습니다')."""
    srv, _folder, recipes, recipe, _snapshots = env

    class _Metrics:
        def record_run(self, run):
            pass
    monkeypatch.setattr(srv, "agent_metrics_store", _Metrics())
    monkeypatch.setattr(srv, "_record_run_verification", lambda run: None)
    monkeypatch.setattr(srv, "_resume_yielded_watch", lambda: None)
    monkeypatch.setattr(srv, "broadcast_status", lambda *a, **k: None)
    monkeypatch.setattr(srv, "broadcast_state_update", lambda *a, **k: None)
    recipes.note_applied(recipe["recipe_id"], "a" * 64)      # r25: 적용해 만든 내용으로 돈 실행만 센다
    srv._on_agent_lifecycle("finished", {"run_id": "r1", "macro": "작업.ams", "mode": "live", "status": status,
                                         "recovery_recipe_id": recipe["recipe_id"], "initiator": "agent",
                                         "workflow_fingerprint": "a" * 64})
    saved = recipes.get(recipe["recipe_id"], include_patch=False)
    if expected is None:
        assert saved["success_count"] == 0 and saved["failure_count"] == 0
    else:
        assert saved[expected[0]] == expected[1]
