# SPDX-FileCopyrightText: 2026 ORNel
# SPDX-License-Identifier: GPL-3.0-only
"""스크립트(AI가 만든 .ams)로 만든 변수도 '초기값'이 고정된다(2026-11-07 사용자 입장 디버깅).

`variable "합" value=0`처럼 시작값을 따로 적지 않으면 예전엔 시작값 기록이 비어 있었다. 변수 표는 기록이 없으면
지금 값을 초기값 칸에 보여 주므로, 한 번 돌리면 초기값과 현재값이 같이 6이 됐고, 그대로 저장하면 처음 값 0이
파일에서 영영 사라졌다. 도움말은 "초기값은 처음 만들 때 넣은 값으로 고정 표시"라고 약속한다.
"""
import tempfile

import script_format as sf
import script_v2_writer as w

ASSETS = tempfile.mkdtemp(prefix="ornel_var_start_")
DOC = 'variable "합" value=0\nvariable "이름" text="가"\ncycle "사이클 1":\n'


def test_시작값을_안_적으면_적은_값이_시작값이다():
    parsed = sf.parse_script(DOC, assets_dir=ASSETS)
    assert parsed["variable_initial"] == {"합": 0.0, "이름": "가"}


def test_돌린_뒤_저장해도_처음_값이_남는다():
    state = sf.parse_script(DOC, assets_dir=ASSETS)
    state["variables"]["합"] = 6.0                      # 한 번 돌린 뒤
    state["variables"]["이름"] = "나"
    text = sf.generate_script(state, assets_dir=ASSETS)
    assert 'variable "합" value=6 initial=0' in text
    assert 'variable "이름" text="나" initial_text="가"' in text
    back = sf.parse_script(text, assets_dir=ASSETS)
    assert back["variable_initial"] == {"합": 0.0, "이름": "가"} and back["variables"]["합"] == 6.0


def test_같으면_시작값을_적지_않는다():
    text = sf.generate_script(sf.parse_script(DOC, assets_dir=ASSETS), assets_dir=ASSETS)
    assert 'variable "합" value=0\n' in text and "initial=" not in text and "initial_text=" not in text


def test_시작값_기록이_없는_옛_상태도_글로_옮겨진다():
    state = sf.parse_script(DOC, assets_dir=ASSETS)
    state["variable_initial"] = {}                       # 옛 파일 - 기록 없음
    text = sf.generate_script(state, assets_dir=ASSETS)  # 실행 의미가 달라지면 여기서 거절한다
    back = sf.parse_script(text, assets_dir=ASSETS)
    assert w.runtime_difference(w.runtime_view(state), w.runtime_view(back)) is None
