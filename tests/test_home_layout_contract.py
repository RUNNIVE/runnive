# SPDX-FileCopyrightText: 2026 ORNel
# SPDX-License-Identifier: GPL-3.0-only
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]


def test_advanced_home_edit_toolbar_and_action_groups():
    html = (ROOT / "frontend" / "index.html").read_text(encoding="utf-8")

    # 실행 취소·다시 실행·전체 삭제는 홈이 아니라 네 관리 탭에 각자 있다(그 탭에서 한 일만 다룬다).
    home = html[html.index('<section id="home-tab"'):html.index('</section>', html.index('<section id="home-tab"'))]
    assert "api.undo(" not in home and "api.redo(" not in home and "clearScope(" not in home
    assert 'class="home-edit-toolbar"' not in html and 'api.clearAll()' not in html
    for scope in ("action", "cycle", "condition", "global"):
        start = html.index(f'<section id="{scope}-tab"')
        section = html[start:html.index('</section>', start)]
        assert f'''onclick="api.undo('{scope}')"''' in section, scope
        assert f'''onclick="api.redo('{scope}')"''' in section, scope
        assert f'''onclick="api.clearScope('{scope}')"''' in section, scope
        assert html.count(f'id="btn-undo-{scope}"') == 1, scope
    assert '<h3>매크로 편집</h3>' not in html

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
    assert "'middle': '휠클릭'" in core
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
