// SPDX-FileCopyrightText: 2026 ORNel
// SPDX-License-Identifier: GPL-3.0-only
// 테스터 경로 점검 M2 - 🔪 나누기 미리 보기가 엔진과 같은 조각을 고른다 (frontend/main.js updateSplitPreview)
// 예시 표는 tests/fixtures/split_preview_cases.json - 엔진 쪽 시험(test_tester_path_m2.py)도 같은 표를 쓴다.
const assert = require('assert');
const fs = require('fs');
const path = require('path');
const vm = require('vm');

const ROOT = path.resolve(__dirname, '..');
const source = fs.readFileSync(path.join(ROOT, 'frontend', 'main.js'), 'utf8');
const cases = JSON.parse(fs.readFileSync(path.join(ROOT, 'tests', 'fixtures', 'split_preview_cases.json'), 'utf8'));
const context = vm.createContext({ console, setTimeout, clearTimeout, Math, Date, JSON, window: {} });
vm.runInContext(`${source.slice(source.indexOf('class ApiClient'), source.indexOf('\nconst api = new ApiClient'))}\nthis.ApiClient = ApiClient;`, context);

for (const c of cases) {
    const els = {
        'te-split-preview': { textContent: '' }, 'te-split-sample': { value: c.sample },
        'te-separator': { value: c.separator }, 'te-index': { value: c.index },
    };
    context.document = { getElementById: id => els[id] || null };
    const api = Object.create(context.ApiClient.prototype);
    api.updateSplitPreview();
    const text = els['te-split-preview'].textContent;
    const picked = text.split('→ 선택한 조각: ')[1];
    if (c.picked === null) assert.ok(picked.startsWith('없음'), `${JSON.stringify(c)} -> ${text}`);
    else assert.strictEqual(picked, `'${c.picked}'`, `${JSON.stringify(c)} -> ${text}`);
    assert.ok(text.startsWith('조각: 0: '), text);
}

// 예시 글이 없으면 아무것도 보이지 않는다
const els = { 'te-split-preview': { textContent: '이전' }, 'te-split-sample': { value: '' } };
context.document = { getElementById: id => els[id] || null };
Object.create(context.ApiClient.prototype).updateSplitPreview();
assert.strictEqual(els['te-split-preview'].textContent, '');
console.log('ok');
