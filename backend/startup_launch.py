# SPDX-FileCopyrightText: 2026 ORNel
# SPDX-License-Identifier: GPL-3.0-only
"""🔁 로그인하면 Ornel 켜기(4차 점검 B7).

밤사이 Windows 업데이트로 재부팅되면 무인 실행(⏰ AI 이어가기 예약, 시간 조건)은 모두 아침까지
멈춰 있었다 - 앱이 켜져 있어야 돌기 때문이다. ⚙️ 설정 → 일반 → '로그인하면 켜기'를 켜면 로그인할 때 Ornel이
작업 표시줄에 최소화된 채 켜진다.

- 스토어판(MSIX): 명세서의 StartupTask `OrnelAtSignIn`(packaging/AppxManifest.xml)을 `RequestEnableAsync`로 켠다.
  사용자가 Windows 설정 → 앱 → 시작 프로그램에서 직접 끈 것('DisabledByUser')은 앱이 다시 켤 수 없다 - 그 자리를 안내한다.
  스토어판은 켤 때 인자를 받을 수 없어, 켜진 까닭(ActivationKind.StartupTask)을 물어 '로그인 때 켜짐'을 안다.
- 압축본·소스 실행: 현재 사용자 레지스트리의 Run 칸에 `"Ornel.exe" --startup`을 적는다.
"""
from __future__ import annotations

import asyncio
import os
import sys
from typing import Any, Dict, Optional

TASK_ID = "OrnelAtSignIn"          # packaging/AppxManifest.xml의 StartupTask TaskId와 같아야 한다
RUN_KEY = r"Software\Microsoft\Windows\CurrentVersion\Run"
RUN_VALUE = "Ornel"
STARTUP_ARG = "--startup"
_ACTIVATION_STARTUP_TASK = 1020    # Windows.ApplicationModel.Activation.ActivationKind.StartupTask

STATE_LABELS = {0: "disabled", 1: "disabled_by_user", 2: "enabled", 3: "disabled_by_policy", 4: "enabled_by_policy"}


def _packaged() -> bool:
    import app_identity
    return bool(app_identity.package_full_name())


def _run(coro_factory):
    async def _wait():
        return await coro_factory()
    return asyncio.run(_wait())


def _store_task():
    from winrt.windows.applicationmodel import StartupTask
    return _run(lambda: StartupTask.get_async(TASK_ID))


def _launch_command(app_root: str) -> str:
    import app_identity
    exe, args = app_identity.stable_launch_command(app_root)
    return " ".join(f'"{part}"' for part in [exe, *args]) + f" {STARTUP_ARG}"


def state(app_root: str) -> Dict[str, Any]:
    """{"enabled", "how": store|registry, "detail"} - 못 읽으면 enabled False와 까닭."""
    if _packaged():
        try:
            value = int(_store_task().state)
        except Exception as exc:
            return {"enabled": False, "how": "store", "detail": f"읽지 못함: {exc}"[:200]}
        label = STATE_LABELS.get(value, str(value))
        return {"enabled": label in ("enabled", "enabled_by_policy"), "how": "store", "detail": label}
    try:
        import winreg
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_KEY) as key:
            current, _kind = winreg.QueryValueEx(key, RUN_VALUE)
        return {"enabled": STARTUP_ARG in str(current), "how": "registry", "detail": ""}
    except FileNotFoundError:
        return {"enabled": False, "how": "registry", "detail": ""}
    except OSError as exc:
        return {"enabled": False, "how": "registry", "detail": f"읽지 못함: {exc}"[:200]}


def set_enabled(app_root: str, enabled: bool) -> Dict[str, Any]:
    """켜거나 끈다 → state()와 같은 모양 + 안 됐으면 "message"."""
    if _packaged():
        try:
            task = _store_task()
            if enabled:
                new_state = STATE_LABELS.get(int(_run(task.request_enable_async)), "")
            else:
                task.disable()
                new_state = STATE_LABELS.get(int(task.state), "")
        except Exception as exc:
            return {"enabled": False, "how": "store", "message": f"Windows가 시작 프로그램 설정을 받지 않았습니다: {exc}"}
        result = {"enabled": new_state in ("enabled", "enabled_by_policy"), "how": "store", "detail": new_state}
        if enabled and new_state == "disabled_by_user":
            result["message"] = ("Windows 설정 → 앱 → 시작 프로그램에서 'RUNNIVE'가 꺼져 있습니다. "
                                 "시작 프로그램 화면에서 켜 주세요(앱이 대신 켤 수 없습니다).")
        elif enabled and new_state == "disabled_by_policy":
            result["message"] = "회사 정책이 시작 프로그램을 차단하고 있습니다. IT 담당자에게 문의하세요."
        return result
    # 다른 데이터 폴더로 켠 Ornel(ORNEL_DATA_DIR - 처음 쓰는 사람 시험 앱·개발용)은 시작 프로그램에 적지 않는다. 적는 명령에는
    # 그 폴더가 없어, 다음 로그인 때 **사용자의 진짜 데이터로** 시험용 사본이 켜졌다(2026-11-22 12차 시험이 실제로 남겼다).
    # 이름(RUN_VALUE)이 하나라 사용자의 진짜 Ornel 설정도 덮어쓴다. 끄기(지우기)도 같은 까닭으로 하지 않는다.
    if os.environ.get("ORNEL_DATA_DIR"):
        return {"enabled": False, "how": "registry",
                "message": "다른 데이터 폴더로 켠 RUNNIVE(시험용)이라 시작 프로그램은 변경하지 않습니다."}
    import winreg
    try:
        with winreg.CreateKey(winreg.HKEY_CURRENT_USER, RUN_KEY) as key:
            if enabled:
                winreg.SetValueEx(key, RUN_VALUE, 0, winreg.REG_SZ, _launch_command(app_root))
            else:
                try:
                    winreg.DeleteValue(key, RUN_VALUE)
                except FileNotFoundError:
                    pass
    except OSError as exc:
        return {"enabled": False, "how": "registry", "message": f"시작 프로그램에 적지 못했습니다: {exc}"}
    return state(app_root)


def launched_at_sign_in(argv=None) -> bool:
    """이번 실행이 로그인 때 켜진 것인가 - 압축본은 인자, 스토어판은 켜진 까닭으로 안다."""
    if STARTUP_ARG in (argv if argv is not None else sys.argv[1:]):
        return True
    if not _packaged():
        return False
    try:
        from winrt.windows.applicationmodel import AppInstance
        args = AppInstance.get_activated_event_args()
        return args is not None and int(args.kind) == _ACTIVATION_STARTUP_TASK
    except Exception:
        return False
