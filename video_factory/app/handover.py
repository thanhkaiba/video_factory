"""Moving channels between machines through the portal's database.

A machine that has been running everything by itself can put its channels on the server (settings, cast and
series memory, a book's text and plan), after which another machine takes them over - or the same machine
carries on as a plain worker. Videos already made stay where they are; a channel is its set-up, not its
archive.

    vf/<owner uid>/channels/<key>   {name, config, youtube, facebook, from, owner, at, workers?, has_logins}
    vf/<owner uid>/chfiles/<key>    {files: {<encoded path>: <base64>}, at}   (cast, series memory, book plan)
    vf/<owner uid>/hub/rev          changes whenever a channel on the server changes

The files live apart from the channel so that listing the channels (the portal, every worker) stays small.
`workers` is set on the portal: the machines allowed to make the channel's videos (see hub.py).

`owner` is the worker that runs the channel now. A machine that hands a channel over marks it so locally
and stops everything automatic for it (comment replies, boosts, source scans, new videos), so two machines
never act for the same channel at once.

Secrets travel only when asked to, and never in the branch the portal page can read: the channels' YouTube
and Facebook logins, and the machine's API keys with the YouTube client file, go to

    vfs/<owner uid>/channels/<key>   {logins}
    vfs/<owner uid>/settings         {data, from, at}

which the database rules close to everyone - only a worker (signed in with the project's service-account
key) reads or writes it. How a machine is paired with the portal is never sent.
"""
from __future__ import annotations

import base64
import hashlib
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


def _vault() -> str:
    """The branch only workers can open."""
    cfg = cloud._settings()
    return f"{cfg['url']}/vfs/{urllib.parse.quote(cfg['uid'], safe='')}"


# The vault has two shelves, and the database rules decide who opens which:
#   gpu/  what a machine that makes videos needs (picture, voice, sound providers)      -> every worker of the owner
#   ai/   what only the AI machine needs (the AI key, YouTube client file, Meta app,
#         and the channels' YouTube / Facebook logins)                                  -> AI machines only
GPU_KEYS = ("hf_token", "openai_tts_key", "provider_keys")
AI_KEYS = ("anthropic_api_key", "claude_code_token", "codex_api_key", "codex_auth_json", "youtube_client_secret", "fb_app_id", "fb_app_secret")
KEY_SETTINGS = GPU_KEYS + AI_KEYS


def _local(keys) -> dict:
    """This machine's own values (what is in its settings file, not what it read from the server)."""
    own = config.load_settings()
    return {k: own.get(k) for k in keys if own.get(k)}


def push_keys() -> list[str]:
    """Put this machine's API keys and the YouTube client file in the vault. Returns the names that were sent."""
    sent: dict = {}
    for shelf, keys in (("gpu", GPU_KEYS), ("ai", AI_KEYS)):
        if shelf == "ai" and "ai" not in cloud.roles():
            continue  # a machine that only makes videos may not write the AI shelf
        data = _local(keys)
        old = cloud._db("GET", f"{_vault()}/{shelf}/settings")
        if isinstance(old, dict) and old.get("data"):  # add to what other machines put there; a key this machine has wins
            prev = json.loads(old["data"])
            if isinstance(prev.get("provider_keys"), dict) or data.get("provider_keys"):
                data["provider_keys"] = {**(prev.get("provider_keys") or {}), **{k: v for k, v in (data.get("provider_keys") or {}).items() if v}}
            data = {**prev, **data}
        cloud._db("PUT", f"{_vault()}/{shelf}/settings", {"data": json.dumps(data, ensure_ascii=False), "from": cloud.worker_id(), "at": int(time.time() * 1000)})
        sent.update(data)
    cloud._db("PUT", f"{_base().rsplit('/', 1)[0]}/keys", {"from": cloud.worker_id(), "at": int(time.time() * 1000), "names": _names(sent)})
    return _names(sent)


def _names(data: dict) -> list[str]:
    return sorted([k for k in data if k != "provider_keys"] + [f"provider:{k}" for k, v in (data.get("provider_keys") or {}).items() if v])


def fetch_secrets() -> dict:
    """What this machine is allowed to read from the vault right now: {"settings": {...}, "logins": {channel key: {...}}}.
    Kept in memory by the caller - nothing here is written to this machine's disk."""
    out = {"settings": {}, "logins": {}}
    for shelf in ("gpu", "ai") if "ai" in cloud.roles() else ("gpu",):
        try:
            e = cloud._db("GET", f"{_vault()}/{shelf}/settings")
        except Exception:  # noqa: BLE001 - not allowed, or nothing there
            continue
        data = json.loads(e["data"]) if isinstance(e, dict) and e.get("data") else {}
        try:  # keys typed on the portal: one entry each, newer than the machines' copy ("" = removed there)
            for name, one in (cloud._db("GET", f"{_vault()}/{shelf}/set") or {}).items():
                val = one.get("v", "") if isinstance(one, dict) else ""
                if name.startswith("provider:"):
                    pk = dict(data.get("provider_keys") or {})
                    pk[name[9:]] = val
                    data["provider_keys"] = pk
                elif name in KEY_SETTINGS:
                    data[name] = val
        except Exception:  # noqa: BLE001
            pass
        if data:
            if data.get("provider_keys"):
                out["settings"]["provider_keys"] = {**out["settings"].get("provider_keys", {}), **{k: v for k, v in data.pop("provider_keys").items() if v}}
            out["settings"].update({k: v for k, v in data.items() if k in KEY_SETTINGS and v})
    if "ai" in cloud.roles():
        try:
            for key, e in (cloud._db("GET", f"{_vault()}/ai/channels") or {}).items():
                if isinstance(e, dict) and e.get("logins"):
                    out["logins"][key] = json.loads(e["logins"])
        except Exception:  # noqa: BLE001
            pass
    return out


def save_key(name: str, value: str) -> None:
    """Replace one value in the vault (a sign-in a tool has just renewed)."""
    shelf = "gpu" if name in GPU_KEYS else "ai"
    cur = cloud._db("GET", f"{_vault()}/{shelf}/settings")
    data = json.loads(cur["data"]) if isinstance(cur, dict) and cur.get("data") else {}
    data[name] = value
    cloud._db("PUT", f"{_vault()}/{shelf}/settings", {"data": json.dumps(data, ensure_ascii=False), "from": cloud.worker_id(), "at": int(time.time() * 1000)})


def save_login(key: str, **parts) -> None:
    """Write a channel's refreshed login back to the vault (the AI machine does this when a token is renewed)."""
    cur = cloud._db("GET", f"{_vault()}/ai/channels/{urllib.parse.quote(key, safe='')}")
    logins = json.loads(cur["logins"]) if isinstance(cur, dict) and cur.get("logins") else {}
    logins.update(parts)
    cloud._db("PUT", f"{_vault()}/ai/channels/{urllib.parse.quote(key, safe='')}", {"logins": json.dumps(logins)})
    cloud.SECRETS["logins"][key] = logins


def pull_keys() -> list[str]:
    """Copy the keys this machine may read from the vault into its own settings (for a machine that should
    keep working without the server). A key the server has replaces the local one."""
    data = fetch_secrets()["settings"]
    if not data:
        raise KeyError("Chưa có API key nào trên server mà máy này được đọc")
    patch = {k: v for k, v in data.items() if k != "provider_keys"}
    if data.get("provider_keys"):
        patch["provider_keys"] = {**(config.load_settings().get("provider_keys") or {}), **data["provider_keys"]}
    config.save_settings(patch)
    return _names(data)


def keys_info() -> dict | None:
    """Which keys are on the server (names only), for the screen."""
    e = cloud._db("GET", f"{_base().rsplit('/', 1)[0]}/keys")
    return e if isinstance(e, dict) else None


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
            out[_fkey(root.parent.name, f.name)] = base64.b64encode(f.read_bytes()).decode()
    return out, skipped


def _fkey(kind: str, name: str) -> str:
    """A database key for a file: keys may not contain . / $ # [ ], so the path is encoded."""
    return base64.urlsafe_b64encode(f"{kind}/{name}".encode()).decode().rstrip("=")


def push(logins: bool = False, hand_over: bool = False, only: list[int] | None = None, keep_owner: bool = False) -> dict:
    """Put this machine's channels on the server. Returns {"pushed": [names], "skipped_files": [...]}."""
    base = _base()
    pushed, skipped = [], []
    for ch in db.list_channels():
        if only and ch["id"] not in only:
            continue
        if ch["config"].get("hub_key") and ch["config"].get("handed_over") and not only:
            continue  # a working copy of a server channel: the server's settings are newer; sent back only when asked by name
        cid = ch["id"]
        files, miss = _files(cid)
        skipped += [f"{ch['name']}: {m}" for m in miss]
        cfg = {k: v for k, v in ch["config"].items() if k not in LOCAL_KEYS}
        key = ch["config"].get("hub_key") or _key(ch["name"])
        now = int(time.time() * 1000)
        # PATCH, not PUT: the machines the portal allowed for the channel stay as they are
        entry = {"name": ch["name"], "config": json.dumps(cfg, ensure_ascii=False), "files": None, "youtube/title": ch.get("yt_title") or "", "youtube/channel_id": ch.get("yt_channel_id") or "",  # (the avatar and stats the server read stay)
                 "facebook": facebook.info(cid).get("page_name", ""), "from": cloud.worker_id(), "owner": "" if hand_over else cloud.worker_id(), "at": now}
        if logins and "ai" in cloud.roles() and (db.get_channel_token(cid) or facebook._all().get(str(cid))):
            entry["has_logins"] = True  # without logins, what the server already holds for the channel stays
        cloud._db("PUT", f"{base.rsplit('/', 1)[0]}/chfiles/{key}", {"files": files, "at": now}, timeout=180)
        cloud._db("PATCH", f"{base}/{key}", entry, timeout=60)
        if logins and "ai" in cloud.roles():
            fb = facebook._all().get(str(cid))  # this machine's own login, not one it reaches through another machine
            yt = db.get_channel_token(cid)
            if yt or fb:  # what this machine holds replaces that side; the other side (connected on the portal) stays
                cur = cloud._db("GET", f"{_vault()}/ai/channels/{key}")
                have = json.loads(cur["logins"]) if isinstance(cur, dict) and cur.get("logins") else {}
                cloud._db("PUT", f"{_vault()}/ai/channels/{key}", {"logins": json.dumps({**have, **({"youtube": yt} if yt else {}), **({"facebook": fb} if fb else {})})})
        taken = {}  # the book episodes and source videos this machine already made: no other machine makes them again
        for v in db.list_videos(cid):
            for raw in (f"ep{v['meta']['episode']}" if v["meta"].get("episode") else "", (v["meta"].get("source") or {}).get("key") or ""):
                if raw:
                    taken[taken_id(raw)] = True
        if taken:
            cloud._db("PATCH", f"{base.rsplit('/', 1)[0]}/hub/taken/{key}", taken)
        pushed.append(ch["name"])
        if keep_owner and not ch["config"].get("hub_key"):  # synced up, still run here: its videos are listed on the server too
            db.save_channel(cid, ch["name"], {**ch["config"], "hub_key": key})
        if hand_over:  # from now on the channel lives on the server: its videos go to whichever allowed machine is free
            db.save_channel(cid, ch["name"], {**ch["config"], "handed_over": True, "hub_key": key, "hub_at": now, "hub_files_at": now})
    if pushed:
        bump()
    return {"pushed": pushed, "skipped_files": skipped}


# Keys of a channel that describe this machine's copy, not the channel: never sent, never taken.
LOCAL_KEYS = ("handed_over", "hub_key", "hub_at", "hub_files_at", "hub_unlinked")


def push_logins(entries: dict) -> list[str]:
    """Send up the YouTube / Facebook logins this machine holds for server channels the server has none for
    (a channel moved up without them). Not one the owner disconnected on the portal. Returns the channel names."""
    if "ai" not in cloud.roles():
        return []
    sent = []
    for ch in db.list_channels():
        key = ch["config"].get("hub_key")
        e = entries.get(key) if key and ch["config"].get("handed_over") else None
        if not isinstance(e, dict):
            continue
        cur = cloud._db("GET", f"{_vault()}/ai/channels/{key}")
        have = json.loads(cur["logins"]) if isinstance(cur, dict) and cur.get("logins") else {}
        gone = e.get("unlinked") or {}
        add = {}
        yt = db.get_channel_token(ch["id"])
        if yt and not have.get("youtube") and not gone.get("youtube"):
            add["youtube"] = yt
        fb = facebook._all().get(str(ch["id"]))
        if fb and not have.get("facebook") and not gone.get("facebook"):
            add["facebook"] = fb
        if not add:
            continue
        cloud._db("PUT", f"{_vault()}/ai/channels/{key}", {"logins": json.dumps({**have, **add})})
        patch = {"has_logins": True}
        if add.get("youtube") and ch.get("yt_title"):
            patch.update({"youtube/title": ch.get("yt_title") or "", "youtube/channel_id": ch.get("yt_channel_id") or ""})
        if add.get("facebook"):
            patch["facebook"] = facebook.info(ch["id"]).get("page_name", "")
        cloud._db("PATCH", f"{_base()}/{key}", patch)
        sent.append(ch["name"])
    return sent


def taken_id(raw: str) -> str:
    """A database key for one episode / source video of a channel (keys may not contain . / $ # [ ])."""
    return hashlib.sha1(raw.encode()).hexdigest()[:20]


def bump() -> None:
    """Tell every machine (and the portal) that a channel on the server changed."""
    cloud._db("PUT", f"{_base().rsplit('/', 1)[0]}/hub/rev", int(time.time() * 1000))


def remote() -> list[dict]:
    """What is on the server: [{key, name, from, owner, at, has_logins, here}] (no secrets)."""
    data = cloud._db("GET", _base()) or {}
    mine = {c["name"]: c for c in db.list_channels()}
    out = []
    for key, e in data.items():
        if not isinstance(e, dict):
            continue
        local = mine.get(e.get("name"))
        out.append({"key": key, "name": e.get("name", key), "from": e.get("from", ""), "owner": e.get("owner", ""), "at": e.get("at", 0), "has_logins": bool(e.get("has_logins")),
                    "youtube": (e.get("youtube") or {}).get("title", ""), "facebook": e.get("facebook", ""),
                    "here": bool(local), "running_here": bool(local) and not local["config"].get("handed_over")})
    return sorted(out, key=lambda x: x["name"].lower())


def pull(key: str, entry: dict | None = None, hub: bool = False) -> dict:
    """Take a channel from the server onto this machine (a new channel here, or its settings refreshed when a
    channel of that name exists) and become its owner. Returns {"id", "name", "logins"}.

    hub=True: the channel stays on the server and this machine only keeps a working copy to make the videos
    the server hands it - it does not become the owner, and nothing automatic runs for it here."""
    base = _base()
    e = entry or cloud._db("GET", f"{base}/{urllib.parse.quote(key, safe='')}", timeout=60)
    if not isinstance(e, dict) or not e.get("name"):
        raise KeyError("Không có kênh này trên server")
    cfg = {k: v for k, v in json.loads(e.get("config") or "{}").items() if k not in LOCAL_KEYS}
    chans = db.list_channels()
    local = next((c for c in chans if c["config"].get("hub_key") == key), None)
    if not hub and not local:  # taking the channel as owner: a channel of this name here is the same channel
        local = next((c for c in chans if c["name"] == e["name"] and not c["config"].get("hub_key")), None)
    # (a working copy never takes over a channel of this machine that happens to have the same name)
    files_url = f"{base.rsplit('/', 1)[0]}/chfiles/{urllib.parse.quote(key, safe='')}"
    files = e.get("files")
    files_at = 0
    if not files:
        files_at = int(cloud._db("GET", f"{files_url}/at") or 0)
        if hub and local and files_at and files_at == int(local["config"].get("hub_files_at") or 0):
            files = {}  # only the settings changed: the cast and book here are already the server's
        else:
            stored = cloud._db("GET", files_url, timeout=180)
            files = (stored or {}).get("files") if isinstance(stored, dict) else None
    if hub:
        cfg.update(handed_over=True, hub_key=key, hub_at=int(e.get("at") or 0), hub_files_at=files_at)
    cid = db.save_channel(local["id"] if local else None, e["name"], cfg)
    for rel, blob in (files or {}).items():
        kind, _, name = base64.urlsafe_b64decode(rel + "=" * (-len(rel) % 4)).decode("utf-8", "replace").partition("/")
        if kind not in ("cast", "books") or "/" in name or ".." in name or not name:
            continue
        folder = (config.DATA / "cast" / str(cid)) if kind == "cast" else book.folder(cid)
        folder.mkdir(parents=True, exist_ok=True)
        (folder / name).write_bytes(base64.b64decode(blob))
    got = False
    vault = None
    if e.get("has_logins") and "ai" in cloud.roles():  # only an AI machine may open the logins
        vault = cloud._db("GET", f"{_vault()}/ai/channels/{urllib.parse.quote(key, safe='')}")
    if isinstance(vault, dict) and vault.get("logins"):
        logins = json.loads(vault["logins"])
        if logins.get("youtube"):
            db.set_channel_token(cid, logins["youtube"], (e.get("youtube") or {}).get("channel_id") or None, (e.get("youtube") or {}).get("title") or None)
            got = True
        if logins.get("facebook"):
            facebook._store(cid, logins["facebook"])
            got = True
    if hub and "ai" in cloud.roles():
        # A login is dropped here only when the owner pressed "Ngắt" on the portal after this machine took it
        # (channels/<key>/unlinked/<what> = when). A login the server simply does not have yet is kept, and
        # sent up (push_logins), never thrown away: it may be the only copy.
        kept = json.loads(vault["logins"]) if isinstance(vault, dict) and vault.get("logins") else {}
        gone = e.get("unlinked") or {}
        seen = dict(local["config"].get("hub_unlinked") or {}) if local else {}
        for what, has, drop in (("youtube", lambda: db.get_channel_token(cid), lambda: db.set_channel_token(cid, None, None, None)),
                                ("facebook", lambda: facebook._all().get(str(cid)), lambda: facebook._store(cid, None))):
            when = int(gone.get(what) or 0)
            if when and not kept.get(what) and when > int(seen.get(what) or 0) and has():
                drop()
            if when:
                seen[what] = when
        if seen:
            db.save_channel(cid, e["name"], {**db.get_channel(cid)["config"], "hub_unlinked": seen})
    if not hub:
        cloud._db("PATCH", f"{base}/{urllib.parse.quote(key, safe='')}", {"owner": cloud.worker_id(), "taken_at": int(time.time() * 1000)})
    return {"id": cid, "name": e["name"], "logins": got}


def release(cid: int, back: bool = False) -> None:
    """Stop (or, with back=True, resume) running a channel on this machine."""
    ch = db.get_channel(cid)
    if not ch:
        raise KeyError("Không có kênh này")
    cfg = dict(ch["config"])
    if back:  # this machine runs the channel itself again: no longer a working copy of the server's
        for k in LOCAL_KEYS:
            cfg.pop(k, None)
    else:
        cfg["handed_over"] = True
    db.save_channel(cid, ch["name"], cfg)
    try:  # tell the server who runs it now (best effort: the local switch is what matters)
        cloud._db("PATCH", f"{_base()}/{ch['config'].get('hub_key') or _key(ch['name'])}", {"owner": cloud.worker_id() if back else ""})
    except Exception:  # noqa: BLE001
        pass
