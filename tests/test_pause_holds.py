# SPDX-FileCopyrightText: 2026 ORNel
# SPDX-License-Identifier: GPL-3.0-only
"""라운드 7: 일시정지하면 그 자리에서 멈추고, 재개하면 남은 일을 그대로 이어 한다.

실측으로 깨진 것(2026-11-05):
  - 웹 단계(관리형·앱 안 브라우저)가 대상을 기다리는 중에 일시정지하면, 대상이 뜨는 순간 **일시정지 중인데도 눌렀다.**
    엔진이 넘기는 '계속해도 되나'가 정지만 봤다.
  - 같은 기다림에서 멈춰 있던 시간이 제한 시간을 먹어, 일시정지 중에 '나타나지 않았습니다'로 실패했다.
  - 묶은 창이 뜨기를 기다리는 중(최대 10초)·녹화 클릭 확인(최대 5초)에 일시정지했다 재개하면 남은 시간을 버리고
    바로 '창을 찾을 수 없습니다'·'안 보입니다'로 끝났다.
"""
import base64
import io
import os
import sys
import threading
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import macro_core
from macro_core import MacroEngine
from test_managed_browser import _Locator, _runner


def _engine():
    engine = MacroEngine()
    engine.update_status = lambda _m: None
    engine.is_running = True
    engine.run_issues = engine._new_run_issues()
    engine.failure_callback = lambda *_: None
    return engine


def _in_thread(fn):
    out = {}

    def body():
        try:
            out["result"] = fn()
        except Exception as exc:          # 시험이 결과로 본다
            out["error"] = exc
    thread = threading.Thread(target=body, daemon=True)
    thread.start()
    return thread, out


# ---------------------------------------------------------------- 웹 단계

class _ShowsLater(_Locator):
    """정한 시각 뒤에야 보인다. 누른 때 일시정지 중이었는지 적는다."""

    def __init__(self, engine):
        super().__init__()
        self.engine = engine
        self.at = None
        self.clicks = []

    def wait_for(self, **kwargs):
        if self.at is None or time.time() < self.at:
            time.sleep(kwargs.get("timeout", 250) / 1000)
            raise TimeoutError("Timeout")

    def click(self, **kwargs):
        if not kwargs.get("trial"):
            self.clicks.append(self.engine.is_paused)


def test_웹_단계는_일시정지_중에_대상이_떠도_누르지_않는다():
    engine = _engine()
    locator = _ShowsLater(engine)
    runner, *_ = _runner(locator)
    thread, out = _in_thread(lambda: runner.run(op="click", target_kind="text", target_value="전송", timeout=3,
                                                should_continue=engine._this_run_check()))
    time.sleep(0.3)
    engine.pause_macro()
    locator.at = time.time() + 0.2
    time.sleep(0.8)
    assert locator.clicks == [], "일시정지 중에 눌렀다"
    engine.resume_macro()
    thread.join(5)
    assert out.get("result") == (True, None) and locator.clicks == [False]
    engine.is_running = False


def test_웹_단계의_제한_시간은_일시정지한_동안_세지_않는다():
    engine = _engine()
    locator = _ShowsLater(engine)
    runner, *_ = _runner(locator)
    thread, out = _in_thread(lambda: runner.run(op="click", target_kind="text", target_value="전송", timeout=1,
                                                should_continue=engine._this_run_check()))
    time.sleep(0.3)
    engine.pause_macro()
    time.sleep(1.5)                                     # 제한 시간(1초)보다 오래 멈춘다
    assert thread.is_alive() and "error" not in out, out   # 예전엔 멈춰 있는 중에 시간 초과로 실패했다
    locator.at = time.time()
    engine.resume_macro()
    thread.join(5)
    assert out.get("result") == (True, None), out
    engine.is_running = False


def test_일시정지_중에_정지하면_웹_단계도_끝난다():
    engine = _engine()
    locator = _ShowsLater(engine)
    runner, *_ = _runner(locator)
    thread, out = _in_thread(lambda: runner.run(op="click", target_kind="text", target_value="전송", timeout=3,
                                                should_continue=engine._this_run_check()))
    time.sleep(0.3)
    engine.pause_macro()
    locator.at = time.time()
    engine.is_running = False                          # 정지(stop_macro가 실행 스레드에 보이는 것)
    thread.join(5)
    assert not thread.is_alive() and "error" in out and locator.clicks == []


def test_앱_브라우저도_붙잡힌_동안은_응답_시간에서_뺀다():
    from backend.app_browser import AppBrowser
    browser = AppBrowser.__new__(AppBrowser)
    from concurrent.futures import ThreadPoolExecutor
    browser._pool = ThreadPoolExecutor(max_workers=1)
    held = {"until": time.monotonic() + 0.6}

    def may_continue():
        while time.monotonic() < held["until"]:
            time.sleep(0.02)
        return True
    assert browser._call(lambda: (time.sleep(0.4), "끝")[1], timeout=0.3, should_continue=may_continue) == "끝"
    browser._pool.shutdown(wait=False)


# ---------------------------------------------------------------- 엔진 안의 기다림

def test_창을_기다리다_일시정지해도_재개_뒤_남은_시간에_찾는다(monkeypatch):
    monkeypatch.setattr(macro_core, "BIND_WINDOW_WAIT_SECONDS", 1.0)
    appear = {"at": None}
    monkeypatch.setattr(macro_core, "windows_matching_binding",
                        lambda wb: ["창"] if appear["at"] and time.time() >= appear["at"] else [])
    engine = _engine()
    thread, out = _in_thread(lambda: engine._wait_for_bound_window({"title_pattern": "메모장"}))
    time.sleep(0.3)
    engine.pause_macro()
    time.sleep(1.5)
    appear["at"] = time.time() + 0.3
    engine.resume_macro()
    thread.join(5)
    assert out.get("result") == ["창"], out
    engine.is_running = False


def test_녹화_클릭_확인도_일시정지한_동안은_세지_않는다(monkeypatch):
    import numpy as np
    from PIL import Image, ImageGrab

    template = (np.random.default_rng(1).random((20, 20)) * 255).astype("uint8")
    buf = io.BytesIO()
    Image.fromarray(template).save(buf, format="PNG")
    snap = base64.b64encode(buf.getvalue()).decode()
    show = {"at": None}

    def grab(bbox=None, all_screens=True):
        canvas = np.zeros((bbox[3] - bbox[1], bbox[2] - bbox[0]), dtype="uint8")
        if show["at"] and time.time() >= show["at"]:
            r = MacroEngine.CLICK_VERIFY_RADIUS
            canvas[r:r + 20, r:r + 20] = template
        return Image.fromarray(canvas)
    monkeypatch.setattr(ImageGrab, "grab", grab)
    monkeypatch.setattr(MacroEngine, "CLICK_VERIFY_WAIT", 1.0)
    monkeypatch.setattr(macro_core.pyautogui, "moveTo", lambda *a, **k: None)
    engine = _engine()
    missed = []
    engine._on_error_choice = lambda action, why: (missed.append(why), "continue")[1]
    engine._record_failure = lambda *a, **k: None
    engine._after_on_error = lambda choice: None
    action = {"name": "녹화", "click_snaps": {engine._click_snap_key("left", 100, 100): snap}}
    thread, out = _in_thread(lambda: engine._verify_recorded_click(action, (100, 100), "left", 100, 100))
    time.sleep(0.3)
    engine.pause_macro()
    time.sleep(1.5)
    show["at"] = time.time() + 0.4
    engine.resume_macro()
    thread.join(5)
    assert missed == [] and out.get("result") == (100, 100), (missed, out)
    engine.is_running = False
