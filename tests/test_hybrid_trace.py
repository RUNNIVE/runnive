# SPDX-FileCopyrightText: 2026 ORNel
# SPDX-License-Identifier: GPL-3.0-only
"""의미 Trace는 복원 가능하고 입력 원문은 저장하지 않는다."""

import json
import os
import tempfile

from backend.hybrid_trace import TraceStore, TraceError


def _action(op="click"):
    return {
        "kind": "action", "step_id": "step-1", "before_id": "obs-1",
        "after_id": "obs-2",
        "intent": {"op": op, "backend": "managed", "by": "role",
                   "role": "button", "target": "검색"},
        "result": {"status": "completed", "backend": "managed"},
    }


def test_의미_trace를_원자적으로_저장하고_재기동_후에도_순서대로_읽는다():
    with tempfile.TemporaryDirectory() as root:
        folder = os.path.join(root, "traces")
        store = TraceStore(folder)
        started = store.start(owner="agent-1")
        trace_id = started["trace_id"]
        store.append(trace_id, {"kind": "observation", "step_id": "step-1",
                                "observation_id": "obs-1", "content_hash": "abc",
                                "unchanged": False, "source": "managed_browser"})
        store.append(trace_id, _action())
        store.finish(trace_id)
        reopened = TraceStore(folder).get(trace_id)
        assert reopened["status"] == "closed"
        assert [event["kind"] for event in reopened["events"]] == ["observation", "action"]
        assert [event["sequence"] for event in reopened["events"]] == [1, 2]
        assert os.path.isfile(os.path.join(folder, trace_id + ".json"))


def test_입력값_원문이_trace에_들어오면_저장하기_전에_거부한다():
    with tempfile.TemporaryDirectory() as root:
        store = TraceStore(root)
        trace_id = store.start(owner="agent-1")["trace_id"]
        event = _action("fill")
        event["intent"]["value"] = "my-password"
        try:
            store.append(trace_id, event)
        except TraceError as exc:
            assert exc.code == "unsafe_trace_field"
        else:
            raise AssertionError("입력 원문이 Trace에 저장됐습니다")
        assert "my-password" not in json.dumps(store.get(trace_id), ensure_ascii=False)


def test_종료한_trace에는_새_행동을_덧붙일_수_없다():
    with tempfile.TemporaryDirectory() as root:
        store = TraceStore(root)
        trace_id = store.start(owner="agent-1")["trace_id"]
        store.finish(trace_id)
        try:
            store.append(trace_id, _action())
        except TraceError as exc:
            assert exc.code == "trace_closed"
        else:
            raise AssertionError("닫은 실행 기록이 바뀌었습니다")


def test_판단_선택지에_섞인_비밀값은_trace에_원문으로_남기지_않는다():
    with tempfile.TemporaryDirectory() as root:
        store = TraceStore(root)
        trace_id = store.start(owner="agent-1")["trace_id"]
        store.append(trace_id, {
            "kind": "decision", "step_id": "step-1", "checkpoint_id": "check-1",
            "observation_id": "obs-1", "choice": "token=private123",
            "provider": "human", "status": "decided",
        })
        encoded = json.dumps(store.get(trace_id), ensure_ascii=False)
        assert "private123" not in encoded
        assert "[가림]" in encoded


def test_직접_쓴_trace도_로컬파일과_비밀_url을_보존하지_않는다():
    with tempfile.TemporaryDirectory() as root:
        store = TraceStore(root)
        trace_id = store.start(owner="agent-1")["trace_id"]
        for url in ("file:///C:/private.txt", "https://example.test/token=private123"):
            event = _action("goto")
            event["intent"] = {"op": "goto", "backend": "managed", "url": url}
            try:
                store.append(trace_id, event)
            except TraceError as exc:
                assert exc.code == "unsafe_trace_field"
            else:
                raise AssertionError(f"위험 URL을 Trace에 저장했습니다: {url}")
