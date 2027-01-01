# SPDX-FileCopyrightText: 2026 ORNel
# SPDX-License-Identifier: GPL-3.0-only
"""Antigravity의 steps만 읽는다. SQLite에 원본을 연결하지 않는다.

일반 읽기 전용 연결도 WAL 색인(-shm)을 만들거나 잠글 수 있고 immutable은 WAL을 놓친다.
공유 핸들로 테이블 페이지와 커밋된 WAL 페이지만 읽는다. 쓰는 도중 세대가 바뀌면 결과를 버린다.
스캔은 필요한 칸까지만 읽고 예산이 끝나면 그 자리에서 멈춘다. 손잡이와 페이지는 메모리에만 둔다.
"""

import os
import struct
import time
from contextlib import ExitStack


class Changed(OSError):
    """읽는 사이 원본이 바뀌었다."""


def stamp(path):
    parts = []
    for name in (path, path + "-wal", path + "-journal"):
        try:
            st = os.stat(name, follow_symlinks=False)
        except FileNotFoundError:
            parts.append(None)
            continue
        if os.path.islink(name) or getattr(st, "st_file_attributes", 0) & 0x00441000:
            raise OSError("cloud_only")
        parts.append((st.st_dev, st.st_ino, st.st_size, st.st_mtime_ns))
    return tuple(parts)


def _check(ok):
    if not ok:
        raise ValueError("steps")


def _var(data, pos):
    # SQLite 정수는 높은 자리부터 읽고 아홉 번째 바이트만 8비트다.
    n = 0
    for i in range(9):
        v = data[pos]
        pos += 1
        if i == 8:
            return (n << 8) | v, pos
        n = (n << 7) | (v & 127)
        if v < 128:
            return n, pos


def _uint(data, i):
    return struct.unpack_from(">I", data, i)[0]


def _sum(data, order, pair=(0, 0)):
    x, y = pair
    for a, b in struct.iter_unpack(order, data):
        x = (x + a + y) & 0xffffffff
        y = (y + b + x) & 0xffffffff
    return x, y


class Steps:
    def __init__(self, path, signature, *, scan=False):
        self.path = path
        self.signature = signature
        self.scan = scan
        self.left = None
        self.deadline = None
        self.used = 0
        self.work_count = 0
        self.overlay = {}
        self.rows = self._rows()

    def _read(self, handle, offset, size):
        handle.seek(offset)
        data = bytearray()
        while len(data) < size:
            n = size - len(data)
            if self.left is not None:
                if self.left <= 0 or time.monotonic() >= self.deadline:
                    yield None
                    continue
                n = min(n, self.left)
                self.left -= n
            block = handle.read(n)
            self.used += len(block)
            _check(len(block) == n)
            data.extend(block)
        return bytes(data)

    def _wal(self, length):
        # 소금값·누적 검사값이 맞는 연속 구간 중 마지막 커밋까지만 덮어 읽는다.
        if length < 32:
            return
        header = yield from self._read(self.wal, 0, 32)
        magic = _uint(header, 0)
        _check(magic in (0x377f0682, 0x377f0683) and _uint(header, 8) == self.size)
        order = ">II" if magic & 1 else "<II"
        pair = _sum(header[:24], order)
        _check(pair == struct.unpack_from(">II", header, 24))
        pending = {}
        stride = 24 + self.size
        for off in range(32, length - stride + 1, stride):
            frame = yield from self._read(self.wal, off, stride)
            if frame[8:16] != header[16:24]:
                break
            pair = _sum(frame[24:], order, _sum(frame[:8], order, pair))
            if pair != struct.unpack_from(">II", frame, 16):
                break
            pending[_uint(frame, 0)] = off + 24
            if count := _uint(frame, 4):
                self.pages = count
                self.overlay.update(pending)
                pending.clear()

    def _page(self, number):
        _check(1 <= number <= self.pages)
        if number in self.overlay:
            return (yield from self._read(self.wal, self.overlay[number], self.size))
        return (yield from self._read(self.db, (number - 1) * self.size, self.size))

    def _record(self, page, offset, columns):
        length, pos = _var(page, offset)
        rowid, pos = _var(page, pos)
        # 행이 한 페이지보다 크면 앞부분과 다음 페이지 번호만 들어 있다.
        local = length
        if length > self.usable - 35:
            minimum = (self.usable - 12) * 32 // 255 - 23
            local = minimum + (length - minimum) % (self.usable - 4)
            if local > self.usable - 35:
                local = minimum
        _check(pos + local <= self.usable and length <= self.pages * self.size)
        data = bytearray(page[pos:pos + local])
        head, i = _var(data, 0)
        _check(i <= head <= len(data))
        start = head
        fields = {}
        for key in columns:
            if i >= head:
                break
            code, i = _var(data, i)
            width = (0, 1, 2, 3, 4, 6, 8, 8, 0, 0)[code] if code < 12 else (code - 12) // 2
            if key:
                fields[key] = (code, start, start + width)
            start += width
        if self.scan and "metadata" in fields and fields["metadata"][0] not in (0, 12):
            fields.pop("step_payload", None)
        need = max(t[2] for t in fields.values())
        _check(need <= length and need <= 128 << 20)
        if need > local:
            link = _uint(page, pos + local)
            while len(data) < need:
                extra = yield from self._page(link)
                link = _uint(extra, 0)
                data.extend(extra[4:self.usable])
        row = {}
        for key, (code, a, b) in fields.items():
            if code == 0:
                row[key] = rowid if key == "idx" else None
            elif code in (8, 9):
                row[key] = code - 8
            elif code <= 6:
                row[key] = int.from_bytes(data[a:b], "big", signed=True)
            else:
                row[key] = bytes(data[a:b])
        return row

    def _table(self, root, columns):
        stack, visited = [root], set()
        while stack:
            number = stack.pop()
            _check(number not in visited)
            visited.add(number)
            data = yield from self._page(number)
            base = 100 if number == 1 else 0
            kind = data[base]
            _check(kind in (5, 13))
            count = struct.unpack_from(">H", data, base + 3)[0]
            positions = struct.unpack_from(f">{count}H", data, base + (12 if kind == 5 else 8))
            if kind == 5:
                stack.append(_uint(data, base + 8))
                stack.extend(_uint(data, p) for p in reversed(positions))
            else:
                for p in positions:
                    yield (yield from self._record(data, p, columns))

    def _rows(self):
        from .scanner import open_source
        try:
            with ExitStack() as handles:
                db, wal, journal = self.signature
                _check(db and not (journal and journal[2]))
                self.db = handles.enter_context(open_source(self.path))
                head = yield from self._read(self.db, 0, 100)
                _check(head[:16] == b"SQLite format 3\0")
                size = int.from_bytes(head[16:18], "big")
                self.size = 65536 if size == 1 else size
                _check(512 <= self.size <= 65536 and not self.size & (self.size - 1))
                self.usable = self.size - head[20]
                self.pages = db[2] // self.size
                if wal and wal[2]:
                    self.wal = handles.enter_context(open_source(self.path + "-wal"))
                    yield from self._wal(wal[2])
                for row in self._table(1, ["type", "name", None, "root", "sql"]):
                    if row is None:
                        yield None
                    elif row["name"] == b"steps" and row["type"] == b"table":
                        break
                else:
                    raise ValueError
                # 지원하는 것은 일반 행 테이블이다. 모르는 배치에서는 칸을 짐작하지 않는다.
                sql = row["sql"].decode()
                names = [part.strip().split()[0].strip('"\x60[]').lower()
                         for part in sql.split("(", 1)[1].rsplit(")", 1)[0].split(",")]
                wanted = {"idx", "step_type", "status", "metadata", "error_details", "permissions", "step_payload"}
                _check({"idx", "step_type", "status", "step_payload"} <= set(names))
                if self.scan and "metadata" in names:
                    wanted = {"idx", "step_type", "status", "metadata", "step_payload"}
                columns = [n if n in wanted else None for n in names]
                for step in self._table(row["root"], columns):
                    if step is not None:
                        _check(type(step.get("idx")) is int and type(step.get("step_type")) is int)
                    yield step
                if self.signature != stamp(self.path):
                    raise Changed()
        except (ValueError, TypeError, IndexError, KeyError, AttributeError, struct.error, OverflowError) as exc:
            if self.signature != stamp(self.path):
                raise Changed() from exc
            raise OSError("invalid_steps") from exc
