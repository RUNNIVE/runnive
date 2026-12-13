// SPDX-FileCopyrightText: 2026 ORNel
// SPDX-License-Identifier: GPL-3.0-only
const assert = require('node:assert/strict');
const { test } = require('node:test');
const review = require('../frontend/record_review.js');

test('input timeline needs only the macro arrays and shows gestures, matching key holds and delays', () => {
    assert.equal(typeof review.inputTimeline, 'function');
    const timeline = review.inputTimeline(review.eventsFromAction({
        coords: [[10, 10], [20, 20], [40, 40], [0, 0], [0, 0]],
        buttons: ['left', 'drag', 'drag_end', 'key_down', 'key_up'],
        keys: ['', '', '', 'ctrl', 'ctrl'],
        durations: [250, 500, 0, 0, 0],
        intervals: [250, 0, 0, 500, 1000],
        interval_units: ['ms', 'ms', 'ms', 'ms', 'ms'],
    }));
    assert.equal(timeline.total, 2.5, '액션에 저장된 마지막 입력 뒤의 대기도 재생됩니다');
    assert.deepEqual(
        timeline.slots.map(s => [s.i, s.start, s.end, s.waitStart, s.waitEnd]),
        [
            [0, 0, 0.25, 0.25, 0.5],
            [1, 0.5, 1, 1, 1],
            [2, 1, 1, 1, 1],
            [3, 1, 1.5, 1, 1],
            [4, 1.5, 1.5, 1.5, 2.5],
        ],
    );
});

test('the captured timeline ends with the last observed input when no following wait was recorded', () => {
    const events = review.eventsFromPending([{ index: 0, type: 'left', t: 0, duration_ms: 80 }]);
    const timeline = review.inputTimeline(events);
    assert.equal(timeline.total, 0.08);
    assert.equal(timeline.slots[0].waitEnd, 0.08);
    assert.equal(review.totalSeconds(events, { includeFinalWait: true }), 0.08);
});

test('the saved double click uses its gap without adding a fictitious hold', () => {
    const events = review.eventsFromAction({
        coords: [[1, 2], [3, 4]], buttons: ['double', 'left'],
        durations: [750, 50], intervals: [150, 100], interval_units: ['ms', 'ms'],
    });
    const milliseconds = (value) => Math.round(value * 1000);
    const timeline = review.inputTimeline(events);
    assert.equal(timeline.slots[0].end, 0);
    assert.equal(milliseconds(timeline.slots[1].start), 150);
    assert.equal(milliseconds(timeline.total), 300);
    assert.equal(milliseconds(review.playbackSeconds(events, 1)), 300);
});

for (const [name, inputMode, pathFields, duration, holdMs] of [
    ['a foreground drag without a saved path field has a 50ms minimum', 'active', {}, 40, 50],
    ['a foreground drag with an empty saved path has a 10s maximum', 'active', { paths: [[], null] }, 24_000, 10_000],
    ['a background drag with an empty saved path is instant', 'background', { paths: [[], null] }, 24_000, 0],
    ['a foreground drag with one saved path point is instant', 'active', { paths: [[[20, 20]], null] }, 24_000, 0],
]) {
    test(name, () => {
        const action = {
            coords: [[20, 20], [0, 0]], buttons: ['drag', 'drag_end'],
            durations: [duration, 0], intervals: [200, 400], interval_units: ['ms', 'ms'],
            ...pathFields,
        };
        const speed = 2;
        const timeline = review.inputTimeline(review.eventsFromAction(action, { speed, inputMode }));
        const estimate = review.playbackSeconds(review.eventsFromAction(action), speed, inputMode);
        const milliseconds = (value) => Math.round(value * 1000);
        assert.deepEqual({
            dragEnd: milliseconds(timeline.slots[0].end),
            releaseStart: milliseconds(timeline.slots[1].start),
            timeline: milliseconds(timeline.total),
            estimate: milliseconds(estimate),
        }, { dragEnd: holdMs, releaseStart: holdMs + 100, timeline: holdMs + 300, estimate: holdMs + 300 });
    });
}

test('a foreground drag with neither a path nor a release keeps its scaled hold', () => {
    const action = { coords: [[20, 20]], buttons: ['drag'], durations: [24_000], intervals: [0] };
    const speed = 2;
    const inputMode = 'active';
    const timeline = review.inputTimeline(review.eventsFromAction(action, { speed, inputMode }));
    assert.equal(timeline.slots[0].end, 12);
    assert.equal(review.playbackSeconds(review.eventsFromAction(action), speed, inputMode), 12);
});

test('captured inputs that overlap do not show an idle gap while a drag is held', () => {
    const key = { index: 0, type: 'key_tap', key: 'a', t: 0.5, duration_ms: 100 };
    const drag = { index: 1, type: 'drag', t: 0, duration_ms: 1500 };
    const click = { index: 2, type: 'left', t: 2, duration_ms: 100 };
    for (const input of [[key, drag, click], [drag, key, click]]) {
        const timeline = review.inputTimeline(review.eventsFromPending(input));
        assert.deepEqual(timeline.slots.map(slot => slot.i), input.map(event => event.index));
        const byIndex = new Map(timeline.slots.map(slot => [slot.i, slot]));
        assert.equal(timeline.untimed, 0);
        assert.equal(timeline.total, 2.1);
        assert.equal(byIndex.get(0).waitEnd, 0.6);
        assert.deepEqual([byIndex.get(1).start, byIndex.get(1).waitStart, byIndex.get(1).waitEnd], [0, 1.5, 2]);
    }
});

test('raw and grouped review lists only show idle time outside overlapping recorded inputs', () => {
    const events = review.eventsFromPending([
        { index: 0, type: 'key_tap', key: 'a', t: 0.2, duration_ms: 100 },
        { index: 1, type: 'key_tap', key: 'b', t: 2.1, duration_ms: 100 },
        { index: 2, type: 'drag', t: 0, duration_ms: 2500 },
        { index: 3, type: 'left', t: 4.2, duration_ms: 100 },
    ]);
    const groups = review.groupEvents(events);
    assert.deepEqual(groups.map(group => group.indices), [[0, 1], [2], [3]]);
    for (const view of ['raw', 'grouped']) {
        const rows = review.buildRows(events, groups, { view });
        assert.deepEqual(rows.map(row => row.indices ?? Math.round(row.gap * 1000)), view === 'raw'
            ? [[0], [1], [2], 1700, [3]]
            : [[0, 1], [2], 1700, [3]]);
    }
});

test('review lists do not claim a known idle gap across an input without a timestamp', () => {
    const events = review.eventsFromPending([
        { index: 0, type: 'left', t: 0, duration_ms: 100 },
        { index: 1, type: 'left', t: null, duration_ms: 100 },
        { index: 2, type: 'right', t: 4, duration_ms: 100 },
    ]);
    const groups = review.groupEvents(events);
    for (const view of ['raw', 'grouped']) {
        assert.deepEqual(review.buildRows(events, groups, { view }).map(row => row.indices), [[0], [1], [2]]);
    }
});

test('legacy Control spellings pair the same physical side while keeping the two sides apart', () => {
    const events = review.eventsFromPending([
        { index: 0, type: 'key_down', key: 'Ctrl', t: 0 },
        { index: 1, type: 'key_down', key: 'right ctrl', t: 0.1 },
        { index: 2, type: 'key_up', key: 'left control', t: 0.3 },
        { index: 3, type: 'key_up', key: 'right control', t: 0.5 },
    ]);
    assert.deepEqual([...review.withPairs(events, [0])], [0, 2]);
    assert.deepEqual([...review.withPairs(events, [1])], [1, 3]);
    const timeline = review.inputTimeline(events);
    assert.equal(timeline.slots[0].end, 0.3);
    assert.equal(timeline.slots[1].end, 0.5);
});

test('saved key pairs use the same browser spellings as recorded replay', () => {
    for (const [press, release] of [
        ['ArrowUp', 'up'], ['Escape', 'esc'], ['Spacebar', ' '],
        ['Meta', 'windows'], ['PageDown', 'page down'], ['HangulMode', 'hangeul'],
    ]) {
        const events = review.eventsFromAction({
            coords: [[0, 0], [0, 0]], buttons: ['key_down', 'key_up'],
            keys: [press, release], intervals: [0.5, 0],
        });
        assert.deepEqual(events.map(event => event.key), [press, release]);
        assert.deepEqual([...review.withPairs(events, [0])], [0, 1], press);
        assert.equal(review.inputTimeline(events).slots[0].end, 0.5, press);
    }
});

test('shortcut grouping recognises the same legacy modifier spellings as hold pairing', () => {
    const events = review.eventsFromPending([
        { index: 0, type: 'key_down', key: 'Control', t: 0 },
        { index: 1, type: 'key_tap', key: 'c', t: 0.1 },
        { index: 2, type: 'key_up', key: 'left control', t: 0.2 },
    ]);
    const groups = review.groupEvents(events);
    assert.deepEqual(groups.map(group => [group.kind, group.indices]), [['shortcut', [0, 1, 2]]]);
});

test('a key released by the recorder is labelled and stays paired in review', () => {
    const events = review.eventsFromPending([
        { index: 0, type: 'key_down', key: 'ctrl', t: 0.1 },
        { index: 1, type: 'key_up', key: 'ctrl', t: 0.5, synthetic_release: true },
    ]);
    const timeline = review.inputTimeline(events);
    assert.equal(timeline.slots[0].end, 0.5);
    assert.match(timeline.slots[1].label, /녹화 종료/);
    assert.deepEqual([...review.withPairs(events, [1])], [1, 0]);
});

test('automatic repeats belong to the same press until the key is released', () => {
    const events = review.eventsFromPending([
        { index: 0, type: 'key_down', key: 'a', t: 0 },
        { index: 1, type: 'key_down', key: 'a', t: 0.1 },
        { index: 2, type: 'left', t: 0.2 },
        { index: 3, type: 'key_up', key: 'a', t: 0.3 },
        { index: 4, type: 'key_down', key: 'a', t: 0.4 },
        { index: 5, type: 'key_up', key: 'a', t: 0.5 },
    ]);
    assert.deepEqual([...review.withPairs(events, [1])].sort(), [0, 1, 3]);
    assert.deepEqual([...review.withPairs(events, [3])].sort(), [0, 1, 3]);
    assert.deepEqual([...review.withPairs(events, [4])], [4, 5]);
    assert.equal(review.inputTimeline(events).slots[1].end, 0.3);
});

test('timeline does not infer a start or bridge a gap when the next timestamp is missing', () => {
    assert.equal(typeof review.inputTimeline, 'function');
    const result = review.inputTimeline([
        { i: 0, type: 'left', t: 0, end: 0.1 },
        { i: 1, type: 'left', t: null, end: null },
        { i: 2, type: 'key_up', t: 0.6, end: 0.6 },
    ]);
    assert.equal(result.untimed, 1);
    assert.equal(result.slots[0].waitEnd, 0.1);
    assert.deepEqual(result.slots.map(s => s.i), [0, 2]);
});

test('an explicit null timestamp from the pending API is absent, not time zero', () => {
    const events = review.eventsFromPending([
        { index: 0, type: 'left', t: 0, duration_ms: 100 },
        { index: 1, type: 'left', t: null, duration_ms: 200 },
        { index: 2, type: 'left', t: 1.2, duration_ms: 0 },
    ]);
    const timeline = review.inputTimeline(events);
    assert.equal(timeline.untimed, 1);
    assert.deepEqual(timeline.slots.map(slot => slot.i), [0, 2]);
    assert.equal(timeline.slots[0].waitEnd, 0.1);
});

test('legacy invalid hold and wait values use playback defaults without masking explicit zero', () => {
    const events = review.eventsFromAction({
        coords: [[10, 10], [20, 20], [30, 30]],
        durations: [null, -100, '0'],
        intervals: [null, false, 0],
        interval_units: ['ms', 'ms', 's'],
    });
    assert.deepEqual(events.map(event => [event.dur, event.interval]), [[100, 1], [100, 1], [0, 0]]);
    const timeline = review.inputTimeline(events);
    assert.equal(Math.round(timeline.slots[1].start * 1000), 101);
    assert.equal(Math.round(timeline.total * 1000), 202);
});

test('excluding an input marks it on the captured timeline without moving later events', () => {
    const body = { innerHTML: '', contains: () => false, ownerDocument: { activeElement: null } };
    const view = Object.create(review.ReviewView.prototype);
    view.opts = {
        timeline: { open: true, querySelector: () => body },
        excluded: new Set(),
        timelineKind: '기록한 입력 시각',
    };
    view.selected = new Set();
    view.events = review.eventsFromPending([
        { index: 0, type: 'left', t: 0, duration_ms: 100, label: '첫 입력' },
        { index: 1, type: 'left', t: 2, duration_ms: 100, label: '두 번째 입력' },
    ]);
    view.renderInputTimeline();
    const originalSecond = body.innerHTML.match(/<button[^>]+data-timeline-event="1"[^>]*>.*?<\/button>/)[0];
    assert.doesNotMatch(body.innerHTML, /저장 시 제외/);

    view.opts.excluded.add(0);
    view.renderInputTimeline();
    assert.match(body.innerHTML, /class="rec-time-slot is-excluded" data-timeline-event="0"[^>]*저장 시 제외/);
    assert.ok(body.innerHTML.includes(originalSecond));

    view.opts.excluded.clear();
    view.renderInputTimeline();
    assert.doesNotMatch(body.innerHTML, /저장 시 제외/);
});
