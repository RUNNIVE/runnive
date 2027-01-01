// SPDX-FileCopyrightText: 2026 ORNel
// SPDX-License-Identifier: GPL-3.0-only
// ⏯ '중단 지점부터 이어서 시작할까요?' 창(2027-01-01): 마친 액션은 다시 하지 않고, 했는지 알 수 없으면 사람이 확인하고 고른다.
const assert = require('assert');
const fs = require('fs');
const path = require('path');
const vm = require('vm');

const ROOT = path.resolve(process.argv[2] || path.join(__dirname, '..'));
const source = fs.readFileSync(path.join(ROOT, 'frontend', 'main.js'), 'utf8');
const html = fs.readFileSync(path.join(ROOT, 'frontend', 'index.html'), 'utf8');
const modal = html.slice(html.indexOf('id="resume-confirm-modal"'), html.indexOf('id="run-options-modal"'));
const ids = new Set([...modal.matchAll(/id="([^"]+)"/g)].map(m => m[1]));
const radios = [...modal.matchAll(/name="resume-at" value="(\w+)"/g)].map(m => ({ value: m[1], checked: false, focus() {} }));
assert.deepStrictEqual(radios.map(r => r.value), ['step', 'after', 'row', 'next']);
const els = {};
const document = {
    getElementById(id) {
        assert(ids.has(id), `창에 없는 자리: ${id}`);
        return (els[id] = els[id] || { style: {}, textContent: '', checked: false });
    },
    querySelectorAll: () => radios,
    querySelector: sel => (sel.includes(':checked') ? radios.find(r => r.checked) || null : radios[0]),
};
const context = vm.createContext({ console, setTimeout, clearTimeout, Math, Date, JSON, Number, window: {}, document });
vm.runInContext(`${source.slice(source.indexOf('const HTML_ESCAPE_MAP'), source.indexOf('\nconst api = new ApiClient();'))}\nthis.ApiClient = ApiClient;`, context);

function open(point) {
    const c = Object.assign(Object.create(context.ApiClient.prototype), {
        appState: { last_stop_point: { label: '사이클', ...point } }, toasts: [], started: [],
        formatRelativeTime: () => '방금', showToast(m) { this.toasts.push(m); }, _postStart(body) { this.started.push(body); },
    });
    c.openResumeConfirmModal();
    const seen = id => els[id].style.display !== 'none';
    return { c, picked: radios.find(r => r.checked)?.value || null, text: id => els[id].textContent,
        shown: seen('resume-at-choices') ? ['step', 'after', 'row', 'next'].filter(k => seen(`resume-at-${k}-row`)) : [],
        warned: seen('resume-check-first') };
}

// 마치고 대기 중에 정지: 다음 액션부터가 기본이고, 무엇을 다시 하지 않는지 이름으로 말한다
let w = open({ step_a_idx: 2, step_name: '창 닫기', step_done_name: '전송', step_exact: true });
assert.deepStrictEqual([w.picked, w.shown, w.warned], ['step', ['step', 'row'], false]);
assert.strictEqual(w.text('resume-at-step-label'), "'창 닫기' 액션부터");
assert.strictEqual(w.text('resume-at-step-hint'), "완료한 '전송' 액션은 다시 실행하지 않습니다.");
w.c.confirmResumeFromStop();
assert.strictEqual(w.c.started[0].resume_at, 'step');

// 실행하는 도중에 정지: 미리 고르지 않는다. 고르지 않으면 시작하지 않는다
w = open({ step_a_idx: 1, step_name: '전송', step_unsure: true, step_after: { name: '창 닫기', runs: 0 }, cycle_row: 1 });
assert.deepStrictEqual([w.picked, w.shown, w.warned], [null, ['step', 'after', 'row', 'next'], true]);
assert(w.text('resume-check-first').includes("'전송' 액션을 실행하는 도중에 정지했습니다"));
assert.strictEqual(w.text('resume-at-after-hint'), "이미 실행됐을 때 선택하세요. '창 닫기' 액션부터 시작합니다.");
w.c.confirmResumeFromStop();
assert.strictEqual(w.c.started.length, 0);
assert.strictEqual(w.c.toasts.length, 1);
radios[1].checked = true;
w.c.confirmResumeFromStop();
assert.strictEqual(w.c.started[0].resume_at, 'after');

// 반복 중 · 마지막 액션 · 건너뛸 곳을 모르는 예전 파일
assert(open({ step_a_idx: 1, step_name: '전송', step_unsure: true, step_after: { name: '전송', runs: 3 } }).text('resume-at-after-hint').includes('4번째 반복부터'));
assert(open({ step_a_idx: 1, step_name: '전송', step_unsure: true, step_after: null, cycle_row: 0 }).text('resume-at-after-hint').includes('다음 행부터'));
assert.deepStrictEqual(open({ step_a_idx: 1, step_name: '전송', step_unsure: true }).shown, ['step', 'row']);

// 앱이 꺼진 실행 · 트리거가 부른 사이클: 고르게 한다
w = open({ interrupted: true, check_first: 'crash' });
assert.deepStrictEqual([w.picked, w.shown, w.warned], [null, ['row', 'next'], true]);
assert.strictEqual(w.text('resume-at-next-label'), '이 사이클 건너뛰기');
w = open({ item_type: 'trigger', check_first: 'trigger' });
assert.strictEqual(w.text('resume-at-row-label'), '이 트리거를 처음부터');
// 회차 사이에서 정지했으면 고를 것이 없다 - 그 회차부터 시작한다
w = open({ cycle_row: 2 });
assert.deepStrictEqual([w.picked, w.shown, w.warned], ['row', [], false]);
console.log('이어서 시작 창 통과');
