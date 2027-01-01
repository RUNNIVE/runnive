# SPDX-FileCopyrightText: 2026 ORNel
# SPDX-License-Identifier: GPL-3.0-only
"""💼 전체 백업·복원 (3차 점검 A2).

화면은 `saves`만 "기준 폴더"라고 안내했는데, 버전 기록·AI 작업 목록(카탈로그)·예약·복구 방법은 그 위
`%LOCALAPPDATA%\\Ornel`에 있다. `saves`만 옮기면 AI가 "저장된 작업 없음"이라 하고 🕘 버전이 사라졌다.
이 모듈은 데이터 폴더 전체를 zip 하나로 묶고, 다른 PC(또는 다시 설치한 Ornel)에서 풀어 넣는다.

**넣지 않는 것**: 이 PC에 묶였거나 비밀이 든 것(자격증명 - 다른 PC에서는 어차피 못 푼다, AI 연결 토큰,
중앙 관리 기기 열쇠·명령 일지, AI 실행 허락, 이 PC의 라이선스 상태), 브라우저 로그인(앱 안 브라우저와 **관리형 Edge의
쿠키·저장된 비밀번호** - 라운드 11 전에는 관리형 Edge 프로필(`browser_profile`)이 통째로 들어갔다), 지금 쓰는 중이라
베끼면 깨지는 것(지표 DB), 다시 생기는 것(로그·캐시·실행 중 파일·실패 자료·'끝나지 못한 실행'·'지난번 닫힘' 표시 -
다른 PC에서 되살리면 거짓 안내가 뜬다). 원격 알림 설정은 넣되 웹훅 주소·봇 토큰은 비운다.

**복원은 덮어쓰지 않는다.** 이미 있는 파일은 그대로 두고 건너뛴 목록을 돌려준다(안전 기본값: 덮어쓰기는 꺼짐).
다만 **앱 설정과 최근 파일 목록은 합친다**(2026-11-07 사용자 입장 디버깅): 새 PC에서 처음 안내만 닫아도 설정 파일이 먼저
생겨, 그 뒤 되살리면 변수 탭·예약·F9 같은 설정이 **하나도 안 돌아왔다**. 이제 이 PC에서 아직 바꾸지 않은(기본값인) 칸만
백업 값으로 채우고, 이 PC에서 바꾼 칸과 앱 창에서만 바꾸는 칸은 그대로 둔다. 최근 목록은 이 PC 것 뒤에 백업 것을 잇는다.

**혼자 도는 것은 꺼서 넣는다**(보안 점검 M3, 2026-11-05). 남이 준 zip을 새 PC에서 되살리면 매일 정한 창에 글을 치고
Enter를 누르는 예약, 화면을 AI 회사로 보내는 창 없이 묻기, 그 실행 파일 경로, 앱 창에서만 바꾸는 안전 설정이 묻지
않고 켜진 채 들어왔다. 이제 그 파일들은 꺼진 채로 넣고, 무엇을 껐는지 결과에 돌려준다(DISARMED). 읽지 못해 끌 수
없는 파일은 넣지 않는다 - 못 끄면 안 넣는다.
"""
import io
import json
import os
import tempfile
import time
import zipfile
from typing import Any, Dict, List, Optional

FORMAT = "ornel-backup"
VERSION = 1
MANIFEST = "ornel-backup.json"
EXT = ".zip"

EXCLUDE_TOP = frozenset({
    "recording_video",  # 장면·색인·미완성 파일 모두 제외
    "credentials.json", "agent_token", "agent_connections.json", "central_link.json",
    "agent_run_approvals.json", "app_browser_webview", "app_browser_profile",
    "logs", "cache", "runtime", "failures", "agent_metrics.sqlite3", "ornel-startup-failure.txt",
    # 라운드 11: 관리형 Edge 프로필(로그인 쿠키·저장된 비밀번호·그 열쇠 'Local State'), 이 PC의 중앙 관리 자료(2026-12-13에 뺀 기능 - 예전 판이 남긴 central 폴더·central_link.json),
    # 이 PC의 라이선스 상태, 실행 중 표시·지난번 닫힘 표시(다른 PC에서 되살리면 '끝나지 못함' 같은 거짓 안내).
    "browser_profile", "central", "store_license.json", "run_journal.open.json", "run_journal.open_copies.json",
    "session_end_note.json",
    # 🧮 오늘 AI에게 물은 횟수(ai_call_budget) - 이 PC의 오늘 몫이라 새 PC로 가져갈 것이 아니다.
    "ai_call_budget.json",
    # ⏱ 이 PC에서 잰 액션 소요 시간 - PC마다 다르고, 다시 실행하면 생긴다.
    "action_times.json",
})
EXCLUDE_NAMES = frozenset({"_autosave.json", "_autosave_previous.json", "_script_import_tmp.json",
                           "_script_patch_tmp.json"})
NOTIFY_FILE = "saves/notify_config.json"
SCHEDULES_FILE = "prompt_schedules.json"
HEADLESS_JUDGE_FILE = "headless_judge.json"
WEB_SERVERS_FILE = "web_servers.json"
APP_SETTINGS_FILE = "saves/app_settings.json"
RECENT_FILE = "saves/recent_files.json"
# 앱 창에서만 바꾸는 설정 칸과 그 기본값(backend/server.py _DESKTOP_ONLY_APP_SETTINGS·_APP_SETTINGS_DEFAULT와 같아야 한다 -
# tests/test_sec_m3_backup_disarm.py가 지킨다). 되살린 파일의 이 칸들은 기본값으로 돌린다.
DESKTOP_ONLY_DEFAULTS = {
    "agent_write_mode": "approve", "agent_tool_profile": "core", "agent_observe_scope": "front",
    "macro_hotkeys": {}, "schedule_resume": "", "macro_run_defaults": {},
    "ai_calls_per_run": 20, "ai_calls_per_day": 100,
    "local_key_capture": False, "local_key_locked": False,
}
_SETTING_LABELS = {
    "agent_write_mode": "AI가 매크로를 저장·수정할 때(직접 승인으로)", "agent_tool_profile": "AI에게 표시할 도구(핵심으로)",
    "agent_observe_scope": "AI가 보는 화면 범위(맨 앞 창으로)",
    "macro_hotkeys": "매크로 단축키(비움)", "schedule_resume": "로그인 뒤 예약 다시 켜기(끔)",
    "macro_run_defaults": "실행 중 동작의 모든 매크로 기본값(처음 값으로)",
    "ai_calls_per_run": "AI 질문 상한 - 실행 한 번에(기본 20번으로)", "ai_calls_per_day": "AI 질문 상한 - 하루에(기본 100번으로)",
    "local_key_capture": "명령줄 연결 키의 화면 보기(끔)", "local_key_locked": "명령줄 연결 키 잠금 해제",
}
MAX_FILES = 100_000
MAX_TOTAL_BYTES = 4 * 1024 ** 3        # 풀었을 때 4GB까지(압축 폭탄 막기)


class BackupError(Exception):
    def __init__(self, code: str, message: str):
        super().__init__(message)
        self.code = code
        self.message = message


def _excluded(rel: str) -> bool:
    parts = rel.split("/")
    if parts[0].lower() in EXCLUDE_TOP:
        return True
    name = parts[-1]
    return name in EXCLUDE_NAMES or name.endswith(".tmp") or name.startswith(".~")


def _scrub_notify(raw: bytes) -> bytes:
    """원격 알림 설정에서 웹훅 주소·봇 토큰(평문이든 잠근 것이든)을 비운다 - 받는 곳은 다시 넣는다."""
    try:
        data = json.loads(raw.decode("utf-8"))
    except (UnicodeDecodeError, ValueError):
        return b"{}"
    for section, field in (("discord", "webhook_url"), ("telegram", "bot_token")):
        block = data.get(section)
        if isinstance(block, dict):
            block[field] = ""
            block.pop(field + "_protected", None)
            block["enabled"] = False
    return json.dumps(data, ensure_ascii=False, indent=2).encode("utf-8")


def _disarm(rel: str, blob: bytes):
    """되살릴 파일에서 혼자 도는 것을 끈다 → (넣을 내용, 알릴 문장 목록). 끌 게 없으면 내용을 그대로 돌려준다.
    읽지 못하면 ValueError - 부르는 쪽이 그 파일을 넣지 않는다."""
    key = rel.lower()
    if key == NOTIFY_FILE:
        # 남의 웹훅·봇 토큰이 들어오면 실패 알림과 화면 사진이 그 사람에게 간다. 백업을 만들 때도 비우지만,
        # 손으로 만든 zip에는 그대로 들어 있을 수 있다.
        data = json.loads(blob.decode("utf-8-sig"))
        if not isinstance(data, dict):
            raise ValueError("형식이 다릅니다")
        filled = [s for s, f in (("discord", "webhook_url"), ("telegram", "bot_token"))
                  if isinstance(data.get(s), dict) and (data[s].get(f) or data[s].get(f + "_protected"))]
        return _scrub_notify(blob), ([f"🔔 원격 알림의 받는 곳({', '.join(filled)}) - 비웠습니다. 내 주소·토큰을 다시 추가하세요."]
                                     if filled else [])
    if key not in (SCHEDULES_FILE, HEADLESS_JUDGE_FILE, WEB_SERVERS_FILE, APP_SETTINGS_FILE):
        return blob, []
    data = json.loads(blob.decode("utf-8-sig"))
    if not isinstance(data, dict):
        raise ValueError("형식이 다릅니다")
    notes = []
    if key == SCHEDULES_FILE:
        turned_off = 0
        for item in data.get("schedules") or []:
            if isinstance(item, dict) and item.get("enabled", True):
                item["enabled"] = False
                turned_off += 1
        if turned_off:
            notes.append(f"⏰ 예약 프롬프트 {turned_off}개 - 꺼진 채로 가져왔습니다. AI 이어가기 탭에서 대상 창과 전송할 프롬프트를 확인한 뒤 켜기를 누르세요.")
    elif key == HEADLESS_JUDGE_FILE:
        changed = []
        for name, block in data.items():
            if isinstance(block, dict) and (block.get("enabled") or str(block.get("path") or "").strip()):
                block["enabled"] = False
                if "path" in block:
                    block["path"] = ""
                changed.append(name)
        if changed:
            notes.append(f"🤖 창 없이 질문하는 AI 판단({', '.join(changed)}) - 끈 채로 가져오고 실행 파일 경로는 비웠습니다.")
    elif key == WEB_SERVERS_FILE:
        # 서버 목록은 ▶를 눌러야 돈다. 지우지 않고, 명령이 든 항목을 알려 준다.
        with_command = [s for s in data.get("servers") or [] if isinstance(s, dict) and str(s.get("command") or "").strip()]
        if with_command:
            notes.append(f"🌐 켜는 명령이 든 웹 서버 {len(with_command)}개 - ▶ 전에 🌐 브라우저 패널에서 명령을 확인하세요.")
    elif key == APP_SETTINGS_FILE:
        reset = []
        for name, default in DESKTOP_ONLY_DEFAULTS.items():
            if name in data and data[name] != default:
                data[name] = default
                reset.append(_SETTING_LABELS[name])
        if reset:
            notes.append("🛡 앱 창에서만 변경하는 설정을 기본값으로 변경했습니다: " + ", ".join(reset) + ".")
    if not notes:
        return blob, []
    return json.dumps(data, ensure_ascii=False, indent=2).encode("utf-8"), notes


def _merge_into_existing(rel: str, current: bytes, incoming: bytes, app_defaults):
    """이미 있는 파일에 합칠 수 있으면 (합친 내용, 채운 수), 아니면 (None, 0). incoming은 이미 _disarm을 거쳤다."""
    key = rel.lower()
    try:
        if key == APP_SETTINGS_FILE and isinstance(app_defaults, dict):
            cur = json.loads(current.decode("utf-8-sig"))
            inc = json.loads(incoming.decode("utf-8-sig"))
            if not (isinstance(cur, dict) and isinstance(inc, dict)):
                return None, 0
            # 간단 모드를 기본으로 숨기기(#93) 전 백업엔 show_simple_mode 칸이 없다. 서버가 파일을 읽을 때 하는
            # 옮기기(server._load_app_settings)를 여기서도 먼저 한다 - 이 PC 파일엔 이미 False가 적혀 있어서
            # 합친 뒤에는 그 옮기기가 일어나지 않고, 간단 모드인데 간단 모드 버튼이 숨는다.
            if "show_simple_mode" not in inc and inc.get("ui_mode") == "simple":
                inc["show_simple_mode"] = True
            merged, taken = dict(cur), 0
            for name, value in inc.items():
                # 앱 창에서만 바꾸는 칸은 이 PC 값 그대로(되살리기로 켜지면 안 된다 - 보안 점검 M3).
                if name in DESKTOP_ONLY_DEFAULTS or name not in app_defaults:
                    continue
                default = app_defaults[name]
                if merged.get(name, default) == default and value != default:
                    merged[name] = value
                    taken += 1
            if taken:
                return json.dumps(merged, ensure_ascii=False, indent=2).encode("utf-8"), taken
        elif key == RECENT_FILE:
            cur = json.loads(current.decode("utf-8-sig"))
            inc = json.loads(incoming.decode("utf-8-sig"))
            if isinstance(cur, list) and isinstance(inc, list):
                extra = [x for x in inc if isinstance(x, str) and x not in cur]
                if extra:
                    return json.dumps(cur + extra, ensure_ascii=False).encode("utf-8"), len(extra)
    except (UnicodeDecodeError, ValueError):
        pass
    return None, 0


def _write_atomic(dest: str, blob: bytes):
    os.makedirs(os.path.dirname(dest), exist_ok=True)
    fd, tmp = tempfile.mkstemp(prefix=".restore-", suffix=".tmp", dir=os.path.dirname(dest))
    with os.fdopen(fd, "wb") as handle:
        handle.write(blob)
        handle.flush()
        os.fsync(handle.fileno())
    os.replace(tmp, dest)


def _direct_entry(folder, name):
    # A link from saves/ must not turn excluded private storage into a backup source.
    import stat
    try:
        entry = os.lstat(os.path.join(folder, name))
        return (not stat.S_ISLNK(entry.st_mode)
                and not getattr(entry, "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT
                and (stat.S_ISDIR(entry.st_mode) or entry.st_nlink == 1))
    except OSError:
        return False


def _walk(data_dir: str):
    root = os.path.abspath(data_dir)
    for folder, dirs, files in os.walk(root):
        rel_folder = os.path.relpath(folder, root).replace(os.sep, "/")
        rel_folder = "" if rel_folder == "." else rel_folder
        dirs[:] = [d for d in dirs if not _excluded(f"{rel_folder}/{d}".lstrip("/"))
                   and _direct_entry(folder, d)]
        for name in files:
            rel = f"{rel_folder}/{name}".lstrip("/")
            if not _excluded(rel) and _direct_entry(folder, name):
                yield rel, os.path.join(folder, name)


def build(data_dir: str, out_path: str, *, app_label: str = "") -> Dict[str, Any]:
    """데이터 폴더 → zip(out_path). 다 쓴 뒤 한 번에 갈아끼운다(쓰다 만 파일이 백업처럼 남지 않게)."""
    out_path = os.path.abspath(out_path)
    root = os.path.abspath(data_dir)
    if out_path.lower().startswith(root.lower() + os.sep):
        raise BackupError("inside_data_dir", "백업 파일은 RUNNIVE 데이터 폴더 밖에 저장하세요.")
    folder = os.path.dirname(out_path) or "."
    fd, tmp = tempfile.mkstemp(prefix=".ornel-backup-", suffix=".tmp", dir=folder)
    os.close(fd)
    count, total, skipped = 0, 0, []
    try:
        with open(tmp, "wb") as out:
            with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as archive:
                for rel, path in _walk(root):
                    try:
                        if rel == NOTIFY_FILE:
                            with open(path, "rb") as source:
                                archive.writestr(rel, _scrub_notify(source.read()))
                        else:
                            archive.write(path, rel)
                    except OSError as exc:
                        skipped.append({"path": rel, "reason": str(exc)})
                        continue
                    count += 1
                    total += os.path.getsize(path) if os.path.exists(path) else 0
                archive.writestr(MANIFEST, json.dumps({
                    "format": FORMAT, "version": VERSION, "created_at": time.time(), "app": app_label,
                    "files": count, "excluded": sorted(EXCLUDE_TOP - {'recording_video'})}, ensure_ascii=False, indent=1))
            # 디스크에 확정한 뒤에 갈아끼운다 - 아니면 전원이 끊길 때 이름만 백업이고 속은 빈 파일이 남는다.
            out.flush()
            os.fsync(out.fileno())
        os.replace(tmp, out_path)
    except Exception:
        try:
            os.remove(tmp)
        except OSError:
            pass
        raise
    return {"path": out_path, "files": count, "bytes": total, "skipped": skipped[:20]}


def _safe_member(name: str) -> Optional[str]:
    rel = name.replace("\\", "/")
    if not rel or rel.endswith("/") or rel.startswith("/") or ":" in rel.split("/")[0]:
        return None
    parts = [p for p in rel.split("/") if p not in ("", ".")]
    if any(p == ".." for p in parts) or not parts:
        return None
    return "/".join(parts)


def inspect(zip_path: str) -> Dict[str, Any]:
    try:
        archive = zipfile.ZipFile(zip_path)
    except (OSError, zipfile.BadZipFile) as exc:
        raise BackupError("not_backup", f"RUNNIVE 백업 파일이 아닙니다: {exc}")
    with archive:
        try:
            manifest = json.loads(archive.read(MANIFEST).decode("utf-8"))
        except (KeyError, ValueError, UnicodeDecodeError):
            raise BackupError("not_backup", "RUNNIVE 백업 파일이 아닙니다(안내 파일이 없습니다).")
        if manifest.get("format") != FORMAT:
            raise BackupError("not_backup", "RUNNIVE 백업 파일이 아닙니다.")
        if int(manifest.get("version") or 0) > VERSION:
            raise BackupError("newer_backup", "더 새로운 RUNNIVE가 만든 백업입니다. RUNNIVE를 업데이트한 뒤 복원하세요.")
        infos = [i for i in archive.infolist() if i.filename != MANIFEST and not i.is_dir()]
        if len(infos) > MAX_FILES or sum(i.file_size for i in infos) > MAX_TOTAL_BYTES:
            raise BackupError("too_large", "백업이 너무 큽니다(파일 수나 크기가 한도를 넘습니다).")
        return {"manifest": manifest, "files": len(infos)}


def restore(zip_path: str, data_dir: str, app_defaults: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
    """백업을 데이터 폴더에 풀어 넣는다. **이미 있는 파일은 건드리지 않는다** - 같으면 '같음', 다르면 '건너뜀'.
    앱 설정(app_defaults를 주면)과 최근 목록만은 합친다(_merge_into_existing)."""
    info = inspect(zip_path)
    root = os.path.abspath(data_dir)
    restored, same, kept, refused, disarmed, merged = 0, 0, [], [], [], []
    with zipfile.ZipFile(zip_path) as archive:
        for member in archive.infolist():
            if member.filename == MANIFEST or member.is_dir():
                continue
            rel = _safe_member(member.filename)
            if rel is None or _excluded(rel):
                refused.append(member.filename)
                continue
            dest = os.path.abspath(os.path.join(root, *rel.split("/")))
            if not dest.lower().startswith(root.lower() + os.sep):
                refused.append(member.filename)
                continue
            blob = archive.read(member)
            try:
                blob, notes = _disarm(rel, blob)
            except (UnicodeDecodeError, ValueError):
                # 읽지 못해 끌 수 없는 설정은 넣지 않는다 - 켜진 채 들어오는 것보다 없는 편이 낫다.
                refused.append(member.filename)
                continue
            if os.path.exists(dest):
                try:
                    with open(dest, "rb") as handle:
                        current = handle.read()
                except OSError:
                    current = None
                if current == blob:
                    same += 1
                    continue
                combined, _taken = (_merge_into_existing(rel, current, blob, app_defaults)
                                    if current is not None else (None, 0))
                if combined is not None:
                    _write_atomic(dest, combined)
                    merged.append(rel)
                    disarmed.extend(notes)
                    continue
                kept.append(rel)
                continue
            if rel.lower().startswith("saves/") and rel.lower().endswith(".json"):
                from backend.recording_media import library
                library.invalidate(data_dir, dest)
            _write_atomic(dest, blob)
            restored += 1
            disarmed.extend(notes)
    return {"restored": restored, "same": same, "kept_existing": len(kept), "kept_examples": kept[:20], "merged": merged,
            "refused": refused[:20], "disarmed": disarmed, "created_at": info["manifest"].get("created_at")}
