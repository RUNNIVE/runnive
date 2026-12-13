// SPDX-FileCopyrightText: 2026 ORNel
// SPDX-License-Identifier: GPL-3.0-only
// 오버레이도 Ornel 서버가 내려주는 화면이다. 주소를 박아두면 서버가 8000이 아닌
// 포트로 열렸을 때 정지/일시중지 버튼이 조용히 아무 일도 안 한다.
function apiBase() { return `${location.origin}/api`; }
function wsBase() {
    return `${location.protocol === 'https:' ? 'wss' : 'ws'}://${location.host}`;
}

// Ornel floating execution-status overlay. Lives in its own small pywebview window
// (see backend/execution_overlay_window.py) - connects to the same WebSocket the main
// window uses and renders whatever the engine reports via execution_status
// (see MacroEngine._report_execution_status in macro_core.py).
(function () {
    const UNIT_SECONDS = { ms: 0.001, s: 1, m: 60, h: 3600 };
    let status = {};
    let ws = null;
    let pauseKeys = 'Pause';     // ⚙️ 설정의 '일시정지 키 하나 더'가 있으면 'Pause · ctrl+alt+p'(노트북엔 Pause 키가 없는 것이 많다)
    let notice = null;      // {text, until(초)} - 연결된 AI가 화면을 봤다 같은 짧은 알림(4차 점검 B2)

    function fmtClock(totalSeconds) {
        const sec = Math.max(0, Math.floor(totalSeconds));
        const m = Math.floor(sec / 60);
        const s = sec % 60;
        return `${String(m).padStart(2, '0')}:${String(s).padStart(2, '0')}`;
    }

    // 📊 큰 목록·반복의 진행 - " · 1,234 / 3,000 · 남은 시간 약 52분"(4차 점검 D7). 남은 시간은 한 항목이 끝난 뒤부터 보인다.
    function fmtRemaining(seconds) {
        if (seconds == null || !isFinite(seconds)) return '';
        if (seconds < 60) return '1분 안';
        const minutes = Math.round(seconds / 60);
        if (minutes < 60) return `약 ${minutes}분`;
        const h = Math.floor(minutes / 60);
        const m = minutes % 60;
        return m ? `약 ${h}시간 ${m}분` : `약 ${h}시간`;
    }

    function loopProgressText(p) {
        if (!p || !p.total) return '';
        const n = (v) => Number(v).toLocaleString(typeof document !== 'undefined' && document.documentElement.dataset.lang === 'en' ? 'en-US' : 'ko-KR');
        const left = fmtRemaining(p.eta_seconds);
        return ` · ${n(p.index)} / ${n(p.total)}${left ? ` · 남은 시간 ${left}` : ''}`;
    }

    function render() {
        const s = status;
        document.getElementById('dryrun-badge').classList.toggle('hidden', !s.dry_run);
        const aiBadge = document.getElementById('ai-badge');
        const initiator = s.run_initiator || '';
        aiBadge.textContent = '🤖 AI 조작 중';
        aiBadge.classList.toggle('hidden', initiator !== 'AI 에이전트');
        document.getElementById('step-badge').classList.toggle('hidden', !s.step_mode);

        // 일시중지: 배지 + 카드 테두리 + 버튼 문구/색을 한꺼번에 뒤집는다.
        const paused = !!s.is_paused;
        document.getElementById('pause-badge').classList.toggle('hidden', !paused);
        document.getElementById('overlay-card').classList.toggle('is-paused', paused);
        const pauseBtn = document.getElementById('pause-btn');
        pauseBtn.textContent = paused ? `▶ 재개 (${pauseKeys})` : `⏸ 일시정지 (${pauseKeys})`;
        pauseBtn.classList.toggle('resume', paused);

        // Step controls exist only while stepping. "다음 단계" is enabled only while actually
        // parked at a gate - clicking it mid-action would just pre-set the gate and silently
        // skip the NEXT pause, which looks like the button double-fired.
        const stepNextBtn = document.getElementById('step-next-btn');
        const stepContinueBtn = document.getElementById('step-continue-btn');
        stepNextBtn.classList.toggle('hidden', !s.step_mode);
        stepContinueBtn.classList.toggle('hidden', !s.step_mode);
        stepNextBtn.disabled = !s.step_paused;

        document.getElementById('cycle-label').textContent = s.cycle_name
            ? `${(s.cycle_index ?? 0) + 1}/${s.cycle_total ?? 1} · ${s.cycle_name}${loopProgressText(s.loop_progress)}`
            : '대기 중';

        document.getElementById('prev-label').textContent = s.prev_action_name ? `✔ ${s.prev_action_name}` : '-';
        // While paused, the "진행" row is what's about to run, not what's running - say so, so the
        // user knows the highlighted point on screen hasn't been clicked yet.
        const currPrefix = (s.step_mode && s.step_paused) ? '⏸ 대기 중 → ' : '▶ ';
        document.getElementById('curr-label').textContent = s.curr_action_name
            ? `${currPrefix}${s.curr_action_name}${s.curr_action_progress ? ` (${s.curr_action_progress})` : ''}`
            : '-';
        document.getElementById('next-label').textContent = s.next_action_name ? `⏳ ${s.next_action_name}` : '-';

        const watchNames = s.background_watch_names || [];
        document.getElementById('watch-label').textContent = watchNames.length
            ? `👁 백그라운드 감시: ${watchNames.join(', ')}`
            : '';
    }

    function renderNotice() {
        const on = notice && (Date.now() / 1000) < notice.until;
        document.getElementById('notice-label').textContent = on ? notice.text : '';
    }

    function renderTime() {
        renderNotice();
        const s = status;
        const timeLabel = document.getElementById('time-label');
        if (!s.global_start_time) { timeLabel.textContent = ''; return; }

        // 일시중지된 시간은 경과에서 뺀다(엔진의 _now()와 같은 계산). 멈춰 있는 동안에는
        // paused_total이 아직 안 늘어나므로, 멈춘 시각(paused_since)에서 시계를 얼려둔다.
        const nowSec = (s.is_paused && s.paused_since) ? s.paused_since : (Date.now() / 1000);
        const elapsed = nowSec - s.global_start_time - (s.paused_total || 0);
        if (s.global_loop_mode === 'duration') {
            const unitMul = UNIT_SECONDS[s.global_loop_duration_unit || 's'] || 1;
            const totalSeconds = (s.global_loop_duration || 0) * unitMul;
            timeLabel.textContent = `${fmtClock(elapsed)} / ${fmtClock(totalSeconds)}`;
        } else if (s.global_loop_mode === 'count') {
            timeLabel.textContent = `${fmtClock(elapsed)} · ${(s.global_run_count || 0) + 1}/${s.global_loop_count}회`;
        } else {
            timeLabel.textContent = `${fmtClock(elapsed)} 경과`;
        }
    }

    function connectWebSocket() {
        // ?client=overlay - 상태 바는 매크로 전체(state_update)를 받지 않는다(4차 점검 G3).
        ws = new WebSocket(`${wsBase()}/ws?client=overlay`,
            typeof window.ornelSessionProtocols === 'function' ? window.ornelSessionProtocols() : []);
        ws.onmessage = (event) => {
            const msg = JSON.parse(event.data);
            if (msg.type === 'execution_status' || msg.type === 'agent_execution_status') {
                status = msg.data || {};
                refreshStopKeys();
                render();
                renderTime();
            } else if (msg.type === 'overlay_notice') {
                notice = msg.data || null;
                renderNotice();
            }
        };
        ws.onclose = () => {
            setTimeout(connectWebSocket, 1000);
        };
    }

    document.getElementById('stop-btn').addEventListener('click', () => {
        fetch(`${apiBase()}/engine/stop`, { method: 'POST' });
    });

    document.getElementById('pause-btn').addEventListener('click', () => {
        // 엔진이 토글 결과를 execution_status로 즉시 브로드캐스트하므로(_publish_pause_state)
        // 여기서 낙관적 갱신은 하지 않는다 - 실제 상태만 화면에 반영된다.
        fetch(`${apiBase()}/engine/toggle_pause`, { method: 'POST' });
    });

    document.getElementById('step-next-btn').addEventListener('click', () => {
        // Optimistic local disable: the engine's own "no longer paused" broadcast arrives a beat
        // later, and without this a fast double-click would queue a second advance.
        document.getElementById('step-next-btn').disabled = true;
        fetch(`${apiBase()}/engine/step_next`, { method: 'POST' });
    });

    document.getElementById('step-continue-btn').addEventListener('click', () => {
        fetch(`${apiBase()}/engine/step_toggle`, {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ enabled: false }),
        });
    });

    // ⏹ 단추에 지금 먹는 정지 키를 적는다 - '정지 키 하나 더'를 정해도 'F10'만 보여 먹는지 몰랐다(2026-11-23 16차 a).
    // 상태 바 창은 실행마다 다시 쓰이므로 상태가 올 때 가끔(10초에 한 번까지) 다시 읽는다. 못 읽으면 F10 그대로.
    let stopKeysReadAt = 0;
    // 🌙 화면 밝기도 같은 설정에서 읽는다(2026-12-05). 머리의 localStorage 읽기만으로는 본 창이 아직 값을 적기 전이나
    // 저장소가 비워진 뒤(끌 때 비워짐)에 뜬 상태 바가 밝게 나왔다.
    function applyTheme(theme) {
        if (!['light', 'dark', 'system'].includes(theme)) return;
        document.documentElement.dataset.theme = theme;
        try { localStorage.setItem('ornel-theme', theme); } catch (e) { /* 저장소가 막혀도 이번 화면은 바뀐다 */ }
    }
    function refreshStopKeys() {
        const now = Date.now();
        if (now - stopKeysReadAt < 10000) return;
        stopKeysReadAt = now;
        fetch(`${apiBase()}/settings/app`)
            .then(r => r.json())
            .then(res => {
                applyTheme(res && res.settings && res.settings.theme);
                const extra = String((res && res.settings && res.settings.extra_stop_hotkey) || '').trim();
                document.getElementById('stop-btn').textContent = extra ? `⏹ 정지 (F10 · ${extra})` : '⏹ 정지 (F10)';
                const pause = String((res && res.settings && res.settings.extra_pause_hotkey) || '').trim();
                pauseKeys = pause ? `Pause · ${pause}` : 'Pause';
                const pauseBtn = document.getElementById('pause-btn');
                if (pauseBtn && !pauseBtn.classList.contains('resume')) pauseBtn.textContent = `⏸ 일시정지 (${pauseKeys})`;
            })
            .catch(() => {});
    }

    setInterval(renderTime, 500);
    connectWebSocket();
    refreshStopKeys();

    // Initial paint - the window can open slightly after the first broadcast, so read
    // whatever the engine already has instead of showing an empty card until the next update.
    fetch(`${apiBase()}/state`)
        .then(r => r.json())
        .then(s => {
            status = s.execution_status || {};
            notice = s.overlay_notice || null;
            render();
            renderTime();
        })
        .catch(() => {});
})();
