// SPDX-FileCopyrightText: 2026 ORNel
// SPDX-License-Identifier: GPL-3.0-only
const test = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const file = name => fs.readFileSync(require.resolve('../frontend/' + name), 'utf8');
const {timeline, replay, scopeOptions, editPayload, canRetry} = require('../frontend/rehearsal_workspace.js');
const result = {
    id:'run', starts:[0,1], first:0, initial_state:{window:'browser', cells:{B4:'', B5:'keep'}, page:'idle', writes:{}},
    outcome:{trace:[
        {kind:'cursor', virtual_ms:0, details:{index:0}},
        {kind:'query', virtual_ms:0, details:{}},
        {kind:'cursor', virtual_ms:40, details:{index:1}},
        {kind:'response_ready', virtual_ms:340, details:{}},
    ]},
};
test('letterboxing and duplicate labels do not choose a target automatically', () => {
    const {videoBox, matchingTargets} = require('../frontend/rehearsal_workspace.js');
    assert.deepEqual(videoBox(200,100,{left:5,top:10,width:200,height:200}),[5,60,205,160]);
    assert.throws(()=>videoBox(0,0,{}));
    const targets = [{label:'OK',rect:[1,2,3,4]},{label:'OK',rect:[8,9,10,11]}];
    assert.deepEqual(matchingTargets(targets,'OK'),targets);
    assert.deepEqual(matchingTargets(targets,''),[]);
});
test('test_original_and_virtual_times_do_not_overwrite_each_other', () => {
    const rows = timeline([{duration_us:42000, original_ms:711}, {kind:'wait_ready',duration_us:3000000}, {}]);
    assert.equal(rows[0].original_ms,711);
    assert.equal(rows[1].edited_ms,42);
    assert.equal(rows[2].edited_ms,null);
    assert.equal(replay(result, 3).time,340);
    assert.equal(rows[1].edited_ms,42);
});
test('test_playback_does_not_enqueue_new_run', () => {
    const original = JSON.stringify(result);
    assert.equal(replay(result, 3).page, 'ready');
    assert.equal(replay(result, 1).page, 'loading');
    assert.equal(replay(result, 2).index, 1);
    assert.equal(JSON.stringify(result), original);
    assert.ok(canRetry(result,1,2,3));
    assert.ok(!canRetry(result,2,2,3));
    assert.ok(!canRetry({...result,compatible:false},1,1,3));
});
test('test_open_from_split_action_or_no_video', () => {
    const actions = {a:{type:'record'}, split:{type:'multi'}, click:{type:'single'}};
    const opts = scopeOptions({actions,cycles:[{actions:[{action_id:'split'}]}]});
    assert.deepEqual(opts.map(x=>x.scope), [{cycle:0},{action:'a'},{action:'split'},{action:'click'}]);
});
test('test_legacy_live_settings_do_not_apply_to_rehearsal', () => {
    assert.doesNotMatch(file('rehearsal_workspace.js'),/startEngine|web_in_app|rehearsal-web|toggle_run/);
    assert.match(file('index.html'),/api.startEngine\(true\)/);
});
test('test_legacy_edit_and_rehearsal_work_without_video', () => {
    const main = file('main.js');
    assert.match(main,/async saveActionEdit/);
    assert.match(main,/startEngine\(dryRun = false/);
    const action = {type:'record',coords:[[1,2],[3,4]],buttons:['left','left'],intervals:[1,2]};
    const body = editPayload(action,0,[7,8],300,1);
    assert.deepEqual(body.coords,[[3,4],[7,8]]);
    assert.deepEqual(body.original_slots,[1,0]);
    assert.deepEqual(body.intervals,[2,300]);
    assert.deepEqual(body.interval_units,['s','ms']);
    assert.deepEqual(action.coords,[[1,2],[3,4]]);
    assert.throws(()=>editPayload(action,1,[1,1],-1,0));
    action.click_snap_slots = ['a','b'];
    assert.deepStrictEqual(editPayload(action,0,[1,2],100,1).click_snap_slots,['b','a']);
    // 옮긴 클릭은 옛 그림을 끊는다 - 그대로 두면 재생이 옛 자리를 찾아 누른다.
    assert.deepStrictEqual(editPayload(action,0,[7,8],100,1).click_snap_slots,['b',null]);
});
test('test_missing_scene_never_starts_live_rehearsal', () => {
    assert.ok(!canRetry(null,0,1,2));
    assert.ok(!canRetry({...result,missing:true},0,1,2));
    for (const name of ['rehearsal_workspace.js','rehearsal_data.js']) {
        assert.doesNotMatch(file(name),/startEngine|engine\/start|\/browser\/|runs\/preview/);
    }
});
