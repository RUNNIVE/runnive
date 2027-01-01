// SPDX-FileCopyrightText: 2026 ORNel
// SPDX-License-Identifier: GPL-3.0-only
// 🌐 화면 번역기(frontend/i18n.js)와 영어 사전(frontend/i18n/en.js).
// 한국어 화면에서는 아무것도 하지 않고, 사전에 없는 글은 그대로 두며, 엔진이 만든 줄은 고정 조각만 바꾸고 이름은 남긴다.
const assert = require('assert');
const fs = require('fs');
const path = require('path');
const vm = require('vm');

const ROOT = path.resolve(__dirname, '..');
const i18nSource = fs.readFileSync(path.join(ROOT, 'frontend', 'i18n.js'), 'utf8');
const enSource = fs.readFileSync(path.join(ROOT, 'frontend', 'i18n', 'en.js'), 'utf8');
const html = fs.readFileSync(path.join(ROOT, 'frontend', 'index.html'), 'utf8');

// document 없이 읽으면 DOM은 건드리지 않고 window.ornelI18n만 만든다.
const window = {};
const context = vm.createContext({ window, RegExp, Object, Array, String, Set });
vm.runInContext(enSource, context);
vm.runInContext(i18nSource, context);
const en = window.ORNEL_I18N.en;
const tr = window.ornelI18n.makeTranslator(en);

// 1) 사전 모양: 키는 화면 글을 줄인 모양 그대로(앞뒤·겹친 빈칸이 있으면 영영 안 맞는다), 값에는 한글이 없다.
for (const [ko, english] of Object.entries(en.text)) {
    assert.strictEqual(ko, ko.replace(/\s+/g, ' ').trim(), `사전 키의 빈칸 모양이 화면과 다릅니다: ${JSON.stringify(ko)}`);
    assert(!/[가-힣]/.test(english), `영어 값에 한글이 남았습니다: ${ko} → ${english}`);
}
for (const [source, to] of [...en.patterns, ...en.parts]) {
    assert.doesNotThrow(() => new RegExp(source), `정규식이 틀렸습니다: ${source}`);
    assert(!/[가-힣]/.test(to), `변경할 글에 한글이 남았습니다: ${source} → ${to}`);
}
for (const [source] of en.patterns) assert(source.startsWith('^') && source.endsWith('$'), `patterns는 글 통째(^…$)여야 합니다: ${source}`);

// 2) 글 조각: 빈칸·줄바꿈이 섞여도 맞고, 없는 글·한글 없는 글은 null(그대로 둔다).
assert.strictEqual(tr.translateText('  ▶ 매크로\n   시작 '), '▶ Start macro');
assert.strictEqual(tr.translateText('사전에 없는 글'), null);
assert.strictEqual(tr.translateText('Start'), null);

// 3) 숫자가 든 글 통째.
assert.strictEqual(tr.translateText('16건 (최대 500)'), '16 entries (max 500)');
assert.strictEqual(tr.translateText('22시 52분 23초'), '22:52:23');

// 4) 엔진이 만든 리허설 줄: 고정 조각만 바뀌고 사용자가 지은 이름('새 탭 열기')은 남는다.
assert.strictEqual(tr.translateText('⌨️ 키보드 입력: ctrl+n — 새 탭 열기 · ⏱ 뒤에 0.7초 대기'),
    '⌨️ Key press: ctrl+n — 새 탭 열기 · ⏱ then wait 0.7 s');
assert.strictEqual(tr.translateText('▶️ 프로그램 실행: notepad.exe → 새 창이 표시될 때까지 최대 10초 대기'),
    '▶️ Launch program: notepad.exe → wait up to 10 s for a new window');
assert.strictEqual(tr.translateText('🪟 창 닫기: 현재 맨 앞 창 (리허설에서는 닫지 않습니다)'),
    '🪟 Close window: the current front window (not closed in rehearsal)');
// 바꾼 결과를 다시 넣어도 더 바뀌지 않는다(화면 감시가 자기 결과를 또 고치다 멈추지 않는 일이 없게).
const once = tr.translateText('⌨️ 키보드 입력: ctrl+n — 새 탭 열기 · ⏱ 뒤에 0.7초 대기');
assert.strictEqual(tr.translateText(once), null);

// 5) 한국어 화면(사전 없음)에서는 t()가 글을 그대로 돌려준다.
assert.strictEqual(window.ornelI18n.lang, 'ko');
assert.strictEqual(window.t('▶ 매크로 시작'), '▶ 매크로 시작');

// 6) 화면이 사전 → 번역기 순서로 읽고, 언어 고르는 칸이 있다.
const dictAt = html.indexOf('/static/i18n/en.js?v='), trAt = html.indexOf('/static/i18n.js?v='), mainAt = html.indexOf('/static/main.js?v=');
assert(dictAt > 0 && trAt > dictAt && mainAt > trAt, 'index.html은 en.js → i18n.js → main.js 순서로 읽어야 합니다.');
assert(/id="set-ui-language"[^>]*onchange="api\.setUiLanguage\(this\.value\)"/.test(html), '⚙️ 설정 → 일반에 🌐 화면 언어 칸이 없습니다.');
// 영어가 준비되기 전(AUTO_ENGLISH_READY=False)에는 칸이 처음부터 숨어 있다 - 설정을 못 읽어도 반쪽 영어를 누를 수 없게.
assert(/id="ui-language-row" style="display: none;"/.test(html), '🌐 화면 언어 칸은 기본으로 숨어 있어야 합니다.');
const mainJs = fs.readFileSync(path.join(ROOT, 'frontend', 'main.js'), 'utf8');
assert(mainJs.includes("this.uiLanguageChoosable = res.ui_language_choosable === true;"), '서버의 ui_language_choosable을 읽지 않습니다.');
assert(mainJs.includes("(this.uiLanguageChoosable || st.ui_language === 'en') ? '' : 'none'"),
    '이미 English로 둔 사용자가 한국어로 돌아올 칸이 없습니다.');

// 7) 여러 틀이 맞으면 한국어가 가장 덜 남는 것을 쓴다 - '조건 (…)' 같은 넓은 틀이 먼저 적혀 있어도 반만 옮기지 않는다(2026-12-31).
{
    const two = window.ornelI18n.makeTranslator({ patterns: [
        ['^조건 (.*)$', 'Condition $1'], ['^조건 이름이 중복되었습니다: "(.*)"$', 'Duplicate condition name: "$1"'],
        ['^(.*) 이름이 (.*)$', '$1 name $2']] });
    assert.strictEqual(two.translateText('조건 이름이 중복되었습니다: "출근"'), 'Duplicate condition name: "출근"');
    assert.strictEqual(two.translateText('조건 출근'), 'Condition 출근');
    for (const name of ['en_screen.js', 'en_code.js', 'en_engine.js']) {
        vm.runInContext(fs.readFileSync(path.join(ROOT, 'frontend', 'i18n', name), 'utf8'), context);
    }
    const full = window.ornelI18n.makeTranslator(window.ORNEL_I18N.en);
    for (const [ko, english] of [
        ['조건 이름이 중복되었습니다: "출근"', 'Duplicate condition name: "출근"'],
        ['액션 11개를 모두 삭제했습니다', 'Deleted all 11 actions'],
        ["▶️ 프로그램 실행: 출근.exe", '▶️ Launch program: 출근.exe'],
        ['되돌린 것을 다시 실행합니다 (Ctrl+Y)', 'Redoes what you undid (Ctrl+Y)'],
    ]) assert.strictEqual(full.translateText(ko), english);
    // 영어 화면의 소요 시간 설명 - 빠진 까닭도 영어로, 사용자가 지은 이름은 그대로
    const page = vm.createContext({ window: null, module: undefined, UI_LOCALE: 'en-US', t: s => full.translateText(s) ?? s });
    vm.runInContext('globalThis.window = globalThis;' + fs.readFileSync(path.join(ROOT, 'frontend', 'action_time.js'), 'utf8'), page);
    const said = page.ActionTime.why({ lo: 1, hi: 1, open: ['조건을 기다리는 시간', '목록의 항목 수에 따른 반복', '‘저장’'] }, 'cycle');
    assert(said.includes('time waiting for a condition, repeats for each item in a list, ‘저장’.'), said);
}

console.log('i18n translator ok');
