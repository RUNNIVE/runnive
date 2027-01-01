// SPDX-FileCopyrightText: 2026 ORNel
// SPDX-License-Identifier: GPL-3.0-only
// 🎨 화면 이모지 → 선 아이콘 (2026-11-29 확정 디자인, frontend/icons/README.md)
//
// 화면 HTML(index.html)의 이모지는 이미 <span class="ui-icon ui-icon-…">으로 바꿔 두었다. 그런데 화면의 상당 부분은
// 프로그램이 그때그때 만든다(main.js 등 600곳 남짓 - 홈 목록 줄, 알림, 창 제목, 상태 글). 그 글을 한 곳씩 고치면
// 빠뜨리고, 같은 글이 textContent로도 innerHTML로도 쓰여 한 가지 방법으로는 바꿀 수 없다. 그래서 **그려진 뒤의 화면**을
// 본다: 새로 생기거나 바뀐 글 조각에서 이모지를 찾아 아이콘으로 바꾼다(MutationObserver).
//
// 지키는 것
// - 같은 이모지라도 바로 뒤 글로 아이콘을 고른다(🔍 리허설 → rehearse, 🔍 화면 인식 클릭 → find-click). 규칙은 아래 RULES -
//   docs/design/아이콘-목록표.md를 옮긴 것이다. 규칙에 없는 이모지(✕ ✓ 등 글자 기호)는 그대로 둔다.
// - 사용자가 지은 이름·사용자가 쓴 글은 바꾸지 않는다: 입력칸·여러 줄 칸·코드, [data-no-icons]·[data-no-i18n] 안,
//   그리고 이름만 보여 주는 자리(SKIP_SELECTOR). 이름과 앱 글이 한 줄에 섞인 자리(홈 목록 줄)에 사용자가 넣은
//   이모지는 아이콘으로 보일 수 있다 - 저장된 값은 그대로다(화면만 바뀐다).
// - <option> 안에는 그림을 넣을 수 없어 이모지와 뒤 빈칸만 뺀다.
// - 도움말 창(#help-tab)도 같은 규칙이다(2026-12-05). 화면 HTML에서 이미 바꿔 두었고, 주제 제목은 아이콘을 뺀 글자로
//   '도움말 › 번호' 연결을 찾는다(낱말 설명의 주제 이름도 그림 글자 없이 적혀 있다).
// - 화면 글만 바꾼다. 저장하는 값·서버로 보내는 글·창 제목(document.title)·title 속성은 그대로다.
(function () {
    'use strict';

    /*RULES-START*/
    const RULES = [["⚙", "프로그램 (확인|실행)|종료", "process"],
        ["⚙", null, "settings"],
        ["🔍", "리허설|따라가", "rehearse"],
        ["🔍", "화면 인식 클릭", "find-click"],
        ["🔍", null, "search"],
        ["🪟", "창 닫기|Close window", "window-close"],
        ["🪟", null, "window"],
        ["📋", "붙여넣|클립보드", "paste"],
        ["📋", "목록", "log"],
        ["📋", null, "copy"],
        ["➕", null, "add"],
        ["⏰", "AI 이어가기|이어가기", "ai-resume"],
        ["⏰", "정해진 시각|지정한 시각|예약|마다", "schedule"],
        ["⏰", null, "clock"],
        ["🔔", null, "notify"],
        ["🚨", null, "notify"],
        ["🧩", "앱 요소", "element-click"],
        ["🧩", "분할|나누", "split"],
        ["🧩", "자바스크립트|스크립트", "code"],
        ["🧩", null, "blocks"],
        ["👆", "우클릭", "right-click"],
        ["👆", "다중", "multi-click"],
        ["👆", "맨 앞|앞에 있는 창", "front"],
        ["👆", null, "click"],
        ["🔎", "대상 탐색|출처", "inspect"],
        ["🔎", "프로그램.*(실행|확인)", "process"],
        ["🔎", "있는지|존재", "test"],
        ["🔎", null, "search"],
        ["🌐", null, "globe"],
        ["🧭", null, "globe"],
        ["⚠", null, "warning"],
        ["✕", "변환 불가|실패", "error"],
        ["❌", "실패|변환 불가", "error"],
        ["❌", null, "trash"],
        ["🔁", null, "repeat"],
        ["🔄", "다시 시작|새로|갱신", "refresh"],
        ["🔄", null, "repeat"],
        ["🗑", "사이클에서 (제외|빼)", "unlink-step"],
        ["🗑", null, "trash"],
        ["🤖", "AI에게 작업 요청|AI task", "ai-task"],
        ["🤖", null, "ai"],
        ["💼", "저장 위치", "folder"],
        ["💼", "되살리|복원|복구", "restore"],
        ["💼", null, "backup"],
        ["⏳", "창 표시|창이 표시될|창이 나타|window appears", "wait-window"],
        ["⏳", null, "wait"],
        ["⌛", null, "wait"],
        ["⏱", null, "clock"],
        ["💾", null, "save"],
        ["📁", "폴더", "folder"],
        ["📁", null, "file"],
        ["📄", "실패 분석|패키지", "report"],
        ["📄", "복제", "copy"],
        ["📄", "다운로드|가이드", "import"],
        ["📄", null, "file"],
        ["🕘", null, "history"],
        ["⌨", "단축키", "hotkey"],
        ["⌨", null, "keyboard"],
        ["🎹", null, "hotkey"],
        ["📸", null, "capture"],
        ["📷", null, "capture"],
        ["🖥", "서버", "server"],
        ["🖥", "명령", "terminal"],
        ["🖥", null, "desktop"],
        ["📥", "변수|값을|값 담", "store-value"],
        ["📥", "기다리|대기", "wait"],
        ["📥", null, "import"],
        ["✂", "나누|분할", "split"],
        ["✂", null, "trim"],
        ["🔪", null, "split"],
        ["🧪", null, "test"],
        ["📂", "불러오", "import"],
        ["📂", "폴더|열기", "folder"],
        ["📂", null, "file"],
        ["🔐", null, "credential"],
        ["🔑", null, "credential"],
        ["🔢", "횟수|세", "count"],
        ["🔢", "뽑", "filter"],
        ["🔢", null, "variable"],
        ["🖼", "영역", "region"],
        ["🖼", null, "image"],
        ["🔲", null, "region"],
        ["📜", null, "code"],
        ["✏", null, "edit"],
        ["✎", null, "edit"],
        ["✍", "파일에 쓰", "edit"],
        ["✍", null, "human-check"],
        ["📖", "파일 내용", "file"],
        ["📖", "텍스트를 읽|텍스트 읽", "text"],
        ["📖", null, "help"],
        ["🎯", "조건", "condition"],
        ["🎯", "정규식|뽑", "filter"],
        ["🎯", "화면 인식 클릭", "find-click"],
        ["🎯", null, "inspect"],
        ["🧾", null, "log"],
        ["💡", "항상 같은 답|굳", "pin"],
        ["💡", null, "help"],
        ["🔧", null, "settings"],
        ["🏢", null, "central"],
        ["💻", "알림", "notify"],
        ["💻", null, "desktop"],
        ["⏹", null, "stop"],
        ["🛑", "끊기|연결 해제", "disconnect"],
        ["🛑", null, "stop"],
        ["⛔", null, "stop"],
        ["📱", "중단점|닿으면", "breakpoint"],
        ["📱", null, "phone"],
        ["🧹", null, "clean"],
        ["📝", "OCR|화면 텍스트|화면에 보이는 텍스트|텍스트 인식", "ocr"],
        ["📝", "텍스트", "text"],
        ["📝", null, "edit"],
        ["🔤", null, "ocr"],
        ["🛠", "고급", "tools"],
        ["🛠", "전체 실행 관리", "settings"],
        ["🛠", null, "tools"],
        ["🧰", "안내", "help"],
        ["🧰", null, "tools"],
        ["🖱", "휠", "wheel-click"],
        ["🖱", "이동", "mouse-move"],
        ["🖱", "스크롤", "scroll"],
        ["🖱", null, "click"],
        ["🖐", "드래그", "drag"],
        ["🖐", null, "pause"],
        ["▶", "간단 모드|Simple mode", "simple-mode"],
        ["▶", "프로그램 실행|Launch", "launch"],
        ["▶", null, "play"],
        // 2026-12-17: 화살표·도형 글자 기호도 그림이 있으면 바꾼다(아이콘_추가_요청.md). 뜻이 갈리는 것은 뒤 글로만,
        ["↩", "복구|Restore", "restore"],
        ["↩", null, "undo"],
        ["↶", null, "undo"],
        ["↪", "다시 실행|Redo", "redo"],
        ["↻", "반복|Repeat", "repeat"],
        ["↻", null, "refresh"],
        ["↺", "돌아가|Loop", "repeat"],
        ["↺", null, "refresh"],
        ["⟳", null, "refresh"],
        ["↗", "앞으로|Bring", "front"],
        ["↕", "스크롤|Scroll", "scroll"],
        ["☰", null, "reorder-grip"],
        ["■", null, "stop"],
        ["●", "^(녹화|Record)", "record"],
        ["◀", null, "back"],
        ["⤴", null, "exit-cycle"],
        ["✓", "^(적용|Apply)", "apply"],
        ["🔴", null, "record"],
        ["🟦", null, "rehearse"],
        ["🖤", null, "warning"],
        ["🎨", null, "warning"],
        ["✋", null, "human-check"],
        ["🔋", null, "battery"],
        ["🔓", null, "unlock"],
        ["💤", null, "wake"],
        ["⏸", null, "pause"],
        ["⏯", null, "play"],
        ["⏭", null, "skip"],
        ["⬇", "ZIP|진단", "report"],
        ["🩺", "ZIP", "report"],
        ["🩺", null, "diagnose"],
        ["🧯", null, "report"],
        ["🔳", "QR|바코드|코드", "scan-code"],
        ["🔳", null, "fullscreen"],
        ["📊", "표 파일|CSV", "table"],
        ["📊", null, "log"],
        ["📅", null, "calendar"],
        ["🌙", null, "dark-mode"],
        ["☀", null, "light-mode"],
        ["👁", null, "monitor"],
        ["💬", "안내 글", "tag"],
        ["💬", null, "chat"],
        ["🛟", null, "shield"],
        ["🛡", null, "shield"],
        ["📐", "잘라", "crop"],
        ["📐", null, "location"],
        ["📏", "글자 수|세기", "count"],
        ["📏", null, "measure"],
        ["🔌", null, "plug"],
        ["📨", null, "send"],
        ["✉", null, "send"],
        ["✨", null, "condition"],
        ["🔀", "한 번 확인", "test"],
        ["🔀", null, "condition"],
        ["❓", null, "help"],
        ["🐾", null, "step"],
        ["📌", "붙이|붙여", "dock"],
        ["📌", null, "pin"],
        ["❄", null, "pin"],
        ["📍", "PC마다|PC별", "local-value"],
        ["📍", null, "location"],
        ["📦", "^변수", "variable"],
        ["📦", "패키지로|패키지에|패키지 자체", "package"],
        ["📦", null, "export"],
        ["📤", null, "export"],
        ["🩹", null, "repair"],
        ["🛒", null, "store"],
        ["🚫", "숨기|실행 중", "hide"],
        ["🚫", null, "disable"],
        ["🧮", null, "quota"],
        ["💳", null, "quota"],
        ["🔥", null, "prime-quota"],
        ["🫥", null, "background-input"],
        ["🎬", "고치", "edit"],
        ["🎬", null, "record"],
        ["🎥", null, "record"],
        ["🎲", null, "random"],
        ["🏠", null, "home"],
        ["🔒", null, "lock"],
        ["📧", null, "mail"],
        ["📰", null, "news"],
        ["🕊", null, "yield"],
        ["🗗", null, "detach"],
        ["🔗", null, "link"],
        ["📚", "전체 보기|저장된", "library"],
        ["📚", null, "ai"],
        ["🏷", null, "tag"],
        ["🔖", null, "tag"],
        ["☑", null, "enable"],
        ["🔼", null, "maximize"],
        ["🔽", null, "minimize"],
        ["🔊", null, "sound"],
        ["🗺", null, "run-map"],
        ["🕒", null, "clock"],
        ["🚀", null, "play"],
        ["🏦", null, "shield"]];
    /*RULES-END*/

    // 이모지에 더해 그림이 있는 화살표·도형 글자 기호(▶ ■ ● ↩ ↪ ↻ …)도 잡는다(2026-12-17). 규칙에 없는 기호(→ ✕ ↑)는 그대로 둔다.
    const EMOJI = /(?:[\u{1F300}-\u{1FAFF}\u2600-\u27BF\u2B00-\u2BFF\u23E9-\u23FA\u231A\u231B\u2328\u23CF\u25A0\u25B6\u25C0\u25CF\u21A9\u21AA\u21B6\u21BA\u21BB\u2195\u2197\u2934\u27F3]\uFE0F?)(?:\u200D[\u{1F300}-\u{1FAFF}]\uFE0F?)*/gu;
    const SKIP_TAGS = new Set(['SCRIPT', 'STYLE', 'TEXTAREA', 'INPUT', 'CODE', 'PRE', 'TEMPLATE', 'NOSCRIPT']);
    // 사용자가 지은 이름만 보여 주는 자리 - 이모지를 그대로 둔다.
    const SKIP_SELECTOR = [
        '[data-no-icons]', '[data-no-i18n]', '[contenteditable]',
        '.recent-name', '.cu-title', '.cu-detail-title', '.ol-box-name', '.trig-pick-name', '.gx-pick-name',
    ].join(',');
    const compiled = RULES.map(([emoji, pattern, name]) => [emoji, pattern ? new RegExp(pattern) : null, name]);

    function iconFor(emoji, after) {
        const base = emoji.split('‍')[0].replace(/️/g, '');
        for (const [e, re, name] of compiled) {
            if (e === base && (!re || re.test(after))) return name;
        }
        return null;
    }

    function skipped(el) {
        if (!el || el.nodeType !== 1) return true;
        if (SKIP_TAGS.has(el.tagName)) return true;
        return !!(el.closest && el.closest(SKIP_SELECTOR));
    }

    // 이모지 바로 뒤의 글(같은 조각에 없으면 다음 형제의 글) - 규칙이 뜻을 가리는 데 쓴다.
    function afterText(node, s, end) {
        const here = s.slice(end, end + 40).trim();
        if (here.length >= 2) return here;
        const next = node.nextSibling;
        return (here + ' ' + ((next && next.textContent) || '').slice(0, 40)).trim();
    }

    function makeIcon(doc, name) {
        const span = doc.createElement('span');
        span.className = 'ui-icon ui-icon-' + name;
        span.setAttribute('aria-hidden', 'true');
        return span;
    }

    function convertText(node) {
        const parent = node.parentNode;
        const s = node.nodeValue;
        if (!parent || !s) return false;
        EMOJI.lastIndex = 0;
        if (!EMOJI.test(s)) return false;
        if (parent.nodeType === 1 && parent.tagName === 'OPTION') {
            if (parent.closest && parent.closest(SKIP_SELECTOR)) return false;
            const out = s.replace(EMOJI, (m, off) => (iconFor(m, s.slice(off + m.length, off + m.length + 40)) ? '\u0000' : m))
                .replace(/\u0000\s*/g, '');
            if (out !== s) { node.nodeValue = out; return true; }
            return false;
        }
        if (skipped(parent)) return false;
        const doc = node.ownerDocument;
        const frag = doc.createDocumentFragment();
        let last = 0, changed = false;
        EMOJI.lastIndex = 0;
        let m;
        while ((m = EMOJI.exec(s))) {
            const name = iconFor(m[0], afterText(node, s, m.index + m[0].length));
            if (!name) continue;
            if (m.index > last) frag.appendChild(doc.createTextNode(s.slice(last, m.index)));
            frag.appendChild(makeIcon(doc, name));
            last = m.index + m[0].length;
            changed = true;
        }
        if (!changed) return false;
        if (last < s.length) frag.appendChild(doc.createTextNode(s.slice(last)));
        parent.replaceChild(frag, node);
        return true;
    }

    function walk(root) {
        if (!root) return;
        if (root.nodeType === 3) { convertText(root); return; }
        if (root.nodeType !== 1 && root.nodeType !== 11) return;
        if (root.nodeType === 1 && root.closest && root.closest(SKIP_SELECTOR) && root.tagName !== 'OPTION') return;
        const doc = root.ownerDocument || root;
        const tw = doc.createTreeWalker(root, 4 /* SHOW_TEXT */);
        const hits = [];
        for (let n = tw.nextNode(); n; n = tw.nextNode()) {
            EMOJI.lastIndex = 0;
            if (EMOJI.test(n.nodeValue)) hits.push(n);
        }
        for (const n of hits) convertText(n);
    }

    function start(doc) {
        walk(doc.body);
        const obs = new MutationObserver(records => {
            for (const r of records) {
                if (r.type === 'characterData') convertText(r.target);
                else for (const n of r.addedNodes) walk(n);
            }
        });
        obs.observe(doc.body, { childList: true, subtree: true, characterData: true });
        return obs;
    }

    const api = { iconFor, walk, convertText, start, RULES };
    if (typeof window !== 'undefined') {
        window.RunIcons = api;
        // 🌐 영어 화면(2026-12-08)에서는 번역(i18n.js, DOMContentLoaded에 시작)이 먼저 글을 옮긴 뒤에 아이콘으로 바꾼다 - 아이콘이 먼저 문장을 쪼개면 '⏱ 뒤에 2초 대기'처럼 조각이 되어 사전과 맞지 않았다. 한국어 화면은 전과 같이 바로 시작한다.
        const translating = typeof document !== 'undefined' && document.documentElement.dataset.lang && document.documentElement.dataset.lang !== 'ko';
        if (typeof document !== 'undefined' && document.body && !translating) start(document);
        else if (typeof document !== 'undefined' && document.readyState === 'loading') document.addEventListener('DOMContentLoaded', () => start(document));
        else if (typeof document !== 'undefined' && document.body) start(document);
    }
    if (typeof module !== 'undefined') module.exports = api;
})();
