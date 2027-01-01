// SPDX-FileCopyrightText: 2026 ORNel
// SPDX-License-Identifier: GPL-3.0-only
// ▸ 창 안의 설명 글을 화살표 단추 뒤로 접는다(2026-12-27에 ? 아이콘을 ▸/▾로 바꿈 - 제목 아이콘 ?와 겹쳐 둘로 보였다. 아래 주석의 ?는 이 단추를 가리킨다)(2026-12-17 사용자 요청: "정보량이 많으면 피곤하다 - 설명은 ?를 누르면 나오게").
//
// 칸 이름·단추·고르는 목록은 그대로 두고, 그 아래 붙은 설명 문단만 접는다. ? 단추는 그 설명이 딸린 칸 이름
// (바로 앞 줄의 label·제목) 끝에 붙고, 누르면 설명이 원래 자리에서 펼쳐진다(다시 누르면 접힘). 칸 이름을 못 찾으면
// 설명 자리에 ? 하나만 남긴다. 설명 요소는 옮기지 않는다 - 종류를 바꿀 때 코드가 설명을 숨기거나 보이는 것
// (style.display), 글을 바꾸는 것이 그대로 돈다. 설명이 숨으면 칸 이름 옆 ?도 따라 숨는다.
//
// 접지 않는 것: 경고·상태 글(warn·callout·status·error - 경고 모양이어도 설명이면 data-fold를 단다), 입력칸·단추가
// 든 덩어리, 25자 안팎의 짧은 꼬리말, 창을 열 때 코드가 채우는 빈 칸, data-no-fold를 단 것. 설정 검색 중에는 모두 펼친다(찾은 말이 설명 안에 있을 수 있다).
// 대상 창은 TARGETS - 설명이 많은 창부터 넓혀 간다(설명글_전수조사.md). tests/test_help_fold.js가 규칙을 본다.
(function (root) {
    'use strict';

    const TARGETS = [
        // 설명 500자 이상(2026-12-17 1차)
        '#settings-modal', '#condition-modal', '#browser-modal', '#text-edit-modal',
        '#file-op-modal', '#paste-modal', '#notify-modal', '#cycle-settings-modal',
        // 200~499자(2026-12-17 2차)
        '#run-command-modal', '#window-ctl-modal', '#process-ctl-modal', '#action-edit-modal',
        '#find-click-modal', '#cycle-step-modal', '#screenshot-modal', '#launch-modal', '#relay-modal',
        '#quick-schedule-modal', '#trigger-setup-modal', '#capture-value-modal', '#run-options-modal',
        '#key-entry-modal',
        // 200자 미만(2026-12-17 3차). 허락·확인 창(agent-*-approval, judge-bulk, ai-task, 닫기·불러오기·복구 확인 등)은
        // 그 글이 곧 '무엇을 허락하는지'라서 넣지 않는다 - tests/test_help_fold_browser.py가 지킨다.
        '#ui-element-modal', '#close-window-modal', '#new-action-pick-modal', '#cycle-trigger-modal',
        '#var-step-modal', '#action-pool-modal', '#record-preview-modal', '#web-server-modal',
        '#inspector-modal', '#global-cycle-modal', '#recent-files-modal',
        '#cu-reask-modal', '#repair-modal',
    ];
    // 탭 화면(2026-12-17 4차): 기본 쓰임을 알려 주는 글이 많아 기준을 올렸다 - 저절로 고르지 않고 data-fold를 단 글만 접는다.
    // 화면이 무엇인지·어떻게 시작하는지·지켜야 할 점은 남기고, 자세한 이유·팁만 접는다. ?는 한 구역에 하나(같은 제목에 붙은 설명은 ? 하나를 같이 쓴다).
    const PICKED_TARGETS = ['#home-tab', '#relay-tab', '#flowchart-tab', '#global-tab'];
    // ❔ 펼친 설명 끝의 '도움말 3-2-5' 바로 가기가 갈 도움말 주제 [감싼 곳, 도움말 칸, 주제 제목] - 위에서부터 처음 맞는 것.
    // 칸 이름과 같은 이름의 주제가 있으면 그것이 먼저다(api.helpTopicByName). data-help="칸|제목"을 단 곳은 그것을 따른다.
    // tests/test_help_fold_browser.py가 제목이 도움말에 실제로 있는지 본다(제목을 바꾸면 여기도).
    const HELP_MAP = [
        // 설정 창 - 칸마다
        ['#settings-modal [data-pane="record"]', 'help-action', '화면 녹화'],
        ['#settings-modal [data-pane="credentials"]', 'help-settings', '보안 키 보관함 — 비밀번호·API 키 저장'],
        ['#settings-modal [data-pane="agents"]', 'help-agent', '연결하기'],
        ['#settings-modal [data-pane="notify"]', 'help-global', '원격 알림 — 휴대폰으로 실행 결과 받기'],
        ['#settings-modal [data-pane="digest"]', 'help-tips', '주간 일지'],
        ['#settings-modal [data-pane="diagnostics"]', 'help-trouble', 'RUNNIVE가 비정상 종료됐을 때'],
        ['#settings-modal [data-pane="about"]', 'help-settings', '전체 백업·새 PC로 이동'],
        ['#settings-modal', 'help-settings', '설정 창'],
        // 조건 만들기 - 종류마다
        ['#cond-agent-row', 'help-agent', 'AI 앱 없이 판단 확인 (창 없이)'],
        ['#cond-text-row', 'help-condition', '⚡ 텍스트 조건은 검색 영역을 반드시 지정하세요'],
        ['#cond-poll-row', 'help-condition', '확인 주기'],
        ['#cond-variable-row', 'help-variable', '변수란?'],
        ['#condition-modal', 'help-condition', '조건이란?'],
        // 액션 창
        ['#browser-modal', 'help-toolkit', '웹페이지 조작'],
        ['#text-edit-modal', 'help-toolkit', '텍스트 가공'],
        ['#file-op-modal', 'help-toolkit', '파일·폴더 작업'],
        ['#paste-modal', 'help-toolkit', '텍스트 붙여넣기'],
        ['#notify-modal', 'help-toolkit', '화면 저장 · 알림 전송'],
        ['#screenshot-modal', 'help-toolkit', '화면 저장 · 알림 전송'],
        ['#run-command-modal', 'help-toolkit', '프로그램 실행 · 명령 실행'],
        ['#launch-modal', 'help-toolkit', '프로그램 실행 · 명령 실행'],
        ['#window-ctl-modal', 'help-toolkit', '창 크기·위치 조절과 프로그램 확인·종료'],
        ['#process-ctl-modal', 'help-toolkit', '창 크기·위치 조절과 프로그램 확인·종료'],
        ['#capture-value-modal', 'help-toolkit', '화면의 텍스트를 변수에 저장'],
        ['#ui-element-modal', 'help-toolkit', '앱 요소 조작'],
        ['#close-window-modal', 'help-toolkit', '창 닫기'],
        ['#web-server-modal', 'help-toolkit', '서버 실행 — 개발 중인 웹사이트 미리 보기'],
        ['#find-click-modal', 'help-action', '화면 인식 클릭 — 이미지·텍스트의 위치를 찾아서 클릭'],
        ['#action-edit-modal', 'help-action', '액션 세부 수정'],
        ['#key-entry-modal', 'help-action', '액션 세부 수정'],
        ['#action-pool-modal', 'help-action', '여러 사이클에서 사용하는 액션'],
        ['#record-preview-modal', 'help-action', '✅ 저장 전에 확인하고 선택'],
        ['#var-step-modal', 'help-variable', '사이클 안에 변수 조작 한 줄 추가'],
        // 사이클·전체 실행
        ['#cycle-settings-modal', 'help-cycle', '사이클 자체의 반복 설정'],
        ['#cycle-step-modal', 'help-global', '세 곳의 반복 횟수는 서로 곱해집니다'],
        ['#cycle-trigger-modal', 'help-cycle', '사이클 안에 트리거 추가'],
        ['#new-action-pick-modal', 'help-cycle', '사이클 안에 트리거 추가'],
        ['#trigger-setup-modal', 'help-global', '트리거 배치하기 — 대기와 백그라운드 감시'],
        ['#global-cycle-modal', 'help-global', '사이클 배치하기'],
        ['#run-options-modal', 'help-global', '시작할 때 선택하는 실행 설정'],
        ['#quick-schedule-modal', 'help-tips', '예약 작업·배치 파일에서 매크로 실행하기'],
        // 고치기·그 밖에
        ['#inspector-modal', 'help-trouble', '대상 탐색기 — 마우스 위치의 정보 확인'],
        ['#repair-modal', 'help-trouble', 'AI에게 수정 요청하기'],
        ['#recent-files-modal', 'help-tips', '저장 / 불러오기'],
        ['#cu-reask-modal', 'help-cu', 'AI에게 다시 요청'],
        ['#relay-modal', 'help-relay', 'AI 이어가기 — 지정한 시각에 프롬프트 전송'],
        // 탭 화면
        ['#home-tab', 'help-trouble', '실행 로그'],
        ['#relay-tab', 'help-relay', 'AI 이어가기 — 지정한 시각에 프롬프트 전송'],
        ['#flowchart-tab .rm-watch-panel', 'help-flowchart', '백그라운드 감시와 문제'],
        ['#flowchart-tab', 'help-flowchart', '실행 순서와 사이클 펼치기'],
        ['#global-tab', 'help-global', '트리거 배치하기 — 대기와 백그라운드 감시'],
    ];
    const EXPL_CLASS = /(^|[\s-])(help|hint|desc|muted|note|lead|caption)([\s-]|$)/;
    const KEEP_CLASS = /(warn|callout|status|error|alert|empty)/;
    const MIN_CHARS = 25;
    const CONTROLS = 'input, select, textarea, button, [contenteditable="true"]';
    // 상태·경고 글(role=status, aria-live, 빨간 글씨)과 data-no-fold는 접지 않는다 - 지금 무슨 일인지 알리는 글이다.
    // 코드가 채우는 목록(id가 -list로 끝남) 안의 글은 설명이 아니라 내용이다 - '이전 버전이 없습니다' 같은 안내가 접혀 빈 창으로 보였다(2026-12-27).
    const SKIP_AREAS = 'details, [id$="-list"], .empty-state, .settings-nav, .modal-header, .modal-footer, .modal-actions, [data-no-fold], [role="status"], [aria-live]';
    // data-fold로 꼭 접으라고 한 글도 넘지 못하는 곳(경고·상태·이미 접힌 곳). 창 머리·바닥은 data-fold면 넘는다.
    const HARD_SKIP = 'details, .empty-state, [data-no-fold], [role="status"], [aria-live]';

    function textLength(el) {
        return (el.textContent || '').replace(/\s+/g, '').length;
    }

    /** 맨 앞이 ⚠ 굵은 제목인 경고 문단('<b>⚠ 강제 종료는 묻지 않습니다.</b> …')이면 그 제목. */
    function warningLead(el) {
        const lead = [...el.childNodes].find(n => !(n.nodeType === 3 && !n.textContent.trim()));
        return lead && lead.nodeType === 1 && /^(B|STRONG)$/.test(lead.tagName) && lead.querySelector('.ui-icon-warning')
            ? lead : null;
    }

    /** 이 요소를 접을 설명으로 보는가(밖 덩어리만 - 안쪽은 따로 보지 않는다). */
    function isExplanation(el) {
        const tag = el.tagName;
        const cls = typeof el.className === 'string' ? el.className : '';
        const listOfNotes = (tag === 'UL' || tag === 'OL')
            && [...el.children].length > 0 && [...el.children].every(li => li.tagName === 'LI');
        if (el.hasAttribute('data-fold-tail') || warningLead(el)) return false;   // 첫 줄은 남기고 뒤만 접는다(splitLeadTails)
        const forced = el.hasAttribute('data-fold');
        if (!(forced || tag === 'P' || listOfNotes || EXPL_CLASS.test(cls))) return false;
        if (tag === 'LABEL' || /^H\d$/.test(tag) || tag === 'BUTTON' || tag === 'OPTION') return false;
        if (KEEP_CLASS.test(cls) && !forced) return false;
        if (el.closest(forced ? HARD_SKIP : SKIP_AREAS)) return false;
        if (/st-error|danger/.test(el.getAttribute('style') || '')) return false;
        if (el.querySelector(CONTROLS)) return false;
        return textLength(el) >= MIN_CHARS;
    }

    function candidates(container, pickedOnly) {
        const found = [];
        container.querySelectorAll('p, ul, ol, div, span, small').forEach(el => {
            if (el.classList.contains('fold-help')) return;
            if (pickedOnly && !el.hasAttribute('data-fold')) return;    // 탭 화면: 고른 글만(바깥 문단이 안쪽 꼬리를 가리지 않게 먼저 거른다)
            if (!isExplanation(el)) return;
            if (found.some(outer => outer.contains(el))) return;          // 바깥 덩어리 하나만
            found.push(el);
        });
        return found;
    }

    const BUTTONS = new WeakMap();      // 설명 요소 → 그 ? 단추
    const TARGETS_OF = new WeakMap();   // ? 단추 → 그 단추가 여닫는 설명들(같은 칸 이름에 붙은 연달은 설명은 ? 하나로)

    const LINK_OF = new WeakMap();      // ? 단추 → 펼친 설명 끝의 '도움말 3-2-5' 바로 가기

    function setOpen(el, open) {
        const btn = BUTTONS.get(el);
        (btn && TARGETS_OF.get(btn) || [el]).forEach(target => target.classList.toggle('is-open', open));
        if (btn) {
            btn.setAttribute('aria-expanded', String(open));
            btn.setAttribute('aria-label', open ? '설명 접기' : '설명 펼치기');
            btn.title = open ? '설명 접기' : '설명 펼치기';
            if (open) ensureHelpLink(btn);
            const link = LINK_OF.get(btn);
            if (link) link.classList.toggle('is-open', open);
        }
    }

    /** 이 ?의 설명을 더 자세히 적은 도움말 주제 [칸, 제목] - data-help, 칸 이름과 같은 주제, HELP_MAP 순. */
    function helpTopicFor(btn) {
        const targets = TARGETS_OF.get(btn) || [];
        const first = targets[0];
        if (!first) return null;
        const manual = first.closest('[data-help]');
        if (manual) return manual.getAttribute('data-help').split('|');
        const api = root.api;
        const host = btn.parentElement;
        if (api && api.helpTopicByName && host && host.matches(LABELS + ', b, strong, .modal-title')) {
            const name = [...host.childNodes]
                .filter(n => n !== btn && !(n.classList && (n.classList.contains('fold-help') || n.classList.contains('fold-help-link'))))
                .map(n => n.textContent).join('');
            const hit = api.helpTopicByName(name);
            if (hit) return hit;
        }
        const row = HELP_MAP.find(([sel]) => first.closest(sel));
        return row ? [row[1], row[2]] : null;
    }

    /** 펼친 설명 끝에 '도움말 3-2-5'를 단다 - 누르면 그 주제 카드가 펼쳐진 채 도움말이 열린다(하던 작업은 그대로). */
    function ensureHelpLink(btn) {
        const api = root.api;
        const topic = helpTopicFor(btn);
        const code = topic && api && api.helpTopicCode ? api.helpTopicCode(topic[0], topic[1]) : null;
        let link = LINK_OF.get(btn);
        if (!code) { if (link) link.hidden = true; return; }
        if (!link) {
            link = document.createElement('button');
            link.type = 'button';
            link.className = 'fold-help-link';
            link.addEventListener('click', event => {
                event.preventDefault();                 // 칸 이름(label) 안이어도 체크 상자를 건드리지 않게
                event.stopPropagation();
                const [pane, title] = JSON.parse(link.dataset.help);
                if (api.saveWorkSpot) api.saveWorkSpot(btn);
                api.openHelpTopicByTitle(pane, title, { fromWork: true });
            });
            LINK_OF.set(btn, link);
        }
        link.hidden = false;
        link.dataset.help = JSON.stringify(topic);
        link.textContent = '도움말 ' + code;
        link.title = api.helpTopicRef ? (api.helpTopicRef(topic[0], topic[1]) || '') : '';
        // 같은 ?가 여닫는 설명 가운데 화면에서 가장 뒤의 것 바로 다음에 둔다.
        const targets = [...(TARGETS_OF.get(btn) || [])].sort((a, b) =>
            a.compareDocumentPosition(b) & Node.DOCUMENT_POSITION_FOLLOWING ? -1 : 1);
        const last = targets[targets.length - 1];
        if (last && last.nextElementSibling !== link) last.after(link);
    }

    /** 열었을 때 실제로 보일 설명인가 - 코드가 숨긴 것(hidden·style)과 상태 따라 모양 규칙이 숨긴 것(예: 전체 실행에서만 보이는 칸)을 뺀다. */
    function rendersWhenOpen(el) {
        if (el.hidden || el.style.display === 'none') return false;
        const had = el.classList.contains('is-open');
        if (!had) el.classList.add('is-open');                      // 잠깐 연 모양으로 재 본다(그리기 전에 되돌리므로 깜빡이지 않는다)
        const shown = getComputedStyle(el).display !== 'none';
        if (!had) el.classList.remove('is-open');
        return shown;
    }

    /** ?가 여닫는 설명이 하나도 보일 수 없으면 ?도 숨긴다(눌러도 아무것도 안 열리는 ?를 남기지 않는다). */
    function syncButton(btn) {
        if (!btn) return;
        const want = !(TARGETS_OF.get(btn) || []).some(rendersWhenOpen);
        if (btn.hidden !== want) btn.hidden = want;                 // 바뀔 때만 - 같은 값을 다시 쓰면 지켜보기가 또 돈다
        const link = LINK_OF.get(btn);
        if (link && want && !link.hidden) link.hidden = true;
    }

    function makeButton(el) {
        const btn = document.createElement('button');
        btn.type = 'button';
        btn.className = 'fold-help-btn';
        btn.setAttribute('aria-expanded', 'false');
        btn.setAttribute('aria-label', '설명 펼치기');
        btn.title = '설명 펼치기';
        btn.innerHTML = '<span class="fold-caret" aria-hidden="true">▸</span>';
        btn.addEventListener('click', event => {
            event.preventDefault();
            event.stopPropagation();
            setOpen(el, !el.classList.contains('is-open'));
        });
        return btn;
    }

    const LABELS = 'label, h3, h4, h5, .cond-inline-label, .settings-row-label, .edit-section-title';
    const SKIP_OVER = 'input, textarea, select, datalist, .fold-help, .fold-help-list';

    /** 설명이 딸린 칸 이름: 바로 앞 줄(입력칸·다른 설명은 건너뛴다)이 칸 이름이거나 칸 이름을 품은 줄이면 그 이름. */
    function anchorFor(el) {
        // data-fold-anchor="title": 칸 이름과 상관없는 창 소개 글 - 창 제목 끝에 ?를 붙인다.
        const pinned = el.getAttribute('data-fold-anchor');
        if (pinned === 'title') {
            const title = el.closest('.modal-content, .modal-overlay')?.querySelector('.modal-title, .modal-header h2, .modal-header h3');
            if (title) return title;
        } else if (pinned && pinned.startsWith('#')) {
            // data-fold-anchor="#제목id": 그 구역 제목 끝에 ?를 붙인다(탭 화면 - 설명이 제목과 떨어져 있어도).
            const target = el.ownerDocument.getElementById(pinned.slice(1));
            if (target) return target;
        }
        // 칸 이름(굵은 글씨) 바로 뒤에 붙은 설명(span·small)은 그 이름 끝에 ?를 붙인다. 이름이 아니면 그 자리에 둔다.
        if (el.tagName === 'SPAN' || el.tagName === 'SMALL') {
            let before = el.previousElementSibling;
            // '<b>이름</b><br><span>설명</span>' 꼴(설정 줄): 줄바꿈은 접힌 동안 빈 줄만 남기므로 숨기고, 펼치면 설명이 제 줄로 내려간다.
            const br = before && before.tagName === 'BR' ? before : null;
            if (br) before = br.previousElementSibling;
            if (before && before.matches('b, strong, label, .cond-inline-label')) {
                if (br) br.classList.add('fold-help-br');
                return before;
            }
            // 입력칸 뒤에 붙은 꼬리 설명('0이면 …')은 아래 일반 규칙대로 그 줄의 칸 이름을 찾는다.
            if (!before || !before.matches('input, select, textarea')) return null;
        }
        let prev = el.previousElementSibling;
        // 창 본문 맨 앞의 소개 문단은 창 제목 끝에 ?를 붙인다.
        if (!prev && el.parentElement && el.parentElement.classList.contains('modal-body')) {
            const title = el.closest('.modal-content, .modal-overlay')?.querySelector('.modal-title, .modal-header h2, .modal-header h3');
            if (title) return title;
        }
        for (let hops = 0; prev && hops < 6; hops += 1) {
            // 숨은 줄의 칸 이름에 붙이면 ?도 숨는다 - 단, 설명도 숨어 있으면 둘은 함께 보였다 숨었다 하는 짝이다.
            const hiddenNow = el => el.style.display === 'none' || el.hidden;
            if (hiddenNow(prev) && !hiddenNow(el)) {
                prev = prev.previousElementSibling;
                continue;
            }
            if (prev.matches(LABELS)) {
                // 체크 상자를 감싼 칸 이름은 글자 끝(마지막 span)에 붙인다 - 상자 줄이 꺾여 ?만 따로 떨어지지 않게.
                const words = prev.querySelector(':scope > input') && [...prev.children].reverse().find(c => c.tagName === 'SPAN');
                return words || prev;
            }
            const inner = [...prev.children].find(child => child.matches(LABELS));
            if (inner && !prev.matches('.fold-help')) return inner;
            // 입력칸·다른 설명·숨은 줄·짧은 안내 문단은 건너뛰고 그 위의 칸 이름을 찾는다.
            const passable = prev.matches(SKIP_OVER) || prev.classList.contains('fold-help-btn')
                || prev.style.display === 'none' || (prev.tagName === 'P' && !prev.querySelector(CONTROLS));
            if (!passable) return null;
            prev = prev.previousElementSibling;
        }
        return null;
    }

    function fold(el) {
        el.classList.add('fold-help');
        if (el.tagName === 'UL' || el.tagName === 'OL') el.classList.add('fold-help-list');
        const anchor = anchorFor(el);
        const shared = anchor && anchor.lastElementChild && anchor.lastElementChild.classList.contains('fold-help-btn')
            ? anchor.lastElementChild : null;
        const btn = shared || makeButton(el);
        BUTTONS.set(el, btn);
        TARGETS_OF.set(btn, [...(TARGETS_OF.get(btn) || []), el]);
        // ?는 늘 설명 **밖**에 둔다(칸 이름 끝, 못 찾으면 설명 바로 앞) - 코드가 설명 글을 통째로 바꿔도 ?가 지워지지 않는다.
        if (anchor) {
            el.classList.add('fold-help-away');
            if (!shared) anchor.append(btn);
        } else {
            el.before(btn);
        }
        // 코드가 설명을 숨기면(종류에 안 맞는 설명) ?도 숨긴다 - 이 ?가 여닫는 설명이 모두 숨었을 때만.
        const sync = () => syncButton(BUTTONS.get(el));     // ?를 떼어 따로 달았으면 새 ?를 따른다
        sync();
        if (typeof MutationObserver !== 'undefined') {
            new MutationObserver(sync).observe(el, { attributes: true, attributeFilter: ['style', 'hidden'] });
        }
    }

    /** '<span><b>이름</b> — 긴 설명</span>'(체크 상자 줄)처럼 이름과 설명이 한 덩어리인 것: 굵은 이름 뒤를 떼어 낸다. */
    function splitLeadTails(container) {
        const tails = [];
        // data-fold-tail: 굵은 첫 줄(경고 제목 같은 것)은 보이게 두고 뒤 설명만 접는다.
        container.querySelectorAll('span:not([class]), [data-fold-tail], p, div').forEach(span => {
            if (!span.matches('span:not([class]), [data-fold-tail]') && !warningLead(span)) return;
            if (span.closest('.fold-help, ' + SKIP_AREAS.replace(', [data-no-fold]', '')) || span.querySelector(CONTROLS)) return;
            if (span.closest('[data-no-fold]')) return;
            if (span.querySelector(':scope > .fold-tail, .fold-help')) return;  // 이미 떼어 냈거나 안에 접힌 설명이 있다
            const nodes = [...span.childNodes];
            const first = nodes.findIndex(n => !(n.nodeType === 3 && !n.textContent.trim()));
            const lead = nodes[first];
            if (!lead || lead.nodeType !== 1 || !/^(B|STRONG)$/.test(lead.tagName)) return;
            const rest = nodes.slice(first + 1);
            const restText = rest.map(n => n.textContent).join('').replace(/\s+/g, '');
            if (restText.replace(/^[—:·-]+/, '').length < MIN_CHARS) return;
            const tail = document.createElement('span');
            tail.className = 'fold-tail';
            rest.forEach(n => tail.append(n));
            span.append(tail);
            // 꼬리 앞의 '—'·':'는 접힌 동안 이름 뒤에 덩그러니 남지 않게 꼬리 안에 그대로 둔다.
            tails.push(tail);
        });
        return tails;
    }

    /** 코드가 칸 이름·창 제목 글을 통째로 바꾸면 거기 붙은 ?가 지워진다 - 다시 붙인다(설명만 접히고 ?가 없으면 못 연다). */
    function reattach(container) {
        container.querySelectorAll('.fold-help').forEach(el => {
            const btn = BUTTONS.get(el);
            if (!btn) return;
            // 설명은 보일 차례인데 ?가 붙은 칸 이름 줄이 숨었다(종류를 바꿔 그 줄만 숨김) - ?를 설명 바로 앞으로 옮긴다.
            const shouldShow = el.parentElement && el.parentElement.offsetParent !== null && rendersWhenOpen(el);
            if (btn.isConnected && shouldShow && btn.offsetParent === null) {
                el.classList.remove('fold-help-away');
                const group = TARGETS_OF.get(btn) || [el];
                if (group.length > 1) {
                    // 다른 설명과 함께 쓰던 ?다 - 이 설명만 떼어 제 ?를 따로 단다.
                    TARGETS_OF.set(btn, group.filter(t => t !== el));
                    const own = makeButton(el);
                    BUTTONS.set(el, own);
                    TARGETS_OF.set(own, [el]);
                    el.before(own);
                } else {
                    btn.hidden = false;
                    el.before(btn);
                }
                return;
            }
            if (btn.isConnected) return;
            const anchor = el.classList.contains('fold-tail')
                ? el.parentElement && el.parentElement.querySelector(':scope > b, :scope > strong')
                : anchorFor(el);
            if (anchor) anchor.append(btn);
            else el.before(btn);
        });
    }

    function apply(container) {
        if (!container) return 0;
        reattach(container);
        const picked = PICKED_TARGETS.some(sel => container.matches(sel));
        const list = candidates(container, picked);
        list.forEach(fold);
        const tails = picked ? [] : splitLeadTails(container);
        tails.forEach(tail => {
            if (tail.classList.contains('fold-help')) return;
            tail.classList.add('fold-help');
            const lead = tail.parentElement.querySelector(':scope > b, :scope > strong');
            const btn = makeButton(tail);
            BUTTONS.set(tail, btn);
            TARGETS_OF.set(btn, [tail]);
            tail.classList.add('fold-help-away');
            lead.append(btn);
        });
        // 창 상태가 바뀌어 모양 규칙만으로 숨은 설명(코드는 hidden·style을 건드리지 않음)도 ?를 맞춘다.
        container.querySelectorAll('.fold-help-btn').forEach(syncButton);
        return list.length + tails.length;
    }

    // 창을 열 때 코드가 채우는 설명(처음엔 비어 있던 칸)도 접는다 - 창 안 글이 바뀌면 잠시 뒤 다시 훑는다.
    const WATCHED = new WeakSet();
    function watch(container) {
        if (!container || WATCHED.has(container) || typeof MutationObserver === 'undefined') return;
        WATCHED.add(container);
        let timer = null;
        new MutationObserver(records => {
            const ours = r => (r.type === 'childList' && r.addedNodes.length > 0
                && [...r.addedNodes].every(n => n.nodeType === 1 && (n.classList.contains('fold-help-btn') || n.classList.contains('fold-help-link'))))
                || (r.type === 'attributes' && r.target.classList
                    && (r.target.classList.contains('fold-help-btn') || r.target.classList.contains('fold-help-link')));
            if (records.every(ours)) return;                            // ?를 붙인 것뿐이면 다시 훑지 않는다
            clearTimeout(timer);
            timer = setTimeout(() => apply(container), 50);
        }).observe(container, {
            childList: true, subtree: true, characterData: true,
            attributes: true, attributeFilter: ['style', 'hidden'],     // 창을 열거나 종류를 바꿔 줄이 숨고 보일 때
        });
    }

    function applyAll(doc) {
        let n = 0;
        TARGETS.concat(PICKED_TARGETS).forEach(sel => {
            const container = (doc || document).querySelector(sel);
            n += apply(container);
            watch(container);
        });
        return n;
    }

    const api = { TARGETS, PICKED_TARGETS, HELP_MAP, helpTopicFor: btn => helpTopicFor(btn), MIN_CHARS, isExplanation, candidates, apply, applyAll, setOpen };
    root.HelpFold = api;
    if (typeof module !== 'undefined' && module.exports) module.exports = api;
    if (typeof document !== 'undefined' && document.addEventListener) {
        if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', () => applyAll());
        else applyAll();
    }
})(typeof window !== 'undefined' ? window : globalThis);
