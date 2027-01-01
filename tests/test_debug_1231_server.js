// SPDX-FileCopyrightText: 2026 ORNel
// SPDX-License-Identifier: GPL-3.0-only
// 서버·저장 디버깅(2026-12-31)의 화면 쪽: 버전 복원 버튼 글, 보안 키 삭제 실패 알림, AI 이어가기 켜기·끄기.
const assert = require('assert');
const fs = require('fs');
const path = require('path');
const vm = require('vm');

const ROOT = path.resolve(process.argv[2] || path.join(__dirname, '..'));
const source = fs.readFileSync(path.join(ROOT, 'frontend', 'main.js'), 'utf8');
const els = {};
const document = {
    getElementById: id => (els[id] = els[id] || { value: '', checked: false, style: {}, textContent: '', innerHTML: '' }),
    querySelectorAll: () => [], querySelector: () => null,
};
const window = {};
const context = vm.createContext({ console, setTimeout, clearTimeout, Math, Date, JSON, Number, encodeURIComponent, window, document });
vm.runInContext(`${source.slice(source.indexOf('const HTML_ESCAPE_MAP'), source.indexOf('\nconst api = new ApiClient();'))}\nthis.ApiClient = ApiClient;`, context);
const make = () => Object.assign(Object.create(context.ApiClient.prototype), {
    notes: [], posts: [],
    notify(message) { this.notes.push(message); },
    post(url, body) { this.posts.push([url, body]); return Promise.resolve({ status: 'ok' }); },
});

(async () => {
    // 복원 확인 창의 버튼은 [복원]이다 - 일괄 바꾸기로 [실행 취소]가 되어 뜻이 거꾸로였다
    let c = make();
    c._versionFile = '정산.json';
    c._versionPreviewLines = async () => ['요약'];
    let asked = null;
    c.confirmDialog = async (message, options) => { asked = options; return false; };
    await c.restoreVersion('0001');
    assert.strictEqual(asked.okText, '복원');

    // 보안 키 삭제가 실패하면 이유를 알린다(예전엔 아무 말이 없었다)
    c = make();
    c.confirmDialog = async () => true;
    c.loadCredentials = () => {};
    c.del = c.remove = async () => ({ status: 'error', message: '저장하지 못했습니다' });
    await c.deleteCredential('회사/메일');
    assert.deepStrictEqual(c.notes, ['저장하지 못했습니다']);
    c.del = c.remove = async () => ({ detail: 'Not Found', status: 'error' });
    await c.deleteCredential('회사/메일');
    assert.strictEqual(c.notes.length, 2);
    c.del = c.remove = async () => ({ status: 'deleted' });
    await c.deleteCredential('회사/메일');
    assert.strictEqual(c.notes.length, 2);

    // AI 이어가기 목록: 예약 실행과 같은 ON·OFF 표시와 켜기·끄기
    c = make();
    const soon = new Date(Date.now() + 90 * 60000).toISOString();
    const base = { kind: 'prime', repeat: 'daily', time: '03:03', window_title: 'Codex', text: '안녕' };
    c.get = async () => ({ running: true, schedules: [
        { ...base, id: 'a', name: '켠 것', enabled: true, next_run_at: soon },
        { ...base, id: 'b', name: '끈 것', enabled: false, next_run_at: null },
        { ...base, id: 'c', name: '지난 것', enabled: true, next_run_at: null }] });
    await c.renderRelayList();
    const cards = els['relay-list'].innerHTML.split('<div class="action-card">').slice(1);
    assert(cards[0].includes('⏰ ON — 1시간 30분 뒤 전송') && cards[0].includes("setRelayEnabled('a', false)") && cards[0].includes('>끄기<'), cards[0]);
    assert(cards[1].includes('⏰ OFF — ') && cards[1].includes("setRelayEnabled('b', true)") && cards[1].includes('>켜기<'), cards[1]);
    assert(cards[2].includes('⏰ ON — 다음 실행 없음'));
    await c.setRelayEnabled('b', true);
    assert.strictEqual(c.posts[0][0], 'prompt-schedules/b/enabled');
    assert.strictEqual(c.posts[0][1].enabled, true);

    // 수정 창의 저장은 켜짐을 말하지 않는다 - 꺼 둔 예약이 켜졌다
    c.closeRelayModal = () => {};
    c._relayEditingId = 'b';
    await c.saveRelay();
    assert.strictEqual(c.posts[1][0], 'prompt-schedules/b');
    assert(!('enabled' in c.posts[1][1]));

    // 영어 화면
    const plain = vm.createContext({ window });          // document 없이 읽으면 window.ornelI18n만 만든다
    for (const name of ['i18n/en', 'i18n/en_screen', 'i18n/en_code', 'i18n/en_engine', 'i18n']) {
        vm.runInContext(fs.readFileSync(path.join(ROOT, 'frontend', name + '.js'), 'utf8'), plain);
    }
    const tr = window.ornelI18n.makeTranslator(window.ORNEL_I18N.en).translateText;
    for (const text of ['⏰ ON — 1시간 30분 뒤 전송', 'ON — 5분 뒤 전송', '⏰ OFF — 켜기를 누르면 ON으로 변경됩니다', '⏰ ON — 다음 실행 없음',
        "⏰ '새벽'을(를) 완료했습니다.", "'새벽'을(를) 완료하지 못했습니다 — x", "매일 07:50 · 클릭 → 변수 '횟수' 변경 → 끝",
        "'app_settings'은(는) RUNNIVE가 사용하는 파일 이름입니다. 다른 이름을 입력하세요."]) {
        const out = tr(text);
        assert(out && !/[가-힣]/.test(out.replace(/새벽|클릭|끝|횟수/g, '')), `${text} → ${out}`);
    }
    console.log('ok');
})().catch(error => { console.error(error); process.exit(1); });
