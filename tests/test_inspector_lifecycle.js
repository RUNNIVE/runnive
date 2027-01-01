// SPDX-FileCopyrightText: 2026 ORNel
// SPDX-License-Identifier: GPL-3.0-only
// 🔎 대상 탐색기가 **닫히면 정말 멈추는가**.
//
// 실제로 새고 있었다: ESC로 닫으면 공용 처리기가 display만 none으로 바꾸고 끝나서
// 400ms 타이머가 살아남았고, 사용자가 도구를 껐다고 생각한 뒤에도 화면 전체 캡처와
// OCR이 계속 돌았다(닫은 뒤 1.5초에 4번 더 불렀다).
//
// CPU도 문제지만 **안 쓰는데 화면을 계속 찍는 것** 자체가 더 나쁘다 -
// 개인정보처리방침이 "이 기능을 쓸 때만 화면을 읽는다"고 말하고 있다.
const fs = require('fs');

function check(value, message) {
    if (!value) throw new Error(message);
}

const source = fs.readFileSync('frontend/main.js', 'utf8');

// 닫기 버튼만 믿으면 안 된다 - 창이 어떤 경로로 닫히든 멈춰야 한다.
check(source.includes('_watchInspectorClose'), '탐색기 닫힘 감시가 없습니다.');
const watcher = source.slice(source.indexOf('_watchInspectorClose() {'));
check(watcher.includes('MutationObserver'),
    '표시 상태 변화를 관찰하지 않습니다 - 닫기 버튼 외의 경로를 놓칩니다.');
check(/display === 'none'[\s\S]{0,80}stopInspector\(\)/.test(watcher),
    '창이 숨겨졌을 때 stopInspector를 부르지 않습니다.');

// 여는 쪽에서 감시자를 걸어야 실제로 동작한다.
const opener = source.slice(source.indexOf('openInspector() {'),
                            source.indexOf('closeInspector() {'));
check(opener.includes('_watchInspectorClose()'),
    'openInspector가 닫힘 감시를 걸지 않습니다.');

// 감시자를 열 때마다 새로 만들면 닫을 때 stopInspector가 여러 번 불린다.
check(watcher.includes('if (this._inspectorCloseWatcher) return;'),
    '감시자가 중복 생성될 수 있습니다.');

// 타이머를 만드는 곳은 반드시 먼저 이전 것을 끄고 시작해야 한다.
const starter = source.slice(source.indexOf('startInspector() {'),
                             source.indexOf('stopInspector() {'));
check(starter.includes('this.stopInspector()'),
    'startInspector가 이전 타이머를 끄지 않습니다 - 두 번 열면 두 개가 실행됩니다.');

// ESC로 닫는 공용 경로는 display만 바꾼다는 사실을 못 박아둔다. 이게 바뀌면
// 위 감시자가 필요 없어질 수도 있지만, 그때까지는 이 전제가 유지되어야 한다.
const closeGuardStart = source.indexOf('async function closeModalWithGuard(');
const closeGuard = source.slice(closeGuardStart, source.indexOf('\n}', closeGuardStart));
check(closeGuardStart >= 0 && closeGuard.includes("modal.style.display = 'none'"),
    'ESC 닫기 경로가 변경됐습니다 - 탐색기 정리 방식을 다시 확인하세요.');

console.log('inspector lifecycle tests passed');
