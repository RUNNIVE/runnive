# SPDX-FileCopyrightText: 2026 ORNel
# SPDX-License-Identifier: GPL-3.0-only
"""📥 글자를 변수에 담기.

화면에서 읽은 글자, 클립보드, 현재 시각을 변수에 넣고 다시 쓰는 길. 매크로 도구의 기본
기능인데 Ornel의 변수는 숫자만 담을 수 있었다.

**기존 숫자 동작은 한 글자도 달라지면 안 된다.** 여기 있는 시험의 절반은 그것을 지킨다.
"""
import script_format
import macro_core
from macro_core import MacroEngine
from variable_expressions import evaluate_variable_expression, VariableExpressionError


def _engine():
    engine = MacroEngine(update_status_callback=lambda m: None)
    engine.is_running = True
    engine.use_antiban = False
    engine._sleep_with_check = lambda *a, **k: None
    return engine


# ── 담기 ──────────────────────────────────────────────────────────────────────

def test_네_가지_출처에서_값을_담는다():
    engine = _engine()
    engine._get_clipboard_text = lambda: "클립보드 텍스트"
    engine._read_screen_text = lambda action: "화면 텍스트"

    cases = [
        ({"source": "literal", "value": "직접 추가한 값"}, "직접 추가한 값"),
        ({"source": "clipboard"}, "클립보드 텍스트"),
        ({"source": "screen_text"}, "화면 텍스트"),
    ]
    for extra, expected in cases:
        action = {"type": "capture_value", "var_name": "값", **extra}
        engine._execute_single_action(action)
        assert engine.variables["값"] == expected, (extra, engine.variables["값"])

    engine._execute_single_action({"type": "capture_value", "var_name": "때",
                                   "source": "timestamp", "format": "%Y"})
    assert engine.variables["때"].isdigit() and len(engine.variables["때"]) == 4


def test_값을_못_가져오면_기존_값을_빈칸으로_덮지_않는다():
    """조용히 ''를 넣으면 뒤따르는 조건이 전부 '빈 값'으로 판단되며 매크로가 엉뚱하게 흐른다."""
    engine = _engine()
    engine.variables["기존"] = "원래 값"

    def boom():
        raise RuntimeError("다른 프로그램이 클립보드를 사용 중")
    engine._get_clipboard_text = boom
    engine._execute_single_action({"type": "capture_value", "var_name": "기존",
                                   "source": "clipboard"})
    assert engine.variables["기존"] == "원래 값", engine.variables["기존"]


def test_변수_이름이_비면_아무것도_하지_않는다():
    engine = _engine()
    engine._execute_single_action({"type": "capture_value", "var_name": "", "source": "literal",
                                   "value": "값"})
    assert engine.variables == {}, engine.variables


# ── 조건에서 글자 견주기 ──────────────────────────────────────────────────────

def _detect(engine, **extra):
    """변수 조건 하나를 실제 평가 함수로 판정한다.

    변수 조건은 화면을 보지 않으므로 스크린샷 없이 부를 수 있다. (예전에 이 자리에
    없는 함수 이름을 쓰고 결과가 None이면 조용히 return하는 시험을 뒀었는데,
    그건 아무것도 확인하지 않으면서 통과만 하는 시험이었다.)"""
    cond = {"cond_type": "variable", "var_name": "상태", **extra}
    return engine._evaluate_single_condition(cond, None, None)


def test_글자_변수는_같다_다르다_포함으로_견준다():
    engine = _engine()
    engine.variables["상태"] = "주문 완료"
    checks = [
        ({"var_operator": "==", "var_value": "주문 완료"}, True),
        ({"var_operator": "==", "var_value": "배송 중"}, False),
        ({"var_operator": "!=", "var_value": "배송 중"}, True),
        ({"var_operator": "contains", "var_value": "완료"}, True),
        ({"var_operator": "contains", "var_value": "취소"}, False),
    ]
    for extra, expected in checks:
        assert _detect(engine, **extra) is expected, (extra, _detect(engine, **extra))


def test_글자에_크기비교를_걸면_조용히_통과시키지_않는다():
    """'주문 완료' >= 5 같은 조건은 답이 없다. 조용히 False로 두면 사용자는
    조건이 왜 안 걸리는지 영영 모른다."""
    engine = _engine()
    engine.variables["상태"] = "주문 완료"
    notices = []
    engine.update_status = notices.append
    assert _detect(engine, var_operator=">=", var_value="5") is False
    assert notices, "텍스트에 크기 비교를 걸었는데 아무 말이 없다"


def test_숫자_변수_조건은_예전과_똑같다():
    engine = _engine()
    engine.variables["횟수"] = 7.0
    for op, target, expected in [("==", 7, True), ("==", 8, False), (">=", 7, True),
                                 (">", 7, False), ("<", 8, True), ("<=", 6, False)]:
        cond = {"cond_type": "variable", "var_name": "횟수",
                "var_operator": op, "var_value": target}
        assert engine._evaluate_single_condition(cond, None, None) is expected, (op, target)


def test_없는_변수는_0으로_간주해_조건을_통과시키지_않는다():
    """변수명 오타가 `없는 값 == 0`을 참으로 만들면 엉뚱한 분기가 조용히 실행된다."""
    engine = _engine()
    notices = []
    engine.update_status = notices.append
    cond = {"cond_type": "variable", "name": "오타 조건", "var_name": "없는변수",
            "var_operator": "==", "var_value": 0}

    assert engine._evaluate_single_condition(cond, None, None) is False
    assert any("없는변수" in message and "없" in message for message in notices), notices


def test_빈_글자를_포함한다는_조건은_항상_참이_되지_않는다():
    """빈 문자열은 모든 문자열의 부분문자열이라 그대로 비교하면 모든 분기가 발동한다."""
    engine = _engine()
    engine.variables["상태"] = "아직 처리 중"
    notices = []
    engine.update_status = notices.append

    assert _detect(engine, var_operator="contains", var_value="") is False
    assert any("비어" in message for message in notices), notices


# ── 숫자 동작이 그대로인지 (회귀) ────────────────────────────────────────────

def test_숫자_변수_연산은_예전과_똑같다():
    engine = _engine()
    engine.variables = {"값": 10.0}
    for op, operand, expected in [("+", 5, 15.0), ("-", 3, 7.0), ("*", 2, 20.0),
                                  ("/", 4, 2.5), ("=", 99, 99.0)]:
        engine.variables["값"] = 10.0
        engine._apply_var_edit({"var_edit_name": "값", "var_edit_operator": op,
                                "var_edit_value": operand})
        assert engine.variables["값"] == expected, (op, engine.variables["값"])


def test_글자가_든_변수에_숫자연산을_하면_멈추지_않고_알린다():
    """예전에는 float()이 raw ValueError를 내며 매크로가 통째로 죽었다."""
    engine = _engine()
    engine.variables["이름"] = "확인"
    engine._apply_var_edit({"var_edit_name": "이름", "var_edit_operator": "+",
                            "var_edit_value": 1})
    assert engine.variables["이름"] == "확인", "값이 망가졌다"
    assert engine.is_running is True, "매크로가 정지했다"


def test_계산식_안의_글자_변수는_이유를_설명하며_거절한다():
    try:
        evaluate_variable_expression("${이름} + 1", {"이름": "확인"})
    except VariableExpressionError as exc:
        assert "텍스트" in str(exc), exc
        return
    raise AssertionError("텍스트 변수를 계산에 사용했는데 통과했다")


def test_숫자처럼_생긴_글자는_계산에_쓸_수_있다():
    assert evaluate_variable_expression("${수} * 2", {"수": " 21 "}) == 42.0


# ── 저장 형식 ────────────────────────────────────────────────────────────────

def test_글자_변수가_스크립트_왕복에서_그대로_남는다():
    variables = {"횟수": 3, "읽은글자": "주문 완료", "따옴표": '그가 "네"라고 함'}
    state = {"actions": {}, "action_order": [], "cycles": [], "conditions": [],
             "global_sequence": [], "variables": variables,
             "variable_initial": {"횟수": 0, "읽은글자": ""}}
    back = script_format.parse_script(script_format.generate_script(state))
    assert back["variables"] == variables, back["variables"]


def test_숫자_변수는_예전_문법_그대로_적힌다():
    """옛 파일과 모양이 달라지면 diff가 통째로 뒤집힌다."""
    state = {"actions": {}, "action_order": [], "cycles": [], "conditions": [],
             "global_sequence": [], "variables": {"횟수": 3}, "variable_initial": {}}
    line = [l for l in script_format.generate_script(state).splitlines()
            if l.startswith("variable")][0]
    assert line == 'variable "횟수" value=3', line


def test_담기_액션이_스크립트_왕복에서_그대로_남는다():
    actions = {
        "c1": {"type": "capture_value", "name": "주문번호 읽기", "source": "screen_text",
               "var_name": "주문번호", "search_regions": [[10, 20, 300, 60]]},
        "c2": {"type": "capture_value", "name": "시각", "source": "timestamp",
               "var_name": "지금", "format": "%Y-%m-%d"},
        "c3": {"type": "capture_value", "name": "고정값", "source": "literal",
               "var_name": "메모", "value": '따옴표 "포함"'},
    }
    state = {"actions": actions, "action_order": list(actions),
             "cycles": [{"index": 0, "name": "사이클 1", "loop_mode": "once", "loop_count": 1,
                         "actions": [{"type": "action", "action_id": k} for k in actions]}],
             "conditions": [], "variables": {}, "variable_initial": {},
             "global_sequence": [{"type": "cycle", "cycle_index": 0}]}
    back = script_format.parse_script(script_format.generate_script(state))
    by_name = {a.get("name"): a for a in back["actions"].values()}
    for original in actions.values():
        got = by_name[original["name"]]
        for key, value in original.items():
            if key == "name":
                continue
            assert got.get(key) == value, (original["name"], key, got.get(key), value)


def test_모르는_출처는_거절한다():
    """오타를 통과시키면 실행할 때까지 아무도 모른다."""
    try:
        script_format.parse_script('action capture "x" into="v" from=telepathy\n')
    except script_format.ScriptParseError as exc:
        assert "from" in str(exc), exc
        return
    raise AssertionError("알 수 없는 출처가 통과했다")


def test_숫자로_읽히면_타입이_달라도_숫자로_견준다():
    """`.ams`나 AI가 쓴 조건은 var_value를 "7"(글자)로 줄 수 있다. 변수가 7.0일 때
    타입만 보고 문자열 비교로 넘기면 "7.0" != "7"이 되어 조용히 틀린 답을 낸다."""
    engine = _engine()
    cases = [
        (7.0, "==", "7", True),
        (7.0, ">=", "7", True),
        ("7", "==", 7, True),
        (7.0, "==", 8, False),
    ]
    for value, op, target, expected in cases:
        engine.variables["x"] = value
        cond = {"cond_type": "variable", "var_name": "x",
                "var_operator": op, "var_value": target}
        got = engine._evaluate_single_condition(cond, None, None)
        assert got is expected, (value, op, target, got)


def test_포함비교는_숫자여도_글자로_다룬다():
    """1234가 23을 '포함'하는지는 글자로 봐야 뜻이 통한다."""
    engine = _engine()
    engine.variables["번호"] = 1234
    cond = {"cond_type": "variable", "var_name": "번호",
            "var_operator": "contains", "var_value": "23"}
    assert engine._evaluate_single_condition(cond, None, None) is True


# ── QR / 바코드 ──────────────────────────────────────────────────────────────

def _qr_screen(texts):
    """QR이 그려진 가짜 화면. 새 라이브러리 없이 opencv로 만든다."""
    import cv2
    import numpy as np
    from PIL import Image
    encoder = cv2.QRCodeEncoder.create()
    canvas = np.full((260, 200 * max(1, len(texts))), 255, dtype=np.uint8)
    for i, text in enumerate(texts):
        code = cv2.resize(encoder.encode(text), (160, 160),
                          interpolation=cv2.INTER_NEAREST)
        canvas[50:210, i * 200 + 20: i * 200 + 180] = code
    return Image.fromarray(canvas).convert("RGB")


def _run_capture(action, screen):
    engine = _engine()
    engine._grab_screen = lambda: (screen, 0, 0)
    engine._execute_single_action(action)
    return engine


def test_화면의_QR을_읽어_변수에_담는다():
    """OCR과 달리 오류 정정이 들어 있어, 읽히면 정확하다. 주문번호·송장번호처럼
    한 글자만 틀려도 소용없는 값에는 OCR보다 이쪽이 맞다."""
    engine = _run_capture({"type": "capture_value", "var_name": "주문", "source": "qr"},
                          _qr_screen(["ORD-2026-0817"]))
    assert engine.variables["주문"] == "ORD-2026-0817", engine.variables


def test_QR이_여러_개면_사용자가_정한_대로_고른다():
    """말없이 하나를 집으면 '왜 저 값이지'를 알 수 없다."""
    screen = _qr_screen(["첫번째", "두번째"])
    first = _run_capture({"type": "capture_value", "var_name": "코드", "source": "qr"}, screen)
    assert first.variables["코드"] in ("첫번째", "두번째")

    every = _run_capture({"type": "capture_value", "var_name": "코드", "source": "qr",
                          "on_multiple": "all"}, screen)
    assert set(every.variables["코드"].split("\n")) == {"첫번째", "두번째"}, every.variables


def test_QR이_없으면_기존_값을_덮지_않는다():
    from PIL import Image
    engine = _engine()
    engine.variables["코드"] = "이전 값"
    engine._grab_screen = lambda: (Image.new("RGB", (300, 200), "white"), 0, 0)
    engine._execute_single_action({"type": "capture_value", "var_name": "코드", "source": "qr"})
    assert engine.variables["코드"] == "이전 값"
    assert engine.is_running is True


def test_QR과_바코드는_새_라이브러리를_쓰지_않는다():
    """requirements.txt를 '실제로 필요한 것만'으로 지켜왔다. opencv에 이미 들어 있다."""
    import inspect
    import macro_core
    source = inspect.getsource(macro_core.MacroEngine._read_screen_code)
    assert "cv2" in source
    for forbidden in ("pyzbar", "zxing", "qrcode", "pylibdmtx"):
        assert forbidden not in source, f"{forbidden}를 사용하고 있다"


def test_코드_액션이_스크립트_왕복에서_그대로_남는다():
    actions = {
        "q1": {"type": "capture_value", "name": "주문 QR", "source": "qr", "var_name": "주문",
               "on_multiple": "all", "search_regions": [[10, 20, 300, 200]]},
        "b1": {"type": "capture_value", "name": "바코드", "source": "barcode", "var_name": "송장"},
    }
    state = {"actions": actions, "action_order": list(actions),
             "cycles": [{"index": 0, "name": "사이클 1", "loop_mode": "once", "loop_count": 1,
                         "actions": [{"type": "action", "action_id": k} for k in actions]}],
             "conditions": [], "variables": {}, "variable_initial": {},
             "global_sequence": [{"type": "cycle", "cycle_index": 0}]}
    back = script_format.parse_script(script_format.generate_script(state))
    by_name = {a.get("name"): a for a in back["actions"].values()}
    for original in actions.values():
        got = by_name[original["name"]]
        for key, value in original.items():
            if key != "name":
                assert got.get(key) == value, (original["name"], key, got.get(key))


def test_잘못된_다중처리_값을_거절한다():
    try:
        script_format.parse_script('action capture "x" into="v" from=qr on_multiple=maybe\n')
    except script_format.ScriptParseError as exc:
        assert "on_multiple" in str(exc), exc
        return
    raise AssertionError("잘못된 값이 통과했다")


# ── fx 대기 시간 ─────────────────────────────────────────────────────────────

def test_대기_시간을_수식으로_계산한다():
    """대기 시간은 사용자가 가장 자주 '상황에 따라' 바꾸고 싶어 하는 값이다.
    변수 조작 액션을 여러 개 만들어 결과를 연결하는 것보다 식이 읽기 쉽다."""
    engine = _engine()
    engine.variables = {"지연": 2.5}
    got = engine._calculate_action_wait_time(
        {"interval_mode": "expr", "interval_expression": "${지연} * 2"}, 0)
    assert got == 5.0, got


def test_수식에서_지금이_몇번째_실행인지_쓸_수_있다():
    engine = _engine()
    got = engine._calculate_action_wait_time(
        {"interval_mode": "expr", "interval_expression": "반복횟수 * 0.5"}, 3)
    assert got == 1.5, got


def test_수식_결과에도_단위가_적용된다():
    engine = _engine()
    got = engine._calculate_action_wait_time(
        {"interval_mode": "expr", "interval_expression": "500", "interval_unit": "ms"}, 0)
    assert got == 0.5, got


def test_수식이_잘못되면_멈추지_않고_고정값으로_간다():
    """수식 오타 하나로 매크로 전체가 죽으면 안 된다. 다만 조용히 넘어가서도 안 된다 -
    안 그러면 왜 타이밍이 이상한지 알 수 없다."""
    for expression in ("${이름} + 1", "0 - 5", ""):
        engine = _engine()
        engine.variables = {"이름": "확인"}
        notices = []
        engine.update_status = notices.append
        got = engine._calculate_action_wait_time(
            {"interval_mode": "expr", "interval_expression": expression, "interval": 9.0}, 0)
        assert got == 9.0, (expression, got)
        assert notices, f"알림 없이 넘어갔다: {expression!r}"
        assert engine.is_running is not False


def test_기존_대기_모드는_그대로다():
    engine = _engine()
    assert engine._calculate_action_wait_time({"interval": 1.5}, 0) == 1.5
    assert engine._calculate_action_wait_time(
        {"interval_mode": "sequence", "sequence_type": "arithmetic",
         "seq_start": 1, "seq_step": 2}, 3) == 7.0


def test_수식_대기가_스크립트_왕복에서_그대로_남는다():
    step = {"action_id": "a1", "interval_mode": "expr",
            "interval_expression": "clamp(${지연} * 2, 1, 10)", "interval_unit": "ms",
            "loop_mode": "count", "loop_count": 1}
    state = {"actions": {"a1": {"type": "single", "name": "클릭", "coords": [[10, 20]]}},
             "action_order": ["a1"],
             "cycles": [{"index": 0, "name": "사이클 1", "loop_mode": "once", "loop_count": 1,
                         "actions": [step]}],
             "conditions": [], "variables": {"지연": 2}, "variable_initial": {},
             "global_sequence": [{"type": "cycle", "cycle_index": 0}]}
    back = script_format.parse_script(script_format.generate_script(state))
    got = back["cycles"][0]["actions"][0]
    assert got.get("interval_mode") == "expr", got
    assert got.get("interval_expression") == "clamp(${지연} * 2, 1, 10)", got
    assert got.get("interval_unit") == "ms", got


def test_잘못된_수식_대기_문법을_거절한다():
    base = 'action click "x" at (1,1)\ncycle "c":\n    click "x" at (1,1)\n'
    for bad in (base + '    wait expr=""\n', base + '    wait expr="1" unit=년\n'):
        try:
            script_format.parse_script(bad)
        except script_format.ScriptParseError:
            continue
        raise AssertionError(f"거절해야 하는데 통과했다: {bad!r}")


def test_리허설이_무엇을_담을지_말해준다():
    """"액션 실행 (capture_value)"로는 무엇을 하려는지 알 수 없다."""
    engine = _engine()
    described = engine._describe_action_for_dry_run(
        {"type": "capture_value", "source": "qr", "var_name": "주문번호"})
    assert "변수에 값 저장" in described and "QR" in described and "주문번호" in described, described
    assert "capture_value" not in described, described
    # 리허설은 화면을 읽지 않으므로 값이 실제로 바뀌지 않는다 - 그 말을 해야
    # 뒤따르는 조건이 왜 리허설에서만 다르게 흐르는지 알 수 있다.
    assert "실제로 저장하지 않습니다" in described, described


def test_담기_편집_필드가_서버에_있다():
    import os
    import sys
    import tempfile
    os.environ.setdefault("ORNEL_DATA_DIR", os.path.join(tempfile.gettempdir(), "ornel_tests"))
    sys.path.insert(0, os.getcwd())
    import backend.server as srv
    request = srv.ActionEditRequest(action_id="a1", var_name="주문", source="qr",
                                    on_multiple="all", format="%Y")
    assert (request.var_name, request.source, request.on_multiple) == ("주문", "qr", "all")


# ── 변수 값이 Ornel 자신의 화면에서 코드가 되지 않는가 ──────────────────
#
# **실측으로 잡은 사고.** 변수에는 자동화 대상에서 온 글자가 들어온다 - 웹 페이지 글자
# (browser read), 파일 내용(file read), 명령 출력, 화면 OCR. 그중 하나에
# `<img src=x onerror=...>`가 있으면 변수 관리 탭이 그것을 **HTML로 그려서 그 코드가
# Ornel 자신의 화면에서 실행됐다.** 거기서는 window.api가 그대로 잡혀 로컬 API 전부에
# 손이 닿는다. 자동화하던 페이지가 Ornel을 조종할 수 있게 되는 셈이다.

def test_변수_목록은_값을_글자로만_그린다():
    import pathlib

    root = pathlib.Path(__file__).resolve().parents[1]
    main = (root / "frontend" / "main.js").read_text(encoding="utf-8")
    start = main.index("renderVariableList(state)")
    body = main[start:main.index("\n    async editVariable", start)]

    for raw in ("${k}", "${val}", "${initVal}"):
        assert raw not in body, (
            f"변수 목록이 {raw}를 이스케이프 없이 그립니다 - 자동화 대상에서 온 텍스트가 "
            f"Ornel 화면에서 코드가 됩니다")
    assert "esc(val)" in body and "esc(initVal)" in body and "esc(k)" in body, body


def test_편집_버튼은_값을_인자로_싣지_않는다():
    """값을 onclick에 실으면 따옴표가 없어 글자 변수는
    `api.editVariable('x', A-1234)`가 되고 **버튼이 아예 안 눌렸다.**"""
    import pathlib
    import re

    root = pathlib.Path(__file__).resolve().parents[1]
    main = (root / "frontend" / "main.js").read_text(encoding="utf-8")
    # 인자가 몇 개인지만 본다. 이름 안의 따옴표를 다듬는 `replace(/'/g, ...)`에도
    # 쉼표가 들어 있으므로, 쉼표를 세면 멀쩡한 코드가 걸린다.
    calls = re.findall(r"api\.editVariable\((.*?)\)\"", main)
    assert calls, "편집 버튼을 찾지 못했습니다(이 시험의 전제가 깨졌습니다)."
    for call in calls:
        depth, top_level_commas = 0, 0
        for ch in call:
            if ch in "([": depth += 1
            elif ch in ")]": depth -= 1
            elif ch == "," and depth == 0: top_level_commas += 1
        assert top_level_commas == 0, f"값을 인자로 싣고 있습니다: api.editVariable({call})"


def test_글자_변수도_화면에서_값을_고칠_수_있다():
    """OCR·파일 내용·명령 출력·웹 페이지 글자가 전부 글자 변수로 들어오는데,
    변수 관리 탭의 수정은 숫자만 받아서 그 값들을 손볼 수가 없었다."""
    import os
    import tempfile

    os.environ["ORNEL_DATA_DIR"] = tempfile.mkdtemp(prefix="ornel_var_")
    import backend.server as srv
    from macro_core import MacroEngine

    srv.engine = MacroEngine()
    srv.engine.update_status = lambda _m: None
    srv.engine.variables = {}
    srv.engine.variable_initial = {}

    assert srv.add_variable(srv.VariableRequest(name="주문번호", text="A-1234"))["status"] == "success"
    assert srv.engine.variables["주문번호"] == "A-1234"
    # 숫자 쪽은 예전 그대로여야 계산·크기 비교가 계속 성립한다.
    assert srv.add_variable(srv.VariableRequest(name="횟수", value=7))["status"] == "success"
    assert srv.engine.variables["횟수"] == 7.0
    # 무엇을 넣을지 안 정하면 조용히 0으로 만들지 않고 거절한다.
    assert srv.add_variable(srv.VariableRequest(name="빈것"))["status"] == "error"
    assert "빈것" not in srv.engine.variables


def test_목록마다_반복의_항목_변수도_미리_등록된다():
    """다른 액션들은 담을 변수를 미리 만들어 둔다. 여기만 안 만들면 매크로를 한 번
    돌리기 전까지 변수 관리 탭에 안 보여서, `${항목}`을 적으려는 사용자가 그런 변수가
    있는지 알 길이 없다."""
    import os
    import tempfile

    os.environ["ORNEL_DATA_DIR"] = tempfile.mkdtemp(prefix="ornel_var2_")
    import backend.server as srv
    from macro_core import MacroEngine

    srv.engine = MacroEngine()
    srv.engine.update_status = lambda _m: None
    srv.engine.variables = {}
    srv.engine.variable_initial = {}
    srv.engine.cycles = [{"name": "c", "actions": []}]

    srv.edit_cycle(srv.CycleEditRequest(
        cycle_index=0, loop_mode="for_each", for_each_var="목록",
        for_each_item_var="항목", for_each_index_var="번호"))
    assert srv.engine.variables.get("항목") == ""
    assert srv.engine.variables.get("번호") == 0.0
