# SPDX-FileCopyrightText: 2026 ORNel
# SPDX-License-Identifier: GPL-3.0-only
"""배포본(.exe)에 Playwright가 빠진 채로 빌드가 "성공"하지 않는가.

Ornel.spec은 collect_all('playwright')로 관리형 브라우저 부품을 모은다. 그런데 빌드하는
파이썬에 Playwright가 없으면 collect_all은 **경고 두 줄만 남기고 빈 목록**을 돌려준다
(실측: 개발용 파이썬에서 datas 0, binaries 0, hidden 0). 빌드는 끝까지 가고, 배포본에서만
관리형 브라우저가 "Playwright가 설치되지 않았습니다"로 죽는다.

진짜 PyInstaller는 돌리지 않는다 - 설계도를 가짜 빌드 도구 위에서 실행해 본다.
"""
import os
import sys
import types

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


class _Built:
    pure = scripts = binaries = datas = ()


def _run_spec(collected):
    hooks = types.ModuleType("PyInstaller.utils.hooks")
    hooks.collect_all = lambda name: collected
    fakes = {"PyInstaller": types.ModuleType("PyInstaller"),
             "PyInstaller.utils": types.ModuleType("PyInstaller.utils"),
             "PyInstaller.utils.hooks": hooks}
    saved = {name: sys.modules.get(name) for name in fakes}
    calls = {}

    def _analysis(*_a, **kw):
        calls["analysis"] = kw
        return _Built()

    namespace = {
        "__name__": "__main__",
        "Analysis": _analysis,
        "PYZ": lambda *a, **k: object(),
        "EXE": lambda *a, **k: object(),
        "COLLECT": lambda *a, **k: object(),
    }
    with open(os.path.join(ROOT, "Ornel.spec"), encoding="utf-8") as handle:
        source = handle.read()
    sys.modules.update(fakes)
    try:
        exec(compile(source, "Ornel.spec", "exec"), namespace)
    finally:
        for name, module in saved.items():
            if module is None:
                sys.modules.pop(name, None)
            else:
                sys.modules[name] = module
    return calls


def test_플레이라이트를_못_모으면_빌드가_멈춘다():
    try:
        calls = _run_spec(([], [], []))
    except SystemExit as exc:
        assert "Playwright" in str(exc) and "requirements.txt" in str(exc), exc
    else:
        assert "analysis" not in calls
        raise AssertionError(
            "Playwright 없이 빌드가 끝까지 갔습니다 - 배포본에서만 관리형 브라우저가 죽습니다")


def test_플레이라이트를_모으면_그대로_실어_보낸다():
    datas = [("C:/py/playwright/driver/package/cli.js", "playwright/driver/package")]
    binaries = [("C:/py/playwright/driver/node.exe", "playwright/driver")]
    calls = _run_spec((datas, binaries, ["playwright.sync_api"]))
    analysis = calls["analysis"]
    assert datas[0] in analysis["datas"], analysis["datas"]
    assert binaries[0] in analysis["binaries"], analysis["binaries"]
    assert "playwright.sync_api" in analysis["hiddenimports"]
    assert "backend.managed_browser" in analysis["hiddenimports"]
