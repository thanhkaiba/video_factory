"""Work one of the owner's machines does for another: the voice (VoxCPM2), the sound effects (MMAudio), listening to
them (CLAP) and the music (ACE-Step), run by the lender's own app with its own engines, the files sent back. The 1660
reads VoxCPM2 ~40x slower than real time; the 4090 and 5070 read it in minutes (the owner, 2026-12-09: each step runs
on the machine he picks for it).

The protocol is the rented GPU's (gpubox/vf_gpu, app/gpu_remote.Box), under <peer app>/api/peer/gpu, so the borrower
uses the same client for both:
  HEAD/PUT  /blobs/<sha256>             a file the jobs read (a reference voice, a scene's picture or clip), sent once
  POST      /jobs/<kind>                {spec} -> {"id"}: queued at once, run one at a time
  GET       /jobs/<id>                  {"status": queued|running|done|error, "done", "total", "result", "files"}
  GET       /jobs/<id>/files/<name>     a file it made
  DELETE    /jobs/<id>                  the borrower has what it needs
  GET       /keys/job/<key>             the job sent under that key (a borrower that lost its answer waits for it)
Every request names the borrower (X-VF-Peer); a job is taken only from the machine the lender is lent to (peers.grant:
by the hour, one at a time; a running job keeps the lease alive), never while the lender makes a video of its own.

Kinds (spec as gpu_remote sends it to the rented GPU, plus two of the peers' own):
  tts     {"refs": {key: {blob, ext, text}}, "items": [{name, ref, parts}], "cfg_value", "steps"}
  sfx     {"variant", "steps", "cfg", "items": [{key, prompt, negative, seconds, seed, video, image}]}
  listen  {"items": [{key, audio: {blob, ext}, want, ambience}]}              -> result {key: {p, cos} | {error}}
  music   {"prompt", "mood", "seconds", "seed", "stretches"}                  -> file music.mp3
  talk    {"items": [{name, image: {blob, ext}, audio: {blob, ext}, face, preset, seed}]}  -> files <name> (mp4):
          a speaking clip on a drawn picture, LivePortrait + JoyVASA (engine_workers/talk_worker.py, app/rig.py)
  cmd     {"script", "shell": powershell|python|cmd, "folder", "timeout", "files": [{name, blob, ext}], "fetch": [path]}
          a command run in tools/peercmd/<folder> (kept between jobs: venvs and models stay), only on a machine that
          takes commands ("Nhận lệnh từ máy khác"): installing and trying a model no job above knows (the owner,
          2026-12-19, after the 4090's own AI could not sign in). Its output goes to out/log.txt as it runs (fetch it
          while it runs); `fetch` (paths in the folder) are copied to out/ at the end -> result {"code", "tail"}
  render  a video's render.assemble (app/peerrender.py)                      -> file final.mp4, out/log.txt as it runs
  separate {"audio": {blob, ext}, "stem": Instrumental|Vocals|both, "model"}   -> files background.flac (+ vocals.flac):
          a film's sound split into its music and its speech (a Vietsub dub, app/pipeline/dub.py), the lender's own
          audio-separator (the 1660's CPU took 2.5 minutes for 3.6 minutes of film)
  vieneu  {"voice", "items": [{name, text}], "ref": {blob, ext} | null}       -> files <name> (wav): a dub's lines read
          by the lender's VieNeu-TTS
"""
from __future__ import annotations

import hashlib
import json
import re
import shutil
import threading
import time
import traceback
import uuid
from pathlib import Path

from . import config

VERSION = 1          # what peers.card() says ("jobs"): an older app has no job API at all
KINDS = ("tts", "sfx", "listen", "music", "talk", "cmd", "render", "separate", "vieneu")
SHELLS = ("powershell", "python", "cmd")
CMD_MAX_S = 6 * 3600
SHA_RE = re.compile(r"^[0-9a-f]{64}$")
NAME_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,120}$")
EXT_RE = re.compile(r"^\.[A-Za-z0-9]{1,8}$")
KEEP_S = 6 * 3600
OWN_LANE = ("cmd",)   # kinds run beside the queue, not in it


class JobError(ValueError):
    """A request that cannot become a job (unknown kind, a file not sent, a bad name): HTTP 400."""


class Refused(PermissionError):
    """This machine takes no job from that one now (not lent to it, its own video first): HTTP 409."""


# ---------------------------------------------------------------- the lender's side
def root() -> Path:
    return Path(config.DATA) / "peerjobs"


def _blob_path(sha: str) -> Path:
    if not SHA_RE.match(sha or ""):
        raise JobError(f"not a sha256: {sha!r}")
    return root() / "blobs" / sha


def has_blob(sha: str) -> bool:
    try:
        return _blob_path(sha).is_file()
    except JobError:
        return False


def put_blob(sha: str, chunks) -> int:
    """A file sent by the borrower, kept only when its hash is the one it was sent under."""
    dest = _blob_path(sha)
    dest.parent.mkdir(parents=True, exist_ok=True)
    tmp = dest.with_name(f".{sha}.{uuid.uuid4().hex}.part")
    h, n = hashlib.sha256(), 0
    try:
        with open(tmp, "wb") as f:
            for c in chunks:
                n += len(c)
                if n > 2048 * 1024 * 1024:
                    raise JobError("file too large")
                h.update(c)
                f.write(c)
        if h.hexdigest() != sha:
            raise JobError("the file's sha256 is not the one in the address")
        tmp.replace(dest)
        return n
    finally:
        tmp.unlink(missing_ok=True)


def _blob(ref: dict | None, work: Path, ext: str = "") -> Path:
    """The sent file `ref` ({"blob", "ext"}) as a path with its extension (some readers go by it)."""
    sha = str((ref or {}).get("blob") or "")
    ext = str((ref or {}).get("ext") or ext).lower()
    src = _blob_path(sha)
    if not src.is_file():
        raise JobError(f"file {sha[:12]} was not sent")
    if ext and not EXT_RE.match(ext):
        raise JobError(f"bad extension {ext!r}")
    dst = work / "in" / (sha + ext)
    dst.parent.mkdir(parents=True, exist_ok=True)
    if not dst.exists():
        shutil.copyfile(src, dst)
    return dst


def _name(n) -> str:
    n = str(n or "")
    if not NAME_RE.match(n):
        raise JobError(f"bad file name {n!r}")
    return n


def _need(refs) -> None:
    missing = [str((r or {}).get("blob") or "")[:12] for r in refs if r and not has_blob(str(r.get("blob") or ""))]
    if missing:
        raise JobError("files not sent: " + ", ".join(missing[:5]))


def plan(kind: str, spec: dict) -> int:
    """A request checked before it is queued; returns how many items it has."""
    if not isinstance(spec, dict):
        raise JobError("the job must be a JSON object")
    if kind == "tts":
        refs, items = spec.get("refs"), spec.get("items")
        if not isinstance(refs, dict) or not isinstance(items, list) or not items:
            raise JobError("tts needs refs and items")
        for it in items:
            _name(it.get("name"))
            if it.get("ref") not in refs or not isinstance(it.get("parts"), list):
                raise JobError("each item needs a known ref and its parts")
        _need(refs.values())
        return len(items)
    if kind == "sfx":
        items = spec.get("items")
        if not isinstance(items, list) or not items:
            raise JobError("sfx needs items")
        for it in items:
            _name(f"{it.get('key')}.wav")
        _need([it.get("video") for it in items] + [it.get("image") for it in items])
        return len(items)
    if kind == "listen":
        items = spec.get("items")
        if not isinstance(items, list) or not items:
            raise JobError("listen needs items")
        _need([it.get("audio") for it in items])
        return len(items)
    if kind == "music":
        if float(spec.get("seconds") or 0) <= 0:
            raise JobError("music needs seconds")
        return 1
    if kind == "talk":
        items = spec.get("items")
        if not isinstance(items, list) or not items:
            raise JobError("talk needs items")
        for it in items:
            _name(it.get("name"))
        _need([it.get("image") for it in items] + [it.get("audio") for it in items])
        return len(items)
    if kind == "cmd":
        if not config.get("peer_commands"):
            raise Refused("Máy này đang tắt nhận lệnh từ máy khác.")
        if not str(spec.get("script") or "").strip() or spec.get("shell", "powershell") not in SHELLS:
            raise JobError("cmd needs a script and a shell (powershell, python or cmd)")
        if not NAME_RE.match(str(spec.get("folder") or "work")):
            raise JobError("bad folder")
        for f in spec.get("files") or []:
            _name(f.get("name"))
        for f in spec.get("fetch") or []:
            _rel(f)
        _need(spec.get("files") or [])
        return 1
    if kind == "render":
        from . import peerrender

        return peerrender.plan(spec)
    if kind == "separate":
        if spec.get("stem") not in ("Instrumental", "Vocals", "both") or not isinstance(spec.get("audio"), dict):
            raise JobError("separate needs the audio and a stem (Instrumental, Vocals or both)")
        if not re.match(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,120}\.onnx$", str(spec.get("model") or "")):
            raise JobError("separate needs a model file name")
        _need([spec["audio"]])
        return 100
    if kind == "vieneu":
        items = spec.get("items")
        if not isinstance(items, list) or not items or not str(spec.get("voice") or "").strip():
            raise JobError("vieneu needs a voice and items")
        for it in items:
            _name(it.get("name"))
            if not str(it.get("text") or "").strip():
                raise JobError("each vieneu item needs its text")
        _need([spec.get("ref")])
        return len(items)
    raise KeyError(kind)


def _rel(path) -> str:
    """A path inside the command's folder (no drive, no ..)."""
    p = str(path or "").replace("\\", "/").strip("/")
    if not p or ":" in p or any(part in ("", ".", "..") for part in p.split("/")):
        raise JobError(f"bad path {path!r}")
    return p


def _python() -> str:
    """The app's own Python (python.exe beside a pythonw), else the one on PATH."""
    import sys

    if not getattr(sys, "frozen", False):
        exe = Path(sys.executable)
        con = exe.with_name("python.exe" if exe.suffix.lower() == ".exe" else "python")
        return str(con if con.exists() else exe)
    return shutil.which("python") or "python"


def cmd_root() -> Path:
    return config.DATA.parent / "tools" / "peercmd"


def _run_cmd(spec: dict, work: Path, out: Path, progress) -> dict:
    import subprocess

    if not config.get("peer_commands"):   # turned off after it was queued
        raise RuntimeError("Máy này đang tắt nhận lệnh từ máy khác.")
    home = cmd_root() / str(spec.get("folder") or "work")
    home.mkdir(parents=True, exist_ok=True)
    for f in spec.get("files") or []:
        shutil.copyfile(_blob(f, work), home / _name(f["name"]))
    shell = spec.get("shell") or "powershell"
    ext = {"powershell": ".ps1", "python": ".py", "cmd": ".cmd"}[shell]
    sf = work / ("job" + ext)
    sf.write_text(str(spec["script"]), encoding="utf-8-sig" if shell == "powershell" else "utf-8")
    argv = {"powershell": ["powershell", "-NoProfile", "-NonInteractive", "-ExecutionPolicy", "Bypass", "-File", str(sf)],
            "python": [_python(), "-u", str(sf)], "cmd": ["cmd", "/c", str(sf)]}[shell]
    out.mkdir(parents=True, exist_ok=True)
    timeout = max(10.0, min(float(spec.get("timeout") or 3600), CMD_MAX_S))
    tail: list[str] = []
    with open(out / "log.txt", "w", encoding="utf-8") as lf:
        proc = subprocess.Popen(argv, cwd=str(home), stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                                text=True, encoding="utf-8", errors="replace", env={**__import__("os").environ, "PYTHONUTF8": "1", "PYTHONUNBUFFERED": "1"},
                                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        end = time.time() + timeout
        reader = threading.Thread(target=lambda: [(lf.write(line), lf.flush(), tail.append(line.rstrip())) for line in proc.stdout], daemon=True)
        reader.start()
        try:
            while proc.poll() is None:
                progress(0)   # raises when the borrower dropped the job
                if time.time() > end:
                    raise RuntimeError(f"lệnh chạy quá {timeout / 60:.0f} phút")
                time.sleep(1)
        except BaseException:
            subprocess.run(["taskkill", "/T", "/F", "/PID", str(proc.pid)], capture_output=True) if __import__("os").name == "nt" else proc.kill()
            proc.wait()
            raise
        reader.join(timeout=10)
    for f in spec.get("fetch") or []:
        src = home / _rel(f)
        if src.is_file():
            shutil.copyfile(src, out / _rel(f).replace("/", "__"))
    return {"code": proc.returncode, "tail": tail[-200:]}


def _free_card() -> None:
    try:   # the picture models leave the card first: VoxCPM2 and MMAudio need several GB of it
        from .setup import comfy

        comfy.free_memory()
    except Exception:  # noqa: BLE001
        pass


def _run_tts(spec: dict, work: Path, out: Path, progress) -> dict:
    from .pipeline import tts

    if not tts.voxcpm_installed():
        raise RuntimeError("VoxCPM2 chưa được cài trên máy này")
    refs = {k: {"wav": str(_blob(r, work, ".wav")), "text": str(r.get("text") or "")} for k, r in spec["refs"].items()}
    items = [{"out": str(out / _name(it["name"])), "ref": it["ref"], "parts": [str(x) for x in it["parts"]]} for it in spec["items"]]
    job = {"model_dir": str(tts.voxcpm_model_dir()), "refs": refs, "items": items,
           "cfg_value": float(spec.get("cfg_value") or 2.0), "steps": int(spec.get("steps") or 10), "optimize": bool(spec.get("optimize", False))}
    _free_card()
    tts._run_worker("voxcpm", "voxcpm_worker.py", job, work / "tts_job.json", progress)
    return {"files": [Path(i["out"]).name for i in items]}


def _run_sfx(spec: dict, work: Path, out: Path, progress) -> dict:
    from .pipeline import sfx

    items = []
    for it in spec["items"]:
        key = str(it["key"])
        items.append({"key": key, "prompt": str(it.get("prompt") or ""), "negative": str(it.get("negative") or ""),
                      "seconds": float(it.get("seconds") or 8.0), "seed": int(it.get("seed") or 1),
                      "video": str(_blob(it["video"], work, ".mp4")) if it.get("video") else "",
                      "image": str(_blob(it["image"], work, ".png")) if it.get("image") else "",
                      "out": str(out / _name(f"{key}.wav"))})
    with config.for_channel({"where": {"music": "local"}, "factory": "local"}):   # this machine's own MMAudio
        return sfx.mm_run(items, log=lambda m: print(f"[peer sfx] {m}"))


def _run_listen(spec: dict, work: Path, out: Path, progress) -> dict:
    from .pipeline import sfx

    items = [{"key": str(it["key"]), "path": str(_blob(it["audio"], work, str((it.get("audio") or {}).get("ext") or ".mp3"))),
              "want": str(it.get("want") or ""), "ambience": bool(it.get("ambience"))} for it in spec["items"]]
    with config.for_channel({"where": {"music": "local"}, "factory": "local"}):
        got = sfx.listen(items, log=lambda m: print(f"[peer listen] {m}"))
    if got is None:
        raise RuntimeError("máy này không nghe thử được tiếng động (CLAP)")
    return got


def _run_music(spec: dict, work: Path, out: Path, progress) -> dict:
    from .pipeline import music
    from .setup import comfy

    with config.for_channel({"where": {"music": "local"}, "factory": "local"}):
        comfy.ensure_running(lambda m: print(f"[peer music] {m}"), {"music"})
        seed = spec.get("seed")
        music.generate(str(spec.get("prompt") or ""), str(spec.get("mood") or ""), float(spec["seconds"]), out / "music.mp3",
                       seed=int(seed) if seed is not None else None, stretches=spec.get("stretches") or None)
    return {"files": ["music.mp3"]}


def talk_repo() -> Path:
    """JoyVASA's folder (with LivePortrait and its weights): tools/joyvasa/JoyVASA beside the data folder."""
    return Path(config.get("talk_repo") or (config.DATA.parent / "tools" / "joyvasa" / "JoyVASA"))


def talk_python() -> Path | None:
    """The Python of JoyVASA's own venv (in its folder or the one above it)."""
    repo = talk_repo()
    for d in (repo / ".venv", repo.parent / ".venv", repo / "venv", repo.parent / "venv"):
        for py in (d / "Scripts" / "python.exe", d / "bin" / "python"):
            if py.exists():
                return py
    return None


def _run_talk(spec: dict, work: Path, out: Path, progress) -> dict:
    import subprocess

    py = talk_python()
    if not py or not (talk_repo() / "src").is_dir():
        raise RuntimeError("LivePortrait + JoyVASA chưa được cài trên máy này")
    out.mkdir(parents=True, exist_ok=True)
    items = [{"image": str(_blob(it["image"], work, ".png")), "audio": str(_blob(it["audio"], work, ".wav")), "out": str(out / _name(it["name"])),
              "face": it.get("face"), "preset": {k: float(v) for k, v in (it.get("preset") or {}).items()},
              "seed": int(it.get("seed") or 1234), "blink_seed": int(it.get("blink_seed") or 7),
              "lip_gain": max(.5, min(3.0, float(it.get("lip_gain") or 1.0)))} for it in spec["items"]]
    ff = config.find_tool("ffmpeg")
    job = {"repo": str(talk_repo()), "ffmpeg_dir": str(Path(ff).parent) if ff and Path(ff).exists() else "", "cfg_scale": 2.0, "items": items}
    jf = work / "talk_job.json"
    jf.write_text(json.dumps(job, ensure_ascii=False), encoding="utf-8")
    _free_card()
    proc = subprocess.Popen([str(py), "-I", str(config.ENGINE_WORKERS / "talk_worker.py"), str(jf)], stdin=subprocess.DEVNULL,
                            stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, encoding="utf-8", errors="replace",
                            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    tail: list[str] = []
    try:
        for line in proc.stdout:
            line = line.strip()
            if line.startswith("DONE "):
                progress(int(line.split()[1]))
            elif line:
                tail = (tail + [line])[-20:]
                print(f"[peer talk] {line[:300]}")
    except BaseException:
        proc.kill()
        proc.wait()
        raise
    proc.wait()
    made = [Path(i["out"]).name for i in items if Path(i["out"]).exists()]
    if not made:
        raise RuntimeError("LivePortrait không làm được clip nào: " + " | ".join(tail[-8:]))
    return {"files": made}


def _run_render(spec: dict, work: Path, out: Path, progress) -> dict:
    from . import peerrender

    return peerrender.run(spec, work, out, progress)


def _run_separate(spec: dict, work: Path, out: Path, progress) -> dict:
    from .pipeline import vietsub

    if not vietsub.installed():
        raise RuntimeError("bộ tách nhạc (Kênh sub video) chưa được cài trên máy này")
    from .pipeline.dub import _ff
    from .proc import run

    audio = _blob(spec["audio"], work, ".flac")
    res = vietsub._worker({"mode": "separate", "audio": str(audio), "out_dir": str(work / "sep"), "model": str(spec["model"]),
                           "stem": spec["stem"], "models": str(config.TOOLS / "engines" / vietsub.ENGINE / "models" / "separator")},
                          work, progress)
    files = []
    for key in ("background", "vocals"):   # sent back as FLAC: half a wav's size over the tailnet
        if res.get(key):
            run([_ff(), "-y", "-v", "error", "-i", str(res[key]), "-c:a", "flac", str(out / f"{key}.flac")])
            files.append(f"{key}.flac")
    return {"files": files}


def _run_vieneu(spec: dict, work: Path, out: Path, progress) -> dict:
    from .pipeline import tts

    if not tts.engine_python("vieneu").exists():
        raise RuntimeError("VieNeu-TTS chưa được cài trên máy này")
    items = [(str(it["text"]), out / _name(it["name"])) for it in spec["items"]]
    job = {"mode": "synth", "items": [{"text": t, "out": str(o)} for t, o in items], "voice": str(spec["voice"]),
           "ref_audio": str(_blob(spec["ref"], work, ".wav")) if spec.get("ref") else ""}
    tts._run_worker("vieneu", "vieneu_worker.py", job, work / "tts_job.json", progress)
    return {"files": [o.name for _, o in items if o.exists()]}


RUNNERS = {"tts": _run_tts, "sfx": _run_sfx, "listen": _run_listen, "music": _run_music, "talk": _run_talk, "cmd": _run_cmd,
           "render": _run_render, "separate": _run_separate, "vieneu": _run_vieneu}


class Store:
    """The jobs this machine runs for another, one at a time, each in its own folder (kept KEEP_S after it ends)."""

    def __init__(self, runners: dict | None = None):
        self.runners = runners or RUNNERS
        self._jobs: dict[str, dict] = {}
        self._lock = threading.Lock()
        self._q: list[str] = []
        self._cv = threading.Condition(self._lock)
        self._thread: threading.Thread | None = None
        self._cancel: set[str] = set()
        self._lane_lock = threading.Lock()

    def submit(self, kind: str, spec: dict, who: str) -> dict:
        if kind not in self.runners:
            raise KeyError(kind)
        total = plan(kind, spec)
        jid = uuid.uuid4().hex[:16]
        d = root() / "jobs" / jid
        (d / "out").mkdir(parents=True, exist_ok=True)
        (d / "spec.json").write_text(json.dumps(spec, ensure_ascii=False), encoding="utf-8")
        job = {"id": jid, "kind": kind, "who": who, "key": str(spec.get("key") or ""), "status": "queued", "done": 0,
               "total": total, "error": "", "result": {}, "created": time.time(), "started": 0.0, "finished": 0.0, "dir": str(d)}
        if kind in OWN_LANE:
            # a command (a check, an install) never waits hours behind a render or a voice job (2026-12-20: a 1-minute
            # check of why the 4090 was slow could only run after two renders); commands run one at a time
            with self._lock:
                self._jobs[jid] = job
            threading.Thread(target=self._run_lane, args=(jid,), daemon=True, name="peer-cmd").start()
            return job
        with self._cv:
            self._jobs[jid] = job
            self._q.append(jid)
            self._cv.notify()
            if not self._thread or not self._thread.is_alive():
                self._thread = threading.Thread(target=self._loop, daemon=True, name="peer-jobs")
                self._thread.start()
        return job

    def _run_lane(self, jid: str) -> None:
        with self._lane_lock:
            self.run_one(jid)

    def get(self, jid: str) -> dict | None:
        with self._lock:
            return self._jobs.get(jid)

    def view(self, jid: str) -> dict | None:
        j = self.get(jid)
        if not j:
            return None
        outd = Path(j["dir"]) / "out"
        files = sorted(p.name for p in outd.iterdir() if p.is_file()) if outd.is_dir() else []
        return {k: j[k] for k in ("id", "kind", "status", "done", "total", "error", "created", "started", "finished")} | {
            "result": j["result"] if j["status"] == "done" else {}, "files": files,
            "seconds": round((j["finished"] or time.time()) - j["started"], 2) if j["started"] else 0.0}

    def file(self, jid: str, name: str) -> Path | None:
        j = self.get(jid)
        if not j or not NAME_RE.match(name or ""):
            return None
        p = Path(j["dir"]) / "out" / name
        return p if p.is_file() else None

    def by_key(self, key: str, who: str = "") -> dict | None:
        if not key:
            return None
        with self._lock:
            rows = [j for j in self._jobs.values() if j["key"] == key and j["status"] != "error" and (not who or j["who"] == who)]
        return max(rows, key=lambda j: j["created"]) if rows else None

    def drop(self, jid: str) -> bool:
        j = self.get(jid)
        if not j:
            return False
        self._cancel.add(jid)
        if j["status"] in ("done", "error"):
            self._remove(jid)
        return True

    def busy(self) -> bool:
        with self._lock:
            return any(j["status"] in ("queued", "running") for j in self._jobs.values())

    def _remove(self, jid: str) -> None:
        with self._lock:
            j = self._jobs.pop(jid, None)
        if j:
            shutil.rmtree(j["dir"], ignore_errors=True)
        self._cancel.discard(jid)

    def cleanup(self, now: float | None = None) -> int:
        now = now or time.time()
        with self._lock:
            old = [j["id"] for j in self._jobs.values() if j["status"] in ("done", "error") and j["finished"] and now - j["finished"] > KEEP_S]
        for jid in old:
            self._remove(jid)
        return len(old)

    IDLE_WAIT = 60.0

    def _loop(self) -> None:
        while True:
            jid = None
            with self._cv:
                if not self._q:
                    self._cv.wait(timeout=self.IDLE_WAIT)
                if self._q:
                    jid = self._q.pop(0)
            if jid is None:
                # outside the lock: cleanup() takes it, and a Lock is not taken twice by one thread. Called inside, the
                # loop held the lock forever a minute after the last job; every lent() then waited on busy() - each
                # /api/peer, lease and job poll held one of the app's request threads until none was left (the 4090,
                # 2026-12-10: answered nobody from 21:17 and again from 22:05, a minute after the last lip sync)
                self.cleanup()
                continue
            self.run_one(jid)

    def run_one(self, jid: str) -> None:
        j = self.get(jid)
        if not j:
            return
        if jid in self._cancel:
            j.update(status="error", error="cancelled", finished=time.time())
            self._remove(jid)
            return
        d = Path(j["dir"])
        work = d / "work"
        work.mkdir(parents=True, exist_ok=True)
        j.update(status="running", started=time.time())

        def progress(n: int) -> None:
            if jid in self._cancel:
                raise RuntimeError("cancelled")
            j["done"] = max(j["done"], min(int(n), j["total"] or int(n)))

        try:
            spec = json.loads((d / "spec.json").read_text(encoding="utf-8"))
            j["result"] = self.runners[j["kind"]](spec, work, d / "out", progress) or {}
            j.update(status="done", done=j["total"], finished=time.time())
        except Exception as e:  # noqa: BLE001 - one job failing never stops the next
            print(f"[peer jobs] {j['kind']} {jid} lỗi: {e}\n{traceback.format_exc()[-1200:]}")
            j.update(status="error", error=f"{type(e).__name__}: {str(e)[:1500]}", finished=time.time())
        finally:
            shutil.rmtree(work, ignore_errors=True)
            if jid in self._cancel:
                self._remove(jid)


STORE = Store()


def can() -> dict:
    """What this machine can run for another, engine by engine (files only: cheap enough for every card)."""
    out = {"voxcpm": False, "mmaudio": False, "clap": False, "comfy": False, "talk": False, "separate": False, "vieneu": False}
    try:
        from .pipeline import vietsub

        out["separate"] = bool(vietsub.installed())
    except Exception:  # noqa: BLE001
        pass
    try:
        out["talk"] = bool(talk_python()) and (talk_repo() / "src").is_dir()
    except Exception:  # noqa: BLE001
        pass
    try:
        from .pipeline import tts

        out["voxcpm"] = bool(tts.voxcpm_installed())
        out["vieneu"] = tts.engine_python("vieneu").exists()
    except Exception:  # noqa: BLE001
        pass
    try:
        from .pipeline import sfx

        out["mmaudio"] = bool(sfx.mm_python().exists())
        out["clap"] = sfx.ears_known()
    except Exception:  # noqa: BLE001
        pass
    try:
        from .setup import comfy

        out["comfy"] = bool(comfy.installed())
    except Exception:  # noqa: BLE001
        pass
    out.update(render_parts())
    return out


def render_parts() -> dict:
    """What a render here draws with (a video rendered on a machine without them looks different: app/peerrender.py)."""
    out = {"motion": False, "maps": False, "relief": False, "sea": False, "depth": False}
    try:
        import importlib.util

        from .pipeline import geomap, motion, parallax

        out["motion"] = motion.ready()
        out["maps"] = geomap.ready()
        out["relief"] = (geomap.geo_dir() / geomap.RELIEF_TIF).exists() or (geomap.geo_dir() / "tiles10m" / "done").exists()
        out["sea"] = importlib.util.find_spec("searoute") is not None
        out["depth"] = parallax.ready()
    except Exception:  # noqa: BLE001
        pass
    return out


def admit(who: str) -> None:
    """May the machine `who` give this one a job now? It must hold the lease (asked for one now when it does not)."""
    from . import peers

    who = str(who or "").strip()[:80]
    if not who:
        raise Refused("Thiếu tên máy gửi việc (X-VF-Peer).")
    if peers.lent() == who:
        return
    try:
        peers.grant(who, 60)
    except ValueError as e:
        raise Refused(str(e)) from e


# ---------------------------------------------------------------- the borrower's side
class PeerError(RuntimeError):
    pass


def box(name: str, kind: str = ""):
    """The client for the machine `name` around (its lease asked for first), as gpu_remote.Box."""
    from . import gpu_remote, peers

    p = find(name, kind)
    me = peers.card_name()

    class PeerBox(gpu_remote.Box):
        peer = p["name"]

        @property
        def headers(self) -> dict:
            return {"X-VF-Peer": me.encode("ascii", "replace").decode()}

    peers.lease(p)
    return PeerBox(f"{p['url']}/api/peer/gpu", "", poll=3.0)


def find(name: str = "", kind: str = "") -> dict:
    """The machine named `name` among those around (or, with "" / "*", the first free one that runs `kind`)."""
    from . import peers

    around = peers.scan()
    name = "" if name in ("", "*") else name
    if name:
        p = next((x for x in around if x.get("name") == name), None)
        if not p:
            raise PeerError(f"Không thấy máy {name} đang bật trong các máy xung quanh.")
    else:
        ok = [x for x in around if x.get("free") and int(x.get("jobs") or 0) >= VERSION and _runs(x, kind)]
        if not ok:
            raise PeerError("Không có máy phụ nào đang rảnh nhận việc này.")
        p = ok[0]
    if int(p.get("jobs") or 0) < VERSION:
        raise PeerError(f"Máy {p['name']} chạy bản cũ, chưa nhận được việc từ máy khác: cập nhật máy đó trước.")
    if not p.get("free") and p.get("lent_to") != peers.card_name():
        raise PeerError(f"Máy {p['name']} đang bận ({p.get('why') or 'không cho mượn'}).")
    return p


def _runs(p: dict, kind: str) -> bool:
    c = p.get("can") or {}
    need = {"tts": "voxcpm", "sfx": "mmaudio", "listen": "clap", "music": "comfy", "talk": "talk", "separate": "separate",
            "vieneu": "vieneu"}.get(kind)
    return not need or bool(c.get(need, False))


def target() -> str | None:
    """The machine this step of the video runs on, when it is another of the owner's machines: its name ("*": any
    free one); None when the step runs here or on the rented GPU (config.channel_overrides: peer_step, peer_pick)."""
    if not config.get("peer_step"):
        return None
    return str(config.get("peer_pick") or "*")


JOB_STEPS = ("voice", "music")   # preflight steps a peer runs as jobs here (the others: through its ComfyUI)
_PRE: dict = {}   # {(peer, step, cfg): (when, problems)}


def slim(cfg: dict) -> dict:
    """The channel's settings a peer's check needs, small enough for a URL: plain values only."""
    out = {}
    for k, v in (cfg or {}).items():
        if isinstance(v, bool) or isinstance(v, (int, float)) or (isinstance(v, str) and len(v) <= 200):
            out[k] = v
    return out


def preflight(name: str, step: str, cfg: dict) -> list[str]:
    """What the peer `name` ("*": the free one a job would go to) lacks to run the preflight step `step`
    (app/preflight_steps.py: voice, image, clip, music) for this machine, asked on the peer itself
    (GET /api/peer/preflight, which runs preflight_steps.lender there). Kept a minute. Never raises."""
    import urllib.parse

    from . import peers

    try:
        p = find(name, "") if step in JOB_STEPS else None
        if p is None:   # the pictures and clips go to the ComfyUI of a peer of any version
            around = peers.scan()
            p = next((x for x in around if x.get("name") == name), None) if name not in ("", "*") else \
                next((x for x in around if x.get("free")), None)
            if p is None:
                return [f"Không thấy máy {name} đang bật trong các máy xung quanh." if name not in ("", "*")
                        else "Không có máy phụ nào đang rảnh."]
            if int(p.get("jobs") or 0) < VERSION:
                return []   # an app from before the check: its drawing is found out when it draws
    except PeerError as e:
        return [str(e)]
    slim_cfg = json.dumps(slim(cfg), ensure_ascii=False, sort_keys=True)
    key = (p["name"], step, hashlib.sha1(slim_cfg.encode()).hexdigest())
    hit = _PRE.get(key)
    if hit and time.time() - hit[0] < 60:
        return list(hit[1])
    q = urllib.parse.urlencode({"step": step, "cfg": slim_cfg})
    try:
        got = peers._get(f"{p['url']}/api/peer/preflight?{q}", timeout=15)
        probs = [f"máy {p['name']}: {x}" for x in (got.get("problems") or [])]
    except Exception as e:  # noqa: BLE001
        probs = [f"máy {p['name']} không trả lời lúc kiểm tra ({str(e)[:120]})"]
    _PRE[key] = (time.time(), probs)
    return probs


def command(name: str, script: str, *, shell: str = "powershell", folder: str = "work", files: list[Path] | None = None,
            fetch: list[str] | None = None, into: Path | None = None, timeout: float = 3600, log=None) -> dict:
    """Run `script` on the machine `name` around (its "cmd" job, app/peerjob.py): returns {"code", "tail"}; the files
    in `fetch` are downloaded into `into`. `log` gets the new lines of its output as it runs."""
    b = box(name, "")
    spec = {"script": script, "shell": shell, "folder": folder, "timeout": timeout,
            "files": [{**b.blob(Path(f)), "name": Path(f).name} for f in files or []], "fetch": list(fetch or [])}
    jid = b.submit("cmd", spec)
    seen = 0

    def show(j: dict) -> None:
        nonlocal seen
        if not log or "log.txt" not in (j.get("files") or []):
            return
        try:
            tmp = Path(__import__("tempfile").gettempdir()) / f"peercmd_{jid}.txt"
            lines = b.fetch(jid, "log.txt", tmp).read_text(encoding="utf-8", errors="replace").splitlines()
        except Exception:  # noqa: BLE001
            return
        for line in lines[seen:]:
            log(line)
        seen = len(lines)

    j = b.wait(jid, show, timeout=timeout + 600)
    show(j)
    if into is not None:
        Path(into).mkdir(parents=True, exist_ok=True)
        for f in fetch or []:
            nm = _rel(f).replace("/", "__")
            if nm in (j.get("files") or []):
                b.fetch(jid, nm, Path(into) / nm)
    b.drop(jid)
    return dict(j.get("result") or {})
