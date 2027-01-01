// SPDX-FileCopyrightText: 2026 ORNel
// SPDX-License-Identifier: GPL-3.0-only
// 테스터 경로 점검 H3·H4 - 최대 대기 0인데 '시간이 지나면' 동작을 고르면 저장 전에 묻는다 (frontend/main.js)
const assert = require('assert');
const fs = require('fs');
const path = require('path');
const vm = require('vm');

const ROOT = path.resolve(__dirname, '..');
const source = fs.readFileSync(path.join(ROOT, 'frontend', 'main.js'), 'utf8');
const context = vm.createContext({ console, setTimeout, clearTimeout, Math, Date, JSON, window: {} });
vm.runInContext(`${source.slice(source.indexOf('class ApiClient'), source.indexOf('\nconst api = new ApiClient'))}\nthis.ApiClient = ApiClient;`, context);

(async () => {
    const c = Object.create(context.ApiClient.prototype);
    const asked = [];
    c.confirmDialog = async (message, opts) => { asked.push(opts.okText); return false; };
    assert.strictEqual(await c.confirmEndlessWait(0, 'stop'), false, '0 + 정지는 확인하고, 수정을 선택하면 저장하지 않는다');
    assert.strictEqual(await c.confirmEndlessWait('0', 'sequence'), false);
    assert.strictEqual(asked.length, 2);
    assert.strictEqual(await c.confirmEndlessWait(0, 'skip'), true, '건너뛰기 + 0은 보통의 대기');
    assert.strictEqual(await c.confirmEndlessWait(30, 'stop'), true);
    assert.strictEqual(asked.length, 2, '문제없으면 확인하지 않는다');
    assert.strictEqual(context.ApiClient.NEW_TRIGGER_TIMEOUT_SECONDS, 30);
    console.log('ok');
})().catch(e => { console.error(e); process.exit(1); });
