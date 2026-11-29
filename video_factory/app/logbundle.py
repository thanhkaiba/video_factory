"""The full log of a machine as one zip, for the portal to download - also when the machine is off.

The heartbeat already shows the portal the last thirty lines of what happened here (remote.audit). This adds the
rest a person needs to see why something went wrong: the whole audit file, the recent videos with their own
logs and errors, the install tasks, the last lines of the ComfyUI and Fish server logs, the machine and its
settings. A paired worker sends one bundle a day and one soon after a failure; the last fourteen are kept in
Firebase Storage and listed under workers/<id>/logs.

Secrets never go in: keys, tokens and logins are left out of the settings, and any of their values that
slipped into a log line is masked.
"""
from __future__ import annotations

import io
import json
import re
import time
import urllib.parse
import urllib.request
import uuid
import zipfile

from . import config

KEEP = 14
_mem = {"sent": 0.0, "after_error": 0.0}
_SECRET_NAME = re.compile(r"key|token|secret|pairing|password|auth_json|service_account", re.I)


def _secrets() -> list[str]:
    """Every secret value this machine holds (its own and those read from the server), to mask in what is sent."""
    vals: list[str] = []

    def walk(v):
        if isinstance(v, dict):
            for x in v.values():
                walk(x)
        elif isinstance(v, list):
            for x in v:
                walk(x)
        elif isinstance(v, str) and len(v) >= 12:
            vals.append(v)

    for src in (config.load_settings(), config.OVERLAY):
        for k, v in src.items():
            if _SECRET_NAME.search(k):
                walk(v)
    try:
        from . import cloud

        walk(cloud.SECRETS.get("logins"))
    except Exception:  # noqa: BLE001
        pass
    return sorted(set(vals), key=len, reverse=True)


def scrub(text: str, secrets: list[str] | None = None) -> str:
    for s in secrets if secrets is not None else _secrets():
        if s in text:
            text = text.replace(s, "***")
    # anything else that looks like a credential (a long token after a key-ish word)
    return re.sub(r"(?i)((?:api[_-]?key|token|secret|authorization|bearer)[\"'=:\s]+)[A-Za-z0-9_\-\.]{16,}", r"\1***", text)


def _tail(path, n: int = 200) -> str:
    try:
        return "\n".join(path.read_text(encoding="utf-8", errors="replace").splitlines()[-n:])
    except OSError:
        return ""


def bundle(reason: str = "") -> bytes:
    """A zip with everything needed to see what this machine did and why something failed. No secrets."""
    from . import _version, db

    secrets = _secrets()
    clean = lambda t: scrub(t, secrets)  # noqa: E731
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("README.txt", f"Video Factory log bundle\nmade: {time.strftime('%Y-%m-%d %H:%M:%S')}\nreason: {reason or 'asked'}\nversion: {getattr(_version, 'VERSION', '')}\n"
                                 "Keys, tokens and logins are not in here; where one appeared in a log line it is shown as ***.\n")
        audit = config.DATA / "audit.jsonl"
        if audit.exists():
            z.writestr("audit.jsonl", clean(audit.read_text(encoding="utf-8", errors="replace")[-2_000_000:]))
        vids = []
        try:
            for v in sorted(db.list_videos(), key=lambda x: -(x.get("updated_at") or 0))[:40]:
                vids.append({"id": v["id"], "channel": v["channel_id"], "title": v["title"] or v["topic"], "status": v["status"], "stage": v["stage"], "error": v["error"],
                             "updated": v.get("updated_at"), "cost": (v["meta"] or {}).get("cost"),
                             "log": [f"{time.strftime('%m-%d %H:%M:%S', time.localtime(ln['ts']))} {ln['msg']}" for ln in db.get_logs(v["id"])[-80:]]})
        except Exception as e:  # noqa: BLE001
            vids = [{"error": str(e)}]
        z.writestr("videos.json", clean(json.dumps(vids, ensure_ascii=False, indent=1)))
        try:
            from .setup import system, tasks

            z.writestr("tasks.json", clean(json.dumps(tasks.all_tasks(), ensure_ascii=False, indent=1, default=str)))
            machine = {"gpu": system.gpu(), "gpus": system.gpus(), "ram_gb": system.ram_gb()}
        except Exception as e:  # noqa: BLE001
            machine = {"error": str(e)}
        settings = {k: v for k, v in config.load_settings().items() if not _SECRET_NAME.search(k)}
        try:
            from . import cloud, jobs

            state = {"cloud": cloud.status(), "queue_pause": jobs.pause_state()}
        except Exception as e:  # noqa: BLE001
            state = {"error": str(e)}
        try:
            channels = [{"id": c["id"], "name": c["name"], "youtube": c.get("yt_connected"), "config": {k: v for k, v in c["config"].items() if not _SECRET_NAME.search(k)}} for c in db.list_channels()]
        except Exception as e:  # noqa: BLE001
            channels = [{"error": str(e)}]
        z.writestr("machine.json", clean(json.dumps({"machine": machine, "state": state, "settings": settings, "channels": channels}, ensure_ascii=False, indent=1, default=str)))
        for name in ("comfyui.log", "fish_server.log", "selfheal.json"):
            t = _tail(config.DATA / name)
            if t:
                z.writestr(name + ("" if name.endswith(".json") else ".tail.txt"), clean(t))
    return buf.getvalue()


def index() -> list[dict]:
    """The bundles this machine has on the server, newest first."""
    from . import cloud

    try:
        rows = cloud._db("GET", f"{cloud._settings()['base']}/logs") or {}
        return sorted(({"id": k, **v} for k, v in rows.items() if isinstance(v, dict)), key=lambda r: -float(r.get("at") or 0))
    except Exception:  # noqa: BLE001
        return []


def send(reason: str) -> dict:
    """Upload a bundle to Storage and list it for the portal. Returns {"url", "bytes"}."""
    from . import cloud, remote

    cfg = cloud._settings()
    host, bucket = cloud._storage(cfg)
    raw = bundle(reason)
    stamp = time.strftime("%Y%m%d_%H%M%S")
    name = f"vf/{cfg['uid']}/{cloud.worker_id()}/logs/{stamp}.zip"
    token, boundary = uuid.uuid4().hex, uuid.uuid4().hex
    meta = json.dumps({"name": name, "contentType": "application/zip", "metadata": {"firebaseStorageDownloadTokens": token}}).encode()
    body = (f"--{boundary}\r\nContent-Type: application/json; charset=utf-8\r\n\r\n".encode() + meta + f"\r\n--{boundary}\r\nContent-Type: application/zip\r\n\r\n".encode() + raw + f"\r\n--{boundary}--\r\n".encode())
    up = cloud._request(f"{host}/v0/b/{bucket}/o?uploadType=multipart&name={urllib.parse.quote(name, safe='')}", "POST", body, {"Content-Type": f"multipart/related; boundary={boundary}"}, storage=True)
    with urllib.request.urlopen(up, timeout=300) as r:
        got = json.loads(r.read() or b"{}")
    token = str(got.get("downloadTokens") or token).split(",")[0]
    url = f"{host}/v0/b/{bucket}/o/{urllib.parse.quote(name, safe='')}?alt=media&token={token}"
    cloud._db("PUT", f"{cfg['base']}/logs/{stamp}", {"name": name, "url": url, "at": int(time.time() * 1000), "bytes": len(raw), "reason": reason[:80]})
    for old in index()[KEEP:]:  # only the last ones are kept
        cloud.drop_file(str(old.get("name") or ""))
        cloud._db("DELETE", f"{cfg['base']}/logs/{old['id']}")
    _mem["sent"] = time.time()
    remote.audit("task", f"Gửi gói nhật ký lên portal ({reason}, {len(raw) // 1024} KB)", "done")
    return {"url": url, "bytes": len(raw)}


def _failed_since(ts: float) -> bool:
    from . import remote

    return any(float(x.get("at") or 0) / 1000 > ts and ("error" in str(x.get("status")) or str(x.get("status")).startswith("lỗi")) for x in remote.audit_tail(60))


def auto() -> None:
    """Called with the heartbeat: a bundle once a day, and one soon after something failed (at most hourly)."""
    from . import cloud

    if config.get("logs_auto_send") is False or not cloud.pairing():
        return
    if not _mem["sent"]:  # after a restart: what the server already has tells when the last one went
        rows = index()
        _mem["sent"] = float(rows[0]["at"]) / 1000 if rows else 1.0
    now = time.time()
    if now - _mem["sent"] > 86400:
        send("hằng ngày")
    elif now - _mem["sent"] > 3600 and now - _mem["after_error"] > 3600 and _failed_since(_mem["sent"]):
        _mem["after_error"] = now
        send("sau khi có lỗi")
