# SPDX-FileCopyrightText: 2026 ORNel
# SPDX-License-Identifier: GPL-3.0-only
"""❔ 창 안의 설명을 ? 뒤로 접기(frontend/help_fold.js, 2026-12-17) - 실제 화면 파일로 확인한다.

지키는 것:
1. 접힌 설명은 모두 ? 단추로 다시 열 수 있다(?가 없는 접힌 설명 = 영영 못 보는 글).
2. 경고·상태 글(빨간 글씨, role=status, data-no-fold)은 접지 않는다.
3. 코드가 설명을 style.display로 보이게 해도 접힌 채이고, 숨기면 ?도 숨는다.
4. 코드가 칸 이름 글을 통째로 바꿔 ?가 지워져도 다시 붙는다.
5. 창을 열 때 코드가 채우는 설명도 접힌다.
"""
from pathlib import Path

import pytest


ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture(scope="module")
def browser():
    sync = pytest.importorskip("playwright.sync_api")
    with sync.sync_playwright() as playwright:
        edge = Path("C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe")
        bundled = Path(playwright.chromium.executable_path)
        executable = edge if edge.is_file() else bundled
        if not executable.is_file():
            pytest.skip("Headless Edge or Playwright Chromium is required.")
        browser = playwright.chromium.launch(executable_path=str(executable), timeout=12_000)
        try:
            yield browser
        finally:
            browser.close()


@pytest.fixture
def page(browser):
    page = browser.new_page()
    page.set_default_timeout(10_000)
    page.route("**/*", lambda route: route.abort())          # 화면 파일의 스크립트·그림은 불러오지 않는다
    raw = (ROOT / "frontend/index.html").read_text(encoding="utf-8")
    body = raw.split("<body", 1)[1].split(">", 1)[1].rsplit("</body>", 1)[0]
    page.set_content("<!DOCTYPE html><html><head></head><body>" + body + "</body></html>")
    page.add_style_tag(path=str(ROOT / "frontend/style.css"))
    page.add_script_tag(path=str(ROOT / "frontend/help_fold.js"))
    page.evaluate("HelpFold.applyAll()")
    try:
        yield page
    finally:
        page.close()


def _show(page, modal_id):
    page.evaluate("id => { document.getElementById(id).style.display = 'flex'; }", modal_id)


def test_설명이_많은_창마다_설명이_접힌다(page):
    counts = page.evaluate("""() => Object.fromEntries(HelpFold.TARGETS.map(sel =>
        [sel, document.querySelectorAll(sel + ' .fold-help').length]))""")
    assert set(counts) == {
        # 설명 500자 이상
        "#settings-modal", "#condition-modal", "#browser-modal", "#text-edit-modal",
        "#file-op-modal", "#paste-modal", "#notify-modal", "#cycle-settings-modal",
        # 200~499자
        "#run-command-modal", "#window-ctl-modal", "#process-ctl-modal", "#action-edit-modal",
        "#find-click-modal", "#cycle-step-modal", "#screenshot-modal", "#launch-modal", "#relay-modal",
        "#quick-schedule-modal", "#trigger-setup-modal", "#capture-value-modal", "#run-options-modal",
        "#key-entry-modal",
        # 200자 미만
        "#ui-element-modal", "#close-window-modal", "#new-action-pick-modal", "#cycle-trigger-modal",
        "#var-step-modal", "#action-pool-modal", "#record-preview-modal", "#web-server-modal",
        "#inspector-modal", "#global-cycle-modal", "#recent-files-modal",
        "#cu-reask-modal", "#repair-modal",
    }
    for sel, n in counts.items():
        assert n >= 1, f"{sel}에서 접힌 설명이 없음"


# 허락·확인 창의 글은 '무엇을 허락하는지, 무엇이 사라지는지' 그 자체라 ? 뒤로 숨기지 않는다.
CONSENT_MODALS = (
    "agent-record-approval-modal", "agent-write-approval-modal", "agent-run-approval-modal",
    "agent-hybrid-decision-modal", "judge-bulk-modal", "ai-task-modal", "resume-confirm-modal",
    "exec-log-full-modal", "autosave-recover-modal", "load-confirm-modal", "close-confirm-modal",
    "dryrun-question-modal", "judgment-modal", "common-modal", "bundle-import-modal",
)


def test_허락_확인_창의_글은_접지_않는다(page):
    result = page.evaluate("""ids => ids.map(id => {
        const m = document.getElementById(id);
        if (!m) return id + ' 없음';
        if (HelpFold.TARGETS.some(sel => m.matches(sel))) return id + ' 대상에 들어감';
        const n = m.querySelectorAll('.fold-help, .fold-help-btn').length;
        return n ? id + ' 접힘 ' + n : '';
    }).filter(Boolean)""", list(CONSENT_MODALS))
    assert result == []


def test_창_소개_글은_창_제목에_물음표가_붙는다(page):
    """칸 이름과 상관없는 소개 글(data-fold-anchor="title")과, 창 머리에 있어도 data-fold로 접으라고 한 글."""
    result = page.evaluate("""() => ['#ui-element-modal', '#global-cycle-modal'].map(sel => {
        const title = document.querySelector(sel + ' .modal-title');
        const btn = title.querySelector('.fold-help-btn');
        if (!btn) return sel + ' 제목에 ? 없음';
        btn.click();
        const open = [...document.querySelectorAll(sel + ' [data-fold-anchor="title"]')]
            .every(el => getComputedStyle(el).display !== 'none');
        btn.click();
        return open ? '' : sel + ' 눌러도 안 열림';
    }).filter(Boolean)""")
    assert result == []


def test_접힌_설명은_모두_물음표로_다시_열린다(page):
    for sel in page.evaluate("HelpFold.TARGETS"):
        _show(page, sel[1:])
    missing = page.evaluate("""() => {
        const lost = [];
        document.querySelectorAll('.fold-help').forEach(el => {
            if (getComputedStyle(el).display !== 'none') lost.push('접혔는데 보임: ' + el.textContent.trim().slice(0, 30));
        });
        // 버튼을 하나씩 눌러 어느 설명이 열리는지 모은다
        const opened = new Set();
        document.querySelectorAll('.fold-help-btn').forEach(btn => {
            if (!btn.isConnected) return;
            btn.click();
            document.querySelectorAll('.fold-help.is-open').forEach(el => opened.add(el));
            btn.click();
        });
        document.querySelectorAll('.fold-help').forEach(el => {
            if (!opened.has(el)) lost.push('?로 못 엶: ' + (el.id || '') + ' ' + el.textContent.trim().slice(0, 30));
        });
        return lost;
    }""")
    assert missing == []


def test_물음표를_누르면_펼쳐지고_다시_누르면_접힌다(page):
    _show(page, "condition-modal")
    states = page.evaluate("""() => {
        const el = document.getElementById('cond-agent-into-help');
        const btn = document.querySelector('label[for="cond-agent-into"] .fold-help-btn');
        const shown = () => getComputedStyle(el).display !== 'none';
        const out = [!!btn, shown()];
        btn.click(); out.push(shown(), btn.getAttribute('aria-expanded'));
        btn.click(); out.push(shown(), btn.getAttribute('aria-expanded'));
        return out;
    }""")
    assert states == [True, False, True, "true", False, "false"]


def test_경고와_상태_글은_접지_않는다(page):
    folded = page.evaluate("""() => ['br-policy-warning', 'agent-activity-empty', 'safe-mode-setting-text',
        'br-pick-result', 'schedule-resume-text', 'nl-unavailable', 'nt-remote-status']
        .filter(id => document.getElementById(id).closest('.fold-help'))""")
    assert folded == []
    status = page.evaluate("""() => [...document.querySelectorAll('.fold-help')]
        .filter(el => el.matches('[role=status], [aria-live]') || el.querySelector('[role=status], [aria-live]'))
        .map(el => el.id || el.textContent.trim().slice(0, 30))""")
    assert status == []


def test_코드가_보이게_해도_접힌_채이고_숨기면_물음표도_숨는다(page):
    _show(page, "condition-modal")
    result = page.evaluate("""async () => {
        const el = document.getElementById('cond-agent-into-help');
        const btn = document.querySelector('label[for="cond-agent-into"] .fold-help-btn');
        el.style.display = 'block';
        const stillFolded = getComputedStyle(el).display === 'none';
        el.style.display = 'none';
        await new Promise(r => setTimeout(r, 20));
        const gone = b => b.hidden && getComputedStyle(b).display === 'none';   // 속성만이 아니라 화면에서도 사라져야 한다
        const btnHidden = gone(btn);
        el.style.display = '';
        await new Promise(r => setTimeout(r, 20));
        return [stillFolded, btnHidden, gone(btn)];
    }""")
    assert result == [True, True, False]


def test_칸_이름_글을_바꿔도_물음표가_다시_붙는다(page):
    _show(page, "browser-modal")
    result = page.evaluate("""async () => {
        const title = document.querySelector('#browser-modal .modal-title');
        const before = !!title.querySelector('.fold-help-btn');
        title.textContent = '웹페이지 조작 수정';
        await new Promise(r => setTimeout(r, 200));
        return [before, !!title.querySelector('.fold-help-btn')];
    }""")
    assert result == [True, True]


def test_나중에_채워지는_설명도_접힌다(page):
    result = page.evaluate("""async () => {
        const row = document.querySelector('#file-op-modal .modal-body');
        const p = document.createElement('p');
        p.className = 'text-muted text-sm';
        row.append(p);
        await new Promise(r => setTimeout(r, 120));
        const emptyFolded = p.classList.contains('fold-help');
        p.textContent = '이 액션은 파일을 다른 폴더로 이동하고, 같은 이름이 있으면 알려 줍니다.';
        await new Promise(r => setTimeout(r, 200));
        return [emptyFolded, p.classList.contains('fold-help')];
    }""")
    assert result == [False, True]


def test_칸_이름_줄이_숨어도_설명이_보이면_물음표가_따라온다(page):
    # 종류를 바꾸면 칸 이름 줄만 숨고 설명은 남는 경우(예: 프로그램 확인·종료, 대기 트리거의 백그라운드 감시).
    _show(page, "process-ctl-modal")
    result = page.evaluate("""async () => {
        const body = document.querySelector('#process-ctl-modal .modal-body');
        const row = document.createElement('div');
        row.className = 'settings-row';
        row.innerHTML = '<label>시험 칸 이름:</label><input type="text">';
        const hint = document.createElement('p');
        hint.className = 'text-muted text-sm';
        hint.textContent = '이 설명은 칸 이름 줄이 숨어도 계속 보여야 하는 시험용 설명 문장입니다.';
        body.append(row, hint);
        await new Promise(r => setTimeout(r, 200));
        const before = !!row.querySelector('label .fold-help-btn');
        row.style.display = 'none';
        await new Promise(r => setTimeout(r, 200));
        const btn = hint.previousElementSibling;
        const moved = !!btn && btn.classList.contains('fold-help-btn') && !!btn.offsetParent;
        btn.click();
        return [before, moved, getComputedStyle(hint).display !== 'none'];
    }""")
    assert result == [True, True, True]


def test_경고_제목은_남기고_뒤_설명만_접는다(page):
    _show(page, "run-command-modal")
    _show(page, "process-ctl-modal")
    kill = page.evaluate("""() => {
        const p = document.getElementById('pc-kill-hint');
        return [!p.classList.contains('fold-help'), !!p.querySelector(':scope > .fold-tail.fold-help')];
    }""")
    assert kill == [True, True], "강제 종료 경고의 제목은 항상 보인다"
    result = page.evaluate("""() => {
        const p = [...document.querySelectorAll('#run-command-modal [data-fold-tail]')][0];
        const lead = p.querySelector(':scope > b');
        const tail = p.querySelector(':scope > .fold-tail');
        return [getComputedStyle(lead).display !== 'none', !!tail && getComputedStyle(tail).display === 'none',
                !!lead.querySelector('.fold-help-btn')];
    }""")
    assert result == [True, True, True]


def test_설정_검색_중에는_펼친다(page):
    _show(page, "settings-modal")
    shown = page.evaluate("""() => {
        const el = document.querySelector('#settings-modal .fold-help');
        el.classList.add('fold-search-open');
        const during = getComputedStyle(el).display !== 'none';
        el.classList.remove('fold-search-open');
        return [during, getComputedStyle(el).display !== 'none'];
    }""")
    assert shown == [True, False]


def test_모양_규칙으로_숨은_설명이면_물음표도_숨는다(page):
    """사이클 안에서 연 '사이클 안 액션 속성'은 '전체 실행에서만' 칸을 모양 규칙(.is-global)으로 숨긴다 - ?만 남으면 안 된다."""
    result = page.evaluate("""async () => {
        const modal = document.getElementById('cycle-step-modal');
        const props = modal.querySelector('.step-props');
        const help = document.getElementById('step-after-loop-help');
        const btn = () => [...modal.querySelectorAll('.fold-help-btn')].find(b => b.nextElementSibling === help
            || (b.parentElement && b.parentElement.nextElementSibling === help) || b.closest('.step-sec-inner') === help.parentElement);
        const state = [];
        for (const global of [false, true]) {
            props.classList.toggle('is-global', global);
            modal.style.display = global ? 'block' : 'flex';     // 창을 여는 것처럼 style을 변경한다
            await new Promise(r => setTimeout(r, 120));
            const b = btn();
            state.push(!!b && b.hidden && getComputedStyle(b).display === 'none');
        }
        return state;
    }""")
    assert result == [True, False]


def test_탭_화면은_고른_글만_접고_물음표를_적게_둔다(page):
    """탭 화면은 기본 쓰임을 알려 주는 글이 많다(2026-12-17 사용자: 기준을 올려, ?가 너무 많아도 안 된다)."""
    result = page.evaluate("""() => {
        const out = {};
        for (const sel of HelpFold.PICKED_TARGETS) {
            const tab = document.querySelector(sel);
            const stray = [...tab.querySelectorAll('.fold-help')].filter(el => !el.hasAttribute('data-fold'));
            out[sel] = [tab.querySelectorAll('.fold-help-btn').length, stray.length];
        }
        return out;
    }""")
    assert set(result) == {"#home-tab", "#relay-tab", "#flowchart-tab", "#global-tab"}
    for sel, (buttons, stray) in result.items():
        assert stray == 0, f"{sel}: 선택하지 않은 글이 접힘"
        assert 1 <= buttons <= 2, f"{sel}: ?가 {buttons}개"


def test_탭_화면의_꼭_볼_글은_그대로_보인다(page):
    """화면이 무엇인지, 어떻게 시작하는지, 지켜야 할 점, 허락 내용은 접지 않는다."""
    folded = page.evaluate("""() => {
        const must = [
            '#home-tab .panel-title + p',                 // 처음이신가요 안내
            '#relay-tab p[style*="accent-orange"]',       // 앱이 켜져 있어야 나갑니다
            '#cu-tab .cu-lead', '#cu-tab .cu-consent-list',  // 찾기 승인 내용
            '#simple-tab h3 + p', '#action-tab .lib-sub', '#condition-tab .lib-sub',
        ];
        return must.filter(sel => {
            const el = document.querySelector(sel);
            return !el || el.closest('.fold-help') || el.querySelector('.fold-help');
        });
    }""")
    assert folded == []
    first = page.evaluate("""() => [...document.querySelectorAll('#flowchart-tab .gx-sec-desc')].slice(1, 3)
        .map(p => p.firstChild.textContent.trim())""")
    assert first == ["위에서 아래로 순서대로 실행됩니다.", "실행을 시작하면 함께 켜지고, 끝날 때까지 백그라운드에서 조건을 확인합니다."]


def _help_titles(page):
    """main.js initHelpGuide와 같은 방식으로 도움말 칸마다 주제 제목을 센다."""
    return page.evaluate("""() => Object.fromEntries([...document.querySelectorAll('[id^="help-"][id$="-pane"]')].map(p =>
        [p.id.replace(/-pane$/, ''), [...p.querySelectorAll('h4.edit-section-title')]
            .map(h => h.textContent.replace(/\\s+/g, ' ').trim())]))""")


def test_도움말_바로_가기가_가리키는_주제는_도움말에_있다(page):
    titles = _help_titles(page)
    missing = [f"{pane} › {title}" for _sel, pane, title in page.evaluate("HelpFold.HELP_MAP")
               if title not in titles.get(pane, [])]
    assert missing == []


def test_모든_물음표가_갈_도움말이_있다(page):
    """어느 ?를 열어도 '도움말 n-n-n'으로 더 자세히 볼 곳이 있다."""
    for sel in page.evaluate("HelpFold.TARGETS.concat(HelpFold.PICKED_TARGETS)"):
        _show(page, sel[1:]) if sel.endswith("-modal") else None
    lost = page.evaluate("""() => [...document.querySelectorAll('.fold-help-btn')]
        .filter(b => !HelpFold.helpTopicFor(b))
        .map(b => (b.closest('[id]') || {}).id + ': ' + (b.parentElement.textContent || '').trim().slice(0, 20))""")
    assert lost == []


def test_물음표를_열면_도움말_번호가_나오고_누르면_그_주제로_간다(page):
    """api가 없는 시험 화면이라 도움말 쪽은 흉내 낸다 - 번호 글과 넘기는 값만 본다."""
    _show(page, "condition-modal")
    result = page.evaluate("""() => {
        const calls = [];
        window.api = {
            helpTopicByName: () => null,
            helpTopicCode: (pane, title) => pane === 'help-agent' ? '2-4-3' : null,
            helpTopicRef: (pane, title) => 'AI 에이전트 › 2-4-3 ' + title,
            saveWorkSpot: () => calls.push('save'),
            openHelpTopicByTitle: (pane, title, opts) => calls.push([pane, title, !!opts.fromWork]),
        };
        const btn = document.querySelector('label[for="cond-agent-into"] .fold-help-btn');
        btn.click();
        const link = document.querySelector('#cond-agent-row .fold-help-link');
        const shown = !!link && getComputedStyle(link).display !== 'none';
        const text = link && link.textContent;
        link.click();
        btn.click();
        const hiddenAfter = getComputedStyle(link).display === 'none';
        delete window.api;
        return [shown, text, calls, hiddenAfter];
    }""")
    assert result == [True, "도움말 2-4-3", ["save", ["help-agent", "AI 앱 없이 판단 확인 (창 없이)", True]], True]
