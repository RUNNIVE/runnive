# SPDX-FileCopyrightText: 2026 ORNel
# SPDX-License-Identifier: GPL-3.0-only
"""Ornel Script v2 쓰기 (Step F-3).

앱과 AI 경로가 새로 쓰거나 다시 저장하는 .ams는 이 모듈이 만드는 **v2 정식 모양**이다. 읽기는
script_format.parse_script가 v1·v2를 모두 맡는다(v1 파일은 다시 저장할 때에만 v2로 바뀐다).

v2의 약속 (SCRIPT_FORMAT.md "Script v2"):
  - **본문만으로 실행이 정해진다.** 실행에 쓰이는 값은 모두 사람이 읽는 문장으로 적는다.
  - `meta`에는 이 버전이 실행과 무관하다고 아는 칸(화면의 기억값)만 - 지워도 실행이 같다.
  - `keep`에는 이 버전이 모르는 칸만(더 새 Ornel이 만든 설정) - 해석하지 않고 그대로 둔다.
  - Base64·내부 id·쓸데없는 내부 열거값을 적지 않는다. 기본값은 생략하되 대기 시간은 숨기지 않는다.
  - 같은 상태는 언제나 같은 글이 된다(값 하나를 바꾸면 그 줄만 바뀐다).

쓰는 방법: 본문을 만든 뒤 **다시 읽어** 원래 상태와 칸마다 견준다. 본문이 말하지 못한 칸만 남는데,
모르는 칸은 keep, 실행과 무관한 기억값은 meta, 기본값과 같은 것은 버린다. 마지막으로 다 쓴 글을 다시
읽어 **실행에 쓰이는 값(runtime_view)이 원래와 같은지** 확인하고, 다르면 저장하지 않고 멈춘다
(ScriptExportError) - 뜻이 바뀐 파일이 조용히 만들어지는 것보다 저장이 멈추는 편이 낫다.
"""

import base64
import copy
import hashlib
import json
import math
import re
from decimal import Decimal

import judgment
import script_format as sf
from macro_core import SCHEMA_VERSION, step_is_enabled, unit_to_seconds_multiplier, run_overrides_from, run_defaults

_MISSING = object()
_MARKERS = ("trigger_end", "record_group_start", "record_group_end")
_RUNTIME_SKIP = ("trigger_end", "record_group_start", "record_group_end")


# ====================================================
# 숫자·시간을 정확히 적기
# ====================================================
# v1은 `:g`(유효숫자 6자리)로 적고 잃는 자리를 preserve=로 되살렸다. v2에는 preserve=가 없으므로
# 값을 **그대로** 적는다(0.1은 0.1, 1234567.891은 1234567.891, 지수 표기는 쓰지 않는다).

def _num(value):
    f = float(value)
    if not math.isfinite(f):
        raise ValueError(f"유한한 숫자가 아닙니다: {value}")
    if f.is_integer() and abs(f) < 1e15:
        return str(int(f))
    text = repr(f)
    if "e" in text or "E" in text:
        text = format(Decimal(text), "f")
    return text


def _float(value, default):
    try:
        f = float(value)
    except (TypeError, ValueError):
        return default
    return f if math.isfinite(f) else default


_UNIT_CODES = {0.001: "ms", 1.0: "s", 60.0: "m", 3600.0: "h"}


def _unit_code(unit):
    return _UNIT_CODES[unit_to_seconds_multiplier(unit or "s")]


def _time(value, unit="s"):
    """`500ms`·`1.5s`·`2m`·`1h` - 사용자가 고른 단위를 그대로 쓴다(한글 단위는 같은 뜻의 기호로)."""
    return _num(_float(value, 0.0)) + _unit_code(unit)


def _seconds(value, unit="s"):
    return _float(value, 0.0) * unit_to_seconds_multiplier(unit or "s")


# ====================================================
# 이름표: 겹친 이름은 "이름"@N
# ====================================================

def _labels(bases):
    counts = {}
    for b in bases:
        counts[b] = counts.get(b, 0) + 1
    seen, out = {}, []
    for b in bases:
        if counts[b] > 1:
            seen[b] = seen.get(b, 0) + 1
            out.append((b, seen[b]))
        else:
            out.append((b, None))
    return out


def _word(value):
    """옵션 값: 띄어쓰기·따옴표·= 같은 글자가 없으면 그대로, 있으면 따옴표로 감싼다."""
    text = "" if value is None else str(value)
    return text if text and re.fullmatch(r'[^\s"=#\[\]()]+', text) else sf._q(text)


def _ref(label):
    """("이름", N) -> `"이름"@N` / `"이름"`."""
    base, n = label
    return sf._q(base) + (f"@{n}" if n else "")


_FIRST_QUOTED = re.compile(r'"(?:[^"\\]|\\.)*"')


def _mark_first_name(line, label):
    """액션 문장의 이름(첫 따옴표 묶음) 뒤에 @N을 붙인다."""
    if not label[1]:
        return line
    m = _FIRST_QUOTED.search(line)
    return line[:m.end()] + f"@{label[1]}" + line[m.end():]


def _checkpoint_default(label):
    base, n = label
    return base if n in (None, 1) else f"{base} ({n})"


# ====================================================
# 대기·반복 문구
# ====================================================

_STEP_RUNTIME_DEFAULTS = {   # 사이클 스텝에 칸이 없을 때 엔진이 쓰는 값(_execute_cycle_logic_body)
    "interval": 1.0, "interval_unit": "s", "interval_mode": "fixed", "interval_min": 0.5,
    "interval_max": 2.0, "interval_min_unit": "s", "interval_max_unit": "s", "loop_mode": "count",
    "loop_count": 1, "loop_duration": 60.0, "loop_duration_unit": "s", "sequence_type": "arithmetic",
    "seq_start": 0.0, "seq_step": 0.0, "seq_custom": "", "interval_expression": "",
}
_ITEM_RUNTIME_DEFAULTS = {   # 실행 순서의 사이클 항목(_macro_loop)
    "interval": 0.0, "interval_unit": "s", "interval_mode": "fixed", "interval_min": 0.0,
    "interval_max": 0.0, "interval_min_unit": "s", "interval_max_unit": "s", "loop_mode": "once",
    "loop_count": 1, "loop_duration": 60.0, "loop_duration_unit": "s", "sequence_type": "arithmetic",
    "seq_start": 0.0, "seq_step": 0.0, "seq_custom": "",
}
_ACTION_RUNTIME_DEFAULTS = {  # 액션을 직접 실행할 때(_run_action_with_retry, 엔진 기본 대기 1초)
    "interval": 1.0, "interval_unit": "s", "interval_mode": "fixed", "interval_min": 0.0,
    "interval_max": 0.0, "interval_min_unit": "s", "interval_max_unit": "s", "loop_mode": "once",
    "loop_count": 1, "loop_duration": 60.0, "loop_duration_unit": "s", "sequence_type": "arithmetic",
    "seq_start": 0.0, "seq_step": 0.0, "seq_custom": "", "interval_expression": "",
}


def _with_defaults(obj, defaults):
    out = dict(defaults)
    out.update({k: v for k, v in obj.items() if v is not None})
    return out


def _seq_values_seconds(raw, unit):
    mult = unit_to_seconds_multiplier(unit or "s")
    values = []
    for part in str(raw or "").split(","):
        part = part.strip()
        if part:
            try:
                values.append(_num(float(part) * mult))
            except ValueError:
                values.append(part)
    return ",".join(values)


def _wait_text(obj, empty_custom="fallback"):
    """`wait` 뒤에 올 글(앞의 'wait ' 없이). obj는 기본값이 채워진 대기 칸 묶음.

    값 목록이 빈 '목록 수열'은 엔진이 다른 값으로 물러나므로(실행 순서 항목은 시작값, 그 밖은 고정 대기)
    그 실제 대기를 고정 대기로 적는다."""
    mode = obj.get("interval_mode", "fixed")
    if (mode == "sequence" and obj.get("sequence_type") == "custom"
            and not _seq_values_seconds(obj.get("seq_custom"), obj.get("interval_unit", "s"))):
        if empty_custom == "start":
            return _num(_float(obj.get("seq_start"), 0.0)
                        * unit_to_seconds_multiplier(obj.get("interval_unit", "s"))) + "s"
        return _time(obj.get("interval"), obj.get("interval_unit"))
    if mode == "random":
        return (f'random min={_time(obj.get("interval_min"), obj.get("interval_min_unit"))}'
                f' max={_time(obj.get("interval_max"), obj.get("interval_max_unit"))}')
    if mode == "sequence":
        seq_type = obj.get("sequence_type", "arithmetic")
        unit = obj.get("interval_unit", "s")
        if seq_type == "custom":
            return f'sequence type=custom values={sf._q(_seq_values_seconds(obj.get("seq_custom"), unit))}'
        mult = unit_to_seconds_multiplier(unit)
        start = _float(obj.get("seq_start"), 0.0) * mult
        step = _float(obj.get("seq_step"), 0.0) * (1.0 if seq_type == "geometric" else mult)
        return f"sequence type={seq_type} start={_num(start)} step={_num(step)}"
    if mode == "expr":
        text = f'expr={sf._q(str(obj.get("interval_expression") or ""))}'
        unit = obj.get("interval_expr_unit") or obj.get("interval_unit", "s")
        if _unit_code(unit) != "s":
            text += f" unit={_unit_code(unit)}"
        if _seconds(obj.get("interval"), obj.get("interval_unit")):
            text += f' fallback={_time(obj.get("interval"), obj.get("interval_unit"))}'
        return text
    return _time(obj.get("interval"), obj.get("interval_unit"))


def _loop_mode(obj):
    mode = obj.get("loop_mode", "once")
    if mode == "count":
        try:
            count = int(obj.get("loop_count", 1))
        except (TypeError, ValueError):
            count = 1
        return ("once",) if count == 1 else ("count", count)
    if mode == "duration":
        return ("duration", obj.get("loop_duration", 60.0), obj.get("loop_duration_unit", "s"))
    return ("once",)


def _repeat_suffix(obj):
    """액션 줄 끝의 ` repeat=3` / ` repeat=duration:5m`. 1회면 빈 글."""
    loop = _loop_mode(obj)
    if loop[0] == "count" and loop[1] >= 1:
        return f" repeat={loop[1]}"
    if loop[0] == "duration":
        return f" repeat=duration:{_time(loop[1], loop[2])}"
    return ""


def _block_repeat(obj):
    """사이클·실행 순서·run cycle의 ` repeat 3` / ` repeat duration 5m`."""
    loop = _loop_mode(obj)
    if loop[0] == "count":
        return f" repeat {loop[1]}"
    if loop[0] == "duration":
        return f" repeat duration {_time(loop[1], loop[2])}"
    return ""


# ====================================================
# 액션 문장
# ====================================================

def _format_find_click(name, action, assets_dir):
    target_type = action.get("target_type", "image")
    head = f"find_click {sf._q(name)} {target_type}"
    if target_type == "image":
        images = action.get("images") or ([action["image_b64"]] if action.get("image_b64") else [])
        files = sf._write_image_assets(images, name, assets_dir, f'화면 인식 클릭 "{name}"')
        head += " [" + " ".join(sf._q(fn) for fn in files) + "]"
    else:
        texts = action.get("texts") or ([action["text"]] if action.get("text") else [])
        head += " [" + " ".join(sf._q(t) for t in texts) + "]"
    parts = [head]
    if action.get("threshold") is not None:
        parts.append(f"threshold={_num(action['threshold'])}")
    if target_type == "image" and action.get("capture_scale"):
        parts.append(f"scale={int(action['capture_scale'])}")
    if target_type == "image" and sf._capture_look_text(action.get("capture_look")):
        parts.append(f"look={sf._capture_look_text(action.get('capture_look'))}")
    regions = action.get("search_regions")
    if regions:
        parts.append("regions [" + " ".join(sf._format_rect(r) for r in regions) + "]")
    if action.get("click_mode", "best") != "best":
        parts.append(f'mode={action["click_mode"]}')
    if action.get("click_button", "left") != "left":
        parts.append(f'button={action["click_button"]}')
    if action.get("not_found_action", "skip") != "skip":
        parts.append(f'not_found={action["not_found_action"]}')
    if action.get("repeat_mode") == "duration":
        parts.append(f'during={_time(action.get("repeat_duration", 10.0), action.get("repeat_duration_unit", "s"))}')
        if action.get("scan_interval") is not None:
            parts.append(f'scan={_time(action["scan_interval"])}')
    return " ".join(parts)


_TIMEOUT_TYPES = ("browser", "process_ctl", "run_command", "ui_element", "ai_task")


def _format_action(name, action, assets_dir):
    """액션 하나를 사람이 읽는 한 줄로(이름은 따옴표째, @N은 부르는 쪽이 붙인다). 문장으로 적을 수 없는
    모양(점마다 다른 다중 클릭, 화면 녹화 등)은 raw_action + JSON."""
    atype = action.get("type")
    if atype == "find_click":
        return _format_find_click(name, action, assets_dir)
    if atype == "drag" and len(action.get("coords") or []) >= 2:
        coords = action["coords"]
        duration = action.get("drag_duration", action.get("duration", 0.5))
        return (f"drag {sf._q(name)} {sf._format_point(coords[0])} -> {sf._format_point(coords[1])}"
                f" duration={_time(duration)}")
    intervals = action.get("intervals")
    if (atype == "multi" and sf._is_simple_multi(action) and action.get("coords")
            and (not intervals or (isinstance(intervals, list) and len(intervals) == len(action["coords"])))):
        # 점 간격 개수가 점 개수와 다르면 한 줄 문법으로 적을 수 없다 - 아래 raw_action으로 간다(손실 없음)
        coords = action["coords"]
        line = f"multi {sf._q(name)} [{' '.join(sf._format_point(c) for c in coords)}]"
        buttons = action.get("buttons") or []
        if buttons and buttons[0] != "left":
            line += f" button={buttons[0]}"
        intervals = action.get("intervals")
        if intervals and len(intervals) == len(coords):
            units = action.get("interval_units") or []
            secs = [_num(_seconds(v, units[i] if i < len(units) else "s")) for i, v in enumerate(intervals)]
            line += f" intervals={sf._q(','.join(secs))}"
        return line
    if atype == "multi":
        return None                    # 한 줄 문법에 안 맞는 다중 클릭 - raw_action(JSON)으로 그대로
    if atype == "key_down":
        if action.get("recorded_key_input") is True:
            return None   # Keep the original key playback and initial keyboard state in raw_action.
        # 녹화한 키 이름에는 띄어쓰기·기호가 들 수 있다("page up", "#", "\"") - 그때만 따옴표로 감싼다.
        mods = "".join(f" {m}" for m in action.get("modifiers") or [])
        return f'key {sf._q(name)} {_word(action.get("key", ""))}{mods}'
    line = sf._format_action_line(name, action, assets_dir)
    if line is None or line.startswith("raw_action "):
        return None
    if atype == "text_edit" and action.get("op") == "replace" and action.get("replace_with") == "":
        line += ' with=""'      # "빈 텍스트로 바꾸기"(지우기)는 적어 둔다 - 빠뜨리면 '바꿀 글자 없음'과 구별되지 않는다
    if atype in _TIMEOUT_TYPES and action.get("timeout") is not None:
        # v1 줄은 timeout을 6자리로 줄여 적는다 - 사용자가 고른 단위 그대로 다시 적는다(따옴표 안은 보지 않는다).
        m = None
        for m in re.finditer(r" timeout=\S+", sf._mask_quoted(line)):
            pass
        if m:
            line = (line[:m.start()] + f" timeout={_time(action['timeout'], action.get('timeout_unit', 's'))}"
                    + line[m.end():])
    return line


_RAW_EXCLUDED = {"id", "name", "type"}
_RETRY_KEYS = ("retry_enabled", "retry_cond_index", "retry_expect", "retry_timeout", "retry_timeout_unit",
               "retry_max", "retry_on_fail")


def _json_tail(value):
    """줄 끝에 붙는 JSON. `#`은 \\u0023으로 적는다 - 주석 기호로 오해받지 않게(JSON으로는 같은 글자다)."""
    return json.dumps(value, ensure_ascii=False, separators=(",", ":"), sort_keys=True,
                      default=str).replace("#", "\\u0023")


def _raw_payload(action):
    """raw_action의 내용. 스텝 대기·반복(문장으로 적는다)과 재시도(retry 줄)는 넣지 않는다. 좌표가 없는
    액션은 `"coords":[]`를 적는다 - 빠뜨리면 읽는 쪽이 새 액션의 기본 좌표 (0, 0)을 채운다."""
    spec = {k: v for k, v in action.items() if k not in _RAW_EXCLUDED and k not in _RETRY_KEYS
            and k not in sf._STEP_WAIT_FIELDS and k not in sf._STEP_LOOP_FIELDS and k != "loops"}
    spec.setdefault("coords", [])
    return _json_tail(spec)


def _retry_text(action, cond_refs):
    if not action.get("retry_enabled"):
        return None
    c_idx = action.get("retry_cond_index")
    if not isinstance(c_idx, int) or not (0 <= c_idx < len(cond_refs)):
        return None
    parts = [f"retry cond={cond_refs[c_idx]}"]
    if action.get("retry_expect") == "disappear":
        parts.append("expect=disappear")
    parts.append(f'timeout={_time(action.get("retry_timeout", 3.0), action.get("retry_timeout_unit", "s"))}')
    parts.append(f'max={int(action.get("retry_max", 3))}')
    if action.get("retry_on_fail", "continue") != "continue":
        parts.append(f"onfail={action['retry_on_fail']}")
    return " ".join(parts)


# ====================================================
# 쓰기
# ====================================================

class _Writer:
    def __init__(self, data, assets_dir):
        self.data = data
        self.assets_dir = assets_dir
        self.actions = {k: v for k, v in (data.get("actions") or {}).items() if isinstance(v, dict)}
        order = [a for a in (data.get("action_order") or []) if a in self.actions]
        order += [a for a in self.actions if a not in order]
        self.order = list(dict.fromkeys(order))
        self.cycles = [c if isinstance(c, dict) else {} for c in (data.get("cycles") or [])]
        self.conditions = [c if isinstance(c, dict) else {} for c in (data.get("conditions") or [])]
        self.sequence = effective_sequence(data)
        self.cycle_labels = _labels([c.get("name") or f"사이클{i + 1}" for i, c in enumerate(self.cycles)])
        self.cond_labels = _labels([c.get("name") or f"조건{i + 1}" for i, c in enumerate(self.conditions)])
        self.action_labels = dict(zip(self.order, _labels(
            [self.actions[a].get("name") or "액션" for a in self.order])))
        self.cond_refs = [_ref(lb) for lb in self.cond_labels]
        self.cycle_refs = [_ref(lb) for lb in self.cycle_labels]
        self.declared = self._declared_actions()

    # ---- 맨 위에 선언할 액션 ----
    def _declared_actions(self):
        """사이클에 한 번도 안 쓰인 액션(목록에만 있는 것)과, 트리거·작업 목록이 직접 실행하는 액션.
        뒤의 것은 액션 자체의 반복·대기·재시도가 실행에 쓰이므로 맨 위 `action` 문장으로 적는다."""
        used = set()
        for c in self.cycles:
            for s in c.get("actions") or []:
                if isinstance(s, dict) and s.get("action_id") in self.actions:
                    used.add(s["action_id"])
        targets = set(direct_targets({"global_sequence": self.sequence, "cycles": self.cycles}))
        return [a for a in self.order if a not in used or a in targets]

    def action_ref(self, aid):
        return _ref(self.action_labels[aid])

    def action_line(self, aid, timing):
        """액션 문장 + 반복(repeat=) + 표시(background/relative). raw_action은 줄 끝이 JSON이다."""
        action = self.actions[aid]
        label = self.action_labels[aid]
        line = _format_action(label[0], action, self.assets_dir)
        if line is None:
            # raw_action의 JSON에는 background/relative가 이미 들어 있다(따로 붙이지 않는다).
            return (f"raw_action {_ref(label)} type={action.get('type', 'multi')}{_repeat_suffix(timing)} "
                    f"{_raw_payload(action)}")
        return _mark_first_name(line, label) + _repeat_suffix(timing) + sf._format_action_flags(action)

    # ---- 전체 ----
    def lines(self):
        out = ["version 2"]
        settings = []
        # 이 매크로만 다르게 한 칸만 적는다(run_overrides). 적지 않은 칸은 '모든 매크로 기본값'을 따른다.
        # run_overrides가 없는 옛 상태는 예전처럼 처음 값과 다른 칸을 적는다.
        overrides = self.data.get("run_overrides")
        for key, default in (("hide_overlay", False), ("use_antiban", True),
                             ("stop_on_user_input", False), ("takeover_pause", False),
                             ("yield_to_others", False), ("skip_run_options_prompt", False)):
            value = bool(self.data.get(key, default))
            if (key in overrides) if isinstance(overrides, dict) else (value != default):
                settings.append(f"{key}={'on' if value else 'off'}")
        if settings:
            out.append("settings " + " ".join(settings))
        out.extend(self._inputs())
        out.extend(self._variables())
        for aid in self.declared:
            out.extend(self._declaration(aid))
        for i, cycle in enumerate(self.cycles):
            out.append("")
            out.extend(self._cycle(i, cycle))
        conditions = [self._condition(i, c) for i, c in enumerate(self.conditions)]
        conditions = [c for c in conditions if c]
        if conditions:
            out.append("")
            out.extend(conditions)
        out.extend(self._sequence())
        return out

    def _inputs(self):
        """매크로 실행 입력 선언(4.0b). 선언한 순서 그대로 - 그 순서가 입력 창의 순서다.
        값은 적지 않는다(선언에는 값 칸이 없다. 기본값만 있고 비밀 입력은 그것도 없다)."""
        out = []
        for decl in self.data.get("inputs") or []:
            line = f"input {sf._q(decl['name'])} type={decl['type']}"
            if "default" in decl:
                default = decl["default"]
                if decl["type"] == "number":
                    line += f" default={sf._format_variable_number(default)}"
                elif decl["type"] == "boolean":
                    line += f" default={'on' if default else 'off'}"
                else:
                    line += f" default={sf._q(default)}"
            else:
                line += " required"
            if decl.get("note"):
                line += f" note={sf._q(decl['note'])}"
            out.append(line)
        return out

    def _variables(self):
        variables = self.data.get("variables") or {}
        initial = self.data.get("variable_initial") or {}
        out = []
        per_pc_names = set(self.data.get("per_pc_variables") or [])
        for name in dict.fromkeys([*variables.keys(), *initial.keys()]):
            raw = variables.get(name, initial.get(name, 0))
            per_pc = " per_pc" if name in per_pc_names else ""      # 📍 PC마다 다른 값(4차 점검 D6)
            # 지금 값과 시작값의 종류가 다를 수 있다 - 화면이 만든 글자 변수(시작값 '')에 '숫자만 남기기'가 숫자를
            # 담은 채 저장한 매크로가 흔하다. 시작값은 제 종류의 칸(initial= / initial_text=)으로 적는다.
            if isinstance(raw, str):
                line = f"variable {sf._q(name)} text={sf._q(raw)}"
            else:
                line = f"variable {sf._q(name)} value={sf._format_variable_number(raw)}"
            # 시작값이 지금 값과 같으면 적지 않는다 - 읽는 쪽이 '안 적음 = 지금 값'으로 채운다(script_format).
            same_start = (name in initial and isinstance(initial[name], str) == isinstance(raw, str)
                          and _norm(initial[name]) == _norm(raw))
            if name in initial and not same_start:
                if isinstance(initial[name], str):
                    line += f" initial_text={sf._q(initial[name])}"
                else:
                    line += f" initial={sf._format_variable_number(initial[name])}"
            out.append(line + per_pc)
        return out

    def _declaration(self, aid):
        action = self.actions[aid]
        timing = _with_defaults(action, _ACTION_RUNTIME_DEFAULTS)
        out = ["action " + self.action_line(aid, timing)]
        retry = _retry_text(action, self.cond_refs)
        if retry:
            out.append("    " + retry)
        wait = _wait_text(timing)
        if wait != "1s":
            out.append("    wait " + wait)
        return out

    # ---- 사이클 ----
    def _cycle(self, index, cycle):
        header = f"cycle {self.cycle_refs[index]}"
        mode = cycle.get("loop_mode", "once")
        if mode == "for_each":
            header += f' each={sf._q(cycle.get("for_each_var", ""))}'
            if cycle.get("for_each_item_var"):
                header += f' as={sf._q(cycle["for_each_item_var"])}'
            if cycle.get("for_each_index_var"):
                header += f' index={sf._q(cycle["for_each_index_var"])}'
        else:
            header += _block_repeat(cycle)
        steps = [s for s in (cycle.get("actions") or []) if isinstance(s, dict)]
        step_wait = self._step_wait(steps)
        if step_wait is not None:
            header += " step_wait=" + (step_wait if " " not in step_wait else sf._q(step_wait))
        order = self._order(cycle, steps)
        if order:
            header += f' order="{order}"'
        pause = self._pause(cycle)
        if pause:
            header += " pause=" + (pause if " " not in pause else sf._q(pause))
        header += sf._format_window_binding(cycle.get("window_binding") or {})
        out = [header + ":"]
        body = self._steps(steps, "    ", step_wait)
        out.extend(body if body else ["    # (비어 있음)"])
        return out

    def _step_wait(self, steps):
        """스텝 기본 대기 = 가장 많이 쓰인 고정·무작위 대기(같으면 먼저 나온 것). 액션 스텝이 하나라도
        있으면 늘 적는다 - 대기 시간을 숨기지 않는다."""
        counts, first = {}, []
        for s in steps:
            if s.get("type") in ("trigger", "variable_edit") + _MARKERS or s.get("action_id") not in self.actions:
                continue
            text = _wait_text(_with_defaults(s, _STEP_RUNTIME_DEFAULTS))
            if text.startswith(("sequence ", "expr=")):
                continue                     # 바퀴마다 바뀌는 대기는 그 스텝 아래에 적는다
            if text not in counts:
                first.append(text)
            counts[text] = counts.get(text, 0) + 1
        if not counts:
            return None
        return max(first, key=lambda t: (counts[t], -first.index(t)))

    def _order(self, cycle, steps):
        raw = str(cycle.get("action_order_str") or "").replace(" ", "")
        if not raw:
            return ""
        if re.fullmatch(r"\d+(-\d+)*", raw):
            return raw
        # 엔진이 읽는 대로 풀어서 적는다(잘못된 조각은 엔진도 무시한다).
        n = len(_runtime_steps(steps, self.actions))
        picked = _effective_order(raw, n)
        return "" if picked == list(range(n)) else "-".join(str(i + 1) for i in picked)

    @staticmethod
    def _pause(cycle):
        mode = cycle.get("repeat_interval_mode", "fixed")
        pseudo = {k: cycle.get(v) for k, v in sf._PAUSE_KEYS.items() if cycle.get(v) is not None}
        pseudo = _with_defaults(pseudo, dict(_ITEM_RUNTIME_DEFAULTS, interval_mode=mode))
        if mode == "fixed" and not _seconds(pseudo.get("interval"), pseudo.get("interval_unit")):
            return ""
        if mode not in ("fixed", "random", "sequence"):
            return ""
        return _wait_text(pseudo)

    def _steps(self, steps, indent, step_wait):
        out = []
        i = 0
        while i < len(steps):
            step = steps[i]
            kind = step.get("type")
            off = "" if step_is_enabled(step) else "off "
            if kind == "trigger":
                end, body = _block_body(steps, i, "trigger", "trigger_end")
                head = self._trigger_head(step)
                if body:
                    out.append(f"{indent}{off}when {head}:")
                    out.extend(self._steps(body, indent + "    ", step_wait) or [indent + "    # (비어 있음)"])
                else:
                    out.append(f"{indent}{off}wait until {head}")
                i = end + 1
                continue
            if kind == "record_group_start":
                end, body = _block_body(steps, i, "record_group_start", "record_group_end")
                out.append(f'{indent}{off}group {sf._q(step.get("label", "화면 녹화 분할"))}:')
                out.extend(self._steps(body, indent + "    ", step_wait))
                i = end + 1
                continue
            if kind in _MARKERS:
                i += 1
                continue
            if kind == "variable_edit":
                text = _var_text(step)
                if text:
                    out.append(f"{indent}{off}{text}")
                i += 1
                continue
            aid = step.get("action_id")
            if aid not in self.actions:
                i += 1
                continue
            action = self.actions[aid]
            timing = _with_defaults(step, _STEP_RUNTIME_DEFAULTS)
            out.append(indent + off + self.action_line(aid, timing))
            retry = _retry_text(action, self.cond_refs)
            if retry:
                out.append(indent + off + retry)
            wait = _wait_text(timing)
            if wait != (step_wait or "1s"):
                out.append(f"{indent}wait {wait}")
            i += 1
        return out

    def _trigger_head(self, step):
        c_idx = step.get("cond_index", -1)
        ref = self.cond_refs[c_idx] if isinstance(c_idx, int) and 0 <= c_idx < len(self.cond_refs) else None
        if ref is None:
            raise sf.ScriptExportError(f"사이클 안 트리거가 없는 조건(번호 {c_idx})을 가리킵니다.")
        # 🔀 조건 분기(기다리지 않고 한 번만 확인)는 check=once로 남긴다 - 빠지면 왕복 한 번에 끝없이 기다리는 트리거가 된다.
        return ref + (" check=once" if step.get("check_once") else "") + self._directives(step, dual=True, timeout=True)

    # ---- 트리거 지시 ----
    def _directives(self, step, dual, timeout):
        parts = []
        if timeout and _seconds(step.get("timeout", 0), step.get("timeout_unit", "s")):
            parts.append(f'timeout={_time(step["timeout"], step.get("timeout_unit", "s"))}')
        if step.get("remote_alert_on_trigger"):
            parts.append("alert=true")
        after = step.get("after_trigger", "resume") or "resume"
        if after != "resume":
            parts.append(f"after={after}")
        nd = (step.get("not_detected_action", "skip") or "skip") if timeout else "skip"
        if nd != "skip":
            parts.append(f"on_timeout={nd}")
        if after == "variable_edit" or nd == "variable_edit":
            parts.append(f'var={_word(step.get("var_edit_name", ""))}')
            op = step.get("var_edit_operator", "=")
            if op == "settext":
                text = step.get("var_edit_text")
                parts.append(f'var_text={sf._q(step.get("var_edit_value", "") if text is None else text)}')
            elif op == "expr":
                parts.append(f'var_expr={sf._q(step.get("var_edit_expression", ""))}')
            else:
                parts.append(f"var_op={op}")
                parts.append(f'var_val={_num(_float(step.get("var_edit_value", 0), 0.0))}')
        if after == "change_order" or nd == "change_order":
            parts.append(f'order={sf._q(step.get("new_order", "1"))}')
            if step.get("change_order_loop_mode", "infinite") == "count":
                parts.append(f'order_loop=count:{step.get("change_order_loop_val", 0)}')
        if after == "sequence":
            parts.append(f"tasks [{self._tasks(step.get('sequence_tasks'))}]")
            if step.get("after_sequence", "resume") != "resume":
                parts.append(f"after_seq={step['after_sequence']}")
        if nd == "sequence":
            if dual:
                parts.append(f"on_timeout_tasks [{self._tasks(step.get('nd_sequence_tasks'))}]")
                if step.get("nd_after_sequence", "resume") != "resume":
                    parts.append(f"on_timeout_after_seq={step['nd_after_sequence']}")
            elif after != "sequence":
                parts.append(f"tasks [{self._tasks(step.get('sequence_tasks'))}]")
                if step.get("after_sequence", "resume") != "resume":
                    parts.append(f"after_seq={step['after_sequence']}")
        return (" " + " ".join(parts)) if parts else ""

    def _tasks(self, tasks):
        parts = []
        for task in _valid_tasks(tasks, len(self.cycles), self.actions):
            if task["target_type"] == "cycle":
                ref = f"cycle {self.cycle_refs[task['index']]}"
            else:
                ref = f"action {self.action_ref(task['target_id'])}"
            if task["loop_mode"] == "duration":
                ref += f" repeat=duration:{_time(task['loop_val'], task.get('loop_val_unit', 's'))}"
            elif float(task["loop_val"]) != 1:
                ref += f" repeat={_num(task['loop_val'])}"
            parts.append(ref)
        return " ".join(parts)

    # ---- 조건 ----
    def _condition(self, index, cond):
        label = self.cond_labels[index]
        ref = _ref(label)
        ctype = cond.get("cond_type", "image")
        tm = cond.get("trigger_mode", "always") or "always"
        tm_suffix = f" trigger_mode={tm}" if tm != "always" else ""
        regions = cond.get("search_regions")
        regions_suffix = f' regions [{" ".join(sf._format_rect(r) for r in regions)}]' if regions else ""
        mm_suffix = " match_mode=all" if cond.get("match_mode") == "all" else ""
        poll = ""
        if cond.get("poll_interval") is not None:
            poll = f' poll={_time(cond["poll_interval"], cond.get("poll_interval_unit", "s"))}'
        if ctype == "signal":
            line = f'condition {ref} signal {sf._q(cond.get("signal_name", ""))}'
            if cond.get("signal_expect", "ok") != "ok":
                line += f" expect={cond['signal_expect']}"
            return line + poll + tm_suffix
        if ctype == "agent":
            prompt = cond.get("agent_prompt") or "이 조건이 충족되었습니까?"
            choices = (cond.get("agent_choices") or ["예", "아니오"])[:2]
            line = f"condition {ref} agent {sf._q(prompt)}"
            checkpoint = cond.get("agent_checkpoint_id")
            if checkpoint and checkpoint != _checkpoint_default(label):
                line += f" checkpoint={sf._q(checkpoint)}"
            # 4.0c: 출력 형식이 boolean이고 결과 변수·실행기도 없으면 예전 줄과 글자 하나 다르지 않다.
            output = judgment.output_of(cond)
            kind = output.get("type", "boolean")
            if kind == "boolean":
                line += f' choices [{" ".join(sf._q(str(c)) for c in choices)}]'
            else:
                line += f" output={kind}"
                if kind == "choice":
                    line += f' options [{" ".join(sf._q(str(o)) for o in output.get("options") or [])}]'
            if output.get("into"):
                line += f" into={_word(output['into'])}"
            for key in ("min", "max"):
                if output.get(key) is not None:
                    line += f" {key}={_num(output[key])}"
            if output.get("max_length") is not None:
                line += f" max_length={output['max_length']}"
            if cond.get("agent_executors"):
                line += f" ask={','.join(str(e) for e in cond['agent_executors'])}"
            if cond.get("agent_quota_wait"):
                line += " quota_wait=on"
            photo = cond.get("agent_photo_window")
            if isinstance(photo, dict) and photo.get("title"):
                line += f' photo_window={json.dumps(str(photo["title"]), ensure_ascii=False)}'
                if photo.get("process"):
                    line += f' photo_process={json.dumps(str(photo["process"]), ensure_ascii=False)}'
            fixed = cond.get("agent_fixed")
            if isinstance(fixed, dict) and "value" in fixed:
                value = fixed["value"]
                if kind == "boolean":
                    value = choices[0] if value is True else choices[1] if value is False else value
                line += f" fixed={sf._q(str(value))}"
            return line + regions_suffix
        if ctype == "image":
            files = sf._write_image_assets(sf._get_condition_images(cond), label[0], self.assets_dir,
                                           f'이미지 조건 "{label[0]}"')
            scale = f' scale={int(cond["capture_scale"])}' if cond.get("capture_scale") else ""
            look_text = sf._capture_look_text(cond.get("capture_look"))
            scale += f" look={look_text}" if look_text else ""
            return (f'condition {ref} image threshold={_num(_float(cond.get("threshold", 0.8), 0.8))}{scale}'
                    f' images [{" ".join(sf._q(fn) for fn in files)}]{regions_suffix}{sf.search_window_suffix(cond)}'
                    f'{mm_suffix}{poll}{tm_suffix}')
        if ctype == "text":
            texts = " ".join(sf._q(t) for t in sf._get_condition_texts(cond))
            tx_suffix = " text_match=word" if cond.get("text_match") == "word" else ""
            return (f"condition {ref} text texts [{texts}]{regions_suffix}{sf.search_window_suffix(cond)}"
                    f"{mm_suffix}{tx_suffix}{poll}{tm_suffix}")
        if ctype == "variable":
            return (f'condition {ref} variable {_word(cond.get("var_name", ""))} {cond.get("var_operator", "==")} '
                    f'{sf._format_condition_value(cond.get("var_value", 0))}{poll}{tm_suffix}')
        if ctype == "time":
            sync = f' sync={sf._q(cond["sync_url"])}' if cond.get("sync_url") else ""
            if cond.get("time_mode", "once") == "once":
                return (f'condition {ref} time once at {cond.get("scheduled_date", "")} '
                        f'{cond.get("scheduled_time", "00:00:00")}{sync}{poll}{tm_suffix}')
            return (f'condition {ref} time daily at {cond.get("scheduled_time", "00:00:00")}'
                    f'{sf.weekdays_suffix(cond)}{sync}{poll}{tm_suffix}')
        raise sf.ScriptExportError(f'조건 "{label[0]}"의 종류({ctype})를 이 버전은 글로 적을 수 없습니다.')

    # ---- 실행 순서 ----
    def _sequence(self):
        mode = self.data.get("global_loop_mode", "infinite")
        if not self.sequence and mode == "infinite":
            return []
        header = "sequence"
        if mode == "count":
            header += f' repeat {int(self.data.get("global_loop_count", 1))}'
        elif mode == "duration":
            header += (" repeat duration "
                       + _time(self.data.get("global_loop_duration", 60.0),
                               self.data.get("global_loop_duration_unit", "s")))
        else:
            header += " repeat infinite"
        out = ["", header + ":"]
        for item in self.sequence:
            line = self._sequence_item(item)
            if line:
                out.append("    " + line)
        return out

    def _sequence_item(self, item):
        if item.get("type", "cycle") == "cycle":
            idx = item.get("cycle_index")
            if not isinstance(idx, int) or not (0 <= idx < len(self.cycles)):
                return None
            timing = _with_defaults(item, _ITEM_RUNTIME_DEFAULTS)
            line = f"run cycle {self.cycle_refs[idx]}" + _block_repeat(timing)
            mode = timing.get("interval_mode", "fixed")
            if mode != "fixed" or _seconds(timing.get("interval"), timing.get("interval_unit")):
                line += " wait " + _wait_text(timing, empty_custom="start")
            if sf._after_loop_wait(item) > 0:
                line += " then_wait " + _time(sf._after_loop_wait(item), "s")
            var = _var_text(item) if item.get("var_edit_name") else None
            if var:
                line += " " + var
            return line
        if item.get("type") != "trigger":
            return None
        c_idx = item.get("condition_index")
        if not isinstance(c_idx, int) or not (0 <= c_idx < len(self.cond_refs)):
            return None
        background = bool(item.get("is_background"))
        line = ("watch " if background else "wait until ") + self.cond_refs[c_idx]
        target = trigger_target(item, len(self.cycles), self.actions)
        if target[0] == "cycle":
            line += f" target=cycle target_name={self.cycle_refs[target[1]]}"
        elif target[0] == "action":
            line += f" target=action target_name={self.action_ref(target[1])}"
        if item.get("trigger_mode"):
            line += f" trigger_mode={item['trigger_mode']}"
        return line + self._directives(item, dual=False, timeout=not background)


def _block_body(steps, start, open_type, close_type):
    depth, j, body = 1, start + 1, []
    while j < len(steps):
        s = steps[j]
        if s.get("type") == open_type:
            depth += 1
        elif s.get("type") == close_type:
            depth -= 1
            if depth == 0:
                break
        body.append(s)
        j += 1
    return j, body


def _var_text(obj):
    # 이름은 다른 이름들과 같이 필요할 때만 따옴표로 감싼다(`var "남은 횟수" -= 1`).
    name = _word(str(obj.get("var_edit_name") or ""))
    op = obj.get("var_edit_operator", "=")
    if op == "settext":
        text = obj.get("var_edit_text")
        return f'var {name} = {sf._q(obj.get("var_edit_value", "") if text is None else text)}'
    if op == "expr" or (obj.get("var_edit_expression") and op == "="):
        expression = str(obj.get("var_edit_expression") or "0").strip() or "0"
        if re.search(r'["#\n\r]', expression):
            expression = sf._q(expression)   # `${이름#1}`처럼 주석·따옴표로 읽힐 글자가 들면 통째로 감싼다
        return f"var {name} := {expression}"
    token = sf._VAR_STEP_OP_TO_TOKEN.get(op)
    if token is None:
        return None
    return f"var {name} {token} {_num(_float(obj.get('var_edit_value', 0), 0.0))}"


# ====================================================
# 실행이 쓰는 값 (runtime_view) - 쓰기의 마지막 확인과 시험이 함께 쓴다
# ====================================================

def effective_sequence(state):
    """불러올 때 엔진이 만드는 실행 순서(옛 global_cycles만 있는 파일은 그것으로 만든다)."""
    seq = [it for it in (state.get("global_sequence") or []) if isinstance(it, dict)]
    if not seq and state.get("global_cycles"):
        seq = [{"type": "cycle", "cycle_index": gc.get("cycle_index", 0)}
               for gc in state["global_cycles"] if isinstance(gc, dict)]
    return seq


def trigger_target(item, n_cycles, actions):
    """실행 순서 트리거가 감지되면 실행할 대상: ("cycle", i) / ("action", id) / ("none",).
    대상 칸이 없는 옛 항목은 엔진 기본값대로 첫 사이클이다(_execute_trigger_target)."""
    t_type = item.get("target_type", "cycle")
    if t_type == "cycle":
        idx = item.get("target_index", 0)
        if isinstance(idx, int) and 0 <= idx < n_cycles:
            return ("cycle", idx)
    elif t_type == "action":
        if item.get("action_id") in actions:
            return ("action", item["action_id"])
    return ("none",)


def _valid_tasks(tasks, n_cycles, actions):
    """엔진이 실제로 실행하는 작업만(잘못된 대상·횟수는 엔진도 건너뛴다)."""
    out = []
    for task in tasks or []:
        if not isinstance(task, dict):
            continue
        mode = task.get("loop_mode", "count")
        val = _float(task.get("loop_val", 1), math.nan)
        if mode not in ("count", "duration") or not (val > 0):
            continue
        t_type, t_id = task.get("target_type"), task.get("target_id")
        if t_type == "cycle":
            try:
                idx = int(t_id)
            except (TypeError, ValueError):
                continue
            if not 0 <= idx < n_cycles:
                continue
            out.append(dict(task, index=idx, loop_val=val))
        elif t_type == "action" and isinstance(t_id, str) and t_id in actions:
            out.append(dict(task, loop_val=val))
    return out


def direct_targets(state):
    """스텝을 거치지 않고 직접 실행되는 액션 id(트리거 target=action, 작업 목록의 action)."""
    actions = state.get("actions")
    seq = state.get("global_sequence") or []
    found = []
    holders = [it for it in seq if isinstance(it, dict)]
    for c in state.get("cycles") or []:
        holders += [s for s in (c.get("actions") or []) if isinstance(s, dict) and s.get("type") == "trigger"]
    for it in holders:
        if it in seq and it.get("target_type") == "action" and it.get("action_id"):
            found.append(it["action_id"])
        for key in ("sequence_tasks", "nd_sequence_tasks"):
            for task in it.get(key) or []:
                if isinstance(task, dict) and task.get("target_type") == "action" and task.get("target_id"):
                    found.append(task["target_id"])
    return [a for a in dict.fromkeys(found) if actions is None or a in actions]


def _runtime_steps(steps, actions):
    return [s for s in steps if isinstance(s, dict) and step_is_enabled(s)
            and s.get("type") not in _RUNTIME_SKIP
            and (s.get("type") in ("trigger", "variable_edit") or s.get("action_id") in actions)]


def _effective_order(order_str, n):
    picked = []
    for part in str(order_str or "").split("-"):
        part = part.strip()
        if part:
            try:
                idx = int(part) - 1
            except ValueError:
                continue
            if 0 <= idx < n:
                picked.append(idx)
    return picked or list(range(n))


def _norm(value):
    """숫자는 실수로, 튜플은 목록으로 - 표기 차이를 지운다."""
    if isinstance(value, bool) or value is None or isinstance(value, str):
        return value
    if isinstance(value, (int, float)):
        return float(value)
    if isinstance(value, (list, tuple)):
        return [_norm(v) for v in value]
    if isinstance(value, dict):
        return {str(k): _norm(v) for k, v in value.items()}
    return str(value)


def _wait_view(obj, defaults, empty_custom="fallback"):
    o = _with_defaults(obj, defaults)
    mode = o.get("interval_mode", "fixed")
    fallback = _seconds(o.get("interval"), o.get("interval_unit"))
    if mode == "random":
        return ("random", _seconds(o.get("interval_min"), o.get("interval_min_unit")),
                _seconds(o.get("interval_max"), o.get("interval_max_unit")))
    if mode == "sequence":
        mult = unit_to_seconds_multiplier(o.get("interval_unit", "s"))
        seq_type = o.get("sequence_type", "arithmetic")
        custom = tuple(_float(v, v) * mult if _float(v, None) is not None else v
                       for v in (p.strip() for p in str(o.get("seq_custom", "")).split(",")) if v)
        if seq_type == "custom":
            if custom:
                return ("sequence", "custom", custom)
            # 값 목록이 비면: 실행 순서 항목은 시작값을, 스텝·반복 사이 대기는 고정 대기로 물러난다
            return ("fixed", _float(o.get("seq_start"), 0.0) * mult if empty_custom == "start" else fallback)
        return ("sequence", seq_type, _float(o.get("seq_start"), 0.0) * mult,
                _float(o.get("seq_step"), 0.0) * (1.0 if seq_type == "geometric" else mult))
    if mode == "expr":
        unit = o.get("interval_expr_unit") or o.get("interval_unit", "s")
        return ("expr", str(o.get("interval_expression") or "").strip(),
                unit_to_seconds_multiplier(unit), fallback)
    return ("fixed", fallback)


def _loop_view(obj, defaults):
    o = _with_defaults(obj, defaults)
    mode = o.get("loop_mode", "once")
    if mode == "count":
        try:
            count = int(o.get("loop_count", 1))
        except (TypeError, ValueError):
            count = 1
        return ("once",) if count <= 1 else ("count", count)
    if mode == "duration":
        return ("duration", _seconds(o.get("loop_duration"), o.get("loop_duration_unit")))
    if mode == "for_each":
        return ("for_each",)
    return ("once",)


_COORD_TYPES = {"single", "right", "middle", "drag", "scroll_up", "scroll_down", "multi", "record"}
_ACTION_TIMING_KEYS = set(sf._STEP_WAIT_FIELDS) | set(sf._STEP_LOOP_FIELDS) | {"loops"}
_PER_POINT_DEFAULTS = {"keys": "", "durations": 100.0, "paths": None, "buttons": "left"}


def _union(table):
    return set().union(*[set(v) for v in table.values()])


_FIRST_COORDS = {"single": 1, "right": 1, "middle": 1, "scroll_up": 1, "scroll_down": 1, "drag": 2}
# 액션 종류마다 엔진이 읽는 칸(_execute_single_action은 종류로 갈라 그 갈래의 칸만 읽는다).
# 다른 종류의 칸은 그 액션에서 한 번도 읽히지 않는다 - 만들기·고치기 API가 종류를 가리지 않고 칸을
# 받아 두기도 해서(예: 클릭에 붙은 pattern=) 쓰기에서 걸리면 안 된다. 여기 없는 칸(새 칸)은 그대로 견준다.
_TYPE_FIELDS = {
    "single": {"coords", "double"}, "right": {"coords"}, "middle": {"coords"},
    "drag": {"coords", "drag_duration", "duration"},
    "scroll_up": {"coords", "scroll_amount", "use_fixed_position"},
    "scroll_down": {"coords", "scroll_amount", "use_fixed_position"},
    "key_down": {"key", "modifiers", "recorded_key_input"},
    "paste": {"source", "text", "path", "encoding"},
    "launch": {"path", "args", "wait_window", "wait_title", "on_error"},
    "find_click": {"target_type", "images", "image_b64", "texts", "text", "search_regions", "threshold", "capture_scale",
                   "capture_look",
                   "click_mode", "click_button", "not_found_action", "repeat_mode", "repeat_duration",
                   "repeat_duration_unit", "scan_interval"},
    "capture_value": {"var_name", "source", "value", "format", "on_multiple", "search_regions", "on_error",
                      "ocr_layout"},
    "close_window": {"target", "title_pattern", "process_name"},
    "ui_element": {"op", "element_role", "element_name", "element_id", "value", "timeout", "timeout_unit",
                   "not_found_action"},
    "window_ctl": {"op", "target", "title_pattern", "process_name", "x", "y", "width", "height",
                   "timeout", "timeout_unit", "on_error"},
    "process_ctl": {"op", "process_name", "var_name", "timeout", "timeout_unit", "on_error"},
    "screenshot": {"path", "area", "var_name", "search_regions"},
    "notify": {"message", "remote", "screenshot", "sound", "desktop"},
    "file_op": {"op", "path", "on_error"} | _union(sf._FILE_OP_FIELDS),
    "ai_task": {"provider", "prompt", "working_dir", "allow_edits", "output_var", "timeout", "timeout_unit"},
    "run_command": {"command", "shell", "working_dir", "wait", "output_var", "exit_code_var", "timeout",
                    "timeout_unit", "on_error"},
    "text_edit": {"var_name", "op", "source_text", "on_no_match"} | _union(sf._TEXT_OP_FIELDS),
    "browser": {"op", "backend", "port", "url_filter", "target_kind", "target_value", "target_role", "timeout",
                "timeout_unit", "on_error"} | _union(sf._BROWSER_OP_FIELDS),
    # 다중 클릭·화면 녹화는 칸 전체가 raw_action JSON으로 그대로 실린다(버리는 칸 없음)
}
_TYPE_ONLY_FIELDS = _union(_TYPE_FIELDS) | {
    "buttons", "keys", "intervals", "interval_units", "durations", "paths", "playback_speed"}


def _dead_for_op(action):
    """동작(op)·종류마다 엔진이 읽지 않는 칸 - 화면에서 동작을 바꾸면 예전 칸이 남는다. 글 문법도 그 동작에
    뜻이 있는 칸만 오가게 한다(_BROWSER_OP_FIELDS 등 해석기 표와 같다)."""
    atype, op = action.get("type"), action.get("op")
    if atype in _TYPE_FIELDS:
        other = _TYPE_ONLY_FIELDS - _TYPE_FIELDS[atype]
    elif atype in ("multi", "record"):
        other = _union(_TYPE_FIELDS) - {"coords"}    # 점별 칸만 읽는다(다른 종류의 칸은 안 읽힌다)
    else:
        other = set()                  # 모르는 종류: 버리지 않는다
    return other | _dead_for_op_inner(action, atype, op)


def _dead_for_op_inner(action, atype, op):
    if atype == "browser":
        allowed = set(sf._BROWSER_OP_FIELDS.get(op, ()))
        if action.get("backend") in sf._SEMANTIC_BROWSER_BACKENDS:
            allowed |= {"timeout"}
            allowed.discard("selector")
        return _union(sf._BROWSER_OP_FIELDS) - allowed
    if atype == "file_op":
        return _union(sf._FILE_OP_FIELDS) - set(sf._FILE_OP_FIELDS.get(op, ()))
    if atype == "text_edit":
        return _union(sf._TEXT_OP_FIELDS) - set(sf._TEXT_OP_FIELDS.get(op, ()))
    if atype == "capture_value":
        source = action.get("source") or "clipboard"
        dead = set()
        if source != "literal":
            dead.add("value")
        if source != "timestamp":
            dead.add("format")
        if source not in ("qr", "barcode"):
            dead.add("on_multiple")
        if source != "screen_text":
            dead.add("ocr_layout")
        if source not in ("screen_text", "qr", "barcode"):
            dead.add("search_regions")
        return dead
    if atype == "screenshot" and (action.get("area") or "screen") != "region":
        return {"search_regions"}
    if atype in ("window_ctl", "close_window"):
        dead = set() if (action.get("target") or "match") == "match" else {"title_pattern", "process_name"}
        if atype == "window_ctl" and op != "move":
            dead |= {"x", "y", "width", "height"}
        if atype == "window_ctl" and op != "wait":
            dead |= {"timeout", "timeout_unit", "on_error"}     # 창 표시 대기만 읽는다
        return dead
    if atype == "process_ctl" and op != "wait_exit":
        return {"timeout", "on_error"}
    if atype == "run_command" and action.get("wait") is False:
        return {"output_var", "exit_code_var"}      # 안 기다리면 결과를 받지 않는다(_run_command)
    if atype == "find_click":
        return {"images"} if action.get("target_type") == "text" else {"texts", "text"}
    if atype == "ui_element" and op != "set_value":
        return {"value"}           # 누르기에는 넣을 값이 없다
    if atype == "paste":
        return {"text"} if action.get("source") == "file" else {"path", "encoding"}
    return set()


def _action_view(action, cond_count, direct):
    """액션이 실행에 쓰는 값. 이름·id·화면 기억값·종류에 맞지 않는 죽은 칸은 빠진다."""
    a = {k: v for k, v in action.items() if k not in ("id", "name", "memo") and v not in (None, "", [], False)}
    atype = a.get("type")
    for k in list(a):
        if k in _ACTION_TIMING_KEYS or k.startswith("retry_"):
            a.pop(k)
    if atype not in _COORD_TYPES:
        a.pop("coords", None)
    elif atype in _FIRST_COORDS:
        a["coords"] = list(action.get("coords") or [])[:_FIRST_COORDS[atype]]   # 엔진이 앞의 몇 개만 쓴다
    # 켜짐을 뜻하는 값만 실행에 쓰인다(엔진: input_mode == "background", coord_space == "relative").
    if a.get("input_mode") != "background":
        a.pop("input_mode", None)
    if a.get("coord_space") != "relative":
        a.pop("coord_space", None)
    if atype in ("multi", "record"):
        if a.get("playback_speed") == 1:          # 없는 것과 같다(엔진 기본 1배속). 나눈 스크롤은 1.0이 적혀 있다
            a.pop("playback_speed")
        # 점마다 엔진이 쓰는 값으로 펼친다 - 목록이 짧으면 나머지 점은 기본값(버튼 left·키 없음·누름 100ms·
        # 경로 없음·간격 1초), 길면 남는 값은 안 쓰인다(_execute_single_action의 multi/record 갈래).
        n = len(action.get("coords") or [])
        intervals = action.get("intervals") if isinstance(action.get("intervals"), list) else []
        units = action.get("interval_units") if isinstance(action.get("interval_units"), list) else []
        a["intervals"] = [_seconds(intervals[i] if i < len(intervals) else 1.0,
                                   units[i] if i < len(units) else "s") for i in range(n)]
        a.pop("interval_units", None)
        for key, default in _PER_POINT_DEFAULTS.items():
            values = action.get(key)
            if values is not None and not isinstance(values, list):
                continue                          # 목록이 아닌 이상한 값은 그대로 견준다
            values = values or []
            a[key] = [values[i] if i < len(values) and values[i] is not None else default
                      for i in range(n)]
            if all(v == default or (v in ("", None) and default in ("", None)) for v in a[key]):
                a.pop(key, None)
    if atype == "drag":
        a["drag_duration"] = _float(action.get("drag_duration", action.get("duration", 0.5)), 0.5)
        a.pop("duration", None)
    if action.get("timeout") is not None:
        a["timeout"] = _seconds(action.get("timeout"), action.get("timeout_unit"))
    a.pop("timeout_unit", None)
    if atype == "find_click":
        images = action.get("images") or ([action["image_b64"]] if action.get("image_b64") else [])
        a.pop("image_b64", None)
        if images:
            a["images"] = [_image_digest(b) for b in images]
        if action.get("target_type") == "text":
            a["texts"] = list(action.get("texts") or ([action["text"]] if action.get("text") else []))
        a.pop("text", None)
        if action.get("repeat_mode") == "duration":
            a["repeat_duration"] = _seconds(action.get("repeat_duration", 10.0), action.get("repeat_duration_unit"))
        else:
            a.pop("repeat_duration", None)
            a.pop("scan_interval", None)
        a.pop("repeat_duration_unit", None)
        for key, default in (("click_mode", "best"), ("click_button", "left"), ("not_found_action", "skip"),
                             ("repeat_mode", "once")):
            if a.get(key) == default:
                a.pop(key)
    if atype in ("scroll_up", "scroll_down"):
        a["use_fixed_position"] = action.get("use_fixed_position", True) is not False
        # 엔진은 값을 그대로 쓴다(0이면 안 구르고 음수면 반대로 구른다) - 여기서 고쳐 보면 차이를 숨긴다.
        a["scroll_amount"] = action.get("scroll_amount", 3)
    if atype == "paste" and action.get("source", "text") == "file":
        a.setdefault("encoding", "utf-8-sig")
    if atype == "notify" and action.get("remote") is not False:
        a.pop("remote", None)
    if atype == "notify" and action.get("remote") is False:
        a["remote"] = False
    if atype == "browser" and _float(action.get("port"), 9222) == 9222:
        a.pop("port", None)
    if atype == "run_command":
        if action.get("wait") is False:
            a["wait"] = False
        a.setdefault("shell", "powershell")
    if atype == "ai_task":
        a["allow_edits"] = action.get("allow_edits") is True      # 없으면 읽기만(_run_ai_task)
    for key in _dead_for_op(action):
        a.pop(key, None)
    # 칸이 없을 때 엔진이 쓰는 값과 같으면 없는 것과 같다 - 실패하면 '계속'(_on_error_choice), 텍스트 가공이 못 찾으면
    # '그대로'(_run_text_edit). 글은 이 기본값을 적지 않는다. 여기서 같게 보지 않으면 화면의 기본값(첫 선택지)으로
    # 만든 파일·웹·프로그램·명령·텍스트 가공 액션이 하나만 있어도 매크로 전체를 글로 못 옮겼다 - 스크립트 탭과
    # AI의 매크로 읽기가 '실행 의미가 달라져'로 막혔다(2026-11-07 실제 앱 확인).
    if a.get("on_error") == "continue":
        a.pop("on_error")
    if atype == "text_edit" and a.get("on_no_match") == "keep":
        a.pop("on_no_match")
    if atype == "text_edit" and a.get("op") == "split" and "index" in action:
        # 엔진은 글자 "0"·숫자 0·빈칸을 모두 첫 조각으로 읽는다(_text_edit_value의 split 갈래). 위의 빈 값 거르기는
        # 숫자 0만 빈 값으로 버려서, 화면이 남긴 "0"과 글에서 읽은 0이 서로 다르다고 했다.
        raw = action.get("index")
        if str(raw).strip().lower() == "all":
            a["index"] = "all"
        else:
            try:
                number = int(float(str(raw).strip() or 0))
            except ValueError:
                number = raw                      # 이상한 값은 그대로 견준다
            if number == 0:
                a.pop("index", None)
            else:
                a["index"] = number
    view = {"action": _norm(a)}
    if action.get("retry_enabled"):
        c_idx = action.get("retry_cond_index")
        if isinstance(c_idx, int) and 0 <= c_idx < cond_count:
            view["retry"] = (c_idx, action.get("retry_expect", "appear"),
                             _seconds(action.get("retry_timeout", 3.0), action.get("retry_timeout_unit")),
                             int(action.get("retry_max", 3)), action.get("retry_on_fail", "continue"))
    if direct:
        view["own_wait"] = _wait_view(action, _ACTION_RUNTIME_DEFAULTS)
        view["own_loop"] = _loop_view(action, _ACTION_RUNTIME_DEFAULTS)
    return view


def _image_digest(b64):
    try:
        return hashlib.sha1(base64.b64decode(b64)).hexdigest()
    except Exception:
        return str(b64)


def _var_view(obj):
    if not obj.get("var_edit_name"):
        return None
    op = obj.get("var_edit_operator", "=")
    if op == "settext":
        text = obj.get("var_edit_text")
        return ("settext", obj["var_edit_name"], obj.get("var_edit_value", "") if text is None else text)
    expression = str(obj.get("var_edit_expression") or "").strip()
    if op == "expr" or (expression and op == "="):
        return ("expr", obj["var_edit_name"], expression)
    return (op, obj["var_edit_name"], _float(obj.get("var_edit_value", 0), 0.0))


def _directive_view(obj, n_cycles, actions, action_key, dual, timeout):
    after = obj.get("after_trigger", "resume") or "resume"
    nd = (obj.get("not_detected_action", "skip") or "skip") if timeout else None
    view = {"after": after, "alert": bool(obj.get("remote_alert_on_trigger"))}
    if timeout:
        view["timeout"] = _seconds(obj.get("timeout", 0), obj.get("timeout_unit"))
        view["on_timeout"] = nd
    if "variable_edit" in (after, nd):
        view["var"] = _var_view(obj)
    if "change_order" in (after, nd):
        loop = obj.get("change_order_loop_mode", "infinite")
        view["order"] = (str(obj.get("new_order", "1")), loop,
                         int(obj.get("change_order_loop_val", 0)) if loop == "count" else 0)

    def tasks(raw):
        return [(t["target_type"], t["index"] if t["target_type"] == "cycle" else action_key(t["target_id"]),
                 t["loop_mode"], t["loop_val"] if t["loop_mode"] == "count"
                 else t["loop_val"] * unit_to_seconds_multiplier(t.get("loop_val_unit", "s")))
                for t in _valid_tasks(raw, n_cycles, actions)]
    if after == "sequence" or (nd == "sequence" and not dual):
        view["tasks"] = tasks(obj.get("sequence_tasks"))
        view["after_seq"] = obj.get("after_sequence", "resume")
    if nd == "sequence" and dual:
        view["nd_tasks"] = tasks(obj.get("nd_sequence_tasks"))
        view["nd_after_seq"] = obj.get("nd_after_sequence", "resume")
    return view


def _condition_view(cond):
    ctype = cond.get("cond_type", "image")
    view = {"type": ctype, "trigger_mode": cond.get("trigger_mode", "always") or "always",
            "poll": (_seconds(cond["poll_interval"], cond.get("poll_interval_unit"))
                     if cond.get("poll_interval") is not None else None)}
    if ctype in ("image", "text", "agent"):
        view["regions"] = _norm(cond.get("search_regions") or [])
    if ctype in ("image", "text"):
        view["match"] = cond.get("match_mode", "any") or "any"
    if ctype == "image":
        view["images"] = [_image_digest(b) for b in sf._get_condition_images(cond)]
        view["threshold"] = _float(cond.get("threshold", 0.8), 0.8)
        view["scale"] = int(cond["capture_scale"]) if cond.get("capture_scale") else None
        view["look"] = sf._capture_look_text(cond.get("capture_look")) or None
    elif ctype == "text":
        view["texts"] = list(sf._get_condition_texts(cond))
        view["text_match"] = "word" if cond.get("text_match") == "word" else "contains"
    elif ctype == "variable":
        view["var"] = (cond.get("var_name") or "", cond.get("var_operator", "=="), _norm(cond.get("var_value", 0)))
    elif ctype == "time":
        mode = cond.get("time_mode", "once")
        view["time"] = (mode, cond.get("scheduled_date") if mode == "once" else None,
                        cond.get("scheduled_time"), cond.get("sync_url") or None,
                        sf.time_condition_weekdays(cond) if mode == "daily" else None)
    elif ctype == "signal":
        view["signal"] = (cond.get("signal_name"), cond.get("signal_expect", "ok"))
        view.pop("poll") if False else None
    elif ctype == "agent":
        view["agent"] = (cond.get("agent_prompt") or "이 조건이 충족되었습니까?",
                         list((cond.get("agent_choices") or ["예", "아니오"])[:2]),
                         cond.get("agent_checkpoint_id") or cond.get("name"),
                         # 실행기를 적지 않은 판단 = 기본 순서. 둘은 같은 실행이다.
                         json.dumps(judgment.output_of(cond), sort_keys=True, ensure_ascii=False),
                         tuple(judgment.executors_of(cond)))
    return view


def runtime_view(state):
    """실행에 쓰이는 값만 뽑은 모습. 같으면 엔진이 똑같이 실행한다(id·화면 기억값·표기 차이·죽은 칸·
    표시용 표시(트리거 끝·묶음)는 빠진다). 쓰기의 마지막 확인과 시험이 이것으로 견준다."""
    actions = {k: v for k, v in (state.get("actions") or {}).items() if isinstance(v, dict)}
    cycles = [c if isinstance(c, dict) else {} for c in (state.get("cycles") or [])]
    conditions = [c if isinstance(c, dict) else {} for c in (state.get("conditions") or [])]
    seq = effective_sequence(state)
    targets = set(direct_targets({"actions": actions, "cycles": cycles, "global_sequence": seq}))

    def action_key(aid):
        a = actions[aid]
        return (a.get("name") or "액션", json.dumps(_action_view(a, len(conditions), aid in targets),
                                                     sort_keys=True, ensure_ascii=False, default=str))

    def step_view(s):
        kind = s.get("type")
        if kind == "trigger":
            return ("trigger", s.get("cond_index"),
                    _directive_view(s, len(cycles), actions, action_key, dual=True, timeout=True))
        if kind == "variable_edit":
            return ("var", _var_view(s))
        return ("act", action_key(s["action_id"]), _wait_view(s, _STEP_RUNTIME_DEFAULTS),
                _loop_view(s, _STEP_RUNTIME_DEFAULTS))

    def cycle_view(i, c):
        steps = _runtime_steps(c.get("actions") or [], actions)
        wb = c.get("window_binding") or {}
        window = None
        if isinstance(wb, dict) and wb.get("enabled"):
            window = (wb.get("title_pattern", ""), wb.get("process_name", "") or "",
                      tuple(int(wb.get(k, d)) for k, d in (("align_x", 0), ("align_y", 0), ("align_width", 1280),
                                                            ("align_height", 720)))
                      if wb.get("align_enabled") else None)
        mode = c.get("repeat_interval_mode", "fixed")
        pseudo = {k: c.get(v) for k, v in sf._PAUSE_KEYS.items() if c.get(v) is not None}
        loop = _loop_view(c, {"loop_mode": "once", "loop_count": 1, "loop_duration": 1.0,
                              "loop_duration_unit": "s"})
        if loop[0] == "for_each":
            loop = ("for_each", c.get("for_each_var"), c.get("for_each_item_var") or None,
                    c.get("for_each_index_var") or None)
        return {"name": c.get("name") or f"사이클{i + 1}", "loop": loop, "window": window,
                "order": _effective_order(c.get("action_order_str"), len(steps)),
                "pause": _wait_view(pseudo, dict(_ITEM_RUNTIME_DEFAULTS, interval_mode=mode)),
                "steps": [step_view(s) for s in steps]}

    def item_view(it):
        if it.get("type", "cycle") == "cycle":
            idx = it.get("cycle_index")
            if not isinstance(idx, int) or not 0 <= idx < len(cycles):
                return None
            return ("run", idx, _loop_view(it, _ITEM_RUNTIME_DEFAULTS),
                    _wait_view(it, _ITEM_RUNTIME_DEFAULTS, empty_custom="start"),
                    _var_view(it), sf._after_loop_wait(it))
        if it.get("type") != "trigger":
            return None
        c_idx = it.get("condition_index")
        if not isinstance(c_idx, int) or not 0 <= c_idx < len(conditions):
            return None
        background = bool(it.get("is_background"))
        target = trigger_target(it, len(cycles), actions)
        if target[0] == "action":
            target = ("action", action_key(target[1]))
        return ("watch" if background else "wait", c_idx, target, it.get("trigger_mode") or None,
                _directive_view(it, len(cycles), actions, action_key, dual=False, timeout=not background))

    variables = {k: _norm(v) for k, v in (state.get("variables") or {}).items()}
    # 시작값이 없는 변수는 지금 값이 시작값이다(화면의 변수 표·script_format과 같은 읽기).
    raw_initial = state.get("variable_initial") or {}
    initial = {k: _norm(raw_initial[k]) if k in raw_initial else v for k, v in variables.items()}
    initial.update({k: _norm(v) for k, v in raw_initial.items() if k not in initial})
    global_mode = state.get("global_loop_mode", "infinite")
    view = {
        "settings": (bool(state.get("hide_overlay", False)), bool(state.get("use_antiban", True)),
                     bool(state.get("stop_on_user_input", False)), bool(state.get("skip_run_options_prompt", False)),
                     bool(state.get("takeover_pause", False)), bool(state.get("yield_to_others", False))),
        "loop": (global_mode,
                 int(state.get("global_loop_count", 1)) if global_mode == "count" else None,
                 _seconds(state.get("global_loop_duration", 60.0), state.get("global_loop_duration_unit"))
                 if global_mode == "duration" else None),
        "variables": variables, "initial": initial,
        # 실행 입력 선언도 실행 계약이다(무엇을 받아야 시작하는가). 순서는 입력 창 순서라 그대로 견준다.
        "inputs": [{k: _norm(v) for k, v in decl.items()} for decl in (state.get("inputs") or [])],
        "conditions": [dict(_condition_view(c), name=c.get("name") or f"조건{i + 1}")
                       for i, c in enumerate(conditions)],
        "cycles": [cycle_view(i, c) for i, c in enumerate(cycles)],
        "sequence": [v for v in (item_view(it) for it in seq) if v is not None],
        "direct": sorted(action_key(a) for a in targets),
    }
    return json.loads(json.dumps(view, ensure_ascii=False, default=str))


def runtime_difference(before, after):
    """두 runtime_view의 첫 차이(경로, 앞, 뒤) 또는 None."""
    def walk(a, b, path):
        if type(a) is not type(b):
            if isinstance(a, (int, float)) and isinstance(b, (int, float)) and not isinstance(a, bool) \
                    and not isinstance(b, bool) and float(a) == float(b):
                return None
            return path, a, b
        if isinstance(a, dict):
            for k in sorted(set(a) | set(b)):
                if k not in a or k not in b:
                    return f"{path}.{k}", a.get(k, "<없음>"), b.get(k, "<없음>")
                hit = walk(a[k], b[k], f"{path}.{k}")
                if hit:
                    return hit
            return None
        if isinstance(a, list):
            if len(a) != len(b):
                return f"{path}[개수]", len(a), len(b)
            for i, (x, y) in enumerate(zip(a, b)):
                hit = walk(x, y, f"{path}[{i}]")
                if hit:
                    return hit
            return None
        if isinstance(a, float) and isinstance(b, float) and math.isclose(a, b, rel_tol=1e-12, abs_tol=1e-12):
            return None
        return None if a == b else (path, a, b)
    return walk(before, after, "")


# ====================================================
# 본문이 말하지 못한 칸: meta / keep / 버림
# ====================================================

def _same(a, b):
    if a is None:
        a = _MISSING
    if b is None:
        b = _MISSING
    if a is _MISSING or b is _MISSING:
        return a is b
    return _norm(a) == _norm(b)


_UNIT_NEUTRAL = {"s", "초", "", None}
# 본문이 말하지 않았을 때 버려도 되는 '처음 값'(앱이 새로 만들 때 넣는 값 / 해석기 기본값).
_NEUTRAL = {
    "macro": {"schema_version": {0, SCHEMA_VERSION}, "global_cycle_order": {"", "1"},
              "global_cycles": {"[]"}, "global_monitors": {"[]"}, "current_cycle_idx": {0},
              "global_loop_count": {1}, "global_loop_duration": {60.0}, "global_loop_duration_unit": _UNIT_NEUTRAL},
    "cycle": {"loop_count": {1}, "loop_duration": {1.0, 60.0}, "loop_duration_unit": _UNIT_NEUTRAL,
              "interval_type": {"uniform"},
              "intervals": {'[{"max": 1.0, "min": 1.0, "raw": "1.0", "unit": "초"}]',
                            '[{"max": 1.0, "min": 1.0, "raw": "1.0", "unit": "s"}]'},
              "repeat_interval_min": {0.0}, "repeat_interval_max": {0.0},
              "repeat_interval_min_unit": _UNIT_NEUTRAL, "repeat_interval_max_unit": _UNIT_NEUTRAL,
              "repeat_sequence_type": {"arithmetic"}, "repeat_seq_start": {0.0, 1.0}, "repeat_seq_step": {0.0, 0.5},
              "repeat_seq_custom": {"", "1.0, 2.0, 3.0"}},
    "step": {"interval": {0.0, 1.0}, "interval_unit": _UNIT_NEUTRAL, "interval_min": {0.5},
             "interval_max": {2.0}, "interval_min_unit": _UNIT_NEUTRAL, "interval_max_unit": _UNIT_NEUTRAL,
             "sequence_type": {"arithmetic"}, "seq_start": {0.0, 1.0}, "seq_step": {0.0, 0.5},
             "seq_custom": {"", "1.0, 2.0, 3.0"},
             "interval_expression": {""}, "interval_expr_unit": _UNIT_NEUTRAL, "loop_count": {1},
             "loop_duration": {60.0, 1.0}, "loop_duration_unit": _UNIT_NEUTRAL,
             # 엔진이 화면에 보일 때 쓰는 기본 이름(옛 버전은 이것을 저장해 두기도 했다)
             "name": {"조건 대기", "변수 조작"}},
    "action": {"interval": {1.0}, "interval_unit": _UNIT_NEUTRAL, "interval_mode": {"fixed"},
               "interval_min": {0.0, 0.5}, "interval_max": {0.0, 2.0}, "interval_min_unit": _UNIT_NEUTRAL,
               "interval_max_unit": _UNIT_NEUTRAL, "loop_mode": {"once"}, "loop_count": {1}, "loops": {1},
               "loop_duration": {1.0, 60.0}, "loop_duration_unit": _UNIT_NEUTRAL,
               "retry_cond_index": {0}, "retry_max": {3}, "retry_timeout": {3.0},
               "retry_timeout_unit": _UNIT_NEUTRAL, "retry_expect": {"appear"}, "retry_on_fail": {"continue"}},
    "sequence": {"interval": {0.0}, "interval_unit": _UNIT_NEUTRAL, "interval_min": {0.0, 0.5},
                 "interval_max": {0.0, 2.0}, "interval_min_unit": _UNIT_NEUTRAL,
                 "interval_max_unit": _UNIT_NEUTRAL, "sequence_type": {"arithmetic"}, "seq_start": {0.0, 1.0},
                 "seq_step": {0.0, 0.5}, "seq_custom": {"", "1.0, 2.0, 3.0"}, "interval_expression": {""},
                 "interval_expr_unit": _UNIT_NEUTRAL, "loop_count": {1}, "loop_duration": {60.0},
                 "loop_duration_unit": _UNIT_NEUTRAL, "target_index": {0}, "var_edit_operator": {"="},
                 "var_edit_value": {0.0}, "var_edit_expression": {""}, "var_edit_text": {""}},
    "condition": {},
}


def _neutral(kind, key, value):
    allowed = _NEUTRAL.get(kind, {}).get(key)
    if allowed is None:
        return False
    if isinstance(value, (list, dict)):
        return json.dumps(_norm(value), sort_keys=True, ensure_ascii=False) in allowed
    if isinstance(value, (int, float)) and not isinstance(value, bool):
        return float(value) in {v for v in allowed if isinstance(v, (int, float))}
    return value in allowed


class _FakeBuild:
    """meta 규칙(_META_RULES)이 묻는 모양 - 본문을 다시 읽은 결과로 판단한다."""

    def __init__(self, parsed):
        self.global_sequence = parsed.get("global_sequence") or []
        self.cycles = parsed.get("cycles") or []
        self.global_loop_mode = parsed.get("global_loop_mode", "infinite")


class _Residue:
    def __init__(self, writer, parsed):
        self.w = writer
        self.parsed = parsed
        self.build = _FakeBuild(parsed)
        self.lines = []

    def _split(self, kind, orig, parsed, skip=()):
        """(meta 칸, keep 칸). 아는 실행 칸이 본문과 다르면 버린다 - 마지막 확인이 실행 의미를 지킨다."""
        from script_known_fields import KNOWN_FIELDS
        rules = sf._META_RULES.get(kind, {})
        meta, keep = {}, {}
        for key, value in orig.items():
            if key in skip:
                continue
            if _same(value, parsed.get(key, _MISSING)):
                continue
            if value is None:
                continue
            if key not in KNOWN_FIELDS:
                keep[key] = copy.deepcopy(value)
                continue
            rule = rules.get(key)
            if rule is None or rule == "special":
                continue
            if key not in parsed and _neutral(kind, key, value):
                continue
            if _neutral(kind, key, value) and _neutral(kind, key, parsed.get(key)):
                continue
            if rule(self.build, parsed):
                meta[key] = copy.deepcopy(value)
        return meta, keep

    def _emit(self, word, target, payload):
        if payload:
            self.lines.append(f"{word} {target} {_json_tail(payload)}")

    def run(self):
        w, parsed = self.w, self.parsed
        data = w.data
        # 매크로
        macro_orig = {k: v for k, v in data.items() if k not in (
            "actions", "action_order", "cycles", "conditions", "global_sequence", "variables",
            "variable_initial", "per_pc_variables")}
        macro_parsed = {k: v for k, v in parsed.items()}
        meta, keep = self._split("macro", macro_orig, macro_parsed)
        order_meta = self._action_order_meta()
        if order_meta:
            meta["action_order"] = order_meta
        self._emit("meta", "macro", meta)
        # keep macro는 아직 받을 곳이 없다(해석기가 거부한다) - 모르는 최상위 칸은 담지 못한다.
        # 사이클과 스텝
        for i, (orig, new) in enumerate(zip(w.cycles, parsed.get("cycles") or [])):
            ref = w.cycle_refs[i]
            meta, keep = self._split("cycle", orig, new, skip=("name", "actions", "window_binding"))
            wb_meta = self._window_meta(orig.get("window_binding"), new.get("window_binding"))
            if wb_meta is not None:
                meta["window_binding"] = wb_meta
            self._emit("meta", f"cycle {ref}", meta)
            self._emit("keep", f"cycle {ref}", keep)
            o_steps = _addressable(orig.get("actions") or [], w.actions)
            p_steps = _addressable(new.get("actions") or [], None)
            for n, (o, p) in enumerate(zip(o_steps, p_steps), start=1):
                kind = "step"
                skip = ("action_id", "type", "cond_index", "enabled", "label")
                meta, keep = self._split(kind, o, p, skip=skip)
                self._emit("meta", f"cycle {ref} step {n}", meta)
                self._emit("keep", f"cycle {ref} step {n}", keep)
        # 액션
        mapping = _map_actions(w, parsed)
        for aid in w.order:
            new_id = mapping.get(aid)
            if new_id is None:
                continue
            orig = w.actions[aid]
            new = parsed["actions"][new_id]
            meta, keep = self._split("action", orig, new, skip=("id", "name"))
            ref = w.action_ref(aid)
            self._emit("meta", f"action {ref}", meta)
            self._emit("keep", f"action {ref}", keep)
        # 조건
        for i, (orig, new) in enumerate(zip(w.conditions, parsed.get("conditions") or [])):
            meta, keep = self._split("condition", orig, new, skip=("name", "images", "image_b64"))
            ref = w.cond_refs[i]
            self._emit("meta", f"condition {ref}", meta)
            self._emit("keep", f"condition {ref}", keep)
        # 실행 순서
        written = [it for it in w.sequence if w._sequence_item(it)]
        for n, (orig, new) in enumerate(zip(written, parsed.get("global_sequence") or []), start=1):
            skip = ("type", "cycle_index", "condition_index", "is_background", "action_id", "target_type")
            meta, keep = self._split("sequence", orig, new, skip=skip)
            self._emit("meta", f"sequence {n}", meta)
            self._emit("keep", f"sequence {n}", keep)
        return self.lines

    def _action_order_meta(self):
        w, parsed = self.w, self.parsed
        mapping = _map_actions(w, parsed)
        back = {v: k for k, v in mapping.items()}
        parsed_order = [back[a] for a in (parsed.get("action_order") or []) if a in back]
        if parsed_order == w.order:
            return None
        return [w.action_labels[a][0] for a in w.order]

    @staticmethod
    def _window_meta(orig, new):
        if not isinstance(orig, dict) or _same(orig, new):
            return None
        if not orig.get("enabled"):
            defaults = {"enabled": False, "title_pattern": "", "process_name": "", "align_enabled": False,
                        "align_x": 0, "align_y": 0, "align_width": 1280, "align_height": 720}
            if all(_same(v, defaults.get(k, _MISSING)) for k, v in orig.items()):
                return None      # 새 사이클이 처음 받는 꺼진 바인딩 그대로
            return copy.deepcopy(orig)
        if orig.get("align_enabled") or not isinstance(new, dict):
            return None
        memory = {k: orig[k] for k in ("align_x", "align_y", "align_width", "align_height")
                  if k in orig and not _same(orig[k], new.get(k))}
        return memory or None


def _addressable(steps, actions):
    """meta의 `step N`이 세는 스텝(트리거 끝·묶음 표시 제외). 원래 상태 쪽은 글에 적히지 않는 스텝
    (없는 액션을 가리키는 것, 문자열)을 빼고 센다."""
    out = []
    for s in steps:
        if not isinstance(s, dict) or s.get("type") in _MARKERS:
            continue
        if actions is not None and s.get("type") not in ("trigger", "variable_edit") \
                and s.get("action_id") not in actions:
            continue
        if actions is not None and s.get("type") == "variable_edit" and not _var_text(s):
            continue
        out.append(s)
    return out


def _registration_order(writer):
    """해석기가 액션을 처음 만나는 순서(맨 위 선언 -> 사이클 본문 순서). 다시 읽은 action_order와 짝이 맞는다."""
    seen = list(writer.declared)
    marked = set(seen)
    for c in writer.cycles:
        for s in c.get("actions") or []:
            if isinstance(s, dict) and s.get("type") not in ("trigger", "variable_edit") + _MARKERS:
                aid = s.get("action_id")
                if aid in writer.actions and aid not in marked:
                    seen.append(aid)
                    marked.add(aid)
    return seen


def _map_actions(writer, parsed):
    """원래 액션 id -> 다시 읽은 액션 id."""
    order = _registration_order(writer)
    parsed_order = [a for a in (parsed.get("action_order") or []) if a in (parsed.get("actions") or {})]
    if len(order) != len(parsed_order):
        raise sf.ScriptExportError("v2 형식을 다시 읽은 액션 수가 맞지 않습니다(쓰기 오류).")
    return dict(zip(order, parsed_order))


# ====================================================
# 공개 함수
# ====================================================

def render(data, assets_dir=None, comments_from=None, fragment=None):
    """상태 -> v2 정식 글. comments_from(원문)·fragment(부분 수정 조각)가 있으면 그 주석을 같은 문장
    옆으로 옮긴다."""
    data = copy.deepcopy(data)
    writer = _Writer(data, assets_dir)
    body = "\n".join(writer.lines()).rstrip() + "\n"
    warnings = []
    try:
        parsed = sf.parse_script(body, assets_dir=assets_dir, warnings=warnings)
    except sf.ScriptParseError as exc:
        raise sf.ScriptExportError(f"v2 형식을 만들었지만 다시 읽지 못했습니다(쓰기 오류): {exc}") from exc
    residue = _Residue(writer, parsed).run()
    text = body if not residue else body + "\n" + "\n".join(residue) + "\n"
    final_warnings = []
    try:
        final = sf.parse_script(text, assets_dir=assets_dir, warnings=final_warnings)
    except sf.ScriptParseError as exc:
        raise sf.ScriptExportError(f"v2 형식의 meta/keep 줄을 다시 읽지 못했습니다(쓰기 오류): {exc}") from exc
    hit = runtime_difference(runtime_view(_loaded(data)), runtime_view(_loaded(final)))
    if hit:
        path, before, after = hit
        raise sf.ScriptExportError(
            f"이 매크로를 v2 형식으로 변환하면 실행 의미가 달라져 저장하지 않았습니다({path}: {before!r} → {after!r}). "
            f"이 버전의 글 문법이 아직 이 설정을 적지 못합니다 - 앱의 JSON 저장(.json)을 사용하세요.")
    if final_warnings:
        raise sf.ScriptExportError(f"v2 형식을 다시 읽을 때 경고가 났습니다(쓰기 오류): {final_warnings[0]}")
    if comments_from or fragment:
        text = transplant_comments(comments_from or "", text, fragment=fragment)
    return text


def _loaded(state):
    """엔진이 불러올 때 고치는 것(옛 global_cycles로 실행 순서 만들기)을 반영한 모습. 사이클이 하나도 없는
    상태는 글로 적을 수 없다 - 읽는 쪽이 빈 '사이클 1'을 하나 두므로(엔진도 늘 하나는 둔다) 같게 본다."""
    out = dict(state)
    out["global_sequence"] = effective_sequence(state)
    # 실행 중 동작은 엔진처럼 읽는다: 이 매크로만 칸은 그 값, 나머지는 모든 매크로 기본값.
    overrides, defaults = run_overrides_from(state), run_defaults()
    for key, value in defaults.items():
        out[key] = overrides.get(key, value)
    if not out.get("cycles"):
        out["cycles"] = [{"name": "사이클 1", "actions": [], "loop_mode": "once", "loop_count": 1}]
    return out


def canonical_text(text, assets_dir=None):
    """저장용 글: 읽어서 v2 정식 모양으로 다시 쓰고 주석을 옮긴다. 이미 같은 모양이면 그대로."""
    data = sf.parse_script(text, assets_dir=assets_dir)
    out = render(data, assets_dir=assets_dir, comments_from=text)
    if _strip_trailing(out) == _strip_trailing(text):
        return text
    return out


def _strip_trailing(text):
    return "\n".join(line.rstrip() for line in text.replace("\r\n", "\n").strip().split("\n"))


# ====================================================
# 주석 옮기기
# ====================================================
# 다시 쓰면 줄의 모양이 바뀌므로, 원문의 주석을 **같은 문장**(같은 사이클의 같은 이름 액션 k번째 등)
# 옆으로 옮겨 붙인다. 자리를 찾지 못한 주석은 버리지 않고 글 끝에 모아 둔다.

_ORPHAN_HEADER = "# ---- 원래 글의 주석(같은 문장을 찾지 못해 여기 모았습니다) ----"
# 쓰기가 스스로 붙이는 주석 - 원문에서 옮겨 오지 않는다(다시 저장할 때마다 쌓이지 않게).
_GENERATED_COMMENT = re.compile(r"^#\s*(\(비어 있음\)|이 글 안에서만 (?:쓰는|사용하는) 구분용 이름|---- 원래 글의 주석)")
_NAME_RE = re.compile(r'"((?:[^"\\]|\\.)*)"')


def _split_comment(line):
    body = sf._strip_comment(line)
    rest = line[len(body):].strip() if line.startswith(body) else ""
    return body, rest if rest.startswith("#") else ""


def _statement_key(text):
    """한 문장의 '정체' - 같은 문장이면 v1·v2 표기가 달라도 같은 열쇠가 나온다."""
    words = text.strip().split()
    if not words:
        return None
    verb = words[0].rstrip(":")
    if verb == "off" and len(words) > 1:
        verb = words[1].rstrip(":")
        text = text.strip()[3:].strip()
    m = _NAME_RE.search(text)
    name = sf._unquote(m.group(1)) if m else None
    at = re.match(r"@(\d+)", text[m.end():]) if m else None
    if at:
        name = f"{name}@{at.group(1)}"
    if verb in ("wait", "when") and (verb == "when" or (len(words) > 1 and words[1] == "until")):
        return ("trigger", name)
    if verb in ("wait", "retry"):
        return (verb,)
    if verb == "var":
        return ("var", words[1] if len(words) > 1 else None)
    if verb == "run":
        return ("run", name)
    if verb in ("meta", "keep"):
        return (verb, " ".join(words[1:3]))
    if verb in ("version", "settings", "state", "sequence"):
        return (verb if verb != "state" else "settings",)
    if verb in ("cycle", "condition", "variable", "input", "action", "group", "watch"):
        return (verb, name)
    return ("step", name)


def _keyed_lines(text):
    """[(열쇠 경로, 줄 번호, 본문, 줄끝 주석)] 와 [(앞에 붙은 주석 줄들, 다음 문장 열쇠 경로)]."""
    lines = text.replace("\r\n", "\n").split("\n")
    stack, counts, out, pending, comments = [], {}, [], [], []
    last_action_path = None
    for i, raw in enumerate(lines):
        stripped = raw.strip()
        if not stripped:
            continue
        indent = len(raw) - len(raw.lstrip(" \t"))
        if stripped.startswith("#"):
            if not _GENERATED_COMMENT.match(stripped):
                pending.append(stripped)
            continue
        body, trailing = _split_comment(raw)
        if _GENERATED_COMMENT.match(trailing or "x"):
            trailing = ""
        key = _statement_key(body)
        while stack and stack[-1][0] >= indent:
            stack.pop()
        parent = tuple(k for _, k in stack)
        if key in (("wait",), ("retry",)) and last_action_path is not None:
            base = last_action_path + (key,)
        else:
            counts[(parent, key)] = counts.get((parent, key), 0) + 1
            base = parent + ((key, counts[(parent, key)]),)
            if key and key[0] == "step":
                last_action_path = base
            elif key not in (("wait",), ("retry",)):
                last_action_path = None
        out.append((base, i, body, trailing))
        if pending:
            comments.append((pending, base))
            pending = []
        stack.append((indent, (key, counts.get((parent, key), 1))))
    return out, comments, pending


def _comment_entries(text):
    """[(경로, "before"|"after", 주석 줄들)]과 글 끝에 남은 주석."""
    lines, blocks, tail = _keyed_lines(text)
    first = lines[0][0] if lines else None
    # 첫 문장 앞의 주석은 글 머리의 설명이다 - 그 문장이 어디로 가든 글 맨 위에 둔다.
    entries = [(path, "head" if path == first else "before", list(block)) for block, path in blocks]
    entries += [(path, "after", [trailing]) for path, _i, _b, trailing in lines if trailing]
    return entries, list(tail)


def _leaf(path):
    """자리를 못 찾았을 때 대신 찾을 '같은 이름의 문장'. 이름 없는 문장(wait·retry 등)은 None."""
    leaf = path[-1]
    if not (isinstance(leaf, tuple) and leaf and isinstance(leaf[0], tuple)):
        return None
    key = leaf[0]
    if len(key) < 2 or key[1] is None:
        return None
    if key[0] == "action":
        return ("step", key[1])        # 맨 위 액션 선언이 사라졌으면 그 액션을 쓰는 스텝 옆으로
    return key


def transplant_comments(source, target, fragment=None):
    """source(원문)의 주석을 target(v2 정식 글)의 같은 문장 옆으로 옮긴 글.

    fragment(부분 수정 조각)에 주석이 있으면, 조각이 다시 적은 최상위 블록에서는 조각의 주석이 원문의 것을
    대신한다(AI가 블록을 고쳐 쓰며 주석도 고쳐 적었다). 같은 자리를 못 찾으면 같은 이름의 문장 옆에 두고,
    그래도 못 찾은 주석은 버리지 않고 글 끝에 모은다."""
    entries, tail = _comment_entries(source)
    if fragment:
        frag_entries, frag_tail = _comment_entries(fragment)
        # 조각 머리의 주석은 조각이 고친 첫 블록의 설명이다(글 전체의 머리가 아니다).
        frag_entries = [(p, "before" if s == "head" else s, c) for p, s, c in frag_entries]
        frag_lines, _b, _t = _keyed_lines(fragment)
        replaced = {p[0] for p, *_x in frag_lines} & {p[0] for p, _s, _c in frag_entries}
        entries = [e for e in entries if e[0][0] not in replaced] + frag_entries
        tail += frag_tail
    if not entries and not tail:
        return target
    tgt_lines, _blocks, _tail = _keyed_lines(target)
    where = {path: idx for path, idx, _b, _t in tgt_lines}
    by_leaf = {}
    for path, idx, _b, _t in tgt_lines:
        if _leaf(path) is not None:
            by_leaf.setdefault(_leaf(path), idx)
    lines = target.replace("\r\n", "\n").split("\n")
    before, after, orphans, head = {}, {}, [], []
    for path, side, comments in entries:
        if side == "head":
            head.extend(comments)
            continue
        idx = where.get(path)
        if idx is None and _leaf(path) is not None:
            idx = by_leaf.get(_leaf(path))
        if idx is None:
            orphans.extend(comments)
        else:
            (before if side == "before" else after).setdefault(idx, []).extend(comments)
    out = list(dict.fromkeys(head))
    for i, line in enumerate(lines):
        indent = line[:len(line) - len(line.lstrip(" "))]
        for c in before.get(i, []):
            out.append(indent + c)
        extra = after.get(i)
        if extra:
            # raw_action·meta·keep 줄 끝은 JSON이라 주석을 그 앞줄로 올린다(따옴표 판별이 흔들리지 않게).
            if line.rstrip().endswith("}"):
                out.extend(indent + c for c in extra)
                out.append(line)
            else:
                out.append(line + "  " + "  ".join(extra))
        else:
            out.append(line)
    text = "\n".join(out).rstrip() + "\n"
    if tail:
        text += "\n" + "\n".join(tail) + "\n"          # 원문 끝의 주석은 글 끝에 그대로
    if orphans:
        text += f"\n{_ORPHAN_HEADER}\n" + "\n".join(dict.fromkeys(orphans)) + "\n"
    return text
