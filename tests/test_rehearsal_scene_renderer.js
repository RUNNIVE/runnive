// SPDX-FileCopyrightText: 2026 ORNel
// SPDX-License-Identifier: GPL-3.0-only
const test = require('node:test');
const assert = require('node:assert/strict');
const source = require('node:fs').readFileSync(require.resolve('../frontend/rehearsal_workspace.js'),'utf8');
test('structured scenes use inert text without a live page',()=>{
    const {renderScene} = require('../frontend/rehearsal_workspace.js');
    const host = {items:[], replaceChildren(){this.items=[]}, append(n){this.items.push(n)},
        ownerDocument:{createElement(tag){assert.equal(tag,'span');return {style:{},dataset:{}};}}};
    const label = '<img src=x onerror="alert(1)">';
    renderScene(host,[{role:'button',rect:[1,2,40,30],label},{role:'link',rect:[60,4,80,30],label}]);
    assert.deepEqual(host.items.map(x=>x.textContent),[label,label]);
    assert.equal(host.items[0].dataset.role,'button');
    assert.throws(()=>renderScene(host,[{role:'script',rect:[0,0,10,10],label}]));
    assert.doesNotMatch(source,/innerHTML|\.submit\(|window\.open\(|navigator\.clipboard/);
});
