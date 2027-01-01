# SPDX-FileCopyrightText: 2026 ORNel
# SPDX-License-Identifier: GPL-3.0-only
"""앱 창만 아는 세션 비밀값 (3차 점검 S1).

127.0.0.1은 **같은 PC의 모든 Windows 계정**이 같이 쓴다. 다른 계정의 프로그램이 이 주소로 매크로를 가져와
시작하거나(명령 단계 안의 `${비밀:…}`은 풀린 값이 들어간다) 상태를 읽을 수 있었다. 그 계정은 이 사용자의
마우스·DPAPI에 손댈 수 없으니 "그 정도 권한이면 마우스를 직접 움직이면 된다"는 한계가 맞지 않는다.

그래서 데스크톱 앱(main_app)이 켤 때마다 비밀값을 새로 만들어 **앱 창의 주소 `#s=` 뒤에만** 실어 준다.
주소의 `#` 뒤는 서버로 가지 않고 그 화면만 안다. 화면(frontend/session.js)은 같은 출처로 가는 요청마다
`X-Ornel-Session`에, 소켓은 하위 프로토콜(`ornel.s.<비밀값>`)에 실어 보낸다.

**파일에 쓰지 않는다.** 같은 계정에서 도는 AI 프로그램도 파일은 읽을 수 있다 - 비밀값이 파일에 있으면
AI가 앱 화면 행세를 하며 승인 창을 스스로 누를 길이 다시 열린다. 비밀값은 이 프로세스의 메모리와 앱 창에만 있다.

켜지 않으면(시험·개발 미리보기) 아무것도 요구하지 않는다 - 예전과 같다.
"""
import hmac
import secrets
from typing import Optional

HEADER = "x-ornel-session"
WS_PROTOCOL = "ornel.v1"
WS_SECRET_PREFIX = "ornel.s."

_secret: Optional[str] = None


def enable() -> str:
    """새 비밀값을 만들어 요구를 켠다. 데스크톱 앱이 서버를 열기 **전에** 한 번 부른다."""
    global _secret
    _secret = secrets.token_urlsafe(32)
    _expire_previews()
    return _secret


def disable():
    global _secret
    _secret = None
    _expire_previews()


def _expire_previews():
    from . import recording_media
    recording_media.reset_viewers()


def enforced() -> bool:
    return _secret is not None


def matches(value) -> bool:
    if not _secret or not value:
        return False
    return hmac.compare_digest(str(value).encode("utf-8"), _secret.encode("utf-8"))


def fragment() -> str:
    """앱 창 주소 끝에 붙일 `#s=…`. 요구가 꺼져 있으면 빈 텍스트."""
    return f"#s={_secret}" if _secret else ""


def ws_protocols(header_value) -> list:
    return [part.strip() for part in str(header_value or "").split(",") if part.strip()]


def ws_allowed(header_value) -> bool:
    """소켓이 내민 하위 프로토콜 가운데 비밀값이 맞는 것이 있는가."""
    if not _secret:
        return True
    return any(part.startswith(WS_SECRET_PREFIX) and matches(part[len(WS_SECRET_PREFIX):])
               for part in ws_protocols(header_value))
