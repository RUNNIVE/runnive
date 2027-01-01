# SPDX-FileCopyrightText: 2026 ORNel
# SPDX-License-Identifier: GPL-3.0-only
"""Antigravity의 대화 위치와 실제 steps에서 확인한 protobuf 칸. 글자 검색으로 호출을 만들지 않는다."""

import glob
import os


class AntigravitySource:
    provider = "antigravity"
    label = "Antigravity"
    parser_version = 1

    def roots(self, env=os.environ):
        home = env.get("USERPROFILE") or env.get("HOME")
        base = env.get("GEMINI_HOME") or (os.path.join(home, ".gemini") if home else None)
        if not base and env is os.environ:
            base = os.path.expanduser("~/.gemini")
        return [os.path.join(base, name, "conversations")
                for name in ("antigravity", "antigravity-cli", "antigravity-ide")] if base else []

    def list_files(self, root):
        return [p for ext in ("*.db", "*.pb") for p in glob.glob(os.path.join(glob.escape(root), ext))
                if os.path.isfile(p)]

    # JSONL 줄에서는 찾지 않는다.
    @staticmethod
    def prefilter(line):
        return False

    @staticmethod
    def candidates(*args, **kwargs):
        return iter(())


def _number(data, i):
    value = 0
    for shift in range(0, 70, 7):
        b = data[i]
        i += 1
        value |= (b & 127) << shift
        if b < 128:
            return value, i
    raise ValueError


def fields(data):
    """번호 → 값 목록. 길이가 맞지 않으면 앞부분만 믿지 않는다."""
    if not isinstance(data, bytes):
        return {}
    result = {}
    i = 0
    try:
        while i < len(data):
            tag, i = _number(data, i)
            key, wire = divmod(tag, 8)
            if not key:
                return {}
            if wire == 0:
                value, i = _number(data, i)
            else:
                if wire == 2:
                    size, i = _number(data, i)
                else:
                    size = {1: 8, 5: 4}[wire]
                if size > len(data) - i:
                    return {}
                value = data[i:i + size]
                i += size
            result.setdefault(key, []).append(value)
    except (ValueError, KeyError, IndexError):
        return {}
    return result


def one(group, key):
    values = group.get(key, ())
    return values[0] if len(values) == 1 else None


def string(data):
    if isinstance(data, bytes):
        try:
            return data.decode()
        except UnicodeError:
            pass
    return None


def metadata(row):
    # 실측한 DB에서는 별도 metadata 열과 step_payload의 5번이 같았다.
    return fields(row.get("metadata") or one(fields(row.get("step_payload")), 5))


WRITES = {"write_file", "edit_file", "write_to_file", "replace_file_content", "multi_replace_file_content"}
READS = {"read_file", "view_file", "grep_search", "list_dir", "find_by_name", "search_web", "read_url_content"}
TOOL_STEPS = {5, 7, 8, 9, 21, 33, 127, 132, 138}


def work(row):
    call = fields(one(metadata(row), 4))
    name = string(one(call, 2))
    return name in WRITES or name == "run_command"
