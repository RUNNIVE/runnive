# SPDX-FileCopyrightText: 2026 ORNel
# SPDX-License-Identifier: GPL-3.0-only
"""저장소 — `ORNEL_DATA_DIR/computer_use/`.

| 파일 | 내용 |
|---|---|
| index.json | 기록 목록(시각·개수·앱 표시 이름·출처 위치·상태). provider에서 온 글은 없다 |
| cursors.json | 파일마다 어디까지 읽었나(크기·수정시각·파일 ID·앞부분 해시·바이트 위치) |
| records/<id>.json | 사용자 덮개(이름·숨김·열어 봄) + 센 CU 호출 번호 + 관련 줄 바이트 구간(숫자만) |
| tombstones.json | Ornel 쪽에서 지운 기록 |
| settings.json | 켜짐·provider별 켬·기간 |

index·cursors는 원본에서 다시 만들 수 있으므로 깨지면 버리고 다시 스캔한다. records는 사용자 입력이 섞여 있어
깨지면 버리지 않고 `.broken`으로 남긴다. 모든 쓰기는 임시 파일 → fsync → os.replace(tests/test_atomic_write_durability.py).
"""

from __future__ import annotations

import json
import os
import re
import tempfile
import threading
import time
from typing import Any, Dict, Optional

SCHEMA = 1
DEFAULT_SETTINGS = {"schema": SCHEMA, "enabled": False, "providers": {"claude_code": True, "codex": True, "antigravity": True},
                    "range_days": 30}
_RECORD_ID = re.compile(r"^[0-9a-f]{16}$")


class CUStore:
    def __init__(self, root: str):
        self.root = os.path.abspath(root)
        self.lock = threading.RLock()
        self.rebuilt = False          # index/cursors가 깨져 버리고 다시 시작했나(화면 알림용)

    # ---------------------------------------------------------------- 경로·쓰기
    def _path(self, name: str) -> str:
        return os.path.join(self.root, name)

    def record_path(self, record_id: str) -> str:
        if not _RECORD_ID.fullmatch(str(record_id)):
            raise ValueError("기록 ID가 올바르지 않습니다")
        return os.path.join(self.root, "records", record_id + ".json")

    @staticmethod
    def _atomic_write(path: str, data: Any):
        os.makedirs(os.path.dirname(path), exist_ok=True)
        text = json.dumps(data, ensure_ascii=False, separators=(",", ":"))
        fd, tmp = tempfile.mkstemp(prefix="_cu_", suffix=".tmp", dir=os.path.dirname(path))
        try:
            with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as handle:
                handle.write(text)
                handle.flush()
                os.fsync(handle.fileno())
            os.replace(tmp, path)
            tmp = None
        finally:
            if tmp and os.path.exists(tmp):
                os.remove(tmp)

    def _read(self, path: str, default, *, rebuildable: bool):
        try:
            with open(path, encoding="utf-8") as handle:
                data = json.load(handle)
            if isinstance(data, dict) and data.get("schema", SCHEMA) == SCHEMA:
                return data
            raise ValueError("schema")
        except FileNotFoundError:
            return default()
        except (OSError, ValueError):
            if rebuildable:
                self.rebuilt = True
                return default()
            broken = path + ".broken"
            try:
                os.replace(path, broken)
            except OSError:
                pass
            return default()

    # ---------------------------------------------------------------- 읽기·쓰기
    def load_index(self) -> Dict[str, Any]:
        return self._read(self._path("index.json"), lambda: {"schema": SCHEMA, "records": {}}, rebuildable=True)

    def save_index(self, data: Dict[str, Any]):
        self._atomic_write(self._path("index.json"), dict(data, schema=SCHEMA))

    def load_cursors(self) -> Dict[str, Any]:
        return self._read(self._path("cursors.json"), lambda: {"schema": SCHEMA, "files": {}}, rebuildable=True)

    def save_cursors(self, data: Dict[str, Any]):
        self._atomic_write(self._path("cursors.json"), dict(data, schema=SCHEMA))

    def load_record(self, record_id: str) -> Dict[str, Any]:
        return self._read(self.record_path(record_id),
                          lambda: {"schema": SCHEMA, "overlay": {}, "seen_cu_ids": {}, "islands": {}, "pending": []},
                          rebuildable=False)

    def save_record(self, record_id: str, data: Dict[str, Any]):
        self._atomic_write(self.record_path(record_id), dict(data, schema=SCHEMA))

    def load_tombstones(self) -> Dict[str, Any]:
        return self._read(self._path("tombstones.json"), lambda: {"schema": SCHEMA, "records": {}}, rebuildable=False)

    def add_tombstone(self, record_id: str):
        with self.lock:
            data = self.load_tombstones()
            data["records"][record_id] = time.time()
            self._atomic_write(self._path("tombstones.json"), data)

    def remove_tombstone(self, record_id: str):
        with self.lock:
            data = self.load_tombstones()
            data["records"].pop(record_id, None)
            self._atomic_write(self._path("tombstones.json"), data)

    def load_settings(self) -> Dict[str, Any]:
        data = self._read(self._path("settings.json"), lambda: json.loads(json.dumps(DEFAULT_SETTINGS)),
                          rebuildable=True)
        merged = json.loads(json.dumps(DEFAULT_SETTINGS))
        merged.update({k: v for k, v in data.items() if k in merged})
        merged["providers"] = dict(DEFAULT_SETTINGS["providers"], **(data.get("providers") or {}))
        if data.get("enabled") and "antigravity" not in (data.get("providers") or {}):
            # 찾기를 켤 때 본 안내에는 Antigravity가 없었다 - 묻지 않고 새 폴더를 읽지 않는다(설정에서 켤 수 있다).
            merged["providers"]["antigravity"] = False
        return merged

    def save_settings(self, data: Dict[str, Any]):
        self._atomic_write(self._path("settings.json"), dict(data, schema=SCHEMA))

    def remove_record_file(self, record_id: str):
        try:
            os.remove(self.record_path(record_id))
        except FileNotFoundError:
            pass

    def exists(self) -> bool:
        return os.path.isdir(self.root)
