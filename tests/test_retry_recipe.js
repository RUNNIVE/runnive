// SPDX-FileCopyrightText: 2026 ORNel
// SPDX-License-Identifier: GPL-3.0-only
// 🔁 안 되면 최대 N번 다시 해 보기 - 만드는 순서(도움말)와 갈림길 창의 바로가기(2026-11-22 처음 쓰는 사람 시험 14차 b).
const assert = require('assert');
const fs = require('fs');
const path = require('path');
const vm = require('vm');

const ROOT = path.resolve(__dirname, '..');
const source = fs.readFileSync(path.join(ROOT, 'frontend', 'main.js'), 'utf8');
const html = fs.readFileSync(path.join(ROOT, 'frontend', 'index.html'), 'utf8');

const pane = html.slice(html.indexOf('id="help-cycle-pane"'), html.indexOf('id="help-condition-pane"'));
assert(pane.includes('id="help-retry-recipe"') && pane.includes('여러 줄 묶어 되풀이') && pane.includes('이 사이클 뒤에 새 사이클'), '사이클 도움말에 순서');
assert(html.includes(`api.openHelpTopic('help-cycle', 'help-retry-recipe')`), '갈림길 창에서 바로');

const card = { open: false, scrolled: false, scrollIntoView() { this.scrolled = true; } };
const heading = { closest: sel => (sel === 'details.help-topic' ? card : null) };
const nav = { clicked: 0, click() { this.clicked++; } };
const overlay = { style: {} };
const document = { getElementById: id => ({ 'help-retry-recipe': heading, 'help-tab': overlay }[id] || null),
    querySelector: sel => (sel === '.help-nav-item[data-subtab="help-cycle"]' ? nav : null), querySelectorAll: () => [] };
const context = vm.createContext({ console, setTimeout, clearTimeout, Math, Date, JSON, Number, window: {}, document });
vm.runInContext(`${source.slice(source.indexOf('const HTML_ESCAPE_MAP'), source.indexOf('\nconst api = new ApiClient();'))}\nthis.ApiClient = ApiClient;`, context);
const c = Object.create(context.ApiClient.prototype);
c.openHelpTopic('help-cycle', 'help-retry-recipe');
assert.strictEqual(nav.clicked, 1);
assert.strictEqual(overlay.style.display, 'flex');
assert(card.open && card.scrolled, '그 주제를 펼쳐 보여 준다');
console.log('retry recipe tests passed');
