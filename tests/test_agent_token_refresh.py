# SPDX-FileCopyrightText: 2026 ORNel
# SPDX-License-Identifier: GPL-3.0-only
"""연결 키가 바뀌었을 때 AI 다리가 스스로 따라가는가.

MCP 다리는 AI 앱이 살아 있는 내내 **같은 프로세스**로 떠 있다. 그런데
_ensure_token은 `if self.token: return`이라 처음 읽은 토큰을 끝까지 들고 있었다.
그래서 사용자가 설정에서 [연결 키 재발급]을 누르거나 연결을 끊었다 다시 걸면,
그 다리는 영영 401만 받았다.

실측(고치기 전, 실제 서버를 띄우고):
    재발급 전   → 성공
    재발급 직후 → 401
    한 번 더    → 401   (저절로 회복되지 않음)
    또          → 401
    새 다리     → 성공  (즉 AI 앱을 껐다 켜야만 고쳐짐)

사용자 입장에서는 뭔가 이상해서 키를 새로 발급했는데 그 순간부터 AI가 Ornel을
아예 못 쓰게 되고, 한 번 더 눌러도 마찬가지다.
"""
import io
import urllib.error
import urllib.request

import agent_cli


class _FakeResponse:
    def __init__(self, body):
        self._body = body.encode("utf-8")

    def read(self):
        return self._body

    def __enter__(self):
        return self

    def __exit__(self, *_exc):
        return False


def _unauthorized(url):
    body = '{"message": "유효한 토큰이 필요합니다."}'.encode("utf-8")
    return urllib.error.HTTPError(url, 401, "Unauthorized", {}, io.BytesIO(body))


class _Server:
    """올바른 토큰 하나만 받아주는 가짜 Ornel."""

    def __init__(self, token):
        self.token = token
        self.seen = []

    def open(self, request, timeout=None):
        supplied = request.get_header("Authorization", "")
        self.seen.append(supplied)
        if supplied == f"Bearer {self.token}":
            return _FakeResponse('{"status": "ready"}')
        raise _unauthorized(request.full_url)


def _client_against(server, disk_token):
    """디스크에는 disk_token이 적혀 있다고 치고 클라이언트를 만든다."""
    holder = {"token": disk_token}
    original_urlopen = agent_cli.urlopen_local
    original_read_token = agent_cli._read_token
    agent_cli.urlopen_local = server.open
    agent_cli._read_token = lambda: (holder["token"] if holder["token"]
                                     else _raise_missing())
    client = agent_cli.AgentClient(base_url="http://127.0.0.1:9", auto_start=False)

    def restore():
        agent_cli.urlopen_local = original_urlopen
        agent_cli._read_token = original_read_token

    return client, holder, restore


def _raise_missing():
    raise agent_cli.AgentClientError("토큰 없음")


def test_연결키를_재발급하면_다리가_스스로_따라간다():
    server = _Server("처음토큰")
    client, disk, restore = _client_against(server, "처음토큰")
    try:
        assert client.health() == {"status": "ready"}

        server.token = "새토큰"          # 사용자가 [연결 키 재발급]을 눌렀다
        disk["token"] = "새토큰"

        assert client.health() == {"status": "ready"}, "재발급 뒤 401에서 못 벗어났습니다"
        assert client.token == "새토큰", "새 토큰으로 갈아끼우지 않았습니다"
        # 그다음부터는 처음부터 새 토큰으로 보내야 한다(매번 401을 맞고 재시도하면 안 된다)
        server.seen.clear()
        client.health()
        assert server.seen == ["Bearer 새토큰"], server.seen
    finally:
        restore()


def test_정말_연결이_끊겼으면_그대로_알린다():
    """디스크 토큰도 더는 통하지 않는 경우. 조용히 계속 시도하면 안 된다."""
    server = _Server("서버토큰")
    client, disk, restore = _client_against(server, "끊긴토큰")
    try:
        for _ in range(3):
            try:
                client.health()
            except agent_cli.AgentClientError as exc:
                assert "401" in str(exc), str(exc)
            else:
                assert False, "권한이 없는데 성공했다고 합니다"
    finally:
        restore()


def test_401_한_번에_재시도도_한_번뿐이다():
    """토큰을 새로 읽어도 여전히 401이면 거기서 멈춰야 한다 - 무한 반복 금지."""
    server = _Server("서버토큰")
    client, disk, restore = _client_against(server, "옛토큰")
    try:
        disk["token"] = "다른옛토큰"       # 읽을 때마다 바뀌지만 어느 것도 안 통한다
        server.seen.clear()
        try:
            client.health()
        except agent_cli.AgentClientError:
            pass
        else:
            assert False, "실패해야 합니다"
        assert len(server.seen) <= 2, f"요청을 {len(server.seen)}번 전송했습니다 (최대 2번)"
    finally:
        restore()


def test_401이_아닌_오류는_그대로_올린다():
    """토큰을 다시 읽어봐야 소용없는 오류까지 재시도하면 원인이 가려진다."""
    class _BadRequest(_Server):
        def open(self, request, timeout=None):
            self.seen.append("x")
            raise urllib.error.HTTPError(
                request.full_url, 400, "Bad Request", {}, io.BytesIO('{"message": "잘못된 요청"}'.encode("utf-8")))

    # 디스크 토큰을 **일부러 다르게** 둔다. 401이 아닌 오류에도 토큰을 새로 읽어
    # 재시도하면 여기서 요청이 두 번 나가므로 잡힌다.
    server = _BadRequest("토큰")
    client, disk, restore = _client_against(server, "토큰")
    client.token = "메모리에만_있는_옛토큰"
    try:
        try:
            client.health()
        except agent_cli.AgentClientError as exc:
            assert "400" in str(exc), str(exc)
        else:
            assert False, "실패해야 합니다"
        assert len(server.seen) == 1, f"400인데 {len(server.seen)}번 전송했습니다"
    finally:
        restore()
