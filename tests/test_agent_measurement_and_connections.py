# SPDX-FileCopyrightText: 2026 ORNel
# SPDX-License-Identifier: GPL-3.0-only
"""Token economics, recovery recipes, and per-client connection state stay deterministic."""

import json
import os
import sqlite3
import sys
import tempfile
import time

from backend.agent_connections import AgentConnectionError, AgentConnectionManager
from backend.agent_metrics import AgentMetricsStore
from backend.agent_recovery import RecoveryRecipeStore


def test_AI를_안_쓰면_지표_DB가_생기지_않는다():
    """지표 저장소는 서버 모듈을 불러오는 것만으로 만들어진다. 생성자에서 DB를 열면
    AI 기능을 한 번도 안 쓴 사용자의 데이터 폴더에도 32KB짜리 sqlite가 생긴다 -
    설정에서 AI를 꺼둬도 마찬가지다(설정을 읽기 전에 이미 만들어지므로).
    실제로 기록하거나 조회할 때만 만들어져야 한다."""
    with tempfile.TemporaryDirectory() as folder:
        path = os.path.join(folder, "metrics.sqlite3")
        store = AgentMetricsStore(path)
        assert not os.path.exists(path), "쓰지도 않았는데 지표 DB가 생겼다"

        store.record_usage({"workflow_id": "업무.ams", "workflow_fingerprint": "fp-1",
                            "phase": "creation", "input_tokens": 10, "output_tokens": 5})
        assert os.path.exists(path), "기록했는데도 지표 DB가 안 생겼다"
        요약 = store.workflow_summary("업무.ams", "fp-1")
        assert 요약["phases"], "늦게 만든 DB에서 기록을 못 읽는다"


def test_조회만_해도_지표_DB가_생기지는_않는다():
    """**실측으로 잡은 문제.** 형제 함수들(recent_runs·workflow_ids·overview)은 모두
    "파일이 없으면 읽을 것도 없다"를 확인하는데 workflow_summary만 빠져 있었다.
    그래서 AI를 한 번도 안 쓴 사용자가 요약을 한 번 **보기만 해도** 데이터 폴더에
    sqlite가 생겼다 - 생성자에서 안 만들기로 한 약속과 같은 자리다."""
    with tempfile.TemporaryDirectory() as folder:
        path = os.path.join(folder, "sub", "metrics.sqlite3")
        store = AgentMetricsStore(path)
        for 부르기 in (lambda: store.overview(),
                      lambda: store.recent_runs(),
                      lambda: store.workflow_ids(),
                      lambda: store.workflow_summary("아무거나.ams"),
                      lambda: store.workflow_summary("아무거나.ams", "fp-1")):
            부르기()
            assert not os.path.exists(path), "조회만 했는데 지표 DB가 생겼다"


def test_자료가_없어도_요약은_같은_모양으로_답한다():
    """모양이 달라지면 부르는 쪽이 "아직 자료 없음"과 "자료를 못 읽음"을 구별하지
    못한다. 화면은 이 열쇠들을 그대로 읽는다."""
    with tempfile.TemporaryDirectory() as folder:
        빈저장소 = AgentMetricsStore(os.path.join(folder, "없음.sqlite3"))
        빈것 = 빈저장소.workflow_summary("아무거나.ams")

        찬저장소 = AgentMetricsStore(os.path.join(folder, "있음.sqlite3"))
        찬저장소.record_usage({"workflow_id": "업무.ams", "phase": "replay",
                            "run_id": "r1", "input_tokens": 7})
        찬것 = 찬저장소.workflow_summary("없는이름.ams")

        assert sorted(빈것) == sorted(찬것), (sorted(빈것), sorted(찬것))
        assert sorted(빈것["economics"]) == sorted(찬것["economics"])
        assert 빈것["runs"] == 0 and 빈것["phases"] == {}
        # 표본이 없으면 "판단 불가"여야 한다 - 0으로 두면 가짜 손익분기점이 나온다.
        assert 빈것["economics"]["break_even_additional_runs"] is None
        assert 빈것["economics"]["break_even_possible"] is False


def test_빈_워크플로이름의_AI사용량을_성공으로_저장하지_않는다():
    """workflow_id는 도구의 필수값이다. 공백 이름을 그대로 저장하면 호출은
    성공하지만 활동 화면에는 이름 없는 통계가 생겨 어느 워크플로인지 알 수 없다."""
    with tempfile.TemporaryDirectory() as folder:
        path = os.path.join(folder, "metrics.sqlite3")
        store = AgentMetricsStore(path)
        try:
            store.record_usage({
                "workflow_id": "   ", "phase": "creation", "input_tokens": 10,
            })
            raise AssertionError("찾을 수 없는 빈 워크플로 사용량을 성공으로 저장함")
        except ValueError as exc:
            assert "workflow_id" in str(exc)

        assert not os.path.exists(path), "잘못된 사용량 요청이 빈 DB까지 만들었다"


def test_AI사용량의_음수와_불리언을_0이나1로_바꿔_성공저장하지_않는다():
    """MCP 스키마는 사용량을 0 이상의 정수로 약속한다. 서버가 -3을 0으로,
    true를 1로 바꿔 성공시키면 토큰 절감률과 손익분기 계산이 조용히 틀린다."""
    import backend.server as server

    for value in (-3, True):
        try:
            server.AgentUsageRequest(
                workflow_id="업무.ams", phase="replay", input_tokens=value)
        except Exception:
            pass
        else:
            raise AssertionError(f"API가 잘못된 input_tokens={value!r}를 정상 정수로 받음")

    with tempfile.TemporaryDirectory() as folder:
        path = os.path.join(folder, "metrics.sqlite3")
        store = AgentMetricsStore(path)
        for value in (-3, True, "7", 1.5):
            try:
                store.record_usage({
                    "workflow_id": "업무.ams", "phase": "replay",
                    "input_tokens": value,
                })
            except ValueError:
                pass
            else:
                raise AssertionError(f"저장소가 잘못된 input_tokens={value!r}를 성공 저장함")
        assert not os.path.exists(path), "잘못된 사용량만으로 빈 지표 DB를 만들지 않아야 함"


def test_같은_AI사용량_보고를_재전송해도_두번_합산하지_않는다():
    """응답을 받기 전에 연결이 끊기면 에이전트는 같은 보고를 다시 보낼 수 있다.
    event_id가 같은 재시도를 오류 내거나 새 이벤트처럼 더하면 토큰 절감률이 조용히 틀린다."""
    import backend.server as server

    request = server.AgentUsageRequest(
        event_id="usage-retry-1", workflow_id="업무.ams", phase="replay",
        input_tokens=70, output_tokens=30,
    )
    assert request.event_id == "usage-retry-1"

    with tempfile.TemporaryDirectory() as folder:
        store = AgentMetricsStore(os.path.join(folder, "metrics.sqlite3"))
        event = request.model_dump()
        first = store.record_usage(event)
        second = store.record_usage(event)
        conflicting = dict(event, input_tokens=71)
        try:
            store.record_usage(conflicting)
            raise AssertionError("같은 event_id의 다른 사용량을 동일 재시도로 숨김")
        except ValueError as exc:
            assert "different usage data" in str(exc)
        summary = store.workflow_summary("업무.ams")

        assert first["deduplicated"] is False
        assert second["deduplicated"] is True
        assert summary["phases"]["replay"]["events"] == 1, summary
        assert summary["phases"]["replay"]["tokens"] == 100, summary


def test_AI사용량_메타데이터_키순서만_달라진_재전송은_같은_이벤트다():
    """JSON 객체의 키 순서는 의미가 없다. 에이전트가 같은 event_id를 재전송하면서
    키 순서만 바꾸면 충돌로 거부되어 정상적인 네트워크 재시도가 실패하면 안 된다."""
    with tempfile.TemporaryDirectory() as folder:
        store = AgentMetricsStore(os.path.join(folder, "metrics.sqlite3"))
        common = {
            "event_id": "usage-metadata-order", "workflow_id": "업무.ams",
            "phase": "replay", "input_tokens": 10,
        }
        first = store.record_usage({
            **common, "metadata": {"provider_request": "abc", "attempt": 2},
        })
        # 과거 버전은 키를 정렬하지 않고 이 순서 그대로 저장했다. 새 기록만
        # 정렬해서는 이미 설치된 사용자의 재시도 충돌을 해결하지 못한다.
        conn = sqlite3.connect(store.path)
        try:
            conn.execute(
                "UPDATE usage_events SET metadata_json = ? WHERE event_id = ?",
                ('{"provider_request":"abc","attempt":2}', common["event_id"]),
            )
            conn.commit()
        finally:
            conn.close()
        second = store.record_usage({
            **common, "metadata": {"attempt": 2, "provider_request": "abc"},
        })

        assert first["deduplicated"] is False
        assert second["deduplicated"] is True
        assert second["metadata"] == {"provider_request": "abc", "attempt": 2}
        summary = store.workflow_summary("업무.ams")
        assert summary["phases"]["replay"]["events"] == 1, summary


def test_지표_DB를_여러_스레드가_동시에_처음_써도_한_번만_만든다():
    import threading
    with tempfile.TemporaryDirectory() as folder:
        store = AgentMetricsStore(os.path.join(folder, "metrics.sqlite3"))
        오류 = []

        def 기록():
            try:
                store.record_usage({"workflow_id": "x", "phase": "replay",
                                    "input_tokens": 1, "output_tokens": 1})
            except Exception as exc:      # noqa: BLE001 - 무엇이든 실패면 시험 실패다
                오류.append(exc)

        스레드 = [threading.Thread(target=기록) for _ in range(12)]
        for t in 스레드:
            t.start()
        for t in 스레드:
            t.join(timeout=10)
        assert not 오류, f"동시에 처음 쓸 때 실패했다: {오류[:2]}"


def test_시작준비중_실패한_실행도_최근기록_맨앞에_보인다():
    """격리 엔진 생성 중 실패하면 started_at은 아직 None이고 created_at만 남는다.
    이를 시간 0으로 저장하면 방금 실패한 실행과 워크플로가 활동 목록 맨 뒤로 숨는다."""
    with tempfile.TemporaryDirectory() as folder:
        store = AgentMetricsStore(os.path.join(folder, "metrics.sqlite3"))
        store.record_run({
            "run_id": "오래된성공", "macro": "오래된업무.ams", "status": "completed",
            "created_at": 100.0, "started_at": 100.0, "finished_at": 110.0,
        })
        store.record_run({
            "run_id": "방금실패", "macro": "새업무.ams", "status": "failed",
            "created_at": 200.0, "started_at": None, "finished_at": 201.0,
        })

        runs = store.recent_runs()
        workflows = store.workflow_ids()

        assert [item["run_id"] for item in runs[:2]] == ["방금실패", "오래된성공"], runs
        assert runs[0]["started_at"] == 200.0, runs[0]
        assert [item["workflow_id"] for item in workflows[:2]] == [
            "새업무.ams", "오래된업무.ams",
        ], workflows


def test_agent_토큰절감률과_손익분기를_fingerprint별로_계산한다():
    with tempfile.TemporaryDirectory() as folder:
        store = AgentMetricsStore(os.path.join(folder, "metrics.sqlite3"))
        common = {"workflow_id": "업무.ams", "workflow_fingerprint": "fp-1"}
        store.record_usage({**common, "phase": "creation", "input_tokens": 700,
                            "output_tokens": 300})
        store.record_usage({**common, "phase": "direct_baseline", "input_tokens": 180,
                            "output_tokens": 20})
        store.record_usage({**common, "phase": "replay", "input_tokens": 10,
                            "output_tokens": 10})
        summary = store.workflow_summary("업무.ams", "fp-1")
        assert summary["phases"]["creation"]["input_tokens"] == 700
        assert summary["phases"]["creation"]["output_tokens"] == 300
        assert summary["phases"]["replay"]["average_tokens"] == 20
        economics = summary["economics"]
        assert economics["direct_tokens_per_run"] == 200
        assert economics["replay_tokens_per_run"] == 20
        assert economics["mature_token_saving_percent"] == 90
        assert economics["break_even_additional_runs"] == 5


def test_한_재생의_여러_사용량보고를_여러번_실행한것처럼_평균내지_않는다():
    """한 run_id에서 체크포인트와 복구 호출이 각각 사용량을 보고할 수 있다.
    보고 행마다 실행 1회로 세면 평균 재생 비용과 손익분기점이 실제보다 낮아진다."""
    with tempfile.TemporaryDirectory() as folder:
        store = AgentMetricsStore(os.path.join(folder, "metrics.sqlite3"))
        common = {"workflow_id": "업무.ams", "workflow_fingerprint": "fp-1"}
        store.record_usage({
            **common, "phase": "creation", "session_id": "create-1",
            "input_tokens": 100,
        })
        store.record_usage({
            **common, "phase": "direct_baseline", "session_id": "direct-1",
            "input_tokens": 100,
        })
        store.record_usage({
            **common, "phase": "replay", "run_id": "run-1", "input_tokens": 30,
        })
        store.record_usage({
            **common, "phase": "replay", "run_id": "run-1", "input_tokens": 20,
        })
        store.record_usage({
            **common, "phase": "replay", "run_id": "run-2", "input_tokens": 10,
        })

        summary = store.workflow_summary("업무.ams", "fp-1")
        replay = summary["phases"]["replay"]
        economics = summary["economics"]

        assert replay["events"] == 3, replay
        assert replay["samples"] == 2, replay
        assert replay["average_tokens"] == 30, replay
        assert economics["replay_samples"] == 2, economics
        assert economics["replay_tokens_per_run"] == 30, economics


def test_지문없는_사용량은_다른_버전의_비용을_중복집계하지_않는다():
    """활동 화면은 (워크플로, 지문)별 행을 만든다. fingerprint=NULL 행을 조회할 때
    필터를 생략하면 그 행만 10토큰이어야 하는데 fp-1의 90토큰까지 합쳐 100이 된다."""
    with tempfile.TemporaryDirectory() as folder:
        store = AgentMetricsStore(os.path.join(folder, "metrics.sqlite3"))
        store.record_usage({
            "workflow_id": "업무.ams", "phase": "creation", "input_tokens": 10,
        })
        store.record_usage({
            "workflow_id": "업무.ams", "workflow_fingerprint": "fp-1",
            "phase": "creation", "input_tokens": 90,
        })

        rows = {
            item["workflow_fingerprint"]: item["economics"]["creation_tokens"]
            for item in store.overview()["workflows"]
        }

        assert rows == {None: 10.0, "fp-1": 90.0}, rows
        # fingerprint를 생략한 공개 요약은 기존 계약대로 모든 버전을 합친다.
        assert store.workflow_summary("업무.ams")["economics"]["creation_tokens"] == 100.0


def test_대소문자만_다른_Windows워크플로의_사용량은_한곳에_모인다():
    """Windows에서 Work.ams와 work.ams는 같은 파일이다. 호출자가 표기만 바꾸면
    활동 화면에 두 워크플로로 갈라지고 각 비용도 절반만 보이던 문제를 막는다."""
    with tempfile.TemporaryDirectory() as folder:
        store = AgentMetricsStore(os.path.join(folder, "metrics.sqlite3"))
        common = {"workflow_fingerprint": "fp-1", "phase": "creation"}
        store.record_usage({
            **common, "workflow_id": "Work.ams", "input_tokens": 10,
        })
        store.record_usage({
            **common, "workflow_id": "work.ams", "input_tokens": 20,
        })

        rows = store.overview()["workflows"]
        assert len(rows) == 1, rows
        assert rows[0]["economics"]["creation_tokens"] == 30.0, rows
        summary = store.workflow_summary("WORK.AMS", "fp-1")
        assert summary["economics"]["creation_tokens"] == 30.0, summary


def test_재생표본이_없으면_비용0으로_가정해_100퍼센트_절약이라_하지_않는다():
    """직접 수행 비용만 재고 아직 한 번도 재생하지 않은 정상 초기 상태다.
    미관측 replay를 0토큰으로 계산하면 가짜 절감률과 손익분기점이 표시된다."""
    with tempfile.TemporaryDirectory() as folder:
        store = AgentMetricsStore(os.path.join(folder, "metrics.sqlite3"))
        common = {"workflow_id": "업무.ams", "workflow_fingerprint": "fp-1"}
        store.record_usage({**common, "phase": "creation", "input_tokens": 1000})
        store.record_usage({**common, "phase": "direct_baseline", "input_tokens": 200})

        economics = store.workflow_summary("업무.ams", "fp-1")["economics"]

        assert economics["replay_samples"] == 0
        assert economics["replay_tokens_per_run"] is None
        assert economics["mature_token_saving_percent"] is None
        assert economics["break_even_possible"] is False
        assert economics["insufficient_data"] == "replay"


def test_agent_반복실패는_signature로_복구방법을_축적한다():
    with tempfile.TemporaryDirectory() as folder:
        store = RecoveryRecipeStore(os.path.join(folder, "recipes.json"))
        saved = store.save(
            failure_signature="screen-123", workflow_id="업무.ams",
            patch='condition "완료" image threshold=0.9 images []',
            title="완료 화면 보정", expected_fingerprint="fp-1",
        )
        found = store.find("screen-123", "업무.ams")
        assert found["recipes"][0]["recipe_id"] == saved["recipe_id"]
        store.mark_result(saved["recipe_id"], True)
        updated = store.get(saved["recipe_id"])
        assert updated["success_count"] == 1


def test_복구방법은_Windows에서_대소문자만_다른_같은워크플로를_놓치지_않는다():
    """저장 파일은 Work.ams와 work.ams가 같은데 레시피 검색만 다르게 보면,
    이미 해결한 반복 실패에서도 저장된 복구를 못 찾고 AI를 다시 호출한다."""
    with tempfile.TemporaryDirectory() as folder:
        store = RecoveryRecipeStore(os.path.join(folder, "recipes.json"))
        saved = store.save(
            failure_signature="screen-123", workflow_id="Work.AMS",
            patch='condition "완료" text "완료"',
        )

        found = store.find("screen-123", "work.ams")

        assert found["count"] == 1, found
        assert found["recipes"][0]["recipe_id"] == saved["recipe_id"]


def test_복구방법_적용도_대소문자만_다른_같은워크플로를_거절하지_않는다():
    """검색에서 찾은 동일 파일 레시피를 적용 단계가 '다른 워크플로'라고 막으면
    자동 복구는 발견 직후 항상 실패한다."""
    import backend.server as server

    class _Recipes:
        @staticmethod
        def get(_recipe_id, include_patch=True):
            return {"workflow_id": "Work.AMS", "patch": 'condition "완료" text "완료"'}

    class _Workflows:
        @staticmethod
        def preview_patch(workflow_id, patch, expected_fingerprint):
            return {
                "valid": True, "workflow_id": workflow_id,
                "patch": patch, "fingerprint": expected_fingerprint,
            }

    previous_recipes = server.recovery_recipe_store
    previous_workflows = server.workflow_store
    server.recovery_recipe_store = _Recipes()
    server.workflow_store = _Workflows()
    try:
        result = server.agent_apply_recovery_recipe(
            "recipe-1",
            server.AgentRecoveryApplyRequest(
                workflow_id="work.ams", expected_fingerprint="fp", preview=True),
        )
    finally:
        server.workflow_store = previous_workflows
        server.recovery_recipe_store = previous_recipes

    assert isinstance(result, dict), result
    assert result["valid"] is True
    assert result["recipe_id"] == "recipe-1"


def test_agent_연결은_클라이언트별_권한과_heartbeat를_분리한다():
    with tempfile.TemporaryDirectory() as folder:
        manager = AgentConnectionManager(folder, folder)
        paths = {
            "codex": {"label": "Codex", "config": os.path.join(folder, "codex.toml")},
            "claude": {"label": "Claude Desktop", "config": os.path.join(folder, "claude.json")},
            "generic": {"label": "기타 MCP 에이전트", "config": os.path.join(folder, "mcp.json")},
        }
        manager._paths = lambda: paths
        connected = manager.connect("codex")
        assert connected["configured"] is True
        token = manager.token_for("codex")
        assert manager.accepts_token(token)
        manager.update_permissions("codex", ["read", "run"])
        assert manager.permissions_for_token(token) == {"read", "run"}
        manager.heartbeat("codex", "2025-06-18", 12)
        assert manager.test("codex")["ready"] is True
        rotated = manager.rotate_token("codex")
        assert rotated["token_rotated"] is True
        assert not manager.accepts_token(token)


def test_agent_연결_전부_끊기는_연결된_것만_세고_토큰을_모두_폐기한다():
    """비상 차단 버튼 하나가 무엇을 하는지: 연결 안 된 것은 조용히 건너뛰고,
    연결된 것은 전부 토큰까지 폐기해서 재연결 전까지 요청이 막히게 한다."""
    with tempfile.TemporaryDirectory() as folder:
        manager = AgentConnectionManager(folder, folder)
        manager._paths = lambda: {
            "codex": {"label": "Codex", "config": os.path.join(folder, "codex.toml")},
            "claude": {"label": "Claude Desktop", "config": os.path.join(folder, "claude.json")},
            "generic": {"label": "기타 MCP 에이전트", "config": os.path.join(folder, "mcp.json")},
        }
        manager.connect("codex")
        manager.connect("claude")
        codex_token = manager.token_for("codex")
        claude_token = manager.token_for("claude")
        assert manager.accepts_token(codex_token) and manager.accepts_token(claude_token)

        result = manager.disconnect_all()

        assert result["count"] == 2, result
        assert set(result["disconnected"]) == {"codex", "claude"}
        assert not manager.accepts_token(codex_token), "codex 토큰이 아직 살아있다"
        assert not manager.accepts_token(claude_token), "claude 토큰이 아직 살아있다"


def test_agent_연결_전부_끊기는_연결이_하나도_없어도_실패하지_않는다():
    with tempfile.TemporaryDirectory() as folder:
        manager = AgentConnectionManager(folder, folder)
        manager._paths = lambda: {
            "codex": {"label": "Codex", "config": os.path.join(folder, "codex.toml")},
            "claude": {"label": "Claude Desktop", "config": os.path.join(folder, "claude.json")},
            "generic": {"label": "기타 MCP 에이전트", "config": os.path.join(folder, "mcp.json")},
        }
        result = manager.disconnect_all()
        assert result == {"disconnected": [], "count": 0, "failed": []}


def test_agent_연결자동복구는_손상목록을_보관하고_토큰을_폐기한다():
    with tempfile.TemporaryDirectory() as folder:
        manager = AgentConnectionManager(folder, folder)
        with open(manager.registry_path, "w", encoding="utf-8") as handle:
            handle.write("{broken")
        manager._paths = lambda: {
            "codex": {"label": "Codex", "config": os.path.join(folder, "missing-codex.toml")},
            "claude": {"label": "Claude Desktop", "config": os.path.join(folder, "missing-claude.json")},
            "generic": {"label": "기타 MCP 에이전트", "config": os.path.join(folder, "missing-mcp.json")},
        }

        repaired = manager.repair()

        assert repaired["status"] == "ok"
        assert repaired["tokens_revoked"] is True
        assert os.path.isfile(repaired["registry_backup"])
        assert manager.list()["count"] == 3


def _local_paths(manager, folder):
    paths = {
        "codex": {"label": "Codex", "config": os.path.join(folder, "codex.toml")},
        "claude": {"label": "Claude Desktop", "config": os.path.join(folder, "claude.json")},
        "generic": {"label": "기타 MCP 에이전트", "config": os.path.join(folder, "mcp.json")},
    }
    manager._paths = lambda: paths
    return paths


def test_agent_연결상태는_조용한_시간에도_사용가능으로_남는다():
    """MCP 브리지는 AI가 도구를 부를 때만 잠깐 뜬다. 그래서 요청이 없는 시간을
    연결 끊김으로 읽으면 멀쩡한 연결이 계속 깜빡인다. 한 번 통신에 성공했으면
    등록이 살아 있는 한 '사용 가능'을 유지해야 한다."""
    with tempfile.TemporaryDirectory() as folder:
        manager = AgentConnectionManager(folder, folder)
        _local_paths(manager, folder)

        assert manager.list()["clients"][0]["state"] == "disconnected"
        assert manager.connect("codex")["state"] == "ready"

        manager.heartbeat("codex", "2025-06-18", 12)
        assert manager._status_one("codex", manager._ensure_record("codex"))["state"] == "available"

        # 마지막 통신을 한참 전으로 되돌려도 등록 자체는 강등되지 않는다.
        with manager._lock:
            stored = manager._load_unlocked()
            stored["codex"]["last_connected_at"] = time.time() - 86400 * 3
            manager._save_unlocked(stored)
        stale = manager._status_one("codex", manager._ensure_record("codex"))
        assert stale["state"] == "available"
        assert stale["last_seen_seconds"] > 86400
        # 다만 3일 전 통신을 "지금 연결돼 있다"고 말하면 안 된다. 설정이 살아 있다는
        # 것과 지금 이야기할 수 있다는 것은 다른 사실이고, 화면은 둘을 구분해야 한다.
        assert stale["bridge_online"] is False
        assert stale["connected"] is False


def test_agent_브리지_계약지문이_같으면_낡았다고_경고하지_않는다():
    with tempfile.TemporaryDirectory() as folder:
        manager = AgentConnectionManager(folder, folder)
        _local_paths(manager, folder)
        manager.connect("codex")
        manager._current_bridge_fingerprint = lambda profile: ("a" * 64, None)
        manager.heartbeat("codex", "2025-06-18", 37, "a" * 64, "full")

        status = manager._status_one("codex", manager._ensure_record("codex"))
        assert status["state"] == "available"
        assert status["stale_bridge"] is False


def test_agent_브리지_계약지문이_다르면_AI앱_재시작을_안내한다():
    with tempfile.TemporaryDirectory() as folder:
        manager = AgentConnectionManager(folder, folder)
        _local_paths(manager, folder)
        manager.connect("codex")
        manager._current_bridge_fingerprint = lambda profile: ("b" * 64, None)
        manager.heartbeat("codex", "2025-06-18", 36, "a" * 64, "full")

        status = manager._status_one("codex", manager._ensure_record("codex"))
        assert status["state"] == "available", "낡음은 연결 상태를 강등하면 안 된다"
        assert status["stale_bridge"] is True
        assert "다시 시작" in manager._state_message(status)


def test_agent_새브리지와_옛브리지가_동시에_heartbeat해도_낡음을_숨기지_않는다():
    with tempfile.TemporaryDirectory() as folder:
        manager = AgentConnectionManager(folder, folder)
        _local_paths(manager, folder)
        manager.connect("codex")
        manager._current_bridge_fingerprint = lambda profile: ("b" * 64, None)
        manager.heartbeat("codex", "2025-06-18", 36, "a" * 64, "full")
        manager.heartbeat("codex", "2025-06-18", 37, "b" * 64, "full")

        status = manager._status_one("codex", manager._ensure_record("codex"))
        assert status["active_bridge_contract_count"] == 2
        assert status["stale_bridge"] is True


def test_agent_지문을_안_보내는_옛_브리지도_연결은_살리고_경고한다():
    with tempfile.TemporaryDirectory() as folder:
        manager = AgentConnectionManager(folder, folder)
        _local_paths(manager, folder)
        manager.connect("claude")
        manager._current_bridge_fingerprint = lambda profile: ("c" * 64, None)

        heartbeat = manager.heartbeat("claude", "2025-06-18", 33)
        status = manager._status_one("claude", heartbeat)
        assert status["connected"] is True
        assert status["last_bridge_fingerprint"] is None
        assert status["stale_bridge"] is True


def test_agent_frozen_빌드에서는_브리지_낡음_검사를_끄고_경고하지_않는다():
    with tempfile.TemporaryDirectory() as folder:
        manager = AgentConnectionManager(folder, folder)
        _local_paths(manager, folder)
        manager.connect("codex")
        manager.heartbeat("codex", "2025-06-18", 37, "old", "full")
        called = []
        manager._current_bridge_fingerprint = lambda profile: called.append(profile)
        had_frozen = hasattr(sys, "frozen")
        old_frozen = getattr(sys, "frozen", None)
        sys.frozen = True
        try:
            status = manager._status_one("codex", manager._ensure_record("codex"))
        finally:
            if had_frozen:
                sys.frozen = old_frozen
            else:
                delattr(sys, "frozen")
        assert status["bridge_fingerprint_check_enabled"] is False
        assert status["stale_bridge"] is False
        assert called == []


def test_agent_최신지문_계산실패는_heartbeat를_끊지_않고_보수적으로_경고한다():
    with tempfile.TemporaryDirectory() as folder:
        manager = AgentConnectionManager(folder, folder)
        _local_paths(manager, folder)
        manager.connect("codex")
        manager._current_bridge_fingerprint = lambda profile: (None, "계산 실패")

        heartbeat = manager.heartbeat("codex", "2025-06-18", 37, "a" * 64, "full")
        assert heartbeat["last_connected_at"], "진단 실패가 heartbeat 저장까지 막았다"
        status = manager._status_one("codex", heartbeat)
        assert status["state"] == "available"
        assert status["stale_bridge"] is True
        assert status["bridge_fingerprint_error"] == "계산 실패"


def test_agent_서버는_import값이나_mtime이_아니라_디스크의_현재내용을_다시_읽는다():
    with tempfile.TemporaryDirectory() as folder:
        path = os.path.join(folder, "agent_cli.py")

        def write_fingerprint(value):
            with open(path, "w", encoding="utf-8") as handle:
                handle.write(
                    "import sys\n"
                    "if sys.argv[1] == '__bridge-contract-fingerprint':\n"
                    f"    print('{value}')\n")

        write_fingerprint("a" * 64)
        fixed_time = time.time() - 3600
        os.utime(path, (fixed_time, fixed_time))
        manager = AgentConnectionManager(folder, folder)
        first, first_error = manager._current_bridge_fingerprint("full")

        write_fingerprint("b" * 64)
        os.utime(path, (fixed_time, fixed_time))
        second, second_error = manager._current_bridge_fingerprint("full")

        assert first_error is None and second_error is None
        assert first == "a" * 64
        assert second == "b" * 64, "mtime이 같다는 이유로 옛 디스크 지문을 재사용했다"


def test_agent_연결은_설정파일에서_등록이_사라지면_알려준다():
    """Ornel은 저장했다는데 AI 앱에는 안 보이는 상황을 조용히 넘기지 않는다."""
    with tempfile.TemporaryDirectory() as folder:
        manager = AgentConnectionManager(folder, folder)
        paths = _local_paths(manager, folder)
        manager.connect("claude")
        manager.heartbeat("claude", "2025-06-18", 5)

        with open(paths["claude"]["config"], "w", encoding="utf-8") as handle:
            json.dump({"mcpServers": {}, "preferences": {"keep": True}}, handle)

        status = [c for c in manager.list()["clients"] if c["client_id"] == "claude"][0]
        assert status["state"] == "disconnected"
        assert status["setup_lost"] is True
        assert "다시 연결" in manager.test("claude")["message"] or "다시 눌러" in manager.test("claude")["message"]


def test_agent_연결저장이_실제로_남지_않으면_성공이라고_답하지_않는다():
    """쓰기가 먹히지 않았는데 '저장했습니다'라고 답하면 사용자는 원인을 못 찾는다."""
    with tempfile.TemporaryDirectory() as folder:
        manager = AgentConnectionManager(folder, folder)
        _local_paths(manager, folder)
        manager._install_claude = lambda path, client_id: None  # 쓰기가 조용히 실패한 상황

        try:
            manager.connect("claude")
        except AgentConnectionError as exc:
            assert exc.code == "connection_not_saved"
        else:
            raise AssertionError("검증 없이 성공으로 처리했다")

        # 실패했으므로 설정 기록도 남기지 않는다.
        assert not manager._ensure_record("claude").get("configured_at")


def test_agent_claude_등록은_기존_설정을_보존한다():
    with tempfile.TemporaryDirectory() as folder:
        manager = AgentConnectionManager(folder, folder)
        paths = _local_paths(manager, folder)
        with open(paths["claude"]["config"], "w", encoding="utf-8") as handle:
            json.dump({"coworkUserFilesPath": "D:/files", "preferences": {"theme": "dark"}}, handle)

        manager.connect("claude")

        with open(paths["claude"]["config"], "r", encoding="utf-8") as handle:
            saved = json.load(handle)
        assert saved["coworkUserFilesPath"] == "D:/files"
        assert saved["preferences"] == {"theme": "dark"}
        assert "ornel" in saved["mcpServers"]


# ── 토큰 비교가 아무 글자에나 터지지 않는가 ──────────────────────────────────
#
# 토큰은 HTTP 헤더로 들어온다. 헤더에는 아무 바이트나 올 수 있는데,
# secrets.compare_digest는 str끼리 비교할 때 양쪽이 ASCII여야 하고 아니면
# TypeError를 낸다. 실측(고치기 전):
#   curl -H "Authorization: Bearer 한글토큰" .../api/agent/health
#   → HTTP 401이 아니라 **500 Internal Server Error**
# 인증 실패는 깔끔히 거절할 자리지 서버가 터질 자리가 아니다.
def test_비ASCII_토큰은_거절되지_터지지_않는다():
    import backend.agent_connections as connections_module
    with tempfile.TemporaryDirectory() as folder:
        manager = AgentConnectionManager(folder, folder)
        manager._ensure_record("codex")
        for probe in ("한글토큰", "tok\u00e9n", "\U0001f600", "Bearer 토큰"):
            assert manager.accepts_token(probe) is False, probe
            assert manager.connection_for_token(probe) is None, probe
            assert manager.permissions_for_token(probe) == set(), probe
        # 서버 미들웨어가 마스터 토큰을 볼 때 쓰는 바로 그 비교 함수
        assert connections_module._tokens_match("Bearer 한글", "Bearer abc") is False
        assert connections_module._tokens_match("abc", "abc") is True
        assert connections_module._tokens_match("", "") is False


def test_진짜_토큰은_그대로_통과한다():
    """터지지 않게 만드느라 인증 자체를 헐겁게 하지 않았는지."""
    with tempfile.TemporaryDirectory() as folder:
        manager = AgentConnectionManager(folder, folder)
        manager._ensure_record("codex")
        token = manager.token_for("codex")
        assert manager.accepts_token(token)
        assert manager.connection_for_token(token) == "codex"
        assert manager.accepts_token(token[:-1] + "x") is False


# ── 비상 차단이 끝까지 가는가 ────────────────────────────────────────────────
def _manager_with_three(folder):
    manager = AgentConnectionManager(folder, folder)
    paths = {name: os.path.join(folder, f"{name}.cfg")
             for name in ("codex", "claude", "generic")}
    manager._paths = lambda: {
        "codex": {"label": "Codex", "config": paths["codex"], "plugin": folder},
        "claude": {"label": "Claude Desktop", "config": paths["claude"], "package": folder},
        "generic": {"label": "기타 MCP 에이전트", "config": paths["generic"]},
    }
    for name in ("codex", "claude", "generic"):
        manager.connect(name)
    return manager, paths


def test_설정파일이_깨져도_비상차단은_토큰을_전부_지운다():
    """이 버튼은 **하필 뭔가 이상할 때** 누른다. 그때 설정 파일도 성할 거라고
    가정하면 안 된다. 실측(고치기 전): Claude 설정을 깨뜨리고 누르니
    JSONDecodeError가 그대로 올라와 codex만 끊기고 claude·generic 토큰은
    살아남았다."""
    with tempfile.TemporaryDirectory() as folder:
        manager, paths = _manager_with_three(folder)
        tokens = {name: manager.token_for(name)
                  for name in ("codex", "claude", "generic")}
        with open(paths["claude"], "w", encoding="utf-8") as handle:
            handle.write("{깨진 JSON")

        result = manager.disconnect_all()

        for name, token in tokens.items():
            assert not manager.accepts_token(token), f"{name} 토큰이 아직 살아있습니다"
        assert sorted(result["disconnected"]) == ["claude", "codex", "generic"]
        # 조용히 넘기면 안 된다 - 설정 파일에 항목이 남았다는 사실은 알려야 한다.
        assert any(item["client_id"] == "claude" for item in result["failed"]), result


def test_설정_정리에_손대기_전에_토큰이_이미_죽어_있다():
    """순서 문제. 접근을 실제로 막는 것은 토큰이고, 설정 항목은 AI 앱에게 브리지를
    어떻게 켜는지 알려줄 뿐이다. 설정만 지우고 토큰이 남으면 이미 토큰을 아는 쪽은
    계속 API를 부른다. 그래서 **설정 파일에 손을 대는 시점에는 이미 토큰이 죽어
    있어야** 한다 - 그 사이에 앱이 죽거나 파일 쓰기가 멈춰도 차단은 끝나 있다."""
    with tempfile.TemporaryDirectory() as folder:
        manager, paths = _manager_with_three(folder)
        token = manager.token_for("claude")
        config_path = os.path.abspath(paths["claude"])

        seen = {}
        original_write = AgentConnectionManager.__dict__["_atomic_write"].__func__

        def watching_write(path, text):
            # 연결정보 파일 저장도 같은 함수를 쓴다. 우리가 보려는 것은 **AI 앱
            # 설정 파일**에 손대는 순간이므로 그것만 고른다.
            if os.path.abspath(path) == config_path:
                seen["token_alive"] = manager.accepts_token(token)
            return original_write(path, text)

        AgentConnectionManager._atomic_write = staticmethod(watching_write)
        try:
            result = manager.disconnect("claude")
        finally:
            AgentConnectionManager._atomic_write = staticmethod(original_write)

        assert seen.get("token_alive") is False, \
            f"설정 파일을 고치는 순간에도 토큰이 살아 있었습니다 (순서가 거꾸로입니다): {seen}"
        assert not manager.accepts_token(token)
        assert result["revoked"] is True


def test_설정_정리_실패는_결과에_담아_알린다():
    with tempfile.TemporaryDirectory() as folder:
        manager, paths = _manager_with_three(folder)
        token = manager.token_for("claude")
        with open(paths["claude"], "w", encoding="utf-8") as handle:
            handle.write("{깨진 JSON")

        result = manager.disconnect("claude")

        assert not manager.accepts_token(token), "설정 정리에 걸려 토큰이 안 지워졌습니다"
        assert result["revoked"] is True
        assert result["config_cleanup_error"], "정리 실패를 조용히 넘겼습니다"


def test_멀쩡한_연결_끊기는_설정도_같이_치운다():
    """실패 경로를 만드느라 정상 경로를 놓치지 않았는지."""
    with tempfile.TemporaryDirectory() as folder:
        manager, paths = _manager_with_three(folder)
        token = manager.token_for("claude")
        result = manager.disconnect("claude")
        assert not manager.accepts_token(token)
        assert result["config_cleanup_error"] is None
        with open(paths["claude"], encoding="utf-8") as handle:
            assert "ornel" not in json.load(handle).get("mcpServers", {})


# ── 권한 조회가 한 시점만 보는가 ─────────────────────────────────────────────
def test_권한_조회가_연결정보를_한_번만_읽는다():
    """예전에는 토큰 찾기로 한 번, 권한 꺼내기로 또 한 번 읽었다. 그 사이에
    권한이 바뀌면 토큰은 옛 스냅샷에서, 권한은 새 스냅샷에서 나와 어긋난다."""
    with tempfile.TemporaryDirectory() as folder:
        manager = AgentConnectionManager(folder, folder)
        manager._ensure_record("codex")
        token = manager.token_for("codex")

        reads = []
        original = AgentConnectionManager._load_unlocked
        AgentConnectionManager._load_unlocked = (
            lambda self: (reads.append(1), original(self))[1])
        try:
            permissions = manager.permissions_for_token(token)
        finally:
            AgentConnectionManager._load_unlocked = original
        assert "run" in permissions
        assert len(reads) == 1, f"권한 조회 한 번에 파일을 {len(reads)}번 읽습니다"


def test_연결정보_저장은_디스크에_확정한_뒤_갈아끼운다():
    """이 파일에는 AI 연결 토큰과 권한이 들어 있다. 전원이 나갔을 때 반쪽만 남으면
    _load_unlocked가 예외를 내고 연결 화면 자체가 안 열린다."""
    with open("backend/agent_connections.py", encoding="utf-8") as handle:
        source = handle.read()
    start = source.index("def _atomic_write")
    body = source[start:start + 1400]
    body = "\n".join(line for line in body.splitlines()
                     if not line.strip().startswith("#"))   # 주석에 걸리지 않게
    assert "flush()" in body and "fsync(" in body, \
        "AI 연결 정보 저장이 디스크에 확정되지 않고 이름만 바꿉니다"
