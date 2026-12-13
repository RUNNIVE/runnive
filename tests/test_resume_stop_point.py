# SPDX-FileCopyrightText: 2026 ORNel
# SPDX-License-Identifier: GPL-3.0-only
"""⏯ 중단 지점부터 이어서 — 정확히 멈춘 곳부터, 그 매크로에서만.

예전엔 "전체 실행의 몇 번째 사이클"만 기억했다. 그래서:
  - 200행 중 87행에서 멈추고 이어 하면 1~86행을 **또 입력**했다(목록 반복이 0번부터).
  - 다른 매크로를 열고 '이어서'를 누르면 그 매크로의 앞 단계를 건너뛰고 남의 변수로 돌았다.
  - 변수 복원이 방금 넣은 실행 입력값을 덮었다.

지키는 것:
  - 목록·횟수 반복은 멈춘 바퀴부터 다시 한다(멈춘 바퀴는 처음부터). 끝낸 바퀴는 다시 하지 않는다.
  - 다른 매크로를 열었거나 구조를 고쳤으면 그 자리를 쓰지 않는다('이어서'를 눌러도 시작하지 않는다).
    변수 값만 바꾼 것은 괜찮다.
  - 이번 실행의 입력값은 복원된 변수보다 이긴다.
"""
import json
import os
import tempfile

import pytest

import script_format
from macro_core import MacroEngine
from tests.test_typed_judgment import _wait

SCRIPT = '''version 2
input "파일" type=text default="5월.xlsx"
variable "목록" text=""
variable "항목" text=""
variable "파일" text=""
cycle "입력" each="목록" as="항목":
    paste "넣기" text "${항목}"
sequence repeat 1:
    run cycle "입력"
'''


def _engine(stop_after=None):
    folder = tempfile.mkdtemp(prefix="ornel_resume_")
    data = script_format.parse_script(SCRIPT, assets_dir=folder)
    path = os.path.join(folder, "입력.json")
    with open(path, "w", encoding="utf-8") as handle:
        json.dump(data, handle, ensure_ascii=False)
    eng = MacroEngine()
    eng.update_status = lambda m: None
    assert eng.load_from_file(path)
    eng.macro_name = "입력"
    eng.variables["목록"] = "1행\n2행\n3행\n4행\n5행"
    seen = []

    def run(action):
        seen.append((eng.variables.get("항목"), eng.variables.get("파일")))
        if stop_after is not None and len(seen) == stop_after:
            eng.is_running = False                      # F10을 누른 것과 같다
    eng._execute_single_action = run
    return eng, seen


def _run(eng, **kw):
    assert eng.start_macro(**kw)
    _wait(lambda: not eng.is_running)
    # 엔진은 '멈춤'을 먼저 표시하고 그다음에 멈춘 자리를 적고 정리한다 - 실행 스레드가 끝날 때까지 기다린다.
    eng.macro_thread.join(timeout=5)
    assert not eng.macro_thread.is_alive()


def test_목록_반복은_멈춘_항목부터_이어_간다():
    eng, seen = _engine(stop_after=3)
    _run(eng)
    assert [s[0] for s in seen] == ["1행", "2행", "3행"]
    point = eng.valid_stop_point()
    assert point["cycle_run_count"] == 2 and "3/5번째 항목부터" in point["label"]
    seen.clear()
    eng._execute_single_action = lambda action: seen.append((eng.variables.get("항목"), None))
    _run(eng, resume_from_stop=True, restore_variables=True)
    assert [s[0] for s in seen] == ["3행", "4행", "5행"]            # 1·2행을 또 넣지 않는다


def test_다른_매크로를_열었거나_구조를_고치면_이어서_하지_않는다():
    eng, _seen = _engine(stop_after=2)
    _run(eng)
    assert eng.valid_stop_point() is not None
    eng.variables["목록"] = "다른 값"                                # 값만 바꾼 것은 괜찮다
    assert eng.valid_stop_point() is not None
    eng.macro_name = "다른 매크로"
    assert eng.valid_stop_point() is None
    assert eng.start_macro(resume_from_stop=True) is False           # 몰래 처음부터 돌지 않는다
    assert not eng.is_running and eng.last_stop_point is None


def test_구조를_고치면_자리를_버린다():
    eng, _seen = _engine(stop_after=2)
    _run(eng)
    eng.cycles[0]["name"] = "고친 이름"
    assert eng.valid_stop_point() is None


def test_복원해도_이번_실행_입력값이_이긴다():
    eng, seen = _engine(stop_after=2)
    _run(eng, run_inputs={"파일": "5월.xlsx"})
    seen.clear()
    eng._execute_single_action = lambda action: seen.append((eng.variables.get("항목"), eng.variables.get("파일")))
    _run(eng, resume_from_stop=True, restore_variables=True, run_inputs={"파일": "6월.xlsx"})
    assert seen and all(f == "6월.xlsx" for _item, f in seen)
    assert seen[0][0] == "2행"


SCRIPT_SEND = '''version 2
variable "목록" text=""
variable "항목" text=""
cycle "보내기" each="목록" as="항목":
    paste "넣기" text "${항목}"
    paste "보내기" text "보냄"
    paste "확인" text "확인"
sequence repeat 1:
    run cycle "보내기"
'''


def _send_engine(stop_at):
    """stop_at번째 단계를 실행하다 멈춘다(그 단계 이름으로) - '보내기' 뒤 '확인'에서 멈춘 장면."""
    folder = tempfile.mkdtemp(prefix="ornel_resume_step_")
    data = script_format.parse_script(SCRIPT_SEND, assets_dir=folder)
    path = os.path.join(folder, "보내기.json")
    with open(path, "w", encoding="utf-8") as handle:
        json.dump(data, handle, ensure_ascii=False)
    eng = MacroEngine()
    eng.update_status = lambda m: None
    assert eng.load_from_file(path)
    eng.macro_name = "보내기"
    eng.variables["목록"] = "1행\n2행\n3행"
    seen = []

    def run(action):
        seen.append((eng.variables.get("항목"), action.get("name")))
        if stop_at is not None and seen[-1] == stop_at:
            eng.is_running = False
    eng._execute_single_action = run
    return eng, seen


def test_멈춘_단계부터_이어_가면_그_행을_다시_보내지_않는다():
    """4차 점검 A4: 2행 '보내기' 뒤 '확인'에서 멈췄을 때 '멈춘 단계부터'는 2행 '확인'부터 한다."""
    eng, seen = _send_engine(stop_at=("2행", "확인"))
    _run(eng)
    point = eng.valid_stop_point()
    assert point["step_name"] == "확인" and point["cycle_row"] == 1
    assert "'확인' 액션에서 멈춤" in point["label"]
    seen.clear()
    eng._execute_single_action = lambda action: seen.append((eng.variables.get("항목"), action.get("name")))
    _run(eng, resume_from_stop=True, restore_variables=True, resume_at="step")
    assert seen[0] == ("2행", "확인"), seen
    assert ("2행", "보내기") not in seen, "이미 보낸 2행을 또 보냈다"
    assert seen[-1] == ("3행", "확인")


def test_다음_행부터와_행_처음부터():
    eng, seen = _send_engine(stop_at=("2행", "확인"))
    _run(eng)
    seen.clear()
    eng._execute_single_action = lambda action: seen.append((eng.variables.get("항목"), action.get("name")))
    _run(eng, resume_from_stop=True, restore_variables=True, resume_at="next")
    assert seen[0] == ("3행", "넣기"), seen

    eng2, seen2 = _send_engine(stop_at=("2행", "확인"))
    _run(eng2)
    seen2.clear()
    eng2._execute_single_action = lambda action: seen2.append((eng2.variables.get("항목"), action.get("name")))
    _run(eng2, resume_from_stop=True, restore_variables=True)       # 기본(row) = 옛 동작
    assert seen2[0] == ("2행", "넣기"), seen2
