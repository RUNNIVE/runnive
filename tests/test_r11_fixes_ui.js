// SPDX-FileCopyrightText: 2026 ORNel
// SPDX-License-Identifier: GPL-3.0-only
// 처음 쓰는 사람 시험 11차(2026-11-22)에서 고친 것의 화면 쪽.
// - 조건·화면 인식 클릭: 글자 칸에 적고 ➕ 추가를 안 눌러도 저장 때 넣는다(11차 b)
// - 사이클 속성: 이미 '창 안에서'로 도는 사이클은 설정이 꺼져 있어도 칸을 보인다(11차 a)
// - 홈 목록: 창으로 고치는 액션 줄은 그 자리에서 고치는 창(11차 a)
// - 홈 목록: 매일 시각을 기다리는 무한 반복은 '정한 시각마다 한 번씩'(11차 a)
// - 예약 실행: 맞춘 뒤 '▶ 지금 켜 두기'를 묻는다(11차 a·b)
// - 리허설 질문 창은 Esc·배경 누름으로 닫히지 않는다(11차 b)
const assert = require('assert');
const fs = require('fs');
const path = require('path');
const vm = require('vm');

const ROOT = path.resolve(__dirname, '..');
const source = fs.readFileSync(path.join(ROOT, 'frontend', 'main.js'), 'utf8');
const html = fs.readFileSync(path.join(ROOT, 'frontend', 'index.html'), 'utf8');
const OL = require(path.join(ROOT, 'frontend', 'onelist.js'));

class El {
    constructor(id = '') { this.id = id; this.style = {}; this.dataset = {}; this.textContent = ''; this.value = ''; this.innerHTML = ''; this.checked = false; }
    appendChild() {}
    focus() {}
    setAttribute() {}
}
const els = {};
const get = id => (els[id] = els[id] || new El(id));
const document = { getElementById: get, querySelectorAll: () => [], querySelector: () => null, createElement: () => new El() };
const context = vm.createContext({ console, setTimeout: f => { f(); return 0; }, clearTimeout, Math, Date, JSON, Number,
    window: { OrnelOneList: OL }, document });
vm.runInContext(`${source.slice(source.indexOf('const HTML_ESCAPE_MAP'), source.indexOf('\nconst api = new ApiClient();'))}
this.ApiClient = ApiClient; this.HOME_EDIT_IN_PLACE = HOME_EDIT_IN_PLACE;`, context);
const c = Object.create(context.ApiClient.prototype);

(async () => {
    // ── 조건: 칸에 남은 글자를 저장 전에 넣는다 ──
    let sent = null;
    c._conditionTexts = [];
    c._conditionImages = [];
    c._editingConditionIndex = null;
    get('cond-type').value = 'text';
    get('cond-text-target').value = ' 300 ';
    get('cond-match-mode').value = 'any';
    get('cond-text-match').value = 'word';
    c.post = async (url, body) => { sent = [url, JSON.parse(JSON.stringify(body))]; return { status: 'error', message: '여기까지만' }; };
    c.reportRequestFailure = async () => {};
    c.showToast = () => {};
    c.notify = async () => {};
    await c.saveCondition().catch(() => {});
    assert(sent, '조건을 전송하지 않았다');
    assert.deepStrictEqual(sent[1].texts, ['300'], '칸에 입력한 텍스트가 빠졌다');
    assert.strictEqual(get('cond-text-target').value, '', '추가한 뒤 칸을 비운다');
    // 이미 넣었으면 두 번 넣지 않는다(칸이 비어 있음)
    sent = null;
    await c.saveCondition().catch(() => {});
    assert.deepStrictEqual(sent[1].texts, ['300']);

    // ── 화면 인식 클릭도 같다 ──
    c._fcTexts = [];
    c._fcImages = [];
    get('fc-target-type').value = 'text';
    get('fc-text-input').value = '확인';
    let toast = '';
    c.showToast = m => { toast = m; };
    await c.saveFindClickAction().catch(() => {});
    assert.deepStrictEqual(JSON.parse(JSON.stringify(c._fcTexts)), ['확인']);
    assert(!toast.includes('하나 이상'), toast);

    // ── 사이클 속성의 '창 안에서' 칸 ──
    c.appSettings = { enable_window_binding: false };
    c._syncCycleWbVisibility(true);
    assert.strictEqual(get('cycle-edit-wb-row').style.display, '', '창 안에서로 실행되는 사이클인데 칸을 숨겼다');
    assert.strictEqual(get('cycle-edit-wb-off').style.display, 'none', "창 안에서로 실행되는 사이클인데 '꺼져 있습니다'");
    c._syncCycleWbVisibility(false);
    assert.strictEqual(get('cycle-edit-wb-row').style.display, 'none');
    assert.strictEqual(get('cycle-edit-wb-off').style.display, '');
    c.appSettings = { enable_window_binding: true };
    c._syncCycleWbVisibility(false);
    assert.strictEqual(get('cycle-edit-wb-row').style.display, '');
    assert(/this\._syncCycleWbVisibility\(!!wb\.enabled\)/.test(source), '속성 창을 열 때 그 사이클 기준으로 맞춘다');

    // ── 홈 목록 줄: 창으로 고치는 액션은 그 자리에서 ──
    const opened = [];
    const reveals = [];
    c.openEditActionModal = (...a) => opened.push(a);
    c.revealFromRunMap = t => reveals.push(JSON.parse(JSON.stringify(t)));
    c.appState = { action_order: ['k', 'p'], actions: { k: { id: 'k', type: 'key_down' }, p: { id: 'p', type: 'paste' } },
        cycles: [{ actions: [{ action_id: 'k' }, { action_id: 'p' }, { type: 'trigger', cond_index: 0 }] }] };
    const click = data => c._onHomeListClick({ target: { closest: () => ({ dataset: data }) } });
    click({ olAct: 'open-step', ci: '0', raw: '1' });
    assert.deepStrictEqual(JSON.parse(JSON.stringify(opened)), [[1, true]], '붙여넣기 줄은 그 위치에서 수정하는 창');
    click({ olAct: 'open-step', ci: '0', raw: '0' });
    click({ olAct: 'open-step', ci: '0', raw: '2' });
    assert.deepStrictEqual(reveals, [{ kind: 'step', cycleIndex: 0, rawIndex: 0 }, { kind: 'step', cycleIndex: 0, rawIndex: 2 }],
        '키·트리거 줄은 예전처럼 사이클 탭으로');
    // 그 자리에서 여는 종류 = openEditActionModal이 좌표 편집기 대신 전용 창으로 여는 종류(새 전용 창이 생기면 여기서 실패)
    const editorStart = source.indexOf('    async openEditActionModal(');
    assert(editorStart >= 0, '액션 편집 진입점을 찾지 못했다');
    const draftAssignment = source.indexOf('this._editingAction = edit;', editorStart);
    assert(draftAssignment > editorStart, '좌표 편집용 초안이 만들어지는 위치를 찾지 못했다');
    const dedicated = [...source.slice(editorStart, draftAssignment)
        .matchAll(/if \(action\.type === '(\w+)'\)/g)].map(m => m[1]);
    assert.deepStrictEqual([...context.HOME_EDIT_IN_PLACE].sort(), dedicated.sort(), 'HOME_EDIT_IN_PLACE가 전용 창 종류와 다르다');

    // ── 홈 목록: 시각을 기다리는 무한 반복 ──
    const base = {
        actions: { a: { id: 'a', name: '열기', type: 'launch', path: 'notepad.exe' } }, action_order: ['a'],
        conditions: [{ name: '평일 09:00 예약', cond_type: 'time', time_mode: 'daily', scheduled_time: '09:00:00', weekdays: [0, 1, 2, 3, 4] }],
        cycles: [{ name: '사이클 1', actions: [{ action_id: 'a' }] }], current_cycle_idx: 0,
        global_settings: { loop_mode: 'infinite' },
    };
    const sched = OL.buildOneList(Object.assign({}, base, { global_sequence: [
        { type: 'trigger', condition_index: 0, is_background: false, target_type: 'none' }, { type: 'cycle', cycle_index: 0 }] }), c);
    assert.strictEqual(sched.repeat.short, '지정한 시각마다 한 번씩 (중지할 때까지)', sched.repeat.short);
    assert(OL.renderOneListHtml(sched, { placing: true }).includes('다음 시각을 기다립니다'));
    const plain = OL.buildOneList(Object.assign({}, base, { global_sequence: [{ type: 'cycle', cycle_index: 0 }] }), c);
    assert.strictEqual(plain.repeat.short, '중지할 때까지 계속');
    assert(OL.renderOneListHtml(plain, { placing: true }).includes('처음으로 돌아가 다시 실행합니다'));

    // ── 예약 실행: 맞춘 뒤 켜 두기 ──
    let started = 0;
    let asked = null;
    c.startEngine = async () => { started++; };
    c.confirmDialog = async (m, o) => { asked = [m, o]; return true; };
    c.getAppState = async () => {};
    c.setStartAtSignIn = async () => {};
    c.appSettings = { enable_schedule: true };
    c.readQuickScheduleDays = () => [5, 6];
    c.closeQuickScheduleModal = () => {};
    get('qs-time').value = '10:00';
    get('qs-signin').checked = false; get('qs-signin').dataset.was = '0';
    c.post = async url => (url === 'schedule/quick' ? { status: 'added', label: '주말 10:00' } : { status: 'ok' });
    c.appState = { is_running: false };
    await c.saveQuickSchedule();
    assert(asked[0].includes('저장만으로는 실행되지 않습니다') && asked[1].okText === '▶ 지금 켜 두기', JSON.stringify(asked));
    assert.strictEqual(started, 1, '▶ 지금 켜 두기를 눌렀는데 시작하지 않았다');
    c.confirmDialog = async () => false;
    await c.saveQuickSchedule();
    assert.strictEqual(started, 1, '나중에를 눌렀는데 시작했다');
    // 이미 돌고 있으면 묻지 않는다
    let notified = '';
    c.notify = async m => { notified = m; };
    c.confirmDialog = async () => { throw new Error('실행 중인데 확인했다'); };
    c.appState = { is_running: true };
    await c.saveQuickSchedule();
    assert(notified.includes('다음에 ▶ 시작할 때부터'), notified);
    // 로그인하면 켜기는 Ornel만 켠다고 말한다(재부팅 뒤 이어서 기다린다고 하지 않는다)
    const qs = html.slice(html.indexOf('id="quick-schedule-modal"'), html.indexOf('id="quick-schedule-modal"') + 6000);
    assert(qs.includes('로그인하면 RUNNIVE만 켜기') && !qs.includes('재부팅돼도 이어서 대기합니다'));

    // ── 리허설 질문 창은 답해야 닫힌다 ──
    assert(/<div id="dryrun-question-modal" class="modal-overlay" data-no-overlay-close="1"/.test(html), '리허설 질문 창이 Esc·배경 누름으로 닫힌다');

    // ── 📱 이름 ──
    assert(html.includes('<span class="ui-icon ui-icon-phone" aria-hidden="true"></span> 휴대폰으로도 받기'));

    console.log('r11 fixes ui tests passed');
})().catch(e => { console.error(e); process.exit(1); });
