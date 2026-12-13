# SPDX-FileCopyrightText: 2026 ORNel
# SPDX-License-Identifier: GPL-3.0-only
"""하위 프로그램을 띄울 때 출력을 받으면 표준 입력도 반드시 정한다.

Windows에서 subprocess는 stdin을 비워 두면(None) 부모의 표준 입력 핸들을 자식에게 물려주려고 복제한다
(DuplicateHandle). 콘솔 없이 뜬 앱, 다른 프로그램이 핸들을 닫은 채 띄운 앱에서는 그 핸들이 이미 무효라
`WinError 6/50`으로 **띄우기 자체가 실패**한다(실측: 이 PC의 시험 실행). 출력도 입력도 정하지 않은 호출은
복제를 하지 않아서 괜찮다 - 출력(stdout/stderr/capture_output)을 받는 호출만 본다.

실제 사고였던 곳: 명령 실행을 F10으로 멈출 때의 `taskkill`이 이렇게 실패하면 except가 삼켜서, 멈춘 줄 아는
PowerShell 명령이 뒤에서 계속 돌았다.

git ls-files 대신 파일을 직접 훑는다 - 이 검사 자체가 하위 프로그램 때문에 흔들리면 안 된다.
"""
import ast
import os

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SKIP_DIRS = {"tests", "_archive_dead_code", ".git", ".claude", "node_modules", "build", "dist", "__pycache__",
             "venv", ".venv", "frontend", "docs", "saves"}
SKIP_FILES = {"macro_core_backup.py"}
CALLS = {"Popen", "run", "check_output", "check_call", "call"}
OUTPUT_KEYS = {"stdout", "stderr", "capture_output"}


def _sources():
    for base, dirs, files in os.walk(ROOT):
        dirs[:] = [d for d in dirs if d not in SKIP_DIRS and not d.startswith("ui_review")]
        for name in files:
            if name.endswith(".py") and name not in SKIP_FILES:
                yield os.path.join(base, name)


def _is_subprocess_call(node):
    func = node.func
    return (isinstance(func, ast.Attribute) and func.attr in CALLS and isinstance(func.value, ast.Name)
            and func.value.id in ("subprocess", "_subprocess", "sp"))


def _test_sources():
    tests = os.path.join(ROOT, "tests")
    for name in sorted(os.listdir(tests)):
        if name.endswith(".py"):
            yield os.path.join(tests, name)


def test_출력을_받는_하위_프로그램_호출은_표준_입력을_정한다():
    bad = _missing_stdin(_sources())
    assert not bad, "출력을 받으면서 stdin을 정하지 않은 호출: " + ", ".join(bad)


def test_시험도_하위_프로그램을_띄울_때_표준_입력을_정한다():
    """시험 쪽 node 호출에서 stdin이 빠져 전체 실행 중 WinError 6/50이 한 번씩 났다(2026-12-05 실측, 8개 실패)."""
    bad = _missing_stdin(_test_sources())
    assert not bad, "출력을 받으면서 stdin을 정하지 않은 시험 호출: " + ", ".join(bad)


def _missing_stdin(paths):
    bad = []
    for path in paths:
        try:
            tree = ast.parse(open(path, encoding="utf-8").read(), filename=path)
        except (SyntaxError, UnicodeDecodeError):
            continue
        for node in ast.walk(tree):
            if not isinstance(node, ast.Call) or not _is_subprocess_call(node):
                continue
            keys = {k.arg for k in node.keywords}
            if None in keys:            # **kwargs - 모양을 알 수 없다(agent_cli는 kwargs에 stdin을 넣는다)
                continue
            gives_output = any(k.arg in OUTPUT_KEYS and not (isinstance(k.value, ast.Constant) and k.value.value in (None, False))
                               for k in node.keywords)
            if gives_output and "stdin" not in keys and "input" not in keys:
                bad.append(f"{os.path.relpath(path, ROOT)}:{node.lineno}")
    return bad


def test_검사기가_빠뜨린_호출을_실제로_찾는다():
    tree = ast.parse("import subprocess\nsubprocess.run(['x'], capture_output=True)\n"
                     "subprocess.run(['y'], capture_output=True, stdin=subprocess.DEVNULL)\n"
                     "subprocess.Popen(['z'])\n")
    found = [n.lineno for n in ast.walk(tree) if isinstance(n, ast.Call) and _is_subprocess_call(n)
             and any(k.arg in OUTPUT_KEYS for k in n.keywords) and "stdin" not in {k.arg for k in n.keywords}]
    assert found == [2]
