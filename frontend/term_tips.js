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
    const T = (tip, help) => ({ tip, help });

    const TIPS = {
        // ── 🤖 실행 단위로 만들기: 머리 ──
        'cu.rv.back': T('작업 목록으로 돌아갑니다. 지금까지 고른 것은 그대로 남습니다.', [CU, '실행 단위로 만들기']),
        'cu.rv.title': T('AI가 한 작업을 검토해서 사이클이나 액션으로 만드는 화면입니다.', [CU, '실행 단위로 만들기']),
        'cu.rv.steps': T('이번에 옮길 단계 수입니다. 접힌 단계와 실패한 동작은 세지 않습니다.', [CU, '옮기지 않는 것']),
        'cu.rv.confirmed': T('기록에 근거가 있어서 그대로 옮기는 단계입니다. 손대지 않아도 됩니다.', [CU, '상태 표시']),
        'cu.rv.review': T('그대로 옮기면 빗나갈 수 있는 단계입니다. 그대로 쓸지, 뺄지 골라 주세요.', [CU, '상태 표시']),
        'cu.rv.unconvertible': T('RUNNIVE 동작으로 옮길 방법이 없는 단계입니다. 빼거나 다른 방법을 고릅니다.', [CU, '상태 표시']),
        'cu.rv.removed': T('뺀 단계입니다. 되돌리기를 누르면 다시 들어갑니다.', [CU, '상태 표시']),
        'cu.rv.input': T('실행할 때마다 값이 달라질 수 있는 입력입니다. 실행 입력과 고정값 가운데 하나를 고릅니다.', [CU, '입력값']),
        'cu.rv.screen': T('바로 앞 화면에 보였던 글자를 넣은 단계입니다. 매번 화면에서 읽어야 하면 AI 판단이나 사람 확인을 넣으세요.', [CU, '입력값']),
        'cu.rv.hint': T('AI가 화면을 여러 번 살핀 뒤에 한 동작입니다. 대개 확인이라 저장을 막지 않습니다.', [CU, '입력값']),
        'cu.rv.remaining': T('아직 정하지 않은 단계 수입니다. 0이 돼야 리허설과 저장을 합니다.', [CU, '상태 표시']),
        'cu.rv.done': T('모든 단계를 정했습니다. 리허설로 흐름을 보거나 바로 저장하세요.', [CU, '리허설과 저장']),
        'cu.rv.next': T('아직 정하지 않은 다음 단계로 갑니다.', [CU, '결정 단추']),
        'cu.rv.dropUnconv': T('아직 아무것도 고르지 않은 변환 불가 단계를 한꺼번에 뺍니다. 되돌리기로 하나씩 살립니다.', [CU, '결정 단추']),
        'cu.rv.need': T('이 단계는 골라야 저장할 수 있습니다.', [CU, '결정 단추']),
        'cu.rv.irreversible': T('보내기·지우기처럼 한 번 하면 되돌리기 어려운 동작일 수 있습니다. 리허설에서는 실제로 하지 않습니다.', [CU, '리허설과 저장']),

        // ── 안내 줄 ──
        'cu.rv.calMeasured': T('그 창을 실제로 재서 좌표를 맞췄습니다.', [CU, '창 보정·창 제목']),
        'cu.rv.calGuess': T('창 배율과 제목 표시줄 높이를 짐작한 상태입니다. 그 창이 열려 있으면 보정을 눌러 재 주세요.', [CU, '창 보정·창 제목']),
        'cu.rv.calBtn': T('지금 열린 그 창의 크기를 재서 좌표를 맞춥니다. 창을 옮기거나 누르지는 않습니다.', [CU, '창 보정·창 제목']),
        'cu.rv.windows': T('‘창 안에서’가 찾을 창 제목이 매크로에 저장됩니다. 제목에 문서 이름이 들어 있을 수 있으니 한 번 보세요.', [CU, '창 보정·창 제목']),
        'cu.rv.windowBtn': T('저장될 창 제목을 보고 고칩니다. 처음에는 프로그램 이름만 넣어 둡니다.', [CU, '창 보정·창 제목']),
        'cu.rv.script': T('AI가 페이지 안 코드로 한 일은 다시 돌릴 수 없어서 옮기지 않습니다. 그 일이 페이지를 바꿨다면 뒤 단계에서 멈출 수 있으니 리허설로 보세요.', [CU, '옮기지 않는 것']),
        'cu.rv.skipped': T('실패한 동작, 그리고 AI가 둘러보거나 다시 하기 전에 해 본 단계는 옮기지 않습니다. 지운 것은 아니고 목록에서 펼쳐 볼 수 있습니다.', [CU, '옮기지 않는 것']),
        'cu.rv.warnings': T('옮기면서 알아 둘 점입니다. 저장을 막지는 않습니다.', [CU, '옮기지 않는 것']),

        // ── 단계를 어떻게 다시 하나(단계 이름 옆) ──
        'cu.how.window_relative': T('창 안의 같은 자리를 누릅니다. 창을 옮겨도 따라갑니다.', [CU, '상태 표시']),
        'cu.how.desktop_point': T('기록할 때 화면의 그 자리를 그대로 누릅니다. 창을 옮기면 빗나갑니다.', [CU, '상태 표시']),
        'cu.how.browser_locator': T('웹 페이지에서 그 단추나 칸을 찾아서 누릅니다. 자리가 바뀌어도 찾아갑니다.', [CU, '상태 표시']),
        'cu.how.type_at_focus': T('지금 커서가 있는 칸에 글자를 넣습니다.', [CU, '상태 표시']),
        'cu.how.key': T('키를 누릅니다.', [CU, '상태 표시']),
        'cu.how.scroll': T('화면을 굴립니다.', [CU, '상태 표시']),
        'cu.how.scroll_here': T('마우스가 있는 자리에서 화면을 굴립니다.', [CU, '상태 표시']),
        'cu.how.drag': T('누른 채 끌어서 옮깁니다.', [CU, '상태 표시']),
        'cu.how.launch': T('프로그램을 켭니다.', [CU, '상태 표시']),
        'cu.how.browser_goto': T('웹 페이지를 엽니다.', [CU, '상태 표시']),
        'cu.how.shell': T('명령을 돌리는 셸 단계가 됩니다.', [CU, '상태 표시']),
        'cu.how.wait': T('잠시 기다립니다.', [CU, '상태 표시']),
        'cu.how.desktop_element': T('앱 창 안의 단추나 칸을 종류와 이름으로 찾아서 누릅니다. 창을 옮겨도 찾아갑니다.', [CU, '상태 표시']),
        'cu.how.desktop_element_value': T('앱 창 안의 입력칸을 종류와 이름으로 찾아서 값을 넣습니다.', [CU, '상태 표시']),
        'cu.how.human_check': T('사람에게 확인을 받고 넘어갑니다.', [CU, '상태 표시']),

        // ── 결정 단추 ──
        'cu.op.accept': T('이 단계를 지금 모습 그대로 넣습니다.', [CU, '결정 단추']),
        'cu.op.drop': T('이 단계를 넣지 않습니다. 되돌리기로 다시 넣을 수 있습니다.', [CU, '결정 단추']),
        'cu.op.agent': T('이 동작 앞에 AI에게 묻는 단계를 넣습니다. 누르면 질문을 적는 칸이 열립니다.', [CU, 'AI 판단·사람 확인']),
        'cu.op.human': T('이 동작 앞에서 멈추고 사람에게 묻습니다. 누르면 질문을 적는 칸이 열립니다.', [CU, 'AI 판단·사람 확인']),
        'cu.op.fixed': T('묻지 않고 기록대로 늘 같은 동작을 합니다.', [CU, 'AI 판단·사람 확인']),
        'cu.op.human_check': T('AI가 사람에게 넘겼던 자리입니다. 실행하다 여기서 멈추고 사람 확인을 받습니다.', [CU, 'AI 판단·사람 확인']),
        'cu.op.clear': T('이 단계에서 고른 것을 지우고 처음 상태로 돌립니다.', [CU, '결정 단추']),
        'cu.op.launch': T('켤 프로그램의 위치를 적습니다. 적으면 그 프로그램을 켜는 단계가 됩니다.', [CU, '결정 단추']),
        'cu.op.start_url': T('처음 열 웹 주소를 적습니다.', [CU, '결정 단추']),
        'cu.op.continue_page': T('새 주소를 열지 않고 앞 단계가 연 페이지에서 이어 갑니다. 지금 열린 매크로에 넣을 때만 됩니다.', [CU, '결정 단추']),
        'cu.op.input_run': T('실행할 때마다 값을 물어서 넣습니다.', [CU, '입력값']),
        'cu.op.input_literal': T('기록 때 넣은 글자를 매크로에 저장해 두고 늘 그대로 넣습니다.', [CU, '입력값']),
        'cu.op.shell': T('AI가 돌린 명령을 먼저 보여 주고, 확인하면 셸 단계로 옮깁니다.', [CU, '결정 단추']),
        'cu.op.dialog_title': T('저장 창처럼 따로 뜬 창 안을 누른 단계입니다. 그 창 제목을 적으면 그 창을 기준으로 누릅니다.', [CU, '창 보정·창 제목']),
        'cu.op.check_file': T('이 동작 뒤에 생겨야 할 파일 경로를 적습니다. 5초 안에 그 파일이 없으면 매크로가 멈춥니다.', [CU, '결과 확인']),
        'cu.rv.confirm': T('AI가 이 동작 뒤에 확인했던 글자입니다. 고르면 매크로도 그 글자가 뜰 때까지 기다리고, 안 뜨면 멈춥니다. 안 골라도 됩니다.', [CU, '결과 확인']),

        // ── 질문 칸(AI 판단·사람 확인) ──
        'cu.q.prompt': T('실행하다 이 자리에서 묻는 말입니다.', [CU, 'AI 판단·사람 확인']),
        'cu.q.output': T('예/아니오는 아니오면 멈춥니다. 후보 고르기와 글자는 답을 변수에 담습니다.', [CU, 'AI 판단·사람 확인']),
        'cu.q.ask': T('처음에는 연결된 AI에게 묻고, 답할 AI가 없으면 사람에게 묻습니다. 바로 앞에서 다룬 창만 사진으로 보냅니다. 창 없이 묻는 AI는 ⚙️ 설정에서 먼저 켜 두세요.', [CU, 'AI 판단·사람 확인']),
        'cu.q.human': T('실행하다 이 자리에서 앱이 사람에게 묻습니다.', [CU, 'AI 판단·사람 확인']),
        'cu.q.into': T('답을 담을 변수 이름입니다. 이 값은 웹 페이지 대상이나 입력할 글자에만 씁니다. 화면 좌표 클릭에는 예/아니오만 됩니다.', [CU, 'AI 판단·사람 확인']),
        'cu.q.options': T('고를 수 있는 답을 한 줄에 하나씩 적습니다.', [CU, 'AI 판단·사람 확인']),
        'cu.q.apply': T('이 질문을 이 단계 앞에 넣습니다.', [CU, 'AI 판단·사람 확인']),

        // ── 입력값 ──
        'cu.in.head': T('AI가 넣은 글자를 어떻게 받을지 정합니다. 원래 글자는 ‘값 저장’을 고른 칸만 매크로에 남습니다.', [CU, '입력값']),
        'cu.in.secret': T('비밀번호처럼 보이는 값이라 실행할 때마다 받고, 저장하지 않습니다.', [CU, '입력값']),
        'cu.in.mode': T('실행 때 입력은 돌릴 때마다 값을 묻고, 값 저장은 기록 때 글자를 매크로에 넣어 둡니다.', [CU, '입력값']),

        // ── 리허설·저장 ──
        'cu.rh.head': T('마우스와 키보드를 움직이지 않고 흐름만 돌려 봅니다. 보내기·지우기 같은 동작도 실제로 하지 않습니다.', [CU, '리허설과 저장']),
        'cu.rh.run': T('저장하기 전에 흐름만 돌려 봅니다. 마우스와 키보드는 움직이지 않습니다.', [CU, '리허설과 저장']),
        'cu.sv.open': T('어디에, 무엇으로 넣을지 고르는 칸을 엽니다.', [CU, '리허설과 저장']),
        'cu.sv.cycle': T('새 사이클로 만듭니다.', [CU, '리허설과 저장']),
        'cu.sv.action': T('액션 목록에만 넣습니다. 창 기준 클릭이나 판단 조건이 있으면 사이클로만 넣습니다.', [CU, '리허설과 저장']),
        'cu.sv.seq': T('전체 실행 순서 맨 끝에 넣습니다. 사이클이 여럿이거나 판단 조건이 있으면 꼭 넣습니다.', [CU, '리허설과 저장']),
        'cu.sv.norehearsal': T('리허설을 안 해도 저장은 됩니다.', [CU, '리허설과 저장']),
        'cu.sv.create': T('고른 곳에 만듭니다. 지금 열린 매크로에 넣었다면 💾 저장해야 파일에 남습니다.', [CU, '리허설과 저장']),

        // ── 액션 수정 창 ──
        'act.irreversible': T('실행 중 AI가 길을 정했다면 이 액션 앞에서 멈추고 묻습니다. 자동은 이름의 보내기·삭제·결제 같은 말로 짐작합니다.',
            ['help-action', '되돌릴 수 없는 액션']),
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
            const [pane, title] = JSON.parse(link.dataset.tipHelp);
            const anchor = current;
            hide();
            // 하던 작업(적던 글·스크롤·보던 낱말)을 잡아 두고 간다 - 돌아오면 그대로(main.js saveWorkSpot·returnToWork).
            window.api?.saveWorkSpot?.(anchor);
            window.api?.openHelpTopicByTitle?.(pane, title, { fromWork: true });
        });
        document.body.appendChild(box);
        return box;
    }

    function fill(el) {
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
            note.textContent = '도움말로 가도 하던 작업은 임시저장돼서 사라지지 않아요. 안심하고 읽고 오세요.';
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
        return event.target && event.target.closest ? event.target.closest('[data-tip]') : null;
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
    document.addEventListener('keydown', event => { if (event.key === 'Escape' && current) hide(); });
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
