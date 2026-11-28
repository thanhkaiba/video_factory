"""YouTube: one OAuth client (one Google Cloud project), one refresh token per channel."""
from __future__ import annotations

import json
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
_pending: dict[str, tuple[int, object]] = {}  # state -> (channel id, flow)


class YouTubeError(RuntimeError):
    pass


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


def auth_url(channel_id: int) -> str:
    from google_auth_oauthlib.flow import Flow

    flow = Flow.from_client_config(_client_config(), scopes=SCOPES, redirect_uri=_redirect())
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
        raise YouTubeError("Tài khoản Google này chưa có kênh YouTube.")
    db.set_channel_token(channel_id, creds.to_json(), items[0]["id"], items[0]["snippet"]["title"])
    return items[0]["snippet"]["title"]


def _service(channel_id: int):
    from google.auth.transport.requests import Request
    from google.oauth2.credentials import Credentials
    from googleapiclient.discovery import build

    token = db.get_channel_token(channel_id)
    if not token:
        raise YouTubeError("Kênh này chưa kết nối YouTube.")
    creds = Credentials.from_authorized_user_info(json.loads(token), SCOPES)
    if not creds.valid:
        try:
            creds.refresh(Request())
        except Exception as e:
            raise YouTubeError(f"Không làm mới được đăng nhập YouTube, hãy kết nối lại kênh ({e}).") from e
        ch = db.get_channel(channel_id)
        db.set_channel_token(channel_id, creds.to_json(), ch["yt_channel_id"], ch["yt_title"])
    return build("youtube", "v3", credentials=creds, cache_discovery=False)


def upload(channel_id: int, video: Path, title: str, description: str, tags: list[str], cfg: dict, publish_at: str | None, thumbnail: Path | None, srt: Path | None, log=print, tick=lambda f: None, on_warn=lambda m: None) -> str:
    from googleapiclient.errors import HttpError
    from googleapiclient.http import MediaFileUpload

    yt = _service(channel_id)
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
    if thumbnail and thumbnail.exists():
        try:
            yt.thumbnails().set(videoId=vid, media_body=MediaFileUpload(str(thumbnail))).execute()
            log("Đã đặt ảnh bìa (banner) cho video.")
        except HttpError as e:
            warn = f"Không đặt được ảnh bìa cho video. YouTube chỉ cho đặt ảnh bìa tuỳ chỉnh khi kênh ĐÃ XÁC MINH SỐ ĐIỆN THOẠI (youtube.com/verify). Hãy xác minh rồi vào YouTube Studio đặt ảnh bìa thủ công — ảnh đã có sẵn, tải ở nút 'Tải ảnh bìa'. Chi tiết: {_reason(e)}"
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
    yt = _service(channel_id)
    items = yt.videos().list(part="snippet", id=video_id).execute().get("items", [])
    if not items:
        raise RuntimeError("Không tìm thấy video này trên YouTube.")
    snippet = items[0]["snippet"]
    snippet.update(title=title[:100], description=description[:4900], tags=tags)
    yt.videos().update(part="snippet", body={"id": video_id, "snippet": snippet}).execute()


def set_thumbnail(channel_id: int, video_id: str, thumbnail: Path) -> None:
    """Replace the thumbnail of a video that is already on YouTube."""
    from googleapiclient.http import MediaFileUpload

    yt = _service(channel_id)
    yt.thumbnails().set(videoId=video_id, media_body=MediaFileUpload(str(thumbnail))).execute()


def stats(channel_id: int, video_ids: list[str]) -> dict[str, dict]:
    if not video_ids:
        return {}
    yt = _service(channel_id)
    out = {}
    for i in range(0, len(video_ids), 50):
        resp = yt.videos().list(part="statistics,status", id=",".join(video_ids[i : i + 50])).execute()
        for it in resp.get("items", []):
            out[it["id"]] = {**it.get("statistics", {}), "privacy": it.get("status", {}).get("privacyStatus")}
    return out


def _reason(e) -> str:
    try:
        return json.loads(e.content)["error"]["message"]
    except Exception:
        return str(e)[:300]
