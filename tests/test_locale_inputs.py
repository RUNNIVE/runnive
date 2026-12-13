# SPDX-FileCopyrightText: 2026 ORNel
# SPDX-License-Identifier: GPL-3.0-only
"""다른 나라 Windows에서도 숫자·키·글자 코드가 맞게(4차 점검 '다른 나라 Windows').

- 변수 조건: float()이 받는 것은 다 숫자로 견줘 '007' == '7', 17자리 주문번호 둘이 같다고 나왔다.
- 숫자만 뽑기: "A-1234" → -1234, "△1,234"(회계 음수) → 1234, "１，２３４円" → 1.
- 키보드 액션: '@'가 '2' 키로 나갔다(keyboard 라이브러리가 Shift를 버린다).
- 파일 자동 읽기·명령 출력: 두 번째 후보가 cp949로 고정돼 일본어 PC 글자가 깨진 한글로 들어갔다.
"""
import macro_core
import window_utils
from macro_core import MacroEngine, plain_number, types_as_character


def test_평범한_십진수만_숫자로_본다():
    assert plain_number("7") == 7.0 and plain_number(" -12.50 ") == -12.5 and plain_number("0.5") == 0.5
    assert plain_number("７") == 7.0                      # 전각 숫자는 바꿔 읽는다
    for text in ("007", "1e3", "nan", "inf", "1_000", "1,000", ".5", "12345678901234567", ""):
        assert plain_number(text) is None, text


def _var_cond(monkeypatch, current, target, op="=="):
    eng = MacroEngine()
    eng.variables["값"] = current
    cond = {"cond_type": "variable", "var_name": "값", "var_operator": op, "var_value": target, "name": "c"}
    monkeypatch.setattr(eng, "_log_and_notify", lambda *a, **k: None)
    return bool(eng._evaluate_single_condition(cond, None, "", (0, 0)))


def test_앞자리_0과_긴_번호는_글자로_견준다(monkeypatch):
    assert _var_cond(monkeypatch, "007", "7") is False
    assert _var_cond(monkeypatch, "12345678901234567", "12345678901234568") is False
    assert _var_cond(monkeypatch, "1e3", "1000") is False
    assert _var_cond(monkeypatch, "7.0", "7") is True            # 평범한 숫자는 여전히 숫자로
    assert _var_cond(monkeypatch, 7.0, "7") is True
    assert _var_cond(monkeypatch, "12.50", "10", op=">") is True


def test_숫자만_뽑기가_다른_나라_모양을_읽는다(monkeypatch):
    monkeypatch.setattr(window_utils, "decimal_separator", lambda: ".")
    first = MacroEngine._first_number
    assert first("합계 -12,340.5원") == -12340.5
    assert first("A-1234") == 1234.0                      # 글자 뒤 '-'는 이음표
    assert first("△1,234") == -1234.0                     # 회계 음수
    assert first("１，２３４円") == 1234.0                  # 전각
    assert first("1,2,3") == 1.0 and first("없음") is None


def test_소수점이_쉼표인_PC(monkeypatch):
    monkeypatch.setattr(window_utils, "decimal_separator", lambda: ",")
    assert MacroEngine._first_number("1.234,56 €") == 1234.56
    assert MacroEngine._first_number("Summe: -3,5") == -3.5


def test_이_PC의_소수점_기호를_읽는다():
    assert window_utils.decimal_separator() in (".", ",")


def test_기호와_한글은_글자로_친다():
    for key in ("@", "!", "=", "가", "€", "＠"):
        assert types_as_character(key), key
    for key in ("a", "A", "1", "enter", "f5", " ", ""):
        assert not types_as_character(key), key


def test_키보드_액션은_글자를_write로_보낸다(monkeypatch):
    sent = []

    class _Kb:
        def write(self, text, exact=None):
            sent.append(("write", text, exact))

        def press_and_release(self, combo):
            sent.append(("press", combo))
    monkeypatch.setattr(macro_core, "keyboard", _Kb())
    eng = MacroEngine()
    eng.is_running = True
    monkeypatch.setattr(eng, "_guard_bound_input", lambda *a, **k: None)
    monkeypatch.setattr(eng, "_note_input_target", lambda *a, **k: None)
    monkeypatch.setattr(eng, "_sleep_with_check", lambda *a, **k: None)
    monkeypatch.setattr(eng, "_calculate_action_wait_time", lambda *a, **k: 0)
    for name in ("_wait_for_usable_screen", "_check_global_duration", "_warn_if_input_blocked"):
        monkeypatch.setattr(eng, name, lambda *a, **k: None)
    for key, mods in (("@", []), ("a", []), ("s", ["ctrl"])):
        eng._execute_single_action({"type": "key_down", "key": key, "modifiers": mods, "name": "k",
                                    "loop_mode": "count", "loop_count": 1})
    assert ("write", "@", True) in sent and ("press", "a") in sent and ("press", "ctrl+s") in sent


def test_옛_글자_코드는_이_PC를_따른다(monkeypatch, tmp_path):
    assert window_utils.legacy_encoding().startswith("cp")
    path = tmp_path / "jp.txt"
    path.write_bytes("パケット数".encode("cp932"))
    monkeypatch.setattr(window_utils, "legacy_encoding", lambda oem=False: "cp932")
    assert MacroEngine._read_text_file(str(path), "utf-8-sig", 100) == "パケット数"
    assert MacroEngine._decode_console("パケット数".encode("cp932")) == "パケット数"
    assert "cp932" in MacroEngine.FILE_ENCODINGS
