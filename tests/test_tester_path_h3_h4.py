# SPDX-FileCopyrightText: 2026 ORNel
# SPDX-License-Identifier: GPL-3.0-only
"""테스터 경로 점검 H3·H4: 트리거 '최대 대기' 기본값 0(끝없이 기다림).

H3: 경고가 안 뜬 실행에서 '시간이 지나면 [다음 단계]'가 영원히 안 일어났다.
H4: 2일차에 클릭이 빗나가면 실패 화면이 아니라 끝없는 대기가 됐다(F10으로 세우면 실패 카드도 없다).

지키는 것:
  - 새로 만드는 기다리기는 최대 대기 30초, 시간이 지나면 정지(화면의 두 트리거 창, 화면 인식 클릭과 함께 만드는 대기).
  - 이미 저장된 트리거는 그대로(값이 없으면 엔진은 예전처럼 끝없이 기다린다).
  - 0으로 두고 '시간이 지나면' 동작을 고르면 저장 전에 묻고, 점검(check_state)도 알린다. '건너뛰기'+0은 알리지 않는다.
"""
import os

import pytest

import script_format
from tests.test_condition_library_delete import _server
from tests.test_undo_per_tab_http import _post

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def _state(step=None, seq_item=None):
    step = step or {}
    return {
        "cycles": [{"name": "주문", "actions": [dict({"type": "trigger", "cond_index": 0}, **step), {"type": "trigger_end"}]}],
        "conditions": [{"name": "경고 이미지", "cond_type": "image"}],
        "actions": {},
        "global_sequence": [{"type": "cycle", "index": 0}] + ([seq_item] if seq_item else []),
    }


def _endless(warnings):
    return [w for w in warnings if "최대 대기가 0" in w]


@pytest.mark.parametrize("step, warned", [
    ({"timeout": 0, "not_detected_action": "stop"}, True),
    ({"not_detected_action": "sequence"}, True),           # 값이 없으면 0과 같다
    ({"timeout": 0, "not_detected_action": "skip"}, False),
    ({"timeout": 0}, False),
    ({"timeout": 3, "not_detected_action": "stop"}, False),
])
def test_점검이_끝없이_기다리는_트리거를_알린다(step, warned):
    found = _endless(script_format.check_state(_state(step)))
    assert bool(found) == warned, found
    if warned:
        assert "경고 이미지" in found[0] and "주문" in found[0]


def test_조건분기는_기다리지_않으니_최대_대기_0을_알리지_않는다():
    """🔀 조건 분기(check_once)는 지금 한 번만 본다 - 화면은 저장 때 최대 대기를 0으로 둔다. 예전엔 🧪 검사가
    '끝없이 기다립니다'라고 잘못 알렸다(r9). AI 판단 조건은 기다리는 트리거로 돌지만, 최대 대기가 0이어도 답이 '아니오'면
    '아니면' 동작을 하므로(_execute_agent_checkpoint_trigger) 역시 알리지 않는다(2026-12-31)."""
    branch = {"timeout": 0, "not_detected_action": "stop", "check_once": True}
    assert not _endless(script_format.check_state(_state(branch)))
    agent = _state(branch)
    agent["conditions"][0]["cond_type"] = "agent"
    assert not _endless(script_format.check_state(agent))
    # .ams를 지나도(🧪 검사는 글로 내보냈다가 다시 읽어 본다) 같다
    text = script_format.generate_script(_state(branch))
    assert "check=once" in text
    assert not _endless(script_format.check_state(script_format.parse_script(text)))


def test_전체_실행_트리거도_보되_백그라운드_감시는_뺀다():
    fg = {"type": "trigger", "condition_index": 0, "timeout": 0, "not_detected_action": "stop"}
    assert _endless(script_format.check_state(_state(seq_item=fg)))
    bg = dict(fg, is_background=True)
    assert not _endless(script_format.check_state(_state(seq_item=bg)))


def test_찾아_클릭과_함께_만드는_대기는_30초_뒤_정지():
    srv = _server()
    res = _post(srv, "/api/action/create_find_click",
                {"cycle_index": 0, "target_type": "text", "texts": ["처리 완료"], "attach_trigger": True})
    assert res.get("status") == "created", res
    trigger = [s for s in srv.engine.cycles[0]["actions"] if s.get("type") == "trigger"][-1]
    assert trigger["timeout"] == srv.NEW_TRIGGER_TIMEOUT_SECONDS == 30
    assert trigger["timeout_unit"] == "s" and trigger["not_detected_action"] == "stop"


def test_화면의_새_트리거_기본값과_저장_전_확인():
    js = open(os.path.join(ROOT, "frontend", "main.js"), encoding="utf-8").read()
    assert "static NEW_TRIGGER_TIMEOUT_SECONDS = 30;" in js
    assert "this._fillCycleTriggerFields({ not_detected_action: 'stop', timeout: ApiClient.NEW_TRIGGER_TIMEOUT_SECONDS" in js
    assert "this._seqTriggerDraft.timeout = ApiClient.NEW_TRIGGER_TIMEOUT_SECONDS;" in js
    assert js.count("await this.confirmEndlessWait(") == 2
    html = open(os.path.join(ROOT, "frontend", "index.html"), encoding="utf-8").read()
    assert html.count("0이면 맞을 때까지 계속 대기합니다(새로 만들면 30초)") == 2
    assert "최대 대기 30초, 시간이 지나면 정지" in html
