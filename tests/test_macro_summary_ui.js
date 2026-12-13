// SPDX-FileCopyrightText: 2026 ORNel
// SPDX-License-Identifier: GPL-3.0-only
// 📄 전체 보기의 한 줄 요약과, 요약으로도 찾는 검색(2026-11-22 13차 b). 서버 쪽은 tests/test_macro_summary.py.
const assert = require('assert');
const fs = require('fs');
const path = require('path');
const vm = require('vm');

const ROOT = path.resolve(__dirname, '..');
const source = fs.readFileSync(path.join(ROOT, 'frontend', 'main.js'), 'utf8');

class El {
    constructor(tag) { this.tag = tag; this.children = []; this.style = {}; this._html = ''; this.textContent = ''; this.value = ''; this.className = ''; }
    get innerHTML() { return this._html; }
    set innerHTML(v) { this._html = v; if (v === '') this.children = []; }
    appendChild(c) { this.children.push(c); return c; }
    focus() {}
}
const els = { 'recent-files-modal-list': new El('div'), 'recent-files-search': new El('input'), 'recent-files-result-count': new El('span') };
const document = { getElementById: id => els[id] || null, createElement: tag => new El(tag), querySelectorAll: () => [], querySelector: () => null };
const context = vm.createContext({ console, setTimeout, clearTimeout, Math, Date, JSON, Number, window: {}, document });
vm.runInContext(`${source.slice(source.indexOf('const HTML_ESCAPE_MAP'), source.indexOf('\nconst api = new ApiClient();'))}\nthis.ApiClient = ApiClient;`, context);
const c = Object.create(context.ApiClient.prototype);
c._recentFiles = ['출근기록.json', '퇴근알림.json'];
c._recentFileCount = 2;
c._macroHotkeys = {};
c._recentSummaries = { '출근기록.json': '평일 07:50 · 메모장 열기 → 출근 적기', '퇴근알림.json': '매일 18:00 · 알림' };
c._renderRecentFilesModal();
const rows = els['recent-files-modal-list'].children.filter(ch => ch.className === 'recent-browser-item');
assert.strictEqual(rows.length, 2);
assert(rows[0].children[0].innerHTML.includes('recent-browser-summary') && rows[0].children[0].innerHTML.includes('메모장 열기'));
assert(rows[0].children[0].title.includes('평일 07:50'));
// 요약으로 찾는다
els['recent-files-search'].value = '메모장';
c._renderRecentFilesModal();
const found = els['recent-files-modal-list'].children.filter(ch => ch.className === 'recent-browser-item');
assert.strictEqual(found.length, 1);
assert(found[0].children[0].innerHTML.includes('출근기록'));
console.log('macro summary ui tests passed');
