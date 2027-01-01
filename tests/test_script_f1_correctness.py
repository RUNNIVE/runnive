# SPDX-FileCopyrightText: 2026 ORNel
# SPDX-License-Identifier: GPL-3.0-only
"""Script(.ams) v1 정확성 - Step F-1.

형식(v1 출력)은 그대로 두고, 조사(Step F)에서 실험으로 확인한 잘못들을 고정한다.

- 전체 읽기(parse_script)와 부분 수정(patch_script)이 같은 글에 같은 결과를 낸다.
- 대상 칸이 없는 옛 실행 순서 트리거는 엔진이 '첫 사이클 실행'으로 도는데, 다시 읽어도 그대로다.
- 쓰이지 않은 옵션(오타)·잘못된 켜기/끄기 값은 조용히 사라지지 않는다(경고 또는 오류).
- 같은 이름의 다른 정의는 알리고, 겹친 이름은 '구분용 이름'으로 적되 원래 이름을 지킨다.
- 숨은 보존 데이터(preserve=)가 손상되면 어느 줄이 왜 깨졌고 어떻게 되살리는지 말한다.
"""
import base64
import copy
import json
import os
import re
import tempfile

import pytest

import script_format as sf
from macro_core import MacroEngine

ASSETS = tempfile.mkdtemp(prefix="ornel_f1_assets_")


# ---------------------------------------------------------------- 자료
def _step(aid, **kw):
    # MacroEngine._make_cycle_step / /api/cycle/action/add 와 같은 모양
    step = {"action_id": aid, "interval": 1.0, "interval_unit": "s", "interval_mode": "fixed",
            "interval_min": 0.5, "interval_max": 2.0, "interval_min_unit": "s", "interval_max_unit": "s",
            "loop_mode": "count", "loop_count": 1, "loop_duration": 60.0, "loop_duration_unit": "s"}
    step.update(kw)
    return step


def _act(aid, name, coords, **kw):
    action = {"id": aid, "name": name, "type": "single", "coords": coords, "interval": 1.0,
              "interval_unit": "초", "loop_mode": "once", "loop_count": 1, "loop_duration": 1.0,
              "loop_duration_unit": "초"}
    action.update(kw)
    return action


def _state():
    actions = {
        "a1": _act("a1", "아이디 입력", [[500, 300]]),
        "a2": _act("a2", "로그인 클릭", [[640, 450]], retry_enabled=True, retry_cond_index=0,
                   retry_max=3, retry_timeout=3, retry_timeout_unit="s", retry_expect="appear",
                   retry_on_fail="continue"),
        "a3": _act("a3", "검색창 클릭", [[300, 80]], coord_space="relative"),
        "a4": _act("a4", "저장 클릭", [[900, 700]]),
        "a5": _act("a5", "녹화만 해 둔 액션", [[10, 10]]),
    }
    trig = lambda ci, **kw: dict({"type": "trigger", "cond_index": ci, "timeout": 10, "timeout_unit": "s",
                                  "not_detected_action": "skip", "after_trigger": "resume"}, **kw)
    end = {"type": "trigger_end"}
    return {
        "schema_version": 1,
        "actions": actions,
        "action_order": ["a1", "a2", "a3", "a4", "a5"],
        "cycles": [
            {"name": "로그인", "loop_mode": "once", "loop_count": 3, "loop_duration": 60.0,
             "loop_duration_unit": "s",
             "actions": [_step("a1"), trig(0, timeout=15, not_detected_action="stop"), end,
                         _step("a2", interval_mode="random", interval_min=0.5, interval_max=1.5)]},
            {"name": "상품 검색", "loop_mode": "count", "loop_count": 3, "loop_duration": 60.0,
             "loop_duration_unit": "s", "action_order_str": "2-1",
             "repeat_interval_mode": "fixed", "repeat_interval": 2.0, "repeat_interval_unit": "s",
             "window_binding": {"enabled": True, "title_pattern": "쇼핑몰", "process_name": "chrome.exe",
                                "align_enabled": False, "align_x": 100, "align_y": 50,
                                "align_width": 1600, "align_height": 900},
             "actions": [_step("a3"), _step("a4", interval=2.5, interval_unit="ms")]},
            {"name": "오류 처리", "loop_mode": "once", "loop_count": 1, "loop_duration": 60.0,
             "loop_duration_unit": "s", "actions": [_step("a4")]},
        ],
        "conditions": [
            {"cond_type": "variable", "name": "로그인 완료", "var_name": "로그인됨", "var_operator": "==",
             "var_value": 1, "trigger_mode": "appear"},
            {"cond_type": "variable", "name": "오류 표시", "var_name": "오류", "var_operator": "==", "var_value": 1},
        ],
        "global_monitors": [], "global_cycle_order": "", "global_cycles": [],
        "global_sequence": [
            {"type": "cycle", "cycle_index": 0, "interval": 0.0, "interval_mode": "fixed", "interval_unit": "s",
             "loop_mode": "once", "loop_count": 1,
             "var_edit_name": "로그인횟수", "var_edit_operator": "+", "var_edit_value": 1},
            {"type": "trigger", "condition_index": 0, "is_background": False, "target_type": "none",
             "after_trigger": "resume", "timeout": 15, "timeout_unit": "s", "not_detected_action": "stop"},
            {"type": "trigger", "condition_index": 1, "is_background": True, "target_type": "cycle",
             "target_index": 2, "after_trigger": "resume", "trigger_mode": "appear"},
            {"type": "cycle", "cycle_index": 1, "interval": 1.0, "interval_mode": "fixed", "interval_unit": "s",
             "loop_mode": "count", "loop_count": 3},
            {"type": "cycle", "cycle_index": 1, "interval": 0.0, "interval_mode": "random", "interval_unit": "s",
             "interval_min": 0.5, "interval_max": 1.5, "loop_mode": "duration", "loop_duration": 5,
             "loop_duration_unit": "m"},
        ],
        "global_loop_mode": "count", "global_loop_count": 3, "global_loop_duration": 60.0,
        "global_loop_duration_unit": "s",
        "hide_overlay": True, "use_antiban": True, "stop_on_user_input": True,
        "skip_run_options_prompt": False,
        "variables": {"로그인횟수": 0, "로그인됨": 0, "오류": 0}, "variable_initial": {"로그인횟수": 0},
        "current_cycle_idx": 0,
    }


def _load(data):
    """import/patch와 같은 길(load_from_file)을 지난 모양 - 앱이 실제로 받아들이는 상태."""
    engine = MacroEngine(update_status_callback=lambda message: None)
    folder = tempfile.mkdtemp(prefix="ornel_f1_load_")
    path = os.path.join(folder, "m.json")
    with open(path, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False)
    assert engine.load_from_file(path)
    return json.loads(json.dumps(engine.macro_data_dict(), ensure_ascii=False))


def _gen(data, preserve=True):
    # 이 파일은 v1 글(preserve=)을 읽는 규칙을 지킨다 - F-3부터 기본 쓰기는 v2라 v1 생성기를 명시한다.
    # (옛 파일은 계속 열려야 하므로 v1 읽기 규칙은 그대로 시험한다.)
    return sf.generate_script(data, assets_dir=ASSETS, include_preserve=preserve, version=1)


def _parse(text, warnings=None):
    if warnings is None:
        return sf.parse_script(text, assets_dir=ASSETS)
    return sf.parse_script(text, assets_dir=ASSETS, warnings=warnings)


def _block(text, header_prefix):
    """글에서 머리줄이 header_prefix로 시작하는 블록 하나를 잘라 온다."""
    lines = text.split("\n")
    start = next(i for i, l in enumerate(lines) if l.startswith(header_prefix))
    end = start + 1
    while end < len(lines) and (lines[end].startswith(" ") or not lines[end].strip()):
        if not lines[end].strip():
            break
        end += 1
    return "\n".join(lines[start:end]) + "\n"


_NEUTRAL = {"trigger_mode": "always", "match_mode": "any", "remote_alert_on_trigger": False}


def _meaning(state):
    """실행 의미가 같은 표현 차이(빈 기본값 채움, '1회 반복'의 count/once 표기)를 지운 모양."""
    s = copy.deepcopy(state)
    # 시작값이 없는 변수는 지금 값이 시작값이다(화면 변수 표·script_format이 그렇게 읽는다, 2026-11-07).
    if isinstance(s, dict) and "variables" in s:
        initial = s.setdefault("variable_initial", {})
        for name, value in (s.get("variables") or {}).items():
            initial.setdefault(name, value)
        s["variable_initial"] = {k: float(v) if isinstance(v, (int, float)) and not isinstance(v, bool) else v
                                 for k, v in initial.items()}

    def norm(obj):
        if isinstance(obj, dict):
            if obj.get("loop_mode") in ("count", "once") and obj.get("loop_count", 1) == 1 and "action_id" in obj:
                obj["loop_mode"] = "once"
            if obj.get("target_type") == "none":
                obj.pop("target_index", None)
            for k in list(obj):
                v = obj[k]
                if v is None or (k in _NEUTRAL and v == _NEUTRAL[k]):
                    obj.pop(k)
                else:
                    norm(v)
        elif isinstance(obj, list):
            for x in obj:
                norm(x)
    norm(s)
    return s


# ---------------------------------------------------------------- 1. v1 출력은 그대로
def test_정상_매크로의_v1_출력_모양은_그대로다():
    text = _gen(_load(_state()), preserve=False)
    assert text.splitlines()[:9] == [
        'variable "로그인횟수" value=0 initial=0',
        'variable "로그인됨" value=0',
        'variable "오류" value=0',
        '',
        'cycle "로그인":',
        '    click "아이디 입력" at (500, 300)',
        '    wait 1s',
        '    when "로그인 완료" timeout=15s on_timeout=stop:',
        '        # (비어 있음)',
    ]
    assert '    run cycle "상품 검색" repeat 3 wait 1s' in text
    assert "preserve=" not in text and "#" not in text.replace("# (비어 있음)", "")
    full = _gen(_load(_state()))
    assert full.startswith("state hide_overlay=true use_antiban=true stop_on_user_input=true ")
    # 생성된 글을 다시 읽어도 경고가 하나도 없다(거짓 경고 없음)
    for t in (text, full):
        w = []
        _parse(t, w)
        assert w == [], w


# ---------------------------------------------------------------- 2. 전체 왕복은 실행 의미를 지킨다
def test_전체_왕복은_실행_의미를_지킨다():
    base = _load(_state())
    back = _load(_parse(_gen(base)))
    assert _meaning(back) == _meaning(base)


# ---------------------------------------------------------------- 3. 부분 수정 = 전체 읽기
@pytest.mark.parametrize("header", ['cycle "로그인"', 'cycle "상품 검색"', 'cycle "오류 처리"'])
def test_보존_데이터가_있는_같은_사이클_글은_전체_읽기와_부분_수정이_같다(header):
    base = _load(_state())
    full_text = _gen(base)
    via_full = _load(_parse(full_text))
    via_patch = _load(sf.patch_script(_block(full_text, header), base, assets_dir=ASSETS))
    i = [c["name"] for c in base["cycles"]].index(header.split('"')[1])
    assert via_patch["cycles"][i] == via_full["cycles"][i]


def test_보존_데이터_없이_고친_사이클도_보이지_않는_설정을_지킨다():
    base = _load(_state())
    clean = _gen(base, preserve=False)
    out = _load(sf.patch_script(_block(clean, 'cycle "상품 검색"'), base, assets_dir=ASSETS))
    cyc = out["cycles"][1]
    assert cyc["action_order_str"] == "2-1"                      # 사용자 지정 실행 순서
    assert cyc["repeat_interval"] == 2.0                          # 반복 사이 대기
    assert cyc["window_binding"]["align_width"] == 1600           # 꺼 둔 정렬의 기억값
    out0 = _load(sf.patch_script(_block(clean, 'cycle "로그인"'), base, assets_dir=ASSETS))
    assert out0["cycles"][0]["loop_mode"] == "once" and out0["cycles"][0]["loop_count"] == 3


def test_실행_순서를_부분_수정해도_항목별_숨은_설정이_남는다():
    base = _load(_state())
    clean = _gen(base, preserve=False)
    seq = "sequence" + clean.split("\nsequence", 1)[1]
    out = _load(sf.patch_script(seq, base, assets_dir=ASSETS))
    first, random_item = out["global_sequence"][0], out["global_sequence"][4]
    assert (first["var_edit_name"], first["var_edit_operator"], first["var_edit_value"]) == ("로그인횟수", "+", 1)
    assert random_item["interval_mode"] == "random" and random_item["interval_max"] == 1.5
    assert _meaning(out["global_sequence"]) == _meaning(base["global_sequence"])


def test_스텝이_바뀐_사이클에_사용자_지정_순서가_있으면_알린다():
    base = _load(_state())
    w = []
    sf.patch_script('cycle "상품 검색" repeat 3:\n    click "새 버튼" at (1, 2)\n', base,
                    assets_dir=ASSETS, warnings=w)
    assert any("사용자 지정 실행 순서(2-1)" in x for x in w), w


# ---------------------------------------------------------------- 4. 옛 트리거의 기본 대상
def _effective_target(item):
    """엔진(_execute_trigger_target)이 실제로 쓰는 대상."""
    t = item.get("target_type", "cycle")
    return (t, item.get("target_index", 0)) if t == "cycle" else (t, None)


@pytest.mark.parametrize("preserve", [True, False])
def test_대상_칸이_없는_옛_트리거는_왕복해도_첫_사이클을_실행한다(preserve):
    state = _state()
    for item in state["global_sequence"]:
        if item["type"] == "trigger":
            item.pop("target_type", None)
            item.pop("target_index", None)
    base = _load(state)
    text = _gen(base, preserve)
    assert 'watch "오류 표시" target=cycle target_name="로그인"' in text   # 글에 사실이 보인다
    back = _load(_parse(text))
    before = [_effective_target(i) for i in base["global_sequence"] if i["type"] == "trigger"]
    after = [_effective_target(i) for i in back["global_sequence"] if i["type"] == "trigger"]
    assert after == before == [("cycle", 0), ("cycle", 0)]


def test_보존_데이터에_대상_칸이_없고_줄도_말하지_않으면_비워_둔다():
    payload = base64.b64encode(json.dumps({"type": "trigger", "after_trigger": "resume"}).encode()).decode()
    text = (f'condition "x" variable a == 1\ncycle "c":\n    click "b" at (1, 1)\n'
            f'sequence repeat 1:\n    run cycle "c"\n    watch "x" preserve={payload}\n')
    item = _parse(text)["global_sequence"][1]
    assert "target_type" not in item          # 'none'으로 채우면 감지됐을 때의 동작이 사라진다


# ---------------------------------------------------------------- 5. 쓰이지 않은 옵션은 알린다
@pytest.mark.parametrize("line", [
    '    click "버튼" at (10, 20) relativ',              # relative 오타
    '    click "버튼" at (10, 20) threshhold=0.9',
    '    find_click "확인찾기" text ["확인"] not_found=stop thresold=0.9',
    '    key "저장" s ctrl shfit',                        # shift 오타
    '    click "버튼" at (10, 20)\n    wait 1.5s jitter=1',
    '    var 횟수 += 1 every=2',
])
def test_쓰이지_않은_옵션은_경고된다(line):
    w = []
    _parse(f'cycle "c":\n{line}\n', w)
    assert any("사용되지 않은 옵션" in x for x in w), w


def test_머리줄의_쓰이지_않은_옵션도_경고된다():
    w = []
    _parse('cycle "c" repeat 3 forever:\n    click "b" at (1, 1)\n'
           'sequence repeat 2 quickly:\n    run cycle "c"\n', w)
    assert len([x for x in w if "사용되지 않은 옵션" in x]) == 2, w


@pytest.mark.parametrize("text, message", [
    ('state hide_overlay=maybe\ncycle "c":\n    click "b" at (1, 1)\n', "true 또는 false"),
    ('cycle "c":\n    notify "알림" "끝" remote=sometimes\n', "true 또는 false"),
    ('condition "s" signal "끝남" trigger_mode=sometimes\ncycle "c":\n    click "b" at (1, 1)\n', "trigger_mode"),
])
def test_잘못된_켜기끄기와_감지방식_값은_오류다(text, message):
    with pytest.raises(sf.ScriptParseError) as e:
        _parse(text)
    assert message in e.value.raw_message


def test_켜기끄기는_yes_on_1도_받는다():
    assert _parse('state hide_overlay=yes stop_on_user_input=on\ncycle "c":\n    click "b" at (1, 1)\n')["hide_overlay"] is True


def test_정렬_형식_오류와_모르는_인코딩은_알린다():
    w = []
    data = _parse('cycle "c" window="메모장" align=1,2,3:\n'
                  '    paste "붙여넣기" file "a.txt" encoding=utf-99\n', w)
    assert data["cycles"][0]["window_binding"]["enabled"] is True     # 바인딩은 살린다
    assert any("align=1,2,3" in x for x in w) and any("utf-99" in x for x in w), w


# ---------------------------------------------------------------- 6. 보이는 표시가 정본
def test_relative_표시를_모두_지우면_꺼지고_알린다():
    base = _load(_state())
    text = _gen(base).replace("at (300, 80) relative", "at (300, 80)")
    w = []
    out = _parse(text, w)
    act = next(a for a in out["actions"].values() if a["name"] == "검색창 클릭")
    assert "coord_space" not in act
    assert any("relative 표시가 없어" in x for x in w), w


def test_retry_줄을_지우면_재시도가_꺼지고_알린다():
    base = _load(_state())
    text = re.sub(r"\n    retry [^\n]*", "", _gen(base))
    w = []
    out = _parse(text, w)
    assert next(a for a in out["actions"].values() if a["name"] == "로그인 클릭")["retry_enabled"] is False
    assert any("retry가 없어" in x for x in w), w


def test_부분_수정에서도_relative를_빼면_꺼지고_알린다():
    base = _load(_state())
    w = []
    out = sf.patch_script('action click "검색창 클릭" at (300, 80)', base, assets_dir=ASSETS, warnings=w)
    assert "coord_space" not in out["actions"]["a3"]
    assert any("relative" in x for x in w), w


# ---------------------------------------------------------------- 7. 같은 이름의 다른 정의
def test_맨_위_선언만_고치면_무시된다는_것을_줄_번호와_함께_알린다():
    base = _load(_state())
    text = _gen(base)
    first = text.index('action click "아이디 입력" at (500, 300)')
    edited = text[:first] + text[first:].replace("at (500, 300)", "at (1, 2)", 1)
    w = []
    out = _parse(edited, w)
    assert out["actions"]["a1"]["coords"] == [[500, 300]]      # 지금 규칙(마지막 줄) 그대로 - 형식 유지
    msg = next(x for x in w if "다르게 적혀" in x)
    decl_line = edited[:first].count("\n") + 1
    assert f"{decl_line}행과 다르게" in msg and "좌표" in msg


def test_같은_줄을_두_번_적은_것은_경고하지_않는다():
    w = []
    _parse('cycle "a":\n    click "b" at (1, 1)\ncycle "c":\n    click "b" at (1, 1)\n', w)
    assert w == []


# ---------------------------------------------------------------- 8. 겹친 이름
def _dup_state():
    state = _state()
    state["conditions"].append(dict(state["conditions"][1]))             # 조건 이름 겹침(앱에서 흔함)
    state["cycles"][2]["name"] = "상품 검색"                               # 사이클 이름 겹침(옛 파일)
    state["actions"]["a5"]["name"] = "저장 클릭"                            # 액션 이름 겹침(외부 데이터)
    state["cycles"][2]["actions"] = [_step("a5")]
    state["global_sequence"].append(
        {"type": "trigger", "condition_index": 2, "is_background": True, "target_type": "action",
         "action_id": "a5", "after_trigger": "resume"})
    return state


def test_겹친_이름은_구분용_이름으로_적고_원래_이름과_참조를_지킨다():
    base = _load(_dup_state())
    text = _gen(base)
    assert 'cycle "상품 검색 (2)"' in text and '원래 이름: "상품 검색"' in text
    back = _load(_parse(text))
    assert [c["name"] for c in back["cycles"]] == [c["name"] for c in base["cycles"]]
    assert [c["name"] for c in back["conditions"]] == [c["name"] for c in base["conditions"]]
    assert back["actions"]["a5"]["name"] == "저장 클릭" and back["actions"]["a4"]["name"] == "저장 클릭"
    # 두 액션이 하나로 합쳐지지 않았다 - 각 자리가 원래 액션을 가리킨다
    assert back["cycles"][2]["actions"][0]["action_id"] == "a5"
    assert back["actions"]["a5"]["coords"] == [[10, 10]] and back["actions"]["a4"]["coords"] == [[900, 700]]
    assert back["global_sequence"][-1]["condition_index"] == 2 and back["global_sequence"][-1]["action_id"] == "a5"


def test_보존_데이터가_없는_글도_겹친_이름_때문에_열리지_않는_일은_없다():
    base = _load(_dup_state())
    back = _parse(_gen(base, preserve=False))
    assert len(back["cycles"]) == 3 and len(back["actions"]) == 5


def test_부분_수정에서_구분용_이름은_그_대상을_가리키고_원래_이름을_지킨다():
    base = _load(_dup_state())
    out = sf.patch_script('cycle "상품 검색 (2)":\n    click "저장 클릭 (2)" at (5, 6)\n'
                          'condition "오류 표시 (2)" variable 오류 == 2\n', base, assets_dir=ASSETS)
    assert [c["name"] for c in out["cycles"]] == ["로그인", "상품 검색", "상품 검색"]
    assert out["cycles"][2]["actions"][0]["action_id"] == "a5"
    assert out["actions"]["a5"]["coords"] == [[5, 6]] and out["actions"]["a4"]["coords"] == [[900, 700]]
    assert out["conditions"][2]["name"] == "오류 표시" and out["conditions"][2]["var_value"] == 2
    assert out["conditions"][1]["var_value"] == 1


# ---------------------------------------------------------------- 9. 손상 진단
def test_잘린_보존_데이터는_줄과_되살리는_방법을_말한다():
    text = _gen(_load(_state()))
    line_no, line = next((i + 1, l) for i, l in enumerate(text.splitlines()) if l.strip().startswith("click") and "preserve=" in l)
    broken = text.replace(line, line[:-12], 1)
    with pytest.raises(sf.ScriptParseError) as e:
        _parse(broken)
    assert e.value.line_no == line_no
    assert "손상" in e.value.raw_message and "preserve=" in e.value.raw_message and "삭제하면" in e.value.raw_message


def test_다른_종류_줄의_보존_데이터가_섞이면_알린다():
    text = _gen(_load(_state()))
    run_payload = re.search(r'run cycle "로그인" preserve=(\S+)', text).group(1)
    step_line = next(l for l in text.splitlines() if l.strip().startswith('click "아이디 입력"') and l.startswith("    "))
    swapped = text.replace(step_line, re.sub(r"preserve=\S+", "preserve=" + run_payload, step_line), 1)
    with pytest.raises(sf.ScriptParseError) as e:
        _parse(swapped)
    assert "다른 종류의 줄" in e.value.raw_message


def test_내용_그_자체인_data와_tasks가_손상되면_지울_수_없다고_말한다():
    with pytest.raises(sf.ScriptParseError) as e:
        _parse('cycle "c":\n    raw_action "복합" type=multi data=eyJjb29yZHMi\n')
    assert "삭제할 수 없습니다" in e.value.raw_message and e.value.line_no == 2


def test_보존_데이터를_통째로_지우면_보이는_값으로_읽는다():
    text = _gen(_load(_state()))
    stripped = re.sub(r" preserve=[A-Za-z0-9+/=]+", "", text)
    assert _parse(stripped)["cycles"][0]["name"] == "로그인"


# ---------------------------------------------------------------- 10. AI 매크로 경로에 경고가 실린다
def test_AI_매크로_저장소의_검사_저장_조회_수정에_해석_경고가_실린다():
    from backend.agent_workflows import AgentWorkflowStore
    saves = tempfile.mkdtemp(prefix="ornel_f1_wf_")
    store = AgentWorkflowStore(saves, ASSETS)
    script = 'cycle "c":\n    click "b" at (1, 1) relativ\nsequence repeat 1:\n    run cycle "c"\n'
    assert any("relativ" in w for w in store.validate(script)["warnings"])
    created = store.create("데모.ams", script)
    assert any("relativ" in w for w in created["warnings"])
    src = store.get_source("데모.ams")
    # F-3: 저장은 v2 정식 모양이다 - 무시된 오타 옵션은 저장할 때 알렸고(위), 파일에는 남지 않는다.
    assert src["script"].startswith("version 2") and "relativ" not in src["script"]
    preview = store.preview_patch("데모.ams", 'action click "b" at (2, 2) speed=fast',
                                  expected_fingerprint=src["fingerprint"])
    assert preview["valid"] and any("speed=fast" in w for w in preview["warnings"])
    patched = store.patch("데모.ams", 'action click "b" at (2, 2) speed=fast',
                          expected_fingerprint=src["fingerprint"])
    assert any("speed=fast" in w for w in patched["warnings"])
