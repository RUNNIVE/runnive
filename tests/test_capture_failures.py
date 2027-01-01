# SPDX-FileCopyrightText: 2026 ORNel
# SPDX-License-Identifier: GPL-3.0-only
"""📥 값을 못 읽으면 앞 행 값으로 입력하던 것(4차 점검 A5).

예전엔 변수에 값 저장이 실패하면 알리고 넘어가 변수에 **앞 행의 값**이 남은 채 다음 단계가 그 값을 입력했다.
클립보드는 복사가 안 됐어도 이전 내용을 담았고, 글자가 아닌 것이면 빈 값으로 덮었다.
없는 `${이름}`은 글자 그대로 폼에 들어갔다.
"""
import pytest

import macro_core
from macro_core import MacroEngine, MacroTriggerException


def _engine():
    notes = []
    eng = MacroEngine(update_status_callback=notes.append)
    eng.is_running = True
    eng.run_issues = eng._new_run_issues()
    eng._clip_seq_seen = None
    eng.variables = {"송장": "4행값"}
    return eng, notes


def _failing_screen(eng):
    def boom(action):
        raise RuntimeError("텍스트를 읽지 못함")
    eng._read_screen_text = boom


def test_새_값_담기는_못_읽으면_멈추고_변수를_덮지_않는다():
    eng, _ = _engine()
    _failing_screen(eng)
    with pytest.raises(MacroTriggerException):
        eng._capture_value({"type": "capture_value", "name": "송장 읽기", "var_name": "송장",
                            "source": "screen_text", "on_error": "stop"})
    assert eng.variables["송장"] == "4행값"
    assert eng.last_failure["kind"] == "capture_failed" and eng.last_failure["outcome"] == "매크로 정지"


def test_옛_값_담기는_예전처럼_계속_가지만_실패로_남는다():
    eng, _ = _engine()
    _failing_screen(eng)
    eng._capture_value({"type": "capture_value", "name": "송장 읽기", "var_name": "송장", "source": "screen_text"})
    assert eng.is_running and eng.variables["송장"] == "4행값"
    assert eng.last_failure["kind"] == "capture_failed"
    assert eng.run_issue_summary()["errors"] == 1, "실행 끝의 '확인할 것'에 남아야 한다"


def test_클립보드가_그대로면_복사가_안_된_것으로_본다(monkeypatch):
    eng, _ = _engine()
    seq = {"n": 10}
    clip = {"text": "홍길동\r\n"}
    monkeypatch.setattr(MacroEngine, "_clipboard_sequence", staticmethod(lambda: seq["n"]))
    monkeypatch.setattr(MacroEngine, "_get_clipboard_text", lambda self: clip["text"])
    monkeypatch.setattr(MacroEngine, "_clipboard_holds_secret", lambda self: False)
    act = {"type": "capture_value", "name": "이름 저장", "var_name": "이름", "source": "clipboard", "on_error": "continue"}
    eng._capture_value(act)
    assert eng.variables["이름"] == "홍길동", "엑셀 칸 끝의 줄바꿈은 뗀다"
    clip["text"] = "다른값"                    # 내용은 바뀐 척하지만 순번은 그대로 = 복사가 안 됨
    eng._capture_value(act)
    assert eng.variables["이름"] == "홍길동", "복사가 안 됐는데 값을 변경했다"
    assert "클립보드에 오지 않았습니다" in eng.last_failure["detail"]
    seq["n"] = 11                              # 이번엔 정말 복사됐다
    eng._capture_value(act)
    assert eng.variables["이름"] == "다른값"


def test_클립보드에_글자가_없으면_빈_값으로_덮지_않는다(monkeypatch):
    eng, _ = _engine()
    monkeypatch.setattr(MacroEngine, "_clipboard_sequence", staticmethod(lambda: 20))
    monkeypatch.setattr(MacroEngine, "_get_clipboard_text", lambda self: "")
    monkeypatch.setattr(MacroEngine, "_clipboard_has_text", lambda self: False)
    monkeypatch.setattr(MacroEngine, "_clipboard_holds_secret", lambda self: False)
    eng._capture_value({"type": "capture_value", "name": "저장", "var_name": "송장", "source": "clipboard",
                        "on_error": "continue"})
    assert eng.variables["송장"] == "4행값"
    assert "텍스트가 없습니다" in eng.last_failure["detail"]


def test_값_담기에_비밀을_적으면_도움말대로_멈춘다(monkeypatch):
    eng, _ = _engine()
    monkeypatch.setattr(MacroEngine, "_refuses_secret_into_variable", lambda self, *a, **k: True)
    with pytest.raises(MacroTriggerException):
        eng._capture_value({"type": "capture_value", "name": "비밀 저장", "var_name": "x", "source": "literal",
                            "value": "${비밀:회사}"})
    assert eng.last_failure["kind"] == "capture_refused"


def test_값을_내보내는_자리에서_없는_변수는_넣지_않는다(monkeypatch):
    eng, _ = _engine()
    sent = []
    monkeypatch.setattr(MacroEngine, "_set_clipboard_text", lambda self, text, **k: sent.append(text) or 1)
    with pytest.raises(ValueError) as info:
        eng._paste_text({"type": "paste", "name": "주문 입력", "source": "text",
                         "text": "주문 ${주문번호} 처리 완료"}, bg=None)
    assert "그런 변수가 없어 추가하지 않았습니다" in str(info.value) and "${주문번호}" in str(info.value)
    assert sent == [], "텍스트 그대로 폼에 들어갔다"
    # 알림 문구 같은 곳은 예전처럼 글자 그대로 둔다
    assert eng._expand_placeholders("주문 ${주문번호}", label="알림") == "주문 ${주문번호}"


def test_저장_형식은_못_읽으면_방식을_왕복한다():
    import script_format as sf
    text = ('version 2\n\ncycle "c" step_wait=0s:\n'
            '    capture "송장" into="송장" from=screen_text on_error=stop\n'
            '    capture "옛" into="옛" from=clipboard\n'
            'sequence repeat 1:\n    run cycle "c"\n')
    data = sf.parse_script(text)
    acts = {a["name"]: a for a in data["actions"].values()}
    assert acts["송장"]["on_error"] == "stop" and "on_error" not in acts["옛"]
    again = sf.parse_script(sf.generate_script(data))
    acts2 = {a["name"]: a for a in again["actions"].values()}
    assert acts2["송장"]["on_error"] == "stop" and "on_error" not in acts2["옛"]
