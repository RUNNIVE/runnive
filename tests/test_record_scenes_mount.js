// SPDX-FileCopyrightText: 2026 ORNel
// SPDX-License-Identifier: GPL-3.0-only
// 장면 칸이 아직 불러오는 중일 때 편집기가 선택을 바꾸면(follow) 편집 창 열기가 통째로 실패했다
// (2026-12-19 실사용 시험: '액션 편집 창을 여는 중 문제가 생겼습니다'). 불러오는 중에는 조용히 넘어가야 한다.
const assert = require('node:assert/strict');
const noop = () => {};
global.window = { ornelSessionProtocols: () => ['p'], addEventListener: noop };
global.requestAnimationFrame = noop;   // 페이지 준비가 끝나지 않은 상태로 멈춰 둔다
global.fetch = () => new Promise(noop);
global.document = {
    addEventListener: noop,
    getElementById: () => ({ isConnected: true, replaceChildren: noop }),
};
require('../frontend/record_scenes.js');
const scenes = window.RecordScenes;
scenes.mount('scene-editor', { action: 'a1', seq: 1 }, null, null);
assert.doesNotThrow(() => scenes.follow('scene-editor'));
assert.doesNotThrow(() => scenes.follow('없는-칸'));
console.log('ok');
