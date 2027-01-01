# SPDX-FileCopyrightText: 2026 ORNel
# SPDX-License-Identifier: GPL-3.0-only
"""Ornel Script (.ams) — a text/code representation of a macro, meant to be read and
written by both humans and external AI coding agents (Claude Code, Cowork, etc.), not just the
in-app UI. See SCRIPT_FORMAT.md for the full syntax reference.

Design contract (see 세션 플랜 / 프로젝트_방향성.md):
- `parse_script`/`generate_script` operate on the *exact same dict shape* MacroEngine.save_to_file()
  writes / load_from_file() reads (actions/action_order/cycles/conditions/global_sequence/
  global_loop_*/variables/current_cycle_idx). Script mode is not a new data model - it's another
  serialization of a save file, same as how block mode is another *view* of the same engine state.
- Import is always a full replace (mirrors load_from_file): a script is a complete macro
  definition, not a partial patch. Anything not mentioned is gone after import - export first,
  edit, then import back is the always-safe round trip.
- Round-trip correctness bar: parse_script(generate_script(state)) must reconstruct `state`
  exactly. The serializer itself does not preserve formatting/whitespace/comments; the API layer
  keeps successfully imported source text keyed by the exact engine fingerprint and reuses it
  only while that state is still current.

Coverage note: this module is implemented in stages (see plan). Statement types not yet
implemented are simply not recognized by the parser (raises ScriptParseError) and not emitted by
the generator - each stage's own docstring/comment says what it covers.
"""

import re
import os
import copy
import base64
import binascii
import contextlib
import json
import threading

# 단위 → 초 변환은 엔진과 같은 표를 써야 한다(따로 두면 언젠가 어긋난다).
# macro_core는 script_format을 import하지 않으므로 순환 참조가 아니다.
import command_shells
from macro_core import MacroEngine, step_is_enabled, unit_to_seconds_multiplier, RUN_BEHAVIOR_KEYS, RUN_BEHAVIOR_FACTORY
from macro_core import WEEKDAY_CODES, parse_weekdays, time_condition_weekdays


def _format_variable_number(raw):
    """변수의 숫자 값을 `.ams`에 적을 글자로.

    엔진이 `${변수}`를 펼칠 때 쓰는 규칙(MacroEngine.format_variable_value)을 그대로
    쓴다 - 화면에 보이는 값과 파일에 적히는 값이 달라지면, 사용자는 어느 쪽이 진짜인지
    알 수 없다. 왜 6자리(%g 기본값)로는 안 되는지는 그쪽 주석에 적어 두었다."""
    return MacroEngine.format_variable_value(float(raw))
from variable_expressions import VariableExpressionError, validate_variable_expression
import judgment


class ScriptParseError(Exception):
    """Raised with a 1-indexed line number so the UI/CLI can point at exactly what's wrong."""

    def __init__(self, message, line_no=None):
        self.line_no = line_no
        self.raw_message = message
        loc = f"{line_no}행: " if line_no else ""
        super().__init__(f"{loc}{message}")


class ScriptExportError(Exception):
    """스크립트를 **만들 때** 내용을 잃게 되는 상황. 조용히 빈 값을 내보내는 대신 여기서 멈춘다.

    이미지(이미지 조건, 🔍 화면 인식 클릭)은 스크립트 텍스트에 base64로 박지 않고 script_assets
    폴더의 PNG로 빼고 이름만 남긴다. 그래서 폴더가 없으면 이미지를 뺄 데가 없는데, 예전에는
    **빈 목록으로 조용히 내보냈다.** 결과가 나빴다:
      - 화면 인식 클릭: 다시 읽을 때 "찾을 이미지 파일 이름이 필요합니다"로 파싱 실패
      - 이미지 조건: 파싱은 되는데 **이미지가 하나도 없는 조건**이 되어 영영 감지되지 않는다
    두 번째가 특히 조용해서, 사용자는 "왜 이 조건만 안 걸리지"로 한참을 쓰게 된다."""


# ====================================================
# 해석 경고: 실행은 되지만 사용자가 알아야 하는 것
# ====================================================
# 쓰이지 않은 옵션(오타 포함), 같은 이름의 액션이 줄마다 다르게 적힌 것, 보이는 표시를 지워
# 꺼진 설정 같은 것들이다. 예전에는 전부 **조용히** 넘어갔다 - `threshhold=0.9`처럼 잘못 쓴
# 옵션은 그냥 사라지고 기본값으로 돌았다. 오류로 바꾸면 이미 저장해 둔 .ams가 열리지 않게
# 되므로(실행기도 같은 파서를 쓴다), 실행 의미를 그대로 두는 것들은 경고로 알린다.
# parse_script/patch_script의 `warnings=` 목록으로 받아 가고, 검사·적용 응답에 실린다.


class _OptionDict(dict):
    """`key=value` 옵션 묶음. 해석기가 **물어본** 키를 기록한다 - 아무도 묻지 않은 키가 곧
    그 문장에서 쓰이지 않은 옵션이다(해석기마다 허용 목록을 따로 두면 언젠가 어긋난다)."""

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.asked = set()

    def get(self, key, default=None):
        self.asked.add(key)
        return super().get(key, default)

    def __getitem__(self, key):
        self.asked.add(key)
        return super().__getitem__(key)

    def __contains__(self, key):
        self.asked.add(key)
        return super().__contains__(key)


class _FlagList(list):
    """`=` 없는 낱말 옵션(ctrl, free 등). `in`으로 물어본 낱말과, 통째로 훑은 경우를 기록한다."""

    def __init__(self, *args):
        super().__init__(*args)
        self.asked = set()
        self.scanned = False

    def __contains__(self, item):
        self.asked.add(item)
        return super().__contains__(item)

    def __iter__(self):
        self.scanned = True
        return super().__iter__()


_OPTION_SCOPES = threading.local()
# `regions [...]`처럼 뒤따르는 묶음과 함께 별도 함수가 읽는 구절 이름. 낱말 목록에 함께 섞여
# 들어오지만 옵션이 아니다(묶음이 빠지면 그 구절 함수가 형식 오류를 낸다).
_CLAUSE_WORDS = {"regions", "images", "texts", "choices"}


def _register_options(*holders):
    stack = getattr(_OPTION_SCOPES, "stack", None)
    if stack:
        stack[-1].extend(holders)


@contextlib.contextmanager
def _statement_scope(build, line_no, verb):
    """한 문장을 해석하는 동안 만들어진 옵션 묶음을 모았다가, 끝나면 쓰이지 않은 것을 경고한다.
    해석이 오류로 끝나면 경고하지 않는다(오류가 이미 그 줄을 가리킨다)."""
    stack = getattr(_OPTION_SCOPES, "stack", None)
    if stack is None:
        stack = _OPTION_SCOPES.stack = []
    seen = []
    stack.append(seen)
    finished = False
    try:
        yield
        finished = True
    finally:
        stack.pop()
    if not finished or build is None:
        return
    unused, known = [], set()
    for holder in seen:
        if isinstance(holder, str):
            build.warn(line_no, holder)
            continue
        known |= {str(k) for k in holder.asked if k}
        if isinstance(holder, _OptionDict):
            unused += [f"{k}={v}" for k, v in dict.items(holder) if k not in holder.asked]
        elif not holder.scanned:
            unused += [w for w in list.__iter__(holder)
                       if w not in holder.asked and w not in _CLAUSE_WORDS]
    if unused:
        hint = f" (이 문장이 읽는 옵션: {', '.join(sorted(known))})" if known else ""
        if _doc_version() >= 2:
            # v2 문서는 새로 쓰는 글이다 - 옛 파일을 열 수 있게 봐줄 이유가 없으므로 오타를 멈춰 세운다.
            raise ScriptParseError(
                f'"{verb}" 줄에 이 문장이 모르는 옵션이 있습니다: {", ".join(unused)}{hint}', line_no)
        build.warn(line_no, f'"{verb}" 줄에서 사용되지 않은 옵션을 무시했습니다: {", ".join(unused)}{hint}')


def _scope_warn(message):
    """지금 해석 중인 문장의 줄 번호로 경고를 남긴다(문장이 무사히 끝났을 때만 나간다)."""
    stack = getattr(_OPTION_SCOPES, "stack", None)
    if stack:
        stack[-1].append(message)


_TRUE_WORDS = {"true", "on", "yes", "1"}
_FALSE_WORDS = {"false", "off", "no", "0"}


def _bool_option(kv, key, node, default=None):
    """켜기/끄기 값. 예전에는 "true"가 아니면 전부 끔으로 읽어서, `yes`나 오타가 조용히 '끔'이 됐다."""
    if key not in kv:
        return default
    word = str(kv[key]).strip().casefold()
    if word in _TRUE_WORDS:
        return True
    if word in _FALSE_WORDS:
        return False
    raise ScriptParseError(f'{key}는 true 또는 false여야 합니다: {kv[key]}', node.line_no)


def _trigger_mode_option(kv, node):
    mode = kv.get("trigger_mode", "always")
    if mode not in ("always", "appear", "disappear"):
        raise ScriptParseError(
            f'trigger_mode는 always/appear/disappear 중 하나여야 합니다: {mode}', node.line_no)
    return mode


def _check_encoding_option(spec):
    import codecs
    enc = spec.get("encoding")
    if not enc:
        return
    try:
        codecs.lookup(str(enc))
    except LookupError:
        _scope_warn(f'인코딩 "{enc}"을(를) 알 수 없습니다 — 실행하면 이 액션에서 실패합니다'
                    f'(예: utf-8, utf-8-sig, cp949).')


# ====================================================
# Script v2 읽기 (Step F-2)
# ====================================================
# v2는 v1의 **상위 집합**이다. 문서에 `version 2`가 있을 때만 v2 문법이 켜지고, 없으면 지금까지와
# 한 글자도 다르지 않게 읽는다(v1 문서에 우연히 섞인 `order=` 같은 낱말이 뜻을 바꾸지 않게).
# F-3부터 앱과 AI 경로가 새로 쓰는 .ams는 v2다(script_v2_writer.py). v1 파일은 계속 읽고, 다시 저장할
# 때에만 v2로 바뀐다.
#
# v2의 약속:
#   - 본문만으로 실행이 정해진다(보이지 않는 preserve 없이). 적지 않은 실행 설정은 '없음'이다.
#   - `meta`는 이 버전이 **실행과 무관하다고 아는** 칸만 받는다 - 지워도 실행이 같다.
#   - `keep`은 이 버전이 **모르는** 칸만 받아 해석하지 않고 그대로 붙여 둔다.
#   - 이 앱보다 높은 version은 짐작해서 적용하지 않고 거부한다.

SCRIPT_FORMAT_VERSION = 2          # 이 앱이 읽을 수 있는 가장 높은 형식
_V2_ONLY_TOP = ("settings", "input", "meta", "keep")
# 겹친 이름의 `"이름"@N`을 이름 안에 실어 나르는 보이지 않는 표시. 해석이 끝나면 떼어 낸다.
_NAME_MARK = "\u2063"
_DOC = threading.local()


def _doc_version():
    return getattr(_DOC, "version", 1)


@contextlib.contextmanager
def _document(version):
    previous = getattr(_DOC, "version", 1)
    _DOC.version = version
    try:
        yield
    finally:
        _DOC.version = previous


def _require_v2(what, line_no):
    if _doc_version() < 2:
        raise ScriptParseError(
            f"{what}은(는) Script v2 문법입니다 — 문서 첫 줄에 `version 2`를 입력하세요.", line_no)


def _scan_version(tree):
    nodes = [n for n in tree if _leading_word(n.text) == "version"]
    if not nodes:
        return 1
    if len(nodes) > 1:
        raise ScriptParseError("version 문장은 하나만 있을 수 있습니다.", nodes[1].line_no)
    node = nodes[0]
    toks = _tokenize(node.text)[1:]
    if len(toks) != 1 or toks[0][0] != "word" or not toks[0][1].isdigit():
        raise ScriptParseError("형식: version 2", node.line_no)
    _expect_no_body(node)
    version = int(toks[0][1])
    if version < 1:
        raise ScriptParseError("version은 1 이상이어야 합니다.", node.line_no)
    if version > SCRIPT_FORMAT_VERSION:
        raise ScriptParseError(
            f"이 스크립트는 형식 {version}입니다 — 이 RUNNIVE는 형식 {SCRIPT_FORMAT_VERSION}까지만 읽을 수 "
            f"있어 적용하지 않습니다. 추정해서 읽으면 모르는 설정이 알림 없이 빠집니다 - 더 새 RUNNIVE에서 "
            f"열거나 RUNNIVE를 업데이트하세요.", node.line_no)
    return version


_NAME_MARK_RE = re.compile(r'"((?:[^"\\]|\\.)*)"@(\d+)')


def document_version(text):
    """글이 선언한 형식 번호(`version N`이 없으면 1). 형식 번호 줄이 잘못됐거나 이 앱보다 높으면
    ScriptParseError."""
    return _scan_version(_build_tree(text))


def canonical_for_storage(text, assets_dir=None):
    """디스크에 쓸 .ams 글 - **항상 v2 정식 모양**이다(F-3). 글을 읽은 결과를 v2 생성기로 다시 쓰고,
    원문의 주석은 같은 문장 옆으로 옮겨 붙인다(script_v2_writer.transplant_comments).
    이미 정식 모양인 v2 글은 그대로 돌려준다(같은 글을 다시 저장해도 바뀌지 않는다)."""
    import script_v2_writer
    return script_v2_writer.canonical_text(text, assets_dir=assets_dir)


def _prepare_document(text):
    """글을 나무 모양으로 만들고 형식 번호를 정한다. v2면 `"이름"@N`을 이름 안의 표시로 바꿔 다시 만든다
    (줄 번호는 그대로 - 한 줄 안에서만 바뀐다)."""
    tree = _build_tree(text)
    version = _scan_version(tree)
    if version >= 2 and "@" in text:
        # 줄마다 따옴표 묶음을 처음부터 차례로 짚는다 - 글 전체에 한 번에 걸면 앞 문자열의 닫는 따옴표부터
        # 다음 문자열의 여는 따옴표까지를 한 묶음으로 잘못 보고, 이름이 "@1"로 시작하는 줄을 망가뜨렸다.
        def mark(m):
            if m.group(2) is None:
                return m.group(0)
            return f'"{m.group(1)}{_NAME_MARK}@{m.group(2)}"'
        tree = _build_tree("\n".join(_QUOTED_WITH_MARK_RE.sub(mark, line) for line in script_lines(text)))
    return tree, version


_QUOTED_WITH_MARK_RE = re.compile(r'"((?:[^"\\]|\\.)*)"(?:@(\d+))?')


def _split_mark(name):
    if isinstance(name, str) and _NAME_MARK in name:
        base, _sep, rest = name.partition(_NAME_MARK)
        return base, rest.lstrip("@")
    return name, None


def _ambiguity_hint(mapping, name):
    """없는 이름을 찾을 때, 같은 이름이 @번호로 갈라져 있으면 후보를 알려 준다(v2)."""
    if not isinstance(name, str) or _NAME_MARK in name:
        return ""
    candidates = sorted(k for k in mapping if isinstance(k, str) and k.startswith(name + _NAME_MARK))
    if not candidates:
        return ""
    shown = ", ".join(f'"{name}"@{_split_mark(k)[1]}' for k in candidates)
    return f" 같은 이름이 여러 개이므로 @번호를 붙여야 합니다: {shown}"


def _finalize_names(build, check_mixed=True):
    """`@N` 표시를 떼어 원래 이름으로 돌린다. 같은 이름을 @번호 없이도 쓰고 @번호로도 쓰면,
    어느 것이 어느 것인지 알 수 없으므로 거부한다(한 문서 안에서만 - 부분 수정이 얹는 기존 매크로의
    겹친 이름은 원래 번호 없이 저장돼 있다)."""
    def settle(objects, kind):
        groups = {}
        for obj in (objects if check_mixed else []):
            base, n = _split_mark(obj.get("name"))
            groups.setdefault(base, []).append(n)
        for base, numbers in groups.items():
            if None in numbers and len(numbers) > 1 and any(n is not None for n in numbers):
                raise ScriptParseError(
                    f'{kind} 이름 "{base}"이(가) @번호 없이도, @번호로도 쓰였습니다 — 겹친 이름은 모두 '
                    f'@번호를 붙이세요(예: "{base}"@1, "{base}"@2).')
            marked = [n for n in numbers if n is not None]
            if len(marked) != len(set(marked)):
                raise ScriptParseError(f'{kind} "{base}"의 @번호가 겹칩니다.')
        for obj in objects:
            base, n = _split_mark(obj.get("name"))
            if n is not None:
                obj["name"] = base
                cp = obj.get("agent_checkpoint_id")
                if isinstance(cp, str) and _NAME_MARK in cp:
                    obj["agent_checkpoint_id"] = base if n == "1" else f"{base} ({n})"
    settle(build.cycles, "사이클")
    settle(build.conditions, "조건")
    settle(list(build.actions.values()), "액션")


# ---- meta / keep (Script v2) ----
# `meta <대상> {JSON}` : 이 버전이 **실행과 무관하다고 아는** 칸(화면의 기억값, 옛 칸, 내부 id).
#                        칸마다 "지금 이 대상에서 실행에 쓰이지 않는가"를 확인한 뒤에만 받는다.
#                        그래서 meta 줄을 지워도 실행은 똑같다.
# `keep <대상> {JSON}` : 이 버전이 **모르는** 칸(더 새 Ornel이 만든 설정). 해석하지 않고 그대로 붙여
#                        둔다 - 실행에 쓰이는지 모르므로 "지워도 같다"는 약속은 하지 않는다.
# 대상: macro | cycle "이름"[@N] [step N] | action "이름"[@N] | condition "이름"[@N] | sequence N

def _always(_build, _obj):
    return True


def _mode_is_not(field, value, default=None):
    return lambda _build, obj: obj.get(field, default) != value


def _is_trigger_target(build, action):
    """트리거나 작업 목록이 이 액션을 **스텝을 거치지 않고** 직접 실행하는가 - 그러면 액션 자체의
    대기·반복·재시도가 실행에 쓰인다(_execute_trigger_target, _execute_sequence_tasks)."""
    aid = action.get("id")
    holders = [it for it in build.global_sequence if isinstance(it, dict)]
    holders += [s for c in build.cycles for s in c.get("actions", [])
                if isinstance(s, dict) and s.get("type") == "trigger"]
    for it in holders:
        if it.get("target_type") == "action" and it.get("action_id") == aid and it in build.global_sequence:
            return True
        for key in ("sequence_tasks", "nd_sequence_tasks"):
            for task in it.get(key) or []:
                if isinstance(task, dict) and task.get("target_type") == "action" and task.get("target_id") == aid:
                    return True
    return False


_WAIT_MEMORY = {
    "interval_min": _mode_is_not("interval_mode", "random", "fixed"),
    "interval_max": _mode_is_not("interval_mode", "random", "fixed"),
    "interval_min_unit": _mode_is_not("interval_mode", "random", "fixed"),
    "interval_max_unit": _mode_is_not("interval_mode", "random", "fixed"),
    "sequence_type": _mode_is_not("interval_mode", "sequence", "fixed"),
    "seq_start": _mode_is_not("interval_mode", "sequence", "fixed"),
    "seq_step": _mode_is_not("interval_mode", "sequence", "fixed"),
    "seq_custom": _mode_is_not("interval_mode", "sequence", "fixed"),
    "interval_expression": _mode_is_not("interval_mode", "expr", "fixed"),
    "interval_expr_unit": _mode_is_not("interval_mode", "expr", "fixed"),
    "loop_count": _mode_is_not("loop_mode", "count", "once"),
    "loop_duration": _mode_is_not("loop_mode", "duration", "once"),
    "loop_duration_unit": _mode_is_not("loop_mode", "duration", "once"),
}

_META_RULES = {
    "macro": {
        "current_cycle_idx": _always, "schema_version": _always,
        "global_monitors": _always, "global_cycle_order": _always,
        # 실행 순서가 비어 있으면 불러올 때(load_from_file) 이 옛 목록으로 실행 순서를 만들어 낸다 -
        # 그때는 실행에 쓰이므로 받지 않는다.
        "global_cycles": lambda b, _o: bool(b.global_sequence),
        "action_order": "special",
        "global_loop_count": lambda b, _o: b.global_loop_mode != "count",
        "global_loop_duration": lambda b, _o: b.global_loop_mode != "duration",
        "global_loop_duration_unit": lambda b, _o: b.global_loop_mode != "duration",
    },
    "cycle": {
        "loop_count": _mode_is_not("loop_mode", "count", "once"),
        "loop_duration": _mode_is_not("loop_mode", "duration", "once"),
        "loop_duration_unit": _mode_is_not("loop_mode", "duration", "once"),
        "interval_type": _always, "intervals": _always,          # 엔진이 한 번도 읽지 않는 옛 칸
        "for_each_var": _mode_is_not("loop_mode", "for_each", "once"),
        "for_each_item_var": _mode_is_not("loop_mode", "for_each", "once"),
        "for_each_index_var": _mode_is_not("loop_mode", "for_each", "once"),
        "repeat_interval_min": _mode_is_not("repeat_interval_mode", "random", "fixed"),
        "repeat_interval_max": _mode_is_not("repeat_interval_mode", "random", "fixed"),
        "repeat_interval_min_unit": _mode_is_not("repeat_interval_mode", "random", "fixed"),
        "repeat_interval_max_unit": _mode_is_not("repeat_interval_mode", "random", "fixed"),
        "repeat_sequence_type": _mode_is_not("repeat_interval_mode", "sequence", "fixed"),
        "repeat_seq_start": _mode_is_not("repeat_interval_mode", "sequence", "fixed"),
        "repeat_seq_step": _mode_is_not("repeat_interval_mode", "sequence", "fixed"),
        "repeat_seq_custom": _mode_is_not("repeat_interval_mode", "sequence", "fixed"),
        "window_binding": "special",
    },
    "step": dict(_WAIT_MEMORY, **{
        "interval": lambda _b, o: o.get("interval_mode", "fixed") in ("random", "sequence"),
        "interval_unit": lambda _b, o: o.get("interval_mode", "fixed") == "random",
        "name": _always,
        "memo": _always,          # 📝 사람이 남긴 메모 - 실행에 쓰이지 않는다
    }),
    "action": dict({
        "id": "special",
        "memo": _always,
        # 액션 자체의 대기·반복은 스텝이 늘 덮어쓴다 - 단, 트리거가 액션을 직접 실행하면 쓰인다.
        **{k: (lambda b, o: not _is_trigger_target(b, o)) for k in (
            "interval", "interval_unit", "interval_mode", "interval_min", "interval_max",
            "interval_min_unit", "interval_max_unit", "loop_mode", "loop_count", "loop_duration",
            "loop_duration_unit", "loops")},
        **{k: (lambda _b, o: not o.get("retry_enabled")) for k in (
            "retry_cond_index", "retry_max", "retry_timeout", "retry_timeout_unit", "retry_expect",
            "retry_on_fail")},
    }),
    "sequence": dict(_WAIT_MEMORY, **{
        "interval": lambda _b, o: o.get("interval_mode", "fixed") in ("random", "sequence"),
        "interval_unit": lambda _b, o: o.get("interval_mode", "fixed") == "random",
        "var_edit_operator": lambda _b, o: not o.get("var_edit_name"),
        "var_edit_value": lambda _b, o: not o.get("var_edit_name"),
        "var_edit_expression": lambda _b, o: not o.get("var_edit_name"),
        "var_edit_text": lambda _b, o: not o.get("var_edit_name"),
        "target_index": lambda _b, o: o.get("target_type") != "cycle",
        "name": _always,
    }),
    "condition": {},
}

_META_HEAD_RE = re.compile(r"^(meta|keep)\s+(macro|cycle|action|condition|sequence)\b\s*(.*)$", re.S)
_QUOTED_HEAD_RE = re.compile(r'^"((?:[^"\\]|\\.)*)"\s*')


def _meta_target(kind, rest, build, node):
    """(대상 객체, 대상 종류, 남은 글)."""
    if kind == "macro":
        return build, "macro", rest
    if kind == "sequence":
        m = re.match(r"^(\d+)\s*", rest)
        if not m:
            raise ScriptParseError("형식: meta sequence 3 {...} (실행 순서의 몇 번째 항목인지, 1부터)", node.line_no)
        n = int(m.group(1))
        if not (1 <= n <= len(build.global_sequence)):
            raise ScriptParseError(f"실행 순서에 {n}번째 항목이 없습니다.", node.line_no)
        return build.global_sequence[n - 1], "sequence", rest[m.end():]
    m = _QUOTED_HEAD_RE.match(rest)
    if not m:
        raise ScriptParseError(f'형식: {_leading_word(node.text)} {kind} "이름" {{...}}', node.line_no)
    name = _unquote(m.group(1))
    rest = rest[m.end():]
    if kind == "cycle":
        if name not in build._cycle_name_to_index:
            raise ScriptParseError(f'"{name}" 사이클이 없습니다.'
                                   + _ambiguity_hint(build._cycle_name_to_index, name), node.line_no)
        cyc = build.cycles[build._cycle_name_to_index[name]]
        sm = re.match(r"^step\s+(\d+)\s*", rest)
        if sm:
            steps = [s for s in cyc.get("actions", []) if isinstance(s, dict) and s.get("type") not in (
                "trigger_end", "record_group_start", "record_group_end")]
            n = int(sm.group(1))
            if not (1 <= n <= len(steps)):
                raise ScriptParseError(f'사이클 "{name}"에 {n}번째 액션이 없습니다.', node.line_no)
            return steps[n - 1], "step", rest[sm.end():]
        return cyc, "cycle", rest
    if kind == "action":
        if name not in build._action_name_to_id:
            raise ScriptParseError(f'"{name}" 액션이 없습니다.'
                                   + _ambiguity_hint(build._action_name_to_id, name), node.line_no)
        return build.actions[build._action_name_to_id[name]], "action", rest
    if name not in build._condition_name_to_index:
        raise ScriptParseError(f'"{name}" 조건이 없습니다.'
                               + _ambiguity_hint(build._condition_name_to_index, name), node.line_no)
    return build.conditions[build._condition_name_to_index[name]], "condition", rest


def _rename_action_id(build, action, new_id, node):
    old_id = action.get("id")
    if new_id == old_id:
        return
    if not isinstance(new_id, str) or not new_id or new_id in build.actions:
        raise ScriptParseError(f"meta의 액션 id가 올바르지 않거나 이미 사용되고 있습니다: {new_id}", node.line_no)
    build.actions = {(new_id if k == old_id else k): v for k, v in build.actions.items()}
    action["id"] = new_id
    build.action_order = [new_id if a == old_id else a for a in build.action_order]
    for name_, aid in list(build._action_name_to_id.items()):
        if aid == old_id:
            build._action_name_to_id[name_] = new_id
    for cyc in build.cycles:
        for step in cyc.get("actions", []):
            if isinstance(step, dict) and step.get("action_id") == old_id:
                step["action_id"] = new_id
    for item in build.global_sequence:
        if isinstance(item, dict) and item.get("action_id") == old_id:
            item["action_id"] = new_id


def _apply_meta_or_keep(node, build):
    from script_known_fields import KNOWN_FIELDS
    _expect_no_body(node)
    m = _META_HEAD_RE.match(node.text)
    if not m:
        raise ScriptParseError(
            '형식: meta|keep macro|cycle "이름" [step N]|action "이름"|condition "이름"|sequence N {JSON}',
            node.line_no)
    word, kind, rest = m.groups()
    target, kind, rest = _meta_target(kind, rest.strip(), build, node)
    try:
        payload, end = json.JSONDecoder().raw_decode(rest.strip())
    except json.JSONDecodeError as e:
        raise ScriptParseError(f"{word} 줄의 끝에는 JSON 객체({{...}})가 와야 합니다({e.msg}).", node.line_no)
    if rest.strip()[end:].strip() or not isinstance(payload, dict):
        raise ScriptParseError(f"{word} 줄의 끝에는 JSON 객체({{...}}) 하나만 와야 합니다.", node.line_no)

    if word == "keep":
        if kind == "macro":
            raise ScriptParseError("keep macro는 아직 지원하지 않습니다(이 버전은 매크로 전체에 모르는 항목을 "
                                   "저장할 곳이 없습니다).", node.line_no)
        known = sorted(k for k in payload if k in KNOWN_FIELDS)
        if known:
            raise ScriptParseError(
                f"keep에는 이 버전이 모르는 항목만 올 수 있습니다 — 아는 칸: {', '.join(known)}. 실행에 사용되면 "
                f"본문 문법으로, 아니면 meta에 입력하세요.", node.line_no)
        for key, value in payload.items():
            target[key] = copy.deepcopy(value)
        return

    rules = _META_RULES[kind]
    for key, value in payload.items():
        rule = rules.get(key)
        if rule is None:
            if key in KNOWN_FIELDS:
                raise ScriptParseError(
                    f"{key}는 실행에 쓰일 수 있는 값이라 meta에 둘 수 없습니다 — 본문 문법으로 입력하세요.",
                    node.line_no)
            raise ScriptParseError(
                f"meta에는 이 버전이 실행과 무관하다고 아는 항목만 올 수 있습니다: {key} — 이 버전이 모르는 "
                f"항목이면 keep에 입력하세요.", node.line_no)
        if rule == "special":
            if key == "id":
                _rename_action_id(build, target, value, node)
            elif key == "action_order":
                _apply_action_order_meta(build, value, node)
            else:
                _apply_window_meta(target, value, node)
            continue
        if not rule(build, target):
            raise ScriptParseError(
                f"{key}는 지금 이 {kind}에서 실행에 사용되는 값이라 meta에 둘 수 없습니다 — 본문에 입력하세요"
                f"(본문을 수정해 이 값이 사용되게 됐다면 이 meta 줄에서 {key} 칸을 삭제하면 됩니다).",
                node.line_no)
        if kind == "macro":
            setattr(build, key if key != "current_cycle_idx" else "current_cycle_idx", copy.deepcopy(value))
        else:
            target[key] = copy.deepcopy(value)


def _apply_action_order_meta(build, value, node):
    """액션 목록의 보기 순서(앱의 액션 목록 칸 순서 - 실행과 무관). 이름의 목록으로 적고, 같은 이름이
    여럿이면 k번째로 나온 그 이름이 `"이름"@k`다. 적히지 않은 액션은 원래 순서대로 뒤에 붙는다."""
    if not isinstance(value, list) or not all(isinstance(v, str) for v in value):
        raise ScriptParseError("meta의 action_order는 액션 이름(텍스트)의 목록이어야 합니다.", node.line_no)
    by_name = {}
    for aid in build.action_order:
        if aid in build.actions:
            base, n = _split_mark(build.actions[aid].get("name"))
            by_name.setdefault(base, {})[n] = aid
    seen, order = {}, []
    for name in value:
        k = seen.get(name, 0) + 1
        seen[name] = k
        pool = by_name.get(name) or {}
        aid = pool.get(None) if k == 1 and None in pool else pool.get(str(k))
        if aid is None or aid in order:
            raise ScriptParseError(f'meta의 action_order에 없는 액션이 있습니다: "{name}"', node.line_no)
        order.append(aid)
    build.action_order = order + [aid for aid in build.action_order if aid not in order]


def _apply_window_meta(cyc, value, node):
    """창 바인딩의 기억값: 바인딩이 꺼져 있으면 통째로(enabled=false), 켜져 있으면 정렬을 껐을 때의
    위치·크기만 받는다."""
    current = cyc.get("window_binding")
    if not isinstance(value, dict):
        raise ScriptParseError("meta의 window_binding은 JSON 객체여야 합니다.", node.line_no)
    if not (isinstance(current, dict) and current.get("enabled")):
        if value.get("enabled"):
            raise ScriptParseError(
                "켜진 창 바인딩은 실행에 사용되므로 meta가 아니라 사이클 머리줄의 window=로 입력하세요.", node.line_no)
        cyc["window_binding"] = copy.deepcopy(value)
        return
    memory = {"align_x", "align_y", "align_width", "align_height"}
    extra = sorted(k for k in value if k not in memory)
    if extra or current.get("align_enabled"):
        raise ScriptParseError(
            "켜진 창 바인딩에서 meta로 둘 수 있는 것은 정렬을 껐을 때의 위치·크기(align_x/y/width/height)뿐입니다.",
            node.line_no)
    current.update(copy.deepcopy(value))


def _sequence_wait_until_node(child):
    """실행 순서의 `wait until "조건" ...` = 그 자리에서 기다리는 when(한 줄)."""
    parts = child.text.split(None, 2)
    sub = _Node(child.line_no, "when " + (parts[2] if len(parts) > 2 else ""))
    sub.children = child.children
    return sub


def _is_wait_until(node):
    parts = node.text.split(None, 2)
    return len(parts) >= 2 and parts[0] == "wait" and parts[1] == "until"


def _parse_flat_when(node, build, prefix_words):
    """한 줄짜리 기다림(`wait until "조건" ...` 또는 v2의 몸체 없는 `when "조건" ...`)을
    사이클 안 트리거 스텝으로. 앱(고급 모드)이 트리거를 넣는 모양과 같다 - 트리거 바로 뒤에 끝 표시."""
    if node.children:
        raise ScriptParseError(
            "wait until은 한 줄 문장입니다 — 여기서 조건을 기다린 뒤 **다음 줄로 바로 이어서** 실행합니다"
            "(아래 줄들이 조건에 묶이지 않으므로 들여쓰지 마세요).", node.children[0].line_no)
    rest = node.text.split(None, prefix_words)[prefix_words] if len(node.text.split(None, prefix_words)) > prefix_words else ""
    return _parse_when_header(_Node(node.line_no, "when " + rest + ":"), build)


_PAUSE_KEYS = {
    "interval_mode": "repeat_interval_mode", "interval": "repeat_interval",
    "interval_unit": "repeat_interval_unit", "interval_min": "repeat_interval_min",
    "interval_min_unit": "repeat_interval_min_unit", "interval_max": "repeat_interval_max",
    "interval_max_unit": "repeat_interval_max_unit", "sequence_type": "repeat_sequence_type",
    "seq_start": "repeat_seq_start", "seq_step": "repeat_seq_step", "seq_custom": "repeat_seq_custom",
}


def _parse_cycle_v2_options(kv, node):
    """사이클 머리줄의 v2 옵션: step_wait=(스텝 기본 대기), order=(사용자 지정 실행 순서),
    pause=(반복 사이 대기). 값의 문법은 `wait` 줄과 같다(예: pause="random min=1s max=2s")."""
    out = {}
    if "step_wait" in kv:
        out["step_wait"] = _parse_wait(_Node(node.line_no, "wait " + kv["step_wait"]))
    if "order" in kv:
        order = str(kv["order"]).replace(" ", "")
        if not re.fullmatch(r"\d+(-\d+)*", order):
            raise ScriptParseError(
                f'order는 실행할 액션 번호를 -로 이은 것이어야 합니다(예: order="3-1-2"): {kv["order"]}',
                node.line_no)
        out["order"] = order
    if "pause" in kv:
        fields = _parse_wait(_Node(node.line_no, "wait " + kv["pause"]))
        if fields.get("interval_mode") == "expr":
            raise ScriptParseError("pause에는 수식(expr) 대기를 사용할 수 없습니다.", node.line_no)
        out["pause"] = {_PAUSE_KEYS[k]: v for k, v in fields.items() if k in _PAUSE_KEYS}
    return out


def _apply_cycle_v2(cyc, options):
    """v2 사이클 본문은 실행에 쓰이는 값을 모두 말한다 - 적지 않은 순서·반복 사이 대기는 '없음'이다."""
    if "order" in options:
        cyc["action_order_str"] = options["order"]
    else:
        cyc.pop("action_order_str", None)
    for key in _PAUSE_KEYS.values():
        cyc.pop(key, None)
    if "pause" in options:
        cyc.update(options["pause"])


def _parse_settings_statement(node, build):
    """`settings hide_overlay=on stop_on_user_input=on ...` - 매크로 전체의 실행 설정(v2)."""
    kv, _flags = _parse_kv_words([t[1] for t in _tokenize(node.text)[1:] if t[0] == "word"])
    build._run_settings.update(key for key in RUN_BEHAVIOR_KEYS if key in kv)
    build.hide_overlay = _bool_option(kv, "hide_overlay", node, build.hide_overlay)
    build.use_antiban = _bool_option(kv, "use_antiban", node, build.use_antiban)
    build.stop_on_user_input = _bool_option(kv, "stop_on_user_input", node, build.stop_on_user_input)
    build.takeover_pause = _bool_option(kv, "takeover_pause", node, build.takeover_pause)
    build.yield_to_others = _bool_option(kv, "yield_to_others", node, build.yield_to_others)
    build.skip_run_options_prompt = _bool_option(
        kv, "skip_run_options_prompt", node, build.skip_run_options_prompt)
    _expect_no_body(node)


_V2_VAR_CLAUSE_RE = re.compile(r"(?:^|\s)var\s+(\S.*)$")
_VAR_EDIT_KEYS = ("var_edit_name", "var_edit_operator", "var_edit_value", "var_edit_expression",
                  "var_edit_text")


def _note_unread_tokens(tokens):
    """해석기가 끝까지 읽지 않는 문장(좌표 뒤를 보지 않는 click 등)의 남은 토큰을, 아무도
    묻지 않은 옵션으로 등록한다 - 문장이 끝나면 "쓰이지 않은 옵션"으로 경고된다."""
    words = [t[1] for t in tokens if t[0] == "word"]
    _kv, flags = _parse_kv_words(words)
    for kind, value in tokens:
        if kind == "paren":
            list.append(flags, f"({value})")
        elif kind == "bracket":
            list.append(flags, f"[{value}]")
        elif kind == "str":
            list.append(flags, f'"{value}"')


# ====================================================
# Tokenization: indentation -> tree, then a line -> word/quoted-string/paren/bracket tokens
# ====================================================

class _Node:
    __slots__ = ("line_no", "text", "children")

    def __init__(self, line_no, text):
        self.line_no = line_no
        self.text = text
        self.children = []


def _strip_comment(content):
    # A "#" starts a comment unless it's inside a quoted string.
    # 따옴표 안의 `\`는 다음 글자를 그대로 넘긴다(_q의 이스케이프와 같다). 예전에는 "바로 앞 글자가 `\`인
    # 따옴표"를 모두 이스케이프로 봐서, `"C:\\폴더\\"`처럼 `\`로 끝나는 문자열 뒤의 주석이나 `#`이 든 다음
    # 문자열을 잘못 잘랐다.
    out = []
    in_str = False
    i = 0
    while i < len(content):
        c = content[i]
        if in_str and c == "\\" and i + 1 < len(content):
            out.append(content[i:i + 2])
            i += 2
            continue
        if c == '"':
            in_str = not in_str
            out.append(c)
        elif c == "#" and not in_str:
            break
        else:
            out.append(c)
        i += 1
    return "".join(out).rstrip()


def script_lines(text):
    """스크립트의 줄. str.splitlines()는 쓰지 않는다 - 워드·엑셀에서 복사한 글에 든 세로 탭(\\x0b) 같은 글자도 줄 끝으로
    봐서, 따옴표 안에 그런 글자가 있는 매크로는 저장할 수 없었다(2027-01-02)."""
    return text.replace("\r\n", "\n").replace("\r", "\n").split("\n")


def _build_tree(text):
    """Turns indented script text into a forest of _Node. Blank lines and comment-only lines are
    dropped. Leading tabs use fixed four-column tab stops; tabs after the first non-whitespace
    character remain ordinary token/string content and never affect nesting."""
    root = []
    stack = [(-1, root)]  # (indent_width, list to append same-level siblings into)
    for line_no, raw in enumerate(script_lines(text), start=1):
        prefix_len = len(raw) - len(raw.lstrip(" \t"))
        leading = raw[:prefix_len]
        indent = len(leading.expandtabs(4))
        normalized = (" " * indent) + raw[prefix_len:]
        content = _strip_comment(normalized.rstrip())
        stripped = content.strip()
        if not stripped:
            continue
        while indent <= stack[-1][0]:
            stack.pop()
        node = _Node(line_no, stripped)
        stack[-1][1].append(node)
        stack.append((indent, node.children))
    return root


_TOKEN_RE = re.compile(
    r'"((?:[^"\\]|\\.)*)"'                   # 1: quoted string
    r"|\(([^()]*)\)"                         # 2: (...)
    # 3: [...] — 안에 든 따옴표 문자열은 통째로 건너뛴다. 예전엔 `[^\[\]]*`라서
    # texts ["가]나"] 처럼 검색어에 ']'가 하나만 있어도 묶음이 거기서 끊겼고,
    # '[' 가 있으면 아예 대괄호로 인식되지 않아 "형식: texts [...]" 오류가 났다.
    r'|\[((?:"(?:[^"\\]|\\.)*"|[^\[\]"])*)\]'
    r'|([^\s"=]+="(?:[^"\\]|\\.)*"[^\s]*)'   # 4: key="값" (공백 포함) - 5번보다 먼저 와야 한다
    r"|(\S+)"                                # 5: bare word
)

# 위 3번 갈래는 따옴표가 짝이 맞는 것을 전제한다. 이스케이프를 넣기 전 버전이 내보낸 .ams는
# 검색어에 따옴표가 있으면 texts ["체력"물약"] 처럼 짝이 안 맞게 적혀 있는데, 그런 줄은
# 3번이 통째로 실패해서 **파일이 아예 안 열린다**(예전 앱에서는 내용이 잘린 채로나마 열렸다).
# 그럴 때만 예전 규칙(따옴표를 모르는 대괄호)으로 한 번 더 읽어 최소한 열리게 한다.
# 두 정규식을 순서대로 시도하는 방식이라, 한 정규식에 두 갈래를 넣었을 때 생기는
# 되추적 폭발(따옴표가 많은 줄에서 지수 시간)이 없다.
_TOKEN_RE_LEGACY_BRACKET = re.compile(
    r'"((?:[^"\\]|\\.)*)"'
    r"|\(([^()]*)\)"
    r"|\[([^\[\]]*)\]"
    r'|([^\s"=]+="(?:[^"\\]|\\.)*"[^\s]*)'
    r"|(\S+)"
)


_ESCAPES = {"\\": "\\\\", '"': '\\"', "\n": "\\n", "\r": "\\r", "\t": "\\t"}
_UNESCAPES = {"\\": "\\", '"': '"', "n": "\n", "r": "\r", "t": "\t"}


def _q(value):
    """사용자 문자열을 스크립트에 넣을 수 있는 따옴표 리터럴로 만든다.

    **이스케이프 없이 그냥 감싸면 이름이 문법이 된다.** 예전에는 f'"{name}"'로 감싸기만
    해서, 이름에 따옴표가 들어간 액션을 왕복시키면 좌표가 바뀌고 없던 액션이 생겼다:

        이름 '정상클릭" at (9999, 9999) x"' 좌표 (10,20)
        -> 왕복 후: 이름 '정상클릭', 좌표 (9999, 9999)

    조건의 검색 문자열에 줄바꿈을 넣으면 새 최상위 문장이 만들어져 사용자가 만든 적 없는
    액션이 생겼다. 이름·검색어는 어느 입력 경로에도 검증이 없으므로(액션/사이클/조건
    수정 API 전부) 여기서 막는 것이 맞다.

    파서 쪽은 원래부터 `\\"`를 해제하고 있었다(_tokenize). 생성만 빠져 있었다."""
    text = "" if value is None else str(value)
    return '"' + "".join(_ESCAPES.get(ch, ch) for ch in text) + '"'


def _unquote(raw):
    """_q가 만든 리터럴의 내용을 되돌린다. 모르는 이스케이프는 문자 그대로 둔다
    (예전 파일이 `\\z` 같은 걸 담고 있어도 깨지지 않게)."""
    out = []
    i = 0
    while i < len(raw):
        ch = raw[i]
        if ch == "\\" and i + 1 < len(raw):
            nxt = raw[i + 1]
            out.append(_UNESCAPES.get(nxt, "\\" + nxt))
            i += 2
            continue
        out.append(ch)
        i += 1
    return "".join(out)


def _tokenize(s):
    """Splits the remainder of a statement line into ("str"|"paren"|"bracket"|"word", value)
    tokens, respecting quoted strings and parenthesized/bracketed groups as single tokens."""
    tokens = _tokenize_with(s, _TOKEN_RE)
    # 대괄호 묶음이 만들어지지 못하고 '['나 ']'가 낱말에 섞여 남았다면, 따옴표 짝이 안 맞는
    # 옛 파일일 가능성이 높다(_TOKEN_RE_LEGACY_BRACKET 주석 참고). 그때만 예전 규칙으로
    # 다시 읽는다 - 지금 생성기가 쓰는 파일은 늘 짝이 맞으므로 이 길로 오지 않는다.
    if any(kind == "word" and ("[" in value or "]" in value) for kind, value in tokens):
        return _tokenize_with(s, _TOKEN_RE_LEGACY_BRACKET)
    return tokens


def _tokenize_with(s, token_re):
    tokens = []
    for m in token_re.finditer(s):
        if m.group(1) is not None:
            tokens.append(("str", _unquote(m.group(1))))
        elif m.group(2) is not None:
            tokens.append(("paren", m.group(2).strip()))
        elif m.group(3) is not None:
            tokens.append(("bracket", m.group(3).strip()))
        elif m.group(4) is not None:
            # `key="값"` 통째로 한 word. 값에 공백이 있어도 안 쪼개진다
            # (예전엔 window="내 창 제목"이 세 토큰으로 갈라져 제목을 잃었다).
            tokens.append(("word", m.group(4)))
        else:
            tokens.append(("word", m.group(5)))
    return tokens


def _leading_word(text):
    """The first whitespace-delimited token, used to dispatch on a statement's keyword. Strips a
    trailing ':' so a bare block header with no arguments (e.g. "sequence:") is recognized the
    same as one with arguments ("cycle \"x\":" - whose ':' already lands on a later token, not
    this one, since a name always separates it from the keyword)."""
    word = text.split(None, 1)[0]
    if word.endswith(":") and len(word) > 1:
        word = word[:-1]
    return word


def _expect_no_body(node):
    if node.children:
        raise ScriptParseError(
            f'"{node.text}" 아래에는 들여쓰기된 내용이 올 수 없습니다(단일 줄 명령입니다).',
            node.children[0].line_no,
        )


def _parse_point(raw, line_no):
    """화면 좌표 (x, y). **정수로** 돌려준다.

    예전에는 float로 돌려줬는데, 화면 좌표는 픽셀이라 소수점이 의미가 없을 뿐 아니라
    실제 문제를 일으켰다: 스크립트 모드에 들렀다 나오기만 해도 모든 좌표가
    [100, 200] -> [100.0, 200.0]으로 바뀌고, 그러면 macro_fingerprint()가 달라져
    **아무것도 안 고쳤는데 "저장 안 한 변경이 있다"** 가 된다(종료 확인창이 뜨고
    자동 저장이 1분마다 돈다). 같은 파일의 _parse_rect는 이미 int(float(p))를 쓰고 있어
    검색 범위만 정수였고, 좌표만 어긋나 있었다.

    float를 한 번 거치는 이유: "100.0"처럼 소수점이 붙은 입력도 받아주기 위해서다."""
    parts = [p.strip() for p in raw.split(",")]
    if len(parts) != 2:
        raise ScriptParseError(f'좌표는 "(x, y)" 형식이어야 합니다: ({raw})', line_no)
    try:
        return [int(float(parts[0])), int(float(parts[1]))]
    except ValueError:
        raise ScriptParseError(f'좌표 값이 숫자가 아닙니다: ({raw})', line_no)


def _parse_rect(raw, line_no):
    parts = [p.strip() for p in raw.split(",")]
    if len(parts) != 4:
        raise ScriptParseError(f'검색 범위는 "(x1, y1, x2, y2)" 형식이어야 합니다: ({raw})', line_no)
    try:
        return [int(float(p)) for p in parts]
    except ValueError:
        raise ScriptParseError(f'검색 범위 값이 숫자가 아닙니다: ({raw})', line_no)


def _extract_regions_clause(tokens, node):
    """Scans a condition's token list for a bare `regions [(x1,y1,x2,y2) ...]` clause and returns
    (regions_or_None, remaining_tokens). Can't be a `key=[...]` composite: the tokenizer only
    carves out [...]/(...) as their own token when whitespace-separated from what precedes them
    (the same reason `multi`'s point list is its own bracket token, not glued to a key=) - so
    `regions` has to be a bare keyword immediately followed by its own bracket token, like `multi`."""
    for idx, tok in enumerate(tokens):
        if tok == ("word", "regions"):
            if idx + 1 >= len(tokens) or tokens[idx + 1][0] != "bracket":
                raise ScriptParseError('형식: regions [(x1,y1,x2,y2) (x3,y3,x4,y4) ...]', node.line_no)
            point_toks = _tokenize(tokens[idx + 1][1])
            regions = [_parse_rect(t[1], node.line_no) for t in point_toks if t[0] == "paren"]
            return regions, tokens[:idx] + tokens[idx + 2:]
    return None, tokens


def _format_rect(r):
    x1, y1, x2, y2 = r
    return f"({int(x1)}, {int(y1)}, {int(x2)}, {int(y2)})"


def _asset_image_path(assets_dir, fn, line_no):
    """그림 이름 → 그림 폴더 안의 경로. 폴더 밖(`../`, 드라이브·`\\서버\공유` 경로)이면 ScriptParseError.

    남이 준 글(📦 꾸러미, AI가 쓴 .ams)이 이 PC의 아무 파일이나 매크로 안으로 읽어 들이지 못하게 한다.
    `\\서버\…`는 존재 확인만 해도 그 서버에 접속을 시도하므로(로그인 정보가 건네질 수 있다) **확인 전에** 막는다.
    그림을 읽는 곳(조건 images, 화면 인식 클릭 image)은 모두 이 함수를 지난다."""
    root = os.path.abspath(assets_dir)
    path = os.path.join(assets_dir, fn)
    try:
        inside = (not os.path.isabs(fn) and not str(fn).startswith(("\\", "//"))
                  and os.path.commonpath([root, os.path.abspath(path)]) == root)
    except ValueError:                      # 다른 드라이브
        inside = False
    if not inside:
        raise ScriptParseError(f'이미지 파일은 이미지 폴더 안의 것만 사용할 수 있습니다: {fn}', line_no)
    return path


def _extract_images_clause(tokens, node, assets_dir):
    """Scans an image condition's token list for a bare `images ["a.png" "b.png" ...]` clause -
    same bracket-clause shape as _extract_regions_clause (see that function's docstring for why
    it can't be `images=[...]`), but holding quoted filenames instead of parenthesized rects.
    Returns (list_of_base64_or_None, remaining_tokens); None means the clause wasn't present at
    all (as opposed to present-but-empty, which is a legitimate `images []` - see
    macro_core.py's vacuous-truth guard on an emptied-out condition)."""
    for idx, tok in enumerate(tokens):
        if tok == ("word", "images"):
            if idx + 1 >= len(tokens) or tokens[idx + 1][0] != "bracket":
                raise ScriptParseError('형식: images ["파일1.png" "파일2.png" ...]', node.line_no)
            filenames = [t[1] for t in _tokenize(tokens[idx + 1][1]) if t[0] == "str"]
            if filenames and not assets_dir:
                raise ScriptParseError('이미지 파일을 읽으려면 assets_dir가 필요합니다.', node.line_no)
            images = []
            for fn in filenames:
                path = _asset_image_path(assets_dir, fn, node.line_no)
                if not os.path.exists(path):
                    raise ScriptParseError(f'이미지 파일을 찾을 수 없습니다: {fn}', node.line_no)
                with open(path, "rb") as f:
                    images.append(base64.b64encode(f.read()).decode("ascii"))
            return images, tokens[:idx] + tokens[idx + 2:]
    return None, tokens


def _extract_texts_clause(tokens, node):
    """Scans a text condition's token list for a bare `texts ["a" "b" ...]` clause. Returns
    (list_of_strings_or_None, remaining_tokens) - None means absent, [] means present-but-empty
    (same distinction as _extract_images_clause)."""
    for idx, tok in enumerate(tokens):
        if tok == ("word", "texts"):
            if idx + 1 >= len(tokens) or tokens[idx + 1][0] != "bracket":
                raise ScriptParseError('형식: texts ["문자열1" "문자열2" ...]', node.line_no)
            texts = [t[1] for t in _tokenize(tokens[idx + 1][1]) if t[0] == "str"]
            return texts, tokens[:idx] + tokens[idx + 2:]
    return None, tokens


def _parse_match_mode(kv, node):
    match_mode = kv.get("match_mode", "any")
    if match_mode not in ("any", "all"):
        raise ScriptParseError(f'match_mode은 any 또는 all이어야 합니다: {match_mode}', node.line_no)
    return match_mode


def _parse_kv_words(word_tokens):
    """['duration=0.7s', 'ctrl', 'sync="https://x"'] -> ({'duration': '0.7s', 'sync': 'https://x'},
    ['ctrl']) - splits `key=value` tokens from bare flag-style tokens. A value quoted with "..."
    has its quotes stripped and its escapes undone: the tokenizer hands `key="a b"` over as one raw
    word with the quote characters still literally attached (_TOKEN_RE 4번 갈래) - this is the one
    place that unwraps them."""
    kv = _OptionDict()
    flags = _FlagList()
    for tok in word_tokens:
        if "=" in tok:
            k, v = tok.split("=", 1)
            if len(v) >= 2 and v[0] == '"' and v[-1] == '"':
                v = _unquote(v[1:-1])
            dict.__setitem__(kv, k, v)
        else:
            list.append(flags, tok)
    _register_options(kv, flags)
    return kv, flags


_V2_TIME_RE = re.compile(r"^([+-]?(?:\d+(?:\.\d*)?|\.\d+))(ms|m|h)$")
_V2_TIME_MULT = {"ms": 0.001, "m": 60.0, "h": 3600.0}


def _parse_seconds(raw, line_no, field_name="시간"):
    raw = raw.strip()
    if _doc_version() >= 2 and not (raw.endswith("s") and not raw.endswith("ms")):
        # v2는 단위를 적힌 대로 받는다(2.5ms, 2m, 1h). v1은 아래 옛 규칙 그대로.
        m = _V2_TIME_RE.match(raw)
        if m:
            return float(m.group(1)) * _V2_TIME_MULT[m.group(2)]
        raise ScriptParseError(
            f'{field_name} 값은 "1.5s"처럼 s로 끝나야 합니다(v2에서는 ms·m·h도 됩니다): {raw}', line_no)
    if not raw.endswith("s"):
        raise ScriptParseError(f'{field_name} 값은 "1.5s"처럼 s로 끝나야 합니다: {raw}', line_no)
    try:
        return float(raw[:-1])
    except ValueError:
        raise ScriptParseError(f"{field_name} 값이 숫자가 아닙니다: {raw}", line_no)


_V2_UNIT_WORDS = {"ms": "ms", "s": "s", "m": "m", "h": "h"}


def _parse_time(raw, line_no, field_name="시간"):
    """(값, 단위). v1은 늘 초로 바꿔 (초, "s")를 돌려준다(지금까지와 같다). v2는 **적힌 단위를 그대로**
    돌려준다 - `wait 500ms`는 (500, "ms"), `repeat duration 5m`은 (5, "m"). 실행 시간은 같고(엔진이
    단위를 곱한다), 앱 화면에도 사용자가 고른 단위가 그대로 보인다(예전에는 5분이 300초로 바뀌었다)."""
    raw = raw.strip()
    if _doc_version() >= 2:
        m = _V2_TIME_RE.match(raw) or re.match(r"^([+-]?(?:\d+(?:\.\d*)?|\.\d+))(s)$", raw)
        if m:
            return float(m.group(1)), _V2_UNIT_WORDS[m.group(2)]
    return _parse_seconds(raw, line_no, field_name), "s"


def _seconds_value(value, unit="s"):
    """Return an engine value in seconds without losing non-second UI units on export."""
    try:
        return float(value) * unit_to_seconds_multiplier(unit or "s")
    except (TypeError, ValueError):
        return 0.0


def _format_seconds(value, unit="s"):
    return f"{_seconds_value(value, unit):g}s"


def _encode_json_b64(value):
    return base64.b64encode(
        json.dumps(value, ensure_ascii=False, separators=(",", ":"), default=str).encode("utf-8")
    ).decode("ascii")


# 오류 문장에 내부 이름(step preserve 등) 대신 사용자가 아는 말을 쓴다.
_PAYLOAD_LABELS = {
    "state": ("state 줄", "data="),
    "step preserve": ("사이클 안 액션 줄", "preserve="),
    "action preserve": ("액션 선언", "preserve="),
    "cycle preserve": ("사이클 머리줄", "preserve="),
    "trigger preserve": ("사이클 안 when", "preserve="),
    "run cycle preserve": ("run cycle", "preserve="),
    "sequence trigger preserve": ("실행 순서의 when/watch", "preserve="),
    "condition preserve": ("조건", "preserve="),
    # 아래 둘은 보존 데이터가 아니라 **내용 그 자체**라 지울 수 없다.
    "raw_action": ("raw_action", "data="),
    "tasks": ("sequence 지시의 작업 목록", "tasks="),
}
_PAYLOAD_REQUIRED = {"raw_action", "tasks"}


def _decode_json_b64(raw, line_no, label):
    """보존 데이터(Base64로 감싼 JSON)를 푼다. 실패하면 **무엇이 깨졌고 어떻게 되살리는지**
    말한다 - 예전에는 "Unterminated string starting at: line 1 column 203" 같은 파이썬 원문이
    나가서, 사람도 AI도 어느 부분을 고쳐야 하는지 알 수 없었다."""
    where, token = _PAYLOAD_LABELS.get(label, (label, "preserve="))
    try:
        decoded = base64.b64decode(raw, validate=True)
    except (binascii.Error, ValueError):
        reason = "Base64 글자 수나 끝의 '='가 맞지 않습니다(중간이 잘렸거나 텍스트가 빠진 것 같습니다)"
    else:
        try:
            text = decoded.decode("utf-8")
        except UnicodeDecodeError:
            reason = "풀어 보니 텍스트 인코딩이 깨져 있습니다(텍스트가 변경됐거나 다른 줄과 섞인 것 같습니다)"
        else:
            try:
                return json.loads(text)
            except json.JSONDecodeError as e:
                reason = f"압축을 푼 내용이 완전하지 않습니다({e.pos}번째 텍스트 부근)"
    if label in _PAYLOAD_REQUIRED:
        raise ScriptParseError(
            f"{where}의 {token}… 값이 손상되어 읽을 수 없습니다 — {reason}. 이 값은 내용 그 자체라 "
            f"삭제할 수 없습니다. 앱에서 다시 내보낸 원문으로 변경하세요.", line_no)
    raise ScriptParseError(
        f"{where}의 숨은 보존 데이터({token}…)가 손상되어 읽을 수 없습니다 — {reason}. "
        f"앱에서 다시 내보낸 원문으로 변경하거나, 이 줄 끝의 {token}… 부분만 삭제하면 보이는 값으로 "
        f"읽습니다(해당 줄의 숨은 설정은 기본값이 됩니다).", line_no)


# 보존 데이터가 **다른 종류의 줄에서 복사돼 온 것**인지 판단하는 표. 같은 종류끼리 바뀐 것은
# 내용만으로는 알 수 없지만(형식을 바꾸지 않는 한 검사합계를 넣을 수 없다), 종류가 다르면
# 그 자리에 있을 수 없는 칸이 들어 있다. 그대로 합치면 엉뚱한 설정이 조용히 섞인다.
_PRESERVE_KIND_RULES = {
    # label: (허용되는 "type" 값 또는 None=type 칸이 없어야 함, 있으면 안 되는 칸들)
    # 액션 스텝은 type 칸이 없거나 "action"이다(옛 저장·간단 모드가 붙인다). trigger/variable_edit면 다른 줄의 것.
    "step preserve": ({"action"}, {"cond_index", "condition_index", "cycle_index", "var_edit_name"}),
    "trigger preserve": ({"trigger"}, {"action_id", "cycle_index", "condition_index"}),
    "run cycle preserve": ({"cycle"}, {"action_id", "cond_index", "condition_index", "coords"}),
    "sequence trigger preserve": ({"trigger"}, {"cycle_index", "cond_index", "coords"}),
    "cycle preserve": (None, {"action_id", "cond_index", "condition_index", "cycle_index", "coords"}),
    "action preserve": ("any", {"action_id", "cond_index", "condition_index", "cycle_index"}),
    "condition preserve": ("any", {"action_id", "cycle_index", "condition_index", "cond_index", "coords"}),
}


def _check_preserve_kind(value, line_no, label):
    rule = _PRESERVE_KIND_RULES.get(label)
    if rule is None:
        return
    allowed_types, forbidden = rule
    where, _token = _PAYLOAD_LABELS.get(label, (label, "preserve="))
    payload_type = value.get("type")
    bad = sorted(k for k in forbidden if k in value)
    if allowed_types is None and payload_type is not None:
        bad.append(f'type="{payload_type}"')
    elif isinstance(allowed_types, set) and payload_type is not None and payload_type not in allowed_types:
        bad.append(f'type="{payload_type}"')
    if bad:
        raise ScriptParseError(
            f"{where}에 붙은 preserve=… 가 다른 종류의 줄에서 온 것 같습니다(이 위치에 올 수 없는 칸: "
            f"{', '.join(bad)}). 복사·붙여넣기로 다른 줄의 끝부분이 섞였는지 확인하세요 — "
            f"preserve=… 부분만 삭제하면 보이는 값으로 읽습니다.", line_no)


_PRESERVE_RE = re.compile(r"(?:^|\s)preserve=([A-Za-z0-9+/=]+)(:?)\s*$")


def _extract_preserve(text, line_no, label):
    """Remove an optional generated preservation payload from the end of a statement."""
    match = _PRESERVE_RE.search(text)
    if not match:
        return text, None
    value = _decode_json_b64(match.group(1), line_no, label)
    if not isinstance(value, dict):
        where, token = _PAYLOAD_LABELS.get(label, (label, "preserve="))
        raise ScriptParseError(
            f"{where}의 {token}… 내용이 올바른 형식이 아닙니다(객체가 아님). "
            f"{token}… 부분만 삭제하면 보이는 값으로 읽습니다.", line_no)
    _check_preserve_kind(value, line_no, label)
    return (text[:match.start()].rstrip() + match.group(2)), value


# ====================================================
# Engine-state scratch model used while parsing (mirrors save_to_file's dict shape)
# ====================================================

class _BuildState:
    def __init__(self):
        self.schema_version = 0
        self.actions = {}
        self.action_order = []
        self.cycles = []
        self.conditions = []
        self.global_monitors = []
        # Empty prevents load_from_file from mistaking a new script for the legacy "cycle 1"
        # format and silently synthesizing a sequence that the text did not contain.
        self.global_cycle_order = ""
        self.global_cycles = []
        self.global_sequence = []
        self.global_loop_mode = "infinite"
        self.global_loop_count = 1
        self.global_loop_duration = 60.0
        self.global_loop_duration_unit = "s"
        self.variables = {}
        self.variable_initial = {}
        self.per_pc_variables = []          # 📍 PC마다 다른 값(4차 점검 D6) - 있을 때만 상태에 싣는다
        # 매크로 실행 입력 선언(4.0b). 있을 때만 상태에 싣는다 - 없는 매크로의 모양·지문은 그대로다.
        self.inputs = []
        self._input_lines = {}
        self.current_cycle_idx = 0
        self.hide_overlay = False
        self.use_antiban = True
        # 🖐 사람이 마우스를 잡으면 정지. 형제 설정 둘은 처음부터 스크립트에 있었는데
        # 이것만 빠져 있었다 - 나중에 추가되면서 이 파일을 같이 안 고친 것이다.
        self.stop_on_user_input = False
        self.takeover_pause = False
        self.yield_to_others = False
        # ▶ 시작할 때 실행 설정을 묻지 않음. 스크립트 모드를 다녀와도 안 지워져야 한다.
        self.skip_run_options_prompt = False
        # 실행 중 동작의 '이 매크로만' 칸과 글을 만들 때의 값(state data에 실려 온 것). 글에서 값을 고친 칸은 이 매크로만이 된다.
        self._run_hint = None
        self._run_settings = set()   # v2 `settings` 줄에 적힌 칸 = 이 매크로만(적지 않은 칸은 기본값을 따른다)
        self._cycle_name_to_index = {}
        self._condition_name_to_index = {}
        self._action_counter = 0
        # O(1) name -> id lookup for ensure_action/find_action_by_name. Without this, a script
        # with N distinctly-named actions parsed in O(N^2) (a full linear scan per action line) -
        # 5000 actions took ~2.5s, 10000 took ~10s (measured, confirming the quadratic growth).
        # Safe to keep as a plain dict here since _BuildState is single-use for one parse_script
        # call - there's no persistent-cache invalidation concern like there would be on the
        # long-lived engine.
        self._action_name_to_id = {}
        # 이 문서 안에서 액션 이름이 처음/마지막으로 적힌 줄과 그때 보인 값(재정의 경고용).
        # 부분 수정이 얹는 기존 매크로의 액션은 여기 없다 - 그것을 바꾸는 것이 부분 수정의 목적이다.
        self._defined_here = {}
        # find_click 액션의 `images [...]`를 읽으려면 파일 폴더가 필요한데, 액션 파서는
        # (조건 파서와 달리) node 하나만 받는다. 파서마다 인자를 늘리는 대신 여기 얹어둔다.
        self.assets_dir = None
        # 해석 경고(위 "해석 경고" 참고). 같은 말이 여러 번 쌓이지 않게 순서를 지키며 모은다.
        self.warnings = []
        # 이 문서의 형식 번호(`version 2`면 2)와, 지금 읽는 사이클의 step_wait(v2).
        self.version = 1
        self._step_wait_default = None

    def warn(self, line_no, message):
        text = f"{line_no}행: {message}" if line_no else message
        if text not in self.warnings:
            self.warnings.append(text)

    def _new_action_id(self):
        """아직 아무도 안 쓰는 액션 번호. **이미 쓰는 번호는 건너뛴다.**

        부분 수정(patch_script)은 기존 매크로를 그대로 얹고 시작하는데(_seed_build_from_state)
        번호는 1번부터 다시 셌다. 그래서 액션을 **하나 더하기만 해도 기존 액션이 덮어써졌고**,
        그것을 가리키던 사이클 스텝은 갑자기 엉뚱한 일을 했다 - 부분 수정이 "무엇도 지우지
        않는다"고 약속한 바로 그 일이다(실측: `action key "새키" key=esc` 한 줄로 첫 액션이
        사라졌다). preserve=로 되살아난 번호와 부딪히는 길도 여기서 같이 막힌다.
        """
        while True:
            self._action_counter += 1
            aid = f"script_action_{self._action_counter}"
            if aid not in self.actions:
                return aid

    def ensure_action(self, name, spec, line_no=None, visible=None):
        """Upserts a pooled action by name (script mode's stand-in for blocks.js's blockActionMap -
        text has no block-id, so the human/agent-given name is the identity).

        `visible`은 이 줄에 **눈에 보이게 적힌** 값(보존 데이터를 합치기 전)이다. 주어지면
        (1) 같은 문서의 앞줄이 같은 이름을 다르게 적었는지 확인해 알리고 - 예전에는 마지막 줄이
        말없이 이겨서, 맨 위 `action` 선언만 고치면 그 수정이 조용히 무시됐다 -
        (2) background/relative 표시나 retry 줄이 **빠졌으면 그 설정을 끈다.** 보이는 값이
        정본이다(SCRIPT_FORMAT.md: "이 두 표시를 빠뜨리면 뜻이 조용히 바뀝니다"). 예전에는
        보존 데이터가 지운 표시를 되살려, 표시를 지워도 창 기준 좌표가 그대로 남았다."""
        if visible is not None:
            self._note_definition(name, visible, line_no)
        aid = self._action_name_to_id.get(name)
        if aid is not None:
            current = self.actions[aid].get("name")
            self.actions[aid].update(spec)
            self.actions[aid]["id"] = aid
            # 글의 " (2)"는 구분용이었다 - 원래 이름을 지킨다(이름이 겹친 액션)
            self.actions[aid]["name"] = current if _is_alias_of(name, current) else name
        else:
            preferred_id = spec.get("id")
            aid = preferred_id if preferred_id and preferred_id not in self.actions else self._new_action_id()
            act = dict(spec)
            act["id"] = aid
            original = spec.get("name")
            act["name"] = original if _is_alias_of(name, original) else name
            # 좌표를 안 쓰는 문법(key 등)으로 **새로** 만들어진 액션에만 기본값을 채운다.
            # 이미 있는 액션을 갱신할 때는 위쪽 update 경로를 타므로 기존 좌표가 유지된다.
            act.setdefault("coords", [[0, 0]])
            self.actions[aid] = act
            self.action_order.append(aid)
            self._action_name_to_id[name] = aid
        if visible is not None:
            self._apply_visible_switches(aid, visible, line_no)
        return aid

    def _note_definition(self, name, visible, line_no):
        sig = {k: json.dumps(v, sort_keys=True, ensure_ascii=False, default=str)
               for k, v in visible.items()}
        prev = self._defined_here.get(name)
        if prev is not None:
            prev_line, prev_sig = prev
            differ = sorted(k for k in sig.keys() & prev_sig.keys() if sig[k] != prev_sig[k])
            if differ:
                what = ", ".join(dict.fromkeys(_ACTION_FIELD_WORDS.get(k, k) for k in differ))
                self.warn(line_no, (
                    f'액션 "{name}"이(가) {prev_line}행과 다르게 적혀 있습니다({what}). 이름이 같으면 '
                    f'같은 액션이라 마지막 줄({line_no}행)의 값이 모든 위치에 적용됩니다 — '
                    f'서로 다른 액션으로 사용하려면 이름을 다르게 지으세요.'))
            merged = dict(prev_sig)
            merged.update(sig)
            sig = merged
        self._defined_here[name] = (line_no, sig)

    def _apply_visible_switches(self, aid, visible, line_no):
        act = self.actions[aid]
        name = act.get("name", "")
        for word, (field, value) in _ACTION_FLAG_FIELDS.items():
            if visible.get(field) != value and act.get(field) == value:
                act.pop(field, None)
                self.warn(line_no, (
                    f'액션 "{name}"에 {word} 표시가 없어 그 설정을 껐습니다'
                    f'({_FLAG_OFF_MEANING[word]}). 원래대로 두려면 줄 끝에 {word}를 입력하세요.'))
        if visible.get("retry_enabled") is False and act.get("retry_enabled"):
            act["retry_enabled"] = False
            self.warn(line_no, (
                f'액션 "{name}" 다음 줄에 retry가 없어 "실패하면 다시 시도"를 껐습니다. '
                f'원래대로 두려면 액션 바로 다음 줄에 retry ...를 입력하세요.'))

    def find_action_by_name(self, name):
        """Looks up an already-pooled action by name for sequence trigger targets.

        Full exports declare the complete action pool up front, including unused recorded actions;
        hand-written files may also establish an action by using it in an earlier cycle body.
        """
        return self._action_name_to_id.get(name)

    def to_dict(self):
        out = self._to_dict_base()
        if self.inputs:
            out["inputs"] = copy.deepcopy(self.inputs)
        if self.per_pc_variables:
            out["per_pc_variables"] = sorted(dict.fromkeys(self.per_pc_variables))
        return out

    def _to_dict_base(self):
        return {
            "schema_version": self.schema_version,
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
            "variables": self.variables,
            "variable_initial": self.variable_initial,
            "current_cycle_idx": self.current_cycle_idx,
            "hide_overlay": self.hide_overlay,
            "use_antiban": self.use_antiban,
            "stop_on_user_input": self.stop_on_user_input,
            "takeover_pause": self.takeover_pause,
            "yield_to_others": self.yield_to_others,
            "skip_run_options_prompt": self.skip_run_options_prompt,
            **({"run_overrides": self._run_overrides_out()} if (self._run_hint or self.version >= 2) else {}),
        }

    def _run_overrides_out(self):
        """글에 실려 온 이 매크로만 칸 + 글에서 값을 바꾼 칸. 바꾸지 않은 '따름' 칸은 계속 모든 매크로 기본값을 따른다."""
        hint_overrides, hint_values = self._run_hint or ({}, {})
        overrides = {}
        for key in RUN_BEHAVIOR_KEYS:
            value = bool(getattr(self, key))
            if key in self._run_settings or isinstance(hint_overrides.get(key), bool) or (
                    isinstance(hint_values.get(key), bool) and value != hint_values[key]):
                overrides[key] = value
        return overrides


def _run_hint_from(source):
    """매크로 데이터에서 (이 매크로만, 그때 값). run_overrides가 없는 옛 데이터면 None."""
    if not isinstance(source, dict) or not isinstance(source.get("run_overrides"), dict):
        return None
    values = source.get("run_values")
    if not isinstance(values, dict):
        values = {key: bool(source.get(key, RUN_BEHAVIOR_FACTORY[key])) for key in RUN_BEHAVIOR_KEYS}
    return dict(source["run_overrides"]), dict(values)


_DEFAULT_STEP_TIMING = {
    "interval_unit": "s",
    "interval_mode": "fixed",
    "interval_min": 0.5,
    "interval_max": 2.0,
    "interval_min_unit": "s",
    "interval_max_unit": "s",
    "loop_mode": "once",
    "loop_count": 1,
    "loop_duration": 60.0,
    "loop_duration_unit": "s",
}

_STEP_WAIT_FIELDS = {
    "interval", "interval_unit", "interval_mode", "interval_min", "interval_max",
    "interval_min_unit", "interval_max_unit", "sequence_type", "seq_start", "seq_step",
    "seq_custom", "interval_expression", "interval_expr_unit",
}
_STEP_LOOP_FIELDS = {"loop_mode", "loop_count", "loop_duration", "loop_duration_unit"}


def _wait_signature(step):
    mode = step.get("interval_mode", "fixed")
    if mode == "random":
        return (mode,
                _seconds_value(step.get("interval_min", 0), step.get("interval_min_unit", "s")),
                _seconds_value(step.get("interval_max", 0), step.get("interval_max_unit", "s")))
    if mode == "expr":
        # 물러날 고정 대기까지 서명에 넣는다 - 그 값이 다르면 실패했을 때의 동작이 다르다.
        return (mode, str(step.get("interval_expression", "")),
                step.get("interval_expr_unit") or step.get("interval_unit", "s"),
                _seconds_value(step.get("interval", 0), step.get("interval_unit", "s")))
    if mode == "sequence":
        mult = unit_to_seconds_multiplier(step.get("interval_unit", "s"))
        custom = []
        for raw in str(step.get("seq_custom", "")).split(","):
            if raw.strip():
                try:
                    custom.append(float(raw.strip()) * mult)
                except ValueError:
                    custom.append(raw.strip())
        seq_type = step.get("sequence_type", "arithmetic")
        # 등비의 공비는 배율이라 단위를 곱하지 않는다(macro_core._calculate_action_wait_time).
        step_mult = 1.0 if seq_type == "geometric" else mult
        return (mode, seq_type,
                float(step.get("seq_start", 0)) * mult,
                float(step.get("seq_step", 0)) * step_mult, tuple(custom))
    return ("fixed", _seconds_value(step.get("interval", 1.0), step.get("interval_unit", "s")))


def _loop_signature(step):
    mode = step.get("loop_mode", "once")
    if mode == "count":
        return mode, int(step.get("loop_count", 1))
    if mode == "duration":
        return mode, _seconds_value(
            step.get("loop_duration", 60.0), step.get("loop_duration_unit", "s"))
    return ("once",)


# ====================================================
# Statement parsers (Script-A scope: click/right_click/middle_click, drag, scroll, key, multi,
# wait <fixed>s, cycle header, sequence header, run cycle)
# ====================================================

_CLICK_VERBS = {"click": "single", "right_click": "right", "middle_click": "middle"}


def _parse_click_like(node, atype):
    toks = _tokenize(node.text)
    # toks[0] is the verb itself (a "word" token); real args start at toks[1].
    rest = toks[1:]
    if len(rest) < 2 or rest[0][0] != "str" or rest[1] != ("word", "at") or len(rest) < 3 or rest[2][0] != "paren":
        raise ScriptParseError(f'형식: {list(_CLICK_VERBS.keys())[list(_CLICK_VERBS.values()).index(atype)]} "이름" at (x, y)', node.line_no)
    name = rest[0][1]
    coords = [_parse_point(rest[2][1], node.line_no)]
    tail = rest[3:]
    double = atype == "single" and ("word", "double") in tail
    _note_unread_tokens([t for t in tail if t != ("word", "double")] if double else tail)
    _expect_no_body(node)
    spec = {"type": atype, "coords": coords}
    if double:
        spec["double"] = True
    return name, spec


def _parse_drag(node):
    toks = _tokenize(node.text)[1:]
    if len(toks) < 3 or toks[0][0] != "str" or toks[1][0] != "paren":
        raise ScriptParseError('형식: drag "이름" (sx, sy) -> (ex, ey) [duration=0.5s]', node.line_no)
    name = toks[0][1]
    start = _parse_point(toks[1][1], node.line_no)
    # Expect a literal "->" word token then a paren token.
    arrow_idx = 2
    if toks[arrow_idx] != ("word", "->"):
        raise ScriptParseError('drag는 "(sx, sy) -> (ex, ey)" 형식이어야 합니다.', node.line_no)
    if len(toks) <= arrow_idx + 1 or toks[arrow_idx + 1][0] != "paren":
        raise ScriptParseError('drag의 도착 좌표가 없습니다: -> (ex, ey)', node.line_no)
    end = _parse_point(toks[arrow_idx + 1][1], node.line_no)
    kv, _flags = _parse_kv_words([t[1] for t in toks[arrow_idx + 2:] if t[0] == "word"])
    duration = 0.5
    if "duration" in kv:
        duration = _parse_seconds(kv["duration"], node.line_no, "duration")
    _expect_no_body(node)
    return name, {"type": "drag", "coords": [start, end], "drag_duration": duration}


def _parse_scroll(node):
    toks = _tokenize(node.text)[1:]
    if len(toks) < 4 or toks[0] not in (("word", "up"), ("word", "down")) or toks[1][0] != "str" or toks[2] != ("word", "at") or toks[3][0] != "paren":
        raise ScriptParseError('형식: scroll up|down "이름" at (x, y) [amount=3] [free]', node.line_no)
    direction = "scroll_up" if toks[0][1] == "up" else "scroll_down"
    name = toks[1][1]
    coords = [_parse_point(toks[3][1], node.line_no)]
    kv, flags = _parse_kv_words([t[1] for t in toks[4:] if t[0] == "word"])
    # int()를 맨몸으로 부르면 amount=3.5 하나에 ValueError가 그대로 튀어나와, 몇 행이
    # 잘못됐는지도 못 알려주고 스크립트 전체가 열리지 않았다(다른 숫자 항목들은 이미
    # 친절한 오류를 낸다 - threshold, max, repeat 등).
    raw_amount = str(kv.get("amount", 3)).strip()
    try:
        amount = int(raw_amount)
    except ValueError:
        raise ScriptParseError(
            f'스크롤 amount는 정수여야 합니다(소수점 없이): {raw_amount}', node.line_no)
    if amount < 1:
        # 방향은 up/down 토큰이 정하고 엔진은 아래로 스크롤할 때 부호를 뒤집는다
        # (clicks = amount if scroll_up else -amount, macro_core.py). 여기에 음수가 들어오면
        # "위로"라고 적어 놓고 실제로는 아래로 굴러간다 - 화면 표시와 동작이 어긋난다.
        raise ScriptParseError(
            f'스크롤 amount는 1 이상이어야 합니다(방향은 up/down으로 정합니다): {amount}',
            node.line_no)
    use_fixed = "free" not in flags
    _expect_no_body(node)
    return name, {
        "type": direction, "coords": coords,
        "scroll_amount": amount, "use_fixed_position": use_fixed,
    }


def _parse_key(node):
    toks = _tokenize(node.text)[1:]
    if len(toks) < 2 or toks[0][0] != "str":
        raise ScriptParseError('형식: key "이름" <키> [ctrl] [shift] [alt]', node.line_no)
    name = toks[0][1]
    if _doc_version() >= 2 and len(toks) >= 2 and toks[1][0] == "str":
        # v2: 녹화한 키 이름에는 띄어쓰기·기호가 들 수 있다("page up", "#") - 그때는 따옴표로 적는다.
        toks = [toks[0], ("word", toks[1][1])] + toks[2:]
    words = [t[1] for t in toks[1:] if t[0] == "word"]
    if not words:
        raise ScriptParseError("눌릴 키가 지정되지 않았습니다.", node.line_no)
    key_val = words[0]
    modifiers = [w for w in words[1:] if w in ("ctrl", "shift", "alt")]
    # `key "저장" "ctrl+s"`처럼 조합을 한 글자열로 적어도 화면이 쓰는 모양(키 s + ctrl)으로 읽는다 - 예전엔 'ctrl+s'라는
    # 키 이름 하나가 돼 화면 목록·블록·다시 쓰기에서 모양이 달랐다(2026-11-09 처음 쓰는 사람 시험 r3b#20). '+' 키 자체는 그대로.
    if "+" in key_val and len(key_val) > 1:
        parts = key_val.split("+")
        if parts[-1] and len(parts) > 1 and all(p.strip().lower() in ("ctrl", "shift", "alt") for p in parts[:-1]):
            modifiers = list(dict.fromkeys([p.strip().lower() for p in parts[:-1]] + modifiers))
            key_val = parts[-1].strip()
    _note_unread_tokens([("word", w) for w in words[1:] if w not in ("ctrl", "shift", "alt")]
                        + [t for t in toks[1:] if t[0] != "word"])
    _expect_no_body(node)
    # coords는 **일부러 넣지 않는다.** key 문법에는 좌표가 없어서 이 파서는 좌표를 모르는데,
    # 예전에는 [[0, 0]]을 박아 돌려줬다. 병합에서 눈에 보이는 토큰이 preserve=보다 우선하므로
    # (_patch_action의 preserved.update(spec)), 원래 액션이 갖고 있던 좌표가 매번 0,0으로
    # 지워졌다. 새로 만들어지는 액션의 기본값은 _BuildState.ensure_action이 채운다.
    return name, {"type": "key_down", "key": key_val, "modifiers": modifiers}


def _parse_paste(node):
    """`paste "이름" text|file "내용 또는 경로" [encoding=utf-8-sig]`."""
    toks = _tokenize(node.text)[1:]
    if (len(toks) < 3 or toks[0][0] != "str" or toks[1][0] != "word"
            or toks[1][1] not in ("text", "file") or toks[2][0] != "str"):
        raise ScriptParseError(
            '형식: paste "이름" text "붙일 내용" 또는 paste "이름" file "파일 경로"',
            node.line_no,
        )
    name, source, value = toks[0][1], toks[1][1], toks[2][1]
    kv, _flags = _parse_kv_words([t[1] for t in toks[3:] if t[0] == "word"])
    _expect_no_body(node)
    if source == "file":
        return name, {
            "type": "paste", "source": "file", "path": value,
            "encoding": kv.get("encoding", "utf-8-sig"),
        }
    return name, {"type": "paste", "source": "text", "text": value}


_MULTI_BUTTONS = {"left", "right", "scroll_up", "scroll_down"}


def _parse_multi(node):
    """`multi "이름" [(x1,y1) (x2,y2) ...] [button=left|right|scroll_up|scroll_down]
    [intervals="a,b,c"]`. `button=` applies the same button to every point (defaults to
    "left" - and is always applied explicitly, even when defaulted, so re-importing a plain
    `multi` line always resets buttons to a uniform value rather than leaving a stale
    non-uniform array from a previous definition untouched). `intervals=` sets each point's
    own post-point wait (the field _execute_single_action's multi branch actually reads -
    the step-level `wait Ns` fold-in is inert for multi/record actions); omitting it leaves
    the field unset, falling back to the engine's own uniform default at execution time."""
    toks = _tokenize(node.text)[1:]
    if len(toks) < 2 or toks[0][0] != "str" or toks[1][0] != "bracket":
        raise ScriptParseError('형식: multi "이름" [(x1,y1) (x2,y2) ...] [button=...] [intervals="..."]', node.line_no)
    name = toks[0][1]
    point_toks = _tokenize(toks[1][1])
    coords = [_parse_point(t[1], node.line_no) for t in point_toks if t[0] == "paren"]
    if not coords:
        raise ScriptParseError("multi에는 좌표가 최소 1개 필요합니다.", node.line_no)

    kv, _flags = _parse_kv_words([t[1] for t in toks[2:] if t[0] == "word"])
    button = kv.get("button", "left")
    if button not in _MULTI_BUTTONS:
        raise ScriptParseError(f'button은 {sorted(_MULTI_BUTTONS)} 중 하나여야 합니다: {button}', node.line_no)
    spec = {"type": "multi", "coords": coords, "buttons": [button] * len(coords)}

    if "intervals" in kv:
        raw_values = [v.strip() for v in kv["intervals"].split(",") if v.strip()]
        if len(raw_values) != len(coords):
            raise ScriptParseError(f"intervals 값 개수({len(raw_values)})가 좌표 개수({len(coords)})와 일치해야 합니다.", node.line_no)
        try:
            spec["intervals"] = [float(v) for v in raw_values]
        except ValueError:
            raise ScriptParseError(f"intervals 값이 숫자가 아닙니다: {kv['intervals']}", node.line_no)
        spec["interval_units"] = ["s"] * len(coords)

    _expect_no_body(node)
    return name, spec


def _parse_raw_action(node):
    """`raw_action "이름" type=<종류> data=<base64 json>` - escape hatch for actions the dedicated
    verbs can't express cleanly in text: a complex multi-click (per-point button/key/drag/duration
    overrides) or a screen-recorded ("record") action. See _format_raw_action_line for the
    generator side and why this uses base64-JSON rather than bespoke per-point syntax."""
    if _doc_version() >= 2:
        # v2: `raw_action "이름" type=record {JSON}` - 내용은 사람이 읽을 수 있는 JSON 그대로다.
        m = re.match(r'^raw_action\s+"((?:[^"\\]|\\.)*)"\s+type=(\S+)\s+(\{.*\})\s*$', node.text, re.S)
        if m:
            try:
                spec, end = json.JSONDecoder().raw_decode(m.group(3))
            except json.JSONDecodeError as e:
                raise ScriptParseError(f"raw_action 줄 끝의 JSON을 읽을 수 없습니다({e.msg}).", node.line_no)
            if m.group(3)[end:].strip() or not isinstance(spec, dict):
                raise ScriptParseError("raw_action 줄 끝에는 JSON 객체({...}) 하나만 와야 합니다.", node.line_no)
            spec["type"] = m.group(2)
            _expect_no_body(node)
            return _unquote(m.group(1)), spec
    toks = _tokenize(node.text)[1:]  # after "raw_action"
    if not toks or toks[0][0] != "str":
        raise ScriptParseError('형식: raw_action "이름" type=<종류> data=<base64>', node.line_no)
    name = toks[0][1]
    kv, _flags = _parse_kv_words([t[1] for t in toks[1:] if t[0] == "word"])
    if "type" not in kv or "data" not in kv:
        raise ScriptParseError('형식: raw_action "이름" type=<종류> data=<base64>', node.line_no)
    spec = _decode_json_b64(kv["data"], node.line_no, "raw_action")
    if not isinstance(spec, dict):
        raise ScriptParseError("raw_action data는 JSON 객체여야 합니다.", node.line_no)
    spec["type"] = kv["type"]
    _expect_no_body(node)
    return name, spec


def _parse_launch(node):
    """`launch "이름" "C:\경로\프로그램.exe" [args="인자"]`

    프로그램/문서/폴더를 연다. **끝날 때까지 기다리지 않는다** - 기다리는 것은 신호 조건의
    몫이다(화면 인식 클릭이 대기를 트리거에 맡긴 것과 같은 분리).
    """
    toks = _tokenize(node.text)[1:]  # after "launch"
    if len(toks) < 2 or toks[0][0] != "str" or toks[1][0] != "str":
        raise ScriptParseError(
            '형식: launch "이름" "실행할 경로" [args="인자"] [wait_window=10s] [wait_title="창 제목"] [on_error=stop]',
            node.line_no)
    name, path = toks[0][1], toks[1][1]
    kv, _flags = _parse_kv_words([t[1] for t in toks[2:] if t[0] == "word"])
    spec = {"type": "launch", "path": path}
    if kv.get("args"):
        spec["args"] = kv["args"]
    if kv.get("wait_window"):
        # 창 표시 대기(2026-11-14). 없으면 옛 실행처럼 켜기만 한다.
        seconds = _parse_seconds(kv["wait_window"], node.line_no, "wait_window")
        if not (0 < seconds <= 600):
            raise ScriptParseError(f'wait_window는 0보다 크고 600s 이하여야 합니다: {kv["wait_window"]}', node.line_no)
        spec["wait_window"] = seconds
        if kv.get("wait_title"):
            spec["wait_title"] = kv["wait_title"]
    elif kv.get("wait_title"):
        raise ScriptParseError('wait_title은 wait_window=10s와 함께 사용합니다.', node.line_no)
    if kv.get("on_error"):
        if kv["on_error"] not in _COMMAND_ON_ERROR:
            raise ScriptParseError(
                f'on_error는 {", ".join(_COMMAND_ON_ERROR)} 중 하나여야 합니다: {kv["on_error"]}', node.line_no)
        spec["on_error"] = kv["on_error"]
    _expect_no_body(node)
    return name, spec


_CAPTURE_SOURCES = ("clipboard", "screen_text", "timestamp", "literal", "qr", "barcode")


def _parse_capture(node):
    """`capture "이름" into="변수" from=clipboard|screen_text|timestamp|literal
        [value="글자"] [format="%Y-%m-%d"] [regions=[[x1,y1,x2,y2]]]`

    화면 글자·클립보드·현재 시각을 변수에 담는다. 출처를 액션 종류로 쪼개지 않고 from=으로
    고르는 이유는 하는 일이 "가져와서 변수에 넣는다"로 모두 같기 때문이다.
    """
    toks = _tokenize(node.text)[1:]  # after "capture"
    if not toks or toks[0][0] != "str":
        raise ScriptParseError(
            '형식: capture "이름" into="변수" from=clipboard', node.line_no)
    name = toks[0][1]
    kv, _flags = _parse_kv_words([t[1] for t in toks[1:] if t[0] == "word"])
    var_name = (kv.get("into") or "").strip()
    if not var_name:
        raise ScriptParseError('capture에는 into="변수이름"이 필요합니다.', node.line_no)
    source = (kv.get("from") or "clipboard").strip()
    if source not in _CAPTURE_SOURCES:
        raise ScriptParseError(
            f'capture의 from은 {", ".join(_CAPTURE_SOURCES)} 중 하나여야 합니다: {source}',
            node.line_no)
    spec = {"type": "capture_value", "var_name": var_name, "source": source}
    if kv.get("on_error"):
        # 못 읽으면 어떻게 할지(4차 점검 A5). 없으면 옛 변수에 값 저장처럼 계속 간다.
        if kv["on_error"] not in _COMMAND_ON_ERROR:
            raise ScriptParseError(
                f'on_error는 {", ".join(_COMMAND_ON_ERROR)} 중 하나여야 합니다: {kv["on_error"]}', node.line_no)
        spec["on_error"] = kv["on_error"]
    if source == "literal":
        spec["value"] = kv.get("value", "")
    if source == "timestamp" and kv.get("format"):
        spec["format"] = kv["format"]
    if source in ("screen_text", "qr", "barcode"):
        regions, _rest = _extract_regions_clause(list(toks[1:]), node)
        if regions:
            spec["search_regions"] = regions
    if source == "screen_text" and kv.get("layout"):
        # 화면 글자의 줄(4차 점검 D2). 없으면 옛 변수에 값 저장처럼 한 줄로.
        if kv["layout"] not in ("joined", "lines", "table"):
            raise ScriptParseError(
                f'layout은 joined, lines, table 중 하나여야 합니다: {kv["layout"]}', node.line_no)
        spec["ocr_layout"] = kv["layout"]
    if source in ("qr", "barcode") and kv.get("on_multiple"):
        if kv["on_multiple"] not in ("first", "all"):
            raise ScriptParseError(
                f'on_multiple은 first 또는 all이어야 합니다: {kv["on_multiple"]}', node.line_no)
        spec["on_multiple"] = kv["on_multiple"]
    _expect_no_body(node)
    return name, spec


_BROWSER_OPS = ("goto", "click", "fill", "read", "wait_for", "exists", "eval", "wait_download")
_BROWSER_NEED_SELECTOR = ("click", "fill", "read", "wait_for", "exists")
_BROWSER_RETURN_VALUE = ("read", "exists", "eval", "wait_download")
_MANAGED_BROWSER_OPS = ("goto", "click", "fill", "read", "wait_for", "exists", "wait_download")
_MANAGED_TARGET_KINDS = ("role", "text", "label", "placeholder", "test_id", "css")
# 이름 없이 '그 종류의 첫 번째 것'을 찾아도 되는 동작 - backend/managed_browser.NAMELESS_OPS와 같아야 한다
# (tests/test_web_nameless_target.py가 맞대어 본다). 누르기·넣기는 이름이 꼭 필요하다.
_NAMELESS_BROWSER_OPS = ("read", "exists", "wait_for")
# 트리거의 '작업 목록 실행' 다음에 할 일. break_cycle은 사이클 안 트리거에서만 뜻이 있다(엔진이 밖에서는 건너뛴다).
_AFTER_SEQ_CHOICES = ("resume", "stop", "restart", "break_cycle")


def _browser_name_optional(op, kind):
    return kind == "role" and op in _NAMELESS_BROWSER_OPS
_BROWSER_BACKENDS = ("cdp", "managed", "app")
_SEMANTIC_BROWSER_BACKENDS = ("managed", "app")
# 동작마다 뜻이 있는 칸만 오간다(파일 작업·텍스트 가공과 같은 규칙).
_BROWSER_OP_FIELDS = {
    "goto": ("url",),
    "click": ("selector",),
    "fill": ("selector", "value"),
    "read": ("selector", "var_name"),
    "exists": ("selector", "var_name"),
    "wait_for": ("selector", "timeout"),
    "eval": ("script", "var_name"),
    "wait_download": ("timeout", "var_name"),      # 📥 받은 파일 경로 → ${받은 파일}과 into 변수(4차 점검 A9)
}
_BROWSER_KV_ALIASES = {"selector": "selector", "url": "url", "value": "value",
                       "script": "script", "into": "var_name"}


def _parse_browser(node):
    """`browser "이름" op=click selector="#확인" [url=] [value=] [script=] [into="변수"]
        [port=9222] [tab="주소일부"] [timeout=10s] [on_error=continue|stop|ask]`

    **이미 열려 있는 디버깅 브라우저에 붙기만 한다** - 사용자의 평소 브라우저를 디버깅
    모드로 여는 경로는 두지 않는다(macro_core의 🌐 주석 참고)."""
    toks = _tokenize(node.text)[1:]  # after "browser"
    if not toks or toks[0][0] != "str":
        raise ScriptParseError(
            '형식: browser "이름" op=click selector="#확인"', node.line_no)
    name = toks[0][1]
    kv, _flags = _parse_kv_words([t[1] for t in toks[1:] if t[0] == "word"])

    op = (kv.get("op") or "").strip()
    if op not in _BROWSER_OPS:
        raise ScriptParseError(
            f'browser의 op는 {", ".join(_BROWSER_OPS)} 중 하나여야 합니다: {op or "(없음)"}',
            node.line_no)

    backend = (kv.get("backend") or "cdp").strip()
    if backend not in _BROWSER_BACKENDS:
        raise ScriptParseError(f"알 수 없는 browser backend입니다: {backend}", node.line_no)
    # managed(따로 뜨는 Edge 창)와 app(Ornel 창 안의 브라우저)은 창 위치만 다르고 칸·규칙이 같다.
    semantic = backend in _SEMANTIC_BROWSER_BACKENDS
    if semantic and op not in _MANAGED_BROWSER_OPS:
        raise ScriptParseError(f"{backend} browser는 op={op}를 지원하지 않습니다.", node.line_no)

    spec = {"type": "browser", "op": op}
    if semantic:
        spec["backend"] = backend
    allowed = _BROWSER_OP_FIELDS.get(op, ())
    for short, field in _BROWSER_KV_ALIASES.items():
        if short in kv and field in allowed and (backend == "cdp" or short != "selector"):
            spec[field] = kv[short]
    if semantic and op in _BROWSER_NEED_SELECTOR:
        kind = (kv.get("by") or "").strip()
        if kind not in _MANAGED_TARGET_KINDS:
            raise ScriptParseError(
                f'managed browser의 by는 {", ".join(_MANAGED_TARGET_KINDS)} 중 하나여야 합니다.',
                node.line_no)
        if not (kv.get("target") or "").strip() and not _browser_name_optional(op, kind):
            raise ScriptParseError('managed browser에는 target="대상 이름"이 필요합니다.', node.line_no)
        spec["target_kind"] = kind
        spec["target_value"] = kv.get("target") or ""
        if kind == "role":
            if not (kv.get("role") or "").strip():
                raise ScriptParseError('by=role에는 role=button 같은 역할이 필요합니다.', node.line_no)
            spec["target_role"] = kv["role"]
        elif kv.get("role"):
            raise ScriptParseError('role은 by=role에서만 사용할 수 있습니다.', node.line_no)
    if semantic and (kv.get("port") or kv.get("tab") or kv.get("selector")):
        raise ScriptParseError(
            f"{backend} browser는 port, tab, selector 대신 by와 target을 사용합니다.", node.line_no)
    if kv.get("port"):
        try:
            port = int(kv["port"])
        except ValueError:
            raise ScriptParseError(f"port는 정수여야 합니다: {kv['port']}", node.line_no) from None
        if not (1 <= port <= 65535):
            raise ScriptParseError(f"port 범위가 올바르지 않습니다: {port}", node.line_no)
        spec["port"] = port
    if kv.get("tab"):
        spec["url_filter"] = kv["tab"]
    if kv.get("timeout") and ("timeout" in allowed or semantic):
        value, unit = _parse_time(kv["timeout"], node.line_no, "timeout")
        if value <= 0:
            raise ScriptParseError("timeout은 0보다 커야 합니다.", node.line_no)
        spec["timeout"] = value
        spec["timeout_unit"] = unit
    if kv.get("on_error"):
        if kv["on_error"] not in _COMMAND_ON_ERROR:
            raise ScriptParseError(
                f'on_error는 {", ".join(_COMMAND_ON_ERROR)} 중 하나여야 합니다:'
                f' {kv["on_error"]}', node.line_no)
        spec["on_error"] = kv["on_error"]

    if backend == "cdp" and op in _BROWSER_NEED_SELECTOR and not spec.get("selector"):
        raise ScriptParseError(f'op={op}에는 selector="CSS선택자"가 필요합니다.', node.line_no)
    if op == "goto" and not spec.get("url"):
        raise ScriptParseError('op=goto에는 url="주소"가 필요합니다.', node.line_no)
    if op == "eval" and not spec.get("script"):
        raise ScriptParseError('op=eval에는 script="자바스크립트"가 필요합니다.', node.line_no)
    if op in _BROWSER_RETURN_VALUE and op != "wait_download" and not spec.get("var_name"):   # 받은 경로는 ${받은 파일}에도 있다
        raise ScriptParseError(
            f'op={op}에는 결과를 저장할 into="변수"가 필요합니다.', node.line_no)
    _expect_no_body(node)
    return name, spec


_WINDOW_OPS = MacroEngine.WINDOW_OPS     # 엔진의 목록 하나를 쓴다(서버도 같다)
_PROCESS_OPS = ("running", "wait_exit", "kill")


def _parse_window_ctl(node):
    """`window "이름" op=minimize|maximize|restore|focus|move|wait
        target=foreground|bound|match [title="제목"] [process="x.exe"] [at=x,y,w,h]
        [timeout=10s] [on_error=continue|stop|ask]`

    close_window와 나란한 짝이다 - 그쪽은 없애고 이쪽은 치우고 부르고 놓는다.
    op=wait(⏳ 창 표시 대기)는 창을 건드리지 않고 title=/process=에 맞는 창이 뜨기를 기다린다."""
    toks = _tokenize(node.text)[1:]  # after "window"
    if not toks or toks[0][0] != "str":
        raise ScriptParseError(
            '형식: window "이름" op=focus target=match title="제목"', node.line_no)
    name = toks[0][1]
    kv, _flags = _parse_kv_words([t[1] for t in toks[1:] if t[0] == "word"])

    op = (kv.get("op") or "").strip()
    if op not in _WINDOW_OPS:
        raise ScriptParseError(
            f'window의 op는 {", ".join(_WINDOW_OPS)} 중 하나여야 합니다: {op or "(없음)"}',
            node.line_no)
    target = (kv.get("target") or "match").strip()
    if target not in _CLOSE_TARGETS:
        raise ScriptParseError(
            f'window의 target은 {", ".join(_CLOSE_TARGETS)} 중 하나여야 합니다: {target}',
            node.line_no)

    spec = {"type": "window_ctl", "op": op, "target": target}
    if target == "match":
        title, process = kv.get("title", ""), kv.get("process", "")
        if not title and not process:
            raise ScriptParseError(
                'target=match에는 title= 또는 process=가 필요합니다.', node.line_no)
        if title:
            spec["title_pattern"] = title
        if process:
            spec["process_name"] = process
    if op == "move":
        raw = (kv.get("at") or "").strip()
        parts = [p.strip() for p in raw.split(",")] if raw else []
        if len(parts) != 4:
            raise ScriptParseError(
                'op=move에는 at=x,y,너비,높이가 필요합니다.', node.line_no)
        try:
            spec["x"], spec["y"], spec["width"], spec["height"] = (int(p) for p in parts)
        except ValueError:
            raise ScriptParseError(f"at= 값은 정수 넷이어야 합니다: {raw}", node.line_no) from None
    if op == "wait":
        if target != "match":
            raise ScriptParseError(
                'op=wait는 title= 또는 process=로 창을 찾습니다(target=foreground·bound는 사용할 수 없습니다).', node.line_no)
        seconds = 10.0
        if kv.get("timeout"):
            seconds = _parse_seconds(kv["timeout"], node.line_no, "timeout")
            if not (0 < seconds <= 600):
                raise ScriptParseError(f'op=wait의 timeout은 0보다 크고 600s 이하여야 합니다: {kv["timeout"]}', node.line_no)
        spec["timeout"] = seconds
        if kv.get("on_error"):
            if kv["on_error"] not in _COMMAND_ON_ERROR:
                raise ScriptParseError(
                    f'on_error는 {", ".join(_COMMAND_ON_ERROR)} 중 하나여야 합니다: {kv["on_error"]}', node.line_no)
            spec["on_error"] = kv["on_error"]
    elif kv.get("timeout") or kv.get("on_error"):
        raise ScriptParseError('window의 timeout=·on_error=는 op=wait에서만 사용합니다.', node.line_no)
    _expect_no_body(node)
    return name, spec


def _parse_process_ctl(node):
    """`process "이름" op=running|wait_exit|kill name="x.exe" [into="변수"]
        [timeout=60s] [on_error=continue|stop|ask]`

    **창이 없는 프로그램까지 본다** - 백그라운드 도구나 창을 아직 안 띄운 시작 직후는
    창 목록으로 안 잡힌다."""
    toks = _tokenize(node.text)[1:]  # after "process"
    if not toks or toks[0][0] != "str":
        raise ScriptParseError(
            '형식: process "이름" op=running name="notepad.exe" into="변수"', node.line_no)
    name = toks[0][1]
    kv, _flags = _parse_kv_words([t[1] for t in toks[1:] if t[0] == "word"])

    op = (kv.get("op") or "").strip()
    if op not in _PROCESS_OPS:
        raise ScriptParseError(
            f'process의 op는 {", ".join(_PROCESS_OPS)} 중 하나여야 합니다: {op or "(없음)"}',
            node.line_no)
    process_name = kv.get("name", "")
    if not process_name:
        raise ScriptParseError(
            'process에는 name="notepad.exe"가 필요합니다.', node.line_no)

    spec = {"type": "process_ctl", "op": op, "process_name": process_name}
    if kv.get("into"):
        spec["var_name"] = kv["into"]
    elif op == "running":
        raise ScriptParseError(
            'op=running에는 결과를 저장할 into="변수"가 필요합니다.', node.line_no)
    if op == "wait_exit":
        if kv.get("timeout"):
            value, unit = _parse_time(kv["timeout"], node.line_no, "timeout")
            if value <= 0:
                raise ScriptParseError("timeout은 0보다 커야 합니다.", node.line_no)
            spec["timeout"] = value
            spec["timeout_unit"] = unit
        if kv.get("on_error"):
            if kv["on_error"] not in _COMMAND_ON_ERROR:
                raise ScriptParseError(
                    f'on_error는 {", ".join(_COMMAND_ON_ERROR)} 중 하나여야 합니다:'
                    f' {kv["on_error"]}', node.line_no)
            spec["on_error"] = kv["on_error"]
    _expect_no_body(node)
    return name, spec


_SCREENSHOT_AREAS = ("screen", "region", "window")


def _parse_screenshot(node):
    """`screenshot "이름" "저장경로" [area=screen|region|window] [into="변수"]
        [regions [(x1,y1,x2,y2)]]`

    경로에 `%Y-%m-%d_%H%M%S` 같은 시각 형식을 그대로 쓸 수 있다 - 증거로 남기는 그림은
    매번 이름이 달라야 하는데, 그러려고 시각 담기 액션을 따로 두면 두 개짜리 일이 된다."""
    toks = _tokenize(node.text)[1:]  # after "screenshot"
    if len(toks) < 2 or toks[0][0] != "str" or toks[1][0] != "str":
        raise ScriptParseError('형식: screenshot "이름" "저장할 경로"', node.line_no)
    name = toks[0][1]
    spec = {"type": "screenshot", "path": toks[1][1]}

    kv, _flags = _parse_kv_words([t[1] for t in toks[2:] if t[0] == "word"])
    area = (kv.get("area") or "screen").strip()
    if area not in _SCREENSHOT_AREAS:
        raise ScriptParseError(
            f'area는 {", ".join(_SCREENSHOT_AREAS)} 중 하나여야 합니다: {area}', node.line_no)
    spec["area"] = area
    if kv.get("into"):
        spec["var_name"] = kv["into"]
    if area == "region":
        regions, _rest = _extract_regions_clause(list(toks[2:]), node)
        if not regions:
            raise ScriptParseError(
                'area=region에는 regions [(x1,y1,x2,y2)]가 필요합니다.', node.line_no)
        spec["search_regions"] = regions
    _expect_no_body(node)
    return name, spec


def _parse_notify(node):
    """`notify "이름" "보낼 문구" [remote=false] [screenshot] [sound] [desktop]`

    알림 자체는 처음부터 있었지만 보내는 시점을 시스템이 정했다(트리거 발동·변수 정체·
    실패 요약). 이 문장은 "내가 원하는 지점에서 내가 쓴 문구로"를 맡는다."""
    toks = _tokenize(node.text)[1:]  # after "notify"
    if len(toks) < 2 or toks[0][0] != "str" or toks[1][0] != "str":
        raise ScriptParseError('형식: notify "이름" "전송할 문구"', node.line_no)
    name = toks[0][1]
    kv, flags = _parse_kv_words([t[1] for t in toks[2:] if t[0] == "word"])
    spec = {
        "type": "notify",
        "message": toks[1][1],
        # 기본은 보내기다. 안 보내려면 remote=false를 분명히 적어야 한다.
        "remote": _bool_option(kv, "remote", node, True),
        "screenshot": "screenshot" in flags,
        "sound": "sound" in flags,
        # 💻 PC 화면 알림 - 예전 파일에는 없으니 기본은 안 띄움.
        "desktop": "desktop" in flags,
    }
    _expect_no_body(node)
    return name, spec


_FILE_OPS = ("exists", "copy", "move", "delete", "mkdir", "read", "write",
             "append", "append_row", "replace", "list", "size")
_FILE_LIST_KINDS = ("files", "folders", "both", "newest")
_FILE_NEED_DEST = ("copy", "move")
_FILE_RETURN_VALUE = ("exists", "read", "list", "size")
# 작업마다 뜻이 있는 칸만 오간다. 전부 받아주면 `op=delete`인데 `content=`가 붙은 줄이
# 만들어지고, 읽는 사람도 AI도 그게 동작하는 줄 안다(텍스트 가공과 같은 규칙).
_FILE_OP_FIELDS = {
    "copy": ("dest", "overwrite"),
    "move": ("dest", "overwrite"),
    "delete": ("permanent",),
    "read": ("var_name", "encoding"),
    "write": ("content", "encoding", "overwrite"),
    "append": ("content", "encoding"),
    "append_row": ("content", "csv_header"),
    "replace": ("find", "content", "replace_all"),
    "list": ("var_name", "name_pattern", "list_kind", "recursive", "full_path"),
    "exists": ("var_name", "must_exist"),
    "size": ("var_name",),
    "mkdir": (),
}
_FILE_KV_ALIASES = {"dest": "dest", "into": "var_name", "content": "content",
                    "encoding": "encoding", "match": "name_pattern",
                    "kind": "list_kind", "header": "csv_header", "find": "find"}
_FILE_FLAG_ALIASES = {"overwrite": "overwrite", "permanent": "permanent",
                      "recursive": "recursive", "full": "full_path", "must_exist": "must_exist", "all": "replace_all"}


def _parse_file_op(node):
    """`file "이름" op=copy path="원본" [dest="목적지"] [into="변수"] [옵션/표시...]`

    삭제 기본값이 휴지통인 이유는 macro_core._file_operation 주석에 적어 두었다."""
    toks = _tokenize(node.text)[1:]  # after "file"
    if not toks or toks[0][0] != "str":
        raise ScriptParseError('형식: file "이름" op=exists path="경로"', node.line_no)
    name = toks[0][1]
    kv, flags = _parse_kv_words([t[1] for t in toks[1:] if t[0] == "word"])

    op = (kv.get("op") or "").strip()
    if op not in _FILE_OPS:
        raise ScriptParseError(
            f'file의 op는 {", ".join(_FILE_OPS)} 중 하나여야 합니다: {op or "(없음)"}',
            node.line_no)
    path = kv.get("path", "")
    if not path:
        raise ScriptParseError('file에는 path="경로"가 필요합니다.', node.line_no)

    spec = {"type": "file_op", "op": op, "path": path}
    allowed = _FILE_OP_FIELDS.get(op, ())
    for short, field in _FILE_KV_ALIASES.items():
        if short in kv and field in allowed:
            spec[field] = kv[short]
    for flag, field in _FILE_FLAG_ALIASES.items():
        if flag in flags and field in allowed:
            spec[field] = True
    if kv.get("on_error"):
        if kv["on_error"] not in _COMMAND_ON_ERROR:
            raise ScriptParseError(
                f'on_error는 {", ".join(_COMMAND_ON_ERROR)} 중 하나여야 합니다:'
                f' {kv["on_error"]}', node.line_no)
        spec["on_error"] = kv["on_error"]

    if op == "replace" and not spec.get("find"):
        raise ScriptParseError('op=replace에는 find="찾을 텍스트"가 필요합니다.', node.line_no)
    if op in _FILE_NEED_DEST and not spec.get("dest"):
        raise ScriptParseError(f'op={op}에는 dest="목적지"가 필요합니다.', node.line_no)
    if op in _FILE_RETURN_VALUE and not spec.get("var_name") and not spec.get("must_exist"):
        raise ScriptParseError(
            f'op={op}에는 결과를 저장할 into="변수"가 필요합니다.', node.line_no)
    if spec.get("list_kind") and spec["list_kind"] not in _FILE_LIST_KINDS:
        raise ScriptParseError(
            f'kind는 {", ".join(_FILE_LIST_KINDS)} 중 하나여야 합니다: {spec["list_kind"]}',
            node.line_no)
    _expect_no_body(node)
    return name, spec


_COMMAND_SHELLS = command_shells.NAMES
_COMMAND_ON_ERROR = ("continue", "stop", "ask")


def _parse_run_command(node):
    """`command "이름" "명령" [shell=powershell|cmd|bash|pwsh] [into="변수"] [code="변수"]
        [dir="폴더"] [timeout=30s] [nowait] [on_error=continue|stop|ask]`

    ▶️ launch와 **일부러 다른 문장이다.** launch는 켜고 잊지만 command는 기다렸다가
    결과를 받는다(macro_core._run_command 주석 참고).

    문장 이름이 `run`이 아닌 이유: 시퀀스의 `run cycle "이름"`과 글자가 겹쳐서, 읽는
    사람도 AI도 둘을 헷갈린다."""
    toks = _tokenize(node.text)[1:]  # after "command"
    if len(toks) < 2 or toks[0][0] != "str" or toks[1][0] != "str":
        raise ScriptParseError('형식: command "이름" "실행할 명령"', node.line_no)
    name = toks[0][1]
    spec = {"type": "run_command", "command": toks[1][1]}

    kv, flags = _parse_kv_words([t[1] for t in toks[2:] if t[0] == "word"])
    shell = (kv.get("shell") or "powershell").strip()
    if shell not in _COMMAND_SHELLS:
        raise ScriptParseError(
            f'shell은 {", ".join(_COMMAND_SHELLS)} 중 하나여야 합니다: {shell}', node.line_no)
    spec["shell"] = shell
    # `nowait`가 붙으면 켜고 잊는다. 기본은 기다리기다 - 결과를 받는 것이 이 문장의
    # 존재 이유라서, 안 기다리는 쪽이 기본이면 launch와 구별되지 않는다.
    spec["wait"] = "nowait" not in flags
    if kv.get("into"):
        spec["output_var"] = kv["into"]
    if kv.get("code"):
        spec["exit_code_var"] = kv["code"]
    if kv.get("dir"):
        spec["working_dir"] = kv["dir"]
    if kv.get("timeout"):
        value, unit = _parse_time(kv["timeout"], node.line_no, "timeout")
        if value <= 0:
            raise ScriptParseError("timeout은 0보다 커야 합니다.", node.line_no)
        spec["timeout"] = value
        spec["timeout_unit"] = unit
    if kv.get("on_error"):
        if kv["on_error"] not in _COMMAND_ON_ERROR:
            raise ScriptParseError(
                f'on_error는 {", ".join(_COMMAND_ON_ERROR)} 중 하나여야 합니다:'
                f' {kv["on_error"]}', node.line_no)
        spec["on_error"] = kv["on_error"]
    if not spec["wait"] and (spec.get("output_var") or spec.get("exit_code_var")):
        # 안 기다리면 담을 결과가 없다. 조용히 무시하면 사용자는 변수가 왜 안 채워지는지
        # 알 수 없다.
        raise ScriptParseError(
            "nowait와 into=/code=는 함께 사용할 수 없습니다 — 대기하지 않으면 받을 결과가 없습니다.",
            node.line_no)
    _expect_no_body(node)
    return name, spec


_AI_TASK_PROVIDERS = {"claude": "claude_cli", "codex": "codex_cli"}
_AI_TASK_NAMES = {v: k for k, v in _AI_TASK_PROVIDERS.items()}


def _parse_ai_task(node):
    """`ai_task "이름" "시킬 글" ai=claude|codex dir="폴더" [edits] [into="변수"] [timeout=30m]`

    🤖 적힌 글을 창 없는 Claude Code·Codex에게 새 대화로 보내고 끝날 때까지 기다린다(macro_core._run_ai_task).
    실행할 때마다 사람이 보낼 글을 확인한다. `edits`가 없으면 AI는 읽기만 한다."""
    toks = _tokenize(node.text)[1:]
    if len(toks) < 2 or toks[0][0] != "str" or toks[1][0] != "str":
        raise ScriptParseError('형식: ai_task "이름" "요청 내용" ai=claude|codex dir="폴더"', node.line_no)
    name = toks[0][1]
    spec = {"type": "ai_task", "prompt": toks[1][1]}
    kv, flags = _parse_kv_words([t[1] for t in toks[2:] if t[0] == "word"])
    ai = (kv.get("ai") or "").strip()
    if ai not in _AI_TASK_PROVIDERS:
        raise ScriptParseError(f'ai는 claude 또는 codex여야 합니다: {ai or "없음"}', node.line_no)
    spec["provider"] = _AI_TASK_PROVIDERS[ai]
    if not kv.get("dir"):
        raise ScriptParseError('AI가 일할 폴더 dir="폴더"가 필요합니다.', node.line_no)
    spec["working_dir"] = kv["dir"]
    spec["allow_edits"] = "edits" in flags
    if kv.get("into"):
        spec["output_var"] = kv["into"]
    if kv.get("timeout"):
        value, unit = _parse_time(kv["timeout"], node.line_no, "timeout")
        if value <= 0:
            raise ScriptParseError("timeout은 0보다 커야 합니다.", node.line_no)
        spec["timeout"] = value
        spec["timeout_unit"] = unit
    _expect_no_body(node)
    return name, spec


_TEXT_OPS = ("trim", "upper", "lower", "replace", "extract", "number",
             "substring", "split", "length", "count")
_TEXT_NO_MATCH = ("keep", "empty", "stop")
# 연산마다 뜻이 있는 칸만 내보내고 받는다. 전부 받아주면 `op=trim`인데 `pattern=`이 붙은
# 줄이 만들어지고, 읽는 사람도 AI도 그게 동작하는 줄 안다.
_TEXT_OP_FIELDS = {
    "replace": ("find", "replace_with", "use_regex", "case_sensitive"),
    "extract": ("pattern", "group", "extract_all", "case_sensitive"),
    "substring": ("start", "length"),
    "split": ("separator", "index"),
    "count": ("find",),
}
# .ams에서 쓰는 짧은 이름 -> 저장 필드. `with`와 `by`는 파이썬 예약어·짧은 말이라
# 저장 필드 이름을 그대로 쓰기 어렵거나 줄이 길어지는 것들이다.
_TEXT_KV_ALIASES = {"find": "find", "with": "replace_with", "pattern": "pattern",
                    "group": "group", "start": "start", "length": "length",
                    "by": "separator", "index": "index"}


def _parse_text_edit(node):
    """`text_edit "이름" into="변수" op=trim from="${재료}" [연산별 옵션...]`

    OCR·클립보드로 가져온 값은 거의 언제나 그대로는 못 쓴다("합계 12,340원"에서 필요한
    것은 12340이다). 연산을 액션 종류로 쪼개지 않고 op=로 고르는 이유는 capture와 같다 -
    하는 일이 "가진 글자를 손봐 변수에 넣는다"로 모두 같다."""
    toks = _tokenize(node.text)[1:]  # after "text_edit"
    if not toks or toks[0][0] != "str":
        raise ScriptParseError(
            '형식: text_edit "이름" into="변수" op=trim from="${재료}"', node.line_no)
    name = toks[0][1]
    kv, flags = _parse_kv_words([t[1] for t in toks[1:] if t[0] == "word"])

    var_name = (kv.get("into") or "").strip()
    if not var_name:
        raise ScriptParseError('text_edit에는 into="변수이름"이 필요합니다.', node.line_no)
    op = (kv.get("op") or "trim").strip()
    if op not in _TEXT_OPS:
        raise ScriptParseError(
            f'text_edit의 op는 {", ".join(_TEXT_OPS)} 중 하나여야 합니다: {op}', node.line_no)

    spec = {"type": "text_edit", "var_name": var_name, "op": op,
            "source_text": kv.get("from", "")}

    no_match = (kv.get("on_no_match") or "").strip()
    if no_match:
        if no_match not in _TEXT_NO_MATCH:
            raise ScriptParseError(
                f'on_no_match는 {", ".join(_TEXT_NO_MATCH)} 중 하나여야 합니다: {no_match}',
                node.line_no)
        spec["on_no_match"] = no_match

    allowed = _TEXT_OP_FIELDS.get(op, ())
    for short, field in _TEXT_KV_ALIASES.items():
        if short not in kv or field not in allowed:
            continue
        value = kv[short]
        if field in ("group", "start", "length"):
            try:
                spec[field] = int(value)
            except ValueError:
                raise ScriptParseError(
                    f'{short}= 값은 정수여야 합니다: {value}', node.line_no) from None
        else:
            spec[field] = value
    if "regex" in flags and "use_regex" in allowed:
        spec["use_regex"] = True
    if "case" in flags and "case_sensitive" in allowed:
        spec["case_sensitive"] = True
    if "all" in flags and "extract_all" in allowed:
        spec["extract_all"] = True

    if op in ("replace", "count") and not spec.get("find"):
        raise ScriptParseError(f'op={op}에는 find="찾을글자"가 필요합니다.', node.line_no)
    if op == "extract" and not spec.get("pattern"):
        raise ScriptParseError('op=extract에는 pattern="정규식"이 필요합니다.', node.line_no)
    if op == "split" and str(spec.get("index", "")).lower() not in ("", "all"):
        try:
            spec["index"] = int(spec["index"])
        except ValueError:
            raise ScriptParseError(
                f'index=는 정수이거나 all이어야 합니다: {spec["index"]}', node.line_no) from None
    _expect_no_body(node)
    return name, spec


_CLOSE_TARGETS = ("foreground", "bound", "match")


def _parse_close_window(node):
    """`close_window "이름" target=foreground|bound|match [title="제목"] [process="x.exe"]`

    창에 닫아 달라고 부탁한다(WM_CLOSE). 프로세스를 죽이지 않는 이유는
    window_utils.close_window에 적어 두었다."""
    toks = _tokenize(node.text)[1:]  # after "close_window"
    if not toks or toks[0][0] != "str":
        raise ScriptParseError(
            '형식: close_window "이름" target=foreground|bound|match', node.line_no)
    name = toks[0][1]
    kv, _flags = _parse_kv_words([t[1] for t in toks[1:] if t[0] == "word"])
    target = (kv.get("target") or "match").strip()
    if target not in _CLOSE_TARGETS:
        raise ScriptParseError(
            f'close_window의 target은 {", ".join(_CLOSE_TARGETS)} 중 하나여야 합니다: {target}',
            node.line_no)
    spec = {"type": "close_window", "target": target}
    if target == "match":
        title = kv.get("title", "")
        process = kv.get("process", "")
        if not title and not process:
            raise ScriptParseError(
                'target=match에는 title= 또는 process=가 필요합니다.', node.line_no)
        if title:
            spec["title_pattern"] = title
        if process:
            spec["process_name"] = process
    _expect_no_body(node)
    return name, spec


_ELEMENT_OPS = {"click": "click", "set": "set_value"}
_ELEMENT_NOT_FOUND = ("stop", "skip")


def _parse_ui_element(node):
    """`element "이름" click|set role="종류" name="이름" [id="ID"] [value="값"] [timeout=10s] [not_found=stop|skip]`

    🧩 창에 연결된 사이클 안에서 앱 화면 요소를 종류·이름으로 찾아 누르거나(click) 값을 넣는다(set).
    찾는 규칙은 ui_elements에 적어 두었다."""
    toks = _tokenize(node.text)[1:]  # after "element"
    form = '형식: element "이름" click|set role="종류" name="이름"'
    if not toks or toks[0][0] != "str":
        raise ScriptParseError(form, node.line_no)
    name = toks[0][1]
    kv, flags = _parse_kv_words([t[1] for t in toks[1:] if t[0] == "word"])
    ops = [f for f in flags if f in _ELEMENT_OPS]
    if len(ops) != 1:
        raise ScriptParseError(form + " - click 또는 set 중 하나를 입력하세요.", node.line_no)
    role = (kv.get("role") or "").strip()
    el_name = kv.get("name") or ""          # 따옴표 안은 적힌 그대로 - 떼면 저장한 것과 달라져 저장이 거절됐다
    el_id = kv.get("id") or ""
    if not role:
        raise ScriptParseError("element에는 요소 종류 role=\"…\"이 필요합니다.", node.line_no)
    if not el_name.strip() and not el_id.strip():
        raise ScriptParseError("element에는 name=\"…\"이 필요합니다(이름이 없는 요소만 id=\"…\"로).", node.line_no)
    spec = {"type": "ui_element", "op": _ELEMENT_OPS[ops[0]], "element_role": role, "element_name": el_name}
    if el_id:
        spec["element_id"] = el_id
    if spec["op"] == "set_value":
        if "value" not in kv:
            raise ScriptParseError('element … set에는 입력할 값 value="…"이 필요합니다.', node.line_no)
        spec["value"] = kv["value"]
    if kv.get("timeout"):
        value, unit = _parse_time(kv["timeout"], node.line_no, "timeout")
        if value <= 0:
            raise ScriptParseError("timeout은 0보다 커야 합니다.", node.line_no)
        spec["timeout"] = value
        spec["timeout_unit"] = unit
    not_found = (kv.get("not_found") or "stop").strip()
    if not_found not in _ELEMENT_NOT_FOUND:
        raise ScriptParseError(f"element의 not_found는 stop 또는 skip이어야 합니다: {not_found}", node.line_no)
    spec["not_found_action"] = not_found
    _expect_no_body(node)
    return name, spec


_ACTION_STATEMENT_PARSERS = {
    "capture": _parse_capture,
    "element": _parse_ui_element,
    "text_edit": _parse_text_edit,
    "command": _parse_run_command,
    "ai_task": _parse_ai_task,
    "file": _parse_file_op,
    "screenshot": _parse_screenshot,
    "notify": _parse_notify,
    "window": _parse_window_ctl,
    "process": _parse_process_ctl,
    "browser": _parse_browser,
    "close_window": _parse_close_window,
    "click": lambda n: _parse_click_like(n, "single"),
    "right_click": lambda n: _parse_click_like(n, "right"),
    "middle_click": lambda n: _parse_click_like(n, "middle"),
    "drag": _parse_drag,
    "scroll": _parse_scroll,
    "key": _parse_key,
    "paste": _parse_paste,
    "multi": _parse_multi,
    "raw_action": _parse_raw_action,
    "launch": _parse_launch,
    "find_click": None,   # 아래 _parse_find_click로 채운다(build가 필요해 감싸서 등록)
}

# 🔍 화면 인식 클릭에서 고를 수 있는 값들. 엔진/화면과 같은 목록이어야 한다.
_FC_CLICK_MODES = {"best", "all"}          # 가장 잘 맞는 하나만 / 찾은 것 전부
_FC_BUTTONS = {"left", "right", "middle"}
_FC_NOT_FOUND = {"skip", "stop"}


def _parse_find_click(node, build):
    """`find_click "이름" image|text <대상> [옵션...]`

    화면에서 이미지나 글자를 찾아 그 자리를 클릭하는 액션. 예전에는 이 액션이 문법 없이
    `raw_action`(base64 덩어리)으로만 나갔다 - 데이터는 보존됐지만 **사람도 AI도 읽거나
    고칠 수 없었다.** 스크립트 모드의 목적이 "텍스트만으로 매크로를 만들고 고치는 것"인데
    간판 기능 하나가 통째로 불투명하면 그 목적이 반쪽이 된다.

        find_click "확인" text ["확인" "예"] regions [(0,0,800,600)] mode=all not_found=stop
        find_click "아이콘" image images ["icon.png"] threshold=0.9 button=right
                   repeat=duration duration=10s scan=0.5s
    """
    toks = _tokenize(node.text)[1:]  # after "find_click"
    if not toks or toks[0][0] != "str":
        raise ScriptParseError(
            '형식: find_click "이름" image|text <대상> [옵션...]', node.line_no)
    name = toks[0][1]
    rest = toks[1:]
    if not rest or rest[0][0] != "word" or rest[0][1] not in ("image", "text"):
        raise ScriptParseError(
            f'"{name}": 대상 종류가 image 또는 text여야 합니다.', node.line_no)
    target_type = rest[0][1]
    rest = rest[1:]

    # 종류 바로 뒤에 찾을 대상 목록이 온다: image ["a.png"] / text ["확인" "예"]
    # 종류 이름과 목록을 붙여두면 "무엇을 어디서 찾는가"가 한눈에 읽힌다.
    if not rest or rest[0][0] != "bracket":
        raise ScriptParseError(
            f'"{name}": {target_type} 뒤에 찾을 대상 목록이 필요합니다. '
            f'예: {target_type} ["{"icon.png" if target_type == "image" else "확인"}"]',
            node.line_no)
    items = [t[1] for t in _tokenize(rest[0][1]) if t[0] == "str"]
    rest = rest[1:]

    spec = {"type": "find_click", "target_type": target_type}
    if target_type == "image":
        if not items:
            raise ScriptParseError(f'"{name}": 찾을 이미지 파일 이름이 필요합니다.', node.line_no)
        if not build.assets_dir:
            raise ScriptParseError('이미지 파일을 읽으려면 assets_dir가 필요합니다.', node.line_no)
        images = []
        for fn in items:
            path = _asset_image_path(build.assets_dir, fn, node.line_no)
            if not os.path.exists(path):
                raise ScriptParseError(f'이미지 파일을 찾을 수 없습니다: {fn}', node.line_no)
            with open(path, "rb") as f:
                images.append(base64.b64encode(f.read()).decode("ascii"))
        spec["images"] = images
    else:
        if not items:
            raise ScriptParseError(f'"{name}": 찾을 텍스트가 필요합니다. 예: text ["확인"]', node.line_no)
        spec["texts"] = items

    # 검색 범위는 조건 문법과 똑같은 절을 그대로 쓴다 - 두 곳 문법이 갈리면 익힐 게 늘어난다.
    regions, rest = _extract_regions_clause(rest, node)
    if regions is not None:
        spec["search_regions"] = regions

    kv, _flags = _parse_kv_words([t[1] for t in rest if t[0] == "word"])

    def _pick(key, allowed, default, label):
        v = kv.get(key, default)
        if v not in allowed:
            raise ScriptParseError(
                f'"{name}": {key}=는 {", ".join(sorted(allowed))} 중 하나여야 합니다({label}).',
                node.line_no)
        return v

    spec["click_mode"] = _pick("mode", _FC_CLICK_MODES, "best", "찾은 대상 중 클릭할 대상")
    spec["click_button"] = _pick("button", _FC_BUTTONS, "left", "어느 버튼으로 클릭할지")
    spec["not_found_action"] = _pick("not_found", _FC_NOT_FOUND, "skip", "찾지 못했을 때")

    if "threshold" in kv:
        try:
            spec["threshold"] = float(kv["threshold"])
        except ValueError:
            raise ScriptParseError(f'"{name}": threshold=는 숫자여야 합니다.', node.line_no)
    if "scale" in kv:
        spec["capture_scale"] = _capture_scale_value(kv["scale"], name, node)
    if "look" in kv:
        spec["capture_look"] = _capture_look_value(kv["look"], name, node)

    # 지정 시간 동안 계속 찾기.
    #
    # 이 옵션을 `repeat=`로 만들려다 그만뒀다. `repeat=N`은 이 형식의 **모든** 액션에서
    # "이 액션을 N번 반복"이라는 뜻으로 이미 쓰이고 있어서(_extract_repeat_clause), 같은
    # 글자에 다른 뜻을 얹으면 읽는 사람이 매번 어느 쪽인지 따져야 한다. `during=`은 뜻이
    # 하나뿐이고, **있으면 시간 모드**라 별도의 모드 표시도 필요 없다.
    if "during" in kv:
        spec["repeat_mode"] = "duration"
        spec["repeat_duration"], spec["repeat_duration_unit"] = _parse_time(
            kv["during"], node.line_no, "during")
        if "scan" in kv:
            spec["scan_interval"] = _parse_seconds(kv["scan"], node.line_no, "scan")
    else:
        spec["repeat_mode"] = "once"
        if "scan" in kv:
            raise ScriptParseError(
                f'"{name}": scan=은 during=과 같이 사용해야 의미가 있습니다(계속 찾을 때의 간격).',
                node.line_no)

    _expect_no_body(node)
    return name, spec


def _parse_wait(node):
    """`wait Ns` (fixed) | `wait random min=Xs max=Ys` | `wait sequence type=arithmetic|geometric|
    custom [start=X] [step=Y] [values="a,b,c"]`. Returns a dict of interval_mode/interval*/
    sequence_type/seq_* fields to merge into the preceding cycle step - mirrors
    _calculate_action_wait_time's field reads exactly (macro_core.py), which _macro_loop's
    run-cycle interval handling shares the same field names/semantics for. Only the cycle-step
    `wait` statement exposes random/sequence in script syntax for now: per-action human-like
    timing variance is overwhelmingly the common case for this, whereas randomizing the
    cycle-to-cycle transition gap in a `run cycle ... wait` is rarer and left to a later stage.
    `start=`/`step=` are bare numbers, not `Ns`, read as seconds (interval_unit "s"). In geometric
    mode `step=` is a ratio, and the engine no longer scales it by interval_unit (it used to, so a
    "2x" ratio became 0.002x in milliseconds or 120x in minutes); arithmetic `step=` is still a
    duration in the same unit as `start=`."""
    toks = _tokenize(node.text)[1:]
    if not toks:
        raise ScriptParseError('형식: wait <초>s (예: wait 1.5s)', node.line_no)

    if toks[0] == ("word", "random"):
        kv, _flags = _parse_kv_words([t[1] for t in toks[1:] if t[0] == "word"])
        if "min" not in kv or "max" not in kv:
            raise ScriptParseError('형식: wait random min=Xs max=Ys', node.line_no)
        _expect_no_body(node)
        low, low_unit = _parse_time(kv["min"], node.line_no, "min")
        high, high_unit = _parse_time(kv["max"], node.line_no, "max")
        return {
            "interval_mode": "random", "interval": 0.0, "interval_unit": "s",
            "interval_min": low, "interval_max": high,
            "interval_min_unit": low_unit, "interval_max_unit": high_unit,
        }

    # `wait expr="${지연} * 2" [unit=s]` - 대기 시간을 상황에 따라 계산한다.
    # random/sequence와 달리 맨 낱말이 아니다: 토크나이저가 `expr="..."`를 통째로 한
    # 낱말로 넘기므로(min=Xs와 같은 모양), 낱말 목록에서 expr 키가 있는지로 가른다.
    if any(kind == "word" and value.startswith("expr=") for kind, value in toks):
        kv, _flags = _parse_kv_words([t[1] for t in toks if t[0] == "word"])
        expression = (kv.get("expr") or "").strip()
        if not expression:
            raise ScriptParseError('형식: wait expr="수식" (예: wait expr="${지연} * 2")',
                                   node.line_no)
        unit = kv.get("unit", "s")
        if unit not in ("ms", "s", "m", "h"):
            raise ScriptParseError(f'unit은 ms/s/m/h 중 하나여야 합니다: {unit}', node.line_no)
        _expect_no_body(node)
        # `fallback=`은 수식 계산이 실패했을 때 대신 기다릴 시간이다. 화면에서 정할 수
        # 있는 값인데 예전에는 여기서 0으로 떨어져, 저장했다 열면 대비책이 사라졌다.
        fallback, fallback_unit = (_parse_time(kv["fallback"], node.line_no, "fallback")
                                   if "fallback" in kv else (0.0, "s"))
        return {
            "interval_mode": "expr", "interval": fallback, "interval_unit": fallback_unit,
            "interval_expr_unit": unit, "interval_expression": expression,
        }

    if toks[0] == ("word", "sequence"):
        kv, _flags = _parse_kv_words([t[1] for t in toks[1:] if t[0] == "word"])
        seq_type = kv.get("type", "arithmetic")
        if seq_type not in ("arithmetic", "geometric", "custom"):
            raise ScriptParseError(f'sequence type은 arithmetic/geometric/custom 중 하나여야 합니다: {seq_type}', node.line_no)
        try:
            seq_start = float(kv["start"]) if "start" in kv else 0.0
            seq_step = float(kv["step"]) if "step" in kv else 0.0
        except ValueError:
            raise ScriptParseError('start/step은 숫자여야 합니다.', node.line_no)
        _expect_no_body(node)
        return {
            "interval_mode": "sequence", "interval": 0.0, "interval_unit": "s",
            "sequence_type": seq_type, "seq_start": seq_start, "seq_step": seq_step,
            "seq_custom": kv.get("values", ""),
        }

    _expect_no_body(node)
    value, unit = _parse_time(toks[0][1], node.line_no, "wait")
    _note_unread_tokens(toks[1:])
    return {"interval_mode": "fixed", "interval": value, "interval_unit": unit}


_RETRY_ON_FAIL = {"continue", "stop", "break_cycle"}


def _parse_retry(node, build):
    """`retry cond="이름" [expect=appear|disappear] [timeout=Ns] [max=N] [onfail=...]`

    액션 다음 줄에만 온다. `when`과 같은 이유로 조건은 따옴표 이름으로 받고 번호로 바꿔 넣는다
    (조건은 사이클보다 먼저 파싱되므로 이 시점에 이름표가 이미 완성돼 있다).
    """
    toks = _tokenize(node.text)[1:]  # after "retry"
    # `cond="이름"`은 토크나이저가 통째로 한 word로 주고(_parse_kv_words가 따옴표를 벗긴다),
    # `retry "이름"`처럼 쓰면 str 토큰으로 온다. 둘 다 받는다 - 앞의 것이 공식 표기다.
    kv, _flags = _parse_kv_words([t[1] for t in toks if t[0] == "word"])
    cond_name = kv.get("cond")
    if cond_name is None and toks and toks[0][0] == "str":
        cond_name = toks[0][1]
    if not cond_name:
        raise ScriptParseError(
            '형식: retry cond="조건이름" [expect=disappear] [timeout=3s] [max=3] [onfail=stop]',
            node.line_no)
    if cond_name not in build._condition_name_to_index:
        raise ScriptParseError(
            f'"{cond_name}" 조건이 정의되어 있지 않습니다(먼저 condition "{cond_name}" ...을 선언하세요).'
            + _ambiguity_hint(build._condition_name_to_index, cond_name),
            node.line_no)

    _expect_no_body(node)

    expect = kv.get("expect", "appear")
    if expect not in ("appear", "disappear"):
        raise ScriptParseError('expect=는 appear 또는 disappear만 됩니다.', node.line_no)
    on_fail = kv.get("onfail", "continue")
    if on_fail not in _RETRY_ON_FAIL:
        raise ScriptParseError(
            f'onfail=은 {", ".join(sorted(_RETRY_ON_FAIL))} 중 하나여야 합니다.', node.line_no)
    try:
        max_retry = int(kv.get("max", 3))
    except ValueError:
        raise ScriptParseError('max=는 정수여야 합니다.', node.line_no)
    if max_retry < 0:
        raise ScriptParseError('max=는 0 이상이어야 합니다.', node.line_no)
    # **0을 거절하면 안 된다.** 엔진과 API는 0을 받고, 0에는 뜻이 있다 - "한 번만 해보고
    # 확인은 하되 다시 하지는 않는다"(실패하면 onfail이 그대로 동작한다). 화면 고르개의
    # 최솟값은 1이지만 API와 AI가 쓰는 길은 0을 만들 수 있다.
    #
    # 그런데 내보내기는 그 값을 그대로 `max=0`으로 적는다. 여기서 거절하면 **그 매크로는
    # .ams로 내보낸 뒤 파일이 통째로 안 열린다** - 액션 하나가 아니라 전부를 잃는다.
    # 바로 아래 변수 조건 주석이 적어둔 것과 똑같은 사고다(`!=`와 `contains`가 빠져
    # 있어서 그 조건이 든 매크로가 안 열렸다).

    retry_timeout, retry_unit = (_parse_time(kv["timeout"], node.line_no, "timeout")
                                 if "timeout" in kv else (3.0, "s"))
    return {
        "retry_enabled": True,
        "retry_cond_index": build._condition_name_to_index[cond_name],
        "retry_expect": expect,
        "retry_timeout": retry_timeout,
        "retry_timeout_unit": retry_unit,
        "retry_max": max_retry,
        "retry_on_fail": on_fail,
    }


# 화면의 변수 조건 고르개가 내주는 것 전부다. `!=`와 `contains`가 여기 없어서,
# 그 조건이 든 매크로는 .ams로 내보내진 뒤 **파일이 통째로 안 열렸다**.
_VAR_CONDITION_OPERATORS = {"==", "!=", ">=", "<=", ">", "<", "contains", "empty", "not_empty"}
_VAR_STMT_OPERATORS = {
    "=": "=", "+=": "+", "-=": "-", "*=": "*", "/=": "/", "%=": "%",
}
# Full after_trigger/not_detected_action vocabulary the engine supports (_apply_trigger_directive,
# macro_core.py). change_order needs order=/order_loop=, sequence needs tasks= (base64 JSON, see
# _decode_tasks_b64) - both parsed by _parse_directive_fields alongside variable_edit's var=/
# var_op=/var_val=.
_TRIGGER_DIRECTIVES = {"resume", "stop", "restart", "stop_after_action", "stop_after_cycle", "break_cycle", "variable_edit", "change_order", "sequence"}


def _safe_filename(name):
    # 줄바꿈·탭 같은 제어 글자도 Windows 파일 이름에 못 쓴다(이름에 줄바꿈이 든 이미지 조건은 저장이 멈췄다).
    return re.sub(r'[\\/:*?"<>|\x00-\x1f]', "_", name).strip() or "image"


def _unique_asset_name(assets_dir, filename, payload):
    """그 이름이 **다른 그림**에게 이미 쓰이고 있으면 겹치지 않는 이름을 준다.

    파일 이름은 조건·액션의 **이름**에서 만든다. 그런데 조건 이름과 액션 이름은 서로 다른
    목록이라 같은 이름을 쓸 수 있고 - "확인" 버튼을 찾는 조건과 "확인"을 찾아 클릭하는
    액션은 **가장 자연스러운 이름 조합이다** - 둘 다 `확인.png`를 쓰면 뒤에 쓴 것이 앞의
    것을 덮는다. 그러면 스크립트의 두 줄이 같은 파일을 가리켜, **화면 인식 클릭이 조건의 그림을
    찾는다.** 오류도 경고도 없이 엉뚱한 곳을 누르거나 영영 못 찾는다(실측).

    `로그인/버튼`과 `로그인_버튼`처럼 못 쓰는 글자를 바꾸다 같아지는 경우도 같다.

    **내용이 같으면 같은 이름을 그대로 쓴다.** 그래야 같은 매크로를 다시 내보내도 파일
    이름이 안 흔들리고, 스크립트도 바뀌지 않는다.
    """
    import hashlib as _hashlib
    path = os.path.join(assets_dir, filename)
    try:
        if not os.path.exists(path):
            return filename
        with open(path, "rb") as handle:
            if handle.read() == payload:
                return filename      # 같은 그림 - 이름을 바꿀 이유가 없다
    except OSError:
        return filename              # 못 읽으면 예전처럼 그냥 덮는다

    stem = filename[:-4] if filename.lower().endswith(".png") else filename
    표식 = _hashlib.blake2b(payload, digest_size=3).hexdigest()
    return f"{stem}_{표식}.png"


def _write_image_assets(images, name, assets_dir, what):
    """이미지들을 assets_dir에 PNG로 빼고 파일명 목록을 돌려준다.

    이미지가 없으면 빈 목록(정상). 이미지는 있는데 뺄 수 없으면 **ScriptExportError로 멈춘다** -
    예전에는 조용히 빈 목록을 돌려줘서, 내보낸 스크립트가 다시 안 읽히거나(화면 인식 클릭) 이미지
    없는 조건이 되어 영영 감지되지 않았다(이미지 조건). 둘 다 원인을 찾기 어려운 실패다.

    `what`은 사용자에게 어느 항목이 문제인지 알려주기 위한 이름이다."""
    if not images:
        return []
    if not assets_dir:
        raise ScriptExportError(
            f"{what}의 이미지를 저장할 폴더(assets_dir)가 지정되지 않았습니다. "
            f"이미지는 스크립트 텍스트가 아니라 파일로 보관되므로, 폴더 없이 내보내면 "
            f"이미지가 사라진 스크립트가 만들어집니다.")
    try:
        os.makedirs(assets_dir, exist_ok=True)
    except OSError as exc:
        raise ScriptExportError(f"{what}의 이미지 폴더를 만들 수 없습니다: {exc}") from exc

    base = _safe_filename(name)
    filenames = []
    for i, b64 in enumerate(images):
        fn = f"{base}.png" if len(images) == 1 else f"{base}_{i + 1}.png"
        try:
            payload = base64.b64decode(b64)
        except Exception as exc:
            raise ScriptExportError(f"{what}의 이미지를 읽지 못했습니다 ({fn}): {exc}") from exc
        fn = _unique_asset_name(assets_dir, fn, payload)
        try:
            with open(os.path.join(assets_dir, fn), "wb") as f:
                f.write(payload)
        except Exception as exc:
            raise ScriptExportError(f"{what}의 이미지를 저장하지 못했습니다 ({fn}): {exc}") from exc
        filenames.append(fn)
    return filenames


def _agent_fixed_value(raw, output, choices, node):
    """`fixed="예"` - 📌 굳힌 답. 예/아니오 판단은 두 답 글자 중 하나, 고르기 판단은 글자 그대로 적힌 후보 하나."""
    kind = output.get("type", "boolean")
    if kind == "boolean":
        if raw not in choices[:2]:
            raise ScriptParseError(
                f"고정한 답(fixed=) '{raw}'이(가) 이 판단의 답({' / '.join(choices[:2])})에 없습니다.", node.line_no)
        return raw == choices[0]
    if kind == "choice":
        if raw not in (output.get("options") or []) or "${" in raw:
            raise ScriptParseError(
                f"고정한 답(fixed=) '{raw}'이(가) 텍스트 그대로 적힌 후보(options)에 없습니다.", node.line_no)
        return raw
    raise ScriptParseError("고정한 답(fixed=)은 예/아니오·선택(choice) 판단에만 사용합니다.", node.line_no)


def _capture_look_text(look):
    """`look=dark,hc,text125` - 그림을 잡은 화면 설정(4차 점검 C6). 모르는 값(다크 여부 모름)은 적지 않는다."""
    if not isinstance(look, dict):
        return ""
    parts = []
    if isinstance(look.get("dark"), bool):
        parts.append("dark" if look["dark"] else "light")
    if look.get("high_contrast"):
        parts.append("hc")
    try:
        scale = int(look.get("text_scale") or 100)
    except (TypeError, ValueError):
        scale = 100
    if scale != 100:
        parts.append(f"text{scale}")
    return ",".join(parts)


def _capture_look_value(raw, name, node):
    look = {"dark": None, "high_contrast": False, "text_scale": 100}
    for part in [p.strip().lower() for p in str(raw or "").split(",") if p.strip()]:
        if part in ("dark", "light"):
            look["dark"] = part == "dark"
        elif part == "hc":
            look["high_contrast"] = True
        elif part.startswith("text") and part[4:].isdigit() and 100 <= int(part[4:]) <= 225:
            look["text_scale"] = int(part[4:])
        else:
            raise ScriptParseError(f'"{name}": look=는 dark/light, hc, text125 같은 값을 쉼표로 구분해 입력합니다: {part}', node.line_no)
    return look


def _capture_scale_value(raw, name, node):
    """`scale=125` - 그림을 잡은 화면 배율(%). 엔진이 배율이 다른 화면에서 그림 크기를 맞춘다(3차 점검 F6)."""
    try:
        value = int(float(raw))
    except (TypeError, ValueError):
        raise ScriptParseError(f'"{name}": scale=는 화면 배율 숫자(예: 125)여야 합니다.', node.line_no)
    if not 25 <= value <= 500:
        raise ScriptParseError(f'"{name}": scale=는 25~500 사이여야 합니다(화면 배율 %).', node.line_no)
    return value


def _merge_condition_preserve(cond, preserved):
    """Merge engine-only condition fields while keeping visible syntax authoritative."""
    if preserved is None:
        return cond
    merged = copy.deepcopy(preserved)
    if merged.get("cond_type") != cond.get("cond_type"):
        for key in {
            "images", "image_b64", "texts", "text_target", "match_mode", "text_match", "threshold", "capture_scale",
            "capture_look",
            "var_name", "var_operator", "var_value", "time_mode", "scheduled_date",
            "scheduled_time", "sync_url", "signal_name", "signal_expect", "search_regions", "weekdays",
            "search_window",
        }:
            merged.pop(key, None)
    if cond.get("cond_type") == "time" and "weekdays" not in cond:
        # 글에서 days=를 지웠으면 매일로 돌아간다 - preserve=의 옛 요일이 되살아나면 안 된다.
        merged.pop("weekdays", None)

    if "poll_interval" in cond and "poll_interval" in merged:
        old_seconds = _seconds_value(
            merged.get("poll_interval"), merged.get("poll_interval_unit", "s"))
        new_seconds = _seconds_value(
            cond.get("poll_interval"), cond.get("poll_interval_unit", "s"))
        if old_seconds == new_seconds:
            cond = dict(cond)
            cond.pop("poll_interval", None)
            cond.pop("poll_interval_unit", None)
    elif "poll_interval" not in cond:
        # Generated text always exposes a configured poll interval. If that token disappeared,
        # it was deliberately reset to the engine default and preserve= must not revive it.
        merged.pop("poll_interval", None)
        merged.pop("poll_interval_unit", None)

    merged.update(cond)
    original = preserved.get("name")
    if original and _is_alias_of(cond.get("name"), original):
        merged["name"] = original   # 글의 " (2)"는 구분용이었다 - 원래 이름으로 되돌린다
    return merged


def _apply_search_window_option(cond, kv):
    """🪟 `window="계산기" [window_process="calc.exe"]` - 그림·글자 조건을 그 창 안에서만 찾는다."""
    title = str(kv.get("window") or "").strip()
    process = str(kv.get("window_process") or "").strip()
    if title:
        cond["search_window"] = {"title_pattern": title, "process_name": process}


def search_window_suffix(cond):
    """글로 적을 때의 `window=... window_process=...`(v1·v2가 같이 쓴다). 없으면 빈 텍스트 - 예전 글과 똑같다."""
    wb = cond.get("search_window") if cond.get("cond_type", "image") in ("image", "text") else None
    title = str((wb or {}).get("title_pattern") or "").strip() if isinstance(wb, dict) else ""
    if not title:
        return ""
    line = f" window={_q(title)}"
    process = str(wb.get("process_name") or "").strip()
    if process:
        line += f" window_process={_q(process)}"
    return line


def _parse_condition(node, build, assets_dir):
    """`condition "이름" image|text|variable|time|signal|agent ...` - a single-line statement (no
    body). Registers the condition by name so `when "이름":` can reference it regardless of
    declaration order (mirrors the cycle name pre-pass)."""
    raw_text, preserved = _extract_preserve(node.text, node.line_no, "condition preserve")
    toks = _tokenize(raw_text)[1:]  # after "condition"
    if len(toks) < 2 or toks[0][0] != "str" or toks[1][0] != "word":
        raise ScriptParseError('형식: condition "이름" image|text|variable|time|signal|agent ...', node.line_no)
    name = toks[0][1]
    cond_type = toks[1][1]
    rest = toks[2:]
    # search_regions defaults to None (not []) to match /api/condition/add's ConditionAddRequest
    # default exactly - both are falsy to _evaluate_single_condition's `if not regions:` check,
    # but matching the literal default keeps generate_script(parse_script(x)) byte-identical
    # to a state built through the advanced-mode API instead of merely "equivalent."
    cond = {"cond_type": cond_type, "name": name, "trigger_mode": "always", "search_regions": None}

    if cond_type == "signal":
        # 📨 다른 프로그램이 알려오는 신호. 화면을 안 보므로 검색 범위 자체가 없다.
        if not rest or rest[0][0] != "str":
            raise ScriptParseError(
                '형식: condition "이름" signal "신호이름" [expect=ok|error|any]', node.line_no)
        cond.pop("search_regions", None)
        cond["signal_name"] = rest[0][1]
        kv, _flags = _parse_kv_words([t[1] for t in rest[1:] if t[0] == "word"])
        expect = kv.get("expect", "ok")
        if expect not in ("ok", "error", "any"):
            raise ScriptParseError(
                'expect=는 ok, error, any 중 하나여야 합니다.', node.line_no)
        cond["signal_expect"] = expect
        cond["trigger_mode"] = _trigger_mode_option(kv, node)
        if kv.get("poll"):
            cond["poll_interval"], cond["poll_interval_unit"] = _parse_time(
                kv["poll"], node.line_no, "확인 주기(poll)")
        _expect_no_body(node)
        if name in build._condition_name_to_index:
            raise ScriptParseError(f'조건 이름이 중복되었습니다: "{name}"', node.line_no)
        build._condition_name_to_index[name] = len(build.conditions)
        build.conditions.append(_merge_condition_preserve(cond, preserved))
        return

    if cond_type == "agent":
        if not rest or rest[0][0] != "str":
            raise ScriptParseError(
                '형식: condition "이름" agent "판단할 질문" '
                '[choices ["예" "아니오"]] [regions [(x1,y1,x2,y2)]]',
                node.line_no,
            )
        regions, agent_rest = _extract_regions_clause(rest[1:], node)
        if regions is None:
            cond.pop("search_regions", None)
        else:
            cond["search_regions"] = regions
        cond["agent_checkpoint_id"] = name
        cond["agent_prompt"] = rest[0][1]
        choices = ["예", "아니오"]
        choices_seen = False
        options = None
        kv_words = []
        i = 0
        while i < len(agent_rest):
            tok = agent_rest[i]
            nxt = agent_rest[i + 1] if i + 1 < len(agent_rest) else None
            if tok == ("word", "choices") and nxt and nxt[0] == "bracket":
                choices = [value for kind, value in _tokenize(nxt[1]) if kind == "str"]
                if len(choices) != 2:
                    raise ScriptParseError("AI 판단 선택지는 정확히 두 개여야 합니다.", node.line_no)
                choices_seen = True
                i += 2
            elif _doc_version() >= 2 and tok == ("word", "options") and nxt and nxt[0] == "bracket":
                # v2: 선택(choice) 판단의 후보. 따옴표 문자열만 받는다(`${후보}`도 글자로 적힌다).
                options = [value for kind, value in _tokenize(nxt[1]) if kind == "str"]
                i += 2
            elif _doc_version() >= 2 and tok[0] == "word" and "=" in tok[1]:
                kv_words.append(tok[1])
                i += 1
            else:
                raise ScriptParseError(
                    'AI 판단은 condition "이름" agent "질문" [choices ["첫번째" "두번째"]] '
                    '[output=number|text|choice] [options [...]] [into=변수] [ask=실행기] 형식이어야 합니다.',
                    node.line_no)
        kv_agent, _flags = _parse_kv_words(kv_words)
        unknown = sorted(set(kv_agent) - {"checkpoint", "output", "into", "min", "max", "max_length", "ask", "fixed",
                                          "quota_wait", "photo_window", "photo_process"})
        if unknown:
            raise ScriptParseError(f"AI 판단에 알 수 없는 설정입니다: {', '.join(unknown)}", node.line_no)
        if "checkpoint" in kv_agent:
            # v2: 체크포인트 id가 이름과 다를 때 `checkpoint="..."`로 적는다(AI 판단 기록이 이 id로 이어진다).
            cond["agent_checkpoint_id"] = kv_agent["checkpoint"]
        cond["agent_choices"] = choices
        # 4.0c 형식 있는 판단 결과 - 판단 규칙은 judgment 모듈 하나가 정한다.
        raw_output = {"type": kv_agent.get("output", "boolean")}
        if "into" in kv_agent:
            raw_output["into"] = kv_agent["into"]
        for key in ("min", "max"):
            if key in kv_agent:
                try:
                    raw_output[key] = float(kv_agent[key])
                except ValueError:
                    raise ScriptParseError(f"AI 판단의 {key} 값이 숫자가 아닙니다: {kv_agent[key]}", node.line_no)
        if "max_length" in kv_agent:
            try:
                raw_output["max_length"] = int(kv_agent["max_length"])
            except ValueError:
                raise ScriptParseError(f"AI 판단의 max_length 값이 정수가 아닙니다: {kv_agent['max_length']}", node.line_no)
        if options is not None:
            raw_output["options"] = options
        if choices_seen and raw_output["type"] != "boolean":
            raise ScriptParseError("choices는 예/아니오(boolean) 판단에만 사용합니다 - 후보는 options [...]로 입력하세요.",
                                   node.line_no)
        try:
            output = judgment.normalize_output(raw_output)
            executors = (judgment.normalize_executors(kv_agent["ask"].split(","))
                         if "ask" in kv_agent else None)
        except judgment.JudgmentSpecError as exc:
            raise ScriptParseError(str(exc), node.line_no)
        if output != {"type": "boolean"}:
            cond["agent_output"] = output
        if executors is not None:
            cond["agent_executors"] = executors
        if "quota_wait" in kv_agent:
            if _bool_option(kv_agent, "quota_wait", node, False):
                cond["agent_quota_wait"] = True
        if kv_agent.get("photo_window"):
            cond["agent_photo_window"] = {"title": kv_agent["photo_window"], "process": kv_agent.get("photo_process", "")}
        if "fixed" in kv_agent:
            cond["agent_fixed"] = {"value": _agent_fixed_value(kv_agent["fixed"], output, choices, node)}
        _expect_no_body(node)
        if name in build._condition_name_to_index:
            raise ScriptParseError(f'조건 이름이 중복되었습니다: "{name}"', node.line_no)
        build._condition_name_to_index[name] = len(build.conditions)
        build.conditions.append(_merge_condition_preserve(cond, preserved))
        return

    if cond_type == "image":
        regions, rest2 = _extract_regions_clause(rest, node)
        images_clause, rest3 = _extract_images_clause(rest2, node, assets_dir)
        kv, _flags = _parse_kv_words([t[1] for t in rest3 if t[0] == "word"])
        try:
            cond["threshold"] = float(kv.get("threshold", 0.8))
        except ValueError:
            raise ScriptParseError(f'threshold 값이 숫자가 아닙니다: {kv.get("threshold")}', node.line_no)
        cond["trigger_mode"] = _trigger_mode_option(kv, node)
        cond["match_mode"] = _parse_match_mode(kv, node)
        if "scale" in kv:
            cond["capture_scale"] = _capture_scale_value(kv["scale"], name, node)
        if "look" in kv:
            cond["capture_look"] = _capture_look_value(kv["look"], name, node)
        if regions is not None:
            cond["search_regions"] = regions
        _apply_search_window_option(cond, kv)
        ref = kv.get("ref")
        if images_clause is not None and ref:
            raise ScriptParseError(f'이미지 조건 "{name}"에 images [...]와 ref=를 동시에 사용할 수 없습니다.', node.line_no)
        if images_clause is not None:
            # New multi-image form - already a list, however many elements (0 included; see
            # _extract_images_clause's docstring on why empty is a legitimate, distinct case).
            cond["images"] = images_clause
        elif ref:
            # Legacy single-`ref=` form, kept parseable for old .ams files - normalized straight
            # into a 1-element `images` list rather than the old scalar `image_b64` key, so every
            # condition this parser produces is list-shaped regardless of which syntax was used
            # (mirrors macro_core.py/server.py only ever WRITING the new shape for fresh data;
            # the scalar shape is a read-only backward-compat fallback, not something to keep
            # generating internally).
            if not assets_dir:
                raise ScriptParseError(f'이미지 조건 "{name}"의 ref 파일을 읽으려면 assets_dir가 필요합니다.', node.line_no)
            path = os.path.join(assets_dir, ref)
            if not os.path.exists(path):
                raise ScriptParseError(f'이미지 파일을 찾을 수 없습니다: {ref}', node.line_no)
            with open(path, "rb") as f:
                cond["images"] = [base64.b64encode(f.read()).decode("ascii")]
        else:
            cond["images"] = []
    elif cond_type == "text":
        texts_clause, rest2 = _extract_texts_clause(rest, node)
        leads_with_string = bool(rest) and rest[0][0] == "str"
        if texts_clause is not None and leads_with_string:
            raise ScriptParseError(f'텍스트 조건 "{name}"에 위치 인자 문자열과 texts [...]를 동시에 사용할 수 없습니다.', node.line_no)
        if texts_clause is not None:
            cond["texts"] = texts_clause  # new multi-text form (see _extract_texts_clause)
        elif leads_with_string:
            cond["texts"] = [rest[0][1]]  # legacy single-string form, normalized to a 1-element list
            rest2 = rest[1:]
        else:
            raise ScriptParseError('형식: condition "이름" text "찾을문자열" [...] 또는 texts ["a" "b" ...]', node.line_no)
        regions, rest3 = _extract_regions_clause(rest2, node)
        kv, _flags = _parse_kv_words([t[1] for t in rest3 if t[0] == "word"])
        cond["trigger_mode"] = _trigger_mode_option(kv, node)
        cond["match_mode"] = _parse_match_mode(kv, node)
        if "text_match" in kv:
            # 낱말 시작부터(word) / 어디든 포함(contains). 없으면 옛 조건처럼 포함으로 돈다(4차 점검 A3).
            if kv["text_match"] not in ("word", "contains"):
                raise ScriptParseError(f'text_match은 word 또는 contains이어야 합니다: {kv["text_match"]}', node.line_no)
            cond["text_match"] = kv["text_match"]
        if regions is not None:
            cond["search_regions"] = regions
        _apply_search_window_option(cond, kv)
    elif cond_type == "variable":
        if _doc_version() >= 2 and rest and rest[0][0] == "str":
            rest = [("word", rest[0][1])] + rest[1:]     # v2: 띄어쓰기가 든 변수 이름은 따옴표로
        if (len(rest) < 3 or rest[0][0] != "word"
                or rest[1] not in [("word", op) for op in _VAR_CONDITION_OPERATORS]
                or rest[2][0] not in ("word", "str")):
            raise ScriptParseError(
                '형식: condition "이름" variable 변수이름 '
                '(==|!=|>=|<=|>|<|contains|empty|not_empty) 값', node.line_no)
        cond["var_name"] = rest[0][1]
        cond["var_operator"] = rest[1][1]
        if rest[2][0] == "str":
            # 따옴표로 감싼 것은 **글자 그대로**다. 숫자로 밀어붙이면 "007"이 7이 되고,
            # 띄어쓰기가 든 값은 낱말이 쪼개져 줄이 깨진다.
            cond["var_value"] = rest[2][1]
        else:
            try:
                cond["var_value"] = float(rest[2][1])
            except ValueError:
                # 예전 버전이 글자를 따옴표 없이 적어 둔 파일이다. 여기서 거절하면
                # **그 매크로 파일 전체가 안 열린다** - 글자로 받아 두는 편이 낫다.
                cond["var_value"] = rest[2][1]
        kv, _flags = _parse_kv_words([t[1] for t in rest[3:] if t[0] == "word"])
        cond["trigger_mode"] = _trigger_mode_option(kv, node)
    elif cond_type == "time":
        if len(rest) < 3 or rest[0] not in (("word", "once"), ("word", "daily")) or rest[1] != ("word", "at"):
            raise ScriptParseError('형식: condition "이름" time once|daily at ...', node.line_no)
        mode = rest[0][1]
        cond["time_mode"] = mode
        if mode == "once":
            if len(rest) < 4 or rest[2][0] != "word" or rest[3][0] != "word":
                raise ScriptParseError('형식: condition "이름" time once at YYYY-MM-DD HH:MM:SS', node.line_no)
            cond["scheduled_date"] = rest[2][1]
            cond["scheduled_time"] = rest[3][1]
            kv_words = [t[1] for t in rest[4:] if t[0] == "word"]
        else:
            if len(rest) < 3 or rest[2][0] != "word":
                raise ScriptParseError('형식: condition "이름" time daily at HH:MM:SS', node.line_no)
            cond["scheduled_date"] = None  # only meaningful for time_mode == "once"
            cond["scheduled_time"] = rest[2][1]
            kv_words = [t[1] for t in rest[3:] if t[0] == "word"]
        kv, _flags = _parse_kv_words(kv_words)
        if mode == "daily" and kv.get("days"):
            # 요일(days=mon,tue,... / 월,화 / weekdays / 주말). 없으면 매일 - 예전 글 그대로.
            try:
                days = parse_weekdays(kv["days"])
            except ValueError as e:
                raise ScriptParseError(f"days: {e}", node.line_no)
            if days:
                cond["weekdays"] = days
        cond["sync_url"] = kv.get("sync") or None
        cond["trigger_mode"] = _trigger_mode_option(kv, node)
    else:
        raise ScriptParseError(f'알 수 없는 조건 종류입니다: "{cond_type}" (image/text/variable/time/signal/agent만 가능)', node.line_no)

    # 확인 주기(poll=0.5s). 네 분기 모두 kv를 만들어두므로 여기서 한 번만 처리한다
    # (파이썬은 if 블록이 스코프를 만들지 않아 어느 분기를 탔든 kv가 살아 있다).
    # 지정 안 했으면 키를 아예 안 넣는다 - "없음 = 엔진 기본값 0.5초"가 규약이고,
    # /api/condition/add도 지정했을 때만 넣으므로 왕복이 정확히 일치한다.
    if kv.get("poll"):
        cond["poll_interval"], cond["poll_interval_unit"] = _parse_time(
            kv["poll"], node.line_no, "확인 주기(poll)")

    _expect_no_body(node)
    if name in build._condition_name_to_index:
        raise ScriptParseError(f'조건 이름이 중복되었습니다: "{name}"', node.line_no)
    build._condition_name_to_index[name] = len(build.conditions)
    build.conditions.append(_merge_condition_preserve(cond, preserved))


def _parse_var_statement(node):
    """Parse a standalone numeric edit or safe expression assignment.

    Legacy examples remain unchanged (``var count += 1``). ``:=`` deliberately distinguishes a
    formula from literal assignment, so old files never reinterpret a value as an expression.
    """
    v2 = _doc_version() >= 2
    quoted = re.match(r'^var\s+"((?:[^"\\]|\\.)*)"\s*:=\s*(.+?)\s*$', node.text) if v2 else None
    expression_match = quoted or re.match(r'^var\s+(\S+)\s*:=\s*(.+?)\s*$', node.text)
    if expression_match:
        _expect_no_body(node)
        expression = expression_match.group(2).strip()
        if v2 and len(expression) >= 2 and expression[0] == '"' and expression[-1] == '"':
            # v2: `#`·따옴표가 든 수식(예: ${이름#1})은 통째로 따옴표에 넣는다 - 수식에는 글자 상수가 없어
            # 따옴표로 감싼 오른쪽은 늘 '감싼 수식'이다.
            expression = _unquote(expression[1:-1]).strip()
        try:
            validate_variable_expression(expression)
        except VariableExpressionError as exc:
            raise ScriptParseError(f"var 수식이 올바르지 않습니다: {exc}", node.line_no) from exc
        return {
            "type": "variable_edit",
            "var_edit_name": _unquote(quoted.group(1)) if quoted else expression_match.group(1),
            "var_edit_operator": "expr",
            "var_edit_expression": expression,
        }

    toks = _tokenize(node.text)[1:]  # after "var"
    if v2 and toks and toks[0][0] == "str":
        # v2: 띄어쓰기·따옴표가 든 변수 이름은 따옴표로 적는다(`var "남은 횟수" -= 1`) - 다른 이름과 같은 방식.
        toks = [("word", toks[0][1])] + toks[1:]
    if (v2 and len(toks) >= 3 and toks[0][0] == "word" and toks[1] == ("word", "=")
            and toks[2][0] == "str"):
        # v2: 따옴표 값은 글자 담기다(`var 이름 = "글자"`, ${변수}를 쓸 수 있다).
        _expect_no_body(node)
        _note_unread_tokens(toks[3:])
        return {"type": "variable_edit", "var_edit_name": toks[0][1], "var_edit_operator": "settext",
                "var_edit_text": toks[2][1]}
    if len(toks) < 3 or toks[0][0] != "word" or toks[1] not in [("word", op) for op in _VAR_STMT_OPERATORS] or toks[2][0] != "word":
        raise ScriptParseError('형식: var 이름 (=|+=|-=|*=|/=|%=) 값 또는 var 이름 := 수식', node.line_no)
    _expect_no_body(node)
    try:
        value = float(toks[2][1])
    except ValueError:
        raise ScriptParseError(f"var 값이 숫자가 아닙니다: {toks[2][1]}", node.line_no)
    _note_unread_tokens(toks[3:])
    return {
        "type": "variable_edit",
        "var_edit_name": toks[0][1],
        "var_edit_operator": _VAR_STMT_OPERATORS[toks[1][1]],
        "var_edit_value": value,
    }


_V2_TASK_CLAUSES = ("tasks", "on_timeout_tasks")


def _extract_task_clauses(tokens, node):
    """v2의 `tasks [cycle "이름" repeat=2 action "이름"]` / `on_timeout_tasks [...]` 구절을 떼어 낸다.
    ({구절이름: 대괄호 안 글}, 남은 토큰). v1 문서에서는 아무것도 떼지 않는다(Base64 `tasks=`만 읽는다)."""
    if _doc_version() < 2:
        return {}, tokens
    found, rest, i = {}, [], 0
    while i < len(tokens):
        tok = tokens[i]
        if tok[0] == "word" and tok[1] in _V2_TASK_CLAUSES:
            if i + 1 >= len(tokens) or tokens[i + 1][0] != "bracket":
                raise ScriptParseError(f'형식: {tok[1]} [cycle "사이클이름" repeat=2 action "액션이름"]',
                                       node.line_no)
            found[tok[1]] = tokens[i + 1][1]
            i += 2
            continue
        rest.append(tok)
        i += 1
    return found, rest


def _parse_task_list(raw, node, build):
    """`cycle "이름" [repeat=N|repeat=duration:5s] action "이름" ...` -> 엔진의 작업 목록.
    사이클·액션은 이름으로 가리킨다(번호·내부 id를 글에 적지 않는다)."""
    toks = _tokenize(raw)
    tasks, i = [], 0
    while i < len(toks):
        kind = toks[i]
        if kind[0] != "word" or kind[1] not in ("cycle", "action") or i + 1 >= len(toks) or toks[i + 1][0] != "str":
            raise ScriptParseError(
                '작업 목록은 cycle "이름" 또는 action "이름"을 순서대로 입력합니다(예: tasks [cycle "로그인" repeat=2 '
                f'action "확인"]). 읽을 수 없는 부분: {kind[1]}', node.line_no)
        name = toks[i + 1][1]
        i += 2
        options = []
        while i < len(toks) and toks[i][0] == "word" and toks[i][1] not in ("cycle", "action"):
            options.append(toks[i][1])
            i += 1
        kv, _flags = _parse_kv_words(options)
        if kind[1] == "cycle":
            if name not in build._cycle_name_to_index:
                raise ScriptParseError(f'작업 목록의 "{name}" 사이클이 없습니다.'
                                       + _ambiguity_hint(build._cycle_name_to_index, name), node.line_no)
            task = {"target_type": "cycle", "target_id": build._cycle_name_to_index[name]}
        else:
            aid = build.find_action_by_name(name)
            if aid is None:
                raise ScriptParseError(f'작업 목록의 "{name}" 액션이 없습니다(맨 위 action 선언이나 사이클에서 먼저 '
                                       f'정의하세요).' + _ambiguity_hint(build._action_name_to_id, name), node.line_no)
            task = {"target_type": "action", "target_id": aid}
        raw_repeat = kv.get("repeat", "1")
        if raw_repeat.startswith("duration:"):
            value, unit = _parse_time(raw_repeat.split(":", 1)[1], node.line_no, "repeat duration")
            task.update({"loop_mode": "duration", "loop_val": value, "loop_val_unit": unit})
        else:
            try:
                count = float(raw_repeat)
            except ValueError:
                raise ScriptParseError(f"작업 목록의 repeat 값이 숫자가 아닙니다: {raw_repeat}", node.line_no)
            task.update({"loop_mode": "count", "loop_val": int(count) if count.is_integer() else count})
        tasks.append(task)
    return tasks


def _decode_tasks_b64(raw, node):
    """Inverse of the base64-JSON encoding _format_directive_suffix uses for a `sequence`
    directive's task chain (list of {target_type, target_id, loop_mode, loop_val} dicts,
    _execute_sequence_tasks in macro_core.py). A nested variable-length list of structured objects
    doesn't flatten cleanly into this grammar's key=value convention, so - like raw_action for
    multi-click per-point details - it's carried as an opaque, unambiguous, trivially round-
    trippable blob rather than inventing a bespoke mini-syntax for it."""
    if isinstance(raw, list):
        return raw           # v2의 tasks [...] 구절을 이미 읽은 것(_parse_task_list)
    tasks = _decode_json_b64(raw, node.line_no, "tasks")
    if not isinstance(tasks, list):
        raise ScriptParseError("tasks는 JSON 배열이어야 합니다.", node.line_no)
    return tasks


def _parse_directive_fields(kv, node, support_timeout, dual_sequence_fields=False):
    """Shared after_trigger/not_detected_action/var_edit_*/change_order/sequence parsing for every
    trigger statement shape: cycle-internal `when "...":` (Script-B), and sequence-level
    `when "..." ...` (foreground) / `watch "..." ...` (background) (Script-C). `support_timeout`
    is False for background sequence triggers, which never time out (_condition_monitor_loop has
    no timeout concept at all). `dual_sequence_fields` is True only for cycle-internal triggers:
    unlike everywhere else, _execute_trigger_block gives the "sequence" directive independent
    nd_sequence_tasks/nd_after_sequence fields for its not-detected branch (see
    _apply_trigger_directive's seq_tasks_key/after_seq_key params) - sequence-level triggers share
    a single sequence_tasks/after_sequence pair between after_trigger and not_detected_action."""
    result = {}
    if support_timeout:
        timeout, timeout_unit = 0.0, "s"
        if "timeout" in kv:
            timeout, timeout_unit = _parse_time(kv["timeout"], node.line_no, "timeout")
        result["timeout"] = timeout
        result["timeout_unit"] = timeout_unit
        result["not_detected_action"] = kv.get("on_timeout", "skip")
        if result["not_detected_action"] != "skip" and result["not_detected_action"] not in _TRIGGER_DIRECTIVES:
            raise ScriptParseError(f'on_timeout 값이 올바르지 않습니다: "{result["not_detected_action"]}" (skip, {sorted(_TRIGGER_DIRECTIVES)} 중 하나)', node.line_no)
    nd = result.get("not_detected_action")

    after_trigger = kv.get("after", "resume")
    if after_trigger not in _TRIGGER_DIRECTIVES:
        raise ScriptParseError(f'after 값이 올바르지 않습니다: "{after_trigger}" ({sorted(_TRIGGER_DIRECTIVES)} 중 하나)', node.line_no)
    result["after_trigger"] = after_trigger
    # Generated text writes alert=true only when enabled.  Supplying the explicit false default
    # here lets deleting that token actually turn the option off instead of reviving the value
    # from preserve= metadata during the merge below.
    result["remote_alert_on_trigger"] = False
    if "alert" in kv:
        if kv["alert"].lower() not in ("true", "false"):
            raise ScriptParseError("alert는 true 또는 false여야 합니다.", node.line_no)
        result["remote_alert_on_trigger"] = kv["alert"].lower() == "true"

    if after_trigger == "variable_edit" or nd == "variable_edit":
        if "var" not in kv:
            raise ScriptParseError('after 또는 on_timeout이 variable_edit이면 var=가 필요합니다.', node.line_no)
        result["var_edit_name"] = kv["var"]
        if _doc_version() >= 2 and "var_text" in kv:
            result["var_edit_operator"] = "settext"
            result["var_edit_text"] = kv["var_text"]
        elif "var_expr" in kv:
            try:
                validate_variable_expression(kv["var_expr"])
            except VariableExpressionError as exc:
                raise ScriptParseError(f"var_expr 수식이 올바르지 않습니다: {exc}", node.line_no) from exc
            result["var_edit_operator"] = "expr"
            result["var_edit_expression"] = kv["var_expr"]
        else:
            missing = [k for k in ("var_op", "var_val") if k not in kv]
            if missing:
                raise ScriptParseError(
                    f'변수 조작에는 var_expr= 또는 var_op=, var_val=가 필요합니다(누락: {missing}).',
                    node.line_no)
            if kv["var_op"] not in ("=", "+", "-", "*", "/", "%"):
                raise ScriptParseError(
                    f'var_op는 =, +, -, *, /, % 중 하나여야 합니다: {kv["var_op"]}', node.line_no)
            try:
                var_val = float(kv["var_val"])
            except ValueError:
                raise ScriptParseError(f'var_val이 숫자가 아닙니다: {kv["var_val"]}', node.line_no)
            result["var_edit_operator"] = kv["var_op"]
            result["var_edit_value"] = var_val

    if after_trigger == "change_order" or nd == "change_order":
        if "order" not in kv:
            raise ScriptParseError('after 또는 on_timeout이 change_order이면 order=가 필요합니다(예: order="1-2-3").', node.line_no)
        result["new_order"] = kv["order"]
        order_loop = kv.get("order_loop", "infinite")
        if order_loop == "infinite":
            result["change_order_loop_mode"] = "infinite"
            result["change_order_loop_val"] = 0
        elif order_loop.startswith("count:"):
            result["change_order_loop_mode"] = "count"
            try:
                result["change_order_loop_val"] = int(order_loop.split(":", 1)[1])
            except ValueError:
                raise ScriptParseError(f"order_loop의 count 값이 정수가 아닙니다: {order_loop}", node.line_no)
        else:
            raise ScriptParseError(f"order_loop은 infinite 또는 count:N이어야 합니다: {order_loop}", node.line_no)

    if after_trigger == "sequence":
        if "tasks" not in kv:
            raise ScriptParseError("after가 sequence이면 tasks=가 필요합니다.", node.line_no)
        result["sequence_tasks"] = _decode_tasks_b64(kv["tasks"], node)
        after_seq = kv.get("after_seq", "resume")
        if after_seq not in _AFTER_SEQ_CHOICES:
            raise ScriptParseError(f"after_seq는 resume/stop/restart/break_cycle 중 하나여야 합니다: {after_seq}", node.line_no)
        result["after_sequence"] = after_seq

    if nd == "sequence":
        tasks_key = "on_timeout_tasks" if dual_sequence_fields else "tasks"
        after_seq_key = "on_timeout_after_seq" if dual_sequence_fields else "after_seq"
        if dual_sequence_fields:
            if tasks_key not in kv:
                raise ScriptParseError(f"on_timeout이 sequence이면 {tasks_key}=가 필요합니다.", node.line_no)
            after_seq = kv.get(after_seq_key, "resume")
            if after_seq not in _AFTER_SEQ_CHOICES:
                raise ScriptParseError(f"{after_seq_key}는 resume/stop/restart/break_cycle 중 하나여야 합니다: {after_seq}", node.line_no)
            result["nd_sequence_tasks"] = _decode_tasks_b64(kv[tasks_key], node)
            result["nd_after_sequence"] = after_seq
        elif after_trigger != "sequence":
            # Sequence-level triggers share ONE sequence_tasks/after_sequence pair between the
            # detected and not-detected branches - only need to parse tasks= here if after=
            # didn't already (avoids requiring the same tasks= twice for after=sequence AND
            # on_timeout=sequence together).
            if tasks_key not in kv:
                raise ScriptParseError(f"on_timeout이 sequence이면 {tasks_key}=가 필요합니다.", node.line_no)
            after_seq = kv.get(after_seq_key, "resume")
            if after_seq not in _AFTER_SEQ_CHOICES:
                raise ScriptParseError(f"{after_seq_key}는 resume/stop/restart/break_cycle 중 하나여야 합니다: {after_seq}", node.line_no)
            result["sequence_tasks"] = _decode_tasks_b64(kv[tasks_key], node)
            result["after_sequence"] = after_seq

    return result


def _parse_when_header(node, build):
    """`when "조건이름" [timeout=Ns] [on_timeout=<directive>] [after=<directive>] [var=... var_op=... var_val=...]:`
    A cycle-internal trigger step. Its indented body is flattened into the following steps (see
    _parse_cycle_steps) and closed with a `{"type": "trigger_end"}` marker - the engine treats
    that marker as a pure no-op used only to reconstruct nesting, so this exactly mirrors how
    frontend/blocks.js flattens a trigger block's DO-slot."""
    raw_text, preserved = _extract_preserve(node.text, node.line_no, "trigger preserve")
    text = _require_colon(raw_text, node.line_no)
    toks = _tokenize(text)[1:]  # after "when"
    if not toks or toks[0][0] != "str":
        raise ScriptParseError('형식: when "조건이름" [timeout=Ns] [on_timeout=...] [after=...]:', node.line_no)
    cond_name = toks[0][1]
    if cond_name not in build._condition_name_to_index:
        raise ScriptParseError(f'"{cond_name}" 조건이 정의되어 있지 않습니다(먼저 condition "{cond_name}" ...을 선언하세요).'
                               + _ambiguity_hint(build._condition_name_to_index, cond_name), node.line_no)
    cond_index = build._condition_name_to_index[cond_name]

    clauses, rest = _extract_task_clauses(toks[1:], node)
    kv, _flags = _parse_kv_words([t[1] for t in rest if t[0] == "word"])
    for key, raw in clauses.items():
        dict.__setitem__(kv, key, _parse_task_list(raw, node, build))
    step = copy.deepcopy(preserved or {})
    step.update({"type": "trigger", "cond_index": cond_index})
    step.update(_parse_directive_fields(kv, node, support_timeout=True, dual_sequence_fields=True))
    # 🔀 조건 분기: check=once면 기다리지 않고 한 번만 확인해 맞으면 after, 아니면 on_timeout으로 간다.
    check = kv.get("check")
    if check not in (None, "once", "wait"):
        raise ScriptParseError(f"check는 once(한 번만 확인) 또는 wait(대기)여야 합니다: {check}", node.line_no)
    step.pop("check_once", None)
    if check == "once":
        step["check_once"] = True
    return step


def _parse_sequence_trigger_statement(node, build, is_background, fallback=None):
    """`when "조건이름" [timeout=Ns] [on_timeout=...] [after=...] [var=...] [target=cycle|action
    target_name="..."] [trigger_mode=...]` (foreground, blocking checkpoint -
    _execute_sequence_trigger) or `watch "조건이름" [after=...] [var=...] [target=...]
    [trigger_mode=...]` (background, reflex monitor on its own thread - _condition_monitor_loop,
    never times out) inside a `sequence:` block. Single-line (no body) - a global_sequence item
    has no "nested steps" concept the way a cycle-internal trigger step does (see
    _parse_when_header)."""
    verb = "watch" if is_background else "when"
    raw_text, preserved = _extract_preserve(node.text, node.line_no, "sequence trigger preserve")
    toks = _tokenize(raw_text)[1:]  # after "when"/"watch"
    if not toks or toks[0][0] != "str":
        raise ScriptParseError(f'형식: {verb} "조건이름" ...', node.line_no)
    cond_name = toks[0][1]
    if cond_name not in build._condition_name_to_index:
        raise ScriptParseError(f'"{cond_name}" 조건이 정의되어 있지 않습니다(먼저 condition "{cond_name}" ...을 선언하세요).'
                               + _ambiguity_hint(build._condition_name_to_index, cond_name), node.line_no)
    cond_index = build._condition_name_to_index[cond_name]

    clauses, rest = _extract_task_clauses(toks[1:], node)
    kv, _flags = _parse_kv_words([t[1] for t in rest if t[0] == "word"])
    for key, raw in clauses.items():
        dict.__setitem__(kv, key, _parse_task_list(raw, node, build))
    _expect_no_body(node)

    if preserved is None and fallback is not None:
        old = fallback(("trigger", cond_index, bool(is_background)))
        if old is not None:
            preserved = {k: v for k, v in old.items() if k != "condition_index"}
    explicit_target = "target" in kv
    target_type = kv.get("target", "none")
    if target_type not in ("none", "cycle", "action"):
        raise ScriptParseError(f'target은 none/cycle/action 중 하나여야 합니다: {target_type}', node.line_no)
    item = copy.deepcopy(preserved or {})
    item.update({"type": "trigger", "condition_index": cond_index, "is_background": is_background})
    # 보존 데이터에 대상 칸이 **없는** 옛 항목에 줄도 target=을 말하지 않으면, 대상 칸을 비워 둔다.
    # 엔진은 대상 칸이 없으면 '첫 사이클 실행'으로 돈다(_execute_trigger_target의 기본값) - 여기서
    # "none"을 채우면 다시 읽기만 해도 감지됐을 때의 동작이 사라졌다.
    if explicit_target or not isinstance(preserved, dict) or "target_type" in preserved:
        item["target_type"] = target_type
        item["target_index"] = 0
    if target_type == "cycle":
        if "target_name" not in kv:
            raise ScriptParseError('target=cycle이면 target_name=이 필요합니다.', node.line_no)
        tname = kv["target_name"]
        if tname not in build._cycle_name_to_index:
            raise ScriptParseError(f'"{tname}" 사이클이 정의되어 있지 않습니다.'
                                   + _ambiguity_hint(build._cycle_name_to_index, tname), node.line_no)
        item["target_index"] = build._cycle_name_to_index[tname]
    elif target_type == "action":
        if "target_name" not in kv:
            raise ScriptParseError('target=action이면 target_name=이 필요합니다.', node.line_no)
        aid = build.find_action_by_name(kv["target_name"])
        if aid is None:
            raise ScriptParseError(f'"{kv["target_name"]}" 액션이 정의되어 있지 않습니다(먼저 사이클 안에서 사용하세요).', node.line_no)
        item["action_id"] = aid

    if "trigger_mode" in kv:
        if kv["trigger_mode"] not in ("always", "appear", "disappear"):
            raise ScriptParseError(f'trigger_mode는 always/appear/disappear 중 하나여야 합니다: {kv["trigger_mode"]}', node.line_no)
        item["trigger_mode"] = kv["trigger_mode"]

    item.update(_parse_directive_fields(kv, node, support_timeout=not is_background))
    if _doc_version() >= 2:
        # v2: 적지 않은 대상은 '없음', 적지 않은 감지 방식은 '조건 선언을 따름'이다.
        if not explicit_target:
            item["target_type"] = "none"
            item["target_index"] = 0
        if item.get("target_type") != "action":
            item.pop("action_id", None)
        if "trigger_mode" not in kv:
            item.pop("trigger_mode", None)
    return item


def _parse_group_header(node):
    """`group "라벨":` - a purely visual container (see record_group_start/end in
    macro_core.py's split_record_action) with zero execution effect, used to show a split
    screen-recording's pieces as one labeled, collapsible unit in block mode. Structurally
    identical to how `when` opens a body, just with no condition/directive fields at all."""
    text = _require_colon(node.text, node.line_no)
    toks = _tokenize(text)[1:]  # after "group"
    if not toks or toks[0][0] != "str":
        raise ScriptParseError('형식: group "라벨":', node.line_no)
    return {"type": "record_group_start", "label": toks[0][1]}


_REPEAT_CLAUSE_RE = re.compile(r"(?<!\S)repeat=(\S+)")


def _extract_repeat_clause(text, line_no):
    """Pulls an optional trailing `repeat=N` clause off an action-statement line (e.g. `click
    "이름" at (10, 20) repeat=4`) before handing the rest of the line to the verb's own parser,
    so any action verb can opt into a per-step repeat count (see automouse_step_repeat in
    blocks.js) without every dedicated parser needing to know about it. This is a *per-step*
    repeat (loop_mode/loop_count on the cycle step) - distinct from the bare `repeat N` (no `=`)
    clause on cycle/sequence/run-cycle headers, which repeats the whole block."""
    if _doc_version() >= 2:
        # v2: 따옴표 안(글자·raw_action의 JSON)에 우연히 든 "repeat=" 글자를 옵션으로 읽지 않는다.
        m = _REPEAT_CLAUSE_RE.search(_mask_quoted(text))
    else:
        m = _REPEAT_CLAUSE_RE.search(text)
    if not m:
        return text, "once", 1, 60.0, "s"
    raw = text[m.start(1):m.end(1)]
    if raw.startswith("duration:"):
        duration, unit = _parse_time(raw.split(":", 1)[1], line_no, "repeat duration")
        stripped = (text[:m.start()] + text[m.end():]).rstrip()
        return stripped, "duration", 1, duration, unit
    try:
        count = int(raw)
    except ValueError:
        raise ScriptParseError(f"repeat 횟수가 정수가 아닙니다: {raw}", line_no)
    if count < 1:
        raise ScriptParseError(f"repeat 횟수는 1 이상이어야 합니다: {count}", line_no)
    stripped = (text[:m.start()] + text[m.end():]).rstrip()
    return stripped, "count", count, 60.0, "s"


def _mask_quoted(text):
    """따옴표 안 글자를 같은 길이의 x로 가린다(위치는 그대로) - 옵션 찾기가 글자 안을 보지 않게."""
    return re.sub(r'"(?:[^"\\]|\\.)*"', lambda m: '"' + "x" * (len(m.group(0)) - 2) + '"', text)


_ACTION_FLAG_FIELDS = {
    # 스크립트에 적는 말 : (액션 필드, 켰을 때의 값)
    "background": ("input_mode", "background"),   # 커서를 안 움직이고 창에 직접 전송
    "relative": ("coord_space", "relative"),      # 좌표가 화면이 아니라 창 기준
}


# 경고 문장에 쓰는 말(액션 칸 이름 -> 사람이 아는 말)
_ACTION_FIELD_WORDS = {
    "coords": "좌표", "coord_space": "relative 표시", "input_mode": "background 표시",
    "key": "키", "modifiers": "보조키", "type": "동작 종류", "drag_duration": "드래그 시간",
    "retry_enabled": "재시도", "retry_cond_index": "재시도 조건", "retry_max": "재시도 횟수",
    "retry_timeout": "재시도 시간", "retry_timeout_unit": "재시도 시간", "retry_expect": "재시도 판정",
    "retry_on_fail": "재시도 실패 시 동작", "text": "텍스트", "path": "경로", "args": "인자",
}
_FLAG_OFF_MEANING = {
    "relative": "좌표를 창 기준이 아니라 화면 전체 기준으로 읽습니다",
    "background": "커서를 실제로 움직이는 보통 입력이 됩니다",
}


def _visible_action_fields(spec, flag_fields, retry=None):
    """줄에 눈에 보이게 적힌 액션 값. 표시어는 '없음'도 값으로 넣는다(빠진 것도 적힌 것이다)."""
    visible = dict(spec)
    for _word, (field, value) in _ACTION_FLAG_FIELDS.items():
        visible[field] = flag_fields.get(field, f"<{field} 없음>")
    if retry is not None:
        visible.update(retry)
    return visible


def _extract_action_flags(text):
    """액션 문장 끝의 `background` / `relative` 표시를 떼어내고 그 뜻을 dict으로 돌려준다.

    `repeat=N`과 같은 자리에서 같은 방식으로 처리한다 - 액션 종류마다 파서를 고치지 않고
    모든 동사(click/drag/key/...)가 한 번에 이 표시를 쓸 수 있게 하려는 것이다.

    **이 둘이 빠져 있으면 조용한 데이터 손실이 난다.** 배경 입력 액션은 커서를 움직이는
    보통 클릭이 되고, 창 기준 좌표는 화면 절대 좌표로 해석돼 엉뚱한 곳을 누른다.
    """
    fields, remaining = {}, text.rstrip()
    while True:
        match = re.search(r"\s+(background|relative)\s*$", remaining)
        if not match:
            break
        key, value = _ACTION_FLAG_FIELDS[match.group(1)]
        fields[key] = value
        remaining = remaining[:match.start()].rstrip()
    return remaining, fields


def _format_action_flags(action):
    """위의 반대. 액션에 그 설정이 있으면 문장 끝에 붙일 문자열을 만든다."""
    out = ""
    for word, (field, value) in _ACTION_FLAG_FIELDS.items():
        if action.get(field) == value:
            out += f" {word}"
    return out


def _parse_cycle_steps(child_nodes, build):
    """Parses the body of a `cycle "...":` block (or a `when`/`group` block's nested body) into a
    flat list of step dicts: plain action steps (folding a following `wait` line into the
    preceding step's interval, exactly mirroring frontend/blocks.js's flattenBodyToSteps),
    standalone `var` statements, `when` trigger blocks (recursively flattened, closed with a
    trigger_end marker), and `group` visual containers (closed with a record_group_end marker)."""
    steps = []
    i = 0
    while i < len(child_nodes):
        node = child_nodes[i]
        verb = _leading_word(node.text)

        # `off <문장>` = 지우지 않고 잠깐 꺼둔 스텝(고급 모드의 🚫 토글, 블록 모드의 "블록
        # 비활성화"와 같은 것). 그 한 줄에만 적용된다 - `off when:`은 트리거 자체만 끄고,
        # 그 안의 줄들은 각자 자기 `off`를 달고 있어야 한다(블록 모드가 그렇게 내보낸다).
        disabled = False
        if verb == "off":
            disabled = True
            node.text = node.text.lstrip()[len("off"):].lstrip()
            # _leading_word는 빈 문자열에서 IndexError를 내므로 반드시 먼저 막는다
            if not node.text:
                raise ScriptParseError('"off" 다음에 끌 명령이 있어야 합니다. 예: off 좌클릭 "버튼"', node.line_no)
            verb = _leading_word(node.text)

        def _mark(step):
            if disabled:
                step["enabled"] = False   # 활성은 필드를 안 넣는다(이 문법을 모르는 옛 파일과 같은 모양)
            else:
                step.pop("enabled", None)
            return step

        if verb == "wait" and _is_wait_until(node):
            _require_v2("wait until", node.line_no)
            with _statement_scope(build, node.line_no, "wait until"):
                trig_step = _parse_flat_when(node, build, 2)
            steps.append(_mark(trig_step))
            steps.append({"type": "trigger_end"})
            i += 1
            continue
        if verb == "when" and build.version >= 2 and not node.text.rstrip().endswith(":"):
            # v2의 한 줄 when = wait until(옛 이름). 몸체가 있는 블록형 when도 그대로 읽는다.
            with _statement_scope(build, node.line_no, "when"):
                trig_step = _parse_flat_when(node, build, 1)
            steps.append(_mark(trig_step))
            steps.append({"type": "trigger_end"})
            i += 1
            continue
        if verb == "wait":
            raise ScriptParseError('"wait"는 바로 위 액션 다음에만 올 수 있습니다.', node.line_no)
        if verb == "when":
            with _statement_scope(build, node.line_no, "when"):
                trig_step = _parse_when_header(node, build)
            steps.append(_mark(trig_step))
            steps.extend(_parse_cycle_steps(node.children, build))
            steps.append({"type": "trigger_end"})
            i += 1
            continue
        if verb == "group":
            steps.append(_mark(_parse_group_header(node)))
            steps.extend(_parse_cycle_steps(node.children, build))
            steps.append({"type": "record_group_end"})
            i += 1
            continue
        if verb == "var":
            with _statement_scope(build, node.line_no, "var"):
                steps.append(_mark(_parse_var_statement(node)))
            i += 1
            continue
        if verb == "find_click":
            parser = lambda n: _parse_find_click(n, build)   # build(assets_dir)가 필요한 유일한 액션
        else:
            parser = _ACTION_STATEMENT_PARSERS.get(verb)
        if parser is None:
            raise ScriptParseError(f'사이클 안에서 알 수 없는 명령입니다: "{verb}"', node.line_no)
        original_text = node.text
        with _statement_scope(build, node.line_no, verb):
            node.text, preserved_step = _extract_preserve(
                node.text, node.line_no, "step preserve")
            (node.text, step_loop_mode, step_loop_count, step_loop_duration,
             step_loop_duration_unit) = _extract_repeat_clause(node.text, node.line_no)
            node.text, flag_fields = _extract_action_flags(node.text)
            try:
                name, spec = parser(node)
                spec.update(flag_fields)   # background / relative
            finally:
                node.text = original_text
            _check_encoding_option(spec)
            # `retry`는 `wait`과 같이 액션 **다음 줄**에만 온다. 다만 wait은 스텝(그 자리에서의
            # 타이밍)에 붙고, retry는 액션 자체에 붙는다 - 그래서 ensure_action보다 먼저 읽어
            # spec에 합쳐야 같은 액션을 여러 곳에서 써도 설정이 따라간다.
            retry_fields = {"retry_enabled": False}   # 줄이 없으면 '재시도 없음'이 보이는 값이다
            if i + 1 < len(child_nodes) and _leading_word(child_nodes[i + 1].text) == "retry":
                retry_fields = _parse_retry(child_nodes[i + 1], build)
                spec.update(retry_fields)
                i += 1
            if verb == "raw_action":
                visible = dict(spec)           # raw_action은 스펙 전체가 보이는 값이다
            else:
                visible = _visible_action_fields(spec, flag_fields, retry_fields)

            action_id = build.ensure_action(name, spec, line_no=node.line_no, visible=visible)
            # 대기 줄이 없으면 사이클의 step_wait(v2), 없으면 1초.
            wait_fields = (dict(build._step_wait_default) if build._step_wait_default
                           else {"interval_mode": "fixed", "interval": 1.0, "interval_unit": "s"})
            if (i + 1 < len(child_nodes) and _leading_word(child_nodes[i + 1].text) == "wait"
                    and not _is_wait_until(child_nodes[i + 1])):
                wait_fields = _parse_wait(child_nodes[i + 1])
                i += 1
        step = copy.deepcopy(preserved_step or {})
        step["action_id"] = action_id
        if preserved_step is None:
            step.update(_DEFAULT_STEP_TIMING)

        parsed_wait = dict(_DEFAULT_STEP_TIMING)
        parsed_wait.update(wait_fields)
        if preserved_step is None or _wait_signature(step) != _wait_signature(parsed_wait):
            for key in _STEP_WAIT_FIELDS:
                step.pop(key, None)
            step.update({k: v for k, v in parsed_wait.items() if k in _STEP_WAIT_FIELDS})

        parsed_loop = {
            "loop_mode": step_loop_mode,
            "loop_count": step_loop_count,
            "loop_duration": step_loop_duration,
            "loop_duration_unit": step_loop_duration_unit,
        }
        if preserved_step is None or _loop_signature(step) != _loop_signature(parsed_loop):
            for key in _STEP_LOOP_FIELDS:
                step.pop(key, None)
            step.update(parsed_loop)
        if not disabled:
            step.pop("enabled", None)
        steps.append(_mark(step))
        i += 1
    return steps


def _require_colon(text, line_no):
    """Block headers (cycle/sequence/...) must end with ':' since they have an indented body -
    strips it off before tokenizing the rest, and errors clearly if it's missing (a very easy
    typo for a human or agent to make)."""
    text = text.rstrip()
    if not text.endswith(":"):
        raise ScriptParseError('블록을 여는 줄은 ":"로 끝나야 합니다(아래에 들여쓴 내용이 옵니다).', line_no)
    return text[:-1].rstrip()


def _parse_cycle_header(node):
    header_text, preserved = _extract_preserve(node.text, node.line_no, "cycle preserve")
    toks = _tokenize(_require_colon(header_text, node.line_no))[1:]
    if not toks or toks[0][0] != "str":
        raise ScriptParseError('형식: cycle "이름" [repeat N|duration Xs]:', node.line_no)
    name = toks[0][1]
    # 시간으로 반복하지 않는 사이클의 '기억해 둔 시간': v2는 앱이 새 사이클에 넣는 값(1초)과 같게 둔다
    # (실행에 쓰이지 않는 값이다 - 엔진도 칸이 없으면 1초로 본다).
    loop_mode, loop_count, loop_duration = "once", 1, (1.0 if _doc_version() >= 2 else 60.0)
    for_each = {}

    # 창 바인딩(window=/process=/align=)은 repeat 뒤에 순서 상관없이 붙을 수 있으므로
    # 먼저 걷어내고 나머지로 repeat을 해석한다.
    # `=` 있는 낱말만 옵션이다. repeat/duration/숫자 같은 나머지 낱말은 아래 `rest`가 직접 읽고,
    # 모르는 낱말은 거기서 형식 오류가 된다.
    kv, _flags = _parse_kv_words([t[1] for t in toks[1:] if t[0] == "word" and "=" in t[1]])
    window_binding = _parse_window_binding(kv)
    _FOR_EACH_KEYS = ("each", "as", "index")
    v2_keys = ("step_wait", "order", "pause") if _doc_version() >= 2 else ()
    rest = [t for t in toks[1:]
            if not (t[0] == "word"
                    and t[1].split("=")[0] in ("window", "process", "align") + _FOR_EACH_KEYS + v2_keys)]
    v2_options = _parse_cycle_v2_options(kv, node) if v2_keys else {}

    # 🔁 `each="목록변수"`가 있으면 목록마다 반복이다. repeat과 함께 쓸 수 없다 -
    # "3번 반복"과 "항목마다 반복"은 서로 다른 답을 주는 지시라, 둘 다 적히면 어느 쪽을
    # 따랐는지 알 수 없는 매크로가 된다.
    if kv.get("each"):
        if rest:
            raise ScriptParseError(
                "each=와 repeat은 함께 사용할 수 없습니다 — 목록마다 반복할지 정해진 횟수만큼"
                " 반복할지 하나만 선택하세요.", node.line_no)
        loop_mode = "for_each"
        for_each["for_each_var"] = kv["each"]
        if kv.get("as"):
            for_each["for_each_item_var"] = kv["as"]
        if kv.get("index"):
            for_each["for_each_index_var"] = kv["index"]
    elif kv.get("as") or kv.get("index"):
        raise ScriptParseError(
            'as=/index=는 each="목록변수"와 함께 사용해야 합니다.', node.line_no)

    if rest:
        if rest[0] != ("word", "repeat") or len(rest) < 2 or rest[1][0] != "word":
            raise ScriptParseError('형식: cycle "이름" [repeat N|duration Xs] [window="제목"]:', node.line_no)
        if rest[1][1] == "duration":
            if len(rest) < 3 or rest[2][0] != "word":
                raise ScriptParseError('형식: cycle "이름" repeat duration Xs:', node.line_no)
            loop_mode = "duration"
            loop_duration, duration_unit = _parse_time(rest[2][1], node.line_no, "duration")
            if v2_keys:
                v2_options["loop_duration_unit"] = duration_unit
            _note_unread_tokens(rest[3:])
        else:
            loop_mode = "count"
            try:
                loop_count = int(rest[1][1])
            except ValueError:
                raise ScriptParseError(f"repeat 횟수가 정수가 아닙니다: {rest[1][1]}", node.line_no)
            _note_unread_tokens(rest[2:])
    return name, loop_mode, loop_count, loop_duration, window_binding, preserved, for_each, v2_options


_FOR_EACH_FIELDS = ("for_each_var", "for_each_item_var", "for_each_index_var")


def _apply_for_each(cyc, loop_mode, for_each):
    """🔁 목록마다 반복 설정을 사이클에 반영한다.

    반복 방식을 목록이 **아닌** 것으로 바꿨으면 관련 칸을 지운다. 남겨두면 저장 파일에
    쓰이지 않는 설정이 계속 따라다니고, 나중에 다시 목록 반복으로 바꿨을 때 예전에 쓰던
    변수 이름이 조용히 되살아난다."""
    if loop_mode == "for_each":
        cyc.update(for_each or {})
    else:
        for field in _FOR_EACH_FIELDS:
            cyc.pop(field, None)


def _parse_run_cycle(node, build, fallback=None):
    raw_text, preserved = _extract_preserve(node.text, node.line_no, "run cycle preserve")
    toks = _tokenize(raw_text)[1:]  # after "run"
    if not toks or toks[0] != ("word", "cycle") or len(toks) < 2 or toks[1][0] != "str":
        raise ScriptParseError('형식: run cycle "이름" [repeat N] [wait Xs] [then_wait Xs]', node.line_no)
    name = toks[1][1]
    if name not in build._cycle_name_to_index:
        raise ScriptParseError(f'"{name}" 사이클이 정의되어 있지 않습니다(먼저 cycle "{name}": 블록을 만드세요).'
                               + _ambiguity_hint(build._cycle_name_to_index, name), node.line_no)
    idx = build._cycle_name_to_index[name]
    v2 = _doc_version() >= 2
    var_fields = None
    if v2:
        # `var 이름 += 1`(또는 `:= 수식`)은 줄 끝에 온다 - 매 바퀴 실행이 끝날 때마다 적용된다.
        match = _V2_VAR_CLAUSE_RE.search(_mask_quoted(raw_text))
        if match:
            var_fields = _parse_var_statement(_Node(node.line_no, "var " + raw_text[match.start(1):]))
            raw_text = raw_text[:match.start()]
            toks = _tokenize(raw_text)[1:]
    words = [t[1] for t in toks[2:] if t[0] == "word"]
    if preserved is None and fallback is not None:
        old = fallback(("cycle", idx))
        if old is not None:
            preserved = {k: v for k, v in old.items() if k != "cycle_index"}
    item = copy.deepcopy(preserved or {
        "interval": 0.0, "interval_mode": "fixed", "interval_unit": "s",
        "loop_mode": "once", "loop_count": 1,
        "loop_duration": 60.0, "loop_duration_unit": "s",
    })
    item.update({"type": "cycle", "cycle_index": idx})
    has_repeat = "repeat" in words
    has_wait = "wait" in words
    if "then_wait" not in words:
        item.pop("after_loop_wait", None)     # 글에서 지웠으면 없음 - preserve=의 옛 값이 되살아나면 안 된다
    if preserved is not None and not has_repeat:
        item["loop_mode"] = "once"
        item["loop_count"] = 1
    # A fixed positive gap is visible in generated text, so removing it means zero. Random and
    # sequence gaps have no compact readable syntax yet and remain solely in preserve= metadata.
    if (preserved is not None and not has_wait
            and item.get("interval_mode", "fixed") == "fixed"
            and _seconds_value(item.get("interval", 0), item.get("interval_unit", "s")) > 0):
        item["interval"] = 0.0
        item["interval_unit"] = "s"
    j = 0
    while j < len(words):
        if words[j] == "repeat":
            j += 1
            if j >= len(words):
                raise ScriptParseError("repeat 뒤에 횟수가 필요합니다.", node.line_no)
            if words[j] == "duration":
                j += 1
                if j >= len(words):
                    raise ScriptParseError("repeat duration 뒤에 시간이 필요합니다.", node.line_no)
                duration, duration_unit = _parse_time(words[j], node.line_no, "repeat duration")
                old_seconds = _seconds_value(
                    item.get("loop_duration", 60), item.get("loop_duration_unit", "s"))
                item["loop_mode"] = "duration"
                if preserved is None or old_seconds != _seconds_value(duration, duration_unit):
                    item["loop_duration"] = duration
                    item["loop_duration_unit"] = duration_unit
            else:
                item["loop_mode"] = "count"
                try:
                    item["loop_count"] = int(words[j])
                except ValueError:
                    raise ScriptParseError(f"repeat 횟수가 정수가 아닙니다: {words[j]}", node.line_no)
        elif words[j] == "then_wait":
            # 되풀이가 다 끝난 뒤 한 번 기다리기(바퀴마다 쉬는 wait와 다르다).
            j += 1
            if j >= len(words):
                raise ScriptParseError("then_wait 뒤에 시간이 필요합니다.", node.line_no)
            value, unit = _parse_time(words[j], node.line_no, "then_wait")
            seconds = _seconds_value(value, unit)
            if seconds > 0:
                item["after_loop_wait"] = seconds
            else:
                item.pop("after_loop_wait", None)
        elif words[j] == "wait" and v2 and j + 1 < len(words) and (
                words[j + 1] in ("random", "sequence") or words[j + 1].startswith("expr=")):
            # v2: 사이클 스텝의 wait와 같은 문법(무작위·수열·수식) - 다음 repeat 전까지가 대기 설명이다.
            k = j + 1
            while k < len(words) and words[k] != "repeat":
                k += 1
            item.update(_parse_wait(_Node(node.line_no, "wait " + " ".join(words[j + 1:k]))))
            j = k - 1
        elif words[j] == "wait":
            j += 1
            if j >= len(words):
                raise ScriptParseError("wait 뒤에 시간이 필요합니다.", node.line_no)
            value, unit = _parse_time(words[j], node.line_no, "wait")
            if preserved is None or _wait_signature(item) != ("fixed", _seconds_value(value, unit)):
                item["interval"] = value
                item["interval_mode"] = "fixed"
                item["interval_unit"] = unit
        else:
            raise ScriptParseError(f'run cycle의 알 수 없는 옵션입니다: "{words[j]}"', node.line_no)
        j += 1
    _expect_no_body(node)
    if v2:
        # v2 본문이 이 자리의 대기·변수 조작을 모두 말한다 - 적지 않았으면 '없음'이다.
        if not has_wait:
            item.update({"interval_mode": "fixed", "interval": 0.0, "interval_unit": "s"})
        for key in _VAR_EDIT_KEYS:
            item.pop(key, None)
        if var_fields:
            item.update({k: v for k, v in var_fields.items() if k in _VAR_EDIT_KEYS})
    return item


def _parse_sequence_header(node):
    """(반복 방식, 횟수, 시간, 시간 단위)."""
    toks = _tokenize(_require_colon(node.text, node.line_no))[1:]
    loop_mode, loop_count, loop_duration, duration_unit = "infinite", 1, 60.0, "s"
    if toks:
        if toks[0] != ("word", "repeat") or len(toks) < 2 or toks[1][0] != "word":
            raise ScriptParseError('형식: sequence [repeat infinite|N|duration Xs]:', node.line_no)
        if toks[1][1] == "infinite":
            loop_mode = "infinite"
            _note_unread_tokens(toks[2:])
        elif toks[1][1] == "duration":
            if len(toks) < 3 or toks[2][0] != "word":
                raise ScriptParseError('형식: sequence repeat duration Xs:', node.line_no)
            loop_mode = "duration"
            loop_duration, duration_unit = _parse_time(toks[2][1], node.line_no, "duration")
            _note_unread_tokens(toks[3:])
        else:
            loop_mode = "count"
            try:
                loop_count = int(toks[1][1])
            except ValueError:
                raise ScriptParseError(f"repeat 횟수가 정수가 아닙니다: {toks[1][1]}", node.line_no)
            _note_unread_tokens(toks[2:])
    return loop_mode, loop_count, loop_duration, duration_unit


def _parse_state_statement(node, build):
    """Read generated top-level state that has no natural place in the executable DSL."""
    toks = _tokenize(node.text)[1:]
    kv, _flags = _parse_kv_words([t[1] for t in toks if t[0] == "word"])
    if "data" in kv:
        preserved = _decode_json_b64(kv["data"], node.line_no, "state")
        if not isinstance(preserved, dict):
            raise ScriptParseError("state data는 JSON 객체여야 합니다.", node.line_no)
        build.schema_version = preserved.get("schema_version", build.schema_version)
        build.global_monitors = preserved.get("global_monitors", build.global_monitors)
        build.global_cycle_order = preserved.get("global_cycle_order", build.global_cycle_order)
        build.global_cycles = preserved.get("global_cycles", build.global_cycles)
        build.global_loop_mode = preserved.get("global_loop_mode", build.global_loop_mode)
        build.global_loop_count = preserved.get("global_loop_count", build.global_loop_count)
        build.global_loop_duration = preserved.get(
            "global_loop_duration", build.global_loop_duration)
        build.global_loop_duration_unit = preserved.get(
            "global_loop_duration_unit", build.global_loop_duration_unit)
        build._run_hint = _run_hint_from(preserved) or build._run_hint
    build.hide_overlay = _bool_option(kv, "hide_overlay", node, build.hide_overlay)
    build.use_antiban = _bool_option(kv, "use_antiban", node, build.use_antiban)
    build.stop_on_user_input = _bool_option(kv, "stop_on_user_input", node, build.stop_on_user_input)
    build.takeover_pause = _bool_option(kv, "takeover_pause", node, build.takeover_pause)
    build.yield_to_others = _bool_option(kv, "yield_to_others", node, build.yield_to_others)
    build.skip_run_options_prompt = _bool_option(
        kv, "skip_run_options_prompt", node, build.skip_run_options_prompt)
    if "current_cycle" in kv:
        try:
            build.current_cycle_idx = max(0, int(kv["current_cycle"]))
        except ValueError:
            raise ScriptParseError("current_cycle은 0 이상의 정수여야 합니다.", node.line_no)
    _expect_no_body(node)


def _parse_global_variable(node, build):
    toks = _tokenize(node.text)[1:]
    if not toks or toks[0][0] != "str":
        raise ScriptParseError('형식: variable "이름" value=숫자 [initial=숫자]', node.line_no)
    name = toks[0][1]
    kv, _flags = _parse_kv_words([t[1] for t in toks[1:] if t[0] == "word"])
    if "per_pc" in _flags:
        build.per_pc_variables.append(name)
    # 글자 변수는 value= 대신 text=로 적는다. 하나로 합쳐 두면 value="123"이 숫자인지
    # 글자인지 읽는 쪽이 추측해야 하고, 그 추측은 언젠가 틀린다(전화번호 앞의 0이 사라진다).
    if "initial" in kv and "initial_text" in kv:
        raise ScriptParseError("variable의 시작값은 initial=(숫자)와 initial_text=(텍스트) 중 하나만 입력합니다.",
                               node.line_no)
    if "text" in kv:
        build.variables[name] = kv["text"]
    elif "value" not in kv:
        raise ScriptParseError(
            'variable에는 value=(숫자) 또는 text=(텍스트)가 필요합니다.', node.line_no)
    else:
        try:
            build.variables[name] = float(kv["value"])
        except ValueError:
            raise ScriptParseError("variable의 value/initial은 숫자여야 합니다.", node.line_no)
    # 시작값은 지금 값과 종류가 달라도 된다(글자 변수에 숫자를 담은 채 저장한 매크로 - writer 주석 참고).
    if "initial_text" in kv:
        build.variable_initial[name] = kv["initial_text"]
    elif "initial" in kv:
        try:
            build.variable_initial[name] = float(kv["initial"])
        except ValueError:
            raise ScriptParseError("variable의 value/initial은 숫자여야 합니다.", node.line_no)
    else:
        # 따로 적지 않았으면 적은 값이 시작값이다. 예전엔 비워 둬서, AI가 만든 작업(.ams)은 변수 표의 '초기값'이
        # 늘 지금 값을 따라 움직였고, 한 번 돌리고 저장하면 처음 값이 영영 사라졌다(2026-11-07 사용자 입장 디버깅).
        build.variable_initial[name] = build.variables[name]
    _expect_no_body(node)


def _parse_input_statement(node, build):
    """`input "이름" type=text|number|boolean|secret (required | default=값) [note="설명"]` (v2, 4.0b).

    매크로가 실행 전에 받아야 하는 값의 선언이다. 규칙(형식·required/default 중 하나·비밀
    기본값 금지·이름)은 workflow_inputs가 정한다 - 파서·저장소·실행기가 같은 규칙을 쓴다."""
    import workflow_inputs as wi
    toks = _tokenize(node.text)[1:]
    if not toks or toks[0][0] != "str":
        raise ScriptParseError(
            '형식: input "이름" type=text|number|boolean|secret (required | default=값) [note="설명"]',
            node.line_no)
    name = toks[0][1]
    extra = [t for t in toks[1:] if t[0] != "word"]
    if extra:
        raise ScriptParseError(f'input "{name}" 줄에 알 수 없는 값이 있습니다', node.line_no)
    kv, flags = _parse_kv_words([t[1] for t in toks[1:]])
    raw = {"name": name, "type": kv.get("type"), "required": "required" in flags}
    if "default" in kv:
        text = kv["default"]
        type_name = raw["type"]
        if type_name == "number":
            try:
                raw["default"] = float(text)
            except ValueError:
                raise ScriptParseError(f'input "{name}"의 기본값은 숫자여야 합니다: {text}', node.line_no)
        elif type_name == "boolean":
            word = str(text).strip().casefold()
            if word not in _TRUE_WORDS | _FALSE_WORDS:
                raise ScriptParseError(f'input "{name}"의 기본값은 on 또는 off여야 합니다: {text}', node.line_no)
            raw["default"] = word in _TRUE_WORDS
        else:
            raw["default"] = text
    if "note" in kv:
        raw["note"] = kv["note"]
    try:
        decl = wi.normalize_declaration(raw)
    except wi.InputDeclarationError as exc:
        raise ScriptParseError(str(exc), node.line_no)
    if any(d["name"] == name for d in build.inputs):
        raise ScriptParseError(f'입력 이름이 겹칩니다: "{name}"', node.line_no)
    build.inputs.append(decl)
    build._input_lines[name] = node.line_no
    _expect_no_body(node)


def _check_input_conflicts(build):
    """입력 선언이 이 매크로의 변수·스스로 채우는 이름과 부딪히는가(문서 전체를 읽은 뒤에만 알 수 있다)."""
    if not build.inputs:
        return
    import workflow_inputs as wi
    from macro_core import ENGINE_PROVIDED_VARIABLES
    state = build.to_dict()
    for name, message in wi.conflicts(
            build.inputs, variables=dict(build.variables),
            filled_names=macro_filled_variable_names(state), engine_names=ENGINE_PROVIDED_VARIABLES):
        raise ScriptParseError(message, build._input_lines.get(name, 1))


def parse_script(text, assets_dir=None, warnings=None):
    """Parses Ornel Script text into a dict shaped exactly like MacroEngine.save_to_file()'s
    output. Raises ScriptParseError (with a 1-indexed line number) on any syntax problem.

    `assets_dir`, if given, is where `ref="foo.png"` image-condition references are read from
    (see _parse_condition) - required only if the script actually contains an image condition
    with a `ref=`.

    Script-A scope: `cycle "name" [repeat N]:` bodies of click/right_click/middle_click/drag/
    scroll/key/multi + a trailing fixed `wait Ns`, and one `sequence [repeat infinite|N]:` block
    of `run cycle "name" [repeat N] [wait Xs]` lines.
    Script-B scope adds: `condition "name" image|text|variable|time ...` declarations, `when
    "name" [timeout=Ns] [on_timeout=...] [after=...]:` cycle-internal trigger blocks (nested
    bodies via trigger_end), and standalone `var name (=|+=|-=) value` statements.
    Script-C scope adds: `sequence repeat duration Xs:` (in addition to infinite/N), and
    `when "name" ...` (foreground, blocking) / `watch "name" ...` (background, reflex) trigger
    statements inside `sequence:` - single-line, since a global_sequence item has no nested-body
    concept the way a cycle-internal trigger does. Also adds `group "label":` - a purely visual,
    zero-effect container (see split_record_action in macro_core.py) for showing a split
    screen-recording's pieces as one labeled unit in block mode.
    Script-D scope (full-coverage cleanup) adds: `wait random min=Xs max=Ys` / `wait sequence
    type=arithmetic|geometric|custom [start=X] [step=Y] [values="a,b,c"]` (cycle-step wait only -
    randomizing a `run cycle ... wait` gap is rarer and still fixed-only); `regions [(x1,y1,x2,y2)
    ...]` on image/text conditions; the `change_order` (order=/order_loop=) and `sequence`
    (tasks=<base64 JSON>/after_seq=) trigger directives everywhere `after=`/`on_timeout=` appear;
    `target=cycle|action target_name="..."` and `trigger_mode=` on sequence-level `when`/`watch`;
    `raw_action "name" type=<t> data=<base64 JSON>` - an escape hatch for a multi-click with
    per-point button/key/drag/duration customization, or a screen-recorded ("record") action -
    rather than inventing bespoke syntax for every per-point detail (see generate_script's
    _is_simple_multi/_format_raw_action_line for exactly when this kicks in); and an optional
    `repeat=N` clause on any action statement (e.g. `click "이름" at (10, 20) repeat=4`), a
    per-step repeat count (loop_mode/loop_count) mirroring blocks.js's automouse_step_repeat
    sibling block - distinct from the whole-block `repeat N` (no `=`) on cycle/sequence/run-cycle
    headers.
    Full-state metadata adds top-level `state`, `variable`, and `action` declarations plus compact
    `preserve=` payloads. These keep engine-only fields and stable IDs without making the readable
    part of each statement opaque; visible tokens take precedence when the user edits them.
    """
    tree, version = _prepare_document(text)
    with _document(version):
        return _parse_document(tree, version, assets_dir, warnings)


def _parse_document(tree, version, assets_dir=None, warnings=None):
    """parse_script의 본문 - 형식 번호가 정해진 뒤 문서를 읽는다."""
    build = _BuildState()
    build.assets_dir = assets_dir   # find_click의 images [...]를 읽을 때 쓴다
    build.version = version

    cycle_nodes = [n for n in tree if _leading_word(n.text) == "cycle"]
    sequence_nodes = [n for n in tree if _leading_word(n.text) == "sequence"]
    condition_nodes = [n for n in tree if _leading_word(n.text) == "condition"]
    state_nodes = [n for n in tree if _leading_word(n.text) == "state"]
    action_nodes = [n for n in tree if _leading_word(n.text) == "action"]
    variable_nodes = [n for n in tree if _leading_word(n.text) == "variable"]
    settings_nodes = [n for n in tree if _leading_word(n.text) == "settings"]
    meta_nodes = [n for n in tree if _leading_word(n.text) in ("meta", "keep")]
    known_top_verbs = {"cycle", "sequence", "condition", "state", "action", "variable", "version",
                       *_V2_ONLY_TOP}
    for n in tree:
        verb = _leading_word(n.text)
        if verb not in known_top_verbs:
            raise ScriptParseError(
                f'최상위에 올 수 없는 명령입니다: "{verb}" '
                f'(state, variable, action, cycle, sequence, condition만 가능'
                f'{" + v2의 settings, input, meta, keep" if version >= 2 else ""})', n.line_no)
        if verb in _V2_ONLY_TOP:
            _require_v2(verb, n.line_no)
    if len(settings_nodes) > 1:
        raise ScriptParseError("settings 문장은 하나만 있을 수 있습니다.", settings_nodes[1].line_no)
    if settings_nodes and state_nodes:
        raise ScriptParseError("state와 settings를 함께 사용할 수 없습니다 — v2에서는 settings만 사용하세요.",
                               settings_nodes[0].line_no)
    if len(sequence_nodes) > 1:
        raise ScriptParseError("sequence 블록은 하나만 있을 수 있습니다.", sequence_nodes[1].line_no)
    if len(state_nodes) > 1:
        raise ScriptParseError("state 문장은 하나만 있을 수 있습니다.", state_nodes[1].line_no)

    if state_nodes:
        with _statement_scope(build, state_nodes[0].line_no, "state"):
            _parse_state_statement(state_nodes[0], build)
    if settings_nodes:
        with _statement_scope(build, settings_nodes[0].line_no, "settings"):
            _parse_settings_statement(settings_nodes[0], build)

    for node in variable_nodes:
        with _statement_scope(build, node.line_no, "variable"):
            _parse_global_variable(node, build)

    for node in [n for n in tree if _leading_word(n.text) == "input"]:
        with _statement_scope(build, node.line_no, "input"):
            _parse_input_statement(node, build)

    # Conditions are parsed first (and fully, including their own name registration) so that
    # `when "이름":` inside a cycle body - parsed further below - can resolve the reference
    # regardless of whether the condition was declared before or after that cycle in the file.
    for node in condition_nodes:
        with _statement_scope(build, node.line_no, "condition"):
            _parse_condition(node, build, assets_dir)

    # Register the complete action pool before cycle bodies are parsed. This preserves recorded
    # actions that are not in a cycle yet and keeps action_order stable for agent composition.
    for node in action_nodes:
        with _statement_scope(build, node.line_no, "action"):
            _patch_action(node, build)

    # Pass 1: register cycle names/indices up front so `run cycle "X"` can reference a cycle
    # defined later in the file too (matches how the engine itself has no ordering requirement).
    for i, node in enumerate(cycle_nodes):
        name = _parse_cycle_header(node)[0]
        if name in build._cycle_name_to_index:
            raise ScriptParseError(f'사이클 이름이 중복되었습니다: "{name}"', node.line_no)
        build._cycle_name_to_index[name] = i

    for node in cycle_nodes:
        with _statement_scope(build, node.line_no, "cycle"):
            (name, loop_mode, loop_count, loop_duration, window_binding, preserved,
             for_each, v2_options) = _parse_cycle_header(node)
        build._step_wait_default = v2_options.get("step_wait")
        try:
            steps = _parse_cycle_steps(node.children, build)
        finally:
            build._step_wait_default = None
        cyc = _assemble_cycle(
            name, steps, loop_mode, loop_count, loop_duration, window_binding, preserved, for_each,
            loop_duration_unit=v2_options.get("loop_duration_unit", "s"))
        if build.version >= 2:
            _apply_cycle_v2(cyc, v2_options)
        build.cycles.append(cyc)

    if sequence_nodes:
        seq_node = sequence_nodes[0]
        with _statement_scope(build, seq_node.line_no, "sequence"):
            loop_mode, loop_count, loop_duration, duration_unit = _parse_sequence_header(seq_node)
        old_mode = build.global_loop_mode
        old_seconds = _seconds_value(
            build.global_loop_duration, build.global_loop_duration_unit)
        build.global_loop_mode = loop_mode
        # 횟수는 헤더가 실제로 횟수를 말할 때만 받는다. `repeat infinite`나
        # `repeat duration 30s`에는 횟수가 안 적히는데, 그때 헤더의 기본값 1을 그대로
        # 넣으면 사용자가 넣어둔 횟수가 지워진다 - 시간·무한으로 바꿔 두고 스크립트를 한 번
        # 다녀오면 "5회"가 "1회"로 돌아와 있었다. 값은 state의 preserve에 실려 오므로
        # 건드리지만 않으면 된다(바로 아래 duration이 원래부터 쓰던 방식과 같다).
        if loop_mode == "count" or not state_nodes:
            build.global_loop_count = loop_count
        if not state_nodes or old_mode != loop_mode or (
                loop_mode == "duration" and old_seconds != _seconds_value(loop_duration, duration_unit)):
            build.global_loop_duration = loop_duration
            build.global_loop_duration_unit = duration_unit
        for child in seq_node.children:
            verb = _leading_word(child.text)
            with _statement_scope(build, child.line_no, verb):
                if verb == "run":
                    build.global_sequence.append(_parse_run_cycle(child, build))
                elif verb == "wait" and _is_wait_until(child):
                    _require_v2("wait until", child.line_no)
                    build.global_sequence.append(_parse_sequence_trigger_statement(
                        _sequence_wait_until_node(child), build, is_background=False))
                elif verb == "when":
                    build.global_sequence.append(_parse_sequence_trigger_statement(child, build, is_background=False))
                elif verb == "watch":
                    build.global_sequence.append(_parse_sequence_trigger_statement(child, build, is_background=True))
                else:
                    raise ScriptParseError(f'sequence 안의 알 수 없는 명령입니다: "{verb}"', child.line_no)

    for node in meta_nodes:
        with _statement_scope(build, node.line_no, _leading_word(node.text)):
            _apply_meta_or_keep(node, build)
    if version >= 2:
        _finalize_names(build)
    _check_input_conflicts(build)

    if not build.cycles:
        # An empty script is valid (produces an empty macro), but the engine always keeps at
        # least one cycle around - mirror that so import behaves like a fresh clear_all.
        build.cycles.append({
            "name": "사이클 1", "actions": [], "loop_mode": "once", "loop_count": 1,
            "loop_duration": 1.0, "loop_duration_unit": "초",
        })

    if warnings is not None:
        warnings.extend(build.warnings)
    return build.to_dict()


def _assemble_cycle(name, steps, loop_mode, loop_count, loop_duration, window_binding,
                    preserved, for_each, keep_binding_if_absent=None, loop_duration_unit="s"):
    """사이클 머리줄에서 읽은 값과 보존 데이터를 합쳐 사이클 하나를 만든다.

    **전체 읽기(parse_script)와 부분 수정(patch_script)이 같은 이 함수를 쓴다.** 예전에는
    두 곳에 비슷한 코드가 따로 있어, 같은 글을 보내도 결과가 달랐다(부분 수정만 "1회" 사이클이
    기억해 둔 횟수를 1로 지웠다). 다른 점은 단 하나 - 부분 수정에서 `window=`를 빼면 기존 창
    바인딩을 지우지 않는다(keep_binding_if_absent).
    """
    cyc = copy.deepcopy(preserved or {})
    cyc.update({"name": name, "actions": steps})
    _apply_for_each(cyc, loop_mode, for_each)
    old_mode = cyc.get("loop_mode")
    old_seconds = _seconds_value(
        cyc.get("loop_duration", 60.0), cyc.get("loop_duration_unit", "s"))
    cyc["loop_mode"] = loop_mode
    # 횟수도 시간과 같은 원칙: 헤더가 횟수를 **말한 때**(repeat N)만 덮어쓴다. "1회" 사이클의
    # 헤더에는 횟수가 없는데 예전에는 1로 덮어써서, 고급 모드에서 기억해 둔 값(예: 3)이
    # 스크립트 모드를 한 번 다녀오기만 해도 사라졌다(나중에 "횟수 지정"으로 바꾸면 1이 나왔다).
    if preserved is None or loop_mode == "count" or "loop_count" not in cyc:
        cyc["loop_count"] = loop_count
    if preserved is None or old_mode != loop_mode or (
            loop_mode == "duration" and old_seconds != _seconds_value(loop_duration, loop_duration_unit)):
        cyc["loop_duration"] = loop_duration
        cyc["loop_duration_unit"] = loop_duration_unit
    # 안 쓰면 키 자체를 안 넣는다 - 이 문법을 모르는 옛 파일과 같은 모양이 된다.
    if window_binding:
        # **헤더가 실제로 말한 것만 덮어쓴다.** 바로 위 loop_* 처리와 같은 원칙인데
        # 여기만 통째로 갈아끼우고 있었다.
        #
        # 읽는 줄의 `align=`은 **정렬을 켰을 때만** 적힌다. 그래서 정렬을 잠시 꺼두면
        # 헤더에는 자리·크기가 없고, 통째로 갈아끼우면 저장해 둔 숫자가 기본값
        # (0,0,1280x720)으로 바뀐다. preserve=에는 정확한 값이 실려 있는데도 말이다.
        #
        # 그냥 숫자 몇 개가 아니다 - 창 정렬의 존재 이유가 "좌표를 잡았을 때와 같은
        # 크기로 창을 고정하는 것"이라, 다시 켤 때 크기가 달라지면 그 사이클의 상대
        # 좌표가 전부 어긋난다. JSON 저장은 이 값을 지키고 있었다.
        이전 = (preserved or {}).get("window_binding") if isinstance(preserved, dict) else None
        if isinstance(이전, dict):
            합친것 = dict(이전)
            합친것.update(window_binding)
            if not window_binding.get("align_enabled"):
                for 칸 in ("align_x", "align_y", "align_width", "align_height"):
                    if 칸 in 이전:
                        합친것[칸] = 이전[칸]
            cyc["window_binding"] = 합친것
        else:
            cyc["window_binding"] = window_binding
    elif isinstance(keep_binding_if_absent, dict):
        # 부분 수정의 유일한 예외: `window=`를 안 적었다고 기존 창 바인딩을 지우지 않는다(_patch_cycle 참고).
        cyc["window_binding"] = copy.deepcopy(keep_binding_if_absent)
    elif not (preserved and isinstance(preserved.get("window_binding"), dict)
              and not preserved["window_binding"].get("enabled")):
        cyc.pop("window_binding", None)
    original = (preserved or {}).get("name") if isinstance(preserved, dict) else None
    if original and _is_alias_of(name, original):
        cyc["name"] = original   # 글의 " (2)"는 구분용이었다 - 원래 이름으로 되돌린다
    return cyc


def _seed_build_from_state(build, base):
    """기존 매크로를 build에 그대로 얹는다(부분 수정의 출발점).

    **순서를 절대 바꾸지 않는다.** 사이클 스텝은 조건을 번호(`cond_index`)로, 전체 실행 순서는
    사이클을 번호(`cycle_index`)로 가리키기 때문에, 하나라도 자리를 옮기면 매크로가 조용히
    엉뚱한 것을 가리키게 된다. 그래서 아래 patch_script도 **제자리 교체**만 한다.
    """
    # **깊은 복사여야 한다.** 얕게 복사하면 안쪽 dict을 그대로 공유하게 되고,
    # ensure_action의 `self.actions[aid].update(spec)`가 **넘겨받은 원본까지 같이 고친다.**
    # 그러면 (1) 호출한 쪽의 상태가 몰래 바뀌고 (2) 전후 비교(diff_states)가 항상 "안 바뀜"으로
    # 나온다 - 미리보기가 아무것도 못 보여주게 된다. 실제로 그렇게 났던 버그다.
    # 문자열은 깊은 복사해도 같은 객체를 쓰므로 이미지 base64가 커도 비용은 붙지 않는다.
    build.schema_version = base.get("schema_version", 0)
    build.actions = copy.deepcopy(base.get("actions") or {})
    build.action_order = list(base.get("action_order") or list(build.actions.keys()))
    build.cycles = copy.deepcopy(base.get("cycles") or [])
    build.conditions = copy.deepcopy(base.get("conditions") or [])
    build.global_monitors = copy.deepcopy(base.get("global_monitors") or [])
    build.global_cycle_order = base.get("global_cycle_order", "")
    build.global_cycles = copy.deepcopy(base.get("global_cycles") or [])
    build.global_sequence = copy.deepcopy(base.get("global_sequence") or [])
    build.global_loop_mode = base.get("global_loop_mode", "infinite")
    build.global_loop_count = base.get("global_loop_count", 1)
    build.global_loop_duration = base.get("global_loop_duration", 60.0)
    build.global_loop_duration_unit = base.get("global_loop_duration_unit", "s")
    build.variables = dict(base.get("variables") or {})
    build.variable_initial = dict(base.get("variable_initial") or {})
    build.per_pc_variables = list(base.get("per_pc_variables") or [])
    build.inputs = copy.deepcopy(base.get("inputs") or [])
    build.current_cycle_idx = base.get("current_cycle_idx", 0)
    build.hide_overlay = bool(base.get("hide_overlay", False))
    build.use_antiban = bool(base.get("use_antiban", True))
    build.stop_on_user_input = bool(base.get("stop_on_user_input", False))
    build.takeover_pause = bool(base.get("takeover_pause", False))
    build.yield_to_others = bool(base.get("yield_to_others", False))
    build.skip_run_options_prompt = bool(base.get("skip_run_options_prompt", False))
    build._run_hint = _run_hint_from(base)

    # 이름표는 **내보내기가 글에 적는 이름과 같아야** 한다. 이름이 겹친 것들을 진짜 이름으로
    # 걸면 뒤의 것이 앞의 것을 가려, 내보낸 글의 "이름 (2)" 조각이 엉뚱한 것을 고쳤다.
    for aid, label in _action_labels(build.actions, build.action_order).items():
        build._action_name_to_id[label] = aid
    for i, label in enumerate(_cycle_labels(build.cycles)):
        build._cycle_name_to_index[label] = i
    for i, label in enumerate(_resolve_condition_names(build.conditions)):
        build._condition_name_to_index[label] = i
    # v2 조각은 겹친 이름을 `"이름"@N`(N번째)으로 가리킨다.
    order = [aid for aid in build.action_order if aid in build.actions]
    order += [aid for aid in build.actions if aid not in order]
    for mapping, keyed in ((build._action_name_to_id, [(build.actions[a].get("name"), a) for a in order]),
                           (build._cycle_name_to_index, [(c.get("name"), i) for i, c in enumerate(build.cycles)]),
                           (build._condition_name_to_index, [(c.get("name"), i) for i, c in enumerate(build.conditions)])):
        seen = {}
        names = [n for n, _ in keyed]
        for name_, ref in keyed:
            if name_ and names.count(name_) > 1:
                seen[name_] = seen.get(name_, 0) + 1
                mapping[f"{name_}{_NAME_MARK}@{seen[name_]}"] = ref


def patch_script(text, base, assets_dir=None, collect_errors=False, warnings=None):
    """스크립트 조각으로 **적어 보낸 것만** 바꾸고 나머지는 그대로 둔다.

    `parse_script`는 항상 전체 치환이라, 액션 하나를 고치려 해도 매크로 전부를 다시 써야 했다.
    하나라도 빠뜨리면 그게 곧 소실이었다 - AI 에이전트에게 맡길 때 특히 위험하다.

    조각에 쓸 수 있는 것:
        action <액션문장>      그 액션만 교체/추가 (사이클을 다시 안 써도 된다)
        cycle "이름": ...      그 사이클만 통째로 교체/추가
        condition "이름" ...   그 조건만 교체/추가
        sequence: ...          전체 실행 순서만 교체

    **적지 않은 것은 절대 건드리지 않고, 무엇도 지우지 않는다.** 지우는 것은 기존
    엔드포인트로 해야 한다 - 조각을 잘못 보내서 매크로가 사라지는 일은 없어야 한다.
    """
    tree, version = _prepare_document(text)
    with _document(version):
        return _patch_document(tree, version, base, assets_dir, collect_errors, warnings)


def _patch_document(tree, version, base, assets_dir=None, collect_errors=False, warnings=None):
    """patch_script의 본문 - 형식 번호가 정해진 뒤 조각을 적용한다."""
    build = _BuildState()
    build.assets_dir = assets_dir
    build.version = version
    _seed_build_from_state(build, base)

    # 오류를 모아서 한 번에 돌려줄지(collect_errors=True), 첫 오류에서 멈출지.
    #
    # 파서 안쪽 120여 군데의 raise를 전부 고치는 대신 **문장 단위로** 이어간다. 한 줄이
    # 틀리면 그 줄만 버리고 다음 줄로 넘어가므로, 다섯 군데가 틀렸을 때 다섯 번 왕복하는 대신
    # 한 번에 다 받는다. AI 에이전트에게는 왕복 횟수가 곧 비용이다.
    #
    # **적용할 때는 모으지 않는다**(fail-fast). 절반만 적용된 매크로가 남는 것이 더 나쁘다.
    errors = []

    def _guard(node, fn):
        """한 문장을 파싱한다. 모으는 중이면 실패를 기록하고 넘어가고, 아니면 그대로 올린다."""
        try:
            fn()
        except ScriptParseError as e:
            if not collect_errors:
                raise
            errors.append({"line": e.line_no, "message": e.raw_message,
                           "text": node.text.strip()[:80]})

    allowed = {"action", "cycle", "condition", "sequence"}
    if version >= 2:
        allowed.add("input")     # 같은 이름의 입력 선언을 바꾸거나 더한다(지우지는 않는다)
    kept = []
    for n in tree:
        if _leading_word(n.text) == "version":
            continue                 # 조각의 형식 번호(이미 읽었다)
        if _leading_word(n.text) in allowed:
            kept.append(n)
            continue
        err = ScriptParseError(
            f'부분 수정에 올 수 없는 명령입니다: "{_leading_word(n.text)}" '
            f'({", ".join(sorted(allowed))}만 가능)', n.line_no)
        if not collect_errors:
            raise err
        errors.append({"line": err.line_no, "message": err.raw_message,
                       "text": n.text.strip()[:80]})
    tree = kept

    # 조건 먼저 - 사이클 안의 when이 이름으로 조건을 찾기 때문이다(parse_script와 같은 이유).
    for node in tree:
        if _leading_word(node.text) != "condition":
            continue

        def _do_condition(node=node):
            toks = _tokenize(node.text)[1:]
            name = toks[0][1] if toks and toks[0][0] == "str" else None
            # _parse_condition은 같은 이름을 중복으로 보고 거부한다. 부분 수정에서는 덮어쓰는
            # 것이 목적이므로, 이름표를 잠깐 치웠다가 파싱 후 원래 자리에 되돌려 놓는다.
            prev_idx = build._condition_name_to_index.pop(name, None) if name else None
            before = len(build.conditions)
            try:
                with _statement_scope(build, node.line_no, "condition"):
                    _parse_condition(node, build, assets_dir)
            except ScriptParseError:
                if prev_idx is not None:   # 실패했으면 이름표를 되돌려 놓는다
                    build._condition_name_to_index[name] = prev_idx
                raise
            if prev_idx is not None and len(build.conditions) > before:
                new = build.conditions.pop()          # 방금 뒤에 붙은 것
                old_name = build.conditions[prev_idx].get("name")
                if _is_alias_of(new.get("name"), old_name):
                    new["name"] = old_name            # 구분용 이름으로 가리켰다 - 원래 이름을 지킨다
                build.conditions[prev_idx] = new      # 원래 자리에 덮어쓴다
                build._condition_name_to_index[name] = prev_idx

        _guard(node, _do_condition)

    for node in tree:
        verb = _leading_word(node.text)
        if verb == "condition":
            continue          # 위에서 이미 처리했다

        def _do_node(node=node, verb=verb):
            if verb == "action":
                with _statement_scope(build, node.line_no, "action"):
                    _patch_action(node, build)
            elif verb == "cycle":
                _patch_cycle(node, build)
            elif verb == "sequence":
                _patch_sequence(node, build)
            elif verb == "input":
                _patch_input(node, build)

        _guard(node, _do_node)

    if version >= 2:
        _guard(tree[0] if tree else _Node(0, ""), lambda: _finalize_names(build, check_mixed=False))
    _guard(tree[0] if tree else _Node(0, ""), lambda: _check_input_conflicts(build))
    if warnings is not None:
        warnings.extend(build.warnings)
    if collect_errors:
        return build.to_dict(), errors
    return build.to_dict()


def _patch_input(node, build):
    """`input "이름" ...` - 같은 이름의 입력 선언을 그 자리에서 바꾸거나, 없으면 끝에 더한다."""
    scratch = _BuildState()
    with _statement_scope(build, node.line_no, "input"):
        _parse_input_statement(node, scratch)
    decl = scratch.inputs[0]
    for index, old in enumerate(build.inputs):
        if old.get("name") == decl["name"]:
            build.inputs[index] = decl
            break
    else:
        build.inputs.append(decl)
    build._input_lines[decl["name"]] = node.line_no


def _patch_action(node, build):
    """`action <액션문장>` - 사이클을 건드리지 않고 액션 하나만 교체/추가."""
    inner = node.text.lstrip()[len("action"):].lstrip()
    if not inner:
        raise ScriptParseError('"action" 다음에 액션 문장이 있어야 합니다.', node.line_no)
    inner, preserved = _extract_preserve(inner, node.line_no, "action preserve")
    sub = _Node(node.line_no, inner)
    sub.children = node.children
    action_wait = None
    action_retry = None
    if build.version >= 2 and node.children:
        # v2: 맨 위 action 아래의 `retry` 한 줄과 `wait` 한 줄 = 그 액션 자체의 재시도·대기. 트리거나 작업
        # 목록이 액션을 직접 실행할 때(target=action, tasks [action ...]) 스텝을 거치지 않으므로 이 값이 쓰인다.
        children = list(node.children)
        if children and _leading_word(children[0].text) == "retry":
            action_retry = _parse_retry(children.pop(0), build)
        if children and _leading_word(children[0].text) == "wait" and not _is_wait_until(children[0]):
            action_wait = _parse_wait(children.pop(0))
        if children:
            raise ScriptParseError("맨 위 action 아래에는 retry 한 줄과 wait 한 줄만(이 순서로) 올 수 있습니다.",
                                   children[0].line_no)
        sub.children = []
    sub_verb = _leading_word(inner)
    if sub_verb == "find_click":
        parser = lambda n: _parse_find_click(n, build)
    else:
        parser = _ACTION_STATEMENT_PARSERS.get(sub_verb)
    if parser is None:
        raise ScriptParseError(f'알 수 없는 액션입니다: "{sub_verb}"', node.line_no)
    (sub.text, action_loop_mode, action_loop_count, action_loop_duration,
     action_loop_unit) = _extract_repeat_clause(sub.text, node.line_no)
    sub.text, flag_fields = _extract_action_flags(sub.text)
    name, spec = parser(sub)
    if build.version >= 2:
        # v2: 맨 위 action의 repeat=/wait는 액션 자체의 반복·대기다. 적지 않았으면 1회·1초.
        spec.update({"loop_mode": action_loop_mode, "loop_count": action_loop_count,
                     "loop_duration": action_loop_duration, "loop_duration_unit": action_loop_unit})
        spec.update(action_wait or {"interval_mode": "fixed", "interval": 1.0, "interval_unit": "s"})
        if action_retry:
            spec.update(action_retry)
    _check_encoding_option(spec)
    if sub_verb == "raw_action":
        visible = dict(spec)
    else:
        # v1의 `action` 한 줄 문법에는 retry를 적을 자리가 없다 - 재시도는 '안 적힌 것'으로 둔다.
        visible = _visible_action_fields(spec, flag_fields, action_retry)
    if preserved:
        preserved.update(spec)
        spec = preserved
    spec.update(flag_fields)
    # 이름이 곧 식별자 - 있으면 덮고 없으면 추가
    build.ensure_action(name, spec, line_no=node.line_no, visible=visible)


def _patch_cycle(node, build):
    """`cycle "이름": ...` - 그 사이클만 통째로 교체/추가.

    **보존 데이터 없이 보낸 조각은 '기존 사이클이 곧 보존 데이터'다.** 내보낸 원문을 그대로
    보낸 것과 같은 결과가 나와야 한다. 예전에는 보이지 않는 설정(사용자 지정 실행 순서,
    반복 사이 대기, "1회" 사이클이 기억한 횟수)이 부분 수정 한 번에 조용히 지워졌다 - 부분
    수정의 약속("적지 않은 것은 건드리지 않는다")과 정반대였다."""
    with _statement_scope(build, node.line_no, "cycle"):
        (name, loop_mode, loop_count, loop_duration, wb, preserved,
         for_each, v2_options) = _parse_cycle_header(node)
    build._step_wait_default = v2_options.get("step_wait")
    try:
        steps = _parse_cycle_steps(node.children, build)
    finally:
        build._step_wait_default = None
    idx = build._cycle_name_to_index.get(name)
    existing = build.cycles[idx] if idx is not None and 0 <= idx < len(build.cycles) else None
    if preserved is None and isinstance(existing, dict):
        preserved = {k: copy.deepcopy(v) for k, v in existing.items() if k not in ("name", "actions")}
    keep = None
    if idx is not None:
        # **안 적었다고 창 바인딩을 지우지 않는다.** 부분 수정의 약속은 "적지 않은 것은
        # 건드리지 않고 무엇도 지우지 않는다"인데, 여기만 `window=`를 다시 안 적으면
        # 지우고 있었다(전체 읽기는 글에서 통째로 다시 만드는 것이라 지우는 게 맞다).
        #
        # 결과가 특히 나빴다. 바인딩이 사라져도 그 사이클 액션들은 `relative` 표시를
        # 그대로 갖고 있어서, 실행하면 "창 기준 좌표인데 바인딩된 창이 없습니다"로
        # **매크로가 멈춘다.** AI에게 스텝 하나를 고쳐 달라고 했을 뿐인 사용자는
        # 왜 멈추는지 알 길이 없다. 바인딩을 없애는 것은 사이클 속성 창에서 한다.
        keep = (existing or {}).get("window_binding")
    cyc = _assemble_cycle(name, steps, loop_mode, loop_count, loop_duration, wb, preserved,
                          for_each, keep_binding_if_absent=keep,
                          loop_duration_unit=v2_options.get("loop_duration_unit", "s"))
    if build.version >= 2:
        _apply_cycle_v2(cyc, v2_options)
    if isinstance(existing, dict) and _is_alias_of(name, existing.get("name")):
        cyc["name"] = existing["name"]   # 구분용 이름으로 가리켰다 - 원래 이름을 지킨다
    _warn_order_shift(build, node, existing, cyc)
    if idx is None:
        build._cycle_name_to_index[name] = len(build.cycles)
        build.cycles.append(cyc)
    else:
        build.cycles[idx] = cyc   # 제자리 교체 - 전체 실행 순서의 번호가 안 깨진다


def _sequence_item_key(item):
    if not isinstance(item, dict):
        return None
    if item.get("type") == "cycle":
        return ("cycle", item.get("cycle_index"))
    if item.get("type") == "trigger":
        return ("trigger", item.get("condition_index"), bool(item.get("is_background")))
    return None


def _sequence_fallbacks(items):
    """기존 실행 순서에서 (종류, 대상)별 k번째 항목을 차례로 꺼내 주는 함수."""
    pools = {}
    for item in items or []:
        pools.setdefault(_sequence_item_key(item), []).append(item)

    def take(key):
        pool = pools.get(key)
        return copy.deepcopy(pool.pop(0)) if pool else None
    return take


def _executable_ids(steps):
    return [s.get("action_id") or s.get("type") for s in (steps or [])
            if isinstance(s, dict) and step_is_enabled(s)
            and s.get("type") not in ("trigger_end", "record_group_start", "record_group_end")]


def _warn_order_shift(build, node, before, after):
    """사용자 지정 실행 순서(action_order_str)는 '몇 번째 스텝'이라는 번호다. 스텝을 바꾼 부분
    수정이 그 번호를 그대로 두면 다른 스텝을 가리키게 될 수 있어 알린다(v1 글에는 순서를 적을
    문법이 없어 글만으로는 확인할 수 없다)."""
    order = str((after or {}).get("action_order_str") or "").strip()
    if not order or not isinstance(before, dict):
        return
    if _executable_ids(before.get("actions")) != _executable_ids(after.get("actions")):
        build.warn(node.line_no, (
            f'사이클 "{after.get("name", "")}"에는 사용자 지정 실행 순서({order})가 있습니다 — 액션이 '
            f'변경돼 번호가 다른 액션과 연결될 수 있습니다. 사이클 관리에서 순서를 확인하세요.'))


def _patch_sequence(node, build):
    """`sequence: ...` - 전체 실행 순서만 교체."""
    with _statement_scope(build, node.line_no, "sequence"):
        loop_mode, loop_count, loop_duration, duration_unit = _parse_sequence_header(node)
    old_mode = build.global_loop_mode
    old_seconds = _seconds_value(build.global_loop_duration, build.global_loop_duration_unit)
    build.global_loop_mode = loop_mode
    # 전체 읽기 쪽과 같은 이유로 횟수는 헤더가 횟수를 말할 때만 받는다(위 주석 참고).
    if loop_mode == "count":
        build.global_loop_count = loop_count
    if old_mode != loop_mode or (
            loop_mode == "duration" and old_seconds != _seconds_value(loop_duration, duration_unit)):
        build.global_loop_duration = loop_duration
        build.global_loop_duration_unit = duration_unit
    # 보존 데이터 없이 보낸 줄은 기존 실행 순서에서 **같은 사이클(같은 조건)의 k번째 항목**을
    # 보존 데이터로 삼는다. 예전에는 보이지 않는 항목 설정(매 바퀴 변수 조작, 무작위 대기)이
    # 실행 순서를 부분 수정하는 순간 조용히 사라졌다 - 글에 적을 문법이 없어서 AI가 다시 적을
    # 수도 없었다.
    fallback = _sequence_fallbacks(build.global_sequence)
    build.global_sequence = []
    for child in node.children:
        cverb = _leading_word(child.text)
        with _statement_scope(build, child.line_no, cverb):
            if cverb == "run":
                build.global_sequence.append(_parse_run_cycle(child, build, fallback))
            elif cverb == "wait" and _is_wait_until(child):
                _require_v2("wait until", child.line_no)
                build.global_sequence.append(_parse_sequence_trigger_statement(
                    _sequence_wait_until_node(child), build, is_background=False, fallback=fallback))
            elif cverb == "when":
                build.global_sequence.append(_parse_sequence_trigger_statement(
                    child, build, is_background=False, fallback=fallback))
            elif cverb == "watch":
                build.global_sequence.append(_parse_sequence_trigger_statement(
                    child, build, is_background=True, fallback=fallback))
            else:
                raise ScriptParseError(
                    f'sequence 안의 알 수 없는 명령입니다: "{cverb}"', child.line_no)


def outline_state(state):
    """매크로의 **이름과 개수만** 훑어 돌려준다.

    큰 매크로를 고치려고 전체를 내보내면 AI 에이전트가 읽을 공간을 거기서 다 쓴다. 먼저
    목록만 보고 필요한 부분만 자세히 보게 하려는 것이다(사람에게도 전체 구조 파악용으로 쓸모).
    """
    actions = (state.get("actions") or {})
    cycles = state.get("cycles") or []
    conditions = state.get("conditions") or []
    seq = state.get("global_sequence") or []

    used_action_ids = _referenced_action_ids(state)

    return {
        "사이클": [{"이름": c.get("name", ""), "액션수": len(c.get("actions") or []),
                    "창바인딩": (c.get("window_binding") or {}).get("title_pattern") or None}
                   for c in cycles],
        "조건": [{"이름": c.get("name", ""), "종류": c.get("cond_type", "image")}
                 for c in conditions],
        "액션": [{"이름": a.get("name", ""), "종류": a.get("type", ""),
                  "쓰임": aid in used_action_ids}
                 for aid, a in actions.items()],
        "실행순서": [
            (f'사이클 {cycles[s["cycle_index"]].get("name", "")}'
             if s.get("type") == "cycle" and 0 <= s.get("cycle_index", -1) < len(cycles)
             else f'트리거 {conditions[s["condition_index"]].get("name", "")}'
             if s.get("type") == "trigger" and 0 <= s.get("condition_index", -1) < len(conditions)
             else "(알 수 없음)")
            for s in seq
        ],
        "반복": state.get("global_loop_mode", "infinite"),
    }


def _referenced_action_ids(state):
    """어디에서든 **쓰이고 있는** 액션 id들.

    사이클 스텝만 세면 안 된다. 트리거가 "감지 시 실행할 대상"으로 부르는 액션과 지정
    시퀀스의 작업이 빠진다 - "체력이 낮으면 물약 키 누르기"의 그 액션이 개요에
    "안 쓰임"으로 실려 AI에게 지우라고 권하는 꼴이 된다. 지우면 반사 동작이 죽는다.

    액션을 가리키는 자리는 액션을 지울 때 참조를 걷어내는 곳과 같다
    (backend/server.py의 _remove_trigger_action_references) - 거기가 늘면 여기도 늘어야 한다.
    """
    used = set()

    def 트리거하나(cfg):
        if not isinstance(cfg, dict):
            return
        if cfg.get("target_type") == "action" and cfg.get("action_id"):
            used.add(cfg["action_id"])
        for key in ("sequence_tasks", "nd_sequence_tasks"):
            for task in (cfg.get(key) or []):
                if isinstance(task, dict) and task.get("target_type") == "action":
                    if task.get("target_id"):
                        used.add(task["target_id"])

    for cycle in (state.get("cycles") or []):
        for step in ((cycle or {}).get("actions") or []):
            if not isinstance(step, dict):
                continue
            if step.get("action_id") and step.get("type") != "trigger":
                used.add(step["action_id"])
            if step.get("type") == "trigger":
                트리거하나(step)
    for item in (state.get("global_sequence") or []):
        트리거하나(item)
    for monitor in (state.get("global_monitors") or []):
        트리거하나(monitor)
    return used


def _reachable_cycle_indices(state):
    """실행이 **닿을 수 있는** 사이클 번호들.

    전체 실행 순서에 놓인 것만 세면 안 된다. 트리거의 "감지 시 실행할 대상"으로 부르는
    사이클은 순서에 없어도 조건이 잡히면 돈다 - "물약 아이콘이 보이면 물약 사이클 실행"이
    이 기능의 본래 쓰임인데, 그것을 "실행되지 않습니다"라고 알리면 사용자는 멀쩡한
    매크로를 고치려 들고 AI는 그 사이클을 지운다.

    사이클을 번호로 가리키는 자리는 사이클 삭제 때 번호를 맞춰 주는 곳과 같다
    (backend/server.py의 _reindex_trigger_cycle_references) - 거기가 늘면 여기도 늘어야 한다.
    """
    reached = set()

    def 트리거하나(cfg):
        if not isinstance(cfg, dict):
            return
        if cfg.get("target_type") == "cycle":
            reached.add(cfg.get("target_index"))
        for key in ("sequence_tasks", "nd_sequence_tasks"):
            for task in (cfg.get(key) or []):
                if isinstance(task, dict) and task.get("target_type") == "cycle":
                    reached.add(task.get("target_id"))
        # 실행 순서 변경은 사이클 번호를 1부터 센 글자다("2-1-3").
        for part in str(cfg.get("new_order") or "").split("-"):
            part = part.strip()
            if part.isdigit():
                reached.add(int(part) - 1)

    for item in (state.get("global_sequence") or []):
        if not isinstance(item, dict):
            continue
        if item.get("type") == "cycle":
            reached.add(item.get("cycle_index"))
        else:
            트리거하나(item)
    for cycle in (state.get("cycles") or []):
        for step in ((cycle or {}).get("actions") or []):
            if isinstance(step, dict) and step.get("type") == "trigger":
                트리거하나(step)
    for monitor in (state.get("global_monitors") or []):
        트리거하나(monitor)
    return reached


def _endless_wait_warnings(cycles, conditions, seq):
    """최대 대기 0(끝없이 기다림)인데 '시간이 지나면' 동작을 고른 트리거 - 그 동작은 한 번도 일어나지 않는다
    (테스터 점검 H3·H4). '건너뛰기'는 0과 함께 쓰는 보통의 '맞을 때까지 기다리기'라 알리지 않는다."""
    def cond_name(index):
        try:
            return (conditions[int(index)] or {}).get("name") or f"조건 {int(index) + 1}"
        except (TypeError, ValueError, IndexError):
            return "조건"

    def endless(step):
        try:
            timeout = float(step.get("timeout") or 0)
        except (TypeError, ValueError):
            timeout = 0
        action = step.get("not_detected_action")
        return timeout <= 0 and action not in (None, "", "skip") and not judged(step)

    def judged(step):
        # AI 판단·사용자에게 묻는 질문은 최대 대기가 0이어도 답이 '아니오'면 그 동작을 한다. 일어나지 않는다고 하면 틀린 말이다.
        try:
            index = step.get("cond_index", step.get("condition_index"))
            return (conditions[int(index)] or {}).get("cond_type") == "agent"
        except (TypeError, ValueError, IndexError):
            return False

    def checks_once(step, index):
        # 🔀 조건 분기(check_once)는 기다리지 않고 지금 한 번만 본다 - 최대 대기는 쓰이지 않는다(화면은 저장 때 0으로 둔다).
        # 예전엔 이것도 '끝없이 기다립니다'로 알렸다(r9). AI 판단 조건만은 엔진이 기다리는 트리거로 돌린다(_run_check_once_branch).
        if not step.get("check_once"):
            return False
        try:
            return (conditions[int(index)] or {}).get("cond_type") != "agent"
        except (TypeError, ValueError, IndexError):
            return True

    found = []
    for c in cycles:
        for step in c.get("actions") or []:
            if (isinstance(step, dict) and step.get("type") == "trigger" and endless(step)
                    and not checks_once(step, step.get("cond_index"))):
                found.append(f"사이클 '{c.get('name', '')}'의 트리거('{cond_name(step.get('cond_index'))}')는 최대 대기가 0이라 "
                             "'시간이 지나면' 동작이 일어나지 않습니다 — 맞을 때까지 끝없이 대기합니다")
    for item in seq:
        if isinstance(item, dict) and item.get("type") == "trigger" and not item.get("is_background") and endless(item):
            found.append(f"전체 실행의 트리거('{cond_name(item.get('condition_index'))}')는 최대 대기가 0이라 "
                         "'시간이 지나면' 동작이 일어나지 않습니다 — 맞을 때까지 끝없이 대기합니다")
    return found


def check_state(state, runtime_inputs=None, known_secrets=None, locked_secrets=None):
    """문법은 맞는데 **실행하면 아무 일도 안 일어나는** 흔한 실수를 찾아 경고 목록으로.

    오류가 아니므로 막지 않는다. 다만 이런 매크로는 사용자가 "왜 안 되지"로 한참을 쓰게 되고,
    AI 에이전트는 자기가 만든 것이 도는지 확인할 방법이 없어 그대로 넘어간다.

    `runtime_inputs`: 이 매크로를 실행할 때 **바깥에서 채워 주는** 입력 이름들 - 지금은
    매크로 카탈로그의 input_schema(run_workflow가 그 규칙대로 값을 받아 `${이름}`을 바꾼다).
    부르는 쪽이 그 출처를 알 때만 넘긴다. 안 넘기면(편집기의 직접 실행처럼 입력을 채울 길이
    없는 경우) 예전과 똑같이 검사한다.

    `known_secrets`: 🔐 자격증명 보관함에 **등록된 이름들**(값이 아니다). 넘기면 보관함에 없는
    `${비밀:이름}`을 알린다. None이면 보관함을 모르는 곳이라 있는지 없는지 추측하지 않는다.
    """
    warnings = []
    cycles = state.get("cycles") or []
    conditions = state.get("conditions") or []
    actions = state.get("actions") or {}
    seq = state.get("global_sequence") or []

    if not seq:
        warnings.append("전체 실행 순서(sequence)가 비어 있습니다 — 시작해도 아무것도 실행되지 않습니다")

    in_seq = _reachable_cycle_indices(state)
    warnings.extend(_endless_wait_warnings(cycles, conditions, seq))
    for i, c in enumerate(cycles):
        name = c.get("name", "")
        steps = c.get("actions") or []
        if i not in in_seq and steps:
            warnings.append(f"사이클 '{name}'이(가) 전체 실행 순서에 없습니다 — 실행되지 않습니다")
        if i in in_seq and not steps:
            warnings.append(f"사이클 '{name}'이(가) 비어 있습니다 — 실행해도 하는 일이 없습니다")
    # `repeat 0`·음수는 그 사이클·줄을 **한 번도 돌지 않고** 말없이 넘어간다(엔진은 '돈 횟수 >= 횟수'면 멈춘다). 화면 칸과 서버는
    # 1 미만을 1로 고치지만 글(.ams)·옛 파일은 그대로 들어온다(r26 2026-11-28 실측). 읽기를 막으면 옛 파일이 글로 안 열리므로 알린다.
    for kind, items in (("사이클", cycles), ("실행 순서 줄", seq)):
        for i, item in enumerate(items):
            if not isinstance(item, dict) or item.get("loop_mode") != "count":
                continue
            try:
                count = int(item.get("loop_count", 1))
            except (TypeError, ValueError, OverflowError):
                continue
            if count < 1:
                label = item.get("name") or (f"{i + 1}번째" if kind == "실행 순서 줄" else f"사이클 {i + 1}")
                warnings.append(f"{kind} '{label}'의 반복 횟수가 1보다 작아({count}) 한 번도 실행되지 않습니다 — 1 이상으로 입력하세요")
    if state.get("global_loop_mode") == "count":
        try:
            global_count = int(state.get("global_loop_count", 1))
        except (TypeError, ValueError, OverflowError):
            global_count = 1
        if global_count < 1:
            warnings.append(f"전체 반복 횟수가 1보다 작습니다({global_count}) — 1 이상으로 입력하세요")

    # 조건이 어디에서도 안 쓰이면 만들어만 두고 잊은 것이다.
    used_cond = {s.get("condition_index") for s in seq if s.get("type") == "trigger"}
    for c in cycles:
        for step in (c.get("actions") or []):
            if isinstance(step, dict) and step.get("type") == "trigger":
                used_cond.add(step.get("cond_index"))
    for a in actions.values():
        if a.get("retry_enabled"):
            used_cond.add(a.get("retry_cond_index"))
    # 백그라운드 감시(반사 동작)도 조건을 쓴다. 여기 빠져 있어서, 감시에만 걸어 둔 조건이
    # "아무 데서도 쓰지 않습니다"로 보고됐다 - AI가 그 경고를 보고 지우면 반사 동작이
    # 통째로 죽는다.
    for monitor in (state.get("global_monitors") or []):
        if isinstance(monitor, dict):
            used_cond.add(monitor.get("cond_index"))
            used_cond.add(monitor.get("condition_index"))
    for i, c in enumerate(conditions):
        if i not in used_cond:
            warnings.append(f"조건 '{c.get('name','')}'을(를) 아무 데서도 사용하지 않습니다")

    # 찾을 것이 하나도 없는 조건은 **무슨 일이 있어도 안 맞는다.** 그런데 실행 중에는
    # "이미지를 찾지 못했습니다"로만 보여서, 사용자는 화면을 의심하며 시간을 쓴다.
    # 여기서 미리 잡아야 AI가 만든 매크로도 검증 단계에서 걸러진다.
    for cond in conditions:
        kind = cond.get("cond_type") or "image"
        label = cond.get("name", "")
        if kind == "image" and not (cond.get("images") or cond.get("image_b64")):
            warnings.append(
                f"조건 '{label}'에 찾을 이미지가 하나도 없습니다 — 절대 감지되지 않습니다")
        if kind == "text" and not (cond.get("texts") or cond.get("text_target")):
            warnings.append(
                f"조건 '{label}'에 찾을 텍스트가 하나도 없습니다 — 절대 감지되지 않습니다")

    for action in actions.values():
        if (action.get("type") == "run_command"
                and command_shells.multiline_cmd(action.get("shell"), action.get("command"))):
            warnings.append(f"명령 실행 '{action.get('name', '')}'은(는) 여러 줄로 된 CMD 명령이라 실행되지 않습니다 — "
                            f"'실행 환경'에서 PowerShell을 선택하거나, 명령을 &&로 연결해 한 줄로 입력하세요")

    agent_condition_indexes = {
        i for i, cond in enumerate(conditions) if cond.get("cond_type") == "agent"}
    for step in seq:
        if (step.get("type") == "trigger"
                and step.get("condition_index") in agent_condition_indexes
                and step.get("is_background")):
            warnings.append("AI 판단 조건은 백그라운드 감시에 사용할 수 없습니다 — 포그라운드 트리거로 변경하세요")
    for action in actions.values():
        if action.get("retry_enabled") and action.get("retry_cond_index") in agent_condition_indexes:
            warnings.append(
                f"액션 '{action.get('name','')}'의 성공 재시도에는 AI 판단 조건을 사용할 수 없습니다")

    used_aid = set()
    for c in cycles:
        # **없는 액션을 가리키는 스텝**은 실행할 때 조용히 건너뛴다 - 매크로는 "완료"로
        # 끝나는데 아무 일도 안 한 것이다. 예전에는 이 경우 엉뚱한 경고("액션이 어느
        # 사이클에도 들어 있지 않습니다")만 떠서, 사용자는 깨진 쪽이 아니라 멀쩡한 액션을
        # 들여다보게 됐다(실측). 손으로 고친 .json이나 AI가 쓴 매크로에서 실제로 난다.
        끊긴것 = [step.get("action_id") for step in (c.get("actions") or [])
                 if isinstance(step, dict) and step.get("action_id")
                 and step.get("action_id") not in actions]
        if 끊긴것:
            warnings.append(
                f"사이클 '{c.get('name','')}'의 {len(끊긴것)}곳이 **삭제된 액션**과 "
                f"연결되어 있습니다 — 실행하면 알림 없이 건너뜁니다")
        for step in (c.get("actions") or []):
            if isinstance(step, dict) and step.get("action_id"):
                used_aid.add(step["action_id"])
    # 트리거('감지되면 액션 하나 실행')와 실행 순서의 작업 목록이 부르는 액션도 쓰는 것이다. 예전엔 사이클 스텝만 세어,
    # 트리거에서만 부르는 알림 액션에 '어느 사이클에도 들어 있지 않습니다'가 떴다(2026-11-08 처음 쓰는 사람 시험).
    def _refs(obj):
        if isinstance(obj, dict):
            for key, value in obj.items():
                if isinstance(value, str) and value in actions and key != "id":
                    used_aid.add(value)
                else:
                    _refs(value)
        elif isinstance(obj, list):
            for item in obj:
                _refs(item)
    for c in cycles:
        _refs([step for step in (c.get("actions") or []) if isinstance(step, dict) and step.get("type") == "trigger"])
    _refs(seq)
    for aid, a in actions.items():
        if aid not in used_aid:
            warnings.append(f"액션 '{a.get('name','')}'이(가) 어디에서도 사용되지 않습니다(사이클 액션·트리거 어디에도 없음)")

    warnings.extend(_check_variable_use(state, runtime_inputs, known_secrets, locked_secrets))
    warnings.extend(_check_costly_screen_reads(state))
    warnings.extend(_check_time_units(state))
    return warnings


def _check_time_units(state):
    """**엔진이 못 알아듣는 시간 단위가 있는가.**

    모르는 단위는 초로 읽힌다(macro_core.unit_to_seconds_multiplier). 막지 않는 이유는
    옛 저장 파일을 못 열게 만들지 않기 위해서인데, 그 대신 아무도 모르게 지나간다 -
    "5 minutes"라고 적어둔 매크로가 5초만 기다리고 넘어가면 사용자는 **매크로가 고장났다**고
    생각하지, 단위 철자를 의심하지 않는다(실측으로 잡은 사고).

    단위 칸은 이름이 `..._unit`으로 끝난다는 규칙을 쓴다. 새 단위 칸이 생겨도 자동으로
    걸리게 하려는 것이다 - 목록을 따로 적어두면 그 목록이 낡는다."""
    from macro_core import KNOWN_TIME_UNITS

    발견 = {}

    def 훑기(value, 어디):
        if isinstance(value, dict):
            for key, item in value.items():
                if isinstance(key, str) and key.endswith("_unit") and isinstance(item, str):
                    if item.strip().casefold() not in KNOWN_TIME_UNITS:
                        발견.setdefault(item, 어디)
                else:
                    훑기(item, value.get("name") or 어디)
        elif isinstance(value, list):
            for item in value:
                훑기(item, 어디)

    훑기(state.get("actions") or {}, "액션")
    훑기(state.get("cycles") or [], "사이클")
    훑기(state.get("conditions") or [], "조건")
    훑기(state.get("global_sequence") or [], "전체 실행 순서")
    # 백그라운드 감시도 트리거와 같은 모양이라 같은 단위 칸을 갖는다. 여기 빠져 있어서
    # 감시에 적힌 모르는 단위만 아무 말 없이 지나갔다.
    훑기(state.get("global_monitors") or [], "백그라운드 감시")
    return [
        f"시간 단위 '{unit}'을(를) 인식하지 못합니다({어디}) — **초로 읽힙니다.** "
        f"분은 m, 시간은 h, 밀리초는 ms로 입력하세요"
        for unit, 어디 in sorted(발견.items())
    ]


_VAR_REF_RE = re.compile(r"\$\{([^}]*)\}")


def _expression_variable_names(text):
    """수식에서 확실히 알 수 있는 변수 이름만 뽑는다.

    `${이름}`만 센다. 맨이름(`지연 * 2`)도 엔진은 알아듣지만, 그건 함수·상수 이름과
    구별하려면 계산기 내부를 흉내내야 하고 **틀리면 없는 경고를 만든다.** 없는 경고는
    없느니만 못하므로 확실한 쪽만 본다."""
    return {name.strip() for name in _VAR_REF_RE.findall(str(text or "")) if name.strip()}


def macro_filled_variable_names(state):
    """매크로가 **실행 중에 스스로 채우는** 변수 이름들.

    화면을 읽어 담기(capture), 텍스트 가공, 명령 결과, 목록마다 반복의 항목·번호처럼
    **액션이 만들어 내는** 값들이다. 미리 선언해 둘 필요가 없고, 실제로 SCRIPT_FORMAT.md가
    "이 문법의 본래 쓰임"이라고 적어둔 것이 바로 이것이다(읽어서 → 다음 액션이 꺼내 쓰기).

    바깥에서도 쓴다: AI 실행 경로(backend/agent_runtime._inject_inputs)가 "호출자가 넘겨야
    하는 입력"과 이것을 가려내는 데 쓴다. **두 곳에서 따로 세면 조용히 어긋난다** -
    실제로 그쪽이 이 목록 없이 판단하는 바람에, 화면을 읽어 쓰는 평범한 매크로를
    AI가 하나도 못 돌렸다(실측).
    """
    written = set()

    def scan_var_edit(holder):
        if holder.get("var_edit_name"):
            written.add(holder["var_edit_name"])

    for action in (state.get("actions") or {}).values():
        if not isinstance(action, dict):
            continue
        if (action.get("type") in ("capture_value", "text_edit", "file_op", "screenshot",
                                   "process_ctl", "browser")
                and action.get("var_name")):
            written.add(action["var_name"])
        if action.get("type") == "ai_task" and action.get("output_var"):
            written.add(action["output_var"])
        if action.get("type") == "run_command":
            for field in ("output_var", "exit_code_var"):
                if action.get(field):
                    written.add(action[field])
        scan_var_edit(action)

    for cycle in (state.get("cycles") or []):
        if not isinstance(cycle, dict):
            continue
        if cycle.get("loop_mode") == "for_each":
            # 항목 변수는 안 적으면 "항목"이 기본값이다(macro_core._apply_for_each_item).
            # 기본값을 여기서 안 세면 as= 없이 쓴 목록 반복이 그대로 새어 나간다.
            written.add(str(cycle.get("for_each_item_var") or "").strip() or "항목")
            if cycle.get("for_each_index_var"):
                written.add(cycle["for_each_index_var"])
        for step in (cycle.get("actions") or []):
            if isinstance(step, dict):
                scan_var_edit(step)
    for step in (state.get("global_sequence") or []):
        if isinstance(step, dict):
            scan_var_edit(step)
    # 백그라운드 감시(반사 동작)도 변수를 조작한다. 여기 빠져 있으면 그 변수가 "읽기만
    # 하고 아무도 안 채운다"로 잘못 보고되고, **AI 실행 경로는 그것을 "호출자가 넘겨야
    # 하는 입력"으로 읽어** 평범한 매크로를 못 돌리게 된다(위 설명 참고).
    for monitor in (state.get("global_monitors") or []):
        if isinstance(monitor, dict):
            scan_var_edit(monitor)
    return {str(name) for name in written if str(name).strip()}


def _condition_text_variable_names(holder):
    """조건과 화면 인식 클릭이 **찾을 글자**로 쓰는 칸들의 변수 이름.

    둘은 같은 모양을 쓰고 엔진도 같은 함수로 펼친다(macro_core._get_condition_texts).
    찾을 대상이 실행할 때마다 달라지는 것이 이 기능의 본래 쓰임이라, 여기 변수가 들어
    있는 것은 평범한 일이다."""
    names = set()
    for text in (holder.get("texts") or []):
        names.update(_expression_variable_names(text))
    names.update(_expression_variable_names(holder.get("text_target")))
    return names


# 액션 종류마다 **`${변수}`를 펼치는 칸**. macro_core가 _expand_placeholders를 부르는
# 자리와 짝이다 - 한쪽만 늘어나면 그 칸에 쓴 변수가 "아무 데서도 안 쓴다"로 잘못 보고되고,
# 변수를 지울 때도 "쓰는 곳 없음"으로 보인다. 두 기능이 같은 표를 보게 여기 모아 둔다.
#
# 여기 없는 것: 텍스트 가공의 구분자(엔진이 안 펼친다), 변수에 값 저장의 화면·클립보드 출처(읽어
# 오는 것이지 적는 것이 아니다).
VARIABLE_READ_FIELDS = {
    "paste": ("text", "path"),
    "launch": ("path", "args", "wait_title"),
    "close_window": ("title_pattern", "process_name"),
    "ui_element": ("value",),
    "capture_value": ("value",),
    "browser": ("selector", "url", "value", "script", "url_filter"),
    "window_ctl": ("title_pattern", "process_name"),
    "process_ctl": ("title_pattern", "process_name"),
    "screenshot": ("path", "message"),
    "notify": ("path", "message"),
    "file_op": ("path", "dest", "content", "name_pattern", "find"),
    "run_command": ("command", "working_dir"),
    "ai_task": ("prompt", "working_dir"),
    "text_edit": ("source_text", "find", "replace_with", "pattern"),
}


def _action_read_variable_names(action):
    """이 액션이 **읽는** 변수 이름들."""
    names = set()
    for field in VARIABLE_READ_FIELDS.get(action.get("type"), ()):
        names.update(_expression_variable_names(action.get(field)))
    if action.get("type") == "find_click":
        # 찾을 글자는 조건과 같은 길로 펼친다(macro_core._get_condition_texts).
        names.update(_condition_text_variable_names(action))
    # 대기 시간 계산식은 액션 종류를 안 가린다.
    names.update(_expression_variable_names(action.get("interval_expression")))
    return names


def variable_usage_places(state, name):
    """이 변수를 **쓰고 있는 곳**을 사람이 읽을 수 있는 말로 모아 준다.

    변수를 지울 때 쓴다. 조건·사이클·액션을 지울 때는 딸려 가는 것을 알려주는데
    (delete_condition의 "이 조건을 쓰던 트리거 N개도 정리했습니다") 변수만 아무 말이
    없었다. 변수는 딸려 지울 수가 없어서 - 변수가 없어졌다고 조건을 지울 수는 없다 -
    대신 **무엇이 조용히 멈출지** 미리 말해 주는 것이 할 수 있는 최선이다.

    안 그러면 사용자는 안 쓰는 줄 알고 지우고, 그 조건은 실행할 때마다 거짓이 되어
    트리거가 영영 안 걸린다. 화면에는 아무 표시도 없다.
    """
    name = str(name or "").strip()
    if not name:
        return []
    places = []

    def 액션이름(action):
        return action.get("name") or "이름 없는 액션"

    for cond in (state.get("conditions") or []):
        쓴다 = False
        if cond.get("cond_type") == "variable" and cond.get("var_name") == name:
            쓴다 = True
        if name in _expression_variable_names(cond.get("var_value")):
            쓴다 = True
        if name in _condition_text_variable_names(cond):
            쓴다 = True
        if 쓴다:
            places.append(f"조건 '{cond.get('name') or '이름 없는 조건'}'")

    for action in (state.get("actions") or {}).values():
        if not isinstance(action, dict):
            continue
        if name in _action_read_variable_names(action):
            places.append(f"액션 '{액션이름(action)}'")
        elif any(str(action.get(f) or "").strip() == name
                 for f in ("var_name", "output_var", "exit_code_var")):
            places.append(f"액션 '{액션이름(action)}'(결과를 저장하는 곳)")
        elif action.get("var_edit_name") == name:
            places.append(f"액션 '{액션이름(action)}'(변수 조작)")

    for cycle in (state.get("cycles") or []):
        if not isinstance(cycle, dict):
            continue
        이름 = cycle.get("name") or "이름 없는 사이클"
        if cycle.get("loop_mode") == "for_each":
            if cycle.get("for_each_var") == name:
                places.append(f"사이클 '{이름}'(반복할 목록)")
            elif name in (str(cycle.get("for_each_item_var") or "").strip() or "항목",
                          str(cycle.get("for_each_index_var") or "").strip()):
                places.append(f"사이클 '{이름}'(반복 항목·번호)")
        for step in (cycle.get("actions") or []):
            if not isinstance(step, dict):
                continue
            if (step.get("var_edit_name") == name
                    or name in _expression_variable_names(step.get("var_edit_expression"))):
                places.append(f"사이클 '{이름}'의 변수 조작")

    for item in (state.get("global_sequence") or []):
        if not isinstance(item, dict):
            continue
        if (item.get("var_edit_name") == name
                or name in _expression_variable_names(item.get("var_edit_expression"))):
            places.append("전체 실행 순서의 변수 조작")

    for monitor in (state.get("global_monitors") or []):
        if not isinstance(monitor, dict):
            continue
        if (monitor.get("var_edit_name") == name
                or name in _expression_variable_names(monitor.get("var_edit_expression"))):
            places.append("백그라운드 감시의 변수 조작")

    return list(dict.fromkeys(places))


def _check_variable_use(state, runtime_inputs=None, known_secrets=None, locked_secrets=None):
    """변수를 **읽기만 하고 아무도 안 채우는가**, 또는 **만들어만 두고 안 쓰는가**.

    AI가 매크로를 쓸 때 특히 잦다. 등록되지 않은 변수를 조건이 읽으면 엔진은 0으로
    보고 조용히 계속 가므로, 실행해도 아무도 잘못을 눈치채지 못한다.

    **실행 입력은 빼고 본다.** `${검색어}`가 매크로 입력으로 선언돼 있으면 실행 전에
    run_workflow가 값을 넣어 주므로 "아무도 안 채운다"가 아니다. 다만 그 이름만 뺀다 -
    선언되지 않은 `${...}`는 예전대로 알린다(모든 자리표시자를 입력으로 치면 진짜 빠진
    값이 조용히 통과한다). 같은 이름이 변수로도 선언돼 있으면 변수로 본다: 엔진에서 그
    입력은 변수의 시작값만 바꾸고(agent_runtime._inject_inputs), 읽고 쓰는 것은 변수다.

    **`${비밀:이름}`은 변수가 아니다.** 엔진이 실행 직전에 자격증명 보관함에서 바꿔 넣는다
    (macro_core._expand_placeholders → secret_resolver). 그래서 변수 점검에서 빼고, 보관함의
    이름 목록을 받았을 때만 따로 본다. 여기서는 이름만 다룬다 - 값은 읽지도 받지도 않는다."""
    warnings = []
    declared = set(state.get("variables") or {}) | set(state.get("variable_initial") or {})
    supplied = {str(name).strip() for name in (runtime_inputs or ()) if str(name).strip()}
    # 매크로 자체의 입력 선언(4.0b)이 첫째 출처다. 카탈로그(runtime_inputs)는 옛 매크로용.
    input_decls = [d for d in (state.get("inputs") or []) if isinstance(d, dict) and d.get("name")]
    supplied |= {d["name"] for d in input_decls}
    read, written = set(), macro_filled_variable_names(state)

    for cond in (state.get("conditions") or []):
        if cond.get("cond_type") == "variable" and cond.get("var_name"):
            read.add(cond["var_name"])
            # 견줄 값에도 `${변수}`가 통한다("이번에 읽은 값이 아까 값과 같은가").
            read.update(_expression_variable_names(cond.get("var_value")))
        read.update(_condition_text_variable_names(cond))

    def scan_var_edit(holder):
        # 채우는 쪽(var_edit_name)은 macro_filled_variable_names가 이미 센다.
        # 여기서는 **읽는 쪽**만 챙긴다 - 같은 계산을 두 벌로 두면 언젠가 어긋난다.
        if holder.get("var_edit_name"):
            # 자기 값을 바탕으로 고치는 것(현재값 * 2)은 읽기이기도 하다.
            read.update(_expression_variable_names(holder.get("var_edit_expression")))

    for action in (state.get("actions") or {}).values():
        read.update(_action_read_variable_names(action))
        scan_var_edit(action)

    for cycle in (state.get("cycles") or []):
        # 🔁 목록마다 반복: 목록 변수는 **읽는** 것이고, 항목·번호 변수는 엔진이
        # **채우는** 것이다. 여기서 안 세면 둘 다 "아무도 안 쓰는 변수"로 잘못 보고된다.
        if cycle.get("loop_mode") == "for_each" and cycle.get("for_each_var"):
            read.add(cycle["for_each_var"])
        for step in (cycle.get("actions") or []):
            if not isinstance(step, dict):
                continue
            read.update(_expression_variable_names(step.get("interval_expression")))
            scan_var_edit(step)
    for step in (state.get("global_sequence") or []):
        if isinstance(step, dict):
            scan_var_edit(step)
    # 백그라운드 감시(반사 동작)도 변수를 조작한다 - 트리거와 같은 모양이다.
    for monitor in (state.get("global_monitors") or []):
        if isinstance(monitor, dict):
            scan_var_edit(monitor)

    # **매크로가 스스로 채우는 변수는 빼야 한다.** 화면에서 읽어 담고(capture) 그 값을
    # 붙여넣는 것이 자리표시자의 본래 쓰임인데, 그런 변수를 "아무도 안 채운다"고 알리면
    # 사용자는 멀쩡한 매크로를 고치려 들고, AI는 그 변수를 지워 진짜로 망가뜨린다.
    #
    # 엔진이 실행 중에 넣어 주는 이름(반복횟수·현재값)도 같다. 사용자가 미리 만들 수
    # 없는 값이라 "만들어 두지 않았습니다"는 고칠 방법이 없는 경고가 된다.
    from macro_core import ENGINE_PROVIDED_VARIABLES, SECRET_PREFIX
    read = read - set(ENGINE_PROVIDED_VARIABLES)
    secret_refs = {name for name in read if name.startswith(SECRET_PREFIX)}
    read = read - secret_refs
    if known_secrets is not None:
        known = {str(name) for name in known_secrets}
        # 보관함은 `비밀:` 뒤의 글자를 그대로 이름으로 찾는다(credentials.REFERENCE_RE).
        for secret_name in sorted({ref[len(SECRET_PREFIX):] for ref in secret_refs} - known):
            warnings.append(
                f"보안 키 '{secret_name}'이(가) 🔐 보안 키 보관함에 없습니다 — 실행하면 이 보안 키를 사용하는 위치에서 "
                f"정지합니다. ⚙️ 설정 → 🔐 보안 키 보관함에 같은 이름으로 등록하세요")
    if locked_secrets:
        # 이름은 있는데 이 PC(이 Windows 계정)에서 풀 수 없는 값 - 다른 PC·계정에서 저장한 파일을 옮겨 온 경우.
        locked = {str(name) for name in locked_secrets}
        for secret_name in sorted({ref[len(SECRET_PREFIX):] for ref in secret_refs} & locked):
            warnings.append(
                f"보안 키 '{secret_name}'을(를) 이 PC에서 풀 수 없습니다(다른 PC나 다른 Windows 계정에서 저장한 값) — "
                f"실행하면 이 보안 키를 사용하는 위치에서 정지합니다. ⚙️ 설정 → 🔐 보안 키 보관함에서 같은 이름으로 다시 저장하세요")
    for name in sorted(read - declared - written - supplied):
        # 어디서 읽는지 - 예전엔 이름만 알려 액션을 하나씩 열어 찾아야 했다(처음 쓰는 사람 시험 4차).
        token = "${" + name + "}"
        users = [str(a.get("name") or a.get("id") or "")
                 for a in (state.get("actions") or {}).values()
                 if isinstance(a, dict) and token in json.dumps(a, ensure_ascii=False)]
        users += [f"조건 {c.get('name') or '이름 없음'}" for c in (state.get("conditions") or [])
                  if isinstance(c, dict) and (c.get("var_name") == name or token in json.dumps(c, ensure_ascii=False))]
        where = f"(사용하는 곳: {', '.join(dict.fromkeys(u for u in users if u))})" if users else ""
        # '0으로 취급'은 옛말이다 - 지금은 그 값을 넣는 단계는 멈추고, 그 값을 보는 조건은 늘 '아님'이다(macro_core).
        warnings.append(
            f"변수 '{name}'을(를) 읽기만 하고 어디에도 만들어 두지 않았습니다{where} "
            f"— 실행하면 이 변수를 입력하는 액션은 정지하고, 이 변수를 확인하는 조건은 항상 '아님'이 됩니다. "
            f"📥 변수에 값 저장이나 🔢 변수 조작으로 먼저 값을 입력하세요")
    for name in sorted(declared - (read | written)):
        warnings.append(f"변수 '{name}'을(를) 아무 데서도 사용하지 않습니다")
    for decl in input_decls:
        # 같은 이름 변수의 시작값이 되는 입력은 변수가 읽히면 쓰인 것이다.
        if decl["name"] not in read and decl["name"] not in declared:
            warnings.append(f"입력 '{decl['name']}'을(를) 아무 데서도 사용하지 않습니다 — "
                            f"실행할 때마다 입력받기만 하고 사용되지 않습니다")
    return warnings


def _check_costly_screen_reads(state):
    """되풀이되는 자리에서 **화면 전체를 읽고 있는가**.

    OCR과 이미지 탐색은 영역을 좁히면 훨씬 싸다. 한 번이면 티가 안 나지만 반복 안에
    들어가면 그 배수만큼 늘어나고, 사용자는 "매크로가 느리다"로만 느낀다."""
    warnings = []
    conditions = state.get("conditions") or []
    actions = state.get("actions") or {}

    def whole_screen(item):
        return not (item.get("search_regions") or [])

    # 반복되는 사이클 안에서 쓰이는 조건/액션만 본다. 한 번 도는 곳은 경고할 일이 아니다.
    repeating_conditions, repeating_actions = set(), set()
    for cycle in (state.get("cycles") or []):
        repeats = cycle.get("loop_mode", "once") != "once"
        for step in (cycle.get("actions") or []):
            if not isinstance(step, dict):
                continue
            step_repeats = repeats or step.get("loop_mode", "once") not in ("once", None)
            if not step_repeats:
                continue
            if step.get("type") == "trigger" and step.get("cond_index") is not None:
                repeating_conditions.add(step["cond_index"])
            if step.get("action_id"):
                repeating_actions.add(step["action_id"])

    for index in sorted(repeating_conditions):
        if not (0 <= index < len(conditions)):
            continue
        cond = conditions[index]
        if cond.get("cond_type") == "text" and whole_screen(cond):
            warnings.append(
                f"조건 '{cond.get('name','')}'이(가) 반복 안에서 화면 전체를 텍스트로 읽습니다 "
                f"— 검색 영역을 정하면 훨씬 빨라집니다")

    for aid in sorted(repeating_actions):
        action = actions.get(aid) or {}
        atype = action.get("type")
        if atype == "capture_value" and action.get("source") in ("screen_text", "qr", "barcode") \
                and whole_screen(action):
            warnings.append(
                f"액션 '{action.get('name','')}'이(가) 반복 안에서 화면 전체를 검색합니다 "
                f"— 읽을 영역을 정하면 훨씬 빨라집니다")
        if atype == "find_click" and action.get("target_type") == "text" and whole_screen(action):
            warnings.append(
                f"액션 '{action.get('name','')}'이(가) 반복 안에서 화면 전체를 텍스트로 읽습니다 "
                f"— 검색 영역을 정하면 훨씬 빨라집니다")
    return warnings


def _describe_action_change(old, new):
    """액션이 어떻게 달라졌는지 사람이 읽는 한 줄로. 달라진 게 없으면 None.

    필드 이름을 그대로 나열하지 않고 **무엇이 달라졌는지**를 쓴다 - 이 문장을 읽는 쪽은
    사람이거나 AI 에이전트이지, 이 파일의 필드명을 아는 쪽이 아니다.
    """
    bits = []
    if old.get("type") != new.get("type"):
        bits.append(f'종류 {old.get("type")} → {new.get("type")}')
    oc, nc = old.get("coords") or [], new.get("coords") or []
    if [list(map(float, p)) for p in oc] != [list(map(float, p)) for p in nc]:
        fmt = lambda cs: ", ".join(f"({int(float(p[0]))},{int(float(p[1]))})" for p in cs) or "없음"
        bits.append(f"좌표 {fmt(oc)} → {fmt(nc)}")
    # 붙여넣을 글·알림 문구·실행할 프로그램 등 사람이 적는 칸도 무엇이 달라졌는지 쓴다 - 예전엔 '설정이 바뀜'뿐이라
    # 버전 미리보기에서 어느 판이 '출근 완료'인지 알 수 없었다(2026-11-22 처음 쓰는 사람 시험 13차 b).
    clip = lambda v: (repr(v) if len(str(v)) <= 40 else repr(str(v)[:39] + "…"))
    for field, label in (("text", "텍스트"), ("message", "알림 문구"), ("path", "프로그램"), ("command", "명령"),
                         ("url", "주소"), ("name", "이름")):
        if field in old or field in new:
            if (old.get(field) or "") != (new.get(field) or ""):
                bits.append(f"{label} {clip(old.get(field) or '')} → {clip(new.get(field) or '')}")
    for field, label in (("texts", "찾을 텍스트"), ("images", "찾을 이미지"),
                         ("key", "키"), ("threshold", "정확도")):
        if old.get(field) != new.get(field):
            if field == "images":   # base64 원문을 그대로 보여주면 읽을 수 없다
                bits.append(f'{label} {len(old.get(field) or [])}개 → {len(new.get(field) or [])}개')
            else:
                bits.append(f'{label} {old.get(field)!r} → {new.get(field)!r}')
    for field, label, on in (("input_mode", "커서 안 움직이기", "background"),
                             ("coord_space", "창 기준 좌표", "relative"),
                             ("retry_enabled", "실패 시 재시도", True)):
        o, n = old.get(field) == on, new.get(field) == on
        if o != n:
            bits.append(f'{label} {"켜짐" if n else "꺼짐"}')
    if not bits and old != new:
        bits.append("설정이 변경됨")
    return " / ".join(bits) if bits else None


def diff_states(base, result):
    """부분 수정 전후를 비교해 사람이 읽는 요약과 경고를 만든다.

    `patch_script`는 "적어 보낸 것만 바꾼다"는 약속인데, 지금까지는 **정말 그랬는지 확인할
    방법이 응답에 없었다.** 에이전트는 자기가 무엇을 건드렸는지 모른 채 넘어가고, 사용자는
    나중에야 알아챈다. 그 확인을 응답으로 돌려준다.
    """
    def by_name(items):
        return {c.get("name", ""): c for c in items or []}

    old_a = {a.get("name", ""): a for a in (base.get("actions") or {}).values()}
    new_a = {a.get("name", ""): a for a in (result.get("actions") or {}).values()}
    old_c, new_c = by_name(base.get("cycles")), by_name(result.get("cycles"))
    old_d, new_d = by_name(base.get("conditions")), by_name(result.get("conditions"))

    added = {"액션": [], "사이클": [], "조건": []}
    removed = {"액션": [], "사이클": [], "조건": []}
    changed = {"액션": [], "사이클": [], "조건": []}
    warnings = []

    for name, new in new_a.items():
        old = old_a.get(name)
        if old is None:
            added["액션"].append(name)
        else:
            desc = _describe_action_change(old, new)
            if desc:
                changed["액션"].append({"이름": name, "무엇": desc})
                # 이름이 곧 식별자라, 에이전트가 흔한 이름을 쓰면 남의 액션을 덮어쓴다.
                warnings.append(f"기존 액션 '{name}'을(를) 덮어썼습니다 — {desc}")
    removed["액션"] = [name for name in old_a if name not in new_a]

    for name, new in new_c.items():
        old = old_c.get(name)
        if old is None:
            added["사이클"].append(name)
        elif old != new:
            n_old, n_new = len(old.get("actions") or []), len(new.get("actions") or [])
            changed["사이클"].append({"이름": name, "무엇": f"액션 {n_old}개 → {n_new}개"})
            warnings.append(f"기존 사이클 '{name}'의 내용 전체를 변경했습니다")
    removed["사이클"] = [name for name in old_c if name not in new_c]

    for name, new in new_d.items():
        old = old_d.get(name)
        if old is None:
            added["조건"].append(name)
        elif old != new:
            changed["조건"].append({"이름": name, "무엇": "설정이 변경됨"})
            warnings.append(f"기존 조건 '{name}'을(를) 덮어썼습니다")
    removed["조건"] = [name for name in old_d if name not in new_d]

    for kind, names in removed.items():
        for name in names:
            warnings.append(f"{kind} '{name}'이(가) 삭제됩니다")

    seq_changed = (base.get("global_sequence") != result.get("global_sequence")
                   or base.get("global_loop_mode") != result.get("global_loop_mode")
                   or base.get("global_loop_count") != result.get("global_loop_count")
                   or base.get("global_loop_duration") != result.get("global_loop_duration")
                   or base.get("global_loop_duration_unit") != result.get("global_loop_duration_unit"))

    global_labels = {
        "hide_overlay": "오버레이 숨김",
        "use_antiban": "매번 조금씩 다르게 움직이기",
        "stop_on_user_input": "마우스 조작 시 정지",
        "takeover_pause": "조작 시 정지 대신 일시정지",
        "yield_to_others": "다른 실행에 비켜 주는 감시",
        "skip_run_options_prompt": "시작할 때 실행 설정 확인하지 않음",
        "variables": "변수 현재값",
        "variable_initial": "변수 초기값",
        "current_cycle_idx": "현재 사이클",
        "global_monitors": "전역 모니터",
        "global_cycles": "레거시 전체 실행",
    }
    global_changed = [label for field, label in global_labels.items()
                      if base.get(field) != result.get(field)]

    touched = {n["이름"] for n in changed["액션"]} | set(added["액션"])
    untouched = {
        "액션": len([n for n in new_a if n not in touched]),
        "사이클": len([n for n in new_c
                       if n not in {c["이름"] for c in changed["사이클"]} | set(added["사이클"])]),
        "조건": len([n for n in new_d
                     if n not in {c["이름"] for c in changed["조건"]} | set(added["조건"])]),
    }

    # 문법은 맞는데 실행하면 아무 일도 안 일어나는 흔한 실수를 짚어준다.
    in_seq = {s.get("cycle_index") for s in (result.get("global_sequence") or [])}
    for i, cyc in enumerate(result.get("cycles") or []):
        if i not in in_seq and (cyc.get("actions") or []) and cyc.get("name") in (
                set(added["사이클"]) | {c["이름"] for c in changed["사이클"]}):
            warnings.append(
                f"사이클 '{cyc.get('name')}'이(가) 전체 실행 순서(sequence)에 없습니다 — "
                f"이대로면 실행되지 않습니다")

    return {
        "추가됨": added,
        "삭제됨": removed,
        "바뀜": changed,
        "그대로": untouched,
        "실행순서": "바뀜" if seq_changed else "그대로",
        "전역설정": global_changed,
        "경고": warnings,
    }


# ====================================================
# Generator (dict -> script text)
# ====================================================

def _format_point(pair):
    x, y = pair
    x = int(x) if float(x).is_integer() else x
    y = int(y) if float(y).is_integer() else y
    return f"({x}, {y})"


def _format_find_click_line(name, action, assets_dir):
    """🔍 화면 인식 클릭을 사람이 읽는 한 줄로. 이미지는 조건과 같은 방식으로 파일에 빼고 이름만 남긴다."""
    target_type = action.get("target_type", "image")
    parts = [f'find_click "{name}" {target_type}']

    if target_type == "image":
        images = action.get("images") or ([action["image_b64"]] if action.get("image_b64") else [])
        filenames = _write_image_assets(images, name, assets_dir,
                                        f'화면 인식 클릭 "{name}"')
        parts[0] += " [" + " ".join(f'"{fn}"' for fn in filenames) + "]"
    else:
        texts = action.get("texts") or ([action["text"]] if action.get("text") else [])
        parts[0] += " [" + " ".join(f'"{t}"' for t in texts) + "]"

    # threshold는 이미지 전용처럼 보이지만 액션에 값이 있으면 종류와 무관하게 보존한다 -
    # 화면에서 이미지로 만들었다가 텍스트로 바꾼 액션이 값을 그대로 들고 있을 수 있고,
    # 여기서 안 내보내면 그 값이 왕복 한 번에 사라진다.
    if action.get("threshold") is not None:
        parts.append(f'threshold={float(action["threshold"]):g}')

    regions = action.get("search_regions")
    if regions:
        parts.append("regions [" + " ".join(
            f"({int(r[0])},{int(r[1])},{int(r[2])},{int(r[3])})" for r in regions) + "]")

    # 기본값과 같으면 안 적는다 - 줄이 짧아야 읽힌다(조건 문법의 방침과 같다).
    if action.get("click_mode", "best") != "best":
        parts.append(f'mode={action["click_mode"]}')
    if action.get("click_button", "left") != "left":
        parts.append(f'button={action["click_button"]}')
    if action.get("not_found_action", "skip") != "skip":
        parts.append(f'not_found={action["not_found_action"]}')

    if action.get("repeat_mode") == "duration":
        secs = float(action.get("repeat_duration", 10.0)) * unit_to_seconds_multiplier(
            action.get("repeat_duration_unit", "s"))
        parts.append(f"during={secs:g}s")
        if action.get("scan_interval") is not None:
            parts.append(f'scan={float(action["scan_interval"]):g}s')

    return " ".join(parts)


# 문장으로 적으려면 좌표가 몇 개 있어야 하는가. 엔진도 같은 선을 긋는다 - 드래그는
# `if len(coords) < 2: break`로 그 액션을 건너뛴다(macro_core).
_COORDS_NEEDED = {
    "single": 1, "right": 1, "middle": 1, "drag": 2,
    "scroll_up": 1, "scroll_down": 1, "multi": 1,
}


def _format_action_line(name, action, assets_dir=None):
    atype = action.get("type")
    coords = action.get("coords") or []
    # **좌표가 모자라면 문장으로 적지 않는다.** 예전에는 그냥 coords[0]을 집어서, 좌표를
    # 비운 클릭이나 점이 하나뿐인 드래그가 액션 목록에 하나라도 있으면 **매크로를 .ams로
    # 저장하는 것 자체가 터졌다**(IndexError). 사용자는 저장을 못 하는데 이유도 못 듣는다.
    # None을 돌려주면 부르는 쪽이 raw_action(base64 JSON)으로 적어 준다 - 읽기는 덜 좋아도
    # 값은 하나도 안 잃고, 무엇보다 **저장이 된다**.
    if len(coords) < _COORDS_NEEDED.get(atype, 0):
        return None
    if atype == "find_click":
        return _format_find_click_line(name, action, assets_dir)
    if atype == "launch":
        line = f'launch {_q(name)} {_q(action.get("path", ""))}'
        if action.get("args"):
            line += f' args={_q(action["args"])}'
        try:
            wait_window = float(action.get("wait_window") or 0)
        except (TypeError, ValueError):
            wait_window = 0.0
        if wait_window > 0:
            line += f" wait_window={wait_window:g}s"
            if action.get("wait_title"):
                line += f' wait_title={_q(action["wait_title"])}'
        if action.get("on_error") and action["on_error"] != "continue":
            line += f' on_error={action["on_error"]}'
        return line
    if atype == "ui_element":
        op = "set" if action.get("op") == "set_value" else "click"
        line = f'element {_q(name)} {op} role={_q(action.get("element_role") or "")}'
        line += f' name={_q(action.get("element_name") or "")}'
        if action.get("element_id"):
            line += f' id={_q(action["element_id"])}'
        if op == "set":
            line += f' value={_q(action.get("value") or "")}'
        if action.get("timeout") is not None:
            seconds = float(action["timeout"]) * unit_to_seconds_multiplier(action.get("timeout_unit", "s"))
            line += f" timeout={seconds:g}s"
        if (action.get("not_found_action") or "stop") != "stop":
            line += f' not_found={action["not_found_action"]}'
        return line
    if atype == "close_window":
        target = action.get("target") or "match"
        line = f'close_window {_q(name)} target={target}'
        if target == "match":
            if action.get("title_pattern"):
                line += f' title={_q(action["title_pattern"])}'
            if action.get("process_name"):
                line += f' process={_q(action["process_name"])}'
        return line
    if atype == "browser":
        op = action.get("op") or "click"
        line = f'browser {_q(name)} op={op}'
        backend = action.get("backend") or "cdp"
        if backend not in _BROWSER_BACKENDS:
            raise ScriptExportError(f"알 수 없는 browser backend입니다: {backend}")
        semantic = backend in _SEMANTIC_BROWSER_BACKENDS
        if semantic:
            if op not in _MANAGED_BROWSER_OPS:
                raise ScriptExportError(f"{backend} browser는 op={op}를 지원하지 않습니다.")
            line += f" backend={backend}"
            if op in _BROWSER_NEED_SELECTOR:
                kind = action.get("target_kind") or ""
                if kind not in _MANAGED_TARGET_KINDS or (
                        not action.get("target_value") and not _browser_name_optional(op, kind)):
                    raise ScriptExportError("managed browser의 by와 target이 필요합니다.")
                line += f' by={kind}'
                if kind == "role":
                    if not action.get("target_role"):
                        raise ScriptExportError("by=role에는 role이 필요합니다.")
                    line += f' role={_q(str(action["target_role"]))}'
                if action.get("target_value"):          # 비었으면 그 종류의 첫 번째 것(읽기·확인·기다리기)
                    line += f' target={_q(str(action["target_value"]))}'
        allowed = _BROWSER_OP_FIELDS.get(op, ())
        for short, field in _BROWSER_KV_ALIASES.items():
            if field in allowed and action.get(field) not in (None, "") and (
                    backend == "cdp" or short != "selector"):
                line += f' {short}={_q(str(action[field]))}'
        if backend == "cdp" and action.get("port") and int(action["port"]) != 9222:
            line += f' port={int(action["port"])}'
        if backend == "cdp" and action.get("url_filter"):
            line += f' tab={_q(action["url_filter"])}'
        if ("timeout" in allowed or semantic) and action.get("timeout") is not None:
            seconds = float(action["timeout"]) * unit_to_seconds_multiplier(
                action.get("timeout_unit", "s"))
            line += f" timeout={seconds:g}s"
        if action.get("on_error") and action["on_error"] != "continue":
            line += f' on_error={action["on_error"]}'
        return line
    if atype == "window_ctl":
        op = action.get("op") or "focus"
        target = action.get("target") or "match"
        if op == "wait":
            # ⏳ 창 표시 대기 - 늘 제목·프로그램으로 찾으므로 target은 적지 않는다.
            line = f'window {_q(name)} op=wait'
            if action.get("title_pattern"):
                line += f' title={_q(action["title_pattern"])}'
            if action.get("process_name"):
                line += f' process={_q(action["process_name"])}'
            try:
                seconds = float(action.get("timeout")) * unit_to_seconds_multiplier(action.get("timeout_unit", "s"))
            except (TypeError, ValueError, OverflowError):
                seconds = 10.0
            if not (seconds > 0 and seconds != float("inf")):
                seconds = 10.0
            line += f" timeout={min(seconds, 600.0):g}s"       # 엔진이 쓰는 값 그대로(없으면 10초, 600초까지)
            if action.get("on_error") and action["on_error"] != "continue":
                line += f' on_error={action["on_error"]}'
            return line
        line = f'window {_q(name)} op={op} target={target}'
        if target == "match":
            if action.get("title_pattern"):
                line += f' title={_q(action["title_pattern"])}'
            if action.get("process_name"):
                line += f' process={_q(action["process_name"])}'
        if op == "move":
            line += (f' at={action.get("x", 0)},{action.get("y", 0)},'
                     f'{action.get("width", 1280)},{action.get("height", 720)}')
        return line
    if atype == "process_ctl":
        op = action.get("op") or "running"
        line = (f'process {_q(name)} op={op}'
                f' name={_q(action.get("process_name", ""))}')
        if action.get("var_name"):
            line += f' into={_q(action["var_name"])}'
        if op == "wait_exit":
            if action.get("timeout") is not None:
                seconds = float(action["timeout"]) * unit_to_seconds_multiplier(
                    action.get("timeout_unit", "s"))
                line += f" timeout={seconds:g}s"
            if action.get("on_error") and action["on_error"] != "continue":
                line += f' on_error={action["on_error"]}'
        return line
    if atype == "screenshot":
        line = f'screenshot {_q(name)} {_q(action.get("path", ""))}'
        area = action.get("area") or "screen"
        if area != "screen":
            line += f" area={area}"
        if action.get("var_name"):
            line += f' into={_q(action["var_name"])}'
        if area == "region" and action.get("search_regions"):
            rects = " ".join(_format_rect(r) for r in action["search_regions"])
            line += f" regions [{rects}]"
        return line
    if atype == "notify":
        line = f'notify {_q(name)} {_q(action.get("message", ""))}'
        if action.get("remote") is False:
            line += " remote=false"
        if action.get("screenshot"):
            line += " screenshot"
        if action.get("sound"):
            line += " sound"
        if action.get("desktop"):
            line += " desktop"
        return line
    if atype == "file_op":
        op = action.get("op") or "exists"
        line = f'file {_q(name)} op={op} path={_q(action.get("path", ""))}'
        allowed = _FILE_OP_FIELDS.get(op, ())
        for short, field in _FILE_KV_ALIASES.items():
            if field in allowed and action.get(field) not in (None, ""):
                line += f' {short}={_q(str(action[field]))}'
        for flag, field in _FILE_FLAG_ALIASES.items():
            if field in allowed and action.get(field):
                line += f" {flag}"
        if action.get("on_error") and action["on_error"] != "continue":
            line += f' on_error={action["on_error"]}'
        return line
    if atype == "run_command":
        line = f'command {_q(name)} {_q(action.get("command", ""))}'
        shell = action.get("shell") or "powershell"
        if shell != "powershell":
            line += f" shell={shell}"
        if action.get("working_dir"):
            line += f' dir={_q(action["working_dir"])}'
        if action.get("wait") is False:
            line += " nowait"
        else:
            if action.get("output_var"):
                line += f' into={_q(action["output_var"])}'
            if action.get("exit_code_var"):
                line += f' code={_q(action["exit_code_var"])}'
        if action.get("timeout") is not None:
            seconds = float(action["timeout"]) * unit_to_seconds_multiplier(
                action.get("timeout_unit", "s"))
            line += f" timeout={seconds:g}s"
        if action.get("on_error") and action["on_error"] != "continue":
            line += f' on_error={action["on_error"]}'
        return line
    if atype == "ai_task":
        line = (f'ai_task {_q(name)} {_q(action.get("prompt", ""))}'
                f' ai={_AI_TASK_NAMES.get(action.get("provider"), action.get("provider") or "?")}'
                f' dir={_q(action.get("working_dir", ""))}')
        if action.get("allow_edits") is True:
            line += " edits"
        if action.get("output_var"):
            line += f' into={_q(action["output_var"])}'
        if action.get("timeout") is not None:
            seconds = float(action["timeout"]) * unit_to_seconds_multiplier(action.get("timeout_unit", "s"))
            line += f" timeout={seconds:g}s"
        return line
    if atype == "text_edit":
        op = action.get("op") or "trim"
        line = (f'text_edit {_q(name)} into={_q(action.get("var_name", ""))} op={op}'
                f' from={_q(action.get("source_text", ""))}')
        allowed = _TEXT_OP_FIELDS.get(op, ())
        for short, field in _TEXT_KV_ALIASES.items():
            if field not in allowed or action.get(field) in (None, ""):
                continue
            value = action[field]
            line += (f' {short}={value}' if field in ("group", "start", "length")
                     else f' {short}={_q(str(value))}')
        for flag, field in (("regex", "use_regex"), ("case", "case_sensitive"),
                            ("all", "extract_all")):
            if field in allowed and action.get(field):
                line += f" {flag}"
        # 기본값(keep)은 생략한다 - 줄이 짧아야 읽힌다(화면 인식 클릭과 같은 규칙).
        if action.get("on_no_match") and action["on_no_match"] != "keep":
            line += f' on_no_match={action["on_no_match"]}'
        return line
    if atype == "capture_value":
        source = action.get("source") or "clipboard"
        line = (f'capture {_q(name)} into={_q(action.get("var_name", ""))}'
                f' from={source}')
        if source == "literal":
            line += f' value={_q(action.get("value", ""))}'
        if source == "timestamp" and action.get("format"):
            line += f' format={_q(action["format"])}'
        if source in ("qr", "barcode") and action.get("on_multiple"):
            line += f' on_multiple={action["on_multiple"]}'
        if source == "screen_text" and action.get("ocr_layout") in ("joined", "lines", "table"):
            line += f' layout={action["ocr_layout"]}'
        if action.get("on_error"):
            line += f' on_error={action["on_error"]}'
        if source in ("screen_text", "qr", "barcode") and action.get("search_regions"):
            rects = " ".join(_format_rect(r) for r in action["search_regions"])
            line += f' regions [{rects}]'
        return line
    if atype in ("single", "right", "middle"):
        verb = {"single": "click", "right": "right_click", "middle": "middle_click"}[atype]
        double = " double" if atype == "single" and action.get("double") is True else ""
        return f'{verb} {_q(name)} at {_format_point(coords[0])}{double}'
    if atype == "drag":
        duration = action.get("drag_duration", action.get("duration", 0.5))
        return f'drag {_q(name)} {_format_point(coords[0])} -> {_format_point(coords[1])} duration={duration}s'
    if atype in ("scroll_up", "scroll_down"):
        direction = "up" if atype == "scroll_up" else "down"
        # 파서가 받는 범위(1 이상 정수)로 맞춰서 내보낸다. 안 그러면 예전에 소수점이나
        # 0으로 저장된 액션이 든 매크로가 "내보내기는 되는데 다시 열리지 않는" 상태가 된다.
        try:
            amount = max(1, int(action.get("scroll_amount", 3)))
        except (TypeError, ValueError):
            amount = 3
        pos = "" if action.get("use_fixed_position", True) else " free"
        return f'scroll {direction} {_q(name)} at {_format_point(coords[0])} amount={amount}{pos}'
    if atype == "key_down":
        mods = " ".join(action.get("modifiers", []))
        mods = f" {mods}" if mods else ""
        return f'key {_q(name)} {action.get("key", "")}{mods}'
    if atype == "paste":
        source = action.get("source", "text")
        if source == "file":
            line = f'paste {_q(name)} file {_q(action.get("path", ""))}'
            encoding = action.get("encoding", "utf-8-sig")
            if encoding != "utf-8-sig":
                line += f" encoding={encoding}"
            return line
        return f'paste {_q(name)} text {_q(action.get("text", ""))}'
    if atype == "multi" and _is_simple_multi(action):
        pts = " ".join(_format_point(c) for c in coords)
        buttons = action.get("buttons") or []
        button = buttons[0] if buttons else "left"
        btn_part = f" button={button}" if button != "left" else ""
        intervals = action.get("intervals")
        interval_part = ""
        if intervals and len(intervals) == len(coords):
            interval_part = f' intervals={_q(",".join(str(v) for v in intervals))}'
        return f'multi {_q(name)} [{pts}]{btn_part}{interval_part}'
    return None  # complex multi / "record" / anything else - falls back to raw_action, see _format_raw_action_line


def _is_simple_multi(action):
    """True if a multi-click action only needs its coords list (+ an optional uniform button and
    per-point intervals, both fully representable in text) - all points share ONE button drawn
    from {left, right, scroll_up, scroll_down} with no per-point key/drag override, the case the
    plain `multi` verb covers. Deliberately NOT gated on interval uniformity: per-point intervals
    are a normal, always-preservable field (see `intervals=` in _parse_multi/_format_action_line),
    not a "complex" customization - real recordings almost never have perfectly uniform gaps, and
    advanced mode already lets a user hand-edit per-point intervals on an otherwise plain
    multi-click with no per-point button/key/drag override at all, so gating on it here would
    defeat the point of accepting non-left buttons in the first place. Anything else (per-point
    button/key/drag customization, or a screen-recorded "record" action, which shares this exact
    dict shape) needs the raw_action escape hatch (see _format_raw_action_line) -
    _execute_single_action's multi/record branch (macro_core.py) is far richer than "click N
    points" alone."""
    if action.get("type") != "multi":
        return False
    if action.get("click_snaps") or action.get("click_snap_slots"):
        return False
    buttons = action.get("buttons") or ["left"]
    unique_buttons = set(buttons)
    if len(unique_buttons) > 1 or next(iter(unique_buttons)) not in _MULTI_BUTTONS:
        return False
    if action.get("keys") and any(k for k in action["keys"]):
        return False
    if action.get("paths") and any(p for p in action["paths"]):
        return False
    if action.get("durations") and any(d != 100.0 for d in action["durations"]):
        return False
    if action.get("playback_speed") not in (None, 1.0):
        return False
    return True


_RAW_ACTION_EXCLUDED_KEYS = {"id", "name"}


def _format_raw_action_line(name, action):
    """Escape hatch for actions _format_action_line can't express: a complex multi-click or a
    screen-recorded ("record") action. Rather than inventing bespoke syntax for every per-point
    detail, the action's full spec (everything except id/name, handled separately) is base64-
    encoded as JSON - unambiguous and trivially round-trippable, at the cost of not being hand-
    writable. See the approved Script Mode plan's note allowing exactly this for multi-click's
    per-point details."""
    spec = {k: v for k, v in action.items() if k not in _RAW_ACTION_EXCLUDED_KEYS}
    payload = base64.b64encode(json.dumps(spec, ensure_ascii=False).encode("utf-8")).decode("ascii")
    return f'raw_action {_q(name)} type={action.get("type", "multi")} data={payload}'


def _format_action_declaration(name, action, assets_dir=None):
    """Readable pooled-action declaration plus opaque fields needed for lossless restoration."""
    line = _format_action_line(name, action, assets_dir)
    if line is None:
        line = _format_raw_action_line(name, action)
    elif not line.startswith("raw_action "):
        line += _format_action_flags(action)

    # Image bytes already live in script_assets and would dominate the text if duplicated here.
    # Everything else stays as preservation metadata so IDs and future action fields survive.
    preserved = {
        k: v for k, v in action.items()
        if k not in {"name", "images", "image_b64"}
    }
    if action.get("name") and name != action.get("name"):
        preserved["name"] = action["name"]   # 구분용 이름으로 적었다 - 원래 이름을 되살린다
    return (f"action {line} preserve={_encode_json_b64(preserved)}"
            f"{_alias_comment(name, action.get('name'))}")


def _resolve_condition_names(conditions):
    """Every condition needs a name to be referenced from script text, but conditions created
    before Script-B (or via advanced mode, which still doesn't require one) may have none -
    fall back to a positional placeholder, deduped so `when`/`condition` lines stay unambiguous."""
    return _disambiguate([(c.get("name") or f"조건{i + 1}") for i, c in enumerate(conditions)])


def _cycle_labels(cycles):
    """사이클을 글에 적을 이름. 이름이 겹치면(옛 파일·외부 데이터) 뒤의 것에 " (2)"를 붙인다 -
    예전에는 겹친 이름을 그대로 적어, 앱이 자기가 내보낸 글을 다시 읽지 못했다."""
    return _disambiguate([(c.get("name") or f"사이클{i + 1}") for i, c in enumerate(cycles)])


def _action_labels(actions, action_order=None):
    """액션 id -> 글에 적을 이름. 순서는 내보내기가 선언을 적는 순서(action_order, 그 밖의 것).
    이름이 겹친 두 액션을 같은 이름으로 적으면 다시 읽을 때 **하나로 합쳐졌다**(이름이 곧
    식별자라서) - 한 사이클의 클릭이 말없이 다른 액션의 좌표로 바뀌었다."""
    order = [aid for aid in (action_order or []) if aid in actions]
    order += [aid for aid in actions if aid not in order]
    labels = _disambiguate([(actions[aid].get("name") or "액션") for aid in order])
    return dict(zip(order, labels))


def _is_alias_of(label, original):
    """글에 적힌 이름이 원래 이름에 붙인 구분용 이름("원래 (N)")인지.

    이름이 겹친 것들은 글 안에서 " (2)"처럼 구분해 적는다. 그 구분용 이름이 다시 읽을 때
    **진짜 이름으로 굳으면** 안 된다 - 조건 이름은 앱에서 원래 겹칠 수 있고, 이름으로 이어진
    다른 것들(AI 체크포인트, 매크로 메타데이터, 실행 기록)이 원래 이름을 가리키고 있다."""
    if not original or not isinstance(label, str) or label == original:
        return False
    m = re.fullmatch(re.escape(original) + r" \((\d+)\)", label)
    return bool(m) and int(m.group(1)) >= 2


def _alias_comment(label, original):
    """구분용 이름으로 적은 줄 끝에 원래 이름을 밝혀 둔다(사람과 AI가 별개 이름으로 오해하지 않게)."""
    if original and label != original:
        return f"  # 이 글 안에서만 사용하는 구분용 이름 — 원래 이름: {_q(original)}"
    return ""


def _disambiguate(bases):
    names = []
    쓴이름 = set()
    for i, base in enumerate(bases):
        # 붙여 만든 이름이 **다른 조건의 진짜 이름**과 겹치면 안 된다. 예전에는 "겹치면
        # (2)를 붙인다"가 전부라, ["체력", "체력", "체력 (2)"]가 둘 다 "체력 (2)"로 나갔다.
        # 그러면 내보내기는 되는데 다시 읽을 때 "조건 이름이 중복되었습니다"로 막힌다 -
        # 스크립트 모드에서 열리지 않는 .ams가 만들어진다. 조건 이름에는 중복 방지가
        # 없고(액션·사이클과 달리 add_condition이 이름을 그대로 받는다), 한 번 왕복하면
        # "(2)"가 붙은 이름이 진짜 이름으로 굳으므로 평범한 사용에서도 도달한다.
        뒤에올_진짜이름 = set(bases[i + 1:])
        후보 = base
        n = 1
        while 후보 in 쓴이름 or (n > 1 and 후보 in 뒤에올_진짜이름):
            n += 1
            후보 = f"{base} ({n})"
        names.append(후보)
        쓴이름.add(후보)
    return names


def _get_condition_images(cond):
    """Same normalization as macro_core.MacroEngine._get_condition_images - no shared module
    between this file and the engine (or the frontend, which keeps its own JS copy for the same
    reason), so it's duplicated here rather than imported."""
    imgs = cond.get("images")
    if imgs:
        return imgs
    return [cond["image_b64"]] if cond.get("image_b64") else []


def _get_condition_texts(cond):
    txts = cond.get("texts")
    if txts:
        return txts
    return [cond["text_target"]] if cond.get("text_target") else []


def _format_condition_value(value):
    """변수 조건의 **견줄 값**. 글자는 따옴표로 감싼다.

    안 감싸면 세 가지가 한꺼번에 깨진다: 띄어쓰기가 든 값은 낱말이 둘로 쪼개져 줄이
    망가지고, 빈 값은 아무것도 안 남아 읽을 것이 없어지고, "007" 같은 값은 숫자 7로
    읽혀 **조용히 다른 조건**이 된다. 셋 다 결과는 "저장했다 열면 파일이 안 열린다"였다.

    숫자는 그대로 적는다 - 이미 나가 있는 파일의 바이트가 달라지지 않게 하려는 것이다.
    """
    if isinstance(value, bool):
        return _q(str(value))
    if isinstance(value, (int, float)):
        return _format_variable_number(value)
    return _q("" if value is None else str(value))


def _format_condition_line(cond, name, assets_dir):
    ctype = cond.get("cond_type", "image")
    trigger_mode = cond.get("trigger_mode", "always")
    tm_suffix = f" trigger_mode={trigger_mode}" if trigger_mode != "always" else ""
    regions = cond.get("search_regions")
    regions_suffix = f' regions [{" ".join(_format_rect(r) for r in regions)}]' if regions else ""
    mm_suffix = " match_mode=all" if cond.get("match_mode") == "all" else ""
    # 확인 주기. 지정된 조건에만 붙인다(없으면 엔진 기본 0.5초). 이 형식의 다른 시간 값과
    # 마찬가지로 초로 정규화해서 적는다 - interval_unit/loop_duration_unit이 전부 "s"로
    # 되돌아오는 것과 같은 규약이라, 500밀리초로 지정한 값은 0.5s로 왕복한다.
    poll_suffix = ""
    if cond.get("poll_interval") is not None:
        try:
            _poll_s = float(cond["poll_interval"]) * unit_to_seconds_multiplier(cond.get("poll_interval_unit", "s"))
            poll_suffix = f" poll={_poll_s:g}s"
        except (TypeError, ValueError):
            poll_suffix = ""

    if ctype == "signal":
        expect = cond.get("signal_expect", "ok")
        line = f'condition {_q(name)} signal {_q(cond.get("signal_name", ""))}'
        if expect != "ok":
            line += f" expect={expect}"
        return line + poll_suffix + tm_suffix

    if ctype == "agent":
        if (judgment.output_of(cond) != {"type": "boolean"} or cond.get("agent_executors") or cond.get("agent_fixed")
                or cond.get("agent_photo_window")):
            # v1에는 형식 있는 판단·판단 실행기를 적을 자리가 없다. 예/아니오로 줄여 쓰면 뜻이 바뀐다.
            raise ScriptExportError(
                f'AI 판단 "{name}"의 출력 형식·판단 실행기·고정한 답은 Script v1으로 사용할 수 없습니다(v2로 저장하세요).')
        prompt = json.dumps(cond.get("agent_prompt") or "이 조건이 충족되었습니까?", ensure_ascii=False)
        choices = cond.get("agent_choices") or ["예", "아니오"]
        choice_text = " ".join(json.dumps(str(value), ensure_ascii=False) for value in choices[:2])
        return f'condition {_q(name)} agent {prompt} choices [{choice_text}]{regions_suffix}'

    if ctype == "image":
        threshold = cond.get("threshold", 0.8)
        images = _get_condition_images(cond)
        filenames = _write_image_assets(images, name, assets_dir, f'이미지 조건 "{name}"')
        # Always emitted (even `images []` for zero elements) rather than conditionally falling
        # back to the old single-`ref=` form - this format's round-trip bar is
        # parse(generate(state)) == state, not generate(parse(text)) == text (matching the block-
        # mode canvas not preserving layout for the same reason), so one canonical output shape
        # per field is simpler and safer than picking between two on write.
        images_part = ' images [' + ' '.join(_q(fn) for fn in filenames) + ']'
        return (f'condition {_q(name)} image threshold={threshold}{images_part}{regions_suffix}'
                f'{search_window_suffix(cond)}{mm_suffix}{poll_suffix}{tm_suffix}')
    if ctype == "text":
        texts_part = ' texts [' + ' '.join(_q(t) for t in _get_condition_texts(cond)) + ']'
        tx_suffix = " text_match=word" if cond.get("text_match") == "word" else ""
        return (f'condition {_q(name)} text{texts_part}{regions_suffix}{search_window_suffix(cond)}'
                f'{mm_suffix}{tx_suffix}{poll_suffix}{tm_suffix}')
    if ctype == "variable":
        return (f'condition {_q(name)} variable {cond.get("var_name", "")} '
                f'{cond.get("var_operator", "==")} '
                f'{_format_condition_value(cond.get("var_value", 0))}'
                f'{poll_suffix}{tm_suffix}')
    if ctype == "time":
        mode = cond.get("time_mode", "once")
        sync_part = f' sync={_q(cond["sync_url"])}' if cond.get("sync_url") else ""
        if mode == "once":
            return f'condition {_q(name)} time once at {cond.get("scheduled_date", "")} {cond.get("scheduled_time", "00:00:00")}{sync_part}{poll_suffix}{tm_suffix}'
        return (f'condition {_q(name)} time daily at {cond.get("scheduled_time", "00:00:00")}'
                f'{weekdays_suffix(cond)}{sync_part}{poll_suffix}{tm_suffix}')
    return None  # unknown cond_type - shouldn't happen, skip rather than emit garbage


def _after_loop_wait(item):
    """실행 순서 줄의 '되풀이가 다 끝난 뒤 한 번 기다리기'(초). 엔진(macro_core.after_loop_wait_seconds)과 같은 규칙."""
    try:
        value = float((item or {}).get("after_loop_wait") or 0)
    except (TypeError, ValueError, OverflowError):
        return 0.0
    return value if value == value and value not in (float("inf"),) and value > 0 else 0.0


def weekdays_suffix(cond):
    """'매일' 시간 조건의 요일 표기(` days=mon,tue,wed,thu,fri`). 매일이면 빈 텍스트 - 예전 글과 똑같다."""
    days = time_condition_weekdays(cond)
    return f' days={",".join(WEEKDAY_CODES[d] for d in days)}' if days else ""


def _format_tasks_b64(tasks):
    return base64.b64encode(json.dumps(tasks or [], ensure_ascii=False).encode("utf-8")).decode("ascii")


def _format_directive_suffix(step, dual_sequence_fields=False):
    """Inverse of _parse_directive_fields - see that function's docstring for why
    `dual_sequence_fields` (True only for cycle-internal `when` steps) changes which field names
    a `sequence` directive's not-detected branch reads from."""
    parts = []
    if step.get("timeout", 0):
        parts.append(f'timeout={_format_seconds(step["timeout"], step.get("timeout_unit", "s"))}')
    if step.get("remote_alert_on_trigger"):
        parts.append("alert=true")
    after = step.get("after_trigger", "resume")
    if after != "resume":
        parts.append(f"after={after}")
    nd = step.get("not_detected_action", "skip")
    if nd != "skip":
        parts.append(f"on_timeout={nd}")

    if after == "variable_edit" or nd == "variable_edit":
        parts.append(f'var={step.get("var_edit_name", "")}')
        if step.get("var_edit_operator") == "expr" or step.get("var_edit_expression"):
            parts.append(f'var_expr={_q(step.get("var_edit_expression", ""))}')
        else:
            parts.append(f'var_op={step.get("var_edit_operator", "=")}')
            parts.append(f'var_val={step.get("var_edit_value", 0)}')

    if after == "change_order" or nd == "change_order":
        parts.append(f'order={_q(step.get("new_order", "1"))}')
        if step.get("change_order_loop_mode", "infinite") == "count":
            parts.append(f'order_loop=count:{step.get("change_order_loop_val", 0)}')
        else:
            parts.append("order_loop=infinite")

    if after == "sequence":
        parts.append(f'tasks={_format_tasks_b64(step.get("sequence_tasks"))}')
        after_seq = step.get("after_sequence", "resume")
        if after_seq != "resume":
            parts.append(f"after_seq={after_seq}")

    if nd == "sequence":
        if dual_sequence_fields:
            parts.append(f'on_timeout_tasks={_format_tasks_b64(step.get("nd_sequence_tasks"))}')
            after_seq = step.get("nd_after_sequence", "resume")
            if after_seq != "resume":
                parts.append(f"on_timeout_after_seq={after_seq}")
        elif after != "sequence":
            # Sequence-level triggers share ONE pair - already emitted above if after=="sequence".
            parts.append(f'tasks={_format_tasks_b64(step.get("sequence_tasks"))}')
            after_seq = step.get("after_sequence", "resume")
            if after_seq != "resume":
                parts.append(f"after_seq={after_seq}")

    return (" " + " ".join(parts)) if parts else ""


_VAR_STEP_OP_TO_TOKEN = {
    "=": "=", "+": "+=", "-": "-=", "*": "*=", "/": "/=", "%": "%=",
}


def _format_wait_line(step, indent):
    """Inverse of _parse_wait - fixed/random/sequence, see that function's docstring for the
    field-name mapping this mirrors (_calculate_action_wait_time, macro_core.py)."""
    mode = step.get("interval_mode", "fixed")
    if mode == "expr":
        line = f'{indent}wait expr={_q(str(step.get("interval_expression", "")))}'
        unit = step.get("interval_expr_unit") or step.get("interval_unit", "s")
        if unit != "s":
            line += f' unit={unit}'
        fallback = _seconds_value(step.get("interval", 0), step.get("interval_unit", "s"))
        if fallback:
            line += f' fallback={_format_seconds(fallback)}'
        return line
    if mode == "random":
        minimum = _format_seconds(step.get("interval_min", 0), step.get("interval_min_unit", "s"))
        maximum = _format_seconds(step.get("interval_max", 0), step.get("interval_max_unit", "s"))
        return f'{indent}wait random min={minimum} max={maximum}'
    if mode == "sequence":
        seq_type = step.get("sequence_type", "arithmetic")
        unit = step.get("interval_unit", "s")
        multiplier = unit_to_seconds_multiplier(unit)
        if seq_type == "custom":
            values = []
            for raw in str(step.get("seq_custom", "")).split(","):
                if raw.strip():
                    try:
                        values.append(f"{float(raw.strip()) * multiplier:g}")
                    except ValueError:
                        values.append(raw.strip())
            return f'{indent}wait sequence type=custom values={_q(",".join(values))}'
        start = float(step.get("seq_start", 0)) * multiplier
        # 등비의 공비는 배율 - 초로 바꿔 적을 때도 단위를 곱하지 않는다.
        seq_step = float(step.get("seq_step", 0)) * (1.0 if seq_type == "geometric" else multiplier)
        return f'{indent}wait sequence type={seq_type} start={start:g} step={seq_step:g}'
    interval = step.get("interval", 0)
    if "interval" in step:
        return f"{indent}wait {_format_seconds(interval, step.get('interval_unit', 's'))}"
    return None


def _format_steps(
    steps, actions_pool, cond_names, indent, assets_dir=None, include_preserve=True,
    action_labels=None,
):
    """Renders a flat engine step list (as stored on a cycle) back into indented script lines,
    reconstructing `when` nesting from trigger/trigger_end marker pairs (the inverse of
    _parse_cycle_steps' flattening) - recurses for nested triggers-inside-triggers."""
    lines = []
    i = 0
    while i < len(steps):
        step = steps[i]
        if not isinstance(step, dict):
            i += 1
            continue

        # 꺼둔 스텝은 `off ` 접두어로 내보낸다(_parse_cycle_steps가 같은 형태를 되읽는다).
        # 이게 없으면 내보낸 스크립트를 적용하는 왕복 한 번만으로 꺼둔 상태가 조용히
        # 사라져 다시 켜진다.
        off = "off " if step.get("enabled") is False else ""

        if step.get("type") == "trigger":
            c_idx = step.get("cond_index", -1)
            cond_name = cond_names[c_idx] if 0 <= c_idx < len(cond_names) else f"조건{c_idx + 1}"
            trigger_preserved = {k: v for k, v in step.items() if k not in {"cond_index"}}
            trigger_line = (
                f'{indent}{off}when {_q(cond_name)}'
                f'{" check=once" if step.get("check_once") else ""}'
                f'{_format_directive_suffix(step, dual_sequence_fields=True)}')
            if include_preserve:
                trigger_line += f' preserve={_encode_json_b64(trigger_preserved)}'
            lines.append(trigger_line + ':')
            depth = 1
            j = i + 1
            body = []
            while j < len(steps) and depth > 0:
                s = steps[j]
                if isinstance(s, dict) and s.get("type") == "trigger":
                    depth += 1
                elif isinstance(s, dict) and s.get("type") == "trigger_end":
                    depth -= 1
                    if depth == 0:
                        break
                body.append(s)
                j += 1
            body_lines = _format_steps(
                body, actions_pool, cond_names, indent + "    ", assets_dir,
                include_preserve=include_preserve, action_labels=action_labels)
            lines.extend(body_lines if body_lines else [indent + "    # (비어 있음)"])
            i = j + 1
            continue

        if step.get("type") == "trigger_end":
            i += 1
            continue

        if step.get("type") == "record_group_start":
            label = step.get("label", "화면 녹화 분할")
            lines.append(f'{indent}{off}group {_q(label)}:')
            depth = 1
            j = i + 1
            body = []
            while j < len(steps) and depth > 0:
                s = steps[j]
                if isinstance(s, dict) and s.get("type") == "record_group_start":
                    depth += 1
                elif isinstance(s, dict) and s.get("type") == "record_group_end":
                    depth -= 1
                    if depth == 0:
                        break
                body.append(s)
                j += 1
            body_lines = _format_steps(
                body, actions_pool, cond_names, indent + "    ", assets_dir,
                include_preserve=include_preserve, action_labels=action_labels)
            lines.extend(body_lines if body_lines else [indent + "    # (비어 있음)"])
            i = j + 1
            continue

        if step.get("type") == "record_group_end":
            i += 1
            continue

        if step.get("type") == "variable_edit":
            if step.get("var_edit_operator") == "expr" or step.get("var_edit_expression"):
                lines.append(
                    f'{indent}{off}var {step.get("var_edit_name", "")} := '
                    f'{step.get("var_edit_expression", "0")}')
            else:
                op = _VAR_STEP_OP_TO_TOKEN.get(step.get("var_edit_operator", "="), "=")
                lines.append(f'{indent}{off}var {step.get("var_edit_name", "")} {op} {step.get("var_edit_value", 0)}')
            i += 1
            continue

        action = actions_pool.get(step.get("action_id"))
        if action:
            label = (action_labels or {}).get(step.get("action_id")) or action.get("name", "액션")
            action_line = _format_action_line(label, action, assets_dir)
            if action_line is None:
                action_line = _format_raw_action_line(label, action)
            if (step.get("loop_mode") == "count" and step.get("loop_count", 1) != 1
                    and _repeat_ok(step.get("loop_count", 1))):
                action_line += f' repeat={step.get("loop_count", 1)}'
            elif step.get("loop_mode") == "duration":
                action_line += (
                    " repeat=duration:"
                    + _format_seconds(step.get("loop_duration", 60), step.get("loop_duration_unit", "s"))
                )
            # raw_action은 스펙 전체를 base64로 담고 있어 이미 이 정보를 갖고 있다.
            # 거기에 또 붙이면 읽을 때 두 곳에서 같은 값을 받게 되므로 붙이지 않는다.
            if not action_line.startswith("raw_action "):
                action_line += _format_action_flags(action)
            if include_preserve:
                preserved_step = {k: v for k, v in step.items() if k != "action_id"}
                action_line += f" preserve={_encode_json_b64(preserved_step)}"
            lines.append(indent + off + action_line)
            retry_line = _format_retry_line(action, indent + off, cond_names)
            if retry_line:
                lines.append(retry_line)
            wait_line = _format_wait_line(step, indent)
            if wait_line:
                lines.append(wait_line)
        i += 1
    return lines


def _repeat_ok(count):
    """`repeat` 자리에 적어도 되는 값인지. 파서는 1 이상만 받는데(repeat 0/-3은 거부),
    생성기가 그대로 적어버리면 **앱이 자기가 만든 스크립트를 못 읽는다** - 반복 횟수가 0인
    매크로는 스크립트 모드에서 아예 열리지 않았다.

    안 적으면 그 자리는 "1회"로 읽힌다. 값을 잃는 것처럼 보이지만, 0/음수는 애초에 그
    액션이 한 번도 실행되지 않는 고장난 상태다(반복 루프가 첫 바퀴에서 빠져나온다).
    서버도 같은 방향으로 1로 되돌리므로(_loop_count_or_1) 앱 전체가 일관되게 고쳐준다."""
    try:
        return int(count) >= 1
    except (TypeError, ValueError):
        return False


def _format_window_binding(wb):
    """사이클 헤더 뒤에 붙는 ` window="제목" [process="exe"] [align=x,y,w,h]`. 안 쓰면 빈 문자열."""
    if not wb or not wb.get("enabled"):
        return ""
    parts = [f' window={_q(wb.get("title_pattern", ""))}']
    if wb.get("process_name"):
        parts.append(f'process={_q(wb["process_name"])}')
    if wb.get("align_enabled"):
        parts.append('align={},{},{},{}'.format(
            int(wb.get("align_x", 0)), int(wb.get("align_y", 0)),
            int(wb.get("align_width", 1280)), int(wb.get("align_height", 720))))
    return " ".join(parts) if len(parts) == 1 else parts[0] + " " + " ".join(parts[1:])


def _parse_window_binding(kv):
    """사이클 헤더의 window=/process=/align= 를 window_binding dict으로. 없으면 None."""
    if "window" not in kv:
        return None
    wb = {"enabled": True, "title_pattern": kv["window"],
          "process_name": kv.get("process", ""), "align_enabled": False,
          "align_x": 0, "align_y": 0, "align_width": 1280, "align_height": 720}
    if "align" in kv:
        try:
            x, y, w, h = [int(v) for v in kv["align"].split(",")]
            wb.update(align_enabled=True, align_x=x, align_y=y,
                      align_width=w, align_height=h)
        except (ValueError, AttributeError):
            # 형식이 깨졌으면 정렬만 끈다 - 창 바인딩 자체는 살린다. 다만 조용히 끄지 않는다.
            _scope_warn(f'align={kv["align"]} 형식이 올바르지 않아 창 정렬을 껐습니다'
                        f'(창 바인딩은 유지). 형식: align=x,y,너비,높이')
    return wb


def _format_retry_line(action, indent, cond_names):
    """🔁 실패하면 다시 시도를 `retry ...` 한 줄로. 안 켜져 있으면 None.

    조건은 번호가 아니라 **이름**으로 적는다 - 사람이 읽고 고칠 수 있어야 하고, 조건 순서가
    바뀌어도 스크립트가 엉뚱한 조건을 가리키지 않는다. 시간은 이 형식의 다른 값들과 같이
    초로 정규화한다(앱에서 500밀리초로 지정해도 `timeout=0.5s`로 나간다).
    """
    if not action.get("retry_enabled"):
        return None
    c_idx = action.get("retry_cond_index")
    if c_idx is None or not (0 <= c_idx < len(cond_names)):
        return None
    try:
        timeout = float(action.get("retry_timeout", 3.0)) * unit_to_seconds_multiplier(
            action.get("retry_timeout_unit", "s"))
    except (TypeError, ValueError):
        timeout = 3.0
    parts = [f'retry cond={_q(cond_names[c_idx])}']
    if action.get("retry_expect") == "disappear":
        parts.append("expect=disappear")
    parts.append(f"timeout={timeout:g}s")
    parts.append(f'max={int(action.get("retry_max", 3))}')
    on_fail = action.get("retry_on_fail", "continue")
    if on_fail != "continue":
        parts.append(f"onfail={on_fail}")
    return indent + " ".join(parts)


def generate_script(data, assets_dir=None, *, include_preserve=True, version=2,
                    comments_from=None, comments_fragment=None):
    """상태 -> .ams 글. **기본은 Script v2 정식 모양**이다(F-3, script_v2_writer.render) - 앱과 AI 경로가
    새로 쓰는 .ams는 모두 v2다. `version=1`은 옛 v1 생성기(아래)로, 옛 파일 형식을 확인하는 시험과
    비교용으로만 남겨 둔다. v2에서 `include_preserve`는 쓰지 않는다(v2에는 preserve=가 없다).

    `comments_from`(이 상태를 만든 원문)과 `comments_fragment`(방금 적용한 부분 수정 조각)를 주면 그
    글들의 주석을 같은 문장 옆으로 옮겨 붙인다 - 다시 써도 사용자·AI가 남긴 주석이 사라지지 않는다."""
    if version == 1:
        if (data or {}).get("inputs"):
            # v1에는 입력 선언 문법이 없다. 조용히 빼면 실행 계약이 사라진 파일이 나온다.
            raise ValueError("입력 선언(input)이 있는 매크로는 Script v1로 사용할 수 없습니다")
        return _generate_script_v1(data, assets_dir, include_preserve=include_preserve)
    if version != 2:
        raise ValueError(f"사용할 수 있는 형식은 1과 2뿐입니다: {version}")
    import script_v2_writer
    return script_v2_writer.render(data, assets_dir=assets_dir, comments_from=comments_from,
                                   fragment=comments_fragment)


def _generate_script_v1(data, assets_dir=None, *, include_preserve=True):
    """Inverse of parse_script - `data` must be shaped like MacroEngine.save_to_file()'s dict.

    `assets_dir`, if given, is where image conditions' base64 payload gets written out as a real
    .png file (referenced from the emitted text via `ref="name.png"`); without it, image
    conditions are still emitted but without image data (round-trip will lose the picture).

    Script-A scope: cycle bodies of plain action steps, one sequence block of plain cycle runs.
    Script-B scope adds: `condition` declarations, `when` trigger blocks (with nested bodies),
    and standalone `var` statements inside cycles.
    Script-C scope adds: `sequence repeat duration Xs:`, and `when`/`watch` trigger statements
    inside `sequence:`. Also adds `group "label":` visual containers (record_group_start/end).
    Script-D scope (full-coverage cleanup) adds: random/sequence cycle-step wait, search_regions,
    change_order/sequence trigger directives, sequence-trigger target/trigger_mode, the
    raw_action escape hatch (any action _format_action_line can't express cleanly - a complex
    multi-click or a "record" action - round-trips via base64-encoded JSON instead of silently
    disappearing), and a per-step `repeat=N` suffix on the action line when the step's
    loop_mode is "count" (mirrors blocks.js's automouse_step_repeat sibling block). What's still
    NOT emitted: randomizing a `run cycle ... wait` gap (only cycle-step waits expose
    random/sequence in text) and the item-level trigger_mode override on conditions themselves
    duplicated per-sequence-item (script mode's `condition` declaration is the single source of
    truth for trigger_mode; a sequence item's own override is only emitted if the engine state
    actually has one set). Full-state declarations and `preserve=` metadata retain fields that do
    not have useful readable syntax, including non-fixed run-cycle gaps and stable action IDs.
    """
    actions_pool = data.get("actions", {})
    cycles = data.get("cycles", [])
    conditions = data.get("conditions", [])
    cond_names = _resolve_condition_names(conditions)
    cycle_names = _cycle_labels(cycles)
    action_labels = _action_labels(actions_pool, data.get("action_order"))
    lines = []

    state_payload = {
        "schema_version": data.get("schema_version", 0),
        "global_monitors": data.get("global_monitors", []),
        "global_cycle_order": data.get("global_cycle_order", ""),
        "global_cycles": data.get("global_cycles", []),
        "global_loop_mode": data.get("global_loop_mode", "infinite"),
        "global_loop_count": data.get("global_loop_count", 1),
        "global_loop_duration": data.get("global_loop_duration", 60.0),
        "global_loop_duration_unit": data.get("global_loop_duration_unit", "s"),
    }
    # 실행 중 동작의 '이 매크로만' 칸 - 글을 다녀와도 '모든 매크로 기본값을 따름'이 이 매크로만으로 바뀌지 않게.
    if isinstance(data.get("run_overrides"), dict):
        state_payload["run_overrides"] = dict(data["run_overrides"])
        state_payload["run_values"] = {key: bool(data.get(key, RUN_BEHAVIOR_FACTORY[key])) for key in RUN_BEHAVIOR_KEYS}
    if include_preserve:
        lines.append(
            "state "
            f"hide_overlay={'true' if data.get('hide_overlay', False) else 'false'} "
            f"use_antiban={'true' if data.get('use_antiban', True) else 'false'} "
            f"stop_on_user_input={'true' if data.get('stop_on_user_input', False) else 'false'} "
            f"skip_run_options_prompt={'true' if data.get('skip_run_options_prompt', False) else 'false'} "
            f"current_cycle={int(data.get('current_cycle_idx', 0) or 0)} "
            f"data={_encode_json_b64(state_payload)}"
        )

    variables = data.get("variables") or {}
    initial = data.get("variable_initial") or {}
    for name in dict.fromkeys([*variables.keys(), *initial.keys()]):
        raw = variables.get(name, initial.get(name, 0))
        per_pc = " per_pc" if name in (data.get("per_pc_variables") or []) else ""
        if isinstance(raw, str):
            line = f'variable {_q(name)} text={_q(raw)}'
            if name in initial and isinstance(initial[name], str):
                line += f' initial_text={_q(initial[name])}'
            lines.append(line + per_pc)
            continue
        # `%g`의 기본 유효숫자 6자리를 쓰면 **저장했다 여는 것만으로 값이 바뀐다** -
        # 99999.99가 100000으로, 1234567.891이 1234570으로 조용히 변했다(실측).
        # 엔진이 변수를 글자로 옮길 때 쓰는 것과 **같은 규칙**을 써야 한다. 한쪽만
        # 고치면 화면에 보이는 값과 파일에 적히는 값이 어긋난다.
        line = f'variable {_q(name)} value={_format_variable_number(raw)}'
        if name in initial:
            line += f' initial={_format_variable_number(initial[name])}'
        lines.append(line + per_pc)

    if include_preserve:
        ordered_action_ids = list(data.get("action_order") or [])
        ordered_action_ids.extend(aid for aid in actions_pool if aid not in ordered_action_ids)
        for aid in ordered_action_ids:
            action = actions_pool.get(aid)
            if action:
                lines.append(_format_action_declaration(
                    action_labels.get(aid) or action.get("name", "액션"), action, assets_dir))
    if lines:
        lines.append("")

    for cycle_index, cycle in enumerate(cycles):
        name = cycle_names[cycle_index]
        loop_mode = cycle.get("loop_mode", "once")
        header = f'cycle {_q(name)}'
        if loop_mode == "for_each":
            # 🔁 목록마다 반복. `each=`가 곧 이 반복 방식의 표시라 repeat과 함께 나오지
            # 않는다(파서도 둘을 함께 받지 않는다).
            header += f' each={_q(cycle.get("for_each_var", ""))}'
            if cycle.get("for_each_item_var"):
                header += f' as={_q(cycle["for_each_item_var"])}'
            if cycle.get("for_each_index_var"):
                header += f' index={_q(cycle["for_each_index_var"])}'
        elif loop_mode == "count" and _repeat_ok(cycle.get("loop_count", 1)):
            header += f' repeat {cycle.get("loop_count", 1)}'
        elif loop_mode == "duration":
            header += " repeat duration " + _format_seconds(
                cycle.get("loop_duration", 60.0), cycle.get("loop_duration_unit", "s"))
        # 창 바인딩. 이게 빠져 있으면 스크립트를 한 번 열었다 저장하는 것만으로 사이클이
        # 창에서 풀려버린다 - 안의 상대 좌표 액션들이 기준점을 잃는다.
        header += _format_window_binding(cycle.get("window_binding") or {})
        if include_preserve:
            cycle_preserved = {k: v for k, v in cycle.items() if k not in {"name", "actions"}}
            if cycle.get("name") and name != cycle.get("name"):
                cycle_preserved["name"] = cycle["name"]   # 구분용 이름 - 원래 이름을 되살린다
            header += f" preserve={_encode_json_b64(cycle_preserved)}"
        lines.append(header + ":" + _alias_comment(name, cycle.get("name")))
        raw_steps = [s for s in cycle.get("actions", []) if isinstance(s, dict)]
        body_lines = _format_steps(
            raw_steps, actions_pool, cond_names, "    ", assets_dir,
            include_preserve=include_preserve, action_labels=action_labels)
        lines.extend(body_lines if body_lines else ["    # (비어 있음)"])
        lines.append("")

    if conditions:
        for cond, name in zip(conditions, cond_names):
            line = _format_condition_line(cond, name, assets_dir)
            if line:
                if include_preserve:
                    condition_preserved = {
                        k: v for k, v in cond.items()
                        if k not in {"name", "images", "image_b64"}
                    }
                    if cond.get("name") and name != cond.get("name"):
                        condition_preserved["name"] = cond["name"]   # 구분용 이름 - 원래 이름을 되살린다
                    line += f" preserve={_encode_json_b64(condition_preserved)}"
                lines.append(line + _alias_comment(name, cond.get("name")))
        lines.append("")

    gs = data.get("global_sequence", [])
    if gs:
        loop_mode = data.get("global_loop_mode", "infinite")
        header = "sequence"
        if loop_mode == "count" and _repeat_ok(data.get("global_loop_count", 1)):
            header += f' repeat {data.get("global_loop_count", 1)}'
        elif loop_mode == "duration":
            header += " repeat duration " + _format_seconds(
                data.get("global_loop_duration", 60.0), data.get("global_loop_duration_unit", "s"))
        else:
            header += " repeat infinite"
        lines.append(header + ":")
        for item in gs:
            if item.get("type") == "cycle":
                cyc = cycles[item["cycle_index"]] if 0 <= item.get("cycle_index", -1) < len(cycles) else None
                if cyc is None:
                    continue
                run_line = f'    run cycle {_q(cycle_names[item["cycle_index"]])}'
                if item.get("loop_mode") == "count" and _repeat_ok(item.get("loop_count", 1)):
                    run_line += f' repeat {item.get("loop_count", 1)}'
                elif item.get("loop_mode") == "duration":
                    run_line += " repeat duration " + _format_seconds(
                        item.get("loop_duration", 60), item.get("loop_duration_unit", "s"))
                interval = item.get("interval", 0)
                if item.get("interval_mode", "fixed") == "fixed" and interval and interval > 0:
                    run_line += " wait " + _format_seconds(interval, item.get("interval_unit", "s"))
                if _after_loop_wait(item) > 0:
                    run_line += " then_wait " + _format_seconds(_after_loop_wait(item), "s")
                if include_preserve:
                    item_preserved = {k: v for k, v in item.items() if k != "cycle_index"}
                    run_line += f" preserve={_encode_json_b64(item_preserved)}"
                lines.append(run_line)
            elif item.get("type") == "trigger":
                c_idx = item.get("condition_index", -1)
                cond_name = cond_names[c_idx] if 0 <= c_idx < len(cond_names) else f"조건{c_idx + 1}"
                verb = "watch" if item.get("is_background") else "when"
                prefix_parts = []
                # 대상 칸이 없는 옛 항목은 엔진이 '첫 사이클 실행'으로 돈다(_execute_trigger_target
                # 기본값). 글에서 그 사실이 보이도록 엔진이 실제로 쓰는 대상을 적는다.
                t_type = item.get("target_type", "cycle")
                if t_type == "cycle":
                    t_idx = item.get("target_index", 0 if "target_type" not in item else -1)
                    cyc = cycles[t_idx] if 0 <= t_idx < len(cycles) else None
                    if cyc:
                        prefix_parts.append(f'target=cycle target_name={_q(cycle_names[t_idx])}')
                elif t_type == "action":
                    act = actions_pool.get(item.get("action_id"))
                    if act:
                        prefix_parts.append(f'target=action target_name='
                                            f'{_q(action_labels.get(item.get("action_id")) or act.get("name", "액션"))}')
                if item.get("trigger_mode"):
                    prefix_parts.append(f'trigger_mode={item["trigger_mode"]}')
                prefix = (" " + " ".join(prefix_parts)) if prefix_parts else ""
                trigger_line = f'    {verb} {_q(cond_name)}{prefix}{_format_directive_suffix(item)}'
                if include_preserve:
                    item_preserved = {k: v for k, v in item.items() if k != "condition_index"}
                    trigger_line += f' preserve={_encode_json_b64(item_preserved)}'
                lines.append(trigger_line)

    return "\n".join(lines).rstrip() + "\n"
