# SPDX-FileCopyrightText: 2026 ORNel
# SPDX-License-Identifier: GPL-3.0-only
"""AI 작성 저장소는 편집 엔진 없이 검증하고 파일을 원자적으로 관리해야 한다."""

import json
import os
import tempfile
import threading

from backend.agent_workflows import AgentWorkflowStore, WorkflowStoreError


class _Script:
    @staticmethod
    def parse_script(text, assets_dir=None):
        if "INVALID" in text:
            raise ValueError("잘못된 문법")
        return {"actions": {}, "cycles": [{"name": text.strip(), "actions": []}],
                "conditions": [], "global_sequence": [{"type": "cycle", "cycle_index": 0}],
                "variables": {} if "변수없음" in text else {"결과": 0}}

    @staticmethod
    def outline_state(data):
        return {"사이클": [c["name"] for c in data["cycles"]]}

    @staticmethod
    def check_state(data):
        return []

    @staticmethod
    def patch_script(text, base, assets_dir=None, collect_errors=False):
        result = json.loads(json.dumps(base))
        result["cycles"][0]["name"] = text.strip()
        if "변수없음" in text:
            result["variables"] = {}
        return (result, []) if collect_errors else result

    @staticmethod
    def diff_states(_before, _after):
        return {"changed": True}

    @staticmethod
    def generate_script(data, assets_dir=None):
        return data["cycles"][0]["name"]


def _store(folder):
    return AgentWorkflowStore(folder, os.path.join(folder, "assets"), script_module=_Script)


def test_agent_workflow_검증후_편집엔진없이_새파일을_만든다():
    with tempfile.TemporaryDirectory() as folder:
        store = _store(folder)
        result = store.create("월간 보고", "원본")
        assert result["id"] == "월간 보고.ams"
        assert store.get_source(result["id"])["script"] == "원본\n"
        try:
            store.create("월간 보고", "덮어씀")
            assert False, "명시하지 않은 덮어쓰기가 허용됨"
        except WorkflowStoreError as exc:
            assert exc.code == "workflow_exists"


def test_agent_workflow_메타데이터를_생략해도_생성직후_찾아_실행할수있다():
    """create_workflow의 metadata는 선택 항목이다. 생략했을 때 .ams만 만들고
    카탈로그를 건너뛰면 성공 응답 직후 run_workflow가 workflow_not_found가 된다."""
    with tempfile.TemporaryDirectory() as folder:
        store = _store(folder)
        created = store.create("기본 작업", "원본")

        metadata = store.metadata_for(created["id"])
        assert metadata is not None
        assert metadata["name"] == "기본 작업"
        assert store.resolve(created["id"])["id"] == created["id"]
        assert store.find("기본 작업")["workflows"][0]["id"] == created["id"]


def test_agent_workflow_메타데이터없는_덮어쓰기는_기존설명을_보존한다():
    """본문만 고치는 create_workflow 호출은 기존 검색 별칭과 입력 계약을 지워서는
    안 된다. 기본 메타데이터 자동 생성은 카탈로그가 없는 파일에만 적용한다."""
    with tempfile.TemporaryDirectory() as folder:
        store = _store(folder)
        created = store.create("기존 작업", "원본", metadata={
            "description": "유지할 설명",
            "aliases": ["별칭"],
        })
        store.create(
            "기존 작업", "수정", overwrite=True,
            expected_fingerprint=created["fingerprint"],
        )

        metadata = store.metadata_for(created["id"])
        assert metadata["description"] == "유지할 설명"
        assert metadata["aliases"] == ["별칭"]


def test_agent_workflow_수정은_fingerprint_충돌과_경로이탈을_막는다():
    with tempfile.TemporaryDirectory() as folder:
        store = _store(folder)
        created = store.create("업무", "원본")
        try:
            store.patch("업무.ams", "수정", expected_fingerprint="stale")
            assert False, "낡은 지문으로 수정됨"
        except WorkflowStoreError as exc:
            assert exc.code == "workflow_conflict"
        changed = store.patch(
            "업무.ams", "수정", expected_fingerprint=created["fingerprint"])
        assert changed["status"] == "patched"
        assert store.get_source("업무.ams")["script"] == "수정\n"
        try:
            store.create("..\\밖", "내용")
            assert False, "저장 폴더 밖 경로가 허용됨"
        except WorkflowStoreError as exc:
            assert exc.code == "invalid_workflow_name"


def test_agent_workflow_동시패치는_같은_fingerprint로_한번만_저장한다():
    with tempfile.TemporaryDirectory() as folder:
        store = _store(folder)
        created = store.create("동시 작업", "원본")
        barrier = threading.Barrier(3)
        results = []

        def patch(value):
            barrier.wait()
            try:
                results.append(store.patch(
                    "동시 작업.ams", value,
                    expected_fingerprint=created["fingerprint"],
                )["status"])
            except WorkflowStoreError as exc:
                results.append(exc.code)

        workers = [threading.Thread(target=patch, args=(value,)) for value in ("수정 A", "수정 B")]
        for worker in workers:
            worker.start()
        barrier.wait()
        for worker in workers:
            worker.join()

        assert sorted(results) == ["patched", "workflow_conflict"]


def test_agent_workflow_패치는_fingerprint를_생략할수없다():
    with tempfile.TemporaryDirectory() as folder:
        store = _store(folder)
        store.create("업무", "원본")
        try:
            store.patch("업무.ams", "수정")
            assert False, "지문 없는 패치가 저장됨"
        except WorkflowStoreError as exc:
            assert exc.code == "fingerprint_required"


def test_agent_workflow_전체교체도_최신_fingerprint를_요구한다():
    with tempfile.TemporaryDirectory() as folder:
        store = _store(folder)
        created = store.create("업무", "원본")
        for fingerprint, expected_code in (
            (None, "fingerprint_required"), ("stale", "workflow_conflict"),
        ):
            try:
                store.create(
                    "업무", "교체", overwrite=True,
                    expected_fingerprint=fingerprint,
                )
                assert False, "지문 보호 없이 전체 교체됨"
            except WorkflowStoreError as exc:
                assert exc.code == expected_code
        replaced = store.create(
            "업무", "교체", overwrite=True,
            expected_fingerprint=created["fingerprint"],
        )
        assert replaced["status"] == "saved"


def test_agent_workflow_자연어별칭과_타입입력을_카탈로그에_기억한다():
    with tempfile.TemporaryDirectory() as folder:
        store = _store(folder)
        created = store.create("월간보고", "원본", metadata={
            "name": "거래처 월간 보고서",
            "description": "거래처별 보고서를 내려받아 정리",
            "aliases": ["이번 달 보고서 처리해", "거래처 보고 작업"],
            "input_schema": {
                "거래처": {"type": "string", "required": True},
                "월": {"type": "integer", "default": 8},
            },
        })
        assert created["metadata"]["name"] == "거래처 월간 보고서"
        found = store.find("이번 달 보고서 처리해")
        assert found["workflows"][0]["id"] == "월간보고.ams"
        resolved = store.resolve("거래처 보고 작업")
        values = store.validate_inputs(resolved, {"거래처": "오픈AI"})
        assert values == {"거래처": "오픈AI", "월": 8}
        try:
            store.validate_inputs(resolved, {"거래처": 123})
            assert False, "문자열 입력에 숫자가 허용됨"
        except WorkflowStoreError as exc:
            assert exc.code == "invalid_input_type"


def test_agent_workflow_잘못된_입력규칙을_저장전에_거부한다():
    """직접 .ams를 만드는 경로는 간단 워크플로 컴파일러를 지나지 않는다.
    타입 오타·문자열 required·거짓 날짜가 저장되면 실행할 때 검사가 꺼지거나
    선택 입력이 필수로 바뀌므로, 카탈로그에 쓰기 전에 계약 자체를 거부해야 한다."""
    cases = [
        {"횟수": {"type": "integre"}},
        {"선택": {"type": "string", "required": "false"}},
        {"날짜": {"type": "date", "default": "2030-02-30"}},
        {"색상": {"type": "string", "enum": "빨강,초록"}},
        {"비율": {"type": "number", "default": float("inf")}},
    ]
    with tempfile.TemporaryDirectory() as folder:
        store = _store(folder)
        for index, input_schema in enumerate(cases):
            name = f"잘못된 입력 규칙 {index}"
            try:
                store.create(name, "원본", metadata={"input_schema": input_schema})
                raise AssertionError(f"잘못된 입력 규칙이 저장됨: {input_schema!r}")
            except WorkflowStoreError as exc:
                assert exc.code == "invalid_metadata", (input_schema, exc.code)
            assert not os.path.exists(os.path.join(folder, name + ".ams"))


def test_agent_workflow_옛_카탈로그의_잘못된_입력규칙도_실행전에_거부한다():
    """업데이트 전에 저장된 카탈로그는 저장 시 검사를 다시 받지 않는다.
    알 수 없는 타입이면 어떤 값도 통과시키던 동작을 실행 직전에도 막아야 한다."""
    metadata = {"input_schema": {"횟수": {"type": "integre"}}}
    try:
        AgentWorkflowStore.validate_inputs(metadata, {"횟수": []})
        raise AssertionError("알 수 없는 타입이 검사를 끄고 배열 입력을 허용함")
    except WorkflowStoreError as exc:
        assert exc.code == "invalid_metadata"


def test_agent_workflow_날짜입력은_실제_달력날짜여야한다():
    """date가 단순 문자열 검사면 2월 30일도 실행 입력으로 들어가 이후 파일명이나
    검색 조건이 조용히 잘못된다. 저장된 옛 계약에도 실제 날짜 검사를 적용한다."""
    metadata = {"input_schema": {"날짜": {"type": "date"}}}
    try:
        AgentWorkflowStore.validate_inputs(metadata, {"날짜": "2030-02-30"})
        raise AssertionError("존재하지 않는 날짜가 실행 입력으로 허용됨")
    except WorkflowStoreError as exc:
        assert exc.code == "invalid_input_type"


def test_agent_workflow_만들수없는_출력계약을_저장전에_거부한다():
    """고급 create_workflow도 간단 저장과 같은 출력 계약을 지켜야 한다.
    지원하지 않는 source나 없는 변수를 허용하면 실행이 끝난 뒤에야 실패한다."""
    cases = [
        {"응답": {"source": "literal", "value": "완료"}},
        {"응답": {"source": "variable", "variable": "없는 변수"}},
        {"응답": 123},
    ]
    with tempfile.TemporaryDirectory() as folder:
        store = _store(folder)
        for index, output_schema in enumerate(cases):
            name = f"잘못된 출력 계약 {index}"
            try:
                store.create(name, "원본", metadata={"output_schema": output_schema})
                raise AssertionError(f"만들 수 없는 출력 계약이 저장됨: {output_schema!r}")
            except WorkflowStoreError as exc:
                assert exc.code == "invalid_metadata", (output_schema, exc.code)
            assert not os.path.exists(os.path.join(folder, name + ".ams"))

        valid = store.create(
            "올바른 출력 계약", "원본",
            metadata={"output_schema": {"응답": "결과"}},
        )
        assert valid["metadata"]["output_schema"] == {"응답": "결과"}


def test_agent_workflow_메타데이터변경도_없는_출력변수를_거부한다():
    """set_workflow_metadata는 이미 저장된 본문을 기준으로 출력 변수를 확인해야 한다.
    객체 모양만 맞는 계약을 받아 성공이라고 하면 다음 실행이 마지막에 실패한다."""
    with tempfile.TemporaryDirectory() as folder:
        store = _store(folder)
        created = store.create("출력 변경", "원본")
        try:
            store.set_metadata(created["id"], {
                "output_schema": {"응답": "없는 변수"},
            })
            raise AssertionError("본문에 없는 결과 변수를 메타데이터로 등록함")
        except WorkflowStoreError as exc:
            assert exc.code == "invalid_metadata"


def test_agent_workflow_본문덮어쓰기가_기존_출력계약을_깨뜨리지_않는다():
    """metadata를 생략한 본문 교체는 기존 계약을 보존한다. 새 본문이 그 계약의
    변수를 없앴다면 저장을 거부해야지, 카탈로그만 옛 상태로 남겨서는 안 된다."""
    with tempfile.TemporaryDirectory() as folder:
        store = _store(folder)
        created = store.create(
            "출력 보존", "원본", metadata={"output_schema": {"응답": "결과"}})
        try:
            store.create(
                "출력 보존", "변수없음", overwrite=True,
                expected_fingerprint=created["fingerprint"],
            )
            raise AssertionError("기존 출력 계약을 만들 수 없는 본문으로 교체함")
        except WorkflowStoreError as exc:
            assert exc.code == "invalid_metadata"
        assert store.get_source(created["id"])["script"] == "원본\n"


def test_agent_workflow_패치와_데이터교체도_기존_출력계약을_깨뜨리지_않는다():
    """부분 패치와 AI 수리의 replace_data도 본문 저장 경로다. 둘만 계약 검사를
    우회하면 create에서 막은 동일한 손상이 다른 도구를 통해 다시 들어온다."""
    with tempfile.TemporaryDirectory() as folder:
        store = _store(folder)
        created = store.create(
            "출력 패치", "원본", metadata={"output_schema": {"응답": "결과"}})

        for operation in (
            lambda: store.preview_patch(
                created["id"], "변수없음",
                expected_fingerprint=created["fingerprint"]),
            lambda: store.patch(
                created["id"], "변수없음",
                expected_fingerprint=created["fingerprint"]),
            lambda: store.replace_data(
                created["id"], {
                    "actions": {},
                    "cycles": [{"name": "변수없음", "actions": []}],
                    "conditions": [],
                    "global_sequence": [{"type": "cycle", "cycle_index": 0}],
                    "variables": {},
                },
                expected_fingerprint=created["fingerprint"],
            ),
        ):
            try:
                operation()
                raise AssertionError("기존 출력 계약을 깨뜨리는 변경이 저장 또는 승인됨")
            except WorkflowStoreError as exc:
                assert exc.code == "invalid_metadata"

        assert store.get_source(created["id"])["script"] == "원본\n"


def test_agent_workflow_문자열_메타데이터를_글자단위로_쪼개지_않는다():
    """선행 조건과 AI 절 이름을 문자열 하나로 보냈을 때 list("로그인")처럼
    글자별로 저장되면 카탈로그는 성공했지만 에이전트가 재사용 맥락을 잃는다."""
    with tempfile.TemporaryDirectory() as folder:
        store = _store(folder)

        created = store.create("메타데이터", "원본", metadata={
            "prerequisites": "로그인",
            "ai_sections": "결과 확인",
        })

        assert created["metadata"]["prerequisites"] == ["로그인"]
        assert created["metadata"]["ai_sections"] == ["결과 확인"]


def test_agent_workflow_잘못된_메타데이터는_파일을_만들기전에_거부한다():
    """메타데이터 검증을 .ams 저장 뒤에 하면 API는 실패했는데 파일만 남는다.
    사용자는 같은 이름으로 고쳐 저장할 때 workflow_exists에 다시 막힌다."""
    cases = [
        {"aliases": 123},
        {"input_schema": []},
        {"prerequisites": 123},
        {"ai_sections": {"절": "결과"}},
        {"success_conditions": 123},
        {"output_schema": "결과변수"},
        {"safety": "confirmation-requred"},
        {"safety": False},
    ]
    with tempfile.TemporaryDirectory() as folder:
        store = _store(folder)
        for index, metadata in enumerate(cases):
            name = f"잘못된 메타데이터 {index}"
            try:
                store.create(name, "원본", metadata=metadata)
                raise AssertionError(f"잘못된 메타데이터가 저장됨: {metadata!r}")
            except WorkflowStoreError as exc:
                assert exc.code == "invalid_metadata", (metadata, exc.code)
            assert not os.path.exists(os.path.join(folder, name + ".ams")), (
                "실패를 반환하면서 워크플로 파일은 남김")


def test_agent_workflow_메타데이터_필드오타를_조용히_버리지_않는다():
    """success_conditions 같은 필드가 한 글자 틀렸을 때 무시하면 AI는 성공
    검증을 저장했다고 믿지만 실제 워크플로는 검증 없이 완료된다."""
    with tempfile.TemporaryDirectory() as folder:
        store = _store(folder)
        try:
            store.create("필드 오타", "원본", metadata={
                "success_conditons": ["완료"],
            })
            raise AssertionError("알 수 없는 메타데이터 필드를 버리고 성공 저장함")
        except WorkflowStoreError as exc:
            assert exc.code == "invalid_metadata"
            assert "success_conditons" in exc.message
        assert not os.path.exists(os.path.join(folder, "필드 오타.ams"))


def test_agent_workflow_없는_성공조건은_파일을_만들기전에_거부한다():
    """성공 조건은 파싱된 워크플로에 실제로 있어야 한다. 이 검사를 저장 뒤에
    하면 실패 응답과 달리 실행 가능한 파일이 생겨 다음 저장까지 방해한다."""
    with tempfile.TemporaryDirectory() as folder:
        store = _store(folder)
        try:
            store.create(
                "없는 성공조건", "원본",
                metadata={"success_conditions": ["존재하지 않음"]},
            )
            raise AssertionError("없는 성공 조건을 가진 워크플로가 저장됨")
        except WorkflowStoreError as exc:
            assert exc.code == "invalid_success_condition"

        assert not os.path.exists(os.path.join(folder, "없는 성공조건.ams"))


def test_agent_workflow_카탈로그저장실패는_워크플로만_바꾸고_끝나지_않는다():
    """워크플로와 카탈로그 중 하나만 저장되면 실패 응답 뒤의 실제 상태가 다르다.
    새 파일은 없애고, 덮어쓰기는 사용자가 승인했던 원문으로 되돌려야 한다."""
    with tempfile.TemporaryDirectory() as folder:
        store = _store(folder)
        original = store.create("기존 작업", "원본")
        store._save_normalized_metadata = lambda _metadata: (_ for _ in ()).throw(
            OSError("카탈로그 디스크 오류"))

        try:
            store.create("새 작업", "새 내용", metadata={"description": "설명"})
            raise AssertionError("카탈로그 없이 새 워크플로만 저장됨")
        except OSError as exc:
            assert "카탈로그" in str(exc)
        assert not os.path.exists(os.path.join(folder, "새 작업.ams"))

        try:
            store.create(
                "기존 작업", "바뀐 내용", overwrite=True,
                expected_fingerprint=original["fingerprint"],
                metadata={"description": "설명"},
            )
            raise AssertionError("카탈로그 실패 뒤 워크플로만 바뀜")
        except OSError as exc:
            assert "카탈로그" in str(exc)
        assert store.get_source("기존 작업.ams")["script"] == "원본\n"


# ── 망가진 카탈로그 한 줄이 전부를 막지 않는다 ─────────────────────────────
def _damage_catalog(store):
    """카탈로그에 딕셔너리가 아닌 줄을 하나 섞는다(전원이 끊긴 뒤·손으로 고친 뒤)."""
    with open(store.catalog_path, "r", encoding="utf-8") as f:
        payload = json.load(f)
    payload["workflows"]["망가진칸"] = "딕셔너리가 아니다"
    with open(store.catalog_path, "w", encoding="utf-8") as f:
        json.dump(payload, f, ensure_ascii=False)


def test_카탈로그_한줄이_망가져도_워크플로를_찾을_수_있다():
    """**실측으로 잡은 문제.** 바깥 모양만 확인해서, 한 줄이 딕셔너리가 아니면
    find()·resolve()가 글자에 .get을 부르며 죽었다(AttributeError -> 500).
    그 둘은 **AI가 워크플로를 찾는 유일한 길**이라, 한 줄 때문에 멀쩡한 워크플로
    전부를 못 찾게 된다. 같은 상황에서 metadata_for()는 이미 멀쩡히 동작했다."""
    with tempfile.TemporaryDirectory() as folder:
        store = _store(folder)
        store.create("월간 보고.ams", "본문", metadata={"name": "월간 보고"})
        _damage_catalog(store)

        찾은것 = store.find("월간")
        assert [w["id"] for w in 찾은것["workflows"]] == ["월간 보고.ams"], 찾은것
        assert store.resolve("월간")["id"] == "월간 보고.ams"
        assert store.metadata_for("월간 보고.ams")["name"] == "월간 보고"


def test_워크플로_저장은_디스크에_밀어_넣은_뒤_바꿔치기한다():
    """**여기서 쓰는 것은 사용자의 매크로 파일 자체와 워크플로 카탈로그다.**
    전원이 끊겼을 때 빈 파일이 멀쩡한 매크로를 덮어쓴 채로 남으면 그 매크로는
    사라진다 - 자격증명·AI 연결 저장소와 같은 규칙이다."""
    import inspect
    소스 = inspect.getsource(AgentWorkflowStore._atomic_write)
    assert "flush()" in 소스 and "fsync" in 소스, 소스
