"""Another machine of the owner's draws a video's pictures through the hub: no network between the two is needed.

"Dùng máy phụ" (settings helpers_on, help_images...): while it draws a video's pictures and thumbnails, the machine
making the video (the main one) looks for the owner's other machines that are on and have nothing of their own to do
(info.lend, no video), and hands each free one a picture whenever it has one to give:

- the main machine builds the picture's ComfyUI workflow itself (its own workflow file, prompt, seed and size) and puts
  it at llm/help/<helper>/req/<rid>; the reference pictures it reads (the cast, the place) go to Storage once each;
- the helper draws it on its own ComfyUI with those very files (it first checks that it has every model file the
  workflow names, or answers that it lacks them), puts the picture in Storage and answers at llm/help/<helper>/res/<rid>;
- the main machine fetches the picture, removes the file and the two entries, and checks it like any other.

Only the workflow, a few short answers and the pictures themselves pass through the hub (a picture as a file in Storage,
never inside the database). A helper takes no video of its own while it draws for another (images.serving), and once
the main machine stops handing it pictures it is a normal machine again.
"""
from __future__ import annotations

import functools
import hashlib
import json
import threading
import time
import urllib.parse
import urllib.request
import uuid
from pathlib import Path

from . import cloud, config

WAIT_TAKEN = 90       # a helper that has not taken a picture in this long is not there: drawn here
WAIT_DONE = 900       # nor one that has not drawn it in this long

_scan = {"at": 0.0, "free": {}}   # wid -> info, the machines that may be handed a picture now
_refs: dict = {}                  # md5 of a reference picture -> its name in Storage (put there once)
_hint: dict = {"v": None}         # on a helper: whose picture it is drawing now (images.serving reads it)


def _help_base(cfg: dict | None = None) -> str:
    cfg = cfg or cloud._settings()
    return f"{cloud._llm_base(cfg)}/help"


def _q(s: str) -> str:
    return urllib.parse.quote(str(s), safe="")


# ------------------------------------------------------------------------------------------------- the main machine
def wanted(kind: str = "images") -> bool:
    return bool(config.get("helpers_on")) and bool(config.get(f"help_{kind}")) and cloud.can_borrow()


def _borrower(fn):
    """The main machine's side runs signed in as a borrower when the machine has only a borrow code (cloud.borrowing)."""
    @functools.wraps(fn)
    def run(*a, **k):
        with cloud.borrowing():
            return fn(*a, **k)
    return run


@_borrower
def scan(force: bool = False) -> list[dict]:
    """The owner's other machines, each with whether it may draw a picture for this one now and why not (looked at
    most every 30 s): on, new enough to help (info.lend), making no video of its own, not installing, not drawing for a
    third machine, and among helper_machines when that list is set."""
    if force or time.time() - _scan["at"] > 30:
        _scan["at"] = time.time()
        me, only = cloud.worker_id(), [w.strip() for w in str(config.get("helper_machines") or "").replace(";", ",").split(",") if w.strip()]
        found = []
        try:
            for wid, w in cloud._workers_parts(cloud._settings(), ("info",)).items():
                i = (w or {}).get("info") or {}
                if wid == me:
                    continue
                h = i.get("helping") or {}
                why = ("đang tắt" if cloud.now_ms() - float(i.get("at") or 0) > 100_000
                       else "chạy bản cũ, chưa biết vẽ giúp" if "lend" not in i
                       else "không cho mượn card (Cài đặt của máy đó)" if not i.get("lend")
                       else "đang làm video của nó" if i.get("doing")
                       else "đang cài đặt hoặc cập nhật" if i.get("state") == "setup" or i.get("update")
                       else "đang tạm dừng" if i.get("alert")
                       else f"đang vẽ giúp {h.get('worker')}" if h and h.get("worker") != me
                       else "không có trong danh sách máy được dùng" if only and wid not in only
                       else "")
                found.append({"id": wid, "name": str(i.get("name") or wid), "free": not why, "why": why, "helping_me": bool(h and h.get("worker") == me)})
        except Exception:  # noqa: BLE001 - the hub is out of reach: drawn here
            found = []
        _scan["all"] = found
        _scan["free"] = {m["id"]: m for m in found if m["free"]}
    return list(_scan.get("all") or [])


def machines(kind: str = "images") -> list[str]:
    """The machines that may draw a picture for this one now ("Dùng máy phụ" on, and this kind of work ticked)."""
    if not wanted(kind):
        return []
    scan()
    return list(_scan["free"])


def name_of(wid: str) -> str:
    return str((_scan["free"].get(wid) or {}).get("name") or wid)


@_borrower
def put_ref(p: Path) -> tuple[str, str]:
    """A reference picture for a helper: (its name in the helper's ComfyUI, its name in Storage), put there once."""
    raw = p.read_bytes()
    md5 = hashlib.md5(raw).hexdigest()
    name = f"vf_ref_{md5[:12]}.png"
    if md5 not in _refs:
        path = f"vf/{cloud._settings()['uid']}/help/refs/{md5}.png"
        cloud.storage_put(path, raw, "image/png", timeout=300)
        _refs[md5] = path
    return name, _refs[md5]


@_borrower
def draw(wid: str, workflow: dict, refs: list[tuple[str, str]], tag: str, check=None, kind: str = "images", wait: float = WAIT_DONE) -> bytes:
    """One picture drawn by helper `wid`: the bytes of its file. Raises RuntimeError when the helper does not take it,
    fails, or lacks a model file (the message says so)."""
    cfg = cloud._settings()
    base, rid = _help_base(cfg), f"{cloud.worker_id()}-{int(time.time() * 1000):x}-{uuid.uuid4().hex[:6]}"
    req, res = f"{base}/{_q(wid)}/req/{rid}", f"{base}/{_q(wid)}/res/{rid}"
    cloud._db("PUT", req, {"from": cloud.worker_id(), "at": cloud.now_ms(), "wf": json.dumps(workflow), "refs": [{"name": n, "path": p} for n, p in refs],
                           "tag": tag, "wait": wait, "kind": kind}, timeout=60)
    started, got, out = time.time(), None, None
    try:
        while True:
            if check:
                check()
            time.sleep(1.5)
            try:
                got = cloud._db("GET", res)
            except Exception:  # noqa: BLE001 - a network blip: keep waiting
                got = None
            if isinstance(got, dict) and (got.get("path") or got.get("error")):
                break
            if not got and time.time() - started > WAIT_TAKEN:
                raise RuntimeError("không nhận ảnh (tắt máy hoặc mất mạng?)")
            if time.time() - started > wait:
                raise RuntimeError("vẽ quá lâu" if kind == "images" else "làm clip quá lâu")
        if got.get("error"):
            raise RuntimeError(str(got["error"])[:300])
        tmp = config.DATA / "help_in" / f"{rid}.png"
        tmp.parent.mkdir(parents=True, exist_ok=True)
        cloud.get_file(got["path"], tmp)
        out = tmp.read_bytes()
        tmp.unlink(missing_ok=True)
        cloud.drop_file(got["path"])
        return out
    finally:
        for u in (req, res):
            try:
                cloud._db("DELETE", u)
            except Exception:  # noqa: BLE001
                pass


# ------------------------------------------------------------------------------------------------------ the helper
def _wake_on_stream(url: str, wake: threading.Event, stop: threading.Event) -> None:
    """A stream on this machine's inbox: a new picture wakes the helper loop at once."""
    while not stop.is_set():
        try:
            r0 = cloud._request(f"{url}.json", headers={"Accept": "text/event-stream"})
            with urllib.request.urlopen(r0, timeout=75) as r:
                started = time.time()
                for raw in r:
                    if stop.is_set() or time.time() - started > 3000:
                        break
                    line = raw.decode("utf-8", "replace")
                    if line.startswith("data:") and line.strip() not in ("data: null", "data:null") and '"data":null' not in line:
                        wake.set()
        except Exception:  # noqa: BLE001 - the loop still looks every minute without it
            stop.wait(20)


def _ensure_comfy() -> None:
    from .pipeline import images
    from .setup import comfy

    if images.comfy_alive():
        return
    comfy.start()
    for _ in range(90):
        time.sleep(2)
        if images.comfy_alive():
            return
    raise RuntimeError("ComfyUI trên máy phụ không bật được")


def _serve(cfg: dict, rid: str, job: dict) -> None:
    from . import jobs
    from .pipeline import images

    base, me = _help_base(cfg), cloud.worker_id()
    res = f"{base}/{_q(me)}/res/{rid}"
    if cloud.now_ms() - float(job.get("at") or 0) > float(job.get("wait") or WAIT_DONE) * 1000:
        cloud._db("DELETE", f"{base}/{_q(me)}/req/{rid}")   # the asker gave up long ago
        return
    if jobs.working():
        cloud._db("PUT", res, {"error": "máy phụ đang làm video của nó", "busy": True, "at": cloud.now_ms()})
        return
    tag = str(job.get("tag") or job.get("from") or "")
    w, hub_job, vid = (tag.split("|") + ["", "", ""])[:3]
    cloud._db("PUT", res, {"taken": cloud.now_ms(), "by": me})
    t0, out = time.time(), {"by": me}
    try:
        _ensure_comfy()
        wf = json.loads(job.get("wf") or "{}")
        own = config.get("comfy_url").rstrip("/")
        lacks = images._missing_models(own, wf)
        if lacks:
            raise RuntimeError("máy phụ thiếu " + ", ".join(lacks[:4]))
        # from here on it draws for that machine: no video of its own meanwhile (images.serving)
        _hint["v"] = {"worker": w or str(job.get("from") or ""), "hub": hub_job, "vid": int(vid) if vid.isdigit() else 0, "at": cloud.now_ms()}
        from . import http

        for r in job.get("refs") or []:
            local = config.DATA / "help_refs" / Path(r["path"]).name
            if not local.exists():
                local.parent.mkdir(parents=True, exist_ok=True)
                cloud.get_file(r["path"], local)
            http.upload_file(own + "/upload/image", "image", r["name"], local.read_bytes(), {"overwrite": "true"})
        clip = job.get("kind") == "clips"
        raw = images._comfy_run(wf, "images", timeout=float(job.get("wait") or WAIT_DONE), client_id=f"vfhelp|{tag}")
        _hint["v"] = {**(_hint["v"] or {}), "at": cloud.now_ms()}
        if cloud._db("GET", f"{base}/{_q(me)}/req/{rid}/at") is None:   # the main machine stopped waiting (drawn there)
            cloud._db("DELETE", res)
            return
        path = f"vf/{cfg['uid']}/help/out/{rid}{'.mp4' if clip else '.png'}"
        cloud.storage_put(path, raw, "video/mp4" if clip else "image/png", timeout=600)
        out.update(path=path, sec=round(time.time() - t0, 1))
    except Exception as e:  # noqa: BLE001
        out["error"] = str(e)[:300]
    out["at"] = cloud.now_ms()
    cloud._db("PUT", res, out)
    try:
        cloud._db("DELETE", f"{base}/{_q(me)}/req/{rid}")
    except Exception:  # noqa: BLE001
        pass


def serve_loop() -> None:
    """On every paired machine that lends its graphics card (lend_gpu): draw the pictures other machines hand it, one at
    a time, while it makes no video of its own."""
    wake, stop, watching = threading.Event(), threading.Event(), {"on": False}
    while True:
        try:
            if not config.get("lend_gpu") or not cloud.pairing() or not cloud.status().get("connected"):
                time.sleep(30)
                continue
            cfg = cloud._settings()
            inbox = f"{_help_base(cfg)}/{_q(cloud.worker_id())}/req"
            if not watching["on"]:
                watching["on"] = True
                threading.Thread(target=_wake_on_stream, args=(inbox, wake, stop), daemon=True, name="help-watch").start()
            todo = cloud._db("GET", inbox, params={"shallow": "true"}) or {}
            for rid in sorted(todo):
                job = cloud._db("GET", f"{inbox}/{_q(rid)}")
                if isinstance(job, dict):
                    _serve(cfg, rid, job)
            if todo:
                continue
            wake.wait(60)
            wake.clear()
        except Exception:  # noqa: BLE001 - tried again shortly
            time.sleep(10)


_started = {"on": False}


def start() -> None:
    if not _started["on"]:
        _started["on"] = True
        threading.Thread(target=serve_loop, daemon=True, name="help-serve").start()
