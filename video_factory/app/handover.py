"""Moving channels between machines through the portal's database.

A machine that has been running everything by itself can put its channels on the server (settings, cast and
series memory, a book's text and plan), after which another machine takes them over - or the same machine
carries on as a plain worker. Videos already made stay where they are; a channel is its set-up, not its
archive.

    vf/<owner uid>/channels/<key>   {name, config, files, youtube, logins?, from, owner, at}

`owner` is the worker that runs the channel now. A machine that hands a channel over marks it so locally
and stops everything automatic for it (comment replies, boosts, source scans, new videos), so two machines
never act for the same channel at once.

Logins (the YouTube and Facebook tokens) travel only when asked to: they let the next machine publish
without signing in again, and they sit in the owner's own part of the database.
"""
from __future__ import annotations

import base64
import json
import re
import time
import urllib.parse

from . import cast, cloud, config, db
from .pipeline import book, facebook

FILE_CAP = 1_500_000  # one file
TOTAL_CAP = 8_000_000  # all files of one channel


def _base() -> str:
    cfg = cloud._settings()
    return f"{cfg['url']}/vf/{urllib.parse.quote(cfg['uid'], safe='')}/channels"


def _key(name: str) -> str:
    k = re.sub(r"[^a-z0-9]+", "-", cast.slug(name).lower()).strip("-")
    return k[:60] or "kenh"


def _files(cid: int) -> tuple[dict, list[str]]:
    """The channel's small working files as {relative path: base64}; what did not fit is named."""
    out, skipped, total = {}, [], 0
    for root, names in ((config.DATA / "cast" / str(cid), None), (book.folder(cid), ("info.json", "plan.json", "blocks.json"))):
        if not root.exists():
            continue
        for f in sorted(root.iterdir()):
            if not f.is_file() or (names and f.name not in names) or f.suffix.lower() not in (".json", ".jpg", ".jpeg", ".png"):
                continue
            size = f.stat().st_size
            if size > FILE_CAP or total + size > TOTAL_CAP:
                skipped.append(f"{root.parent.name}/{f.name}")
                continue
            total += size
            out[f"{root.parent.name}/{f.name}".replace(".", "%2E")] = base64.b64encode(f.read_bytes()).decode()  # a key may not contain dots
    return out, skipped


def push(logins: bool = False, hand_over: bool = False, only: list[int] | None = None) -> dict:
    """Put this machine's channels on the server. Returns {"pushed": [names], "skipped_files": [...]}."""
    base = _base()
    pushed, skipped = [], []
    for ch in db.list_channels():
        if only and ch["id"] not in only:
            continue
        cid = ch["id"]
        files, miss = _files(cid)
        skipped += [f"{ch['name']}: {m}" for m in miss]
        cfg = {k: v for k, v in ch["config"].items() if k != "handed_over"}
        entry = {"name": ch["name"], "config": json.dumps(cfg, ensure_ascii=False), "files": files, "youtube": {"title": ch.get("yt_title") or "", "channel_id": ch.get("yt_channel_id") or ""},
                 "facebook": facebook.info(cid).get("page_name", ""), "from": cloud.worker_id(), "owner": "" if hand_over else cloud.worker_id(), "at": int(time.time() * 1000), "logins": None}
        if logins:
            fb = facebook.page(cid)
            entry["logins"] = json.dumps({"youtube": db.get_channel_token(cid) or "", "facebook": fb or None})
        cloud._db("PUT", f"{base}/{_key(ch['name'])}", entry, timeout=180)
        pushed.append(ch["name"])
        if hand_over:
            db.save_channel(cid, ch["name"], {**ch["config"], "handed_over": True})
    return {"pushed": pushed, "skipped_files": skipped}


def remote() -> list[dict]:
    """What is on the server: [{key, name, from, owner, at, has_logins, here}] (no secrets)."""
    data = cloud._db("GET", _base()) or {}
    mine = {c["name"]: c for c in db.list_channels()}
    out = []
    for key, e in data.items():
        if not isinstance(e, dict):
            continue
        local = mine.get(e.get("name"))
        out.append({"key": key, "name": e.get("name", key), "from": e.get("from", ""), "owner": e.get("owner", ""), "at": e.get("at", 0), "has_logins": bool(e.get("logins")),
                    "youtube": (e.get("youtube") or {}).get("title", ""), "facebook": e.get("facebook", ""),
                    "here": bool(local), "running_here": bool(local) and not local["config"].get("handed_over")})
    return sorted(out, key=lambda x: x["name"].lower())


def pull(key: str) -> dict:
    """Take a channel from the server onto this machine (a new channel here, or its settings refreshed when a
    channel of that name exists) and become its owner. Returns {"id", "name", "logins"}."""
    base = _base()
    e = cloud._db("GET", f"{base}/{urllib.parse.quote(key, safe='')}", timeout=180)
    if not isinstance(e, dict) or not e.get("name"):
        raise KeyError("Không có kênh này trên server")
    cfg = {k: v for k, v in json.loads(e.get("config") or "{}").items() if k != "handed_over"}
    local = next((c for c in db.list_channels() if c["name"] == e["name"]), None)
    cid = db.save_channel(local["id"] if local else None, e["name"], cfg)
    for rel, blob in (e.get("files") or {}).items():
        rel = rel.replace("%2E", ".")
        kind, _, name = rel.partition("/")
        if kind not in ("cast", "books") or "/" in name or ".." in name or not name:
            continue
        folder = (config.DATA / "cast" / str(cid)) if kind == "cast" else book.folder(cid)
        folder.mkdir(parents=True, exist_ok=True)
        (folder / name).write_bytes(base64.b64decode(blob))
    got = False
    if e.get("logins"):
        logins = json.loads(e["logins"])
        if logins.get("youtube"):
            db.set_channel_token(cid, logins["youtube"], (e.get("youtube") or {}).get("channel_id") or None, (e.get("youtube") or {}).get("title") or None)
            got = True
        if logins.get("facebook"):
            facebook._store(cid, logins["facebook"])
            got = True
    cloud._db("PATCH", f"{base}/{urllib.parse.quote(key, safe='')}", {"owner": cloud.worker_id(), "taken_at": int(time.time() * 1000)})
    return {"id": cid, "name": e["name"], "logins": got}


def release(cid: int, back: bool = False) -> None:
    """Stop (or, with back=True, resume) running a channel on this machine."""
    ch = db.get_channel(cid)
    if not ch:
        raise KeyError("Không có kênh này")
    cfg = dict(ch["config"])
    if back:
        cfg.pop("handed_over", None)
    else:
        cfg["handed_over"] = True
    db.save_channel(cid, ch["name"], cfg)
    try:  # tell the server who runs it now (best effort: the local switch is what matters)
        cloud._db("PATCH", f"{_base()}/{_key(ch['name'])}", {"owner": cloud.worker_id() if back else ""})
    except Exception:  # noqa: BLE001
        pass
