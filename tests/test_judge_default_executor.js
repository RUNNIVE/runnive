// SPDX-FileCopyrightText: 2026 ORNel
// SPDX-License-Identifier: GPL-3.0-only
// 새 판단 단계의 기본 '누구에게 묻나' (frontend/main.js - defaultJudgeProvider / applyDefaultJudgeExecutors)
//
// 창 없이 묻기를 켜 둔 AI가 있으면 새 판단에서 미리 고른다. 이미 저장한 판단은 몰래 바꾸지 않는다 -
// 화면이 AI 회사로 가는 곳이 달라지는 일이다.
const assert = require('assert');
const fs = require('fs');
const path = require('path');
const vm = require('vm');

const ROOT = path.resolve(__dirname, '..');
const source = fs.readFileSync(path.join(ROOT, 'frontend', 'main.js'), 'utf8');
const context = vm.createContext({ console, setTimeout, clearTimeout, Math, Date, JSON, window: {} });
vm.runInContext(`${source.slice(source.indexOf('class ApiClient'), source.indexOf('\nconst api = new ApiClient'))}\nthis.ApiClient = ApiClient;`, context);

const ready = { enabled: true, installed: true, logged_in: true };

function client(providers, value = 'connected_agent,human') {
    const sel = { value };
    context.document = { getElementById: id => (id === 'cond-agent-executors' ? sel : null) };
    const c = Object.create(context.ApiClient.prototype);
    c.get = async () => ({ providers });
    return { c, sel };
}

(async () => {
    let t = client({ claude_cli: ready, codex_cli: ready });
    assert.strictEqual(await t.c.defaultJudgeProvider(), 'claude_cli');

    t = client({ claude_cli: { ...ready, enabled: false }, codex_cli: ready });
    await t.c.applyDefaultJudgeExecutors();
    assert.strictEqual(t.sel.value, 'codex_cli,human', '켜 둔 AI를 미리 선택한다');

    t = client({ claude_cli: ready, codex_cli: ready });
    await t.c.applyDefaultJudgeExecutors();
    assert.strictEqual(t.sel.value, 'claude_cli,codex_cli,human', '둘 다 켰으면 서로 넘긴다');

    t = client({ claude_cli: { ...ready, logged_in: false } });
    await t.c.applyDefaultJudgeExecutors();
    assert.strictEqual(t.sel.value, 'connected_agent,human', '로그인 안 된 AI는 선택하지 않는다');

    t = client({ codex_cli: ready }, 'human');
    await t.c.applyDefaultJudgeExecutors();
    assert.strictEqual(t.sel.value, 'human', '대기하는 사이 사용자가 선택한 것은 그대로');

    t = client({});
    t.c.get = async () => { throw new Error('서버 없음'); };
    assert.strictEqual(await t.c.defaultJudgeProvider(), '');

    // 새 조건을 열 때만 부른다 - 저장된 판단을 여는 자리에서는 부르지 않는다.
    const calls = source.split('this.applyDefaultJudgeExecutors()').length - 1;
    assert.strictEqual(calls, 1);
    assert.ok(/this\.setAgentConditionFields\(\{\}\);\s+this\.applyDefaultJudgeExecutors\(\);/.test(source));
    console.log('ok');
})().catch(e => { console.error(e); process.exit(1); });
