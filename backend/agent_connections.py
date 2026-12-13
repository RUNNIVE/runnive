# SPDX-FileCopyrightText: 2026 ORNel
# SPDX-License-Identifier: GPL-3.0-only
"""Detect, configure, and audit local AI-agent connections to Ornel's MCP bridge."""

from __future__ import annotations

import json
import hashlib
import os
import re
import secrets
import shutil
import subprocess
import sys
import tempfile
import threading
import time
from typing import Any, Dict, Optional, Tuple


# 목록·비상 차단·복구가 도는 순서. 시험처럼 _paths를 줄여 끼우면 거기 있는 것만 돈다.
_CLIENT_ORDER = ("codex", "claude_code", "claude", "generic")
_CODEX_BEGIN = "# BEGIN ORNEL MCP"
_CODEX_END = "# END ORNEL MCP"
_BRIDGE_HEARTBEAT_ACTIVE_SECONDS = 95.0
_MAX_RECENT_BRIDGE_CONTRACTS = 8
# 새 연결이 받는 권한. 🖼 화면 보기(capture)는 꺼진 채 시작한다 - AI가 처음 화면을 보려 할 때 앱에서 묻고 켠다(4차 점검 B2).
# 연결 전 화면도 이 값을 보여 준다 - 예전엔 기록이 없어 전부 꺼진 체크로 보였는데 연결하면 6개가 켜져, 화면이 실제와 달랐다
# (2026-11-23 처음 쓰는 사람 시험 17차 a).
DEFAULT_PERMISSIONS = ("read", "author", "run", "record", "usage", "recovery")


def _tokens_match(supplied: Any, expected: Any) -> bool:
    """토큰 두 개가 같은가. **비교 시간이 값에 따라 달라지지 않는다.**

    secrets.compare_digest는 str끼리 비교할 때 **양쪽 다 ASCII여야** 하고, 아니면
    TypeError를 낸다. 토큰은 HTTP 헤더로 들어오므로 아무 글자나 올 수 있다 -
    실측: Authorization에 한글을 넣으면 401이 아니라 **500 Internal Server Error**가
    났다(backend/server.py의 _protect_agent_api에서 그대로 터졌다). 인증 실패는
    깔끔히 거절해야 하는 자리지 서버가 터질 자리가 아니다.

    bytes끼리는 그 제한이 없으므로 UTF-8로 바꿔 비교한다.
    """
    left = str(supplied or "").encode("utf-8", "surrogatepass")
    right = str(expected or "").encode("utf-8", "surrogatepass")
    if not left or not right:
        return False
    return secrets.compare_digest(left, right)


class AgentConnectionError(RuntimeError):
    def __init__(self, code: str, message: str, http_status: int = 400):
        super().__init__(message)
        self.code = code
        self.message = message
        self.http_status = http_status


class AgentConnectionManager:
    def __init__(self, data_dir: str, app_root: str):
        self.data_dir = os.path.abspath(data_dir)
        self.app_root = os.path.abspath(app_root)
        self.registry_path = os.path.join(self.data_dir, "agent_connections.json")
        self._lock = threading.RLock()
        self._bridge_contract_cache: Dict[str, Dict[str, Any]] = {}

    def _command(self) -> tuple[str, list[str]]:
        # AI 앱 설정에 오래 남는 경로라, 스토어 설치본에서는 버전 폴더가 아니라 실행 별칭을 적는다
        # (업데이트하면 버전 폴더가 지워진다). 판단은 app_identity 한 곳에서 한다.
        from app_identity import stable_launch_command
        command, prefix = stable_launch_command(self.app_root)
        return command, [*prefix, "--agent-mcp"]

    @staticmethod
    def _atomic_write(path: str, text: str):
        folder = os.path.dirname(path)
        os.makedirs(folder, exist_ok=True)
        temp_path = None
        try:
            with tempfile.NamedTemporaryFile(
                mode="w", encoding="utf-8", newline="\n", suffix=".tmp",
                prefix="_ornel_connection_", dir=folder, delete=False,
            ) as handle:
                handle.write(text)
                temp_path = handle.name
                # 갈아끼우기(os.replace)만으로는 "옛것 아니면 새것"까지만 보장된다.
                # 내용이 아직 OS 캐시에 있는 채로 이름 바꾸기가 먼저 디스크에 닿으면,
                # 전원이 나갔을 때 이름은 새 파일인데 속은 빈 상태가 남는다 - 이 파일은
                # AI 연결 토큰과 권한이라, 깨지면 _load_unlocked가 예외를 내고 연결 화면
                # 자체가 안 열린다. (backend/credentials.py가 같은 이유로 같은 일을 한다.)
                handle.flush()
                os.fsync(handle.fileno())
            os.replace(temp_path, path)
            temp_path = None
        finally:
            if temp_path:
                try:
                    os.remove(temp_path)
                except OSError:
                    pass

    def _load_unlocked(self) -> Dict[str, Dict[str, Any]]:
        try:
            with open(self.registry_path, "r", encoding="utf-8") as handle:
                payload = json.load(handle)
        except FileNotFoundError:
            return {}
        except (OSError, ValueError) as exc:
            raise AgentConnectionError(
                "connection_registry_read_failed", f"AI 연결 정보를 읽을 수 없습니다: {exc}") from exc
        connections = payload.get("connections", payload) if isinstance(payload, dict) else {}
        return connections if isinstance(connections, dict) else {}

    def _save_unlocked(self, connections: Dict[str, Dict[str, Any]]):
        self._atomic_write(
            self.registry_path,
            json.dumps({"version": 1, "connections": connections},
                       ensure_ascii=False, indent=2, default=str) + "\n",
        )

    @staticmethod
    def _public(record: Dict[str, Any]) -> Dict[str, Any]:
        result = dict(record)
        result.pop("token", None)
        return result

    def _client_ids(self):
        paths = self._paths()
        return [client_id for client_id in _CLIENT_ORDER if client_id in paths]

    def _paths(self) -> Dict[str, Dict[str, str]]:
        home = os.path.expanduser("~")
        appdata = os.environ.get("APPDATA") or os.path.join(home, "AppData", "Roaming")
        return {
            "codex": {
                "label": "Codex",
                "config": os.path.join(home, ".codex", "config.toml"),
                "plugin": os.path.join(self.app_root, "integrations", "codex", "ornel"),
            },
            # Claude Code(터미널판). 사용자 범위 MCP 서버는 ~/.claude.json에 있다(CLAUDE_CONFIG_DIR이면 그 아래).
            # 그 파일은 Claude Code가 늘 고쳐 쓰므로 **직접 쓰지 않고** `claude mcp add/remove`로 맡긴다.
            "claude_code": {
                "label": "Claude Code",
                "config": os.path.join(os.environ.get("CLAUDE_CONFIG_DIR") or home, ".claude.json"),
            },
            "claude": {
                "label": "Claude Desktop",
                "config": os.path.join(appdata, "Claude", "claude_desktop_config.json"),
                "package": os.path.join(self.app_root, "integrations", "claude", "ornel.mcpb"),
                "legacy_package": os.path.join(self.app_root, "integrations", "claude", "ornel.dxt"),
            },
            "generic": {
                "label": "기타 MCP 에이전트",
                "config": os.path.join(self.data_dir, "ornel-mcp.json"),
            },
        }

    def _ensure_record(self, client_id: str) -> Dict[str, Any]:
        paths = self._paths()
        if client_id not in paths:
            raise AgentConnectionError("unsupported_agent", f"지원하지 않는 AI 앱입니다: {client_id}")
        with self._lock:
            connections = self._load_unlocked()
            record = dict(connections.get(client_id) or {})
            if not record:
                record = {
                    "client_id": client_id,
                    "label": paths[client_id]["label"],
                    "token": secrets.token_urlsafe(32),
                    "permissions": list(DEFAULT_PERMISSIONS),   # 🖼 화면 보기는 꺼진 채(위 DEFAULT_PERMISSIONS)
                    "created_at": time.time(),
                    "connected": False,
                    "last_connected_at": None,
                    "last_protocol_version": None,
                    "last_tool_count": None,
                    "last_bridge_fingerprint": None,
                    "last_bridge_profile": None,
                }
                connections[client_id] = record
                self._save_unlocked(connections)
            return record

    def _mcp_entry(self, client_id: str) -> Dict[str, Any]:
        command, args = self._command()
        return {
            "command": command,
            "args": args,
            # 'auto' - 연결 도구가 켜질 때 ⚙️ AI 연결의 도구 범위(기본 핵심)를 읽는다(4차 점검 E1).
            "env": {"ORNEL_CONNECTION_ID": client_id, "ORNEL_MCP_PROFILE": "auto"},
        }

    def configuration(self, client_id: str) -> Dict[str, Any]:
        self._ensure_record(client_id)
        return {"name": "ornel", "mcpServers": {"ornel": self._mcp_entry(client_id)}}

    @staticmethod
    def _active_bridge_contracts(value: Any, now: float) -> list[Dict[str, Any]]:
        active = []
        for item in value if isinstance(value, list) else []:
            if not isinstance(item, dict):
                continue
            try:
                last_seen_at = float(item.get("last_seen_at") or 0)
            except (TypeError, ValueError):
                continue
            if now - last_seen_at <= _BRIDGE_HEARTBEAT_ACTIVE_SECONDS:
                active.append(item)
        return active

    def _current_bridge_fingerprint(self, profile: str) -> Tuple[Optional[str], Optional[str]]:
        """Read the current on-disk bridge contract without trusting imported modules."""
        if getattr(sys, "frozen", False):
            return None, None
        normalized = profile if profile in {"core", "execute", "author", "full"} else "full"
        source_path = os.path.join(self.app_root, "agent_cli.py")
        try:
            with open(source_path, "rb") as handle:
                source_digest = hashlib.sha256(handle.read()).hexdigest()
        except OSError as exc:
            return None, f"agent_cli.py를 읽을 수 없습니다: {exc}"

        cached = self._bridge_contract_cache.get(normalized)
        if cached and cached.get("source_digest") == source_digest:
            return cached.get("fingerprint"), cached.get("error")

        try:
            completed = subprocess.run(
                [sys.executable, source_path, "__bridge-contract-fingerprint", normalized],
                cwd=self.app_root,
                # 표준 입력을 명시한다 - 비우면 부모의 입력 핸들을 물려주려다(DuplicateHandle) 콘솔 없이 뜬 앱·
                # 다른 프로그램이 띄운 앱에서 WinError 6/50으로 실패한다(tests/test_subprocess_stdin.py).
                stdin=subprocess.DEVNULL,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                text=True,
                encoding="utf-8",
                errors="replace",
                timeout=5.0,
                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
                check=False,
            )
            fingerprint = completed.stdout.strip()
            if completed.returncode != 0 or not re.fullmatch(r"[0-9a-f]{64}", fingerprint):
                detail = completed.stderr.strip() or completed.stdout.strip() or "출력 없음"
                raise RuntimeError(detail)
            result = {"source_digest": source_digest, "fingerprint": fingerprint, "error": None}
        except Exception as exc:
            result = {
                "source_digest": source_digest, "fingerprint": None,
                "error": f"최신 MCP 계약 지문을 계산할 수 없습니다: {exc}",
            }
        self._bridge_contract_cache[normalized] = result
        return result.get("fingerprint"), result.get("error")

    def _read_registration(self, client_id: str) -> Tuple[bool, Optional[str]]:
        """AI 앱의 설정 파일을 실제로 읽어서 Ornel 등록이 살아 있는지 확인한다.

        상태 표시와 연결 저장 검증이 같은 판정을 쓰도록 한 곳에 모아둔다."""
        config_path = self._paths()[client_id]["config"]
        try:
            if client_id == "codex" and os.path.isfile(config_path):
                with open(config_path, "r", encoding="utf-8") as handle:
                    text = handle.read()
                return (_CODEX_BEGIN in text and _CODEX_END in text), None
            if client_id in ("claude", "claude_code") and os.path.isfile(config_path):
                with open(config_path, "r", encoding="utf-8") as handle:
                    payload = json.load(handle)
                return "ornel" in ((payload.get("mcpServers") if isinstance(payload, dict) else None) or {}), None
            if client_id == "generic":
                return os.path.isfile(config_path), None
        except Exception as exc:
            return False, str(exc)
        return False, None

    def _status_one(self, client_id: str, record: Optional[Dict[str, Any]]) -> Dict[str, Any]:
        paths = self._paths()[client_id]
        config_path = paths["config"]
        detected = os.path.exists(os.path.dirname(config_path))
        if client_id == "claude_code":
            # 사용자 폴더는 늘 있으므로 폴더로는 알 수 없다 - CLI가 깔려 있거나 ~/.claude가 있어야 깔린 것이다.
            detected = bool(self._claude_code_cli()) or os.path.isdir(
                os.environ.get("CLAUDE_CONFIG_DIR") or os.path.join(os.path.expanduser("~"), ".claude"))
        configured, error = self._read_registration(client_id)
        public = self._public(record or {})
        try:
            last_seen = float(public.get("last_connected_at") or 0) or None
        except (TypeError, ValueError):
            last_seen = None
        # 상태는 세 가지다.
        #  - disconnected : AI 앱 설정에 Ornel 등록이 없다.
        #  - ready        : 등록은 끝났고 AI 앱이 처음 접속하기만 하면 된다.
        #  - available    : 실제로 통신에 성공한 적이 있고 등록도 그대로 살아 있다.
        # available은 "요청이 한동안 없었다"는 이유로 강등되지 않는다. MCP 브리지는 AI가
        # 도구를 부를 때만 잠깐 뜨는 구조라서, 조용한 시간을 연결 끊김으로 읽으면
        # 멀쩡한 연결이 계속 깜빡이는 것처럼 보인다. 등록 해제·연결 키 재발급처럼
        # 실제로 연결을 무효화하는 동작이 last_connected_at을 지운다.
        if not configured:
            state = "disconnected"
        elif last_seen:
            state = "available"
        else:
            state = "ready"
        # 연결을 저장한 기록은 있는데 지금 설정 파일에는 등록이 없다. 조용히 넘기면
        # 사용자는 "Ornel은 저장했다는데 AI 앱에는 안 보인다"는 상황을 진단할 수 없다.
        setup_lost = bool(public.get("configured_at") and not configured and not error)
        # MCP 도구 없이 우회 접근만 들어오는 중인가. 방금 요청은 오는데 heartbeat는
        # 한참 전이면 AI 앱에 Ornel 도구가 안 뜬 것이다(도구가 떠 있으면 브리지가
        # 살아 있고 30초마다 heartbeat가 온다).
        try:
            last_direct = float(public.get("last_direct_at") or 0) or None
        except (TypeError, ValueError):
            last_direct = None
        bypassing_mcp = bool(
            last_direct and time.time() - last_direct < 300.0
            and (not last_seen or last_direct - last_seen > 120.0))
        # 브리지가 **지금** 살아 있는가. state와 나눠서 내는 이유:
        #   state       = "설정이 끝났고 한 번이라도 통했는가"   (시간이 지나도 안 변한다)
        #   bridge_online = "지금 AI 앱이 켜져 있는가"            (30초마다 갱신된다)
        # 둘을 한 값으로 묶었더니 **17시간 전 heartbeat도 초록불**이었다. 브리지는 살아 있는
        # 동안 30초마다 보내므로, 몇 분이 비었으면 그건 조용한 게 아니라 꺼진 것이다.
        bridge_online = bool(
            last_seen and time.time() - last_seen <= _BRIDGE_HEARTBEAT_ACTIVE_SECONDS)
        # 브리지가 살아 있는 것과 AI가 실제로 Ornel을 쓴 것은 다르다. 사용자가 궁금한 것은
        # 후자인데 지금까지 둘이 같은 값으로 보였다.
        last_used_seconds = (time.time() - last_direct) if last_direct else None
        bridge_profile = str(public.get("last_bridge_profile") or "full").strip().lower()
        if bridge_profile not in {"core", "execute", "author", "full"}:
            bridge_profile = "full"
        expected_bridge_fingerprint = None
        bridge_fingerprint_error = None
        stale_bridge = False
        bridge_fingerprint_check_enabled = not getattr(sys, "frozen", False)
        now = time.time()
        recent_contracts = self._active_bridge_contracts(
            public.get("recent_bridge_contracts"), now)
        if not recent_contracts and last_seen and now - last_seen <= _BRIDGE_HEARTBEAT_ACTIVE_SECONDS:
            recent_contracts = [{
                "fingerprint": public.get("last_bridge_fingerprint"),
                "profile": bridge_profile,
                "last_seen_at": last_seen,
            }]
        expected_by_profile = {}
        errors = []
        if recent_contracts and bridge_fingerprint_check_enabled:
            for item in recent_contracts:
                profile = str(item.get("profile") or "full").strip().lower()
                if profile not in {"core", "execute", "author", "full"}:
                    profile = "full"
                if profile not in expected_by_profile:
                    expected_by_profile[profile] = self._current_bridge_fingerprint(profile)
                expected, error = expected_by_profile[profile]
                if error:
                    errors.append(error)
                actual = str(item.get("fingerprint") or "").strip().lower()
                if (not re.fullmatch(r"[0-9a-f]{64}", actual)
                        or not expected
                        or not _tokens_match(actual, expected)):
                    stale_bridge = True
            expected_bridge_fingerprint, _ = expected_by_profile.get(
                bridge_profile, (None, None))
            bridge_fingerprint_error = "; ".join(dict.fromkeys(errors)) or None
        # 브리지가 꺼져 있으면 "낡았으니 AI 앱을 다시 시작하라"는 말은 할 수 없다 -
        # 이미 꺼진 앱을 다시 끄라는 안내가 된다. 낡음 경고는 옛 브리지가 실제로
        # 돌고 있을 때만 사용자가 할 일이 있다.
        if not bridge_online:
            stale_bridge = False
        return {
            "client_id": client_id,
            "label": paths["label"],
            "detected": bool(detected or client_id == "generic"),
            "configured": configured,
            "state": state,
            "setup_lost": setup_lost,
            "bypassing_mcp": bypassing_mcp,
            "stale_bridge": stale_bridge,
            "bridge_fingerprint_check_enabled": bridge_fingerprint_check_enabled,
            "bridge_fingerprint_error": bridge_fingerprint_error,
            "bridge_online": bridge_online,
            # "지금 쓸 수 있는가"는 설정이 됐는가가 아니라 브리지가 살아 있는가다.
            "connected": state == "available" and bridge_online,
            "restart_required": state == "ready",
            "last_seen_seconds": (time.time() - last_seen) if last_seen else None,
            "last_used_seconds": last_used_seconds,
            # 연결을 건 시각. 걸어둔 지 한참인데 한 번도 통신이 없으면 화면이
            # "다시 시작하세요"가 아니라 "확인 안 됨"이라고 말해야 한다.
            "configured_at": public.get("configured_at"),
            "last_connected_at": public.get("last_connected_at"),
            "last_protocol_version": public.get("last_protocol_version"),
            "last_tool_count": public.get("last_tool_count"),
            "last_bridge_fingerprint": public.get("last_bridge_fingerprint"),
            "last_bridge_profile": public.get("last_bridge_profile"),
            "expected_bridge_fingerprint": expected_bridge_fingerprint,
            "active_bridge_contract_count": len(recent_contracts),
            # 기록이 아직 없으면(한 번도 연결·권한 변경을 안 함) 연결할 때 받을 기본 권한을 보여 준다.
            "permissions": list(public.get("permissions") or []) if record else list(DEFAULT_PERMISSIONS),
            "permissions_are_default": not record,
            "config_path": config_path,
            "package_path": paths.get("package") or paths.get("plugin"),
            "error": error,
        }

    def list(self) -> Dict[str, Any]:
        with self._lock:
            connections = self._load_unlocked()
        clients = [
            self._status_one(client_id, connections.get(client_id))
            for client_id in self._client_ids()
        ]
        return {"clients": clients, "count": len(clients)}

    def _install_codex(self, path: str, client_id: str):
        existing = ""
        if os.path.isfile(path):
            with open(path, "r", encoding="utf-8") as handle:
                existing = handle.read()
        # Ornel 표식 구간 밖에 사용자가 직접 적은 ornel 항목이 있으면 건드리지 않는다. `[mcp_servers.ornel]` 표 말고도
        # 점 표기(`mcp_servers.ornel.command = …`)·`[mcp_servers]` 아래 `ornel = {…}`로 적을 수 있다 - 그걸 못 보면
        # 같은 항목을 또 써서 Codex가 설정 파일 전체를 못 읽게 된다(TOML은 같은 열쇠 두 번을 허락하지 않는다).
        outside = re.sub(re.escape(_CODEX_BEGIN) + r".*?" + re.escape(_CODEX_END), "", existing, flags=re.DOTALL)
        if re.search(r"(?m)^\s*(\[\s*mcp_servers\.ornel\s*[\].]|mcp_servers\.ornel\s*[.=]|ornel\s*=\s*\{)", outside):
            raise AgentConnectionError(
                "existing_unmanaged_connection",
                "Codex 설정에 사용자가 만든 RUNNIVE 항목이 이미 있어 자동으로 바꾸지 않았습니다.",
                409,
            )
        pattern = re.compile(
            re.escape(_CODEX_BEGIN) + r".*?" + re.escape(_CODEX_END) + r"\s*",
            re.DOTALL,
        )
        existing = pattern.sub("", existing).rstrip()
        entry = self._mcp_entry(client_id)
        command = json.dumps(entry["command"], ensure_ascii=False)
        args = json.dumps(entry["args"], ensure_ascii=False)
        connection_id = json.dumps(client_id)
        block = (
            f"{_CODEX_BEGIN}\n[mcp_servers.ornel]\ncommand = {command}\nargs = {args}\n"
            f"[mcp_servers.ornel.env]\nORNEL_CONNECTION_ID = {connection_id}\n"
            f"ORNEL_MCP_PROFILE = \"full\"\n{_CODEX_END}\n"
        )
        self._atomic_write(path, (existing + "\n\n" if existing else "") + block)

    @staticmethod
    def _claude_code_cli() -> Optional[str]:
        try:
            from .headless_judge import find_executable
        except Exception:
            return None
        return find_executable("claude_cli")

    def _run_claude_code(self, args) -> Tuple[int, str]:
        exe = self._claude_code_cli()
        if not exe:
            raise AgentConnectionError(
                "claude_code_missing",
                "이 PC에서 Claude Code CLI를 찾지 못했습니다. Claude Code를 설치한 뒤 다시 연결하세요.", 409)
        from .headless_judge import JudgeError, _child_env, _prefix
        try:
            command = _prefix(exe)
        except JudgeError as exc:
            raise AgentConnectionError("claude_code_failed", exc.message, 409) from exc
        try:
            completed = subprocess.run(
                command + list(args), stdin=subprocess.DEVNULL, capture_output=True,
                timeout=60, env=_child_env(),
                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        except (OSError, subprocess.SubprocessError) as exc:
            raise AgentConnectionError(
                "claude_code_failed", f"Claude Code 명령을 실행하지 못했습니다: {exc}", 409) from exc
        text = (completed.stdout + completed.stderr).decode("utf-8", "replace").strip()
        return completed.returncode, text

    def _install_claude_code(self, path: str, client_id: str, *, managed: bool):
        configured, _error = self._read_registration(client_id)
        if configured and not managed:
            raise AgentConnectionError(
                "existing_unmanaged_connection",
                "Claude Code에 사용자가 만든 'ornel' MCP 항목이 이미 있어 자동으로 바꾸지 않았습니다.", 409)
        if configured:
            self._run_claude_code(["mcp", "remove", "--scope", "user", "ornel"])
        entry = self._mcp_entry(client_id)
        env_args = []
        for key, value in entry["env"].items():
            env_args += ["--env", f"{key}={value}"]
        # 이름을 --env보다 먼저 쓴다 - --env는 값을 여러 개 받는 칸이라 뒤의 이름까지 값으로 먹는다.
        code, text = self._run_claude_code(
            ["mcp", "add", "--scope", "user", "ornel", *env_args, "--", entry["command"], *entry["args"]])
        if code != 0:
            raise AgentConnectionError(
                "claude_code_failed", f"Claude Code에 RUNNIVE를 등록하지 못했습니다: {text[-300:]}", 409)

    def _install_claude(self, path: str, client_id: str):
        payload: Dict[str, Any] = {}
        if os.path.isfile(path):
            try:
                with open(path, "r", encoding="utf-8") as handle:
                    payload = json.load(handle)
            except (OSError, ValueError) as exc:
                raise AgentConnectionError(
                    "invalid_agent_config", f"Claude 설정 파일을 읽을 수 없어 수정하지 않았습니다: {exc}", 409) from exc
        if not isinstance(payload, dict):
            raise AgentConnectionError("invalid_agent_config", "Claude 설정 파일이 JSON 객체가 아닙니다.", 409)
        servers = payload.setdefault("mcpServers", {})
        if not isinstance(servers, dict):
            raise AgentConnectionError("invalid_agent_config", "Claude의 mcpServers 설정이 객체가 아닙니다.", 409)
        servers["ornel"] = self._mcp_entry(client_id)
        self._atomic_write(path, json.dumps(payload, ensure_ascii=False, indent=2) + "\n")

    def connect(self, client_id: str) -> Dict[str, Any]:
        with self._lock:
            managed_before = bool((self._load_unlocked().get(client_id) or {}).get("configured_at"))
        record = self._ensure_record(client_id)
        path = self._paths()[client_id]["config"]
        if client_id == "codex":
            self._install_codex(path, client_id)
        elif client_id == "claude_code":
            self._install_claude_code(path, client_id, managed=managed_before)
        elif client_id == "claude":
            self._install_claude(path, client_id)
        else:
            self._atomic_write(
                path,
                json.dumps({"mcpServers": {"ornel": self._mcp_entry(client_id)}},
                           ensure_ascii=False, indent=2) + "\n",
            )
        # 쓴 내용을 다시 읽어 확인한다. 예전에는 저장에 실패해도 "저장했습니다"라고 답해서,
        # AI 앱에 Ornel이 안 보이는 이유를 사용자가 알아낼 방법이 없었다.
        landed, read_error = self._read_registration(client_id)
        if not landed:
            raise AgentConnectionError(
                "connection_not_saved",
                "설정 파일에 연결을 기록했지만 다시 읽었을 때 남아 있지 않습니다. "
                f"AI 앱이 실행 중이면 종료한 뒤 다시 시도해 주세요. (파일: {path}"
                + (f", 오류: {read_error}" if read_error else "") + ")",
                409,
            )
        with self._lock:
            connections = self._load_unlocked()
            current = dict(connections.get(client_id) or record)
            current["configured_at"] = time.time()
            current["connected"] = False
            current["last_connected_at"] = None
            connections[client_id] = current
            self._save_unlocked(connections)
        result = self._status_one(client_id, current)
        result["message"] = "연결 설정을 저장했습니다. AI 앱을 다시 시작하면 연결이 완료됩니다."
        return result

    def disconnect_all(self) -> Dict[str, Any]:
        """모든 연결을 한 번에 끊는다 - 뭔가 이상할 때 사용자가 누를 수 있는 비상 차단.

        설정을 하나씩 열어 연결 해제를 누르게 하지 않는다. 문제가 생겼을 때 필요한 것은
        "지금 당장 전부 멈추는 한 동작"이지, 연결 개수만큼 반복하는 절차가 아니다.
        연결이 안 돼 있던 항목은 조용히 건너뛴다(disconnect가 없는 토큰도 성공으로 처리하므로
        예외가 나지 않는다 - revoked=False로만 표시된다).

        **어떤 예외도 다음 항목을 막지 못한다.** 예전에는 AgentConnectionError만 잡았는데,
        AI 앱의 설정 파일이 깨져 있으면 json.load가 JSONDecodeError를 내고 그것이 그대로
        올라와 **비상 차단 전체가 중단**됐다. 실측: Claude 설정을 깨뜨린 뒤 누르니 codex만
        끊기고 claude·generic 토큰은 살아남았다 - 하필 뭔가 이상할 때 누르는 버튼이다."""
        disconnected = []
        failed = []
        for client_id in self._client_ids():
            try:
                result = self.disconnect(client_id)
            except Exception as exc:
                failed.append({"client_id": client_id, "message": str(exc)})
                continue
            if result.get("revoked"):
                disconnected.append(client_id)
            if result.get("config_cleanup_error"):
                failed.append({"client_id": client_id,
                               "message": result["config_cleanup_error"]})
        return {"disconnected": disconnected, "count": len(disconnected),
                "failed": failed}

    def disconnect(self, client_id: str) -> Dict[str, Any]:
        """연결을 끊는다. **토큰을 먼저 지우고, 그 다음에 설정 파일을 치운다.**

        순서가 중요하다. 실제로 접근을 막는 것은 토큰이고, 설정 파일의 항목은 AI 앱에게
        브리지를 어떻게 켜는지 알려줄 뿐이다.
          - 토큰만 지우고 설정이 남으면: AI 앱이 붙어봐야 401이다. 안전하다.
          - 설정만 지우고 토큰이 남으면: 이미 토큰을 아는 쪽은 계속 API를 부른다.
        예전에는 설정 파일부터 건드렸고, 그 파일이 깨져 있으면 json.load가 예외를 내
        **토큰이 영영 안 지워졌다.** 설정 정리 실패는 결과에 담아 알리되, 차단 자체는
        어떤 경우에도 끝까지 간다."""
        paths = self._paths()
        if client_id not in paths:
            raise AgentConnectionError("unsupported_agent", f"지원하지 않는 AI 앱입니다: {client_id}")
        path = paths[client_id]["config"]

        with self._lock:
            connections = self._load_unlocked()
            record = connections.pop(client_id, None)
            self._save_unlocked(connections)

        cleanup_error = None
        try:
            if client_id == "codex" and os.path.isfile(path):
                with open(path, "r", encoding="utf-8") as handle:
                    text = handle.read()
                pattern = re.compile(
                    re.escape(_CODEX_BEGIN) + r".*?" + re.escape(_CODEX_END) + r"\s*",
                    re.DOTALL,
                )
                self._atomic_write(path, pattern.sub("", text).rstrip() + "\n")
            elif client_id == "claude" and os.path.isfile(path):
                with open(path, "r", encoding="utf-8") as handle:
                    payload = json.load(handle)
                servers = payload.get("mcpServers") if isinstance(payload, dict) else None
                if isinstance(servers, dict):
                    servers.pop("ornel", None)
                    self._atomic_write(
                        path, json.dumps(payload, ensure_ascii=False, indent=2) + "\n")
            elif client_id == "claude_code" and record and record.get("configured_at"):
                # Ornel이 등록한 것만 지운다(사용자가 직접 만든 'ornel'은 기록이 없으니 건드리지 않는다).
                if self._read_registration(client_id)[0]:
                    code, text = self._run_claude_code(["mcp", "remove", "--scope", "user", "ornel"])
                    if code != 0:
                        raise RuntimeError(text[-300:] or f"종료 코드 {code}")
            elif client_id == "generic" and os.path.isfile(path):
                os.remove(path)
        except Exception as exc:
            cleanup_error = (
                f"연결 키는 지웠지만 {paths[client_id]['label']} 설정 파일을 정리하지 "
                f"못했습니다: {exc} (파일: {path})")
            print(f"[Ornel] {cleanup_error}")

        result = self._status_one(client_id, None)
        result["revoked"] = bool(record)
        result["config_cleanup_error"] = cleanup_error
        return result

    def heartbeat(
        self, client_id: str, protocol_version: str, tool_count: int,
        bridge_fingerprint: Optional[str] = None, bridge_profile: str = "full",
    ) -> Dict[str, Any]:
        record = self._ensure_record(client_id)
        with self._lock:
            connections = self._load_unlocked()
            current = dict(connections.get(client_id) or record)
            now = time.time()
            current["connected"] = True
            current["last_connected_at"] = now
            current["last_protocol_version"] = str(protocol_version or "")
            current["last_tool_count"] = max(0, int(tool_count or 0))
            current["last_bridge_fingerprint"] = (
                str(bridge_fingerprint).strip().lower() if bridge_fingerprint else None)
            profile = str(bridge_profile or "full").strip().lower()
            current["last_bridge_profile"] = (
                profile if profile in {"core", "execute", "author", "full"} else "full")
            recent = self._active_bridge_contracts(
                current.get("recent_bridge_contracts"), now)
            fingerprint_key = current["last_bridge_fingerprint"] or ""
            profile_key = current["last_bridge_profile"]
            recent = [
                item for item in recent
                if not (
                    str(item.get("fingerprint") or "") == fingerprint_key
                    and str(item.get("profile") or "full") == profile_key)
            ]
            recent.append({
                "fingerprint": current["last_bridge_fingerprint"],
                "profile": profile_key,
                "last_seen_at": now,
            })
            current["recent_bridge_contracts"] = recent[-_MAX_RECENT_BRIDGE_CONTRACTS:]
            connections[client_id] = current
            self._save_unlocked(connections)
        return self._public(current)

    def token_for(self, client_id: str) -> Optional[str]:
        with self._lock:
            record = self._load_unlocked().get(str(client_id or ""))
        return str(record.get("token")) if isinstance(record, dict) and record.get("token") else None

    def accepts_token(self, token: str) -> bool:
        candidate = str(token or "")
        if not candidate:
            return False
        with self._lock:
            records = self._load_unlocked().values()
        return any(_tokens_match(candidate, item.get("token")) for item in records)

    def connection_for_token(self, token: str) -> Optional[str]:
        candidate = str(token or "")
        if not candidate:
            return None
        with self._lock:
            records = self._load_unlocked()
        for client_id, record in records.items():
            if _tokens_match(candidate, record.get("token")):
                return str(client_id)
        return None

    def permissions_for_token(self, token: str) -> set[str]:
        """이 토큰이 가진 권한. **한 번만 읽는다.**

        예전에는 connection_for_token으로 한 번, 권한을 꺼내려고 또 한 번 읽었다.
        그 사이에 사용자가 권한을 바꾸면 토큰은 옛 스냅샷에서, 권한은 새 스냅샷에서
        나와 둘이 어긋난다."""
        candidate = str(token or "")
        if not candidate:
            return set()
        with self._lock:
            records = self._load_unlocked()
        for record in records.values():
            if _tokens_match(candidate, record.get("token")):
                return {str(value) for value in (record.get("permissions") or [])}
        return set()

    def permissions_for_client(self, client_id: str) -> set[str]:
        with self._lock:
            record = self._load_unlocked().get(client_id) or {}
        return {str(value) for value in (record.get("permissions") or [])}

    def label_for(self, client_id: str) -> str:
        return (self._paths().get(client_id) or {}).get("label") or client_id

    def update_permissions(self, client_id: str, permissions) -> Dict[str, Any]:
        allowed = {"read", "author", "run", "capture", "record", "usage", "recovery"}
        requested = {str(value) for value in (permissions or [])}
        unknown = sorted(requested - allowed)
        if unknown:
            raise AgentConnectionError(
                "invalid_permissions", "지원하지 않는 권한입니다: " + ", ".join(unknown))
        record = self._ensure_record(client_id)
        with self._lock:
            connections = self._load_unlocked()
            current = dict(connections.get(client_id) or record)
            current["permissions"] = sorted(requested)
            current["updated_at"] = time.time()
            connections[client_id] = current
            self._save_unlocked(connections)
        return self._status_one(client_id, current)

    def note_direct_call(self, client_id: str) -> None:
        """AI가 실제로 Ornel을 부른 시각을 기록한다(heartbeat는 빼고).

        이 한 값이 두 가지를 말해준다.
          - heartbeat가 살아 있을 때: 마지막으로 Ornel을 **쓴** 시각.
          - heartbeat가 없거나 한참 전일 때: AI 앱에 Ornel 도구가 안 떠서 **우회 중**이다.
            에이전트는 도구가 안 보여도 포기하지 않고 CLI나 소스코드로 돌아간다. 겉으로는
            그냥 '느린 AI'로 보이지만 실제로는 연결이 안 된 것이다 - 그렇게 18분을 태운
            적이 있다."""
        if client_id in ("local", "", None):
            return
        with self._lock:
            connections = self._load_unlocked()
            record = connections.get(client_id)
            if not record:
                return
            now = time.time()
            # 초 단위로 매번 파일을 쓰지 않는다. 진단에는 분 단위 해상도면 충분하다.
            if now - float(record.get("last_direct_at") or 0) < 30.0:
                return
            record["last_direct_at"] = now
            connections[client_id] = record
            self._save_unlocked(connections)

    def rotate_token(self, client_id: str) -> Dict[str, Any]:
        record = self._ensure_record(client_id)
        with self._lock:
            connections = self._load_unlocked()
            current = dict(connections.get(client_id) or record)
            current["token"] = secrets.token_urlsafe(32)
            current["connected"] = False
            current["last_connected_at"] = None
            current["token_rotated_at"] = time.time()
            connections[client_id] = current
            self._save_unlocked(connections)
        result = self._status_one(client_id, current)
        result["token_rotated"] = True
        return result

    def test(self, client_id: str) -> Dict[str, Any]:
        record = self._ensure_record(client_id)
        status = self._status_one(client_id, record)
        checks = {
            "configuration": bool(status["configured"]),
            "token": bool(record.get("token")),
            # 설정이 끝났는지 보는 점검표다. AI 앱을 꺼둔 채 눌러도 "설정은 됐다"가
            # 맞는 답이므로, 지금 살아 있는지(connected)가 아니라 한 번이라도
            # 통신했는지(state)로 본다. 지금 살아 있는지는 화면 상태줄이 따로 말한다.
            "heartbeat": status.get("state") == "available",
        }
        return {
            "client": status,
            "checks": checks,
            "ready": all(checks.values()),
            "message": self._state_message(status),
        }

    @staticmethod
    def _state_message(status: Dict[str, Any]) -> str:
        if status.get("bypassing_mcp"):
            return ("AI가 RUNNIVE에 접근하고는 있지만 MCP 도구를 쓰지 않고 있습니다. "
                    "AI 앱에서 RUNNIVE 도구가 보이는지 확인하세요 - 도구가 안 보이면 "
                    "AI가 소스코드를 뒤지며 훨씬 느리게 우회합니다.")
        if status.get("setup_lost"):
            return ("연결을 저장한 기록은 있지만 지금 AI 앱 설정 파일에는 RUNNIVE가 없습니다. "
                    "AI 앱을 종료한 뒤 [연결]을 다시 눌러 주세요.")
        if status.get("error"):
            return f"AI 앱 설정 파일을 확인할 수 없습니다: {status['error']}"
        if status.get("stale_bridge"):
            return "AI 앱이 옛 버전의 RUNNIVE 연결로 돌고 있습니다. AI 앱을 다시 시작하세요."
        if status.get("state") == "available":
            if not status.get("bridge_online"):
                return ("전에는 정상으로 통신했지만 지금은 AI 앱과 연결이 끊겨 있습니다. "
                        "AI 앱을 켜면 다시 이어집니다.")
            return "사용 가능합니다. AI 앱과 연결돼 있습니다."
        if status.get("state") == "ready":
            try:
                configured_at = float(status.get("configured_at") or 0)
            except (TypeError, ValueError):
                configured_at = 0
            if configured_at and time.time() - configured_at > 600:
                return ("연결을 걸어둔 지 한참 됐는데 아직 한 번도 통신하지 못했습니다. "
                        "AI 앱에서 RUNNIVE 도구가 보이는지 확인하세요 - 안 보이면 "
                        "AI 앱을 완전히 종료했다가 다시 켜야 합니다.")
            return "등록됐습니다. AI 앱을 다시 시작하면 사용할 수 있습니다."
        return "아직 연결되지 않았습니다. [연결]을 눌러 AI 앱에 RUNNIVE를 등록하세요."

    def diagnostic_summary(self) -> Dict[str, Any]:
        result = self.list()
        result["registry_path"] = self.registry_path
        result["bridge_command"] = self._mcp_entry("generic")
        result["path_lookup"] = {
            "codex_cli": shutil.which("codex"),
            "claude_cli": shutil.which("claude"),
        }
        return result

    def repair(self) -> Dict[str, Any]:
        """Reapply only Ornel-managed connection entries that already exist in the registry."""
        registry_backup = None
        with self._lock:
            try:
                existing = set(self._load_unlocked())
            except AgentConnectionError:
                if os.path.isfile(self.registry_path):
                    registry_backup = (
                        self.registry_path + f".corrupt-{int(time.time())}.bak")
                    os.replace(self.registry_path, registry_backup)
                self._save_unlocked({})
                existing = set()
        repaired = []
        errors = []
        for client_id in self._client_ids():
            status = self._status_one(client_id, None)
            if client_id not in existing and not status.get("configured"):
                continue
            try:
                repaired.append(self.connect(client_id))
            except (AgentConnectionError, OSError, ValueError) as exc:
                errors.append({"client_id": client_id, "message": str(exc)})
        return {
            "status": "ok" if not errors else "partial",
            "repaired": repaired,
            "errors": errors,
            "registry_backup": registry_backup,
            "tokens_revoked": bool(registry_backup),
            "message": (
                "손상된 연결 목록을 보관하고 연결 토큰을 초기화한 뒤 설정을 복구했습니다."
                if registry_backup else
                "RUNNIVE가 관리하는 연결 설정을 다시 저장했습니다."
                if repaired else "복구할 RUNNIVE 연결 설정이 없습니다."
            ),
        }
