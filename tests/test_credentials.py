# SPDX-FileCopyrightText: 2026 ORNel
# SPDX-License-Identifier: GPL-3.0-only
"""자격증명이 저장되고, 실행할 때만 풀리고, 어디로도 새지 않는지."""

import pytest
from macro_core import MacroTriggerException
import json
import os
import tempfile

from backend.credentials import (MASK, CredentialError, CredentialStore,
                                 dpapi_available)

SECRET = "sk-live-9f3c2a7bd41e"
PASSWORD = "P@ssw0rd!매우김"


def _store(folder):
    return CredentialStore(os.path.join(folder, "credentials.json"))


def test_안_쓰면_파일이_생기지_않는다():
    with tempfile.TemporaryDirectory() as folder:
        store = _store(folder)
        assert store.list() == []
        assert not os.path.exists(store.path)


def test_평문이_디스크에_남지_않는다():
    """파일을 통째로 가져가도 값이 보이면 안 된다."""
    if not dpapi_available():
        return
    with tempfile.TemporaryDirectory() as folder:
        store = _store(folder)
        store.set("회사토큰", SECRET, note="사내 API 키")

        raw = open(store.path, encoding="utf-8").read()
        assert SECRET not in raw, "값이 파일에 그대로 남았다"
        entry = json.loads(raw)["credentials"]["회사토큰"]
        assert entry["protected"] is True
        assert entry["value"] != SECRET


def test_저장한_값은_목록에도_상세에도_안_나온다():
    """저장한 본인에게도 다시 안 보여준다 - 화면에 띄우는 순간 스크린샷으로 샌다."""
    with tempfile.TemporaryDirectory() as folder:
        store = _store(folder)
        store.set("회사토큰", SECRET)

        blob = json.dumps(store.list(), ensure_ascii=False)
        assert SECRET not in blob
        assert MASK in blob
        assert SECRET not in json.dumps(store.describe("회사토큰"), ensure_ascii=False)


def test_실행할_때만_실제_값으로_바뀐다():
    with tempfile.TemporaryDirectory() as folder:
        store = _store(folder)
        store.set("회사토큰", SECRET)

        line = 'launch "로그인" args="--token=${비밀:회사토큰}"'
        assert store.referenced_in(line) == ["회사토큰"]
        assert SECRET not in line, "매크로에는 이름만 있어야 한다"
        assert store.resolve(line) == f'launch "로그인" args="--token={SECRET}"'


def test_없는_자격증명을_참조하면_조용히_넘어가지_않는다():
    """조용히 빈 값으로 바꾸면 엉뚱한 인자로 프로그램이 실행된다."""
    with tempfile.TemporaryDirectory() as folder:
        store = _store(folder)
        try:
            store.resolve("args=${비밀:없는이름}")
        except CredentialError as exc:
            assert exc.code == "credential_not_found"
        else:
            raise AssertionError("없는 이름인데 알림 없이 넘어갔다")


def test_값이_섞여_들어와도_마지막에_가려진다():
    """참조만 쓰면 샐 일이 없지만, 사용자가 실수로 값을 직접 적었을 수 있다."""
    with tempfile.TemporaryDirectory() as folder:
        store = _store(folder)
        store.set("회사토큰", SECRET)
        store.set("로그인비번", PASSWORD)

        leaked = {
            "로그": f"요청 실패: token={SECRET} 거부됨",
            "단계": [{"message": f"{PASSWORD} 입력함"}, {"message": "정상"}],
            "숫자": 42,
        }
        cleaned = store.scrub(leaked)
        blob = json.dumps(cleaned, ensure_ascii=False)
        assert SECRET not in blob and PASSWORD not in blob
        assert blob.count(MASK) == 2
        assert cleaned["숫자"] == 42, "숫자는 변경하면 안 된다"
        assert "정상" in blob, "멀쩡한 내용까지 삭제하면 안 된다"


def test_짧은_값은_가리지_않는다():
    """'1234'를 가리기 시작하면 좌표와 시간까지 전부 ●로 바뀌어 로그를 못 쓴다."""
    with tempfile.TemporaryDirectory() as folder:
        store = _store(folder)
        store.set("핀", "1234")
        text = "좌표 (1234, 5678)로 클릭했습니다"
        assert store.scrub(text) == text


def test_삭제하면_참조가_실패해서_조용히_틀리지_않는다():
    with tempfile.TemporaryDirectory() as folder:
        store = _store(folder)
        store.set("회사토큰", SECRET)
        assert store.delete("회사토큰") is True
        assert store.delete("회사토큰") is False
        try:
            store.resolve("${비밀:회사토큰}")
        except CredentialError as exc:
            assert exc.code == "credential_not_found"
        else:
            raise AssertionError("삭제했는데도 풀렸다")


def test_이름_규칙을_지킨다():
    with tempfile.TemporaryDirectory() as folder:
        store = _store(folder)
        for bad, code in ((("", SECRET), "invalid_name"),
                          (("이름{}", SECRET), "invalid_name"),
                          (("x" * 65, SECRET), "invalid_name"),
                          (("정상이름", ""), "empty_secret")):
            try:
                store.set(*bad)
            except CredentialError as exc:
                assert exc.code == code, f"{bad} -> {exc.code}"
            else:
                raise AssertionError(f"잘못된 입력이 통과했다: {bad}")


# ── 새어나갈 수 있는 길목들 ────────────────────────────────────────────────

def test_실행_로그로_나가지_않는다():
    import backend.server as srv

    with tempfile.TemporaryDirectory() as folder:
        saved = srv.credentials
        srv.credentials = _store(folder)
        srv.credentials.set("회사토큰", SECRET)
        try:
            assert SECRET not in srv.scrub_secrets(f"인증 실패: {SECRET}")
            assert MASK in srv.scrub_secrets(f"인증 실패: {SECRET}")
        finally:
            srv.credentials = saved


def test_거르기가_터져도_로그_자체가_사라지지_않는다():
    """가리기 실패가 기록 실패로 번지면 안 된다."""
    import backend.server as srv

    class _Broken:
        def scrub(self, value):
            raise RuntimeError("고장")

    saved = srv.credentials
    srv.credentials = _Broken()
    try:
        assert srv.scrub_secrets("평범한 로그") == "평범한 로그"
    finally:
        srv.credentials = saved


def test_실패_분석_패키지에_값이_안_들어간다():
    """실패 패키지는 사람에게 보내지기도 하고 AI가 읽기도 한다."""
    import time

    from backend import failure_package

    class _FakeEngine:
        actions, conditions, cycles = {}, [], []
        variables, global_sequence = {}, []
        _failure_screenshot = None
        _failure_target_images = []
        is_dirty = staticmethod(lambda: False)

    with tempfile.TemporaryDirectory() as folder:
        store = _store(folder)
        store.set("회사토큰", SECRET)
        now = time.time()
        result = failure_package.build(
            {"at": now, "kind": "action_error", "macro_name": "m", "why": "오류",
             "detail": {"인자": f"--token={SECRET}"}},
            engine=_FakeEngine(),
            execution_log=[{"id": 1, "time": now, "message": f"실행: {SECRET}", "count": 1}],
            data_dir=folder, scrub=store.scrub)

        raw = open(result["failure_json"], encoding="utf-8").read()
        assert SECRET not in raw, "실패 자료에 값이 남았다"
        assert MASK in raw
        report = open(result["report"], encoding="utf-8").read()
        assert SECRET not in report, "사람용 보고서에 값이 남았다"


def test_엔진은_자격증명_저장소를_모른_채로_돈다():
    """macro_core가 암호화도 파일도 모르게 두어야 시험하기 쉽다."""
    import macro_core

    engine = macro_core.MacroEngine()
    assert engine.secret_resolver is None

    seen = []
    engine.secret_resolver = lambda text: seen.append(text) or text.replace(
        "${비밀:토큰}", SECRET)
    engine.update_status = lambda _m: None
    launched = []
    import subprocess
    real = subprocess.Popen
    subprocess.Popen = lambda cmd, *a, **k: launched.append(cmd)
    try:
        engine._launch_program({"name": "테스트", "path": "notepad.exe",
                                "args": "--token=${비밀:토큰}"})
    finally:
        subprocess.Popen = real

    # 해석기는 **참조 하나씩** 받는다(macro_core._expand_placeholders 주석 참고).
    # 예전에는 args 문자열을 통째로 넘겼는데, 같은 문자열에서 `${변수}`도 함께 펼치게 된
    # 뒤로는 그러면 안 된다: 변수에서 펼쳐 나온 글자(화면에서 OCR로 읽었거나 클립보드에서
    # 가져온 남의 글자)에 `${비밀:회사비번}`이 섞여 있으면 그것까지 해석되어, 화면에 글자를
    # 띄우는 것만으로 이 PC의 자격증명을 꺼내갈 수 있다. 한 번만 훑으면 그 길이 없다.
    assert seen == ["${비밀:토큰}"], "실행 직전에 해석되지 않았다"
    assert launched and SECRET in " ".join(launched[0]), "실제 값이 전달되지 않았다"


# ── 자격증명이 **변수로** 새는 길 ────────────────────────────────────────────
#
# 도움말은 두 가지를 약속한다: "매크로에서는 ${비밀:이름}이라고만 적습니다.
# 실행하는 순간에만 실제 값으로 바뀝니다"와 "저장한 값은 다시 보여주지 않습니다 —
# 화면에 띄우는 순간 스크린샷이나 화면 공유로 새기 때문입니다".
#
# 그런데 변수는 **저장되고 보여지는** 값이다. macro_data_dict()에 실려 매크로
# 파일로 저장되고, /api/state로 화면과 AI에게 나가고, 진단 묶음의
# current_macro.json에도 담긴다. 그래서 `${비밀:...}`이 변수로 들어가는 순간
# 위 약속 두 개가 동시에 깨진다.
#
# 실측(고치기 전): 변수에 값 저장(직접 입력)에 `${비밀:회사토큰}`을 적고 실행한 뒤
# 저장하니 매크로 파일 안에 `"토큰": "S3cretPassw0rd-abc123"`이 평문으로 남았다.
def _engine_with_store(folder, seen):
    from macro_core import MacroEngine
    store = _store(folder)
    store.set("회사토큰", SECRET)
    engine = MacroEngine(update_status_callback=seen.append)
    engine.secret_resolver = store.resolve
    return engine


def test_값_담기가_자격증명을_변수에_담지_않는다():
    with tempfile.TemporaryDirectory() as folder:
        seen = []
        engine = _engine_with_store(folder, seen)
        # 도움말의 약속대로 그 액션에서 멈춘다(4차 점검 A5) - 예전엔 거절만 하고 다음 단계로 갔다.
        with pytest.raises(MacroTriggerException):
            engine._capture_value({
                "type": "capture_value", "name": "토큰 저장", "var_name": "토큰",
                "source": "literal", "value": "${비밀:회사토큰}",
            })
        assert "토큰" not in engine.variables, "자격증명이 변수에 저장됐습니다"
        assert any("변수에 저장할 수 없습니다" in m for m in seen), \
            f"거절하면서 이유를 말해주지 않았습니다: {seen}"
        # 원문을 담아두는 것도 답이 아니다 - 나중에 ${변수}로 쓰면 그 글자가
        # 비밀번호 칸에 그대로 입력된다(_expand_placeholders는 한 번만 훑는다).
        assert "${비밀" not in str(engine.variables.get("토큰", "")), \
            "참조 원문을 담아두면 나중에 그 텍스트가 그대로 입력됩니다"


def test_글자_담기도_자격증명을_변수에_담지_않는다():
    with tempfile.TemporaryDirectory() as folder:
        seen = []
        engine = _engine_with_store(folder, seen)
        engine.variables["토큰"] = 0.0
        engine._apply_var_edit({
            "var_edit_name": "토큰", "var_edit_operator": "settext",
            "var_edit_text": "${비밀:회사토큰}",
        })
        assert engine.variables["토큰"] == 0.0, "자격증명이 변수에 저장됐습니다"
        assert any("변수에 저장할 수 없습니다" in m for m in seen)


def test_자격증명이_저장된_매크로_파일에_남지_않는다():
    """가장 되돌릴 수 없는 결과. 매크로 파일은 남에게 보내지고 AI도 읽는다."""
    with tempfile.TemporaryDirectory() as folder:
        engine = _engine_with_store(folder, [])
        with pytest.raises(MacroTriggerException):     # 거절하면 그 액션에서 멈춘다(4차 점검 A5)
            engine._capture_value({
                "type": "capture_value", "name": "토큰 저장", "var_name": "토큰",
                "source": "literal", "value": "${비밀:회사토큰}",
            })
        path = os.path.join(folder, "매크로.json")
        engine.save_to_file(path)
        with open(path, encoding="utf-8") as handle:
            assert SECRET not in handle.read(), \
                "저장한 매크로 파일에 비밀번호가 평문으로 남았습니다"


def test_변수_이름에_비밀이_들어가도_보통_변수는_그대로_동작한다():
    """막느라 멀쩡한 기능을 죽이지 않았는지. `${변수}` 합치기는 계속 돼야 한다."""
    with tempfile.TemporaryDirectory() as folder:
        engine = _engine_with_store(folder, [])
        engine.variables["앞"] = "가"
        engine.variables["뒤"] = "나"
        engine._capture_value({
            "type": "capture_value", "name": "병합", "var_name": "합",
            "source": "literal", "value": "${앞}-${뒤}",
        })
        assert engine.variables["합"] == "가-나"


# ── 가리기(scrub)가 빠르고, 깨져도 원문을 흘리지 않는가 ──────────────────────
def test_가리기가_같은_파일을_두_번_읽지_않는다():
    """실측(고치기 전): 자격증명 10개일 때 상태 메시지 한 줄당 19.9ms,
    파일 읽기 11회. scrub은 상태 메시지 한 줄마다 매크로 스레드에서 불린다."""
    with tempfile.TemporaryDirectory() as folder:
        store = _store(folder)
        for index in range(5):
            store.set(f"자격{index}", f"{SECRET}-{index}")
        store.scrub("워밍업")

        reads = []
        original = CredentialStore._load
        CredentialStore._load = lambda self: (reads.append(1), original(self))[1]
        try:
            for _ in range(20):
                store.scrub("클릭했습니다 (1200, 800)")
        finally:
            CredentialStore._load = original
        assert not reads, f"가리기 한 번에 파일을 {len(reads) / 20:.0f}번씩 다시 읽습니다"


def test_값을_바꾸거나_지우면_가리기가_따라온다():
    """캐시가 낡으면 방금 바꾼 비밀번호가 안 가려진다 - 캐시의 전형적인 사고."""
    with tempfile.TemporaryDirectory() as folder:
        store = _store(folder)
        store.set("토큰", SECRET)
        assert store.scrub(f"값은 {SECRET}") == f"값은 {MASK}"

        new_secret = SECRET + "-변경된값"
        store.set("토큰", new_secret)
        assert store.scrub(f"값은 {new_secret}") == f"값은 {MASK}", \
            "방금 변경한 값이 안 가려집니다"

        store.delete("토큰")
        assert store.scrub(f"값은 {new_secret}") == f"값은 {new_secret}", \
            "삭제한 값을 계속 가리면 멀쩡한 로그가 ●로 덮입니다"


def test_자격증명_파일이_깨져도_원문을_흘리지_않는다():
    """scrub은 로그가 나가는 길목이다. 여기서 예외가 나거나 원문을 그대로
    돌려주면, 가리기가 있으나 마나가 된다."""
    with tempfile.TemporaryDirectory() as folder:
        store = _store(folder)
        store.set("토큰", SECRET)
        store.scrub("한 번 읽어둔다")
        with open(store.path, "w", encoding="utf-8") as handle:
            handle.write("{깨진 JSON")
        assert store.scrub(f"값은 {SECRET}") == f"값은 {MASK}", \
            "파일이 깨졌다고 비밀번호를 그대로 흘렸습니다"


def test_저장은_디스크에_확정한_뒤_갈아끼운다():
    """flush+fsync가 없으면 전원이 나갔을 때 이름은 새 파일인데 속이 빈 상태가
    남는다 - 저장해둔 비밀번호가 통째로 사라진다."""
    source = open("backend/credentials.py", encoding="utf-8").read()
    body = source[source.index("def _save"):source.index("def _save") + 1800]
    body = "\n".join(line for line in body.splitlines()
                     if not line.strip().startswith("#"))   # 주석에 걸리지 않게
    assert "flush()" in body and "fsync(" in body, \
        "자격증명 저장이 디스크에 확정되지 않고 이름만 변경합니다"
