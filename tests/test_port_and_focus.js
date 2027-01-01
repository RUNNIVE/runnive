// SPDX-FileCopyrightText: 2026 ORNel
// SPDX-License-Identifier: GPL-3.0-only
// 화면이 **자기를 내려준 서버**를 부르는가, 그리고 모달이 열리면 커서가 들어가는가.
//
// 예전에는 프론트엔드가 127.0.0.1:8000을 12곳에 박아두고 있었다. 그래서 8000을 다른
// 프로그램(파이썬 개발 서버, Jupyter 등 흔하다)이 쓰고 있으면 Ornel은 아예 시작을
// 거부하고 "그 프로그램을 끄거나 PC를 다시 시작하라"고 안내했다. 사용자 잘못이 아닌
// 이유로 앱이 안 켜지는 것이고, 스토어로 배포하면 무엇이 8000을 쓰는지 알 수도 없다.
const fs = require('fs');

function check(value, message) {
    if (!value) throw new Error(message);
}

const mainJs = fs.readFileSync('frontend/main.js', 'utf8');
const overlayJs = fs.readFileSync('frontend/overlay.js', 'utf8');
const serverPy = fs.readFileSync('backend/server.py', 'utf8');
const mainApp = fs.readFileSync('main_app.py', 'utf8');
const overlayWin = fs.readFileSync('backend/execution_overlay_window.py', 'utf8');

// ── 포트를 박아두지 않는다 ────────────────────────────────────────────────────
// 주석에 적힌 8000은 설명이므로 코드 줄만 본다.
function codeLines(source) {
    return source.split('\n').filter(line => {
        const t = line.trim();
        return t && !t.startsWith('//') && !t.startsWith('#') && !t.startsWith('*');
    }).join('\n');
}

for (const [name, source] of [['main.js', mainJs], ['overlay.js', overlayJs]]) {
    const hits = codeLines(source).match(/127\.0\.0\.1:8000|localhost:8000/g) || [];
    check(hits.length === 0,
        `${name}가 아직 포트를 박아두고 있습니다 (${hits.length}곳). ` +
        `location.origin / location.host를 사용하세요.`);
}

check(mainJs.includes('location.origin'), 'main.js가 location.origin을 사용하지 않습니다.');
check(mainJs.includes('location.host'), 'main.js의 WebSocket이 location.host를 사용하지 않습니다.');
check(overlayJs.includes('location.origin'), 'overlay.js가 location.origin을 사용하지 않습니다.');

// ── 서버도 실제 포트를 따라가야 한다 ─────────────────────────────────────────
// 화면만 고치고 여기를 두면, 화면은 뜨는데 모든 POST가 forbidden_origin으로 막힌다.
check(serverPy.includes('ORNEL_PORT'),
    'server.py의 CORS 허용 목록이 실제 포트(ORNEL_PORT)를 따라가지 않습니다.');
check(!/LOCAL_ORIGINS = \[\s*"http:\/\/127\.0\.0\.1:8000"/.test(serverPy),
    'LOCAL_ORIGINS에 8000이 박혀 있습니다.');
check(fs.readFileSync('backend/app_notifier.py','utf8').includes('ORNEL_PORT'),
    '승인 알림 창 주소가 실제 포트를 따라가지 않습니다.');
check(overlayWin.includes('ORNEL_PORT'),
    '오버레이 창 주소가 실제 포트를 따라가지 않습니다.');

// ── 8000이 막혀도 시작할 수 있어야 한다 ──────────────────────────────────────
check(mainApp.includes('_claim_free_port') && mainApp.includes('_use_port'),
    'main_app.py에 빈 포트로 물러나는 길이 없습니다.');
check(mainApp.includes('DEFAULT_PORT'),
    '선호 포트(DEFAULT_PORT)와 실제 포트(APP_PORT)가 구분되어 있지 않습니다.');
check(/DEFAULT_PORT\s*=\s*8000/.test(mainApp),
    '선호 포트가 8000이 아닙니다.');
check(mainApp.includes('_show_running_instance'),
    '이미 열려 있는 Ornel의 창을 대신 띄워주는 길이 사라졌습니다.');

// ── 나중에 켜진 쪽이 어디를 두드릴지 알아야 한다 ────────────────────────────
// 8000이 막혀 8010으로 물러난 PC에서는, 실제 포트를 남겨두지 않으면 두 번째 실행도
// AI 다리도 떠 있는 앱을 찾지 못한다.
check(/_write_runtime_port\(APP_PORT\)/.test(mainApp),
    '실제로 연 포트를 남기지 않습니다.');
check(/_show_running_instance\(port=_read_runtime_port\(\)/.test(mainApp),
    '두 번째 실행이 선호 포트만 두드리고 있습니다.');
check(fs.readFileSync('agent_cli.py', 'utf8').includes('runtime'),
    'AI 다리가 실제 포트를 찾아보지 않습니다 - 8010에 표시된 앱에 붙지 못합니다.');

// ── 단일 실행은 자물쇠로 판단한다 ───────────────────────────────────────────
// 포트를 두드려 "Ornel인가?"를 묻던 시절, 먼저 켜진 쪽이 자리는 잡았지만 아직
// 대답 못 하는 찰나를 "남의 프로그램"으로 오인했다. 실측: exe 두 개를 동시에 띄우니
// 8000과 8010에 하나씩, 엔진이 둘인 Ornel 두 개가 떴다.
check(/def _claim_single_instance\(/.test(mainApp),
    '단일 실행 자물쇠(_claim_single_instance)가 없습니다.');
check(/CreateMutexW/.test(mainApp),
    '자물쇠가 OS 뮤텍스가 아닙니다 - 파일 자물쇠는 강제 종료 뒤 남아서 앱을 못 켜게 합니다.');
check(/if not _claim_single_instance\(\)( and not _wait_for_running_instance\(\))?:/.test(mainApp),
    '시작 분기가 자물쇠를 보지 않습니다.');
check(!/_who_owns_port/.test(mainApp),
    '포트로 단일 실행을 추정하던 옛 길이 남아 있습니다.');

// ── 확인과 자리 잡기 사이에 틈이 없어야 한다 ────────────────────────────────
// 포트가 비었는지 "확인만" 하고 소켓을 놓으면, uvicorn이 실제로 잡기까지의 틈에
// 다른 프로그램이 들어온다. 그래서 쥔 소켓을 그대로 서버에 넘긴다.
// (main_app.py는 CRLF다. 줄바꿈을 정규화한 뒤 본다.)
const mainAppLf = mainApp.replace(/\r\n/g, '\n');
const claimBody = /def _claim_port\([\s\S]*?\ndef _claim_free_port/.exec(mainAppLf);
check(claimBody !== null, '포트를 쥔 채로 확인하는 _claim_port가 없습니다.');
check(claimBody !== null && /except OSError:\s*\n\s*sock\.close\(\)\s*\n\s*return None\s*\n\s*return sock/.test(claimBody[0]),
    '_claim_port가 성공한 소켓까지 닫고 있습니다 - 그 틈으로 두 번째 인스턴스가 들어옵니다.');
check(/run\(sockets=\[sock\]\)/.test(mainApp),
    '쥐고 있던 소켓을 uvicorn에 넘기지 않습니다 - 다시 bind하면 틈이 되살아납니다.');
check(/target=start_server, args=\(_server_socket,\)/.test(mainApp),
    '서버 스레드에 쥔 소켓을 넘기지 않습니다.');

// ── 모달이 열리면 커서가 들어가야 한다 ───────────────────────────────────────
// 모달 21개 중 포커스를 옮기는 것이 2개뿐이라, 이름 하나 넣으려고 매번 마우스를 썼다.
// 여는 곳이 42군데라 호출부마다 고치지 않고 열리는 순간을 한 곳에서 감시한다.
check(mainJs.includes('autoFocusModals'), '모달 자동 포커스가 없습니다.');
check(mainJs.includes('MutationObserver'),
    '모달 열림을 감시하지 않습니다(호출부 42곳을 각각 수정하는 방식은 빠뜨리기 쉽습니다).');
check(/닫기|×/.test(mainJs.slice(mainJs.indexOf('autoFocusModals'))),
    '닫기 버튼에 포커스가 가면 Enter로 창이 닫힙니다 - 제외 처리가 없습니다.');

console.log('port and modal-focus contract tests passed');
