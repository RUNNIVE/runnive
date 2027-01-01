// SPDX-FileCopyrightText: 2026 ORNel
// SPDX-License-Identifier: GPL-3.0-only
// 설정 › 실행의 '어디에 적용할까요?' 줄(2026-12-22).
//
// 답하지 않고 다른 매크로를 열면 줄이 남아 있었다. 거기서 '모든 매크로에'를 누르면 사용자가 고른 값이 아니라
// 새로 연 매크로의 값이 모든 매크로 기본값이 됐다. 다른 매크로가 열리면 줄을 치운다.
const assert = require('assert');
const fs = require('fs');
const path = require('path');
const vm = require('vm');
const { test } = require('node:test');

const source = fs.readFileSync(path.resolve(__dirname, '..', 'frontend', 'main.js'), 'utf8');
const context = vm.createContext({ console, setTimeout, clearTimeout, window: {} });
vm.runInContext(`${source.slice(source.indexOf('class ApiClient'), source.indexOf('\nconst api = new ApiClient();'))}\nthis.ApiClient = ApiClient;`, context);

function screen() {
    const nodes = {};
    const element = () => ({
        dataset: {}, style: {}, children: [], textContent: '', isConnected: true, setAttribute() {},
        append(...items) { this.children.push(...items); }, appendChild(item) { this.children.push(item); },
        remove() { this.isConnected = false; delete nodes[this.id]; },
        querySelector() { return this.tag || (this.tag = element()); },
        after(item) { nodes[item.id] = item; },
    });
    const row = element();
    nodes['global-hide-overlay'] = { checked: true, closest: () => row };
    context.document = { createElement: element, getElementById: id => nodes[id] || null };
    const client = Object.create(context.ApiClient.prototype);
    client.saveGlobalSettings = async () => {};
    client.get = async () => ({ following: 2 });
    client.appState = { opened_seq: 4 };
    return { client, nodes };
}

test('같은 매크로에서는 확인함 줄이 남고, 다른 매크로가 열리면 사라진다', async () => {
    const { client, nodes } = screen();
    await client.changeRunBehavior('hide_overlay');
    assert(nodes['run-scope-chooser'], '변경한 직후에는 확인한다');
    client.renderRunScopes({ opened_seq: 4, run_overrides: { hide_overlay: true } });
    assert(nodes['run-scope-chooser'], '같은 매크로의 새 상태로는 치우지 않는다');
    client.renderRunScopes({ opened_seq: 5, run_overrides: {} });
    assert(!nodes['run-scope-chooser'], '다른 매크로가 열렸는데 앞 매크로의 확인함이 남았다');
});
