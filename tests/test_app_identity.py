# SPDX-FileCopyrightText: 2026 ORNel
# SPDX-License-Identifier: GPL-3.0-only
"""AI 앱 설정에 적는 Ornel 실행 경로가 **업데이트 뒤에도 살아 있는가.**

마이크로소프트 스토어로 설치하면 exe는 버전 번호가 붙은 폴더에 들어가고, 업데이트하면 그 폴더가
지워진다. 예전 코드는 연결을 저장할 때 실행 중인 exe 경로(sys.executable)를 그대로 적었다 -
스토어 설치본에서는 **업데이트 한 번에 Claude·Codex 연결이 조용히 끊긴다.** AI 앱은 Ornel 도구가
안 뜰 뿐 이유를 말하지 않는다. 그래서 스토어 설치본은 명세서에 선언한 실행 별칭
(%LOCALAPPDATA%\\Microsoft\\WindowsApps\\Ornel.exe - 버전과 무관하게 같은 자리)을 적는다.

진짜 스토어 설치는 흉내낸다: 패키지 이름 확인과 LOCALAPPDATA를 바꿔 끼운다.
"""
import json
import os
import sys
import tempfile
from contextlib import contextmanager

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

import app_identity


@contextmanager
def _installed_as(kind, alias_exists=True):
    """kind: 'source'(소스 실행) | 'zip'(압축본 exe) | 'store'(스토어 설치본)."""
    local = tempfile.mkdtemp(prefix="ornel_identity_")
    alias = os.path.join(local, "Microsoft", "WindowsApps", "Ornel.exe")
    if alias_exists:
        os.makedirs(os.path.dirname(alias))
        open(alias, "wb").close()
    saved = (getattr(sys, "frozen", None), sys.executable, os.environ.get("LOCALAPPDATA"),
             app_identity.package_full_name)
    fake_exe = r"C:\Program Files\WindowsApps\Ornel_1.0.0.0_x64__abc\Ornel\Ornel.exe"
    try:
        if kind == "source":
            if hasattr(sys, "frozen"):
                del sys.frozen
        else:
            sys.frozen = True
            sys.executable = fake_exe
        os.environ["LOCALAPPDATA"] = local
        app_identity.package_full_name = (
            (lambda: "Ornel_1.0.0.0_x64__abc") if kind == "store" else (lambda: None))
        yield {"alias": alias, "exe": fake_exe}
    finally:
        frozen, sys.executable, old_local, app_identity.package_full_name = saved
        if frozen is None:
            if hasattr(sys, "frozen"):
                del sys.frozen
        else:
            sys.frozen = frozen
        if old_local is None:
            os.environ.pop("LOCALAPPDATA", None)
        else:
            os.environ["LOCALAPPDATA"] = old_local


# ── 어떤 경로를 고르는가 ──────────────────────────────────────────────────
def test_스토어_설치본은_버전_폴더가_아니라_실행_별칭을_적는다():
    with _installed_as("store") as paths:
        command, prefix = app_identity.stable_launch_command(ROOT)
        assert command == paths["alias"] and prefix == [], command
        assert "_1.0.0.0_" not in command


def test_별칭을_꺼_둔_스토어_설치본은_지금_경로로_물러난다():
    """사용자가 Windows 설정 → 앱 실행 별칭에서 끌 수 있다. 없는 파일을 적으면 지금 당장 안 된다."""
    with _installed_as("store", alias_exists=False) as paths:
        assert app_identity.stable_launch_command(ROOT) == (paths["exe"], [])


def test_압축본은_실행_중인_exe를_적는다():
    """압축본에는 별칭이 없다. 다른 스토어 앱의 별칭 파일이 우연히 있어도 따라가면 안 된다."""
    with _installed_as("zip") as paths:
        assert app_identity.stable_launch_command(ROOT) == (paths["exe"], [])


def test_소스_실행은_파이썬과_main_app을_적는다():
    with _installed_as("source"):
        command, prefix = app_identity.stable_launch_command(ROOT)
        assert command == sys.executable
        assert prefix == [os.path.join(ROOT, "main_app.py")], prefix


def test_패키지_확인이_이_PC에서_터지지_않는다():
    """개발 PC(패키지 아님)에서 진짜 Windows API를 불러도 None이어야 한다."""
    assert app_identity.package_full_name() is None


# ── 연결 저장과 설정 출력이 같은 답을 쓴다 ──────────────────────────────────
def test_연결_저장과_설정_출력이_둘_다_별칭을_적는다():
    """따로 판단하면 한쪽만 고쳐지고 다른 쪽이 옛 경로를 적는다."""
    import agent_cli
    from backend.agent_connections import AgentConnectionManager
    with _installed_as("store") as paths:
        manager = AgentConnectionManager(tempfile.mkdtemp(prefix="ornel_conn_"), ROOT)
        assert manager._command() == (paths["alias"], ["--agent-mcp"])
        server = agent_cli._config()["mcpServers"]["ornel"]
        assert (server["command"], server["args"]) == (paths["alias"], ["--agent-mcp"]), server


def test_실제로_AI_앱_설정_파일에_별칭이_들어간다():
    from backend.agent_connections import AgentConnectionManager
    with _installed_as("store") as paths:
        manager = AgentConnectionManager(tempfile.mkdtemp(prefix="ornel_conn_"), ROOT)
        folder = tempfile.mkdtemp(prefix="ornel_agent_cfg_")
        claude = os.path.join(folder, "claude_desktop_config.json")
        manager._install_claude(claude, "claude")
        assert json.load(open(claude, encoding="utf-8"))["mcpServers"]["ornel"]["command"] == paths["alias"]
        codex = os.path.join(folder, "config.toml")
        manager._install_codex(codex, "codex")
        assert json.dumps(paths["alias"]) in open(codex, encoding="utf-8").read()


# ── AI가 앱을 자동으로 켤 때 ──────────────────────────────────────────────
def test_AI가_자동으로_켤_때_스토어_설치본은_별칭으로_켠다():
    """버전 폴더의 exe를 직접 켜면 그 창이 스토어 신분을 물려받는다는 보장이 없다. 신분 없이 켜진
    창에서 '연결'을 누르면 별칭 대신 버전 폴더 경로가 적혀 다음 업데이트 때 연결이 끊긴다."""
    import agent_cli
    with _installed_as("store") as paths:
        command, cwd = agent_cli.AgentClient._app_command()
        assert command == [paths["alias"]], command
        assert cwd == os.path.dirname(paths["exe"]), cwd


def test_AI가_자동으로_켤_때_압축본과_소스는_예전과_같다():
    import agent_cli
    with _installed_as("zip") as paths:
        assert agent_cli.AgentClient._app_command() == ([paths["exe"]], os.path.dirname(paths["exe"]))
    with _installed_as("source"):
        command, cwd = agent_cli.AgentClient._app_command()
        assert command == [sys.executable, os.path.join(ROOT, "main_app.py")], command
        assert cwd == ROOT, cwd
