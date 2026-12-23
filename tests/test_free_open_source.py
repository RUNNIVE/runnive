# SPDX-FileCopyrightText: 2026 ORNel
# SPDX-License-Identifier: GPL-3.0-only
"""RUNNIVE는 무료 오픈소스다 - 체험·구매·만료로 기능을 막거나 돈을 안내하는 것이 다시 들어오지 않게 지킨다."""
import glob
import os
import re

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
# '결제'·'구매' 낱말 자체는 남의 사이트에서 되돌릴 수 없는 단추를 알아보는 데 쓰므로 문장으로만 찾는다.
PAID = re.compile(r"체험 기간|체험판|체험이 끝|체험 후 설문|시험판|정식판|\[구매하기\]|39,000|환불 안내|trial_expired|get_app_license")


def test_유료_문구와_막는_장치가_없다():
    files = []
    for pattern in ("*.py", "*.md", "backend/**/*.py", "frontend/*.html", "frontend/*.js", "frontend/i18n/*",
                    "packaging/*.md", "packaging/*.xml"):
        files += glob.glob(os.path.join(ROOT, pattern), recursive=True)
    assert len(files) > 100
    found = []
    for path in files:
        with open(path, encoding="utf-8") as handle:
            for number, line in enumerate(handle, 1):
                if os.path.basename(path) == "README.md":
                    line = line.replace("시험판", "").replace("정식판", "")      # GitHub 사전 공개판(rc)을 부르는 말이다 - 기간 제한 체험판이 아니다
                if PAID.search(line):
                    found.append(f"{os.path.relpath(path, ROOT)}:{number}: {line.strip()[:80]}")
    assert not found, found[:20]


def test_실행을_시작하는_길에_기간_검사가_없다():
    import backend.server as server
    from backend.agent_runtime import AgentRuntime
    assert not hasattr(server, "STORE_LICENSE") and not hasattr(AgentRuntime, "start_gate")
    routes = {getattr(route, "path", "") for route in server.app.routes}
    assert not [path for path in routes if path.startswith("/api/store/")]
