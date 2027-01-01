// SPDX-FileCopyrightText: 2026 ORNel
// SPDX-License-Identifier: GPL-3.0-only
// 🔔 알림 보관함(2026-12-27) - 화면 아래에 떴다가 사라진 알림을 다시 읽는다. main.js showToast 한 곳이 여기에 넣는다.
// 같은 글의 알림은 한 줄로 묶고 개수를 적는다. 파일 이름이 들어 있을 수 있어 디스크에 남기지 않는다(앱을 끄면 비워진다).
(function (root) {
    'use strict';
    const LIMIT = 100;
    let items = [];            // [{text, count, at}] - 최근 것이 앞
    let unread = 0;
    const $ = id => (typeof document !== 'undefined' ? document.getElementById(id) : null);
    const isOpen = () => { const m = $('notice-modal'); return !!m && m.style.display !== 'none'; };

    function add(message) {
        const text = String(message ?? '').trim();
        if (!text) return;
        const same = items.find(item => item.text === text);
        items = items.filter(item => item !== same);
        items.unshift({ text, count: (same ? same.count : 0) + 1, at: Date.now() });
        items.length = Math.min(items.length, LIMIT);
        if (isOpen()) render(); else unread += 1;
        renderBadge();
    }

    function renderBadge() {
        const badge = $('topbar-notices-count');
        if (!badge) return;
        badge.hidden = !unread;
        badge.textContent = unread > 99 ? '99+' : String(unread);
    }

    function render() {
        const list = $('notice-list');
        if (!list) return;
        const clearBtn = $('notice-clear');
        if (clearBtn) clearBtn.hidden = !items.length;
        list.textContent = '';
        if (!items.length) {
            const empty = document.createElement('div');
            empty.className = 'empty-state';
            empty.textContent = '보관된 알림이 없습니다.';
            list.append(empty);
            return;
        }
        items.forEach(item => {
            const row = document.createElement('div');
            row.className = 'notice-row';
            const text = document.createElement('div');
            text.className = 'notice-text';
            text.textContent = item.text;
            const meta = document.createElement('div');
            meta.className = 'notice-meta';
            const time = document.createElement('span');
            time.textContent = new Date(item.at).toLocaleTimeString(document.documentElement.lang || 'ko-KR');
            meta.append(time);
            if (item.count > 1) {
                const count = document.createElement('div');
                count.textContent = `${item.count}개가 뭉쳐져 있습니다`;
                meta.append(count);
            }
            row.append(text, meta);
            list.append(row);
        });
    }

    function open() { unread = 0; renderBadge(); render(); const m = $('notice-modal'); if (m) m.style.display = 'flex'; }
    function close() { const m = $('notice-modal'); if (m) m.style.display = 'none'; }
    function clear() { items = []; unread = 0; renderBadge(); render(); }

    root.NoticeBox = { add, open, close, clear, items: () => items.map(item => ({ ...item })) };
    if (typeof module !== 'undefined' && module.exports) module.exports = root.NoticeBox;
})(typeof window !== 'undefined' ? window : globalThis);
