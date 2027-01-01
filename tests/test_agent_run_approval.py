# SPDX-FileCopyrightText: 2026 ORNel
# SPDX-License-Identifier: GPL-3.0-only
"""연결된 AI가 처음 돌리는 매크로는 사람이 한 번 보고 허락해야 한다.

녹화는 이미 사람 승인을 거쳤지만 **실행**에는 그 문이 없었다. author + run 권한을 가진
연결은 매크로를 스스로 만들어 그 자리에서 돌릴 수 있었고, 그건 사람 확인 없이 마우스와
키보드를 넘겨주는 것과 같다.

실제 입력은 내지 않는다(_execute_single_action을 기록용 가짜로 바꾼다).
실제 저장 폴더도 쓰지 않는다.
"""
import json
import os
import tempfile
import time


def _setup(tmpdir):
    os.environ["ORNEL_DATA_DIR"] = tmpdir
    import backend.server as srv
    from macro_core import MacroEngine
    from backend.agent_runtime import AgentRuntime
    from backend.agent_run_approvals import AgentRunApprovalStore
    from backend.agent_workflows import AgentWorkflowStore
    # broadcast_*는 가짜로 바꾸지 않는다. 모듈이 한 번만 import되므로 여기서 바꿔치우면
    # 뒤에 도는 다른 시험까지 영영 가짜를 쓰게 된다(test_state_revision이 그걸 잡아낸다).
    # 실제 broadcast는 연결된 WebSocket이 없어도 안전하다.
    # 모듈은 한 번만 import되므로 승인 저장소도 시험끼리 공유된다. 앞 시험에서 허락한
    # 것이 뒤 시험으로 새면(내용이 같으면 지문도 같다) 무엇을 확인하는지 알 수 없게 된다.
    srv.agent_run_approvals = AgentRunApprovalStore(
        os.path.join(tmpdir, "agent_run_approvals.json"))

    clicks = []
    macro = {
        "actions": {"a": {"id": "a", "name": "확인 누르기", "type": "single",
                          "coords": [[5, 5]]}},
        "action_order": ["a"],
        "cycles": [{"name": "결제확인", "actions": [{"action_id": "a", "interval": 0.02,
                                                  "interval_mode": "fixed"}]}],
        "conditions": [],
        "global_sequence": [{"type": "cycle", "cycle_index": 0, "interval_mode": "fixed",
                             "interval": 0, "loop_mode": "once", "loop_count": 1}],
        # 전체 반복 방식은 infinite/count/duration 셋뿐이다(화면 드롭다운도 셋).
        # "한 번만"은 count 1회로 적는다 - 예전엔 "once"를 써도 조용히 넘어갔지만
        # 이제 엔진이 모르는 값이라며 실행을 거부한다.
        "global_loop_mode": "count", "global_loop_count": 1,
        "variables": {}, "variable_initial": {},
    }
    saves = os.path.join(tmpdir, "saves")
    os.makedirs(saves, exist_ok=True)
    path = os.path.join(saves, "결제.json")
    with open(path, "w", encoding="utf-8") as f:
        json.dump(macro, f, ensure_ascii=False)

    def make_engine(**kw):
        eng = MacroEngine(**kw)
        eng._execute_single_action = lambda a: clicks.append(a.get("name"))
        return eng

    srv.engine = MacroEngine()
    srv.engine.update_status = lambda m: None
    srv.agent_runtime = AgentRuntime(saves_dir=saves,
                                     script_assets_dir=os.path.join(tmpdir, "assets"),
                                     engine_factory=make_engine)
    srv.workflow_store = AgentWorkflowStore(
        saves, os.path.join(tmpdir, "assets"),
        catalog_path=os.path.join(tmpdir, "agent_workflows.json"),
    )
    return srv, clicks, path, macro


def _as_dict(response):
    if hasattr(response, "body"):
        return json.loads(bytes(response.body).decode("utf-8"))
    return response


def _as_connected_agent(srv, name="codex-1"):
    """연결된 AI가 부른 것처럼 만든다(로컬 마스터 토큰이 아니다)."""
    return srv._agent_connection_context.set(name)


def _stop(srv):
    try:
        srv.agent_runtime.stop_active()
    except Exception:
        pass
    time.sleep(0.3)


def test_연결된_AI가_처음_돌리는_매크로는_사람_확인_전에는_실행되지_않는다():
    srv, clicks, _path, _macro = _setup(tempfile.mkdtemp(prefix="ornel_test_appr1_"))
    token = _as_connected_agent(srv)
    try:
        결과 = _as_dict(srv.agent_start_run(
            srv.AgentRunRequest(macro="결제.json", wait=False)))
    finally:
        srv._agent_connection_context.reset(token)

    assert 결과.get("code") == "user_approval_required", 결과
    time.sleep(0.4)
    assert clicks == [], f"확인도 없이 실제 입력이 나갔다: {clicks}"
    assert srv.agent_run_approvals.pending() is not None, \
        "차단만 하고 사용자에게 질문할 요청을 안 만들면 영영 실행할 수 없다"
    _stop(srv)


def test_승인_창에_무엇을_하는_매크로인지_함께_보인다():
    """이름만 보여주면 승인이 형식적인 절차가 된다."""
    srv, _clicks, _path, _macro = _setup(tempfile.mkdtemp(prefix="ornel_test_appr2_"))
    token = _as_connected_agent(srv)
    try:
        srv.agent_start_run(srv.AgentRunRequest(macro="결제.json", wait=False))
    finally:
        srv._agent_connection_context.reset(token)

    대기 = srv.agent_run_approvals.pending()
    assert 대기 is not None, "사용자에게 질문할 요청이 만들어지지 않았다"
    assert 대기["macro"] == "결제.json"
    assert 대기["connection"] == "codex-1"
    요약 = 대기["summary"]
    assert 요약["cycle_count"] == 1 and 요약["cycles"] == ["결제확인"]
    assert 요약["action_count"] == 1 and 요약["action_types"] == {"single": 1}
    _stop(srv)


def test_사람이_허락하면_그_다음부터_실행된다():
    srv, clicks, _path, _macro = _setup(tempfile.mkdtemp(prefix="ornel_test_appr3_"))
    token = _as_connected_agent(srv)
    try:
        srv.agent_start_run(srv.AgentRunRequest(macro="결제.json", wait=False))
    finally:
        srv._agent_connection_context.reset(token)

    요청 = srv.agent_run_approvals.pending()
    답 = srv.agent_run_approvals.answer(요청["request_id"], True)
    assert 답["status"] == "approved"

    token = _as_connected_agent(srv)
    try:
        결과 = _as_dict(srv.agent_start_run(
            srv.AgentRunRequest(macro="결제.json", wait=False)))
    finally:
        srv._agent_connection_context.reset(token)
    assert 결과.get("status") == "running", 결과
    time.sleep(0.8)
    assert clicks, "승인했는데도 실행되지 않았다"
    _stop(srv)


def test_내용이_바뀌면_허락이_풀린다():
    """이름은 그대로 두고 내용만 바꿔치기하는 것을 막는다."""
    srv, clicks, path, macro = _setup(tempfile.mkdtemp(prefix="ornel_test_appr4_"))
    token = _as_connected_agent(srv)
    try:
        srv.agent_start_run(srv.AgentRunRequest(macro="결제.json", wait=False))
    finally:
        srv._agent_connection_context.reset(token)
    srv.agent_run_approvals.answer(srv.agent_run_approvals.pending()["request_id"], True)
    _stop(srv)

    바뀐 = json.loads(json.dumps(macro))
    바뀐["actions"]["a"]["coords"] = [[9999, 9999]]      # 엉뚱한 곳을 누르게 바꾼다
    with open(path, "w", encoding="utf-8") as f:
        json.dump(바뀐, f, ensure_ascii=False)

    clicks.clear()
    token = _as_connected_agent(srv)
    try:
        결과 = _as_dict(srv.agent_start_run(
            srv.AgentRunRequest(macro="결제.json", wait=False)))
    finally:
        srv._agent_connection_context.reset(token)
    assert 결과.get("code") == "user_approval_required", f"내용이 변경됐는데 실행됐다: {결과}"
    time.sleep(0.4)
    assert clicks == [], f"변경된 내용이 확인 없이 실행됐다: {clicks}"
    _stop(srv)


def test_명령줄_실행도_처음엔_허락을_받고_같은_내용이면_계속_통한다():
    """`--agent workflow-run`(로컬 열쇠)은 예전엔 "사람이 시작한 것"으로 보고 그냥 통과시켰다.
    그런데 Claude Code·Codex는 셸로 그 명령을 마음대로 부를 수 있어, 허락 절차를 통째로 건너뛰는
    길이 됐다(2026-10-16 점검). 앱의 실행 버튼은 이 엔드포인트를 거치지 않으므로 그대로다."""
    srv, clicks, _path, _macro = _setup(tempfile.mkdtemp(prefix="ornel_test_appr5_"))
    결과 = _as_dict(srv.agent_start_run(       # 연결 컨텍스트 = local
        srv.AgentRunRequest(macro="결제.json", wait=False)))
    assert 결과.get("code") == "user_approval_required", 결과
    요청 = srv.agent_run_approvals.pending()
    assert 요청["connection"].startswith("명령줄"), 요청
    srv.agent_run_approvals.answer(요청["request_id"], True)
    for _ in range(2):                         # 한 번 허락하면 같은 내용은 계속 통한다(예약 실행)
        결과 = _as_dict(srv.agent_start_run(srv.AgentRunRequest(macro="결제.json", wait=False)))
        assert 결과.get("status") == "running", 결과
        time.sleep(0.8)
        assert clicks, "승인한 뒤에도 명령줄 실행이 차단됐다"
        _stop(srv)
        clicks.clear()


def test_허락_기록은_앱을_껐다_켜도_남는다():
    """켤 때마다 다시 물으면 사용자는 내용을 안 보고 누르는 데 익숙해진다."""
    from backend.agent_run_approvals import AgentRunApprovalStore
    folder = tempfile.mkdtemp(prefix="ornel_test_appr6_")
    path = os.path.join(folder, "approvals.json")

    store = AgentRunApprovalStore(path)
    assert not os.path.exists(path), "승인하기도 전에 파일이 생겼다"
    요청 = store.request("업무.ams", "fp-1", connection="codex-1", summary={})
    store.answer(요청["request_id"], True)
    assert os.path.exists(path)

    다시켬 = AgentRunApprovalStore(path)
    assert 다시켬.is_approved("업무.ams", "fp-1"), "앱을 껐다 켜니 승인이 사라졌다"
    assert not 다시켬.is_approved("업무.ams", "fp-2"), "다른 내용까지 승인된 것으로 본다"

    assert 다시켬.revoke("업무.ams") == 1
    assert not 다시켬.is_approved("업무.ams", "fp-1"), "거뒀는데도 승인이 남아 있다"


def test_confirmation_required_셸은_AI_실행마다_일회성_승인을_요구한다():
    srv, clicks, _path, _macro = _setup(tempfile.mkdtemp(prefix="ornel_test_shell_appr_"))
    saved = srv.workflow_store.save_simple(
        "셸 안전", [{"do": "shell", "command": "Write-Output ok"}],
        metadata={"safety": "normal"},
    )
    assert saved["metadata"]["safety"] == "confirmation_required"

    token = _as_connected_agent(srv)
    try:
        blocked = _as_dict(srv.agent_start_run(
            srv.AgentRunRequest(macro=saved["id"], wait=False)))
    finally:
        srv._agent_connection_context.reset(token)
    assert blocked.get("code") == "user_approval_required", blocked
    pending = srv.agent_run_approvals.pending()
    assert pending["confirmation_required"] is True
    assert pending["summary"]["safety"] == "confirmation_required"
    approved = srv.agent_run_approvals.answer(pending["request_id"], True)
    assert approved.get("one_time") is True
    assert not srv.agent_run_approvals.is_approved(saved["id"], pending["fingerprint"])

    token = _as_connected_agent(srv)
    try:
        running = _as_dict(srv.agent_start_run(
            srv.AgentRunRequest(macro=saved["id"], wait=False)))
    finally:
        srv._agent_connection_context.reset(token)
    assert running.get("status") == "running", running
    time.sleep(0.5)
    assert clicks, "일회성 승인 뒤에도 셸 매크로가 실행되지 않았다"
    _stop(srv)

    clicks.clear()
    token = _as_connected_agent(srv)
    try:
        blocked_again = _as_dict(srv.agent_start_run(
            srv.AgentRunRequest(macro=saved["id"], wait=False)))
    finally:
        srv._agent_connection_context.reset(token)
    assert blocked_again.get("code") == "user_approval_required", blocked_again
    assert clicks == [], "일회성 승인이 다음 셸 실행까지 남았다"
    _stop(srv)


def _save_macro(saves_dir, name, action):
    """액션 하나짜리 매크로를 저장 폴더에 만든다."""
    macro = {
        "actions": {"a": dict(action, id="a")},
        "action_order": ["a"],
        "cycles": [{"name": "본문", "actions": [{"action_id": "a", "interval": 0.02,
                                               "interval_mode": "fixed"}]}],
        "conditions": [],
        "global_sequence": [{"type": "cycle", "cycle_index": 0, "interval_mode": "fixed",
                             "interval": 0, "loop_mode": "once", "loop_count": 1}],
        "global_loop_mode": "count", "global_loop_count": 1,
        "variables": {}, "variable_initial": {},
    }
    with open(os.path.join(saves_dir, name), "w", encoding="utf-8") as handle:
        json.dump(macro, handle, ensure_ascii=False)
    return name


def _ask(srv, macro_name):
    token = _as_connected_agent(srv)
    try:
        return _as_dict(srv.agent_start_run(
            srv.AgentRunRequest(macro=macro_name, wait=False)))
    finally:
        srv._agent_connection_context.reset(token)


def test_영구_삭제는_셸처럼_AI_실행마다_사람_확인을_받는다():
    """휴지통으로 보내는 삭제는 되돌릴 수 있어서 한 번 허락으로 충분하다. 하지만
    **영구 삭제는 되돌릴 방법이 없다** - 피해의 성격이 셸 명령과 같다. 게다가 지울
    경로가 ${변수}면 허락할 때 본 경로와 실제로 지우는 경로가 다를 수 있어서,
    "한 번 허락하면 그 뒤로 계속"이 특히 위험하다."""
    tmpdir = tempfile.mkdtemp(prefix="ornel_test_permdel_")
    srv, clicks, _path, _macro = _setup(tmpdir)
    saves = os.path.join(tmpdir, "saves")
    이름 = _save_macro(saves, "영구삭제.json", {
        "name": "스크린샷 삭제", "type": "file_op", "op": "delete",
        "path": "C:/임시/스크린샷", "permanent": True})

    assert _ask(srv, 이름).get("code") == "user_approval_required"
    대기 = srv.agent_run_approvals.pending()
    assert 대기["confirmation_required"] is True, 대기
    승인 = srv.agent_run_approvals.answer(대기["request_id"], True)
    assert 승인.get("one_time") is True, 승인
    # 한 번 쓰는 허락이므로 파일에 남지 않아야 한다.
    assert not srv.agent_run_approvals.is_approved(이름, 대기["fingerprint"])

    # 허락 직후 한 번은 돈다.
    assert _ask(srv, 이름).get("status") == "running"
    time.sleep(0.4)
    _stop(srv)

    # 그 다음 실행은 다시 물어봐야 한다.
    assert _ask(srv, 이름).get("code") == "user_approval_required",         "영구 삭제인데 한 번 승인이 다음 실행까지 남았다"
    _stop(srv)


def test_휴지통_삭제는_한_번_허락으로_계속_돈다():
    """되돌릴 수 있는 일까지 매번 물으면 사용자는 내용을 안 보고 누르는 데 익숙해진다 -
    그게 승인 절차가 망가지는 가장 흔한 방식이다."""
    tmpdir = tempfile.mkdtemp(prefix="ornel_test_trashdel_")
    srv, _clicks, _path, _macro = _setup(tmpdir)
    saves = os.path.join(tmpdir, "saves")
    이름 = _save_macro(saves, "휴지통삭제.json", {
        "name": "스크린샷 버리기", "type": "file_op", "op": "delete",
        "path": "C:/임시", "permanent": False})

    assert _ask(srv, 이름).get("code") == "user_approval_required"
    대기 = srv.agent_run_approvals.pending()
    assert 대기["confirmation_required"] is False, 대기
    승인 = srv.agent_run_approvals.answer(대기["request_id"], True)
    assert 승인.get("one_time") is not True, 승인
    assert srv.agent_run_approvals.is_approved(이름, 대기["fingerprint"])

    assert _ask(srv, 이름).get("status") == "running"
    time.sleep(0.4)
    _stop(srv)
    # 두 번째도 묻지 않고 돈다.
    assert _ask(srv, 이름).get("status") == "running"
    time.sleep(0.4)
    _stop(srv)


def test_이름으로_찾아_실행해도_셸매크로는_사람승인을_우회하지_않는다():
    """run_workflow는 run_macro와 같은 저장본을 실행한다. 이름 검색을 거쳤다는
    이유로 승인 문을 건너뛰면 AI가 도구만 바꿔 셸을 바로 실행할 수 있다."""
    srv, clicks, _path, _macro = _setup(tempfile.mkdtemp(prefix="ornel_test_catalog_appr_"))
    saved = srv.workflow_store.save_simple(
        "검색 셸 안전", [{"do": "shell", "command": "Write-Output ok"}],
    )

    token = _as_connected_agent(srv)
    try:
        blocked = _as_dict(srv.agent_run_workflow(
            srv.AgentWorkflowRunRequest(workflow=saved["id"], wait=False)))
    finally:
        srv._agent_connection_context.reset(token)

    assert blocked.get("code") == "user_approval_required", blocked
    time.sleep(0.3)
    assert clicks == [], f"run_workflow가 승인 없이 셸 매크로를 실행했다: {clicks}"
    pending = srv.agent_run_approvals.pending()
    assert pending is not None and pending["confirmation_required"] is True
    _stop(srv)


def test_다른_매크로의_복구방법_id로_실행통계를_오염시킬수없다():
    """실행 대상과 무관한 recipe id를 허용하면 그 실행 결과가 엉뚱한 복구법의
    성공·실패 횟수에 기록되어 이후 추천 순위가 조용히 틀어진다."""
    from backend.agent_recovery import RecoveryRecipeStore

    folder = tempfile.mkdtemp(prefix="ornel_test_recipe_run_")
    srv, _clicks, _path, _macro = _setup(folder)
    previous_store = srv.recovery_recipe_store
    srv.recovery_recipe_store = RecoveryRecipeStore(
        os.path.join(folder, "agent_recovery_recipes.json"))
    try:
        saved = srv.workflow_store.save_simple(
            "복구 대상", [{"do": "key", "key": "a"}],
        )
        recipe = srv.recovery_recipe_store.save(
            failure_signature="sig",
            workflow_id="다른업무.ams",
            patch="cycle placeholder:\n",
        )
        result = _as_dict(srv.agent_run_workflow(srv.AgentWorkflowRunRequest(
            workflow=saved["id"],
            wait=False,
            recovery_recipe_id=recipe["recipe_id"],
        )))
        assert result.get("code") == "recovery_workflow_mismatch", result

        direct_result = _as_dict(srv.agent_start_run(srv.AgentRunRequest(
            macro=saved["id"],
            wait=False,
            recovery_recipe_id=recipe["recipe_id"],
        )))
        assert direct_result.get("code") == "recovery_workflow_mismatch", direct_result
        assert srv.recovery_recipe_store.get(recipe["recipe_id"])["success_count"] == 0
        assert srv.recovery_recipe_store.get(recipe["recipe_id"])["failure_count"] == 0
    finally:
        _stop(srv)
        srv.recovery_recipe_store = previous_store


def test_리허설은_복구방법의_실제성공으로_집계하지않는다():
    """리허설은 마우스·키보드 입력을 내지 않으므로 완료됐더라도 복구법이
    실제 장애를 해결했다고 볼 수 없다. 실제 실행 결과만 성공률에 반영한다."""
    from backend.agent_recovery import RecoveryRecipeStore

    folder = tempfile.mkdtemp(prefix="ornel_test_recipe_rehearsal_")
    srv, _clicks, _path, _macro = _setup(folder)
    previous_store = srv.recovery_recipe_store
    previous_metrics = srv.agent_metrics_store
    srv.recovery_recipe_store = RecoveryRecipeStore(
        os.path.join(folder, "agent_recovery_recipes.json"))

    class _Metrics:
        def record_run(self, _run):
            pass

    srv.agent_metrics_store = _Metrics()
    try:
        recipe = srv.recovery_recipe_store.save(
            failure_signature="sig",
            workflow_id="결제.json",
            patch="cycle placeholder:\n",
        )
        # r25: AI 실행의 성적은 이 복구 방법을 실제로 적용해 만든 내용(지문)으로 돈 실행만 센다.
        srv.recovery_recipe_store.note_applied(recipe["recipe_id"], "a" * 64)
        common = {
            "run_id": "recipe-run",
            "macro": "결제.json",
            "recovery_recipe_id": recipe["recipe_id"],
            "workflow_fingerprint": "a" * 64,
        }

        srv._on_agent_lifecycle(
            "finished", {**common, "mode": "rehearsal", "status": "completed"})
        after_rehearsal = srv.recovery_recipe_store.get(recipe["recipe_id"])
        assert after_rehearsal["success_count"] == 0
        assert after_rehearsal["failure_count"] == 0

        srv._on_agent_lifecycle(
            "finished", {**common, "mode": "live", "status": "completed"})
        srv._on_agent_lifecycle(
            "finished", {**common, "mode": "live", "status": "failed"})
        after_live = srv.recovery_recipe_store.get(recipe["recipe_id"])
        assert after_live["success_count"] == 1
        assert after_live["failure_count"] == 1
    finally:
        _stop(srv)
        srv.recovery_recipe_store = previous_store
        srv.agent_metrics_store = previous_metrics
