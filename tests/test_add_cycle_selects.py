# SPDX-FileCopyrightText: 2026 ORNel
# SPDX-License-Identifier: GPL-3.0-only
"""사이클을 추가하면 그 사이클이 바로 골라진다(2026-11-08 실제 화면).

사이클 관리에서 '+ 추가'를 누르면 서버는 새 사이클을 현재 사이클로 정하는데, 목록과 오른쪽 스텝 칸은 고르던 사이클에
머물렀다 - 만들자마자 스텝을 넣으려던 사람이 한 번 더 눌러야 했다.
"""
import os
import subprocess

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
JS = open(os.path.join(ROOT, "frontend", "main.js"), encoding="utf-8").read()


def _method(name):
    start = JS.index(f"    async {name}(")
    return JS[start:JS.index("\n    }\n", start) + 6].strip()


def _run(post_result, has_state):
    script = (
        "const o = {" + _method("addCycle") + ","
        f"async post(u) {{ this.calls.push(['post', u]); return {post_result}; }},"
        "async getAppState() { this.calls.push(['state']); this.appState = {cycles: [{}, {}]}; },"
        "selectCycleFromNav(i) { this.calls.push(['select', i]); }};"
        f"o.calls = []; o.appState = {{cycles: {'[{}, {}]' if has_state else '[{}]'}}};"
        "o.addCycle().then(() => console.log(JSON.stringify(o.calls)));")
    out = subprocess.run(["node", "-e", script], capture_output=True, text=True, encoding="utf-8", stdin=subprocess.DEVNULL, timeout=30)
    assert out.returncode == 0, out.stderr
    return out.stdout.strip()


def test_추가한_사이클을_고른다():
    assert _run("{status: 'added', index: 1}", True) == '[["post","cycle/add"],["select",1]]'


def test_상태가_아직_안_왔으면_먼저_읽고_고른다():
    assert _run("{status: 'added', index: 1}", False) == '[["post","cycle/add"],["state"],["select",1]]'


def test_실패하면_아무것도_고르지_않는다():
    assert _run("{status: 'error'}", True) == '[["post","cycle/add"]]'
