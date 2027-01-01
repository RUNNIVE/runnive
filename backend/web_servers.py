# SPDX-FileCopyrightText: 2026 ORNel
# SPDX-License-Identifier: GPL-3.0-only
"""🌐 브라우저 패널의 서버 목록 - 사용자가 적어 둔 웹 서버를 켜고 끈다.

Claude Code의 미리보기 서버 목록과 같은 생각이다. 항목 하나는:
  - 이름, 주소(예: http://localhost:3000)
  - (선택) 켜는 명령(예: `npm run dev`)과 작업 폴더

▶를 누르면 명령이 있으면 그 명령을 실행하고 **주소가 응답할 때까지** 기다린 뒤 "켜짐"이 된다.
명령이 없으면(이미 떠 있는 서버·그냥 웹사이트) 바로 연다. ■는 명령으로 켠 프로세스를 그 자식까지
통째로 끈다(npm은 node를 또 띄우므로 부모만 끄면 서버가 남는다).

목록은 사람이 Ornel 화면에서만 고친다(server.py가 _not_desktop_window로 막는다) - 명령을 실행하는
기능이라, 연결된 AI가 목록에 명령을 넣고 스스로 켜는 길을 열어 두면 안 된다.
"""

import json
import os
import re
import subprocess
import tempfile
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
import uuid
from collections import deque

from .diagnostics import decode_console_output

LOG_LINES = 200
_SERVER_ID_RE = re.compile(r"[A-Za-z0-9_-]{1,40}")
START_TIMEOUT_SECONDS = 90.0


class WebServerError(ValueError):
    def __init__(self, code, message):
        super().__init__(message)
        self.code = code
        self.message = message


def _url_ok(url):
    """서버가 응답하는가. 어떤 HTTP 상태든(404·500 포함) 응답만 하면 떠 있는 것이다."""
    try:
        with urllib.request.urlopen(urllib.request.Request(url, method="GET"), timeout=1.5):
            return True
    except urllib.error.HTTPError:
        return True
    except Exception:
        return False


def _normalize_url(raw):
    url = str(raw or "").strip()
    if not url:
        raise WebServerError("bad_url", "주소를 입력해 주세요. 예: http://localhost:3000")
    if url.isdigit():
        url = f"http://localhost:{url}"
    elif "://" not in url:
        url = "http://" + url
    parsed = urllib.parse.urlsplit(url)
    if parsed.scheme not in ("http", "https") or not parsed.hostname:
        raise WebServerError("bad_url", "주소는 http:// 또는 https://로 시작해야 합니다.")
    return url


class WebServerManager:
    def __init__(self, path, popen=None, url_check=None, killer=None):
        self.path = os.path.abspath(path)
        self._popen = popen or subprocess.Popen
        self._url_ok = url_check or _url_ok
        self._kill_tree = killer or self._taskkill
        self._lock = threading.RLock()
        self.notice = ""  # 목록 파일이 손상됐을 때 화면에 알릴 글
        self._runs = {}   # id -> {"proc", "state", "log", "error", "started_at"}

    # ── 목록 저장 ────────────────────────────────────────────────────────
    def _load(self):
        try:
            with open(self.path, encoding="utf-8") as f:
                data = json.load(f)
        except FileNotFoundError:
            return []
        except OSError:
            return []
        except ValueError:
            # 깨진 파일 - 그대로 두면 새 서버를 추가하는 순간 옛 목록을 덮어쓴다. 이름을 바꿔 남긴다.
            kept = f"{self.path}.{time.strftime('%Y%m%d_%H%M%S')}.broken"
            try:
                os.replace(self.path, kept)
                self.notice = f"서버 목록 파일이 손상되어 읽지 못했습니다. 손상된 파일은 {kept}에 보관했습니다."
            except OSError as exc:
                raise WebServerError("list_broken", f"서버 목록 파일이 손상되어 읽지 못했습니다: {self.path}") from exc
            return []
        items = data.get("servers") if isinstance(data, dict) else None
        # id는 화면의 단추에 들어간다 - 밖에서 이 파일을 고쳐 이상한 글자를 넣은 항목은 버린다(2026-12-01 보안 검토).
        return [s for s in (items or []) if isinstance(s, dict) and _SERVER_ID_RE.fullmatch(str(s.get("id") or ""))]

    def _save(self, servers):
        folder = os.path.dirname(self.path)
        os.makedirs(folder, exist_ok=True)
        fd, tmp = tempfile.mkstemp(prefix="_web_servers_", suffix=".tmp", dir=folder)
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as f:
                json.dump({"version": 1, "servers": servers}, f, ensure_ascii=False, indent=2)
                f.flush()
                os.fsync(f.fileno())
            os.replace(tmp, self.path)
        finally:
            if os.path.exists(tmp):
                os.remove(tmp)

    def _public(self, item):
        run = self._runs.get(item["id"]) or {}
        proc = run.get("proc")
        state = run.get("state") or ("site" if not item.get("command") else "stopped")
        if proc is not None and proc.poll() is not None and state in ("starting", "running"):
            run["state"] = state = "error"
            run["error"] = run.get("error") or f"서버가 종료됐습니다(종료 코드 {proc.returncode})."
        return {**item, "state": state, "error": run.get("error", ""),
                "log": list(run.get("log") or [])[-40:]}

    def list(self):
        with self._lock:
            return [self._public(s) for s in self._load()]

    def save(self, entry):
        name = str(entry.get("name") or "").strip()
        if not name:
            raise WebServerError("bad_name", "이름을 입력해 주세요.")
        url = _normalize_url(entry.get("url"))
        command = str(entry.get("command") or "").strip()
        cwd = str(entry.get("cwd") or "").strip()
        if cwd and not os.path.isdir(cwd):
            raise WebServerError("bad_cwd", f"작업 폴더를 찾을 수 없습니다: {cwd}")
        with self._lock:
            servers = self._load()
            sid = entry.get("id") or uuid.uuid4().hex[:12]
            if not _SERVER_ID_RE.fullmatch(str(sid)):
                raise WebServerError("bad_id", "서버 항목의 id가 올바르지 않습니다.")
            existing = next((s for s in servers if s["id"] == sid), None)
            if existing is not None and self._is_live(sid):
                raise WebServerError("running", "켜져 있는 서버는 끈 다음 수정해 주세요.")
            item = {"id": sid, "name": name[:60], "url": url, "command": command, "cwd": cwd}
            if existing is None:
                servers.append(item)
            else:
                servers[servers.index(existing)] = item
            self._save(servers)
            self._runs.pop(sid, None)           # 고치기 전 설정의 '실패'와 오류 글이 남지 않게(켜진 것은 위에서 거절했다)
            return self._public(item)

    def delete(self, sid):
        with self._lock:
            if self._is_live(sid):
                self.stop(sid)
            servers = [s for s in self._load() if s["id"] != sid]
            self._save(servers)
            self._runs.pop(sid, None)

    # ── 켜고 끄기 ────────────────────────────────────────────────────────
    def _is_live(self, sid):
        run = self._runs.get(sid) or {}
        proc = run.get("proc")
        return proc is not None and proc.poll() is None

    def _get(self, sid):
        item = next((s for s in self._load() if s["id"] == sid), None)
        if item is None:
            raise WebServerError("not_found", "서버를 찾을 수 없습니다.")
        return item

    def start(self, sid):
        """켠다(명령이 있으면). 바로 돌아오고, 주소가 응답하면 상태가 running이 된다."""
        with self._lock:
            item = self._get(sid)
            if not item.get("command"):
                return self._public(item)          # 그냥 웹사이트 - 열기만 하면 된다
            if self._is_live(sid):
                return self._public(item)
            if self._url_ok(item["url"]):
                # 이미 누군가(다른 터미널 등) 같은 주소로 서버를 띄워 둔 상태다. 또 켜면 포트가
                # 겹쳐 새 프로세스가 바로 죽고 "꺼졌습니다"만 보게 된다.
                self._runs[sid] = {"proc": None, "state": "running", "log": deque(maxlen=LOG_LINES),
                                   "error": "", "external": True}
                return self._public(item)
            log = deque(maxlen=LOG_LINES)
            try:
                proc = self._popen(
                    item["command"], shell=True, cwd=item.get("cwd") or None,
                    # 바이트로 받아 줄마다 'UTF-8 먼저, 안 되면 이 PC 코드 페이지(cp949)'로 푼다. UTF-8로 못 박으면
                    # 한글 Windows 기본 출력(cmd·옛 도구·PYTHONIOENCODING 없는 파이썬)의 한글이 기록에서 깨진다.
                    stdout=subprocess.PIPE, stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL,
                    creationflags=0x08000000 | 0x00000200)   # CREATE_NO_WINDOW | NEW_PROCESS_GROUP
            except OSError as exc:
                raise WebServerError("start_failed", f"명령을 실행하지 못했습니다: {exc}") from exc
            run = {"proc": proc, "state": "starting", "log": log, "error": "", "started_at": time.time()}
            self._runs[sid] = run
        threading.Thread(target=self._pump, args=(proc, log), daemon=True).start()
        threading.Thread(target=self._wait_ready, args=(sid, run, item["url"]), daemon=True).start()
        return self.list_one(sid)

    def list_one(self, sid):
        with self._lock:
            return self._public(self._get(sid))

    @staticmethod
    def _pump(proc, log):
        try:
            for line in proc.stdout:
                log.append(decode_console_output(line).rstrip("\r\n")[:500])
        except Exception:
            pass

    def _wait_ready(self, sid, run, url):
        deadline = time.monotonic() + START_TIMEOUT_SECONDS
        while time.monotonic() < deadline:
            proc = run["proc"]
            if proc.poll() is not None:
                with self._lock:
                    run["state"] = "error"
                    run["error"] = f"서버가 켜지다 꺼졌습니다(종료 코드 {proc.returncode}). 아래 기록을 보세요."
                return
            if self._url_ok(url):
                with self._lock:
                    if run["state"] == "starting":
                        run["state"] = "running"
                return
            time.sleep(0.5)
        with self._lock:
            if run["state"] == "starting":
                run["state"] = "error"
                run["error"] = f"{int(START_TIMEOUT_SECONDS)}초 동안 {url}이(가) 응답하지 않았습니다. 주소·명령을 확인하세요."

    @staticmethod
    def _taskkill(pid):
        # stdin도 막는다: 콘솔 없이 뜬 Ornel(창 프로그램)은 물려줄 입력 통로가 없어 WinError 6으로 죽는다.
        subprocess.run(["taskkill", "/PID", str(pid), "/T", "/F"], stdin=subprocess.DEVNULL,
                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, creationflags=0x08000000)

    def stop(self, sid):
        with self._lock:
            run = self._runs.get(sid)
            if not run:
                return self.list_one(sid)
            proc = run.get("proc")
            if run.get("external"):
                # 우리가 켠 게 아니다 - 남의 서버를 끄지 않는다.
                self._runs.pop(sid, None)
                return self.list_one(sid)
            run["state"] = "stopped"
        if proc is not None and proc.poll() is None:
            self._kill_tree(proc.pid)
            try:
                proc.wait(timeout=5)
            except Exception:
                pass
        return self.list_one(sid)

    def shutdown(self):
        with self._lock:
            ids = [sid for sid in self._runs if self._is_live(sid)]
        for sid in ids:
            try:
                self.stop(sid)
            except Exception:
                pass
