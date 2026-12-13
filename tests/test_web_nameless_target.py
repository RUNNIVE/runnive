# SPDX-FileCopyrightText: 2026 ORNel
# SPDX-License-Identifier: GPL-3.0-only
"""웹 단계에서 이름을 모르는 것도 읽는다 - 종류로 찾는 읽기·있는지 확인·기다리기는 이름을 비우면 '그 종류의 첫 번째 것'
(2026-11-08 처음 쓰는 사람 시험: 넘어간 페이지의 큰 제목을 읽으려는데 제목 글을 미리 적으라고 해 CSS로 돌아갔다).
누르기·넣기는 엉뚱한 것을 건드리지 않게 이름이 꼭 필요하다. 규칙은 한 곳(managed_browser.name_optional)이고,
스크립트·서버·화면·AI 워크플로가 같은 규칙을 쓴다.
"""
import os
import tempfile

import pytest

import script_format
from backend import managed_browser
from backend.managed_browser import name_optional

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def test_규칙은_읽기_확인_기다리기의_종류_찾기만():
    assert name_optional("read", "role") and name_optional("exists", "role") and name_optional("wait_for", "role")
    assert not name_optional("click", "role") and not name_optional("fill", "role")
    assert not name_optional("read", "text")
    assert script_format._NAMELESS_BROWSER_OPS == managed_browser.NAMELESS_OPS


def test_서버와_화면도_같은_규칙():
    import backend.server as server
    assert server._managed_browser_target_error("read", "role", "", "heading") is None
    assert server._managed_browser_target_error("click", "role", "", "button")
    js = open(os.path.join(ROOT, "frontend", "main.js"), encoding="utf-8").read()
    assert "body.target_kind === 'role' && ['read', 'exists', 'wait_for'].includes(op)" in js


def test_스크립트로_쓰고_읽어도_이름이_빈_채로_남는다():
    action = {"type": "browser", "op": "read", "backend": "managed", "target_kind": "role",
              "target_role": "heading", "target_value": "", "var_name": "제목", "name": "제목 읽기"}
    state = {"actions": {"a": dict(action, id="a")}, "action_order": ["a"],
             "cycles": [{"name": "사이클 1", "actions": [{"action_id": "a"}]}],
             "conditions": [], "global_sequence": [{"type": "cycle", "cycle_index": 0}]}
    text = script_format.generate_script(state)
    line = next(l for l in text.splitlines() if "op=read" in l)
    assert " target=" not in line and 'role="heading"' in line
    parsed = script_format.parse_script(text)
    got = next(a for a in parsed["actions"].values() if a.get("op") == "read")
    assert got["target_kind"] == "role" and got["target_value"] == "" and got["target_role"] == "heading"
    with pytest.raises(script_format.ScriptParseError):
        script_format.parse_script(text.replace("op=read", "op=click").replace(" into=", " x="))


@pytest.fixture(scope="module")
def runner():
    r = managed_browser.ManagedBrowserRunner(profile_dir=tempfile.mkdtemp(prefix="ornel_nameless_"), headless=True)
    try:
        page = r._page()
    except Exception as exc:
        pytest.skip(f"브라우저를 띄우지 못함: {exc}")
    path = os.path.join(tempfile.mkdtemp(prefix="ornel_nameless_page_"), "p.html")
    with open(path, "w", encoding="utf-8") as handle:
        handle.write('<!doctype html><meta charset="utf-8"><h1>더 알아보기</h1><h2>둘째 제목</h2><button>확인</button>')
    page.goto("file:///" + path.replace("\\", "/"))
    yield r
    r.close()


def test_실제_브라우저에서_첫_제목을_읽는다(runner):
    assert runner.run(op="read", target_kind="role", target_value="", target_role="heading", timeout=5) == (True, "더 알아보기")
    assert runner.run(op="exists", target_kind="role", target_value="", target_role="heading", timeout=5) == (True, 1.0)
    assert runner.run(op="exists", target_kind="role", target_value="", target_role="link", timeout=5) == (True, 0.0)
    with pytest.raises(ValueError):
        runner.run(op="click", target_kind="role", target_value="", target_role="button", timeout=5)
