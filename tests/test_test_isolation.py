# SPDX-FileCopyrightText: 2026 ORNel
# SPDX-License-Identifier: GPL-3.0-only
"""시험은 사용자의 실제 데이터 폴더(%LOCALAPPDATA%\Ornel)를 건드리지 않는다(tests/conftest.py가 임시 폴더를 정한다).

예전엔 일부 시험이 실제 저장 폴더에 시험 파일을, 상태 기록에 시험 이름을 남겼다(2026-11-04 실측).
"""
import os


def test_시험의_데이터_폴더는_실제_폴더가_아니다():
    import backend.server as server
    real = os.path.join(os.environ.get("LOCALAPPDATA", "?"), "Ornel")
    assert os.path.normcase(os.path.abspath(server.DATA_DIR)) != os.path.normcase(os.path.abspath(real))
    assert os.path.normcase(os.path.abspath(os.environ["ORNEL_DATA_DIR"])) != os.path.normcase(os.path.abspath(real))
