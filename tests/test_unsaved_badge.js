// SPDX-FileCopyrightText: 2026 ORNel
// SPDX-License-Identifier: GPL-3.0-only
// 💾 매크로 저장 단추의 '● 저장 안 됨'(2026-11-22 12·13차 - 창 안 [저장] 뒤 파일에도 남았는지 몰랐다).
const assert = require('assert');
const fs = require('fs');
const path = require('path');
const vm = require('vm');

const ROOT = path.resolve(__dirname, '..');
const source = fs.readFileSync(path.join(ROOT, 'frontend', 'main.js'), 'utf8');
const html = fs.readFileSync(path.join(ROOT, 'frontend', 'index.html'), 'utf8');
const button = { title: '' };
const badge = { hidden: true, parentElement: button };
const document = { getElementById: id => (id === 'save-dirty-badge' ? badge : null), querySelectorAll: () => [], querySelector: () => null };
const context = vm.createContext({ console, setTimeout, clearTimeout, Math, Date, JSON, Number, window: {}, document });
vm.runInContext(`${source.slice(source.indexOf('const HTML_ESCAPE_MAP'), source.indexOf('\nconst api = new ApiClient();'))}\nthis.ApiClient = ApiClient;`, context);
const c = Object.create(context.ApiClient.prototype);

assert(/<button class="btn btn-secondary w-100 sidebar-save"[^>]*><span class="ui-icon ui-icon-save" aria-hidden="true"><\/span>매크로 저장<span id="save-dirty-badge"[^>]*hidden>● 저장 안 됨<\/span><\/button>/.test(html));
c.renderUnsavedBadge({ is_dirty: true });
assert.strictEqual(badge.hidden, false);
assert(button.title.includes('저장하지 않은 변경'));
c.renderUnsavedBadge({ is_dirty: false });
assert.strictEqual(badge.hidden, true);
c.renderUnsavedBadge({});
assert.strictEqual(badge.hidden, true, '모르면 보이지 않는다');
assert(source.includes('this.renderUnsavedBadge(s);'), '상태가 올 때마다 다시 그린다');
console.log('unsaved badge tests passed');
