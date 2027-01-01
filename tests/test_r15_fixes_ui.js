// SPDX-FileCopyrightText: 2026 ORNel
// SPDX-License-Identifier: GPL-3.0-only
// 처음 쓰는 사람 시험 15차(2026-11-23)의 화면 쪽: AI 이어가기의 '지금 맞는 창'과 단추 설명, 새 PC로 옮기기 안내.
const assert = require('assert');
const fs = require('fs');
const path = require('path');
const vm = require('vm');

const ROOT = path.resolve(__dirname, '..');
const source = fs.readFileSync(path.join(ROOT, 'frontend', 'main.js'), 'utf8');
const html = fs.readFileSync(path.join(ROOT, 'frontend', 'index.html'), 'utf8');
const els = { 'relay-window-title': { value: 'Claude' }, 'relay-window-match': { textContent: '', style: {} } };
const document = { getElementById: id => els[id] || null, querySelectorAll: () => [], querySelector: () => null };
const context = vm.createContext({ console, setTimeout, clearTimeout, Math, Date, JSON, Number, encodeURIComponent, window: {}, document });
vm.runInContext(`${source.slice(source.indexOf('const HTML_ESCAPE_MAP'), source.indexOf('\nconst api = new ApiClient();'))}\nthis.ApiClient = ApiClient;`, context);
const c = Object.create(context.ApiClient.prototype);

(async () => {
    const asked = [];
    let reply = { status: 'ok', count: 1, windows: [{ title: 'Claude', process_name: 'claude.exe' }] };
    c.get = async url => { asked.push(url); return reply; };
    await c.refreshRelayWindowMatch(true);
    assert(asked[0].startsWith('prompt-schedules/match?window_title=Claude'), asked[0]);
    assert(els['relay-window-match'].textContent.startsWith('✓ 지금 맞는 창: ‘Claude’ (claude.exe)'));
    reply = { status: 'ok', count: 0, windows: [] };
    await c.refreshRelayWindowMatch(true);
    assert(els['relay-window-match'].textContent.includes('맞는 창이 없습니다'));
    reply = { status: 'ok', count: 2, windows: [{ title: 'Claude' }, { title: 'Claude 메모' }] };
    await c.refreshRelayWindowMatch(true);
    assert(els['relay-window-match'].textContent.includes('2개라 이대로면 전송하지 않습니다'));
    assert(!asked.some(u => u.includes('send-now')), '미리보기가 글을 전송했다');

    assert(html.includes('id="relay-window-match"') && html.includes('oninput="api.refreshRelayWindowMatch()"'));
    assert(source.includes('title="이 예약의 내용을 지금 바로 전송합니다'));
    assert(source.includes("(item.time === '00:00' ? '(자정)'"));
    // 새 PC로 옮기기
    assert(html.includes('data-pane="about"><span class="ui-icon ui-icon-folder" aria-hidden="true"></span> 저장 위치·백업</button>'));
    assert(html.includes('<b>들어가는 것</b>') && html.includes('<b>포함되지 않는 항목(새 PC에서 다시 설정)</b>'));
    assert(html.includes('복원하기</a>') && html.includes('Windows 설정 → 앱 → 설치된 앱'));   // 홈 '백업 파일이 있나요? 복원하기'(2026-12-17)
    assert(html.includes('전부 새 PC로 이동하려면 ⚙️ 설정 → 💼 저장 위치·백업의 전체 백업'));
    console.log('r15 fixes ui tests passed');
})().catch(e => { console.error(e); process.exit(1); });
