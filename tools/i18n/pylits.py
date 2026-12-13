# SPDX-FileCopyrightText: 2026 ORNel
# SPDX-License-Identifier: GPL-3.0-only
"""파이썬(엔진·서버) 코드에서 화면으로 갈 수 있는 한국어 글을 뽑는다(2026-12-08, 출시_전_할일 §1-1).

화면 번역(frontend/i18n.js)은 엔진·서버가 보낸 글도 화면에 나타나는 순간 사전(frontend/i18n/en_engine.js)으로 옮긴다.
이 도구는 그 사전에 넣을 글의 목록을 만든다:
  - 통째 글: '실행을 멈췄습니다' → kind 'text'
  - f-string·+ 잇기·.format·% 로 이름·숫자가 끼는 글: '‘{0}’ 창을 찾지 못했습니다' → kind 'pattern'
빼는 것: 독스트링, 로그(logger.*·print), 비교·딕셔너리 키·첨자(글을 찾는 데 쓰는 낱말), 정규식.

쓰기: python tools/i18n/pylits.py <파일...>  → JSON [{where, call, kind, key}]
"""
import ast
import json
import re
import sys

HANGUL = re.compile('[가-힣]')
LOG_FUNCS = {'debug', 'info', 'warning', 'warn', 'error', 'exception', 'critical', 'print', 'log'}
LOG_OWNERS = {'logger', 'log', 'logging', '_log', 'LOG', 'LOGGER'}
REGEX_FUNCS = {'compile', 'search', 'match', 'fullmatch', 'sub', 'subn', 'findall', 'finditer', 'split'}


def _call_name(func):
    if isinstance(func, ast.Name):
        return func.id
    if isinstance(func, ast.Attribute):
        owner = func.value
        base = owner.id if isinstance(owner, ast.Name) else (owner.attr if isinstance(owner, ast.Attribute) else '')
        return f'{base}.{func.attr}' if base else func.attr
    return ''


def _is_log(name):
    if not name:
        return False
    if name == 'print':
        return True
    owner, _, attr = name.rpartition('.')
    return attr in LOG_FUNCS and (owner.split('.')[-1] in LOG_OWNERS or owner.endswith('logger'))


def _is_regex(name):
    owner, _, attr = name.rpartition('.')
    return owner in ('re', '_re', 'regex') and attr in REGEX_FUNCS


class Builder:
    """f-string·+ 잇기를 '{0}' 자리가 든 글 하나로."""

    def __init__(self):
        self.slots = 0
        self.ok = True

    def slot(self):
        out = '{%d}' % self.slots
        self.slots += 1
        return out

    def build(self, node):
        if isinstance(node, ast.Constant) and isinstance(node.value, str):
            return node.value.replace('{', '{{').replace('}', '}}') if False else node.value
        if isinstance(node, ast.JoinedStr):
            out = ''
            for v in node.values:
                if isinstance(v, ast.Constant):
                    out += str(v.value)
                else:
                    out += self.slot()
            return out
        if isinstance(node, ast.BinOp) and isinstance(node.op, ast.Add):
            return self.build(node.left) + self.build(node.right)
        if isinstance(node, ast.BinOp) and isinstance(node.op, ast.Mod) and isinstance(node.left, ast.Constant) \
                and isinstance(node.left.value, str):
            return re.sub(r'%(?:\([^)]*\))?[-+ #0]*\d*(?:\.\d+)?[sdifr]', lambda m: self.slot(), node.left.value)
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) and node.func.attr == 'format' \
                and isinstance(node.func.value, ast.Constant) and isinstance(node.func.value.value, str):
            return re.sub(r'\{[^{}]*\}', lambda m: self.slot(), node.func.value.value)
        return self.slot()


def _top_string_nodes(tree):
    """글 하나로 볼 가장 바깥 마디만(f-string 안이나 + 잇기 안의 조각은 따로 세지 않는다)."""
    parents = {}
    for parent in ast.walk(tree):
        for child in ast.iter_child_nodes(parent):
            parents[child] = parent
    return parents


def _stringy(node):
    if isinstance(node, ast.Constant) and isinstance(node.value, str):
        return True
    if isinstance(node, ast.JoinedStr):
        return True
    if isinstance(node, ast.BinOp) and isinstance(node.op, (ast.Add, ast.Mod)):
        return _stringy(node.left) or (isinstance(node.op, ast.Add) and _stringy(node.right))
    if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) and node.func.attr == 'format' \
            and isinstance(node.func.value, ast.Constant) and isinstance(node.func.value.value, str):
        return True
    return False


def scan(source, name='<src>'):
    tree = ast.parse(source)
    parents = _top_string_nodes(tree)
    docstrings = set()
    for node in ast.walk(tree):
        if isinstance(node, (ast.Module, ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)) and node.body:
            first = node.body[0]
            if isinstance(first, ast.Expr) and isinstance(first.value, ast.Constant):
                docstrings.add(first.value)
    found = []
    for node in ast.walk(tree):
        if not _stringy(node) or node in docstrings:
            continue
        parent = parents.get(node)
        # 더 큰 글의 조각이면 건너뛴다(바깥 글에서 센다)
        if _stringy(parent) and not (isinstance(parent, ast.Call)):
            continue
        if isinstance(parent, ast.JoinedStr) or isinstance(parent, ast.FormattedValue):
            continue
        # 글을 찾는 낱말: 비교·딕셔너리 키·첨자·in 검사
        if isinstance(parent, (ast.Compare, ast.Subscript)):
            continue
        if isinstance(parent, ast.Dict) and node in parent.keys:
            continue
        if isinstance(parent, (ast.Set, ast.Tuple, ast.List)):
            grand = parents.get(parent)
            if isinstance(grand, ast.Compare):
                continue
        call = ''
        up = parent
        while up is not None and not isinstance(up, ast.Call):
            if isinstance(up, (ast.stmt,)):
                break
            up = parents.get(up)
        if isinstance(up, ast.Call):
            call = _call_name(up.func)
        if _is_log(call) or _is_regex(call):
            continue
        b = Builder()
        text = b.build(node)
        if not HANGUL.search(text):
            continue
        # 딕셔너리 값이면 그 키 이름도 적는다('description'처럼 AI가 읽는 칸을 가려내는 데 쓴다)
        field = ''
        if isinstance(parent, ast.Dict):
            i = parent.values.index(node)
            k = parent.keys[i]
            field = k.value if isinstance(k, ast.Constant) and isinstance(k.value, str) else ''
        elif isinstance(parent, ast.keyword):
            field = parent.arg or ''
        found.append({'where': f'{name}:{node.lineno}', 'call': call, 'field': field,
                      'kind': 'pattern' if b.slots else 'text', 'key': text})
    return found


# 화면에 뜨지 않는 글만 있는 파일: AI가 읽는 도구 설명·설명서·안내, 개발용 도구.
AI_ONLY_FILES = {'agent_cli.py', 'backend/agent_skills.py', 'make_tester_package.py', 'make_icon.py',
                 'backend/simple_workflows.py', 'backend/trace_conversion.py', 'backend/agent_authoring.py',
                 'backend/hybrid_trace_compiler.py'}
AI_ONLY_FIELDS = {'description', 'help', 'metavar', 'prompt'}
LOOKUP_CALL = re.compile(r'(^|\.)(startswith|endswith|get|index|count|replace|split|rsplit|strip|rstrip|lstrip|find|rfind'
                         r'|setdefault|pop|partition|removeprefix|removesuffix)$')


def screen_literals(root):
    """엔진·서버 코드에서 화면에 뜰 수 있는 한국어 글(겹치면 하나만). tests/test_i18n_engine.py가 쓴다."""
    import glob
    import os
    paths = sorted(glob.glob(os.path.join(root, 'backend', '*.py')) + glob.glob(os.path.join(root, '*.py')))
    out, seen = [], set()
    for path in paths:
        rel = os.path.relpath(path, root).replace(os.sep, '/')
        if rel in AI_ONLY_FILES:
            continue
        with open(path, encoding='utf-8') as handle:
            found = scan(handle.read(), rel)
        for e in found:
            key = e['key']
            if LOOKUP_CALL.search(e['call']) or e['field'] in AI_ONLY_FIELDS or key in seen:
                continue
            if len(key) > 300 and ('`' in key or '\n#' in key or key.startswith('#')):
                continue          # AI에게 주는 긴 안내(마크다운)
            seen.add(key)
            out.append(e)
    return out


if __name__ == '__main__':
    sys.stdout.reconfigure(encoding='utf-8')
    out = []
    for path in sys.argv[1:]:
        with open(path, encoding='utf-8') as handle:
            out.extend(scan(handle.read(), path))
    print(json.dumps(out, ensure_ascii=False, indent=0))
