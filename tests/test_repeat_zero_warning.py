# SPDX-FileCopyrightText: 2026 ORNel
# SPDX-License-Identifier: GPL-3.0-only
"""사이클·실행 순서의 `repeat 0`(이하)은 검사에서 알린다(2026-11-28 디버깅 r26).

도움말(스크립트 모드): 반복 횟수는 1 이상. 실측: 액션의 `repeat=0`은 거절했는데 `cycle "A" repeat 0:`·`run cycle "A" repeat -1`은
말없이 받아 저장했고, 엔진은 '돈 횟수 >= 횟수'에서 멈추므로 그 사이클은 한 번도 돌지 않았다. 읽기를 막으면 옛 파일(값 0)이 글로
안 열리고(쓰기의 의미 검사가 0→1 바꿈을 거절한다), 그래서 막지 않고 검사(check_state)가 알린다.
"""
import script_format as sf

DOC = 'version 2\n\ncycle "A" repeat {cyc}:\n    click "b" at (1, 2)\n\nsequence repeat {glob}:\n    run cycle "A" repeat {row}\n'


def _repeat_warnings(cyc="2", glob="2", row="2"):
    state = sf.parse_script(DOC.format(cyc=cyc, glob=glob, row=row))
    return [w for w in sf.check_state(state) if "반복 횟수" in w], state


def test_사이클의_repeat_0은_한_번도_안_돈다고_알린다():
    warnings, _ = _repeat_warnings(cyc="0")
    assert any("사이클 'A'" in w and "한 번도" in w for w in warnings), warnings


def test_실행_순서_줄의_음수도_알린다():
    warnings, _ = _repeat_warnings(row="-1")
    assert any("실행 순서 줄" in w and "한 번도" in w for w in warnings), warnings


def test_1_이상이면_조용하다():
    warnings, _ = _repeat_warnings()
    assert warnings == []


def test_옛_파일의_0도_글로_왕복한다():
    # 읽기를 막지 않았으므로 앱이 제 글을 다시 읽는다(스크립트 탭·.ams 저장·AI 원문 읽기가 막히지 않는다).
    _, state = _repeat_warnings(cyc="0")
    again = sf.parse_script(sf.generate_script(state))
    assert again["cycles"][0]["loop_count"] == 0
