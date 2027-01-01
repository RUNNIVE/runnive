// SPDX-FileCopyrightText: 2026 ORNel
// SPDX-License-Identifier: GPL-3.0-only
// 처음 쓰는 사람 시험 16차(2026-11-23): 정지 키·단축키 찾기(a)와 🎹 매크로 단축키 정하기(b)에서 막힌 곳.
const assert = require('assert');
const fs = require('fs');
const path = require('path');
const vm = require('vm');

const ROOT = path.resolve(__dirname, '..');
const source = fs.readFileSync(path.join(ROOT, 'frontend', 'main.js'), 'utf8');
const html = fs.readFileSync(path.join(ROOT, 'frontend', 'index.html'), 'utf8');
const overlay = fs.readFileSync(path.join(ROOT, 'frontend', 'overlay.js'), 'utf8');
const css = fs.readFileSync(path.join(ROOT, 'frontend', 'style.css'), 'utf8');

function el(extra = {}) {
    const classes = new Set();
    return Object.assign({
        textContent: '', innerHTML: '', title: '', value: '', style: {}, dataset: {},
        classList: { toggle: (c, on) => (on ? classes.add(c) : classes.delete(c)), contains: c => classes.has(c) },
        _classes: classes,
    }, extra);
}
const els = {
    'btn-stop': el(), 'btn-start': el(), 'hk-guide-stop': el(), 'hk-guide-start': el(),
};
const document = { getElementById: id => els[id] || null, querySelectorAll: () => [], querySelector: () => null };
const context = vm.createContext({ console, setTimeout, clearTimeout, Math, Date, JSON, Number, encodeURIComponent, window: {}, document });
vm.runInContext(`${source.slice(source.indexOf('const HTML_ESCAPE_MAP'), source.indexOf('\nconst api = new ApiClient();'))}\nthis.ApiClient = ApiClient;`, context);
const c = Object.create(context.ApiClient.prototype);

(async () => {
    // a3: 정한 정지 키가 홈의 ■ 말풍선·단축키 가이드에 보인다. F9를 꺼 두었으면 그렇게 적는다.
    c.appSettings = {};
    c.renderHotkeyHints();
    assert.strictEqual(els['btn-stop'].title, '실행 정지 (F10 - 어느 프로그램에서 눌러도 됩니다)');
    assert.strictEqual(els['hk-guide-stop'].innerHTML, '<kbd>F10</kbd>정지');
    c.appSettings = { extra_stop_hotkey: 'ctrl+alt+q', f9_starts: false };
    c.renderHotkeyHints();
    assert(els['btn-stop'].title.includes('F10 또는 ctrl+alt+q'), els['btn-stop'].title);
    assert(els['hk-guide-stop'].innerHTML.includes('<kbd>ctrl+alt+q</kbd>'));
    assert(els['btn-start'].title.includes('F9로 시작은 꺼 두었습니다'));
    assert(els['hk-guide-start'].innerHTML.includes('꺼 둠'));
    c.appSettings = { extra_stop_hotkey: '<b>' };
    c.renderHotkeyHints();
    assert(!els['hk-guide-stop'].innerHTML.includes('<b>'), '키 이름을 그대로 HTML로 추가했다');

    // b1·b2·b5: 단축키 창 - 켜 둬야 먹는다는 것, 멈추는 키, '예:' 자리표시, 정한 키가 있으면 🗑 지우기 단추.
    const asked = [];
    let answer = null;
    c.promptInput = async opts => { asked.push(opts); return answer; };
    c.post = async (url, body) => { c._posted = [url, body]; return { status: 'ok', hotkeys: {}, combo: body.combo }; };
    c.showToast = () => {};
    c._renderRecentFilesModal = () => {};
    c.refreshRecentFiles = () => {};
    c.appSettings = { extra_stop_hotkey: 'ctrl+alt+q' };
    await c.editMacroHotkey('퇴근알림.json', 'ctrl+alt+1');
    const opts = asked[0];
    assert(opts.message.includes('RUNNIVE가 켜져 있을 때만 작동합니다') && opts.message.includes('창을 닫으면 작동하지 않습니다'));
    assert(opts.message.includes('F10 또는 ctrl+alt+q'));
    assert.strictEqual(opts.placeholder, '예: ctrl+alt+1');
    assert.strictEqual(opts.extraText, '🗑 단축키 삭제');
    assert.strictEqual(opts.extraValue, '');
    assert.strictEqual(opts.okText, '변경');
    assert(!opts.message.includes('비우고 확인하면 삭제합니다'));
    assert.strictEqual(c._posted, undefined, '취소했는데 저장했다');
    answer = '';   // 🗑 지우기를 누르면 빈 값으로 답한다 → 지운다
    await c.editMacroHotkey('퇴근알림.json', 'ctrl+alt+1');
    assert.strictEqual(JSON.stringify(c._posted), JSON.stringify(['settings/macro-hotkeys', { macro: '퇴근알림.json', combo: '' }]));
    asked.length = 0;
    answer = null;
    await c.editMacroHotkey('출근기록.json', '');
    assert.strictEqual(asked[0].extraText, '', '정한 키가 없는데 삭제 버튼을 보였다');
    assert.strictEqual(asked[0].okText, '정하기');

    // 공용 창의 세 번째 단추: 주면만 보이고, 누르면 extraValue로 답한다.
    assert(html.includes('id="common-modal-extra"'));
    assert(source.includes("const onExtra = () => finish(extraValue);"));
    assert(source.includes("if (extraText) extraBtn?.addEventListener('click', onExtra);"));

    // b3: 아이콘 - 명령 복사는 📋 명령, 단축키는 🎹(글자 단추라 잘리지 않는다). 도움말·설정의 '⌨ 매크로 단축키'는 없다.
    assert(source.includes("command.textContent = '📋 명령';"));
    assert(source.includes("key.textContent = mine ? `🎹 ${mine}` : '🎹 단축키';"));
    assert(source.includes("'btn-icon text-muted recent-version-btn recent-hotkey-btn'"));
    assert(css.includes('.recent-browser-item .recent-version-btn { flex: none; }'));
    assert(!/⌨ (매크로 )?단축키/.test(html), '도움말에 ⌨ 단축키가 남아 있다');
    // b4: 사이드바 최근 작업에도 🎹 표시, 빈 전체 보기에도 무엇을 하는 곳인지.
    assert(source.includes("const keys = await this.get('settings/macro-hotkeys').catch(() => null);"));
    assert(source.includes('🎹 단축키를 정할 수 있습니다.'));

    // a1·a2: 정지 키 칸 - '예:' 자리표시, 바뀌면 '✓ 저장됨'.
    assert(html.includes('id="set-extra-stop-hotkey" class="input-field" placeholder="예: ctrl+alt+q"'));
    // 2026-12-05: 시작·일시정지 키 하나 더와 한 줄로 알린다('✓ 저장됨 — 이제 멈추는 키: F10 또는 ctrl+alt+q').
    assert(source.includes("stop: ['정지 키', 'F10', '정지 키 하나 더']") && source.includes('✓ 저장됨 — 이제 ${what}: ${base} 또는 ${key}'));
    // a: 플로팅 바의 ⏹ 단추에도 정한 키.
    assert(overlay.includes("`⏹ 정지 (F10 · ${extra})`") && overlay.includes('refreshStopKeys();'));
    // a4: 설정에 바꿀 수 없는 키 목록 + 도움말 표로 가는 단추, 도움말 표에 정할 수 있는 두 키.
    assert(html.includes('<b>기타 단축키 (변경할 수 없음)</b>'));
    assert(html.includes("api.openHelpTopic('help-tips', 'help-topic-hotkeys')"));
    assert(html.includes('<h4 class="edit-section-title mt-3" id="help-topic-hotkeys">단축키</h4>\n                        <p>F9 시작·F10 정지·Pause 일시정지가 기본 단축키입니다')
        || html.includes('<h4 class="edit-section-title mt-3" id="help-topic-hotkeys">단축키</h4>\r\n                        <p>F9 시작·F10 정지·Pause 일시정지가 기본 단축키입니다'),
        '단축키 주제의 첫 문장이 요약이 아니다');
    assert(html.includes('<td style="padding:4px 8px; font-weight:600;">정지 키 하나 더</td>'));
    assert(html.includes('<li><kbd>Ctrl+Z</kbd>실행 취소 · <kbd>Ctrl+Y</kbd>다시 실행'));
    // a5: F8은 녹화를 시작하지 않는다(server.on_f8: 녹화 중이면 끝, 아니면 좌표 캡처) - '시작/종료: F8'을 쓰지 않는다.
    assert(!html.includes('시작/종료: F8') && !source.includes('시작/종료: F8'));
    assert(!html.includes('(F8로 시작/종료)'));
    // a15: 설정 창 제목.
    assert(html.includes('<h2 class="settings-heading"><span class="ui-icon ui-icon-settings" aria-hidden="true"></span> 설정</h2>'));

    // 설정 검색: 숨김은 클래스로 - style.display를 덮어쓰면 검색을 지울 때 앱이 숨겨 둔 줄(🛒 Ornel 판)이 빈 채로 드러났다.
    const filter = source.slice(source.indexOf('    filterSettings() {'), source.indexOf('    toggleRecord() {'));
    assert(filter.includes("row.classList.toggle('settings-search-miss', !match);"));
    assert(!filter.includes("row.style.display = match"), '검색이 줄의 style.display를 덮어쓴다');
    assert(filter.includes(".settings-row-item, .settings-row"), '체크 상자 줄이 검색에 안 걸린다');
    assert(filter.includes('btn.textContent.toLowerCase().includes(q)'), '칸 이름이 맞는 칸을 먼저 보이지 않는다');
    assert(css.includes('.settings-search-miss { display: none !important; }'));
    assert(html.includes('id="settings-search-note"'));

    console.log('r16 fixes ui tests passed');
})().catch(e => { console.error(e); process.exit(1); });
