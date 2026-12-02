"""Publishing and comment calls done by the AI machine for the machines that only make videos.

The AI machine is the one signed in to everything: Claude Code / Codex, and the channels' YouTube and
Facebook. A GPU-only worker has none of those logins; whenever it has to upload a video, read numbers, read
or answer comments, or touch Facebook Ads, the call is carried to an AI machine that holds the login for
that channel and is done there. The finished video travels through Firebase Storage.

Channels are matched by name (their ids differ from machine to machine).
"""
from __future__ import annotations

import base64
import tempfile
import time
from pathlib import Path

from . import cloud, db, handover
from .pipeline import facebook, youtube

SERVICES: dict = {}


def service(fn):
    SERVICES[fn.__name__] = fn
    return fn


def key_of(cid: int) -> str:
    ch = db.get_channel(cid)
    if not ch:
        return ""
    return ch["config"].get("hub_key") or handover._key(ch["name"])  # a channel kept on the server goes by its key there


def _local(key: str) -> int:
    """The channel on THIS (AI) machine that goes by this name."""
    for ch in db.list_channels():
        if key_of(ch["id"]) == key:
            return ch["id"]
    raise RuntimeError("Máy AI không có kênh này. Trên máy AI: lấy kênh về (kèm đăng nhập) hoặc kết nối YouTube/Facebook cho kênh cùng tên.")


def local_logins() -> dict:
    """What this machine is signed in to, per channel name: published so GPU workers know where to send calls."""
    out = {}
    for ch in db.list_channels():
        fb = facebook.page(ch["id"]) or {}
        if ch.get("yt_connected") or fb.get("token"):
            left = float(fb.get("user_expires") or 0) - time.time()
            out[key_of(ch["id"])] = {"youtube": (ch.get("yt_title") or "đã kết nối") if ch.get("yt_connected") else "", "yt_id": ch.get("yt_channel_id") or "",
                                              "facebook": fb.get("page_name", "") if fb.get("token") else "", "page_id": fb.get("page_id", ""),
                                              "ads_days": max(0, int(left // 86400)) if fb.get("user_token") else 0}
    return out


def remote_login(cid: int, what: str) -> dict | None:
    """On a GPU-only worker: the AI machine's login for this channel ({"youtube"/"facebook"..., "by"}), if one exists."""
    if not cloud.delegates():
        return None
    e = cloud.remote_logins().get(key_of(cid))
    return e if e and e.get(what) else None


def remote(name: str, wait: float = 600, **args):
    return cloud.remote_service(name, args, wait)


# ---------------------------------------------------------------- done on the AI machine
@service
def yt_stats(key: str, video_ids: list) -> dict:
    return youtube.stats(_local(key), list(video_ids))


@service
def yt_comments(key: str, video_id: str, limit: int = 100) -> list:
    return youtube.comment_threads(_local(key), video_id, limit)


@service
def yt_delete(key: str, video_id: str) -> None:
    youtube.delete(_local(key), video_id)


@service
def yt_comment(key: str, video_id: str, text: str) -> str:
    return youtube.post_comment(_local(key), video_id, text)


@service
def yt_reply(key: str, parent_id: str, text: str) -> str:
    return youtube.reply(_local(key), parent_id, text)


@service
def yt_update_text(key: str, video_id: str, title: str, description: str, tags: list) -> None:
    youtube.update_text(_local(key), video_id, title, description, list(tags))


@service
def yt_follow(key: str, video_id: str, old_link: str, new_link: str, publish_at: str | None, privacy: str) -> None:
    youtube.follow(_local(key), video_id, old_link, new_link, publish_at, privacy)


@service
def yt_thumbnail(key: str, video_id: str, image: str) -> None:
    with tempfile.TemporaryDirectory(prefix="vf_up_") as d:
        f = Path(d) / "thumbnail.jpg"
        f.write_bytes(base64.b64decode(image))
        youtube.set_thumbnail(_local(key), video_id, f)


def _fetch(files: dict, folder: Path) -> dict:
    """Bring the files of a job from Storage: {"video": path, "thumb": path | None, "srt": path | None}."""
    out = {}
    for name in ("video", "thumb", "srt"):
        out[name] = cloud.get_file(files[name], folder / {"video": "final.mp4", "thumb": "thumbnail.jpg", "srt": "subs.srt"}[name]) if files.get(name) else None
    return out


@service
def yt_upload(key: str, files: dict, title: str, description: str, tags: list, cfg: dict, publish_at: str | None) -> dict:
    warnings: list[str] = []
    with tempfile.TemporaryDirectory(prefix="vf_up_") as d:
        got = _fetch(files, Path(d))
        yid = youtube.upload(_local(key), got["video"], title, description, list(tags), cfg, publish_at, got["thumb"], got["srt"], lambda m: None, lambda f: None, on_warn=warnings.append)
    return {"id": yid, "warnings": warnings}


@service
def fb_upload(key: str, files: dict, title: str, description: str, publish_at: str | None) -> dict:
    with tempfile.TemporaryDirectory(prefix="vf_up_") as d:
        got = _fetch(files, Path(d))
        return facebook.upload(_local(key), got["video"], title, description, got["thumb"], publish_at)


@service
def fb_call(key: str, which: str, method: str, path: str, params: dict, video: bool = False) -> dict:
    """One Graph API call with the Page's token (which="page") or the owner's login (which="user", for ads)."""
    p = facebook.page(_local(key)) or {}
    token = p.get("user_token" if which == "user" else "token")
    if not token:
        raise RuntimeError("Máy AI chưa có đăng nhập Facebook phù hợp cho kênh này.")
    return facebook.call(method, path, params, token, video=video)
