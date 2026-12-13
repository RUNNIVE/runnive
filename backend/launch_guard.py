# SPDX-FileCopyrightText: 2026 ORNel
# SPDX-License-Identifier: GPL-3.0-only
"""🛟 켜자마자 꺼지기를 되풀이하면 안전 모드를 권한다(2026-11-28).

예전에는 켜자마자 문제가 나면 명령 프롬프트에서 `Ornel.exe --safe-mode`를 쳐야 했다 - 컴퓨터를 잘 모르는 사람에게는
없는 길과 같다. 이제는 켤 때마다 '시작했다'를 하나 세고, 1분을 버티거나 정상으로 닫으면 0으로 돌린다. 켤 때 세어 둔
수가 OFFER_AFTER 이상이면 지난번들이 연달아 켜자마자 꺼졌다(충돌·강제 종료·멈춤)는 뜻이라, main_app이 안전 모드로
켤지 묻는다.

서버(예약·매크로 단축키)를 켜기 **전에** main_app이 읽어야 하므로 표준 라이브러리만 쓴다. 파일을 못 읽거나 못 써도
켜는 것을 막지 않는다 - 그때는 묻지 않을 뿐이다.
"""

from __future__ import annotations

import json
import os
import time

FILE = "launch_attempts.json"
# 연달아 이만큼 켜자마자 꺼졌으면 묻는다. 한 번은 강제 종료·정전·업데이트로도 생기니 묻지 않는다.
OFFER_AFTER = 2
# 이만큼 버티면 '켜자마자 꺼짐'이 아니다.
HEALTHY_AFTER_SECONDS = 60.0


def _path(data_dir: str) -> str:
    return os.path.join(data_dir, "logs", FILE)


def read_streak(data_dir: str) -> int:
    """지금까지 연달아 켜자마자 꺼진(1분을 못 버티고 정상으로 닫히지도 않은) 실행 수."""
    try:
        with open(_path(data_dir), encoding="utf-8") as handle:
            data = json.load(handle)
        return max(0, int(data.get("streak") or 0)) if isinstance(data, dict) else 0
    except (OSError, ValueError, TypeError):
        return 0


def _write(data_dir: str, streak: int) -> None:
    path = _path(data_dir)
    try:
        os.makedirs(os.path.dirname(path), exist_ok=True)
        tmp = path + ".tmp"
        with open(tmp, "w", encoding="utf-8") as handle:
            json.dump({"streak": int(streak), "at": time.time()}, handle)
            handle.flush()
            os.fsync(handle.fileno())     # 곧 꺼질 수도 있는 실행이다 - 센 것이 남아야 한다
        os.replace(tmp, path)
    except OSError:
        pass


def note_launch(data_dir: str) -> int:
    """이번 실행을 센다. **세기 전의** 수(지난번들이 연달아 켜자마자 꺼진 수)를 돌려준다.
    이미 떠 있는 창을 보여 주고 물러나는 실행은 세면 안 된다 - 자물쇠를 잡은 뒤에 부른다."""
    streak = read_streak(data_dir)
    _write(data_dir, streak + 1)
    return streak


def mark_healthy(data_dir: str) -> None:
    """1분을 버텼거나 정상으로 닫힌다 - 0으로 돌린다."""
    if read_streak(data_dir):
        _write(data_dir, 0)


def should_offer(streak: int) -> bool:
    return int(streak or 0) >= OFFER_AFTER
