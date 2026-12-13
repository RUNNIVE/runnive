# SPDX-FileCopyrightText: 2026 ORNel
# SPDX-License-Identifier: GPL-3.0-only
"""마지막으로 쓴 편집 방식(간단·고급·블록·스크립트)을 다음에 켤 때 그대로 연다(2026-11-07 사용자 요청).

예전엔 간단 모드로 쓰다가 껐다 켜도 늘 고급 모드로 켜졌다. 지키는 것:
  - 앱 설정 ui_mode(기본 advanced)에 모르는 값은 받지 않는다
  - 모드를 바꾸면 기억하고, 켤 때 기억한 모드로 연다(기억을 되살리는 전환은 다시 저장하지 않는다)
  - 설정에서 끈 블록·스크립트 모드로는 열지 않는다
"""
import os
import subprocess

import backend.server as server

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
JS = open(os.path.join(ROOT, "frontend", "main.js"), encoding="utf-8").read()


def test_설정에_기억할_칸이_있고_모르는_값은_받지_않는다(monkeypatch):
    assert server._APP_SETTINGS_DEFAULT["ui_mode"] == "advanced"
    assert "ui_mode" in server.AppSettingsRequest.model_fields
    saved = {}
    monkeypatch.setattr(server, "_save_app_settings", lambda cfg: saved.update(cfg))
    monkeypatch.setattr(server, "_load_app_settings", lambda: dict(server._APP_SETTINGS_DEFAULT))
    monkeypatch.setattr(server, "broadcast_state_update", lambda *a, **k: None)
    monkeypatch.setattr(server, "_apply_app_settings_to_engine", lambda cfg: None)
    assert server.set_app_settings(server.AppSettingsRequest(ui_mode="엉뚱"))["status"] == "error"
    assert server.set_app_settings(server.AppSettingsRequest(ui_mode="simple"))["status"] == "ok"
    assert saved["ui_mode"] == "simple"


def _method(name):
    start = JS.index(f"    {name}(")
    return JS[start:JS.index("\n    }\n", start) + 6].strip()


def _restore(settings, has_state=True, current="advanced"):
    script = (
        "const o = {" + _method("_restoreRememberedUiMode") + ","
        "setUiMode(m, opts) { this.calls.push([m, opts]); }};"
        f"o.appSettings = {settings}; o.uiMode = '{current}'; o.calls = [];"
        f"o.appState = {'{}' if has_state else 'null'};"
        "o._restoreRememberedUiMode(); o._restoreRememberedUiMode();"
        "console.log(JSON.stringify({calls: o.calls, pending: o._pendingUiMode || null}));")
    out = subprocess.run(["node", "-e", script], capture_output=True, text=True, encoding="utf-8", stdin=subprocess.DEVNULL, timeout=30)
    assert out.returncode == 0, out.stderr
    return out.stdout.strip()


def test_켤_때_기억한_모드로_한_번만_연다():
    assert _restore("{ui_mode: 'simple', show_simple_mode: true}") == '{"calls":[["simple",{"remember":false}]],"pending":null}'


def test_상태가_오기_전이면_미뤘다가_연다():
    assert _restore("{ui_mode: 'simple', show_simple_mode: true}", has_state=False) == '{"calls":[],"pending":"simple"}'
    render = JS[JS.index("    renderAll(changed = null) {"):JS.index("        // changed: 바뀐 칸 이름들")]
    assert "this._pendingUiMode" in render and "{ remember: false }" in render


def test_설정에서_끈_모드로는_열지_않는다():
    assert _restore("{ui_mode: 'script', show_script_mode: false}") == '{"calls":[],"pending":null}'
    assert _restore("{ui_mode: 'block'}") == '{"calls":[],"pending":null}'
    assert _restore("{ui_mode: 'simple'}") == '{"calls":[],"pending":null}'      # 간단 모드도 기본 숨김(2026-11-17)
    assert _restore("{ui_mode: 'block', show_block_mode: true}") == '{"calls":[["block",{"remember":false}]],"pending":null}'


def test_모드를_바꾸면_기억한다():
    body = JS[JS.index("    async setUiMode(mode, { remember = true } = {}) {"):JS.index("        document.body.classList.toggle('simple-ui-mode'")]
    assert "this.post('settings/app', { ui_mode: mode }" in body and "if (remember" in body
