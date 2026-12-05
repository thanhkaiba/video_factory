"""A video started on one machine and finished on another: "Làm trước cho máy khác".

A job put on the server with prep_for = <machine> is made by the machine it is pinned to (pin) up to its pictures:
script (reviewed to the channel's minimum score), voice, pictures (checked). That machine then packs the video's
folder and its details into one zip in Storage (vf/<uid>/handoff/<job>.zip) and hands the job over:

    hub/jobs/<id>  {status: "handoff", pin: <prep_for>, pack: {path, size, by, at}, worker: null, q: null}

No q: the waiting list (and an older app, which knows nothing of a pack) never offers it. The machine it is meant
for takes it (claim_next, the same conditional write as any job), downloads and unpacks it as a video of its own
and goes on from the AI clips; the zip is removed once unpacked. The first machine keeps its copy, cancelled, with
a line in its log saying where the video went.
"""
from __future__ import annotations

import json
import os
import shutil
import time
import zipfile
from pathlib import Path

from . import cloud, config, db

SKIP_DIRS = {"motion", "render", "sheets", "feedback", "tmp"}
SKIP_SUFFIX = (".tmp", ".part", ".pace.wav", ".best.png")
KEEP_META = ("script_approved", "refs_done", "description", "tags", "pillar", "episode", "source", "review", "cost", "teaser_hook")


def wanted(v: dict) -> str:
    """The machine this video is made for, when this machine only prepares it ("" = made here to the end)."""
    if (v.get("meta") or {}).get("keep_here"):
        return ""
    to = str((v.get("meta") or {}).get("prep_for") or "")
    return to if to and to != cloud.worker_id() else ""


def _path(jid: str) -> str:
    return f"vf/{cloud._settings()['uid']}/handoff/{jid}.zip"


def pack(vid: int, log) -> None:
    """Zip the video's folder and hand the job to the machine it is meant for."""
    from . import cast, hub, jobs

    v = db.get_video(vid)
    jid, to = str(v["meta"].get("hub") or ""), wanted(v)
    if not jid or not to:
        return
    proj = jobs.project_dir(vid)
    work = config.DATA / "handoff"
    work.mkdir(parents=True, exist_ok=True)
    zpath = work / f"{jid}.zip"
    info = {"topic": v.get("topic") or "", "notes": v.get("notes") or "", "title": v.get("title") or "",
            "meta": {k: v["meta"][k] for k in KEEP_META if k in v["meta"]}, "from": cloud.worker_id(), "local_id": vid, "at": time.time()}
    n = 0
    with zipfile.ZipFile(zpath, "w", zipfile.ZIP_STORED) as z:   # pictures and wav: compressing gains little and costs minutes
        z.writestr("_video.json", json.dumps(info, ensure_ascii=False))
        for f in sorted(proj.rglob("*")):
            rel = f.relative_to(proj)
            if not f.is_file() or rel.parts[0] in SKIP_DIRS or f.name.endswith(SKIP_SUFFIX):
                continue
            z.write(f, rel.as_posix())
            n += 1
        cdir = cast._dir(v["channel_id"])
        if cdir.is_dir():   # the channel's characters as this machine knows them (one drawn here for this video too)
            for f in sorted(cdir.iterdir()):
                if f.is_file() and f.suffix.lower() in (".png", ".jpg", ".jpeg"):
                    z.write(f, f"_cast/{f.name}")
    size = zpath.stat().st_size
    log(f"Đóng gói {n} file ({size / 1e6:.0f} MB) để giao máy {to} làm tiếp...")
    path = _path(jid)
    cloud.storage_put(path, zpath.read_bytes(), "application/zip", timeout=1800)
    zpath.unlink(missing_ok=True)
    cfg = cloud._settings()
    base = hub._base(cfg)
    with hub._lock:   # this copy stops being the job's first: the regular round must not write it back
        cur = db.get_video(vid)
        meta = {k: val for k, val in cur["meta"].items() if k != "hub"}
        db.update_video(vid, status="cancelled", stage="", meta={**meta, "handed_to": to, "handed_job": jid})
        hub._mem["synced"].pop(jid, None)
    cloud._db("PATCH", f"{base}/hub/jobs/{jid}", {"status": "handoff", "pin": to, "worker": None, "local_id": None, "q": None, "claimed": None,
                                                 "stage": "clips", "pack": {"path": path, "size": size, "by": cloud.worker_id(), "at": hub._ms()},
                                                 "error": "", "updated": hub._ms()})
    cloud._db("PUT", f"{base}/hub/qrev", hub._ms())
    db.log(vid, f"Đã giao cho máy {to}: kịch bản, giọng đọc và {sum(1 for _ in (proj / 'images').glob('*.png'))} ảnh ở Storage; máy đó làm tiếp từ clip AI.")


def unpack(vid: int, job: dict, log) -> None:
    """Put a packed video into this machine's new video `vid` (its folder and details), and remove the zip."""
    from . import jobs

    pk = job.get("pack") or {}
    work = config.DATA / "handoff"
    work.mkdir(parents=True, exist_ok=True)
    zpath = work / f"in_{vid}.zip"
    cloud.get_file(str(pk["path"]), zpath)
    proj = jobs.project_dir(vid)
    v = db.get_video(vid)
    with zipfile.ZipFile(zpath) as z:
        info = json.loads(z.read("_video.json"))
        cdir = config.DATA / "cast" / str(v["channel_id"])
        for m in z.infolist():
            name = m.filename
            if name == "_video.json" or name.endswith("/") or ".." in Path(name).parts or Path(name).is_absolute():
                continue
            if name.startswith("_cast/"):   # a character this machine does not have yet; its own stay as they are
                dst = cdir / Path(name).name
                if not dst.exists():
                    cdir.mkdir(parents=True, exist_ok=True)
                    dst.write_bytes(z.read(m))
                continue
            dst = proj / name
            dst.parent.mkdir(parents=True, exist_ok=True)
            dst.write_bytes(z.read(m))
    zpath.unlink(missing_ok=True)
    sb = jobs.load_storyboard(vid) or {}
    for i, sc in enumerate(sb.get("scenes") or []):   # the pace was applied there: keep the time stamp it was applied to
        wav = jobs.scene_files(vid, i)[0]
        if sc.get("paced") and wav.exists():
            os.utime(wav, (float(sc["paced"]), float(sc["paced"])))
    meta = {**v["meta"], **(info.get("meta") or {}), "handed_from": info.get("from") or pk.get("by") or ""}
    meta.pop("prep_for", None)
    db.update_video(vid, title=info.get("title") or "", topic=info.get("topic") or v.get("topic") or "", meta=meta)
    cloud.drop_file(str(pk["path"]))
    shutil.rmtree(work / "tmp", ignore_errors=True)
    n = sum(1 for _ in (proj / "images").glob("*.png")) if (proj / "images").is_dir() else 0
    log(f"Nhận video từ máy {meta['handed_from']}: kịch bản, giọng đọc và {n} ảnh; làm tiếp từ clip AI.")
