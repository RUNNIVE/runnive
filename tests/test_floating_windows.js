// SPDX-FileCopyrightText: 2026 ORNel
// SPDX-License-Identifier: GPL-3.0-only
// 설정·도움말은 **탭이 아니라 떠 있는 창**인가.
//
// 둘 다 예전엔 왼쪽 탭 목록에 끼어 있었다. 설정은 onclick으로 창을 열었지만 같은
// .nav-item이라 탭 전환 코드도 함께 걸렸고, data-tab이 없으니 지금 보던 탭을 전부 숨긴 뒤
// 'null-tab'을 못 찾고 멈췄다 - 설정을 닫으면 빈 화면이었다. 도움말은 진짜 탭이라
// 읽으러 가면 하던 탭을 떠나야 했다. 어느 쪽이든 사용자는 하던 탭으로 돌아가 스크롤
// 위치까지 다시 찾아가야 했다.
const fs = require('fs');

function check(value, message) {
    if (!value) throw new Error(message);
}

const html = fs.readFileSync('frontend/index.html', 'utf8');
const js = fs.readFileSync('frontend/main.js', 'utf8');

const sidebarStart = html.indexOf('<aside class="sidebar">');
const sidebarNavEnd = html.indexOf('</nav>', sidebarStart);
check(sidebarStart > 0 && sidebarNavEnd > sidebarStart, '왼쪽 탭 목록을 찾지 못했습니다.');
const sidebarNav = html.slice(sidebarStart, sidebarNavEnd);
check(!sidebarNav.includes('openSettings'), '설정이 아직 왼쪽 탭 목록 안에 있습니다.');
check(!sidebarNav.includes('data-tab="help"'), '도움말이 아직 왼쪽 탭 목록의 탭입니다.');

const topbar = html.slice(html.indexOf('<header class="topbar">'), html.indexOf('</header>'));
check(topbar.includes('api.openSettings()'), '상단바에 설정 버튼이 없습니다.');
check(topbar.includes('api.openHelp()'), '상단바에 도움말 버튼이 없습니다.');

// 도움말은 modal-overlay라야 Esc·바깥 클릭 닫기를 다른 창과 똑같이 물려받는다.
check(/<section id="help-tab" class="modal-overlay[^"]*"[^>]*style="display:none;"/.test(html),
    '도움말이 열려 있는 창(modal-overlay)이 아닙니다.');
check(!/<section id="help-tab"[^>]*class="[^"]*tab-pane/.test(html),
    '도움말이 아직 tab-pane입니다 - 다른 탭을 누르면 같이 꺼집니다.');
check(/help-close[^>]*onclick="api\.closeHelp\(\)"|onclick="api\.closeHelp\(\)"[^>]*help-close/.test(html),
    '도움말 창에 ✕ 닫기 버튼이 없습니다.');
check(/\n    openHelp\(/.test(js) && /\n    closeHelp\(/.test(js), 'openHelp/closeHelp가 없습니다.');
check(!js.includes("goTab('help')"), '명령 찾기(Ctrl+K)가 없어진 도움말 탭으로 가려 합니다.');
check(!js.includes('.nav-item[data-tab="help"]'), '없어진 도움말 탭 버튼을 찾는 코드가 남아 있습니다.');

// 탭 전환 코드는 탭이 아닌 버튼을 건드리지 않는다.
const navHandler = js.slice(js.indexOf("document.querySelectorAll('.nav-item').forEach"),
                            js.indexOf('// Sub-Tab Navigation Logic'));
check(/if \(!tabId\) return;/.test(navHandler),
    '탭 전환 코드가 data-tab 없는 버튼에도 반응합니다 - 보던 탭을 숨기고 정지합니다.');

console.log('floating-windows tests passed');
