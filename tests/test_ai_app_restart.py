# SPDX-FileCopyrightText: 2026 ORNel
# SPDX-License-Identifier: GPL-3.0-only
"""🔄 AI 앱 다시 시작(2026-11-25, "껐다 켜도 연결이 적용이 안 된다").

Claude Desktop·Codex 앱은 창을 닫아도 트레이에 남아 꺼지지 않는다. Ornel이 대신 완전히 끄고 같은 설치본을 다시 켠다.
지키는 것:
  - 그 앱만 고른다(스토어판·설치 파일판 위치). 터미널의 Claude Code·Codex, Claude Desktop 안의 Claude Code는 고르지 않는다
  - 같은 설치 폴더라도 앱 본체 밑이 아니면(터미널에서 실행 별칭으로 켠 것·서비스) 끄지 않는다
  - 딸린 것까지 통째로 끄지 않는다(Ornel이 AI 앱 밑에서 켜졌으면 Ornel 자신이 꺼진다) - 본체 먼저, 하나씩, 자기 자신은 빼고
  - 다 꺼진 뒤에만 다시 켠다. 안 꺼지면 켜지 않고 그렇다고 알린다
  - 스토어판은 앱 ID(shell:AppsFolder)로 켠다 - WindowsApps 안의 exe를 바로 켜면 막힌다
  - 앱 창에서만 부를 수 있다(AI·원격에서 사용자의 AI 작업을 멈추지 못하게)
"""
import os

import pytest

from backend import ai_app_restart as r

STORE = r"C:\Program Files\WindowsApps\Claude_6.28899.6.0_x64__pzs8sxrjxfjjc\app\Claude.exe"
CODE_IN_DESKTOP = r"C:\Users\u\AppData\Local\Claude-Data\claude_pzs8sxrjxfjjc\claude-code\2.1.330\x\claude.exe"
CLI = r"C:\Users\u\.local\bin\claude.exe"
MANIFEST = ('<Package><Applications><Application Id="Claude" Executable="app\\Claude.exe" EntryPoint="x">'
            '<Application Id="SshAskpass" Executable="app\\resources\\claude-ssh-askpass.exe"></Applications></Package>')
CODEX_DIR = r"C:\Program Files\WindowsApps\OpenAI.Codex_26.1120.5083.0_x64__2p2nqsd0c76g0\app" + "\\"
CODEX_MANIFEST = ('<Package><Applications><Application Id="App" Executable="app/ChatGPT.exe" EntryPoint="x">'
                  '<Application Id="CodexCoreCommandRunner" Executable="app/resources/codex-command-runner.exe">'
                  '</Applications></Package>')


def _world():
    procs = [(100, 50, "Claude.exe"), (101, 100, "Claude.exe"), (102, 100, "claude.exe"),
             (200, 101, "claude.exe"),           # Claude Desktop 안의 Claude Code
             (300, 40, "claude.exe"),            # 터미널의 Claude Code
             (400, 101, "python.exe")]           # Ornel 연결 프로그램 등
    paths = {100: STORE, 101: STORE, 102: STORE, 200: CODE_IN_DESKTOP, 300: CLI}
    return procs, paths


def test_Claude_Desktop만_고른다():
    procs, paths = _world()
    found = r.find_claude_desktop(snapshot=lambda: procs, image_path=lambda pid: paths.get(pid, ""))
    assert found == {"pids": [100, 101, 102], "roots": [100], "exe": STORE}
    assert r.find_claude_desktop(snapshot=lambda: [(300, 40, "claude.exe")], image_path=lambda pid: CLI) is None


def test_Codex_앱만_고른다_서비스와_터미널_codex는_남긴다():
    procs = [(10, 5, "ChatGPT.exe"), (11, 10, "ChatGPT.exe"), (12, 11, "codex.exe"),
             (13, 12, "codex-code-mode-host.exe"),
             (20, 700, "codex-windows-sandbox-service.exe"),   # 서비스 - 본체 밑이 아니다
             (30, 800, "codex.exe"),                           # 터미널에서 별칭으로 켠 같은 폴더의 codex
             (31, 801, "codex.exe"),                           # npm으로 깐 터미널 codex
             (40, 12, "python.exe")]                           # Ornel 연결 프로그램
    paths = {10: CODEX_DIR + "ChatGPT.exe", 11: CODEX_DIR + "ChatGPT.exe", 12: CODEX_DIR + r"resources\codex.exe",
             13: CODEX_DIR + r"resources\codex-code-mode-host.exe",
             20: CODEX_DIR + r"resources\codex-windows-sandbox-service.exe",
             30: CODEX_DIR + r"resources\codex.exe", 31: r"C:\Users\u\AppData\Roaming\npm\codex.exe"}
    found = r.find_app("codex", snapshot=lambda: procs, image_path=lambda pid: paths.get(pid, ""))
    assert found == {"pids": [10, 11, 12, 13], "roots": [10], "exe": CODEX_DIR + "ChatGPT.exe"}
    # 본체가 없으면(남은 것만 있으면) 꺼진 것으로 본다
    assert r.find_app("codex", snapshot=lambda: [p for p in procs if p[0] not in (10, 11)],
                      image_path=lambda pid: paths.get(pid, "")) is None


def test_켜져_있는지_한_번에_본다():
    procs, paths = _world()
    seen = []

    def image_path(pid):
        seen.append(pid)
        return paths.get(pid, "")

    apps = r.running_apps(snapshot=lambda: procs, image_path=image_path)
    assert apps == {"claude": {"label": "Claude Desktop", "running": True},
                    "codex": {"label": "Codex 앱", "running": False}}
    assert len(seen) == len(set(seen)), "같은 프로그램의 경로를 두 번 확인하지 않는다"
    assert 400 not in seen, "후보 이름이 아닌 프로그램은 경로도 확인하지 않는다"
    # 훑기가 실패해도 화면은 열린다
    assert r.running_apps(snapshot=lambda: (_ for _ in ()).throw(OSError()))["claude"]["running"] is False


def test_다시_켤_방법():
    assert r.launch_target(STORE, read_manifest=lambda p: MANIFEST) == ("appsfolder", "Claude_pzs8sxrjxfjjc!Claude")
    # 매니페스트를 못 읽어도 기본 앱 ID로
    assert r.launch_target(STORE, read_manifest=lambda p: (_ for _ in ()).throw(OSError())) == ("appsfolder", "Claude_pzs8sxrjxfjjc!Claude")
    # Codex 매니페스트는 빗금(/)을 쓴다
    assert r.launch_target(CODEX_DIR + "ChatGPT.exe", read_manifest=lambda p: CODEX_MANIFEST) == (
        "appsfolder", "OpenAI.Codex_2p2nqsd0c76g0!App")
    installer = r"C:\Users\u\AppData\Local\AnthropicClaude\app-0.9.1\claude.exe"
    kind, value = r.launch_target(installer)
    assert kind == "exe" and value in (installer, os.path.join(r"C:\Users\u\AppData\Local\AnthropicClaude", "claude.exe"))
    assert r.launch_target(CLI) is None


def test_본체부터_하나씩_끄고_다_꺼진_뒤_켠다(monkeypatch):
    calls, alive = [], {"on": True}
    found = {"pids": [100, 101, 102], "roots": [100], "exe": STORE}
    monkeypatch.setattr(r, "launch_target", lambda exe: ("appsfolder", "Claude_pzs8sxrjxfjjc!Claude"))

    def kill(pid):
        calls.append(("kill", pid))
        if pid == 102:
            alive["on"] = False

    res = r.restart_claude_desktop(find=lambda: found if alive["on"] else None, kill=kill,
                                   launch=lambda t: calls.append(("launch", t)), sleep=lambda s: None)
    assert res["status"] == "ok"
    assert calls == [("kill", 100), ("kill", 101), ("kill", 102), ("launch", ("appsfolder", "Claude_pzs8sxrjxfjjc!Claude"))]


def test_자기_자신은_끄지_않는다(monkeypatch):
    killed = []
    me = os.getpid()
    found = {"pids": [100, me], "roots": [100], "exe": STORE}
    state = {"n": 0}

    def find():
        state["n"] += 1
        return found if state["n"] == 1 else None

    r.restart_claude_desktop(find=find, kill=killed.append, launch=lambda t: None, sleep=lambda s: None)
    assert killed == [100]


def test_안_꺼지면_켜지_않는다():
    launched = []
    found = {"pids": [100], "roots": [100], "exe": STORE}
    res = r.restart_claude_desktop(find=lambda: found, kill=lambda pid: None, launch=launched.append,
                                   sleep=lambda s: None, wait_seconds=1)
    assert res["status"] == "error" and "트레이" in res["message"] and not launched
    res = r.restart_app("codex", find=lambda: {"pids": [10], "roots": [10], "exe": CODEX_DIR + "ChatGPT.exe"},
                        kill=lambda pid: None, launch=launched.append, sleep=lambda s: None, wait_seconds=1)
    assert res["status"] == "error" and "Codex" in res["message"] and not launched


def test_꺼져_있으면_끄지도_켜지도_않는다():
    for app in r.APPS:
        res = r.restart_app(app, find=lambda: None, kill=lambda pid: pytest.fail("끄면 안 됨"),
                            launch=lambda t: pytest.fail("켜면 안 됨"))
        assert res["status"] == "not_running" and r.APPS[app]["label"] in res["message"]


def test_딸린_것까지_통째로_끄지_않는다():
    src = open(r.__file__, encoding="utf-8").read()
    assert '"/T"' not in src and "taskkill" not in src.replace("taskkill /T", "")


def test_앱_창에서만_부르고_다시_켤_수_있는_앱만_받는다(monkeypatch):
    import backend.server as server
    called = []
    monkeypatch.setattr(server.ai_app_restart, "restart_app", lambda app: called.append(app) or {"status": "ok"})
    monkeypatch.setattr(server, "_not_desktop_window", lambda request: {"status": "error", "message": "앱 창에서만"})
    assert server.restart_agent_app("claude", None)["status"] == "error" and not called
    monkeypatch.setattr(server, "_not_desktop_window", lambda request: None)
    assert server.restart_agent_app("claude_code", None)["status"] == "error" and not called
    assert server.restart_agent_app("generic", None)["status"] == "error" and not called
    assert server.restart_agent_app("claude", None)["status"] == "ok"
    assert server.restart_agent_app("codex", None)["status"] == "ok"
    assert called == ["claude", "codex"]


def test_연결_목록에_켜져_있는지가_실린다(monkeypatch):
    import backend.server as server
    monkeypatch.setattr(server.agent_connections, "list", lambda: {"clients": [
        {"client_id": "claude"}, {"client_id": "codex"}, {"client_id": "claude_code"}], "count": 3})
    monkeypatch.setattr(server.ai_app_restart, "running_apps", lambda: {
        "claude": {"label": "Claude Desktop", "running": True}, "codex": {"label": "Codex 앱", "running": False}})
    clients = {c["client_id"]: c for c in server.list_agent_connections()["clients"]}
    assert clients["claude"]["app_restart"]["running"] is True
    assert clients["codex"]["app_restart"]["running"] is False
    assert "app_restart" not in clients["claude_code"]
    # 훑기가 터져도 목록은 나온다
    monkeypatch.setattr(server.ai_app_restart, "running_apps", lambda: (_ for _ in ()).throw(RuntimeError()))
    assert len(server.list_agent_connections()["clients"]) == 3
