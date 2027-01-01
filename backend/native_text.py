# SPDX-FileCopyrightText: 2026 ORNel
# SPDX-License-Identifier: GPL-3.0-only
"""🌐 화면 밖 창의 글 옮기기(2026-12-09, 출시_전_할일 §1-1).

앱 화면(웹 화면)은 frontend/i18n.js가 보이는 순간 영어로 바꾼다. 그런데 **파이썬이 직접 그리는 창**은 그 길을 지나지 않는다:
시작 화면(splash.py), 트레이 아이콘·메뉴·PC 알림(tray_icon.py), Windows 대화 상자(main_app.py),
파일 고르기 창의 파일 종류, 녹화 안내·경로 편집 글(recording_overlay.py·editor_overlay.py), 오류 보고 글(crash_log.py).
이 모듈이 그 자리들의 번역기다.

- 영어는 한 곳에만 적는다: frontend/i18n/en*.js. tools/i18n/export_native.js가 그중 글 부분을 en_native.json으로 내보내고
  여기서 i18n.js와 **같은 규칙**(통째 글 → 틀 → 앞 그림 글자·끝 표시 떼기 → ': ' 나누기 → 조각)으로 옮긴다.
  tests/test_native_text.py가 두 번역기의 결과를 견준다.
- 엔진·서버는 지금처럼 한국어로 글을 만들고, 창에 넣기 직전에 tr()을 지난다. 사전에 없으면 한국어 그대로(창은 깨지지 않는다).
- 언어는 앱 설정(app_settings.json의 ui_language)을 읽는다 - 앱 화면과 같은 값(ui_language.resolve). 설정을 바꾸면
  다음에 뜨는 창부터 따른다(파일이 바뀌었을 때만 다시 읽는다).
"""
import json
import os
import re
import sys
import threading
import unicodedata

from . import ui_language

HANGUL = re.compile('[가-힣]')
_WS = re.compile(r'\s+')
_LEAD_KEEP = set("'‘\"“([·")
_TRAIL = re.compile(r'^(.+?)(\s*[·—:–-])$')
_DOLLAR = re.compile(r'\$(!?)(\d)')

_lock = threading.Lock()
_lang_cache = {"stamp": None, "lang": "ko"}
_translator = None


def _base_dir():
    if getattr(sys, 'frozen', False):
        return getattr(sys, '_MEIPASS', os.path.dirname(os.path.abspath(sys.executable)))
    return os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def _settings_path():
    # 데이터 폴더 정하기는 backend/server.py의 _resolve_data_dir·splash.py의 _data_dir과 짝이다.
    override = os.environ.get('ORNEL_DATA_DIR') or os.environ.get('AUTOMOUSE_DATA_DIR')
    if override:
        data_dir = os.path.abspath(override)
    else:
        local = os.environ.get('LOCALAPPDATA')
        data_dir = os.path.join(local, 'Ornel') if local and os.path.isdir(local) else _base_dir()
    return os.path.join(data_dir, 'saves', 'app_settings.json')


def lang():
    """지금 화면 언어("ko" | "en"). 설정 파일을 못 읽으면 한국어."""
    path = _settings_path()
    try:
        stat = os.stat(path)
        stamp = (path, stat.st_mtime_ns, stat.st_size)
    except OSError:
        stamp = (path, None, None)
    with _lock:
        if stamp == _lang_cache["stamp"]:
            return _lang_cache["lang"]
    setting = None
    if stamp[1] is not None:
        try:
            with open(path, encoding='utf-8') as handle:
                data = json.load(handle)
            setting = data.get('ui_language') if isinstance(data, dict) else None
        except (OSError, ValueError):
            setting = None
    try:
        value = ui_language.resolve(setting)
    except Exception:
        value = "ko"
    with _lock:
        _lang_cache.update(stamp=stamp, lang=value)
    return value


def _norm(text):
    return _WS.sub(' ', str(text)).strip()


def _lead_symbols(key):
    """i18n.js의 /^[^\\p{L}\\p{N}'‘"“(\\[·]+(?=\\S)/u - 앞에 붙은 그림 글자·기호."""
    run = 0
    for ch in key:
        if ch in _LEAD_KEEP or unicodedata.category(ch)[0] in 'LN':
            break
        run += 1
    # 가장 길게 잡고, 바로 뒤가 빈칸 아닌 글자인 데까지 줄인다(정규식의 되돌아가기와 같다).
    for end in range(run, 0, -1):
        if end < len(key) and not key[end].isspace():
            return key[:end]
    return ''


def _js_replace(to, match):
    """JS 'g' replace의 $1·$&·$$ 처리."""
    out, i = [], 0
    while i < len(to):
        ch = to[i]
        if ch == '$' and i + 1 < len(to):
            nxt = to[i + 1]
            if nxt == '$':
                out.append('$'); i += 2; continue
            if nxt == '&':
                out.append(match.group(0)); i += 2; continue
            if nxt.isdigit():
                n = int(nxt)
                if 0 < n <= (match.re.groups or 0):
                    out.append(match.group(n) or ''); i += 2; continue
        out.append(ch); i += 1
    return ''.join(out)


class Translator:
    """frontend/i18n.js makeTranslator의 글 부분(translateText)을 그대로 옮긴 것."""

    def __init__(self, data):
        data = data or {}
        self.text = data.get('text') or {}
        self._raw_patterns = data.get('patterns') or []
        self._raw_parts = data.get('parts') or []
        self._compiled = None

    def _rules(self):
        # 틀 2,700여 개를 준비하는 데 0.2초쯤 든다 - 통째 글로 끝나는 시작 화면은 기다리지 않게 처음 쓸 때 만든다.
        # JS 정규식처럼 \w·\d·\b는 ASCII만 - 파이썬 기본(유니코드)이면 \w가 한글까지 잡는다.
        if self._compiled is None:
            self._compiled = ([(re.compile(src, re.ASCII), to) for src, to in self._raw_patterns],
                              [(re.compile(src, re.ASCII), to) for src, to in self._raw_parts])
        return self._compiled

    @property
    def patterns(self):
        return self._rules()[0]

    @property
    def parts(self):
        return self._rules()[1]

    def _fill(self, to, match):
        def one(m):
            raw, i = m.group(1), int(m.group(2))
            try:
                value = match.group(i) or ''
            except IndexError:
                value = ''
            if raw:
                return value
            inner = self.translate(value) if HANGUL.search(value) else None
            if inner is None:
                return value
            lead = re.match(r'^\s*', value).group(0)
            tail = re.search(r'\s*$', value).group(0)
            return lead + inner + tail
        return _DOLLAR.sub(one, to)

    def line(self, raw, no_parts=False):
        key = _norm(raw)
        if not key or not HANGUL.search(key):
            return None
        if key in self.text:
            return self.text[key]
        lines = str(raw).strip()
        best, best_left = None, None            # 여러 틀이 맞으면 한국어가 가장 덜 남는 것(i18n.js와 같다)
        for regex, to in self.patterns:
            m = regex.search(key)
            if m is None and lines != key:
                m = regex.search(lines)
            if m is None:
                continue
            out = self._fill(to, m)
            left = len(HANGUL.findall(out))
            if best is None or left < best_left:
                best, best_left = out, left
            if not left:
                break
        if best is not None:
            return best
        lead = _lead_symbols(key)
        if lead and len(lead) < len(key):
            inner = self.line(key[len(lead):], True)
            if inner is not None and not HANGUL.search(inner):
                return lead + inner
        trail = _TRAIL.match(key)
        if trail:
            inner = self.line(trail.group(1), True)
            if inner is not None and not HANGUL.search(inner):
                return inner + trail.group(2)
        colon = key.find(': ')
        if colon > 0:
            head = self.line(key[:colon], True)
            if head is not None and not HANGUL.search(head):
                rest = key[colon + 2:]
                tail = self.line(rest) if HANGUL.search(rest) else None
                return head + ': ' + (rest if tail is None else tail)
        if no_parts:
            return None
        out = key
        for regex, to in self.parts:
            out = regex.sub(lambda m, to=to: _js_replace(to, m), out)
        if ' · ' in key:
            changed = False
            pieces = []
            for i, seg in enumerate(key.split(' · ')):
                one = self.line(seg)
                if i > 0 and (one is None or HANGUL.search(one)):
                    dotted = self.line('· ' + seg)
                    if dotted is not None and not HANGUL.search(dotted):
                        one = re.sub(r'^·\s*', '', dotted)
                if one is None:
                    pieces.append(seg)
                    continue
                changed = True
                pieces.append(one)
            joined = ' · '.join(pieces)
            left = lambda s: len(HANGUL.findall(s))  # noqa: E731
            if changed and left(joined) <= left(out):
                return joined
        return None if out == key else out

    def translate(self, raw):
        """옮긴 글, 사전에 없으면 None(i18n.js translateText)."""
        multi = '\n' in str(raw).strip()
        whole = self.line(raw, multi)
        if whole is not None or not multi:
            return whole
        changed = False
        out = []
        for one_line in str(raw).split('\n'):
            one = self.line(one_line)
            if one is None:
                out.append(one_line)
            else:
                changed = True
                out.append(one)
        return '\n'.join(out).strip() if changed else None


def _load_translator():
    global _translator
    with _lock:
        if _translator is not None:
            return _translator
    try:
        with open(os.path.join(_base_dir(), 'frontend', 'i18n', 'en_native.json'), encoding='utf-8') as handle:
            data = json.load(handle)
        made = Translator(data)
    except Exception as exc:   # 사전이 없거나 깨져도 창은 한국어로 뜬다
        print(f"[Ornel] 화면 밖 창 영어 사전을 읽지 못했습니다: {exc}")
        made = Translator({})
    with _lock:
        if _translator is None:
            _translator = made
        return _translator


def tr(text):
    """화면 밖 창에 넣을 글 → 지금 화면 언어의 글. 한국어 화면이거나 사전에 없으면 그대로."""
    if text is None or not isinstance(text, str) or not HANGUL.search(text):
        return text
    try:
        if lang() == 'ko':
            return text
        out = _load_translator().translate(text)
    except Exception:
        return text
    if out is None:
        return text
    # 앞뒤 빈 줄은 살린다 - 대화 상자 글은 '\n\n시작 실패 기록: …'처럼 조각을 이어 붙여 만든다.
    lead = text[:len(text) - len(text.lstrip())]
    tail = text[len(text.rstrip()):]
    return lead + out.strip() + tail


def tr_types(file_types):
    """파일 고르기 창의 파일 종류('HTML 파일 (*.html;*.htm)', …)."""
    return tuple(tr(item) for item in (file_types or ()))
