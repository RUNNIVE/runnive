// SPDX-FileCopyrightText: 2026 ORNel
// SPDX-License-Identifier: GPL-3.0-only
const assert = require('assert');
const fs = require('fs');
const path = require('path');
const vm = require('vm');
const source = fs.readFileSync(path.join(__dirname, '../frontend/main.js'), 'utf8');
const elements = new Map();
const context = vm.createContext({
    document: { getElementById(id) {
        if (!elements.has(id)) elements.set(id, { style: {}, classList: { add() {}, remove() {} } });
        return elements.get(id);
    } },
});
vm.runInContext(source.slice(0,
    source.indexOf('\nconst api = new ApiClient();')) + '\nthis.ApiClient = ApiClient;', context);
const client = Object.create(context.ApiClient.prototype);
client._markFailedStep = () => {};
client.renderFailure({ action_name: 'browser', detail: 'net::ERR_CONNECTION_REFUSED' });
const shown = elements.get('failure-detail').innerHTML;
assert(shown.includes('<dd>net::ERR_CONNECTION_REFUSED</dd>'), shown);
assert(!shown.includes('<dt>0</dt>'), shown);
client.renderFailure({ detail: '<img src=x onerror=alert(1)>' });
assert(elements.get('failure-detail').innerHTML.includes('&lt;img'));
assert(!elements.get('failure-detail').innerHTML.includes('<img'));
client.renderFailure({ detail: { score: 42, '기술 정보': 'trace' } });
assert(elements.get('failure-detail').innerHTML.includes('<dt>score</dt><dd>42</dd>'));
assert.strictEqual(elements.get('failure-tech-body').textContent, 'trace');
console.log('failure text detail tests passed');
