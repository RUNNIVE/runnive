# SPDX-FileCopyrightText: 2026 ORNel
# SPDX-License-Identifier: GPL-3.0-only
"""처음 쓰는 사람 시험 4차(2026-11-11): 동료가 만든 고장 난 '주간보고'를 고치며 막힌 곳.

지키는 것:
  - 불러오기·예제 열기·새 매크로는 '저장 안 한 것'(서버 is_dirty)이 있을 때만 묻는다 - 한 곳(hasUnsavedWork). 손대지 않은
    매크로를 열 때마다 '저장 후 불러오기'를 권해 원래 파일을 덮어쓸 뻔했다
  - 최근 작업 목록은 창으로 돌아오면 다시 읽는다
  - 🧪 검사가 꺼 둔 단계와 무한 반복을 알려 준다(사람용 검사에만 - AI 저장 경고에는 넣지 않는다)
  - 없는 변수 경고는 사실대로(0으로 취급 아님)와 쓰는 곳
  - 꺼두기 단추는 아이콘이 아니라 '끄기 / 켜기' 글자
"""
import os
import re

import script_format

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
HTML = open(os.path.join(ROOT, "frontend", "index.html"), encoding="utf-8").read()
JS = open(os.path.join(ROOT, "frontend", "main.js"), encoding="utf-8").read()


def _method(name):
    start = JS.index(f"    {name}(")
    return JS[start:JS.index("\n    }\n", start) + 6]


def test_묻는_곳은_모두_한_관문을_쓴다():
    assert "return (dirty === undefined || dirty === null ? true : !!dirty) && this.hasMeaningfulWork();" in _method("hasUnsavedWork")
    for name in ("async loadMacro", "async openExampleFromHelp", "async newMacro"):
        assert "this.hasUnsavedWork()" in _method(name), name
    # '내용이 있나'만 보고 묻는 곳이 새로 생기면 실패한다
    assert len(re.findall(r"this\.hasMeaningfulWork\(\)", JS)) == 1          # hasUnsavedWork 안의 한 번뿐


def test_최근_목록은_창으로_돌아오면_다시_읽는다():
    focus = JS[JS.index("window.addEventListener('focus'"):][:900]
    assert "this.refreshRecentFiles();" in focus and "10000" in focus


def _state(**over):
    state = {"actions": {"a": {"id": "a", "name": "보고 쓰기", "type": "paste", "source": "text", "text": "${보고일} 완료"},
                         "b": {"id": "b", "name": "저장", "type": "key_down", "key": "s", "modifiers": ["ctrl"]}},
             "action_order": ["a", "b"],
             "cycles": [{"name": "보고 쓰기", "actions": [{"action_id": "a"}, {"action_id": "b", "enabled": False}]}],
             "conditions": [], "global_sequence": [{"type": "cycle", "cycle_index": 0}],
             "global_loop_mode": "infinite", "variables": {}, "variable_initial": {}}
    state.update(over)
    return state


def test_없는_변수_경고는_사실대로와_쓰는_곳():
    warnings = script_format.check_state(_state())
    msg = next(w for w in warnings if "보고일" in w)
    assert "읽기만 하고 어디에도 만들어 두지 않았습니다(쓰는 곳: 보고 쓰기)" in msg
    assert "0으로" not in msg and "늘 '아님'" in msg and "📥 값을 변수에 담기" in msg


def test_사람용_검사는_꺼둔_단계와_무한_반복을_알린다():
    import backend.server as server
    notes = server._check_macro_notices(_state())
    assert any("꺼 둔 액션" in n and "2번 '저장'" in n for n in notes)
    assert any("무한 반복" in n for n in notes)
    assert server._check_macro_notices(_state(global_loop_mode="count")) == [n for n in notes if "무한" not in n]
    # AI 저장 경고(check_state)에는 넣지 않는다
    assert not any("무한 반복" in w or "꺼 둔 액션" in w for w in script_format.check_state(_state()))


def test_끄기_켜기는_글자로():
    body = _method("stepToggleButtonHtml")
    code = "\n".join(l for l in body.splitlines() if not l.strip().startswith("//"))
    assert "${off ? '켜기' : '끄기'}" in code and "☑️" not in code and "🚫" not in code
    assert "<b>끄기</b> 단추를 누르면" in HTML and '<span class="ui-icon ui-icon-test" aria-hidden="true"></span> 검사도 꺼 둔 액션을 알려 줍니다' in HTML
