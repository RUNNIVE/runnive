// SPDX-FileCopyrightText: 2026 ORNel
// SPDX-License-Identifier: GPL-3.0-only
// 글자 드래그 선택(2026-12-27) - 눌러서 여는 줄·단추 위에서 글자를 드래그해 선택했으면, 손을 뗄 때 그 줄이 눌리지 않게 막는다.
// 선택 자체는 style.css의 user-select와 main_app.py의 text_select=True가 켠다.
(function () {
    'use strict';
    if (typeof document === 'undefined' || !document.addEventListener) return;
    const EDIT = 'input, textarea, select, [contenteditable="true"], canvas, svg';
    let from = null, before = [];
    // 지금 선택된 자리. 누르기 전과 같으면 이번에 드래그해 선택한 것이 아니다(아이콘은 눌러도 앞서 선택한 글자가 풀리지 않는다).
    const spot = s => (s && s.rangeCount ? [s.anchorNode, s.anchorOffset, s.focusNode, s.focusOffset] : []);
    const same = (a, b) => a.length === b.length && a.every((x, i) => x === b[i]);
    document.addEventListener('mousedown', e => {
        from = e.button === 0 ? [e.clientX, e.clientY] : null;
        before = spot(window.getSelection());
    }, true);
    document.addEventListener('click', e => {
        const start = from;
        from = null;
        if (!start || !e.isTrusted) return;                                 // 키보드·코드로 누른 것은 그대로 둔다
        if (Math.hypot(e.clientX - start[0], e.clientY - start[1]) < 5) {   // 끌지 않고 누른 것
            if (e.shiftKey && !e.target.closest?.(EDIT)) window.getSelection()?.removeAllRanges();   // Shift+클릭 줄 고르기가 글자까지 칠하지 않게
            return;
        }
        if (e.target.closest?.(EDIT)) return;
        const picked = window.getSelection();
        if (!picked || picked.isCollapsed || !picked.toString().trim() || same(before, spot(picked))) return;
        e.preventDefault();
        e.stopImmediatePropagation();
    }, true);
})();
