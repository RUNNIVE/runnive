# SPDX-FileCopyrightText: 2026 ORNel
# SPDX-License-Identifier: GPL-3.0-only
"""목록 보기(`outline_state`), 안 도는 구성 경고(`check_state`), 오류 한 번에 모으기."""
import script_format

SRC = '''
condition "완료" variable done == 1
condition "안쓰는조건" variable x == 1

cycle "작업" window="메모장":
    click "시작" at (10, 20)
    when "완료" timeout=5s:
        var done = 0

cycle "안도는사이클":
    click "외톨이" at (1, 2)

sequence repeat 3:
    run cycle "작업"
'''


def _state():
    return script_format.parse_script(SRC, assets_dir=None)


def test_목록이_이름과_개수만_준다():
    o = script_format.outline_state(_state())
    assert [c["이름"] for c in o["사이클"]] == ["작업", "안도는사이클"]
    assert o["사이클"][0]["창바인딩"] == "메모장"
    assert [c["이름"] for c in o["조건"]] == ["완료", "안쓰는조건"]
    assert {a["이름"] for a in o["액션"]} == {"시작", "외톨이"}
    assert o["실행순서"] == ["사이클 작업"]
    assert o["반복"] == "count"


def test_목록이_안_쓰이는_액션을_표시한다():
    o = script_format.outline_state(_state())
    used = {a["이름"]: a["쓰임"] for a in o["액션"]}
    assert used["시작"] is True
    assert used["외톨이"] is True   # 사이클엔 들어 있다(그 사이클이 안 돌 뿐)


def test_실행순서에_없는_사이클을_경고한다():
    w = script_format.check_state(_state())
    assert any("안도는사이클" in x and "실행되지 않습니다" in x for x in w), w


def test_아무도_안_쓰는_조건을_경고한다():
    w = script_format.check_state(_state())
    assert any("안쓰는조건" in x for x in w), w
    # 실제로 쓰이는 조건은 조용해야 한다
    assert not any("'완료'" in x for x in w), w


def test_실행순서가_비면_경고한다():
    st = script_format.parse_script('cycle "c":\n    click "a" at (1,2)\n', assets_dir=None)
    w = script_format.check_state(st)
    assert any("비어 있습니다" in x and "sequence" in x for x in w), w


def test_멀쩡한_매크로는_경고가_없다():
    st = script_format.parse_script('''
cycle "작업":
    click "시작" at (10, 20)
sequence:
    run cycle "작업"
''', assets_dir=None)
    assert script_format.check_state(st) == []


def test_오류를_한번에_모아서_준다():
    # 세 군데가 틀렸다. 예전에는 첫 줄에서 멈춰 세 번 왕복해야 했다.
    base = script_format.parse_script(
        'cycle "c":\n    click "a" at (1,2)\nsequence:\n    run cycle "c"\n', assets_dir=None)
    bad = '''
action click "괜찮음" at (5, 6)
action nonsense "이상함"
cycle "d" repeat 이상함:
    click "b" at (1, 2)
wait 1s
'''
    data, errors = script_format.patch_script(bad, base, collect_errors=True)
    assert len(errors) == 3, [e["message"] for e in errors]
    msgs = " / ".join(e["message"] for e in errors)
    assert "알 수 없는 액션" in msgs and "정수가 아닙니다" in msgs
    assert "올 수 없는 명령" in msgs
    # 멀쩡한 줄은 그대로 적용돼 있어야 한다
    assert any(a.get("name") == "괜찮음" for a in data["actions"].values())
    for e in errors:
        assert e["line"] > 0 and e["text"], e


def test_모으기를_안_켜면_첫_오류에서_멈춘다():
    base = script_format.parse_script(
        'cycle "c":\n    click "a" at (1,2)\nsequence:\n    run cycle "c"\n', assets_dir=None)
    try:
        script_format.patch_script('action nonsense "x"\naction alsobad "y"', base)
        raise AssertionError("예외가 나야 한다")
    except script_format.ScriptParseError:
        pass


def test_오류가_있어도_원본은_안_바뀐다():
    base = script_format.parse_script(
        'cycle "c":\n    click "a" at (1,2)\nsequence:\n    run cycle "c"\n', assets_dir=None)
    before = len(base["actions"])
    script_format.patch_script('action nonsense "x"', base, collect_errors=True)
    assert len(base["actions"]) == before
