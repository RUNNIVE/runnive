// SPDX-FileCopyrightText: 2026 ORNel
// SPDX-License-Identifier: GPL-3.0-only
// 블록 모드에서 액션 블록을 지워도 라이브러리의 액션은 지우지 않는다 (frontend/blocks.js runSync)
//
// 액션은 여러 사이클이 함께 쓰는 공유 자원이다. 예전에는 캔버스에서 사라진 블록마다 action/delete를
// 불러, 블록 하나를 지우면 그 액션을 쓰던 다른 사이클의 스텝까지 사라졌다(할 일 목록 3번).
// 고급 모드에서 스텝을 빼는 것과 같게, 그 사이클에서만 빠지고 액션은 남아야 한다.
const assert = require('assert');
const fs = require('fs');
const path = require('path');

const ROOT = path.resolve(__dirname, '..');
const blocks = fs.readFileSync(path.join(ROOT, 'frontend', 'blocks.js'), 'utf8');
const html = fs.readFileSync(path.join(ROOT, 'frontend', 'index.html'), 'utf8');

assert(!/syncPost\(\s*['"]action\/delete['"]/.test(blocks),
    '블록 모드 동기화가 라이브러리 액션을 삭제하면 다른 사이클의 스텝까지 사라집니다');
// 연결(블록 → 액션)은 끊어야 한다 - 안 끊으면 지운 블록이 계속 액션을 붙잡는다.
assert(/if \(!workspace\.getBlockById\(blockId\) && !known\[actionId\]\) blockActionMap\.delete\(blockId\);/.test(blocks));
// 사이클의 스텝은 캔버스대로 다시 쓴다(여기서 블록이 빠진 스텝이 사이클에서 빠진다).
assert(blocks.includes("syncPost('cycle/steps/replace'"));
// 도움말도 같은 규칙을 말한다.
assert(html.includes('액션 블록을 삭제해도 액션은 액션 라이브러리에서 삭제되지 않습니다.'));

console.log('block delete keeps action tests passed');
