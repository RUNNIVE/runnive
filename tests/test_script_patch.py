# SPDX-FileCopyrightText: 2026 ORNel
# SPDX-License-Identifier: GPL-3.0-only
"""스크립트 부분 수정(`patch_script`).

이 기능의 존재 이유는 하나다: **적지 않은 것이 사라지지 않는 것.** 그래서 시험도 대부분
"안 건드린 게 그대로인가"를 본다. 바뀌는 쪽보다 안 바뀌는 쪽이 깨지기 쉽고, 깨졌을 때
사용자가 알아채기 어렵다.
"""
import script_format

BASE_SRC = '''
condition "완료" variable done == 1
condition "오류" variable err == 1

cycle "첫번째":
    click "시작버튼" at (10, 20)
    wait 1s
    click "다음버튼" at (30, 40)

cycle "두번째":
    key "저장" s ctrl

sequence repeat 5:
    run cycle "첫번째"
    run cycle "두번째"
'''


def _base():
    return script_format.parse_script(BASE_SRC, assets_dir=None)


def _names(state, key):
    return [x.get("name") for x in state[key]]


def _action(state, name):
    return [a for a in state["actions"].values() if a.get("name") == name][0]


def test_액션_하나만_고쳐도_나머지가_그대로다():
    out = script_format.patch_script('action click "시작버튼" at (999, 888)', _base())
    assert _action(out, "시작버튼")["coords"] == [[999.0, 888.0]]
    # 나머지가 전부 살아 있어야 한다
    assert _action(out, "다음버튼")["coords"] == [[30.0, 40.0]]
    assert _names(out, "cycles") == ["첫번째", "두번째"]
    assert _names(out, "conditions") == ["완료", "오류"]
    assert len(out["global_sequence"]) == 2
    assert out["global_loop_count"] == 5


def test_사이클_하나만_바꿔도_다른_사이클과_조건이_남는다():
    out = script_format.patch_script('''
cycle "두번째":
    key "저장" s ctrl
    key "닫기" w ctrl
''', _base())
    assert _names(out, "cycles") == ["첫번째", "두번째"]
    assert len(out["cycles"][1]["actions"]) == 2
    # 첫번째는 손 안 댐. 스텝은 2개다 - `wait`은 별도 스텝이 아니라 앞 액션의 대기 시간이다.
    assert len(out["cycles"][0]["actions"]) == 2
    assert _names(out, "conditions") == ["완료", "오류"]


def test_사이클을_바꿔도_전체실행순서의_번호가_안_깨진다():
    # 제자리 교체가 아니라 지웠다 붙이면 global_sequence의 cycle_index가 엉뚱한 걸 가리킨다.
    base = _base()
    before = [s.get("cycle_index") for s in base["global_sequence"]]
    out = script_format.patch_script('cycle "첫번째":\n    click "새버튼" at (1, 2)\n', base)
    after = [s.get("cycle_index") for s in out["global_sequence"]]
    assert before == after, f"사이클 번호가 밀림: {before} -> {after}"
    assert out["cycles"][0]["name"] == "첫번째"


def test_조건_하나만_바꿔도_번호가_안_밀린다():
    # 사이클 스텝이 조건을 번호로 가리키므로 순서가 밀리면 엉뚱한 조건을 보게 된다.
    base = script_format.parse_script(BASE_SRC + '''
cycle "감시":
    when "오류" timeout=5s:
        var done = 1
''', assets_dir=None)
    idx_before = base["conditions"].index(
        [c for c in base["conditions"] if c["name"] == "오류"][0])
    out = script_format.patch_script('condition "오류" variable err == 99', base)
    idx_after = out["conditions"].index(
        [c for c in out["conditions"] if c["name"] == "오류"][0])
    assert idx_before == idx_after, "조건 순서가 밀림"
    assert out["conditions"][idx_after]["var_value"] == 99
    assert _names(out, "conditions") == ["완료", "오류"]


def test_전체실행순서만_바꿔도_사이클과_액션이_남는다():
    out = script_format.patch_script('''
sequence repeat 2:
    run cycle "두번째"
''', _base())
    assert out["global_loop_count"] == 2
    assert len(out["global_sequence"]) == 1
    assert _names(out, "cycles") == ["첫번째", "두번째"]
    assert _action(out, "시작버튼")["coords"] == [[10.0, 20.0]]


def test_없던_것을_적으면_추가된다():
    out = script_format.patch_script('''
condition "새조건" variable x == 1

cycle "새사이클":
    click "새액션" at (5, 6)
''', _base())
    assert _names(out, "cycles") == ["첫번째", "두번째", "새사이클"]
    assert _names(out, "conditions") == ["완료", "오류", "새조건"]
    assert _action(out, "새액션")["coords"] == [[5.0, 6.0]]


def test_빈_조각은_아무것도_안_바꾼다():
    base = _base()
    out = script_format.patch_script("", base)
    assert _names(out, "cycles") == _names(base, "cycles")
    assert _names(out, "conditions") == _names(base, "conditions")
    assert len(out["actions"]) == len(base["actions"])
    assert out["global_sequence"] == base["global_sequence"]


def test_최상위에_이상한_것을_적으면_거부한다():
    for stmt in ['click "버튼" at (1, 2)', 'run cycle "첫번째"', 'wait 1s']:
        try:
            script_format.patch_script(stmt, _base())
            raise AssertionError(f"거부해야 하는데 통과함: {stmt}")
        except script_format.ScriptParseError as e:
            assert "부분 수정에 올 수 없는" in str(e), f"{stmt!r} -> 안내가 불친절: {e}"


def test_액션의_배경입력_표시도_부분수정으로_바꿀_수_있다():
    out = script_format.patch_script(
        'action click "시작버튼" at (10, 20) background relative', _base())
    a = _action(out, "시작버튼")
    assert a.get("input_mode") == "background"
    assert a.get("coord_space") == "relative"


def test_부분수정이_넘겨받은_원본을_건드리지_않는다():
    # 실제로 났던 버그. 얕은 복사라 안쪽 dict을 공유했고, ensure_action의 update()가
    # 원본까지 같이 고쳤다. 그러면 미리보기가 항상 "안 바뀜"으로 나온다.
    base = _base()
    before = _action(base, "시작버튼")["coords"]
    script_format.patch_script('action click "시작버튼" at (777, 888)', base)
    assert _action(base, "시작버튼")["coords"] == before, "원본이 함께 변경됨"


def test_요약이_바뀐것과_안바뀐것을_구분한다():
    base = _base()
    out = script_format.patch_script('action click "시작버튼" at (777, 888)', base)
    s = script_format.diff_states(base, out)
    assert [c["이름"] for c in s["바뀜"]["액션"]] == ["시작버튼"]
    assert "좌표" in s["바뀜"]["액션"][0]["무엇"]
    assert s["추가됨"]["액션"] == []
    assert s["그대로"]["액션"] == 2, s["그대로"]      # 다음버튼, 저장
    assert s["그대로"]["사이클"] == 2 and s["그대로"]["조건"] == 2
    assert s["실행순서"] == "그대로"


def test_요약이_덮어쓰기를_경고한다():
    # 이름이 곧 식별자라, 에이전트가 흔한 이름을 쓰면 남의 액션이 조용히 사라진다.
    base = _base()
    out = script_format.patch_script('action click "시작버튼" at (1, 1)', base)
    s = script_format.diff_states(base, out)
    assert any("덮어썼습니다" in w and "시작버튼" in w for w in s["경고"]), s["경고"]


def test_새로_추가한_것은_경고하지_않는다():
    base = _base()
    out = script_format.patch_script('action click "완전히새로운버튼" at (1, 1)', base)
    s = script_format.diff_states(base, out)
    assert s["추가됨"]["액션"] == ["완전히새로운버튼"]
    assert not any("덮어썼" in w for w in s["경고"]), s["경고"]


def test_실행순서에_없는_사이클을_경고한다():
    # 문법은 맞는데 실행하면 아무 일도 안 일어나는, 가장 흔한 실수.
    base = _base()
    out = script_format.patch_script('''
cycle "혼자있는사이클":
    click "외톨이" at (1, 2)
''', base)
    s = script_format.diff_states(base, out)
    assert any("실행 순서" in w and "혼자있는사이클" in w for w in s["경고"]), s["경고"]


def test_실행순서를_바꾸면_요약에_나온다():
    base = _base()
    out = script_format.patch_script('sequence repeat 9:\n    run cycle "두번째"\n', base)
    s = script_format.diff_states(base, out)
    assert s["실행순서"] == "바뀜"


def test_액션_부분수정이_관계없는_전체상태를_초기화하지_않는다():
    base = _base()
    base.update({
        "schema_version": 3,
        "global_monitors": [{"condition_index": 0, "after_trigger": "resume"}],
        "global_cycle_order": "2-1",
        "global_cycles": [{"cycle_index": 1, "interval": 3}],
        "hide_overlay": True,
        "use_antiban": False,
        "variables": {"누적": 9},
        "variable_initial": {"누적": 1},
        "current_cycle_idx": 1,
    })

    out = script_format.patch_script('action click "시작버튼" at (777, 888)', base)

    for key in ("schema_version", "global_monitors", "global_cycle_order", "global_cycles",
                "hide_overlay", "use_antiban", "variables", "variable_initial",
                "current_cycle_idx"):
        assert out[key] == base[key], f"부분 수정이 {key}를 변경함: {out.get(key)!r}"


def test_아무것도_안_바꾸면_요약도_비어있다():
    base = _base()
    s = script_format.diff_states(base, script_format.patch_script("", base))
    assert s["바뀜"]["액션"] == [] and s["추가됨"]["액션"] == []
    assert s["경고"] == [] and s["실행순서"] == "그대로"


def test_요약이_켜고끈_설정도_알려준다():
    base = _base()
    out = script_format.patch_script(
        'action click "시작버튼" at (10, 20) background', base)
    s = script_format.diff_states(base, out)
    desc = s["바뀜"]["액션"][0]["무엇"]
    assert "커서 안 움직이기 켜짐" in desc, desc


def test_찾아클릭도_부분수정으로_추가할_수_있다():
    out = script_format.patch_script(
        'action find_click "확인찾기" text ["확인"] not_found=stop', _base())
    a = _action(out, "확인찾기")
    assert a["type"] == "find_click" and a["texts"] == ["확인"]
    assert a["not_found_action"] == "stop"
    assert _names(out, "cycles") == ["첫번째", "두번째"]
