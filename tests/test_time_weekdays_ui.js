// SPDX-FileCopyrightText: 2026 ORNel
// SPDX-License-Identifier: GPL-3.0-only
// ⏰ 시간 조건 '매일'의 요일 단추(frontend/main.js · index.html, r9 테스터: '평일 아침 9시').
//
//  - 매일 반복을 고르면 요일 줄이 보이고, 한 번만이면 숨는다. 새 조건은 일곱 개 다 눌린 채(매일).
//  - 단추를 끄고 켜면 저장할 때 weekdays로 간다(0=월). 일곱 개 다 = 빈 목록(매일, 옛 모양).
//  - 하나도 안 고르면 저장하지 않고 알린다(몰래 '매일'로 바꾸지 않는다).
//  - '평일'·'매일' 단추, 요약 글('평일'·'월·수·금'), 조건 목록 요약.
const assert = require('assert');
const fs = require('fs');
const path = require('path');
const vm = require('vm');

const ROOT = path.resolve(__dirname, '..');
const source = fs.readFileSync(path.join(ROOT, 'frontend', 'main.js'), 'utf8');
const html = fs.readFileSync(path.join(ROOT, 'frontend', 'index.html'), 'utf8');

const context = vm.createContext({ console, setTimeout, clearTimeout, Math, Date, JSON, window: {},
    location: { origin: 'http://127.0.0.1:8000' } });
vm.runInContext(`${source.slice(source.indexOf('function esc('), source.indexOf('\nconst api = new ApiClient();'))}\nthis.ApiClient = ApiClient;`, context);

function fakeEl(id) {
    return {
        id, value: '', textContent: '', style: {}, dataset: {}, attrs: {},
        setAttribute(k, v) { this.attrs[k] = String(v); }, getAttribute(k) { return this.attrs[k] ?? null; },
        querySelector: () => null, querySelectorAll: () => [],
    };
}

function client() {
    const elements = {};
    const days = [0, 1, 2, 3, 4, 5, 6].map(d => { const b = fakeEl(`day-${d}`); b.dataset.day = String(d); b.setAttribute('aria-pressed', 'true'); return b; });
    context.document = {
        getElementById: id => (elements[id] ||= fakeEl(id)),
        querySelectorAll: sel => (sel === '#cond-time-days-row .cond-day' ? days : []),
        querySelector: () => null,
    };
    const c = Object.create(context.ApiClient.prototype);
    c.posts = [];
    c.toasts = [];
    c.post = async (p, b) => { c.posts.push({ p, b: JSON.parse(JSON.stringify(b)) }); throw new Error('stop-after-post'); };
    c.showToast = m => c.toasts.push(m);
    c.el = id => context.document.getElementById(id);
    c._editingConditionIndex = null;
    c.search_regions = [];
    c.days = days;
    return c;
}

async function save(c, mode = 'daily') {
    c.el('cond-type').value = 'time';
    c.el('cond-time-mode').value = mode;
    c.el('cond-time-clock').value = '09:00';
    c.el('cond-time-date').value = '2026-12-01';
    c.posts = [];
    try { await c.saveCondition(); } catch (e) { if (e.message !== 'stop-after-post') throw e; }
    return c.posts[0]?.b;
}

(async () => {
    // HTML: 일곱 요일 단추 + 평일·매일, 요약 칸
    for (const [d, n] of ['월', '화', '수', '목', '금', '토', '일'].entries()) {
        assert(html.includes(`data-day="${d}" aria-pressed="true" onclick="api.toggleCondTimeDay(${d})">${n}</button>`), `${n} 버튼이 없다`);
    }
    assert(html.includes(`onclick="api.setCondTimeDays([0, 1, 2, 3, 4])">평일</button>`));
    assert(html.includes(`onclick="api.setCondTimeDays([])">매일</button>`));
    assert(html.includes('id="cond-time-days-summary"'));

    const c = client();
    // 매일이면 요일 줄이 보이고, 한 번만이면 숨는다
    c.el('cond-time-mode').value = 'daily'; c.onCondTimeModeChange();
    assert.strictEqual(c.el('cond-time-days-row').style.display, 'flex');
    c.el('cond-time-mode').value = 'once'; c.onCondTimeModeChange();
    assert.strictEqual(c.el('cond-time-days-row').style.display, 'none');

    // 일곱 개 다 = 매일 → 빈 목록
    c.setCondTimeDays([]);
    assert.strictEqual(c.el('cond-time-days-summary').textContent, '매일');
    let body = await save(c);
    assert.deepStrictEqual(body.weekdays, []);
    assert.strictEqual(body.scheduled_time, '09:00:00');

    // 토·일을 끄면 평일
    c.toggleCondTimeDay(5); c.toggleCondTimeDay(6);
    assert.strictEqual(c.el('cond-time-days-summary').textContent, '평일');
    body = await save(c);
    assert.deepStrictEqual(body.weekdays, [0, 1, 2, 3, 4]);

    // 월·수·금
    c.setCondTimeDays([0, 2, 4]);
    assert.strictEqual(c.el('cond-time-days-summary').textContent, '월·수·금');
    assert.deepStrictEqual(c.days.map(b => b.getAttribute('aria-pressed')), ['true', 'false', 'true', 'false', 'true', 'false', 'false']);
    body = await save(c);
    assert.deepStrictEqual(body.weekdays, [0, 2, 4]);

    // 하나도 안 고르면 막는다
    [0, 2, 4].forEach(d => c.toggleCondTimeDay(d));
    assert.strictEqual(c.el('cond-time-days-summary').textContent, '요일을 선택하세요');
    body = await save(c);
    assert.strictEqual(body, undefined, '요일 없이 저장됐다');
    assert(c.toasts.some(m => m.includes('요일을 하나 이상')), c.toasts);

    // 한 번만은 요일을 보내도 빈 목록(뜻 없음)
    body = await save(c, 'once');
    assert.deepStrictEqual(body.weekdays, []);

    // 요약 말(엔진 weekday_label과 같은 말)
    const L = context.ApiClient.weekdayLabel;
    assert.strictEqual(L(undefined), '매일');
    assert.strictEqual(L([0, 1, 2, 3, 4, 5, 6]), '매일');
    assert.strictEqual(L([5, 6]), '주말');
    assert.strictEqual(L([4, 0, 2]), '월·수·금');

    console.log('test_time_weekdays_ui: ok');
})().catch(e => { console.error(e); process.exit(1); });
