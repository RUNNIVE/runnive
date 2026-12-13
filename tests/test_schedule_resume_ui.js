// SPDX-FileCopyrightText: 2026 ORNel
// SPDX-License-Identifier: GPL-3.0-only
// ⏰ 로그인 뒤 예약 다시 켜기의 화면 쪽(서버는 tests/test_schedule_resume.py).
// ⏰ 창의 '재부팅돼도 이어서' 칸, 맨 위 띠의 [이번엔 켜지 않기], ⚙️ 설정의 '로그인 뒤 다시 켜 둘 예약' 줄.
const assert = require('assert');
const fs = require('fs');
const path = require('path');
const vm = require('vm');

const ROOT = path.resolve(__dirname, '..');
const source = fs.readFileSync(path.join(ROOT, 'frontend', 'main.js'), 'utf8');
const html = fs.readFileSync(path.join(ROOT, 'frontend', 'index.html'), 'utf8');

class El {
    constructor(id = '') { this.id = id; this.style = {}; this.dataset = {}; this.textContent = ''; this.value = ''; this.checked = false; this.hidden = false; }
    setAttribute() {}
    getAttribute() { return null; }
    focus() {}
}
const els = {};
const get = id => (els[id] = els[id] || new El(id));
const document = { getElementById: get, querySelectorAll: () => [], querySelector: () => null };
const context = vm.createContext({ console, setTimeout: f => { f(); return 0; }, clearTimeout, Math, Date, JSON, Number, window: {}, document });
vm.runInContext(`${source.slice(source.indexOf('const HTML_ESCAPE_MAP'), source.indexOf('\nconst api = new ApiClient();'))}\nthis.ApiClient = ApiClient;`, context);
const c = Object.create(context.ApiClient.prototype);

(async () => {
    // 화면에 있다
    assert(html.includes('id="qs-resume"') && html.includes('api.onQuickScheduleResumeToggle()'));
    assert(html.includes('id="schedule-resume-banner"') && html.includes('api.cancelScheduleResume()'));
    assert(html.includes('id="schedule-resume-text"') && html.includes('api.turnOffScheduleResume()'));

    // 칸을 켜면 로그인하면 Ornel 켜기도 함께
    get('qs-resume').checked = true;
    get('qs-signin').checked = false;
    c.onQuickScheduleResumeToggle();
    assert.strictEqual(get('qs-signin').checked, true);

    // 창을 열 때: 이 매크로가 정해져 있으면 켜진 채, 다른 매크로면 바뀐다고 알린다
    c.appState = { conditions: [], global_sequence: [], cycles: [] };
    c.get = async () => ({ enabled: true });
    c.appSettings = { schedule_resume: '아침.json' };
    c.currentFilename = '아침.json';
    await c.openQuickScheduleModal();
    assert.strictEqual(get('qs-resume').checked, true);
    assert.strictEqual(get('qs-resume-other').hidden, true);
    c.currentFilename = '저녁.json';
    await c.openQuickScheduleModal();
    assert.strictEqual(get('qs-resume').checked, false);
    assert(get('qs-resume-other').textContent.includes('아침') && !get('qs-resume-other').hidden);

    // 맞춘 뒤 반영: 켜면 먼저 저장하고, 저장된 이름으로 켠다
    const posts = [];
    let saved = 0;
    c.post = async (url, body) => {
        posts.push([url, JSON.parse(JSON.stringify(body))]);
        return { status: 'ok', macro: body.enabled ? body.macro : '' };
    };
    c.saveMacro = async () => { saved++; c.currentFilename = '저녁.json'; return true; };
    c.notify = async () => {};
    c.reportRequestFailure = async () => {};
    c.showToast = () => {};
    get('qs-resume').checked = true; get('qs-resume').dataset.was = '0';
    assert.strictEqual(await c._applyQuickScheduleResume(), true);
    assert.strictEqual(saved, 1);
    assert.deepStrictEqual(posts.at(-1), ['settings/schedule-resume', { macro: '저녁.json', enabled: true }]);
    assert.strictEqual(c.appSettings.schedule_resume, '저녁.json');
    assert(get('schedule-resume-text').textContent.includes('저녁') && get('schedule-resume-off').style.display === '');
    // 저장을 취소하면 켜지 않는다
    posts.length = 0;
    c.saveMacro = async () => false;
    assert.strictEqual(await c._applyQuickScheduleResume(), false);
    assert.strictEqual(posts.length, 0);
    // 켜져 있던 것을 끄면 끈다, 손대지 않았으면 아무것도 보내지 않는다
    get('qs-resume').checked = false; get('qs-resume').dataset.was = '1';
    await c._applyQuickScheduleResume();
    assert.deepStrictEqual(posts.at(-1), ['settings/schedule-resume', { macro: '저녁.json', enabled: false }]);
    assert(get('schedule-resume-text').textContent.startsWith('없음') && get('schedule-resume-off').style.display === 'none');
    posts.length = 0;
    get('qs-resume').dataset.was = '0';
    await c._applyQuickScheduleResume();
    assert.strictEqual(posts.length, 0);

    // 맨 위 띠: 알리고 기다리는 동안만, [이번엔 켜지 않기]는 그만두기를 보낸다
    c.renderScheduleResumeBanner({ schedule_resume_pending: '아침.json' });
    assert.strictEqual(get('schedule-resume-banner').hidden, false);
    assert(get('schedule-resume-banner-text').textContent.includes('‘아침’'));
    c.renderScheduleResumeBanner({ schedule_resume_pending: null });
    assert.strictEqual(get('schedule-resume-banner').hidden, true);
    c.getAppState = async () => {};
    c.post = async (url) => { posts.push([url]); return { status: 'ok', cancelled: true }; };
    await c.cancelScheduleResume();
    assert.deepStrictEqual(posts.at(-1), ['schedule/resume/cancel']);

    // 도움말·설정 설명이 새 길을 말한다
    assert(html.includes('<b><span class="ui-icon ui-icon-repeat" aria-hidden="true"></span> 재부팅돼도 이어서</b>를 켜면'), '도구 도움말');
    assert(html.includes('켜 둔 예약 하나만 1분 알린 뒤'), '문제 해결 도움말');

    console.log('schedule resume ui tests passed');
})().catch(e => { console.error(e); process.exit(1); });
