# SPDX-FileCopyrightText: 2026 ORNel
# SPDX-License-Identifier: GPL-3.0-only
"""'마우스를 잡으면 멈추기'가 긴 조건 대기 중에도 본다(4차 점검 B6).

예전엔 액션 사이 대기에서만 봐서, 20분째 '다운로드 완료'를 기다리다 사람이 돌아와 일하면 글자가 뜨는 순간
매크로가 마우스를 빼앗았다.
"""
from macro_core import MacroEngine


def _engine(monkeypatch, positions, *, watch=True, trigger_moves=False):
    eng = MacroEngine()
    eng.is_running = True
    eng.stop_on_user_input = watch
    eng._pause_gate.set()
    stops, notes = [], []
    eng.update_status = notes.append
    eng.stop_macro = lambda: stops.append(1) or setattr(eng, "is_running", False)
    seq = iter(positions)
    last = {"p": positions[0]}

    def pointer():
        last["p"] = next(seq, last["p"])
        return last["p"]
    monkeypatch.setattr(eng, "_pointer_now", pointer)
    monkeypatch.setattr(eng, "_check_and_handle_trigger", lambda: trigger_moves)
    return eng, stops, notes


def test_조건_대기_중_사람이_마우스를_움직이면_멈춘다(monkeypatch):
    eng, stops, notes = _engine(monkeypatch, [(100, 100), (100, 100), (300, 240)])
    eng._interruptible_poll_sleep(0.3)
    assert stops == [1]
    assert any("마우스를 움직이셔서" in n for n in notes)


def test_설정이_꺼져_있으면_보지_않는다(monkeypatch):
    eng, stops, _n = _engine(monkeypatch, [(100, 100), (300, 240)], watch=False)
    eng._interruptible_poll_sleep(0.1)
    assert stops == []


def test_감시가_커서를_옮긴_것은_사람이_아니다(monkeypatch):
    # 감시(트리거)가 클릭할 때마다 기준점을 다시 잡는다 - 그 다음 자리에서 그대로면 멈추지 않는다.
    eng, stops, _n = _engine(monkeypatch, [(100, 100), (500, 500), (500, 500)], trigger_moves=True)
    eng._interruptible_poll_sleep(0.1)
    assert stops == []


def test_가만히_있으면_끝까지_기다린다(monkeypatch):
    eng, stops, _n = _engine(monkeypatch, [(100, 100)])
    eng._interruptible_poll_sleep(0.1)
    assert stops == [] and eng.is_running
