# SPDX-FileCopyrightText: 2026 ORNel
# SPDX-License-Identifier: GPL-3.0-only
"""탭마다 따로 도는 실행 취소 / 다시 실행.

예전 되돌리기는 **매크로 전체 사진** 한 줄 줄이었다. 사이클 탭에서 이름을 바꾸고, 액션 탭에서
액션을 하나 지운 뒤, 사이클 탭으로 돌아와 "실행 취소"를 누르면 **방금 지운 액션이** 되살아났다 -
어느 탭에서 누르든 가장 최근 일을 되돌리기 때문이다. 사용자는 "이 탭에서 한 일"을 되돌리려 한다.

그래서 기록을 탭(범위)별로 나눈다. 그런데 범위마다 **자기 칸만** 사진으로 되돌리면 안 된다.
액션 하나를 지우면 그 액션을 쓰던 사이클 스텝도 같이 빠진다. 액션 칸만 되돌리면 액션은 돌아오는데
사이클 속 자리는 영영 비어 있다. 반대로 전체 사진으로 되돌리면 그 사이 다른 탭에서 한 일이 지워진다.

그래서 **무엇이 바뀌었는지(차이)** 를 기록하고, 되돌릴 때 그 차이만 거꾸로 적용한다.
  - 편집 하나 = 바뀐 자리(경로)마다 (전 값, 후 값).
  - 되돌리기 = 그 자리들이 **아직 후 값 그대로면** 전 값으로 돌린다. 다른 자리는 건드리지 않는다.
  - 그 사이 다른 탭에서 **같은 자리를** 바꿨으면(충돌) 말없이 덮어쓰지 않고 멈춰서 알린다.
    사용자가 그래도 하겠다고 하면(force) 겹친 칸은 이 편집 직전 모습으로 통째로 돌린다.

사이클 선택(current_cycle_idx)은 **보는 위치**라서 충돌로 치지 않는다. 변수는 실행하면 값이 바뀌므로
"있다/없다"만 충돌로 본다 - 실행 한 번 했다고 "변수 추가"를 되돌릴 수 없게 되면 곤란하다.

이 모듈은 엔진을 모른다. 상태는 JSON으로 옮길 수 있는 dict(`server._capture_snapshot()` 모양)다.
"""

import copy
import json
import threading
from collections import Counter
from difflib import SequenceMatcher

SCOPES = ("action", "cycle", "condition", "global", "simple")

SCOPE_LABELS = {
    "action": "액션 관리",
    "cycle": "사이클 관리",
    "condition": "조건 관리",
    "global": "전체 실행 관리",
    "simple": "간단 모드",
}

# 탭(화면이 X-Ornel-Tab으로 알려준다) → 범위. 여기 없는 탭(홈·블록·스크립트·AI 등)에서 한 일은
# 바뀐 칸을 보고 범위를 정한다(classify).
TAB_SCOPES = {"action": "action", "cycle": "cycle", "condition": "condition",
              "global": "global", "simple": "simple"}

# 상태의 맨 윗칸 → 그 칸을 다루는 탭. 여러 범위를 건드린 편집은 앞쪽 범위로 간다
# (액션을 만들면 사이클에도 붙는다 - 그건 "액션을 만든 일"이다).
FIELD_SCOPES = {
    "actions": "action", "action_order": "action",
    "cycles": "cycle", "current_cycle_idx": "cycle",
    "conditions": "condition", "variables": "condition", "variable_initial": "condition",
    "global_monitors": "condition",
}
_SCOPE_PRIORITY = ("action", "cycle", "condition", "global")

# 보는 위치일 뿐인 칸. 되돌릴 수 있으면 되돌리고, 그 사이 바뀌었으면 조용히 둔다.
# opened_file(어느 파일의 내용인가)도 같다 - 그대로면 함께 되돌리고(불러오기를 되돌리면 앞 파일로),
# 그 사이 다른 이름으로 저장했으면 그 이름을 둔다.
SOFT_FIELDS = frozenset({"current_cycle_idx", "opened_file"})

MISSING = object()


class _NoPath(Exception):
    pass


def _jsonish_equal(a, b):
    if a is MISSING or b is MISSING:
        return a is b
    # 좌표가 튜플/리스트로 섞여 들어오는 경우가 있다(엔진은 튜플, 저장본은 리스트).
    if isinstance(a, (list, tuple)) and isinstance(b, (list, tuple)):
        return len(a) == len(b) and all(_jsonish_equal(x, y) for x, y in zip(a, b))
    if isinstance(a, dict) and isinstance(b, dict):
        return a.keys() == b.keys() and all(_jsonish_equal(a[k], b[k]) for k in a)
    return a == b


def diff(before, after, path=()):
    """두 상태의 차이를 (경로, 전 값, 후 값) 목록으로. 경로는 dict 키·리스트 번호의 튜플.

    리스트는 길이가 같을 때만 칸마다 파고든다. 길이가 바뀌면(스텝 추가·삭제) 그 리스트 전체가
    한 자리다 - 번호가 밀려서 칸별로 비교하면 뜻이 없어진다."""
    if isinstance(before, dict) and isinstance(after, dict):
        out = []
        for key in list(before.keys()) + [k for k in after.keys() if k not in before]:
            out.extend(diff(before.get(key, MISSING), after.get(key, MISSING), path + (key,)))
        return out
    if (isinstance(before, (list, tuple)) and isinstance(after, (list, tuple))
            and len(before) == len(after)):
        out = []
        for i, (x, y) in enumerate(zip(before, after)):
            out.extend(diff(x, y, path + (i,)))
        return out
    if _jsonish_equal(before, after):
        return []
    return [(path, copy.deepcopy(before) if before is not MISSING else MISSING,
             copy.deepcopy(after) if after is not MISSING else MISSING)]


def _get(state, path):
    cur = state
    for key in path:
        if isinstance(cur, dict):
            if key not in cur:
                return MISSING
            cur = cur[key]
        elif isinstance(cur, list) and isinstance(key, int):
            if not 0 <= key < len(cur):
                raise _NoPath(path)
            cur = cur[key]
        else:
            raise _NoPath(path)
    return cur


def _set(state, path, value):
    cur = state
    for key in path[:-1]:
        if isinstance(cur, dict) and key in cur:
            cur = cur[key]
        elif isinstance(cur, list) and isinstance(key, int) and 0 <= key < len(cur):
            cur = cur[key]
        else:
            raise _NoPath(path)
    last = path[-1]
    if isinstance(cur, dict):
        if value is MISSING:
            cur.pop(last, None)
        else:
            cur[last] = copy.deepcopy(value)
    elif isinstance(cur, list) and isinstance(last, int) and 0 <= last < len(cur) and value is not MISSING:
        cur[last] = copy.deepcopy(value)
    else:
        raise _NoPath(path)


def _key(value):
    import json
    return json.dumps(value, sort_keys=True, ensure_ascii=False, default=str)


def _lcs_pairs(a, b):
    """두 리스트에서 순서를 지키며 같은 원소끼리 짝지은 (a 번호, b 번호) 목록(최장 공통 부분열)."""
    ka, kb = [_key(x) for x in a], [_key(y) for y in b]
    n, m = len(ka), len(kb)
    table = [[0] * (m + 1) for _ in range(n + 1)]
    for i in range(n - 1, -1, -1):
        for j in range(m - 1, -1, -1):
            table[i][j] = table[i + 1][j + 1] + 1 if ka[i] == kb[j] else max(table[i + 1][j], table[i][j + 1])
    pairs, i, j = [], 0, 0
    while i < n and j < m:
        if ka[i] == kb[j]:
            pairs.append((i, j))
            i += 1
            j += 1
        elif table[i + 1][j] >= table[i][j + 1]:
            i += 1
        else:
            j += 1
    return pairs


_CONFLICT = object()


def _merge_list_revert(restore, expected, current):
    """리스트 길이를 바꾼 편집(restore → expected)을, 그 뒤 더 바뀐 current 위에서 거꾸로 적용한다.

    예: 사이클을 하나 추가한 뒤(사이클 탭) 첫 사이클의 스텝을 지웠다(액션 탭). 리스트 전체를 한 자리로
    보면 사이클 추가를 되돌릴 때마다 충돌이 난다. 대신 **그 편집이 넣은 원소는 빼고, 뺀 원소는 제자리에
    다시 넣고**, 나머지 원소는 지금 모습 그대로 둔다.
    - 넣었던 원소가 그 뒤 바뀌었거나 없어졌으면 충돌.
    - 뺀 원소를 넣을 자리의 이웃이 둘 다 바뀌어 자리를 알 수 없으면 충돌."""
    kept = _lcs_pairs(restore, expected)
    kept_restore = {i for i, _ in kept}
    kept_expected = {j for _, j in kept}
    in_current = dict(_lcs_pairs(expected, current))   # expected 번호 → current 번호

    drop = set()
    for j in range(len(expected)):
        if j not in kept_expected:
            if j not in in_current:
                return _CONFLICT
            drop.add(in_current[j])

    inserts = {}
    for i in range(len(restore)):
        if i in kept_restore:
            continue
        after = next((pair for pair in kept if pair[0] > i), None)
        before = next((pair for pair in reversed(kept) if pair[0] < i), None)
        if after is not None and after[1] in in_current:
            pos = in_current[after[1]]
        elif before is not None and before[1] in in_current:
            pos = in_current[before[1]] + 1
        elif len(current) == len(expected):
            pos = before[1] + 1 if before is not None else 0
        else:
            return _CONFLICT
        inserts.setdefault(pos, []).append(copy.deepcopy(restore[i]))

    merged = []
    for pos in range(len(current) + 1):
        merged.extend(inserts.get(pos, []))
        if pos < len(current) and pos not in drop:
            merged.append(copy.deepcopy(current[pos]))
    return merged


# 녹화·다중 클릭의 나란한 목록(macro_core.RECORD_PARALLEL_FIELDS와 같다). 같은 번호의 칸들이 입력 하나다.
_ROW_FIELDS = ("coords", "buttons", "intervals", "interval_units", "keys", "durations", "paths", "click_snap_slots")
_MAX_ROW_COMPARES = 4_000_000


def _input_rows(action):
    """녹화 액션 → 입력마다 한 줄(칸은 _ROW_FIELDS 순서). 목록이 없거나 짧으면 그 칸은 MISSING. 녹화가 아니면 None."""
    if not isinstance(action, dict) or action.get("type") not in ("record", "multi"):
        return None
    lists = [action.get(f) if action.get(f) is not None else () for f in _ROW_FIELDS]
    if not all(isinstance(v, (list, tuple)) for v in lists):
        return None
    return [tuple(v[i] if i < len(v) else MISSING for v in lists) for i in range(max(map(len, lists)))]


def _changed_regions(old, new):
    """old → new에서 달라진 곳 [(old 시작, 끝, new 시작, 끝)]. 견줄 것이 너무 많으면 None."""
    n, m, head, tail = len(old), len(new), 0, 0
    while head < min(n, m) and old[head] == new[head]:
        head += 1
    while tail < min(n, m) - head and old[n - 1 - tail] == new[m - 1 - tail]:
        tail += 1
    a, b = old[head:n - tail], new[head:m - tail]
    count = Counter(b)
    if sum(count[key] for key in a) > _MAX_ROW_COMPARES:
        return None
    pairs = [(i + k, j + k) for i, j, size in SequenceMatcher(None, a, b, autojunk=False).get_matching_blocks()
             for k in range(size)]
    if len(a) == len(b):
        same_place = [(i, i) for i in range(len(a)) if a[i] == b[i]]
        if len(same_place) >= len(pairs):
            pairs = same_place
    out, i, j = [], 0, 0
    for x, y in [*pairs, (len(a), len(b))]:
        if x > i or y > j:
            out.append((head + i, head + x, head + j, head + y))
        i, j = x + 1, y + 1
    return out


def _merge_rows(restore, expected, current):
    """입력 줄 단위의 세 갈래 합치기: current에서 restore → expected 편집만 거꾸로. 확실하지 않으면 _CONFLICT."""
    keys = [[_key(row) for row in rows] for rows in (restore, expected, current)]
    todo = [_changed_regions(keys[1], keys[0]), _changed_regions(keys[1], keys[2])]
    if None in todo:
        return _CONFLICT

    def grows(region):
        return region[1] - region[0] != region[3] - region[2]

    merged, a, b, c = [], 0, 0, 0
    while todo[0] or todo[1]:
        first = min(side[0][:2] for side in todo if side)
        merged += current[c:c + first[0] - a]
        a, b, c = first[0], b + first[0] - a, c + first[0] - a
        used, end = ([], []), a
        growing = True
        while growing:
            growing = False
            for side, taken, other in ((todo[0], used[0], used[1]), (todo[1], used[1], used[0])):
                if not side:
                    continue
                region = side[0]
                # 맞닿기만 했으면 따로 본다. 단, 끼워 넣은 줄과 줄 수가 바뀐 곳이 맞닿으면 어느 쪽이 먼저인지 모른다.
                touches = (region[0] == end and other and other[-1][1] == end
                           and any(p[0] == p[1] and grows(q) for p, q in ((region, other[-1]), (other[-1], region))))
                if region[0] < end or touches or (not used[0] and not used[1] and region[:2] == first):
                    taken.append(side.pop(0))
                    end = max(end, region[1])
                    growing = True
        b_end, c_end = (at + end - a + sum(r[3] - r[2] - r[1] + r[0] for r in taken)
                        for at, taken in ((b, used[0]), (c, used[1])))
        if not used[0]:
            merged += current[c:c_end]
        elif not used[1]:
            merged += restore[b:b_end]
        elif end - a == b_end - b == c_end - c:
            for k in range(end - a):
                row = []
                for was, edited, now in zip(restore[b + k], expected[a + k], current[c + k]):
                    if _jsonish_equal(was, edited):
                        row.append(now)
                    elif _jsonish_equal(now, edited):
                        row.append(was)
                    else:
                        return _CONFLICT
                merged.append(tuple(row))
        else:
            return _CONFLICT
        a, b, c = end, b_end, c_end
    return merged + current[c:]


def _merge_recording(restore, expected, current):
    """같은 녹화를 그 뒤 다른 탭에서 또 고쳤을 때: 나란한 목록을 입력 줄로 묶어 합친 {칸: 새 목록} 또는 _CONFLICT.

    목록마다 따로 합치면 '왼쪽·왼쪽·왼쪽'처럼 같은 값이 이어질 때 지운 자리를 목록마다 다르게 골라, 오른쪽 클릭이나
    누름 시간이 말없이 다른 입력으로 옮겨 갔다. 그대로면(합칠 것이 없으면) None."""
    rows = [_input_rows(action) for action in (restore, expected, current)]
    if None in rows or _jsonish_equal(rows[1], rows[2]):
        return None
    merged = _merge_rows(*rows)
    # 똑같은 입력이 이어지면 어느 것이 지워졌는지 앞에서 볼 때와 뒤에서 볼 때 답이 다르다 - 그때는 묻는다.
    if merged is _CONFLICT or not _jsonish_equal(merged[::-1], _merge_rows(*(r[::-1] for r in rows))):
        return _CONFLICT
    out = {}
    for n, field in enumerate(_ROW_FIELDS):
        column = [row[n] for row in merged]
        while column and column[-1] is MISSING:
            column.pop()
        if any(value is MISSING for value in column):
            return _CONFLICT
        if column or current.get(field):
            out[field] = column if column or field in restore else MISSING
    return out


def _referenced_missing(state):
    """이 상태에서 **없는 액션을 가리키는** 스텝들의 액션 id."""
    if not isinstance(state, dict):
        return set()
    actions = state.get("actions")
    cycles = state.get("cycles")
    if not isinstance(actions, dict) or not isinstance(cycles, list):
        return set()
    missing = set()
    for cycle in cycles:
        if not isinstance(cycle, dict):
            continue
        for step in cycle.get("actions") or []:
            aid = step.get("action_id") if isinstance(step, dict) else step
            if isinstance(aid, str) and aid and aid not in actions:
                missing.add(aid)
    return missing


def _dangling_condition_refs(state):
    """이 상태에서 **없는 조건을 가리키는** 곳들. 조건은 id가 없고 번호로만 참조된다.

    가리키는 곳은 넷이다: 사이클 안의 트리거 스텝, 액션의 성공 확인(재시도), 전체 실행 순서의
    감시, 배경 감시 목록. 번호가 조건 개수를 넘으면 끊긴 것이다."""
    if not isinstance(state, dict):
        return set()
    conditions = state.get("conditions")
    if not isinstance(conditions, list):
        return set()
    count = len(conditions)

    def bad(idx):
        return isinstance(idx, int) and not isinstance(idx, bool) and not 0 <= idx < count

    out = set()
    for ci, cycle in enumerate(state.get("cycles") or []):
        if not isinstance(cycle, dict):
            continue
        for si, step in enumerate(cycle.get("actions") or []):
            if isinstance(step, dict) and step.get("type") == "trigger" and bad(step.get("cond_index")):
                out.add(("trigger", ci, si, step.get("cond_index")))
    for aid, action in (state.get("actions") or {}).items():
        if (isinstance(action, dict) and action.get("retry_enabled")
                and bad(action.get("retry_cond_index"))):
            out.add(("retry", aid, action.get("retry_cond_index")))
    for gi, item in enumerate(state.get("global_sequence") or []):
        if isinstance(item, dict) and item.get("type") == "trigger" and bad(item.get("condition_index")):
            out.add(("sequence", gi, item.get("condition_index")))
    for mi, monitor in enumerate(state.get("global_monitors") or []):
        if isinstance(monitor, dict) and bad(monitor.get("cond_index")):
            out.add(("monitor", mi, monitor.get("cond_index")))
    return out


def _new_orphans(before, after):
    """이번 되돌리기가 **새로 만들어 내는** 끊긴 참조만.

    이미 끊겨 있던 것(손으로 고친 파일, 예전 사고)까지 막으면 되돌리기가 영영 안 된다."""
    return _referenced_missing(after) - _referenced_missing(before)


def _dangling_cycle_refs(state):
    """이 상태에서 **없는 사이클을 가리키는** 전체 실행 순서 항목들. 사이클도 번호로만 참조된다."""
    if not isinstance(state, dict) or not isinstance(state.get("cycles"), list):
        return set()
    count = len(state["cycles"])
    out = set()
    for gi, item in enumerate(state.get("global_sequence") or []):
        if isinstance(item, dict) and item.get("type") == "cycle":
            idx = item.get("cycle_index")
            if isinstance(idx, int) and not isinstance(idx, bool) and not 0 <= idx < count:
                out.add(("sequence", gi, idx))
    return out


def _new_cycle_orphans(before, after):
    """사이클을 만들고(사이클 탭) 실행 순서에 넣은 뒤(전체 실행 탭) 사이클 탭에서 실행 취소를 누르면,
    사이클만 사라지고 실행 순서는 없는 사이클 번호를 가리킨 채 남았다. 같은 방식으로 먼저 묻는다."""
    return _dangling_cycle_refs(after) - _dangling_cycle_refs(before)


def _reconcile_action_order(state):
    """강제로 `actions`를 통째로 되돌리면 `action_order`와 어긋날 수 있다(순서 목록에 없는 액션,
    없는 액션을 가리키는 순서). 순서는 유지하고 모자란 것은 끝에 붙인다."""
    actions = state.get("actions")
    order = state.get("action_order")
    if not isinstance(actions, dict) or not isinstance(order, list):
        return
    seen = set()
    fixed = []
    for aid in order:
        if aid in actions and aid not in seen:
            fixed.append(aid)
            seen.add(aid)
    fixed.extend(aid for aid in actions if aid not in seen)
    state["action_order"] = fixed


def _new_condition_orphans(before, after):
    """조건 쪽의 같은 검사. 조건을 만들고(조건 탭) 그 조건으로 사이클에 트리거를 넣은 뒤(사이클 탭)
    조건 탭에서 실행 취소를 누르면, 조건만 사라지고 트리거는 없는 조건을 가리킨 채 남았다 -
    경고도 없었다. 액션의 끊긴 참조와 똑같은 모양의 사고라 똑같이 먼저 묻는다."""
    return _dangling_condition_refs(after) - _dangling_condition_refs(before)


def _is_row_path(path):
    return len(path) > 2 and path[0] == "actions" and path[2] in _ROW_FIELDS


def _presence_only(path):
    """변수 값은 실행하면 바뀐다 - 있다/없다만 본다."""
    return len(path) == 2 and path[0] == "variables"


def classify(changes):
    scopes = {FIELD_SCOPES.get(change[0][0], "global") for change in changes if change[0]}
    for scope in _SCOPE_PRIORITY:
        if scope in scopes:
            return scope
    return "global"


_MISSING_MARK = {"__ornel_undo_missing__": True}


def _pack_fields(state, fields):
    """칸 전체(강제 되돌리기 때만 쓴다)를 압축해 둔다(4차 점검 G2). 예전엔 편집마다 칸 전체를 깊은 복사로
    두 벌(전·후) 들고 있어 5,000단계 매크로는 30번 고치면 약 570MB였다. JSON으로 바로 압축하므로 복사도 없다."""
    import zlib
    raw = {f: (state.get(f) if f in state else _MISSING_MARK) for f in fields}
    return zlib.compress(json.dumps(raw, ensure_ascii=False, default=str).encode("utf-8"), 3)


def _unpack_fields(blob):
    import zlib
    raw = json.loads(zlib.decompress(blob).decode("utf-8"))
    return {f: (MISSING if v == _MISSING_MARK else v) for f, v in raw.items()}


class Entry:
    __slots__ = ("scope", "changes", "_before_blob", "_after_blob", "_fields", "seq", "moved", "size")

    def __init__(self, scope, changes, before, after, seq):
        self.scope = scope
        self.changes = changes
        fields = {change[0][0] for change in changes if change[0]}
        self._fields = frozenset(fields)
        self._before_blob = _pack_fields(before, fields)
        self._after_blob = _pack_fields(after, fields)
        self.seq = seq
        self.moved = seq        # 마지막으로 편집·취소·다시 실행한 차례 - 범위 없이 부를 때 이 순서로 고른다
        # 이 기록이 차지하는 대략의 크기(바이트) - 기록 전체에 상한을 둔다(UndoHistory.max_bytes).
        self.size = len(self._before_blob) + len(self._after_blob) + _changes_size(changes)

    @property
    def before_fields(self):
        return _unpack_fields(self._before_blob)

    @property
    def after_fields(self):
        return _unpack_fields(self._after_blob)

    @property
    def fields(self):
        return set(self._fields)


def _changes_size(changes):
    try:
        return len(json.dumps([[list(map(str, path)), before, after] for path, before, after in changes],
                              ensure_ascii=False, default=str))
    except Exception:
        return 0


def _opens(stack):
    """맨 위 것을 되돌리면 다른 매크로가 열리는가(server._restore_snapshot이 연 번호를 올리는 때와 같다). 모르면 그렇다고 본다."""
    return bool(stack) and any(not path or tuple(path[:2]) in (("opened_file",), ("opened_file", "name"))
                               for path, _before, _after in stack[-1].changes)


def _only_soft(changes):
    return all(change[0] and change[0][0] in SOFT_FIELDS for change in changes)


class UndoHistory:
    # 기록 전체의 크기 상한(4차 점검 G2) - 넘으면 가장 오래된 편집부터 버린다(4GB PC에서도 버티게).
    DEFAULT_MAX_BYTES = 50 * 1024 * 1024

    def __init__(self, max_entries=30, max_bytes=None):
        self.max_entries = max_entries
        self.max_bytes = self.DEFAULT_MAX_BYTES if max_bytes is None else max_bytes
        self._lock = threading.RLock()
        self._seq = 0
        self._undo = {scope: [] for scope in SCOPES}
        self._redo = {scope: [] for scope in SCOPES}

    # ── 기록 ───────────────────────────────────────────────────────────
    def _changes(self, before, after):
        changes = diff(before, after)
        # 사이클 선택만 바뀐 것은 편집이 아니다 - 되돌리기 칸을 하나 먹으면 헛눌림이 된다.
        return [] if not changes or _only_soft(changes) else changes

    def _scope_for(self, changes, hint):
        return hint if hint in SCOPES else classify(changes)

    def record(self, before, after, scope_hint=None):
        """편집 한 번을 기록한다. 아무것도 안 바뀌었으면(실패한 요청 등) 기록하지 않고 None."""
        changes = self._changes(before, after)
        if not changes:
            return None
        with self._lock:
            self._seq += 1
            entry = Entry(self._scope_for(changes, scope_hint), changes, before, after, self._seq)
            stack = self._undo[entry.scope]
            stack.append(entry)
            if len(stack) > self.max_entries:
                del stack[0]
            self._redo[entry.scope].clear()
            self._trim_bytes(keep=entry)
            return entry

    def total_bytes(self):
        with self._lock:
            return sum(e.size for stack in list(self._undo.values()) + list(self._redo.values()) for e in stack)

    def _trim_bytes(self, keep=None):
        """모든 범위를 합쳐 max_bytes를 넘으면 가장 오래된 기록부터 버린다(방금 것은 남긴다)."""
        if not self.max_bytes:
            return
        while self.total_bytes() > self.max_bytes:
            candidates = [(e.seq, stack, e) for stack in list(self._undo.values()) + list(self._redo.values())
                          for e in stack if e is not keep]
            if not candidates:
                return
            _seq, stack, oldest = min(candidates, key=lambda item: item[0])
            stack.remove(oldest)

    def refresh(self, entry, before, after, scope_hint=None):
        """요청 도중에 한 번 기록한 편집을 요청이 끝난 뒤 최종 모습으로 고친다.

        화면 갱신은 편집 중간에 나갈 수도 있어서, 그때 잡힌 차이가 전부가 아닐 수 있다.
        돌려주는 값은 최종 기록(없어졌으면 None)."""
        changes = self._changes(before, after)
        with self._lock:
            stack = self._undo.get(entry.scope, [])
            if entry not in stack:
                # 그 사이 되돌려졌거나 밀려났다 - 손대지 않는다.
                return entry if entry in self._redo.get(entry.scope, []) else None
            if not changes:
                stack.remove(entry)
                return None
            fresh = Entry(self._scope_for(changes, scope_hint), changes, before, after, entry.seq)
            stack[stack.index(entry)] = fresh
            if fresh.scope != entry.scope:
                stack.remove(fresh)
                self._undo[fresh.scope].append(fresh)
                self._undo[fresh.scope].sort(key=lambda e: e.seq)
            return fresh

    def clear(self):
        with self._lock:
            for scope in SCOPES:
                self._undo[scope].clear()
                self._redo[scope].clear()

    # ── 조회 ───────────────────────────────────────────────────────────
    def can_undo(self, scope):
        return bool(self._undo.get(scope))

    def can_redo(self, scope):
        return bool(self._redo.get(scope))

    def summary(self):
        return {scope: {"can_undo": self.can_undo(scope), "can_redo": self.can_redo(scope),
                        "undo_count": len(self._undo[scope]), "redo_count": len(self._redo[scope]),
                        "undo_opens": _opens(self._undo[scope]), "redo_opens": _opens(self._redo[scope])}
                for scope in SCOPES}

    def entries(self, scope, which="undo"):
        return list((self._undo if which == "undo" else self._redo).get(scope, []))

    def latest_scope(self, which="undo"):
        """범위를 말하지 않은 호출(홈 등): 취소는 마지막에 한 편집(다시 실행한 것 포함), 다시 실행은 마지막에 취소한 편집의 범위.

        편집 번호(seq)로 고르면 여러 범위를 취소한 뒤 다시 실행할 때 나중 편집부터 되살려, 충돌하거나 항목이 두 번 들어갔다."""
        stacks = self._undo if which == "undo" else self._redo
        tops = [(stack[-1].moved, scope) for scope, stack in stacks.items() if stack]
        return max(tops)[1] if tops else None

    # ── 되돌리기 ──────────────────────────────────────────────────────
    def undo(self, scope, current, force=False):
        return self._move(scope, current, force, backwards=True)

    def redo(self, scope, current, force=False):
        return self._move(scope, current, force, backwards=False)

    def _move(self, scope, current, force, backwards):
        if scope not in SCOPES:
            return {"status": "error", "message": f"알 수 없는 범위입니다: {scope}"}
        with self._lock:
            source = self._undo[scope] if backwards else self._redo[scope]
            target = self._redo[scope] if backwards else self._undo[scope]
            if not source:
                return {"status": "nothing"}
            entry = source[-1]
            expected_index, restore_index = (2, 1) if backwards else (1, 2)
            restore_fields = entry.before_fields if backwards else entry.after_fields

            state = copy.deepcopy(current)
            conflicts = set()
            plan = []
            merged_lists = False    # 목록을 통째가 아니라 합쳐서 되돌렸는가(아래 반대쪽 기록 참고)
            recordings = {change[0][1] for change in entry.changes if _is_row_path(change[0])}
            merged_recordings = set()
            if recordings:
                expected_actions = (entry.after_fields if backwards else entry.before_fields)["actions"]
                for aid in recordings:
                    versions = [(actions or {}).get(aid) for actions in
                                (restore_fields["actions"], expected_actions, current.get("actions"))]
                    merged = _merge_recording(*versions)
                    if merged is None:
                        continue
                    merged_recordings.add(aid)
                    if merged is _CONFLICT:
                        conflicts.add("actions")
                        continue
                    plan += [(("actions", aid, field), column) for field, column in merged.items()]
                    merged_lists = True
            for change in reversed(entry.changes) if backwards else entry.changes:
                path, expected, value = change[0], change[expected_index], change[restore_index]
                field = path[0]
                if _is_row_path(path) and path[1] in merged_recordings:
                    continue
                try:
                    now = _get(current, path)
                except _NoPath:
                    now = _NoPath
                if now is not _NoPath and (
                        _jsonish_equal(now, expected)
                        or (_presence_only(path) and (now is MISSING) == (expected is MISSING))):
                    plan.append((path, value))
                elif (isinstance(now, list) and isinstance(expected, (list, tuple))
                        and isinstance(value, (list, tuple))
                        and (merged := _merge_list_revert(list(value), list(expected), now)) is not _CONFLICT):
                    plan.append((path, merged))
                    merged_lists = True
                elif field in SOFT_FIELDS:
                    continue
                else:
                    conflicts.add(field)

            if conflicts and not force:
                return {"status": "conflict", "fields": sorted(conflicts),
                        "later_scopes": self._later_scopes(entry, conflicts)}

            for path, value in plan:
                if path[0] in conflicts:
                    continue
                try:
                    _set(state, path, value)
                except _NoPath:
                    conflicts.add(path[0])

            # 자기 칸만 보면 놓치는 겹침이 하나 있다: **다른 탭이 나중에 만든 의존**이다.
            #
            # 액션을 하나 만들고(액션 탭) 그걸 사이클에 끌어다 놓은 뒤(사이클 탭) 액션 탭에서
            # 실행 취소를 누르면, 이 편집의 차이에는 `actions`만 들어 있어서 여기까지 아무
            # 충돌도 안 잡힌다. 그래서 액션만 사라지고 **사이클 스텝은 그 액션을 계속
            # 가리킨 채 남는다.** 실행하면 그 스텝만 조용히 빠진다.
            #
            # 맨 위 설명이 말하는 반대 방향(액션을 지우면 스텝도 같이 빠진다)은 한 편집
            # 안에 두 칸이 같이 들어 있어 저절로 지켜지지만, 이쪽은 편집이 둘로 나뉘어
            # 있어서 따로 봐야 한다.
            orphans = _new_orphans(current, state)
            if orphans and not force:
                return {"status": "conflict", "fields": ["cycles"],
                        "later_scopes": self._later_scopes(entry, {"cycles"}),
                        "reason": "orphan", "orphans": sorted(orphans)}
            condition_orphans = _new_condition_orphans(current, state)
            if condition_orphans and not force:
                using = {"cycles", "actions", "global_sequence", "global_monitors"}
                return {"status": "conflict", "fields": sorted(using),
                        "later_scopes": self._later_scopes(entry, using),
                        "reason": "condition_orphan",
                        "orphans": sorted(condition_orphans, key=repr)}
            cycle_orphans = _new_cycle_orphans(current, state)
            if cycle_orphans and not force:
                return {"status": "conflict", "fields": ["global_sequence"],
                        "later_scopes": self._later_scopes(entry, {"global_sequence"}),
                        "reason": "cycle_orphan",
                        "orphans": sorted(cycle_orphans, key=repr)}
            # 강제: 겹친 칸은 이 편집 직전(다시 실행이면 직후) 모습으로 통째로.
            for field in conflicts:
                if restore_fields.get(field, MISSING) is MISSING:
                    state.pop(field, None)
                else:
                    state[field] = copy.deepcopy(restore_fields[field])
            if "actions" in conflicts or "action_order" in conflicts:
                _reconcile_action_order(state)

            source.pop()
            if conflicts or merged_lists:
                # 강제로 덮었거나 목록을 합쳐서 되돌렸으면 반대쪽 기록을 **이번에 실제로 일어난
                # 변화**로 새로 만든다. 합친 목록은 그 편집 뒤에 들어온 항목이 섞여 있어서, 원래 기록으로
                # 다시 실행하면 항목이 다른 자리에 끼어 순서가 바뀌었다(실행 순서는 순서가 곧 뜻이다).
                # 원래 기록을 그대로 옮겨 두면 다시 실행이 "그 편집의 옛 결과"를 되살린다 - 예:
                # 실행 순서에 사이클 0을 넣은 편집을 사이클을 지운 뒤 강제로 되돌리고 다시 실행하면,
                # 지워진 사이클 대신 지금의 0번(다른 사이클)이 실행 순서에 들어갔다.
                # 이렇게 하면 되돌리고 다시 실행했을 때 정확히 되돌리기 직전 모습으로 돌아간다.
                # 실제로 바뀐 것이 없으면(겹친 칸이 이미 그 모습이었다) 반대쪽에 남길 것도 없다.
                pre, post = (state, current) if backwards else (current, state)
                exact = diff(pre, post)
                entry = Entry(entry.scope, exact, pre, post, entry.seq) if exact else None
            if entry is not None:
                self._seq += 1
                entry.moved = self._seq
                target.append(entry)
            if len(target) > self.max_entries:
                del target[0]
            return {"status": "ok", "state": state, "forced_fields": sorted(conflicts)}

    def _later_scopes(self, entry, fields):
        later = set()
        for scope, stack in self._undo.items():
            if scope == entry.scope:
                continue
            for other in stack:
                if other.seq > entry.seq and other.fields & fields:
                    later.add(scope)
        return [s for s in SCOPES if s in later]
