# SPDX-FileCopyrightText: 2026 ORNel
# SPDX-License-Identifier: GPL-3.0-only
"""⏹ 밖에서 멈추기 - 실행 중 텔레그램 알림·질문의 '실행 정지' 버튼(4차 점검 B3).

예전엔 정체·실패 알림을 받아도 밖에서 할 수 있는 일이 없었다. 지키는 것:
  - 멈추기만 한다(시작·재개·승인은 없다). 버튼은 그 알림을 보낸 실행에만 듣는다.
  - '버튼으로 답하기'를 켠 1:1 대화에서, 그 사람이 누른 것만.
"""
import json

from backend.judgment_desk import HumanJudgmentDesk
from backend.remote_answer import TelegramAnswerer
from tests.test_remote_answer import _Engine, _FakeTelegram, _buttons, _config


def _answerer(run=("engine:r1",), cfg=None):
    holder = {"run": run[0], "stops": 0, "cfg": cfg or _config()}
    tg = _FakeTelegram()

    def stop():
        holder["stops"] += 1
    answerer = TelegramAnswerer(HumanJudgmentDesk(), lambda: holder["cfg"], call=tg, capture=lambda r: None,
                                run_key=lambda: holder["run"], stop_run=stop)
    return answerer, tg, holder


def _stop_data(markup):
    (button,) = [b for row in json.loads(markup)["inline_keyboard"] for b in row]
    assert button["text"] == "⏹ 실행 정지"
    return button["callback_data"]


def test_실행_중_알림에_정지_버튼을_달고_누르면_멈춘다():
    answerer, tg, holder = _answerer()
    data = _stop_data(answerer.stop_button_markup())
    tg.press(data)
    assert answerer.step() is True          # 정지 버튼을 받으려고 텔레그램에 묻는다
    assert holder["stops"] == 1
    assert any("텔레그램에서 실행을 정지했습니다" in p.get("text", "") for p in tg.sent("sendMessage"))


def test_끝난_실행의_버튼은_새_실행을_멈추지_않는다():
    answerer, tg, holder = _answerer()
    data = _stop_data(answerer.stop_button_markup())
    holder["run"] = "engine:r2"             # 다른 실행이 시작됐다
    tg.press(data)
    answerer._poll(answerer.config())
    assert holder["stops"] == 0
    answered = [p for m, p, _f in tg.calls if m == "answerCallbackQuery"]
    assert "이미 끝난 실행" in answered[-1]["text"]


def test_다른_사람이_누른_정지는_받지_않는다():
    answerer, tg, holder = _answerer()
    data = _stop_data(answerer.stop_button_markup())
    tg.press(data, presser="999")
    answerer._poll(answerer.config())
    assert holder["stops"] == 0


def test_도는_실행이_없거나_꺼져_있으면_버튼이_없다():
    answerer, _tg, holder = _answerer()
    holder["run"] = None
    assert answerer.stop_button_markup() is None
    assert answerer.step() is False         # 받을 버튼이 없으면 텔레그램에 묻지 않는다
    off, _tg2, _h = _answerer(cfg=_config(answer=False))
    assert off.stop_button_markup() is None
    group, _tg3, _h3 = _answerer(cfg=dict(_config(), telegram=dict(_config()["telegram"], chat_id="-100")))
    assert group.stop_button_markup() is None


def test_실행_중_질문에도_정지_버튼이_붙는다():
    answerer, tg, holder = _answerer()
    answerer.desk.publish(_Engine(), {"checkpoint_id": "c1", "condition_name": "팝업", "prompt": "팝업이 표시됐나?",
                                      "output": {"type": "boolean"}, "choices": ["예", "아니오"]})
    answerer.step()
    (msg,) = tg.sent("sendMessage")
    assert [b["text"] for b in _buttons(msg)] == ["예", "아니오", "모르겠음 (판단 못 함)", "⏹ 실행 정지"]


def test_알림_전송이_버튼을_텔레그램에_싣는다(monkeypatch):
    import backend.notifier as notifier
    posted = []

    class _Resp:
        status_code = 200
        content = b"{}"

        def json(self):
            return {"ok": True}
    monkeypatch.setattr(notifier.requests, "post", lambda url, data=None, **kw: posted.append(data) or _Resp())
    cfg = {"telegram": {"enabled": True, "bot_token": "1:a", "chat_id": "5", "reply_markup": "{\"k\":1}"},
           "include_screenshot": False}
    notifier.send_all_configured_alerts_sync(cfg, "정체")
    assert posted[0]["reply_markup"] == "{\"k\":1}"


def test_서버가_정지_버튼을_F10과_같은_길로_잇는다():
    import os
    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    src = open(os.path.join(root, "backend", "server.py"), encoding="utf-8").read()
    assert 'stop_run=lambda: _stop_by("텔레그램 ⏹"))' in src        # F10과 같은 길, 일지엔 '텔레그램'(B3)
    import inspect
    import backend.server as server
    assert '_HOTKEY_HANDLERS["stop"]()' in inspect.getsource(server._stop_by)
    assert "remote_answerer.stop_button_markup()" in src
