// SPDX-FileCopyrightText: 2026 ORNel
// SPDX-License-Identifier: GPL-3.0-only
// 처음 쓰는 사람 시험 14차(2026-11-22)의 화면 쪽: 붙여넣기 줄의 ↵, 파일 읽기 결과 칸의 예시·목록 안내, 키보드 창의 붙여넣기 바로가기,
// 실행 지도의 '1회 실행 · 목록마다' 모순, 창 안에서 칸 안내.
const assert = require('assert');
const fs = require('fs');
const path = require('path');
const vm = require('vm');

const ROOT = path.resolve(__dirname, '..');
const source = fs.readFileSync(path.join(ROOT, 'frontend', 'main.js'), 'utf8');
const html = fs.readFileSync(path.join(ROOT, 'frontend', 'index.html'), 'utf8');
const els = {};
const get = id => (els[id] = els[id] || { id, style: {}, value: '', placeholder: '', hidden: true, textContent: '', innerText: '' });
const document = { getElementById: get, querySelectorAll: () => [], querySelector: () => null };
const context = vm.createContext({ console, setTimeout, clearTimeout, Math, Date, JSON, Number, window: {}, document });
vm.runInContext(`${source.slice(source.indexOf('const HTML_ESCAPE_MAP'), source.indexOf('\nconst api = new ApiClient();'))}\nthis.ApiClient = ApiClient;`, context);
const c = Object.create(context.ApiClient.prototype);

// ↵
const d = c.describeAction({ type: 'paste', text: '${항목}님, 안내문 보내드렸습니다\n' });
assert(d.details.endsWith('↵"'), d.details);
assert(c.describeAction({ type: 'paste', text: '가\n나' }).details === '"가↵나"');

// 파일 읽기 결과 칸
get('fo-op').value = 'read';
c.onFileOpChange();
assert.strictEqual(get('fo-var-name').placeholder, '예: 명단');
assert.strictEqual(get('fo-var-list-hint').hidden, false);
assert(get('fo-var-list-hint').textContent.includes('목록의 항목마다'));
get('fo-op').value = 'exists';
c.onFileOpChange();
assert.strictEqual(get('fo-var-name').placeholder, '예: 파일있음');
assert.strictEqual(get('fo-var-list-hint').hidden, true);
assert(html.includes('id="fo-var-list-hint"') && html.includes('id="fo-var-hint"'), '원래 안내 칸은 그대로 둔다');

// 키보드 창 → 붙여넣기
assert(html.includes('api.closeKeyEntryModal(); api.openPasteModal();') && html.includes('<span class="ui-icon ui-icon-paste" aria-hidden="true"></span> 텍스트 붙여넣기로'));
assert(html.includes('목록에는 <b>↵</b>로 보입니다'));

// 실행 지도: 한 번 + 사이클 속성 목록마다
assert(source.includes("if (loopMode === 'once' && (cycleMode === 'for_each' || cycleMode === 'duration') && parts[0] === '1회 실행') parts.shift();"));
// 창 안에서 칸 안내
assert(source.includes("'창 안에서' 칸을 표시했습니다"));
// 도움말: 줄마다·파일 읽기·끝난 뒤 번호
assert(html.includes('명단의 이름처럼 목록에 있는 항목의 개수만큼') && html.includes('<b><span class="ui-icon ui-icon-file" aria-hidden="true"></span> 파일 내용 읽어서 변수에 저장</b>') && html.includes('마지막 번호(= 전체 개수)'));
console.log('r14 fixes ui tests passed');
