"""Facebook Page: connect, upload a video, read its numbers and comments, reply as the Page.

Plain Graph API calls (no SDK). One Page per channel; what is needed to act as that Page is kept in
data/facebook.json on this machine: the Page id and name, the Page access token (does not expire when it
comes from a long-lived login) and the owner's login token (about 60 days; only the ads need it).

Connecting: with a Meta app's id and secret (Settings) the owner logs in in the browser and picks the Page;
without them a token copied from Meta's tools can be pasted.
"""
from __future__ import annotations

import json
import secrets
import time
import urllib.error
import urllib.parse
import urllib.request
import uuid
from pathlib import Path

from .. import config, db
from . import fb_guard

VERSION = "v27.0"
PAGE_SCOPES = ["pages_show_list", "pages_read_engagement", "pages_manage_posts", "pages_read_user_content", "pages_manage_engagement",
               "read_insights"]
ADS_SCOPES = ["ads_management", "ads_read", "pages_manage_ads"]
SCOPES = PAGE_SCOPES + ADS_SCOPES


def scopes_for(cid: int) -> list[str]:
    """What the login asks for: the Page's permissions, and the ads' only for a channel that boosts (an ad account set or
    boosting on). A Meta app made for the "Manage everything on your Page" use case has no ads permissions, and asking
    for them fails the whole login with "Invalid Scopes" (owner, 2026-12-13)."""
    cfg = (db.get_channel(cid) or {}).get("config") or {}
    ads = bool(str(cfg.get("fb_ad_account") or "").strip()) or str(cfg.get("fb_boost") or "off") != "off"
    return PAGE_SCOPES + (ADS_SCOPES if ads else [])
_pending: dict[str, dict] = {}  # login state -> {"cid", "at", "user_token", "expires", "pages"}


class FacebookError(RuntimeError):
    def __init__(self, msg: str, code: int = 0, subcode: int = 0):
        super().__init__(msg)
        self.code, self.subcode = code, subcode


def _held(e: Exception) -> FacebookError:
    """The guard's refusal as a FacebookError that still says when it may go (jobs.publish_facebook waits for it)."""
    err = FacebookError(str(e), -1)
    err.until = float(getattr(e, "until", 0) or 0)
    return err


def _base(video: bool = False) -> str:
    """Where the Graph API lives. `fb_graph_url` (Settings file) replaces it, for testing."""
    custom = str(config.get("fb_graph_url") or "").rstrip("/")
    return custom or f"https://{'graph-video' if video else 'graph'}.facebook.com/{VERSION}"


def _cid_of(token: str):
    """Which channel's Page a token is (for the guard's per-Page counts); None for a login token."""
    for k, v in _all().items():
        if token and v.get("token") == token:
            return int(k) if str(k).isdigit() else k
    return None


def call(method: str, path: str, params: dict | None = None, token: str = "", files: dict | None = None, video: bool = False, timeout: float = 120,
         kind: str = "", cid=None) -> dict:
    """One Graph API call -> the decoded answer. `files`: {field: (file name, bytes)} sends multipart.
    Every call passes fb_guard: `kind` (read, write, publish, delete, engage; part = a piece of an upload already let in)
    picks the limit, a refusal raises FacebookError, and an answer that says blocked stops every later call."""
    if token.startswith("@remote:"):  # the login lives on the AI machine: it makes the call
        from .. import cloud, social

        _, which, key = token.split(":", 2)
        if files:
            raise FacebookError("Việc này phải làm trên máy AI (máy giữ đăng nhập Facebook).")
        try:
            return social.remote("fb_call", key=key, which=which, method=method, path=path, params=params or {}, video=video)
        except cloud.ServiceError as e:
            raise FacebookError(str(e)) from e
    kind = kind or ("read" if method == "GET" else "write")
    cid = cid if cid is not None else _cid_of(token)
    what = f"{method} {path.split('?')[0]}"
    try:
        if kind == "part":
            fb_guard.check(cid)
        else:
            fb_guard.acquire(cid, kind, what)
    except fb_guard.Refused as e:
        raise _held(e) from e
    try:
        out, headers = _send(method, path, params, token, files, video, timeout)
    except FacebookError as e:
        fb_guard.result(cid, kind, what, False, str(e), e.code, e.subcode)
        raise
    fb_guard.result(cid, kind, what, True, usage=fb_guard.usage_of(headers))
    return out


def _send(method: str, path: str, params: dict | None, token: str, files: dict | None, video: bool, timeout: float) -> tuple[dict, dict]:
    params = {k: (json.dumps(v) if isinstance(v, (dict, list, bool)) else str(v)) for k, v in (params or {}).items() if v is not None}
    if token:
        params["access_token"] = token
    url = f"{_base(video)}/{path.lstrip('/')}"
    data, headers = None, {"User-Agent": "VideoFactory"}
    if method == "GET":
        url += ("&" if "?" in url else "?") + urllib.parse.urlencode(params)
    elif files:
        boundary = uuid.uuid4().hex
        parts = []
        for k, v in params.items():
            parts.append(f"--{boundary}\r\nContent-Disposition: form-data; name=\"{k}\"\r\n\r\n{v}\r\n".encode())
        for k, (name, blob) in files.items():
            parts.append(f"--{boundary}\r\nContent-Disposition: form-data; name=\"{k}\"; filename=\"{name}\"\r\nContent-Type: application/octet-stream\r\n\r\n".encode() + blob + b"\r\n")
        data = b"".join(parts) + f"--{boundary}--\r\n".encode()
        headers["Content-Type"] = f"multipart/form-data; boundary={boundary}"
    else:
        data = urllib.parse.urlencode(params).encode()
    req = urllib.request.Request(url, data=data, method=method, headers=headers)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            raw, headers = r.read(), dict(r.headers.items())
    except urllib.error.HTTPError as e:
        raw = e.read()
        try:
            err = json.loads(raw)["error"]
        except Exception:  # noqa: BLE001
            raise FacebookError(f"Facebook trả lỗi HTTP {e.code}.") from e
        raise FacebookError(_explain(err), int(err.get("code") or 0), int(err.get("error_subcode") or 0)) from e
    except (urllib.error.URLError, OSError) as e:
        raise FacebookError(f"Không kết nối được tới Facebook: {e}") from e
    try:
        return json.loads(raw), headers
    except ValueError as e:
        raise FacebookError("Facebook trả về dữ liệu không đọc được.") from e


def _explain(err: dict) -> str:
    code = int(err.get("code") or 0)
    text = err.get("error_user_msg") or err.get("message") or "lỗi không rõ"
    if code == 190:
        return f"Đăng nhập Facebook đã hết hạn hoặc bị thu hồi, hãy kết nối lại Trang ({text})."
    if code == 10 or 200 <= code <= 299 or code == 283:
        return f"Facebook từ chối vì thiếu quyền ({text}). Kết nối lại và đồng ý đủ các quyền được hỏi."
    if code in (4, 17, 32, 613, 341, 80000, 80001, 80004):
        return f"Facebook đang giới hạn số lượt gọi, thử lại sau ít phút ({text})."
    if code == 368:
        return f"Facebook tạm chặn hành động này ({text})."
    return f"{text} (mã {code})"


# ---------------------------------------------------------------- what is stored
def _file() -> Path:
    return config.DATA / "facebook.json"


def _all() -> dict:
    try:
        return json.loads(_file().read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def page(cid: int) -> dict | None:
    """{"page_id", "page_name", "token", "user_token", "user_expires"} of the Page connected to a channel."""
    p = _all().get(str(cid))
    if p and p.get("token"):
        return p
    from .. import social

    from .. import cloud

    kept = cloud.server_login(social.key_of(cid), "facebook")  # an AI machine paired with the portal: the login kept on the server
    if isinstance(kept, dict) and kept.get("token"):
        return kept
    r = social.remote_login(cid, "facebook")  # a GPU-only worker: the AI machine holds the login and makes the calls
    if r:
        key = social.key_of(cid)
        return {"page_id": r.get("page_id", ""), "page_name": r.get("facebook", ""), "token": f"@remote:page:{key}",
                "user_token": f"@remote:user:{key}" if r.get("ads_days") else "", "user_expires": time.time() + float(r.get("ads_days") or 0) * 86400}
    return p


def info(cid: int) -> dict:
    """What the screen may know: never a token."""
    p = page(cid) or {}
    left = float(p.get("user_expires") or 0) - time.time()
    return {"connected": bool(p.get("token")), "page_id": p.get("page_id", ""), "page_name": p.get("page_name", ""),
            "ads_ready": bool(p.get("user_token")) and left > 0, "ads_days_left": max(0, int(left // 86400)) if p.get("user_token") else 0}


def _store(cid: int, entry: dict | None) -> None:
    data = _all()
    if entry is None:
        data.pop(str(cid), None)
    else:
        data[str(cid)] = entry
    tmp = _file().with_suffix(".tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8")
    tmp.replace(_file())


def disconnect(cid: int) -> None:
    _store(cid, None)


def _need(cid: int) -> dict:
    p = page(cid)
    if not p or not p.get("token"):
        raise FacebookError("Kênh này chưa kết nối Trang Facebook.")
    return p


# ---------------------------------------------------------------- connecting
def _redirect() -> str:
    return f"http://localhost:{int(config.get('port') or 8765)}/api/facebook/callback"


def auth_url(cid: int) -> str:
    app_id = str(config.get("fb_app_id") or "").strip()
    if not app_id or not config.get("fb_app_secret"):
        raise FacebookError("Chưa nhập App ID và App Secret của ứng dụng Meta (trang Cài đặt), hoặc dùng cách dán token.")
    state = secrets.token_urlsafe(18)
    _pending[state] = {"cid": cid, "at": time.time()}
    q = urllib.parse.urlencode({"client_id": app_id, "redirect_uri": _redirect(), "state": state, "scope": ",".join(scopes_for(cid)), "response_type": "code"})
    return f"https://www.facebook.com/{VERSION}/dialog/oauth?{q}"


def _long_lived(user_token: str) -> tuple[str, float]:
    """A login token that lasts about 60 days (needs the app's secret). Falls back to the token as given."""
    app_id, secret = str(config.get("fb_app_id") or "").strip(), str(config.get("fb_app_secret") or "").strip()
    if not app_id or not secret:
        return user_token, time.time() + 3600
    got = call("GET", "oauth/access_token", {"grant_type": "fb_exchange_token", "client_id": app_id, "client_secret": secret, "fb_exchange_token": user_token})
    return got["access_token"], time.time() + float(got.get("expires_in") or 60 * 86400)


def _pages(user_token: str) -> list[dict]:
    got = call("GET", "me/accounts", {"fields": "id,name,access_token,tasks", "limit": 100}, user_token)
    pages = [{"id": p["id"], "name": p.get("name", ""), "token": p.get("access_token", "")} for p in got.get("data") or [] if p.get("access_token")]
    return pages or _granted_pages(user_token)


def _granted_pages(user_token: str) -> list[dict]:
    """The Pages picked in a Facebook Login for Business: me/accounts can come back empty there (a Page held by a
    business portfolio, 2026-12-13), while the token's granular scopes still name the Pages it was given (target_ids);
    each one's own token is then asked for by its id."""
    app_id, secret = str(config.get("fb_app_id") or "").strip(), str(config.get("fb_app_secret") or "").strip()
    if not app_id or not secret:
        return []
    info = call("GET", "debug_token", {"input_token": user_token}, f"{app_id}|{secret}").get("data") or {}
    ids: list[str] = []
    for g in info.get("granular_scopes") or []:
        if str(g.get("scope", "")).startswith("pages_"):
            ids += [str(t) for t in g.get("target_ids") or [] if str(t) not in ids]
    out = []
    for pid in ids:
        try:
            p = call("GET", pid, {"fields": "id,name,access_token"}, user_token)
        except FacebookError:
            continue
        if p.get("access_token"):
            out.append({"id": str(p["id"]), "name": p.get("name", ""), "token": p["access_token"]})
    return out


def finish_auth(state: str, code: str) -> dict:
    """After the login redirect: returns {"connected": name} or {"choose": [{"id","name"}], "state"}."""
    pend = _pending.get(state)
    if not pend or time.time() - pend["at"] > 1800:
        raise FacebookError("Phiên đăng nhập đã hết hạn, hãy bấm Kết nối lại.")
    fb_guard.clear("chủ kênh đăng nhập lại")   # the owner logs in again on purpose: Facebook gets another try
    got = call("GET", "oauth/access_token", {"client_id": str(config.get("fb_app_id")).strip(), "client_secret": str(config.get("fb_app_secret")).strip(), "redirect_uri": _redirect(), "code": code})
    user_token, expires = _long_lived(got["access_token"])
    pages = _pages(user_token)
    if not pages:
        raise FacebookError("Tài khoản này không quản lý Trang nào (hoặc bạn chưa chọn Trang ở bước cấp quyền).")
    pend.update(user_token=user_token, expires=expires, pages=pages)
    if len(pages) == 1:
        return {"connected": pick(state, pages[0]["id"])}
    return {"choose": [{"id": p["id"], "name": p["name"]} for p in pages], "state": state}


def pick(state: str, page_id: str) -> str:
    pend = _pending.get(state) or {}
    p = next((x for x in pend.get("pages") or [] if x["id"] == page_id), None)
    if not p:
        raise FacebookError("Không tìm thấy Trang đã chọn, hãy kết nối lại.")
    _store(pend["cid"], {"page_id": p["id"], "page_name": p["name"], "token": p["token"], "user_token": pend["user_token"], "user_expires": pend["expires"]})
    _pending.pop(state, None)
    return p["name"]


def connect_token(cid: int, token: str, page_id: str = "") -> dict:
    """Connect with a pasted token: a login token (its Pages are listed) or a Page token.
    Returns {"connected": name} or {"choose": [...]} when the login manages several Pages."""
    token = token.strip()
    if len(token) < 30:
        raise FacebookError("Token không đúng dạng.")
    fb_guard.clear("chủ kênh dán token mới")
    try:
        user_token, expires = _long_lived(token)
        pages = _pages(user_token)
    except FacebookError:
        pages = []
    if pages:
        p = next((x for x in pages if x["id"] == page_id), None) if page_id else (pages[0] if len(pages) == 1 else None)
        if not p:
            return {"choose": [{"id": x["id"], "name": x["name"]} for x in pages]}
        _store(cid, {"page_id": p["id"], "page_name": p["name"], "token": p["token"], "user_token": user_token, "user_expires": expires})
        return {"connected": p["name"]}
    me = call("GET", "me", {"fields": "id,name"}, token)  # a Page token answers with the Page itself
    _store(cid, {"page_id": me["id"], "page_name": me.get("name", ""), "token": token, "user_token": "", "user_expires": 0})
    return {"connected": me.get("name", "")}


# ---------------------------------------------------------------- video
CHUNK = 8 * 1024 * 1024


def with_title(title: str, description: str) -> str:
    """The post's words, the video's name on the first line: Facebook shows a Page's video as a Reel, which hides its
    title and shows only the description (owner, 2026-12-22: "title của 143 trên fb k thấy")."""
    title, description = " ".join(str(title or "").split()), str(description or "").strip()
    if not title or " ".join(description.split())[: len(title)].lower() == title.lower():
        return description
    return f"{title}\n\n{description}".strip()


def upload(cid: int, video: Path, title: str, description: str, thumbnail: Path | None = None, publish_at: str | None = None, log=print, tick=lambda f: None) -> dict:
    """Upload a finished video to the Page in pieces. Returns {"video_id", "post_id", "url"}."""
    p = _need(cid)
    if p["token"].startswith("@remote:"):  # the AI machine holds the Page: the video goes to it through Storage
        from .. import cloud, social

        log("Chuyển video sang máy AI để đăng lên Facebook...")
        names = {"video": cloud.put_file(video), "thumb": cloud.put_file(thumbnail) if thumbnail and thumbnail.exists() else "", "srt": ""}
        try:
            return social.remote("fb_upload", 3 * 3600, key=social.key_of(cid), files=names, title=title, description=description, publish_at=publish_at)
        except cloud.ServiceError as e:
            raise FacebookError(str(e)) from e
        finally:
            for n in names.values():
                if n:
                    cloud.drop_file(n)
    size = video.stat().st_size
    try:
        fb_guard.acquire(cid, "publish", f"video {title[:80]}")
    except fb_guard.Refused as e:
        raise _held(e) from e
    start = call("POST", f"{p['page_id']}/videos", {"upload_phase": "start", "file_size": size}, p["token"], video=True, kind="part", cid=cid)
    session, vid = start["upload_session_id"], start.get("video_id", "")
    a, b = int(start["start_offset"]), int(start["end_offset"])
    with open(video, "rb") as f:
        while a < b:
            f.seek(a)
            blob = f.read(b - a)
            for attempt in range(4):  # a dropped connection repeats the same piece
                try:
                    got = call("POST", f"{p['page_id']}/videos", {"upload_phase": "transfer", "upload_session_id": session, "start_offset": a}, p["token"], files={"video_file_chunk": ("chunk.mp4", blob)}, video=True, timeout=600, kind="part", cid=cid)
                    break
                except FacebookError as e:
                    if attempt == 3 or e.code:
                        raise
                    time.sleep(3 * (attempt + 1))
            a, b = int(got["start_offset"]), int(got["end_offset"])
            tick(min(0.97, a / max(1, size)))
    fin = {"upload_phase": "finish", "upload_session_id": session, "title": title[:250], "description": with_title(title, description)[:5000]}
    if publish_at:  # ISO time in UTC: Facebook publishes it by itself (10 minutes to 6 months ahead)
        import datetime as dt

        when = dt.datetime.fromisoformat(publish_at.replace("Z", "+00:00")).timestamp()
        if when - time.time() > 11 * 60:
            fin.update(published=False, scheduled_publish_time=int(when))
    files = {"thumb": (thumbnail.name, thumbnail.read_bytes())} if thumbnail and thumbnail.exists() else None
    done = call("POST", f"{p['page_id']}/videos", fin, p["token"], files=files, video=True, timeout=300, kind="part", cid=cid)
    if done.get("success") is False:
        raise FacebookError("Facebook không nhận video (bước hoàn tất).")
    vid = str(done.get("video_id") or done.get("id") or vid)
    if not vid:
        raise FacebookError("Facebook không trả về mã video.")
    tick(1.0)
    out = {"video_id": vid, "post_id": "", "url": f"https://www.facebook.com/{p['page_id']}/videos/{vid}", "at": time.time()}
    out.update(locate(cid, vid))
    return out


def upload_reel(cid: int, video: Path, description: str, log=print, tick=lambda f: None) -> dict:
    """A tall video (9:16, 3-90 s) posted as a Reel of the Page, the Reels Publishing API's three steps: start (a video
    id), the file to rupload.facebook.com in one piece, finish with video_state PUBLISHED. Returns {"video_id", "url"}."""
    p = _need(cid)
    if p["token"].startswith("@remote:"):
        raise FacebookError("Đăng Reel phải làm trên máy giữ đăng nhập Facebook.")
    try:
        fb_guard.acquire(cid, "publish", f"reel {description[:80]}")
    except fb_guard.Refused as e:
        raise _held(e) from e
    start = call("POST", f"{p['page_id']}/video_reels", {"upload_phase": "start"}, p["token"], kind="part", cid=cid)
    vid = str(start.get("video_id") or "")
    if not vid:
        raise FacebookError("Facebook không cấp mã cho Reel.")
    log("Tải Reel lên Facebook...")
    blob = video.read_bytes()
    url = start.get("upload_url") or f"https://rupload.facebook.com/video-upload/{VERSION}/{vid}"
    req = urllib.request.Request(url, data=blob, method="POST", headers={"Authorization": f"OAuth {p['token']}", "offset": "0",
                                                                         "file_size": str(len(blob)), "User-Agent": "VideoFactory"})
    try:
        with urllib.request.urlopen(req, timeout=900) as r:
            got = json.loads(r.read() or b"{}")
    except urllib.error.HTTPError as e:
        raise FacebookError(f"Facebook không nhận file Reel (HTTP {e.code}): {e.read()[:300]!r}") from e
    except (urllib.error.URLError, OSError) as e:
        raise FacebookError(f"Không kết nối được tới Facebook: {e}") from e
    if got.get("success") is False:
        raise FacebookError("Facebook không nhận file Reel.")
    tick(0.9)
    done = call("POST", f"{p['page_id']}/video_reels", {"upload_phase": "finish", "video_id": vid, "video_state": "PUBLISHED",
                                                         "description": description[:2200]}, p["token"], timeout=300, kind="part", cid=cid)
    if done.get("success") is False:
        raise FacebookError("Facebook không đăng được Reel (bước hoàn tất).")
    tick(1.0)
    return {"video_id": vid, "url": f"https://www.facebook.com/reel/{vid}", "at": time.time()}


def locate(cid: int, video_id: str) -> dict:
    """The Page post behind a video ({"post_id", "url"}), needed for ads. The video node does not always say,
    so the documented fallbacks are tried: the conventional id, then the Page's own feed."""
    p = _need(cid)
    out = {}
    try:
        got = call("GET", video_id, {"fields": "post_id,permalink_url"}, p["token"])
        if got.get("permalink_url"):
            link = got["permalink_url"]
            out["url"] = link if link.startswith("http") else "https://www.facebook.com" + link
        if got.get("post_id"):
            pid = str(got["post_id"])
            out["post_id"] = pid if "_" in pid else f"{p['page_id']}_{pid}"
    except FacebookError:
        pass
    if not out.get("post_id"):
        try:
            cand = f"{p['page_id']}_{video_id}"
            if call("GET", cand, {"fields": "id"}, p["token"]).get("id"):
                out["post_id"] = cand
        except FacebookError:
            pass
    if not out.get("post_id"):
        try:
            feed = call("GET", f"{p['page_id']}/feed", {"fields": "id,attachments{target{id}}", "limit": 25}, p["token"])
            for post in feed.get("data") or []:
                for att in ((post.get("attachments") or {}).get("data") or []):
                    if str((att.get("target") or {}).get("id")) == str(video_id):
                        out["post_id"] = post["id"]
        except FacebookError:
            pass
    return out


def stats(cid: int, video_id: str) -> dict:
    """{"views", "likes", "comments"} of a video; a number Facebook does not give is left out."""
    p = _need(cid)
    out: dict = {}
    try:   # the video's own count, a Reel's plays included (its insights metrics come back empty for a Reel)
        got = call("GET", str(video_id), {"fields": "views"}, p["token"])
        if isinstance(got.get("views"), (int, float)):
            out["views"] = int(got["views"])
    except FacebookError:
        pass
    try:   # Graph v25 removed total_video_views_unique: asking for it failed the whole call (#100), 2026-12-16
        got = call("GET", f"{video_id}/video_insights", {"metric": "total_video_views,total_video_complete_views", "period": "lifetime"}, p["token"])
        for row in got.get("data") or []:
            val = (row.get("values") or [{}])[0].get("value")
            if isinstance(val, (int, float)):
                key = {"total_video_views": "views", "total_video_complete_views": "complete"}.get(row.get("name"), row.get("name"))
                out[key] = max(int(val), out.get(key, 0))
    except FacebookError:
        pass
    for key, edge in (("likes", "likes"), ("comments", "comments")):
        try:
            got = call("GET", f"{video_id}/{edge}", {"summary": "true", "limit": 0}, p["token"])
            out[key] = int((got.get("summary") or {}).get("total_count") or 0)
        except FacebookError:
            pass
    return out


# ---------------------------------------------------------------- comments
def comment_threads(cid: int, video_id: str, limit: int = 100) -> list[dict]:
    """Top-level comments of a video: [{id, author, text, likes, at, own, answered}] (same shape as YouTube's)."""
    import datetime as dt

    p = _need(cid)
    got = call("GET", f"{video_id}/comments", {"fields": "id,message,from,created_time,like_count,comment_count", "filter": "toplevel", "limit": min(100, limit)}, p["token"])
    out = []
    for c in got.get("data") or []:
        who = c.get("from") or {}
        answered = False
        if int(c.get("comment_count") or 0):
            try:
                sub = call("GET", f"{c['id']}/comments", {"fields": "from", "limit": 100}, p["token"])
                answered = any(str((r.get("from") or {}).get("id")) == str(p["page_id"]) for r in sub.get("data") or [])
            except FacebookError:
                answered = True  # cannot tell: do not risk answering twice
        try:
            at = dt.datetime.strptime(c.get("created_time", ""), "%Y-%m-%dT%H:%M:%S%z").timestamp()
        except ValueError:
            at = 0.0
        out.append({"id": c["id"], "author": who.get("name") or "Người xem", "text": c.get("message") or "", "likes": int(c.get("like_count") or 0),
                    "at": at, "own": str(who.get("id")) == str(p["page_id"]), "answered": answered})
    return out


def delete(cid: int, video_id: str) -> None:
    """Remove a video (and its post) from the Page for good."""
    p = _need(cid)
    try:
        call("DELETE", video_id, {}, p["token"], kind="delete", cid=cid)
    except FacebookError as e:
        if e.code == 100 and "does not exist" in str(e):
            return  # already gone
        raise


def like(cid: int, comment_id: str) -> None:
    """The Page likes a viewer's comment."""
    p = _need(cid)
    call("POST", f"{comment_id}/likes", {}, p["token"], kind="engage", cid=cid)


def reply(cid: int, comment_id: str, text: str) -> str:
    p = _need(cid)
    return str(call("POST", f"{comment_id}/comments", {"message": text}, p["token"], kind="engage", cid=cid).get("id") or "")
