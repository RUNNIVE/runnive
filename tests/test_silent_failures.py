# SPDX-FileCopyrightText: 2026 ORNel
# SPDX-License-Identifier: GPL-3.0-only
"""**조용히 틀리지 않는가.**

이 프로그램에서 가장 비싼 고장은 멈추는 고장이 아니라 **틀린 진단을 주는 고장**이다.
"키가 안 눌렸다"를 안 알려주면 사용자는 대상 프로그램을 의심하고, "이미지가 깨졌다"를
"화면에서 못 찾았다"로 말하면 이미지를 다시 찍고 임계값을 낮추며 시간을 쓴다.
둘 다 고쳐야 할 곳이 완전히 다르다.

여기 있는 시험들은 전부 "실패했을 때 **사용자에게 말하는가**"만 본다.
"""
import base64

import macro_core
from macro_core import MacroEngine


class _Boom:
    """무엇을 시켜도 실패하는 가짜 입력 장치."""

    def __getattr__(self, name):
        if name.startswith("_"):
            raise AttributeError(name)

        def explode(*args, **kwargs):
            raise ValueError(f"Key 'zzz' is not mapped to any known key. ({name})")
        return explode


def _engine():
    notices = []
    engine = MacroEngine(update_status_callback=notices.append)
    engine.is_running = True
    engine.use_antiban = False
    engine._sleep_with_check = lambda *a, **k: None
    return engine, notices


def _run_with_broken_keyboard(action):
    engine, notices = _engine()
    saved = macro_core.keyboard
    macro_core.keyboard = _Boom()
    try:
        engine._execute_single_action(action)
    finally:
        macro_core.keyboard = saved
    return notices


# ── A. 키 입력 ────────────────────────────────────────────────────────────────

def test_키를_못_보내면_사용자에게_알린다():
    """예전에는 `except: pass`였다. 키가 하나도 안 눌렸는데 매크로는 성공한 척 넘어갔다."""
    notices = _run_with_broken_keyboard({"type": "key_down", "key": "enter"})
    assert notices, "키 입력이 전체 실패했는데 아무 말이 없다"
    assert any("키" in n for n in notices), notices


def test_키_실패를_알려도_매크로가_죽지_않는다():
    """알리자고 예외를 밖으로 내보내면 매크로 전체가 멈춘다. 알리되 계속 가야 한다."""
    engine, notices = _engine()
    saved = macro_core.keyboard
    macro_core.keyboard = _Boom()
    try:
        engine._execute_single_action({"type": "key_down", "key": "enter"})
    finally:
        macro_core.keyboard = saved
    assert engine.is_running is True, "키 하나 실패로 실행이 정지했다"


def test_같은_키가_계속_실패해도_알림이_도배되지_않는다():
    """반복 50회짜리 액션이 실패하면 알림도 50개가 된다 - 화면이 쓸모없어진다."""
    notices = _run_with_broken_keyboard(
        {"type": "key_down", "key": "enter", "loop_mode": "count", "loop_count": 20})
    assert 1 <= len(notices) <= 3, f"알림이 {len(notices)}개나 쌓였다: {notices[:5]}"


# ── B. 조건 이미지 ────────────────────────────────────────────────────────────

def _find_with_images(images):
    """이미지 목록으로 찾아클릭을 돌리고 (찾은 것, 진단, 알림)을 돌려준다.

    화면은 진짜로 캡처하지 않는다 - 흰 이미지를 돌려주는 가짜를 끼운다."""
    from PIL import Image
    engine, notices = _engine()
    engine._grab_screen = lambda: (Image.new("RGB", (200, 150), (255, 255, 255)), 0, 0)
    action = {"name": "로그인버튼", "target_type": "image", "images": images,
              "threshold": 0.8}
    matches = engine._find_all_matches(action)
    return matches, getattr(engine, "_last_find_diag", {}), notices


def test_이미지를_한장도_못_읽으면_화면탓을_하지_않는다():
    """이게 핵심이다. 예전에는 '최고 탐지 유사도 0.0%'만 보여줬고, 사용자는 임계값을
    낮추거나 이미지를 다시 찍었다 - 둘 다 소용없는 일이다."""
    _, diag, notices = _find_with_images(["!!망가진데이터!!", "@@이것도@@"])
    joined = " ".join(f"{k} {v}" for k, v in diag.items())
    assert "읽지 못했습니다" in joined, f"원인을 안 알려준다: {diag}"
    assert "유사도" not in joined, f"화면 탓하는 진단이 그대로 남아있다: {diag}"
    assert notices, "읽기 실패를 알림 없이 넘어갔다"


def test_일부만_못_읽으면_몇_장인지_알려준다():
    good = base64.b64encode(_tiny_png()).decode()
    _, diag, _ = _find_with_images([good, "!!망가진데이터!!"])
    assert "읽지 못한 이미지" in diag, diag
    assert "1장" in diag["읽지 못한 이미지"], diag


def test_이미지가_멀쩡하면_평소_진단이_그대로_나온다():
    """경고를 넣느라 정상일 때의 진단(얼마나 가까웠는지)을 망가뜨리면 안 된다."""
    good = base64.b64encode(_tiny_png()).decode()
    _, diag, _ = _find_with_images([good])
    assert "최고 탐지 유사도" in diag, diag
    assert "읽지 못한 이미지" not in diag, diag


def _tiny_png():
    """읽히는 "멀쩡한" 조건 이미지 한 장.

    **무늬가 있어야 한다.** 예전에는 단색 8x8이었는데, 완전한 단색 템플릿은 화면
    아무 데에나 맞아버려서 이제 엔진이 못 쓰는 이미지로 거른다
    (macro_core.FLAT_TEMPLATE_STD). 실제로 사용자가 오리는 UI 조각은 글자나 테두리가
    들어가 무늬가 있으므로, 견본도 그쪽에 맞춘다 - 안 그러면 "멀쩡한 이미지"를
    시험한다면서 실제로는 못 쓰는 이미지를 시험하게 된다."""
    from PIL import Image
    import io as _io
    img = Image.new("RGB", (8, 8), (10, 20, 30))
    for i in range(8):                       # 대각선 한 줄이면 무늬로 충분하다
        img.putpixel((i, i), (240, 200, 60))
    buf = _io.BytesIO()
    img.save(buf, format="PNG")
    return buf.getvalue()


# ── C. 절대 맞을 수 없는 조건 ─────────────────────────────────────────────────

def test_찾을것이_없는_조건을_검사가_잡아낸다():
    """AI가 만든 매크로가 validate를 통과하고 나서 영원히 안 맞는 일을 막는다."""
    import script_format
    state = {"actions": {}, "action_order": [], "cycles": [], "global_sequence": [],
             "conditions": [{"name": "빈이미지", "cond_type": "image", "images": []},
                            {"name": "빈글자", "cond_type": "text", "texts": []}]}
    warnings = " / ".join(script_format.check_state(state))
    assert "빈이미지" in warnings and "찾을 이미지가 하나도 없습니다" in warnings, warnings
    assert "빈글자" in warnings and "찾을 텍스트가 하나도 없습니다" in warnings, warnings


def test_멀쩡한_조건은_경고하지_않는다():
    import script_format
    state = {"actions": {}, "action_order": [], "cycles": [], "global_sequence": [],
             "conditions": [{"name": "정상이미지", "cond_type": "image", "images": ["abc"]},
                            {"name": "정상글자", "cond_type": "text", "texts": ["확인"]},
                            {"name": "옛형식", "cond_type": "image", "image_b64": "abc"}]}
    for warning in script_format.check_state(state):
        assert "하나도 없습니다" not in warning, warning
