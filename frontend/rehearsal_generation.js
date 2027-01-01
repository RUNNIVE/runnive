// SPDX-FileCopyrightText: 2026 ORNel
// SPDX-License-Identifier: GPL-3.0-only
(function(root) {
    const warning = '민감하거나 기밀인 작업·정보가 포함된 매크로에는 외부 API 생성을 절대 사용하지 마세요.';
    const title = 'AI 생성 장면 · 가정한 시나리오';

    function wire({setup, make, tr, select, field, button, local, version, rects, saved}) {
        const pane = make('details',setup);
        make('summary',pane,tr('연습 화면 추가 · 예시 이미지 만들기'));
        make('p',pane,tr('저장된 상황을 선택하고 가상의 설명과 값만 직접 입력하세요. 로컬 모델이 없으면 생성되지 않습니다.'));
        make('p',pane,tr(warning));
        const provider = select(pane,'생성 방식',[
            ['local','로컬 · 외부 API 꺼짐'],['OpenAI','OpenAI API']]);
        const external = make('div',pane);
        make('p',external,tr('설정의 보안 키 보관함에 RUNNIVE_SCENE_OPENAI 이름으로 키를 저장하세요. 외부 이용 요금이 발생할 수 있습니다.'));
        const label = select(external,'이 매크로의 작업과 정보',[
            ['unknown','확인 안 됨'],['sensitive','민감'],['confidential','기밀'],['public','민감하거나 기밀인 내용이 없음을 확인함']]);
        const desc = field(pane,'가상 화면 설명','');
        const value = field(pane,'가상 예시 값','');
        desc.maxLength = 800;
        value.maxLength = 120;
        const notice = make('p',pane);
        const generate = button(pane,'이미지 만들기',prepare);
        const preview = make('div',pane);
        const text = make('pre',preview);
        make('p',preview,tr('이미 전송한 요청은 취소할 수 없습니다. 실제 정보가 없는지 본문을 확인하세요.'));
        make('p',preview,tr(warning));
        const send = button(preview,'이 예시만 한 번 전송',submit);
        const candidate = make('div',pane);
        make('p',candidate,tr(title));
        const image = make('img',candidate);
        image.alt = tr(title);
        const areas = make('p',candidate);
        const confirmed = field(candidate,'이미지와 클릭 영역이 맞는지 다시 확인했습니다.',false,'checkbox');
        const accept = button(candidate,'이미지를 새 상황으로 저장',async()=>{
            if (!pending || !confirmed.checked) return;
            const result = await local('gen_accept',{...pending,layout_confirmed:true});
            pending = null;
            await saved(result.id);
        });
        confirmed.onchange = () => { accept.disabled = !confirmed.checked; };
        const cancel = root.RecordScenes.button(tr('생성 취소 · 후보 버리기'),()=>reset());
        pane.append(cancel);
        let serial = 0, approval, pending, url, active = false;
        const api = () => provider.value === 'OpenAI';
        const allowed = () => provider.value === 'local' || (api() && label.value === 'public');
        const args = () => ({scenario_revision:version(),example:{description:desc.value,value:value.value}});
        function clear() {
            serial++;
            if (active) local('gen_cancel').catch(()=>{});
            active = false;
            if (url) URL.revokeObjectURL(url);
            url = approval = pending = null;
            image.removeAttribute('src');
            text.textContent = notice.textContent = areas.textContent = '';
            confirmed.checked = false;
            preview.hidden = candidate.hidden = send.disabled = accept.disabled = true;
            external.hidden = !api();
            generate.textContent = tr(api() ? '전송할 본문 확인' : '이미지 만들기');
            generate.disabled = !allowed() || !desc.value.trim();
        }
        function reset() {
            provider.value = 'local';
            label.value = 'unknown';
            desc.value = value.value = '';
            clear();
        }
        async function work(fn) {
            const stamp = serial;
            active = true;
            notice.textContent = tr('처리 중');
            try { await fn(stamp); }
            catch {
                if (stamp !== serial) return;
                clear();
                notice.textContent = tr('이미지를 만들지 못했습니다. 상황과 문서, 로컬 모델 또는 비밀 키를 확인하세요.');
            }
        }
        async function show(stamp, op, fields) {
            const result = await local(op,fields);
            if (stamp !== serial) return;
            const info = {candidate:result.candidate,scenario_revision:fields.scenario_revision};
            const blob = await local('gen_image',info);
            if (stamp !== serial || version() !== info.scenario_revision) return;
            pending = info;
            url = URL.createObjectURL(blob);
            image.src = url;
            areas.textContent = Object.entries(rects).map(([k,v])=>k+' '+v.value).join(' · ');
            candidate.hidden = false;
            notice.textContent = '';
        }
        async function prepare() {
            if (!allowed() || !desc.value.trim()) return;
            if (!version()) throw Error('state');
            clear();
            await work(async stamp=>{
                const data = args();
                if (!api()) return show(stamp,'gen_local',data);
                data.provider = provider.value;
                const review = await local('gen_review',{scenario_revision:version(),provider:data.provider,sensitivity:label.value});
                if (!review.enabled || serial !== stamp) throw Error();
                const result = await local('gen_preview',data);
                if (serial !== stamp || result.provider !== data.provider) throw Error();
                approval = {data,token:result.token};
                text.textContent = result.provider+'\n'+result.payload;
                preview.hidden = send.disabled = false;
                notice.textContent = '';
            });
        }
        async function submit() {
            if (!approval || !api() || !allowed()) return;
            const {data,token} = approval;
            if (JSON.stringify(data) !== JSON.stringify({...args(),provider:provider.value})) return clear();
            approval = null;
            preview.hidden = send.disabled = true;
            text.textContent = '';
            await work(stamp=>show(stamp,'gen_send',{...data,token,confirmed:true}));
        }
        pane.ontoggle = () => { if (!pane.open) reset(); };
        provider.onchange = () => { label.value='unknown'; clear(); };
        label.onchange = desc.oninput = value.oninput = clear;
        reset();
        return reset;
    }
    root.RehearsalGeneration = {wire};
})(window);
