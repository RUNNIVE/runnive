# SPDX-FileCopyrightText: 2026 ORNel
# SPDX-License-Identifier: GPL-3.0-only
"""📰 판마다 바뀐 것(4차 점검 F2).

스토어 자동 업데이트는 밤사이 들어온다. 엄격해지는 수정(창 확인으로 멈춤 등)이 그렇게 들어오면 아침에 잘 돌던 매크로가
'실패'로 끝나는데, 사용자는 무엇이 바뀌었는지 모르고 스토어엔 이전 판으로 돌아가기가 없다. 그래서

- WHATS_NEW: 업데이트 뒤 처음 켤 때 한 번 보여 줄 짧은 안내(판마다 몇 줄).
- BEHAVIOR_CHANGES: **이미 있던 매크로의 동작을 바꾸는** 규칙. 그 판보다 먼저 저장된 매크로를 처음 돌릴 때 한 번 알린다.

판을 올릴 때마다 여기 한 곳만 고친다. 번호는 build_info.APP_VERSION과 같은 꼴("1.0.0")이다.
"""

WHATS_NEW = {
    "1.0.0": [
        "같은 액션을 두 번 하지 않게(다시 시도·서머타임·중단 지점 이어 하기), 값을 읽지 못하면 앞 행 값을 입력하지 않습니다.",
        "끝까지 실행됐지만 건너뛴 실패가 있으면 '확인할 것'으로 표시됩니다.",
        "녹화한 클릭은 클릭하기 전에 위치를 확인합니다. 화면 텍스트를 변수에 저장할 때 줄과 표의 형식을 유지합니다.",
        "AI 실행에도 상태 바가 표시되고, 텔레그램에서 '⏹ 실행 정지'를 누를 수 있습니다.",
        "매크로마다 단축키, CSV에 한 줄 추가, 진행률·남은 시간, 패키지 새 버전으로 변경이 생겼습니다.",
    ],
}

# id는 한 번 정하면 바꾸지 않는다(본 사람 기록의 열쇠). since = 이 규칙이 들어온 판.
# affects = 이 규칙 때문에 **실패할 수 있는** 단계 종류 - 그 단계가 처음 실패하면 '바뀐 규칙 때문일 수 있다'고 짚는다(실패와 상관없는 규칙은 비움).
BEHAVIOR_CHANGES = [
    {"id": "plain-number-compare", "since": "1.0.0",
     "text": "변수 조건에서 앞자리가 0인 값('007')·15자리 넘는 번호·'1e3' 같은 형식은 이제 텍스트로 비교합니다(예전엔 숫자로 변경해 '007'과 '7'이 같았습니다).",
     "affects": ["trigger"]},
    {"id": "number-extract-hyphen", "since": "1.0.0",
     "text": "'숫자만 추출'은 텍스트 바로 뒤의 '-'를 빼기가 아니라 이음표로 처리합니다('A-1234' → 1234). △는 음수, 전각 숫자도 읽습니다.",
     "affects": ["text_edit", "trigger"]},
    {"id": "symbol-key-typed", "since": "1.0.0",
     "text": "키보드 액션의 기호 한 글자(@·!·= 등)는 그대로 입력합니다(예전에는 Shift가 빠져 '@' 대신 '2'가 입력됐습니다).",
     "affects": ["key_down"]},
    {"id": "black-screen-wait", "since": "1.0.0",
     "text": "모든 모니터가 검게 캡처되면(화면 보안·원격 창 최소화) 이미지·텍스트 조건을 판정하지 않고 화면이 보일 때까지 대기합니다.",
     "affects": ["trigger", "find_click"]},
    {"id": "idle-f10", "since": "1.0.0",
     "text": "대기 중 F10은 아무것도 하지 않습니다. 정지한 뒤 RUNNIVE 창은 RUNNIVE가 자동으로 최소화했을 때만 다시 표시됩니다."},
]


def version_tuple(value):
    """'1.2.3' → (1, 2, 3). 모르는 모양이면 (0,) - 가장 옛 판으로 본다."""
    parts = []
    for piece in str(value or "").strip().split("."):
        if not piece.isdigit():
            break
        parts.append(int(piece))
    return tuple(parts) or (0,)


def whats_new_since(last_seen, current):
    """last_seen 다음 판부터 current까지의 안내 [(판, [줄…])], 옛 판부터. 처음 설치(last_seen 없음)면 빈 목록."""
    if not last_seen:
        return []
    low, high = version_tuple(last_seen), version_tuple(current)
    return [(v, list(lines)) for v, lines in sorted(WHATS_NEW.items(), key=lambda kv: version_tuple(kv[0]))
            if low < version_tuple(v) <= high]


def changes_for_failure(saved_with, step_type):
    """이 매크로를 저장한 판 뒤에 들어와, 이 종류의 단계를 실패하게 할 수 있는 규칙들."""
    return [c for c in changes_for_macro(saved_with) if step_type and step_type in (c.get("affects") or ())]


def changes_for_macro(saved_with, state=None):
    """이 매크로를 마지막으로 저장한 판보다 뒤에 들어온 동작 규칙들. 판 기록이 없는 매크로는 모두.
    state(매크로 내용)를 주면 **그 매크로가 실제로 쓰는 기능에 걸리는 규칙만** 남긴다(macro_uses)."""
    base = version_tuple(saved_with)
    changes = [dict(change) for change in BEHAVIOR_CHANGES if base < version_tuple(change["since"])]
    if state is not None:
        changes = [c for c in changes if macro_uses(c["id"], state)]
    return changes


def _key_is_symbol(key):
    text = str(key or "")
    return len(text) == 1 and not text.isalnum() and not text.isspace()


# 규칙마다 '이 매크로가 그 규칙에 걸리는가'. 예전엔 판 기록이 없는 매크로(.ams 작업 - AI가 만든 것·내장 예제·꾸러미 -
# 은 판 기록이 아예 없다)를 처음 돌리면 **모든** 규칙을 알려, 처음 써 보는 사람이 내장 예제를 돌리자마자 변수 조건 '007'·
# '숫자만 뽑기' 같은 쓰지도 않는 기능의 긴 안내를 봤다(2026-11-07 실제 화면으로 확인). 규칙을 더하면 여기에도 더한다 -
# tests/test_behavior_notice_relevance.py가 빠진 규칙을 잡는다. 앱 전체에 걸리는 규칙(F10)은 매크로마다 알리지 않는다.
_USES = {
    "plain-number-compare": lambda actions, conds: any(c.get("cond_type") == "variable" for c in conds),
    "number-extract-hyphen": lambda actions, conds: any(
        a.get("type") == "text_edit" and a.get("op") == "number" for a in actions),
    "symbol-key-typed": lambda actions, conds: any(
        (a.get("type") == "key_down" and _key_is_symbol(a.get("key")))
        or (a.get("type") == "record" and any(_key_is_symbol((e or {}).get("key")) for e in a.get("events") or []
                                              if isinstance(e, dict)))
        for a in actions),
    "black-screen-wait": lambda actions, conds: any(c.get("cond_type") in ("image", "text") for c in conds) or any(
        a.get("type") == "find_click" for a in actions),
    "idle-f10": lambda actions, conds: False,
}


def macro_uses(change_id, state):
    """이 매크로(state: actions·conditions)가 그 규칙에 걸리는 기능을 쓰는가. 모르는 규칙은 알린다(안전한 쪽)."""
    rule = _USES.get(change_id)
    if rule is None:
        return True
    actions = [a for a in ((state or {}).get("actions") or {}).values() if isinstance(a, dict)]
    conds = [c for c in ((state or {}).get("conditions") or []) if isinstance(c, dict)]
    try:
        return bool(rule(actions, conds))
    except Exception:
        return True
