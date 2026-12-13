# SPDX-FileCopyrightText: 2026 ORNel
# SPDX-License-Identifier: GPL-3.0-only
"""비밀번호·API 키처럼 화면에도 로그에도 남으면 안 되는 값을 따로 보관한다.

**왜 변수로는 안 되는가.** 변수는 **저장되고 보여지는** 값이다. macro_data_dict()에
실려 매크로 파일로 저장되고, /api/state로 화면과 AI에게 나가고, 진단 묶음의
current_macro.json에도 담긴다. 그래서 별도 보관함을 둔다.

(예전 주석은 "변수는 숫자라서 비밀번호가 들어갈 자리가 없다"고 적혀 있었다. 글자
변수가 생기면서 그 전제가 깨졌고, `${비밀:...}`이 값 담기·글자 담기를 통해 변수로
들어가 매크로 파일에 평문으로 저장됐다. 지금은 macro_core가 그 두 길을 거절한다 -
_refuses_secret_into_variable.)

매크로 파일에는 **이름만** 들어간다:

    launch "로그인" path="app.exe" args="--token=${비밀:회사토큰}"

실제 값은 매크로 파일에도, 로그에도, 실패 분석 패키지에도, AI가 읽는 어디에도
들어가지 않는다. 실행하는 순간에만 메모리에서 바뀌치기된다.

**저장 방식.** Windows DPAPI(CryptProtectData)로 암호화한다. 이 사용자 계정으로
로그인해야만 풀리므로, 파일을 통째로 복사해 가도 다른 PC·다른 계정에서는 못 읽는다.
새 라이브러리는 안 쓴다 - ctypes로 OS 함수를 직접 부른다.

**이것이 막지 못하는 것도 분명히 해둔다.** 같은 계정으로 로그인한 상태의 악성
프로그램은 똑같이 풀 수 있다. DPAPI는 "파일이 유출됐을 때"를 막지, "내 계정이
이미 뚫렸을 때"를 막지 않는다. 그 이상은 사용자에게 마스터 비밀번호를 매번
받아야 하는데, 자동화 도구에서 그건 자동화를 없애는 것과 같다.
"""

import base64
import ctypes
import json
import os
import re
import threading
import time
from typing import Any, Dict, List, Optional

# 매크로 안에서 비밀을 가리키는 방법. 기존 `${입력명}`과 같은 모양이라 새 문법을
# 배울 필요가 없다.
REFERENCE_RE = re.compile(r"\$\{비밀:([^}]{1,64})\}")
MASK = "••••••••"


class CredentialError(Exception):
    def __init__(self, code: str, message: str, http_status: int = 400):
        super().__init__(message)
        self.code = code
        self.message = message
        self.http_status = http_status


# ── Windows DPAPI (ctypes, 새 의존성 없음) ──────────────────────────────────
class _Blob(ctypes.Structure):
    _fields_ = [("cbData", ctypes.c_ulong), ("pbData", ctypes.POINTER(ctypes.c_char))]


def _blob(data: bytes) -> _Blob:
    buffer = ctypes.create_string_buffer(data, len(data))
    return _Blob(len(data), ctypes.cast(buffer, ctypes.POINTER(ctypes.c_char)))


def _blob_bytes(blob: _Blob) -> bytes:
    return ctypes.string_at(blob.pbData, blob.cbData)


def dpapi_available() -> bool:
    return os.name == "nt" and hasattr(ctypes, "windll")


def _protect(plaintext: str) -> Optional[str]:
    """암호화된 값을 base64로. DPAPI를 못 쓰면 None."""
    if not dpapi_available():
        return None
    out = _Blob()
    ok = ctypes.windll.crypt32.CryptProtectData(
        ctypes.byref(_blob(plaintext.encode("utf-8"))), "Ornel",
        None, None, None, 0, ctypes.byref(out))
    if not ok:
        return None
    try:
        return base64.b64encode(_blob_bytes(out)).decode("ascii")
    finally:
        ctypes.windll.kernel32.LocalFree(out.pbData)


def _unprotect(encoded: str) -> Optional[str]:
    if not dpapi_available():
        return None
    out = _Blob()
    try:
        raw = base64.b64decode(encoded)
    except Exception:
        return None
    ok = ctypes.windll.crypt32.CryptUnprotectData(
        ctypes.byref(_blob(raw)), None, None, None, None, 0, ctypes.byref(out))
    if not ok:
        return None
    try:
        return _blob_bytes(out).decode("utf-8")
    finally:
        ctypes.windll.kernel32.LocalFree(out.pbData)


class CredentialStore:
    def __init__(self, path: str):
        # 파일은 **첫 자격증명을 저장할 때** 만든다. 안 쓰는 사용자의 폴더에 빈
        # 파일이 생기지 않게(agent_metrics와 같은 이유).
        self.path = os.path.abspath(path)
        self._lock = threading.RLock()
        # scrub()이 쓰는 캐시. scrub은 상태 메시지 **한 줄마다** 불리는데, 캐시가 없으면
        # 한 줄마다 파일을 (자격증명 수 + 1)번 다시 읽고 그만큼 DPAPI 복호화를 다시 했다.
        # 실측(이 PC): 자격증명 10개일 때 한 줄당 19.9ms, 파일 읽기 11회. 매크로가 초당
        # 몇 줄만 찍어도 매크로 스레드에서 그 시간을 그대로 까먹는다.
        self._scrub_cache_key = None       # (mtime_ns, size, 내부 세대)
        self._scrub_cache = []             # 마지막으로 성공적으로 읽어낸 값들
        self._locked_cache = []            # 같은 때 풀지 못한 이름들(locked_names)
        self._generation = 0               # set/delete가 올린다(같은 밀리초 저장 대비)

    def _load(self) -> Dict[str, Dict[str, Any]]:
        if not os.path.isfile(self.path):
            return {}
        try:
            with open(self.path, "r", encoding="utf-8") as handle:
                payload = json.load(handle)
        except (OSError, ValueError) as exc:
            raise CredentialError("credentials_unreadable",
                                  f"비밀 값 파일을 읽을 수 없습니다: {exc}") from exc
        entries = payload.get("credentials") if isinstance(payload, dict) else None
        return entries if isinstance(entries, dict) else {}

    def _save(self, entries: Dict[str, Dict[str, Any]]):
        import tempfile
        folder = os.path.dirname(self.path) or "."
        os.makedirs(folder, exist_ok=True)
        handle = tempfile.NamedTemporaryFile(
            mode="w", encoding="utf-8", dir=folder, prefix="_cred_", suffix=".tmp", delete=False)
        try:
            with handle:
                json.dump({"version": 1, "credentials": entries}, handle,
                          ensure_ascii=False, indent=2)
                # **flush + fsync가 없으면 안 된다.** 갈아끼우기(os.replace)만으로는
                # "옛것 아니면 새것"까지만 보장된다. 내용이 아직 OS 캐시에 있는 채로
                # 이름 바꾸기가 먼저 디스크에 닿으면, 갑자기 전원이 나갔을 때 이름은
                # 새 파일인데 속은 빈 상태가 남는다 - **저장해둔 비밀번호가 통째로
                # 사라지고**, 반쪽 JSON이면 그 뒤로 자격증명 화면 자체가 안 열린다.
                # (macro_core.save_to_file이 같은 이유로 같은 일을 한다.)
                handle.flush()
                os.fsync(handle.fileno())
            os.replace(handle.name, self.path)
        except Exception:
            try:
                os.remove(handle.name)
            except OSError:
                pass
            raise
        # 다른 사용자가 읽지 못하게 한다. DPAPI가 이미 막지만, 파일 권한도 좁혀둔다.
        try:
            os.chmod(self.path, 0o600)
        except OSError:
            pass

    # ── 바깥에서 쓰는 것 ─────────────────────────────────────────────────
    def set(self, name: str, secret: str, *, note: str = "") -> Dict[str, Any]:
        name = str(name or "").strip()
        if not name or len(name) > 64:
            raise CredentialError("invalid_name", "비밀 값 이름은 1~64자여야 합니다.")
        if "}" in name or "{" in name:
            raise CredentialError("invalid_name", "이름에 중괄호는 쓸 수 없습니다.")
        if not str(secret or ""):
            raise CredentialError("empty_secret", "값이 비어 있습니다.")
        protected = _protect(str(secret))
        with self._lock:
            entries = self._load()
            entries[name] = {
                "name": name,
                "note": str(note or ""),
                # DPAPI를 못 쓰는 환경에서도 저장은 되게 하되, **그 사실을 숨기지 않는다.**
                # 화면이 "이 PC에서는 암호화되지 않았습니다"라고 말할 수 있어야 한다.
                "protected": bool(protected),
                "value": protected if protected else str(secret),
                "updated_at": time.time(),
            }
            self._save(entries)
            self._generation += 1
            return self.describe(name)

    def get(self, name: str) -> str:
        """실제 값. **화면·로그·AI 어디에도 이 반환값을 흘리면 안 된다.**"""
        with self._lock:
            entry = self._load().get(str(name))
        if entry is None:
            raise CredentialError("credential_not_found",
                                  f"비밀 값을 찾을 수 없습니다: {name}", 404)
        if not entry.get("protected"):
            return str(entry.get("value") or "")
        value = _unprotect(str(entry.get("value") or ""))
        if value is None:
            raise CredentialError(
                "credential_locked",
                f"'{name}'을(를) 풀 수 없습니다. 다른 Windows 계정에서 저장된 값일 수 있습니다.")
        return value

    def describe(self, name: str) -> Dict[str, Any]:
        with self._lock:
            entry = self._load().get(str(name))
        if entry is None:
            raise CredentialError("credential_not_found",
                                  f"비밀 값을 찾을 수 없습니다: {name}", 404)
        return {"name": entry["name"], "note": entry.get("note", ""),
                "protected": bool(entry.get("protected")),
                "updated_at": entry.get("updated_at"), "masked": MASK}

    def list(self) -> List[Dict[str, Any]]:
        """**값은 절대 안 준다.** 이름과 설명만. `usable`은 이 PC에서 풀 수 있는지(locked_names)."""
        with self._lock:
            entries = self._load()
        locked = set(self.locked_names())
        return sorted(
            ({"name": e["name"], "note": e.get("note", ""),
              "protected": bool(e.get("protected")),
              "usable": e["name"] not in locked,
              "updated_at": e.get("updated_at"), "masked": MASK}
             for e in entries.values() if isinstance(e, dict) and e.get("name")),
            key=lambda item: item["name"])

    def delete(self, name: str) -> bool:
        with self._lock:
            entries = self._load()
            if str(name) not in entries:
                return False
            del entries[str(name)]
            self._save(entries)
            self._generation += 1
            return True

    def names(self) -> List[str]:
        with self._lock:
            return list(self._load())

    def locked_names(self) -> List[str]:
        """이 PC(이 Windows 계정)에서 **풀 수 없는** 자격증명 이름들. 다른 계정·다른 PC에서 저장한 파일을 옮겨 오면
        이름은 보이는데 값은 못 쓴다 - 그동안은 매크로가 그 자리에 가서야 멈췄다. 목록과 구성 점검이 먼저 말하게 한다.
        값은 돌려주지 않는다. 파일이 그대로면 다시 풀지 않는다(_loaded_secrets와 같은 캐시)."""
        self._loaded_secrets()
        return list(self._locked_cache)

    # ── 매크로 안의 참조 처리 ─────────────────────────────────────────────
    def referenced_in(self, text: str) -> List[str]:
        return list(dict.fromkeys(REFERENCE_RE.findall(str(text or ""))))

    def resolve(self, text: str) -> str:
        """`${비밀:이름}`을 실제 값으로. **실행 직전 메모리에서만 부른다.**"""
        def swap(match):
            return self.get(match.group(1))
        return REFERENCE_RE.sub(swap, str(text or ""))

    def scrub(self, value: Any, *, extra: Optional[List[str]] = None) -> Any:
        """저장된 자격증명 값이 어딘가에 섞여 있으면 가린다.

        참조(`${비밀:이름}`)만 쓰면 애초에 샐 일이 없지만, 사용자가 실수로 값을
        직접 적어 넣었거나 녹화한 키 입력에 섞였을 수 있다. 로그·실패 패키지·
        AI에게 나가는 길목에서 마지막으로 한 번 더 거른다.

        **여기서는 예외를 내지 않는다.** 부르는 쪽은 로그를 남기는 길목이라,
        터지면 원문을 흘리거나(더 나쁨) 로그가 아예 안 남는다(그것대로 나쁨).
        파일을 못 읽으면 마지막으로 알던 값들로라도 가린다."""
        secrets = list(self._loaded_secrets())
        secrets.extend(s for s in (extra or []) if s and len(s) >= 6)
        if not secrets:
            return value
        secrets.sort(key=len, reverse=True)
        if _looks_like_macro(value):
            # 녹화는 친 글자를 **한 글자씩** 저장한다 - 글자 그대로 찾는 아래 거르기는 그 비밀번호를 못 본다.
            value, _count = mask_typed_secrets(value, secrets)
        return _scrub_value(value, secrets)

    def mask_typed(self, data: Any):
        """녹화로 한 글자씩 저장된 키 입력을 이어 붙여 저장된 자격증명 값과 같은 글자가 나오면 그 키들을 가린
        **사본** → (사본, 가린 키 수). 꾸러미·AI가 읽는 원문처럼 매크로를 글로 내보내기 **전에** 부른다."""
        try:
            secrets = sorted(self._loaded_secrets(), key=len, reverse=True)
        except Exception:
            secrets = []
        return mask_typed_secrets(data, secrets)

    def _loaded_secrets(self) -> List[str]:
        """가려야 할 값들. 파일이 그대로면 다시 읽지도, 다시 풀지도 않는다."""
        try:
            stat = os.stat(self.path)
            key = (stat.st_mtime_ns, stat.st_size, self._generation)
        except OSError:
            # 파일이 아직 없다 = 저장된 자격증명이 없다. 가릴 것도 없다.
            self._scrub_cache_key, self._scrub_cache, self._locked_cache = None, [], []
            return []
        with self._lock:
            if key == self._scrub_cache_key:
                return self._scrub_cache
            try:
                entries = self._load()
            except CredentialError:
                # 파일이 깨졌다. 마지막으로 알던 목록으로라도 가린다 - 못 읽는다고
                # 원문을 그대로 흘리면, 가리기가 있으나 마나가 된다.
                return self._scrub_cache
            secrets, locked = [], []
            for name in entries:
                try:
                    secret = self.get(name)
                except CredentialError as exc:
                    if exc.code == "credential_locked":
                        locked.append(name)
                    continue
                # 너무 짧은 값은 거르지 않는다. "1234"를 가리기 시작하면 멀쩡한 좌표와
                # 시간까지 전부 ●로 바뀌어 로그가 못 쓰게 된다.
                if secret and len(secret) >= 6:
                    secrets.append(secret)
            self._scrub_cache_key, self._scrub_cache, self._locked_cache = key, secrets, locked
            return secrets


# ── 녹화된 키 입력 속 비밀번호 (3차 점검 E8) ─────────────────────────────────
TYPED_MASK = "●"
# 글자를 치는 동안 같이 누르는 키 - 이어 붙이기를 끊지 않는다(대문자·기호를 칠 때의 Shift).
_TYPING_MODIFIERS = frozenset({"shift", "left shift", "right shift", "caps lock"})


def _looks_like_macro(value: Any) -> bool:
    return isinstance(value, dict) and isinstance(value.get("actions"), dict) and isinstance(value.get("cycles"), list)


def _typed_char(key: Any) -> Optional[str]:
    """키 이름 → 친 글자. 글자가 아닌 키(Enter·Tab·방향키…)는 None."""
    name = str(key or "")
    if len(name) == 1:
        return name
    if name == "space":
        return " "
    return None


def _hit_positions(text: str, secrets: List[str]) -> set:
    found = set()
    lowered = text.lower()
    # 대소문자는 Shift를 따로 기록하는 녹화에선 어긋날 수 있어 같이 본다(소문자로 바꿔도 길이가 같을 때만).
    haystacks = [text] + ([lowered] if len(lowered) == len(text) else [])
    for secret in secrets:
        needles = [secret] + ([secret.lower()] if len(secret.lower()) == len(secret) else [])
        for hay, needle in zip(haystacks, needles):
            start = hay.find(needle)
            while needle and start >= 0:
                found.update(range(start, start + len(needle)))
                start = hay.find(needle, start + 1)
    return found


def mask_typed_secrets(data: Any, secrets: List[str]):
    """녹화한 키 입력에 섞인 자격증명 값을 가린 사본 → (사본, 가린 키 수).

    녹화는 친 글자를 한 글자씩 저장한다 - 녹화 액션(record)의 keys 목록, 또는 사이클에 한 글자짜리 키 액션이
    줄지어 선 모양. 글자 그대로 찾는 거르기(_scrub_value)는 그 비밀번호를 못 봐서 꾸러미·진단 파일·AI가 읽는
    원문에 그대로 나갔다. 이어 붙여 저장된 값(6자 이상)과 같은 글자가 나오면 그 키들을 ●로 바꾼다.
    가린 사본은 그 자리에서 비밀번호를 칠 수 없다 - 내보내는 사본이라 그것이 맞다."""
    secrets = [s for s in (secrets or []) if s and len(s) >= 6]
    if not secrets or not _looks_like_macro(data):
        return data, 0
    import copy as _copy
    out = _copy.deepcopy(data)
    actions = out.get("actions") or {}
    masked = 0

    # 1) 녹화 액션 하나 안의 키 목록
    for action in actions.values():
        if not isinstance(action, dict):
            continue
        keys, buttons = action.get("keys"), action.get("buttons")
        if not isinstance(keys, list) or not isinstance(buttons, list):
            continue
        chars, refs = [], []
        for index, button in enumerate(buttons):
            key = keys[index] if index < len(keys) else ""
            if button == "key_up" or (button in ("key_tap", "key_down") and str(key).lower() in _TYPING_MODIFIERS):
                continue
            char = _typed_char(key) if button in ("key_tap", "key_down") else None
            chars.append(char if char is not None else "\x00")
            refs.append(index if char is not None else None)
        for position in _hit_positions("".join(chars), secrets):
            index = refs[position]
            if index is not None and keys[index] != TYPED_MASK:
                keys[index] = TYPED_MASK
                masked += 1

    # 2) 사이클에 줄지어 선 한 글자 키 액션들(녹화를 액션으로 나눈 모양)
    for cycle in out.get("cycles") or []:
        if not isinstance(cycle, dict):
            continue
        chars, refs = [], []
        for step in cycle.get("actions") or []:
            action = actions.get(step.get("action_id")) if isinstance(step, dict) else None
            key = action.get("key") if isinstance(action, dict) and action.get("type") == "key_down" else None
            if key is not None and not action.get("modifiers") and str(key).lower() in _TYPING_MODIFIERS:
                continue
            char = _typed_char(key) if key is not None and not action.get("modifiers") else None
            repeat = 1
            if char is not None and step.get("loop_mode") == "count":
                try:
                    repeat = max(1, min(int(step.get("loop_count") or 1), 64))
                except (TypeError, ValueError):
                    repeat = 1
            for _ in range(repeat):
                chars.append(char if char is not None else "\x00")
                refs.append(step.get("action_id") if char is not None else None)
        for aid in {refs[p] for p in _hit_positions("".join(chars), secrets)} - {None}:
            if actions[aid].get("key") != TYPED_MASK:
                actions[aid]["key"] = TYPED_MASK
                masked += 1
    return out, masked


def _scrub_value(value: Any, secrets: List[str]) -> Any:
    if isinstance(value, str):
        for secret in secrets:
            if secret in value:
                value = value.replace(secret, MASK)
        return value
    if isinstance(value, dict):
        return {key: _scrub_value(item, secrets) for key, item in value.items()}
    if isinstance(value, (list, tuple)):
        return [_scrub_value(item, secrets) for item in value]
    return value
