// SPDX-FileCopyrightText: 2026 ORNel
// SPDX-License-Identifier: GPL-3.0-only
// 처음 쓰는 사람 시험 13차(2026-11-22)의 화면 쪽: 실패 요약 제목·직접 수정·다음 시작 안내·단추 설명, 되돌린 뒤 안내.
const assert = require('assert');
const fs = require('fs');
const path = require('path');
const vm = require('vm');

const ROOT = path.resolve(__dirname, '..');
const source = fs.readFileSync(path.join(ROOT, 'frontend', 'main.js'), 'utf8');
const html = fs.readFileSync(path.join(ROOT, 'frontend', 'index.html'), 'utf8');

class El { constructor(id) { this.id = id; this.style = {}; this.textContent = ''; } click() { this.clicked = (this.clicked || 0) + 1; } }
const els = {};
const get = id => (els[id] = els[id] || new El(id));
const tab = new El('tab');
const document = { getElementById: get, querySelector: sel => (sel === '[data-tab="cycle"]' ? tab : null), querySelectorAll: () => [] };
const context = vm.createContext({ console, setTimeout: f => { f(); return 0; }, clearTimeout, Math, Date, JSON, Number, window: {}, document });
vm.runInContext(`${source.slice(source.indexOf('const HTML_ESCAPE_MAP'), source.indexOf('\nconst api = new ApiClient();'))}\nthis.ApiClient = ApiClient;`, context);
const c = Object.create(context.ApiClient.prototype);

// ── 제목 ──
assert.strictEqual(c._failureTitle({ kind: 'window_not_found', cycle_name: '보고서에 적기', action_name: '' }),
    '사이클 ‘보고서에 적기’ 시작 전 — ‘창 안에서’ 창을 찾지 못함');
assert.strictEqual(c._failureTitle({ action_name: '저장', action_index: 1 }), '액션 2 · 저장');
assert.strictEqual(c._failureTitle({ action_name: '', action_index: 0, cycle_name: 'A' }), '액션 1 · 사이클 ‘A’');
assert.strictEqual(c._failureTitle({ cycle_name: 'A' }), '사이클 ‘A’');
assert(!c._failureTitle({}).includes('이름 없는 액션'));

// ── 직접 수정: 창을 못 찾았으면 그 사이클의 창 안에서 칸 ──
const opened = [];
c.openBoxWindowSetting = ci => opened.push(ci);
c.openCycleStepModal = () => { throw new Error('스텝 창을 열면 안 된다'); };
c.showToast = () => { throw new Error('사이클 화면만 열면 안 된다'); };
c._lastFailure = { kind: 'window_not_found', cycle_index: 0, action_index: null };
c.editFailedAction();
assert.deepStrictEqual(opened, [0]);

// ── 다음 시작 안내 ──
c._lastFailure = { kind: 'window_not_found' };
c._renderFailureResumeNote({ last_stop_point: { label: 'x' } });
assert(get('failure-resume-note').textContent.includes('이어서 할지'));
c._renderFailureResumeNote({ last_stop_point: null });
assert(get('failure-resume-note').textContent.includes('처음부터 돕니다') && get('failure-resume-note').style.display === '');
c._lastFailure = { dry_run: true };
c._renderFailureResumeNote({});
assert.strictEqual(get('failure-resume-note').style.display, 'none', '리허설 실패에는 말하지 않는다');

// ── 단추 설명, 창 제목 칸, 되돌린 뒤 안내, AI 작업 목록 ──
const actions = html.slice(html.indexOf('<div class="failure-actions">'), html.indexOf('<div class="failure-actions">') + 3000);
for (const word of ['openFailureReport()', 'openFailureFolder()', 'downloadDiagnostics(this, true)', 'showFailureDetail()', 'editFailedAction()', 'retryAfterFailure()']) {
    const at = actions.indexOf(word);
    assert(at > 0 && actions.slice(at, actions.indexOf('</button>', at)).includes('title='), `${word}에 말풍선이 없다`);
}
assert(html.includes('창 제목에 들어 있는 낱말 (예: 주간보고서, 메모장)') && !html.includes('일부만 입력해도 됨'));
assert(source.includes('파일에도 바로 저장됐습니다(따로 저장하지 않아도 됩니다)'));
assert(html.includes('<b>AI가 만든(또는 AI에 알려 둔) 작업만</b>'));
console.log('r13 fixes ui tests passed');
