// SPDX-FileCopyrightText: 2026 ORNel
// SPDX-License-Identifier: GPL-3.0-only
// 🔄 AI 앱 다시 시작(2026-11-25) 화면 쪽 - 필요할 때만 단추가 보이고, AI 앱이 다시 켜져야 먹는 일을 한 뒤에는
// 지금 다시 시작할지 묻고, 다시 켠 뒤에는 정말 연결됐는지까지 알려 준다.
const assert = require('assert');
const fs = require('fs');
const path = require('path');
const vm = require('vm');

const ROOT = path.resolve(__dirname, '..');
const source = fs.readFileSync(path.join(ROOT, 'frontend', 'main.js'), 'utf8');
const html = fs.readFileSync(path.join(ROOT, 'frontend', 'index.html'), 'utf8');
const document = { getElementById: () => null, querySelectorAll: () => [], querySelector: () => null };
let clock = 1_000_000;
const FakeDate = { now: () => clock };
const context = vm.createContext({ console, setTimeout: (f, ms) => { clock += ms || 0; f(); }, clearTimeout, Math,
    Date: FakeDate, JSON, Number, parseInt, encodeURIComponent, window: {}, document });
vm.runInContext(`${source.slice(source.indexOf('const HTML_ESCAPE_MAP'), source.indexOf('\nconst api = new ApiClient();'))}\nthis.ApiClient = ApiClient;`, context);
const c = Object.create(context.ApiClient.prototype);

const CLAUDE_ON = { label: 'Claude Desktop', running: true };
const CODEX_ON = { label: 'Codex 앱', running: true };

(async () => {
    // 1) 단추는 다시 켜 줄 수 있는 앱이 켜져 있고, 등록됐는데 아직 새 설정을 안 읽었을 때만.
    const need = client => c._agentNeedsRestart(client);
    assert.strictEqual(need({ client_id: 'claude', configured: true, restart_required: true, app_restart: CLAUDE_ON }), true);
    assert.strictEqual(need({ client_id: 'claude', configured: true, stale_bridge: true, app_restart: CLAUDE_ON }), true);
    assert.strictEqual(need({ client_id: 'claude', configured: true, bypassing_mcp: true, app_restart: CLAUDE_ON }), true);
    assert.strictEqual(need({ client_id: 'codex', configured: true, restart_required: true, app_restart: CODEX_ON }), true);
    assert.strictEqual(need({ client_id: 'claude', configured: true, state: 'available', bridge_online: true, app_restart: CLAUDE_ON }), false);
    assert.strictEqual(need({ client_id: 'claude', configured: false, restart_required: true, app_restart: CLAUDE_ON }), false);
    // 앱이 꺼져 있으면 켜기만 하면 된다 - 단추 없음
    assert.strictEqual(need({ client_id: 'claude', configured: true, restart_required: true,
        app_restart: { label: 'Claude Desktop', running: false } }), false);
    assert.strictEqual(need({ client_id: 'claude_code', configured: true, restart_required: true }), false);

    // 2) 상태 글이 그 앱에서 할 일을 말한다.
    const hint = client => c._agentStatus(Object.assign({ configured: true, state: 'ready' }, client)).text;
    assert(hint({ client_id: 'claude', app_restart: CLAUDE_ON }).includes('🔄 Claude Desktop 다시 시작'));
    assert(hint({ client_id: 'claude', app_restart: { label: 'Claude Desktop', running: false } }).includes('켜면 연결됩니다'));
    assert(hint({ client_id: 'claude_code' }).includes('새로 시작'));
    assert(hint({ client_id: 'codex', app_restart: { label: 'Codex 앱', running: false } }).includes('codex를 다시 실행'));

    // 3) 단추를 누르면 먼저 묻고(멈추는 작업을 알림), 아니오면 아무것도 안 한다.
    let asked = '', posted = [], notes = [];
    c._agentConnectionData = [{ client_id: 'claude', configured: true, restart_required: true, app_restart: CLAUDE_ON }];
    c.confirmDialog = async (msg) => { asked = msg; return false; };
    c.post = async (url) => { posted.push(url); return { status: 'ok', message: '다시 켰습니다' }; };
    c.notify = async (msg) => { notes.push(msg); }; c.showToast = () => {}; c.renderAgentConnections = () => {};
    c.loadAgentConnections = async () => {};
    await c.restartAiApp('claude');
    assert(asked.includes('트레이') && asked.includes('터미널'), '무엇이 정지하고 무엇은 변경하지 않는지 먼저 알려야 합니다.');
    assert.strictEqual(posted.length, 0);

    // 4) 다시 켠 뒤 새 신호가 오면 "연결됐습니다", 옛 신호뿐이면 그렇다고 말하지 않는다.
    c.confirmDialog = async () => true;
    let polls = 0;
    c.loadAgentConnections = async () => {
        polls += 1;
        // 두 번째 확인 때 새로 켜진 앱의 첫 신호(1초 전)가 온다
        c._agentConnectionData = [polls < 2
            ? { client_id: 'claude', configured: true, restart_required: true, app_restart: CLAUDE_ON }
            : { client_id: 'claude', configured: true, state: 'available', bridge_online: true, last_seen_seconds: 1, app_restart: CLAUDE_ON }];
    };
    await c.restartAiApp('claude');
    assert.deepStrictEqual(posted, ['settings/agent-connections/claude/restart-app']);
    assert(notes.at(-1).includes('✅') && notes.at(-1).includes('연결됐습니다'), notes.at(-1));
    assert.strictEqual(c._agentRestarting, null, '끝나면 버튼을 다시 보일 수 있어야 합니다.');

    c.loadAgentConnections = async () => {            // 다시 켜기 전의 옛 신호(10분 전)만 있다
        c._agentConnectionData = [{ client_id: 'claude', configured: true, state: 'available', bridge_online: true,
            last_seen_seconds: 600, app_restart: CLAUDE_ON }];
    };
    await c.restartAiApp('claude', { asked: true });
    assert(!notes.at(-1).includes('✅') && notes.at(-1).includes('연결 확인'), notes.at(-1));

    // 5) 연결 뒤: 켜진 앱은 지금 다시 시작할지 묻고, 꺼진 앱·Claude Code는 할 일을 알려 준다.
    const titles = []; posted = [];
    c.loadAgentConnections = async () => {};
    c._agentConnectionData = [{ client_id: 'codex', configured: true, restart_required: true, app_restart: CODEX_ON },
        { client_id: 'claude_code', configured: true, restart_required: true },
        { client_id: 'claude', configured: true, restart_required: true, app_restart: { label: 'Claude Desktop', running: false } }];
    c.confirmDialog = async (msg, opt) => { titles.push(opt.okText); return true; };
    c.post = async (url) => { posted.push(url); return { status: 'ok', message: '연결했습니다' }; };
    await c.connectAgent('codex');
    assert.deepStrictEqual(titles, ['연결', '🔄 지금 다시 시작']);
    assert.deepStrictEqual(posted, ['settings/agent-connections/codex/connect', 'settings/agent-connections/codex/restart-app']);
    posted = [];
    await c.connectAgent('claude_code');
    assert.deepStrictEqual(posted, ['settings/agent-connections/claude_code/connect']);
    assert(notes.at(-1).includes('새 대화를 시작하세요'), notes.at(-1));
    await c.connectAgent('claude');
    assert(notes.at(-1).includes('Claude Desktop을 켜면'), notes.at(-1));

    // 6) 연결 키 재발급 뒤에도 묻는다(예전엔 "다시 시작해 주세요"만 말했다).
    titles.length = 0; posted = [];
    c._agentConnectionData = [{ client_id: 'claude', configured: true, restart_required: true, app_restart: CLAUDE_ON }];
    await c.rotateAgentToken('claude');
    assert.deepStrictEqual(titles, ['재발급', '🔄 지금 다시 시작']);
    assert(posted.includes('settings/agent-connections/claude/restart-app'));

    // 7) 연결 해제 뒤: 켜진 앱에는 도구가 남아 보인다고 알리고 원하면 다시 켠다 - 연결 확인은 기다리지 않는다.
    titles.length = 0; posted = [];
    c.remove = async () => ({ status: 'ok' });
    c.post = async (url) => { posted.push(url); return { status: 'ok', message: '다시 켰습니다' }; };
    await c.disconnectAgent('claude');
    assert.deepStrictEqual(titles, ['연결 해제', '🔄 지금 다시 시작']);
    assert.strictEqual(notes.at(-1), '다시 켰습니다');

    // 8) 도구 범위를 바꾸면 연결돼 켜져 있는 앱을 한 번에 다시 켤지 묻는다.
    titles.length = 0; posted = [];
    c.loadAgentConnections = async () => {
        c._agentConnectionData = [
            { client_id: 'claude', configured: true, state: 'available', bridge_online: true, last_seen_seconds: 1, app_restart: CLAUDE_ON },
            { client_id: 'codex', configured: false, app_restart: CODEX_ON }];
    };
    c.post = async (url) => { posted.push(url); return { status: 'ok', message: '다시 켰습니다', profile: 'full' }; };
    let confirmText = '';
    c.confirmDialog = async (msg, opt) => { confirmText = msg; titles.push(opt.okText); return true; };
    await c.setAgentToolProfile('full');
    assert(confirmText.includes('Claude Desktop') && !confirmText.includes('Codex'), '연결 안 된 앱은 다시 켜지 않는다');
    assert.deepStrictEqual(posted, ['settings/agent-tool-profile', 'settings/agent-connections/claude/restart-app']);

    // 9) 도움말에 창 닫기로는 안 꺼진다는 것과 단추, Codex, Claude Code 안내가 있다.
    assert(html.includes('Claude Desktop과 Codex 앱은 창의 X를 눌러도 종료되지 않고') && html.includes('<span class="ui-icon ui-icon-refresh" aria-hidden="true"></span> Claude Desktop 다시 시작'));
    assert(html.includes('Codex 앱') && html.includes('연결 키 재발급') && html.includes('<code>/exit</code>'));
    console.log('ai app restart ui ok');
})().catch(err => { console.error(err); process.exit(1); });
