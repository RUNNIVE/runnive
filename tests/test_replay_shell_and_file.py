# SPDX-FileCopyrightText: 2026 ORNel
# SPDX-License-Identifier: GPL-3.0-only
"""AI가 돌린 Bash·PowerShell 7 명령과 파일 고치기를 그대로 다시 할 수 있는가(2026-12-15).

셸은 정말로 실행한다 - 따옴표·여러 줄·한글이 그대로 가는지는 실행해 봐야 안다.
"""
import os

import pytest

import command_shells
import script_format
from backend import server
from backend import simple_workflows as sw
from backend.agent_run_approvals import is_shell_action
from macro_core import MacroEngine, MacroTriggerException

needs_bash = pytest.mark.skipif(not command_shells.find("bash"), reason="Git Bash가 없는 PC")


def _engine():
    eng = MacroEngine()
    eng.is_running = True
    eng.failures = []
    eng._record_failure = lambda kind, message, **k: eng.failures.append((kind, message, k.get("detail", "")))
    eng._log_and_notify = lambda *a, **k: None
    eng.update_status = None
    return eng


def _run(command, shell="bash", variables=None, **extra):
    eng = _engine()
    eng.variables.update(variables or {})
    eng._run_command({"type": "run_command", "command": command, "shell": shell, "output_var": "결과",
                      "exit_code_var": "코드", "timeout": 30, **extra})
    return eng


# ------------------------------------------------------------------ 셸
def test_셸_목록은_한_곳에서만_정한다():
    assert MacroEngine.COMMAND_SHELLS is command_shells.NAMES
    assert server.COMMAND_SHELLS is command_shells.NAMES
    assert script_format._COMMAND_SHELLS is command_shells.NAMES
    assert set(command_shells.LABELS) == set(command_shells.NAMES)


@needs_bash
def test_bash_여러_줄_따옴표_한글이_그대로_간다():
    eng = _run("""cat <<'끝' | tr a-z A-Z\nhe said "hi" 가나\n끝\nprintf '%s|' "a b" 'c"d'; exit 3""")
    assert eng.variables["결과"].strip() == 'HE SAID "HI" 가나\na b|c"d|'
    assert eng.variables["코드"] == 3


@needs_bash
def test_bash_명령줄_한도보다_긴_명령도_간다():
    eng = _run("x='" + "가" * 40_000 + "'; echo ${}{#x}")
    assert eng.variables["결과"].strip() in ("40000", "120000")       # 글자 수 또는 바이트 수(로캘)


@needs_bash
def test_bash_작업_폴더에서_돈다(tmp_path):
    _run("echo ok > made.txt", working_dir=str(tmp_path))
    assert (tmp_path / "made.txt").read_text().strip() == "ok"


def test_없는_셸은_다른_셸로_바꾸지_않고_실패로_알린다(monkeypatch):
    monkeypatch.setattr(command_shells, "find", lambda shell: None)
    eng = _run("echo hi", shell="pwsh")
    assert eng.failures and "PowerShell 7" in eng.failures[0][2]
    assert not eng.variables["결과"]


def test_PATH의_WSL_bash는_쓰지_않는다(monkeypatch):
    monkeypatch.setattr(command_shells.os.path, "isfile", lambda p: False)
    monkeypatch.setattr(command_shells.shutil, "which", lambda n: r"C:\Windows\System32\bash.exe" if n == "bash" else None)
    assert command_shells.find("bash") is None


@needs_bash
@pytest.mark.parametrize("template", ["echo ${값}", 'echo "${값}"', "echo '${값}'", 'echo "앞 ${값} 뒤"'])
@pytest.mark.parametrize("value", ["; echo 뚫림", "$(echo 뚫림)", "`echo 뚫림`", "' ; echo 뚫림 ; '", '" ; echo 뚫림 ; "', "a\\", "$HOME"])
def test_변수_값은_명령이_되지_않는다(template, value):
    eng = _run(template, variables={"값": value})
    assert value in eng.variables["결과"], eng.variables["결과"]


@pytest.mark.parametrize("template", ["cat <<끝\n${값}\n끝", 'bash -c "echo ${값}"', 'echo "$(echo ${값})"', "eval echo ${값}", "echo $'${값}'"])
def test_값을_다시_명령으로_읽는_자리에는_넣지_않는다(template):
    eng = _run(template, variables={"값": "$(echo 뚫림)"})
    assert eng.failures and eng.failures[0][0] == "command_value_refused"


@pytest.mark.parametrize("shell", command_shells.NAMES)
def test_모든_셸이_실행마다_허락을_받는다(shell):
    assert is_shell_action({"type": "run_command", "shell": shell, "command": "x"})


# ------------------------------------------------------------------ `${}` = $ 글자
def test_빈_이름은_달러_글자다():
    eng = _engine()
    eng.variables["이름"] = "${}{비밀:은행}"
    assert eng._expand_placeholders("a ${}{HOME} ${이름}") == "a ${HOME} ${}{비밀:은행}"     # 넣은 값은 다시 풀지 않는다
    assert eng._expand_command('echo ${}{HOME} "${}{X:-1}"', "bash", "") == 'echo ${HOME} "${X:-1}"'


def test_달러_글자_표기는_없는_변수로_걸리지_않는다():
    assert script_format._expression_variable_names("echo ${}{HOME}") == set()
    assert sw.SimpleWorkflowCompiler._collect_refs({"a": "echo ${}{HOME}"}) == set()


# ------------------------------------------------------------------ 파일 속 글자 바꾸기
def _replace(path, find, content, **extra):
    eng = _engine()
    eng._file_operation({"type": "file_op", "name": "수정", "op": "replace", "path": str(path), "find": find,
                         "content": content, **extra})
    return eng


def test_줄바꿈과_글자_코드를_그대로_둔다(tmp_path):
    f = tmp_path / "a.txt"
    f.write_bytes("\ufeff가\r\n나\r\n다\r\n".encode("utf-8"))
    assert not _replace(f, "가\n나", "하나\n둘").failures
    assert f.read_bytes() == "\ufeff하나\r\n둘\r\n다\r\n".encode("utf-8")
    old = tmp_path / "b.txt"
    old.write_bytes("옛 한글 파일".encode("cp949"))
    assert not _replace(old, "옛", "새").failures
    assert old.read_bytes() == "새 한글 파일".encode("cp949")
    assert os.listdir(tmp_path) == ["a.txt", "b.txt"]


def test_여러_곳이면_바꾸지_않고_실패한다(tmp_path):
    f = tmp_path / "a.txt"
    f.write_text("x x", encoding="utf-8")
    assert "2곳" in _replace(f, "x", "y").failures[0][2]
    assert f.read_text(encoding="utf-8") == "x x"
    assert not _replace(f, "x", "y", replace_all=True).failures
    assert f.read_text(encoding="utf-8") == "y y"


def test_없으면_실패하고_이미_바뀌었으면_넘어간다(tmp_path):
    f = tmp_path / "a.txt"
    f.write_text("새 글", encoding="utf-8")
    assert _replace(f, "없는 글", "다른 글").failures
    assert _replace(f, "헌 글", "새 글").failures          # 짧은 글자는 우연히 있을 수 있어 '이미 바뀜'으로 보지 않는다
    long = "이 줄은 충분히 길어서 우연히 겹칠 일이 없습니다"
    f.write_bytes(long.encode())
    assert not _replace(f, "헌 글", long).failures
    assert _replace(f, "없는 글", "").failures          # 지우기는 '이미 지워짐'을 알 길이 없다
    assert f.read_text(encoding="utf-8") == long


# ------------------------------------------------------------------ 간단 단계 → 스크립트 → 다시
def test_간단_단계가_스크립트를_거쳐도_같다(tmp_path):
    steps = [
        {"do": "shell", "shell": "bash", "command": "echo \"a\"\necho ${}{HOME}", "working_dir": str(tmp_path), "timeout_seconds": 5},
        {"do": "shell", "shell": "bash", "command": "sleep 1", "wait": False},
        {"do": "file", "op": "write", "path": "C:/a.txt", "content": "가\n`${}{x}`", "overwrite": True, "encoding": "utf-8"},
        {"do": "file", "op": "replace", "path": "C:/a.txt", "find": "가\n", "content": "나\t\\n", "replace_all": True},
    ]
    data = sw.SimpleWorkflowCompiler(str(tmp_path)).compile("x", steps)["data"]
    text = script_format.generate_script(data, assets_dir=str(tmp_path))
    back = script_format.parse_script(text)
    made = sorted((a for a in data["actions"].values()), key=lambda a: a["name"])
    again = sorted((a for a in back["actions"].values()), key=lambda a: a["name"])
    for a, b in zip(made, again, strict=True):
        for key in ("command", "shell", "wait", "working_dir", "op", "path", "find", "content", "replace_all", "encoding"):
            assert a.get(key) == b.get(key), (key, a.get(key), b.get(key))


def test_파일_단계의_칸_표가_스크립트와_같다():
    for op, fields in sw._FILE_STEP_FIELDS.items():
        assert set(fields) == set(script_format._FILE_OP_FIELDS[op]), op


@pytest.mark.parametrize("before,find,new,after", [
    (b"a\r\nb\r\n", "a", "a\nx", b"a\r\nx\r\nb\r\n"),          # 한 줄을 여러 줄로: 새 줄도 그 파일의 줄바꿈
    (b"a\nb\n", "a\r\nb", "c\r\nd", b"c\nd\n"),
    (b"a\nb\r\n", "a", "a\nx", b"a\nx\nb\r\n")])                # 섞인 파일은 적힌 그대로
def test_글자를_바꿔도_줄바꿈이_섞이지_않는다(tmp_path, before, find, new, after):
    f = tmp_path / "a.txt"
    f.write_bytes(before)
    assert not _replace(f, find, new).failures
    assert f.read_bytes() == after


# ------------------------------------------------------------------ 7차 디버깅(2026-12-22)
_BAD_VALUES = ["; echo HACKED", "a\n echo HACKED\n", "' ; echo HACKED ; '", "$(echo HACKED)", "\u2019; echo HACKED; \u2019"]


@pytest.mark.parametrize("shell,command", [
    pytest.param("bash", "# don't\necho ${v}", marks=needs_bash), pytest.param("bash", "echo s # it's ${v}\necho end", marks=needs_bash),
    ("powershell", "# don't\nWrite-Output ${v}"), ("powershell", "Write-Output s # it's ${v}\nWrite-Output end"),
    ("powershell", "<# it's #>\nWrite-Output ${v}")])
def test_주석_속_따옴표_뒤에서도_값이_명령이_되지_않는다(shell, command):
    for value in _BAD_VALUES:
        lines = str(_run(command, shell, {"v": value}).variables["결과"]).splitlines()
        assert "HACKED" not in [line.strip() for line in lines], value


@pytest.mark.parametrize("command", ["# don't\nx ${v}", "a # b ${v}", "<# don't #> x ${v}"])
def test_주석이_아닌_샵은_그대로다(command):
    eng = _engine()
    eng.variables["v"] = "값"
    assert eng._expand_command("echo a#b 'c' ${v}", "powershell", "") == "echo a#b 'c' '값'"
    assert eng._expand_command(command, "powershell", "") == command.replace("${v}", "값" if command.startswith("a") else "'값'")


@pytest.mark.parametrize("extra", [{"working_dir": "C:/없는/폴더"}, {"command": "echo " + "a" * 40000}])
@pytest.mark.parametrize("on_error,goes_on", [("stop", False), ("continue", True)])
def test_시작도_못_한_명령은_실패하면_설정을_따른다(extra, on_error, goes_on):
    eng = _engine()
    eng.variables.update({"결과": "어제 결과", "코드": 0.0})
    action = {"type": "run_command", "command": "echo a", "shell": "powershell", "output_var": "결과", "exit_code_var": "코드", "on_error": on_error, **extra}
    if goes_on:
        eng._run_command(action)
        assert eng.variables["결과"] == "" and eng.variables["코드"] == -1        # 지난번 결과로 다음 단계가 가지 않게
    else:
        with pytest.raises(MacroTriggerException):
            eng._run_command(action)
    assert eng.is_running is goes_on and eng.failures[0][0] == "command_start_failed"


_NASTY = "첫 줄\r\n둘째\t탭 \\\\ \\n \\\" ' ` $ ${}{x} # 샵 \u2019 끝\\"


@pytest.mark.parametrize("action", [
    {"type": "run_command", "command": _NASTY, "shell": "bash", "wait": True, "on_error": "stop", "working_dir": "C:\\a b\\", "timeout": 330.125, "timeout_unit": "s"},
    {"type": "file_op", "op": "replace", "path": "C:\\a.txt", "find": _NASTY, "content": _NASTY + "\n", "replace_all": True, "on_error": "stop"},
    {"type": "file_op", "op": "write", "path": "C:\\a.txt", "content": "\n" + _NASTY + "\n\n", "encoding": "utf-8", "overwrite": True, "on_error": "stop"},
    {"type": "ai_task", "provider": "codex_cli", "prompt": _NASTY, "working_dir": "C:\\일  터", "allow_edits": True, "timeout": 21600.0, "timeout_unit": "s"}])
def test_글로_저장했다_다시_읽어도_한_글자도_달라지지_않는다(action):
    line = script_format._format_action_line("이름", action)
    node = type("Node", (), {"text": line, "line_no": 1, "children": [], "body": []})()
    parse = {"run_command": script_format._parse_run_command, "file_op": script_format._parse_file_op, "ai_task": script_format._parse_ai_task}[action["type"]]
    assert parse(node) == ("이름", action)
