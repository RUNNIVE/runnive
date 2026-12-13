# SPDX-FileCopyrightText: 2026 ORNel
# SPDX-License-Identifier: GPL-3.0-only
"""✅ 저장 전 실제 확인 2단계의 전제: 허락 창이 미리 만든 '바뀐 뒤 모습'과 실제로 저장된 파일이 **같은 동작**이어야 한다.

허락 전에 돌려 본 실행은 미리 만든 모습(review_write의 after)의 동작 지문에 기록이 붙는다. 저장 뒤 파일의
동작 지문이 그것과 다르면 그 기록은 새 버전에 붙지 않아 늘 '확인 전'만 보인다 - 그래서 AI 저장의 모든 길
(새로 만들기·덮어쓰기·글로 만들기·고치기·복구 방법 적용·브라우저 기록 저장)에서 둘이 같은지 본다."""

import os
import tempfile

import pytest

import script_format
from backend.agent_workflows import AgentWorkflowStore
from backend.workflow_verifications import behavior_fingerprint

COMMENTED_V1 = '''# 사람이 단 설명
cycle "입력" repeat 1:
    click "확인" at (100, 200)   # 확인 버튼
    wait 1s
sequence repeat 1:
    run cycle "입력"
'''

PATCH = '''version 2

cycle "저장 작업 1" step_wait=0s:
    key "확인" enter
    key "한 번 더" enter
'''


@pytest.fixture()
def store():
    tmp = tempfile.mkdtemp(prefix="ornel_trial_roundtrip_")
    s = AgentWorkflowStore(os.path.join(tmp, "saves"), os.path.join(tmp, "assets"),
                           catalog_path=os.path.join(tmp, "agent_workflows.json"))
    os.makedirs(s.saves_dir, exist_ok=True)
    return s


def _saved_fp(store, filename):
    with open(os.path.join(store.saves_dir, filename), encoding="utf-8") as handle:
        return behavior_fingerprint(script_format.parse_script(handle.read(), assets_dir=store.assets_dir))


def test_간단_단계로_새로_만들기(store):
    steps = [{"do": "type", "text": "${검색어}"}, {"do": "wait_for_text", "text": "완료", "success": True}]
    compiled, script = store.compile_simple("새것", steps, inputs={"검색어": {"type": "string", "required": True}})
    review = store.review_write("새것", text=script, metadata=compiled["metadata"])   # 서버의 미리보기와 같은 호출
    result = store.save_simple("새것", steps, inputs={"검색어": {"type": "string", "required": True}})
    assert behavior_fingerprint(review["after"]) == _saved_fp(store, result["id"])


def test_간단_단계로_덮어쓰기(store):
    store.save_simple("t1", [{"do": "key", "key": "enter"}])
    current = store.get_source("t1.ams")["fingerprint"]
    steps = [{"do": "key", "key": "tab"}, {"do": "wait_for_text", "text": "끝", "success": True}]
    compiled, script = store.compile_simple("t1", steps)
    review = store.review_write("t1", text=script, overwrite=True, expected_fingerprint=current,
                                metadata=compiled["metadata"])
    store.save_simple("t1", steps, overwrite=True, expected_fingerprint=current)
    assert behavior_fingerprint(review["after"]) == _saved_fp(store, "t1.ams")


def test_주석_있는_옛_형식_글로_만들기(store):
    review = store.review_write("글", text=COMMENTED_V1)
    result = store.create("글", COMMENTED_V1)
    assert behavior_fingerprint(review["after"]) == _saved_fp(store, result["id"])


def test_고치기와_복구_방법_적용(store):
    store.save_simple("t1", [{"do": "key", "key": "enter"},
                             {"do": "wait_for_text", "text": "완료", "success": True}])
    current = store.get_source("t1.ams")["fingerprint"]
    review = store.review_write("t1.ams", patch=PATCH, expected_fingerprint=current)
    store.patch("t1.ams", PATCH, expected_fingerprint=current)     # 복구 방법 적용도 같은 patch 길이다
    assert behavior_fingerprint(review["after"]) == _saved_fp(store, "t1.ams")


def test_옛_카탈로그_입력이_본문으로_옮겨지는_고치기(store):
    """본문에 input 줄이 없고 카탈로그에만 입력 규칙이 있던 옛 워크플로 - 저장할 때 본문으로 옮겨 적는다."""
    store.create("옛것", '''version 2

cycle "저장 작업 1" step_wait=0s:
    paste "넣기" text "${검색어}"
''', metadata={"input_schema": {"검색어": {"type": "string", "required": True}}})
    current = store.get_source("옛것.ams")["fingerprint"]
    review = store.review_write("옛것.ams", patch=PATCH.replace("key \"한 번 더\" enter", "paste \"넣기\" text \"${검색어}\""),
                                expected_fingerprint=current)
    store.patch("옛것.ams", PATCH.replace("key \"한 번 더\" enter", "paste \"넣기\" text \"${검색어}\""),
                expected_fingerprint=current)
    assert behavior_fingerprint(review["after"]) == _saved_fp(store, "옛것.ams")
