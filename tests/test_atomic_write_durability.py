# SPDX-FileCopyrightText: 2026 ORNel
# SPDX-License-Identifier: GPL-3.0-only
"""파일을 갈아끼우는 곳마다 디스크에 확실히 밀어 넣는가(fsync).

`os.replace`로 임시 파일을 바꿔치기하는 방식은 **"옛것 아니면 새것"까지만** 보장한다.
내용이 아직 OS 캐시에 있는 채로 이름 바꾸기가 먼저 디스크에 닿으면, 전원이 끊겼을 때
**이름은 새 파일인데 속은 빈 상태**가 남는다 - 멀쩡했던 옛 파일을 잃는 것이다.

자격증명(credentials)과 AI 연결(agent_connections)은 처음부터 이 규칙을 지켰지만,
나중에 생긴 저장소들이 같은 모양을 베끼면서 flush/fsync만 빠뜨렸다. 한 번 훑어보니
**매크로 파일 자체 · 되돌리기용 버전 · 실행 허락 · 마스터 토큰 · 조건 이미지**까지
다섯 군데가 빠져 있었다(실측, 2026-09-13).

그래서 이 시험은 한 파일을 보지 않는다. **프로젝트 전체에서 `os.replace`로 파일을
바꿔치기하는 함수를 모두 찾아** 그 안에 fsync가 있는지 본다. 새 저장소를 만들면서
또 빠뜨리면 여기서 걸린다.

폴더 이름 바꾸기나 로그 회전처럼 **쓰기가 아닌** os.replace는 아래에 예외로 적어 둔다 -
예외를 적을 때는 왜 해당 없는지 한 줄 남길 것.
"""
import os
import re
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

# (파일, 함수) -> 왜 fsync가 필요 없는지. 여기 적히지 않은 것은 전부 검사한다.
쓰기가_아닌_것 = {
    ("backend/web_servers.py", "_load"):
        "읽지 못한 목록 파일을 .broken으로 치우는 것이다(이름 변경).",
    ("backend/diagnostics.py", "append_rotating_jsonl"):
        "로그 파일 회전(이름 변경)이다. 실제 기록은 append이고, 진단 로그 한 줄을 위해 "
        "매번 디스크를 기다리면 실행이 느려진다.",
    ("backend/workflow_versions.py", "_dir"):
        "옛 이름의 버전 폴더를 새 이름으로 이동하는 것이다(폴더 이름 변경).",
    ("backend/agent_connections.py", "repair"):
        "깨진 등록 파일을 .bak으로 치우는 것이다(이름 변경).",
    ("backend/computer_use/store.py", "_read"):
        "깨진 AI 작업 기록 덮개를 .broken으로 치우는 것이다(이름 변경). 사용은 _atomic_write가 한다.",
    ("backend/outbound_log.py", "record"):
        "📤 외부 전송 기록을 .1로 넘기는 회전(이름 변경)이다. 실제 기록은 append다(진단 로그와 같다).",
    ("backend/server.py", "_set_aside_previous_autosave"):
        "켤 때 지난번 자동 저장본을 옆 이름으로 이동하는 것이다(이름 변경). 사용은 _atomic_write_json이 한다.",
}


def _source_files():
    # 아직 커밋하지 않은 새 파일도 본다(--others --exclude-standard) - 커밋 전에 걸러야 할 쓰기가
    # 바로 그 새 파일에 있다. 무시 목록(.gitignore)에 있는 것만 뺀다.
    listed = subprocess.run(
        ["git", "ls-files", "--cached", "--others", "--exclude-standard"], cwd=ROOT,
        capture_output=True, text=True, encoding="utf-8", stdin=subprocess.DEVNULL).stdout
    return [name for name in listed.split("\n")
            if name.endswith(".py")
            and not name.startswith("tests/")
            and not name.startswith("_archive_dead_code/")]


def _replace_sites():
    """(파일, 함수, 그 함수에서 os.replace까지의 본문)을 모두 모은다."""
    sites = []
    for name in _source_files():
        path = os.path.join(ROOT, name)
        try:
            with open(path, encoding="utf-8", errors="ignore") as handle:
                text = handle.read()
        except OSError:
            continue
        if "os.replace" not in text:
            continue
        lines = text.splitlines()
        for index, line in enumerate(lines):
            if "os.replace(" not in line:
                continue
            함수, 시작 = "<module>", 0
            for back in range(index, -1, -1):
                match = re.match(r"\s*def\s+(\w+)", lines[back])
                if match:
                    함수, 시작 = match.group(1), back
                    break
            sites.append((name, 함수, "\n".join(lines[시작:index + 1])))
    return sites


def test_파일을_갈아끼우는_곳은_모두_디스크에_밀어_넣는다():
    빠진것 = []
    for name, 함수, 본문 in _replace_sites():
        if (name, 함수) in 쓰기가_아닌_것:
            continue
        if "fsync" not in 본문:
            빠진것.append(f"{name}:{함수}")
    assert not 빠진것, (
        "os.replace로 파일을 변경하는데 fsync가 없다 - 전원이 끊기면 빈 파일이 "
        "멀쩡한 옛 파일을 덮어쓴 채로 남는다: " + ", ".join(sorted(set(빠진것)))
    )


def test_예외로_적어둔_것이_실제로_남아있다():
    """예외 목록이 낡으면 검사가 조용히 헐거워진다. 이름이 바뀌었거나 사라진 항목은
    여기서 걸려야 한다 - 그래야 "왜 예외인지"를 다시 판단하게 된다."""
    실제 = {(name, 함수) for name, 함수, _본문 in _replace_sites()}
    사라진것 = [f"{name}:{함수}" for (name, 함수) in 쓰기가_아닌_것 if (name, 함수) not in 실제]
    assert not 사라진것, (
        "예외 목록에 있는데 코드에 없다. 삭제했거나 이름이 변경된 것이니 예외도 같이 "
        "정리할 것: " + ", ".join(sorted(사라진것))
    )


def test_이미_지키고_있던_곳은_그대로다():
    """처음부터 이 규칙을 지킨 두 곳. 나중 저장소들이 베낄 본보기다."""
    본보기 = {("backend/credentials.py", "_save"),
             ("backend/agent_connections.py", "_atomic_write")}
    지키는곳 = {(name, 함수) for name, 함수, 본문 in _replace_sites() if "fsync" in 본문}
    빠진것 = 본보기 - 지키는곳
    assert not 빠진것, f"본보기로 삼던 곳에서 fsync가 사라졌다: {빠진것}"
