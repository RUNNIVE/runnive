# SPDX-FileCopyrightText: 2026 ORNel
# SPDX-License-Identifier: GPL-3.0-only
"""액션을 **고쳐서** 담을 변수 이름을 바꿔도 그 변수가 변수 관리 탭에 생기는가.

만들기 엔드포인트는 전부 담을 변수를 미리 만들어 둔다("값이 어디 갔지"를 막으려고).
수정은 안 했다 - 그래서 액션을 고쳐 변수 이름을 바꾸면 그 변수는 **한 번 돌려 보기
전까지 아무 데도 안 보였다**. 처음 값을 정할 수도, 조건에 걸 수도 없었다.

여기 시험은 그 짝을 지킨다. 함께 지키는 두 가지가 더 있다:

  - **처음 값의 종류**: 숫자를 담는 자리(있나?/크기/켜졌나/종료코드)는 숫자로 시작해야
    조건의 크기 비교가 첫 실행 전부터 통한다.
  - **담길 일이 없는 자리에는 안 만든다**: 폴더 만들기·강제 종료·안 기다리는 명령은
    받아올 결과가 없는데 변수만 생기면 사용자는 값이 안 채워지는 이유를 알 수 없다.
"""
import os
import sys
import tempfile


def _srv():
    """서버 모듈을 빈 상태로 돌려둔다.

    **모듈 전역을 갈아끼우지 않는다.** 시험은 한 프로세스에서 줄지어 돌아서,
    여기서 바꿔놓으면 뒤에 오는 시험이 바뀜 것을 그대로 물려받는다(실제로
    그러다 되돌리기 시험 16개를 한꺼번에 깨뜨렸다)."""
    os.environ.setdefault("ORNEL_DATA_DIR",
                          os.path.join(tempfile.gettempdir(), "ornel_tests"))
    sys.path.insert(0, os.getcwd())
    import backend.server as srv
    if srv.engine is None:
        srv.engine = srv.MacroEngine()
    srv.engine.cycles = [{"name": "사이클1", "actions": []}]
    srv.engine.actions = {}
    srv.engine.variables = {}
    srv.engine.variable_initial = {}
    return srv


def _make_then_edit(srv, fn, model, made, edited):
    res = fn(model(cycle_index=0, name="시험액션", **made))
    assert res.get("status") == "created", res
    out = srv.edit_action(srv.ActionEditRequest(action_id=res["action_id"], **edited))
    assert out.get("status") == "updated", out
    return srv.engine


# ── 수정으로 바꾼 변수도 변수 탭에 생긴다 ────────────────────────────────
def test_글자_손질의_담을_변수를_고치면_변수가_생긴다():
    srv = _srv()
    engine = _make_then_edit(
        srv, srv.create_text_edit, srv.TextEditCreateRequest,
        dict(var_name="처음", op="upper", source_text="abc"),
        dict(var_name="변경한것", op="upper", source_text="abc"))
    assert "변경한것" in engine.variables
    assert "변경한것" in engine.variable_initial


def test_명령_실행의_출력_변수를_고치면_변수가_생긴다():
    srv = _srv()
    engine = _make_then_edit(
        srv, srv.create_run_command, srv.RunCommandCreateRequest,
        dict(command="echo a", output_var="처음"),
        dict(command="echo a", output_var="변경한것"))
    assert engine.variables.get("변경한것") == ""


def test_값_담기의_변수를_고쳐도_생긴다():
    """새 액션만의 문제가 아니었다 - 오래된 변수에 값 저장도 같이 빠져 있었다."""
    srv = _srv()
    engine = _make_then_edit(
        srv, srv.create_capture_value, srv.CaptureValueCreateRequest,
        dict(source="clipboard", var_name="처음"),
        dict(source="clipboard", var_name="변경한것"))
    assert "변경한것" in engine.variables


# ── 처음 값의 종류 ───────────────────────────────────────────────────────
def test_숫자를_담는_자리는_숫자로_시작한다():
    srv = _srv()
    engine = _make_then_edit(
        srv, srv.create_file_op, srv.FileOpCreateRequest,
        dict(op="exists", path="C:/a", var_name="처음"),
        dict(op="exists", path="C:/a", var_name="있나"))
    assert engine.variables["있나"] == 0.0
    assert isinstance(engine.variables["있나"], float)

    srv2 = _srv()
    engine2 = _make_then_edit(
        srv2, srv2.create_run_command, srv2.RunCommandCreateRequest,
        dict(command="echo a", exit_code_var="처음"),
        dict(command="echo a", exit_code_var="종료코드"))
    assert engine2.variables["종료코드"] == 0.0


def test_글자를_담는_자리는_글자로_시작한다():
    srv = _srv()
    engine = _make_then_edit(
        srv, srv.create_file_op, srv.FileOpCreateRequest,
        dict(op="read", path="C:/a", var_name="처음"),
        dict(op="read", path="C:/a", var_name="내용"))
    assert engine.variables["내용"] == ""


def test_연산까지_함께_바꾸면_새_연산을_기준으로_한다():
    """같은 편집에서 읽기 -> 있나?로 바뀌면 처음 값도 숫자여야 한다."""
    srv = _srv()
    engine = _make_then_edit(
        srv, srv.create_file_op, srv.FileOpCreateRequest,
        dict(op="read", path="C:/a", var_name="처음"),
        dict(op="exists", path="C:/a", var_name="있나"))
    assert engine.variables["있나"] == 0.0


# ── 담길 일이 없는 자리에는 만들지 않는다 ────────────────────────────────
def test_담을_것이_없는_연산에는_변수를_안_만든다():
    for fn_name, model_name, made, edited in (
            ("create_file_op", "FileOpCreateRequest",
             dict(op="mkdir", path="C:/a"), dict(op="mkdir", path="C:/a", var_name="빈것")),
            ("create_browser", "BrowserCreateRequest",
             dict(op="goto", url="https://a.b"),
             dict(op="goto", url="https://a.b", var_name="빈것")),
            ("create_process_ctl", "ProcessCtlCreateRequest",
             dict(op="kill", process_name="a.exe"),
             dict(op="kill", process_name="a.exe", var_name="빈것")),
            ("create_run_command", "RunCommandCreateRequest",
             dict(command="echo a", wait=False),
             dict(command="echo a", wait=False, output_var="빈것")),
    ):
        srv = _srv()
        engine = _make_then_edit(srv, getattr(srv, fn_name),
                                 getattr(srv, model_name), made, edited)
        assert "빈것" not in engine.variables, f"{fn_name}: 저장될 일이 없는데 변수를 만들었다"


def test_변수와_상관없는_액션에는_안_만든다():
    srv = _srv()
    aid = srv.engine._create_action_entry("single", [(1, 2)])
    srv.engine.cycles[0]["actions"].append({"action_id": aid})
    srv.edit_action(srv.ActionEditRequest(action_id=aid, var_name="엉뚱"))
    assert "엉뚱" not in srv.engine.variables


def test_이미_있는_변수의_값은_안_건드린다():
    """고쳐서 이미 쓰던 변수를 가리키게 해도, 그 변수에 들어 있던 값이 지워지면 안 된다."""
    srv = _srv()
    srv.engine.variables["사용하던변수"] = "소중한 값"
    srv.engine.variable_initial["사용하던변수"] = "소중한 값"
    engine = _make_then_edit(
        srv, srv.create_text_edit, srv.TextEditCreateRequest,
        dict(var_name="처음", op="upper", source_text="abc"),
        dict(var_name="사용하던변수", op="upper", source_text="abc"))
    assert engine.variables["사용하던변수"] == "소중한 값"
