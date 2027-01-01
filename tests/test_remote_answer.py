# SPDX-FileCopyrightText: 2026 ORNel
# SPDX-License-Identifier: GPL-3.0-only
"""📱 밖에서 답하기 - 사람에게 묻는 판단 질문을 텔레그램 버튼으로 답한다.

지키는 것:
  - 켜야 보낸다(Telegram 사용 + 질문에 버튼으로 답하기). 끄면 보내지도 받지도 않는다.
  - 정해 둔 chat id에서 누른 버튼만 받는다. 질문마다 무작위 표 - 지난 질문의 버튼은 답이 되지 않는다.
  - 예/아니오·고르기만 버튼, 숫자·글자는 '앱에서 답하세요'. '다시 시도'를 뺀 질문은 그 버튼이 없다.
  - 앱에서 먼저 답하면 텔레그램 버튼을 거둔다. 켜기·채팅 바꾸기는 앱 화면에서만.
"""
import json

import pytest

from backend.judgment_desk import HumanJudgmentDesk
from backend.remote_answer import TelegramAnswerer, answer_options


class _Engine:
    def __init__(self):
        self.received = []

    def receive_agent_decision(self, checkpoint_id, detected=None, message="", *, value=None, status="decided",
                               executor=None):
        self.received.append({"checkpoint": checkpoint_id, "value": value, "status": status, "executor": executor,
                              "message": message})
        return True


class _FakeTelegram:
    def __init__(self):
        self.calls = []
        self.updates = []
        self.next_id = 100

    def __call__(self, token, method, params=None, files=None, timeout=15.0):
        self.calls.append((method, dict(params or {}), bool(files)))
        if method in ("sendMessage", "sendPhoto"):
            self.next_id += 1
            return {"message_id": self.next_id}
        if method == "getUpdates":
            out, self.updates = self.updates, []
            return out
        return True

    def sent(self, method=None):
        return [p for m, p, _f in self.calls if method is None or m == method]

    def press(self, data, *, chat="555", message_id=None, update_id=1, presser=None):
        message_id = message_id or self.next_id
        self.updates.append({"update_id": update_id, "callback_query": {
            "id": f"q{update_id}", "data": data, "from": {"id": int(presser or chat)},
            "message": {"message_id": message_id, "chat": {"id": int(chat)}}}})


def _config(answer=True, enabled=True, screenshot=False):
    return {"telegram": {"enabled": enabled, "bot_token": "123:abc", "chat_id": "555", "answer_questions": answer},
            "include_screenshot": screenshot}


def _setup(payload, cfg=None):
    desk = HumanJudgmentDesk()
    engine = _Engine()
    tg = _FakeTelegram()
    holder = {"cfg": cfg or _config()}
    answerer = TelegramAnswerer(desk, lambda: holder["cfg"], call=tg, capture=lambda region: b"png")
    desk.publish(engine, dict({"checkpoint_id": "c1", "condition_name": "팝업", "prompt": "팝업이 표시됐나?",
                               "output": {"type": "boolean"}, "choices": ["예", "아니오"]}, **payload))
    return desk, engine, tg, answerer, holder


def _buttons(params):
    return [b for row in json.loads(params["reply_markup"])["inline_keyboard"] for b in row]


def test_예아니오_질문을_버튼으로_보내고_누른_답을_넘긴다():
    desk, engine, tg, answerer, _h = _setup({})
    assert answerer.step()
    (msg,) = tg.sent("sendMessage")
    assert msg["chat_id"] == "555" and "팝업이 표시됐나?" in msg["text"]
    buttons = _buttons(msg)
    assert [b["text"] for b in buttons] == ["예", "아니오", "모르겠음 (판단 못 함)"]
    tg.press(buttons[1]["callback_data"])
    answerer.step()
    assert engine.received[-1]["value"] is False and engine.received[-1]["executor"] == "human"
    assert desk.pending() is None
    assert any(p.get("reply_markup") == json.dumps({"inline_keyboard": []}) for p in tg.sent("editMessageReplyMarkup"))
    assert "'아니오'(으)로 답했습니다" in tg.sent("sendMessage")[-1]["text"]


def test_다른_채팅이나_지난_질문의_버튼은_받지_않는다():
    desk, engine, tg, answerer, _h = _setup({})
    answerer.step()
    real = _buttons(tg.sent("sendMessage")[0])[0]["callback_data"]
    tg.press(real, chat="999", update_id=1)                          # 다른 채팅
    tg.press("oa:지난표:0", update_id=2)                              # 지난 질문의 버튼
    tg.press(real, message_id=1, update_id=3)                         # 같은 표라도 다른 메시지
    answerer.step()
    assert engine.received == [] and desk.pending() is not None
    answers = [p["text"] for p in tg.sent("answerCallbackQuery")]
    assert answers == ["이 채팅에서 누른 버튼은 받지 않습니다.", "이미 끝난 질문입니다.", "이미 끝난 질문입니다."]


def test_다시_시도를_뺀_질문과_고르기_질문():
    payload = {"output": {"type": "choice", "options": ["다시 시도", "건너뛰기", "정지"]}, "remote_exclude": ["다시 시도"]}
    desk, engine, tg, answerer, _h = _setup(payload)
    answerer.step()
    msg = tg.sent("sendMessage")[0]
    assert [b["text"] for b in _buttons(msg)][:2] == ["건너뛰기", "정지"]
    assert "다시 시도" not in [b["text"] for b in _buttons(msg)] and "PC 앞에서만" in msg["text"]
    tg.press(_buttons(msg)[0]["callback_data"])
    answerer.step()
    assert engine.received[-1]["value"] == "건너뛰기"


def test_숫자_글자_답은_버튼_없이_앱에서_답하라고만_한다():
    assert answer_options({"output": {"type": "number"}}) == ([], [])
    desk, engine, tg, answerer, _h = _setup({"output": {"type": "text"}})
    assert not answerer.step()                                        # 받을 버튼이 없어 기다리지 않는다
    msg = tg.sent("sendMessage")[0]
    assert "reply_markup" not in msg and "앱에서 답하세요" in msg["text"]
    assert not tg.sent("getUpdates")


def test_앱에서_먼저_답하면_버튼을_거둔다():
    desk, engine, tg, answerer, _h = _setup({})
    answerer.step()
    desk.answer(desk.pending()["request_id"], value=True)
    answerer.step()
    assert tg.sent("editMessageReplyMarkup") and "끝났습니다" in tg.sent("sendMessage")[-1]["text"]


@pytest.mark.parametrize("cfg", [_config(answer=False), _config(enabled=False)])
def test_끄면_보내지_않는다(cfg):
    desk, engine, tg, answerer, _h = _setup({}, cfg)
    assert not answerer.step()
    assert tg.calls == []


def test_모르겠음과_화면_첨부():
    desk, engine, tg, answerer, _h = _setup({}, _config(screenshot=True))
    answerer.step()
    (method, params, has_file) = tg.calls[0]
    assert method == "sendPhoto" and has_file and "팝업이 표시됐나?" in params["caption"]
    tg.press(_buttons(params)[-1]["callback_data"])
    answerer.step()
    assert engine.received[-1]["status"] == "cannot_decide"


def test_엔진의_실패_물어보기는_명령_실패면_다시_시도를_뺀다():
    from macro_core import MacroEngine
    eng = MacroEngine()
    seen = []
    eng._request_judgment = lambda cond, timeout=0.0, internal_output=None: (seen.append(cond), None)[1]
    eng.is_running = True
    eng.dry_run = False
    eng._on_error_choice({"type": "run_command", "name": "전송", "on_error": "ask"}, "실패")
    eng._on_error_choice({"type": "browser", "name": "열기", "on_error": "ask"}, "실패")
    assert seen[0]["remote_exclude"] == ["다시 시도"] and "remote_exclude" not in seen[1]


def test_켜기와_채팅_바꾸기는_앱_화면에서만(monkeypatch, tmp_path):
    import backend.server as srv
    from starlette.requests import Request
    monkeypatch.setattr(srv, "NOTIFY_CONFIG_PATH", str(tmp_path / "notify.json"))

    def req(origin=None):
        headers = [(b"origin", origin.encode())] if origin else []
        return Request({"type": "http", "method": "POST", "path": "/", "headers": headers})

    base = {"enabled": True, "bot_token": "1:a", "chat_id": "5"}
    origin = sorted(srv.LOCAL_ORIGINS)[0]
    # 받는 곳(봇·채팅)을 정하는 것부터 앱 화면에서만 된다
    first = srv.set_notify_config(srv.NotifyConfigRequest(telegram=base), req())
    assert getattr(first, "status_code", 200) == 403
    assert srv.set_notify_config(srv.NotifyConfigRequest(telegram=base), req(origin))["status"] == "saved"
    assert srv.set_notify_config(srv.NotifyConfigRequest(telegram={"enabled": True}), req())["status"] == "saved"  # 받는 곳은 그대로
    blocked = srv.set_notify_config(srv.NotifyConfigRequest(telegram=dict(base, answer_questions=True)), req())
    assert getattr(blocked, "status_code", 200) == 403
    assert srv._load_notify_config()["telegram"]["answer_questions"] is False
    assert srv.set_notify_config(srv.NotifyConfigRequest(telegram=dict(base, answer_questions=True)),
                                 req(origin))["status"] == "saved"
    moved = srv.set_notify_config(srv.NotifyConfigRequest(telegram={"chat_id": "6"}), req())
    assert getattr(moved, "status_code", 200) == 403 and srv._load_notify_config()["telegram"]["chat_id"] == "5"


def test_단체방은_켜지지_않고_다른_사람의_버튼은_받지_않는다():
    group = _config()
    group["telegram"]["chat_id"] = "-100123"
    desk, engine, tg, answerer, _h = _setup({}, group)
    assert answerer.config() is None and not answerer.step() and tg.calls == []
    desk, engine, tg, answerer, _h = _setup({})
    answerer.step()
    tg.press(_buttons(tg.sent("sendMessage")[0])[0]["callback_data"], presser="777")
    answerer.step()
    assert engine.received == [] and tg.sent("answerCallbackQuery")[-1]["text"] == "이 채팅에서 누른 버튼은 받지 않습니다."


def test_단체방_chat_id로는_밖에서_답하기를_켤_수_없다(monkeypatch, tmp_path):
    import backend.server as srv
    from starlette.requests import Request
    monkeypatch.setattr(srv, "NOTIFY_CONFIG_PATH", str(tmp_path / "notify.json"))
    origin = sorted(srv.LOCAL_ORIGINS)[0]
    req = Request({"type": "http", "method": "POST", "path": "/", "headers": [(b"origin", origin.encode())]})
    res = srv.set_notify_config(srv.NotifyConfigRequest(
        telegram={"enabled": True, "bot_token": "1:a", "chat_id": "-100", "answer_questions": True}), req)
    assert res["status"] == "error" and "1:1" in res["message"]
