// SPDX-FileCopyrightText: 2026 ORNel
// SPDX-License-Identifier: GPL-3.0-only
// 구조 B 3단계(2026-11-17): 홈만 남기고 액션·사이클·조건·전체 실행 관리·실행 지도 탭을 왼쪽 '세부 편집' 묶음 안에 접는다.
// 지키는 것:
//   - 다섯 탭은 지우지 않고 묶음 안에 그대로 있다(탭마다 한 번씩), 홈은 밖에 있다
//   - 탭을 바꾸는 길은 가운데 클릭 처리 하나뿐이고, 거기서 묶음 안 탭이면 펼친다 - 목록 줄·실패 안내·Ctrl+K 어느 길이든
//   - 펼침은 사용자가 누를 때만 기억한다(저절로 펼친 것은 기억하지 않는다)
//   - 예전부터 쓰던 사람에게는 한 번 알리고 한 번 펼친다, 새로 쓰는 사람에게는 표시만 남긴다
//   - 홈 '액션 추가': 빈 매크로는 늘 펼침, 내용 있는 매크로를 **열면** 접음, 만들어 가는 중에는 접지 않음, 선택은 기억
const assert = require('assert');
const fs = require('fs');
const path = require('path');
const vm = require('vm');

const ROOT = path.resolve(__dirname, '..');
const source = fs.readFileSync(path.join(ROOT, 'frontend', 'main.js'), 'utf8');
const html = fs.readFileSync(path.join(ROOT, 'frontend', 'index.html'), 'utf8');

// ── 화면 모양 ──
const groupHtml = html.slice(html.indexOf('<div class="nav-group" id="nav-detail-group" hidden>'), html.indexOf('<div class="nav-section-label">도구</div>'));
for (const tab of ['action', 'cycle', 'condition', 'global', 'flowchart']) {
    assert.strictEqual(html.split(`data-tab="${tab}"`).length - 1, 1, `${tab} 탭 버튼은 한 번만`);
    assert(groupHtml.includes(`data-tab="${tab}"`), `${tab} 탭이 세부 편집 안에 없다`);
}
assert(!groupHtml.includes('data-tab="home"') && html.includes('data-tab="home"'), '홈은 묶음 밖에 있어야 한다');
assert(html.includes('id="nav-detail-toggle"') && html.includes('onclick="api.toggleDetailNav()"'));
assert(html.includes('id="home-add-toggle"') && html.includes('onclick="api.toggleHomeAdd()"'));
// 도움말: 🏠 홈의 목록 칸과 목차
assert(html.includes('id="help-home-pane"') && html.includes('data-subtab="help-home"'));
const homeHelp = html.slice(html.indexOf('id="help-home-pane"'), html.indexOf('id="help-simple-pane"'));
assert(homeHelp.includes('세부 편집') && homeHelp.includes('액션 추가 접고 펼치기'));

// ── 탭을 바꾸는 길은 하나 ──
const handler = source.slice(source.indexOf("document.querySelectorAll('.nav-item').forEach(button => {"), source.indexOf('// Sub-Tab Navigation Logic'));
assert(handler.includes("button.classList.add('active');\n") || handler.includes("button.classList.add('active');\r\n"));
assert(handler.indexOf("api._revealNavItem(button);") > handler.indexOf("button.classList.add('active');"), '탭을 변경한 뒤 묶음을 펼쳐야 한다');
assert.strictEqual(source.split(".tab-pane').forEach(pane => pane.classList.remove('active'))").length - 1, 1,
    '탭 화면을 변경하는 곳이 가운데 클릭 처리 말고 또 생겼다 - 그 길에서도 세부 편집을 펼쳐야 한다');
for (const file of ['main.js', 'onelist.js', 'flowchart.js', 'blocks.js', 'record_review.js']) {
    const text = fs.readFileSync(path.join(ROOT, 'frontend', file), 'utf8');
    assert(!/\.tab-pane[^\n]*classList\.add\('active'\)/.test(text), `${file}가 탭 화면을 직접 켠다`);
}

// ── 동작 ──
const els = {};
const attrs = id => (els[id] = els[id] || { id, attrs: {}, textContent: '', setAttribute(k, v) { this.attrs[k] = String(v); } });
const classes = new Set();
const actionGroups = { classList: { toggle(c, on) { if (on) classes.add(c); else classes.delete(c); }, contains: c => classes.has(c) } };
const navButtons = {};
const navButton = (tab, label, inGroup) => (navButtons[tab] = { tab, inGroup, active: false,
    childNodes: [{ nodeType: 1, textContent: '🔄' }, { nodeType: 3, textContent: ` ${label}\n` }] });
navButton('cycle', '사이클 관리', true); navButton('global', '전체 실행 관리', true); navButton('home', '홈 (녹화)', false);
els['nav-detail-group'] = { hidden: true, contains: b => !!b.inGroup,
    querySelector: () => Object.values(navButtons).find(b => b.inGroup && b.active) || null };
attrs('nav-detail-toggle'); attrs('nav-detail-current'); attrs('home-add-toggle');
const context = vm.createContext({ console, setTimeout, clearTimeout, Math, Date, JSON,
    document: { getElementById: id => els[id] || null, querySelector: sel => (sel === '.home-action-panel .action-groups' ? actionGroups : null),
        querySelectorAll: () => [] } });
vm.runInContext(`${source.slice(source.indexOf('const HTML_ESCAPE_MAP'), source.indexOf('\nconst api = new ApiClient();'))}\nthis.ApiClient = ApiClient;`, context);
const make = (settings) => {
    const d = Object.create(context.ApiClient.prototype);
    d.posts = []; d.toasts = []; d.recent = [];
    d.post = (url, body) => { d.posts.push([url, JSON.parse(JSON.stringify(body))]); return Promise.resolve({ status: 'ok' }); };
    d.get = async url => (url === 'engine/recent' ? { recent_files: d.recent } : null);
    d.showToast = (msg, opts) => d.toasts.push([msg, !!(opts && opts.onAction)]);
    d.appSettings = settings;
    return d;
};
const collapsed = () => classes.has('add-collapsed');
const group = els['nav-detail-group'];

(async () => {
    // 1) 저절로 펼침은 기억하지 않는다, 사용자가 누르면 기억한다
    let d = make({});
    navButtons.cycle.active = true;
    d._revealNavItem(navButtons.cycle);
    assert.strictEqual(group.hidden, false);
    assert.strictEqual(els['nav-detail-toggle'].attrs['aria-expanded'], 'true');
    assert.deepStrictEqual(d.posts, [], '자동으로 펼친 것을 저장하면 안 된다');
    d.toggleDetailNav();
    assert.strictEqual(group.hidden, true);
    assert.deepStrictEqual(d.posts, [['settings/app', { detail_nav_open: false }]]);
    // 접혀 있는데 안의 탭을 보고 있으면 머리 줄에 적는다
    assert.strictEqual(els['nav-detail-current'].textContent, '사이클 관리');
    navButtons.cycle.active = false; navButtons.home.active = true;
    d._revealNavItem(navButtons.home);
    assert.strictEqual(group.hidden, true, '홈으로 가면 펼치지 않는다');
    assert.strictEqual(els['nav-detail-current'].textContent, '');

    // 2) 예전부터 쓰던 사람: 한 번 알리고 한 번 펼친다
    d = make({ hide_first_run_guide: true });
    await d._applyDetailNavSettings();
    assert.strictEqual(group.hidden, false);
    assert.strictEqual(d.toasts.length, 1);
    assert(d.toasts[0][0].includes('세부 편집') && d.toasts[0][1], '알림에 도움말 버튼이 있어야 한다');
    assert.deepStrictEqual(d.posts, [['settings/app', { detail_nav_intro_done: true, detail_nav_open: true }]]);
    await d._applyDetailNavSettings();
    assert.strictEqual(d.toasts.length, 1, '한 번만');
    // 저장한 매크로가 있으면 예전부터 쓰던 사람이다
    group.hidden = true;
    d = make({ detail_nav_open: false }); d.recent = ['일과.ams'];
    await d._applyDetailNavSettings();
    assert.strictEqual(group.hidden, false); assert.strictEqual(d.toasts.length, 1);
    // 새로 쓰는 사람: 알리지 않고 접은 채, 표시만
    group.hidden = true;
    d = make({ hide_first_run_guide: false, detail_nav_intro_done: false, detail_nav_open: false });
    await d._applyDetailNavSettings();
    assert.strictEqual(group.hidden, true); assert.strictEqual(d.toasts.length, 0);
    assert.deepStrictEqual(d.posts, [['settings/app', { detail_nav_intro_done: true }]]);
    // 간단 모드로 켰으면(묶음 머리 줄이 없다) 미뤘다가 다른 모드로 처음 갈 때 알린다
    group.hidden = true;
    d = make({ hide_first_run_guide: true, detail_nav_intro_done: false, detail_nav_open: false, ui_mode: 'simple' });
    d.uiMode = 'simple';
    await d._applyDetailNavSettings();
    assert.strictEqual(d.toasts.length, 0); assert.deepStrictEqual(d.posts, []); assert.strictEqual(group.hidden, true);
    d.uiMode = 'advanced';
    await d._maybeIntroDetailNav();
    assert.strictEqual(d.toasts.length, 1); assert.strictEqual(group.hidden, false);
    assert(source.includes("if (mode !== 'simple') this._maybeIntroDetailNav();"), 'setUiMode가 미뤄 둔 알림을 불러야 한다');
    // 이미 알렸으면: 기억한 펼침만 되살린다
    d = make({ detail_nav_intro_done: true, detail_nav_open: true });
    await d._applyDetailNavSettings();
    assert.strictEqual(group.hidden, false); assert.deepStrictEqual(d.posts, []); assert.strictEqual(d.toasts.length, 0);
    // 설정을 못 읽었으면({}로 둔 경우) 표시를 남기지 않는다 - 다음에 다시 본다
    group.hidden = true;
    d = make({}); d.appSettings = {};
    await d._applyDetailNavSettings();
    assert.deepStrictEqual(d.posts, []);

    // 3) 홈 '액션 추가'
    // '열었다'는 서버의 opened_seq(열 때만 오른다)로 안다. 파일 이름은 처음 저장할 때도 바뀐다.
    d = make({});
    d._syncHomeAdd(false, 0);
    assert(!collapsed(), '빈 매크로는 펼친다');
    d._syncHomeAdd(true, 0);
    assert(!collapsed(), '만들어 가는 중에는 접지 않는다(처음 저장해도 opened_seq는 그대로)');
    // .ams 불러오기: 내용이 먼저(옛 번호로), 그다음 번호가 오른다
    d._syncHomeAdd(true, 0);
    d._syncHomeAdd(true, 1);
    assert(collapsed(), '내용 있는 매크로를 열면 접는다');
    assert.strictEqual(els['home-add-toggle'].attrs['aria-expanded'], 'false');
    d._syncHomeAdd(true, 1);
    assert(collapsed(), '같은 매크로를 수정하는 동안은 그대로');
    d.toggleHomeAdd();
    assert(!collapsed());
    assert.deepStrictEqual(d.posts.pop(), ['settings/app', { home_add_open: true }]);
    d._syncHomeAdd(true, 2);
    assert(!collapsed(), '펼친 선택을 기억한다');
    d.toggleHomeAdd();
    assert(collapsed());
    assert.deepStrictEqual(d.posts.pop(), ['settings/app', { home_add_open: false }]);
    d._syncHomeAdd(false, 2);
    assert(!collapsed(), '다 삭제해 비면 펼친다');
    d._syncHomeAdd(true, 2);
    assert(!collapsed(), '빈 데서 다시 만들어 가는 중에는 접지 않는다');
    d._syncHomeAdd(false, 3);
    d._syncHomeAdd(true, 3);
    assert(!collapsed(), '📄 새 매크로에서 만들어 가는 중에도 접지 않는다');
    // 설정이 늦게 오면: 처음엔 접어 두고, 설정이 오면 기억한 대로
    d = make(undefined);
    d._syncHomeAdd(true, 5);
    assert(collapsed());
    d.appSettings = { home_add_open: true };
    d._syncHomeAdd();
    assert(!collapsed());

    console.log('fold tabs passed');
})().catch(e => { console.error(e); process.exit(1); });
