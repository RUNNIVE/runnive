// SPDX-FileCopyrightText: 2026 ORNel
// SPDX-License-Identifier: GPL-3.0-only
// 같은 작업의 꾸러미를 다시 받을 때 묻는 말이 판 번호와 맞는가(2026-11-07 사용자 입장 디버깅).
//
// 예전엔 늘 "같은 작업의 새 판 - 새 판으로 바꿀까요?"라고 물었다. 메일에 남은 **예전 꾸러미**를 열어도,
// 이미 받은 것과 같은 판을 다시 열어도 그랬고, 누르면 더 새 매크로가 옛것으로 바뀌었다.
const assert = require('assert');
const fs = require('fs');
const path = require('path');
const vm = require('vm');

const ROOT = path.resolve(__dirname, '..');
const source = fs.readFileSync(path.join(ROOT, 'frontend', 'main.js'), 'utf8');
const classStart = source.indexOf('class ApiClient');
const classEnd = source.indexOf('\nconst api = new ApiClient();');
assert(classStart >= 0 && classEnd > classStart, 'ApiClient 클래스를 찾지 못했습니다');
const context = vm.createContext({ console: { log() {}, error() {} }, setTimeout, clearTimeout, URL, Math, Date,
    document: { getElementById: () => null, querySelector: () => null } });
vm.runInContext(`${source.slice(classStart, classEnd)}\nthis.ApiClient = ApiClient;`, context);
const client = Object.create(context.ApiClient.prototype);

const older = client._bundleSameQuestion({ filename: '정산.ams', have: 3, new: 2 });
assert(/이전 버전입니다\(패키지: 버전 2, 저장된 매크로: 버전 3\)/.test(older.message), older.message);
assert(!/새 버전으로 변경할까요/.test(older.message), '예전 버전을 새 버전이라고 부릅니다');
assert.strictEqual(older.okText, '이전 버전으로 복원');

const same = client._bundleSameQuestion({ filename: '정산.ams', have: 2, new: 2 });
assert(/같은 버전입니다\(버전 2\)/.test(same.message), same.message);
assert(!/새 버전으로 변경할까요/.test(same.message), '같은 버전을 새 버전이라고 부릅니다');

const newer = client._bundleSameQuestion({ filename: '정산.ams', have: 1, new: 2 });
assert(/버전 2입니다\(저장된 매크로: 버전 1\)/.test(newer.message) && /새 버전으로 변경할까요/.test(newer.message), newer.message);
assert.strictEqual(newer.okText, '새 버전으로 변경');

// 판 번호가 없는 옛 꾸러미는 예전처럼 "새 판"으로 묻는다(비교할 수 없다).
const unknown = client._bundleSameQuestion({ filename: '정산.ams', have: 0, new: 0 });
assert(/새 버전입니다/.test(unknown.message), unknown.message);

// 대화 상자가 이 말을 쓴다(예전 고정 문구가 남아 있지 않다).
const opener = source.slice(source.indexOf('this._bundleSame = res.same_bundle'), source.indexOf("document.getElementById('bundle-import-error').textContent = '';"));
assert(opener.includes('this._bundleSameQuestion(same)'), '가져오기 창이 버전 비교 문구를 사용하지 않습니다');
console.log('ok');
