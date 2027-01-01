# SPDX-FileCopyrightText: 2026 ORNel
# SPDX-License-Identifier: GPL-3.0-only
"""구성 점검이 `${비밀:이름}`을 **변수로 착각하지 않는가** (Phase 4.0a).

`${비밀:회사토큰}`은 변수가 아니다. 엔진이 실행 직전에 🔐 자격증명 보관함에서 바꿔 넣는다
(macro_core._expand_placeholders → secret_resolver). 예전 점검은 이것을 일반 변수처럼 세서
"'비밀:회사토큰'을 읽기만 하고 어디에도 만들어 두지 않았습니다"라고 알렸다 - 고칠 방법이
없는 경고다(변수로 만들면 값이 매크로 파일에 평문으로 남는다).

지키는 것:
  - 비밀값 참조는 일반 변수 경고를 받지 않는다
  - 보관함 이름 목록을 아는 곳에서는, 없는 이름에 비밀값 전용 경고를 낸다
  - 보관함을 모르는 곳에서는 있는지 없는지 추측하지 않는다
  - 점검은 **이름만** 다룬다 - 값을 꺼내는 함수는 한 번도 불리지 않는다
"""
import json
import os
import tempfile

import script_format as sf
from backend import credentials as cred_mod
from backend.agent_runtime import AgentRuntime
from backend.agent_workflows import AgentWorkflowStore

빠짐 = "읽기만 하고 어디에도 만들어 두지 않았습니다"
비밀없음 = "🔐 보안 키 보관함에 없습니다"
진짜값 = "S3cret-값-9x!"


def _state(text, variables=None):
    return {
        "actions": {"a": {"type": "paste", "name": "붙여넣기", "source": "text", "text": text}},
        "cycles": [{"name": "작업", "actions": [{"action_id": "a"}]}],
        "global_sequence": [{"type": "cycle", "cycle_index": 0}],
        "conditions": [], "variables": dict(variables or {}),
    }


def _generic(warnings):
    return [w for w in warnings if 빠짐 in w and "비밀:" in w]


def _secret(warnings, 이름=None):
    return [w for w in warnings if 비밀없음 in w and (이름 is None or f"'{이름}'" in w)]


# ---------------------------------------------------------------- 점검 함수
def test_있는_비밀값은_어떤_경고도_받지_않는다():
    경고 = sf.check_state(_state("${비밀:회사토큰}"), known_secrets=["회사토큰"])
    assert _generic(경고) == [] and _secret(경고) == [], 경고


def test_보관함을_알면_없는_비밀값에_전용_경고를_낸다():
    경고 = sf.check_state(_state("${비밀:회사토큰} ${비밀:오타토큰}"), known_secrets=["회사토큰"])
    assert _generic(경고) == [], 경고
    assert _secret(경고, "오타토큰") and not _secret(경고, "회사토큰"), 경고
    assert _secret(sf.check_state(_state("${비밀:회사토큰}"), known_secrets=[]), "회사토큰")


def test_보관함을_모르면_추측하지_않고_변수_경고만_없앤다():
    경고 = sf.check_state(_state("${비밀:회사토큰}"))
    assert _generic(경고) == [] and _secret(경고) == [], 경고


def test_일반_변수와_실행_입력_점검은_B2와_같다():
    for st in (_state("${검색어}"), _state("${횟수}", variables={"횟수": 0}),
               _state("${미정의}"), _state("고정", variables={"안씀": 0})):
        for inputs in (None, ["검색어"]):
            assert sf.check_state(st, runtime_inputs=inputs, known_secrets=["회사토큰"]) == \
                sf.check_state(st, runtime_inputs=inputs), (st, inputs)
    섞임 = sf.check_state(_state("${비밀:회사토큰} ${미정의} ${검색어}"),
                         runtime_inputs=["검색어"], known_secrets=["회사토큰"])
    assert [w for w in 섞임 if 빠짐 in w] == [w for w in 섞임 if "'미정의'" in w and 빠짐 in w] != [], 섞임


# ---------------------------------------------------------------- 실제 보관함으로: 값이 새지 않는가
def _vault():
    root = tempfile.mkdtemp(prefix="ornel_secret_check_")
    vault = cred_mod.CredentialStore(os.path.join(root, "credentials.json"))
    vault.set("회사토큰", 진짜값)

    def 금지(*_a, **_k):
        raise AssertionError("구성 점검이 비밀값을 꺼내려 했습니다")
    vault.get = 금지
    vault.resolve = 금지
    return vault, root


def test_저장소와_AI_목록은_이름만_보고_값을_흘리지_않는다():
    vault, root = _vault()
    원래_풀기 = cred_mod._unprotect
    cred_mod._unprotect = lambda *_a, **_k: (_ for _ in ()).throw(AssertionError("복호화 시도"))
    try:
        store = AgentWorkflowStore(os.path.join(root, "saves"), os.path.join(root, "assets"),
                                   script_module=sf)
        store.secret_names = vault.names
        saved = store.save_simple("로그인", [{"do": "type", "text": "${비밀:회사토큰}"},
                                            {"do": "type", "text": "${비밀:없는토큰}"}])
        source = store.get_source(saved["id"])
        checked = store.validate(source["script"])
        runtime = AgentRuntime(store.saves_dir, store.assets_dir)
        runtime.secret_names = vault.names
        목록 = runtime.list_macros(None)
    finally:
        cred_mod._unprotect = 원래_풀기
    for 결과 in (saved, source, checked):
        assert _generic(결과["warnings"]) == [], 결과["warnings"]
        assert _secret(결과["warnings"], "없는토큰") and not _secret(결과["warnings"], "회사토큰"), 결과["warnings"]
    항목 = next(m for m in 목록 if m["id"] == saved["id"])
    assert _secret(항목["warnings"], "없는토큰") and not _generic(항목["warnings"]), 항목["warnings"]
    전부 = json.dumps([saved, source, checked, 목록], ensure_ascii=False)
    assert 진짜값 not in 전부, "비밀값이 점검 결과에 섞여 나갔습니다"
    assert 진짜값 not in open(os.path.join(store.saves_dir, saved["id"]), encoding="utf-8").read()


def test_보관함을_못_읽으면_모르는_것으로_본다():
    root = tempfile.mkdtemp(prefix="ornel_secret_check_")
    store = AgentWorkflowStore(os.path.join(root, "saves"), os.path.join(root, "assets"),
                               script_module=sf)

    def 고장():
        raise cred_mod.CredentialError("credentials_unreadable", "읽을 수 없음")
    store.secret_names = 고장
    saved = store.save_simple("로그인", [{"do": "type", "text": "${비밀:회사토큰}"}])
    assert _generic(saved["warnings"]) == [] and _secret(saved["warnings"]) == [], saved["warnings"]


def test_서버의_이름_도우미는_실패를_모름으로_돌린다():
    """편집기 검사(스크립트 모드)도 같은 규칙: 못 읽으면 추측하지 않는다. 서버 전체를 띄우지 않고 함수 모양만 본다."""
    src = open(os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                            "backend", "server.py"), encoding="utf-8").read()
    start = src.index("def known_secret_names():")
    body = src[start:src.index("\n\n", start)]
    assert "credentials.names()" in body and "return None" in body, body
    assert ".get(" not in body and "resolve" not in body, "이름 도우미가 값을 꺼내는 함수를 부릅니다"
    assert src.count("check_state(") == src.count("known_secrets=known_secret_names()"), (
        "서버의 편집기 검사 중 보관함 이름을 안 넘기는 곳이 있습니다")
