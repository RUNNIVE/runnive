// SPDX-FileCopyrightText: 2026 ORNel
// SPDX-License-Identifier: GPL-3.0-only
// Scene metadata stays in this module. Never put it in appState or the editable action.
(() => {
    const tr = s => window.ornelI18n?.t(s) || s;
    const endpoint = '/api/record/scenes';
    const panels = new Map();
    const request = async (op, args = {}) => {
        try {
            const res = await fetch(endpoint, {
                method: 'POST', cache: 'no-store', headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify({ op, ...args }),
            });
            if (!res.ok) throw new Error();
            if (res.headers.get('Content-Type')?.startsWith('application/octet-stream')) return await res.blob();
            return await res.json();
        } catch { return { status: 'unavailable' }; }
    };
    // A new, painted document replaces the old one. Retired pages cannot renew or read.
    const running = '매크로 실행 중에는 장면을 볼 수 없습니다. 실행이 끝난 뒤 다시 여세요.';
    let ready;
    const pageReady = () => ready ??= new Promise(resolve =>
        requestAnimationFrame(() => requestAnimationFrame(async () => {
            const result = await request('page');
            if (result.status !== 'ok') ready = null;
            resolve(result);
        })));
    const collapseAll = () => {
        for (const panel of panels.values()) panel.collapse?.();
    };
    if (typeof document !== 'undefined') {
        if (window.ornelSessionProtocols?.().length) pageReady();
        document.addEventListener('visibilitychange', () => { 
            if (document.hidden) collapseAll();
            else for (const panel of panels.values()) panel.reopen?.();
        });
        window.addEventListener('pagehide', collapseAll);
        window.addEventListener('pageshow', e => {
            if (e.persisted) { ready = null; pageReady(); }
        });
    }
    const time = ms => [Math.floor(ms / 60000), Math.floor(ms / 1000) % 60]
        .map(n => String(n).padStart(2, '0')).join(':') + '.' + Math.floor(ms % 1000 / 100);
    const size = bytes => (bytes / 1048576).toFixed(1) + ' MiB';
    const button = (text, fn, role = 'secondary') => {
        const b = document.createElement('button');
        b.type = 'button';
        b.className = 'btn btn-sm btn-' + role;
        b.textContent = text;
        b.onclick = fn;
        return b;
    };
    function dialog(title) {
        const d = document.createElement('dialog');
        d.className = 'scene-dialog';
        d.setAttribute('aria-label', title);
        const heading = document.createElement('h3');
        heading.textContent = title;
        const close = button('닫기', () => d.close(), 'ghost');
        const header = document.createElement('header');
        header.append(heading, close);
        d.append(header);
        document.body.append(d);
        d.onclose = () => { dispose(d.id); d.remove(); };
        d.addEventListener('keydown', e => e.stopPropagation());
        d.showModal();
        return d;
    }

    function choose(app) {
        const d = dialog('녹화 시작');
        const form = document.createElement('form');
        form.innerHTML = `
            <label><input type="radio" name="kind" value="actions" checked> 동작만 녹화</label>
            <label><input type="radio" name="kind" value="photo"> 장면 이미지도 저장 <strong>추천</strong></label>
            <p class="scene-reason">가볍고 용량이 작습니다.</p>
            <label><input type="radio" name="kind" value="video" disabled> 영상도 녹화</label>
            <p class="scene-video-note">이 환경에서는 영상을 녹화할 수 없습니다.</p>
            <section hidden>
                <div class="scene-row"><select class="input-field" aria-label="녹화할 화면"></select>
                <button type="button" class="btn btn-sm btn-secondary">화면 식별</button></div>
                <p>이 화면의 알림과 민감한 정보도 저장됩니다. 장면은 이 PC에만 저장합니다. 다른 화면의 동작도 기록됩니다.</p>
                <p>로그인 전에는 Pause를 누르고 일시정지 표시를 확인하세요.</p>
            </section>
            <p role="status"></p>
            <button class="btn btn-primary" type="submit">녹화 시작</button>`;
        d.append(form);
        const select = form.querySelector('select'), section = form.querySelector('section');
        const submit = form.querySelector('[type=submit]'), identify = section.querySelector('button');
        const note = form.querySelector('[role=status]');
        const kind = () => form.elements.kind.value;
        let choice;
        d.addEventListener('close', () => {
            if (choice?.token) request('cancel', { token: choice.token });
        });
        function refresh() {
            const only = kind() === 'actions';
            section.hidden = only;
            submit.disabled = !only && !choice?.screens?.length;
            submit.textContent = only ? '녹화 시작' : '이 화면 녹화';
            note.textContent = !only && choice && !choice.screens?.length ? '녹화할 화면을 구분할 수 없습니다.' : '';
        }
        async function load() {
            choice = await request('choose');
            if (!d.open) {
                if (choice.token) request('cancel', { token: choice.token });
                return;
            }
            const labels = choice.screens || [];
            select.replaceChildren(...labels.map(([x, y, r, b], i) =>
                new Option('#' + (i + 1) + '  ·  ' + (r - x) + ' × ' + (b - y) + '  ·  (' + x + ', ' + y + ')', i)));
            form.querySelector('[value=video]').disabled = !choice.video;
            form.querySelector('.scene-video-note').hidden = !!choice.video;
            refresh();
        }
        identify.onclick = async () => {
            identify.disabled = submit.disabled = true;
            const result = await request('identify', { token: choice?.token });
            if (result.status !== 'identified') await load();
            identify.disabled = false;
            refresh();
        };
        form.onchange = refresh;
        form.onsubmit = async e => {
            e.preventDefault();
            if (submit.disabled || !e.isTrusted) return;
            submit.disabled = true;
            const res = kind() === 'actions' ? await app.post('engine/toggle_record')
                : await request('start', { token: choice.token, kind: kind(), index: Number(select.value), confirm: true });
            if (['starting', 'recording', 'stopped'].includes(res?.status)) d.close();
            else {
                await load();
                note.textContent = res?.status === 'no_space'
                    ? '장면을 저장할 공간이 부족합니다. 저장된 장면을 삭제하거나 동작만 녹화하세요.'
                    : res?.message || '장면을 시작하지 못했습니다. 화면을 다시 선택하거나 동작만 녹화하세요.';
            }
        };
        form.querySelector('[checked]').focus();
        load();
    }

    function dispose(id) {
        panels.get(id)?.destroy();
        panels.delete(id);
    }

    function focus(view) {
        const rows = (view.rows || []).filter(r => r.indices);
        const group = rows[view.anchorMoving ?? view.anchor]?.indices || [];
        return group.find(i => view.selected.has(i)) ?? [...view.selected].at(-1) ?? 0;
    }

    // Keep the original media positions for decoding. A mark is the frame BEFORE an input.
    function sceneClock({times, marks}, view, rec) {
        const events = view?.events || [];
        let zero = 0;
        for (let i=0; i<marks.length; i++) {
            if (!Number.isInteger(marks[i])) continue;
            const t = events[rec ? rec.original.indexOf(i) : i]?.t;
            zero = Math.max(0, times[marks[i]] - (Number.isFinite(t) ? t*1000 : 0));
            break;
        }
        const format = window.RecordReview?.fmtTime ?? (seconds => time(Math.round(seconds*10)*100));
        const label = (ms, t) => Number.isFinite(t) ? format(t)
            : ms < zero ? tr('시작 전') : format((ms-zero)/1000);
        return {zero, label, ticks: duration => [0, duration / 2, duration].map(ms => label(ms))};
    }

    function blockStart(scheduled=false) {
        if (typeof document === 'undefined') return false;
        const banner = document.querySelector?.('.scene-dialog[open] .scene-start-notice, .scene-view[open] > .scene-start-notice');
        if (!banner) return false;
        banner.hidden = false;
        banner.textContent = tr(scheduled ? '장면 미리보기가 열려 있어 예약 실행을 시작하지 못했습니다. 미리보기를 닫고 다시 시작하세요.' : '장면 창을 닫은 뒤 F9 또는 ▶로 다시 시작하세요.');
        banner.focus();
        banner.scrollIntoView({block:'nearest'});
        return true;
    }

    function startNotice(parent, visible=false) {
        const banner = document.createElement('div');
        banner.className = 'scene-start-notice';
        banner.tabIndex = -1;
        banner.setAttribute('role','alert');
        banner.hidden = !visible;
        if (visible) banner.textContent = tr('장면 창을 닫은 뒤 F9 또는 ▶로 다시 시작하세요.');
        parent.append(banner);
    }

    function nearest(times, ms) {
        let low = 0, high = times.length;
        while (low < high) {
            const mid = (low + high) >> 1;
            if (times[mid] <= ms) low = mid + 1;
            else high = mid;
        }
        return Math.max(0, low - 1);
    }

    async function mount(id, context, view, rec, open = false, timeline = null) {
        dispose(id);
        const host = document.getElementById(id);
        if (!host || !window.ornelSessionProtocols?.().length) return;
        const panel = { destroy() { host.replaceChildren(); } };
        panels.set(id, panel);
        const live = () => panels.get(id) === panel && host.isConnected;
        const { page } = await pageReady();
        if (!live()) return;
        const info = await request('info', context);
        if (!live()) return;
        if (info.status !== 'ok') {
            if (info.status === 'running') host.textContent = running;
            else if (['failed', 'unavailable'].includes(info.status))
                host.textContent = '장면을 열지 못했습니다. 동작은 계속 편집하세요.';
            return;
        }
        const { key, times, marks, duration } = info;
        const clock = sceneClock(info, view, rec);
        const video = info.kind === 'video';
        const details = document.createElement('details');
        details.className = 'scene-view';
        details.innerHTML = `
          <summary>장면 <span>이 순간 보기</span></summary>
          <div class="scene-row"><strong>녹화 당시 화면</strong><output></output></div>
          <p role="status"></p>
          <div class="scene-stage"><img draggable="false" alt="녹화 당시 화면" hidden></div>
          <div class="scene-track"><div></div><input aria-label="장면 시간" type="range" min="0" value="0"></div>
          <div class="scene-row scene-ticks" aria-hidden="true"></div>
          <div class="scene-row scene-controls"></div>`;
        if (id !== 'scene-step') startNotice(details);
        host.append(details);
        const track = details.querySelector('.scene-track'), range = track.querySelector('input');
        const note = details.querySelector('p');
        let frame = details.querySelector('img');
        if (video) {
            const player = document.createElement('video');
            player.muted = player.playsInline = player.disablePictureInPicture = true;
            player.disableRemotePlayback = true;
            player.hidden = true;
            frame.replaceWith(player);
            frame = player;
        }
        const output = details.querySelector('output'), controls = details.querySelector('.scene-controls');
        const stamp = (ms,t) => {
            const text = clock.label(ms,t) + ' / ' + clock.label(duration);
            output.textContent = range.title = text;
            range.setAttribute('aria-valuetext', text);
        };
        const ticks = details.querySelector('.scene-ticks');
        for (const text of clock.ticks(duration)) {
            const tick = document.createElement('span');
            tick.textContent = text;
            ticks.append(tick);
        }
        range.max = duration || 1;
        range.disabled = times.length === 1;
        const marker = (stamp, seam) => {
            const mark = document.createElement('i');
            mark.style.left = (stamp / (duration || 1) * 100) + '%';
            if (seam) mark.className = 'seam';
            mark.title = (seam ? 'Pause · ' : '') + clock.label(stamp);
            track.firstChild.append(mark);
        };
        new Set(marks.filter(Number.isInteger)).forEach(i => marker(times[i], false));
        info.breaks.forEach(ms => { if (ms <= duration) marker(ms, true); });
        let index = 0, url, timer, current, wanted, loading = false;
        let blank = false, rest = null, asked = false;     // 타임라인 전용: 사진 없는 입력 · 실패 뒤 쉬는 중
        const clear = () => {
            frame.hidden = true;
            if (video) frame.pause();
            frame.removeAttribute('src');
            if (video) frame.load();
            if (url) URL.revokeObjectURL(url);
            url = null;
        };
        // The strip shares this viewer ticket. Never pass blobs or URLs to the editor.
        const shots=Array.from({length:Math.min(12,times.length)},
            (_,j,n=Math.min(12,times.length))=>nearest(times,clock.zero+(duration-clock.zero)*j/n));
        async function sample(session) {
            const liveSession=()=>live() && session===current && !document.hidden && details.open;
            const images=[];
            const count=shots.length;
            const sampleVideo=video?document.createElement('video'):null;
            if(video){
                sampleVideo.muted=true;
                sampleVideo.src=url;
                session.decoder=sampleVideo;
            }
            for(let j=0;j<count && liveSession();j++){
                const at=shots[j];
                let image;
                if(video){
                    await new Promise((resolve,reject)=>{
                        sampleVideo.onseeked=resolve;
                        sampleVideo.onerror=reject;
                        sampleVideo.currentTime=times[at]/1000;
                    });
                    image=sampleVideo;
                }else{
                    session.sample=request('read',{...context,page,key,index:at,ticket:session.ticket});
                    const blob=await session.sample;
                    if(!liveSession()||!(blob instanceof Blob)) return;
                    image=await createImageBitmap(blob);
                }
                if(!liveSession()){image.close?.();return;}
                const tile=document.createElement('canvas');
                tile.width=160;tile.height=90;
                tile.getContext('2d').drawImage(image,0,0,160,90);
                image.close?.();
                images.push(tile);
                timeline.strip(images);
            }
        }
        function loaded(){
            if(!current||!url||!live())return;
            if(!frame.hidden)timeline.show();
            if(!current.sampling){
                current.sampling=true;
                sample(current).catch(()=>{ /* A missing thumbnail does not invalidate the main frame. */ });
            }
        }
        if(timeline) frame.addEventListener(video?'seeked':'load',loaded);
        function stop() {
            const session = current;
            timeline?.clear();
            if(session?.decoder){
                session.decoder.removeAttribute('src');
                session.decoder.load();
            }
            current = wanted = null;
            clearInterval(timer);
            clearTimeout(session?.watchdog);
            clear();
            if (session) {
                // Wait for pending reads and for the last visible frame to leave the compositor.
                const release = () => request('close', { ticket: session.ticket });
                return Promise.allSettled([session.read, session.sample]).then(() =>
                    new Promise(resolve=>requestAnimationFrame(()=>requestAnimationFrame(resolve))))
                    .then(release).catch(()=>null);
            }
        }
        function error(status) {
            stop();
            note.textContent = status === 'running' ? running : '장면을 열지 못했습니다. 동작은 계속 편집하세요.';
            if (!timeline) return;
            // 재생은 화면 갱신마다 사진을 청한다. 실패하면 잠깐 쉬고, 그사이 청한 것이 있을 때만 한 번 다시 연다.
            asked = false;
            clearTimeout(rest);
            rest = setTimeout(() => {
                rest = null;
                if (asked && live()) timeline.reopened?.();
            }, 1500);
            timeline.missing?.(tr(note.textContent));
        }
        // Hide before the six-second server deadline, even if the next request hangs.
        function arm(session, sent) {
            const remaining = sent + 4000 - Date.now();
            if (remaining <= 0 || remaining > 4000 || document.hidden || !details.open) {
                stop();
                return false;
            }
            clearTimeout(session.watchdog);
            session.watchdog = setTimeout(() => {
                if (current === session) panel.collapse();
            }, remaining);
            return true;
        }
        function begin() {
            const ticket = Array.from(crypto.getRandomValues(new Uint8Array(16)), n => n.toString(16).padStart(2, '0')).join('');
            const session = current = { ticket };
            timer = setInterval(async () => {
                if (current !== session) return;
                if (!live() || !details.open || document.hidden || !details.getClientRects().length)
                    return panel.collapse();
                if (!url || session.checking) return;
                session.checking = true;
                const sent = Date.now();
                const result = await request('check', { ...context, page, key, ticket });
                if (current !== session) return;
                session.checking = false;
                if (result.status !== 'ok') return error(result.status);
                arm(session, sent);
            }, 1200);
        }
        frame.onerror = () => { if (url) error(); };
        async function paint() {
            if (loading) return;
            loading = true;
            try {
                while (current && wanted !== null) {
                    const session = current, n = wanted;
                    wanted = null;
                    if (!video || !session.read) {
                        session.sent = Date.now();
                        session.read = request('read', { ...context, page, key, index: n, ticket: session.ticket });
                    }
                    const blob = await session.read;
                    // 한 장씩 차례로 읽으므로 받은 사진은 늘 지금 보이는 것보다 새것이다. 버리면 시간 선을 끄는 내내 멈춰 보인다.
                    if (session !== current || !live()) continue;
                    if (!(blob instanceof Blob)) { error(blob?.status); break; }
                    if (!url && !arm(session, session.sent)) break;
                    if (video) {
                        if (!url) {
                            url = URL.createObjectURL(blob.slice(0, blob.size, 'video/mp4'));
                            frame.src = url;
                        }
                        frame.hidden = blank;
                        if (frame.readyState) frame.currentTime = times[n] / 1000;
                        continue;
                    }
                    clear();
                    url = URL.createObjectURL(blob.slice(0, blob.size, 'image/jpeg'));
                    frame.src = url;
                    frame.hidden = blank;
                }
            } finally { loading = false; }
        }
        function seek(n, t) {
            if (!live() || !details.open || document.hidden) return;
            if (!current) begin();
            blank = false;
            if (video) frame.pause();
            index = wanted = Math.min(times.length - 1, Math.max(0, n));
            note.textContent = '';
            range.value = times[index];
            stamp(times[index], t);
            prev.disabled = index === 0;
            next.disabled = index === times.length - 1;
            paint();
        }
        const reason = (slot, mark) => slot == null || mark === null ? '새 동작에는 장면이 없습니다.'
            : mark === 'outside' ? '선택한 화면 밖'
            : mark === 'unknown' ? '입력 화면을 확인할 수 없습니다.' : '이때는 장면이 없습니다. 시간 막대로 찾아보세요.';
        function follow() {
            if (!details.open || !live()) return;
            const i = view ? focus(view) : 0;
            const slot = rec ? rec.original[i] : i;
            const mark = slot == null ? null : marks[slot];
            if (Number.isInteger(mark)) return seek(mark, view?.events?.[i]?.t);
            index = -1;
            stop();
            prev.disabled = true;
            next.disabled = false;
            output.textContent = '';
            note.textContent = reason(slot, mark);
        }
        const prev = video ? button('−2s', () => seek(nearest(times, frame.currentTime * 1000 - 2000)))
            : button('이전 장면', () => seek(index - 1));
        const next = video ? button('+2s', () => seek(nearest(times, frame.currentTime * 1000 + 2000)))
            : button('다음 장면', () => seek(index + 1));
        if (video) {
            const play = button('재생', async () => {
                if (!url || !current) return;
                if (!frame.paused) return frame.pause();
                try { await frame.play(); } catch (e) { if (e.name !== 'AbortError') error(); }
            });
            const speed = document.createElement('select');
            speed.className = 'input-field';
            speed.setAttribute('aria-label', '영상 배속');
            speed.append(new Option('1×', '1'), new Option('0.5×', '0.5'));
            speed.onchange = () => { frame.playbackRate = Number(speed.value); };
            frame.onloadedmetadata = () => {
                if (!current || !url || index < 0) return;
                frame.currentTime = times[index] / 1000;
                frame.playbackRate = Number(speed.value);
            };
            frame.onplay = () => { play.textContent = '일시정지'; };
            frame.onpause = () => { play.textContent = '재생'; };
            frame.ontimeupdate = () => {
                if (!url || !current || frame.paused) return;
                const ms = frame.currentTime * 1000;
                index = nearest(times, ms);
                range.value = ms;
                stamp(ms);
                prev.disabled = index === 0;
                next.disabled = index === times.length - 1;
            };
            controls.append(play, speed);
        }
        controls.append(prev, next, button('이 순간 보기', follow, 'ghost'));
        range.oninput = () => seek(nearest(times, Number(range.value)));
        range.onkeydown = e => {
            if (e.key !== 'ArrowLeft' && e.key !== 'ArrowRight') return;
            e.stopPropagation();
            e.preventDefault();
            seek(index + (e.key === 'ArrowLeft' ? -1 : 1));
        };
        details.oncontextmenu = e => e.preventDefault();
        details.ontoggle = () => {
            stop();
            if (!details.open || !live()) return;
            for (const other of panels.values()) {
                if (other !== panel) other.collapse?.();
            }
            follow();
        };
        panel.collapse = () => { stop(); details.open = false; };
        panel.follow = follow;
        // approve only a displayed, settled frame.
        panel.openFrame = (source,n) => { if (source === key) seek(n); };
        panel.geometry = () => {
            const f = panel.selectedFrame();
            const g = f && info.geometry?.[f.index];
            return g && {...g, ...f};
        };
        panel.selectedFrame = () => {
            if (!live() || !details.open || !current || !url || frame.hidden || loading || index < 0) return null;
            if (video ? !frame.paused || frame.seeking || frame.readyState < 2 : !frame.complete || !frame.naturalWidth)
                return null;
            const n = video ? nearest(times, Math.round(frame.currentTime * 1000)) : index;
            return {action:context.action, key, index:n, pts:times[n]};
        };
        panel.key = key;
        panel.destroy = () => { stop(); host.replaceChildren(); };
        if (context.review) {
            const footer = document.getElementById('scene-review-actions');
            footer.hidden = false;
            panel.destroy = () => { stop(); host.replaceChildren(); footer.hidden = true; };
        }
        const remove = button(context.review ? '장면만 버리기' : '장면 삭제', () => removeClips([key]), 'danger');
        details.append(remove);
        details.open = open;
        if(timeline){
            details.ontoggle=()=>{if(!details.open) stop();};
            // Claude Code (2026-12-22): 타임라인에는 사진을 다시 펼칠 단추가 없다. 창이 가려지거나 신호가 늦어 닫힌 사진은
            // 창이 다시 보일 때와 다음 입력을 고를 때 되살린다. 최소화·그림 찍기로 일부러 닫은 동안(held)은 열지 않는다.
            let held=false;
            // follow는 목록에서 고른 입력을 본다. 타임라인은 시간 선 자리로 스스로 다시 그린다.
            const again=()=>timeline.reopened?timeline.reopened():follow();
            panel.reopen=()=>{
                if(held||details.open&&current||!live()||document.hidden)return;
                details.open=true;
                again();
            };
            timeline.ready({
                marks,times,scale:devicePixelRatio,
                zero:clock.zero,
                suspend(){held=true;details.open=false;return stop();},
                resume(){held=false;if(live()){details.open=true;again();}},
                call(op,args={},runs=false){
                    if(!live()||!current||!details.open)throw Error();
                    return window.RehearsalData.sceneCall(op,{...args,page,ticket:current.ticket},runs);
                },
                count:shots.length,shots:shots.map(n=>times[n]),
                bounds:Object.values(info.geometry||{})[0]?.bounds,
                // 어느 모니터를 찍었는지 모르고 모니터가 둘 이상이면 사진 위 클릭 자리를 알 수 없다. 모니터가 하나면 전체 화면과 사진의 비율이 같다.
                get unplaced(){
                    if(this.bounds)return false;
                    const s=view?.screen,w=frame.naturalWidth||frame.videoWidth,h=frame.naturalHeight||frame.videoHeight;
                    return marks.includes('outside')||!s||!h||Math.abs(s.w*h/(s.h*w)-1)>.01;
                },
                seek(slot,moment=null){
                    if(!live()||held||document.hidden)return;
                    if(rest){asked=true;return;}
                    if(!details.open)details.open=true;
                    const mark=slot==null?null:marks[slot];
                    if(!Number.isInteger(mark)&&moment==null){
                        if(!timeline.missing){
                            if(current)stop();
                            return;
                        }
                        // 사진 없는 입력: 세션과 사진 줄은 두고 큰 사진만 비운다. 아직 안 열렸으면 사진 줄을 받으려고 숨긴 채 연다.
                        const first=marks.find(Number.isInteger);
                        if(!current&&first!==undefined)seek(first);
                        blank=frame.hidden=true;
                        timeline.missing(tr(reason(slot,mark)));
                        return;
                    }
                    const target=moment==null?mark:nearest(times,moment);
                    if(blank||target!==index||!current)seek(target);
                }
            });
        }
    }

    async function removeClips(keys) {
        const list = await request('list');
        if (!list.clips) return;
        const items = list.clips.filter(item => keys.includes(item.key));
        const sum = k => items.reduce((count, item) => count + item[k], 0);
        const counts = [items.length, sum('frames'), sum('documents')].join(' / ');
        if (!items.length || !window.confirm(tr('장면을 삭제할까요? 연결된 모든 매크로에서 사라져요.') + '\n' + tr('녹화 / 화면 / 문서 연결 수') + '  ' + counts)) return;
        for (const [id, panel] of panels) if (keys.includes(panel.key)) dispose(id);
        // discard cached derivatives before deleting the clip.
        window.RehearsalWorkspace?.invalidate();
        const res = await request('delete', { keys });
        if (res.status === 'pending') window.alert(tr('삭제 대기 중'));
        else if (res.status !== 'deleted') window.alert(tr('삭제하지 못했습니다.'));
        refreshLinks();
    }

    async function manage() {
        const d = dialog('저장된 장면 관리');
        const list = document.createElement('div');
        d.append(list);
        async function render() {
            const result = await request('list');
            list.replaceChildren();
            if (!result.clips) { list.textContent = '장면 저장소를 열지 못했습니다.'; return; }
            const actions = document.createElement('div');
            actions.className = 'scene-row';
            actions.append(size(result.used) + ' / ' + size(result.limit));
            const erase = async keys => { await removeClips(keys); await render(); };
            if (result.clips.length) actions.append(button('전체 삭제', () => erase(result.clips.map(i => i.key)), 'danger'));
            list.append(actions);
            for (const item of result.clips) {
                const row = document.createElement('div');
                row.className = 'scene-row scene-item';
                const label = document.createElement('span');
                const tag = item.pending ? '삭제 대기 중' : item.draft ? '저장 전' : '보관 중';
                label.textContent = [item.kind === 'video' ? 'MP4' : 'JPG', new Date(item.created * 1000).toLocaleString(), tr(tag),
                    time(item.duration), size(item.size), tr('연결된 매크로') + ' ' + item.documents].join(' · ');
                row.append(label, button('삭제', () => erase([item.key]), 'danger'));
                list.append(row);
            }
        }
        render();
    }

    let seq, linked = new Set(), generation = 0;
    function decorate(row, action) {
        const target = row.querySelector('.simple-step-actions, .lib-name');
        if (!target) return;
        target.querySelector('.scene-link')?.remove();
        if (!linked.has(action)) return;
        const link = button('이 순간 보기', e => {
            e.stopPropagation();
            const d = dialog('장면');
            startNotice(d,true);
            const slot = document.createElement('div');
            slot.id = 'scene-step';
            d.append(slot);
            d.onclose = () => { dispose(slot.id); d.remove(); };
            mount(slot.id, { action, seq }, null, null, true);
        }, 'ghost');
        link.classList.add('scene-link');
        target.append(link);
    }
    async function refreshLinks(state) {
        if (!window.ornelSessionProtocols?.().length) return;
        if (state && seq !== state.opened_seq) {
            for (const id of panels.keys()) dispose(id);
            seq = state.opened_seq;
            linked.clear();
        }
        if (!Number.isSafeInteger(seq)) return;
        const revision = ++generation;
        const result = await request('linked', { seq });
        if (generation !== revision || result.status === 'running') return;
        linked = new Set(result.actions || []);
        document.querySelectorAll('.simple-step-row[data-aid], .lib-row[data-aid]').forEach(row => decorate(row, row.dataset.aid));
    }
    async function saved(app) {
        if (!linked.size) return;
        const result = await request('linked', { seq });
        if (result.failed) app.notify('매크로는 저장했지만 장면을 연결하지 못했습니다. 닫기 전에 다시 저장하세요.');
    }
    window.RecordScenes = { sceneClock, blockStart, choose, manage, dialog, button, pageReady, release: ticket => request('close', { ticket }), mount, dispose, saved, follow: id => panels.get(id)?.follow?.(),
        openFrame: (id,key,n) => panels.get(id)?.openFrame?.(key,n),
        geometry: id => panels.get(id)?.geometry?.(),
        selectedFrame: id => panels.get(id)?.selectedFrame(), decorate, refreshLinks, nearest, focus };
})();