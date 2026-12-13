# SPDX-FileCopyrightText: 2026 ORNel
# SPDX-License-Identifier: GPL-3.0-only
"""📨 외부 프로그램 신호 조건과 ▶️ 프로그램 실행 액션.

신호 쪽 시험의 핵심은 **"트리거보다 신호가 먼저 와도 되는가"**다. 프로그램이 빨리 끝나는 것은
예외가 아니라 기본 상황이고, 거기서 신호를 버리면 매크로가 영원히 멈춘다.
"""
from macro_core import MacroEngine


def _engine(signal_names=("백업완료",)):
    logs = []
    eng = MacroEngine(update_status_callback=logs.append)
    eng.conditions = [{"name": n, "cond_type": "signal", "signal_name": n,
                       "signal_expect": "ok"} for n in signal_names]
    return eng, logs


def _cond(eng, name, expect="ok"):
    return {"cond_type": "signal", "signal_name": name, "signal_expect": expect}


def test_트리거보다_신호가_먼저_와도_잡힌다():
    # 프로그램이 3초 만에 끝나 트리거가 준비되기 전에 신호가 도착하는 상황.
    # 버리면 매크로가 영원히 기다린다 - 이 기능의 존재 이유다.
    eng, _ = _engine()
    eng.receive_signal("백업완료", "ok")
    assert eng._evaluate_single_condition(_cond(eng, "백업완료"), None, "", (0, 0)) is True


def test_한번_쓰면_없어진다():
    # 안 그러면 반복 사이클이 같은 신호로 매번 발동한다.
    eng, _ = _engine()
    eng.receive_signal("백업완료", "ok")
    assert eng._evaluate_single_condition(_cond(eng, "백업완료"), None, "", (0, 0)) is True
    assert eng._evaluate_single_condition(_cond(eng, "백업완료"), None, "", (0, 0)) is False


def test_매크로를_시작하면_묵은_신호가_사라진다():
    # 어제 온 "완료" 신호로 오늘 첫 트리거를 그냥 통과하면 안 된다.
    eng, _ = _engine()
    eng.receive_signal("백업완료", "ok")
    eng.clear_signals()
    assert eng._evaluate_single_condition(_cond(eng, "백업완료"), None, "", (0, 0)) is False


def test_모르는_이름의_신호는_무시한다():
    # 옛 스크립트가 흘려보낸 신호가 엉뚱한 트리거를 깨우는 것을 막는다.
    eng, logs = _engine(signal_names=("백업완료",))
    assert eng.receive_signal("전혀다른신호", "ok") is False
    assert any("모르는 신호" in m for m in logs), logs


def test_완료를_기다리는데_오류가_오면_아직_아니다():
    eng, _ = _engine()
    eng.receive_signal("백업완료", "error", "디스크 부족")
    assert eng._evaluate_single_condition(_cond(eng, "백업완료", "ok"), None, "", (0, 0)) is False
    # 오류를 기다리는 조건이라면 잡혀야 한다
    assert eng._evaluate_single_condition(_cond(eng, "백업완료", "error"), None, "", (0, 0)) is True


def test_잘못쓴_신호상태를_완료로_바꿔_접수하지_않는다():
    """error 오타를 ok로 바꾸면 실패를 알리려던 외부 프로그램이 완료 트리거를
    깨운다. 모르는 상태는 접수 자체를 거부해야 조용히 반대로 실행되지 않는다."""
    eng, logs = _engine()

    assert eng.receive_signal("백업완료", "erorr", "디스크 부족") is False
    assert eng._evaluate_single_condition(
        _cond(eng, "백업완료", "ok"), None, "", (0, 0)) is False
    assert any("신호 상태" in message for message in logs), logs


def test_일반신호_API도_AI신호_API처럼_잘못된_상태를_거부한다():
    """두 API가 같은 status를 다르게 해석하면 호출 경로에 따라 동일 신호가
    오류가 되기도 완료가 되기도 한다."""
    import backend.server as server

    eng, _ = _engine()
    previous = server.engine
    server.engine = eng
    try:
        response = server.receive_signal(server.SignalRequest(
            name="백업완료", status="erorr", message="디스크 부족"))
        assert response.status_code == 400
        assert not eng._signal_inbox
    finally:
        server.engine = previous


def test_아무거나_기다리면_둘_다_잡는다():
    eng, _ = _engine()
    eng.receive_signal("백업완료", "error")
    assert eng._evaluate_single_condition(_cond(eng, "백업완료", "any"), None, "", (0, 0)) is True


def test_받은_신호와_사용을_기록에_남긴다():
    # 조용히 넘어가면 "왜 갑자기 진행됐지"를 추적할 수 없다.
    eng, logs = _engine()
    eng.receive_signal("백업완료", "error", "디스크 부족")
    assert any("신호 받음" in m and "디스크 부족" in m for m in logs), logs
    eng._evaluate_single_condition(_cond(eng, "백업완료", "any"), None, "", (0, 0))
    assert any("초 전에 받음" in m for m in logs), logs


def test_실행액션이_경로가_비면_알리고_넘어간다():
    eng, logs = _engine()
    eng.is_running = True
    eng._launch_program({"name": "빈것", "path": "   "})   # 예외가 나면 실패
    assert any("경로가 비어" in m for m in logs), logs


def test_실행액션_설명이_사람이_읽을_만하다():
    eng, _ = _engine()
    d = eng._describe_action_for_dry_run(
        {"type": "launch", "name": "메모장", "path": r"C:\Windows\notepad.exe"})
    assert "notepad.exe" in d and "프로그램 실행" in d, d


def test_스크립트_왕복에서_실행액션과_신호조건이_살아남는다():
    import script_format
    src = ('condition "백업끝남" signal "백업완료"\n'
           'condition "백업실패" signal "백업완료" expect=error\n\n'
           'cycle "작업":\n'
           '    launch "백업켜기" "C:\\Tools\\backup.exe" args="--full"\n'
           'sequence:\n'
           '    run cycle "작업"\n')
    first = script_format.parse_script(src, assets_dir=None)
    text = script_format.generate_script(first, assets_dir=None)
    second = script_format.parse_script(text, assets_dir=None)

    a = [x for x in second["actions"].values() if x["name"] == "백업켜기"][0]
    # 윈도우 경로의 역슬래시가 이스케이프로 먹히면 "C:\Toolsackup.exe"가 된다.
    assert a["path"] == r"C:\Tools\backup.exe", a["path"]
    assert a["args"] == "--full"
    assert a["type"] == "launch"

    c = {x["name"]: x for x in second["conditions"]}
    assert c["백업끝남"]["signal_name"] == "백업완료"
    assert c["백업끝남"]["signal_expect"] == "ok"
    assert c["백업실패"]["signal_expect"] == "error"
    # 기본값(ok)은 줄에 안 적히고, 기본이 아닌 것만 적힌다
    assert 'signal "백업완료" expect=error' in text
    assert "raw_action" not in text, text


def test_신호조건_설명이_사람이_읽을_만하다():
    eng, _ = _engine()
    d = eng._describe_condition_for_dry_run(
        {"cond_type": "signal", "signal_name": "백업완료", "signal_expect": "error"})
    assert "백업완료" in d and "오류" in d, d
