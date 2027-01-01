# SPDX-FileCopyrightText: 2026 ORNel
# SPDX-License-Identifier: GPL-3.0-only
"""매크로가 바뀌기 **직전** 모습을 파일로 남겨두고, 한 번 눌러 되돌린다.

이미 있는 되돌리기(undo_stack)와 다른 물건이다. 그건 메모리에 있어서 앱을 끄면
사라지고, 누가 바꿨는지도 모른다. 여기 남는 것은:

    versions/<매크로이름>/
      index.json      ← 언제, 누가, 무엇 때문에
      0007.ams        ← 그때의 파일 내용 그대로

**Git이 아니다.** diff도, 분기도, 병합도 없다. 파일을 통째로 복사해 둘 뿐이다.
자동화 하나짜리 파일에 그 이상이 필요했던 적이 없고, 복잡해지면 정작 급할 때
못 쓴다.

핵심 규칙 두 개:

1. **덮어쓰기 직전에 남긴다.** 저장이 끝난 뒤가 아니라 전이다. 그래야 "방금 뭘
   덮어썼는지"가 항상 남는다.
2. **복원도 하나의 변경이다.** 되돌리기 전에 지금 상태를 먼저 남긴다. 그래서
   잘못 되돌려도 다시 돌아올 수 있다 - 복원이 마지막 문이면 아무도 못 누른다.

다음 작업(AI 수리)이 여기에 붙는다. AI가 수정안을 적용하기 직전에
`snapshot(..., author="AI")`만 부르면 되돌릴 자리가 생긴다.
"""

import gzip
import hashlib
import json
import os
import window_utils
import re
import shutil
import tempfile
import threading
import time
from typing import Any, Dict, List, Optional

# 매크로 하나당 보관 개수. 넘으면 오래된 것부터 지운다. 자동 저장이 자주 도는
# 환경에서 상한이 없으면 조용히 쌓이기만 한다.
MAX_VERSIONS = 30

INDEX_NAME = "index.json"
_UNSAFE = re.compile(r'[<>:"/\\|?*\x00-\x1f]')


class VersionError(Exception):
    def __init__(self, code: str, message: str, http_status: int = 400):
        super().__init__(message)
        self.code = code
        self.message = message
        self.http_status = http_status


def _legacy_safe_key(workflow_id: str) -> str:
    cleaned = _UNSAFE.sub("_", str(workflow_id or "")).strip().strip(". ")
    return cleaned[:80] or "_"


def _safe_key(workflow_id: str) -> str:
    """파일 이름을 충돌하지 않는 짧은 폴더 이름으로 바꾼다."""
    raw = str(workflow_id or "")
    cleaned = _UNSAFE.sub("_", raw).strip().strip(". ") or "_"
    # Ornel is a Windows app: Work.ams and work.ams identify the same save file. The version
    # directory must follow that identity or history appears to vanish when callers change case.
    canonical = raw.casefold()
    digest = hashlib.sha256(canonical.encode("utf-8")).hexdigest()[:12]
    return f"{cleaned.casefold()[:67]}_{digest}"


class VersionStore:
    def __init__(self, root: str):
        # 폴더는 **첫 버전이 생길 때** 만든다. 매크로를 한 번도 안 고친 사용자의
        # 데이터 폴더에 빈 폴더가 생기지 않게(agent_metrics와 같은 이유).
        self.root = os.path.abspath(root)
        self._lock = threading.RLock()

    # ── 내부 ────────────────────────────────────────────────────────────
    def _dir(self, workflow_id: str) -> str:
        folder = os.path.join(self.root, _safe_key(workflow_id))
        legacy_folder = os.path.join(self.root, _legacy_safe_key(workflow_id))
        # 예전 버전은 긴 이름의 앞 80자만 썼다. 새 충돌 방지 키로 처음 접근할 때
        # 기존 기록을 옮겨, 업데이트 뒤에 버전 목록이 갑자기 사라지지 않게 한다.
        if folder != legacy_folder and not os.path.exists(folder) and os.path.isdir(legacy_folder):
            try:
                os.replace(legacy_folder, folder)
            except OSError:
                # 기록 이동 실패가 매크로 저장 자체를 막아서는 안 된다. 호출자는
                # 새 폴더를 사용하고, 기존 폴더는 수동 복구할 수 있게 그대로 둔다.
                pass
        return folder

    def _index_path(self, workflow_id: str) -> str:
        return os.path.join(self._dir(workflow_id), INDEX_NAME)

    def _load_index(self, workflow_id: str) -> List[Dict[str, Any]]:
        path = self._index_path(workflow_id)
        if not os.path.isfile(path):
            return []
        try:
            with open(path, "r", encoding="utf-8") as handle:
                payload = json.load(handle)
        except (OSError, ValueError) as exc:
            raise VersionError("version_index_unreadable",
                               f"버전 기록을 읽을 수 없습니다: {exc}") from exc
        entries = payload.get("versions") if isinstance(payload, dict) else payload
        if not isinstance(entries, list):
            raise VersionError(
                "version_index_unreadable",
                "버전 기록 형식이 올바르지 않습니다: versions 배열이 필요합니다.",
            )
        previous_seq = 0
        for index, entry in enumerate(entries):
            seq = entry.get("seq") if isinstance(entry, dict) else None
            version_id = str(entry.get("id") or "") if isinstance(entry, dict) else ""
            extension = entry.get("ext", ".ams") if isinstance(entry, dict) else None
            if (
                not isinstance(entry, dict)
                or not isinstance(seq, int)
                or isinstance(seq, bool)
                or seq < 1
                or version_id != f"{seq:04d}"
                or extension not in {".ams", ".json"}
                or seq <= previous_seq
            ):
                raise VersionError(
                    "version_index_unreadable",
                    f"버전 기록 {index + 1}번 항목의 id/seq/ext 또는 순서가 올바르지 않습니다.",
                )
            previous_seq = seq
        return entries

    def _save_index(self, workflow_id: str, entries: List[Dict[str, Any]]):
        folder = self._dir(workflow_id)
        os.makedirs(folder, exist_ok=True)
        _atomic_write(self._index_path(workflow_id),
                      json.dumps({"version": 1, "versions": entries},
                                 ensure_ascii=False, indent=2, default=str) + "\n")

    # ── 바깥에서 쓰는 것 ─────────────────────────────────────────────────
    def snapshot(self, workflow_id: str, *, path: Optional[str] = None,
                 text: Optional[str] = None, author: str = "사용자",
                 note: str = "") -> Optional[Dict[str, Any]]:
        with self._lock:
            return self._snapshot_unlocked(
                workflow_id, path=path, text=text, author=author, note=note)

    def _snapshot_unlocked(self, workflow_id: str, *, path: Optional[str] = None,
                           text: Optional[str] = None, author: str = "사용자",
                           note: str = "") -> Optional[Dict[str, Any]]:
        """지금 내용을 한 벌 남긴다. 남길 것이 없으면 None.

        `path`를 주면 그 파일을 읽어서 남기고(= 덮어쓰기 직전 호출), `text`를 주면
        그 문자열을 남긴다. 파일이 아직 없으면(새로 만드는 중이면) 남길 이전 상태가
        없으므로 조용히 None을 돌려준다 - 그건 오류가 아니다.

        **버전을 못 남긴다고 저장을 실패시키지 않는다.** 사용자가 방금 한 편집을
        지키는 것이 기록보다 먼저다. 그래서 부르는 쪽에서 예외를 삼킨다.
        """
        if text is None:
            if not path or not os.path.isfile(path):
                return None
            try:
                with open(path, "r", encoding="utf-8-sig") as handle:      # 메모장이 붙이는 BOM은 남기지 않는다
                    text = handle.read()
            except OSError as exc:
                raise VersionError("version_source_unreadable",
                                   f"이전 내용을 읽을 수 없습니다: {exc}") from exc
        if not str(text).strip():
            return None

        entries = self._load_index(workflow_id)
        # 직전 버전과 내용이 같으면 남기지 않는다. 자동 저장이 반복되면 똑같은
        # 사본만 서른 개가 쌓여서, 정작 되돌리고 싶은 지점이 밀려나 사라진다.
        if entries:
            try:
                if self.read(workflow_id, entries[-1]["id"]) == text:
                    return None
            except VersionError:
                pass

        ext = os.path.splitext(path or "")[1].lower() or ".ams"
        if ext not in (".ams", ".json"):
            ext = ".ams"
        seq = (entries[-1]["seq"] + 1) if entries else 1
        version_id = f"{seq:04d}"
        folder = self._dir(workflow_id)
        os.makedirs(folder, exist_ok=True)
        # 압축해 둔다(4차 점검 G5) - 5,000단계 매크로 하나의 버전 30벌이 190MB였다. 옛 버전(.ams/.json)도 그대로 읽는다.
        _atomic_write_bytes(os.path.join(folder, version_id + ext + ".gz"), gzip.compress(text.encode("utf-8"), 6))

        entry = {
            "id": version_id,
            "seq": seq,
            "ext": ext,
            "at": time.time(),
            "author": str(author or "사용자"),
            "note": str(note or ""),
            "bytes": len(text.encode("utf-8")),
            "lines": text.count("\n") + 1,
            "gz": True,
        }
        entries.append(entry)
        removed = entries[:-MAX_VERSIONS]
        kept = entries[-MAX_VERSIONS:]
        try:
            self._save_index(workflow_id, kept)
        except Exception:
            # 새 인덱스가 확정되지 않았으면 기존 index가 가리키는 파일은 하나도
            # 건드리지 않는다. 방금 만든 미등록 파일만 best-effort로 정리한다.
            try:
                os.remove(os.path.join(folder, version_id + ext))
            except OSError:
                pass
            raise
        # 인덱스가 새 목록을 가리킨 뒤에만 상한 밖 파일을 지운다. 삭제 실패는
        # 읽기 계약을 깨지 않고 디스크에 고립 파일 하나를 남기는 쪽이 더 안전하다.
        for old in removed:
            try:
                os.remove(os.path.join(
                    self._dir(workflow_id), old["id"] + old.get("ext", ".ams") + (".gz" if old.get("gz") else "")))
            except OSError:
                pass
        return entry

    def list(self, workflow_id: str) -> List[Dict[str, Any]]:
        """최신이 위로 오게. 사람이 찾는 것은 대개 방금 것이다."""
        with self._lock:
            return list(reversed(self._load_index(workflow_id)))

    def read(self, workflow_id: str, version_id: str) -> str:
        with self._lock:
            return self._read_unlocked(workflow_id, version_id)

    def _read_unlocked(self, workflow_id: str, version_id: str) -> str:
        entry = next((e for e in self._load_index(workflow_id)
                      if e.get("id") == str(version_id)), None)
        if entry is None:
            raise VersionError("version_not_found", f"버전을 찾을 수 없습니다: {version_id}", 404)
        path = os.path.join(self._dir(workflow_id), entry["id"] + entry.get("ext", ".ams"))
        try:
            if entry.get("gz"):
                with open(path + ".gz", "rb") as handle:
                    return gzip.decompress(handle.read()).decode("utf-8")
            with open(path, "r", encoding="utf-8") as handle:
                return handle.read()
        except OSError as exc:
            raise VersionError("version_unreadable",
                               f"버전 파일을 읽을 수 없습니다: {exc}", 404) from exc

    def entry(self, workflow_id: str, version_id: str) -> Dict[str, Any]:
        with self._lock:
            entry = next((e for e in self._load_index(workflow_id)
                          if e.get("id") == str(version_id)), None)
        if entry is None:
            raise VersionError("version_not_found", f"버전을 찾을 수 없습니다: {version_id}", 404)
        return entry

    def count(self, workflow_id: str) -> int:
        with self._lock:
            return len(self._load_index(workflow_id))

    def forget(self, workflow_id: str) -> bool:
        """매크로를 지웠을 때 그 버전들도 함께 정리한다."""
        with self._lock:
            folder = self._dir(workflow_id)
            if not os.path.isdir(folder):
                return False
            try:
                shutil.rmtree(folder)
            except OSError:
                return False
            return not os.path.exists(folder)


def _atomic_write_bytes(path: str, data: bytes):
    """_atomic_write와 같되 바이트로(압축한 버전)."""
    folder = os.path.dirname(path) or "."
    os.makedirs(folder, exist_ok=True)
    handle = tempfile.NamedTemporaryFile(mode="wb", dir=folder, prefix="_version_", suffix=".tmp", delete=False)
    try:
        with handle:
            handle.write(data)
            handle.flush()
            os.fsync(handle.fileno())
        window_utils.retry_locked(os.replace, handle.name, path)
    except Exception:
        try:
            os.remove(handle.name)
        except OSError:
            pass
        raise


def _atomic_write(path: str, text: str):
    """임시 파일에 쓰고 바꿔치기한다. 쓰다 만 파일이 남으면 그 버전은 영영 못 읽는다."""
    folder = os.path.dirname(path) or "."
    os.makedirs(folder, exist_ok=True)
    handle = tempfile.NamedTemporaryFile(
        mode="w", encoding="utf-8", dir=folder, prefix="_version_",
        suffix=".tmp", delete=False)
    try:
        with handle:
            handle.write(text)
            # 위 설명 그대로다. 디스크에 닿기 전에 이름만 바뀌면 전원이 끊겼을 때
            # 비어 있는 '버전'이 남아, 되돌릴 수 있다고 믿은 그 지점을 잃는다.
            handle.flush()
            os.fsync(handle.fileno())
        window_utils.retry_locked(os.replace, handle.name, path)
    except Exception:
        try:
            os.remove(handle.name)
        except OSError:
            pass
        raise
