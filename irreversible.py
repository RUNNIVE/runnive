# SPDX-FileCopyrightText: 2026 ORNel
# SPDX-License-Identifier: GPL-3.0-only
"""되돌릴 수 없는 액션 알아보기(2026-12-12).

실행 중 AI가 길을 정한 뒤(실패 처리를 고르거나 판단에 답한 뒤)에는 보내기·삭제·결제처럼 되돌릴 수 없는
액션 앞에서 멈추고 사람에게 묻는다(macro_core._guard_irreversible). 그 '되돌릴 수 없는 액션'을 여기서 가른다.

  - 사용자가 액션 편집 창에서 정한 값(action["irreversible"] = True/False)이 먼저다.
  - 없으면 짐작한다: 액션 이름·누를 단추 글자·찾을 글자에 보내기·삭제·결제 같은 말이 있거나,
    명령 실행·영구 삭제처럼 무엇을 할지 RUNNIVE가 되돌릴 수 없는 종류면 되돌릴 수 없는 것으로 본다.
    실행 중에는 `${변수}`를 지금 값으로 펼친 글로도 본다(expand) - 누를 버튼 이름이 변수면 이름만 보고는 모른다.

짐작은 넉넉하게 한다 - 틀리면 한 번 더 묻는 것뿐이고, 사용자가 '아니오'로 끌 수 있다.
낱말 목록은 AI 기록 가져오기(backend/computer_use/analysis.py)와 함께 쓴다.
"""
import re

from backend.launch_safety import launch_script_reason

# 넉넉하게 붙이되, 화면 이름에 흔한 낱말(order 목록·sign in·주문 목록)은 동사 꼴일 때만 본다.
WORDS_EN = re.compile(r"\b(send|submit|pay|purchase|buy|delete|remove|confirm|place (an |the )?order|order now|"
                      r"checkout|check out|publish|post|transfer|approve|erase|empty trash|wire|unsubscribe|"
                      r"cancel (my |the )?(subscription|account|order))\b", re.I)
WORDS_KO = ("보내", "전송", "제출", "결제", "구매", "주문하", "주문 확정", "삭제", "지우", "확정", "승인", "게시",
            "송금", "이체", "발송", "탈퇴", "해지", "등록하")

# 사용자가 고르는 세 가지(편집 창·스크립트의 irreversible=): 짐작에 맡김 / 늘 되돌릴 수 없음 / 되돌릴 수 있음.
SETTING_VALUES = ("auto", "yes", "no")


def word_hit(text):
    """글자에 되돌릴 수 없는 일을 뜻하는 말이 있으면 그 말, 없으면 None."""
    if not isinstance(text, str) or not text.strip():
        return None
    found = WORDS_EN.search(text)
    if found:
        return found.group(0)
    return next((word for word in WORDS_KO if word in text), None)


def _texts(action):
    """짐작에 쓰는 글자: 사람이 지은 이름과, 실제로 누르거나 찾을 대상의 글자."""
    out = [action.get("name"), action.get("target_value"), action.get("element_name")]
    texts = action.get("texts")
    if isinstance(texts, (list, tuple)):
        out.extend(texts)
    elif isinstance(texts, str):
        out.append(texts)
    if action.get("type") == "find_click":
        out.append(action.get("text"))
    return [t for t in out if isinstance(t, str) and t.strip()]


def guess(action, expand=None):
    """사용자 설정 없이 짐작한 이유(사람이 읽을 짧은 글) - 되돌릴 수 있어 보이면 None.
    expand: 글자 하나의 `${변수}`를 지금 값으로 펼치는 함수(실행 중에만 있다, 비밀은 펼치지 않는다)."""
    if not isinstance(action, dict):
        return None
    expand = expand or (lambda text: text)
    atype = action.get("type")
    if atype == "notify":
        return None         # 사용자에게 보내는 알림이다 - 기본 이름 '알림 전송'의 '전송'에 걸려 AI가 고른 실행마다 멈췄다
    if atype == "run_command":
        return "명령 실행(무엇을 할지 RUNNIVE가 알 수 없음)"
    if atype == "file_op" and action.get("op") == "delete" and action.get("permanent"):
        return "파일 영구 삭제"
    if atype == "launch" and launch_script_reason(
            {key: expand(str(action.get(key) or "")) for key in ("path", "args")}):
        return "명령 창이나 스크립트를 여는 프로그램 실행"
    for text in _texts(action):
        word = word_hit(text) or word_hit(expand(text))
        if word:
            return f"'{word}'"
    return None


def setting(action):
    """편집 창에 보일 사용자 설정: 'yes' | 'no' | 'auto'."""
    value = action.get("irreversible") if isinstance(action, dict) else None
    if value is True:
        return "yes"
    if value is False:
        return "no"
    return "auto"


def reason(action, expand=None):
    """되돌릴 수 없는 액션이면 그 이유, 아니면 None. 사용자 설정이 짐작보다 먼저다."""
    choice = setting(action)
    if choice == "yes":
        return "직접 표시함"
    if choice == "no":
        return None
    return guess(action, expand)


def apply_setting(action, value):
    """편집 창·스크립트의 값('auto'|'yes'|'no')을 액션에 적는다. 'auto'면 칸을 지운다(짐작에 맡김)."""
    if value not in SETTING_VALUES:
        raise ValueError(f"irreversible는 {', '.join(SETTING_VALUES)} 중 하나여야 합니다: {value}")
    if value == "auto":
        action.pop("irreversible", None)
    else:
        action["irreversible"] = value == "yes"
