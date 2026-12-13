# SPDX-FileCopyrightText: 2026 ORNel
# SPDX-License-Identifier: GPL-3.0-only
"""처음 쓰는 사람 시험 19차 a(2026-11-23) - 웹페이지의 큰 제목을 읽어 알리기.

- 기다려도 안 나타나면 '하나도 없음'인지 '있는데 안 보임'인지 말한다(example.com에서 제목이 아예 없어졌는데 내 설정
  탓인지 리허설 브라우저 탓인지 몰랐다).
- 글자 읽기가 실패한 채 계속 가면 결과 변수를 **비운다** - 어제 값이 남아 실패한 날에도 "오늘 제목: (어제 것)"으로 알렸다.
실제 브라우저·인터넷은 쓰지 않는다(가짜 locator·브라우저 연결).
"""
import os
import sys

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "tests"))

from test_managed_browser import _LateLocator, _runner  # noqa: E402
import macro_core  # noqa: E402
from macro_core import MacroEngine, MacroTriggerException  # noqa: E402


def test_안_나타나면_하나도_없는지_말한다():
    runner, *_ = _runner(_LateLocator(10 ** 6, count=0))
    with pytest.raises(TimeoutError) as caught:
        runner.run(op="read", target_kind="role", target_role="heading", target_value="Example Domain", timeout=0.6)
    assert "지금 페이지에 그런 것이 하나도 없습니다" in str(caught.value)
    runner.close()


def test_있는데_안_보이면_그렇게_말한다():
    runner, *_ = _runner(_LateLocator(10 ** 6, count=2))
    with pytest.raises(TimeoutError) as caught:
        runner.run(op="click", target_kind="text", target_value="전송", timeout=0.6)
    assert "페이지에 2개 있지만 보이지 않습니다" in str(caught.value)
    runner.close()


def _engine():
    engine = MacroEngine()
    engine.update_status = lambda *_a, **_k: None
    engine.run_issues = engine._new_run_issues()
    engine.is_running = True
    engine.dry_run = False
    engine._log_and_notify = lambda *a, **k: None
    return engine


def test_읽기가_실패한_채_계속_가면_변수를_비운다():
    engine = _engine()
    engine.variables["제목"] = "어제 제목"
    action = {"type": "browser", "op": "read", "var_name": "제목", "name": "제목 읽기", "on_error": "continue"}
    engine._browser_failed(action, "제목 읽기", "read", TimeoutError("'제목'이(가) 10초 안에 나타나지 않았습니다."))
    assert engine.variables["제목"] == "", "실패했는데 어제 값이 남았다"
    failures = engine.run_issues.get("failures") if isinstance(engine.run_issues, dict) else None
    text = str(failures or engine.run_issues)
    assert "변수 '제목'은(는) 비웠습니다" in text, text


def test_실패하면_정지면_변수는_그대로():
    engine = _engine()
    engine.variables["제목"] = "어제 제목"
    action = {"type": "browser", "op": "read", "var_name": "제목", "name": "제목 읽기", "on_error": "stop"}
    with pytest.raises(MacroTriggerException):
        engine._browser_failed(action, "제목 읽기", "read", TimeoutError("못 찾음"))
    assert engine.variables["제목"] == "어제 제목"


def test_있나_확인은_실패해도_변수를_건드리지_않는다():
    """비우면 0처럼 읽혀 로그인 화면이 '없음' 갈래로 갈 수 있다 - 글자를 돌려주는 동작만 비운다."""
    engine = _engine()
    engine.variables["있음"] = 1
    action = {"type": "browser", "op": "exists", "var_name": "있음", "name": "있나", "on_error": "continue"}
    engine._browser_failed(action, "있나", "exists", TimeoutError("못 확인"))
    assert engine.variables["있음"] == 1


def test_값을_돌려주지_않는_동작은_변수를_건드리지_않는다():
    engine = _engine()
    engine.variables["결과"] = "그대로"
    action = {"type": "browser", "op": "click", "var_name": "결과", "name": "누르기", "on_error": "continue"}
    engine._browser_failed(action, "누르기", "click", TimeoutError("못 찾음"))
    assert engine.variables["결과"] == "그대로"
