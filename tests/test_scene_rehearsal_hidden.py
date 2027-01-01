# SPDX-FileCopyrightText: 2026 ORNel
# SPDX-License-Identifier: GPL-3.0-only
"""장면 리허설 단추는 지금 화면에서 숨긴다(2026-12-05 사용자 결정).

기능 코드(scene_rehearsal.js·rehearsal_*.py·API)는 남겨 두고, 여는 단추만 숨긴다.
다시 켤 때는 이 시험을 '보인다'로 바꾸고 도움말 문단과 아이콘을 함께 넣는다.
"""
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
HTML = (ROOT / "frontend" / "index.html").read_text(encoding="utf-8")
CSS = (ROOT / "frontend" / "style.css").read_text(encoding="utf-8")


def _open_buttons():
    return [m.group(0) for m in re.finditer(r"<button\b[^>]*SceneRehearsal\.open\(\)[^>]*>", HTML)]


def test_every_scene_rehearsal_button_is_hidden():
    buttons = _open_buttons()
    # 실행 판 하나와 간단 모드 하나. 새 자리가 생기면 숫자를 보고 함께 숨긴다.
    assert len(buttons) == 2, buttons
    for tag in buttons:
        assert re.search(r"\shidden(\s|>|=)", tag), f"숨기지 않은 장면 리허설 버튼: {tag}"
        assert "scene-rehearsal-entry" in tag, tag
        assert "accesskey" not in tag, tag


def test_hidden_attribute_wins_over_button_display():
    # .btn은 display를 직접 정하므로 [hidden]만으로는 보일 수 있다.
    assert re.search(r"\.scene-rehearsal-entry\[hidden\]\s*\{\s*display:\s*none\s*!important", CSS)
    palette = CSS.find("@generated-palette:start")
    assert 0 <= CSS.find(".scene-rehearsal-entry[hidden]") < palette


def test_no_script_opens_scene_rehearsal_by_shortcut():
    # 단축키나 다른 스크립트가 숨긴 창을 여는 길이 없어야 한다.
    for path in (ROOT / "frontend").glob("*.js"):
        if path.name == "scene_rehearsal.js":
            continue
        text = path.read_text(encoding="utf-8")
        assert "SceneRehearsal.open" not in text and "SceneRehearsal?.open" not in text, path.name


def test_guide_does_not_mention_scene_rehearsal():
    # 숨긴 단추와 그 창(dialog), 주석을 빼면 화면 어디에도 장면 리허설 안내가 없어야 한다.
    text = re.sub(r"<!--.*?-->", "", HTML, flags=re.S)
    text = re.sub(r'<dialog class="scene-rehearsal".*?</dialog>', "", text, flags=re.S)
    text = re.sub(r"<button\b[^>]*SceneRehearsal\.open\(\)[^>]*>(?:<span class=\"ui-icon[^\"]*\"[^>]*></span> )?장면 리허설</button>", "", text)
    assert "장면 리허설" not in text
    assert 'id="help-trouble-pane"' in HTML
