# SPDX-FileCopyrightText: 2026 ORNel
# SPDX-License-Identifier: GPL-3.0-only
"""보안 점검 H2·M1·M2는 이번에 코드를 바꾸지 않고 앱 안 안내로만 다룬다(2026-11-05 결정).

H2: 앱 브라우저 조종 통로에 인증이 없다 → 공용 PC에서는 그 브라우저로 로그인하지 말 것.
M1·M2: 명령줄 열쇠·허락 기록·설정이 평문 파일이다 → 셸·파일 쓰기가 되는 AI에게 승인은 보조 장치.
코드로 막게 되면 이 시험과 문구를 함께 고친다.
"""
import os

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
HTML = open(os.path.join(ROOT, "frontend", "index.html"), encoding="utf-8").read()


def _section(start_marker, end_marker):
    start = HTML.index(start_marker)
    return HTML[start:HTML.index(end_marker, start)]


def test_H2_공용_PC에서는_앱_브라우저로_로그인하지_말라고_한다():
    help_text = _section('id="help-tab"', "</section>")
    assert "여러 사용자가 사용하는 PC" in help_text and "로그인하지 마세요" in help_text


def test_M1_M2_셸이_되는_AI에게_승인은_보조_장치라고_설정과_도움말에_적는다():
    settings = _section('<section class="settings-pane" data-pane="agents"', "</section>")
    assert "보조 장치" in settings and "신뢰하는 AI만 연결하세요" in settings
    help_text = _section('id="help-tab"', "</section>")
    assert "보조 장치" in help_text and "RUNNIVE의 키·승인 기록·설정 파일을 변경하면" in help_text
