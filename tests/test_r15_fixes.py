# SPDX-FileCopyrightText: 2026 ORNel
# SPDX-License-Identifier: GPL-3.0-only
"""처음 쓰는 사람 시험 15차(2026-11-23, AI 이어가기·새 PC로 옮기기) - 서버 쪽.

'지금 맞는 창'은 보내기와 **같은 규칙**이어야 의미가 있다 - 보내기(send_to_window)도 matching_windows를 쓰는지 본다."""
import inspect

import backend.prompt_scheduler as ps
import backend.server as server


def test_보내기와_미리보기가_같은_창_찾기를_쓴다():
    assert "matching_windows(window_title, process_name)" in inspect.getsource(ps.send_to_window)
    assert "find_windows" not in inspect.getsource(ps.send_to_window)


def test_지금_맞는_창은_글을_보내지_않고_개수와_제목만(monkeypatch):
    calls = []
    import window_utils
    monkeypatch.setattr(window_utils, "find_windows",
                        lambda title, proc=None, exclude_pid=None: calls.append((title, proc, exclude_pid)) or
                        [{"hwnd": 1, "title": "Claude", "process_name": "claude.exe", "pid": 9}])
    res = server.match_prompt_schedule_window(window_title="Claude", process_name="")
    assert res == {"status": "ok", "count": 1, "windows": [{"title": "Claude", "process_name": "claude.exe"}]}
    assert calls[0][2] is not None, "Ornel 자신은 제외하고 찾는다(전송과 같게)"
    assert server.match_prompt_schedule_window(window_title="  ")["count"] == 0
