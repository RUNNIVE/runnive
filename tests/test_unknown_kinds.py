# SPDX-FileCopyrightText: 2026 ORNel
# SPDX-License-Identifier: GPL-3.0-only
"""모르는 **액션 종류**·**조건 종류**를 조용히 넘기지 않는가.

둘 다 사용자가 화면에서 고르는 닫힌 목록이지만, 저장 파일에는 무엇이든 들어갈 수 있다
- 손으로 고친 .json, 예전 버전에서 쓰던 이름, AI가 쓴 매크로의 오타.

예전에는 둘 다 **아무 말 없이** 지나갔다:
  - 모르는 액션: 아무 일도 안 하는데 실행 기록에는 한 칸을 차지한다. 사용자에게는
    "한 단계만 안 먹는다"로 보이고, 어느 단계인지도 왜인지도 알 수 없다.
  - 모르는 조건: 영원히 거짓이 된다. 그 조건을 기다리는 트리거는 영영 안 걸리는데,
    화면의 조건 목록에는 멀쩡히 적혀 있어서 짚을 단서가 없다.

형제들(반복 방식·대기 방식·트리거 동작·없는 변수)은 이미 모르는 값을 만나면 말해준다.
"""
import macro_core
from macro_core import MacroEngine


class _엔진:
    def __enter__(self):
        self.e = MacroEngine()
        self.말한것 = []
        self.e.update_status = lambda m: self.말한것.append(str(m))
        self.e.is_running = True
        self.e.use_antiban = False
        self.e._resolve_background_context = lambda a: None
        self._원래 = macro_core.pyautogui

        class _아무것도안함:
            def __getattr__(self, n):
                return lambda *a, **k: None

        macro_core.pyautogui = _아무것도안함()
        return self

    def __exit__(self, *e):
        macro_core.pyautogui = self._원래
        return False

    def 안내(self):
        return [m for m in self.말한것 if "알 수 없어" in m]


def _액션(atype):
    return {"id": "A", "name": "시험액션", "type": atype, "coords": [(5, 5)],
            "interval": 0.0, "interval_unit": "s", "loop_mode": "once", "loop_count": 1}


def _화면():
    from PIL import Image
    return Image.new("RGB", (60, 40), (30, 60, 90))


# ── 액션 종류 ────────────────────────────────────────────────────────────────
def test_모르는_액션_종류를_말해준다():
    with _엔진() as E:
        E.e._execute_single_action(_액션("모르는것"))
    assert E.안내(), "알림 없이 건너뛰었습니다"
    assert "시험액션" in E.안내()[0], "어느 액션인지 안 알려줍니다: %s" % E.안내()[0]
    assert "건너뜁니다" in E.안내()[0], "무엇을 했는지 안 알려줍니다: %s" % E.안내()[0]


def test_모르는_액션은_실패로도_남는다():
    """실행이 끝난 뒤 "왜 안 됐지"를 되짚을 수 있어야 한다."""
    with _엔진() as E:
        E.e._execute_single_action(_액션("clik"))
        실패 = E.e.last_failure
    assert 실패 and 실패["kind"] == "unknown_action_type", 실패


def test_빈값이나_None도_잡는다():
    for atype in ("", None, "SINGLE", 0):
        with _엔진() as E:
            E.e._execute_single_action(_액션(atype))
        assert E.안내(), "%r 을(를) 알림 없이 넘겼습니다" % (atype,)


def test_아는_액션은_말없이_지나간다():
    """검사를 넣느라 멀쩡한 실행에 경고가 끼면 실행 로그가 쓸모없어진다."""
    with _엔진() as E:
        E.e._execute_single_action(_액션("single"))
        E.e._execute_single_action(_액션("right"))
    assert not E.안내(), "멀쩡한 액션에 헛경고가 붙습니다: %s" % E.말한것


def test_모르는_액션이_매크로를_멈추지는_않는다():
    """한 액션의 종류가 틀렸다고 전체를 세우면, 나머지 멀쩡한 단계까지 못 돈다."""
    with _엔진() as E:
        E.e._execute_single_action(_액션("모르는것"))
        assert E.e.is_running is True


def test_같은_오타는_한_번만_알린다():
    """반복 50회짜리 액션이면 같은 줄이 50번 뜬다 - 실행 로그가 그것으로 덮인다."""
    with _엔진() as E:
        for _ in range(8):
            E.e._execute_single_action(_액션("모르는것"))
    assert len(E.안내()) == 1, E.안내()


# ── 조건 종류 ────────────────────────────────────────────────────────────────
def test_모르는_조건_종류를_말해준다():
    with _엔진() as E:
        결과 = E.e._evaluate_single_condition(
            {"name": "시험조건", "cond_type": "iamge"}, _화면(), "")
    assert 결과 is False
    assert E.안내(), "알림 없이 거짓으로 뒀습니다 - 트리거가 계속 감지되지 않습니다"
    assert "시험조건" in E.안내()[0], E.안내()[0]


def test_쓸_수_있는_조건_종류를_같이_알려준다():
    with _엔진() as E:
        E.e._evaluate_single_condition(
            {"name": "시험조건", "cond_type": "iamge"}, _화면(), "")
    안내 = E.안내()[0]
    for 종류 in macro_core.CONDITION_TYPES:
        assert 종류 in 안내, "사용할 수 있는 값에 %s가 없습니다: %s" % (종류, 안내)


def test_아는_조건_종류는_말없이_판정한다():
    with _엔진() as E:
        for 종류 in ("image", "text", "variable", "signal", "time"):
            E.e._evaluate_single_condition({"name": "c", "cond_type": 종류}, _화면(), "")
    assert not E.안내(), "멀쩡한 조건에 헛경고가 붙습니다: %s" % E.말한것


def test_화면이_없을_때는_헛경고를_안_낸다():
    """이미지·텍스트 조건은 화면이 아직 없으면 판정을 건너뛴다 - 정상 경로다."""
    with _엔진() as E:
        for 종류 in ("image", "text"):
            E.e._evaluate_single_condition({"name": "c", "cond_type": 종류}, None, "")
    assert not E.안내(), E.말한것


def test_조건_종류_목록이_실제_갈래와_같다():
    """상수만 고치고 갈래를 빠뜨리면, 그 종류는 통과는 하는데 아무 판정도 안 한다."""
    import io
    import os
    import re
    with io.open(os.path.join(os.getcwd(), "macro_core.py"),
                 encoding="utf-8", newline="") as f:
        src = f.read()
    시작 = src.index("def _evaluate_single_condition")
    끝 = src.index("\n    def ", 시작 + 10)
    갈래 = set(re.findall(r'c_type == "(\w+)"', src[시작:끝]))
    assert 갈래 == set(macro_core.CONDITION_TYPES), (
        "갈래와 목록이 다릅니다. 갈래에만=%s, 목록에만=%s"
        % (sorted(갈래 - set(macro_core.CONDITION_TYPES)),
           sorted(set(macro_core.CONDITION_TYPES) - 갈래)))
