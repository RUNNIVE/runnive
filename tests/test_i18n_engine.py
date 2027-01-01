# SPDX-FileCopyrightText: 2026 ORNel
# SPDX-License-Identifier: GPL-3.0-only
"""🌐 영어 화면(2026-12-08, 출시_전_할일 §1-1): 엔진·서버가 보내 화면에 뜨는 한국어 글도 영어 사전에 있다.

엔진(macro_core.py)·서버(backend/)는 지금처럼 한국어로 글을 만들고, 화면(frontend/i18n.js)이 보이는 순간
사전에서 바꾼다(backend/ui_language.py 머리말). 이 시험은 tools/i18n/pylits.py로 파이썬의 한국어 글을 뽑아
tools/i18n/py_coverage.js로 옮겨 보고, 영어가 안 되는 글이 새로 생기면 실패한다.

엔진·서버에 화면에 뜰 한국어 글을 새로 넣었으면 frontend/i18n/en_engine.js에 영어를 함께 넣는다(용어는 용어표.md).
- 통째 글: text에 "한국어": "English"
- f-string으로 이름·숫자가 끼는 글: patterns에 ["^'(.*?)' 창을 찾지 못했습니다$", "Couldn't find the '$1' window"]
  (숫자 뒤에 단위가 오면 ([\\d.,]+), 여러 줄 글이면 줄바꿈을 그대로 둔 틀)
화면에 뜨지 않는 글(AI에게만 가는 오류·안내, 파일 이름, 진단 파일 안 HTML)은 tests/i18n_engine_allow.json에 넣는다.
"""
import json
import os
import subprocess
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, 'tools', 'i18n'))
import pylits  # noqa: E402


def _uncovered():
    with tempfile.TemporaryDirectory() as tmp:
        path = os.path.join(tmp, 'lits.json')
        with open(path, 'w', encoding='utf-8') as handle:
            json.dump(pylits.screen_literals(ROOT), handle, ensure_ascii=False)
        out = subprocess.run(['node', os.path.join(ROOT, 'tools', 'i18n', 'py_coverage.js'), ROOT, path],
                             capture_output=True, text=True, encoding='utf-8', stdin=subprocess.DEVNULL)
    assert out.returncode == 0, out.stderr
    return json.loads(out.stdout)


def test_엔진과_서버가_보내는_한국어는_영어_사전에_있다():
    with open(os.path.join(ROOT, 'tests', 'i18n_engine_allow.json'), encoding='utf-8') as handle:
        allowed = set(json.load(handle)['keys'])
    missing = [e for e in _uncovered() if e['key'] not in allowed]
    assert not missing, (f'영어 사전(frontend/i18n/en_engine.js)에 없는 엔진·서버 글 {len(missing)}곳 - 영어를 추가하거나, 화면에 '
                         f'표시되지 않는 글이면 tests/i18n_engine_allow.json에 추가하세요:\n'
                         + '\n'.join(f"{e['where']} [{e['kind']}] {e['key']!r}" for e in missing[:30]))


def test_글_뽑기는_fstring_자리를_번호로_바꾸고_로그는_뺀다():
    src = ('def f(name, n):\n'
           '    """독스트링은 화면 글이 아니다"""\n'
           '    logger.info(f"로그 {name}")\n'
           '    if text == "찾는 단어":\n'
           '        pass\n'
           '    raise ValueError(f"\'{name}\' 창을 {n}초 안에 찾지 못했습니다")\n')
    found = pylits.scan(src)
    assert [(e['kind'], e['key']) for e in found] == [('pattern', "'{0}' 창을 {1}초 안에 찾지 못했습니다")]


def test_여러_줄_알림은_줄바꿈을_지키며_옮겨진다():
    """엔진의 실패 알림처럼 줄바꿈이 든 글은 줄을 지킨 채 통째로 옮긴다 - 줄을 한 칸으로 합쳐 맞추면
    이름 자리가 엉뚱하게 잘려 '액션: 클릭Reason:'처럼 붙었다(2026-12-08)."""
    code = ("global.window = {}; const R = process.argv[1];"
            "for (const f of ['en','en_screen','en_code','en_engine']) require(R + '/frontend/i18n/' + f + '.js');"
            "require(R + '/frontend/i18n.js');"
            "const tr = window.ornelI18n.makeTranslator(window.ORNEL_I18N.en);"
            "console.log(JSON.stringify(tr.translateText(process.argv[2])));")
    text = "⚠️ '인사' 실행이 실패로 정지했습니다 (시작 후 2분)\n액션: 클릭\n이유: x"
    out = subprocess.run(['node', '-e', code, ROOT, text], capture_output=True, text=True, encoding='utf-8',
                         stdin=subprocess.DEVNULL)
    assert out.returncode == 0, out.stderr
    assert json.loads(out.stdout) == "⚠️ The '인사' run stopped on failure (2 min after start)\nAction: Click\nReason: x"
