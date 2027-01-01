# SPDX-FileCopyrightText: 2026 ORNel
# SPDX-License-Identifier: GPL-3.0-only
"""Only private inherited pipes. No output path, command line tokens or worker-selected files."""
import ctypes as c
import hashlib
import os
from pathlib import Path
import secrets
import subprocess
import sys
import threading
import time

from .recording_media import Photos
from .recording_video_store import LIMIT


def approved_worker():
    root = (Path(sys._MEIPASS) / "recording_video" if getattr(sys, "frozen", False)
            else Path(__file__).resolve().parents[1] / "build" / "recording_video")
    for folder in (root, root / "Release"):
        worker = folder / "ornel_record_video.exe"
        try:
            approved = (folder / "validated.sha256").read_text(encoding="ascii").strip()
            if (worker.resolve() == worker and len(approved) == 64
                    and hashlib.sha256(worker.read_bytes()).hexdigest() == approved):
                return worker
        except (OSError, UnicodeError):
            continue
    return None


def lifetime_job(process):
    # Windows x64 JOBOBJECT_EXTENDED_LIMIT_INFORMATION; no child command until attached.
    if c.sizeof(c.c_void_p) != 8:
        raise OSError
    kernel = c.WinDLL("kernel32", use_last_error=True)
    kernel.CreateJobObjectW.restype = c.c_void_p
    job = c.c_void_p(kernel.CreateJobObjectW(None, None))
    limits = c.create_string_buffer(144)
    c.c_uint32.from_buffer(limits, 16).value = 0x2000  # JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE
    if not job or not kernel.SetInformationJobObject(job, 9, limits, c.sizeof(limits)) or not (
            kernel.AssignProcessToJobObject(job, c.c_void_p(int(process._handle)))):
        if job:
            kernel.CloseHandle(job)
        raise OSError
    return job


class Worker:
    def __init__(self, executable, monitor, bounds):
        self.serial = self.count = 0
        self.generation = secrets.token_hex(16)
        self.job = None
        self.deadline = None
        self.exited = threading.Event()
        self.proc = subprocess.Popen([str(executable)], stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                     stderr=subprocess.DEVNULL, creationflags=subprocess.CREATE_NO_WINDOW)
        try:
            self.job = lifetime_job(self.proc)
            threading.Thread(target=self.watch, daemon=True).start()
            kernel = c.WinDLL("kernel32")
            kernel.CreateEventW.restype = c.c_void_p
            self.gate = c.c_void_p(kernel.CreateEventW(None, True, False, None))
            duplicate = c.c_void_p()
            if not self.gate or not kernel.DuplicateHandle(
                    c.c_void_p(-1), self.gate, c.c_void_p(int(self.proc._handle)), c.byref(duplicate),
                    0x100000, False, 0):
                raise OSError
            self.width, self.height = self.send("prepare", "prepared", monitor, *bounds, duplicate.value)
            if not (0 < self.width <= 1280 and 0 < self.height <= 720 and not (self.width | self.height) % 2):
                raise ValueError
        except Exception:
            self.close()
            raise

    def block(self):
        if self.gate:
            c.windll.kernel32.SetEvent(self.gate)

    def allow(self):
        if not c.windll.kernel32.ResetEvent(self.gate):
            raise OSError

    def watch(self):
        while not self.exited.wait(.1):
            deadline = self.deadline
            if deadline and time.monotonic() > deadline:
                self.proc.kill()
                return

    def send(self, op, expected, *args, boundary=None):
        self.serial += 1
        self.deadline = time.monotonic() + (8 if op == "finalize" else 3)
        prefix = f"1 {self.generation} {self.serial} "
        command = prefix + f"{boundary or time.perf_counter_ns()} {op} " + " ".join(map(str, args))
        self.proc.stdin.write((command + "\n").encode("ascii"))
        self.proc.stdin.flush()
        response = self.proc.stdout.readline(512).decode("ascii").strip()
        if not response.startswith(prefix):
            raise ValueError("stale worker")
        reply, *values = response[len(prefix):].split()
        if reply != expected and not (op == "frame" and reply == "limit"):
            raise ValueError(f"worker {op}: {reply} {values[:1]}")
        self.full = reply == "limit"
        if op != "finalize":
            self.deadline = None
        return tuple(map(int, values))

    def finalize(self, path):
        size, duration, count = self.send("finalize", "finalized")
        if count != self.count or not 0 < size <= LIMIT or not 0 < duration <= 300000:
            raise ValueError
        data = self.proc.stdout.read(size)
        if len(data) != size or self.proc.wait(timeout=3):
            raise ValueError
        path.write_bytes(data)
        self.deadline = None
        return duration

    def close(self):
        self.exited.set()
        if getattr(self, "gate", None):
            c.windll.kernel32.CloseHandle(self.gate)
            self.gate = None
        if self.job:
            c.windll.kernel32.CloseHandle(self.job)
            self.job = None
        if self.proc.poll() is None:
            self.proc.kill()
        self.proc.wait(timeout=3)
        self.proc.stdin.close()
        self.proc.stdout.close()

def validate_mp4(data, stamps, width, height):
    """Check the single non-fragmented AVC track, bounds and presentation timeline."""
    import struct

    def u32(buf, pos):
        return struct.unpack_from(">I", buf, pos)[0]

    def only(buf, kind):
        pos, result = 0, None
        while pos < len(buf):
            n = u32(buf, pos)
            if n < 8 or pos + n > len(buf):
                raise ValueError
            if buf[pos + 4:pos + 8] == kind:
                if result is not None:
                    raise ValueError
                result = buf[pos+8:pos+n]
            pos += n
        if result is None:
            raise ValueError
        return result

    data = memoryview(data)
    if not stamps or len(data) > LIMIT or only(data, b"ftyp")[:4] == b"qt  " or not only(data, b"mdat"):
        raise ValueError
    track = only(only(data, b"moov"), b"trak")
    media = only(track, b"mdia")
    if only(media, b"hdlr")[8:12] != b"vide":
        raise ValueError
    mdhd = only(media, b"mdhd")
    scale = u32(mdhd, 20 if mdhd[0] else 12)
    table = only(only(media, b"minf"), b"stbl")
    formats = only(table, b"stsd")
    if (u32(formats, 4) != 1 or formats[12:16] != b"avc1"
            or struct.unpack_from(">HH", formats, 40) != (width, height)
            or u32(only(table, b"stsz"), 8) != len(stamps)):
        raise ValueError
    durations = only(table, b"stts")
    current = pos = 0
    if not scale or u32(durations, 4) > len(stamps):
        raise ValueError
    for i in range(u32(durations, 4)):
        n, ticks = struct.unpack_from(">II", durations, 8 + 8*i)
        if n + pos > len(stamps) or not ticks:
            raise ValueError
        for _ in range(n):
            if abs(stamps[pos] - current * 1000 / scale) > 5:
                raise ValueError
            pos += 1
            current += ticks
    if pos != len(stamps) or abs(current*1000/scale - stamps[-1] - 67) > 5:
        raise ValueError


class Video(Photos):
    kind = "video"
    max_gap = 200_000_000

    def __init__(self, *args):
        super().__init__(*args)
        self.gate_lock = threading.Lock()
        self.worker = None
        self.boundary = None
        self.segments = 0
        self.opened = False

    def status(self):
        return f"🔴 화면 {self.index + 1} 영상 녹화 중 · Pause · F8 / F10"

    def interrupt(self):
        with self.gate_lock:
            if not self.stop_event.is_set():
                self.boundary = time.perf_counter_ns()
            self.stop_event.set()
            if self.worker:
                self.worker.block()

    def run(self):
        try:
            if self.worker is None:
                path = approved_worker()
                if not path:
                    raise PermissionError
                self.worker = Worker(path, self.layout[self.index][1], self.bounds)
            self.check()
            worker = self.worker
            with self.gate_lock:
                if self.stop_event.is_set():
                    return
                worker.allow()
            verb = "resume" if self.segments else "start"
            if worker.send(verb, "capture_open") != (self.segments,):
                raise ValueError
            self.opened = True
            self.segments += 1
            while not self.stop_event.is_set():
                self.check()
                if self.stop_event.is_set():
                    break
                boundary = self._geometry()
                n, when, ms, submitted = worker.send("frame", "frame")
                if n != worker.count:
                    if (n != worker.count + 1 or not self.started <= when <= submitted <= time.perf_counter_ns()
                            or not 0 <= ms < 300000 or self.times and ms <= self.times[-1]):
                        raise ValueError
                    geo = self._geometry()
                    if geo and geo == boundary:
                        self.geometry[len(self.frames)] = dict(geo,pixels=[self.worker.width,self.worker.height])
                    self.frames.append((len(self.breaks), when))
                    self.times.append(ms)
                    worker.count = n
                if worker.full or ms >= 299865 or self.elapsed + time.perf_counter_ns() - self.started >= 300_000_000_000:
                    self.closed = True
                    self.interrupt()
                    self.close_segment()
                    self.prompt("장면 한도에 도달했습니다 · 동작 녹화 중 · F8 / F10")
                    return
                self.stop_event.wait(.028)
        except Exception:
            self.invalid = True
            self.dispose()
            self.prompt("장면을 저장하지 못했습니다 · 동작 녹화 중 · F8 / F10")

    def close_segment(self):
        if self.opened:
            if self.worker.send("pause", "capture_closed", boundary=self.boundary) != (self.segments - 1,):
                raise ValueError
            self.opened = False

    def halt(self):
        if not self.stop_event.is_set():
            self.interrupt()
        super().halt()
        try:
            if self.invalid:
                self.dispose()
            else:
                self.close_segment()
        except Exception:
            self.invalid = True
            self.dispose()

    def dispose(self):
        with self.gate_lock:
            worker, self.worker = self.worker, None
        if worker:
            try:
                worker.close()
            except OSError:
                self.invalid = True

    def pause(self):
        self.interrupt()
        self.prompt("장면을 정지하는 중 · F8 / F10")
        super().pause()
        self.breaks[-1] = self.times[-1] + 67 if self.times else 0

    def publish(self):
        try:
            worker = self.worker
            if not worker or worker.send("stop", "capture_closed") != (self.segments - 1,):
                raise ValueError
            duration = worker.finalize(self.part)
            validate_mp4(self.part.read_bytes(), self.times, worker.width, worker.height)
            self.check()
            self.store.publish(self.key, dict(kind=self.kind, times=self.times, breaks=self.breaks,
                                             duration=duration,geometry=self.geometry))
        finally:
            self.dispose()
