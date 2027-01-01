# SPDX-FileCopyrightText: 2026 ORNel
# SPDX-License-Identifier: GPL-3.0-only
"""압축된 원본 기록 읽기 — Codex는 오래된 대화를 `rollout-….jsonl.zst`(Zstandard)로 바꿔 놓는다.

실측(2026-12-13, 개발 PC): 기록 856개 중 802개가 압축돼 있었고, 파일마다 수정 시각은 원래 것이 그대로였다.
압축을 푼 사본은 디스크에 만들지 않는다 - 원본이 수 GB라 디스크를 채울 수 있고, 대화 내용을 복사하지 않는다는
약속에도 어긋난다. 필요한 만큼만 메모리에서 풀며 앞에서부터 흘려 읽는다.

바이트 위치(커서·섬·근거 그림)는 모두 **압축을 푼 뒤의 위치**다 - 압축되기 전 파일에서 적어 둔 위치가 그대로 맞는다.
"""

from __future__ import annotations

import os
import time
from typing import Optional

from compression import zstd

SUFFIX = ".zst"
_STEP = 1 << 20


def is_zipped(path: str) -> bool:
    return path.lower().endswith(SUFFIX)


def plain_name(path: str) -> str:
    """압축 여부를 뺀 이름. 같은 대화의 `.jsonl`과 `.jsonl.zst`를 짝지을 때 쓴다."""
    return path[:-len(SUFFIX)] if is_zipped(path) else path


def stated_size(raw) -> Optional[int]:
    """압축 머리에 적힌 '푼 크기'. 적혀 있지 않으면 None(파일을 다 풀지 않고는 모른다)."""
    raw.seek(0)
    head = raw.read(64)
    raw.seek(0)
    try:
        return zstd.get_frame_info(head).decompressed_size
    except zstd.ZstdError:
        return None


class ZippedError(OSError):
    """압축을 풀 수 없다(깨졌거나 덜 쓰임). 부르는 쪽은 '읽지 못한 원본'(OSError)으로 다룬다."""


class ZippedReader:
    """푼 내용을 보통 파일처럼 읽는다(read·readline·seek). 뒤로 가기는 처음부터 다시 푼다."""

    def __init__(self, raw):
        self._raw = raw
        self._file = zstd.ZstdFile(raw)
        self._pos = 0
        self._back = b""            # 도로 넣은 것(다음 읽기가 먼저 돌려준다)

    def _guard(self, call, *args):
        try:
            return call(*args)
        except (zstd.ZstdError, EOFError) as exc:
            raise ZippedError(f"압축된 기록을 풀지 못했습니다: {type(exc).__name__}") from exc

    def read(self, size: int = -1) -> bytes:
        if self._back:
            if size is None or size < 0:
                out, self._back = self._back + self._guard(self._file.read), b""
            else:
                out, self._back = self._back[:size], self._back[size:]
                if len(out) < size:
                    out += self._guard(self._file.read, size - len(out))
        else:
            out = self._guard(self._file.read, -1 if size is None else size)
        self._pos += len(out)
        return out

    def readline(self, limit: int = -1) -> bytes:
        if self._back:
            raise OSError("도로 추가한 내용이 있을 때는 줄 단위로 읽지 않습니다")
        out = self._guard(self._file.readline, limit)
        self._pos += len(out)
        return out

    def unread(self, data: bytes):
        """방금 읽은 끝부분을 도로 넣는다(덜 끝난 줄을 다음 차례에 이어 읽을 때)."""
        self._back = data + self._back
        self._pos -= len(data)

    def tell(self) -> int:
        return self._pos

    def advance(self, offset: int, deadline: float = None) -> bool:
        """offset까지 풀면서 건너뛴다. 시간이 다 되면 거기서 멈추고 False(다음에 이어서 부르면 된다)."""
        if offset < self._pos:
            self._guard(self._file.seek, 0)
            self._pos, self._back = 0, b""
        while self._pos < offset:
            if deadline is not None and time.monotonic() > deadline:
                return False
            if not self.read(min(_STEP, offset - self._pos)):
                break               # 파일 끝을 넘는 자리 - 보통 파일처럼 다음 읽기가 빈 값을 준다
        return True

    def seek(self, offset: int) -> int:
        self.advance(offset)
        return self._pos

    def close(self):
        try:
            self._file.close()
        finally:
            self._raw.close()

    def __enter__(self):
        return self

    def __exit__(self, *_exc):
        self.close()


def counted_size(reader: ZippedReader) -> int:
    """머리에 크기가 없을 때만: 끝까지 풀어 센다."""
    while reader.read(_STEP):
        pass
    return reader.tell()
