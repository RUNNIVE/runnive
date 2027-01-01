# SPDX-FileCopyrightText: 2026 ORNel
# SPDX-License-Identifier: GPL-3.0-only
"""AI를 터미널로 부르는 길과 창으로 보내는 길의 뒤처리(2026-11-01).

  - Codex는 표준 오류에 보낸 질문까지 찍는다: 질문 속 'quota'·'login'을 오류로 읽어 30분을 쉬거나 로그인 안내를 냈다
  - 밖으로 보낸 기록: 창만 찍은 사진이 '모든 모니터'로 적혔다
  - 연결된 AI가 받는 판단 사진도 창만 찍는다(덮은 창이 함께 나가지 않게)
  - ⏰ 창으로 보내기: 잠금 화면, 치기 직전 맨 앞 확인, 사용자 클립보드 되돌리기
"""
import os
import sys
import types

import pytest
from PIL import Image

import judgment
import window_utils
from backend import headless_judge as hj
from backend import notifier, prompt_scheduler as ps
from macro_core import MacroEngine

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
QUESTION = "이 화면이 login 화면이고 quota 문구가 있나요? rate limit, auth 포함"
HEADER = ("OpenAI Codex v0.166\n--------\nworkdir: C:\\Users\\author\\tmp\nprovider: openai\n--------\nuser\n"
          + QUESTION + "\n")


def _codex_fails(monkeypatch, tmp_path, stderr):
    monkeypatch.setattr(hj, "_run", lambda *a: (1, b"", stderr.encode("utf-8")))
    return lambda: hj.codex_json("codex.exe", QUESTION, {"type": "object"}, None, str(tmp_path), 5, hj._Job())


# ------------------------------------------------------------------ 1. Codex 실패 이유
def test_질문에_든_quota를_한도_초과로_읽지_않는다(monkeypatch, tmp_path):
    call = _codex_fails(monkeypatch, tmp_path, HEADER + "ERROR: The model is not supported.\nERROR: The model is not supported.\n")
    with pytest.raises(hj.JudgeError) as caught:
        call()
    assert not isinstance(caught.value, hj.QuotaError)
    assert "로그인" not in caught.value.message
    assert "not supported" in caught.value.message
    assert caught.value.message.count("not supported") == 1


def test_ERROR_줄이_없어도_질문과_머리글은_빼고_본다(monkeypatch, tmp_path):
    call = _codex_fails(monkeypatch, tmp_path, HEADER + "something broke\n")
    with pytest.raises(hj.JudgeError) as caught:
        call()
    assert not isinstance(caught.value, hj.QuotaError)
    assert "로그인" not in caught.value.message and "something broke" in caught.value.message


def test_진짜_한도_오류는_한도로_본다(monkeypatch, tmp_path):
    call = _codex_fails(monkeypatch, tmp_path, HEADER + "ERROR: You've hit your usage limit.\n")
    with pytest.raises(hj.QuotaError):
        call()


def test_진짜_로그인_오류는_로그인_안내를_낸다(monkeypatch, tmp_path):
    call = _codex_fails(monkeypatch, tmp_path, HEADER + "ERROR: 401 Unauthorized\n")
    with pytest.raises(hj.JudgeError) as caught:
        call()
    assert "로그인되어 있지 않습니다" in caught.value.message


# ------------------------------------------------------------------ 2. 밖으로 보낸 기록
@pytest.mark.parametrize("payload, label", [
    ({"capture_window": 7, "capture_region": [0, 0, 9, 9]}, "창 하나"),
    ({"capture_region": [0, 0, 9, 9]}, "영역"),
    ({}, "모든 모니터"),
])
def test_사진_종류를_맞게_적는다(payload, label):
    assert judgment.photo_label(payload) == label


def test_창_없이_묻기의_기록에_창_사진이라고_적는다(monkeypatch, tmp_path):
    from backend import outbound_log
    seen = []
    monkeypatch.setattr(outbound_log, "record", lambda who, what, **kw: seen.append(kw))
    judge = hj.HeadlessJudge(lambda: {"codex_cli": {"enabled": True}}, capture=lambda target: b"png",
                             workdir_root=str(tmp_path),
                             askers={"codex_cli": lambda *a, **k: {"answer": True, "cannot_decide": False, "reason": ""}})
    monkeypatch.setattr(hj, "find_executable", lambda *a: "codex.exe")
    judge.ask("codex_cli", {"output": {"type": "boolean"}, "capture_window": 7, "capture_region": [0, 0, 9, 9]})
    assert seen[0]["photo"] == "창 하나"


# ------------------------------------------------------------------ 3. 연결된 AI가 받는 판단 사진
def test_연결된_AI의_판단_사진은_그_창만_찍는다(monkeypatch):
    monkeypatch.setattr(notifier, "_window_only_image", lambda config, hwnd: Image.new("RGB", (30, 20), "white"))
    monkeypatch.setattr(window_utils, "window_rect", lambda hwnd: (100, 200, 130, 220))
    monkeypatch.setattr(notifier, "masked_grab_screen", lambda *a: pytest.fail("창을 캡처할 수 있는데 화면을 캡처했다"))
    image, origin = notifier.masked_grab_judgment({}, [100, 200, 130, 220], 7)
    assert image.size == (30, 20) and origin == (100, 200)


@pytest.mark.parametrize("image", [None, "boom"])
def test_창을_못_찍으면_영역을_가려서_찍는다(monkeypatch, image):
    def window_only(config, hwnd):
        if image == "boom":
            raise OSError("안 캡처됨")
        return None
    monkeypatch.setattr(notifier, "_window_only_image", window_only)
    monkeypatch.setattr(window_utils, "window_rect", lambda hwnd: (0, 0, 9, 9))
    called = []
    monkeypatch.setattr(notifier, "masked_grab_screen", lambda config, region: called.append(region) or ("가림", (1, 2)))
    assert notifier.masked_grab_judgment({}, [1, 2, 3, 4], 7) == ("가림", (1, 2))
    assert called == [[1, 2, 3, 4]]


def test_관찰은_창을_넘겨받을_때만_창으로_찍는다():
    from backend.agent_authoring import AgentAuthoringRuntime
    calls = []

    class Capture:
        def grab_screen(self, region=None, **kw):
            calls.append(kw)
            return Image.new("RGB", (8, 8), "white"), (0, 0)

        @staticmethod
        def image_fingerprints(image):
            return {"perceptual_hash": "0", "content_hash": "0", "png": b""}

    service = AgentAuthoringRuntime.__new__(AgentAuthoringRuntime)
    service.capture = Capture()
    for window, want in ((None, {}), (7, {"window": 7})):
        calls.clear()
        try:
            service.observe_screen(allow_active_agent_run=True, window=window)
        except Exception:
            pass        # 기록 저장소는 이 시험의 대상이 아니다 - 찍는 인자까지만 본다
        assert calls == [want]


def test_창_번호는_AI에게_보이는_실행_정보에_나가지_않는다():
    source = open(os.path.join(ROOT, "backend", "agent_runtime.py"), encoding="utf-8").read()
    assert 'public["checkpoint"].pop("capture_window", None)' in source
    assert '"window": checkpoint.get("capture_window")' in source


# ------------------------------------------------------------------ 4. ⏰ 창으로 보내기
class _Win:
    usable = True

    def __init__(self, foregrounds):
        self.foregrounds = list(foregrounds)

    def find_windows(self, *a, **k):
        return [{"hwnd": 7, "title": "Codex"}]

    def screen_usable(self):
        return self.usable

    def is_minimized(self, hwnd):
        return False

    def restore_window(self, hwnd):
        return True

    def focus_window(self, hwnd):
        return True

    def foreground_window(self):
        return self.foregrounds.pop(0) if len(self.foregrounds) > 1 else self.foregrounds[0]


class _Engine:
    def __init__(self, old="사용자 글"):
        self.clipboard, self.seq = old, 1
        self.private = []

    def _clipboard_has_text(self):
        return self.clipboard is not None

    def _get_clipboard_text(self):
        return self.clipboard

    def _clipboard_sequence(self):
        return self.seq

    def _set_clipboard_text(self, text, private=False, **kw):
        self.clipboard, self.seq = text, self.seq + 1
        self.private.append(private)
        return self.seq


def _send(monkeypatch, win, engine, text="이어서 해줘"):
    typed = []
    monkeypatch.setitem(sys.modules, "window_utils", win)
    monkeypatch.setitem(sys.modules, "keyboard", types.SimpleNamespace(press_and_release=typed.append))
    monkeypatch.setitem(sys.modules, "macro_core", types.SimpleNamespace(MacroEngine=engine))
    timers = []

    class Timer:
        def __init__(self, seconds, fn):
            self.fn = fn
            timers.append(self)
            self.daemon = True

        def start(self):
            pass

    monkeypatch.setattr(ps.threading, "Timer", Timer)
    monkeypatch.setattr(ps.time, "sleep", lambda s: None)
    return ps.send_to_window(window_title="Codex", text=text), typed, timers


def test_화면이_잠겨_있으면_아무것도_치지_않고_이유를_말한다(monkeypatch):
    win = _Win([7])
    win.usable = False
    result, typed, _ = _send(monkeypatch, win, _Engine())
    assert result["sent"] is False and typed == [] and "잠겨" in result["detail"]


def test_붙여넣기_직전에_창이_바뀌면_치지_않는다(monkeypatch):
    result, typed, _ = _send(monkeypatch, _Win([7, 99]), _Engine())
    assert result["sent"] is False and typed == []


def test_붙여넣은_뒤_창이_바뀌면_Enter를_치지_않는다(monkeypatch):
    """사람이 그 사이 다른 창을 누르면 Enter가 엉뚱한 창으로 간다 - 터미널이면 명령이 실행된다."""
    result, typed, _ = _send(monkeypatch, _Win([7, 7, 99]), _Engine())
    assert result["sent"] is False and typed == ["ctrl+v"] and "Enter를 누르지 않았" in result["detail"]


def test_보낸_뒤_사용자의_클립보드를_되돌린다(monkeypatch):
    engine = _Engine()
    result, typed, timers = _send(monkeypatch, _Win([7]), engine)
    assert result["sent"] is True and typed == ["ctrl+v", "enter"]
    assert engine.clipboard == "이어서 해줘" and engine.private == [True]
    timers[0].fn()
    assert engine.clipboard == "사용자 글"


def test_못_보내도_클립보드를_되돌린다(monkeypatch):
    engine = _Engine()
    _, _, timers = _send(monkeypatch, _Win([7, 99]), engine)
    timers[0].fn()
    assert engine.clipboard == "사용자 글"


def test_그사이_새로_복사한_것은_지우지_않는다(monkeypatch):
    engine = _Engine()
    _, _, timers = _send(monkeypatch, _Win([7]), engine)
    engine.clipboard, engine.seq = "방금 복사", engine.seq + 1
    timers[0].fn()
    assert engine.clipboard == "방금 복사"


def test_클립보드_확인은_엔진_없이_부를_수_있다():
    """예약은 엔진 인스턴스 없이 보낸다. 인스턴스 함수면 오류가 삼켜져 클립보드가 조용히 안 되돌려진다."""
    assert isinstance(MacroEngine._clipboard_has_text(), bool)


# ------------------------------------------------------------------ 5. 연결된 AI가 답이 없을 때
def test_연결된_AI가_답이_없으면_창_없이_묻기를_안내한다(monkeypatch):
    from tests.test_ai_safety_gaps import _judge_engine
    monkeypatch.setattr(MacroEngine, "AGENT_ANSWER_WAIT", 0.2)
    engine, cond = _judge_engine(["connected_agent", "human"])
    said = []
    engine.update_status = said.append
    engine.agent_checkpoint_callback = lambda p: None
    engine.connected_agent_available = lambda: True

    def person(p):
        if p:
            engine.receive_agent_decision(p["checkpoint_id"], True, "", executor="human")
    engine.human_judgment_callback = person
    assert engine._request_judgment(cond)["executor"] == "human"
    assert any("창 없이 질문" in line for line in said)
