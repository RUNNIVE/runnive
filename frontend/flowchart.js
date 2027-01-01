// SPDX-FileCopyrightText: 2026 ORNel
// SPDX-License-Identifier: GPL-3.0-only
(function (root, factory) {
    const api = factory();
    if (typeof module === 'object' && module.exports) module.exports = api;
    else root.OrnelFlowchart = api;
})(typeof globalThis !== 'undefined' ? globalThis : this, function () {
    'use strict';

    // ====================================================================
    // 실행 지도 (Step E, 예전 "순서도")
    //
    // 이 화면은 **읽기 전용**이다. 다른 관리 화면이 고치고, 여기서는 세 가지에 답한다:
    //   1) 무엇이 어떤 순서로 실행되나 - 전체 실행 → 사이클 → 스텝을 끊김 없이
    //   2) 어디서 기다리고, 어디서 멈추거나 처음으로 돌아가거나 빠져나갈 수 있나
    //   3) 뒤에서 무엇이 끼어들 수 있나 - 백그라운드 감시
    // 줄의 말과 문제 판정은 **관리 화면과 같은 함수**(main.js ApiClient)를 받아 쓴다(d = describer).
    // 같은 뜻을 두 곳에 두면 언젠가 갈라진다 - 예전 그래프가 그랬다(변수 칸·트리거 대상 이름이 엔진과 달랐다).
    // buildRunMap은 DOM을 모르는 순수 함수라 노드에서 시험한다. renderRunMapHtml은 글자(HTML)만 만든다.
    // ====================================================================

    const STOP = new Set(['stop', 'stop_after_action', 'stop_after_cycle']);
    const RESTART = new Set(['restart', 'change_order']);

    function esc(value) {
        return String(value == null ? '' : value).replace(/[&<>"']/g, ch => (
            { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[ch]));
    }

    function asArray(value) {
        if (Array.isArray(value)) return value;
        if (value && typeof value === 'object') return Object.values(value);
        return [];
    }

    /** 감지·미감지 갈래가 실행 흐름을 바꾸는가. 엔진 _apply_trigger_directive의 갈래와 같은 묶음. */
    function directiveFlags(directive, flags) {
        if (STOP.has(directive)) flags.stop = true;
        else if (RESTART.has(directive)) flags.restart = true;
        else if (directive === 'break_cycle') flags.breaks = true;
        else if (directive === 'sequence') flags.runs = true;
    }

    /** 작업 목록(sequence_tasks)이 실행하는 사이클·액션 - 대상 칸은 target_id(엔진 _run_sequence_tasks). */
    function taskLinks(tasks, s) {
        return asArray(tasks).map(task => {
            const type = task && task.target_type;
            if (type === 'cycle') {
                const ci = Number(task.target_id);
                const cyc = Number.isInteger(ci) ? asArray(s.cycles)[ci] : null;
                return { kind: 'cycle', cycleIndex: Number.isInteger(ci) ? ci : null,
                    label: cyc ? `사이클 ‘${cyc.name || `사이클 ${ci + 1}`}’` : `없는 사이클 (${task.target_id})`, missing: !cyc };
            }
            if (type === 'action') {
                const act = (s.actions || {})[task.target_id];
                return { kind: 'action', actionId: task.target_id,
                    label: act ? `액션 ‘${act.name || act.type}’` : '없는 액션', missing: !act };
            }
            return null;
        }).filter(Boolean);
    }

    /** 전체 실행 트리거·감시가 감지되면 "먼저 실행"하는 대상. 칸이 없으면 엔진 옛 기본값 = 사이클 0번
     *  (_execute_trigger_target: target_type 기본 'cycle', target_index 기본 0, 액션은 action_id). */
    function targetLink(item, s) {
        const type = item.target_type || 'cycle';
        if (type === 'cycle') {
            const ti = item.target_index === undefined ? 0 : item.target_index;
            const ci = Number.isInteger(ti) ? ti : null;
            const cyc = ci === null ? null : asArray(s.cycles)[ci];
            return { kind: 'cycle', cycleIndex: ci, label: cyc ? `사이클 ‘${cyc.name || `사이클 ${ci + 1}`}’` : `없는 사이클 (${ti})`,
                missing: !cyc, implicit: item.target_type === undefined };
        }
        if (type === 'action') {
            const act = (s.actions || {})[item.action_id];
            return { kind: 'action', actionId: item.action_id, label: act ? `액션 ‘${act.name || act.type}’` : '없는 액션', missing: !act };
        }
        return null;
    }

    /** macro_core.step_is_enabled와 같다: 칸이 없거나 null이면 켜짐, 글자 "false"·"0"·"no"·"off"·""는 꺼짐,
     *  그 밖에는 파이썬 bool()과 같은 참·거짓(0·빈 목록은 꺼짐). 화면이 쓰는 불리언만 보면 손으로 고친 파일에서 어긋난다. */
    function stepEnabled(step) {
        if (!step || typeof step !== 'object' || !('enabled' in step)) return true;
        const v = step.enabled;
        if (v === null || v === undefined) return true;
        if (typeof v === 'string') return !['false', '0', 'no', 'off', ''].includes(v.trim().toLowerCase());
        if (Array.isArray(v)) return v.length > 0;
        if (typeof v === 'object') return Object.keys(v).length > 0;
        return Boolean(v);
    }

    /** 사이클 안 한 스텝이 실행되는가 - 엔진 _execute_cycle_logic_body가 current_actions에 넣는 것과 같다. */
    function isExecutable(step, actions) {
        if (!step || typeof step !== 'object') return false;
        if (!stepEnabled(step)) return false;
        if (step.type === 'trigger_end') return false;
        if (step.type === 'trigger' || step.type === 'variable_edit') return true;
        return !!(step.action_id && actions[step.action_id]);
    }

    /** 실행 순서. action_order_str가 있으면 그 번호(실행되는 스텝 기준, 1부터)대로 - 같은 스텝이 두 번 올 수도
     *  있다. 맞는 번호가 하나도 없으면 원래 순서(엔진과 같다). 돌려주는 값: [{ execIndex, position }] */
    function executionOrder(cycle, execCount) {
        const raw = String(cycle.action_order_str || '');
        let order = [];
        if (raw.trim()) {
            raw.split('-').forEach(part => {
                const p = part.trim();
                if (!p || !/^[+-]?\d(_?\d)*$/.test(p)) return;     // 파이썬 int(): 부호·자리 구분 _ 를 받는다
                const idx = Number(p.replace(/_/g, '')) - 1;
                if (idx >= 0 && idx < execCount) order.push(idx);
            });
        }
        if (!order.length) order = Array.from({ length: execCount }, (_, i) => i);
        return order.map((execIndex, position) => ({ execIndex, position }));
    }

    function retryInfo(action, s, d) {
        if (!action || !action.retry_enabled) return null;
        const conds = asArray(s.conditions);
        const ci = action.retry_cond_index;
        const cond = Number.isInteger(ci) && ci >= 0 && ci < conds.length ? conds[ci] : null;
        if (!cond) {
            return { text: '', issue: '실패하면 다시 시도가 켜져 있지만 확인할 조건이 없어, 실행할 때 재시도 없이 한 번만 실행합니다' };
        }
        const max = action.retry_max === undefined ? 3 : action.retry_max;
        const t = action.retry_timeout === undefined ? 3 : action.retry_timeout;
        const maxOk = Number.isInteger(max) && max >= 0;
        const tSec = Number(t) * d._engineUnitSeconds(action.retry_timeout_unit);
        if (!maxOk || !(Number.isFinite(tSec) && tSec >= 0)) {
            return { text: '', issue: '재시도 설정(횟수·시간)이 잘못돼 실행할 때 재시도 없이 한 번만 실행합니다' };
        }
        const gone = action.retry_expect === 'disappear';
        const onFail = action.retry_on_fail || 'continue';
        const tail = { stop: '매크로 정지', break_cycle: '이 사이클 중단' }[onFail] || '그대로 계속';
        const name = d.conditionDisplayName(cond, ci);
        return {
            text: `실행 뒤 ‘${name}’이(가) ${gone ? '사라지는지' : '나타나는지'} ${d._fmtSeconds(tSec)} 확인 · 아니면 최대 ${max}번 다시 실행 → 마지막까지 실패하면 ${tail}`,
            issue: '', onFail,
        };
    }

    /** 한 사이클의 스텝 줄들(실행 순서대로). 실행되지 않는 스텝(꺼짐·없는 액션·옛 형식)은 끝에 따로. */
    function buildCycleSteps(ci, s, d) {
        const cycle = asArray(s.cycles)[ci];
        const actions = s.actions || {};
        const raw = asArray(cycle && cycle.actions);
        const exec = [];
        raw.forEach((step, rawIndex) => { if (isExecutable(step, actions)) exec.push(rawIndex); });
        const rows = [];
        executionOrder(cycle, exec.length).forEach(({ execIndex, position }) => {
            const rawIndex = exec[execIndex];
            rows.push(Object.assign(stepRow(raw[rawIndex], rawIndex, ci, s, d), { execIndex, position, executed: true }));
        });
        const skipped = [];
        raw.forEach((step, rawIndex) => {
            if (step && typeof step === 'object' && step.type === 'trigger_end') return;
            if (exec.includes(rawIndex) && rows.some(r => r.rawIndex === rawIndex)) return;
            const row = stepRow(step, rawIndex, ci, s, d);
            if (exec.includes(rawIndex)) {
                row.kind = 'notInOrder';
                row.note = '사용자 지정 실행 순서에 없어 실행되지 않습니다';
            }
            row.executed = false;
            skipped.push(row);
        });
        return { rows, skipped, customOrder: String(cycle?.action_order_str || '').trim() };
    }

    function stepRow(step, rawIndex, ci, s, d) {
        const base = { rawIndex, cycleIndex: ci, flags: {}, links: [], issues: [], line2: '', line3: '' };
        if (typeof step === 'string') {
            return Object.assign(base, { kind: 'problem', title: '이전 형식 액션', issues: ['이전 형식(텍스트만 있는) 액션이라 실행할 때 건너뜁니다'] });
        }
        if (!step || typeof step !== 'object') {
            return Object.assign(base, { kind: 'problem', title: '알 수 없는 액션', issues: ['알 수 없는 액션이라 실행할 때 건너뜁니다'] });
        }
        const off = !stepEnabled(step);
        if (step.type === 'trigger') {
            const { cond, ci: condIndex, issues } = d.triggerIssues(step, 'cycle', s);
            const row = Object.assign(base, { kind: 'wait', cond, condIndex, off, issues: off ? [] : issues,
                line2: d.triggerBehaviorText(step, 'cycle', s) });
            directiveFlags(step.after_trigger || 'resume', row.flags);
            row.once = !!step.check_once && cond?.cond_type !== 'agent';      // 🔀 조건 분기는 기다리지 않는다(AI 판단만 엔진이 기다린다)
            const hasMiss = row.once || Number(step.timeout || 0) > 0 || cond?.cond_type === 'agent';
            if (hasMiss) directiveFlags(step.not_detected_action || 'skip', row.flags);
            if (step.after_trigger === 'sequence') row.links.push(...taskLinks(step.sequence_tasks, s).map(l => Object.assign(l, { when: '감지되면' })));
            if (hasMiss && step.not_detected_action === 'sequence') {
                row.links.push(...taskLinks(step.nd_sequence_tasks, s).map(l => Object.assign(l, { when: '안 되면' })));
            }
            if (off) row.flags = {};
            return row;
        }
        if (step.type === 'variable_edit') {
            return Object.assign(base, { kind: 'variable', off, title: d.variableEditText(step) || '변수 조작(변수명 없음 - 아무것도 안 함)' });
        }
        if (step.type === 'record_group_start' || step.type === 'record_group_end') {
            return Object.assign(base, { kind: 'marker', title: step.type === 'record_group_start' ? '녹화 묶음 시작' : '녹화 묶음 끝' });
        }
        if (step.action_id) {
            const action = (s.actions || {})[step.action_id];
            if (!action) {
                return Object.assign(base, { kind: 'problem', title: '없는 액션', issues: ['가리키는 액션이 없어(삭제됨) 실행할 때 건너뜁니다'] });
            }
            const { typeLabel, details } = d.describeAction(action);
            // '반복: 1회'(= 한 번, 기본)는 줄마다 붙어 소음이었다 - 한 번이 아닐 때만 적는다(2026-11-17 처음 쓰는 사람 시험 7차 #12).
            const timing = d.cycleStepTimingText(step).replace(' | 반복: 1회', '').replace(/^ \| /, '').replace(/ \| /g, ' · ');
            const row = Object.assign(base, { kind: 'action', off, title: action.name || typeLabel, actionId: step.action_id,
                line2: [typeLabel !== (action.name || typeLabel) ? typeLabel : '', details, timing, off || !d.actionTimeText ? '' : d.actionTimeText('step', step, s)].filter(Boolean).join(' · ') });
            const retry = off ? null : retryInfo(action, s, d);
            if (retry) {
                if (retry.issue) row.issues.push(retry.issue);
                else {
                    row.line3 = retry.text;
                    row.flags.retry = true;
                    if (retry.onFail === 'stop') row.flags.stop = true;
                    if (retry.onFail === 'break_cycle') row.flags.breaks = true;
                }
            }
            return row;
        }
        return Object.assign(base, { kind: 'problem', title: '알 수 없는 액션', issues: [`알 수 없는 액션(${step.type || '종류 없음'})이라 실행할 때 건너뜁니다`] });
    }

    function isKeyStep(row) {
        const f = row.flags || {};
        return row.kind === 'wait' || f.retry || f.stop || f.restart || f.breaks || f.runs || row.issues.length > 0 || row.links.length > 0;
    }

    function cycleSummary(steps) {
        const rows = steps.rows;
        const n = k => rows.filter(k).length;
        const parts = [`액션 ${rows.length}개`];
        const waits = n(r => r.kind === 'wait');
        const retries = n(r => r.flags.retry);
        const stops = n(r => r.flags.stop);
        const restarts = n(r => r.flags.restart);
        const breaks = n(r => r.flags.breaks);
        if (waits) parts.push(`대기 ${waits}`);
        if (retries) parts.push(`다시 시도 ${retries}`);
        if (stops) parts.push(`정지 가능 ${stops}`);
        if (restarts) parts.push(`처음으로 ${restarts}`);
        if (breaks) parts.push(`중단함 ${breaks}`);
        if (steps.skipped.length) parts.push(`실행 안 됨 ${steps.skipped.length}`);
        return parts.join(' · ');
    }

    /** appState → 실행 지도 모델. d는 main.js의 ApiClient(관리 화면과 같은 말·같은 판정). */
    function buildRunMap(state, d) {
        const s = state || {};
        const cycles = asArray(s.cycles);
        const seq = d.effectiveRunSequence(s);
        const flow = [], watches = [], problems = [];
        const cycleSteps = new Map();
        const stepsOf = ci => {
            if (!cycleSteps.has(ci)) cycleSteps.set(ci, buildCycleSteps(ci, s, d));
            return cycleSteps.get(ci);
        };
        const firstOccurrence = new Map();
        const occurrences = new Map();
        const referenced = new Set();       // 트리거·작업 목록이 실행하는 사이클
        let ordinal = 0;

        seq.forEach((item, index) => {
            if (d.isBackgroundItem(item)) {
                const { cond, ci, issues } = d.triggerIssues(item, 'bg', s);
                const w = { index, item, cond, condIndex: ci, issues, line2: d.triggerBehaviorText(item, 'bg', s), flags: {}, links: [] };
                directiveFlags(item.after_trigger || 'resume', w.flags);
                const t = targetLink(item, s);
                if (t) { w.links.push(Object.assign(t, { when: t.implicit ? '먼저 실행(저장된 대상이 없어 기본값)' : '먼저 실행' })); w.flags.runs = true; }
                if (item.after_trigger === 'sequence') w.links.push(...taskLinks(item.sequence_tasks, s));
                watches.push(w);
                return;
            }
            ordinal += 1;
            if (item && typeof item === 'object' && item.type === 'trigger') {
                const { cond, ci, issues } = d.triggerIssues(item, 'wait', s);
                const row = { kind: 'wait', index, ordinal, item, cond, condIndex: ci, issues,
                    line2: d.triggerBehaviorText(item, 'wait', s), flags: {}, links: [] };
                directiveFlags(item.after_trigger || 'resume', row.flags);
                if (Number(item.timeout || 0) > 0 || cond?.cond_type === 'agent') directiveFlags(item.not_detected_action || 'skip', row.flags);
                const t = targetLink(item, s);
                if (t) { row.links.push(Object.assign(t, { when: t.implicit ? '감지되면 먼저(저장된 대상이 없어 기본값)' : '감지되면 먼저' })); row.flags.runs = true; }
                if (item.after_trigger === 'sequence' || item.not_detected_action === 'sequence') row.links.push(...taskLinks(item.sequence_tasks, s));
                flow.push(row);
                return;
            }
            if (item && typeof item === 'object' && (item.type === undefined || item.type === 'cycle')) {
                const info = d.globalCycleItemInfo(item, s);
                const row = { kind: 'cycle', index, ordinal, info, cycleIndex: info.cycle ? info.ci : null, issues: info.issues.slice(), flags: {}, links: [] };
                if (info.cycle) {
                    const ci = info.ci;
                    if (!occurrences.has(ci)) occurrences.set(ci, []);
                    occurrences.get(ci).push(ordinal);
                    row.repeatOf = firstOccurrence.has(ci) ? firstOccurrence.get(ci) : null;
                    if (!firstOccurrence.has(ci)) firstOccurrence.set(ci, ordinal);
                    const cyc = cycles[ci];
                    const loop = d.describeCycleContents(cyc).loopLabel;
                    row.cycleLoop = loop && loop !== '1회 실행' ? loop : '';
                    row.steps = stepsOf(ci);
                    row.time = d.actionTimeText ? d.actionTimeText('item', item, s) : '';
                }
                flow.push(row);
                return;
            }
            flow.push({ kind: 'unknown', index, ordinal, issues: ['알 수 없는 항목이라 실행할 때 건너뜁니다'], flags: {}, links: [] });
        });
        flow.forEach(r => { if (r.kind === 'cycle' && r.cycleIndex !== null) r.occurrences = occurrences.get(r.cycleIndex); });

        // 트리거·작업 목록이 실행하는 사이클(그 사이클 안의 트리거가 또 부르는 것도 따라간다)
        const queue = [];
        const addLinks = links => links.forEach(l => {
            if (l.kind === 'cycle' && !l.missing && !referenced.has(l.cycleIndex)) { referenced.add(l.cycleIndex); queue.push(l.cycleIndex); }
        });
        flow.forEach(r => { addLinks(r.links); if (r.steps) r.steps.rows.forEach(st => addLinks(st.links)); });
        watches.forEach(w => addLinks(w.links));
        while (queue.length) stepsOf(queue.shift()).rows.forEach(st => addLinks(st.links));
        const outside = [];
        cycles.forEach((cyc, ci) => {
            if (firstOccurrence.has(ci)) return;
            outside.push({ cycleIndex: ci, name: cyc?.name || `사이클 ${ci + 1}`, triggered: referenced.has(ci),
                steps: stepsOf(ci), cycleLoop: (() => { const l = d.describeCycleContents(cyc).loopLabel; return l && l !== '1회 실행' ? l : ''; })() });
        });

        // 문제 모으기 - 같은 사이클 정의의 스텝 문제는 한 번만(여러 번 놓여도 고칠 곳은 하나다)
        const repeat = d.globalRepeatInfo(s.global_settings || {});
        if (repeat.problem) problems.push({ text: repeat.problem.replace(/^⚠\s*/, ''), where: '전체 반복', anchor: 'rm-repeat', go: { kind: 'globalRepeat' } });
        flow.forEach(r => r.issues.forEach(t => problems.push({ text: t, where: `실행 순서 ${r.ordinal}번`, anchor: `rm-flow-${r.index}`, go: { kind: 'global', index: r.index } })));
        watches.forEach(w => w.issues.forEach(t => problems.push({ text: t, where: '백그라운드 감시', anchor: `rm-watch-${w.index}`, go: { kind: 'global', index: w.index } })));
        const seenCycle = new Set();
        const cycleProblems = (ci, anchorBase) => {
            if (seenCycle.has(ci)) return;
            seenCycle.add(ci);
            const name = cycles[ci]?.name || `사이클 ${ci + 1}`;
            const st = stepsOf(ci);
            st.rows.concat(st.skipped).forEach(row => row.issues.forEach(t => problems.push({
                text: t, where: `사이클 ‘${name}’ ${row.rawIndex + 1}번 액션`, anchor: `${anchorBase}-step-${row.rawIndex}`,
                go: { kind: 'step', cycleIndex: ci, rawIndex: row.rawIndex } })));
        };
        flow.forEach(r => { if (r.kind === 'cycle' && r.cycleIndex !== null && r.repeatOf === null) cycleProblems(r.cycleIndex, `rm-flow-${r.index}`); });
        outside.forEach(o => { if (o.triggered) cycleProblems(o.cycleIndex, `rm-out-${o.cycleIndex}`); });
        const linkProblems = (links, where, anchor, go) => links.forEach(l => {
            if (l.missing) problems.push({ text: `실행할 ${l.kind === 'cycle' ? '사이클' : '액션'}이 없습니다(${l.label}) — 그 부분은 건너뜁니다`, where, anchor, go });
        });
        flow.forEach(r => linkProblems(r.links, `실행 순서 ${r.ordinal}번`, `rm-flow-${r.index}`, { kind: 'global', index: r.index }));
        watches.forEach(w => linkProblems(w.links, '백그라운드 감시', `rm-watch-${w.index}`, { kind: 'global', index: w.index }));

        const allStepRows = [];
        flow.forEach(r => { if (r.steps && r.repeatOf === null) allStepRows.push(...r.steps.rows); });
        const totalSteps = flow.reduce((n, r) => n + (r.steps && r.repeatOf === null ? r.steps.rows.length : 0), 0);
        const waitCount = flow.filter(r => r.kind === 'wait').length + allStepRows.filter(st => st.kind === 'wait' && !st.off && !st.once).length;
        const exitsOf = f => f.stop || f.restart || f.breaks;
        const exitCount = flow.filter(r => r.kind === 'wait' && exitsOf(r.flags)).length + allStepRows.filter(st => exitsOf(st.flags)).length;
        return {
            repeat, flow, watches, outside, problems, totalSteps,
            counts: { flow: flow.length, waits: waitCount, exits: exitCount, watches: watches.length, problems: problems.length },
        };
    }

    // ── 글자(HTML) 만들기 ──────────────────────────────────────────────
    function flagBadges(flags) {
        const out = [];
        if (flags.retry) out.push('<span class="rm-flag rm-flag-retry">↺ 다시 시도</span>');
        if (flags.stop) out.push('<span class="rm-flag rm-flag-stop">⏹ 정지 가능</span>');
        if (flags.restart) out.push('<span class="rm-flag rm-flag-restart">↻ 처음으로</span>');
        if (flags.breaks) out.push('<span class="rm-flag rm-flag-break">⤴ 사이클 중단함</span>');
        return out.join('');
    }

    function issueBadge(issues) {
        if (!issues.length) return '';
        return `<span class="cond-issue" tabindex="0" title="${esc(issues.join('\n'))}" aria-label="문제: ${esc(issues.join(' '))}">⚠ 문제</span>`;
    }

    function linksHtml(links) {
        if (!links.length) return '';
        return `<div class="rm-links">${links.map(l => {
            const when = l.when ? `<span class="rm-link-when">${esc(l.when)}</span>` : '';
            if (l.missing) return `${when}<span class="rm-link is-missing">${esc(l.label)}</span>`;
            const attrs = l.kind === 'cycle' ? `data-rm-act="jump-cycle" data-ci="${l.cycleIndex}"` : `data-rm-act="open-action" data-aid="${esc(l.actionId)}"`;
            return `${when}<button type="button" class="rm-link" ${attrs}>▶ ${esc(l.label)} 실행</button>`;
        }).join('')}</div>`;
    }

    function stepHtml(row, d, anchorBase, instance) {
        const id = `${anchorBase}-step-${row.rawIndex}`;
        const plain = !isKeyStep(row);
        const cls = ['rm-step', `rm-step-${row.kind}`];
        if (plain) cls.push('is-plain');
        if (row.off) cls.push('is-off');
        if (row.issues.length) cls.push('has-issue');
        let chip = '', title = '';
        if (row.kind === 'wait') {
            chip = '<span class="trig-chip">⏸ 대기</span>';
            title = d.triggerConditionHtml(row.cond, row.condIndex);
        } else if (row.kind === 'variable') {
            chip = '<span class="rm-chip">변수</span>';
            title = `<span class="rm-name">${esc(row.title)}</span>`;
        } else if (row.kind === 'marker') {
            title = `<span class="rm-marker">${esc(row.title)}</span>`;
        } else {
            title = `<span class="rm-name">${esc(row.title || '')}</span>`;
        }
        const off = row.off ? '<span class="step-off-badge">꺼짐</span>' : '';
        const note = row.note ? `<div class="rm-line2">${esc(row.note)}</div>` : '';
        const search = `${row.title || ''} ${row.cond ? `${row.cond.name || ''} ${(d.conditionTypeMeta()[row.cond.cond_type] || {}).label || ''}` : ''} ${row.line2} ${row.line3} ${row.kind === 'wait' ? '대기 트리거' : ''}`.toLowerCase();
        const exec = instance && row.executed ? ` data-exec="${row.execIndex}" data-pos="${row.position}"` : '';
        return `<li class="${cls.join(' ')}" id="${id}" data-search="${esc(search)}"${exec}>
            <div class="rm-row">
                <span class="rm-no" title="사이클 관리의 액션 번호">${row.rawIndex + 1}</span>
                <div class="rm-main">
                    <div class="rm-line1">${chip}${off}${title}${flagBadges(row.flags)}${issueBadge(row.issues)}</div>
                    ${row.line2 ? `<div class="rm-line2" title="${esc(row.line2)}">${esc(row.line2)}</div>` : ''}
                    ${row.line3 ? `<div class="rm-line3">${esc(row.line3)}</div>` : ''}${note}
                    ${linksHtml(row.links)}
                </div>
                <button type="button" class="btn btn-ghost btn-sm rm-open" data-rm-act="open-step" data-ci="${row.cycleIndex}" data-raw="${row.rawIndex}"
                        aria-label="사이클 관리에서 ${row.rawIndex + 1}번 액션 열기">열기</button>
            </div></li>`;
    }

    function stepsHtml(steps, d, anchorBase, instance) {
        const plainCount = steps.rows.filter(r => !isKeyStep(r)).length;
        const order = steps.customOrder ? `<li class="rm-steps-note">사용자 지정 순서로 실행: ${esc(steps.customOrder)}</li>` : '';
        const rows = steps.rows.map(r => stepHtml(r, d, anchorBase, instance)).join('');
        const skipped = steps.skipped.length
            ? `<li class="rm-steps-note">실행되지 않는 액션</li>${steps.skipped.map(r => stepHtml(r, d, anchorBase, false)).join('')}` : '';
        const lensNote = plainCount ? `<li class="rm-lens-note">대기·조건 분기가 아닌 액션 ${plainCount}개는 숨김</li>` : '';
        const empty = !steps.rows.length && !steps.skipped.length ? '<li class="rm-steps-note">액션이 없습니다</li>' : '';
        return `${order}${rows}${lensNote}${skipped}${empty}`;
    }

    function cycleItemHtml(r, d, expanded) {
        const id = `rm-flow-${r.index}`;
        const bodyId = `${id}-body`;
        const cls = ['rm-item', 'rm-item-cycle'];
        if (r.issues.length) cls.push('has-issue');
        const name = r.info.name;
        const line2 = [r.info.issues[0] || r.info.summary, r.cycleLoop ? `사이클 설정: ${r.cycleLoop}` : '', r.info.issues.length || !r.time ? '' : r.time].filter(Boolean).join(' · ');
        let line3 = '';
        let body = '';
        if (r.steps) {
            const others = (r.occurrences || []).filter(o => o !== r.ordinal);
            if (r.repeatOf !== null) {
                line3 = `${r.repeatOf}번 항목과 같은 사이클입니다 — 이 위치의 반복·대기는 위 줄대로 따로 적용됩니다`;
            } else {
                line3 = cycleSummary(r.steps) + (others.length ? ` · 같은 사이클이 ${others.join('·')}번에도 있음` : '');
            }
            body = `<ol class="rm-steps" id="${bodyId}" ${expanded ? '' : 'hidden'}>${stepsHtml(r.steps, d, id, true)}</ol>`;
        }
        const toggle = r.steps
            ? `<button type="button" class="rm-toggle" data-rm-act="toggle" aria-expanded="${expanded}" aria-controls="${bodyId}" title="액션 ${expanded ? '접기' : '펼치기'}">
                   <span class="rm-caret" aria-hidden="true">▸</span><span class="gx-sr-only">${esc(name)} 액션 ${expanded ? '접기' : '펼치기'}</span></button>`
            : '<span class="rm-toggle-spacer"></span>';
        const keyFlags = {};
        if (r.steps && r.repeatOf === null) r.steps.rows.forEach(st => Object.keys(st.flags).forEach(k => { keyFlags[k] = true; }));
        const search = `사이클 ${name} ${r.info.summary} ${r.cycleLoop}`.toLowerCase();
        return `<li class="${cls.join(' ')}" id="${id}" data-index="${r.index}" data-ci="${r.cycleIndex ?? ''}" data-search="${esc(search)}">
            <div class="rm-row rm-head-row">
                ${toggle}
                <span class="rm-no">${r.ordinal}</span>
                <div class="rm-main">
                    <div class="rm-line1"><span class="gx-cycle-chip">사이클</span><span class="rm-name rm-cycle-name${r.cycleIndex === null ? ' trig-missing' : ''}" title="${esc(name)}">${esc(name)}</span>${flagBadges(keyFlags)}${issueBadge(r.issues)}</div>
                    <div class="rm-line2 rm-instance" title="${esc(line2)}">${esc(line2)}</div>
                    ${line3 ? `<div class="rm-line3">${esc(line3)}</div>` : ''}
                </div>
                <span class="rm-actions">
                    ${r.cycleIndex !== null ? `<button type="button" class="btn btn-ghost btn-sm" data-rm-act="open-cycle" data-ci="${r.cycleIndex}" aria-label="사이클 관리에서 ‘${esc(name)}’ 열기">사이클 열기</button>` : ''}
                    <button type="button" class="btn btn-ghost btn-sm" data-rm-act="open-global" data-index="${r.index}" aria-label="전체 실행 관리에서 ${r.ordinal}번 항목 보기">실행 설정</button>
                </span>
            </div>${body}</li>`;
    }

    function waitItemHtml(r, d) {
        const id = `rm-flow-${r.index}`;
        const cls = ['rm-item', 'rm-item-wait'];
        if (r.issues.length) cls.push('has-issue');
        const search = `대기 트리거 ${r.cond ? `${r.cond.name || ''} ${(d.conditionTypeMeta()[r.cond.cond_type] || {}).label || ''}` : '없는 조건'} ${r.line2}`.toLowerCase();
        return `<li class="${cls.join(' ')}" id="${id}" data-index="${r.index}" data-search="${esc(search)}">
            <div class="rm-row rm-head-row">
                <span class="rm-toggle-spacer"></span>
                <span class="rm-no">${r.ordinal}</span>
                <div class="rm-main">
                    <div class="rm-line1"><span class="trig-chip">⏸ 대기 트리거</span>${d.triggerConditionHtml(r.cond, r.condIndex)}${flagBadges(r.flags)}${issueBadge(r.issues)}</div>
                    <div class="rm-line2" title="${esc(r.line2)}">${esc(r.line2)}</div>
                    ${linksHtml(r.links)}
                </div>
                <span class="rm-actions"><button type="button" class="btn btn-ghost btn-sm" data-rm-act="open-global" data-index="${r.index}" aria-label="전체 실행 관리에서 ${r.ordinal}번 항목 보기">열기</button></span>
            </div></li>`;
    }

    function unknownItemHtml(r) {
        return `<li class="rm-item has-issue" id="rm-flow-${r.index}" data-index="${r.index}" data-search="알 수 없는 항목">
            <div class="rm-row rm-head-row"><span class="rm-toggle-spacer"></span><span class="rm-no">${r.ordinal}</span>
            <div class="rm-main"><div class="rm-line1"><span class="rm-name trig-missing">알 수 없는 항목</span>${issueBadge(r.issues)}</div>
            <div class="rm-line2">${esc(r.issues[0])}</div></div>
            <span class="rm-actions"><button type="button" class="btn btn-ghost btn-sm" data-rm-act="open-global" data-index="${r.index}">열기</button></span></div></li>`;
    }

    function watchHtml(w, d) {
        const cls = ['rm-watch-row'];
        if (w.issues.length) cls.push('has-issue');
        const search = `백그라운드 감시 ${w.cond ? `${w.cond.name || ''} ${(d.conditionTypeMeta()[w.cond.cond_type] || {}).label || ''}` : '없는 조건'} ${w.line2}`.toLowerCase();
        return `<li class="${cls.join(' ')}" id="rm-watch-${w.index}" data-index="${w.index}" data-search="${esc(search)}">
            <div class="rm-row">
                <div class="rm-main">
                    <div class="rm-line1">${d.triggerConditionHtml(w.cond, w.condIndex)}${flagBadges(w.flags)}${issueBadge(w.issues)}</div>
                    <div class="rm-line2" title="${esc(w.line2)}">${esc(w.line2)}</div>
                    ${linksHtml(w.links)}
                </div>
                <button type="button" class="btn btn-ghost btn-sm rm-open" data-rm-act="open-global" data-index="${w.index}" aria-label="전체 실행 관리에서 이 감시 보기">열기</button>
            </div></li>`;
    }

    function outsideHtml(o, d, expanded) {
        const id = `rm-out-${o.cycleIndex}`;
        const bodyId = `${id}-body`;
        const line2 = [o.triggered ? '트리거가 실행함' : '어디서도 실행되지 않음', o.cycleLoop ? `사이클 설정: ${o.cycleLoop}` : ''].filter(Boolean).join(' · ');
        return `<li class="rm-item rm-item-out${o.triggered ? '' : ' is-unused'}" id="${id}" data-ci="${o.cycleIndex}" data-search="${esc(`사이클 ${o.name}`.toLowerCase())}">
            <div class="rm-row rm-head-row">
                <button type="button" class="rm-toggle" data-rm-act="toggle" aria-expanded="${expanded}" aria-controls="${bodyId}" title="액션 ${expanded ? '접기' : '펼치기'}">
                    <span class="rm-caret" aria-hidden="true">▸</span><span class="gx-sr-only">${esc(o.name)} 액션 ${expanded ? '접기' : '펼치기'}</span></button>
                <div class="rm-main">
                    <div class="rm-line1"><span class="gx-cycle-chip">사이클</span><span class="rm-name" title="${esc(o.name)}">${esc(o.name)}</span></div>
                    <div class="rm-line2">${esc(line2)}</div>
                    <div class="rm-line3">${esc(cycleSummary(o.steps))}</div>
                </div>
                <span class="rm-actions"><button type="button" class="btn btn-ghost btn-sm" data-rm-act="open-cycle" data-ci="${o.cycleIndex}" aria-label="사이클 관리에서 ‘${esc(o.name)}’ 열기">사이클 열기</button></span>
            </div>
            <ol class="rm-steps" id="${bodyId}" ${expanded ? '' : 'hidden'}>${stepsHtml(o.steps, d, id, false)}</ol></li>`;
    }

    /** 모델 → 화면 조각들(글자). expanded(key) → 펼쳐 둘지. */
    function renderRunMapHtml(model, d, expanded) {
        const flow = model.flow.map(r => (r.kind === 'cycle' ? cycleItemHtml(r, d, expanded(`flow:${r.index}`, r))
            : r.kind === 'wait' ? waitItemHtml(r, d) : unknownItemHtml(r))).join('');
        const c = model.counts;
        const stats = [
            ['실행 순서', `${c.flow}개`], ['대기하는 위치', `${c.waits}`], ['정지하거나 중단하는 위치', `${c.exits}`], ['백그라운드 감시', `${c.watches}`],
        ].map(([k, v]) => `<span class="rm-stat"><span class="rm-stat-k">${k}</span> <b>${v}</b></span>`).join('');
        const problems = model.problems.map((p, i) => `<li class="rm-problem${i >= 5 ? ' is-extra' : ''}">
            <button type="button" class="rm-problem-jump" data-rm-act="jump" data-anchor="${esc(p.anchor)}"><span class="rm-problem-where">${esc(p.where)}</span>${esc(p.text)}</button></li>`).join('');
        return {
            repeat: model.repeat.problem || model.repeat.text,
            repeatProblem: !!model.repeat.problem,
            stats,
            flow: flow || `<li class="gx-empty"><h4 class="gx-empty-title">실행 순서가 비어 있습니다</h4>
                <p class="gx-empty-desc">전체 실행 관리에서 사이클이나 대기 트리거를 추가하면 여기에 순서대로 표시됩니다.</p>
                <div class="gx-empty-actions"><button type="button" class="btn btn-secondary btn-sm" data-rm-act="open-global-tab">전체 실행 관리로</button></div></li>`,
            watches: model.watches.map(w => watchHtml(w, d)).join('') || '<li class="rm-none">백그라운드 감시가 없습니다.</li>',
            outside: model.outside.map(o => outsideHtml(o, d, expanded(`out:${o.cycleIndex}`, o))).join(''),
            problems,
        };
    }

    class RunMapView {
        constructor(options) {
            this.options = options || {};
            this.api = this.options.api;
            this.root = document.getElementById('flowchart-tab');
            this.state = null;
            this.model = null;
            this.expandedState = new Map();
            this.lens = 'all';
            this.follow = true;
            this.runtimeStatus = null;
            this.renderTimer = null;
            this._findCur = 0;
            this._findIdx = null;
            if (this.root) {
                this.root.addEventListener('click', e => this._onClick(e));
                const input = document.getElementById('rm-find-input');
                input?.addEventListener('input', () => { this._findCur = 0; this._applyFind(true); });
                input?.addEventListener('keydown', e => this._onFindKey(e));
            }
        }

        isVisible() {
            return !!this.root?.classList.contains('active');
        }

        setState(state) {
            this.state = state;
            if (state?.is_running === false) this.runtimeStatus = null;
            else if (state?.execution_status) this.runtimeStatus = state.execution_status;
            clearTimeout(this.renderTimer);
            this.renderTimer = setTimeout(() => { if (this.isVisible()) this.render(); }, 70);
        }

        show() {
            clearTimeout(this.renderTimer);
            this.render();
        }

        /** 예전 그래프의 "노드 고르기" 자리. 다른 화면에서 사이클·조건을 고를 때 불린다 - 지도에서는 할 일이 없다. */
        selectSource() {}

        _isExpanded(key, r) {
            if (this.expandedState.has(key)) return this.expandedState.get(key);
            if (this.lens === 'key') return !!(r.steps && r.steps.rows.some(isKeyStep));
            // 작으면 펼쳐서, 크면 접어서 연다. 같은 사이클이 다시 나오는 자리는 접는다(스텝은 첫 자리에서 본다).
            if (key.startsWith('out:')) return false;
            return (this.model?.totalSteps || 0) <= 80 && r.repeatOf === null;
        }

        render() {
            if (!this.root || !this.state || !this.api) return;
            const d = this.api;
            // 다른 매크로를 열었으면(사이클·실행 흐름 개수가 바뀌면) 펼쳐 둔 기억은 버리고 기본값으로 연다 -
            // 번호로 기억하므로 남겨 두면 엉뚱한 사이클이 펼쳐진다.
            const shape = `${(this.state.cycles || []).length}:${d.effectiveRunSequence(this.state).length}`;
            if (shape !== this._shape) { this._shape = shape; this.expandedState.clear(); }
            this.model = buildRunMap(this.state, d);
            const html = renderRunMapHtml(this.model, d, (k, r) => this._isExpanded(k, r));
            const set = (id, v) => { const el = document.getElementById(id); if (el) el.innerHTML = v; };
            const repeat = document.getElementById('rm-repeat');
            if (repeat) { repeat.textContent = html.repeat; repeat.classList.toggle('is-problem', html.repeatProblem); }
            set('rm-stats', html.stats);
            set('rm-flow', html.flow);
            set('rm-watches', html.watches);
            set('rm-outside', html.outside);
            set('rm-problem-list', html.problems);
            const outside = document.getElementById('rm-outside-panel');
            if (outside) outside.hidden = !this.model.outside.length;
            const probs = document.getElementById('rm-problems');
            if (probs) {
                probs.hidden = !this.model.problems.length;
                const more = document.getElementById('rm-problem-more');
                const extra = this.model.problems.length - 5;
                if (more) { more.hidden = extra <= 0; more.textContent = extra > 0 ? `나머지 ${extra}건 더 보기` : ''; }
                probs.classList.remove('is-open');
                const title = document.getElementById('rm-problem-count');
                if (title) title.textContent = `${this.model.problems.length}건`;
            }
            const wc = document.getElementById('rm-watch-count');
            if (wc) wc.textContent = this.model.watches.length ? `${this.model.watches.length}개` : '';
            this.root.classList.toggle('rm-lens-key', this.lens === 'key');
            document.querySelectorAll('[data-rm-lens]').forEach(b => b.setAttribute('aria-pressed', String(b.dataset.rmLens === this.lens)));
            this._applyFind(false);
            this.setExecutionStatus(this.runtimeStatus);
        }

        setLens(lens) {
            this.lens = lens === 'key' ? 'key' : 'all';
            this.expandedState.clear();
            this.render();
        }

        expandAll(open) {
            this.root.querySelectorAll('.rm-toggle').forEach(btn => this._setExpanded(btn, open));
        }

        _setExpanded(btn, open) {
            const item = btn.closest('.rm-item');
            const body = document.getElementById(btn.getAttribute('aria-controls'));
            if (!item || !body) return;
            body.hidden = !open;
            btn.setAttribute('aria-expanded', String(open));
            const key = item.id.startsWith('rm-out-') ? `out:${item.dataset.ci}` : `flow:${item.dataset.index}`;
            this.expandedState.set(key, open);
        }

        _onClick(e) {
            const btn = e.target.closest('[data-rm-act]');
            if (!btn || !this.root.contains(btn)) return;
            const act = btn.dataset.rmAct;
            const nav = this.options.onNavigate || (() => {});
            if (act === 'toggle') this._setExpanded(btn, btn.getAttribute('aria-expanded') !== 'true');
            else if (act === 'open-step') nav({ kind: 'step', cycleIndex: Number(btn.dataset.ci), rawIndex: Number(btn.dataset.raw) });
            else if (act === 'open-cycle') nav({ kind: 'cycle', cycleIndex: Number(btn.dataset.ci) });
            else if (act === 'open-global') nav({ kind: 'global', index: Number(btn.dataset.index) });
            else if (act === 'open-global-tab') nav({ kind: 'globalTab' });
            else if (act === 'open-action') nav({ kind: 'action', actionId: btn.dataset.aid });
            else if (act === 'jump-cycle') this.jumpToCycle(Number(btn.dataset.ci));
            else if (act === 'jump') this.reveal(btn.dataset.anchor);
            else if (act === 'lens') this.setLens(btn.dataset.rmLens);
            else if (act === 'expand-all') this.expandAll(true);
            else if (act === 'collapse-all') this.expandAll(false);
            else if (act === 'problems-more') document.getElementById('rm-problems')?.classList.add('is-open');
            else if (act === 'follow') { this.follow = !this.follow; btn.setAttribute('aria-pressed', String(this.follow)); this.setExecutionStatus(this.runtimeStatus); }
            else if (act === 'find-step') this.stepFind(Number(btn.dataset.dir));
        }

        /** 줄을 보이게 한다 - 접힌 사이클 안이면 펼치고, 가운데로 굴려 잠깐 표시한다.
         *  focus: 그 줄의 첫 단추로 초점을 옮길지(찾기는 칸에 초점을 둬야 Enter로 이어서 넘길 수 있다). */
        reveal(anchorId, flash = true, focus = true) {
            const el = document.getElementById(anchorId);
            if (!el) return false;
            const parentItem = el.closest('.rm-steps')?.closest('.rm-item');
            if (parentItem) {
                const t = parentItem.querySelector(':scope > .rm-row .rm-toggle');
                if (t && t.getAttribute('aria-expanded') !== 'true') this._setExpanded(t, true);
            }
            if (this.lens === 'key' && el.classList.contains('is-plain')) this.setLens('all');
            const target = document.getElementById(anchorId);
            target.scrollIntoView({ block: 'center' });
            if (flash) {
                target.classList.remove('rm-flash');
                void target.offsetWidth;
                target.classList.add('rm-flash');
            }
            if (focus) target.querySelector('button')?.focus({ preventScroll: true });
            return true;
        }

        /** "▶ 사이클 ‘X’ 실행" 링크: 그 사이클의 스텝이 펼쳐진 자리(실행 흐름의 첫 자리, 없으면 흐름 밖)로 간다. */
        jumpToCycle(ci) {
            const first = this.model?.flow.find(r => r.kind === 'cycle' && r.cycleIndex === ci && r.repeatOf === null);
            const anchor = first ? `rm-flow-${first.index}` : `rm-out-${ci}`;
            const item = document.getElementById(anchor);
            const t = item?.querySelector(':scope > .rm-row .rm-toggle');
            if (t && t.getAttribute('aria-expanded') !== 'true') this._setExpanded(t, true);
            this.reveal(anchor);
        }

        // ── 찾기: 줄을 숨기지 않고 표시만(전체 실행 화면과 같은 방식). 접힌 사이클 안에서도 찾는다. ──
        _rows() {
            return [...this.root.querySelectorAll('#rm-flow [data-search], #rm-watches [data-search], #rm-outside [data-search]')];
        }

        _applyFind(scroll) {
            const input = document.getElementById('rm-find-input');
            const terms = (input?.value || '').trim().toLowerCase().split(/\s+/).filter(Boolean);
            const rows = this._rows();
            rows.forEach(r => r.classList.remove('is-find-match', 'is-find-current'));
            const matches = terms.length ? rows.filter(r => terms.every(t => (r.dataset.search || '').includes(t))) : [];
            if (!scroll && this._findIdx) {
                const keep = matches.findIndex(r => r.id === this._findIdx);
                if (keep >= 0) this._findCur = keep;
            }
            if (!(this._findCur >= 0 && this._findCur < matches.length)) this._findCur = 0;
            matches.forEach(r => r.classList.add('is-find-match'));
            const cur = matches[this._findCur];
            if (cur) cur.classList.add('is-find-current');
            this._findIdx = cur ? cur.id : null;
            this._findCount = matches.length;
            const count = document.getElementById('rm-find-count');
            if (count) count.textContent = !terms.length ? '' : matches.length ? `${this._findCur + 1} / ${matches.length}` : '0건';
            ['rm-find-prev', 'rm-find-next'].forEach(id => document.getElementById(id)?.toggleAttribute('disabled', matches.length < 2));
            if (scroll && cur) this.reveal(cur.id, false, false);
        }

        stepFind(dir) {
            if (!this._findCount) return;
            this._findCur = (((this._findCur || 0) + dir) % this._findCount + this._findCount) % this._findCount;
            this._applyFind(true);
            document.getElementById('rm-find-input')?.focus({ preventScroll: true });
        }

        _onFindKey(e) {
            if (e.key === 'Enter') { e.preventDefault(); this.stepFind(e.shiftKey ? -1 : 1); }
            else if (e.key === 'ArrowDown') { e.preventDefault(); this.stepFind(1); }
            else if (e.key === 'ArrowUp') { e.preventDefault(); this.stepFind(-1); }
            else if (e.key === 'Escape' && e.target.value) {
                e.preventDefault(); e.stopPropagation();
                e.target.value = ''; this._applyFind(false);
            }
        }

        // ── 실행 중 위치: 엔진이 보내는 sequence_index(전체 실행 자리) · cycle_index · step_index(실행되는 스텝 번호)
        //    · execution_position(사용자 지정 순서 안의 자리)로 줄을 찾는다. 다시 그리지 않고 표시만 바꾼다. ──
        setExecutionStatus(status) {
            this.runtimeStatus = status || null;
            if (!this.root) return;
            const running = !!(this.state && this.state.is_running && status);
            const followBtn = document.getElementById('rm-follow');
            if (followBtn) followBtn.hidden = !running;
            this.root.querySelectorAll('.is-running').forEach(el => el.classList.remove('is-running'));
            if (!running) return;
            const seqIdx = Number(status.sequence_index);
            const item = Number.isInteger(seqIdx) ? document.getElementById(`rm-flow-${seqIdx}`) : null;
            if (!item) return;
            item.classList.add('is-running');
            let step = null;
            if (item.dataset.ci !== '' && Number(item.dataset.ci) === Number(status.cycle_index)) {
                const exec = status.step_index, pos = status.execution_position;
                step = [...item.querySelectorAll('.rm-step[data-exec]')].find(r => Number(r.dataset.exec) === Number(exec)
                    && (pos === null || pos === undefined || Number(r.dataset.pos) === Number(pos)));
                if (step) step.classList.add('is-running');
            }
            const key = `${seqIdx}:${status.cycle_index}:${status.step_index}:${status.execution_position}`;
            if (this.follow && this.isVisible() && key !== this._lastFollowKey) {
                this._lastFollowKey = key;
                const t = item.querySelector(':scope > .rm-row .rm-toggle');
                if (step && t && t.getAttribute('aria-expanded') !== 'true') this._setExpanded(t, true);
                (step || item).scrollIntoView({ block: 'nearest' });
            }
        }
    }

    return { buildRunMap, renderRunMapHtml, RunMapView, executionOrder, isExecutable, stepEnabled };
});
