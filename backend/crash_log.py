# SPDX-FileCopyrightText: 2026 ORNel
# SPDX-License-Identifier: GPL-3.0-only
"""🧯 출시 뒤 버그를 알 길(4차 점검 F1).

스토어의 상태 보고는 충돌·멈춤 위주라 파이썬 예외·조용한 종료는 거의 안 잡힌다. 창 모드는 오류 출력을 버리고,
시작 오류 말고는 실행 중 다른 스레드의 예외·네이티브 충돌 기록이 없었다. 여기서 세 가지를 남긴다.

1. **처리하지 못한 예외**(어느 스레드든) → `logs/ornel-errors.jsonl` - 자격증명 값·사용자 경로를 가린 짧은 기록.
2. **네이티브 충돌**(파이썬 밖에서 죽음) → `logs/ornel-native-crash.log`(faulthandler).
3. **이번 실행의 표시**(`logs/session.open.json`) - 정상으로 닫으면 지운다. 다음에 켤 때 남아 있으면 지난번이
   제대로 닫히지 않은 것이다(강제 종료·충돌·정전·업데이트). 화면이 한 번 알리고 오류 보고 만들기를 권한다.

기록은 이 PC 안에만 있다. 밖으로 보내는 것은 사용자가 '오류 보고 만들기'로 직접 한다(PRIVACY 약속 그대로).
"""

from __future__ import annotations

import json
import os
import sys
import threading
import time
import traceback
from typing import Any, Callable, Dict, List, Optional

ERRORS_FILE = "ornel-errors.jsonl"
NATIVE_FILE = "ornel-native-crash.log"
MARKER_FILE = "session.open.json"
# 네이티브 기록은 덧붙이기만 했다. 그런데 Windows의 faulthandler는 **처리된** 예외(.NET·WebView2·COM 안에서
# 잡히는 접근 위반 등)까지 '치명적 예외'로 적는다 - 실측: 앱이 멀쩡히 돈 2시간에 14번, 한 번에 약 10KB.
# 그래서 끝없이 커졌다. 켤 때 이만큼을 넘으면 뒤쪽만 남긴다(2026-11-07).
NATIVE_MAX_BYTES = 1024 * 1024
NATIVE_KEEP_BYTES = 256 * 1024
# 살아 있다는 표시. 지난번 실행의 마지막 표시 **뒤에** 네이티브 기록이 쓰였을 때만 '충돌로 멈춤'이라고 본다 -
# 처리된 예외 기록 뒤에도 표시가 이어졌으면 그 뒤로 앱이 살아 있었다는 뜻이다.
HEARTBEAT_SECONDS = 60.0
# 처리된 예외가 적혔는데 다음 표시(최대 60초) 전에 강제로 닫히면 '충돌'로 잘못 알렸다 - 켤 때마다 WebView2가 하나쯤 적어,
# 켜자마자 닫힌 경우가 그랬다. 기록이 늘었는지 이 간격으로 보고, 늘었으면 바로 표시를 남긴다.
NATIVE_CHECK_SECONDS = 5.0


class CrashLog:
    def __init__(self, logs_dir: str, *, scrub: Optional[Callable[[str], str]] = None, app_version: str = "",
                 clock: Callable[[], float] = time.time):
        self.logs_dir = logs_dir
        self.scrub = scrub
        self.app_version = app_version
        self.clock = clock
        self.previous: Optional[Dict[str, Any]] = None
        self._native_handle = None
        self._installed = False
        self._lock = threading.Lock()
        self._session = None
        self._ended = False

    @property
    def errors_path(self) -> str:
        return os.path.join(self.logs_dir, ERRORS_FILE)

    @property
    def native_path(self) -> str:
        return os.path.join(self.logs_dir, NATIVE_FILE)

    @property
    def marker_path(self) -> str:
        return os.path.join(self.logs_dir, MARKER_FILE)

    def paths(self) -> List[str]:
        """진단 ZIP에 넣을 기록 파일들."""
        return [self.errors_path] + [f"{self.errors_path}.{n}" for n in range(1, 4)] + [self.native_path]

    # ---------------------------------------------------------------- 가리기
    def _clean(self, text: str, limit: int) -> str:
        text = str(text or "")
        try:
            from . import diagnostics
            text = diagnostics._sanitize_text(text)
        except Exception:
            pass
        if self.scrub is not None:
            try:
                text = str(self.scrub(text))
            except Exception:
                pass
        return text[:limit]

    # ---------------------------------------------------------------- 기록
    def record(self, where: str, exc_type, exc, tb) -> Optional[Dict[str, Any]]:
        lines = traceback.format_exception(exc_type, exc, tb)
        entry = {"at": self.clock(), "version": self.app_version, "where": str(where)[:80],
                 "type": getattr(exc_type, "__name__", str(exc_type))[:80],
                 "message": self._clean(str(exc), 300),
                 "trace": self._clean("".join(lines[-12:]), 2000)}
        try:
            from . import diagnostics
            os.makedirs(self.logs_dir, exist_ok=True)
            with self._lock:
                diagnostics.append_rotating_jsonl(self.errors_path, entry)
        except Exception:
            return None
        return entry

    def install(self):
        """모든 스레드의 처리하지 못한 예외와 네이티브 충돌을 남긴다. 원래 처리(콘솔 출력 등)는 그대로 이어 간다."""
        if self._installed:
            return
        self._installed = True
        previous_thread_hook = threading.excepthook
        previous_sys_hook = sys.excepthook

        def thread_hook(args):
            if not issubclass(args.exc_type, SystemExit):
                self.record(f"스레드 {getattr(args.thread, 'name', '?')}", args.exc_type, args.exc_value,
                            args.exc_traceback)
            previous_thread_hook(args)

        def sys_hook(exc_type, exc, tb):
            if not issubclass(exc_type, (SystemExit, KeyboardInterrupt)):
                self.record("주 스레드", exc_type, exc, tb)
            previous_sys_hook(exc_type, exc, tb)
        threading.excepthook = thread_hook
        sys.excepthook = sys_hook
        try:
            import faulthandler
            os.makedirs(self.logs_dir, exist_ok=True)
            self._trim_native()
            self._native_handle = open(self.native_path, "a", encoding="utf-8")
            faulthandler.enable(file=self._native_handle, all_threads=True)
        except Exception:
            self._native_handle = None

    def _trim_native(self):
        """너무 커진 네이티브 기록은 뒤쪽(최근)만 남긴다. 실패해도 시작을 막지 않는다."""
        try:
            if os.path.getsize(self.native_path) <= NATIVE_MAX_BYTES:
                return
            with open(self.native_path, "rb") as handle:
                handle.seek(-NATIVE_KEEP_BYTES, os.SEEK_END)
                tail = handle.read()
            cut = tail.find(b"\n")
            tail = tail[cut + 1:] if cut >= 0 else tail
            tmp = self.native_path + ".tmp"
            with open(tmp, "wb") as handle:
                handle.write("(오래된 앞부분은 크기 제한으로 삭제했습니다)\n".encode("utf-8") + tail)
                handle.flush()
                os.fsync(handle.fileno())     # 전원이 끊겨도 빈 파일이 기록을 덮지 않게
            os.replace(tmp, self.native_path)
        except OSError:
            pass

    def clear_native(self) -> bool:
        """로그 삭제: 이 앱이 열어 둔 네이티브 기록은 Windows가 지우지 못하게 막으므로, 연 채로 내용만 비운다.
        → 비웠으면 True. 열어 둔 것이 없으면 False(부른 쪽이 파일을 지운다)."""
        if self._native_handle is None:
            return False
        try:
            self._native_handle.truncate(0)     # 덧붙이기로 열어 두어, 비운 뒤의 기록은 맨 앞부터 쓰인다
            return True
        except (OSError, ValueError):
            return False

    # ---------------------------------------------------------------- 이번 실행의 표시
    def begin_session(self) -> Optional[Dict[str, Any]]:
        """켤 때 부른다. 지난번 표시가 남아 있으면(제대로 안 닫힘) 그 정보를 self.previous에 두고 돌려준다."""
        self.previous = None
        try:
            with open(self.marker_path, encoding="utf-8") as handle:
                old = json.load(handle)
        except (OSError, ValueError):
            old = None
        if isinstance(old, dict) and old.get("started_at"):
            started = float(old["started_at"])
            # 마지막으로 살아 있던 때 뒤에 쓰인 기록만 '멈춘 순간'의 기록이다(표시가 없는 옛 표시 파일은 시작 시각).
            alive = float(old.get("alive_at") or started)
            self.previous = {"started_at": started, "version": str(old.get("version") or ""),
                             "errors": self.recent_errors(since=started, limit=5),
                             "native_crash": self._native_written_since(max(started, alive))}
        self._session = {"started_at": self.clock(), "pid": os.getpid(), "version": self.app_version}
        self._write_marker(dict(self._session, alive_at=self._session["started_at"]), durable=True)
        return self.previous

    def _write_marker(self, data, durable=False):
        try:
            os.makedirs(self.logs_dir, exist_ok=True)
            tmp = self.marker_path + ".tmp"
            with open(tmp, "w", encoding="utf-8") as handle:
                json.dump(data, handle)
                handle.flush()
                if durable:
                    os.fsync(handle.fileno())
            os.replace(tmp, self.marker_path)
        except OSError:
            pass

    def heartbeat(self):
        """'아직 살아 있다'를 표시 파일에 남긴다. 정상으로 닫힌 뒤에는 아무것도 하지 않는다."""
        session = getattr(self, "_session", None)
        if session is None or self._ended:
            return
        self._write_marker(dict(session, alive_at=self.clock()))

    def _native_size(self) -> int:
        try:
            return os.path.getsize(self.native_path)
        except OSError:
            return 0

    def start_heartbeat(self, interval: float = HEARTBEAT_SECONDS, check: float = NATIVE_CHECK_SECONDS):
        def loop():
            size, waited = self._native_size(), 0.0
            while not self._ended:
                time.sleep(min(check, interval))
                waited += min(check, interval)
                now = self._native_size()
                if now != size or waited >= interval:
                    self.heartbeat()
                    size, waited = now, 0.0
        threading.Thread(target=loop, name="ornel-crash-heartbeat", daemon=True).start()

    def end_session(self):
        """정상으로 닫힐 때 부른다 - 다음에 켤 때 '제대로 안 닫힘'으로 보지 않는다."""
        self._ended = True
        try:
            os.remove(self.marker_path)
        except OSError:
            pass

    def dismiss_previous(self):
        self.previous = None

    # ---------------------------------------------------------------- 읽기
    def recent_errors(self, *, since: float = 0.0, limit: int = 5) -> List[Dict[str, Any]]:
        out = []
        for path in [self.errors_path, f"{self.errors_path}.1"]:
            try:
                with open(path, encoding="utf-8") as handle:
                    lines = handle.readlines()
            except OSError:
                continue
            for line in lines:
                try:
                    item = json.loads(line)
                except ValueError:
                    continue
                if isinstance(item, dict) and float(item.get("at") or 0) >= since:
                    out.append(item)
        out.sort(key=lambda item: float(item.get("at") or 0))
        return out[-limit:]

    def _native_written_since(self, since: float) -> bool:
        try:
            return os.path.getsize(self.native_path) > 0 and os.path.getmtime(self.native_path) > since
        except OSError:
            return False

    def report_text(self, *, system: str = "") -> str:
        """오류 보고에 붙일 짧은 글 - 버전·Windows·최근 오류 요약(가린 것). 화면·매크로 내용은 없다."""
        # 🌐 사용자가 메일에 붙여 보내는 글이라 고정 글은 화면 언어로(backend/native_text.py). 오류 내용은 그대로.
        try:
            from .native_text import tr
        except Exception:
            tr = str
        lines = [tr(f"RUNNIVE {self.app_version or '(개발판)'} 오류 보고"), f"Windows: {system}" if system else ""]
        if self.previous:
            lines.append(tr("지난번 실행이 제대로 닫히지 않았습니다:") + " "
                         + time.strftime("%Y-%m-%d %H:%M", time.localtime(self.previous["started_at"]))
                         + (tr(" (네이티브 충돌 기록 있음)") if self.previous.get("native_crash") else ""))
        recent = self.recent_errors(limit=5)
        if recent:
            lines.append(tr("최근 오류:"))
            for item in recent:
                lines.append(f"- {time.strftime('%m-%d %H:%M', time.localtime(float(item.get('at') or 0)))} "
                             f"[{item.get('where')}] {item.get('type')}: {item.get('message')}")
        else:
            lines.append(tr("최근 오류 기록은 없습니다."))
        lines.append("")
        lines.append(tr("무엇을 하던 중이었는지 한두 줄 입력해 주세요:"))
        return "\n".join(line for line in lines if line is not None)
