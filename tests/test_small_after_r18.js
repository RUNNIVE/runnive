// SPDX-FileCopyrightText: 2026 ORNel
// SPDX-License-Identifier: GPL-3.0-only
// 18차 뒤 작은 묶음(2026-11-23): 다시 리허설하면 지난 결과를 접어 두기(18차 a), 데이터 폴더 경로 표시·복사(15차 남김).
const assert = require('assert');
const fs = require('fs');
const path = require('path');
const vm = require('vm');

const ROOT = path.resolve(__dirname, '..');
const source = fs.readFileSync(path.join(ROOT, 'frontend', 'main.js'), 'utf8');
const html = fs.readFileSync(path.join(ROOT, 'frontend', 'index.html'), 'utf8');

// 아주 작은 DOM 흉내: 자식 목록, className, textContent, :scope > .x 찾기.
function node(tag, cls = '') {
    return {
        tag, className: cls, children: [], textContent: '', parent: null,
        appendChild(c) { if (c.parent) c.parent.children = c.parent.children.filter(x => x !== c); c.parent = this; this.children.push(c); return c; },
        remove() { if (this.parent) this.parent.children = this.parent.children.filter(x => x !== this); this.parent = null; },
        querySelectorAll(q) { const want = q.replace(':scope > .', ''); return this.children.filter(c => c.className.split(' ').includes(want)); },
        querySelector(q) { return this.querySelectorAll(q)[0] || null; },
    };
}
const list = node('div', 'dryrun-log-list');
const els = { 'dryrun-log-list': list, 'about-data-dir': { textContent: '%LOCALAPPDATA%\\Ornel' } };
const document = { getElementById: id => els[id] || null, createElement: tag => node(tag), querySelectorAll: () => [], querySelector: () => null };
const context = vm.createContext({ console, setTimeout, clearTimeout, Math, Date, JSON, Number, String, encodeURIComponent, window: {}, document, navigator: { clipboard: { writeText: async t => { context._copied = t; } } } });
vm.runInContext(`${source.slice(source.indexOf('const HTML_ESCAPE_MAP'), source.indexOf('\nconst api = new ApiClient();'))}\nthis.ApiClient = ApiClient;`, context);
const c = Object.create(context.ApiClient.prototype);

(async () => {
    // 첫 리허설 3줄 → 다시 리허설: 3줄은 '지난 리허설 결과'로 접히고, 새 줄은 그 아래에 쌓인다. 바로 앞 한 번만 남긴다.
    for (let i = 0; i < 3; i++) list.appendChild(node('div', 'dryrun-log-entry'));
    c._archiveDryRunLog();
    assert.strictEqual(list.querySelectorAll(':scope > .dryrun-log-entry').length, 0);
    const prev = list.querySelectorAll(':scope > .dryrun-prev');
    assert.strictEqual(prev.length, 1);
    assert(prev[0].children[0].textContent.includes('지난 리허설 결과') && prev[0].children[0].textContent.includes('3줄'));
    list.appendChild(node('div', 'dryrun-log-entry'));
    c._archiveDryRunLog();
    assert.strictEqual(list.querySelectorAll(':scope > .dryrun-prev').length, 1, '지난 결과가 쌓였다(바로 앞 한 번만)');
    assert(list.querySelectorAll(':scope > .dryrun-prev')[0].children[0].textContent.includes('1줄'));
    // 새 줄이 없으면(옵션 창 뒤 다시 부를 때) 아무것도 하지 않는다
    c._archiveDryRunLog();
    assert.strictEqual(list.querySelectorAll(':scope > .dryrun-prev').length, 1);
    assert(source.includes('if (dryRun) this._archiveDryRunLog();'));
    assert(source.includes("const first = !!list && !list.querySelector(':scope > .dryrun-log-entry');"));

    // 데이터 폴더: 실제 경로를 칸에 적고, 복사한다.
    c.get = async url => (url === 'app/data-folder' ? { status: 'ok', path: 'C:\\Users\\me\\AppData\\Local\\Ornel' } : null);
    let toast = '';
    c.showToast = m => { toast = m; };
    await c.loadDataFolderPath();
    assert.strictEqual(els['about-data-dir'].textContent, 'C:\\Users\\me\\AppData\\Local\\Ornel');
    await c.copyDataFolderPath();
    assert.strictEqual(context._copied, 'C:\\Users\\me\\AppData\\Local\\Ornel');
    assert(toast.includes('복사했습니다'));
    assert(html.includes('onclick="api.openDataFolder()"') && html.includes('onclick="api.copyDataFolderPath()"'));
    assert(source.includes("if (name === 'about') this.loadDataFolderPath?.();"));

    console.log('small after r18 tests passed');
})().catch(e => { console.error(e); process.exit(1); });
