# SPDX-FileCopyrightText: 2026 ORNel
# SPDX-License-Identifier: GPL-3.0-only
"""액션마다 실제로 걸린 시간의 평균(2026-12-27). 화면의 '소요 시간'이 쓴다(frontend/action_time.js).

클릭·드래그처럼 설정으로 정해지는 시간은 재지 않는다. AI에게 일 시키기·화면 인식 클릭·명령 실행처럼 실행해 봐야 아는 것만 잰다.
저장하는 것은 액션 번호, 설정이 바뀌었는지 보는 지문, 횟수, 평균뿐이다 - 이름·글·경로는 넣지 않는다.
액션을 고치면 지문이 달라져 옛 평균은 쓰지 않는다. 액션 번호는 매크로마다 처음부터 매겨 서로 겹치므로
번호와 지문을 함께 열쇠로 쓴다 - 번호만 쓰던 때는 다른 매크로를 돌리면 앞 매크로의 평균이 사라졌다(2026-12-31)."""
import hashlib
import json
import math
import os
import threading
import time

FIXED_TYPES = frozenset(("single", "right", "middle", "scroll_up", "scroll_down", "key_down", "drag"))
KEEP = 2000                     # 액션 몇 개까지 기억할지(오래된 것부터 버린다)
RECENT = 5                      # 최근 몇 번의 실행을 반영한 평균인지
SAVE_AFTER = 2.0                # 실행 중에 쓸 때마다 파일을 쓰지 않고 모아서 쓴다
_RECORDED_WAITS = ("intervals", "interval_units")      # 녹화 안의 대기 - 액션 뒤의 대기(interval)와 달리 잰 시간에 들어 있다
_SIDE_KEYS = ("name", "memo", "id", "irreversible", "loops")


def is_measured(action):
    kind = (action or {}).get("type")
    if kind in ("multi", "record"):
        return bool(action.get("click_snaps") or action.get("verify_clicks"))
    return bool(kind) and kind not in FIXED_TYPES


def signature(action):
    body = {k: v for k, v in action.items()
            if k not in _SIDE_KEYS
            and (k in _RECORDED_WAITS or not k.startswith(("interval", "loop_", "seq", "_", "retry_")))}
    text = json.dumps(body, ensure_ascii=False, sort_keys=True, default=str)
    return hashlib.sha256(text.encode("utf-8", "replace")).hexdigest()[:16]


def _key(aid, sig):
    return f"{aid}:{sig}"


class ActionTimes:
    def __init__(self, data_dir):
        self.path = os.path.join(data_dir, "action_times.json") if data_dir else None
        self._lock = threading.Lock()
        self._timer = None
        self._items = {}
        try:
            with open(self.path, encoding="utf-8") as f:
                rows = list(json.load(f).items())
        except (OSError, ValueError, TypeError, AttributeError, RecursionError):
            rows = []           # 없거나 깨졌으면 빈 상태로 시작한다 - 다시 재면 된다
        for aid, row in rows:   # 한 줄이 깨졌다고 나머지까지 버리지 않는다
            try:
                item = {"sig": str(row["sig"]), "n": max(1, int(row["n"])), "avg": float(row["avg"]), "at": float(row.get("at") or 0)}
            except (ValueError, TypeError, KeyError, AttributeError, OverflowError):
                continue
            if math.isfinite(item["avg"]) and item["avg"] >= 0 and math.isfinite(item["at"]):
                sig = item["sig"]
                self._items[aid if aid.endswith(":" + sig) else _key(aid, sig)] = item      # 예전 파일은 번호만 열쇠였다

    def note(self, action, seconds):
        aid = (action or {}).get("id")
        if not aid or not is_measured(action) or not math.isfinite(seconds) or seconds < 0:
            return
        sig = signature(action)
        key = _key(aid, sig)
        with self._lock:
            row = self._items.pop(key, None) or {"sig": sig, "n": 0, "avg": 0.0}
            row["n"] += 1
            row["avg"] += (seconds - row["avg"]) / min(row["n"], RECENT)
            row["at"] = time.time()
            self._items[key] = row          # 맨 뒤로 - 고치기 전 지문·지운 액션은 앞에서부터 KEEP을 넘으면 버린다
            while len(self._items) > KEEP:
                self._items.pop(next(iter(self._items)))
            if self.path and self._timer is None:
                self._timer = threading.Timer(SAVE_AFTER, self.flush)
                self._timer.daemon = True
                self._timer.start()

    def summary(self, actions):
        """지금 매크로의 액션 중 잰 적이 있고 그 뒤로 고치지 않은 것: {액션 번호: {"avg", "n"}}."""
        with self._lock:
            known = {key.rpartition(":")[0] for key in self._items}     # 잰 적 있는 번호만 지문을 낸다(화면을 고칠 때마다 불린다)
        keys = {aid: _key(aid, signature(action)) for aid, action in actions.items() if aid in known}
        with self._lock:
            rows = {aid: dict(self._items[key]) for aid, key in keys.items() if key in self._items}
        return {aid: {"avg": round(row["avg"], 2), "n": row["n"]} for aid, row in rows.items()}

    def flush(self):
        with self._lock:
            self._timer = None
            body = json.dumps(self._items, ensure_ascii=False)
        try:
            temp = self.path + ".tmp"
            with open(temp, "w", encoding="utf-8") as f:
                f.write(body)
                f.flush()
                os.fsync(f.fileno())        # 전원이 끊겨도 빈 파일이 남지 않게
            os.replace(temp, self.path)
        except OSError:
            pass                # 못 써도 실행은 그대로다 - 다음에 다시 잰다
