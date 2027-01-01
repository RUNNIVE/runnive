# SPDX-FileCopyrightText: 2026 ORNel
# SPDX-License-Identifier: GPL-3.0-only
"""유사도 임계값이 범위를 벗어나면 조건이 **조용히 거짓말을 한다**.

실측으로 확인한 것:
  - 0 이하: 화면에 없는 그림도 "찾았다"고 한다(모든 점수가 임계값 이상이라서).
    "버튼이 뜨면 누르기" 트리거가 버튼 없이도 매번 즉시 발동한다.
  - 1 초과: 화면에 **분명히 있는** 그림도 못 찾는다(유사도 최대가 1.0이라서).
    매크로가 영원히 기다린다.

어느 쪽도 화면에 표시가 없다. 사용자는 이미지를 다시 찍고 각도를 바꿔가며 시간을 쓰는데
정작 원인은 숫자 한 칸이다.

화면 입력칸은 0.1~1.0으로 막지만 스크립트(.ams)·AI 에이전트·예전 파일은 그 칸을 거치지
않는다. 그래서 서버(저장할 때)와 엔진(쓸 때) 양쪽에서 막는다.
"""
import base64
import io as _io
import os
import random
import tempfile

os.environ.setdefault("ORNEL_DATA_DIR", os.path.join(tempfile.gettempdir(), "ornel_tests"))

import backend.server as server
from macro_core import MacroEngine


def test_엔진이_쓰는_임계값을_범위_안으로_되돌린다():
    clamp = MacroEngine._usable_threshold
    assert clamp(0.0) == 0.1, "0이면 없는 이미지도 찾았다고 한다"
    assert clamp(-5) == 0.1
    assert clamp(1.5) == 0.999, "1을 넘으면 있는 이미지도 못 찾는다"
    assert clamp(99) == 0.999
    assert clamp(0.5) == 0.5, "제대로 된 값은 그대로 둬야 한다"
    assert clamp(0.1) == 0.1
    # 화면에서 고를 수 있는 최대값 100%(=1.0)로 둬도 자기 자신은 찾아야 한다.
    # OpenCV 유사도는 float32라 똑같은 그림도 0.99999976이 나온다(실측).
    assert clamp(1.0) == 0.999, "100%로 두면 픽셀까지 같은 이미지도 못 찾게 된다"


def test_숫자가_아니면_기본값으로():
    clamp = MacroEngine._usable_threshold
    for bad in (None, "", "높게", [], {}):
        assert clamp(bad) == 0.8, bad
    assert clamp(float("nan")) == 0.8, "NaN은 어떤 비교와도 거짓이라 조건이 영영 안 걸린다"


def test_글자로_적힌_숫자도_받아준다():
    """스크립트와 에이전트 payload는 손으로 적는다."""
    assert MacroEngine._usable_threshold("0.65") == 0.65


def test_서버도_저장할_때_확인한다():
    assert server._threshold_or_default(0.0) == 0.1
    # 저장은 1.0까지 그대로 둔다 - 화면에 사용자가 고른 값이 보여야 한다.
    # 느슨하게 보는 것은 견줄 때뿐이다(MacroEngine._usable_threshold).
    assert server._threshold_or_default(3) == 1.0
    assert server._threshold_or_default(0.7) == 0.7
    assert server._threshold_or_default("이상한값") == 0.8


def _noise(size, seed):
    rng = random.Random(seed)
    img = __import__("PIL.Image", fromlist=["Image"]).new("RGB", size)
    img.putdata([(rng.randrange(256), rng.randrange(256), rng.randrange(256))
                 for _ in range(size[0] * size[1])])
    return img


def _b64(img):
    buf = _io.BytesIO()
    img.save(buf, format="PNG")
    return base64.b64encode(buf.getvalue()).decode()


def test_임계값이_너무_높아도_있는_그림은_찾는다():
    """여기가 가장 확실한 증거다 - 화면에서 직접 오려낸 그림이라 반드시 있다.
    고치기 전에는 1을 넘는 값에서 이것도 못 찾았다."""
    screen = _noise((300, 200), seed=11)
    present = _b64(screen.crop((50, 50, 90, 90)))
    engine = MacroEngine(update_status_callback=lambda m: None)
    for thr in (1.0, 1.5, 99, "999"):
        got = engine._evaluate_single_condition(
            {"cond_type": "image", "images": [present], "threshold": thr}, screen, "")
        assert got is True, f"임계값 {thr!r}에서 화면에 있는 이미지를 찾지 못했다"


def test_제대로_된_임계값은_그대로_판단한다():
    """되돌리기가 정상 동작까지 바꾸면 안 된다."""
    screen = _noise((300, 200), seed=11)
    present = _b64(screen.crop((50, 50, 90, 90)))
    absent = _b64(_noise((40, 40), seed=99))
    engine = MacroEngine(update_status_callback=lambda m: None)
    assert engine._evaluate_single_condition(
        {"cond_type": "image", "images": [present], "threshold": 0.9}, screen, "") is True
    assert engine._evaluate_single_condition(
        {"cond_type": "image", "images": [absent], "threshold": 0.9}, screen, "") is False


def test_찾아_클릭도_같은_확인을_거친다():
    """조건만 고치고 '화면 인식 클릭'을 두면 같은 고장이 그쪽에 남는다."""
    import ast
    import inspect
    import textwrap
    src = textwrap.dedent(inspect.getsource(MacroEngine._find_all_matches))
    tree = ast.parse(src)
    names = [n.func.attr for n in ast.walk(tree)
             if isinstance(n, ast.Call) and isinstance(n.func, ast.Attribute)]
    assert "_usable_threshold" in names, "화면 인식 클릭이 임계값을 확인하지 않습니다."


# ── 반복 화면 인식 클릭의 시간·간격 ────────────────────────────────────────────────

def test_반복_시간이_0이면_기본값으로_되돌린다():
    """'지정 시간 동안 반복 클릭'을 0초로 두면 **한 번도 안 돌고** 끝난다(실측).
    화면에는 액션이 그대로 있어서 "왜 이것만 안 되지"로만 보인다."""
    pos = MacroEngine._positive_or_default
    assert pos(0, 10.0) == 10.0
    assert pos(-5, 10.0) == 10.0
    assert pos(None, 10.0) == 10.0
    assert pos("이상한값", 10.0) == 10.0
    assert pos(float("nan"), 10.0) == 10.0
    assert pos(float("inf"), 10.0) == 10.0
    assert pos(float("-inf"), 10.0) == 10.0
    assert pos(10 ** 10000, 10.0) == 10.0
    assert pos(True, 10.0) == 10.0
    assert pos(3.5, 10.0) == 3.5, "제대로 된 값은 그대로 둬야 한다"
    assert pos("2.5", 10.0) == 2.5, "스크립트는 손으로 적어서 텍스트로 올 수 있다"


def test_스캔_간격이_0이면_쉬지_않고_돈다():
    """간격 0은 CPU를 태우고, 찾으면 클릭까지 하므로 같은 자리를 초당 수십 번 누른다.
    실측: 기본 0.3초면 10초에 33회, 0이면 159회."""
    assert MacroEngine._positive_or_default(0, 0.3) == 0.3
    assert MacroEngine._positive_or_default(-1, 0.3) == 0.3
    assert MacroEngine._positive_or_default(0.05, 0.3) == 0.05


def test_반복_시간이_0이어도_스캔을_돈다():
    """숫자만 보지 말고 실제로 돌려본다 - 고치기 전에는 0회였다."""
    import base64
    import io as _io
    import random as _random
    from PIL import Image

    rng = _random.Random(3)
    screen = Image.new("RGB", (400, 300))
    screen.putdata([(rng.randrange(256),) * 3 for _ in range(400 * 300)])
    buf = _io.BytesIO()
    screen.crop((50, 50, 90, 90)).save(buf, format="PNG")
    needle = base64.b64encode(buf.getvalue()).decode()

    def run(duration):
        engine = MacroEngine(update_status_callback=lambda m: None)
        engine.is_running = True
        engine.use_antiban = False
        engine._grab_screen = lambda: (screen, 0, 0)
        engine._sleep_with_check = lambda *a, **k: None
        engine._check_global_duration = lambda: None
        scans = []
        engine._find_click_do_clicks = lambda a, b: scans.append(1)
        ticks = iter([i * 0.5 for i in range(80)])
        engine._now = lambda: next(ticks, 9999.0)
        action = {"type": "find_click", "target_type": "image", "images": [needle],
                  "threshold": 0.9, "repeat_mode": "duration", "scan_interval": 0.3,
                  "loop_mode": "once", "repeat_duration": duration}
        engine._execute_single_action(action)
        return len(scans)

    assert run(0.0) > 0, "0초로 두면 한 번도 안 돈다"
    assert run(-5.0) > 0, "음수도 마찬가지다"
    assert run(10.0) > 0
