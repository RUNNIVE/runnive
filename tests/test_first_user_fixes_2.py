# SPDX-FileCopyrightText: 2026 ORNel
# SPDX-License-Identifier: GPL-3.0-only
"""처음 쓰는 사람 시험 2(2026-11-08): '매일 아침 9시에 메모장을 열어 날짜와 출근 체크를 적고 저장'을 만들며 망설인 곳.

지키는 것:
  - 간단 모드의 '＋ 조건 추가'가 열린다(없어진 단추를 찾다 오류로 멈추던 것)
  - ⏰ 시간 조건으로 새로 만드는 기다리기는 그 시각까지 기다린다(최대 대기 0, 지나면 건너뛰기) - 0이어도 겁주지 않는다
  - 그 시각에 저절로 하려면 무엇이 필요한지 조건 창에 적혀 있고, 설정 이름이 '저절로 시작'처럼 오해되지 않는다
  - Ctrl+S가 목록에 'Ctrl+S'로 보인다
  - 리허설: 시간 조건을 한국어로, 아직 값이 빈 변수는 ${이름} 그대로(빈칸으로 보이지 않게)
  - 이름 없는 액션을 지울 때 무엇을 지우는지 보인다
  - 상태 줄에 '글로벌 설정 저장됨' 같은 말을 쓰지 않는다
"""
import os
import subprocess

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
HTML = open(os.path.join(ROOT, "frontend", "index.html"), encoding="utf-8").read()
JS = open(os.path.join(ROOT, "frontend", "main.js"), encoding="utf-8").read()
SERVER = open(os.path.join(ROOT, "backend", "server.py"), encoding="utf-8").read()


def _method(name):
    start = JS.index(f"    {name}(")
    return JS[start:JS.index("\n    }\n", start) + 6].strip()


def test_시간_조건_기다리기는_그_시각까지():
    body = _method("selectPickerCondition")
    assert "this._isTimeCondition(idx)" in body and "timeout.value = 0" in body and "nd.value = 'skip'" in body
    confirm = _method("async confirmEndlessWait")
    assert "this._isTimeCondition(condIndex)) return true" in confirm
    assert "this.confirmEndlessWait(timeout, notDetected, this._pickerValue('trigger'))" in JS
    assert "this._pickerValue('trigger-block')))" in JS


def test_저절로_하려면_필요한_것을_알린다():
    assert 'id="cond-time-run-help"' in HTML and '<span class="ui-icon ui-icon-play" aria-hidden="true"></span> 매크로 시작' in HTML[HTML.index('id="cond-time-run-help"'):][:500]
    assert "자동으로 시작하기" not in HTML and "자동으로 시작하기" not in JS


def test_조합키는_Ctrl_S로_보인다():
    start = JS.index("    static keyComboLabel(")
    body = JS[start:JS.index("\n    }\n", start) + 6].strip().replace("static ", "", 1)
    script = "const o = {" + body + "};" \
             "console.log([o.keyComboLabel('s', ['ctrl']), o.keyComboLabel('enter'), o.keyComboLabel('a', ['ctrl', 'shift']), o.keyComboLabel('f5', [])].join('|'))"
    out = subprocess.run(["node", "-e", script], capture_output=True, text=True, encoding="utf-8", stdin=subprocess.DEVNULL, timeout=30)
    assert out.stdout.strip() == "Ctrl+S|Enter|Ctrl+Shift+A|F5", out.stderr
    assert "ApiClient.keyComboLabel(action.key, action.modifiers)" in _method("describeAction")


def test_리허설은_시간_조건을_한국어로_빈_변수는_그대로():
    from macro_core import MacroEngine
    e = MacroEngine()
    desc = e._describe_condition_for_dry_run(
        {"cond_type": "time", "time_mode": "daily", "scheduled_time": "09:00:00", "name": "아침 9시"})
    assert desc == "⏰ 시간 조건: 매일 09:00:00 — 아침 9시"
    e.variables = {"오늘날짜": "", "이름": "민우"}
    line = e._describe_action_for_dry_run({"type": "paste", "text": "${오늘날짜} 출근 체크 ${이름}"})
    assert '"${오늘날짜} 출근 체크 민우"' in line and "실행할 때 값을 입력합니다" in line
    e.variables = {"오늘날짜": "2026-11-08"}
    assert "실행 때 값이" not in e._describe_action_for_dry_run({"type": "paste", "text": "${오늘날짜}"})


def test_이름_없는_액션을_지울_때_무엇인지_보인다():
    body = _method("async deleteAction")
    assert "this.describeAction(act)" in body


def test_상태_줄은_쉬운_말로():
    assert "글로벌 설정 저장됨" not in SERVER and "글로벌 실행 시퀀스 저장됨" not in SERVER
    assert 'broadcast_status("실행 설정을 저장했습니다")' in SERVER


def test_간단_모드_조건_추가는_창을_연다():
    body = _method("openSimpleTriggerPicker")
    assert "querySelector('.btn-outline')" not in body


def test_도움말이_없는_단추를_가리키지_않는다():
    assert '상단 바의 "📜 스크립트 모드" 토글로 전환합니다' not in HTML
    assert "다음 다음" not in HTML and "다음 다음" not in JS
