// SPDX-FileCopyrightText: 2026 ORNel
// SPDX-License-Identifier: GPL-3.0-only
const fs = require('fs');

const html = fs.readFileSync('frontend/index.html', 'utf8');
const js = fs.readFileSync('frontend/main.js', 'utf8');
const toast = fs.readFileSync('frontend/approval_toast.html', 'utf8');

function check(value, message) {
    if (!value) throw new Error(message);
}

// 화면이 바깥에서 코드를 받아오면 안 된다. 세 가지가 한꺼번에 따라온다:
// 켤 때마다 사용자 IP가 CDN에 남고(개인정보처리방침이 거짓말이 된다), 인터넷이 없으면
// 그 기능이 조용히 죽고, 버전을 고정하지 않으면 앱을 새로 내지 않아도 실행 코드가 바뀐다.
// 실제로 index.html이 unpkg/jsdelivr에서 Blockly와 Sortable을 받아오고 있었다.
const externalScripts = [...html.matchAll(/<script[^>]+src=["']([^"']+)["']/g)]
    .map(m => m[1])
    .filter(src => /^(https?:)?\/\//.test(src));
check(externalScripts.length === 0,
    `화면이 바깥에서 스크립트를 받아옵니다: ${externalScripts.join(', ')}`);
check(fs.existsSync('frontend/vendor/Sortable.min.js')
    && fs.existsSync('frontend/vendor/blockly/blockly_compressed.js')
    && fs.existsSync('frontend/vendor/blockly/blocks_compressed.js')
    && fs.existsSync('frontend/vendor/blockly/msg/ko.js'),
    '함께 포장해야 할 화면 라이브러리가 frontend/vendor에 없습니다.');

check(html.includes('data-pane="agents"'), 'AI 연결 설정 화면이 없습니다.');
check(html.includes('agent-record-approval-modal'), 'AI 녹화 승인 모달이 없습니다.');
// 화면 파일이 낡은 채로 도는 것을 막는 진짜 장치는 서버가 붙이는 no-cache다.
// 예전에는 여기서 `?v=104`라는 **정확한 숫자**를 확인했다. 그건 "숫자가 104인가"를
// 볼 뿐 "main.js가 바뀔 때 숫자를 올렸는가"를 못 본다. 실제로 main.js가 바뀐 커밋
// 72개 중 그 숫자가 오른 것은 1개뿐이었고, 그 사이 사용자는 새 엔진에 옛 화면이
// 붙은 상태로 돌 수 있었다. 사람이 매번 기억해야 하는 방식은 결국 잊는다.
const serverPy = fs.readFileSync('backend/server.py', 'utf8');
check(/Cache-Control["']\]?\s*[:=]\s*["']no-cache/.test(serverPy),
    '서버가 화면 파일에 no-cache를 붙이지 않습니다 - 앱을 새로 내도 옛 화면이 돌 수 있습니다.');
check(/class _NoCacheStaticFiles\(StaticFiles\)/.test(serverPy)
    && /_NoCacheStaticFiles\(directory=FRONTEND_DIR\)/.test(serverPy),
    '/static이 no-cache를 붙이지 않는 기본 StaticFiles로 돌아갔습니다.');
check(/serve_frontend[\s\S]{0,300}no-cache/.test(serverPy),
    'index.html 자체에 no-cache가 없습니다 - 그러면 새 main.js를 가리키는 태그를 못 봅니다.');
check(html.includes('api.downloadDiagnostics(this, true)'), '홈 실패 카드의 진단 ZIP 버튼이 없습니다.');
check(html.includes('붙여넣을 때 클립보드 내용을 덮어씁니다.'),
    'paste의 클립보드 덮어쓰기 경고가 도움말에 없습니다.');
check(html.includes('confirmation_required') && html.includes('실행할 때마다 다시 확인합니다.'),
    '민감 매크로의 매 실행 승인 안내가 도움말에 없습니다.');
check(js.includes("settings/agent-authoring/pending"), '녹화 승인 대기 조회가 없습니다.');
check(html.includes('answerAgentRecording(true)') && /^    (async )?answerAgentRecording\(/m.test(js),
    '녹화 승인 동작이 없습니다.');

// 연결된 AI가 **처음 돌리는** 매크로도 사람이 한 번 봐야 한다. 화면이 없으면 서버가
// 막기만 하고 사용자는 허락할 방법이 없어, 그 매크로는 영영 실행되지 않는다.
check(html.includes('agent-run-approval-modal'), 'AI 실행 승인 모달이 없습니다.');
check(js.includes('settings/agent-run-approvals/pending'), '실행 승인 대기 조회가 없습니다.');
check(html.includes('answerAgentRunApproval(true)') && /^    (async )?answerAgentRunApproval\(/m.test(js),
    '실행 승인 동작이 없습니다.');
check(js.includes('pollAgentRunApproval'), '실행 승인 요청을 주기적으로 확인하지 않습니다.');
// 승인 창에 이름만 뜨면 형식적인 절차가 된다 - 무엇을 하는 매크로인지 같이 보여야 한다.
check(html.includes('agent-run-approval-summary') && html.includes('agent-run-approval-launch'),
    '실행 승인 창이 매크로 내용을 표시하지 않습니다.');
check(html.includes('agent-run-approval-browser') && js.includes('browser_targets'),
    '관리형 브라우저 클릭 승인 창에 실제 대상이 표시되지 않습니다.');
check(html.includes('agent-hybrid-decision-modal')
    && js.includes("settings/agent-hybrid/pending")
    && /^    (async )?answerHybridDecision\(/m.test(js),
    '사용자에게 넘긴 브라우저 판단을 앱에서 답할 수 없습니다.');
check(toast.includes('settings/agent-hybrid/pending')
    && toast.includes("current.kind === 'hybrid'"),
    '백그라운드에서 사용자 판단 요청을 알려주는 경로가 없습니다.');
const mainVersion = Number(html.match(/src="\/static\/main\.js\?v=(\d+)"/)?.[1] ?? 0);
check(mainVersion >= 192, '변경된 main.js 캐시 버전이 동기화되지 않았습니다.');
check(js.includes('updateAgentPermissions'), '에이전트별 권한 저장이 없습니다.');
check(js.includes('repairAgentConnections'), '연결 자동 복구 동작이 없습니다.');
check(js.includes('client.stale_bridge') && js.includes('AI 앱을 다시 시작하세요'),
    '옛 MCP 브리지 상태와 재시작 안내가 연결 화면에 없습니다.');
check(html.includes('이전 버전의 RUNNIVE 연결') && html.includes('AI 앱을 완전히 종료한 뒤 다시 시작하세요.'),
    '옛 MCP 브리지 해결 방법이 도움말에 없습니다.');

// 한 번 허락한 매크로 실행을 사용자가 나중에 되돌아보고 거둘 수 있어야 한다.
// 승인만 하고 철회할 화면이 없으면, 잘못 허락한 것을 되돌릴 방법이 없다.
check(html.includes('agent-run-approval-list'), '승인한 매크로 목록 화면이 없습니다.');
check(js.includes('async loadRunApprovals') && js.includes("get('settings/agent-run-approvals')"),
    '승인한 매크로 목록을 불러오지 않습니다.');
check(js.includes('async revokeRunApproval') && js.includes("'settings/agent-run-approvals/revoke'"),
    '실행 승인 철회 동작이 없습니다.');

// AI가 이상하게 굴 때 사용자가 누를 수 있는 단 하나의 비상 정지 버튼.
check(html.includes('disconnectAllAgents()'), '모든 AI 연결 해제 버튼이 없습니다.');
check(js.includes('async disconnectAllAgents') && js.includes("'settings/agent-connections/disconnect-all'"),
    '모든 AI 연결 해제 동작이 없습니다.');

// AI에게 마우스를 맡긴 대가로 "무엇을 했는지"를 나중에 볼 수 있어야 한다.
// 지표는 진작부터 쌓이는데 화면이 없으면 아무도 못 본다.
check(html.includes('data-pane="agent-activity"'), 'AI 활동 화면이 없습니다.');
check(js.includes('async loadAgentActivity') && js.includes("get('settings/agent-activity')"),
    'AI 활동 기록을 불러오지 않습니다.');
check(html.includes('agent-activity-runs') && html.includes('agent-activity-workflows'),
    'AI 활동 화면에 실행 이력과 절감 집계가 모두 있어야 합니다.');
// 기록이 하나도 없을 때 빈 화면만 뜨면 고장으로 보인다.
check(html.includes('agent-activity-empty'), 'AI 활동이 없을 때의 안내가 없습니다.');

console.log('agent connection frontend contract tests passed');
