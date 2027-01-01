# SPDX-FileCopyrightText: 2026 ORNel
# SPDX-License-Identifier: GPL-3.0-only
"""⏰ AI 이어가기 예약은 **매크로와 따로** 산다 - 그리고 창을 닫을 때 그에 맞는 말을 한다.

사용자 요청: AI 이어가기에서 바꾼 것은 매크로 저장에 넣지 말고, 어떤 매크로를 작업하든 앱에 계속
떠 있게. 예약을 만든 뒤 창을 닫을 때 "매크로를 저장하지 않으면 날아갑니다"가 아니라,
"일정은 그대로 남지만 Ornel이 켜져 있지 않으면 작동하지 않는다"고 알려 달라.

예약은 원래 prompt_schedules.json에 따로 저장된다. 여기서는 그 약속이 깨지지 않는지(예약을 만들어도
매크로가 '저장 안 한 변경'이 되지 않고, 매크로를 바꿔 열어도 예약이 남는지)와 닫기 안내의 문구를 본다.
진짜 창·키보드는 쓰지 않는다.
"""
import asyncio
import io
import json
import os
import sys
import tempfile
from datetime import datetime

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

NOW = datetime(2026, 9, 13, 12, 0, 0)


def _server():
    import backend.server as server
    from backend.prompt_scheduler import PromptScheduleStore
    from macro_core import MacroEngine

    server.engine = MacroEngine()
    server.engine.update_status = lambda _message: None
    server.undo_history.clear()
    server._undo_loose_pending = None
    folder = tempfile.mkdtemp(prefix="ornel_relay_notice_")
    server.prompt_schedules = PromptScheduleStore(os.path.join(folder, "prompt_schedules.json"))
    return server


def _add(server, **overrides):
    payload = {"name": "코덱스 이어가기", "kind": "prompt", "enabled": True, "time": "15:03",
               "repeat": "daily", "date": "", "window_title": "Codex", "process_name": "",
               "text": "이어서 진행해"}
    payload.update(overrides)
    return server.prompt_schedules.create(payload)


def _post(server, path, body):
    """화면이 보내는 것과 같은 길(미들웨어·출처 검사 포함)로 부른다."""
    data = json.dumps(body).encode("utf-8")
    headers = [(b"content-type", b"application/json"),
               (b"origin", server.LOCAL_ORIGINS[0].encode()), (b"x-ornel-tab", b"relay")]
    scope = {"type": "http", "asgi": {"version": "3.0"}, "http_version": "1.1", "method": "POST",
             "path": path, "raw_path": path.encode(), "query_string": b"", "headers": headers,
             "client": ("127.0.0.1", 50000), "server": ("127.0.0.1", 8000), "scheme": "http", "root_path": ""}
    incoming = [{"type": "http.request", "body": data, "more_body": False}]
    out = []

    async def receive():
        return incoming.pop(0) if incoming else {"type": "http.disconnect"}

    async def send(message):
        out.append(message)

    asyncio.run(server.app(scope, receive, send))
    return json.loads(b"".join(m.get("body", b"") for m in out if m["type"] == "http.response.body"))


# ── 닫기 안내 ────────────────────────────────────────────────────────────
def test_아무것도_없으면_묻지_않고_닫는다():
    s = _server()
    assert s.closing_notice(NOW) is None


def test_예약만_있으면_매크로_저장이_아니라_예약_이야기를_한다():
    s = _server()
    _add(s)
    title, message = s.closing_notice(NOW)
    assert title == "AI 이어가기 일정이 있습니다", title
    assert "일정은 그대로 남아" in message and "RUNNIVE가 켜져 있지 않으면" in message, message
    assert "작동하지 않습니다" in message
    assert "매크로" not in message and "사라집니다" not in message, \
        "예약만 있는데 매크로를 저장하지 않으면 사라진다고 겁을 준다"


def test_이미_끝났거나_꺼둔_예약은_닫을_때_알리지_않는다():
    """더 나갈 일이 없는 예약으로 매번 확인창을 띄우면 사람은 창을 읽지 않고 누르게 된다."""
    s = _server()
    _add(s, repeat="once", date="2026-09-12")           # 어제 한 번 - 끝남
    _add(s, enabled=False)                              # 꺼 둠
    assert s.closing_notice(NOW) is None
    _add(s, repeat="once", date="2026-09-13", time="18:00")   # 오늘 저녁 한 번 - 남음
    assert s.closing_notice(NOW) is not None
    assert "1개" in s.closing_notice(NOW)[1]


def test_매크로만_바뀌었으면_예전처럼_저장을_묻는다():
    s = _server()
    s.engine.cycles[0]["name"] = "변경한 이름"
    title, message = s.closing_notice(NOW)
    assert title == "저장하지 않은 변경이 있습니다"
    assert "사라집니다" in message and "AI 이어가기" not in message


def test_둘_다면_확인창_하나에_같이_적는다():
    s = _server()
    s.engine.cycles[0]["name"] = "변경한 이름"
    _add(s)
    title, message = s.closing_notice(NOW)
    assert "저장하지 않은 매크로 변경" in message and "AI 이어가기 일정이 1개" in message


def test_창_닫기는_이_판단을_그대로_쓴다():
    """같은 판단이 두 군데 있으면 언젠가 어긋난다. 창 닫기 쪽에 문구를 따로 박아 두지 않는다."""
    source = io.open(os.path.join(ROOT, "main_app.py"), encoding="utf-8").read()
    closing = source[source.index("def on_closing():"):source.index("window.events.closing += on_closing")]
    assert "server.closing_notice()" in closing
    assert "create_confirmation_dialog(*notice)" in closing
    assert "is_dirty()" not in closing, "창 닫기가 매크로 변경만 따로 확인하고 있다"


# ── 예약은 매크로와 따로 ─────────────────────────────────────────────────
def test_예약을_만들고_고치고_지워도_매크로는_저장_안_한_변경이_되지_않는다():
    s = _server()
    assert not s.engine.is_dirty()
    res = _post(s, "/api/prompt-schedules", {"name": "새벽", "time": "03:03", "repeat": "daily",
                                             "window_title": "Codex", "text": "계속"})
    assert not s.engine.is_dirty(), res
    schedule_id = s.prompt_schedules.list()[0]["id"]
    _post(s, f"/api/prompt-schedules/{schedule_id}", {"name": "새벽2", "time": "04:03", "repeat": "daily",
                                                      "window_title": "Codex", "text": "계속"})
    assert not s.engine.is_dirty()
    assert "새벽" not in json.dumps(s.engine.macro_data_dict(), ensure_ascii=False), \
        "예약이 매크로 저장 내용에 들어갔다"
    _post(s, f"/api/prompt-schedules/{schedule_id}/delete", {})
    assert not s.engine.is_dirty()
    assert not any(s.undo_history.summary()[scope]["can_undo"] for scope in ("action", "cycle", "condition", "global"))


def test_다른_매크로를_열거나_새로_시작해도_예약은_남는다():
    s = _server()
    _add(s, name="남아야 할 예약")
    folder = tempfile.mkdtemp(prefix="ornel_relay_macro_")
    path = os.path.join(folder, "다른매크로.json")
    other = type(s.engine)()
    other.cycles[0]["name"] = "다른 매크로"
    other.save_to_file(path)

    s.engine.load_from_file(path)
    s.clear_all()
    assert [x["name"] for x in s.prompt_schedules.list()] == ["남아야 할 예약"]


def test_도는_중인_예약을_지우면_그_AI_일도_멈춘다():
    """줄이 사라지면 [멈추기]도 사라진다 - 지운 예약의 터미널 AI 일이 뒤에서 끝까지 돌면 안 된다(r30)."""
    s = _server()
    res = _post(s, "/api/prompt-schedules", {"name": "새벽", "time": "03:03", "repeat": "daily",
                                             "window_title": "Codex", "text": "계속"})
    schedule_id = s.prompt_schedules.list()[0]["id"]
    cancelled = []
    original = s.prompt_scheduler
    s.prompt_scheduler = type("P", (), {"cancel": lambda self, sid: cancelled.append(sid) or True})()
    try:
        res = _post(s, f"/api/prompt-schedules/{schedule_id}/delete", {})
    finally:
        s.prompt_scheduler = original
    assert cancelled == [schedule_id] and s.prompt_schedules.list() == []
