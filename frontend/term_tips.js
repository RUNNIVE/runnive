// SPDX-FileCopyrightText: 2026 ORNel
// SPDX-License-Identifier: GPL-3.0-only
// 🏷 낱말 설명(2026-11-28 화면 글 규칙, CLAUDE.md "화면 글은 짧은 낱말로").
//
// 화면에는 1~2낱말만 두고, 그 낱말에 마우스를 잠시 올리면(또는 키보드로 옮겨 가면) 작은 설명 상자가 뜬다.
// 상자에는 ① 누르면 무엇이 되는지 짧게 ② 더 알고 싶을 때 갈 도움말 자리("도움말 › AI Computer Use › 8. 상태 표시")가
// 들어가고, 그 줄을 누르면 도움말 창이 그 카드를 펼친 채 열린다.
//
// 쓰는 법: 요소에 data-tip="열쇠"를 단다. 그때그때 달라지는 한 줄(예: 이 단계가 검토 필요인 까닭)은 data-tip-extra에.
//   RunTips.attrs('cu.rv.review')  →  ' data-tip="cu.rv.review"'
//   RunTips.attrs('cu.rv.review', '창을 옮기면 빗나갑니다')
// 글은 humanize-korean 기준으로 쓴다: 번역투·괄호 설명·"~할 수 있습니다" 되풀이 없이, 누르면 무엇이 되는지부터.
// 도움말 자리는 [칸, 주제 제목]으로 적는다. 번호는 도움말 카드 순서에서 그때 센다(카드를 옮겨도 틀리지 않게).
// tests/test_term_tips.js가 열쇠·도움말 제목이 실제로 있는지 본다.
(function () {
    'use strict';

    const CU = 'help-cu';
    // help = [도움말 칸, 주제 제목, 그 주제에서 칠해 줄 줄의 굵은 낱말(없어도 된다)]
    const T = (tip, help) => ({ tip, help });

    const TIPS = {
        // ── 🤖 매크로로 만들기: 단계 이름 옆 상태 ──
        'cu.rv.confirmed': T('기록대로 매크로에 들어가는 단계입니다.', [CU, '상태 표시']),
        'cu.rv.review': T('클릭 위치가 빗나갈 수 있는 단계입니다. 아래의 [그대로 사용]이나 [이 단계 제외]를 누르세요.', [CU, '상태 표시', '확인 필요']),
        'cu.rv.choose': T('사용자가 선택해야 하는 단계입니다. 아래 버튼 가운데 하나를 누르세요.', [CU, '상태 표시', '선택 필요']),
        'cu.rv.unconvertible': T('RUNNIVE가 다시 할 수 없는 단계입니다. 필요 없으면 아래의 [이 단계 제외]를 누르세요.', [CU, '상태 표시', '변환 불가']),
        'cu.rv.removed': T('매크로에 추가하지 않는 단계입니다. 추가하려면 이 줄의 [다시 추가]를 누르세요.', [CU, '상태 표시', '제외함']),
        'cu.rv.irreversible': T('전송이나 삭제처럼 실행한 뒤 되돌리기 어려운 동작일 수 있습니다. 리허설에서는 실제로 실행하지 않습니다.', [CU, '상태 표시', '되돌리기 어려움']),

        // ── 단계를 다시 하는 방법([수정]을 누르면 보인다) ──
        'cu.how.window_relative': T('창 안의 같은 위치를 누릅니다. 창을 이동해도 올바른 위치를 클릭합니다.', [CU, '창 보정·창 제목', '창에 맞추기']),
        'cu.how.desktop_point': T('기록할 때와 같은 화면 위치를 누릅니다. 창을 이동하면 잘못된 위치를 누릅니다.', [CU, '상태 표시', '확인 필요']),
        'cu.how.browser_locator': T('웹페이지에서 버튼이나 입력란을 찾아 클릭합니다. 위치가 변경돼도 찾습니다.', [CU, '상태 표시']),
        'cu.how.type_at_focus': T('지금 커서가 있는 칸에 텍스트를 입력합니다.', [CU, '입력값']),
        'cu.how.key': T('키를 누릅니다.', [CU, '상태 표시']),
        'cu.how.scroll': T('화면을 스크롤합니다.', [CU, '상태 표시']),
        'cu.how.scroll_here': T('마우스가 있는 위치에서 화면을 스크롤합니다.', [CU, '상태 표시']),
        'cu.how.drag': T('마우스를 누른 채 드래그해 이동합니다.', [CU, '상태 표시']),
        'cu.how.launch': T('프로그램을 켭니다.', [CU, '결정 버튼', '프로그램 위치 입력']),
        'cu.how.browser_goto': T('웹 페이지를 엽니다.', [CU, '결정 버튼', '웹 주소 입력']),
        'cu.how.shell': T('AI가 실행한 명령을 똑같이 다시 실행합니다.', [CU, '결정 버튼', '내용 보고 추가']),
        'cu.how.wait': T('잠시 대기합니다.', [CU, '상태 표시']),
        'cu.how.desktop_element': T('프로그램 창 안의 버튼이나 입력란을 이름으로 찾아서 누릅니다. 창을 이동해도 찾습니다.', [CU, '창 보정·창 제목']),
        'cu.how.desktop_element_value': T('프로그램 창 안의 입력란을 이름으로 찾아서 텍스트를 입력합니다.', [CU, '입력값']),
        'cu.how.human_check': T('매크로가 정지하고 사용자에게 확인을 받습니다.', [CU, 'AI 판단·사용자 확인', '사용자에게 질문한 뒤 실행']),

        // ── 단계 단추: 이 글은 단추 옆에 그대로 보인다(main.js cuReviewRow) ──
        'cu.op.accept': T('이 단계를 기록대로 매크로에 추가합니다.', [CU, '결정 버튼', '그대로 사용']),
        'cu.op.drop': T('매크로가 이 단계를 실행하지 않고 다음 단계를 실행합니다.', [CU, '결정 버튼', '이 단계 제외']),
        'cu.op.agent': T('이 단계를 하기 전에 AI에게 질문하고, 답에 따라 진행합니다. 실행할 때마다 AI에게 요청합니다.', [CU, 'AI 판단·사용자 확인', 'AI에게 질문한 뒤 실행']),
        'cu.op.human': T('이 단계를 하기 전에 매크로가 정지하고 화면에 질문을 표시합니다.', [CU, 'AI 판단·사용자 확인', '사용자에게 질문한 뒤 실행']),
        'cu.op.fixed': T('확인하지 않고 기록대로 합니다.', [CU, 'AI 판단·사용자 확인', '항상 똑같이 하기']),
        'cu.op.human_check': T('매크로가 여기서 정지하고 화면에 질문을 표시합니다. 직접 할 작업을 완료한 뒤 질문에 답하면 계속 실행합니다.', [CU, 'AI 판단·사용자 확인', '사용자에게 질문한 뒤 실행']),
        'cu.op.launch': T('실행할 프로그램 파일의 위치를 입력합니다. 매크로가 입력한 프로그램을 실행합니다.', [CU, '결정 버튼', '프로그램 위치 입력']),
        'cu.op.start_url': T('매크로가 먼저 열 웹 페이지의 주소를 입력합니다.', [CU, '결정 버튼', '웹 주소 입력']),
        'cu.op.continue_page': T('주소를 새로 열지 않고, 앞 단계에서 연 웹 페이지에서 합니다. 열려 있는 매크로에 추가할 때만 사용할 수 있습니다.', [CU, '결정 버튼', '웹 주소 입력']),
        'cu.op.input_run': T('매크로를 시작할 때마다 텍스트를 직접 입력합니다.', [CU, '입력값', '실행할 때마다 입력받기']),
        'cu.op.input_literal': T('AI가 입력한 텍스트를 매크로에 저장하고 항상 같은 텍스트를 입력합니다.', [CU, '입력값', '기록한 텍스트 그대로 입력']),
        'cu.op.shell': T('AI가 실행한 명령과 수정한 파일의 내용을 표시합니다. 확인한 뒤 매크로에 추가할지 정합니다.', [CU, '결정 버튼', '내용 보고 추가']),
        'cu.op.dialog_title': T('프로그램 위에 따로 표시된 창 안을 누른 단계입니다. 창의 제목을 입력하면 지정한 창 안의 같은 위치를 누릅니다.', [CU, '결정 버튼', '누를 창 제목 입력']),
        'cu.op.check_file': T('이 단계 뒤에 생겨야 하는 파일의 위치를 입력합니다. 5초 안에 생기지 않으면 매크로가 정지합니다.', [CU, '결과 확인', '파일이 생겼는지 확인하기']),
        'cu.how.file': T('AI가 수정한 파일을 똑같이 다시 수정합니다.', [CU, '상태 표시']),
        'cu.how.reask': T('입력해 둔 글을 AI에게 전송해 같은 일을 다시 요청합니다. 전송하기 전에 매번 확인합니다.', [CU, 'AI에게 다시 요청']),
        'cu.op.reask': T('AI에게 요청 내용의 초안을 엽니다. 수정해서 사용하면 이 단계가 AI에게 작업을 요청하는 단계가 됩니다.', [CU, 'AI에게 다시 요청']),

        // ── 질문 칸(AI 판단·사람 확인) ──
        'cu.q.prompt': T('매크로가 이 단계 앞에서 AI에게 전송하는 질문입니다.', [CU, 'AI 판단·사용자 확인', 'AI에게 질문한 뒤 실행']),
        'cu.q.output': T('예/아니오는 ‘아니오’면 매크로가 정지합니다. 나머지 둘은 답을 변수에 저장합니다.', [CU, 'AI 판단·사용자 확인', '답의 종류']),
        'cu.q.ask': T('선택하지 않으면 RUNNIVE에 연결된 AI에게 질문하고, 연결된 AI가 없으면 사용자에게 질문합니다. 바로 앞 단계에서 사용한 창만 스크린샷으로 전송합니다.', [CU, 'AI 판단·사용자 확인', '질문 대상']),
        'cu.q.human': T('매크로가 이 단계 앞에서 정지하고 화면에 표시하는 질문입니다.', [CU, 'AI 판단·사용자 확인', '사용자에게 질문한 뒤 실행']),
        'cu.q.into': T('답을 저장할 변수의 이름입니다. 이 값은 웹 페이지에서 누를 대상이나 입력할 텍스트에 사용합니다.', [CU, 'AI 판단·사용자 확인', '답의 종류']),
        'cu.q.options': T('선택할 수 있는 답을 한 줄에 하나씩 입력합니다.', [CU, 'AI 판단·사용자 확인', '답의 종류']),

        // ── 입력값·리허설 ──
        'cu.in.secret': T('비밀번호처럼 보이는 텍스트라서 매크로에 저장하지 않고 실행할 때마다 입력받습니다.', [CU, '입력값', '비밀 입력']),
        'cu.in.mode': T('[실행할 때마다 입력받기]는 매크로를 시작할 때 텍스트를 입력하고, [기록한 텍스트 그대로 입력]은 AI가 입력한 텍스트를 매크로에 저장합니다.', [CU, '입력값']),
        'cu.rh.head': T('마우스와 키보드를 움직이지 않고 단계의 순서만 확인합니다. 전송·삭제도 실제로 실행하지 않습니다.', [CU, '리허설과 저장', '리허설']),

        // ── 액션 수정 창 ──
        'act.irreversible': T('실행 중 AI가 진행 방향을 정했다면 이 액션 앞에서 정지하고 확인합니다. 자동은 이름의 전송·삭제·결제 같은 말로 추정합니다.',
            ['help-action', '되돌릴 수 없는 액션']),

        // ── 홈의 액션 추가 단추(2026-12-27): 하는 일만 한두 문장. 도움말 줄은 붙이지 않는다(짧게 읽고 바로 누르게) ──
        'add.single': T('마우스 왼쪽 버튼으로 클릭합니다. 클릭할 위치에 마우스를 두고 F8을 누르면 추가됩니다.'),
        'add.right': T('마우스 오른쪽 버튼으로 클릭합니다. 클릭할 위치에 마우스를 두고 F8을 누르면 추가됩니다.'),
        'add.middle': T('마우스 휠을 눌러 클릭합니다. 링크를 새 탭으로 열 때 사용합니다.'),
        'add.multi': T('여러 위치를 순서대로 클릭합니다. 위치마다 F8을 누르고, 모두 선택했으면 Esc를 누르세요.'),
        'add.drag': T('마우스를 누른 채 이동합니다. 시작 위치와 끝 위치에서 F8을 한 번씩 누르세요.'),
        'add.scroll': T('화면을 위아래로 스크롤합니다. 마우스 휠을 스크롤한 만큼 추가됩니다.'),
        'add.key': T('Enter나 Ctrl+C 같은 키를 누릅니다. 문장을 입력하려면 텍스트 붙여넣기를 사용하세요.'),
        'add.paste': T('미리 작성한 문장을 커서 위치에 붙여넣습니다.'),
        'add.find': T('화면에서 지정한 이미지나 텍스트를 찾아 클릭합니다. 위치가 변경되는 버튼에 사용합니다.'),
        'add.element': T('앱 창의 버튼이나 입력란을 이름으로 찾아 클릭하거나 값을 입력합니다.'),
        'add.inspector': T('화면에서 선택한 창과 버튼의 이름, 종류, 위치를 확인합니다. 액션은 추가되지 않습니다.'),
        'add.close': T('지정한 창을 닫습니다.'),
        'add.window': T('지정한 창의 크기와 위치를 변경하거나 최대화·최소화합니다.'),
        'add.window_wait': T('지정한 창이 화면에 나타날 때까지 다음 액션을 실행하지 않고 대기합니다.'),
        'add.screenshot': T('현재 화면을 이미지 파일로 저장합니다.'),
        'add.launch': T('프로그램이나 파일을 엽니다. 프로그램이 종료되기 전에 다음 액션을 실행합니다.'),
        'add.process': T('프로그램이 실행 중인지 확인하거나 실행 중인 프로그램을 종료합니다.'),
        'add.browser': T('웹페이지를 열고 버튼을 클릭하거나 텍스트를 입력하고 내용을 읽습니다.'),
        'add.command': T('PowerShell 같은 명령을 실행하고, 명령이 종료될 때까지 대기합니다.'),
        'add.value': T('화면이나 클립보드의 텍스트를 변수에 저장합니다. 저장한 값은 다음 액션에서 사용합니다.'),
        'add.text': T('변수에 저장한 텍스트를 변환합니다. 예: "12,340원"에서 숫자만 추출'),
        'add.file': T('파일과 폴더를 복사·이동·삭제하거나 이름을 변경합니다.'),
        'add.notify': T('매크로 실행 중에 지정한 내용으로 알림을 전송합니다.'),
        'add.seconds': T('마지막 액션을 실행한 뒤 대기할 시간을 초 단위로 설정합니다.'),
        'add.condition': T('이미지·텍스트·시각 같은 조건을 만듭니다. 만든 조건은 조건 대기와 조건 분기에서 사용합니다.'),
        'add.schedule': T('평일 9시처럼 지정한 시각마다 이 매크로를 자동으로 실행합니다.'),
        'add.cycle': T('사이클은 함께 실행하는 액션의 묶음입니다. 새 액션은 선택한 사이클의 마지막에 추가됩니다.'),
        'add.place': T('선택을 해제하면 새 액션을 액션 관리 탭에만 저장하고 실행하지 않습니다.'),
        'add.wait_if': T('조건이 맞을 때까지 다음 액션을 실행하지 않고 대기합니다. 추가할 위치는 다음 창에서 선택합니다.'),
        'add.branch': T('조건을 한 번 확인해 결과에 따라 다른 동작을 실행합니다. 추가할 위치는 다음 창에서 선택합니다.'),
    };

    function escAttr(text) {
        return String(text).replace(/&/g, '&amp;').replace(/"/g, '&quot;').replace(/</g, '&lt;').replace(/>/g, '&gt;');
    }

    /** 요소에 붙일 속성 글. 열쇠가 없으면 빈 글(설명 없이 낱말만 보인다 - 화면이 깨지지 않게). */
    function attrs(key, extra) {
        if (!TIPS[key]) return '';
        return ` data-tip="${escAttr(key)}"` + (extra ? ` data-tip-extra="${escAttr(extra)}"` : '');
    }

    // ── 상자 띄우기 ──────────────────────────────────────────────────────────
    const SHOW_DELAY = 500;     // '적당히 오래' - 지나가며 스친 것으로는 뜨지 않게
    const HIDE_DELAY = 250;     // 상자로 마우스를 옮기는 동안 사라지지 않게(도움말 줄을 누를 수 있어야 한다)
    let box = null;
    let showTimer = null;
    let hideTimer = null;
    let current = null;

    function ensureBox() {
        if (box) return box;
        box = document.createElement('div');
        box.className = 'term-tip';
        box.id = 'term-tip';
        box.setAttribute('role', 'tooltip');
        box.hidden = true;
        box.addEventListener('mouseenter', () => clearTimeout(hideTimer));
        box.addEventListener('mouseleave', () => scheduleHide());
        box.addEventListener('click', event => {
            const link = event.target.closest('[data-tip-help]');
            if (!link) return;
            const [pane, title, focus] = JSON.parse(link.dataset.tipHelp);
            const anchor = current;
            hide();
            // 하던 작업(적던 글·스크롤·보던 낱말)을 잡아 두고 간다 - 돌아오면 그대로(main.js saveWorkSpot·returnToWork).
            window.api?.saveWorkSpot?.(anchor);
            window.api?.openHelpTopicByTitle?.(pane, title, { fromWork: true, focus });
        });
        document.body.appendChild(box);
        return box;
    }

    /** 액션을 사용하는 사이클 이름 목록(data-tip-uses="액션 id"). 이름은 누를 수 있다. */
    function fillUses(el) {
        const info = window.api?.actionUsageTip?.(el.dataset.tipUses);
        if (!info || !info.items.length) return false;
        const b = ensureBox();
        b.textContent = '';
        const head = document.createElement('p');
        head.className = 'term-tip-extra';
        head.textContent = info.title;
        const list = document.createElement('div');
        list.className = 'term-tip-uses';
        info.items.forEach(item => {
            const btn = document.createElement('button');
            btn.type = 'button';
            btn.className = 'term-tip-help';
            btn.textContent = item.label + (item.count ? ` · ${item.count}` : '');
            btn.addEventListener('click', () => { hide(); item.go(); });
            list.appendChild(btn);
        });
        b.append(head, list);
        return true;
    }

    function fill(el) {
        if (el.dataset.tipUses) return fillUses(el);
        const entry = TIPS[el.dataset.tip];
        if (!entry) return false;
        const b = ensureBox();
        b.textContent = '';
        const extra = el.dataset.tipExtra;
        if (extra) {
            const p = document.createElement('p');
            p.className = 'term-tip-extra';
            p.textContent = extra;
            b.appendChild(p);
        }
        const p = document.createElement('p');
        p.textContent = entry.tip;
        b.appendChild(p);
        const ref = entry.help && window.api?.helpTopicRef?.(entry.help[0], entry.help[1]);
        if (ref) {
            const link = document.createElement('button');
            link.type = 'button';
            link.className = 'term-tip-help';
            link.dataset.tipHelp = JSON.stringify(entry.help);
            link.textContent = '도움말 › ' + ref;
            b.appendChild(link);
            // 도움말을 보러 가면 하던 것이 날아갈까 봐 망설이지 않게.
            const note = document.createElement('p');
            note.className = 'term-tip-note';
            note.textContent = '도움말을 열어도 입력 중이던 내용은 유지됩니다.';
            b.appendChild(note);
        }
        return true;
    }

    function place(el) {
        const r = el.getBoundingClientRect();
        const b = box;
        b.style.left = '0px';
        b.style.top = '0px';
        const w = b.offsetWidth;
        const h = b.offsetHeight;
        let left = Math.min(Math.max(8, r.left), window.innerWidth - w - 8);
        let top = r.bottom + 6;
        if (top + h > window.innerHeight - 8) top = Math.max(8, r.top - h - 6);
        b.style.left = left + 'px';
        b.style.top = top + 'px';
    }

    function show(el) {
        clearTimeout(hideTimer);
        if (!el.isConnected || !fill(el)) return;
        current = el;
        box.hidden = false;
        place(el);
        el.setAttribute('aria-describedby', 'term-tip');
    }

    function hide() {
        clearTimeout(showTimer);
        clearTimeout(hideTimer);
        if (box) box.hidden = true;
        if (current) current.removeAttribute('aria-describedby');
        current = null;
    }

    function scheduleHide() {
        clearTimeout(hideTimer);
        hideTimer = setTimeout(hide, HIDE_DELAY);
    }

    function targetOf(event) {
        return event.target && event.target.closest ? event.target.closest('[data-tip], [data-tip-uses]') : null;
    }

    document.addEventListener('mouseover', event => {
        const el = targetOf(event);
        if (!el) return;
        if (el === current) { clearTimeout(hideTimer); return; }
        clearTimeout(showTimer);
        showTimer = setTimeout(() => show(el), SHOW_DELAY);
    });
    document.addEventListener('mouseout', event => {
        const el = targetOf(event);
        if (!el || (event.relatedTarget && el.contains(event.relatedTarget))) return;
        clearTimeout(showTimer);
        if (el === current) scheduleHide();
    });
    // 키보드로 옮겨 가도 뜬다(마우스를 못 쓰는 사람).
    document.addEventListener('focusin', event => {
        const el = targetOf(event);
        // 마우스로 누를 때도 포커스가 온다 - 그때 띄우면 누른 결과를 가린다. 키보드로 왔을 때만.
        const byKeyboard = el && (() => { try { return el.matches(':focus-visible'); } catch (e) { return false; } })();
        if (byKeyboard) show(el); else if (current && !(box && box.contains(event.target))) hide();
    });
    document.addEventListener('keydown', event => {
        if (event.key !== 'Escape' || !current) return;
        const back = box && box.contains(document.activeElement) ? current : null;
        hide();
        if (!back) return;
        // 그사이 목록을 다시 그렸으면 같은 액션의 새 버튼으로 간다. 돌아간 포커스가 목록을 다시 열지 않게 한 번 더 닫는다.
        const to = back.isConnected ? back : document.querySelector(`[data-tip-uses="${CSS.escape(back.dataset.tipUses || '')}"]`);
        to?.focus();
        hide();
    });
    // 이름 목록은 눌러도 바로 열린다. 키보드(Enter)로 열면 첫 이름으로 간다.
    document.addEventListener('click', event => {
        const el = event.target?.closest?.('[data-tip-uses]');
        if (!el) return;
        clearTimeout(showTimer);
        show(el);
        if (event.detail === 0) box?.querySelector('.term-tip-uses button')?.focus();
    });
    // 보던 낱말이 함께 움직이는 스크롤일 때만 닫는다 - 다른 목록이 저절로 넘어가는 것으로 닫히면 도움말 줄을 누를 틈이 없다.
    document.addEventListener('scroll', event => {
        if (!current) return;
        const t = event.target;
        if (t === document || t === document.documentElement || t === document.body || (t.contains && t.contains(current))) hide();
    }, true);
    // 누르면 설명은 접는다 - 누른 결과를 가리지 않게.
    document.addEventListener('mousedown', event => {
        if (current && !(box && box.contains(event.target))) hide();
    });

    window.RunTips = { TIPS, attrs, hide };
})();
