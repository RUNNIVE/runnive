# SPDX-FileCopyrightText: 2026 ORNel
# SPDX-License-Identifier: GPL-3.0-only
"""AI 앱 플러그인의 Ornel 실행기가 **스토어 설치본을 찾고**, 통로를 더럽히지 않는가.

플러그인 두 개(Codex의 launch-ornel.cmd, Claude의 server/index.js)는 Ornel.exe를 정해진 자리에서
찾는다. 예전 목록에는 스토어 설치 자리가 없어서 스토어로 설치한 사람은 "Ornel.exe를 찾지
못했습니다"만 봤다. 스토어 설치본은 실행 별칭(%LOCALAPPDATA%\\Microsoft\\WindowsApps\\Ornel.exe)으로 찾는다.

Codex 실행기는 원래 PowerShell 스크립트였고 `-ExecutionPolicy Bypass`로 켰다. 그 옵션은 백신과
스토어 심사가 의심하는 옵션이라 cmd로 바꿨다.

진짜 Ornel 대신 **Windows 기본 프로그램**을 Ornel.exe 이름으로 복사해 둔다. 모르는 인자
(--agent-mcp)를 받으면 choice.exe는 255, findstr.exe는 2로 끝난다 - 그 종료 코드로 어느 자리의
Ornel.exe가 켜졌는지 안다. (글자로는 못 가린다: 이름을 바꾸면 안내문 파일(.mui)을 못 찾아 아무 말도
안 한다 - 실측.)
"""
import os
import shutil
import subprocess
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SYSTEM32 = os.path.join(os.environ.get("SystemRoot", r"C:\Windows"), "System32")
CMD_LAUNCHER = os.path.join(ROOT, "integrations", "codex", "ornel", "scripts", "launch-ornel.cmd")
NODE_LAUNCHER = os.path.join(ROOT, "integrations", "claude", "ornel-mcpb", "server", "index.js")
NODE = shutil.which("node")

# (복사할 프로그램, 그 프로그램이 --agent-mcp를 받고 끝나는 코드)
STORE_SIGN = ("choice", 255)   # 스토어 별칭 자리에 둘 것
DECOY = ("findstr", 2)         # 다른 자리에 둘 미끼


def _plant(path, sign):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    shutil.copyfile(os.path.join(SYSTEM32, sign[0] + ".exe"), path)


def _pc(store=False, on_path=False, programs=False):
    """가짜 사용자 PC 환경. 켜진 Ornel이 무엇인지 알아볼 수 있게 자리마다 다른 프로그램을 둔다."""
    base = tempfile.mkdtemp(prefix="ornel_launch_")
    local = os.path.join(base, "Local")
    path_dir = os.path.join(base, "bin")
    os.makedirs(path_dir)
    if store:
        _plant(os.path.join(local, "Microsoft", "WindowsApps", "Ornel.exe"), STORE_SIGN)
    if on_path:
        _plant(os.path.join(path_dir, "Ornel.exe"), DECOY)
    if programs:
        _plant(os.path.join(local, "Programs", "Ornel", "Ornel.exe"), DECOY)
    env = {k: v for k, v in os.environ.items() if k.upper() not in ("ORNEL_EXECUTABLE", "PATH", "LOCALAPPDATA")}
    env.update(LOCALAPPDATA=local, PATH=path_dir + os.pathsep + SYSTEM32,
               ProgramFiles=os.path.join(base, "ProgramFiles"))
    return env


def _run(launcher, env):
    if launcher == "cmd":
        args = [os.path.join(SYSTEM32, "cmd.exe"), "/d", "/c", CMD_LAUNCHER]
        cwd = os.path.dirname(os.path.dirname(CMD_LAUNCHER))
    else:
        args = [NODE, NODE_LAUNCHER]
        cwd = os.path.dirname(NODE_LAUNCHER)
    r = subprocess.run(args, env=env, cwd=cwd, capture_output=True, stdin=subprocess.DEVNULL, timeout=60)
    out = r.stdout.decode("cp949", "replace").lower()
    err = r.stderr.decode("utf-8", "replace")
    return r.returncode, out, err


def _which_ran(code):
    return {STORE_SIGN[1]: STORE_SIGN, DECOY[1]: DECOY}.get(code)


def _both():
    assert NODE, "node가 없어 Claude 실행기를 시험할 수 없다"
    return ("cmd", "node")


def test_스토어_설치본을_실행_별칭으로_찾는다():
    for launcher in _both():
        code, out, err = _run(launcher, _pc(store=True))
        assert "not found" not in err and "찾지 못했" not in err, (launcher, err)
        assert _which_ran(code) == STORE_SIGN, (launcher, code, out, err)


def test_스토어_별칭이_다른_자리보다_먼저다():
    """압축본이 남아 있는 PC에 스토어판을 설치했으면 스토어판(업데이트되는 쪽)을 켜야 한다."""
    for launcher in _both():
        code, out, err = _run(launcher, _pc(store=True, on_path=True, programs=True))
        assert _which_ran(code) == STORE_SIGN, (launcher, code, out, err)


def test_별칭이_없으면_예전처럼_PATH와_설치_폴더에서_찾는다():
    for launcher in _both():
        for env in (_pc(on_path=True), _pc(programs=True)):
            code, out, err = _run(launcher, env)
            assert _which_ran(code) == DECOY, (launcher, code, out, err)


def test_못_찾으면_이유를_말하고_통로에는_아무것도_안_쓴다():
    """AI 앱은 표준 출력을 JSON 통로로 읽는다. 안내문이 거기 섞이면 통로가 깨진다."""
    for launcher in _both():
        code, out, err = _run(launcher, _pc())
        assert code == 2, (launcher, code)
        assert out.strip() == "", (launcher, out)
        assert "Ornel.exe" in err, (launcher, err)


def test_켜진_Ornel의_종료_코드를_그대로_돌려준다():
    """실행기가 성공으로 바꿔 치면 AI 앱은 Ornel이 왜 꺼졌는지 모른다."""
    for launcher in _both():
        env = _pc(store=True)
        direct = subprocess.run([os.path.join(env["LOCALAPPDATA"], "Microsoft", "WindowsApps", "Ornel.exe"),
                                 "--agent-mcp"], capture_output=True, env=env, stdin=subprocess.DEVNULL).returncode
        code, _, _ = _run(launcher, env)
        assert direct != 0 and code == direct, (launcher, code, direct)


def test_Codex_실행기는_PowerShell_정책_우회를_쓰지_않는다():
    import json
    mcp = json.load(open(os.path.join(ROOT, "integrations", "codex", "ornel", ".mcp.json"), encoding="utf-8"))
    server = mcp["mcpServers"]["ornel"]
    joined = " ".join([server["command"], *server["args"]]).lower()
    assert "bypass" not in joined and "powershell" not in joined, joined
    assert not os.path.exists(os.path.join(ROOT, "integrations", "codex", "ornel", "scripts", "launch-ornel.ps1"))


def test_Claude_묶음_안의_실행기가_고친_파일과_같다():
    """폴더의 index.js만 고치고 .mcpb를 다시 안 묶으면 사용자에게는 옛 실행기가 간다."""
    import zipfile
    with zipfile.ZipFile(os.path.join(ROOT, "integrations", "claude", "ornel.mcpb")) as bundle:
        for name in ("server/index.js", "manifest.json"):
            packed = bundle.read(name)
            source = open(os.path.join(ROOT, "integrations", "claude", "ornel-mcpb", *name.split("/")), "rb").read()
            # 줄바꿈은 비교하지 않는다: 저장소는 LF인데 Windows의 git(core.autocrlf)은 작업본을 CRLF로 꺼낸다.
            # 묶음은 저장소 내용으로 만들므로, 줄바꿈까지 보면 고친 것이 없어도 Windows에서 늘 '다르다'가 된다.
            assert packed.replace(b"\r\n", b"\n") == source.replace(b"\r\n", b"\n"), \
                f".mcpb 안의 {name}이 폴더의 것과 다르다 - 다시 묶어야 한다"
