# SPDX-FileCopyrightText: 2026 ORNel
# SPDX-License-Identifier: GPL-3.0-only
"""만들 때 거절하는 설정은 **고칠 때도** 거절해야 한다.

만들기 검사는 요청 하나만 보면 됐다. 고치기는 **보내온 칸과 이미 저장돼 있던 칸이 섞여**
결과가 정해진다. 그래서 칸을 하나씩 따로 보면 "주소를 지운 웹 이동"이나 "영역을 안 고른
영역 저장"처럼 둘이 함께여야만 말이 되는 조합을 놓친다 - 그대로 저장되면 사용자는 성공한
줄 알고 매크로를 돌리고, 실행 중에야 실패한다.

세 가지를 함께 지킨다:
  - 멀쩡하던 액션을 망가뜨리는 편집은 거절한다
  - **이미 망가져 있던 액션은 막지 않는다**(예전 파일에서 읽어 온 것. 막으면 메모 한 줄
    고치려던 사용자가 아무것도 저장 못 한다)
  - 거절된 편집은 이름·메모까지 **하나도** 바꾸지 않는다
"""
import os
import sys
import tempfile


def _srv():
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


def _create(srv, fn_name, model_name, **payload):
    res = getattr(srv, fn_name)(
        getattr(srv, model_name)(cycle_index=0, name="시험액션", **payload))
    assert res.get("status") == "created", res
    return res["action_id"]


# (설명, 만들기 함수, 모델, 제대로 된 값, 망가뜨리는 수정)
망가뜨리는_편집 = [
    ("웹 이동에서 주소를 삭제한다", "create_browser", "BrowserCreateRequest",
     dict(op="goto", url="https://a.b"), dict(op="goto", url="")),
    ("웹 클릭에서 선택자를 삭제한다", "create_browser", "BrowserCreateRequest",
     dict(op="click", selector="#a"), dict(op="click", selector="")),
    ("복사에서 목적지를 삭제한다", "create_file_op", "FileOpCreateRequest",
     dict(op="copy", path="C:/a", dest="C:/b"), dict(op="copy", path="C:/a", dest="")),
    ("명령을 삭제한다", "create_run_command", "RunCommandCreateRequest",
     dict(command="echo a"), dict(command="   ")),
    ("프로그램 이름을 삭제한다", "create_process_ctl", "ProcessCtlCreateRequest",
     dict(op="kill", process_name="a.exe"), dict(op="kill", process_name="  ")),
    ("창 다루기에서 제목과 프로그램을 둘 다 삭제한다", "create_window_ctl", "WindowCtlCreateRequest",
     dict(op="focus", target="match", title_pattern="메모장"),
     dict(op="focus", target="match", title_pattern="", process_name="")),
    ("영역을 안 선택하고 영역 저장으로 변경한다", "create_screenshot", "ScreenshotCreateRequest",
     dict(path="C:/s.png", area="screen"), dict(path="C:/s.png", area="region")),
    ("화면 저장의 경로를 삭제한다", "create_screenshot", "ScreenshotCreateRequest",
     dict(path="C:/s.png", area="screen"), dict(path="   ", area="screen")),
    ("알림 문구를 삭제한다", "create_notify", "NotifyCreateRequest",
     dict(message="본문"), dict(message="   ")),
    ("변경하기에서 찾을 텍스트를 삭제한다", "create_text_edit", "TextEditCreateRequest",
     dict(var_name="ㄱ", op="replace", source_text="x", find="가"),
     dict(var_name="ㄱ", op="replace", source_text="x", find="")),
    ("추출하기에서 정규식을 삭제한다", "create_text_edit", "TextEditCreateRequest",
     dict(var_name="ㄱ", op="extract", source_text="x", pattern="(a)"),
     dict(var_name="ㄱ", op="extract", source_text="x", pattern="")),
    ("몇 번째 조각에 숫자가 아닌 것을 추가한다", "create_text_edit", "TextEditCreateRequest",
     dict(var_name="ㄱ", op="split", source_text="a,b", separator=","),
     dict(var_name="ㄱ", op="split", source_text="a,b", separator=",", index="두번째")),
]


def test_멀쩡하던_액션을_망가뜨리는_편집은_거절한다():
    for 설명, fn_name, model_name, 좋은것, 나쁜것 in 망가뜨리는_편집:
        srv = _srv()
        # 같은 값으로 **만들 수는 없다**는 것부터 확인한다 - 이 시험의 전제다.
        만들기 = getattr(srv, fn_name)(
            getattr(srv, model_name)(cycle_index=0, name="x", **나쁜것))
        assert 만들기.get("status") != "created", f"{설명}: 만들 때부터 통과한다"

        aid = _create(srv, fn_name, model_name, **좋은것)
        out = srv.edit_action(srv.ActionEditRequest(action_id=aid, **나쁜것))
        assert out.get("status") == "error", f"{설명}: 수정으로는 통과했다"
        assert out.get("message"), f"{설명}: 거절했는데 이유가 없다"


def test_이미_망가진_액션은_계속_고칠_수_있다():
    """예전 파일에서 읽어 온 액션이 이 검사에 걸리면, 메모 한 줄 고치려던 사용자가
    아무것도 저장 못 하게 된다."""
    srv = _srv()
    aid = srv.engine._create_action_entry("browser", [])
    srv.engine.actions[aid].update({"op": "goto", "url": ""})
    srv.engine.cycles[0]["actions"].append({"action_id": aid})

    out = srv.edit_action(srv.ActionEditRequest(action_id=aid, memo="메모 한 줄"))
    assert out.get("status") == "updated", out
    assert srv.engine.actions[aid].get("memo") == "메모 한 줄"


def test_망가진_것을_고쳐_멀쩡하게_만들_수_있다():
    srv = _srv()
    aid = srv.engine._create_action_entry("browser", [])
    srv.engine.actions[aid].update({"op": "goto", "url": ""})
    srv.engine.cycles[0]["actions"].append({"action_id": aid})

    out = srv.edit_action(srv.ActionEditRequest(action_id=aid, op="goto", url="https://a.b"))
    assert out.get("status") == "updated", out
    assert srv.engine.actions[aid]["url"] == "https://a.b"

    # 멀쩡해졌으니 이제는 다시 망가뜨리지 못한다.
    다시 = srv.edit_action(srv.ActionEditRequest(action_id=aid, op="goto", url="   "))
    assert 다시.get("status") == "error", 다시


def test_거절된_편집은_아무것도_안_바꾼다():
    """응답은 실패인데 이름만 바뀌어 있으면, 사용자는 무엇이 저장됐는지 알 수 없다."""
    srv = _srv()
    aid = _create(srv, "create_notify", "NotifyCreateRequest", message="원래문구")
    srv.engine.actions[aid]["name"] = "원래이름"

    out = srv.edit_action(srv.ActionEditRequest(
        action_id=aid, name="새이름", memo="새메모", message="   ", sound=True))
    assert out.get("status") == "error", out

    action = srv.engine.actions[aid]
    assert action.get("name") == "원래이름"
    assert "memo" not in action
    assert action.get("message") == "원래문구"
    assert action.get("sound") is False


def test_멀쩡한_편집은_그대로_통한다():
    """검사를 더했다고 평범한 수정까지 막히면 안 된다."""
    srv = _srv()
    aid = _create(srv, "create_file_op", "FileOpCreateRequest",
                  op="copy", path="C:/a", dest="C:/b")
    out = srv.edit_action(srv.ActionEditRequest(
        action_id=aid, op="move", path="C:/c", dest="C:/d", overwrite=True))
    assert out.get("status") == "updated", out
    action = srv.engine.actions[aid]
    assert (action["op"], action["path"], action["dest"], action["overwrite"]) == (
        "move", "C:/c", "C:/d", True)
