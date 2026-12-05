"""Uploaded files (by content hash) and asynchronous jobs.

Every piece of work is a job: POST gives its id at once, GET /jobs/<id> says how far it is, the files it made are
downloaded one by one. RunPod's HTTPS proxy cuts any request after about 100 s and a clip takes minutes, so nothing
waits inside a request.

Jobs run one at a time per lane: the "gpu" lane (voice, sounds, speech recognition: they share the card with ComfyUI)
and the "io" lane (pulling more models). A job's folder holds its inputs and outputs and is removed some hours after it
finished, or as soon as the app says it has what it needs (DELETE).
"""
from __future__ import annotations

import hashlib
import json
import queue
import re
import shutil
import threading
import time
import traceback
import uuid
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable

SHA_RE = re.compile(r"^[0-9a-f]{64}$")
NAME_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,120}$")
EXT_RE = re.compile(r"^\.[A-Za-z0-9]{1,8}$")


class JobError(ValueError):
    """A request that cannot become a job (unknown kind, a file not uploaded, a bad name): HTTP 400."""


class BlobStore:
    """Files the app uploads once and names by their sha256 (reference voices, pictures, clips, speech)."""

    def __init__(self, root: Path, max_bytes: int = 2048 * 1024 * 1024):
        self.root = Path(root)
        self.root.mkdir(parents=True, exist_ok=True)
        self.max_bytes = max_bytes

    def path(self, sha: str) -> Path:
        if not SHA_RE.match(sha or ""):
            raise JobError(f"not a sha256: {sha!r}")
        return self.root / sha

    def has(self, sha: str) -> bool:
        try:
            return self.path(sha).is_file()
        except JobError:
            return False

    def size(self, sha: str) -> int:
        return self.path(sha).stat().st_size

    def begin(self, sha: str) -> "BlobWriter":
        return BlobWriter(self, sha)


class BlobWriter:
    """Writes an upload to a temporary file and keeps it only when its hash is the one it was sent under."""

    def __init__(self, store: BlobStore, sha: str):
        self.store, self.sha = store, sha
        self.dest = store.path(sha)
        self.tmp = store.root / f".{sha}.{uuid.uuid4().hex}.part"
        self.h = hashlib.sha256()
        self.n = 0
        self.f = open(self.tmp, "wb")

    def write(self, chunk: bytes) -> None:
        self.n += len(chunk)
        if self.n > self.store.max_bytes:
            self.abort()
            raise JobError("file too large")
        self.h.update(chunk)
        self.f.write(chunk)

    def finish(self) -> int:
        self.f.close()
        if self.h.hexdigest() != self.sha:
            self.tmp.unlink(missing_ok=True)
            raise JobError("the file's sha256 is not the one in the address")
        self.tmp.replace(self.dest)
        return self.n

    def abort(self) -> None:
        try:
            self.f.close()
        finally:
            self.tmp.unlink(missing_ok=True)


@dataclass
class Ctx:
    """What an engine gets to run one job."""

    job_id: str
    work: Path                       # scratch space of this job
    out: Path                        # files put here can be downloaded (GET /jobs/<id>/files/<name>)
    blobs: BlobStore
    progress: Callable[[int], None]  # how many items are done
    cancelled: Callable[[], bool]

    def blob(self, ref: dict | str, ext: str = "") -> Path:
        """The uploaded file `ref` ({"blob": sha, "ext": ".wav"} or a bare sha) as a path with its extension (some
        readers go by the extension): a link in the job's folder."""
        if isinstance(ref, dict):
            sha, ext = str(ref.get("blob") or ""), str(ref.get("ext") or ext)
        else:
            sha = str(ref)
        src = self.blobs.path(sha)
        if not src.is_file():
            raise JobError(f"file {sha[:12]} was not uploaded")
        if ext and not EXT_RE.match(ext):
            raise JobError(f"bad extension {ext!r}")
        link = self.work / "in" / (sha + ext.lower())
        link.parent.mkdir(parents=True, exist_ok=True)
        if not link.exists():
            try:
                link.symlink_to(src)
            except OSError:
                shutil.copyfile(src, link)
        return link


class Engine:
    """One kind of job. plan() checks a request before it is queued (and says how many items it has); run() does it,
    writes its files to ctx.out and returns what the app reads back (JSON)."""

    kind = ""
    lane = "gpu"

    def plan(self, spec: dict, blobs: BlobStore) -> int:
        return 1

    def run(self, spec: dict, ctx: Ctx) -> dict:
        raise NotImplementedError


def need_blobs(refs, blobs: BlobStore) -> None:
    """Every {"blob": sha} named in `refs` must have been uploaded."""
    missing = []
    for r in refs:
        if not r:
            continue
        sha = str(r.get("blob") if isinstance(r, dict) else r)
        if not blobs.has(sha):
            missing.append(sha[:12])
    if missing:
        raise JobError("files not uploaded: " + ", ".join(missing[:5]))


@dataclass
class Job:
    id: str
    kind: str
    spec: dict
    total: int
    status: str = "queued"           # queued | running | done | error
    done: int = 0
    error: str = ""
    result: dict = field(default_factory=dict)
    created: float = field(default_factory=time.time)
    started: float = 0.0
    finished: float = 0.0
    dir: Path | None = None

    def files(self) -> list[str]:
        out = self.dir / "out" if self.dir else None
        return sorted(p.name for p in out.iterdir() if p.is_file()) if out and out.is_dir() else []

    def view(self) -> dict:
        return {"id": self.id, "kind": self.kind, "status": self.status, "done": self.done, "total": self.total,
                "error": self.error, "result": self.result if self.status == "done" else {}, "files": self.files(),
                "created": self.created, "started": self.started, "finished": self.finished,
                "seconds": round((self.finished or time.time()) - self.started, 2) if self.started else 0.0}


class JobStore:
    def __init__(self, root: Path, engines: dict[str, Engine], blobs: BlobStore, keep_hours: float = 6.0,
                 before_gpu: Callable[[], None] | None = None, log: Callable[[str], None] = print,
                 on_done: Callable[["Job"], None] | None = None):
        self.root = Path(root)
        self.root.mkdir(parents=True, exist_ok=True)
        self.engines = engines
        self.blobs = blobs
        self.keep = keep_hours * 3600
        self.before_gpu = before_gpu
        self.on_done = on_done   # a finished job's files go to R2 (backup.py)
        self.log = log
        self._jobs: dict[str, Job] = {}
        self._lock = threading.Lock()
        self._queues: dict[str, queue.Queue] = {}
        self._threads: list[threading.Thread] = []
        self._cancel: set[str] = set()

    # ------------------------------------------------------------------ requests
    def submit(self, kind: str, spec: dict) -> Job:
        eng = self.engines.get(kind)
        if eng is None:
            raise KeyError(kind)
        if not isinstance(spec, dict):
            raise JobError("the job must be a JSON object")
        total = int(eng.plan(spec, self.blobs))
        jid = uuid.uuid4().hex[:16]
        job = Job(id=jid, kind=kind, spec=spec, total=total, dir=self.root / jid)
        (job.dir / "out").mkdir(parents=True, exist_ok=True)
        (job.dir / "spec.json").write_text(json.dumps(spec, ensure_ascii=False), encoding="utf-8")
        with self._lock:
            self._jobs[jid] = job
        self._lane(eng.lane).put(jid)
        return job

    def get(self, jid: str) -> Job | None:
        with self._lock:
            return self._jobs.get(jid)

    def all(self) -> list[Job]:
        with self._lock:
            return list(self._jobs.values())

    def file(self, jid: str, name: str) -> Path | None:
        job = self.get(jid)
        if not job or not NAME_RE.match(name or "") or not job.dir:
            return None
        p = job.dir / "out" / name
        return p if p.is_file() else None

    def drop(self, jid: str) -> bool:
        """The app has what it needs: the job's folder goes (a job still running is stopped first)."""
        job = self.get(jid)
        if not job:
            return False
        self._cancel.add(jid)
        if job.status in ("done", "error"):
            self._remove(job)
        return True

    def find_key(self, key: str) -> Job | None:
        """The job asked for under this key (the newest), if this pod has it: the app, back after losing its answer,
        waits for it instead of asking twice."""
        if not key:
            return None
        rows = [j for j in self.all() if str(j.spec.get("key") or "") == key and j.status != "error"]
        return max(rows, key=lambda j: j.created) if rows else None

    def busy(self) -> bool:
        return any(j.status in ("queued", "running") for j in self.all())

    def counts(self) -> dict:
        out: dict[str, int] = {}
        for j in self.all():
            out[j.status] = out.get(j.status, 0) + 1
        return out

    # ------------------------------------------------------------------ running
    def _lane(self, lane: str) -> queue.Queue:
        with self._lock:
            q = self._queues.get(lane)
            if q is None:
                q = self._queues[lane] = queue.Queue()
                t = threading.Thread(target=self._loop, args=(lane, q), daemon=True, name=f"jobs-{lane}")
                self._threads.append(t)
                t.start()
            return q

    def _loop(self, lane: str, q: queue.Queue) -> None:
        while True:
            jid = q.get()
            job = self.get(jid)
            if job is None:
                continue
            if jid in self._cancel:
                self._finish(job, "error", "cancelled")
                self._remove(job)
                continue
            self.run_one(job, lane)
            if jid in self._cancel:
                self._remove(job)

    def run_one(self, job: Job, lane: str = "gpu") -> None:
        eng = self.engines[job.kind]
        job.status, job.started = "running", time.time()
        ctx = Ctx(job_id=job.id, work=job.dir / "work", out=job.dir / "out", blobs=self.blobs,
                  progress=lambda n, j=job: setattr(j, "done", max(j.done, min(int(n), j.total or int(n)))),
                  cancelled=lambda j=job: j.id in self._cancel)
        ctx.work.mkdir(parents=True, exist_ok=True)
        try:
            if lane == "gpu" and self.before_gpu:
                try:
                    self.before_gpu()
                except Exception as e:  # noqa: BLE001 - freeing ComfyUI's memory is a courtesy, not a condition
                    self.log(f"[jobs] could not free ComfyUI memory: {e}")
            result = eng.run(job.spec, ctx) or {}
            job.result = result
            job.done = job.total
            self._finish(job, "done")
            if self.on_done:
                try:
                    self.on_done(job)
                except Exception as e:  # noqa: BLE001 - the copy to R2 is a safety net, never a reason to fail the job
                    self.log(f"[jobs] backup of {job.id} failed: {e}")
        except Exception as e:  # noqa: BLE001 - one job failing never stops the lane
            self.log(f"[jobs] {job.kind} {job.id} failed: {e}\n{traceback.format_exc()[-1500:]}")
            self._finish(job, "error", f"{type(e).__name__}: {str(e)[:1500]}")
        finally:
            shutil.rmtree(ctx.work, ignore_errors=True)

    def _finish(self, job: Job, status: str, error: str = "") -> None:
        job.status, job.error, job.finished = status, error, time.time()

    def _remove(self, job: Job) -> None:
        with self._lock:
            self._jobs.pop(job.id, None)
        if job.dir:
            shutil.rmtree(job.dir, ignore_errors=True)
        self._cancel.discard(job.id)

    def cleanup(self, now: float | None = None) -> int:
        """Jobs finished more than keep_hours ago are removed (a pod lives a few hours; this keeps its disk free)."""
        now = now or time.time()
        old = [j for j in self.all() if j.status in ("done", "error") and j.finished and now - j.finished > self.keep]
        for j in old:
            self._remove(j)
        return len(old)
