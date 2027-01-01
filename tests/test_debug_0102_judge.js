// SPDX-FileCopyrightText: 2026 ORNel
// SPDX-License-Identifier: GPL-3.0-only
// 승인·질문 창은 같은 자리에서 다음 질문으로 바뀐다. 버튼을 두 번 누르거나 Enter를 누르고 있으면 읽지도 못한 다음 질문까지
// 답해졌다(실제 화면 8번 중 7번, 2027-01-02). 새로 그린 뒤 0.5초·두 번째 누름·누르고 있는 키·보내는 중에는 답이 되지 않는다.
const assert = require('assert');
const fs = require('fs');
const path = require('path');
const vm = require('vm');

const ROOT = path.resolve(__dirname, '..');
const source = fs.readFileSync(path.join(ROOT, 'frontend', 'main.js'), 'utf8');
const html = fs.readFileSync(path.join(ROOT, 'frontend', 'index.html'), 'utf8');

// 1. 자리 전수: 스스로 뜨는 승인·질문 창은 모두 이 장치를 지난다. 새 창을 만들면 여기에 적는다.
const MODALS = {
    'agent-record-approval-modal': ['pollAgentRecordingApproval', 'answerAgentRecording'],
    'agent-run-approval-modal': ['pollAgentRunApproval', 'answerAgentRunApproval'],
    'agent-write-approval-modal': ['pollAgentWriteApproval', 'answerAgentWriteApproval'],
    'agent-hybrid-decision-modal': ['pollHybridDecision', 'answerHybridDecision'],
    'judgment-modal': ['pollJudgment', 'answerJudgment'],      // 판단·실패 처리·되돌릴 수 없는 액션·AI에게 보낼 글이 함께 쓴다
    'repair-modal': ['pollRepairProposal', 'answerRepair'],
};
const method = name => {
    const at = source.search(new RegExp(`\\n    (async )?${name}\\(`));
    assert(at >= 0, name);
    return source.slice(at, source.indexOf('\n    }\n', at));
};
for (const [id, [poll, answer]] of Object.entries(MODALS)) {
    assert(method(poll).includes('_armAnswerGuard(modal)'), `${poll}: 새로 그릴 때 막지 않는다`);
    assert(method(answer).includes(`this._answerOnce('${id}'`), `${answer}: 보내는 동안 막지 않는다`);
}
assert(method('pollCaptureRequest').includes('guard: true'));
assert(method('handleDryRunEvent').includes("_armAnswerGuard(document.getElementById('dryrun-question-modal'))"));
const answerers = [...new Set([...html.matchAll(/onclick="api\.(answer\w+)\(/g)].map(m => m[1]))].sort();
assert.deepStrictEqual(answerers, ['answerAgentRecording', 'answerAgentRunApproval', 'answerAgentWriteApproval',
    'answerDryRunQuestion', 'answerJudgment', 'answerRepair'], '답하는 버튼이 새로 생겼다 - 위 표에 적고 막을 것');

// 2. 장치의 동작
let now = 1000;
const handlers = {};
const content = { focused: 0, focus() { this.focused++; } };
const modal = { style: {}, contains: () => true, querySelector: () => content, classList: { add() {}, remove() {} } };
const start = source.indexOf('const ANSWER_GUARD_MS');
const end = source.indexOf('function _topOpenModal()');
assert(start > 0 && start < end);
const context = vm.createContext({
    performance: { now: () => now }, setTimeout: () => 0, clearTimeout() {}, document: { activeElement: {} },
    window: { addEventListener: (type, f) => { handlers[type] = f; } },
    _modalIsOpen: () => true, _typesText: el => !!el.text,
});
vm.runInContext(source.slice(start, end) + '\nthis.arm = _armAnswerGuard;', context);
const button = { closest: () => modal };
const input = { text: true, closest: s => (s === 'button' ? null : modal) };
const fire = (type, target, more = {}) => {
    let stopped = false;
    handlers[type]({ type, target, detail: 1, ...more, preventDefault() {}, stopImmediatePropagation() { stopped = true; } });
    return stopped;
};
assert(!fire('click', button, { detail: 2 }), '이 장치를 쓰지 않는 창은 그대로다');
context.arm(modal);
assert.strictEqual(content.focused, 1, '초점이 창 밖으로 사라지지 않는다');
assert(fire('click', button), '새 질문을 그린 직후의 클릭');
assert(fire('keydown', button, { key: 'Enter' }) && fire('keydown', button, { key: ' ' }), '직후의 Enter·스페이스');
assert(!fire('keydown', input, { key: ' ' }) && !fire('keydown', input, { key: 'a' }), '글자 입력은 막지 않는다');
assert(!fire('click', input), '칸을 누르는 것은 막지 않는다');
assert(!fire('keydown', button, { key: 'Tab' }) && !fire('keydown', button, { key: 'Escape' }));
now += 501;
assert(!fire('click', button) && !fire('keydown', button, { key: 'Enter' }), '0.5초 뒤에는 답이 된다');
assert(fire('click', button, { detail: 2 }), '두 번 누르기의 두 번째');
assert(fire('keydown', button, { key: 'Enter', repeat: true }), '누르고 있는 Enter');

// 3. 보내는 동안에는 한 번만 간다
(async () => {
    const api = vm.createContext({ console, setTimeout, clearTimeout, Math, Date, JSON, Number, Promise, window: {},
        document: { getElementById: () => modal, querySelectorAll: () => [], querySelector: () => null } });
    vm.runInContext(`${source.slice(source.indexOf('const HTML_ESCAPE_MAP'), source.indexOf('\nconst api = new ApiClient();'))}\nthis.ApiClient = ApiClient;`, api);
    const c = Object.create(api.ApiClient.prototype);
    const posts = [];
    let release;
    c.post = (url, body) => { posts.push([url, body]); return new Promise(r => { release = r; }); };
    c._pendingJudgment = { request_id: 'q1' };
    const first = c.answerJudgment(true, false);
    c._pendingJudgment = { request_id: 'q2' };      // 폴링이 다음 질문으로 바꿨다
    await c.answerJudgment(true, false);
    assert.strictEqual(posts.length, 1, '첫 답을 보내는 중에 둘째 질문까지 답했다');
    assert(fire('click', button), '보내는 중에는 버튼도 막힌다');
    release({ status: 'ok' });
    await first;
    assert(!fire('click', button));
    console.log('debug 0102 judge ui tests passed');
})().catch(e => { console.error(e); process.exit(1); });
