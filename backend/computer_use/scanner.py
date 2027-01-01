# SPDX-FileCopyrightText: 2026 ORNel
# SPDX-License-Identifier: GPL-3.0-only
"""증분 스캐너 — 원본은 읽기만, 늘어난 부분만, 앱 사용을 방해하지 않게.

- 열기: CreateFileW(FILE_SHARE_READ|WRITE|DELETE). 파이썬 open()은 지우기 공유를 주지 않아서 Ornel이 읽는 동안
  Claude Code의 오래된 기록 정리나 Codex의 보관 이동이 실패한다(실측: WinError 32). 핸들은 파일 하나 읽는 동안만.
- provider 폴더에는 아무것도 만들지 않는다. 클라우드 자리표시 파일은 읽지 않는다(읽으면 내려받기가 시작된다).
- 마지막 줄바꿈까지만 읽고 커서를 그 위치에 둔다(덜 쓰인 줄은 다음 스캔).
- 압축된 기록(.zst)은 디스크에 풀지 않고 메모리에서 흘려 읽는다(zipped.py). 위치는 모두 푼 뒤의 위치다.
- 화면 조작과 명령·파일 변경은 따로 센다. 같은 호출(native_id)은 한 번만 센다(fork 사본·보관 복사본).
"""

from __future__ import annotations

import hashlib
import os
import re
import sys
import time
from typing import Any, Callable, Dict, List, Optional, Tuple

import json

from . import sources as src
from . import antigravity, antigravity_db
from . import zipped
from .store import CUStore

QUIET_SECONDS = 120.0
TICK_BYTES = 64 << 20
TICK_SECONDS = 2.0
HUGE_LINE = 16 << 20
ISLAND_GAP = 64 << 10
READ_CHUNK = 8 << 20          # 한 번에 읽는 양(시험이 작게 바꿔 덩어리 경계를 시험한다)
MIN_CHUNK = 1 << 20
# 스캐너는 그림을 쓰지 않는다. 그림(base64) 글자는 JSON을 풀기 전에 비운다 - 수 MB짜리 결과 줄을 푸는 시간의
# 대부분이 그림 글자다. base64 글자만 든 문자열 값이라 다른 칸의 뜻은 바뀌지 않는다(열기·근거 그림은 원본을 다시 읽는다).
_IMAGE_DATA = re.compile(rb'"data":"[A-Za-z0-9+/=]{1024,}"')
_STRIP_FROM = 64 << 10
_CLOUD_ATTRS = 0x00400000 | 0x00040000 | 0x00001000      # RECALL_ON_DATA_ACCESS | RECALL_ON_OPEN | OFFLINE


def record_id_for(provider: str, session_id: str) -> str:
    return hashlib.sha256(f"{provider}:{session_id}".encode("utf-8")).hexdigest()[:16]


# ---------------------------------------------------------------- 원본을 건드리지 않는 열기
_WIN32 = None


def _win32():
    """CreateFileW·CloseHandle 준비는 한 번만(예전엔 파일을 열 때마다 kernel32를 다시 불러 파일당 몇 ms가 들었다)."""
    global _WIN32
    if _WIN32 is None:
        import ctypes
        from ctypes import wintypes
        k32 = ctypes.WinDLL("kernel32", use_last_error=True)
        create = k32.CreateFileW
        create.restype = wintypes.HANDLE
        create.argtypes = [wintypes.LPCWSTR, wintypes.DWORD, wintypes.DWORD, wintypes.LPVOID,
                           wintypes.DWORD, wintypes.DWORD, wintypes.HANDLE]
        close = k32.CloseHandle
        close.argtypes = [wintypes.HANDLE]
        _WIN32 = (ctypes, create, close, wintypes.HANDLE(-1).value)
    return _WIN32


def open_shared(path: str):
    """읽기 전용 + 읽기·쓰기·지우기 공유. provider가 쓰고·옮기고·지우는 것을 막지 않는다."""
    if sys.platform != "win32":
        return open(path, "rb")
    import msvcrt
    ctypes, create, close, invalid = _win32()
    GENERIC_READ, SHARE_ALL, OPEN_EXISTING, SEQUENTIAL = 0x80000000, 0x7, 3, 0x08000000
    handle = create(path, GENERIC_READ, SHARE_ALL, None, OPEN_EXISTING, SEQUENTIAL, None)
    if handle in (None, invalid):
        raise ctypes.WinError(ctypes.get_last_error())
    try:
        fd = msvcrt.open_osfhandle(handle, os.O_RDONLY | getattr(os, "O_BINARY", 0))
    except OSError:
        close(handle)                # 파일 설명자로 못 바꾸면 핸들이 샌다 - 그러면 provider가 파일을 못 지운다
        raise
    try:
        return os.fdopen(fd, "rb")
    except Exception:
        os.close(fd)
        raise


def open_source(path: str):
    """원본 기록을 여는 **유일한 문**. 압축된 기록이면 푼 내용을 읽는 손잡이를 준다(tests/test_cu_zipped.py가 지킨다)."""
    raw = open_shared(path)
    if not zipped.is_zipped(path):
        return raw
    try:
        return zipped.ZippedReader(raw)
    except BaseException:
        raw.close()
        raise


def subagent_files(main_path: str, session_id: str) -> Dict[str, str]:
    """Claude 하위 AI(Agent) 기록 {부른 호출 ID: 기록 파일}. 실측(2026-12-15): <기록 폴더>/<세션>/subagents/agent-*.jsonl과
    짝 .meta.json의 toolUseId가 부모 기록의 Agent 호출 ID와 같다. 줄의 sessionId는 부모와 같다."""
    folder = os.path.join(os.path.dirname(main_path), str(session_id), "subagents")
    try:
        names = os.listdir(folder)
    except OSError:
        return {}
    found = {}
    for name in names:
        if not (name.startswith("agent-") and name.endswith(".meta.json")):
            continue
        body = os.path.join(folder, name[:-len(".meta.json")] + ".jsonl")
        try:
            with open_source(os.path.join(folder, name)) as handle:
                meta = json.loads(handle.read(1 << 20))
        except (OSError, ValueError):
            continue
        call = meta.get("toolUseId") if isinstance(meta, dict) else None
        if isinstance(call, str) and os.path.isfile(body):
            found[call] = body
    return found


def source_size(path: str) -> int:
    """원본의 크기(압축된 기록이면 푼 크기)."""
    if not zipped.is_zipped(path):
        return os.path.getsize(path)
    with open_shared(path) as raw:
        size = zipped.stated_size(raw)
    if size is None:
        with open_source(path) as handle:
            size = zipped.counted_size(handle)
    return size


def _stat(path: str):
    try:
        st = os.stat(path, follow_symlinks=False)
    except OSError:
        return None
    if os.path.islink(path):
        return None
    return st


def _candidate_lines(source, buf: bytes, start: int = 0, end: int = None):
    """buf[start:end](줄바꿈으로 끝나는 완성된 줄들)에서 prefilter를 통과한 줄들 (시작, 줄바꿈 위치, 줄) - 위치는 buf 기준.
    출처가 빠른 찾기를 주면 그것을, 아니면 줄마다 prefilter를 부른다(두 길의 결과는 같아야 한다 - tests/test_cu_scan_fast.py)."""
    end = len(buf) if end is None else end
    fast = getattr(source, "candidates", None)
    if fast is not None:
        yield from fast(buf, HUGE_LINE, start, end)
        return
    at = start
    for line in buf[start:end].split(b"\n")[:-1]:
        if line and len(line) < HUGE_LINE and source.prefilter(line):
            yield at, at + len(line), line
        at += len(line) + 1


def _head_sha(handle, length: int) -> str:
    """앞부분 length 바이트의 지문. 작은 파일은 덧붙으면 앞 4KB가 늘어나므로, 처음 잰 길이만큼만 비교한다."""
    handle.seek(0)
    return hashlib.sha256(handle.read(length)).hexdigest()[:16]


class Scanner:
    def __init__(self, store: CUStore, *, clock: Callable[[], float] = time.time, env=os.environ,
                 sources_list=None):
        self.store = store
        self.clock = clock
        self.env = env
        self.sources = list(sources_list or src.all_sources())
        self.progress = {"files_done": 0, "files_total": 0, "scanning": False, "last_scan_at": None,
                         "bytes_read": 0, "errors": {}}
        # 한 차례(예산)에 다 못 읽은 압축 기록의 손잡이 하나. 압축은 중간부터 읽을 수 없어서, 닫았다 다시 열면
        # 앞부분을 매번 다시 풀어야 한다(4.7GB 기록이면 차례마다 최대 30초). 지우기 공유로 열어 provider를 막지 않는다.
        self._held: Optional[Tuple[str, list, Any]] = None
        self._steps = None

    def close_held(self):
        self._close_steps()
        held, self._held = self._held, None
        if held:
            held[2].close()

    def _close_steps(self):
        if self._steps:
            self._steps.rows.close()
            self._steps = None

    # ---------------------------------------------------------------- 공개
    def scan(self, *, settings: Dict[str, Any], should_stop: Callable[[], bool] = lambda: False,
             budget_bytes: int = TICK_BYTES, budget_seconds: float = TICK_SECONDS) -> Dict[str, Any]:
        """한 번 훑기. 예산을 다 쓰면 멈추고 커서를 남긴다(다음 호출이 이어 간다). 반환: 이번에 한 일 요약."""
        with self.store.lock:
            index = self.store.load_index()
            cursors = self.store.load_cursors()
            tombs = self.store.load_tombstones()["records"]
            started = time.monotonic()
            budget = {"bytes": budget_bytes, "deadline": started + budget_seconds}
            summary = {"files_read": 0, "bytes_read": 0, "records_touched": set(), "unfinished": False}
            self.progress.update(scanning=True, errors={})
            records_cache: Dict[str, dict] = {}
            enabled = [s for s in self.sources if settings.get("providers", {}).get(s.provider, True)]
            listing = self._list(enabled, settings)
            if self._steps and self._steps.path not in {p for p, _, _ in listing}:
                self._close_steps()
            if self._steps:
                # 다른 대화가 갱신돼 맨 앞으로 와도 큰 DB의 앞부분을 되풀이해 읽지 않는다.
                listing.sort(key=lambda item: item[0] != self._steps.path)
            # 읽기 예산은 목록을 만든 뒤부터 센다. 기록이 많은 PC에서 목록 만들기가 예산을 다 써 버리면 아무것도
            # 읽지 못하고 '덜 끝남'만 돌려줘, 0.5초마다 목록만 다시 만드는 일이 끝없이 이어졌다(2026-12-15 실측).
            budget["deadline"] = time.monotonic() + budget_seconds
            self.progress.update(files_total=len(listing), files_done=0)
            self._handle_moves_and_deletes(listing, cursors, index, records_cache)
            if self._held and self._held[0] not in {path for path, _s, _st in listing}:
                self.close_held()
            for path, source, st in listing:
                if should_stop():
                    summary["unfinished"] = True
                    break
                if budget["bytes"] <= 0 or time.monotonic() > budget["deadline"]:
                    summary["unfinished"] = True
                    break
                try:
                    self._scan_file(path, source, st, cursors, index, tombs, records_cache, budget, summary)
                    if self._steps and self._steps.path == path:
                        break
                except Exception as exc:         # 파일 하나를 못 읽어도 나머지는 읽는다. 못 읽은 파일 수는 화면에 나온다
                    cur = cursors["files"].setdefault(path, {"provider": source.provider})
                    cur.update(state="unreadable", reason=f"read_error:{type(exc).__name__}")
                    cur.setdefault("mtime_ns", st.st_mtime_ns)
                    self.progress["errors"][path] = type(exc).__name__
                self.progress["files_done"] += 1
            self._judge_activity(index, cursors, records_cache)
            self.progress["unreadable"] = sum(cursors["files"].get(p, {}).get("state") == "unreadable"
                                              for p, _, _ in listing)
            for rid, rec in records_cache.items():
                self.store.save_record(rid, rec)
            self.store.save_index(index)
            self.store.save_cursors(cursors)
            self.progress.update(scanning=False, last_scan_at=self.clock())
            summary["records_touched"] = sorted(summary["records_touched"])
            return summary

    # ---------------------------------------------------------------- 파일 고르기
    def _list(self, enabled, settings) -> List[Tuple[str, Any, os.stat_result]]:
        days = settings.get("range_days")
        cutoff = (self.clock() - float(days) * 86400) if days else None
        out = []
        for source in enabled:
            for root in source.roots(self.env):
                if not os.path.isdir(root):
                    continue
                for path in source.list_files(root):
                    st = _stat(path)
                    if st is None:
                        continue
                    wal = _stat(path + "-wal") if source.provider == "antigravity" else None
                    if cutoff is not None and max(st.st_mtime, wal.st_mtime if wal else 0) < cutoff:
                        continue
                    out.append((os.path.abspath(path), source, st))
        out.sort(key=lambda item: -item[2].st_mtime)        # 최근 것부터
        return out

    @staticmethod
    def _file_key(st) -> str:
        return f"{st.st_dev}:{st.st_ino}"

    def _record(self, cache: dict, rid: str) -> dict:
        if rid not in cache:
            cache[rid] = self.store.load_record(rid)
        return cache[rid]

    def _handle_moves_and_deletes(self, listing, cursors, index, cache):
        """사라진 경로: 같은 파일 ID가 다른 경로에 있으면 이동(보관), 없으면 지워짐."""
        present = {path for path, _s, _st in listing}
        by_key = {self._file_key(st): path for path, _s, st in listing}
        # 압축되거나(.jsonl → .jsonl.zst) 다시 풀리면 파일 ID가 바뀐다. 대화마다 파일 이름이 하나뿐이라 이름으로 잇는다 -
        # 잇지 않으면 멀쩡한 기록이 '원본 대화가 지워짐'이 된다.
        by_name = {os.path.basename(zipped.plain_name(path)).lower(): path for path, _s, _st in listing}
        for old_path in list(cursors["files"]):
            if old_path in present:
                continue
            if os.path.exists(old_path):
                continue        # 기간 밖·꺼진 provider - 지운 것이 아니다
            cur = cursors["files"].pop(old_path)
            new_path = by_key.get(cur.get("file_key")) or self._other_form(old_path, by_name)
            if new_path and new_path not in cursors["files"]:
                cursors["files"][new_path] = dict(cur, moved_from=old_path)
                self._rename_source(index, cache, old_path, new_path)
            else:
                self._drop_source(index, cache, old_path)

    @staticmethod
    def _other_form(old_path: str, by_name: Dict[str, str]) -> Optional[str]:
        """같은 대화의 압축된(또는 풀린) 파일. 기간 밖이라 목록에 없어도 제자리에 있으면 찾는다."""
        plain = zipped.plain_name(old_path)
        found = by_name.get(os.path.basename(plain).lower())
        if found and zipped.is_zipped(found) != zipped.is_zipped(old_path):
            return found
        other = plain if zipped.is_zipped(old_path) else plain + zipped.SUFFIX
        return other if os.path.exists(other) else None

    def _rename_source(self, index, cache, old, new):
        for rid, entry in index["records"].items():
            for ref in entry.get("source_refs", []):
                if ref["path"] == old:
                    ref["path"] = new
                    rec = self._record(cache, rid)
                    if old in rec.get("islands", {}):
                        rec["islands"][new] = rec["islands"].pop(old)

    def _drop_source(self, index, cache, old):
        for rid, entry in index["records"].items():
            refs = [r for r in entry.get("source_refs", []) if r["path"] != old]
            if len(refs) != len(entry.get("source_refs", [])):
                entry["source_refs"] = refs
                self._record(cache, rid).get("islands", {}).pop(old, None)
                if not refs:
                    entry.update(readable=False, reason="source_deleted")

    # ---------------------------------------------------------------- 파일 하나
    def _scan_file(self, path, source, st, cursors, index, tombs, cache, budget, summary):
        cur = cursors["files"].get(path)
        key = self._file_key(st)
        if st.st_file_attributes & _CLOUD_ATTRS if hasattr(st, "st_file_attributes") else False:
            if self._steps and self._steps.path == path:
                self._close_steps()
            cursors["files"][path] = {"provider": source.provider, "file_key": key, "size": st.st_size,
                                      "mtime_ns": st.st_mtime_ns, "offset": 0, "state": "unreadable",
                                      "reason": "cloud_only"}
            return
        if source.provider == "antigravity":
            self._scan_steps(path, source, st, cur, cursors, index, tombs, cache, budget, summary)
            return
        if zipped.is_zipped(path):
            self._scan_zipped(path, source, st, key, cur, cursors, index, tombs, cache, budget, summary)
            return
        if cur and not cur.get("work_index"):
            cur = None              # 예전 색인에는 명령·파일 수가 없다
        same = (cur and cur.get("size") == st.st_size and cur.get("mtime_ns") == st.st_mtime_ns
                and cur.get("file_key") == key and cur.get("parser_version") == source.parser_version
                and cur.get("offset", 0) >= st.st_size and cur.get("state") == "ok")
        if same:
            return
        with open_shared(path) as handle:
            head_len = (cur or {}).get("head_len") or min(4096, st.st_size)
            head = _head_sha(handle, min(head_len, st.st_size))
            restart = (not cur or cur.get("head_sha") != head or st.st_size < cur.get("offset", 0)
                       or cur.get("parser_version") != source.parser_version or cur.get("file_key") != key)
            if restart:
                self._forget_file(index, cache, path)
                head_len = min(4096, st.st_size)
                head = _head_sha(handle, head_len)
                cur = self._fresh_cursor(handle, source, key, head, head_len)
            cursors["files"][path] = cur
            if cur.get("state") == "unreadable" and cur.get("reason") == "new_format":
                cur.update(size=st.st_size, mtime_ns=st.st_mtime_ns, offset=st.st_size)
                return
            self._read_lines(handle, path, source, st, cur, index, tombs, cache, budget, summary)

    def _scan_steps(self, path, source, st, cur, cursors, index, tombs, cache, budget, summary):
        signature = antigravity_db.stamp(path)
        if not signature[0]:
            raise FileNotFoundError()
        tag = [list(part) if part else None for part in signature]
        if cur and cur.get("db") == tag and cur.get("parser_version") == source.parser_version and cur.get("complete"):
            return
        mtime = max(t[3] for t in signature if t)
        cur = cursors["files"][path] = dict(provider=source.provider, file_key=self._file_key(st),
                                            db=tag, mtime_ns=mtime, parser_version=source.parser_version)
        if path.lower().endswith(".pb"):
            cur.update(state="unreadable", reason="new_format", complete=True)
            return
        if self._steps and (self._steps.path != path or self._steps.signature != signature):
            self._close_steps()
        if not self._steps:
            self._steps = antigravity_db.Steps(path, signature, scan=True)
        reader = self._steps
        # 페이지를 다룬 뒤 남은 시간에 색인·커서를 저장할 여유를 둔다.
        remaining = max(0, budget["deadline"] - time.monotonic())
        reader.left = budget["bytes"]
        reader.deadline = budget["deadline"] - min(0.1, remaining * 0.1)
        before = reader.used
        summary["files_read"] += 1
        try:
            for row in reader.rows:
                if row is None:
                    summary["unfinished"] = True
                    return
                reader.work_count += int(antigravity.work(row))
        except antigravity_db.Changed:
            self._close_steps()
            summary["unfinished"] = True
            return
        except OSError as exc:
            self._close_steps()
            cur.update(state="unreadable", reason="read_error", complete=exc.args == ("invalid_steps",))
            raise
        finally:
            used = reader.used - before
            budget["bytes"] -= used
            summary["bytes_read"] += used
            self.progress["bytes_read"] += used
        self._close_steps()
        cur.update(state="ok", complete=True)
        session = os.path.splitext(os.path.basename(path))[0]
        rid = record_id_for(source.provider, session)
        if rid in tombs or (not reader.work_count and rid not in index["records"]):
            return
        entry = index["records"].setdefault(rid, self._new_entry(rid, source, session, None, path, session))
        entry.update(work_count=reader.work_count, readable=True, reason=None,
                     source_refs=[{"path": path, "role": "own"}])
        if entry["status"] == "unreadable":
            entry["status"] = "recording"
        summary["records_touched"].add(rid)

    @staticmethod
    def _fresh_cursor(handle, source, key, head, head_len) -> dict:
        cur = {"provider": source.provider, "file_key": key, "offset": 0, "head_sha": head, "head_len": head_len,
               "parser_version": source.parser_version, "identity": None, "sessions": [],
               "state": "ok", "reason": None, "work_index": True}
        if source.reads_identity_from_head:
            handle.seek(0)
            cur["identity"] = source.identify(handle.readline(HUGE_LINE))
            if cur["identity"] is None:
                cur.update(state="unreadable", reason="new_format")
        return cur

    def _scan_zipped(self, path, source, st, key, cur, cursors, index, tombs, cache, budget, summary):
        """압축된 기록 하나. 덧붙지 않는 파일이라 끝까지 한 번 읽으면(complete) 바뀔 때까지 다시 열지 않는다."""
        stamp = [key, st.st_size, st.st_mtime_ns]
        current = bool(cur and cur.get("parser_version") == source.parser_version and cur.get("zip") == stamp
                       and cur.get("head_sha"))
        if current and cur.get("complete"):
            return
        held, self._held = self._held, None
        if held and (held[0] != path or held[1] != stamp or not current):
            held[2].close()
            held = None
        handle = held[2] if held else open_source(path)
        keep = False
        try:
            if not current:
                if cur and "zip" not in cur and self._read_before_zip(path, handle, cur, source, st):
                    cur.update(zip=stamp, complete=True, file_key=key)
                    return
                self._forget_file(index, cache, path)
                head = _head_sha(handle, 4096)
                cur = self._fresh_cursor(handle, source, key, head, 4096)
                cur["zip"] = stamp
                cursors["files"][path] = cur
                if cur["state"] == "unreadable":
                    cur.update(size=0, mtime_ns=st.st_mtime_ns, complete=True)
                    return
            if not handle.advance(cur.get("offset", 0), budget["deadline"]):
                summary["unfinished"] = keep = True
                return
            self._read_lines(handle, path, source, st, cur, index, tombs, cache, budget, summary)
            cur.update(state="ok", reason=None)
            keep = not cur["complete"]
        except zipped.ZippedError:
            # 깨진 파일을 1분마다 다시 풀지 않는다. 파일이 바뀌면(stamp) 다시 읽는다. 첫머리부터 깨졌으면 커서가 없다.
            cur = cursors["files"].setdefault(path, {"provider": source.provider, "offset": 0, "size": 0})
            cur.update(zip=stamp, complete=True, file_key=key, parser_version=source.parser_version,
                       mtime_ns=st.st_mtime_ns, head_sha=cur.get("head_sha") or "unreadable")
            raise
        finally:
            if keep:
                self._held = (path, stamp, handle)
            else:
                handle.close()

    @staticmethod
    def _read_before_zip(path, handle, cur, source, st) -> bool:
        """압축되기 전에 끝까지 읽어 둔 그 파일인가(앞부분·푼 크기·수정 시각이 모두 같음) - 그러면 다시 읽지 않는다."""
        if cur.get("state") != "ok" or cur.get("parser_version") != source.parser_version \
                or not cur.get("head_sha") or cur.get("mtime_ns") != st.st_mtime_ns \
                or cur.get("offset", 0) < cur.get("size", 1):
            return False
        with open_shared(path) as raw:
            if zipped.stated_size(raw) != cur["size"]:
                return False
        return _head_sha(handle, cur.get("head_len") or 4096) == cur["head_sha"]

    def _forget_file(self, index, cache, path):
        """다시 쓰인 파일: 섬과 단독 원본의 작업 수를 다시 만든다. 기존 CU 번호는 그대로 둔다."""
        for rid, entry in index["records"].items():
            if any(r["path"] == path for r in entry.get("source_refs", [])):
                rec = self._record(cache, rid)
                rec.get("islands", {}).pop(path, None)
                if len(entry["source_refs"]) == 1:
                    rec.pop("seen_work_ids", None)
                    entry["work_count"] = 0

    def _read_lines(self, handle, path, source, st, cur, index, tombs, cache, budget, summary):
        """offset부터 완성된 줄만 읽는다. 한 줄이 HUGE_LINE을 넘으면 풀지 않고 다음 줄바꿈까지 건너뛴다
        (Codex 압축 줄은 수 MB다 - 읽는 덩어리보다 긴 줄에서 멈추면 그 파일은 영영 나아가지 못한다)."""
        offset = cur.get("offset", 0)
        handle.seek(offset)
        ended = False
        identity = cur.get("identity")
        own = source.own_session(path, identity)
        islands: Dict[str, List[List[int]]] = {}
        pos = offset                 # 아직 처리하지 않은 첫 바이트의 파일 위치(= carry의 시작)
        carry = b""                  # 앞 덩어리 끝의 덜 끝난 줄
        skipping = False             # 거대한 줄의 나머지를 건너뛰는 중
        pre = cur.setdefault("pre", {})
        # 셀을 넘어 이어지는 판정 상태(Codex: 지금까지 확인한 탭·대상 변수 이름). 이어 읽을 때도 그대로 쓴다.
        js_state = cur.setdefault("js_state", {})

        def take(line, start, end):
            if len(line) > _STRIP_FROM:
                line = _IMAGE_DATA.sub(b'"data":""', line)
            try:
                obj = json.loads(line)
            except ValueError:
                return
            if isinstance(obj, dict):
                facts = source.classify(obj, identity, own, state=js_state)
                if facts:
                    if source.provider == "claude_code" and obj.get("type") == "assistant":
                        # Claude 쪽 어댑터의 기록 분류는 그대로 쓰고 여기서는 개수만 센다.
                        work = {b.get("id") for b in obj["message"]["content"] if isinstance(b, dict)
                                and b.get("type") == "tool_use" and isinstance(b.get("id"), str)
                                and (b.get("name") in ("Write", "Edit", "MultiEdit", "NotebookEdit", "Bash", "PowerShell")
                                     or str(b.get("name")).startswith("mcp__terminal__run"))}
                        for fact in facts:
                            if fact.get("native") in work:
                                fact["work"] = True
                    for fact in facts:
                        if fact.get("work") and not fact.get("native"):
                            fact["native"] = f"work@{start}"
                    self._apply(facts, path, source, identity, own, obj, index, tombs, cache, summary,
                                islands, start, end, pre)

        # 덩어리를 이어 붙이거나 잘라 복사하지 않는다(6.7GB를 두세 번 복사하던 것이 스캔 시간의 큰 몫이었다).
        # 덩어리 경계에 걸친 줄 하나만 이어 붙이고, 나머지는 덩어리 안에서 위치로만 찾는다.
        while budget["bytes"] > 0 and time.monotonic() <= budget["deadline"]:
            chunk = handle.read(min(READ_CHUNK, max(MIN_CHUNK, budget["bytes"])))
            if not chunk:
                ended = True
                break
            budget["bytes"] -= len(chunk)
            summary["bytes_read"] += len(chunk)
            self.progress["bytes_read"] += len(chunk)
            body = 0
            if carry or skipping:
                nl = chunk.find(b"\n")
                if nl < 0:
                    if skipping:
                        pos += len(chunk)
                    else:
                        carry += chunk
                        if len(carry) > HUGE_LINE:
                            skipping, pos, carry = True, pos + len(carry), b""
                    continue
                if skipping:
                    pos += nl + 1
                    skipping = False
                else:
                    line = carry + chunk[:nl]
                    if 0 < len(line) < HUGE_LINE:
                        for s, e, ln in _candidate_lines(source, line + b"\n"):
                            take(ln, pos + s, pos + e + 1)
                    pos += len(line) + 1
                    carry = b""
                body = nl + 1
            last_nl = chunk.rfind(b"\n", body)
            if last_nl < 0:
                carry = chunk[body:]
                if len(carry) > HUGE_LINE:
                    skipping, pos, carry = True, pos + len(carry), b""
                continue
            base = pos - body               # 덩어리 안 위치 i의 파일 위치 = base + i
            for s, e, line in _candidate_lines(source, chunk, body, last_nl + 1):
                take(line, base + s, base + e + 1)
            pos = base + last_nl + 1
            carry = chunk[last_nl + 1:]
            if len(carry) > HUGE_LINE:
                skipping, pos, carry = True, pos + len(carry), b""
        if zipped.is_zipped(path):
            # 크기는 푼 크기다. 끝에 닿기 전에는 모르므로, 다 읽었는지는 끝에 닿았는지로 안다.
            cur.update(offset=pos, size=pos + len(carry), mtime_ns=st.st_mtime_ns, complete=ended)
            if not ended:
                handle.unread(carry)
                summary["unfinished"] = True
        else:
            cur.update(offset=pos, size=st.st_size, mtime_ns=st.st_mtime_ns)
        # 쓰는 중인 파일은 마지막 줄이 늘 덜 쓰여 있다 - 그것만으로 '덜 읽음'이라 하면 스캔이 쉬지 않고 돈다.
        # 예산을 다 써서 멈췄을 때만 이어 갈 일이 남은 것이다.
        if not zipped.is_zipped(path) and pos < st.st_size and (budget["bytes"] <= 0 or time.monotonic() > budget["deadline"]):
            summary["unfinished"] = True
        summary["files_read"] += 1
        for rid, spans in islands.items():
            rec = self._record(cache, rid)
            merged = rec.setdefault("islands", {}).setdefault(path, [])
            for span in spans:
                if merged and span[0] - merged[-1][1] <= ISLAND_GAP:
                    merged[-1][1] = max(merged[-1][1], span[1])
                else:
                    merged.append(list(span))

    # ---------------------------------------------------------------- 사실 반영
    def _apply(self, facts, path, source, identity, own, obj, index, tombs, cache, summary, islands, start, end,
               cur_pre=None):
        owners = index.setdefault("cu_owner", {})
        for fact in facts:
            session = fact["session"]
            rid = record_id_for(source.provider, session)
            if rid in tombs:
                continue
            if fact["kind"] == "cu":
                # 호출 번호마다 주인 기록은 하나다. fork 사본은 부모 이력을 **새 시각으로 다시 적어** 복사하지만
                # 호출 번호는 같다(실측: 97개 모두 같음). 같은 번호가 부모·자식에서 나오면 부모가 주인이다 -
                # 자식을 먼저 읽었어도 부모를 읽을 때 넘겨받으므로 읽는 순서와 상관없이 같은 결과가 된다.
                owner = owners.get(fact["native"])
                if owner and owner != rid:
                    if self._is_ancestor(index, session, owner):
                        self._take_over(index, cache, fact["native"], owner, rid)
                    else:
                        rid = owner          # 이 줄은 주인 기록의 사본이다
                        session = index["records"][owner]["session_id"]
            entry = index["records"].get(rid)
            pre = cur_pre.setdefault(fact["session"], []) if cur_pre is not None else []
            if fact["kind"] in ("turn_start", "prompt") and (fact["kind"] == "turn_start" or source.provider == "claude_code"):
                pre.clear()         # 새 요청이 시작됐다 - 앞 요청의 맥락 줄은 이 기록의 몫이 아니다
            if fact["kind"] != "cu" and not fact.get("work") and entry is None:
                # CU가 아직 없는 세션: 이번 요청 안의 줄 위치만 잠시 들고 있다가, 같은 요청에서 첫 CU가 나오면
                # 그 기록의 섬으로 넘긴다(요청 글·CU 앞 셸 단계가 열기에 들어가게). 숫자만, 40개까지.
                if fact["kind"] in ("turn_start", "prompt", "context") and len(pre) < 40:
                    pre.append([start, end])
                continue
            if entry is None:
                entry = index["records"][rid] = self._new_entry(rid, source, session, identity, path, own)
            if pre:
                islands.setdefault(rid, []).extend(pre)
                pre.clear()
            rec = self._record(cache, rid)
            if fact.get("work"):
                seen = rec.setdefault("seen_work_ids", {})
                if fact["native"] not in seen:
                    seen[fact["native"]] = True
                    entry["work_count"] = len(seen)
                    summary["records_touched"].add(rid)
            role = "own" if session == own else "copy"
            if not any(r["path"] == path for r in entry["source_refs"]):
                entry["source_refs"].append({"path": path, "role": role})
                if entry.get("reason") == "source_deleted":
                    # 지워진 줄 알았던 원본이 다시 보인다(예: 압축 기록을 못 읽던 판에서 만든 목록). 상태는 아래에서 다시 정한다.
                    entry.update(readable=True, reason=None, status="recording")
                entry["source_refs"].sort(key=lambda r: (r["role"] != "own", r["path"]))
            product = source.product(obj)
            if product and role == "own":
                entry["format"]["version"] = product
            islands.setdefault(rid, []).append([start, end])
            pending = set(rec.get("pending", []))
            if fact["kind"] == "cu":
                seen = rec.setdefault("seen_cu_ids", {})
                if fact["native"] not in seen:
                    seen[fact["native"]] = [fact["cu_kind"], 1 if fact.get("acting") else 0, fact.get("at")]
                    owners[fact["native"]] = rid
                    for app in fact.get("apps") or []:
                        if app not in entry["apps"] and len(entry["apps"]) < 12:
                            entry["apps"].append(app)
                    if source.provider == "claude_code" and role == "own":
                        pending.add(fact["native"])
                    self._recount(entry, rec)
                    summary["records_touched"].add(rid)
            elif fact["kind"] == "result":
                pending.discard(fact["native"])
            elif fact["kind"] == "turn_start" and role == "own":
                pending.add("turn")
            elif fact["kind"] == "turn_end" and role == "own":
                pending.discard("turn")
            rec["pending"] = sorted(pending)[:200]

    @staticmethod
    def _is_ancestor(index, session, child_rid, depth=8) -> bool:
        """session이 child 기록의 fork 조상인가. 부모 기록이 아직 없어도(자식을 먼저 읽은 경우) 세션 ID 사슬로 판정한다."""
        records = index["records"]
        node = records.get(child_rid)
        while node and depth > 0:
            if node.get("forked_from") == session:
                return True
            node = next((e for e in records.values() if e["session_id"] == node.get("forked_from")), None)
            depth -= 1
        return False

    def _take_over(self, index, cache, native, old_rid, new_rid):
        old_entry = index["records"].get(old_rid)
        old_rec = self._record(cache, old_rid)
        data = (old_rec.get("seen_cu_ids") or {}).pop(native, None)
        index["cu_owner"].pop(native, None)
        if old_entry is not None:
            self._recount(old_entry, old_rec)

    @staticmethod
    def _recount(entry, rec):
        seen = rec.get("seen_cu_ids") or {}
        kinds: Dict[str, int] = {}
        acting = 0
        times = []
        for kind, act, at in seen.values():
            kinds[kind] = kinds.get(kind, 0) + 1
            acting += int(bool(act))
            if at:
                times.append(at)
        entry.update(cu_count=len(seen), acting_count=acting, cu_kinds=kinds,
                     first_cu_at=min(times) if times else None, last_cu_at=max(times) if times else None)

    @staticmethod
    def _new_entry(rid, source, session, identity, path, own) -> dict:
        identity = identity or {}
        is_own = session == own
        return {
            "record_id": rid, "provider": source.provider, "session_id": session,
            "kind": identity.get("kind", "main") if is_own else "main",
            "parent": identity.get("parent") if is_own else None,
            "forked_from": identity.get("forked_from") if is_own else None,
            "source_refs": [],
            "format": {"product": identity.get("product") if is_own else None or source.label,
                       "version": identity.get("version") if is_own else None,
                       "parser_version": source.parser_version},
            "first_cu_at": None, "last_cu_at": None, "last_write_at": None,
            "cu_count": 0, "acting_count": 0, "work_count": 0, "cu_kinds": {}, "apps": [],
            "activity": {"state": "active", "judged_at": None, "basis": "new"},
            "status": "recording", "readable": True, "reason": None,
        }

    # ---------------------------------------------------------------- 활동 상태(추정)
    def _judge_activity(self, index, cursors, cache):
        now = self.clock()
        for rid, entry in index["records"].items():
            if entry["format"].get("product") is None:
                entry["format"]["product"] = src.source(entry["provider"]).label
            own = [r["path"] for r in entry.get("source_refs", []) if r["role"] == "own"] or \
                  [r["path"] for r in entry.get("source_refs", [])]
            mtimes = [cursors["files"][p]["mtime_ns"] / 1e9 for p in own if p in cursors["files"]]
            last_write = max(mtimes) if mtimes else entry.get("last_write_at")
            grew = last_write is not None and entry.get("last_write_at") is not None and last_write > entry["last_write_at"]
            entry["last_write_at"] = last_write
            rec = self._record(cache, rid) if rid in cache else None
            pending = bool(rec and rec.get("pending")) if rec is not None else entry["activity"].get("pending", False)
            quiet = last_write is None or now - last_write > QUIET_SECONDS
            prev = entry["activity"]["state"]
            if not quiet or pending:
                state = "resumed" if prev == "probably_finished" and grew else (prev if prev in ("active", "resumed") else "active")
                basis = "recent_write" if not quiet else "pending_call"
            else:
                state, basis = "probably_finished", "quiet_120s"
            entry["activity"] = {"state": state, "judged_at": now, "basis": basis, "pending": pending}
            if entry.get("readable") is False:
                entry["status"] = "unreadable"
            elif state in ("active", "resumed"):
                entry["status"] = "recording"
            elif entry["status"] in ("recording",):
                entry["status"] = "opened" if (rec or {}).get("overlay", {}).get("opened") else "new"
