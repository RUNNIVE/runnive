# -*- coding: utf-8 -*-
# SPDX-FileCopyrightText: 2026 ORNel
# SPDX-License-Identifier: GPL-3.0-only
"""⏰ 정해둔 시각에 다른 프로그램 창으로 글을 한 줄 보내는 예약.

만든 이유는 하나다. **AI 도구의 사용 한도는 시계로 돌아가는데 사람은 그 시계에 맞춰
깨어 있을 수 없다.** 한도가 00시에 풀리면 00시에 다음 일을 시켜야 가장 많이 쓰는데,
그러려면 그때까지 안 자고 기다려야 한다. 그 기다림을 없애는 것이 이 기능이다.

쓰임은 둘이다.

  ① **이어가기** — 한도가 풀리는 시각에 맞춰 미리 적어둔 프롬프트를 보낸다.
  ② **한도 미리 켜기** — 한도의 5시간이 *처음 쓴 순간*부터 세어지므로, 작업을 시작하기
     몇 시간 전에 아무 말이나 한 번 보내 시계를 **미리 돌려 둔다.** 그러면 작업을
     시작할 때쯤 첫 5시간이 거의 끝나 있어서, 작업 중에 두 번째 5시간을 받게 된다.

## 왜 매크로가 아니라 따로 도는가

이 예약은 **앱이 켜져 있으면 그냥 돈다** - "매크로 시작"을 누를 필요가 없고, 다른
매크로를 돌리는 중에도 예약은 따로 산다. 새벽 2시에 한 줄 보내자고 매크로 한 편을
띄워 두게 하는 것은 말이 안 되기 때문이다.

## 남의 창에 글을 넣는 일이라 안전장치가 먼저다

이 기능은 **사람이 안 보는 사이에 키보드를 쓴다.** 잘못 쏘면 엉뚱한 창에 글이 들어가고,
그 창이 터미널이면 그대로 실행된다. 그래서 다음 중 **하나라도 어긋나면 아무것도 치지
않는다.**

  - 지금 매크로·녹화·편집기가 입력을 쓰고 있으면 → 건너뛴다(겹쳐 치지 않는다)
  - 조건에 맞는 창이 없으면 → 안 친다
  - 조건에 맞는 창이 **둘 이상**이면 → 안 친다(어느 쪽인지 모르는 채로 쏘지 않는다)
  - 창을 앞으로 못 가져왔으면 → 안 친다(Windows가 막는 것은 정상이다)
  - 앞으로 가져온 뒤에도 **정말 그 창이 맨 앞인지 다시 확인**하고, 아니면 안 친다

그리고 **한참 지난 예약은 실행하지 않는다.** 앱이 꺼져 있다가 세 시간 뒤에 켜졌는데
그때 "한도를 미리 켜는" 글이 나가면 그건 도움이 아니라 사고다. 제 시각에서 몇 분
안쪽일 때만 보내고, 놓친 것은 놓쳤다고 기록해 사용자가 알 수 있게 한다.

**한 회차는 한 번만 다룬다 - 앱을 다시 켜도.** 어느 회차를 이미 다뤘는지는 예약 파일에
남긴다(handled_occurrence). 예전엔 메모리에만 있어서, 보낸 직후 앱이 다시 켜지면(업데이트·
충돌·Windows 재시작) 유예 3분 안에 **같은 글을 한 번 더 보냈고**, 3분 뒤에 켜지면 보낸 것을
"놓쳤습니다"로 덮었다. 보내기 **전에** 남기므로, 남기지 못하면 보내지 않는다(두 번보다 안 보내는
쪽이 안전하다). 만들거나 시각을 바꾸기 전의 회차는 놓친 것이 아니다(armed_at).
"""

from __future__ import annotations

import json
import os
import threading
import time
import uuid
from datetime import datetime, timedelta
from typing import Any, Callable, Dict, List, Optional


class PromptScheduleError(Exception):
    def __init__(self, code: str, message: str, http_status: int = 400):
        super().__init__(message)
        self.code = code
        self.message = message
        self.http_status = http_status


# 보낼 수 있는 예약의 개수. 이 기능은 사람이 손으로 몇 개 만드는 자리다 - 수십 개가
# 쌓이면 어느 것이 언제 나가는지 사용자가 못 따라간다.
MAX_SCHEDULES = 20

# 한 번에 보낼 프롬프트의 최대 길이(글자 수).
#
# 이 글은 **클립보드에 담아 붙여넣는 방식**으로 들어간다. 예전 한도는 4,000자였는데,
# "사람이 한 번에 보낼 만한 크기"를 기준으로 잡은 것이었다. 그런데 AI에게 이어서 시킬
# 일을 적다 보면 그보다 훨씬 길어진다 - 지금까지의 맥락, 파일 내용, 규칙을 같이 넣으면
# 수만 자가 쉽게 된다. 거기서 잘리면 AI는 **잘린 줄도 모르고** 반쪽짜리 지시를 받는다.
#
# 붙여넣기는 글이 길어져도 한 번에 끝나므로(한 글자씩 치는 것이 아니다) 길이 자체가
# 위험을 키우지는 않는다. 한도를 두는 이유는 실수로 파일 하나를 통째로 넣는 것을
# 막기 위한 것이므로, 넉넉하게 잡는다.
MAX_PROMPT_TEXT = 100_000

# 제 시각에서 이만큼 안쪽일 때만 보낸다. 앱이 꺼져 있다가 한참 뒤에 켜졌을 때
# 지나간 예약이 뒤늦게 나가는 것을 막는다(위 설명 참고).
GRACE_SECONDS = 180.0
# 이미 다룬 회차가 지금보다 이만큼 안쪽 뒤에 있으면 시계가 뒤로 간 것으로 본다(가을 서머타임 1시간·시각 맞추기).
# 이보다 멀면 한때 미래로 잘못 맞춰졌던 시계의 기록이라 믿지 않는다(_handled_before).
CLOCK_BACK_TOLERANCE = timedelta(hours=26)

# 예약을 확인하는 주기. 초 단위 정확도가 필요한 기능이 아니라(한도 리셋은 분 단위다)
# 촘촘히 돌 이유가 없다.
TICK_SECONDS = 5.0

KINDS = ("prompt", "prime")
# 어떻게 보내나: window = 창에 붙여넣기, 나머지 = 창 없이 터미널 AI로(화면이 잠겨 있어도 된다).
TERMINAL_VIAS = ("claude_cli", "codex_cli")
# 터미널 예약이 사용 한도에 걸리면(시계가 조금 어긋나 리셋 전에 보냈다 등) 그 밤을 버리지 않고 기다렸다 다시 보낸다.
# 풀리는 시각을 알면 그때(+1분), 모르면 15분마다 - 모두 합쳐 4번까지, 6시간 안에서만.
QUOTA_RETRY_ROUNDS = 4
QUOTA_RETRY_EVERY = 15 * 60.0
QUOTA_RETRY_MAX_WAIT = 6 * 3600.0
QUOTA_RETRY_SLACK = 60.0
VIAS = ("window",) + TERMINAL_VIAS
REPEATS = ("daily", "once")

# 한도 미리 켜기에 쓸 기본 문구. **일을 시키지 않는 말이어야 한다** - 시계만 돌리는 것이
# 목적인데 여기에 작업을 적으면 사람이 안 보는 사이에 그 작업이 돌아간다.
DEFAULT_PRIME_TEXT = "안녕"

# 보낸 뒤 사용자의 클립보드를 되돌리기까지 기다리는 시간. 글이 길면 붙여넣기가 늦게 끝난다.
CLIPBOARD_RESTORE_SECONDS = 3.0


def _clean(value: Any, limit: int = 200) -> str:
    return str(value or "").strip()[:limit]


class PromptScheduleStore:
    """예약 목록(파일) + 지금까지 무엇이 나갔는지(같은 파일)."""

    def __init__(self, path: str):
        # 파일은 **첫 예약을 만들 때** 생긴다. 이 기능을 안 쓰는 사용자의 폴더에 빈 파일이
        # 생기지 않게 한다(agent_metrics·agent_run_approvals와 같은 약속).
        self.path = os.path.abspath(path)
        self._lock = threading.RLock()
        self._cache: Optional[List[Dict[str, Any]]] = None

    # ── 파일 ──────────────────────────────────────────────────────────
    def _load_unlocked(self) -> List[Dict[str, Any]]:
        if self._cache is not None:
            return self._cache
        try:
            with open(self.path, "r", encoding="utf-8") as handle:
                payload = json.load(handle)
        except FileNotFoundError:
            self._cache = []
            return self._cache
        except (OSError, ValueError) as exc:
            raise PromptScheduleError(
                "schedule_store_read_failed",
                f"예약 목록을 읽을 수 없습니다: {exc}") from exc
        raw = payload.get("schedules") if isinstance(payload, dict) else None
        # 담긴 것 하나하나까지 본다. 한 줄이 망가졌다고 나머지 예약까지 잃으면 안 된다
        # (복구 방법 저장소·매크로 카탈로그에서 같은 일을 겪었다).
        self._cache = [item for item in (raw or []) if isinstance(item, dict)]
        return self._cache

    def _save_unlocked(self, schedules: List[Dict[str, Any]]):
        folder = os.path.dirname(self.path)
        if folder:
            os.makedirs(folder, exist_ok=True)
        tmp = self.path + ".tmp"
        try:
            with open(tmp, "w", encoding="utf-8") as handle:
                json.dump({"version": 1, "schedules": schedules}, handle,
                          ensure_ascii=False, indent=2)
                # 디스크에 밀어 넣은 뒤에 바꿔치기한다(tests/test_atomic_write_durability.py).
                handle.flush()
                os.fsync(handle.fileno())
            os.replace(tmp, self.path)
        except BaseException:
            try:
                if os.path.exists(tmp):
                    os.remove(tmp)
            except OSError:
                pass
            raise
        self._cache = schedules

    # ── 목록 다루기 ────────────────────────────────────────────────────
    def list(self) -> List[Dict[str, Any]]:
        with self._lock:
            return [dict(item) for item in self._load_unlocked()]

    @staticmethod
    def _validate(payload: Dict[str, Any]) -> Dict[str, Any]:
        kind = str(payload.get("kind") or "prompt")
        if kind not in KINDS:
            raise PromptScheduleError(
                "invalid_kind", "예약 종류는 prompt 또는 prime이어야 합니다.")
        repeat = str(payload.get("repeat") or "daily")
        if repeat not in REPEATS:
            raise PromptScheduleError(
                "invalid_repeat", "반복은 daily 또는 once여야 합니다.")

        clock = _clean(payload.get("time"), 8)
        parts = clock.split(":")
        try:
            hour, minute = int(parts[0]), int(parts[1])
            if not (0 <= hour <= 23 and 0 <= minute <= 59) or len(parts) > 2:
                raise ValueError
        except (ValueError, IndexError):
            raise PromptScheduleError(
                "invalid_time", "전송 시각은 HH:MM 형식이어야 합니다(예: 00:03).") from None

        date = _clean(payload.get("date"), 10)
        if repeat == "once":
            try:
                datetime.strptime(date, "%Y-%m-%d")
            except ValueError:
                raise PromptScheduleError(
                    "invalid_date",
                    "한 번만 전송할 때는 날짜가 YYYY-MM-DD 형식이어야 합니다.") from None

        via = str(payload.get("via") or "window")
        if via not in VIAS:
            raise PromptScheduleError("invalid_via", "전송 방법은 창 또는 터미널 AI여야 합니다.")
        folder = _clean(payload.get("folder"), 400)
        # 일을 이어 시킬 때만 폴더가 필요하다(그 폴더의 가장 최근 대화를 잇는다). 한도 켜기는 빈 임시 폴더에서 돈다.
        if via != "window" and kind == "prompt":
            if not folder:
                raise PromptScheduleError("folder_required", "이어갈 대화가 있는 작업 폴더를 입력해야 합니다.")
            if not os.path.isdir(folder):
                raise PromptScheduleError("folder_missing", f"작업 폴더를 찾지 못했습니다: {folder}")

        window_title = _clean(payload.get("window_title"))
        if not window_title and via == "window":
            raise PromptScheduleError(
                "window_required",
                "글을 입력할 창을 선택해야 합니다. 열린 창 목록에서 선택하면 제목이 채워집니다.")

        text = str(payload.get("text") or "").strip()
        if not text:
            text = DEFAULT_PRIME_TEXT if kind == "prime" else ""
        if not text:
            raise PromptScheduleError(
                "text_required", "전송 내용을 입력해야 합니다.")
        if len(text) > MAX_PROMPT_TEXT:
            raise PromptScheduleError(
                "text_too_long",
                f"전송 내용은 {MAX_PROMPT_TEXT:,}자까지입니다(지금 {len(text):,}자).")

        return {
            "name": _clean(payload.get("name"), 60) or (
                "한도 미리 시작" if kind == "prime" else "프롬프트 전송"),
            "kind": kind,
            "enabled": payload.get("enabled") is None or bool(payload["enabled"]),
            "time": f"{hour:02d}:{minute:02d}",
            "repeat": repeat,
            "date": date,
            "window_title": window_title,
            "process_name": _clean(payload.get("process_name"), 120),
            "text": text,
            "via": via,
            "folder": folder,
            # 폴더 안 파일 고치기는 사람이 켜야만 한다(사람이 없는 동안 도는 일이다).
            "allow_edits": bool(payload.get("allow_edits")) and via != "window" and kind == "prompt",
        }

    def create(self, payload: Dict[str, Any]) -> Dict[str, Any]:
        entry = self._validate(payload)
        with self._lock:
            schedules = list(self._load_unlocked())
            if len(schedules) >= MAX_SCHEDULES:
                raise PromptScheduleError(
                    "too_many_schedules",
                    f"예약은 {MAX_SCHEDULES}개까지 만들 수 있습니다.", 429)
            entry.update({
                "id": uuid.uuid4().hex,
                "created_at": time.time(),
                "last_fired_at": None,
                "last_result": None,
                "last_detail": "",
                "armed_at": time.time(),          # 이보다 앞선 회차는 놓친 것이 아니다
                "handled_occurrence": None,       # 이미 다룬 회차(보냈거나 놓쳤거나) - 다시 켜도 두 번 안 보낸다
            })
            schedules.append(entry)
            self._save_unlocked(schedules)
        return dict(entry)

    def update(self, schedule_id: str, payload: Dict[str, Any]) -> Dict[str, Any]:
        entry = self._validate(payload)
        if payload.get("enabled") is None:
            entry.pop("enabled")            # 수정이 켜짐을 말하지 않았으면 그대로 둔다 - 꺼 둔 예약을 고쳤더니 켜졌다(2026-12-31)
        with self._lock:
            schedules = list(self._load_unlocked())
            for index, item in enumerate(schedules):
                if item.get("id") == schedule_id:
                    merged = dict(item)
                    merged.update(entry)
                    if any(item.get(key) != merged.get(key) for key in ("time", "repeat", "date", "enabled")):
                        # 언제 나갈지를 바꿨다 - 바꾸기 전의 회차를 "놓쳤습니다"로 말하지 않는다.
                        merged["armed_at"] = time.time()
                    schedules[index] = merged
                    self._save_unlocked(schedules)
                    return dict(merged)
        raise PromptScheduleError("schedule_not_found", "예약을 찾을 수 없습니다.", 404)

    def set_enabled(self, schedule_id: str, enabled: bool) -> Dict[str, Any]:
        """목록의 켜기·끄기. 다른 칸은 검사하지 않는다 - 작업 폴더가 없어진 예약도 끌 수 있어야 한다."""
        fields: Dict[str, Any] = {"enabled": bool(enabled)}
        if enabled:
            fields["armed_at"] = time.time()    # 꺼 둔 사이 지난 회차는 놓친 것이 아니다
        saved = self._merge(schedule_id, fields)
        if saved is None:
            raise PromptScheduleError("schedule_not_found", "예약을 찾을 수 없습니다.", 404)
        return saved

    def delete(self, schedule_id: str) -> int:
        with self._lock:
            schedules = list(self._load_unlocked())
            남길것 = [item for item in schedules if item.get("id") != schedule_id]
            if len(남길것) == len(schedules):
                raise PromptScheduleError("schedule_not_found", "예약을 찾을 수 없습니다.", 404)
            self._save_unlocked(남길것)
            return len(schedules) - len(남길것)

    def note_result(self, schedule_id: str, result: str, detail: str = "",
                    occurrence: Optional[str] = None):
        """무엇이 나갔고 무엇이 안 나갔는지 남긴다. **안 나간 이유가 특히 중요하다** -
        조용히 건너뛰면 사용자는 기능이 도는 줄 알고 아침에 빈손으로 돌아온다."""
        fields = {"last_fired_at": time.time(), "last_result": result, "last_detail": _clean(detail, 300)}
        if occurrence is not None:
            fields["handled_occurrence"] = occurrence
        return self._merge(schedule_id, fields)

    def mark_handled(self, schedule_id: str, occurrence: str):
        """이 회차를 다뤘다고 **보내기 전에** 남긴다. 저장하지 못하면 예외가 난다 - 부르는 쪽은 보내지 않는다."""
        if self._merge(schedule_id, {"handled_occurrence": occurrence}) is None:
            raise PromptScheduleError("schedule_not_found", "예약을 찾을 수 없습니다.", 404)

    def _merge(self, schedule_id: str, fields: Dict[str, Any]):
        with self._lock:
            schedules = list(self._load_unlocked())
            for index, item in enumerate(schedules):
                if item.get("id") == schedule_id:
                    merged = dict(item)
                    merged.update(fields)
                    schedules[index] = merged
                    self._save_unlocked(schedules)
                    return dict(merged)
        return None


def occurrence_for(schedule: Dict[str, Any], now: datetime) -> Optional[datetime]:
    """이 예약이 **오늘(또는 지정한 날) 몇 시에** 나가기로 되어 있는지.

    daily는 `now`의 날짜에 붙여 계산하므로 날이 바뀌면 저절로 다시 선다.
    한 번만 보내는 예약은 적어둔 날짜 그대로다."""
    clock = str(schedule.get("time") or "")
    try:
        hour, minute = (int(part) for part in clock.split(":")[:2])
    except (ValueError, IndexError):
        return None
    if not (0 <= hour <= 23 and 0 <= minute <= 59):
        return None
    if str(schedule.get("repeat") or "daily") == "daily":
        return now.replace(hour=hour, minute=minute, second=0, microsecond=0)
    try:
        day = datetime.strptime(str(schedule.get("date") or ""), "%Y-%m-%d")
    except ValueError:
        return None
    return day.replace(hour=hour, minute=minute, second=0, microsecond=0)


def due_occurrence(schedule: Dict[str, Any], now: datetime) -> Optional[datetime]:
    """지금까지 온 회차 중 **가장 최근 것**(아직 한 번도 안 왔으면 None).

    매일 예약은 오늘 시각이 아직 안 왔으면 어제 회차를 돌려준다. 예전엔 오늘 것만 봐서, 23:59 예약이
    바빠서 미뤄진 채 자정을 넘으면 **말없이 사라졌고**('3분 안에 끝나면 보냅니다'라고 해 놓고),
    23:58 예약을 앱이 꺼져 놓친 것도 00시가 지나면 기록되지 않았다."""
    target = occurrence_for(schedule, now)
    if target is None:
        return None
    if target <= now:
        return target
    if str(schedule.get("repeat") or "daily") == "daily":
        return target - timedelta(days=1)
    return None


def _dst_gap_seconds(naive_dt: datetime) -> float:
    """봄 서머타임으로 없는 시각이면 건너뛴 길이(초). 엔진 시간 조건과 같은 판정(macro_core._dst_gap_seconds)을 쓴다."""
    try:
        from macro_core import _dst_gap_seconds as gap
        return gap(naive_dt)
    except Exception:
        return 0


def _handled_before(schedule: Dict[str, Any], target: datetime, key: str,
                    now: Optional[datetime] = None) -> bool:
    """이 회차를 (지난번 켜졌을 때라도) 이미 다뤘는가."""
    handled = schedule.get("handled_occurrence")
    if handled == key:
        return True
    if "handled_occurrence" in schedule:
        # 시계가 뒤로 간 때(가을 서머타임의 두 번째 01:30·손으로 되돌림): 오늘 회차를 다룬 뒤 벽시계가 그 앞으로 돌아가면
        # 어제 회차가 '가장 최근'으로 보인다. 예전엔 글자가 다르다고 놓침으로 적으며 기록을 어제로 되돌려, 다시 온 같은
        # 시각에 같은 글이 두 번 나갔다(r22 실측). 이미 다룬 회차보다 앞선 회차는 다룬 것이다. 다만 다룬 회차가 지금보다
        # 하루 넘게 뒤면(시계가 한때 미래로 잘못 맞춰졌던 기록) 믿지 않는다 - 그 날까지 예약이 말없이 멈추지 않게.
        try:
            done = datetime.fromisoformat(str(handled))
        except ValueError:
            return False
        return target <= done and (now is None or done <= now + CLOCK_BACK_TOLERANCE)
    # 이 칸이 생기기 전에 만든 예약: 그 회차 뒤에 결과를 남겼으면 다룬 것이다.
    fired = schedule.get("last_fired_at")
    return (isinstance(fired, (int, float)) and schedule.get("last_result") in ("sent", "failed", "missed")
            and fired >= target.timestamp())


def _armed_after(schedule: Dict[str, Any], target: datetime, now: datetime) -> bool:
    """이 회차가 예약을 만들거나 시각을 바꾸기 **전**이었는가 - 그러면 놓친 것이 아니다.
    시계가 거꾸로 간 것처럼 보이면(armed_at이 지금보다 뒤) 믿지 않는다."""
    armed = schedule.get("armed_at") or schedule.get("created_at")
    if not isinstance(armed, (int, float)) or armed > now.timestamp():
        return False
    return target.timestamp() < armed


def _how_late(seconds: float) -> str:
    minutes = int(seconds // 60)
    return f"{minutes // 60}시간 {minutes % 60}분" if minutes >= 120 else f"{minutes}분"


def next_run_at(schedule: Dict[str, Any], now: datetime) -> Optional[datetime]:
    """다음에 나갈 시각. 화면이 "3시간 12분 뒤"를 보여주려고 쓴다."""
    target = occurrence_for(schedule, now)
    if target is None:
        return None
    if target >= now:
        return target
    if str(schedule.get("repeat") or "daily") == "daily":
        return target + timedelta(days=1)
    return None            # 한 번만 보내는 예약은 지나가면 끝이다


class PromptScheduler:
    """예약을 지켜보다 때가 되면 보낸다. 앱이 켜져 있는 동안만 산다."""

    def __init__(
        self, store: PromptScheduleStore, *,
        sender: Optional[Callable[..., Dict[str, Any]]] = None,
        busy_callback: Optional[Callable[[], Optional[str]]] = None,
        release_callback: Optional[Callable[[], None]] = None,
        status_callback: Optional[Callable[[str], None]] = None,
        now_callback: Optional[Callable[[], datetime]] = None,
        terminal_sender: Optional[Callable[..., str]] = None,
    ):
        self.store = store
        # 창 없이 보내기: (예약, 작업) → 결과 글. 실패하면 예외. 시간이 오래 걸려 따로 돈다.
        self.terminal_sender = terminal_sender
        self._running: Dict[str, Any] = {}      # 예약 id -> 돌고 있는 작업
        # 보내는 일은 **갈아끼울 수 있게** 둔다. 시험이 진짜 키보드를 두드리면 안 된다.
        self.sender = sender or send_to_window
        self.busy_callback = busy_callback
        # busy_callback이 '비어 있다'고 답하면서 입력을 잡아 둘 수 있다(서버: 시작 잠금 안에서 확인하고 잡는다).
        # 보내기가 끝나면 - 실패해도 - 이것으로 놓는다(라운드 9).
        self.release_callback = release_callback
        self.status_callback = status_callback
        self.now = now_callback or datetime.now
        self._lock = threading.RLock()
        self._handled: Dict[str, str] = {}      # 예약 id -> 이미 처리한 시각(isoformat)
        self._busy_noted: Dict[str, str] = {}   # 예약 id -> 바빠서 미룬 회차(같은 말을 되풀이하지 않게)
        self._missed_running: Dict[str, str] = {}   # 예약 id -> 이전 실행이 도는 동안 놓친 회차의 기록(끝난 결과가 덮지 않게)
        self._busy_reason: Dict[str, str] = {}  # 예약 id -> 마지막으로 바빴던 까닭(유예가 끝나 못 보냈을 때 기록에 남긴다)
        self._send_lock = threading.Lock()      # 예약과 '지금 보내기'가 같은 순간 겹쳐 치지 않게
        self._thread: Optional[threading.Thread] = None
        self._stop = threading.Event()

    # ── 도는 부분 ──────────────────────────────────────────────────────
    def start(self):
        with self._lock:
            if self._thread and self._thread.is_alive():
                return
            self._stop.clear()
            self._thread = threading.Thread(
                target=self._loop, daemon=True, name="ornel-prompt-scheduler")
            self._thread.start()

    def stop(self):
        self._stop.set()
        for schedule_id in self.running_ids():
            self.cancel(schedule_id)

    def running_ids(self) -> List[str]:
        with self._lock:
            return list(self._running)

    def cancel(self, schedule_id: str) -> bool:
        """터미널로 돌고 있는 일을 끝낸다(사람이 없을 때 돌던 일을 멈출 수 있어야 한다)."""
        with self._lock:
            job = self._running.get(schedule_id)
        if job is None:
            return False
        job.kill()
        return True

    # 켜 둔 예약이 이 시간 안에 있으면 PC가 잠들지 않게 한다(자는 동안 보내려는 기능인데 PC가 같이 잤다).
    KEEP_AWAKE_WITHIN_SECONDS = 12 * 3600

    def _loop(self):
        awake = False
        try:
            while not self._stop.is_set():
                try:
                    self.tick()
                except Exception as exc:
                    # 한 번의 실수로 예약 전체가 죽으면 안 된다. 다음 차례에 다시 본다.
                    self._say(f"⏰ 예약을 확인하다 문제가 생겼습니다: {exc}")
                awake = self._hold_awake(awake)
                self._stop.wait(TICK_SECONDS)
        finally:
            if awake:
                self._set_awake(False)

    def _hold_awake(self, awake: bool) -> bool:
        """가까운 예약이 있으면 절전 막기를 걸고, 없으면 거둔다(이 스레드에 묶인 요청). 화면은 켜 두지 않는다."""
        try:
            now = self.now()
            soon = any(
                (when := next_run_at(s, now)) is not None
                and 0 <= (when - now).total_seconds() <= self.KEEP_AWAKE_WITHIN_SECONDS
                for s in self.store.list() if s.get("enabled", True))
        except Exception:
            soon = False
        if soon != awake:
            self._set_awake(soon)
        return soon

    @staticmethod
    def _set_awake(on: bool):
        try:
            import window_utils
            if on:
                window_utils.keep_awake(display=False)
            else:
                window_utils.allow_sleep()
        except Exception:
            pass

    def _say(self, message: str):
        if self.status_callback:
            try:
                self.status_callback(message)
            except Exception:
                pass

    # ── 판단과 실행 ────────────────────────────────────────────────────
    def tick(self) -> List[Dict[str, Any]]:
        """지금 나가야 할 예약을 보낸다. 보낸(또는 못 보낸) 결과 목록을 돌려준다."""
        now = self.now()
        결과 = []
        for schedule in self.store.list():
            if not schedule.get("enabled", True):
                continue
            target = due_occurrence(schedule, now)
            if target is None:
                continue                      # 아직 때가 아니다
            key = target.isoformat()
            schedule_id = str(schedule.get("id") or "")
            if self._handled.get(schedule_id) == key or _handled_before(schedule, target, key, now):
                continue
            늦은정도 = (now - target).total_seconds()
            self._handled[schedule_id] = key
            if 늦은정도 > GRACE_SECONDS:
                gap = _dst_gap_seconds(target)
                if gap and 늦은정도 <= gap + GRACE_SECONDS:
                    # 봄 서머타임: 02:00~03:00이 없는 날의 '02:30'. 시계가 뛰어넘은 바로 뒤를 제 시각으로 본다 - 예전엔
                    # '30분 지나서 확인했습니다 (앱이 꺼져 있었거나…)'로 놓쳤다(r22). 엔진 시간 조건과 같은 규칙.
                    늦은정도 -= gap
                    if self._busy_noted.get(schedule_id) != key:
                        self._say(f"⏰ '{schedule.get('name')}' 예약 시각({schedule.get('time')})은 오늘 서머타임 전환으로 "
                                  "없는 시각이라 지금 전송합니다.")
            if 늦은정도 > GRACE_SECONDS:
                busy_for_key = self._busy_noted.pop(schedule_id, None) == key
                busy_reason = self._busy_reason.pop(schedule_id, "")
                if busy_for_key:
                    # 앱은 켜져 있었고 제 시각에 알았다 - 유예 시간 내내 다른 일이 입력을 쓰고 있었을 뿐이다. 예전엔 아래의
                    # '앱이 꺼져 있었거나 PC가 절전 모드였을 수 있습니다'로 덮여, 진짜 까닭(매크로 실행 중 등)이 사라졌다(r20).
                    # 까닭은 서버의 거절 문구 그대로라 '…먼저 끝내세요.'처럼 마침표로 끝나는 말이 온다 - 괄호 안에 넣는다.
                    why = busy_reason.strip().rstrip(".。 ") or "다른 일이 키보드를 사용하고 있었습니다"
                    missed = _could_not_send(schedule.get("time"), why)
                    self.store.note_result(schedule_id, "missed", missed, occurrence=key)
                    if schedule_id in self.running_ids():
                        self._missed_running[schedule_id] = missed
                    self._say(f"⏰ '{schedule.get('name')}'을(를) 전송하지 않았습니다 — {GRACE_SECONDS / 60:.0f}분 동안 "
                              f"전송할 수 없었습니다(이유: {why}).")
                    결과.append({"id": schedule_id, "result": "missed"})
                    continue
                if _armed_after(schedule, target, now):
                    # 만들거나 시각을 바꾸기 전의 회차다 - 놓친 것이 아니다. 다시 켜도 묻지 않게 남기기만 한다.
                    self.store.mark_handled(schedule_id, key)
                    continue
                # **한참 지난 것은 보내지 않는다.** 다만 놓쳤다는 것은 남긴다 - 조용히
                # 넘어가면 사용자는 나간 줄 알고 아침에 빈손으로 돌아온다.
                self.store.note_result(
                    schedule_id, "missed",
                    f"{schedule.get('time')} 예약을 {_how_late(늦은정도)} 지나서 확인했습니다"
                    f" (앱이 꺼져 있었거나 PC가 절전 모드였을 수 있습니다).", occurrence=key)
                self._say(f"⏰ '{schedule.get('name')}' 예약을 놓쳤습니다"
                          f" — 제 시각에서 {GRACE_SECONDS / 60:.0f}분이 지나 전송하지 않았습니다.")
                결과.append({"id": schedule_id, "result": "missed"})
                continue
            if self._busy_noted.get(schedule_id) != key and _armed_after(schedule, target, now):
                # 이미 지난 시각으로 만들거나 시각을 바꾼 예약 - 3분 안이어도 이번 회차는 보내지 않는다(도움말 '다음 회차부터').
                # 예전엔 유예 안쪽 길이 이것을 안 봐서, 00:04에 00:03 예약을 만들면 바로 사용자가 앞에 둔 창에 글을 쳤다.
                self.store.mark_handled(schedule_id, key)
                continue
            outcome = self.fire(schedule, quiet=self._busy_noted.get(schedule_id) == key, occurrence=key)
            if outcome.get("result") == "skipped_running" and self._busy_noted.get(schedule_id) != key:
                # 이전 실행('지금 바로 전송' 포함)이 아직 도는 중이다. 예전엔 이 회차가 기록도 안내도 없이 사라졌다.
                self._say(f"⏰ '{schedule.get('name')}'을(를) 아직 전송하지 못했습니다 — 이전 실행이 아직 끝나지 않았습니다. "
                          f"{GRACE_SECONDS / 60:.0f}분 안에 끝나면 그때 전송합니다.")
            if outcome.get("result") in ("skipped_busy", "skipped_running"):
                # **바쁘면 유예 시간 안에서 다시 해 본다.** 예전엔 한 번 건너뛰고 끝이라, 밤에 AI 실행이 그 AI의 답을
                # 기다리며 '실행 중'으로 남아 있으면 "이어서 해줘"가 못 나가고 아침까지 서로 기다렸다.
                self._handled.pop(schedule_id, None)
                self._busy_noted[schedule_id] = key
                self._busy_reason[schedule_id] = str(outcome.get("detail") or "")
            else:
                self._busy_noted.pop(schedule_id, None)
                self._busy_reason.pop(schedule_id, None)
            결과.append(outcome)
        return 결과

    def fire(self, schedule: Dict[str, Any], quiet: bool = False,
             occurrence: Optional[str] = None) -> Dict[str, Any]:
        """예약 하나를 실제로 보낸다. 지금 눌러보는 "지금 보내기"도 같은 길을 쓴다 -
        시험해 본 것과 새벽에 나가는 것이 다르면 시험한 의미가 없다.

        occurrence(정한 회차)가 있으면 **보내기 전에** 그 회차를 다뤘다고 파일에 남긴다."""
        if not self._send_lock.acquire(blocking=False):
            return {"id": str(schedule.get("id") or ""), "result": "skipped_busy",
                    "detail": "다른 예약을 전송하는 중입니다."}
        try:
            return self._fire_locked(schedule, quiet, occurrence)
        finally:
            self._send_lock.release()

    def _fire_locked(self, schedule: Dict[str, Any], quiet: bool,
                     occurrence: Optional[str]) -> Dict[str, Any]:
        schedule_id = str(schedule.get("id") or "")
        이름 = schedule.get("name") or "예약"

        # 터미널로 보내면 키보드를 안 쓴다 - 매크로가 도는 중이어도, 화면이 잠겨 있어도 된다.
        if (schedule.get("via") or "window") != "window":
            return self._fire_terminal(schedule, 이름, occurrence)

        막는것 = self.busy_callback() if self.busy_callback else None
        if 막는것:
            if not quiet:                   # 다시 해 볼 때마다 같은 말을 되풀이하지 않는다
                self.store.note_result(schedule_id, "skipped_busy", str(막는것))
                self._say(f"⏰ '{이름}'을(를) 아직 전송하지 못했습니다 — {막는것}. "
                          f"{GRACE_SECONDS / 60:.0f}분 안에 끝나면 그때 전송합니다.")
            return {"id": schedule_id, "result": "skipped_busy", "detail": str(막는것)}
        try:
            return self._send_claimed(schedule, schedule_id, 이름, occurrence)
        finally:
            if self.release_callback:
                try:
                    self.release_callback()
                except Exception:
                    pass

    def _claim_occurrence(self, schedule_id: str, 이름: str, occurrence: Optional[str],
                          running: Optional[str] = None) -> Optional[Dict[str, Any]]:
        """보내기 전에 이 회차를 다뤘다고 파일에 남긴다. 못 남기면 '못 보냄' 결과를 돌려준다 - 부르는 쪽은 보내지 않는다.
        **창으로 보내는 길과 터미널로 보내는 길이 모두 여기를 거친다** - 터미널 길만 빠져 있어, 보낸 직후 앱을 다시 켜면
        같은 글이 또 나갔다(2026-12-31). '지금 바로 전송'(occurrence=None)은 회차가 아니라 남기지 않는다.

        running(터미널 길): 목록에 보일 '실행 중' 글. 회차와 **한 번에** 저장한다 - 따로 저장하다 둘째만 실패하면
        보내지 않았는데 목록에는 어제의 '전송됨'이 그대로 남았다."""
        if occurrence is None and running is None:
            return None
        try:
            if running is None:
                self.store.mark_handled(schedule_id, occurrence)
            elif self.store.note_result(schedule_id, "running", running, occurrence=occurrence) is None:
                raise PromptScheduleError("schedule_not_found", "예약을 찾을 수 없습니다.", 404)
        except Exception as exc:
            # 남기지 못한 채 보내면, 다시 켰을 때 같은 글이 또 나갈 수 있다 - 안 보낸다.
            self._say(f"⏰ '{이름}'을(를) 전송하지 않았습니다 — 전송한 기록을 저장할 수 없습니다: {exc}")
            return {"id": schedule_id, "result": "failed", "detail": f"전송한 기록을 저장할 수 없습니다: {exc}"}
        return None

    def _send_claimed(self, schedule: Dict[str, Any], schedule_id: str, 이름: str,
                      occurrence: Optional[str]) -> Dict[str, Any]:
        failed = self._claim_occurrence(schedule_id, 이름, occurrence)
        if failed:
            return failed

        try:
            결과 = self.sender(
                window_title=schedule.get("window_title") or "",
                process_name=schedule.get("process_name") or "",
                text=schedule.get("text") or "")
        except Exception as exc:
            self.store.note_result(schedule_id, "failed", f"{type(exc).__name__}: {exc}")
            self._say(f"⏰ '{이름}'을(를) 전송하지 못했습니다: {exc}")
            return {"id": schedule_id, "result": "failed", "detail": str(exc)}

        상태 = "sent" if 결과.get("sent") else "failed"
        상세 = str(결과.get("detail") or "")
        self.store.note_result(schedule_id, 상태, 상세)
        self._say(f"⏰ '{이름}'을(를) 전송했습니다." if 상태 == "sent"
                  else f"⏰ '{이름}'을(를) 전송하지 못했습니다 — {상세}")
        return {"id": schedule_id, "result": 상태, "detail": 상세}

    def _fire_terminal(self, schedule: Dict[str, Any], 이름: str,
                       occurrence: Optional[str]) -> Dict[str, Any]:
        """터미널 AI로 보낸다. 일이 몇 시간 걸릴 수 있어 따로 돌리고 바로 돌아온다."""
        from .headless_judge import _Job

        schedule_id = str(schedule.get("id") or "")
        if not self.terminal_sender:
            detail = "터미널로 전송하는 기능이 연결되지 않았습니다."
            self.store.note_result(schedule_id, "failed", detail)
            return {"id": schedule_id, "result": "failed", "detail": detail}
        job = _Job()
        with self._lock:
            if schedule_id in self._running:
                return {"id": schedule_id, "result": "skipped_running", "detail": "이전 실행이 아직 실행 중입니다."}
            self._running[schedule_id] = job
            self._missed_running.pop(schedule_id, None)
        try:
            failed = self._claim_occurrence(schedule_id, 이름, occurrence,
                                            running="전송했습니다. 끝나면 결과가 여기에 보입니다.")
        except Exception:
            with self._lock:                # 시작하지 못했는데 '실행 중'으로 남으면 다음 회차도 못 나간다
                self._running.pop(schedule_id, None)
            raise
        if failed:
            with self._lock:
                self._running.pop(schedule_id, None)
            return failed
        threading.Thread(target=self._terminal_work, args=(schedule, job, occurrence), daemon=True,
                         name="ornel-prompt-terminal").start()
        return {"id": schedule_id, "result": "running", "detail": "전송했습니다. 끝나면 결과가 목록에 보입니다."}

    @staticmethod
    def _quota_wait(exc: Exception, rounds: int) -> Optional[float]:
        return _quota_wait_seconds(exc, rounds, time.time())

    def _wait_for_quota(self, schedule: Dict[str, Any], job: Any, seconds: float,
                        occurrence: Optional[str]):
        """한도가 풀릴 때까지 기다린다. → (다시 보낼 예약, None) 또는 (None, 보내지 않는 이유).

        기다리는 동안 예약을 삭제하거나 끄거나 고치면 **그때의 예약을 따른다.** 예전엔 처음 읽은 내용을 들고 기다려,
        꺼 둔 예약이 몇 시간 뒤 고치기 전 내용으로 전송됐다."""
        until = time.time() + seconds
        while True:
            if job.cancelled.wait(max(0.0, min(until - time.time(), TICK_SECONDS))):
                return None, "한도를 기다리다 정지했습니다."
            current = next((item for item in self.store.list() if item.get("id") == schedule.get("id")), None)
            if current is None:
                return None, "한도를 기다리는 동안 예약을 삭제해 전송하지 않았습니다."
            if schedule.get("enabled", True) and not current.get("enabled", True):
                return None, "한도를 기다리는 동안 예약을 꺼서 전송하지 않았습니다."
            if occurrence is not None:
                target = datetime.fromisoformat(occurrence)
                if occurrence_for(current, target) != target:
                    return None, "한도를 기다리는 동안 전송 시각을 변경해 전송하지 않았습니다. 변경한 시각에 전송합니다."
            if time.time() >= until:
                return current, None

    def _send_to_window_later(self, schedule: Dict[str, Any], job: Any, occurrence: Optional[str]):
        """한도를 기다리는 동안 전송 방법을 창으로 바꾼 예약. 키보드를 쓸 수 없으면 예약과 같은 시간(3분) 안에서 다시 해 본다."""
        began = time.time()
        while True:
            outcome = self.fire(schedule, quiet=True)
            result, detail = str(outcome.get("result")), str(outcome.get("detail") or "")
            if result not in ("skipped_busy", "skipped_running"):
                return result, detail
            left = GRACE_SECONDS - (time.time() - began)
            if left <= 0:
                return "missed", _could_not_send(datetime.fromtimestamp(began).strftime("%H:%M"), detail.rstrip(".。 "))
            fresh, stopped = self._wait_for_quota(schedule, job, min(left, TICK_SECONDS), occurrence)
            if stopped:
                return "cancelled", stopped
            schedule = fresh

    def _terminal_work(self, schedule: Dict[str, Any], job: Any, occurrence: Optional[str] = None):
        schedule_id = str(schedule.get("id") or "")
        이름 = schedule.get("name") or "예약"
        self._set_awake(True)          # 자는 동안 시킨 일인데 PC가 같이 자면 안 된다(이 스레드에 묶인 요청)
        rounds = 0
        state, detail = "failed", "예상하지 못한 이유로 끝났습니다."
        try:
            while True:
                if (schedule.get("via") or "window") == "window":
                    state, detail = self._send_to_window_later(schedule, job, occurrence)
                    break
                try:
                    state, detail = "sent", str(self.terminal_sender(schedule, job) or "")
                    break
                except Exception as exc:
                    if job.cancelled.is_set():
                        state, detail = "cancelled", "도중에 정지했습니다."
                        break
                    state, detail = "failed", str(getattr(exc, "message", "") or exc)
                    wait = self._quota_wait(exc, rounds)
                    if wait is None:
                        break
                    rounds += 1
                    again = datetime.fromtimestamp(time.time() + wait).strftime("%H:%M")
                    self.store.note_result(schedule_id, "waiting", f"사용 한도가 아직 안 풀렸습니다. {again}에 다시 전송합니다.")
                    self._say(f"⏰ '{이름}' — 사용 한도가 아직 안 풀려 {again}에 다시 전송합니다.")
                    fresh, stopped = self._wait_for_quota(schedule, job, wait, occurrence)
                    if stopped:
                        state, detail = "cancelled", stopped
                        break
                    schedule = fresh
        finally:
            # 결과를 먼저 적고 '도는 중'에서 뺀다 - 거꾸로면 그 사이 새로 시작한 차례의 '도는 중'을 옛 결과가 덮는다.
            missed = self._missed_running.pop(schedule_id, None)
            try:
                if missed:
                    self.store.note_result(schedule_id, "missed", f"{missed} 이전 실행 결과: {detail}")
                else:
                    self.store.note_result(schedule_id, state, detail)
            finally:
                with self._lock:
                    self._running.pop(schedule_id, None)
                self._set_awake(False)
        self._say({"sent": f"⏰ '{이름}'을(를) 완료했습니다.", "cancelled": f"⏰ '{이름}'을(를) 정지했습니다."}.get(
            state, f"⏰ '{이름}'을(를) 완료하지 못했습니다 — {detail}"))


def _could_not_send(since: Any, why: str) -> str:
    return (f"{since}부터 {GRACE_SECONDS / 60:.0f}분 동안 전송할 수 없어 전송하지 않았습니다"
            f" (이유: {why}).")


def _quota_wait_seconds(exc: Exception, rounds: int, now: float) -> Optional[float]:
    """사용 한도에 걸린 실패면 다시 보낼 때까지의 초, 아니면 None. QuotaError만 reset_at을 가진다."""
    if not hasattr(exc, "reset_at") or rounds >= QUOTA_RETRY_ROUNDS:
        return None
    reset = getattr(exc, "reset_at", None)
    if reset:
        if reset - now > QUOTA_RETRY_MAX_WAIT:
            return None         # 며칠 뒤에 풀리는 한도(주간 한도 등) - 15분마다 다시 물어도 소용없다
        return max(reset - now, 0) + QUOTA_RETRY_SLACK    # 이미 지났으면(시계 차이) 곧 다시
    return QUOTA_RETRY_EVERY


def _restore_clipboard_later(engine, saved: Optional[str], own_sequence: Any):
    """보낸 뒤 사용자의 글자를 되돌린다 - 그사이 누가 새로 복사했으면 건드리지 않는다(매크로 붙여넣기와 같은 규칙).
    Ctrl+V를 대상 프로그램이 읽을 틈을 두고 되돌린다."""
    if saved is None or own_sequence is None:
        return

    def restore():
        try:
            if engine._clipboard_sequence() == own_sequence:
                engine._set_clipboard_text(saved, private=True)
        except Exception:
            pass

    timer = threading.Timer(CLIPBOARD_RESTORE_SECONDS, restore)
    timer.daemon = True
    timer.start()


def matching_windows(window_title: str, process_name: str = ""):
    """이 예약이 글을 보낼 창 후보 - 보내기(send_to_window)와 화면의 '지금 맞는 창'이 **같은 규칙**을 쓴다(제목 일부·대소문자 무시,
    '메모장|Notepad'처럼 후보 이어 적기, 프로그램 이름은 적었을 때만, Ornel 자신은 뺀다). 보내지 않고 미리 확인할 길이
    없었다(2026-11-23 처음 쓰는 사람 시험 15차 a)."""
    import window_utils
    if not (window_title or "").strip():
        return []
    return window_utils.find_windows(window_title, process_name or None, exclude_pid=os.getpid())


def send_to_window(*, window_title: str, process_name: str = "",
                   text: str = "") -> Dict[str, Any]:
    """창을 앞으로 가져와 글을 붙여넣고 Enter를 친다.

    **어긋나면 아무것도 치지 않는다**(모듈 설명의 안전장치 목록 참고). 특히 창을 앞으로
    가져온 뒤에도 *정말 그 창이 맨 앞인지* 다시 확인한다 - Windows가 포커스를 막는 것은
    정상적인 실패이고, 그걸 못 본 채 타이핑하면 사용자가 쓰던 창에 프롬프트가 꽂힌다.
    """
    import keyboard
    import window_utils
    from macro_core import MacroEngine

    if not window_utils.screen_usable():
        return {"sent": False,
                "detail": "PC 화면이 잠겨 있어 창에 입력할 수 없습니다. 잠그지 않은 채로 두어야 합니다."}
    맞는창 = matching_windows(window_title, process_name)
    if not 맞는창:
        return {"sent": False,
                "detail": f"'{window_title}' 창을 찾지 못했습니다. 그 프로그램이 켜져 있는지 확인하세요."}
    if len(맞는창) > 1:
        # 어느 쪽인지 모르는 채로 쏘지 않는다. 터미널이 둘이면 엉뚱한 쪽에서 명령이 돈다.
        제목들 = ", ".join(f"\"{w['title']}\"" for w in 맞는창[:3])
        return {"sent": False,
                "detail": f"조건에 맞는 창이 {len(맞는창)}개입니다({제목들}). "
                          f"창 제목을 더 자세히 입력해 하나만 남기세요."}

    hwnd = 맞는창[0]["hwnd"]
    if window_utils.is_minimized(hwnd):
        window_utils.restore_window(hwnd)
    if not window_utils.focus_window(hwnd):
        return {"sent": False,
                "detail": "Windows가 창을 앞으로 가져오는 것을 차단했습니다"
                          " (그 순간 사용자가 다른 창을 사용하고 있으면 일어납니다)."}
    # 포커스는 비동기로 옮겨간다. 옮겨갔는지 **확인하고** 친다.
    for _ in range(20):
        if window_utils.foreground_window() == hwnd:
            break
        time.sleep(0.05)
    else:
        return {"sent": False,
                "detail": "창을 앞으로 가져왔지만 맨 앞이 되지 않았습니다. 아무것도 입력하지 않았습니다."}

    saved = None
    try:
        if MacroEngine._clipboard_has_text():
            saved = MacroEngine._get_clipboard_text()
    except Exception:
        saved = None          # 못 읽으면 되돌리지 않을 뿐 보내는 일은 막지 않는다
    # private: 프롬프트가 Windows 클립보드 기록에 쌓이지 않게 한다.
    own_sequence = MacroEngine._set_clipboard_text(text, private=True)
    try:
        # 맨 앞을 확인한 뒤로 사람이 다른 창을 눌렀을 수 있다 - 치기 직전마다 다시 본다.
        if window_utils.foreground_window() != hwnd:
            return {"sent": False, "detail": "전송하기 직전에 다른 창이 맨 앞에 표시됐습니다. 아무것도 입력하지 않았습니다."}
        keyboard.press_and_release("ctrl+v")
        time.sleep(0.15)      # 붙여넣기가 창에 반영될 틈
        if window_utils.foreground_window() != hwnd:
            return {"sent": False, "detail": "붙여넣은 뒤 다른 창이 맨 앞에 표시됐습니다. Enter를 누르지 않았으니 대상 창의 입력란을 확인하세요."}
        keyboard.press_and_release("enter")
    finally:
        _restore_clipboard_later(MacroEngine, saved, own_sequence)
    return {"sent": True, "detail": f"\"{맞는창[0]['title']}\" 창에 전송했습니다."}
