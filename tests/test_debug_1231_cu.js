// SPDX-FileCopyrightText: 2026 ORNel
// SPDX-License-Identifier: GPL-3.0-only
// AI 기록 검토 화면(2026-12-31 점검): 질문 칸은 AI를 찾기 전에 바로 열리고, 이름을 고친 뒤 [저장] 한 번으로 저장된다.
const fs = require('fs');
const js = fs.readFileSync('frontend/main.js', 'utf8');

function check(value, message) {
    if (!value) throw new Error(message);
}

function method(name) {
    const found = js.match(new RegExp(`\\n    ((?:async )?${name}\\([^\\n]*\\) \\{[\\s\\S]*?\\n    \\})\\r?\\n`));
    check(found, `${name}이 없습니다.`);
    return found[1];
}

const names = ['cuReviewDecide', 'cuReviewKeepForm', 'cuReviewApplyJudge', 'cuReviewSaveChange', 'cuReviewCreate',
    ...['cuReviewFillAsk', 'cuReviewPromote'].filter(n => js.includes(`    ${n}(`) || js.includes(`    async ${n}(`))];
let dom = {};
let pressed = false;
const document = { getElementById: id => dom[id] || null, querySelector: () => (pressed ? {} : null) };
const Screen = new Function('document', `return class { ${names.map(method).join('\n')} };`)(document);
const wait = () => new Promise(r => setTimeout(r, 0));

function screen(step) {
    const s = new Screen();
    s.calls = [];
    s._cuAnalysis = { record_id: 'r' };
    s._cuReview = { data: { steps: [step], default_name: 'A' }, form: null, save: null };
    s.cuRenderAnalysis = () => {
        const f = s._cuReview?.form;
        dom = f ? { 'cu-rv-prompt': { value: f.prompt, focus() {} }, 'cu-rv-ask': { value: f.ask, addEventListener(_n, fn) { this.change = fn; } } } : {};
    };
    s.cuReviewCall = async (path, body) => { s.calls.push(body); return {}; };
    s.cuStopRehearsalPoll = () => {};
    s.cuReviewSelectBody = () => ({ task_id: 't' });
    s.cuOpenTasks = async () => {};
    s.reportRequestFailure = async () => { s.failed = true; };
    return s;
}

(async () => {
    // 12. AI를 찾는 데 몇 초가 걸려도 질문 칸은 바로 열린다.
    let found;
    let asked = 0;
    let s = screen({ id: 'x', role: 'act' });
    s.defaultJudgeAsk = () => { asked += 1; return new Promise(r => { found = r; }); };
    s.cuReviewDecide('x', 'human');
    await wait();
    check(s._cuReview.form?.as === 'human' && asked === 0, '사용자에게 하는 질문인데 AI를 먼저 찾습니다.');
    s.cuReviewDecide('x', 'agent');
    await wait();
    check(s._cuReview.form?.as === 'agent' && asked === 1, 'AI를 찾을 때까지 질문 칸이 열리지 않습니다.');
    dom['cu-rv-prompt'].value = '맞나요?';
    found('claude_cli');
    await wait();
    check(dom['cu-rv-ask'].value === 'claude_cli' && s._cuReview.form.prompt === '맞나요?', '찾은 AI를 질문 대상에 넣지 않았거나 쓰던 질문을 잃었습니다.');
    // 직접 고른 대상은 바꾸지 않는다.
    s = screen({ id: 'x', role: 'act' });
    s.defaultJudgeAsk = () => new Promise(r => { found = r; });
    s.cuReviewDecide('x', 'agent');
    await wait();
    dom['cu-rv-ask'].value = 'local_ai';
    dom['cu-rv-ask'].change();
    found('claude_cli');
    await wait();
    check(dom['cu-rv-ask'].value === 'local_ai', '사용자가 고른 질문 대상을 바꿨습니다.');

    // 13. 이름을 고치고 바로 [저장]
    const saving = (after = {}) => {
        const t = screen({ id: 'x', role: 'act' });
        const made = (name, extra) => ({ name, destination: 'new_file', as: 'cycle', seq: false, preview: { warnings: ['처음 경고'], preview_token: `표 ${name}`, ...extra } });
        t._cuReview.save = made('A', {});
        t.posts = [];
        t.cuReviewOpenSave = async name => { t.opened = (t.opened || 0) + 1; await wait(); t._cuReview.save = made(name, after); };
        t.post = async (_path, body) => { t.posts.push(body); await wait(); return { destination: 'new_file', file: 'B.ams' }; };
        dom = { 'cu-save-name': { value: 'B', id: 'cu-save-name' } };
        return t;
    };
    s = saving();
    await Promise.all([s.cuReviewCreate(), s.cuReviewCreate()]);
    check(s.posts.length === 1 && s.posts[0].name === 'B' && s.posts[0].preview_token === '표 B', `이름을 고친 뒤 한 번에 저장되지 않습니다(${s.posts.length}번).`);
    check(s._cuDone?.file === 'B.ams', '저장했다는 표시가 없습니다.');
    for (const problem of [{ file_exists: true }, { warnings: ['처음 경고', '새 경고'] }]) {
        s = saving(problem);
        await s.cuReviewCreate();
        check(s.posts.length === 0 && s._cuReview?.save?.name === 'B' && !s._cuReview.creating, '새 문제를 보이지 않고 저장했습니다.');
    }
    // [저장]을 누르는 중이면 이름 칸이 화면을 다시 그려 버튼을 없애지 않는다.
    s = saving();
    pressed = true;
    await s.cuReviewSaveChange(dom['cu-save-name']);
    check(!s.opened, '저장 버튼을 누르는 중에 화면을 다시 그립니다.');
    pressed = false;
    await s.cuReviewSaveChange(dom['cu-save-name']);
    check(s.opened === 1, '이름을 바꿔도 저장 내용을 다시 확인하지 않습니다.');

    // 접힌 재시도는 접어 둔 곳이 아니라 단계 목록 위에 개수가 보인다.
    check(/\$\{d\.retried \? `<div class="cu-note"/.test(js), '매크로에 추가하지 않은 재시도 개수가 바로 보이지 않습니다.');
    check(/\$\{d\.stale \? `<div class="cu-note"/.test(js), '적용하지 않은 예전 선택의 개수가 보이지 않습니다.');
    console.log('debug 1231 cu screen tests passed');
})().catch(e => { console.error(e); process.exit(1); });
