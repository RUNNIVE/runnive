# SPDX-FileCopyrightText: 2026 ORNel
# SPDX-License-Identifier: GPL-3.0-only
"""모든 시험에 공통인 준비.

엔진은 화면이 잠겨 있으면(잠금 화면·UAC) 입력하지 않고 풀릴 때까지 기다린다(macro_core._wait_for_usable_screen).
시험을 돌리는 동안 이 PC가 자동으로 잠기면 엔진을 쓰는 시험이 끝없이 기다리게 되므로, 시험에서는 기본으로
'화면 쓸 수 있음'으로 둔다. 잠금을 시험하는 시험은 monkeypatch로 다시 바꾼다(tests/test_unattended_runs.py).
"""
import os
import tempfile

# 시험이 사용자 실제 데이터 폴더(%LOCALAPPDATA%\Ornel)에 쓰지 않게 한다. 예전엔 ORNEL_DATA_DIR을 따로 정하지 않은
# 시험이 실제 저장 폴더에 '내스크립트.ams'를, 상태 기록에 '없는 창' 같은 시험 이름을 남겼다(2026-11-04 실측).
# 제품 코드의 데이터 폴더는 모두 이 값을 따른다(backend/server.py _resolve_data_dir와 그 짝들). 무엇보다 먼저 정한다.
if not os.environ.get("ORNEL_DATA_DIR"):
    _folder = tempfile.mkdtemp(prefix="ornel-test-data-")
    os.environ["ORNEL_DATA_DIR"] = _folder
    # 서버는 빈 자료 폴더를 보면 옛 이름(%LOCALAPPDATA%\\AutoMouse)의 매크로를 복사해 온다. 시험을 돌릴 때마다 사용자의
    # 옛 매크로가 임시 폴더에 쌓였다(2027-01-01). 저장 폴더가 비어 있지 않으면 복사하지 않는다.
    os.makedirs(os.path.join(_folder, "saves"))
    open(os.path.join(_folder, "saves", "keep.txt"), "w").close()

import pytest  # noqa: E402

import window_utils  # noqa: E402


@pytest.fixture(autouse=True)
def _screen_is_usable(monkeypatch):
    monkeypatch.setattr(window_utils, "screen_usable", lambda: True)


@pytest.fixture(autouse=True)
def _short_bound_window_wait(monkeypatch):
    """묶은 창이 없을 때 엔진은 10초까지 기다린다(macro_core.BIND_WINDOW_WAIT_SECONDS). 창이 없는 경우를 다루는
    시험마다 10초씩 서지 않게 짧게 둔다 - 기다리기 자체는 tests/test_window_title_alternatives.py가 따로 본다."""
    import macro_core
    monkeypatch.setattr(macro_core, "BIND_WINDOW_WAIT_SECONDS", 0.3)


@pytest.fixture(autouse=True)
def _no_real_edge_profile(monkeypatch, tmp_path_factory):
    """관리형 Edge의 기본 프로필은 **실제 사용자 데이터 폴더**다(사이트 로그인·저장된 비밀번호). 시험은 절대 건드리지 않는다.
    라운드 12에서 정리 시험이 새 단계('Ornel Edge 로그인 휴지통으로')를 진짜로 돌려 실제 프로필을 휴지통으로 보냈다(되살림)."""
    import backend.managed_browser as managed_browser
    path = str(tmp_path_factory.mktemp("edge_profile") / "browser_profile")
    monkeypatch.setattr(managed_browser, "_profile_dir", lambda: path)
