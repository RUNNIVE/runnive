// SPDX-FileCopyrightText: 2026 ORNel
// SPDX-License-Identifier: GPL-3.0-only
// 🌐 브라우저 패널 (backend/app_browser.py, backend/web_servers.py).
//
// 상단바 🌐로 본문 오른쪽에 패널을 연다(Claude Code의 미리보기 패널과 같은 자리). 패널 안에는:
//   - 진짜 Edge(WebView2) 창이 "Ornel 안에 붙이기"일 때 올라앉는 칸(#app-browser-viewport).
//     이 화면은 그 칸의 위치를 서버에 알리고, 칸이 안 보여야 할 때 숨기게만 한다.
//   - 서버 목록: 브라우저가 꺼져 있거나 🖥 서버를 누르면 칸 가운데에 보인다. ▶로 켜고 ■로 끈다.
//   - ⋮ 메뉴: 기본 브라우저에서 열기·스크린샷·HTML 파일·화면 크기·링크·로그인 유지·데이터 삭제.
//
// 진짜 창은 HTML보다 늘 위에 그려진다. 그래서 칸 위를 덮는 것(Ornel 창·⋮ 메뉴·서버 목록)이 있으면
// 브라우저를 숨긴다 - 안 그러면 그것들이 브라우저 밑에 깔려 안 보인다.
(function () {
    const CHECK_MS = 250;   // 탭·떠 있는 창 변화 확인 간격(계산만 하고, 바뀔 때만 서버에 보낸다)
    const WIDTH_KEY = 'ornel.browserDock.width';
    const OPEN_KEY = 'ornel.browserDock.open';
    const $ = id => document.getElementById(id);
    const esc = s => String(s ?? '').replace(/[&<>"']/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
    // onclick="…" 안의 글자 인자 - main.js의 jsq와 같다(작은따옴표 안의 esc는 &#39;가 '로 풀려 빠져나갔다).
    const jsq = s => esc(JSON.stringify(String(s ?? '')));
    const state = {
        open: false, mode: 'embedded', embedded: false, embedAvailable: true, url: '',
        dock: false, showServers: false, menu: false, lastPlace: '', busy: false,
        servers: [], expanded: null, editing: null, viewport: 'responsive', pendingOpen: null,
        macroUses: null, lastMacroUseAt: 0,
    };

    const store = {
        get(k) { try { return localStorage.getItem(k); } catch (e) { return null; } },
        set(k, v) { try { localStorage.setItem(k, v); } catch (e) { /* 저장이 막혀도 동작은 한다 */ } },
    };

    function overlayOpen() {
        return [...document.querySelectorAll('.modal-overlay')]
            .some(m => m.style.display && m.style.display !== 'none' && getComputedStyle(m).display !== 'none');
    }

    function serversVisible() {
        return state.dock && (!state.open || state.showServers || !state.embedded);
    }

    function setMessage(text, isError = false) {
        const el = $('app-browser-message');
        if (!el) return;
        el.textContent = text || '';
        el.style.color = isError ? 'var(--st-error)' : '';
    }

    // ── 브라우저 상태 ────────────────────────────────────────────────────
    // 매크로(실행·리허설)가 브라우저를 쓰기 시작하면 닫혀 있던 패널을 연다 - 안 그러면 보이지 않는
    // 곳에서 페이지가 움직인다. 한 번 몰아서 쓰는 동안(단계 사이 15초 이내) 사용자가 패널을 닫으면
    // 다시 열지 않는다.
    const MACRO_BURST_MS = 15000;
    function followMacro(status) {
        const uses = Number(status.macro_uses);
        if (!Number.isFinite(uses)) return;
        const grew = state.macroUses !== null && uses > state.macroUses;
        state.macroUses = uses;
        if (!grew) return;
        const newBurst = Date.now() - state.lastMacroUseAt > MACRO_BURST_MS;
        state.lastMacroUseAt = Date.now();
        if (newBurst && !state.dock && status.mode !== 'window') api.toggleDock(true);
    }

    function render(status) {
        if (status) {
            followMacro(status);
            state.open = !!status.open;
            state.mode = status.mode || state.mode;
            state.embedded = !!status.embedded;
            state.embedAvailable = status.embed_available !== false;
            state.url = status.url || '';
            if (status.viewport) state.viewport = status.viewport;
            const pill = $('app-browser-state');
            const label = $('app-browser-state-text');
            if (pill) pill.dataset.state = state.open ? 'success' : 'idle';
            if (label) label.textContent = state.open ? (status.title || '켜짐') : '꺼짐';
            const url = $('app-browser-url');
            if (url && status.url && document.activeElement !== url && status.url !== 'about:blank') url.value = status.url;
            if (status.error && !state.open) setMessage(status.error, true);
        }
        const show = (id, on) => { const el = $(id); if (el) el.style.display = on ? '' : 'none'; };
        show('app-browser-close-btn', state.open);
        const modeBtn = $('app-browser-mode-btn');
        if (modeBtn) {
            modeBtn.textContent = state.mode === 'window' ? '📌 붙이기' : '🗗 분리';
            modeBtn.title = state.mode === 'window'
                ? '따로 열려 있는 브라우저 창을 이 패널 안에 다시 표시합니다'
                : '브라우저를 RUNNIVE 밖의 별도 창으로 분리합니다 (페이지·로그인은 그대로)';
        }
        const serversBtn = $('browser-dock-servers-btn');
        if (serversBtn) serversBtn.setAttribute('aria-pressed', String(state.showServers));
        const detachedLive = state.open && !state.embedded;
        const note = $('app-browser-window-note');
        if (note) note.hidden = !(detachedLive && !state.showServers);
        const noHost = $('app-browser-nohost');
        if (noHost) noHost.hidden = !(detachedLive && state.mode === 'embedded' && !state.embedAvailable);
        const list = $('browser-dock-servers');
        if (list) list.hidden = !(serversVisible() && !(detachedLive && !state.showServers));
    }

    async function call(endpoint, body) {
        const res = await window.api.post(endpoint, body || {}, { reportError: false });
        if (res && res.status === 'ok') {
            if ('open' in res) render(res);
            return res;
        }
        setMessage((res && res.message) || '요청에 실패했습니다.', true);
        return null;
    }

    // 칸 위치를 **본창 기준 물리 픽셀**로 알린다. 바뀐 게 없으면 보내지 않는다.
    function reportPlacement(force = false) {
        if (!state.open || !state.embedded) { state.lastPlace = ''; return; }
        const box = $('app-browser-viewport');
        if (!box) return;
        const r = box.getBoundingClientRect();
        const dpr = window.devicePixelRatio || 1;
        const visible = state.dock && !state.showServers && !state.menu && !overlayOpen()
            && document.visibilityState === 'visible' && r.width > 20 && r.height > 20;
        const place = {
            x: Math.round(r.left * dpr), y: Math.round(r.top * dpr),
            w: Math.round(r.width * dpr), h: Math.round(r.height * dpr), visible,
        };
        const key = JSON.stringify(place);
        if (!force && key === state.lastPlace) return;
        state.lastPlace = key;
        window.api.post('app-browser/place', place, { reportError: false }).catch(() => {});
    }

    // ── 서버 목록 ────────────────────────────────────────────────────────
    function portOf(url) {
        try { const u = new URL(url); return u.port ? `:${u.port}` : u.host; } catch (e) { return url; }
    }

    function renderServers() {
        const root = $('web-server-list');
        if (!root) return;
        if (!state.servers.length) {
            root.innerHTML = '<p class="text-muted text-sm" style="margin:0; text-align:center;">등록된 서버가 없습니다.</p>';
            return;
        }
        const badge = s => ({
            running: '<span class="status-pill" data-state="success"><span class="status-dot"></span>켜짐</span>',
            starting: '<span class="status-pill" data-state="running"><span class="status-dot"></span>켜는 중</span>',
            error: '<span class="status-pill" data-state="error"><span class="status-dot"></span>실패</span>',
        }[s.state] || '');
        root.innerHTML = state.servers.map(s => {
            const live = s.state === 'running' || s.state === 'starting';
            const action = s.command && live
                ? `<button class="btn btn-secondary btn-sm" title="끄기" onclick="OrnelAppBrowser.stopServer(${jsq(s.id)})">■</button>`
                : `<button class="btn btn-secondary btn-sm" title="${s.command ? '켜고 열기' : '열기'}" onclick="OrnelAppBrowser.startServer(${jsq(s.id)})">▶</button>`;
            const detail = state.expanded === s.id && (s.error || (s.log || []).length)
                ? `<div class="web-server-detail">${s.error ? `<p class="text-sm" style="margin:0; color:var(--st-error);">${esc(s.error)}</p>` : ''}
                    ${(s.log || []).length ? `<pre>${esc(s.log.join('\n'))}</pre>` : ''}</div>` : '';
            return `<div class="web-server-row" title="${esc(s.url)}${s.command ? ' — ' + esc(s.command) : ''}">
                    <span aria-hidden="true">🖥</span>
                    <span class="ws-name">${esc(s.name)}</span>
                    ${badge(s)}
                    <span class="ws-port">${esc(portOf(s.url))}</span>
                    ${(s.error || (s.log || []).length) ? `<button class="btn-icon" title="켜는 과정 기록" onclick="OrnelAppBrowser.toggleServerLog(${jsq(s.id)})">🧾</button>` : ''}
                    <button class="btn-icon" title="수정" onclick="OrnelAppBrowser.editServer(${jsq(s.id)})">✏️</button>
                    ${action}
                </div>${detail}`;
        }).join('');
    }

    async function refreshServers() {
        const res = await window.api.get('web-servers');
        if (!res || res.status !== 'ok') { if (res && res.message) setMessage(res.message, true); return; }
        state.servers = res.servers || [];
        renderServers();
        if (res.notice && res.notice !== state.serverNotice) { state.serverNotice = res.notice; setMessage(res.notice, true); }
        // ▶로 켜는 중이던 서버가 켜지면 바로 연다.
        if (state.pendingOpen) {
            const s = state.servers.find(x => x.id === state.pendingOpen);
            if (s && s.state === 'running') {
                state.pendingOpen = null;
                await openUrl(s.url);
            } else if (s && s.state === 'error') {
                state.pendingOpen = null;
                state.expanded = s.id;
                renderServers();
                setMessage(s.error, true);
            }
        }
    }

    async function openUrl(url) {
        setMessage(state.open ? '여는 중입니다.' : '브라우저를 켜고 여는 중입니다.');
        state.busy = true;
        try {
            if (await call('app-browser/navigate', { action: 'goto', url })) {
                state.showServers = false;
                setMessage('');
                render();
                reportPlacement(true);
            }
        } finally { state.busy = false; }
    }

    // ── 고리 ─────────────────────────────────────────────────────────────
    let tick = 0;
    async function loop() {
        try {
            if (state.dock && !state.busy) {
                if (tick % 8 === 0) render(await window.api.get('app-browser/status'));
                const starting = state.servers.some(s => s.state === 'starting');
                if (serversVisible() && (tick % (starting ? 4 : 12) === 0)) await refreshServers();
                else if (state.pendingOpen && tick % 4 === 0) await refreshServers();
            } else if (!state.dock && tick % 4 === 0) {
                render(await window.api.get('app-browser/status'));   // 매크로가 브라우저를 쓰는지(followMacro)
            }
            tick++;
            reportPlacement();
        } catch (e) {
            // 서버가 잠깐 안 받는 순간에도 고리는 살아 있어야 한다.
        }
        setTimeout(loop, CHECK_MS);
    }

    // ── 폭 조절 ──────────────────────────────────────────────────────────
    function setupResize() {
        const dock = $('browser-dock');
        const handle = $('browser-dock-resize');
        if (!dock || !handle) return;
        const saved = parseInt(store.get(WIDTH_KEY), 10);
        if (saved > 0) dock.style.setProperty('--browser-dock-width', `${saved}px`);
        handle.addEventListener('pointerdown', down => {
            down.preventDefault();
            handle.setPointerCapture(down.pointerId);
            dock.classList.add('is-resizing');
            const startX = down.clientX;
            const startW = dock.getBoundingClientRect().width;
            const move = ev => {
                const w = Math.max(320, Math.min(window.innerWidth * 0.75, startW + (startX - ev.clientX)));
                dock.style.setProperty('--browser-dock-width', `${Math.round(w)}px`);
                reportPlacement();
            };
            const up = () => {
                dock.classList.remove('is-resizing');
                handle.removeEventListener('pointermove', move);
                store.set(WIDTH_KEY, String(Math.round(dock.getBoundingClientRect().width)));
                reportPlacement(true);
            };
            handle.addEventListener('pointermove', move);
            handle.addEventListener('pointerup', up, { once: true });
        });
    }

    // ── ⋮ 메뉴 ───────────────────────────────────────────────────────────
    function renderMenu() {
        const st = window.api.appSettings || {};
        const mark = (id, on) => { const v = $(id)?.querySelector('.menu-value'); if (v) v.textContent = on ? '✓' : ''; };
        mark('bd-links-here', st.app_browser_links_here !== false);
        mark('bd-prewarm', st.app_browser_prewarm === true);
        const keep = $('bd-keep-cookies')?.querySelector('.menu-value');
        if (keep) keep.textContent = st.app_browser_keep_cookies === false ? 'RUNNIVE 끌 때까지 ›' : '계속 ›';
        document.querySelectorAll('#browser-dock-menu [data-viewport]').forEach(b => {
            const v = b.querySelector('.menu-value');
            if (v) v.textContent = b.dataset.viewport === state.viewport ? '✓' : '';
        });
    }

    async function saveAppSetting(patch) {
        const res = await window.api.post('settings/app', patch, { reportError: false });
        if (res && res.status === 'ok') {
            window.api.appSettings = res.settings;
            renderMenu();
            return true;
        }
        setMessage((res && res.message) || '설정을 저장하지 못했습니다.', true);
        return false;
    }

    const api = {
        toggleDock(force) {
            const dock = $('browser-dock');
            if (!dock) return;
            state.dock = typeof force === 'boolean' ? force : !state.dock;
            dock.hidden = !state.dock;
            $('browser-dock-toggle')?.setAttribute('aria-pressed', String(state.dock));
            store.set(OPEN_KEY, state.dock ? '1' : '0');
            if (!state.dock) api.toggleMenu(false);
            render();
            reportPlacement(true);
            if (state.dock) {
                window.api.get('app-browser/status').then(s => {
                    render(s); reportPlacement(true);
                    // 공용 PC 알림(보안 점검 3번): 이 브라우저의 조종 통로에는 같은 PC의 다른 Windows 계정도 붙을 수 있다.
                    if (s && s.enabled === false) {
                        setMessage('RUNNIVE 브라우저를 꺼 두었습니다. ⚙️ 설정 → 실행 → RUNNIVE 브라우저에서 켤 수 있습니다.');
                    } else if (s && s.other_users_signed_in > 0) {
                        setMessage('이 PC에 다른 Windows 사용자가 로그인해 있습니다. 공용 PC라면 ⚙️ 설정 → 실행에서 RUNNIVE 브라우저를 끄는 것이 안전합니다.');
                    }
                }).catch(() => {});
                refreshServers();
            }
        },
        toggleServers(force) {
            state.showServers = typeof force === 'boolean' ? force : !state.showServers;
            render();
            reportPlacement(true);
            if (state.showServers) refreshServers();
        },
        toggleMenu(force) {
            const menu = $('browser-dock-menu');
            if (!menu) return;
            state.menu = typeof force === 'boolean' ? force : !state.menu;
            menu.hidden = !state.menu;
            $('browser-dock-menu-btn')?.setAttribute('aria-expanded', String(state.menu));
            if (state.menu) renderMenu();
            reportPlacement(true);
        },
        async menu(action, value) {
            api.toggleMenu(false);
            if (action === 'external') {
                if (!state.url || state.url === 'about:blank') { setMessage('열 페이지가 없습니다.', true); return; }
                if (await call('app-browser/external', {})) setMessage('기본 브라우저에서 열었습니다.');
            } else if (action === 'screenshot') {
                const res = await call('app-browser/screenshot', {});
                if (res) setMessage(`스크린샷을 저장했습니다: ${res.path}`);
            } else if (action === 'open-file') {
                const res = await call('app-browser/open-file', {});
                if (res && res.cancelled) setMessage('');
                else if (res) { state.showServers = false; render(); reportPlacement(true); }
            } else if (action === 'viewport') {
                const res = await call('app-browser/viewport', { preset: value });
                if (res) { state.viewport = value; setMessage(value === 'responsive' ? '' : '화면 크기를 변경했습니다. 칸보다 크면 축소해서 보입니다.'); }
            } else if (action === 'links-here') {
                const st = window.api.appSettings || {};
                await saveAppSetting({ app_browser_links_here: st.app_browser_links_here === false });
            } else if (action === 'prewarm') {
                const st = window.api.appSettings || {};
                if (await saveAppSetting({ app_browser_prewarm: st.app_browser_prewarm !== true })) {
                    setMessage((window.api.appSettings || {}).app_browser_prewarm
                        ? '다음부터 RUNNIVE를 켤 때 브라우저를 뒤에서 미리 켜 둡니다(메모리를 조금 더 사용합니다).' : '');
                }
            } else if (action === 'keep-cookies') {
                const st = window.api.appSettings || {};
                const keep = st.app_browser_keep_cookies === false;   // 뒤집는다
                if (await saveAppSetting({ app_browser_keep_cookies: keep })) {
                    setMessage(keep ? '로그인을 계속 유지합니다.' : 'RUNNIVE를 닫으면 이 브라우저의 로그인과 사이트 세션 정보를 삭제합니다.');
                }
            } else if (action === 'clear-data') {
                await api.clearData();
            }
        },
        // ⋮ 메뉴와 ⚙️ 설정 → 실행의 "데이터 지우기…"가 같이 쓴다. 이 브라우저 전용 프로필만 지운다
        // (backend AppBrowser.clear_data - WebView2 공식 기능).
        async clearData() {
            const ok = await window.api.confirmDialog(
                'RUNNIVE 브라우저의 로그인 상태와 사이트 데이터(캐시·기록·사이트 권한 포함)가 초기화됩니다. '
                + 'Chrome이나 평소 Edge의 데이터에는 영향을 주지 않습니다.',
                { title: '브라우저 데이터를 삭제할까요?', okText: '브라우저 데이터 삭제', danger: true });
            if (!ok) return false;
            const result = $('set-clear-browser-data-result');
            const btn = $('set-clear-browser-data');
            const say = (text, isError = false) => {
                setMessage(text, isError);
                if (result) { result.textContent = text; result.style.color = isError ? 'var(--st-error)' : ''; }
            };
            say('브라우저 데이터를 삭제하는 중입니다.');
            if (btn) btn.disabled = true;
            state.busy = true;
            try {
                const res = await window.api.post('app-browser/clear-data', {}, { reportError: false });
                if (res && res.status === 'ok') {
                    if ('open' in res) render(res);
                    say('브라우저 데이터를 삭제했습니다. 로그인했던 사이트는 다시 로그인해야 합니다.');
                    return true;
                }
                say((res && res.message) || '브라우저 데이터를 삭제하지 못했습니다.', true);
                return false;
            } finally {
                state.busy = false;
                if (btn) btn.disabled = false;
            }
        },
        async open() {
            setMessage('브라우저를 켜는 중입니다.');
            state.busy = true;
            try {
                if (await call('app-browser/open', { url: '' })) { setMessage(''); reportPlacement(true); }
            } finally { state.busy = false; }
        },
        async close() {
            state.busy = true;
            try {
                if (await call('app-browser/close', {})) {
                    setMessage('브라우저를 껐습니다. 로그인 정보는 남아 있어서 다시 켜면 이어집니다.');
                    refreshServers();
                }
            } finally { state.busy = false; }
        },
        async go() {
            const url = ($('app-browser-url')?.value || '').trim();
            if (!url) { setMessage('이동할 주소를 입력해 주세요.', true); return; }
            await openUrl(url);
        },
        async navigate(action) {
            if (!state.open) { setMessage('먼저 주소를 입력하거나 서버를 켜 주세요.', true); return; }
            await call('app-browser/navigate', { action });
        },
        async toggleMode() {
            const mode = state.mode === 'window' ? 'embedded' : 'window';
            const res = await call('app-browser/mode', { mode });
            if (res) {
                setMessage('');
                reportPlacement(true);
                if (mode === 'embedded' && res.open && !res.embedded) {
                    setMessage('RUNNIVE 창을 찾지 못해 붙이지 못했습니다. 별도 창으로 계속 사용합니다.', true);
                }
            }
        },
        async front() { await call('app-browser/front', {}); },

        // 서버
        async startServer(id) {
            const res = await call('web-servers/start', { id });
            if (!res) return;
            const s = res.server;
            if (!s.command || s.state === 'running') { await openUrl(s.url); return; }
            state.pendingOpen = id;
            setMessage(`${s.name}을(를) 켜는 중입니다. 주소가 응답하면 바로 엽니다.`);
            await refreshServers();
        },
        async stopServer(id) {
            if (await call('web-servers/stop', { id })) { setMessage(''); await refreshServers(); }
        },
        toggleServerLog(id) {
            state.expanded = state.expanded === id ? null : id;
            renderServers();
        },
        editServer(id) {
            const s = state.servers.find(x => x.id === id) || null;
            state.editing = s ? s.id : null;
            $('web-server-modal-title').textContent = s ? '서버 수정' : '서버 추가';
            $('ws-name').value = s ? s.name : '';
            $('ws-url').value = s ? s.url : '';
            $('ws-command').value = s ? (s.command || '') : '';
            $('ws-cwd').value = s ? (s.cwd || '') : '';
            $('ws-error').textContent = '';
            $('ws-delete-btn').style.display = s ? '' : 'none';
            $('web-server-modal').style.display = 'flex';
            setTimeout(() => $('ws-name')?.focus(), 0);
        },
        closeServerModal() {
            $('web-server-modal').style.display = 'none';
            state.editing = null;
        },
        async saveServer() {
            const body = {
                id: state.editing, name: $('ws-name').value.trim(), url: $('ws-url').value.trim(),
                command: $('ws-command').value.trim(), cwd: $('ws-cwd').value.trim(),
            };
            const res = await window.api.post('web-servers/save', body, { reportError: false });
            if (res && res.status === 'ok') {
                api.closeServerModal();
                await refreshServers();
            } else {
                $('ws-error').textContent = (res && res.message) || '저장하지 못했습니다.';
            }
        },
        async deleteServer() {
            if (!state.editing) return;
            const s = state.servers.find(x => x.id === state.editing);
            const ok = await window.api.confirmDialog(
                `'${s ? s.name : ''}' 서버를 목록에서 제외합니다.${s && s.command ? ' 켜져 있으면 끕니다.' : ''} 프로젝트 파일은 변경하지 않습니다.`,
                { title: '서버 삭제', okText: '삭제', danger: true });
            if (!ok) return;
            if (await call('web-servers/delete', { id: state.editing })) {
                api.closeServerModal();
                await refreshServers();
            }
        },
    };

    window.OrnelAppBrowser = api;
    document.addEventListener('DOMContentLoaded', () => {
        const box = $('app-browser-viewport');
        if (box && window.ResizeObserver) new ResizeObserver(() => reportPlacement()).observe(box);
        window.addEventListener('resize', () => reportPlacement());
        document.addEventListener('visibilitychange', () => reportPlacement());
        // Ornel 창(설정·확인 등)이 뜨거나 닫히는 순간 바로 브라우저를 숨기거나 되살린다 - 확인 고리(250ms)를 기다리지 않게.
        if (window.MutationObserver) {
            // 관찰자 알림은 이미 한 번에 묶여 온다. requestAnimationFrame으로 미루면 안 된다 - 진짜 창이
            // 위에 올라앉아 있는 동안 본창의 그리기가 늦어져 그만큼(200ms+) 늦게 숨는다.
            const touchesOverlay = m => (m.target.classList && m.target.classList.contains('modal-overlay'))
                || [...m.addedNodes, ...m.removedNodes].some(n => n.classList && n.classList.contains('modal-overlay'));
            new MutationObserver(list => {
                if (list.some(touchesOverlay)) reportPlacement();
            }).observe(document.body, { subtree: true, childList: true, attributes: true, attributeFilter: ['style', 'class', 'hidden'] });
        }
        document.addEventListener('click', ev => {
            if (state.menu && !ev.target.closest('#browser-dock-menu, #browser-dock-menu-btn')) api.toggleMenu(false);
        });
        document.addEventListener('keydown', ev => { if (ev.key === 'Escape' && state.menu) api.toggleMenu(false); });
        setupResize();
        if (store.get(OPEN_KEY) === '1') api.toggleDock(true);
        setTimeout(loop, 600);
    });
})();
