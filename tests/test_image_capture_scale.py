# SPDX-FileCopyrightText: 2026 ORNel
# SPDX-License-Identifier: GPL-3.0-only
"""그림을 잡은 화면 배율을 기억하고, 배율이 다른 화면에서는 크기를 맞춰 찾는다 (3차 점검 F6).

100%에서 잡은 그림을 125% PC(꾸러미로 옮긴 경우)에서 그대로 비교하면 50~60%밖에 안 맞아, 사용자가
유사도를 낮추다 엉뚱한 곳을 눌렀다. 지키는 것:
  - 그림 조건·화면 인식 클릭을 만들거나 그림을 바꾸면 그때 배율이 함께 적힌다(그림이 그대로면 옛 배율을 지킨다)
  - .ams에 scale=로 저장되고 다시 읽힌다
  - 배율이 다르면 그림 크기를 맞춰 비교해 찾는다(같으면 그대로, 배율을 모르면 그대로)
"""
import base64
import io

import numpy as np
import pytest

import macro_core
import script_format
import window_utils
from macro_core import MacroEngine
from tests.test_undo_per_tab_http import _post, _server


def _png(width=40, height=24):
    from PIL import Image, ImageDraw
    image = Image.new("RGB", (width, height), "white")
    draw = ImageDraw.Draw(image)
    draw.rectangle([3, 3, width - 4, height - 4], outline="black", width=2)
    draw.line([6, 6, width - 7, height - 7], fill="black", width=2)
    buffer = io.BytesIO()
    image.save(buffer, format="PNG")
    return base64.b64encode(buffer.getvalue()).decode("ascii"), image


def test_그림을_정하면_배율이_적히고_그대로면_옛_배율을_지킨다(monkeypatch):
    srv = _server()
    monkeypatch.setattr(window_utils, "scale_percent_for_regions", lambda regions: 150)
    b64, _ = _png()
    _post(srv, "/api/condition/add", {"cond_type": "image", "name": "버튼", "images": [b64]}, tab="condition")
    cond = srv.engine.conditions[-1]
    assert cond["capture_scale"] == 150
    cond["capture_scale"] = 100                              # 다른 PC에서 잡아 온 그림이라고 하자
    index = len(srv.engine.conditions) - 1
    _post(srv, "/api/condition/edit", {"index": index, "images": [b64], "threshold": 0.9}, tab="condition")
    assert srv.engine.conditions[index]["capture_scale"] == 100     # 그림이 그대로면 덮지 않는다
    other, _ = _png(30, 30)
    _post(srv, "/api/condition/edit", {"index": index, "images": [other]}, tab="condition")
    assert srv.engine.conditions[index]["capture_scale"] == 150


def test_ams에_scale로_저장되고_다시_읽힌다():
    engine = MacroEngine()
    engine.update_status = lambda _m: None
    b64, _ = _png()
    engine.conditions = [{"cond_type": "image", "name": "버튼", "images": [b64], "threshold": 0.8, "capture_scale": 125}]
    aid = engine._create_action_entry("find_click", [])
    engine.actions[aid].update(target_type="image", images=[b64], capture_scale=100, name="찾기")
    import tempfile
    with tempfile.TemporaryDirectory() as assets:
        text = script_format.generate_script(engine.macro_data_dict(), assets_dir=assets)
        assert " scale=125" in text and " scale=100" in text
        back = script_format.parse_script(text, assets_dir=assets)
    assert back["conditions"][0]["capture_scale"] == 125
    assert [a for a in back["actions"].values() if a["type"] == "find_click"][0]["capture_scale"] == 100
    with pytest.raises(script_format.ScriptParseError):
        script_format.parse_script('version 2\ncondition "x" image threshold=0.8 scale=9000 images []\n', assets_dir=None)


def test_배율이_다르면_크기를_맞춰_찾는다(monkeypatch):
    b64, image = _png(40, 24)
    # 125% 화면: 같은 단추가 1.25배 크게 보인다
    from PIL import Image
    screen = Image.new("RGB", (300, 200), "white")
    screen.paste(image.resize((50, 30), Image.LANCZOS), (120, 80))
    engine = MacroEngine()
    engine.update_status = lambda _m: None
    monkeypatch.setattr(window_utils, "scale_percent_for_regions", lambda regions: 125)
    cond = {"cond_type": "image", "name": "단추", "images": [b64], "threshold": 0.85, "match_mode": "any"}
    assert engine._evaluate_single_condition(dict(cond), screen, "") is False      # 배율을 모르면 예전처럼
    assert engine._evaluate_single_condition(dict(cond, capture_scale=100), screen, "") is True
    template = np.zeros((24, 40), dtype=np.uint8)
    assert engine._scale_template(template, {"capture_scale": 125}).shape == (24, 40)   # 같으면 그대로
    assert engine._scale_template(template, {"capture_scale": 100}).shape == (30, 50)
