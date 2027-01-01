# SPDX-FileCopyrightText: 2026 ORNel
# SPDX-License-Identifier: GPL-3.0-only
"""AI가 이상하게 굴 때 사용자가 누를 수 있는 단 하나의 비상 정지 버튼.

연결마다 하나씩 "연결 해제"를 누르게 하면, 정말 급할 때 쓸모가 없다. 이 엔드포인트는
연결된 모든 AI의 토큰을 한 번에 폐기하고, 그 순간 도는 AI 실행이 있으면 함께 정지한다.

승인(녹화·실행)과 같은 이유로 이 버튼도 **앱 창에서만** 눌러야 한다 - 연결된 AI 자신이
자기를 다시 연결하려고 이 버튼을 흉내 낼 수 있으면 차단이 아니게 된다.

`_not_desktop_window`는 `request.headers.get("origin")`만 본다. 그래서 실제 HTTP·uvicorn을
띄우지 않고 `.headers`만 가진 최소 가짜 객체로 이 검사를 직접 시험한다 - 진짜 서버를
띄우면 startup_event가 60초 주기 자동저장 스레드를 하나 더 남기는데, 그 스레드는 끌
방법이 없어(uvicorn의 should_exit로도 못 멈춘다) 프로세스가 끝날 때까지 돌면서 다른
시험이 잠깐 바꿔치기해 둔 engine을 건드릴 수 있다 - 실제로 그렇게 걸려서 이 방식으로
바꿨다.

실제 마우스·키보드 입력은 내지 않는다. 실제 저장 폴더도 쓰지 않는다.
"""
import os
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

import pytest  # noqa: E402


@pytest.fixture(autouse=True)
def _restore_server_globals():
    """_setup이 바꿔 끼운 서버 전역을 되돌린다 - 예전엔 가짜 실행기가 남아 뒤 시험(test_auxiliary_input_boundaries)이
    has_active_run 없음으로 실패했다(이 두 파일만 이어 돌리면 재현)."""
    # 여기서 서버를 먼저 import하지 않는다 - _setup이 시험 폴더(ORNEL_DATA_DIR)를 정한 뒤에 import해야 한다.
    before = sys.modules.get("backend.server")
    saved = getattr(before, "agent_runtime", None)
    saved_paths = {name: getattr(before, name) for name in ("AGENT_TOKEN_PATH", "APP_SETTINGS_PATH", "_AGENT_TOKEN")
                   if before is not None and hasattr(before, name)}
    yield
    srv = sys.modules.get("backend.server")
    if srv is not None:
        srv.agent_runtime = saved
        for name, value in saved_paths.items():
            setattr(srv, name, value)


class _FakeRequest:
    """server.py의 _not_desktop_window가 쓰는 것은 headers.get("origin")뿐이다."""
    def __init__(self, origin=None):
        self.headers = {"origin": origin} if origin is not None else {}


def _setup(tmpdir):
    os.environ["ORNEL_DATA_DIR"] = tmpdir
    import backend.server as srv
    from backend.agent_connections import AgentConnectionManager

    # 🛑 전부 끊기는 명령줄 열쇠를 잠그고 새로 만든다(앱 설정·agent_token 파일을 쓴다). 서버가 앞 시험에서 실제 저장
    # 폴더로 이미 import됐어도 진짜 파일을 건드리지 않게 이 시험 폴더로 돌린다(되돌리기는 _restore_server_globals).
    srv.AGENT_TOKEN_PATH = os.path.join(tmpdir, "agent_token")
    srv.APP_SETTINGS_PATH = os.path.join(tmpdir, "app_settings.json")
    srv.agent_connections = AgentConnectionManager(tmpdir, tmpdir)
    srv.agent_connections._paths = lambda: {
        "codex": {"label": "Codex", "config": os.path.join(tmpdir, "codex.toml")},
        "claude": {"label": "Claude Desktop", "config": os.path.join(tmpdir, "claude.json")},
        "generic": {"label": "기타 MCP 에이전트", "config": os.path.join(tmpdir, "mcp.json")},
    }
    srv.agent_connections.connect("codex")
    srv.agent_connections.connect("claude")

    calls = {"stop_active": 0}

    class FakeRuntime:
        def stop_active(self):
            calls["stop_active"] += 1
            return {"status": "stopped"}

    srv.agent_runtime = FakeRuntime()
    return srv, calls


def test_토큰_없이_바깥에서_부르면_403으로_막힌다():
    """연결된 AI의 프로세스도 127.0.0.1로 이 주소를 부를 수 있다. Origin이 앱 창의 것이
    아니면 핸들러까지 가면 안 된다 - 도달하면 그 자체로 자가 차단 우회가 된다."""
    srv, calls = _setup(tempfile.mkdtemp(prefix="ornel_test_emerg1_"))
    codex_token = srv.agent_connections.token_for("codex")

    result = srv.disconnect_all_agent_connections(_FakeRequest(origin=None))

    assert result.status_code == 403, result.body
    assert calls["stop_active"] == 0, "차단됐어야 하는데 실행 정지까지 불렸다"
    assert srv.agent_connections.accepts_token(codex_token), "차단됐어야 하는데 토큰이 폐기됐다"


def test_남의_출처에서_부르면_403으로_막힌다():
    srv, calls = _setup(tempfile.mkdtemp(prefix="ornel_test_emerg1b_"))
    result = srv.disconnect_all_agent_connections(_FakeRequest(origin="https://evil.example"))
    assert result.status_code == 403


def test_앱_화면에서_누르면_연결과_실행이_함께_정지된다():
    srv, calls = _setup(tempfile.mkdtemp(prefix="ornel_test_emerg2_"))
    codex_token = srv.agent_connections.token_for("codex")
    claude_token = srv.agent_connections.token_for("claude")

    result = srv.disconnect_all_agent_connections(
        _FakeRequest(origin="http://127.0.0.1:8000"))

    assert result["count"] == 2, result
    assert set(result["disconnected"]) == {"codex", "claude"}
    assert result["stopped_run"] is True, result
    assert calls["stop_active"] == 1
    assert not srv.agent_connections.accepts_token(codex_token)
    assert not srv.agent_connections.accepts_token(claude_token)


def test_실행_중인_것이_없으면_stopped_run은_거짓이다():
    srv, calls = _setup(tempfile.mkdtemp(prefix="ornel_test_emerg3_"))
    srv.agent_runtime = None  # 준비 전이거나 실행할 게 없는 상태

    result = srv.disconnect_all_agent_connections(_FakeRequest(origin="http://127.0.0.1:8000"))

    assert result["stopped_run"] is False, result
    assert calls["stop_active"] == 0


def test_연결이_하나도_없어도_실패하지_않는다():
    srv, calls = _setup(tempfile.mkdtemp(prefix="ornel_test_emerg4_"))
    srv.agent_connections.disconnect("codex")
    srv.agent_connections.disconnect("claude")

    result = srv.disconnect_all_agent_connections(_FakeRequest(origin="http://127.0.0.1:8000"))

    assert result == {"disconnected": [], "count": 0, "failed": [], "local_key_locked": True,
                      "stopped_run": True, "dropped_recording": False, "stopped_browser": False}, result
