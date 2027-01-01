# SPDX-FileCopyrightText: 2026 ORNel
# SPDX-License-Identifier: GPL-3.0-only
"""관리형 브라우저는 사용자 입력 대신 의미 기반 대상을 조작한다."""

import os
import tempfile

from backend.managed_browser import ManagedBrowserRunner


class _Locator:
    def __init__(self, count=1, value="완료"):
        self.n = count
        self.value = value
        self.calls = []

    def wait_for(self, **kwargs):
        self.calls.append(("wait_for", kwargs))

    def count(self):
        return self.n

    def filter(self, **_kwargs):
        return self

    @property
    def first(self):
        return self

    def click(self, **kwargs):
        self.calls.append(("click", kwargs))

    def fill(self, value, **kwargs):
        self.calls.append(("fill", value, kwargs))

    def is_visible(self):
        return True

    def is_editable(self):
        return True

    def evaluate(self, script):
        self.calls.append(("evaluate", script))
        return self.value


class _Page:
    def __init__(self, locator):
        self.locator = locator
        self.lookups = []
        self.url = "about:blank"

    def get_by_role(self, role, **kwargs):
        self.lookups.append(("role", role, kwargs))
        return self.locator

    def get_by_text(self, value, **kwargs):
        self.lookups.append(("text", value, kwargs))
        return self.locator

    def get_by_placeholder(self, value, **kwargs):
        self.lookups.append(("placeholder", value, kwargs))
        return self.locator

    def goto(self, url, **kwargs):
        self.url = url


class _Context:
    def __init__(self, page):
        self.pages = [page]
        self.closed = False

    def close(self):
        self.closed = True


class _Playwright:
    def __init__(self, context):
        self.context = context
        self.chromium = self
        self.stopped = False

    def launch_persistent_context(self, profile_dir, **kwargs):
        assert profile_dir.endswith("browser_profile")
        assert kwargs["headless"] is False
        assert kwargs["channel"] == "msedge"
        assert kwargs["accept_downloads"] is True     # 파일 받기를 허락한다(4차 점검 A9)
        return self.context

    def stop(self):
        self.stopped = True


def _runner(locator):
    page = _Page(locator)
    context = _Context(page)
    driver = _Playwright(context)
    runner = ManagedBrowserRunner(
        profile_dir=os.path.join(os.environ.get("ORNEL_DATA_DIR") or tempfile.gettempdir(), "browser_profile"),
        playwright_factory=lambda: driver)
    return runner, page, context, driver


def test_역할과_이름으로_대상을_누르고_브라우저를_닫는다():
    locator = _Locator()
    runner, page, context, driver = _runner(locator)
    assert runner.run(op="click", target_kind="role", target_role="button",
                      target_value="검색", timeout=3) == (True, None)
    assert page.lookups == [("role", "button", {"name": "검색", "exact": True})]
    assert any(call[0] == "click" for call in locator.calls)
    runner.close()
    assert context.closed and driver.stopped


def test_대상이_여러_개면_하나를_임의로_누르지_않는다():
    locator = _Locator(count=2)
    runner, _page, _context, _driver = _runner(locator)
    try:
        runner.run(op="click", target_kind="role", target_role="button",
                   target_value="확인", timeout=3)
    except LookupError as exc:
        assert "여러" in str(exc), exc
    else:
        raise AssertionError("두 버튼 중 하나가 눌렸습니다")
    assert not any(call[0] == "click" for call in locator.calls)
    runner.close()


def test_없는_대상을_확인하면_실패가_아닌_영을_돌린다():
    runner, _page, _context, _driver = _runner(_Locator(count=0))
    assert runner.run(op="exists", target_kind="text", target_value="없음") == (True, 0.0)
    runner.close()


def test_대상_대기_중_정지하면_클릭하지_않는다():
    running = {"yes": True}

    class StoppingLocator(_Locator):
        def wait_for(self, **kwargs):
            super().wait_for(**kwargs)
            running["yes"] = False

    locator = StoppingLocator()
    runner, _page, _context, _driver = _runner(locator)
    try:
        runner.run(op="click", target_kind="text", target_value="전송",
                   should_continue=lambda: running["yes"])
    except RuntimeError as exc:
        assert "정지" in str(exc), exc
    else:
        raise AssertionError("정지 후 전송 버튼을 눌렀습니다")
    assert not any(call[0] == "click" for call in locator.calls)
    runner.close()


def test_헤드리스_검증은_사용자_화면에_창을_열지_않는다():
    locator = _Locator()
    page = _Page(locator)
    driver = _Playwright(_Context(page))
    seen = []
    driver.launch_persistent_context = lambda _profile, **kwargs: (
        seen.append(kwargs) or driver.context)
    runner = ManagedBrowserRunner(
        profile_dir=os.path.join(os.environ.get("ORNEL_DATA_DIR") or tempfile.gettempdir(), "browser_profile"),
        playwright_factory=lambda: driver, headless=True)
    runner.run(op="exists", target_kind="text", target_value="완료")
    assert seen[0]["headless"] is True
    runner.close()


def test_보이지만_아직_비활성인_버튼은_제한시간_안에서_기다린다():
    class LateButton(_Locator):
        ready = False
        clicked = False

        def click(self, **kwargs):
            if kwargs.get("trial"):
                if kwargs["timeout"] < 2000:
                    raise TimeoutError("아직 비활성")
                self.ready = True
                return
            if not self.ready:
                raise TimeoutError("아직 비활성")
            self.clicked = True

    button = LateButton()
    runner, _page, _context, _driver = _runner(button)
    assert runner.run(op="click", target_kind="role", target_role="button",
                      target_value="확인", timeout=3) == (True, None)
    assert button.clicked
    runner.close()


def test_관리형_브라우저_관찰은_구조화된_화면_상태를_돌린다():
    runner, page, _context, _driver = _runner(_Locator())
    observed = []

    def evaluate(script, limits):
        observed.append((script, limits))
        return {
            "url": "https://example.test/", "title": "작업", "text": "준비됨",
            "elements": [{"role": "button", "name": "시작", "enabled": True,
                          "visible": True}],
        }

    page.evaluate = evaluate
    result = runner.observe(max_chars=1200, max_elements=12)
    assert result["elements"][0]["name"] == "시작"
    assert observed[0][1] == {"maxChars": 1200, "maxElements": 12}
    assert "password" in observed[0][0]
    runner.close()


# ── 대상 대기: 실제 실행과 리허설이 같은 규칙(_wait_visible·_find_one)을 쓴다 ─────────────────

class _LateLocator(_Locator):
    """처음 몇 번은 아직 안 보인다(Playwright처럼 TimeoutError) - 늦게 뜨는 페이지."""

    def __init__(self, late_calls, **kw):
        super().__init__(**kw)
        self.late_calls = late_calls
        self.editable = True

    def wait_for(self, **kwargs):
        super().wait_for(**kwargs)
        if self.late_calls > 0:
            self.late_calls -= 1
            raise TimeoutError("Timeout 250ms exceeded.")

    def is_editable(self):
        return self.editable


def test_늦게_뜨는_대상은_제한_시간_안에서_나눠_기다린다():
    locator = _LateLocator(3)
    runner, _page, _context, _driver = _runner(locator)
    assert runner.run(op="click", target_kind="text", target_value="전송", timeout=5) == (True, None)
    waits = [c[1]["timeout"] for c in locator.calls if c[0] == "wait_for"]
    assert len(waits) == 4 and max(waits) <= ManagedBrowserRunner.WAIT_SLICE_MS
    runner.close()


def test_끝까지_안_뜨면_쉬운_말로_시간_초과():
    import pytest
    runner, _page, _context, _driver = _runner(_LateLocator(10 ** 6))
    with pytest.raises(TimeoutError) as caught:
        runner.run(op="click", target_kind="text", target_value="전송", timeout=0.6)
    assert "'전송'이(가) 0.6초 안에 나타나지 않았습니다" in str(caught.value)
    runner.close()


def test_기다리는_중_정지하면_바로_끝난다():
    import time
    import pytest
    running = {"yes": True}
    locator = _LateLocator(10 ** 6)
    runner, _page, _context, _driver = _runner(locator)
    started = time.monotonic()
    original = locator.wait_for

    def stop_after_two(**kw):
        if len([c for c in locator.calls if c[0] == "wait_for"]) >= 2:
            running["yes"] = False
        original(**kw)
    locator.wait_for = stop_after_two
    with pytest.raises(RuntimeError):
        runner.preview(op="click", target_kind="text", target_value="전송", timeout=30,
                       should_continue=lambda: running["yes"])
    assert time.monotonic() - started < 2, "정지했는데 제한 시간(30초)까지 대기했습니다"
    runner.close()


def test_리허설_미리보기는_같은_대기를_쓰고_누르거나_입력하지_않는다():
    locator = _LateLocator(2)
    runner, _page, _context, _driver = _runner(locator)
    assert runner.preview(op="click", target_kind="text", target_value="전송", timeout=5) is locator
    clicks = [c for c in locator.calls if c[0] == "click"]
    assert clicks and all(c[1].get("trial") for c in clicks), "리허설이 실제로 눌렀습니다"
    assert runner.preview(op="fill", target_kind="text", target_value="검색어", timeout=5) is locator
    assert not any(c[0] == "fill" for c in locator.calls), "리허설이 실제로 입력했습니다"
    locator.editable = False
    import pytest
    with pytest.raises(LookupError):
        runner.preview(op="fill", target_kind="text", target_value="검색어", timeout=5)
    runner.close()


class _DisabledLocator(_Locator):
    """보이지만 아직 누를 수 없다 - trial 클릭이 Playwright처럼 시간 초과로 끝난다."""

    def __init__(self, ready_after):
        super().__init__()
        self.ready_after = ready_after

    def click(self, **kwargs):
        super().click(**kwargs)
        if kwargs.get("trial") and self.ready_after > 0:
            self.ready_after -= 1
            raise TimeoutError("Timeout 250ms exceeded.")


def test_리허설은_누를_수_있게_될_때까지도_나눠_기다린다():
    locator = _DisabledLocator(3)
    runner, _page, _context, _driver = _runner(locator)
    assert runner.preview(op="click", target_kind="text", target_value="전송", timeout=5) is locator
    trials = [c[1] for c in locator.calls if c[0] == "click"]
    assert len(trials) == 4 and all(t.get("trial") for t in trials), "리허설이 실제로 눌렀습니다"
    assert max(t["timeout"] for t in trials) <= ManagedBrowserRunner.WAIT_SLICE_MS
    runner.close()


def test_누를_수_없는_버튼을_기다리다_정지하면_바로_끝난다():
    """한 번에 기다리면 정지 뒤에도 일꾼이 제한 시간 내내 묶여 다음 리허설이 늦게 시작했다(29.5초)."""
    import time
    import pytest
    running = {"yes": True}
    locator = _DisabledLocator(10 ** 6)
    original = locator.click

    def stop_after_two(**kw):
        if len([c for c in locator.calls if c[0] == "click"]) >= 2:
            running["yes"] = False
        original(**kw)
    locator.click = stop_after_two
    runner, _page, _context, _driver = _runner(locator)
    started = time.monotonic()
    with pytest.raises(RuntimeError):
        runner.preview(op="click", target_kind="text", target_value="전송", timeout=30,
                       should_continue=lambda: running["yes"])
    assert time.monotonic() - started < 2
    runner.close()



def test_이름표_없는_칸은_안내_글로_찾아_정확히_일치할_때만_채운다():
    locator = _Locator()
    runner, page, _context, _driver = _runner(locator)
    assert runner.run(op="fill", target_kind="placeholder", target_value="검색어를 입력하세요",
                      value="값", timeout=3) == (True, None)
    assert page.lookups == [("placeholder", "검색어를 입력하세요", {"exact": True})]
    assert ("fill", "값", {"timeout": 3000}) in [c[:2] + (c[2],) for c in locator.calls if c[0] == "fill"]
    runner.close()


def test_안내_글_대상은_ams로_저장하고_다시_읽어도_같다():
    import script_format
    action = {"type": "browser", "backend": "managed", "op": "fill", "target_kind": "placeholder",
              "target_value": "검색어를 입력하세요", "value": "${검색어}", "on_error": "stop", "name": "칸 채우기"}
    data = {"actions": {"a1": dict(action, id="a1", coords=[])}, "action_order": ["a1"],
            "cycles": [{"name": "검색", "actions": [{"action_id": "a1"}]}], "conditions": [], "variables": {},
            "inputs": [{"name": "검색어", "type": "text", "required": True}], "global_sequence": [{"type": "cycle", "cycle_index": 0}]}
    text = script_format.generate_script(data, include_preserve=False)
    assert 'by=placeholder target="검색어를 입력하세요"' in text
    back = script_format.parse_script(text)
    (got,) = [a for a in back["actions"].values() if a.get("type") == "browser"]
    assert (got["target_kind"], got["target_value"]) == ("placeholder", "검색어를 입력하세요")
