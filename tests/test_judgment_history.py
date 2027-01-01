# SPDX-FileCopyrightText: 2026 ORNel
# SPDX-License-Identifier: GPL-3.0-only
"""AI 판단 기록과 '졸업' 제안 - 같은 자리에서 늘 같은 답이면 AI 없이 굳힐 수 있다고 알린다.

지키는 것:
  - 실제 실행에서 정해진 답만 남는다(사람 실행·AI 실행 모두). 리허설 답은 남지 않는다.
  - 값 저장은 최소: 예/아니오와 매크로에 적힌 후보는 그대로, 실행 중 만든 후보·숫자·글자는 지문만.
  - 최근 5번 이상이 모두 같을 때만 제안한다. 질문을 바꾸면 기록이 새로 시작된다.
"""
import os
import tempfile

import pytest

from backend.agent_runtime import AgentRuntime
from backend.judgment_desk import HumanJudgmentDesk
from backend.judgment_history import JudgmentHistory, prompt_hash, value_hash
from macro_core import MacroEngine
from tests.test_typed_judgment import CHOICE_STEPS, _macro, _recording_engine, _wait

pytestmark = pytest.mark.filterwarnings("ignore::DeprecationWarning")


def _human_choice_run(folder, answer, records):
    _data, path = _macro(CHOICE_STEPS, folder)
    seen = []
    eng = _recording_engine(seen)
    eng.judgment_record_callback = records.append
    desk = HumanJudgmentDesk()
    eng.human_judgment_callback = desk.publisher(eng, source="사용자 실행")
    assert eng.load_from_file(path)
    eng.macro_name = "주문 처리.ams"
    eng.start_macro()
    pending = _wait(desk.pending)
    desk.answer(pending["request_id"], value=answer)
    _wait(lambda: not eng.is_running)
    return eng


def test_사람_실행에서_정해진_판단이_기록된다():
    records = []
    with tempfile.TemporaryDirectory() as folder:
        _human_choice_run(folder, "#1043", records)
    (rec,) = records
    assert rec["macro"] == "주문 처리" and rec["kind"] == "choice" and rec["label"] == "#1043"   # 확장자는 뗀다
    assert rec["prompt_sha"] == prompt_hash("처리할 주문을 선택해라") and "hash" not in rec


def test_AI가_시작한_실행의_판단도_기록된다():
    records = []
    with tempfile.TemporaryDirectory() as folder:
        _data, path = _macro(CHOICE_STEPS, folder)
        main = MacroEngine()
        main.load_from_file(path)
        main.macro_name = "주문 처리"            # 앱에 열린 파일 - AI가 '지금 열린 매크로'를 돌린다
        runtime = AgentRuntime(folder, os.path.join(folder, "assets"),
                               engine_factory=lambda **kw: _recording_engine([], **kw))
        runtime.judgment_desk = HumanJudgmentDesk()
        runtime.judgment_record_callback = records.append
        run = runtime.start_run("current", main)
        waiting = runtime.wait_for_run(run["run_id"], 5)
        runtime.submit_decision(run["run_id"], waiting["checkpoint"]["checkpoint_id"], value="#1044")
        runtime.wait_for_run(run["run_id"], 5)
    assert [r["label"] for r in records] == ["#1044"]
    assert records[0]["macro"] == "주문 처리"      # 사람 실행과 같은 이름으로 쌓인다("current"가 아니라)


def test_리허설과_실행_중_만든_후보·글자_답은_값을_남기지_않는다():
    records = []
    eng = MacroEngine()
    eng.macro_name = "주문 처리"
    eng.judgment_record_callback = records.append
    cond = {"name": "주문 선택", "agent_prompt": "q"}
    choice = {"type": "choice", "into": "v", "options": ["${후보1}", "고정후보"]}
    eng._record_judgment(cond, choice, ["실행중값표식", "고정후보"], [], "실행중값표식", "connected_agent")
    eng._record_judgment(cond, choice, ["실행중값표식", "고정후보"], [], "고정후보", "connected_agent")
    eng._record_judgment(cond, {"type": "text", "into": "t"}, None, [], "텍스트값표식", "human")
    assert [r.get("label") for r in records] == [None, "고정후보", None]
    assert records[0]["hash"] == value_hash("실행중값표식") and records[2]["hash"] == value_hash("텍스트값표식")
    assert "실행중값표식" not in repr(records) and "텍스트값표식" not in repr(records)
    eng.dry_run = True                                                  # 리허설 답은 가정이다
    eng._record_judgment(cond, {"type": "boolean"}, None, ["예", "아니오"], True, "human")
    assert len(records) == 3


def _rec(value=True, prompt="화면에 완료 안내가 보이나요?", label=None, kind="boolean", **kw):
    rec = {"macro": "보고.ams", "condition": "완료 확인", "prompt_sha": prompt_hash(prompt), "kind": kind,
           "executor": "claude_cli"}
    if kind == "boolean":
        rec.update(value=value, label=label or ("예" if value else "아니오"))
    else:
        rec.update(kw, **({"label": label} if label is not None else {}))
    return rec


COND = [{"cond_type": "image"}, {"cond_type": "agent", "name": "완료 확인", "agent_prompt": "화면에 완료 안내가 보이나요?"}]


def test_최근_다섯_번_이상_모두_같을_때만_졸업을_제안한다():
    hist = JudgmentHistory(tempfile.mkdtemp(prefix="ornel_jh_"))
    for _ in range(4):
        hist.record(_rec(True))
    s = hist.summaries("보고.ams", COND)
    assert list(s) == [1] and s[1]["tally"] == {"예": 4} and s[1]["suggestion"] is None     # 아직 4번
    hist.record(_rec(True))
    s = hist.summaries("보고.ams", COND)[1]
    assert s["same"] and "최근 5번 모두 '예'" in s["suggestion"] and s["executors"] == {"claude_cli": 5}
    hist.record(_rec(False))
    assert hist.summaries("보고.ams", COND)[1]["suggestion"] is None                       # 갈리면 제안하지 않는다
    # 질문을 바꾸면 그 판단은 새 자리다
    assert hist.summaries("보고.ams", [{}, dict(COND[1], agent_prompt="다른 질문")]) == {}
    assert hist.clear("보고.ams", "완료 확인") == 1 and hist.summaries("보고.ams", COND) == {}


def test_늘_같은_후보·같은_글자_답도_고정값으로_바꾸라고_제안한다():
    hist = JudgmentHistory(tempfile.mkdtemp(prefix="ornel_jh_"))
    cond = [{"cond_type": "agent", "name": "완료 확인", "agent_prompt": "q",
             "agent_output": {"type": "choice", "into": "주문", "options": ["#1043", "#1044"]}}]
    for _ in range(5):
        hist.record(_rec(prompt="q", kind="choice", label="#1043"))
    s = hist.summaries("보고.ams", cond)[0]
    assert "'#1043'을(를) 선택했습니다" in s["suggestion"] and "변수 주문" in s["suggestion"]
    hist2 = JudgmentHistory(tempfile.mkdtemp(prefix="ornel_jh_"))
    for _ in range(5):
        hist2.record(_rec(prompt="q", kind="text", hash=value_hash("같은 텍스트")))
    text = [dict(cond[0], agent_output={"type": "text", "into": "주문"})]
    s2 = hist2.summaries("보고.ams", text)[0]
    assert s2["same"] and "같은 답" in s2["suggestion"] and s2["tally"] == {}


def test_저장_안_한_매크로의_판단은_남기지_않고_질문에_변수가_있으면_굳히기를_권하지_않는다():
    from backend.judgment_history import summarize
    records = []
    eng = MacroEngine()
    eng.judgment_record_callback = records.append
    eng._record_judgment({"name": "c", "agent_prompt": "q"}, {"type": "boolean"}, None, [], True, "human")
    assert records == []                                    # 이름 없는 매크로끼리 한 칸에 섞이지 않게
    answers = [{"kind": "boolean", "value": True, "label": "예"}] * 6
    plain = summarize(answers, {"agent_prompt": "로그인돼 있나?"})
    varied = summarize(answers, {"agent_prompt": "${상품}이 품절인가?"})
    assert plain["suggestion"] and not plain["note"]
    assert varied["suggestion"] is None and "변수" in varied["note"] and varied["same"] is True
