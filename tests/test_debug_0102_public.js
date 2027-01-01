// SPDX-FileCopyrightText: 2026 ORNel
// SPDX-License-Identifier: GPL-3.0-only
// 2027-01-02 디버깅(사이트 글과 공개판 대조)의 화면 쪽: 복사한 명령의 전체 경로, 로그인하면 켜기의 다른 RUNNIVE, 숨긴 기능의 버튼.
const assert = require('assert');
const fs = require('fs');
const path = require('path');
const vm = require('vm');

const ROOT = process.env.DEBUG_ROOT || path.resolve(__dirname, '..');
const source = fs.readFileSync(path.join(ROOT, 'frontend', 'main.js'), 'utf8');
const html = fs.readFileSync(path.join(ROOT, 'frontend', 'index.html'), 'utf8');
const els = {};
const get = id => (els[id] = els[id] || { value: '', textContent: '', hidden: true, checked: false, style: {}, dataset: {} });
let copied = '';
const context = vm.createContext({
    console, Math, Date, JSON, Number, setTimeout, clearTimeout, window: {},
    location: { origin: 'http://127.0.0.1:8000' }, document: { getElementById: get, querySelectorAll: () => [] },
    navigator: { clipboard: { writeText: async t => { copied = t; } } },
});
vm.runInContext(`${source.slice(source.indexOf('const HTML_ESCAPE_MAP'), source.indexOf('\nconst api = new ApiClient();'))}\nthis.ApiClient = ApiClient;`, context);
const EXE = '"C:\\받은 폴더\\Ornel.exe"';
const failed = [];
const check = async (name, fn) => { try { await fn(); } catch (e) { failed.push(`${name}: ${e.message}`); } };

(async () => {
    const c = Object.create(context.ApiClient.prototype);
    let signin = {};
    c.get = async url => (url === 'settings/command-line' ? { command: EXE } : url === 'settings/start-at-signin' ? signin : {});
    c.notify = async () => {};
    await check('명령', async () => {
        await c.copyMacroRunCommand('밤 점검.json');
        assert.strictEqual(copied, `${EXE} --agent run "밤 점검.json" --wait --timeout 0`);
    });
    await check('신호', async () => {
        const c2 = Object.create(context.ApiClient.prototype);      // 경로를 아직 받지 않은 창
        c2.get = c.get;
        get('cond-signal-name').value = '백업완료';
        c2.updateSignalPrompt();
        await new Promise(r => setTimeout(r, 0));
        assert.strictEqual(get('cond-signal-command').value, `${EXE} --agent signal "백업완료"`);
        assert(get('cond-signal-prompt').value.includes(`  ${EXE} --agent signal "백업완료" --status ok`));
    });
    await check('안내', async () => {
        let said = '';
        const c3 = Object.create(context.ApiClient.prototype);
        c3.notify = async text => { said = text; };
        for (const [command, percent, quote] of [['C:\\RUNNIVE\\Ornel.exe', 0, 0], [EXE, 0, 1], ['"C:\\100%\\Ornel.exe"', 1, 1], ['Ornel.exe', 0, 0]]) {
            c3._commandLine = command;
            await c3.copyMacroRunCommand('a.json');
            assert.strictEqual(said.includes('%%'), !!percent, command);
            assert.strictEqual(said.includes('PowerShell'), !!quote, command);
            c3.updateSignalPrompt();
            assert.strictEqual(get('cond-signal-command-note').hidden, !(percent || quote), command);
        }
    });
    await check('로그인', async () => {
        signin = { enabled: true, other: 'D:\\옛 폴더\\Ornel.exe' };
        await c.loadStartAtSignIn();
        assert(!get('start-at-signin-other').hidden && get('start-at-signin-other').textContent.includes('D:\\옛 폴더\\Ornel.exe'));
        signin = { enabled: true };
        await c.loadStartAtSignIn();
        assert(get('start-at-signin-other').hidden);
        assert(html.includes('id="start-at-signin-other"'));
    });
    await check('리허설 자료', () => {
        const button = html.match(/<button[^>]*RehearsalData\.manage\(\)[^>]*>/)[0];
        assert(/ hidden>$/.test(button), '장면 리허설을 숨긴 동안 그 자료 버튼도 숨긴다');
    });
    if (failed.length) { console.error(failed.join('\n')); process.exit(1); }
    console.log('debug 0102 public ui tests passed');
})();
