# SPDX-FileCopyrightText: 2026 ORNel
# SPDX-License-Identifier: GPL-3.0-only
"""▶️ 프로그램 실행이 **명령 창·스크립트를 태우는가**를 정하는 한 곳.

AI가 돌리는 실행에서 셸은 매번 사람이 확인한다(backend/agent_run_approvals.is_shell_action). 이름만 보면
`explorer.exe run.bat`, `wt.exe powershell …`처럼 돌아갈 수 있어 인자까지 본다. 목록은 여기 하나만 둔다.
"""

from __future__ import annotations

import os
import re
from typing import Any, List, Optional

# 이름이 무엇이든 셸·스크립트 실행으로 보는 프로그램.
SCRIPT_HOSTS = frozenset({
    "powershell.exe", "pwsh.exe", "cmd.exe", "powershell_ise.exe", "wscript.exe", "cscript.exe", "mshta.exe",
    "rundll32.exe", "regsvr32.exe", "msiexec.exe", "bash.exe", "wsl.exe", "conhost.exe", "forfiles.exe",
    "schtasks.exe", "certutil.exe", "bitsadmin.exe", "python.exe", "pythonw.exe", "py.exe", "node.exe",
    "reg.exe", "sc.exe", "wmic.exe", "installutil.exe", "regasm.exe", "msbuild.exe",
    # 2026-11-29 보안 점검 2번: 인자로 명령을 받아 돌리거나 스크립트를 여는 Windows 기본 프로그램
    "wt.exe", "hh.exe", "pcalua.exe", "scriptrunner.exe", "msdt.exe", "cmstp.exe", "odbcconf.exe", "mmc.exe",
    "runas.exe", "presentationhost.exe", "infdefaultinstall.exe", "at.exe",
})
# 넘겨받은 파일을 그 종류에 맞게 '실행'하는 여는 프로그램 - 인자에 스크립트 파일이 있으면 그 스크립트를 실행한 것과 같다.
SCRIPT_OPENERS = frozenset({"explorer.exe", "explorer"})
SCRIPT_EXTENSIONS = (".bat", ".cmd", ".ps1", ".psm1", ".vbs", ".vbe", ".js", ".jse", ".wsf", ".wsh", ".hta",
                     ".lnk", ".url", ".msi", ".msc", ".scr", ".com", ".pif", ".reg", ".cpl", ".appref-ms", ".py", ".pyw")


def _windows_name(text: str) -> str:
    """Windows가 실제로 여는 이름 - 끝의 마침표·공백은 Windows가 떼고 연다(`cmd.exe.` = cmd.exe, 2026-12-01 보안 검토)."""
    return str(text or "").rstrip(". ")


def launch_target_name(action: Any) -> str:
    """▶️ 프로그램 실행이 여는 것의 파일 이름(소문자). 경로가 비었으면 ""."""
    raw = str((action or {}).get("path") or "").strip().strip('"').strip("'")
    return _windows_name(os.path.basename(raw.replace("/", "\\"))).casefold()


def _arg_tokens(args: str) -> List[str]:
    """인자 글을 낱말로(따옴표는 벗긴다). 셸 문법을 흉내 내지 않고, 파일·프로그램 이름처럼 보이는 조각만 본다."""
    import shlex
    text = str(args or "")
    try:
        parts = shlex.split(text, posix=False)
    except ValueError:
        parts = text.split()
    out = []
    # Windows는 낱말 중간의 따옴표를 떼고 읽는다(pow"ershell" = powershell) - 그렇게 나눈 낱말도 함께 본다.
    parts += re.findall(r'(?:"[^"]*"?|[^\s"])+', text)
    for part in parts:
        for piece in re.split(r"[=,;]", part.replace('"', "").strip().strip("'")):
            piece = piece.strip().strip("'")
            if piece:
                out.append(_windows_name(os.path.basename(piece.replace("/", "\\"))).casefold())
    return out


def launch_script_reason(action: Any) -> Optional[str]:
    """▶️ 프로그램 실행이 셸·스크립트를 태우는가 - 태우면 그 이름(아니면 None). AI 실행의
    '매번 확인'(backend/agent_run_approvals.is_shell_action)이 이 판정을 쓴다.

    예전엔 **여는 프로그램 이름만** 봤다(2026-11-29 보안 점검 2번). 그래서 `explorer.exe run.bat`,
    `wt.exe powershell -c …`처럼 인자로 셸·스크립트를 넘기면 '셸 아님'으로 지나갔다. 이제 인자에 셸 프로그램 이름이
    있거나, 여는 프로그램(explorer)에 스크립트 파일을 넘기면 셸로 본다."""
    name = launch_target_name(action)
    if not name:
        return None
    hosts = SCRIPT_HOSTS | {n[:-4] for n in SCRIPT_HOSTS}
    if name in hosts or name.endswith(SCRIPT_EXTENSIONS):
        return name
    for token in _arg_tokens((action or {}).get("args") or ""):
        if token in hosts:
            return f"{name} → {token}"
        if name in SCRIPT_OPENERS and token.endswith(SCRIPT_EXTENSIONS):
            return f"{name} → {token}"
    return None
