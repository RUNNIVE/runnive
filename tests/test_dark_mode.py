# SPDX-FileCopyrightText: 2026 ORNel
# SPDX-License-Identifier: GPL-3.0-only
"""🌙 다크 모드(2026-11-22, 출시_전_할일.md 1-2).

지키는 것:
  - style.css에 이름 없는 색이 없다(tools/theme_palette.py --check) - 새로 직접 적은 색은 어두운 화면에서 밝게 남는다
  - 자동 색 판의 밝은 값은 원래 적었던 색 그대로다(밝은 화면은 바뀌지 않는다)
  - 어두운 값은 바탕을 어둡게, 글자를 밝게 뒤집고, 버튼의 흰 글자(--on-accent)와 녹화 종류 색(--rk-*)은 그대로
  - 화면 밝기 설정은 light/dark/system만 받고 기본은 light
"""
import os
import re
import subprocess
import sys

import backend.server as server

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "tools"))
import theme_palette  # noqa: E402

CSS = open(os.path.join(ROOT, "frontend", "style.css"), encoding="utf-8").read()


def _block(selector):
    i = CSS.index(selector + " {", CSS.index(theme_palette.START))
    return dict(re.findall(r"(--[\w-]+)\s*:\s*([^;]+);", CSS[i:CSS.index("}", i)]))


def test_이름_없는_색이_없다():
    out = subprocess.run([sys.executable, os.path.join(ROOT, "tools", "theme_palette.py"), "--check"],
                         capture_output=True, text=True, encoding="utf-8", stdin=subprocess.DEVNULL)
    assert out.returncode == 0, out.stdout + out.stderr


def test_밝은_값은_원래_색_그대로다():
    light = _block(":root")
    for name, value in light.items():
        if name.startswith("--c-"):
            assert theme_palette.token_name(value) == name, (name, value)


def test_어두운_값은_바탕은_어둡게_글자는_밝게():
    dark = _block(':root[data-theme="dark"]')
    lum = lambda v: sum(theme_palette._rgba(v)[:3]) / 3
    assert lum(dark["--bg-color"]) < 60 and lum(dark["--panel-bg"]) < 60
    assert lum(dark["--text-primary"]) > 200
    assert lum(dark["--c-ffffff"]) < 60, "흰 바탕은 어두워진다"
    assert dark["--on-accent"].upper() == "#FFFFFF", "파란·빨간 버튼의 흰 텍스트는 흰 채로"
    assert not any(n.startswith("--rk-") for n in dark), "녹화 종류 색은 editor_overlay.py KIND_COLORS와 같아야 해 그대로"
    # Windows 설정 따르기도 같은 값
    system = CSS[CSS.index('@media (prefers-color-scheme: dark)', CSS.index(theme_palette.START)):]
    assert ':root[data-theme="system"]' in system and dark["--panel-bg"] in system


def test_흰_글자색은_어두운_화면에서도_흰색():
    body = CSS[:CSS.index(theme_palette.START)]
    assert re.search(r"(?<![\w-])color:\s*var\(--on-accent\)", body)
    assert not re.search(r"(?<![\w-])color:\s*var\(--c-ffffff\)", body), "텍스트색 흰색이 어두운 화면에서 어두워진다"


def test_설정은_세_가지만_받고_기본은_밝게(monkeypatch, tmp_path):
    assert server._APP_SETTINGS_DEFAULT["theme"] == "light"
    assert set(server.THEMES) == {"light", "dark", "system"}
    monkeypatch.setattr(server, "APP_SETTINGS_PATH", str(tmp_path / "app_settings.json"))
    monkeypatch.setattr(server, "_apply_app_settings_to_engine", lambda cfg: None)
    monkeypatch.setattr(server, "broadcast_state_update", lambda: None)
    assert server.set_app_settings(server.AppSettingsRequest(theme="neon"))["status"] == "error"
    ok = server.set_app_settings(server.AppSettingsRequest(theme="dark"))
    assert ok["status"] == "ok" and ok["settings"]["theme"] == "dark"


def test_화면은_켤_때_지난번_밝기를_먼저_입힌다():
    html = open(os.path.join(ROOT, "frontend", "index.html"), encoding="utf-8").read()
    head = html[:html.index("</head>")]
    assert '<html lang="ko" data-theme="light">' in html
    assert 'localStorage.getItem("ornel-theme")' in head
    assert 'id="set-theme"' in html and "api.setTheme(this.value)" in html
    js = open(os.path.join(ROOT, "frontend", "main.js"), encoding="utf-8").read()
    assert "if (st.theme) this.applyTheme?.(st.theme);" in js


def test_색_판_뒤에_붙인_규칙을_도구가_지우지_않는다():
    """--check가 '도구를 돌리세요'라고 하므로, 돌렸을 때 판 뒤에 붙인 규칙이 사라지면 안 된다(2026-12-05 실측: 타임라인 스타일이 지워졌다)."""
    text = CSS.replace("\r\n", "\n")
    rebuilt = theme_palette.build(text.rstrip() + "\n\n.cx-after-palette { color: #123456; }\n")
    assert ".cx-after-palette" in rebuilt
    assert rebuilt.index(".cx-after-palette") < rebuilt.index(theme_palette.START)
    assert rebuilt.rstrip().endswith(theme_palette.END)
    assert theme_palette.build(text) == text, "판 뒤에 아무것도 없으면 그대로"


def test_따로_뜨는_창도_본창의_밝기를_따른다():
    """실행 상태 바·승인 알림은 본창과 같은 주소라 본창이 남긴 값(localStorage)을 읽는다. 스타일 번호가 본창과 다르면
    옛 style.css(색 판 없음)를 캐시에서 읽을 수 있어 번호도 같아야 한다."""
    index = open(os.path.join(ROOT, "frontend", "index.html"), encoding="utf-8").read()
    version = re.search(r"/static/style\.css\?v=(\d+)", index).group(1)
    for name in ("overlay.html", "approval_toast.html"):
        page = open(os.path.join(ROOT, "frontend", name), encoding="utf-8").read()
        assert 'localStorage.getItem("ornel-theme")' in page, name
        assert f"/static/style.css?v={version}" in page, f"{name}의 style.css 번호가 본창({version})과 다르다"
        assert not re.search(r"(?<![\w-])color:\s*#fff", page, re.I), f"{name}: 흰 텍스트는 var(--on-accent)"


def test_어두운_화면을_고른_사람에게는_처음부터_어둡게_보낸다(monkeypatch):
    monkeypatch.setattr(server, "_load_app_settings", lambda: dict(server._APP_SETTINGS_DEFAULT, ui_language="ko", theme="dark"))
    res = server.serve_frontend()
    assert b'<html lang="ko" data-theme="dark">' in res.body
    monkeypatch.setattr(server, "_load_app_settings", lambda: dict(server._APP_SETTINGS_DEFAULT, ui_language="ko", theme="light"))
    assert server.serve_frontend().__class__.__name__ == "FileResponse"


def test_따로_뜨는_창은_앱_설정의_밝기를_직접_읽는다():
    """본 창이 localStorage에 값을 적기 전이나 저장소가 비워진 뒤(끌 때 비워짐)에 뜬 상태 바·허락 알림이 밝게 나왔다
    (2026-12-05). 두 창 모두 settings/app의 theme을 읽어 입힌다."""
    overlay = open(os.path.join(ROOT, "frontend", "overlay.js"), encoding="utf-8").read()
    assert "applyTheme(res && res.settings && res.settings.theme);" in overlay
    toast = open(os.path.join(ROOT, "frontend", "approval_toast.html"), encoding="utf-8").read()
    assert "async function syncTheme()" in toast and "api('settings/app')" in toast and "setInterval(syncTheme" in toast
    for src in (overlay, toast):
        assert "['light', 'dark', 'system'].includes(theme)" in src, "모르는 값은 입히지 않는다"


def test_시작_화면도_어두운_화면을_따른다(monkeypatch, tmp_path):
    import json
    sys.path.insert(0, ROOT)
    import splash
    # 색은 style.css의 어두운 값과 같다.
    dark = _block(':root[data-theme="dark"]')
    pal = splash.PALETTES["dark"]
    assert pal["bg"] == dark["--panel-bg"] and pal["text"] == dark["--text-primary"]
    assert pal["border"] == dark["--border-color"] and pal["accent"] == dark["--accent-blue"]
    assert pal["text2"] == dark["--text-secondary"] and pal["track"] == dark["--bg-hover"]
    # 설정 파일을 읽는다 - 없거나 깨졌으면 밝게.
    monkeypatch.setenv("ORNEL_DATA_DIR", str(tmp_path))
    assert splash.read_theme() == "light" and splash.theme_palette() is splash.PALETTES["light"]
    (tmp_path / "saves").mkdir()
    settings = tmp_path / "saves" / "app_settings.json"
    settings.write_text(json.dumps({"theme": "dark"}), encoding="utf-8")
    assert splash.theme_palette() is splash.PALETTES["dark"]
    settings.write_text("{깨짐", encoding="utf-8")
    assert splash.read_theme() == "light"
    # 'Windows 설정 따르기'는 Windows의 앱 모드를 본다.
    monkeypatch.setattr(splash, "_windows_prefers_dark", lambda: True)
    assert splash.theme_palette("system") is splash.PALETTES["dark"]
    monkeypatch.setattr(splash, "_windows_prefers_dark", lambda: False)
    assert splash.theme_palette("system") is splash.PALETTES["light"]
    assert splash._colorref("#DDE2E8") == 0x00E8E2DD
    # 화면 글의 제품 이름은 RUNNIVE(CLAUDE.md)
    src = open(os.path.join(ROOT, "splash.py"), encoding="utf-8").read()
    assert 'text="RUNNIVE"' in src and 'text="Ornel"' not in src


def test_블록_모드도_어두운_화면을_따른다():
    """Blockly는 작업면·도구 상자·펼침 판을 스스로 밝게 칠한다 - 어두운 화면(dark)과 Windows 따르기(system) 둘 다에
    같은 규칙이 있어야 한다(2026-12-05). 블록 색 자체는 그대로."""
    body = CSS[:CSS.index(theme_palette.START)]
    dark = re.findall(r':root\[data-theme="dark"\] ([^,{]+?)\s*[,{]', body)
    system = re.findall(r':root\[data-theme="system"\] ([^,{]+?)\s*[,{]', body)
    blockly_dark = sorted(s for s in dark if "blockly" in s.lower())
    blockly_system = sorted(s for s in system if "blockly" in s.lower())
    assert blockly_dark and blockly_dark == blockly_system, (blockly_dark, blockly_system)
    for needed in (".blocklyMainBackground", ".blocklyToolbox", ".blocklyFlyoutBackground", ".blocklyDropDownDiv"):
        assert any(needed in s for s in blockly_dark), needed
