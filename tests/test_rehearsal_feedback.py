# SPDX-FileCopyrightText: 2026 ORNel
# SPDX-License-Identifier: GPL-3.0-only
"""🔍 리허설을 누르면 결과가 보이고, 다 돈 실행은 '정지'가 아니라 '끝까지 돌았다'고 말한다(2026-11-07 실제 화면).

- 기본 창 크기에서 홈 탭의 리허설 결과 칸은 화면 아래에 있다. 처음 안내가 '리허설로 흐름을 보라'고 하는데, 누르면
  화면에 아무 변화가 없어 '안 된다'로 보였다.
- 리허설이 정상으로 끝나도 '정지했습니다 (설정한 전체 반복 횟수를 채움)'이 떠, 멈춘 줄로 읽혔다.
"""
import os

from macro_core import MacroEngine

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def _finish(dry_run, message):
    eng = MacroEngine()
    notes = []
    eng.update_status = notes.append
    eng.dry_run = dry_run
    eng.is_running = True
    eng._complete_run(message)
    return notes[-1], eng


def test_리허설이_끝나면_아무것도_누르지_않았다고_말한다():
    text, eng = _finish(True, "정지했습니다 (설정한 전체 반복 횟수를 채움).")
    assert text.startswith("🔍 리허설을 마쳤습니다") and "누르거나 입력하지 않았습니다" in text
    assert eng.is_running is False and eng.last_stop_point is None


def test_다_돈_실행은_정지가_아니라_끝까지_돌았다():
    for reason in ("설정한 전체 반복 횟수를 채움", "설정한 전체 반복 시간에 도달", "설정한 전체 실행 시간에 도달"):
        text, _ = _finish(False, f"정지했습니다 ({reason}).")
        assert text == f"끝까지 실행됐습니다 ({reason}).", text


def test_리허설_첫_줄이_오면_결과_칸을_보이게_굴린다():
    js = open(os.path.join(ROOT, "frontend", "main.js"), encoding="utf-8").read()
    body = js[js.index("    handleDryRunEvent(data) {"):js.index("    _renderBrowserRehearsal(entry, b) {")]
    # 지난 리허설 결과는 접어 두므로(18차 뒤) 첫 줄은 '바로 아래의 줄이 없을 때'로 센다
    assert "!list.querySelector(':scope > .dryrun-log-entry')" in body and "panel.scrollIntoView" in body

def test_다른_매크로가_열리면_앞_리허설_결과를_내린다():
    js = open(os.path.join(ROOT, "frontend", "main.js"), encoding="utf-8").read()
    render = js[js.index("    renderAll(changed = null) {"):js.index("        // 정체 감시 변수명 자동완성 목록")]
    assert "this._resetRehearsalPanel()" in render and "this._rehearsalFor" in render
    new = js[js.index("    async _doNewMacro() {"):js.index("    async loadMacro(filename) {")]
    assert "this._resetRehearsalPanel()" in new
