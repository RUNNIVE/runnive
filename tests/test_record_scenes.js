// SPDX-FileCopyrightText: 2026 ORNel
// SPDX-License-Identifier: GPL-3.0-only
const assert = require('node:assert/strict');
global.window = {};
require('../frontend/record_scenes.js');
const { nearest, focus } = window.RecordScenes;
assert.equal(nearest([0, 800, 820, 1800], 815), 1);
assert.equal(nearest([0, 800, 820, 1800], 1800), 3);
assert.equal(focus({ rows: [{indices:[0]}, {indices:[2,3]}], anchor:1, selected:new Set([0,2,3]) }), 2);

const {sceneClock, blockStart} = window.RecordScenes;
window.RecordReview = require('../frontend/record_review.js');
for (const kind of ['photo','video']) {
    const info = {kind,times:[0,6000,19080,23000], marks:[1,2],duration:23000};
    const clock = sceneClock(info,{events:[{t:0},{t:13.1}]});
    assert.equal(clock.label(0),'시작 전');
    assert.equal(clock.label(6000),'00:00.0');
    assert.equal(clock.label(19080),'00:13.1');
    assert.equal(clock.label(23000),'00:17.0');
    assert.equal(clock.label(20000),'00:14.0');
    assert.deepEqual(clock.ticks(info.duration),['시작 전','00:05.5','00:17.0']);
    assert.equal(clock.label(19080,13.29),'00:13.3');
    const edited = sceneClock(info,{events:[{t:0},{t:13.1}]},{original:[0,1]});
    assert.deepEqual(edited.ticks(info.duration),clock.ticks(info.duration));
    assert.equal(info.times[1],6000);
    const missing = sceneClock({...info,marks:['outside',2]},{events:[{t:0},{t:13.08}]});
    assert.equal(missing.label(6000),'00:00.0');
}
const banner = {focus(){},scrollIntoView(){}};
global.document = {querySelector:()=>banner};
assert.equal(blockStart(),true);
assert.match(banner.textContent,/닫/);
assert.equal(blockStart(true),true);
assert.match(banner.textContent,/예약/);
document.querySelector=()=>null;
assert.equal(blockStart(),false);
