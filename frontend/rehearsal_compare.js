// SPDX-FileCopyrightText: 2026 ORNel
// SPDX-License-Identifier: GPL-3.0-only
// Transient evidence. Never pass a crop or a mock result into a macro edit.
(function (root) {
    const tr = s => root.ornelI18n?.t(s) || s;
    function wire({host, make, field, select, bar, button, local, scopeArgs, selection, rows, go, changed, videoBox, stepNo}) {
        const doc = document;
        const notes = make('details',host);
        make('summary',notes,tr('원본 검사와 편집 초안'));
        const fields = parent => make('div',parent,null,'scene-rehearsal__fields');
        const group = fields(notes);
        const first = field(group,'첫 프레임',1,'number');
        const last = field(group,'끝 프레임',1,'number');
        const old = field(group,'기존 영역','0,0,32,32');
        const next = field(group,'새 영역','0,0,40,40');
        const threshold = field(group,'일치 기준',0.95,'number');
        const mode = select(group,'보임 검사',[['visible','보임'],['absent','안 보임'],['again','재등장']]);
        const hold = field(group,'유지 (ms)',0,'number');
        const timeout = field(group,'최대 대기 (ms)',5000,'number');
        const failure = select(group,'실패 시',[['stop','정지'],['skip','건너뛰기']]);
        make('p',notes,tr('현재 이미지를 기준으로 원본 픽셀 영역을 입력하세요. 최대 60장까지 검사합니다. 보였다는 사실만 확인합니다.'));
        const result = make('div',notes,null,'practice-checks');
        const panel = 'practice-original';
        const frame = () => {
            const f = root.RecordScenes.selectedFrame(panel);
            if (!f) throw Error('frame');
            return f;
        };
        button(notes,'현재 프레임부터',()=>{
            const f = frame();
            first.value = last.value = f.index+1;
        });
        button(notes,'이 범위만 승인하고 검사',async()=>{
            result.replaceChildren();
            const f = frame();
            const rect = el => el.value.split(',').map(Number);
            const value = await local('scan',{action:f.action,key:f.key,reference:f.index,approved:true,
                first:+first.value-1,last:+last.value-1,old:rect(old),new:rect(next),threshold:+threshold.value,
                hold:+hold.value,mode:mode.value,timeout:timeout.valueAsNumber,failure:failure.value});
            const open = n => root.RecordScenes.openFrame(panel,f.key,n);
            make('p',result,[tr('검사한 프레임'),value.tested,tr('공백 (ms)'),JSON.stringify(value.gaps),
                tr('이 화면이 보이면 다음 · 초안'),value.draft.timeout+' ms',failure.selectedOptions[0].text].join(' · '));
            if (value.difference != null) {
                open(value.difference);
                button(result,'첫 차이 보기',()=>open(value.difference));
            }
            const explain = a => [a.at ? a.at.join(',') : tr('안 보임'),a.score,
                a.ambiguous && tr('오판 후보'), a.reappeared && tr('재등장'),a.stable+' ms',a.held?'✓':'—'].filter(Boolean).join(' ');
            for (const r of value.rows) {
                const b = button(result,'',()=>open(r.index));
                b.textContent = '#'+(r.index+1)+' · '+r.pts+' ms · '+explain(r.old)+' → '+explain(r.new);
            }
        });

        const edit = make('details',host);
        make('summary',edit,tr('클릭 위치와 사용처'));
        const coords = fields(edit);
        const x = field(coords,'새 X',0,'number'), y = field(coords,'새 Y',0,'number');
        const only = field(edit,'이번 사용처에만 사본 연결',false,'checkbox');
        const accept = field(edit,'기존 대상과 새 대상이 같은 버튼임을 확인',false,'checkbox');
        const impact = make('div',edit);
        let proposed, mapping;
        const forget = () => {
            proposed = mapping = null;
            apply.disabled = true;
            impact.replaceChildren();
        };
        edit.addEventListener('input',e=>{ if (e.target !== accept) forget(); else apply.disabled = true; });
        const target = () => ({...scopeArgs(),index:selection.index,point:[x.valueAsNumber,y.valueAsNumber],
            only:only.checked,...mapping});
        const show = async () => {
            if (!accept.checked || pick.checked && !mapping) throw Error('input');
            const args = target();
            const draft = await local('draft',args,true);
            impact.replaceChildren();
            make('p',impact,draft.before.join(', ')+' → '+draft.after.join(', ')+' · '+tr('키와 드래그 짝 유지'));
            for (const [cycle,step] of draft.uses) {
                const hit = !draft.only || (cycle===args.scope.cycle && step===rows()[args.index].ref.step);
                make('p',impact,[hit?tr('변경'):tr('유지'),tr('사이클'),cycle+1,'#'+stepNo(cycle,step),tr('확인하지 못함')].join(' '));
            }
            proposed = {...args,approval:draft.approval};
            apply.disabled = false;
        };
        button(edit,'사용처와 전후 비교',show);
        const apply = button(edit,'확인한 위치 적용',async()=>{
            if (!proposed || !accept.checked || proposed.index !== selection.index) throw Error();
            const args = proposed;
            forget();
            await changed(args);
        });
        apply.disabled = true;
        const pick = field(edit,'표시된 창과 배율을 확인하고 원본에서 선택',false,'checkbox');
        const meta = make('p',edit);
        const source = doc.getElementById(panel);
        source.addEventListener('click',e=>{
            if (!pick.checked || !e.target.matches('.scene-stage img,.scene-stage video')) return;
            forget();
            const f = root.RecordScenes.selectedFrame(panel);
            const geom = root.RecordScenes.geometry(panel);
            const el = e.target;
            if (!geom || !f || geom.action !== rows()[selection.index]?.ref.action_id) {
                meta.textContent = tr('창과 배율을 확인할 수 없어 좌표를 직접 입력해야 합니다.');
                return;
            }
            const box = videoBox(el.videoWidth||el.naturalWidth,el.videoHeight||el.naturalHeight,el.getBoundingClientRect());
            if (e.clientX<box[0] || e.clientX>=box[2] || e.clientY<box[1] || e.clientY>=box[3]) return;
            const [l,t,r,b] = geom.bounds;
            x.value = l+Math.floor((e.clientX-box[0])*(r-l)/(box[2]-box[0]));
            y.value = t+Math.floor((e.clientY-box[1])*(b-t)/(box[3]-box[1]));
            meta.textContent = geom.window.join(', ')+' · '+geom.scale+'%';
            mapping = {shown:{...geom,box},pointer:[e.clientX,e.clientY]};
            accept.checked = false;
        });

        const sim = make('details',host);
        make('summary',sim,tr('같은 시작 상태에서 비교'));
        const picks = fields(sim);
        const delay = field(picks,'선택 뒤 가상 대기 (ms)',0,'number');
        const sample = field(picks,'대신 읽을 예시 값','');
        const noteType = select(picks,'검사 초안',['실행 입력','목표 토글','순서 의존성','시작 준비'].map(s=>[s,s]));
        const expected = field(picks,'기대값 또는 먼저 할 번호','');
        const report = make('div',sim,null,'practice-checks');
        const actions = bar(sim);
        let cursor = -1;
        const test = async opts => {
            const scope = scopeArgs();
            if (!scope.scenario_revision) throw Error('state');
            const index = selection.index;
            const value = await local('compare',{...scope,index,...opts},true);
            report.replaceChildren();
            const trace = value.after.trace;
            const indexes = trace.filter(e=>e.kind==='cursor').map(e=>e.details.index);
            const at = pos => trace.slice(0,pos+1).reverse().find(e=>e.kind==='cursor')?.details.index;
            const tag = v => tr(root.RehearsalData.tags[v.verdict])+' · '+v.duration_ms+' ms';
            make('p',report,[value.comparable ? tr('같은 시작 상태') : tr('미확인 분기 있음'),
                tag(value.before)+' → '+tag(value.after), tr('미실행')+' '+value.remaining].join(' · '));
            if (value.difference != null) {
                const n = at(value.difference);
                if (Number.isInteger(n)) button(report,'처음 달라진 동작',()=>go(Math.min(rows().length-1,n)));
            }
            for (const p of value.points) make('p',report,p.point.join(', ')+' '+(p.verified?'✓':'—'));
            for (const c of value.after.assertions)
                make('p',report,[c.cell,c.observed,c.observed_writes,tr(root.RehearsalData.tags[c.status])].join(' · '));
            for (const [i,event] of trace.entries()) {
                if (event.kind === 'cursor') continue;
                const n = at(i);
                const b = button(report,'',()=>go(Math.min(rows().length-1,n)));
                b.textContent = ['#'+(n+1),event.virtual_ms+' ms',tr(root.SceneRehearsal.actions[event.kind] || event.kind),
                    event.details.value].filter(Boolean).join(' · ');
            }
            if (expected.value) {
                const j = Number(expected.value)-1;
                const checked = noteType.value === '순서 의존성' && indexes.includes(j) && indexes.includes(index);
                make('p',report,[tr(noteType.value),expected.value,
                    checked ? tr(indexes.indexOf(j)<indexes.indexOf(index)?'통과':'실패') : tr('확인하지 못함')].join(' · '));
            }
        };
        button(actions,'좌표 초안 비교',()=>test({point:target().point,probe:true}));
        button(actions,'이 동작만 실행 제외',()=>test({skip:selection.index}));
        button(actions,'여기까지',()=>{cursor=selection.index;return test({through:cursor,wait_ms:delay.valueAsNumber});});
        button(actions,'한 단계 더',()=>test({through:cursor=Math.min(cursor+1,rows().length-1),wait_ms:delay.valueAsNumber}));
        button(actions,'예시 값 승인 후 비교',()=>test({example:{index:selection.index,approved:true,value:sample.value}}));
        return () => {
            forget();
            accept.checked = pick.checked = false;
            result.replaceChildren();
            report.replaceChildren();
            cursor = -1;
            meta.textContent = '';
        };
    }
    root.RehearsalCompare = {wire};
})(globalThis);
