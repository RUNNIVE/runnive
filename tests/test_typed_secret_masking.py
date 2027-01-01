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
import copy
import os
import re
import tempfile

import pytest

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
    # 가운데에 Enter·기다리기가 끼어도 이어 본다(2026-12-25: 끊었더니 기다리기 하나 넣은 비밀번호가 통째로 나갔다).
    for between in ([], [{"action_id": "enter"}], [{"type": "trigger", "condition_index": 0}, {"type": "trigger_end"}]):
        shown = copy.deepcopy(data)
        shown["cycles"][0]["actions"][5:5] = between
        masked, count = mask_typed_secrets(shown, ["pass1234"])
        assert count == 8
        assert [masked["actions"][f"k{i}"]["key"] for i in range(10)] == ["x"] + [TYPED_MASK] * 8 + ["y"]
        assert masked["actions"]["enter"]["key"] == "enter"


def _recording(*steps):
    """('d','h') 누름 · ('u','h') 뗌 · ('t','h') 눌렀다 뗌 · ('move',)/('left',)"""
    kinds = {"d": "key_down", "u": "key_up", "t": "key_tap"}
    action = {"type": "record", "coords": [[0, 0]] * len(steps),
              "buttons": [kinds.get(s[0], s[0]) for s in steps], "keys": [s[1] if len(s) > 1 else "" for s in steps]}
    return {"actions": {"r": action}, "cycles": [{"actions": [{"action_id": "r"}]}]}


def _overlapped(text):
    """빠르게 치는 사람: 다음 글자를 누른 뒤에 앞 글자를 뗀다."""
    steps = [("d", text[0])]
    for before, char in zip(text, text[1:]):
        steps += [("d", char), ("u", before)]
    return [*steps, ("u", text[-1])]


def test_빠르게_겹쳐_친_비밀번호는_떼는_쪽_글자까지_가린다():
    data = _recording(("d", "x"), *_overlapped("hunter23")[:1], ("u", "x"), *_overlapped("hunter23")[1:],
                      ("d", "h"), ("u", "h"))
    masked, count = mask_typed_secrets(data, ["hunter23"])
    keys = masked["actions"]["r"]["keys"]
    assert count == 8
    assert keys == ["x", TYPED_MASK, "x"] + [TYPED_MASK] * 15 + ["h", "h"], "비밀번호가 아닌 x·h는 그대로여야 한다"


def test_글자_사이에_마우스_이동이_끼어도_가린다():
    data = _recording(*[step for char in "hunter23" for step in (("t", char), ("move",))])
    masked, count = mask_typed_secrets(data, ["hunter23"])
    assert count == 8 and masked["actions"]["r"]["keys"] == [TYPED_MASK, ""] * 8


@pytest.mark.parametrize("between", [
    [("left",)], [("t", "enter")], [("t", "right alt"), ("t", "right alt")], [("t", "left"), ("t", "right")],
    [("t", "z"), ("t", "backspace")], [("d", "z"), ("d", "y"), ("u", "z"), ("u", "y"), ("t", "backspace"), ("t", "backspace")],
    [("d", "ctrl"), ("t", "v"), ("u", "ctrl")],
])
def test_치다가_다른_입력이_끼어도_가린다(between):
    """다시 누른 칸·한/영·지운 오타·단축키로 끊겼다고 나머지를 그대로 내보내지 않는다. 지운 글자도 함께 가린다."""
    data = _recording(("t", "x"), *[("t", c) for c in "hunt"], *between, *[("t", c) for c in "er23"], ("t", "y"))
    keys = mask_typed_secrets(data, ["hunter23"])[0]["actions"]["r"]["keys"]
    assert (keys[0], keys[-1]) == ("x", "y")
    slipped = [step for step in between if len(step) > 1 and len(step[1]) == 1]
    assert [k for k in keys[1:-1] if len(k) == 1] == [TYPED_MASK] * (8 + len(slipped))


def test_다른_칸에_친_평범한_글은_그대로다():
    """사이를 건너뛰어 이어 보더라도 비밀 값과 같은 글자만 가린다 - 앞뒤 칸의 글, 지우고 다시 친 글, 단축키는 남는다."""
    plain = _recording(*[("t", c) for c in "hunt"], ("left",), *[("t", c) for c in "ed 23 er23"], ("t", "enter"),
                       ("d", "ctrl"), ("t", "a"), ("u", "ctrl"), *[("t", c) for c in "hunter2"], ("t", "backspace"), ("t", "4"))
    masked, count = mask_typed_secrets(plain, ["hunter23"])
    assert count == 0 and masked == plain
    # 떼는 기록이 빠진 Ctrl 뒤에 친 비밀번호는 가린다.
    stuck = _recording(("d", "ctrl"), *[("t", c) for c in "hunter23"])
    assert mask_typed_secrets(stuck, ["hunter23"])[1] == 8


def test_Shift와_함께_누르는_키_액션도_친_글자다():
    data = {"actions": {str(i): {"type": "key_down", "key": c.lower(), "modifiers": ["shift"] if c.isupper() else []}
                        for i, c in enumerate(PASSWORD)},
            "cycles": [{"actions": [{"action_id": str(i)} for i in range(len(PASSWORD))]}]}
    assert mask_typed_secrets(data, [PASSWORD])[1] == len(PASSWORD)
    data["actions"]["0"]["modifiers"] = ["ctrl"]
    assert mask_typed_secrets(data, [PASSWORD])[1] == 0


@pytest.mark.parametrize("how", ["동작으로 분할", "자르기", "자르고 다음 사이클로"])
def test_겹쳐_친_비밀번호를_나누면_다른_조각에_남은_뗌도_가린다(how):
    engine = MacroEngine()
    engine.update_status = lambda _m: None
    # 누른 채인 자리에서는 못 자르므로 자르기는 다 뗀 자리(넷째 글자 뒤)가 있는 녹화로 본다.
    typed = _overlapped("hunter23") if how == "동작으로 분할" else [*_overlapped("hunt"), *_overlapped("er23")]
    record = _recording(("t", "x"), *typed, ("t", "y"))["actions"]["r"]
    engine.actions, engine.action_order = {"r": {"id": "r", "name": "녹화", **record}}, ["r"]
    engine.cycles = [{"name": "c", "actions": [engine._make_cycle_step("r")]}, {"name": "d", "actions": []}]
    if how == "동작으로 분할":
        assert engine.split_record_action(0, 0)
    else:
        assert engine.split_record_action_at(0, 0, 9)[0]
        engine.cycles[0]["actions"].insert(1, {"type": "trigger", "condition_index": 0})
        engine.cycles[0]["actions"].insert(2, {"type": "trigger_end"})
        if how == "자르고 다음 사이클로":
            engine.cycles[1]["actions"].append(engine.cycles[0]["actions"].pop())
    shown = mask_typed_secrets(engine.macro_data_dict(), ["hunter23"])[0]
    used = [step["action_id"] for cycle in shown["cycles"] for step in cycle["actions"] if step.get("action_id")]
    typed = [k for aid in used for k in (shown["actions"][aid].get("keys") or [shown["actions"][aid].get("key", "")]) if k]
    assert typed == ["x"] + [TYPED_MASK] * 16 + ["y"]


@pytest.mark.parametrize("how", ["간단 모드", "동작으로 분할", "자르기"])
def test_나눈_녹화에_흩어진_비밀번호도_가린다(how):
    """간단 모드는 키마다 녹화 조각 하나, 동작 분할은 Shift 조각과 키 액션이 섞이고, 자르기는 녹화가 둘이 된다."""
    password = PASSWORD.lower() if how == "간단 모드" else PASSWORD
    engine, aid = _recorded_engine(password, extra_before="xy")
    if how == "간단 모드":
        assert engine.split_record_action_simple(0, 0)
    elif how == "동작으로 분할":
        assert engine.split_record_action(0, 0)
    else:
        assert engine.split_record_action_at(0, 0, 9)[0]
    masked, _count = mask_typed_secrets(engine.macro_data_dict(), [password])
    typed = ""
    for step in masked["cycles"][0]["actions"]:
        action = masked["actions"].get(step.get("action_id")) or {}
        typed += "".join(k for k in (action.get("keys") or [action.get("key", "")]) if len(k) == 1)
    assert typed == "xy" + TYPED_MASK * len(password)


def test_이_가리기를_쓰는_자리():
    """새로 쓰는 자리가 생기거나 빠지면 여기서 걸린다. 매크로를 밖에 주는 길은 모두 mask_typed_secrets 하나를 지난다."""
    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    found = []
    for folder in ("", "backend"):
        for name in sorted(os.listdir(os.path.join(root, folder))):
            if name.endswith(".py"):
                text = open(os.path.join(root, folder, name), encoding="utf-8-sig").read()
                found += [f"{name}:{hit}" for hit in re.findall(
                    r"(?<!def )\b(mask_typed_secrets\(|credentials\.mask_typed\b|source_masker\(|vault\.scrub\(data)", text)]
    assert sorted(found) == sorted([
        "credentials.py:mask_typed_secrets(",            # scrub: 진단 파일·실패 꾸러미·로그
        "credentials.py:mask_typed_secrets(",            # mask_typed: 아래 둘
        "server.py:credentials.mask_typed",              # AI가 읽는 원문(workflow_store.source_masker)
        "server.py:credentials.mask_typed",              # .ornel 꾸러미
        "server.py:credentials.mask_typed",              # 글 편집기에 붙인 가린 글의 ●를 원래 값으로(밖에 주지 않는다)
        "agent_workflows.py:source_masker(",             # get_source: 원문
        "agent_workflows.py:source_masker(",             # preview_patch: 바뀐 점 요약
        "rehearsal_scene_generation.py:vault.scrub(data",   # 비밀이 섞였으면 그림 만들기를 거절
    ])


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
