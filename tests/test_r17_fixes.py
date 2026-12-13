# SPDX-FileCopyrightText: 2026 ORNel
# SPDX-License-Identifier: GPL-3.0-only
"""처음 쓰는 사람 시험 17차(2026-11-23) 서버 쪽.

a: 연결 전 AI 앱 줄의 권한 체크가 전부 꺼져 보였는데 연결하면 6개가 켜졌다 - 화면이 실제와 달랐다.
   → 기록이 없으면 연결할 때 받을 기본 권한을 보여 준다(같은 DEFAULT_PERMISSIONS).
b: 텔레그램 'chat id'를 알아낼 길이 없어 막혔다 → 🔎 chat id 찾기(앱 창에서만, 받기만, 밖으로 보낸 기록에 남김).
실제 텔레그램·AI 앱 설정은 건드리지 않는다(_paths·_telegram_call을 바꿔 끼운다).
"""
import os
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)


class _FakeRequest:
    def __init__(self, origin=None):
        self.headers = {"origin": origin} if origin is not None else {}


def _manager(tmpdir):
    from backend.agent_connections import AgentConnectionManager
    m = AgentConnectionManager(tmpdir, tmpdir)
    m._paths = lambda: {
        "codex": {"label": "Codex", "config": os.path.join(tmpdir, "codex.toml")},
        "claude": {"label": "Claude Desktop", "config": os.path.join(tmpdir, "claude.json")},
        "generic": {"label": "기타 MCP 에이전트", "config": os.path.join(tmpdir, "mcp.json")},
    }
    return m


def _row(m, client_id):
    return next(c for c in m.list()["clients"] if c["client_id"] == client_id)


def test_연결_전에도_연결하면_받을_권한을_보여_준다():
    from backend.agent_connections import DEFAULT_PERMISSIONS
    tmp = tempfile.mkdtemp(prefix="ornel_r17_perm_")
    m = _manager(tmp)
    before = _row(m, "claude")
    assert before["configured"] is False
    assert before["permissions"] == list(DEFAULT_PERMISSIONS) and before["permissions_are_default"] is True
    assert "capture" not in before["permissions"]          # 화면 보기는 꺼진 채 시작
    m.connect("claude")
    after = _row(m, "claude")
    assert after["permissions"] == list(DEFAULT_PERMISSIONS), "연결 전 화면과 연결 뒤 권한이 다르다"
    assert after["permissions_are_default"] is False


def test_연결_전에_바꿔_둔_권한은_그대로_보이고_연결해도_남는다():
    tmp = tempfile.mkdtemp(prefix="ornel_r17_perm2_")
    m = _manager(tmp)
    m.update_permissions("codex", ["read"])
    assert _row(m, "codex")["permissions"] == ["read"]
    m.update_permissions("codex", [])
    assert _row(m, "codex")["permissions"] == [], "모두 끈 것을 기본값으로 덮어 보였다"
    m.connect("codex")
    assert _row(m, "codex")["permissions"] == []


def test_chat_id_찾기는_앱_창에서만_받기만_하고_기록을_남긴다(monkeypatch):
    tmp = tempfile.mkdtemp(prefix="ornel_r17_chat_")
    os.environ["ORNEL_DATA_DIR"] = tmp
    import backend.server as srv
    import backend.remote_answer as ra
    import backend.outbound_log as ol

    asked = []

    def fake_call(token, method, params=None, files=None, timeout=15.0):
        asked.append((token, method, dict(params or {})))
        return [
            {"update_id": 1, "message": {"chat": {"id": -100, "type": "group", "title": "팀방"}, "text": "비밀 글"}},
            {"update_id": 2, "message": {"chat": {"id": 42, "type": "private", "first_name": "민수"}, "text": "안녕"}},
        ]
    monkeypatch.setattr(ra, "_telegram_call", fake_call)
    recorded = []
    monkeypatch.setattr(ol, "record", lambda *a, **k: recorded.append((a, k)))

    blocked = srv.find_telegram_chat_id(srv.TelegramChatIdRequest(bot_token="123:abc"), _FakeRequest("https://evil.example"))
    assert asked == [], "앱 창이 아닌 곳에서 부른 요청이 텔레그램까지 갔다"
    assert not (isinstance(blocked, dict) and blocked.get("status") == "ok")

    res = srv.find_telegram_chat_id(srv.TelegramChatIdRequest(bot_token="123:abc"), _FakeRequest("http://127.0.0.1:8000"))
    assert res["status"] == "ok"
    assert res["chats"][0] == {"id": "42", "name": "민수", "private": True}   # 1:1 대화가 먼저
    assert {"id": "-100", "name": "팀방", "private": False} in res["chats"]
    assert "비밀 글" not in str(res) and "안녕" not in str(res), "대화 글을 돌려주었다"
    assert asked[-1][1] == "getUpdates" and "offset" not in asked[-1][2], "읽음 처리해 답하기 버튼을 빼앗을 수 있다"
    assert recorded and recorded[-1][0][0] == "Telegram"


def test_chat_id_찾기_메시지가_없거나_토큰이_없을_때(monkeypatch):
    tmp = tempfile.mkdtemp(prefix="ornel_r17_chat2_")
    os.environ["ORNEL_DATA_DIR"] = tmp
    import backend.server as srv
    import backend.remote_answer as ra
    import backend.outbound_log as ol
    monkeypatch.setattr(ol, "record", lambda *a, **k: None)
    monkeypatch.setattr(srv, "_load_notify_config", lambda: {"telegram": {"bot_token": ""}})
    res = srv.find_telegram_chat_id(srv.TelegramChatIdRequest(), _FakeRequest("http://127.0.0.1:8000"))
    assert res["status"] == "error" and "봇 토큰" in res["message"]
    monkeypatch.setattr(ra, "_telegram_call", lambda *a, **k: [])
    res = srv.find_telegram_chat_id(srv.TelegramChatIdRequest(bot_token="1:x"), _FakeRequest("http://127.0.0.1:8000"))
    assert res["status"] == "ok" and res["chats"] == [] and "아무 말이나" in res["message"]

    def boom(*a, **k):
        raise ra.RemoteError("Unauthorized")
    monkeypatch.setattr(ra, "_telegram_call", boom)
    res = srv.find_telegram_chat_id(srv.TelegramChatIdRequest(bot_token="1:x"), _FakeRequest("http://127.0.0.1:8000"))
    assert res["status"] == "error" and "봇 토큰이 맞는지" in res["message"]
