# SPDX-FileCopyrightText: 2026 ORNel
# SPDX-License-Identifier: GPL-3.0-only
"""✅ 확인 기록(backend/workflow_verifications.py) - 저장 전 실제 확인 1단계."""

import json
import os
import tempfile

import script_format
from backend.workflow_verifications import (
    BehaviorFingerprintCache, WorkflowVerificationStore, behavior_fingerprint,
)

SCRIPT = '''version 2
input "검색어" type=text required
variable "결과" text=""
cycle "찾기":
    paste "추가" text "${검색어}"
sequence repeat 1:
    run cycle "찾기"
'''

SCRIPT_COMMENTED = '''# 주문 찾기 매크로 - 사용자가 단 설명
version 2
input "검색어" type=text required

variable "결과" text=""   # 결과를 저장한다
cycle "찾기":
    # 검색란에 추가
    paste "추가" text "${검색어}"
sequence repeat 1:
    run cycle "찾기"
'''

SCRIPT_CHANGED = SCRIPT.replace('text "${검색어}"', 'text "${검색어} 주문"')


def _parse(text):
    return script_format.parse_script(text, assets_dir=tempfile.mkdtemp(prefix="ornel_verify_"))


def _store(clock=None):
    folder = tempfile.mkdtemp(prefix="ornel_verify_store_")
    times = iter(range(1, 10_000))
    return WorkflowVerificationStore(
        os.path.join(folder, "workflow_verifications.json"),
        clock=clock or (lambda: float(next(times))))


def test_주석과_빈줄만_다르면_동작_지문이_같다():
    assert behavior_fingerprint(_parse(SCRIPT)) == behavior_fingerprint(_parse(SCRIPT_COMMENTED))


def test_하는_일이_바뀌면_동작_지문도_바뀐다():
    assert behavior_fingerprint(_parse(SCRIPT)) != behavior_fingerprint(_parse(SCRIPT_CHANGED))


def test_ams와_같은_내용의_json은_같은_지문():
    data = _parse(SCRIPT)
    assert behavior_fingerprint(json.loads(json.dumps(data, ensure_ascii=False))) == behavior_fingerprint(data)


def test_네_가지_상태():
    store = _store()
    fp = "b:1"
    assert store.state_for("주문.ams", fp)["state"] == "unverified"
    store.record("주문.ams", fp, status="completed")
    assert store.state_for("주문.ams", fp)["label"] == "끝까지만"
    store.record("주문.ams", fp, status="verification_failed",
                 conditions=[{"name": "저장 완료", "passed": False, "error": "화면 텍스트 원문"}])
    state = store.state_for("주문.ams", fp)
    assert state["state"] == "failed" and state["label"] == "최근 실패"
    assert state["conditions"] == [{"name": "저장 완료", "passed": False}]   # 오류 원문은 남기지 않는다
    store.record("주문.ams", fp, status="succeeded", conditions=[{"name": "저장 완료", "passed": True}],
                 duration_seconds=38.24)
    state = store.state_for("주문.ams", fp)
    assert state["state"] == "verified" and state["label"] == "확인됨"
    assert state["duration_seconds"] == 38.2


def test_다른_버전의_기록은_섞이지_않는다():
    store = _store()
    store.record("주문.ams", "b:old", status="succeeded")
    assert store.state_for("주문.ams", "b:new")["state"] == "unverified"
    assert store.state_for("주문.AMS", "b:old")["state"] == "verified"   # 이름 대소문자는 같은 파일


def test_정지와_리허설_같은_상태는_기록하지_않는다():
    store = _store()
    assert store.record("주문.ams", "b:1", status="stopped") is None
    assert store.record("주문.ams", "b:1", status="starting") is None
    assert not os.path.exists(store.path)       # 쓸 때만 파일이 생긴다


def test_입력값_내용은_남지_않는다():
    store = _store()
    store.record("주문.ams", "b:1", status="succeeded", input_names=["검색어", "비밀번호"])
    with open(store.path, encoding="utf-8") as handle:
        text = handle.read()
    assert "검색어" in text and "hunter2" not in text
    assert json.loads(text)["workflows"]["주문.ams"]["b:1"][0]["input_names"] == ["검색어", "비밀번호"]


def test_상한을_넘으면_오래된_것부터_버린다():
    store = _store()
    store.MAX_PER_FINGERPRINT, store.MAX_FINGERPRINTS, store.MAX_WORKFLOWS = 2, 2, 2
    for _ in range(3):
        store.record("a.ams", "b:1", status="completed")
    store.record("a.ams", "b:2", status="completed")
    store.record("a.ams", "b:3", status="succeeded")
    store.record("b.ams", "b:1", status="completed")
    store.record("c.ams", "b:1", status="completed")
    with open(store.path, encoding="utf-8") as handle:
        workflows = json.load(handle)["workflows"]
    assert set(workflows) == {"b.ams", "c.ams"}          # 가장 오래 전에 쓰인 a부터 버림
    store.record("c.ams", "b:1", status="failed")
    store.record("c.ams", "b:1", status="succeeded")
    with open(store.path, encoding="utf-8") as handle:
        assert len(json.load(handle)["workflows"]["c.ams"]["b:1"]) == 2


def test_망가진_파일에서도_터지지_않는다():
    store = _store()
    with open(store.path, "w", encoding="utf-8") as handle:
        json.dump({"version": 1, "workflows": {"a.ams": 3, "b.ams": {"b:1": "x"}}}, handle)
    assert store.state_for("a.ams", "b:1")["state"] == "unverified"
    store.record("a.ams", "b:1", status="succeeded")
    assert store.state_for("a.ams", "b:1")["state"] == "verified"


def test_지문_캐시는_같은_바이트를_다시_해석하지_않는다():
    calls = []

    def parse(filename, raw):
        calls.append(filename)
        return _parse(raw.decode("utf-8"))

    cache = BehaviorFingerprintCache(parse)
    first = cache.for_bytes("주문.ams", SCRIPT.encode("utf-8"))
    again = cache.for_bytes("주문.ams", SCRIPT.encode("utf-8"))
    assert first == again == behavior_fingerprint(_parse(SCRIPT))
    assert len(calls) == 1
    assert cache.for_bytes("망가짐.ams", b"cycle \xff") is None
