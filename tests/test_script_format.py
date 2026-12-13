# SPDX-FileCopyrightText: 2026 ORNel
# SPDX-License-Identifier: GPL-3.0-only
"""AMS 스크립트(`.ams`) 읽기/쓰기 왕복.

스크립트 모드는 **왕복이 생명**이다. 내보냈다 다시 읽었을 때 값이 하나라도 빠지면, 사용자는
스크립트를 한 번 열어봤을 뿐인데 설정이 조용히 사라진다. 새 필드를 만들 때마다 여기에 왕복
시험을 한 줄 추가하는 것이 그 사고를 막는 가장 싼 방법이다.
"""
import script_format


def _roundtrip(src):
    """읽고 → 쓰고 → 다시 읽어서, 두 번의 결과를 돌려준다."""
    first = script_format.parse_script(src, assets_dir=None)
    text = script_format.generate_script(first, assets_dir=None)
    second = script_format.parse_script(text, assets_dir=None)
    return first, text, second


def _retry_snapshot(data):
    return sorted(
        (a.get("name"), a.get("retry_enabled"), a.get("retry_cond_index"),
         a.get("retry_expect"), a.get("retry_timeout"), a.get("retry_max"),
         a.get("retry_on_fail"))
        for a in data["actions"].values())


RETRY_SRC = '''
condition "다음화면" variable ok == 1
condition "로딩중" variable loading == 1

cycle "로그인":
    click "로그인버튼" at (100, 200)
    retry cond="다음화면" timeout=3s max=3
    wait 1s
    click "닫기" at (300, 400)
    retry cond="로딩중" expect=disappear timeout=5s max=2 onfail=stop

sequence:
    run cycle "로그인"
'''


def test_재시도_설정을_읽어들인다():
    data = script_format.parse_script(RETRY_SRC, assets_dir=None)
    acts = {a["name"]: a for a in data["actions"].values()}
    a = acts["로그인버튼"]
    assert a["retry_enabled"] is True
    assert a["retry_cond_index"] == 0
    assert a["retry_expect"] == "appear"
    assert a["retry_timeout"] == 3.0
    assert a["retry_max"] == 3
    assert a["retry_on_fail"] == "continue"

    b = acts["닫기"]
    assert b["retry_expect"] == "disappear"
    assert b["retry_on_fail"] == "stop"


def test_재시도_설정이_왕복해도_그대로다():
    first, text, second = _roundtrip(RETRY_SRC)
    assert _retry_snapshot(first) == _retry_snapshot(second), (
        f"왕복 후 값이 달라졌다\n1회: {_retry_snapshot(first)}\n2회: {_retry_snapshot(second)}")


def test_재시도는_조건_이름으로_적힌다():
    # 번호로 적으면 조건 순서가 바뀔 때 엉뚱한 조건을 가리키게 된다.
    _, text, _ = _roundtrip(RETRY_SRC)
    assert 'retry cond="다음화면"' in text, f"이름으로 안 적힘:\n{text}"
    assert 'retry cond="로딩중" expect=disappear' in text


def test_재시도를_안_쓴_액션에는_retry_줄이_없다():
    src = '''
cycle "그냥":
    click "보통버튼" at (1, 2)
sequence:
    run cycle "그냥"
'''
    _, text, _ = _roundtrip(src)
    assert "retry " not in text, f"쓰지도 않은 retry 줄이 나옴:\n{text}"


def test_없는_조건을_가리키면_오류로_알려준다():
    src = '''
cycle "나쁨":
    click "버튼" at (1, 2)
    retry cond="없는조건" timeout=1s
sequence:
    run cycle "나쁨"
'''
    try:
        script_format.parse_script(src, assets_dir=None)
        raise AssertionError("오류가 나야 하는데 그냥 통과했다")
    except script_format.ScriptParseError as e:
        assert "없는조건" in str(e), f"어느 조건이 문제인지 안 알려줌: {e}"


def test_배경입력이_왕복에서_안_사라진다():
    # 사라지면 커서를 안 움직이던 액션이 보통 클릭이 된다(= 커서가 움직인다).
    src = '''
cycle "c":
    click "몰래클릭" at (100, 200) background
sequence:
    run cycle "c"
'''
    _, text, second = _roundtrip(src)
    a = [x for x in second["actions"].values() if x["name"] == "몰래클릭"][0]
    assert a.get("input_mode") == "background", f"배경 입력이 사라짐: {a}"
    assert "background" in text


def test_창기준좌표가_왕복에서_안_사라진다():
    # 사라지면 창 기준 좌표를 화면 절대 좌표로 해석해 엉뚱한 곳을 클릭한다.
    src = '''
cycle "c":
    click "창안버튼" at (50, 60) relative
sequence:
    run cycle "c"
'''
    _, text, second = _roundtrip(src)
    a = [x for x in second["actions"].values() if x["name"] == "창안버튼"][0]
    assert a.get("coord_space") == "relative", f"창 기준 좌표가 사라짐: {a}"
    assert "relative" in text


def test_사이클의_창바인딩이_왕복에서_안_사라진다():
    # 사라지면 사이클이 창에서 풀려 안의 상대 좌표들이 기준점을 잃는다.
    src = '''
cycle "c" window="메모장" process="notepad.exe" align=10,20,800,600:
    click "버튼" at (1, 2) relative
sequence:
    run cycle "c"
'''
    _, text, second = _roundtrip(src)
    wb = second["cycles"][0].get("window_binding")
    assert wb and wb.get("enabled") is True, f"창 바인딩이 사라짐: {wb}"
    assert wb["title_pattern"] == "메모장"
    assert wb["process_name"] == "notepad.exe"
    assert wb["align_enabled"] is True and wb["align_width"] == 800
    assert 'window="메모장"' in text


def test_창바인딩과_repeat을_같이_써도_둘_다_살아있다():
    src = '''
cycle "c" repeat 3 window="계산기":
    click "버튼" at (1, 2)
sequence:
    run cycle "c"
'''
    _, _, second = _roundtrip(src)
    c = second["cycles"][0]
    assert c["loop_mode"] == "count" and c["loop_count"] == 3, f"repeat이 깨짐: {c}"
    assert c["window_binding"]["title_pattern"] == "계산기"


def test_찾아클릭_글자대상이_읽히고_왕복한다():
    src = '''
cycle "c":
    find_click "확인누르기" text ["확인" "예"] regions [(0,0,800,600)] mode=all button=right not_found=stop during=10s scan=0.5s
sequence:
    run cycle "c"
'''
    first, text, second = _roundtrip(src)
    a = [x for x in second["actions"].values() if x["name"] == "확인누르기"][0]
    assert a["type"] == "find_click"
    assert a["target_type"] == "text"
    assert a["texts"] == ["확인", "예"]
    assert a["search_regions"] == [[0, 0, 800, 600]]
    assert a["click_mode"] == "all"
    assert a["click_button"] == "right"
    assert a["not_found_action"] == "stop"
    assert a["repeat_mode"] == "duration"
    assert a["repeat_duration"] == 10.0
    assert a["scan_interval"] == 0.5
    # base64 덩어리(raw_action)로 새어나가면 안 된다 - 그게 이 문법을 만든 이유다.
    assert "raw_action" not in text, f"사람이 읽을 수 없는 형태로 나감:\n{text}"


def test_찾아클릭_기본값은_줄에_안_적힌다():
    # 기본값까지 다 적으면 줄이 길어져 읽히지 않는다.
    src = '''
cycle "c":
    find_click "찾기" text ["확인"]
sequence:
    run cycle "c"
'''
    _, text, second = _roundtrip(src)
    line = [l for l in text.splitlines() if "find_click" in l][0]
    assert "mode=" not in line and "button=" not in line and "not_found=" not in line, line
    a = [x for x in second["actions"].values() if x["name"] == "찾기"][0]
    assert a["click_mode"] == "best" and a["click_button"] == "left"
    assert a["not_found_action"] == "skip" and a["repeat_mode"] == "once"


def test_찾아클릭_이미지대상이_파일로_오가며_왕복한다():
    import base64 as _b64, os as _os, tempfile
    # 1x1 투명 PNG
    png = _b64.b64decode(
        "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mNk"
        "+M9QDwADhgGAWjR9awAAAABJRU5ErkJggg==")
    with tempfile.TemporaryDirectory() as d:
        with open(_os.path.join(d, "icon.png"), "wb") as f:
            f.write(png)
        src = '''
cycle "c":
    find_click "아이콘찾기" image ["icon.png"] threshold=0.9
sequence:
    run cycle "c"
'''
        first = script_format.parse_script(src, assets_dir=d)
        a = [x for x in first["actions"].values() if x["name"] == "아이콘찾기"][0]
        assert a["target_type"] == "image"
        assert a["images"] and _b64.b64decode(a["images"][0]) == png, "이미지 내용이 다름"
        assert a["threshold"] == 0.9

        text = script_format.generate_script(first, assets_dir=d)
        second = script_format.parse_script(text, assets_dir=d)
        b = [x for x in second["actions"].values() if x["name"] == "아이콘찾기"][0]
        assert b["images"] == a["images"], "왕복하며 이미지가 달라짐"
        assert b["threshold"] == 0.9


def test_찾아클릭_잘못_쓰면_무엇이_틀렸는지_알려준다():
    bad = [
        ('find_click "x" sound ["a"]', "image 또는 text"),
        ('find_click "x" text', "찾을 대상 목록"),
        ('find_click "x" text ["확인"] mode=이상한값', "mode="),
        ('find_click "x" text ["확인"] scan=1s', "during="),
    ]
    for stmt, expect in bad:
        src = f'cycle "c":\n    {stmt}\nsequence:\n    run cycle "c"\n'
        try:
            script_format.parse_script(src, assets_dir=None)
            raise AssertionError(f"오류가 나야 하는데 통과함: {stmt}")
        except script_format.ScriptParseError as e:
            assert expect in str(e), f"{stmt!r} -> 안내가 불친절함: {e}"


def test_기본_문법이_왕복한다():
    # 재시도와 무관한 기본 구조도 함께 지킨다 - 재시도를 고치다 다른 데를 깨면 여기서 잡힌다.
    src = '''
condition "체력부족" variable hp <= 30

cycle "사냥" repeat 3:
    click "공격" at (500, 400)
    wait random min=0.5s max=1.5s
    key "회복" h
    wait 2s

sequence repeat infinite:
    run cycle "사냥" repeat 2 wait 1s
'''
    first, text, second = _roundtrip(src)
    assert len(first["cycles"]) == len(second["cycles"]) == 1
    # 액션은 click "공격"과 key "회복" 둘뿐이다. `wait`은 액션이 아니라 앞 액션의 대기 시간이다.
    assert len(first["actions"]) == len(second["actions"]) == 2
    assert sorted(a["name"] for a in second["actions"].values()) == ["공격", "회복"]
    assert "repeat 3" in text
    # v2: 사이클에서 가장 많이 쓴 대기는 머리줄의 step_wait로, 다른 대기만 스텝 아래 wait 줄로 적힌다.
    assert "random min=0.5s max=1.5s" in text


def test_실제_엔진_전체상태가_왕복해도_동작과_설정이_남는다():
    state = {
        "schema_version": 3,
        "actions": {
            "used-id": {"id": "used-id", "name": "사용액션", "type": "single",
                        "coords": [(1, 2)], "input_mode": "background"},
            "unused-id": {"id": "unused-id", "name": "녹화대기액션", "type": "single",
                          "coords": [(3, 4)]},
        },
        "action_order": ["used-id", "unused-id"],
        "cycles": [{
            "name": "원본", "loop_mode": "duration", "loop_count": 1,
            "loop_duration": 2, "loop_duration_unit": "min",
            "repeat_interval_mode": "random",
            "repeat_interval_min": 250, "repeat_interval_min_unit": "ms",
            "repeat_interval_max": 1, "repeat_interval_max_unit": "s",
            "actions": [{
                "action_id": "used-id", "interval_mode": "fixed",
                "interval": 500, "interval_unit": "ms",
                "loop_mode": "duration", "loop_count": 1,
                "loop_duration": 2, "loop_duration_unit": "min",
            }],
        }],
        "conditions": [],
        "global_monitors": [{"condition_index": 0, "after_trigger": "resume"}],
        "global_cycle_order": "",
        "global_cycles": [],
        "global_sequence": [],
        "global_loop_mode": "duration", "global_loop_count": 1,
        "global_loop_duration": 3, "global_loop_duration_unit": "min",
        "hide_overlay": True, "use_antiban": False,
        "variables": {"횟수": 7}, "variable_initial": {"횟수": 1},
        "current_cycle_idx": 0,
    }

    text = script_format.generate_script(state)
    out = script_format.parse_script(text)

    # v2는 내부 id를 적지 않는다 - 액션은 이름이 정체이고, 목록 순서(보기 순서)는 그대로다.
    names = [out["actions"][aid]["name"] for aid in out["action_order"]]
    assert names == ["사용액션", "녹화대기액션"]
    used = next(a for a in out["actions"].values() if a["name"] == "사용액션")
    assert used["input_mode"] == "background"
    assert out["cycles"][0]["actions"][0]["action_id"] == used["id"]
    assert out["schema_version"] == 3
    assert out["hide_overlay"] is True and out["use_antiban"] is False
    assert out["variables"] == {"횟수": 7.0}
    assert out["variable_initial"] == {"횟수": 1.0}
    assert out["global_monitors"] == state["global_monitors"]
    assert out["global_sequence"] == []
    # 단위는 사용자가 고른 그대로(같은 뜻의 기호로) 남는다 - "min"은 "m"으로 적힌다.
    assert out["global_loop_duration"] == 3
    assert out["global_loop_duration_unit"] == "m"
    assert out["cycles"][0]["repeat_interval_mode"] == "random"
    step = out["cycles"][0]["actions"][0]
    assert step["interval"] == 500 and step["interval_unit"] == "ms"
    assert step["loop_duration"] == 2 and step["loop_duration_unit"] == "m"
    assert "step_wait=500ms" in text and "repeat=duration:2m" in text
    assert "sequence repeat duration 3m:" in text


def test_사용자정의_작업의_액션_ID가_왕복후에도_실제_액션을_가리킨다():
    state = {
        "actions": {"original-id": {"id": "original-id", "name": "실행대상",
                                     "type": "single", "coords": [(1, 2)]}},
        "action_order": ["original-id"],
        "conditions": [{"name": "준비", "cond_type": "variable", "var_name": "ok",
                        "var_operator": "==", "var_value": 1, "trigger_mode": "always",
                        "search_regions": None}],
        "cycles": [{"name": "작업", "loop_mode": "once", "loop_count": 1,
                    "loop_duration": 60, "loop_duration_unit": "s", "actions": [
            {"type": "trigger", "cond_index": 0, "timeout": 5, "timeout_unit": "s",
             "after_trigger": "sequence", "not_detected_action": "skip",
             "remote_alert_on_trigger": True,
             "sequence_tasks": [{"target_type": "action", "target_id": "original-id",
                                  "loop_mode": "count", "loop_val": 1}]},
            {"action_id": "original-id", "interval": 0, "interval_unit": "s",
             "interval_mode": "fixed", "loop_mode": "once", "loop_count": 1},
            {"type": "trigger_end"},
        ]}],
        "global_sequence": [{"type": "cycle", "cycle_index": 0}],
        "global_loop_mode": "infinite", "global_loop_count": 1,
        "global_loop_duration": 60, "global_loop_duration_unit": "s",
        "variables": {}, "variable_initial": {}, "current_cycle_idx": 0,
    }

    text = script_format.generate_script(state)
    out = script_format.parse_script(text)
    trigger = out["cycles"][0]["actions"][0]
    target_id = trigger["sequence_tasks"][0]["target_id"]
    # v2는 작업 목록의 대상을 이름으로 적는다(내부 id·Base64 없음) - 다시 읽으면 같은 액션을 가리킨다.
    assert 'tasks [action "실행대상"]' in text and "tasks=" not in text
    assert target_id in out["actions"]
    assert out["actions"][target_id]["name"] == "실행대상"
    assert out["cycles"][0]["actions"][1]["action_id"] == target_id
    assert trigger["remote_alert_on_trigger"] is True


def test_탭은_들여쓰기에서_네칸으로_계산하고_문자열_안에서는_보존한다():
    src = 'cycle "탭":\n\tlaunch "경로\t이름" "C:\\\\Tools\\\\app.exe"\nsequence:\n\trun cycle "탭"\n'
    out = script_format.parse_script(src)
    action = next(iter(out["actions"].values()))
    assert action["name"] == "경로\t이름"
    assert out["cycles"][0]["actions"][0]["action_id"] == action["id"]
    assert out["global_sequence"][0]["cycle_index"] == 0


def test_탭과_스페이스를_섞은_들여쓰기도_고정된_열로_해석한다():
    src = 'cycle "혼합":\n\t  click "버튼" at (1, 2)\nsequence:\n    run cycle "혼합"\n'
    out = script_format.parse_script(src)
    assert len(out["cycles"][0]["actions"]) == 1


def test_화면에_안보이는_창바인딩과_전체실행_대기설정도_왕복한다():
    state = {
        "actions": {}, "action_order": [], "conditions": [],
        "cycles": [{
            "name": "대기", "loop_mode": "once", "loop_count": 1,
            "loop_duration": 60, "loop_duration_unit": "s", "actions": [],
            "window_binding": {
                "enabled": False, "title_pattern": "이전 창", "process_name": "old.exe",
                "align_enabled": False, "align_x": 0, "align_y": 0,
                "align_width": 1280, "align_height": 720,
            },
        }],
        "global_sequence": [{
            "type": "cycle", "cycle_index": 0,
            "loop_mode": "once", "loop_count": 1,
            "loop_duration": 60, "loop_duration_unit": "s",
            "interval_mode": "random", "interval": 0,
            "interval_unit": "s", "interval_min": 250,
            "interval_min_unit": "ms", "interval_max": 2,
            "interval_max_unit": "s",
        }],
        "global_loop_mode": "infinite", "global_loop_count": 1,
        "global_loop_duration": 60, "global_loop_duration_unit": "s",
        "variables": {}, "variable_initial": {}, "current_cycle_idx": 0,
    }

    text = script_format.generate_script(state)
    out = script_format.parse_script(text)

    assert out["cycles"][0]["window_binding"] == state["cycles"][0]["window_binding"]
    assert out["global_sequence"][0] == state["global_sequence"][0]
    # v2: 실행 순서 항목의 무작위 대기도 본문에 보인다(예전에는 숨은 preserve=에만 있었다).
    run_line = next(line for line in text.splitlines() if "run cycle" in line)
    assert "wait random min=250ms max=2s" in run_line
    # 꺼 둔 창 바인딩의 기억값은 실행과 무관하므로 meta로 남는다.
    assert 'meta cycle "대기" {"window_binding"' in text


def test_보이는_사이클옵션을_지우면_preserve가_되살리지_않는다():
    state = {
        "actions": {}, "action_order": [], "conditions": [],
        "cycles": [{
            "name": "작업", "loop_mode": "once", "loop_count": 1,
            "loop_duration": 60, "loop_duration_unit": "s", "actions": [],
            "window_binding": {"enabled": True, "title_pattern": "메모장",
                               "process_name": "notepad.exe", "align_enabled": False},
        }],
        "global_sequence": [{
            "type": "cycle", "cycle_index": 0, "loop_mode": "count", "loop_count": 3,
            "loop_duration": 60, "loop_duration_unit": "s",
            "interval_mode": "fixed", "interval": 2, "interval_unit": "s",
        }],
        "global_loop_mode": "infinite", "global_loop_count": 1,
        "global_loop_duration": 60, "global_loop_duration_unit": "s",
        "variables": {}, "variable_initial": {}, "current_cycle_idx": 0,
    }
    text = script_format.generate_script(state)
    text = text.replace(' window="메모장" process="notepad.exe"', '')
    text = text.replace(' repeat 3 wait 2s', '')

    out = script_format.parse_script(text)

    assert "window_binding" not in out["cycles"][0]
    run = out["global_sequence"][0]
    assert run["loop_mode"] == "once"
    assert run["interval"] == 0 and run["interval_mode"] == "fixed"


def test_시간과_신호조건의_고급상태와_확인주기_단위가_왕복한다():
    conditions = [
        {
            "name": "예약", "cond_type": "time", "trigger_mode": "appear",
            "search_regions": None, "time_mode": "once", "scheduled_date": "2026-08-06",
            "scheduled_time": "10:20:30", "sync_url": "https://time.example/api",
            "poll_interval": 500, "poll_interval_unit": "ms",
            "future_option": {"kept": True},
        },
        {
            "name": "완료신호", "cond_type": "signal", "trigger_mode": "disappear",
            "signal_name": "job-done", "signal_expect": "any",
            "poll_interval": 2, "poll_interval_unit": "s",
        },
    ]
    state = {
        "actions": {}, "action_order": [], "conditions": conditions, "cycles": [],
        "global_sequence": [], "global_loop_mode": "infinite", "global_loop_count": 1,
        "global_loop_duration": 60, "global_loop_duration_unit": "s",
        "variables": {}, "variable_initial": {}, "current_cycle_idx": 0,
    }

    text = script_format.generate_script(state)
    out = script_format.parse_script(text)

    assert out["conditions"] == conditions
    assert 'trigger_mode=appear' in text and 'trigger_mode=disappear' in text


def test_AI판단_조건은_질문과_두선택지를_왕복한다():
    src = 'condition "승인판단" agent "이 항목을 승인할까요?" choices ["승인" "거절"]\n'
    first = script_format.parse_script(src)
    cond = first["conditions"][0]
    assert cond["cond_type"] == "agent"
    assert cond["agent_prompt"] == "이 항목을 승인할까요?"
    assert cond["agent_choices"] == ["승인", "거절"]
    second = script_format.parse_script(script_format.generate_script(first))
    assert second["conditions"][0]["agent_choices"] == ["승인", "거절"]


def test_AI판단_조건은_필요한_화면영역도_왕복한다():
    src = (
        'condition "화면판단" agent "완료 버튼이 보이나요?" '
        'choices ["보임" "안 보임"] regions [(100, 200, 500, 420)]\n'
    )
    first = script_format.parse_script(src)
    assert first["conditions"][0]["search_regions"] == [[100, 200, 500, 420]]
    generated = script_format.generate_script(first)
    assert 'regions [(100, 200, 500, 420)]' in generated
    second = script_format.parse_script(generated)
    assert second["conditions"][0]["search_regions"] == [[100, 200, 500, 420]]


def test_따옴표_이스케이프_이전에_저장한_ams도_계속_열린다():
    """이스케이프를 넣기 전 버전이 내보낸 파일은 검색어에 따옴표가 있으면 짝이 안 맞게
    적혀 있다(texts ["체력"물약"]). 그런 줄 하나 때문에 **파일 전체가 안 열리면** 사용자는
    예전에 만든 매크로를 통째로 잃는다. 내용이 잘리더라도 열리기는 해야 한다."""
    옛파일 = (
        'condition "물약조건" text texts ["체력"물약"]\n'
        'cycle "사냥":\n'
        '    click "공격" at (10, 20)\n'
    )
    out = script_format.parse_script(옛파일)
    assert len(out["conditions"]) == 1
    assert out["conditions"][0]["name"] == "물약조건"
    assert len(out["cycles"]) == 1 and out["cycles"][0]["name"] == "사냥"


def test_이름이_겹치는_조건이_있어도_내보낸_스크립트를_다시_읽는다():
    """조건 이름에는 중복 방지가 없다(액션·사이클과 달리 그대로 저장된다). 겹치면
    내보낼 때 " (2)"를 붙여 구분하는데, 그 이름이 **다른 조건의 진짜 이름**과 겹치면
    내보내기는 되고 다시 읽기만 막힌다 - 스크립트 모드에서 안 열리는 .ams가 된다.
    한 번 왕복하면 "(2)" 이름이 진짜 이름으로 굳으므로 평범한 사용에서도 도달한다."""
    for 이름들 in (["체력", "체력 (2)", "체력"],
                   ["체력", "체력", "체력 (2)"],
                   ["체력 (2)", "체력", "체력"],
                   ["체력", "체력", "체력", "체력 (3)"]):
        state = {
            "actions": {}, "action_order": [],
            "cycles": [{"name": "사냥", "actions": []}],
            "conditions": [{"cond_type": "text", "name": n, "texts": ["x"],
                            "match_mode": "any", "search_regions": None} for n in 이름들],
            "global_sequence": [], "global_loop_mode": "count", "global_loop_count": 1,
            "variables": {}, "variable_initial": {}, "current_cycle_idx": 0,
        }
        나온이름 = script_format._resolve_condition_names(state["conditions"])
        assert len(set(나온이름)) == len(나온이름), f"{이름들} -> {나온이름} (겹침)"
        out = script_format.parse_script(script_format.generate_script(state))
        assert len(out["conditions"]) == len(이름들), 이름들


def test_검색어에_대괄호가_있어도_왕복한다():
    """`[`나 `]`가 든 검색어(예: "HP[100]")는 대괄호 묶음을 끊어버려서, 예전에는
    조건 목록이 통째로 사라지거나 파일이 안 열렸다."""
    for 검색어 in ("HP[100]", "HP]", "[시작", "가]나[다"):
        state = script_format.parse_script(
            'condition "체력" text texts [' + script_format._q(검색어) + ']\n')
        assert state["conditions"][0]["texts"] == [검색어], 검색어
        다시 = script_format.parse_script(script_format.generate_script(state))
        assert 다시["conditions"][0]["texts"] == [검색어], 검색어


def test_변수_사칙연산과_복합수식이_스크립트에서_왕복한다():
    src = '''
variable "위력" value=120 initial=120
variable "에너지" value=40 initial=40
variable "효율" value=0 initial=0
condition "계산할때" variable 위력 > 0

cycle "계산":
    var 위력 *= 1.5
    var 에너지 /= 2
    var 효율 := (${위력} * 100) / max(${에너지}, 1)
    when "계산할때" after=variable_edit var=효율 var_expr="현재값 + sqrt(${위력})":
        var 효율 %= 7

sequence:
    run cycle "계산"
'''
    first, text, second = _roundtrip(src)
    first_steps = first["cycles"][0]["actions"]
    second_steps = second["cycles"][0]["actions"]
    assert [step.get("var_edit_operator") for step in first_steps if step.get("type") == "variable_edit"] == ["*", "/", "expr", "%"]
    assert first_steps == second_steps
    assert 'var 효율 := (${위력} * 100) / max(${에너지}, 1)' in text
    assert 'var_expr="현재값 + sqrt(${위력})"' in text


# ── 저장했다 여는 것만으로 값이 바뀌지 않는가 ──────────────────────────
#
# **실측으로 잡은 데이터 손상.** `%g`의 기본 유효숫자 6자리로 변수를 내보내고 있어서,
# 저장했다 다시 열면 99999.99가 100000이 되고 1234567.891이 1234570이 됐다. 조용히
# 일어나므로 사용자는 엉뚱한 금액이 입력된 뒤에야 알게 된다.

def _variable_state(variables, initial=None):
    return {
        "actions": {}, "cycles": [{"name": "c", "actions": []}], "conditions": [],
        "global_sequence": [{"type": "cycle", "cycle_index": 0}],
        "variables": dict(variables), "variable_initial": dict(initial or {}),
        "global_loop_mode": "infinite",
    }


def test_변수_숫자가_왕복에서_바뀌지_않는다():
    values = {"가격": 99999.99, "큰금액": 1234567.891, "정밀": 0.123456789,
              "개수": 3.0, "잔돈": 12340.75}
    _first, text, second = _roundtrip(
        script_format.generate_script(_variable_state(values), assets_dir=None))
    for name, want in values.items():
        assert second["variables"][name] == want, (
            f"{name}: {want!r} -> {second['variables'][name]!r} (저장만 했는데 값이 바뀌었다)")
    assert "e+" not in text, "지수 표기로 나가면 다시 읽을 때 정밀도가 깨진다"


def test_변수_초기값도_그대로_왕복한다():
    _first, _text, second = _roundtrip(script_format.generate_script(
        _variable_state({"가격": 1.0}, {"가격": 12340.75}), assets_dir=None))
    assert second["variable_initial"]["가격"] == 12340.75


def test_2진_소수_찌꺼기는_파일에도_안_적힌다():
    """값을 그대로 살리겠다고 repr()을 쓰면 0.1+0.2가 "0.30000000000000004"로 적힌다.
    엔진이 화면에 보여주는 규칙과 같아야 한다(MacroEngine.format_variable_value)."""
    _first, text, second = _roundtrip(script_format.generate_script(
        _variable_state({"합": 0.1 + 0.2}), assets_dir=None))
    assert "0.30000000000000004" not in text, text
    assert second["variables"]["합"] == 0.3


def test_글자_변수는_text로_적히고_그대로_돌아온다():
    """capture·text_edit·file read·command·browser read가 모두 글자를 담고,
    `cycle ... each=`가 도는 목록도 글자다. 숫자 전용이면 그 매크로들이 저장되지 않는다."""
    values = {"주문번호": "A-1234", "목록": "가\n나", "따옴표": 'say "hi"'}
    _first, text, second = _roundtrip(script_format.generate_script(
        _variable_state(values, {"주문번호": ""}), assets_dir=None))
    assert 'text="A-1234"' in text, text
    for name, want in values.items():
        assert second["variables"][name] == want, name
    assert second["variable_initial"]["주문번호"] == ""


# ── 🖐 "내가 마우스를 잡으면 멈추기"가 .ams 왕복에서 사라지던 것 ──────────────
#
# 형제 설정 둘(hide_overlay, use_antiban)은 처음부터 스크립트에 실려 있었는데
# 이것만 빠져 있었다 - 나중에 추가되면서 이 파일을 같이 안 고친 것이다.
# 도움말은 "이 설정은 매크로 파일에 함께 저장됩니다"라고 약속하고, 이 모듈의
# 첫 주석은 "내보내고 고쳐서 다시 읽는 것은 **언제나 안전한** 왕복"이라고 적어뒀다.
# 둘 다 .ams에서는 사실이 아니었다: 켜둔 채 내보냈다 다시 읽으면 꺼져 있었다.
def _state(**overrides):
    base = {
        "actions": {}, "action_order": [], "conditions": [], "global_sequence": [],
        "cycles": [{"name": "사이클", "actions": []}],
        "variables": {}, "variable_initial": {}, "current_cycle_idx": 0,
        "hide_overlay": False, "use_antiban": True,
    }
    base.update(overrides)
    return base


def test_마우스_잡으면_정지_설정이_왕복에서_안_사라진다():
    for flag in (True, False):
        text = script_format.generate_script(_state(stop_on_user_input=flag), assets_dir=None)
        back = script_format.parse_script(text, assets_dir=None)
        assert back.get("stop_on_user_input") == flag, \
            f"켠 값 {flag}이 왕복 후 {back.get('stop_on_user_input')!r}가 됐습니다"


def test_형제_설정_셋이_같이_실린다():
    """하나만 빠져 있으면 다음에 또 같은 일이 난다. 셋을 한 줄에서 함께 확인한다."""
    text = script_format.generate_script(
        _state(hide_overlay=True, use_antiban=False, stop_on_user_input=True),
        assets_dir=None)
    state_line = next(l for l in text.splitlines() if l.startswith("settings "))
    for key in ("hide_overlay", "use_antiban", "stop_on_user_input"):
        assert f"{key}=" in state_line, f"{key}가 settings 줄에 없습니다: {state_line[:120]}"
    back = script_format.parse_script(text, assets_dir=None)
    assert (back["hide_overlay"], back["use_antiban"], back["stop_on_user_input"]) == \
        (True, False, True)


def test_이_설정을_모르던_옛_ams도_그대로_열린다():
    """예전에 내보낸 파일에는 이 항목이 없다. 없으면 꺼진 것으로 본다."""
    old = 'state hide_overlay=false use_antiban=true current_cycle=0\n\ncycle "사이클":\n'
    back = script_format.parse_script(old, assets_dir=None)
    assert back.get("stop_on_user_input") is False
