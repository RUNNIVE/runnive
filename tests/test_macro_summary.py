# SPDX-FileCopyrightText: 2026 ORNel
# SPDX-License-Identifier: GPL-3.0-only
"""📄 저장된 작업 '전체 보기'의 한 줄 요약(2026-11-22 처음 쓰는 사람 시험 13차 b - 무엇을 하는 작업인지 하나씩 열어 봐야 알았다)."""
import backend.server as server


def _data(**over):
    data = {
        "actions": {"a": {"name": "메모장 열기", "type": "launch"}, "b": {"name": "", "type": "paste"},
                    "c": {"name": "출근 알림", "type": "notify"}},
        "conditions": [{"cond_type": "time", "time_mode": "daily", "scheduled_time": "07:50:00", "weekdays": [0, 1, 2, 3, 4]}],
        "cycles": [{"name": "c1", "actions": [{"action_id": "a"}, {"action_id": "b"}, {"action_id": "c"}]}],
        "global_sequence": [{"type": "trigger", "condition_index": 0}, {"type": "cycle", "cycle_index": 0}],
        "global_loop_mode": "infinite",
    }
    data.update(over)
    return data


def test_정한_시각과_줄_이름():
    assert server.macro_summary(_data()) == "평일 07:50 · 메모장 열기 → 텍스트 붙여넣기 → 출근 알림"


def test_시각_없이_무한이면_뒤에_말하고_길면_줄인다():
    acts = {str(i): {"name": f"줄{i}", "type": "single"} for i in range(6)}
    data = _data(actions=acts, conditions=[], cycles=[{"actions": [{"action_id": str(i)} for i in range(6)]}],
                 global_sequence=[{"type": "cycle", "cycle_index": 0}])
    assert server.macro_summary(data) == "줄0 → 줄1 → 줄2 → 줄3 외 2개 · 중지할 때까지 반복"


def test_꺼둔_줄_빈_매크로_깨진_파일():
    data = _data()
    data["cycles"][0]["actions"][1]["enabled"] = False
    assert "붙여넣기" not in server.macro_summary(data)
    assert "추가한 액션이 없습니다" in server.macro_summary(_data(cycles=[{"actions": []}]))
    waits = _data(conditions=[{"cond_type": "image", "name": "로그인 화면"}], global_sequence=[{"type": "cycle", "cycle_index": 0}],
                  cycles=[{"actions": [{"type": "trigger", "cond_index": 0}]}])
    assert server.macro_summary(waits).startswith("조건 '로그인 화면' 대기")
    assert server.macro_summary(None) == ""


def test_목록은_파일을_바꿨을_때만_다시_읽는다(monkeypatch, tmp_path):
    (tmp_path / "출근.json").write_text("{}", encoding="utf-8")
    monkeypatch.setattr(server, "SAVES_DIR", str(tmp_path))
    monkeypatch.setattr(server, "_MACRO_SUMMARY_CACHE", {})
    reads = []

    class _Runtime:
        def describe_run_target(self, name, engine):
            reads.append(name)
            return {"data": _data()}
    monkeypatch.setattr(server, "agent_runtime", _Runtime())
    assert server.recent_summaries()["summaries"]["출근.json"].startswith("평일 07:50")
    server.recent_summaries()
    assert reads == ["출근.json"], "변경되지 않은 파일을 다시 읽었다"
