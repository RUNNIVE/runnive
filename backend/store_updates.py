# SPDX-FileCopyrightText: 2026 ORNel
# SPDX-License-Identifier: GPL-3.0-only
"""🛒 조용한 업데이트(4차 점검 A8). Microsoft Store에서 받은 RUNNIVE만 해당한다 - 압축본·소스 실행은 묻지 않는다.

하루 한 번 스토어에 새 판이 있는지 묻고, Ornel이 쉬고 있을 때(실행·녹화·가까운 예약·저장 안 한 편집이
없을 때)만 `TrySilentDownloadAndInstallStorePackageUpdatesAsync`로 받는다. 설치하면 Windows가 앱을 닫고,
`RegisterApplicationRestart("--after-update")`로 등록해 둔 Ornel이 다시 켜진다(main_app.py).

WinRT 호출은 본 앱 프로세스에서만, 창 핸들로 초기화한다(`initialize_with_window`) - 데스크톱 앱이 스토어 창을
띄우려면 필요하다. 시험은 check/install을 바꿔 끼운다(실물 스토어는 스토어에서 받은 앱으로만 확인된다).
"""
from __future__ import annotations

import asyncio
import time
from typing import Callable, Optional

UPDATE_CHECK_SECONDS = 24 * 3600


def _run_async(operation_factory):
    """WinRT 비동기 작업을 이 스레드에서 끝까지 기다린다(FastAPI 이벤트 루프 스레드에서 부르지 않는다)."""
    async def _wait():
        return await operation_factory()
    return asyncio.run(_wait())


def _store_context(hwnd: Optional[int]):
    from winrt.windows.services.store import StoreContext
    context = StoreContext.get_default()
    if hwnd:
        try:
            from winrt.runtime.interop import initialize_with_window
            initialize_with_window(context, int(hwnd))
        except Exception:
            pass
    return context


def check_updates(hwnd: Optional[int] = None) -> int:
    """받을 새 판이 몇 개인가(스토어판이 아니면 0)."""
    import app_identity
    if not app_identity.package_full_name():
        return 0
    updates = _run_async(_store_context(hwnd).get_app_and_optional_store_package_updates_async)
    return len(list(updates or []))


def install_updates_silently(hwnd: Optional[int] = None) -> str:
    """쉬는 때만 부른다. 설치되면 Windows가 Ornel을 닫는다 - 돌아오는 값은 그 전의 상태 이름."""
    import app_identity
    if not app_identity.package_full_name():
        return "not_packaged"
    context = _store_context(hwnd)
    updates = _run_async(context.get_app_and_optional_store_package_updates_async)
    if not updates or not len(list(updates)):
        return "none"
    if not context.can_silently_download_store_package_updates:
        return "needs_user"
    result = _run_async(lambda: context.try_silent_download_and_install_store_package_updates_async(updates))
    return str(getattr(result, "overall_state", "requested"))


class StoreUpdater:
    """하루 한 번 묻고, 새 판이 있으면 쉬는 때를 기다려 조용히 받는다."""

    def __init__(self, *, is_idle: Callable[[], bool], check: Callable[..., int] = check_updates,
                 install: Callable[..., str] = install_updates_silently, clock: Callable[[], float] = time.time,
                 log: Optional[Callable[[str], None]] = None):
        self.is_idle = is_idle
        self.check = check
        self.install = install
        self.clock = clock
        self.log = log
        self.last_check = None           # 켜고 처음 tick에서 바로 묻는다
        self.pending = 0
        self.last_result = ""

    def tick(self, hwnd: Optional[int] = None) -> str:
        now = self.clock()
        if not self.pending and (self.last_check is None or now - self.last_check >= UPDATE_CHECK_SECONDS):
            self.last_check = now
            try:
                self.pending = int(self.check(hwnd) or 0)
            except Exception as exc:
                self.last_result = f"확인 실패: {exc}"[:200]
                return "check_failed"
        if not self.pending:
            return "none"
        if not self.is_idle():
            return "waiting_idle"
        try:
            self.last_result = self.install(hwnd)
        except Exception as exc:
            self.last_result = f"설치 실패: {exc}"[:200]
            self.pending = 0             # 다음 날 다시 본다 - 실패를 매 분 되풀이하지 않는다
            return "install_failed"
        if self.last_result in ("none", "not_packaged"):
            self.pending = 0
        if self.log:
            try:
                self.log(f"⬇️ 새 버전을 받습니다({self.last_result}). 설치하는 동안 RUNNIVE가 종료된 뒤 다시 시작됩니다.")
            except Exception:
                pass
        return "installing"
