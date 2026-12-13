# SPDX-FileCopyrightText: 2026 ORNel
# SPDX-License-Identifier: GPL-3.0-only
"""중앙 관리(여러 PC 원격 실행)는 2026-12-13에 뺐다 - 화면·도움말·문서·웹사이트·코드 어디에도 남지 않는다.

숨긴 것이 아니라 뺀 것이라, 한 곳이라도 남으면 없는 기능을 안내하거나(스토어 정책 10.1.1) 원격 실행 길이 되살아난다.
되살리려면 보관 폴더의 README를 보고, 이 시험을 지운다. 까닭은 출시_전_할일.md 머리글.
"""
import glob
import os
import re

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def _read(rel):
    with open(os.path.join(ROOT, rel), encoding="utf-8") as handle:
        return handle.read()


def _files(*patterns):
    return [os.path.relpath(path, ROOT) for pattern in patterns
            for path in glob.glob(os.path.join(ROOT, pattern), recursive=True)]


def test_사용자가_보는_글에_중앙_관리가_없다():
    shown = _files("frontend/*.html", "frontend/*.js", "frontend/i18n/*", "website/dist/*.html", "website/dist/*.js",
                   "website/dist/assets/*.md", "website/content/*", "packaging/*.md", "security_public/*.md",
                   "release_notes.py", "SCRIPT_FORMAT.md", "AGENT_INTEGRATION.md")
    assert len(shown) > 20
    left = [rel for rel in shown
            if re.search(r"중앙 ?(관리|서버|작업)|[Cc]entral (management|server|task)", _read(rel))]
    assert not left, "중앙 관리가 남은 곳: " + ", ".join(left)


def test_원격_실행을_받는_길이_없다():
    assert not os.path.exists(os.path.join(ROOT, "backend", "central_link.py"))
    assert not os.path.exists(os.path.join(ROOT, "central", "bundle.py"))
    import backend.server as server
    assert not [route.path for route in server.app.routes if "central" in getattr(route, "path", "")]
    assert "central" not in _read("Ornel.spec")


def test_옛_등록_정보는_백업에_넣지_않는다():
    """예전에 등록해 둔 PC에는 장치 토큰(central_link.json)과 central 폴더가 남아 있을 수 있다."""
    from backend.data_backup import EXCLUDE_TOP
    assert {"central_link.json", "central"} <= set(EXCLUDE_TOP)
