# SPDX-FileCopyrightText: 2026 ORNel
# SPDX-License-Identifier: GPL-3.0-only
"""단축키·서버가 띄우는 창은 열어 둔 편집 창 위에 뜬다(2026-11-08 실제 화면).

조건 만들기 창을 연 채 F9를 누르자 '실행 설정' 창이 그 **뒤에** 열렸다 - 사용자 눈엔 F9가 안 먹은 것처럼 보이고,
조건 창을 닫으면 갑자기 실행 창이 나타났다. 모달이 거의 다 같은 층(z-index 1000)이라 문서 순서로 위아래가 갈렸다.
"""
import os
import re

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CSS = open(os.path.join(ROOT, "frontend", "style.css"), encoding="utf-8").read()
JS = open(os.path.join(ROOT, "frontend", "main.js"), encoding="utf-8").read()

RAISED = {"run-options-modal", "resume-confirm-modal", "record-preview-modal", "exec-log-full-modal"}


def _z_of(modal_id):
    found = None
    css = re.sub(r"/\*.*?\*/", "", CSS, flags=re.S)
    for sel, body in re.findall(r"([^{}]+)\{([^{}]*)\}", css):
        m = re.search(r"z-index:\s*(\d+)", body)
        if m and "#" + modal_id in [part.strip() for part in sel.split(",")]:
            found = int(m.group(1))
    return found


def test_단축키로_뜨는_창은_편집_창보다_위_묻는_창보다_아래():
    edit_max = max(z for z in (1000, _z_of("condition-modal")) if z)
    for mid in RAISED:
        z = _z_of(mid)
        assert z is not None, mid
        assert edit_max < z < _z_of("close-confirm-modal") < _z_of("common-modal"), (mid, z)


def _opener_modal(method):
    m = re.search(r"\n    (?:async )?" + method + r"\(", JS)
    assert m, method
    body = JS[m.start():JS.index("\n    }\n", m.start())]
    return set(re.findall(r"getElementById\('([\w-]+-modal)'\)", body)) | set(
        re.findall(r"el\('([\w-]+-modal)'\)\.style\.display = 'flex'", body))


def test_서버가_여는_창은_모두_위층이다():
    # 새 ui_command가 창을 열게 되면 그 창도 위층에 넣어야 한다 - 빠뜨리면 이 시험이 실패한다.
    start = JS.index("data.type === 'ui_command'")
    block = JS[start:JS.index("this.ws.onclose", start)]
    opened = set()
    for method in set(re.findall(r"this\.(\w+)\(", block)):
        opened |= _opener_modal(method)
    opened.discard("close-confirm-modal")            # 앱 닫기 확인은 원래 더 위층(1050)이다
    assert opened and opened <= RAISED, opened - RAISED
