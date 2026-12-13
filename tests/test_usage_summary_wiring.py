# SPDX-FileCopyrightText: 2026 ORNel
# SPDX-License-Identifier: GPL-3.0-only
"""실행 횟수 요약(backend/usage_summary.py)을 앱 명령줄에 연결했는지(docs/usage_summary_wiring.md).

- `Ornel.exe --usage-summary [결과 파일]`은 창·서버를 띄우지 않고 요약만 쓰고 끝난다.
"""
import os
import subprocess
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
MAIN = open(os.path.join(ROOT, "main_app.py"), encoding="utf-8").read()


def test_요약_명령은_창보다_앞에_있다():
    branch = MAIN.index("sys.argv[1] == '--usage-summary'")
    assert branch < MAIN.index("webview.create_window(")
    assert "'--usage-summary')" in MAIN.split("human_cli = ", 1)[1].split("\n", 1)[0]
    assert "'--usage-summary'}" in MAIN.split("quiet_args = ", 1)[1].split("\n", 1)[0]


def test_요약_명령이_실제로_파일을_만들고_끝난다():
    data = tempfile.mkdtemp(prefix="ornel_usage_wiring_")
    os.makedirs(os.path.join(data, "saves"))
    with open(os.path.join(data, "saves", "keep.txt"), "w") as handle:   # 진짜 데이터 폴더가 이사 오지 않게
        handle.write("x")
    out = os.path.join(data, "요약.txt")
    env = dict(os.environ, ORNEL_DATA_DIR=data, PYTHONIOENCODING="utf-8")
    result = subprocess.run([sys.executable, os.path.join(ROOT, "main_app.py"), "--usage-summary", out],
                            cwd=ROOT, env=env, stdin=subprocess.DEVNULL, capture_output=True, timeout=120)
    assert result.returncode == 0, result.stderr.decode("utf-8", "replace")[-2000:]
    with open(out, encoding="utf-8-sig") as handle:
        assert handle.read().startswith("RUNNIVE 사용 기록 요약")
    assert sorted(os.listdir(data)) == ["saves", "요약.txt"], "요약은 데이터 폴더를 읽기만 해야 한다"
