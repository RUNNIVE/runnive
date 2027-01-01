// SPDX-FileCopyrightText: 2026 ORNel
// SPDX-License-Identifier: GPL-3.0-only
// 'AI에게 일 시키기' 편집 창의 제한 시간(2026-12-22). 분으로 반올림해 보여서, 이름만 고치고 저장해도 1분 30초가 2분이 됐다.
const assert = require('assert');
const fs = require('fs');
const path = require('path');
const vm = require('vm');
const { test } = require('node:test');

const source = fs.readFileSync(path.resolve(__dirname, '..', 'frontend', 'main.js'), 'utf8');
const context = vm.createContext({ console, setTimeout, clearTimeout, window: {} });
vm.runInContext(`${source.slice(source.indexOf('class ApiClient'), source.indexOf('\nconst api = new ApiClient();'))}\nthis.ApiClient = ApiClient;`, context);

for (const [timeout, unit, seconds] of [[90, 's', 90], [20, 's', 20], [30, 'm', 1800], [undefined, undefined, 1800], [100, 's', 100]]) {
    test(`열었다 그대로 저장하면 제한 시간이 그대로다: ${timeout}${unit}`, async () => {
        const nodes = {};
        context.document = { getElementById: id => nodes[id] || (nodes[id] = { value: '', style: {} }) };
        const client = Object.create(context.ApiClient.prototype);
        client.appState = { actions: { a: { prompt: '글', working_dir: 'C:\\일', timeout, timeout_unit: unit } } };
        client._setModalMode = client.showToast = client.getAppState = () => {};
        let sent;
        client.post = async (_, body) => { sent = body; return { status: 'updated' }; };
        client.openAiTaskModal('a');
        await client.saveAiTask();
        assert(Math.abs(sent.timeout - seconds) < 0.1, `${sent.timeout}초`);
    });
}
