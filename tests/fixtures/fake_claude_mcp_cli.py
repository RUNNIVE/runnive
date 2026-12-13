# SPDX-FileCopyrightText: 2026 ORNel
# SPDX-License-Identifier: GPL-3.0-only
"""시험용 가짜 `claude mcp add/remove`. CLAUDE_CONFIG_DIR/.claude.json의 mcpServers만 고친다.

진짜 CLI처럼 --env는 값을 여러 개 받는다(이름을 --env 뒤에 두면 이름까지 값으로 먹어 실패한다).
"""
import json
import os
import sys

args = sys.argv[1:]
path = os.path.join(os.environ["CLAUDE_CONFIG_DIR"], ".claude.json")
try:
    with open(path, encoding="utf-8") as handle:
        data = json.load(handle)
except (OSError, ValueError):
    data = {"projects": {"keep": "사용자 상태"}}
servers = data.setdefault("mcpServers", {})

if args[:2] == ["mcp", "add"]:
    rest = args[2:]
    sep = rest.index("--")
    head, command = rest[:sep], rest[sep + 1:]
    env, name, i = {}, None, 0
    while i < len(head):
        if head[i] in ("--scope", "-s"):
            i += 2
            continue
        if head[i] in ("--env", "-e"):
            i += 1
            while i < len(head) and not head[i].startswith("-"):
                if "=" not in head[i]:
                    print(f"error: invalid env {head[i]}", file=sys.stderr)
                    sys.exit(1)
                key, value = head[i].split("=", 1)
                env[key] = value
                i += 1
            continue
        name = head[i]
        i += 1
    if not name:
        print("error: missing required argument 'name'", file=sys.stderr)
        sys.exit(1)
    servers[name] = {"type": "stdio", "command": command[0], "args": command[1:], "env": env}
elif args[:2] == ["mcp", "remove"]:
    name = [a for a in args[2:] if not a.startswith("-") and a != "user"][-1]
    if name not in servers:
        print(f"No MCP server found with name: {name}", file=sys.stderr)
        sys.exit(1)
    servers.pop(name)
else:
    sys.exit(2)
with open(path, "w", encoding="utf-8") as handle:
    json.dump(data, handle, ensure_ascii=False)
