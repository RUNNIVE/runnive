# SPDX-FileCopyrightText: 2026 ORNel
# SPDX-License-Identifier: GPL-3.0-only
"""🖥 명령 실행 (그리고 ▶️ 프로그램 실행의 화면 경로).

▶️ launch와 **일부러 다른 액션이다.** 그쪽은 켜고 잊는다. 이쪽은 기다렸다가 화면에
찍힌 글자와 종료 코드를 변수에 담는다 - 결과를 못 받으면 명령을 던지는 것만으로는
자동화가 이어지지 않는다.

기다리는 액션이라 **매달릴 위험**이 이 액션의 가장 큰 문제다. 여기 시험의 절반은
그 선을 지킨다: 제한 시간이 반드시 있고, 기다리는 동안에도 정지가 먹고, 시간이 다 되면
자식까지 정리한다. 나머지 절반은 **승인 없이 실행되지 않는가**를 본다.
"""
import time

import macro_core
import script_format
from macro_core import MacroEngine


def _engine(**variables):
    engine = MacroEngine()
    engine.variables = dict(variables)
    engine.update_status = lambda _m: None
    engine.is_running = True
    return engine


# ── 결과를 받아온다 ─────────────────────────────────────────────────────
def test_출력과_종료코드를_변수에_담는다():
    """이 액션의 존재 이유다. 결과를 못 받으면 launch와 다를 바가 없다."""
    engine = _engine()
    engine._run_command({"name": "인사", "command": "Write-Output 안녕",
                         "output_var": "결과", "exit_code_var": "코드"})
    assert engine.variables["결과"] == "안녕"
    assert engine.variables["코드"] == 0.0


def test_종료코드는_숫자로_담겨_조건에_바로_쓰인다():
    """글자로 담으면 조건 쪽에서 "글자라서 크기 비교를 할 수 없습니다"가 된다."""
    engine = _engine()
    engine._run_command({"name": "실패", "command": "exit 3", "exit_code_var": "코드"})
    assert engine.variables["코드"] == 3.0
    assert engine._evaluate_single_condition(
        {"cond_type": "variable", "var_name": "코드", "var_operator": "!=",
         "var_value": 0}, None, (0, 0)) is True


def test_오류_메시지도_결과에_함께_들어온다():
    """터미널에서 보이는 것과 같아야 "왜 결과가 다르지"로 헤매지 않는다."""
    engine = _engine()
    engine._run_command({"name": "오류", "command": "Write-Error 큰일났다",
                         "output_var": "결과"})
    assert "큰일났다" in engine.variables["결과"]


def test_명령에_변수가_통한다():
    engine = _engine(이름="철수")
    engine._run_command({"name": "인사", "command": "Write-Output ${이름}",
                         "output_var": "결과"})
    assert engine.variables["결과"] == "철수"


def test_한글_출력이_깨지지_않는다():
    """한글 Windows 콘솔은 cp949지만 요즘 도구는 UTF-8로 내보낸다. 하나로 고정하면
    한쪽이 반드시 깨진다."""
    engine = _engine()
    engine._run_command({"name": "한글", "command": "Write-Output '가나다라'",
                         "output_var": "결과"})
    assert engine.variables["결과"] == "가나다라"


def test_작업_폴더를_정할_수_있다():
    import os
    import tempfile

    folder = tempfile.mkdtemp()
    engine = _engine()
    engine._run_command({"name": "위치", "command": "(Get-Location).Path",
                         "working_dir": folder, "output_var": "결과"})
    assert os.path.normcase(engine.variables["결과"]) == os.path.normcase(folder)


def test_cmd로도_실행된다():
    engine = _engine()
    engine._run_command({"name": "cmd", "shell": "cmd", "command": "echo 하이",
                         "output_var": "결과"})
    assert "하이" in engine.variables["결과"]


# ── 매달리지 않는다 ─────────────────────────────────────────────────────
def test_제한_시간이_지나면_강제로_끝낸다():
    """명령이 매달리면 매크로도 함께 멈추고 F10(정지)까지 막힌다."""
    engine = _engine()
    started = time.time()
    engine._run_command({"name": "매달리기", "command": "Start-Sleep -Seconds 30",
                         "timeout": 2, "exit_code_var": "코드"})
    elapsed = time.time() - started
    assert elapsed < 10, f"제한 시간이 안 먹었다 ({elapsed:.1f}초)"
    assert engine.variables["코드"] == -1.0, "시간 초과를 성공으로 기록했다"


def test_시간_초과는_실패로_기록된다():
    engine = _engine()
    engine._run_command({"name": "매달리기", "command": "Start-Sleep -Seconds 30",
                         "timeout": 1})
    failure = engine.last_failure or {}
    assert failure.get("kind") == "command_failed", failure
    assert "제한 시간" in failure.get("why", ""), failure


def test_출력이_길어도_교착에_빠지지_않는다():
    """**실측으로 잡은 버그.** 끝난 뒤에 몰아서 읽으면 파이프 버퍼(윈도우에서 약 64KB)가
    차는 순간 대상 프로그램이 write에서 멈춰 선다. 그러면 영원히 안 끝나서 제한 시간에
    강제 종료되고, 멀쩡한 명령이 "시간 초과"로 실패한다(출력도 4KB만 남았다).

    파일 목록 몇천 줄이면 바로 닿는 크기라 흔한 일이다."""
    engine = _engine()
    started = time.time()
    engine._run_command({
        # 같은 출력(60글자 2만 줄)을 한 번에 쓴다. ForEach-Object는 PowerShell 5.1에서 그것만으로 3~9초가 들어,
        # PC가 바쁘면 Ornel과 상관없이 제한 시간을 넘겨 '교착'으로 오판했다(부하 시험에서 재현).
        "name": "큰출력", "command": "[Console]::Out.Write(((('x' * 60) + [Environment]::NewLine) * 20000))",
        "output_var": "결과", "exit_code_var": "코드", "timeout": 25})
    elapsed = time.time() - started
    assert engine.variables["코드"] == 0.0, "긴 출력 때문에 실패로 끝났다(교착)"
    assert elapsed < 20, f"파이프가 차단돼 제한 시간까지 매달렸다 ({elapsed:.1f}초)"
    assert len(engine.variables["결과"]) > 200_000, len(engine.variables["결과"])


def test_아주_긴_출력은_잘리되_잘렸다고_알려준다():
    """조용히 자르면 뒷부분이 없는 줄 모르고 결과를 믿게 된다."""
    engine = _engine()
    engine._run_command({
        "name": "아주큰출력", "command": "[Console]::Out.Write(((('y' * 80) + [Environment]::NewLine) * 40000))",
        "output_var": "결과", "exit_code_var": "코드", "timeout": 30})
    result = engine.variables["결과"]
    assert engine.variables["코드"] == 0.0
    assert "여기까지만 저장했습니다" in result[-60:], result[-60:]


def test_기다리는_동안에도_정지가_먹는다():
    """communicate()로 통째로 기다리면 그동안 실행 스레드가 잠겨서 정지가 안 먹는다."""
    import threading

    engine = _engine()
    stopper = threading.Timer(1.0, lambda: setattr(engine, "is_running", False))
    stopper.start()
    started = time.time()
    try:
        engine._run_command({"name": "긴명령", "command": "Start-Sleep -Seconds 30",
                             "timeout": 60})
    finally:
        stopper.cancel()
    elapsed = time.time() - started
    assert elapsed < 10, f"정지를 눌러도 계속 대기했다 ({elapsed:.1f}초)"


def test_내가_세운_것은_시간_초과로_기록되지_않는다():
    """**실측으로 잡은 버그.** 정지를 누르면 명령이 아직 돌고 있으므로 엔진이 그것을
    "제한 시간 안에 안 끝났다"와 같은 일로 봤다. 그래서 F10을 누른 것만으로
      - "제한 시간 안에 끝나지 않아 강제로 끝냈습니다" 알림이 뜨고(디스코드·텔레그램
        연결을 켜 뒀다면 밖으로도 나간다),
      - 실패 기록에 "명령 실패 (제한 시간 초과)"가 남았다.
    실패 기록은 AI 수리가 읽어 가는 자리라, 있지도 않은 고장을 고치려 들게 된다."""
    import threading

    engine = _engine()
    alerts = []
    engine._log_and_notify = lambda ctx, exc, **k: alerts.append(str(ctx))
    stopper = threading.Timer(1.0, lambda: setattr(engine, "is_running", False))
    stopper.start()
    try:
        engine._run_command({"name": "긴명령", "command": "Start-Sleep -Seconds 30",
                             "timeout": 60, "exit_code_var": "코드"})
    finally:
        stopper.cancel()
    assert alerts == [], alerts
    assert engine.last_failure is None, engine.last_failure
    assert "코드" not in engine.variables, engine.variables



def test_제한_시간을_0으로_두면_기본값을_쓴다():
    """0을 "제한 없음"으로 읽으면 매달릴 길이 열린다. 화면 입력칸은 막지만 예전
    파일과 AI가 쓴 .ams는 그 칸을 안 거친다."""
    engine = _engine()
    started = time.time()
    engine._run_command({"name": "0초", "command": "Write-Output 빠름",
                         "timeout": 0, "output_var": "결과"})
    assert engine.variables["결과"] == "빠름", "0을 제한 시간으로 사용해서 바로 죽였다"
    assert time.time() - started < 30


def test_안_기다리면_결과를_담지_않는다():
    engine = _engine()
    engine._run_command({"name": "던지기", "command": "Write-Output 안녕",
                         "wait": False, "output_var": "결과"})
    assert "결과" not in engine.variables


# ── 실패했을 때 ─────────────────────────────────────────────────────────
def test_실패하면_정지할_수도_있다():
    engine = _engine()
    try:
        engine._run_command({"name": "실패", "command": "exit 1", "on_error": "stop"})
        raise AssertionError("정지하지 않았다")
    except macro_core.MacroTriggerException:
        pass
    assert engine.is_running is False


def test_기본은_계속_진행한다():
    engine = _engine()
    engine._run_command({"name": "실패", "command": "exit 1"})
    assert engine.is_running is True
    assert (engine.last_failure or {}).get("kind") == "command_failed"


def test_빈_명령은_실행하지_않는다():
    engine = _engine()
    seen = []
    engine._log_and_notify = lambda ctx, exc, **k: seen.append(ctx)
    engine._run_command({"name": "빈것", "command": "   "})
    assert any("비어 있" in m for m in seen), seen


def test_모르는_셸은_실행하지_않는다():
    engine = _engine()
    seen = []
    engine._log_and_notify = lambda ctx, exc, **k: seen.append(ctx)
    engine._run_command({"name": "이상", "shell": "zsh", "command": "ls"})
    assert any("알 수 없는 셸" in m for m in seen), seen


def test_리허설에서는_실행하지_않는다():
    """명령은 파일을 지우거나 메일을 보낼 수도 있다. 리허설이 그걸 진짜로 하면
    "실제로 하기 전에 확인하는 자리"라는 약속이 깨진다."""
    engine = _engine()
    label = engine._describe_action_for_dry_run(
        {"type": "run_command", "command": "Remove-Item *", "name": "정리"})
    assert "리허설에서는 실행하지 않습니다" in label, label


# ── 사람의 승인 없이 실행되지 않는가 ────────────────────────────────────
def test_명령이_든_매크로는_승인_요약에_명령문이_보인다():
    """"명령 실행 1개"라고만 하면 무엇에 허락하는지 모르는 채 누르게 된다."""
    from backend import agent_run_approvals

    summary = agent_run_approvals.summarize_macro({
        "actions": {"a1": {"type": "run_command", "command": "Remove-Item C:\\중요 -Recurse"}},
        "cycles": [], "conditions": [],
    })
    assert summary["commands"] == ["Remove-Item C:\\중요 -Recurse"], summary


def test_긴_명령문도_승인_요약에_끝까지_보인다():
    # 뒤를 줄이면 줄인 곳에 든 삭제 명령을 모르고 승인하게 된다(2026-12-31 디버깅). 창 안에서 스크롤된다.
    from backend import agent_run_approvals

    summary = agent_run_approvals.summarize_macro({
        "actions": {"a1": {"type": "run_command", "command": "x" * 1500 + " & del C:\\작업"}},
        "cycles": [], "conditions": [],
    })
    assert summary["commands"][0] == "x" * 1500 + " & del C:\\작업"


# ── 스크립트 왕복 ───────────────────────────────────────────────────────
COMMAND_SRC = '''
cycle "정리":
    command "파일목록" "Get-ChildItem -Name" into="목록" code="코드" timeout=15s
    command "임시삭제" "del *.tmp" shell=cmd dir="C:\\\\작업" on_error=stop
    command "표시" "Start-Process notepad" nowait
    launch "보고서열기" "C:\\\\문서\\\\보고서.xlsx" args="/r"

sequence:
    run cycle "정리"
'''


def _snapshot(data):
    return sorted(
        (a.get("name"), a.get("type"), a.get("command"), a.get("shell"),
         a.get("output_var"), a.get("exit_code_var"), a.get("working_dir"),
         a.get("timeout"), a.get("wait"), a.get("on_error"),
         a.get("path"), a.get("args"))
        for a in data["actions"].values()
        if a.get("type") in ("run_command", "launch"))


def test_스크립트로_읽힌다():
    data = script_format.parse_script(COMMAND_SRC, assets_dir=None)
    acts = {a["name"]: a for a in data["actions"].values()}
    assert acts["파일목록"]["command"] == "Get-ChildItem -Name"
    assert acts["파일목록"]["output_var"] == "목록"
    assert acts["파일목록"]["exit_code_var"] == "코드"
    assert acts["파일목록"]["timeout"] == 15.0
    assert acts["파일목록"]["wait"] is True
    assert acts["임시삭제"]["shell"] == "cmd"
    assert acts["임시삭제"]["on_error"] == "stop"
    assert acts["임시삭제"]["working_dir"] == "C:\\작업"
    assert acts["표시"]["wait"] is False


def test_왕복해도_그대로다():
    first = script_format.parse_script(COMMAND_SRC, assets_dir=None)
    text = script_format.generate_script(first, assets_dir=None)
    second = script_format.parse_script(text, assets_dir=None)
    assert _snapshot(first) == _snapshot(second)
    assert "raw_action" not in text, "읽을 수 있는 문장 대신 base64로 나갔다"


def test_안_기다리면서_결과를_받겠다는_것은_거절한다():
    """조용히 무시하면 사용자는 변수가 왜 안 채워지는지 알 수 없다."""
    src = ('cycle "c":\n    command "a" "echo hi" nowait into="x"\n'
           '\nsequence:\n    run cycle "c"\n')
    try:
        script_format.parse_script(src, assets_dir=None)
        raise AssertionError("오류를 안 냈다")
    except script_format.ScriptParseError as exc:
        assert "nowait" in str(exc), exc


def test_run_cycle과_헷갈리지_않는다():
    """문장 이름이 `run`이었으면 시퀀스의 `run cycle "이름"`과 글자가 겹친다."""
    data = script_format.parse_script(COMMAND_SRC, assets_dir=None)
    assert len(data["cycles"]) == 1
    assert data["cycles"][0]["name"] == "정리"
    assert len([a for a in data["actions"].values()
                if a.get("type") == "run_command"]) == 3


def test_결과_변수는_안_채워지는_변수로_잘못_보고되지_않는다():
    data = script_format.parse_script(COMMAND_SRC, assets_dir=None)
    warnings = script_format._check_variable_use(data)
    assert not any("목록" in w and "아무도" in w for w in warnings), warnings


def test_전체_실행_제한시간이_명령_도중에도_듣는다():
    """**실측으로 잡은 버그.** 이 대기 루프만 _check_global_duration을 안 불러서,
    "전체 30분"으로 걸어둔 매크로가 제한시간이 지난 뒤에도 명령 자신의 제한시간만큼
    더 돌았다(50초짜리 명령에서 50초를 더 썼다). 밤새 돌리는 사람에게 전체 제한시간은
    마지막 안전망인데 그게 뚫려 있었다. 형제인 프로세스 대기는 이미 지키고 있었다."""
    engine = _engine()
    engine.global_loop_mode = "duration"
    engine.global_loop_duration = 1.0
    engine._global_start_mono = time.monotonic() - 100   # 이미 제한시간을 넘긴 상태
    engine._pause_total = 0.0

    started = time.time()
    try:
        engine._run_command({"type": "run_command", "name": "긴명령",
                             "command": "Start-Sleep -Seconds 60", "timeout": 50})
        raise AssertionError("전체 제한시간이 지났는데 명령을 끝까지 대기했다")
    except macro_core.MacroTriggerException:
        pass
    elapsed = time.time() - started
    assert elapsed < 15, f"제한시간이 안 듣는다 ({elapsed:.1f}초)"


def test_제한시간으로_끊길_때_명령도_함께_정리된다():
    """예외로 빠져나가면서 프로세스를 두고 가면, 매크로는 끝났는데 명령만 계속 돈다."""
    engine = _engine()
    engine.global_loop_mode = "duration"
    engine.global_loop_duration = 1.0
    engine._global_start_mono = time.monotonic() - 100
    engine._pause_total = 0.0
    killed = []
    engine._kill_process_tree = lambda p, label: killed.append(label)
    try:
        engine._run_command({"type": "run_command", "name": "긴명령",
                             "command": "Start-Sleep -Seconds 60", "timeout": 50})
    except macro_core.MacroTriggerException:
        pass
    assert killed, "제한시간으로 끊겼는데 명령을 정리하지 않았다"
