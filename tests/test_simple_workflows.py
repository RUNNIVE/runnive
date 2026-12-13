# SPDX-FileCopyrightText: 2026 ORNel
# SPDX-License-Identifier: GPL-3.0-only
"""간단 단계 저장은 .ams 문법 학습 없이도 기존 저장 계약을 그대로 지켜야 한다."""

import os
import tempfile

import script_format
import macro_core

from backend.agent_runtime import AgentRuntime
from backend.agent_workflows import AgentWorkflowStore, WorkflowStoreError
from backend.simple_workflows import SimpleWorkflowCompileError, SimpleWorkflowCompiler


def _store(folder):
    return AgentWorkflowStore(
        folder, os.path.join(folder, "script_assets"), script_module=script_format)


def _image_task_steps():
    return [
        {
            "do": "open_url", "url": "https://chatgpt.com/",
            "browser_path": r"C:\Program Files\Google\Chrome\Application\chrome.exe",
        },
        {
            "do": "wait_for_text", "name": "입력창준비",
            "text": "ChatGPT에게 물어보세요", "timeout_seconds": 30,
        },
        {"do": "click_text", "text": "ChatGPT에게 물어보세요"},
        {"do": "type", "file": "${프롬프트파일}", "wait_after": 0.5},
        {"do": "key", "key": "enter"},
        {
            "do": "wait_for_text", "name": "이미지생성완료",
            "text": "이미지 편집", "timeout_seconds": 240, "success": True,
        },
    ]


def test_간단단계의_관리형_브라우저가_ams_왕복에도_남는다():
    with tempfile.TemporaryDirectory() as folder:
        store = _store(folder)
        result = store.save_simple("관리형 검색", [
            {"do": "browser", "op": "goto", "url": "https://example.test/"},
            {"do": "browser", "op": "fill", "by": "label", "target": "검색어",
             "value": "${검색어}"},
            {"do": "browser", "op": "click", "by": "role", "role": "button",
             "target": "검색"},
        ])
        source = store.get_source(result["id"])["script"]
        assert "backend=managed" in source
        state = script_format.parse_script(source, assets_dir=os.path.join(folder, "script_assets"))
        actions = list(state["actions"].values())
        assert [a["op"] for a in actions] == ["goto", "fill", "click"]
        assert all(a["backend"] == "managed" for a in actions)
        assert actions[1]["target_kind"] == "label"
        assert actions[1]["value"] == "${검색어}"
        assert store.metadata_for(result["id"])["input_schema"]["검색어"]["required"] is True


def test_관리형_간단단계는_없는_대상이나_불명확한_방식을_거부한다():
    with tempfile.TemporaryDirectory() as folder:
        for step in (
            {"do": "browser", "op": "click", "by": "role", "role": "button"},
            {"do": "browser", "op": "click", "by": "mystery", "target": "확인"},
        ):
            try:
                SimpleWorkflowCompiler(folder).compile("잘못된 브라우저", [step])
            except SimpleWorkflowCompileError as exc:
                assert any("browser" in item["message"] or "대상" in item["message"]
                           or "방식" in item["message"] for item in exc.errors)
            else:
                raise AssertionError("잘못된 브라우저 단계가 저장됐습니다")


def test_간단단계가_좌표없는_이미지생성_ams로_저장된다():
    with tempfile.TemporaryDirectory() as folder:
        store = _store(folder)
        result = store.save_simple(
            "저장비용측정_이미지1장", _image_task_steps(),
            inputs={
                "프롬프트파일": {
                    "type": "path", "default": r"C:\work\prompt.txt",
                },
            },
        )
        assert result["id"] == "저장비용측정_이미지1장.ams"
        assert result["validated"] is True and result["guide_calls_required"] == 0
        assert result["quality"]["uses_fixed_coordinates"] is False
        source = store.get_source(result["id"])["script"]
        assert 'find_click "\'ChatGPT에게 물어보세요\' 클릭" text' in source
        assert 'paste "파일 내용 붙여넣기" file "${프롬프트파일}"' in source
        assert " at (" not in source
        assert "preserve=" not in source and len(source.encode("utf-8")) < 2000
        parsed = script_format.parse_script(source, assets_dir=os.path.join(folder, "script_assets"))
        assert any(action.get("type") == "paste" for action in parsed["actions"].values())
        assert [condition["name"] for condition in parsed["conditions"]] == ["입력창준비", "이미지생성완료"]
        metadata = store.metadata_for(result["id"])
        assert metadata["input_schema"]["프롬프트파일"]["type"] == "path"
        assert metadata["success_conditions"] == ["이미지생성완료"]


def test_간단단계_메타데이터는_이름과_입력을_자동추론한다():
    with tempfile.TemporaryDirectory() as folder:
        store = _store(folder)
        result = store.save_simple(
            "검색 저장", [{"do": "type", "text": "${검색어}"}],
        )
        metadata = store.metadata_for(result["id"])
        assert metadata["name"] == "검색 저장"
        assert metadata["input_schema"] == {
            "검색어": {"type": "string", "required": True},
        }
        assert store.find("검색 저장")["workflows"][0]["id"] == result["id"]


def test_간단단계에서_쓰는_입력을_메타데이터가_선택값으로_속이지_못한다():
    """저장 시에는 선택 입력이라고 적히고 실행 시에는 플레이스홀더가 필수라며
    거부되던 두 계약의 불일치를 저장 단계에서 정확히 알려야 한다."""
    with tempfile.TemporaryDirectory() as folder:
        store = _store(folder)
        try:
            store.save_simple(
                "입력 계약", [{"do": "type", "text": "${검색어}"}],
                metadata={"input_schema": {
                    "검색어": {"type": "string", "required": False},
                }},
            )
            assert False, "실행할 때 반드시 필요한 입력이 선택값으로 저장됨"
        except WorkflowStoreError as exc:
            assert exc.code == "invalid_simple_workflow"
            assert {item["path"] for item in exc.details} == {
                "metadata.input_schema.검색어",
            }


def test_숫자변수의_실행입력을_문자열형으로_선언해_연산실패를_숨기지_않는다():
    """간단 워크플로의 variables는 숫자 전용이다. 같은 이름을 string 입력으로
    덮으면 `+ 1`이 실행되지 않는데도 런타임은 completed와 원래 문자열을 돌려줬다."""
    with tempfile.TemporaryDirectory() as folder:
        try:
            SimpleWorkflowCompiler(folder).compile(
                "변수 형식 충돌",
                [{"do": "set_variable", "variable": "횟수", "operator": "+", "value": 1}],
                variables={"횟수": 0},
                inputs={"횟수": {"type": "string", "default": "abc"}},
            )
            raise AssertionError("숫자 변수의 문자열 입력 스키마가 저장됨")
        except SimpleWorkflowCompileError as exc:
            assert any(
                error["path"] == "inputs.횟수.type" and "number/integer" in error["message"]
                for error in exc.errors
            ), exc.errors


def test_메타데이터에만_적은_미사용입력은_실행직전에_뒤늦게_깨지지_않는다():
    """metadata.input_schema는 inputs와 같은 실행 계약이다. 단계에서 쓰지 않는 값을
    여기에만 적으면 저장·입력 검증은 통과한 뒤 런타임이 unknown_inputs로 거부했다."""
    with tempfile.TemporaryDirectory() as folder:
        try:
            _store(folder).save_simple(
                "미사용 입력",
                [{"do": "key", "key": "enter"}],
                metadata={"input_schema": {
                    "안쓰는값": {"type": "string", "required": True},
                }},
            )
            raise AssertionError("실행 단계가 쓰지 않는 입력 계약이 정상 저장됨")
        except WorkflowStoreError as exc:
            assert exc.code == "invalid_simple_workflow"
            assert any(
                item["path"] == "metadata.input_schema.안쓰는값"
                for item in exc.details
            ), exc.details


def test_잘못된_메타데이터_입력계약을_버리고_자동추론값으로_저장하지_않는다():
    """input_schema가 객체가 아니면 타입·기본값·선택지가 모두 사라지는데도 예전에는
    `${입력}`만 보고 새 문자열 계약을 만들어 정상 저장했다고 답했다."""
    with tempfile.TemporaryDirectory() as folder:
        for invalid in ("number", [], 1):
            try:
                SimpleWorkflowCompiler(folder).compile(
                    "입력 계약 손상",
                    [{"do": "type", "text": "${검색어}"}],
                    metadata={"input_schema": invalid},
                )
                raise AssertionError(f"잘못된 input_schema를 버리고 저장함: {invalid!r}")
            except SimpleWorkflowCompileError as exc:
                assert any(
                    error["path"] == "metadata.input_schema"
                    for error in exc.errors
                ), exc.errors


def test_실행액션이_아닌_단계의_공통옵션을_조용히_버리지_않는다():
    """단일 액션용 wait_after/repeat/retry를 제어·변수 단계에 넣으면 현재 엔진 형식은
    보관할 자리가 없다. 성공 저장 후 옵션만 사라지는 대신 틀린 위치를 즉시 알려야 한다."""
    cases = [
        (
            [{"do": "set_variable", "variable": "횟수", "value": 1, "wait_after": 2}],
            {"횟수": 0}, "steps[0].wait_after",
        ),
        (
            [{"do": "wait_for_text", "text": "완료", "retry": {
                "type": "text", "text": "완료", "max": 2,
            }}],
            None, "steps[0].retry",
        ),
        (
            [{"do": "repeat", "count": 2, "wait_after": 1,
              "steps": [{"do": "key", "key": "enter"}]}],
            None, "steps[0].wait_after",
        ),
        (
            [{"do": "key", "key": "enter"},
             {"do": "wait", "seconds": 1, "repeat": 2}],
            None, "steps[1].repeat",
        ),
    ]
    with tempfile.TemporaryDirectory() as folder:
        for index, (steps, variables, expected_path) in enumerate(cases):
            try:
                SimpleWorkflowCompiler(folder).compile(
                    f"버려지는 공통 옵션 {index}", steps, variables=variables,
                )
                raise AssertionError(f"지원하지 않는 옵션을 버리고 저장함: {expected_path}")
            except SimpleWorkflowCompileError as exc:
                assert any(
                    error["path"] == expected_path for error in exc.errors
                ), exc.errors


def test_간단단계의_실행불가능한_시간조건은_저장전에_거부한다():
    """엔진은 25:61:00이나 날짜 없는 once를 목표 시각 None으로 해석한다.
    문법 검증만 통과시키면 워크플로는 저장되지만 조건은 영원히 참이 되지 않는다."""
    bad_conditions = [
        {"type": "time", "mode": "daily", "time": "25:61:00"},
        {"type": "time", "mode": "once", "time": "09:00:00"},
        {"type": "time", "mode": "once", "date": "2030-02-30", "time": "09:00:00"},
    ]
    with tempfile.TemporaryDirectory() as folder:
        for index, condition in enumerate(bad_conditions):
            try:
                _store(folder).save_simple(
                    f"시간 오류 {index}",
                    [{"do": "wait_for", "condition": condition, "timeout_seconds": 1}],
                )
                assert False, f"실행할 수 없는 시간 조건이 저장됨: {condition}"
            except WorkflowStoreError as exc:
                assert exc.code == "invalid_simple_workflow"
                assert any(item["path"].endswith((".time", ".date")) for item in exc.details)


def test_범용_wait_for의_바깥_조건설정이_조용히_사라지지_않는다():
    """도구 스키마는 success/name/poll_seconds/trigger_mode를 단계 필드로 안내한다.
    condition 객체를 쓴 순간 이 값들을 버리면 성공 검증과 감지 의미가 달라진다."""
    with tempfile.TemporaryDirectory() as folder:
        store = _store(folder)
        saved = store.save_simple(
            "범용 조건",
            [{
                "do": "wait_for",
                "name": "완료 확인",
                "condition": {"type": "text", "text": "완료"},
                "success": True,
                "poll_seconds": 0.75,
                "trigger_mode": "appear",
                "timeout_seconds": 10,
            }],
        )
        data = script_format.parse_script(
            store.get_source(saved["id"])["script"],
            assets_dir=os.path.join(folder, "script_assets"),
        )
        condition = data["conditions"][0]

        assert condition["name"] == "완료 확인"
        assert condition["poll_interval"] == 0.75
        assert condition["trigger_mode"] == "appear"
        assert store.metadata_for(saved["id"])["success_conditions"] == ["완료 확인"]


def test_단계와_메타데이터의_성공조건을_함께_쓰면_둘다_남는다():
    """success=true는 해당 조건을 성공 판정에 등록한다는 계약이다. 메타데이터에
    다른 조건 하나를 직접 적었다고 이 선언을 조용히 버리면 실행 결과가 달라진다."""
    with tempfile.TemporaryDirectory() as folder:
        compiled = SimpleWorkflowCompiler(folder).compile(
            "성공 조건 병합",
            [
                {"do": "wait_for_text", "name": "단계 성공", "text": "완료", "success": True},
                {"do": "wait_for_text", "name": "메타 성공", "text": "확인"},
            ],
            metadata={"success_conditions": ["메타 성공"]},
        )

        assert compiled["metadata"]["success_conditions"] == ["메타 성공", "단계 성공"]


def test_간단워크플로의_잘못된_성공조건은_파일을_만들기전에_거부한다():
    """성공 조건 검증을 .ams 저장 뒤에 하면 호출은 실패했는데 파일만 남는다.
    같은 이름으로 고쳐 다시 저장하려는 사용자는 workflow_exists에 한 번 더 막힌다."""
    cases = [
        (
            [{"do": "wait_for_text", "name": "실제 조건", "text": "완료"}],
            ["없는 조건"],
        ),
        (
            [{
                "do": "agent_decision", "name": "AI 판단",
                "prompt": "완료됐나요?", "choices": ["예", "아니오"],
            }],
            ["AI 판단"],
        ),
    ]
    with tempfile.TemporaryDirectory() as folder:
        store = _store(folder)
        for index, (steps, success_conditions) in enumerate(cases):
            name = f"잘못된 성공조건 {index}"
            try:
                store.save_simple(
                    name, steps,
                    metadata={"success_conditions": success_conditions},
                )
                raise AssertionError("실행 후 확인할 수 없는 성공 조건이 저장됨")
            except WorkflowStoreError as exc:
                assert exc.code == "invalid_simple_workflow", exc.code
                assert any(
                    item["path"].startswith("metadata.success_conditions[")
                    for item in exc.details
                ), exc.details
            assert not os.path.exists(os.path.join(folder, name + ".ams")), (
                "저장 실패를 반환하면서 .ams 파일은 남김")


def test_공백만_다른_변수와_입력_이름은_한쪽을_덮어쓰지_않는다():
    """이름은 저장 전에 앞뒤 공백을 제거한다. 서로 다른 두 키가 같은 이름이 되면
    뒤의 초기값·기본값으로 앞의 계약을 말없이 바꾸지 말고 위치를 알려야 한다."""
    cases = [
        {
            "steps": [{"do": "set_variable", "variable": "횟수", "value": 1}],
            "variables": {"횟수": 1, " 횟수 ": 9},
            "inputs": None,
            "path": "variables. 횟수 ",
        },
        {
            "steps": [{"do": "type", "text": "${파일}"}],
            "variables": None,
            "inputs": {
                "파일": {"type": "path", "default": "a.txt"},
                " 파일 ": {"type": "path", "default": "b.txt"},
            },
            "path": "inputs. 파일 ",
        },
    ]
    with tempfile.TemporaryDirectory() as folder:
        for index, case in enumerate(cases):
            try:
                SimpleWorkflowCompiler(folder).compile(
                    f"이름 충돌 {index}", case["steps"],
                    variables=case["variables"], inputs=case["inputs"],
                )
                raise AssertionError("정규화 뒤 같은 이름이 된 값 하나가 조용히 덮어써짐")
            except SimpleWorkflowCompileError as exc:
                assert any(item["path"] == case["path"] for item in exc.errors), exc.errors


def test_간단단계의_NaN_변수값은_저장되었다가_영원히_거짓이_되지_않는다():
    bad_steps = [
        [{"do": "set_variable", "variable": "횟수", "value": float("nan")}],
        [{"do": "wait_for", "condition": {
            "type": "variable", "variable": "횟수", "operator": ">=", "value": float("nan"),
        }}],
    ]
    with tempfile.TemporaryDirectory() as folder:
        for index, steps in enumerate(bad_steps):
            try:
                _store(folder).save_simple(
                    f"NaN 변수 {index}", steps, variables={"횟수": 0})
                assert False, "NaN 비교값이 워크플로에 저장됨"
            except WorkflowStoreError as exc:
                assert exc.code == "invalid_simple_workflow"
                assert any(item["path"].endswith(".value") for item in exc.details)


def test_간단워크플로는_불리언을_숫자변수_1과_0으로_바꾸지_않는다():
    """JSON true/false는 Python에서 int처럼 계산되지만 사용자가 숫자 1/0을
    요청한 것은 아니다. 초기값·수정값·비교값 어느 경로에서도 뜻을 바꾸면 안 된다."""
    cases = (
        ({"variables": {"횟수": True}, "steps": [{"do": "key", "key": "enter"}]},
         "variables.횟수"),
        ({"variables": {"횟수": 0}, "steps": [
            {"do": "set_variable", "variable": "횟수", "value": True},
        ]}, "steps[0].value"),
        ({"variables": {"횟수": 0}, "steps": [{
            "do": "wait_for", "condition": {
                "type": "variable", "variable": "횟수", "operator": "==", "value": False,
            },
        }]}, "steps[0].value"),
    )
    with tempfile.TemporaryDirectory() as folder:
        accepted = []
        for kwargs, expected_path in cases:
            try:
                SimpleWorkflowCompiler(folder).compile("불리언 변수", **kwargs)
            except SimpleWorkflowCompileError as exc:
                assert any(error["path"] == expected_path for error in exc.errors), exc.errors
            else:
                accepted.append(expected_path)
        assert accepted == [], f"불리언이 숫자로 저장된 위치: {accepted}"


def test_간단단계_오류는_모든_위치와_수정예시를_한번에_준다():
    with tempfile.TemporaryDirectory() as folder:
        store = _store(folder)
        try:
            store.save_simple("오류", [
                {"do": "click_text"},
                {"do": "없는동작"},
                {"do": "wait", "seconds": -1},
            ])
            assert False, "잘못된 단계가 저장됨"
        except WorkflowStoreError as exc:
            assert exc.code == "invalid_simple_workflow"
            paths = {item["path"] for item in exc.details}
            assert "steps[0].text" in paths
            assert "steps[1].do" in paths
            assert "steps[2].seconds" in paths
            assert any(item.get("example") for item in exc.details)


def test_간단단계도_덮어쓰기_fingerprint를_우회하지_못한다():
    with tempfile.TemporaryDirectory() as folder:
        store = _store(folder)
        created = store.save_simple("보호", [{"do": "key", "key": "a"}])
        for fingerprint, code in ((None, "fingerprint_required"), ("stale", "workflow_conflict")):
            try:
                store.save_simple(
                    "보호", [{"do": "key", "key": "b"}], overwrite=True,
                    expected_fingerprint=fingerprint,
                )
                assert False, "지문 없이 교체됨"
            except WorkflowStoreError as exc:
                assert exc.code == code
        saved = store.save_simple(
            "보호", [{"do": "key", "key": "b"}], overwrite=True,
            expected_fingerprint=created["fingerprint"],
        )
        assert saved["status"] == "saved"


def test_간단단계가_반복_변수_재시도를_잃지않는다():
    with tempfile.TemporaryDirectory() as folder:
        store = _store(folder)
        result = store.save_simple(
            "반복과 재시도",
            [{
                "do": "repeat", "count": 3, "steps": [
                    {
                        "do": "click_text", "text": "확인",
                        "retry": {
                            "type": "text", "text": "다음",
                            "max": 2, "timeout_seconds": 4, "on_fail": "stop",
                        },
                    },
                    {"do": "set_variable", "variable": "횟수", "operator": "+", "value": 1},
                ],
            }],
            variables={"횟수": 0},
        )
        data = script_format.parse_script(
            store.get_source(result["id"])["script"],
            assets_dir=os.path.join(folder, "script_assets"),
        )
        run = data["global_sequence"][0]
        assert run["loop_mode"] == "count" and run["loop_count"] == 3
        action = next(iter(data["actions"].values()))
        assert action["retry_enabled"] is True and action["retry_max"] == 2
        assert data["variables"]["횟수"] == 0
        assert any(step.get("type") == "variable_edit" for step in data["cycles"][0]["actions"])


def test_이름없는_repeat가_여러개여도_서로다른_사이클로_저장된다():
    """name은 선택 필드다. 익명 repeat마다 같은 '반복 작업' 이름을 쓰면 .ams
    검증에서 중복 사이클로 거부되어 정상 단계 목록을 저장할 수 없었다."""
    with tempfile.TemporaryDirectory() as folder:
        store = _store(folder)
        result = store.save_simple(
            "익명 반복 둘",
            [
                {"do": "repeat", "count": 2,
                 "steps": [{"do": "key", "key": "a"}]},
                {"do": "repeat", "count": 3,
                 "steps": [{"do": "key", "key": "b"}]},
            ],
        )
        data = script_format.parse_script(
            store.get_source(result["id"])["script"],
            assets_dir=os.path.join(folder, "script_assets"),
        )

        assert len(data["cycles"]) == 2
        assert len({cycle["name"] for cycle in data["cycles"]}) == 2
        assert [item["cycle_index"] for item in data["global_sequence"]] == [0, 1]
        assert [item["loop_count"] for item in data["global_sequence"]] == [2, 3]


def test_paste_ams는_문자열과_파일을_왕복한다():
    source = '''
cycle "붙여넣기":
    paste "문자열" text "${검색어}"
    paste "파일" file "${프롬프트파일}" encoding=utf-8
sequence repeat 1:
    run cycle "붙여넣기"
'''
    first = script_format.parse_script(source)
    generated = script_format.generate_script(first)
    second = script_format.parse_script(generated)
    actions = list(second["actions"].values())
    assert actions[0]["type"] == "paste" and actions[0]["text"] == "${검색어}"
    assert actions[1]["source"] == "file" and actions[1]["encoding"] == "utf-8"


def test_paste_액션은_파일을_읽고_클립보드와_ctrl_v만_호출한다():
    with tempfile.TemporaryDirectory() as folder:
        path = os.path.join(folder, "prompt.txt")
        with open(path, "w", encoding="utf-8") as handle:
            handle.write("한글 프롬프트")
        engine = macro_core.MacroEngine()
        # 붙여넣기는 실행 중에만 일어난다 - 멈춘 엔진은 입력을 내보내지 않는다(_send_input, 라운드 4)
        engine.is_running = True
        clipboard, keys = [], []
        original = macro_core.keyboard.press_and_release
        engine._set_clipboard_text = lambda text, **_k: clipboard.append(text)
        macro_core.keyboard.press_and_release = keys.append
        try:
            engine._paste_text({
                "source": "file", "path": path, "encoding": "utf-8",
            }, None)
        finally:
            macro_core.keyboard.press_and_release = original
        assert clipboard == ["한글 프롬프트"]
        assert keys == ["ctrl+v"]


def test_launch_액션도_설정된_후속대기를_지킨다():
    engine = macro_core.MacroEngine()
    launched, slept = [], []
    engine._launch_program = lambda action: launched.append(action["path"])
    engine._sleep_with_check = lambda seconds, _antiban: slept.append(seconds)
    engine.is_running = True
    try:
        engine._execute_single_action({
            "type": "launch", "path": "example.exe", "coords": [],
            "loop_mode": "once", "loop_count": 1,
            "interval_mode": "fixed", "interval": 2, "interval_unit": "s",
        })
    finally:
        engine.is_running = False
    assert launched == ["example.exe"] and slept == [2]


def test_simple_workflow_default_inputs_support_no_input_rehearsal():
    with tempfile.TemporaryDirectory() as folder:
        store = _store(folder)
        result = store.save_simple(
            "default-input", [{"do": "type", "text": "${prompt_file}"}],
            inputs={
                "prompt_file": {
                    "type": "path", "default": r"C:\work\prompt.txt",
                },
            },
        )
        metadata = store.metadata_for(result["id"])
        assert store.validate_inputs(metadata, {}) == {
            "prompt_file": r"C:\work\prompt.txt",
        }


def test_간단워크플로는_실행할수없는_입력기본값을_저장하지_않는다():
    """기본값은 무입력 재실행을 위한 값인데 선언 타입이나 enum과 다르면 저장은
    성공하고 첫 실행에서만 invalid_input으로 깨졌다. 저장 시점에 같은 계약을 적용한다."""
    cases = [
        ({"type": "integer", "default": "세 번"}, "default"),
        ({"type": "number", "default": True}, "default"),
        ({"type": "string", "default": "파랑", "enum": ["빨강", "초록"]}, "default"),
        ({"type": "string", "default": "값", "enum": "값"}, "enum"),
        ({"type": "date", "default": "2030-02-30"}, "default"),
        ({"type": "date", "default": "2030-01-01", "enum": ["2030-13-01"]}, "enum[0]"),
    ]
    with tempfile.TemporaryDirectory() as folder:
        for index, (rule, suffix) in enumerate(cases):
            try:
                _store(folder).save_simple(
                    f"잘못된 기본값 {index}",
                    [{"do": "type", "text": "${입력}"}],
                    inputs={"입력": rule},
                )
                raise AssertionError(f"실행할 수 없는 기본값이 저장됨: {rule}")
            except WorkflowStoreError as exc:
                assert exc.code == "invalid_simple_workflow"
                assert any(
                    item["path"] == f"inputs.입력.{suffix}"
                    for item in exc.details
                ), exc.details


def test_간단워크플로는_만들수없는_결과계약을_정상저장하지_않는다():
    """출력 계약은 실행이 끝난 뒤 AI가 받을 값이다. 없는 변수나 지원하지 않는 source를
    저장하면 실제 동작은 끝나도 전체 실행이 실패하므로 저장할 때 정확히 알려야 한다."""
    cases = [
        ({"결과": {"variable": "없는변수"}}, "metadata.output_schema.결과.variable"),
        ({"결과": {"source": "screen", "variable": "횟수"}}, "metadata.output_schema.결과.source"),
        (["횟수"], "metadata.output_schema"),
    ]
    with tempfile.TemporaryDirectory() as folder:
        for index, (output_schema, expected_path) in enumerate(cases):
            try:
                _store(folder).save_simple(
                    f"잘못된 출력 {index}",
                    [{"do": "set_variable", "variable": "횟수", "value": 1}],
                    variables={"횟수": 0},
                    metadata={"output_schema": output_schema},
                )
                raise AssertionError(f"실행할 수 없는 출력 계약이 저장됨: {output_schema}")
            except WorkflowStoreError as exc:
                assert exc.code == "invalid_simple_workflow"
                assert any(item["path"] == expected_path for item in exc.details), exc.details


def test_simple_workflow_reports_option_and_container_errors_together():
    with tempfile.TemporaryDirectory() as folder:
        store = _store(folder)
        try:
            store.save_simple(
                "bad-options",
                [{
                    "do": "click_text", "text": "OK", "mode": "first",
                    "button": "primary", "not_found": "guess",
                }],
                inputs=[], variables=[], metadata=[],
            )
            assert False, "invalid simple input was saved"
        except WorkflowStoreError as exc:
            assert exc.code == "invalid_simple_workflow"
            paths = {item["path"] for item in exc.details}
            assert {
                "steps[0].mode", "steps[0].button", "steps[0].not_found",
                "inputs", "variables", "metadata",
            } <= paths


def test_간단워크플로는_서로다른_의미의_필드를_함께받아_하나를_버리지_않는다():
    """AI가 선택 필드를 둘 다 보내도 저장은 성공했지만 type은 text를 버리고,
    repeat는 count를 버렸다. 어느 쪽이 의도인지 알 수 없으므로 정확히 되물어야 한다."""
    cases = [
        (
            [{"do": "type", "text": "직접 입력", "file": "${파일}"}],
            {"파일": {"type": "path", "required": True}},
            "steps[0]",
        ),
        (
            [{
                "do": "repeat", "count": 3, "duration_seconds": 10,
                "steps": [{"do": "key", "key": "enter"}],
            }],
            None,
            "steps[0]",
        ),
    ]
    with tempfile.TemporaryDirectory() as folder:
        accepted = []
        for index, (steps, inputs, expected_path) in enumerate(cases):
            try:
                SimpleWorkflowCompiler(folder).compile(
                    f"모호한 단계 {index}", steps, inputs=inputs)
            except SimpleWorkflowCompileError as exc:
                assert any(
                    error["path"] == expected_path and "하나만" in error["message"]
                    for error in exc.errors
                ), exc.errors
            else:
                accepted.append(index)
        assert accepted == [], f"서로 충돌하는 필드가 정상 저장됨: {accepted}"


def test_간단워크플로는_단수와_복수_대상중_하나를_조용히_버리지_않는다():
    """단수형과 복수형 값이 다르면 어느 쪽이 의도인지 알 수 없다."""
    with tempfile.TemporaryDirectory() as folder:
        for filename in ("첫째.png", "둘째.png"):
            with open(os.path.join(folder, filename), "wb") as handle:
                handle.write(b"not-empty")
        cases = (
            [{"do": "click_text", "text": "확인", "texts": ["취소"]}],
            [{"do": "wait_for_text", "text": "완료", "texts": ["실패"]}],
            [{"do": "click_image", "image": "첫째.png", "images": ["둘째.png"]}],
            [{"do": "wait_for_image", "image": "첫째.png", "images": ["둘째.png"]}],
            [{
                "do": "click_text", "text": "확인",
                "region": [0, 0, 100, 100], "regions": [[200, 200, 300, 300]],
            }],
        )
        accepted = []
        for index, steps in enumerate(cases):
            try:
                SimpleWorkflowCompiler(folder).compile(f"모호한 대상 {index}", steps)
            except SimpleWorkflowCompileError as exc:
                assert any(
                    error["path"] == "steps[0]" and "하나만" in error["message"]
                    for error in exc.errors
                ), exc.errors
            else:
                accepted.append(index)
        assert accepted == [], f"대상이나 영역 하나를 버린 채 정상 저장됨: {accepted}"


def test_간단워크플로의_null_별칭은_지정하지_않은_것으로_본다():
    """선택형 스키마를 직렬화하는 클라이언트는 쓰지 않은 별칭을 null로 보낼 수 있다."""
    steps = [{
        "do": "click_text",
        "text": None,
        "texts": ["확인"],
        "region": None,
        "regions": [[0, 0, 100, 100]],
    }]

    with tempfile.TemporaryDirectory() as folder:
        compiled = SimpleWorkflowCompiler(folder).compile("null 별칭", steps)

    action = next(iter(compiled["data"]["actions"].values()))
    assert action["texts"] == ["확인"]
    assert action["search_regions"] == [[0, 0, 100, 100]]


def test_simple_workflow_cannot_downgrade_shell_confirmation():
    with tempfile.TemporaryDirectory() as folder:
        store = _store(folder)
        result = store.save_simple(
            "shell-safety", [{"do": "shell", "command": "Write-Output ok"}],
            metadata={"safety": "normal"},
        )
        assert store.metadata_for(result["id"])["safety"] == "confirmation_required"


def test_간단워크플로_셸명령은_따옴표를_쪼개지_않고_명령액션으로_보존한다():
    """launch 인자 문자열로 우회하면 Windows shlex가 따옴표 든 PowerShell 명령을
    여러 인자로 쪼갠다. 전용 명령 액션은 원문을 한 argv로 전달한다."""
    with tempfile.TemporaryDirectory() as folder:
        command = 'Write-Output "hello world"'
        compiled = SimpleWorkflowCompiler(folder).compile(
            "따옴표 명령", [{"do": "shell", "command": command}])
        action = next(iter(compiled["data"]["actions"].values()))

        assert action["type"] == "run_command"
        assert action["command"] == command
        assert action["shell"] == "powershell"
        assert action["wait"] is True
        assert action["on_error"] == "stop"

        source = script_format.generate_script(compiled["data"], assets_dir=folder)
        parsed = script_format.parse_script(source, assets_dir=folder)
        restored = next(iter(parsed["actions"].values()))
        assert restored["type"] == "run_command"
        assert restored["command"] == command
        assert restored["on_error"] == "stop"


def test_간단워크플로_셸명령실패를_전체성공으로_숨기지_않는다():
    """간단 단계에는 on_error 선택지가 없다. 컴파일러가 엔진 기본 continue를 쓰면
    명령이 실패해도 뒤 단계가 실행되고 AI에는 전체 작업 완료로 보고된다."""
    with tempfile.TemporaryDirectory() as folder:
        compiled = SimpleWorkflowCompiler(folder).compile(
            "실패 명령", [{"do": "shell", "command": "exit 7"}])
        action = next(iter(compiled["data"]["actions"].values()))
        failures = []
        engine = macro_core.MacroEngine()
        engine.is_running = True
        engine.failure_callback = lambda failure: failures.append(failure)

        stopped = False
        try:
            engine._store_command_result(action, action["name"], "", 7, False)
        except macro_core.MacroTriggerException:
            stopped = True

        assert stopped is True
        assert engine.is_running is False
        assert failures and failures[-1]["outcome"] == "매크로 정지"


def test_simple_workflow_set_variable_supports_arithmetic_expression():
    with tempfile.TemporaryDirectory() as folder:
        compiler = SimpleWorkflowCompiler(folder)
        compiled = compiler.compile(
            "전투 효율 계산",
            [{
                "do": "set_variable",
                "variable": "효율",
                "expression": "(${위력} * 100) / max(${에너지}, 1)",
            }],
            variables={"위력": 120, "에너지": 40, "효율": 0},
        )
        step = compiled["data"]["cycles"][0]["actions"][0]
        assert step["var_edit_operator"] == "expr"
        assert step["var_edit_expression"] == "(${위력} * 100) / max(${에너지}, 1)"


def test_간단워크플로_수식의_없는변수는_실행중_조용히_무시되기전에_거부한다():
    """일반 식별자 변수명은 input 참조 수집에도 잡히지 않는다. 오타가 든 수식을
    저장하면 엔진은 값을 바꾸지 않고 다음 단계로 진행해 전체 성공처럼 보였다."""
    with tempfile.TemporaryDirectory() as folder:
        try:
            SimpleWorkflowCompiler(folder).compile(
                "수식 변수 오타",
                [{
                    "do": "set_variable", "variable": "횟수",
                    "expression": "횟슈 + 1",
                }],
                variables={"횟수": 0},
            )
            raise AssertionError("정의되지 않은 수식 변수가 저장됨")
        except SimpleWorkflowCompileError as exc:
            assert any(
                error["path"] == "steps[0].expression"
                and "횟슈" in error["message"]
                for error in exc.errors
            ), exc.errors

        valid = SimpleWorkflowCompiler(folder).compile(
            "정상 수식",
            [{
                "do": "set_variable", "variable": "결과",
                "expression": "max(횟수, ${기준}) + pi + current",
            }],
            variables={"횟수": 1, "기준": 2, "결과": 0},
        )
        assert valid["data"]["cycles"][0]["actions"][0]["var_edit_operator"] == "expr"


def test_간단워크플로의_내부변수수식은_AI실행에서_외부입력을_요구하지_않는다():
    """`${변수}`는 엔진 변수 수식 문법이기도 하다. 이를 모두 외부 input으로 세면
    앱에서 정상인 워크플로가 AI 실행에서 missing_inputs로 시작조차 못 한다."""
    with tempfile.TemporaryDirectory() as folder:
        store = _store(folder)
        saved = store.save_simple(
            "내부 변수 계산",
            [{
                "do": "set_variable", "variable": "효율",
                "expression": "(${위력} * 100) / max(${에너지}, 1)",
            }],
            variables={"위력": 120, "에너지": 40, "효율": 0},
        )
        metadata = store.metadata_for(saved["id"])
        assert metadata["input_schema"] == {}, metadata

        runtime = AgentRuntime(folder, os.path.join(folder, "script_assets"))
        run = runtime.start_run(saved["id"], _IdleMainEngine(), mode="rehearsal")
        done = runtime.wait_for_run(run["run_id"], 2)

        assert done["status"] == "completed", done
        assert done["output_variables"]["효율"] == 300


def test_간단워크플로_변수참조의_안쪽공백이_가짜외부입력을_만들지_않는다():
    """엔진은 `${ 횟수 }`를 `${횟수}`와 같은 내부 변수로 읽는다. 컴파일러만
    공백까지 이름으로 세면 저장된 입력 계약에 존재하지 않는 필수값이 생긴다."""
    with tempfile.TemporaryDirectory() as folder:
        store = _store(folder)
        saved = store.save_simple(
            "공백 변수 계산",
            [{
                "do": "set_variable", "variable": "결과",
                "expression": "${ 횟수 } + 1",
            }],
            variables={"횟수": 2, "결과": 0},
        )

        metadata = store.metadata_for(saved["id"])
        assert metadata["input_schema"] == {}, metadata

        runtime = AgentRuntime(folder, os.path.join(folder, "script_assets"))
        run = runtime.start_run(saved["id"], _IdleMainEngine(), mode="rehearsal")
        done = runtime.wait_for_run(run["run_id"], 2)
        assert done["status"] == "completed", done
        assert done["output_variables"]["결과"] == 3


def test_simple_workflow_compact_ams_preserves_all_compiler_execution_fields():
    with tempfile.TemporaryDirectory() as folder:
        assets = os.path.join(folder, "script_assets")
        os.makedirs(assets, exist_ok=True)
        image_path = os.path.join(assets, "ready.png")
        with open(image_path, "wb") as handle:
            handle.write(b"\x89PNG\r\n\x1a\nOrnel-test-image")

        steps = [
            {
                "do": "click_text", "name": "선택", "texts": ["확인", "계속"],
                "regions": [[10, 20, 400, 500], [500, 20, 900, 500]],
                "mode": "all", "button": "right", "not_found": "skip",
                "wait_after": 1.25, "repeat": {"duration_seconds": 2.5},
                "retry": {
                    "type": "variable", "variable": "횟수", "operator": ">=", "value": 2,
                    "max": 4, "timeout_seconds": 3.5,
                    "expect": "disappear", "on_fail": "break_cycle",
                },
            },
            {"do": "paste", "name": "파일 붙임", "file": "${프롬프트파일}", "encoding": "utf-8"},
            {"do": "key", "name": "전송", "key": "enter", "modifiers": ["ctrl"]},
            {
                "do": "wait_for_text", "name": "완료 텍스트", "texts": ["완료", "성공"],
                "regions": [[0, 0, 1000, 800]], "match": "all",
                "trigger_mode": "disappear", "poll_seconds": 0.7,
                "timeout_seconds": 12.5, "on_timeout": "restart", "success": True,
            },
            {
                "do": "repeat", "name": "카운트 반복", "count": 3,
                "steps": [
                    {
                        "do": "click_text", "name": "반복 클릭", "text": "다음",
                        "region": [100, 100, 800, 700],
                        "retry": {
                            "type": "text", "text": "준비", "region": [50, 50, 900, 750],
                            "max": 2, "timeout_seconds": 4, "expect": "appear", "on_fail": "stop",
                        },
                    },
                    {"do": "set_variable", "variable": "횟수", "operator": "+", "value": 1},
                ],
            },
            {
                "do": "repeat", "name": "시간 반복", "duration_seconds": 4.5,
                "steps": [{"do": "type", "name": "문자 입력", "text": "${검색어}"}],
            },
            {
                "do": "wait_for_image", "name": "준비 이미지", "image": "ready.png",
                "region": [20, 30, 600, 700], "threshold": 0.91, "match": "all",
                "poll_seconds": 0.3, "timeout_seconds": 8, "success": True,
            },
            {
                "do": "wait_for", "condition": {
                    "name": "횟수 완료", "type": "variable", "variable": "횟수",
                    "operator": ">=", "value": 3, "trigger_mode": "appear",
                    "poll_seconds": 0.2, "success": True,
                },
                "timeout_seconds": 9, "on_timeout": "stop_after_cycle",
            },
            {
                "do": "wait_for", "condition": {
                    "name": "예약 시각", "type": "time", "mode": "once",
                    "date": "2030-01-02", "time": "03:04:05",
                },
                "timeout_seconds": 5,
            },
            {
                "do": "wait_for", "condition": {
                    "name": "외부 완료", "type": "signal", "signal": "done", "expect": "ok",
                },
                "timeout_seconds": 6,
            },
            {
                "do": "agent_decision", "name": "결과 판단",
                "prompt": "결과가 올바른가요?", "choices": ["예", "아니오"],
                "timeout_seconds": 7,
            },
        ]
        compiled = SimpleWorkflowCompiler(assets).compile(
            "전체 왕복", steps, variables={"횟수": 0},
            inputs={
                "프롬프트파일": {"type": "path", "default": r"C:\work\prompt.txt"},
                "검색어": {"type": "string", "required": True},
            },
        )
        source = script_format.generate_script(
            compiled["data"], assets_dir=assets, include_preserve=False)
        parsed = script_format.parse_script(source, assets_dir=assets)

        expected_actions = {action["name"]: action for action in compiled["data"]["actions"].values()}
        actual_actions = {action["name"]: action for action in parsed["actions"].values()}
        assert set(actual_actions) == set(expected_actions)
        for name, expected in expected_actions.items():
            actual = actual_actions[name]
            for key, value in expected.items():
                if key not in {"id", "coords"}:
                    assert actual.get(key) == value, (name, key, value, actual.get(key), source)

        for index, expected_cycle in enumerate(compiled["data"]["cycles"]):
            actual_cycle = parsed["cycles"][index]
            for key, value in expected_cycle.items():
                if key == "actions":
                    continue
                if (key in ("loop_duration", "loop_duration_unit")
                        and expected_cycle.get("loop_mode") != "duration"):
                    # 시간 반복이 아닌 사이클의 '기억해 둔 시간'은 실행에 쓰이지 않는 화면 기본값이다.
                    # v2 글은 이것을 앱의 새 사이클 기본값(1초)으로 읽는다 - 번역기의 60초도 사용자가 고른
                    # 값이 아니라 기본값이라 meta로 남기지 않는다(script_v2_writer._NEUTRAL).
                    continue
                assert actual_cycle.get(key) == value, (index, key)
            for step_index, expected_step in enumerate(expected_cycle["actions"]):
                actual_step = actual_cycle["actions"][step_index]
                if "action_id" in expected_step:
                    expected_name = compiled["data"]["actions"][expected_step["action_id"]]["name"]
                    actual_name = parsed["actions"][actual_step["action_id"]]["name"]
                    assert actual_name == expected_name
                for key, value in expected_step.items():
                    if key not in {"action_id", "name"}:
                        assert actual_step.get(key) == value, (index, step_index, key, value, actual_step.get(key))

        for index, expected in enumerate(compiled["data"]["conditions"]):
            actual = parsed["conditions"][index]
            for key, value in expected.items():
                assert actual.get(key) == value, (index, key, value, actual.get(key))
        for index, expected in enumerate(compiled["data"]["global_sequence"]):
            actual = parsed["global_sequence"][index]
            for key, value in expected.items():
                assert actual.get(key) == value, (index, key, value, actual.get(key))
        assert parsed["variables"] == compiled["data"]["variables"]
        assert parsed["variable_initial"] == compiled["data"]["variable_initial"]
        assert compiled["metadata"]["input_schema"]["프롬프트파일"]["type"] == "path"
        assert compiled["metadata"]["input_schema"]["검색어"]["required"] is True
        assert compiled["metadata"]["success_conditions"] == ["완료 텍스트", "준비 이미지", "횟수 완료"]
        assert "preserve=" not in source
        # v2: 사이클 대부분의 대기는 머리줄의 step_wait로 보인다(대기 시간을 숨기지 않는다).
        assert "step_wait=0s" in source


class _IdleMainEngine:
    is_running = False
    is_recording = False
    state = "IDLE"


def test_simple_workflow_runs_a_no_input_rehearsal_without_desktop_actions():
    with tempfile.TemporaryDirectory() as folder:
        store = _store(folder)
        result = store.save_simple(
            "rehearsal-default", _image_task_steps(),
            inputs={
                "프롬프트파일": {
                    "type": "path", "default": r"C:\work\prompt.txt",
                },
            },
        )
        metadata = store.metadata_for(result["id"])
        defaults = store.validate_inputs(metadata, {})
        runtime = AgentRuntime(folder, os.path.join(folder, "script_assets"))
        run = runtime.start_run(
            result["id"], _IdleMainEngine(), inputs=defaults, mode="rehearsal")
        for _ in range(5):
            state = runtime.wait_for_run(run["run_id"], 5)
            if state["status"] != "attention_required":
                break
            runtime.submit_decision(
                run["run_id"], state["checkpoint"]["checkpoint_id"], True)
        assert state["status"] == "completed", state
        assert state["mode"] == "rehearsal"


def test_간단워크플로는_공백뿐인_OCR대상을_저장하지_않는다():
    """공백 대상은 엔진에서 공백 제거 후 빈 문자열이 된다. 빈 문자열은 모든 OCR
    결과에 포함되므로 조건이 화면과 무관하게 참이 될 수 있다."""
    with tempfile.TemporaryDirectory() as folder:
        for steps in (
            [{"do": "click_text", "text": "   "}],
            [{"do": "wait_for_text", "text": "\t"}],
        ):
            try:
                SimpleWorkflowCompiler(folder).compile("공백 OCR", steps)
                raise AssertionError("공백뿐인 OCR 대상이 저장됨")
            except SimpleWorkflowCompileError as exc:
                assert any(error["path"].endswith(".text") for error in exc.errors), exc.errors


def test_간단워크플로는_빈_붙여넣기를_실행동작으로_성공저장하지_않는다():
    """빈 text/file은 실행 때 아무 내용도 입력하지 않는데도 붙여넣기 액션으로
    저장되어 전체 워크플로가 성공한 것처럼 끝났다."""
    with tempfile.TemporaryDirectory() as folder:
        for field, value in (("text", ""), ("file", ""), ("file", "  ")):
            try:
                SimpleWorkflowCompiler(folder).compile(
                    "빈 붙여넣기", [{"do": "type", field: value}])
                raise AssertionError(f"빈 {field} 단계가 실행 동작으로 저장됨")
            except SimpleWorkflowCompileError as exc:
                assert any(
                    error["path"] == f"steps[0].{field}" and "비어" in error["message"]
                    for error in exc.errors
                ), exc.errors


def test_간단워크플로는_좌표를_불리언이나_소수로_조용히_바꾸지_않는다():
    """중첩 steps는 REST에서 자유 형식 객체라 true와 소수도 들어올 수 있다.
    int()로 바꾸면 각각 1과 버림값이 되어 AI가 요청하지 않은 곳을 클릭한다."""
    with tempfile.TemporaryDirectory() as folder:
        cases = (
            ([True, 20], "steps[0].at"),
            ([10.7, 20], "steps[0].at"),
            ([float("inf"), 20], "steps[0].at"),
        )
        for point, expected_path in cases:
            try:
                SimpleWorkflowCompiler(folder).compile("잘못된 좌표", [
                    {"do": "click", "at": point},
                    {"do": "key", "key": "enter"},
                ])
                raise AssertionError(f"좌표가 정수로 조용히 바뀌어 저장됨: {point!r}")
            except SimpleWorkflowCompileError as exc:
                assert any(error["path"] == expected_path for error in exc.errors), exc.errors

        try:
            SimpleWorkflowCompiler(folder).compile("잘못된 영역", [
                {"do": "click_text", "text": "확인", "region": [0, False, 100, 100]},
            ])
            raise AssertionError("불리언 검색 영역이 숫자 좌표로 저장됨")
        except SimpleWorkflowCompileError as exc:
            assert any(error["path"].startswith("steps[0].region") for error in exc.errors), exc.errors


def test_빈_이미지파일이_있는_단계를_조용히_삭제하지_않는다():
    """빈 파일의 base64는 빈 문자열이라 거짓값이다. 다른 정상 단계가 함께 있으면
    이미지 단계만 빠진 워크플로가 성공으로 저장되어 사용자의 의도와 달라졌다."""
    with tempfile.TemporaryDirectory() as folder:
        with open(os.path.join(folder, "empty.png"), "wb") as handle:
            handle.write(b"")
        try:
            SimpleWorkflowCompiler(folder).compile("빈 이미지", [
                {"do": "click_image", "image": "empty.png"},
                {"do": "key", "key": "enter"},
            ])
            raise AssertionError("빈 이미지 단계가 조용히 삭제된 채 저장됨")
        except SimpleWorkflowCompileError as exc:
            assert any(
                error["path"] == "steps[0].image[0]" and "비어" in error["message"]
                for error in exc.errors
            ), exc.errors


def test_json_확장자를_붙인_워크플로_표시이름에_점이_남지_않는다():
    """'.ams'와 달리 '.json'은 다섯 글자다. 네 글자만 자르면 UI 표시 이름이
    '업무.'가 되어 저장 파일 이름과 메타데이터 이름이 조용히 달라진다."""
    with tempfile.TemporaryDirectory() as folder:
        compiled = SimpleWorkflowCompiler(folder).compile(
            "업무.json", [{"do": "key", "key": "enter"}])
        assert compiled["metadata"]["name"] == "업무"


def test_간단워크플로의_연속대기는_앞선_대기시간을_덮어쓰지_않는다():
    """wait는 순차 단계다. wait_after 뒤에 wait 두 개를 적었는데 마지막 값만
    남으면 6.25초를 기다리라는 정상 워크플로가 3초 만에 다음 동작으로 넘어간다."""
    with tempfile.TemporaryDirectory() as folder:
        compiled = SimpleWorkflowCompiler(folder).compile("연속 대기", [
            {"do": "click", "at": [10, 20], "wait_after": 1.25},
            {"do": "wait", "seconds": 2},
            {"do": "wait", "seconds": 3},
        ])
        step = compiled["data"]["cycles"][0]["actions"][0]
        assert step["interval"] == 6.25, step


def test_간단_browser_단계는_못하면_멈추는_것이_기본이다():
    """click_text·shell처럼 **빗나가면 멈춘다.** 엔진 기본값(계속)을 따르면 '주문 확정'
    클릭이 빗나가도 다음 단계로 가고, AI에게는 실행이 completed로 보고됐다(실측).
    Trace에서 만든 워크플로가 바로 이 단계를 쓴다."""
    with tempfile.TemporaryDirectory() as root:
        compiled = SimpleWorkflowCompiler(root).compile("주문", [
            {"do": "browser", "op": "click", "by": "role", "role": "button",
             "target": "주문 확정"},
            {"do": "browser", "op": "wait_for", "by": "text", "target": "팝업",
             "on_error": "continue"},
        ])
    browsers = [a for a in compiled["data"]["actions"].values() if a.get("type") == "browser"]
    by_op = {a["op"]: a for a in browsers}
    assert by_op["click"].get("on_error") == "stop", by_op["click"]
    assert by_op["wait_for"].get("on_error") == "continue", "명시한 '계속'은 그대로여야 합니다"

    engine = macro_core.MacroEngine()
    engine.is_running = True
    engine.update_status = lambda _m: None

    class _빗나감:
        def run(self, **_k):
            raise LookupError("'주문 확정'에 맞는 대상이 없습니다.")

        def close(self):
            pass

    engine._managed_browser_runner = _빗나감()
    try:
        engine._browser_control(by_op["click"])
    except macro_core.MacroTriggerException:
        pass
    else:
        raise AssertionError("빗나간 클릭 뒤에도 매크로가 계속 갔습니다")
    assert (engine.last_failure or {}).get("outcome") == "매크로 정지", engine.last_failure
