# SPDX-FileCopyrightText: 2026 ORNel
# SPDX-License-Identifier: GPL-3.0-only
"""녹화로 한 글자씩 저장된 비밀번호를 내보내는 사본에서 가린다 (3차 점검 E8).

녹화는 친 글자를 한 글자씩 저장한다. 글자 그대로 찾는 가리기는 그 비밀번호를 못 봐서 꾸러미·진단 파일·AI가
읽는 원문(get_source)에 그대로 나갔다. 지키는 것:
  - 녹화 액션의 키 목록과, 사이클에 줄지은 한 글자 키 액션 둘 다 이어 붙여 본다(Shift는 끊지 않는다)
  - 저장된 값과 같은 글자만 ●로 바꾸고, 원본 매크로는 건드리지 않는다
  - 짧은 값(6자 미만)·다른 글자는 그대로 둔다
  - scrub(진단 파일이 거치는 길)과 AI 원문이 이 가리기를 쓴다
"""
import os
import tempfile

from backend import credentials as cred_mod
from backend.credentials import TYPED_MASK, mask_typed_secrets
from macro_core import MacroEngine

PASSWORD = "Hunter2pw"


def _recorded_engine(text, extra_before="", extra_after=""):
    engine = MacroEngine()
    engine.update_status = lambda _m: None
    steps = [{"type": "left", "x": 5, "y": 5, "duration_ms": 30, "path": None, "timestamp": 0.0}]
    t = 0.1
    for char in extra_before + text + extra_after:
        if char.isupper():
            steps.append({"type": "key_down", "key": "shift", "x": 0, "y": 0, "duration_ms": 0, "path": None, "timestamp": t})
        steps.append({"type": "key_tap", "key": char.lower() if char.isupper() else ("space" if char == " " else char),
                      "x": 0, "y": 0, "duration_ms": 40, "path": None, "timestamp": t + 0.01})
        if char.isupper():
            steps.append({"type": "key_up", "key": "shift", "x": 0, "y": 0, "duration_ms": 0, "path": None, "timestamp": t + 0.02})
        t += 0.1
    engine._pending_record_steps = steps
    aid = engine.commit_recording()
    return engine, aid


def test_녹화_액션_안의_비밀번호를_가린다():
    engine, aid = _recorded_engine(PASSWORD, extra_before="id ", extra_after="!")
    data = engine.macro_data_dict()
    masked, count = mask_typed_secrets(data, [PASSWORD])
    keys = masked["actions"][aid]["keys"]
    assert count == len(PASSWORD)
    typed = [k for k in keys if k not in ("", "shift")]
    assert typed.count(TYPED_MASK) == len(PASSWORD)
    assert "i" in keys and "!" in keys                      # 비밀번호가 아닌 글자는 그대로
    assert engine.actions[aid]["keys"].count(TYPED_MASK) == 0   # 원본은 그대로


def test_줄지은_한_글자_키_액션도_가린다():
    data = {"actions": {}, "cycles": [{"name": "c", "actions": []}], "conditions": [], "global_sequence": []}
    for index, char in enumerate("x" + "pass1234" + "y"):
        aid = f"k{index}"
        data["actions"][aid] = {"type": "key_down", "key": char, "modifiers": []}
        data["cycles"][0]["actions"].append({"action_id": aid, "loop_mode": "once", "loop_count": 1})
    data["actions"]["enter"] = {"type": "key_down", "key": "enter", "modifiers": []}
    data["cycles"][0]["actions"].insert(5, {"action_id": "enter"})     # 가운데에 Enter가 끼면 이어지지 않는다
    masked, count = mask_typed_secrets(data, ["pass1234"])
    assert count == 0, "Enter 너머까지 이어 붙였다"
    data["cycles"][0]["actions"].pop(5)
    masked, count = mask_typed_secrets(data, ["pass1234"])
    assert count == 8
    assert [masked["actions"][f"k{i}"]["key"] for i in range(10)] == ["x"] + [TYPED_MASK] * 8 + ["y"]


def test_짧은_값과_다른_글자는_그대로다():
    engine, _aid = _recorded_engine("hello world")
    data = engine.macro_data_dict()
    assert mask_typed_secrets(data, ["12345"])[1] == 0           # 6자 미만은 보지 않는다
    assert mask_typed_secrets(data, ["secret99"])[1] == 0


def test_scrub과_AI_원문이_가린다():
    if not cred_mod.dpapi_available():
        return
    with tempfile.TemporaryDirectory() as folder:
        store = cred_mod.CredentialStore(os.path.join(folder, "credentials.json"))
        store.set("사내", PASSWORD)
        engine, aid = _recorded_engine(PASSWORD)
        scrubbed = store.scrub(engine.macro_data_dict())
        assert TYPED_MASK in scrubbed["actions"][aid]["keys"]

        from backend.agent_workflows import AgentWorkflowStore
        saves = os.path.join(folder, "saves")
        workflows = AgentWorkflowStore(saves, os.path.join(folder, "assets"),
                                       catalog_path=os.path.join(folder, "catalog.json"))
        os.makedirs(saves, exist_ok=True)
        engine.save_to_file(os.path.join(saves, "녹화.json"))
        plain = workflows.get_source("녹화.json")
        assert not plain.get("masked")
        workflows.source_masker = store.mask_typed
        workflows.source_scrub = store.scrub
        shown = workflows.get_source("녹화.json")
        assert shown.get("masked") is True
        assert TYPED_MASK in shown["script"]
        assert shown["fingerprint"] == plain["fingerprint"]       # 고치기 확인용 지문은 원본 그대로
        assert any("●로 가렸습니다" in w for w in shown["warnings"])
