# SPDX-FileCopyrightText: 2026 ORNel
# SPDX-License-Identifier: GPL-3.0-only
"""🔄 AI 앱 다시 시작(2026-11-25, 사용자 제보: "껐다 켜도 연결이 적용이 안 된다").

Claude Desktop은 창의 X를 눌러도 꺼지지 않고 알림 영역(트레이)에 남는다. 그래서 연결한 뒤 "다시 시작하세요"를
따라 창을 닫았다 열어도 같은 프로그램이 그대로라 새 연결 설정을 읽지 않는다(실측: 15:55에 켜진 Claude가
16:09 연결 뒤에도 그대로였다). 사용자가 트레이에서 '끝내기'를 찾아야 했다.
Codex 앱(스토어판 OpenAI.Codex, 본체 ChatGPT.exe)도 같은 구조다 - 앱 안의 codex.exe가 시작할 때 한 번만
~/.codex/config.toml을 읽는다(2026-11-25 이 PC에서 ChatGPT.exe 11개·codex.exe 2개가 계속 떠 있는 것을 확인).

여기서는 그 일을 대신한다: 그 앱의 프로그램을 **모두 끄고**(강제 종료) 같은 설치본을 다시 켠다.
- 강제 종료라 그 안에서 진행 중이던 일(답을 쓰던 대화, 그 앱 안의 Claude Code·Codex 작업)이 멈춘다 - 화면이 먼저 묻는다.
- 터미널에서 따로 쓰는 Claude Code·Codex는 건드리지 않는다: 설치 위치로 고르고, 그중에서도 **앱 본체에서
  갈라져 나온 것만** 끈다(같은 설치 폴더의 실행 별칭으로 터미널에서 켠 것은 본체 밑이 아니라 남는다).
- 앱 창에서만 부를 수 있다(server: _not_desktop_window) - AI가 자기가 돌고 있는 앱을 끄는 일이 없게.
"""
import ctypes
import os
import re
import subprocess
import time
from ctypes import wintypes

CREATE_NO_WINDOW = 0x08000000

# 다시 켜 줄 수 있는 AI 앱. 열쇠는 AI 연결의 client_id와 같다(⚙️ AI 연결 줄과 짝).
#   main      본체 실행 파일 이름 - 이것 중 부모가 같은 앱이 아닌 것이 본체다
#   names     끌 후보의 실행 파일 이름 / prefixes 이름 앞부분(이 밖의 것은 경로도 묻지 않는다)
#   store     스토어 패키지 이름(WindowsApps\<이름>_버전_…\) / installer 설치 파일판 폴더 이름
#   app_id    스토어 매니페스트에서 본체를 못 찾았을 때의 앱 ID
#   manual    다시 켜기에 실패했을 때 사람이 할 일
APPS = {
    "claude": {
        "label": "Claude Desktop", "main": "claude.exe", "names": ("claude.exe",), "prefixes": (),
        "store": "Claude", "installer": "AnthropicClaude", "app_id": "Claude",
        "manual": "트레이의 Claude 아이콘을 오른쪽 클릭해 끝내기(Quit)를 누른 뒤 다시 켜 주세요.",
        "relaunch": "시작 메뉴에서 Claude를 켜 주세요.",
    },
    "codex": {
        "label": "Codex 앱", "main": "chatgpt.exe", "names": ("chatgpt.exe",), "prefixes": ("codex",),
        "store": "OpenAI.Codex", "installer": None, "app_id": "App",
        "manual": "작업 표시줄 오른쪽 아래 트레이에서 Codex를 끝낸 뒤(없으면 작업 관리자에서) 다시 켜 주세요.",
        "relaunch": "시작 메뉴에서 Codex를 켜 주세요.",
    },
}


def _store_dir(spec):
    return re.compile(r"\\WindowsApps\\(?P<folder>" + re.escape(spec["store"]) + r"_[^\\]+)\\", re.IGNORECASE)


def _installer_dir(spec):
    return re.compile(r"\\" + re.escape(spec["installer"]) + r"\\", re.IGNORECASE) if spec.get("installer") else None


def _snapshot():
    """[(pid, 부모 pid, 실행 파일 이름)]."""
    class _PE(ctypes.Structure):
        _fields_ = [("dwSize", wintypes.DWORD), ("cntUsage", wintypes.DWORD),
                    ("th32ProcessID", wintypes.DWORD),
                    ("th32DefaultHeapID", ctypes.POINTER(ctypes.c_ulong)),
                    ("th32ModuleID", wintypes.DWORD), ("cntThreads", wintypes.DWORD),
                    ("th32ParentProcessID", wintypes.DWORD),
                    ("pcPriClassBase", ctypes.c_long), ("dwFlags", wintypes.DWORD),
                    ("szExeFile", ctypes.c_wchar * 260)]

    kernel32 = ctypes.windll.kernel32
    kernel32.CreateToolhelp32Snapshot.restype = wintypes.HANDLE
    snap = kernel32.CreateToolhelp32Snapshot(0x2, 0)
    if not snap or snap == ctypes.c_void_p(-1).value:
        return []
    out = []
    try:
        entry = _PE()
        entry.dwSize = ctypes.sizeof(_PE)
        if kernel32.Process32FirstW(snap, ctypes.byref(entry)):
            while True:
                out.append((int(entry.th32ProcessID), int(entry.th32ParentProcessID), entry.szExeFile))
                if not kernel32.Process32NextW(snap, ctypes.byref(entry)):
                    break
    finally:
        kernel32.CloseHandle(snap)
    return out


def _image_path(pid):
    """pid의 실행 파일 전체 경로. 못 열면 ""."""
    kernel32 = ctypes.windll.kernel32
    handle = kernel32.OpenProcess(0x1000, False, int(pid))   # PROCESS_QUERY_LIMITED_INFORMATION
    if not handle:
        return ""
    try:
        size = wintypes.DWORD(1024)
        buf = ctypes.create_unicode_buffer(size.value)
        if kernel32.QueryFullProcessImageNameW(handle, 0, buf, ctypes.byref(size)):
            return buf.value
        return ""
    finally:
        kernel32.CloseHandle(handle)


def _installed_here(spec, path):
    path = str(path or "")
    installer = _installer_dir(spec)
    return bool(_store_dir(spec).search(path) or (installer and installer.search(path)))


def is_claude_desktop(path):
    return _installed_here(APPS["claude"], path)


def _candidate(spec, name):
    name = str(name or "").casefold()
    return name in spec["names"] or any(name.startswith(prefix) for prefix in spec["prefixes"])


def launch_target(exe_path, read_manifest=None):
    """다시 켤 방법. 스토어판은 앱 ID(shell:AppsFolder\\가족이름!앱)로 - WindowsApps 안의 exe를 바로 켜면 막힌다.
    → ("appsfolder", "Claude_pzs8sxrjxfjjc!Claude") | ("exe", 경로) | None"""
    exe_path = str(exe_path or "")
    for spec in APPS.values():
        match = _store_dir(spec).search(exe_path)
        if match:
            folder = match.group("folder")
            parts = folder.split("_")
            family = f"{parts[0]}_{parts[-1]}"            # 이름_버전_칩_리소스_게시자ID → 이름_게시자ID
            package_dir = exe_path[:match.end()]
            relative = exe_path[match.end():].replace("/", "\\").casefold()
            app_id = spec["app_id"]
            try:
                manifest = (read_manifest or _read_text)(os.path.join(package_dir, "AppxManifest.xml"))
                for tag in re.findall(r"<Application\s[^>]*>", manifest):
                    ident = re.search(r'\sId="([^"]+)"', tag)
                    exe = re.search(r'\sExecutable="([^"]+)"', tag)
                    # Codex 매니페스트는 app/ChatGPT.exe처럼 빗금을 쓴다 - 같은 것으로 본다.
                    if ident and exe and exe.group(1).replace("/", "\\").casefold() == relative:
                        app_id = ident.group(1)
                        break
            except Exception:
                pass
            return ("appsfolder", f"{family}!{app_id}")
        installer = _installer_dir(spec)
        found = installer.search(exe_path) if installer else None
        if found:
            root = exe_path[:found.end()]
            stub = os.path.join(root, spec["main"])     # 설치 파일판은 바깥 실행 파일이 최신 판을 골라 켠다
            return ("exe", stub if os.path.isfile(stub) else exe_path)
    return None


def _read_text(path):
    with open(path, encoding="utf-8", errors="replace") as handle:
        return handle.read()


def find_app(app, snapshot=None, image_path=None):
    """켜져 있는 AI 앱 → {"pids": [...], "roots": [...], "exe": 본체 경로} | None(꺼져 있음).

    본체 = 설치 위치 안의 본체 실행 파일 중 부모가 같은 앱이 아닌 것. 끌 것 = 본체와, 설치 위치 안에서
    본체로부터 갈라져 나온 것. 같은 설치 폴더라도 본체 밑이 아니면(터미널에서 별칭으로 켠 것 등) 남긴다."""
    spec = APPS[app]
    rows = {pid: (ppid, str(name).casefold()) for pid, ppid, name in (snapshot or _snapshot)()
            if _candidate(spec, name)}
    paths = {pid: (image_path or _image_path)(pid) for pid in rows}
    inside = {pid for pid in rows if _installed_here(spec, paths.get(pid))}
    roots = sorted(pid for pid in inside if rows[pid][1] == spec["main"] and rows[pid][0] not in inside)
    if not roots:
        return None
    root_set, members = set(roots), set()
    for pid in inside:
        seen, cur = set(), pid
        while cur in inside and cur not in seen:       # 설치 위치 안에서 부모를 따라 올라가 본체에 닿는가
            if cur in root_set:
                members.add(pid)
                break
            seen.add(cur)
            cur = rows[cur][0]
    return {"pids": sorted(members), "roots": roots, "exe": paths[roots[0]]}


def find_claude_desktop(snapshot=None, image_path=None):
    return find_app("claude", snapshot=snapshot, image_path=image_path)


def running_apps(snapshot=None, image_path=None):
    """{client_id: {"label", "running"}} - ⚙️ AI 연결 줄이 다시 시작 단추를 보일지 정한다. 한 번만 훑는다."""
    try:
        rows = (snapshot or _snapshot)()
    except Exception:
        rows = []
    cache = {}

    def path_of(pid):
        if pid not in cache:
            try:
                cache[pid] = (image_path or _image_path)(pid)
            except Exception:
                cache[pid] = ""
        return cache[pid]

    return {app: {"label": spec["label"],
                  "running": bool(find_app(app, snapshot=lambda: rows, image_path=path_of))}
            for app, spec in APPS.items()}


def _kill(pid):
    """앱 프로그램 하나만 끈다. 딸린 것까지 통째로 끄지 않는 이유: AI가 Ornel을 켜면 Ornel이 AI 앱 밑에
    매달려 시작할 수 있어, 통째로 끄면 Ornel 자신이 꺼진다. 딸린 연결 프로그램(Ornel 연결)은 본체가 꺼지면
    입력이 끊겨 스스로 끝난다."""
    import window_utils
    window_utils.terminate_process(pid)


def _launch(target):
    kind, value = target
    if kind == "appsfolder":
        os.startfile(f"shell:AppsFolder\\{value}")
    else:
        subprocess.Popen([value], stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                         close_fds=True, creationflags=0x00000008 | CREATE_NO_WINDOW)   # DETACHED_PROCESS


def restart_app(app, *, find=None, kill=_kill, launch=_launch, sleep=time.sleep, wait_seconds=10.0):
    """→ {"status": "ok"|"not_running"|"error", "message": ...}. 끈 뒤 다시 켜지 못하면 그렇다고 알린다."""
    spec = APPS[app]
    label = spec["label"]
    find = find or (lambda: find_app(app))
    found = find()
    if not found:
        return {"status": "not_running", "message": f"{label}이 꺼져 있습니다. 켜기만 하면 새 연결을 읽습니다."}
    target = launch_target(found["exe"])
    if not target:
        return {"status": "error", "message": f"{label} 설치 위치를 알아보지 못했습니다. {spec['manual']}"}
    own = os.getpid()
    for pid in found["roots"] + [p for p in found["pids"] if p not in found["roots"]]:   # 본체 먼저
        if pid != own:
            kill(pid)
    deadline = wait_seconds
    while find() and deadline > 0:                 # 다 꺼지기 전에 켜면 남은 프로그램이 새 창을 가로챈다
        sleep(0.5)
        deadline -= 0.5
    if find():
        return {"status": "error", "message": f"{label}이 아직 꺼지지 않았습니다. {spec['manual']}"}
    try:
        launch(target)
    except Exception:
        return {"status": "error", "message": f"{label}을 껐지만 다시 켜지 못했습니다. {spec['relaunch']}"}
    return {"status": "ok", "message": f"{label}을 완전히 껐다가 다시 켰습니다."}


def restart_claude_desktop(**kwargs):
    return restart_app("claude", **kwargs)
