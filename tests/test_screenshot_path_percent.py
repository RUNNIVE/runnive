# SPDX-FileCopyrightText: 2026 ORNel
# SPDX-License-Identifier: GPL-3.0-only
r"""화면 저장 경로의 %가 **무엇으로 바뀌었는지 보이는가**.

이 액션의 경로에는 두 가지를 쓸 수 있다 - 환경변수(`%TEMP%`)와 시각 형식(`%Y-%m-%d`).
환경변수를 먼저 펼쳐 `%TEMP%`가 시각으로 잘못 읽히는 것은 막았다. 그런데 **애매함이
남는다**: 남은 `%d`가 "날짜"인지 그냥 이름의 일부인지는 알 방법이 없다. 둘 다 맞는
해석이다.

그래서 `C:\d%data\`가 조용히 `C:\d20ata\`가 된다(실측). 오류가 아니라서 아무도
안 걸러낸다. 사용자는 **자기가 만든 적 없는 폴더에** 증거 그림이 쌓이고 나중에 못
찾는다 - 이 액션의 결과물은 "나중에 확인하려고" 남기는 것이라 더 나쁘다.

고르는 일을 대신해 줄 수는 없으니 바뀐 것을 보이게 한다. 글자 그대로의 %는 `%%`.
"""
import os
import shutil
import tempfile

from macro_core import MacroEngine


def _찍는다(경로, **kw):
    e = MacroEngine()
    말 = []
    e.update_status = lambda m: 말.append(str(m))
    e.is_running = True
    e.variables = {}
    액션 = {"type": "screenshot", "name": "저장시험", "area": "screen", "path": 경로}
    액션.update(kw)
    e._save_screenshot(액션)
    return e, 말


def test_퍼센트가_바뀌면_바뀐_경로를_통째로_보여준다():
    바탕 = tempfile.mkdtemp(prefix="ornel_t_")
    try:
        _, 말 = _찍는다(os.path.join(바탕, "d%data", "이미지.png"))
        안내 = [m for m in 말 if "저장했습니다" in m]
        assert 안내, 말
        저장_경로_안내 = 안내[0].split(" (적으신 ", 1)[0]
        assert "d%data" not in 저장_경로_안내, (
            "변경된 경로를 표시하지 않습니다: %s" % 안내[0])
        assert "d%data" in 안내[0], (
            "적은 것이 무엇이었는지 표시하지 않습니다 - 비교할 수가 없습니다: %s" % 안내[0])
    finally:
        shutil.rmtree(바탕, ignore_errors=True)


def test_안_바뀌었으면_예전처럼_파일_이름만():
    """평범한 경로에까지 긴 안내가 붙으면 실행 로그가 경로로 덮인다."""
    바탕 = tempfile.mkdtemp(prefix="ornel_t_")
    try:
        _, 말 = _찍는다(os.path.join(바탕, "평범.png"))
        안내 = [m for m in 말 if "저장했습니다" in m][0]
        assert 안내.endswith("평범.png"), 안내
        assert "%" not in 안내, 안내
    finally:
        shutil.rmtree(바탕, ignore_errors=True)


def test_시각_형식은_여전히_풀린다():
    """증거 그림은 매번 이름이 달라야 한다 - 이 기능을 막으면 안 된다."""
    import time
    바탕 = tempfile.mkdtemp(prefix="ornel_t_")
    try:
        e, _ = _찍는다(os.path.join(바탕, "%Y-%m-%d.png"), var_name="캡처한곳")
        assert time.strftime("%Y-%m-%d") in (e.variables.get("캡처한곳") or ""), e.variables
    finally:
        shutil.rmtree(바탕, ignore_errors=True)


def test_두_개_붙인_퍼센트는_글자_그대로():
    """바뀌는 것이 싫으면 빠져나갈 길이 있어야 한다."""
    바탕 = tempfile.mkdtemp(prefix="ornel_t_")
    try:
        e, _ = _찍는다(os.path.join(바탕, "50%%할인", "이미지.png"), var_name="캡처한곳")
        assert os.path.isdir(os.path.join(바탕, "50%할인")), os.listdir(바탕)
    finally:
        shutil.rmtree(바탕, ignore_errors=True)


def test_환경변수는_시각으로_안_읽힌다():
    """%TEMP%가 시각 형식으로 읽히면 오류가 나거나 엉뚱한 폴더가 된다."""
    바탕 = tempfile.mkdtemp(prefix="ornel_t_")
    os.environ["ORNEL시험폴더_TEST"] = 바탕
    try:
        e, _ = _찍는다(os.path.join("%ORNEL시험폴더_TEST%", "환경.png"), var_name="캡처한곳")
        assert os.path.exists(os.path.join(바탕, "환경.png")), os.listdir(바탕)
    finally:
        os.environ.pop("ORNEL시험폴더_TEST", None)
        shutil.rmtree(바탕, ignore_errors=True)
