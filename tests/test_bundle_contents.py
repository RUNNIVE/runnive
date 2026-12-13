# SPDX-FileCopyrightText: 2026 ORNel
# SPDX-License-Identifier: GPL-3.0-only
"""배포본에 넣지 않기로 한 부품이 다시 들어오지 않게 지킨다(까닭은 Ornel.spec의 excludes 주석).

빌드한 폴더(dist/Ornel)가 있으면 실제 내용도 본다.
"""
import ast
import glob
import os
import re
import subprocess
import sys

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
BANNED_MODULES = ("mouseinfo", "pymsgbox")


def _app_sources():
    yield from glob.glob(os.path.join(ROOT, "*.py"))
    yield from glob.glob(os.path.join(ROOT, "backend", "**", "*.py"), recursive=True)


def test_빌드_설계도가_두_부품과_FFmpeg를_뺀다():
    spec = open(os.path.join(ROOT, "Ornel.spec"), encoding="utf-8").read()
    excludes = re.search(r"excludes=\[(.*?)\]", spec, re.S).group(1)
    for name in BANNED_MODULES:
        assert f"'{name}'" in excludes, f"{name}가 배포본에 들어간다"
    assert "a.binaries = [" in spec and "opencv_videoio_ffmpeg" in spec
    assert spec.index("opencv_videoio_ffmpeg") < spec.index("COLLECT("), "묶은 뒤에 빼면 늦다"


def test_앱_코드가_뺀_부품을_쓰지_않는다():
    """쓰기 시작하면 개발 중에는 되고 배포본에서만 죽는다."""
    video = {"VideoCapture", "VideoWriter"}
    dialogs = {"alert", "confirm", "prompt", "password", "mouseInfo"}
    found = []
    for path in _app_sources():
        tree = ast.parse(open(path, encoding="utf-8").read())
        for node in ast.walk(tree):
            names = []
            if isinstance(node, ast.Import):
                names = [alias.name.split(".")[0] for alias in node.names]
            elif isinstance(node, ast.ImportFrom):
                names = [(node.module or "").split(".")[0]]
            if set(names) & set(BANNED_MODULES):
                found.append(f"{os.path.relpath(path, ROOT)}:{node.lineno}")
            if isinstance(node, ast.Attribute) and isinstance(node.value, ast.Name):
                if (node.value.id == "cv2" and node.attr in video) or (
                        node.value.id == "pyautogui" and node.attr in dialogs):
                    found.append(f"{os.path.relpath(path, ROOT)}:{node.lineno}")
    assert not found, "배포본에 없는 부품을 쓴다: " + ", ".join(found)


def test_두_부품이_없어도_pyautogui가_켜진다():
    code = ("import sys\nfor name in %r: sys.modules[name] = None\n"
            "import pyautogui\nprint(pyautogui.size().width > 0)" % (BANNED_MODULES,))
    done = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, timeout=120,
                          stdin=subprocess.DEVNULL)
    assert done.stdout.strip() == "True", done.stderr[-500:]


def test_빌드한_폴더에_뺀_부품이_없다():
    dist = os.path.join(ROOT, "dist", "Ornel")
    exe = os.path.join(dist, "Ornel.exe")
    if not os.path.isfile(exe):
        pytest.skip("빌드한 폴더가 없다")
    files = [name.lower() for _, _, names in os.walk(dist) for name in names]
    assert not [name for name in files if "ffmpeg" in name]
    readers = pytest.importorskip("PyInstaller.archive.readers")
    archive = readers.CArchiveReader(exe)
    inner = archive.open_embedded_archive(next(name for name in archive.toc if name.startswith("PYZ")))
    assert not [name for name in inner.toc if name.split(".")[0] in BANNED_MODULES]
