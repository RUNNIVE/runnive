# SPDX-FileCopyrightText: 2026 ORNel
# SPDX-License-Identifier: GPL-3.0-only
"""실패한 채 계속 갈 때 변수에 **지난 값이 남지 않는다**(2026-11-23 19차 뒤 자리 조사).

19차 a: 웹 글자 읽기가 실패해도 어제 값이 남아 "오늘 제목: (어제 것)"으로 성공처럼 알렸다. 같은 일을 하는 자리를 모두
찾아 보니 📁 파일 읽기·목록도 그랬다 - 기본이 '계속'이라 명단 파일이 없는 날에도 어제 명단으로 '목록의 항목마다'가 돌았다.

자리별 결정(macro_core에서 self.variables[...] = 을 쓰는 곳):
  - 웹 글자 읽기·스크립트(read·eval), 파일 읽기·목록(read·list): 실패하고 계속 가면 **비운다** + 실패 기록에 적는다.
  - 웹·파일 '있음'·'크기': 그대로 - 비우면 0처럼 읽혀 로그인 화면이 '없음', 못 잰 파일이 '0바이트' 갈래로 갈 수 있다.
  - 변수에 값 저장(capture_value): 그대로 + 새로 만들면 '실패하면 정지'가 기본(4차 점검 A5).
  - 텍스트 가공의 '못 찾음': 재료는 있으므로 사용자가 그대로/비우기/정지를 고른다(on_no_match).
  - 명령 실행: 실패해도 그 실행의 출력·종료 코드를 담는다(지난 값이 남지 않는다).
    시작도 못 했으면(셸·폴더 없음, 너무 긴 명령, 넣을 수 없는 값) 결과를 비우고 종료 코드를 -1로 둔다(2026-12-22, _clear_command_result).
  - AI에게 일 시키기(ai_task)의 답: 성공했을 때만 담고, 실패하면 늘 매크로를 멈춘다 - 지난 값으로 계속 가는 길이 없다.
새 자리가 생기면 아래 수 세기가 실패한다 - 그 자리가 실패했을 때 지난 값이 남는지 따져 보고 이 목록에 적은 뒤 수를 고친다.
실제 파일은 임시 폴더 안에서만, 브라우저·화면은 쓰지 않는다.
"""
import os
import re
import sys

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from macro_core import MacroEngine, MacroTriggerException  # noqa: E402

VARIABLE_WRITE_SITES = 29


def _engine(**variables):
    engine = MacroEngine()
    engine.variables = dict(variables)
    engine.update_status = lambda *_a, **_k: None
    engine.run_issues = engine._new_run_issues()
    engine._log_and_notify = lambda *a, **k: None
    engine.is_running = True
    return engine


def test_변수를_쓰는_자리가_늘면_실패할_때를_따져_보게_한다():
    src = open(os.path.join(ROOT, "macro_core.py"), encoding="utf-8").read()
    code = re.sub(r'"""(?:.|\n)*?"""', "", src)
    code = "\n".join(line.split("#", 1)[0] for line in code.splitlines())
    found = len(re.findall(r"self\.variables\[[^\]]+\]\s*=(?!=)", code))
    assert found == VARIABLE_WRITE_SITES, (
        f"변수를 사용하는 위치가 {found}곳입니다(전에는 {VARIABLE_WRITE_SITES}). 새 위치가 실패한 채 계속 갈 때 지난 값이 남는지 "
        "따져 보고 이 파일 맨 위 목록과 수를 수정하세요.")


def test_파일_읽기가_실패한_채_계속_가면_변수를_비운다(tmp_path):
    engine = _engine(명단="김민수\n이지은")
    engine._file_operation({"type": "file_op", "name": "명단 읽기", "op": "read",
                            "path": str(tmp_path / "없는파일.txt"), "var_name": "명단", "on_error": "continue"})
    assert engine.variables["명단"] == "", "파일이 없는데 어제 명단이 남았다"
    assert "변수 '명단'은(는) 비웠습니다" in str(engine.run_issues)


def test_파일_목록도_비운다(tmp_path):
    engine = _engine(파일들="a.txt")
    engine._file_operation({"type": "file_op", "name": "목록", "op": "list",
                            "path": str(tmp_path / "없는폴더"), "var_name": "파일들", "on_error": "continue"})
    assert engine.variables["파일들"] == ""


def test_정지를_고르면_변수는_그대로(tmp_path):
    engine = _engine(명단="어제")
    with pytest.raises(MacroTriggerException):
        engine._file_operation({"type": "file_op", "name": "명단 읽기", "op": "read",
                                "path": str(tmp_path / "없는파일.txt"), "var_name": "명단", "on_error": "stop"})
    assert engine.variables["명단"] == "어제"


def test_크기는_실패해도_그대로(tmp_path):
    engine = _engine(크기=10.0)
    engine._file_operation({"type": "file_op", "name": "크기", "op": "size",
                            "path": str(tmp_path / "없는파일.txt"), "var_name": "크기", "on_error": "continue"})
    assert engine.variables["크기"] == 10.0
