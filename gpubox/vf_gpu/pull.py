"""Pull the models a batch needs: ComfyUI files from Cloudflare R2 (S3 API) in parallel, each checked against R2's own
size; engine folders (VoxCPM2, MMAudio, Whisper) from R2 when seed_r2.py put them there, else from Hugging Face.

  python -m vf_gpu.pull                    the features in VF_FEATURES (what boot.sh runs)
  python -m vf_gpu.pull images clips       those features

Env: R2_ENDPOINT, R2_ACCESS_KEY_ID, R2_SECRET_ACCESS_KEY (a read-only token), R2_BUCKET (default from models.yaml),
VF_PULL_PARALLEL (files at once, default 6). Progress goes to <data>/state/pull.json, read by GET /health: the app
shows it and the trial rental measures the pull time from it.
"""
from __future__ import annotations

import json
import os
import subprocess
import sys
import threading
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

import yaml

from .settings import KNOWN_FEATURES, Settings

HERE = Path(__file__).resolve().parent
_lock = threading.Lock()   # one pull at a time (the boot's, or one the app asks for later)


def load_manifest(path: Path) -> dict:
    return yaml.safe_load(Path(path).read_text(encoding="utf-8")) or {}


def plan(manifest: dict, features: set[str], image_model: str = "flux3") -> tuple[list[dict], list[tuple[str, dict]]]:
    """The ComfyUI files and the engines those features need. A file marked with an image_model is the pictures'
    model of that name only: the machine pulls the one the app asked for (VF_IMAGE_MODEL), never both."""
    files = [f for f in manifest.get("comfy") or [] if set(f.get("features") or []) & features
             and f.get("image_model", image_model) == image_model]
    engines = [(name, e) for name, e in (manifest.get("engines") or {}).items() if set(e.get("features") or []) & features]
    return files, engines


def s3_client(env: dict | None = None):
    e = os.environ if env is None else env
    if not (e.get("R2_ENDPOINT") and e.get("R2_ACCESS_KEY_ID") and e.get("R2_SECRET_ACCESS_KEY")):
        return None
    import boto3
    from botocore.config import Config

    return boto3.client("s3", endpoint_url=e["R2_ENDPOINT"], aws_access_key_id=e["R2_ACCESS_KEY_ID"],
                        aws_secret_access_key=e["R2_SECRET_ACCESS_KEY"], region_name=e.get("R2_REGION") or "auto",
                        config=Config(retries={"max_attempts": 8, "mode": "adaptive"}, max_pool_connections=64))


class Status:
    def __init__(self, path: Path):
        self.path = path
        self.lock = threading.Lock()
        self.d = {"started": time.time(), "finished": 0, "seconds": 0, "bytes_total": 0, "bytes_done": 0, "mbps": 0,
                  "files": {}, "errors": [], "features": [], "warnings": [], "failed": []}
        self._saved = 0.0

    def add(self, n: int) -> None:
        with self.lock:
            self.d["bytes_done"] += n
        self.save()

    def save(self, force: bool = False) -> None:
        if not force and time.time() - self._saved < 1.0:
            return
        self._saved = time.time()
        with self.lock:
            el = max(0.001, time.time() - self.d["started"])
            self.d["seconds"] = round(el, 1)
            self.d["mbps"] = round(self.d["bytes_done"] * 8 / el / 1e6, 1)
            data = json.dumps(self.d, ensure_ascii=False)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        tmp = self.path.with_suffix(".tmp")
        tmp.write_text(data, encoding="utf-8")
        tmp.replace(self.path)


def _download(s3, bucket: str, key: str, dest: Path, size: int, st: Status, name: str) -> None:
    from boto3.s3.transfer import TransferConfig

    dest.parent.mkdir(parents=True, exist_ok=True)
    part = dest.with_name(dest.name + ".part")
    t0 = time.time()
    cfg = TransferConfig(multipart_threshold=64 * 1024 * 1024, multipart_chunksize=64 * 1024 * 1024, max_concurrency=8, use_threads=True)
    s3.download_file(bucket, key, str(part), Config=cfg, Callback=st.add)
    got = part.stat().st_size
    if got != size:
        part.unlink(missing_ok=True)
        raise RuntimeError(f"{name}: {got} bytes on disk, R2 has {size}")
    part.replace(dest)
    with st.lock:
        st.d["files"][name].update(done=True, seconds=round(time.time() - t0, 1))


def _list(s3, bucket: str, prefix: str) -> list[dict]:
    out, token = [], None
    while True:
        kw = {"Bucket": bucket, "Prefix": prefix, **({"ContinuationToken": token} if token else {})}
        r = s3.list_objects_v2(**kw)
        out += [o for o in r.get("Contents") or [] if not o["Key"].endswith("/")]
        if not r.get("IsTruncated"):
            return out
        token = r.get("NextContinuationToken")


def _hf_fetch(name: str, eng: dict, log) -> None:
    """An engine's weights from Hugging Face, the way the app's installer gets them, in that engine's own Python."""
    dest = Path(eng["dest"])
    dest.mkdir(parents=True, exist_ok=True)
    hf = eng.get("hf") or {}
    py = eng.get("python") or sys.executable
    if not Path(py).exists():
        py = sys.executable
    args = [py, "-I", str(HERE / "fetch.py"), name, str(dest), json.dumps(hf)]
    log(f"[pull] {name}: not in R2, from Hugging Face ({hf})")
    tries = max(1, int(os.environ.get("VF_HF_TRIES") or 3))
    for n in range(tries):   # a download cut in the middle (Hugging Face's CDN does that) is tried again
        r = subprocess.run(args, stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=3 * 3600,
                           env={**os.environ, "HF_HUB_ENABLE_HF_TRANSFER": os.environ.get("HF_HUB_ENABLE_HF_TRANSFER", "0")})
        if r.returncode == 0:
            return
        log(f"[pull] {name} from Hugging Face failed (try {n + 1}/{tries}): {(r.stdout + r.stderr)[-300:]}")
        if n + 1 < tries:
            time.sleep(float(os.environ.get("VF_HF_RETRY_S") or 20) * (n + 1))
    raise RuntimeError(f"{name} from Hugging Face failed: {(r.stdout + r.stderr)[-600:]}")


def run(s: Settings, features: set[str] | None = None, s3=None, log=print, status_name: str = "pull.json") -> dict:
    features = set(features or s.features)
    manifest = load_manifest(s.models_file)
    bucket = os.environ.get("R2_BUCKET") or manifest.get("bucket") or "vf-models"
    comfy_dir = Path(os.environ.get("VF_COMFY_MODELS") or manifest.get("comfy_dir") or "/opt/ComfyUI/models")
    prefix = manifest.get("comfy_prefix") or "comfyui/models/"
    files, engines = plan(manifest, features, s.image_model)
    optional = {f.strip() for f in (os.environ.get("VF_OPTIONAL_FEATURES") or "sfx").split(",") if f.strip()}
    feats_of: dict[str, set] = {f["file"]: set(f.get("features") or []) & features for f in files}
    for name, e in engines:
        feats_of[f"engine:{name}"] = set(e.get("features") or []) & features

    def failed(shown: str, msg: str) -> None:
        """A file that did not come: an error, unless every feature it serves is optional (sounds): then the machine is
        ready without that feature (st.d["failed"]) and the app does without it."""
        fs = feats_of.get(shown) or feats_of.get(shown.split("/")[0]) or set()
        if fs and fs <= optional:
            st.d["warnings"].append(msg)
            st.d["failed"] = sorted(set(st.d["failed"]) | fs)
        else:
            st.d["errors"].append(msg)

    with _lock:
        st = Status(s.state_dir / status_name)
        st.d["features"] = sorted(features)
        s3 = s3 if s3 is not None else s3_client()
        todo: list[tuple[str, Path, int, str]] = []   # key, dest, size, shown name
        if (files or engines) and s3 is None:
            st.d["errors"].append("R2_ENDPOINT / R2_ACCESS_KEY_ID / R2_SECRET_ACCESS_KEY not set: ComfyUI models cannot be pulled")
        # what is where, and how big
        if s3 is not None:
            for f in files:
                key, dest = prefix + f["file"], comfy_dir / f["file"]
                try:
                    size = int(s3.head_object(Bucket=bucket, Key=key)["ContentLength"])
                except Exception as e:  # noqa: BLE001
                    failed(f["file"], f"{f['file']}: not in R2 ({type(e).__name__})")
                    continue
                st.d["files"][f["file"]] = {"size": size, "done": dest.is_file() and dest.stat().st_size == size, "kept": dest.is_file() and dest.stat().st_size == size}
                if not st.d["files"][f["file"]]["done"]:
                    todo.append((key, dest, size, f["file"]))
        hf_needed: list[tuple[str, dict]] = []
        for name, e in engines:
            dest = Path(e["dest"])
            if e.get("check") and (dest / e["check"]).exists():
                st.d["files"][f"engine:{name}"] = {"size": 0, "done": True, "kept": True}
                continue
            objs = _list(s3, bucket, e["prefix"]) if s3 is not None else []
            if not objs:
                hf_needed.append((name, e))
                st.d["files"][f"engine:{name}"] = {"size": 0, "done": False, "source": "huggingface"}
                continue
            for o in objs:
                rel = o["Key"][len(e["prefix"]):]
                d = dest / rel
                size = int(o["Size"])
                shown = f"engine:{name}/{rel}"
                ok = d.is_file() and d.stat().st_size == size
                st.d["files"][shown] = {"size": size, "done": ok, "kept": ok}
                if not ok:
                    todo.append((o["Key"], d, size, shown))
        st.d["bytes_total"] = sum(t[2] for t in todo)
        st.save(force=True)
        log(f"[pull] {len(todo)} files, {st.d['bytes_total'] / 1e9:.1f} GB from R2 for {sorted(features)}")
        par = max(1, int(os.environ.get("VF_PULL_PARALLEL") or 6))
        with ThreadPoolExecutor(max_workers=par) as pool:
            futs = {pool.submit(_download, s3, bucket, k, d, n, st, shown): shown for k, d, n, shown in sorted(todo, key=lambda t: -t[2])}
            # engines from Hugging Face meanwhile (their own downloads)
            hf_futs = {pool.submit(_hf_fetch, name, e, log): f"engine:{name}" for name, e in hf_needed}
            for fut in as_completed(list(futs) + list(hf_futs)):
                shown = futs.get(fut) or hf_futs.get(fut)
                try:
                    fut.result()
                    if fut in hf_futs:
                        with st.lock:
                            st.d["files"][shown]["done"] = True
                except Exception as e:  # noqa: BLE001
                    with st.lock:
                        failed(shown, f"{shown}: {str(e)[:300]}")
                st.save()
        st.d["finished"] = time.time()
        st.save(force=True)
        log(f"[pull] done in {st.d['seconds']} s ({st.d['mbps']} Mbit/s)" + (f", errors: {st.d['errors']}" if st.d["errors"] else "")
            + (f", without {st.d['failed']}: {st.d['warnings']}" if st.d["failed"] else ""))
        return dict(st.d)


def main(argv: list[str]) -> int:
    s = Settings.from_env()
    feats = {a for a in argv if a in KNOWN_FEATURES or a == "music_turbo"} or None
    rep = run(s, feats)
    return 1 if rep["errors"] else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
