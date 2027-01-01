# SPDX-FileCopyrightText: 2026 ORNel
# SPDX-License-Identifier: GPL-3.0-only
"""앱이 읽어서 판단하는 낱말은 화면 문구를 고칠 때 함께 바꾸지 않는다(2026-12-30).

화면 문구 전체를 용어표에 맞춰 고칠 때 자동 변경이 이 낱말들까지 바꿨다. 화면 글이 아니라 창 제목,
저장된 매크로의 옛 이름, 저장된 스크립트의 주석을 알아보는 값이라 바뀌면 기능이 조용히 어긋난다.
"""
import os
import re

import script_v2_writer

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def _read(name):
    with open(os.path.join(ROOT, name), encoding="utf-8") as f:
        return f.read()


def test_그림판_창_제목은_Windows가_부르는_이름이다():
    assert "'mspaint.exe': '그림판|Paint'" in _read("frontend/main.js")


def test_계산_블록은_나누기다():
    assert "[t('나누기'), '/']" in _read("frontend/blocks.js")


def test_파일_작업의_쓰기는_사용이_아니다():
    assert "write: '쓰기'" in _read("frontend/main.js") and '"write": "쓰기"' in _read("macro_core.py")


def test_예전에_자동으로_붙은_창_대기_이름을_알아본다():
    line = next(l for l in _read("frontend/main.js").splitlines() if "const auto = /^(창 표시 대기|" in l)
    assert "창 뜨기 기다리기" in line


def test_예전_스크립트의_자동_주석도_알아본다():
    for verb in ("쓰는", "사용하는"):
        assert script_v2_writer._GENERATED_COMMENT.match(f"# 이 글 안에서만 {verb} 구분용 이름 — 원래 이름: 가")


def test_비교_결과의_열쇠는_만드는_쪽과_읽는_쪽이_같다():
    assert '"바뀜": changed' in _read("script_format.py")
    for name in ("backend/server.py", "frontend/main.js"):
        assert not re.search(r"""\[['"]변경됨['"]\]|get\("변경됨"\)""", _read(name)), name


def test_요소_종류_예시는_Windows가_부르는_이름이다():
    assert "role, 예: 단추·편집" in _read("backend/simple_workflows.py")
