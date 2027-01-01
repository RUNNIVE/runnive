# SPDX-FileCopyrightText: 2026 ORNel
# SPDX-License-Identifier: GPL-3.0-only
import re
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]


def test_advanced_home_edit_toolbar_and_action_groups():
    html = (ROOT / "frontend" / "index.html").read_text(encoding="utf-8")

    # 실행 취소·다시 실행은 화면 맨 위에 한 쌍만 있다(2026-12-27 - 탭마다 또 있어 두 쌍이 보였다). 전체 삭제는 네 관리 탭에 각자.
    home = html[html.index('<section id="home-tab"'):html.index('</section>', html.index('<section id="home-tab"'))]
    assert "api.undo(" not in home and "api.redo(" not in home and "clearScope(" not in home
    assert 'class="home-edit-toolbar"' not in html and 'api.clearAll()' not in html
    for scope in ("action", "cycle", "condition", "global"):
        start = html.index(f'<section id="{scope}-tab"')
        section = html[start:html.index('</section>', start)]
        assert "api.undo(" not in section and "api.redo(" not in section, scope
        assert f'''onclick="api.clearScope('{scope}')"''' in section, scope
    assert '<h3>매크로 편집</h3>' not in html
    body = html[:html.index('<section id="help-tab"')]
    assert len(re.findall(r'onclick="api[.]undo[(]', body)) == 1 and len(re.findall(r'onclick="api[.]redo[(]', body)) == 1

    # 화면 녹화는 홈 판의 첫 줄에 있다 - 제목·액션 추가 단추보다 먼저(2026-12-27, 오른쪽 구석이라 눈에 띄지 않았다).
    panel = home[home.index('home-action-panel'):]
    assert panel.index('id="btn-record"') < panel.index('id="home-panel-title"') < panel.index('class="action-tile"')
    main = (ROOT / "frontend" / "main.js").read_text(encoding="utf-8")
    assert "['btn-record', !model.hasContent], ['btn-start', model.hasContent]" in main   # 주 단추는 한 화면에 하나
    # 단추 아래 설명 문단은 두지 않는다 - 마우스를 올리면 나오는 설명(data-tip)이 대신한다.
    assert 'action-group-note">' not in home and 'home-order-sub' not in home

    for group in ("입력", "화면·창", "프로그램·웹", "데이터·파일", "알림·조건"):
        assert f'<h4 class="action-group-title">{group}</h4>' in html

    for handler in (
        "startCapture('WAITING_SINGLE')", "startCapture('WAITING_RIGHT_CLICK')",
        "startCapture('WAITING_MULTI')", "startCapture('WAITING_DRAG_START')",
        "startCapture('WAITING_SCROLL')", "openKeyEntryModal()",   # 키는 글로 적거나 직접 눌러 잡는 창으로(3차 시험)
        "openPasteModal()", "openFindClickModal()", "openInspector()",
        "openCloseWindowModal()", "openWindowCtlModal()", "openScreenshotModal()",
        "openLaunchModal()", "openProcessCtlModal()", "openBrowserModal()",
        "openRunCommandModal()", "openCaptureValueModal()", "openTextEditModal()",
        "openFileOpModal()", "openNotifyModal()", "openConditionModal()",
    ):
        assert f'onclick="api.{handler}"' in html


def test_recorded_middle_click_has_human_labels_everywhere():
    main = (ROOT / "frontend" / "main.js").read_text(encoding="utf-8")
    core = (ROOT / "macro_core.py").read_text(encoding="utf-8")

    assert "action.type === 'middle'" in main
    assert "typeLabel = '휠 클릭'" in main
    assert "'middle': '휠 클릭'" in core
    assert '"middle": "휠 클릭"' in core

    picker = main.split("openActionPoolModal()", 1)[1].split("closeActionPoolModal()", 1)[0]
    assert "this.describeAction(action)" in picker
    assert "const typeLabels" not in picker

    cycle_cards = main.split("    renderCycleActionList(s) {", 1)[1].split(
        "getConditionImages(cond)", 1)[0]
    assert "this.describeAction(action)" in cycle_cards
    assert "action.type.toUpperCase()" not in cycle_cards


def test_new_global_trigger_does_not_implicitly_run_the_first_cycle():
    main = (ROOT / "frontend" / "main.js").read_text(encoding="utf-8")
    # 인자(대기/백그라운드 감시)가 붙어도 같은 함수를 본다
    add_trigger = main.split("    addGlobalTrigger(", 1)[1].split(
        "    // ====================================================\n    // Engine Control", 1)[0]

    assert "target_type: 'none'" in add_trigger
