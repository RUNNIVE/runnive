// SPDX-FileCopyrightText: 2026 ORNel
// SPDX-License-Identifier: GPL-3.0-only
// 녹화 검토·녹화 편집의 "보여 주는 단위".
//
// 녹화는 짧아도 이벤트가 수십~수백 개 나온다(마우스 이동은 시간·거리로 솎아도 초당 몇 개,
// 휠은 한 칸마다 하나). 예전 화면은 그 원본을 번호 순서대로 나열했고, 사용자는 좌표 숫자만
// 보고 "이게 필요한 건가"를 골라야 했다. 여기서는 **원본을 건드리지 않고** 보여 줄 때만
// 묶는다 - 연속된 이동은 경로 하나, 같은 방향 휠은 스크롤 한 번(×N), 이어 친 글자는 입력
// 하나. 묶음은 언제든 펼쳐 원본 이벤트를 볼 수 있고, 제외·삭제·편집은 전부 원본 번호로 한다.
//
// DOM 없이 도는 계산(묶기·요약·선택·표시 도형)은 node 테스트가 직접 부른다
// (tests/test_record_review.js). 아래쪽 ReviewView만 화면을 그린다.
(function (root, factory) {
    const api = factory();
    if (typeof module === 'object' && module.exports) module.exports = api;
    else root.RecordReview = api;
})(typeof globalThis !== 'undefined' ? globalThis : this, function () {
    'use strict';

    // 이만큼 입력이 없으면 "다른 장면"으로 본다 - 목록에 쉼 표시를 넣고 묶음도 여기서 끊는다.
    const IDLE_GAP_SEC = 1.5;

    const CLICK_TYPES = new Set(['left', 'right', 'middle', 'double']);
    // 재생이 누른 채로 그 시간만큼 기다리는 이벤트(macro_core의 녹화 재생). 다음 이벤트까지의
    // 대기는 "뗀 뒤부터"라서 시각을 되살릴 때 누른 시간을 더해야 한다.
    const HOLD_TYPES = new Set(['left', 'right', 'middle', 'drag', 'key_tap']);
    const actionEventDefaults = Object.freeze({
        buttons: 'left',
        intervals: 1,
        interval_units: 's',
        keys: '',
        durations: 100,
        paths: null,
        click_snap_slots: null,
    });
    // 스크롤·타이핑 도중 손이 살짝 움직여 생긴 이동은 이 거리 안이면 같은 행동으로 본다.
    const JITTER_PX = 48;
    const KEY_TYPES = new Set(['key_tap', 'key_down', 'key_up']);
    const MODIFIER_KEYS = new Set([
        'ctrl', 'left ctrl', 'right ctrl', 'control', 'shift', 'left shift', 'right shift',
        'alt', 'left alt', 'right alt', 'alt gr', 'windows', 'left windows', 'right windows',
        'cmd', 'command', 'win',
    ]);

    // 목록에서 "같은 유형 고르기"와 요약 숫자가 쓰는 큰 분류.
    const CATEGORIES = ['click', 'drag', 'scroll', 'move', 'key'];
    const CATEGORY_LABEL = { click: '클릭', drag: '드래그', scroll: '스크롤', move: '이동', key: '키보드', other: '기타' };

    const CLICK_LABEL = { left: '좌클릭', right: '우클릭', middle: '휠 클릭', double: '더블클릭' };

    function escHtml(value) {
        return String(value == null ? '' : value)
            .replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;')
            .replace(/"/g, '&quot;').replace(/'/g, '&#39;');
    }

    function num(value) {
        const n = Number(value);
        return Number.isFinite(n) ? n : null;
    }

    // 저장된 단위 표기(옛 파일의 '초'·'밀리초' 포함)를 초 배수로. macro_core.unit_to_seconds_multiplier와 같은 뜻.
    function unitSeconds(unit) {
        const key = String(unit == null ? '' : unit).trim().toLowerCase();
        if (['ms', '밀리초', 'millisecond', 'milliseconds', 'msec', 'msecs'].includes(key)) return 0.001;
        if (['m', '분', 'min', 'mins', 'minute', 'minutes'].includes(key)) return 60;
        if (['h', '시간', 'hr', 'hrs', 'hour', 'hours'].includes(key)) return 3600;
        return 1;
    }

    // 화면의 단위 선택칸(ms/s/m)에 맞춘 표기. 값 자체를 바꾸는 게 아니라 "어느 칸을 켤지"만 정한다.
    function unitChoice(unit) {
        const m = unitSeconds(unit);
        if (m === 0.001) return 'ms';
        if (m === 60) return 'm';
        if (m === 3600) return 'h';
        return 's';
    }

    function fmtTime(sec) {
        if (sec == null || !Number.isFinite(sec)) return '—';
        const s = Math.max(0, sec);
        const m = Math.floor(s / 60);
        const rest = s - m * 60;
        return `${String(m).padStart(2, '0')}:${rest.toFixed(1).padStart(4, '0')}`;
    }

    function fmtSeconds(sec) {
        if (sec == null || !Number.isFinite(sec)) return '';
        if (sec < 1) return `${Math.round(sec * 1000)}ms`;
        return `${sec < 10 ? sec.toFixed(1) : Math.round(sec)}초`;
    }

    function keyTitle(key) {
        const k = String(key || '').trim();
        if (!k) return '키';
        const lower = k.toLowerCase();
        const named = { ctrl: 'Ctrl', control: 'Ctrl', shift: 'Shift', alt: 'Alt', 'alt gr': 'AltGr',
            windows: 'Win', win: 'Win', cmd: 'Cmd', enter: 'Enter', space: 'Space', tab: 'Tab',
            backspace: 'Backspace', esc: 'Esc', escape: 'Esc', delete: 'Delete', up: '↑', down: '↓',
            left: '←', right: '→', 'page up': 'PageUp', 'page down': 'PageDown', home: 'Home', end: 'End',
            'volume up': '음량 올림', 'volume down': '음량 내림', 'volume mute': '음소거', 'play/pause media': '재생/일시정지',
            'next track': '다음 곡', 'previous track': '이전 곡', 'stop media': '재생 정지' };
        const stripped = lower.replace(/^(left|right) /, '');
        if (isImeToggle(lower)) return '한/영';
        if (named[lower]) return named[lower];
        if (named[stripped] && MODIFIER_KEYS.has(lower)) return named[stripped];
        if (k.length === 1) return k.toUpperCase();
        return k.charAt(0).toUpperCase() + k.slice(1);
    }

    // 한/영 전환 키. 키보드 훅은 이 키를 'ime hangul mode'라고 부른다(실측).
    const IME_TOGGLE_KEYS = new Set(['ime hangul mode', 'hangul', 'hanguel', '한/영', 'kana']);

    // 한국어 자판에서는 오른쪽 Alt가 한/영 키다(키보드 훅은 'right alt'라고 부른다 - 2026-11-08 실측).
    // 녹화의 자판과 시작할 때의 한/영 상태는 목록을 만들 때(eventsFromPending·eventsFromAction) 정한다.
    const imeContext = { koreanLayout: false, startHangul: null };

    function setImeContext(layout, startHangul) {
        imeContext.koreanLayout = String(layout || '') === '0412';
        imeContext.startHangul = typeof startHangul === 'boolean' ? startHangul : null;   // 모르면 null
    }

    function isImeToggle(key) {
        const k = String(key || '').trim().toLowerCase();
        return IME_TOGGLE_KEYS.has(k) || (imeContext.koreanLayout && k === 'right alt');
    }

    // 두벌식 자판 글쇠 → 한글. 녹화는 "눌린 글쇠"를 기록하므로 한글로 친 "안녕"도 dkssud로
    // 남는다(재생은 한/영 전환까지 그대로 눌러 다시 "안녕"이 된다 - 실측). 목록에서 알아볼 수
    // 있게 **보여 줄 때만** 한글로 읽어 준다. 녹화 당시 한글 상태였는지는 알 수 없으므로
    // "한글이면 …"이라고만 말한다.
    const DUBEOL = {
        r: 'ㄱ', R: 'ㄲ', s: 'ㄴ', e: 'ㄷ', E: 'ㄸ', f: 'ㄹ', a: 'ㅁ', q: 'ㅂ', Q: 'ㅃ', t: 'ㅅ', T: 'ㅆ',
        d: 'ㅇ', w: 'ㅈ', W: 'ㅉ', c: 'ㅊ', z: 'ㅋ', x: 'ㅌ', v: 'ㅍ', g: 'ㅎ',
        k: 'ㅏ', o: 'ㅐ', O: 'ㅒ', i: 'ㅑ', j: 'ㅓ', p: 'ㅔ', P: 'ㅖ', u: 'ㅕ', h: 'ㅗ', y: 'ㅛ',
        n: 'ㅜ', b: 'ㅠ', m: 'ㅡ', l: 'ㅣ',
    };
    const CHO = 'ㄱㄲㄴㄷㄸㄹㅁㅂㅃㅅㅆㅇㅈㅉㅊㅋㅌㅍㅎ';
    const JUNG = 'ㅏㅐㅑㅒㅓㅔㅕㅖㅗㅘㅙㅚㅛㅜㅝㅞㅟㅠㅡㅢㅣ';
    const JONG = ['', 'ㄱ', 'ㄲ', 'ㄳ', 'ㄴ', 'ㄵ', 'ㄶ', 'ㄷ', 'ㄹ', 'ㄺ', 'ㄻ', 'ㄼ', 'ㄽ', 'ㄾ', 'ㄿ', 'ㅀ',
        'ㅁ', 'ㅂ', 'ㅄ', 'ㅅ', 'ㅆ', 'ㅇ', 'ㅈ', 'ㅊ', 'ㅋ', 'ㅌ', 'ㅍ', 'ㅎ'];
    const VOWEL_PAIR = { 'ㅗㅏ': 'ㅘ', 'ㅗㅐ': 'ㅙ', 'ㅗㅣ': 'ㅚ', 'ㅜㅓ': 'ㅝ', 'ㅜㅔ': 'ㅞ', 'ㅜㅣ': 'ㅟ', 'ㅡㅣ': 'ㅢ' };
    const JONG_PAIR = { 'ㄱㅅ': 'ㄳ', 'ㄴㅈ': 'ㄵ', 'ㄴㅎ': 'ㄶ', 'ㄹㄱ': 'ㄺ', 'ㄹㅁ': 'ㄻ', 'ㄹㅂ': 'ㄼ',
        'ㄹㅅ': 'ㄽ', 'ㄹㅌ': 'ㄾ', 'ㄹㅍ': 'ㄿ', 'ㄹㅎ': 'ㅀ', 'ㅂㅅ': 'ㅄ' };
    const JONG_SPLIT = Object.fromEntries(Object.entries(JONG_PAIR).map(([k, v]) => [v, [k[0], k[1]]]));

    function dubeolsikToHangul(keys) {
        let out = '';
        let cho = '', jung = '', jong = '';
        const flush = () => {
            if (cho && jung) out += String.fromCharCode(0xAC00 + (CHO.indexOf(cho) * 21 + JUNG.indexOf(jung)) * 28 + JONG.indexOf(jong));
            else out += cho + jung + jong;
            cho = ''; jung = ''; jong = '';
        };
        for (const ch of keys) {
            const jamo = DUBEOL[ch] || DUBEOL[ch.toLowerCase()];
            if (!jamo) { flush(); out += ch; continue; }
            const isVowel = JUNG.includes(jamo);
            if (!isVowel) {
                if (cho && jung && !jong && JONG.includes(jamo)) jong = jamo;
                else if (jong && JONG_PAIR[jong + jamo]) jong = JONG_PAIR[jong + jamo];
                else if (!cho && !jung) cho = jamo;
                else { flush(); cho = jamo; }
            } else if (jong) {
                // 받침이 다음 글자의 첫소리로 넘어간다(안+ㅕ → 아녀가 아니라 "안녕"의 녀처럼).
                const split = JONG_SPLIT[jong];
                const next = split ? split[1] : jong;
                jong = split ? split[0] : '';
                flush();
                cho = next; jung = jamo;
            } else if (jung && VOWEL_PAIR[jung + jamo]) {
                jung = VOWEL_PAIR[jung + jamo];
            } else if (cho && !jung) {
                jung = jamo;
            } else {
                flush(); jung = jamo;
            }
        }
        flush();
        return out;
    }

    function isModifier(key) {
        return MODIFIER_KEYS.has(recordedKeyIdentity(key));
    }

    // 글자를 치는 키. 빠르게 치면(한글은 특히) 앞 키를 떼기 전에 다음 키가 내려가 탭이 아니라 누름·뗌으로 남는다 -
    // 그것도 글자 입력으로 묶는다(2026-11-08 실제 키보드: '안녕'이 'D 누름'·'K 누름'… 낱개로 나왔다).
    function isTextKey(ev) {
        if (!['key_tap', 'key_down', 'key_up'].includes(ev.type)) return false;
        const k = String(ev.key || '');
        return (k.length === 1 && k.trim() !== '') || k.toLowerCase() === 'space';
    }

    function categoryOf(type) {
        if (type === 'move') return 'move';
        if (type === 'scroll_up' || type === 'scroll_down') return 'scroll';
        if (CLICK_TYPES.has(type)) return 'click';
        if (type === 'drag' || type === 'drag_end') return 'drag';
        if (KEY_TYPES.has(type)) return 'key';
        return 'other';
    }

    function eventLabel(ev) {
        const t = ev.type;
        if (t === 'move') return '마우스 이동';
        if (CLICK_LABEL[t]) return CLICK_LABEL[t];
        if (t === 'scroll_up') return '위로 스크롤';
        if (t === 'scroll_down') return '아래로 스크롤';
        if (t === 'drag') return ev.ex != null ? '드래그' : '드래그 시작';
        if (t === 'drag_end') return '드래그 끝';
        if (t === 'key_tap') return ev.key ? `${keyTitle(ev.key)} 키` : '키 입력';
        if (t === 'key_down') return `${keyTitle(ev.key)} 누름`;
        if (t === 'key_up') return `${keyTitle(ev.key)} 뗌${ev.syntheticRelease ? ' (녹화 종료)' : ''}`;
        return t || '알 수 없음';
    }

    function pointText(x, y) {
        return (x == null || y == null) ? '' : `${Math.round(x)},${Math.round(y)}`;
    }

    function eventChip(ev) {
        const c = categoryOf(ev.type);
        if (c === 'scroll') return ev.type === 'scroll_up' ? '스크롤↑' : '스크롤↓';
        return CATEGORY_LABEL[c];
    }

    function eventMeta(ev) {
        const c = categoryOf(ev.type);
        if (c === 'key') return '';
        if (ev.type === 'drag' && ev.ex != null) return `${pointText(ev.x, ev.y)} → ${pointText(ev.ex, ev.ey)}`;
        return pointText(ev.x, ev.y);
    }

    // ── 원본 → 표시용 이벤트 ─────────────────────────────────────────────
    // 두 곳에서 온다: 녹화 직후 대기 버퍼(/api/record/pending, 실제 시각이 있다)와
    // 저장된 화면 녹화 액션(평행 배열, 시각은 대기시간을 더해 되살린다).

    function eventsFromPending(list, info) {
        setImeContext(info && info.keyboard_layout, info && info.ime_hangul);
        const events = (Array.isArray(list) ? list : []).map((raw, p) => {
            const type = String(raw.type || '');
            const t = raw.t == null ? null : num(raw.t);
            const dur = num(raw.duration_ms) || 0;
            const holds = HOLD_TYPES.has(type);
            const ev = {
                i: Number.isInteger(raw.index) ? raw.index : p,
                type, x: num(raw.x), y: num(raw.y), ex: num(raw.end_x), ey: num(raw.end_y),
                key: raw.key || '', dur, t,
                syntheticRelease: raw.synthetic_release === true,
                path: Array.isArray(raw.path) ? raw.path : null,
            };
            ev.end = t == null ? null : t + (holds ? dur / 1000 : 0);
            return ev;
        });
        const { gapsBefore } = inputTimeline(events);
        for (const event of events) event.capturedGapBefore = gapsBefore.get(event.i) ?? 0;
        return events;
    }

    function recordedDelay(value, fallback) {
        if (typeof value !== 'number' && (typeof value !== 'string' || !value.trim())) return fallback;
        const delay = num(value);
        return delay != null && delay >= 0 ? delay : fallback;
    }

    function recordedSpeed(value) {
        return recordedDelay(value, 1) || 1;
    }

    function eventsFromAction(action, playback = null) {
        const speed = playback ? recordedSpeed(playback.speed) : 1;
        const inputMode = playback?.inputMode;
        const a = action || {};
        setImeContext(a.keyboard_layout, a.ime_hangul);
        const coords = Array.isArray(a.coords) ? a.coords : [];
        const buttons = Array.isArray(a.buttons) ? a.buttons : [];
        const keys = Array.isArray(a.keys) ? a.keys : [];
        const durations = Array.isArray(a.durations) ? a.durations : [];
        const intervals = Array.isArray(a.intervals) ? a.intervals : [];
        const units = Array.isArray(a.interval_units) ? a.interval_units : [];
        const paths = Array.isArray(a.paths) ? a.paths : [];
        const out = [];
        let t = 0;
        for (let i = 0; i < coords.length; i += 1) {
            const c = Array.isArray(coords[i]) ? coords[i] : [];
            const type = buttons[i] || actionEventDefaults.buttons;
            const dur = recordedDelay(durations[i], actionEventDefaults.durations);
            const interval = recordedDelay(intervals[i], actionEventDefaults.intervals);
            const unit = units[i] || actionEventDefaults.interval_units;
            const holds = HOLD_TYPES.has(type);
            // 드래그 끝점은 따로 저장돼 있다. 재생 시간을 계산할 때도 끝점을 쓴다.
            const end = type === 'drag' && buttons[i + 1] === 'drag_end' && Array.isArray(coords[i + 1])
                ? coords[i + 1] : [];
            const ev = {
                i, type, x: num(c[0]), y: num(c[1]), ex: num(end[0]), ey: num(end[1]),
                key: keys[i] || actionEventDefaults.keys, dur, t, interval, unit,
                path: Array.isArray(paths[i]) ? paths[i] : actionEventDefaults.paths,
            };
            const hold = playback ? playbackHoldSeconds(ev, speed, inputMode) : (holds ? dur / 1000 : 0);
            if (type === 'key_down' && inputMode === 'background') ev.instantKeyPress = true;
            ev.end = t + hold;
            ev.waitEnd = ev.end + interval * unitSeconds(unit) / speed;
            out.push(ev);
            t = ev.waitEnd;
        }
        return out;
    }

    // Match macro_core._recorded_key_identity and retain the stored spelling for editing.
    const recordedKeyAliases = new Map([
        ['arrowup', 'up'], ['arrowdown', 'down'], ['arrowleft', 'left'], ['arrowright', 'right'],
        ['spacebar', 'space'], ['escape', 'esc'], ['meta', 'windows'], ['os', 'windows'], ['win', 'windows'],
        ['altgraph', 'alt gr'], ['contextmenu', 'menu'], ['apps', 'menu'], ['printscreen', 'print screen'],
        ['pagedown', 'page down'], ['pageup', 'page up'], ['scrolllock', 'scroll lock'],
        ['numlock', 'num lock'], ['capslock', 'caps lock'], ['hangulmode', 'hangeul'],
        ['hanjamode', 'hanja'], ['del', 'delete'],
        ['audiovolumeup', 'volume up'], ['audiovolumedown', 'volume down'], ['audiovolumemute', 'volume mute'],
        ['mediaplaypause', 'play/pause media'], ['mediatracknext', 'next track'],
        ['mediatrackprevious', 'previous track'], ['mediastop', 'stop media'],
        ['ctrl', 'left ctrl'], ['control', 'left ctrl'],
        ['left control', 'left ctrl'], ['right control', 'right ctrl'],
    ]);

    function recordedKeyIdentity(value) {
        const raw = String(value || '');
        const name = raw === ' ' ? 'space' : raw.trim().toLowerCase();
        return recordedKeyAliases.get(name) ?? name;
    }

    // 한 키의 누름·자동 반복은 같은 뗌을 공유한다. 드래그는 시작과 끝을 함께 다룬다.
    function pairedInputGroups(events) {
        const groups = [];
        const open = new Map();
        events.forEach((ev, p) => {
            const key = recordedKeyIdentity(ev.key);
            if (ev.type === 'key_down' && key) {
                if (!open.has(key)) open.set(key, []);
                open.get(key).push(ev.i);
            } else if (ev.type === 'key_up' && open.has(key)) {
                groups.push([...open.get(key), ev.i]);
                open.delete(key);
            } else if (ev.type === 'drag_end' && p > 0 && events[p - 1].type === 'drag') {
                groups.push([events[p - 1].i, ev.i]);
            }
        });
        return groups;
    }

    function pairPartners(events) {
        const pairs = new Map();
        for (const group of pairedInputGroups(events)) {
            const end = group[group.length - 1];
            for (const index of group) pairs.set(index, index === end ? group[0] : end);
        }
        return pairs;
    }

    function markCapturedWaits(segment, gapsBefore) {
        // Sort a temporary list to keep the review list's original row numbers on the timeline.
        segment.sort((a, b) => a.start - b.start);
        let latest = null;
        for (const slot of segment) {
            if (latest && slot.start > latest.end) {
                latest.waitStart = latest.end;
                latest.waitEnd = slot.start;
                gapsBefore.set(slot.i, slot.start - latest.end);
            }
            if (!latest || slot.end >= latest.end) latest = slot;
        }
        segment.length = 0;
    }

    function inputTimeline(events) {
        const pairs = pairPartners(events);
        const byIndex = new Map(events.map(event => [event.i, event]));
        const captured = !events.some(event => event.waitEnd !== undefined);
        const segment = [];
        const slots = [];
        const gapsBefore = new Map();
        let total = 0;
        for (let index = 0; index < events.length; index += 1) {
            const event = events[index];
            const start = event.t;
            if (!Number.isFinite(start) || start < 0) {
                markCapturedWaits(segment, gapsBefore);
                continue;
            }
            const observedEnd = Number.isFinite(event.end) ? Math.max(start, event.end) : start;
            const release = event.type === 'key_down' && !event.instantKeyPress
                ? byIndex.get(pairs.get(event.i)) : null;
            const end = release && Number.isFinite(release.t)
                ? Math.max(start, release.t)
                : (HOLD_TYPES.has(event.type) ? observedEnd : start);
            const next = index + 1 < events.length ? events[index + 1].t : event.waitEnd;
            const waitEnd = !captured && !release && Number.isFinite(next)
                ? Math.max(observedEnd, next) : observedEnd;
            total = Math.max(total, end, waitEnd);
            const slot = { i: event.i, start, end, waitStart: observedEnd, waitEnd, label: eventLabel(event) };
            slots.push(slot);
            if (captured) segment.push(slot);
        }
        markCapturedWaits(segment, gapsBefore);
        return { total, slots, untimed: events.length - slots.length, gapsBefore };
    }

    function withPairs(events, indices) {
        const out = new Set(indices);
        for (const group of pairedInputGroups(events)) {
            if (group.some(index => out.has(index))) group.forEach(index => out.add(index));
        }
        return out;
    }

    // ── 지운 자리 ─────────────────────────────────────────────────────────
    // 화면을 바꿀 수 있는 입력(클릭·키·스크롤·드래그)을 지웠는데 뒤에 동작이 남으면, 재생할 때 화면이
    // 녹화 때와 달라 뒤 동작이 엉뚱한 곳을 누를 수 있다. 그 자리를 '지운 자리'로 남겨 경고한다.
    // 이동만 지운 것은 화면을 바꾸지 않으니 세지 않는다. 자리는 남은 이벤트 목록과 나란한 배열
    // (그 이벤트 **앞**에서 지운 것의 종류별 개수, 없으면 null)로 들고 다닌다.
    const HOLE_LABEL = {
        click: n => `클릭 ${n}개`, key: n => `키 입력 ${n}개`, scroll: n => `스크롤 ${n}개`, drag: n => `드래그 ${n}개`,
    };

    function holeKindOf(ev) {
        const c = categoryOf(ev.type);
        if (c === 'click' || c === 'scroll') return c;
        if (ev.type === 'drag') return 'drag';          // 드래그 끝은 시작과 한 동작이다
        if (c === 'key' && ev.type !== 'key_up') return 'key';
        return null;
    }

    function mergeHole(a, b) {
        if (!a) return b ? { ...b } : null;
        if (!b) return { ...a };
        const out = { ...a };
        Object.entries(b).forEach(([k, v]) => { out[k] = (out[k] || 0) + v; });
        return out;
    }

    /** events에서 drop(원본 번호 집합)을 지운 뒤의 지운 자리 배열(남은 이벤트와 나란함). previous는 지우기 전 배열.
     *  맨 끝에서 지운 것은 뒤에 기대는 동작이 없으니 자리로 남기지 않는다.
     *  자리마다 세지 않는 칸 at(앞 입력의 끝부터 이 이벤트까지에서 첫 입력을 지운 때, 0~1)을 붙인다 - 그때에 다시 넣는 데 쓴다.
     *  pull: 뒤 입력을 당기는 삭제. 지운 입력의 대기는 없어지므로 앞 입력에 남는 대기만으로 비율을 낸다. */
    function holesAfterDelete(events, drop, previous = [], { pull = false } = {}) {
        const out = [];
        let pending = null;
        let from = null;            // 이번 자리에서 처음 지운 입력의 시각
        let last = null;            // 바로 앞에 남는 이벤트
        let removed = false;        // 그 뒤로 지운 것이 있다
        events.forEach((ev, p) => {
            const carried = previous[p] || null;
            const gapStart = events[p - 1]?.end;
            const times = [from, carried?.at == null ? null : gapStart + (ev.t - gapStart) * carried.at];
            if (drop.has(ev.i)) {
                removed = true;
                pending = mergeHole(pending, carried);
                const kind = holeKindOf(ev);
                if (kind) {
                    pending = mergeHole(pending, { [kind]: 1 });
                    times.push(ev.t);
                }
            }
            const known = times.filter(t => t != null && Number.isFinite(t));
            from = known.length ? Math.min(...known) : null;
            if (drop.has(ev.i)) return;
            const hole = mergeHole(carried, pending);
            const gapEnd = pull && removed ? last?.waitEnd : ev.t;
            if (hole && from != null && last && gapEnd > last.end) {
                Object.defineProperty(hole, 'at', { value: Math.min(1, Math.max(0, (from - last.end) / (gapEnd - last.end))) });
            }
            out.push(hole);
            pending = null;
            from = null;
            removed = false;
            last = ev;
        });
        return out;
    }

    // 서버(window_utils.is_hangul_toggle_key)가 아는 이름과 같다.
    const HANGUL_TOGGLE_NAMES = new Set(['hangul', 'hanguel', 'hangeul', 'han/yeong', '한/영', 'ime hangul mode', 'right alt']);

    /** 편집에서 지운 한/영 때문에 남은 녹화가 반대 상태에서 시작하는가. ime_hangul은 녹화의 첫 키 때 상태다
     *  (macro_core의 split_record_action_at·_hangul_flipped_before_first_key와 같은 규칙).
     *  opened: 연 때의 buttons·keys, original: 지금 칸 → 연 때 번호(새로 넣은 것은 null), buttons: 지금 종류. */
    function hangulFlipped(opened, original, buttons) {
        const pressed = type => type === 'key_tap' || type === 'key_down';
        // 맨 앞 키를 새로 넣었으면 그 키가 상태를 정하는지 알 수 없다 - 녹화 때 상태를 그대로 둔다.
        const first = original[buttons.findIndex(pressed)];
        if (first == null) return false;
        const left = new Set(original);
        const held = new Set();
        let taps = 0;
        for (let i = 0; i < first; i += 1) {
            const type = opened.buttons?.[i];
            const key = opened.keys?.[i];
            const name = recordedKeyIdentity(key);
            if (type === 'key_up') held.delete(name);
            if (!pressed(type)) continue;
            if (!left.has(i) && !held.has(name) && HANGUL_TOGGLE_NAMES.has(String(key || '').trim().toLowerCase())) taps += 1;
            if (type === 'key_down') held.add(name);
        }
        return taps % 2 === 1;
    }

    /** 경고할 지운 자리 → Map(원본 번호 → 개수). 뒤에 이동만 남았으면 어긋날 것이 없어 뺀다. */
    function activeHoles(events, holes) {
        const found = [];
        let later = false;
        for (let p = events.length - 1; p >= 0; p -= 1) {
            if (categoryOf(events[p].type) !== 'move') later = true;
            if (holes && holes[p] && later) found.push([events[p].i, holes[p]]);
        }
        return new Map(found.reverse());
    }

    function holeText(hole) {
        return Object.keys(HOLE_LABEL).filter(k => hole && hole[k]).map(k => HOLE_LABEL[k](hole[k])).join(' · ');
    }

    // 입력 범위는 마지막 입력 끝까지, 액션 예상 시간은 그 뒤에 저장된 대기까지 센다.
    function totalSeconds(events, { includeFinalWait = false } = {}) {
        const last = events[events.length - 1];
        if (includeFinalWait && Number.isFinite(last?.waitEnd)) return last.waitEnd;
        return Math.max(0, last?.end ?? 0);
    }

    function playbackHoldSeconds(event, speed, inputMode) {
        if (!HOLD_TYPES.has(event.type)) return 0;
        if (inputMode === 'background' && (event.type === 'key_tap' || event.type === 'drag')) return 0;

        const hold = event.dur / 1000 / speed;
        if (event.type === 'drag') {
            // An adjacent release supplies the second point when no path was saved.
            const hasEnd = event.ex != null && event.ey != null;
            const pointCount = event.path?.length || (hasEnd ? 2 : 0);
            if (pointCount === 1) return 0;
            if (pointCount > 1) return Math.max(0.05, Math.min(10, hold));
        }
        return hold;
    }

    function playbackSeconds(events, speed, inputMode) {
        let seconds = 0;
        for (const event of events) {
            seconds += playbackHoldSeconds(event, speed, inputMode);
            seconds += event.interval * unitSeconds(event.unit) / speed;
        }
        return seconds;
    }

    // ── 묶기 ─────────────────────────────────────────────────────────────

    function gapBeforeEvent(event, previousEnd) {
        if (event.capturedGapBefore != null) return event.capturedGapBefore;
        return previousEnd != null && event.t != null ? Math.max(0, event.t - previousEnd) : 0;
    }

    function groupKindOf(ev) {
        const c = categoryOf(ev.type);
        if (c === 'key') return isTextKey(ev) ? 'text' : 'key';
        return c;
    }

    // Ctrl을 누른 채 C를 친 녹화는 key_down(ctrl) · key_tap(c) · key_up(ctrl) 세 줄이 된다
    // (macro_core의 키 녹화 주석 참고). 사이가 전부 키 이벤트면 단축키 하나로 보여 준다.
    // 마우스가 끼어 있으면(Shift+클릭) 묶지 않는다 - 그건 두 동작을 함께 본 것이 맞다.
    function shortcutEnd(events, p) {
        const key = recordedKeyIdentity(events[p].key);
        for (let q = p + 1; q < events.length; q += 1) {
            const ev = events[q];
            if (categoryOf(ev.type) !== 'key') return -1;
            if (ev.type === 'key_up' && recordedKeyIdentity(ev.key) === key) return q > p + 1 ? q : -1;
        }
        return -1;
    }

    function groupEvents(events, { gapSec = IDLE_GAP_SEC, breakBefore = null } = {}) {
        const groups = [];
        let cur = null;
        let segment = 0;
        let prevEnd = null;

        const open = (kind, ev, gap) => {
            cur = {
                id: `g${ev.i}`, kind, category: kind === 'text' || kind === 'key' || kind === 'shortcut' ? 'key' : kind,
                indices: [ev.i], events: [ev], segment, gapBefore: gap,
            };
            groups.push(cur);
            return cur;
        };

        for (let p = 0; p < events.length; p += 1) {
            const ev = events[p];
            const gap = gapBeforeEvent(ev, prevEnd);
            if (gap >= gapSec && groups.length) { segment += 1; cur = null; }
            if (breakBefore && breakBefore.has(ev.i)) cur = null;   // 지운 자리를 사이에 둔 이동은 한 묶음이 아니다

            if (ev.type === 'key_down' && isModifier(ev.key)) {
                const q = shortcutEnd(events, p);
                if (q > p) {
                    const g = open('shortcut', ev, gap);
                    for (let r = p + 1; r <= q; r += 1) { g.indices.push(events[r].i); g.events.push(events[r]); }
                    cur = null;
                    prevEnd = events[q].end != null ? events[q].end : prevEnd;
                    p = q;
                    continue;
                }
            }

            // 스크롤·타이핑 도중 손이 살짝 움직여 생긴 이동이 같은 행동을 끊지 않게 한다. 조건을
            // 모두 만족할 때만 흡수한다: 이동이 전부 가까이(JITTER_PX) 있고, 사이에 쉼이 없고,
            // 이동 바로 뒤가 같은 방향 스크롤 / 이어지는 글자다. 클릭·드래그·반대 방향은 끊는다.
            if (ev.type === 'move' && cur && (cur.kind === 'scroll' || cur.kind === 'text')) {
                const q = absorbEnd(events, p, cur, prevEnd, gapSec);
                if (q > p) {
                    for (let r = p; r < q; r += 1) { cur.indices.push(events[r].i); cur.events.push(events[r]); }
                    const last = events[q - 1];
                    if (last.end != null) prevEnd = last.end; else if (last.t != null) prevEnd = last.t;
                    p = q - 1;
                    continue;
                }
            }

            const kind = groupKindOf(ev);
            const joins = cur && (
                (kind === 'move' && cur.kind === 'move')
                || (kind === 'scroll' && cur.kind === 'scroll' && cur.events[0].type === ev.type)
                || (kind === 'text' && cur.kind === 'text')
                || (ev.type === 'drag_end' && cur.kind === 'drag' && cur.events.length === 1
                    && cur.events[0].type === 'drag'));
            if (joins) { cur.indices.push(ev.i); cur.events.push(ev); }
            else open(kind, ev, gap);
            if (!['move', 'scroll', 'text', 'drag'].includes(kind)) cur = null;
            if (ev.end != null) prevEnd = ev.end;
            else if (ev.t != null) prevEnd = ev.t;
        }

        groups.forEach(finishGroup);
        // 한글로 친 글자를 두벌식으로 읽어 곁들인다. 녹화를 시작할 때의 한/영을 알면 한/영 키마다 뒤집어 가며
        // 따라가고(그때는 '한글'이라고 말한다), 모르면 한/영 키를 누른 뒤부터 '한글이면'이라고만 말한다.
        let hangulNow = imeContext.startHangul;          // true·false·null(모름)
        let sawIme = false;
        groups.forEach(g => {
            g.events.forEach(e => {
                if (!KEY_TYPES.has(e.type) || !isImeToggle(e.key) || e.type === 'key_up') return;
                sawIme = true;
                if (hangulNow !== null) hangulNow = !hangulNow;
            });
            if (g.kind !== 'text' || !/[a-zA-Z]/.test(g.text)) return;
            if (hangulNow === false || (hangulNow === null && !sawIme)) return;
            const hangul = dubeolsikToHangul(g.text);
            if (hangul !== g.text && /[가-힣]/.test(hangul)) {
                g.hangul = hangul;
                g.meta = `${g.meta} · ${hangulNow ? '한글' : '한글이면'} “${hangul}”`;
            }
        });
        return groups;
    }

    function absorbEnd(events, p, cur, prevEnd, gapSec) {
        const anchorEv = cur.events.filter(e => e.type !== 'move').slice(-1)[0];
        if (!anchorEv || !validPoint(anchorEv.x, anchorEv.y)) return -1;
        let q = p;
        let last = prevEnd;
        while (q < events.length && events[q].type === 'move') {
            const m = events[q];
            if (!validPoint(m.x, m.y) || Math.hypot(m.x - anchorEv.x, m.y - anchorEv.y) > JITTER_PX) return -1;
            if (gapBeforeEvent(m, last) >= gapSec) return -1;
            if (m.t != null) last = m.t;
            q += 1;
        }
        const next = events[q];
        if (!next) return -1;
        if (gapBeforeEvent(next, last) >= gapSec) return -1;
        const continues = cur.kind === 'scroll'
            ? next.type === anchorEv.type
            : isTextKey(next);
        return continues ? q : -1;
    }

    function finishGroup(g) {
        const evs = g.events;
        const first = evs[0];
        const last = evs[evs.length - 1];
        g.first = first.i;
        g.last = last.i;
        g.count = evs.length;
        g.start = first.t;
        g.end = last.end != null ? last.end : last.t;
        g.x = first.x; g.y = first.y;
        if (g.kind === 'move') {
            g.label = g.count > 1 ? '마우스 이동 경로' : '마우스 이동';
            g.chip = '이동';
            g.meta = g.count > 1 ? `${g.count}개 이벤트` : pointText(first.x, first.y);
            g.x = last.x; g.y = last.y;
        } else if (g.kind === 'scroll') {
            const up = first.type === 'scroll_up';
            const moves = evs.filter(e => e.type === 'move').length;
            g.dir = up ? 'up' : 'down';
            g.scrolls = g.count - moves;
            g.label = up ? '위로 스크롤' : '아래로 스크롤';
            g.chip = up ? '스크롤↑' : '스크롤↓';
            g.meta = `×${g.scrolls}${moves ? ` · 사이 이동 ${moves}` : ''}`;
        } else if (g.kind === 'click') {
            g.label = CLICK_LABEL[first.type] || '클릭';
            g.chip = '클릭';
            g.meta = pointText(first.x, first.y);
        } else if (g.kind === 'drag') {
            const end = evs.find(e => e.type === 'drag_end');
            g.ex = end ? end.x : first.ex; g.ey = end ? end.y : first.ey;
            g.label = first.type === 'drag_end' ? '드래그 끝' : '드래그';
            g.chip = '드래그';
            g.meta = g.ex != null ? `${pointText(first.x, first.y)} → ${pointText(g.ex, g.ey)}` : pointText(first.x, first.y);
        } else if (g.kind === 'text') {
            const keys = evs.filter(e => e.type === 'key_tap' || e.type === 'key_down');   // 뗌은 글자가 아니다
            const moves = evs.filter(e => e.type === 'move').length;
            g.text = keys.map(e => (String(e.key).toLowerCase() === 'space' ? ' ' : e.key)).join('');
            g.label = g.text ? `“${g.text}” 입력` : '키 뗌';
            g.chip = '입력';
            g.meta = `${keys.length}글자${moves ? ` · 사이 이동 ${moves}` : ''}`;
        } else if (g.kind === 'shortcut') {
            const names = [];
            evs.forEach(e => {
                if (e.type === 'key_up') return;
                const t = keyTitle(e.key);
                if (!names.includes(t)) names.push(t);
            });
            g.label = names.join('+');
            g.chip = '단축키';
            g.meta = '';
        } else if (g.kind === 'key') {
            g.label = eventLabel(first);
            g.chip = '키보드';
            g.meta = '';
        } else {
            g.label = eventLabel(first);
            g.chip = CATEGORY_LABEL.other;
            g.meta = pointText(first.x, first.y);
        }
        return g;
    }

    function summarize(events, groups, excluded) {
        const out = excluded || new Set();
        const counts = {};
        CATEGORIES.forEach(c => { counts[c] = 0; });
        groups.forEach(g => { counts[g.category] = (counts[g.category] || 0) + 1; });
        const excludedCount = events.filter(ev => out.has(ev.i)).length;
        const countsText = CATEGORIES.filter(c => counts[c] > 0)
            .map(c => `${CATEGORY_LABEL[c]} ${counts[c]}`).join(' · ');
        return {
            raw: events.length, actions: groups.length, counts,
            included: events.length - excludedCount, excluded: excludedCount,
            headline: `${events.length}개 원본 이벤트 → ${groups.length}개 행동`,
            countsText,
        };
    }

    // ── 목록의 줄 ────────────────────────────────────────────────────────

    function buildRows(events, groups, { view = 'grouped', expanded = new Set(), gapSec = IDLE_GAP_SEC, holes = null } = {}) {
        const rows = [];
        const holeRow = indices => {
            // 단축키 묶음 안에는 지운 자리가 여럿일 수 있다.
            if (holes) indices.filter(i => holes.has(i)).forEach(at => rows.push({ type: 'hole', at, hole: holes.get(at) }));
        };
        if (view === 'raw') {
            let prevEnd = null;
            events.forEach(ev => {
                const gap = gapBeforeEvent(ev, prevEnd);
                if (gap >= gapSec && rows.length) rows.push({ type: 'gap', gap });
                holeRow([ev.i]);
                rows.push({ type: 'event', key: `e:${ev.i}`, indices: [ev.i], ev });
                if (ev.end != null) prevEnd = ev.end;
            });
            return rows;
        }
        const byIndex = new Map(events.map(ev => [ev.i, ev]));
        groups.forEach(g => {
            if (g.gapBefore >= gapSec && rows.length) rows.push({ type: 'gap', gap: g.gapBefore });
            holeRow(g.indices);
            rows.push({ type: 'group', key: `g:${g.first}`, indices: g.indices.slice(), g });
            if (g.count > 1 && expanded.has(g.id)) {
                g.indices.forEach(i => rows.push({ type: 'child', key: `e:${i}`, indices: [i], ev: byIndex.get(i), g }));
            }
        });
        return rows;
    }

    // 목록 클릭 → 새 선택. 선택은 늘 **원본 번호의 집합**이다 - 보기를 바꾸거나 묶음을
    // 펼쳐도 같은 이벤트가 선택된 채로 남는다. pos는 고를 수 있는 줄(쉼 표시 제외) 안의 순서.
    function applySelection(state, rows, pos, { ctrl = false, shift = false } = {}) {
        const pickable = rows.filter(r => r.indices);
        const row = pickable[pos];
        if (!row) return state;
        const prev = state.selected || new Set();
        if (shift && state.anchor != null && pickable[state.anchor]) {
            const next = ctrl ? new Set(prev) : new Set();
            const [a, b] = state.anchor < pos ? [state.anchor, pos] : [pos, state.anchor];
            for (let k = a; k <= b; k += 1) pickable[k].indices.forEach(i => next.add(i));
            return { selected: next, anchor: state.anchor };
        }
        if (ctrl) {
            const next = new Set(prev);
            const all = row.indices.every(i => next.has(i));
            row.indices.forEach(i => (all ? next.delete(i) : next.add(i)));
            return { selected: next, anchor: pos };
        }
        return { selected: new Set(row.indices), anchor: pos };
    }

    function indicesOfCategory(events, category) {
        return events.filter(ev => categoryOf(ev.type) === category).map(ev => ev.i);
    }

    // ── 화면 위치 표시 ───────────────────────────────────────────────────
    // 모드: 'selected' 고른 것만 / 'important' 중요 행동(기본) / 'all' 전체.
    // 이동은 번호 찍힌 점 수십 개 대신 경로 한 줄, 휠은 한 자리에 방향과 ×N, 키보드는 표시 없음.
    // 번호는 고른 것에만 붙인다 - 번호가 전부 붙으면 100개 녹화는 읽을 수 없다.

    function validPoint(x, y) { return x != null && y != null && Number.isFinite(x) && Number.isFinite(y); }

    function buildMarkers(events, groups, { mode = 'important', selected = new Set(), excluded = new Set() } = {}) {
        const shapes = [];
        const any = selected.size > 0;
        groups.forEach(g => {
            const hit = g.indices.some(i => selected.has(i));
            const full = hit && g.indices.every(i => selected.has(i));
            if (mode === 'selected' && !hit) return;
            const emphasis = any ? (hit ? 'selected' : 'dim') : 'normal';
            const base = {
                group: g.id, index: g.first, emphasis, label: g.label,
                excluded: g.indices.every(i => excluded.has(i)),
                number: hit ? String(g.first + 1) : null,
            };
            if (g.kind === 'move') {
                const pts = g.events.filter(e => validPoint(e.x, e.y)).map(e => [e.x, e.y]);
                // "중요 행동"에서 단순 이동은 배경처럼 옅게 - 클릭·드래그·스크롤이 먼저 보이게.
                if (pts.length >= 2) {
                    shapes.push({ ...base, kind: 'path', points: pts, number: null, faint: mode === 'important' && !hit,
                        ends: hit, startIndex: g.first, endIndex: g.last });
                }
                else if (pts.length === 1 && (mode !== 'important' || hit)) {
                    shapes.push({ ...base, kind: 'dot', x: pts[0][0], y: pts[0][1] });
                }
                if (pts.length >= 2 && (mode === 'all' || (hit && !full))) {
                    g.events.forEach(e => {
                        if (!validPoint(e.x, e.y)) return;
                        const on = selected.has(e.i);
                        if (mode !== 'all' && !on) return;
                        shapes.push({
                            group: g.id, index: e.i, kind: 'dot', x: e.x, y: e.y, label: '마우스 이동',
                            emphasis: any ? (on ? 'selected' : 'dim') : 'normal',
                            excluded: excluded.has(e.i), number: on && !full ? String(e.i + 1) : null,
                        });
                    });
                }
            } else if (g.kind === 'scroll') {
                if (validPoint(g.x, g.y)) shapes.push({ ...base, kind: 'scroll', x: g.x, y: g.y, dir: g.dir, count: g.scrolls });
            } else if (g.kind === 'click') {
                if (validPoint(g.x, g.y)) {
                    const type = g.events[0].type;
                    shapes.push({ ...base, kind: 'click', x: g.x, y: g.y, double: type === 'double', button: type });
                }
            } else if (g.kind === 'drag') {
                const start = g.events[0];
                let pts = Array.isArray(start.path) ? start.path.filter(p => Array.isArray(p) && validPoint(num(p[0]), num(p[1])))
                    .map(p => [num(p[0]), num(p[1])]) : [];
                if (pts.length < 2 && validPoint(g.x, g.y) && validPoint(g.ex, g.ey)) pts = [[g.x, g.y], [g.ex, g.ey]];
                if (validPoint(g.x, g.y)) {
                    shapes.push({ ...base, kind: 'drag', x: g.x, y: g.y, points: pts,
                        ends: hit, startIndex: g.first, endIndex: g.last });
                }
            }
            // 키보드·입력·단축키는 화면 위치가 뜻이 없다(커서가 우연히 있던 자리일 뿐) - 표시하지 않는다.
        });
        const rank = s => (s.kind === 'path' ? 0 : 1) + (s.emphasis === 'dim' ? 0 : s.emphasis === 'normal' ? 2 : 4);
        return shapes.sort((a, b) => rank(a) - rank(b));
    }

    // ── 경로 기하 ──────────────────────────────────────────────────────
    // 마우스 이동·드래그 경로는 원본 점 수십 개다. 시작이나 끝만 옮기면 중간 점이 제자리에 남아
    // 경로가 꺾이므로, 각 점을 **경로를 따라 간 거리의 비율(t)**만큼 섞어서 옮긴다:
    //   점' = 점 + (1 - t) × 시작 변화 + t × 끝 변화
    // 시작만 옮기면 앞쪽 점은 많이, 뒤쪽 점은 조금 움직여 모양이 유지된다. 전체 이동은 시작·끝 변화가
    // 같아서 모든 점이 똑같이 움직인다. 점 개수·순서·시각은 그대로다(저장 형식 불변).
    function pathFractions(points) {
        const t = [0];
        let total = 0;
        for (let k = 1; k < points.length; k += 1) {
            total += Math.hypot(points[k][0] - points[k - 1][0], points[k][1] - points[k - 1][1]);
            t.push(total);
        }
        if (total <= 0) return points.map((_, k) => (points.length > 1 ? k / (points.length - 1) : 0));
        return t.map(v => v / total);
    }

    function warpPath(points, { start = null, end = null } = {}) {
        if (!points.length) return [];
        const first = points[0];
        const last = points[points.length - 1];
        const ds = start ? [start[0] - first[0], start[1] - first[1]] : [0, 0];
        const de = end ? [end[0] - last[0], end[1] - last[1]] : (points.length === 1 ? ds : [0, 0]);
        const t = pathFractions(points);
        return points.map((pt, k) => [
            Math.round(pt[0] + (1 - t[k]) * ds[0] + t[k] * de[0]),
            Math.round(pt[1] + (1 - t[k]) * ds[1] + t[k] * de[1]),
        ]);
    }

    function shiftPath(points, dx, dy) {
        return points.map(pt => [Math.round(pt[0] + dx), Math.round(pt[1] + dy)]);
    }

    // 경로 길이의 frac 지점과 그 자리의 진행 방향(라디안). 절반 지점은 "전체 이동" 손잡이 자리,
    // 방향 화살표는 손잡이·끝 표시에 가리지 않게 30%·70% 지점에 둔다.
    function pathPointAt(points, frac) {
        if (points.length < 2) return points[0] ? { x: points[0][0], y: points[0][1], angle: 0 } : null;
        const t = pathFractions(points);
        let k = 1;
        while (k < points.length - 1 && t[k] < frac) k += 1;
        const a = points[k - 1];
        const b = points[k];
        const span = (t[k] - t[k - 1]) || 1;
        const f = Math.max(0, Math.min(1, (frac - t[k - 1]) / span));
        return { x: a[0] + (b[0] - a[0]) * f, y: a[1] + (b[1] - a[1]) * f, angle: Math.atan2(b[1] - a[1], b[0] - a[0]) };
    }

    function pathMidpoint(points) { return pathPointAt(points, 0.5); }

    // 끝점에서의 진행 방향. 마지막 한두 점은 손 떨림일 수 있어 조금 떨어진 점을 기준으로 잰다.
    function endAngle(points, minDist = 12) {
        const last = points[points.length - 1];
        for (let k = points.length - 2; k >= 0; k -= 1) {
            if (Math.hypot(last[0] - points[k][0], last[1] - points[k][1]) >= minDist || k === 0) {
                return Math.atan2(last[1] - points[k][1], last[0] - points[k][0]);
            }
        }
        return 0;
    }

    // 실제 화면 위 표시(backend/editor_overlay.py)가 받을 모양. 거기서 눌러 고를 수 있는 번호도 같이 준다.
    // pointBase: 편집기가 가진 원본 좌표 수. "전체 이동" 손잡이처럼 원본 점이 아닌 손잡이는 그 뒤
    // 번호를 받는다(서버의 끌기 훅은 번호로만 알려 준다 - 편집기가 virtual로 되짚는다).
    function overlayPayload(shapes, { pointBase = 0, round = Math.round } = {}) {
        const handles = [];
        const virtual = [];
        shapes.forEach(s => {
            if (!s.ends || !s.points || s.points.length < 2) return;
            const pts = s.points;
            const last = pts[pts.length - 1];
            handles.push({ kind: 'handle', role: 'start', index: s.startIndex, x: round(pts[0][0]), y: round(pts[0][1]), path: s.kind });
            if (s.endIndex !== s.startIndex) {
                handles.push({ kind: 'handle', role: 'end', index: s.endIndex, x: round(last[0]), y: round(last[1]), path: s.kind });
            }
            const mid = pathMidpoint(pts);
            const index = pointBase + virtual.length;
            virtual.push({ index, group: s.group, first: s.startIndex, x: round(mid.x), y: round(mid.y) });
            handles.push({ kind: 'handle', role: 'whole', index, x: round(mid.x), y: round(mid.y), path: s.kind });
        });
        const out = shapes.map(s => {
            // 손잡이가 붙은 경로는 번호를 손잡이에 넘긴다 - 경로 자체가 끌리면 손잡이와 따로 논다.
            const o = { kind: s.kind, index: s.ends && s.points && s.points.length >= 2 ? -1 : s.index, emphasis: s.emphasis };
            if (s.ends) o.ends = true;
            if (s.x != null) { o.x = round(s.x); o.y = round(s.y); }
            if (s.points) o.points = s.points.map(p => [round(p[0]), round(p[1])]);
            if (s.number) o.number = s.number;
            if (s.dir) o.dir = s.dir;
            if (s.count) o.count = s.count;
            if (s.double) o.double = true;
            if (s.button) o.button = s.button;
            return o;
        });
        const interactive = [];
        out.concat(handles).forEach(s => {
            if (s.kind !== 'path' && s.index >= 0 && !interactive.includes(s.index)) interactive.push(s.index);
        });
        return { shapes: out.concat(handles), interactive, virtual };
    }

    function pointsOf(events) {
        const pts = [];
        events.forEach(ev => {
            if (validPoint(ev.x, ev.y)) pts.push([ev.x, ev.y]);
            if (validPoint(ev.ex, ev.ey)) pts.push([ev.ex, ev.ey]);
        });
        return pts;
    }

    // 표시판에 보일 범위. fit이면 녹화가 일어난 곳만 적당히 확대, 아니면 화면 전체.
    function markerBounds(events, { screen = null, fit = true, aspect = 1.6 } = {}) {
        const pts = pointsOf(events);
        const scr = screen && Number.isFinite(screen.w) && screen.w > 0 ? screen : null;
        if (!pts.length) return scr ? { ...scr } : { x: 0, y: 0, w: 1920, h: 1200 };
        let minX = Infinity, minY = Infinity, maxX = -Infinity, maxY = -Infinity;
        pts.forEach(([x, y]) => { minX = Math.min(minX, x); minY = Math.min(minY, y); maxX = Math.max(maxX, x); maxY = Math.max(maxY, y); });
        if (!fit && scr) {
            const x = Math.min(scr.x, minX), y = Math.min(scr.y, minY);
            return { x, y, w: Math.max(scr.x + scr.w, maxX) - x, h: Math.max(scr.y + scr.h, maxY) - y };
        }
        const pad = Math.max(60, 0.12 * Math.max(maxX - minX, maxY - minY));
        let x = minX - pad, y = minY - pad, w = (maxX - minX) + pad * 2, h = (maxY - minY) + pad * 2;
        w = Math.max(w, 480); h = Math.max(h, 300);
        if (w / h < aspect) { const nw = h * aspect; x -= (nw - w) / 2; w = nw; }
        else { const nh = w / aspect; y -= (nh - h) / 2; h = nh; }
        const cx = (minX + maxX) / 2, cy = (minY + maxY) / 2;
        x = Math.min(x, cx - w / 2); y = Math.min(y, cy - h / 2);
        return { x, y, w, h };
    }

    /** 위치판 그림 → { head: 여는 태그와 화면 테두리, parts: 표시마다 요소 하나씩 }. 고른 것만 바뀌면 바뀐 요소만 갈아 끼운다. */
    function markerParts(shapes, bounds, { pxWidth = 320, screen = null } = {}) {
        const k = bounds.w / Math.max(120, pxWidth);
        const f = v => (Math.round(v * 10) / 10);
        const parts = [];
        let head = `<svg class="rec-map-svg" xmlns="http://www.w3.org/2000/svg" viewBox="${f(bounds.x)} ${f(bounds.y)} ${f(bounds.w)} ${f(bounds.h)}" preserveAspectRatio="xMidYMid meet" role="img" aria-label="녹화한 동작의 화면 위치">`;
        if (screen && screen.w > 0) {
            head += `<rect class="rm-screen" x="${f(screen.x)}" y="${f(screen.y)}" width="${f(screen.w)}" height="${f(screen.h)}" vector-effect="non-scaling-stroke"/>`;
        }
        const line = pts => pts.map(p => `${f(p[0])},${f(p[1])}`).join(' ');
        // 방향 화살촉(채운 삼각형). 색만이 아니라 모양으로 방향을 알린다.
        const arrow = (x, y, angle, size, cls) => {
            const a1 = angle + Math.PI * 0.82;
            const a2 = angle - Math.PI * 0.82;
            return `<polygon class="${cls}" points="${f(x)},${f(y)} ${f(x + size * Math.cos(a1))},${f(y + size * Math.sin(a1))} ${f(x + size * Math.cos(a2))},${f(y + size * Math.sin(a2))}"/>`;
        };
        // 고른 경로의 시작(원 + "시작")·끝(네모 + "끝")·가운데 화살표.
        const ends = pts => {
            const a = pts[0];
            const b = pts[pts.length - 1];
            const sq = 5.5 * k;
            return [0.3, 0.7].map(fr => {
                const m = pathPointAt(pts, fr);
                return arrow(m.x + Math.cos(m.angle) * 6 * k, m.y + Math.sin(m.angle) * 6 * k, m.angle, 11 * k, 'rm-arrow rm-arrow-mid');
            }).join('')
                + `<circle class="rm-start" cx="${f(a[0])}" cy="${f(a[1])}" r="${f(5.5 * k)}" vector-effect="non-scaling-stroke"/>`
                + `<text class="rm-endtag" x="${f(a[0])}" y="${f(a[1] - 9 * k)}" font-size="${f(10.5 * k)}" stroke-width="${f(3 * k)}" text-anchor="middle">시작</text>`
                + `<rect class="rm-finish" x="${f(b[0] - sq)}" y="${f(b[1] - sq)}" width="${f(sq * 2)}" height="${f(sq * 2)}" vector-effect="non-scaling-stroke"/>`
                + `<text class="rm-endtag" x="${f(b[0])}" y="${f(b[1] + 18 * k)}" font-size="${f(10.5 * k)}" stroke-width="${f(3 * k)}" text-anchor="middle">끝</text>`;
        };
        const tip = pts => {
            const b = pts[pts.length - 1];
            return arrow(b[0], b[1], endAngle(pts), (s => s)(9 * k), 'rm-arrow');
        };
        shapes.forEach(s => {
            const cls = `rm rm-${s.kind}${s.button === 'right' ? ' rm-right' : ''} is-${s.emphasis}${s.excluded ? ' is-excluded' : ''}${s.faint ? ' is-faint' : ''}`;
            const title = `<title>${escHtml(`#${s.index + 1} ${s.label || ''}`)}</title>`;
            const attrs = `class="${cls}" data-index="${s.index}"`;
            if (s.kind === 'path') {
                parts.push(`<g ${attrs}>${title}<polyline class="rm-hit" points="${line(s.points)}" vector-effect="non-scaling-stroke"/><polyline class="rm-line" points="${line(s.points)}" vector-effect="non-scaling-stroke"/>`
                    + (s.ends ? ends(s.points) : tip(s.points)) + '</g>');
            } else if (s.kind === 'drag') {
                const pts = s.points && s.points.length >= 2 ? s.points : [[s.x, s.y]];
                const end = pts[pts.length - 1];
                parts.push(`<g ${attrs}>${title}<polyline class="rm-line" points="${line(pts)}" vector-effect="non-scaling-stroke"/>`
                    + (s.ends && pts.length >= 2 ? ends(pts)
                        : `<circle class="rm-mark" cx="${f(s.x)}" cy="${f(s.y)}" r="${f(6 * k)}" vector-effect="non-scaling-stroke"/>`
                            + (pts.length >= 2 ? tip(pts) : ''))
                    + '</g>');
            } else if (s.kind === 'click') {
                parts.push(`<g ${attrs}>${title}<circle class="rm-mark" cx="${f(s.x)}" cy="${f(s.y)}" r="${f(6.5 * k)}" vector-effect="non-scaling-stroke"/>`
                    + (s.double ? `<circle class="rm-ring" cx="${f(s.x)}" cy="${f(s.y)}" r="${f(10.5 * k)}" vector-effect="non-scaling-stroke"/>` : '')
                    + '</g>');
            } else if (s.kind === 'scroll') {
                const arrow = s.dir === 'up' ? '↑' : '↓';
                parts.push(`<g ${attrs}>${title}<circle class="rm-mark" cx="${f(s.x)}" cy="${f(s.y)}" r="${f(8 * k)}" vector-effect="non-scaling-stroke"/>`
                    + `<text class="rm-glyph" x="${f(s.x)}" y="${f(s.y + 4 * k)}" font-size="${f(11 * k)}" text-anchor="middle">${arrow}</text>`
                    + (s.count > 1 ? `<text class="rm-count" x="${f(s.x + 11 * k)}" y="${f(s.y + 4 * k)}" font-size="${f(10.5 * k)}">×${s.count}</text>` : '')
                    + '</g>');
            } else if (s.kind === 'dot') {
                parts.push(`<g ${attrs}>${title}<circle class="rm-dot" cx="${f(s.x)}" cy="${f(s.y)}" r="${f(3 * k)}" vector-effect="non-scaling-stroke"/></g>`);
            }
            if (s.number && s.x != null) {
                parts.push(`<text class="rm-num" x="${f(s.x + 9 * k)}" y="${f(s.y - 9 * k)}" font-size="${f(11 * k)}" stroke-width="${f(3 * k)}">${escHtml(s.number)}</text>`);
            }
        });
        return { head, parts };
    }

    function markerSvg(shapes, bounds, opts) {
        const { head, parts } = markerParts(shapes, bounds, opts);
        return head + parts.join('') + '</svg>';
    }

    // ── 화면 ─────────────────────────────────────────────────────────────
    // 녹화 검토 창과 녹화 편집 창이 같은 목록·선택·위치판을 쓴다. 둘의 차이(제외 vs 삭제,
    // 세부 보기 vs 편집칸)는 opts의 콜백으로 받는다.

    class ReviewView {
        constructor(opts) {
            this.opts = opts;
            this.events = [];
            this.groups = [];
            this.rows = [];
            this.view = 'grouped';
            this.expanded = new Set();
            this.selected = new Set();
            this.anchor = null;
            this.markerMode = 'important';
            this.fit = true;
            this.screen = opts.screen || null;
            this.holes = new Map();      // 지운 자리: 원본 번호 → 지운 개수(그 이벤트 앞)
            this.paused = false;
            this._bind();
        }

        // 숨어 있는 동안(타임라인 편집)에는 자료만 갱신하고 그리지 않는다. 다시 보일 때 한 번 그린다.
        pause() { this.paused = true; }
        resume() {
            this.paused = false;
            this.render();
        }

        get excluded() { return this.opts.excluded || new Set(); }

        setEvents(events, { holes = null } = {}) {
            this.events = events;
            this.holes = holes || new Map();
            this.groups = groupEvents(events, { breakBefore: this.holes.size ? new Set(this.holes.keys()) : null });
            const valid = new Set(events.map(ev => ev.i));
            this.selected = new Set([...this.selected].filter(i => valid.has(i)));
            const groupIds = new Set(this.groups.map(g => g.id));
            this.expanded = new Set([...this.expanded].filter(id => groupIds.has(id)));
            this.render();
        }

        _bind() {
            const { list, toolbar, map } = this.opts;
            const timeline = this.opts.timeline;
            timeline?.addEventListener('toggle', () => this.renderInputTimeline());
            timeline?.addEventListener('click', event => {
                const marker = event.target.closest('[data-timeline-event]');
                if (marker && timeline.contains(marker)) this.focusIndex(Number(marker.dataset.timelineEvent), { single: true });
            });
            list.addEventListener('click', e => {
                const btn = e.target.closest('[data-act]');
                const holeEl = e.target.closest('.rec-hole');
                if (holeEl && list.contains(holeEl)) {
                    if (btn && !btn.disabled && this.opts.onHoleAction) this.opts.onHoleAction(btn.dataset.act, Number(holeEl.dataset.hole), this);
                    return;
                }
                const rowEl = e.target.closest('.rec-row');
                if (btn && list.contains(btn)) {
                    const act = btn.dataset.act;
                    const row = rowEl ? this.rows[Number(rowEl.dataset.pos)] : null;
                    if (act === 'expand' && row && row.g) {
                        if (this.expanded.has(row.g.id)) this.expanded.delete(row.g.id);
                        else this.expanded.add(row.g.id);
                        this.renderList();
                        return;
                    }
                    if (this.opts.onRowAction && row) this.opts.onRowAction(act, row.indices, this);
                    return;
                }
                if (!rowEl) return;
                this.clickRow(Number(rowEl.dataset.pick), { ctrl: e.ctrlKey || e.metaKey, shift: e.shiftKey });
            });
            list.addEventListener('keydown', e => this._onKey(e));
            toolbar.addEventListener('click', e => {
                const btn = e.target.closest('[data-act]');
                if (!btn || btn.disabled) return;
                this._toolbarAct(btn.dataset.act, btn);
            });
            toolbar.addEventListener('change', e => {
                if (e.target.dataset.role === 'pick' && e.target.value) this._toolbarAct(`pick-${e.target.value}`);
            });
            map.addEventListener('click', e => {
                const btn = e.target.closest('[data-act]');
                if (btn) {
                    if (btn.dataset.act === 'map-fit-on' || btn.dataset.act === 'map-fit-off') {
                        this.fit = btn.dataset.act === 'map-fit-on';
                        this.renderMap();
                    }
                    else if (this.opts.onMapAction) this.opts.onMapAction(btn.dataset.act, this);
                    return;
                }
                const hit = e.target.closest('[data-index]');
                if (hit) this.focusIndex(Number(hit.dataset.index), { single: hit.classList.contains('rm-dot') });
            });
            map.addEventListener('change', e => {
                if (e.target.dataset.role === 'marker-mode') {
                    this.markerMode = e.target.value;
                    this.renderMap();
                    this._markersChanged();
                }
            });
        }

        _onKey(e) {
            const pickable = this.rows.filter(r => r.indices);
            if (!pickable.length) return;
            if (e.key === 'ArrowDown' || e.key === 'ArrowUp') {
                e.preventDefault();
                const cur = this.anchorMoving != null ? this.anchorMoving : (this.anchor == null ? -1 : this.anchor);
                const next = Math.max(0, Math.min(pickable.length - 1, cur + (e.key === 'ArrowDown' ? 1 : -1)));
                if (e.shiftKey) {
                    const st = applySelection({ selected: this.selected, anchor: this.anchor == null ? next : this.anchor }, this.rows, next, { shift: true });
                    this.selected = st.selected;
                    this.anchor = st.anchor;
                    this.anchorMoving = next;
                } else {
                    this.anchorMoving = null;
                    const st = applySelection({ selected: this.selected, anchor: this.anchor }, this.rows, next, {});
                    this.selected = st.selected; this.anchor = st.anchor;
                }
                this._selectionChanged({ scrollTo: pickable[next].key });
            } else if ((e.ctrlKey || e.metaKey) && (e.key === 'a' || e.key === 'A')) {
                e.preventDefault();
                this.selected = new Set(this.events.map(ev => ev.i));
                this._selectionChanged();
            } else if (e.key === 'Delete' || e.key === 'Backspace') {
                if (this.selected.size && this.opts.onDeleteKey) { e.preventDefault(); this.opts.onDeleteKey(this); }
            }
        }

        clickRow(pos, mods) {
            this.anchorMoving = null;
            const st = applySelection({ selected: this.selected, anchor: this.anchor }, this.rows, pos, mods || {});
            this.selected = st.selected;
            this.anchor = st.anchor;
            this._selectionChanged();
        }

        // 위치판·실제 화면 표시에서 누른 것을 목록에서 찾아 고른다.
        focusIndex(i, { single = false } = {}) {
            const g = this.groups.find(gr => gr.indices.includes(i));
            if (!g) return;
            let key;
            if (this.view === 'raw') {
                this.selected = new Set(single ? [i] : g.indices);
                key = `e:${i}`;
            } else if (single && g.count > 1) {
                const open = this.expanded.has(g.id);
                this.expanded.add(g.id);
                this.selected = new Set([i]);
                key = `e:${i}`;
                if (!open) this.renderList();
            } else {
                this.selected = new Set(g.indices);
                key = `g:${g.first}`;
            }
            const pickable = this.rows.filter(r => r.indices);
            this.anchor = pickable.findIndex(r => r.key === key);
            this._selectionChanged({ scrollTo: key });
        }

        selectIndices(indices, { scroll = true } = {}) {
            this.selected = new Set(indices);
            this.anchor = null;
            const first = Math.min(...indices);
            const g = this.groups.find(gr => gr.indices.includes(first));
            const key = this.view === 'raw' ? `e:${first}` : (g ? `g:${g.first}` : null);
            this._selectionChanged({ scrollTo: scroll ? key : null });
        }

        _toolbarAct(act) {
            if (act === 'view-grouped' || act === 'view-raw') {
                this.view = act === 'view-raw' ? 'raw' : 'grouped';
                this.anchor = null;
                this.render();
                return;
            }
            if (act.startsWith('pick-')) {
                const c = act.slice(5);
                this.selected = c === 'all' ? new Set(this.events.map(ev => ev.i)) : new Set(indicesOfCategory(this.events, c));
                this.anchor = null;
                this._selectionChanged();
                return;
            }
            if (act === 'clear') {
                this.selected = new Set();
                this.anchor = null;
                this._selectionChanged();
                return;
            }
            if (this.opts.onToolbarAction) this.opts.onToolbarAction(act, this);
        }

        _selectionChanged({ scrollTo = null } = {}) {
            this._markRows();
            this.renderToolbar();
            this.renderMap();
            this.renderDetail();
            this.renderInputTimeline();
            if (scrollTo && !this.paused) {
                const el = this.opts.list.querySelector(`.rec-row[data-key="${scrollTo}"]`);
                if (el && el.scrollIntoView) el.scrollIntoView({ block: 'nearest' });
            }
            this._markersChanged();
            if (this.opts.onSelectionChange) this.opts.onSelectionChange(this);
        }

        // 고른 것만 바뀌면 줄은 그대로다. 표시만 바꾼다 - 긴 녹화는 줄이 수천 개라 목록을 다시 만들면 고를 때마다 멈췄다.
        _markRows() {
            if (this.paused) return;
            for (const el of this.opts.list.querySelectorAll('.rec-row')) {
                const idx = this.rows[Number(el.dataset.pos)].indices;
                const sel = idx.every(i => this.selected.has(i));
                el.classList.toggle('is-selected', sel);
                el.classList.toggle('is-partial', !sel && idx.some(i => this.selected.has(i)));
                if (el.getAttribute('aria-selected') !== String(sel)) el.setAttribute('aria-selected', sel);
            }
        }

        _markersChanged() {
            if (this.opts.onMarkersChange) this.opts.onMarkersChange(this);
        }

        currentShapes() {
            return buildMarkers(this.events, this.groups, { mode: this.markerMode, selected: this.selected, excluded: this.excluded });
        }

        render() {
            this.renderToolbar();
            this.renderList();
            this.renderMap();
            this.renderDetail();
            this.renderInputTimeline();
            this._markersChanged();
            if (this.opts.onSelectionChange) this.opts.onSelectionChange(this);
        }

        renderInputTimeline() {
            if (this.paused) return;
            const panel = this.opts.timeline;
            if (!panel?.open) return;
            const body = panel.querySelector('.rec-time-body');
            const { total, slots, untimed } = inputTimeline(this.events);
            const focus = body.contains(body.ownerDocument.activeElement)
                ? body.ownerDocument.activeElement.dataset.timelineEvent : null;
            const index = slots.findIndex(slot => this.selected.has(slot.i));
            const first = Math.max(0, index - 45);
            const displayed = slots.slice(first, first + 100);
            const range = slots.length > displayed.length
                ? ' · ' + (first + 1) + '–' + (first + displayed.length) + ' / ' + slots.length
                : '';
            const baseline = this.opts.timelineBaseline;
            const delta = Number.isFinite(baseline) && Math.abs(total - baseline) >= 0.001
                ? ' · 수정 전 ' + (fmtSeconds(baseline) || '0초') : '';
            const gap = untimed ? ' · 시각 없음 ' + untimed + '개' : '';
            const title = (this.opts.timelineKind || '입력 시각') + ' · 전체 '
                + (fmtSeconds(total) || '0초') + delta + gap + range;
            const pct = value => total ? (100 * value / total).toFixed(3) + '%' : '0%';
            const excluded = this.excluded;
            const markup = displayed.map(slot => {
                const out = excluded.has(slot.i);
                const duration = slot.end - slot.start;
                const wait = slot.waitEnd - slot.waitStart;
                const text = '#' + (slot.i + 1) + ' ' + slot.label + ' · ' + (fmtTime(slot.start) || '0초')
                    + (duration > 0 ? ' · ' + fmtSeconds(duration) : '')
                    + (wait > 0 ? ' · 대기 ' + fmtSeconds(wait) : '')
                    + (out ? ' · 저장 시 제외' : '');
                const delay = wait > 0
                    ? '<i class="rec-time-wait" style="left:' + pct(slot.waitStart) + ';width:' + pct(wait) + '"></i>' : '';
                const stateClass = out ? ' is-excluded' : '';
                return '<button type="button" class="rec-time-slot' + stateClass + '" data-timeline-event="' + slot.i
                    + '" aria-pressed="' + this.selected.has(slot.i) + '" title="' + escHtml(text) + '">'
                    + '<span>' + escHtml(text) + '</span><span class="rec-time-track" aria-hidden="true">'
                    + delay + '<i class="rec-time-input" style="left:' + pct(slot.start)
                    + ';width:' + pct(duration) + '"></i></span></button>';
            }).join('');
            body.innerHTML = '<p class="rec-time-caption">' + escHtml(title) + '</p>'
                + (markup ? '<div class="rec-time-list">' + markup + '</div>' : '<p>표시할 시각이 없습니다.</p>');
            if (focus != null) {
                body.querySelector('[data-timeline-event="' + Number(focus) + '"]')?.focus({ preventScroll: true });
            }
        }

        renderToolbar() {
            if (this.paused) return;
            const counts = {};
            CATEGORIES.forEach(c => { counts[c] = 0; });
            this.events.forEach(ev => { const c = categoryOf(ev.type); if (c in counts) counts[c] += 1; });
            const n = this.selected.size;
            // 지금 고른 것이 딱 그 종류 전부면 그 칩을 눌린 상태로 보인다.
            const exactly = c => counts[c] > 0 && n === counts[c]
                && this.events.every(ev => (categoryOf(ev.type) === c) === this.selected.has(ev.i));
            const kinds = CATEGORIES.filter(c => counts[c] > 0);
            const active = kinds.find(exactly) || '';
            const chips = kinds
                .map(c => `<button type="button" class="rec-kind-chip rk-${c}" data-act="pick-${c}" aria-pressed="${c === active}" title="${CATEGORY_LABEL[c]} 원본 이벤트 ${counts[c]}개를 모두 선택합니다">${CATEGORY_LABEL[c]}<span class="rec-kind-n">${counts[c]}</span></button>`)
                .join('');
            const options = kinds
                .map(c => `<option value="${c}" ${c === active ? 'selected' : ''}>${CATEGORY_LABEL[c]} ${counts[c]}</option>`)
                .join('');
            const extra = n && this.opts.selectionActions ? this.opts.selectionActions(this) : '';
            // 고른 것이 없어도 보이는 단추(편집기의 되돌리기). 지우면 고른 것이 풀리는데, 되돌리기가 고른 것에만
            // 붙어 있어서 지운 바로 그때 단추가 사라졌다(2026-12-15).
            const always = this.opts.toolbarActions ? this.opts.toolbarActions(this) : '';
            this.opts.toolbar.innerHTML = `
                <div class="rec-seg" role="group" aria-label="목록 보기 방식">
                    <button type="button" data-act="view-grouped" aria-pressed="${this.view === 'grouped'}">정리된 보기</button>
                    <button type="button" data-act="view-raw" aria-pressed="${this.view === 'raw'}">원본 이벤트</button>
                </div>
                <div class="rec-pick" role="group" aria-label="종류별 선택 (숫자는 원본 이벤트 수)">
                    <span class="rec-tool-label" title="숫자는 원본 이벤트 수입니다">종류별 선택</span>
                    <span class="rec-kind-chips">${chips}</span>
                    <select class="input-field rec-pick-select" data-role="pick" aria-label="종류별 선택 (숫자는 원본 이벤트 수)">
                        <option value="" ${active ? '' : 'selected'}>종류별 선택</option>${options}
                    </select>
                </div>
                <div class="rec-selbar${n ? ' has-selection' : ''}">
                    <span class="rec-selcount">${escHtml(this.selectionText())}</span>
                    ${extra}${always}
                    ${n ? '<button type="button" class="btn btn-ghost btn-sm" data-act="clear" title="선택만 해제합니다(녹화는 변경하지 않습니다)">선택만 해제</button>' : ''}
                </div>`;
        }

        // 고른 것을 "화면에서 고른 단위"와 "원본 이벤트 수"로 함께 말한다. 묶음 한 줄을 골랐는데
        // "2개 선택"이라고만 하면 행동 2개를 고른 것처럼 읽힌다.
        selectionText() {
            const n = this.selected.size;
            if (!n) return '선택 없음';
            if (this.view === 'raw') return `원본 이벤트 ${n}개 선택`;
            const touched = this.groups.filter(g => g.indices.some(i => this.selected.has(i))).length;
            return `${touched}개 행동 · 원본 이벤트 ${n}개 선택`;
        }

        renderList() {
            if (this.paused) return;
            const list = this.opts.list;
            this.rows = buildRows(this.events, this.groups, { view: this.view, expanded: this.expanded, holes: this.holes });
            const excluded = this.excluded;
            const html = [];
            let pick = 0;
            this.rows.forEach((row, pos) => {
                if (row.type === 'gap') {
                    html.push(`<div class="rec-gap" role="separator">${escHtml(fmtSeconds(row.gap))} 동안 입력 없음</div>`);
                    return;
                }
                if (row.type === 'hole') {
                    const acts = this.opts.holeActions ? this.opts.holeActions(row.at, row.hole, this) : '';
                    html.push(`<div class="rec-hole" role="note" data-hole="${row.at}" title="녹화 때 삭제한 동작이 화면을 변경했다면, 재생할 때 뒤 동작이 잘못된 위치를 누를 수 있습니다. 대신할 이벤트를 추가하거나, 녹화를 분리해 사이에 대기·AI 판단을 추가하세요.">`
                        + '<span class="rec-hole-text"><span class="rec-hole-title">⚠ 삭제한 위치</span> '
                        + `<span>${escHtml(holeText(row.hole))}</span> <span class="rec-hole-note">뒤 동작이 어긋날 수 있음</span></span>`
                        + acts + '</div>');
                    return;
                }
                const idx = row.indices;
                const sel = idx.every(i => this.selected.has(i));
                const partSel = !sel && idx.some(i => this.selected.has(i));
                const outN = idx.filter(i => excluded.has(i)).length;
                const out = outN === idx.length;
                const cls = ['rec-row', `rec-${row.type}`];
                if (sel) cls.push('is-selected'); else if (partSel) cls.push('is-partial');
                if (out) cls.push('is-excluded'); else if (outN) cls.push('is-partial-out');
                let exp = '<span class="rec-exp-space"></span>';
                let num;
                let time;
                let chip;
                let label;
                let meta;
                let kindCls;
                if (row.type === 'group') {
                    const g = row.g;
                    if (g.count > 1) {
                        const open = this.expanded.has(g.id);
                        exp = `<button type="button" class="rec-exp" data-act="expand" aria-expanded="${open}" aria-label="${open ? '원본 이벤트 접기' : '원본 이벤트 펼치기'}">${open ? '▾' : '▸'}</button>`;
                    }
                    num = g.count > 1 ? `#${g.first + 1}–${g.last + 1}` : `#${g.first + 1}`;
                    const range = g.count > 1 && g.end != null && g.start != null && g.end - g.start >= 0.05;
                    time = range ? `${fmtTime(g.start)}<span class="rec-time-to">–${fmtTime(g.end)}</span>` : fmtTime(g.start);
                    chip = g.chip; label = g.label; meta = g.meta; kindCls = g.kind;
                } else {
                    const ev = row.ev;
                    num = `#${ev.i + 1}`;
                    time = fmtTime(ev.t);
                    chip = eventChip(ev); label = eventLabel(ev); meta = eventMeta(ev);
                    kindCls = categoryOf(ev.type);
                    const extraMeta = this.opts.eventMeta ? this.opts.eventMeta(ev) : '';
                    if (extraMeta) meta = meta ? `${meta} · ${extraMeta}` : extraMeta;
                }
                const state = out ? '<span class="rec-state">제외됨</span>'
                    : outN ? `<span class="rec-state">${outN}개 제외</span>` : '';
                const actions = this.opts.rowActions ? this.opts.rowActions(row, { out, outN }, this) : '';
                html.push(`<div class="${cls.join(' ')}" data-pos="${pos}" data-pick="${pick}" data-key="${row.key}" role="option" aria-selected="${sel}">`
                    + exp
                    + `<span class="rec-no">${num}</span>`
                    + `<span class="rec-time">${time}</span>`
                    + `<span class="rec-chip rk-${kindCls}">${escHtml(chip)}</span>`
                    + `<span class="rec-label">${escHtml(label)}</span>`
                    + `<span class="rec-meta">${escHtml(meta || '')}</span>`
                    + state + actions + '</div>');
                pick += 1;
            });
            const scroll = list.scrollTop;
            // 열 이름. 줄과 같은 칸 나눔을 쓰고, 목록을 굴려도 위에 붙어 있다.
            const head = '<div class="rec-colhead" aria-hidden="true"><span></span><span>번호</span><span>시간</span>'
                + '<span>유형</span><span>동작</span><span>세부</span><span></span><span></span></div>';
            list.innerHTML = html.length ? head + html.join('') : '<div class="rec-empty">이벤트가 없습니다.</div>';
            list.scrollTop = scroll;
        }

        renderMap() {
            if (this.paused) return;
            const map = this.opts.map;
            const shapes = this.currentShapes();
            const bounds = markerBounds(this.events, { screen: this.screen, fit: this.fit });
            const canvas = map.querySelector('.rec-map-canvas');
            const width = canvas && canvas.clientWidth ? canvas.clientWidth : 320;
            const head = map.querySelector('.rec-map-head');
            if (!head) {
                const extra = this.opts.mapHeadExtra ? this.opts.mapHeadExtra(this) : '';
                map.innerHTML = `
                    <div class="rec-map-head">
                        <span class="rec-map-title">화면 위치</span>
                        <select class="input-field rec-map-mode" data-role="marker-mode" aria-label="표시할 것">
                            <option value="selected">선택한 것만</option>
                            <option value="important" selected>중요 행동</option>
                            <option value="all">전체</option>
                        </select>
                        <div class="rec-range" role="group" aria-label="위치 보기에 보일 범위">
                            <span class="rec-range-label">표시 범위</span>
                            <button type="button" data-act="map-fit-on" title="녹화한 동작이 있는 부분만 확대합니다">동작 부분</button>
                            <button type="button" data-act="map-fit-off" title="모니터 화면 전체에서의 위치를 표시합니다">전체 화면</button>
                        </div>
                        ${extra}
                    </div>
                    <div class="rec-map-canvas"></div>
                    <div class="rec-map-legend"><span class="lg lg-click">클릭</span><span class="lg lg-scroll">스크롤</span><span class="lg lg-drag">드래그</span><span class="lg lg-move">이동 경로</span></div>`;
            }
            map.querySelector('[data-role="marker-mode"]').value = this.markerMode;
            map.querySelector('[data-act="map-fit-on"]').setAttribute('aria-pressed', String(this.fit));
            map.querySelector('[data-act="map-fit-off"]').setAttribute('aria-pressed', String(!this.fit));
            this._drawMarkers(map.querySelector('.rec-map-canvas'),
                markerParts(shapes, bounds, { pxWidth: width, screen: this.screen }));
        }

        // 바뀐 표시만 갈아 끼운다. 안 바뀐 표시끼리의 앞뒤 순서는 그대로라(buildMarkers의 정렬), 새 표시만 제자리에 넣으면 된다.
        _drawMarkers(canvas, { head, parts }) {
            let svg = canvas.firstElementChild;
            if (!svg || this._mapHead !== head) {
                canvas.innerHTML = head + parts.join('') + '</svg>';
                svg = canvas.firstElementChild;
                const nodes = [...svg.children].slice(svg.children.length - parts.length);
                this._mapHead = head;
                this._mapNodes = new Map(parts.map((html, n) => [html, nodes[n]]));
                return;
            }
            const old = this._mapNodes;
            const box = svg.cloneNode(false);
            box.innerHTML = parts.filter(html => !old.has(html)).join('');
            this._mapNodes = new Map();
            let next = null;
            for (const html of parts.slice().reverse()) {
                const node = old.get(html) || box.lastElementChild;
                if (!old.delete(html)) svg.insertBefore(node, next);
                this._mapNodes.set(html, node);
                next = node;
            }
            old.forEach(node => node.remove());
        }

        renderDetail() {
            if (this.paused) return;
            if (!this.opts.detail) return;
            this.opts.detail.innerHTML = this.opts.renderDetail
                ? this.opts.renderDetail(this) : defaultDetail(this);
        }

        // 선택한 원본 번호가 정확히 한 묶음과 같으면 그 묶음.
        selectedGroup() {
            if (!this.selected.size) return null;
            return this.groups.find(g => g.indices.length === this.selected.size
                && g.indices.every(i => this.selected.has(i))) || null;
        }
    }

    function defaultDetail(view) {
        const n = view.selected.size;
        if (!n) return '<p class="rec-detail-empty">목록이나 화면 위치에서 행동을 선택하면 여기에 자세히 보입니다.</p>';
        const g = view.selectedGroup();
        const evs = view.events.filter(ev => view.selected.has(ev.i));
        const excluded = view.excluded;
        const outN = evs.filter(ev => excluded.has(ev.i)).length;
        if (g) {
            const rows = [];
            const span = g.end != null && g.start != null && g.end - g.start >= 0.05;
            rows.push(['시간', span ? `${fmtTime(g.start)} – ${fmtTime(g.end)} (${fmtSeconds(g.end - g.start)})` : fmtTime(g.start)]);
            if (g.kind === 'drag' && g.ex != null) rows.push(['위치', `${pointText(g.x, g.y)} → ${pointText(g.ex, g.ey)}`]);
            else if (g.kind === 'move' && g.count > 1) rows.push(['경로', `${g.count}개 지점 · 끝 ${pointText(g.x, g.y)}`]);
            else if (g.category !== 'key') rows.push(['위치', pointText(g.x, g.y)]);
            if (g.kind === 'scroll') rows.push(['횟수', `${g.count}칸`]);
            rows.push(['원본', g.count > 1 ? `#${g.first + 1}–#${g.last + 1} (${g.count}개)` : `#${g.first + 1}`]);
            rows.push(['상태', outN === 0 ? '포함' : outN === g.count ? '제외됨' : `${outN}개 제외`]);
            return `<h4 class="rec-detail-title">${escHtml(g.label)}</h4><dl class="rec-dl">${rows.map(([k, v]) => `<dt>${k}</dt><dd>${escHtml(v)}</dd>`).join('')}</dl>`;
        }
        const counts = {};
        evs.forEach(ev => { const c = CATEGORY_LABEL[categoryOf(ev.type)]; counts[c] = (counts[c] || 0) + 1; });
        const parts = Object.entries(counts).map(([k, v]) => `${k} ${v}`).join(' · ');
        return `<h4 class="rec-detail-title">${n}개 이벤트 선택</h4><p class="rec-detail-sub">${escHtml(parts)}${outN ? ` · 그중 ${outN}개 제외됨` : ''}</p>`;
    }

    return {
        IDLE_GAP_SEC, CATEGORIES, CATEGORY_LABEL,
        unitSeconds, unitChoice, fmtTime, fmtSeconds, keyTitle, categoryOf, eventLabel, eventMeta, escHtml,
        eventsFromPending, eventsFromAction, totalSeconds, groupEvents, summarize, buildRows,
        actionEventDefaults, inputTimeline, recordedDelay, recordedSpeed, playbackSeconds,
        applySelection, indicesOfCategory, buildMarkers, overlayPayload, markerBounds, markerSvg,
        pairPartners, withPairs, holesAfterDelete, hangulFlipped, activeHoles, holeText, HOLD_TYPES, dubeolsikToHangul, warpPath, shiftPath, pathMidpoint, pathPointAt, endAngle,
        ReviewView,
    };
});
