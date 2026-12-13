# SPDX-FileCopyrightText: 2026 ORNel
# SPDX-License-Identifier: GPL-3.0-only
"""라운드 13: 비밀번호는 변수를 거쳐 디스크에 남지 않는다.

실측(2026-11-06): 🖥 명령 실행에 `${비밀:사내}`를 넣고 결과를 변수에 담으면(예: echo, 로그인 도구가 토큰을 되찍음)
그 결과에 펼친 비밀번호가 그대로 들어가, 💾 저장한 매크로 파일(꾸러미·백업으로 남에게 가는 파일)·자동 저장·멈춘 자리·
화면의 변수 칸에 남았다. 변수를 바꾸는 모든 길이 지나는 문(_mark_variable_changed)에서 이번 실행에 펼친 비밀번호와 비밀
입력 값을 ●●●●로 가린다.
"""
import json
import os

import pytest

from macro_core import MacroEngine

SECRET = "S3cret-pw!"


@pytest.fixture
def engine():
    e = MacroEngine()
    e.update_status = lambda _m: None
    e.is_running = True
    e.run_issues = e._new_run_issues()
    e.failure_callback = lambda *_: None
    e.secret_resolver = lambda text: text.replace("${비밀:사내}", SECRET)
    return e


def _command(e, output):
    aid = e._create_action_entry("single", [(0, 0)])
    action = dict(e.actions[aid], type="run_command", name="토큰 확인", output_var="결과")
    e._expand_placeholders("echo ${비밀:사내}", label="토큰 확인")      # 명령을 펼칠 때 비밀번호를 쓴다
    e._store_command_result(action, "토큰 확인", output, 0, False)


def test_명령_결과에_되돌아온_비밀번호는_변수에_가려_담긴다(engine, tmp_path):
    _command(engine, f"로그인됨 {SECRET}")
    assert engine.variables["결과"] == "로그인됨 ●●●●"
    path = tmp_path / "업무.json"
    engine.save_to_file(str(path))
    assert SECRET not in path.read_text(encoding="utf-8")


def test_비밀_입력_값도_변수에_가려_담긴다(engine):
    engine._run_secret_inputs = {"암호": "Input-pw-77"}
    engine.variables["읽은 값"] = "값=Input-pw-77"
    engine._mark_variable_changed("읽은 값")
    assert engine.variables["읽은 값"] == "값=●●●●"


def test_짧은_값과_상관없는_값은_건드리지_않는다(engine):
    engine.secret_resolver = lambda text: text.replace("${비밀:핀}", "12")
    engine._expand_placeholders("${비밀:핀}")
    engine.variables["수"] = "12개 123"
    engine._mark_variable_changed("수")
    assert engine.variables["수"] == "12개 123"
    _command(engine, "평범한 결과")
    assert engine.variables["결과"] == "평범한 결과"


def test_펼치지_않은_비밀번호는_모른다(engine):
    """이번 실행에서 쓰지 않은 자격증명은 엔진이 알지 못한다 - 값으로 짐작하지 않는다."""
    engine.variables["결과"] = f"우연히 {SECRET}"
    engine._mark_variable_changed("결과")
    assert engine.variables["결과"] == f"우연히 {SECRET}"
