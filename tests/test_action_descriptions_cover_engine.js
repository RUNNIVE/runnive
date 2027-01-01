// SPDX-FileCopyrightText: 2026 ORNel
// SPDX-License-Identifier: GPL-3.0-only
// 화면이 액션을 **사람 말로** 설명하는가 - 엔진이 실행할 줄 아는 모든 종류에 대해.
//
// describeAction은 모르는 종류를 만나면 `action.type.toUpperCase()`로 물러난다. 그러면
// 사이클 목록·간단 모드·순서도에 "FILE_OP" 같은 영어 내부 이름이 그대로 찍힌다. 사용자는
// 자기가 만든 동작이 무엇인지 목록에서 알아볼 수 없게 된다.
//
// 액션을 하나 더할 때 지나야 하는 층 가운데 "화면" 층이 바로 이것이다. 목록을 손으로
// 베끼지 않고 **엔진의 실행 분기에서 종류를 읽어** 맞대므로, 새 액션이 생기면 저절로 걸린다.
const assert = require('assert');
const fs = require('fs');
const path = require('path');
const vm = require('vm');

const ROOT = path.resolve(__dirname, '..');
const source = fs.readFileSync(path.join(ROOT, 'frontend', 'main.js'), 'utf8');
const classStart = source.indexOf('class ApiClient');
const classEnd = source.indexOf('\nconst api = new ApiClient();');
assert(classStart >= 0 && classEnd > classStart, 'ApiClient 클래스를 찾지 못했습니다');

const context = vm.createContext({
    console: { log() {}, error() {} }, setTimeout, clearTimeout, URL, Math, Date,
    document: { getElementById: () => null, querySelector: () => null },
});
vm.runInContext(`${source.slice(classStart, classEnd)}\nthis.ApiClient = ApiClient;`, context);
const client = Object.create(context.ApiClient.prototype);
client.appState = { conditions: [], variables: {} };

// 엔진이 실행할 줄 아는 액션 종류를 디스패치에서 읽는다.
const engineSrc = fs.readFileSync(path.join(ROOT, 'macro_core.py'), 'utf8');
const dStart = engineSrc.indexOf('def _execute_single_action');
const dEnd = engineSrc.indexOf('def _dry_run_simulate_action');
assert(dStart > 0 && dEnd > dStart, '엔진의 액션 실행 분기를 찾지 못했습니다');
const dispatch = engineSrc.slice(dStart, dEnd);
const 엔진종류 = new Set();
for (const m of dispatch.matchAll(/atype\s*==\s*"([a-z_]+)"/g)) 엔진종류.add(m[1]);
for (const m of dispatch.matchAll(/atype\s+in\s*\(([^)]*)\)/g)) {
    for (const t of m[1].matchAll(/"([a-z_]+)"/g)) 엔진종류.add(t[1]);
}
assert(엔진종류.size >= 20, `액션 종류를 거의 못 읽었습니다: ${엔진종류.size}`);

// 종류마다 "그럴듯한 최소 액션" 하나. 설명이 세부를 읽다가 터지지 않는지도 함께 본다.
const 표본 = {
    single: { coords: [[1, 2]] }, right: { coords: [[1, 2]] }, middle: { coords: [[1, 2]] },
    multi: { coords: [[1, 2], [3, 4]], buttons: ['left', 'left'] },
    drag: { coords: [[1, 2], [3, 4]] },
    scroll_up: { coords: [[1, 2]] }, scroll_down: { coords: [[1, 2]] },
    key_down: { coords: [], key: 'a' }, record: { coords: [[1, 2]] },
    find_click: { target_type: 'text', texts: ['확인'] },
    paste: { source: 'text', text: '안녕' },
    launch: { path: 'C:/a.exe' },
    close_window: { target: 'match', title_pattern: '메모장' },
    capture_value: { source: 'clipboard', var_name: 'v' },
    text_edit: { op: 'upper', var_name: 'v', source_text: 'x' },
    run_command: { command: 'echo a', shell: 'cmd' },
    ai_task: { provider: 'codex_cli', prompt: '정리해 줘', working_dir: 'C:/a', allow_edits: true, output_var: '답' },
    file_op: { op: 'delete', path: 'C:/a.txt' },
    screenshot: { path: 'C:/s.png', area: 'screen' },
    notify: { message: '끝' },
    window_ctl: { op: 'focus', target: 'match', title_pattern: '메모장' },
    process_ctl: { op: 'kill', process_name: 'a.exe' },
    browser: { op: 'goto', url: 'https://a.b' },
    ui_element: { op: 'set_value', element_role: '입력란', element_name: '받는 사람', value: 'a@b.c' },
};

const 영어그대로 = [];
const 표본없음 = [];
for (const type of 엔진종류) {
    if (!표본[type]) { 표본없음.push(type); continue; }
    const action = Object.assign({ type, name: '이름' }, 표본[type]);
    let out;
    try {
        out = client.describeAction(action);
    } catch (e) {
        assert.fail(`describeAction이 '${type}'에서 터졌습니다: ${e.message}`);
    }
    const label = (out && out.typeLabel) || '';
    assert(label, `'${type}'의 설명이 비었습니다`);
    if (label === type.toUpperCase()) 영어그대로.push(type);
}

assert(표본없음.length === 0,
    `엔진에 새 액션이 생겼는데 이 시험이 모릅니다: ${표본없음.join(', ')} `
    + '— 이 파일의 표본에 최소 액션 하나를 추가하세요.');
assert(영어그대로.length === 0,
    `화면이 사용자 말로 설명하지 못하는 액션: ${영어그대로.join(', ')} `
    + '— 목록에 영어 내부 이름이 그대로 찍힙니다.');


// ── 실행 지도(예전 순서도)의 이름표도 같은 약속을 진다 ───────────────────────────
// 실행 지도는 자기 이름표를 따로 갖지 않고 관리 화면과 같은 함수(describeAction·triggerDirectiveText)를 빌려
// 쓴다 - 예전 순서도는 따로 둔 표가 엔진과 어긋났다. 그래서 여기서는 (1) 따로 둔 표가 다시 생기지 않았는지,
// (2) 엔진이 아는 모든 트리거 지시를 화면 함수가 사람 말로 설명하는지 본다(액션은 위에서 이미 봤다).
{
    const flow = fs.readFileSync(path.join(ROOT, 'frontend', 'flowchart.js'), 'utf8');
    const sfSrc = fs.readFileSync(path.join(ROOT, 'script_format.py'), 'utf8');
    assert(!/const (ACTION_LABELS|DIRECTIVE_LABELS|CONDITION_LABELS) = \{/.test(flow),
        '실행 지도가 이름표를 따로 들고 있습니다 - 관리 화면과 같은 함수를 사용하세요.');
    assert(flow.includes('d.describeAction(action)') && flow.includes('d.triggerBehaviorText('),
        '실행 지도가 관리 화면의 설명 함수를 사용하지 않습니다.');

    // 트리거 지시. .ams 파서가 아는 목록이 곧 엔진이 하는 일의 목록이다.
    const dm = sfSrc.match(/_TRIGGER_DIRECTIVES\s*=\s*\{([^}]*)\}/);
    assert(dm, 'script_format에서 _TRIGGER_DIRECTIVES를 찾지 못했습니다');
    const 지시 = [...dm[1].matchAll(/"([a-z_]+)"/g)].map(m => m[1]);
    지시.push('skip');           // "못 찾았을 때"의 아무것도 안 하기
    const 지시빠짐 = [];
    for (const ctx of ['cycle', 'wait', 'bg']) {
        지시.forEach(dv => { if (client.triggerDirectiveText(dv, ctx).startsWith('알 수 없는')) 지시빠짐.push(`${ctx}:${dv}`); });
    }
    assert(지시빠짐.length === 0, `화면이 이름을 모르는 트리거 지시: ${지시빠짐.join(', ')}`);
}

console.log('action description coverage tests passed');
