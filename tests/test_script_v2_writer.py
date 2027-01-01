# SPDX-FileCopyrightText: 2026 ORNel
# SPDX-License-Identifier: GPL-3.0-only
"""Script v2 쓰기 - Step F-3.

새로 쓰거나 다시 저장하는 .ams는 v2 정식 모양이다. 여기서 고정하는 것:
- 상태 -> v2 -> 상태, v1 -> v2 -> 다시 읽기에서 실행 의미가 같다(runtime_view, 엔진 리허설로도 확인).
- meta를 지워도 실행이 같고, keep은 모르는 칸을 그대로 남긴다. 아는 칸은 keep에 가지 않는다.
- Base64·내부 id가 없다. 같은 상태는 같은 글이고, 값 하나를 바꾸면 그 줄만 바뀐다. 주석은 남는다.
- 대기·반복·트리거의 실행 값이 본문에 보인다(step_wait, 덮어쓰는 wait, 무작위·수열·수식, 단위, pause,
  액션 자체의 반복·대기, 실행 순서 항목의 대기·변수, wait until, timeout, 이어지는 지시, 옛 기본 대상,
  watch, AI 체크포인트).
- 저장 경로(AI 저장소·앱 파일 저장·되돌리기)는 v2를 쓰고, 열기만 한 v1 파일은 그대로 둔다.
"""
import copy
import json
import os
import random
import re
import tempfile

import pytest

import script_format as sf
import script_v2_writer as w
from macro_core import MacroEngine
from tests.test_script_f1_correctness import ASSETS, _load, _state

pytestmark = pytest.mark.filterwarnings("ignore::DeprecationWarning")


def _v2(text, warnings=None):
    return sf.parse_script(text, assets_dir=ASSETS, warnings=warnings)


def _write(state):
    return sf.generate_script(copy.deepcopy(state), assets_dir=ASSETS)


def _same_runtime(a, b):
    hit = w.runtime_difference(w.runtime_view(a), w.runtime_view(b))
    assert hit is None, hit


def _step(aid, **kw):
    step = {"action_id": aid, "interval": 1.0, "interval_unit": "s", "interval_mode": "fixed",
            "loop_mode": "count", "loop_count": 1}
    step.update(kw)
    return step


def _rich_state():
    """타이밍·트리거 기능을 모두 쓰는 상태(앱 데이터 모양)."""
    act = lambda name, **kw: dict({"name": name, "type": "single", "coords": [[10, 20]], "interval": 1.0,
                                   "interval_unit": "초", "loop_mode": "once", "loop_count": 1,
                                   "loop_duration": 1.0, "loop_duration_unit": "초"}, **kw)
    actions = {
        "u-click": act("클릭"),
        "u-key": dict(act("엔터"), type="key_down", key="enter", modifiers=[], coords=[[0, 0]]),
        "u-pot": act("물약", interval=300, interval_unit="ms", loop_mode="count", loop_count=2),
        "u-task": dict(act("작업액션"), loop_mode="duration", loop_duration=3, loop_duration_unit="s",
                       interval_mode="random", interval_min=0.2, interval_max=0.4,
                       interval_min_unit="s", interval_max_unit="s"),
        "u-pool": act("녹화만"),
        "u-memo": dict(act("메모클릭"), memo="왜 여기 있는지"),
    }
    trig = lambda ci, **kw: dict({"type": "trigger", "cond_index": ci, "timeout": 0, "timeout_unit": "s",
                                  "after_trigger": "resume", "not_detected_action": "skip"}, **kw)
    end = {"type": "trigger_end"}
    cycles = [
        {"name": "사냥", "loop_mode": "count", "loop_count": 4, "loop_duration": 1.0, "loop_duration_unit": "초",
         "repeat_interval_mode": "random", "repeat_interval_min": 500, "repeat_interval_min_unit": "ms",
         "repeat_interval_max": 2, "repeat_interval_max_unit": "s",
         "actions": [
             _step("u-click", interval=250, interval_unit="ms"),
             _step("u-key", interval=250, interval_unit="ms", loop_mode="duration", loop_duration=2,
                   loop_duration_unit="m"),
             _step("u-click", interval_mode="random", interval_min=1, interval_max=3,
                   interval_min_unit="s", interval_max_unit="s"),
             _step("u-key", interval_mode="sequence", sequence_type="arithmetic", seq_start=100,
                   seq_step=50, interval_unit="ms"),
             _step("u-memo", interval_mode="expr", interval_expression="${n} * 2", interval_expr_unit="m",
                   interval=1.5, interval_unit="s", loop_mode="count", loop_count=3),
             {"type": "variable_edit", "var_edit_name": "n", "var_edit_operator": "+", "var_edit_value": 1},
             {"type": "variable_edit", "var_edit_name": "상태", "var_edit_operator": "settext",
              "var_edit_text": "진행 ${n}"},
             trig(0, timeout=15, timeout_unit="s", not_detected_action="stop"), end,
             trig(1, timeout=2, timeout_unit="m", after_trigger="sequence",
                  sequence_tasks=[{"target_type": "cycle", "target_id": 1, "loop_mode": "count", "loop_val": 2},
                                  {"target_type": "action", "target_id": "u-task", "loop_mode": "duration",
                                   "loop_val": 1.5, "loop_val_unit": "m"}],
                  after_sequence="restart"),
             _step("u-click", interval=250, interval_unit="ms"),
             end,
             _step("u-click", interval=250, interval_unit="ms", enabled=False),
         ]},
        {"name": "회복", "loop_mode": "duration", "loop_duration": 1, "loop_duration_unit": "h",
         "action_order_str": "2-1",
         "actions": [_step("u-click", interval=2, interval_unit="s"), _step("u-key", interval=2, interval_unit="s")]},
    ]
    conditions = [
        {"cond_type": "variable", "name": "준비", "var_name": "n", "var_operator": ">=", "var_value": 1,
         "trigger_mode": "appear", "poll_interval": 250, "poll_interval_unit": "ms"},
        {"cond_type": "variable", "name": "보스", "var_name": "boss", "var_operator": "==", "var_value": 1},
        {"cond_type": "agent", "name": "확인", "agent_prompt": "맞나요?", "agent_choices": ["예", "아니오"],
         "agent_checkpoint_id": "주문확인-2"},
    ]
    sequence = [
        {"type": "cycle", "cycle_index": 0, "interval_mode": "random", "interval": 0.0, "interval_unit": "s",
         "interval_min": 2, "interval_max": 4, "interval_min_unit": "s", "interval_max_unit": "s",
         "loop_mode": "count", "loop_count": 2,
         "var_edit_name": "n", "var_edit_operator": "+", "var_edit_value": 10},
        {"type": "cycle", "cycle_index": 1, "interval_mode": "sequence", "sequence_type": "custom",
         "seq_custom": "1,2,3", "interval_unit": "s", "loop_mode": "duration", "loop_duration": 5,
         "loop_duration_unit": "m"},
        {"type": "cycle", "cycle_index": 1, "interval_mode": "expr", "interval_expression": "${n}",
         "interval_expr_unit": "s", "interval": 1, "interval_unit": "s"},
        # 대상 칸이 없는 옛 항목 = 엔진이 첫 사이클을 실행한다
        {"type": "trigger", "condition_index": 0, "is_background": False, "after_trigger": "resume",
         "timeout": 30, "timeout_unit": "s", "not_detected_action": "skip"},
        {"type": "trigger", "condition_index": 1, "is_background": True, "target_type": "action",
         "action_id": "u-pot", "after_trigger": "stop_after_cycle", "trigger_mode": "appear"},
        {"type": "trigger", "condition_index": 2, "is_background": False, "target_type": "none",
         "after_trigger": "variable_edit", "var_edit_name": "n", "var_edit_operator": "expr",
         "var_edit_expression": "${n} + 1", "timeout": 7, "timeout_unit": "s", "not_detected_action": "stop"},
    ]
    return {
        "schema_version": 1, "actions": actions,
        "action_order": ["u-click", "u-key", "u-pool", "u-pot", "u-task", "u-memo"],
        "cycles": cycles, "conditions": conditions, "global_monitors": [], "global_cycle_order": "1",
        "global_cycles": [], "global_sequence": sequence, "global_loop_mode": "duration",
        "global_loop_count": 1, "global_loop_duration": 90, "global_loop_duration_unit": "m",
        "hide_overlay": False, "use_antiban": False, "stop_on_user_input": True,
        "skip_run_options_prompt": True, "variables": {"n": 0, "boss": 0, "상태": "처음"},
        "variable_initial": {"n": 0}, "current_cycle_idx": 1,
    }


STATES = {"f1": _state, "rich": _rich_state, "empty": lambda: MacroEngine().macro_data_dict()}


# ---------------------------------------------------------------- 1. 왕복과 정식 모양
@pytest.mark.parametrize("name", sorted(STATES))
def test_상태를_v2로_쓰고_다시_읽으면_실행이_같다(name):
    base = _load(STATES[name]())
    text = _write(base)
    assert text.startswith("version 2\n")
    warnings = []
    back = _load(_v2(text, warnings))
    assert warnings == [], warnings                       # 쓴 글은 경고 없이 다시 읽힌다
    _same_runtime(back, base)
    assert _write(back) == text                           # 다시 써도 한 글자도 같다(결정적·멱등)
    assert _write(base) == text


@pytest.mark.parametrize("name", sorted(STATES))
def test_v2에는_Base64도_내부_id도_없다(name):
    base = _load(STATES[name]())
    text = _write(base)
    assert not re.search(r"\b(preserve|data|tasks)=", text), text
    assert not re.search(r"[A-Za-z0-9+/]{40,}={0,2}", text), "Base64처럼 보이는 덩어리가 있습니다"
    for aid in base["actions"]:
        assert aid not in text, f"내부 id {aid}가 글에 나왔습니다"


def test_v1_글을_다시_저장하면_v2가_되고_실행이_같다():
    base = _load(_rich_state())
    v1 = sf.generate_script(copy.deepcopy(base), assets_dir=ASSETS, version=1)
    assert sf.document_version(v1) == 1 and "preserve=" in v1
    v2 = sf.canonical_for_storage(v1, assets_dir=ASSETS)
    assert sf.document_version(v2) == 2 and "preserve=" not in v2
    _same_runtime(_load(_v2(v2)), _load(sf.parse_script(v1, assets_dir=ASSETS)))
    # (옛 v1 글은 AI 판단 조건의 체크포인트 id를 이름으로 되돌리는 한계가 있었다 - v2는 checkpoint=로 적는다)
    assert 'checkpoint="주문확인-2"' in _write(base)


# ---------------------------------------------------------------- 2. meta / keep
def test_meta를_지워도_실행이_같다():
    base = _load(_rich_state())
    text = _write(base)
    assert "\nmeta " in text
    without = "\n".join(line for line in text.splitlines() if not line.startswith("meta "))
    _same_runtime(_load(_v2(without)), base)


def test_화면_기억값은_meta로_남는다():
    base = _load(_rich_state())
    text = _write(base)
    back = _load(_v2(text))
    assert back["current_cycle_idx"] == 1                                 # 선택해 둔 사이클
    memo = next(a for a in back["actions"].values() if a["name"] == "메모클릭")
    assert memo["memo"] == "왜 여기 있는지"                                 # 액션 메모
    order = [back["actions"][a]["name"] for a in back["action_order"]]
    assert order == ["클릭", "엔터", "녹화만", "물약", "작업액션", "메모클릭"]  # 목록의 보기 순서


def test_keep은_모르는_칸을_그대로_남기고_아는_칸은_받지_않는다():
    base = _load(_rich_state())
    base["cycles"][0]["zz_future"] = {"x": [1, 2]}
    base["cycles"][0]["actions"][0]["zz_step"] = "s"
    next(iter(base["actions"].values()))["zz_action"] = True
    base["conditions"][0]["zz_cond"] = 3
    base["global_sequence"][0]["zz_item"] = [1]
    text = _write(base)
    keep = [line for line in text.splitlines() if line.startswith("keep ")]
    assert len(keep) == 5, keep
    from script_known_fields import KNOWN_FIELDS
    for line in keep:
        payload = json.loads(line[line.index("{"):])
        assert not set(payload) & KNOWN_FIELDS, line            # 아는 칸은 keep에 가지 않는다
    back = _load(_v2(text))
    assert back["cycles"][0]["zz_future"] == {"x": [1, 2]}
    assert back["cycles"][0]["actions"][0]["zz_step"] == "s"
    assert back["conditions"][0]["zz_cond"] == 3
    assert back["global_sequence"][0]["zz_item"] == [1]
    assert _write(back) == text


def test_실행에_쓰이는_값은_meta에_숨지_않는다():
    """meta 줄의 칸은 모두 그 대상에서 지금 실행에 쓰이지 않는 칸이다(해석기의 meta 규칙을 통과)."""
    text = _write(_load(_rich_state()))
    for line in text.splitlines():
        if line.startswith("meta "):
            payload = json.loads(line[line.index("{"):])
            for key in payload:
                assert key not in ("interval_mode", "loop_mode", "interval", "timeout", "after_trigger",
                                   "target_type", "action_order_str") or line.startswith("meta action"), line


# ---------------------------------------------------------------- 3. 겹친 이름
def test_겹친_이름은_N번째로_적고_원래_이름과_참조를_지킨다():
    base = _load(_state())
    base["conditions"][1]["name"] = base["conditions"][0]["name"]
    base["cycles"][2]["name"] = base["cycles"][1]["name"]
    text = _write(base)
    assert 'condition "로그인 완료"@1' in text and 'condition "로그인 완료"@2' in text
    assert 'cycle "상품 검색"@2' in text
    back = _load(_v2(text))
    assert [c["name"] for c in back["conditions"]] == ["로그인 완료", "로그인 완료"]
    assert [c["name"] for c in back["cycles"]][1:] == ["상품 검색", "상품 검색"]
    _same_runtime(back, base)


# ---------------------------------------------------------------- 4. 대기·반복이 본문에 보인다
def test_대기와_반복이_본문에_보인다():
    text = _write(_load(_rich_state()))
    hunt = text[text.index('cycle "사냥"'):text.index('\ncycle "회복"')]
    head = hunt.splitlines()[0]
    assert 'repeat 4' in head and "step_wait=250ms" in head
    assert 'pause="random min=500ms max=2s"' in head
    assert 'key "엔터" enter repeat=duration:2m' in hunt               # 스텝 반복(분 단위 그대로)
    assert "    wait random min=1s max=3s" in hunt                      # step_wait와 다른 스텝만 wait 줄
    assert "    wait sequence type=arithmetic start=0.1 step=0.05" in hunt
    assert '    wait expr="${n} * 2" unit=m fallback=1.5s' in hunt
    assert 'click "메모클릭" at (10, 20) repeat=3' in hunt
    assert "    off click" in hunt                                    # 꺼 둔 스텝
    assert 'var 상태 = "진행 ${n}"' in hunt                          # 글자 담기
    recover = text[text.index('\ncycle "회복"') + 1:]
    assert recover.startswith('cycle "회복" repeat duration 1h step_wait=2s order="2-1":')
    assert "sequence repeat duration 90m:" in text
    assert 'run cycle "사냥" repeat 2 wait random min=2s max=4s var n += 10' in text
    assert 'run cycle "회복" repeat duration 5m wait sequence type=custom values="1,2,3"' in text
    assert 'run cycle "회복" wait expr="${n}" fallback=1s' in text
    assert "settings use_antiban=off stop_on_user_input=on skip_run_options_prompt=on" in text


def test_직접_실행되는_액션의_반복과_대기는_맨_위_action에_있다():
    text = _write(_load(_rich_state()))
    lines = text.splitlines()
    pot = lines.index('action click "물약" at (10, 20) repeat=2')
    assert lines[pot + 1] == "    wait 300ms"
    task = next(i for i, l in enumerate(lines) if l.startswith('action click "작업액션"'))
    assert lines[task].endswith("repeat=duration:3s") and lines[task + 1] == "    wait random min=0.2s max=0.4s"
    assert 'action click "녹화만" at (10, 20)' in lines                 # 사이클에 없는 액션도 남는다


def test_단위를_바꿔도_실행_시간이_같고_고른_단위가_남는다():
    base = _load(_rich_state())
    back = _load(_v2(_write(base)))
    step = back["cycles"][0]["actions"][1]
    assert (step["interval"], step["interval_unit"], step["loop_duration"], step["loop_duration_unit"]) == \
        (250.0, "ms", 2.0, "m")
    assert (back["global_loop_duration"], back["global_loop_duration_unit"]) == (90.0, "m")
    assert back["conditions"][0]["poll_interval"] == 250 and back["conditions"][0]["poll_interval_unit"] == "ms"


# ---------------------------------------------------------------- 5. 트리거
def test_트리거의_기다림과_이어지는_지시가_본문에_보인다():
    text = _write(_load(_rich_state()))
    assert '    wait until "준비" timeout=15s on_timeout=stop' in text      # 몸체 없는 트리거 = 한 줄
    assert ('    when "보스" timeout=2m after=sequence tasks [cycle "회복" repeat=2 action "작업액션" '
            'repeat=duration:1.5m] after_seq=restart:') in text
    assert '        click "클릭" at (10, 20)\n    off click "클릭" at (10, 20)' in text   # 몸체가 있으면 블록
    # 대상 칸이 없는 옛 항목은 엔진이 첫 사이클을 실행한다 - 그 대상을 그대로 적는다
    assert '    wait until "준비" target=cycle target_name="사냥" timeout=30s' in text
    assert '    watch "보스" target=action target_name="물약" trigger_mode=appear after=stop_after_cycle' in text
    assert ('    wait until "확인" timeout=7s after=variable_edit on_timeout=stop var=n '
            'var_expr="${n} + 1"') in text
    assert 'condition "확인" agent "맞나요?" checkpoint="주문확인-2"' in text
    back = _load(_v2(text))
    assert back["conditions"][2]["agent_checkpoint_id"] == "주문확인-2"
    assert back["global_sequence"][3]["target_type"] == "cycle" and back["global_sequence"][3]["target_index"] == 0


# ---------------------------------------------------------------- 6. 엔진으로 확인
def _rehearse(state):
    """엔진 리허설(실제 입력 없음)로 실행되는 순서와, 엔진이 그 액션에 쓸 대기·반복을 모은다."""
    engine = MacroEngine(update_status_callback=lambda m: None)
    folder = tempfile.mkdtemp(prefix="ornel_f3_engine_")
    path = os.path.join(folder, "m.json")
    with open(path, "w", encoding="utf-8") as f:
        json.dump(state, f, ensure_ascii=False)
    assert engine.load_from_file(path)
    # 시험 중 실제 마우스가 움직이면 '사람이 잡으면 정지'가 리허설을 멈춘다 - 비교에서는 끈다(양쪽 같게).
    assert engine.stop_on_user_input == bool(state.get("stop_on_user_input", False))
    engine.stop_on_user_input = False
    engine._sleep_with_check = lambda _seconds, _antiban: None     # 리허설의 단계 사이 쉼만 건너뛴다
    seen = []
    original = engine._dry_run_simulate_action

    def capture(action):
        random.seed(11)
        waits = [round(engine._calculate_action_wait_time(action, k), 9) for k in range(3)]
        mode, count, seconds = engine._action_loop_settings(action)
        if mode == "count" and count == 1:
            mode = "once"            # 1회 반복 = 한 번(엔진이 같게 돈다)
        seen.append((action.get("name"), action.get("type"), waits, (mode, count, seconds)))
        return original(action)
    engine._dry_run_simulate_action = capture
    events = []
    # 글에서 읽은 숫자는 실수라 설명에 "1.0"으로 보인다(값은 같다) - 표기만 맞춘다.
    engine.dry_run_event_callback = lambda event: events.append(
        (event["kind"], re.sub(r"(\d)\.0\b", r"\1", event["message"])))
    engine.start_macro(dry_run=True)
    engine.macro_thread.join(timeout=60)
    assert not engine.macro_thread.is_alive()
    pauses = []
    for cycle in engine.cycles:
        random.seed(5)
        pauses.append([round(engine._cycle_repeat_wait(cycle, k), 9) for k in (1, 2, 3)])
    return seen, events, pauses


def test_엔진이_같게_실행한다():
    base = _load(_state())
    back = _load(_v2(_write(base)))
    assert _rehearse(back) == _rehearse(base)


def test_엔진이_같게_실행한다_대기와_단위():
    base = _load(_rich_state())
    for cycle in base["cycles"]:      # 리허설에서 묻는 트리거(조건 대기)는 빼고 대기·반복만 본다
        cycle["actions"] = [s for s in cycle["actions"] if s.get("type") not in ("trigger", "trigger_end")]
    base["global_sequence"] = [it for it in base["global_sequence"] if it["type"] == "cycle"]
    base["global_loop_mode"], base["global_loop_count"] = "count", 1
    base = _load(base)
    back = _load(_v2(_write(base)))
    seen, events, pauses = _rehearse(base)
    assert seen and _rehearse(back) == (seen, events, pauses)


# ---------------------------------------------------------------- 7. 지역성과 주석
def test_값_하나를_바꾸면_그_줄만_바뀌고_주석이_남는다():
    base = _load(_state())
    text = _write(base)
    commented = text.replace('    click "아이디 입력" at (500, 300)',
                             '    # 아이디 칸은 늦게 표시된다\n    click "아이디 입력" at (500, 300)  # 1080p', 1)
    commented = "# 로그인 매크로\n" + commented
    assert sf.canonical_for_storage(commented, assets_dir=ASSETS) == commented   # 이미 정식 모양
    changed = copy.deepcopy(base)
    aid = next(a for a, v in changed["actions"].items() if v["name"] == "아이디 입력")
    changed["actions"][aid]["coords"] = [[501, 300]]
    out = sf.generate_script(changed, assets_dir=ASSETS, comments_from=commented)
    old_lines, new_lines = commented.splitlines(), out.splitlines()
    assert len(old_lines) == len(new_lines)
    diff = [(a, b) for a, b in zip(old_lines, new_lines) if a != b]
    assert diff == [('    click "아이디 입력" at (500, 300)  # 1080p', '    click "아이디 입력" at (501, 300)  # 1080p')]


def test_자리를_못_찾은_주석도_지우지_않는다():
    base = _load(_state())
    text = _write(base) + "# 끝 메모\n"
    gone = text.replace('cycle "오류 처리"', '# 오류 처리 설명\ncycle "오류 처리"')
    smaller = copy.deepcopy(base)
    smaller["cycles"][2]["name"] = "새 이름"
    out = sf.generate_script(smaller, assets_dir=ASSETS, comments_from=gone)
    assert "# 끝 메모" in out and "# 오류 처리 설명" in out


# ---------------------------------------------------------------- 8. 앱이 만들 수 있는 이름·글자는 모두 적힌다
# 변수 관리 탭·블록 모드·트리거의 변수 조작·변수 조건은 띄어쓰기가 든 이름을 받는다. 키 녹화는 키보드가 주는
# 이름("page up", "#", '"')을 그대로 쓴다. 다른 이름처럼 필요할 때만 따옴표로 감싸 손실 없이 적는다.
BOUNDARY_NAMES = ["남은 횟수", 'q"uote', "샵#1", "끝\\", "탭\t이름", "줄\n변경함", "=같음", "[괄호]", "@1", "a=b"]
BOUNDARY_KEYS = ["page up", "caps lock", "#", '"', "\\", "=", "right shift"]


def _boundary_state(var, key, path="C:\\폴더\\"):
    return {
        "actions": {
            "k": {"id": "k", "name": "키", "type": "key_down", "key": key, "modifiers": ["ctrl"], "coords": [[0, 0]]},
            "l": {"id": "l", "name": "실행", "type": "launch", "path": path, "args": '#x "y"'},
        },
        "action_order": ["k", "l"],
        "cycles": [{"name": "c", "loop_mode": "for_each", "for_each_var": var, "actions": [
            {"action_id": "k"}, {"action_id": "l"},
            {"type": "variable_edit", "var_edit_name": var, "var_edit_operator": "+", "var_edit_value": 1},
            {"type": "variable_edit", "var_edit_name": var, "var_edit_operator": "expr",
             "var_edit_expression": "${" + var + "} * 2"},
            {"type": "variable_edit", "var_edit_name": var, "var_edit_operator": "settext",
             "var_edit_text": "값 ${" + var + "}"},
            {"type": "trigger", "cond_index": 0, "timeout": 5, "after_trigger": "variable_edit",
             "var_edit_name": var, "var_edit_operator": "-", "var_edit_value": 2},
            {"type": "trigger_end"}]}],
        "conditions": [{"cond_type": "variable", "name": "조건", "var_name": var, "var_operator": ">=",
                        "var_value": 3}],
        "global_sequence": [{"type": "cycle", "cycle_index": 0, "var_edit_name": var,
                             "var_edit_operator": "*", "var_edit_value": 2}],
        "variables": {var: 0}, "variable_initial": {var: 0},
    }


@pytest.mark.parametrize("var", BOUNDARY_NAMES)
def test_띄어쓰기_따옴표_기호가_든_변수_이름도_손실_없이_적힌다(var):
    for key in BOUNDARY_KEYS:
        base = _load(_boundary_state(var, key))
        text = _write(base)
        warnings = []
        back = _load(_v2(text, warnings))
        assert warnings == [], warnings
        _same_runtime(back, base)
        assert back["conditions"][0]["var_name"] == var and back["cycles"][0]["for_each_var"] == var
        assert back["actions"][back["action_order"][0]]["key"] == key
        assert back["actions"][back["action_order"][1]]["path"] == "C:\\폴더\\"
        assert back["cycles"][0]["actions"][2]["var_edit_name"] == var
        assert _write(back) == text                                  # 다시 저장해도 같은 글
        # 줄 끝 주석(주석 옮기기가 붙이는 자리)이 있어도 그대로 읽힌다 - `\`로 끝나는 경로 뒤도
        commented = "\n".join(l + "  # 메모" if l.strip() and not l.rstrip().endswith("}") else l
                              for l in text.splitlines()) + "\n"
        _same_runtime(_load(_v2(commented)), base)


def test_띄어쓰기_든_이름은_따옴표로_적고_보통_이름은_그대로다():
    text = _write(_load(_boundary_state("남은 횟수", "page up")))
    assert '    var "남은 횟수" += 1' in text and '    var "남은 횟수" := ${남은 횟수} * 2' in text
    assert '    var "남은 횟수" = "값 ${남은 횟수}"' in text
    assert 'key "키" "page up" ctrl' in text
    assert 'condition "조건" variable "남은 횟수" >= 3' in text
    assert 'var="남은 횟수" var_op=- var_val=2' in text
    assert 'run cycle "c" var "남은 횟수" *= 2' in text
    plain = _write(_load(_boundary_state("횟수", "enter")))
    assert "    var 횟수 += 1" in plain and 'key "키" enter ctrl' in plain
    hashed = _write(_load(_boundary_state("샵#1", "a")))
    assert '    var "샵#1" := "${샵#1} * 2"' in hashed                  # 주석 기호가 든 수식은 통째로 감싼다


def test_AI가_띄어쓰기_든_변수를_한_줄_고쳐도_나머지와_주석이_남는다():
    from backend.agent_workflows import AgentWorkflowStore
    saves = tempfile.mkdtemp(prefix="ornel_f3_names_")
    store = AgentWorkflowStore(saves, ASSETS)
    source = "# 변수 이름에 띄어쓰기\n" + _write(_load(_boundary_state("남은 횟수", "page up")))
    store.create("이름.ams", source)
    path = os.path.join(saves, "이름.ams")
    before = open(path, encoding="utf-8").read()
    src = store.get_source("이름.ams")
    patched = store.patch("이름.ams", 'version 2\naction key "키" "page down" ctrl\n',
                          expected_fingerprint=src["fingerprint"])
    after = open(path, encoding="utf-8").read()
    assert patched["status"] == "patched" and after.startswith("# 변수 이름에 띄어쓰기\nversion 2")
    changed = [(a, b) for a, b in zip(before.splitlines(), after.splitlines()) if a != b]
    assert len(before.splitlines()) == len(after.splitlines())
    assert changed == [('    key "키" "page up" ctrl', '    key "키" "page down" ctrl')]
    data = store.get_data("이름.ams")["data"]
    assert data["cycles"][0]["actions"][2]["var_edit_name"] == "남은 횟수"
    snapshot = store.get_data("이름.ams")
    store.replace_data("이름.ams", snapshot["data"], expected_fingerprint=snapshot["fingerprint"])
    assert open(path, encoding="utf-8").read() == after               # 다시 저장해도 같은 글


# ---------------------------------------------------------------- 8-2. 받아들인 것은 저장된다(입력 경계)
# "API는 받았는데 .ams로는 저장할 수 없는 상태"를 남기지 않는다. 앱이 지원하는 값은 v2가 적고, 지원하지
# 않는 값(엔진이 엉뚱하게 다루거나 화면에서 고칠 수 없는 값)은 들어오는 자리에서 이유와 함께 거절한다.
def _api():
    from tests.test_condition_library_delete import _server
    srv = _server()
    srv.engine.cycles[0].setdefault("actions", [])
    return srv


def _saved_again(srv):
    state = json.loads(json.dumps(srv.engine.macro_data_dict(), ensure_ascii=False, default=str))
    text = _write(state)
    back = _load(_v2(text))
    _same_runtime(back, _load(state))
    assert _write(back) == text
    return text, back


def test_보조키는_ctrl_shift_alt만_받고_대소문자는_맞춘다():
    srv = _api()
    for bad in (["win"], ["windows"], ["control"], ["ctrl", "meta"], [1]):
        r = srv.create_action(srv.ActionCreateRequest(action_type="key_down", coords=[], cycle_index=0,
                                                      key="r", modifiers=bad))
        assert r["status"] == "error" and "보조키" in r["message"], (bad, r)
    r = srv.create_action(srv.ActionCreateRequest(action_type="key_down", coords=[], cycle_index=0,
                                                  key="s", modifiers=["Ctrl", " SHIFT "]))
    aid = r.get("action_id") or r.get("id")
    assert srv.engine.actions[aid]["modifiers"] == ["ctrl", "shift"]
    edited = srv.edit_action(srv.ActionEditRequest(action_id=aid, modifiers=["win", "ctrl"]))
    assert edited["status"] == "error" and srv.engine.actions[aid]["modifiers"] == ["ctrl", "shift"]
    srv.edit_action(srv.ActionEditRequest(action_id=aid, modifiers=["alt"]))
    text, back = _saved_again(srv)
    assert 'key "' in text and " s alt" in text
    keys = [a for a in back["actions"].values() if a.get("type") == "key_down"]
    assert [a["modifiers"] for a in keys if a["key"] == "s"] == [["alt"]]


def test_스크롤_양은_1_이상만_받는다():
    srv = _api()
    for amount in (0, -2):
        r = srv.create_action(srv.ActionCreateRequest(action_type="scroll_down", coords=[[1, 1]], cycle_index=0,
                                                      scroll_amount=amount))
        assert r["status"] == "error" and "스크롤 양" in r["message"]
    r = srv.create_action(srv.ActionCreateRequest(action_type="scroll_down", coords=[[1, 1]], cycle_index=0,
                                                  scroll_amount=5))
    _saved_again(srv)


def test_조건의_정해진_값은_정해진_것만_받는다():
    srv = _api()
    for body, word in (({"trigger_mode": "sometimes"}, "감지 방식"), ({"match_mode": "most"}, "여러 대상"),
                       ({"var_operator": "~="}, "연산자")):
        req = dict({"cond_type": "variable", "name": "새", "var_name": "n", "var_operator": ">="}, **body)
        r = srv.add_condition(srv.ConditionAddRequest(**req))
        assert r["status"] == "error" and word in r["message"], (body, r)
    r = srv.edit_condition(srv.ConditionEditRequest(index=0, trigger_mode="weird"))
    assert r["status"] == "error"
    # 연산자·값을 안 보내면 엔진이 칸이 없을 때 쓰는 값(==, 0)으로 적어 둔다 - 비워 두면 영영 안 걸리는
    # 조건이 되고 .ams로도 적을 수 없었다.
    r = srv.add_condition(srv.ConditionAddRequest(cond_type="variable", name="기본", var_name="n",
                                                  var_value=None))
    assert r["status"] == "added"
    cond = next(c for c in srv.engine.conditions if c.get("name") == "기본")
    assert (cond["var_operator"], cond["var_value"]) == ("==", 0.0)
    text, _back = _saved_again(srv)
    assert 'condition "기본" variable n == 0' in text


def test_다른_종류의_칸이_붙어_있어도_저장된다():
    """만들기·고치기 API는 종류를 가리지 않고 칸을 받는다(예: 클릭에 붙은 pattern=). 엔진이 그 종류에서
    한 번도 읽지 않는 칸이라 실행과 무관하다 - 저장이 막히면 안 된다."""
    srv = _api()
    r = srv.create_action(srv.ActionCreateRequest(action_type="single", coords=[[1, 2], [3, 4]], cycle_index=0))
    aid = r.get("action_id") or r.get("id")
    srv.edit_action(srv.ActionEditRequest(action_id=aid, pattern="x", group=2, url="u", use_fixed_position=True,
                                          input_mode="foreground", key="a b"))
    r = srv.create_action(srv.ActionCreateRequest(action_type="multi", coords=[[1, 1], [2, 2]], cycle_index=0))
    mid = r.get("action_id") or r.get("id")
    srv.edit_action(srv.ActionEditRequest(action_id=mid, intervals=[0.5], texts=["x"]))   # 점보다 적은 간격
    text, back = _saved_again(srv)
    multi = next(a for a in back["actions"].values() if a.get("type") == "multi")
    assert multi["intervals"] == [0.5]                      # 한 줄로 못 적는 다중 클릭은 JSON으로 그대로


def test_AI_간단_단계의_보조키도_v2로_그대로_간다():
    from backend.agent_workflows import AgentWorkflowStore, WorkflowStoreError
    saves = tempfile.mkdtemp(prefix="ornel_f3_mods_")
    store = AgentWorkflowStore(saves, ASSETS)
    saved = store.save_simple("조합키", [{"do": "key", "key": "s", "modifiers": ["ctrl", "shift"]},
                                        {"do": "key", "key": "page up"}])
    text = open(os.path.join(saves, saved["id"]), encoding="utf-8").read()
    assert sf.document_version(text) == 2 and " s ctrl shift" in text and '"page up"' in text
    data = store.get_data(saved["id"])["data"]
    assert sorted(a["modifiers"] for a in data["actions"].values()) == [[], ["ctrl", "shift"]]
    with pytest.raises(WorkflowStoreError) as exc:
        store.save_simple("윈키", [{"do": "key", "key": "r", "modifiers": ["win"]}])
    assert "ctrl/shift/alt" in str(exc.value.details or exc.value)


# ---------------------------------------------------------------- 9. 저장 경로
def test_AI_저장소의_모든_쓰기는_v2이고_열기만_한_v1은_그대로다():
    from backend.agent_workflows import AgentWorkflowStore
    saves = tempfile.mkdtemp(prefix="ornel_f3_store_")
    store = AgentWorkflowStore(saves, ASSETS)
    v1 = "# 내 메모\n" + sf.generate_script(_load(_state()), assets_dir=ASSETS, version=1)
    path = os.path.join(saves, "옛것.ams")
    with open(path, "w", encoding="utf-8", newline="\n") as f:
        f.write(v1)
    src = store.get_source("옛것.ams")                       # 열기만 한다
    assert open(path, encoding="utf-8").read() == v1           # 파일은 그대로 v1
    assert src["stored_version"] == 1 and src["script"].startswith("# 내 메모\nversion 2")
    assert "preserve=" not in src["script"]                     # AI에게는 Base64 없는 v2로 보인다
    store.validate(v1)
    assert open(path, encoding="utf-8").read() == v1
    patched = store.patch("옛것.ams", 'version 2\naction click "아이디 입력" at (1, 2)\n',
                          expected_fingerprint=src["fingerprint"])
    after = open(path, encoding="utf-8").read()
    assert patched["status"] == "patched" and after.startswith("# 내 메모\nversion 2")
    assert 'click "아이디 입력" at (1, 2)' in after
    snapshot = store.get_data("옛것.ams")
    store.replace_data("옛것.ams", snapshot["data"], expected_fingerprint=snapshot["fingerprint"])
    assert open(path, encoding="utf-8").read() == after          # 같은 상태를 다시 쓰면 그대로
    store.create("새것.ams", 'version 2\ncycle "c":\n    key "k" enter\nsequence repeat 1:\n    run cycle "c"\n')
    assert sf.document_version(open(os.path.join(saves, "새것.ams"), encoding="utf-8").read()) == 2
    result = store.save_simple("간단", [{"do": "key", "key": "enter"}])
    assert sf.document_version(open(os.path.join(saves, result["id"]), encoding="utf-8").read()) == 2


def test_능력_보고는_v2_쓰기를_알린다():
    from backend.agent_workflows import AgentWorkflowStore
    fmt = AgentWorkflowStore.capabilities()["script_format"]
    assert (fmt["current"], fmt["reads"], fmt["writes"]) == (2, [1, 2], 2)


def test_문법_문서의_v2_예제가_그대로_읽힌다():
    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    doc = open(os.path.join(root, "SCRIPT_FORMAT.md"), encoding="utf-8").read()
    blocks = re.findall(r"```\n(version 2\n.*?)```", doc, re.S)
    assert len(blocks) >= 3
    for block in blocks:
        if "images [" in block:
            continue            # 그림 파일이 필요한 예제
        warnings = []
        _v2(block, warnings)
        assert warnings == [], (block, warnings)
