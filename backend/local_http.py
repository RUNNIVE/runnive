# SPDX-FileCopyrightText: 2026 ORNel
# SPDX-License-Identifier: GPL-3.0-only
"""이 PC 안(127.0.0.1)으로 보내는 요청은 프록시를 거치지 않는다.

`urllib.request.urlopen`은 `HTTP_PROXY` 환경변수와 Windows 프록시 설정을 따르고, 127.0.0.1도 예외로 두지 않는다.
그래서 다른 프로그램이 `HTTP_PROXY`를 넣고 RUNNIVE를 켜면 시작 확인 요청에 실린 **세션 비밀값**이 그 프로그램으로
갔다(2026-12-13 실측) - 허락 창을 스스로 누를 수 있는 값이다(backend/session_secret.py). AI 연결 토큰도 같은 길로 샌다.
회사 프록시가 있는 PC에서 앱과 AI 연결이 자기 서버를 못 찾는 문제도 함께 막는다.
"""
import urllib.request

_opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))


def urlopen_local(request, timeout):
    """`urllib.request.urlopen`과 같다(오류도 같은 예외). 프록시만 쓰지 않는다."""
    return _opener.open(request, timeout=timeout)
