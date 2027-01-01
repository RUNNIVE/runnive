# SPDX-FileCopyrightText: 2026 ORNel
# SPDX-License-Identifier: GPL-3.0-only
"""📦 작업 꾸러미 - 매크로 하나를 파일 하나(.ornel)로 주고받는다.

담는 것: workflow.ams(Script v2 글) + 조건 그림(assets/) + bundle.json(이름·만든 때·파일 지문).
담지 않는 것: 🔐 자격증명 값(`${비밀:이름}` 참조만 남는다), 원격 알림 설정·봇 토큰, 판단 기록, AI 허락 기록,
실행 기록·실패 자료. 글에 자격증명 값이 그대로 적혀 있으면 내보낼 때 가린다.

가져오기는 **실행하지 않고 저장만** 한다. 저장하기 전에 안전 요약(명령·파일 지우기·웹 동작·프로그램 실행·
원격 알림·강제 종료·키보드·화면을 밖으로 보내는 AI 판단·이 PC에 없는 자격증명)을 보여 준다.

열어 보는 규칙: zip 안의 이름은 bundle.json, workflow.ams, assets/<파일 이름>만 받는다(폴더 넘어가기·숨은
파일·다른 이름은 거절). 꾸러미 크기·풀린 크기·파일 수에 상한을 두고, bundle.json의 지문과 맞는지 본다.
"""

from __future__ import annotations

import hashlib
import io
import json
import os
import re
import tempfile
import time
import zipfile
from typing import Any, Callable, Dict, Iterable, Optional, Tuple

import judgment
import script_format

FORMAT = "ornel-bundle"
VERSION = 1
EXT = ".ornel"
WORKFLOW = "workflow.ams"
MANIFEST = "bundle.json"
MAX_BUNDLE_BYTES = 40 * 1024 * 1024
MAX_UNPACKED_BYTES = 80 * 1024 * 1024
MAX_FILES = 400
_ASSET_NAME = re.compile(r'^[^/\\:*?"<>|\x00-\x1f]{1,120}$')
# 화면을 PC 밖(AI 회사)으로 보내는 판단 실행기
_SCREEN_LEAVES = {"claude_cli", "codex_cli"}


class BundleError(ValueError):
    def __init__(self, code: str, message: str):
        super().__init__(message)
        self.code = code
        self.message = message


def _sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


# ---------------------------------------------------------------- 내보내기
def build(data: Dict[str, Any], *, name: str, scrub: Optional[Callable[[str], str]] = None,
          bundle_id: str = "", bundle_version: int = 0) -> Tuple[bytes, Dict[str, Any]]:
    """매크로 상태 → (.ornel 바이트, {masked, assets}). 글은 v2 정식 모양으로 새로 쓴다(저장 파일과 같은 규칙)."""
    with tempfile.TemporaryDirectory(prefix="ornel-bundle-") as tmp:
        assets_dir = os.path.join(tmp, "assets")
        os.makedirs(assets_dir)
        masked = False
        if scrub is not None:
            # 글로 만들기 **전에도** 가린다 - JSON처럼 이미 표기가 바뀐 값은 글이 되면서 한 번 더 바뀌어 글에서는 못 찾는다.
            hidden = scrub(data)
            masked = json.dumps(hidden, default=str) != json.dumps(data, default=str)
            data = hidden
        text = script_format.generate_script(data, assets_dir=assets_dir)
        if scrub is not None:
            cleaned = scrub(text)
            masked = masked or cleaned != text
            text = cleaned
        files: Dict[str, bytes] = {WORKFLOW: text.encode("utf-8")}
        for fn in sorted(os.listdir(assets_dir)):
            path = os.path.join(assets_dir, fn)
            if os.path.isfile(path):
                with open(path, "rb") as handle:
                    files[f"assets/{fn}"] = handle.read()
    manifest = {"format": FORMAT, "version": VERSION, "name": str(name or "작업")[:120],
                "created_at": time.time(), "workflow": WORKFLOW,
                "sha256": {path: _sha(blob) for path, blob in files.items()}}
    if bundle_id:
        # 같은 작업의 새 판인지 알아보는 표(4차 점검 D6) - 받는 쪽이 '새 판으로 바꾸기'를 고를 수 있다.
        manifest["bundle_id"] = str(bundle_id)[:64]
        manifest["bundle_version"] = int(bundle_version or 1)
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED) as zf:
        zf.writestr(MANIFEST, json.dumps(manifest, ensure_ascii=False, indent=1))
        for path, blob in files.items():
            zf.writestr(path, blob)
    return buffer.getvalue(), {"masked": masked, "assets": len(files) - 1}


# ---------------------------------------------------------------- 가져오기
def read(blob: bytes) -> Dict[str, Any]:
    """.ornel 바이트 → {name, script, assets{이름: 바이트}, manifest}. 규칙에 어긋나면 BundleError."""
    if not blob:
        raise BundleError("empty_bundle", "빈 파일입니다.")
    if len(blob) > MAX_BUNDLE_BYTES:
        raise BundleError("bundle_too_large", f"패키지가 너무 큽니다({MAX_BUNDLE_BYTES // (1024 * 1024)}MB까지).")
    try:
        zf = zipfile.ZipFile(io.BytesIO(blob))
    except zipfile.BadZipFile as exc:
        raise BundleError("not_a_bundle", "RUNNIVE 작업 패키지(.ornel)가 아닙니다.") from exc
    with zf:
        infos = [info for info in zf.infolist() if not info.is_dir()]
        if len(infos) > MAX_FILES:
            raise BundleError("bundle_too_many_files", "패키지에 파일이 너무 많습니다.")
        if sum(info.file_size for info in infos) > MAX_UNPACKED_BYTES:
            raise BundleError("bundle_too_large", "패키지를 풀면 너무 큽니다.")
        names = set()
        for info in infos:
            name = info.filename
            if name in (MANIFEST, WORKFLOW):
                pass
            elif name.startswith("assets/") and _ASSET_NAME.match(name[7:]) and not name[7:].startswith(".") \
                    and name[7:] not in ("..",) and ".." not in name[7:]:
                pass
            else:
                raise BundleError("bundle_unexpected_file", f"패키지에 받을 수 없는 파일이 있습니다: {name[:80]}")
            if name in names:
                raise BundleError("bundle_unexpected_file", f"패키지에 같은 이름의 파일이 두 번 있습니다: {name[:80]}")
            names.add(name)
        if MANIFEST not in names or WORKFLOW not in names:
            raise BundleError("not_a_bundle", "RUNNIVE 작업 패키지(.ornel)가 아닙니다(bundle.json·workflow.ams가 없음).")
        try:
            manifest = json.loads(zf.read(MANIFEST).decode("utf-8"))
        except (ValueError, UnicodeDecodeError) as exc:
            raise BundleError("bundle_damaged", "패키지 설명(bundle.json)을 읽지 못했습니다.") from exc
        if not isinstance(manifest, dict) or manifest.get("format") != FORMAT:
            raise BundleError("not_a_bundle", "RUNNIVE 작업 패키지(.ornel)가 아닙니다.")
        if not isinstance(manifest.get("version"), int) or manifest["version"] > VERSION:
            raise BundleError("bundle_too_new", "더 새로운 RUNNIVE에서 만든 패키지입니다. RUNNIVE를 업데이트한 뒤 가져오세요.")
        files = {name: zf.read(name) for name in names if name != MANIFEST}
    expected = manifest.get("sha256") if isinstance(manifest.get("sha256"), dict) else {}
    for name, blob_part in files.items():
        if expected.get(name) != _sha(blob_part):
            raise BundleError("bundle_damaged", f"패키지가 손상되었거나 누가 수정했습니다(지문이 다름: {name[:80]}).")
    if set(expected) - set(files):
        raise BundleError("bundle_damaged", "패키지에서 파일이 빠졌습니다.")
    try:
        script = files.pop(WORKFLOW).decode("utf-8")
    except UnicodeDecodeError as exc:
        raise BundleError("bundle_damaged", "작업 글(workflow.ams)을 읽지 못했습니다.") from exc
    return {"name": str(manifest.get("name") or "가져온 작업")[:120], "script": script,
            "assets": {name[7:]: blob_part for name, blob_part in files.items()}, "manifest": manifest}


def parse(bundle: Dict[str, Any]) -> Dict[str, Any]:
    """꾸러미의 글을 매크로 상태로 읽는다(그림은 임시 폴더에서 읽어 상태 안에 담긴다)."""
    with tempfile.TemporaryDirectory(prefix="ornel-bundle-") as tmp:
        for fn, blob in bundle["assets"].items():
            with open(os.path.join(tmp, fn), "wb") as handle:
                handle.write(blob)
        try:
            return script_format.parse_script(bundle["script"], assets_dir=tmp)
        except script_format.ScriptParseError as exc:
            raise BundleError("bundle_invalid_script", f"패키지의 작업 내용을 읽지 못했습니다: {exc}") from exc


def safety_summary(data: Dict[str, Any], known_credentials: Optional[Iterable[str]] = None) -> Dict[str, Any]:
    """가져오기 전에 보여 줄 안전 요약. AI 실행 허락 창과 같은 요약(summarize_macro)에 AI 판단을 더한다."""
    from .agent_run_approvals import summarize_macro
    summary = summarize_macro(data)
    judges = []
    for cond in data.get("conditions") or []:
        if not isinstance(cond, dict) or cond.get("cond_type") != "agent":
            continue
        executors = judgment.executors_of(cond)
        judges.append({"name": str(cond.get("name") or ""),
                       "executors": [judgment.EXECUTOR_LABELS.get(e, e) for e in executors],
                       "screen_leaves_pc": any(e in _SCREEN_LEAVES for e in executors),
                       "fixed": isinstance(cond.get("agent_fixed"), dict)})
    summary["ai_judgments"] = judges
    known = None if known_credentials is None else set(known_credentials)
    summary["missing_credentials"] = [] if known is None else [n for n in summary["credentials"] if n not in known]
    # 👁 녹화 클릭 자리 그림 - 화면 조각이라 개인정보가 찍혀 있을 수 있다(4차 점검 D8).
    summary["record_snaps"] = sum(len(act.get("click_snaps") or {}) for act in (data.get("actions") or {}).values()
                                  if isinstance(act, dict))
    summary["on_error_ask"] = sum(1 for act in (data.get("actions") or {}).values()
                                  if isinstance(act, dict) and act.get("on_error") == "ask")
    return summary
