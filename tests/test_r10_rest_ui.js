// SPDX-FileCopyrightText: 2026 ORNel
// SPDX-License-Identifier: GPL-3.0-only
// 처음 쓰는 사람 시험 10차(2026-11-22)에서 남겨 둔 셋의 화면 쪽.
// ⏰ 정해진 시각마다 실행 창, 🧪 검사의 참고(ℹ) 줄, 알림 창 📱 기본값(연결돼 있을 때만 켜짐), 시간 조건 대기의 감지 기준 설명.
const assert = require('assert');
const fs = require('fs');
const path = require('path');
const vm = require('vm');

const ROOT = path.resolve(__dirname, '..');
const source = fs.readFileSync(path.join(ROOT, 'frontend', 'main.js'), 'utf8');
const html = fs.readFileSync(path.join(ROOT, 'frontend', 'index.html'), 'utf8');

class El {
    constructor(id = '') {
        this.id = id; this.style = {}; this.dataset = {}; this.textContent = ''; this.value = ''; this.checked = false;
        this._attrs = {};
    }
    setAttribute(k, v) { this._attrs[k] = String(v); }
    getAttribute(k) { return this._attrs[k] ?? null; }
    focus() {}
}
const els = {};
const get = id => (els[id] = els[id] || new El(id));
const dayButtons = [0, 1, 2, 3, 4, 5, 6].map(d => { const b = new El(); b.dataset.day = String(d); return b; });
const document = {
    getElementById: get,
    querySelectorAll: sel => (sel === '#qs-days-row .cond-day' ? dayButtons : []),
    querySelector: () => null,
};
const context = vm.createContext({ console, setTimeout: f => { f(); return 0; }, clearTimeout, Math, Date, JSON, Number, window: {}, document });
vm.runInContext(`${source.slice(source.indexOf('const HTML_ESCAPE_MAP'), source.indexOf('\nconst api = new ApiClient();'))}\nthis.ApiClient = ApiClient;`, context);
const c = Object.create(context.ApiClient.prototype);

(async () => {
    // ── ⏰ 정해진 시각마다 실행 ──
    assert(html.includes('onclick="api.openQuickScheduleModal()"'), '홈 알림·조건에 단추');
    assert(html.includes('id="quick-schedule-modal"') && html.includes('id="qs-signin"'));
    c.appState = { conditions: [], global_sequence: [{ type: 'cycle', cycle_index: 0 }], cycles: [{ name: 'a', actions: [] }] };
    c.get = async url => (url === 'settings/start-at-signin' ? { enabled: false } : {});
    await c.openQuickScheduleModal();
    assert.strictEqual(get('qs-time').value, '09:00');
    assert.deepStrictEqual(JSON.parse(JSON.stringify(c.readQuickScheduleDays())), [0, 1, 2, 3, 4], '처음에는 평일');
    assert(get('qs-summary').textContent.includes('평일 09:00'));
    const posts = [];
    let notified = '';
    c.post = async (url, body) => {
        posts.push([url, JSON.parse(JSON.stringify(body))]);
        if (url === 'settings/app') return { status: 'ok', settings: { enable_schedule: true } };
        if (url === 'schedule/quick') return { status: 'added', label: '평일 07:30' };
        return { status: 'ok' };
    };
    c.appSettings = { enable_schedule: false };
    c.applyAppSettings = () => {};
    c.getAppState = async () => {};
    c.showToast = () => {};
    c.notify = async m => { notified = m; };
    let asked = null;
    c.confirmDialog = async (m, o) => { asked = [m, o]; return false; };   // 맞춘 뒤 켜 두기를 묻는다(11차) - 여기선 '나중에'
    c.loadStartAtSignIn = () => {};
    get('qs-time').value = '07:30';
    get('qs-signin').checked = true;            // 로그인하면 켜기도 켠다
    await c.saveQuickSchedule();
    assert.deepStrictEqual(posts.map(p => p[0]), ['settings/app', 'schedule/quick', 'settings/start-at-signin']);
    assert.deepStrictEqual(posts[1][1], { time: '07:30', weekdays: [0, 1, 2, 3, 4] });
    assert(asked && asked[0].includes('평일 07:30') && asked[1].okText === '▶ 지금 켜 두기', JSON.stringify(asked));
    // 요일을 다 끄면 보내지 않는다
    posts.length = 0;
    dayButtons.forEach(b => b.setAttribute('aria-pressed', 'false'));
    await c.saveQuickSchedule();
    assert.strictEqual(posts.length, 0);
    // 이미 맨 앞에 시각 기다리기가 있으면 그 시각·요일로 연다
    c.appState = { conditions: [{ cond_type: 'time', time_mode: 'daily', scheduled_time: '18:15:00', weekdays: [5, 6] }],
        global_sequence: [{ type: 'trigger', condition_index: 0 }, { type: 'cycle', cycle_index: 0 }], cycles: [{ actions: [] }] };
    await c.openQuickScheduleModal();
    assert.strictEqual(get('qs-time').value, '18:15');
    assert.deepStrictEqual(JSON.parse(JSON.stringify(c.readQuickScheduleDays())), [5, 6]);

    // ── 🧪 검사의 참고 줄은 '확인해 볼 것'으로 세지 않는다 ──
    c.post = async () => ({ status: 'ok', warnings: [], info: ['전체 반복이 무한이고 ⏰ 평일 09:00 기다리기가 있어'] });
    await c.checkMacro();
    assert(notified.startsWith('찾은 실수가 없습니다') && notified.includes('ℹ 전체 반복이 무한'), notified);

    // ── 알림 창 📱: 새로 만들 때 연결돼 있을 때만 켜짐, 경고는 켰을 때만 ──
    assert(!/id="nt-remote" checked/.test(html), 'HTML에서 미리 켜 두지 않는다');
    c.appState = { actions: {} };
    c._setModalMode = () => {};
    c.appSettings = { enable_remote_notify: false };
    c.get = async () => ({ discord: {}, telegram: {} });
    c.openNotifyModal();
    await new Promise(r => setImmediate(r));
    assert.strictEqual(get('nt-remote').checked, false, '연결 안 됐으면 꺼진 채로');
    assert.strictEqual(get('nt-remote-status').style.display, 'none', '꺼 두었으면 경고도 없다');
    get('nt-remote').checked = true;
    c.onNotifyRemoteToggle();
    assert.strictEqual(get('nt-remote-status').style.display, '', '켜면 연결하라는 경고');
    c.appSettings = { enable_remote_notify: true };
    c.get = async () => ({ discord: { enabled: true, webhook_set: true }, telegram: {} });
    c.openNotifyModal();
    await new Promise(r => setImmediate(r));
    assert.strictEqual(get('nt-remote').checked, true, '연결돼 있으면 켜 둔다');
    assert.strictEqual(get('nt-remote-status').style.display, 'none');
    c.appState = { actions: { x: { name: 'n', message: 'm', remote: false } } };
    c.openNotifyModal('x');
    await new Promise(r => setImmediate(r));
    assert.strictEqual(get('nt-remote').checked, false, '예전 액션은 저장된 값 그대로');

    // ── 시간 조건 대기의 감지 기준 설명 ──
    assert(source.includes("⏰ 시간 조건은 정한 시각이 되면 맞습니다"));
    console.log('r10 rest ui tests passed');
})().catch(e => { console.error(e); process.exit(1); });
