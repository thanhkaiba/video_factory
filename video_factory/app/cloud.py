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
INLINE_MAX = 900_000  # a file up to this size travels inside the answer; a larger one goes to Storage
_state = {"running": False, "connected": False, "error": "", "since": 0.0, "served": 0}
_creds = {"obj": None, "key": ""}
_stop = threading.Event()
_sem = threading.Semaphore(4)


def status() -> dict:
    return {**_state, "enabled": bool(config.get("cloud_enabled")), "worker": worker_id()}


def worker_id() -> str:
    name = str(config.get("cloud_worker_name") or "").strip() or "worker"
    return "".join(c if c.isalnum() or c in "-_" else "-" for c in name)[:40] or "worker"


def _settings() -> dict:
    url = str(config.get("cloud_db_url") or "").strip().rstrip("/")
    uid = str(config.get("cloud_owner_uid") or "").strip()
    if not url or not uid or not config.get("cloud_service_account"):
        raise RuntimeError("Chưa nhập đủ: địa chỉ Realtime Database, mã chủ sở hữu (UID) và khoá service account.")
    if not url.startswith(("https://", "http://127.0.0.1", "http://localhost")):
        raise RuntimeError("Địa chỉ Realtime Database phải bắt đầu bằng https://")
    return {"url": url, "uid": uid, "base": f"{url}/vf/{urllib.parse.quote(uid, safe='')}/workers/{worker_id()}", "bucket": str(config.get("cloud_bucket") or "").strip()}


def _token() -> str:
    """A Google access token for the service account (refreshed when it is about to expire)."""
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


def _db(method: str, url: str, data=None, timeout: float = 30):
    body = None if data is None else json.dumps(data).encode()
    req = urllib.request.Request(url + ".json", data=body, method=method, headers={"Authorization": f"Bearer {_token()}", "Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.loads(r.read() or b"null")


# ---------------------------------------------------------------- answering one request
def _local(method: str, path: str, body, files: list | None) -> tuple[int, str, bytes]:
    """Carry a request to this app's own API. Returns (status, content type, raw answer)."""
    url = f"http://127.0.0.1:{int(config.get('port') or 8765)}{path}"
    headers, data = {"X-From-Portal": "1"}, None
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


def _file_answer(cfg: dict, path: str) -> dict:
    """A picture, sound or video the portal wants to show: inline when small, through Storage when large."""
    status, ctype, raw = _local("GET", path, None, None)
    if status != 200:
        return {"status": status, "body": json.dumps({"detail": "Không có file này"})}
    ctype = ctype.split(";")[0] or mimetypes.guess_type(path)[0] or "application/octet-stream"
    if len(raw) <= INLINE_MAX:
        return {"status": 200, "body": json.dumps({"url": f"data:{ctype};base64,{base64.b64encode(raw).decode()}"})}
    if not cfg["bucket"]:
        return {"status": 400, "body": json.dumps({"detail": "File lớn (video) cần Firebase Storage: nhập tên bucket ở Cài đặt của worker."})}
    name = f"vf/{cfg['uid']}/{worker_id()}/{hashlib.sha1((path + str(len(raw))).encode()).hexdigest()[:16]}_{path.split('?')[0].rsplit('/', 1)[-1]}"
    token = uuid.uuid4().hex
    host = str(config.get("cloud_storage_url") or "https://firebasestorage.googleapis.com").rstrip("/")
    # multipart upload: the metadata carries the download token the portal's link needs
    boundary = uuid.uuid4().hex
    meta = json.dumps({"name": name, "contentType": ctype, "metadata": {"firebaseStorageDownloadTokens": token}}).encode()
    body = (f"--{boundary}\r\nContent-Type: application/json; charset=utf-8\r\n\r\n".encode() + meta + f"\r\n--{boundary}\r\nContent-Type: {ctype}\r\n\r\n".encode() + raw + f"\r\n--{boundary}--\r\n".encode())
    up = urllib.request.Request(f"{host}/v0/b/{cfg['bucket']}/o?uploadType=multipart&name={urllib.parse.quote(name, safe='')}", data=body, method="POST",
                                headers={"Authorization": f"Bearer {_token()}", "Content-Type": f"multipart/related; boundary={boundary}"})
    with urllib.request.urlopen(up, timeout=900) as r:
        got = json.loads(r.read() or b"{}")
    token = str(got.get("downloadTokens") or token).split(",")[0]
    return {"status": 200, "body": json.dumps({"url": f"{host}/v0/b/{cfg['bucket']}/o/{urllib.parse.quote(name, safe='')}?alt=media&token={token}"})}


def _handle(cfg: dict, rid: str, req: dict) -> None:
    with _sem:
        try:
            method, path = str(req.get("method") or "GET").upper(), str(req.get("path") or "")
            if time.time() - float(req.get("at") or 0) / 1000 > 180:
                ans = None  # asked long ago (the worker was off): the portal stopped waiting, do not run it now
            elif method not in ("GET", "POST", "PUT", "DELETE") or not path.startswith(("/api/", "/files/")) or ".." in path or "\n" in path:
                ans = {"status": 400, "body": json.dumps({"detail": "Yêu cầu không hợp lệ."})}
            elif req.get("want") == "file":
                ans = _file_answer(cfg, path)
            else:
                if path.split("?")[0] == "/api/settings" and isinstance(req.get("body"), dict):
                    # how this machine is paired with its owner is changed only at the machine itself
                    req["body"] = {k: v for k, v in req["body"].items() if not k.startswith("cloud_")}
                status, ctype, raw = _local(method, path, req.get("body"), req.get("files"))
                text = raw.decode("utf-8", "replace") if "json" in ctype or "text" in ctype else json.dumps({"binary": True})
                ans = {"status": status, "body": text}
            if ans is not None:
                _db("PUT", f"{cfg['base']}/res/{rid}", {**ans, "at": int(time.time() * 1000)})
                _state["served"] += 1
        except Exception as e:  # noqa: BLE001 - the portal must get an answer, not wait for nothing
            try:
                _db("PUT", f"{cfg['base']}/res/{rid}", {"status": 500, "body": json.dumps({"detail": f"Worker lỗi: {str(e)[:200]}"}), "at": int(time.time() * 1000)})
            except Exception:  # noqa: BLE001
                pass
        finally:
            try:
                _db("DELETE", f"{cfg['base']}/req/{rid}")
            except Exception:  # noqa: BLE001
                pass


# ---------------------------------------------------------------- the connection
def _heartbeat(cfg: dict) -> None:
    from . import _version, db, jobs

    vids = db.list_videos()
    _db("PATCH", f"{cfg['base']}/info", {
        "name": str(config.get("cloud_worker_name") or worker_id()), "at": int(time.time() * 1000), "version": getattr(_version, "VERSION", ""),
        "working": bool(jobs.working()), "queued": sum(1 for v in vids if v["status"] == "queued"), "review": sum(1 for v in vids if v["status"] in ("review", "script_review", "refs")),
    })


def _sweep(cfg: dict) -> None:
    """Answers nobody collected (the portal tab was closed) are removed after ten minutes."""
    old = _db("GET", f"{cfg['base']}/res") or {}
    for rid, r in old.items():
        if isinstance(r, dict) and time.time() * 1000 - float(r.get("at") or 0) > 600_000:
            _db("DELETE", f"{cfg['base']}/res/{rid}")


def _listen(cfg: dict) -> None:
    """One streaming connection: every request the portal writes arrives here at once."""
    req = urllib.request.Request(f"{cfg['base']}/req.json", headers={"Authorization": f"Bearer {_token()}", "Accept": "text/event-stream"})
    with urllib.request.urlopen(req, timeout=75) as r:  # the database sends a keep-alive every 30 s; silence means a dead line
        _state.update(connected=True, error="", since=time.time())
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
        while not _stop.is_set():
            try:
                cfg = _settings()
                _heartbeat(cfg)
                nonlocal last_sweep
                if time.time() - last_sweep > 600:
                    last_sweep = time.time()
                    _sweep(cfg)
            except Exception:  # noqa: BLE001
                pass
            _stop.wait(30)

    threading.Thread(target=beat, daemon=True).start()
    while not _stop.is_set():
        try:
            cfg = _settings()
            _listen(cfg)
            wait = 2.0
        except Exception as e:  # noqa: BLE001
            _state.update(connected=False, error=str(e)[:200])
            wait = min(60.0, wait * 1.7)
        _state["connected"] = False
        _stop.wait(wait)
    _state["running"] = False


def start() -> None:
    """Called at startup and whenever the cloud settings change."""
    if not config.get("cloud_enabled"):
        _stop.set()
        _state.update(connected=False, error="")
        return
    if _state["running"]:
        return
    _stop.clear()
    threading.Thread(target=_loop, daemon=True).start()


def restart() -> None:
    _stop.set()
    for _ in range(40):
        if not _state["running"]:
            break
        time.sleep(0.1)
    _creds["obj"] = None
    start()
