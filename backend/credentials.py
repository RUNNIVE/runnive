# SPDX-FileCopyrightText: 2026 ORNel
# SPDX-License-Identifier: GPL-3.0-only
"""비밀번호·API 키처럼 화면에도 로그에도 남으면 안 되는 값을 따로 보관한다.

**왜 변수로는 안 되는가.** 변수는 **저장되고 보여지는** 값이다. macro_data_dict()에
실려 매크로 파일로 저장되고, /api/state로 화면과 AI에게 나가고, 진단 묶음의
current_macro.json에도 담긴다. 그래서 별도 보관함을 둔다.

(예전 주석은 "변수는 숫자라서 비밀번호가 들어갈 자리가 없다"고 적혀 있었다. 글자
변수가 생기면서 그 전제가 깨졌고, `${비밀:...}`이 변수에 값 저장·글자 담기를 통해 변수로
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
import functools
import json
import os
import re
import threading
import time
from typing import Any, Dict, List, Optional
from urllib.parse import quote, quote_plus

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
                                  f"보안 키 보관함 파일을 읽을 수 없습니다: {exc}") from exc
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
        except Exception as exc:
            try:
                os.remove(handle.name)
            except OSError:
                pass
            if isinstance(exc, OSError):
                raise CredentialError("credentials_unwritable", "보안 키 보관함 파일을 저장하지 못했습니다. "
                                      f"저장된 보안 키는 그대로입니다: {exc}", 500) from exc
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
            raise CredentialError("invalid_name", "보안 키 이름은 1~64자여야 합니다.")
        if "}" in name or "{" in name:
            raise CredentialError("invalid_name", "이름에 중괄호는 사용할 수 없습니다.")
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
                                  f"보안 키 보관함에 없는 이름입니다: {name}", 404)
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
                                  f"보안 키 보관함에 없는 이름입니다: {name}", 404)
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

    def scrub_gap(self) -> str:
        """가릴 값을 알 수 없는 까닭(보관함 파일이 있는데 읽지 못함). 읽었거나 파일이 없으면 "". 밖으로 보내는 길은 이 글이
        있으면 보내지 않는다(server.scrub_outgoing) - scrub은 로그용이라 이때도 예외 없이 원문을 돌려준다."""
        try:
            stat = os.stat(self.path)
        except FileNotFoundError:
            return ""
        except OSError:
            stat = None
        if stat is not None:
            self._loaded_secrets()          # 읽으면 그 결과를 기억한다 - 뒤이은 scrub이 같은 값으로 가린다
            if self._scrub_cache_key == (stat.st_mtime_ns, stat.st_size, self._generation):
                return ""
        return ("보안 키 보관함 파일을 읽을 수 없어 보안 키를 가리지 못합니다. RUNNIVE를 다시 실행해도 같으면 이 파일을 다른 폴더로 "
                f"옮기고 보안 키를 다시 저장하세요: {self.path}")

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
            secrets, locked, missed = [], [], False
            for name in entries:
                try:
                    secret = self.get(name)
                except Exception as exc:
                    code = getattr(exc, "code", "")
                    if code == "credential_locked":
                        locked.append(name)
                    elif code != "credential_not_found":        # 방금 지운 이름이 아니다 - 값을 꺼내다 실패했다
                        missed = True
                    continue
                # 너무 짧은 값은 거르지 않는다. "1234"를 가리기 시작하면 멀쩡한 좌표와
                # 시간까지 전부 ●로 바뀌어 로그가 못 쓰게 된다.
                if secret and len(secret) >= 6:
                    secrets.append(secret)
            if missed:
                # 빠진 값이 있는 읽기는 기억하지 않는다 - scrub_gap이 알리고 다음에 다시 읽는다. 전에 알던 값은 계속 가린다.
                return list(dict.fromkeys(self._scrub_cache + secrets))
            self._scrub_cache_key, self._scrub_cache, self._locked_cache = key, secrets, locked
            return secrets


# ── 녹화된 키 입력 속 비밀번호 (3차 점검 E8) ─────────────────────────────────
TYPED_MASK = "●"
# 글자를 치는 동안 같이 누르는 키 - 같이 눌러도 친 글자다(대문자·기호를 칠 때의 Shift).
_TYPING_MODIFIERS = frozenset({"shift", "left shift", "right shift", "caps lock"})
# 같이 누르면 글자가 아니라 단축키가 되는 키.
_SHORTCUT_MODIFIERS = frozenset({"ctrl", "left ctrl", "right ctrl", "alt", "left alt",
                                 "windows", "left windows", "right windows", "win"})
_ERASE = "\b"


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


def _typed_presses(action: Any, held: dict, combo: set) -> list:
    """액션 하나가 치는 것 → [(글자, 그 글자가 적힌 칸들, 단축키인가)]. 글자가 아닌 입력은 넣지 않는다.

    클릭·Enter·방향키·마우스 이동이 끼어도 끊지 않는다: 비밀번호를 치다 칸을 다시 누르거나 한/영을 눌렀다고
    나머지가 원문에 남으면 안 된다. 칸에는 뗌(key_up)도 들어간다: 빠르게 치면 다음 글자를 누른 뒤 앞 글자를 떼어,
    뗌에도 글자가 따로 남는다. 나눈 녹화는 누름과 뗌이 다른 조각에 있어 held(누른 글자)와 combo(누르고 있는
    Ctrl·Alt·Win)를 부르는 쪽이 조각 사이로 넘긴다."""
    if not isinstance(action, dict):
        return []
    keys, buttons = action.get("keys"), action.get("buttons")
    if action.get("type") != "key_down" and isinstance(keys, list) and isinstance(buttons, list):
        presses = []
        for index, button in enumerate(buttons):
            key = keys[index] if index < len(keys) else ""
            name = str(key).lower()
            if button == "key_up":
                combo.discard(name)
                if index < len(keys):
                    held.pop(name, []).append((keys, index))
                continue
            if button not in ("key_tap", "key_down"):
                continue
            if name in _SHORTCUT_MODIFIERS:
                if button == "key_down":
                    combo.add(name)
                continue
            char = _ERASE if name == "backspace" else _typed_char(key)
            if char is None:
                continue
            cells = held.setdefault(name, []) if button == "key_down" else []
            if char != _ERASE:
                cells.append((keys, index))
            presses.append((char, cells, bool(combo)))
        return presses
    if action.get("type") != "key_down" or not isinstance(action.get("modifiers") or [], (list, tuple)):
        return []
    if any(str(name).lower() not in _TYPING_MODIFIERS for name in action.get("modifiers") or []):
        return []
    key = action.get("key")
    char = _ERASE if str(key).lower() == "backspace" else _typed_char(key)
    if char is None:
        return []
    return [(char, [] if char == _ERASE else [(action, "key")], bool(combo))]


def _mask_presses(presses: list, secrets: List[str]) -> int:
    """이어 친 글자에서 저장한 보안 키와 같은 자리를 ●로 → 새로 가린 누름 수.

    친 그대로와 지우개로 지운 결과를 둘 다 본다. 단축키(Ctrl+C의 c)는 뺀 것과 넣은 것을 둘 다 본다 - Ctrl을 뗀
    기록이 빠진 녹화도 있다. 맞은 첫 글자부터 끝 글자까지, 사이에 지운 글자도 함께 가린다."""
    found = set()
    for with_shortcuts in ((True, False) if any(press[2] for press in presses) else (True,)):
        typed = [i for i, press in enumerate(presses) if with_shortcuts or not press[2]]
        left = []
        for i in typed:
            if presses[i][0] != _ERASE:
                left.append(i)
            elif left:
                left.pop()
        for order in ([i for i in typed if presses[i][0] != _ERASE], left):
            hits = _hit_positions("".join(presses[i][0] for i in order), secrets)
            for at in hits:
                found.update(range(order[at], order[at + 1] if at + 1 in hits else order[at] + 1))
    masked = 0
    for position in found:
        cells = presses[position][1]
        masked += bool(cells) and cells[0][0][cells[0][1]] != TYPED_MASK
        for holder, at in cells:
            holder[at] = TYPED_MASK
    return masked


def mask_typed_secrets(data: Any, secrets: List[str]):
    """녹화한 키 입력에 섞인 자격증명 값을 가린 사본 → (사본, 가린 키 수).

    녹화는 친 글자를 한 글자씩 저장한다 - 녹화 액션(record)의 keys 목록, 또는 그 녹화를 나눠 사이클에 줄지어 선
    키 액션·녹화 조각. 글자 그대로 찾는 거르기(_scrub_value)는 그 비밀번호를 못 봐서 꾸러미·진단 파일·AI가 읽는
    원문에 그대로 나갔다. 이어 붙여 저장된 값(6자 이상)과 같은 글자가 나오면 그 키들을 ●로 바꾼다.
    가린 사본은 그 자리에서 비밀번호를 칠 수 없다 - 내보내는 사본이라 그것이 맞다."""
    secrets = [s for s in (secrets or []) if s and len(s) >= 6]
    if not secrets or not _looks_like_macro(data):
        return data, 0
    import copy as _copy
    out = _copy.deepcopy(data)
    actions = out.get("actions") or {}
    # 1) 액션 하나 안의 키 목록(사이클에 없는 액션도 파일에는 들어간다)
    masked = sum(_mask_presses(_typed_presses(action, {}, set()), secrets) for action in actions.values())

    # 2) 사이클에 줄지어 선 액션들(녹화를 나눈 모양). 나눈 뒤쪽을 다음 사이클로 옮기기도 해서 사이클끼리도 잇는다.
    # 사이에 낀 기다리기·클릭 같은 줄은 친 글자가 없어 저절로 건너뛴다.
    # 전체 실행 차례가 사이클 목록과 다르면 그 차례로 이은 것도 본다.
    cycles = out.get("cycles") or []
    order = [item.get("cycle_index") for item in out.get("global_sequence") or []
             if isinstance(item, dict) and item.get("type") == "cycle"]
    order = [at for at in order if type(at) is int and 0 <= at < len(cycles)]
    lines = []
    for run in [range(len(cycles))] + ([order] if order not in ([], [*range(len(cycles))]) else []):
        line, held, combo = [], {}, set()
        for cycle in (cycles[at] for at in run):
            for step in (cycle.get("actions") or []) if isinstance(cycle, dict) else []:
                aid = step.get("action_id") if isinstance(step, dict) else step
                presses = _typed_presses(actions.get(aid) if isinstance(aid, str) else None, held, combo)
                repeat = 1
                if len(presses) == 1 and isinstance(step, dict) and step.get("loop_mode") == "count":
                    try:
                        repeat = max(1, min(int(step.get("loop_count") or 1), 64))
                    except (TypeError, ValueError):
                        repeat = 1
                line += presses * repeat
        lines.append(line)                          # 가리기 전에 두 차례를 모두 읽어 둔다
    return out, masked + sum(_mask_presses(line, secrets) for line in lines)


class MaskedValueError(ValueError):
    """가린 글을 돌려받았는데 가린 자리가 원래 어느 값이었는지 확실하지 않다."""


_KEY_ROW_FIELDS = ("coords", "buttons", "intervals", "interval_units", "durations")


def _key_cells(action: Any) -> list:
    """액션에서 키 이름이 적힌 칸들 → [(들고 있는 것, 자리)]."""
    if not isinstance(action, dict):
        return []
    if action.get("type") == "key_down":
        return [(action, "key")] if "key" in action else []
    keys = action.get("keys")
    return [(keys, i) for i in range(len(keys))] if isinstance(keys, list) else []


def _dots(action: Any) -> list:
    """●가 적힌 키 칸들."""
    return [(holder, at) for holder, at in _key_cells(action) if holder[at] == TYPED_MASK]


def has_masked_keys(data: Any) -> bool:
    actions = data.get("actions") if isinstance(data, dict) else None
    return isinstance(actions, dict) and any(_dots(action) for action in actions.values())


def _dot_rows(action: dict, dots: list) -> list:
    """가린 입력마다 같은 줄의 다른 칸(자리·대기·누름 시간) - 차례만 바뀌었는지 보는 데 쓴다."""
    lists = [action.get(field) or [] for field in _KEY_ROW_FIELDS]
    return [json.dumps([rows[at] if isinstance(at, int) and at < len(rows) else None for rows in lists], default=str)
            for _holder, at in dots]


def _original_keys(action: dict, raw: dict, hidden: dict) -> Optional[list]:
    """action의 ● 칸마다 원래 키. raw를 가린 모습(hidden)의 ●와 차례대로 하나씩 맞는다고 확신할 수 없으면 None."""
    dots, was, own = _dots(action), _dots(hidden), _dots(raw)
    if (action.get("type") == "key_down") != (raw.get("type") == "key_down"):
        return None
    if [holder[at] for holder, at in _key_cells(action)] == [holder[at] for holder, at in _key_cells(raw)]:
        return [TYPED_MASK] * len(dots)             # 가린 글에서 온 것이 아니다(건드리지 않은 액션)
    if len(was) == len(own):                        # 가린 것이 없던 액션 - 원래 ●를 키로 쓰던 것이면 그대로 둔다
        return [TYPED_MASK] * len(dots) if own else None
    if len(dots) != len(was):
        return None
    now, then = _dot_rows(action, dots), _dot_rows(hidden, was)
    if now != then:
        def buttons(rows):
            return [json.loads(row)[1] for row in rows]
        if sorted(now) == sorted(then) or buttons(now) != buttons(then):
            return None                             # 가린 줄끼리 차례를 바꿨다 - 어느 글자가 어디로 갔는지 모른다
    typed = {at: holder[at] for holder, at in _key_cells(raw)}
    return [typed[at] for _holder, at in was]


def _content(item: Any) -> str:
    """번호와 이름을 뺀 내용."""
    if isinstance(item, dict):
        item = {key: value for key, value in item.items() if key not in ("id", "name")}
    return json.dumps(item, sort_keys=True, ensure_ascii=False, default=str)


def _same_owner(item: Any, pairs: list) -> list:
    """item(액션·사이클·조건 하나)이 고치기 전 어느 것이었나 → [(원래, 가린 모습)]. 이름이 같은 것, 없으면(이름을 바꿨거나
    베낌) 내용이 똑같은 것."""
    named = [pair for pair in pairs if isinstance(item, dict) and item.get("name") and isinstance(pair[0], dict)
             and pair[0].get("name") == item["name"]]
    return named or [pair for pair in pairs if _content(pair[1]) == _content(item)]


def _restore_text(value: Any, owners: list, unsure: Exception, depth: int = 0) -> Any:
    """가린 글자(MASK)가 든 자리에, 같은 것의 같은 칸(owners: [(원래, 가린 모습)])에 있던 원래 글을 되돌린 사본.
    다른 칸에 옮겨 적은 가린 글자는 되돌리지 않는다 - 저장한 보안 키가 사용자가 정하지 않은 곳(주소·다른 창)으로 간다."""
    if isinstance(value, str):
        if MASK not in value:
            return value
        found = {raw for raw, shown in owners if shown == value}
        if len(found) != 1:
            raise unsure
        return found.pop()
    if not isinstance(value, (dict, list, tuple)):
        return value
    # 매크로의 큰 묶음(actions·conditions·cycles) 안의 것은 번호가 글 차례대로 새로 매겨지므로 이름으로 찾는다.
    pairs = ([pair for raw, shown in owners if isinstance(raw, (dict, list, tuple))
              for pair in (zip(raw.values(), shown.values()) if isinstance(raw, dict) else zip(raw, shown))]
             if depth == 1 or not isinstance(value, dict) else [])

    def inside(key, item):
        if not has_masked_text(item):
            return item
        if depth == 1 and isinstance(item, dict):
            return _restore_text(item, _same_owner(item, pairs), unsure, depth + 1)
        if isinstance(value, dict):
            same = [(raw[key], shown[key]) for raw, shown in owners if isinstance(raw, dict) and key in raw]
        else:                                       # 목록: 그 자리에 있던 것, 줄이 늘거나 옮겨졌으면 내용이 똑같은 것
            here = [(raw[key], shown[key]) for raw, shown in owners
                    if isinstance(raw, (list, tuple)) and len(raw) == len(value)]
            equal = [pair for pair in pairs if _content(pair[1]) == _content(item)]
            same = [pair for pair in here if _content(pair[1]) == _content(item)] or equal or here
        return _restore_text(item, same, unsure, depth + 1)

    if isinstance(value, dict):
        return {key: inside(key, item) for key, item in value.items()}
    return type(value)(inside(at, item) for at, item in enumerate(value))


def has_masked_text(value: Any) -> bool:
    """가린 글자(MASK)나 가린 키(●)가 들어 있나."""
    if isinstance(value, str):
        return MASK in value or value == TYPED_MASK
    if isinstance(value, dict):
        return any(has_masked_text(item) for item in value.values())
    return isinstance(value, (list, tuple)) and any(has_masked_text(item) for item in value)


def _changed_texts(raw: Any, shown: Any) -> list:
    """가리면서 달라진 글자들(가린 뒤 모습)."""
    if isinstance(raw, str):
        return [shown] if shown != raw else []
    if isinstance(raw, dict):
        return [text for key, item in raw.items() for text in _changed_texts(item, shown[key])]
    if isinstance(raw, (list, tuple)):
        return [text for item, other in zip(raw, shown) for text in _changed_texts(item, other)]
    return []


def restore_masked(data: Any, before: Any, mask) -> Any:
    """가린 사본을 보고 고친 매크로(data)의 ● 자리에 고치기 전 매크로(before)의 원래 값을 되돌린 사본.

    AI는 저장한 보안 키를 가린 글을 읽고 그 글을 통째로 돌려보낸다. 그대로 저장하면 진짜 키가 ●로 덮인다.
    이름이 같은 액션(이름만 바꿨으면 내용이 똑같은 액션)의 같은 차례 칸으로 하나씩 맞을 때만 되돌리고, 하나라도
    확실하지 않으면 MaskedValueError. 되돌린 뒤 다시 가렸을 때(mask) 안 가려지는 자리가 생겨도 거절한다 - 가린 글자
    사이에 다른 키를 끼우면 저장한 뒤 AI가 읽는 원문에 진짜 글자가 나온다. 원래부터 ●를 키로 쓰던 매크로는 그대로 둔다."""
    if not _looks_like_macro(data) or not _looks_like_macro(before) or not has_masked_text(data):
        return data
    import copy as _copy
    hidden = mask(before)
    unsure = MaskedValueError(
        "가린 텍스트(●)가 원래 어느 값이었는지 확실하지 않아 저장하지 않았습니다. 가린 위치는 읽은 그대로 두고 다른 곳만 수정하거나, "
        "그 키 입력을 모두 삭제하고 ${비밀:이름} 붙여넣기로 변경하세요.")
    if hidden == before:                            # 가려서 준 것이 없다 - ●는 사용자가 쓴 글자다
        return data
    masked_text = any(MASK in text for text in _changed_texts(before, hidden))
    out = _restore_text(data, [(before, hidden)], unsure) if masked_text else data
    out = _copy.deepcopy(out)
    actions = before.get("actions") or {}
    pairs = [(raw, hidden["actions"][aid]) for aid, raw in actions.items() if isinstance(raw, dict)]
    filled = []
    if any(len(_dots(raw)) != len(_dots(shown)) for raw, shown in pairs):
        for aid, action in (out.get("actions") or {}).items():
            dots = _dots(action)
            if not dots:
                continue
            found = [_original_keys(action, raw, shown) for raw, shown in _same_owner(action, pairs)]
            if not found or found[0] is None or any(keys != found[0] for keys in found):
                raise unsure
            for (holder, at), key in zip(dots, found[0]):
                holder[at] = key
                if key != TYPED_MASK:
                    filled.append((aid, at))
    if filled:
        shown = mask(out)["actions"]
        if any((shown[aid]["key"] if at == "key" else shown[aid]["keys"][at]) != TYPED_MASK for aid, at in filled):
            raise unsure
    return out


# 스크립트 따옴표 안의 표기(script_format._ESCAPES와 같다 - tests/test_promises_hold.py가 맞대 본다).
_SCRIPT_ESCAPES = str.maketrans({"\\": "\\\\", '"': '\\"', "\n": "\\n", "\r": "\\r", "\t": "\\t"})


def _spellings(secret: str) -> set:
    """한 비밀번호가 글 속에 나타나는 모양들. 따옴표·역슬래시·줄바꿈·한글이 든 비밀번호는 글로 바뀌면서 표기가 달라져,
    저장한 그대로만 찾으면 꾸러미와 AI가 읽는 원문에 그대로 나갔다(2027-01-02)."""
    return {secret,
            secret.translate(_SCRIPT_ESCAPES),                                          # .ams 스크립트
            json.dumps(secret, ensure_ascii=False)[1:-1], json.dumps(secret)[1:-1],     # JSON
            repr(secret)[1:-1],                                                         # 파이썬 오류 문구 속 경로·값
            *(encode(secret, safe=safe, errors="replace")                               # 웹페이지 주소
              for encode in (quote, quote_plus) for safe in ("", "*", "!'()*"))}


@functools.lru_cache(maxsize=4)         # 상태 글 한 줄마다 부른다 - 보안 키가 그대로면 다시 만들지 않는다
def spellings_of(secrets: frozenset) -> List[str]:
    """가릴 글자들, 긴 것부터 - 일부만 가려 나머지가 남지 않게."""
    return sorted({spelling for secret in secrets for spelling in _spellings(secret)}, key=len, reverse=True)


def _scrub_value(value: Any, secrets: List[str]) -> Any:
    return _mask_all(value, spellings_of(frozenset(secrets)))


def _mask_all(value: Any, texts: List[str]) -> Any:
    if isinstance(value, str):
        for text in texts:
            if text in value:
                value = value.replace(text, MASK)
        return value
    if isinstance(value, dict):
        return {key: _mask_all(item, texts) for key, item in value.items()}
    if isinstance(value, (list, tuple)):
        return [_mask_all(item, texts) for item in value]
    return value
