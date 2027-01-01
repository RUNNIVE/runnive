# SPDX-FileCopyrightText: 2026 ORNel
# SPDX-License-Identifier: GPL-3.0-only
"""보안 점검 2번(2026-11-29): ▶️ 프로그램 실행이 셸인지 **이름만** 봤다.

`explorer.exe run.bat`, `wt.exe powershell -c …`, `hh.exe …`처럼 인자로 셸·스크립트를 넘기면 '셸 아님'으로 지나가,
AI 실행의 '명령은 매번 사람 확인'을 돌아갈 수 있었다. 이제 인자에 셸 프로그램 이름이 있거나,
여는 프로그램(explorer)에 스크립트 파일을 넘기면 셸로 본다. 문서·폴더·주소를 여는 평범한 실행은 그대로 셸이 아니다.
"""
import pytest

from backend.agent_run_approvals import is_shell_action
from backend.launch_safety import launch_script_reason


def test_낱말_중간의_따옴표로_셸_이름을_숨기지_못한다():
    for path, args in (("wt.exe", 'pow"ershell" -c dir'), ("wt.exe", '"power"shell -c dir'), ("explorer.exe", 'C:\\a\\run.b"at"')):
        assert launch_script_reason({"type": "launch", "path": path, "args": args}), args


def _launch(path, args=""):
    return {"type": "launch", "path": path, "args": args}


@pytest.mark.parametrize("path,args", [
    ("explorer.exe", r"C:\x\run.bat"),
    ("explorer.exe", '"C:\\my files\\run.ps1"'),
    ("wt.exe", "powershell -c calc"),
    ("hh.exe", "evil.chm"),
    ("C:/tools/app.exe", "--run=cmd.exe"),
    ("myapp.exe", '"C:\\Program Files\\PowerShell\\7\\pwsh.exe" -c 1'),
    ("cmd.exe", ""),
    (r"C:\x\run.bat", ""),
])
def test_인자로_셸을_넘기면_셸이다(path, args):
    assert is_shell_action(_launch(path, args)), (path, args)
    assert launch_script_reason(_launch(path, args)), (path, args)


@pytest.mark.parametrize("path,args", [
    ("notepad.exe", r"C:\x\run.bat"),            # 메모장으로 스크립트를 '여는' 것은 실행이 아니다
    ("code.exe", r"C:\p\a.py"),
    ("explorer.exe", r"C:\Users\me\Documents"),
    ("chrome.exe", "https://example.com"),
    ("notepad.exe", ""),
])
def test_평범한_실행은_셸이_아니다(path, args):
    assert not is_shell_action(_launch(path, args)), (path, args)
