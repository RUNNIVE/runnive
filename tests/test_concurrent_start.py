# SPDX-FileCopyrightText: 2026 ORNel
# SPDX-License-Identifier: GPL-3.0-only
"""메인 엔진과 AI 에이전트 엔진이 절대 같이 돌면 안 된다.

둘이 동시에 돌면 두 엔진이 같은 마우스를 서로 다른 좌표로 움직인다. 사용자 입장에서는
"매크로가 미쳤다"로만 보이고, 어느 쪽이 낸 클릭인지 알 방법이 없다.

두 시작 경로는 확인하는 잠금이 서로 다르다.
  - 메인   : _RUN_START_LOCK 안에서 에이전트 실행 여부를 본다 (server.start_engine)
  - 에이전트: AgentRuntime._lock 안에서 engine.is_running을 본다 (start_run)
그래서 "에이전트가 _RUN_START_LOCK을 놓은 뒤 ~ 자기 잠금을 잡기 전" 구간에서 메인이
끼어들면 두 확인이 서로를 못 본다. 메인은 확인을 통과한 뒤 창을 최소화하는데(진짜 UI
호출이라 시간이 든다) 그 사이 engine.is_running은 아직 False이기 때문이다.

아래 시험은 그 순서를 일부러 만들어 둘 중 하나만 실행되는지 본다. 실제 입력은 내지 않는다.
"""
import json
import os
import tempfile
import threading
import time


def _setup(tmpdir):
    """임시 폴더에 서버 모듈과 가짜 엔진 두 개를 차려 놓는다."""
    os.environ["ORNEL_DATA_DIR"] = tmpdir
    import backend.server as srv
    from macro_core import MacroEngine
    from backend.agent_runtime import AgentRuntime

    clicks = []
    macro = {
        "actions": {"a": {"id": "a", "name": "액션", "type": "single", "coords": [[5, 5]]}},
        "action_order": ["a"],
        "cycles": [{"name": "C", "actions": [{"action_id": "a", "interval": 0.02,
                                              "interval_mode": "fixed"}]}],
        "conditions": [],
        "global_sequence": [{"type": "cycle", "cycle_index": 0, "interval_mode": "fixed",
                             "interval": 0, "loop_mode": "once", "loop_count": 1}],
        "global_loop_mode": "infinite", "global_loop_count": 1,
        "variables": {}, "variable_initial": {},
    }
    saves = os.path.join(tmpdir, "saves")
    os.makedirs(saves, exist_ok=True)
    path = os.path.join(saves, "t.json")
    with open(path, "w", encoding="utf-8") as f:
        json.dump(macro, f, ensure_ascii=False)

    def make_engine(**kw):
        eng = MacroEngine(**kw)
        eng._execute_single_action = lambda a: clicks.append("에이전트")
        return eng

    srv.engine = MacroEngine()
    srv.engine.update_status = lambda m: None
    srv.engine._execute_single_action = lambda a: clicks.append("메인")
    srv.engine.load_from_file(path)
    srv.agent_runtime = AgentRuntime(saves_dir=saves,
                                     script_assets_dir=os.path.join(tmpdir, "assets"),
                                     engine_factory=make_engine)
    return srv, clicks


def _teardown(srv):
    try:
        srv.engine.stop_macro()
    except Exception:
        pass
    try:
        srv.agent_runtime.stop_active()
    except Exception:
        pass
    srv.webview_window = None


def test_에이전트가_시작하는_틈에_메인이_시작해도_한쪽만_돈다():
    tmpdir = tempfile.mkdtemp(prefix="ornel_test_dual_")
    srv, clicks = _setup(tmpdir)
    try:
        # 에이전트가 _RUN_START_LOCK을 놓은 직후 스레드가 넘어가는 상황.
        # (CPython은 기본 5ms마다 스레드를 바꾸므로 이 지점의 선점은 특별한 일이 아니다.)
        real_start_run = srv.agent_runtime.start_run
        released = threading.Event()

        def start_run_after_preemption(*a, **k):
            released.set()
            time.sleep(0.30)
            return real_start_run(*a, **k)

        srv.agent_runtime.start_run = start_run_after_preemption

        # 메인은 확인을 통과한 뒤 창을 최소화한다 - 그동안 is_running은 아직 False다.
        class SlowWindow:
            def minimize(self):
                time.sleep(0.50)

        srv.webview_window = SlowWindow()

        def run_agent():
            try:
                srv.agent_start_run(srv.AgentRunRequest(macro="t.json", wait=False))
            except Exception:
                pass

        thread = threading.Thread(target=run_agent, daemon=True)
        thread.start()
        released.wait(timeout=5)
        time.sleep(0.02)
        srv.start_engine(srv.EngineStartRequest())
        thread.join(timeout=10)
        time.sleep(0.8)

        주체 = set(clicks)
        assert len(주체) <= 1, f"두 엔진이 동시에 입력을 냈다: {주체}"
        assert not (srv.engine.is_running and srv.agent_runtime.has_active_run()), \
            "메인과 에이전트가 둘 다 '실행 중'이다"
    finally:
        _teardown(srv)


def test_메인이_시작하는_틈에_에이전트가_시작해도_한쪽만_돈다():
    tmpdir = tempfile.mkdtemp(prefix="ornel_test_dual2_")
    srv, clicks = _setup(tmpdir)
    try:
        agent_go = threading.Event()

        class SlowWindow:
            def minimize(self):
                agent_go.set()      # 메인이 에이전트 확인을 막 통과했다
                time.sleep(0.40)

        srv.webview_window = SlowWindow()

        def run_main():
            try:
                srv.start_engine(srv.EngineStartRequest())
            except Exception:
                pass

        thread = threading.Thread(target=run_main, daemon=True)
        thread.start()
        agent_go.wait(timeout=5)
        time.sleep(0.05)
        try:
            srv.agent_start_run(srv.AgentRunRequest(macro="t.json", wait=False))
        except Exception:
            pass
        thread.join(timeout=10)
        time.sleep(0.8)

        주체 = set(clicks)
        assert len(주체) <= 1, f"두 엔진이 동시에 입력을 냈다: {주체}"
        assert not (srv.engine.is_running and srv.agent_runtime.has_active_run()), \
            "메인과 에이전트가 둘 다 '실행 중'이다"
    finally:
        _teardown(srv)
