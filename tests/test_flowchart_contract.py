# SPDX-FileCopyrightText: 2026 ORNel
# SPDX-License-Identifier: GPL-3.0-only
import shutil
import subprocess
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]


def _read(path):
    return (ROOT / path).read_text(encoding="utf-8")


def test_flowchart_frontend_contract():
    """실행 지도(Step E, 예전 순서도)가 앱에 제대로 붙어 있는가 - 탭·도움말·상태 연결·실행 위치."""
    html = _read("frontend/index.html")
    main = _read("frontend/main.js")
    flow = _read("frontend/flowchart.js")
    core = _read("macro_core.py")

    assert 'data-tab="flowchart"' in html
    assert 'id="flowchart-tab"' in html and 'id="rm-flow"' in html and 'id="rm-watches"' in html
    assert 'id="help-flowchart-pane"' in html
    # 캐시 번호는 화면을 고칠 때마다 올라간다. 여기서 재려는 것은 **불러오는 순서**이므로
    # 번호까지 박아 두면 상관없는 수정에도 이 시험이 깨진다.
    assert '/static/flowchart.js?v=' in html
    assert html.index('/static/flowchart.js?v=') < html.index('/static/main.js?v=')
    # 예전 그래프(확대·축소·미니맵·세로/가로)는 없어졌다 - 남은 조각이 화면에 섞이지 않게
    assert 'flowchart-svg' not in html and 'data-flowchart-orientation' not in html

    assert 'this.flowchart?.setState(s)' in main
    assert "if (tabId === 'flowchart') api.flowchart?.show()" in main
    assert 'this.flowchart?.setExecutionStatus(status)' in main
    assert 'new window.OrnelFlowchart.RunMapView({ api: this' in main
    assert 'revealFromRunMap(target)' in main

    # 실행 위치는 엔진이 보내는 번호로만 찾는다(이름으로 찾으면 같은 이름 액션에서 틀린다)
    assert '"step_index": getattr(self, "_current_step_index", None)' in core
    assert '"execution_position": execution_position' in core
    assert '"sequence_index": getattr(self, "_current_seq_item_index", None)' in core
    assert 'status.sequence_index' in flow and 'status.step_index' in flow and 'status.execution_position' in flow

    # 숨김(hidden) 속성은 버튼 모양 규칙(.btn)보다 이겨야 한다 - 지면 "나머지 -1건 더 보기"·"실행 위치 따라가기"가 늘 보인다
    assert '#flowchart-tab [hidden] { display: none; }' in _read("frontend/style.css")

    assert 'function buildRunMap(state, d)' in flow
    assert "module.exports = api" in flow


def test_flowchart_graph_scenarios():
    node = shutil.which("node")
    if node is None:
        return
    result = subprocess.run(
        [node, str(ROOT / "tests" / "test_flowchart.js")],
        cwd=ROOT,
        text=True,
        encoding="utf-8",
        capture_output=True,
        stdin=subprocess.DEVNULL,
        timeout=30,
    )
    assert result.returncode == 0, result.stdout + result.stderr
    assert "run map scenarios passed" in result.stdout
