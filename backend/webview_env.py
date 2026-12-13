# SPDX-FileCopyrightText: 2026 ORNel
# SPDX-License-Identifier: GPL-3.0-only
"""앱 본창(WebView2)을 바깥에서 원격 조종하지 못하게 한다(2026-11-29 보안 점검 1번).

WebView2는 켤 때 `WEBVIEW2_*` 환경변수를 읽는다. 다른 프로그램이 `WEBVIEW2_ADDITIONAL_BROWSER_ARGUMENTS`에
`--remote-debugging-port=…`를 넣고 RUNNIVE를 켜면 본창에 조종 통로가 열린다. 그 통로로 주소의 `#s=` 세션 비밀값을
읽고 화면 안에서 코드를 돌릴 수 있어, 같은 계정의 AI가 **허락 창을 보이지 않게 스스로 누를 수 있다**
(session_secret.py가 막으려던 길). 실행 파일 폴더·데이터 폴더를 바꾸는 값도 같은 일을 할 수 있다.

이름을 하나씩 적지 않고 앞글자로 지운다 - WebView2가 새 값을 더해도 막힌다.
같은 값을 레지스트리(`Software\\Policies\\Microsoft\\Edge\\WebView2`)로도 줄 수 있지만, 그 자리는 HKCU도 관리자만
쓸 수 있다(2026-12-13 이 PC에서 확인) - 관리자 권한이면 이 앱이 막을 수 있는 일이 아니다.

소스 실행(개발)에서는 지우지 않는다 - 숨은 앱을 확인하는 시험(tools/usability/app.py)이 이 길을 쓰고, 소스를
고칠 수 있는 사람에게는 어차피 막는 뜻이 없다. 🪟 앱 브라우저 창은 별도 프로세스이고 비밀값이 없다. 거기에는
backend/app_browser.py가 그 프로세스에만 이 값을 넣는다.
"""
import os
import sys

PREFIX = "WEBVIEW2_"


def clear_overrides(environ=None, frozen=None):
    """판매용 실행 파일이면 `WEBVIEW2_*`를 모두 지우고 지운 이름을 돌려준다. 창 부품을 부르기 **전에** 부른다."""
    environ = os.environ if environ is None else environ
    frozen = getattr(sys, "frozen", False) if frozen is None else frozen
    if not frozen:
        return []
    names = [name for name in list(environ) if name.upper().startswith(PREFIX)]
    for name in names:
        del environ[name]
    return names
