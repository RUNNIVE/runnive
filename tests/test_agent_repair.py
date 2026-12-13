# SPDX-FileCopyrightText: 2026 ORNel
# SPDX-License-Identifier: GPL-3.0-only
"""AI가 실패를 읽고 수정안을 내고, 사람이 답하고, 그 결과가 정확히 기록되는지."""

import json
import os
import tempfile
import threading
import time

from backend.agent_repair import (
    BRIEF_STEPS, MAX_FIELD_CHARS, MAX_HISTORY, MAX_PATCH_CHARS, MAX_PENDING,
    MAX_REASON_CHARS, RepairError, RepairStore)


def _package(root, failure_id, **overrides):
    folder = os.path.join(root, failure_id)
    os.makedirs(folder, exist_ok=True)
    payload = {
        "schema": 1,
        "failure": {
            "at": time.time(), "kind": "target_not_found", "macro_name": "내매크로",
            "action_name": "로그인 버튼 찾기", "action_index": 6, "cycle_name": "로그인",
            "why": "저장된 대상을 지금 화면에서 찾지 못했습니다.",
            "outcome": "매크로 정지",
            "detail": {"요구 유사도": "90%", "최고 탐지 유사도": "46.2%"},
        },
        "recent_steps": [{"id": i, "time": time.time(), "message": f"단계 {i}", "count": 1}
                         for i in range(40)],
        "macro_summary": {"action_count": 12},
        "environment": {"ornel_build": "test"},
        "files": {"screenshot": "screenshot.png", "targets": ["target_1.png"]},
    }
    payload.update(overrides)
    with open(os.path.join(folder, "failure.json"), "w", encoding="utf-8") as handle:
        json.dump(payload, handle, ensure_ascii=False)
    return folder


def root_of(folder):
    return os.path.join(folder, "Failures")


def _store(root):
    os.makedirs(root, exist_ok=True)
    return RepairStore(root)


# ── 에이전트가 읽는 쪽 ──────────────────────────────────────────────────────

def test_최근_실패_목록은_요약만_준다():
    """어느 실패를 볼지 고르는 단계다. 여기서 스크린샷까지 실어 보내면
    고르기도 전에 토큰이 다 나간다."""
    with tempfile.TemporaryDirectory() as folder:
        root = os.path.join(folder, "Failures")
        _package(root, "2026-08-11_100000_내매크로")
        store = _store(root)

        items = store.list_failures()
        assert len(items) == 1
        item = items[0]
        assert item["macro"] == "내매크로"
        assert item["why"].startswith("저장된 대상")
        assert "recent_steps" not in item and "files" not in item
        assert item["repair_state"] == "none"


def test_옛실패를_수리해도_최신실패_앞으로_되살아나지_않는다():
    """수리 이력은 failure.json을 원자 교체하므로 패키지 폴더 수정 시각이 바뀐다.
    폴더 mtime으로 정렬하면 방금 수리한 옛 실패를 방금 발생한 실패로 잘못 안내한다."""
    with tempfile.TemporaryDirectory() as folder:
        root = os.path.join(folder, "Failures")
        old = _package(root, "old", failure={"at": 100.0, "macro_name": "옛실패"})
        new = _package(root, "new", failure={"at": 200.0, "macro_name": "새실패"})
        os.utime(new, (200.0, 200.0))
        # 실제 record()의 원자 교체처럼 오래된 패키지의 디렉터리 시간만 새로워진 상황.
        os.utime(old, (300.0, 300.0))

        items = _store(root).list_failures()

        assert [item["failure_id"] for item in items[:2]] == ["new", "old"], items


def test_context는_기본으로_실패_직전만_주고_전체는_요청해야_준다():
    """전체 로그를 무조건 보내지 말라는 것이 이 기능의 전제다."""
    with tempfile.TemporaryDirectory() as folder:
        root = os.path.join(folder, "Failures")
        _package(root, "f1")
        store = _store(root)

        brief = store.context_for("f1")
        assert len(brief["recent_steps"]) == BRIEF_STEPS
        assert brief["steps_omitted"] == 40 - BRIEF_STEPS
        assert "macro_summary" not in brief

        full = store.context_for("f1", "full")
        assert len(full["recent_steps"]) == 40
        assert full["macro_summary"]["action_count"] == 12


def test_context는_이미지를_실어보내지_않고_경로만_준다():
    with tempfile.TemporaryDirectory() as folder:
        root = os.path.join(folder, "Failures")
        _package(root, "f1")
        store = _store(root)

        context = store.context_for("f1")
        assert context["files"]["screenshot"].endswith("screenshot.png")
        assert context["target_images"][0].endswith("target_1.png")
        # 내용이 아니라 경로여야 한다.
        assert "base64" not in json.dumps(context)


def test_context의_파일경로는_실패패키지_밖을_가리키지_않는다():
    """failure.json은 로컬 파일이지만 진단 ZIP 복사·수동 편집을 거칠 수 있다.
    상대경로를 그대로 합치면 AI에게 실패 폴더 밖의 임의 파일 경로를 건네게 된다."""
    with tempfile.TemporaryDirectory() as folder:
        root = os.path.join(folder, "Failures")
        package = _package(root, "f1", files={
            "screenshot": os.path.join("..", "..", "outside.txt"),
            "targets": ["target.png", os.path.join("..", "secret.txt")],
        })
        context = _store(root).context_for("f1")

        assert context["files"]["screenshot"] is None
        assert context["target_images"] == [os.path.join(package, "target.png")]
        assert all(os.path.commonpath((package, path)) == package
                   for path in context["target_images"])


def test_손상된_수리이력_마지막항목이_실패목록_전체를_깨뜨리지_않는다():
    """부분 손상된 repairs 배열의 마지막 값이 객체가 아니면 find_failures 전체가
    AttributeError로 실패했다. 읽을 수 있는 마지막 상태까지만 보수적으로 사용한다."""
    with tempfile.TemporaryDirectory() as folder:
        root = os.path.join(folder, "Failures")
        _package(root, "f1", repairs=[{"state": "rehearsed"}, None])

        items = _store(root).list_failures()

        assert items[0]["repair_state"] == "rehearsed"


def test_구조가_손상된_실패패키지_하나가_정상_실패목록을_막지_않는다():
    """JSON 문법은 맞아도 루트가 배열이거나 내부 필드가 다른 형식일 수 있다.
    한 패키지의 부분 손상 때문에 find_failures 전체가 예외로 끝나면 수리 진입점이 사라진다."""
    with tempfile.TemporaryDirectory() as folder:
        root = os.path.join(folder, "Failures")
        _package(root, "good")
        malformed_root = _package(root, "bad-root")
        with open(os.path.join(malformed_root, "failure.json"), "w", encoding="utf-8") as handle:
            json.dump(["문법은 맞지만 객체가 아님"], handle, ensure_ascii=False)
        _package(
            root, "bad-fields", failure="손상", recent_steps={"not": "a list"},
            files=["not", "an", "object"], repairs={"not": "a list"},
        )

        store = _store(root)
        items = store.list_failures()
        full = store.context_for("bad-fields", "full")

        assert {item["failure_id"] for item in items} == {"good", "bad-fields"}
        assert next(item for item in items if item["failure_id"] == "good")["macro"] == "내매크로"
        assert full["failure"] == {}
        assert full["recent_steps"] == []
        assert full["files"]["screenshot"] is None
        assert full["repairs"] == []


def test_정리중_사라진_실패폴더하나가_남은_실패목록을_막지_않는다():
    """보관 상한 정리가 listdir 직후 폴더를 지울 수 있다. 정렬용 getmtime 실패를
    전체 조회 실패로 만들면 남아 있는 최신 실패까지 AI가 찾지 못한다."""
    import backend.agent_repair as repair_module

    with tempfile.TemporaryDirectory() as folder:
        root = os.path.join(folder, "Failures")
        _package(root, "good")
        vanishing = _package(root, "vanishing")
        original_getmtime = repair_module.os.path.getmtime

        def disappearing_getmtime(path):
            if os.path.abspath(path) == os.path.abspath(vanishing):
                raise FileNotFoundError(path)
            return original_getmtime(path)

        repair_module.os.path.getmtime = disappearing_getmtime
        try:
            items = _store(root).list_failures()
        finally:
            repair_module.os.path.getmtime = original_getmtime

        assert [item["failure_id"] for item in items] == ["good"]


def test_없는_실패를_물으면_분명히_알려준다():
    with tempfile.TemporaryDirectory() as folder:
        store = _store(os.path.join(folder, "Failures"))
        try:
            store.context_for("있을리없음")
        except RepairError as exc:
            assert exc.code == "failure_not_found"
        else:
            raise AssertionError("없는 실패인데 오류가 나지 않았다")


def test_실패_아이디로_폴더를_벗어날_수_없다():
    with tempfile.TemporaryDirectory() as folder:
        # 루트 바로 위에 우연히 failure.json이 있으면 ID '..'가 실제 패키지처럼
        # 읽혔다. 조회뿐 아니라 수리 이력 기록은 이 파일을 덮어쓸 수도 있다.
        _package(folder, ".")
        store = _store(os.path.join(folder, "Failures"))
        for failure_id in (r"..\..\somewhere", "..", ".", ""):
            try:
                store.context_for(failure_id)
            except RepairError as exc:
                assert exc.code == "failure_not_found"
            else:
                raise AssertionError(f"경로 성분이 통과했다: {failure_id!r}")


# ── 수정안 제출 (적용은 아직 아니다) ────────────────────────────────────────

def _propose(store, **over):
    payload = dict(workflow_id="내매크로.ams", patch="patch text", reason="이미지가 바뀌었습니다",
                   expected_fingerprint="fp-1", target="액션 7", before="유사도 90%",
                   after="유사도 70%", connection="codex")
    payload.update(over)
    return store.propose("f1", **payload)


def test_수정안_제출은_매크로를_바꾸지_않는다():
    """AI가 낸 것이 곧바로 반영되면 확인 절차가 없는 것과 같다."""
    with tempfile.TemporaryDirectory() as folder:
        root = os.path.join(folder, "Failures")
        _package(root, "f1")
        store = _store(root)

        proposal = _propose(store)
        assert proposal["state"] == "proposed"
        assert store.pending()["proposal_id"] == proposal["proposal_id"]
        # 아직 이력에 아무것도 안 남는다 - 제출은 사건이 아니다.
        assert store.history("f1") == []


def test_이유_없는_수정안은_받지_않는다():
    """무엇을 왜 고치는지 없으면 사람이 판단할 수 없다."""
    with tempfile.TemporaryDirectory() as folder:
        root = os.path.join(folder, "Failures")
        _package(root, "f1")
        store = _store(root)
        for bad in ({"reason": ""}, {"patch": "   "}):
            try:
                _propose(store, **bad)
            except RepairError as exc:
                assert exc.code in ("reason_required", "empty_patch")
            else:
                raise AssertionError(f"빈 값이 통과했다: {bad}")


def test_대상_워크플로가_빈_수정안은_성공으로_대기시키지_않는다():
    """빈 workflow_id도 문자열 스키마는 통과한다. 이를 제안 성공으로 받으면 사용자가
    적용을 누른 뒤에야 실패하고, 적용할 수 없는 항목이 제한된 대기열까지 차지한다."""
    with tempfile.TemporaryDirectory() as folder:
        root = os.path.join(folder, "Failures")
        _package(root, "f1")
        store = _store(root)

        try:
            _propose(store, workflow_id="   ")
            raise AssertionError("적용 대상이 없는 수정안을 성공으로 대기시킴")
        except RepairError as exc:
            assert exc.code == "workflow_required"

        assert store.pending_count() == 0


def test_답하지_않은_수정안이_무한정_쌓이지_않는다():
    with tempfile.TemporaryDirectory() as folder:
        root = os.path.join(folder, "Failures")
        _package(root, "f1")
        store = _store(root)
        for _ in range(MAX_PENDING):
            _propose(store)
        try:
            _propose(store)
        except RepairError as exc:
            assert exc.code == "too_many_pending"
        else:
            raise AssertionError("상한 없이 쌓였다")


def test_시간이_지난_수정안은_적용되지_않고_사라진다():
    """timeout이 자동 승인이 되면 안 된다."""
    with tempfile.TemporaryDirectory() as folder:
        root = os.path.join(folder, "Failures")
        _package(root, "f1")
        store = _store(root)
        proposal = _propose(store)
        with store._lock:
            store._pending[proposal["proposal_id"]]["created_at"] -= 100000

        assert store.pending() is None
        assert store.history("f1") == [], "시간이 지났다고 적용된 것으로 기록되면 안 된다"


def test_화면에_남아있던_오래된_수정안도_조회하거나_적용할수없다():
    """pending을 다시 조회할 때만 만료시키면, 화면이 폴링을 멈춘 사이 30분이
    지난 proposal_id를 답변 API가 get/close로 그대로 적용할 수 있었다."""
    with tempfile.TemporaryDirectory() as folder:
        root = os.path.join(folder, "Failures")
        _package(root, "f1")
        store = _store(root)
        proposal = _propose(store)
        with store._lock:
            store._pending[proposal["proposal_id"]]["created_at"] -= 100000
        try:
            store.get(proposal["proposal_id"])
            raise AssertionError("만료된 수정안의 답변 시작이 성공함")
        except RepairError as exc:
            assert exc.code == "proposal_not_found"


def test_만료직전_시작한_수정은_적용후_만료오류로_뒤집히지_않는다():
    """답변 시작(get)은 유효했는데 패치가 끝나는 사이 TTL을 넘었다고 close가
    실패하면, 매크로는 바뀌었지만 화면은 실패라고 말하는 더 위험한 상태가 된다."""
    with tempfile.TemporaryDirectory() as folder:
        root = os.path.join(folder, "Failures")
        _package(root, "f1")
        store = _store(root)
        proposal = _propose(store)
        assert store.get(proposal["proposal_id"])["state"] == "proposed"
        with store._lock:
            store._pending[proposal["proposal_id"]]["created_at"] -= 100000

        rehearsed = store.note_rehearsal(proposal["proposal_id"], {"preview": "ok"})
        closed = store.close(proposal["proposal_id"], "applied")

        assert rehearsed["state"] == "rehearsed"
        assert closed["state"] == "applied"


# ── 결과 기록 ──────────────────────────────────────────────────────────────

def test_사람이_읽어야_하는_칸은_길이를_넘으면_거절한다():
    """**실측으로 잡은 문제.** 이 칸들은 사람이 읽고 판단하라고 있는 자리인데 길이
    제한이 없었다. 30만 자짜리 "왜 고치는지"가 수리 창에 그대로 들어가면 사용자는
    무엇을 승인하는지 읽을 수 없다 - 승인 창이 형식적인 절차가 되는 바로 그 길이다.
    게다가 이 값들은 사용자의 실패 분석 파일과 사람용 HTML에도 그대로 적혔다(2.6MB)."""
    with tempfile.TemporaryDirectory() as folder:
        root = os.path.join(root_of(folder))
        _package(root, "f1")
        store = _store(root)

        for 칸, 상한 in (("reason", MAX_REASON_CHARS), ("target", MAX_FIELD_CHARS),
                        ("before", MAX_FIELD_CHARS), ("after", MAX_FIELD_CHARS),
                        ("patch", MAX_PATCH_CHARS)):
            try:
                _propose(store, **{칸: "가" * (상한 + 1)})
                raise AssertionError(f"{칸}이 한도를 넘었는데 받아들였다")
            except RepairError as exc:
                assert exc.code == "field_too_long", (칸, exc.code)
                # 무엇이 얼마나 긴지 말해줘야 AI가 줄여서 다시 낼 수 있다.
                assert 칸 in exc.message and f"{상한:,}" in exc.message, exc.message
        # 대기열에 아무것도 안 남아야 한다.
        assert store.pending() is None


def test_한도_안의_수정안은_그대로_받는다():
    """거절 규칙이 정상적인 수정안까지 막으면 수리 자체가 안 된다."""
    with tempfile.TemporaryDirectory() as folder:
        root = os.path.join(root_of(folder))
        _package(root, "f1")
        store = _store(root)
        딱맞게 = _propose(store, reason="가" * MAX_REASON_CHARS)
        assert 딱맞게["state"] == "proposed"


def test_수리_이력이_끝없이_쌓이지_않는다():
    """제안-취소를 되풀이하면 failure.json이 계속 커진다(실측: 200번에 201줄).
    최근 것이 답에 가까우므로 오래된 줄부터 버린다."""
    with tempfile.TemporaryDirectory() as folder:
        root = os.path.join(root_of(folder))
        _package(root, "f1")
        store = _store(root)
        for i in range(MAX_HISTORY + 30):
            store.record("f1", {"state": "cancelled", "reason": f"{i}번째"})
        이력 = store.history("f1")
        assert len(이력) == MAX_HISTORY, len(이력)
        # 버리는 쪽이 오래된 것이어야 한다 - 최근 것을 버리면 "지금 어떻게 됐는지"를 잃는다.
        assert 이력[-1]["reason"] == f"{MAX_HISTORY + 29}번째", 이력[-1]


def test_실패_목록은_같은_파일을_두_번_읽지_않는다():
    """정렬하느라 읽고 버린 뒤 부르는 쪽에서 똑같은 파일을 다시 읽었다. 실패가 20개면
    디스크를 40번 읽는다 - AI가 자주 부르는 길이다."""
    with tempfile.TemporaryDirectory() as folder:
        root = os.path.join(root_of(folder))
        for i in range(5):
            _package(root, f"f{i}")
        store = _store(root)

        원래 = RepairStore._read_package
        횟수 = []
        RepairStore._read_package = lambda self, f: (횟수.append(f), 원래(self, f))[1]
        try:
            목록 = store.list_failures(10)
        finally:
            RepairStore._read_package = 원래
        assert len(목록) == 5, 목록
        assert len(횟수) == 5, f"실패 5개를 읽는 데 {len(횟수)}번 읽었다"


def test_실패_기록도_디스크에_밀어_넣은_뒤_바꿔치기한다():
    """이 파일은 며칠 뒤에 "그 실패 그때 어떻게 됐지"의 유일한 답이다. 전원이 끊겼을 때
    빈 파일이 그것을 덮어쓴 채로 남으면 안 된다."""
    import inspect
    from backend.agent_repair import _atomic_write
    소스 = inspect.getsource(_atomic_write)
    assert "flush()" in 소스 and "fsync" in 소스, 소스


def test_취소한_수정안은_해결됨으로_기록되지_않는다():
    """며칠 뒤 이 실패를 다시 열었을 때 '고쳐졌다'고 적혀 있는데 실제로는
    적용되지 않았다면, 그건 기록이 없는 것보다 나쁘다."""
    with tempfile.TemporaryDirectory() as folder:
        root = os.path.join(folder, "Failures")
        _package(root, "f1")
        store = _store(root)
        proposal = _propose(store)

        store.close(proposal["proposal_id"], "cancelled")
        store.record("f1", {"state": "cancelled", "agent": "codex",
                            "reason": "이미지가 바뀌었습니다"})

        history = store.history("f1")
        assert len(history) == 1
        assert history[0]["state"] == "cancelled"
        assert store.list_failures()[0]["repair_state"] == "cancelled"
        assert not any(h["state"] == "applied" for h in history)


def test_적용한_수정안은_되돌릴_버전과_함께_남는다():
    with tempfile.TemporaryDirectory() as folder:
        root = os.path.join(folder, "Failures")
        _package(root, "f1")
        store = _store(root)
        proposal = _propose(store)
        store.note_rehearsal(proposal["proposal_id"], {"preview": "ok"})
        store.close(proposal["proposal_id"], "applied")
        store.record("f1", {"state": "applied", "agent": "codex", "mode": "offline",
                            "reason": "이미지가 바뀌었습니다", "target": "액션 7",
                            "before": "유사도 90%", "after": "유사도 70%",
                            "rehearsal": {"preview": "ok"}, "version_id": "0007",
                            "workflow_id": "내매크로.ams"})

        entry = store.history("f1")[0]
        assert entry["state"] == "applied"
        assert entry["version_id"] == "0007", "되돌릴 지점이 없으면 복구를 못 한다"
        assert entry["rehearsal"] == {"preview": "ok"}
        assert entry["before"] and entry["after"], "무엇이 바뀌었는지 남아야 한다"


def test_수리_이력은_실패_패키지_안에_남는다():
    """별도의 이력 시스템을 만들지 않는다. 며칠 뒤 그 폴더만 열면 다 있어야 한다."""
    with tempfile.TemporaryDirectory() as folder:
        root = os.path.join(folder, "Failures")
        pkg = _package(root, "f1")
        store = _store(root)
        store.record("f1", {"state": "applied", "agent": "codex", "reason": "고침"})

        with open(os.path.join(pkg, "failure.json"), encoding="utf-8") as handle:
            saved = json.load(handle)
        assert saved["repairs"][0]["state"] == "applied"
        # 원래 내용이 사라지면 안 된다.
        assert saved["failure"]["action_name"] == "로그인 버튼 찾기"
        assert len(saved["recent_steps"]) == 40


def test_수리_이력은_사람용_HTML에도_즉시_반영된다():
    """실패 폴더에서 사용자가 여는 것은 failure.json이 아니라 HTML이다.
    JSON만 고치면 실제 적용된 수리도 보고서에는 영원히 없는 것으로 보인다."""
    from backend import failure_package

    with tempfile.TemporaryDirectory() as folder:
        root = os.path.join(folder, "Failures")
        package = _package(root, "f1")
        json_path = os.path.join(package, "failure.json")
        with open(json_path, encoding="utf-8") as handle:
            payload = json.load(handle)
        report_path = os.path.join(package, failure_package.REPORT_NAME)
        with open(report_path, "w", encoding="utf-8") as handle:
            handle.write(failure_package._render_report(payload))

        _store(root).record("f1", {
            "state": "applied", "agent": "codex", "reason": "이미지 조건을 수정함",
        })

        with open(report_path, encoding="utf-8") as handle:
            report = handle.read()
        assert "AI 수리 이력" in report
        assert "이미지 조건을 수정함" in report
        assert "적용됨" in report


def test_수리_이력도_저장전에_사용자정보와_자격증명을_가린다():
    """최초 실패 자료만 가리고 나중 수리 사유를 원문으로 쓰면, 같은 진단 폴더에
    자격증명이 다시 들어가 '개인정보 자동 마스킹' 약속이 조용히 깨진다."""
    import backend.server as server

    captured = []

    class _Repair:
        def record(self, failure_id, entry):
            captured.append((failure_id, entry))

    original_repair = server.agent_repair
    original_scrub = server.scrub_secrets
    original_sanitize = server.diagnostics._sanitize_value
    server.agent_repair = _Repair()
    server.scrub_secrets = lambda value: {
        **value, "reason": str(value.get("reason", "")).replace("SECRET-123456", "●●●●")}
    server.diagnostics._sanitize_value = lambda value: {
        **value, "before": str(value.get("before", "")).replace("C:\\Users\\tester", "%USERPROFILE%")}
    try:
        warning = server._record_agent_repair_history("f1", {
            "reason": "token=SECRET-123456",
            "before": r"C:\Users\tester\work",
        })
    finally:
        server.agent_repair = original_repair
        server.scrub_secrets = original_scrub
        server.diagnostics._sanitize_value = original_sanitize

    assert warning is None
    assert captured == [("f1", {
        "reason": "token=●●●●", "before": r"%USERPROFILE%\work",
    })]


def test_동시에_끝난_수리결과도_둘_다_실패패키지에_남는다():
    """두 스레드가 같은 failure.json을 함께 읽고 각각 한 줄을 쓰면 둘 다 성공을
    반환하면서 마지막 한 줄만 남았다. 읽기-추가-교체 전체를 직렬화해야 한다."""
    with tempfile.TemporaryDirectory() as folder:
        root = os.path.join(folder, "Failures")
        _package(root, "f1", repairs=[])
        store = _store(root)
        first_read = threading.Event()
        release_first = threading.Event()
        original_read = store._read_package

        def delayed_read(package_folder):
            payload = original_read(package_folder)
            if threading.current_thread().name == "first-repair" and not first_read.is_set():
                first_read.set()
                release_first.wait(2)
            return payload

        store._read_package = delayed_read
        errors = []

        def record(agent):
            try:
                store.record("f1", {"state": "applied", "agent": agent})
            except Exception as exc:
                errors.append(exc)

        first = threading.Thread(target=record, args=("A",), name="first-repair")
        second = threading.Thread(target=record, args=("B",), name="second-repair")
        first.start()
        assert first_read.wait(1)
        second.start()
        time.sleep(0.05)
        release_first.set()
        first.join(2)
        second.join(2)

        assert not errors, errors
        assert sorted(item["agent"] for item in store.history("f1")) == ["A", "B"]


def test_같은_AI수정안을_동시에_적용해도_워크플로는_한번만_바뀐다():
    """적용 버튼을 두 번 누르거나 요청이 재전송되면 둘 다 proposal을 읽을 수 있다.
    패치 뒤에야 대기열에서 지우면 매크로는 두 번 바뀌고 한 요청은 예외로 끝난다."""
    import backend.server as server

    with tempfile.TemporaryDirectory() as folder:
        root = os.path.join(folder, "Failures")
        _package(root, "f1")
        repair = _store(root)
        proposal = _propose(repair)
        patch_started = threading.Event()
        release_patch = threading.Event()

        class WorkflowStore:
            def __init__(self):
                self.patch_calls = 0
                self.lock = threading.Lock()

            def get_source(self, _workflow_id):
                return {"fingerprint": "fp-1"}

            def patch(self, _workflow_id, _patch, *, expected_fingerprint):
                assert expected_fingerprint == "fp-1"
                with self.lock:
                    self.patch_calls += 1
                patch_started.set()
                release_patch.wait(2)
                return {"fingerprint": "fp-2"}

        workflows = WorkflowStore()
        real_values = (
            server.agent_repair, server.workflow_versions,
            server._workflow_store_or_error, server._not_desktop_window,
            server.broadcast_status, server.broadcast_state_update,
        )
        server.agent_repair = repair
        server.workflow_versions = type("Versions", (), {"list": lambda _self, _name: []})()
        server._workflow_store_or_error = lambda: workflows
        server._not_desktop_window = lambda _request: None
        server.broadcast_status = lambda _message: None
        server.broadcast_state_update = lambda: None
        results = []
        errors = []

        def apply():
            try:
                results.append(server.local_answer_repair(
                    server.RepairAnswerRequest(
                        proposal_id=proposal["proposal_id"], action="apply"),
                    object(),
                ))
            except Exception as exc:
                errors.append(exc)

        first = threading.Thread(target=apply)
        second = threading.Thread(target=apply)
        try:
            first.start()
            assert patch_started.wait(1), "첫 적용이 패치까지 도달하지 못함"
            second.start()
            time.sleep(0.05)
            release_patch.set()
            first.join(2)
            second.join(2)
        finally:
            release_patch.set()
            (server.agent_repair, server.workflow_versions,
             server._workflow_store_or_error, server._not_desktop_window,
             server.broadcast_status, server.broadcast_state_update) = real_values

        assert not first.is_alive() and not second.is_alive()
        assert not errors, errors
        assert workflows.patch_calls == 1, "같은 AI 수정안이 매크로를 두 번 패치함"
        assert len(results) == 2


def test_AI수정안을_낸_뒤_워크플로가_바뀌면_오래된_패치를_적용하지_않는다():
    """AI가 본 버전과 사용자가 승인하는 시점의 버전이 다르면 다시 읽어야 한다.
    승인 순간의 최신 지문을 오래된 패치에 대신 붙이면 충돌 검사가 무력화된다."""
    import backend.server as server
    from backend.agent_workflows import WorkflowStoreError

    with tempfile.TemporaryDirectory() as folder:
        root = os.path.join(folder, "Failures")
        _package(root, "f1")
        repair = _store(root)
        proposal = _propose(repair, expected_fingerprint="fp-old")

        class WorkflowStore:
            def __init__(self):
                self.patch_calls = 0

            def get_source(self, _workflow_id):
                return {"fingerprint": "fp-new"}

            def preview_patch(self, _workflow_id, _patch, *, expected_fingerprint):
                if expected_fingerprint != "fp-new":
                    raise WorkflowStoreError(
                        "workflow_conflict",
                        "워크플로가 조회한 뒤 변경되었습니다. 다시 읽고 수정해 주세요.",
                        409,
                    )
                return {"status": "preview"}

            def patch(self, _workflow_id, _patch, *, expected_fingerprint):
                if expected_fingerprint != "fp-new":
                    raise WorkflowStoreError(
                        "workflow_conflict",
                        "워크플로가 조회한 뒤 변경되었습니다. 다시 읽고 수정해 주세요.",
                        409,
                    )
                self.patch_calls += 1
                return {"fingerprint": "fp-applied"}

        workflows = WorkflowStore()
        real_values = (
            server.agent_repair, server.workflow_versions,
            server._workflow_store_or_error, server._not_desktop_window,
            server.broadcast_status, server.broadcast_state_update,
        )
        server.agent_repair = repair
        server.workflow_versions = type("Versions", (), {"list": lambda _self, _name: []})()
        server._workflow_store_or_error = lambda: workflows
        server._not_desktop_window = lambda _request: None
        server.broadcast_status = lambda _message: None
        server.broadcast_state_update = lambda: None
        try:
            rehearsal = server.local_answer_repair(
                server.RepairAnswerRequest(
                    proposal_id=proposal["proposal_id"], action="rehearse"),
                object(),
            )
            result = server.local_answer_repair(
                server.RepairAnswerRequest(
                    proposal_id=proposal["proposal_id"], action="apply"),
                object(),
            )
        finally:
            (server.agent_repair, server.workflow_versions,
             server._workflow_store_or_error, server._not_desktop_window,
             server.broadcast_status, server.broadcast_state_update) = real_values

        assert rehearsal.status_code == 409
        assert result.status_code == 409
        assert workflows.patch_calls == 0, "바뀐 워크플로에 오래된 AI 패치를 적용함"
        assert repair.pending_count() == 1, "충돌한 수정안은 다시 검토할 수 있어야 함"


def test_AI수정은_성공했는데_이력기록만_실패해도_적용실패라고_거짓보고하지_않는다():
    """워크플로 패치 뒤의 실패 패키지 기록은 부가 작업이다. 디스크 문제로 그 기록만
    실패했을 때 요청까지 예외가 되면, 이미 바뀐 매크로를 안 바뀐 것으로 오해한다."""
    import backend.server as server

    with tempfile.TemporaryDirectory() as folder:
        root = os.path.join(folder, "Failures")
        _package(root, "f1")
        repair = _store(root)
        proposal = _propose(repair)

        class WorkflowStore:
            def __init__(self):
                self.patch_calls = 0

            def get_source(self, _workflow_id):
                return {"fingerprint": "fp-1"}

            def patch(self, _workflow_id, _patch, *, expected_fingerprint):
                assert expected_fingerprint == "fp-1"
                self.patch_calls += 1
                return {"fingerprint": "fp-2"}

        workflows = WorkflowStore()
        repair.record = lambda *_args, **_kwargs: (_ for _ in ()).throw(
            OSError("failure.json 쓰기 실패"))
        real_values = (
            server.agent_repair, server.workflow_versions,
            server._workflow_store_or_error, server._not_desktop_window,
            server.broadcast_status, server.broadcast_state_update,
        )
        server.agent_repair = repair
        server.workflow_versions = type("Versions", (), {"list": lambda _self, _name: []})()
        server._workflow_store_or_error = lambda: workflows
        server._not_desktop_window = lambda _request: None
        server.broadcast_status = lambda _message: None
        server.broadcast_state_update = lambda: None
        try:
            result = server.local_answer_repair(
                server.RepairAnswerRequest(
                    proposal_id=proposal["proposal_id"], action="apply"),
                object(),
            )
        finally:
            (server.agent_repair, server.workflow_versions,
             server._workflow_store_or_error, server._not_desktop_window,
             server.broadcast_status, server.broadcast_state_update) = real_values

        assert workflows.patch_calls == 1
        assert result["status"] == "applied", result
        assert result.get("warning"), "이력 기록 실패는 숨기지 말고 적용 성공과 구분해 알려야 함"


def test_사람용_보고서가_적용_여부를_정확히_말한다():
    from backend.failure_package import _repairs_html

    applied = _repairs_html([{"state": "applied", "at": time.time(), "agent": "codex",
                              "reason": "고침", "target": "액션 7"}])
    assert "적용됨" in applied and "매크로가 실제로 바뀌었습니다" in applied

    cancelled = _repairs_html([{"state": "cancelled", "at": time.time(), "agent": "codex",
                                "reason": "고침"}])
    assert "취소됨" in cancelled
    assert "사용자가 적용하지 않았습니다" in cancelled
    assert "적용되었습니다" not in cancelled, "취소인데 적용된 것처럼 읽힌다"

    assert _repairs_html([]) == "", "이력이 없으면 아무것도 안 붙는다"
