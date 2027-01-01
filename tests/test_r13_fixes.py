# SPDX-FileCopyrightText: 2026 ORNel
# SPDX-License-Identifier: GPL-3.0-only
"""처음 쓰는 사람 시험 13차(2026-11-22, 실패했을 때·여러 매크로 관리)에서 고친 것 - 서버·엔진 쪽.
화면 쪽은 tests/test_r13_fixes_ui.js."""
import window_utils


def _wins(*titles):
    return [{"hwnd": i + 1, "title": t, "process_name": "EXCEL.EXE" if "Excel" in t else "x.exe", "pid": i} for i, t in enumerate(titles)]


def test_못_찾은_창과_비슷한_창을_알려_준다(monkeypatch):
    opened = _wins("주간보고서.xlsx - Excel", "메일 - Outlook", "Book1 - Excel")
    monkeypatch.setattr(window_utils, "find_windows",
                        lambda title, process_name=None, exclude_pid=None: [w for w in opened if title.lower() in w["title"].lower()
                                                                             and (not process_name or w["process_name"] == process_name)])
    monkeypatch.setattr(window_utils, "_all_titled_windows", lambda: opened)
    assert window_utils.similar_window_titles("주간보고서 - Excel", "EXCEL.EXE") == ["주간보고서.xlsx - Excel"]
    # 낱말이 하나도 안 맞으면 같은 프로그램의 창
    assert window_utils.similar_window_titles("월간 정리 - Excel", "EXCEL.EXE") == ["주간보고서.xlsx - Excel", "Book1 - Excel"]
    # 맞는 창은 비슷한 창으로 넣지 않는다, 흔한 낱말(Excel)만으로 아무 창이나 고르지 않는다
    assert window_utils.similar_window_titles("주간보고서.xlsx", None) == []
    assert window_utils.similar_window_titles("Excel", None) == []


def test_엔진의_창을_못_찾음_안내는_화면의_말로():
    import os
    src = open(os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "macro_core.py"), encoding="utf-8").read()
    at = src.index("맞는창 = self._wait_for_bound_window(wb)")
    block = src[at:src.index("raise MacroTriggerException()", src.index("비슷한말", at))]
    assert "바인딩된 창을 찾을 수 없습니다" not in block and "창 기준 좌표는" not in block
    assert "'창 안에서' 창" in block and "비슷한말" in block
