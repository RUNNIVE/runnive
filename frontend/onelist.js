// SPDX-FileCopyrightText: 2026 ORNel
// SPDX-License-Identifier: GPL-3.0-only
(function (root, factory) {
    const RM = (typeof module === 'object' && module.exports) ? require('./flowchart.js') : root.OrnelFlowchart;
    const api = factory(RM);
    if (typeof module === 'object' && module.exports) module.exports = api;
    else root.OrnelOneList = api;
})(typeof globalThis !== 'undefined' ? globalThis : this, function (RM) {
    'use strict';

    // ====================================================================
    // 한 목록 (구조 정리 B, 1단계 - 보기만)
    //
    // 홈에서 매크로 **전체**를 위에서 아래로 한 목록으로 보여 준다: 맨 위 전체 반복, 기다리기, 동작,
    // '창 안에서' 사이클, '이 부분 반복' 사이클. 저장 모양은 그대로다 - 목록의 테두리 하나 = 사이클 하나,
    // 창 안에서 = 사이클 창 바인딩, 이 부분 반복 = 전체 실행 줄의 반복(× 사이클 속성 반복), 맨 위 = 전체 반복.
    //
    // 순서·실행 여부는 새로 계산하지 않고 실행 지도(flowchart.js buildRunMap)의 것을 그대로 받는다 -
    // 그쪽이 엔진과 맞는지는 tests/test_run_map_parity.py가, 이 목록 전체가 엔진과 맞는지는
    // tests/test_one_list_parity.py가 진짜 _macro_loop를 돌려 맞댄다. 같은 뜻을 두 곳에서 따로 세면 갈라진다.
    //
    // 한 목록으로 **못 그리는** 매크로(같은 사이클이 두 군데서 돈다, 사이클이 사용자 지정 순서로 돈다)는
    // 틀리게 그리지 않고 drawable=false와 까닭을 돌려준다 - 화면은 '고급 보기에서 편집'으로 안내한다.
    // buildOneList는 DOM을 모르는 순수 함수라 노드에서 시험한다.
    // ====================================================================

    function esc(value) {
        return String(value == null ? '' : value).replace(/[&<>"']/g, ch => (
            { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[ch]));
    }

    /** 그냥 기다렸다가 다음으로 넘어가는 줄인가(시간 제한·다른 동작 없음, 조건 분기 아님). */
    const isPlainWait = t => !!t && !t.check_once && (t.after_trigger || 'resume') === 'resume' && !(Number(t.timeout || 0) > 0)
        && !t.remote_alert_on_trigger;

    const asArray = v => (Array.isArray(v) ? v : (v && typeof v === 'object' ? Object.values(v) : []));
    const MARKERS = new Set(['trigger_end', 'record_group_start', 'record_group_end']);

    /** 사이클 속성의 반복(_execute_cycle_logic 안에서 도는 것). times: 횟수를 알면 그 수, 모르면 null. */
    function cycleLoopInfo(cycle, d) {
        const mode = cycle.loop_mode || 'once';
        if (mode === 'count') {
            const n = Math.ceil(d._pyFloat(cycle.loop_count === undefined ? 1 : cycle.loop_count));
            return Number.isFinite(n) && n > 1 ? { times: n, text: `${n}회` } : { times: 1, text: '' };
        }
        if (mode === 'duration') {
            return { times: null, text: `${cycle.loop_duration}${d.unitLabel(cycle.loop_duration_unit)} 동안` };
        }
        if (mode === 'for_each') return { times: null, text: `‘${cycle.for_each_var || '?'}’ 목록의 항목마다` };
        return { times: 1, text: '' };
    }

    /** 사이클 머리의 '이 부분 반복' 글. 전체 실행 줄의 반복과 사이클 속성 반복이 곱해진다. */
    function boxRepeatText(info, loop) {
        const itemTimes = info.times;                    // 전체 실행 줄이 부르는 횟수(시간 반복이면 null)
        const itemText = info.repeatText || '';          // '3회' / '10분 동안' / ''
        if (itemTimes !== null && loop.times !== null) {
            const total = itemTimes * loop.times;
            return total > 1 ? `${total}회` : '';
        }
        return [itemText, loop.text].filter(Boolean).join(' × ');
    }

    function stepRows(ci, steps, s, d) {
        const cycle = asArray(s.cycles)[ci];
        const raw = asArray(cycle && cycle.actions);
        const shownNo = d.stepDisplayNumbers(raw);
        const executed = new Map(steps.rows.map(r => [r.rawIndex, r]));
        const skipped = new Map(steps.skipped.map(r => [r.rawIndex, r]));
        const rows = [];
        raw.forEach((step, rawIndex) => {
            if (step && typeof step === 'object' && MARKERS.has(step.type)) return;
            const r = executed.get(rawIndex) || skipped.get(rawIndex);
            if (!r) return;
            rows.push({
                rawIndex, cycleIndex: ci, no: shownNo[rawIndex], kind: r.kind, executed: executed.has(rawIndex),
                off: !!r.off, label: d._homeOrderLabel(step, s), line2: r.kind === 'wait' ? condSub(r.cond, r.line2, d, isPlainWait(step)) : waitAfterText(step, d),
                issues: r.issues.slice(), links: r.links.slice(),
                time: executed.has(rawIndex) && r.kind === 'action' && d.actionTimeText ? d.actionTimeText('step', step, s) : '',
                condIndex: r.kind === 'wait' ? r.condIndex : null, hasCond: r.kind === 'wait' && !!r.cond,
            });
        });
        return rows;
    }

    /** 동작 줄 아래의 '⏳ 그다음 N초 기다림'. 기본(1초)보다 길게 기다리거나 무작위로 기다릴 때만 - 모든 줄에 '1초'가 붙으면
     *  읽히지 않는다. ⏳ 대기 시간 설정이 더한 시간이 여기 보인다(그 줄의 대기에 붙으므로 줄을 옮기면 함께 옮겨진다). */
    function waitAfterText(step, d) {
        if (!step || typeof step !== 'object' || !step.action_id) return '';
        const mode = step.interval_mode || 'fixed';
        if (mode === 'random') {
            const lo = d._pyFloat(step.interval_min ?? 0.5) * d._engineUnitSeconds(step.interval_min_unit);
            const hi = d._pyFloat(step.interval_max ?? 2) * d._engineUnitSeconds(step.interval_max_unit);
            return Number.isFinite(lo) && Number.isFinite(hi) && Math.max(lo, hi) > 0
                ? `⏳ 그다음 ${d._fmtSeconds(Math.max(0, Math.min(lo, hi)))}~${d._fmtSeconds(Math.max(lo, hi))} 중 무작위로 대기` : '';
        }
        if (mode !== 'fixed') return '';
        const secs = d._pyFloat(step.interval ?? 1) * d._engineUnitSeconds(step.interval_unit);
        return Number.isFinite(secs) && secs > 1 ? `⏳ 그다음 ${d._fmtSeconds(secs)} 대기` : '';
    }

    /** 줄 이름이 이미 '🔀 조건 분기: …'이라 둘째 글의 같은 머리말은 뗀다. */
    const subText = t => String(t || '').replace(/^🔀 한 번 확인: /, '');

    /** 기다리기·조건 분기·감시 줄의 둘째 글: 조건이 실제로 보는 것(예: '파일수 = 0') + 그다음 어떻게 되는지.
     *  이름만 보이면 '오류 창'이 화면의 창인지 변수인지 알 수 없었다(2026-11-14 처음 쓰는 사람 시험 5차).
     *  시간 조건이 그냥 기다렸다 넘어가는 줄은 이름('매일 09:00까지 기다리기')이 다 말하므로 비운다. */
    function condSub(cond, line2, d, plain) {
        if (!cond) return subText(line2);
        if (cond.cond_type === 'time') return plain ? '' : subText(line2);
        const what = d.conditionLibrarySummary(cond).summary;
        return [what, subText(line2)].filter(Boolean).join(' — ');
    }

    /** 사이클이 원래 순서(위에서 아래로)대로 도는가 - 사용자 지정 순서가 순서를 바꾸거나 스텝을 빼면 아니다. */
    function runsInListOrder(steps) {
        if (steps.skipped.some(r => r.kind === 'notInOrder')) return false;
        return steps.rows.every((r, i) => i === 0 || r.rawIndex > steps.rows[i - 1].rawIndex);
    }

    function makeBox(ci, steps, s, d) {
        const cycle = asArray(s.cycles)[ci] || {};
        const wb = cycle.window_binding || {};
        return {
            cycleIndex: ci, name: cycle.name || `사이클 ${ci + 1}`,
            window: wb.enabled ? String(wb.title_pattern || '').trim() || '(창 제목 없음)' : '',
            rows: stepRows(ci, steps, s, d),
        };
    }

    /** appState → 한 목록 모델. d = main.js ApiClient(관리 화면과 같은 말·같은 판정). */
    function buildOneList(state, d) {
        const s = state || {};
        const map = RM.buildRunMap(s, d);
        const cycles = asArray(s.cycles);
        const reasons = [];
        const inFlow = new Map();                // 사이클 번호 → 실행 흐름에 놓인 횟수
        map.flow.forEach(r => { if (r.kind === 'cycle' && r.cycleIndex !== null) inFlow.set(r.cycleIndex, (inFlow.get(r.cycleIndex) || 0) + 1); });

        // 못 그리는 까닭 1: 같은 사이클이 실행 흐름에 두 번 이상
        inFlow.forEach((n, ci) => {
            if (n > 1) reasons.push(`사이클 ‘${cycles[ci]?.name || `사이클 ${ci + 1}`}’을(를) 실행 순서의 ${n}곳에서 사용합니다`);
        });
        // 못 그리는 까닭 2: 트리거·감시가 실행 흐름에 있는 사이클을 또 실행
        const called = new Set();
        const seeLinks = links => links.forEach(l => { if (l.kind === 'cycle' && !l.missing && inFlow.has(l.cycleIndex)) called.add(l.cycleIndex); });
        map.flow.forEach(r => { seeLinks(r.links); if (r.steps) r.steps.rows.forEach(st => seeLinks(st.links)); });
        map.watches.forEach(w => seeLinks(w.links));
        map.outside.forEach(o => { if (o.triggered) o.steps.rows.forEach(st => seeLinks(st.links)); });
        called.forEach(ci => reasons.push(`사이클 ‘${cycles[ci]?.name || `사이클 ${ci + 1}`}’을(를) 실행 순서에서도 실행하고, 트리거에서도 따로 실행합니다`));
        // 못 그리는 까닭 3: 사용자 지정 순서로 도는 사이클
        const custom = (ci, steps) => {
            if (!runsInListOrder(steps)) reasons.push(`사이클 ‘${cycles[ci]?.name || `사이클 ${ci + 1}`}’이(가) 사용자 지정 순서(${steps.customOrder})로 실행됩니다`);
        };
        map.flow.forEach(r => { if (r.kind === 'cycle' && r.steps && r.repeatOf === null) custom(r.cycleIndex, r.steps); });
        map.outside.forEach(o => { if (o.triggered) custom(o.cycleIndex, o.steps); });

        const items = map.flow.map(r => {
            if (r.kind === 'wait') {
                return { kind: 'wait', index: r.index, check: !!r.item.check_once, skippedByEngine: !r.cond,   // 없는 조건이면 엔진이 건너뛴다
                    condIndex: r.condIndex, isTime: !!r.cond && r.cond.cond_type === 'time',
                    daily: !!r.cond && r.cond.cond_type === 'time' && r.cond.time_mode === 'daily',
                    label: d._homeOrderLabel(Object.assign({}, r.item, { cond_index: r.condIndex }), s),
                    line2: condSub(r.cond, r.line2, d, isPlainWait(r.item) && !r.links.length), issues: r.issues.slice(), links: r.links.slice() };
            }
            if (r.kind === 'cycle' && r.cycleIndex !== null && r.steps) {
                const loop = cycleLoopInfo(cycles[r.cycleIndex], d);
                const skippedByEngine = r.info.issues.length > 0;      // 엔진은 이 줄을 통째로 건너뛴다
                const box = Object.assign(makeBox(r.cycleIndex, r.steps, s, d), {
                    kind: 'box', index: r.index, issues: r.issues.slice(), skippedByEngine, placed: true,
                    times: r.info.times, cycleTimes: loop.times,
                    repeat: skippedByEngine ? '' : boxRepeatText(r.info, loop),
                    after: skippedByEngine ? '' : (r.info.afterText || ''),
                });
                return box;
            }
            return { kind: 'unknown', index: r.index, issues: r.issues.slice(),
                label: r.kind === 'cycle' ? r.info.name : '알 수 없는 항목' };
        });

        // 고치기(2단계)에 쓰는 이웃: 바로 붙어 있는 위·아래 사이클(줄이 사이클 경계를 넘고, 사이클을 합칠 때), 실행 흐름에서의 자리
        items.forEach((it, i) => {
            const prev = items[i - 1], next = items[i + 1];
            it.canUp = i > 0;
            it.canDown = i < items.length - 1;
            if (it.kind !== 'box') return;
            it.prevBox = prev && prev.kind === 'box' ? prev.cycleIndex : null;
            it.nextBox = next && next.kind === 'box' ? next.cycleIndex : null;
        });

        const side = [], unused = [];
        map.outside.forEach(o => {
            if (o.triggered) {
                side.push(Object.assign(makeBox(o.cycleIndex, o.steps, s, d), { kind: 'box', side: true, issues: [], prevBox: null, nextBox: null,
                    repeat: cycleLoopInfo(cycles[o.cycleIndex], d).text, after: '' }));
            } else {
                const n = o.steps.rows.length + o.steps.skipped.filter(r => r.kind !== 'marker').length;
                unused.push({ cycleIndex: o.cycleIndex, name: o.name, count: n });
            }
        });

        const watches = map.watches.map(w => ({ index: w.index, cond: w.cond, condIndex: w.condIndex,
            name: w.cond ? d.conditionDisplayName(w.cond, w.condIndex) : '없는 조건', line2: condSub(w.cond, w.line2, d, false), issues: w.issues.slice() }));

        const targetIndex = Number.isInteger(s.current_cycle_idx) ? s.current_cycle_idx : -1;
        // 맨 앞에서 매일(요일) 시각을 기다리는 무한 반복은 '정한 시각마다 한 번씩'이다 - '중지할 때까지 계속'만 보고
        // 메모장을 끝없이 여는 줄 알고 겁냈다(2026-11-22 처음 쓰는 사람 시험 11차 a).
        const first = items[0];
        const scheduled = !!(first && first.kind === 'wait' && first.daily && !first.check && !first.skippedByEngine);
        let short = repeatShort(s.global_settings || {}, map.repeat, d);
        if (scheduled && short === '중지할 때까지 계속') short = '지정한 시각마다 한 번씩 (중지할 때까지)';
        return {
            drawable: reasons.length === 0, reasons,
            repeat: { text: map.repeat.problem || map.repeat.text, problem: !!map.repeat.problem, short, scheduled },
            items, side, unused, watches,
            target: cycles[targetIndex] ? { cycleIndex: targetIndex, name: cycles[targetIndex].name || `사이클 ${targetIndex + 1}`,
                placed: inFlow.has(targetIndex), triggered: side.some(b => b.cycleIndex === targetIndex),
                // 새 액션을 추가할 사이클이 되풀이되는가(실행 순서 줄의 반복이든 사이클 자체의 반복이든) - 홈이 '뒤에 새 사이클'을 권한다
                repeat: items.some(it => it.kind === 'box' && it.cycleIndex === targetIndex && !!it.repeat) } : null,
            problemCount: map.problems.length,
            // 보여 줄 내용이 있는가 - 있으면 홈에서 목록을 액션 추가 단추들 위로 올린다(빈 새 매크로는 단추가 먼저)
            hasContent: reasons.length > 0 || map.watches.length > 0 || side.length > 0
                || items.some(it => it.kind !== 'box' || it.rows.length > 0),
        };
    }

    /** 맨 위 한 줄: '전체 반복: 중지할 때까지' / '3회' / '10분 동안' / '반복 없음(한 번 실행)'. */
    function repeatShort(gs, repeat, d) {
        if (repeat.problem) return '설정을 읽을 수 없음';
        const mode = gs.loop_mode == null ? 'infinite' : gs.loop_mode;
        if (mode === 'infinite') return '중지할 때까지 계속';
        if (mode === 'count') {
            const n = Math.ceil(d._pyFloat(gs.loop_count));
            return n > 1 ? `${n}회` : '없음 (한 번 실행)';
        }
        const secs = d._pyFloat(gs.loop_duration) * d._engineUnitSeconds(gs.loop_duration_unit);
        return `${d._fmtSeconds(secs)} 동안`;
    }

    /** 엔진이 도는 순서를 납작하게: 전체 반복 한 바퀴 동안 ['wait', 실행 흐름 번호] · ['step', 사이클, 스텝 원래 번호].
     *  횟수를 모르는 반복(시간·목록마다)은 한 번만 편다. 시험(test_one_list_parity.py)이 진짜 엔진 기록과 맞댄다. */
    function flatOrder(model) {
        const out = [];
        model.items.forEach(it => {
            if (it.kind === 'wait') { if (!it.skippedByEngine) out.push(['wait', it.index]); return; }
            if (it.kind !== 'box' || it.skippedByEngine) return;
            const times = (it.times === null ? 1 : it.times) * (it.cycleTimes === null ? 1 : it.cycleTimes);
            for (let k = 0; k < times; k++) it.rows.forEach(r => { if (r.executed) out.push(['step', it.cycleIndex, r.rawIndex]); });
        });
        return out;
    }

    // ── 글자(HTML) 만들기 ──────────────────────────────────────────────
    function issueBadge(issues) {
        if (!issues.length) return '';
        return `<span class="cond-issue" tabindex="0" title="${esc(issues.join('\n'))}" aria-label="문제: ${esc(issues.join(' '))}">⚠ 문제</span>`;
    }

    function rowHtml(r, b, k, o) {
        const cls = ['ol-row', `ol-row-${r.kind}`];
        if (r.off || !r.executed) cls.push('is-off');
        if (o && o.pick) return pickable(b) ? pickRowHtml(r, b, o.pick, cls) : lockedRowHtml(r, cls);
        const off = r.off ? '<span class="step-off-badge">꺼짐</span>' : (!r.executed ? '<span class="step-off-badge">실행 안 됨</span>' : '');
        const at = `data-ci="${r.cycleIndex}" data-raw="${r.rawIndex}"`;
        // ↑↓: 사이클 안에서는 이웃 줄과 자리를 바꾸고, 사이클의 맨 위·맨 아래 줄은 붙어 있는 옆 사이클로 넘어간다(2단계).
        const first = k === 0, last = k === b.rows.length - 1;
        const upEdge = first && b.prevBox !== null && !b.side, downEdge = last && b.nextBox !== null && !b.side;
        const up = upEdge
            ? `<button type="button" class="btn-icon" title="위 사이클의 맨 끝으로" aria-label="${r.no}번을 위 사이클로" data-ol-act="transfer" ${at} data-to="${b.prevBox}" data-end="1">↑</button>`
            : `<button type="button" class="btn-icon" title="위로" aria-label="${r.no}번 위로" ${first ? 'disabled' : ''} data-ol-act="move" ${at} data-dir="-1">↑</button>`;
        const down = downEdge
            ? `<button type="button" class="btn-icon" title="아래 사이클의 맨 앞으로" aria-label="${r.no}번을 아래 사이클로" data-ol-act="transfer" ${at} data-to="${b.nextBox}" data-end="0">↓</button>`
            : `<button type="button" class="btn-icon" title="아래로" aria-label="${r.no}번 아래로" ${last ? 'disabled' : ''} data-ol-act="move" ${at} data-dir="1">↓</button>`;
        // ✂: 이 줄부터 아래를 새 사이클로(사이클 나누기). 첫 줄에서는 나눌 것이 없다.
        const split = !first && !b.side
            ? `<button type="button" class="btn-icon ol-split" title="이 액션부터 아래를 새 사이클로 분리 — 분리한 사이클에는 반복 횟수와 ‘창 안에서’를 따로 설정할 수 있습니다" aria-label="${r.no}번부터 새 사이클로 분리" data-ol-act="split" ${at}>✂</button>` : '';
        // 🔁 이 줄만 되풀이: 알아서 이 줄을 따로 사이클로 나누고 횟수를 묻는다. '반복하려면 가위'는 떠올리기 어려웠다
        // (2026-11-15 처음 쓰는 사람 시험 6차). 기다리기·조건 분기 줄과 꺼진 줄에는 두지 않는다.
        const loop = !b.side && b.placed && r.kind !== 'wait' && r.executed
            ? `<button type="button" class="btn-icon ol-loop" title="이 줄만 반복 — 횟수를 입력하면 이 액션만 새 사이클로 분리해 반복합니다" aria-label="${r.no}번만 반복" data-ol-act="repeat-row" ${at}>🔁</button>` : '';
        const cond = r.kind === 'wait' && Number.isInteger(r.condIndex) && r.hasCond
            ? `<button type="button" class="btn btn-ghost btn-sm ol-cond" data-ol-act="edit-cond" data-cond="${r.condIndex}" title="이 항목이 확인하는 조건(시각·값 등)을 수정합니다">조건 수정</button>` : '';
        return `<li class="${cls.join(' ')}">
            <span class="step-no">${r.no}</span>
            <button type="button" class="ol-open" data-ol-act="open-step" ${at} title="이 줄 수정 — 붙여넣기·알림 액션은 수정 창을 열고, 클릭·키보드 액션은 사이클 관리 탭으로 이동합니다">
                <span class="ol-text">${esc(r.label)}</span>${r.line2 ? `<span class="ol-sub">${esc(r.line2)}</span>` : ''}
            </button>${r.time ? `<span class="act-time">${esc(r.time)}</span>` : ''}${off}${issueBadge(r.issues)}${cond}${loop}${split}${up}${down}</li>`;
    }

    /** 실행 흐름의 줄(사이클·기다리기)을 통째로 위아래로 옮기는 단추. */
    function flowMoveHtml(it, what) {
        return `<button type="button" class="btn-icon" title="${what} 위로" aria-label="${what} 위로" ${it.canUp ? '' : 'disabled'} data-ol-act="move-flow" data-index="${it.index}" data-dir="-1">▲</button>
                <button type="button" class="btn-icon" title="${what} 아래로" aria-label="${what} 아래로" ${it.canDown ? '' : 'disabled'} data-ol-act="move-flow" data-index="${it.index}" data-dir="1">▼</button>`;
    }

    function boxHtml(b, model, opts) {
        const chips = [];
        // 눌러서 바로 고친다 - 표시만 있어 사이클 관리 → 🔧 속성까지 찾아가야 했다(2026-11-23 19차 b). 고르는 중에는 표시만.
        if (b.window) chips.push(opts.pick || b.side ? `<span class="ol-chip ol-chip-window">🪟 창 안에서: ${esc(b.window)}</span>`
            : `<button type="button" class="ol-chip ol-chip-window" data-ol-act="rebind-window" data-ci="${b.cycleIndex}" title="눌러서 어느 창 안에서 할지 수정">🪟 창 안에서: ${esc(b.window)}</button>`);
        if (b.repeat) {
            chips.push(b.side ? `<span class="ol-chip ol-chip-repeat">🔁 이 부분 반복: ${esc(b.repeat)}</span>`
                : `<button type="button" class="ol-chip ol-chip-repeat" data-ol-act="edit-box" data-index="${b.index}" title="눌러서 반복·대기 수정">🔁 이 부분 반복: ${esc(b.repeat)}</button>`);
        }
        if (b.side) chips.push('<span class="ol-chip">조건 분기·감시가 실행</span>');
        if (b.skippedByEngine) chips.push('<span class="ol-chip ol-chip-warn">실행할 때 건너뜀</span>');
        const framed = !!(b.window || b.repeat || b.side || b.skippedByEngine);
        const showName = framed || opts.manyBoxes;
        const isTarget = model.target && model.target.cycleIndex === b.cycleIndex;
        const rows = b.rows.map((r, k) => rowHtml(r, b, k, opts)).join('');
        const empty = b.rows.length ? '' : '<li class="ol-empty">액션이 없습니다.</li>';
        const here = isTarget && opts.placing && !opts.pick && opts.manyBoxes ? '<li class="ol-here">새 액션 추가 위치</li>' : '';
        const merge = !b.side && b.prevBox !== null
            ? `<button type="button" class="btn btn-ghost btn-sm" data-ol-act="merge" data-ci="${b.cycleIndex}" title="이 사이클의 줄을 바로 위 사이클 끝에 붙여 한 사이클로 만듭니다(둘 다 반복·대기가 없고 같은 창일 때)">위 사이클과 병합</button>` : '';
        const head = showName && opts.pick ? `<div class="ol-box-head"><span class="ol-box-name">${esc(b.name)}</span>
                ${b.repeat ? `<span class="ol-chip ol-chip-repeat">🔁 이 부분 반복: ${esc(b.repeat)}</span>` : ''}${b.window ? `<span class="ol-chip ol-chip-window">🪟 창 안에서: ${esc(b.window)}</span>` : ''}</div>`
            : showName ? `<div class="ol-box-head">
                <button type="button" class="ol-box-name" data-ol-act="open-cycle" data-ci="${b.cycleIndex}" title="사이클 탭에서 이 사이클 열기">${esc(b.name)}</button>
                <button type="button" class="btn-icon ol-rename" data-ol-act="rename" data-ci="${b.cycleIndex}" title="이름 수정" aria-label="‘${esc(b.name)}’ 이름 수정">✏️</button>
                ${chips.join('')}${issueBadge(b.issues)}
                ${b.after ? `<span class="ol-after">${esc(b.after)}</span>` : ''}
                ${!b.side && !opts.pick ? `<span class="ol-box-tools">${merge}<button type="button" class="btn btn-ghost btn-sm ol-box-edit" data-ol-act="edit-box" data-index="${b.index}" title="이 부분을 몇 번 반복하고 얼마나 쉴지 수정합니다">반복·대기 수정</button>${b.window ? '' : `<button type="button" class="btn btn-ghost btn-sm ol-box-window" data-ol-act="edit-window" data-ci="${b.cycleIndex}" title="이 사이클의 클릭·입력을 정한 창 안에서만 하게 합니다(창을 이동해도 올바른 위치를 클릭합니다)">🪟 창 안에서</button>`}${flowMoveHtml(b, '이 사이클을')}</span>` : ''}
            </div>`
            // 사이클이 하나뿐이면 머리줄이 없어 🪟 창 안에서를 찾지 못했다(2026-11-22 12차 a - ✂ 말풍선으로 겨우 찾음). 그 단추만 작게 둔다.
            : !b.side && !opts.pick && b.rows.length ? `<div class="ol-box-solo-tools"><button type="button" class="btn btn-ghost btn-sm ol-box-window" data-ol-act="solo-window" data-ci="${b.cycleIndex}" title="이 매크로의 클릭·입력을 정한 창 안에서만 하게 합니다 — 다른 창이 앞에 와도 잘못된 위치에 입력되지 않습니다">🪟 창 안에서만 입력하게</button></div>` : '';
        return `<li class="ol-box${framed ? ' is-framed' : ''}${isTarget ? ' is-target' : ''}" data-ci="${b.cycleIndex}">${head}<ol class="ol-rows">${rows}${empty}${here}</ol></li>`;
    }

    // ── 여러 줄 묶어 되풀이(2026-11-20, 처음 쓰는 사람 시험 7차 #8) ──
    // 예전엔 ✂를 고른 줄의 위·아래에서 두 번 누른 뒤 '반복·대기 고치기'를 눌러야 했다. 이제 목록 아래 '🔁 여러 줄 묶어 되풀이'를
    // 누르고 처음 줄과 끝 줄을 고르면(사이의 줄은 저절로 함께) 서버가 그 줄들만 따로 사이클로 떼어 낸다(/api/cycle/isolate의 end_step_index).
    // 한 사이클 안의 이어진 줄만 묶는다 - 사이클이 다르면 먼저 '위 사이클과 합치기'.

    /** 고를 수 있는 사이클: 실행 흐름에 놓였고(조건 분기·감시가 따로 부르는 사이클이 아니고) 줄이 있고, 되풀이가 걸려 있지 않다.
     *  되풀이하는 사이클은 나누면 도는 순서가 바뀌어 서버가 거절한다(_order_change_refusal) - 고른 뒤에 거절당하지 않게 막는다. */
    const pickable = b => !!b && b.kind === 'box' && !b.side && !!b.placed && !b.skippedByEngine && b.rows.length > 0 && !b.repeat;

    /** 고른 범위 → { box, rows, first, last }. pick = { ci, a, b }(원래 스텝 번호, a <= b). 없거나 틀렸으면 null. */
    function pickRange(model, pick) {
        if (!pick || !Number.isInteger(pick.ci)) return null;
        const box = (model.items || []).find(it => it.kind === 'box' && it.cycleIndex === pick.ci);
        if (!pickable(box)) return null;
        const rows = box.rows.filter(r => r.rawIndex >= pick.a && r.rawIndex <= pick.b);
        return rows.length ? { box, rows, first: rows[0], last: rows[rows.length - 1] } : null;
    }

    /** 줄 하나를 눌렀을 때 새 고르기 상태. 처음 누르면 그 줄, 범위 밖을 누르면 거기까지 넓히고, 끝 줄을 누르면 빼고,
     *  가운데 줄을 누르면 거기까지로 줄인다. 다른 사이클의 줄을 누르면 그 사이클에서 새로 고른다(moved: true). */
    function nextPick(model, pick, ci, raw) {
        const box = (model.items || []).find(it => it.kind === 'box' && it.cycleIndex === ci);
        if (!pickable(box) || !box.rows.some(r => r.rawIndex === raw)) return pick;
        const cur = pickRange(model, pick);
        if (!cur || cur.box.cycleIndex !== ci) return { ci, a: raw, b: raw, moved: !!cur };
        const raws = box.rows.map(r => r.rawIndex);
        const a = cur.first.rawIndex, b = cur.last.rawIndex;
        if (raw < a) return { ci, a: raw, b };
        if (raw > b) return { ci, a, b: raw };
        if (a === b) return { ci: null };                                   // 하나뿐인 줄을 다시 누르면 비운다
        if (raw === a) return { ci, a: raws[raws.indexOf(a) + 1], b };
        if (raw === b) return { ci, a, b: raws[raws.indexOf(b) - 1] };
        return { ci, a, b: raw };
    }

    function pickRowHtml(r, b, pick, cls) {
        const on = pick.ci === b.cycleIndex && r.rawIndex >= pick.a && r.rawIndex <= pick.b;
        if (on) cls.push('is-picked');
        const at = `data-ci="${r.cycleIndex}" data-raw="${r.rawIndex}"`;
        const state = r.off ? '<span class="step-off-badge">꺼짐</span>' : (!r.executed ? '<span class="step-off-badge">실행 안 됨</span>' : '');
        return `<li class="${cls.join(' ')}">
            <input type="checkbox" class="ol-pick" ${on ? 'checked' : ''} data-ol-act="pick" ${at} aria-label="${r.no}번 ${esc(r.label)} 반복할 줄로 선택">
            <span class="step-no">${r.no}</span>
            <button type="button" class="ol-open" data-ol-act="pick" ${at} aria-pressed="${on}" title="눌러서 반복할 줄로 선택">
                <span class="ol-text">${esc(r.label)}</span>${r.line2 ? `<span class="ol-sub">${esc(r.line2)}</span>` : ''}
            </button>${state}</li>`;
    }

    /** 고르는 중에 고를 수 없는 줄: 단추 없이 흐리게만(눌러서 다른 화면으로 가지 않게). */
    function lockedRowHtml(r, cls) {
        cls.push('is-locked');
        return `<li class="${cls.join(' ')}"><span class="step-no">${r.no}</span>
            <span class="ol-open"><span class="ol-text">${esc(r.label)}</span>${r.line2 ? `<span class="ol-sub">${esc(r.line2)}</span>` : ''}</span></li>`;
    }

    /** 고른 줄로 되풀이할 수 있는가 - 실행되는 동작 줄이 하나도 없으면(꺼진 줄·기다리기 하나뿐) 줄 하나 🔁처럼 막는다. */
    const pickUsable = cur => !!cur && cur.rows.some(r => r.executed && r.kind !== 'wait')
        && !(cur.rows.length === 1 && cur.rows[0].kind === 'wait');

    /** 되풀이 횟수 칸의 글 → 2 이상 PICK_COUNT_MAX 이하의 정수, 아니면 null(서버 _repeat_count_or_why와 같은 범위). */
    const PICK_COUNT_MAX = 9999;
    function pickCount(v) {
        const s = String(v === undefined || v === null ? '' : v).trim();
        if (!/^[0-9]+$/.test(s)) return null;
        const n = Number(s);
        return n >= 2 && n <= PICK_COUNT_MAX ? n : null;
    }

    /** '묶기'를 누를 수 있는가: 쓸 수 있는 줄을 골랐고 횟수가 맞다. */
    const pickReady = (model, pick) => pickUsable(pickRange(model, pick)) && pickCount(pick && pick.n) !== null;

    // 막대: "[  ]번 되풀이 [이름(선택)] [묶기] [그만두기]". 예전엔 '몇 번 되풀이할지 정하기'가 먼저 나누고(기록 1) 창을 열어
    // 횟수를 받아(기록 2) 창을 취소하면 나눈 것만 남았다(2026-11-21 8차) - 이제 묶기 한 번에 서버가 나누기와 횟수를 함께 한다.
    function pickBarHtml(model, pick) {
        const cur = pickRange(model, pick);
        const usable = pickUsable(cur);
        const what = cur
            ? `<b>${cur.first.no === cur.last.no ? `${cur.first.no}번 줄` : `${cur.first.no}~${cur.last.no}번 ${cur.rows.length}줄`}</b>을 선택했습니다${pick.moved ? ' (다른 사이클의 줄이라 새로 선택했습니다)' : ''}.`
                + (usable ? ' 몇 번 반복할지 입력하고 <b>묶기</b>를 누르세요.' : ' 실행되는 동작 줄을 하나 이상 선택해 주세요.')
            : '반복할 <b>처음 줄과 끝 줄</b>을 누르세요 — 사이의 줄은 함께 묶입니다. 한 사이클 안의 줄만 묶을 수 있습니다.';
        const locked = (model.items || []).some(it => it.kind === 'box' && it.placed && !it.side && it.repeat)
            ? '<span class="ol-pick-note">이미 반복이 설정된 사이클은 선택할 수 없습니다 — 그 사이클은 ‘반복·대기 수정’으로 수정하세요.</span>' : '';
        const n = pick.n === undefined || pick.n === null ? '' : String(pick.n);
        return `<li class="ol-pick-bar">
            <span class="ol-pick-what" role="status">🔁 ${what}${locked}</span>
            <span class="ol-pick-tools">
                <input type="text" class="input-field ol-pick-count" inputmode="numeric" maxlength="4" value="${esc(n)}" placeholder="2 이상" aria-label="몇 번 반복할지(2~${PICK_COUNT_MAX})">
                <span class="ol-pick-unit">번 반복</span>
                <input type="text" class="input-field ol-pick-name" maxlength="60" value="${esc(pick.name || '')}" placeholder="이름(선택)" aria-label="묶은 사이클 이름(선택)">
                <button type="button" class="btn btn-secondary btn-sm" data-ol-act="pick-done" ${pickReady(model, pick) ? '' : 'disabled'}>묶기</button>
                <button type="button" class="btn btn-ghost btn-sm" data-ol-act="pick-cancel">취소</button></span></li>`;
    }

    function waitHtml(it) {
        const cond = Number.isInteger(it.condIndex) && !it.skippedByEngine
            ? `<button type="button" class="btn btn-ghost btn-sm ol-cond" data-ol-act="edit-cond" data-cond="${it.condIndex}" title="이 항목이 확인하는 조건(시각·값 등)을 수정합니다">${it.isTime ? '시각 수정' : '조건 수정'}</button>` : '';
        return `<li class="ol-row ol-row-wait ol-top-wait">
            <span class="step-no ol-dot" aria-hidden="true"></span>
            <button type="button" class="ol-open" data-ol-act="open-global" data-index="${it.index}" title="전체 실행 관리 탭으로 이동해 수정">
                <span class="ol-text">${esc(it.label)}</span>${it.line2 ? `<span class="ol-sub">${esc(it.line2)}</span>` : ''}
            </button>${issueBadge(it.issues)}${cond}${flowMoveHtml(it, '이 조건 대기를')}</li>`;
    }

    /** 모델 → 홈 목록 HTML. opts.placing: '새 액션을 목록에 추가'가 켜져 있나. */
    function renderOneListHtml(model, opts) {
        const o = Object.assign({ placing: true, pick: null }, opts || {});
        if (!model.drawable) {
            return `<li class="ol-advanced">
                <p class="ol-advanced-title">이 매크로는 액션 목록에 표시할 수 없습니다. 내용은 변경되지 않았고 매크로는 정상적으로 실행됩니다.</p>
                <ul class="ol-advanced-why">${model.reasons.map(r => `<li>${esc(r)}</li>`).join('')}</ul>
                <p class="ol-advanced-go">고급 보기에서 편집하세요:
                    <button type="button" class="btn btn-secondary btn-sm" data-ol-act="open-map">🗺 실행 지도에서 전체 보기</button>
                    <button type="button" class="btn btn-ghost btn-sm" data-ol-act="open-cycle-tab">사이클 탭</button>
                    <button type="button" class="btn btn-ghost btn-sm" data-ol-act="open-global-tab">전체 실행 탭</button></p></li>`;
        }
        const boxes = model.items.filter(it => it.kind === 'box').length + model.side.length;
        o.manyBoxes = boxes > 1 || model.items.some(it => it.kind === 'wait');
        const parts = [];
        parts.push(`<li class="ol-repeat${model.repeat.problem ? ' is-problem' : ''}">
            <button type="button" class="ol-open" data-ol-act="open-repeat" title="${esc(model.repeat.text)}">
                <span class="ol-text">🔁 전체 반복: ${esc(model.repeat.short)}</span>${model.repeat.problem ? `<span class="ol-sub">${esc(model.repeat.text)}</span>` : ''}</button></li>`);
        if (o.pick) parts.push(pickBarHtml(model, o.pick));
        model.items.forEach(it => {
            if (it.kind === 'wait') parts.push(waitHtml(it));
            else if (it.kind === 'box') parts.push(boxHtml(it, model, o));
            else parts.push(`<li class="ol-row is-off"><span class="step-no ol-dot" aria-hidden="true"></span>
                <button type="button" class="ol-open" data-ol-act="open-global" data-index="${it.index}"><span class="ol-text">${esc(it.label)}</span>
                <span class="ol-sub">${esc(it.issues[0] || '')}</span></button>${issueBadge(it.issues)}</li>`);
        });
        if (!model.items.length) {
            parts.push(`<li class="ol-empty">실행 순서가 비어 있어 ▶ 시작해도 아무것도 실행되지 않습니다.
                <button type="button" class="btn btn-ghost btn-sm" data-ol-act="open-global-tab">전체 실행 탭에서 추가</button></li>`);
        }
        if (model.repeat.short !== '없음 (한 번 실행)' && !model.repeat.problem && model.items.length) {
            parts.push(`<li class="ol-loopback" aria-hidden="true">↺ 끝까지 실행하면 처음으로 돌아가 ${model.repeat.scheduled ? '다음 시각을 기다립니다' : '다시 실행합니다'}</li>`);
        }
        const adding = model.target && o.placing;
        const canPick = canPickMany(model);
        if ((adding || canPick) && !o.pick) {
            const pickBtn = canPick ? `<button type="button" class="btn btn-ghost btn-sm" data-ol-act="pick-start" title="연속된 액션을 선택하고 반복할 횟수를 설정합니다">🔁 여러 줄 묶어 반복</button>` : '';
            parts.push(adding ? `<li class="ol-add">
                <button type="button" class="btn btn-ghost btn-sm" data-ol-act="add-wait" data-ci="${model.target.cycleIndex}" data-tip="add.wait_if">⏳ 조건 대기 추가</button>
                <button type="button" class="btn btn-ghost btn-sm" data-ol-act="add-branch" data-ci="${model.target.cycleIndex}" data-tip="add.branch">🔀 조건 분기 추가</button>
                ${pickBtn}</li>`
                : `<li class="ol-add">${pickBtn}</li>`);
        }
        if (model.side.length) {
            parts.push('<li class="ol-section">조건 분기·감시가 따로 실행하는 부분</li>');
            model.side.forEach(b => parts.push(boxHtml(b, model, o)));
        }
        if (model.watches.length) {
            parts.push('<li class="ol-section">👁 실행하는 동안 백그라운드에서 감시</li>');
            model.watches.forEach(w => parts.push(`<li class="ol-row ol-row-watch"><span class="step-no ol-dot" aria-hidden="true"></span>
                <button type="button" class="ol-open" data-ol-act="open-global" data-index="${w.index}" title="전체 실행 관리 탭으로 이동해 수정">
                <span class="ol-text">👁 감시: ${esc(w.name)}</span><span class="ol-sub">${esc(w.line2)}</span></button>${issueBadge(w.issues)}</li>`));
        }
        if (model.unused.length) {
            parts.push('<li class="ol-section">실행 순서에 없어 실행되지 않는 사이클</li>');
            model.unused.forEach(u => parts.push(`<li class="ol-row is-off${model.target && model.target.cycleIndex === u.cycleIndex ? ' is-target' : ''}"><span class="step-no ol-dot" aria-hidden="true"></span>
                <button type="button" class="ol-open" data-ol-act="open-cycle" data-ci="${u.cycleIndex}" title="사이클 탭에서 이 사이클 열기">
                <span class="ol-text">${esc(u.name)}</span><span class="ol-sub">줄 ${u.count}개 · 전체 실행 탭에서 실행 순서에 추가해야 실행됩니다</span></button></li>`));
        }
        return parts.join('');
    }

    /** 고를 수 있는 줄이 두 줄 이상인 사이클이 있는가 - 없으면 '여러 줄 묶어 되풀이'를 내놓지 않는다. */
    const canPickMany = model => !!model && model.drawable !== false && (model.items || []).some(it => pickable(it) && it.rows.length > 1);

    return { buildOneList, renderOneListHtml, flatOrder, pickRange, nextPick, pickUsable, canPickMany, pickCount, pickReady };
});
