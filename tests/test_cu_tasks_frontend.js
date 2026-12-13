// SPDX-FileCopyrightText: 2026 ORNel
// SPDX-License-Identifier: GPL-3.0-only
// 4.2 AI Computer Use '작업으로 보기' 화면 약속 - 값은 가린 채로, 그림은 앱 화면 표식으로, 편집은 원본 번호로.
const fs = require('fs');

const html = fs.readFileSync('frontend/index.html', 'utf8');
const js = fs.readFileSync('frontend/main.js', 'utf8');
const css = fs.readFileSync('frontend/style.css', 'utf8');

function check(value, message) {
    if (!value) throw new Error(message);
}

function method(name) {
    const start = js.indexOf(`    ${name}(`) >= 0 ? js.indexOf(`    ${name}(`) : js.indexOf(`    async ${name}(`);
    check(start >= 0, `${name}이 없습니다.`);
    const next = js.slice(start + 10).search(/\n    (async )?[a-zA-Z_]+\([^)]*\) \{/);
    return js.slice(start, next < 0 ? undefined : start + 10 + next);
}

// 열기는 POST(앱 창 Origin), 상세는 X-Ornel-App 표식이 붙는 cuGet으로.
check(method('cuOpenTasks').includes("this.post(`cu/records/${encodeURIComponent(recordId)}/open`"), '기록 열기가 POST가 아닙니다.');
check(method('cuLoadTask').includes('this.cuGet(`cu/records/'), '작업 상세를 앱 화면 표식 없이 읽습니다.');
// 근거 그림은 <img src=서버주소>가 아니라 표식을 붙인 fetch → blob 주소로(표식 없는 요청은 서버가 거절한다).
const evidence = method('cuRenderEvidence');
check(evidence.includes("headers: { 'X-Ornel-App': '1' }") && evidence.includes('URL.createObjectURL'),
    '근거 그림을 앱 화면 표식으로 받지 않습니다.');
check(evidence.includes('URL.revokeObjectURL'), '이전 근거 그림 주소를 놓아 주지 않습니다.');
check(!/<img[^>]+src="\$\{this\.baseUrl\}/.test(evidence), '근거 그림을 서버 주소로 바로 읽습니다.');
// 입력 값은 화면에 길이만, 값 보기는 누른 그 하나만(다른 단계를 고르면 사라짐).
const steps = method('cuTaskSteps');
check(steps.includes('●●●') && !steps.includes('step.value.value'), '단계 목록에 입력 값이 그대로 나옵니다.');
check(method('cuRevealValue').includes('/reveal-value/') && method('cuRevealValue').includes('box.textContent = result.value'),
    '값 보기가 한 개만 화면에 보이는 방식이 아닙니다.');
// 단계·작업 번호에는 #·~가 있다 - 주소에는 반드시 encodeURIComponent, 화면에는 data-* 로.
check(!/onclick="api\.cu(Edit|Split|Merge|RenameTask|RevealValue)\(/.test(js), '편집 단추가 번호를 onclick 글자로 넘깁니다.');
check(evidence.includes('encodeURIComponent(stepId)'), '근거 그림 주소에 단계 번호를 인코딩하지 않습니다.');
// 편집 종류는 서버 덮개와 같은 이름.
const click = method('cuAnalysisClick');
for (const op of ["op: 'split', before", "op: 'merge', at"]) check(click.includes(op), `편집 '${op}'이 없습니다.`);
check(method('cuRenameTask').includes("op: 'label', anchor: t.first_step"), '이름 편집이 작업 첫 단계 번호에 묶이지 않습니다.');
// 목록이 다시 그려져도(새 기록 찾음) 연 분석은 남는다.
check(method('cuRenderDetail').includes('this.cuRenderAnalysis()'), '목록을 다시 그리면 연 분석이 사라집니다.');
// 결과 배지는 상태색 + 글자.
for (const state of ['success', 'paused', 'error']) {
    check(css.includes(`.cu-badge[data-state="${state}"]`), `결과 배지 색(${state})이 없습니다.`);
}
// 도움말에 작업으로 보기·값 가림 설명.
check(html.includes('<h4 class="edit-section-title">작업으로 보기</h4>') && html.includes('<h4 class="edit-section-title">입력 값과 근거 화면</h4>'),
    '도움말에 작업으로 보기 설명이 없습니다.');

console.log('cu tasks frontend contract tests passed');

// 4.3 실행 단위로 만들기 - 승격은 앱 창 POST로만, 리허설 상태는 표식 붙은 cuGet으로, 저장 판이 열리면 주 단추는 하나.
const review = method('cuReviewCall');
check(review.includes('this.post(`cu/records/${encodeURIComponent(a.record_id)}/${path}`'), '검토 요청이 앱 창 POST가 아닙니다.');
check(method('cuPollRehearsal').includes('this.cuGet(`cu/rehearsal/'), '리허설 상태를 앱 화면 표식 없이 읽습니다.');
check(method('cuReviewCreate').includes('preview_token: sv.preview.preview_token'), '저장할 때 확인한 미리보기 표를 넘기지 않습니다.');
check(method('cuRenderReview').includes("${rv.save ? '' :"), '저장 판이 열려도 아래 저장 단추가 남아 주 단추가 둘이 됩니다.');
check(method('cuReviewSaveHtml').includes('name="cu-dest"') && method('cuReviewSaveHtml').includes('value="new_file"'),
    '저장할 때 목적지를 보이고 바꿀 수 없습니다.');
check(method('cuReviewDecide').includes("...base"), '결정 하나를 바꿀 때 다른 결정을 잃습니다.');
check(html.includes('<h4 class="edit-section-title">실행 단위로 만들기</h4>') && html.includes('<h4 class="edit-section-title">상태 표시</h4>'),
    '도움말에 실행 단위로 만들기 설명이 없습니다.');
console.log('cu promote frontend contract tests passed');
