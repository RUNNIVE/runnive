# SPDX-FileCopyrightText: 2026 ORNel
# SPDX-License-Identifier: GPL-3.0-only
"""🔁 목록의 항목마다 반복 (For Each).

**왜 사이클의 반복 방식으로 넣었는가.** "액션 몇 개만 감싸는 반복 블록"으로 만들면 스텝
목록이 평평하지 않게 되고, 그러면 블록 편집기·순서 바꾸기·"특정 액션부터 시작"·스크립트가
전부 중첩을 알아야 한다. 사이클은 이미 "순서대로 할 일 목록"이고 반복 방식을 고르게 되어
있으므로, 거기에 하나를 더 얹는 것이 같은 일을 하면서 새 개념을 만들지 않는다.

여기 시험이 지키는 선:
  - **빈 줄은 항목이 아니다** (목록 끝의 빈 줄로 마지막 한 바퀴가 헛돌면 엉뚱한 곳을 누른다)
  - **목록은 시작할 때 한 번만 읽는다** (도는 도중 바뀌어도 몇 바퀴 돌지가 안 달라진다)
  - **없는 변수와 빈 목록을 구분해서 말한다** (사용자가 해야 할 일이 다르다)
"""
import macro_core
import script_format
from macro_core import MacroEngine


def _engine_with_cycle(list_value=None, **cycle_fields):
    """액션 하나짜리 for-each 사이클을 만든 엔진. 실행 대신 무엇이 돌았는지만 적는다."""
    engine = MacroEngine()
    engine.update_status = lambda _m: None
    engine.is_running = True
    engine.variables = {} if list_value is None else {"목록": list_value}

    ran = []
    engine._execute_single_action = lambda act: ran.append(dict(engine.variables))

    aid = engine._create_action_entry("single", [(1, 1)])
    engine.actions[aid]["name"] = "클릭"
    cycle = {"name": "각항목처리", "loop_mode": "for_each", "for_each_var": "목록",
             "actions": [{"action_id": aid}]}
    cycle.update(cycle_fields)
    engine.cycles = [cycle]
    return engine, ran


# ── 기본 동작 ────────────────────────────────────────────────────────────
def test_줄마다_한_바퀴씩_돈다():
    engine, ran = _engine_with_cycle("사과\n바나나\n감귤")
    engine._execute_cycle_logic_body(0)
    assert [r.get("항목") for r in ran] == ["사과", "바나나", "감귤"]


def test_항목_변수_이름을_정할_수_있고_기본은_항목이다():
    engine, ran = _engine_with_cycle("가\n나", for_each_item_var="파일")
    engine._execute_cycle_logic_body(0)
    assert [r.get("파일") for r in ran] == ["가", "나"]

    engine, ran = _engine_with_cycle("가\n나")
    engine._execute_cycle_logic_body(0)
    assert [r.get("항목") for r in ran] == ["가", "나"]


def test_번호는_1부터_센다():
    """화면에 "3/10 처리 중"으로 보여줄 값이라 사람이 세는 방식이어야 한다."""
    engine, ran = _engine_with_cycle("가\n나\n다", for_each_index_var="번호")
    engine._execute_cycle_logic_body(0)
    assert [r.get("번호") for r in ran] == [1.0, 2.0, 3.0]


def test_번호는_숫자라서_조건에_바로_쓰인다():
    engine, ran = _engine_with_cycle("가\n나", for_each_index_var="번호")
    engine._execute_cycle_logic_body(0)
    assert engine._evaluate_single_condition(
        {"cond_type": "variable", "var_name": "번호", "var_operator": ">=",
         "var_value": 2}, None, (0, 0)) is True


def test_빈_줄은_항목이_아니다():
    """파일 목록이나 나누기 결과 끝에 빈 줄이 흔히 붙는데, 그걸 항목으로 세면
    마지막 한 바퀴가 빈 값으로 돌아 엉뚱한 곳을 클릭한다."""
    engine, ran = _engine_with_cycle("사과\n\n  \n바나나\n")
    engine._execute_cycle_logic_body(0)
    assert [r.get("항목") for r in ran] == ["사과", "바나나"]


def test_항목의_앞뒤_공백은_없앤다():
    engine, ran = _engine_with_cycle("  사과  \n\t바나나")
    engine._execute_cycle_logic_body(0)
    assert [r.get("항목") for r in ran] == ["사과", "바나나"]


def test_항목을_액션에서_꺼내_쓸_수_있다():
    """이게 안 되면 목록을 도는 의미가 없다."""
    engine, _ran = _engine_with_cycle("서울\n부산")
    seen = []
    engine._execute_single_action = lambda act: seen.append(
        engine._expand_placeholders("${항목} 지점"))
    engine._execute_cycle_logic_body(0)
    assert seen == ["서울 지점", "부산 지점"]


# ── 목록을 못 읽거나 비었을 때 ──────────────────────────────────────────
def test_없는_변수와_빈_목록을_구분해서_말한다():
    """오타를 고쳐야 하는 것과 그냥 없는 것은 사용자가 해야 할 일이 다르다."""
    engine, ran = _engine_with_cycle(None)
    said = []
    engine.update_status = said.append
    engine._execute_cycle_logic_body(0)
    assert ran == []
    assert any("변수가 없어" in m for m in said), said

    engine, ran = _engine_with_cycle("   \n\n")
    said = []
    engine.update_status = said.append
    engine._execute_cycle_logic_body(0)
    assert ran == []
    assert any("비어 있어" in m for m in said), said


def test_목록_변수를_안_정하면_실행하지_않는다():
    engine, ran = _engine_with_cycle("가\n나")
    engine.cycles[0].pop("for_each_var")
    said = []
    engine.update_status = said.append
    engine._execute_cycle_logic_body(0)
    assert ran == []
    assert any("지정되지 않았" in m for m in said), said


def test_도는_도중_목록이_바뀌어도_바퀴_수는_그대로다():
    """목록을 다시 채우는 매크로는 흔하다. 도중에 다시 읽으면 몇 바퀴를 돌지가
    실행 중에 달라져서, 같은 매크로가 실행할 때마다 다르게 동작한다."""
    engine, ran = _engine_with_cycle("가\n나\n다")

    def _grow(_act):
        ran.append(dict(engine.variables))
        engine.variables["목록"] = "가\n나\n다\n라\n마"

    engine._execute_single_action = _grow
    engine._execute_cycle_logic_body(0)
    assert len(ran) == 3, f"{len(ran)}회차 돌았다"


def test_숫자_목록도_소수점_없이_들어간다():
    engine, ran = _engine_with_cycle(7.0)
    engine._execute_cycle_logic_body(0)
    assert [r.get("항목") for r in ran] == ["7"]


def test_리허설에서는_목록이_비어도_한_바퀴는_보여준다():
    """리허설은 화면을 읽지 않으므로 목록을 채우는 액션이 아직 안 돈 상태다.
    거기서 0바퀴로 끝내면 사이클 안이 통째로 안 보여서 정작 확인하려던 흐름을 못 본다."""
    engine, ran = _engine_with_cycle("")
    engine.dry_run = True
    engine._dry_run_simulate_action = lambda act: ran.append(dict(engine.variables))
    engine._execute_cycle_logic_body(0)
    assert len(ran) == 1, ran


# ── 스크립트 왕복 ───────────────────────────────────────────────────────
SRC = '''
cycle "각파일처리" each="파일목록" as="파일" index="번호":
    paste "이름입력" text "${파일}"

cycle "기본항목" each="목록":
    click "누르기" at (10, 20)

sequence:
    run cycle "각파일처리"
    run cycle "기본항목"
'''


def _snapshot(data):
    return sorted(
        (c.get("name"), c.get("loop_mode"), c.get("for_each_var"),
         c.get("for_each_item_var"), c.get("for_each_index_var"))
        for c in data["cycles"])


def test_스크립트로_읽힌다():
    data = script_format.parse_script(SRC, assets_dir=None)
    cycles = {c["name"]: c for c in data["cycles"]}
    assert cycles["각파일처리"]["loop_mode"] == "for_each"
    assert cycles["각파일처리"]["for_each_var"] == "파일목록"
    assert cycles["각파일처리"]["for_each_item_var"] == "파일"
    assert cycles["각파일처리"]["for_each_index_var"] == "번호"
    # as=/index=를 안 적으면 키 자체가 없다(엔진이 기본값 "항목"을 쓴다).
    assert cycles["기본항목"]["for_each_var"] == "목록"
    assert "for_each_item_var" not in cycles["기본항목"]


def test_왕복해도_그대로다():
    first = script_format.parse_script(SRC, assets_dir=None)
    text = script_format.generate_script(first, assets_dir=None)
    second = script_format.parse_script(text, assets_dir=None)
    assert _snapshot(first) == _snapshot(second)
    assert 'each="파일목록"' in text, text


def test_반복_방식을_바꾸면_목록_설정이_지워진다():
    """남겨두면 나중에 다시 목록 반복으로 바꿨을 때 예전 변수 이름이 조용히 되살아난다."""
    data = script_format.parse_script(SRC, assets_dir=None)
    text = script_format.generate_script(data, assets_dir=None)
    # 같은 사이클을 "3회 반복"으로 고쳐서 다시 읽는다.
    changed = text.replace('cycle "각파일처리" each="파일목록" as="파일" index="번호"',
                           'cycle "각파일처리" repeat 3')
    reread = script_format.parse_script(changed, assets_dir=None)
    cycle = {c["name"]: c for c in reread["cycles"]}["각파일처리"]
    assert cycle["loop_mode"] == "count"
    assert "for_each_var" not in cycle, cycle


def test_each와_repeat을_함께_쓰면_거절한다():
    """둘 다 "몇 바퀴 돌지"를 정하는 지시라, 같이 적히면 어느 쪽을 따랐는지 알 수
    없는 매크로가 된다."""
    src = ('cycle "a" each="목록" repeat 3:\n    click "c" at (1,1)\n'
           '\nsequence:\n    run cycle "a"\n')
    try:
        script_format.parse_script(src, assets_dir=None)
        raise AssertionError("오류를 안 냈다")
    except script_format.ScriptParseError as exc:
        assert "함께 사용할 수 없습니다" in str(exc), exc


def test_each_없이_as만_쓰면_거절한다():
    src = ('cycle "a" as="항목":\n    click "c" at (1,1)\n'
           '\nsequence:\n    run cycle "a"\n')
    try:
        script_format.parse_script(src, assets_dir=None)
        raise AssertionError("오류를 안 냈다")
    except script_format.ScriptParseError as exc:
        assert "each" in str(exc), exc


def test_목록_변수는_읽는_것으로_항목_변수는_채우는_것으로_센다():
    """여기서 안 세면 둘 다 "아무도 안 쓰는 변수"로 잘못 보고된다."""
    data = script_format.parse_script(SRC, assets_dir=None)
    data["variables"] = {"파일목록": "a"}
    data["variable_initial"] = {"파일목록": "a"}
    warnings = script_format._check_variable_use(data)
    assert not any("파일" in w and "만들어" in w for w in warnings), warnings
    assert not any("번호" in w and "안 쓰" in w for w in warnings), warnings
