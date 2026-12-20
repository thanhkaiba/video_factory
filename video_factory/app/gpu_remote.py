"""Talking to the rented GPU's vf-gpu (gpubox/vf_gpu): the voice (VoxCPM2), the sounds (MMAudio) and speech
recognition (Whisper) run there instead of in an engine environment on this machine, and their files land exactly
where the local engines would have written them, so nothing after them changes.

Every job is asynchronous (RunPod's proxy cuts a request after ~100 s): POST gives an id, the job is polled, each file
is downloaded as soon as it is made. Files the jobs read (the owner's reference voices, a scene's picture or clip,
the speech of a video) are uploaded once, named by their sha256; the same file is never sent twice to one machine.
ComfyUI is reached through <base>/comfy with the same token (http.set_auth): see app/rent.py.

Every job carries a key computed from what it asks (app/r2.py job_key). Before sending one, the app asks the machine
whether it has that key already (a job sent before this PC lost its answer: it is waited for, not sent twice), then
the work bucket on R2 (the machine copies every result there: a job done before a power cut is downloaded, not paid
for again).
"""
from __future__ import annotations

import hashlib
import json
import time
from pathlib import Path
from typing import Callable

from . import http, r2


class GpuError(RuntimeError):
    pass


def sha256_file(p: Path) -> str:
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


class Box:
    """One rented machine: its address and the token of this rental."""

    def __init__(self, base: str, token: str, poll: float = 2.0):
        self.base = base.rstrip("/")
        self.token = token
        self.poll = poll
        self._sent: set[str] = set()

    @property
    def headers(self) -> dict:
        return {"Authorization": f"Bearer {self.token}"}

    def _get(self, path: str, timeout: float = 30, tries: int = 6):
        """GET with a few retries: the provider's proxy drops a request now and then."""
        for k in range(tries):
            try:
                return http.get_json(self.base + path, headers=self.headers, timeout=timeout)
            except http.HttpError as e:
                if "HTTP 4" in str(e) or k == tries - 1:
                    raise GpuError(f"GPU thuê: {e}") from e
                time.sleep(min(30, 2 * (k + 1)))
        raise GpuError("unreachable")

    def health(self, timeout: float = 15) -> dict:
        return http.get_json(self.base + "/health", headers=self.headers, timeout=timeout)

    def blob(self, path: Path, sha: str = "", known_missing: bool = False) -> dict:
        """The file uploaded (once) -> {"blob": sha, "ext": ".wav"} to name it in a job. `sha`: its hash when the
        caller has it; `known_missing`: the machine said it lacks it (no HEAD asked first)."""
        path = Path(path)
        sha = sha or sha256_file(path)
        ref = {"blob": sha, "ext": path.suffix.lower()}
        if sha in self._sent:
            return ref
        try:
            if known_missing:
                raise http.HttpError("HTTP 404 (said missing)")
            http.request(f"{self.base}/blobs/{sha}", method="HEAD", headers=self.headers, timeout=30)
        except http.HttpError as e:
            if "HTTP 404" not in str(e):
                raise GpuError(f"GPU thuê: {e}") from e
            try:
                http.request(f"{self.base}/blobs/{sha}", method="PUT", body=path.read_bytes(),
                             headers={**self.headers, "Content-Type": "application/octet-stream"}, timeout=600)
            except http.HttpError as e2:
                raise GpuError(f"GPU thuê: không gửi được {path.name}: {e2}") from e2
        self._sent.add(sha)
        return ref

    def missing(self, shas: list[str]) -> list[str] | None:
        """Which of these files the machine lacks, asked once (None: it cannot say - an older app; ask file by file)."""
        try:
            got = http.post_json(f"{self.base}/blobs/missing", body={"shas": list(shas)}, headers=self.headers, timeout=60)
            self._sent.update(set(shas) - set(got.get("missing") or []))
            return list(got.get("missing") or [])
        except http.HttpError:
            return None

    def submit(self, kind: str, spec: dict) -> str:
        try:
            return str(http.post_json(f"{self.base}/jobs/{kind}", body=spec, headers=self.headers, timeout=60)["id"])
        except http.HttpError as e:
            raise GpuError(f"GPU thuê từ chối việc {kind}: {e}") from e

    def wait(self, jid: str, on_progress: Callable[[dict], None] | None = None, timeout: float = 3 * 3600) -> dict:
        end = time.time() + timeout
        while True:
            j = self._get(f"/jobs/{jid}")
            if on_progress:
                on_progress(j)
            if j.get("status") == "done":
                return j
            if j.get("status") == "error":
                raise GpuError(f"GPU thuê: {j.get('kind') or ''} lỗi: {j.get('error') or 'không rõ'}")
            if time.time() > end:
                raise GpuError(f"GPU thuê: việc {jid} chạy quá {timeout / 60:.0f} phút")
            time.sleep(self.poll)

    def fetch(self, jid: str, name: str, dest: Path) -> Path:
        dest = Path(dest)
        tmp = dest.with_name(dest.name + ".dl")
        try:
            tmp.write_bytes(http.request(f"{self.base}/jobs/{jid}/files/{name}", headers=self.headers, timeout=600))
        except http.HttpError as e:
            raise GpuError(f"GPU thuê: không tải về được {name}: {e}") from e
        tmp.replace(dest)
        return dest

    def by_key(self, key: str) -> str | None:
        """The id of the job this machine already has under `key` (sent before this PC lost its answer), or None."""
        try:
            j = http.get_json(f"{self.base}/keys/job/{key}", headers=self.headers, timeout=30)
            return str(j.get("id") or "") or None
        except http.HttpError:
            return None

    def drop(self, jid: str) -> None:
        try:
            http.request(f"{self.base}/jobs/{jid}", method="DELETE", headers=self.headers, timeout=30)
        except http.HttpError:
            pass   # its folder goes by itself after some hours


def _marked(kind: str):
    """The rented machine is shown doing this while the call runs (rent.doing)."""
    def wrap(fn):
        import functools

        @functools.wraps(fn)
        def run(*a, **k):
            from . import rent

            if k.get("box") is not None:   # another of the owner's machines (app/peerjob.py), not the rented one
                return fn(*a, **k)
            with rent.doing(kind):
                return fn(*a, **k)
        return run
    return wrap


def ref(path: Path) -> dict:
    """How a job names a file: {"blob": sha256, "ext"} (uploaded later, only when the job is really sent)."""
    path = Path(path)
    return {"blob": sha256_file(path), "ext": path.suffix.lower()}


def _saved(kind: str, spec: dict) -> tuple[str, dict | None]:
    """The job's key, and its result when the work bucket on R2 already has it (made before this PC lost the
    machine). Asked before any machine is rented: a batch picked up after a power cut rents nothing for it."""
    key = r2.job_key(kind, spec)
    raw = r2.get(f"job/{key}/result.json")
    if raw is not None:
        try:
            return key, json.loads(raw)
        except ValueError:
            pass
    return key, None


def _send(kind: str, spec: dict, key: str, files: list[Path], box: Box | None = None) -> tuple[Box, str]:
    """The job on the machine: the one it has under this key already (sent before this PC lost its answer), or sent
    now with its files uploaded first. `box`: another of the owner's machines (app/peerjob.py), else the rented one."""
    box = box or _box()
    jid = box.by_key(key)
    if jid:
        return box, jid
    for p in files:
        box.blob(p)
    return box, box.submit(kind, {**spec, "key": key})


def _saved_file(key: str, name: str, dest: Path) -> Path:
    data = r2.get(f"job/{key}/{name}")
    if data is None:
        raise GpuError(f"GPU thuê: {name} không có trên R2")
    dest = Path(dest)
    tmp = dest.with_name(dest.name + ".dl")
    tmp.write_bytes(data)
    tmp.replace(dest)
    return dest


def _box() -> Box:
    from . import rent

    return rent.box()


# ---------------------------------------------------------------- the jobs the app's engines would have run here
@_marked("tts")
def tts(job: dict, tick: Callable[[int], None], log=None, box: Box | None = None) -> dict:
    """VoxCPM2 on the rented GPU (or, with `box`, on another of the owner's machines). `job` is the very job
    app/pipeline/tts::_voxcpm_synth builds for voxcpm_worker.py ({"refs": {key: {"wav", "text"}}, "items": [{"out",
    "ref", "parts"}], "cfg_value", "steps"}); each item's wav is written to its "out" and tick(n) is called as the first
    n are there, as the local worker does."""
    files = [Path(r["wav"]) for r in job["refs"].values()]
    refs = {k: {**ref(Path(r["wav"])), "text": str(r.get("text") or "")} for k, r in job["refs"].items()}
    items = [{"name": f"{i:04d}.wav", "ref": it["ref"], "parts": list(it["parts"])} for i, it in enumerate(job["items"])]
    spec = {"refs": refs, "items": items, "cfg_value": job.get("cfg_value", 2.0), "steps": job.get("steps", 10)}
    key, saved = _saved("tts", spec) if box is None else (r2.job_key("tts", spec), None)
    if saved is not None:   # read before this PC lost the machine: from R2
        for i, it in enumerate(items):
            _saved_file(key, it["name"], Path(job["items"][i]["out"]))
            tick(i + 1)
        if log:
            log(f"VoxCPM2: {len(items)} câu đã đọc trên GPU thuê trước đó, lấy lại từ R2.")
        return {"items": len(items), "from_r2": True}
    box, jid = _send("tts", spec, key, files, box)
    got = 0

    def pull(j: dict) -> None:
        nonlocal got
        upto = len(items) if j.get("status") == "done" else int(j.get("done") or 0)
        while got < upto:
            box.fetch(jid, items[got]["name"], Path(job["items"][got]["out"]))
            got += 1
            tick(got)

    t0 = time.time()
    j = box.wait(jid, pull)
    pull(j)
    box.drop(jid)
    secs = float(j.get("seconds") or time.time() - t0)
    audio = sum(_wav_seconds(Path(it["out"])) for it in job["items"])
    stats = {"items": len(items), "seconds": round(secs, 1), "audio_seconds": round(audio, 1), "rtf": round(secs / audio, 3) if audio else None}
    where = f"máy {box.peer}" if getattr(box, "peer", "") else "GPU thuê"
    if not getattr(box, "peer", ""):
        _note("tts", secs, stats)
    if log:
        log(f"VoxCPM2 trên {where}: {len(items)} câu, {audio:.0f} s giọng đọc trong {secs:.0f} s (RTF {stats['rtf']}).")
    return stats


@_marked("sfx")
def sfx(items: list[dict], variant: str, steps: int = 25, cfg: float = 4.5, box: Box | None = None) -> dict:
    """MMAudio on the rented GPU. `items` as app/pipeline/sfx::mm_run gets them ({key, prompt, negative, seconds, seed,
    video, image, out}); each sound made is written to its "out"; returns the worker's {key: {"ok"} | {"error"}}."""
    spec_items, files = [], []
    for it in items:
        row = {k: it.get(k) for k in ("key", "prompt", "negative", "seconds", "seed")}
        for slot in ("video", "image"):
            p = Path(str(it.get(slot) or ""))
            if it.get(slot) and p.is_file():
                row[slot] = ref(p)
                files.append(p)
            else:
                row[slot] = None
        spec_items.append(row)
    spec = {"variant": variant, "steps": steps, "cfg": cfg, "items": spec_items}
    key, saved = _saved("sfx", spec) if box is None else (r2.job_key("sfx", spec), None)
    if saved is not None:
        res = dict(saved)
        for it in items:
            if (res.get(str(it["key"])) or {}).get("ok"):
                _saved_file(key, f"{it['key']}.wav", Path(it["out"]))
        return res
    t0 = time.time()
    box, jid = _send("sfx", spec, key, files, box)
    j = box.wait(jid)
    res = dict(j.get("result") or {})
    for it in items:
        if (res.get(str(it["key"])) or {}).get("ok"):
            box.fetch(jid, f"{it['key']}.wav", Path(it["out"]))
    box.drop(jid)
    if not getattr(box, "peer", ""):
        _note("sfx", float(j.get("seconds") or time.time() - t0), {"items": len(items)})
    return res


def listen(items: list[dict], box: Box) -> dict:
    """CLAP on another of the owner's machines (app/peerjob.py): items as app/pipeline/sfx::listen gets them ({key, path,
    want, ambience}) -> {key: {p, cos} | {error}}."""
    files, rows = [], []
    for it in items:
        p = Path(it["path"])
        files.append(p)
        rows.append({"key": str(it["key"]), "audio": ref(p), "want": str(it.get("want") or ""), "ambience": bool(it.get("ambience"))})
    spec = {"items": rows}
    box, jid = _send("listen", spec, r2.job_key("listen", spec), files, box)
    j = box.wait(jid, timeout=3600)
    box.drop(jid)
    return dict(j.get("result") or {})


def music(prompt: str, mood: str, seconds: float, out: Path, box: Box, seed: int | None = None, stretches: list | None = None) -> Path:
    """ACE-Step on another of the owner's machines (app/peerjob.py): the same call as app/pipeline/music::generate,
    made there with its own ComfyUI; the track lands at `out`."""
    spec = {"prompt": prompt, "mood": mood, "seconds": float(seconds), "seed": seed, "stretches": stretches}
    box, jid = _send("music", spec, r2.job_key("music", spec), [], box)
    box.wait(jid, timeout=3 * 3600)
    box.fetch(jid, "music.mp3", Path(out))
    box.drop(jid)
    return Path(out)


@_marked("align")
def align(audio: Path, lang: str, model: str = "large-v3", tick: Callable[[int], None] = lambda n: None) -> dict:
    """faster-whisper on the rented GPU: 16 kHz mono wav -> {"language", "segments": [{start, end, text}]}."""
    spec = {"audio": ref(Path(audio)), "lang": lang or "", "model": model}
    key, saved = _saved("align", spec)
    if saved is not None:
        return dict(saved)
    box, jid = _send("align", spec, key, [Path(audio)])
    seen = {"n": -1}

    def prog(j: dict) -> None:
        n = int(j.get("done") or 0)
        if n != seen["n"]:
            seen["n"] = n
            tick(n)

    t0 = time.time()
    j = box.wait(jid, prog)
    box.drop(jid)
    _note("align", float(j.get("seconds") or time.time() - t0), {"audio_seconds": round(_wav_seconds(Path(audio)), 1)})
    return dict(j.get("result") or {})


def _wav_seconds(p: Path) -> float:
    import wave

    try:
        with wave.open(str(p), "rb") as w:
            return w.getnframes() / float(w.getframerate() or 1)
    except (OSError, EOFError, wave.Error):
        return 0.0


def _note(kind: str, seconds: float, extra: dict | None = None) -> None:
    try:
        from . import rent

        rent.note(kind, seconds, extra)
    except Exception:  # noqa: BLE001 - the numbers are for the owner's records, never a reason to fail
        pass
