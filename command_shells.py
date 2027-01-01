# SPDX-FileCopyrightText: 2026 ORNel
# SPDX-License-Identifier: GPL-3.0-only
"""🖥 명령 실행이 쓰는 셸 - 이름·보일 이름·찾기·실행 모양을 한 곳에 둔다(2026-12-15).

예전엔 엔진·서버·스크립트·간단 단계·AI 기록 변환이 저마다 셸 목록을 들고 있었다. 하나만 늘리면 "만들 수는 있는데
실행이 안 되는" 매크로가 생기므로 모두 여기를 본다.

powershell·cmd는 Windows에 늘 있다. bash(Git Bash)와 pwsh(PowerShell 7)는 **따로 설치해야** 하므로 실행할 때 찾고,
없으면 다른 셸로 몰래 바꾸지 않고 실패로 알린다 - 문법이 달라 결과가 달라진다.
"""
import os
import re
import shutil

NAMES = ("powershell", "cmd", "bash", "pwsh")
LABELS = {"powershell": "PowerShell", "cmd": "CMD", "bash": "Git Bash", "pwsh": "PowerShell 7"}
_POWERSHELL = ("-NoProfile", "-NonInteractive", "-Command")
# PowerShell 문법을 쓰는 셸(따옴표 규칙이 같다)
POWERSHELL_FAMILY = ("powershell", "pwsh")


class ShellMissing(OSError):
    pass


def _existing(paths):
    return next((p for p in paths if p and os.path.isfile(p)), None)


def find(shell):
    """실행 파일 경로. powershell·cmd는 이름 그대로, 없으면 None."""
    if shell in ("powershell", "cmd"):
        return shell + ".exe"
    roots = [os.environ.get(k) for k in ("ProgramFiles", "ProgramW6432", "ProgramFiles(x86)")]
    local = os.environ.get("LOCALAPPDATA")
    if shell == "bash":
        # PATH의 bash는 쓰지 않는다 - Windows에는 같은 이름의 WSL(다른 리눅스 환경)이 먼저 잡힌다.
        found = _existing([os.path.join(r, "Git", "bin", "bash.exe") for r in roots if r]
                          + ([os.path.join(local, "Programs", "Git", "bin", "bash.exe")] if local else []))
        if found:
            return found
        git = shutil.which("git")               # 다른 곳에 깐 Git: …\\cmd\\git.exe 옆의 …\\bin\\bash.exe
        return _existing([os.path.join(os.path.dirname(os.path.dirname(git)), "bin", "bash.exe")]) if git else None
    if shell == "pwsh":
        return _existing([os.path.join(r, "PowerShell", "7", "pwsh.exe") for r in roots if r]) or shutil.which("pwsh")
    return None


MULTILINE_CMD = ("CMD는 여러 줄 명령의 첫 줄만 실행합니다. '실행 환경'에서 PowerShell을 선택하거나, "
                 "명령을 &&로 연결해 한 줄로 입력하세요.")


def multiline_cmd(shell, command):
    """CMD에 여러 줄을 넘겼는가(앞뒤 빈 줄과, 둘째 줄부터의 설명 줄은 세지 않는다). 첫 줄만 실행되고 종료 코드는 0이라
    성공으로 보였다(2027-01-02)."""
    rest = re.split(r"[\r\n]+", str(command or "").strip())[1:]
    return shell == "cmd" and any(line.strip() and not re.match(r"\s*@?(rem\b|::)", line, re.I) for line in rest)


def launch(shell, command):
    """(실행 인자, 표준 입력으로 넣을 글 또는 None)."""
    if multiline_cmd(shell, command):
        raise ValueError(MULTILINE_CMD)
    exe = find(shell)
    if not exe:
        raise ShellMissing(f"이 PC에 {LABELS.get(shell, shell)}이(가) 없습니다 - "
                           + ("Git for Windows를 설치하세요" if shell == "bash" else "PowerShell 7을 설치하세요"))
    if shell == "cmd":
        # cmd는 명령줄을 **글 그대로** 넘긴다. 목록으로 넘기면 파이썬이 안쪽 큰따옴표를 \"로 바꾸는데
        # cmd는 그 표기를 모른다 - `echo "a b"`가 \"a b\"로 찍히고, 따옴표로 감싼 경로를 쓰는 명령은
        # 아예 결과가 비었다(실측). /s: 바깥 따옴표 한 쌍만 벗기고 안쪽은 손대지 않는다.
        return f'cmd.exe /d /s /c "{command.strip()}"', None
    if shell == "bash":
        # 명령을 표준 입력으로 넘긴다: 여러 줄·따옴표·긴 명령(명령줄 한도 3만 자)이 그대로 간다.
        return [exe, "-c", 'eval "$(cat)"'], command.replace("\r\n", "\n")
    # -NoProfile: 사용자 프로필 스크립트가 출력에 섞이는 것을 막는다(그러면 결과를
    #             파싱할 수 없다). -NonInteractive: 뭔가 물어보며 매달리지 않게.
    # -ExecutionPolicy Bypass는 쓰지 않는다: -Command에는 실행 정책이 거의 걸리지 않아 필요가 없고, 백신·스토어
    # 심사가 의심하는 표지다(launch-ornel.cmd도 같은 이유로 뺐다).
    return [exe, *_POWERSHELL, command], None
