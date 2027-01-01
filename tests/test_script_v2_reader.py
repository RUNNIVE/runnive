# SPDX-FileCopyrightText: 2026 ORNel
# SPDX-License-Identifier: GPL-3.0-only
"""Script v2 읽기 지원 - Step F-2.

F-3부터 쓰기는 v2다(읽기는 v1+v2). 여기서 고정하는 것:
- 같은 자동화를 v1과 v2로 적으면 실행 의미가 같다(실행에 쓰이는 값만 뽑아 비교).
- `meta`를 지워도 실행이 같다. `keep`은 해석하지 않고 그대로 보존된다(v1·v2 저장을 거쳐도).
- 앱보다 높은 version은 적용하지 않는다. v2 문법은 `version 2` 문서에서만 켜진다.
- 겹친 이름은 `"이름"@N`으로 가리키고, 원래 이름은 그대로다.
- v1 해석은 F-1과 같다(그 비교는 tests/test_script_f1_correctness.py와 별도 실험으로 확인).
"""
import copy
import json
import os
import re
import tempfile

import pytest

import script_format as sf
from tests.test_script_f1_correctness import ASSETS, _gen, _load, _state

_UNIT = {"ms": 0.001, "s": 1.0, "초": 1.0, "m": 60.0, "분": 60.0, "min": 60.0, "h": 3600.0, "시간": 3600.0}
_ACTION_TIMING = {"interval", "interval_unit", "interval_mode", "interval_min", "interval_max",
                  "interval_min_unit", "interval_max_unit", "loop_mode", "loop_count", "loop_duration",
                  "loop_duration_unit", "loops"}


def _secs(value, unit):
    return round(float(value or 0) * _UNIT.get(unit or "s", 1.0), 6)


def _wait(o, default):
    mode = o.get("interval_mode", "fixed")
    if mode == "random":
        return ("random", _secs(o.get("interval_min"), o.get("interval_min_unit")),
                _secs(o.get("interval_max"), o.get("interval_max_unit")))
    if mode == "sequence":
        return ("sequence", o.get("sequence_type"), o.get("seq_start"), o.get("seq_step"), o.get("seq_custom"))
    if mode == "expr":
        return ("expr", o.get("interval_expression"), _secs(o.get("interval"), o.get("interval_unit")))
    return ("fixed", _secs(o.get("interval", default), o.get("interval_unit")))


def _loop(o):
    mode = o.get("loop_mode", "once")
    if mode == "count" and int(o.get("loop_count", 1)) != 1:
        return ("count", int(o["loop_count"]))
    if mode == "duration":
        return ("duration", _secs(o.get("loop_duration", 60), o.get("loop_duration_unit")))
    if mode == "for_each":
        return ("for_each", o.get("for_each_var"), o.get("for_each_item_var"), o.get("for_each_index_var"))
    return ("once",)


def _runtime(state):
    """실행에 쓰이는 값만 뽑은 모습 - id·화면 기억값·죽은 칸·표기 차이(단위, 1회=count 1)는 빠진다."""
    actions = state["actions"]
    names = {aid: a.get("name") for aid, a in actions.items()}
    cycles = state["cycles"]
    conds = state["conditions"]
    targets = {it.get("action_id") for it in state["global_sequence"] if it.get("target_type") == "action"}

    def action_view(aid):
        a = actions[aid]
        keep = {k: v for k, v in a.items() if k not in ("id", "name") and v not in (None, False)}
        if aid not in targets:
            keep = {k: v for k, v in keep.items() if k not in _ACTION_TIMING}
        if not a.get("retry_enabled"):
            keep = {k: v for k, v in keep.items() if not k.startswith("retry_")}
        return json.dumps(keep, sort_keys=True, ensure_ascii=False)

    def step_view(s):
        t = s.get("type")
        if t == "trigger":
            keep = {k: v for k, v in s.items() if k not in ("type", "cond_index", "name", "timeout", "timeout_unit")
                    and v not in (None, False)}
            return ("when", conds[s["cond_index"]].get("name"), _secs(s.get("timeout", 0), s.get("timeout_unit")),
                    json.dumps(keep, sort_keys=True, ensure_ascii=False), s.get("enabled", True))
        if t in ("trigger_end", "record_group_start", "record_group_end"):
            return (t,)
        if t == "variable_edit":
            return ("var", s.get("var_edit_name"), s.get("var_edit_operator"), s.get("var_edit_value"),
                    s.get("var_edit_expression"), s.get("enabled", True))
        return ("act", names.get(s.get("action_id")), action_view(s["action_id"]), _wait(s, 1.0), _loop(s),
                s.get("enabled", True))

    def cycle_view(c):
        wb = c.get("window_binding") or {}
        window = None
        if wb.get("enabled"):
            window = (wb.get("title_pattern"), wb.get("process_name"), bool(wb.get("align_enabled")),
                      tuple(wb.get(k) for k in ("align_x", "align_y", "align_width", "align_height"))
                      if wb.get("align_enabled") else None)
        pause = _wait({k.replace("repeat_", "").replace("interval_mode", "interval_mode"): v
                       for k, v in {"interval_mode": c.get("repeat_interval_mode", "fixed"),
                                    "interval": c.get("repeat_interval", 0.0),
                                    "interval_unit": c.get("repeat_interval_unit", "s"),
                                    "interval_min": c.get("repeat_interval_min"),
                                    "interval_max": c.get("repeat_interval_max")}.items()}, 0.0)
        return (c.get("name"), _loop(c), window, c.get("action_order_str") or None, pause,
                tuple(step_view(s) for s in c.get("actions", []) if isinstance(s, dict)))

    def item_view(it):
        if it.get("type") == "cycle":
            var = (it.get("var_edit_name"), it.get("var_edit_operator"), it.get("var_edit_value"),
                   it.get("var_edit_expression")) if it.get("var_edit_name") else None
            return ("run", cycles[it["cycle_index"]].get("name"), _loop(it), _wait(it, 0.0), var)
        t = it.get("target_type", "cycle")
        target = (t, cycles[it.get("target_index", 0)].get("name") if t == "cycle"
                  else names.get(it.get("action_id")) if t == "action" else None)
        keep = {k: v for k, v in it.items() if k not in (
            "type", "condition_index", "target_type", "target_index", "action_id", "timeout", "timeout_unit", "name")
            and v not in (None, False)}
        return ("trigger", conds[it["condition_index"]].get("name"), target,
                _secs(it.get("timeout", 0), it.get("timeout_unit")),
                json.dumps(keep, sort_keys=True, ensure_ascii=False))

    def cond_view(c):
        return json.dumps({k: v for k, v in c.items() if v not in (None, False)
                           and not (k == "trigger_mode" and v == "always")
                           and not (k == "match_mode" and v == "any")}, sort_keys=True, ensure_ascii=False)

    loop = state.get("global_loop_mode")
    return {
        "settings": tuple(bool(state.get(k)) for k in ("hide_overlay", "use_antiban", "stop_on_user_input",
                                                       "skip_run_options_prompt")),
        "loop": (loop, state.get("global_loop_count") if loop == "count" else None,
                 _secs(state.get("global_loop_duration"), state.get("global_loop_duration_unit"))
                 if loop == "duration" else None),
        "variables": (state.get("variables"), state.get("variable_initial")),
        "actions": sorted((names[a], action_view(a)) for a in actions),
        "cycles": [cycle_view(c) for c in cycles],
        "conditions": [cond_view(c) for c in conds],
        "sequence": [item_view(it) for it in state["global_sequence"]],
    }


def _v2(text, warnings=None):
    if warnings is None:
        return sf.parse_script(text, assets_dir=ASSETS)
    return sf.parse_script(text, assets_dir=ASSETS, warnings=warnings)


V2_SAME_AS_STATE = '''version 2
settings hide_overlay=on stop_on_user_input=on
variable "로그인횟수" value=0 initial=0
variable "로그인됨" value=0
variable "오류" value=0

action click "녹화만 해 둔 액션" at (10, 10)

cycle "로그인":
    click "아이디 입력" at (500, 300)
    wait until "로그인 완료" timeout=15s on_timeout=stop
    click "로그인 클릭" at (640, 450)
    retry cond="로그인 완료" timeout=3s max=3
    wait random min=0.5s max=1.5s

cycle "상품 검색" repeat 3 order="2-1" pause=2s window="쇼핑몰" process="chrome.exe":
    click "검색창 클릭" at (300, 80) relative
    click "저장 클릭" at (900, 700)
    wait 2.5ms

cycle "오류 처리":
    click "저장 클릭" at (900, 700)

condition "로그인 완료" variable 로그인됨 == 1 trigger_mode=appear
condition "오류 표시" variable 오류 == 1

sequence repeat 3:
    run cycle "로그인" var 로그인횟수 += 1
    wait until "로그인 완료" timeout=15s on_timeout=stop
    watch "오류 표시" target=cycle target_name="오류 처리" trigger_mode=appear
    run cycle "상품 검색" repeat 3 wait 1s
    run cycle "상품 검색" repeat duration 5m wait random min=0.5s max=1.5s

meta cycle "로그인" {"loop_count": 3}
meta cycle "상품 검색" {"window_binding": {"align_x": 100, "align_y": 50, "align_width": 1600, "align_height": 900}}
'''


# ---------------------------------------------------------------- 1. v1과 v2는 같은 실행
def test_같은_자동화를_v1과_v2로_적으면_실행_의미가_같다():
    v1 = _load(sf.parse_script(_gen(_load(_state())), assets_dir=ASSETS))
    v2 = _load(_v2(V2_SAME_AS_STATE))
    assert _runtime(v2) == _runtime(v1)
    # 화면 기억값도 meta로 같이 왔다
    assert v2["cycles"][0]["loop_count"] == 3
    assert v2["cycles"][1]["window_binding"]["align_width"] == 1600


def test_v2_본문만으로_실행이_정해진다_보존_데이터가_없다():
    assert "preserve=" not in V2_SAME_AS_STATE and "data=" not in V2_SAME_AS_STATE


# ---------------------------------------------------------------- 2. meta는 실행과 무관
def test_meta를_지워도_실행이_같고_달라지는_것은_meta_칸뿐이다():
    without = "\n".join(l for l in V2_SAME_AS_STATE.splitlines() if not l.startswith("meta "))
    a, b = _load(_v2(V2_SAME_AS_STATE)), _load(_v2(without))
    assert _runtime(a) == _runtime(b)
    assert a["cycles"][0]["loop_count"] == 3 and b["cycles"][0]["loop_count"] == 1


@pytest.mark.parametrize("line, message", [
    ('meta cycle "상품 검색" {"loop_count": 5}', "실행에 사용되는 값"),            # repeat 3이라 횟수는 실행값
    ('meta cycle "로그인" {"action_order_str": "1"}', "본문 문법으로"),
    ('meta cycle "로그인" {"zz_new_field": 1}', "keep에"),
    ('meta sequence 1 {"var_edit_value": 9}', "실행에 사용되는 값"),           # 변수 조작이 있는 항목
    ('meta cycle "로그인" {"window_binding": {"enabled": true, "title_pattern": "x"}}', "window="),
])
def test_meta는_실행에_쓰이는_칸을_받지_않는다(line, message):
    with pytest.raises(sf.ScriptParseError) as e:
        _v2(V2_SAME_AS_STATE + line + "\n")
    assert message in e.value.raw_message


def test_액션_자체_대기는_트리거가_직접_실행하는_액션이면_meta로_못_둔다():
    doc = ('version 2\naction key "닫기" esc\ncondition "팝업" variable p == 1\ncycle "c":\n    key "닫기" esc\n'
           'sequence repeat 1:\n    run cycle "c"\n    watch "팝업" target=action target_name="닫기"\n')
    with pytest.raises(sf.ScriptParseError):
        _v2(doc + 'meta action "닫기" {"loop_count": 5}\n')
    # 대신 본문(맨 위 action의 repeat=와 wait)으로 적는다
    data = _v2(doc.replace('action key "닫기" esc\n', 'action key "닫기" esc repeat=2\n    wait 0.5s\n'))
    act = next(a for a in data["actions"].values() if a["name"] == "닫기")
    assert (act["loop_mode"], act["loop_count"], act["interval"]) == ("count", 2, 0.5)


# ---------------------------------------------------------------- 3. keep은 그대로 보존
KEEP_DOC = V2_SAME_AS_STATE + '''keep cycle "로그인" {"zz_future_cycle": {"a": [1, 2]}}
keep action "아이디 입력" {"zz_future_action": true}
keep condition "오류 표시" {"zz_future_cond": "x"}
keep sequence 2 {"zz_future_item": 3}
keep cycle "로그인" step 1 {"zz_future_step": "s"}
'''


def test_keep은_해석하지_않고_그대로_붙고_v1_저장을_거쳐도_남는다():
    data = _load(_v2(KEEP_DOC))
    assert data["cycles"][0]["zz_future_cycle"] == {"a": [1, 2]}
    aid = next(a for a, v in data["actions"].items() if v["name"] == "아이디 입력")
    assert data["actions"][aid]["zz_future_action"] is True
    assert data["conditions"][1]["zz_future_cond"] == "x"
    assert data["global_sequence"][1]["zz_future_item"] == 3
    assert data["cycles"][0]["actions"][0]["zz_future_step"] == "s"
    # 앱이 다시 저장해도(아직 v1 출력) 잃지 않는다
    again = _load(sf.parse_script(_gen(data), assets_dir=ASSETS))
    assert again == data

    # keep 칸을 빼면 keep이 없는 문서와 같다(keep은 아는 칸을 하나도 바꾸지 않았다)
    def strip(obj):
        if isinstance(obj, dict):
            return {k: strip(v) for k, v in obj.items() if not str(k).startswith("zz_future")}
        if isinstance(obj, list):
            return [strip(x) for x in obj]
        return obj
    assert _runtime(strip(data)) == _runtime(_load(_v2(V2_SAME_AS_STATE)))


@pytest.mark.parametrize("line, message", [
    ('keep cycle "로그인" {"loop_mode": "count"}', "아는 칸"),
    ('keep macro {"zz": 1}', "keep macro"),
])
def test_keep에는_이_버전이_아는_칸을_못_넣는다(line, message):
    with pytest.raises(sf.ScriptParseError) as e:
        _v2(V2_SAME_AS_STATE + line + "\n")
    assert message in e.value.raw_message


# ---------------------------------------------------------------- 4. 버전
def test_앱보다_높은_version은_적용하지_않는다():
    with pytest.raises(sf.ScriptParseError) as e:
        _v2('version 3\ncycle "c":\n    click "b" at (1, 1)\n')
    assert "형식 3" in e.value.raw_message and "적용하지 않습니다" in e.value.raw_message
    with pytest.raises(sf.ScriptParseError):
        sf.patch_script('version 9\naction click "b" at (1, 1)\n', _load(_state()), assets_dir=ASSETS)


@pytest.mark.parametrize("line", [
    'settings hide_overlay=on',
    'meta macro {"current_cycle_idx": 1}',
    'cycle "d":\n    click "b" at (1, 1)\n    wait until "x"',
])
def test_v2_문법은_version_2_없이는_켜지지_않는다(line):
    with pytest.raises(sf.ScriptParseError) as e:
        sf.parse_script('condition "x" variable a == 1\ncycle "c":\n    click "b" at (1, 1)\n' + line + "\n",
                        assets_dir=ASSETS)
    assert "version 2" in e.value.raw_message


def test_version_2_없는_문서의_v2_옵션은_v1처럼_경고만_하고_무시된다():
    w = []
    data = sf.parse_script('cycle "c" repeat 2 order="1" step_wait=0s:\n    click "b" at (1, 1)\n',
                           assets_dir=ASSETS, warnings=w)
    assert "action_order_str" not in data["cycles"][0]
    assert data["cycles"][0]["actions"][0]["interval"] == 1.0
    assert any("사용되지 않은 옵션" in x for x in w)


def test_version_1을_적어도_v1과_같다():
    text = _gen(_load(_state()))
    assert sf.parse_script("version 1\n" + text, assets_dir=ASSETS) == sf.parse_script(text, assets_dir=ASSETS)


# ---------------------------------------------------------------- 5. v2의 개별 문법
def test_step_wait는_대기_줄이_없는_스텝의_기본_대기다():
    data = _v2('version 2\ncycle "c" step_wait=250ms:\n    click "a" at (1, 1)\n    click "b" at (2, 2)\n'
               '    wait 2s\n')
    steps = data["cycles"][0]["actions"]
    # F-3부터 v2는 적힌 단위를 그대로 받는다(250ms는 250과 ms) - 실행 시간은 같다.
    assert [(s["interval"], s["interval_unit"]) for s in steps] == [(250.0, "ms"), (2.0, "s")]
    assert (_secs(steps[0]["interval"], steps[0]["interval_unit"]), steps[1]["interval"]) == (0.25, 2.0)


def test_wait_until은_한_줄이고_몸체를_받지_않는다():
    with pytest.raises(sf.ScriptParseError) as e:
        _v2('version 2\ncondition "x" variable a == 1\ncycle "c":\n    wait until "x":\n        click "b" at (1, 1)\n')
    assert "한 줄" in e.value.raw_message or "들여쓰지" in e.value.raw_message
    data = _v2('version 2\ncondition "x" variable a == 1\ncycle "c":\n    when "x" timeout=5s\n'
               '    click "b" at (1, 1)\n')
    assert [s.get("type") for s in data["cycles"][0]["actions"]][:2] == ["trigger", "trigger_end"]


def test_v2에서는_모르는_옵션이_오류다():
    with pytest.raises(sf.ScriptParseError) as e:
        _v2('version 2\ncycle "c":\n    click "b" at (1, 1) relativ\n')
    assert "모르는 옵션" in e.value.raw_message


def test_v2_시간_단위와_v1은_그대로():
    data = _v2('version 2\ncycle "c" repeat duration 2m:\n    click "b" at (1, 1)\n    wait 1h\n')
    cyc, step = data["cycles"][0], data["cycles"][0]["actions"][0]
    # 단위는 적힌 그대로 남고(앱 화면에도 2분·1시간으로 보인다), 실행 시간은 같다.
    assert (cyc["loop_duration"], cyc["loop_duration_unit"]) == (2.0, "m")
    assert (step["interval"], step["interval_unit"]) == (1.0, "h")
    assert _secs(cyc["loop_duration"], cyc["loop_duration_unit"]) == 120.0
    assert _secs(step["interval"], step["interval_unit"]) == 3600.0
    with pytest.raises(sf.ScriptParseError):
        sf.parse_script('cycle "c" repeat duration 2m:\n    click "b" at (1, 1)\n', assets_dir=ASSETS)


def test_ai_판단_조건의_checkpoint():
    data = _v2('version 2\ncondition "확인" agent "맞나요?" checkpoint="주문확인-2"\ncycle "c":\n'
               '    click "b" at (1, 1)\n')
    assert data["conditions"][0]["agent_checkpoint_id"] == "주문확인-2"


# ---------------------------------------------------------------- 6. 겹친 이름 @N
DUP_DOC = '''version 2
condition "오류"@1 variable a == 1
condition "오류"@2 variable b == 1
cycle "작업"@1:
    click "버튼"@1 at (1, 1)
    wait until "오류"@2 timeout=1s
cycle "작업"@2:
    click "버튼"@2 at (2, 2)
sequence repeat 1:
    run cycle "작업"@2
    run cycle "작업"@1
    watch "오류"@1 target=cycle target_name="작업"@2
'''


def test_겹친_이름은_N으로_가리키고_원래_이름은_그대로다():
    data = _load(_v2(DUP_DOC))
    assert [c["name"] for c in data["cycles"]] == ["작업", "작업"]
    assert [c["name"] for c in data["conditions"]] == ["오류", "오류"]
    assert sorted(a["name"] for a in data["actions"].values()) == ["버튼", "버튼"]
    assert data["cycles"][0]["actions"][1]["cond_index"] == 1
    assert [it.get("cycle_index") for it in data["global_sequence"][:2]] == [1, 0]
    assert data["global_sequence"][2]["condition_index"] == 0 and data["global_sequence"][2]["target_index"] == 1
    c0 = data["actions"][data["cycles"][0]["actions"][0]["action_id"]]
    c1 = data["actions"][data["cycles"][1]["actions"][0]["action_id"]]
    assert c0["coords"] == [[1, 1]] and c1["coords"] == [[2, 2]]


def test_겹친_이름을_번호_없이_가리키면_후보를_알려_준다():
    with pytest.raises(sf.ScriptParseError) as e:
        _v2(DUP_DOC.replace('run cycle "작업"@2', 'run cycle "작업"'))
    assert '"작업"@1' in e.value.raw_message and '"작업"@2' in e.value.raw_message


def test_v2_부분_수정도_N으로_기존의_겹친_이름을_가리킨다():
    base = _load(_v2(DUP_DOC))
    out = sf.patch_script('version 2\ncycle "작업"@2:\n    click "버튼"@2 at (9, 9)\n', base, assets_dir=ASSETS)
    assert [c["name"] for c in out["cycles"]] == ["작업", "작업"]
    assert out["actions"][out["cycles"][1]["actions"][0]["action_id"]]["coords"] == [[9, 9]]
    assert out["actions"][out["cycles"][0]["actions"][0]["action_id"]]["coords"] == [[1, 1]]


# ---------------------------------------------------------------- 7. v2 부분 수정: 본문이 전부를 말한다
def test_v2_조각은_적지_않은_실행_설정을_없음으로_본다():
    base = _load(_state())
    out = sf.patch_script('version 2\nsequence repeat 3:\n    run cycle "로그인"\n    run cycle "상품 검색" repeat 3\n',
                          base, assets_dir=ASSETS)
    assert "var_edit_name" not in out["global_sequence"][0]
    assert out["global_sequence"][1]["interval"] == 0.0
    out2 = sf.patch_script('version 2\ncycle "상품 검색" repeat 3:\n    click "검색창 클릭" at (300, 80) relative\n',
                           base, assets_dir=ASSETS)
    assert "action_order_str" not in out2["cycles"][1] and "repeat_interval" not in out2["cycles"][1]
    assert out2["cycles"][1]["window_binding"]["enabled"] is True      # 창 바인딩만은 부분 수정에서 유지


def test_v1_조각은_F1처럼_보이지_않는_설정을_지킨다():
    base = _load(_state())
    out = sf.patch_script('sequence repeat 3:\n    run cycle "로그인"\n', base, assets_dir=ASSETS)
    assert out["global_sequence"][0]["var_edit_name"] == "로그인횟수"


# ---------------------------------------------------------------- 8. 내보내기는 v2 (F-3)
def test_v2로_읽은_상태를_다시_쓰면_v2_정식_모양이다():
    data = _load(_v2(V2_SAME_AS_STATE))
    text = sf.generate_script(data, assets_dir=ASSETS)
    assert text.startswith("version 2") and "wait until" in text
    assert "preserve=" not in text and "state " not in text and "data=" not in text
    assert _runtime(_load(_v2(text))) == _runtime(data)
    # 옛 v1 생성기는 시험·비교용으로만 남아 있다
    assert not _gen(data).startswith("version")


# ---------------------------------------------------------------- 9. AI 매크로 저장소
def test_AI가_최소_v2_스크립트로_검사_생성_조회할_수_있다():
    from backend.agent_workflows import AgentWorkflowStore
    store = AgentWorkflowStore(tempfile.mkdtemp(prefix="ornel_v2_wf_"), ASSETS)
    minimal = ('version 2\ncycle "로그인" step_wait=0.5s:\n    key "엔터" enter\n'
               'sequence repeat 1:\n    run cycle "로그인"\n')
    assert store.validate(minimal)["valid"] is True
    created = store.create("v2데모.ams", minimal)
    assert created["status"] == "created"
    src = store.get_source("v2데모.ams")
    assert sf.document_version(src["script"]) == 2          # F-3: 저장도 v2
    assert src["script"] == minimal.replace("version 2\n", "version 2\n\n").replace(
        '"엔터" enter\nsequence', '"엔터" enter\n\nsequence')    # 이미 정식 모양(빈 줄만 다르다)
    data = store.get_data("v2데모.ams")["data"]
    assert data["cycles"][0]["actions"][0]["interval"] == 0.5
    with pytest.raises(Exception):
        store.validate("version 3\n" + minimal.split("\n", 1)[1])


# ---------------------------------------------------------------- 10. 아는 칸 목록이 엔진을 따라간다
def test_엔진이_읽는_칸은_모두_아는_칸_목록에_있다():
    from script_known_fields import KNOWN_FIELDS
    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    source = open(os.path.join(root, "macro_core.py"), encoding="utf-8").read()
    read = set(re.findall(r'(?:step|cycle|cyc|cond|item|gc|action|act|cfg|trigger_act|wb)\.get\(\s*"([a-z_][a-z0-9_]*)"',
                          source))
    missing = sorted(read - KNOWN_FIELDS)
    assert not missing, f"엔진이 새로 읽는 칸이 아는 항목 목록에 없습니다(script_known_fields.py에 추가): {missing}"


# ---------------------------------------------------------------- 11. 읽기는 v1+v2, 쓰기는 v2 (F-3)
def _no_ids(state):
    """액션 id만 다른 같은 상태인지 보려고 id를 이름표로 바꾼다(v2는 내부 id를 적지 않는다)."""
    text = json.dumps(state, ensure_ascii=False, sort_keys=True)
    for aid, action in state["actions"].items():
        text = text.replace(json.dumps(aid, ensure_ascii=False), json.dumps("#" + action["name"], ensure_ascii=False))
    return json.loads(text)


def test_저장용_글은_v2이고_keep_meta와_실행_의미가_그대로다():
    text = sf.canonical_for_storage(KEEP_DOC, assets_dir=ASSETS)
    assert sf.document_version(text) == 2 and "preserve=" not in text
    assert _no_ids(_load(sf.parse_script(text, assets_dir=ASSETS))) == _no_ids(_load(_v2(KEEP_DOC)))
    # 이미 정식 모양인 v2 글은 한 글자도 바꾸지 않는다
    assert sf.canonical_for_storage(text, assets_dir=ASSETS) == text
    # v1 글은 다시 저장할 때 v2가 된다 - 사람이 쓴 주석은 같은 문장 옆에 남는다
    v1_own = "# 내 메모\n" + _gen(_load(_state()))
    converted = sf.canonical_for_storage(v1_own, assets_dir=ASSETS)
    assert sf.document_version(converted) == 2 and converted.startswith("# 내 메모\nversion 2")
    assert _runtime(_load(_v2(converted))) == _runtime(_load(sf.parse_script(v1_own, assets_dir=ASSETS)))


def test_AI_매크로_저장소는_무엇을_받아도_v2로_쓴다():
    from backend.agent_workflows import AgentWorkflowStore
    saves = tempfile.mkdtemp(prefix="ornel_v2_store_")
    store = AgentWorkflowStore(saves, ASSETS)
    store.create("둘.ams", KEEP_DOC)
    on_disk = open(os.path.join(saves, "둘.ams"), encoding="utf-8").read()
    assert sf.document_version(on_disk) == 2 and "preserve=" not in on_disk
    assert _no_ids(_load(sf.parse_script(on_disk, assets_dir=ASSETS))) == _no_ids(_load(_v2(KEEP_DOC)))
    src = store.get_source("둘.ams")
    assert src["script"] == on_disk                                    # 저장된 v2 그대로
    patched = store.patch("둘.ams", 'version 2\ncycle "오류 처리":\n    click "저장 클릭" at (901, 700)\n',
                          expected_fingerprint=src["fingerprint"])
    after = open(os.path.join(saves, "둘.ams"), encoding="utf-8").read()
    assert patched["status"] == "patched" and sf.document_version(after) == 2
    data = _load(sf.parse_script(after, assets_dir=ASSETS))
    assert data["cycles"][0]["zz_future_cycle"] == {"a": [1, 2]}     # keep이 부분 수정 뒤에도 남는다
    # v1 원문도 v2로 쓰고, 주석은 같은 문장 옆에 남긴다
    v1 = 'cycle "c":\n    # 내 메모\n    click "b" at (1, 1)\nsequence repeat 1:\n    run cycle "c"\n'
    store.create("하나.ams", v1)
    one = open(os.path.join(saves, "하나.ams"), encoding="utf-8").read()
    assert sf.document_version(one) == 2
    assert '    # 내 메모\n    click "b" at (1, 1)' in one


def _isolated_server(monkeypatch):
    from tests.test_condition_library_delete import _server
    srv = _server()
    folder = tempfile.mkdtemp(prefix="ornel_v2_saves_")
    monkeypatch.setattr(srv, "SAVES_DIR", folder)
    monkeypatch.setattr(srv, "SCRIPT_ASSETS_DIR", ASSETS)
    monkeypatch.setattr(srv, "snapshot_version", lambda *a, **k: None)
    return srv, folder


def test_앱_편집기에서_v2를_적용한_뒤_파일로_저장하면_v2다(monkeypatch):
    srv, folder = _isolated_server(monkeypatch)
    exp = srv.export_script()
    result = srv.import_script(srv.ScriptImportRequest(script=V2_SAME_AS_STATE, expected_fingerprint=exp["fingerprint"]))
    assert result["status"] == "imported"
    assert srv.export_script()["script"] == V2_SAME_AS_STATE          # 화면에는 방금 적은 원문 그대로
    assert srv.export_script_to_file(srv.ScriptExportToFileRequest(filename="저장본"))["status"] in ("saved", "ok")
    on_disk = open(os.path.join(folder, "저장본.ams"), encoding="utf-8").read()
    assert sf.document_version(on_disk) == 2 and "preserve=" not in on_disk
    assert _runtime(_load(sf.parse_script(on_disk, assets_dir=ASSETS))) == _runtime(_load(_v2(V2_SAME_AS_STATE)))
    # .ams로 연 매크로의 '저장'도 같은 길이다 - 같은 상태를 다시 저장하면 한 글자도 바뀌지 않는다
    srv.save_macro(srv.SaveRequest(filename="저장본.ams"))
    assert open(os.path.join(folder, "저장본.ams"), encoding="utf-8").read() == on_disk


def test_앱_편집기의_v1_원문을_저장하면_v2가_되고_주석은_남는다(monkeypatch):
    srv, folder = _isolated_server(monkeypatch)
    v1 = "# 내가 사용한 메모\n" + _gen(srv._engine_state_for_script())
    exp = srv.export_script()
    srv.import_script(srv.ScriptImportRequest(script=v1, expected_fingerprint=exp["fingerprint"]))
    assert srv.export_script()["script"] == v1                         # 열기만 해서는 바뀌지 않는다
    srv.export_script_to_file(srv.ScriptExportToFileRequest(filename="원문"))
    on_disk = open(os.path.join(folder, "원문.ams"), encoding="utf-8").read()
    assert on_disk.startswith("# 내가 사용한 메모\nversion 2") and "preserve=" not in on_disk


def test_되돌리기도_v2로_쓴다(monkeypatch):
    srv, folder = _isolated_server(monkeypatch)
    path = os.path.join(folder, "되돌림.ams")
    open(path, "w", encoding="utf-8").write(V2_SAME_AS_STATE)
    monkeypatch.setattr(srv.workflow_versions, "entry", lambda name, vid: {"id": vid})
    monkeypatch.setattr(srv.workflow_versions, "read", lambda name, vid: _gen(_load(_state())))   # 옛 v1 판
    srv.restore_macro_version(srv.VersionRestoreRequest(filename="되돌림.ams", version_id="v1"))
    restored = open(path, encoding="utf-8").read()
    assert sf.document_version(restored) == 2 and "preserve=" not in restored
    import script_v2_writer as w
    assert w.runtime_difference(w.runtime_view(_load(_v2(restored))), w.runtime_view(_load(_state()))) is None
