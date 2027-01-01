# SPDX-FileCopyrightText: 2026 ORNel
# SPDX-License-Identifier: GPL-3.0-only
"""사용자가 Ornel 창을 닫은 뒤 AI가 다시 부르면 앱이 다시 켜지는가.

_launch_attempted는 "지금 띄우는 중"이라는 뜻이어야 하는데 한 번 세우면 영영
내려가지 않았다. 그래서 사용자가 창을 닫으면 그 뒤로 AI는 Ornel을 켤 수 없었다.

실측(고치기 전, 앱이 즉시 뜨는 가짜로):
    ① 앱 꺼짐 → AI 호출 → 실행 1회, 0.0초에 연결
    ② 사용자가 창을 닫음 → AI 호출 → **실행 안 함, 25.1초 기다렸다 실패**
    ③ 또 호출 → 역시 25.1초 기다렸다 실패
AI는 호출마다 25초를 버리고 "자동 실행에도 실패했습니다"만 받는다. AI 앱을 껐다
켜야 풀린다.
"""
import agent_cli


class _Bridge(agent_cli.AgentClient):
    """앱을 실제로 띄우지 않는다. 몇 번 띄우려 했는지만 센다."""

    def __init__(self, comes_up=True):
        super().__init__(base_url="http://127.0.0.1:9", token="tok", auto_start=True)
        self.launches = 0
        self.app_running = False
        self._comes_up = comes_up
        self.probes = 0

    def _launch_app(self):
        self.launches += 1
        if self._comes_up:
            self.app_running = True

    def _probe_ready(self):
        self.probes += 1
        return self.app_running

    def _refresh_base_url(self):
        pass


def _no_sleep():
    """기다리는 시간만 건너뛴다 - 25초짜리 시험을 만들지 않기 위해서다."""
    original = agent_cli.time.sleep
    agent_cli.time.sleep = lambda _seconds: None
    return original


def test_창을_닫은_뒤에도_AI가_다시_켤_수_있다():
    bridge = _Bridge()
    original_sleep = _no_sleep()
    try:
        assert bridge._launch_and_wait() is True
        assert bridge.launches == 1

        bridge.app_running = False          # 사용자가 Ornel 창을 닫았다

        assert bridge._launch_and_wait() is True, "닫은 뒤에는 다시 켜주지 않습니다"
        assert bridge.launches == 2, f"다시 표시하지 않았습니다 (실행 {bridge.launches}회)"
    finally:
        agent_cli.time.sleep = original_sleep


def test_이미_떠_있으면_괜히_또_띄우지_않는다():
    bridge = _Bridge()
    original_sleep = _no_sleep()
    try:
        bridge.app_running = True
        for _ in range(3):
            assert bridge._launch_and_wait() is True
        assert bridge.launches == 0, f"열려 있는데 {bridge.launches}번 표시했습니다"
    finally:
        agent_cli.time.sleep = original_sleep


def test_앱이_아예_안_뜨면_호출마다_새로_띄우지_않는다():
    """원래 있던 보호다. 뜨지도 않는 앱을 부를 때마다 새 프로세스로 띄우면
    프로세스가 쌓인다."""
    bridge = _Bridge(comes_up=False)
    original_sleep = _no_sleep()
    try:
        for _ in range(3):
            assert bridge._launch_and_wait() is False
        assert bridge.launches == 1, f"{bridge.launches}번 표시했습니다 (1번이어야 함)"
    finally:
        agent_cli.time.sleep = original_sleep


def test_안_뜨다가_나중에_떠도_따라간다():
    """사용자가 직접 Ornel을 켠 경우. 기다리는 동안 계속 확인해야 한다."""
    bridge = _Bridge(comes_up=False)
    original_sleep = _no_sleep()
    try:
        assert bridge._launch_and_wait() is False
        bridge.app_running = True           # 사용자가 손으로 켰다
        assert bridge._launch_and_wait() is True
        assert bridge.launches == 1, "손으로 켰는데 또 표시했습니다"

        # 손으로 켠 것을 확인한 순간에도 "띄우는 중" 표시를 내려야 한다. 안 내리면
        # 그 뒤에 창을 닫았을 때 다시 못 켠다(띄우려 실패했던 표시가 남아 있어서).
        bridge._comes_up = True
        bridge.app_running = False          # 이번엔 사용자가 창을 닫았다
        assert bridge._launch_and_wait() is True, "손으로 켰다 닫은 뒤에는 다시 못 켭니다"
        assert bridge.launches == 2
    finally:
        agent_cli.time.sleep = original_sleep


def test_자동_실행이_꺼져_있으면_띄우지_않는다():
    bridge = _Bridge()
    bridge.auto_start = False
    assert bridge._launch_and_wait() is False
    assert bridge.launches == 0
    assert bridge.probes == 0, "자동 실행이 꺼져 있으면 확인조차 필요 없습니다"
