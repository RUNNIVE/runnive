# SPDX-FileCopyrightText: 2026 ORNel
# SPDX-License-Identifier: GPL-3.0-only
"""Ornel이 **어떻게 설치돼 있는가**와, 남의 프로그램 설정에 적어 둘 **Ornel 실행 경로**.

AI 앱(Claude Desktop, Codex)의 설정 파일에는 "Ornel을 이 경로로 켜라"가 **오래** 남는다.
그 경로가 나중에 사라지면 연결이 조용히 끊긴다 - AI 앱은 Ornel 도구가 안 뜰 뿐 이유를 말하지 않는다.

마이크로소프트 스토어로 설치하면 exe가 버전 번호가 붙은 폴더에 들어간다:

    C:\\Program Files\\WindowsApps\\<패키지>_1.0.0.0_x64__<게시자>\\Ornel\\Ornel.exe

스토어가 업데이트하면 이 폴더는 **지워지고** 새 버전 폴더가 생긴다. 그래서 스토어 설치본에서는
실행 중인 exe 경로(sys.executable)를 적으면 안 되고, 명세서(packaging/AppxManifest.xml)에 선언한
**실행 별칭**을 적는다. 별칭은 버전과 무관하게 늘 같은 자리에 있다:

    %LOCALAPPDATA%\\Microsoft\\WindowsApps\\Ornel.exe

별칭으로 켜면 스토어 앱의 신분(패키지 ID)도 그대로 따라온다. 버전 폴더의 exe를 직접 켜면 그 신분이
없는 채로 돈다.

이 판단은 여기 한 곳에서만 한다. 연결 저장(backend/agent_connections)과 설정 출력(agent_cli)이
따로 판단하면 한쪽만 고치고 다른 쪽이 옛 경로를 적는 일이 생긴다.
"""
import os
import re
import sys

# packaging/AppxManifest.xml의 <desktop:ExecutionAlias Alias="..."/>와 반드시 같아야 한다.
# (tests/test_store_manifest.py가 둘을 맞춰 본다.) 플러그인 실행기도 이 이름으로 찾는다.
APP_EXECUTION_ALIAS = "Ornel.exe"

_APPMODEL_ERROR_NO_PACKAGE = 15700
_ERROR_INSUFFICIENT_BUFFER = 122


def package_full_name():
    """스토어(MSIX) 패키지로 실행 중이면 그 패키지 전체 이름, 아니면 None.

    압축본·소스 실행에서는 Windows가 '패키지 없음'이라고 답한다. Windows가 아니거나 API가
    없으면(아주 옛 Windows) 패키지가 아닌 것으로 본다 - 틀려도 옛 동작(실행 중 경로)이 된다."""
    try:
        import ctypes
        from ctypes import wintypes
        get = ctypes.windll.kernel32.GetCurrentPackageFullName
        get.argtypes = [ctypes.POINTER(wintypes.UINT), wintypes.LPWSTR]
        get.restype = wintypes.LONG
        length = wintypes.UINT(0)
        result = get(ctypes.byref(length), None)
        if result == _APPMODEL_ERROR_NO_PACKAGE or result != _ERROR_INSUFFICIENT_BUFFER:
            return None
        buffer = ctypes.create_unicode_buffer(length.value)
        if get(ctypes.byref(length), buffer) != 0:
            return None
        return buffer.value or None
    except Exception:
        return None


def execution_alias_path():
    local = os.environ.get("LOCALAPPDATA")
    if not local:
        return None
    return os.path.join(local, "Microsoft", "WindowsApps", APP_EXECUTION_ALIAS)


def stable_launch_command(app_root):
    """다른 프로그램 설정에 **오래 남겨 둘** Ornel 실행 명령: (실행 파일, 앞에 붙일 인자들).

    - 스토어 설치본: 실행 별칭. 단, 사용자가 Windows 설정(앱 실행 별칭)에서 꺼 두어 별칭 파일이
      없으면 실행 중 경로로 물러난다 - 없는 파일을 적으면 지금 당장 연결이 안 되기 때문이다.
    - 압축본(exe): 실행 중인 exe 경로. 폴더를 옮기면 다시 연결해야 한다(테스터 안내에 있다).
    - 소스 실행: 파이썬 + main_app.py.
    """
    if getattr(sys, "frozen", False):
        if package_full_name():
            alias = execution_alias_path()
            if alias and os.path.exists(alias):
                return alias, []
        return sys.executable, []
    return sys.executable, [os.path.join(app_root, "main_app.py")]


def shell_command(app_root):
    """사용자가 **붙여 넣어 쓸** 실행 명령(배치 파일·작업 스케줄러·명령 프롬프트). 뒤에 ` --agent …`를 붙인다.

    이름만 적은 `Ornel.exe`는 스토어판의 실행 별칭에서만 통한다 - 압축본에서는 복사한 명령이 '실행할 수 있는 프로그램이
    아닙니다'로 끝났다(2027-01-01). 스토어판에서 별칭이 켜져 있으면 이름만 적는다 - 글에 Windows 사용자 이름이 들어가지 않는다.
    따옴표는 빈칸·특수 글자가 있을 때만 친다: 따옴표로 시작하는 줄은 PowerShell이 실행하지 않는다."""
    exe, args = stable_launch_command(app_root)
    if getattr(sys, "frozen", False) and exe == execution_alias_path():
        return APP_EXECUTION_ALIAS
    return " ".join(part if re.fullmatch(r"[\w:\\./-]+", part) else f'"{part}"' for part in [exe, *args])
