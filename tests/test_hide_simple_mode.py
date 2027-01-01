# SPDX-FileCopyrightText: 2026 ORNel
# SPDX-License-Identifier: GPL-3.0-only
"""▶ 간단 모드는 기본으로 숨긴다(2026-11-17 사용자 결정 - 홈의 한 목록이 같은 일을 한다).

지키는 것:
  - 새로 쓰는 사람: 간단 모드 단추가 없고, 고를 모드가 고급 하나뿐이면 위쪽 모드 전환 자체가 숨는다
  - 마지막으로 간단 모드를 쓰던 사람은 켜진 것으로 본다(켰는데 모드가 사라져 갇히지 않게) - 한 번 저장하면 그 값을 따른다
  - 설정에서 끄면 간단 모드에 있던 화면은 고급 모드로 돌아간다
"""
import json
import os
import subprocess

import backend.server as server

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
JS = open(os.path.join(ROOT, "frontend", "main.js"), encoding="utf-8").read()
HTML = open(os.path.join(ROOT, "frontend", "index.html"), encoding="utf-8").read()


def _load(monkeypatch, tmp_path, saved):
    path = tmp_path / "app_settings.json"
    path.write_text(json.dumps(saved, ensure_ascii=False), encoding="utf-8")
    monkeypatch.setattr(server, "APP_SETTINGS_PATH", str(path))
    return server._load_app_settings()


def test_기본은_숨김이고_요청으로_바꿀_수_있다():
    assert server._APP_SETTINGS_DEFAULT["show_simple_mode"] is False
    assert "show_simple_mode" in server.AppSettingsRequest.model_fields


def test_간단_모드로_쓰던_사람은_켜진_채로(monkeypatch, tmp_path):
    assert _load(monkeypatch, tmp_path, {"ui_mode": "simple"})["show_simple_mode"] is True
    assert _load(monkeypatch, tmp_path, {"ui_mode": "advanced"})["show_simple_mode"] is False
    assert _load(monkeypatch, tmp_path, {})["show_simple_mode"] is False
    # 한 번 끄고 저장했으면 그 값을 따른다
    assert _load(monkeypatch, tmp_path, {"ui_mode": "simple", "show_simple_mode": False})["show_simple_mode"] is False


def _apply(settings, mode="advanced"):
    start = JS.index("    applyAppSettings() {")
    body = JS[start:JS.index("\n    }\n", start) + 6].strip()
    script = (
        "const els = {}; const el = id => (els[id] = els[id] || {style: {display: ''}});"
        "global.document = { getElementById: el, querySelector: sel => el(sel), querySelectorAll: () => [] };"
        "const o = {" + body + ", setUiMode(m) { this.calls.push(m); }, conditionCreateBlock() { return null; }};"
        f"o.appSettings = {settings}; o.uiMode = '{mode}'; o.calls = [];"
        "try { o.applyAppSettings(); } catch (e) { if (!String(e).includes('is not a function') && !String(e).includes('undefined')) throw e; }"
        "console.log(JSON.stringify({simple: el('mode-simple-btn').style.display, bar: el('.mode-toggle').style.display, calls: o.calls}));")
    out = subprocess.run(["node", "-e", script], capture_output=True, text=True, encoding="utf-8", stdin=subprocess.DEVNULL, timeout=30)
    assert out.returncode == 0, out.stderr
    return json.loads(out.stdout.strip().splitlines()[-1])


def test_고급_하나뿐이면_모드_전환을_숨기고_간단_모드면_되돌린다():
    assert _apply("{}") == {"simple": "none", "bar": "none", "calls": []}
    assert _apply("{show_simple_mode: true}") == {"simple": "", "bar": "", "calls": []}
    assert _apply("{show_block_mode: true}") == {"simple": "none", "bar": "", "calls": []}
    assert _apply("{}", mode="simple")["calls"] == ["advanced"]


def test_화면과_도움말():
    assert 'id="set-show-simple"' in HTML and "show_simple_mode: on('set-show-simple')" in JS
    assert '<div class="mode-toggle" style="display:none;">' in HTML, "설정을 읽기 전에 전환이 깜빡이지 않게"
    pane = HTML[HTML.index('id="help-simple-pane"'):]
    assert "기본으로 꺼져 있습니다" in pane[:3000]
