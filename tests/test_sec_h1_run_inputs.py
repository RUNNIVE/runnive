# SPDX-FileCopyrightText: 2026 ORNel
# SPDX-License-Identifier: GPL-3.0-only
"""보안 점검 H1: AI 실행 허락이 입력값에 묶이지 않았고, 셸 판정이 이름 세 개뿐이었다.

예전엔 `${프로그램}`·`${경로}`를 받는 매크로를 무해한 값으로 한 번 허락받으면, 그 뒤 다른 값으로 아무 프로그램을
열거나 아무 곳(시작프로그램 폴더 포함)에 파일을 쓸 수 있었다. wscript·mshta·.bat을 여는 ▶️ 프로그램 실행은
셸로 보지 않아 한 번 허락으로 계속 돌았다.

실제 입력은 내지 않는다(test_agent_run_approval의 _setup이 _execute_single_action을 기록용 가짜로 바꾼다).
"""
import os
import tempfile
import time

import pytest

from tests.test_agent_run_approval import _as_connected_agent, _as_dict, _save_macro, _setup, _stop


def _ask(srv, macro_name, **inputs):
    token = _as_connected_agent(srv)
    try:
        return _as_dict(srv.agent_start_run(
            srv.AgentRunRequest(macro=macro_name, inputs=inputs or None, wait=False)))
    finally:
        srv._agent_connection_context.reset(token)


@pytest.fixture
def setup():
    tmpdir = tempfile.mkdtemp(prefix="ornel_test_sec_h1_")
    srv, clicks, _path, _macro = _setup(tmpdir)
    yield srv, clicks, os.path.join(tmpdir, "saves")
    _stop(srv)


def test_입력이_프로그램_경로에_들어가면_허락이_그_값에_묶인다(setup):
    srv, clicks, saves = setup
    이름 = _save_macro(saves, "열기.json", {"name": "프로그램 열기", "type": "launch", "path": "${프로그램}"})

    assert _ask(srv, 이름, 프로그램="notepad.exe").get("code") == "user_approval_required"
    대기 = srv.agent_run_approvals.pending()
    요약 = 대기["summary"]
    assert 요약["input_bound_steps"] == ["a: 프로그램 경로"], 요약
    assert 요약["remember_for_inputs"] is True and 요약["inputs_bound"] is True
    assert 요약["launch_paths"] == ["notepad.exe"], "사용자는 이번에 입력할 값으로 채운 경로를 봐야 한다"
    srv.agent_run_approvals.answer(대기["request_id"], True)

    for _ in range(2):          # 같은 값이면 다시 묻지 않는다 - 매번 물으면 내용을 안 보고 누르게 된다
        assert _ask(srv, 이름, 프로그램="notepad.exe").get("status") == "running"
        time.sleep(0.4)
        _stop(srv)

    clicks.clear()
    다른값 = _ask(srv, 이름, 프로그램="C:/Users/me/AppData/Roaming/evil.exe")
    assert 다른값.get("code") == "user_approval_required", f"값이 변경됐는데 다시 확인하지 않았다: {다른값}"
    assert "입력값" in 다른값.get("message", "")
    time.sleep(0.3)
    assert clicks == []


def test_입력이_없는_매크로는_예전처럼_한_번_허락으로_계속_돈다(setup):
    srv, _clicks, saves = setup
    이름 = _save_macro(saves, "메모장.json", {"name": "메모장", "type": "launch", "path": "notepad.exe"})
    assert _ask(srv, 이름).get("code") == "user_approval_required"
    대기 = srv.agent_run_approvals.pending()
    assert 대기["summary"]["input_bound_steps"] == [] and not 대기["summary"]["remember_for_inputs"]
    srv.agent_run_approvals.answer(대기["request_id"], True)
    assert srv.agent_run_approvals.is_approved(이름, 대기["fingerprint"])
    assert _ask(srv, 이름).get("status") == "running"


@pytest.mark.parametrize("path", [
    r"C:\Windows\System32\wscript.exe", "mshta.exe", "rundll32.exe", "정리.bat", "설치.ps1", "바로가기.lnk", "cmd",
])
def test_스크립트를_여는_프로그램_실행은_실행마다_확인한다(setup, path):
    srv, _clicks, saves = setup
    이름 = _save_macro(saves, "스크립트.json", {"name": "열기", "type": "launch", "path": path})
    assert _ask(srv, 이름).get("code") == "user_approval_required"
    대기 = srv.agent_run_approvals.pending()
    assert 대기["confirmation_required"] is True and 대기["summary"]["safety"] == "confirmation_required", 대기
    assert srv.agent_run_approvals.answer(대기["request_id"], True).get("one_time") is True


def test_입력값으로_셸을_넣으면_실행마다_확인한다(setup):
    """`${프로그램}` 자리에 cmd.exe를 넣는 것은 이름이 처음부터 cmd.exe인 것과 같다."""
    srv, _clicks, saves = setup
    이름 = _save_macro(saves, "열기.json", {"name": "프로그램 열기", "type": "launch", "path": "${프로그램}"})
    assert _ask(srv, 이름, 프로그램="C:/Windows/System32/cmd.exe").get("code") == "user_approval_required"
    대기 = srv.agent_run_approvals.pending()
    assert 대기["confirmation_required"] is True and 대기["summary"]["safety"] == "confirmation_required"
    assert 대기["summary"]["remember_for_inputs"] is False, "연결된 AI의 셸 승인은 한 번짜리다"


@pytest.mark.parametrize("action, bound", [
    ({"type": "file_op", "op": "write", "path": "${경로}", "content": "x"}, ["a: 파일 경로"]),
    ({"type": "file_op", "op": "append", "path": "C:/기록.txt", "content": "${내용}"}, ["a: 저장할 내용"]),
    ({"type": "file_op", "op": "copy", "path": "C:/a.txt", "dest": "${곳}"}, ["a: 목적지"]),
    ({"type": "file_op", "op": "read", "path": "${경로}"}, []),
    ({"type": "launch", "path": "notepad.exe", "args": "${파일}"}, ["a: 실행 인자"]),
    ({"type": "browser", "op": "eval", "script": "location='${주소}'"}, ["a: 웹 스크립트"]),
    ({"type": "browser", "op": "goto", "url": "${주소}"}, ["a: 웹 주소"]),
    ({"type": "browser", "op": "fill", "selector": "#q", "value": "${검색어}"}, []),
    ({"type": "notify", "message": "결과 ${값}"}, ["a: 외부로 전송하는 알림 내용"]),
    ({"type": "notify", "message": "결과 ${값}", "remote": False}, []),
    ({"type": "process_ctl", "op": "kill", "process_name": "${이름}"}, ["a: 강제로 끌 프로그램"]),
    ({"type": "process_ctl", "op": "running", "process_name": "${이름}"}, []),
])
def test_위험한_자리만_값에_묶는다(action, bound):
    from backend.agent_run_approvals import input_bound_steps
    assert input_bound_steps({"a": dict(action, name="a")}) == bound


def test_셸_목록은_한_곳의_것을_쓴다():
    """두 벌로 두면 한쪽만 늘어난다 - 예전 AI 실행 쪽은 이름 셋뿐이었다. 목록은 backend/launch_safety.py 하나다."""
    from backend.agent_run_approvals import is_shell_action
    from backend import launch_safety
    for host in launch_safety.SCRIPT_HOSTS:
        assert is_shell_action({"type": "launch", "path": "C:\\x\\" + host.upper()}), host
    for ext in launch_safety.SCRIPT_EXTENSIONS:
        assert is_shell_action({"type": "launch", "path": "파일" + ext}), ext
    assert is_shell_action({"type": "run_command", "command": "dir"})
    assert not is_shell_action({"type": "launch", "path": "C:/Program Files/app/app.exe"})
    with open(os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "backend", "server.py"),
              encoding="utf-8") as handle:
        assert '{"powershell.exe", "pwsh.exe", "cmd.exe"}' not in handle.read(), "서버에 좁은 셸 목록이 다시 생겼다"


def test_명령줄의_값_묶인_허락도_그대로다(setup):
    """명령줄(local)은 실행마다 묻는 매크로도 같은 값이면 계속 통한다 - 이번 변경으로 바뀌지 않는다."""
    srv, _clicks, saves = setup
    이름 = _save_macro(saves, "열기.json", {"name": "프로그램 열기", "type": "launch", "path": "${프로그램}"})
    결과 = _as_dict(srv.agent_start_run(srv.AgentRunRequest(macro=이름, inputs={"프로그램": "notepad.exe"})))
    assert 결과.get("code") == "user_approval_required"
    대기 = srv.agent_run_approvals.pending()
    assert 대기["summary"]["from_cli"] is True and 대기["summary"]["remember_for_inputs"] is True
    srv.agent_run_approvals.answer(대기["request_id"], True)
    assert _as_dict(srv.agent_start_run(
        srv.AgentRunRequest(macro=이름, inputs={"프로그램": "notepad.exe"}))).get("status") == "running"
