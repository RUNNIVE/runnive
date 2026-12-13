# SPDX-FileCopyrightText: 2026 ORNel
# SPDX-License-Identifier: GPL-3.0-only
"""🧮 AI 질문 상한 - 매크로가 실행 중에 AI(연결된 AI 앱·창 없이 묻는 Claude Code·Codex)에게 묻는 횟수의 하루 몫.

왜: '무한 반복 + AI 판단 조건' 매크로는 바퀴마다 AI에게 묻고, 사용자의 Claude·Codex 사용 한도(5시간·주간)를
다 태운 뒤에야 멈췄다. 돈이 따로 나가지 않아도 한도가 바닥나면 그 AI를 다른 일에 못 쓴다(2026-11-24 제품 평가).
한도에 걸린 **뒤에** 쉬게 하는 장치(headless_judge의 💳)는 있었지만, **미리** 막는 상한은 없었다.

- 실행 한 번의 몫은 엔진이 센다(macro_core._ai_call_allowed). 여기는 **하루** 몫 - 모든 실행·엔진 사본이 함께 쓰고,
  Ornel을 껐다 켜도 이어진다(데이터 폴더의 ai_call_budget.json, 날짜가 바뀌면 0부터).
- 상한을 바꾸는 것은 앱 창에서만(server._DESKTOP_ONLY_APP_SETTINGS) - 연결된 AI가 제 상한을 올리지 못하게.
- PC 안 AI(로컬 모델)는 세지 않는다 - 회사 사용 한도가 없다.
"""
import json
import os
import tempfile
import threading
import time
from typing import Callable, Dict, Optional, Tuple

DEFAULT_PER_RUN = 20
DEFAULT_PER_DAY = 100
LIMIT_MIN, LIMIT_MAX = 1, 10000
EXTEND_STEP = 10                       # 상한에 닿았을 때 '…만 N번 더'의 N
COUNTED_EXECUTORS = ("connected_agent", "claude_cli", "codex_cli")


def clamp_limit(value, default):
    try:
        number = int(value)
    except (TypeError, ValueError):
        return default
    return max(LIMIT_MIN, min(LIMIT_MAX, number))


class DailyBudget:
    """하루 몫: 오늘 쓴 횟수와 오늘만 더해 준 몫. 스레드 안전."""

    def __init__(self, path: str, per_day_getter: Callable[[], int], *, today: Callable[[], str] = None):
        self.path = path
        self._per_day = per_day_getter
        self._today = today or (lambda: time.strftime("%Y-%m-%d"))
        self._lock = threading.Lock()
        # 이 프로세스가 아는 오늘 몫(r23). 파일을 못 쓰거나 못 읽어도 이것보다 적게 세지 않는다 - 예전엔 저장이 말없이
        # 실패하면 쓴 수가 늘지 않아 하루 상한이 영영 안 걸렸고, 읽기가 한 번 실패하면 0부터 다시 세어 파일까지 덮었다.
        self._known: Dict[str, object] = {}

    def _load(self) -> Dict[str, object]:
        today = self._today()
        fresh = {"date": today, "used": 0, "extra": 0}
        try:
            with open(self.path, encoding="utf-8") as handle:
                data = json.load(handle)
            if isinstance(data, dict) and data.get("date") == today:
                fresh = {"date": today, "used": int(data.get("used") or 0), "extra": int(data.get("extra") or 0)}
        except (OSError, ValueError, TypeError):
            pass                # 없거나 못 읽으면 아래의 이 프로세스가 아는 값으로 - 0으로 돌아가지 않는다
        known = self._known
        if known.get("date") == today:
            fresh["used"] = max(int(fresh["used"]), int(known.get("used") or 0))
            fresh["extra"] = max(int(fresh["extra"]), int(known.get("extra") or 0))
        return fresh

    def _save(self, data):
        self._known = dict(data)        # 먼저 기억한다 - 파일에 못 써도 이 프로세스에서는 상한이 그대로 걸린다
        tmp = None
        try:
            folder = os.path.dirname(os.path.abspath(self.path))
            os.makedirs(folder, exist_ok=True)
            fd, tmp = tempfile.mkstemp(dir=folder, prefix=".ai_call_budget-", suffix=".json")
            with os.fdopen(fd, "w", encoding="utf-8") as handle:
                json.dump(data, handle)
                handle.flush()
                os.fsync(handle.fileno())     # 전원이 끊겨도 빈 파일이 옛 파일을 덮지 않게(tests/test_atomic_write_durability)
            try:
                import window_utils             # 백신·동기화 프로그램이 잠깐 잡은 파일은 몇 번 다시 해 본다
                window_utils.retry_locked(os.replace, tmp, self.path)
            except ImportError:
                os.replace(tmp, self.path)
            tmp = None
        except OSError:
            pass
        finally:
            if tmp:
                try:
                    os.remove(tmp)
                except OSError:
                    pass

    def limit(self) -> int:
        return clamp_limit(self._per_day(), DEFAULT_PER_DAY)

    def status(self) -> Dict[str, int]:
        with self._lock:
            data = self._load()
        return {"used": data["used"], "limit": self.limit() + data["extra"], "base_limit": self.limit()}

    def try_take(self) -> Tuple[bool, int, int]:
        """하나를 쓴다 → (썼는가, 오늘 쓴 수, 오늘 몫). 몫이 다 찼으면 쓰지 않는다."""
        with self._lock:
            data = self._load()
            cap = self.limit() + data["extra"]
            if data["used"] >= cap:
                return False, data["used"], cap
            data["used"] += 1
            self._save(data)
            return True, data["used"], cap

    def extend(self, count: int = EXTEND_STEP) -> int:
        """오늘만 몫을 늘린다(사람이 고른 것) → 새 몫."""
        with self._lock:
            data = self._load()
            data["extra"] += max(1, int(count))
            self._save(data)
            return self.limit() + data["extra"]


def limits_from_settings(cfg: Optional[dict]) -> Dict[str, int]:
    cfg = cfg or {}
    return {"per_run": clamp_limit(cfg.get("ai_calls_per_run"), DEFAULT_PER_RUN),
            "per_day": clamp_limit(cfg.get("ai_calls_per_day"), DEFAULT_PER_DAY)}
