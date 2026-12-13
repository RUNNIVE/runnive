# SPDX-FileCopyrightText: 2026 ORNel
# SPDX-License-Identifier: GPL-3.0-only
"""Release adapters contain no secrets and retain both current and legacy bundle formats."""

import hashlib
import json
import os
import zipfile


ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def _read_json(*parts):
    with open(os.path.join(ROOT, *parts), "r", encoding="utf-8") as handle:
        return json.load(handle)


def test_codex_plugin_프로필과_연결id가_명시되어있다():
    manifest = _read_json("integrations", "codex", "ornel", ".codex-plugin", "plugin.json")
    mcp = _read_json("integrations", "codex", "ornel", ".mcp.json")["mcpServers"]["ornel"]
    assert manifest["name"] == "ornel" and manifest["mcpServers"] == "./.mcp.json"
    assert mcp["env"] == {"ORNEL_CONNECTION_ID": "codex", "ORNEL_MCP_PROFILE": "auto"}
    assert "token" not in json.dumps(mcp).lower()


def test_claude_mcpb와_legacy_dxt는_같은_검증가능한_bundle이다():
    current = os.path.join(ROOT, "integrations", "claude", "ornel.mcpb")
    legacy = os.path.join(ROOT, "integrations", "claude", "ornel.dxt")
    with open(current, "rb") as handle:
        current_raw = handle.read()
    with open(legacy, "rb") as handle:
        legacy_raw = handle.read()
    assert hashlib.sha256(current_raw).digest() == hashlib.sha256(legacy_raw).digest()
    with zipfile.ZipFile(current) as bundle:
        names = set(bundle.namelist())
        assert {"manifest.json", "server/index.js"} <= names
        manifest = json.loads(bundle.read("manifest.json"))
    assert manifest["manifest_version"] == "0.3"
    assert manifest["compatibility"]["platforms"] == ["win32"]
    serialized = json.dumps(manifest)
    assert "ORNEL_AGENT_TOKEN" not in serialized and '"token":' not in serialized.lower()


def test_배포명세에_agent모듈과_연결패키지가_포함된다():
    with open(os.path.join(ROOT, "Ornel.spec"), "r", encoding="utf-8") as handle:
        spec = handle.read()
    for module in (
        "backend.agent_authoring", "backend.agent_connections",
        "backend.agent_metrics", "backend.agent_recovery",
        "backend.agent_repair", "backend.agent_run_approvals",
        "backend.app_notifier", "backend.credentials",
        "backend.diagnostics", "backend.failure_package",
        "backend.simple_workflows", "backend.workflow_versions",
        # 최상위 모듈도 빠지면 배포본에서만 import가 터진다.
        "script_format", "variable_expressions",
    ):
        assert repr(module) in spec
    assert "('integrations', 'integrations')" in spec


