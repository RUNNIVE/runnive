# SPDX-FileCopyrightText: 2026 ORNel
# SPDX-License-Identifier: GPL-3.0-only
"""'창 안에서'는 같은 제목의 창이 여럿이면 이번 실행에서 ▶️ 프로그램 실행이 방금 띄운 창을 먼저 쓴다(디버깅 7차, r3b#19).

예전엔 맞는 창이 여럿이면 맨 앞 창을 쓰고 알리기만 했다 - '메모장'으로 묶은 매크로가, 원래 열려 있던 내 메모가 앞에 있으면
거기에 글을 넣고 Ctrl+S로 저장할 수 있었다. 프로그램 실행의 '창이 뜰 때까지 기다리기'가 찾은 창을 기억해 두고 그 창을 고른다.
기억한 창이 없으면(예전 매크로) 예전처럼 맨 앞 창 + 알림.
"""
import macro_core
from macro_core import MacroEngine

MEMO = {"hwnd": 11, "title": "가계부.txt - 메모장", "process_name": "notepad.exe", "pid": 1}
NEW = {"hwnd": 22, "title": "제목 없음 - 메모장", "process_name": "notepad.exe", "pid": 2}
WB = {"enabled": True, "title_pattern": "메모장", "process_name": ""}


def _bind(monkeypatch, launched):
    e = MacroEngine()
    e.is_running = True
    e.update_status = lambda *_a, **_k: None
    warned = []
    e._warn_step = lambda ctx, exc, once_key=None: warned.append(ctx)
    e._launched_hwnds = list(launched)
    monkeypatch.setattr(macro_core, "windows_matching_binding", lambda wb: [dict(MEMO), dict(NEW)])
    monkeypatch.setattr(macro_core.window_utils, "is_minimized", lambda h: False)
    monkeypatch.setattr(macro_core.window_utils, "get_client_rect_on_screen", lambda h: (0, 0, 800, 600))
    e._bind_cycle_window({"name": "보고 쓰기", "window_binding": dict(WB)})
    return e._current_bound_hwnd, warned


def test_방금_띄운_창을_먼저_쓴다(monkeypatch):
    hwnd, warned = _bind(monkeypatch, [22])
    assert hwnd == 22 and not warned


def test_기억한_창이_없으면_예전처럼_맨_앞_창과_알림(monkeypatch):
    hwnd, warned = _bind(monkeypatch, [])
    assert hwnd == 11 and warned and "맞는 창이 2개" in warned[0]


def test_실행_기다리기가_찾은_창을_기억한다():
    src = open(macro_core.__file__, encoding="utf-8").read()
    assert "found = self._wait_for_launched_window(action, name, wait_plan)" in src
    assert 'launched.append(int(found["hwnd"]))' in src
    assert "self._launched_hwnds = []" in src            # 실행마다 새로
