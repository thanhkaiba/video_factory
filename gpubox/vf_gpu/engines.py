"""The engines vf-gpu runs, each through the very worker script the app runs at home (video_factory/engine_workers),
in its own Python environment, so a voice or a sound made here is made exactly as it would be on the owner's PC.

  tts    VoxCPM2 reading the owner's voices (voxcpm_worker.py; the job built by app/pipeline/tts::_voxcpm_synth)
  sfx    MMAudio sounds from a scene's picture or clip (mmaudio_worker.py; the job of app/pipeline/sfx::mm_run)
  align  faster-whisper speech recognition with word times (vietsub_worker.py "transcribe")
  pull   more models from R2 on a pod that is already up (pull.py)

Requests name uploaded files by hash ({"blob": sha, "ext": ".wav"}) and outputs by a plain file name; the paths the
workers want are made here.
"""
from __future__ import annotations

import glob
import json
import os
import subprocess
import threading
from pathlib import Path

from .jobs import NAME_RE, BlobStore, Ctx, Engine, JobError, need_blobs
from .settings import Settings


def run_worker(python: str, script: Path, job: dict, ctx: Ctx, *, env: dict | None = None, cwd: Path | None = None,
               timeout: float = 3600, done_is_percent: bool = False) -> None:
    """Run one worker over a job file. Workers print "DONE <n>" as they go (items finished, or a percentage)."""
    job_file = ctx.work / "job.json"
    job_file.write_text(json.dumps(job, ensure_ascii=False), encoding="utf-8")
    if not Path(python).exists():
        raise RuntimeError(f"engine environment missing: {python}")
    p = subprocess.Popen([python, str(script), str(job_file)], stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                         stderr=subprocess.STDOUT, text=True, encoding="utf-8", errors="replace",
                         env={**os.environ, "PYTHONIOENCODING": "utf-8", "PYTHONUNBUFFERED": "1", **(env or {})},
                         cwd=str(cwd) if cwd else None)
    killer = threading.Timer(timeout, p.kill)
    killer.daemon = True
    killer.start()
    tail: list[str] = []
    try:
        for line in p.stdout:
            line = line.strip()
            if line.startswith("DONE "):
                try:
                    ctx.progress(int(line.split()[1]))
                except ValueError:
                    pass
            elif line:
                print(f"[{script.stem}] {line}", flush=True)
                tail = (tail + [line])[-15:]
            if ctx.cancelled():
                p.kill()
                break
        p.wait()
    finally:
        killer.cancel()
        if p.poll() is None:
            p.kill()
    if ctx.cancelled():
        raise RuntimeError("cancelled")
    if p.returncode != 0:
        raise RuntimeError(f"{script.name} exited with {p.returncode}: " + " | ".join(tail)[-800:])


def _name(n) -> str:
    n = str(n or "")
    if not NAME_RE.match(n) or "/" in n or "\\" in n:
        raise JobError(f"bad file name {n!r}")
    return n


class TtsEngine(Engine):
    """spec = {"refs": {"<voice>/<feeling>": {"blob", "ext", "text"}}, "cfg_value": 2.0, "steps": 10,
               "items": [{"name": "0001.wav", "ref": "<voice>/<feeling>", "parts": ["..."]}]}
    A ref with no text is cloned from its sound alone, and then an instruction in brackets at the start of a part,
    "(sad, crying)...", sets how the line is said: a voice's nine feelings made from one recording."""

    kind = "tts"

    def __init__(self, s: Settings):
        self.s = s

    def plan(self, spec: dict, blobs: BlobStore) -> int:
        refs, items = spec.get("refs"), spec.get("items")
        if not isinstance(refs, dict) or not isinstance(items, list) or not items:
            raise JobError("tts needs refs and items")
        for it in items:
            _name(it.get("name"))
            if it.get("ref") not in refs or not isinstance(it.get("parts"), list):
                raise JobError("each item needs a known ref and its parts")
        need_blobs(refs.values(), blobs)
        return len(items)

    def run(self, spec: dict, ctx: Ctx) -> dict:
        refs = {k: {"wav": str(ctx.blob(r, ".wav")), "text": str(r.get("text") or "")} for k, r in spec["refs"].items()}
        items = [{"out": str(ctx.out / _name(it["name"])), "ref": it["ref"], "parts": [str(x) for x in it["parts"]]} for it in spec["items"]]
        job = {"model_dir": str(self.s.voxcpm_model), "refs": refs, "items": items,
               "cfg_value": float(spec.get("cfg_value") or 2.0), "steps": int(spec.get("steps") or 10), "optimize": bool(spec.get("optimize", False))}
        run_worker(self.s.voxcpm_python, self.s.workers_dir / "voxcpm_worker.py", job, ctx, timeout=600 + 120 * len(items))
        return {"files": [Path(i["out"]).name for i in items]}


class SfxEngine(Engine):
    """spec = {"variant": "large_44k_v2", "steps": 25, "cfg": 4.5,
               "items": [{"key", "prompt", "negative", "seconds", "seed", "video": {"blob", "ext"} | null, "image": ... }]}
    Each sound comes back as <key>.wav; the result is the worker's {key: {"ok"} | {"error"}}."""

    kind = "sfx"

    def __init__(self, s: Settings):
        self.s = s

    def plan(self, spec: dict, blobs: BlobStore) -> int:
        items = spec.get("items")
        if not isinstance(items, list) or not items:
            raise JobError("sfx needs items")
        for it in items:
            _name(f"{it.get('key')}.wav")
        need_blobs([it.get("video") for it in items] + [it.get("image") for it in items], blobs)
        return len(items)

    def run(self, spec: dict, ctx: Ctx) -> dict:
        items = []
        for it in spec["items"]:
            key = str(it["key"])
            items.append({"key": key, "prompt": str(it.get("prompt") or ""), "negative": str(it.get("negative") or ""),
                          "seconds": float(it.get("seconds") or 8.0), "seed": int(it.get("seed") or 1),
                          "video": str(ctx.blob(it["video"], ".mp4")) if it.get("video") else "",
                          "image": str(ctx.blob(it["image"], ".png")) if it.get("image") else "",
                          "out": str(ctx.out / _name(f"{key}.wav"))})
        result = ctx.work / "result.json"
        home = self.s.mmaudio_home
        home.mkdir(parents=True, exist_ok=True)
        job = {"home": str(home), "variant": spec.get("variant") or "large_44k_v2", "steps": int(spec.get("steps") or 25),
               "cfg": float(spec.get("cfg") or 4.5), "items": items, "result": str(result)}
        run_worker(self.s.mmaudio_python, self.s.workers_dir / "mmaudio_worker.py", job, ctx, cwd=home,
                   env={"HF_HOME": str(home / "hf")}, timeout=1200 + 90 * len(items))
        return json.loads(result.read_text(encoding="utf-8"))


def cuda_libs(python: str) -> str:
    """faster-whisper (CTranslate2) finds cuBLAS and cuDNN only on LD_LIBRARY_PATH: the pip-installed copies of its env."""
    site = glob.glob(str(Path(python).parent.parent / "lib" / "python3*" / "site-packages" / "nvidia" / "*" / "lib"))
    return os.pathsep.join(site + [os.environ.get("LD_LIBRARY_PATH", "")]).strip(os.pathsep)


class AlignEngine(Engine):
    """spec = {"audio": {"blob", "ext": ".wav"}, "lang": "" | "ru" | ..., "model": "small" | "large-v3"}
    The audio is 16 kHz mono 16-bit wav (as the app makes it). Result: {"language", "segments": [{start, end, text}]},
    the segments cut to subtitle size with the time of each word (vietsub_worker.py)."""

    kind = "align"

    def __init__(self, s: Settings):
        self.s = s

    def plan(self, spec: dict, blobs: BlobStore) -> int:
        if not isinstance(spec.get("audio"), dict):
            raise JobError("align needs audio")
        need_blobs([spec["audio"]], blobs)
        return 100

    def run(self, spec: dict, ctx: Ctx) -> dict:
        result = ctx.work / "result.json"
        job = {"mode": "transcribe", "audio": str(ctx.blob(spec["audio"], ".wav")), "lang": str(spec.get("lang") or ""),
               "model": str(spec.get("model") or "large-v3"), "models": str(self.s.whisper_models), "result": str(result)}
        run_worker(self.s.whisper_python, self.s.workers_dir / "vietsub_worker.py", job, ctx,
                   env={"LD_LIBRARY_PATH": cuda_libs(self.s.whisper_python), "HF_HOME": str(self.s.whisper_models / "hf")}, timeout=3 * 3600)
        return json.loads(result.read_text(encoding="utf-8"))


class PullEngine(Engine):
    """spec = {"features": ["clips", "music"]}: the models of those features pulled now (a batch that needs more than the
    pod was created with). Runs on its own lane, beside the GPU work."""

    kind = "pull"
    lane = "io"

    def __init__(self, s: Settings, on_done=None):
        self.s = s
        self.on_done = on_done

    def plan(self, spec: dict, blobs: BlobStore) -> int:
        feats = spec.get("features")
        if not isinstance(feats, list) or not feats:
            raise JobError("pull needs features")
        return 1

    def run(self, spec: dict, ctx: Ctx) -> dict:
        from . import pull

        rep = pull.run(self.s, set(spec["features"]), status_name="pull_more.json")   # the boot's pull.json stays as it was
        if rep.get("errors"):
            raise RuntimeError("; ".join(rep["errors"])[:1000])
        if self.on_done:
            self.on_done(set(spec["features"]) - set(rep.get("failed") or []))
        return {"seconds": rep.get("seconds"), "bytes": rep.get("bytes_done"), "failed": rep.get("failed") or []}


def real_engines(s: Settings, on_pulled=None) -> dict[str, Engine]:
    return {"tts": TtsEngine(s), "sfx": SfxEngine(s), "align": AlignEngine(s), "pull": PullEngine(s, on_pulled)}
