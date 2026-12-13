# SPDX-FileCopyrightText: 2026 ORNel
# SPDX-License-Identifier: GPL-3.0-only
"""AI가 무엇을 했는지 되돌아볼 수 있어야 한다.

지표는 진작부터 쌓이고 있었지만(agent_metrics.sqlite3) 볼 방법이 없었다. 상태 표시줄
메시지는 흘러가 버리고, 실행 로그는 글줄이라 어느 매크로가 얼마나 걸렸는지·왜 실패했는지를
훑을 수 없다. AI에게 마우스를 맡긴 대가로 최소한 "어젯밤에 뭘 했지"에는 답할 수 있어야 한다.

동시에, **조회가 DB 파일을 만들면 안 된다** - AI를 한 번도 안 쓴 사용자의 폴더에
sqlite가 생기지 않게 한 앞선 수정을 화면 하나 때문에 되돌리는 셈이 된다.

실제 저장 폴더는 쓰지 않는다 - 임시 폴더만 쓴다.
"""
import os
import sys
import tempfile
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from backend.agent_metrics import AgentMetricsStore


def _store(prefix):
    folder = tempfile.mkdtemp(prefix=prefix)
    path = os.path.join(folder, "metrics.sqlite3")
    return AgentMetricsStore(path), path


def _seed(store):
    """워크플로 하나를 만들고, 직접 하던 비용과 재실행 비용을 함께 남긴다."""
    common = {"workflow_id": "주간보고.ams", "workflow_fingerprint": "fp-1"}
    store.record_usage({**common, "phase": "creation",
                        "input_tokens": 8000, "output_tokens": 2000})
    store.record_usage({**common, "phase": "direct_baseline",
                        "input_tokens": 1500, "output_tokens": 200})
    for _ in range(3):
        store.record_usage({**common, "phase": "replay",
                            "input_tokens": 40, "output_tokens": 10})
    now = time.time()
    store.record_run({"run_id": "r1", "macro": "주간보고.ams",
                      "workflow_fingerprint": "fp-1", "status": "completed",
                      "started_at": now - 300, "finished_at": now - 280,
                      "duration_seconds": 20.5})
    store.record_run({"run_id": "r2", "macro": "주간보고.ams",
                      "workflow_fingerprint": "fp-1", "status": "failed",
                      "started_at": now - 100, "duration_seconds": 5.0,
                      "failure": {"category": "condition_timeout", "signature": "sig-abc"}})


def test_AI를_안_쓰면_활동_조회가_DB를_만들지_않는다():
    store, path = _store("ornel_test_act1_")

    result = store.overview()

    assert result == {"has_data": False, "runs": [], "workflows": []}, result
    assert not os.path.exists(path), "조회만 했는데 지표 DB가 생겼다"
    assert store.recent_runs() == []
    assert store.workflow_ids() == []
    assert not os.path.exists(path), "목록 조회가 지표 DB를 만들었다"


def test_최근_실행에_화면이_읽는_필드가_전부_있다():
    """main.js의 _renderActivityRuns가 읽는 것: workflow_id, status, started_at,
    duration_seconds, checkpoint_count, retry_count, failure_category."""
    store, _path = _store("ornel_test_act2_")
    _seed(store)

    runs = store.recent_runs()

    assert len(runs) == 2
    # 최신이 먼저 - 화면은 위에서부터 읽는다.
    assert runs[0]["run_id"] == "r2", [r["run_id"] for r in runs]
    실패 = runs[0]
    assert 실패["workflow_id"] == "주간보고.ams"
    assert 실패["status"] == "failed"
    assert 실패["failure_category"] == "condition_timeout"
    assert 실패["duration_seconds"] == 5.0
    성공 = runs[1]
    assert 성공["status"] == "completed"
    assert 성공["failure_category"] is None


def test_워크플로별_절감률과_손익분기가_집계된다():
    """'AI가 한 번 배우면 그 다음은 AI 없이 반복한다'를 숫자로 보여주는 부분이다."""
    store, _path = _store("ornel_test_act3_")
    _seed(store)

    overview = store.overview()

    assert overview["has_data"] is True
    assert len(overview["workflows"]) == 1
    w = overview["workflows"][0]
    assert w["workflow_id"] == "주간보고.ams"
    assert w["runs"] == 2 and w["successful_runs"] == 1
    e = w["economics"]
    # 만들 때 10,000 / 직접 하면 1회 1,700 / 매크로로 돌리면 1회 50
    assert e["creation_tokens"] == 10000
    assert e["direct_tokens_per_run"] == 1700
    assert e["replay_tokens_per_run"] == 50
    assert e["mature_token_saving_percent"] > 95, e
    assert e["break_even_possible"] is True
    assert e["break_even_additional_runs"] == 6, e


def test_한_번도_안_돌린_워크플로도_만든_값은_보인다():
    """만들기만 하고 아직 실행 안 한 것도 '얼마 썼는지'는 보여줘야 한다 -
    안 그러면 만드는 데 든 비용이 어디에도 안 나타난다."""
    store, _path = _store("ornel_test_act4_")
    store.record_usage({"workflow_id": "새워크플로.ams", "workflow_fingerprint": "fp-x",
                        "phase": "creation", "input_tokens": 500, "output_tokens": 100})

    overview = store.overview()

    assert [w["workflow_id"] for w in overview["workflows"]] == ["새워크플로.ams"]
    assert overview["workflows"][0]["runs"] == 0
    assert overview["runs"] == []


def test_활동_엔드포인트가_화면이_기대하는_모양을_돌려준다():
    import backend.server as srv
    folder = tempfile.mkdtemp(prefix="ornel_test_act5_")
    os.environ["ORNEL_DATA_DIR"] = folder
    srv.agent_metrics_store = AgentMetricsStore(os.path.join(folder, "metrics.sqlite3"))

    비었을때 = srv.local_agent_activity()
    assert 비었을때["has_data"] is False, 비었을때

    _seed(srv.agent_metrics_store)
    결과 = srv.local_agent_activity()

    assert 결과["has_data"] is True
    assert len(결과["runs"]) == 2
    assert len(결과["workflows"]) == 1
    assert "economics" in 결과["workflows"][0]


def test_리허설완료를_실제업무_성공률에_섞지않는다():
    """리허설은 입력을 내지 않아 실제 업무가 성공한 것이 아니다. 완료된 리허설과
    실패한 실실행을 섞어 '실행 2회, 성공 50%'로 보이면 사용자가 신뢰성을 오판한다."""
    import backend.server as srv

    store, _path = _store("ornel_test_act_rehearsal_")
    previous_store = srv.agent_metrics_store
    srv.agent_metrics_store = store
    common = {
        "macro": "업무.ams", "workflow_fingerprint": "fp-1",
        "started_at": 100.0, "finished_at": 101.0,
        "duration_seconds": 1.0, "metrics": {},
    }
    try:
        srv._on_agent_lifecycle("finished", {
            **common, "run_id": "rehearsal", "mode": "rehearsal", "status": "completed",
        })
        srv._on_agent_lifecycle("finished", {
            **common, "run_id": "live", "mode": "live", "status": "failed",
        })
    finally:
        srv.agent_metrics_store = previous_store

    summary = store.workflow_summary("업무.ams", "fp-1")
    assert summary["runs"] == 1, summary
    assert summary["successful_runs"] == 0, summary
    assert [item["run_id"] for item in store.recent_runs()] == ["live"]


def test_실행_기록이_많아도_요청한_개수까지만_돌려준다():
    """오래 쓰면 기록이 계속 쌓인다 - 화면이 통째로 받아 느려지면 안 된다."""
    store, _path = _store("ornel_test_act6_")
    now = time.time()
    for i in range(120):
        store.record_run({"run_id": f"r{i}", "macro": "많은실행.ams",
                          "workflow_fingerprint": "fp-1", "status": "completed",
                          "started_at": now - i, "duration_seconds": 1.0})

    assert len(store.recent_runs(limit=10)) == 10
    assert len(store.recent_runs()) == 50          # 기본값
    assert len(store.recent_runs(limit=9999)) == 120   # 상한(500)보다 적으면 있는 만큼
