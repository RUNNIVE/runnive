# SPDX-FileCopyrightText: 2026 ORNel
# SPDX-License-Identifier: GPL-3.0-only
"""✂️ 텍스트 가공 (자르기·바꾸기·정규식으로 뽑기·숫자만 뽑기).

화면에서 읽어온 값은 **거의 언제나 그대로는 못 쓴다.** 화면에는 "합계 12,340원"이라고
적혀 있는데 필요한 것은 12340이다. 이 액션이 없으면 OCR로 읽는 기능이 반쪽이다.

여기 시험에서 가장 중요한 것은 두 가지다.
  - **정규식 폭탄을 실행하지 않는다.** 파이썬 정규식은 도는 동안 GIL을 놓지 않아서
    폭주하는 식 하나가 앱 전체를 얼린다 - 그 상태에서는 F10(정지)도 안 먹는다.
    시간 제한을 걸 수 없으므로 실행 전에 거절해야 한다.
  - **못 찾은 것을 조용히 빈 값으로 만들지 않는다.** 그러면 뒤따르는 조건이 전부
    "빈 값"으로 판단되며 매크로가 엉뚱하게 흘러간다.
"""
import time

import macro_core
import script_format
from macro_core import MacroEngine


def _engine(**variables):
    engine = MacroEngine()
    engine.variables = dict(variables)
    engine.update_status = lambda _m: None
    return engine


def _run(engine, **action):
    action.setdefault("var_name", "결과")
    action.setdefault("type", "text_edit")
    engine._text_edit(action)
    return engine.variables.get("결과")


# ── 연산 하나하나 ────────────────────────────────────────────────────────
def test_숫자만_뽑기가_쉼표와_단위를_넘긴다():
    """이 액션이 존재하는 가장 큰 이유다. "합계 12,340원" -> 12340."""
    engine = _engine(화면="합계  12,340원 입니다")
    assert _run(engine, op="number", source_text="${화면}") == 12340.0


def test_숫자만_뽑기는_음수와_소수도_읽는다():
    engine = _engine()
    assert _run(engine, op="number", source_text="잔액 -1,234.56원") == -1234.56


def test_숫자로_담기면_크기_비교가_바로_된다():
    """글자로 담으면 조건 쪽에서 "글자라서 크기 비교를 할 수 없습니다"가 된다 -
    "12,340원 이상이면"을 물을 수 없으면 뽑은 의미가 없다."""
    engine = _engine(화면="12,340원")
    _run(engine, op="number", source_text="${화면}")
    assert engine._evaluate_single_condition(
        {"cond_type": "variable", "var_name": "결과", "var_operator": ">=",
         "var_value": 10000}, None, (0, 0)) is True


def test_앞뒤_공백_없애기():
    engine = _engine()
    assert _run(engine, op="trim", source_text="  안녕  \n") == "안녕"


def test_바꾸기는_글자_그대로_바꾼다():
    engine = _engine()
    assert _run(engine, op="replace", source_text="12,340", find=",",
                replace_with="") == "12340"


def test_정규식_바꾸기는_찾은_조각을_다시_쓸_수_있다():
    """정규식 바꾸기의 쓸모 절반이 "찾은 조각을 자리만 바꿔 넣기"다."""
    engine = _engine()
    assert _run(engine, op="replace", source_text="2026-08-23", use_regex=True,
                find=r"(\d+)-(\d+)-(\d+)", replace_with=r"\3/\2/\1") == "23/08/2026"


def test_바꿔_넣을_글자의_역슬래시는_글자_그대로다():
    r"""`C:\new폴더`를 적었는데 `\n`이 줄바꿈이 되면 사용자는 영문을 모른다."""
    engine = _engine()
    assert _run(engine, op="replace", source_text="경로", use_regex=True,
                find="경로", replace_with=r"C:\new") == "C:\\new"


def test_변수에서_온_글자는_정규식_명령으로_해석되지_않는다():
    r"""**실측으로 잡은 버그.** 바꿔 넣을 글자를 먼저 펼친 뒤 치환 틀로 만들면, 변수 값
    안의 `\1`까지 "찾은 괄호 조각"으로 해석된다. 화면에서 읽어온 글자가 정규식 명령이
    되는 것이고(자격증명 참조를 한 번만 훑는 것과 같은 문제), 그 번호의 괄호가 없으면
    바꾸기가 통째로 실패했다."""
    engine = _engine(새값=r"a\1b")
    assert _run(engine, op="replace", source_text="xxx", use_regex=True,
                find="x+", replace_with="${새값}") == r"a\1b"


def test_사람이_적은_되찾기는_그대로_살아있다():
    """변수 값만 글자로 굳히는 것이지, 사용자가 직접 적은 `\\1`까지 막으면
    정규식 바꾸기를 켤 이유가 없어진다."""
    engine = _engine(꼬리="!")
    assert _run(engine, op="replace", source_text="2026-08-23", use_regex=True,
                find=r"(\d+)-(\d+)-(\d+)", replace_with=r"\3/\2/\1${꼬리}") == "23/08/2026!"


def test_없는_괄호를_가리키면_고치는_법을_알려준다():
    """파이썬 원문 오류는 영어라("invalid group reference 1") 어느 칸이 문제인지 모르면
    사용자는 정규식 쪽만 들여다보게 된다."""
    engine = _engine()
    seen = []
    engine._log_and_notify = lambda ctx, exc, **k: seen.append(str(exc))
    _run(engine, op="replace", source_text="abc", use_regex=True,
         find="b", replace_with=r"\1")
    assert any("괄호 번호" in m for m in seen), seen


def test_바꾼_결과가_원문과_같아도_바꾼_것은_바꾼_것이다():
    """공백을 하나로 줄이는 것처럼 **이미 정돈된 글자**는 바꿔도 결과가 같다. 이것을
    "찾는 것이 없다"로 보면 기본 설정(변수를 그대로 둠) 때문에 변수에 **이전 값**이
    남는다 - 사용자는 방금 손질한 값이 들어 있다고 믿고 그 값으로 조건을 판단한다."""
    engine = _engine(결과="지난번_값")
    assert _run(engine, op="replace", source_text="a b", find=r"\s+",
                replace_with=" ", use_regex=True) == "a b"
    engine = _engine(결과="지난번_값")
    assert _run(engine, op="replace", source_text="a-b", find="-",
                replace_with="-") == "a-b"


def test_바꿀_글자가_정말_없으면_못_찾은_것으로_둔다():
    """반대쪽도 지켜야 한다 - 없는 것을 "바꿨다"고 하면 못 찾았을 때의 처리
    (그대로 둘지, 비울지, 멈출지)가 영영 안 돌아간다."""
    engine = _engine(결과="지난번_값")
    assert _run(engine, op="replace", source_text="abc", find="z",
                replace_with="y") == "지난번_값"



def test_정규식으로_뽑기():
    engine = _engine(파일명="보고서_20260823.xlsx")
    assert _run(engine, op="extract", source_text="${파일명}",
                pattern=r"_(\d{8})\.", group=1) == "20260823"


def test_정규식으로_전부_뽑으면_줄바꿈으로_이어진다():
    """목록은 새 변수 종류를 만들지 않고 줄바꿈으로 나눈 글자로 둔다 - QR 여러 개를
    담을 때 이미 쓰는 방식과 같고, 저장 형식이 안 바뀐다."""
    engine = _engine()
    assert _run(engine, op="extract", source_text="a1 b2 c3",
                pattern=r"[a-z](\d)", group=1, extract_all=True) == "1\n2\n3"


def test_없는_괄호_번호를_고르면_분명히_알려준다():
    engine = _engine()
    seen = []
    engine._log_and_notify = lambda ctx, exc, **k: seen.append(f"{ctx}: {exc}")
    _run(engine, op="extract", source_text="abc", pattern=r"(a)", group=5)
    assert any("괄호 5번" in m for m in seen), seen


def test_전부_뽑기도_없는_괄호_번호를_그냥_넘기지_않는다():
    """한 개만 뽑을 때는 오류로 알려주면서, 전부 뽑을 때는 빈 줄만 잔뜩 담고도
    "찾았다"로 넘어갔다. 변수에 빈 줄만 들어가면 뒤따르는 조건이 전부 "빈 값"으로
    판단되며 매크로가 조용히 엉뚱하게 흘러간다."""
    engine = _engine(결과="지난번_값")
    seen = []
    engine._log_and_notify = lambda ctx, exc, **k: seen.append(f"{ctx}: {exc}")
    got = _run(engine, op="extract", source_text="a1 b2 c3",
               pattern=r"([a-z])(\d)", group=5, extract_all=True)
    assert any("괄호 5번" in m for m in seen), seen
    assert got == "지난번_값", got



def test_잘라내기는_뒤에서부터도_센다():
    engine = _engine()
    assert _run(engine, op="substring", source_text="abcdefg", start=2, length=3) == "cde"
    assert _run(engine, op="substring", source_text="abcdefg", start=-3) == "efg"


def test_잘라낼_글자_수가_음수면_조용히_뒤를_자르지_않는다():
    """파이썬에서 source[0:0 + (-2)]는 "뒤 두 글자를 뺀 것"이 된다. 칸 이름이
    "몇 글자"이므로 -2를 적은 사람은 두 글자를 기대한다 - 조용히 다른 것을 주느니
    무엇이 틀렸는지 말해야 한다."""
    engine = _engine(결과="지난번_값")
    seen = []
    engine._log_and_notify = lambda ctx, exc, **k: seen.append(f"{ctx}: {exc}")
    assert _run(engine, op="substring", source_text="abcdef", start=0,
                length=-2) == "지난번_값"
    assert any("0 이상" in m for m in seen), seen


def test_몇_글자가_0이면_글자로_적혀도_끝까지다():
    """스크립트나 AI가 만든 파일에서는 0이 글자("0")로 올 수 있다. 숫자 0은 끝까지인데
    글자 "0"은 빈 값이 되던 어긋남을 막는다 - 같은 뜻을 적었는데 결과가 달라지면
    사용자는 원인을 찾을 수 없다."""
    assert _run(_engine(), op="substring", source_text="abcdef",
                start=1, length=0) == "bcdef"
    assert _run(_engine(), op="substring", source_text="abcdef",
                start=1, length="0") == "bcdef"



def test_나누기는_한_조각이나_전부를_준다():
    engine = _engine()
    assert _run(engine, op="split", source_text="가,나,다", separator=",", index=1) == "나"
    assert _run(engine, op="split", source_text="가,나,다", separator=",",
                index="all") == "가\n나\n다"


def test_나누기_구분자로_줄바꿈을_적을_수_있다():
    """화면 입력칸에서는 줄바꿈을 직접 못 적는다."""
    engine = _engine()
    assert _run(engine, op="split", source_text="첫줄\n둘째줄", separator="\\n",
                index=1) == "둘째줄"


def test_글자수와_개수는_숫자로_담긴다():
    engine = _engine()
    assert _run(engine, op="length", source_text="abc") == 3.0
    assert _run(engine, op="count", source_text="가,나,다", find=",") == 2.0


def test_대소문자_바꾸기():
    engine = _engine()
    assert _run(engine, op="upper", source_text="abC") == "ABC"
    assert _run(engine, op="lower", source_text="AbC") == "abc"


def test_재료에_변수가_통한다():
    engine = _engine(원본="  값  ")
    assert _run(engine, op="trim", source_text="${원본}") == "값"


# ── 못 찾았을 때 ────────────────────────────────────────────────────────
def test_못_찾으면_기본은_변수를_그대로_둔다():
    """조용히 빈 값으로 만들면 뒤따르는 조건이 전부 "빈 값"으로 판단된다."""
    engine = _engine(결과="예전값")
    _run(engine, op="extract", source_text="숫자없음", pattern=r"(\d+)", group=1)
    assert engine.variables["결과"] == "예전값"


def test_못_찾았을_때_빈_값으로_둘_수도_있다():
    engine = _engine(결과="예전값")
    _run(engine, op="extract", source_text="숫자없음", pattern=r"(\d+)", group=1,
         on_no_match="empty")
    assert engine.variables["결과"] == ""


def test_못_찾았을_때_정지할_수도_있다():
    engine = _engine()
    engine.is_running = True
    try:
        _run(engine, op="extract", source_text="숫자없음", pattern=r"(\d+)", group=1,
             on_no_match="stop")
        raise AssertionError("정지하지 않았다")
    except macro_core.MacroTriggerException:
        pass
    assert engine.is_running is False


def test_못_찾은_것은_실패_기록에_남는다():
    """상태줄 한 줄로 흘려보내면 나중에 왜 값이 안 바뀌었는지 알 수 없다."""
    engine = _engine()
    _run(engine, op="extract", source_text="숫자없음", pattern=r"(\d+)", group=1)
    failure = engine.last_failure or {}
    assert failure.get("kind") == "text_no_match", failure
    assert "텍스트 가공" in failure.get("what", ""), failure
    assert failure.get("outcome") == "변수를 그대로 둠", failure


# ── 정규식 폭탄을 실행하지 않는다 ───────────────────────────────────────
def test_반복_안의_반복은_실행_전에_거절한다():
    """파이썬 정규식은 도는 동안 GIL을 놓지 않아서, 폭주하는 식 하나가 앱 전체를
    얼린다. 시간 제한을 걸 수 없으므로(별도 스레드도 같이 멈춘다) 받지 말아야 한다."""
    engine = _engine()
    seen = []
    engine._log_and_notify = lambda ctx, exc, **k: seen.append(f"{ctx}: {exc}")
    started = time.time()
    _run(engine, op="extract", source_text="a" * 40 + "b", pattern=r"(a+)+$", group=1)
    assert time.time() - started < 5, "정규식이 실제로 실행됐다 - 앱이 얼어붙는다"
    assert any("반복 안에 또 반복" in m for m in seen), seen


def test_거절_메시지는_고치는_법을_알려준다():
    """"정규식 오류"만 띄우면 사용자는 자기 식의 어디가 문제인지 알 방법이 없다."""
    engine = _engine()
    seen = []
    engine._log_and_notify = lambda ctx, exc, **k: seen.append(str(exc))
    _run(engine, op="extract", source_text="x", pattern=r"(\d*)*", group=1)
    assert any("*" in m and ("빼" in m or "→" in m) for m in seen), seen


def test_멀쩡한_정규식은_막지_않는다():
    """오판정이 잦으면 사용자는 이 기능을 아예 못 쓴다.

    **`(a{1,3})+`는 여기서 빠졌다.** 예전에는 "횟수로 묶여 있으니 안전하다"고 보고
    멀쩡한 쪽에 두었는데, 실측하니 아니었다:

        재료 21자 -> 0.02초    재료 29자 -> 3.4초
        재료 25자 -> 0.29초    재료 32자 -> 23초 (그 뒤로는 몇 분)

    안쪽이 횟수로 묶여 있어도 **갈래가 셋 이상이면** 바깥의 무제한 반복과 곱해져
    폭주한다. 글자 한도가 10만 자라 실제 매크로에서는 사실상 영영 안 끝난다.
    갈래가 둘인 `(a{1,2})+`는 실측에서 정상이라 그쪽을 대신 넣는다.
    """
    engine = _engine()
    for pattern in (r"(cat|dog)+", r"[0-9]+", r"_(\d{8})\.", r"([0-9,]+)원",
                    r"^(\s*\w+)$", r"(a{1,2})+", r"\(\d+\)+",
                    r"(\d{1,3}\.){3}\d{1,3}"):
        assert MacroEngine._nested_quantifier(pattern) is None, pattern
    assert _run(engine, op="extract", source_text="사과 3개",
                pattern=r"([0-9,]+)개", group=1) == "3"


def test_잘못된_정규식은_한글로_알려준다():
    engine = _engine()
    seen = []
    engine._log_and_notify = lambda ctx, exc, **k: seen.append(str(exc))
    _run(engine, op="extract", source_text="x", pattern=r"(abc", group=1)
    assert any("정규식이 올바르지 않습니다" in m for m in seen), seen


def test_너무_긴_글자는_정규식에_넣지_않는다():
    engine = _engine()
    seen = []
    engine._log_and_notify = lambda ctx, exc, **k: seen.append(str(exc))
    _run(engine, op="extract", source_text="가" * (MacroEngine.TEXT_MAX_REGEX_INPUT + 1),
         pattern=r"(가)", group=1)
    assert any("너무 깁니다" in m for m in seen), seen


# ── 스크립트 왕복 ───────────────────────────────────────────────────────
TEXT_SRC = '''
cycle "값 다듬기":
    text_edit "가격뽑기" into="가격" op=number from="${화면글자}"
    text_edit "쉼표빼기" into="가격글자" op=replace from="${화면글자}" find="," with=""
    text_edit "날짜뽑기" into="날짜" op=extract from="${파일명}" pattern="_(\\d{8})\\." group=1 case on_no_match=stop
    text_edit "조각내기" into="조각" op=split from="${목록}" by="," index=2
    text_edit "앞부분" into="앞" op=substring from="${긴글}" start=0 length=5
    text_edit "정리" into="정리" op=trim from="${여백}"

sequence:
    run cycle "값 다듬기"
'''


def _snapshot(data):
    return sorted(
        (a.get("name"), a.get("op"), a.get("var_name"), a.get("source_text"),
         a.get("find"), a.get("replace_with"), a.get("pattern"), a.get("group"),
         a.get("separator"), a.get("index"), a.get("start"), a.get("length"),
         a.get("case_sensitive"), a.get("on_no_match"))
        for a in data["actions"].values() if a.get("type") == "text_edit")


def test_스크립트로_읽힌다():
    data = script_format.parse_script(TEXT_SRC, assets_dir=None)
    acts = {a["name"]: a for a in data["actions"].values()}
    assert acts["가격뽑기"]["op"] == "number"
    assert acts["가격뽑기"]["var_name"] == "가격"
    assert acts["쉼표빼기"]["find"] == "," and acts["쉼표빼기"]["replace_with"] == ""
    assert acts["날짜뽑기"]["pattern"] == r"_(\d{8})\."
    assert acts["날짜뽑기"]["group"] == 1
    assert acts["날짜뽑기"]["case_sensitive"] is True
    assert acts["날짜뽑기"]["on_no_match"] == "stop"
    assert acts["조각내기"]["separator"] == "," and acts["조각내기"]["index"] == 2
    assert acts["앞부분"]["start"] == 0 and acts["앞부분"]["length"] == 5


def test_왕복해도_그대로다():
    """왕복에서 값이 하나라도 빠지면, 사용자는 스크립트를 한 번 열어봤을 뿐인데
    설정이 조용히 사라진다."""
    first = script_format.parse_script(TEXT_SRC, assets_dir=None)
    text = script_format.generate_script(first, assets_dir=None)
    second = script_format.parse_script(text, assets_dir=None)
    assert _snapshot(first) == _snapshot(second)
    assert "raw_action" not in text, "읽을 수 있는 문장 대신 base64로 나갔다"


def test_연산에_없는_칸은_내보내지_않는다():
    """`op=trim`인데 `pattern=`이 붙은 줄이 나가면 읽는 사람도 AI도 동작하는 줄 안다."""
    data = script_format.parse_script(
        'cycle "c":\n    text_edit "a" into="v" op=trim from="${x}"\n\nsequence:\n    run cycle "c"\n',
        assets_dir=None)
    for action in data["actions"].values():
        action["pattern"] = "사용되지 않는 값"
    text = script_format.generate_script(data, assets_dir=None)
    assert "pattern=" not in text, text


def test_잘못_쓰면_무엇이_틀렸는지_알려준다():
    bad = [
        ('text_edit "a" op=trim from="x"', "into"),
        ('text_edit "a" into="v" op=없는연산', "op"),
        ('text_edit "a" into="v" op=extract from="x"', "pattern"),
        ('text_edit "a" into="v" op=replace from="x"', "find"),
    ]
    for line, expected in bad:
        src = f'cycle "c":\n    {line}\n\nsequence:\n    run cycle "c"\n'
        try:
            script_format.parse_script(src, assets_dir=None)
            raise AssertionError(f"오류를 안 냈다: {line}")
        except script_format.ScriptParseError as exc:
            assert expected in str(exc), f"{line} -> {exc}"


def test_재료로_읽는_변수는_안_쓰는_변수로_잘못_보고되지_않는다():
    data = script_format.parse_script(TEXT_SRC, assets_dir=None)
    warnings = script_format._check_variable_use(data)
    assert not any("화면글자" in w and "안 쓰" in w for w in warnings), warnings
