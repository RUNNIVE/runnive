# SPDX-FileCopyrightText: 2026 ORNel
# SPDX-License-Identifier: GPL-3.0-only
"""바쁜 PC에서도 관리형 Edge의 웹 클릭이 단계의 제한 시간을 따른다 - 그리고 한 번만 누른다(2026-11-07).

'눌러도 되는가' 확인(trial)을 지난 단추도 실제 누르기에서 Playwright가 '보임·활성·멈춤'을 다시 기다린다. 예전엔
그 기다림이 1초로 묶여, 화면 그리기가 늦은 PC에서 단계의 제한 시간(예: 20초)과 상관없이 'Timeout 1000ms exceeded'로
실패했다 - 전체 시험 중 tests/test_download_wait.py가 가끔 실패해 찾았다(같은 시험 넷을 함께 돌리면 셋 실패).
시간 초과 뒤 다시 누르게 고쳐 보니 받기 단추가 **두 번** 눌려 '보고서 (2).csv'가 생겼다 - Playwright는 누른 뒤에도
기다리다 시간 초과를 낸다. 그래서 확인을 지난 단추는 다시 기다리지 않고(force) 한 번 누른다.
"""
import os
import tempfile

import pytest

from backend.managed_browser import ManagedBrowserRunner


class _BusyButton:
    """확인은 통과하지만 실제 누르기는 처음 몇 번 Playwright처럼 시간 초과로 끝난다."""

    def __init__(self, busy_tries):
        self.busy_tries = busy_tries
        self.calls = []

    def wait_for(self, **kwargs):
        pass

    def count(self):
        return 1

    def filter(self, **_kwargs):
        return self

    first = property(lambda self: self)

    def is_visible(self):
        return True

    def click(self, **kwargs):
        self.calls.append(kwargs)
        if kwargs.get("trial"):
            return
        if self.busy_tries > 0:
            self.busy_tries -= 1
            raise TimeoutError("Locator.click: Timeout 1000ms exceeded.")


class _Page:
    url = "about:blank"

    def __init__(self, locator):
        self.locator = locator

    def get_by_text(self, value, **kwargs):
        return self.locator

    def wait_for_timeout(self, ms):
        pass


class _Context:
    def __init__(self, page):
        self.pages = [page]

    def on(self, *a, **k):
        pass

    def close(self):
        pass


class _Driver:
    def __init__(self, context):
        self.context = context
        self.chromium = self

    def launch_persistent_context(self, *a, **k):
        return self.context

    def start(self):
        return self

    def stop(self):
        pass


def _runner(locator):
    driver = _Driver(_Context(_Page(locator)))
    return ManagedBrowserRunner(
        profile_dir=os.path.join(os.environ.get("ORNEL_DATA_DIR") or tempfile.gettempdir(), "browser_profile_busy"),
        playwright_factory=lambda: driver)


def _real_clicks(button):
    return [c for c in button.calls if not c.get("trial")]


def test_확인을_지난_단추는_다시_기다리지_않고_한_번_누른다():
    button = _BusyButton(busy_tries=0)
    runner = _runner(button)
    assert runner.run(op="click", target_kind="text", target_value="download", timeout=20) == (True, None)
    trial = [c for c in button.calls if c.get("trial")]
    real = _real_clicks(button)
    assert len(trial) == 1 and trial[0]["timeout"] == 20000      # 확인은 단계의 제한 시간 동안 기다린다
    assert len(real) == 1 and real[0].get("force") is True        # 누르기는 한 번, 다시 기다리지 않는다
    assert real[0]["timeout"] == 20000                            # 1초로 묶지 않는다
    runner.close()


def test_누르기가_시간_초과로_끝나도_다시_누르지_않는다():
    """누른 뒤에 난 시간 초과일 수 있다 - 다시 누르면 같은 일을 두 번 한다."""
    button = _BusyButton(busy_tries=1)
    runner = _runner(button)
    with pytest.raises(TimeoutError):
        runner.run(op="click", target_kind="text", target_value="download", timeout=20)
    assert len(_real_clicks(button)) == 1
    runner.close()


def test_확인과_누르기_사이에_정지하면_누르지_않는다():
    button = _BusyButton(busy_tries=0)
    state = {"checks": 0}

    def keep_going():
        # 확인(trial)이 끝난 뒤의 정지 확인에서 멈춘다
        state["checks"] += 1
        return not any(c.get("trial") for c in button.calls)

    runner = _runner(button)
    with pytest.raises(RuntimeError):
        runner.run(op="click", target_kind="text", target_value="download", timeout=20, should_continue=keep_going)
    assert _real_clicks(button) == []
    runner.close()
