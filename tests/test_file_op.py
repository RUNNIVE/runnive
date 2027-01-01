# SPDX-FileCopyrightText: 2026 ORNel
# SPDX-License-Identifier: GPL-3.0-only
"""📁 파일·폴더 작업.

**되돌릴 수 없는 일에 대한 기본값이 이 액션의 전부다.** 자동화 도구가 남의 파일을
조용히 영구 삭제하거나 덮어써 버리면 사용자는 되돌릴 방법이 없다 - 창 닫기가 프로세스를
죽이지 않는 것과 같은 선이다. 여기 시험의 절반은 그 선을 지킨다:

  - 삭제는 **휴지통**이 기본이다
  - 덮어쓰기는 **꺼짐**이 기본이다
  - 드라이브 뿌리와 시스템 폴더는 **아예 거절한다**

진짜 파일을 만들되 전부 임시 폴더 안이고, 휴지통으로 보내는 것도 임시 파일뿐이다.
"""
import os
import shutil
import tempfile

import macro_core
import script_format
from macro_core import MacroEngine


def _engine(**variables):
    engine = MacroEngine()
    engine.variables = dict(variables)
    engine.update_status = lambda _m: None
    engine.is_running = True
    return engine


def _sandbox():
    folder = tempfile.mkdtemp(prefix="ornel_file_test_")
    return folder


def _run(engine, **action):
    action.setdefault("type", "file_op")
    action.setdefault("name", "파일작업")
    engine._file_operation(action)
    return engine.variables


# ── 기본 동작 ────────────────────────────────────────────────────────────
def test_쓰고_읽는다():
    folder = _sandbox()
    engine = _engine(폴더=folder)
    try:
        _run(engine, op="write", path="${폴더}/a.txt", content="안녕 세상")
        _run(engine, op="read", path="${폴더}/a.txt", var_name="내용")
        assert engine.variables["내용"] == "안녕 세상"
    finally:
        shutil.rmtree(folder, ignore_errors=True)


def test_쓸_내용에_변수가_통한다():
    folder = _sandbox()
    engine = _engine(폴더=folder, 결과="12340")
    try:
        _run(engine, op="write", path="${폴더}/a.txt", content="값: ${결과}")
        with open(os.path.join(folder, "a.txt"), encoding="utf-8-sig") as handle:
            assert handle.read() == "값: 12340"
    finally:
        shutil.rmtree(folder, ignore_errors=True)


def test_이어_쓰기는_앞의_내용을_지우지_않는다():
    folder = _sandbox()
    engine = _engine(폴더=folder)
    try:
        _run(engine, op="write", path="${폴더}/log.txt", content="첫줄\n")
        _run(engine, op="append", path="${폴더}/log.txt", content="둘째줄\n")
        with open(os.path.join(folder, "log.txt"), encoding="utf-8-sig") as handle:
            assert handle.read() == "첫줄\n둘째줄\n"
    finally:
        shutil.rmtree(folder, ignore_errors=True)


def test_있는지_확인은_1과_0으로_담긴다():
    """글자로 담으면 조건에서 크기 비교를 못 한다. "있으면"을 바로 물을 수 있어야 한다."""
    folder = _sandbox()
    engine = _engine(폴더=folder)
    try:
        _run(engine, op="write", path="${폴더}/a.txt", content="x")
        _run(engine, op="exists", path="${폴더}/a.txt", var_name="있음")
        assert engine.variables["있음"] == 1.0
        _run(engine, op="exists", path="${폴더}/없다.txt", var_name="있음")
        assert engine.variables["있음"] == 0.0
        assert engine._evaluate_single_condition(
            {"cond_type": "variable", "var_name": "있음", "var_operator": "==",
             "var_value": 0}, None, (0, 0)) is True
    finally:
        shutil.rmtree(folder, ignore_errors=True)


def test_크기는_바이트_숫자로_담긴다():
    folder = _sandbox()
    engine = _engine(폴더=folder)
    try:
        _run(engine, op="write", path="${폴더}/a.txt", content="12345")
        _run(engine, op="size", path="${폴더}/a.txt", var_name="크기")
        assert engine.variables["크기"] >= 5.0
    finally:
        shutil.rmtree(folder, ignore_errors=True)


def test_폴더를_만든다_이미_있어도_실패가_아니다():
    folder = _sandbox()
    engine = _engine(폴더=folder)
    try:
        _run(engine, op="mkdir", path="${폴더}/새폴더/안쪽")
        assert os.path.isdir(os.path.join(folder, "새폴더", "안쪽"))
        _run(engine, op="mkdir", path="${폴더}/새폴더/안쪽")   # 두 번 해도 조용히 통과
        assert engine.last_failure is None
    finally:
        shutil.rmtree(folder, ignore_errors=True)


def test_옮기기가_곧_이름_바꾸기다():
    folder = _sandbox()
    engine = _engine(폴더=folder)
    try:
        _run(engine, op="write", path="${폴더}/옛이름.txt", content="x")
        _run(engine, op="move", path="${폴더}/옛이름.txt", dest="${폴더}/새이름.txt")
        assert os.path.exists(os.path.join(folder, "새이름.txt"))
        assert not os.path.exists(os.path.join(folder, "옛이름.txt"))
    finally:
        shutil.rmtree(folder, ignore_errors=True)


def test_목적지가_폴더면_그_안으로_들어간다():
    """탐색기에서 끌어다 놓는 것과 같은 뜻이어야 한다."""
    folder = _sandbox()
    engine = _engine(폴더=folder)
    try:
        os.makedirs(os.path.join(folder, "보관"))
        _run(engine, op="write", path="${폴더}/a.txt", content="x")
        _run(engine, op="copy", path="${폴더}/a.txt", dest="${폴더}/보관")
        assert os.path.exists(os.path.join(folder, "보관", "a.txt"))
    finally:
        shutil.rmtree(folder, ignore_errors=True)


def test_목록은_줄바꿈으로_이어진다():
    """목록에 새 변수 종류를 만들지 않는다 - 나누기(text_edit op=split)와 같은 방식이다."""
    folder = _sandbox()
    engine = _engine(폴더=folder)
    try:
        for name in ("b.txt", "a.txt", "c.log"):
            _run(engine, op="write", path=f"${{폴더}}/{name}", content="x")
        _run(engine, op="list", path="${폴더}", var_name="목록", name_pattern="*.txt")
        assert engine.variables["목록"] == "a.txt\nb.txt"
    finally:
        shutil.rmtree(folder, ignore_errors=True)


def test_목록은_하위_폴더까지_훑을_수_있다():
    folder = _sandbox()
    engine = _engine(폴더=folder)
    try:
        os.makedirs(os.path.join(folder, "안쪽"))
        _run(engine, op="write", path="${폴더}/겉.txt", content="x")
        _run(engine, op="write", path="${폴더}/안쪽/속.txt", content="x")
        _run(engine, op="list", path="${폴더}", var_name="얕게")
        assert engine.variables["얕게"] == "겉.txt"
        _run(engine, op="list", path="${폴더}", var_name="깊게", recursive=True)
        assert sorted(engine.variables["깊게"].split("\n")) == ["겉.txt", "속.txt"]
    finally:
        shutil.rmtree(folder, ignore_errors=True)


def test_목록에서_폴더만_고를_수_있다():
    folder = _sandbox()
    engine = _engine(폴더=folder)
    try:
        os.makedirs(os.path.join(folder, "하위"))
        _run(engine, op="write", path="${폴더}/파일.txt", content="x")
        _run(engine, op="list", path="${폴더}", var_name="목록", list_kind="folders")
        assert engine.variables["목록"] == "하위"
    finally:
        shutil.rmtree(folder, ignore_errors=True)


# ── 되돌릴 수 없는 일에 대한 기본값 ─────────────────────────────────────
def test_삭제는_기본이_휴지통이라_되돌릴_수_있다():
    """영구 삭제가 기본이면 잘못 지운 순간 끝이다."""
    folder = _sandbox()
    engine = _engine(폴더=folder)
    sent = []
    engine._send_to_recycle_bin = lambda path: (sent.append(path),
                                                os.remove(path))[0]
    try:
        _run(engine, op="write", path="${폴더}/삭제할것.txt", content="x")
        _run(engine, op="delete", path="${폴더}/삭제할것.txt")
        assert len(sent) == 1, "휴지통을 거치지 않고 삭제했다"
        assert not os.path.exists(os.path.join(folder, "삭제할것.txt"))
    finally:
        shutil.rmtree(folder, ignore_errors=True)


def test_영구_삭제는_따로_켜야_한다():
    folder = _sandbox()
    engine = _engine(폴더=folder)
    sent = []
    engine._send_to_recycle_bin = lambda path: sent.append(path)
    try:
        _run(engine, op="write", path="${폴더}/삭제할것.txt", content="x")
        _run(engine, op="delete", path="${폴더}/삭제할것.txt", permanent=True)
        assert sent == [], "영구 삭제인데 휴지통을 거쳤다"
        assert not os.path.exists(os.path.join(folder, "삭제할것.txt"))
    finally:
        shutil.rmtree(folder, ignore_errors=True)


def test_자기_자신으로_옮겨도_파일이_사라지지_않는다():
    """**실측으로 잡은 데이터 손실.** 덮어쓰기를 켠 채 원본과 같은 곳으로 옮기면,
    덮어쓰기 갈래가 원본을 지운 뒤 그것을 옮기려다 실패해서 **파일이 사라졌다.**

    이름 바꾸기 액션에서 새 이름이 옛 이름과 같아지는 것은 흔한 일이다
    (화면에서 읽은 이름이 그대로일 때). 이미 원하는 상태이므로 건너뛴다."""
    folder = _sandbox()
    engine = _engine(폴더=folder)
    try:
        _run(engine, op="write", path="${폴더}/소중한것.txt", content="지키고 싶은 내용")
        target = os.path.join(folder, "소중한것.txt")
        _run(engine, op="move", path=target, dest=target, overwrite=True)
        assert os.path.exists(target), "자기 자신으로 이동하다가 파일이 사라졌다"
        with open(target, encoding="utf-8-sig") as handle:
            assert handle.read() == "지키고 싶은 내용"
    finally:
        shutil.rmtree(folder, ignore_errors=True)


def test_같은_파일을_가리키는_다른_표기도_알아본다():
    """Windows는 대소문자를 안 가리고, `sub\\..\\a.txt`도 같은 파일이다.
    경로 글자만 비교하면 이것들이 전부 "다른 파일"로 보여 위 사고가 그대로 난다."""
    folder = _sandbox()
    engine = _engine(폴더=folder)
    try:
        os.makedirs(os.path.join(folder, "sub"), exist_ok=True)
        _run(engine, op="write", path="${폴더}/A.txt", content="내용")
        target = os.path.join(folder, "A.txt")
        for other in (os.path.join(folder, "a.TXT"),
                      os.path.join(folder, "sub", "..", "A.txt")):
            _run(engine, op="move", path=target, dest=other, overwrite=True)
            assert os.path.exists(target), f"{other} 로 옮기다 파일이 사라졌다"
    finally:
        shutil.rmtree(folder, ignore_errors=True)


def test_덮어쓰기는_기본이_꺼짐이다():
    """"복사했더니 원래 있던 게 없어졌다"는 되돌릴 수 없다."""
    folder = _sandbox()
    engine = _engine(폴더=folder)
    try:
        _run(engine, op="write", path="${폴더}/a.txt", content="새것")
        _run(engine, op="write", path="${폴더}/b.txt", content="지키고싶은것")
        _run(engine, op="copy", path="${폴더}/a.txt", dest="${폴더}/b.txt")
        with open(os.path.join(folder, "b.txt"), encoding="utf-8-sig") as handle:
            assert handle.read() == "지키고싶은것", "덮어쓰기를 안 켰는데 덮어썼다"
        assert (engine.last_failure or {}).get("kind") == "file_op_failed"
    finally:
        shutil.rmtree(folder, ignore_errors=True)


def test_덮어쓰기를_켜면_덮어쓴다():
    folder = _sandbox()
    engine = _engine(폴더=folder)
    try:
        _run(engine, op="write", path="${폴더}/a.txt", content="새것")
        _run(engine, op="write", path="${폴더}/b.txt", content="옛것")
        _run(engine, op="copy", path="${폴더}/a.txt", dest="${폴더}/b.txt",
             overwrite=True)
        with open(os.path.join(folder, "b.txt"), encoding="utf-8-sig") as handle:
            assert handle.read() == "새것"
    finally:
        shutil.rmtree(folder, ignore_errors=True)


def test_쓰기도_이미_있으면_덮지_않는다():
    folder = _sandbox()
    engine = _engine(폴더=folder)
    try:
        _run(engine, op="write", path="${폴더}/a.txt", content="원래것")
        _run(engine, op="write", path="${폴더}/a.txt", content="새것")
        with open(os.path.join(folder, "a.txt"), encoding="utf-8-sig") as handle:
            assert handle.read() == "원래것"
    finally:
        shutil.rmtree(folder, ignore_errors=True)


def test_드라이브_뿌리와_시스템_폴더는_지우지_않는다():
    """경로에 넣은 변수가 빈 값이 되어 엉뚱한 곳을 가리키는 실수는 흔하고,
    그 결과는 되돌릴 수 없다."""
    protected = ["C:\\", "C:/", os.environ.get("SystemRoot", "C:\\Windows"),
                 os.path.join(os.environ.get("SystemRoot", "C:\\Windows"), "System32"),
                 os.environ.get("ProgramFiles", "C:\\Program Files"), ""]
    for path in protected:
        assert MacroEngine._is_protected_path(path) is True, path
    assert MacroEngine._is_protected_path(tempfile.gettempdir()) is False


def test_보호된_경로에_삭제를_걸면_실행하지_않는다():
    engine = _engine()
    sent = []
    engine._send_to_recycle_bin = lambda path: sent.append(path)
    _run(engine, op="delete", path=os.environ.get("SystemRoot", "C:\\Windows"))
    assert sent == [], "시스템 폴더를 삭제하려 들었다"
    assert (engine.last_failure or {}).get("kind") == "file_op_failed"


def test_이미_없는_것을_지우는_것은_실패가_아니다():
    """창 닫기와 같은 원칙 - 이미 그 상태인 것은 실패가 아니다."""
    folder = _sandbox()
    engine = _engine(폴더=folder)
    try:
        _run(engine, op="delete", path="${폴더}/없는파일.txt")
        assert engine.last_failure is None
        assert engine.is_running is True
    finally:
        shutil.rmtree(folder, ignore_errors=True)


def test_실패하면_정지할_수도_있다():
    engine = _engine()
    try:
        _run(engine, op="read", path="C:\\없는파일_12345.txt", var_name="x",
             on_error="stop")
        raise AssertionError("정지하지 않았다")
    except macro_core.MacroTriggerException:
        pass
    assert engine.is_running is False


def test_리허설에서는_파일을_바꾸지_않는다():
    engine = _engine()
    label = engine._describe_action_for_dry_run(
        {"type": "file_op", "op": "delete", "path": "C:\\중요.txt", "name": "삭제"})
    assert "리허설에서는 실행하지 않습니다" in label, label
    assert "휴지통" in label, label


# ── 스크립트 왕복 ───────────────────────────────────────────────────────
FILE_SRC = '''
cycle "파일정리":
    file "있나" op=exists path="${경로}" into="있음"
    file "보관" op=copy path="${원본}" dest="C:\\\\보관" overwrite
    file "치우기" op=delete path="${임시}" permanent
    file "기록" op=append path="C:\\\\log.txt" content="${결과}" encoding=cp949
    file "목록" op=list path="${폴더}" into="목록" match="*.xlsx" kind=both recursive full
    file "만들기" op=mkdir path="${폴더}/새것" on_error=stop

sequence:
    run cycle "파일정리"
'''


def _snapshot(data):
    return sorted(
        (a.get("name"), a.get("op"), a.get("path"), a.get("dest"), a.get("var_name"),
         a.get("content"), a.get("encoding"), a.get("name_pattern"), a.get("list_kind"),
         a.get("overwrite"), a.get("permanent"), a.get("recursive"), a.get("full_path"),
         a.get("on_error"))
        for a in data["actions"].values() if a.get("type") == "file_op")


def test_스크립트로_읽힌다():
    data = script_format.parse_script(FILE_SRC, assets_dir=None)
    acts = {a["name"]: a for a in data["actions"].values()}
    assert acts["있나"]["op"] == "exists" and acts["있나"]["var_name"] == "있음"
    assert acts["보관"]["dest"] == "C:\\보관" and acts["보관"]["overwrite"] is True
    assert acts["치우기"]["permanent"] is True
    assert acts["기록"]["encoding"] == "cp949"
    assert acts["목록"]["name_pattern"] == "*.xlsx"
    assert acts["목록"]["list_kind"] == "both"
    assert acts["목록"]["recursive"] is True and acts["목록"]["full_path"] is True
    assert acts["만들기"]["on_error"] == "stop"


def test_왕복해도_그대로다():
    first = script_format.parse_script(FILE_SRC, assets_dir=None)
    text = script_format.generate_script(first, assets_dir=None)
    second = script_format.parse_script(text, assets_dir=None)
    assert _snapshot(first) == _snapshot(second)
    assert "raw_action" not in text, "읽을 수 있는 문장 대신 base64로 나갔다"


def test_작업에_없는_칸은_내보내지_않는다():
    """`op=delete`인데 `content=`가 붙은 줄이 나가면 읽는 사람도 AI도 동작하는 줄 안다."""
    data = script_format.parse_script(
        'cycle "c":\n    file "a" op=delete path="x"\n\nsequence:\n    run cycle "c"\n',
        assets_dir=None)
    for action in data["actions"].values():
        action["content"] = "사용되지 않는 값"
        action["dest"] = "사용되지 않는 값"
    text = script_format.generate_script(data, assets_dir=None)
    assert "content=" not in text, text
    assert "dest=" not in text, text


def test_잘못_쓰면_무엇이_틀렸는지_알려준다():
    bad = [
        ('file "a" path="x"', "op"),
        ('file "a" op=없는작업 path="x"', "op"),
        ('file "a" op=copy path="x"', "dest"),
        ('file "a" op=exists path="x"', "into"),
        ('file "a" op=list path="x" into="v" kind=이상함', "kind"),
    ]
    for line, expected in bad:
        src = f'cycle "c":\n    {line}\n\nsequence:\n    run cycle "c"\n'
        try:
            script_format.parse_script(src, assets_dir=None)
            raise AssertionError(f"오류를 안 냈다: {line}")
        except script_format.ScriptParseError as exc:
            assert expected in str(exc), f"{line} -> {exc}"


def test_경로로_읽는_변수는_안_쓰는_변수로_잘못_보고되지_않는다():
    data = script_format.parse_script(FILE_SRC, assets_dir=None)
    warnings = script_format._check_variable_use(data)
    assert not any("경로" in w and "안 쓰" in w for w in warnings), warnings
