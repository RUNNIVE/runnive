# SPDX-FileCopyrightText: 2026 ORNel
# SPDX-License-Identifier: GPL-3.0-only
"""시험용 가짜 Claude Code·Codex CLI. 진짜 CLI가 받는 인자 모양을 검사하고 정해진 답을 낸다.

환경 변수 FAKE_AI_MODE: ok(기본) | cannot | notlogged | garbage | slow
FAKE_AI_ANSWER: 답(JSON 값, 기본 true)
FAKE_AI_LOG: 받은 인자·표준 입력을 적을 파일
"""
import json
import os
import sys
import time

args = sys.argv[1:]
mode = os.environ.get("FAKE_AI_MODE", "ok")
answer = json.loads(os.environ.get("FAKE_AI_ANSWER", "true"))
log_path = os.environ.get("FAKE_AI_LOG")


def log(entry):
    if log_path:
        with open(log_path, "a", encoding="utf-8") as handle:
            handle.write(json.dumps(entry, ensure_ascii=False) + "\n")


if args[:1] == ["--version"]:
    print("9.9.9 (fake)")
    sys.exit(0)
if args[:2] == ["auth", "status"]:
    print(json.dumps({"loggedIn": mode != "notlogged"}))
    sys.exit(0)
if args[:2] == ["login", "status"]:
    if mode == "notlogged":
        print("Not logged in")
        sys.exit(1)
    print("Logged in using ChatGPT")
    sys.exit(0)

stdin = sys.stdin.buffer.read().decode("utf-8")
log({"args": args, "stdin": stdin[:4000], "cwd": os.getcwd(), "files": sorted(os.listdir("."))})
if mode == "slow":
    time.sleep(30)
reply = {"answer": answer, "cannot_decide": mode == "cannot", "reason": "가짜 답"}
if os.environ.get("FAKE_AI_REPLY"):                       # 글만 묻기(말로 만들기): 답 전체를 정해 둔다
    reply = json.loads(os.environ["FAKE_AI_REPLY"])
text_only = os.environ.get("FAKE_AI_TEXT_ONLY") == "1"

if args[:1] == ["-p"]:                                   # Claude Code
    assert "--tools" in args and args[args.index("--tools") + 1] == ""
    assert "--strict-mcp-config" in args and "--no-session-persistence" in args
    assert args[args.index("--setting-sources") + 1] == ""
    message = json.loads(stdin.strip().splitlines()[0])
    kinds = [part["type"] for part in message["message"]["content"]]
    assert kinds == (["text"] if text_only else ["image", "text"]), kinds
    print(json.dumps({"type": "system", "subtype": "init", "tools": ["StructuredOutput"], "mcp_servers": []}))
    if mode == "notlogged":
        print(json.dumps({"type": "result", "is_error": True, "result": "Not logged in · Please run /login"}))
        sys.exit(1)
    if mode == "garbage":
        print(json.dumps({"type": "result", "is_error": False, "result": "음... 아마도요"}))
        sys.exit(0)
    print(json.dumps({"type": "result", "is_error": False, "result": "", "structured_output": reply}))
    sys.exit(0)

if args[:1] == ["exec"]:                                 # Codex
    assert args[args.index("--sandbox") + 1] == "read-only"
    assert "--ignore-user-config" in args and "--ephemeral" in args and args[-1] == "-"
    if text_only:
        assert "-i" not in args and not os.path.exists("screen.png")
    else:
        image = args[args.index("-i") + 1]
        assert os.path.isfile(image)
    schema = json.load(open(args[args.index("--output-schema") + 1], encoding="utf-8"))
    assert schema["additionalProperties"] is False
    out = args[args.index("-o") + 1]
    if mode == "notlogged":
        print("Error: not logged in. Please run codex login", file=sys.stderr)
        sys.exit(1)
    with open(out, "w", encoding="utf-8") as handle:
        handle.write("이건 JSON이 아닙니다" if mode == "garbage" else json.dumps(reply, ensure_ascii=False))
    sys.exit(0)

print("unknown call", args, file=sys.stderr)
sys.exit(2)
