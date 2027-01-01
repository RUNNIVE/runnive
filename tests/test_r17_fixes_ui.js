// SPDX-FileCopyrightText: 2026 ORNel
// SPDX-License-Identifier: GPL-3.0-only
// 처음 쓰는 사람 시험 17차(2026-11-23): AI 연결 처음 설정(a)과 실패하면 휴대폰 알림(b).
const assert = require('assert');
const fs = require('fs');
const path = require('path');
const vm = require('vm');

const ROOT = path.resolve(__dirname, '..');
const source = fs.readFileSync(path.join(ROOT, 'frontend', 'main.js'), 'utf8');
const html = fs.readFileSync(path.join(ROOT, 'frontend', 'index.html'), 'utf8');

const els = {
    'agent-connection-list': { innerHTML: '' },
    'notify-telegram-token': { value: '123:abc' },
    'notify-telegram-chat': { value: '' },
};
const document = { getElementById: id => els[id] || null, querySelectorAll: () => [], querySelector: () => null };
const context = vm.createContext({ console, setTimeout, clearTimeout, Math, Date, JSON, Number, encodeURIComponent, window: {}, document });
vm.runInContext(`${source.slice(source.indexOf('const HTML_ESCAPE_MAP'), source.indexOf('\nconst api = new ApiClient();'))}\nthis.ApiClient = ApiClient;`, context);
const c = Object.create(context.ApiClient.prototype);

(async () => {
    // a1: 연결 전 줄에 '연결하면 체크된 권한으로 시작' 안내, 체크마다 설명, 연결한 줄에는 안내 없음.
    c._agentConnectionData = [
        { client_id: 'claude', label: 'Claude Desktop', configured: false, permissions: ['read', 'author', 'run', 'record', 'usage', 'recovery'] },
        { client_id: 'codex', label: 'Codex', configured: true, state: 'ready', permissions: ['read'] },
    ];
    c.renderAgentConnections();
    const first = els['agent-connection-list'].innerHTML;
    assert(first.includes('연결하면 체크된 권한으로 시작합니다'));
    assert.strictEqual((first.match(/agent-permission-note/g) || []).length, 1, '연결한 줄에도 안내가 붙었다');
    assert(first.includes('title="저장된 매크로를 찾고 내용을 읽습니다."'));
    assert(/data-agent-permission="read"\s+checked/.test(first));
    // 5초마다 다시 읽어도 같으면 그리지 않는다(누르려던 체크가 바뀌지 않게).
    els['agent-connection-list'].innerHTML = 'SENTINEL';
    c.renderAgentConnections();
    assert.strictEqual(els['agent-connection-list'].innerHTML, 'SENTINEL', '변경된 게 없는데 다시 그렸다');
    c._agentConnectionData[1].permissions = ['read', 'run'];
    c.renderAgentConnections();
    assert.notStrictEqual(els['agent-connection-list'].innerHTML, 'SENTINEL');
    // 권한 저장 실패면 같은 내용이라도 다시 그려 체크를 되돌린다.
    assert(source.includes('if (root) root._agentHtml = null;'));
    assert(source.includes('✓ 저장됨 — ${label}: 권한 ${permissions.length}개'));

    // a4: 진단 결과를 문장으로.
    c.get = async () => ({ clients: [{ configured: false, connected: false }] });
    els['agent-diagnostic-result'] = { textContent: '' };
    c.loadAgentConnections = async () => {};
    await c.diagnoseAgentConnections();
    assert(els['agent-diagnostic-result'].textContent.includes('[연결]을 누르세요'));
    // a5: 전부 끊기 확인 창에 남는 것.
    assert(source.includes('이미 승인한 매크로 목록은 유지됩니다'));
    assert(html.includes('Claude Desktop처럼 대화만 하는 앱도 파일·명령 도구를 따로 켰다면 같습니다'));
    assert(html.includes('완전히 종료했다가 다시 시작한 뒤 <b>연결 확인</b>'));

    // b: chat id 찾기 - 1:1 대화를 골라 칸에 넣는다.
    let toast = '';
    c.showToast = m => { toast = m; };
    c.post = async (url, body) => { c._posted = [url, body]; return { status: 'ok', chats: [{ id: '-100', name: '팀방', private: false }, { id: '42', name: '민수', private: true }] }; };
    await c.findTelegramChatId();
    assert.strictEqual(c._posted[0], 'notify/telegram-chat-id');
    assert.strictEqual(c._posted[1].bot_token, '123:abc');
    assert.strictEqual(els['notify-telegram-chat'].value, '42');
    assert(toast.includes('민수') && toast.includes('💾 저장'));
    assert(html.includes('onclick="api.findTelegramChatId()"'));

    // b: 저장 안 한 원격 알림을 닫을 때 묻는다(Esc·✕ 둘 다 같은 함수).
    assert(source.includes("if (modal.id === 'settings-modal' && !(await api._settingsCloseOk())) return false;"));
    assert(source.includes("if (!(await this._settingsCloseOk())) return false;"));
    // 설정을 닫고 다른 일을 하는 곳은 닫혔을 때만 한다('계속 고치기'면 그대로).
    assert(source.includes('if (!(await this.closeSettings())) return;'));
    assert(html.includes("api.closeSettings().then(ok => { if (ok) api.openHelpTopic('help-tips', 'help-topic-hotkeys'); })"));
    c._notifyBaseline = 'A';
    c._notifyFormSignature = () => 'A';
    assert.strictEqual(await c._settingsCloseOk(), true);
    c._notifyFormSignature = () => 'B';
    c._openCommonModal = async () => false;   // 계속 고치기
    assert.strictEqual(await c._settingsCloseOk(), false);
    let reloaded = false;
    c.loadNotifyConfig = async () => { reloaded = true; };
    c._openCommonModal = async () => 'discard';
    assert.strictEqual(await c._settingsCloseOk(), true);
    assert(reloaded, '버리고 닫았는데 칸을 되돌리지 않았다');

    // b: 설정 검색이 꺼 둔 기능의 칸을 드러내지 않고, 켜는 곳을 알린다.
    const filter = source.slice(source.indexOf('    filterSettings() {'), source.indexOf('    toggleRecord() {'));
    assert(!filter.includes("btn.style.display = ok"), '검색이 왼쪽 칸의 style.display를 덮어쓴다');
    assert(filter.includes("꺼 둔 기능이라 숨어 있습니다"));
    assert(html.includes('id="settings-hidden-hint"'));

    // b: 문구 - 실패가 첫 설명에, 끄기/켜기, 실패 알림의 범위, 추가 기능 설명이 사실과 같게, 매크로 안 📱 알림과의 차이.
    assert(html.includes('자리를 비운 사이 <b>실행이 실패로 정지하거나</b>'));
    assert(!html.includes('<option value="1">사용</option>'));
    assert(html.includes('<b>모든 매크로</b>에 적용되고(앱 설정), 끝까지 잘 실행되면 오지 않습니다'));
    assert(!html.includes('문제가 생기면 디스코드·텔레그램으로 스크린샷을 전송합니다.'));
    assert(html.includes('이 알림은 매크로가 <b>이 액션을 실행할 때</b> 전송됩니다'));
    assert(html.includes('<b>실행이 실패로 정지했을 때</b>'));
    assert(html.includes('style="width: 96px; flex: none;"'), '켜기/끄기 칸이 긴 안내에 밀려 줄어든다');

    console.log('r17 fixes ui tests passed');
})().catch(e => { console.error(e); process.exit(1); });
