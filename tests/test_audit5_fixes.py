# SPDX-FileCopyrightText: 2026 ORNel
# SPDX-License-Identifier: GPL-3.0-only
"""개선_계획_5차.md의 B1·B2·B4·B5·B6·A3·C1~C6."""

import os
import sys
import time
import types

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

import pytest

import window_utils
from backend.input_watch import RawStopKeys
from macro_core import MacroEngine

WIN, F9, F10 = 0x5B, 0x78, 0x79


# ---- B1
def _raw(fired):
    raw = RawStopKeys(lambda: fired.append("stop"), keys=["f10"])
    raw.set_idle_handlers({"f9": lambda: fired.append("f9")})
    raw.idle_owner = True
    return raw


def _wait_for(fired, value):
    deadline = time.time() + 1
    while value not in fired and time.time() < deadline:
        time.sleep(0.01)
    return value in fired


def test_잠금_화면에서_뗀_Win은_단축키를_막지_않는다():
    fired = []
    raw = _raw(fired)
    raw.key_is_down = lambda vk: False          # 실제로는 이미 뗐다
    raw.handle_key(WIN, False, injected=False)  # 뗌은 잠금 화면에서 일어나 오지 않았다
    raw.handle_key(F9, False, injected=False)
    assert _wait_for(fired, "f9")
    assert WIN not in raw._down


def test_정말_Win을_누르고_있으면_F9가_아니다():
    fired = []
    raw = _raw(fired)
    raw.key_is_down = lambda vk: vk == WIN
    raw.handle_key(WIN, False, injected=False)
    raw.handle_key(F9, False, injected=False)
    time.sleep(0.1)
    assert fired == [] and WIN in raw._down


# ---- B2
class _Watch:
    is_running = True
    yield_to_others = True
    macro_name = "감시"

    def __init__(self, paused):
        self.is_paused = paused
        self.calls = []

    def pause_macro(self):
        self.calls.append("pause")
        self.is_paused = True
        return True

    def resume_macro(self):
        self.calls.append("resume")
        self.is_paused = False
        return True


def test_사람이_멈춰_둔_감시는_다른_실행이_끝나도_그대로다(monkeypatch):
    import backend.server as server
    watch = _Watch(paused=True)
    monkeypatch.setattr(server, "_WATCH_YIELD", {"active": False, "macro": ""})
    monkeypatch.setattr(server, "broadcast_status", lambda *a, **k: None)
    monkeypatch.setattr(server, "engine", watch)
    monkeypatch.setattr(server, "agent_runtime", types.SimpleNamespace(has_active_run=lambda: True))
    assert server._yield_watch() is True
    server._resume_yielded_watch()
    assert watch.calls == [] and watch.is_paused


# ---- B4
def test_잠깐_잠긴_파일은_다시_시도해_바꾼다():
    tries = []

    def replace(_a, _b):
        tries.append(1)
        if len(tries) < 3:
            raise PermissionError(13, "잠김")
        return "됨"
    assert window_utils.retry_locked(replace, "가", "나", delays=(0, 0, 0)) == "됨"
    assert len(tries) == 3


def test_끝내_잠겨_있으면_오류를_숨기지_않는다():
    def replace(_a, _b):
        raise PermissionError(13, "잠김")
    with pytest.raises(PermissionError):
        window_utils.retry_locked(replace, "가", "나", delays=(0, 0))


def test_다른_오류는_다시_시도하지_않는다():
    tries = []

    def replace(_a, _b):
        tries.append(1)
        raise FileNotFoundError("없음")
    with pytest.raises(FileNotFoundError):
        window_utils.retry_locked(replace, "가", "나", delays=(0, 0))
    assert len(tries) == 1


# ---- B5
def test_다운로드_폴더는_Windows에게_묻는다():
    found = window_utils.downloads_folder()
    assert os.path.isabs(found) and "Downloads" in found or os.path.isdir(found)


def test_파일_받기는_진짜_다운로드_폴더를_본다(monkeypatch):
    monkeypatch.setattr(window_utils, "downloads_folder", lambda: r"D:\내려받기")
    assert MacroEngine()._downloads_folder() == r"D:\내려받기"


# ---- B6
def test_AI_변경_기록은_매크로_목록에_안_뜬다():
    import backend.server as server
    assert os.path.dirname(server.AI_UNSEEN_CHANGES_PATH) == server.DATA_DIR


# ---- C1
def _takeover_engine(monkeypatch):
    clock = {"tick": 100}
    eng = MacroEngine()
    eng.stop_on_user_input = True
    eng.is_running = True
    eng._pause_gate.set()
    eng.TAKEOVER_KEY_GRACE = 0.0
    monkeypatch.setattr(eng, "_pointer_now", lambda: (5, 5))
    monkeypatch.setattr(window_utils, "last_input_tick", lambda: clock["tick"])
    return eng, clock


def test_시작_전부터_누르던_키를_뗀_것은_사람이_잡은_게_아니다(monkeypatch):
    eng, clock = _takeover_engine(monkeypatch)
    held = {"keys": {F9}}
    monkeypatch.setattr(window_utils, "keys_held", lambda: set(held["keys"]))
    anchor = eng._takeover_anchor()
    held["keys"] = set()
    clock["tick"] = 101
    assert eng._user_took_over(anchor) is False
    assert eng._user_took_over(anchor) is False
    clock["tick"] = 102                         # 그 뒤에 새로 친 키는 사람이다
    assert eng._user_took_over(anchor) is False
    assert eng._user_took_over(anchor) is True


def test_아무_키도_안_누르고_시작했으면_키_입력은_사람이다(monkeypatch):
    eng, clock = _takeover_engine(monkeypatch)
    monkeypatch.setattr(window_utils, "keys_held", lambda: set())
    anchor = eng._takeover_anchor()
    clock["tick"] = 101
    assert eng._user_took_over(anchor) is False
    assert eng._user_took_over(anchor) is True


# ---- C2
def test_화면_보기를_거절하면_잠시_다시_묻지_않는다(monkeypatch):
    import backend.server as server
    notices = []
    monkeypatch.setattr(server, "_CAPTURE_REQUESTS", {})
    monkeypatch.setattr(server, "_CAPTURE_DENIED", {})
    monkeypatch.setattr(server, "broadcast_status", notices.append)
    monkeypatch.setattr(server.app_notifier, "show_approval_notice", lambda *a, **k: None)
    monkeypatch.setattr(server, "_not_desktop_window", lambda _r: None)
    assert server._request_capture_permission("claude").status_code == 403
    assert server.local_answer_capture_request(
        server.CaptureRequestAnswer(connection="claude", approved=False), None)["status"] == "denied"
    notices.clear()
    response = server._request_capture_permission("claude")
    assert response.status_code == 403 and b"capture_permission_denied" in response.body
    assert notices == [] and "claude" not in server._CAPTURE_REQUESTS


# ---- 6차 디버깅 D4
@pytest.mark.parametrize("template, shell", [
    ("cmd /c echo ${v}", "powershell"), ("cmd.exe /k echo ${v}", "powershell"), ("iex ${v}", "powershell"),
    ("powershell -NoProfile -Command echo ${v}", "cmd"), ("call echo ${v}", "cmd"),
])
def test_셸을_또_부르는_명령에는_특수_문자_값을_안_넣는다(template, shell):
    eng = MacroEngine()
    eng.variables["v"] = "x&echo.PWN>m"
    with pytest.raises(eng.CommandValueRefused):
        eng._expand_command(template, shell, "시험")
    eng.variables["v"] = r"C:\보고서\1월.xlsx"
    assert "1월.xlsx" in eng._expand_command(template, shell, "시험")


def test_셸을_안_부르는_명령은_예전처럼_감싸서_넣는다():
    eng = MacroEngine()
    eng.variables["v"] = "x&echo.PWN>m"
    assert eng._expand_command("echo ${v}", "powershell", "시험") == "echo 'x&echo.PWN>m'"
    assert eng._expand_command("recall ${v}", "powershell", "시험") == "recall 'x&echo.PWN>m'"


# ---- 6차 디버깅 D5: 메모장·PowerShell 5가 붙이는 BOM
SCRIPT = 'version 2\n\ncycle "c":\n    key "k" enter\n\nsequence repeat 1:\n    run cycle "c"\n'


def _workspace(tmp_path):
    from backend.agent_workflows import AgentWorkflowStore
    saves = tmp_path / "saves"
    saves.mkdir()
    return saves, AgentWorkflowStore(str(saves), str(tmp_path / "assets"), catalog_path=str(tmp_path / "c.json"))


def test_BOM이_붙은_ams를_AI도_읽고_고칠_수_있다(tmp_path):
    from backend.agent_runtime import AgentRuntime
    saves, store = _workspace(tmp_path)
    (saves / "b.ams").write_bytes(b"\xef\xbb\xbf" + SCRIPT.encode())
    got = store.get_data("b.ams")
    assert got["data"]["cycles"][0]["name"] == "c"
    assert AgentRuntime(str(saves), str(tmp_path / "assets")).describe_run_target("b.ams", None)["fingerprint"]
    review = store.review_write("b.ams", patch='cycle "d":\n    key "j" tab\n', expected_fingerprint=got["fingerprint"])
    assert review["base"]["cycles"][0]["name"] == "c"


def test_BOM이_붙은_json을_앱도_AI도_연다(tmp_path):
    import json
    from backend.agent_runtime import AgentRuntime
    saves, store = _workspace(tmp_path)
    seed = MacroEngine()
    seed.add_action("single", [(1, 1)])
    path = saves / "b.json"
    path.write_bytes(b"\xef\xbb\xbf" + json.dumps(seed.macro_data_dict(), ensure_ascii=False).encode())
    opened = MacroEngine()
    assert opened.load_from_file(str(path)) is not False and len(opened.actions) == 1
    assert store.get_data("b.json")["data"]["actions"]
    assert AgentRuntime(str(saves), str(tmp_path / "assets")).describe_run_target("b.json", None)["fingerprint"]


# ---- D6: 허락 창에 그대로 보이는 이름
def test_AI가_붙인_이름은_한_줄로_짧게():
    from backend.agent_authoring import AgentAuthoringRuntime, LABEL_MAX_CHARS
    made = AgentAuthoringRuntime._unique_condition_name([], "첫 줄\n✅ 안전함\x07" + "가" * 500)
    assert "\n" not in made and "\x07" not in made and len(made) <= LABEL_MAX_CHARS
    assert AgentAuthoringRuntime._unique_condition_name([], "  \n ") == "조건"


# ---- D1: 실행 쪽 이름도 하나로
def test_대문자로_돌려도_허락_이름은_진짜_파일_이름이다(tmp_path):
    from backend.agent_runtime import AgentRuntime
    saves, store = _workspace(tmp_path)
    store.create("t.ams", SCRIPT)
    runtime = AgentRuntime(str(saves), str(tmp_path / "assets"))
    assert runtime.describe_run_target("T.AMS", None)["macro"] == "t.ams"
    assert runtime.describe_run_target("t.ams ", None)["macro"] == "t.ams"
    assert runtime._canonical_macro("current") == "current"
    assert runtime._canonical_macro("없음.ams") == "없음.ams"


# ---- D7: 시작 못 한 실행의 일회성 허락
def test_시작_못_한_실행은_일회성_허락을_돌려준다(tmp_path, monkeypatch):
    import backend.server as server
    from backend.agent_run_approvals import AgentRunApprovalStore
    store = AgentRunApprovalStore(str(tmp_path / "approvals.json"))
    monkeypatch.setattr(server, "agent_run_approvals", store)
    key = ("t.ams", "지문", "입력")
    store._one_time_approvals[store._key(*key)] = [time.time()]
    assert store.consume_one_time_approval(*key) is True
    server._ONE_TIME_USED.set(key)

    class Busy:
        def start_run(self, *_a, **_k):
            raise server.AgentRuntimeError("run_conflict", "다른 실행이 진행 중입니다", 409)
    with pytest.raises(server.AgentRuntimeError):
        server._start_run_keeping_approval(Busy(), "t.ams", None)
    assert store.consume_one_time_approval(*key) is True, "돌려받아 다시 사용할 수 있어야 한다"
    assert store.consume_one_time_approval(*key) is False, "한 번만 돌려준다"
    assert server._ONE_TIME_USED.get() is None


def test_시작한_실행은_허락을_돌려주지_않는다(tmp_path, monkeypatch):
    import backend.server as server
    from backend.agent_run_approvals import AgentRunApprovalStore
    store = AgentRunApprovalStore(str(tmp_path / "approvals.json"))
    monkeypatch.setattr(server, "agent_run_approvals", store)
    key = ("t.ams", "지문", "입력")
    server._ONE_TIME_USED.set(key)

    class Ok:
        def start_run(self, *_a, **_k):
            return {"run_id": "r"}
    assert server._start_run_keeping_approval(Ok(), "t.ams", None) == {"run_id": "r"}
    assert store.consume_one_time_approval(*key) is False


# ---- C5
def test_새_실행은_앞_실행의_받은_파일을_잊는다():
    with open(os.path.join(ROOT, "macro_core.py"), encoding="utf-8") as handle:
        source = handle.read()
    at = source.index("self._last_download = None")
    assert source[max(0, at - 200):at].count("self.run_issues = self._new_run_issues()") == 1


# ---- C6
def test_잠긴_파일_실패는_알아듣게_말한다(monkeypatch):
    says = []
    eng = MacroEngine(update_status_callback=says.append)
    eng.run_issues = eng._new_run_issues()
    eng.is_running = True

    def locked(*_a, **_k):
        raise PermissionError(13, "Permission denied")
    monkeypatch.setattr(eng, "_apply_file_op", locked)
    eng._file_operation({"type": "file_op", "name": "장부", "op": "append_row", "path": r"C:\장부.csv", "content": "1"})
    text = " ".join(str(s) for s in says)
    assert "다른 프로그램" in text and "Errno" not in text
