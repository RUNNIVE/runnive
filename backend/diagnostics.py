# SPDX-FileCopyrightText: 2026 ORNel
# SPDX-License-Identifier: GPL-3.0-only
"""Build privacy-aware diagnostic bundles for tester support."""

import collections
import csv
import ctypes
import importlib.metadata
import io
import json
import locale
import os
import platform
import re
import socket
import subprocess
import sys
import tempfile
import zipfile
from datetime import datetime, timezone


def append_rotating_jsonl(path, entry, max_bytes=2 * 1024 * 1024, backups=3):
    """Append one UTF-8 JSON line and rotate bounded backup files."""
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    payload = (json.dumps(entry, ensure_ascii=False, default=str) + "\n").encode("utf-8")
    try:
        current_size = os.path.getsize(path)
    except OSError:
        current_size = 0
    if current_size and current_size + len(payload) > max_bytes:
        oldest = f"{path}.{backups}"
        try:
            os.remove(oldest)
        except FileNotFoundError:
            pass
        for index in range(backups - 1, 0, -1):
            source = f"{path}.{index}"
            if os.path.exists(source):
                os.replace(source, f"{path}.{index + 1}")
        os.replace(path, f"{path}.1")
    with open(path, "ab") as handle:
        handle.write(payload)


def _sanitized_path(path):
    if not path:
        return ""
    result = os.path.abspath(path)
    replacements = []
    for name in ("USERPROFILE", "LOCALAPPDATA", "APPDATA", "HOME"):
        value = os.environ.get(name)
        if value:
            replacements.append((os.path.abspath(value), f"%{name}%"))
    for source, label in sorted(replacements, key=lambda item: len(item[0]), reverse=True):
        if result.casefold().startswith(source.casefold()):
            result = label + result[len(source):]
            break
    return result


def _redaction_pairs():
    """가릴 것들: (원본, 바꿔 넣을 말, 낱말 단위로만 볼지).

    **경로는 슬래시 모양도 함께 등록한다.** 환경변수의 홈 폴더는 역슬래시로 적혀
    있는데 실제 글에는 슬래시로도 나온다 - 사용자가 파일 작업이나 프로그램 실행
    칸에 그렇게 적기도 하고, 설정으로 넘어온 경로가 그런 모양이기도 하다. 한 가지
    모양만 등록하면 다른 모양은 그대로 남는다.

    이 PC에서는 폴더 이름과 계정 이름이 같아서 계정 이름 규칙이 대신 걸러줘 티가
    안 났다. **이름을 바꾼 계정이나 도메인 계정에서는 다르다** - 홈 폴더가
    "Users/jdoe"인데 계정 이름이 "john.doe"이면 어느 규칙에도 안 걸린다.
    실측: 그 상황에서 슬래시로 적은 경로가 폴더 이름째 그대로 남았다.
    """
    pairs = []
    slash = chr(47)
    backslash = chr(92)
    for name in ("USERPROFILE", "LOCALAPPDATA", "APPDATA", "HOME"):
        value = os.environ.get(name)
        if value:
            pairs.append((value, f"%{name}%", False))
            if backslash in value:
                pairs.append((value.replace(backslash, slash), f"%{name}%", False))
    for name in ("USERNAME", "COMPUTERNAME"):
        value = os.environ.get(name)
        if value:
            pairs.append((value, f"%{name}%", True))
    unique = {}
    for source, label, whole_word in pairs:
        unique.setdefault(source.casefold(), (source, label, whole_word))
    return sorted(unique.values(), key=lambda item: len(item[0]), reverse=True)


def _mask_values(text):
    """실행 기록에 찍힌 '읽은 값'(📥 고객명 := "홍길동")을 종류·길이로 - 진단 ZIP은 개발자에게 간다(4차 점검 A7)."""
    try:
        from .value_mask import mask_shown_values
    except ImportError:
        from backend.value_mask import mask_shown_values
    return mask_shown_values(text)


def _sanitize_text(value):
    result = _mask_values(str(value))
    for source, label, whole_word in _redaction_pairs():
        pattern = re.escape(source)
        if whole_word:
            pattern = rf"(?<![\w]){pattern}(?![\w])"
        result = re.sub(pattern, lambda _match, replacement=label: replacement,
                        result, flags=re.IGNORECASE)
    return result


def _sanitize_value(value):
    if isinstance(value, dict):
        return {_sanitize_text(key): _sanitize_value(item) for key, item in value.items()}
    if isinstance(value, list):
        return [_sanitize_value(item) for item in value]
    if isinstance(value, tuple):
        return [_sanitize_value(item) for item in value]
    if isinstance(value, str):
        return _sanitize_text(value)
    return value


def decode_console_output(value):
    """Decode output from source Python or a frozen Windows console process."""
    if isinstance(value, str):
        return value
    raw = bytes(value or b"")
    encodings = ["utf-8", locale.getpreferredencoding(False), "cp949"]
    seen = set()
    for encoding in encodings:
        key = str(encoding or "").casefold()
        if not key or key in seen:
            continue
        seen.add(key)
        try:
            return raw.decode(encoding)
        except (LookupError, UnicodeDecodeError):
            continue
    return raw.decode("utf-8", errors="replace")


def resolve_data_dir():
    """Resolve the normal user-data location without importing the full server."""
    override = os.environ.get("ORNEL_DATA_DIR") or os.environ.get("AUTOMOUSE_DATA_DIR")
    if override:
        return os.path.abspath(override)
    local_appdata = os.environ.get("LOCALAPPDATA")
    if local_appdata:
        return os.path.join(local_appdata, "Ornel")
    return os.path.join(tempfile.gettempdir(), "Ornel")


def startup_failure_paths(data_dir=None):
    """Return preferred and emergency locations for the latest startup report."""
    candidates = [
        os.path.join(os.path.abspath(data_dir or resolve_data_dir()),
                     "Ornel-startup-failure.txt"),
        os.path.join(tempfile.gettempdir(), "Ornel-startup-failure.txt"),
    ]
    unique = []
    seen = set()
    for path in candidates:
        key = os.path.normcase(os.path.abspath(path))
        if key not in seen:
            seen.add(key)
            unique.append(path)
    return unique


def _port_owner(port):
    """Return a short, best-effort description of the process listening on port."""
    probe = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    try:
        probe.bind(("127.0.0.1", int(port)))
        return "사용 안 함"
    except OSError:
        pass
    finally:
        probe.close()

    if os.name != "nt":
        return "사용 중 (프로세스 확인 불가)"
    try:
        encoding = locale.getpreferredencoding(False) or "utf-8"
        result = subprocess.run(
            ["netstat", "-ano", "-p", "TCP"], capture_output=True, stdin=subprocess.DEVNULL,
            text=True, encoding=encoding, errors="replace", timeout=5,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
        pid = None
        for line in result.stdout.splitlines():
            parts = line.split()
            if len(parts) < 4 or parts[0].upper() != "TCP":
                continue
            local_endpoint = parts[1].strip("[]")
            if local_endpoint.rsplit(":", 1)[-1] == str(port) and parts[-1].isdigit():
                pid = parts[-1]
                break
        if not pid:
            return "사용 중 (PID 확인 불가)"

        process_name = "프로세스 이름 확인 불가"
        task = subprocess.run(
            ["tasklist", "/FI", f"PID eq {pid}", "/FO", "CSV", "/NH"],
            capture_output=True, stdin=subprocess.DEVNULL, text=True, encoding=encoding, errors="replace", timeout=5,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
        rows = list(csv.reader(task.stdout.splitlines()))
        if rows and rows[0] and not rows[0][0].startswith("INFO:"):
            process_name = rows[0][0]
        return f"사용 중 - PID {pid}, {process_name}"
    except Exception as exc:
        return f"사용 중 (조회 실패: {type(exc).__name__})"


_AUTO_WEBVIEW2 = object()


def write_startup_failure(title, message, *, data_dir=None, port=8000,
                          webview2_version=_AUTO_WEBVIEW2):
    """Write a startup report, falling back to TEMP. This function never raises."""
    try:
        if webview2_version is _AUTO_WEBVIEW2:
            webview2_version = _webview2_version()
        report = "\n".join([
            "RUNNIVE 시작 실패 보고서",
            "======================",
            f"생성 시각: {datetime.now().astimezone().isoformat(timespec='seconds')}",
            f"오류: {title}",
            "",
            _sanitize_text(message),
            "",
            f"Windows: {platform.system()} {platform.release()} ({platform.version()})",
            f"WebView2: {webview2_version or '설치되지 않음'}",
            f"{int(port)}번 포트: {_sanitize_text(_port_owner(port))}",
            f"실행 형태: {'패키징된 exe' if getattr(sys, 'frozen', False) else '소스 실행'}",
            "",
            "이 파일은 자동 전송되지 않습니다. 문제를 제보할 때 직접 전송해 주세요.",
        ]) + "\n"
    except Exception:
        report = ("RUNNIVE 시작 실패 보고서\n\n"
                  f"오류: {str(title)}\n{str(message)}\n")

    try:
        candidates = startup_failure_paths(data_dir)
    except Exception:
        candidates = [os.path.join(tempfile.gettempdir(), "Ornel-startup-failure.txt")]
    for path in candidates:
        tmp_path = None
        try:
            folder = os.path.dirname(os.path.abspath(path))
            os.makedirs(folder, exist_ok=True)
            fd, tmp_path = tempfile.mkstemp(prefix=".Ornel-startup-", suffix=".tmp", dir=folder)
            with os.fdopen(fd, "w", encoding="utf-8-sig") as handle:
                handle.write(report)
                handle.flush()
                os.fsync(handle.fileno())
            os.replace(tmp_path, path)
            return path
        except Exception:
            if tmp_path:
                try:
                    os.remove(tmp_path)
                except Exception:
                    pass
    return None


def downloads_dir():
    """이 사용자의 '다운로드' 폴더(옮겨 둔 곳까지 따라간다). 모르면 None."""
    try:
        class _GUID(ctypes.Structure):
            _fields_ = [("Data1", ctypes.c_ulong), ("Data2", ctypes.c_ushort), ("Data3", ctypes.c_ushort),
                        ("Data4", ctypes.c_ubyte * 8)]
        folder_id = _GUID(0x374DE290, 0x123F, 0x4565,                       # FOLDERID_Downloads
                          (ctypes.c_ubyte * 8)(0x91, 0x64, 0x39, 0xC4, 0x92, 0x5E, 0x46, 0x7B))
        found = ctypes.c_wchar_p()
        if ctypes.windll.shell32.SHGetKnownFolderPath(ctypes.byref(folder_id), 0, None, ctypes.byref(found)) == 0:
            path = found.value
            ctypes.windll.ole32.CoTaskMemFree(found)
            if path and os.path.isdir(path):
                return path
    except Exception:
        pass
    fallback = os.path.join(os.environ.get("USERPROFILE") or "", "Downloads")
    return fallback if os.environ.get("USERPROFILE") and os.path.isdir(fallback) else None


ERROR_REPORT_PREFIX = "RUNNIVE-error-report"


def write_error_report_file(bundle, *, data_dir=None, downloads=None):
    """🧯 오류 보고 ZIP을 **찾기 쉬운 '다운로드' 폴더**에 둔다(2026-11-28) - (경로, 'downloads'|'data').

    예전에는 저장 폴더 깊숙이(%LOCALAPPDATA%\\Ornel\\diagnostics) 두고 그 폴더를 열어 줬다. 메일에 붙이려면 그 파일을
    다시 찾아가야 했다. 다운로드 폴더는 웹메일의 '파일 첨부' 창에서도 바로 보인다. 못 쓰면 예전 자리에 둔다."""
    folder = downloads_dir() if downloads is None else downloads
    if folder:
        timestamp = datetime.now().strftime("%Y%m%d-%H%M%S")
        path = _write_zip_atomically(folder, f"{ERROR_REPORT_PREFIX}-{timestamp}.zip", bundle)
        if path:
            return path, "downloads"
    return write_diagnostic_bundle_file(bundle, data_dir=data_dir), "data"


def _write_zip_atomically(folder, name, bundle):
    tmp_path = None
    try:
        os.makedirs(folder, exist_ok=True)
        path = os.path.join(folder, name)
        fd, tmp_path = tempfile.mkstemp(prefix=".Ornel-diagnostics-", suffix=".tmp", dir=folder)
        with os.fdopen(fd, "wb") as handle:
            handle.write(bundle)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(tmp_path, path)
        return path
    except Exception:
        if tmp_path:
            try:
                os.remove(tmp_path)
            except Exception:
                pass
        return None


def write_diagnostic_bundle_file(bundle, *, data_dir=None):
    """Persist a ZIP atomically, using TEMP when the user-data folder is unavailable."""
    timestamp = datetime.now().strftime("%Y%m%d-%H%M%S")
    roots = [os.path.join(os.path.abspath(data_dir or resolve_data_dir()), "diagnostics"),
             tempfile.gettempdir()]
    seen = set()
    for folder in roots:
        key = os.path.normcase(os.path.abspath(folder))
        if key in seen:
            continue
        seen.add(key)
        path = _write_zip_atomically(folder, f"Ornel-diagnostics-{timestamp}.zip", bundle)
        if path:
            return path
    return None


def _sanitized_log_bytes(path):
    output = []
    with open(path, "r", encoding="utf-8", errors="replace") as handle:
        for line in handle:
            stripped = line.rstrip("\r\n")
            if not stripped:
                continue
            try:
                item = _sanitize_value(json.loads(stripped))
                output.append(json.dumps(item, ensure_ascii=False, default=str))
            except json.JSONDecodeError:
                output.append(_sanitize_text(stripped))
    return (("\n".join(output) + "\n") if output else "").encode("utf-8")


def _is_admin():
    if os.name != "nt":
        return None
    try:
        return bool(ctypes.windll.shell32.IsUserAnAdmin())
    except Exception:
        return None


def _webview2_version():
    if os.name != "nt":
        return None
    try:
        import winreg
    except ImportError:
        return None
    guid = r"{F3017226-FE2A-4295-8BDF-00C3A9A7E4C5}"
    candidates = (
        (winreg.HKEY_LOCAL_MACHINE, rf"SOFTWARE\Microsoft\EdgeUpdate\Clients\{guid}"),
        (winreg.HKEY_LOCAL_MACHINE, rf"SOFTWARE\WOW6432Node\Microsoft\EdgeUpdate\Clients\{guid}"),
        (winreg.HKEY_CURRENT_USER, rf"Software\Microsoft\EdgeUpdate\Clients\{guid}"),
    )
    for root, key_path in candidates:
        try:
            with winreg.OpenKey(root, key_path) as key:
                value = str(winreg.QueryValueEx(key, "pv")[0]).strip()
                if value:
                    return value
        except OSError:
            continue
    return None


def _dpi_awareness():
    if os.name != "nt":
        return {"level": None, "name": "not-windows"}
    names = {-1: "invalid", 0: "unaware", 1: "system", 2: "per-monitor"}
    try:
        user32 = ctypes.windll.user32
        user32.GetThreadDpiAwarenessContext.restype = ctypes.c_void_p
        context = user32.GetThreadDpiAwarenessContext()
        user32.GetAwarenessFromDpiAwarenessContext.argtypes = [ctypes.c_void_p]
        level = int(user32.GetAwarenessFromDpiAwarenessContext(context))
        return {"level": level, "name": names.get(level, "unknown")}
    except Exception as exc:
        return {"level": None, "name": "unavailable", "error": f"{type(exc).__name__}: {exc}"}


def _display_info():
    if os.name != "nt":
        return {"virtual_screen": None, "cursor": None, "monitors": []}

    class RECT(ctypes.Structure):
        _fields_ = [("left", ctypes.c_long), ("top", ctypes.c_long),
                    ("right", ctypes.c_long), ("bottom", ctypes.c_long)]

    class POINT(ctypes.Structure):
        _fields_ = [("x", ctypes.c_long), ("y", ctypes.c_long)]

    class MONITORINFOEXW(ctypes.Structure):
        _fields_ = [("cbSize", ctypes.c_ulong), ("rcMonitor", RECT),
                    ("rcWork", RECT), ("dwFlags", ctypes.c_ulong),
                    ("szDevice", ctypes.c_wchar * 32)]

    user32 = ctypes.windll.user32
    metrics = {
        "left": int(user32.GetSystemMetrics(76)),
        "top": int(user32.GetSystemMetrics(77)),
        "width": int(user32.GetSystemMetrics(78)),
        "height": int(user32.GetSystemMetrics(79)),
        "monitor_count": int(user32.GetSystemMetrics(80)),
    }
    point = POINT()
    cursor = None
    if user32.GetCursorPos(ctypes.byref(point)):
        cursor = {"x": int(point.x), "y": int(point.y)}

    monitors = []
    callback_type = ctypes.WINFUNCTYPE(
        ctypes.c_int, ctypes.c_void_p, ctypes.c_void_p,
        ctypes.POINTER(RECT), ctypes.c_void_p)

    def _rect(value):
        return {"left": int(value.left), "top": int(value.top),
                "right": int(value.right), "bottom": int(value.bottom),
                "width": int(value.right - value.left),
                "height": int(value.bottom - value.top)}

    def _visit(handle, _hdc, _rect_ptr, _lparam):
        info = MONITORINFOEXW()
        info.cbSize = ctypes.sizeof(info)
        if not user32.GetMonitorInfoW(handle, ctypes.byref(info)):
            return 1
        monitor = {
            "index": len(monitors) + 1,
            "device": str(info.szDevice),
            "primary": bool(info.dwFlags & 1),
            "bounds": _rect(info.rcMonitor),
            "work_area": _rect(info.rcWork),
        }
        try:
            dpi_x, dpi_y = ctypes.c_uint(), ctypes.c_uint()
            result = ctypes.windll.shcore.GetDpiForMonitor(
                handle, 0, ctypes.byref(dpi_x), ctypes.byref(dpi_y))
            if result == 0:
                monitor.update({
                    "dpi_x": int(dpi_x.value),
                    "dpi_y": int(dpi_y.value),
                    "scale_percent": round(dpi_x.value / 96 * 100),
                })
        except Exception as exc:
            monitor["dpi_error"] = f"{type(exc).__name__}: {exc}"
        monitors.append(monitor)
        return 1

    callback = callback_type(_visit)
    try:
        user32.EnumDisplayMonitors(None, None, callback, None)
    except Exception as exc:
        return {"virtual_screen": metrics, "cursor": cursor, "monitors": [],
                "error": f"{type(exc).__name__}: {exc}"}
    return {"virtual_screen": metrics, "cursor": cursor, "monitors": monitors}


def _component_versions():
    packages = {
        "fastapi": "fastapi",
        "pywebview": "pywebview",
        "pyautogui": "PyAutoGUI",
        "pillow": "Pillow",
        "opencv": "opencv-python",
    }
    versions = {}
    for label, distribution in packages.items():
        try:
            versions[label] = importlib.metadata.version(distribution)
        except importlib.metadata.PackageNotFoundError:
            versions[label] = None
    versions["webview2"] = _webview2_version()
    return versions


def _macro_summary(engine):
    raw_actions = getattr(engine, "actions", {})
    raw_conditions = getattr(engine, "conditions", [])
    raw_cycles = getattr(engine, "cycles", [])
    actions = raw_actions if isinstance(raw_actions, dict) else {}
    conditions = raw_conditions if isinstance(raw_conditions, list) else []
    cycles = raw_cycles if isinstance(raw_cycles, list) else []
    try:
        dirty = engine.is_dirty() if hasattr(engine, "is_dirty") else None
    except Exception as exc:
        dirty = f"unavailable: {type(exc).__name__}: {exc}"
    return {
        "action_count": len(actions),
        "action_types": dict(collections.Counter(
            str(action.get("type", "unknown")) for action in actions.values()
            if isinstance(action, dict))),
        "coordinate_spaces": dict(collections.Counter(
            "relative" if action.get("coord_space") == "relative" else "absolute"
            for action in actions.values() if isinstance(action, dict)
            and action.get("coords"))),
        "background_input_action_count": sum(
            1 for action in actions.values() if isinstance(action, dict)
            and action.get("background_input")),
        "cycle_count": len(cycles),
        "window_bound_cycle_count": sum(
            1 for cycle in cycles if isinstance(cycle, dict)
            and isinstance(cycle.get("window_binding"), dict)
            and cycle["window_binding"].get("enabled")),
        "condition_count": len(conditions),
        "condition_types": dict(collections.Counter(
            str(condition.get("cond_type", "image")) for condition in conditions
            if isinstance(condition, dict))),
        "sequence_item_count": len(getattr(engine, "global_sequence", []) or []),
        "variable_count": len(getattr(engine, "variables", {}) or {}),
        "current_cycle_index": getattr(engine, "current_cycle_idx", None),
        "is_running": bool(getattr(engine, "is_running", False)),
        "is_recording": bool(getattr(engine, "is_recording", False)),
        "is_dirty": dirty,
        "state_shape_errors": [name for name, valid in (
            ("actions", isinstance(raw_actions, dict)),
            ("cycles", isinstance(raw_cycles, list)),
            ("conditions", isinstance(raw_conditions, list)),
        ) if not valid],
    }


def _self_checks(engine, data_dir):
    checks = {}
    screenshot = None

    try:
        screenshot, origin_x, origin_y = engine._grab_screen()
        checks["screen_capture"] = {
            "ok": True, "width": screenshot.width, "height": screenshot.height,
            "origin": [origin_x, origin_y],
        }
    except Exception as exc:
        checks["screen_capture"] = {"ok": False, "error": f"{type(exc).__name__}: {exc}"}

    try:
        import cv2
        checks["image_recognition"] = {"ok": True, "version": cv2.__version__}
    except Exception as exc:
        checks["image_recognition"] = {"ok": False, "error": f"{type(exc).__name__}: {exc}"}

    try:
        from PIL import Image, ImageDraw, ImageFont
        from macro_core import perform_ocr
        try:
            font = ImageFont.truetype("malgun.ttf", 48)
        except Exception:
            font = ImageFont.load_default()
        image = Image.new("RGB", (640, 140), "white")
        ImageDraw.Draw(image).text((25, 40), "Ornel OCR", fill="black", font=font)
        text = (perform_ocr(image) or "").strip()
        if not text:
            raise RuntimeError("synthetic text was not recognized")
        checks["ocr"] = {"ok": True, "recognized": text}
    except Exception as exc:
        checks["ocr"] = {"ok": False, "error": f"{type(exc).__name__}: {exc}"}

    # 위 검사는 영어("Ornel OCR")라 한국어 언어팩이 없어도 통과한다. "한글 조건이 안
    # 걸린다"는 보고의 가장 흔한 원인이 그것이라, 언어 상태를 따로 적는다.
    try:
        from macro_core import ocr_language_status
        languages = ocr_language_status(force=True)
        checks["ocr_korean"] = {
            "ok": bool(languages.get("korean_ready")),
            "engine": languages.get("engine"),
            "available": languages.get("available"),
            **({"error": languages["message"]} if languages.get("message") else {}),
        }
    except Exception as exc:
        checks["ocr_korean"] = {"ok": False, "error": f"{type(exc).__name__}: {exc}"}

    probe_path = None
    try:
        os.makedirs(data_dir, exist_ok=True)
        fd, probe_path = tempfile.mkstemp(prefix=".diagnostic_", dir=data_dir)
        os.close(fd)
        os.remove(probe_path)
        probe_path = None
        checks["data_directory_write"] = {"ok": True}
    except Exception as exc:
        checks["data_directory_write"] = {"ok": False, "error": f"{type(exc).__name__}: {exc}"}
    finally:
        if probe_path:
            try:
                os.remove(probe_path)
            except OSError:
                pass
    return checks, screenshot


def _report_text(report):
    lines = [
        "RUNNIVE problem report",
        "====================",
        f"Created: {report['created_at']}",
        f"Build: {report['app'].get('source_revision') or '(development run)'}",
        f"Source: {report['app'].get('source_revision') or '(not embedded)'}",
        f"Windows: {report['system']['platform']} {report['system']['release']} "
        f"({report['system']['version']})",
        f"Admin: {report['process']['is_admin']}",
        f"DPI awareness: {report['display']['dpi_awareness'].get('name')}",
        f"Monitors: {len(report['display']['monitors'])}",
        f"Macro included: {report['privacy']['macro_included']}",
        f"Screenshot included: {report['privacy']['screenshot_included']}",
        "",
        "Self checks",
        "-----------",
    ]
    for name, result in report["self_checks"].items():
        detail = "OK" if result.get("ok") else f"FAILED: {result.get('error', 'unknown')}"
        lines.append(f"{name}: {detail}")
    lines.extend(["", "See diagnostic_report.json for monitor bounds, scaling and component versions."])
    return "\n".join(lines) + "\n"


def build_diagnostic_bundle(engine, execution_log, data_dir, persistent_log_paths=(),
                            include_macro=False, include_screenshot=False,
                            extra_text_files=None, scrub=None):
    """Return a ZIP byte string. Sensitive screen/macro data is opt-in only.

    `scrub`은 저장된 자격증명 값을 가리는 함수다(backend/server.py의 scrub_secrets).
    실패 분석 패키지(failure_package.build)는 진작부터 받고 있었는데 여기만 빠져 있었다."""
    import build_info
    import macro_core

    checks, screenshot = _self_checks(engine, data_dir)
    now = datetime.now(timezone.utc).astimezone()
    report = {
        "created_at": now.isoformat(timespec="seconds"),
        "privacy": {
            "macro_included": bool(include_macro),
            "screenshot_included": bool(include_screenshot and screenshot is not None),
            "credentials_included": False,
            "computer_or_user_name_included": False,
        },
        "app": {
            "name": "Ornel",
            "source_revision": getattr(build_info, "SOURCE_REVISION", ""),
            "schema_version": getattr(macro_core, "SCHEMA_VERSION", None),
        },
        "system": {
            "platform": platform.system(),
            "release": platform.release(),
            "version": platform.version(),
            "machine": platform.machine(),
            "python": platform.python_version(),
            "locale": locale.getlocale()[0],
            "timezone": now.tzname(),
            "cpu_count": os.cpu_count(),
        },
        "process": {
            "frozen": bool(getattr(sys, "frozen", False)),
            "executable": os.path.basename(sys.executable),
            "is_admin": _is_admin(),
            "data_directory": _sanitized_path(data_dir),
        },
        "display": {
            "dpi_awareness": _dpi_awareness(),
            **_display_info(),
        },
        "components": _component_versions(),
        "macro_summary": _macro_summary(engine),
        "self_checks": checks,
    }
    report = _sanitize_value(report)

    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED, compresslevel=6) as archive:
        archive.writestr(
            "diagnostic_report.json",
            json.dumps(report, ensure_ascii=False, indent=2, default=str))
        archive.writestr("diagnostic_report.txt", _report_text(report).encode("utf-8-sig"))
        archive.writestr(
            "execution_log.json",
            json.dumps(_sanitize_value(list(execution_log)), ensure_ascii=False,
                       indent=2, default=str))

        for path in persistent_log_paths:
            if not path or not os.path.isfile(path):
                continue
            archive.writestr(
                f"logs/{os.path.basename(path)}", _sanitized_log_bytes(path))

        for name, value in (extra_text_files or {}).items():
            safe_name = os.path.basename(str(name)).strip()
            if not safe_name:
                continue
            archive.writestr(safe_name, _sanitize_text(value).encode("utf-8-sig"))

        if include_macro:
            # 이 묶음에서 **여기만** 가리기를 안 거치고 있었다. 매크로 상태에는
            # 액션의 경로·인자·입력 글자가 그대로 들어 있고, variables에는 실행 중
            # 담긴 값이 들어 있다. 그래서 도움말이 한 약속 두 가지가 같이 깨졌다 -
            # "사용자 이름과 홈 폴더 경로는 자동으로 가려집니다"(_sanitize_value)와
            # "실수로 값을 직접 적었더라도 실패 자료에서 자동으로 가려집니다"(scrub).
            state = engine.macro_data_dict()
            if scrub is not None:
                state = scrub(state)
            archive.writestr(
                "current_macro.json",
                json.dumps(_sanitize_value(state), ensure_ascii=False, indent=2, default=str))
        if include_screenshot and screenshot is not None:
            image_buffer = io.BytesIO()
            screenshot.save(image_buffer, format="PNG")
            archive.writestr("screen.png", image_buffer.getvalue())
    return buffer.getvalue()
