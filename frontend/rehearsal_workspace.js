// SPDX-FileCopyrightText: 2026 ORNel
// SPDX-License-Identifier: GPL-3.0-only
(function (root) {
    'use strict';
    const node = typeof module !== 'undefined' && module.exports;
    const review = node ? require('./record_review.js') : root.RecordReview;
    const scene = node ? require('./scene_rehearsal.js') : root.SceneRehearsal;
    const tr = s => root.ornelI18n?.t(s) || s;
    const data = root.RehearsalData;
    const ms = value => value == null ? '—' : Number(value.toFixed(3)) + ' ms';

    function timeline(rows) {
        let us = 0;
        return rows.map(row => {
            const edited_ms = us == null ? null : us / 1000;
            us = us == null || ['wait_ready','unsupported'].includes(row.kind) ? null : us + row.duration_us;
            return {...row, edited_ms};
        });
    }

    function replay(record, cursor) {
        const {outcome:{trace}, initial_state:start} = record;
        const frame = scene.stateAt({active_window:start.window, cells:Object.entries(start.cells),
            page:start.page, focus:start.focus, selectedOrder:start.selected, clipboard:start.clipboard}, trace, cursor);
        const writes = {...start.writes};
        let index = record.first;
        for (let i = 0; i <= cursor; i++) {
            const event = trace[i];
            if (event.kind === 'cursor') index = event.details.index;
            if (event.kind === 'cell_write') writes[event.details.cell] = (writes[event.details.cell] || 0) + 1;
        }
        return {...frame, writes, index, time:trace[cursor]?.virtual_ms ?? start.now_us / 1000};
    }

    function scopeOptions(state) {
        const cycles = state.cycles.map((c,i) => ({scope:{cycle:i}, name:c.name || '#'+(i+1)}));
        const actions = Object.entries(state.actions).filter(([,a]) => ['single','record','multi'].includes(a.type))
            .map(([id,a]) => ({scope:{action:id}, name:a.name || id}));
        return cycles.concat(actions);
    }

    function canRetry(record, first, last, size) {
        return Boolean(record?.id && record.compatible !== false && !record.missing && record.starts.includes(first)
            && Number.isInteger(last) && first >= 0 && last >= first && last < size);
    }

    // All per-input arrays must follow the permutation, including click-picture references.
    function editPayload(action, slot, point, delay, destination) {
        const count = action.coords.length;
        if (![slot,destination].every(n => Number.isInteger(n) && n >= 0 && n < count)
            || !Number.isFinite(delay) || delay < 0 || delay > 86400000
            || !point.every(Number.isSafeInteger)) throw Error();
        if (action.type === 'single') return {coords:[point], original_slots:[0]};
        const order = Array.from({length:count}, (_,i) => i);
        if (slot !== destination) {
            const crossed = order.slice(Math.min(slot,destination), Math.max(slot,destination)+1);
            if (crossed.some(i => !['left','right','middle','key_tap'].includes(action.buttons?.[i] || 'left')))
                throw Error();
            order.splice(slot,1);
            order.splice(destination,0,slot);
        }
        const body = {original_slots:order, coords:order.map(i => i === slot ? point : action.coords[i])};
        for (const [field, fallback] of Object.entries(review.actionEventDefaults)) {
            if (field === 'click_snap_slots' && !Array.isArray(action[field])) continue;
            body[field] = order.map(i => action[field]?.[i] ?? fallback);
            // 옮긴 클릭은 옛 확인 그림을 찾지 않고 옮긴 자리를 누른다(main.js _recClickPicture와 같은 규칙).
            if (field === 'click_snap_slots' && point.some((v,k) => v !== action.coords[slot][k])) body[field][destination] = null;
        }
        body.intervals[destination] = delay;
        body.interval_units[destination] = 'ms';
        return body;
    }

    function renderScene(host, items) {
        host.replaceChildren();
        if (!Array.isArray(items) || items.length>100) throw Error();
        for (const item of items) {
            const [l,t,r,b] = item.rect;
            if (!['text','link','button','heading','cell'].includes(item.role)
                || typeof item.label !== 'string' || item.label.length>120
                || !item.rect.every(Number.isInteger) || !(l>=0 && l<r && r<=1024 && t>=0 && t<b && b<=700))
                throw Error();
            const span = host.ownerDocument.createElement('span');
            span.textContent = item.label;
            span.dataset.role = item.role;
            Object.assign(span.style,{left:l/10.24+'%',top:t/7+'%',width:(r-l)/10.24+'%',height:(b-t)/7+'%'});
            host.append(span);
        }
    }

    function videoBox(w,h,rect) {
        if (!(w>0 && h>0 && rect.width>0 && rect.height>0)) throw Error();
        const s = Math.min(rect.width/w,rect.height/h);
        const l = rect.left+(rect.width-w*s)/2, t = rect.top+(rect.height-h*s)/2;
        return [l,t,l+w*s,t+h*s];
    }
    function matchingTargets(items,text) {
        return text ? items.filter(item=>item.label.includes(text)) : [];
    }
    if (node) {
        module.exports = {renderScene, videoBox, matchingTargets, timeline, replay, scopeOptions, canRetry, editPayload};
        return;
    }

    const names = {click:'클릭', key_down:'키 누름', key_up:'키 뗌', key_tap:'키 입력', wait:'고정 대기',
        wait_ready:'조건 대기 한도', unsupported:'확인하지 못함', unverified_effect:'확인하지 못함'};
    const explanations = {
        target_not_ready:'목록이 준비되기 전에 클릭했습니다.', target:'클릭 영역이 없거나 겹칩니다.',
        query_not_started:'먼저 조회를 눌러야 합니다.', key:'지원하지 않는 키 입력입니다.',
        condition:'준비 조건과 제한 시간을 확인하세요.', coordinates:'절대 좌표를 확인하세요.',
        recorded_input:'이 입력은 모의로 확인할 수 없습니다.', clipboard_or_focus_missing:'복사와 셀 선택을 확인하세요.',
        cycle_repeat:'사이클 반복은 확인할 수 없습니다.', timing_rule:'반복이나 가변 대기는 확인할 수 없습니다.',
    };
    const pages = {idle:'조회 전', loading:'응답 대기 중', ready:'목록 준비됨'};
    const errors = {blocked:'매크로 실행 중에는 열 수 없습니다.', full:'용량 부족으로 저장하지 못했습니다.',
        state:'저장된 시작 상태가 필요합니다. 같은 편집본과 상황으로 처음부터 시험하세요.',
        input:'좌표와 대기를 확인하세요. 누름과 뗌이 묶인 입력은 이동할 수 없습니다.',
        frame:'먼저 원본을 열고 스크린샷을 선택하거나 영상을 정지하세요.',
        unavailable:'문서나 자료가 변경됐습니다. 창을 다시 열어 주세요.'};
    let active;
    function launch() {
        const app = root.api;
        const d = root.RecordScenes.dialog(tr('편집 · 리허설 · 결과'));
        d.classList.add('scene-rehearsal', 'practice-workspace');
        const make = (tag, parent, text, cls) => {
            const el = document.createElement(tag);
            if (text != null) el.textContent = text;
            if (cls) el.className = cls;
            parent.append(el);
            return el;
        };
        const bar = p => make('div', p, null, 'scene-rehearsal__bar');
        const status = make('p',d);
        status.setAttribute('role','status');
        const body = make('div',d);
        const selection = active = {d, index:0, scope:null, record:null, mode:'mock'};
        let lease, catalog, rows = [], version, player, job, url, preview, sceneAction, busy = false;
        const originalId = 'practice-original';
        const pause = () => { clearTimeout(player); player = null; };
        const cancel = () => { if (job) data.cancel(job).catch(() => {}); };
        const cleanImage = () => { if (url) URL.revokeObjectURL(url); url = null; };
        let resetGeneration;
        const cleanup = () => {
            resetGeneration?.();
            pause();
            cancel();
            cleanImage();
            if (active === selection) {
                active = null;
                root.RecordScenes.dispose(originalId);
            }
            body.replaceChildren();
            status.textContent = '';
            if (d.open) d.close();
        };
        const showError = e => { status.textContent = tr(errors[e.message] || errors.unavailable); };
        const attempt = fn => async () => {
            if (busy) return;
            busy = true;
            body.querySelectorAll('select,input').forEach(el => el.inert = true);
            pause();
            status.textContent = '';
            try { await fn(); } catch (e) { showError(e); } finally {
                busy = false;
                body.querySelectorAll('select,input').forEach(el => el.inert = false);
            }
        };
        const button = (p, label, fn, role = 'secondary') => {
            const b = root.RecordScenes.button(tr(label),attempt(fn),role);
            p.append(b);
            return b;
        };
        const field = (p, title, value, type = 'text') => {
            const wrap = make('label',p,tr(title));
            const input = make('input',wrap);
            input.type = type;
            if (type === 'checkbox') input.checked = value;
            else input.value = value;
            return input;
        };
        const select = (p, title, list = []) => {
            const el = make('select',make('label',p,tr(title)));
            list.forEach(([v,s]) => el.add(new Option(tr(s),v)));
            return el;
        };
        const top = bar(body);
        const scopes = select(top,'시험 범위');
        const mode = select(top,'화면',[['mock','모의'],['both','원본과 비교'],['original','원본']]);
        const scenarios = select(top,'저장된 상황');
        const history = select(top,'이전 결과');
        const overview = make('details',body);
        make('summary',overview,tr('사이클과 동작 순서'));
        const outline = make('div',overview);
        const grid = make('div', body, null, 'practice-grid');
        const left = make('div',grid);
        const original = make('div',left);
        original.id = originalId;
        const mock = make('div',left,null,'practice-mock');
        const caption = make('p',mock,tr('AI 생성 장면 · 가정한 시나리오'));
        caption.hidden = true;
        const image = make('img',mock);
        image.alt = tr('승인한 장면');
        image.hidden = true;
        const browser = make('p',mock);
        const sheet = make('p',mock);
        const info = make('p',mock);
        const clock = make('output',left);
        const rail = make('div',left,null,'practice-rail');
        const current = make('p',left);
        const right = make('div',grid);
        const tabs = bar(right);
        const panes = ['편집','리허설','결과'].map((name,i) => {
            const pane = make('section', right);
            button(tabs,name,() => tab(i));
            return pane;
        });
        function tab(n) {
            panes.forEach((p,i) => {
                p.hidden = i !== n;
                tabs.children[i].setAttribute('aria-pressed', String(n === i));
            });
        }
        const [edit,setup,results] = panes;
        const editNote = make('p',edit);
        const editFields = make('div',edit,null,'scene-rehearsal__fields');
        const x = field(editFields,'X',0,'number'), y = field(editFields,'Y',0,'number');
        const delay = field(editFields,'다음까지 대기 (ms)',0,'number');
        const order = field(editFields,'액션 안 순서',1,'number');
        const editBar = bar(edit);
        const apply = button(editBar,'편집본에 적용',() => change(false),'primary');
        const undo = button(editBar,'실행 취소',() => change(true));
        undo.disabled = true;
        let undoScope;
        const occurrence = make('details',edit);
        make('summary',occurrence,tr('사이클에서 이 위치만 수정'));
        const stepOrder = field(occurrence,'사이클 안 순서',1,'number');
        const stepDelay = field(occurrence,'액션 뒤 대기 (ms)',0,'number');
        button(occurrence,'이 위치에 적용',()=>change(false,true));
        make('p',edit,tr('같은 액션을 사용하는 모든 위치가 함께 변경됩니다.'));
        const setupFields = make('div',setup,null,'scene-rehearsal__fields');
        const response = select(setupFields,'응답',Object.entries(data.tags).filter(([k])=>['fast','slow','none'].includes(k)));
        const condition = field(setupFields,'준비 조건 번호', '', 'number');
        const sample = field(setupFields,'예시 주문번호','DEMO-001');
        const expected = field(setupFields,'B4에 한 번 입력','DEMO-001');
        const protectedValue = field(setupFields,'B5 보호','B5');
        const clipboard = field(setupFields,'시작 클립보드 예시','');
        const timeout = field(setupFields,'시간 초과로 정지 예상',false,'checkbox');
        const regions = make('details',setup);
        make('summary',regions,tr('클릭 영역 · 왼쪽, 위, 오른쪽, 아래'));
        const rects = {};
        for (const input of document.querySelectorAll('#scene-rehearsal-layout [data-target]')) {
            rects[input.dataset.target] = field(regions,input.parentElement.firstChild.textContent.trim(),input.defaultValue);
        }
        const approvals = bar(setup);
        button(approvals,'합성 장면 승인',()=>approve(false));
        button(approvals,'이 장면 이미지 승인',()=>approve(true));
        make('p',setup,tr('예시 값만 입력하세요. 상황과 결과는 매크로를 JSON으로 저장할 때 이 PC에 저장됩니다.'));
        const structure = make('div',mock,null,'scene-elements');
        const edge = make('details',setup);
        make('summary',edge,tr('관리형 Edge에서 요소 선택'));
        make('p',edge,tr('별도 빈 창에서 원하는 탭을 직접 여세요. 보이는 일반 텍스트만 지원합니다. 프레임·캔버스·팝업은 원본 이미지를 사용하세요.'));
        const edgeTab = select(edge,'열어 둔 탭 번호');
        const region = field(edge,'보이는 영역 (1024 × 700)','0,0,1024,700');
        const query = field(edge,'같은 텍스트 찾기','');
        const previewList = make('div',edge,null,'practice-checks');
        let pending, watcher;
        function forgetCandidates() {
            clearInterval(watcher);
            pending = null;
            previewList.replaceChildren();
        }
        edgeTab.onchange = region.oninput = forgetCandidates;
        edge.ontoggle = () => { if (!edge.open) forgetCandidates(); };
        button(edge,'전용 창 열기 · 탭 목록 갱신',async()=>{
            forgetCandidates();
            const {tabs} = await local('edge_tabs');
            edgeTab.replaceChildren(...tabs.map(t=>new Option('#'+t,t)));
        });
        button(edge,'선택한 탭에서 후보 읽기',async()=>{
            forgetCandidates();
            const tab = edgeTab.value;
            const result = await local('edge_capture',{tab,region:region.value.split(',').map(Number)});
            const captured = pending = {tab,token:result.token,rows:[]};
            for (const [index,item] of result.items.entries()) {
                const row = make('div',previewList);
                make('span',row,item.role+' · '+item.rect.join(', '));
                const replacement = field(row,'텍스트 확인 또는 교체',item.label);
                const check = field(row,'이 텍스트 승인',false,'checkbox');
                replacement.oninput = () => {check.checked = false;};
                captured.rows.push({row,index,check,replacement,label:item.label});
            }
            query.oninput();
            let checking = false;
            watcher = setInterval(async()=>{
                if (!lease.valid()) return forgetCandidates();
                if (checking || busy) return;
                checking = true;
                try { await local('edge_check',{tab,token:captured.token}); }
                catch { if (captured === pending) forgetCandidates(); }
                finally { checking=false; }
            },1000);
        });
        query.oninput = () => {
            if (!pending) return;
            const hits = matchingTargets(pending.rows,query.value);
            for (const item of pending.rows) item.row.hidden = !!query.value && !hits.includes(item);
        };
        button(edge,'승인한 요소로 새 상황 저장',async()=>{
            if (!pending || !version) throw Error('state');
            const {tab,token,rows} = pending;
            const choices = rows.filter(r=>r.check.checked).map(r=>r.label===r.replacement.value ?
                {index:r.index,confirmed:true} : {index:r.index,replacement:r.replacement.value});
            if (!choices.length) throw Error('input');
            forgetCandidates();
            const result = await local('edge_approve',{tab,token,choices,scenario_revision:version});
            await refresh();
            await chooseScenario(result.id);
            await rebuild();
        });
        button(edge,'전용 창 닫기',async()=>{
            forgetCandidates();
            await local('edge_close');
            edgeTab.replaceChildren();
        });
        d.addEventListener('close',forgetCandidates);
        resetGeneration = root.RehearsalGeneration?.wire({setup,make,tr,select,field,button,rects,
            local:(...args)=>local(...args),version:()=>version,
            saved:async id=>{ await refresh(); await chooseScenario(id); await rebuild(); }});
        const stop = field(setup,'첫 실패에서 정지',true,'checkbox');
        const commands = bar(setup);
        const start = button(commands,'처음부터 시험',()=>run(false),'primary');
        const abort = root.RecordScenes.button(tr('실행 취소'), cancel);
        commands.append(abort);
        abort.disabled = true;
        const verdict = make('h3',results);
        const scrub = field(results,'모의 실행 시각',0,'range');
        scrub.min = '0';
        scrub.step = 'any';
        const playback = bar(results);
        button(playback,'결과 다시 보기',playResult);
        button(playback,'일시정지',pause);
        button(playback,'이전',()=>seek(Math.max(0,selection.cursor-1)));
        button(playback,'다음',()=>seek(Math.min(selection.cursor+1,selection.record.outcome.trace.length-1)));
        const checks = make('div',results,null,'practice-checks');
        const limits = make('div',results,null,'scene-rehearsal__fields');
        const first = field(limits,'시작 번호',1,'number');
        const last = field(limits,'끝 번호',1,'number');
        const retry = button(bar(results),'이 구간 다시 시험',()=>run(true));
        const reason = make('p',results);
        function updateRetry() {
            retry.disabled = !canRetry(selection.record, +first.value-1,+last.value-1,rows.length);
            reason.textContent = retry.disabled ? tr(errors.state) : '';
        }
        first.oninput = last.oninput = updateRetry;
        function clearResult() {
            resetDraft?.();
            pause();
            selection.record = null;
            selection.cursor = -1;
            checks.replaceChildren();
            verdict.textContent = tr('아직 시험하지 않았습니다.');
            history.value = '';
            scrub.disabled = true;
            [...playback.children].forEach(b => b.disabled = true);
            updateRetry();
            browser.textContent = tr(pages.idle);
            sheet.textContent = 'B4 × 0 · B5 × 0';
            info.textContent = '';
        }

        const local = (op, args={}, runs=false) => lease.send(op,{...catalog.context,...args},runs);
        const scopeArgs = () => ({scope:selection.scope, scenario_revision:version || null});
        const resetDraft = root.RehearsalCompare?.wire({host:left,make,field,select,bar,button,
            local,scopeArgs,selection,rows:()=>rows,go,videoBox,
            stepNo:(cycle,step)=>shownSteps(cycle)[step],changed:async args=>{
                selection.changing = true;
                try {
                    const response = await local('draft',args,'apply');
                    if (response.status !== 'updated') throw Error();
                    await app.getAppState();
                    await refresh();
                    await rebuild(selection.index);
                    undoScope = 'action';
                    undo.disabled = false;
                    status.textContent = tr('편집본이 변경됐습니다. 다시 시험하세요.');
                } finally { selection.changing = false; }
            }});
        function fill(select, items, empty) {
            select.replaceChildren(new Option(tr(empty),''));
            for (const row of items) select.add(new Option(data.label(row), row.id));
        }
        // 줄 번호는 사이클 목록에 보이는 것과 같게 센다(트리거 끝·녹화 묶음 표시는 빼고).
        const shownSteps = cycle => app.stepDisplayNumbers(app.appState.cycles[cycle]?.actions);
        let options;
        async function refresh() {
            const next = await lease.send('context');
            if (catalog && next.context.document_context !== catalog.context.document_context) return cleanup();
            if (catalog && catalog.context.macro_revision !== next.context.macro_revision) resetGeneration?.();
            catalog = next;
            if (catalog.items.some(row=>row.missing)) status.textContent = tr('원본 또는 상황 없음');
            const state = app.appState;
            options = scopeOptions(state);
            outline.replaceChildren();
            for (const [i,c] of state.cycles.entries()) {
                const shown = shownSteps(i);
                const steps = (c.actions || []).map((s,j) => {
                    const a = state.actions[s.action_id];
                    return shown[j]+' '+(a?.name || s.type || '—');
                }).filter((_,j) => shown[j] !== (shown[j-1] ?? 0));
                make('p',outline,(c.name || '#'+(i+1))+' · '+steps.join(' → '));
            }
            const same = options.findIndex(o => JSON.stringify(o.scope) === JSON.stringify(selection.scope));
            scopes.replaceChildren(...options.map((o,i)=>new Option(
                (o.scope.action ? tr('액션') : tr('사이클')) + ' ' + (i+1) + ' · ' + o.name,i)));
            const available = options.findIndex(o=>o.scope.action || state.cycles[o.scope.cycle]?.actions?.length);
            scopes.selectedIndex = same < 0 ? Math.max(0,available) : same;
            selection.scope = options[scopes.selectedIndex]?.scope;
            fill(scenarios,catalog.items.filter(r => r.kind !== 'run' && !r.missing),'새 상황');
            fill(history,catalog.items.filter(r => r.kind === 'run'),'결과 선택');
            scenarios.value = version || '';
        }
        function showMode() {
            selection.mode = mode.value;
            original.hidden = mode.value === 'mock';
            mock.hidden = mode.value === 'original';
            const aid = rows[selection.index]?.ref.action_id;
            const slot = rows[selection.index]?.ref.slot ?? 0;
            if (original.hidden || !aid) {
                root.RecordScenes.dispose(originalId);
                sceneAction = null;
                if (!original.hidden) original.textContent = tr('연결된 원본이 없습니다.');
                return;
            }
            if (aid === sceneAction) {
                preview.original[0] = slot;
                root.RecordScenes.follow(originalId);
                return;
            }
            sceneAction = aid;
            preview = {original:[slot]};
            root.RecordScenes.mount(originalId,{action:aid, seq:app.appState.opened_seq},null,preview,true)
                .then(() => {
                    if (sceneAction === aid && !original.childNodes.length)
                        original.textContent = tr('연결된 원본이 없습니다.');
                });
        }
        mode.onchange = showMode;
        function highlight(i, focus=false) {
            if (i !== selection.index) resetDraft?.();
            rail.children[selection.index]?.removeAttribute('aria-current');
            const row = rows[i];
            selection.index = i;
            const marker = rail.children[i];
            if (marker) {
                marker.setAttribute('aria-current','step');
                marker.scrollIntoView({block:'nearest',inline:'nearest'});
            }
            const a = app.appState.actions[row?.ref.action_id];
            const slot = row?.ref.slot ?? 0;
            const single = a?.type === 'single';
            const step = app.appState.cycles[selection.scope?.cycle]?.actions?.[row?.ref.step];
            occurrence.hidden = !a || !step || (step.interval_mode || 'fixed') !== 'fixed';
            if (!occurrence.hidden) {
                stepOrder.value = shownSteps(selection.scope.cycle)[row.ref.step];
                stepDelay.value = ((step.interval ?? 1)*review.unitSeconds(step.interval_unit)*1000).toFixed(4);
            }
            const canEdit = a && a.coord_space !== 'relative' && (single || (['record','multi'].includes(a.type)
                && row.ref.slot != null && !['drag','drag_end','move'].includes(a.buttons?.[slot])));
            editFields.hidden = apply.disabled = !canEdit;
            current.textContent = [marker?.textContent, a?.memo].filter(Boolean).join(' · ');
            editNote.textContent = canEdit ? a.name : tr('이 단계는 기존 편집기에서 수정하세요.');
            if (canEdit) {
                [x.value,y.value] = a.coords[slot];
                x.disabled = y.disabled = !single && (a.buttons?.[slot] || 'left') !== 'left';
                delay.disabled = order.disabled = single;
                delay.value = ((a.intervals?.[slot] ?? 1) * review.unitSeconds(a.interval_units?.[slot]) * 1000).toFixed(4);
                order.value = slot + 1;
            }
            clock.textContent = tr('편집 후') + ' ' + ms(row?.edited_ms);
            showMode();
            if (focus) (canEdit ? (x.disabled ? delay : x) : marker)?.focus();
        }
        function go(i) {
            pause();
            const trace = selection.record?.outcome.trace;
            const pos = trace?.findIndex(e=>e.kind === 'cursor' && e.details.index === i);
            if (pos >= 0) seek(pos);
            else if (selection.record) {
                browser.textContent = tr('이 단계까지 실행하지 않았습니다.');
                sheet.textContent = info.textContent = '';
            }
            tab(0);
            highlight(i,true);
        }
        async function rebuild(index=0) {
            clearResult();
            rows = [];
            rail.replaceChildren();
            start.disabled = true;
            original.replaceChildren();
            root.RecordScenes.dispose(originalId);
            sceneAction = null;
            editFields.hidden = occurrence.hidden = apply.disabled = true;
            current.textContent = clock.textContent = editNote.textContent = '';
            if (!selection.scope) { status.textContent = tr('녹화 액션이나 사이클이 필요합니다.'); return; }
            rows = timeline((await local('timeline',scopeArgs(),true)).rows);
            start.disabled = !version || !rows.length;
            const details = new Map();
            rows.forEach((row,i) => {
                const {action_id:aid,step,slot} = row.ref;
                const a = app.appState.actions[aid];
                if (a && slot != null && !details.has(aid)) {
                    const events = review.eventsFromAction(a,{speed:a.playback_speed,inputMode:a.input_mode});
                    details.set(aid,review.inputTimeline(events).slots);
                }
                const input = details.get(aid)?.[slot];
                const label = input && row.kind !== 'wait' ? input.label : tr(names[row.kind]);
                const duration = input && row.kind !== 'wait' ? 1000*(input.end-input.start) : row.duration_us/1000;
                const b = button(rail,'',()=>go(i),'ghost');
                b.textContent = [(i+1)+'.', ms(row.edited_ms), (step+1)+' · '+(a?.name || ''), label,
                    row.point?.join(', '), duration ? ms(duration) : '', row.picture && tr('위치만 확인')].filter(Boolean).join(' ');
            });
            first.value = 1;
            last.value = rows.length;
            highlight(Math.max(0,Math.min(index,rows.length-1)));
        }
        function forgetVersion() {
            resetGeneration?.();
            caption.hidden = true;
            forgetCandidates();
            structure.replaceChildren();
            version = null;
            scenarios.value = '';
            cleanImage();
            image.hidden = true;
            image.removeAttribute('src');
            clearResult();
            start.disabled = true;
        }
        setupFields.oninput = regions.oninput = () => { if (!busy) forgetVersion(); };
        async function chooseScenario(id) {
            forgetVersion();
            if (!id) return;
            const saved = await local('read',{id});
            if (!saved.compatible) throw Error();
            const s = saved.setup;
            if (saved.elements) renderScene(structure,saved.elements);
            response.value = s.response;
            condition.value = s.ready_condition == null ? '' : s.ready_condition+1;
            sample.value = s.sample;
            expected.value = s.expected;
            protectedValue.value = s.protected;
            clipboard.value = s.clipboard ?? '';
            timeout.checked = s.timeout;
            for (const [k,r] of Object.entries(rects)) r.value = s.layout[k].join(', ');
            if (saved.kind === 'frame' || saved.kind === 'generated') {
                caption.hidden = saved.kind !== 'generated';
                url = URL.createObjectURL(await local('image',{id}));
                image.src = url;
                image.hidden = false;
            }
            version = scenarios.value = id;
        }
        async function approve(withFrame) {
            const frame = withFrame ? root.RecordScenes.selectedFrame(originalId) : null;
            if (withFrame && !frame) throw Error('frame');
            const layout = Object.fromEntries(Object.entries(rects).map(([k,r])=>{
                const values = r.value.split(',');
                if (values.length !== 4 || values.some(v=>!v.trim() || !Number.isSafeInteger(Number(v)))) throw Error('input');
                return [k,values.map(Number)];
            }));
            const setup = {layout, response:response.value, sample:sample.value, expected:expected.value,
                protected:protectedValue.value, timeout:timeout.checked, clipboard:clipboard.value || null,
                ready_condition:condition.value ? Number(condition.value)-1 : null};
            const result = await local('approve',{approved:true,setup,frame,kind:'manual'});
            await refresh();
            await chooseScenario(result.id);
            await rebuild(selection.index);
            status.textContent = tr('새 상황을 승인했습니다.');
        }
        async function change(revert, useStep=false) {
            const ref = rows[selection.index]?.ref;
            const place = useStep ? shownSteps(selection.scope.cycle).indexOf(stepOrder.valueAsNumber) : order.valueAsNumber-1;
            selection.changing = true;
            try {
                if (revert) await app.undo(undoScope);
                else if (useStep) {
                    const state = app.appState;
                    const result = await app.post('cycle/step/occurrence', {
                        opened_seq:state.opened_seq, macro_fingerprint:state.macro_fingerprint,
                        cycle_index:selection.scope.cycle, step_index:ref.step,
                        destination:place, wait_ms:stepDelay.valueAsNumber,
                    });
                    if (result?.status !== 'updated') throw Error('input');
                }
                else {
                    const state = app.appState;
                    const action = structuredClone(state.actions[ref.action_id]);
                    app._recLinkLegacyClickPictures(action);
                    const point = x.disabled ? action.coords[ref.slot] : [x.valueAsNumber,y.valueAsNumber];
                    let fields;
                    try { fields = editPayload(action,ref.slot ?? 0,point,delay.valueAsNumber,order.valueAsNumber-1); }
                    catch { throw Error('input'); }
                    const result = await app.post('action/edit',{action_id:ref.action_id, ...fields,
                        record_edit_context:{opened_seq:state.opened_seq,macro_fingerprint:state.macro_fingerprint}});
                    if (result?.status !== 'updated') throw Error('input');
                }
                undo.disabled = revert;
                undoScope = useStep ? 'cycle' : 'action';
                await app.getAppState();
                await refresh();
                await rebuild(selection.index);
                if (!revert) {
                    const moved = rows.findIndex(r => useStep ? r.ref.step === place
                        : r.ref.step === ref.step && r.ref.slot === place);
                    if (moved >= 0) highlight(moved);
                }
                status.textContent = tr('편집본이 변경됐습니다. 다시 시험하세요.');
            } finally { selection.changing = false; }
        }
        function seek(cursor) {
            const record = selection.record;
            if (!record || cursor < 0) return;
            const event = record.outcome.trace[cursor];
            if (!event) return;
            selection.cursor = cursor;
            const frame = replay(record,cursor);
            highlight(frame.index);
            scrub.value = frame.time;
            clock.textContent += ' · '+tr('모의 실행 시각')+' '+ms(frame.time);
            browser.textContent = [tr(frame.window === 'sheet' ? '표' : '브라우저'), tr(pages[frame.page]),
                frame.selectedOrder && tr('주문 선택됨'), frame.focus].filter(Boolean).join(' · ');
            sheet.textContent = ['B4','B5'].map(c => c+' '+frame.cells.get(c)+' × '+(frame.writes[c]||0)).join(' · ');
            info.textContent = [tr(explanations[event.details.reason] || scene.actions[event.kind] || names[rows[frame.index]?.kind]),
                tr('클립보드')+' '+(frame.clipboard ?? '—')].join(' · ');
            const end = cursor === record.outcome.trace.length-1;
            for (const [i, check] of record.outcome.assertions.entries()) {
                const seen = frame.writes[check.cell] || 0;
                const state = end ? check.status : seen > check.expected_writes ? 'failed' : 'unverified';
                checks.children[i].textContent = check.cell+' · '+tr(data.tags[state])+' · '+seen+' / '+check.expected_writes;
            }
        }
        scrub.oninput = () => {
            pause();
            seek(scene.eventIndexAt(selection.record.outcome.trace,+scrub.value));
        };
        function playResult() {
            const trace = selection.record.outcome.trace;
            let i = 0;
            const tick = () => {
                seek(i++);
                if (i < trace.length) player = setTimeout(tick,Math.max(25,trace[i].virtual_ms-trace[i-1].virtual_ms));
            };
            tick();
        }
        function display(record) {
            selection.record = record;
            history.value = record.id || '';
            const {outcome} = record;
            const event = outcome.first_difference;
            const trace = outcome.trace;
            verdict.textContent = [tr(data.tags[outcome.verdict]), outcome.location_only_checks &&
                (tr('이미지는 검사하지 않고 위치만 확인') + ' × '+outcome.location_only_checks),
                record.status === 'full' && tr(errors.full)].filter(Boolean).join(' · ');
            scrub.min = record.initial_state.now_us / 1000;
            scrub.max = outcome.duration_ms;
            scrub.disabled = !trace.length;
            [...playback.children].forEach(b => b.disabled = !trace.length);
            checks.replaceChildren();
            const jump = pos => {
                const index = replay(record,pos).index;
                first.value = index+1;
                if (+last.value <= index) last.value = index+1;
                updateRetry();
                go(index);
            };
            for (const check of outcome.assertions) {
                const write = trace.findLastIndex(e=>e.kind === 'cell_write' && e.details.cell === check.cell);
                button(checks,check.cell,()=>jump(write >= 0 ? write : event?.sequence ?? trace.length-1));
            }
            for (const [pos,e] of trace.entries()) {
                if (e.sequence === event?.sequence || ['unsupported','picture_location_only','action_failed'].includes(e.kind)) {
                    const b = button(checks,'',()=>jump(pos));
                    b.textContent = ms(e.virtual_ms)+' · '+tr(explanations[e.details.reason] || scene.actions[e.kind] || '확인하지 못함');
                }
            }
            tab(2);
            first.value = record.first+1;
            last.value = record.last+1;
            updateRetry();
            seek(event?.sequence ?? trace.length-1);
        }
        async function run(partial) {
            if (!version || !selection.scope) throw Error('state');
            const span = {};
            if (partial) {
                const a = +first.value-1, b = +last.value-1;
                if (!canRetry(selection.record,a,b,rows.length)) throw Error('state');
                Object.assign(span,{previous:selection.record.id,first:a,last:b});
            }
            job = data.token();
            abort.disabled = false;
            try {
                const result = await local('start',{...scopeArgs(),...span,stop_first:stop.checked,request_id:job},true);
                if (!result.outcome) { clearResult(); status.textContent = tr(data.tags.cancelled); return; }
                await refresh();
                display(result);
            } finally { job = null; abort.disabled = true; }
        }
        scopes.onchange = attempt(async()=>{
            selection.scope = options[scopes.selectedIndex].scope;
            await rebuild();
            tab(0);
        });
        scenarios.onchange = attempt(async()=>{
            await chooseScenario(scenarios.value);
            await rebuild(selection.index);
            tab(1);
        });
        history.onchange = attempt(async()=>{
            if (!history.value) return clearResult();
            const record = await local('read',{id:history.value},true);
            const index = options.findIndex(o => JSON.stringify(o.scope) === JSON.stringify(record.scope));
            if (!record.compatible || index < 0) { clearResult(); throw Error('state'); }
            scopes.selectedIndex = index;
            selection.scope = record.scope;
            await chooseScenario(record.scenario_revision);
            await rebuild();
            display(record);
        });
        selection.cleanup = cleanup;
        tab(0);
        attempt(async()=>{
            lease = await data.view(d,cleanup);
            await refresh();
            await rebuild();
            setTimeout(() => scopes.focus(),0);
        })();
    }
    root.RehearsalWorkspace = {launch, invalidate() {
        if (active && !active.changing) active.cleanup();
    }};
})(globalThis);
