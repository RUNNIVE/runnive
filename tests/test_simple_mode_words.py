# SPDX-FileCopyrightText: 2026 ORNel
# SPDX-License-Identifier: GPL-3.0-only
"""간단 모드의 만들기 창은 '사이클' 대신 '실행 순서'라고 말한다(2026-11-07 실제 화면).

간단 모드 화면은 '실행 순서'라는 말만 쓰는데, '+ 붙여넣기'로 연 만들기 창의 단추가 '현재 사이클에 추가'라 고급 모드
용어가 드러났다. 만들기 창 12종과 화면 인식 클릭 창이 단추 이름을 _addToFlowLabel 한 곳에서 받는다.
"""
import os
import subprocess

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
JS = open(os.path.join(ROOT, "frontend", "main.js"), encoding="utf-8").read()


def test_만들기_창_단추는_한_곳에서_이름을_받는다():
    start = JS.index("    _setModalMode(modalId, isEdit, baseTitle) {")
    mode = JS[start:JS.index("\n    }", start)]
    assert "this._addToFlowLabel()" in mode and "'현재 사이클에 추가'" not in mode
    assert "document.getElementById('fc-save-btn').innerText = isEdit ? '저장' : this._addToFlowLabel();" in JS


def test_간단_모드면_실행_순서에_추가():
    start = JS.index("    _addToFlowLabel() {")
    end = JS.index("\n    }", start) + 6
    method = JS[start:end].strip()
    script = ("const o = {" + method.replace("_addToFlowLabel()", "f()") + "};"
              "o._openedFromHome = () => false;"       # 세부 편집 탭(Ctrl+K 등)에서 연 창 - 홈에서 연 창은 tests/test_home_words.js
              "o.uiMode = 'simple'; const a = o.f(); o.uiMode = 'advanced'; const b = o.f();"
              # 홈의 '새 액션을 사이클에 넣기'를 끄면 사이클에 넣지 않는다 - 단추가 '사이클에 추가'라고 말하면 안 된다.
              "o.appState = { place_new_actions: false }; const c = o.f();"
              "o.uiMode = 'simple'; const d = o.f();"
              "o.uiMode = 'advanced'; o.appState = { place_new_actions: true }; const e = o.f();"
              "console.log(JSON.stringify([a, b, c, d, e]));")
    out = subprocess.run(["node", "-e", script], capture_output=True, text=True, encoding="utf-8", stdin=subprocess.DEVNULL, timeout=30)
    assert out.stdout.strip() == ('["실행 순서에 추가","현재 사이클에 추가","액션 만들기 (사이클에 추가하지 않음)",'
                                  '"실행 순서에 추가","현재 사이클에 추가"]'), out.stdout + out.stderr


def test_간단_모드로_바꾸기만_하면_저장할_변경이_생기지_않는다(monkeypatch):
    """Ornel이 스스로 채운 실행 순서는 사용자의 편집이 아니다 - 닫을 때 '저장하지 않은 변경사항'을 묻지 않는다(실제 화면)."""
    import backend.server as server
    from macro_core import MacroEngine
    eng = MacroEngine(update_status_callback=lambda m: None)
    eng.mark_saved()
    monkeypatch.setattr(server, "engine", eng)
    monkeypatch.setattr(server, "save_snapshot", lambda *a, **k: None)
    monkeypatch.setattr(server, "broadcast_state_update", lambda *a, **k: None)
    monkeypatch.setattr(server, "broadcast_status", lambda *a, **k: None)
    res = server.prepare_simple_mode()
    assert res["status"] == "ready" and res["changed"] is True
    assert eng.is_dirty() is False
    # 이미 고친 것이 있던 매크로는 그대로 '저장 안 함'
    eng2 = MacroEngine(update_status_callback=lambda m: None)
    eng2.mark_saved()
    eng2.variables["a"] = 1.0
    monkeypatch.setattr(server, "engine", eng2)
    server.prepare_simple_mode()
    assert eng2.is_dirty() is True
