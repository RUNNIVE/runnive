# SPDX-FileCopyrightText: 2026 ORNel
# SPDX-License-Identifier: GPL-3.0-only
"""🕘 버전 미리보기(2026-11-22 처음 쓰는 사람 시험 13차 b - '저장 전 · 233줄'만 보여 어느 판이 원래 것인지 모르고 눌렀다)."""
import json

import backend.server as server
import script_format


def _macro(text):
    return {"actions": {"a": {"id": "a", "name": "출근 입력", "type": "paste", "text": text}},
            "action_order": ["a"], "conditions": [], "cycles": [{"name": "c1", "actions": [{"action_id": "a"}]}],
            "global_sequence": [{"type": "cycle", "cycle_index": 0}], "global_loop_mode": "count", "global_loop_count": 1}


def test_붙여넣을_글이_바뀐_것을_말한다():
    d = script_format.diff_states(_macro("퇴근합니다 ㅋㅋ"), _macro("출근 완료"))
    assert d["바뀜"]["액션"] == [{"이름": "출근 입력", "무엇": "텍스트 '퇴근합니다 ㅋㅋ' → '출근 완료'"}]


def test_되돌리면_달라지는_것과_그_판의_요약(monkeypatch, tmp_path):
    (tmp_path / "출근기록.json").write_text(json.dumps(_macro("퇴근합니다 ㅋㅋ"), ensure_ascii=False), encoding="utf-8")
    monkeypatch.setattr(server, "SAVES_DIR", str(tmp_path))

    class _Versions:
        def read(self, name, version_id):
            assert (name, version_id) == ("출근기록.json", "v1")
            return json.dumps(_macro("출근 완료"), ensure_ascii=False)
    monkeypatch.setattr(server, "workflow_versions", _Versions())
    res = server.preview_macro_version("출근기록.json", "v1")
    assert res["status"] == "ok" and res["summary"] == "출근 입력"
    assert res["lines"] == ["✏️ 출근 입력: 텍스트 '퇴근합니다 ㅋㅋ' → '출근 완료'"] and res["same"] is False
    # 같은 판이면 같다고
    (tmp_path / "출근기록.json").write_text(json.dumps(_macro("출근 완료"), ensure_ascii=False), encoding="utf-8")
    assert server.preview_macro_version("출근기록.json", "v1")["same"] is True


def test_틀린_이름과_못_읽는_판(monkeypatch):
    assert server.preview_macro_version("../x.json", "v1")["status"] == "error"

    class _Broken:
        def read(self, name, version_id):
            return "{깨짐"
    monkeypatch.setattr(server, "workflow_versions", _Broken())
    assert server.preview_macro_version("a.json", "v1")["status"] == "error"
