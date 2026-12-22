"""Web API + static UI. Bound to 127.0.0.1 only."""
from __future__ import annotations

import urllib.parse
import html
import os
import re
import shutil
import threading
import json
import time
from pathlib import Path

from urllib.parse import urlparse

from fastapi import FastAPI, File, Form, HTTPException, Request, UploadFile
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse, Response
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from . import accounts, cast, config, costs, db, gates, jobs, languages, license, llm, providers, selfheal, updater, comments, ads, cloud, handover, remote, sets, niche, logbundle, voicecast, voicelib, myvoice, loginalarm, topic_director, steps, studio_api
from .pipeline import book, fonts, images, script, thumbnail, tts, vietsub, youtube, facebook
from .setup import comfy, faces, system, tasks

app = FastAPI(title="Video Factory")
STATIC = Path(__file__).parent / "static"


def _yt_brief(cid: int) -> dict:
    from . import ytprofile

    try:
        return ytprofile.brief(cid)
    except Exception:  # noqa: BLE001 - a channel with no profile yet
        return {}


class _GzipText:
    """The page's data and scripts compressed on the way out (owner, 2026-12-09: the app over Tailscale was slow: a
    video's page was 1.4 MB of JSON, the scripts 1.3 MB). Only text: pictures, clips and sounds pass untouched, so a
    video still seeks (byte ranges) and nothing is compressed twice."""
    TEXT = (".js", ".css", ".html", ".json", ".svg", ".txt")

    def __init__(self, app):
        from starlette.middleware.gzip import GZipMiddleware

        self.app, self.gz = app, GZipMiddleware(app, minimum_size=1024, compresslevel=6)

    async def __call__(self, scope, receive, send):
        path = scope.get("path", "") if scope.get("type") == "http" else ""
        if path == "/" or path.startswith("/api/") or (path.startswith("/static/") and path.endswith(self.TEXT)):
            return await self.gz(scope, receive, send)
        return await self.app(scope, receive, send)


from starlette.middleware.cors import CORSMiddleware

app.add_middleware(
    CORSMiddleware,
    allow_origin_regex=r"^(chrome-extension://.*|https?://(127\.0\.0\.1|localhost)(:\d+)?|https://labs\.google)$",
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)
app.add_middleware(_GzipText)
SECRETS = ("google_login_client", "anthropic_api_key", "hf_token", "hf_trial_tokens", "openai_tts_key", "acr_key", "acr_secret", "audd_token", "youtube_client_secret", "fb_app_secret", "cloud_service_account", "cloud_pairing", "borrow_pairing", "claude_code_token", "codex_api_key", "codex_auth_json",
           "gpu_runpod_key", "gpu_vast_key", "gpu_r2_key_id", "gpu_r2_secret", "gpu_r2_work_key_id", "gpu_r2_work_secret", "gpu_cf_api_token", "gpu_destroy_key")


# ---------------------------------------------------------------- one PIN per video, for this machine's own page
# Someone at this machine (or on it through remote control) opens a video, its files or its actions only after typing
# that video's PIN, which the portal shows to the people allowed to see the video. Typed once, the browser keeps a
# signed mark for 12 hours. The portal's own requests carry PORTAL_KEY and are not asked. The files on the disk are not
# covered: that is what the Windows account is for.
_LOCKED = re.compile(r"^/(?:api/videos|files|thumb)/(\d+)(?:/|$)")
PIN_HOURS = 12


def _pin_secret() -> str:
    s = config.get("pin_secret") or ""
    if not s:
        import secrets

        s = secrets.token_hex(24)
        config.save_settings({"pin_secret": s})
    return s


def video_pin(vid: int) -> str:
    v = db.get_video(vid)
    if not v:
        return ""
    pin = str((v.get("meta") or {}).get("pin") or "")
    if not pin:
        import secrets

        pin = f"{secrets.randbelow(10 ** 6):06d}"
        db.update_video(vid, meta={**db.get_video(vid)["meta"], "pin": pin})
    return pin


def _pin_mark(vid: int, pin: str, exp: int) -> str:
    import hashlib
    import hmac

    return hmac.new(_pin_secret().encode(), f"{vid}.{pin}.{exp}".encode(), hashlib.sha256).hexdigest()[:32]


def _from_portal(request: Request) -> bool:
    import hmac

    return hmac.compare_digest(request.headers.get("x-vf-key") or "", cloud.PORTAL_KEY)


def video_open(request: Request, vid: int) -> bool:
    # the PIN is shown only on the portal: a machine that is not paired with one has nowhere to read it, so its
    # videos are not locked (they would never open: a video gets its PIN only when the portal asks for it)
    if not config.get("video_pin") or not cloud.pairing() or _from_portal(request):
        return True
    raw = request.cookies.get(f"vfp{vid}") or ""
    exp, _, sig = raw.partition(".")
    if not exp.isdigit() or int(exp) < time.time():
        return False
    import hmac

    pin = str((db.get_video(vid) or {}).get("meta", {}).get("pin") or "")
    return bool(pin) and hmac.compare_digest(sig, _pin_mark(vid, pin, int(exp)))


OAUTH_RETURNS = ("/api/facebook/callback", "/api/facebook/pick", "/api/youtube/callback")


def _private_ip(ip: str) -> bool:
    import ipaddress

    try:
        a = ipaddress.ip_address(ip)
    except ValueError:
        return False
    return a.is_private and not a.is_loopback


def _lan_client(request: Request) -> bool:
    """A browser on the home network, reaching this machine by its IP (setting lan_access; owner 2026-12-16). Such a
    request always has to be signed in, browser headers or not."""
    ip = request.client.host if request.client else ""
    return bool(config.get("lan_access")) and _private_ip(ip) and not ip.startswith("100.")   # 100.x: the tailnet, as before


def _lan_host(host: str) -> bool:
    import socket

    if _private_ip(host):
        return True
    return host.lower() in (socket.gethostname().lower(), socket.gethostname().lower() + ".local")


@app.middleware("http")
async def same_origin_only(request: Request, call_next):
    """The app listens on localhost, where any web page the user visits could otherwise post to it.
    Requests must be addressed to this machine, and anything that changes state must come from this app's own pages."""
    host = (request.headers.get("host") or "").split(":")[0]
    # also this machine's name on the owner's Tailscale network (a *.ts.net name resolves only inside that network, and
    # `tailscale serve` hands the requests over to 127.0.0.1): the owner opens the app from their phone or another PC
    lan = _lan_client(request)
    if host not in ("127.0.0.1", "localhost") and not host.endswith(".ts.net") and not (lan and _lan_host(host)):
        return Response("Forbidden", status_code=403)
    # Google accounts: once the owner has signed in, a browser must be signed in too, and an admin reaches only
    # their channels (a program on this machine sends no Sec-Fetch headers and goes on as before)
    path = request.url.path
    request.state.user = None
    # a sign-in's return from Facebook or Google lands on localhost while the owner may use 127.0.0.1 (another site to the
    # browser, so no vf_session cookie): those pages need none, the one-time `state` they carry was made for a signed-in
    # owner (2026-12-13 the Page login came back to "Cần đăng nhập." and was lost)
    if (path.startswith(("/api/", "/files/", "/thumb/")) and not path.startswith("/api/auth/") and path not in OAUTH_RETURNS
            and (request.headers.get("sec-fetch-mode") or lan) and accounts.enabled()):   # from the home network: always signed in
        u = accounts.user_for(request.cookies.get("vf_session"))
        if not u:
            return JSONResponse({"detail": "Cần đăng nhập.", "login": True}, status_code=401)
        if not accounts.allowed(u, request.method, path, lambda vid: (db.get_video(vid) or {}).get("channel_id")):
            return JSONResponse({"detail": "Tài khoản admin không có quyền ở đây: hỏi admin tổng."}, status_code=403)
        request.state.user = u
    from . import peers as _peers

    if _peers.refused(request.method, path, request.headers):
        return JSONResponse({"detail": "Máy này đang tắt nhận lệnh từ máy khác (Cài đặt → Máy xung quanh)."}, status_code=403)
    if request.method not in ("GET", "HEAD", "OPTIONS"):
        origin = request.headers.get("origin")
        site = request.headers.get("sec-fetch-site")
        # Another program's page on a different localhost port is a different origin too: the port must match.
        if (origin and urlparse(origin).netloc != (request.headers.get("host") or "")) or (site and site not in ("same-origin", "none")):
            return Response("Forbidden", status_code=403)
        updater.touch()  # someone is using the app: not the moment for an automatic update
        # A copy that must be paired and is not yet: nothing can be changed or started except pairing it and
        # keeping the app itself up to date.
        path = request.url.path
        if path.startswith("/api/") and not path.startswith(("/api/settings", "/api/update/", "/api/queue/", "/api/system/", "/api/setup")) and cloud.unpaired():
            return JSONResponse({"detail": cloud.unpaired()}, status_code=403)
    lock = _LOCKED.match(request.url.path)
    if lock and not request.url.path.endswith("/unlock") and not video_open(request, int(lock.group(1))):
        return JSONResponse({"detail": "Video này đã khoá: nhập mã PIN của video (xem trên portal).", "locked": True}, status_code=423)
    if request.url.path.endswith("/pin") and lock and not _from_portal(request):
        return JSONResponse({"detail": "Mã PIN chỉ xem được trên portal."}, status_code=403)
    resp = await call_next(request)
    if request.url.path.startswith("/static/"):
        # Without this a browser may keep running the page's old script for a while after an update (it guesses how
        # long a file stays fresh); asking each time costs almost nothing here: an unchanged file answers "not modified".
        resp.headers["Cache-Control"] = "no-cache"
    return resp


@app.on_event("startup")
def _startup() -> None:
    from . import fullspeed

    fullspeed.install()   # every program the app starts runs on the performance cores, not parked on the efficient ones
    def _share() -> None:   # the owner's other machines find this one on his Tailscale network (app/peers.py)
        from . import tailnet

        try:
            port = int(str(config.get("comfy_url") or "").rsplit(":", 1)[-1].strip("/") or 8188)
        except ValueError:
            port = 8188
        tailnet.share(int(getattr(config, "RUN_PORT", 0) or 8765), port)

    threading.Thread(target=_share, daemon=True).start()
    from . import guard, hangwatch

    _port = int(getattr(config, "RUN_PORT", 0) or 0)   # (0: not started by `python -m app`, e.g. in the tests)
    if _port:
        hangwatch.start(_port)   # stuck: every thread's stack written down; the tailnet's way in set again
        threading.Timer(20, guard.spawn, args=(_port,)).start()   # a process of its own that restarts an app that answers nobody
    from . import peers as _peers

    _peers.keep_board()   # the home page's machine numbers, read every 5 s so the page has them at once
    db.init()
    from . import ytwatch

    ytwatch.start()   # the channels' YouTube numbers kept fresh in the background (no refresh button)
    jobs.start()
    selfheal.start()
    updater.start_auto()
    from . import hotdeploy

    hotdeploy.start()   # new code from source goes in by itself at a safe moment (no video drawing or uploading)
    comments.start()
    ads.start()
    myvoice.start()   # the owner's own voices (Giọng của tôi), fetched from the portal once per machine
    _rent_start()
    try:   # ComfyUI ran before the update that restarted this app: it runs again (the machines lent to others draw at once)
        from .setup import comfy as _comfy

        _comfy.resume_after_update()
    except Exception as _e:  # noqa: BLE001
        print(f"[comfy] {_e}")
    loginalarm.start()  # Claude Code signed out here: said out loud on this machine's speakers every 10 minutes
    threading.Timer(3, cloud.start).start()  # after the local API is up: the portal's requests are carried to it
    threading.Timer(10, updater.confirm_started).start()   # right after an update: the new version says it works
    try:  # Windows: shutting down while a video is being made shows why first, with "Shut down anyway"
        from . import shutdownguard

        shutdownguard.start()
    except Exception:  # noqa: BLE001
        pass
    # machines that can run FLUX 3 Klein set up free local face keeping by themselves
    threading.Timer(15, faces.auto_start).start()
    threading.Timer(20, _jp_voices).start()   # the Japanese voice engines the app installed come up with it (hidden)


def _rent_start() -> None:
    """"GPU thuê": the machine recorded at the last exit (or before a power cut) is taken up again when it still
    answers, other machines of ours are deleted; at exit the one rented now is given back unless videos still wait."""
    import atexit

    from . import rent

    rent.THE_APP = True
    atexit.register(rent.stop_all)
    if config.rented() and (rent._read_state() or config.get("gpu_runpod_key") or config.get("gpu_vast_key")):
        def go():
            say = lambda m: print(f"[rent] {m}")  # noqa: E731
            rent.reattach(say)
            rent.cleanup(say)

        threading.Thread(target=go, daemon=True).start()


def _jp_voices() -> None:
    from .setup import jpvoice

    for k in jpvoice.ENGINES:
        try:
            jpvoice.start(k)
        except Exception:  # noqa: BLE001
            pass


def _fail(e: Exception, code: int = 400):
    raise HTTPException(code, str(e.args[0]) if isinstance(e, LookupError) and e.args else str(e))


@app.exception_handler(TypeError)
@app.exception_handler(AttributeError)
@app.exception_handler(ValueError)
@app.exception_handler(OverflowError)
async def _bad_shape(request: Request, exc: Exception):
    """A body with the wrong shape (a string where a list is expected...) answers 400 instead of crashing.
    The traceback still goes to the console so a real bug is not hidden."""
    import traceback

    traceback.print_exception(type(exc), exc, exc.__traceback__)
    return JSONResponse({"detail": "Dữ liệu gửi lên không đúng dạng chương trình cần."}, status_code=400)


def _idle(v: dict, what: str = "làm việc này") -> None:
    """Refuse to change a video the worker (or an upload) is working on right now."""
    if v["status"] in ("running", "uploading", "queued"):
        _fail(ValueError(f"Video đang {'đăng lên YouTube' if v['status'] == 'uploading' else 'chạy hoặc trong hàng đợi'}. Chờ xong (hoặc bấm Huỷ) rồi mới {what} được."))


def _book_busy(cid: int) -> None:
    if any(t["status"] == "running" and t["key"] in (f"book_{cid}", f"bookplan_{cid}") for t in tasks.all_tasks()):
        raise HTTPException(409, "Chương trình đang xử lý cuốn sách của kênh này. Chờ bước đó xong rồi thử lại.")


# --- settings ---------------------------------------------------------------
def _public_settings() -> dict:
    s = config.load_settings()
    for k in SECRETS:
        s[k + "_set"] = bool(s[k])
        s[k] = ""
    # provider API keys: report which are set, never the values
    s["provider_keys_set"] = {k: bool(v) for k, v in (s.get("provider_keys") or {}).items()}
    if s.get("hf_token_set") or s.get("hf_trial_tokens_set"):
        s["provider_keys_set"]["hf_token"] = True
    s["provider_keys"] = {}
    # Show the combined "provider/model" value, deriving it from the old separate fields for existing installs.
    if not s.get("writer_ai"):
        lp = s.get("llm_provider") or "anthropic"
        s["writer_ai"] = "codex" if lp == "codex" else f"{lp}/{s.get('claude_model') or 'claude-opus-5-5'}"
    if not s.get("reviewer_ai"):
        rp = s.get("reviewer_provider")
        s["reviewer_ai"] = "" if (not rp or rp == "same") else ("codex" if rp == "codex" else f"{rp}/{s.get('reviewer_model') or s.get('claude_model') or 'claude-opus-5-5'}")
    return s


def _usage_summary() -> dict:
    """AI token/time use we tracked ourselves, bucketed today / this month / all time.

    This is what the app actually spent, not the provider's account balance (no provider
    exposes a reliable 'plan % remaining', so we show what was used instead)."""
    now = time.localtime()
    today0 = time.mktime((now.tm_year, now.tm_mon, now.tm_mday, 0, 0, 0, 0, 0, -1))
    month0 = time.mktime((now.tm_year, now.tm_mon, 1, 0, 0, 0, 0, 0, -1))
    buckets = {"today": _empty_use(), "month": _empty_use(), "total": _empty_use()}
    for v in db.list_videos():
        c = v["meta"].get("cost")
        if not c:
            continue
        when = v.get("updated_at") or v.get("created_at") or 0
        for key, floor in (("total", 0), ("month", month0), ("today", today0)):
            if when >= floor:
                b = buckets[key]
                b["tokens"] += (c.get("tokens_in", 0) or 0) + (c.get("tokens_out", 0) or 0)
                b["cost_usd"] = round(b["cost_usd"] + (c.get("ai_cost_usd", 0.0) or 0.0), 4)
                b["work_sec"] = round(b["work_sec"] + (c.get("work_sec", 0.0) or 0.0), 1)
                b["ai_calls"] += c.get("ai_calls", 0) or 0
                b["videos"] += 1
    return buckets


def _spend_view() -> dict:
    """Per provider: what the app has tracked as spent; per account (one API key): budget and what is left."""
    data = costs.spend()
    budgets = config.get("provider_budgets") or {}
    rows = [{"id": k, "label": label, "kind": "ai", "account": k, **{f: data.get(k, {}).get(f, 0) for f in ("calls", "tokens_in", "tokens_out", "usd", "since")}}
            for k, label in costs.AI_LABELS.items()]
    for kind in ("image", "voice", "music", "sfx"):
        for p in providers.catalog(kind):
            e = data.get(p["id"], {})
            rows.append({"id": p["id"], "label": p["label"], "kind": kind, "account": p.get("key", ""), "unit": p.get("unit", ""), "price": p.get("price"),
                         **{f: e.get(f, 0) for f in ("calls", "units", "usd", "since")}})
    accounts: dict = {}
    for r in rows:
        a = accounts.setdefault(r["account"], {"spent": 0.0, "budget": float(budgets.get(r["account"]) or 0)})
        a["spent"] = round(a["spent"] + (r["usd"] or 0), 4)
    for a in accounts.values():
        a["remaining"] = round(a["budget"] - a["spent"], 4) if a["budget"] else None
    return {"providers": rows, "accounts": accounts}


def _channels() -> list[dict]:
    return db.list_channels()


def _remote_youtube(name: str, hub_key: str = ""):
    key = hub_key or handover._key(name)  # a channel kept on the server goes by its key there
    if cloud.server_login(key, "youtube"):  # an AI machine: the login is kept on the server
        return {"youtube": "đã kết nối", "by": "server"}
    if not cloud.delegates():
        return None
    e = cloud.remote_logins().get(key)
    return e if e and e.get("youtube") else None


db.remote_youtube = _remote_youtube


def _ai_view() -> dict:
    """Who writes and reviews. On a GPU-only worker that is an AI machine reached through the portal's database."""
    if cloud.delegates():
        names = cloud.ai_machines()
        label = "Máy AI: " + ", ".join(names) if names else "Máy AI (chưa có máy nào bật)"
        detail = "Việc AI được gửi sang máy AI" if names else "Không có máy AI nào đang bật và đã đăng nhập AI"
        return {role: {"label": label, "ready": bool(names), "detail": detail} for role in ("writer", "reviewer")}
    return {role: {"label": llm.describe(role), "ready": llm.ready(role), "provider": llm.provider_for(role), "detail": llm.available(llm.provider_for(role))[1]} for role in llm.ROLES}


@app.post("/api/queue/resume")
def queue_resume():
    jobs.resume_now()
    return {"ok": True}


@app.get("/api/videos/{vid}/comments")
def video_comments(vid: int):
    _video(vid)
    return comments.view(vid)


@app.post("/api/videos/{vid}/comments/scan")
def video_comments_scan(vid: int):
    """Read the comments now and let the AI answer (or draft) the new ones."""
    _video(vid)
    try:
        return {**comments.scan(vid, lambda m: db.log(vid, m)), **comments.view(vid)}
    except Exception as e:
        _fail(e)


@app.get("/api/channels/{cid}/comments")
def channel_comments(cid: int):
    """Every comment the machine has read under the channel's videos (viewers' and the channel's own), newest first."""
    if not db.get_channel(cid):
        _fail(KeyError("Không có kênh này"), 404)
    from . import ytprofile

    try:   # which of the channel's videos are Shorts (the page groups comments by video and by Short)
        short = {i["id"]: bool(i.get("short")) for i in ytprofile.load(cid).get("items") or [] if i.get("id")}
    except Exception:  # noqa: BLE001
        short = {}
    out = []
    for v in db.list_videos(cid):
        for c in comments.load(v["id"])["items"].values():
            yid = v.get("youtube_id") or ""
            out.append({**c, "video": v["id"], "video_title": v.get("title") or v.get("topic") or "", "youtube_id": yid, "short": short.get(yid, False)})
    seen = {v.get("youtube_id") for v in db.list_videos(cid) if v.get("youtube_id")}
    other = _yt_comments_file(cid)   # the channel's videos made elsewhere (another machine): read straight from YouTube
    try:
        got = json.loads(other.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        got = {}
    for yid, entry in (got.get("videos") or {}).items():
        if yid in seen:
            continue
        for c in entry.get("items") or []:
            out.append({**c, "status": c.get("status") or ("answered" if c.get("answered") else "new"), "video": None, "video_title": entry.get("title") or "", "youtube_id": yid, "elsewhere": True, "short": short.get(yid, False)})
    out.sort(key=lambda c: float(c.get("at") or 0) if str(c.get("at") or "").replace(".", "", 1).isdigit() else 0, reverse=True)
    return {"items": out[:600], "connected": bool(db.get_channel(cid).get("yt_connected")), "scanned_at": got.get("at")}


def _yt_comments_file(cid: int):
    d = config.DATA / "comments"
    d.mkdir(parents=True, exist_ok=True)
    return d / f"yt_channel_{cid}.json"


def _scan_channel_youtube(cid: int, limit_videos: int = 40) -> int:
    """Comments under the channel's public videos that were not made on this machine (read only: no AI reply here)."""
    from . import ytprofile
    from .pipeline import youtube

    local = {v.get("youtube_id") for v in db.list_videos(cid) if v.get("youtube_id")}
    vids = [i for i in (ytprofile.load(cid).get("items") or []) if i.get("id") and i["id"] not in local][:limit_videos]   # private ones too: the owner can read them
    data = {"at": time.time(), "videos": {}}
    for it in vids:
        try:
            data["videos"][it["id"]] = {"title": it.get("title") or "", "items": youtube.comment_threads(cid, it["id"], 100)}
        except Exception:  # noqa: BLE001 - comments off, or a video gone: the others are still read
            continue
    _yt_comments_file(cid).write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
    return len(vids)


@app.post("/api/channels/{cid}/comments/scan")
def channel_comments_scan(cid: int):
    """Read the comments of the channel's public videos now (those still followed: reply_days)."""
    ch = db.get_channel(cid)
    if not ch:
        _fail(KeyError("Không có kênh này"), 404)
    if not ch.get("yt_connected"):
        _fail(ValueError("Kênh chưa đăng nhập YouTube: đăng nhập ở Xưởng của kênh."))
    done, errs = 0, []
    for v in db.list_videos(cid):
        if v["status"] == "published" and v.get("youtube_id"):
            try:
                comments.scan(v["id"], lambda m, vid=v["id"]: db.log(vid, m))
                done += 1
            except Exception as e:  # noqa: BLE001 - one video failing does not stop the rest
                errs.append(str(e)[:160])
    try:
        done += _scan_channel_youtube(cid)
    except Exception as e:  # noqa: BLE001 - shown on the page
        errs.append(str(e)[:160])
    return {**channel_comments(cid), "scanned": done, "errors": errs[:3]}


@app.post("/api/comments/draft")
def comment_draft(body: dict):
    """A reply written by the AI for one comment the portal shows (any video of a channel kept here): nothing is sent."""
    key, yt = str(body.get("channel") or ""), str(body.get("video") or "")
    ch = next((c for c in db.list_channels() if c["config"].get("hub_key") == key or handover._key(c["name"]) == key), None)
    if not ch:
        _fail(ValueError("Máy này không giữ kênh đó."))
    v = next((x for x in db.list_videos(ch["id"]) if x.get("youtube_id") == yt or (x.get("meta") or {}).get("teaser_id") == yt), None)
    v = v or {"id": 0, "title": str(body.get("title") or "")[:200], "meta": {}}
    item = {"id": "c", "author": str(body.get("author") or "")[:80], "text": str(body.get("text") or "")[:600], "context": str(body.get("context") or "")[:900]}
    try:
        got = comments._write(ch, v, [item]).get("c") or {}
    except Exception as e:
        _fail(e)
    return {"reply": got.get("reply") or "", "why": got.get("why") or "", "skip": got.get("action") == "skip"}


@app.post("/api/videos/{vid}/comments/{cid}/send")
def video_comment_send(vid: int, cid: str, body: dict):
    _video(vid)
    try:
        comments.send(vid, cid, str(body.get("text") or ""))
    except KeyError as e:
        _fail(e, 404)
    except Exception as e:
        _fail(e)
    return comments.view(vid)


@app.post("/api/videos/{vid}/comments/{cid}/skip")
def video_comment_skip(vid: int, cid: str):
    _video(vid)
    try:
        comments.skip(vid, cid)
    except KeyError as e:
        _fail(e, 404)
    return comments.view(vid)


# --- Facebook Page: connect, post, numbers; boosting with Facebook Ads ----------------------------
def _page_html(msg: str, extra: str = "", close: bool = True) -> str:
    return (f"<meta charset='utf-8'><body style='font-family:sans-serif;padding:40px;max-width:640px'><h3>{html.escape(msg)}</h3>{extra}"
            + ("<script>setTimeout(()=>window.close(),2500)</script>" if close else ""))


@app.get("/api/facebook/connect/{cid}")
def fb_connect(cid: int):
    try:
        return {"url": facebook.auth_url(cid)}
    except Exception as e:
        _fail(e)


@app.get("/api/facebook/callback", response_class=HTMLResponse)
def fb_callback(state: str = "", code: str = "", error: str = "", error_description: str = ""):
    try:
        if error or not code:
            raise facebook.FacebookError(f"Facebook trả về lỗi: {error_description or error or 'không có mã đăng nhập'}")
        got = facebook.finish_auth(state, code)
        if got.get("connected") is not None:
            return _page_html(f"Đã kết nối Trang Facebook: {got['connected']}. Bạn có thể đóng tab này.")
        links = "".join(f"<p><a style='font-size:18px' href='/api/facebook/pick?state={html.escape(state)}&page={html.escape(p['id'])}'>{html.escape(p['name'])}</a></p>" for p in got["choose"])
        return _page_html("Chọn Trang Facebook cho kênh này:", links, close=False)
    except Exception as e:
        return _page_html(f"Kết nối thất bại: {e}", close=False)


@app.get("/api/facebook/pick", response_class=HTMLResponse)
def fb_pick(state: str = "", page: str = ""):
    try:
        return _page_html(f"Đã kết nối Trang Facebook: {facebook.pick(state, page)}. Bạn có thể đóng tab này.")
    except Exception as e:
        return _page_html(f"Kết nối thất bại: {e}", close=False)


@app.post("/api/channels/{cid}/facebook/token")
def fb_token(cid: int, body: dict):
    """Connect with a pasted token (a login token or a Page token) when no Meta app is set up for logging in."""
    if not db.get_channel(cid):
        _fail(KeyError("Không có kênh này"), 404)
    try:
        return facebook.connect_token(cid, str(body.get("token") or ""), str(body.get("page_id") or ""))
    except Exception as e:
        _fail(e)


@app.get("/api/facebook/guard")
def fb_guard_status():
    """The Facebook brake, today's counts against the limits, the latest writes (Settings > Facebook)."""
    from .pipeline import fb_guard

    return fb_guard.status()


@app.post("/api/facebook/guard/clear")
def fb_guard_clear():
    from .pipeline import fb_guard

    fb_guard.clear("chủ kênh mở lại")
    return fb_guard.status()


@app.post("/api/facebook/guard/stop")
def fb_guard_stop():
    from .pipeline import fb_guard

    fb_guard.stop("chủ kênh tự tắt")
    return fb_guard.status()


@app.post("/api/channels/{cid}/facebook/disconnect")
def fb_disconnect(cid: int):
    facebook.disconnect(cid)
    return {"ok": True}


@app.post("/api/channels/{cid}/facebook/stats")
def fb_stats(cid: int):
    try:
        return {"updated": jobs.refresh_facebook(cid)}
    except Exception as e:
        _fail(e)


@app.post("/api/videos/{vid}/facebook/publish")
def fb_publish(vid: int):
    v = _video(vid)
    if not (jobs.project_dir(vid) / "final.mp4").exists() or v["status"] not in ("review", "published", "scheduled"):
        _fail(ValueError("Video chưa dựng xong."))
    if (v["meta"].get("fb") or {}).get("video_id"):
        _fail(ValueError("Video này đã đăng lên Facebook rồi."))
    if not facebook.info(v["channel_id"])["connected"]:
        _fail(ValueError("Kênh chưa kết nối Trang Facebook."))
    threading.Thread(target=jobs.publish_facebook, args=(vid, None), daemon=True).start()
    return {"ok": True}


@app.get("/api/videos/{vid}/boost")
def boost_view(vid: int):
    v = _video(vid)
    ch = db.get_channel(v["channel_id"])
    return {"boost": ads.view(vid), "month": ads.month_committed(ch["id"]), "cap": float(ch["config"].get("boost_monthly_cap") or 0), "live": bool(ch["config"].get("boost_live"))}


@app.post("/api/videos/{vid}/boost")
def boost_make(vid: int, body: dict):
    """Boost this video's Facebook post. Every cap is checked again on the server; nothing is taken from the browser on trust."""
    _video(vid)
    try:
        return {"boost": ads.boost(vid, float(body.get("budget") or 0), int(body.get("days") or 0), log=lambda m: db.log(vid, m))}
    except Exception as e:
        _fail(e)


@app.post("/api/videos/{vid}/boost/stop")
def boost_stop(vid: int):
    _video(vid)
    try:
        return {"boost": ads.stop(vid)}
    except Exception as e:
        _fail(e)


@app.post("/api/videos/{vid}/boost/refresh")
def boost_refresh(vid: int):
    _video(vid)
    row = ads.view(vid)
    if not row:
        _fail(KeyError("Video này chưa có quảng cáo boost"), 404)
    try:
        ads.refresh(row)
        rows = [row if b["campaign_id"] == row["campaign_id"] else b for b in ads.all_boosts()]
        ads._save(rows)
    except Exception as e:
        _fail(e)
    return {"boost": row}


# --- moving channels between machines through the portal's database ---------------------------
@app.get("/api/cloud/channels")
def cloud_channels():
    try:
        return {"channels": handover.remote(), "worker": cloud.worker_id(), "keys": handover.keys_info()}
    except Exception as e:
        _fail(e)


@app.post("/api/cloud/push")
def cloud_push(body: dict):
    """Put this machine's channels on the server; with hand_over they also stop running here."""
    try:
        out = handover.push(bool(body.get("logins")), bool(body.get("hand_over")), [int(x) for x in body.get("only") or []] or None) if body.get("only") or not body.get("keys") else {"pushed": [], "skipped_files": []}
        if body.get("keys"):
            out["keys"] = handover.push_keys()
        return out
    except Exception as e:
        _fail(e)


@app.post("/api/cloud/leave")
def cloud_leave(body: dict):
    """This machine leaves the portal for good: keys and logins kept here, `keep` (server keys) its own channels."""
    return cloud.leave([str(k) for k in (body.get("keep") or [])])


@app.post("/api/cloud/pull_keys")
def cloud_pull_keys():
    """Take the API keys and the YouTube client file from the server onto this machine."""
    try:
        return {"keys": handover.pull_keys()}
    except KeyError as e:
        _fail(e, 404)
    except Exception as e:
        _fail(e)


@app.post("/api/cloud/pull")
def cloud_pull(body: dict):
    try:
        return handover.pull(str(body.get("key") or ""))
    except KeyError as e:
        _fail(e, 404)
    except Exception as e:
        _fail(e)


@app.post("/api/channels/{cid}/handover")
def channel_handover(cid: int, body: dict):
    """Stop running a channel on this machine (back=true: run it here again)."""
    try:
        handover.release(cid, bool(body.get("back")))
    except KeyError as e:
        _fail(e, 404)
    return {"ok": True}


# --- the machine's full log as a file --------------------------------------------------------
@app.get("/api/logs/bundle")
def logs_bundle():
    """A zip of the audit log, recent videos with their logs, install tasks, server log tails, machine and settings (no secrets)."""
    data = logbundle.bundle("tải tay")
    name = f"videofactory_logs_{cloud.worker_id()}_{time.strftime('%Y%m%d_%H%M')}.zip"
    return Response(data, media_type="application/zip", headers={"Content-Disposition": f'attachment; filename="{name}"'})


@app.post("/api/logs/send")
def logs_send():
    """Send a log bundle to the portal now (the portal asks this when its owner wants a fresh one)."""
    try:
        return logbundle.send("theo yêu cầu")
    except Exception as e:
        _fail(e)


@app.post("/api/queue/pause")
def queue_pause():
    """Pause by hand: the video being made stops now and waits in the queue; nothing new starts."""
    jobs.hold()
    return {"ok": True}


@app.get("/api/selfheal")
def selfheal_state():
    return selfheal.overview()


@app.post("/api/selfheal/{iid}/{action}")
def selfheal_action(iid: int, action: str):
    try:
        if action == "ignore":
            selfheal.set_status(iid, "ignored")
        elif action == "reopen":
            selfheal.set_status(iid, "new")
        elif action == "fix":  # developer machine: run the code fixer on this incident now
            selfheal.fix_now(iid)
        elif action == "revert":  # undo the setting changes this incident made
            return {"ok": True, "reverted": selfheal.revert(iid)}
        else:
            raise ValueError("Không có thao tác này.")
    except (KeyError, ValueError, RuntimeError) as e:
        _fail(e)
    return {"ok": True}


@app.post("/api/spend/reset")
def spend_reset(body: dict):
    account = str(body.get("account") or "")
    ids = [account] + [p["id"] for p in providers.all_providers() if p.get("key") == account]
    costs.reset(ids)
    return _spend_view()


def _empty_use() -> dict:
    return {"tokens": 0, "cost_usd": 0.0, "work_sec": 0.0, "ai_calls": 0, "videos": 0}


@app.get("/api/state")
def state(request: Request):
    return {
        "settings": _public_settings(),
        "channels": [{**c, "fb": facebook.info(c["id"]), "boost_month": ads.month_committed(c["id"]), "yt": _yt_brief(c["id"]),
                      "platforms": studio_api.channel_platforms(c)} for c in _channels() if _mine(request, c["id"])],
        "platform_catalog": studio_api.PLATFORMS,
        "me": _me(request),
        "channel_defaults": db.CHANNEL_DEFAULTS,
        "engines": tts.ENGINES,
        "languages": {
            code: {"label": lang["label"], "engines": [*lang["engines"], *tts.ANY_LANGUAGE], "default_engine": lang["default_engine"]}
            for code, lang in languages.all().items()
        },
        "workflows": images.list_workflows(),
        "music_workflows": images.list_workflows("music"),
        "video_workflows": images.list_workflows("video"),
        "has_claude": script.has_key(),
        "providers": llm.PROVIDERS,
        "claude_cli": llm.available("claude_code")[0],
        "connections": {p: {"label": llm.PROVIDERS[p], "ready": llm.available(p)[0], "detail": llm.available(p)[1]} for p in llm.PROVIDERS},
        "ai": _ai_view(),
        "license": license.status(),
        "api_providers": {kind: providers.catalog(kind) for kind in ("image", "voice", "music", "sfx")},
        "comfy_installed": comfy.installed(),
        "codex_models": llm.codex_models(),
        "vietsub": {"installed": vietsub.installed(), "langs": vietsub.LANGS, "models": vietsub.ASR_MODELS, "targets": {k: v[0] for k, v in vietsub.TARGETS.items()}},
        "thumb_fonts": {k: v[1] for k, v in fonts.THUMB_FONTS.items()},
        "spend": _spend_view(),
        "ai_pause": jobs.pause_state(),
        "update": updater.found(),
        "cloud": cloud.status(),
        "ai_fallback": llm.fallback_state(),
        "usage": _usage_summary(),
        "ai_limits": llm.get_limits(),
    }


class LicenseIn(BaseModel):
    key: str = ""


@app.post("/api/license")
def set_license(body: LicenseIn):
    try:
        return license.install_key(body.key)
    except ValueError as e:
        _fail(e, 400)


@app.post("/api/license/remove")
def clear_license():
    return license.remove_key()


@app.get("/api/helpers")
def api_helpers():
    """"Dùng máy phụ": the owner's other machines and whether each may draw this machine's pictures now."""
    from . import helper

    if not cloud.can_borrow():
        return {"machines": [], "note": "Máy này chưa ghép nối với portal và chưa có mã mượn máy nên không thấy máy nào khác."}
    return {"machines": helper.scan(force=True), "on": helper.wanted("images")}


@app.get("/api/rent")
def rent_status():
    """"GPU thuê": the machine rented now (if any), what it costs so far, and the last rentals with their numbers."""
    from . import rent

    rows = []
    try:
        rows = [json.loads(x) for x in rent.HISTORY.read_text(encoding="utf-8").splitlines()[-10:] if x.strip()]
    except (OSError, ValueError):
        pass
    return {**rent.status(), "history": rows[::-1], "totals": rent.totals(), "balance": rent.balance(),
            "idle_minutes": config.get("gpu_idle_minutes"), "max_hours": config.get("gpu_max_hours"), "shutdown_when_done": bool(config.get("shutdown_when_done"))}


@app.post("/api/shutdown/cancel")
def shutdown_cancel():
    """The PC was about to turn off ("Tắt máy khi xong video"): it does not."""
    return {"cancelled": jobs.shutdown_cancel()}


@app.get("/api/shutdown")
def shutdown_state():
    return jobs.shutdown_state()


@app.post("/api/rent/stop")
def rent_stop():
    from . import rent

    rent.stop_now()   # a machine still booting: its wait gives up first (it holds the lock destroy() needs)
    return {"ok": rent.destroy("bấm Trả máy ngay")}


@app.post("/api/lipsync/try")
def lipsync_try(body: dict):
    """A trial of speaking clips before a channel turns them on: the listed scenes of a video (their picture and voice)
    made on the rented GPU into <project>/talk_try/NNN.mp4, to be watched. Nothing of the video changes."""
    from . import rent
    from .pipeline import lipsync

    vid, picked = int(body["vid"]), [int(i) for i in body.get("scenes") or []]
    v, sb = _video(vid), jobs.load_storyboard(vid)
    if not sb or not picked:
        _fail(ValueError("Cần video có kịch bản và danh sách cảnh."))
    fmt = (db.get_channel(v["channel_id"]) or {}).get("config", {}).get("format") or "long"
    out_dir = jobs.project_dir(vid) / "talk_try"
    out_dir.mkdir(exist_ok=True)

    # pictures of another video drawn in the channel's look as it is now (style, close framing), to be looked at first
    sample_vid, samples = int(body.get("style_vid") or 0), [int(i) for i in body.get("style_scenes") or []]

    def draw_samples(log):
        import copy

        from .pipeline import images as imgs, script as scr

        ch = dict(db.get_channel(db.get_video(sample_vid)["channel_id"]))
        # a look being tried: the channel's settings with the trial's style, nothing saved
        ch["config"] = {**ch["config"], "close_framing": True, **({"style_prompt": body["style_prompt"]} if body.get("style_prompt") else {})}
        ssb = copy.deepcopy(jobs.load_storyboard(sample_vid))
        ssb["scenes"] = [ssb["scenes"][i] for i in samples]
        scr.reframe_all(ch, ssb, log)
        w, h = imgs.size_for(ch["config"]["format"])
        for k, i in enumerate(samples):
            sc = ssb["scenes"][k]
            f = out_dir / f"style_{sample_vid}_{i:03d}.png"
            imgs.generate(jobs._full_prompt(ch["config"], sc["image_prompt"], ssb), jobs._negative(ch["config"], ssb), w, h, f, backend="comfyui")
            (out_dir / f"style_{sample_vid}_{i:03d}.txt").write_text(f"{sc['shot']} | {sc['narration']}\n{sc['image_prompt']}\n{sc['video_prompt']}", encoding="utf-8")
            log(f"Ảnh mẫu cảnh {i + 1}: xong")

    def run(log):
        rent.ensure(log, {"lipsync"} | ({"images"} if samples else set()))
        if samples:
            try:
                draw_samples(log)
            except Exception as e:  # noqa: BLE001 - the speaking clips are still tried
                log(f"Ảnh mẫu: lỗi {e}")
            rent.ensure(log, {"lipsync"})   # the lipsync models came in the background while the samples were drawn: waited for
        for i in picked:
            sc = sb["scenes"][i]
            t0 = time.time()
            try:
                lipsync.make(jobs.scene_files(vid, i)[1], jobs.scene_files(vid, i)[0], sc["narration"], fmt, out_dir / f"{i:03d}.mp4", sc.get("video_prompt") or "",
                             people=sc.get("layout"), speaker=next(iter(sc.get("speakers") or []), ""))
                log(f"Cảnh {i + 1}: xong trong {time.time() - t0:.0f} giây ({sc['narration']})")
            except Exception as e:  # noqa: BLE001 - the next scene is still tried
                log(f"Cảnh {i + 1}: lỗi {e}")
    return tasks.start(f"lipsync_try_{vid}", "Thử nhép miệng", run)


@app.post("/api/rent/cleanup")
def rent_cleanup():
    from . import rent

    return tasks.start("rent_cleanup", "Dọn máy GPU thuê còn sót", lambda log: rent.cleanup(log))


@app.post("/api/rent/trial")
def rent_trial(only: str = ""):
    """The first trial rental: rent, time a few pictures, a clip, music, a voice, a sound; give the machine back."""
    from . import rent

    if not config.rented():
        _fail(ValueError("Bật \"GPU thuê\" và lưu cài đặt trước."))
    try:
        rent.check_cloud_off()
    except rent.RentError as e:
        _fail(ValueError(str(e)))
    if only == "music":
        return tasks.start("rent_trial", "Thử nhạc trên GPU thuê", lambda log: rent.benchmark(log, "music"))
    return tasks.start("rent_trial", "Thử thuê GPU (đo tốc độ)", rent.benchmark)


@app.get("/api/rent/prices")
def rent_prices():
    """The price of the chosen card on each provider with a key, now (nothing is rented)."""
    from . import rent

    out = {}
    for name in ("runpod", "vast"):
        try:
            out[name] = rent.provider(name).price(str(config.get("gpu_type")))
        except rent.RentError as e:
            out[name] = str(e)
    return out


@app.post("/api/settings")
def save_settings(patch: dict):
    clear = set(patch.pop("_clear", []))
    patch.pop("worker_locked", None)  # only the pairing itself sets this
    if cloud.locked():
        # A worker stays a worker: the link cannot be switched off, the old way of pairing cannot be put back,
        # and the pairing code can only be replaced by another valid one.
        for k in ("cloud_enabled", "cloud_service_account", "cloud_db_url", "cloud_owner_uid", "cloud_worker_name", "cloud_roles", "cloud_bucket", "cloud_storage_url"):
            patch.pop(k, None)
        clear.discard("cloud_pairing")
    for name in ("cloud_pairing", "borrow_pairing"):  # a pairing code is checked before it is stored, so a mistyped one says so at once
        if not patch.get(name):
            continue
        import base64 as _b64

        try:
            raw = "".join(str(patch[name]).split())
            d = json.loads(_b64.urlsafe_b64decode(raw + "=" * (-len(raw) % 4)))
            assert isinstance(d, dict) and d.get("uid") and d.get("worker") and d.get("key") and d.get("db") and d.get("fn")
            patch[name] = raw
        except Exception:
            _fail(ValueError("Mã ghép nối không đúng dạng. Chép lại nguyên mã do portal cấp."))
    for k in clear:   # "Bỏ …" sends only the names to clear (2026-12-14: the 4090's Claude Code token stayed)
        patch.setdefault(k, "")
    for k in SECRETS:  # an empty secret field means "keep what is stored"
        if k in patch and not patch[k] and k not in clear:
            del patch[k]
    if patch.get("gpu_rent") and not config.rented():
        from . import rent

        try:   # the rented-GPU mode never runs with the portal: nothing in it may touch Firebase
            rent.check_cloud_off()
        except rent.RentError as e:
            _fail(ValueError(str(e)))
    if patch.get("gpu_rent") is False and config.rented():
        from . import rent

        threading.Thread(target=rent.destroy, args=("GPU thuê được tắt",), daemon=True).start()
    if "provider_keys" in patch:  # merge: only overwrite keys sent with a non-empty value
        merged = dict(config.get("provider_keys") or {})
        for name, val in (patch["provider_keys"] or {}).items():
            if val:
                merged[name] = val
            elif name in clear:
                merged.pop(name, None)
        patch["provider_keys"] = merged
    config.save_settings(patch)
    if "autostart" in patch:   # start with Windows (hidden) or not: the machine left on to finish a batch, or not
        from . import remote

        remote.set_autostart(bool(patch["autostart"]))
    if patch.get("shutdown_when_done") is False:
        jobs.shutdown_cancel()
    try:
        from . import hub

        hub._mem["caps_at"] = 0.0  # the portal sees a changed switch on the next round, not minutes later
    except Exception:  # noqa: BLE001
        pass
    if any(k.startswith("cloud_") for k in patch):
        threading.Thread(target=cloud.restart, daemon=True).start()  # connect to the portal with the new settings
    waiting = str(config.get("local_faces_state") or "")
    if (patch.get("hf_token") and waiting.startswith("token")) or (patch.get("provider_keys") and waiting == "apikey"):
        faces.start()  # the token / API key the recommended setup was waiting for
    return _public_settings()


# --- channels ---------------------------------------------------------------
class ChannelIn(BaseModel):
    id: int | None = None
    name: str
    config: dict


@app.get("/api/hotdeploy")
def hotdeploy_status():
    from . import hotdeploy

    return {**hotdeploy.status(), "busy": hotdeploy.busy()}


@app.post("/api/channels")
def save_channel(body: ChannelIn, request: Request):
    u = getattr(request.state, "user", None)
    if u and u.get("role") != "owner":   # an admin: only a channel given to them, and only the factory modes they may use
        if not body.id or body.id not in (u.get("channels") or []):
            raise HTTPException(403, "Chỉ admin tổng tạo kênh mới hoặc cấp kênh.")
        old = (db.get_channel(body.id) or {}).get("config") or {}
        for step in config.STEPS:   # each step's place (Xưởng): only the modes this admin may use
            mode = config.step_where(body.config, step) or "local"
            if mode != (config.step_where(old, step) or "local") and mode not in (u.get("modes") or []):
                raise HTTPException(403, "Admin tổng chưa cho tài khoản này dùng chế độ xưởng đó.")
    if not body.name.strip():
        _fail(ValueError("Tên kênh không được trống."))
    slot = str(body.config.get("publish_time") or "").strip()
    if slot and not re.fullmatch(r"([01]?\d|2[0-3]):[0-5]\d", slot):
        _fail(ValueError("Giờ công khai phải có dạng HH:MM, ví dụ 19:30."))
    body.config["publish_time"] = slot
    if body.id and not db.get_channel(body.id):
        _fail(KeyError("Không có kênh này"), 404)
    if body.id:  # the settings form does not carry this switch: saving the form must not undo a hand-over
        body.config["handed_over"] = bool(db.get_channel(body.id)["config"].get("handed_over"))
    cid = db.save_channel(body.id, body.name.strip(), body.config)
    _sync_rent()
    return db.get_channel(cid)


def _sync_rent() -> None:
    """Each channel's Xưởng says local or rented; the machine keeps renting (its watcher, the idle give-back) while any does."""
    if not config.get("machine_mode"):
        return
    own = config.load_settings().get("machine_mode") == "rent"
    want = any((config.step_where(c["config"], s) or ("rent" if own else "local")) == "rent" for c in db.list_channels() for s in config.STEPS)
    if bool(config.load_settings().get("gpu_rent")) != want:
        config.save_settings({"gpu_rent": want})


@app.delete("/api/channels/{cid}")
def delete_channel(cid: int):
    db.delete_channel(cid)
    facebook.disconnect(cid)
    for folder in (config.DATA / "cast" / str(cid), config.DATA / "books" / str(cid)):  # the channel's cast and book go with it
        shutil.rmtree(folder, ignore_errors=True)
    return {"ok": True}


_footage_scans: dict[int, dict] = {}


@app.post("/api/channels/{cid}/footage/scan")
def footage_scan(cid: int):
    """Look through the channel's own video folders and add what is new to its library of clips (in the background)."""
    from . import footage

    ch = db.get_channel(cid) or _fail(KeyError("Không có kênh này"), 404)
    if not footage.dirs(ch["config"]):
        _fail(ValueError("Kênh chưa có thư mục video tự quay nào (hoặc thư mục không mở được)."))
    if (_footage_scans.get(cid) or {}).get("running"):
        return _footage_scans[cid]
    state = _footage_scans[cid] = {"running": True, "log": [], "progress": 0.0}

    def work():
        try:
            with llm.channel(ch["config"]):
                state.update(footage.scan(cid, ch["config"], lambda m: state["log"].append(m), lambda f: state.update(progress=round(f, 3))))
        except Exception as e:  # noqa: BLE001
            state["log"].append(f"LỖI: {e}")
        finally:
            state["running"] = False

    threading.Thread(target=work, daemon=True).start()
    return state


@app.get("/api/channels/{cid}/footage")
def footage_view(cid: int):
    from . import footage

    lib = footage.load(cid)
    return {"clips": len(lib["clips"]), "files": len(lib["files"]), "scan": _footage_scans.get(cid) or {}}


@app.post("/api/channels/{cid}/topics")
def suggest_topics(cid: int, body: dict):
    ch = db.get_channel(cid) or _fail(KeyError("Không có kênh này"), 404)
    try:
        with llm.channel(ch["config"]):  # use this channel's writer provider
            return {"topics": script.suggest_topics(ch, int(body.get("count", 8)), [v["topic"] for v in db.list_videos(cid)])}
    except script.ScriptError as e:
        _fail(e)


@app.get("/api/channels/{cid}/director")
def director_topics(cid: int, fresh: int = 0, count: int = 4):
    """The director's look at the channel's earlier videos and 3-5 topics for the next one (the new-video dialog
    asks it when it opens; kept a few hours per channel, one AI call)."""
    ch = db.get_channel(cid) or _fail(KeyError("Không có kênh này"), 404)
    try:
        with llm.channel(ch["config"]):
            return topic_director.propose(ch, count, fresh=bool(fresh))
    except script.ScriptError as e:
        _fail(e)


@app.get("/api/voices")
def voices(engine: str):
    try:
        return {"voices": tts.list_voices(engine)}
    except Exception as e:
        return {"voices": [], "error": str(e)}


@app.post("/api/voices/upload")
async def upload_voice(file: UploadFile):
    name = re.sub(r"[^\w.\-]", "_", Path(file.filename or "voice.wav").name).lstrip(".") or "voice.wav"
    if Path(name).suffix.lower() not in (".wav", ".mp3", ".m4a", ".flac", ".ogg", ".aac"):
        _fail(ValueError("Chỉ nhận file âm thanh (.wav, .mp3, .m4a, .flac, .ogg)."))
    (config.VOICES / name).write_bytes(await file.read())
    return {"name": name}


# --- "Giọng của tôi": a zip of recordings, one per feeling, read by VoxCPM2 (see app/myvoice.py). The portal
# checks a zip in the browser and keeps the voice in the database, from where every machine fetches it; these
# are the same steps on the machine itself.
_MV_CHECKS: dict[str, dict] = {}


@app.get("/api/myvoices")
def myvoices_list():
    return {"voices": myvoice.voices(), "emotions": [{"id": k, "label": myvoice.EMO_LABEL[k]} for k in myvoice.EMOTIONS], "sync_error": myvoice._sync["error"]}


@app.post("/api/myvoices/check")
async def myvoices_check(file: UploadFile):
    raw = await file.read(myvoice.MAX_ZIP + 1)
    token = f"{int(time.time() * 1000)}"
    try:
        report = myvoice.read_zip(raw, config.DATA / "tmp" / f"myvoice_{token}")
    except myvoice.VoiceError as e:
        _fail(e)
    for old in [k for k in _MV_CHECKS if time.time() * 1000 - int(k) > 3600_000]:  # checks left unsaved for an hour
        shutil.rmtree(_MV_CHECKS.pop(old).get("work") or "", ignore_errors=True)
    _MV_CHECKS[token] = report
    return {"token": token, **myvoice.public(report)}


@app.get("/api/myvoices/check/{token}/{i}")
def myvoices_listen(token: str, i: int):
    report = _MV_CHECKS.get(token)
    if not report or not 0 <= i < len(report["files"]):
        raise HTTPException(404)
    return FileResponse(report["files"][i]["_path"], headers={"Cache-Control": "no-store"})


@app.post("/api/myvoices/save")
def myvoices_save(body: dict):
    report = _MV_CHECKS.get(str(body.get("token") or ""))
    if not report:
        _fail(ValueError("Phiên kiểm tra đã hết hạn, chọn lại file zip."))
    try:
        meta = myvoice.save(str(body.get("name") or "").strip(), report, str(body.get("gender") or ""), str(body.get("age") or ""))
    except myvoice.VoiceError as e:
        _fail(e)
    _MV_CHECKS.pop(str(body.get("token")), None)
    tts._catalog.pop("voxcpm", None)
    return {"name": meta["name"], "emotions": sorted(meta["files"]), "hash": meta["hash"]}


@app.delete("/api/myvoices/{name}")
def myvoices_delete(name: str):
    try:
        myvoice.delete(name)
    except myvoice.VoiceError as e:
        _fail(e)
    tts._catalog.pop("voxcpm", None)
    return {"ok": True}


@app.post("/api/myvoices/sync")
def myvoices_sync():
    got = myvoice.sync(force=True)
    tts._catalog.pop("voxcpm", None)
    return {**got, "voices": myvoice.mine()}


# --- finding a niche for a new channel (Opus 5.5 searching the web; started from the portal, asked until done)
@app.post("/api/research/niche")
def research_niche(body: dict):
    return niche.start(body or {})


# --- a YouTube channel or Facebook Page just linked to a new channel: its settings filled in by the AI (asked until done)
@app.post("/api/research/fill")
def research_fill(body: dict):
    return niche.start(body or {}, "fill")


# --- advice for a channel that already exists: its potential, its settings, its description and avatar, videos to drop
@app.post("/api/research/channel")
def research_channel(body: dict):
    return niche.start(body or {}, "advise")


# --- the portal's "AI tìm ảnh" (theme library): search terms for the open image sites, written by this machine's AI
#     (Claude Code on its subscription, say) so the portal needs no API key. The search itself runs on the portal's server.
_MEDIA_THEMES = {
    "full": "セクシー (sexy): alluring adult anime women, fan-service and pin-up style; suggestive is wanted (curves, thighs, hips, butt, cleavage, swimsuits, tight or revealing outfits, poses from behind), never nude or explicit",
    "calm": "まったり (calm): chill, pretty and cute: cozy everyday scenes, cute girls in casual or cosy clothes, smiles, pets, cafes, rain, pastel colours; wholesome, no fan service",
    "funny": "おもしろ (funny): comedic anime moments in good quality: smug, surprised, crying, laughing or panicking faces, chibi, parody, gag scenes",
}
_MEDIA_PLAN = {
    "type": "object",
    "properties": {"queries": {"type": "array", "items": {"type": "object", "properties": {
        "site": {"type": "string", "enum": ["danbooru", "safebooru", "wallhaven"]}, "terms": {"type": "string"}},
        "required": ["site", "terms"], "additionalProperties": False}}, "note": {"type": "string"}},
    "required": ["queries", "note"], "additionalProperties": False,
}


@app.post("/api/media/plan")
def media_plan(body: dict):
    theme = str(body.get("theme") or "full")
    if theme not in _MEDIA_THEMES:
        _fail(ValueError("Theme không hợp lệ."))
    where, kinds = str(body.get("where") or "")[:200], [k for k in (body.get("kinds") or []) if k in ("img", "gif", "clip")][:3]
    provider, _, model = str(body.get("ai") or "").partition("/")
    try:
        out = llm.ask(
            "You turn a request for pictures into search terms for image sites. danbooru: exactly one or two real danbooru tags separated by a space "
            "(underscores inside a tag, e.g. 'thick_thighs ass' or 'hatsune_miku smile'); safebooru: up to three danbooru-style tags; wallhaven: a short English "
            "keyword phrase. Follow the owner's words closely: translate each wish (often Vietnamese) into the nearest real tags and keep its intent and strength; "
            "do not soften it, do not swap in a different subject. Never add rating:, order: or score: terms: the server filters ratings by the theme itself. Give "
            "4 to 6 queries, varied, the closest first; prefer danbooru for GIFs and clips (animated_gif, animated). Never ask for nudity, sex or anyone who looks "
            "underage. `note`: one short sentence in Vietnamese saying what you searched for.",
            f"Theme: {_MEDIA_THEMES[theme]}" + chr(10) + f"Place: {where or '-'}" + chr(10) + f"Kinds wanted: {', '.join(kinds) or 'img'}" + chr(10)
            + f"The owner's words (may be Vietnamese, may be empty): {str(body.get('prompt') or '')[:400] or '(none)'}",
            _MEDIA_PLAN, role="writer", max_tokens=2000, provider=provider or None, model=model or None)
    except Exception as e:  # noqa: BLE001
        _fail(e)
    qs = [{"site": q.get("site"), "terms": str(q.get("terms") or "")[:100]} for q in (out.get("queries") or []) if q.get("site") in ("danbooru", "safebooru", "wallhaven")][:6]
    return {"queries": qs, "note": str(out.get("note") or "")[:300], "by": f"{provider or 'AI'} · {model or ''}".strip(" ·")}


# --- the channel's profile picture or banner drawn here from the adviser's prompt (see art.py)
@app.post("/api/channel/art")
def channel_art(body: dict):
    from . import art

    try:
        return art.start(body or {})
    except ValueError as e:
        raise HTTPException(400, str(e)) from None


@app.get("/api/channel/art/{tid}")
def channel_art_state(tid: str, full: int = 0):
    from . import art

    return art.state(tid, bool(full))


@app.get("/api/research/niche/{tid}")
def research_niche_state(tid: str):
    return niche.state(tid)


@app.post("/api/voices/preview")
def preview_voice(body: dict):
    out = config.DATA / "preview.wav"
    try:
        cfg = {**db.CHANNEL_DEFAULTS, **(body.get("config") or {})}
        text = str(body.get("text") or languages.get(cfg["language"])["preview_text"] or "1, 2, 3.")[:600]
        tts.synthesize([(text, out)], cfg)
        if body.get("b64"):  # through the cloud portal, which carries text only
            import base64
            m4a = out.with_suffix(".m4a")
            jobs.run([config.find_tool("ffmpeg"), "-y", "-v", "error", "-i", str(out), "-c:a", "aac", "-b:a", "64k", str(m4a)])
            return {"audio": "data:audio/mp4;base64," + base64.b64encode(m4a.read_bytes()).decode()}
    except Exception as e:
        _fail(e)
    return Response(out.read_bytes(), media_type="audio/wav")


# --- videos -----------------------------------------------------------------
def _video_out(v: dict, detail: bool = False) -> dict:
    if isinstance(v.get("meta"), dict) and "pin" in v["meta"]:  # the PIN is told only by /pin, to the portal
        v["meta"] = {k: x for k, x in v["meta"].items() if k != "pin"}
    proj = jobs.project_dir(v["id"])
    v["has_video"] = (proj / "final.mp4").exists()
    v["has_thumb"] = (proj / "thumbnail.jpg").exists()
    v["has_short"] = (proj / "teaser.mp4").exists() and not v["meta"].get("teaser_id")   # cut, to be watched before it goes up
    v["stamp"] = int(v["updated_at"] or 0)
    if detail:   # the Shorts cut from it, to download (owner 2026-12-16: posted by hand too)
        v["short_files"] = [n for n in ("teaser.mp4", "short2.mp4", "short3.mp4", "short4.mp4") if (proj / n).exists()]
    v["stopping"] = jobs.stopping(v["id"])  # {"since", "wait"} while a cancel or a pause is taking effect
    if detail:
        sb = jobs.load_storyboard(v["id"])
        if sb:
            try:   # where each scene starts and how long it lasts in the rendered video (the review list seeks there)
                spans = json.loads((proj / "scenes_at.json").read_text(encoding="utf-8"))
            except (OSError, ValueError):
                spans = []
            for i, sc in enumerate(sb["scenes"]):
                audio, img = jobs.scene_files(v["id"], i)
                sc["has_audio"], sc["has_image"] = audio.exists(), img.exists()
                rec = spans[i][2] if i < len(spans) and len(spans[i]) > 2 and v["has_video"] else None   # what the render used
                sc["clip_file"] = jobs.clip_file(v["id"], i).exists()
                sc["has_clip"] = sc["clip_file"] if rec is None else bool(rec)
                # a video rendered before that was written down, its clips cleaned away: planned as a clip, maybe a still
                sc["clip_maybe"] = rec is None and not sc["has_clip"] and bool(sc.get("video_prompt")) and v["has_video"]
                if i < len(spans) and v["has_video"]:
                    sc["at"], sc["dur"] = spans[i][0], spans[i][1]
        v["storyboard"] = sb
        v["refs"] = [p.name for p in jobs.ref_images(v["id"])]
        rf = proj / "research.txt"
        v["research"] = rf.read_text(encoding="utf-8") if rf.exists() else ""
    return v


# What the list of videos leaves out: the detail dialog reads it from /api/videos/{id} (the description, tags and chapters
# alone were half of the list, and through the portal every byte of it is billed by the database each time it is asked)
_LIST_DROP = ("description", "tags", "chapters", "feedback_log", "feedback", "pin")


def _list_meta(meta: dict) -> dict:
    m = {k: v for k, v in (meta or {}).items() if k not in _LIST_DROP}
    c = m.get("cost")
    if isinstance(c, dict):   # the totals and, per step, only what the API providers cost (costTotals in app.js)
        m["cost"] = {**{k: v for k, v in c.items() if k != "steps"},
                     "steps": {name: {"api": s.get("api") or {}} for name, s in (c.get("steps") or {}).items() if isinstance(s, dict) and s.get("api")}}
    return m


ACTIVE = ("queued", "running", "uploading")


@app.get("/api/videos")
def list_videos(request: Request, active: int = 0):
    """Every video (lighter than the detail), with the notifications. active=1: only the videos being made or waiting
    (a few hundred bytes: what a page through the portal asks every few seconds), without the notifications."""
    videos = [v for v in db.list_videos() if _mine(request, v["channel_id"])]   # an admin: the videos of their channels
    pace = jobs.stage_pace(videos)
    chans = {c["id"]: c["config"] for c in db.list_channels()}
    out = [{**_video_out(v), "meta": _list_meta(v.get("meta") or {}), "locked": not video_open(request, v["id"])} for v in videos if not active or v["status"] in ACTIVE]
    typical = jobs.typical_seconds(videos)   # each channel's own pace: a subtitle video is not a story episode
    kind_typical: dict = {}   # a new channel: the pace of its kind's channels (another subtitle channel)
    for cid, sec in typical.items():
        kind_typical.setdefault((chans.get(cid) or {}).get("content_type"), []).append(sec)
    kind_typical = {k: sorted(xs)[len(xs) // 2] for k, xs in kind_typical.items()}
    ahead = 0.0  # seconds of work in front of each queued video (the running one, then earlier queued ones)
    for v in sorted(out, key=lambda x: x["id"]):
        cfg = chans.get(v["channel_id"])
        if not cfg:
            continue
        own = typical.get(v["channel_id"]) or kind_typical.get(cfg.get("content_type"))
        if v["status"] == "running":
            v["eta"] = jobs.eta(v, cfg, pace)
            if v["eta"]:
                ahead += v["eta"].get("sec", 0)
            elif own:   # stages the estimate does not know (a subtitle video's): what is left of its channel's usual time
                ahead += own * max(0.1, 1 - float(v.get("progress") or 0))
        elif v["status"] == "queued" and not jobs.pause_state()["until"]:
            v["eta"] = {"wait": round(ahead), "rough": not pace}
            ahead += own or sum(s for s, _ in pace.values()) or 600
    if active:
        return {"videos": out, "active": True}
    return {"videos": out, "notifications": db.list_notifications()}


@app.get("/api/videos/{vid}/last")
def video_last(vid: int):
    """The newest log line of a video being made: the queue shows what is being done right now (owner, 2026-12-09)."""
    return {"last": db.last_log(vid)}


@app.get("/api/notifications")
def api_notifications(limit: int = 40):
    """The bell: the newest notifications (each with its page, `link`, and how many times it came, `count`) and how
    many are unread (notes.py). Those whose job is done are taken away first (notes.stale_ids)."""
    try:
        db.prune_notifications()
    except Exception:  # noqa: BLE001 - the bell still shows what it has
        pass
    return {"notifications": db.list_notifications(max(1, min(200, limit))), "unread": db.unread_notifications()}


@app.post("/api/notifications/clear")
async def clear_notifications(request: Request):
    """No body: every notification deleted. {"ids": [...]}: only those."""
    try:
        body = await request.json()
    except ValueError:
        body = {}
    ids = body.get("ids") if isinstance(body, dict) else None
    db.clear_notifications([int(i) for i in ids if str(i).isdigit()] if isinstance(ids, list) else None)
    return {"ok": True, "unread": db.unread_notifications()}


@app.post("/api/notifications/read")
async def read_notifications(request: Request):
    """No body: every one read. {"ids": [...], "read": false}: only those, read or unread again."""
    try:
        body = await request.json()
    except ValueError:
        body = {}
    ids = body.get("ids") if isinstance(body, dict) else None
    db.mark_notifications_read([int(i) for i in ids if str(i).isdigit()] if isinstance(ids, list) else None,
                               bool(body.get("read", True)) if isinstance(body, dict) else True)
    return {"ok": True, "unread": db.unread_notifications()}


# --- first-run onboarding: import data + models from a previous install --------
_onboard = {"running": False, "done": False, "error": "", "step": "", "percent": 0}


def _dir_size(p: Path) -> int:
    total = 0
    for root, _, files in os.walk(p):
        for f in files:
            try:
                total += (Path(root) / f).stat().st_size
            except OSError:
                pass
    return total


def _copy_with_progress(src: Path, dst: Path, on_bytes) -> None:
    for root, _, files in os.walk(src):
        rel = Path(root).relative_to(src)
        (dst / rel).mkdir(parents=True, exist_ok=True)
        for f in files:
            shutil.copy2(Path(root) / f, dst / rel / f)
            on_bytes((dst / rel / f).stat().st_size)


def _do_import(src: Path):
    try:
        jobs_dirs = [(src / "data", config.DATA), (src / "tools", config.TOOLS)]
        total = sum(_dir_size(s) for s, _ in jobs_dirs if s.is_dir()) or 1
        done = [0]
        mb = 1024 * 1024

        def tick(n: int):
            done[0] += n
            _onboard["percent"] = round(done[0] / total * 100, 1)
            _onboard["step"] = f"Đang chép... {_onboard['percent']}%  ({done[0] // mb} / {total // mb} MB)"

        for s, dst in jobs_dirs:
            if s.is_dir():
                _copy_with_progress(s, dst, tick)
        for f in ("languages.json", "providers.json"):
            if (src / f).is_file():
                shutil.copyfile(src / f, config.ROOT / f)
        config.save_settings({"onboard_done": True})
        jobs.requeue_interrupted()  # imported videos left mid-run resume from their cached stage
        _onboard.update(running=False, done=True, percent=100, step="Xong")
    except Exception as e:  # noqa: BLE001
        _onboard.update(running=False, error=str(e)[:300])


@app.post("/api/onboard/import")
def onboard_import(body: dict):
    src = Path(str(body.get("path", "")).strip().strip('"'))
    if not src.is_dir():
        _fail(RuntimeError(f"Không thấy thư mục: {src}"), 400)
    if not (src / "data").is_dir() and not (src / "tools").is_dir():
        _fail(RuntimeError("Thư mục này không có 'data' hay 'tools' bên trong. Hãy chọn đúng thư mục gốc của bản cũ."), 400)
    if not _onboard["running"]:
        _onboard.update(running=True, done=False, error="", step="Đang tính dung lượng...", percent=0)
        threading.Thread(target=_do_import, args=(src,), daemon=True).start()
    return _onboard


@app.get("/api/onboard/status")
def onboard_status():
    return _onboard


@app.post("/api/onboard/skip")
def onboard_skip():
    config.save_settings({"onboard_done": True})
    return {"ok": True}


class VideosIn(BaseModel):
    channel_id: int
    topics: list[str] = []
    notes: str = ""
    auto: int = 0  # number of extra videos whose topic the AI chooses from the channel's pillars
    title: str = ""  # the owner's title for a single video: the writer keeps it
    reasons: dict[str, str] = {}  # topic -> why the director proposed it (the owner took a proposal): told to the writer
    advice: str = ""  # the director's view of the earlier videos (keep / change), told to the writer with a proposal
    step_auto: bool = False  # the video runs every step without stopping (app/steps.py), on the channel's machines


@app.post("/api/videos")
def create_videos(body: VideosIn):
    lic = license.status()
    if not lic["valid"]:
        _fail(RuntimeError(lic["reason"] + " Liên hệ người cung cấp để gia hạn."), 403)
    if not db.get_channel(body.channel_id):
        _fail(KeyError("Không có kênh này"), 404)
    try:
        jobs._not_handed_over(body.channel_id)
    except RuntimeError as e:
        _fail(e)
    ids = []
    title = body.title.strip() if len([t for t in body.topics if t.strip()]) <= 1 else ""
    notes = (f"Tiêu đề do chủ kênh đặt, giữ nguyên: {title}\n" if title else "") + body.notes
    for topic in (t.strip() for t in body.topics or ([title] if title else [])):
        if topic:
            why = body.reasons.get(topic, "")
            vid = db.create_video(body.channel_id, topic, "\n".join(x for x in (notes, topic_director.note_for(why, body.advice if why else "")) if x.strip()))
            if title:
                db.update_video(vid, title=title)
            steps.begin(vid, auto=body.step_auto)   # it stops before each of its steps (unless auto mode is on)
            jobs.enqueue(vid)
            ids.append(vid)
    if body.auto and db.get_channel(body.channel_id)["config"].get("content_type") == "book":
        try:  # a book channel: "more videos" means the next episodes of the plan
            return {"ids": ids + jobs.next_episodes(body.channel_id, body.auto)}
        except Exception as e:
            _fail(e)
    if body.auto and db.get_channel(body.channel_id)["config"].get("content_type") == "vietsub":
        try:  # a subtitle channel has no topics to invent: "more videos" means the newest ones from its sources
            found = jobs.crawl(body.channel_id, body.auto)
        except Exception as e:
            _fail(e)
        return {"ids": ids + found.get("ids", []), "added": found["added"], "errors": found["errors"]}
    for _ in range(max(0, min(20, body.auto))):
        vid = db.create_video(body.channel_id, "", body.notes)  # empty topic: chosen by the AI in the research stage
        steps.begin(vid, auto=body.step_auto)
        jobs.enqueue(vid)
        ids.append(vid)
    return {"ids": ids}


# --- picture posts ("Bài đăng"): the AI writes, Flow draws, the owner places the bubbles and approves (app/posts.py)
def _post_call(fn, *a):
    from . import posts

    try:
        return fn(*a)
    except posts.PostError as e:
        _fail(ValueError(str(e)))


@app.get("/api/channels/{cid}/posts")
def posts_list(cid: int):
    from . import posts

    db.get_channel(cid) or _fail(KeyError("Không có kênh này"), 404)
    return {"posts": posts.all_of(cid), "people": [p["name"] for p in posts._people(cid)]}


@app.post("/api/channels/{cid}/posts")
def posts_new(cid: int, body: dict):
    from . import posts

    db.get_channel(cid) or _fail(KeyError("Không có kênh này"), 404)
    p = _post_call(posts.write, cid, str(body.get("idea") or ""))
    if body.get("draw", True):
        p = _post_call(posts.start_draw, cid, p["id"])
    return p


@app.post("/api/channels/{cid}/posts/{pid}")
def posts_edit(cid: int, pid: str, body: dict):
    from . import posts

    return _post_call(posts.edit, cid, pid, body)


@app.post("/api/channels/{cid}/posts/{pid}/draw")
def posts_draw(cid: int, pid: str):
    from . import posts

    return _post_call(posts.start_draw, cid, pid)


@app.post("/api/channels/{cid}/posts/{pid}/publish")
def posts_publish(cid: int, pid: str):
    from . import posts

    try:
        return _post_call(posts.publish, cid, pid)
    except facebook.FacebookError as e:
        _fail(ValueError(f"Facebook: {e}"))


@app.post("/api/channels/{cid}/posts/{pid}/remove")
def posts_remove(cid: int, pid: str):
    from . import posts

    _post_call(posts.remove, cid, pid)
    return {"ok": True}


@app.get("/api/channels/{cid}/posts/{pid}/picture")
def posts_picture(cid: int, pid: str, which: str = "post"):
    from . import posts

    f = _post_call(posts.picture, cid, pid, which if which in ("post", "clean") else "post")
    if not f.exists():
        _fail(KeyError("Bài chưa có ảnh"), 404)
    return FileResponse(f, headers={"Cache-Control": "no-store"})


@app.post("/api/channels/{cid}/audiostory")
async def audiostory_add(cid: int, request: Request, file: UploadFile | None = File(None), path: str = Form(""), url: str = Form(""), caption: str = Form("")):
    """An audio-story channel's new video: the story's mp3 (uploaded, or a file on this machine) and the link of the
    post it comes from. The rest runs by itself (app/pipeline/audiostory.py)."""
    import shutil as _sh

    ch = db.get_channel(cid) or _fail(KeyError("Không có kênh này"), 404)
    if ch["config"].get("content_type") != "audiostory":
        _fail(ValueError("Kênh này không phải kênh truyện audio."))
    local = Path(path.strip().strip('"')) if path.strip() else None
    url = vietsub.link_in(url.strip())   # (a pasted Douyin share sentence counts as its link)
    if url and not re.match(r"https?://", url):
        _fail(ValueError("Link bài gốc phải bắt đầu bằng http."))
    if not file and not (local and local.is_file()):
        if not url:
            _fail(ValueError("Dán link bài gốc (app tự tải tiếng của truyện), hoặc chọn file mp3 của truyện."))
        # only the link: the job downloads the post and keeps its sound (jobs._run_audiostory); never the same story twice
        did = vietsub.douyin_id(url) if vietsub.is_douyin(url) else None
        key = f"Douyin:{did}" if did else url
        if any((v["meta"].get("source") or {}).get("key") == key for v in db.list_videos(cid)):
            _fail(ValueError("Truyện này kênh đã làm rồi."))
        vid = db.create_video(cid, url, "")
        db.update_video(vid, meta={**db.get_video(vid)["meta"], "source": {"url": url, "caption": caption.strip(), "key": key}})
        db.log(vid, f"Nhận link truyện {url}: app tự tải tiếng của bài.")
        jobs.enqueue(vid)
        return {"id": vid}
    name = (file.filename if file else local.name) or "story.mp3"
    vid = db.create_video(cid, url or name, "")
    dst = jobs.project_dir(vid) / "source.mp3"
    dst.parent.mkdir(parents=True, exist_ok=True)
    if file:
        with dst.open("wb") as fh:
            _sh.copyfileobj(file.file, fh)
    else:
        _sh.copy(local, dst)
    db.update_video(vid, meta={**db.get_video(vid)["meta"], "source": {"url": url, "file": name, "caption": caption.strip()}})
    db.log(vid, f"Nhận file {name}" + (f" và link gốc {url}" if url else "") + ".")
    jobs.enqueue(vid)
    return {"id": vid}


def _video(vid: int) -> dict:
    return db.get_video(vid) or _fail(KeyError("Không có video này"), 404)


@app.get("/api/videos/{vid}")
def get_video(vid: int, after: int = 0, lite: int = 0):
    if lite:   # the open video page's poll: where it is and the new log lines, not its whole storyboard again (1 MB)
        v = _video(vid)
        return {"id": vid, "status": v["status"], "progress": v.get("progress"), "step": v.get("step"), "stage": v.get("stage"),
                "logs": db.get_logs(vid, after)}
    v = _video_out(_video(vid), detail=True)
    v["logs"] = db.get_logs(vid, after)
    return v


# Before a video is made: hours, rented-GPU money and API / AI money with the channel's factory now (app/estimate.py)
@app.get("/api/channels/{cid}/estimate")
def channel_estimate(cid: int):
    from . import estimate

    try:
        return estimate.for_channel(cid)
    except KeyError as e:
        _fail(e, 404)


@app.get("/api/videos/{vid}/estimate")
def video_estimate(vid: int):
    from . import estimate

    _video(vid)
    return estimate.for_video(vid)


# The stops before each step (app/steps.py): the panel, "Chạy bước này" with the machine chosen, the auto switch
@app.get("/api/videos/{vid}/steps")
def video_steps(vid: int, fast: int = 0):
    _video(vid)
    return steps.view(vid, with_options=not fast)


@app.get("/api/videos/{vid}/cast")
def video_cast(vid: int):
    """The episode's characters and their sheets (owner, 2026-12-10: "Trang này k xem đc danh sách ảnh nhân vật của
    tập à"): each one's portrait and four views, which exist, and whether the sheet passed its check."""
    from . import sets

    v = _video(vid)
    cid = v["channel_id"]
    sb = jobs.load_storyboard(vid) or {}
    out = []
    for name in sets.cast_in(sb):
        c = cast.find(cid, name)
        files = {"portrait": cast.portrait(cid, name), **{w: cast.angle(cid, name, w) for w in cast.ANGLES}} if c else {}
        have = {k: f.exists() for k, f in files.items()}
        out.append({"name": name, "slug": cast.slug(c["name"]) if c else "", "look": str((c or {}).get("look") or "")[:300],
                    "ok": bool((c or {}).get("sheet_ok")), "have": have,
                    "at": int(max([f.stat().st_mtime for k, f in files.items() if have.get(k)] or [0]))})
    return {"channel": cid, "cast": out}


@app.post("/api/videos/{vid}/steps/run")
def video_step_run(vid: int, body: dict):
    """{"step", "machine"}: the step the video waits before runs on that machine (the video is queued again)."""
    v = _video(vid)
    step, machine = str(body.get("step") or ""), str(body.get("machine") or "")
    try:
        got = steps.confirm(vid, step, machine)
    except LookupError as e:
        raise HTTPException(409, str(e)) from None
    except ValueError as e:
        _fail(e)
    db.log(vid, f"Bạn cho chạy bước {steps.TITLE[step]} trên {steps.label(machine)}.")
    if step == "publish":   # the last stop is the review of the finished video: publishing it is this step
        ch = db.get_channel(v["channel_id"]) or {}
        if v["status"] == "review" and (ch.get("yt_connected") or (ch and facebook.info(ch["id"])["connected"])) and (jobs.project_dir(vid) / "final.mp4").exists():
            db.update_video(vid, status="uploading", progress=0, error="")
            steps.done(vid, "publish")
            jobs.publish(vid)
        return {"ok": True, **got, "resume": False}
    if got["resume"] and vid not in jobs.busy():
        jobs.enqueue(vid)   # (stopped but not yet marked "gate": the run's stop handler sees the go and queues it)
    return {"ok": True, **got}


@app.post("/api/videos/{vid}/steps/approve")
def video_step_approve(vid: int, body: dict):
    """{"step"}: the owner approved what that step made (at the stop after it); the panel then asks for the machine."""
    _video(vid)
    step = str(body.get("step") or "")
    try:
        steps.approve(vid, step)
    except ValueError as e:
        _fail(e)
    db.log(vid, f"Bạn duyệt {steps.MADE.get(step, step)}.")
    return steps.view(vid)


@app.get("/api/videos/{vid}/steps/why")
def video_step_why(vid: int):
    """Why the director thinks this topic is right for the channel, in two or three Vietnamese sentences: written once
    by the AI from the channel, its earlier videos and the episode's outline, then kept (meta.topic_why)."""
    from . import llm

    v = _video(vid)
    if v["meta"].get("topic_why"):
        return {"why": v["meta"]["topic_why"]}
    ch = db.get_channel(v["channel_id"]) or {"config": {}}
    cfg = ch.get("config") or {}
    try:
        outline = (jobs.project_dir(vid) / "research.txt").read_text(encoding="utf-8")[:3000]
    except OSError:
        outline = ""
    earlier = [x for x in db.list_videos(ch.get("id")) if x["id"] != vid and x.get("youtube_id")][:8]
    nl = chr(10)
    past = nl.join(f"- {x.get('title') or x.get('topic')}: {((x.get('meta') or {}).get('stats') or {}).get('viewCount', '?')} lượt xem" for x in earlier)
    prompt = nl.join([
        f"Kênh: {ch.get('name')}. Khán giả: {cfg.get('audience', '')}. Giọng kênh: {cfg.get('tone', '')}.",
        "Các tập trước:", past or "(chưa có)", "",
        f"Chủ đề tập này: {v.get('topic')}", f"Ghi chú của chủ kênh: {v.get('notes') or ''}", "",
        "Dàn ý:", outline or "(chưa có)", "",
        "Viết 2-3 câu tiếng Việt, giọng đạo diễn nói với chủ kênh: vì sao chủ đề này hợp kênh và giữ được người xem "
        "(điều gì mới so với các tập trước, cái móc của nó). Không dùng thuật ngữ, không nhắc AI."])
    try:
        r = llm.ask_as("director", "Bạn là đạo diễn của kênh.", prompt,
                       {"type": "object", "properties": {"why": {"type": "string"}}, "required": ["why"]}, max_tokens=800)
    except Exception as e:  # noqa: BLE001
        _fail(ValueError(f"Đạo diễn chưa viết được lý do: {e}"))
    why = str(r.get("why") or "").strip()
    if why:
        v2 = db.get_video(vid)
        db.update_video(vid, meta={**v2["meta"], "topic_why": why})
    return {"why": why}


@app.post("/api/videos/{vid}/steps/auto")
def video_steps_auto(vid: int, body: dict):
    """{"on": bool, "machines": {step: machine}}: the video's auto switch (nobody reviews until it is done)."""
    v = _video(vid)
    try:
        got = steps.set_auto(vid, bool(body.get("on")), body.get("machines") or {})
    except ValueError as e:
        _fail(e)
    db.log(vid, "Bật tự chạy: các bước còn lại chạy liền, không dừng chờ duyệt." if got["auto"] else "Tắt tự chạy: video dừng trước mỗi bước.")
    if got["resume"] and v["status"] == "gate" and vid not in jobs.busy():
        jobs.enqueue(vid)
    return {"ok": True, **got}


@app.put("/api/videos/{vid}")
def update_video(vid: int, body: dict):
    v = _video(vid)
    meta = dict(v["meta"])
    if "description" in body:
        meta["description"] = body["description"]
    if "tags" in body:
        meta["tags"] = [t.strip() for t in body["tags"] if t.strip()]
    if "research" in body:  # the owner may correct or extend what the AI found
        (jobs.project_dir(vid) / "research.txt").write_text(str(body["research"]), encoding="utf-8")
    if "publish_now" in body:  # this one video goes public as soon as it is up, whatever the channel's posting time
        meta["publish_now"] = bool(body["publish_now"])
        if meta["publish_now"]:
            body = {**body, "publish_at": None}
    db.update_video(vid, title=body.get("title", v["title"]), meta=meta, publish_at=body.get("publish_at", v["publish_at"]) or None)
    return {"ok": True}


@app.put("/api/videos/{vid}/scenes/{idx}")
def update_scene(vid: int, idx: int, body: dict):
    """Edit a scene. Changed text drops its audio; a changed prompt (or regen) drops its image."""
    _idle(_video(vid), "sửa cảnh")
    sb = jobs.load_storyboard(vid) or _fail(KeyError("Chưa có kịch bản"), 404)
    if not 0 <= idx < len(sb["scenes"]):
        _fail(IndexError("Không có cảnh này"), 404)
    sc = sb["scenes"][idx]
    audio, img = jobs.scene_files(vid, idx)
    stale_reading = False
    # the director's sets were made for this episode: a few words changed in one scene keep them (its key is the
    # scenes' words). 2026-12-18: 8 lines fixed in #129 sent the director over all 270 scenes again, 27 minutes
    staged = bool(sb.get("sets_key")) and sb.get("sets_key") == sets.key(sb)
    if "narration" in body and body["narration"] != sc["narration"]:
        sc["narration"] = body["narration"]  # subtitle text only: the audio is still valid
        if "spoken" not in body:  # caller has no separate reading, so the voice follows the subtitle
            body = {**body, "spoken": body["narration"]}
        elif body["spoken"] == sc.get("spoken"):
            stale_reading = True  # the UI warns: the voice will still read the old wording
    if "spoken" in body and body["spoken"] != sc.get("spoken"):
        sc["spoken"] = body["spoken"]
        audio.unlink(missing_ok=True)
    if body.get("regen_image") or ("image_prompt" in body and body["image_prompt"] != sc["image_prompt"]):
        sc["image_prompt"] = body.get("image_prompt", sc["image_prompt"])
        img.unlink(missing_ok=True)
        jobs.alt_file(vid, idx).unlink(missing_ok=True)   # its second camera position showed the old picture's moment
        sc.pop("alt_prompt", None)
        jobs.clip_file(vid, idx).unlink(missing_ok=True)
    if "video_prompt" in body and body["video_prompt"] != sc.get("video_prompt", ""):
        sc["video_prompt"] = body["video_prompt"]
        jobs.clip_file(vid, idx).unlink(missing_ok=True)
    if body.get("motion"):
        sc["motion"] = body["motion"]
    # how the lines are read: a new feeling or pace is a new reading, so the scene's voice is made again
    reread = False
    if body.get("delivery") is not None and body["delivery"] in script.DELIVERIES and body["delivery"] != (sc.get("delivery") or ""):
        sc["delivery"], reread = body["delivery"], True
    feels = body.get("speech")
    if isinstance(feels, list) and isinstance(sc.get("speech"), list):
        for line, feel in zip(sc["speech"], feels):
            if feel in script.DELIVERIES and feel != (line.get("delivery") or ""):
                line["delivery"], reread = feel, True
    if body.get("pace") in ("slow", "normal", "fast") and body["pace"] != (sc.get("pace") or "normal"):
        sc["pace"], reread = body["pace"], True
    if reread:
        audio.unlink(missing_ok=True)
    if staged:
        sb["sets_key"] = sets.key(sb)
    jobs.save_storyboard(vid, sb)
    return {"ok": True, "stale_reading": stale_reading}


def _save_picture(upload: UploadFile, dest: Path, fit: tuple[int, int] | None = None) -> None:
    """Store an uploaded picture as PNG (any common format in), optionally cropped to an exact size."""
    from PIL import Image, ImageOps

    try:
        img = ImageOps.exif_transpose(Image.open(upload.file)).convert("RGB")  # phone photos carry their rotation in EXIF
    except Exception:
        _fail(ValueError(f"'{upload.filename}' không phải file ảnh đọc được."))
    img = ImageOps.fit(img, fit, Image.LANCZOS) if fit else img
    if not fit:
        img.thumbnail((1568, 1568))  # plenty for a vision model, and keeps requests small
    dest.parent.mkdir(parents=True, exist_ok=True)
    img.save(dest, "PNG")


@app.post("/api/videos/{vid}/feedback")
def script_feedback(vid: int, feedback: str = Form(""), files: list[UploadFile] = File(default=[])):
    """Send the script back to the AI writer with the owner's comments and optional pictures."""
    v = _video(vid)
    if v["status"] != "script_review":
        _fail(ValueError("Chỉ gửi góp ý được khi kịch bản đang chờ duyệt."))
    if not feedback.strip() and not files:
        _fail(ValueError("Hãy viết góp ý hoặc đính kèm ít nhất một ảnh."))
    if not script.has_key():
        _fail(ValueError("Chưa cấu hình AI viết kịch bản nên chưa nhờ viết lại được. Chọn cách dùng AI ở trang Cài đặt, hoặc sửa tay các cảnh."))
    folder = jobs.project_dir(vid) / "feedback"
    shutil.rmtree(folder, ignore_errors=True)
    for i, f in enumerate(files[:6]):
        _save_picture(f, folder / f"{i:02d}.png")
    db.update_video(vid, meta={**v["meta"], "feedback": feedback.strip(), "script_approved": False})
    jobs.enqueue(vid)
    return {"ok": True}


@app.post("/api/videos/{vid}/refs")
def add_refs(vid: int, files: list[UploadFile] = File(...)):
    """Reference pictures: the AI describes their look and every generated image follows it."""
    _idle(_video(vid), "thêm ảnh tham khảo")
    folder = jobs.project_dir(vid) / "refs"
    start = len(jobs.ref_images(vid))
    for i, f in enumerate(files[: max(0, 6 - start)]):
        _save_picture(f, folder / f"{int(time.time())}_{start + i:02d}.png")
    _refs_changed(vid)
    return {"refs": [p.name for p in jobs.ref_images(vid)]}


@app.delete("/api/videos/{vid}/refs/{name}")
def delete_ref(vid: int, name: str):
    _idle(_video(vid), "xoá ảnh tham khảo")
    target = next((p for p in jobs.ref_images(vid) if p.name == name), None)
    if target:
        target.unlink()
        _refs_changed(vid)
    return {"refs": [p.name for p in jobs.ref_images(vid)]}


def _refs_changed(vid: int) -> None:
    sb = jobs.load_storyboard(vid)
    if sb and sb.pop("ref_style", None) is not None:  # described again from the new set on the next run
        jobs.save_storyboard(vid, sb)


@app.post("/api/videos/{vid}/scenes/{idx}/image")
def upload_scene_image(vid: int, idx: int, file: UploadFile):
    """Use the owner's own picture for a scene instead of a generated one."""
    v = _video(vid)
    sb = jobs.load_storyboard(vid) or _fail(KeyError("Chưa có kịch bản"), 404)
    if not 0 <= idx < len(sb["scenes"]):
        _fail(IndexError("Không có cảnh này"), 404)
    if v["status"] not in ("review", "refs", "error", "cancelled"):
        _fail(ValueError("Chỉ đổi ảnh được khi video đang chờ ảnh tham khảo, chờ duyệt, hoặc đã dừng."))
    ch = db.get_channel(v["channel_id"])
    jobs.keep_version(jobs.scene_files(vid, idx)[1], "thay-bang-anh-tai-len")
    _save_picture(file, jobs.scene_files(vid, idx)[1], images.size_for(ch["config"]["format"] if ch else "long"))
    jobs.clip_file(vid, idx).unlink(missing_ok=True)
    db.update_video(vid)
    return {"ok": True}


@app.get("/api/videos/{vid}/review")
def api_review(vid: int):
    """Every scene of the video for the owner's review page: drawn or not (and when), the owner's notes."""
    from . import review

    v = _video(vid)
    return {"id": vid, "topic": v.get("topic") or "", "status": v.get("status"), "step": v.get("step") or "", "scenes": review.scenes(vid),
            "site": review.site(vid)}


# --- the review of a step's work, scene by scene (scenereview.py, static/scenes.js) -----------------------------------
@app.get("/review/{vid}")
def review_page(vid: int, step: str = "final"):
    """/review/<video>?step=voice|images|clips|sound|final: the app's page for that review (a link for a stop's
    notification or another page)."""
    from fastapi.responses import RedirectResponse
    from . import scenereview

    st = scenereview.step_of(step)
    return RedirectResponse(f"/#/review/{vid}?step={st if st in scenereview.STEPS else 'final'}", status_code=307)


@app.get("/api/videos/{vid}/scenes")
def api_scenes(vid: int, step: str = "final"):
    """Every scene for the review of one step: its words, its voice / picture / clip / sound (and the version before),
    what the AI checks said, the owner's marks; the stop waiting for it (scenereview.build)."""
    from . import scenereview

    _video(vid)
    try:
        return scenereview.build(vid, step)
    except ValueError as e:
        _fail(e)


@app.post("/api/videos/{vid}/scenes/mark")
def api_scene_mark(vid: int, body: dict):
    """{"step", "i", "what": "image"|"clip"|"voice"|"sound" (or a list), "note", "off"}: the owner marks a scene to be
    made again (off: unmarked). A clip marked while the clip step runs is made again at once (jobs.flag_clip)."""
    from . import scenereview

    _video(vid)
    step = scenereview.step_of(str(body.get("step") or ""))
    try:
        i = int(body.get("i", -1))
        marks = scenereview.mark(vid, step, i, body.get("what"), str(body.get("note") or ""), bool(body.get("off")),
                                 learn=bool(body.get("learn")))
    except (ValueError, IndexError, TypeError) as e:
        _fail(e if not isinstance(e, TypeError) else ValueError("Thiếu số cảnh."))
    now = False
    mk = marks.get(str(i)) or {}
    if "clip" in (mk.get("what") or []) or (body.get("off") and step in ("clips", "final")):
        now = jobs.flag_clip(vid, i, " ".join(str(body.get("note") or "").split())[:300], bool(body.get("off")))
    if not body.get("off"):
        what = ", ".join(scenereview.WHAT.get(w, w) for w in mk.get("what") or [])
        db.log(vid, f"Bạn đánh dấu cảnh {i + 1}: {what}" + (f" ({mk.get('note')})" if mk.get("note") else "") + (": làm lại ngay." if now else "."))
    return {"ok": True, "marks": marks, "now": now}


@app.post("/api/videos/{vid}/scenes/approve")
def api_scenes_approve(vid: int, body: dict):
    """{"step"}: the owner approves the step's work. A stop open for it goes on, its marked scenes made again first
    (gates.py); the final review sends the marks to /fix ({"replace": true|false} as there) and the video is made again."""
    from . import scenereview

    v = _video(vid)
    step = scenereview.step_of(str(body.get("step") or ""))
    if step == "final":
        marks = scenereview.redo(vid, "final")
        if not marks:
            return {"ok": True, "fixed": 0}
        items = [{"i": i, "what": mk.get("what") or [], "note": mk.get("note") or ""} for i, mk in sorted(marks.items())]
        got = video_fix(vid, {"items": items, "replace": bool(body.get("replace", True))})
        scenereview.taken(vid, "final")
        return {"ok": True, "fixed": got.get("scenes", 0)}
    try:
        got = scenereview.approve(vid, step)
    except LookupError as e:
        raise HTTPException(409, str(e)) from None
    except ValueError as e:
        _fail(e)
    db.log(vid, f"Bạn duyệt {scenereview.STEPS[step].lower()}" + (f" với {got['notes']} cảnh cần làm lại." if got["notes"] else "."))
    # at a step's stop (app/steps.py) approving only marks the review: the panel then asks for the next step's machine
    if got["resume"] and v["status"] == "gate" and vid not in jobs.busy():
        jobs.enqueue(vid)
    return {"ok": True, **got}


# --- the swipe review ("Duyệt nhanh", deck.py, static/deck.js): every item waiting for the owner, one card at a time ---
def _deck_mark(vid: int):
    """A card's flag as the scene page's own mark (the same route: its log line, a clip flagged in the clip step made
    again at once)."""
    def mark(step: str, i: int, what: str, note: str, off: bool, learn: bool) -> None:
        api_scene_mark(vid, {"step": step, "i": i, "what": what, "note": note, "off": off, "learn": learn})
    return mark


@app.get("/api/videos/{vid}/deck")
def api_deck(vid: int):
    from . import deck

    _video(vid)
    return deck.build(vid)


@app.post("/api/videos/{vid}/deck/decide")
def api_deck_decide(vid: int, body: dict, request: Request):
    """{"key", "d": "ok"|"loi", "chips", "who", "pins": [{x, y}], "note", "t", "t2", "learn"}: the owner's decision on a
    card (409 when its file was made again meanwhile: the page reloads and shows the new version)."""
    from . import deck

    _video(vid)
    u = getattr(request.state, "user", None) or {}
    try:
        rec = deck.decide(vid, str(body.get("key") or ""), body, _deck_mark(vid), by=str(u.get("email") or ""))
    except LookupError as e:
        raise HTTPException(409, str(e)) from None
    except ValueError as e:
        _fail(e)
    if rec["src"] != "app":   # (an app card's flag is logged by the scene mark)
        db.log(vid, f"Duyệt nhanh: {rec['slot'].split(':', 1)[-1]} " + ("đã duyệt." if rec["d"] == "ok" else f"có lỗi ({rec.get('summary', '')})."))
    return {"ok": True, "rec": rec}


@app.post("/api/videos/{vid}/deck/undo")
def api_deck_undo(vid: int):
    from . import deck

    _video(vid)
    got = deck.undo(vid, _deck_mark(vid))
    return {"ok": True, "key": (got or {}).get("key"), "slot": (got or {}).get("slot")}


@app.post("/api/videos/{vid}/deck/send")
def api_deck_send(vid: int):
    """"Gửi bước này": every card of the app's open stop decided, the stop is answered as from the scene page (its
    flags are the stop's notes; the video goes on, or is queued again if it waited there)."""
    from . import deck

    _video(vid)
    s = deck.build(vid).get("send")
    if not s:
        _fail(ValueError("Không có bước nào của app đang chờ duyệt."))
    if s["left"]:
        _fail(ValueError(f"Còn {s['left']} mục chưa duyệt trong bước này."))
    return api_scenes_approve(vid, {"step": s["step"]})


@app.post("/api/videos/{vid}/deck/flow")
def api_deck_flow(vid: int, body: dict):
    """{"dir"}: the Flow episode folder whose H3 redos and Flow clips this video's swipe review shows ("" = none)."""
    from . import deck

    _video(vid)
    try:
        return {"ok": True, "dir": deck.set_flow_dir(vid, str(body.get("dir") or ""))}
    except ValueError as e:
        _fail(e)


@app.get("/api/videos/{vid}/deck/file")
def api_deck_file(vid: int, path: str, w: int = 0):
    """A card's picture or clip (w: a small WebP of it), only inside this video's project, Flow and cast folders."""
    from . import deck

    _video(vid)
    try:
        if w:
            return FileResponse(deck.thumb_of(vid, path, w), media_type="image/webp", headers={"Cache-Control": "private, max-age=604800"})
        return FileResponse(deck.file_of(vid, path), headers={"Cache-Control": "no-store"})
    except (ValueError, FileNotFoundError):
        raise HTTPException(404) from None


@app.get("/api/picbatch")
def api_picbatch():
    """The picture batch (picbatch.py): its videos, which have arrived with their script, which are drawn."""
    from . import picbatch

    return picbatch.view()


@app.post("/api/picbatch")
def api_picbatch_create(body: dict):
    """{"videos": [...], "machine": "rent" | "local" | "peer:<name>", "steps": ["images", "voice", "sfx", "sound",
    "render"]}: these videos run the chosen steps together, the GPU ones on that machine taken once (picbatch.py)."""
    from . import picbatch

    try:
        return picbatch.create([int(x) for x in body.get("videos") or []], str(body.get("machine") or "rent"),
                               [str(x) for x in body.get("steps") or ["images"]])
    except ValueError as e:
        _fail(e)


@app.delete("/api/picbatch")
def api_picbatch_cancel():
    from . import picbatch

    return picbatch.cancel()


@app.post("/api/videos/{vid}/pictures_only")
def api_pictures_only(vid: int):
    """Run the video only to draw its missing pictures, on this machine and the machines lent to it: no GPU rented, the
    voices left for later, stopped at the pictures' stop (jobs.pictures_only)."""
    v = _video(vid)
    if v["status"] == "running":
        _fail(ValueError("Video đang chạy: tạm dừng trước rồi chọn chỉ vẽ ảnh."))
    if v["status"] in ("published", "scheduled", "uploading"):
        _fail(ValueError("Video đã xong, không vẽ lại ở đây."))
    db.update_video(vid, status="queued", error="", meta={**(v.get("meta") or {}), "pictures_only": True})
    db.log(vid, "Chỉ vẽ ảnh: vẽ trên máy này và máy mượn, không thuê GPU, xong ảnh thì dừng.")
    return {"ok": True}


@app.get("/api/videos/{vid}/scenes/{idx}/versions")
def api_scene_versions(vid: int, idx: int):
    """Every version of a scene's picture kept so far, the one in use first (review.versions)."""
    from . import review

    _video(vid)
    return {"versions": review.versions(vid, idx)}


@app.post("/api/videos/{vid}/scenes/{idx}/versions")
async def api_scene_version_choose(vid: int, idx: int, request: Request):
    """The owner picks an older version of a scene's picture: it is put back in use, the one it replaces kept."""
    from . import review

    v = _video(vid)
    body = await request.json()
    try:
        got = review.choose(vid, idx, str(body.get("name") or ""), running=v["status"] == "running")
    except (ValueError, IndexError) as e:
        _fail(e)
    db.log(vid, f"Cảnh {idx + 1}: bạn chọn lại phiên bản ảnh {got['label']}.")
    db.update_video(vid)
    return {"ok": True, **got}


@app.get("/api/videos/{vid}/board")
def api_board(vid: int):
    """The storyboard as a board of panels, before anything is drawn (review.board)."""
    from . import review

    _video(vid)
    return review.board(vid)


@app.post("/api/videos/{vid}/board")
async def api_board_answer(vid: int, request: Request):
    """The owner's answer to the storyboard: "go" - approved, with the notes written on the board (the director stages
    those scenes again and shows the board once more), or approved as it is."""
    from . import review

    v = _video(vid)
    body = await request.json()
    notes = review.board_notes(vid)
    g = (v.get("meta") or {}).get("gate") or {}
    if g.get("step") not in ("board", "previz"):
        _fail(ValueError("Video này không đang chờ duyệt kịch bản."))
    try:
        got = gates.answer(vid, "go", notes, g["step"], float(body["opened"]) if body.get("opened") is not None else None)
    except LookupError as e:
        raise HTTPException(409, str(e)) from None
    except ValueError as e:
        _fail(e)
    db.log(vid, f"Bạn gửi {len(notes)} góp ý cho kịch bản: đạo diễn dàn lại rồi mời bạn xem lại." if notes
           else "Bạn duyệt bản dựng thử: bắt đầu vẽ các cảnh." if g["step"] == "previz" else "Bạn duyệt kịch bản hình ảnh: tới bước vẽ nhân vật, địa điểm, đồ vật.")
    if got["resume"] and v["status"] == "gate" and vid not in jobs.busy():
        jobs.enqueue(vid)
    return {"ok": True, "notes": len(notes), **got}


@app.get("/api/videos/{vid}/scenes/{idx}/review")
def api_scene_review(vid: int, idx: int):
    from . import review

    _video(vid)
    return review.get(vid, idx)


@app.post("/api/videos/{vid}/scenes/{idx}/review")
async def api_scene_review_save(vid: int, idx: int, request: Request):
    """The owner's comment and marks on a scene's picture (and the marked picture, as a PNG data URL)."""
    from . import review

    _video(vid)
    body = await request.json()
    try:
        return review.save(vid, idx, body.get("comment") or "", body.get("shapes") or [], body.get("png") or "",
                           "sketch" if body.get("of") == "sketch" else "picture")
    except IndexError as e:
        _fail(e, 404)


@app.delete("/api/videos/{vid}/scenes/{idx}")
def delete_scene(vid: int, idx: int):
    """Only while the script is under review: later, scene numbers are tied to audio and image files."""
    v = _video(vid)
    sb = jobs.load_storyboard(vid) or _fail(KeyError("Chưa có kịch bản"), 404)
    if v["status"] != "script_review":
        _fail(ValueError("Chỉ xoá được cảnh khi đang duyệt kịch bản."))
    if not 0 <= idx < len(sb["scenes"]) or len(sb["scenes"]) < 2:
        _fail(IndexError("Không xoá được cảnh này."))
    n = len(sb["scenes"])
    del sb["scenes"][idx]
    jobs.save_storyboard(vid, sb)
    # Files are named by scene number: drop this scene's files and shift every later scene down by one.
    for i in range(idx, n):
        for cur in (*jobs.scene_files(vid, i), jobs.clip_file(vid, i)):
            cur.unlink(missing_ok=True)
            nxt = cur.with_name(f"{i + 1:03d}{cur.suffix}")
            if i + 1 < n and nxt.exists():
                nxt.replace(cur)
    return {"ok": True}


@app.post("/api/videos/{vid}/metadata/redo")
def redo_metadata(vid: int):
    """The AI writes title, description and keywords again from the finished script."""
    v = _video(vid)
    _idle(v, "viết lại tiêu đề")
    sb = jobs.load_storyboard(vid) or _fail(KeyError("Chưa có kịch bản"), 404)
    ch = db.get_channel(v["channel_id"]) or _fail(ValueError("Kênh của video này đã bị xoá."))
    try:
        with llm.channel(ch["config"]):
            if sb.get("vietsub"):  # a subtitle video has no script: write from the translated subtitles
                subs = jobs.project_dir(vid) / "subs_vi.json"
                pack = vietsub.write_meta(json.loads(subs.read_text(encoding="utf-8")) if subs.exists() else [], v["meta"].get("source") or {}, ch)
                bo = vietsub.series_name(ch["config"], v["meta"].get("source") or {})
                new = {"title": vietsub.tagged(ch["config"], pack.get("title", ""), bo),
                       "title_options": [vietsub.tagged(ch["config"], t, bo) for t in pack.get("title_options") or []],
                       "description": str(pack.get("summary") or ""), "tags": pack.get("tags") or [], "hashtags": pack.get("hashtags") or []}
                src = v["meta"].get("source") or {}
                new["description"] += f"\n\n{vietsub.credit(src, ch['config'].get('credit_text') or '', pack.get('source_label') or '')}\n{pack.get('original_label') or 'Video gốc'}: {src.get('title', '')}\n{src.get('url', '')}\n\n{pack.get('rights_note') or ''}".rstrip()
            else:
                new = script.remake_meta(ch, sb)
                if script.title_style(ch["config"]) in script.NUMBERED:  # keep "Tập 12: ..." on the new title
                    tmp = {"title": new["title"], "title_options": new["title_options"]}
                    jobs.number_titles(ch, vid, v, tmp)
                    new.update(tmp)
    except Exception as e:
        _fail(e)
    sb.update(title=new["title"], title_options=new["title_options"], description=new["description"], tags=new["tags"], hashtags=new["hashtags"])
    jobs.save_storyboard(vid, sb)
    line = " ".join("#" + h.replace(" ", "") for h in new["hashtags"])
    meta = {**v["meta"], "description": new["description"] + (f"\n\n{line}" if line else ""), "tags": new["tags"]}
    db.update_video(vid, title=new["title"], meta=meta)
    return {"ok": True}


@app.post("/api/videos/{vid}/metadata/youtube")
def push_metadata(vid: int):
    """Send the current title, description (with chapters) and tags to the video that is already on YouTube."""
    v = _video(vid)
    if not v["youtube_id"]:
        _fail(ValueError("Video này chưa được đăng lên YouTube."))
    try:
        youtube.update_text(v["channel_id"], v["youtube_id"], v["title"], jobs.full_description(v["meta"]), v["meta"].get("tags") or [])
    except Exception as e:
        _fail(ValueError(f"YouTube chưa nhận thay đổi: {youtube._reason(e)}"))
    return {"ok": True}


@app.post("/api/videos/{vid}/thumbnail/pick")
def pick_thumbnail(vid: int, body: dict):
    """One of the three thumbnails (thumb_ab_N.jpg) becomes the video's thumbnail - sent to YouTube at once when the
    video is already there."""
    v = _video(vid)
    n = int(body.get("n") or 0)
    proj = jobs.project_dir(vid)
    src = proj / f"thumb_ab_{n}.jpg"
    if n not in (1, 2, 3) or not src.exists():
        _fail(ValueError("Không có phương án thumbnail này."))
    shutil.copyfile(src, proj / "thumbnail.jpg")
    sb = jobs.load_storyboard(vid)
    if sb and sb.get("thumb_set"):
        sb["thumb_main"] = n
        jobs.save_storyboard(vid, sb)
    sent = False
    if v["youtube_id"]:
        try:
            youtube.set_thumbnail(v["channel_id"], v["youtube_id"], proj / "thumbnail.jpg")
            sent = True
        except Exception as e:
            _fail(ValueError(f"Đã đổi thumbnail trong app nhưng YouTube chưa nhận: {youtube._reason(e)}"))
    db.log(vid, f"Đổi thumbnail chính sang phương án {n}" + (" và gửi lên YouTube." if sent else "."))
    db.update_video(vid)
    return {"ok": True, "sent": sent}


@app.post("/api/videos/{vid}/thumbnail/variants")
def thumbnail_variants(vid: int):
    """Three new thumbnails of different kinds for a finished (or published) video, made in the background on this
    machine; the current thumbnail stays until one is picked."""
    v = _video(vid)
    sb = jobs.load_storyboard(vid)
    if not sb or v["status"] in ("queued", "running", "uploading"):
        _fail(ValueError("Video đang làm hoặc chưa có kịch bản: làm thumbnail sau khi video xong."))
    ch = db.get_channel(v["channel_id"])
    proj = jobs.project_dir(vid)

    def work(log):
        from .setup import comfy

        cfg = ch["config"]
        backend = cfg.get("image_provider") or config.get("image_backend")
        if backend == "comfyui" or cfg.get("face_provider") == "comfyui":
            comfy.ensure_running(log)
        keep = proj / "thumbnail.jpg"
        held = proj / "thumbnail.keep.jpg"
        if keep.exists():
            shutil.copyfile(keep, held)   # the thumbnail in use stays the video's until one of the new ones is picked
        try:
            ok = jobs.make_thumbnail_set(ch, sb, proj, backend, log)
        finally:
            if held.exists():
                held.replace(keep)
        if not ok:
            raise RuntimeError("Chưa làm được 3 phương án thumbnail.")
        jobs.save_storyboard(vid, sb)
        db.log(vid, "Đã làm 3 phương án thumbnail mới: chọn một trên portal để dùng (video đã đăng thì gửi lên YouTube luôn).")
        db.update_video(vid)

    return tasks.start(f"thumbs_{vid}", f"Làm 3 phương án thumbnail - video {vid}", work)


@app.get("/api/videos/{vid}/pin")
def video_pin_get(vid: int):
    """The video's PIN, for the portal (it shows it only to the people allowed to see this video)."""
    if not db.get_video(vid):
        _fail(KeyError("Không có video này"), 404)
    return {"pin": video_pin(vid), "on": bool(config.get("video_pin"))}


@app.post("/api/videos/{vid}/unlock")
def video_unlock(vid: int, body: dict):
    """The PIN typed on this machine's page: right, and this browser may open the video for PIN_HOURS hours."""
    import hmac

    if not db.get_video(vid):
        _fail(KeyError("Không có video này"), 404)
    time.sleep(0.6)  # trying every number by hand stays slow
    if not hmac.compare_digest("".join(str(body.get("pin") or "").split()), video_pin(vid)):
        _fail(ValueError("Mã PIN không đúng."), 403)
    exp = int(time.time()) + PIN_HOURS * 3600
    r = JSONResponse({"ok": True})
    r.set_cookie(f"vfp{vid}", f"{exp}.{_pin_mark(vid, video_pin(vid), exp)}", max_age=PIN_HOURS * 3600, httponly=True, samesite="strict")
    return r


@app.post("/api/videos/{vid}/go_public")
def video_go_public(vid: int, body: dict):
    """A video waiting for its scheduled time (and the Short cut from it) made public on YouTube now."""
    v = db.get_video(vid)
    if not v or not v.get("youtube_id"):
        _fail(KeyError("Video này chưa lên YouTube."), 404)
    done, errs = [], []
    for yid in [v["youtube_id"], (v.get("meta") or {}).get("teaser_id")]:
        if not yid:
            continue
        try:
            from .pipeline import youtube

            youtube.go_public(v["channel_id"], yid)
            done.append(yid)
        except Exception as e:  # noqa: BLE001
            errs.append(f"{yid}: {str(e)[:200]}")
    if v["youtube_id"] in done:
        db.update_video(vid, status="published", publish_at=None)
        db.log(vid, "Đã công khai ngay trên YouTube" + (" (cả Short)" if len(done) > 1 else "") + ".")
        if len(done) > 1:
            try:
                jobs.teaser_comment(vid, log=lambda m: db.log(vid, m))
            except Exception:  # noqa: BLE001 - a nicety
                pass
    if errs and not done:
        _fail(RuntimeError("; ".join(errs)))
    return {"ok": True, "public": done, "errors": errs}


@app.get("/api/videos/{vid}/manual")
def video_manual(vid: int):
    """What the owner needs to put a finished video up by hand in YouTube Studio (when YouTube took no more uploads
    from the app today): the exact title, description and tags the app would send, and where the files are."""
    v = db.get_video(vid)
    if not v:
        _fail(KeyError("Không có video này"), 404)
    proj = config.PROJECTS / str(vid)
    ch = db.get_channel(v["channel_id"]) or {}
    return {
        "id": vid, "title": v["title"], "description": jobs.full_description(v["meta"]), "tags": v["meta"].get("tags") or [],
        "video": str(proj / "final.mp4"), "thumb": str(proj / "thumbnail.jpg"), "folder": str(proj),
        "has_video": (proj / "final.mp4").exists(), "has_thumb": (proj / "thumbnail.jpg").exists(),
        "status": v["status"], "youtube_id": v.get("youtube_id") or "", "error": v.get("error") or "",
        "channel": ch.get("name") or "", "yt_channel": (ch.get("config") or {}).get("yt_title") or "",
        # the choices the app's own upload makes (youtube.upload), to pick the same by hand in YouTube Studio
        "studio": {
            "ai": True, "kids": bool((ch.get("config") or {}).get("made_for_kids")),
            "category": str((ch.get("config") or {}).get("category_id") or "27"), "language": (ch.get("config") or {}).get("language") or "",
            "privacy": (ch.get("config") or {}).get("privacy", "private"), "publish_time": (ch.get("config") or {}).get("publish_time") or "",
            "playlist": v["meta"].get("pillar") or "",
            "srt": not (ch.get("config") or {}).get("subtitle_enabled", True) and (proj / "subs.srt").exists(),
        },
    }


@app.post("/api/videos/{vid}/manual_done")
def video_manual_done(vid: int, body: dict):
    """The owner put the video up by hand: the app takes its YouTube link as the video's own, stops trying to upload it
    again, and from then on treats it as published (stats, comments, the Short cut by hand)."""
    v = db.get_video(vid)
    if not v:
        _fail(KeyError("Không có video này"), 404)
    m = re.search(r"(?:youtu\.be/|v=|shorts/|video/|^)([A-Za-z0-9_-]{11})(?:[?&/#]|$)", str(body.get("url") or "").strip())
    if not m:
        _fail(ValueError("Không đọc được link YouTube. Dán link dạng https://youtu.be/XXXXXXXXXXX hoặc link trong YouTube Studio."))
    yid = m.group(1)
    meta = dict(v["meta"])
    for k in ("upload_retry_at", "upload_retries", "was"):
        meta.pop(k, None)
    meta.update(published_at=time.time(), manual_upload=True)
    db.update_video(vid, status="published", youtube_id=yid, error="", progress=1.0, meta=meta)
    db.log(vid, f"Đã đăng tay lên YouTube: https://youtu.be/{yid} (app không tự đăng lại video này nữa).")
    db.notify(vid, "published", f"Đã đăng (đăng tay) lên YouTube: {v['title']}")
    return {"ok": True, "youtube_id": yid}


@app.post("/api/videos/{vid}/teaser")
def make_teaser(vid: int, body: dict | None = None):
    """Cut the Short of a video that is on YouTube and has none (the step was cut short, or the channel had it off then).
    {"replace": true}: the Short it has is taken off YouTube for good (its views go with it) and a new one is cut."""
    v = _video(vid)
    if not v.get("youtube_id") or v["status"] not in ("published", "scheduled"):
        _fail(ValueError("Video chưa lên YouTube: Short được cắt khi video đã đăng."))
    old = (v.get("meta") or {}).get("teaser_id")
    if old and not (body or {}).get("replace"):
        _fail(ValueError("Video này đã có Short."))
    if not (jobs.project_dir(vid) / "final.mp4").exists():
        _fail(ValueError("Không còn file video trên máy để cắt Short."))

    def work(log):
        if old:
            youtube.delete(v["channel_id"], old)
            m = dict(db.get_video(vid)["meta"])
            m.pop("teaser_id", None)
            m.pop("teaser_comment_id", None)
            db.update_video(vid, meta=m)
            db.log(vid, f"Đã xoá Short cũ trên YouTube ({old}) để cắt lại từ bản mới.")
        jobs.post_teaser(vid, v["youtube_id"], v.get("publish_at") if v["status"] == "scheduled" else None)
        if not (db.get_video(vid) or {}).get("meta", {}).get("teaser_id"):
            raise RuntimeError("Chưa cắt được Short: xem nhật ký của video.")
        db.update_video(vid)

    return tasks.start(f"teaser_{vid}", f"Cắt Short - video {vid}", work)


@app.post("/api/videos/{vid}/teaser/comment")
def teaser_link_comment(vid: int):
    """Post the comment under the video's Short that leads to the full episode (once)."""
    v = _video(vid)
    if not (v.get("meta") or {}).get("teaser_id"):
        _fail(ValueError("Video này chưa có Short."))
    if (v.get("meta") or {}).get("teaser_comment_id"):
        return {"ok": True, "already": True}
    if not jobs.teaser_comment(vid, log=lambda m: db.log(vid, m)):
        _fail(ValueError("Chưa đăng được bình luận: xem nhật ký của video."))
    return {"ok": True}


@app.post("/api/videos/{vid}/thumbnail/youtube")
def push_thumbnail(vid: int):
    """Send the current thumbnail to the video that is already on YouTube."""
    v = _video(vid)
    thumb = jobs.project_dir(vid) / "thumbnail.jpg"
    if not v["youtube_id"]:
        _fail(ValueError("Video này chưa được đăng lên YouTube."))
    if not thumb.exists():
        _fail(ValueError("Chưa có thumbnail để gửi."))
    try:
        youtube.set_thumbnail(v["channel_id"], v["youtube_id"], thumb)
    except Exception as e:
        _fail(ValueError(f"YouTube chưa nhận ảnh bìa: {youtube._reason(e)}. " + ("(YouTube tạm hết hạn mức: thử lại sau, hạn mức mới có lúc 15:00 giờ Việt Nam.)" if youtube.quota_hit(e)
                                                                              else "(Kênh chưa xác minh số điện thoại thì không đặt được ảnh bìa tuỳ chỉnh.)")))
    return {"ok": True}


def _redo_sub_thumbnail(vid: int, v: dict, ch: dict, sb: dict, body: dict) -> dict:
    import random

    cfg, proj = ch["config"], jobs.project_dir(vid)
    src, bg = proj / "source.mp4", proj / "thumb_bg.png"
    try:
        if body.get("redesign"):  # new hook text from the translated subtitles
            subs = proj / "subs_vi.json"
            with llm.channel(cfg):
                pack = vietsub.write_meta(json.loads(subs.read_text(encoding="utf-8")) if subs.exists() else [], v["meta"].get("source") or {}, ch)
            sb["thumbnail_lines"], sb["thumbnail_highlight"] = pack.get("thumbnail_lines") or [], pack.get("thumbnail_highlight") or ""
        if body.get("redesign") or body.get("regen_bg") or not bg.exists():  # another moment of the video
            if not src.exists():
                _fail(ValueError("Video nguồn đã được dọn nên không lấy được khung hình khác."))
            w, h, dur = vietsub.probe(src)
            vietsub.frame(src, dur * random.uniform(0.08, 0.9), bg)
        if body.get("layout") in ("left", "right", "bottom", "top"):
            sb["thumb_layout"] = body["layout"]
        jobs.save_storyboard(vid, sb)
        w, h, _ = vietsub.probe(proj / "final.mp4") if (proj / "final.mp4").exists() else vietsub.probe(src)
        tcfg = vietsub.thumb_cfg(cfg)
        jobs.compose_thumb(sb if tcfg else {**sb, "thumbnail_lines": []}, {**(tcfg or cfg), "format": "short" if h > w else "long"}, bg, proj / "thumbnail.jpg")
    except HTTPException:
        raise
    except Exception as e:
        _fail(e)
    db.update_video(vid)
    return {"ok": True}


@app.post("/api/videos/{vid}/thumbnail")
def redo_thumbnail(vid: int, body: dict):
    v = _video(vid)
    _idle(v, "làm lại thumbnail")
    sb = jobs.load_storyboard(vid) or _fail(KeyError("Chưa có kịch bản"), 404)
    ch = db.get_channel(v["channel_id"]) or _fail(ValueError("Kênh của video này đã bị xoá."))
    cfg = ch["config"]
    proj = jobs.project_dir(vid)
    if "lines" in body:
        sb["thumbnail_lines"] = [ln for ln in body["lines"] if ln.strip()]
        sb["thumbnail_highlight"] = body.get("highlight", "")
    if body.get("prompt"):
        sb["thumbnail_prompt"] = body["prompt"]
    if sb.get("vietsub"):  # a subtitled video: the picture is a frame of the source, the text comes from its subtitles
        return _redo_sub_thumbnail(vid, v, ch, sb, body)
    if body.get("redesign"):  # the marketing team starts over: new hook text, new picture brief, new picture
        title = sb.get("title", "")
        try:
            with llm.channel(cfg):
                script.market(ch, sb)
        except Exception as e:
            _fail(e)
        if v["title"]:  # a video that already has its title keeps it; the new ideas stay available as options
            sb["title_options"] = list(dict.fromkeys([sb.get("title", "")] + sb.get("title_options", [])))[:7]
            sb["title"] = title
        body["regen_bg"] = True
    jobs.save_storyboard(vid, sb)
    bg = proj / "thumb_bg.png"
    try:
        if body.get("regen_bg") or not bg.exists():
            if config.get("image_backend") == "comfyui":
                comfy.ensure_running()
            with config.for_channel(cfg):  # the channel's own image model and quality
                jobs.make_thumb_bg(ch, sb, bg)
            if sb.get("thumb_design"):
                # the old picture's text box laid on the new picture covered a face: placed again on this one
                with llm.channel(cfg):
                    jobs.design_thumb(sb, cfg, bg, lambda m: db.log(vid, m))
                jobs.save_storyboard(vid, sb)
        if body.get("layout") in ("left", "right", "bottom", "top"):
            sb["thumb_layout"] = body["layout"]
            jobs.save_storyboard(vid, sb)
        jobs.compose_thumb(sb, cfg, bg, proj / "thumbnail.jpg")
    except Exception as e:
        _fail(e)
    db.update_video(vid)
    return {"ok": True}


@app.post("/api/videos/{vid}/keep_here")
def video_keep_here(vid: int):
    """A video this machine was only preparing for another one (handoff) is made here to the end instead: nothing is
    packed or sent; its clips go to a helper machine when this one has no clip model ("Dùng máy phụ")."""
    v = _video(vid)
    db.update_video(vid, meta={**v["meta"], "keep_here": True})
    db.log(vid, "Làm trọn trên máy này: không đóng gói giao máy khác.")
    return {"ok": True}


@app.post("/api/videos/{vid}/clone")
def video_clone(vid: int, body: dict):
    """Clone an explainer video into another language channel (e.g. ja -> de / fr): localizes narration, metadata,
    and graphic labels while reusing verified coordinates, numbers, and non-graphic background pictures."""
    _video(vid)
    target_cid = int((body or {}).get("channel_id") or 0)
    if not target_cid:
        _fail(ValueError("Cần chọn channel_id của kênh đích để nhân bản."))
    enqueue = bool((body or {}).get("enqueue", True))
    try:
        new_vid = jobs.clone_video_to_channel(vid, target_cid, enqueue=enqueue)
    except Exception as e:  # noqa: BLE001
        _fail(e)
    return {"ok": True, "video_id": new_vid}


@app.get("/api/videos/{vid}/clips")
def video_clips(vid: int):
    """The AI clips made so far (the page shows each one as it is done, to be flagged while the step still runs):
    open = the clip step is running, so a flag is made again at once on the same machine."""
    _video(vid)
    jobs._clip_watch[vid] = time.time()
    sb = jobs.load_storyboard(vid) or {"scenes": []}
    flags, taken = jobs.clip_flags(vid)
    out = []
    for i, sc in enumerate(sb["scenes"]):
        f = jobs.clip_file(vid, i)
        if f.exists() and (sc.get("video_prompt") or i in taken):
            out.append({"i": i, "narration": sc.get("narration", ""), "t": int(f.stat().st_mtime), "flag": flags.get(i), "remade": i in taken})
        elif i in taken:   # flagged and being made again now
            out.append({"i": i, "narration": sc.get("narration", ""), "t": 0, "flag": taken[i], "redo": True})
    cfg = (db.get_channel(_video(vid)["channel_id"]) or {}).get("config", {})
    return {"open": vid in jobs._clips_open, "clips": out,
            "wanted": min(sum(1 for sc in sb["scenes"] if sc.get("video_prompt")), int(cfg.get("ai_clips") or 0))}


@app.post("/api/videos/{vid}/gate")
def video_gate(vid: int, body: dict):
    """The owner's answer at a review stop (gates.py): {"action": "go" | "stop", "notes": {item id: text}}. Go: the
    notes are acted on and the video goes on by itself (a video already stopped there is queued again). Stop: the
    video stops at this step and the rented GPU is given back."""
    v = _video(vid)
    notes = {str(k): str(t) for k, t in (body.get("notes") or {}).items() if str(t or "").strip()}
    try:
        got = gates.answer(vid, str(body.get("action") or ""), notes, str(body.get("step") or ""),
                           float(body["opened"]) if body.get("opened") is not None else None)
    except LookupError as e:
        raise HTTPException(409, str(e)) from None
    except ValueError as e:
        _fail(e)
    step = gates.STEPS.get(got["step"], got["step"])
    if body.get("action") == "stop":
        db.log(vid, f"Bạn bấm Dừng ở bước duyệt {step}: video dừng, trả máy GPU.")
    else:
        db.log(vid, f"Bạn duyệt {step}" + (f" với {len(notes)} góp ý: app sửa rồi tự đi tiếp." if notes else ": đi tiếp."))
    if got["resume"] and v["status"] == "gate" and vid not in jobs.busy():
        jobs.enqueue(vid)   # (stopped but not yet marked "gate": the run's stop handler sees the answer and queues it)
    return {"ok": True, **got}


@app.get("/api/channels/{cid}/setfile/{path:path}")
def channel_set_file(cid: int, path: str):
    """A picture of the channel's character sets or place library (cast/<id>/...), for the review stops."""
    root = cast._dir(cid).resolve()
    f = (root / path).resolve()
    if root not in f.parents or not f.is_file() or f.suffix.lower() not in (".jpg", ".png"):
        raise HTTPException(404)
    return FileResponse(f, headers={"Cache-Control": "no-store"})


@app.post("/api/videos/{vid}/clip_flag")
def video_clip_flag(vid: int, body: dict):
    """{"i": scene, "note": "...", "off": false}: a clip flagged while the clip step runs is made again at once on the
    same machine (now: true); after that step the page keeps it for the finished video's review (now: false)."""
    _video(vid)
    i = int(body.get("i", -1))
    note = " ".join(str(body.get("note") or "").split())[:300]
    now = jobs.flag_clip(vid, i, note, bool(body.get("off")))
    if now and not body.get("off"):
        db.log(vid, f"Bạn đánh dấu clip cảnh {i + 1} lỗi" + (f" ({note})" if note else "") + ": sẽ làm lại ngay.")
    return {"ok": True, "now": now}


FIX_KINDS = ("clip", "image", "voice", "sound")


def _unlink_soon(f: Path, tries: int = 12) -> None:
    """Delete a file that a player may still be reading (Windows refuses while it is open): tried for a few seconds."""
    for k in range(tries):
        try:
            f.unlink(missing_ok=True)
            return
        except PermissionError:
            if k == tries - 1:
                raise ValueError(f"File {f.name} đang được mở (trình phát video trên trang?). Đóng video rồi bấm lại.") from None
            time.sleep(0.5)


def _sfx_found(vid: int) -> dict:
    try:
        return json.loads((jobs.project_dir(vid) / "sfx" / "found.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


@app.post("/api/videos/{vid}/fix")
def video_fix(vid: int, body: dict):
    """The owner watched the video and flagged scenes: {"items": [{"i": scene, "what": ["clip"|"image"|"voice"|"sound"],
    "note": "..."}], "replace": true}. Only those parts are made again (a flagged picture takes its clip with it; the
    note rewrites the picture / motion description first), then the video is rendered again; on YouTube the new
    render goes up as a new video and, with "replace", the old one is deleted once it is up (YouTube cannot swap
    the file of a video)."""
    v = _video(vid)
    _idle(v, "làm lại cảnh")
    if v["status"] not in ("review", "error", "cancelled", "published", "scheduled"):
        _fail(ValueError("Video này chưa dựng xong."))
    sb = jobs.load_storyboard(vid) or _fail(KeyError("Chưa có kịch bản"), 404)
    items = [it for it in (body.get("items") or []) if isinstance(it, dict)]
    picked: list[str] = []
    voice = sound = False
    found = _sfx_found(vid)
    for it in items:
        i = int(it.get("i", -1))
        what = {w for w in (it.get("what") or []) if w in FIX_KINDS}
        if not 0 <= i < len(sb["scenes"]) or not what:
            continue
        note = " ".join(str(it.get("note") or "").split())[:300]
        sc = sb["scenes"][i]
        audio, img = jobs.scene_files(vid, i)
        if "voice" in what:
            audio.unlink(missing_ok=True)
            sc.pop("paced", None)
            sc.pop("emoted", None)
            voice = True
        if "image" in what:
            jobs.keep_version(img, "chu-kenh-bao-sua")
            img.unlink(missing_ok=True)
            jobs.alt_file(vid, i).unlink(missing_ok=True)
            sc.pop("alt_prompt", None)
            jobs.clip_file(vid, i).unlink(missing_ok=True)   # the clip is made from the picture
        if "clip" in what:
            jobs.clip_file(vid, i).unlink(missing_ok=True)
            if note:
                sc["clip_fault"] = note
        if "sound" in what:   # the sound found for it set aside and forgotten: the sound editor looks again
            sfx = jobs.project_dir(vid) / "sfx" / f"{i:03d}.mp3"
            if sfx.exists():
                (sfx.parent / "_flagged").mkdir(exist_ok=True)
                sfx.replace(sfx.parent / "_flagged" / f"{i:03d}.{time.strftime('%m%d_%H%M%S')}.mp3")
            found.pop(str(i), None)
            if note:
                sc["sfx_fault"] = note
            sound = True
        if {"image", "clip"} & what:
            sc["owner_fix"] = {k: note for k in ("image", "clip") if k in what}
        picked.append(f"cảnh {i + 1} ({', '.join({'clip': 'clip', 'image': 'ảnh', 'voice': 'giọng', 'sound': 'tiếng động'}[w] for w in sorted(what))})")
    music = bool(body.get("music"))
    if not picked and not music:
        _fail(ValueError("Chưa đánh dấu cảnh nào."))
    jobs.save_storyboard(vid, sb)
    proj = jobs.project_dir(vid)
    if sound:
        (proj / "sfx" / "found.json").write_text(json.dumps(found, ensure_ascii=False), encoding="utf-8")
    if music:   # a new background track with the same pass (one rental for both)
        (proj / "music.mp3").unlink(missing_ok=True)
        picked.append("nhạc nền mới")
    for name in ("final.mp4", "final.key", *(("voice.wav", "mix.wav", "subs.ass", "subs.srt") if voice else ("mix.wav",) if sound else ())):
        _unlink_soon(proj / name)
    meta = dict(v["meta"])
    if meta.get("fb"):
        meta["fb_before"] = [*meta.get("fb_before", []), meta.pop("fb")][-5:]
    if v["youtube_id"]:
        meta["youtube_before"] = [*meta.get("youtube_before", []), v["youtube_id"]][-5:]
    meta["delete_old"] = bool(body.get("replace", True)) and bool(meta.get("youtube_before") or meta.get("fb_before"))
    meta["owner_fixes"] = [*meta.get("owner_fixes", []), {"at": time.time(), "items": items, "music": music}][-10:]
    if music:
        meta["music_n"] = int(meta.get("music_n", 0)) + 1
    db.update_video(vid, meta=meta)
    db.log(vid, "Làm lại theo đánh dấu của bạn: " + "; ".join(picked) + "."
           + (" Khi bản mới lên YouTube xong sẽ xoá bản cũ." if meta["delete_old"] else ""))
    jobs.enqueue(vid)
    return {"ok": True, "scenes": len(picked) - music}


@app.post("/api/videos/{vid}/short/cut")
def video_short_cut(vid: int):
    """Cut the Short again from the finished video (the AI picks its stretch anew), to be watched before publishing."""
    v = _video(vid)
    if v["status"] != "review" or not (jobs.project_dir(vid) / "final.mp4").exists():
        _fail(ValueError("Chỉ cắt lại Shorts khi video đã dựng xong và đang chờ duyệt."))
    threading.Thread(target=jobs._cut_short_safe, args=(vid,), daemon=True).start()
    return {"ok": True}


@app.post("/api/videos/{vid}/{action}")
def video_action(vid: int, action: str, body: dict | None = None):
    v = _video(vid)
    if action not in ("cancel", "later", "now"):
        if action == "retry" and v["status"] == "queued":
            return {"ok": True}  # already waiting
        _idle(v)
    if action == "retry" and v.get("stage") == "short" and v.get("youtube_id") and v["status"] == "error":
        threading.Thread(target=jobs.short_step, args=(vid,), daemon=True).start()   # the episode is up: only its Short again
    elif action == "retry":  # resumes: finished stages are kept
        if v["meta"].get("rendered"):   # "Dựng lại (áp dụng chỉnh sửa)": a render kept for the thumbnail's stop is made again
            db.update_video(vid, meta={k: x for k, x in v["meta"].items() if k != "rendered"})
        jobs.enqueue(vid)
    elif action in ("revoice", "revoice_replace"):
        # Read the whole video again (with the channel's voice settings as they are now) and render it again.
        # The script, the pictures, the music and the thumbnail are kept.
        sb = jobs.load_storyboard(vid)
        if not sb or v["status"] not in ("review", "error", "cancelled", "published", "scheduled"):
            _fail(ValueError("Video này chưa có kịch bản và ảnh để đọc lại giọng."))
        proj = jobs.project_dir(vid)
        for f in list((proj / "audio").glob("*")) if (proj / "audio").exists() else []:
            f.unlink(missing_ok=True)
        for name in ("voice.wav", "mix.wav", "final.mp4", "subs.ass", "subs.srt"):
            (proj / name).unlink(missing_ok=True)
        for sc in sb.get("scenes", []):  # what was done to the old recordings does not apply to the new ones
            sc.pop("paced", None)
            sc.pop("emoted", None)
        for k in ("voices", "voices_engine", "pace_guard"):  # the characters are cast again, the pace measured again
            sb.pop(k, None)
        jobs.save_storyboard(vid, sb)
        meta = dict(v["meta"])
        if meta.get("fb"):  # the old post stays on the Page; the new video is posted as a new one
            meta["fb_before"] = [*meta.get("fb_before", []), meta.pop("fb")][-5:]
        if v["youtube_id"]:  # YouTube cannot replace the file of a video: the next upload is a new video
            meta["youtube_before"] = [*meta.get("youtube_before", []), v["youtube_id"]][-5:]
        meta["revoiced"] = int(meta.get("revoiced", 0)) + 1
        # Asked once, here: whichever way the new render gets published (the button, or the channel's
        # auto-publish), the earlier copies are then kept or deleted as chosen.
        meta["delete_old"] = action == "revoice_replace" and bool(meta.get("youtube_before") or meta.get("fb_before"))
        db.update_video(vid, meta=meta)
        db.log(vid, "Đọc lại toàn bộ giọng theo thiết lập giọng hiện tại của kênh; kịch bản, ảnh, nhạc giữ nguyên." + (" Khi đăng bản mới xong sẽ xoá bản cũ." if meta["delete_old"] else ""))
        jobs.enqueue(vid)
    elif action in ("rebuild", "rebuild_replace"):
        # The whole picture side made again in the channel's look as it is now (style, close framing, a clip for every
        # scene, the badge): the script, the voices, the sound effects and the music are kept. Every scene is framed
        # again (reframe), then all pictures, clips and the thumbnail are drawn anew.
        sb = jobs.load_storyboard(vid)
        if not sb or v["status"] not in ("review", "error", "cancelled", "published", "scheduled"):
            _fail(ValueError("Video này chưa có kịch bản để dựng lại hình."))
        sb["_todo"] = ["reframe", "shots"]
        for k in ("visual_refs", "continuity_checked", "_prompts_before"):
            sb.pop(k, None)
        for sc in sb.get("scenes") or []:
            sc.pop("image_fault", None)
            sc.pop("owner_fix", None)
        jobs.save_storyboard(vid, sb)
        proj = jobs.project_dir(vid)
        for i in range(len(sb.get("scenes") or [])):
            for f in (*jobs.scene_files(vid, i)[1:], jobs.alt_file(vid, i), jobs.clip_file(vid, i)):
                f.unlink(missing_ok=True)
        # the sound mixed again too: a video whose music failed the first time gets its music now
        for name in ("final.mp4", "final.key", "thumbnail.jpg", "scenes_at.json", "mix.wav"):
            _unlink_soon(proj / name)
        meta = dict(v["meta"])
        if v["youtube_id"] and v["youtube_id"] not in (meta.get("youtube_before") or []):
            meta["youtube_before"] = [*meta.get("youtube_before", []), v["youtube_id"]][-5:]
        meta["delete_old"] = action == "rebuild_replace" and bool(meta.get("youtube_before"))
        meta.pop("teaser_cut", None)
        db.update_video(vid, meta=meta)
        db.log(vid, "Dựng lại toàn bộ hình theo phong cách hiện tại của kênh: giữ kịch bản, giọng, tiếng động và nhạc; khuôn lại "
                    "mọi cảnh, vẽ lại ảnh, làm clip, thumbnail rồi dựng lại" + (", xoá bản cũ trên YouTube sau khi bản mới lên." if meta["delete_old"] else "."))
        jobs.enqueue(vid)
    elif action in ("restyle", "restyle_replace"):
        # The pictures brought up to the period rules and the video made again, keeping the script, the voices, the music
        # and the sounds: the image prompts are corrected (each side's dress and arms, weapons, the land), real reference
        # pictures are looked up, the shot plan is checked, then only the pictures that changed or fail the check are
        # drawn again; the render picks up whatever the channel has on now (motion graphics, 2.5D, maps).
        sb = jobs.load_storyboard(vid)
        if not sb or v["status"] not in ("review", "error", "cancelled", "published", "scheduled"):
            _fail(ValueError("Video này chưa có kịch bản và ảnh để nâng cấp."))
        ch = db.get_channel(v["channel_id"])
        sb["_prompts_before"] = {str(i): sc.get("image_prompt", "") for i, sc in enumerate(sb.get("scenes") or [])}
        todo = ["period", "visref", "shots", "recheck"]
        if not any(sc.get("tension") for sc in sb.get("scenes") or []):
            todo.insert(3, "rhythm")   # a video from before the edit's rhythm gets it with its new pictures
        if (ch or {}).get("config", {}).get("history_marks") and not any(sc.get("mark") for sc in sb.get("scenes") or []):
            todo.insert(3, "marks")
        sb["_todo"] = todo
        sb.pop("visual_refs", None)
        sb.pop("continuity_checked", None)
        jobs.save_storyboard(vid, sb)
        proj = jobs.project_dir(vid)
        for name in ("final.mp4", "final.key"):
            (proj / name).unlink(missing_ok=True)
        meta = dict(v["meta"])
        if v["youtube_id"] and v["youtube_id"] not in (meta.get("youtube_before") or []):
            meta["youtube_before"] = [*meta.get("youtube_before", []), v["youtube_id"]][-5:]
        meta["delete_old"] = action == "restyle_replace" and bool(meta.get("youtube_before"))
        meta["restyled"] = int(meta.get("restyled", 0)) + 1
        db.update_video(vid, meta=meta)
        db.log(vid, "Nâng cấp hình ảnh: giữ kịch bản, giọng, nhạc và tiếng động; chỉnh mô tả ảnh theo thời đại, tra ảnh tham khảo thật, "
                    "duyệt góc máy, vẽ lại các cảnh cần thiết rồi dựng lại" + (", xoá bản cũ trên YouTube sau khi bản mới lên." if meta["delete_old"] else "."))
        jobs.enqueue(vid)
    elif action in ("remix", "remix_replace", "remix_new"):
        # The sound mixed again and the video put together again with the channel's settings as they are now (music
        # level, burned-in subtitles...): the script, voices, pictures and music track are kept. YouTube cannot replace
        # a video's file, so it goes up as a new video; "replace" deletes the earlier copy once the new one is up.
        if v["status"] not in ("review", "error", "cancelled", "published", "scheduled") or not jobs.load_storyboard(vid):
            _fail(ValueError("Video này chưa dựng xong lần nào."))
        proj = jobs.project_dir(vid)
        for name in ("mix.wav", "final.mp4", "final.key"):
            (proj / name).unlink(missing_ok=True)
        meta = dict(v["meta"])
        if v["youtube_id"] and v["youtube_id"] not in (meta.get("youtube_before") or []):
            meta["youtube_before"] = [*meta.get("youtube_before", []), v["youtube_id"]][-5:]
        meta["delete_old"] = action == "remix_replace" and bool(meta.get("youtube_before"))
        if action == "remix_new" and meta.get("teaser_id"):   # the old copies are gone already: a new Short is cut from the new video
            meta["teaser_before"] = [*meta.get("teaser_before", []), meta.pop("teaser_id")][-5:]
            meta.pop("teaser_comment_id", None)
        db.update_video(vid, meta=meta)
        db.log(vid, "Trộn lại tiếng và dựng lại theo thiết lập kênh hiện tại (mức nhạc, phụ đề); kịch bản, giọng, ảnh, nhạc giữ nguyên"
                    + (", xoá bản cũ trên YouTube sau khi bản mới lên." if meta["delete_old"] else "."))
        jobs.enqueue(vid)
    elif action in ("redraw", "redraw_replace"):
        # The pictures, the AI clips and the sound effects made again with the channel's settings as they are now (its
        # style, face keeping, what its picture checks learned, the sound makers this machine has), and the video put
        # together again: the script, the voices and the music track are kept. {"music_db": -2} also changes the music's
        # level for this video by that much. Like a remix it goes up as a new video, with a new Short.
        sb = jobs.load_storyboard(vid)
        if not sb or v["status"] not in ("review", "error", "cancelled", "published", "scheduled"):
            _fail(ValueError("Video này chưa có kịch bản và giọng đọc để vẽ lại."))
        proj = jobs.project_dir(vid)
        for sub in ("images", "motion", "sfx", "places", "sheets"):
            shutil.rmtree(proj / sub, ignore_errors=True)
        for name in ("mix.wav", "final.mp4", "final.key"):
            (proj / name).unlink(missing_ok=True)
        for sc in sb.get("scenes", []):   # a second picture the repairs asked for was for the old drawing
            sc.pop("alt_prompt", None)
        sb.pop("continuity_checked", None)
        jobs.save_storyboard(vid, sb)
        meta = dict(v["meta"])
        if v["youtube_id"] and v["youtube_id"] not in (meta.get("youtube_before") or []):
            meta["youtube_before"] = [*meta.get("youtube_before", []), v["youtube_id"]][-5:]
        meta["delete_old"] = action == "redraw_replace" and bool(meta.get("youtube_before"))
        if meta.get("teaser_id"):   # a new Short is cut from the new video
            meta["teaser_before"] = [*meta.get("teaser_before", []), meta.pop("teaser_id")][-5:]
            meta.pop("teaser_comment_id", None)
        change = float((body or {}).get("music_db") or 0)
        if change:
            ch = db.get_channel(v["channel_id"]) or {}
            base = float(meta["music_db"] if meta.get("music_db") is not None else ((ch.get("config") or {}).get("music_db") or 0))
            meta["music_db"] = max(-12.0, min(12.0, base + change))
        meta["redrawn"] = int(meta.get("redrawn", 0)) + 1
        db.update_video(vid, meta=meta)
        db.log(vid, "Vẽ lại ảnh, clip AI và làm lại tiếng động theo thiết lập kênh hiện tại; kịch bản, giọng và nhạc giữ nguyên"
                    + (f"; mức nhạc {meta['music_db']:+g} dB" if change else "") + (", xoá bản cũ trên YouTube sau khi bản mới lên." if meta["delete_old"] else "."))
        jobs.enqueue(vid)
    elif action in ("music_ok", "music_up", "music_down"):   # the owner heard the music (status "music")
        if v["status"] != "music":
            _fail(ValueError("Video không ở bước duyệt nhạc."))
        meta = dict(v["meta"])
        if action == "music_ok":
            meta["music_ok"] = True
            db.log(vid, "Nhạc đã được duyệt: dựng video.")
        else:
            ch = db.get_channel(v["channel_id"]) or {}
            base = float(meta["music_db"] if meta.get("music_db") is not None else ((ch.get("config") or {}).get("music_db") or 0))
            meta["music_db"] = max(-12.0, min(12.0, base + (2.0 if action == "music_up" else -2.0)))
            db.log(vid, f"Nhạc {'to' if action == 'music_up' else 'nhỏ'} hơn: {meta['music_db']:+g} dB. Trộn thử lại để nghe.")
        db.update_video(vid, meta=meta)
        jobs.enqueue(vid)
    elif action == "new_music":  # drop the generated track; a new one is made on the next render
        (jobs.project_dir(vid) / "music.mp3").unlink(missing_ok=True)
        db.update_video(vid, meta={**v["meta"], "music_n": int(v["meta"].get("music_n", 0)) + 1})
        jobs.enqueue(vid)
    elif action == "approve_script":   # a paused video (meta.later) stays paused once approved
        db.update_video(vid, meta={**v["meta"], "script_approved": True})
        jobs.enqueue(vid)
    elif action == "refs_done":  # the owner answered the reference-image question
        if v["status"] != "refs":
            _fail(ValueError("Video không ở bước chờ ảnh tham khảo."))
        db.update_video(vid, meta={**v["meta"], "refs_done": True})
        jobs.enqueue(vid)
    # Pause: the video is made only when the server has no other video for this machine (other channels go first);
    # "now" takes the pause off
    elif action in ("later", "now"):
        if v["status"] in ("running", "uploading"):
            _fail(ValueError("Video đang chạy. Chỉ tạm dừng được video chưa bắt đầu hoặc đang chờ duyệt."))
        db.update_video(vid, meta={**v["meta"], "later": action == "later"})
        jobs._wake.set()
    elif action == "rewrite":  # start over with a new script
        proj = jobs.project_dir(vid)
        shutil.rmtree(proj, ignore_errors=True)
        for left in sorted(proj.rglob("*"), reverse=True) if proj.exists() else []:  # Windows keeps files that are open (a playing video)
            try:
                left.unlink() if left.is_file() else left.rmdir()
            except OSError:
                pass
        if (proj / "storyboard.json").exists():
            _fail(RuntimeError("Không xoá được kịch bản cũ (file đang bị chương trình khác mở). Đóng cửa sổ video rồi thử lại."))
        db.update_video(vid, title="", meta={k: v["meta"][k] for k in ("episode", "source", "steps_auto") if k in v["meta"]})
        if steps.stepwise(v["meta"]):   # made again from its start: every step is asked again (its auto switch kept)
            steps.begin(vid, by="viết lại từ đầu")
        jobs.enqueue(vid)
    elif action == "cancel":
        jobs.cancel(vid)
    elif action in ("republish", "republish_replace"):
        # Upload this video again as a new one. "replace" also deletes the copies it was published as before,
        # once the new upload has succeeded.
        ch = db.get_channel(v["channel_id"])
        if not ch or not ch["yt_connected"]:
            _fail(ValueError("Kênh chưa kết nối YouTube."))
        if v["status"] not in ("review", "published", "scheduled") or not (jobs.project_dir(vid) / "final.mp4").exists():
            _fail(ValueError("Video chưa có bản dựng xong để đăng lại."))
        meta = dict(v["meta"])
        if v["status"] in ("published", "scheduled"):  # the copy that is up now becomes "the earlier one"
            if v["youtube_id"] and v["youtube_id"] not in (meta.get("youtube_before") or []):
                meta["youtube_before"] = [*meta.get("youtube_before", []), v["youtube_id"]][-5:]
            if meta.get("fb"):
                meta["fb_before"] = [*meta.get("fb_before", []), meta.pop("fb")][-5:]
        meta["delete_old"] = action == "republish_replace"
        meta.pop("post_to", None)   # (the choice made when it was approved was for that time)
        if v["status"] in ("published", "scheduled"):
            meta["was"] = v["status"]
        db.update_video(vid, status="uploading", progress=0, error="", publish_at=None, meta=meta)
        db.log(vid, "Đăng lại thành video mới" + (", xoá bản cũ sau khi bản mới lên xong." if meta["delete_old"] else "; bản cũ được giữ."))
        jobs.publish(vid)
    elif action == "publish":
        ch = db.get_channel(v["channel_id"])
        if not ch or not (ch["yt_connected"] or facebook.info(ch["id"])["connected"]):   # a Page-only channel posts to its Page
            _fail(ValueError("Kênh chưa kết nối YouTube hay Trang Facebook."))
        if v["status"] != "review" or not (jobs.project_dir(vid) / "final.mp4").exists():
            _fail(ValueError("Video chưa sẵn sàng để đăng."))
        pv = str((body or {}).get("privacy") or "")   # who can see this one (and its Short), chosen when publishing
        meta = {**v["meta"], "privacy": pv} if pv in ("private", "unlisted", "public") else dict(v["meta"])
        to = (body or {}).get("to")   # {"youtube": bool, "facebook": bool}: where to post it, ticked when approving
        if isinstance(to, dict):
            to = {k: bool(to.get(k)) for k in ("youtube", "facebook") if k in to}
            yt_ok, fb_ok = bool(ch["yt_connected"]) and to.get("youtube", True), facebook.info(ch["id"])["connected"] and to.get("facebook", True)
            if not yt_ok and not fb_ok:
                _fail(ValueError("Chọn ít nhất một nơi để đăng (YouTube hoặc Facebook)."))
            if not yt_ok and (meta.get("fb") or {}).get("video_id"):
                _fail(ValueError("Video này đã có trên Trang Facebook rồi: chọn YouTube để đăng."))
            meta["post_to"] = to
        else:
            meta.pop("post_to", None)
        if steps.stepwise(meta) and not steps.confirmed(meta, "publish"):   # "Duyệt & đăng" is the owner's go for the last step
            st = dict(meta.get("steps") or {})
            st["publish"] = {"machine": "local", "confirmed_at": time.time(), "started_at": time.time(), "auto": False}
            meta = {**meta, "steps": st, "step_wait": None}
        db.update_video(vid, status="uploading", progress=0, error="", meta=meta)  # at once, so a second click cannot start a second upload
        jobs.publish(vid)
    else:
        _fail(KeyError(action), 404)
    return {"ok": True}


@app.delete("/api/videos/{vid}")
def delete_video(vid: int):
    v = _video(vid)
    if v["status"] in ("running", "uploading"):
        _fail(ValueError("Video đang được xử lý. Hãy bấm Huỷ và chờ nó dừng, rồi mới xoá."))
    jobs.cancel(vid)
    shutil.rmtree(jobs.project_dir(vid), ignore_errors=True)
    db.delete_video(vid)
    return {"ok": True}


_KEEP = {"storyboard.json", "thumbnail.jpg"}  # purge keeps the script + the small thumbnail


def _purge_output(vid: int) -> int:
    """Delete the heavy output files of a video (final.mp4, images, audio, clips) but keep the record,
    its script and thumbnail. Returns bytes freed. Used for videos already published to YouTube."""
    proj = jobs.project_dir(vid)
    freed = 0
    for p in sorted(proj.rglob("*"), key=lambda x: len(x.parts), reverse=True):
        try:
            if p.is_file() and p.name not in _KEEP:
                freed += p.stat().st_size
                p.unlink()
            elif p.is_dir() and not any(p.iterdir()):
                p.rmdir()
        except OSError:
            pass
    meta = {**db.get_video(vid)["meta"], "files_purged": True}
    db.update_video(vid, meta=meta)
    return freed


@app.post("/api/videos/{vid}/purge")
def purge_video(vid: int):
    v = _video(vid)
    if v["status"] in ("running", "uploading", "queued"):
        _fail(ValueError("Video đang trong hàng đợi/đang chạy. Dọn file sẽ làm hỏng, hãy chờ xong."))
    return {"freed_mb": round(_purge_output(vid) / (1024 * 1024), 1)}


@app.get("/api/update/check")
def update_check():
    return updater.check()


@app.post("/api/update/apply")
def update_apply(body: dict):
    if any(v["status"] == "uploading" for v in db.list_videos()):
        _fail(ValueError("Đang đăng một video lên YouTube. Chờ đăng xong rồi cập nhật."))
    found = updater.check()  # never a URL from the browser: only the release the app itself finds
    if not found.get("available") or not updater.trusted(found.get("url", "")):
        _fail(ValueError(found.get("note") or "Không có bản mới để cập nhật."))
    # The video being made is paused first (it goes back to the queue with its finished steps kept) and
    # carries on by itself once the new version has started.
    return updater.install(found["url"])


@app.get("/api/update/status")
def update_status():
    return updater.status()


@app.post("/api/cleanup/published")
def cleanup_published():
    """Free space: purge the heavy files of every already-published / scheduled video at once."""
    freed, n = 0, 0
    for v in db.list_videos():
        if v["status"] in ("published", "scheduled") and not v["meta"].get("files_purged"):
            freed += _purge_output(v["id"])
            n += 1
    return {"count": n, "freed_mb": round(freed / (1024 * 1024), 1)}


@app.get("/files/{vid}/{path:path}")
def project_file(vid: int, path: str):
    if not db.get_video(vid):  # do not create a folder for a video that does not exist
        raise HTTPException(404)
    root = jobs.project_dir(vid).resolve()
    f = (root / path).resolve()
    if root not in f.parents or not f.is_file():
        raise HTTPException(404)
    return FileResponse(f, headers={"Cache-Control": "no-store"})


@app.get("/thumb/{vid}/{path:path}")
def project_thumb(vid: int, path: str, w: int = 480):
    """A small WebP of a project picture (or of a clip's first moment), for the lists of the review pages (thumbs.py):
    the full picture only when the owner opens one."""
    from . import thumbs

    if not db.get_video(vid):
        raise HTTPException(404)
    try:
        f = thumbs.thumb(jobs.project_dir(vid), path, w)
    except (ValueError, FileNotFoundError):
        raise HTTPException(404) from None
    except Exception as e:  # noqa: BLE001 - a picture that cannot be read: the page shows the full one instead
        raise HTTPException(500, str(e)[:200]) from None
    # the page asks with the picture's time in the address (?t=...): a new picture is a new address
    return FileResponse(f, media_type="image/webp", headers={"Cache-Control": "private, max-age=604800"})


# --- YouTube ----------------------------------------------------------------
@app.get("/api/youtube/connect/{cid}")
def yt_connect(cid: int, request: Request):
    try:
        url = youtube.auth_url(cid, f"{request.url.scheme}://{request.headers.get('host')}")
        return {"url": url, "direct": "redirect_uri=http%3A%2F%2F127.0.0.1" not in url}   # direct: comes back by itself
    except Exception as e:
        _fail(e)


@app.post("/api/youtube/finish")
def yt_finish(body: dict):
    """Google's answer pasted by hand: the owner signed in on another machine, whose browser was sent to its own
    127.0.0.1 and showed "can't connect". The address it shows still holds the answer (state and code)."""
    from urllib.parse import parse_qs, urlsplit

    raw = str((body or {}).get("url") or "").strip()
    q = parse_qs(urlsplit(raw).query if "?" in raw else raw)
    state, code, error = (q.get(k, [""])[0] for k in ("state", "code", "error"))
    try:
        if error:
            raise youtube.YouTubeError(f"Google trả về lỗi: {error}")
        if not state or not code:
            raise youtube.YouTubeError("Địa chỉ dán vào không có mã đăng nhập (state và code). Hãy chép cả địa chỉ của trang báo lỗi sau khi bấm Tiếp tục.")
        return {"ok": True, "title": youtube.finish_auth(state, code)}
    except Exception as e:
        _fail(e)


@app.get("/api/youtube/callback", response_class=HTMLResponse)
def yt_callback(state: str = "", code: str = "", error: str = ""):
    try:
        if error:
            raise youtube.YouTubeError(f"Google trả về lỗi: {error}")
        title = youtube.finish_auth(state, code)
        msg = f"Đã kết nối kênh YouTube: {title}. Bạn có thể đóng tab này."
    except Exception as e:
        msg = f"Kết nối thất bại: {e}"
    try:   # what the last sign-in came to, for when the owner only saw a tab close (2026-12-16: two tries, no trace)
        (config.DATA / "youtube_connect_last.json").write_text(json.dumps({"at": time.time(), "state": state[:8], "error": error, "msg": msg}, ensure_ascii=False), encoding="utf-8")
    except OSError:
        pass
    msg = html.escape(msg)
    return f"<meta charset='utf-8'><body style='font-family:sans-serif;padding:40px'><h3>{msg}</h3>" + ("<script>setTimeout(()=>window.close(),2500)</script>" if msg.startswith("Đã kết nối") else "")


@app.post("/api/channels/{cid}/youtube/disconnect")
def yt_disconnect(cid: int):
    from . import ytprofile

    db.set_channel_token(cid, None)
    ytprofile.forget(cid)   # the old channel's banner, picture and videos are no longer shown (owner, 2026-12-20)
    return {"ok": True}


@app.post("/api/channels/{cid}/youtube/stats")
def yt_stats(cid: int):
    try:
        jobs.refresh_stats(cid)
    except Exception as e:
        _fail(e)
    return {"ok": True}


@app.get("/api/videos/{vid}/subs")
def get_subs(vid: int):
    """Subtitle videos: every line with its time, what was heard and its translation."""
    _video(vid)
    proj = jobs.project_dir(vid)
    try:
        heard = json.loads((proj / "source_subs.json").read_text(encoding="utf-8"))
        lines = json.loads((proj / "subs_vi.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {"lines": [], "language": ""}
    return {"language": heard.get("language", ""), "lines": [{"start": s["start"], "end": s["end"], "src": s["text"], "text": lines[i] if i < len(lines) else ""} for i, s in enumerate(heard.get("segments") or []) if isinstance(s, dict) and "start" in s]}


@app.put("/api/videos/{vid}/subs")
def put_subs(vid: int, body: dict):
    """Save edited translations and burn the subtitles in again (download and recognition are kept)."""
    v = _video(vid)
    if v["status"] in ("running", "uploading", "queued"):
        _fail(ValueError("Video đang chạy. Chờ xong rồi sửa phụ đề."))
    proj = jobs.project_dir(vid)
    f = proj / "subs_vi.json"
    if not f.exists():
        _fail(KeyError("Video này chưa có phụ đề"), 404)
    old = json.loads(f.read_text(encoding="utf-8"))
    new = [str(x) for x in body.get("lines") or []]
    if len(new) != len(old):
        _fail(ValueError("Số dòng phụ đề không khớp. Tải lại trang rồi sửa lại."))
    if new == old and (proj / "final.mp4").exists():
        return {"ok": True, "changed": False}
    f.write_text(json.dumps(new, ensure_ascii=False), encoding="utf-8")
    (proj / "final.mp4").unlink(missing_ok=True)  # the old picture carries the old lines
    for f in ("dub.wav", "spoken.json", "mix.wav"):   # a dubbed video says the new lines too (only changed lines are voiced again)
        (proj / "dub" / f).unlink(missing_ok=True)
    if body.get("burn", True):  # False: the caller queues the video itself right after (another button was pressed)
        jobs.enqueue(vid)
    return {"ok": True, "changed": True}


# --- book channels: upload -> convert -> plan -> episodes ------------------------
def _book_state(cid: int) -> dict:
    st = book.state(cid)
    made = {int(v["meta"].get("episode") or 0): {"id": v["id"], "status": v["status"]} for v in db.list_videos(cid) if v["meta"].get("episode")}
    st["made"] = made
    st["task"] = next((t for t in tasks.all_tasks() if t["key"] in (f"book_{cid}", f"bookplan_{cid}")), None)
    return st


@app.get("/api/channels/{cid}/book")
def book_get(cid: int):
    if not db.get_channel(cid):
        _fail(KeyError("Không có kênh này"), 404)
    return _book_state(cid)


@app.get("/api/channels/{cid}/book/text")
def book_text(cid: int):
    if not db.get_channel(cid):
        _fail(KeyError("Không có kênh này"), 404)
    f = book.folder(cid) / "book.txt"
    if not f.exists():
        _fail(KeyError("Sách chưa được chuyển thành chữ"), 404)
    return Response(f.read_text(encoding="utf-8"), media_type="text/plain; charset=utf-8")


@app.post("/api/channels/{cid}/book/upload")
def book_upload(cid: int, files: list[UploadFile] = File(...), replace: str = Form("")):
    """Add the book's files (text, PDF, page photos) and convert them to text in the background."""
    ch = db.get_channel(cid) or _fail(KeyError("Không có kênh này"), 404)
    if not ch["config"].get("rights_ok"):
        _fail(ValueError("Kênh chưa xác nhận quyền chuyển thể cuốn sách này. Tích ô xác nhận ở Thiết lập kênh trước."))
    _book_busy(cid)
    up = book.folder(cid) / "uploads"
    if replace:  # a different book: forget the old one
        shutil.rmtree(book.folder(cid), ignore_errors=True)
    up.mkdir(parents=True, exist_ok=True)
    ok = book.TEXT_EXT | book.IMAGE_EXT | {".pdf"}
    saved = 0
    for f in files:
        name = Path(f.filename or "").name
        if Path(name).suffix.lower() not in ok:
            continue
        with open(up / name, "wb") as out:
            shutil.copyfileobj(f.file, out)
        saved += 1
    if not saved:
        _fail(ValueError("Không có file nào dùng được. Chỉ nhận .txt, .md, .pdf và ảnh (.jpg, .png, .webp)."))
    _convert_book(cid)
    return _book_state(cid)


def _convert_book(cid: int) -> None:
    ch = db.get_channel(cid)

    def work(log):
        with llm.channel(ch["config"]):
            book.convert(cid, log)

    tasks.start(f"book_{cid}", f"Chuyển sách thành chữ - kênh {ch['name']}", work)


@app.post("/api/channels/{cid}/book/convert")
def book_convert(cid: int):
    if not db.get_channel(cid):
        _fail(KeyError("Không có kênh này"), 404)
    _book_busy(cid)
    _convert_book(cid)
    return _book_state(cid)


@app.post("/api/channels/{cid}/book/plan")
def book_plan(cid: int, body: dict | None = None):
    """The AI lays the book out as episodes (in the background) and fixes the cast."""
    ch = db.get_channel(cid) or _fail(KeyError("Không có kênh này"), 404)
    _book_busy(cid)
    if not book.state(cid)["info"]:
        _fail(ValueError("Sách chưa được chuyển thành chữ xong."))
    count = max(0, min(200, int((body or {}).get("episodes") or ch["config"].get("book_episodes") or 0)))

    def work(log):
        with llm.channel(ch["config"]):
            plan_ = book.plan(ch, count, log)
        cast.merge(cid, [{"name": c["name"], "look": c["look"], "voice": c.get("voice", ""), "timbre": c.get("timbre", "")} for c in plan_["cast"]])

    tasks.start(f"bookplan_{cid}", f"Lập kế hoạch chuyển thể - kênh {ch['name']}", work)
    return _book_state(cid)


@app.put("/api/channels/{cid}/book/plan")
def book_plan_save(cid: int, body: dict):
    """The owner's edits to episode titles and notes (the block ranges stay as planned)."""
    _book_busy(cid)
    plan_ = book.get_plan(cid) or _fail(KeyError("Chưa có kế hoạch"), 404)
    edits = [e for e in body.get("episodes") or [] if isinstance(e, dict)]
    for e, new in zip(plan_["episodes"], edits):
        for k in ("title", "summary", "keep", "cut", "ending"):
            if isinstance(new.get(k), str):
                e[k] = new[k].strip()
    book.save_plan(cid, plan_)
    return _book_state(cid)


@app.post("/api/channels/{cid}/crawl")
def crawl_channel(cid: int, body: dict | None = None):
    """Vietsub channels: look at the source pages and queue the newest videos not taken yet."""
    if not db.get_channel(cid):
        _fail(KeyError("Không có kênh này"), 404)
    try:
        return jobs.crawl(cid, (body or {}).get("limit"), str((body or {}).get("pick") or ""))
    except Exception as e:
        _fail(e)


@app.get("/api/channels/{cid}/outro")
def outro_overview(cid: int):
    """The channel's Short ending (app/outro.py): its clip, the built ending, what each step's approval is."""
    db.get_channel(cid) or _fail(KeyError("Không có kênh này"), 404)
    from . import outro
    return outro.overview(cid)


@app.get("/api/channels/{cid}/outro/file/{name}")
def outro_file(cid: int, name: str):
    from . import outro
    if name not in ("clip.mp4", "outro.mp4", "outro_wide.mp4") or not (outro.folder(cid) / name).exists():
        _fail(KeyError("Không có file này"), 404)
    return FileResponse(outro.folder(cid) / name)


@app.post("/api/channels/{cid}/outro/{what}")
def outro_act(cid: int, what: str, body: dict | None = None):
    """clip: Google Flow makes the clip (credits); build: the ending is built; ok: the owner approves or rejects a step
    ({"step": "clip"|"outro", "ok": bool}); line: the words the voice says ({"text": ""} = the default)."""
    ch = db.get_channel(cid) or _fail(KeyError("Không có kênh này"), 404)
    from . import outro
    body = body or {}
    try:
        if what in ("clip", "build", "logo"):   # logo: the logo ending (app/brand_end.py)
            outro.start(cid, what)
        elif what == "ok" and body.get("step") in ("clip", "outro"):
            outro.mark(cid, body["step"], ok=bool(body.get("ok")))
            if body["step"] == "clip" and body.get("ok"):
                outro.start(cid, "build")
        elif what == "line":
            db.save_channel(cid, ch["name"], {**ch["config"], "short_outro_text": str(body.get("text") or "").strip()[:200]})
        elif what == "switch":
            db.save_channel(cid, ch["name"], {**ch["config"], "short_outro": bool(body.get("on"))})
        else:
            _fail(KeyError("Không có việc này"), 404)
    except RuntimeError as e:
        _fail(e)
    return outro.overview(cid)


# ------------------------------------------------------------------ the channel's pictures and files, to download
# The owner uploads some of them by hand (Facebook avatar and cover, a YouTube banner): every page offers them for
# download, and on the machine running the app a button opens their folder (owner 2026-12-16).
_ASSET_LABELS = {"avatar.jpg": "Ảnh đại diện YouTube", "banner.jpg": "Ảnh bìa YouTube", "watermark.png": "Logo đóng trên video",
                 "fb_avatar.png": "Ảnh đại diện Facebook", "fb_cover.png": "Ảnh bìa Facebook", "avatar.png": "Ảnh đại diện (vẽ)",
                 "cover.png": "Ảnh bìa (vẽ)", "outro.mp4": "Đoạn kết mời đăng ký (dọc)", "outro_wide.mp4": "Đoạn kết mời đăng ký (ngang)",
                 "clip.mp4": "Clip đoạn kết (gốc)",
                 "youtube_avatar.jpg": "Ảnh đại diện YouTube", "youtube_cover.jpg": "Ảnh bìa YouTube",
                 "facebook_avatar.jpg": "Ảnh đại diện Facebook", "facebook_cover.jpg": "Ảnh bìa Facebook",
                 "tiktok_avatar.jpg": "Ảnh đại diện TikTok", "tiktok_cover.jpg": "Ảnh bìa TikTok",
                 "spotify_avatar.jpg": "Ảnh đại diện Spotify", "spotify_cover.jpg": "Ảnh bìa Podcast Spotify",
                 "apple_music_avatar.jpg": "Ảnh đại diện Apple Podcasts", "apple_music_cover.jpg": "Ảnh bìa Apple Podcasts / Music",
                 "instagram_avatar.jpg": "Ảnh đại diện Instagram", "instagram_cover.jpg": "Ảnh bìa Instagram",
                 "x_avatar.jpg": "Ảnh đại diện X (Twitter)", "x_cover.jpg": "Ảnh bìa X (Twitter)"}
_ASSET_EXT = {".png", ".jpg", ".jpeg", ".webp", ".mp4"}


def _asset_roots(cid: int) -> dict:
    return {"ch": config.DATA / "channels" / str(cid), "brand": config.DATA / "brand" / str(cid),
            "outro": config.DATA / "channels" / str(cid) / "outro"}


def _assets(cid: int) -> list[dict]:
    out = []
    for area, root in _asset_roots(cid).items():
        if not root.is_dir():
            continue
        for f in sorted(root.iterdir()):
            if not f.is_file() or f.suffix.lower() not in _ASSET_EXT or ".old" in f.name or ".new" in f.name or ".tap" in f.name:
                continue
            if area == "outro" and f.name not in _ASSET_LABELS:   # the ending's working files (uploads, tries) stay out
                continue
            out.append({"area": area, "name": f.name, "label": _ASSET_LABELS.get(f.name, f.stem), "size": f.stat().st_size,
                        "video": f.suffix.lower() == ".mp4", "at": int(f.stat().st_mtime)})
    return out


@app.get("/api/channels/{cid}/assets")
def channel_assets(cid: int, request: Request):
    db.get_channel(cid) or _fail(KeyError("Không có kênh này"), 404)
    return {"files": _assets(cid), "local": _is_local(request), "folders": {k: str(v) for k, v in _asset_roots(cid).items()}}


@app.get("/api/channels/{cid}/asset/{area}/{name}")
def channel_asset(cid: int, area: str, name: str, dl: int = 0):
    ch = db.get_channel(cid) or _fail(KeyError("Không có kênh này"), 404)
    if not any(a["area"] == area and a["name"] == name for a in _assets(cid)):
        raise HTTPException(404)
    f = _asset_roots(cid)[area] / name
    return FileResponse(f, filename=f"{ch['name']} - {name}" if dl else None, headers={"Cache-Control": "no-store"})


def _is_local(request: Request) -> bool:
    """Asked from the machine itself: a loopback address and no proxy in between (tailscale serve passes phones and
    other machines on as 127.0.0.1, with forwarding headers)."""
    h = request.headers
    if h.get("x-forwarded-for") or h.get("tailscale-user-login") or h.get("forwarded"):
        return False
    return (request.client.host if request.client else "") in ("127.0.0.1", "::1", "localhost")


@app.post("/api/open_folder")
def open_folder(body: dict, request: Request):
    """Opens a channel's or a video's folder in Explorer, on the machine running the app: only asked from that machine
    (from a phone it would open on a screen nobody looks at)."""
    if not _is_local(request):
        _fail(ValueError("Nút này chỉ mở được thư mục khi dùng app ngay trên máy chạy app. Từ điện thoại, hãy bấm Tải."))
    if body.get("vid"):
        _video(int(body["vid"]))
        folder = jobs.project_dir(int(body["vid"]))
    else:
        cid = int(body.get("cid") or 0)
        db.get_channel(cid) or _fail(KeyError("Không có kênh này"), 404)
        folder = _asset_roots(cid).get(str(body.get("area") or "ch"))
    if not folder or not folder.is_dir():
        _fail(ValueError("Thư mục này chưa có."))
    os.startfile(str(folder))   # noqa: S606 - the owner's own folder on the owner's own machine
    return {"ok": True, "folder": str(folder)}


@app.post("/api/channels/{cid}/yt_owner_todo")
def yt_owner_todo(cid: int, body: dict):
    """One of the owner's by-hand YouTube jobs done: taken off the list."""
    ch = db.get_channel(cid) or _fail(KeyError("Không có kênh này"), 404)
    todo = [t for t in (ch["config"].get("yt_owner_todo") or []) if isinstance(t, dict)]
    i = int(body.get("drop", -1))
    if 0 <= i < len(todo):
        todo.pop(i)
    db.save_channel(cid, ch["name"], {**ch["config"], "yt_owner_todo": todo})
    return {"ok": True, "todo": todo}


@app.post("/api/channels/{cid}/yt_verify_note")
def yt_verify_note(cid: int, body: dict):
    """The owner's note of how the channel's YouTube was verified (which phone number), kept with the channel."""
    ch = db.get_channel(cid) or _fail(KeyError("Không có kênh này"), 404)
    keep = {"yt_verify_note": str(body.get("note") or "").strip()[:200]} if "note" in body else {}
    if "email" in body:   # the Google account the channel belongs to, beside the phone that verified it
        keep["yt_account_email"] = str(body.get("email") or "").strip()[:120]
    db.save_channel(cid, ch["name"], {**ch["config"], **keep})
    return {"ok": True}


@app.post("/api/channels/{cid}/crawl/series")
def crawl_series_mark(cid: int, body: dict):
    """One "#" group is a series or not ({"i": group index, "on": bool}): its episodes go into their own playlist."""
    ch = db.get_channel(cid) or _fail(KeyError("Không có kênh này"), 404)
    groups = vietsub.source_groups(ch["config"])
    i = int(body.get("i", -1))
    if not 0 <= i < len(groups):
        _fail(KeyError("Không có nhóm nguồn này"), 404)
    key = vietsub.group_key(groups[i][0])
    if not key:
        _fail(ValueError("Nhóm này chưa có tên (dòng # trong Nguồn nội dung): đặt tên rồi mới làm danh sách phát được."))
    on = bool(body.get("on"))
    cfg = ch["config"]
    keep = [k for k in (cfg.get("series_groups") or []) if k != key] + ([key] if on else [])
    off = [k for k in (cfg.get("series_off") or []) if k != key] + ([] if on else [key])   # beats the words on its line
    db.save_channel(cid, ch["name"], {**cfg, "series_groups": keep, "series_off": off})
    return crawl_groups(cid)


@app.get("/api/channels/{cid}/crawl/groups")
def crawl_groups(cid: int):
    """The source groups (a series, or a creator) the crawl card lets the owner pick, with how far each one is made."""
    ch = db.get_channel(cid) or _fail(KeyError("Không có kênh này"), 404)
    from .pipeline import vietsub
    vids = db.list_videos(cid)
    taken = {(v["meta"].get("source") or {}).get("key") for v in vids}
    groups = vietsub.crawl_groups(ch["config"], taken)
    num = lambda d, k: int((d or {}).get(k) or 0)  # noqa: E731
    for g, (name, links) in zip(groups, vietsub.source_groups(ch["config"])):
        # what the group's videos reached on this channel: the owner picks by it (2026-12-15: "tổng view của bộ đó
        # mà đạt được trên kênh của tôi")
        keys = {vietsub._known_key(u) or u for u in links}
        mine = sorted((v for v in vids if (v["meta"].get("source") or {}).get("key") in keys
                       or (v["meta"].get("source") or {}).get("series") == name), key=lambda v: -v["id"])
        posted = [v for v in mine if v.get("youtube_id") or (v["meta"].get("fb") or {}).get("video_id")]
        yt = [v["meta"].get("stats") or {} for v in posted]
        fb = [(v["meta"].get("fb") or {}).get("stats") or {} for v in posted]
        shot = next((v for v in mine if (jobs.project_dir(v["id"]) / "thumbnail.jpg").exists()), None)
        g.update(posted=len(posted), views=sum(num(x, "viewCount") for x in yt) + sum(num(x, "views") for x in fb),
                 likes=sum(num(x, "likeCount") for x in yt) + sum(num(x, "likes") for x in fb),
                 comments=sum(num(x, "commentCount") for x in yt) + sum(num(x, "comments") for x in fb),
                 thumb=f"/thumb/{shot['id']}/thumbnail.jpg?w=320" if shot else "")
    han = [w for g in groups for w in g.pop("han", [])]
    names = vietsub.names_vi(han)
    for g in groups:   # the Chinese words of each card, said in Vietnamese (Hán-Việt + meaning)
        g["names"] = [{"zh": w, **names[w]} for w in vietsub.han_names(g["name"] + " " + g.get("note", "")) if w in names]
    return {"series": bool(ch["config"].get("crawl_series")), "groups": groups, "names_pending": any(w not in names for w in han)}


# --- cast: the fixed look and portrait of each recurring character ----------
@app.get("/api/channels/{cid}/cast")
def cast_list(cid: int):
    ch = db.get_channel(cid) or _fail(KeyError("Không có kênh này"), 404)
    return {"cast": cast.view(cid), "facts": cast.facts(cid), "performance": script.performance(ch) if ch else []}


@app.post("/api/channels/{cid}/facts")
def facts_save(cid: int, body: dict):
    cast.save_facts(cid, [str(x) for x in body.get("facts") or []])
    return {"facts": cast.facts(cid)}


# ------------------------------------------------------------------ a channel's overview: its YouTube face and how its videos get made
@app.get("/api/channels/{cid}/overview")
def channel_overview(cid: int):
    from . import chstats, ytprofile

    db.get_channel(cid) or _fail(KeyError("Không có kênh này"), 404)
    return {"yt": ytprofile.view(cid), "stats": chstats.channel(cid)}


@app.post("/api/channels/{cid}/yt/refresh")
def channel_yt_refresh(cid: int):
    from . import ytprofile

    try:
        ytprofile.refresh(cid)
    except Exception as e:  # noqa: BLE001
        _fail(ValueError(f"Chưa đọc được kênh YouTube: {e}"))
    return ytprofile.view(cid)


@app.get("/api/channels/{cid}/yt/{name}.jpg")
def channel_yt_image(cid: int, name: str):
    from . import ytprofile

    if name not in ("avatar", "banner"):
        raise HTTPException(404)
    f = ytprofile.folder(cid) / f"{name}.jpg"
    if not f.exists():
        # no picture yet: an empty answer the browser keeps a while (the <img> falls back to the initial). A 404 was
        # asked again at every redraw of the side list, a console of red lines (owner, 2026-12-18)
        return Response(status_code=204, headers={"Cache-Control": "max-age=600"})
    return FileResponse(f, headers={"Cache-Control": "max-age=3600"})


# the four turnaround views of a character (front, left, right, back), drawn in the background on request
_ANGLES: dict[str, dict] = {}


@app.get("/api/channels/{cid}/cast/{slug}/view/{view}.jpg")
def cast_view(cid: int, slug: str, view: str):
    who = next((c for c in cast.load(cid) if cast.slug(c["name"]) == slug), None)
    if not who or view not in cast.ANGLES:
        raise HTTPException(404)
    f = cast.angle(cid, who["name"], view)
    if not f.exists():
        raise HTTPException(404)
    return FileResponse(f, headers={"Cache-Control": "no-store"})


@app.get("/api/channels/{cid}/cast/{slug}/angles")
def cast_angles_state(cid: int, slug: str):
    who = next((c for c in cast.load(cid) if cast.slug(c["name"]) == slug), None)
    have = {v: bool(who and cast.angle(cid, who["name"], v).exists()) for v in cast.ANGLES}
    return {**(_ANGLES.get(f"{cid}/{slug}") or {"running": False, "error": ""}), "have": have}


@app.post("/api/channels/{cid}/cast/{slug}/angles")
def cast_angles(cid: int, slug: str, body: dict | None = None):
    ch = db.get_channel(cid) or _fail(KeyError("Không có kênh này"), 404)
    who = next((c for c in cast.load(cid) if cast.slug(c["name"]) == slug), None) or _fail(KeyError("Không có nhân vật này"), 404)
    key, again = f"{cid}/{slug}", bool((body or {}).get("again"))
    st = _ANGLES.get(key)
    if st and st.get("running"):
        return st
    st = _ANGLES[key] = {"running": True, "error": "", "doing": ""}

    def work():
        try:
            for v in cast.ANGLES:
                f = cast.angle(cid, who["name"], v)
                if f.exists() and not again:
                    continue
                if again and v != "front":
                    f.unlink(missing_ok=True)
                st["doing"] = v
                jobs.make_angle(ch, who, v)
        except Exception as e:  # noqa: BLE001
            st["error"] = str(e)[:300]
        finally:
            st["running"], st["doing"] = False, ""

    threading.Thread(target=work, daemon=True).start()
    return st


@app.get("/api/channels/{cid}/cast/{slug}.jpg")
def cast_portrait(cid: int, slug: str):
    who = next((c for c in cast.load(cid) if cast.slug(c["name"]) == slug), None)
    path = cast.portrait(cid, who["name"]) if who else None
    if not path or not path.exists():
        raise HTTPException(404)
    return FileResponse(path, headers={"Cache-Control": "no-store"})


@app.post("/api/channels/{cid}/cast")
def cast_save(cid: int, body: dict):
    """Add a character or change a look: {name, look}. Changing the look drops the old portrait."""
    name, look, voice = str(body.get("name") or "").strip(), str(body.get("look") or "").strip(), str(body.get("voice") or "").strip()
    if not name or not look:
        _fail(ValueError("Cần tên và mô tả ngoại hình."))
    items = cast.load(cid)
    old = next((c for c in items if cast.slug(c["name"]) == cast.slug(name)), None)
    if old:
        if old["look"] != look:
            cast.portrait(cid, name).unlink(missing_ok=True)
        old["look"] = look
        if "voice" in body:
            old["voice"] = voice
        for key in ("timbre", "tts_voice"):  # how this character sounds when their lines are read
            if key in body:
                new = str(body[key] or "").strip()
                if key == "tts_voice" and new != str(old.get("tts_voice") or ""):
                    # a voice chosen (or cleared) by hand: no longer the casting's, and no age shift of its own
                    old.update(voice_auto=False, voice_shift=[], voice_name="")
                old[key] = new
    else:
        items.append({"name": name, "look": look, "voice": voice})
    cast.save(cid, items)
    return {"cast": cast.view(cid)}


# The voice director (voicecast.py): hears the engine's voices and proposes a voice for the narrator and each character.
# It takes a while (each voice not heard before reads a sentence), so it runs in the background and the page asks how it goes.
_DIRECT: dict[int, dict] = {}


@app.post("/api/channels/{cid}/cast/direct")
def cast_direct(cid: int):
    st = _DIRECT.get(cid)
    if st and st.get("running"):
        return st
    st = _DIRECT[cid] = {"running": True, "log": [], "result": None, "error": "", "at": time.time()}

    def work():
        try:
            st["result"] = voicecast.direct(cid, log=lambda m: st["log"].append(str(m)))
        except Exception as e:  # noqa: BLE001
            st["error"] = str(e)
        finally:
            st["running"] = False

    threading.Thread(target=work, daemon=True).start()
    return st


@app.get("/api/channels/{cid}/cast/direct")
def cast_direct_state(cid: int):
    return _DIRECT.get(cid) or {"running": False, "log": [], "result": None, "error": ""}


# The voice director searching open speech collections for better voices (voicelib.py), in the background too.
_FIND: dict[int, dict] = {}


@app.post("/api/channels/{cid}/cast/find")
def cast_find(cid: int):
    st = _FIND.get(cid)
    if st and st.get("running"):
        return st
    st = _FIND[cid] = {"running": True, "log": [], "result": None, "error": "", "at": time.time()}

    def work():
        try:
            st["result"] = voicelib.find(cid, log=lambda m: st["log"].append(str(m)))
        except Exception as e:  # noqa: BLE001
            st["error"] = str(e)
        finally:
            st["running"] = False

    threading.Thread(target=work, daemon=True).start()
    return st


@app.get("/api/channels/{cid}/cast/find")
def cast_find_state(cid: int):
    return {**(_FIND.get(cid) or {"running": False, "log": [], "result": None, "error": ""}), "credits": voicelib.credits()}


@app.post("/api/channels/{cid}/cast/direct/apply")
def cast_direct_apply(cid: int, body: dict):
    try:
        voicecast.apply(cid, body)
    except Exception as e:
        _fail(e)
    return {"cast": cast.view(cid)}


@app.get("/api/channels/{cid}/cast/voices")
def cast_voices(cid: int):
    """The voices a character can be given on this channel, the narrator's, and who spoke with what in the latest video."""
    ch = db.get_channel(cid) or _fail(KeyError("Không có kênh này"), 404)
    try:
        voices = tts.voice_catalog(ch["config"])
    except Exception as e:  # noqa: BLE001
        voices, err = [], str(e)
    else:
        err = ""
    return {"voices": voices, "narrator": str(ch["config"].get("tts_voice") or ""), "recent": jobs.recent_voices(cid), "error": err}


def _voice_clip(voice: str):
    """The recording a cloned voice is copied from (data/voices/<voice>/ with a clip per mood, or one file): its plain
    telling (kể thường) first. None when there is none."""
    if not voice or "/" in voice or "\\" in voice or voice.startswith("."):
        return None
    d = config.VOICES / voice
    if d.is_dir():
        for name in ("ke_thuong", "binh_thuong", "voice", "diu_dang"):
            for ext in (".mp3", ".wav"):
                if (d / (name + ext)).is_file():
                    return d / (name + ext)
        return next((f for ext in ("*.mp3", "*.wav") for f in sorted(d.glob(ext))), None)
    return next((config.VOICES / (voice + ext) for ext in (".mp3", ".wav") if (config.VOICES / (voice + ext)).is_file()), None)


@app.post("/api/channels/{cid}/cast/{slug}/preview")
def cast_preview(cid: int, slug: str, body: dict):
    """Hear a character as a video would: the narrator's attribution, then their line, in the voice and tone given here."""
    ch = db.get_channel(cid) or _fail(KeyError("Không có kênh này"), 404)
    who = next((dict(c) for c in cast.load(cid) if cast.slug(c["name"]) == slug), None) or _fail(KeyError("Không có nhân vật này"), 404)
    for key in ("tts_voice", "timbre"):
        if key in body:
            who[key] = str(body.get(key) or "")
    if "tts_voice" in body:
        who["voice_shift"] = []
    if not who.get("tts_voice"):  # left to the casting: the voice it gave them in the latest video, if any
        mine = (jobs.recent_voices_raw(cid) or {}).get(slug)
        if mine:
            who.update(tts_voice=mine.get("voice", ""), voice_shift=mine.get("shift") or [])
    line = str(body.get("text") or "").strip()[:300] or {"vi": "Ơ hay, sao lại thế được? Tôi đã dặn kỹ rồi cơ mà.", "en": "Oh dear, how could that be? I told you so clearly."}.get(str(ch["config"].get("language") or "vi")[:2], "1, 2, 3.")
    import hashlib

    from . import rent

    # one file per voice as heard (voice, tone, shift, line, engine): heard again, it is played, not read again
    key = hashlib.sha1(json.dumps([who.get("tts_voice"), who.get("timbre"), who.get("voice_shift"), line,
                                   ch["config"].get("tts_engine"), ch["config"].get("tts_voice")], ensure_ascii=False, default=str).encode()).hexdigest()[:12]
    out = config.DATA / "preview" / f"cast_{cid}_{slug}_{key}.wav"
    if out.exists() and not body.get("b64"):
        return Response(out.read_bytes(), media_type="audio/wav")
    if config.step_rented(ch["config"], "voice") and not rent.live():
        # the owner, 2026-12-07: a voice heard on the characters page rented a GPU - a sample never rents one. The
        # voice's own recording is played instead ("lấy file mp3 giọng của tôi là được"): the clip it is copied from
        clip = _voice_clip(str(who.get("tts_voice") or ch["config"].get("tts_voice") or ""))
        if clip:
            return Response(clip.read_bytes(), media_type="audio/mpeg" if clip.suffix == ".mp3" else "audio/wav")
        _fail(ValueError("Giọng kênh này đọc trên GPU thuê và giờ không có máy thuê nào đang chạy: nghe thử không tự thuê máy. "
                         "Nghe được khi có máy thuê đang chạy (lúc làm video), bản đó được giữ lại để nghe sau."))
    try:
        jobs.preview_character(ch, who, line, out)
        if body.get("b64"):  # through the cloud portal, which carries text only: a small AAC file, as base64
            import base64
            m4a = out.with_suffix(".m4a")
            jobs.run([config.find_tool("ffmpeg"), "-y", "-v", "error", "-i", str(out), "-c:a", "aac", "-b:a", "64k", str(m4a)])
            return {"audio": "data:audio/mp4;base64," + base64.b64encode(m4a.read_bytes()).decode()}
    except Exception as e:
        _fail(e)
    return Response(out.read_bytes(), media_type="audio/wav")


@app.post("/api/channels/{cid}/cast/setup")
def cast_setup(cid: int, body: dict):
    """Channel set-up: turn the owner's notes about the characters into fixed looks and voices, and
    (optionally) draw their portraits in the background."""
    ch = db.get_channel(cid) or _fail(KeyError("Không có kênh này"), 404)
    people = [{"name": str(p.get("name") or "").strip(), "about": str(p.get("about") or "").strip()} for p in body.get("people") or [] if str(p.get("name") or "").strip()][:8]
    if not people:
        return {"cast": cast.view(cid)}
    try:
        with llm.channel(ch["config"]):
            fixed = script.describe_cast(ch, people)
    except Exception as e:
        _fail(e)
    cast.merge(cid, fixed)
    if body.get("portraits"):
        def draw(log):
            for who in cast.load(cid):
                if not cast.portrait(cid, who["name"]).exists():
                    log(f"Vẽ chân dung {who['name']}...")
                    try:
                        with config.for_channel(ch["config"]):
                            jobs.make_portrait(db.get_channel(cid), who)
                    except Exception as e:  # one failed portrait must not stop the others
                        log(f"Chưa vẽ được {who['name']}: {e}")
        tasks.start(f"cast_{cid}", f"Vẽ chân dung nhân vật kênh {ch['name']}", draw)
    return {"cast": cast.view(cid)}


@app.post("/api/channels/{cid}/cast/{slug}/portrait")
def cast_make(cid: int, slug: str):
    ch = db.get_channel(cid)
    who = next((c for c in cast.load(cid) if cast.slug(c["name"]) == slug), None)
    if not ch or not who:
        raise HTTPException(404)
    try:
        with config.for_channel(ch["config"]):
            jobs.make_portrait(ch, who)
    except Exception as e:
        _fail(e)
    return {"cast": cast.view(cid)}


@app.get("/api/channels/{cid}/learned")
def channel_learned(cid: int):
    """The picture rules the agent learned from the reviews (this machine's copy: never read from the server here)."""
    from . import learn

    ch = db.get_channel(cid)
    if not ch:
        raise HTTPException(404)
    try:
        rules = learn.clean(json.loads(learn._local_file(ch).read_text(encoding="utf-8")))
    except (OSError, ValueError):
        rules = []
    return {"rules": [{**r, "settled": learn.settled(r)} for r in rules]}


@app.post("/api/channels/{cid}/cast/{slug}/rename")
def cast_rename(cid: int, slug: str, body: dict):
    who = next((c for c in cast.load(cid) if cast.slug(c["name"]) == slug), None)
    if not who:
        raise HTTPException(404)
    try:
        cast.rename(cid, who["name"], str(body.get("name") or ""))
    except ValueError as e:
        _fail(e)
    return {"cast": cast.view(cid)}


# --- the channel's banner: a picture of the owner's, or one drawn here, on the rented GPU or by an image API
@app.post("/api/channels/{cid}/banner/draw")
def channel_banner_draw(cid: int, body: dict):
    from . import art

    ch = db.get_channel(cid)
    if not ch:
        raise HTTPException(404)
    c = ch["config"]
    place = str(body.get("place") or "")   # "local", "rent" or an image API's id
    idea = str(body.get("idea") or "").strip() or (
        f"A YouTube channel banner for the channel '{ch['name']}' about {c.get('niche') or c.get('topics') or 'its stories'}. "
        f"Visual style: {c.get('style_prompt') or 'its own'}. A wide scene that says what the channel is about.")
    try:
        return art.start({"kind": "banner", "idea": idea, "prompt": str(body.get("prompt") or ""), "cfg": c, "cid": cid,
                          "tagline": str(body.get("tagline") or ""), "who": [str(x) for x in body.get("who") or []][:2],
                          "provider": "comfyui" if place in ("local", "rent") else place, "place": place})
    except ValueError as e:
        raise HTTPException(400, str(e)) from None


@app.post("/api/channels/{cid}/banner")
def channel_banner_set(cid: int, body: dict):
    """{image: data: address} or {art: drawing id}: the picture becomes the channel's banner here and, when the channel
    is signed in to YouTube, on YouTube."""
    import base64
    import tempfile

    from . import art, ytprofile

    ch = db.get_channel(cid)
    if not ch:
        raise HTTPException(404)
    raw = art.full(str(body.get("art") or "")) if body.get("art") else None
    if raw is None and body.get("image"):
        try:
            raw = base64.b64decode(str(body["image"]).split(",", 1)[-1])
        except ValueError:
            raw = None
    if not raw:
        _fail(ValueError("Không đọc được ảnh (ảnh vẽ chỉ giữ một giờ: vẽ lại)."))
    with tempfile.TemporaryDirectory() as td:
        src = Path(td) / "in.img"
        src.write_bytes(raw)
        try:
            jpg = art._jpeg(src, (2560, 1440), 5_500_000)   # YouTube: 16:9, at least 2048 x 1152, under 6 MB
        except Exception as e:  # noqa: BLE001
            _fail(ValueError(f"Ảnh không mở được: {e}"))
        out = ytprofile.folder(cid) / "banner.jpg"
        out.write_bytes(jpg)
        d = ytprofile.load(cid)
        d["banner"] = "banner.jpg"
        ytprofile._save(cid, d)
        if not ch.get("yt_connected"):
            return {"ok": True, "youtube": False, "note": "Đã đổi ảnh bìa ở đây. Kênh chưa đăng nhập YouTube nên chưa đưa lên YouTube."}
        try:
            youtube.set_banner(cid, out)
        except Exception as e:  # noqa: BLE001
            return {"ok": True, "youtube": False, "note": f"Đã đổi ảnh bìa ở đây, nhưng YouTube chưa nhận: {str(e)[:240]}"}
    return {"ok": True, "youtube": True, "note": "Đã đặt ảnh bìa mới cho kênh trên YouTube (YouTube có thể mất vài phút mới hiện)."}


# --- a video of the channel's YouTube (made here or elsewhere): privacy, delete, a new thumbnail
def _yt_channel(cid: int) -> dict:
    ch = db.get_channel(cid)
    if not ch:
        raise HTTPException(404)
    if not ch.get("yt_connected"):
        _fail(ValueError("Kênh chưa đăng nhập YouTube."))
    return ch


@app.post("/api/channels/{cid}/yt/{yid}/privacy")
def yt_video_privacy(cid: int, yid: str, body: dict):
    from . import ytprofile

    _yt_channel(cid)
    try:
        youtube.set_privacy(cid, yid, str(body.get("privacy") or ""))
        ytprofile.refresh(cid)
    except Exception as e:  # noqa: BLE001
        _fail(ValueError(f"YouTube chưa nhận: {youtube._reason(e)}"))
    if body.get("privacy") == "public":   # a private Short takes no comment (#129, 2026-12-20): its link comment goes now
        mine = next((v for v in db.list_videos() if (v.get("meta") or {}).get("teaser_id") == yid
                     and not (v.get("meta") or {}).get("teaser_comment_id")), None)
        if mine:
            try:
                jobs.teaser_comment(mine["id"], log=lambda m: db.log(mine["id"], m))
            except Exception:  # noqa: BLE001 - the privacy is changed either way
                pass
    return {"ok": True}


@app.post("/api/channels/{cid}/yt/{yid}/title")
def yt_video_title(cid: int, yid: str, body: dict):
    from . import ytprofile

    _yt_channel(cid)
    title = " ".join(str(body.get("title") or "").split())
    try:
        youtube.set_title(cid, yid, title)
    except Exception as e:  # noqa: BLE001
        _fail(ValueError(f"YouTube chưa nhận: {youtube._reason(e)}"))
    mine = next((v for v in db.list_videos() if v.get("youtube_id") == yid), None)   # a video made here keeps the same title
    if mine:
        db.update_video(mine["id"], title=title)
    try:
        ytprofile.refresh(cid)
    except Exception:  # noqa: BLE001
        pass
    return {"ok": True}


@app.post("/api/channels/{cid}/yt/{yid}/delete")
def yt_video_delete(cid: int, yid: str):
    from . import ytprofile

    _yt_channel(cid)
    try:
        youtube.delete_video(cid, yid)
        ytprofile.refresh(cid)
    except Exception as e:  # noqa: BLE001
        _fail(ValueError(f"YouTube chưa xoá: {youtube._reason(e)}"))
    return {"ok": True}


@app.post("/api/channels/{cid}/yt/{yid}/thumb/draw")
def yt_thumb_draw(cid: int, yid: str, body: dict):
    """A new thumbnail background: from the owner's wish, else from the title and the channel's look."""
    from . import art, ytprofile

    ch = _yt_channel(cid)
    item = next((i for i in ytprofile.load(cid).get("items") or [] if i.get("id") == yid), {})
    c, want = ch["config"], str(body.get("req") or "").strip()
    idea = (f"Thumbnail picture for the video '{item.get('title') or ''}' of the channel '{ch['name']}'. "
            + (f"The owner wants: {want}. " if want else "Show its most dramatic moment, one character's strong emotion. ")
            + f"Visual style: {c.get('style_prompt') or 'its own'}.")
    place = str(body.get("place") or "")
    try:
        return art.start({"kind": "thumb", "idea": idea, "cfg": c, "cid": cid,
                          "provider": "comfyui" if place in ("local", "rent") else place, "place": place})
    except ValueError as e:
        raise HTTPException(400, str(e)) from None


@app.post("/api/channels/{cid}/yt/{yid}/thumb/compose")
def yt_thumb_compose(cid: int, yid: str, body: dict):
    """The drawn background with the hook in big letters (the owner's words, else the AI's from the title); a preview."""
    import base64

    from . import art, ytprofile
    from .pipeline import thumbnail as thumb

    ch = _yt_channel(cid)
    raw = art.full(str(body.get("art") or ""))
    if not raw:
        _fail(ValueError("Ảnh nền không còn (giữ một giờ): vẽ lại."))
    item = next((i for i in ytprofile.load(cid).get("items") or [] if i.get("id") == yid), {})
    words = str(body.get("text") or "").strip()
    if words:
        lines, hi = [x.strip() for x in words.split("/") if x.strip()][:3], ""
    else:
        try:
            r = llm.ask("You write YouTube thumbnail text.", f"Video title: {item.get('title') or ''}\nLanguage: {ch['config'].get('language')}\n"
                        + (f"The owner wants: {body.get('req')}\n" if body.get("req") else "")
                        + "Write 2 or 3 very short lines (2-4 words each, at most 26 characters in all) in the video's language that make people click; "
                        "and the one word to highlight. Never the whole title.",
                        {"type": "object", "properties": {"lines": {"type": "array", "items": {"type": "string"}}, "highlight": {"type": "string"}}, "required": ["lines", "highlight"]}, max_tokens=800)
            lines, hi = [str(x) for x in r.get("lines") or []][:3], str(r.get("highlight") or "")
        except Exception as e:  # noqa: BLE001
            _fail(e)
    d = config.DATA / "art"
    d.mkdir(parents=True, exist_ok=True)
    bg, out = d / f"thumbbg_{yid}.jpg", d / f"thumb_{yid}.jpg"
    bg.write_bytes(raw)
    try:
        c_ = ch["config"]   # the channel's own colour, font and text look (the fixed yellow bold one, before)
        thumb.compose(bg, out, lines, hi, c_.get("language") or "vi", "long",
                      thumb.standout_accent(bg, thumb.accent_from(bg) or c_.get("thumb_color") or "#FFE600"), "",
                      c_.get("thumb_font") or "", look=jobs.thumb_look(c_))
    except Exception as e:  # noqa: BLE001
        _fail(e)
    return {"image": "data:image/jpeg;base64," + base64.b64encode(out.read_bytes()).decode(), "lines": lines}


@app.post("/api/channels/{cid}/yt/{yid}/thumb/set")
def yt_thumb_set(cid: int, yid: str):
    from . import ytprofile

    _yt_channel(cid)
    out = config.DATA / "art" / f"thumb_{yid}.jpg"
    if not out.exists():
        _fail(ValueError("Chưa có thumbnail mới: vẽ trước."))
    try:
        youtube.set_thumbnail(cid, yid, out)
        ytprofile.refresh(cid)
    except Exception as e:  # noqa: BLE001
        _fail(ValueError(f"YouTube chưa nhận thumbnail: {youtube._reason(e)}"))
    return {"ok": True}


# --- the reviewer's notes, read by an adviser: what to change so they stop coming back
@app.post("/api/channels/{cid}/review/advise")
def channel_review_advise(cid: int):
    from . import chstats

    ch = db.get_channel(cid)
    if not ch:
        raise HTTPException(404)
    r = (chstats.channel(cid) or {}).get("review") or {}
    notes = [f"[{n.get('severity')}] {n.get('problem')}" for n in r.get("latest") or []]
    if not notes:
        _fail(ValueError("Chưa có nhận xét nào của reviewer để tư vấn."))
    c = ch["config"]
    prompt = (f"A YouTube channel '{ch['name']}' makes {('story' if c.get('content_type') == 'story' else 'explainer')} videos in {c.get('language')} with AI "
              f"(an AI writer, an AI picture model drawing each scene, an AI reviewer). Its reviewer keeps raising these problems:\n" + "\n".join(notes)
              + "\n\nThe kinds that come back most: " + ", ".join(f"{g['name']} ({g['n']})" for g in r.get("groups") or [])
              + f"\n\nThe channel's look prompt: {c.get('style_prompt') or '(none)'}\nIts recurring characters: {c.get('recurring') or '(none)'}\n\n"
              "Advise the owner, in Vietnamese, plainly and briefly: what is behind these problems and what to change so they stop. "
              "For each tip say where in the app to change it: one of 'Nhân vật' (characters' looks), 'Thiết lập kênh' (the channel's settings: look prompt, rules), "
              "'Nhân sự' (which AI does a job), 'Xưởng' (which model draws), or 'Không cần sửa' when the reviewer is being too strict.")
    schema = {"type": "object", "properties": {"summary": {"type": "string"}, "tips": {"type": "array", "items": {"type": "object", "properties": {
        "problem": {"type": "string"}, "fix": {"type": "string"}, "where": {"type": "string"}}, "required": ["problem", "fix", "where"]}}}, "required": ["summary", "tips"]}
    try:
        out = llm.ask_as("reviewer", "You advise the owner of an AI video channel. Short, concrete, no jargon.", prompt, schema, max_tokens=3000)
    except Exception as e:  # noqa: BLE001
        _fail(e)
    return {"summary": str(out.get("summary") or ""), "tips": (out.get("tips") or [])[:6]}


@app.post("/api/channels/{cid}/cast/{slug}/remove")
def cast_remove(cid: int, slug: str):
    who = next((c for c in cast.load(cid) if cast.slug(c["name"]) == slug), None)
    if who:
        cast.remove(cid, who["name"])
    return {"cast": cast.view(cid)}


# --- system -----------------------------------------------------------------
@app.get("/api/system")
def system_status():
    return {"rows": system.status(), "tasks": tasks.all_tasks()}


@app.get("/api/system/recommend")
def system_recommend():
    return system.current_recommendation()


@app.post("/api/system/recommend/ai")
def system_recommend_ai():
    """Let Claude Code (or the configured AI) analyse this machine. Takes up to a minute."""
    try:
        return system.ai_recommend()
    except Exception as e:
        _fail(e)


@app.get("/api/setup")
def setup_state():
    return system.setup_steps()


@app.post("/api/setup/apikey")
def setup_apikey(body: dict):
    name, key = str(body.get("name") or "").strip(), str(body.get("key") or "").strip()
    if not name or not key:
        raise HTTPException(400, "Thiếu API key")
    config.save_settings({"provider_keys": {**(config.get("provider_keys") or {}), name: key}})
    out = system.use_api_sources()
    if config.get("local_faces_state") == "apikey":
        faces.plan(fresh=True)
        faces.start()  # the recommended setup was waiting for this key
    return out


@app.post("/api/setup/claude/{action}")
def setup_claude(action: str):
    try:
        if action == "login":
            system.open_claude_login()
        elif action == "check":
            system.check_claude_login()
        else:
            raise KeyError(action)
    except KeyError:
        raise HTTPException(404)
    except Exception as e:
        msg = str(e)
        _fail(RuntimeError("Claude Code chưa đăng nhập hoặc chưa dùng được: " + msg if action == "check" else msg))
    return {"ok": True}


@app.post("/api/system/recommend/rule")
def system_recommend_rule():
    return system.rule_recommend()


@app.post("/api/system/setup_done")
def setup_done():
    config.save_settings({"setup_done": True})
    return {"ok": True}


@app.post("/api/system/recommend/apply")
def system_recommend_apply(body: dict):
    return system.apply_recommendation(bool(body.get("download")))


@app.get("/api/system/tasks")
def system_tasks():
    return {"tasks": tasks.all_tasks()}


@app.post("/api/system/golden")
def golden_run(body: dict | None = None):
    """The fixed set of hard pictures, drawn and checked once each (a background task): the pass rate, score and
    seconds per picture of this build, to compare before and after a change. Not while a video is being made (they
    would share the card and both numbers would be wrong), unless forced."""
    from . import golden

    if jobs.busy() and not (body or {}).get("force"):
        _fail(ValueError("Máy đang làm video: chạy bộ ảnh thử khi máy rảnh (hoặc gửi force)."))
    return tasks.start("golden", "Bộ ảnh thử cố định", lambda log: golden.run(log, (body or {}).get("only"), int((body or {}).get("steps") or 0)))


@app.get("/api/system/golden")
def golden_last():
    from . import golden

    return {"last": golden.last()}


@app.get("/api/worker/activity")
def worker_activity():
    """What this machine is doing now (videos, installs, downloads, AI tasks) and its recent history."""
    return remote.activity()


@app.post("/api/system/fetch")
def system_fetch(body: dict):
    """Download a model or file from a link into ComfyUI's models folder (asked from the portal)."""
    try:
        return remote.fetch(body.get("url", ""), body.get("folder", ""), body.get("name", ""))
    except ValueError as e:
        _fail(e)


@app.post("/api/system/agent")
def system_agent(body: dict):
    """Carry out the owner's request with this machine's own AI (asked from the portal)."""
    try:
        return remote.agent(body.get("prompt", ""))
    except Exception as e:
        _fail(e)


@app.get("/api/alive")
def api_alive():
    """Answered through the app's request threads, like every other page: the keeper (app/guard.py) and the app's own
    watch (app/hangwatch.py) ask it to know the app still answers."""
    return {"ok": True}


@app.get("/api/peer")
def api_peer():
    """What this machine says about itself to the owner's other machines (app/peers.py)."""
    from . import peers

    return peers.card()


@app.get("/api/peers")
def api_peers(fresh: int = 0):
    """The owner's machines around: found on his Tailscale network, each asked directly."""
    from . import peers, tailnet

    st = tailnet.status()
    note = "" if st["online"] else "Máy này chưa vào mạng Tailscale nên không thấy máy nào khác." if st["installed"] else "Máy này chưa cài Tailscale nên không thấy máy nào khác."
    return {"me": {**peers.card(), "ip": st["ip"], "dns": st["name"]}, "machines": peers.scan(force=bool(fresh)) if st["online"] else [], "note": note}


@app.post("/api/peers/tell")
def api_peers_tell(body: dict):
    """Send a request to the AI on another of the owner's machines (it runs commands there)."""
    from . import peers

    try:
        return peers.tell(str(body.get("url") or ""), str(body.get("prompt") or ""))
    except ValueError as e:
        _fail(e)


@app.get("/api/peer/stats")
def api_peer_stats():
    """This machine's numbers for another of the owner's machines (its home page's machines board)."""
    from . import peers, remote

    return {**peers.card(), "stats": remote.snapshot(), "doing": peers.doing()}


@app.get("/api/peers/board")
def api_peers_board():
    """This machine and every one around with its numbers (the home page)."""
    from . import peers

    return {"machines": peers.board_cached()}


@app.post("/api/peer/lease")
def api_peer_lease(body: dict):
    """Another of the owner's machines asks to borrow this one's card (1 h auto, or multi-hour when manual=True)."""
    from . import peers

    try:
        return peers.grant(str(body.get("who") or ""), float(body.get("minutes") or 60), manual=bool(body.get("manual")))
    except ValueError as e:
        _fail(e, 409)


@app.post("/api/peer/release")
def api_peer_release(body: dict):
    """The borrower returns this machine early."""
    from . import peers

    try:
        return peers.release_lender(str(body.get("who") or ""))
    except ValueError as e:
        _fail(e, 409)


# Work another of the owner's machines sends here (app/peerjob.py): the rented GPU's protocol under /api/peer/gpu
def _peer_who(request: Request) -> str:
    who = str(request.headers.get("x-vf-peer") or "").strip()
    if not who:
        raise HTTPException(403, "Chỉ máy khác của chủ kênh mới gửi việc ở đây (thiếu X-VF-Peer).")
    return who


def _peer_job(request: Request, jid: str) -> dict:
    from . import peerjob

    who = _peer_who(request)
    j = peerjob.STORE.get(jid)
    if not j or j["who"] != who:
        raise HTTPException(404, "Không có việc này.")
    return j


@app.get("/api/peer/preflight")
def peer_preflight(step: str, cfg: str = "{}"):
    """What this machine lacks to run a step for another of the owner's machines (preflight_steps.lender). Read-only."""
    from . import preflight_steps

    try:
        c = json.loads(cfg or "{}")
    except ValueError:
        c = {}
    if step not in preflight_steps.STEPS:
        raise HTTPException(404, "Không có bước này.")
    return {"machine": preflight_steps.machine_name(), "problems": preflight_steps.lender(step, c if isinstance(c, dict) else {})}


@app.api_route("/api/peer/gpu/blobs/{sha}", methods=["HEAD"])
def peer_blob_head(sha: str, request: Request):
    from . import peerjob

    _peer_who(request)
    return Response(status_code=200 if peerjob.has_blob(sha) else 404)


@app.post("/api/peer/gpu/blobs/missing")
def peer_blobs_missing(body: dict, request: Request):
    """Which of the borrower's files this machine lacks, in one question (a render's hundreds of files)."""
    from . import peerjob

    _peer_who(request)
    shas = [str(x) for x in (body.get("shas") or [])][:20000]
    return {"missing": [s for s in shas if not peerjob.has_blob(s)]}


@app.put("/api/peer/gpu/blobs/{sha}")
async def peer_blob_put(sha: str, request: Request):
    from . import peerjob

    who = _peer_who(request)
    try:
        peerjob.admit(who)
        n = peerjob.put_blob(sha, [await request.body()])
    except peerjob.Refused as e:
        raise HTTPException(409, str(e)) from None
    except peerjob.JobError as e:
        raise HTTPException(400, str(e)) from None
    return {"ok": True, "bytes": n}


@app.post("/api/peer/gpu/jobs/{kind}")
def peer_job_submit(kind: str, body: dict, request: Request):
    from . import peerjob

    who = _peer_who(request)
    try:
        peerjob.admit(who)
        j = peerjob.STORE.submit(kind, body, who)
    except peerjob.Refused as e:
        raise HTTPException(409, str(e)) from None
    except KeyError:
        raise HTTPException(404, f"Máy này không làm việc loại {kind}.") from None
    except peerjob.JobError as e:
        raise HTTPException(400, str(e)) from None
    return {"id": j["id"]}


@app.get("/api/peer/gpu/jobs/{jid}")
def peer_job_view(jid: str, request: Request):
    from . import peerjob

    _peer_job(request, jid)
    return peerjob.STORE.view(jid)


@app.get("/api/peer/gpu/jobs/{jid}/files/{name}")
def peer_job_file(jid: str, name: str, request: Request):
    from . import peerjob

    _peer_job(request, jid)
    f = peerjob.STORE.file(jid, name)
    if not f:
        raise HTTPException(404, "Không có file này.")
    return FileResponse(f)


@app.delete("/api/peer/gpu/jobs/{jid}")
def peer_job_drop(jid: str, request: Request):
    from . import peerjob

    _peer_job(request, jid)
    return {"ok": peerjob.STORE.drop(jid)}


@app.get("/api/peer/gpu/keys/job/{key}")
def peer_job_by_key(key: str, request: Request):
    from . import peerjob

    j = peerjob.STORE.by_key(key, _peer_who(request))
    if not j:
        raise HTTPException(404, "Không có việc nào với khoá này.")
    return {"id": j["id"]}


@app.post("/api/peers/send")
def api_peers_send(body: dict):
    """Send one of this machine's channels (settings, characters, book plan; no videos, no logins) to a machine around."""
    from . import peers

    try:
        return peers.send_channel(int(body.get("channel_id") or 0), str(body.get("url") or ""))
    except ValueError as e:
        _fail(e)


@app.post("/api/peers/channel")
def api_peers_channel(body: dict):
    """A channel another of the owner's machines sends here (refused while "Nhận lệnh từ máy khác" is off)."""
    from . import peers

    try:
        return peers.take_channel(body)
    except ValueError as e:
        _fail(e)


@app.get("/api/system/tailscale")
def system_tailscale():
    from . import tailnet

    return tailnet.status()


@app.post("/api/system/tailscale")
def system_tailscale_join(body: dict):
    """Join the owner's Tailscale network with the key typed in the portal (used once, kept nowhere)."""
    from . import tailnet

    try:
        return tailnet.join(str(body.get("key") or ""))
    except ValueError as e:
        _fail(e)


@app.post("/api/system/install/{key}")
def system_install(key: str):
    try:
        return system.run_installer(key)
    except KeyError:
        raise HTTPException(404)


@app.get("/api/faces")
def faces_status():
    return faces.status()


@app.post("/api/faces/start")
def faces_start():
    config.save_settings({"local_faces_auto": True, "local_faces_state": ""})
    faces.plan(fresh=True)
    return faces.start()


@app.post("/api/faces/token")
def faces_token(body: dict):
    try:
        return faces.save_token(str(body.get("token") or ""))
    except ValueError as e:
        _fail(e)


@app.post("/api/faces/skip")
def faces_skip(body: dict):
    """Skipping the recommended setup takes the owner typing 'tôi chấp nhận' on the page."""
    import unicodedata

    if unicodedata.normalize("NFC", str(body.get("confirm") or "")).strip().lower() != unicodedata.normalize("NFC", "tôi chấp nhận"):
        raise HTTPException(400, 'Cần gõ đúng "tôi chấp nhận" để bỏ qua.')
    config.save_settings({"local_faces_auto": False, "local_faces_state": "skipped", "local_faces_msg": "Chủ máy đã chọn bỏ qua cấu hình đề xuất."})
    return {"ok": True}


@app.get("/api/faces/test/{name}")
def faces_test_image(name: str):
    p = faces.TEST_DIR / name
    if not re.fullmatch(r"[\w.-]+\.png", name) or not p.exists():
        raise HTTPException(404)
    return FileResponse(p, headers={"Cache-Control": "no-store"})


@app.post("/api/system/comfy/{action}")
def comfy_action(action: str):
    try:
        comfy.start() if action == "start" else comfy.stop()
    except Exception as e:
        _fail(e)
    return {"ok": True}


def _me(request: Request) -> dict | None:
    u = getattr(request.state, "user", None)
    if not u:
        return None
    return {k: u.get(k) for k in ("email", "name", "picture", "role", "channels", "themes", "modes")}


def _mine(request: Request, cid: int) -> bool:
    u = getattr(request.state, "user", None)
    return not u or u.get("role") == "owner" or cid in (u.get("channels") or [])


@app.get("/api/channels/{cid}/charts")
def channel_charts(cid: int):
    """The channel's last 28 days from YouTube Analytics (asked at most every 10 minutes)."""
    if not db.get_channel(cid):
        _fail(KeyError("Không có kênh này"), 404)
    hit = _CHARTS.get(cid)
    if hit and time.time() - hit[0] < 600:
        return hit[1]
    try:
        data = youtube.charts(cid)
    except Exception as e:  # noqa: BLE001 - said on the page
        _fail(ValueError(str(e)))
    _CHARTS[cid] = (time.time(), data)
    return data


_CHARTS: dict = {}


@app.get("/api/usage")
def usage_page():
    """Everything the app has used: AI tokens per AI (Claude Code, Claude API, Codex), calls and money per API, hours
    and money of rented GPUs, and the token/time summary by today, this month and in all."""
    from . import rent
    try:
        gpu = rent.totals()
    except Exception:  # noqa: BLE001 - no rentals yet
        gpu = {"all": {"n": 0, "hours": 0, "cost": 0}, "month": {"n": 0, "hours": 0, "cost": 0}}
    return {"summary": _usage_summary(), "spend": _spend_view(), "gpu": gpu}


@app.get("/api/models")
def models_list(where: str = "local"):
    """The model files a factory can use: on this machine (ComfyUI's models folder) or on the rented GPU (what has been
    pushed to R2's vf-models), grouped by their folder."""
    files: list[dict] = []
    if where == "rent":
        from . import r2
        try:
            files = r2.model_files()
        except Exception as e:  # noqa: BLE001 - shown on the page
            return {"where": where, "files": [], "error": f"Không đọc được R2: {e}"[:300]}
        if not files and not config.get("gpu_r2_key_id"):
            return {"where": where, "files": [], "error": "Chưa có khoá R2 chỉ đọc (Cài đặt › Cloudflare R2)."}
    else:
        from .setup import comfy as _comfy
        root = _comfy.models_dir()
        if root.is_dir():
            for f in root.rglob("*"):
                if f.is_file() and f.suffix.lower() in (".safetensors", ".ckpt", ".pt", ".pth", ".gguf", ".bin", ".onnx", ".sft"):
                    files.append({"key": f.relative_to(root).as_posix(), "size": f.stat().st_size})
        if not files:
            return {"where": where, "files": [], "error": "Máy này chưa có model nào trong ComfyUI." if root.is_dir() else "Máy này chưa cài ComfyUI."}
    files.sort(key=lambda x: x["key"])
    return {"where": where, "files": [{**f, "group": f["key"].split("/")[0] if "/" in f["key"] else ""} for f in files]}


@app.get("/api/auth/me")
def auth_me(request: Request):
    u = accounts.user_for(request.cookies.get("vf_session"))
    try:
        accounts._client(); ready = True
    except ValueError:
        ready = False
    return {"enabled": accounts.enabled(), "me": {k: u.get(k) for k in ("email", "name", "picture", "role", "channels", "themes", "modes")} if u else None, "client": ready}


@app.get("/api/auth/google")
def auth_google(request: Request):
    from fastapi.responses import RedirectResponse
    try:
        return RedirectResponse(accounts.start(f"{request.url.scheme}://{request.headers.get('host')}"))
    except ValueError as e:
        return HTMLResponse(f"<p>{e}</p><p><a href='/'>Quay lại</a></p>", status_code=400)


@app.get("/api/auth/google/callback")
def auth_google_back(request: Request, state: str = "", code: str = "", error: str = ""):
    from fastapi.responses import RedirectResponse
    import html as _html
    if state in youtube._pending:   # a YouTube channel connected from another machine (same Web client, same return)
        return HTMLResponse(yt_callback(state, code, error))
    if error or not code:
        return RedirectResponse("/#/login?err=" + urllib.parse.quote(error or "Đã huỷ đăng nhập."))
    try:
        token = accounts.finish(state, code)
    except Exception as e:  # noqa: BLE001 - refused, expired, or Google said no: shown on the sign-in page
        return RedirectResponse("/#/login?err=" + urllib.parse.quote(str(e)[:200]))
    r = RedirectResponse("/")
    r.set_cookie("vf_session", token, max_age=accounts.SESSION_DAYS * 86400, httponly=True, samesite="lax")
    return r


@app.post("/api/auth/password")
def auth_password(body: dict, request: Request):
    try:
        token = accounts.password_login(str(body.get("user") or ""), str(body.get("password") or ""), request.client.host if request.client else "")
    except PermissionError as e:
        _fail(ValueError(str(e)), 401)
    r = JSONResponse({"ok": True})
    r.set_cookie("vf_session", token, max_age=accounts.SESSION_DAYS * 86400, httponly=True, samesite="lax")
    return r


@app.post("/api/auth/password/set")
def auth_password_set(body: dict, request: Request):
    """The owner sets (or changes) a name-and-password account; asked from this machine or by the signed-in owner."""
    me = accounts.user_for(request.cookies.get("vf_session"))
    if not ((_is_local(request) and not accounts.enabled()) or (me and me.get("role") == "owner")):
        _fail(ValueError("Chỉ admin tổng đổi được mật khẩu."), 403)
    try:
        accounts.set_password(str(body.get("user") or "admin"), str(body.get("password") or ""))
    except ValueError as e:
        _fail(e)
    return {"ok": True}


@app.post("/api/auth/logout")
def auth_logout(request: Request):
    accounts.logout(request.cookies.get("vf_session"))
    r = JSONResponse({"ok": True})
    r.delete_cookie("vf_session")
    return r


@app.get("/api/accounts")
def accounts_list(request: Request):
    return accounts.view(getattr(request.state, "user", None))


@app.put("/api/accounts/{email}")
def accounts_save(email: str, body: dict):
    try:
        accounts.save_user(email, body or {})
    except ValueError as e:
        raise HTTPException(400, str(e))
    return {"ok": True}


@app.delete("/api/accounts/{email}")
def accounts_remove(email: str):
    try:
        accounts.remove_user(email)
    except ValueError as e:
        raise HTTPException(400, str(e))
    return {"ok": True}


@app.get("/")
def index():
    p = STATIC / "index_legacy.html"
    return FileResponse(p if p.exists() else STATIC / "index.html", headers={"Cache-Control": "no-store"})


@app.get("/legacy")
def index_legacy():
    p = STATIC / "index_legacy.html"
    return FileResponse(p if p.exists() else STATIC / "index.html", headers={"Cache-Control": "no-store"})


@app.get("/v2")
def index_v2():
    return FileResponse(STATIC / "index.html", headers={"Cache-Control": "no-store"})


from . import studio_api as _studio_api   # noqa: E402 - Studio v2 APIs + Chrome Extension bridge
from . import timeline_api as _timeline_api   # noqa: E402 - the timeline page and its API (/timeline/<video>)
from . import mcp_api as _mcp_api   # noqa: E402 - MCP Streamable HTTP endpoint (/mcp + /api/mcp/info)
from . import shorts_api as _shorts_api   # noqa: E402 - the "Tạo Short" page (app/shortmaker.py)

app.include_router(_studio_api.router)
app.include_router(_timeline_api.router)
app.include_router(_mcp_api.router)
app.include_router(_shorts_api.router)
app.mount("/static", StaticFiles(directory=STATIC), name="static")


# The owner's theme library (the portal's "Kho hình theo theme", brought to this machine): media.json holds, for each
# look (full = セクシー, calm = まったり, funny = おもしろ) and each place, the pictures and clips to show
# ({theme: {slot: {items: [{src, kind, poster?}]}}, _gone: {..: src}}); the owner's own files sit beside it.
(config.DATA / "media").mkdir(parents=True, exist_ok=True)


@app.get("/api/media")
def media_library():
    f = config.DATA / "media" / "media.json"
    try:
        return json.loads(f.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


app.mount("/media", StaticFiles(directory=config.DATA / "media"), name="media")
