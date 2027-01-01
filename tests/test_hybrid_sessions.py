# SPDX-FileCopyrightText: 2026 ORNel
# SPDX-License-Identifier: GPL-3.0-only
"""AI의 브라우저 행동은 관찰·판단·승인·Trace를 한 세션에 묶는다."""

import json
import os
import tempfile
import threading
from concurrent.futures import TimeoutError as FutureTimeout

from backend.hybrid_sessions import HybridSessionManager, HybridSessionError
from backend.hybrid_trace import TraceStore


class _Browser:
    def __init__(self):
        self.owner = None
        self.calls = []
        self.page_text = "준비"
        self.closed = False

    def observe(self, **_kwargs):
        self.owner = self.owner or threading.get_ident()
        assert threading.get_ident() == self.owner
        return {"url": "https://example.test/", "title": "작업",
                "text": self.page_text,
                "elements": [{"role": "button", "name": "검색", "enabled": True,
                              "visible": True}]}

    def run(self, **kwargs):
        assert threading.get_ident() == self.owner
        self.calls.append(kwargs)
        if kwargs["op"] in {"click", "fill"}:
            self.page_text = "생성 완료"
        return True, "읽은 값" if kwargs["op"] == "read" else None

    def close(self):
        assert self.owner is None or threading.get_ident() == self.owner
        self.closed = True


def _manager(root):
    browser = _Browser()
    traces = TraceStore(os.path.join(root, "traces"))
    return HybridSessionManager(traces, runner_factory=lambda: browser), browser, traces


def test_브라우저_관찰과_행동이_같은_스레드에서_실행되고_trace에_이어진다():
    with tempfile.TemporaryDirectory() as root:
        manager, browser, traces = _manager(root)
        session = manager.start(owner="agent-1")
        before = manager.observe(session["session_id"], owner="agent-1")
        acted = manager.act(session["session_id"], owner="agent-1", op="goto",
                            url="https://example.test/", command_id="goto-1",
                            expected_observation_id=before["observation_id"])
        assert acted["status"] == "completed"
        trace = traces.get(session["trace_id"])
        assert [e["kind"] for e in trace["events"]] == ["observation", "observation", "action"]
        assert trace["events"][-1]["before_id"] == before["observation_id"]
        assert trace["events"][-1]["after_id"] == acted["observation"]["observation_id"]
        manager.stop(session["session_id"], owner="agent-1")
        assert browser.closed
        assert traces.get(session["trace_id"])["status"] == "closed"


def test_로컬_판단과_에이전트_판단을_구분하고_늦은_응답을_거부한다():
    with tempfile.TemporaryDirectory() as root:
        manager, _browser, traces = _manager(root)
        session = manager.start(owner="agent-1")
        sid = session["session_id"]
        observation = manager.observe(sid, owner="agent-1")
        local = manager.decide(
            sid, owner="agent-1", question="끝났나요?", choices=["예", "아니오"],
            rules=[{"field": "text", "contains": "준비", "choice": "아니오"}],
            providers=["rule", "connected_agent"],
            expected_observation_id=observation["observation_id"],
        )
        assert local["choice"] == "아니오" and local["provider"] == "rule"
        pending = manager.decide(
            sid, owner="agent-1", question="끝났나요?", choices=["예", "아니오"],
            providers=["connected_agent"],
            expected_observation_id=observation["observation_id"],
        )
        assert pending["status"] == "attention_required"
        try:
            manager.submit_decision(sid, owner="agent-1", checkpoint_id="old",
                                    choice="예", provider="connected_agent")
        except HybridSessionError as exc:
            assert exc.code == "checkpoint_mismatch"
        else:
            raise AssertionError("늦은 판단이 통과했습니다")
        answered = manager.submit_decision(
            sid, owner="agent-1", checkpoint_id=pending["checkpoint_id"],
            choice="예", provider="connected_agent")
        assert answered["choice"] == "예"
        assert len([e for e in traces.get(session["trace_id"])["events"]
                    if e["kind"] == "decision"]) == 2
        manager.stop(sid, owner="agent-1")


def test_승인이나_최신_관찰이_없으면_클릭하지_않는다():
    with tempfile.TemporaryDirectory() as root:
        manager, browser, _traces = _manager(root)
        session = manager.start(owner="agent-1")
        sid = session["session_id"]
        observation = manager.observe(sid, owner="agent-1")
        for approved, obs_id, code in (
            (False, observation["observation_id"], "approval_required"),
            (True, "stale", "observation_changed"),
        ):
            try:
                manager.act(sid, owner="agent-1", op="click", by="role", role="button",
                            target="검색", approved=approved, command_id="click-1",
                            expected_observation_id=obs_id)
            except HybridSessionError as exc:
                assert exc.code == code
            else:
                raise AssertionError("승인 또는 최신 관찰 없이 클릭했습니다")
        assert not browser.calls
        manager.stop(sid, owner="agent-1")


def test_입력값은_실행하지만_trace에는_참조만_남긴다():
    with tempfile.TemporaryDirectory() as root:
        manager, browser, traces = _manager(root)
        session = manager.start(owner="agent-1")
        sid = session["session_id"]
        before = manager.observe(sid, owner="agent-1")
        result = manager.act(
            sid, owner="agent-1", op="fill", by="label", target="검색어",
            value="never-save-this-value", value_ref="검색어", approved=True,
            command_id="fill-1",
            expected_observation_id=before["observation_id"],
        )
        assert result["status"] == "completed"
        assert browser.calls[0]["value"] == "never-save-this-value"
        encoded = json.dumps(traces.get(session["trace_id"]), ensure_ascii=False)
        assert "never-save-this-value" not in encoded
        assert '"value_ref": "검색어"' in encoded
        manager.stop(sid, owner="agent-1")


def test_같은_명령_id를_재전송해도_클릭은_한_번만_한다():
    with tempfile.TemporaryDirectory() as root:
        manager, browser, _traces = _manager(root)
        session = manager.start(owner="agent-1")
        sid = session["session_id"]
        before = manager.observe(sid, owner="agent-1")
        args = {"owner": "agent-1", "op": "click", "by": "role", "role": "button",
                "target": "검색", "approved": True, "command_id": "click-once",
                "expected_observation_id": before["observation_id"]}
        first = manager.act(sid, **args)
        second = manager.act(sid, **args)
        assert first == second
        assert len(browser.calls) == 1
        try:
            manager.act(sid, **{**args, "target": "다른 버튼"})
        except HybridSessionError as exc:
            assert exc.code == "command_conflict"
        else:
            raise AssertionError("같은 명령 ID에 다른 대상을 묶었습니다")
        manager.stop(sid, owner="agent-1")


def test_사람에게_넘긴_판단을_에이전트가_사람_응답처럼_제출하지_못한다():
    with tempfile.TemporaryDirectory() as root:
        manager, _browser, _traces = _manager(root)
        session = manager.start(owner="agent-1")
        sid = session["session_id"]
        before = manager.observe(sid, owner="agent-1")
        pending = manager.decide(
            sid, owner="agent-1", question="계속할까요?", choices=["계속", "중단"],
            providers=["human"], expected_observation_id=before["observation_id"])
        try:
            manager.submit_decision(sid, owner="agent-1", checkpoint_id=pending["checkpoint_id"],
                                    choice="계속", provider="connected_agent")
        except HybridSessionError as exc:
            assert exc.code == "wrong_provider"
        else:
            raise AssertionError("AI가 사용자 판단을 대신했습니다")
        manager.stop(sid, owner="agent-1")


def test_브라우저_정리가_늦어져도_다시_종료해_trace를_확정할_수_있다():
    class LateFuture:
        calls = 0

        def result(self, timeout=None):
            self.calls += 1
            if self.calls == 1:
                raise FutureTimeout()

    class LateExecutor:
        def __init__(self):
            self.future = LateFuture()
            self.submits = 0
            self.shutdown_calls = 0

        def submit(self, _fn):
            self.submits += 1
            return self.future

        def shutdown(self, **_kwargs):
            self.shutdown_calls += 1

    with tempfile.TemporaryDirectory() as root:
        manager, _browser, traces = _manager(root)
        session = manager.start(owner="agent-1")
        original = manager._active["executor"]
        late = LateExecutor()
        manager._active["executor"] = late
        try:
            try:
                manager.stop(session["session_id"], owner="agent-1")
            except HybridSessionError as exc:
                assert exc.code == "browser_close_pending"
            else:
                raise AssertionError("닫히지 않은 브라우저를 완료로 처리했습니다")
            assert manager.has_active_session()
            assert late.shutdown_calls == 0
            result = manager.stop(session["session_id"], owner="agent-1")
            assert result["status"] == "closed"
            assert late.submits == 1
            assert late.shutdown_calls == 1
            assert traces.get(session["trace_id"])["status"] == "closed"
        finally:
            original.shutdown(wait=False, cancel_futures=True)


def test_관찰_실패는_구조화된_오류로_반환하고_실패한_trace를_완료로_속이지_않는다():
    with tempfile.TemporaryDirectory() as root:
        manager, browser, traces = _manager(root)
        session = manager.start(owner="agent-1")
        def broken_observe():
            raise RuntimeError("DOM 관찰 실패")
        browser.observe = broken_observe
        try:
            manager.observe(session["session_id"], owner="agent-1")
        except HybridSessionError as exc:
            assert exc.code == "observation_failed"
        else:
            raise AssertionError("관찰 오류가 그대로 새어나갔습니다")
        result = manager.stop(session["session_id"], owner="agent-1")
        assert result["status"] == "aborted"
        assert traces.get(session["trace_id"])["status"] == "aborted"


def test_사람_판단이_남아_있는_세션은_완료된_trace로_저장하지_않는다():
    with tempfile.TemporaryDirectory() as root:
        manager, _browser, traces = _manager(root)
        session = manager.start(owner="agent-1")
        before = manager.observe(session["session_id"], owner="agent-1")
        manager.decide(
            session["session_id"], owner="agent-1", question="계속할까요?",
            choices=["계속", "중단"], providers=["human"],
            expected_observation_id=before["observation_id"])
        result = manager.stop(session["session_id"], owner="agent-1")
        assert result["status"] == "aborted"
        assert traces.get(session["trace_id"])["status"] == "aborted"


def test_브라우저_이동은_로컬파일과_비밀값이_담긴_주소를_거부한다():
    base = {"op": "goto", "by": None, "role": None, "target": None,
            "target_ref": None, "value_ref": None, "url_ref": None,
            "into": None, "timeout_seconds": 10}
    for url in ("file:///C:/Users/test/secret.txt", "javascript:alert(1)",
                "http://[broken",
                "https://example.test/token=verysecret"):
        try:
            HybridSessionManager._intent(**{**base, "url": url})
        except HybridSessionError as exc:
            assert exc.code in {"unsafe_url", "unsupported_url"}
        else:
            raise AssertionError(f"민감한 이동 주소가 Trace에 들어갑니다: {url}")
    safe = HybridSessionManager._intent(**{**base, "url": "https://example.test/"})
    assert safe["url"] == "https://example.test/"


def _기다린다(조건, 제한=5.0):
    import time
    끝 = time.monotonic() + 제한
    while time.monotonic() < 끝 and not 조건():
        time.sleep(0.02)
    return 조건()


def test_ai가_종료없이_떠난_세션은_앱을_계속_잠그지_않고_실패로_닫힌다():
    """만료는 그 세션에 다음 요청이 올 때만 확인했다 - 떠난 AI는 다시 오지 않는다.

    활성 세션은 앱의 매크로 실행·편집을 막으므로(같은 브라우저 프로필), 예전에는 재시작 전까지
    앱이 잠겨 있었고 Edge도 열린 채였다. 실측: 한 시간이 지나도 has_active_session() == True.
    """
    with tempfile.TemporaryDirectory() as root:
        manager, browser, traces = _manager(root)
        session = manager.start(owner="agent-1")
        manager.observe(session["session_id"], owner="agent-1")
        manager._active["last_used"] -= manager.ttl_seconds + 1
        manager.has_active_session()
        assert _기다린다(lambda: not manager.has_active_session()), \
            "종료 없이 떠난 세션이 계속 '진행 중'이라 앱이 잠겨 있습니다"
        assert browser.closed, "떠난 세션의 관리형 브라우저가 열린 채입니다"
        assert traces.get(session["trace_id"])["status"] == "aborted", \
            "끝맺지 않은 기록이 성공 Trace로 남았습니다"
        browser.owner = None  # 가짜 브라우저를 새 세션(새 작업 스레드)이 이어 쓴다
        again = manager.start(owner="agent-2")
        manager.stop(again["session_id"], owner="agent-2")


def test_앱의_판단_대기_확인만으로도_떠난_세션을_정리한다():
    """사용자가 아무것도 안 눌러도, 앱이 주기적으로 묻는 판단 대기 확인에서 Edge가 닫혀야 한다."""
    with tempfile.TemporaryDirectory() as root:
        manager, browser, traces = _manager(root)
        session = manager.start(owner="agent-1")
        manager._active["last_used"] -= manager.ttl_seconds + 1
        assert manager.pending_human_decision() is None
        assert _기다린다(lambda: browser.closed), "판단 대기 확인이 떠난 세션을 정리하지 않습니다"
        assert _기다린다(lambda: manager._active is None)
        assert traces.get(session["trace_id"])["status"] == "aborted"


def test_사용중인_세션은_만료_정리하지_않는다():
    """행동이 진행 중이거나 최근에 쓴 세션은 그대로 둔다 - 정리는 떠난 세션에만."""
    with tempfile.TemporaryDirectory() as root:
        manager, browser, _traces = _manager(root)
        session = manager.start(owner="agent-1")
        assert manager.has_active_session() and not browser.closed
        manager._active["last_used"] -= manager.ttl_seconds + 1
        manager._active["busy"] = True
        assert manager.has_active_session() and not browser.closed
        assert manager._active["close_future"] is None
        manager._active["busy"] = False
        manager._active["last_used"] = __import__("time").time()
        manager.stop(session["session_id"], owner="agent-1")


def test_정리와_종료가_겹쳐도_그_뒤_새_세션을_지우지_않는다():
    """떠난 세션 정리가 먼저 끝나고 새 세션이 시작된 뒤, 늦게 온 stop이 새 세션을 지우면 안 된다."""
    with tempfile.TemporaryDirectory() as root:
        manager, _browser, traces = _manager(root)
        old = manager.start(owner="agent-1")
        old_session = manager._active
        manager._active["last_used"] -= manager.ttl_seconds + 1
        manager.has_active_session()
        assert _기다린다(lambda: manager._active is None)
        new = manager.start(owner="agent-2")
        # 늦게 온 stop: 이미 정리된 세션이므로 찾을 수 없다고 답하고, 새 세션은 그대로다
        try:
            manager.stop(old["session_id"], owner="agent-1")
        except HybridSessionError as exc:
            assert exc.code == "session_not_found"
        assert manager._active is not None and manager._active is not old_session
        assert manager.stop(new["session_id"], owner="agent-2")["status"] == "closed"
        assert traces.get(old["trace_id"])["status"] == "aborted"


def test_사람이_제때_답하지_않은_판단은_세션을_멈춰_세우지_않는다():
    """시간이 지난 사람 판단은 앱 화면에서 사라지고, AI는 사람 판단에 답할 수 없다.
    예전에는 그 판단이 계속 '대기 중'으로 남아 관찰·판단·행동이 전부 거절됐다 - 아무도
    풀 수 없는 상태. 늦은 답과 같은 규칙("다시 관찰")을 따른다."""
    with tempfile.TemporaryDirectory() as root:
        manager, _browser, traces = _manager(root)
        session = manager.start(owner="agent-1")
        sid = session["session_id"]
        before = manager.observe(sid, owner="agent-1")
        pending = manager.decide(
            sid, owner="agent-1", question="결제할까요?", choices=["예", "아니오"],
            providers=["human"], expected_observation_id=before["observation_id"])
        # 대기 중에는 여전히 막는다
        try:
            manager.observe(sid, owner="agent-1")
        except HybridSessionError as exc:
            assert exc.code == "decision_pending"
        else:
            raise AssertionError("사용자 판단을 기다리는 동안 AI가 계속 진행했습니다")
        manager._active["pending"]["expires_at"] -= 1000  # 제한 시간이 지남
        assert manager.pending_human_decision() is None
        again = manager.observe(sid, owner="agent-1")
        assert again["observation_id"]
        trace = traces.get(session["trace_id"])
        assert not any(e["kind"] == "decision" for e in trace["events"]), \
            "답이 없었는데 판단이 기록됐습니다"
        # 늦게 온 사람 답은 여전히 거절된다(이미 지난 판단)
        try:
            manager.submit_decision(sid, owner=None, checkpoint_id=pending["checkpoint_id"],
                                    choice="예", provider="human")
        except HybridSessionError as exc:
            assert exc.code == "checkpoint_mismatch"
        else:
            raise AssertionError("지난 판단에 대한 답을 받아들였습니다")
        manager.stop(sid, owner="agent-1")


def test_답_없이_시간이_지난_판단을_그대로_두고_끝내면_실패로_닫힌다():
    with tempfile.TemporaryDirectory() as root:
        manager, _browser, traces = _manager(root)
        session = manager.start(owner="agent-1")
        before = manager.observe(session["session_id"], owner="agent-1")
        manager.decide(
            session["session_id"], owner="agent-1", question="계속할까요?",
            choices=["계속", "중단"], providers=["human"],
            expected_observation_id=before["observation_id"])
        manager._active["pending"]["expires_at"] -= 1000
        assert manager.stop(session["session_id"], owner="agent-1")["status"] == "aborted"
        assert traces.get(session["trace_id"])["status"] == "aborted"
