# SPDX-FileCopyrightText: 2026 ORNel
# SPDX-License-Identifier: GPL-3.0-only
"""🔑 로그인이 풀린 웹 단계 - 실패한 페이지가 로그인 화면처럼 보이면 그렇게 알리고, 사람에게만 묻는다.

'대상을 못 찾음'으로만 알리면 사용자는 멀쩡한 단계를 의심한다. 로그인은 비밀번호를 다루므로
실패하면 물어보기(on_error=ask)여도 AI에게 묻지 않는다. 칸의 값은 읽지 않는다.
"""
import macro_core
from backend.managed_browser import login_state
from macro_core import MacroEngine


class _Page:
    def __init__(self, url, password=False, boom=False):
        self.info = {"url": url, "password": password}
        self.boom = boom
        self.scripts = []

    def evaluate(self, script, *args):
        self.scripts.append(script)
        if self.boom:
            raise RuntimeError("closed")
        return self.info


def test_비밀번호_칸이나_로그인_주소면_로그인_화면으로_본다():
    assert login_state(_Page("https://example.com/home", password=True)) == "비밀번호 입력란이 보입니다"
    assert login_state(_Page("https://login.microsoftonline.com/common")) == "주소가 로그인 페이지입니다"
    assert login_state(_Page("https://example.com/account/sign-in")) == "주소가 로그인 페이지입니다"
    assert login_state(_Page("https://example.com/author/kim")) is None          # 비슷한 낱말에 속지 않는다
    assert login_state(_Page("https://example.com/list?next=/login")) is None     # 돌아갈 주소는 안 본다
    assert login_state(_Page("about:blank")) is None
    assert login_state(_Page("", boom=True)) is None                               # 못 보면 짐작하지 않는다
    page = _Page("https://example.com", password=True)
    login_state(page)
    assert ".value" not in page.scripts[0]                                        # 칸의 값은 읽지 않는다


class _Runner:
    def __init__(self, hint):
        self.hint = hint
        self.closed = False
        self.calls = 0

    def run(self, **_kw):
        self.calls += 1
        raise LookupError("'보고서'에 맞는 대상이 없습니다.")

    def login_state(self):
        return self.hint

    def close(self):
        self.closed = True


def _engine(hint, answers=None, ai=None):
    engine = MacroEngine()
    engine.update_status = lambda _m: None
    engine.is_running = True
    engine.failures = []
    engine.failure_callback = engine.failures.append
    runner = _Runner(hint)
    engine._managed_browser_runner = runner
    asked = []

    def human(payload):
        if payload:
            asked.append(payload)
            engine.receive_agent_decision(payload["checkpoint_id"], None, "", value=(answers or ["건너뛰기"]).pop(0),
                                          executor="human")
    engine.human_judgment_callback = human
    if ai is not None:
        engine.agent_checkpoint_callback = ai
    return engine, runner, asked


ACTION = {"type": "browser", "name": "보고서 열기", "backend": "managed", "op": "click",
          "target_kind": "role", "target_role": "link", "target_value": "보고서"}


def test_로그인_화면이면_실패_이유에_적고_창을_닫지_않는다():
    engine, runner, _asked = _engine("비밀번호 입력란이 보입니다")
    engine._browser_control(dict(ACTION))
    failure = engine.failures[-1]
    assert failure["kind"] == "browser_login_required"
    assert "로그인 화면으로 보입니다(비밀번호 입력란이 보입니다)" in failure["why"]
    assert runner.closed is False and engine._managed_browser_runner is runner


def test_로그인_화면이_아니면_예전처럼_알린다():
    engine, _runner, _asked = _engine(None)
    engine._browser_control(dict(ACTION))
    assert engine.failures[-1]["kind"] == "browser_failed"
    assert "로그인" not in engine.failures[-1]["why"]


def test_물어보기여도_로그인은_AI가_아니라_사람에게만_묻는다():
    ai_asked = []
    engine, runner, asked = _engine("주소가 로그인 페이지입니다", answers=["다시 시도", "정지"],
                                    ai=lambda p: p and ai_asked.append(p))
    engine.connected_agent_available = lambda: True
    try:
        engine._run_retrying(engine._browser_control, dict(ACTION, on_error="ask"))
        raise AssertionError("정지하지 않았다")
    except macro_core.MacroTriggerException:
        pass
    assert ai_asked == []
    assert len(asked) == 2 and "로그인 화면이 나왔습니다" in asked[0]["prompt"]
    assert "직접 로그인한 뒤 다시 시도" in asked[0]["prompt"]
    assert runner.calls == 2                                                      # 다시 시도로 한 번 더 돌았다
