# SPDX-FileCopyrightText: 2026 ORNel
# SPDX-License-Identifier: GPL-3.0-only
"""리허설 설명이 **무엇을 할지 실제로 보여주는가**.

리허설은 "진짜로 하기 전에 확인하는" 자리다. 지울 파일이 `${폴더}/임시.txt`로 보이면
정작 어느 파일인지 확인할 수 없어 리허설의 뜻이 사라진다.

붙여넣기는 이미 같은 이유로 `${변수}`를 펼쳐 보여주고 있었는데, 파일·명령·주소·알림
문구는 안 펼쳤다. 같은 층에서 한 액션만 다르게 구는 셈이었다.

자격증명은 **안 펼친다.** 설명은 화면과 실행 로그에 남는 글자다.
"""
from macro_core import MacroEngine


def _engine():
    engine = MacroEngine()
    engine.update_status = lambda *_a, **_k: None
    engine.variables = {"폴더": "C:/작업", "이름": "홍길동"}
    engine.secret_resolver = lambda _raw: "P@ssw0rd"
    return engine


# (설명, 액션, 설명에 보여야 하는 것)
보여야할것 = [
    ("붙여넣을 텍스트", {"type": "paste", "source": "text", "text": "안녕 ${이름}"}, "홍길동"),
    ("삭제할 파일", {"type": "file_op", "op": "delete", "path": "${폴더}/임시.txt"},
     "C:/작업/임시.txt"),
    ("복사 목적지", {"type": "file_op", "op": "copy", "path": "${폴더}/a.txt",
                "dest": "${폴더}/b.txt"}, "C:/작업/b.txt"),
    ("실행할 명령", {"type": "run_command", "command": "del ${폴더}/a.txt",
                "shell": "cmd"}, "C:/작업/a.txt"),
    ("웹 주소", {"type": "browser", "op": "goto", "url": "https://a.b/${이름}"},
     "https://a.b/홍길동"),
    ("알림 문구", {"type": "notify", "message": "${이름}님 끝"}, "홍길동"),
    ("화면 저장 경로", {"type": "screenshot", "area": "screen",
                  "path": "${폴더}/s.png"}, "C:/작업/s.png"),
    ("닫을 창", {"type": "close_window", "target": "match",
               "title_pattern": "${이름} 창"}, "홍길동"),
]


def test_리허설_설명이_변수를_펼쳐_보여준다():
    engine = _engine()
    for 설명, action, 보여야 in 보여야할것:
        글 = engine._describe_action_for_dry_run(dict(action, name="시험"))
        assert 보여야 in 글, f"{설명}: '{보여야}'가 안 보입니다 — {글}"


def test_리허설_설명은_자격증명을_안_펼친다():
    """설명은 화면과 실행 로그에 남는다."""
    engine = _engine()
    for action in ({"type": "file_op", "op": "write", "path": "${비밀:토큰}.txt"},
                   {"type": "run_command", "command": "curl -H ${비밀:토큰}",
                    "shell": "cmd"},
                   {"type": "notify", "message": "토큰: ${비밀:토큰}"},
                   {"type": "paste", "source": "text", "text": "${비밀:토큰}"}):
        글 = engine._describe_action_for_dry_run(dict(action, name="시험"))
        assert "P@ssw0rd" not in 글, f"자격증명이 설명에 펼쳐졌습니다: {글}"


def test_되돌릴_수_없는_것은_안_한다고_분명히_말한다():
    """리허설이 진짜로 지우면 "확인하는 자리"라는 약속이 깨진다."""
    engine = _engine()
    for action in ({"type": "file_op", "op": "delete", "path": "C:/a.txt"},
                   {"type": "run_command", "command": "echo a", "shell": "cmd"},
                   {"type": "process_ctl", "op": "kill", "process_name": "a.exe"},
                   {"type": "notify", "message": "끝"},
                   {"type": "screenshot", "area": "screen", "path": "C:/s.png"}):
        글 = engine._describe_action_for_dry_run(dict(action, name="시험"))
        assert "리허설에서는" in 글, f"무엇을 안 하는지 안 말합니다: {글}"


def test_읽기만_하는_것은_안_한다고_말하지_않는다():
    """읽기는 리허설에서도 해도 되는 일이다 - 다 "안 합니다"라고 하면 그 말이 무의미해진다."""
    engine = _engine()
    글 = engine._describe_action_for_dry_run(
        {"type": "file_op", "op": "exists", "path": "C:/a.txt", "name": "시험"})
    assert "리허설에서는 실행하지 않습니다" not in 글, 글


def test_없는_변수는_글자_그대로_보여준다():
    """조용히 빈 칸이 되면 "경로가 왜 이러지"가 된다."""
    engine = _engine()
    글 = engine._describe_action_for_dry_run(
        {"type": "file_op", "op": "delete", "path": "${없는변수}/a.txt", "name": "시험"})
    assert "${없는변수}" in 글, 글
