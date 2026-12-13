# SPDX-FileCopyrightText: 2026 ORNel
# SPDX-License-Identifier: GPL-3.0-only
"""🌐 화면 언어(2026-11-24 사용자 결정: 첫 출시는 한국어·영어 둘 다).

앱 설정 ui_language: "auto"(기본 - Windows 화면 언어를 따른다) / "ko" / "en".
'auto'는 Windows가 한국어면 한국어, 아니면 영어(일본어는 아직 사전이 없어 영어로).

번역은 화면에서 한다(frontend/i18n.js): 엔진·서버는 지금처럼 한국어로 글을 만들고, **사람에게 보이는 순간** 사전에서
바꾼다. 그래서 엔진의 수천 줄을 고치지 않고, 로그·AI가 읽는 글은 그대로다(AI는 한국어를 읽는다).
"""
SUPPORTED = ("ko", "en")
CHOICES = ("auto",) + SUPPORTED
_LANG_KOREAN = 0x12          # Windows 주 언어 번호(PRIMARYLANGID) - 한국어

# 영어 화면이 다 옮겨지기 전에는 '자동'도 한국어로 연다(2026-11-24). 영어 Windows인 스토어 심사 PC나 첫 사용자에게
# 반쪽 영어 화면이 기본으로 뜨면 완성도에서 바로 깎인다. 영어는 사용자가 English를 직접 골랐을 때만 켠다.
# True로 바꾸는 조건은 출시_전_할일.md §1-1(영어 기본 켜기 관문).
AUTO_ENGLISH_READY = False


def windows_language():
    """Windows 화면 언어 → "ko" | "en". 못 읽으면 "ko"(지금까지의 동작)."""
    try:
        import ctypes
        langid = ctypes.windll.kernel32.GetUserDefaultUILanguage()
    except Exception:
        return "ko"
    return "ko" if (int(langid) & 0x3FF) == _LANG_KOREAN else "en"


def resolve(setting, detect=windows_language):
    """설정값 → 실제로 쓸 언어."""
    value = str(setting or "auto").strip().lower()
    if value in SUPPORTED:
        return value
    if not AUTO_ENGLISH_READY:
        return "ko"
    return detect()
