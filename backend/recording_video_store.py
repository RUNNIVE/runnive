# SPDX-FileCopyrightText: 2026 ORNel
# SPDX-License-Identifier: GPL-3.0-only
"""Single desktop writer. No media filenames originate in requests or catalog JSON."""
import ctypes as c
import json
import os
from pathlib import Path
import re
import secrets
import shutil
import sqlite3
import stat
import time

LIMIT = 64 * 1024**2
TOTAL = 8 * LIMIT
MIN_FREE = 256 * 1024**2
NAME = re.compile(r"[a-f0-9]{32}")


def _safe(path):
    if path.is_symlink() or (path.exists() and
            (getattr(path.lstat(), "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT
             or (path.is_file() and path.stat().st_nlink != 1))):
        raise PermissionError
    return path


def _private(root):
    for parent in [*root.parents, root]:
        _safe(parent)
    if os.name != "nt":
        root.mkdir(mode=0o700, exist_ok=True)
        if root.stat().st_uid != os.getuid() or root.stat().st_mode & 0o077:
            raise PermissionError
        return
    # Only a fixed local disk, protected DACL, current token user + SYSTEM.
    kernel, adv = c.windll.kernel32, c.windll.advapi32
    if kernel.GetDriveTypeW(root.anchor) != 3:
        raise PermissionError
    root.mkdir(exist_ok=True)
    handle, sid, sd = c.c_void_p(), c.c_wchar_p(), c.c_void_p()
    user = c.create_string_buffer(1024)
    try:
        if not (adv.OpenProcessToken(c.c_void_p(-1), 8, c.byref(handle))
                and adv.GetTokenInformation(handle, 1, user, len(user), c.byref(c.c_ulong()))
                and adv.ConvertSidToStringSidW(c.c_void_p.from_buffer(user), c.byref(sid))):
            raise PermissionError
        policy = f"D:P(A;OICI;FA;;;{sid.value})(A;OICI;FA;;;SY)"
        if not (adv.ConvertStringSecurityDescriptorToSecurityDescriptorW(policy, 1, c.byref(sd), None)
                and adv.SetFileSecurityW(str(root), c.c_ulong(0x80000004), sd)):
            raise PermissionError
    finally:
        if handle:
            kernel.CloseHandle(handle)
        for ptr in (sid, sd):
            if ptr:
                kernel.LocalFree(ptr)


class Store:
    """Caller serializes operations. The file lock also excludes crash recovery by peers."""
    def __init__(self, root):
        self.root = Path(root).absolute()
        _private(self.root)
        for item in self.root.iterdir():
            _safe(item)
        self.owner = (self.root / "writer.lock").open("a+b")
        try:
            self.owner.seek(0)
            if os.name == "nt":
                import msvcrt
                msvcrt.locking(self.owner.fileno(), msvcrt.LK_NBLCK, 1)
            else:
                import fcntl
                fcntl.flock(self.owner, fcntl.LOCK_EX | fcntl.LOCK_NB)
            self.live = set()       # 지금 찍는 중인 장면. 그 밖의 'writing' 줄은 끝맺지 못하고 남은 것이다.
            try:
                self._open()
            except sqlite3.DatabaseError as exc:
                if (getattr(exc, "sqlite_errorcode", 0) & 0xFF) not in (sqlite3.SQLITE_CORRUPT, sqlite3.SQLITE_NOTADB):
                    raise
                # 목록 파일이 깨졌다. 옆으로 치우고 새로 만든다 - 그대로 두면 장면 기능이 스스로 낫지 않는다.
                self.db.close()
                self._rescuing().touch()       # 옮겨 담다 꺼지면 다음에 켤 때 이어서 한다
                for name in ("index.sqlite", "index.sqlite-journal"):
                    if (self.root / name).exists():
                        (self.root / name).replace(self.root / (name + ".broken"))
                self._open()
        except Exception:
            self.owner.close()
            raise

    def _rescuing(self):
        return self.root / "index.sqlite.rescuing"

    def _open(self):
        self.db = sqlite3.connect(self.root / "index.sqlite", check_same_thread=False)
        # 한 표만 깨져도 여는 데는 성공하고 목록·저장이 계속 실패한다 - 전체를 본다.
        if self.db.execute("PRAGMA quick_check(1)").fetchone()[0] != "ok":
            broken = sqlite3.DatabaseError("장면 목록이 깨졌습니다")
            broken.sqlite_errorcode = sqlite3.SQLITE_CORRUPT
            raise broken
        self.db.executescript("""
            PRAGMA temp_store=MEMORY;
            CREATE TABLE IF NOT EXISTS clips(id TEXT PRIMARY KEY, state TEXT, created INTEGER, info TEXT);
            CREATE TABLE IF NOT EXISTS links(path TEXT, sha TEXT, aid TEXT, id TEXT, data TEXT,
                PRIMARY KEY(path, aid));
            CREATE TABLE IF NOT EXISTS autosaves(sha TEXT, aid TEXT, id TEXT, data TEXT, PRIMARY KEY(sha, aid));
        """)
        if self._rescuing().exists():
            self._rescue()
            self._rescuing().unlink()
        self._adopt()
        with self.db:
            self.db.execute("UPDATE clips SET state='pending' WHERE state!='saved'")
        from .rehearsal_store import Practice
        self.practice = Practice(self)
        self.retry()

    def _rescue(self):
        """깨진 목록에서 읽히는 줄은 새 목록으로 옮긴다. 깨진 곳을 만나면 그 표는 거기까지다.
        표마다 한 번에 확정한다 - 줄마다 확정하면 연결이 수천 줄일 때 앱이 10초씩 늦게 켜졌다."""
        old = sqlite3.connect((self.root / "index.sqlite.broken").as_uri() + "?mode=ro", uri=True)
        try:
            for table, wanted in (("clips", "id,state,created,info"), ("links", "path,sha,aid,id,data"),
                                  ("autosaves", "sha,aid,id,data")):
                with self.db:
                    try:
                        for row in old.execute(f"SELECT {wanted} FROM {table}"):
                            line = dict(zip(wanted.split(","), row))
                            try:
                                json.loads(line.get("info") or line["data"])
                                good = (NAME.fullmatch(line["id"]) and type(line["created"]) is int
                                        and line["state"] in ("saved", "draft", "writing", "pending") if table == "clips"
                                        else self.db.execute("SELECT 1 FROM clips WHERE id=?", (line["id"],)).fetchone()
                                        or table == "autosaves" and not line["aid"])
                            except (KeyError, TypeError, ValueError):
                                continue
                            if good:
                                self.db.execute(f"INSERT OR IGNORE INTO {table}({wanted}) VALUES({','.join('?' * len(row))})", row)
                    except sqlite3.DatabaseError:
                        pass                   # 여기까지 읽은 줄은 아래에서 확정된다
        finally:
            old.close()

    def _adopt(self):
        """목록에서 줄을 잃은 사진 파일도 '저장된 장면 관리'에 보여 사용자가 지울 수 있게 한다. 말없이 지우지 않는다."""
        known = {key for key, *_ in self._rows()}
        with self.db:
            for file in self.root.iterdir():
                if file.suffix in (".media", ".part") and NAME.fullmatch(file.stem) and file.stem not in known:
                    known.add(file.stem)
                    self.db.execute("INSERT INTO clips VALUES(?,?,?,?)",
                                    (file.stem, "saved", int(file.stat().st_mtime), "{}"))

    def path(self, key, suffix=".media"):
        if not NAME.fullmatch(key):
            raise ValueError
        return _safe(_safe(self.root) / (key + suffix))

    def _rows(self):
        return self.db.execute("SELECT id,state,created,info FROM clips ORDER BY created DESC").fetchall()

    def _size(self, key):
        return sum(p.stat().st_size for p in (self.path(key), self.path(key, ".part")) if p.exists())

    def usage(self):
        return self.practice.usage() + sum(max(self._size(key), LIMIT if state == "writing" else 0)
                   for key, state, *_ in self._rows())

    def room_for(self, amount):
        return (self.usage() + amount <= TOTAL
                and shutil.disk_usage(self.root).free >= MIN_FREE + amount)

    def has_room(self):
        self.retry()
        return self.usage() + LIMIT <= TOTAL and shutil.disk_usage(self.root).free >= MIN_FREE

    def reserve(self):
        if not self.has_room():
            raise OSError
        key = secrets.token_hex(16)
        with self.db:
            self.db.execute("INSERT INTO clips VALUES(?,?,?,?)", (key, "writing", int(time.time()), "{}"))
        self.live.add(key)
        part = self.path(key, ".part")
        try:
            part.touch(exist_ok=False)
        except OSError:
            self.delete([key])
            raise
        return key, part

    def publish(self, key, info):
        src = self.path(key, ".part")
        if not 0 < src.stat().st_size <= LIMIT:
            raise ValueError
        with self.db:
            if not self.db.execute("UPDATE clips SET state='draft', info=? WHERE id=? AND state='writing'",
                                   (json.dumps(info), key)).rowcount:
                raise ValueError
            src.replace(self.path(key))
        self.live.discard(key)

    def read(self, key, index=None):
        row = self.db.execute("SELECT info FROM clips WHERE id=? AND state IN ('saved','draft')",
                              (key,)).fetchone()
        if not row:
            raise LookupError
        info = json.loads(row[0])
        path = self.path(key)
        if not 0 < path.stat().st_size <= LIMIT:
            raise OSError
        if index is None:
            return info
        with path.open("rb") as f:
            if info["kind"] == "photo":
                start, size = info["offsets"][index]
                f.seek(start)
                return f.read(min(size, LIMIT))
            return f.read(LIMIT)

    def list(self):
        items = []
        for key, state, created, raw in self._rows():
            if state == "writing":
                continue
            info = json.loads(raw)
            docs = self.db.execute("SELECT count(DISTINCT path) FROM links WHERE id=?", (key,)).fetchone()[0]
            items.append(dict(key=key, created=created, pending=state == "pending", size=self._size(key),
                              draft=state == "draft", documents=docs, frames=len(info.get("times", [])),
                              duration=info.get("duration", 0), kind=info.get("kind")))
        return items

    @staticmethod
    def _doc(path):
        p = Path(path).absolute()
        if p.suffix.lower() != ".json" or p.resolve() != p:
            raise ValueError
        return os.path.normcase(str(p))

    def bind(self, path, sha, links):
        doc = self._doc(path)
        with self.db:
            self.practice.bind(doc, sha)
            self.db.execute("DELETE FROM links WHERE path=?", (doc,))
            for aid, (key, marks, signature) in links.items():
                if self.db.execute("UPDATE clips SET state='saved' WHERE id=? AND state IN ('draft','saved')",
                                   (key,)).rowcount:
                    self.db.execute("INSERT INTO links VALUES(?,?,?,?,?)",
                                    (doc, sha, aid, key, json.dumps([marks, signature])))

    def invalidate(self, path):
        if Path(path).suffix.lower() == ".json":
            with self.db:
                self.practice.invalidate(self._doc(path))
                self.db.execute("DELETE FROM links WHERE path=?", (self._doc(path),))

    def carry(self, path, old, new, aids):
        with self.db:
            self.db.executemany("UPDATE links SET sha=? WHERE path=? AND sha=? AND aid=?",
                                [(new, self._doc(path), old, aid) for aid in aids])

    def saved_keys(self):
        return {key for key, state, *_ in self._rows() if state == "saved"}

    def load(self, path, sha):
        self.practice.load(self._doc(path), sha)
        return self.links(path, sha)

    def links(self, path, sha=None):
        """sha를 안 주면 파일이 그 뒤 밖에서 바뀌어 지금 지문과 다른 연결까지 준다."""
        return {aid: [key, *json.loads(data)] for aid, key, data in self.db.execute(
            "SELECT aid,links.id,data FROM links JOIN clips USING(id) WHERE path=? AND ifnull(?,sha)=sha AND state='saved'",
            (self._doc(path), sha))}

    def autosave(self, sha, links, previous):
        """자동 저장본의 연결. 저장본이 아니어서 links에 섞지 않고, 저장 안 한 장면을 '저장됨'으로 올리지도 않는다."""
        with self.db:
            self.db.execute("DELETE FROM autosaves WHERE sha IS NOT ?", (previous,))
            self.db.executemany("INSERT OR REPLACE INTO autosaves VALUES(?,?,?,?)",
                                [(sha, "", "", "[]"),       # 이을 장면이 없는 자동 저장본도 '적었다'는 표시는 남긴다
                                 *((sha, aid, key, json.dumps(data)) for aid, (key, *data) in links.items())])

    def has_autosave(self, sha):
        return self.db.execute("SELECT 1 FROM autosaves WHERE sha=?", (sha,)).fetchone() is not None

    def autosaved(self, sha):
        return {aid: [key, *json.loads(data)] for aid, key, data in self.db.execute(
            "SELECT aid,autosaves.id,data FROM autosaves JOIN clips USING(id) WHERE sha=? AND state='saved'", (sha,))}

    def delete(self, keys):
        self.live.difference_update(keys)
        with self.db:
            for key in keys:
                self.practice.revoke(key)
                self.db.execute("UPDATE clips SET state='pending' WHERE id=?", (key,))
                self.db.execute("DELETE FROM links WHERE id=?", (key,))
                self.db.execute("DELETE FROM autosaves WHERE id=?", (key,))
        self.retry()

    def retry(self):
        for key, state, *_ in self._rows():
            if state != "pending" and (state != "writing" or key in self.live):
                continue
            try:
                for ext in (".media", ".part"):
                    self.path(key, ext).unlink(missing_ok=True)
            except OSError:
                continue
            with self.db:
                self.db.execute("DELETE FROM clips WHERE id=?", (key,))

    def clear_drafts(self, keep=None):
        self.practice.clear()
        self.delete([k for k, st, *_ in self._rows() if st == "draft" and k != keep])

    def close(self):
        try:
            self.delete([k for k, state, *_ in self._rows() if state != 'saved'])
        finally:
            self.db.close()
            self.owner.close()
