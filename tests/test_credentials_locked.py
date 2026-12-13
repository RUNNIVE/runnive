# SPDX-FileCopyrightText: 2026 ORNel
# SPDX-License-Identifier: GPL-3.0-only
"""다른 PC·다른 Windows 계정에서 저장한 자격증명을 **미리** 알려 주는가 (3차 점검 A3).

DPAPI로 잠근 값은 저장한 계정에서만 풀린다. 파일을 옮겨 오면 이름은 목록에 보이는데 값은 못 쓴다 -
예전에는 매크로가 그 자리에 가서야 멈췄다. 지키는 것:
  - 보관함이 풀 수 없는 이름을 안다(값은 돌려주지 않는다)
  - 목록이 그 이름을 '쓸 수 없음'으로 표시한다
  - 구성 점검이 '없음'과 다른 말로 경고한다
"""
import json
import os
import tempfile

import script_format as sf
from backend.agent_workflows import AgentWorkflowStore
from backend.credentials import CredentialError, CredentialStore, dpapi_available

풀수없음 = "이 PC에서 풀 수 없습니다"


def _store_with_foreign_entry(folder):
    store = CredentialStore(os.path.join(folder, "credentials.json"))
    store.set("내토큰", "my-own-value-123")
    # 다른 계정이 잠근 값처럼: protected인데 이 계정으로는 풀리지 않는 덩어리.
    payload = json.load(open(store.path, encoding="utf-8"))
    payload["credentials"]["옮겨온토큰"] = {
        "name": "옮겨온토큰", "note": "", "protected": True,
        "value": "AQAAANCMnd8BFdERjHoAwE/Cl+sBAAAA" + "A" * 40, "updated_at": 1.0}
    json.dump(payload, open(store.path, "w", encoding="utf-8"), ensure_ascii=False)
    return store


def _state(text):
    return {
        "actions": {"a": {"type": "paste", "name": "붙여넣기", "source": "text", "text": text}},
        "cycles": [{"name": "작업", "actions": [{"action_id": "a"}]}],
        "global_sequence": [{"type": "cycle", "cycle_index": 0}],
        "conditions": [], "variables": {},
    }


def test_풀_수_없는_이름을_알고_목록이_표시한다():
    if not dpapi_available():
        return
    with tempfile.TemporaryDirectory() as folder:
        store = _store_with_foreign_entry(folder)
        assert store.locked_names() == ["옮겨온토큰"]
        rows = {row["name"]: row for row in store.list()}
        assert rows["옮겨온토큰"]["usable"] is False
        assert rows["내토큰"]["usable"] is True
        assert "value" not in rows["옮겨온토큰"]
        try:
            store.get("옮겨온토큰")
            raise AssertionError("풀 수 없는 값이 풀렸다")
        except CredentialError as exc:
            assert exc.code == "credential_locked"


def test_다시_저장하면_풀_수_있게_된다():
    if not dpapi_available():
        return
    with tempfile.TemporaryDirectory() as folder:
        store = _store_with_foreign_entry(folder)
        assert store.locked_names() == ["옮겨온토큰"]
        store.set("옮겨온토큰", "new-value-on-this-pc")
        assert store.locked_names() == []


def test_구성_점검이_없음과_다르게_말한다():
    경고 = sf.check_state(_state("${비밀:옮겨온토큰} ${비밀:내토큰}"),
                        known_secrets=["옮겨온토큰", "내토큰"], locked_secrets=["옮겨온토큰"])
    잠김 = [w for w in 경고 if 풀수없음 in w]
    assert len(잠김) == 1 and "'옮겨온토큰'" in 잠김[0], 경고
    assert not [w for w in 경고 if "자격증명에 없습니다" in w], 경고
    # 쓰지 않는 잠긴 이름은 말하지 않는다
    assert not [w for w in sf.check_state(_state("${비밀:내토큰}"), known_secrets=["옮겨온토큰", "내토큰"],
                                          locked_secrets=["옮겨온토큰"]) if 풀수없음 in w]


def test_AI_저장_점검도_잠긴_이름을_받는다():
    with tempfile.TemporaryDirectory() as folder:
        store = AgentWorkflowStore(os.path.join(folder, "saves"), os.path.join(folder, "assets"),
                                   catalog_path=os.path.join(folder, "catalog.json"))
        store.secret_names = lambda: ["옮겨온토큰"]
        store.secret_locked_names = lambda: ["옮겨온토큰"]
        경고 = store._check_state(_state("${비밀:옮겨온토큰}"))
        assert [w for w in 경고 if 풀수없음 in w], 경고


def test_서버의_꾸러미_점검은_잠긴_이름을_없는_것으로_본다(monkeypatch):
    from backend import server
    monkeypatch.setattr(server.credentials, "names", lambda: ["옮겨온토큰", "내토큰"])
    monkeypatch.setattr(server.credentials, "locked_names", lambda: ["옮겨온토큰"])
    assert server.usable_secret_names() == ["내토큰"]
    assert server.locked_secret_names() == ["옮겨온토큰"]
