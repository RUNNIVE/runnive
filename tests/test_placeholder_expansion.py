# SPDX-FileCopyrightText: 2026 ORNel
# SPDX-License-Identifier: GPL-3.0-only
"""실행 시점 `${변수}` 끼워넣기.

**이게 없으면 변수는 담을 수만 있고 꺼낼 수가 없다.** 화면에서 OCR로 읽어 변수에 담는
기능(capture_value)은 처음부터 있었는데, 담은 값을 다른 곳에 입력할 방법이 없었다.
붙여넣기 창과 도움말은 `${변수이름}`을 쓰라고 안내하고 있었지만 정작 바꿔주는 코드가
어디에도 없어서, 적은 그대로가 남의 창에 들어갔다.

여기 시험의 절반은 기능이 되는지를 보고, 나머지 절반은 **안 되어야 하는 것**을 본다:
자격증명이 변수 경유로 새지 않는가, 모르는 이름을 조용히 빈 값으로 만들지 않는가.
"""
import macro_core
from macro_core import MacroEngine


def _engine(**variables):
    engine = MacroEngine()
    engine.variables = dict(variables)
    engine.update_status = lambda _m: None
    return engine


# ── 기본 동작 ────────────────────────────────────────────────────────────
def test_변수가_실제_값으로_바뀐다():
    engine = _engine(주문번호="A-1234")
    assert engine._expand_placeholders("주문 ${주문번호} 확인") == "주문 A-1234 확인"


def test_같은_변수를_여러_번_써도_전부_바뀐다():
    engine = _engine(이름="철수")
    assert engine._expand_placeholders("${이름}님, ${이름}님") == "철수님, 철수님"


def test_자리표시자가_없으면_원문_그대로다():
    engine = _engine(a="1")
    assert engine._expand_placeholders("그냥 글자") == "그냥 글자"
    assert engine._expand_placeholders("") == ""
    assert engine._expand_placeholders(None) == ""


def test_정수인_숫자_변수는_소수점_없이_들어간다():
    """3이 "3.0"으로 입력되면 받는 쪽이 거절한다. 사용자는 자기가 3을 넣었다고 생각하므로
    원인을 찾을 길이 없다 - 수량·페이지 번호에서 실제로 문제가 된다."""
    engine = _engine(개수=3.0, 비율=1.5)
    assert engine._expand_placeholders("${개수}개") == "3개"
    assert engine._expand_placeholders("${비율}배") == "1.5배"


def test_소수는_값이_바뀌지_않은_채로_들어간다():
    """**실측으로 잡은 버그.** `%g`의 기본 유효숫자 6자리는 돈을 망가뜨렸다 -
    99999.99가 "100000"으로, 1234567.891이 "1.23457e+06"으로 조용히 바뀌었다.
    엉뚱한 금액이 입력된 뒤에야 알게 되는 종류의 고장이다."""
    engine = _engine(가격=99999.99, 큰금액=1234567.891, 잔돈=12340.75)
    assert engine._expand_placeholders("${가격}") == "99999.99"
    assert engine._expand_placeholders("${큰금액}") == "1234567.891"
    assert engine._expand_placeholders("${잔돈}") == "12340.75"
    # 지수 표기가 그대로 입력칸에 들어가면 받는 쪽이 거절한다.
    assert "e+" not in engine._expand_placeholders("${큰금액}")


def test_2진_소수_찌꺼기는_보이지_않는다():
    """값을 그대로 살리겠다고 repr()을 쓰면 0.1+0.2가 "0.30000000000000004"로 나간다."""
    engine = _engine(합=0.1 + 0.2)
    assert engine._expand_placeholders("${합}") == "0.3"


def test_모르는_이름은_글자_그대로_남는다():
    """조용히 빈 값으로 바꾸면 "붙여넣기는 됐는데 아무것도 안 들어갔다"가 되고, 사용자는
    대상 프로그램을 의심하게 된다. 오타가 눈에 보이는 편이 낫다."""
    engine = _engine(있는것="ok")
    assert engine._expand_placeholders("${없는것}") == "${없는것}"


def test_모르는_이름은_실행_로그에_남는다():
    seen = []
    engine = _engine()
    engine.update_status = seen.append
    engine._expand_placeholders("${오타}", label="붙여넣기")
    assert any("오타" in m for m in seen), "모르는 변수를 조용히 넘어갔다"


# ── 자격증명이 변수 경유로 새지 않는가 ──────────────────────────────────
def test_변수에서_나온_비밀_참조는_해석되지_않는다():
    """화면에 `${비밀:회사비번}`이라고 띄워두고 OCR로 읽게 하면, 그 글자가 변수에 담긴다.
    펼친 결과를 다시 훑으면 그것이 진짜 자격증명으로 바뀌어 남의 창에 입력된다.
    한 번만 훑기 때문에 그 길이 없다."""
    engine = _engine(화면에서읽은글자="${비밀:회사비번}")
    engine.secret_resolver = lambda text: "진짜비밀번호"
    result = engine._expand_placeholders("${화면에서읽은글자}")
    assert result == "${비밀:회사비번}", "변수를 거쳐 자격증명이 새어 나왔다"
    assert "진짜비밀번호" not in result


def test_직접_적은_비밀_참조는_정상적으로_해석된다():
    engine = _engine()
    engine.secret_resolver = lambda ref: "진짜비밀번호"
    assert engine._expand_placeholders("--pw=${비밀:회사비번}") == "--pw=진짜비밀번호"


def test_해석기가_없으면_비밀_참조는_원문_그대로다():
    """시험·CLI처럼 자격증명 저장소가 없는 곳에서의 기존 동작이다."""
    engine = _engine()
    assert engine._expand_placeholders("${비밀:x}") == "${비밀:x}"


def test_리허설_설명에는_비밀이_펼쳐지지_않는다():
    """리허설 로그는 화면에 그대로 뜨고 실패 자료에도 남는다. 거기 자격증명이 찍히면
    그 자체가 사고다."""
    engine = _engine(이름="철수")
    engine.secret_resolver = lambda ref: "진짜비밀번호"
    label = engine._describe_action_for_dry_run(
        {"type": "paste", "source": "text", "text": "${이름} ${비밀:pw}"})
    assert "철수" in label, "리허설에서 변수가 안 보이면 확인할 수가 없다"
    assert "진짜비밀번호" not in label


# ── 실제 액션에 붙었는가 ────────────────────────────────────────────────
def test_붙여넣기가_변수_값을_넣는다():
    engine = _engine(검색어="노트북")
    # 붙여넣기는 실행 중에만 일어난다 - 멈춘 엔진은 입력을 내보내지 않는다(_send_input, 라운드 4)
    engine.is_running = True
    put = []
    engine._set_clipboard_text = lambda text, **_k: put.append(text)
    real_keyboard = macro_core.keyboard
    macro_core.keyboard = type("K", (), {"press_and_release": staticmethod(lambda _c: None)})()
    try:
        engine._paste_text({"type": "paste", "source": "text", "text": "${검색어} 검색"}, None)
    finally:
        macro_core.keyboard = real_keyboard
    assert put == ["노트북 검색"]


def test_붙여넣을_파일_내용은_펼치지_않는다():
    """경로는 펼치지만 **내용은 펼치지 않는다.** 남이 만든 문서에 우연히 든 `${...}`가
    이 PC의 변수 값으로 바뀌어 나가면 안 된다."""
    import os
    import tempfile

    engine = _engine(비밀글="새면안됨")
    folder = tempfile.mkdtemp()
    path = os.path.join(folder, "문서.txt")
    with open(path, "w", encoding="utf-8") as handle:
        handle.write("여기 ${비밀글} 있음")

    put = []
    # 붙여넣기는 실행 중에만 일어난다 - 멈춘 엔진은 입력을 내보내지 않는다(_send_input, 라운드 4)
    engine.is_running = True
    engine.variables["폴더"] = folder
    engine._set_clipboard_text = lambda text, **_k: put.append(text)
    real_keyboard = macro_core.keyboard
    macro_core.keyboard = type("K", (), {"press_and_release": staticmethod(lambda _c: None)})()
    try:
        engine._paste_text(
            {"type": "paste", "source": "file", "path": "${폴더}\\문서.txt",
             "encoding": "utf-8"}, None)
    finally:
        macro_core.keyboard = real_keyboard
    assert put == ["여기 ${비밀글} 있음"], "파일 내용까지 펼쳤다"


def test_프로그램_실행_경로와_인자에_변수가_통한다():
    import subprocess

    engine = _engine(폴더="C:\\작업", 모드="빠름")
    launched = []
    real = subprocess.Popen
    subprocess.Popen = lambda cmd, *a, **k: launched.append(cmd)
    try:
        engine._launch_program({"name": "실행", "path": "${폴더}\\도구.exe",
                                "args": "--mode=${모드}"})
    finally:
        subprocess.Popen = real
    assert launched == [["C:\\작업\\도구.exe", "--mode=빠름"]]


def test_변수_담기의_직접_입력에_변수가_통한다():
    """변수 두 개를 합쳐 세 번째를 만드는 것이 액션 하나로 끝나야 한다."""
    engine = _engine(성="김", 이름="철수")
    engine._capture_value({"type": "capture_value", "var_name": "전체이름",
                           "source": "literal", "value": "${성}${이름}"})
    assert engine.variables["전체이름"] == "김철수"


def test_글자_담기_변수조작에도_변수가_통한다():
    """숫자 쪽(expr)이 이미 `${변수}`를 쓰므로 글자 쪽도 같아야 한다. 한쪽만 되면
    사용자는 어느 칸에서 되는지를 외워야 한다."""
    engine = _engine(도시="서울")
    engine._apply_var_edit({"var_edit_name": "인사", "var_edit_operator": "settext",
                            "var_edit_text": "${도시}에서 왔습니다"})
    assert engine.variables["인사"] == "서울에서 왔습니다"


def test_찾을_글자에도_변수가_통한다():
    """"방금 읽어둔 주문번호가 화면에 뜰 때까지"처럼 찾을 대상 자체가 실행할 때마다
    달라지는 경우가 이 기능의 본래 쓰임이다."""
    engine = _engine(주문번호="A-1234")
    texts = engine._get_condition_texts({"texts": ["${주문번호}", "고정글자"]})
    assert texts == ["A-1234", "고정글자"]


def test_창_닫기_대상에도_변수가_통한다():
    engine = _engine(제목="보고서")
    seen = []

    class _FakeWindows:
        def find_windows(self, title, process=None):
            seen.append((title, process))
            return []

    real = macro_core.window_utils
    macro_core.window_utils = _FakeWindows()
    try:
        engine._close_window_action({"type": "close_window", "target": "match",
                                     "title_pattern": "${제목}"})
    finally:
        macro_core.window_utils = real
    assert seen == [("보고서", None)]


def test_변수_조건의_견줄_값에도_변수가_통한다():
    """"이번에 읽은 값이 아까 읽은 값과 같은가"를 조건 하나로 물을 수 있어야 한다."""
    engine = _engine(지금="A-1234", 아까="A-1234")
    detected = engine._evaluate_single_condition(
        {"cond_type": "variable", "var_name": "지금", "var_operator": "==",
         "var_value": "${아까}"}, None, (0, 0))
    assert detected is True

    engine.variables["아까"] = "B-9999"
    assert engine._evaluate_single_condition(
        {"cond_type": "variable", "var_name": "지금", "var_operator": "==",
         "var_value": "${아까}"}, None, (0, 0)) is False
