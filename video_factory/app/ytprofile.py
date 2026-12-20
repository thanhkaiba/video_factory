"""A channel's YouTube face and numbers, kept on this machine: avatar, banner, subscribers, views, the latest videos
and Shorts, and one reading of the views a day (for "hôm nay +N" and "tháng này +N").

    data/channels/<cid>/youtube.json   {channel_id, title, handle, subs, views, videos, avatar, banner, items: [...],
                                        days: {"2026-12-05": views at the first reading of that day}, at, how}
    data/channels/<cid>/avatar.jpg, banner.jpg

With the channel's YouTube login the Data API answers (exact numbers, up to 200 uploads); without it the channel's
public page and its RSS feed do (the 15 latest uploads, their views, the avatar and banner).
"""
from __future__ import annotations

import datetime as dt
import json
import re
import threading
import time
import urllib.request
import xml.etree.ElementTree as ET
from pathlib import Path

from . import config, db

UA = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/126 Safari/537.36", "Accept-Language": "vi,en;q=0.8"}
_lock = threading.Lock()


def folder(cid: int) -> Path:
    d = config.DATA / "channels" / str(cid)
    d.mkdir(parents=True, exist_ok=True)
    return d


def load(cid: int) -> dict:
    try:
        return json.loads((folder(cid) / "youtube.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def _save(cid: int, d: dict) -> None:
    f = folder(cid) / "youtube.json"
    tmp = f.with_suffix(".tmp")
    tmp.write_text(json.dumps(d, ensure_ascii=False), encoding="utf-8")
    tmp.replace(f)


def _get(url: str, timeout: float = 30) -> bytes:
    with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=timeout) as r:
        return r.read()


def _keep_image(cid: int, url: str, name: str) -> str:
    """The picture saved beside youtube.json; returns its file name ("" when it could not be fetched)."""
    if not url:
        return ""
    try:
        (folder(cid) / name).write_bytes(_get(url))
        return name
    except Exception:  # noqa: BLE001
        return ""


def today(now: float | None = None) -> str:
    return dt.datetime.fromtimestamp(now or time.time(), dt.timezone(dt.timedelta(hours=7))).strftime("%Y-%m-%d")   # Vietnam's day


def gains(d: dict, now: float | None = None) -> dict:
    """Views (and subscribers) gained today and this month, from the first reading of each day."""
    days, views, t = d.get("days") or {}, d.get("views"), today(now)
    month = [k for k in sorted(days) if k[:7] == t[:7]]
    subs_days = d.get("subs_days") or {}
    out = {"today": None, "month": None, "subs_today": None}
    if views is not None and t in days:
        out["today"] = max(0, int(views) - int(days[t]))
    if views is not None and month:
        out["month"] = max(0, int(views) - int(days[month[0]]))
    if d.get("subs") is not None and t in subs_days:
        out["subs_today"] = int(d["subs"]) - int(subs_days[t])
    return out


def _iso_seconds(s: str) -> int:
    m = re.match(r"P(?:(\d+)D)?T?(?:(\d+)H)?(?:(\d+)M)?(?:(\d+)S)?", s or "")
    if not m:
        return 0
    d, h, mi, se = (int(x or 0) for x in m.groups())
    return d * 86400 + h * 3600 + mi * 60 + se


def _with_api(cid: int) -> dict | None:
    """The channel's own numbers through its YouTube login, or None without one."""
    ch = db.get_channel(cid) or {}
    if not ch.get("yt_connected") and not ch.get("yt_token"):
        return None
    from .pipeline import youtube

    yt = youtube._service(cid)
    c = (yt.channels().list(part="snippet,statistics,contentDetails,brandingSettings,status", mine=True).execute().get("items") or [None])[0]
    if not c:
        return None
    if (c.get("snippet") or {}).get("title") and not ch.get("yt_remote"):   # renamed on YouTube: the app follows
        db.set_yt_title(cid, c["snippet"]["title"])
    st, th = c.get("statistics") or {}, (c.get("snippet") or {}).get("thumbnails") or {}
    items: list[dict] = []
    uploads, page = (c.get("contentDetails") or {}).get("relatedPlaylists", {}).get("uploads"), None
    for _ in range(4):
        if not uploads:
            break
        pl = yt.playlistItems().list(part="contentDetails", playlistId=uploads, maxResults=50, pageToken=page).execute()
        ids = [x["contentDetails"]["videoId"] for x in pl.get("items") or []]
        if ids:
            for v in yt.videos().list(part="snippet,statistics,contentDetails,status", id=",".join(ids)).execute().get("items") or []:
                sn, vs = v.get("snippet") or {}, v.get("statistics") or {}
                secs = _iso_seconds((v.get("contentDetails") or {}).get("duration", ""))
                items.append({"id": v["id"], "title": sn.get("title", ""), "at": sn.get("publishedAt", ""), "views": int(vs.get("viewCount") or 0),
                              "likes": int(vs.get("likeCount") or 0), "comments": int(vs.get("commentCount") or 0), "seconds": secs,
                              "short": 0 < secs <= 180, "thumb": ((sn.get("thumbnails") or {}).get("high") or {}).get("url", ""),
                              "privacy": (v.get("status") or {}).get("privacyStatus", "public")})
        page = pl.get("nextPageToken")
        if not page:
            break
    return {"channel_id": c["id"], "title": (c.get("snippet") or {}).get("title", ""), "handle": (c.get("snippet") or {}).get("customUrl", ""),
            "subs": None if st.get("hiddenSubscriberCount") else int(st.get("subscriberCount") or 0),
            "views": max(int(st.get("viewCount") or 0), sum(i["views"] for i in items)), "videos": int(st.get("videoCount") or 0),
            "avatar_url": (th.get("high") or th.get("medium") or th.get("default") or {}).get("url", ""),
            "banner_url": ((c.get("brandingSettings") or {}).get("image") or {}).get("bannerExternalUrl", ""), "items": items, "how": "api",
            # "allowed" once the channel's phone is verified (long videos, own thumbnails); "eligible" = not yet
            "long_uploads": (c.get("status") or {}).get("longUploadsStatus", "")}


def _public(channel_id: str) -> dict:
    """What anyone can see: the channel page (avatar, banner, title) and the RSS feed (15 latest uploads, their views)."""
    html = _get(f"https://www.youtube.com/channel/{channel_id}").decode("utf-8", "replace")
    meta = lambda p: (re.search(rf'<meta property="{p}" content="([^"]+)"', html) or [None, ""])[1].replace("&amp;", "&")   # noqa: E731
    banner = re.search(r'"(?:banner|imageBannerViewModel)".{0,400}?"url":"(https://yt3\.googleusercontent\.com/[^"]+)"', html)
    subs = re.search(r'"subscriberCountText":\{[^}]*?"simpleText":"([^"]+)"', html) or re.search(r'"content":"([\d.,]+\s*(?:N|K|Tr|M)?\s*người đăng ký)', html)
    items: list[dict] = []
    ns = {"a": "http://www.w3.org/2005/Atom", "m": "http://search.yahoo.com/mrss/", "yt": "http://www.youtube.com/xml/schemas/2015"}
    try:
        root = ET.fromstring(_get(f"https://www.youtube.com/feeds/videos.xml?channel_id={channel_id}"))
        for e in root.findall("a:entry", ns):
            link = (e.find("a:link", ns).attrib.get("href") if e.find("a:link", ns) is not None else "") or ""
            stat, th = e.find("m:group/m:community/m:statistics", ns), e.find("m:group/m:thumbnail", ns)
            items.append({"id": e.findtext("yt:videoId", "", ns), "title": e.findtext("a:title", "", ns), "at": e.findtext("a:published", "", ns),
                          "views": int(stat.attrib.get("views", 0)) if stat is not None else 0, "short": "/shorts/" in link,
                          "thumb": th.attrib.get("url", "") if th is not None else ""})
    except Exception:  # noqa: BLE001 - the page's numbers still go
        pass
    return {"channel_id": channel_id, "title": meta("og:title"), "avatar_url": meta("og:image"),
            "banner_url": (banner.group(1).replace("\\u0026", "&") if banner else ""), "subs_text": subs.group(1) if subs else "",
            "items": items, "how": "public"}


def _owner_of(channel_id: str, cid: int) -> int:
    """Another of the app's channels whose YouTube login reads this YouTube channel (0: none). Trà Sen's YouTube
    channel became Martorul Tăcut's (2026-12-20): Trà Sen kept reading its public page and showed the other's banner."""
    for ch in db.list_channels():
        o = int(ch["id"])
        if o != cid:
            d = load(o)
            if d.get("channel_id") == channel_id and d.get("how") == "api":
                return o
    return 0


def forget(cid: int) -> None:
    """This channel's copy of a YouTube channel it no longer has (disconnected, or now another channel's): its numbers,
    pictures and video list set aside, not deleted."""
    f = folder(cid)
    aside = f / "_youtube_moved"
    aside.mkdir(parents=True, exist_ok=True)
    for name in ("youtube.json", "avatar.jpg", "banner.jpg"):
        if (f / name).exists():
            (f / name).replace(aside / name)


def refresh(cid: int) -> dict:
    """Read the channel again (API with its login, else its public page), keep the pictures, note today's first reading."""
    with _lock:
        d = load(cid)
        fresh, failed = None, False
        try:
            fresh = _with_api(cid)
        except Exception as e:  # noqa: BLE001 - a login that stopped working: the public page still answers
            d["api_error"] = str(e)[:200]
            failed = True
        if fresh is None and not failed and d.get("how") == "api":
            # the channel had a login and has none now (the owner disconnected it, 2026-12-20: "ngắt kết nối youtube
            # rồi vẫn hiện ảnh bìa và ảnh đại diện kênh cũ"): the old channel's pictures, numbers and videos go
            forget(cid)
            raise ValueError("Chưa kết nối YouTube: kết nối ở trang kênh.")
        if fresh is None:
            ch = db.get_channel(cid) or {}
            channel_id = d.get("channel_id") or ch.get("yt_channel_id") or (ch.get("config") or {}).get("yt_public_id") or ""
            if not re.match(r"^UC[\w-]{20,}$", channel_id):
                raise ValueError("Chưa biết kênh YouTube của kênh này: kết nối YouTube ở trang kênh.")
            other = _owner_of(channel_id, cid)
            if other:   # that YouTube channel was connected to another of the app's channels: this one forgets it
                forget(cid)
                raise ValueError("Kênh YouTube cũ đã chuyển sang kênh khác trong app: kết nối YouTube mới ở trang kênh.")
            fresh = _public(channel_id)
            if not fresh["items"] and d.get("items"):
                fresh.pop("items")
        d.update({k: v for k, v in fresh.items() if v not in ("", None) or k in ("subs",)})
        d["avatar"] = _keep_image(cid, d.get("avatar_url", ""), "avatar.jpg") or d.get("avatar", "")
        d["banner"] = _keep_image(cid, d.get("banner_url", ""), "banner.jpg") or d.get("banner", "")
        t = today()
        if d.get("views") is not None:
            d.setdefault("days", {}).setdefault(t, d["views"])
        if d.get("subs") is not None:
            d.setdefault("subs_days", {}).setdefault(t, d["subs"])
        d["at"] = time.time()
        _save(cid, d)
        return d


def seed(cid: int, portal: dict) -> dict:
    """Start from what the portal knew (its channel record's "youtube" branch): the channel id, numbers and the day's base."""
    d = load(cid)
    for k in ("channel_id", "title", "handle", "subs", "views", "videos", "likes", "comments", "watch_h", "watch_h365", "d28", "last_upload"):
        if portal.get(k) is not None and d.get(k) is None:
            d[k] = portal[k]
    d.setdefault("avatar_url", portal.get("avatar") or "")
    d.setdefault("banner_url", portal.get("banner") or "")
    if portal.get("day0") and portal.get("day0_views") is not None:
        d.setdefault("days", {}).setdefault(portal["day0"], portal["day0_views"])
        if portal.get("day0_subs") is not None:
            d.setdefault("subs_days", {}).setdefault(portal["day0"], portal["day0_subs"])
    _save(cid, d)
    return d


def brief(cid: int) -> dict:
    """The few numbers the home page shows per channel, from YouTube itself (the home page used to add up only the
    long videos made here: "Lượt xem 7" for a channel with 9 756)."""
    d = load(cid)
    if not d or d.get("views") is None:
        return {}
    items = d.get("items") or []
    return {"views": d.get("views"), "subs": d.get("subs"), "today": gains(d).get("today"), "long_uploads": d.get("long_uploads", ""),
            "likes": sum(int(i.get("likes") or 0) for i in items) if items else d.get("likes"),
            "comments": sum(int(i.get("comments") or 0) for i in items) if items else d.get("comments")}


def view(cid: int) -> dict:
    """What the channel page shows."""
    d = load(cid)
    if not d:
        return {}
    items = [i for i in d.get("items") or [] if i.get("privacy", "public") == "public"]   # the page shows what viewers can see
    month = today()[:7]
    pub = [i for i in items if (i.get("at") or "")[:7] == month]
    best = lambda xs: max(xs, key=lambda i: i.get("views", 0), default=None)   # noqa: E731
    out = {k: d.get(k) for k in ("channel_id", "title", "handle", "subs", "subs_text", "views", "videos", "watch_h", "watch_h365", "d28", "at", "how", "api_error", "long_uploads")}
    out.update(gains(d), avatar=f"/api/channels/{cid}/yt/avatar.jpg" if d.get("avatar") else d.get("avatar_url", ""),
               banner=f"/api/channels/{cid}/yt/banner.jpg" if d.get("banner") else d.get("banner_url", ""),
               shorts=[i for i in items if i.get("short")], longs=[i for i in items if not i.get("short")],
               all_shorts=[i for i in d.get("items") or [] if i.get("short")], all_longs=[i for i in d.get("items") or [] if not i.get("short")],   # the owner's list: private ones too
               month_uploads={"long": sum(1 for i in pub if not i.get("short")), "short": sum(1 for i in pub if i.get("short"))},
               likes=sum(int(i.get("likes") or 0) for i in d.get("items") or []) if d.get("items") else d.get("likes"),
               comments=sum(int(i.get("comments") or 0) for i in d.get("items") or []) if d.get("items") else d.get("comments"),
               top_long=best([i for i in pub if not i.get("short")]) or best([i for i in items if not i.get("short")]),
               top_short=best([i for i in pub if i.get("short")]) or best([i for i in items if i.get("short")]))
    return out
