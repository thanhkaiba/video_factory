"""Copy the engines' weights (VoxCPM2, MMAudio, Whisper) to R2, so later boots pull them from there instead of
Hugging Face. Run once, on a rented pod that has them (or after `--fetch` got them), with an R2 token that may WRITE:

  R2_WRITE_ACCESS_KEY_ID=... R2_WRITE_SECRET_ACCESS_KEY=... \\
    /opt/venvs/server/bin/python /opt/vf-gpu/seed_r2.py --fetch            # all three
  ... seed_r2.py --engines voxcpm --dry-run                                # what would be sent

R2_ENDPOINT is the pod's own; the write token is given only for this command (the pod is created with a read-only one).
Each engine goes to <bucket>/<prefix> of models.yaml (engines/voxcpm/model/, engines/mmaudio/, engines/whisper/). A file
already in R2 with the same size is not sent again. Hugging Face cache folders are sent without their blobs/ (the
snapshot files are sent as plain files instead), so nothing is sent twice.
"""
from __future__ import annotations

import argparse
import os
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

SKIP_PARTS = {".cache", "__pycache__", ".locks"}
SKIP_SUFFIX = (".lock", ".incomplete", ".part")


def files_of(root: Path) -> list[tuple[Path, str]]:
    """(file, path relative to root) for every file to send, symlinks followed."""
    out = []
    for dirpath, dirnames, filenames in os.walk(root, followlinks=True):
        rel_dir = Path(dirpath).relative_to(root)
        parts = rel_dir.parts
        dirnames[:] = [d for d in dirnames if d not in SKIP_PARTS and not (d == "blobs" and parts and parts[-1].startswith("models--"))]
        for f in filenames:
            if f.endswith(SKIP_SUFFIX):
                continue
            p = Path(dirpath) / f
            if p.is_file():
                out.append((p, (rel_dir / f).as_posix()))
    return sorted(out, key=lambda t: t[1])


def seed(s3, bucket: str, name: str, eng: dict, dry: bool, log=print) -> tuple[int, int]:
    root = Path(eng["dest"])
    if not root.is_dir():
        log(f"{name}: {root} is not here (run with --fetch first)")
        return 0, 0
    have = {}
    token = None
    while True:
        r = s3.list_objects_v2(Bucket=bucket, Prefix=eng["prefix"], **({"ContinuationToken": token} if token else {}))
        have.update({o["Key"]: int(o["Size"]) for o in r.get("Contents") or []})
        if not r.get("IsTruncated"):
            break
        token = r.get("NextContinuationToken")
    sent = size = 0
    for p, rel in files_of(root):
        key = eng["prefix"] + rel
        n = p.stat().st_size
        if have.get(key) == n:
            continue
        log(f"{'(dry) ' if dry else ''}{name}: {rel} ({n / 1e6:.1f} MB)")
        if not dry:
            s3.upload_file(str(p), bucket, key)
        sent += 1
        size += n
    log(f"{name}: {sent} files, {size / 1e9:.2f} GB {'would be ' if dry else ''}sent")
    return sent, size


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--engines", default="voxcpm,mmaudio,whisper")
    ap.add_argument("--fetch", action="store_true", help="fetch from Hugging Face first when missing")
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--manifest", default=str(HERE / "models.yaml"))
    a = ap.parse_args(argv)
    from vf_gpu import pull

    m = pull.load_manifest(Path(a.manifest))
    engines = {k: v for k, v in (m.get("engines") or {}).items() if k in a.engines.split(",")}
    if a.fetch:
        for name, e in engines.items():
            if not (e.get("check") and (Path(e["dest"]) / e["check"]).exists()):
                pull._hf_fetch(name, e, print)
    key_id = os.environ.get("R2_WRITE_ACCESS_KEY_ID") or ""
    secret = os.environ.get("R2_WRITE_SECRET_ACCESS_KEY") or ""
    if not (os.environ.get("R2_ENDPOINT") and key_id and secret):
        print("R2_ENDPOINT, R2_WRITE_ACCESS_KEY_ID and R2_WRITE_SECRET_ACCESS_KEY are needed (a token that may write).")
        return 2
    s3 = pull.s3_client({"R2_ENDPOINT": os.environ["R2_ENDPOINT"], "R2_ACCESS_KEY_ID": key_id, "R2_SECRET_ACCESS_KEY": secret})
    bucket = os.environ.get("R2_BUCKET") or m.get("bucket") or "vf-models"
    for name, e in engines.items():
        seed(s3, bucket, name, e, a.dry_run)
    return 0


if __name__ == "__main__":
    sys.exit(main())
