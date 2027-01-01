// SPDX-FileCopyrightText: 2026 ORNel
// SPDX-License-Identifier: GPL-3.0-only
// 홈 화면의 **구조와 색의 뜻**이 다시 흩어지지 않는가.
//
// 예전 홈은 판(card) 7개가 같은 무게로 쌓여 있었다: 액션 추가 · 녹화 · 실행 버튼 · 상태 줄 ·
// 실패 요약 · 실행 로그 · 리허설 로그. "지금 돌릴 수 있나, 무슨 일이 일어나나"를 여러 판에서
// 모아 읽어야 했고, 빨강이 녹화·정지·오류·연결 끊김에 한꺼번에 쓰였다. 이제 판은 둘 -
// 액션 추가와 실행 콘솔 - 이고, 상태 색은 한 가지 뜻만 가진다.
const fs = require('fs');

function check(value, message) {
    if (!value) throw new Error(message);
}

const html = fs.readFileSync('frontend/index.html', 'utf8');
const js = fs.readFileSync('frontend/main.js', 'utf8');
const css = fs.readFileSync('frontend/style.css', 'utf8');

const homeStart = html.indexOf('<section id="home-tab"');
const homeEnd = html.indexOf('<section id="simple-tab"');
check(homeStart > 0 && homeEnd > homeStart, '홈 탭을 찾지 못했습니다.');
const home = html.slice(homeStart, homeEnd);

// 판은 처음 안내(액션이 생기면 사라짐) + 액션 추가 + 실행 콘솔까지만
const panels = (home.match(/class="panel glass-panel/g) || []).length;
check(panels <= 3, `홈에 판이 ${panels}개입니다 - 판은 독립된 기능 영역(액션 추가·실행)에만 둡니다.`);

// 실행에 관한 것은 전부 실행 콘솔 한 판 안에
const cStart = home.indexOf('id="exec-console"');
check(cStart > 0, '실행 콘솔이 없습니다.');
const console_ = home.slice(cStart);
for (const [what, needle] of [
    ['시작', 'onclick="api.startEngine()"'],
    ['정지', 'onclick="api.stopEngine()"'],
    ['일시중지', 'id="btn-pause"'],
    ['리허설', 'onclick="api.startEngine(true)"'],
    ['단계별 실행', 'onclick="api.startEngine(false, true)"'],
    ['상태 표시', 'id="run-status"'],
    ['서버 연결 표시', 'id="conn-status"'],
    ['상태 문구', 'id="status-msg"'],
    ['실패 요약', 'id="failure-summary"'],
    ['실행 로그', 'id="exec-log-list"'],
    ['리허설 로그', 'id="dryrun-log-panel"'],
    ['단축키 안내', 'class="hotkey-hint"'],
]) {
    check(console_.includes(needle), `${what}이(가) 실행 콘솔 밖에 있거나 없습니다.`);
}

// 버튼의 무게: 주 동작만 파랑, 정지는 빨강이 아니다, 보조 실행은 약하게
const stopBtn = console_.match(/<button[^>]*onclick="api\.stopEngine\(\)"[^>]*>/)[0];
check(!stopBtn.includes('btn-danger'), '정지 버튼이 빨강(위험)입니다 - 빨강은 오류·되돌리기 어려운 동작의 몫입니다.');
const controls = console_.slice(console_.indexOf('class="exec-controls"'), console_.indexOf('class="exec-status-line"'));
check((controls.match(/btn-primary/g) || []).length === 1, '실행 조작줄에 파란 주 버튼이 하나가 아닙니다.');
check(/btn-ghost[^>]*onclick="api\.startEngine\(true\)"|onclick="api\.startEngine\(true\)"[^>]*btn-ghost/.test(controls)
    || /class="btn btn-ghost" onclick="api\.startEngine\(true\)"/.test(controls),
    '리허설이 주 동작만큼 강하게 보입니다.');

// 위계 3단: 주(시작, xl) > 상황(일시정지·정지, 기본 크기) > 보조(리허설·단계별, ghost)
const pauseBtn = controls.match(/<button[^>]*id="btn-pause"[^>]*>/)[0];
check(!pauseBtn.includes('btn-xl') && !stopBtn.includes('btn-xl'),
    '일시정지·정지가 ▶ 매크로 시작과 같은 크기입니다 - 주 동작이 묻힙니다.');

// 같은 뜻은 한 번만: 실행 상태는 머리의 표시 하나. 메시지 줄이 "대기중"을 되풀이하지 않는다.
check(/<span id="status-msg"><\/span>/.test(console_), '메시지 줄이 실행 상태("대기중")를 반복합니다.');
check(!/statusMsg\.innerText = "대기중"/.test(js), '다시 연결될 때 메시지 줄에 "대기중"을 다시 사용합니다.');
// 실행 상태 → (바로 옆) 등록된 액션 수 → (오른쪽 끝, 보조) 엔진 연결. 셋은 뜻이 다르다.
const head = console_.slice(0, console_.indexOf('class="exec-controls"'));
const at = s => head.indexOf(s);
check(at('id="run-status"') < at('id="action-count"')
    && at('id="action-count"') < at('class="exec-meta-group"')
    && head.slice(at('class="exec-meta-group"')).includes('id="conn-status"')
    && !head.slice(at('class="exec-meta-group"')).includes('id="action-count"'),
    '실행 상태·액션 수·엔진 연결의 위치가 뒤섞였습니다(상태 옆에 액션 수, 오른쪽 끝에 엔진).');
check(/\.exec-status-line:has\(#status-msg:empty\)\s*\{\s*display:\s*none/.test(css),
    '전할 메시지가 없어도 메시지 줄이 위치를 차지합니다.');

// 녹화는 액션 추가 판 머리에, 녹화 색으로
const record = html.match(/<button[^>]*id="btn-record"[^>]*>/)[0];
check(record.includes('btn-record') && !record.includes('text-red'), '녹화 버튼이 녹화 색(장미색)을 사용하지 않습니다.');
check(home.indexOf('id="btn-record"') < cStart, '녹화 버튼이 액션 추가 쪽에 있지 않습니다.');

// 사이드바: 저장은 파랑이 아니다(▶ 매크로 시작과 경쟁하지 않게), 이동과 파일이 나뉜다
const sidebar = html.slice(html.indexOf('<aside class="sidebar">'), html.indexOf('</aside>'));
const save = sidebar.match(/<button[^>]*onclick="api\.saveMacro\(\)"[^>]*>/)[0];
check(!save.includes('btn-primary'), '사이드바 저장 버튼이 파란 주 버튼입니다.');
check((sidebar.match(/class="nav-section-label"/g) || []).length >= 3, '사이드바에 작업·도구·파일 구분이 없습니다.');

// 상태 색은 한 가지 뜻씩, 표시는 글자와 함께
for (const token of ['--st-idle', '--st-running', '--st-paused', '--st-recording', '--st-error', '--st-success']) {
    check(css.includes(token + ':'), `상태 색 ${token}이 정의돼 있지 않습니다.`);
}
for (const state of ['running', 'paused', 'recording', 'error']) {
    check(css.includes(`.status-pill[data-state="${state}"]`), `상태 "${state}"의 표시 모양이 없습니다.`);
}
check(/\n    renderRunStatus\(\)/.test(js), 'renderRunStatus가 없습니다.');
check(/this\._wsConnected = false;\s*\n\s*this\.renderRunStatus\(\);/.test(js),
    '서버 연결이 끊겨도 연결 표시가 변경되지 않습니다.');

console.log('home-console-layout tests passed');
