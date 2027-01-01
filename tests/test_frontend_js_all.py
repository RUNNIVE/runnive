# SPDX-FileCopyrightText: 2026 ORNel
# SPDX-License-Identifier: GPL-3.0-only
"""화면 쪽 시험(tests/*.js)을 전체 시험에 넣는다(2026-11-06 시험 점검).

`pytest tests`는 .js 파일을 모으지 않는다. 47개 중 다른 시험이 부르는 것은 3개뿐이라, 나머지 44개는 따로 `node`로
돌리지 않으면 아무도 돌리지 않았다 - "전체 시험 통과"가 화면 쪽 시험 대부분을 빼고 낸 결과였다. 여기서 하나씩 돌린다.
node가 없으면 조용히 통과하지 않고 '건너뜀'으로 보인다.
"""
import os
import shutil
import subprocess

import pytest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
SCRIPTS = sorted(name for name in os.listdir(HERE) if name.endswith(".js") and name.startswith("test_"))


def _called_elsewhere():
    """다른 파이썬 시험이 이미 부르는 .js - 두 번 돌리지 않는다."""
    called = set()
    for name in os.listdir(HERE):
        if name.endswith(".py") and name != os.path.basename(__file__):
            with open(os.path.join(HERE, name), encoding="utf-8", errors="replace") as handle:
                text = handle.read()
            called |= {script for script in SCRIPTS if script in text}
    return called


_ELSEWHERE = _called_elsewhere()


def test_화면_쪽_시험이_있다():
    assert len(SCRIPTS) >= 40, SCRIPTS


@pytest.mark.parametrize("script", [s for s in SCRIPTS if s not in _ELSEWHERE])
def test_화면_쪽_시험(script):
    node = shutil.which("node")
    if node is None:
        pytest.skip("node가 없어 화면 쪽 시험을 실행할 수 없습니다")
    result = subprocess.run([node, os.path.join(HERE, script)], cwd=ROOT, capture_output=True,
                            stdin=subprocess.DEVNULL, timeout=180, encoding="utf-8", errors="replace")
    assert result.returncode == 0, (result.stdout[-2000:] + "\n" + result.stderr[-2000:])
