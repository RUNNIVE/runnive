# SPDX-FileCopyrightText: 2026 ORNel
# SPDX-License-Identifier: GPL-3.0-only
"""처음 쓰는 사람 시험(2026-11-08)에서 나온 헷갈림을 고친 것들.

이 프로그램을 모르는 사람이 'example.com에서 링크가 있으면 눌러 제목을 읽고, 없으면 알림, 3번 반복'을 만들며
망설인 곳을 적게 했다. 지키는 것:
  - 🧪 검사: 돌리지 않고 흔한 실수를 찾는 단추가 실행 칸에 있다(도움말이 말하던 '스크립트 모드의 검사' 단추는 없었다)
  - 트리거에서만 부르는 액션을 '안 쓴다'고 잘못 알리지 않는다
  - 사이클 스텝 번호가 건너뛰지 않는다(트리거 끝 같은 구조용 칸을 세지 않는다)
  - 🔔 알림의 📱가 연결 안 돼 있으면 창에서 바로 알리고 연결하러 간다
  - 변수 조건에 ${이름}으로 적어도 이름만 쓴다
  - '사이클 빠져나가기'는 남은 반복도 건너뛴다는 것을 말한다
  - 새 웹 단계는 실패하면 멈춘다
"""
import os
import re
import subprocess

import script_format

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
HTML = open(os.path.join(ROOT, "frontend", "index.html"), encoding="utf-8").read()
JS = open(os.path.join(ROOT, "frontend", "main.js"), encoding="utf-8").read()


def _method(name):
    start = JS.index(f"    {name}(")
    return JS[start:JS.index("\n    }\n", start) + 6].strip()


def test_검사_단추가_실행_칸에_있고_서버가_흔한_실수를_찾는다(monkeypatch):
    assert 'onclick="api.checkMacro()"' in HTML
    import backend.server as server
    from macro_core import MacroEngine
    monkeypatch.setattr(server, "engine", MacroEngine())
    server.engine.actions = {"a": {"id": "a", "name": "아무도 안 씀", "type": "key_down", "key": "x", "coords": [(0, 0)]}}
    server.engine.action_order = ["a"]
    monkeypatch.setattr(server, "_cached_script_source", lambda: None)
    res = server.check_macro()
    assert res["status"] == "ok" and any("아무도 안 씀" in w for w in res["warnings"]), res


def test_트리거에서만_부르는_액션은_쓰는_것이다():
    state = {
        "actions": {"a": {"id": "a", "name": "링크 없음 알림", "type": "notify", "message": "없음"},
                    "b": {"id": "b", "name": "엔터", "type": "key_down", "key": "enter"}},
        "cycles": [{"name": "사이클 1", "actions": [
            {"type": "trigger", "condition_index": 0, "after_trigger": "resume", "target_type": "action",
             "action_id": "a"},
            {"type": "trigger_end"},
            {"action_id": "b"}]}],
        "conditions": [{"name": "링크 없음", "cond_type": "variable", "var_name": "링크있음", "operator": "==", "value": "0"}],
        "global_sequence": [{"type": "cycle", "cycle_index": 0}], "variables": {}, "variable_initial": {},
    }
    warnings = script_format.check_state(state)
    assert not any("링크 없음 알림" in w for w in warnings), warnings


def test_스텝_번호는_보이는_줄로_센다():
    script = ("const o = {" + _method("stepDisplayNumbers") + "};"
              "console.log(JSON.stringify(o.stepDisplayNumbers([{action_id:'a'},{type:'trigger'},{type:'trigger_end'},"
              "{action_id:'b'},{type:'record_group_start'},{action_id:'c'},{type:'record_group_end'}])));")
    out = subprocess.run(["node", "-e", script], capture_output=True, text=True, encoding="utf-8", stdin=subprocess.DEVNULL, timeout=30)
    assert out.stdout.strip() == "[1,2,2,3,3,4,4]", out.stderr
    assert JS.count('<span class="step-no">${shownNo[idx]}</span>') == 3   # 사이클 탭 3곳
    # 홈의 넣은 순서(한 목록)는 frontend/onelist.js가 같은 함수로 번호를 매긴다
    onelist = open(os.path.join(ROOT, "frontend", "onelist.js"), encoding="utf-8").read()
    assert "d.stepDisplayNumbers(raw)" in onelist and "no: shownNo[rawIndex]" in onelist
    assert '<span class="step-no">${idx + 1}</span>' not in JS
    assert "(${shownNo[i]}번째 액션)" in JS


def test_알림의_원격_보내기가_연결_안_돼_있으면_창에서_알린다():
    assert 'id="nt-remote-status"' in HTML and 'onclick="api.openRemoteNotifySetup()"' in HTML
    assert "this._refreshNotifyRemoteStatus();" in _method("openNotifyModal")
    setup = _method("async openRemoteNotifySetup")
    assert "enable_remote_notify: true" in setup and "this.openSettings('notify')" in setup


def test_변수_조건은_달러_괄호를_벗긴다():
    line = next(l for l in JS.splitlines() if "body.var_name = document.getElementById('cond-var-name')" in l)
    regex = re.search(r"replace\((/.*/), '\$1'\)", line).group(1)
    out = subprocess.run(["node", "-e", f"const re = {regex}; console.log(['${{ 횟수 }}', '횟수', '${{a}}b'].map(s => s.replace(re, '$1')).join('|'))"],
                         capture_output=True, text=True, encoding="utf-8", stdin=subprocess.DEVNULL, timeout=30)
    assert out.stdout.strip() == "횟수|횟수|${a}b", out.stderr


def test_사이클_빠져나가기는_남은_반복도_건너뛴다고_말한다():
    assert HTML.count('<option value="break_cycle">이 사이클 빠져나가기 (남은 반복도 건너뜀)</option>') == 6   # 그다음 4곳 + 작업 목록을 마친 뒤 + 갈림길 '아니면'의 실행한 뒤
    assert "지금 사이클 빠져나가기" not in HTML


def test_새_웹_단계는_실패하면_멈춘다():
    assert "set('br-on-error', action ? (action.on_error || 'continue') : 'stop');" in _method("openBrowserModal")


def test_액션_하나_실행한_뒤_이_사이클_빠져나가기():
    # '알림 보내고 → 이 사이클 빠져나가기'를 사이클 트리거 하나로 - 예전엔 같은 조건의 트리거를 두 개 겹쳐야 했다.
    import pytest
    import backend.server as server
    from macro_core import MacroEngine, CycleBreakException
    e = MacroEngine()
    warned = []
    e._warn_step = lambda *a, **k: warned.append(a[0])
    cfg = {"sequence_tasks": [], "after_sequence": "break_cycle"}
    e._active_cycle_depth = 1
    with pytest.raises(CycleBreakException):
        e._apply_trigger_directive(cfg, "sequence")
    e._active_cycle_depth = 0
    e._apply_trigger_directive(cfg, "sequence")          # 끊을 사이클이 없으면 건너뛰고 알린다
    assert warned
    assert "break_cycle" in script_format._AFTER_SEQ_CHOICES
    # 사이클 트리거 창에만 있다 - 전체 실행의 트리거는 끊을 사이클이 없어 서버가 받지 않는다
    block = HTML[HTML.index('id="trigger-sequence-after"'):]
    assert '<option value="break_cycle">' in block[:block.index("</select>")]
    glob = HTML[HTML.index('id="trigger-block-after-sequence"'):]
    assert 'value="break_cycle"' not in glob[:glob.index("</select>")]
    assert server.CYCLE_AFTER_SEQUENCE == ("resume", "break_cycle", "stop")
    bad = server.CycleTriggerEditRequest(cycle_index=0, step_index=0, after_trigger="sequence",
                                         not_detected_action="skip", timeout=0, after_sequence="엉뚱")
    assert server._cycle_trigger_settings_error(bad)["status"] == "error"
    step = {}
    server._apply_cycle_trigger_settings(step, server.CycleTriggerEditRequest(
        cycle_index=0, step_index=0, after_trigger="sequence", not_detected_action="skip", timeout=0,
        after_sequence="break_cycle"))
    assert step["after_sequence"] == "break_cycle"
    assert "body.after_sequence = document.getElementById('trigger-sequence-after')" in JS


def test_간단_모드_조건_추가_창이_열린다():
    # 닫기 단추를 찾지 못해 오류로 멈추면 창이 안 뜬다 - 창 안의 단추가 실제로 있는지까지 맞대어 본다.
    body = _method("openSimpleTriggerPicker")
    assert "querySelector('.btn-outline')" not in body and "querySelector('.modal-x')" in body
    modal = HTML[HTML.index('id="global-cycle-modal"'):]
    assert 'class="modal-x"' in modal[:1500]
