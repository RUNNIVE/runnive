// SPDX-FileCopyrightText: 2026 ORNel
// SPDX-License-Identifier: GPL-3.0-only
(function (root) {
    'use strict';

    const verdicts = {
        passed: '모의 확인됨',
        failed: '모의 실패',
        expected_stop: '예상한 정지 확인',
        unverified: '확인하지 못함',
        cancelled: '취소됨',
        limit: '실행 범위 초과',
    };
    const actions = {
        query: '주문 조회', response_ready: '주문 목록 준비', order_selected: '예시 주문 선택',
        click_hold: '마우스 버튼 누름',
        copy: '예시 주문번호 복사', window: '모의 창 전환', cell_focus: '셀 선택',
        cell_write: '셀에 붙여넣기', condition_wait: '목록을 기다리는 중',
        condition_met: '목록 대기 완료', condition_timeout: '대기 한도에 도달',
        unsupported: '모의 환경에서 확인하지 못한 동작', action_failed: '실패한 동작',
        wait: '고정 대기', example_clipboard: '예시 클립보드 값 제공',
        picture_location_only: '이미지 확인은 실제 화면에서만 · 모의로는 위치만 확인',
    };

    function stateAt(initial, trace, index) {
        const state = {
            window: initial.active_window, cells: new Map(initial.cells), page: initial.page || 'idle',
            focus: initial.focus ?? null, clipboard: initial.clipboard, selectedOrder: initial.selectedOrder ?? false,
        };
        for (let i = 0; i <= index && i < trace.length; i += 1) {
            const event = trace[i];
            const details = event.details;
            switch (event.kind) {
            case 'query':
                state.page = 'loading';
                state.selectedOrder = false;
                break;
            case 'response_ready': state.page = 'ready'; break;
            case 'order_selected': state.selectedOrder = true; break;
            case 'window': state.window = details.name; break;
            case 'cell_focus': state.focus = details.cell; break;
            case 'cell_write': state.cells.set(details.cell, details.value); break;
            case 'copy':
            case 'example_clipboard': state.clipboard = details.value; break;
            default: break;
            }
        }
        return state;
    }

    function eventIndexAt(trace, timeMs) {
        let lo = 0;
        let hi = trace.length;
        while (lo < hi) {
            const mid = Math.floor((lo + hi) / 2);
            if (trace[mid].virtual_ms <= timeMs) lo = mid + 1;
            else hi = mid;
        }
        return lo - 1;
    }

    let dialog;
    let openingButton;
    let request;
    let catalog;
    let result;
    let cursor = -1;
    let playhead = 0;
    let animationFrame = null;
    const id = name => root.document.getElementById('scene-rehearsal-' + name);

    async function read(path, config = {}) {
        const response = await root.fetch('/api/rehearsal/' + path, { cache: 'no-store', ...config });
        const payload = await response.json();
        if (!response.ok) {
            const error = new Error(typeof payload.detail === 'string' ? payload.detail : '입력한 연습 장면을 확인해 주세요.');
            error.status = response.status;
            throw error;
        }
        return payload;
    }

    function stopPlayback() {
        if (animationFrame !== null) root.cancelAnimationFrame(animationFrame);
        animationFrame = null;
        id('play').textContent = '결과 재생';
    }

    function resetResult() {
        const pending = request;
        request = null;
        pending?.abort();
        stopPlayback();
        result = null;
        id('run').disabled = false;
        render();
    }

    function formatTime(timeMs) {
        return (timeMs / 1000).toFixed(6).replace(/(\.\d{3}\d*?)0+$/, '$1') + '초';
    }

    function eventLabel(event) {
        const reason = event.details.reason;
        const message = {
            condition: '지원 범위 밖의 조건 대기',
            trigger_alert: '트리거 원격 알림 · 실제 발송 미확인',
            modified_click: '보조 키를 누른 상태의 클릭은 미확인',
            retry_rule: '재시도 설정이 있는 동작은 미확인',
            background_input: '배경 입력은 장면에서 미확인',
            window_binding: '특정 창에 지정된 사이클은 장면에서 미확인',
            cycle_repeat: '여러 번 실행되는 사이클은 장면에서 미확인',
            click_verification: '화면 확인용 이미지를 사용하는 클릭은 장면에서 미확인',
            coordinates: '저장된 좌표를 확인하지 못한 동작',
            recorded_path: '저장된 드래그 경로를 확인하지 못한 동작',
            query_not_started: '주문 조회 없이 대기 한도에 도달',
            target_not_ready: '목록이 준비되기 전에 주문을 선택하려 했습니다',
            order_not_selected: '주문을 선택하기 전에 복사하려 했습니다',
            clipboard_or_focus_missing: '선택한 셀 또는 모의 클립보드 값이 없어 붙여넣지 못했습니다',
            target: '클릭한 위치의 모의 대상을 하나로 확인하지 못했습니다',
        }[reason];
        const label = message || actions[event.kind] || event.kind;
        if (!event.step) return label;
        const slot = event.step.slot == null ? '' : ' / 입력 ' + (event.step.slot + 1);
        return '단계 ' + (event.step.step + 1) + slot + ' · ' + label;
    }

    function renderPosition() {
        const { duration_ms: duration, trace } = result.outcome;
        const scrub = id('cursor');
        const times = formatTime(playhead) + ' / ' + formatTime(duration);
        scrub.value = playhead;
        scrub.setAttribute('aria-valuetext', times);
        id('clock').textContent = times + ' · ' + (cursor < 0 ? '시작 상태' : eventLabel(trace[cursor]));
    }

    function render() {
        const hasResult = Boolean(result);
        id('results').hidden = !hasResult;
        if (!hasResult) return;
        const outcome = result.outcome;
        const trace = outcome.trace;
        const frame = stateAt(result.initial, trace, cursor);
        const scrub = id('cursor');
        scrub.max = outcome.duration_ms;
        scrub.disabled = outcome.duration_ms === 0;
        renderPosition();
        id('play').disabled = !trace.length;
        id('previous').disabled = cursor < 0;
        id('next').disabled = cursor >= trace.length - 1;
        id('browser').dataset.active = frame.window === 'browser';
        id('sheet').dataset.active = frame.window === 'sheet';
        id('browser-state').textContent = {
            idle: '조회 대기', loading: '목록을 불러오는 중',
            ready: frame.selectedOrder ? 'DEMO-001 · 주문 선택됨' : 'DEMO-001 · 목록 준비됨',
        }[frame.page];
        id('b4').textContent = frame.cells.get('B4') || '빈 셀';
        id('b5').textContent = frame.cells.get('B5') || '빈 셀';
        id('b4').parentElement.dataset.selected = frame.focus === 'B4';
        id('b5').parentElement.dataset.selected = frame.focus === 'B5';
        id('clipboard').textContent = '모의 클립보드 · ' + (frame.clipboard ?? '비어 있음');
    }

    function showResult(payload) {
        result = payload;
        cursor = -1;
        playhead = 0;
        const outcome = payload.outcome;
        id('verdict').textContent = verdicts[outcome.verdict] || '확인하지 못함';
        // 확인 그림이 있는 클릭은 위치만 봤다. 그림까지 확인됐다고 읽히지 않게 판정 옆에 적는다.
        const locationOnly = Number(outcome.location_only_checks) || 0;
        if (locationOnly > 0) id('verdict').textContent += ' · 이미지 ' + locationOnly + '곳 위치만';
        id('verdict').dataset.verdict = outcome.verdict;
        id('failure').hidden = !outcome.first_difference;
        if (outcome.first_difference) {
            const event = outcome.first_difference;
            id('failure').textContent = '확인 지점 열기 · ' + formatTime(event.virtual_ms) + ' · ' + eventLabel(event);
        }
        const list = id('assertions');
        list.replaceChildren();
        for (const assertion of outcome.assertions) {
            const item = root.document.createElement('li');
            const label = {
                passed: '확인됨', failed: '실패', unverified: '미확인', example_only: '예시 값으로 확인',
            }[assertion.status] || '미확인';
            item.textContent = assertion.cell + ' · ' + label + ' · 입력 '
                + assertion.observed_writes + '회 / 기대 ' + assertion.expected_writes + '회';
            if (assertion.status === 'failed' && assertion.observed !== assertion.expected) {
                item.textContent += ' · 값 ' + (assertion.observed || '빈 셀')
                    + ' / 기대 값 ' + (assertion.expected || '빈 셀');
            }
            list.appendChild(item);
        }
        render();
    }

    function showSource() {
        const actual = id('source').value !== 'example';
        id('layout').hidden = !actual;
        id('scope-hint').textContent = actual
            ? '선택한 사이클 한 차례에서 지원되는 클릭·복사·붙여넣기·대기를 확인합니다.'
            : '예시 주문번호를 모의 표 B4에 한 번 붙여넣고 B5가 유지되는지 확인합니다.';
    }

    function parseRect(input) {
        const text = input.value.trim();
        const points = text.split(/\s*,\s*/);
        if (points.length !== 4 || points.some(point => !/^-?\d{1,6}$/.test(point))) {
            throw new Error('모의 영역은 왼쪽, 위, 오른쪽, 아래 순서의 정수 네 개로 입력하세요.');
        }
        return points.map(Number);
    }

    async function run(event) {
        event.preventDefault();
        if (request) return;
        stopPlayback();
        result = null;
        render();
        const source = id('source').value;
        const draft = { source: source === 'example' ? 'example' : 'cycle', response: id('response').value };
        const controller = new AbortController();
        request = controller;
        id('run').disabled = true;
        try {
            if (source !== 'example') {
                draft.revision = catalog?.revision || '';
                draft.cycle = Number(source);
                const condition = id('condition').value.trim();
                draft.ready_condition = condition ? Number(condition) - 1 : null;
                draft.layout = {};
                for (const field of id('layout').querySelectorAll('[data-target]')) {
                    draft.layout[field.dataset.target] = parseRect(field);
                }
            }
            id('status').textContent = '모의 상태를 계산하는 중';
            const payload = await read('runs/preview', {
                method: 'POST', headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify(draft), signal: controller.signal,
            });
            if (request !== controller) return;
            showResult(payload);
            id('status').textContent = '';
        } catch (error) {
            if (request !== controller || error.name === 'AbortError') return;
            if (source !== 'example' && error.status === 409) {
                invalidateMacro();
            } else {
                id('status').textContent = error.message;
            }
        } finally {
            if (request === controller) {
                request = null;
                id('run').disabled = false;
            }
        }
    }

    function seekEvent(next) {
        if (!result) return;
        const trace = result.outcome.trace;
        cursor = Math.max(-1, Math.min(next, trace.length - 1));
        playhead = cursor < 0 ? 0 : trace[cursor].virtual_ms;
        render();
    }

    function seekTime(timeMs) {
        if (!result) return;
        const { duration_ms: duration, trace } = result.outcome;
        playhead = Math.max(0, Math.min(timeMs, duration));
        const index = eventIndexAt(trace, playhead);
        if (index === cursor) {
            renderPosition();
        } else {
            cursor = index;
            render();
        }
    }

    function play() {
        if (!result || !result.outcome.trace.length) return;
        if (animationFrame !== null) {
            stopPlayback();
            return;
        }
        const duration = result.outcome.duration_ms;
        if (playhead >= duration) seekEvent(-1);
        const base = playhead;
        const started = root.performance.now();
        id('play').textContent = '일시정지';
        const tick = at => {
            seekTime(base + at - started);
            if (playhead >= duration) {
                stopPlayback();
                return;
            }
            animationFrame = root.requestAnimationFrame(tick);
        };
        animationFrame = root.requestAnimationFrame(tick);
    }

    function setup() {
        dialog = id('dialog');
        const form = id('form');
        form.addEventListener('submit', run);
        form.addEventListener('input', () => {
            const hadRun = Boolean(request || result);
            if (hadRun) resetResult();
            showSource();
            id('status').textContent = hadRun ? '변경된 설정으로 모의 실행을 다시 눌러 주세요.' : '';
        });
        // Native dialog defaults still handle Escape and editing shortcuts inside inputs.
        dialog.addEventListener('keydown', event => event.stopPropagation());
        id('close').addEventListener('click', () => dialog.close());
        dialog.addEventListener('close', () => {
            if (dialog.open) return;
            resetResult();
            openingButton?.focus();
        });
        id('cursor').addEventListener('input', event => {
            stopPlayback();
            seekTime(Number(event.target.value));
        });
        id('previous').addEventListener('click', () => { stopPlayback(); seekEvent(cursor - 1); });
        id('next').addEventListener('click', () => { stopPlayback(); seekEvent(cursor + 1); });
        id('play').addEventListener('click', play);
        id('failure').addEventListener('click', () => {
            if (result?.outcome.first_difference) {
                stopPlayback();
                seekEvent(result.outcome.first_difference.sequence);
            }
        });
    }

    function invalidateMacro() {
        root.RehearsalWorkspace?.invalidate();
        if (!dialog?.open) return;
        const source = id('source');
        const wasCycle = source.value !== 'example';
        // Replacing the example option also retires a catalog response still in flight.
        source.replaceChildren(source.firstElementChild.cloneNode(true));
        catalog = null;
        if (wasCycle) {
            resetResult();
            showSource();
            id('status').textContent = '';
        }
        id('catalog-status').textContent = '열린 매크로가 변경됐습니다. 사이클 목록을 보려면 이 창을 다시 여세요.';
    }

    async function open() {
        if (!dialog) setup();
        if (dialog.open) return;
        openingButton = root.document.activeElement;
        resetResult();
        catalog = null;
        id('status').textContent = '';
        id('catalog-status').textContent = '';
        const options = id('source');
        options.replaceChildren();
        const example = root.document.createElement('option');
        example.textContent = '브라우저 → 엑셀 합성 예제';
        example.value = 'example';
        options.appendChild(example);
        showSource();
        render();
        dialog.showModal();
        try {
            const loaded = await read('workspace');
            if (!dialog.open || options.firstChild !== example) return;
            catalog = loaded;
            for (const cycle of catalog.cycles) {
                const option = root.document.createElement('option');
                option.value = String(cycle.index);
                option.textContent = cycle.name;
                options.appendChild(option);
            }
        } catch (error) {
            if (dialog.open && options.firstChild === example) {
                id('catalog-status').textContent = '사이클 목록을 불러오지 못했습니다. ' + error.message;
            }
        }
    }

    if (typeof module !== 'undefined' && module.exports) {
        module.exports = { stateAt, eventIndexAt };
    } else {
        root.SceneRehearsal = { open, invalidateMacro, actions, stateAt, eventIndexAt };
    }
})(typeof globalThis !== 'undefined' ? globalThis : window);
