// SPDX-FileCopyrightText: 2026 ORNel
// SPDX-License-Identifier: GPL-3.0-only
/* 소요 시간 계산(2026-12-27). 액션·사이클·전체 실행에 걸리는 시간을 **설정과 최근 실행 기록**으로 계산한다.
 *
 * 규칙은 엔진(macro_core)과 같아야 한다: 대기 _calculate_action_wait_time · 반복 _action_loop_settings ·
 * 사이클 반복 _execute_cycle_logic_body · 전체 실행 항목 _macro_loop.
 *
 * 값: { lo, hi, open:[사유], avg }. 초 단위. open이 있으면 '미리 알 수 없는 시간이 더 있다'는 뜻이라 합계를 "…  이상"으로 쓴다 -
 * AI 판단이나 화면 찾기처럼 실행할 때마다 달라지는 시간을 정확한 값처럼 보이지 않는다.
 * 그런 액션도 한 번 실행하면 엔진이 잰 평균(state.action_times)이 있어 그 값을 쓴다. */
(function (root) {
    'use strict';

    const ZERO = () => ({ lo: 0, hi: 0, open: [], avg: false });
    const MAX_RUNS = 5000;                    // 수열 대기를 회차마다 더할 때의 상한(그 뒤는 평균으로)
    const JITTER = 0.1;                       // '매번 조금씩 다르게'가 액션 뒤 대기에 더하는 0~0.2초의 평균

    const add = (a, b) => ({ lo: a.lo + b.lo, hi: a.hi + b.hi, open: [...new Set([...a.open, ...b.open])], avg: a.avg || b.avg });
    const times = (a, n) => ({ lo: a.lo * n, hi: a.hi * n, open: a.open.slice(), avg: a.avg });
    const fixed = sec => ({ lo: Math.max(0, sec), hi: Math.max(0, sec), open: [], avg: false });
    const unknown = why => ({ lo: 0, hi: 0, open: [why], avg: false });

    function num(raw) {                       // 파이썬 float()와 같은 읽기(main.js _pyFloat와 같다)
        if (typeof raw === 'number') return raw;
        if (typeof raw === 'boolean') return Number(raw);
        if (typeof raw === 'string' && /^[+-]?(\d(_?\d)*(\.(\d(_?\d)*)?)?|\.\d(_?\d)*)([eE][+-]?\d(_?\d)*)?$/.test(raw.trim())) return Number(raw.trim().replace(/_/g, ''));
        return NaN;
    }
    function unitSec(unit) {
        const key = String(unit || '').trim().toLowerCase();
        if (['ms', '밀리초', 'millisecond', 'milliseconds', 'msec', 'msecs'].includes(key)) return 0.001;
        if (['m', 'min', 'mins', 'minute', 'minutes', '분'].includes(key)) return 60;
        if (['h', 'hr', 'hrs', 'hour', 'hours', '시간'].includes(key)) return 3600;
        return 1;
    }
    const or = (v, d) => (v === undefined ? d : v);

    /** 대기 한 번(회차 k). 엔진 _calculate_action_wait_time과 같은 판정. 기본값은 부르는 쪽이 채워 넘긴다. */
    function waitAt(w, k) {
        let base = num(w.interval) * unitSec(w.interval_unit);
        if (!Number.isFinite(base) || base < 0) base = 1;          // 엔진의 기본 대기(MacroEngine.interval)
        const mode = w.interval_mode || 'fixed';
        if (mode === 'random') {
            const lo = num(w.interval_min) * unitSec(w.interval_min_unit), hi = num(w.interval_max) * unitSec(w.interval_max_unit);
            if (!Number.isFinite(lo) || !Number.isFinite(hi)) return fixed(base);
            const a = Math.max(0, lo), b = Math.max(0, hi);
            return { lo: Math.min(a, b), hi: Math.max(a, b), open: [], avg: false };
        }
        if (mode === 'sequence') {
            const unit = unitSec(w.interval_unit), start = num(or(w.seq_start, 0)) * unit, step = num(or(w.seq_step, 0));
            let sec = base;
            if (w.sequence_type === 'custom') {
                const list = String(w.seq_custom || '').split(',').filter(x => x.trim()).map(num);
                if (list.length && list.every(Number.isFinite)) sec = list[k % list.length] * unit;
            } else if (w.sequence_type === 'geometric') sec = start * Math.pow(step, k);
            else sec = start + step * unit * k;
            return fixed(Number.isFinite(sec) && sec >= 0 ? sec : base);   // 0 아래로 줄어든 수열은 엔진도 고정 대기를 쓴다
        }
        if (mode === 'expr') return unknown('수식으로 정한 대기 시간');
        return fixed(base);
    }

    /** 전체 실행 한 줄의 대기(전체 회차 k). 엔진 _macro_loop: 음수는 0, 직접 입력 수열은 끝나면 마지막 값을 유지한다. */
    function itemWait(w, k) {
        if (w.interval_mode !== 'sequence') {
            const base = num(w.interval);
            return w.interval_mode === 'fixed' && !(base > 0) ? ZERO() : waitAt(w, 0);
        }
        const unit = unitSec(w.interval_unit), start = num(or(w.seq_start, 0)) * unit, step = num(or(w.seq_step, 0));
        let sec;
        if (w.sequence_type === 'custom') {
            const list = String(w.seq_custom || '').split(',').filter(x => x.trim()).map(num);
            sec = list.length ? list[Math.min(k, list.length - 1)] * unit : start;
        } else if (w.sequence_type === 'geometric') sec = start * Math.pow(step, k);
        else sec = start + step * unit * k;
        return fixed(Number.isFinite(sec) ? sec : 0);
    }

    /** 같은 일을 n번 하며 매번 뒤에 기다리는 시간의 합. */
    function repeated(one, wait, n) {
        let sum = ZERO();
        const m = Math.min(n, wait.interval_mode === 'sequence' ? MAX_RUNS : 1);
        for (let k = 0; k < m; k += 1) {
            const w = waitAt(wait, k);
            sum.lo += w.lo; sum.hi += w.hi; sum.open = [...new Set([...sum.open, ...w.open])];
        }
        if (m > 0 && n > m) sum = times(sum, n / m);
        return add(times(one, n), sum);
    }

    /** 반복 횟수(정수)·시간(초). 잘못된 값이면 엔진처럼 한 번. 사이클은 횟수를 그대로 견주므로 0이면 0번, 소수는 올림이다. */
    function loopOf(cfg, defaults) {
        const mode = or(cfg.loop_mode, defaults.mode);
        if (mode === 'count') {
            const n = num(or(cfg.loop_count, 1));
            if (defaults.cycle && Number.isFinite(n)) return { n: Math.max(0, Math.ceil(n)) };
            return { n: Number.isInteger(n) && n > 0 ? n : 1 };
        }
        if (mode === 'duration') {
            const sec = num(or(cfg.loop_duration, defaults.duration)) * unitSec(cfg.loop_duration_unit);
            return Number.isFinite(sec) && sec > 0 ? { seconds: sec } : { n: 1 };
        }
        return { n: 1 };
    }

    /** 정해진 시간 동안 반복: 다 되면 하던 한 번(뒤의 대기 포함)을 마저 끝내고 멈춘다.
     *  after(k) = k번째 실행 뒤의 대기, before(k) = k번째 실행 앞의 대기(사이클 반복 사이). */
    function during(sec, one, after, before) {
        if (one.open.length) return { lo: sec, hi: sec, open: one.open.filter(x => x.startsWith('‘')), avg: false };
        let lo = 0, longest = 0, exact = true;
        for (let k = 0; lo < sec - 1e-9; k += 1) {
            let run = after ? add(one, after(k)) : one;
            if (before && k > 0) run = add(run, before(k));
            exact = exact && !run.open.length && run.hi - run.lo < 1e-9;
            longest = Math.max(longest, run.hi + (before ? before(k + 1).hi : 0));     // 다음 한 번을 시작하면 그 앞의 대기까지 한다
            if (!exact || k >= MAX_RUNS || run.lo <= 0) return { lo: sec, hi: sec + (exact ? 0 : longest), open: [], avg: one.avg };
            lo += run.lo;
        }
        return { lo, hi: lo, open: [], avg: one.avg };
    }

    const nameOf = (action, label) => `‘${String(action.name || label || '이름 없는 액션')}’`;

    /** 액션을 한 번 실행하는 시간(뒤의 대기와 반복은 뺀다). ctx = { times: state.action_times, label(action) } */
    function actionOnce(action, ctx) {
        const a = action || {};
        const c = ctx || {};
        const measured = c.times && a.id ? c.times[a.id] : null;
        const seen = measured && Number.isFinite(measured.avg) ? { lo: measured.avg, hi: measured.avg, open: [], avg: true } : null;
        const varies = () => seen || unknown(nameOf(a, c.label && c.label(a)));
        let one;
        switch (a.type) {
            case 'single': case 'right': case 'middle': case 'scroll_up': case 'scroll_down': case 'key_down':
                one = ZERO(); break;
            case 'drag': {
                const sec = num(or(a.drag_duration, or(a.duration, 0.5)));
                one = a.input_mode === 'background' ? ZERO() : fixed(Number.isFinite(sec) ? sec : 0.5); break;
            }
            case 'multi': case 'record': {
                const R = c.review || root.RecordReview;
                if (!R) { one = varies(); break; }
                const inputMode = a.input_mode === 'background' ? 'background' : 'foreground';
                const planned = R.totalSeconds(R.eventsFromAction(a, { speed: a.playback_speed, inputMode }), { includeFinalWait: true });
                // 클릭마다 사진을 찾아 확인하는 녹화는 찾는 시간이 더 든다 - 잰 값이 있으면 그 값이 맞다.
                one = seen && (a.click_snaps || a.verify_clicks) ? seen : fixed(planned); break;
            }
            case 'text_edit': case 'paste': case 'notify': case 'close_window':
                one = seen || ZERO(); break;
            case 'screenshot': one = seen || fixed(0.3); break;
            case 'window_ctl': one = a.op === 'wait' ? varies() : (seen || ZERO()); break;
            case 'process_ctl': one = a.op === 'wait_exit' ? varies() : (seen || ZERO()); break;
            case 'capture_value': one = ['screen_text', 'qr', 'barcode'].includes(a.source) ? varies() : (seen || ZERO()); break;
            case 'run_command': one = a.wait === false ? (seen || ZERO()) : varies(); break;
            case 'launch': one = num(a.wait_window) > 0 ? varies() : (seen || ZERO()); break;
            case 'find_click': {
                if (a.repeat_mode !== 'duration') { one = varies(); break; }
                const d = num(or(a.repeat_duration, 10));
                one = fixed((d > 0 ? d : 10) * unitSec(a.repeat_duration_unit)); break;
            }
            default: one = varies();          // 웹페이지·앱 요소·파일·AI·모르는 종류
        }
        return a.retry_enabled && !one.open.length ? add(one, unknown(`${nameOf(a, c.label && c.label(a))}의 ‘실패하면 다시 시도’ 확인`)) : one;
    }

    /** 사이클 안의 액션 한 줄: (한 번 + 뒤의 대기) × 반복. 꺼진 줄은 0. */
    function stepTime(step, state, ctx) {
        const s = step && typeof step === 'object' ? step : { action_id: step };
        if (root.OrnelFlowchart ? !root.OrnelFlowchart.stepEnabled(s) : s.enabled === false) return ZERO();
        if (s.type === 'trigger') {
            const cond = ((state && state.conditions) || [])[s.cond_index];     // AI 판단은 '한 번만 확인'이어도 답을 기다린다
            if (!s.check_once || (cond && cond.cond_type === 'agent')) return unknown('조건을 기다리는 시간');
            const runs = [s.after_trigger, s.not_detected_action].some(x => x && !['resume', 'skip'].includes(x)) || !!s.target_type && s.target_type !== 'none';
            return runs ? unknown('조건에 따라 추가로 실행하는 액션') : ZERO();
        }
        if (s.type) return ZERO();
        const action = ((state && state.actions) || {})[s.action_id];
        if (!action) return ZERO();
        const one = actionOnce(action, ctx);
        if (state && state.use_antiban !== false) { one.lo += JITTER; one.hi += JITTER; }
        const wait = { interval_mode: or(s.interval_mode, 'fixed'), interval: or(s.interval, 1), interval_unit: s.interval_unit,
            interval_min: or(s.interval_min, 0.5), interval_min_unit: s.interval_min_unit, interval_max: or(s.interval_max, 2), interval_max_unit: s.interval_max_unit,
            sequence_type: s.sequence_type, seq_start: s.seq_start, seq_step: s.seq_step, seq_custom: s.seq_custom };
        const loop = loopOf(s, { mode: 'count', duration: 60 });
        return loop.seconds ? during(loop.seconds, one, k => waitAt(wait, k)) : repeated(one, wait, loop.n);
    }

    /** 사이클을 처음부터 끝까지 한 번(사이클 속성의 반복은 뺀다). */
    function cycleOnce(cycle, state, ctx) {
        let steps = (cycle && cycle.actions) || [];
        const F = root.OrnelFlowchart;
        if (F && String((cycle && cycle.action_order_str) || '').trim()) {     // 사용자 지정 실행 순서: 그 번호의 액션만, 적힌 횟수만큼
            const runs = steps.filter(st => F.isExecutable(st, (state && state.actions) || {}));
            steps = F.executionOrder(cycle, runs.length).map(({ execIndex }) => runs[execIndex]);
        }
        return steps.reduce((sum, st) => add(sum, stepTime(st, state, ctx)), ZERO());
    }

    /** 사이클 속성의 반복까지. */
    function cycleTime(cycle, state, ctx) {
        const c = cycle || {};
        const one = cycleOnce(c, state, ctx);
        const gap = { interval_mode: or(c.repeat_interval_mode, 'fixed'), interval: or(c.repeat_interval, 0), interval_unit: c.repeat_interval_unit,
            interval_min: or(c.repeat_interval_min, 0), interval_min_unit: c.repeat_interval_min_unit, interval_max: or(c.repeat_interval_max, 0), interval_max_unit: c.repeat_interval_max_unit,
            sequence_type: c.repeat_sequence_type, seq_start: c.repeat_seq_start, seq_step: c.repeat_seq_step, seq_custom: c.repeat_seq_custom };
        if (c.loop_mode === 'for_each') return add(one, unknown('목록의 항목 수에 따른 반복'));
        const loop = loopOf(c, { mode: 'once', duration: 1, cycle: true });
        const jitter = state && state.use_antiban !== false;                  // 사이 대기가 있으면 그 뒤에도 '매번 조금씩 다르게'가 붙는다
        const gapAt = k => { const w = waitAt(gap, k); return jitter && w.hi > 0 ? add(w, fixed(JITTER)) : w; };
        if (loop.seconds) return during(loop.seconds, one, null, k => gapAt(k - 1));
        if (loop.n === 0) return ZERO();
        if (loop.n === 1) return one;
        const gaps = repeated(ZERO(), gap, loop.n - 1);
        return add(times(one, loop.n), jitter && gaps.hi > 0 ? add(gaps, fixed(JITTER * (loop.n - 1))) : gaps);
    }

    /** 전체 실행의 한 줄(사이클·대기 트리거). 백그라운드 감시는 실행 순서의 시간이 아니라 0이다. */
    function itemTime(item, state, ctx, round = 0, cycleSum = null) {
        const it = item || {};
        if (it.type === 'trigger') return it.is_background ? ZERO() : stepTime(it, state, ctx);
        const cycle = ((state && state.cycles) || [])[num(or(it.cycle_index, 0))];
        if (!cycle || (it.type && it.type !== 'cycle')) return ZERO();
        const one = cycleSum || cycleTime(cycle, state, ctx);
        const wait = { interval_mode: or(it.interval_mode, 'fixed'), interval: or(it.interval, 0), interval_unit: it.interval_unit,
            interval_min: or(it.interval_min, 0), interval_min_unit: it.interval_min_unit, interval_max: or(it.interval_max, 0), interval_max_unit: it.interval_max_unit,
            sequence_type: it.sequence_type, seq_start: it.seq_start, seq_step: it.seq_step, seq_custom: it.seq_custom };
        const mode = or(it.loop_mode, 'once');
        let total;
        if (mode === 'duration') {
            const sec = num(or(it.loop_duration, 60)) * unitSec(it.loop_duration_unit);
            total = Number.isFinite(sec) && sec > 0 ? during(sec, one, () => itemWait(wait, round)) : ZERO();
        } else {
            const n = mode === 'count' ? Math.ceil(num(or(it.loop_count, 1))) : 1;
            if (!Number.isFinite(n) || n < 1) return ZERO();
            const w = itemWait(wait, round);  // 이 줄의 대기는 줄에 들어올 때 한 번 정해 그대로 쓴다
            total = times(add(one, w), n);
        }
        const after = num(or(it.after_loop_wait, 0));
        return after > 0 ? add(total, fixed(after)) : total;
    }

    /** 실행 순서를 처음부터 끝까지 한 번, 그리고 전체 반복까지(무한이면 all = null). */
    function runTime(sequence, state, ctx) {
        const once = (sequence || []).reduce((sum, it) => add(sum, itemTime(it, state, ctx)), ZERO());
        const g = (state && state.global_settings) || {};
        const mode = g.loop_mode == null ? 'infinite' : g.loop_mode;
        if (mode === 'count') {
            const n = Math.ceil(num(g.loop_count));
            if (!Number.isFinite(n) || n < 1) return { once, all: null, n };
            // 줄의 수열 대기는 전체 회차마다 달라진다 - 그런 줄만 회차별로 더한다.
            const varying = (sequence || []).filter(it => it && it.interval_mode === 'sequence' && (!it.type || it.type === 'cycle'));
            const same = (sequence || []).filter(it => !varying.includes(it)).reduce((sum, it) => add(sum, itemTime(it, state, ctx)), ZERO());
            const changing = varying.reduce((sum, it) => {
                const cycle = ((state && state.cycles) || [])[num(or(it.cycle_index, 0))];
                const one = cycle ? cycleTime(cycle, state, ctx) : ZERO();
                const m = Math.min(n, it.loop_mode === 'duration' ? 500 : 20000);
                let own = ZERO();
                for (let k = 0; k < m; k += 1) own = add(own, itemTime(it, state, ctx, k, one));
                if (n > m) own = add(own, add(times(itemTime(it, state, ctx, m, one), n - m), unknown('계속 달라지는 대기 시간')));
                return add(sum, own);
            }, ZERO());
            return { once, all: add(times(same, n), changing), n };
        }
        return { once, all: null, n: null };
    }

    // ── 화면 글 ─────────────────────────────────────────────
    const english = () => typeof UI_LOCALE !== 'undefined' && UI_LOCALE === 'en-US';

    function clock(sec) {
        const en = english();
        if (sec < 10) return en ? `${+sec.toFixed(1)}s` : `${+sec.toFixed(1)}초`;
        const r = Math.round(sec);
        if (r < 60) return en ? `${r}s` : `${r}초`;
        const h = Math.floor(r / 3600), m = Math.floor((h ? Math.round((r % 3600) / 60) * 60 : r % 3600) / 60), s = r % 60;
        if (h) { const hh = m === 60 ? h + 1 : h, mm = m === 60 ? 0 : m; return en ? `${hh}h${mm ? ` ${mm}m` : ''}` : `${hh}시간${mm ? ` ${mm}분` : ''}`; }
        return en ? `${m}m${s ? ` ${s}s` : ''}` : `${m}분${s ? ` ${s}초` : ''}`;
    }

    /** '약 1.1초' · '약 3초~5초' · '12초 이상' · '0.1초 미만' · '실행 전에는 알 수 없음' */
    function text(v) {
        const en = english();
        const small = v.open.length ? v.lo < 0.25 : v.hi < 0.05;     // '0초 이상'·'0.1초 이상'은 알려 주는 것이 없다
        if (v.open.length) {
            if (small) return en ? 'Unknown until run' : '실행 전에는 알 수 없음';
            return en ? `${clock(v.lo)} or more` : `${clock(v.lo)} 이상`;
        }
        if (small) return en ? 'Under 0.1s' : '0.1초 미만';
        const a = clock(v.lo), b = clock(v.hi);
        if (a === b) return en ? `About ${a}` : `약 ${a}`;
        return en ? `About ${a}–${b}` : `약 ${a}~${b}`;
    }

    /** 마우스를 올리면 나오는 설명: 무엇을 더한 값이고 무엇이 빠졌는가. */
    function why(v, what) {
        const en = english();
        const out = [en ? { action: 'Includes the wait after this action and its repeats.', bare: 'Time to run this action once. The wait after it is not included.', cycle: 'Total for the actions in this cycle, including waits and repeats.', run: 'Total for the run order from start to end.' }[what]
            : { action: '액션 뒤의 대기 시간과 반복 횟수를 포함한 시간입니다.', bare: '이 액션을 한 번 실행하는 시간입니다. 액션 뒤의 대기 시간은 포함하지 않습니다.', cycle: '사이클 안 액션의 시간, 대기 시간, 반복 횟수를 모두 더한 시간입니다.', run: '실행 순서를 처음부터 끝까지 실행하는 시간입니다.' }[what] || ''];
        if (v.avg) out.push(en ? 'Uses the average of recent runs.' : '최근 실행에서 측정한 평균 시간을 사용했습니다.');
        if (v.open.length) {
            const say = x => (en && root.t && !/^‘[^]*’$/.test(x) ? root.t(x) : x);      // ‘액션 이름’은 사용자가 지은 이름이라 그대로 둔다
            const names = v.open.slice(0, 5).map(say).join(', ') + (v.open.length > 5 ? (en ? ` and ${v.open.length - 5} more` : ` 외 ${v.open.length - 5}개`) : '');
            out.push(en ? `Not included because it changes with each run: ${names}.` : `실행할 때마다 달라져 포함하지 않은 시간: ${names}.`);
            if (v.open.some(x => /^‘[^]*’$/.test(x))) out.push(en ? 'Run it once to see the average time of that action.' : '매크로를 한 번 실행하면 액션의 평균 시간이 표시됩니다.');
        }
        return out.filter(Boolean).join('\n');
    }

    const ActionTime = { actionOnce, stepTime, cycleOnce, cycleTime, itemTime, runTime, text, why, clock };
    root.ActionTime = ActionTime;
    if (typeof module !== 'undefined' && module.exports) module.exports = ActionTime;
})(typeof window !== 'undefined' ? window : globalThis);
