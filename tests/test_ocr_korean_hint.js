// SPDX-FileCopyrightText: 2026 ORNel
// SPDX-License-Identifier: GPL-3.0-only
// 🔤 한글을 못 읽는 PC에서, 글자 인식을 쓰는 창에 **만들 때** 경고가 뜨는가.
//
// 실행해 보고 안 걸린 뒤에 알면 이미 좌표를 다시 찍고 범위를 바꾸는 헛수고를 한 뒤다.
// 여기서 지키려는 것:
//   - 서버가 "못 읽는다"고 하면 조건·화면 인식 클릭 창에 서버가 준 이유 그대로 뜬다.
//   - 변수에 값 저장 창은 "화면의 글자"를 골랐을 때만 뜬다(클립보드에서 가져오는 사람과는 상관없다).
//   - 한글을 읽는 PC, 또는 서버에 못 물어본 경우엔 뜨지 않는다(확인 안 된 경고로 겁주지 않는다).
//   - 언어팩을 설치하고 돌아오면 창을 다시 열 때 경고가 사라진다.
const assert = require('assert');
const fs = require('fs');
const path = require('path');
const vm = require('vm');

const ROOT = path.resolve(__dirname, '..');
const source = fs.readFileSync(path.join(ROOT, 'frontend', 'main.js'), 'utf8');
const html = fs.readFileSync(path.join(ROOT, 'frontend', 'index.html'), 'utf8');
const classStart = source.indexOf('class ApiClient');
const classEnd = source.indexOf('\nconst api = new ApiClient();');
assert(classStart >= 0 && classEnd > classStart, 'ApiClient class not found');

const context = vm.createContext({
    console: { log() {}, error() {} }, setTimeout, clearTimeout, URL, Math, Date, window: {},
    location: { origin: 'http://127.0.0.1:8137', host: '127.0.0.1:8137', protocol: 'http:' },
});
vm.runInContext(`${source.slice(classStart, classEnd)}\nthis.ApiClient = ApiClient;`, context);
const ApiClient = context.ApiClient;

const MESSAGE = '이 PC에는 한국어 언어팩이 없어 화면의 한글을 읽지 못합니다 — 설치하세요.';

function hint(onlySource) {
    return { style: { display: 'none' }, textContent: '', dataset: onlySource ? { onlySource } : {} };
}

function setup(serverAnswer) {
    const hints = { cond: hint(), fc: hint(), capture: hint('screen_text') };
    const captureSource = { value: 'clipboard' };
    context.document = {
        getElementById: id => (id === 'capture-source' ? captureSource : null),
        querySelectorAll: sel => (sel === '.ocr-korean-hint' ? Object.values(hints) : []),
    };
    const client = Object.create(ApiClient.prototype);
    client.answer = serverAnswer;
    client.asked = [];
    client.get = async (url) => { client.asked.push(url); return client.answer; };
    const shown = key => hints[key].style.display !== 'none';
    return { client, hints, captureSource, shown };
}

async function 못_읽는_PC에서는_서버가_준_이유가_표시된다() {
    const { client, hints, shown } = setup({ korean_ready: false, message: MESSAGE });
    await client.refreshOcrKoreanHints();
    assert.deepStrictEqual(client.asked, ['ocr/languages']);
    assert.strictEqual(shown('cond'), true, '조건 창에 경고가 표시되지 않았다');
    assert.strictEqual(shown('fc'), true, '화면 인식 클릭 창에 경고가 표시되지 않았다');
    assert(hints.cond.textContent.includes(MESSAGE), hints.cond.textContent);
}

async function 값_저장은_화면의_텍스트를_선택했을_때만_표시된다() {
    const { client, captureSource, shown } = setup({ korean_ready: false, message: MESSAGE });
    await client.refreshOcrKoreanHints();
    assert.strictEqual(shown('capture'), false, '클립보드에서 가져오는데 텍스트 인식 경고가 표시됐다');
    captureSource.value = 'screen_text';
    client.renderOcrKoreanHints();
    assert.strictEqual(shown('capture'), true, '화면의 텍스트를 선택했는데 경고가 표시되지 않았다');
}

async function 읽는_PC와_확인하지_못한_경우엔_표시되지_않는다() {
    for (const answer of [{ korean_ready: true, message: null }, null]) {
        const { client, shown } = setup(answer);
        await client.refreshOcrKoreanHints();
        assert.strictEqual(shown('cond') || shown('fc'), false, JSON.stringify(answer));
    }
}

async function 언어팩을_설치하고_다시_열면_경고가_사라진다() {
    const { client, shown } = setup({ korean_ready: false, message: MESSAGE });
    await client.refreshOcrKoreanHints();
    assert.strictEqual(shown('cond'), true);
    client.answer = { korean_ready: true, message: null };
    await client.refreshOcrKoreanHints();
    assert.strictEqual(shown('cond'), false, '설치하고 왔는데 옛 경고가 남았다');
}

function 세_창이_열릴_때_확인하고_경고_위치가_있다() {
    for (const fn of ['openConditionModal', 'openCaptureValueModal', 'openFindClickModal']) {
        const at = source.indexOf(`\n    ${fn}(`);
        assert(at > 0, fn);
        const body = source.slice(at, source.indexOf('\n    }\n', at));
        assert(body.includes('this.refreshOcrKoreanHints()'), `${fn}이 열릴 때 한글 인식 상태를 확인하지 않는다`);
    }
    const count = (html.match(/class="[^"]*\bocr-korean-hint\b/g) || []).length;
    assert.strictEqual(count, 3, '조건·화면 인식 클릭·변수에 값 저장 세 창에 경고 위치가 있어야 한다: ' + count);
    assert(/ocr-korean-hint"[^>]*data-only-source="screen_text"/.test(html), '변수에 값 저장 경고는 화면의 텍스트일 때만이어야 한다');
    const onChange = source.slice(source.indexOf('\n    onCaptureSourceChange('));
    assert(onChange.slice(0, onChange.indexOf('\n    }\n')).includes('this.renderOcrKoreanHints()'),
        '출처를 변경해도 경고가 따라 변경되지 않는다');
}

async function run() {
    await 못_읽는_PC에서는_서버가_준_이유가_표시된다();
    await 값_저장은_화면의_텍스트를_선택했을_때만_표시된다();
    await 읽는_PC와_확인하지_못한_경우엔_표시되지_않는다();
    await 언어팩을_설치하고_다시_열면_경고가_사라진다();
    세_창이_열릴_때_확인하고_경고_위치가_있다();
    console.log('ocr korean hint tests passed');
}

run().catch(error => {
    console.error(error);
    process.exitCode = 1;
});
