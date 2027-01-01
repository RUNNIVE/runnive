# SPDX-FileCopyrightText: 2026 ORNel
# SPDX-License-Identifier: GPL-3.0-only
"""Antigravity steps → IR. idx가 순서다. 호출 ID는 한 DB 안에서도 재사용된다."""

from collections import defaultdict, deque
import json
import os
import re

from .. import page_script
from ..antigravity import READS, TOOL_STEPS, WRITES, fields, metadata, one, string
from .model import settle


def _time(meta, key):
    stamp = fields(one(meta, key))
    sec, nano = one(stamp, 1), one(stamp, 2) or 0
    if isinstance(sec, int) and isinstance(nano, int) and 0 < sec < 253402300800 and nano < 10**9:
        return sec + nano / 1e9


def _files(name, args):
    path = args.get("TargetFile" if name not in ("write_file", "edit_file") else "Path")
    if not isinstance(path, str) or not path or args.get("Append"):
        return []
    if name in ("write_to_file", "write_file"):
        text = args.get("Content" if name == "write_file" else "CodeContent")
        return [{"op": "write", "path": path, "content": text}] if isinstance(text, str) else []
    chunks = args.get("ReplacementChunks") if name == "multi_replace_file_content" else args.get("Edits", [args])
    if not isinstance(chunks, list) or not chunks:
        return []
    edits = []
    for chunk in chunks:
        if not isinstance(chunk, dict):
            return []
        old, new = (("Target", "Replacement") if name == "edit_file" else ("TargetContent", "ReplacementContent"))
        multiple = chunk.get("AllowMultiple", False)
        if not isinstance(chunk.get(old), str) or not chunk[old] or not isinstance(chunk.get(new), str) \
                or not isinstance(multiple, bool):
            return []
        # 줄 범위를 무시한 전체 바꾸기는 원본과 다를 수 있다.
        if multiple and ("StartLine" in chunk or "EndLine" in chunk):
            return []
        edits.append({"old": chunk[old], "new": chunk[new], "all": multiple})
    return [{"op": "edit", "path": path, "edits": edits}]


# Antigravity가 무엇을 했는지 남기지 않은 실행 기록(종류 132, 인자 칸이 빔 - 2026-12-15 실측 1만 5천여 건).
# 그 일을 다시 할 수 없을 때 화면에 보일 이유. 도구 이름만 남아 있다.
# Antigravity가 스스로 일을 정리한 도구 - 재생할 동작이 아니다. 내용이 없어도 이름만으로 안다.
PLANNING = {"update_focus": "AI가 지금 하는 일을 입력해 둔 것이라 재생할 동작이 아닙니다.",
            "update_steps": "AI가 할 일 목록을 적은 것이라 재생할 동작이 아닙니다.",
            "read_board": "AI가 할 일 판을 읽은 것이라 재생할 동작이 아닙니다.",
            "ask_question": "AI가 사용자에게 질문한 것이라 재생할 동작이 아닙니다.",
            "send_message": "AI가 사용자·다른 AI에게 말을 건 것이라 재생할 동작이 아닙니다."}
LOST_REASON = "Antigravity가 이 동작의 내용을 기록에 저장하지 않아 다시 할 수 없습니다."


def _from_result(row):
    """인자 칸이 빈 명령 실행에서 명령 글과 작업 폴더를 결과 칸(140.2.3.10.3)에서 읽는다.
    실측: 인자와 결과가 둘 다 있는 4,525건에서 명령 글이 모두 같았고, 폴더는 인자에 있으면 늘 같았다."""
    base = fields(row.get("step_payload"))
    for key in (140, 2, 3, 10, 3):
        base = fields(one(base, key))
    command, cwd = string(one(base, 1)), string(one(base, 2))
    return (command or None), (cwd or None)


def _went_background(row) -> bool:
    """기다리다 뒤로 넘긴 명령인가. 실측(2026-12-15): 뒤로 넘긴 명령은 실행 기록 148.1에 '<대화>/task-N' 작업 번호가 있고
    (544건), 나중의 manage_task가 같은 번호로 상태를 보거나 끈다. 서버처럼 스스로 끝나지 않는 명령이 여기에 든다."""
    task = string(one(fields(one(fields(row.get("step_payload")), 148)), 1))
    return bool(task and "/task-" in task)


def _command_result(row, command):
    """실행 결과의 명령과 요청이 일치할 때만 셸 이름과 종료 값을 읽는다."""
    payload = fields(row.get("step_payload"))
    if row.get("step_type") == 21:
        result = fields(one(payload, 28))
    else:
        result = payload
        for key in (140, 2, 6, 2):
            result = fields(one(result, key))
    if one(result, 28):
        result = fields(one(result, 28))
    if one(result, 5) is not None:
        shell, text, code = one(result, 5), one(result, 6), one(result, 1)
    else:
        shell, text, code = one(result, 31), one(result, 23), one(result, 6)
    if not command or string(text) != command:
        return "?", None
    name = (string(shell) or "").lower().removesuffix(".exe")
    # 추측: 두 결과 모양에서 각각 1번·6번의 정수가 명령 종료 값이다.
    return name if name in ("powershell", "pwsh", "bash", "cmd") else "?", code if type(code) is int else None


def _outcome(row, exit_code=None):
    status = row.get("status")
    error = row.get("error_details")
    # permissions가 채워진 완료 기록도 있다. 권한 칸 유무나 명령 출력으로 거절을 짐작하지 않는다.
    if status in ("denied", "declined") or (isinstance(error, bytes) and
            re.search(rb"user (?:explicitly )?(?:denied|rejected|declined)\b", error, re.I)):
        return "error", "denied"
    # 추측: 17번은 오류 행이다. 도구 호출이 함께 있는 경우만 이곳에 온다.
    if status == 7 or error or row.get("step_type") == 17:
        return "error", "error"
    if status == 6:
        # 추측: 취소 표식이 있는 일부와 같은 상태다. 누가 거절했는지는 알 수 없다.
        return "error", "interrupted"
    if status == 3:
        if exit_code:
            return "error", "error"
        return "ok", "ok"
    # 5에는 결과 본문이 사라진 행이 많다. 성공으로 간주하지 않는다.
    return "unknown", "unknown"


class AntigravityAdapter:
    provider = "antigravity"
    version = 4          # 4: 뒤로 넘긴 명령(작업 번호 있음)은 기다리지 않음
    #                    3: 셸 모름은 PowerShell로, 할 일 정리·상태 보기는 재생 불필요, schedule은 기다리기
    #                    2: 인자가 빈 실행 기록에서 명령을 결과 칸으로 되살림, 읽기는 '필요 없음', 나머지는 한계로

    def __init__(self, ir, identity=None):
        self.ir = ir
        self.turn_id = "start"
        self.proposals = defaultdict(deque)
        self.used = set()

    def _id(self, native, idx):
        if not native or native in self.used:
            native = f"step@{idx}"
            while native in self.used:
                native += "_"
        self.used.add(native)
        return native

    def feed(self, row, path, start, end):
        idx, kind = row.get("idx", start), row.get("step_type")
        meta = metadata(row)
        at = _time(meta, 1)
        if kind == 14:
            self.turn_id = f"turn@{idx}"
            request = fields(one(fields(row.get("step_payload")), 19))
            self.ir.turn(self.turn_id, at)["request"] = string(one(request, 2)) or ""
            return
        if kind == 15:
            # 20.7은 제안 목록이다. 실행 행과 하나씩 짝지어야 한다. 본문·생각은 읽지 않는다.
            message = fields(one(fields(row.get("step_payload")), 20))
            for i, blob in enumerate(message.get(7, ())):
                call = fields(blob)
                native = string(one(call, 1))
                self.proposals[native].append((f"{idx}.{i}", string(one(call, 2)), self.turn_id))
            return
        blob = one(meta, 4)
        if blob is None and kind not in TOOL_STEPS:
            return
        call = fields(blob)
        raw_id, name = string(one(call, 1)), string(one(call, 2))
        if raw_id and self.proposals.get(raw_id):
            self.proposals[raw_id].popleft()
        native = self._id(raw_id, idx)
        try:
            args = json.loads(one(call, 3))
        except (ValueError, TypeError, RecursionError):
            args = None
        if name in PLANNING:
            self.ir.skip(native, name, PLANNING[name], "skip", self.turn_id)
            return
        if name == "manage_task" and (not isinstance(args, dict) or args.get("Action") in ("status", "list")):
            # 뒤에서 돌린 명령의 상태 보기. 내용이 빈 기록도 실측 98%가 status였다.
            self.ir.skip(native, name, "AI가 뒤에서 실행한 명령의 상태를 본 것이라 재생할 동작이 아닙니다.", "skip", self.turn_id)
            return
        if name == "webview_browser" and isinstance(args, dict) and page_script.reads_only(args.get("script")):
            self.ir.skip(native, name, "페이지를 읽기만 한 코드라 재생할 필요가 없습니다.", "skip", self.turn_id)
            return
        if name == "schedule":
            seconds = args.get("DurationSeconds") if isinstance(args, dict) else None
            if isinstance(args, dict) and not args.get("TimerCondition") and isinstance(seconds, (int, float)) \
                    and not isinstance(seconds, bool) and seconds >= 0:
                # AI가 정한 시간만큼 쉬었다가 이어 간 것. 함께 적은 글(Prompt)은 AI 자신에게 남긴 말이다.
                ev = self.ir.add(native_id=native, turn_id=self.turn_id, cls="control", kind="wait", at=at,
                                 tool=name, seconds=float(seconds), surface="other", op="control", step_idx=idx,
                                 step_type=kind)
                settle(ev, "ok", _time(meta, 8), "item", None)
            else:
                self.ir.skip(native, name, "AI가 조건을 걸고 대기한 것입니다. 대기한 시간은 기록에 없어 재생에서는 "
                             "대기하지 않습니다.", "skip", self.turn_id)
            return
        if name and not isinstance(args, dict) and kind == 132:
            # 인자가 없는 실행 기록: 되살릴 수 있는 것만 되살리고, 나머지는 Antigravity의 한계라고 남긴다.
            command, cwd = _from_result(row) if name == "run_command" else (None, None)
            if command:
                args = {"CommandLine": command, **({"Cwd": cwd} if cwd else {})}
            elif name in READS:
                self.ir.skip(native, name, "읽기만 한 동작이라 재생할 필요가 없습니다.", "skip", self.turn_id)
                return
            else:
                self.ir.skip(native, name, LOST_REASON, "impossible", self.turn_id)
                return
        if not name or not isinstance(args, dict):
            self.ir.unreadable(native, name or "?", self.turn_id)
            return
        if name == "run_command" and not isinstance(args.get("Cwd"), str):
            cwd = _from_result(row)[1]
            if cwd:
                args = dict(args, Cwd=cwd)
        body = {}
        if name == "run_command":
            group, surface, op = "shell", "shell", "script"
            command = args.get("CommandLine") if isinstance(args.get("CommandLine"), str) else None
            shell, code = _command_result(row, command)
            if shell == "?" and os.name == "nt":
                # 추정: 이 PC 실측(2026-12-15)에서 셸이 적힌 명령 1,504개가 모두 powershell이었고 다른 셸은 0개였다.
                # 셸이 빠진 명령 1만 5천여 개 중 5,615개에도 PowerShell 문법이 있다. 윈도우판 Antigravity는 PowerShell로 돌린다.
                shell = "powershell"
                body["shell_guessed"] = True
            body.update(shell=shell, command=command, exit_code=code,
                        background=True if args.get("IsDaemon") is True or _went_background(row) else None)
            # WaitMsBeforeAsync와 NotificationTimeoutSeconds는 명령의 제한 시간이 아니다.
        elif name in WRITES:
            group, surface, op = "file", "file", "act"
            body["files"] = _files(name, args)
        elif name in READS:
            group = "web" if name in ("search_web", "read_url_content") else "file"
            surface, op = ("other" if group == "web" else "file"), "observe"
        else:
            group, surface, op = "other_tool", "other", "control"
        summary = args.get("toolSummary")
        if not (isinstance(summary, str) and summary.strip()):
            # 하위 AI·그림 만들기는 요약 대신 맡긴 글(Prompt)이 있다 - 다시 시킬 때 그 글이 할 일이다.
            asks = [args.get("Prompt")] + [s.get("Prompt") for s in (args.get("Subagents") or []) if isinstance(s, dict)]
            asks = [" ".join(a.split()) for a in asks if isinstance(a, str) and a.strip()]
            summary = ("맡긴 일: " + " / ".join(a[:300] for a in asks)) if asks else None
        ev = self.ir.add(native_id=native, turn_id=self.turn_id, cls="context", kind=group, at=at,
                         tool=name, surface=surface, op=op, readonly=name in READS,
                         # AI가 호출마다 적은 한 줄 요약(실측 2만여 건, 대부분 60자 안). 다시 시킬 글의 초안에 쓴다.
                         description=" ".join(summary.split())[:700] if isinstance(summary, str) and summary.strip() else None,
                         cwd=args.get("Cwd") if isinstance(args.get("Cwd"), str) else None,
                         step_idx=idx, step_type=kind, source_status=row.get("status"), **body)
        outcome, status = _outcome(row, body.get("exit_code"))
        settle(ev, outcome, _time(meta, 8), "item", status)

    def finish(self):
        for native, pending in self.proposals.items():
            for idx, name, turn in pending:
                key = self._id(native, idx)
                if not name:
                    self.ir.unreadable(key, "?", turn)
                else:
                    self.ir.skip(key, name, "호출 요청만 있고 실행 결과가 없습니다.", "reask", turn)
        self.proposals.clear()
