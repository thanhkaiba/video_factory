"""Worker side of the cloud portal.

The portal (a web page on Firebase Hosting) never reaches this machine directly. It writes requests into the
owner's part of a Firebase Realtime Database; this module, running inside the worker, keeps one outgoing
connection open to that database, carries each request to the app's own local API, and writes the answer
back. Nothing listens for incoming connections, so no port has to be opened and no fixed address is needed.

    vf/<owner uid>/workers/<worker id>/info        {name, at, version, working, queued}   (heartbeat)
    vf/<owner uid>/workers/<worker id>/req/<id>    {method, path, body, files, at}        (written by the portal)
    vf/<owner uid>/workers/<worker id>/res/<id>    {status, body, at}                     (written here)

Who may ask: the database rules let only the signed-in owner write under vf/<their uid>, and this worker
only reads the branch of the owner uid it was paired with. The worker signs in with a service-account key
that stays on this machine (Settings). API keys, the AI logins, YouTube/Facebook tokens never leave it:
the portal only ever sees what the local screen would show.

Only the Realtime Database's REST interface is used (no Firebase SDK): streaming for requests, plain calls
for answers. Files the portal wants to show go inline when small and through Firebase Storage when large.
"""
from __future__ import annotations

import base64
import contextlib
import hashlib
import json
import mimetypes
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
import uuid

from . import config

SCOPES = ["https://www.googleapis.com/auth/userinfo.email", "https://www.googleapis.com/auth/firebase.database", "https://www.googleapis.com/auth/devstorage.read_write"]
# A file up to this size travels inside the answer; anything larger goes to Storage and only its link travels. The
# database bills every byte it sends (about 1 USD a GB, to every tab listening): a video's scene pictures sent inline
# (150 KB allowed before) were most of the bill - Storage downloads are far cheaper and mostly free.
INLINE_MAX = 8_000
_state = {"running": False, "connected": False, "error": "", "since": 0.0, "served": 0, "ok_at": 0.0, "denied": False}
_creds = {"obj": None, "key": ""}
_stop = threading.Event()
_sem = threading.Semaphore(4)


def status() -> dict:
    return {**_state, "enabled": bool(config.get("cloud_enabled")) or locked(), "worker": worker_id(), "locked": locked(), "gate": gate(), "paired": bool(pairing()), "must_pair": bool(unpaired()), "mode": mode(),
            "portal_url": portal_url()}


def portal_url() -> str:
    """The portal's address, from the database this machine was paired with (https://<project>.web.app)."""
    import re

    m = re.match(r"https://([a-z0-9-]+?)-default-rtdb\.", str((pairing() or {}).get("db") or config.get("cloud_db_url") or ""))
    return f"https://{m.group(1)}.web.app" if m else ""


def pairing() -> dict | None:
    """The pairing code the portal gave this machine: {"db", "bucket", "api_key", "fn", "uid", "worker", "key",
    "roles"} (and, for testing, "identity" / "storage" addresses). None when the machine is not paired that way."""
    raw = str(config.get("cloud_pairing") or "").strip()
    if not raw and getattr(_borrow, "on", False):   # asking another machine to draw (borrowing): the code kept for that alone
        raw = str(config.get("borrow_pairing") or "").strip()
    if not raw:
        return None
    try:
        d = json.loads(base64.urlsafe_b64decode(raw + "=" * (-len(raw) % 4)))
        return d if isinstance(d, dict) and d.get("uid") and d.get("worker") and d.get("key") and d.get("db") else None
    except Exception:  # noqa: BLE001
        return None


_borrow = threading.local()


@contextlib.contextmanager
def borrowing():
    """Inside: this thread signs in to the hub with the machine's borrow code (borrow_pairing), when it has no pairing
    of its own. A machine that runs by itself (a rented GPU, no portal) asks the owner's other machines to draw this
    way (app/helper.py) and stays what it is: everything that asks "is this a worker of the portal?" reads pairing()
    outside of here and sees none - no lock, no hub jobs, no keys from the server."""
    was = getattr(_borrow, "on", False)
    _borrow.on = True
    try:
        yield
    finally:
        _borrow.on = was


def can_borrow() -> bool:
    """Has this machine a way to reach the owner's other machines: its pairing, or a borrow code?"""
    with borrowing():
        return bool(pairing())


def worker_id() -> str:
    p = pairing()
    if p:
        return str(p["worker"])
    name = str(config.get("cloud_worker_name") or "").strip() or "worker"
    return "".join(c if c.isalnum() or c in "-_" else "-" for c in name)[:40] or "worker"


def _settings() -> dict:
    p = pairing()
    url = str((p or {}).get("db") or config.get("cloud_db_url") or "").strip()
    url, _, query = url.partition("?")  # an address may name the database instance (?ns=...)
    url = url.rstrip("/")
    uid = str((p or {}).get("uid") or config.get("cloud_owner_uid") or "").strip()
    if not p and (not url or not uid or not config.get("cloud_service_account")):
        raise RuntimeError("Máy này chưa được ghép với portal: dán mã ghép nối do portal cấp (Cài đặt → Portal trên cloud).")
    if not url.startswith(("https://", "http://127.0.0.1", "http://localhost")):
        raise RuntimeError("Địa chỉ Realtime Database phải bắt đầu bằng https://")
    return {"url": url, "uid": uid, "query": query, "base": f"{url}/vf/{urllib.parse.quote(uid, safe='')}/workers/{worker_id()}",
            "bucket": str((p or {}).get("bucket") or config.get("cloud_bucket") or "").strip()}


_id = {"token": "", "exp": 0.0, "key": "", "roles": ""}


def _id_token(p: dict) -> str:
    """Sign in as this machine: its key is shown to the server, which answers with a sign-in token saying
    whose worker this is and what it may do. Renewed before it expires (an hour); a machine the owner has
    revoked gets none."""
    mark = hashlib.sha1(json.dumps(p, sort_keys=True).encode()).hexdigest()
    if _id["token"] and _id["key"] == mark and time.time() < _id["exp"] - 300:
        return _id["token"]
    req = urllib.request.Request(f"{str(p['fn']).rstrip('/')}/workerToken", data=json.dumps({"uid": p["uid"], "worker": p["worker"], "key": p["key"]}).encode(), method="POST", headers={"Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=40) as r:
            got = json.loads(r.read())
    except urllib.error.HTTPError as e:
        try:
            why = json.loads(e.read()).get("error")
        except Exception:  # noqa: BLE001
            why = ""
        _id.update(token="", exp=0.0)
        raise RuntimeError(why or f"Server từ chối khoá của máy này (HTTP {e.code}).") from e
    host = str(p.get("identity") or "https://identitytoolkit.googleapis.com").rstrip("/")
    req = urllib.request.Request(f"{host}/v1/accounts:signInWithCustomToken?key={urllib.parse.quote(str(p.get('api_key') or 'none'))}",
                                 data=json.dumps({"token": got["token"], "returnSecureToken": True}).encode(), method="POST", headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=40) as r:
        signed = json.loads(r.read())
    _id.update(token=signed["idToken"], exp=time.time() + float(signed.get("expiresIn") or 3600), key=mark, roles=str(got.get("roles") or ""))
    return _id["token"]


def _token() -> str:
    """What proves this machine to Firebase: its own sign-in when paired by code, else the project's service account."""
    p = pairing()
    if p:
        return _id_token(p)
    raw = str(config.get("cloud_service_account") or "")
    if raw.strip() == "test":  # the test database takes any token
        return "test"
    if _creds["obj"] is None or _creds["key"] != hashlib.sha1(raw.encode()).hexdigest():
        from google.oauth2 import service_account

        _creds["obj"] = service_account.Credentials.from_service_account_info(json.loads(raw), scopes=SCOPES)
        _creds["key"] = hashlib.sha1(raw.encode()).hexdigest()
    c = _creds["obj"]
    if not c.valid:
        from google.auth.transport.requests import Request

        c.refresh(Request())
    return c.token


def _request(url: str, method: str = "GET", data: bytes | None = None, headers: dict | None = None, storage: bool = False) -> urllib.request.Request:
    """A request to the database or to Storage, signed the way this machine signs in."""
    headers = dict(headers or {})
    token = _token()
    if storage:
        headers["Authorization"] = f"{'Firebase' if pairing() else 'Bearer'} {token}"
    else:
        query = [q for q in (_settings()["query"],) if q]
        if pairing():
            query.append("auth=" + urllib.parse.quote(token, safe=""))  # a machine's own sign-in goes in the address
        else:
            headers["Authorization"] = f"Bearer {token}"
        if query:
            url += ("&" if "?" in url else "?") + "&".join(query)
    return urllib.request.Request(url, data=data, method=method, headers=headers)


# The database bills every byte it sends, the TLS handshake included (its certificates are a few KB): a new
# connection for each of the thousands of small calls a day cost more than the data itself. So each thread keeps
# its connection open and reuses it; and a write asks for no echo of what it wrote (print=silent).
_conns = threading.local()


# What this machine downloads from the database, by path (ids folded into *): written to workers/<id>/net every
# 10 minutes, so the paths that cost the most are known without the database's profiler (which is billed too).
_net: dict = {"since": time.time(), "by": {}, "at": 0.0}
_net_lock = threading.Lock()


def _net_key(url: str) -> str:
    path = urllib.parse.urlsplit(url).path.removesuffix(".json")
    parts = [p for p in path.split("/") if p]
    if len(parts) >= 2 and parts[0] in ("vf", "vfs", "vfv", "vfm", "vfk"):
        parts = [parts[0]] + parts[2:]   # the owner's uid
    out = []
    for p in parts[:5]:
        p = urllib.parse.unquote(p)
        out.append("*" if p.startswith("-") or sum(c.isdigit() for c in p) >= 6 or len(p) > 28 else p)
    return "/".join(out) or "/"


def count_net(url: str, n: int, stream: bool = False) -> None:
    k = ("~" if stream else "") + _net_key(url)
    with _net_lock:
        c = _net["by"].setdefault(k, [0, 0])
        c[0] += n
        c[1] += 1


def net_report() -> dict:
    """The meter as it stands: {since, total, top: [[path, bytes, calls], ...]} (a ~ marks a stream)."""
    with _net_lock:
        rows = sorted(([k, v[0], v[1]] for k, v in _net["by"].items()), key=lambda r: -r[1])
        return {"since": int(_net["since"] * 1000), "total": sum(r[1] for r in rows), "top": rows[:15]}


def _send(req: urllib.request.Request, timeout: float):
    """(status, headers, body) over this thread's kept connection to that host (opened again once if it dropped)."""
    import http.client

    u = urllib.parse.urlsplit(req.full_url)
    pool = getattr(_conns, "pool", None)
    if pool is None:
        pool = _conns.pool = {}
    path = u.path + (f"?{u.query}" if u.query else "")
    for attempt in (0, 1):
        c = pool.get(u.netloc)
        if c is None:
            # (plain http only for the local emulator: _settings() lets nothing else but https through)
            c = pool[u.netloc] = (http.client.HTTPConnection if u.scheme == "http" else http.client.HTTPSConnection)(u.netloc, timeout=timeout)
        try:
            c.timeout = timeout
            if c.sock is not None:
                c.sock.settimeout(timeout)
            c.request(req.get_method(), path, body=req.data, headers=dict(req.header_items()))
            r = c.getresponse()
            raw = r.read()
            count_net(req.full_url, len(raw) + sum(len(k) + len(v) + 4 for k, v in r.headers.items()) + 17)
            return r.status, r.headers, raw
        except (http.client.HTTPException, OSError):
            c.close()
            pool.pop(u.netloc, None)
            if attempt:
                raise


def _db(method: str, url: str, data=None, timeout: float = 30, params: dict | None = None, seen: dict | None = None, echo: bool = False):
    """One REST call. `params` are query options such as {"orderBy": '"status"', "equalTo": '"queued"'}.
    `seen`, when given, receives the answer's "Date" header (the server's own time, see _set_clock).
    A PUT, PATCH or DELETE answers nothing (None) unless `echo` asks for what was written."""
    body = None if data is None else json.dumps(data).encode()
    params = dict(params or {})
    if method in ("PUT", "PATCH", "DELETE") and not echo:
        params["print"] = "silent"
    query = ("?" + urllib.parse.urlencode(params)) if params else ""
    req = _request(url + ".json" + query, method, body, {"Content-Type": "application/json"})
    status, headers, raw = _send(req, timeout)
    if status >= 400:
        import io as _io

        raise urllib.error.HTTPError(req.full_url.split("?")[0], status, headers.get("Status", "") or str(status), headers, _io.BytesIO(raw))
    if seen is not None:
        seen["date"] = headers.get("Date", "")
    return json.loads(raw or b"null")


# ---------------------------------------------------------------- one clock for everybody: the server's
# This machine's clock, another machine's and the browser's can each be minutes off, and every "is it still
# on?" / "is this request too old?" compares a time written by one with the clock of another. So what is
# written is the server's time: a browser and the heartbeat write {".sv": "timestamp"} (the database fills
# it in), and this machine counts its own times from the server's clock, which it learns at each heartbeat.
SERVER_TIME = {".sv": "timestamp"}
_clock = {"off": 0.0}  # the server's clock minus this machine's, in ms


def now_ms() -> int:
    """The time as the server counts it (this machine's own clock until the first heartbeat got through)."""
    return int(time.time() * 1000 + _clock["off"])


def _set_clock(at, date: str, sent: float, got: float) -> None:
    """Learn how far this machine's clock is from the server's, from a write made between `sent` and `got`:
    `at` is the time the server filled in (it answers with what it wrote); without it, the answer's Date
    header (whole seconds) does."""
    if got - sent > 10:
        return  # too slow an answer to tell when in between the server looked at its clock
    if isinstance(at, (int, float)) and not isinstance(at, bool) and at > 0:
        server = float(at)
    else:
        try:
            from email.utils import parsedate_to_datetime

            server = parsedate_to_datetime(date).timestamp() * 1000 + 500
        except Exception:  # noqa: BLE001 - nothing to learn from: the offset known so far stays
            return
    _clock["off"] = server - (sent + got) / 2 * 1000


# ---------------------------------------------------------------- answering one request
# Made fresh each time the app starts and known only inside it: a request carrying it came through the portal (which
# checked who may see what), not from someone typing in a browser on this machine.
PORTAL_KEY = __import__("secrets").token_hex(24)


def _local(method: str, path: str, body, files: list | None) -> tuple[int, str, bytes]:
    """Carry a request to this app's own API. Returns (status, content type, raw answer)."""
    url = f"http://127.0.0.1:{int(config.get('port') or 8765)}{path}"
    headers, data = {"X-From-Portal": "1", "X-VF-Key": PORTAL_KEY}, None
    if files:  # the portal sent files (a voice sample, reference pictures): rebuild the form
        boundary = uuid.uuid4().hex
        parts = []
        for k, v in (body or {}).items():
            parts.append(f"--{boundary}\r\nContent-Disposition: form-data; name=\"{k}\"\r\n\r\n{v}\r\n".encode())
        for f in files:
            parts.append(f"--{boundary}\r\nContent-Disposition: form-data; name=\"{f['field']}\"; filename=\"{f['name']}\"\r\nContent-Type: {f.get('type') or 'application/octet-stream'}\r\n\r\n".encode() + base64.b64decode(f["data"]) + b"\r\n")
        data = b"".join(parts) + f"--{boundary}--\r\n".encode()
        headers["Content-Type"] = f"multipart/form-data; boundary={boundary}"
    elif body is not None:
        data = json.dumps(body).encode()
        headers["Content-Type"] = "application/json"
    elif method in ("POST", "PUT"):
        data = b""
    req = urllib.request.Request(url, data=data, method=method, headers=headers)
    try:
        with urllib.request.urlopen(req, timeout=600) as r:
            return r.status, r.headers.get("Content-Type", ""), r.read()
    except urllib.error.HTTPError as e:
        return e.code, e.headers.get("Content-Type", ""), e.read()


PREVIEW_TTL = 36 * 3600  # a video put in Storage for the portal is removed after this long


def _shrink_image(raw: bytes, edge: int = 480) -> tuple[bytes, str] | None:
    """A picture at the size a browser list shows it (the portal never needs the full-size file to look at)."""
    try:
        import io

        from PIL import Image

        im = Image.open(io.BytesIO(raw)).convert("RGB")
        im.thumbnail((edge, edge))
        buf = io.BytesIO()
        im.save(buf, "JPEG", quality=78, optimize=True)
        return buf.getvalue(), "image/jpeg"
    except Exception:  # noqa: BLE001 - not a picture PIL reads: send it as it is
        return None


def _preview_video(raw: bytes, key: str) -> bytes:
    """A light copy of a video for watching in the portal (480 px, low bitrate): several times smaller than
    the finished file, which stays on this machine. Made once per video and kept on disk."""
    import subprocess

    folder = config.DATA / "tmp" / "previews"
    folder.mkdir(parents=True, exist_ok=True)
    out = folder / f"{key}.mp4"
    if not out.exists() or out.stat().st_size < 1000:
        src = folder / f"{key}.src.mp4"
        src.write_bytes(raw)
        try:
            subprocess.run([config.find_tool("ffmpeg"), "-y", "-v", "error", "-i", str(src), "-vf", "scale=-2:'min(480,ih)'", "-r", "24", "-c:v", "libx264", "-preset", "veryfast", "-crf", "31",
                            "-c:a", "aac", "-b:a", "64k", "-ac", "1", "-movflags", "+faststart", str(out)], stdin=subprocess.DEVNULL, capture_output=True, timeout=1800, check=True)
        except Exception:  # noqa: BLE001 - no light copy: the original is sent
            return raw
        finally:
            src.unlink(missing_ok=True)
        for old in sorted(folder.glob("*.mp4"), key=lambda f: f.stat().st_mtime)[:-40]:  # keep the last 40 on disk
            old.unlink(missing_ok=True)
    return out.read_bytes() if out.exists() and 1000 < out.stat().st_size < len(raw) else raw


def _stored() -> dict:
    try:
        return json.loads((config.DATA / "cloud_files.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def _stored_save(d: dict) -> None:
    (config.DATA / "cloud_files.json").write_text(json.dumps(d), encoding="utf-8")


def _file_answer(cfg: dict, path: str, small: bool = False, inline: bool = False) -> dict:
    """A picture, sound or video the portal wants to show. To keep what goes through Firebase (and what it
    costs) small: a picture is sent at list size, a video as a light preview copy, a video already in Storage
    is not uploaded again, and what was put there is removed after a day and a half."""
    status, ctype, raw = _local("GET", path, None, None)
    if status != 200:
        return {"status": status, "body": json.dumps({"detail": "Không có file này"})}
    ctype = ctype.split(";")[0] or mimetypes.guess_type(path)[0] or "application/octet-stream"
    mark = hashlib.sha1((path.split("?")[0] + str(len(raw))).encode()).hexdigest()[:16]
    if small and ctype.startswith("image/"):
        got = _shrink_image(raw)
        if got:
            raw, ctype = got
    # inline: asked for a picture as base64 in the answer itself (a few at a time, small: what Storage is for otherwise)
    if len(raw) <= INLINE_MAX or (inline and ctype.startswith("image/") and len(raw) <= 400_000):
        return {"status": 200, "body": json.dumps({"url": f"data:{ctype};base64,{base64.b64encode(raw).decode()}"})}
    if not cfg["bucket"]:
        return {"status": 400, "body": json.dumps({"detail": "File lớn (video) cần Firebase Storage: nhập tên bucket ở Cài đặt của worker."})}
    host = _storage_host()
    key = f"{mark}{'s' if small else ''}"
    index = _stored()
    kept = index.get(key)
    if kept and time.time() - float(kept.get("at") or 0) < PREVIEW_TTL - 3600:  # already there: no second upload
        return {"status": 200, "body": json.dumps({"url": kept["url"]})}
    if small and ctype.startswith("video/"):
        raw = _preview_video(raw, mark)
    name = f"vf/{cfg['uid']}/{worker_id()}/{key}_{path.split('?')[0].rsplit('/', 1)[-1]}"
    token = storage_put(name, raw, ctype)
    url = f"{host}/v0/b/{cfg['bucket']}/o/{urllib.parse.quote(name, safe='')}?alt=media&token={token}"
    index[key] = {"name": name, "url": url, "at": time.time(), "bytes": len(raw)}
    _stored_save(index)
    return {"status": 200, "body": json.dumps({"url": url})}


def _clean_storage() -> None:
    """Remove from Storage what this machine put there for the portal more than a day and a half ago."""
    index = _stored()
    old = [k for k, v in index.items() if time.time() - float(v.get("at") or 0) > PREVIEW_TTL]
    for k in old:
        drop_file(index[k]["name"])
        index.pop(k, None)
    if old:
        _stored_save(index)


STALE_REQ = 180  # a request older than this is not run: whoever asked has stopped waiting
SEEN_KEEP = 600  # a finished request's id is remembered this long (it leaves the inbox at once; this covers a removal that failed)
_seen: dict[str, float | None] = {}  # request id -> None while it is being answered, else when it was (time.monotonic)
_seen_lock = threading.Lock()


def _admit(rid: str) -> str:
    """"" = answer this request; "running" / "done" = it is being answered already, or was a moment ago.
    The stream starts again every 50 minutes and after every network drop, and each start delivers all that
    is still in the inbox: without this a long command still running (a push, an AI call) would run twice."""
    with _seen_lock:
        if rid in _seen:
            return "running" if _seen[rid] is None else "done"
        _seen[rid] = None
        return ""


def _finished(rid: str) -> None:
    with _seen_lock:
        now = time.monotonic()
        _seen[rid] = now
        for k in [k for k, t in _seen.items() if t is not None and now - t > SEEN_KEEP]:
            del _seen[k]
        done = sorted((t, k) for k, t in _seen.items() if t is not None)
        for _, k in done[:max(0, len(done) - 500)]:  # never more than 500 finished ids kept, whatever arrives
            del _seen[k]


def _handle(cfg: dict, rid: str, req: dict) -> None:
    """Answer one request, once, however many times the stream delivers it."""
    state = _admit(rid)
    if state:
        if state == "done":  # answered, yet still in the inbox: removing it failed then, so again now
            try:
                _db("DELETE", f"{cfg['base']}/req/{rid}")
            except Exception:  # noqa: BLE001
                pass
        return
    try:
        _answer(cfg, rid, req)
    finally:
        _finished(rid)


# The same question asked again within a short while gets the same answer, kept here: its tag is then the one the page
# already holds, so the answer travels as "same as you have" (a few bytes) instead of the whole list. This holds for every
# page, also one opened before an update of the portal that still asks every few seconds: each answer that travels is
# billed by the database. The machine's activity is kept 2 minutes, anything else 5 seconds; any change made from the
# portal (a POST, PUT or DELETE) forgets them all.
_ans_cache: dict = {}


def _cached_local(method: str, path: str, body, files):
    if method != "GET":
        _ans_cache.clear()
        return _local(method, path, body, files)
    ttl = 120 if path.split("?")[0] == "/api/worker/activity" else 5
    hit = _ans_cache.get(path)
    if hit and time.time() - hit[0] < ttl:
        return hit[1]
    out = _local(method, path, body, files)
    if out[0] == 200:
        _ans_cache[path] = (time.time(), out)
        if len(_ans_cache) > 200:
            _ans_cache.pop(next(iter(_ans_cache)))
    return out


_managers: dict = {}  # (channel key, manager) -> (when looked, may)


def _manager_may(cfg: dict, who: str, method: str, path: str) -> bool:
    """A channel manager's request (the database checked it really is them) runs only on a video of a channel they
    manage; their other pages (voices, research, channel art) are not tied to a video."""
    import re

    from . import db

    if path.startswith("/api/system/tailscale"):   # the owner's own network: the owner alone joins a machine to it
        return False
    m = re.match(r"^/api/videos/(\d+)(?:/|$|\?)", path)
    if not m:
        return not path.startswith(("/api/videos", "/files/"))
    v = db.get_video(int(m.group(1)))
    ch = db.get_channel(v["channel_id"]) if v else None
    key = str((ch or {}).get("config", {}).get("hub_key") or "")
    if not key:
        return False
    hit = _managers.get((key, who))
    if hit and time.time() - hit[0] < 300:
        return hit[1]
    base = f"{cfg['url']}/vf/{urllib.parse.quote(cfg['uid'], safe='')}"
    may = bool(_db("GET", f"{base}/channels/{urllib.parse.quote(key, safe='')}/managers/{urllib.parse.quote(who, safe='')}"))
    _managers[(key, who)] = (time.time(), may)
    return may


def _answer(cfg: dict, rid: str, req: dict) -> None:
    with _sem:
        try:
            method, path = str(req.get("method") or "GET").upper(), str(req.get("path") or "")
            age = (now_ms() - float(req.get("at") or 0)) / 1000  # both by the server's clock (a portal page not yet reloaded still writes the browser's)
            if age > STALE_REQ:
                # Asked long ago (the worker was off, or busy): it is not run now. Said in an answer, not by
                # silence: a portal that is still waiting learns why, and one that left never reads it.
                ans = {"status": 408, "body": json.dumps({"detail": f"Yêu cầu này gửi từ {int(age)} giây trước nên máy không thực hiện nữa (máy vừa bật lại hoặc đang bận; nếu bạn vừa bấm xong thì đồng hồ của thiết bị đang lệch). Hãy thử lại."})}
            elif method not in ("GET", "POST", "PUT", "DELETE") or not path.startswith(("/api/", "/files/")) or ".." in path or "\n" in path:
                ans = {"status": 400, "body": json.dumps({"detail": "Yêu cầu không hợp lệ."})}
            elif req.get("who") and not _manager_may(cfg, str(req["who"]), method, path):
                ans = {"status": 403, "body": json.dumps({"detail": "Bạn không quản lý kênh của video này."})}
            elif req.get("want") == "file":
                ans = _file_answer(cfg, path, bool(req.get("small")), bool(req.get("inline")))
            else:
                if path.split("?")[0] == "/api/settings" and isinstance(req.get("body"), dict):
                    # how this machine is paired with its owner is changed only at the machine itself
                    req["body"] = {k: v for k, v in req["body"].items() if not k.startswith("cloud_")}
                status, ctype, raw = _cached_local(method, path, req.get("body"), req.get("files"))
                text = raw.decode("utf-8", "replace") if "json" in ctype or "text" in ctype else json.dumps({"binary": True})
                ans = {"status": status, "body": text}
                if method == "GET" and status == 200:
                    # The portal asks for the same lists again and again. When nothing changed since the copy
                    # it holds, a few bytes say so instead of the whole list travelling through Firebase again.
                    tag = hashlib.sha1(raw).hexdigest()[:16]
                    ans = {"status": 304, "body": ""} if req.get("etag") == tag else {**ans, "etag": tag}
            _db("PUT", f"{cfg['base']}/res/{rid}", {**ans, "at": now_ms()})
            _state["served"] += 1
            if method != "GET":  # what the owner made this machine do from the portal
                from . import remote

                remote.audit("command", f"{method} {path.split('?')[0]}", "ok" if int(ans.get("status") or 0) < 400 else f"lỗi {ans.get('status')}", "portal")
        except Exception as e:  # noqa: BLE001 - the portal must get an answer, not wait for nothing
            try:
                _db("PUT", f"{cfg['base']}/res/{rid}", {"status": 500, "body": json.dumps({"detail": f"Worker lỗi: {str(e)[:200]}"}), "at": now_ms()})
            except Exception:  # noqa: BLE001
                pass
        finally:
            try:
                _db("DELETE", f"{cfg['base']}/req/{rid}")
            except Exception:  # noqa: BLE001
                pass


# ---------------------------------------------------------------- the connection
def _heartbeat(cfg: dict) -> None:
    from . import _version, db, hub, jobs, llm

    vids = db.list_videos()
    seen: dict = {}
    sent = time.time()
    got = _db("PATCH", f"{cfg['base']}/info", {
        "name": str(config.get("cloud_worker_name") or worker_id()), "at": SERVER_TIME, "version": getattr(_version, "VERSION", ""),
        "port": int(getattr(config, "RUN_PORT", 0) or config.get("port") or 8765),   # the portal's link to this machine's own screen
        "roles": roles(), "mode": mode(), "ai_ready": bool("ai" in roles() and llm.available(llm.provider_for("writer"))[0]),
        "working": bool(jobs.working()), "queued": sum(1 for v in vids if v["status"] == "queued"), "review": sum(1 for v in vids if v["status"] in ("review", "script_review", "refs")),
        **hub.state(vids),  # setup / busy / available, and what it is doing
    }, seen=seen, echo=time.time() - _clock_echo["at"] > 600)   # the echo carries the server's time (every 10 min; the Date header else)
    if isinstance(got, dict):
        _clock_echo["at"] = time.time()
    _set_clock(got.get("at") if isinstance(got, dict) else None, seen.get("date", ""), sent, time.time())
    if time.time() - _net["at"] > 600:   # the download meter, for the owner (nobody reads it on its own)
        _net["at"] = time.time()
        try:
            _db("PUT", f"{cfg['base']}/net", {**net_report(), "at": SERVER_TIME})
        except Exception:  # noqa: BLE001
            pass


_clock_echo = {"at": 0.0}


def _put_or_drop(url: str, data) -> None:
    """Write data there, or remove what is there when there is nothing (a write without a body is refused)."""
    _db("PUT", url, data) if data else _db("DELETE", url)


def _sweep(cfg: dict) -> None:
    """Answers nobody collected (the portal tab was closed) are removed after ten minutes."""
    # only the names (a few bytes each, not the answers): a name is "p" + the time it was asked (base 36) + a random part
    old = _db("GET", f"{cfg['base']}/res", params={"shallow": "true"}) or {}
    for rid in old:
        try:
            made = int(rid[1:9], 36)
        except ValueError:
            made = 0
        if now_ms() - made > 600_000:
            _db("DELETE", f"{cfg['base']}/res/{rid}")
    _clean_storage()


def _listen(cfg: dict) -> None:
    """One streaming connection: every request the portal writes arrives here at once."""
    req = _request(f"{cfg['base']}/req.json", headers={"Accept": "text/event-stream"})
    with urllib.request.urlopen(req, timeout=75) as r:  # the database sends a keep-alive every 30 s; silence means a dead line
        _state.update(connected=True, error="", since=time.time(), ok_at=time.time(), denied=False)
        if pairing() and not config.get("worker_locked") and mode() != "sync":
            # The first time the server accepts this machine it becomes a worker for good: the link can no
            # longer be switched off here, and without the server's consent it makes no videos.
            config.save_settings({"worker_locked": True, "cloud_enabled": True})
            from . import remote

            remote.ensure_autostart()  # a worker starts with Windows from now on
        event, started = "", time.time()
        for raw in r:
            if _stop.is_set() or time.time() - started > 3000:  # reconnect before the access token expires
                return
            line = raw.decode("utf-8", "replace").rstrip("\r\n")
            if line.startswith("event:"):
                event = line[6:].strip()
            elif line.startswith("data:") and event in ("put", "patch"):
                try:
                    msg = json.loads(line[5:])
                except ValueError:
                    continue
                path, data = (msg or {}).get("path", "/"), (msg or {}).get("data")
                items = data.items() if path == "/" and isinstance(data, dict) else [(path.strip("/").split("/")[0], data)] if path != "/" and isinstance(data, dict) and "/" not in path.strip("/") else []
                for rid, one in items:
                    if isinstance(one, dict) and one.get("path"):
                        threading.Thread(target=_handle, args=(cfg, rid, one), daemon=True).start()
            elif line.startswith("event:") is False and event in ("cancel", "auth_revoked"):
                return


def _loop() -> None:
    _state["running"] = True
    wait, last_beat, last_sweep = 2.0, 0.0, 0.0

    def beat() -> None:
        nonlocal last_sweep
        while not _stop.is_set():
            try:
                cfg = _settings()
                _heartbeat(cfg)
                _state.update(ok_at=time.time(), denied=False)
            except Exception:  # noqa: BLE001 - not reaching the server: the connection loop says why
                _stop.wait(30)
                continue
            from . import hub, social

            # Each step on its own: one that fails (a key the vault refuses, a slow query) must not stop the others.
            steps = [("Key", (lambda: refresh_secrets()) if time.time() - SECRETS["at"] > 300 else None),
                     ("Đăng nhập", (lambda: _put_or_drop(f"{cfg['base']}/logins", social.local_logins())) if "ai" in roles() else None),
                     ("Hub", lambda: hub.beat(cfg)),  # what this machine can do, which server channels it fits, its videos' progress
                     ("Dọn", (lambda: _sweep(cfg)) if time.time() - last_sweep > 600 else None)]
            errors = []
            for name, step in steps:
                if step is None:
                    continue
                try:
                    step()
                except Exception as e:  # noqa: BLE001
                    errors.append(f"{name}: {str(e)[:160]}")
            if time.time() - last_sweep > 600:
                last_sweep = time.time()
            _state["round_error"] = "; ".join(errors)
            _stop.wait(30)

    threading.Thread(target=beat, daemon=True).start()
    threading.Thread(target=_ai_loop, daemon=True).start()
    while not _stop.is_set():
        try:
            cfg = _settings()
            _listen(cfg)
            wait = 2.0
        except Exception as e:  # noqa: BLE001
            why = str(e)[:200]
            if "401" in why or "403" in why or "Permission denied" in why:
                why = "Server từ chối máy này: mã ghép nối không còn hiệu lực, hoặc máy đã bị thu hồi trên portal. Tạo mã mới ở portal (Quản lý máy) rồi dán lại."
                _id.update(token="", exp=0.0)
                _state["denied"] = True
            _state.update(connected=False, error=why)
            wait = min(60.0, wait * 1.7)
        _state["connected"] = False
        _stop.wait(wait)
    _state["running"] = False


# ---------------------------------------------------------------- two kinds of worker
# A machine takes one role or both. "gpu": it owns channels and makes the videos (voice, pictures, sound,
# render) but has no AI login - every AI call is handed to an AI machine through the database. "ai": it is
# logged in to Claude Code / Codex (or holds the API key) and writes for the others. "both": today's
# single machine, which also writes for other machines when they ask.
#
#     vf/<owner uid>/llm/req/<id>   {kind, system, prompt, schema, role, max_tokens, images, from, at, claimed}
#     vf/<owner uid>/llm/res/<id>   {data | error, quota, usage, by, at}
def roles() -> list[str]:
    r = str(_id["roles"] or (pairing() or {}).get("roles") or config.get("cloud_roles") or "both")  # the server's word when paired by code
    return ["gpu", "ai"] if r not in ("gpu", "ai") else [r]


def delegates() -> bool:
    """True when this machine must ask an AI machine instead of calling an AI itself."""
    return bool(config.get("cloud_enabled")) and roles() == ["gpu"]


SECRETS: dict = {"settings": {}, "logins": {}, "at": 0.0}  # what was read from the server's vault, in memory only


def refresh_secrets() -> None:
    """A machine paired by code reads its API keys (and, an AI machine, the channels' logins) from the server.
    Asked again every few minutes, so a key changed on the server reaches every machine, and a machine the
    owner revoked stops getting anything."""
    if not pairing():
        config.OVERLAY.clear()
        return
    from . import handover

    got = handover.fetch_secrets()
    SECRETS.update(settings=got["settings"], logins=got["logins"], at=time.time())
    config.OVERLAY.clear()
    config.OVERLAY.update(got["settings"])


def server_login(channel_name_key: str, what: str):
    """A channel's YouTube token / Facebook entry read from the server (AI machines), or None."""
    return (SECRETS["logins"].get(channel_name_key) or {}).get(what) or None


_ai_seen = {"at": 0.0, "names": []}


def _workers_parts(cfg: dict, parts: tuple) -> dict:
    """The other machines, light: their ids (shallow), then only the parts needed. Reading the whole branch also pulled
    every pending answer (pictures inline), log lists and history of every machine, twice a minute: gigabytes a month."""
    top = cfg["base"].rsplit("/", 1)[0]
    ids = list((_db("GET", top, params={"shallow": "true"}) or {}).keys())
    out: dict = {}
    for wid in ids:
        out[wid] = {}
        for p in parts:
            try:
                v = _db("GET", f"{top}/{urllib.parse.quote(wid, safe='')}/{p}")
            except Exception:  # noqa: BLE001
                v = None
            if v is not None:
                out[wid][p] = v
    return out


def ai_machines() -> list[str]:
    """Names of the AI machines that are on and logged in right now (checked at most every 20 s)."""
    if time.time() - _ai_seen["at"] > 120:
        try:
            cfg = _settings()
            allw = _workers_parts(cfg, ("info",))
            _ai_seen["names"] = [str((w.get("info") or {}).get("name") or k) for k, w in allw.items() if isinstance(w, dict)
                                 and "ai" in ((w.get("info") or {}).get("roles") or []) and (w.get("info") or {}).get("ai_ready")
                                 and now_ms() - float((w.get("info") or {}).get("at") or 0) < 100_000]
        except Exception:  # noqa: BLE001
            _ai_seen["names"] = []
        _ai_seen["at"] = time.time()
    return _ai_seen["names"]


def _llm_base(cfg: dict) -> str:
    return f"{cfg['url']}/vf/{urllib.parse.quote(cfg['uid'], safe='')}/llm"


def _pack_images(images) -> list[str]:
    """Pictures for the AI, shrunk so they fit in a database write."""
    import io

    from PIL import Image

    out = []
    for p in list(images or [])[:8]:
        im = Image.open(p).convert("RGB")
        im.thumbnail((1280, 1280))
        buf = io.BytesIO()
        im.save(buf, "JPEG", quality=82)
        out.append(base64.b64encode(buf.getvalue()).decode())
    return out


def _ask_ai_machine(job: dict, wait: float) -> dict:
    """Put a job for an AI machine in the database and wait for its answer (stops at once when the video is
    cancelled or the queue is paused)."""
    from . import llm, proc

    cfg = _settings()
    if not ai_machines():
        raise llm.QuotaError("Không có máy AI nào đang bật và đã đăng nhập AI. Bật máy AI (hoặc đổi vai trò máy này thành \"cả hai\" ở Cài đặt).", time.time() + 300)
    rid = f"{worker_id()}-{int(time.time() * 1000):x}-{uuid.uuid4().hex[:6]}"
    _db("PUT", f"{_llm_base(cfg)}/req/{rid}", {**job, "from": worker_id(), "at": now_ms(), "wait": int(wait)}, timeout=120)
    started, res = time.time(), None
    try:
        while res is None:
            proc.check()
            if time.time() - started > wait:
                raise llm.LLMError("Máy AI không trả lời trong thời gian cho phép.")
            time.sleep(1.5)
            try:
                res = _db("GET", f"{_llm_base(cfg)}/res/{rid}")
            except Exception:  # noqa: BLE001 - a network blip: keep waiting
                res = None
    finally:
        for part in ("req", "res"):
            try:
                _db("DELETE", f"{_llm_base(cfg)}/{part}/{rid}")
            except Exception:  # noqa: BLE001
                pass
    return res


def remote_llm(kind: str, system: str, prompt: str, schema: dict | None = None, role: str = "writer", images=None, max_tokens: int = 32000):
    """Ask an AI machine. Returns what llm.ask / llm.research would; raises llm's own errors (out of quota
    pauses the queue here exactly as it would on a single machine)."""
    from . import llm

    res = _ask_ai_machine({"kind": kind, "system": system, "prompt": prompt, "schema": json.dumps(schema) if schema else "", "role": role,
                           "max_tokens": int(max_tokens), "images": _pack_images(images)}, llm.CLI_TIMEOUT + 900)
    u = res.get("usage") or {}
    if u.get("calls"):
        llm._count(u.get("input", 0), u.get("output", 0), u.get("cost_usd", 0.0), provider=u.get("provider") or "claude_code", model=u.get("model") or "")
    if res.get("error"):
        if res.get("quota") is not None:
            raise llm.QuotaError(f"{res['error']} (máy AI: {res.get('by', '?')})", float(res["quota"]) or None)
        raise llm.LLMError(f"{res['error']} (máy AI: {res.get('by', '?')})")
    return (res.get("text", ""), bool(res.get("web"))) if kind == "research" else json.loads(res["data"])


class ServiceError(RuntimeError):
    """A publishing / comment call failed on the AI machine (its message says why)."""


def remote_service(name: str, args: dict, wait: float = 600):
    """Have the AI machine do a publishing or comment call (see social.py) and return its result."""
    res = _ask_ai_machine({"kind": "svc", "name": name, "args": json.dumps(args, ensure_ascii=False)}, wait)
    if res.get("error"):
        raise ServiceError(f"{res['error']} (máy AI: {res.get('by', '?')})")
    return json.loads(res.get("data") or "null")


_logins_seen = {"at": 0.0, "data": {}}


def remote_logins() -> dict:
    """{channel key: {"youtube", "facebook", ..., "by"}}: what the AI machines that are on are signed in to."""
    if time.time() - _logins_seen["at"] > 120:
        try:
            cfg = _settings()
            allw = _workers_parts(cfg, ("info", "logins"))
            merged: dict = {}
            for wid, w in allw.items():
                info = (w or {}).get("info") or {}
                if wid == worker_id() or "ai" not in (info.get("roles") or []) or now_ms() - float(info.get("at") or 0) > 100_000:
                    continue
                for key, e in ((w or {}).get("logins") or {}).items():
                    cur = merged.setdefault(key, {"by": info.get("name") or wid})
                    cur.update({k: v for k, v in e.items() if v and not cur.get(k)})
            _logins_seen["data"] = merged
        except Exception:  # noqa: BLE001
            _logins_seen["data"] = {}
        _logins_seen["at"] = time.time()
    return _logins_seen["data"]


def _storage(cfg: dict) -> tuple[str, str]:
    if not cfg["bucket"]:
        raise RuntimeError("Cần Firebase Storage để chuyển video giữa các máy: nhập tên bucket ở Cài đặt → Portal trên cloud (trên cả hai máy).")
    return _storage_host(), cfg["bucket"]


def _storage_host() -> str:
    return str((pairing() or {}).get("storage") or config.get("cloud_storage_url") or "https://firebasestorage.googleapis.com").rstrip("/")


def storage_put(name: str, raw: bytes, ctype: str, timeout: int = 900) -> str:
    """Put a file in Firebase Storage and return a download token for it. The file goes as the request body itself
    (?name=, its own Content-Type): the multipart form (metadata + file) was stored as its metadata part alone, and with
    the X-Goog-Upload-Protocol header that fixes it Storage answered 400. Storage gives the file a download token; when
    it does not, one is set on the file's metadata."""
    host, bucket = _storage(_settings())
    url = f"{host}/v0/b/{bucket}/o?name={urllib.parse.quote(name, safe='')}"
    with urllib.request.urlopen(_request(url, "POST", raw, {"Content-Type": ctype or "application/octet-stream"}, storage=True), timeout=timeout) as r:
        got = json.loads(r.read() or b"{}")
    token = str(got.get("downloadTokens") or "").split(",")[0]
    if not token:
        token = uuid.uuid4().hex
        meta = json.dumps({"metadata": {"firebaseStorageDownloadTokens": token}}).encode()
        urllib.request.urlopen(_request(f"{host}/v0/b/{bucket}/o/{urllib.parse.quote(name, safe='')}", "PATCH", meta,
                                        {"Content-Type": "application/json; charset=utf-8"}, storage=True), timeout=60).read()
    return token


def put_file(path) -> str:
    """Upload a file for another machine to fetch. Returns its name in Storage."""
    cfg = _settings()
    host, bucket = _storage(cfg)
    name = f"vf/{cfg['uid']}/transfer/{uuid.uuid4().hex[:12]}_{path.name}"
    storage_put(name, path.read_bytes(), mimetypes.guess_type(path.name)[0] or "application/octet-stream", timeout=1800)
    return name


def get_file(name: str, dest):
    """Download a transferred file to `dest` and return it."""
    cfg = _settings()
    host, bucket = _storage(cfg)
    req = _request(f"{host}/v0/b/{bucket}/o/{urllib.parse.quote(name, safe='')}?alt=media", storage=True)
    with urllib.request.urlopen(req, timeout=1800) as r, open(dest, "wb") as f:
        while True:
            chunk = r.read(1 << 20)
            if not chunk:
                break
            f.write(chunk)
    return dest


def drop_file(name: str) -> None:
    try:
        cfg = _settings()
        host, bucket = _storage(cfg)
        urllib.request.urlopen(_request(f"{host}/v0/b/{bucket}/o/{urllib.parse.quote(name, safe='')}", "DELETE", storage=True), timeout=60).read()
    except Exception:  # noqa: BLE001 - a leftover file is only clutter
        pass


def _claim(cfg: dict, rid: str) -> bool:
    """Take a job so that two AI machines never do the same one (a write that only succeeds if nobody claimed it)."""
    url = f"{_llm_base(cfg)}/req/{rid}/claimed.json"
    status, headers, raw = _send(_request(url, headers={"X-Firebase-ETag": "true"}), 30)
    if status >= 400:
        raise RuntimeError(f"claim: HTTP {status}")
    etag, cur = headers.get("ETag", ""), json.loads(raw or b"null")
    if cur and cur.get("by") != worker_id() and now_ms() - float(cur.get("at") or 0) < (1800 + 600) * 1000:
        return False  # another machine is on it (a claim older than a full AI call is taken as abandoned)
    put = _request(url + "?print=silent", "PUT", json.dumps({"by": worker_id(), "at": now_ms()}).encode(), {"Content-Type": "application/json", "if-match": etag})
    status, _h, _raw = _send(put, 30)
    if status == 412:  # somebody else was faster
        return False
    if status >= 400:
        raise RuntimeError(f"claim: HTTP {status}")
    return True


def _serve_llm(cfg: dict, rid: str, job: dict) -> None:
    """Do one AI call for another machine with this machine's own AI settings and logins."""
    import shutil
    import tempfile
    from pathlib import Path

    from . import llm

    if now_ms() - float(job.get("at") or 0) > (float(job.get("wait") or llm.CLI_TIMEOUT + 900)) * 1000:
        _db("DELETE", f"{_llm_base(cfg)}/req/{rid}")  # the asker gave up long ago
        return
    if not _claim(cfg, rid):
        return False
    if job.get("kind") == "svc":
        return _serve_service(cfg, rid, job)
    tmp = Path(tempfile.mkdtemp(prefix="vf_llm_"))
    before = llm.get_usage()
    out: dict = {"by": worker_id()}
    try:
        imgs = []
        for i, b in enumerate(job.get("images") or []):
            f = tmp / f"image_{i + 1}.jpg"
            f.write_bytes(base64.b64decode(b))
            imgs.append(f)
        role = job.get("role") if job.get("role") in ("writer", "reviewer") else "writer"
        if job.get("kind") == "research":
            text, web = llm.research(job.get("system", ""), job.get("prompt", ""), role)
            out.update(text=text, web=bool(web))
        else:
            out["data"] = json.dumps(llm.ask(job.get("system", ""), job.get("prompt", ""), json.loads(job.get("schema") or "{}"), role=role, images=imgs, max_tokens=int(job.get("max_tokens") or 32000)), ensure_ascii=False)
    except llm.QuotaError as e:
        out.update(error=str(e)[:500], quota=float(e.retry_at or 0))
    except Exception as e:  # noqa: BLE001
        out["error"] = str(e)[:500]
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    after = llm.get_usage()
    out["usage"] = {"calls": after["calls"] - before["calls"], "input": after["input"] - before["input"], "output": after["output"] - before["output"],
                    "cost_usd": round(after["cost_usd"] - before["cost_usd"], 5), "provider": llm.provider_for(role), "model": llm.model_for(role, llm.provider_for(role))}
    out["at"] = now_ms()
    _db("PUT", f"{_llm_base(cfg)}/res/{rid}", out, timeout=120)
    _state["served"] += 1


_busy: set[str] = set()


def _serve_service(cfg: dict, rid: str, job: dict) -> None:
    """A publishing or comment call for a GPU worker, done with this machine's logins."""
    from . import social

    out: dict = {"by": worker_id()}
    try:
        fn = social.SERVICES.get(str(job.get("name")))
        if not fn:
            raise RuntimeError("Máy AI chạy bản cũ, chưa biết việc này. Cập nhật app trên máy AI.")
        out["data"] = json.dumps(fn(**json.loads(job.get("args") or "{}")), ensure_ascii=False)
    except Exception as e:  # noqa: BLE001
        out["error"] = str(e)[:500]
    out["at"] = now_ms()
    _db("PUT", f"{_llm_base(cfg)}/res/{rid}", out, timeout=120)
    _state["served"] += 1


def _in_thread(cfg: dict, rid: str, job: dict) -> None:
    try:
        if _serve_llm(cfg, rid, job) is False:
            _llm_later[rid] = time.time() + 60   # another machine has it
    finally:
        _busy.discard(rid)


_llm_wake = threading.Event()
_llm_watching = {"on": False}
_llm_jobs: dict = {}    # the calls in the inbox as read once (a call does not change, but for its claim)
_llm_later: dict = {}   # calls another machine is doing: looked at again after this time


def _llm_watch() -> None:
    """A stream on the AI inbox: any new call wakes the AI loop at once (it then reads the inbox)."""
    while not _stop.is_set():
        try:
            cfg = _settings()
            req = _request(f"{_llm_base(cfg)}/req.json", headers={"Accept": "text/event-stream"})
            with urllib.request.urlopen(req, timeout=75) as r:
                started = time.time()
                for raw in r:
                    if _stop.is_set() or time.time() - started > 3000 or "ai" not in roles():
                        break
                    line = raw.decode("utf-8", "replace")
                    count_net(req.full_url, len(raw), stream=True)
                    if line.startswith("data:") and '"data":null' not in line and line.strip() != "data: null":
                        try:
                            ev = json.loads(line[5:])
                            parts = [p for p in str(ev.get("path") or "").split("/") if p]
                            if not parts and isinstance(ev.get("data"), dict):
                                for rid, j in ev["data"].items():
                                    if isinstance(j, dict) and "from" in j:
                                        _llm_jobs[rid] = j
                            elif len(parts) == 1 and isinstance(ev.get("data"), dict) and "from" in ev["data"]:
                                _llm_jobs[parts[0]] = ev["data"]
                        except Exception:  # noqa: BLE001 - only a copy: the loop reads what it lacks
                            pass
                        _llm_wake.set()
        except Exception:  # noqa: BLE001 - the loop still looks every two minutes without it
            _stop.wait(20)
        if "ai" not in roles():
            _llm_watching["on"] = False
            return


def _ai_loop() -> None:
    """On an AI machine: take the AI calls other machines ask for, one at a time."""
    while not _stop.is_set():
        try:
            if "ai" not in roles():
                _stop.wait(15)
                continue
            if not _llm_watching["on"]:
                _llm_watching["on"] = True
                threading.Thread(target=_llm_watch, daemon=True, name="llm-watch").start()
            cfg = _settings()
            ids = _db("GET", f"{_llm_base(cfg)}/req", params={"shallow": "true"}) or {}
            for gone in [k for k in list(_llm_jobs) if k not in ids]:
                _llm_jobs.pop(gone, None)
                _llm_later.pop(gone, None)
            todo = []
            for rid in ids:
                if rid in _busy or _llm_later.get(rid, 0) > time.time():
                    continue
                job = _llm_jobs.get(rid)
                if job is None:
                    job = _db("GET", f"{_llm_base(cfg)}/req/{urllib.parse.quote(rid, safe='')}")
                    if not isinstance(job, dict):
                        continue
                    _llm_jobs[rid] = job
                if job.get("from") != worker_id():
                    todo.append((rid, job))
            did = False
            for rid, job in sorted(todo, key=lambda x: x[1].get("at") or 0):
                if _stop.is_set():
                    break
                if job.get("kind") == "svc":  # uploads and comment calls run beside the writing, a few at a time
                    if len(_busy) < 3:
                        _busy.add(rid)
                        threading.Thread(target=_in_thread, args=(cfg, rid, job), daemon=True).start()
                        did = True
                    continue
                if _serve_llm(cfg, rid, job) is False:
                    _llm_later[rid] = time.time() + 60   # another machine has it
                else:
                    did = True
            if did:
                _stop.wait(2)
            else:   # nothing to do: wait for the stream to say something came (or two minutes, in case it is down)
                _llm_wake.wait(120)
            _llm_wake.clear()
        except Exception as e:  # noqa: BLE001
            _state["error"] = f"AI: {str(e)[:160]}"
            _stop.wait(10)


_started = time.time()


def locked() -> bool:
    return bool(config.get("worker_locked"))


def must_pair() -> bool:
    """Must this copy be paired with a portal before it does anything? No longer (the owner, 2026-12-07: no portal, every
    machine its own peer; the packaged app is held by its licence instead, license.status). VF_REQUIRE_PAIRING=1 still asks."""
    import os

    return os.environ.get("VF_REQUIRE_PAIRING") == "1"


def mode() -> str:
    """"sync": paired only to put its channels on the server; it keeps running by itself. "" = a worker."""
    return "sync" if str(config.get("cloud_mode") or "") == "sync" and pairing() else ""


def unpaired() -> str:
    """Why this copy cannot be used yet ("" = it is a paired worker, or pairing is not required)."""
    if not must_pair() or locked() or mode() == "sync":
        return ""
    if not pairing():
        return "Bản này chỉ chạy như worker của portal. Dán mã ghép nối do portal cấp (portal → Quản lý máy) để bắt đầu."
    return "Đang chờ server chấp nhận mã ghép nối của máy này." + (f" {_state['error']}" if _state.get("error") else "")


def gate() -> str:
    """Why this machine may not make videos right now ("" = it may). A worker works only while the server
    accepts it: revoked on the portal it stops at once; cut off from the server it stops after half an hour
    (a short network drop does not interrupt a video). A packaged copy that was never paired does not work at all."""
    if unpaired():
        return unpaired()
    if not locked():
        return ""
    if _state.get("denied"):
        return "Máy này đã bị thu hồi quyền trên portal (hoặc mã ghép nối không còn hiệu lực) nên không làm video. Chủ sở hữu tạo mã ghép nối mới ở portal rồi dán vào Cài đặt."
    last = float(_state.get("ok_at") or 0)
    if not last and time.time() - _started < 180:
        return ""  # just started: still connecting
    if time.time() - last > 1800:
        return "Máy này là worker của portal nhưng không liên lạc được với server hơn 30 phút nên tạm ngừng làm video. Kiểm tra mạng; có mạng lại là tự chạy tiếp."
    return ""


def start() -> None:
    """Called at startup and whenever the cloud settings change."""
    if not config.get("cloud_enabled") and not locked() and not (must_pair() and pairing()):
        _stop.set()
        _state.update(connected=False, error="")
        return
    if _state["running"]:
        return
    _stop.clear()
    threading.Thread(target=_loop, daemon=True).start()
    from . import helper

    helper.start()   # draws pictures for the owner's other machines when this one is free (lend_gpu)


def restart() -> None:
    _stop.set()
    for _ in range(40):
        if not _state["running"]:
            break
        time.sleep(0.1)
    _creds["obj"] = None
    _id.update(token="", exp=0.0, roles="")
    SECRETS.update(settings={}, logins={}, at=0.0)
    config.OVERLAY.clear()
    start()


def leave(keep: list[str]) -> dict:
    """Leave the portal for good (the owner, 2026-12-07: "xoá portal firebase"). What this machine read from the server is
    written to its own disk: the API keys (handover.pull_keys) and the channels' YouTube/Facebook logins. The channels
    named in `keep` (their server keys) become this machine's own; every other copy from the server stays as a quiet
    copy (handed_over: nothing automatic runs for it). The machine is then no longer locked to the server."""
    from . import db, handover
    from .pipeline import facebook

    keys, logins = [], {}
    if pairing():
        try:
            keys = handover.pull_keys()
        except KeyError:
            pass
        try:
            logins = handover.fetch_secrets().get("logins") or {}
        except Exception:  # noqa: BLE001 - the server is gone already: keep what is here
            logins = {}
    own, quiet = [], []
    for ch in db.list_channels():
        cfg = dict(ch["config"])
        key = str(cfg.get("hub_key") or "")
        if not key:
            continue
        got = logins.get(key) or {}
        if got.get("youtube") and not db.get_channel_token(ch["id"]):
            db.set_channel_token(ch["id"], got["youtube"], ch.get("yt_channel_id"), ch.get("yt_title"))
        if got.get("facebook") and not facebook._all().get(str(ch["id"])):
            facebook._store(ch["id"], got["facebook"])
        for k in handover.LOCAL_KEYS:
            cfg.pop(k, None)
        if key in keep:
            own.append(ch["name"])
        else:
            cfg["handed_over"] = True
            quiet.append(ch["name"])
        db.save_channel(ch["id"], ch["name"], cfg)
    config.save_settings({"worker_locked": False, "cloud_enabled": False, "cloud_pairing": "", "borrow_pairing": ""})
    restart()
    return {"keys": keys, "own": own, "quiet": quiet}
