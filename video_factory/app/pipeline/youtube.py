"""YouTube: one OAuth client (one Google Cloud project), one refresh token per channel."""
from __future__ import annotations

import json
import urllib.parse
import os
from pathlib import Path

from .. import config, db

os.environ.setdefault("OAUTHLIB_INSECURE_TRANSPORT", "1")  # the redirect goes to 127.0.0.1
os.environ.setdefault("OAUTHLIB_RELAX_TOKEN_SCOPE", "1")

SCOPES = [
    "https://www.googleapis.com/auth/youtube.upload",
    "https://www.googleapis.com/auth/youtube.readonly",
    "https://www.googleapis.com/auth/youtube.force-ssl",
]
ANALYTICS = "https://www.googleapis.com/auth/yt-analytics.readonly"   # asked at connect; uploads never need it
_pending: dict[str, tuple[int, object]] = {}  # state -> (channel id, flow)


class YouTubeError(RuntimeError):
    pass


def _elsewhere(channel_id: int) -> str:
    """The channel's name key when this machine has no YouTube login for it but an AI machine does."""
    if _own_token(channel_id)[0]:
        return ""
    from .. import social

    return social.key_of(channel_id) if social.remote_login(channel_id, "youtube") else ""


def _own_token(channel_id: int) -> tuple[str | None, bool]:
    """(token, from_server): this machine's YouTube login for the channel - its own, or (on an AI machine paired
    with the portal) the one kept on the server."""
    token = db.get_channel_token(channel_id)
    if token:
        return token, False
    from .. import cloud, social

    return cloud.server_login(social.key_of(channel_id), "youtube"), True


def _remote(name: str, wait: float = 600, **args):
    from .. import cloud, social

    try:
        return social.remote(name, wait, **args)
    except cloud.ServiceError as e:
        raise YouTubeError(str(e)) from e


def _client_config() -> dict:
    raw = config.get("youtube_client_secret")
    if not raw:
        raise YouTubeError("Chưa có OAuth client. Dán nội dung file client_secret.json vào trang Cài đặt.")
    try:
        data = json.loads(raw)
    except json.JSONDecodeError as e:
        raise YouTubeError("client_secret.json không phải JSON hợp lệ.") from e
    if "installed" not in data and "web" not in data:
        raise YouTubeError("client_secret.json thiếu mục 'installed' (hãy tạo OAuth client loại Desktop app).")
    return data


def _redirect() -> str:
    return f"http://127.0.0.1:{config.get('port')}/api/youtube/callback"


WEB_BACK = "/api/auth/google/callback"   # the app's Google sign-in return, registered on the Web client


def _web_client(origin: str) -> tuple[dict, str] | None:
    """The Web OAuth client (Settings: google_login_client) and its return address on `origin`, when the owner opens the
    app from another machine (its Tailscale name) and that address is registered: Google then comes back to this
    machine through Tailscale, not to the other machine's own 127.0.0.1 (2026-12-16). Same Cloud project as the
    Desktop client, so the YouTube API and consent screen are the same."""
    from urllib.parse import urlsplit

    host = (urlsplit(origin or "").hostname or "").lower()
    if not host or host in ("127.0.0.1", "localhost", "::1"):
        return None
    try:
        web = json.loads(config.get("google_login_client") or "{}").get("web") or {}
    except (ValueError, AttributeError):
        return None
    back = origin.rstrip("/") + WEB_BACK
    for url in (back, back.replace("http://", "https://", 1)):
        if web.get("client_id") and url in (web.get("redirect_uris") or []):
            return {"web": web}, url
    return None


def auth_url(channel_id: int, origin: str = "") -> str:
    """Google's sign-in page for the channel. From this machine it comes back to 127.0.0.1 (Desktop client); from
    another machine on the tailnet, to this machine's Tailscale address (Web client) when that is set up."""
    from google_auth_oauthlib.flow import Flow

    web = _web_client(origin)
    cfg, back = web or (_client_config(), _redirect())
    flow = Flow.from_client_config(cfg, scopes=SCOPES + [ANALYTICS], redirect_uri=back)   # Analytics too, for the channel's charts
    url, state = flow.authorization_url(access_type="offline", prompt="consent", include_granted_scopes="true")
    _pending[state] = (channel_id, flow)
    return url


def finish_auth(state: str, code: str) -> str:
    from googleapiclient.discovery import build

    if state not in _pending:
        raise YouTubeError("Phiên đăng nhập đã hết hạn, hãy bấm kết nối lại.")
    channel_id, flow = _pending.pop(state)
    flow.fetch_token(code=code)
    creds = flow.credentials
    yt = build("youtube", "v3", credentials=creds, cache_discovery=False)
    items = yt.channels().list(part="snippet", mine=True).execute().get("items", [])
    if not items:
        raise YouTubeError("Tài khoản vừa chọn chưa có kênh YouTube. Khi Google hỏi chọn tài khoản/kênh, hãy chọn đúng KÊNH YouTube (tên kênh), không chọn tên tài khoản cá nhân.")
    db.set_channel_token(channel_id, creds.to_json(), items[0]["id"], items[0]["snippet"]["title"])
    return items[0]["snippet"]["title"]


_told_expired: dict[str, float] = {}  # channel key -> when this machine last told the hub its login expired
TELL_EVERY = 6 * 3600


def _tell_hub_expired(channel_id: int, token: str, err: Exception) -> None:
    """A login from the server that Google refuses for good (invalid_grant): the channel is marked on the hub
    (vf/<uid>/channels/<key>/yt_expired, as the portal's own functions do), so the portal asks the owner to connect
    it again. At most once per channel every 6 hours from this machine; never when the mark is already there, when
    the server has a newer login than the one that failed (the owner just connected again), or for a channel the
    server does not have. Never raises: the upload's own error is what the video shows."""
    import time

    try:
        from google.auth.exceptions import RefreshError

        if not isinstance(err, RefreshError) or "invalid_grant" not in str(err):
            return
        from .. import cloud, social

        key = social.key_of(channel_id)
        if not key or time.time() - _told_expired.get(key, 0) < TELL_EVERY:
            return
        cfg = cloud._settings()
        q = lambda s: urllib.parse.quote(str(s), safe="")  # noqa: E731
        base = f"{cfg['url']}/vf/{q(cfg['uid'])}"
        ch = f"{base}/channels/{q(key)}"
        # a read that fails raises (below) and leaves the 6 hours unstarted: only a definite answer counts as told
        if not cloud._db("GET", f"{ch}/name") or cloud._db("GET", f"{ch}/yt_expired/at"):
            _told_expired[key] = time.time()  # not on the server, or already marked: nothing to say
            return
        vault = cloud._db("GET", f"{cfg['url']}/vfs/{q(cfg['uid'])}/ai/channels/{q(key)}/logins")
        now_yt = json.loads(json.loads(vault).get("youtube") or "{}") if isinstance(vault, str) else {}
        if now_yt.get("refresh_token") != json.loads(token).get("refresh_token"):
            _told_expired[key] = time.time()
            return  # the server holds another login now: this machine's copy is just old
        cloud._db("PUT", f"{ch}/yt_expired", {"at": cloud.SERVER_TIME, "why": str(err)[:200], "by": cloud.worker_id()[:60]})
        _told_expired[key] = time.time()
        cloud._db("PUT", f"{base}/hub/rev", cloud.now_ms())  # the portal's pages read the channels again and see the mark
    except Exception:  # noqa: BLE001 - telling the hub is a courtesy; the upload's error stands either way
        pass


def _service(channel_id: int):
    from google.auth.transport.requests import Request
    from google.oauth2.credentials import Credentials
    from googleapiclient.discovery import build

    token, from_server = _own_token(channel_id)
    if not token:
        raise YouTubeError("Kênh này chưa kết nối YouTube.")
    creds = Credentials.from_authorized_user_info(json.loads(token), SCOPES)
    if not creds.valid:
        try:
            creds.refresh(Request())
        except Exception as e:
            if from_server:
                _tell_hub_expired(channel_id, token, e)
            raise YouTubeError(f"Không làm mới được đăng nhập YouTube, hãy kết nối lại kênh ({e}).") from e
        if from_server:  # the renewed login goes back to the server, where every AI machine reads it
            from .. import handover, social

            handover.save_login(social.key_of(channel_id), youtube=creds.to_json())
        else:
            ch = db.get_channel(channel_id)
            db.set_channel_token(channel_id, creds.to_json(), ch["yt_channel_id"], ch["yt_title"])
    # every call to YouTube gives up after a while: a connection that hangs (a Short's upload once waited for hours)
    # fails, is said in the log, and can be tried again, instead of holding the step forever
    try:
        import google_auth_httplib2
        import httplib2

        h = httplib2.Http(timeout=240)
        # 308 is how YouTube says "go on with the next piece" of an upload in pieces, not a redirect: without this
        # httplib2 follows it and fails ("Redirected but the response is missing a Location: header")
        h.redirect_codes = set(h.redirect_codes) - {308}
        return build("youtube", "v3", http=google_auth_httplib2.AuthorizedHttp(creds, http=h), cache_discovery=False)
    except ImportError:
        return build("youtube", "v3", credentials=creds, cache_discovery=False)


LONG_LIMIT = 15 * 60  # what a YouTube channel that has not verified a phone number may upload


def _check_length(yt, video: Path, log=print) -> None:
    """A video over 15 minutes on a channel that may not upload long videos is refused by YouTube after the whole file
    went up ("Upload failed: Video too long"), while the upload itself looks fine. Asked first: such a video is held
    with what to do, instead of being sent and failing."""
    from ..proc import media_duration

    try:
        secs = media_duration(video)
    except Exception:  # noqa: BLE001
        return
    if secs < LONG_LIMIT - 1:
        return
    try:
        items = yt.channels().list(part="status", mine=True).execute().get("items") or []
        allowed = (items[0].get("status") or {}).get("longUploadsStatus") if items else None
    except Exception:  # noqa: BLE001 - not known: sent as before
        return
    if allowed and allowed != "allowed":
        raise YouTubeError(f"Kênh YouTube này chưa được đăng video dài hơn 15 phút (video dài {secs / 60:.0f} phút). "
                           "Chủ kênh xác minh số điện thoại tại https://www.youtube.com/verify (vài phút), rồi bấm Đăng lại.")


def _check_accepted(yt, vid: str, log=print) -> None:
    """After the upload: a video YouTube rejected (too long, a duplicate, a bad file) is said, not counted as published."""
    import time

    for _ in range(9):
        try:
            items = yt.videos().list(part="status", id=vid).execute().get("items") or []
        except Exception:  # noqa: BLE001
            return
        st = (items[0].get("status") or {}) if items else {}
        if st.get("uploadStatus") in ("rejected", "failed", "deleted"):
            why = st.get("rejectionReason") or st.get("failureReason") or st.get("uploadStatus")
            hint = " Kênh cần xác minh số điện thoại tại https://www.youtube.com/verify để đăng video dài hơn 15 phút." if why == "length" else ""
            raise YouTubeError(f"YouTube nhận file rồi từ chối video {vid} ({why}).{hint} Video hỏng trên kênh nên xoá trong YouTube Studio.")
        if st.get("uploadStatus") == "processed":
            return
        time.sleep(10)


def upload(channel_id: int, video: Path, title: str, description: str, tags: list[str], cfg: dict, publish_at: str | None, thumbnail: Path | None, srt: Path | None, log=print, tick=lambda f: None, on_warn=lambda m: None) -> str:
    key = _elsewhere(channel_id)
    if key:  # the AI machine holds the YouTube login: the video goes to it through Storage and it uploads
        from .. import cloud

        log("Chuyển video sang máy AI để đăng lên YouTube...")
        names = {"video": cloud.put_file(video), "thumb": cloud.put_file(thumbnail) if thumbnail and thumbnail.exists() else "", "srt": cloud.put_file(srt) if srt and srt.exists() else ""}
        tick(0.5)
        try:
            got = _remote("yt_upload", wait=3 * 3600, key=key, files=names, title=title, description=description, tags=tags, cfg={k: v for k, v in cfg.items() if isinstance(v, (str, int, float, bool, type(None)))}, publish_at=publish_at)
        finally:
            for n in names.values():
                if n:
                    cloud.drop_file(n)
        for w in got.get("warnings") or []:
            on_warn(w)
        tick(1.0)
        log("Máy AI đã đăng video lên YouTube.")
        return got["id"]
    from googleapiclient.errors import HttpError
    from googleapiclient.http import MediaFileUpload

    yt = _service(channel_id)
    _check_length(yt, video, log)
    # privacyStatus is always sent: when it is omitted YouTube publishes the video publicly.
    status = {
        "privacyStatus": "private" if publish_at else cfg.get("privacy", "private"),
        "selfDeclaredMadeForKids": bool(cfg.get("made_for_kids")),
        "containsSyntheticMedia": True,
    }
    if publish_at:
        status["publishAt"] = publish_at
    lang = cfg["language"]
    body = {
        "snippet": {
            "title": title[:100],
            "description": description[:4900],
            "tags": _fit_tags(tags),
            "categoryId": str(cfg.get("category_id") or "27"),
            "defaultLanguage": lang,
            "defaultAudioLanguage": lang,
        },
        "status": status,
    }
    try:
        req = yt.videos().insert(part="snippet,status", body=body, media_body=MediaFileUpload(str(video), chunksize=8 * 1024 * 1024, resumable=True))
        resp = None
        while resp is None:
            prog, resp = req.next_chunk(num_retries=5)
            if prog:
                tick(prog.progress())
        vid = resp["id"]
    except HttpError as e:
        raise YouTubeError(f"YouTube từ chối upload: {_reason(e)}") from e
    log(f"Đã upload: https://youtu.be/{vid}")
    _check_accepted(yt, vid, log)
    if thumbnail and thumbnail.exists():
        try:
            yt.thumbnails().set(videoId=vid, media_body=MediaFileUpload(str(thumbnail))).execute()
            log("Đã đặt ảnh bìa (banner) cho video.")
        except HttpError as e:
            if quota_hit(e):   # the day's quota or the thumbnail limit (#142, 2026-12-21: it was told "verify the
                # channel's phone" and the video kept YouTube's own frame, while the same channel had set #137's)
                log(f"YouTube tạm hết hạn mức ({_reason(e)[:120]}): ảnh bìa được đặt lại tự động, 30 phút một lần.")
                retry_thumbnail(channel_id, vid, thumbnail, log)
            else:
                warn = (f"Không đặt được ảnh bìa cho video ({_reason(e)}). Nếu kênh chưa xác minh số điện thoại (youtube.com/verify), "
                        "YouTube không cho đặt ảnh bìa tuỳ chỉnh: xác minh rồi bấm gửi lại ảnh bìa ở trang video.")
                log(warn)
                on_warn(warn)
        except Exception as e:  # the video itself is already up: never report the upload as failed from here on
            log(f"Không đặt được thumbnail: {e}")
            on_warn(f"Không đặt được ảnh bìa cho video: {e}. Ảnh đã có sẵn, có thể đặt thủ công trên YouTube Studio.")
    if srt and srt.exists():
        try:
            yt.captions().insert(part="snippet", body={"snippet": {"videoId": vid, "language": lang, "name": ""}}, media_body=MediaFileUpload(str(srt), mimetype="application/octet-stream")).execute()
        except HttpError as e:
            log(f"Không tải được phụ đề rời: {_reason(e)}")
        except Exception as e:
            log(f"Không tải được phụ đề rời: {e}")
    return vid


def _fit_tags(tags: list[str]) -> list[str]:
    """YouTube allows about 500 characters of tags in total."""
    out, used = [], 0
    for t in (t.strip() for t in tags):
        cost = len(t) + (2 if " " in t else 0) + 1
        if t and used + cost <= 480:
            out.append(t)
            used += cost
    return out


def update_text(channel_id: int, video_id: str, title: str, description: str, tags: list[str]) -> None:
    """Change title, description and tags of a video that is already on YouTube (everything else is kept)."""
    key = _elsewhere(channel_id)
    if key:
        return _remote("yt_update_text", key=key, video_id=video_id, title=title, description=description, tags=tags)
    yt = _service(channel_id)
    items = yt.videos().list(part="snippet", id=video_id).execute().get("items", [])
    if not items:
        raise RuntimeError("Không tìm thấy video này trên YouTube.")
    snippet = items[0]["snippet"]
    snippet.update(title=title[:100], description=description[:4900], tags=tags)
    yt.videos().update(part="snippet", body={"id": video_id, "snippet": snippet}).execute()


def follow(channel_id: int, video_id: str, old_link: str, new_link: str, publish_at: str | None, privacy: str) -> None:
    """A video that goes with another one (the Short cut from an episode) made to follow it: every link to the
    episode's earlier copy in its description points at the new copy, and it comes out when the episode does -
    private until `publish_at` when the episode is scheduled, else at the channel's privacy. Nothing else changes."""
    key = _elsewhere(channel_id)
    if key:
        return _remote("yt_follow", key=key, video_id=video_id, old_link=old_link, new_link=new_link, publish_at=publish_at, privacy=privacy)
    yt = _service(channel_id)
    items = yt.videos().list(part="snippet,status", id=video_id).execute().get("items", [])
    if not items:
        raise RuntimeError("Không tìm thấy video này trên YouTube.")
    snippet, status = items[0]["snippet"], dict(items[0].get("status") or {})
    if new_link:
        import re

        desc = str(snippet.get("description") or "")
        if old_link and old_link != new_link and old_link in desc:
            desc = desc.replace(old_link, new_link)
        elif new_link not in desc:
            # the link it carries is to a copy that is no longer the known "earlier one" (put up and taken down
            # before): the first link to a video in the description is the episode's - that one is replaced
            desc, n = re.subn(r"https://youtu\.be/[A-Za-z0-9_-]{11}", new_link, desc, count=1)
            if not n:
                desc = f"{new_link}\n\n{desc}".strip()
        snippet["description"] = desc
    new = {"privacyStatus": "private" if publish_at else privacy, "selfDeclaredMadeForKids": bool(status.get("selfDeclaredMadeForKids")),
           "containsSyntheticMedia": bool(status.get("containsSyntheticMedia", True))}
    if publish_at:
        new["publishAt"] = publish_at
    yt.videos().update(part="snippet,status", body={"id": video_id, "snippet": snippet, "status": new}).execute()


def go_public(channel_id: int, video_id: str) -> None:
    """A video that is private or waiting for its scheduled time made public now (its schedule dropped)."""
    yt = _service(channel_id)
    items = yt.videos().list(part="status", id=video_id).execute().get("items", [])
    if not items:
        raise RuntimeError("Không tìm thấy video này trên YouTube.")
    st = dict(items[0].get("status") or {})
    new = {"privacyStatus": "public", "selfDeclaredMadeForKids": bool(st.get("selfDeclaredMadeForKids")), "containsSyntheticMedia": bool(st.get("containsSyntheticMedia", True))}
    yt.videos().update(part="status", body={"id": video_id, "status": new}).execute()


def set_thumbnail(channel_id: int, video_id: str, thumbnail: Path) -> None:
    """Replace the thumbnail of a video that is already on YouTube."""
    key = _elsewhere(channel_id)
    if key:
        import base64

        return _remote("yt_thumbnail", key=key, video_id=video_id, image=base64.b64encode(thumbnail.read_bytes()).decode())
    from googleapiclient.http import MediaFileUpload

    yt = _service(channel_id)
    yt.thumbnails().set(videoId=video_id, media_body=MediaFileUpload(str(thumbnail))).execute()


def stats(channel_id: int, video_ids: list[str]) -> dict[str, dict]:
    key = _elsewhere(channel_id)
    if key:
        return _remote("yt_stats", key=key, video_ids=video_ids) if video_ids else {}
    if not video_ids:
        return {}
    yt = _service(channel_id)
    out = {}
    for i in range(0, len(video_ids), 50):
        resp = yt.videos().list(part="statistics,status", id=",".join(video_ids[i : i + 50])).execute()
        for it in resp.get("items", []):
            out[it["id"]] = {**it.get("statistics", {}), "privacy": it.get("status", {}).get("privacyStatus")}
    return out


THREAD_TURNS = 3   # how many times the channel answers inside one comment thread


def comment_threads(channel_id: int, video_id: str, limit: int = 100) -> list[dict]:
    """Top-level comments of a video, newest first: [{id, author, text, likes, at, own, answered}].
    `own`: written by the channel itself; `answered`: the channel has already replied under it.
    A viewer who writes again under the channel's reply is a comment to answer too: that latest line comes as an item
    of its own (its id is the reply's, `parent` the thread's, `context` what was said before it)."""
    key = _elsewhere(channel_id)
    if key:
        return _remote("yt_comments", key=key, video_id=video_id, limit=limit)
    from googleapiclient.errors import HttpError

    yt = _service(channel_id)
    mine = (db.get_channel(channel_id) or {}).get("yt_channel_id") or ""
    out, token = [], None
    try:
        while len(out) < limit:
            resp = yt.commentThreads().list(part="snippet,replies", videoId=video_id, order="time", maxResults=min(100, limit - len(out)), textFormat="plainText", pageToken=token).execute()
            for it in resp.get("items", []):
                top = it["snippet"]["topLevelComment"]
                sn = top["snippet"]
                author = (sn.get("authorChannelId") or {}).get("value", "")
                replies = (it.get("replies") or {}).get("comments") or []
                # more replies than the API returned inline: the channel's own, or the viewer's latest, may be among the hidden ones
                if mine and it["snippet"].get("totalReplyCount", 0) > len(replies):
                    replies = yt.comments().list(part="snippet", parentId=top["id"], maxResults=100, textFormat="plainText").execute().get("items", [])
                who = lambda r: (r["snippet"].get("authorChannelId") or {}).get("value", "")  # noqa: E731
                replies = sorted(replies, key=lambda r: r["snippet"].get("publishedAt", ""))
                ours = [r for r in replies if mine and who(r) == mine]
                answered = bool(ours)
                is_own = bool(mine) and author == mine
                out.append({"id": top["id"], "author": sn.get("authorDisplayName", ""), "text": sn.get("textDisplay", ""), "likes": sn.get("likeCount", 0),
                            "at": _epoch(sn.get("publishedAt", "")), "own": is_own, "answered": answered,
                            # the whole conversation under it, oldest first (the page shows it as a thread)
                            "replies": [{"id": r["id"], "author": r["snippet"].get("authorDisplayName", ""), "text": r["snippet"].get("textDisplay", ""),
                                         "likes": r["snippet"].get("likeCount", 0), "at": _epoch(r["snippet"].get("publishedAt", "")),
                                         "own": bool(mine) and who(r) == mine} for r in replies]})
                # the conversation went on: a viewer has the last word under something the channel said. The channel
                # answers at most THREAD_TURNS times in one thread, so two machines can never talk for ever.
                last = replies[-1] if replies else None
                if last and mine and who(last) != mine and (ours or is_own) and len(ours) < THREAD_TURNS:
                    ls = last["snippet"]
                    said = [f"{sn.get('authorDisplayName', '')}: {sn.get('textDisplay', '')}"] + [f"{r['snippet'].get('authorDisplayName', '')}: {r['snippet'].get('textDisplay', '')}" for r in replies[:-1]]
                    out.append({"id": last["id"], "parent": top["id"], "author": ls.get("authorDisplayName", ""), "text": ls.get("textDisplay", ""), "likes": ls.get("likeCount", 0),
                                "at": _epoch(ls.get("publishedAt", "")), "own": False, "answered": False, "context": " | ".join(x[:240] for x in said[-4:])})
            token = resp.get("nextPageToken")
            if not token:
                break
    except HttpError as e:
        if "commentsDisabled" in str(e.content):
            return []
        raise YouTubeError(f"Không đọc được bình luận: {_reason(e)}") from e
    return out


def delete(channel_id: int, video_id: str) -> None:
    """Remove a video from the channel for good (its views and comments go with it)."""
    key = _elsewhere(channel_id)
    if key:
        return _remote("yt_delete", key=key, video_id=video_id)
    from googleapiclient.errors import HttpError

    try:
        _service(channel_id).videos().delete(id=video_id).execute()
    except HttpError as e:
        if getattr(e, "status_code", None) == 404 or "videoNotFound" in str(e.content):
            return  # already gone
        raise YouTubeError(f"YouTube không xoá được video cũ: {_reason(e)}") from e


def post_comment(channel_id: int, video_id: str, text: str) -> str:
    """Post a top-level comment on a video, as the channel (the note about how the video was made). Returns its id."""
    key = _elsewhere(channel_id)
    if key:
        return _remote("yt_comment", key=key, video_id=video_id, text=text)
    from googleapiclient.errors import HttpError

    body = {"snippet": {"videoId": video_id, "topLevelComment": {"snippet": {"textOriginal": text}}}}
    try:
        resp = _service(channel_id).commentThreads().insert(part="snippet", body=body).execute()
    except HttpError as e:
        raise YouTubeError(f"YouTube không nhận bình luận: {_reason(e)}") from e
    return resp.get("id", "")


def reply(channel_id: int, parent_id: str, text: str) -> str:
    """Post a reply under a comment, as the channel. Returns the new comment's id."""
    key = _elsewhere(channel_id)
    if key:
        return _remote("yt_reply", key=key, parent_id=parent_id, text=text)
    from googleapiclient.errors import HttpError

    try:
        resp = _service(channel_id).comments().insert(part="snippet", body={"snippet": {"parentId": parent_id, "textOriginal": text}}).execute()
    except HttpError as e:
        raise YouTubeError(f"YouTube không nhận câu trả lời: {_reason(e)}") from e
    return resp.get("id", "")


def _epoch(stamp: str) -> float:
    import datetime as dt

    try:
        return dt.datetime.fromisoformat(stamp.replace("Z", "+00:00")).timestamp()
    except ValueError:
        return 0.0


def quota_hit(e) -> bool:
    """YouTube refused for its limits (the day's API quota, too many thumbnails), not for the request itself."""
    t = f"{_reason(e)} {e}".lower()
    return "quota" in t or "429" in t or "too many" in t or "ratelimit" in t or "rate limit" in t


def retry_thumbnail(channel_id: int, video_id: str, thumbnail: Path, log=print, tries: int = 52, wait: float = 1800) -> None:
    """Set the thumbnail again every half hour (in the background) until YouTube's limit lets it: the quota comes
    back at midnight Pacific time, within a day."""
    import threading
    import time

    def go():
        for _ in range(tries):
            time.sleep(wait)
            try:
                set_thumbnail(channel_id, video_id, thumbnail)
                log("Đã đặt ảnh bìa cho video (lần thử lại).")
                return
            except Exception as e:  # noqa: BLE001
                if not quota_hit(e):
                    log(f"Không đặt được ảnh bìa cho video: {_reason(e)}")
                    return

    threading.Thread(target=go, daemon=True).start()


def _reason(e) -> str:
    try:
        return json.loads(e.content)["error"]["message"]
    except Exception:
        return str(e)[:300]


def add_to_named_playlist(channel_id: int, video_id: str, name: str) -> str:
    """Add a video to the channel's playlist of that name, making the playlist (public) the first time. Returns its id."""
    if _elsewhere(channel_id):   # the login is on the AI machine: filed there by the server's playlists instead
        raise YouTubeError("đăng nhập YouTube của kênh nằm ở máy AI")
    yt = _service(channel_id)
    pid = ""
    req = yt.playlists().list(part="snippet", mine=True, maxResults=50)
    while req is not None and not pid:
        res = req.execute()
        pid = next((it["id"] for it in res.get("items", []) if (it.get("snippet") or {}).get("title") == name), "")
        req = yt.playlists().list_next(req, res)
    if not pid:
        pid = yt.playlists().insert(part="snippet,status", body={"snippet": {"title": name[:150]}, "status": {"privacyStatus": "public"}}).execute()["id"]
    yt.playlistItems().insert(part="snippet", body={"snippet": {"playlistId": pid, "resourceId": {"kind": "youtube#video", "videoId": video_id}}}).execute()
    return pid



def _analytics_creds(channel_id: int):
    """The channel's own sign-in, when it carries the Analytics permission (asked at connect since it was added)."""
    from google.auth.transport.requests import Request
    from google.oauth2.credentials import Credentials

    token, _ = _own_token(channel_id)
    if not token:
        raise YouTubeError("Kênh này chưa kết nối YouTube.")
    info = json.loads(token)
    if ANALYTICS not in (info.get("scopes") or []):
        raise YouTubeError("Đăng nhập YouTube của kênh chưa có quyền xem Analytics: ngắt kết nối rồi kết nối lại YouTube một lần để thấy biểu đồ.")
    creds = Credentials.from_authorized_user_info(info)   # the token's own scopes
    if not creds.valid:
        creds.refresh(Request())
    return creds


def _analytics_rows(creds, **params) -> list:
    import urllib.error
    import urllib.request

    q = urllib.parse.urlencode({"ids": "channel==MINE", **params})
    req = urllib.request.Request("https://youtubeanalytics.googleapis.com/v2/reports?" + q, headers={"Authorization": f"Bearer {creds.token}"})
    try:
        with urllib.request.urlopen(req, timeout=60) as r:
            return json.loads(r.read()).get("rows") or []
    except urllib.error.HTTPError as e:
        raise YouTubeError(f"YouTube Analytics: {e.read().decode('utf-8', 'replace')[:200]}") from e


def video_report(channel_id: int, video_ids: list[str], since: str = "2020-01-01") -> dict[str, dict]:
    """Each video's numbers since it went up, from YouTube Analytics: {youtube id: {views, min (minutes watched), avd
    (average seconds watched), avp (average percentage of the video watched), subs (subscribers it brought)}}. Raises
    YouTubeError when the channel's sign-in has no Analytics permission (the caller does without)."""
    import datetime as dt

    ids = [v for v in dict.fromkeys(video_ids) if v]
    if not ids:
        return {}
    creds = _analytics_creds(channel_id)
    out: dict[str, dict] = {}
    for i in range(0, len(ids), 50):
        rows = _analytics_rows(creds, startDate=since, endDate=dt.date.today().strftime("%Y-%m-%d"), dimensions="video",
                               metrics="views,estimatedMinutesWatched,averageViewDuration,averageViewPercentage,subscribersGained",
                               filters="video==" + ",".join(ids[i:i + 50]), sort="-views", maxResults="50")
        for r in rows:
            out[str(r[0])] = {"views": int(r[1] or 0), "min": float(r[2] or 0), "avd": float(r[3] or 0),
                              "avp": float(r[4] or 0), "subs": int(r[5] or 0)}
    return out


def charts(channel_id: int, days: int = 28) -> dict:
    """The channel's last `days` days from YouTube Analytics (views, hours watched, new subscribers, average view
    duration; long videos and Shorts apart), where the views came from and the countries: the portal's charts."""
    import datetime as dt

    creds = _analytics_creds(channel_id)
    day = lambda t: t.strftime("%Y-%m-%d")  # noqa: E731
    today = dt.date.today()
    end, start = day(today), day(today - dt.timedelta(days=days - 1))

    def rep(**params):
        return _analytics_rows(creds, **{"endDate": end, "startDate": start, **params})

    by_day = rep(dimensions="day", metrics="views,estimatedMinutesWatched,subscribersGained,averageViewDuration", sort="day")
    try:
        split = rep(dimensions="day,creatorContentType", metrics="views", sort="day")
    except YouTubeError:
        split = []
    try:
        sources = rep(dimensions="insightTrafficSourceType", metrics="views", sort="-views")
    except YouTubeError:
        sources = []
    try:
        start = day(today - dt.timedelta(days=89))
        countries = rep(dimensions="country", metrics="views,estimatedMinutesWatched", sort="-views", maxResults="10")
    except YouTubeError:
        countries = []
    got = {r[0]: r for r in by_day}
    out = []
    for i in range(days - 1, -1, -1):
        d = day(today - dt.timedelta(days=i))
        r = got.get(d) or [d, 0, 0, 0, 0]
        out.append({"d": d, "views": int(r[1] or 0), "min": float(r[2] or 0), "subs": int(r[3] or 0), "avd": float(r[4] or 0)})
    if split:
        sh: dict = {}
        for r in split:
            if str(r[1]).upper() == "SHORTS":
                sh[r[0]] = sh.get(r[0], 0) + int(r[2] or 0)
        for x in out:
            x["shorts"] = sh.get(x["d"], 0)
            x["long"] = max(0, x["views"] - x["shorts"])
    return {"days": out, "split": bool(split), "sources": [{"s": str(r[0]), "views": int(r[1] or 0)} for r in sources],
            "countries": [{"c": str(r[0]), "views": int(r[1] or 0), "min": float(r[2] or 0)} for r in countries]}


def set_banner(channel_id: int, path) -> str:
    """The channel's banner on YouTube: the picture is sent (channelBanners.insert), then named the channel's banner
    (brandingSettings.image); the rest of the branding is sent back as it was. Returns the banner's address."""
    from googleapiclient.http import MediaFileUpload

    yt = _service(channel_id)
    url = yt.channelBanners().insert(media_body=MediaFileUpload(str(path), mimetype="image/jpeg", resumable=False)).execute()["url"]
    me = yt.channels().list(part="brandingSettings", mine=True).execute()["items"][0]
    b = me.get("brandingSettings") or {}
    b.setdefault("image", {})["bannerExternalUrl"] = url
    yt.channels().update(part="brandingSettings", body={"id": me["id"], "brandingSettings": {k: v for k, v in b.items() if k in ("channel", "image")}}).execute()
    return url


def set_description(channel_id: int, text: str) -> None:
    """The channel's About text on YouTube (brandingSettings.channel.description); the rest of the branding is sent back
    as it was. The channel's name and profile picture cannot be changed through the API: the owner does those."""
    text = str(text or "").strip()
    if not text or len(text) > 1000 or "<" in text or ">" in text:
        raise ValueError("Mô tả kênh phải có chữ, tối đa 1000 ký tự, không có dấu < >.")
    yt = _service(channel_id)
    me = yt.channels().list(part="brandingSettings", mine=True).execute()["items"][0]
    b = me.get("brandingSettings") or {}
    b.setdefault("channel", {})["description"] = text
    yt.channels().update(part="brandingSettings", body={"id": me["id"], "brandingSettings": {k: v for k, v in b.items() if k in ("channel", "image")}}).execute()


def set_privacy(channel_id: int, video_id: str, privacy: str) -> None:
    """public | private | unlisted, now (a scheduled time is dropped: "đăng ngay" is public at once)."""
    if privacy not in ("public", "private", "unlisted"):
        raise ValueError("Chế độ không hợp lệ.")
    yt = _service(channel_id)
    items = yt.videos().list(part="status", id=video_id).execute().get("items", [])
    if not items:
        raise ValueError("Không thấy video này trên kênh.")
    st = dict(items[0].get("status") or {})
    new = {"privacyStatus": privacy, "selfDeclaredMadeForKids": bool(st.get("selfDeclaredMadeForKids")), "containsSyntheticMedia": bool(st.get("containsSyntheticMedia", True))}
    yt.videos().update(part="status", body={"id": video_id, "status": new}).execute()


def delete_video(channel_id: int, video_id: str) -> None:
    """Off YouTube for good (its views and comments go with it)."""
    _service(channel_id).videos().delete(id=video_id).execute()


def set_title(channel_id: int, video_id: str, title: str) -> None:
    """Only the title: description, tags and the rest stay as they are on YouTube."""
    title = " ".join(str(title or "").split())
    if not title or len(title) > 100 or "<" in title or ">" in title:
        raise ValueError("Tiêu đề phải có chữ, tối đa 100 ký tự, không có dấu < >.")
    yt = _service(channel_id)
    items = yt.videos().list(part="snippet", id=video_id).execute().get("items", [])
    if not items:
        raise ValueError("Không thấy video này trên kênh.")
    snippet = items[0]["snippet"]
    snippet["title"] = title
    yt.videos().update(part="snippet", body={"id": video_id, "snippet": snippet}).execute()
