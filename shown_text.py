# SPDX-FileCopyrightText: 2026 ORNel
# SPDX-License-Identifier: GPL-3.0-only
"""화면·로그에 보일 글(2026-12-27 사용자 결정: 글자가 '…'로 잘려 보이는 곳을 두지 않는다).

300자까지는 그대로 다 보인다. 그보다 긴 글(긴 붙여넣기·명령 결과)만 앞부분을 보이고 남은 글자 수를 적는다.
화면 쪽 짝은 frontend/main.js의 shownText다.
"""


def shown_text(value, limit: int = 300) -> str:
    text = "" if value is None else str(value)
    return text if len(text) <= limit else f"{text[:limit]} (이하 {len(text) - limit:,}자)"
