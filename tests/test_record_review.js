// SPDX-FileCopyrightText: 2026 ORNel
// SPDX-License-Identifier: GPL-3.0-only
// 녹화 검토의 "보여 주는 단위"(frontend/record_review.js)가 원본을 잃지 않고 묶는가.
//
// 짧은 웹 작업 녹화도 원본 이벤트가 100개를 넘는다(이동 수십 개, 휠 한 칸마다 하나).
// 화면은 그것을 행동 몇 개로 묶어 보여 주되, 제외·선택·편집은 전부 원본 번호로 해야 한다 -
// 묶음 때문에 이벤트 하나라도 빠지거나 두 번 세지면 저장되는 녹화가 달라진다.
const assert = require('assert');
const R = require('../frontend/record_review.js');

// 실제 녹화와 같은 모양(/api/record/pending이 주는 것)으로 약 15초짜리 웹 작업을 만든다.
function webSession() {
    const raw = [];
    let t = 0;
    const add = (type, extra = {}) => { raw.push({ index: raw.length, type, t: +t.toFixed(3), duration_ms: 0, ...extra }); };
    for (let k = 0; k < 30; k += 1) { add('move', { x: 400 + k * 20, y: 300 + k * 5 }); t += 0.05; }
    add('left', { x: 1000, y: 450, duration_ms: 90 }); t += 0.6;
    for (let k = 0; k < 12; k += 1) { add('scroll_down', { x: 1000, y: 450, duration_ms: 100 }); t += 0.08; }
    t += 2.4;                                    // 읽느라 쉼
    for (let k = 0; k < 25; k += 1) { add('move', { x: 1000 - k * 10, y: 450 + k * 4 }); t += 0.04; }
    for (let k = 0; k < 6; k += 1) { add('scroll_up', { x: 760, y: 550, duration_ms: 100 }); t += 0.08; }
    add('double', { x: 760, y: 560, duration_ms: 60 }); t += 0.5;
    for (const ch of 'hello') { add('key_tap', { key: ch, x: 760, y: 560 }); t += 0.12; }
    add('key_tap', { key: 'space', x: 760, y: 560 }); t += 0.12;
    for (const ch of 'world') { add('key_tap', { key: ch, x: 760, y: 560 }); t += 0.12; }
    add('key_tap', { key: 'enter', x: 760, y: 560 }); t += 0.4;
    add('key_down', { key: 'ctrl', x: 760, y: 560 }); t += 0.05;
    add('key_tap', { key: 'c', x: 760, y: 560 }); t += 0.05;
    add('key_up', { key: 'ctrl', x: 760, y: 560 }); t += 0.3;
    for (let k = 0; k < 20; k += 1) { add('move', { x: 700 + k * 3, y: 600 }); t += 0.05; }
    add('drag', { x: 760, y: 600, end_x: 900, end_y: 640, duration_ms: 400, path: [[760, 600], [820, 620], [900, 640]] }); t += 0.8;
    add('right', { x: 900, y: 640, duration_ms: 80 });
    return raw;
}

function testGroupsCoverEveryEventExactlyOnce() {
    const events = R.eventsFromPending(webSession());
    assert(events.length >= 100, `시험 녹화가 100개 미만입니다: ${events.length}`);
    const groups = R.groupEvents(events);
    const seen = groups.flatMap(g => g.indices);
    assert.deepStrictEqual(seen, events.map(ev => ev.i), '묶음이 원본 순서를 그대로, 빠짐·중복 없이 덮어야 합니다');
    assert(groups.length <= 15, `묶음이 너무 많습니다(${groups.length}) - 사용자가 다시 압도됩니다`);

    const kinds = groups.map(g => `${g.kind}:${g.count}`);
    assert.deepStrictEqual(kinds, [
        'move:30', 'click:1', 'scroll:12', 'move:25', 'scroll:6', 'click:1', 'text:11', 'key:1',
        'shortcut:3', 'move:20', 'drag:1', 'click:1',
    ]);
    const byKind = k => groups.filter(g => g.kind === k);
    assert.strictEqual(byKind('scroll')[0].label, '아래로 스크롤');
    assert.strictEqual(byKind('scroll')[0].meta, '×12');
    assert.strictEqual(byKind('scroll')[1].label, '위로 스크롤');
    assert.strictEqual(byKind('text')[0].text, 'hello world');
    assert.strictEqual(byKind('shortcut')[0].label, 'Ctrl+C');
    assert.strictEqual(byKind('move')[0].label, '마우스 이동 경로');
    assert.strictEqual(groups[5].label, '더블클릭');

    // 2.4초 쉰 곳에서 장면이 나뉘고, 목록에 쉼 표시가 들어간다.
    assert(groups[3].gapBefore >= 2, '읽느라 쉰 시간이 묶음에 기록되지 않았습니다');
    assert.strictEqual(groups[3].segment, 1);
    const rows = R.buildRows(events, groups, { view: 'grouped' });
    assert.strictEqual(rows.filter(r => r.type === 'gap').length, 1);

    const sum = R.summarize(events, groups, new Set([0, 1, 2]));
    assert.strictEqual(sum.headline, `${events.length}개 원본 이벤트 → ${groups.length}개 행동`);
    assert.strictEqual(sum.countsText, '클릭 3 · 드래그 1 · 스크롤 2 · 이동 3 · 키보드 3');
    assert.strictEqual(sum.included, events.length - 3);
    assert.strictEqual(sum.excluded, 3);
}

function testIdleGapSplitsSameKindRuns() {
    // 같은 방향 휠이라도 3초 쉬었다 다시 굴렸으면 다른 행동이다.
    const raw = [
        { index: 0, type: 'scroll_down', x: 1, y: 1, t: 0 },
        { index: 1, type: 'scroll_down', x: 1, y: 1, t: 0.1 },
        { index: 2, type: 'scroll_down', x: 1, y: 1, t: 3.2 },
    ];
    const groups = R.groupEvents(R.eventsFromPending(raw));
    assert.deepStrictEqual(groups.map(g => g.count), [2, 1]);
}

function testShiftClickIsNotFoldedIntoAShortcut() {
    // Shift를 누른 채 클릭한 녹화는 키와 마우스를 함께 봐야 한다 - 단축키로 접으면 클릭이 숨는다.
    const raw = [
        { index: 0, type: 'key_down', key: 'shift', t: 0 },
        { index: 1, type: 'left', x: 5, y: 5, t: 0.1, duration_ms: 50 },
        { index: 2, type: 'key_up', key: 'shift', t: 0.3 },
    ];
    const groups = R.groupEvents(R.eventsFromPending(raw));
    assert.deepStrictEqual(groups.map(g => g.kind), ['key', 'click', 'key']);
}

function testSelectionIsByRawIndexAcrossViews() {
    const events = R.eventsFromPending(webSession());
    const groups = R.groupEvents(events);
    const rows = R.buildRows(events, groups, { view: 'grouped' });
    const pick = rows.filter(r => r.indices);
    // 묶음 한 줄을 고르면 그 안의 원본이 전부 골라진다.
    let st = R.applySelection({ selected: new Set(), anchor: null }, rows, 0, {});
    assert.strictEqual(st.selected.size, 30);
    // Shift로 3번째 줄까지 = 이동 30 + 클릭 1 + 스크롤 12
    st = R.applySelection(st, rows, 2, { shift: true });
    assert.strictEqual(st.selected.size, 43);
    // Ctrl로 가운데 클릭만 빼기
    st = R.applySelection(st, rows, 1, { ctrl: true });
    assert.strictEqual(st.selected.size, 42);
    assert(!st.selected.has(pick[1].indices[0]));
    // 원본 보기로 바꿔도 같은 번호가 골라져 있다 - 줄이 아니라 원본 번호로 기억하므로.
    const raw = R.buildRows(events, groups, { view: 'raw' });
    const selectedRaw = raw.filter(r => r.indices && r.indices.every(i => st.selected.has(i))).length;
    assert.strictEqual(selectedRaw, 42);
    // 같은 유형 고르기
    assert.strictEqual(R.indicesOfCategory(events, 'move').length, 75);
    assert.strictEqual(R.indicesOfCategory(events, 'scroll').length, 18);
}

function testMarkersStayReadable() {
    const events = R.eventsFromPending(webSession());
    const groups = R.groupEvents(events);
    // 기본(중요 행동): 이동은 경로 3줄, 휠은 자리마다 하나, 키보드는 표시 없음, 번호는 없음.
    const shapes = R.buildMarkers(events, groups, { mode: 'important' });
    const count = k => shapes.filter(s => s.kind === k).length;
    assert.strictEqual(count('path'), 3);
    assert.strictEqual(count('dot'), 0, '중요 행동 보기에서 이동 점을 하나하나 캡처하면 안 됩니다');
    assert.strictEqual(count('scroll'), 2);
    assert.strictEqual(count('click'), 3);
    assert.strictEqual(count('drag'), 1);
    assert(shapes.length <= 12, `표시가 ${shapes.length}개 - 100개 녹화에서도 읽을 수 있어야 합니다`);
    assert(shapes.every(s => !s.number), '아무것도 선택하지 않았는데 번호가 붙었습니다');
    assert.strictEqual(shapes.find(s => s.kind === 'scroll').count, 12);
    assert(shapes.find(s => s.kind === 'click' && s.double), '더블클릭이 클릭과 구분되지 않습니다');

    // 하나를 고르면 그것만 강조되고 번호가 붙고, 나머지는 흐려진다.
    const click = groups.find(g => g.kind === 'click');
    const sel = R.buildMarkers(events, groups, { mode: 'important', selected: new Set(click.indices) });
    const hit = sel.filter(s => s.emphasis === 'selected');
    assert.strictEqual(hit.length, 1);
    assert.strictEqual(hit[0].number, String(click.first + 1));
    assert(sel.filter(s => s !== hit[0]).every(s => s.emphasis === 'dim'));
    assert.strictEqual(sel[sel.length - 1], hit[0], '선택한 표시가 맨 위에 그려져야 가려지지 않습니다');

    // "고른 것만"은 고른 것만.
    assert.strictEqual(R.buildMarkers(events, groups, { mode: 'selected', selected: new Set(click.indices) }).length, 1);
    // "전체"는 이동 점까지 전부.
    assert.strictEqual(R.buildMarkers(events, groups, { mode: 'all' }).filter(s => s.kind === 'dot').length, 75);

    // 실제 화면 표시로 보낼 때: 눌러 고를 수 있는 번호는 경로가 아닌 표시만.
    const payload = R.overlayPayload(shapes);
    assert.strictEqual(payload.shapes.length, shapes.length);
    assert(!payload.interactive.includes(groups[0].first), '이동 경로는 눌러 이동하는 점이 아닙니다');
    assert(payload.interactive.includes(click.first));

    const svg = R.markerSvg(shapes, R.markerBounds(events, {}), { pxWidth: 320 });
    assert((svg.match(/data-index=/g) || []).length === shapes.length);
}

function testActionTimelineKeepsStoredUnits() {
    // 저장된 화면 녹화는 대기시간을 '초'(옛 표기)로 들고 있다. 시각을 되살릴 때 초로 읽어야 한다.
    const action = {
        type: 'record',
        coords: [[1, 1], [2, 2], [3, 3], [4, 4]],
        buttons: ['left', 'drag', 'drag_end', 'move'],
        intervals: [0.5, 0.0, 250, 1],
        interval_units: ['초', '초', 'ms', 's'],
        durations: [100, 400, 0, 0],
        keys: ['', '', '', ''],
        paths: [null, [[2, 2], [3, 3]], null, null],
    };
    const events = R.eventsFromAction(action);
    assert.strictEqual(events[0].t, 0);
    assert(Math.abs(events[1].t - 0.6) < 1e-9, `클릭 누름 0.1초 + 대기 0.5초 = 0.6초여야 합니다: ${events[1].t}`);
    assert(Math.abs(events[2].t - 1.0) < 1e-9, '드래그 0.4초 뒤에 끝점');
    assert(Math.abs(events[3].t - 1.25) < 1e-9, '250ms는 0.25초');
    assert.strictEqual(events[1].ex, 3, '드래그 시작에서 끝점을 알 수 있어야 합니다');
    const groups = R.groupEvents(events);
    assert.deepStrictEqual(groups.map(g => g.kind), ['click', 'drag', 'move']);
    assert.deepStrictEqual(groups[1].indices, [1, 2], '드래그 시작과 끝은 한 행동입니다');
    assert.strictEqual(R.unitChoice('초'), 's');
    assert.strictEqual(R.unitChoice('밀리초'), 'ms');
}

function testSmallMovesDoNotSplitScrollOrTyping() {
    // 휠을 굴리다 손이 살짝 움직이거나, 타이핑 중 마우스가 조금 밀린 것은 같은 행동이다.
    const ev = (type, t, extra = {}) => ({ type, t, x: 500, y: 500, duration_ms: 0, ...extra });
    const idx = list => list.map((e, i) => ({ index: i, ...e }));
    const scrollRun = idx([
        ev('scroll_down', 0), ev('scroll_down', 0.1), ev('scroll_down', 0.2),
        ev('move', 0.25, { x: 506, y: 503 }), ev('move', 0.3, { x: 512, y: 505 }),
        ev('scroll_down', 0.35), ev('scroll_down', 0.45), ev('scroll_down', 0.55),
    ]);
    let groups = R.groupEvents(R.eventsFromPending(scrollRun));
    assert.strictEqual(groups.length, 1, '스크롤 사이의 작은 이동이 스크롤을 둘로 끊었습니다');
    assert.strictEqual(groups[0].scrolls, 6);
    assert.strictEqual(groups[0].meta, '×6 · 사이 이동 2');
    assert.deepStrictEqual(groups[0].indices, [0, 1, 2, 3, 4, 5, 6, 7], '흡수해도 원본 번호는 전부 그대로 남아야 합니다');
    const shape = R.buildMarkers(R.eventsFromPending(scrollRun), groups).find(s => s.kind === 'scroll');
    assert.strictEqual(shape.count, 6, '위치 보기의 ×N은 스크롤 횟수만 셉니다');

    // 경계는 그대로: 멀리 간 이동 / 반대 방향 / 사이의 클릭 / 긴 쉼
    const split = (mid, after = ev('scroll_down', 0.6)) => R.groupEvents(R.eventsFromPending(idx([
        ev('scroll_down', 0), ev('scroll_down', 0.1), ...mid, after]))).length;
    assert.strictEqual(split([ev('move', 0.3, { x: 700, y: 700 })]), 3, '멀리 간 이동까지 스크롤로 삼켰습니다');
    assert.strictEqual(split([ev('move', 0.3, { x: 505, y: 500 })], ev('scroll_up', 0.6)), 3, '반대 방향 스크롤을 병합했습니다');
    assert.strictEqual(split([ev('left', 0.3, { duration_ms: 50 })]), 3, '클릭을 넘어 스크롤을 병합했습니다');
    assert.strictEqual(split([ev('move', 0.3, { x: 505, y: 500 })], ev('scroll_down', 2.5)), 3, '긴 쉼을 넘어 병합했습니다');
    // 이동으로 끝나면(뒤에 스크롤이 안 오면) 흡수하지 않는다 - 스크롤 뒤 커서를 옮긴 것일 수 있다.
    assert.strictEqual(R.groupEvents(R.eventsFromPending(idx([ev('scroll_down', 0), ev('move', 0.1, { x: 505, y: 500 })]))).length, 2);

    const typing = idx([
        ev('key_tap', 0, { key: 'a' }), ev('key_tap', 0.1, { key: 'b' }),
        ev('move', 0.15, { x: 503, y: 501 }),
        ev('key_tap', 0.2, { key: 'c' }), ev('key_tap', 0.3, { key: 'd' }),
    ]);
    groups = R.groupEvents(R.eventsFromPending(typing));
    assert.strictEqual(groups.length, 1, '타이핑 사이의 작은 이동이 입력을 끊었습니다');
    assert.strictEqual(groups[0].text, 'abcd');
    assert.strictEqual(groups[0].meta, '4글자 · 사이 이동 1');
}

function testPairsMoveTogether() {
    // Ctrl을 누른 채 클릭: 누름·뗌 사이에 클릭이 있어 따로 보이지만, 한쪽만 빼면 안 된다.
    const raw = [
        { index: 0, type: 'key_down', key: 'ctrl', t: 0 },
        { index: 1, type: 'left', x: 5, y: 5, t: 0.1, duration_ms: 50 },
        { index: 2, type: 'key_up', key: 'ctrl', t: 0.3 },
        { index: 3, type: 'key_down', key: 'ctrl', t: 1 },
        { index: 4, type: 'key_up', key: 'ctrl', t: 1.1 },
    ];
    const events = R.eventsFromPending(raw);
    assert.deepStrictEqual([...R.withPairs(events, [2])].sort(), [0, 2]);
    assert.deepStrictEqual([...R.withPairs(events, [3])].sort(), [3, 4], '두 번째 누름은 두 번째 뗌과 짝입니다');
    assert.deepStrictEqual([...R.withPairs(events, [1])], [1]);
    const drag = R.eventsFromAction({ coords: [[1, 1], [2, 2], [3, 3]], buttons: ['left', 'drag', 'drag_end'] });
    assert.deepStrictEqual([...R.withPairs(drag, [2])].sort(), [1, 2]);
}

function testSelectionSaysBothUnits() {
    const text = (view, selected) => R.ReviewView.prototype.selectionText.call({
        view, selected: new Set(selected), groups: [{ indices: [10, 11] }, { indices: [12] }],
    });
    assert.strictEqual(text('grouped', [10, 11]), '1개 행동 · 원본 이벤트 2개 선택');
    assert.strictEqual(text('grouped', [10, 11, 12]), '2개 행동 · 원본 이벤트 3개 선택');
    assert.strictEqual(text('raw', [10, 11]), '원본 이벤트 2개 선택');
    assert.strictEqual(text('grouped', []), '선택 없음');
}

function testImportantModeKeepsMovementFaint() {
    const events = R.eventsFromPending(webSession());
    const groups = R.groupEvents(events);
    const paths = R.buildMarkers(events, groups, { mode: 'important' }).filter(s => s.kind === 'path');
    assert(paths.length && paths.every(s => s.faint), '중요 행동 보기에서 단순 이동이 클릭만큼 진하게 보입니다');
    assert(R.buildMarkers(events, groups, { mode: 'all' }).filter(s => s.kind === 'path').every(s => !s.faint),
        '전체 보기에서는 이동도 제대로 보여야 합니다');
    assert(R.markerSvg(R.buildMarkers(events, groups, {}), R.markerBounds(events, {})).includes('is-faint'));
}

function testKeyTapHoldCountsInTimeline() {
    // 재생은 키 탭을 누른 시간만큼 누르고 있다가 뗀다. 다음까지의 대기는 뗀 뒤부터다.
    const events = R.eventsFromAction({
        coords: [[0, 0], [0, 0]], buttons: ['key_tap', 'key_tap'], keys: ['a', 'b'],
        durations: [80, 80], intervals: [0.12, 1], interval_units: ['s', 's'],
    });
    assert(Math.abs(events[1].t - 0.2) < 1e-9, `키 탭 0.08초 + 대기 0.12초 = 0.2초여야 합니다: ${events[1].t}`);
}

function testHangulTypingIsReadable() {
    // 실측: 한/영 키 → d k s s u d → 한/영 키. 훅은 글쇠를 적으므로 "안녕"이 dkssud로 남는다.
    const keys = ['ime hangul mode', 'd', 'k', 's', 's', 'u', 'd', 'ime hangul mode'];
    const raw = keys.map((key, i) => ({ index: i, type: 'key_tap', key, t: i * 0.1 }));
    const groups = R.groupEvents(R.eventsFromPending(raw));
    assert.deepStrictEqual(groups.map(g => g.label), ['한/영 키', '“dkssud” 입력', '한/영 키']);
    assert.strictEqual(groups[1].hangul, '안녕');
    assert(groups[1].meta.includes('한글이면 “안녕”'));
    // 한/영 키가 없었으면 영어로 친 것으로 두고 추측하지 않는다.
    const plain = R.groupEvents(R.eventsFromPending(keys.slice(1, 7).map((key, i) => ({ index: i, type: 'key_tap', key, t: i * 0.1 }))));
    assert.strictEqual(plain[0].hangul, undefined);
    assert.strictEqual(R.dubeolsikToHangul('dkssudgktpdy'), '안녕하세요');
    assert.strictEqual(R.dubeolsikToHangul('rkqt'), '값');
}

function testToolbarChipsAndColumnHeader() {
    // 종류별 선택은 통계 글자가 아니라 누르는 칩이어야 하고, 지금 고른 종류가 눌려 보여야 한다.
    const events = R.eventsFromPending(webSession());
    const groups = R.groupEvents(events);
    const toolbar = { innerHTML: '' };
    const list = { innerHTML: '', scrollTop: 0 };
    const view = Object.assign(Object.create(R.ReviewView.prototype), {
        opts: { toolbar, list }, events, groups, view: 'grouped', expanded: new Set(),
        selected: new Set(R.indicesOfCategory(events, 'scroll')),
    });
    view.renderToolbar();
    const chips = toolbar.innerHTML.match(/<button type="button" class="rec-kind-chip[^>]*>/g) || [];
    assert.strictEqual(chips.length, 5, '종류마다 누르는 칩이 있어야 합니다');
    assert(chips.every(c => /data-act="pick-/.test(c)));
    const pressed = chips.filter(c => c.includes('aria-pressed="true"'));
    assert.strictEqual(pressed.length, 1);
    assert(pressed[0].includes('pick-scroll'), '스크롤만 선택한 상태가 칩에 보이지 않습니다');
    assert(toolbar.innerHTML.includes('>종류별 선택</span>'));
    assert(/<select[^>]*data-role="pick"/.test(toolbar.innerHTML), '좁은 창에서 접을 선택칸이 없습니다');
    assert(/<option value="scroll" selected>스크롤 18<\/option>/.test(toolbar.innerHTML));

    view.renderList();
    assert(list.innerHTML.startsWith('<div class="rec-colhead"'), '목록 머리가 맨 위에 없습니다');
    const head = list.innerHTML.slice(0, list.innerHTML.indexOf('</div>'));
    for (const name of ['번호', '시간', '유형', '동작', '세부']) assert(head.includes(`<span>${name}</span>`), name);
    view.view = 'raw';
    view.renderList();
    assert(list.innerHTML.startsWith('<div class="rec-colhead"'), '원본 보기에도 목록 머리가 있어야 합니다');
}

function testPathWarpKeepsShape() {
    // 굽은 경로: 시작만 옮기면 시작은 정확히 그 자리, 끝은 그대로, 중간은 거리 비율만큼.
    const pts = [[0, 0], [100, 0], [100, 100], [200, 100]];     // 길이 300, 중간 점은 1/3·2/3 지점
    const s = R.warpPath(pts, { start: [30, 60] });
    assert.deepStrictEqual(s[0], [30, 60]);
    assert.deepStrictEqual(s[3], [200, 100], '끝은 그대로여야 합니다');
    assert.deepStrictEqual(s[1], [120, 40], '1/3 지점은 시작 변화의 2/3만큼');
    assert.deepStrictEqual(s[2], [110, 120], '2/3 지점은 1/3만큼');
    const e = R.warpPath(pts, { end: [260, 40] });
    assert.deepStrictEqual(e[0], [0, 0]);
    assert.deepStrictEqual(e[3], [260, 40]);
    assert.deepStrictEqual(R.shiftPath(pts, 5, -5), [[5, -5], [105, -5], [105, 95], [205, 95]]);
    assert.strictEqual(s.length, pts.length, '원본 점 개수가 변경되면 안 됩니다(저장 형식·시각 보존)');
    const mid = R.pathMidpoint(pts);
    assert.deepStrictEqual([Math.round(mid.x), Math.round(mid.y)], [100, 50]);
    assert(Math.abs(R.endAngle(pts)) < 1e-9, '끝 방향은 오른쪽(0 rad)');
}

function testSelectedPathsShowStartEndAndDirection() {
    const events = R.eventsFromPending(webSession());
    const groups = R.groupEvents(events);
    const move = groups.find(g => g.kind === 'move');
    const drag = groups.find(g => g.kind === 'drag');
    const shapes = R.buildMarkers(events, groups, { mode: 'important', selected: new Set([...move.indices, ...drag.indices]) });
    const path = shapes.find(s => s.kind === 'path' && s.group === move.id);
    const dragShape = shapes.find(s => s.kind === 'drag');
    assert(path.ends && dragShape.ends, '선택한 경로에 시작·끝 표시가 없습니다');
    const svg = R.markerSvg(shapes, R.markerBounds(events, {}), { pxWidth: 320 });
    assert((svg.match(/>시작</g) || []).length === 2 && (svg.match(/>끝</g) || []).length === 2,
        '이동·드래그 모두 "시작"·"끝" 텍스트로 구분돼야 합니다(색만으로 구분 금지)');
    assert(svg.includes('rm-start') && svg.includes('rm-finish'), '시작(원)과 끝(네모)은 모양도 달라야 합니다');
    assert((svg.match(/rm-arrow/g) || []).length >= 4, '모든 경로에 방향 화살표가 있어야 합니다');
    // 고르지 않은 경로도 끝 화살촉으로 방향은 보인다.
    const plain = R.markerSvg(R.buildMarkers(events, groups, {}), R.markerBounds(events, {}));
    assert(plain.includes('rm-arrow') && !plain.includes('>시작<'));

    // 실제 화면: 시작·끝·전체 이동 손잡이. 전체 이동은 원본 좌표 뒤 번호를 받는다.
    const pay = R.overlayPayload(shapes, { pointBase: 500 });
    const roles = pay.shapes.filter(s => s.kind === 'handle').map(s => `${s.path}:${s.role}:${s.index}`);
    assert(roles.includes(`path:start:${move.first}`) && roles.includes(`path:end:${move.last}`));
    assert(roles.includes('path:whole:500') && roles.includes('drag:whole:501'));
    assert(roles.includes(`drag:start:${drag.first}`));
    assert.deepStrictEqual(pay.virtual.map(v => v.first), [move.first, drag.first]);
    assert(pay.interactive.includes(500) && pay.interactive.includes(move.first) && pay.interactive.includes(move.last));
    assert(pay.shapes.filter(s => (s.kind === 'path' || s.kind === 'drag') && s.ends).every(s => s.index === -1),
        '손잡이가 붙은 경로 자체는 끌리지 않아야 합니다(손잡이와 따로 놉니다)');
}

testGroupsCoverEveryEventExactlyOnce();
testPathWarpKeepsShape();
testSelectedPathsShowStartEndAndDirection();
testHangulTypingIsReadable();
testToolbarChipsAndColumnHeader();
testSmallMovesDoNotSplitScrollOrTyping();
testPairsMoveTogether();
testSelectionSaysBothUnits();
testImportantModeKeepsMovementFaint();
testKeyTapHoldCountsInTimeline();
testIdleGapSplitsSameKindRuns();
testShiftClickIsNotFoldedIntoAShortcut();
testSelectionIsByRawIndexAcrossViews();
testMarkersStayReadable();
testActionTimelineKeepsStoredUnits();
console.log('record-review tests passed');
