// SPDX-FileCopyrightText: 2026 ORNel
// SPDX-License-Identifier: GPL-3.0-only
// 🧮 AI 질문 상한(2026-11-24) 화면 쪽 - ⚙️ 설정 → AI 연결에만(첫 화면에는 없음), 바꾸면 '✓ 저장됨'.
const assert = require('assert');
const fs = require('fs');
const path = require('path');
const vm = require('vm');

const ROOT = path.resolve(__dirname, '..');
const source = fs.readFileSync(path.join(ROOT, 'frontend', 'main.js'), 'utf8');
const html = fs.readFileSync(path.join(ROOT, 'frontend', 'index.html'), 'utf8');

const els = { 'ai-cap-run': { value: '' }, 'ai-cap-day': { value: '' }, 'ai-cap-today': { textContent: '' } };
const document = { getElementById: id => els[id] || null, querySelectorAll: () => [], querySelector: () => null, activeElement: null };
const context = vm.createContext({ console, setTimeout, clearTimeout, Math, Date, JSON, Number, parseInt, encodeURIComponent, window: {}, document });
vm.runInContext(`${source.slice(source.indexOf('const HTML_ESCAPE_MAP'), source.indexOf('\nconst api = new ApiClient();'))}\nthis.ApiClient = ApiClient;`, context);
const c = Object.create(context.ApiClient.prototype);

(async () => {
    c.get = async () => ({ status: 'ok', per_run: 20, per_day: 100, today: { used: 7, limit: 110, base_limit: 100 } });
    await c.loadAiCallLimits();
    assert.strictEqual(String(els['ai-cap-run'].value), '20');
    assert.strictEqual(String(els['ai-cap-day'].value), '100');
    assert(els['ai-cap-today'].textContent.includes('오늘 7번') && els['ai-cap-today'].textContent.includes('110번까지 늘림'));

    els['ai-cap-run'].value = '5'; els['ai-cap-day'].value = '40';
    let toast = '';
    c.showToast = m => { toast = m; };
    c.post = async (url, body) => { c._posted = [url, body]; return { status: 'ok', per_run: 5, per_day: 40, today: { used: 0, limit: 40, base_limit: 40 } }; };
    await c.saveAiCallLimits();
    assert.strictEqual(c._posted[0], 'settings/ai-call-limits');
    assert.strictEqual(JSON.stringify(c._posted[1]), JSON.stringify({ per_run: 5, per_day: 40 }));
    assert(toast.includes('✓ 저장됨') && toast.includes('5번') && toast.includes('40번'));

    // 설정의 AI 연결 칸 안에만 있다(홈·첫 화면에는 없다).
    const agentsPane = html.slice(html.indexOf('<section class="settings-pane" data-pane="agents">'),
        html.indexOf('</section>', html.indexOf('<section class="settings-pane" data-pane="agents">')));
    assert(agentsPane.includes('id="ai-cap-run"') && agentsPane.includes('<span class="ui-icon ui-icon-quota" aria-hidden="true"></span> AI에게 질문하는 횟수 상한'));
    assert.strictEqual((html.match(/id="ai-cap-run"/g) || []).length, 1);
    assert(source.includes("this.loadAiCallLimits?.();"));
    // 도움말: 💳 회사 한도와 다르다는 것.
    assert(html.includes('<b><span class="ui-icon ui-icon-quota" aria-hidden="true"></span> AI 질문 상한</b>(RUNNIVE의 안전장치 — <span class="ui-icon ui-icon-quota" aria-hidden="true"></span> Claude·Codex 쪽 사용 한도와 다릅니다)'));

    console.log('ai call cap ui tests passed');
})().catch(e => { console.error(e); process.exit(1); });
