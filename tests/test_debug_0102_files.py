# SPDX-FileCopyrightText: 2026 ORNel
# SPDX-License-Identifier: GPL-3.0-only
"""파일·데이터·변수·꾸러미 결함 17건(2027-01-02)이 다시 생기지 않는가. 파일은 모두 임시 폴더 안에서만 만든다."""
import errno
import os
import subprocess
import sys

import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import command_shells  # noqa: E402
import script_format  # noqa: E402
import window_utils  # noqa: E402
import workflow_inputs  # noqa: E402
from macro_core import MacroEngine  # noqa: E402
from variable_expressions import evaluate_variable_expression  # noqa: E402


@pytest.fixture
def eng(monkeypatch):
    monkeypatch.setattr(MacroEngine, "_send_to_recycle_bin", staticmethod(lambda path: pytest.fail("휴지통을 불렀다")))
    monkeypatch.setattr(MacroEngine, "_send_remote_alert", lambda *a, **k: None, raising=False)
    monkeypatch.setattr(window_utils, "legacy_encoding", lambda oem=False: "cp949")
    engine = MacroEngine()
    engine.said = []
    engine.update_status = engine.said.append
    engine.is_running = True
    return engine


def _file(engine, **action):
    """파일 작업 하나 → 실패 이유(성공이면 None)."""
    engine.last_failure = None
    engine._file_operation({"type": "file_op", "name": "파일", "on_error": "continue", **action})
    return (engine.last_failure or {}).get("detail")


def _put(path, data=b"x"):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(data)
    return str(path)


def _names(folder):
    return sorted(p.relative_to(folder).as_posix() for p in folder.rglob("*") if p.is_file())


# ── 1. 아직 없는 폴더로 옮기기 ──────────────────────────────────────────────
@pytest.mark.parametrize("op", ["move", "copy"])
@pytest.mark.parametrize("dest", ["보관", "보관\\", "보관/", "2026.01", "2026.01.15"])
def test_없는_폴더로_여러_파일을_옮기면_모두_들어간다(eng, tmp_path, op, dest):
    for name in ("가.txt", "나.txt", "다.txt"):
        assert _file(eng, op=op, path=_put(tmp_path / "원본" / name, name.encode()), dest=f"{tmp_path}\\{dest}",
                     overwrite=True) is None
    assert _names(tmp_path / dest.strip("\\/")) == ["가.txt", "나.txt", "다.txt"]


def test_파일_이름을_적은_목적지는_파일이다(eng, tmp_path):
    for source, dest in (("a.txt", "b.txt"), ("a.txt", "b.csv"), ("a.2026", "b.2026"), ("README", "LICENSE"), ("a", "b.01")):
        _file(eng, op="copy", path=_put(tmp_path / source), dest=str(tmp_path / "결과" / dest))
        assert (tmp_path / "결과" / dest).is_file(), (source, dest)


def test_폴더를_없는_이름으로_옮기면_그_이름이_된다(eng, tmp_path):
    _put(tmp_path / "옛" / "a.txt")
    assert _file(eng, op="move", path=str(tmp_path / "옛"), dest=str(tmp_path / "새")) is None
    assert _names(tmp_path) == ["새/a.txt"]


def test_AI가_폴더로_읽힐_이름으로_변경한_것은_변환하지_않는다():
    from backend.computer_use import outside
    event = {"files": [{"op": "move", "path": "C:\\a\\README.md", "dest": "C:\\a\\보관"}]}
    assert "확장자" in outside.problem(event)
    for name in ("설명.md", "README", "README.md.1", ".env"):
        event["files"][0]["dest"] = "C:\\a\\" + name
        assert outside.problem(event) is None, name


def test_확장자를_떼거나_덧붙인_이름과_점으로_시작하는_이름은_파일이다(eng, tmp_path):
    for source, dest in (("README.md", "README"), ("app.log", "app.log.1"), ("env.txt", ".env")):
        assert _file(eng, op="move", path=_put(tmp_path / source), dest=str(tmp_path / dest)) is None
        assert (tmp_path / dest).is_file(), dest


@pytest.mark.parametrize("op", ["move", "copy"])
def test_끝이_역슬래시면_폴더도_그_안에_넣는다(eng, tmp_path, op):
    _put(tmp_path / "자료" / "a.txt")
    assert _file(eng, op=op, path=str(tmp_path / "자료"), dest=f"{tmp_path}\\보관\\", overwrite=True) is None
    assert _names(tmp_path / "보관") == ["자료/a.txt"]


def _hold_folder(path):
    """탐색기가 폴더를 보고 있을 때처럼(삭제 공유로) 연다 → 닫는 함수."""
    import ctypes
    kernel = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel.CreateFileW.restype = ctypes.c_void_p
    kernel.CreateFileW.argtypes = [ctypes.c_wchar_p, ctypes.c_uint32, ctypes.c_uint32, ctypes.c_void_p,
                                   ctypes.c_uint32, ctypes.c_uint32, ctypes.c_void_p]
    kernel.CloseHandle.argtypes = [ctypes.c_void_p]
    handle = kernel.CreateFileW(str(path), 1, 7, None, 3, 0x02000000, None)
    assert handle not in (None, ctypes.c_void_p(-1).value)
    return lambda: kernel.CloseHandle(handle)


@pytest.mark.parametrize("held", ["원본/하위", "저장/원본/하위"])
def test_탐색기가_하위_폴더를_보고_있어도_폴더를_옮긴다(eng, tmp_path, held):
    _put(tmp_path / "원본" / "하위" / "a.txt", b"new")
    _put(tmp_path / "저장" / "원본" / "하위" / "b.txt", b"old")
    close = _hold_folder(tmp_path / held)
    try:
        assert _file(eng, op="move", path=str(tmp_path / "원본"), dest=str(tmp_path / "저장"), overwrite=True) is None
    finally:
        close()
    assert _names(tmp_path) == ["저장/원본/하위/a.txt"]


def test_덮어쓸_폴더의_파일이_열려_있으면_아무것도_바꾸지_않는다(eng, tmp_path):
    _put(tmp_path / "원본" / "a.txt", b"new")
    _put(tmp_path / "저장" / "원본" / "a.txt", b"old")
    opened = _put(tmp_path / "저장" / "원본" / "b.txt", b"old")
    before = _names(tmp_path)
    with open(opened, "rb"):
        assert _file(eng, op="move", path=str(tmp_path / "원본"), dest=str(tmp_path / "저장"), overwrite=True)
    assert _names(tmp_path) == before and (tmp_path / "저장" / "원본" / "a.txt").read_bytes() == b"old"


def test_덮어쓸_폴더에_읽기_전용_파일이_있으면_아무것도_바꾸지_않는다(eng, tmp_path):
    _put(tmp_path / "원본" / "a.txt", b"new")
    _put(tmp_path / "저장" / "원본" / "b.txt", b"old")
    locked = _put(tmp_path / "저장" / "원본" / "속" / "중요.txt", b"keep")
    os.chmod(locked, 0o444)
    before = _names(tmp_path)
    try:
        assert "중요.txt" in _file(eng, op="move", path=str(tmp_path / "원본"), dest=str(tmp_path / "저장"), overwrite=True)
        assert _names(tmp_path) == before
    finally:
        os.chmod(locked, 0o666)


def test_연결_폴더는_연결만_바꾸고_가리키는_폴더는_그대로다(eng, tmp_path):
    _put(tmp_path / "진짜" / "중요.txt")
    _put(tmp_path / "원본" / "a.txt")
    (tmp_path / "저장").mkdir()
    subprocess.run(["cmd", "/c", "mklink", "/J", str(tmp_path / "저장" / "원본"), str(tmp_path / "진짜")],
                   capture_output=True, check=True, stdin=subprocess.DEVNULL)
    assert _file(eng, op="move", path=str(tmp_path / "원본"), dest=str(tmp_path / "저장"), overwrite=True) is None
    assert _names(tmp_path) == ["저장/원본/a.txt", "진짜/중요.txt"]


def test_긴_이름도_덮어쓴다(eng, tmp_path):
    name = "가" * 245 + ".txt"
    (tmp_path / "저장").mkdir()
    for op in ("copy", "move"):
        source = _put(tmp_path / name, op.encode())
        assert _file(eng, op=op, path=source, dest=str(tmp_path / "저장"), overwrite=True) is None
        if op == "copy":
            assert _file(eng, op="write", path=str(tmp_path / "저장" / name), content="글", overwrite=True) is None
    assert _names(tmp_path) == [f"저장/{name}"] and (tmp_path / "저장" / name).read_bytes() == b"move"


def test_덮어써도_하드_링크와_숨김_표시가_남는다(eng, tmp_path):
    path = _put(tmp_path / "a.txt", b"a much longer old text")
    os.link(path, tmp_path / "b.txt")
    subprocess.run(["attrib", "+h", path], check=True)
    assert _file(eng, op="write", path=path, content="new", encoding="utf-8", overwrite=True) is None
    assert (tmp_path / "b.txt").read_bytes() == b"new" and os.stat(path).st_file_attributes & 2
    assert _names(tmp_path) == ["a.txt", "b.txt"]


def test_한_곳만_깨진_UTF8_파일에는_UTF8로_덧붙인다(eng, tmp_path):
    for broken in ("가나다 정상 기록\n".encode() * 3 + b"\xff\n", "가나다 정상 기록".encode()[:-1]):
        path = _put(tmp_path / "log.txt", broken)
        assert _file(eng, op="append", path=path, content="끝 ✅") is None
        assert (tmp_path / "log.txt").read_bytes() == broken + "끝 ✅".encode()
    path = _put(tmp_path / "log.txt", "가나다 옛 기록\n".encode("cp949"))
    assert _file(eng, op="append", path=path, content="끝") is None
    assert (tmp_path / "log.txt").read_bytes().endswith("끝".encode("cp949"))


# ── 2. 옮기기·복사가 실패해도 잃지 않는다 ─────────────────────────────────────
def test_원본이_열려_있으면_목적지_파일이_그대로다(eng, tmp_path):
    source, dest = _put(tmp_path / "새것.txt", b"new"), _put(tmp_path / "보고서.txt", b"old")
    with open(source, "rb"):
        assert _file(eng, op="move", path=source, dest=dest, overwrite=True)
    assert (tmp_path / "보고서.txt").read_bytes() == b"old"
    assert _names(tmp_path) == ["보고서.txt", "새것.txt"]
    assert _file(eng, op="move", path=source, dest=dest, overwrite=True) is None
    assert _names(tmp_path) == ["보고서.txt"] and (tmp_path / "보고서.txt").read_bytes() == b"new"


def test_옮기지_못했으면_사본을_남기지_않는다(eng, tmp_path):
    source = _put(tmp_path / "a.txt")
    with open(source, "rb"):
        assert _file(eng, op="move", path=source, dest=str(tmp_path / "b.txt"))
    assert _names(tmp_path) == ["a.txt"]


def _other_drive(monkeypatch, source, dest):
    """source → dest만 '다른 드라이브'라고 답하는 os.rename."""
    real = os.rename

    def rename(a, b):
        if (str(a), str(b)) == (source, dest):
            raise OSError(errno.EXDEV, "다른 드라이브")
        return real(a, b)
    monkeypatch.setattr(os, "rename", rename)


@pytest.mark.parametrize("folder", [False, True])
def test_다른_드라이브로_옮길_때_원본이_열려_있으면_잃지_않는다(eng, tmp_path, monkeypatch, folder):
    inside = "/a.txt" if folder else ""
    _put(tmp_path / f"원본.dat{inside}", b"new")
    _put(tmp_path / "저장" / f"원본.dat{inside}", b"old")
    source, dest = str(tmp_path / "원본.dat"), str(tmp_path / "저장" / "원본.dat")
    _other_drive(monkeypatch, source, dest)
    before = _names(tmp_path)
    with open(source + inside, "rb"):
        why = _file(eng, op="move", path=source, dest=str(tmp_path / "저장"), overwrite=True)
    # 파일은 둘 다 그대로, 폴더는 사본을 남기고 어느 원본이 남았는지 알린다.
    assert _names(tmp_path) == before and open(dest + inside, "rb").read() == (b"new" if folder else b"old")
    assert why and (not folder or "a.txt" in why)
    assert _file(eng, op="move", path=source, dest=str(tmp_path / "저장"), overwrite=True) is None
    assert len(_names(tmp_path)) == 1 and open(dest + inside, "rb").read() == b"new"


def test_이름을_되돌리지도_못하면_어디에_있는지_알린다(eng, tmp_path, monkeypatch):
    source, dest = _put(tmp_path / "a.txt", b"new"), _put(tmp_path / "b.txt", b"old")
    real = os.rename
    monkeypatch.setattr(os, "rename", lambda a, b: real(a, b) if str(a) == dest else
                        (_ for _ in ()).throw(PermissionError(13, "잠김")))
    why = _file(eng, op="move", path=source, dest=dest, overwrite=True)
    left = [n for n in _names(tmp_path) if n not in ("a.txt", "b.txt")]
    assert len(left) == 1 and left[0] in why and (tmp_path / left[0]).read_bytes() == b"old"


@pytest.mark.parametrize("op", ["copy", "move"])
def test_읽기_전용_파일은_덮어쓰지_않는다(eng, tmp_path, op):
    source, dest = _put(tmp_path / "a.txt", b"new"), _put(tmp_path / "b.txt", b"old")
    os.chmod(dest, 0o444)
    try:
        assert _file(eng, op=op, path=source, dest=dest, overwrite=True)
        assert _names(tmp_path) == ["a.txt", "b.txt"] and (tmp_path / "b.txt").read_bytes() == b"old"
    finally:
        os.chmod(dest, 0o666)


def test_복사가_도중에_끊겨도_원래_파일이_그대로다(eng, tmp_path, monkeypatch):
    import shutil
    source, dest = _put(tmp_path / "a.txt", b"new" * 9), _put(tmp_path / "b.txt", b"old")

    def half(src, dst, **_k):
        with open(dst, "wb") as handle:
            handle.write(b"new")
        raise OSError(28, "디스크가 가득 찼습니다")
    monkeypatch.setattr(shutil, "copy2", half)
    assert _file(eng, op="copy", path=source, dest=dest, overwrite=True)
    assert _names(tmp_path) == ["a.txt", "b.txt"] and (tmp_path / "b.txt").read_bytes() == b"old"


def test_폴더_복사_덮어쓰기는_합친다(eng, tmp_path):
    _put(tmp_path / "새" / "a.txt", b"new"), _put(tmp_path / "결과" / "새" / "a.txt", b"old")
    _put(tmp_path / "결과" / "새" / "b.txt", b"keep")
    assert _file(eng, op="copy", path=str(tmp_path / "새"), dest=str(tmp_path / "결과"), overwrite=True) is None
    assert _names(tmp_path / "결과") == ["새/a.txt", "새/b.txt"]
    assert (tmp_path / "결과" / "새" / "a.txt").read_bytes() == b"new"


def test_다른_프로그램이_읽고_있는_파일에도_예전처럼_쓴다(eng, tmp_path):
    source, dest = _put(tmp_path / "a.txt", b"new"), _put(tmp_path / "b.txt", b"old")
    with open(dest, "rb"):          # 쓰기는 허용하고 바꿔치기만 막는 열기
        assert _file(eng, op="copy", path=source, dest=dest, overwrite=True) is None
        assert _file(eng, op="write", path=source, content="다시", encoding="utf-8", overwrite=True) is None
    assert (tmp_path / "b.txt").read_bytes() == b"new" and _names(tmp_path) == ["a.txt", "b.txt"]


# ── 3·8. 글자 코드 ────────────────────────────────────────────────────────────
def test_못_담는_글자면_파일을_비우지_않는다(eng, tmp_path):
    path = _put(tmp_path / "메모.txt", "원래 내용".encode("cp949"))
    why = _file(eng, op="write", path=path, content="완료 😀", encoding="cp949", overwrite=True)
    assert "😀" in why and "파일 인코딩" in why and "codec" not in why
    assert (tmp_path / "메모.txt").read_bytes() == "원래 내용".encode("cp949") and _names(tmp_path) == ["메모.txt"]


@pytest.mark.parametrize("start", ["가나\r\n".encode("cp949"), "가나\r\n".encode("utf-16"), b"\xfe\xff" + "가나\r\n".encode("utf-16-be"),
                                   "가나\r\n".encode("utf-8-sig"), "가나\r\n".encode("utf-8")])
def test_이어_쓰기와_표_추가는_그_파일의_글자_코드를_따른다(eng, tmp_path, start):
    path = _put(tmp_path / "표.csv", start)
    assert _file(eng, op="append", path=path, content="다라\r\n") is None
    assert _file(eng, op="append_row", path=path, content="마\n바,사") is None
    assert _file(eng, op="replace", path=path, find="다라", content="다람") is None
    assert _file(eng, op="read", path=path, var_name="글") is None
    assert eng.variables["글"].replace("\r\n", "\n") == '가나\n다람\n마,"바,사"\n'
    assert (tmp_path / "표.csv").read_bytes().startswith(start)


def test_표의_마지막_줄에_줄바꿈이_없으면_새_줄에_추가한다(eng, tmp_path):
    for code in ("cp949", "utf-16", "utf-8"):
        path = _put(tmp_path / f"{code}.csv", "가,나".encode(code))
        assert _file(eng, op="append_row", path=path, content="다\n라") is None
        assert (tmp_path / f"{code}.csv").read_bytes().decode(code) == "가,나\r\n다,라\r\n"


@pytest.mark.parametrize("action", [{"op": "append", "content": "😀"}, {"op": "append_row", "content": "😀"},
                                    {"op": "replace", "find": "가나", "content": "😀"}])
def test_그_파일에_못_담는_글자면_그대로_두고_알린다(eng, tmp_path, action):
    start = "가나".encode("cp949")
    path = _put(tmp_path / "옛.txt", start)
    why = _file(eng, path=path, **action)
    assert "😀" in why and "UTF-8" in why and "codec" not in why
    assert (tmp_path / "옛.txt").read_bytes() == start


def test_직접_고른_인코딩은_그대로_쓴다(eng, tmp_path):
    path = _put(tmp_path / "a.txt", "가".encode("cp949"))
    assert _file(eng, op="append", path=path, content="나", encoding="utf-8") is None
    assert (tmp_path / "a.txt").read_bytes() == "가".encode("cp949") + "나".encode("utf-8")


# ── 5. 프로그램 실행 인자 ─────────────────────────────────────────────────────
@pytest.mark.parametrize("args,want", [
    (r'"C:\새 폴더\a b.txt" /p', ["C:\\새 폴더\\a b.txt", "/p"]), ('--name="홍 길동"', ["--name=홍 길동"]),
    ("it's --mode=빠름", ["it's", "--mode=빠름"]), (r"C:\a\b.txt", [r"C:\a\b.txt"])])
def test_실행_인자가_적은_그대로_전달된다(eng, tmp_path, monkeypatch, args, want):
    import json
    script = tmp_path / "받은 인자.py"
    script.write_text("import sys,json;open(sys.argv[1],'w',encoding='utf-8').write(json.dumps(sys.argv[2:]))", encoding="utf-8")
    started, real = [], subprocess.Popen
    monkeypatch.setattr(subprocess, "Popen", lambda *a, **k: started.append(real(*a, **k)) or started[-1])
    eng._launch_program({"name": "실행", "path": sys.executable, "args": f'"{script}" "{tmp_path / "결과.json"}" {args}'})
    assert started[0].wait(20) == 0
    assert json.loads((tmp_path / "결과.json").read_text(encoding="utf-8")) == want


# ── 6·10. 명령 실행 ───────────────────────────────────────────────────────────
def test_여러_줄_CMD_명령은_실행하지_않고_알린다(eng, tmp_path):
    made = tmp_path / "첫줄"
    eng._run_command({"name": "명령", "shell": "cmd", "command": f'mkdir "{made}"\necho 둘째', "on_error": "continue",
                      "output_var": "결과", "exit_code_var": "코드"})
    assert not made.exists() and "PowerShell" in eng.last_failure["detail"] and eng.variables["코드"] == -1.0


def test_앞뒤_빈_줄만_있는_CMD_명령은_실행한다(eng):
    eng._run_command({"name": "명령", "shell": "cmd", "command": "\n echo 하나\n\n", "output_var": "결과"})
    assert eng.last_failure is None and eng.variables["결과"] == "하나"


def test_검사가_여러_줄_CMD_명령을_알린다():
    def warned(shell, command):
        state = {"actions": {"a": {"name": "청소", "type": "run_command", "shell": shell, "command": command}}}
        return [w for w in script_format.check_state(state) if "청소" in w and "CMD" in w]
    assert warned("cmd", "echo 1\necho 2")
    assert not warned("cmd", "echo 1\n") and not warned("powershell", "echo 1\necho 2") and not warned(None, "a\nb")


def test_AI_기록의_여러_줄_CMD_명령은_변환하지_않는다():
    from backend.computer_use import outside
    assert "CMD" in outside.problem({"command": "echo 1\necho 2", "shell": "cmd"})
    assert outside.problem({"command": "echo 1\necho 2", "shell": "powershell"}) is None
    assert outside.problem({"command": "echo 1", "shell": "cmd"}) is None


def test_명령_결과와_클립보드를_줄로_나누면_끝에_아무것도_남지_않는다(eng):
    eng._run_command({"name": "명령", "shell": "cmd", "command": "echo 1.txt& echo 2.txt", "output_var": "결과"})
    assert eng.variables["결과"] == "1.txt\n2.txt"
    split = {"separator": "\\n", "index": 0}
    assert eng._apply_text_op("split", "가\r\n나\n다", split) == ("가", True)
    assert eng._apply_text_op("split", "가\r\n나", {**split, "separator": "\\r\\n"}) == ("가", True)
    assert eng._apply_text_op("split", "가,나\r\n", {**split, "separator": ",", "index": 1}) == ("나\r\n", True)


# ── 7·16. 스크립트 왕복 ───────────────────────────────────────────────────────
@pytest.mark.parametrize("letter", ["\x0b", "\x0c", "\x1c", "\x1d", "\x1e", "\x85", "\u2028", "\u2029"])
def test_줄_나누기_글자가_든_매크로도_그대로_저장된다(letter):
    state = script_format.parse_script('variable "메모" text="가"\n')
    state["variables"]["메모"] = f"첫 줄{letter}둘째 줄"
    for text in (script_format.generate_script(state), script_format.generate_script(state).replace("\n", "\r\n")):
        assert script_format.parse_script(text)["variables"]["메모"] == f"첫 줄{letter}둘째 줄"


@pytest.mark.parametrize("newline", ["\n", "\r\n", "\r"])
def test_오류의_줄_번호는_줄바꿈_종류와_관계없이_같다(newline):
    text = newline.join(['variable "a\x0bb" value=1', "", "# 주석", "엉뚱한 문장"])
    with pytest.raises(script_format.ScriptParseError) as caught:
        script_format.parse_script(text)
    assert caught.value.line_no == 4


def test_빈칸으로_끝나는_요소_이름도_그대로_읽는다():
    text = 'cycle "C":\n    element "누르기" click role="button" name="확인 " id=" a"\n'
    (action,) = script_format.parse_script(text)["actions"].values()
    assert (action["element_name"], action["element_id"]) == ("확인 ", " a")
    (again,) = script_format.parse_script(script_format.generate_script(script_format.parse_script(text)))["actions"].values()
    assert again["element_name"] == "확인 "
    with pytest.raises(script_format.ScriptParseError):
        script_format.parse_script(text.replace('"확인 " id=" a"', '" "'))


# ── 9. 폴더 목록 ──────────────────────────────────────────────────────────────
def test_목록과_최근_파일에서_오피스_잠금_파일을_뺀다(eng, tmp_path):
    for age, name in enumerate(["~$보고서.xlsx", "desktop.ini", "Thumbs.db", "보고서.xlsx"]):
        _put(tmp_path / name)
        os.utime(tmp_path / name, (2_000_000_000 - age, 2_000_000_000 - age))
    assert _file(eng, op="list", path=str(tmp_path), list_kind="newest", var_name="v") is None
    assert os.path.basename(eng.variables["v"]) == "보고서.xlsx"
    _file(eng, op="list", path=str(tmp_path), var_name="v")
    assert eng.variables["v"].split("\n") == ["Thumbs.db", "desktop.ini", "보고서.xlsx"]
    _file(eng, op="list", path=str(tmp_path), name_pattern="~$*", var_name="v")
    assert eng.variables["v"] == "~$보고서.xlsx"            # 일부러 찾는 것은 찾는다


# ── 11·12·13. 수 ──────────────────────────────────────────────────────────────
@pytest.mark.parametrize("formula,want", [
    ("round(2.5)", 3), ("round(1234.5)", 1235), ("round(-2.5)", -3), ("round(2.675, 2)", 2.68), ("round(1.005, 2)", 1.01),
    ("round(0.4)", 0), ("round(15, -1)", 20), ("round(1e22, 2)", 1e22), ("round(3, 2)", 3), ("round(5, -400)", 0),
    ("round(1.5, 400)", 1.5), ("round(0)", 0), ("round(0.5)", 1), ("round(6, -1)", 10), ("round(4, -1)", 0), ("round(0.05, 1)", 0.1)])
def test_반올림은_엑셀과_같다(formula, want):
    got = evaluate_variable_expression(formula, {})
    assert got == want and isinstance(got, float)


def _holds(eng, value, operator, target):
    eng.variables["합계"] = value
    return eng._evaluate_single_condition({"cond_type": "variable", "name": "c", "var_name": "합계", "var_operator": operator,
                                           "var_value": target}, None, "")


def test_화면에_같은_수로_보이면_같다(eng):
    total = 0.0
    for _ in range(10):
        total += 0.1            # sum()은 이 오차를 스스로 없앤다
    assert total != 1 and _holds(eng, total, "==", 1) and _holds(eng, total, ">=", "1") and not _holds(eng, total, "<", 1)
    assert not _holds(eng, total, "!=", 1.0)
    assert not _holds(eng, 1234567890123.0, "==", 1234567890124.0) and not _holds(eng, 1767225600.124, "==", 1767225600.123)
    assert not _holds(eng, 1234567890123456.0, "==", 1234567890123457.0) and not _holds(eng, 1e-13, "==", 0)
    assert _holds(eng, 0.3, "<", 0.31)


@pytest.mark.parametrize("value,want", [
    (0.00005, "0.00005"), (-0.00001234, "-0.00001234"), (1234567890123.45, "1234567890123.45"), (0.1 + 0.2, "0.3"),
    (99999.99, "99999.99"), (1234567.891, "1234567.891"), (3.0, "3"), (1e22, "10000000000000000000000"), (0.1 * 3e-7, "0.00000003")])
def test_수를_지수_표기로_입력하지_않는다(value, want):
    assert MacroEngine.format_variable_value(value) == workflow_inputs.format_number(value) == want


# ── 14·15·17 ─────────────────────────────────────────────────────────────────
def test_화면_저장도_바탕화면을_알아듣고_어디에_저장했는지_알린다(eng, tmp_path, monkeypatch):
    from PIL import Image
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(MacroEngine, "_known_folder", classmethod(lambda cls, word: str(tmp_path / "바탕") if word == "바탕화면" else None))
    monkeypatch.setattr(eng, "_crop_for_screenshot", lambda *a: Image.new("RGB", (2, 2)))
    eng._save_screenshot({"name": "저장", "path": "바탕화면\\증거_%Y.png", "var_name": "그림"})
    assert len(_names(tmp_path / "바탕")) == 1 and os.path.isfile(eng.variables["그림"]) and "%" not in eng.variables["그림"]
    eng._save_screenshot({"name": "저장", "path": "증거\\a.png"})
    assert (tmp_path / "증거" / "a.png").is_file() and str(tmp_path / "증거" / "a.png") in eng.said[-1]
    eng._save_screenshot({"name": "저장", "path": "바탕화면", "var_name": "그림"})
    assert len(_names(tmp_path / "바탕")) == 2 and eng.variables["그림"].startswith(str(tmp_path / "바탕") + os.sep)


def test_실행_인자에_딸려_온_줄바꿈은_빈칸이다(eng, tmp_path, monkeypatch):
    ran = []
    monkeypatch.setattr(subprocess, "Popen", lambda line, *a, **k: ran.append(line))
    path = _put(tmp_path / "앱.exe")
    eng.variables["파일"] = "C:\\t\\a.txt\r\n"
    eng._launch_program({"type": "launch", "name": "실행", "path": path, "args": "-f ${파일}", "on_error": "continue"})
    assert ran == [f'"{path}" -f C:\\t\\a.txt']


def test_무한대의_반올림은_오류다():
    with pytest.raises(Exception) as caught:
        evaluate_variable_expression("round(1e308*10)", {})
    assert "Decimal" not in type(caught.value).__name__ and "Invalid" not in type(caught.value).__name__


def test_CMD의_둘째_줄부터_설명뿐이면_예전처럼_실행한다():
    for text in ("echo a\nREM 설명", "echo a\r\n:: 설명\r\n\r\n  @rem 끝"):
        assert not command_shells.multiline_cmd("cmd", text), text
    for text in ("echo a\nremove b", "echo a\nREM x\necho b"):
        assert command_shells.multiline_cmd("cmd", text), text


def test_모두_추출의_괄호_번호도_0이면_전체다(eng):
    source = "A-12, B-34"
    for group, want in ((0, "A-12\nB-34"), (1, "A\nB"), (2, "12\n34")):
        assert eng._apply_text_op("extract", source, {"pattern": r"(\w)-(\d+)", "group": group, "extract_all": True}) == (want, True)
    assert eng._apply_text_op("extract", source, {"pattern": r"(\w)-\d+", "extract_all": True}) == ("A-12\nB-34", True)
    assert eng._apply_text_op("extract", source, {"pattern": r"(x)?-\d", "group": 1, "extract_all": True}) == ("\n", True)


def test_대소문자만_다른_이름으로_바꾼다(eng, tmp_path):
    _put(tmp_path / "REPORT.TXT"), _put(tmp_path / "Data" / "a.txt")
    assert _file(eng, op="move", path=str(tmp_path / "REPORT.TXT"), dest=str(tmp_path / "report.txt")) is None
    assert _file(eng, op="move", path=str(tmp_path / "Data"), dest=str(tmp_path / "data")) is None
    assert sorted(os.listdir(tmp_path)) == ["data", "report.txt"] and _names(tmp_path) == ["data/a.txt", "report.txt"]


def test_데이터_폴더를_따로_정하면_옛_매크로를_복사하지_않는다(tmp_path):
    _put(tmp_path / "local" / "AutoMouse" / "saves" / "옛것.json", b"{}")
    env = dict(os.environ, LOCALAPPDATA=str(tmp_path / "local"), ORNEL_DATA_DIR=str(tmp_path / "data"), PYTHONDONTWRITEBYTECODE="1")
    subprocess.run([sys.executable, "-c", "import backend.server"], env=env, check=True, timeout=90, stdin=subprocess.DEVNULL,
                   capture_output=True, cwd=os.path.dirname(os.path.abspath(script_format.__file__)))
    assert not (tmp_path / "data" / "saves" / "옛것.json").exists()
