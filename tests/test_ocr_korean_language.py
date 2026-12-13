# SPDX-FileCopyrightText: 2026 ORNel
# SPDX-License-Identifier: GPL-3.0-only
"""🔤 화면의 한글을 **못 읽는 PC**에서 그 이유를 말해주는가.

Windows 글자 인식(OCR)은 PC에 설치된 언어로만 읽는다. 한국어가 없는 PC(영어 Windows 등 -
마이크로소프트 스토어 심사 PC가 대개 그렇다)에서는 한글을 **조용히** 못 읽는다. 오류가 아니라
빈 결과나 엉뚱한 글자가 나오므로, 사용자는 "화면에 분명히 있는데 조건이 안 걸린다"만 보고
좌표를 다시 찍거나 검색 범위를 바꾸는 헛수고를 한다. 원인은 PC 설정이라 앱이 고칠 수 없다.
그래서 **한글을 찾거나 읽으려는 순간** 이유와 고치는 법을 알린다.

진짜 Windows 언어 설정은 건드리지 않는다 - 엔진 고르기와 언어 목록을 바꿔 끼워 흉내낸다.
"""
import time
from contextlib import contextmanager

from PIL import Image

import macro_core


class _Lang:
    def __init__(self, tag):
        self.language_tag = tag


class _OcrEngine:
    def __init__(self, tag):
        self.recognizer_language = _Lang(tag)


@contextmanager
def _pc(engine_tag, available, error=None, calls=None):
    """이 PC의 OCR 언어가 이렇다고 치고 시험한다. 끝나면 원래대로 돌린다."""
    saved = (macro_core._create_ocr_engine, macro_core._ocr_available_tags,
             macro_core.perform_ocr, macro_core.perform_ocr_boxes)

    def create():
        if calls is not None:
            calls.append("engine")
        if error:
            raise error
        return _OcrEngine(engine_tag) if engine_tag else None

    macro_core._create_ocr_engine = create
    macro_core._ocr_available_tags = lambda: list(available)
    macro_core._ocr_status_cache = None
    try:
        yield
    finally:
        (macro_core._create_ocr_engine, macro_core._ocr_available_tags,
         macro_core.perform_ocr, macro_core.perform_ocr_boxes) = saved
        macro_core._ocr_status_cache = None


def _engine():
    said = []
    engine = macro_core.MacroEngine(update_status_callback=said.append)
    engine._grab_screen = lambda: (Image.new("RGB", (200, 100), "white"), 0, 0)
    return engine, said


def _about_korean(said):
    return [s for s in said if "한국어" in s]


# ── 판단 ─────────────────────────────────────────────────────────────────
def test_한글을_읽는_PC에서는_아무_말도_하지_않는다():
    with _pc("ko", ["ko"]):
        status = macro_core.ocr_language_status()
        assert status["korean_ready"] is True and status["message"] is None, status
        assert macro_core.korean_ocr_problem(["확인"]) is None
        assert macro_core.korean_ocr_problem(None) is None


def test_한국어가_없는_PC는_한글을_찾을_때_이유와_고치는_법을_말한다():
    with _pc("en-US", ["en-US"]):
        message = macro_core.korean_ocr_problem(["다음 단계"])
        assert message, "한국어가 없는 PC에서 한글을 찾는데 아무 말도 안 했다"
        for 꼭_들어갈_말 in ("한국어", "언어팩", "시간 및 언어", "다시 켜세요"):
            assert 꼭_들어갈_말 in message, (꼭_들어갈_말, message)


def test_영어만_찾는_매크로에는_경고하지_않는다():
    """영어 버튼만 찾는데까지 경고를 띄우면 경고를 무시하는 버릇이 든다."""
    with _pc("en-US", ["en-US"]):
        assert macro_core.korean_ocr_problem(["OK", "Next", "1234"]) is None


def test_무엇을_읽을지_모르면_못_읽는_PC에서는_알린다():
    """화면 글자를 그대로 읽어 담을 때는 한글이 있을지 모른다."""
    with _pc("en-US", ["en-US"]):
        assert macro_core.korean_ocr_problem(None)


def test_한국어가_깔려_있어도_다른_언어가_먼저면_그걸_말한다():
    """Windows는 언어 목록에서 OCR이 되는 **첫 언어**로 읽는다. 한국어가 설치돼 있어도
    영어가 위에 있으면 한글을 못 읽는다 - 이때 '설치하라'고 하면 이미 설치한 사람은 헤맨다."""
    with _pc("en-US", ["en-US", "ko"]):
        status = macro_core.ocr_language_status()
        assert status["korean_ready"] is False, status
        assert "맨 위" in status["message"] and "언어팩" not in status["message"], status["message"]


def test_글자_인식을_아예_못_쓰는_PC에서도_앱이_멈추지_않는다():
    with _pc(None, [], error=RuntimeError("WinRT 없음")):
        status = macro_core.ocr_language_status()
        assert status["korean_ready"] is False and status["message"], status
    with _pc(None, []):
        assert macro_core.ocr_language_status()["message"]


def test_폴링마다_Windows에_묻지_않고_잠시_뒤엔_다시_묻는다():
    """조건은 1초에도 여러 번 불린다. 반대로 영영 기억하면 언어팩을 설치하고 와도 경고가 남는다."""
    calls = []
    with _pc("ko", ["ko"], calls=calls):
        for _ in range(5):
            macro_core.korean_ocr_problem(["확인"])
        assert len(calls) == 1, calls
        when, status = macro_core._ocr_status_cache
        macro_core._ocr_status_cache = (when - macro_core._OCR_STATUS_TTL - 1, status)
        macro_core.korean_ocr_problem(["확인"])
        assert len(calls) == 2, calls


# ── 실행 중 안내 ──────────────────────────────────────────────────────────
def test_한글_텍스트_조건은_실행마다_한_번만_알린다():
    with _pc("en-US", ["en-US"]):
        engine, said = _engine()
        shot = Image.new("RGB", (200, 100), "white")
        cond = {"name": "로그인 확인", "cond_type": "text", "texts": ["로그인"]}
        for _ in range(3):   # 폴링
            assert engine._evaluate_single_condition(cond, shot, "", (0, 0)) is False
        알림 = _about_korean(said)
        assert len(알림) == 1, said
        assert "로그인 확인" in 알림[0], 알림[0]


def test_영어_텍스트_조건은_한국어가_없어도_조용하다():
    with _pc("en-US", ["en-US"]):
        engine, said = _engine()
        shot = Image.new("RGB", (200, 100), "white")
        engine._evaluate_single_condition(
            {"name": "ok", "cond_type": "text", "texts": ["OK"]}, shot, "", (0, 0))
        assert not _about_korean(said), said


def test_찾아_클릭이_못_찾으면_실패_보고서가_PC_설정을_원인으로_적는다():
    """보고서가 '화면에 없다'고만 하면 사용자는 검색 범위를 넓히는 헛수고를 한다."""
    with _pc("en-US", ["en-US"]):
        macro_core.perform_ocr_boxes = lambda pil: []
        engine, said = _engine()
        matches = engine._find_all_matches(
            {"name": "확인 누르기", "target_type": "text", "texts": ["확인"]})
        assert matches == []
        diag = engine._last_find_diag or {}
        assert diag.get("해야 할 일") == macro_core.korean_ocr_problem(["확인"]), diag
        assert _about_korean(said), said


def test_한글을_읽는_PC에서는_찾아_클릭_보고서가_그대로다():
    with _pc("ko", ["ko"]):
        macro_core.perform_ocr_boxes = lambda pil: []
        engine, _ = _engine()
        engine._find_all_matches({"name": "x", "target_type": "text", "texts": ["확인"]})
        assert "해야 할 일" not in (engine._last_find_diag or {}), engine._last_find_diag


def test_화면_글자를_읽어_담을_때도_알린다():
    with _pc("en-US", ["en-US"]):
        macro_core.perform_ocr = lambda pil: ""
        engine, said = _engine()
        engine._read_screen_text({"name": "주문번호 읽기"})
        assert _about_korean(said), said


# ── 같은 판단 ─────────────────────────────────────────────────────────────
def test_실제로_읽는_엔진과_안내가_같은_방법으로_엔진을_고른다():
    """따로 고르면 '한국어로 읽을 수 있다'고 해놓고 실제로는 다른 언어로 읽는다.
    엔진 고르기를 None으로 바꿔 끼웠을 때 두 읽기 함수가 **그걸 따라** 빈손으로 돌아와야 한다."""
    import asyncio
    calls = []
    with _pc(None, [], calls=calls):
        image = Image.new("RGB", (40, 20), "white")
        # perform_ocr*가 아니라 그 속의 실제 읽기 함수를 부른다 - 다른 시험 파일
        # (test_find_click_text)이 perform_ocr_boxes를 가짜로 바꿔 두고 되돌리지 않는다.
        assert asyncio.run(macro_core._winrt_ocr_async(image)) == ""
        assert asyncio.run(macro_core._winrt_ocr_boxes_async(image)) == []
        assert calls == ["engine", "engine"], calls


def test_만들_때_경고용_주소가_실행_중_판단과_같은_답을_준다():
    import backend.server as srv
    with _pc("en-US", ["en-US", "ko"]):
        assert srv.ocr_languages() == macro_core.ocr_language_status()


def test_진단에_한글_인식_상태가_남는다():
    """"한글 조건이 안 걸린다"는 보고를 받았을 때 진단 파일만 보고 원인을 알 수 있어야 한다."""
    import tempfile
    from backend import diagnostics
    with _pc("en-US", ["en-US"]):
        macro_core.perform_ocr = lambda pil: "Ornel OCR"
        engine, _ = _engine()
        checks, _screenshot = diagnostics._self_checks(
            engine, tempfile.mkdtemp(prefix="ornel_ocr_diag_"))
        korean = checks.get("ocr_korean") or {}
        assert korean.get("ok") is False and korean.get("engine") == "en-US", checks
        assert "한국어" in korean.get("error", ""), korean
