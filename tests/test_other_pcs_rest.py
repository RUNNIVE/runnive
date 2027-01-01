# SPDX-FileCopyrightText: 2026 ORNel
# SPDX-License-Identifier: GPL-3.0-only
"""4차 점검 C그룹·다른 나라 Windows 남은 것.

C2 키보드 보안 이름 더하기·그런 실행의 실패는 사람만 다시 시도 / C4 🧭를 고를 때 회사 Edge 정책 미리 알리기 /
C6 화면 설정 차이를 실패 카드·🔍에도, .ams에 싣기 / 녹화 자판 ID·다르면 알림 / 일본어 OCR 띄어쓰기.
"""
import os
import sys
import types

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

import macro_core
import script_format
import window_utils
from macro_core import MacroEngine


# ---------------------------------------------------------------- C2
def test_공개_자료로_확인한_키보드_보안_이름():
    for name in ("ckagentnxe.exe", "npkcmsvc.exe", "stsess.exe", "stsess32.exe"):
        assert name in window_utils.KEYBOARD_SECURITY_PROCESSES


def test_키보드_보안_PC에서_글자를_넣은_실행의_실패는_사람만_다시_시도(monkeypatch):
    eng = MacroEngine()
    eng.is_running = True
    eng.dry_run = False
    eng._on_error_attempt = 0
    eng._input_target_noted = {"keysec"}
    eng.human_judgment_callback = lambda *a: None
    asked = []
    monkeypatch.setattr(eng, "_request_judgment",
                        lambda cond, wait, internal_output=None: asked.append(cond) or {"status": "decided", "value": "정지"})
    assert eng._on_error_choice({"type": "paste", "name": "비밀번호", "on_error": "ask"}, "확인 실패") == "stop"
    cond = asked[0]
    assert cond["agent_executors"] == ["human"] and cond["remote_exclude"] == ["다시 시도"]
    assert "계정이 잠길 수 있습니다" in cond["agent_prompt"]


def test_키보드_보안이_없으면_예전처럼_AI도_묻는다(monkeypatch):
    eng = MacroEngine()
    eng.is_running = True
    eng.dry_run = False
    eng._on_error_attempt = 0
    eng.human_judgment_callback = lambda *a: None
    asked = []
    monkeypatch.setattr(eng, "_request_judgment",
                        lambda cond, wait, internal_output=None: asked.append(cond) or {"status": "decided", "value": "건너뛰기"})
    assert eng._on_error_choice({"type": "paste", "name": "검색어", "on_error": "ask"}, "실패") == "continue"
    assert asked[0]["agent_executors"] == ["connected_agent", "human"]


# ---------------------------------------------------------------- C4
def test_Edge_정책은_앱_화면이_읽고_골랐을_때_알린다(monkeypatch):
    import backend.server as server
    import backend.managed_browser as mb
    from starlette.requests import Request
    monkeypatch.setattr(mb, "edge_remote_debugging_blocked", lambda: True)
    plain = Request({"type": "http", "method": "GET", "path": "/", "headers": []})
    assert getattr(server.get_edge_policy(plain), "status_code", 200) == 403
    app = Request({"type": "http", "method": "GET", "path": "/", "headers": [(b"x-ornel-app", b"1")]})
    assert server.get_edge_policy(app) == {"remote_debugging_blocked": True}
    html = open(os.path.join(ROOT, "frontend", "index.html"), encoding="utf-8").read()
    js = open(os.path.join(ROOT, "frontend", "main.js"), encoding="utf-8").read()
    assert 'id="br-policy-warning"' in html and "this._checkEdgePolicy(backend);" in js


# ---------------------------------------------------------------- C6
def test_찾지_못하면_실패_카드와_지금_찾아보기에_화면_설정_차이(monkeypatch):
    monkeypatch.setattr(window_utils, "display_look", lambda: {"dark": True, "high_contrast": False, "text_scale": 100})
    hints = MacroEngine._look_hints({"capture_look": {"dark": False, "high_contrast": False, "text_scale": 125}})
    assert any("라이트 모드에서 캡처한" in h for h in hints) and any("텍스트 크기 125%" in h for h in hints)
    assert MacroEngine._look_hints({}) == []
    import inspect
    import backend.server as server
    assert '"look_hints": looks' in inspect.getsource(server.try_condition_now)
    assert 'self._last_find_diag["화면 설정"]' in inspect.getsource(MacroEngine._find_all_matches)


def test_화면_설정은_스크립트로_오간다():
    look = {"dark": True, "high_contrast": True, "text_scale": 125}
    text = script_format._capture_look_text(look)
    assert text == "dark,hc,text125"
    back = script_format._capture_look_value(text, "이미지", types.SimpleNamespace(line_no=1))
    assert back == look
    assert script_format._capture_look_text({"dark": None, "high_contrast": False, "text_scale": 100}) == ""


def test_그림_조건의_화면_설정이_ams에_실린다(tmp_path):
    import base64
    import io
    from PIL import Image
    buf = io.BytesIO()
    Image.new("RGB", (8, 8), (10, 200, 30)).save(buf, format="PNG")
    eng = MacroEngine()
    eng.conditions = [{"name": "확인 버튼", "cond_type": "image", "threshold": 0.8,
                       "images": [base64.b64encode(buf.getvalue()).decode()],
                       "capture_scale": 125, "capture_look": {"dark": True, "high_contrast": False, "text_scale": 100}}]
    data = eng.macro_data_dict()
    text = script_format.generate_script(data, assets_dir=str(tmp_path))
    assert "scale=125 look=dark" in text
    back = script_format.parse_script(text, assets_dir=str(tmp_path))
    cond = back["conditions"][0]
    assert cond["capture_scale"] == 125 and cond["capture_look"]["dark"] is True


# ---------------------------------------------------------------- 자판 ID
def test_다른_자판에서_녹화한_키면_한_번_알린다(monkeypatch):
    said = []
    eng = MacroEngine(update_status_callback=said.append)
    eng.dry_run = False
    monkeypatch.setattr(window_utils, "keyboard_layout", lambda hwnd=None: "0412")
    eng._note_layout_change({"name": "녹화", "keyboard_layout": "0411"})
    eng._note_layout_change({"name": "녹화", "keyboard_layout": "0411"})
    assert len(said) == 1 and "일본어 자판에서 녹화" in said[0] and "한국어" in said[0]
    eng._note_layout_change({"name": "같은 자판", "keyboard_layout": "0412"})
    assert len(said) == 1


def test_녹화는_자판_ID를_적는다():
    # 코드 글자 대신 결과를 본다 - 녹화 저장 경로가 입력 정보를 한 묶음으로 넘기게 바뀌어도(2026-12-05) 자판 ID는 남아야 한다.
    eng = MacroEngine()
    eng.update_status = None
    eng._record_keyboard_layout, eng._record_ime_hangul = "0412", False
    key = {"type": "key_tap", "key": "a", "x": 0, "y": 0, "duration_ms": 40, "path": None, "timestamp": 1.0}
    aid = eng._build_record_action_from_steps([key])
    assert eng.actions[aid]["keyboard_layout"] == "0412"
    click = dict(key, type="left", key="")
    assert "keyboard_layout" not in eng.actions[eng._build_record_action_from_steps([click])], "키가 없는 녹화에는 적지 않는다"
    assert window_utils.keyboard_layout() is None or len(window_utils.keyboard_layout()) == 4


# ---------------------------------------------------------------- 일본어 OCR 띄어쓰기
def test_일본어_중국어_OCR은_글자_사이_빈칸만_지운다():
    assert macro_core.tidy_cjk_spaces("請 求 書 番 号 : A 12", "ja-JP") == "請求書番号 : A 12"
    assert macro_core.tidy_cjk_spaces("ご 確 認 く だ さ い", "ja") == "ご確認ください"
    assert macro_core.tidy_cjk_spaces("北 京 市", "zh-Hans-CN") == "北京市"
    assert macro_core.tidy_cjk_spaces("서울 특별시 강남구", "ko-KR") == "서울 특별시 강남구"   # 한국어는 그대로
    assert macro_core.tidy_cjk_spaces("Total 1 200", "en-US") == "Total 1 200"
