# SPDX-FileCopyrightText: 2026 ORNel
# SPDX-License-Identifier: GPL-3.0-only
"""이미 허락한 매크로 실행을 사용자가 목록으로 보고, 나중에 거둘 수 있어야 한다.

승인 창(agent_run_approvals의 pending/answer)은 그 순간 한 번 묻고 끝이라, 사용자가
"내가 예전에 뭘 허락해 뒀지"를 나중에 되돌아볼 방법이 없었다. 이 목록·철회 엔드포인트가
그 자리를 채운다 - 설정 화면의 "허락한 매크로 실행" 섹션이 읽는 것이 바로 이것이다.

철회 POST는 실행 승인 자체와 같은 이유로 앱 창(Origin)에서만 눌러야 한다.

`_not_desktop_window`는 request.headers.get("origin")만 본다. 그래서 실제 HTTP·uvicorn을
띄우지 않고 엔드포인트 함수를 직접 부른다 - 진짜 서버를 띄우면 startup_event가 끌 수 없는
60초 주기 자동저장 스레드를 하나 더 남기는데, 그게 다른 시험이 잠깐 바꿔치기해 둔 engine을
건드려 실제로 무관한 시험을 실패시킨 적이 있다.

실제 입력은 내지 않는다. 실제 저장 폴더도 쓰지 않는다.
"""
import json
import os
import sys
import tempfile
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)


class _FakeRequest:
    def __init__(self, origin=None):
        self.headers = {"origin": origin} if origin is not None else {}


def _setup(tmpdir):
    os.environ["ORNEL_DATA_DIR"] = tmpdir
    import backend.server as srv
    from backend.agent_run_approvals import AgentRunApprovalStore
    # 시험끼리 파일을 공유하지 않도록 격리한다(startup_event는 이 저장소를 안 건드린다).
    srv.agent_run_approvals = AgentRunApprovalStore(
        os.path.join(tmpdir, "agent_run_approvals.json"))
    return srv


def _as_dict(response):
    if hasattr(response, "body"):
        return json.loads(bytes(response.body).decode("utf-8"))
    return response


def test_허락_목록에_화면이_읽는_필드가_전부_있다():
    """main.js의 renderRunApprovals는 macro, connection, approved_at, fingerprint,
    summary.{cycle_count,action_count,action_types,launch_paths}를 읽는다."""
    srv = _setup(tempfile.mkdtemp(prefix="ornel_test_appmgmt1_"))
    summary = {"cycle_count": 1, "cycles": ["결제확인"], "action_count": 2,
               "action_types": {"single": 2}, "condition_count": 0,
               "launch_paths": ["C:\\pay.exe"], "has_keyboard": False}
    요청 = srv.agent_run_approvals.request(
        "결제.json", "fp-abc123", connection="codex-1", summary=summary)
    srv.agent_run_approvals.answer(요청["request_id"], True)

    body = srv.local_list_agent_run_approvals()

    assert len(body["approvals"]) == 1
    item = body["approvals"][0]
    assert item["macro"] == "결제.json"
    assert item["fingerprint"] == "fp-abc123"
    assert item["connection"] == "codex-1"
    assert item["approved_at"] > 0
    assert item["summary"]["action_types"] == {"single": 2}
    assert item["summary"]["launch_paths"] == ["C:\\pay.exe"]


def test_토큰_없이_바깥에서_철회를_부르면_403으로_막힌다():
    srv = _setup(tempfile.mkdtemp(prefix="ornel_test_appmgmt2_"))
    요청 = srv.agent_run_approvals.request("결제.json", "fp-1", connection="codex-1", summary={})
    srv.agent_run_approvals.answer(요청["request_id"], True)

    result = srv.local_revoke_agent_run_approval(
        srv.AgentRunApprovalRevokeRequest(macro="결제.json", fingerprint="fp-1"),
        _FakeRequest(origin=None))

    assert result.status_code == 403, result.body
    assert srv.agent_run_approvals.is_approved("결제.json", "fp-1"), \
        "차단됐어야 하는데 승인이 삭제됐다"


def test_앱_화면에서_철회하면_목록에서_사라진다():
    srv = _setup(tempfile.mkdtemp(prefix="ornel_test_appmgmt3_"))
    요청 = srv.agent_run_approvals.request("결제.json", "fp-1", connection="codex-1", summary={})
    srv.agent_run_approvals.answer(요청["request_id"], True)
    assert srv.agent_run_approvals.is_approved("결제.json", "fp-1")

    result = srv.local_revoke_agent_run_approval(
        srv.AgentRunApprovalRevokeRequest(macro="결제.json", fingerprint="fp-1"),
        _FakeRequest(origin="http://127.0.0.1:8000"))

    assert result == {"status": "revoked", "removed": 1}, result
    assert not srv.agent_run_approvals.is_approved("결제.json", "fp-1")
    assert srv.local_list_agent_run_approvals()["approvals"] == []


def test_철회_후_다시_실행하려면_새로_허락해야_한다():
    """철회가 실제로 실행 게이트에 영향을 주는지 - 목록에서 지우는 것으로 끝나면
    화면과 실제 동작이 따로 놀 수 있다."""
    from macro_core import MacroEngine
    from backend.agent_runtime import AgentRuntime

    tmpdir = tempfile.mkdtemp(prefix="ornel_test_appmgmt4_")
    srv = _setup(tmpdir)
    # broadcast_*는 가짜로 바꾸지 않는다(test_agent_run_approval.py와 같은 이유 -
    # 모듈이 한 번만 import되므로 여기서 바꿔치우면 뒤에 도는 다른 시험까지 영향받는다).
    # 실제 broadcast는 연결된 WebSocket이 없어도 안전하다.

    clicks = []
    macro = {
        "actions": {"a": {"id": "a", "name": "클릭", "type": "single", "coords": [[1, 1]]}},
        "action_order": ["a"],
        "cycles": [{"name": "C", "actions": [{"action_id": "a", "interval": 0,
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
    with open(os.path.join(saves, "결제.json"), "w", encoding="utf-8") as f:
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

    token = srv._agent_connection_context.set("codex-1")
    try:
        결과1 = _as_dict(srv.agent_start_run(srv.AgentRunRequest(macro="결제.json", wait=False)))
        assert 결과1.get("code") == "user_approval_required", 결과1

        요청 = srv.agent_run_approvals.pending()
        assert 요청 is not None
        지문 = 요청["fingerprint"]
        srv.agent_run_approvals.answer(요청["request_id"], True)

        결과2 = _as_dict(srv.agent_start_run(srv.AgentRunRequest(macro="결제.json", wait=False)))
        assert 결과2.get("status") == "running", 결과2
    finally:
        srv._agent_connection_context.reset(token)
    time.sleep(0.4)
    assert clicks, "승인 후에도 실행되지 않았다"
    # 실행을 확실히 멈춰 둔다 - 안 그러면 뒤 단계에서 클릭을 비워도 이 실행이
    # 계속 쌓아서, "철회가 안 먹혔다"는 오판을 만든다.
    srv.agent_runtime.stop_active()
    time.sleep(0.3)

    # 화면의 철회 버튼과 같은 경로(Origin 있음)로 철회한다.
    result = srv.local_revoke_agent_run_approval(
        srv.AgentRunApprovalRevokeRequest(macro="결제.json", fingerprint=지문),
        _FakeRequest(origin="http://127.0.0.1:8000"))
    assert result == {"status": "revoked", "removed": 1}, result

    clicks.clear()
    token = srv._agent_connection_context.set("codex-1")
    try:
        결과3 = _as_dict(srv.agent_start_run(srv.AgentRunRequest(macro="결제.json", wait=False)))
    finally:
        srv._agent_connection_context.reset(token)
    assert 결과3.get("code") == "user_approval_required", \
        f"철회했는데도 다시 확인 없이 실행됐다: {결과3}"
    time.sleep(0.4)
    assert clicks == [], f"철회 후 확인 없이 실제 입력이 나갔다: {clicks}"
    try:
        srv.agent_runtime.stop_active()
    except Exception:
        pass


# ── 허락을 거둔다는 것이 정말 거두는 것인가 ──────────────────────────────
def _store(prefix):
    from backend.agent_run_approvals import AgentRunApprovalStore
    return AgentRunApprovalStore(
        os.path.join(tempfile.mkdtemp(prefix=prefix), "approvals.json"))


def test_철회하면_아직_안_쓴_일회용_허락도_같이_거둔다():
    """**실측으로 잡은 구멍.** 셸을 태우는 매크로는 실행할 때마다 확인을 받는데, 그
    "한 번 쓸 허락"은 파일이 아니라 메모리에만 있어 허락 목록에 안 나온다. 그래서
    사용자는 그것을 볼 수도, 지울 수도 없었다. 철회가 파일만 지우는 바람에 "이 매크로
    허락을 거뒀다"고 믿는 상태에서 셸 명령이 한 번 더 통과했다."""
    store = _store("ornel_test_revoke_onetime_")
    req = store.request("결제매크로", "FP1", connection="claude", summary={},
                        confirmation_required=True)
    store.answer(req["request_id"], True)

    store.revoke("결제매크로")
    assert store.consume_one_time_approval("결제매크로", "FP1") is False


def test_지문을_짚어_철회해도_그_지문의_일회용_허락만_사라진다():
    """전부 지우는 것으로 때우면 다른 버전의 허락까지 말없이 사라진다."""
    store = _store("ornel_test_revoke_onetime2_")
    for fp in ("FP1", "FP2"):
        req = store.request("결제매크로", fp, connection="claude", summary={},
                            confirmation_required=True)
        store.answer(req["request_id"], True)

    store.revoke("결제매크로", "FP1")
    assert store.consume_one_time_approval("결제매크로", "FP1") is False
    assert store.consume_one_time_approval("결제매크로", "FP2") is True


def test_일회용_허락은_시간이_지나면_못_쓴다():
    """규칙은 "실행할 때마다 사람이 확인한다"인데, 허락만 시간 제한이 없었다. 사흘 전에
    누른 확인으로 지금 셸이 도는 것은 그 규칙을 지킨 것이 아니다. 물어보는 요청 쪽은
    이미 10분이면 사라진다 - 같은 시계를 쓴다."""
    store = _store("ornel_test_onetime_ttl_")
    req = store.request("결제매크로", "FP1", connection="claude", summary={},
                        confirmation_required=True)
    store.answer(req["request_id"], True)

    # 시계를 돌리는 대신 발급 시각을 제한 너머로 밀어 둔다.
    for key in store._one_time_approvals:
        store._one_time_approvals[key] = [
            time.time() - store.ONE_TIME_TTL_SECONDS - 1]
    assert store.consume_one_time_approval("결제매크로", "FP1") is False


# ── 사람이 보고 있는 요청을 밀어내지 않는다 ─────────────────────────────
def test_대기줄이_꽉_차도_보고_있던_요청은_안_밀려난다():
    """**실측으로 잡은 구멍.** 자리를 만들려고 가장 오래된 요청을 버렸는데, 화면에
    보이는 것이 바로 그 가장 오래된 요청이다. AI가 요청을 계속 만들면 사용자가 읽고
    있던 창이 **다른 매크로 내용으로 조용히 바뀌고**, 허락을 눌러도 "요청이 없습니다"가
    됐다. 읽은 것과 허락하는 것이 다를 수 있으면 승인 절차 자체가 의미를 잃는다."""
    from backend.agent_run_approvals import RunApprovalError

    store = _store("ornel_test_queue_full_")
    첫요청 = store.request("맨처음", "FP0", connection="claude", summary={})
    for i in range(1, store.MAX_PENDING):
        store.request(f"매크로{i}", f"FP{i}", connection="claude", summary={})

    # 줄이 꽉 찼다. 새 요청은 거절되어야 하고, 맨 처음 것은 그대로 있어야 한다.
    try:
        store.request("밀어내기", "FPX", connection="claude", summary={})
        raise AssertionError("줄이 꽉 찼는데 새 요청을 받았다")
    except RunApprovalError as exc:
        assert exc.code == "approval_queue_full", exc.code
        assert exc.http_status == 429, exc.http_status

    assert store.pending()["macro"] == "맨처음", store.pending()
    assert store.answer(첫요청["request_id"], True)["status"] == "approved"


def test_대기줄이_꽉_차도_이미_있는_요청을_다시_물으면_그대로_준다():
    """같은 (매크로, 지문)은 새 자리를 쓰지 않는다 - 재시도하는 AI가 자기 요청 때문에
    거절당하면 영영 승인을 못 받는다."""
    store = _store("ornel_test_queue_full2_")
    첫요청 = store.request("맨처음", "FP0", connection="claude", summary={})
    for i in range(1, store.MAX_PENDING):
        store.request(f"매크로{i}", f"FP{i}", connection="claude", summary={})

    다시 = store.request("맨처음", "FP0", connection="claude", summary={})
    assert 다시["request_id"] == 첫요청["request_id"]


# ── 승인 창이 위험한 것을 실제로 보여주는가 ──────────────────────────────
def test_승인_요약이_되돌릴_수_없는_파일_작업을_보여준다():
    """예전에는 "file_op 1개"라고만 보였다. 무엇을 지우는지 모르는 채 허락하게 되면
    승인 창은 형식적인 절차가 된다 - 명령문을 그대로 보여주는 것과 같은 이유다.
    영구 삭제는 휴지통과 전혀 다른 일이므로 그 말도 따로 나와야 한다."""
    from backend.agent_run_approvals import summarize_macro

    summary = summarize_macro({"actions": {
        "a": {"type": "file_op", "op": "delete", "path": "C:/스크린샷", "permanent": True},
        "b": {"type": "file_op", "op": "move", "path": "C:/가", "dest": "D:/나"},
        "c": {"type": "file_op", "op": "exists", "path": "C:/그냥확인"},
    }}, )
    보이는것 = summary["file_ops"]
    assert any("영구 삭제" in x and "C:/스크린샷" in x for x in 보이는것), 보이는것
    assert any("이동" in x and "D:/나" in x for x in 보이는것), 보이는것
    # 읽기만 하는 작업까지 경고로 띄우면 진짜 위험한 줄이 묻힌다.
    assert not any("그냥확인" in x for x in 보이는것), 보이는것


def test_승인_요약이_녹화로_만든_키보드_입력을_놓치지_않는다():
    """AI가 매크로를 만드는 기본 경로가 녹화다. 녹화로 만든 키보드 액션은 종류가
    record이고 키는 그 안에 들어 있어서, 액션 종류만 보면 **거의 모든 키보드 매크로가
    "키보드 없음"으로 보였다.**"""
    from backend.agent_run_approvals import summarize_macro

    녹화 = summarize_macro({"actions": {
        "a": {"type": "record", "buttons": ["key_down", "key_up"], "keys": ["ctrl+a"]}}})
    assert 녹화["has_keyboard"] is True

    붙여넣기 = summarize_macro({"actions": {"a": {"type": "paste", "text": "비밀번호"}}})
    assert 붙여넣기["has_keyboard"] is True

    클릭만 = summarize_macro({"actions": {
        "a": {"type": "record", "buttons": ["left", "left"]}}})
    assert 클릭만["has_keyboard"] is False
