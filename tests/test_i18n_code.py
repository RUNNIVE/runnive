# SPDX-FileCopyrightText: 2026 ORNel
# SPDX-License-Identifier: GPL-3.0-only
"""🌐 영어 화면(2026-12-07, 출시_전_할일 §1-1): 화면 코드(main.js 등)가 만드는 한국어 글도 영어 사전에 있다.

test_i18n_screen.py는 index.html에 처음부터 적힌 글을 본다. 이 시험은 **자바스크립트가 그때그때 만드는 글**
(알림·확인 창·목록 줄·상태 글)을 본다: tools/i18n/jslits.py로 문자열을 뽑고, tools/i18n/code_coverage.js가
frontend/i18n.js와 같은 길(text·patterns·parts·blocks)로 옮겨 보아 영어가 안 되는 글을 센다.

화면 코드에 한국어 글을 새로 넣었으면 frontend/i18n/en_code.js에 영어를 함께 넣는다(용어는 용어표.md의 English 칸).
- 통째 글: text에 "한국어": "English"
- 이름·숫자가 끼는 글(`${name}`): patterns에 ["^‘(.*?)’ 뒤에 ([\\d.,]+)초 기다립니다$", "Waits $2s after ‘$1’."]
- +로 이어 붙이는 조각: parts에 [정규식, 영어] - 한글 네 글자 이상이거나 '·'로 시작하는 조각만(짧으면 다른 글 속을 바꾼다)
- 굵은 글씨·아이콘이 섞인 칸: blocks에 칸의 글자(textContent) → 영어 HTML
화면 글이 아니면(창 제목 데이터 '메모장|Notepad', 검색용 낱말, AI에게 복사해 주는 글) tests/i18n_code_allow.json에 넣는다.
"""
import json
import os
import re
import subprocess
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, 'tools', 'i18n'))
import jslits  # noqa: E402

FILES = ('main', 'blocks', 'record_review', 'record_scenes', 'record_scene_tools', 'record_timeline', 'rehearsal_data', 'rehearsal_workspace', 'rehearsal_compare', 'rehearsal_generation', 'flowchart', 'onelist', 'app_browser', 'overlay', 'term_tips', 'help_fold', 'action_time', 'notice_box')
HANGUL = re.compile('[가-힣]')
# 검사하지 않는 파일: 번역기, AI에게 복사해 주는 글, 아이콘 규칙(글을 찾는 단어).
NOT_SCREEN = {'i18n', 'macro_prompt_template', 'ui_icons'}
# 아직 영어가 없는 파일: 모의 실행(글 39곳, 2026-12-31에 셈). 영어 화면을 켜기 전에 옮기고 FILES로 보낸다.
NOT_YET = {'scene_rehearsal'}


def _literals():
    found = {}
    for name in FILES:
        with open(os.path.join(ROOT, 'frontend', f'{name}.js'), encoding='utf-8') as handle:
            found[name] = [x for x in jslits.scan(handle.read()) if HANGUL.search(x['text'])]
    # 허락 알림 창은 글을 html 안의 <script>로 만든다
    with open(os.path.join(ROOT, 'frontend', 'approval_toast.html'), encoding='utf-8') as handle:
        html = handle.read()
    script = '\n'.join(s for s in re.findall(r'<script>(.*?)</script>', html, re.S) if len(s) > 200)
    found['approval_toast'] = [x for x in jslits.scan(script) if HANGUL.search(x['text'])]
    return found


def _uncovered():
    with tempfile.TemporaryDirectory() as tmp:
        path = os.path.join(tmp, 'lits.json')
        with open(path, 'w', encoding='utf-8') as handle:
            json.dump(_literals(), handle, ensure_ascii=False)
        out = subprocess.run(['node', os.path.join(ROOT, 'tools', 'i18n', 'code_coverage.js'), ROOT, path],
                             capture_output=True, text=True, encoding='utf-8', stdin=subprocess.DEVNULL)
    assert out.returncode == 0, out.stderr
    return json.loads(out.stdout)


def test_한국어가_든_화면_코드는_모두_검사한다():
    """새 파일을 FILES에 안 넣어 '소요 시간' 설명이 영어 화면에서 한국어로 남았다(2026-12-31)."""
    folder = os.path.join(ROOT, 'frontend')
    left = []
    for name in sorted(f[:-3] for f in os.listdir(folder) if f.endswith('.js')):
        if name in FILES or name in NOT_SCREEN | NOT_YET:
            continue
        with open(os.path.join(folder, name + '.js'), encoding='utf-8') as handle:
            if any(HANGUL.search(x['text']) for x in jslits.scan(handle.read())):
                left.append(name)
    assert left == [], 'tests/test_i18n_code.py의 FILES에 추가하세요'


def test_화면_코드가_만드는_한국어는_영어_사전에_있다():
    with open(os.path.join(ROOT, 'tests', 'i18n_code_allow.json'), encoding='utf-8') as handle:
        allowed = set(json.load(handle)['keys'])
    missing = [e for e in _uncovered() if e['key'] not in allowed]
    assert not missing, (f'영어 사전(frontend/i18n/en_code.js)에 없는 화면 코드 글 {len(missing)}곳 - 영어를 추가하거나, 화면 글이 '
                         f'아니면 tests/i18n_code_allow.json에 추가하세요:\n'
                         + '\n'.join(f"{e['where']} [{e['type']}] {e['key']!r}" for e in missing[:30]))


def test_문자열_뽑기는_정규식_안의_따옴표에_속지_않는다():
    """${…} 안의 /"/g 같은 정규식을 문자열 시작으로 읽으면 뒤의 주석까지 글로 뽑혔다(2026-12-07)."""
    src = 'const a = `x ${JSON.stringify(k).replace(/"/g, "&quot;")} y`;\n// 주석 `이건 글이 아니다`\nconst b = \'화면 글\';'
    texts = [x['text'] for x in jslits.scan(src)]
    assert '화면 글' in texts
    assert not any('주석' in t or '이건 글이 아니다' in t for t in texts)
