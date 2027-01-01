# SPDX-FileCopyrightText: 2026 ORNel
# SPDX-License-Identifier: GPL-3.0-only
"""🔍 지금 화면에서 찾아보기 (3차 점검 C4).

같은 기능이 AI에게만 열려 있어, 사람은 매크로를 돌려 봐야 조건이 아직 찾히는지 알 수 있었다. 지키는 것:
  - 그림·글자 조건을 지금 화면에서 한 번 평가해 찾았는지 돌려준다(Ornel 창을 내리는 캡처 길을 쓴다)
  - 다른 종류·없는 번호·실행 중·다른 캡처와 겹침은 하지 않고 이유를 말한다
  - 앱 화면에서 온 요청만 받는다
  - 조건 줄 메뉴에 단추가 있다(그림·글자만)
"""
import json
import os

from tests.test_undo_per_tab_http import _server


class _Req:
    def __init__(self, origin="http://127.0.0.1:8000"):
        self.headers = {"origin": origin} if origin else {}


def _body(response):
    if isinstance(response, dict):
        return 200, response
    return response.status_code, json.loads(response.body.decode("utf-8"))


def _srv(monkeypatch, conds, detected=True):
    srv = _server()
    srv.engine.conditions = conds
    calls = {"capture": 0}

    def capture(needs_shot, needs_ocr):
        calls["capture"] += 1
        calls["ocr"] = needs_ocr
        return object(), "화면 텍스트", (0, 0)

    monkeypatch.setattr(srv.engine, "_capture_for_conditions", capture)
    monkeypatch.setattr(srv.engine, "_evaluate_single_condition", lambda cond, shot, text, origin: detected)
    monkeypatch.setattr(srv, "_run_reserved_screen_capture", lambda fn: (fn(), None, None))
    monkeypatch.setattr(srv, "LOCAL_ORIGINS", {"http://127.0.0.1:8000"})
    return srv, calls


def test_그림_조건을_지금_화면에서_찾아본다(monkeypatch):
    srv, calls = _srv(monkeypatch, [{"cond_type": "image", "name": "확인 버튼"}])
    status, data = _body(srv.try_condition_now(srv.ConditionTryRequest(condition_index=0), _Req()))
    assert status == 200 and data["detected"] is True and data["name"] == "확인 버튼"
    assert calls["capture"] == 1 and calls["ocr"] is False


def test_못_찾으면_못_찾았다고_한다(monkeypatch):
    srv, calls = _srv(monkeypatch, [{"cond_type": "text", "name": "완료"}], detected=False)
    status, data = _body(srv.try_condition_now(srv.ConditionTryRequest(condition_index=0), _Req()))
    assert status == 200 and data["detected"] is False
    assert calls["ocr"] is True                      # 검색 영역이 없으면 전체 화면 글자를 읽는다


def test_할_수_없는_경우는_이유를_말한다(monkeypatch):
    srv, _ = _srv(monkeypatch, [{"cond_type": "signal", "name": "끝"}, {"cond_type": "image", "name": "이미지"}])
    assert _body(srv.try_condition_now(srv.ConditionTryRequest(condition_index=0), _Req()))[1]["code"] == "condition_not_tryable"
    assert _body(srv.try_condition_now(srv.ConditionTryRequest(condition_index=5), _Req()))[0] == 404
    srv.engine.is_running = True
    try:
        assert _body(srv.try_condition_now(srv.ConditionTryRequest(condition_index=1), _Req()))[1]["code"] == "run_active"
    finally:
        srv.engine.is_running = False
    monkeypatch.setattr(srv, "_run_reserved_screen_capture", lambda fn: (None, None, ("recording_active", "녹화 중입니다")))
    status, data = _body(srv.try_condition_now(srv.ConditionTryRequest(condition_index=1), _Req()))
    assert status == 409 and data["message"] == "녹화 중입니다"


def test_앱_화면이_아니면_받지_않는다(monkeypatch):
    srv, calls = _srv(monkeypatch, [{"cond_type": "image", "name": "이미지"}])
    status, data = _body(srv.try_condition_now(srv.ConditionTryRequest(condition_index=0), _Req(origin=None)))
    assert status == 403 and calls["capture"] == 0


def test_조건_줄_메뉴에_단추가_있다():
    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    js = open(os.path.join(root, "frontend", "main.js"), encoding="utf-8").read()
    assert "api.tryConditionNow(${idx})" in js and "condition/try" in js
    assert "(t === 'image' || t === 'text') ? `<button" in js
