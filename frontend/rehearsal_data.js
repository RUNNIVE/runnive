// SPDX-FileCopyrightText: 2026 ORNel
// SPDX-License-Identifier: GPL-3.0-only
(() => {
    const tr = s => window.ornelI18n?.t(s) || s;
    const token = () => Array.from(crypto.getRandomValues(new Uint8Array(16)), n => n.toString(16).padStart(2, '0')).join('');
    const call = async (op, fields = {}, runs = false) => {
        const url = runs === 'apply' ? '/api/rehearsal/apply' : runs ? '/api/rehearsal/runs' : '/api/rehearsal/scenarios';
        const res = await fetch(url, {method:'POST', cache:'no-store', headers:{'Content-Type':'application/json'},
            body:JSON.stringify({...fields, op})});
        if (!res.ok) throw Error();
        if (res.headers.get('content-type')?.startsWith('image/png')) return res.blob();
        const value = await res.json();
        if (['blocked', 'unavailable'].includes(value.status) || (value.status === 'full' && !value.outcome))
            throw Error(value.status);
        return value;
    };

    // Hide local values before the server lease can expire, even on a stalled request.
    async function view(dialog, hide) {
        const {page} = await RecordScenes.pageReady();
        const ticket = token();
        let ended = false, timer, expiry;
        const close = () => {
            if (ended) return;
            ended = true;
            clearTimeout(timer);
            clearTimeout(expiry);
            document.removeEventListener('visibilitychange', leave);
            window.removeEventListener('pagehide', close);
            dialog.removeEventListener('close', close);
            hide();
            requestAnimationFrame(() => requestAnimationFrame(() => RecordScenes.release(ticket)));
        };
        const leave = () => { if (document.hidden) close(); };
        const valid = () => !ended && dialog.open && dialog.isConnected && !document.hidden;
        const send = async (op, fields, runs) => {
            if (!valid()) throw Error();
            const value = await call(op, {...fields, page, ticket}, runs);
            if (!valid()) throw Error();
            return value;
        };
        const pulse = async op => {
            const sent = Date.now();
            try {
                await send(op);
                const remaining = sent + 4000 - Date.now();
                if (remaining <= 0) throw Error();
                clearTimeout(expiry);
                expiry = setTimeout(close, remaining);
                timer = setTimeout(() => pulse('renew'), 1500);
            } catch { close(); }
        };
        document.addEventListener('visibilitychange', leave);
        window.addEventListener('pagehide', close);
        dialog.addEventListener('close', close);
        await pulse('view');
        if (ended) throw Error();
        return {send, close, valid};
    }

    const kinds = {generated:'AI 생성 장면 · 가정한 시나리오', frame:'원본 필요', manual:'수동 장면', structured:'합성 장면', run:'실행 결과'};
    const tags = {passed:'통과', failed:'실패', expected_stop:'예상 정지 확인', unverified:'확인하지 못함',
        limit:'한도 도달', cancelled:'취소됨', example_only:'예시 값', fast:'응답 빠름', slow:'응답 늦음', none:'응답 없음'};
    const label = item => [tr(kinds[item.kind]), new Date(item.created * 1000).toLocaleString(),
        item.missing && tr('원본 또는 상황 없음'), !item.saved && tr('저장 전')].filter(Boolean).join(' · ');
    const warning = '자료를 열 수 없습니다. 실행이 끝난 뒤 다시 열어 주세요.';
    async function manage() {
        const {dialog, button} = RecordScenes;
        const d = dialog(tr('리허설 자료'));
        const list = document.createElement('div');
        d.append(list);
        const size = n => Math.ceil(n / 1024).toLocaleString() + ' KiB';
        let preview;
        async function render() {
            preview?.close();
            list.replaceChildren();
            try {
                const {items, used} = await call('list');
                list.append(size(used));
                for (const item of items) {
                    const row = document.createElement('div'), detail = document.createElement('p');
                    row.className = 'scene-row scene-item';
                    const inspect = async () => {
                        preview?.close();
                        try {
                            const lease = await view(d, () => detail.replaceChildren());
                            preview = lease;
                            const record = await lease.send('inspect', {id:item.id});
                            const {setup, outcome} = record;
                            detail.textContent = setup ? [tr(tags[setup.response]), setup.sample,
                                'B4 × ' + (setup.timeout ? 0 : 1), setup.expected, 'B5 × 0', setup.protected].join(' · ')
                                : [tr(tags[outcome.verdict]), ...outcome.assertions.map(a =>
                                    a.cell + ' ' + a.observed + ' × ' + a.observed_writes)].join(' · ');
                        } catch { detail.textContent = tr(warning); }
                    };
                    const erase = async () => {
                        if (!confirm(tr('이 자료를 삭제할까요? 연결된 모든 저장본에 적용됩니다.'))) return;
                        try { await call('delete', {id:item.id}); await render(); }
                        catch { detail.textContent = tr(warning); }
                    };
                    row.append(label(item) + ' · ' + size(item.size), button(tr('보기'), inspect),
                        button(tr('삭제'), erase, 'danger'));
                    list.append(row, detail);
                }
            } catch { list.textContent = tr(warning); }
        }
        render();
    }
    function sceneCall(op, fields, runs){
        if(!['context','scan','timeline','draft'].includes(op))throw Error();
        return call(op,fields,runs);
    }
    window.RehearsalData = {sceneCall, view, manage, label, tags, token, cancel: request_id => call('cancel', {request_id}, true)};
})();
