// SPDX-FileCopyrightText: 2026 ORNel
// SPDX-License-Identifier: GPL-3.0-only
// 앱 창 세션 비밀값 (3차 점검 S1, backend/session_secret.py).
//
// 데스크톱 앱은 창 주소의 `#s=` 뒤에 비밀값을 붙여 연다. 주소의 # 뒤는 서버로 가지 않고 이 화면만 안다.
// 같은 출처로 가는 fetch마다 X-Ornel-Session에 싣고, 소켓은 하위 프로토콜로 내민다(브라우저 소켓은 헤더를
// 못 단다 - main.js·overlay.js가 ornelSessionProtocols()를 쓴다). 다른 스크립트보다 **먼저** 읽어야 한다.
//
// 비밀값을 저장소(sessionStorage 등)에 옮기지 않는다 - 주소에 그대로 두면 새로고침에도 남고, 디스크에는 안 남는다.
// 비밀값이 없으면(시험·개발 미리보기) 아무것도 바꾸지 않는다.
(function () {
    const found = /(?:^#|&)s=([A-Za-z0-9_-]+)/.exec(location.hash || '');
    const secret = found ? found[1] : '';
    window.ornelSessionProtocols = () => (secret ? ['ornel.v1', 'ornel.s.' + secret] : []);
    if (!secret || typeof window.fetch !== 'function') return;

    const originalFetch = window.fetch.bind(window);
    const sameOrigin = (url) => {
        try { return new URL(url, location.href).origin === location.origin; } catch (e) { return false; }
    };
    window.fetch = function (input, init) {
        const isRequest = typeof Request !== 'undefined' && input instanceof Request;
        const url = isRequest ? input.url : String(input);
        // 다른 곳(외부 사이트)으로 가는 요청에는 절대 싣지 않는다.
        if (!sameOrigin(url)) return originalFetch(input, init);
        const options = Object.assign({}, init || {});
        const headers = new Headers(options.headers || (isRequest ? input.headers : undefined));
        headers.set('X-Ornel-Session', secret);
        options.headers = headers;
        return originalFetch(input, options);
    };
})();
