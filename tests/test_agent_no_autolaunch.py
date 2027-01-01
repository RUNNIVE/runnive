# SPDX-FileCopyrightText: 2026 ORNel
# SPDX-License-Identifier: GPL-3.0-only
"""AI 클라이언트가 **붙기만 해도** Ornel이 켜지던 문제.

MCP 다리는 클라이언트(Claude 등)가 연결되면 곧바로 하트비트를 보낸다 - "AI가 붙었다"를
Ornel에 알리는 신호다. 그런데 그 요청이 평소 요청과 같은 길을 타서, Ornel이 꺼져 있으면
**본체를 켜버렸다.** 그래서 Claude를 켜는 것만으로 Ornel 창이 떴다.

사용자가 부른 적 없는 창이 뜨는 것은 그 자체로 사고다(main_app의 LAUNCHED_BY_AGENT
주석이 같은 이야기를 한다). 실제로 그렇게 떠 있던 프로세스가 쌓인 것을 확인했다.

자동 실행 자리는 **두 군데**였다. 토큰이 없을 때(_ensure_token)와, 토큰은 있는데 연결이
안 될 때(request). 저장된 연결 기록에서 토큰이 읽히므로 실제로 걸리는 쪽은 두 번째다.
"""
import os
import tempfile

os.environ.setdefault("ORNEL_DATA_DIR", os.path.join(tempfile.gettempdir(), "ornel_tests"))

import agent_cli
from agent_cli import AgentClient, AgentClientError


class _Client(AgentClient):
    """실제로 앱을 켜지 않고, 켜려 했는지만 기록한다."""

    def __init__(self, **kw):
        super().__init__(**kw)
        self.launch_calls = 0
        self.token = "test-token"      # HTTP 헤더는 latin-1이라 한글을 못 담는다

    def _launch_and_wait(self):
        self.launch_calls += 1
        return False          # 켜기에 실패한 셈 (실제로 켜지 않는다)


def _offline_client():
    """Ornel이 꺼져 있는 상황: 어떤 요청도 연결이 안 된다."""
    client = _Client(base_url="http://127.0.0.1:9")   # 아무도 안 듣는 포트
    return client


def test_하트비트는_Ornel을_켜지_않는다():
    client = _offline_client()
    try:
        client.heartbeat("claude", "2024-11-05", 30)
    except AgentClientError:
        pass
    assert client.launch_calls == 0, \
        "붙었다는 신호만 전송했는데 앱을 켜려 했다 - Claude를 켜면 Ornel 창이 표시된다"


def test_진짜_도구_호출은_필요하면_켠다():
    """사용자가 시킨 일까지 막으면 AI 연결 기능 자체가 죽는다."""
    client = _offline_client()
    try:
        client.request("GET", "/api/agent/macros")
    except AgentClientError:
        pass
    assert client.launch_calls == 1, "도구를 불렀는데 앱을 켜려 하지 않았다"


def test_토큰이_없을_때도_하트비트는_안_켠다():
    client = _offline_client()
    client.token = None
    saved = agent_cli._read_token
    agent_cli._read_token = lambda: (_ for _ in ()).throw(AgentClientError("토큰 없음"))
    try:
        try:
            client.heartbeat("claude", "2024-11-05", 30)
        except AgentClientError:
            pass
    finally:
        agent_cli._read_token = saved
    assert client.launch_calls == 0, "토큰이 없는 경로에서도 켜면 안 된다"


def test_두_자동_실행_자리에_모두_문이_있다():
    """한쪽만 막으면 다른 쪽으로 새어나간다 - 실제로 그랬다."""
    import inspect
    import textwrap
    src = textwrap.dedent(inspect.getsource(AgentClient.request))
    assert "allow_launch" in src, "요청 경로에 자동 실행을 차단할 길이 없습니다."
    ensure = textwrap.dedent(inspect.getsource(AgentClient._ensure_token))
    assert "allow_launch" in ensure, "토큰 확보 경로에 자동 실행을 차단할 길이 없습니다."
    beat = textwrap.dedent(inspect.getsource(AgentClient.heartbeat))
    assert "allow_launch=False" in beat, "하트비트가 자동 실행을 차단하지 않습니다."


def test_Ornel이_꺼져_있는_동안_로그를_도배하지_않는다():
    """30초마다 실패 메시지를 뱉으면 MCP 로그가 그걸로 가득 찬다."""
    import inspect
    import textwrap
    src = textwrap.dedent(inspect.getsource(agent_cli.MCPServer._start_heartbeat))
    assert "except AgentClientError" in src, \
        "Ornel이 꺼져 있는 정상 상황을 오류로 계속 캡처합니다."
