// SPDX-FileCopyrightText: 2026 ORNel
// SPDX-License-Identifier: GPL-3.0-only
// 실행 흐름에 새 항목을 '넣을 자리'(2026-11-08 처음 쓰는 사람 시험: 새 기다리기가 늘 맨 끝 - 사이클 뒤에 붙어
// '기다렸다가 사이클'을 만들려면 끌어 옮겨야 했다). 지키는 것: 자리는 실행 흐름 번호(백그라운드 감시는 세지 않음)로
// 고르고 저장 순서의 그 자리에 들어간다, 사이클이 하나뿐이면 새 기다리기는 그 앞이 기본, 사이클 추가는 맨 끝이 기본,
// 백그라운드 감시는 자리가 없다.
const assert = require('assert');
const fs = require('fs');
const path = require('path');
const vm = require('vm');

const ROOT = path.resolve(__dirname, '..');
const source = fs.readFileSync(path.join(ROOT, 'frontend', 'main.js'), 'utf8');
const html = fs.readFileSync(path.join(ROOT, 'frontend', 'index.html'), 'utf8');
const els = {};
const el = id => (els[id] = els[id] || { id, innerHTML: '', value: '', hidden: false });
const context = vm.createContext({ console, setTimeout, clearTimeout, Math, Date, JSON, window: {},
    document: { getElementById: el, querySelector: () => null, querySelectorAll: () => [] } });
vm.runInContext(`${source.slice(source.indexOf('const HTML_ESCAPE_MAP'), source.indexOf('\nconst api = new ApiClient();'))}\nthis.ApiClient = ApiClient;`, context);
const d = Object.create(context.ApiClient.prototype);
const plain = v => JSON.parse(JSON.stringify(v));

const BG = { type: 'trigger', is_background: true, condition_index: 0 };
const A = { type: 'cycle', cycle_index: 0 };
const B = { type: 'cycle', cycle_index: 1 };
const NEW = { type: 'trigger', condition_index: 0 };

// 백그라운드 감시가 앞에 섞여 있어도 '실행 흐름 1번(A) 앞'은 A 바로 앞
let seq = [BG, A, B];
assert.strictEqual(d._insertIntoFlow(seq, NEW, '0'), 1);
assert.deepStrictEqual(plain(seq), plain([BG, NEW, A, B]));
seq = [A, BG, B];
d._insertIntoFlow(seq, NEW, '1');
assert.deepStrictEqual(plain(seq), plain([A, BG, NEW, B]), '실행 흐름 2번(B) 앞이 아니다');
seq = [A, B];
assert.strictEqual(d._insertIntoFlow(seq, NEW, 'end'), 2);
seq = [A];
d._insertIntoFlow(seq, NEW, '7');           // 범위 밖 → 맨 끝
d._insertIntoFlow(seq, NEW, undefined);     // 고르개가 없음 → 맨 끝
assert.strictEqual(seq.length, 3);
assert.deepStrictEqual(plain(seq[0]), plain(A));

// 고르개: 백그라운드 감시는 목록에 없다, 사이클 하나뿐이면 새 기다리기는 그 앞이 기본
d.appState = { cycles: [{ name: '로그인' }, { name: '정리' }], conditions: [{ name: '9시', cond_type: 'time' }], global_sequence: [BG, A] };
d._fillFlowPosition('p', true);
assert.strictEqual(els.p.value, '0');
assert(els.p.innerHTML.includes("맨 앞 — 1번 '로그인' 앞") && els.p.innerHTML.includes('맨 끝'));
assert(!els.p.innerHTML.includes('9시'), '백그라운드 감시를 자리로 보였다');
d._fillFlowPosition('q', false);
assert.strictEqual(els.q.value, 'end', '사이클 추가의 기본은 맨 끝');
d.appState.global_sequence = [A, B];
d._fillFlowPosition('r', true);
assert.strictEqual(els.r.value, 'end', '여럿이면 맨 끝이 기본');
d.appState.global_sequence = [Object.assign({}, NEW), A];
d._fillFlowPosition('t', false);
assert(els.t.innerHTML.includes("⏳ 9시"), '기다리기 항목 이름이 없다');
// 옛 파일(global_sequence 없이 global_cycles만)도 자리에 보인다
d.appState = { cycles: [{ name: '로그인' }], conditions: [], global_sequence: [], global_cycles: [{ cycle_index: 0 }] };
d._fillFlowPosition('u', true);
assert(els.u.innerHTML.includes("'로그인' 앞") && els.u.value === '0');
assert(!/undefined|NaN|\[object/.test(els.p.innerHTML + els.t.innerHTML + els.u.innerHTML));

// 화면과 연결
assert(html.includes('id="gx-cycle-position"') && html.includes('id="trigger-block-position"') && html.includes('id="trigger-block-position-row" hidden'));
assert(source.includes("this._fillFlowPosition('gx-cycle-position', false);"));
assert(source.includes("this._fillFlowPosition('trigger-block-position', true);"));
assert(source.includes("posRow.hidden = !(this._seqTriggerCreate && !isBg);"));
assert(source.includes("const position = fromPicker ? document.getElementById('gx-cycle-position')?.value : 'end';"));
assert(source.includes("else this._insertIntoFlow(seq, item, document.getElementById('trigger-block-position')?.value);"));
assert(source.includes('const seq = create ? [...this.effectiveRunSequence(this.appState)]'), '새 트리거가 옛 파일의 순서를 잃는다');
const help = html.slice(html.indexOf('id="help-global-pane"'));
assert(help.slice(0, help.indexOf('id="help-relay-pane"')).includes('넣을 자리'), '도움말에 넣을 자리가 없다');

console.log('flow position passed');
