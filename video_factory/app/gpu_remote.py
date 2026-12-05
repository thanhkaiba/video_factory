"""Talking to the rented GPU's vf-gpu (gpubox/vf_gpu): the voice (VoxCPM2), the sounds (MMAudio) and speech
recognition (Whisper) run there instead of in an engine environment on this machine, and their files land exactly
where the local engines would have written them, so nothing after them changes.

Every job is asynchronous (RunPod's proxy cuts a request after ~100 s): POST gives an id, the job is polled, each file
is downloaded as soon as it is made. Files the jobs read (the owner's reference voices, a scene's picture or clip,
the speech of a video) are uploaded once, named by their sha256; the same file is never sent twice to one machine.
ComfyUI is reached through <base>/comfy with the same token (http.set_auth): see app/rent.py.
"""
from __future__ import annotations

import hashlib
import time
from pathlib import Path
from typing import Callable

from . import http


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

    def blob(self, path: Path) -> dict:
        """The file uploaded (once) -> {"blob": sha, "ext": ".wav"} to name it in a job."""
        path = Path(path)
        sha = sha256_file(path)
        ref = {"blob": sha, "ext": path.suffix.lower()}
        if sha in self._sent:
            return ref
        try:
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

    def drop(self, jid: str) -> None:
        try:
            http.request(f"{self.base}/jobs/{jid}", method="DELETE", headers=self.headers, timeout=30)
        except http.HttpError:
            pass   # its folder goes by itself after some hours


def _box() -> Box:
    from . import rent

    return rent.box()


# ---------------------------------------------------------------- the jobs the app's engines would have run here
def tts(job: dict, tick: Callable[[int], None], log=None) -> dict:
    """VoxCPM2 on the rented GPU. `job` is the very job app/pipeline/tts::_voxcpm_synth builds for voxcpm_worker.py
    ({"refs": {key: {"wav", "text"}}, "items": [{"out", "ref", "parts"}], "cfg_value", "steps"}); each item's wav is
    written to its "out" and tick(n) is called as the first n are there, as the local worker does."""
    box = _box()
    refs = {k: {**box.blob(Path(r["wav"])), "text": str(r.get("text") or "")} for k, r in job["refs"].items()}
    items = [{"name": f"{i:04d}.wav", "ref": it["ref"], "parts": list(it["parts"])} for i, it in enumerate(job["items"])]
    jid = box.submit("tts", {"refs": refs, "items": items, "cfg_value": job.get("cfg_value", 2.0), "steps": job.get("steps", 10)})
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
    _note("tts", secs, stats)
    if log:
        log(f"VoxCPM2 trên GPU thuê: {len(items)} câu, {audio:.0f} s giọng đọc trong {secs:.0f} s (RTF {stats['rtf']}).")
    return stats


def sfx(items: list[dict], variant: str, steps: int = 25, cfg: float = 4.5) -> dict:
    """MMAudio on the rented GPU. `items` as app/pipeline/sfx::mm_run gets them ({key, prompt, negative, seconds, seed,
    video, image, out}); each sound made is written to its "out"; returns the worker's {key: {"ok"} | {"error"}}."""
    box = _box()
    spec_items = []
    for it in items:
        row = {k: it.get(k) for k in ("key", "prompt", "negative", "seconds", "seed")}
        for slot in ("video", "image"):
            p = Path(str(it.get(slot) or ""))
            row[slot] = box.blob(p) if it.get(slot) and p.is_file() else None
        spec_items.append(row)
    t0 = time.time()
    jid = box.submit("sfx", {"variant": variant, "steps": steps, "cfg": cfg, "items": spec_items})
    j = box.wait(jid)
    res = dict(j.get("result") or {})
    for it in items:
        if (res.get(str(it["key"])) or {}).get("ok"):
            box.fetch(jid, f"{it['key']}.wav", Path(it["out"]))
    box.drop(jid)
    _note("sfx", float(j.get("seconds") or time.time() - t0), {"items": len(items)})
    return res


def align(audio: Path, lang: str, model: str = "large-v3", tick: Callable[[int], None] = lambda n: None) -> dict:
    """faster-whisper on the rented GPU: 16 kHz mono wav -> {"language", "segments": [{start, end, text}]}."""
    box = _box()
    jid = box.submit("align", {"audio": box.blob(Path(audio)), "lang": lang or "", "model": model})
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
