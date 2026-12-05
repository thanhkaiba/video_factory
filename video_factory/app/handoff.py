"""A video started on one machine and finished on another: "Làm trước cho máy khác".

A job put on the server with prep_for = <machine> is made by the machine it is pinned to (pin) up to its pictures:
script (reviewed to the channel's minimum score), voice, pictures (checked). That machine then packs the video's
folder and its details into one zip in Storage (vf/<uid>/handoff/<job>.zip) and hands the job over:

    hub/jobs/<id>  {status: "handoff", pin: <prep_for>, pack: {path, size, by, at}, worker: null, q: null}

Over the local network first: the zip stays on the first machine, which offers it on its own small file server
(handoff_lan_port, 0.0.0.0, only DATA/handoff/out, each file behind a random key written in the job), and the pack
says where: {lan: [http://<ip>:<port>/h/<job>], token}. The machine it is meant for downloads it from there; when it
cannot reach it (another network, a firewall), it asks for a copy in Storage (pack.want_cloud), the first machine puts
one there on its next round (tend), and the second takes it from Storage. Once unpacked it says so (pack.got) and the
first machine drops its zip. No LAN address, or handoff_lan off: Storage, as before.

No q: the waiting list (and an older app, which knows nothing of a pack) never offers it. The machine it is meant
for takes it (claim_next, the same conditional write as any job), downloads and unpacks it as a video of its own
and goes on from the AI clips; the zip is removed once unpacked. The first machine keeps its copy, cancelled, with
a line in its log saying where the video went.
"""
from __future__ import annotations

import hmac
import ipaddress
import json
import os
import secrets
import shutil
import socket
import threading
import time
import urllib.request
import zipfile
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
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


# --- the local network: this machine's handed-over zips, offered on a small file server -----------------------------
_srv: dict = {"server": None, "tend_at": 0.0}


def _out() -> Path:
    d = config.DATA / "handoff" / "out"
    d.mkdir(parents=True, exist_ok=True)
    return d


def _lan_on() -> bool:
    return config.get("handoff_lan") is not False


def _port() -> int:
    return int(config.get("handoff_lan_port") or 8766)


def lan_ips() -> list[str]:
    """This machine's addresses on a local network (private ranges, and Tailscale's 100.64/10)."""
    ips: set[str] = set()
    try:
        for info in socket.getaddrinfo(socket.gethostname(), None, socket.AF_INET):
            ips.add(info[4][0])
    except OSError:
        pass
    try:
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        s.connect(("10.255.255.255", 1))
        ips.add(s.getsockname()[0])
        s.close()
    except OSError:
        pass
    cgnat = ipaddress.ip_network("100.64.0.0/10")
    keep = []
    for ip in ips:
        a = ipaddress.ip_address(ip)
        if (a.is_private or a in cgnat) and not a.is_loopback and not a.is_link_local:
            keep.append(ip)
    return sorted(keep)


class _Files(BaseHTTPRequestHandler):
    """GET /h/<job>?k=<key>: that one zip, when the key is the one written for it. Nothing else is served."""

    def do_GET(self):  # noqa: N802 - the stdlib's name
        path, _, query = self.path.partition("?")
        jid = path[3:] if path.startswith("/h/") else ""
        key = dict(p.split("=", 1) for p in query.split("&") if "=" in p).get("k", "")
        meta, zf = _out() / f"{jid}.json", _out() / f"{jid}.zip"
        ok = bool(jid) and "/" not in jid and "\\" not in jid and ".." not in jid and meta.is_file() and zf.is_file()
        if ok:
            try:
                ok = hmac.compare_digest(str(json.loads(meta.read_text(encoding="utf-8")).get("token") or ""), key)
            except (OSError, ValueError):
                ok = False
        if not ok:
            self.send_error(404)
            return
        size = zf.stat().st_size
        self.send_response(200)
        self.send_header("Content-Type", "application/zip")
        self.send_header("Content-Length", str(size))
        self.end_headers()
        with open(zf, "rb") as f:
            shutil.copyfileobj(f, self.wfile, 1 << 20)

    def log_message(self, *a):  # quiet
        pass


def serve() -> None:
    """Start the file server once (a thread); an error (the port taken) leaves the Storage way."""
    if _srv["server"]:
        return
    srv = ThreadingHTTPServer(("0.0.0.0", _port()), _Files)
    srv.daemon_threads = True
    threading.Thread(target=srv.serve_forever, name="handoff-lan", daemon=True).start()
    _srv["server"] = srv


def _fetch_lan(url: str, token: str, dest: Path, size: int) -> None:
    with urllib.request.urlopen(f"{url}?k={token}", timeout=20) as r, open(dest, "wb") as f:
        shutil.copyfileobj(r, f, 1 << 20)
    if size and dest.stat().st_size != size:
        raise OSError(f"gói nhận được {dest.stat().st_size} byte, cần {size}")


def tend() -> None:
    """Every minute or so, on the machine that handed videos over: a zip the other machine has unpacked (or whose job
    is gone) is dropped; one it could not reach over the network is put in Storage for it."""
    if time.time() - _srv["tend_at"] < 60:
        return
    _srv["tend_at"] = time.time()
    files = sorted(_out().glob("*.json"))
    if files and _lan_on():
        try:
            serve()   # after a restart, still offered
        except OSError:
            pass
    if not files:
        return
    from . import hub

    base = hub._base(cloud._settings())
    for meta in files:
        jid = meta.stem
        zf = meta.with_suffix(".zip")
        try:
            job = cloud._db("GET", f"{base}/hub/jobs/{jid}")
        except Exception:  # noqa: BLE001 - tried again next round
            continue
        pk = (job or {}).get("pack") if isinstance(job, dict) else None
        if not pk or pk.get("got") or pk.get("by") != cloud.worker_id():
            zf.unlink(missing_ok=True)
            meta.unlink(missing_ok=True)
            continue
        if pk.get("want_cloud") and not pk.get("path") and zf.is_file():
            path = _path(jid)
            try:
                cloud.storage_put(path, zf.read_bytes(), "application/zip", timeout=1800)
                cloud._db("PATCH", f"{base}/hub/jobs/{jid}/pack", {"path": path, "want_cloud": None})
                cloud._db("PUT", f"{base}/hub/qrev", hub._ms())
            except Exception:  # noqa: BLE001 - tried again next round
                pass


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
    lan, token, path = [], "", ""
    if _lan_on():
        try:
            serve()
            ips = lan_ips()
        except OSError as e:
            ips = []
            log(f"Không mở được cổng {_port()} cho mạng LAN ({e}): gửi qua Storage.")
        if ips:
            token = secrets.token_urlsafe(24)
            zpath.replace(_out() / f"{jid}.zip")
            (_out() / f"{jid}.json").write_text(json.dumps({"token": token, "size": size, "to": to, "at": time.time()}), encoding="utf-8")
            lan = [f"http://{ip}:{_port()}/h/{jid}" for ip in ips]
            log(f"Giữ gói trên máy này; máy {to} tải qua mạng LAN ({', '.join(ips)}:{_port()}), không được thì qua Storage.")
    if not lan:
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
                                                 "stage": "clips", "pack": {"path": path, "size": size, "by": cloud.worker_id(), "at": hub._ms(), **({"lan": lan, "token": token} if lan else {})},
                                                 "error": "", "updated": hub._ms()})
    cloud._db("PUT", f"{base}/hub/qrev", hub._ms())
    db.log(vid, f"Đã giao cho máy {to}: kịch bản, giọng đọc và {sum(1 for _ in (proj / 'images').glob('*.png'))} ảnh {'qua mạng LAN' if lan else 'ở Storage'}; máy đó làm tiếp từ clip AI.")


def unpack(vid: int, job: dict, log) -> None:
    """Put a packed video into this machine's new video `vid` (its folder and details), and remove the zip."""
    from . import jobs

    pk = job.get("pack") or {}
    work = config.DATA / "handoff"
    work.mkdir(parents=True, exist_ok=True)
    zpath = work / f"in_{vid}.zip"
    from . import hub

    jid = str((db.get_video(vid).get("meta") or {}).get("hub") or "")
    via, errs = "", []
    for url in pk.get("lan") or []:
        try:
            _fetch_lan(str(url), str(pk.get("token") or ""), zpath, int(pk.get("size") or 0))
            via = "lan"
            break
        except Exception as e:  # noqa: BLE001 - the next address, then Storage
            errs.append(f"{url}: {e}"[:160])
    if not via:
        if not pk.get("path"):   # only on the other machine, which this one cannot reach: ask it for a Storage copy
            if jid:
                cloud._db("PATCH", f"{hub._base(cloud._settings())}/hub/jobs/{jid}/pack", {"want_cloud": True})
            raise RuntimeError("Không tải được gói qua mạng LAN (" + "; ".join(errs)[:300] + "); đã nhờ máy gửi đưa lên Storage, sẽ nhận lại sau.")
        cloud.get_file(str(pk["path"]), zpath)
        via = "cloud"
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
    if pk.get("path"):
        cloud.drop_file(str(pk["path"]))
    if jid and pk.get("lan"):   # the first machine may drop its zip now
        try:
            cloud._db("PATCH", f"{hub._base(cloud._settings())}/hub/jobs/{jid}/pack", {"got": True})
        except Exception:  # noqa: BLE001 - it drops it anyway once the job moves on
            pass
    shutil.rmtree(work / "tmp", ignore_errors=True)
    n = sum(1 for _ in (proj / "images").glob("*.png")) if (proj / "images").is_dir() else 0
    log(f"Nhận video từ máy {meta['handed_from']} ({'qua mạng LAN' if via == 'lan' else 'qua Storage'}): kịch bản, giọng đọc và {n} ảnh; làm tiếp từ clip AI.")
