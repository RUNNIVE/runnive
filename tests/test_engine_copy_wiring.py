# SPDX-FileCopyrightText: 2026 ORNel
# SPDX-License-Identifier: GPL-3.0-only
"""엔진 사본(⌨ 단축키·⏰ 로그인 뒤 예약·🤖 AI·✍️ 허락 전 시험)도 사람 ▶ 엔진과 같은 창구를 가져야 한다.

2026-11-26 디버깅: 휴대폰 알림 창구(notify_alert_callback)가 사람 ▶ 엔진에만 붙어 있어, 사본으로 돈 매크로의
🔔 알림 액션·🚨 트리거 알림·변수 멈춤 감시·🔒 화면 잠김 알림이 아무 말 없이 안 갔다(▶ 1건, 사본 0건).
같은 일이 다시 생기지 않게, 서버가 사람 엔진에 붙이는 `..._callback`을 전부 모아 사본에도 붙는지 맞대 본다.
사본에 안 붙이는 것은 까닭과 함께 아래 목록에 적어야 한다 - 새 창구를 사람 엔진에만 붙이면 이 시험이 실패한다.
"""
import json
import os
import re
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

# 사람 ▶ 엔진에만 붙이는 창구와 그 까닭.
HUMAN_ONLY = {
    "on_stop_callback": "사본의 끝은 AgentRuntime이 지켜보다 _on_agent_lifecycle로 알린다",
    "step_highlight_callback": "편집 화면에서 지금 단계를 강조 - 사본의 단계는 편집 화면에 없다",
    "step_hide_highlight_callback": "위와 같다",
}


def _read(path):
    with open(os.path.join(ROOT, path), encoding="utf-8") as handle:
        return handle.read()


def _make_engine_source():
    src = _read(os.path.join("backend", "agent_runtime.py"))
    start = src.index("    def _make_engine(")
    end = src.index("\n    def ", start + 10)
    return src[start:end]


def test_사람_엔진의_창구는_사본에도_붙는다():
    main = set(re.findall(r"^\s*engine\.(\w+_callback) = ", _read(os.path.join("backend", "server.py")), re.M))
    copy = set(re.findall(r"runtime_engine\.(\w+_callback) = ", _make_engine_source()))
    assert "notify_alert_callback" in main and "failure_callback" in main      # 모으기가 실제로 잡는지
    missing = sorted(main - copy - set(HUMAN_ONLY))
    assert not missing, f"사용자 ▶ 엔진에만 붙은 창구: {missing} - 사본(_make_engine)에도 붙이거나 HUMAN_ONLY에 이유를 입력하세요"
    stale = sorted(set(HUMAN_ONLY) - main)
    assert not stale, f"HUMAN_ONLY에 더는 없는 이름: {stale}"


def test_서버는_휴대폰_알림_창구를_사본에_넘긴다():
    src = _read(os.path.join("backend", "server.py"))
    assert "agent_runtime.remote_alert = _send_notify_alert" in src
    assert "agent_runtime.notify_config = _load_notify_config" in src


def test_사본의_알림_액션이_휴대폰_알림으로_간다():
    from macro_core import MacroEngine
    from backend.agent_runtime import AgentRuntime
    folder = tempfile.mkdtemp(prefix="ornel_copy_wiring_")
    sent = []
    runtime = AgentRuntime(os.path.join(folder, "saves"), os.path.join(folder, "assets"))
    runtime.remote_alert = lambda message, include_screenshot=None: sent.append((message, include_screenshot))
    runtime.notify_config = lambda: {"stall_watch": {"enabled": False}}
    source = MacroEngine()
    if not source.cycles:
        source.add_cycle()
    path = os.path.join(folder, "src.json")
    source.save_to_file(path)
    with open(path, encoding="utf-8") as handle:
        data = json.load(handle)
    copy = runtime._make_engine("run-1", data, {}, "live")
    copy.update_status = lambda _m: None
    copy.is_running = True
    copy._notify_action({"name": "끝 알림", "message": "두 시간 작업 끝", "screenshot": True})
    assert sent == [("두 시간 작업 끝", True)]
    assert copy.notify_config_callback() == {"stall_watch": {"enabled": False}}
