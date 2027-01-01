// SPDX-FileCopyrightText: 2026 ORNel
// SPDX-License-Identifier: GPL-3.0-only
// 도움말이 **거짓말을 하지 않는가**.
//
// 도움말은 사용자가 가진 유일한 설명서다(별도 문서 사이트가 없다). 거기 적힌 단축키가
// 실제로 안 먹으면, 사용자는 자기가 잘못 눌렀다고 생각하거나 그 기능이 고장 났다고
// 결론 낸다 - 있다고 적힌 채 없는 것이 아예 없는 것보다 나쁘다.
//
// 실제로 그렇게 됐다: 도움말은 "잘못 지웠다면 Ctrl+Z로 한 번에 되돌릴 수 있습니다"라고
// 말하고 있었는데, 그 키를 받는 곳이 코드 어디에도 없었다. 방금 조건을 잘못 지운
// 사람이 제일 먼저 누르는 키가 그것이다.
const fs = require('fs');

function check(value, message) {
    if (!value) throw new Error(message);
}

const html = fs.readFileSync('frontend/index.html', 'utf8');
const js = fs.readFileSync('frontend/main.js', 'utf8');
const py = ['main_app.py', 'macro_core.py', 'backend/server.py']
    .map(f => fs.readFileSync(f, 'utf8')).join('\n');

// 도움말 본문 전체를 긁으면 안 된다. "조합키(Ctrl+C 등)는 배경 모드에서 잘 안 먹습니다"
// 처럼 **남의 프로그램에 보낼 키**를 예로 든 문장이 섞이기 때문이다. Ornel 자신의
// 단축키를 선언하는 곳은 두 군데 - 단축키 표와 그 위 요약 줄이다.
// 제목의 class는 꾸밈이라 바뀔 수 있다(실제로 mt-3이 붙었다). 글자로 찾는다.
const tableStart = html.search(/<h4[^>]*>\s*단축키\s*<\/h4>/);
check(tableStart > 0, '도움말의 단축키 표를 찾지 못했습니다.');
const hintStart = html.indexOf('class="hotkey-hint"');
const declared = html.slice(tableStart, html.indexOf('</table>', tableStart))
    + html.slice(hintStart, hintStart + 600);

// Ctrl+Shift+Z 같은 조합도 통째로 잡는다. 수식어 하나만 떼어 읽으면 'Ctrl+Shift'라는
// 있지도 않은 단축키를 찾다가 헛발을 짚는다.
const promised = new Set();
const re = /\b((?:Ctrl|Alt|Shift)\+(?:(?:Ctrl|Alt|Shift)\+)*[A-Za-z0-9]+|F\d{1,2}|ESC|Pause)\b/g;
let m;
while ((m = re.exec(declared)) !== null) promised.add(m[1]);
check(promised.size >= 5, '단축키 표에서 키를 거의 찾지 못했습니다: ' + [...promised]);

// 키마다 "이게 있으면 구현된 것"이라는 흔적. 정규식을 문자열로 조립하면 이스케이프가
// 꼬이므로 그냥 하나씩 적는다 - 몇 개 안 되고, 읽기도 이 편이 낫다.
const evidence = {
    'Ctrl+K': () => /(?:ctrlKey|metaKey)[\s\S]{0,120}=== 'k'/.test(js),
    'Ctrl+Z': () => /(?:ctrlKey|metaKey)[\s\S]{0,800}this\.undo\(\)/.test(js),
    'Ctrl+Y': () => /(?:ctrlKey|metaKey)[\s\S]{0,800}this\.redo\(\)/.test(js),
    'Ctrl+Shift+Z': () => /(?:ctrlKey|metaKey)[\s\S]{0,800}this\.redo\(\)/.test(js),
    'ESC': () => /'Escape'/.test(js),
};
const missing = [];
for (const key of [...promised].sort()) {
    const known = evidence[key];
    const ok = known ? known()
        : new RegExp("['\"]" + key.toLowerCase() + "['\"]", 'i').test(py)
          || new RegExp("['\"]" + key + "['\"]").test(js);
    if (!ok) missing.push(key);
}
check(missing.length === 0,
    '도움말이 약속한 단축키가 코드에 없습니다: ' + missing.join(', ')
    + ' — 사용자는 눌러보고 안 되면 기능이 고장 났다고 생각합니다.');

// 되돌리기는 특히 중요하다. 실수한 직후에 누르는 키라, 안 먹으면 되돌릴 방법이
// 아예 없다고 결론 낸다(버튼이 있어도 그 순간엔 눈에 안 들어온다).
check(evidence['Ctrl+Z'](), 'Ctrl+Z로 되돌리는 길이 없습니다.');
check(evidence['Ctrl+Y'](), 'Ctrl+Y(또는 Ctrl+Shift+Z)로 다시 실행하는 길이 없습니다.');

// 글자를 치는 중의 Ctrl+Z는 **방금 친 글자**를 되돌리라는 뜻이다. 그때 매크로를
// 되돌려버리면, 이름 하나 잘못 쳤다가 액션이 통째로 사라진다.
check(/INPUT[\s\S]{0,200}TEXTAREA[\s\S]{0,200}isContentEditable/.test(js),
    '텍스트 입력 중인지 보지 않고 실행 취소를 가로챕니다.');

// ── 도움말이 약속한 `${변수이름}`이 실제로 값으로 바뀌는가 ──────────────
//
// 이 시험이 있는 이유: 붙여넣기 창과 도움말은 처음부터 "`${변수이름}`으로 변수 값을
// 끼워 넣을 수 있습니다"라고 안내하고 있었는데, **엔진에 바꿔주는 코드가 없었다.**
// 적은 그대로 남의 창에 들어갔고, 그래서 화면에서 OCR로 읽어 담아둔 값을 꺼내 쓸
// 방법이 아예 없었다. 단축키와 똑같은 종류의 거짓말이라 같은 자리에서 감시한다.
const engine = fs.readFileSync('macro_core.py', 'utf8');

check(/\$\{변수이름\}|\$\{변수명\}/.test(html),
    '도움말에서 ${변수이름} 안내를 찾지 못했습니다 (이 시험의 전제가 깨졌습니다).');
check(/def _expand_placeholders/.test(engine),
    '도움말은 ${변수이름}을 약속하는데 엔진에 펼치는 함수가 없습니다.');

// 약속한 자리마다 실제로 부르고 있는가. 함수만 있고 아무도 안 부르면 결과는 같다.
const expandedIn = {
    '텍스트 붙여넣기': /def _paste_text[\s\S]{0,1500}_expand_placeholders/,
    '프로그램 실행': /def _launch_program[\s\S]{0,1200}_expand_placeholders/,
    '창 닫기': /def _close_window_action[\s\S]{0,2000}_expand_placeholders/,
    '변수에 값 저장': /def _capture_value[\s\S]{0,4500}_expand_placeholders/,
    '찾을 텍스트': /def _get_condition_texts[\s\S]{0,600}_expand_placeholders/,
    '변수 조작(텍스트)': /var_op == "settext"[\s\S]{0,600}_expand_placeholders/,
};
const notWired = Object.entries(expandedIn)
    .filter(([, re]) => !re.test(engine)).map(([where]) => where);
check(notWired.length === 0,
    '도움말이 약속한 위치에서 ${변수}가 펼쳐지지 않습니다: ' + notWired.join(', '));

// 자격증명이 변수를 거쳐 새지 않아야 한다. 화면에 `${비밀:...}`을 띄워 OCR로 읽게
// 하는 것만으로 이 PC의 자격증명을 꺼내갈 수 있으면 안 된다 - 펼친 결과를 다시
// 훑지 않는다는 뜻의 주석과 시험이 함께 있어야 나중에 누가 "한 번 더 훑자"고
// 고치는 것을 막는다.
check(/한 번만 훑는다/.test(engine),
    '${...} 펼치기가 한 번만 훑는다는 근거가 사라졌습니다 (자격증명 유출 경로).');


// ── 📨 프로그램 신호: 보낼 수 있는 상태를 도움말과 엔진이 같이 알고 있는가 ────────────
//
// 예전 엔진은 모르는 status를 전부 "ok"(완료)로 바꿔 받았다. 사용자의 프로그램이
// 실패를 알리려고 "failed"를 보내면 매크로는 **성공했다고 읽고** 다음으로 넘어갔다.
// 지금은 ok/error만 받는데, 그러면 이번엔 반대 사고가 난다 - 도움말이 그 사실을
// 말해주지 않으면, 신호를 보내는 쪽은 아무 응답 없이 매크로가 멈춰 있는 것만 본다.
// 그래서 **엔진이 받는 목록**과 **도움말이 적어둔 목록**을 한 곳에 묶어둔다.
{
    const engineSrc = fs.readFileSync('macro_core.py', 'utf8');
    const m = engineSrc.match(/if status not in \(([^)]*)\)/);
    check(m, 'macro_core.receive_signal이 status를 검사하지 않습니다 — '
        + '모르는 값이 알림 없이 완료로 처리되면 실패가 성공으로 읽힙니다.');
    const accepted = [...m[1].matchAll(/"([a-z_]+)"/g)].map(x => x[1]);
    check(accepted.length >= 2, '신호 상태 목록을 읽지 못했습니다: ' + m[1]);

    // 같은 문구가 앞쪽 요약 목록에도 나온다. 절의 시작은 h4 제목이므로 그것으로 찾는다.
    const start = html.search(/<h4[^>]*>\s*(?:⏳|<span class=\"ui-icon ui-icon-wait\" aria-hidden=\"true\"><\/span>) 다른 프로그램을 실행하고 끝날 때까지 대기\s*<\/h4>/);
    check(start > 0, '도움말의 프로그램 신호 절을 찾지 못했습니다.');
    const section = html.slice(start, html.indexOf('<h4', start + 10));
    const undocumented = accepted.filter(
        v => !section.includes('<code>' + v + '</code>'));
    check(undocumented.length === 0,
        '엔진은 받는데 도움말에 안 적힌 신호 상태가 있습니다: ' + undocumented.join(', '));
    check(/받지 않습니다/.test(section),
        '도움말이 "그 외 값은 거절된다"고 말하지 않습니다 — '
        + '신호를 전송하는 쪽은 왜 매크로가 안 움직이는지 알 길이 없습니다.');
}

// ── 🤖 AI 판단: 제한 시간이 생겼으면 도움말도 그렇게 말해야 한다 ──────────────────
//
// 원래 AI 판단은 답이 올 때까지 **영원히** 기다렸고, 그래서 도움말은 "AI 판단의
// 아니요는 시간 초과가 아니라 에이전트가 내린 판단"이라고 단언했다. 지금은 제한
// 시간이 지나면 아니요와 같은 갈래로 간다 - 그 문장을 그대로 두면 사용자는 AI가
// 실제로 "아니요"라고 답한 줄 알고 엉뚱한 곳을 뒤진다.
{
    const engineSrc = fs.readFileSync('macro_core.py', 'utf8');
    const hasTimeout =
        /def _wait_for_agent_decision\(self, cond, timeout=/.test(engineSrc)
        && /timed_out[\s\S]{0,400}return False/.test(engineSrc);
    if (hasTimeout) {
        check(!/AI 판단 조건의 <b>아니요<\/b>는 시간 초과가 아니라/.test(html),
            'AI 판단에 제한 시간이 생겼는데 도움말은 아직 "시간 초과가 아니다"라고 '
            + '말합니다 — 시간이 다 돼서 넘어간 것을 AI의 답으로 오해하게 됩니다.');
        const bullet = html.indexOf('<span class="ui-icon ui-icon-ai" aria-hidden="true"></span> AI 판단</b>');
        check(bullet > 0, '도움말의 AI 판단 조건 설명을 찾지 못했습니다.');
        check(/제한 시간/.test(html.slice(bullet, bullet + 900)),
            'AI 판단 조건 설명에 제한 시간 이야기가 없습니다.');
    }
}

// 변수 자리표시자가 통하는 곳 목록이 실제 엔진과 맞는가.
//
// 도움말의 "통하는 곳"은 **닫힌 목록**이라, 거기 없는 액션에서는 안 통하는 것으로 읽힌다.
// 실제로 액션 8종이 늘어나는 동안 이 목록은 그대로였고, 그동안 파일 경로에 변수를 쓸 수
// 있는데도 사용자는 안 되는 줄 알고 안 썼다. 없는 기능을 있다고 적는 것만큼이나
// **있는 기능을 빠뜨리는 것**도 거짓말이다.
{
    const engineSrc = fs.readFileSync('macro_core.py', 'utf8');
    const NL = String.fromCharCode(10);
    const 함수조각 = engineSrc.split(NL + '    def ');

    // 엔진에서 사실을 읽는다: 그 액션을 실행하는 함수가 자리표시자를 펼치는가.
    function 펼치는가(함수들) {
        return 함수들.some(이름 => 함수조각.some(
            조각 => 조각.startsWith(이름 + '(self')
                && 조각.includes('_expand_placeholders(')));
    }

    const 액션들 = [
        ['텍스트 가공', ['_text_edit', '_apply_text_op']],
        ['파일 작업', ['_file_operation', '_apply_file_op', '_list_folder']],
        ['명령 실행', ['_run_command']],
        ['웹페이지 조작', ['_browser_control', '_cdp_connection']],
        ['창 크기·위치 조절', ['_resolve_window_target']],
        ['프로그램 상태', ['_process_control']],
        ['화면 저장', ['_save_screenshot']],
        ['알림', ['_notify_action']],
    ];

    const paneStart = html.indexOf('id="help-variable-pane"');
    check(paneStart > 0, '도움말의 변수 설명을 찾지 못했습니다.');
    const paneEnd = html.indexOf('id="help-global-pane"', paneStart);
    const pane = html.slice(paneStart, paneEnd < 0 ? paneStart + 8000 : paneEnd);
    check(pane.includes('작동하는 곳'), '변수 도움말에 "작동하는 곳" 목록이 없습니다.');

    for (const [이름, 함수들] of 액션들) {
        if (!펼치는가(함수들)) continue;   // 아직 안 되는 것은 적지 않아도 된다
        check(pane.includes(이름),
            이름 + '에서는 변수 위치표시자가 실제로 작동하는데 도움말의 "작동하는 곳"에 '
            + '없습니다 — 사용자는 안 되는 줄 알고 안 사용합니다.');
    }
}

// 스크립트 모드가 창 기준 좌표를 쓸 수 있는가 - 두 문서가 서로 다른 말을 하고 있었다.
//
// 문법 문서(SCRIPT_FORMAT.md)는 `click "창안버튼" at (50, 60) relative`를 예제로 싣고
// "창을 옮겨도 따라갑니다"라고 적어 두었는데, 앱 도움말은 "블록/스크립트 모드에서 만든
// 액션은 아직 절대 좌표로만 저장됩니다"라고 말했다. 앱 도움말이 사용자가 가진 유일한
// 설명서이므로, 되는 기능을 안 된다고 적어 두면 아무도 안 쓴다.
{
    const scriptFormatSrc = fs.readFileSync('script_format.py', 'utf8');
    // 코드에서 사실을 읽는다: 액션 문장 끝의 `relative` 표시가 coord_space로 이어지는가.
    const 표시 = scriptFormatSrc.match(/_ACTION_FLAG_FIELDS\s*=\s*\{([\s\S]*?)\}/);
    check(표시, 'script_format에서 _ACTION_FLAG_FIELDS를 찾지 못했습니다.');
    const 스크립트가_지원한다 =
        /"relative":\s*\("coord_space",\s*"relative"\)/.test(표시[1]);

    if (스크립트가_지원한다) {
        check(!/블록\/스크립트 모드에서 만든 액션은 아직 절대 좌표로만/.test(html),
            '스크립트 모드는 창 기준 좌표(relative)를 사용할 수 있는데 도움말은 '
            + '"절대 좌표로만 저장된다"고 말합니다 — 되는 기능을 안 된다고 입력하면 '
            + '아무도 안 사용합니다.');
        const 위치 = html.indexOf('창 기준 액션은 로그에');
        check(위치 > 0, '도움말의 창 바인딩 설명을 찾지 못했습니다.');
        check(/relative/.test(html.slice(위치, 위치 + 500)),
            '창 바인딩 설명에 스크립트 모드의 relative 이야기가 없습니다.');
    }
}

console.log('help-vs-app tests passed');
