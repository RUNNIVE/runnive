// SPDX-FileCopyrightText: 2026 ORNel
// SPDX-License-Identifier: GPL-3.0-only
// 앱 창 세션 비밀값을 화면이 제대로 싣는가 (3차 점검 S1, frontend/session.js).
//   - 주소 #s= 의 비밀값을 같은 출처 fetch마다 X-Ornel-Session으로 싣는다(원래 헤더는 그대로 둔다)
//   - 다른 곳(외부 사이트)으로 가는 요청에는 절대 싣지 않는다
//   - 소켓 하위 프로토콜을 내준다, 비밀값이 없으면 아무것도 바꾸지 않는다
//   - 세 화면(index·overlay·approval_toast)이 다른 스크립트보다 먼저 읽는다
const fs = require('fs');
const vm = require('vm');

function check(value, message) {
    if (!value) throw new Error(message);
}

const source = fs.readFileSync('frontend/session.js', 'utf8');

function load(hash) {
    const calls = [];
    const window = {
        fetch: (input, init) => { calls.push({ input, init }); return Promise.resolve('ok'); },
    };
    const context = {
        window, location: { hash, href: 'http://127.0.0.1:8123/', origin: 'http://127.0.0.1:8123' },
        URL, Headers, Request,
    };
    vm.runInNewContext(source, context);
    return { window, calls };
}

(async () => {
    const secret = 'abcDEF_123-xyz';
    const { window, calls } = load('#s=' + secret);
    await window.fetch('/api/state', { headers: { 'X-Ornel-App': '1' } });
    let headers = calls[0].init.headers;
    check(headers.get('X-Ornel-Session') === secret, '같은 출처 요청에 비밀값을 싣지 않았습니다.');
    check(headers.get('X-Ornel-App') === '1', '원래 헤더를 잃었습니다.');

    await window.fetch('http://127.0.0.1:8123/api/engine/stop', { method: 'POST' });
    check(calls[1].init.headers.get('X-Ornel-Session') === secret, '전체 주소로 사용한 같은 출처 요청에 싣지 않았습니다.');
    check(calls[1].init.method === 'POST', '요청 방식을 잃었습니다.');

    await window.fetch('https://discord.com/api/webhooks/1', { method: 'POST' });
    check(calls[2].init && calls[2].init.method === 'POST' && !(calls[2].init.headers), '외부 요청을 변경했습니다.');
    await window.fetch('http://127.0.0.1:9999/x');
    check(!calls[3].init, '다른 포트(다른 출처)로 가는 요청에 비밀값을 실었습니다.');

    const protocols = window.ornelSessionProtocols();
    check(protocols[0] === 'ornel.v1' && protocols[1] === 'ornel.s.' + secret, '소켓 하위 프로토콜이 틀렸습니다.');

    const plain = load('');
    await plain.window.fetch('/api/state');
    check(plain.calls[0].init === undefined, '비밀값이 없는데 요청을 변경했습니다.');
    check(plain.window.ornelSessionProtocols().length === 0, '비밀값이 없는데 소켓 프로토콜을 내밀었습니다.');

    for (const [page, before] of [['frontend/index.html', '/static/vendor/Sortable.min.js'],
                                  ['frontend/overlay.html', '/static/overlay.js'],
                                  ['frontend/approval_toast.html', "fetch('/api/'"]]) {
        const html = fs.readFileSync(page, 'utf8');
        const at = html.indexOf('/static/session.js');
        check(at > 0, `${page}가 session.js를 읽지 않습니다.`);
        check(at < html.indexOf(before), `${page}가 session.js를 다른 스크립트보다 늦게 읽습니다.`);
    }
    for (const file of ['frontend/main.js', 'frontend/overlay.js']) {
        const js = fs.readFileSync(file, 'utf8');
        check(js.includes('ornelSessionProtocols'), `${file}이(가) 세션 프로토콜을 사용하지 않습니다.`);
        for (const m of js.matchAll(/new WebSocket\(([^;]*)\);/g)) {
            // 주소 뒤에 두 번째 인자(하위 프로토콜)가 있어야 한다
            check(/`\s*,\s*\S/.test(m[1]), `${file}의 소켓이 하위 프로토콜을 내밀지 않습니다: ${m[0]}`);
        }
    }
    console.log('session.js ok');
})().catch((err) => { console.error(err.message); process.exit(1); });
