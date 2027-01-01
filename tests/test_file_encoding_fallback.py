# SPDX-FileCopyrightText: 2026 ORNel
# SPDX-License-Identifier: GPL-3.0-only
"""파일 읽기의 기본 인코딩은 '자동'이다 (3차 점검 C2).

엑셀·옛 프로그램이 저장한 한글 txt·csv는 흔히 CP949라, 예전 기본(UTF-8)은 영어 오류로 멈췄다. 지키는 것:
  - 기본은 UTF-8 → 옛 한글(CP949) 순서로 읽고, UTF-16 표식이 있으면 UTF-16으로 읽는다
  - 사용자가 고른 인코딩은 바꾸지 않는다
  - 끝내 못 읽으면 무엇을 바꾸면 되는지 한국어로 말한다
"""
import os
import tempfile

import pytest

from macro_core import MacroEngine

글 = "안녕하세요, 매출 합계"


def _file(folder, name, data):
    path = os.path.join(folder, name)
    with open(path, "wb") as handle:
        handle.write(data)
    return path


def test_기본은_UTF8_CP949_UTF16을_알아서_읽는다():
    with tempfile.TemporaryDirectory() as folder:
        for name, data in (("u8.txt", 글.encode("utf-8")), ("bom.txt", 글.encode("utf-8-sig")),
                           ("old.txt", 글.encode("cp949")), ("u16.txt", 글.encode("utf-16"))):
            path = _file(folder, name, data)
            assert MacroEngine._read_text_file(path, None, 1000) == 글, name
            assert MacroEngine._read_text_file(path, "utf-8-sig", 1000) == 글, name


def test_고른_인코딩은_그대로_쓰고_안_맞으면_한국어로_말한다():
    with tempfile.TemporaryDirectory() as folder:
        path = _file(folder, "old.txt", 글.encode("cp949"))
        assert MacroEngine._read_text_file(path, "cp949", 1000) == 글
        with pytest.raises(ValueError) as caught:
            MacroEngine._read_text_file(path, "utf-8", 1000)
        assert "파일 인코딩" in str(caught.value) and "UTF-8" in str(caught.value)


def test_글_파일이_아니면_멈추고_이유를_말한다():
    with tempfile.TemporaryDirectory() as folder:
        path = _file(folder, "bin.dat", bytes([0x80, 0xFF, 0x00, 0xC1, 0xFF, 0xFE, 0x81]))
        with pytest.raises(ValueError) as caught:
            MacroEngine._read_text_file(path, None, 1000)
        assert "UTF-8·CP949(구형 한글 형식)" in str(caught.value)


def test_파일_읽기_액션이_옛_한글_파일을_읽는다():
    engine = MacroEngine()
    engine.update_status = lambda _message: None
    with tempfile.TemporaryDirectory() as folder:
        path = _file(folder, "old.txt", 글.encode("cp949"))
        action = {"type": "file_op", "op": "read", "path": path}
        assert engine._apply_file_op("read", path, None, action, "읽기") == 글
