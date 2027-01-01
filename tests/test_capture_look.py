# SPDX-FileCopyrightText: 2026 ORNel
# SPDX-License-Identifier: GPL-3.0-only
"""🎨 그림에 다크 모드·고대비·텍스트 크기도 남기고, 다르면 찾을 때 알린다(4차 점검 C6).

예전엔 배율만 남아, 라이트 모드에서 잡은 버튼 그림을 다크 모드 PC에서 못 찾으면 사용자는 '그림이 고장 났다'로만 봤다.
"""
import window_utils
from macro_core import MacroEngine


def test_지금_화면_설정을_읽는다():
    look = window_utils.display_look()
    assert set(look) == {"dark", "high_contrast", "text_scale"}
    assert look["dark"] in (True, False, None) and isinstance(look["text_scale"], int)


def test_다른_점을_사람_말로():
    then = {"dark": False, "high_contrast": False, "text_scale": 100}
    assert window_utils.look_differences(then, dict(then)) == []
    diffs = window_utils.look_differences(then, {"dark": True, "high_contrast": True, "text_scale": 125})
    assert diffs[0] == "라이트 모드에서 캡처한 이미지입니다(지금은 다크 모드)"
    assert "지금은 고대비가 켜져 있습니다" in diffs and "텍스트 크기 100%에서 캡처한 이미지입니다(지금은 125%)" in diffs
    assert window_utils.look_differences({"dark": None}, {"dark": True}) == []      # 모르면 견주지 않는다
    assert window_utils.look_differences(None, then) == []


def test_찾을_때_그림마다_한_번_알린다(monkeypatch):
    eng = MacroEngine()
    notes = []
    eng.update_status = notes.append
    monkeypatch.setattr(window_utils, "display_look", lambda: {"dark": True, "high_contrast": False, "text_scale": 100})
    item = {"name": "확인 버튼", "capture_look": {"dark": False, "high_contrast": False, "text_scale": 100}}
    eng._note_look_change(item)
    eng._note_look_change(item)
    assert len(notes) == 1 and "'확인 버튼'" in notes[0] and "라이트 모드" in notes[0]


def test_옛_그림이나_같은_설정이면_조용하다(monkeypatch):
    eng = MacroEngine()
    notes = []
    eng.update_status = notes.append
    same = {"dark": True, "high_contrast": False, "text_scale": 100}
    monkeypatch.setattr(window_utils, "display_look", lambda: same)
    eng._note_look_change({"name": "옛 이미지"})
    eng._note_look_change({"name": "같은 화면", "capture_look": dict(same)})
    assert notes == []


def test_그림을_저장하면_화면_설정도_적는다(monkeypatch):
    import backend.server as server
    monkeypatch.setattr(window_utils, "display_look", lambda: {"dark": True, "high_contrast": False, "text_scale": 100})
    item = {"images": ["a.png"]}
    server._stamp_image_scale(item)
    assert item["capture_look"]["dark"] is True
    item["images"] = []
    server._stamp_image_scale(item)
    assert "capture_look" not in item and "capture_scale" not in item
