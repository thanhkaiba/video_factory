"""Studio v2 APIs: multi-platform destinations, channel opportunity ranking, smart source recommendation,
and the human-in-the-loop Chrome Extension bridge (/api/ext/*) for Google Flow.
"""
from __future__ import annotations

import base64
import json
import re
import time
from pathlib import Path

from fastapi import APIRouter, File, Form, HTTPException, Request, UploadFile

from . import cast, config, db, flowdraw, jobs, peer_studio, sets, ytprofile
from .pipeline import facebook, vietsub

router = APIRouter()

# ------------------------------------------------------------------ 1. Multi-platform destinations
PLATFORMS = [
    {"id": "youtube", "name": "YouTube", "kind": "video", "color": "#FF3B30", "modes": ["long", "short"],
     "desc": "Video dài 16:9, Shorts 9:16, YouTube Studio & Analytics"},
    {"id": "facebook", "name": "Facebook Page", "kind": "video", "color": "#1877F2", "modes": ["long", "reels"],
     "desc": "Trang Facebook: Video dài, Reels và quản lý Ads"},
    {"id": "tiktok", "name": "TikTok", "kind": "short", "color": "#00F2EA", "modes": ["short"],
     "desc": "Video dọc ngắn trích từ tập dài hoặc Vietsub"},
    {"id": "spotify", "name": "Spotify", "kind": "audio", "color": "#1DB954", "modes": ["podcast", "video_podcast"],
     "desc": "Podcast âm thanh / Video Podcast (tự tách audio chuẩn -16 LUFS)"},
    {"id": "apple_music", "name": "Apple Podcasts / Music", "kind": "audio", "color": "#FA243C", "modes": ["podcast", "music"],
     "desc": "Apple Podcasts & Apple Music (truyện audio, kể chuyện, ru ngủ)"},
    {"id": "instagram", "name": "Instagram Reels", "kind": "short", "color": "#E1306C", "modes": ["reels"],
     "desc": "Reels dọc đồng bộ cùng Facebook Page"},
    {"id": "x", "name": "X (Twitter)", "kind": "video", "color": "#E7E9EA", "modes": ["clip", "long"],
     "desc": "Đăng clip trích đoạn & bài dẫn về tập đầy đủ"},
]
PLATFORM_IDS = {p["id"] for p in PLATFORMS}


def channel_platforms(ch: dict) -> list[dict]:
    """Unified platform status list for one channel (merges native YT/FB tokens with config['platforms'])."""
    cid = ch["id"]
    cfg = ch.get("config") or {}
    saved = cfg.get("platforms") if isinstance(cfg.get("platforms"), dict) else {}
    fb = facebook.info(cid)
    yt_data = ytprofile.load(cid) or {}
    out = []
    for meta in PLATFORMS:
        pid = meta["id"]
        entry = saved.get(pid) if isinstance(saved.get(pid), dict) else {}
        if pid == "youtube":
            connected = bool(ch.get("yt_connected"))
            handle = ch.get("yt_title") or entry.get("handle") or ""
            url = (f"https://www.youtube.com/channel/{ch['yt_channel_id']}" if ch.get("yt_channel_id") else entry.get("url") or "")
            enabled = bool(entry.get("enabled", True if connected else False))
        elif pid == "facebook":
            connected = bool(fb.get("connected"))
            handle = fb.get("page_name") or entry.get("handle") or ""
            url = (f"https://www.facebook.com/{fb['page_id']}" if fb.get("page_id") else entry.get("url") or "")
            enabled = bool(entry.get("enabled", cfg.get("fb_publish", True) if connected else False))
        else:
            enabled = bool(entry.get("enabled"))
            handle = str(entry.get("handle") or "").strip()
            url = str(entry.get("url") or "").strip()
            connected = bool(enabled and (handle or url or entry.get("rss_url")))
        art_meta = peer_studio.platform_art_info(cid, pid, url=url, ch=ch, fb_info=fb, yt_data=yt_data)
        out.append({
            **meta,
            **art_meta,
            "connected": connected,
            "enabled": enabled,
            "handle": handle,
            "url": url,
            "mode": str(entry.get("mode") or meta["modes"][0]),
            "notes": str(entry.get("notes") or ""),
            "suggest": entry.get("suggest") if isinstance(entry.get("suggest"), dict) else None,
        })
    return out


@router.get("/api/studio/platforms")
def list_platforms():
    return {"platforms": PLATFORMS}


@router.get("/api/studio/channels/{cid}/platforms")
def get_channel_platforms(cid: int):
    ch = db.get_channel(cid)
    if not ch:
        raise HTTPException(404, "Không tìm thấy kênh.")
    return {"channel_id": cid, "platforms": channel_platforms(ch)}


@router.post("/api/studio/channels/{cid}/platforms")
def save_channel_platforms(cid: int, body: dict):
    ch = db.get_channel(cid)
    if not ch:
        raise HTTPException(404, "Không tìm thấy kênh.")
    raw = body.get("platforms") if isinstance(body, dict) else None
    if not isinstance(raw, dict):
        raise HTTPException(400, "Dữ liệu platforms không hợp lệ.")
    cfg = dict(ch.get("config") or {})
    cur = dict(cfg.get("platforms") or {}) if isinstance(cfg.get("platforms"), dict) else {}
    for pid, val in raw.items():
        if pid not in PLATFORM_IDS or not isinstance(val, dict):
            continue
        prev_entry = cur.get(pid) if isinstance(cur.get(pid), dict) else {}
        cur[pid] = {
            **prev_entry,
            "enabled": bool(val.get("enabled")),
            "handle": str(val.get("handle") or "").strip()[:120],
            "url": str(val.get("url") or "").strip()[:300],
            "mode": str(val.get("mode") or "").strip()[:40],
            "notes": str(val["notes"] if "notes" in val else prev_entry.get("notes") or "").strip()[:240],   # ("" clears them)
        }
        if pid == "facebook" and "enabled" in val:
            cfg["fb_publish"] = bool(val["enabled"])
    cfg["platforms"] = cur
    db.save_channel(cid, ch["name"], cfg)
    return {"ok": True, "platforms": channel_platforms(db.get_channel(cid))}


# ------------------------------------------------------------------ 2. Channel Opportunity Ranking
_LANG_RPM_SCORE = {
    "de": (29, "RPM Tier-1 (Đức/DACH)"),
    "en": (28, "RPM Tier-1 (Mỹ/Anh/Úc)"),
    "fr": (24, "RPM cao (Pháp/EU)"),
    "ja": (23, "RPM tốt & giữ chân cao (Nhật)"),
    "ko": (21, "RPM tốt (Hàn Quốc)"),
    "it": (20, "Thị trường lớn Tây Âu (Ý)"),
    "pl": (17, "Trung Âu ít cạnh tranh (Ba Lan)"),
    "zh": (16, "Thị trường Hoa ngữ rộng"),
    "es": (15, "View lớn (Tây Ban Nha)"),
    "pt": (14, "View lớn (Brazil)"),
    "ro": (14, "Đông Âu + kiều bào EU (Romania)"),
    "vi": (11, "Thị trường Việt Nam"),
    "id": (10, "Thị trường Indonesia"),
    "th": (11, "Thị trường Thái Lan"),
}


def opportunity_of(ch: dict, videos: list[dict] | None = None) -> dict:
    """Compute a transparent 0-100 Opportunity Score for one channel so the owner knows which channel
    deserves focus and credits next."""
    cid = ch["id"]
    cfg = ch.get("config") or {}
    vids = videos if videos is not None else db.list_videos(cid)
    yt = ytprofile.load(cid) or {}
    gains = ytprofile.gains(yt) if yt else {}
    lang = str(cfg.get("language") or "vi")
    base_rpm, rpm_label = _LANG_RPM_SCORE.get(lang, (14, f"Ngôn ngữ {lang}"))

    # 1. Market & Format RPM potential (0-30)
    rpm_pts = base_rpm
    if cfg.get("format") != "short" and int(cfg.get("duration_min") or 0) >= 8:
        rpm_pts = min(30, rpm_pts + 2)
    if cfg.get("explainer_graphics") or (cfg.get("content_type") == "facts" and lang in ("de", "ja", "fr", "en")):
        rpm_pts = min(30, rpm_pts + 3)
    if cfg.get("format") == "short":
        rpm_pts = max(6, rpm_pts - 8)

    # 2. Growth & Traction Momentum (0-30) + Full YouTube & Facebook Social Metrics
    yt_views = int(yt.get("views") or 0)
    items = yt.get("items") or []
    if not yt_views:
        yt_views = sum(int((v.get("meta") or {}).get("stats", {}).get("viewCount") or 0) for v in vids)
    yt_likes = (
        sum(int(i.get("likes") or 0) for i in items)
        if items
        else int(yt.get("likes") or sum(int((v.get("meta") or {}).get("stats", {}).get("likeCount") or 0) for v in vids))
    )
    yt_comments = (
        sum(int(i.get("comments") or 0) for i in items)
        if items
        else int(yt.get("comments") or sum(int((v.get("meta") or {}).get("stats", {}).get("commentCount") or 0) for v in vids))
    )
    fb_vids = [v for v in vids if isinstance((v.get("meta") or {}).get("fb"), dict)]
    fb_views = sum(int(((v["meta"]["fb"].get("stats") or {}).get("views") or v["meta"]["fb"].get("views") or 0)) for v in fb_vids)
    fb_likes = sum(int(((v["meta"]["fb"].get("stats") or {}).get("likes") or 0)) for v in fb_vids)
    fb_comments = sum(int(((v["meta"]["fb"].get("stats") or {}).get("comments") or 0)) for v in fb_vids)

    total_views = yt_views + fb_views
    tot_likes = yt_likes + fb_likes
    tot_comments = yt_comments + fb_comments
    today_gain = int(gains.get("today") or 0)
    month_gain = int(gains.get("month") or 0)
    subs = int(yt["subs"]) if yt.get("subs") is not None else None
    subs_today = int(gains["subs_today"]) if gains.get("subs_today") is not None else None
    pub_count = len(items) or sum(1 for v in vids if v.get("status") == "published")
    avg_views = (yt_views / pub_count) if pub_count else 0.0
    momentum_pts = 0
    if today_gain >= 500 or month_gain >= 15000:
        momentum_pts += 16
    elif today_gain >= 100 or month_gain >= 3000:
        momentum_pts += 11
    elif total_views >= 1000:
        momentum_pts += 6
    if avg_views >= 5000:
        momentum_pts += 10
    elif avg_views >= 1000:
        momentum_pts += 6
    elif avg_views >= 250:
        momentum_pts += 3
    if pub_count == 0 and (cfg.get("niche") or cfg.get("topics")):
        momentum_pts += 8  # Fresh well-defined channel ready to launch

    # Engagement bonus
    eng_rate = ((tot_likes + tot_comments * 4) / max(1, total_views)) if total_views else 0.0
    if eng_rate >= 0.04:
        momentum_pts = min(30, momentum_pts + 4)

    # 3. Strategic & Content Readiness (0-20)
    strat_pts = 0
    if str(cfg.get("niche") or "").strip():
        strat_pts += 7
    pillars = [x for x in str(cfg.get("topics") or "").splitlines() if x.strip()]
    if len(pillars) >= 3:
        strat_pts += 7
    elif pillars:
        strat_pts += 3
    if cfg.get("research") or cfg.get("content_type") in ("story", "book"):
        strat_pts += 3
    if cfg.get("explainer_graphics") or cfg.get("motion_graphics") or cfg.get("dialogue_drama"):
        strat_pts += 3

    # 4. Distribution & Health (0-20)
    plats = channel_platforms(ch)
    connected_plats = [p for p in plats if p["connected"]]
    health_pts = min(10, len(connected_plats) * 5)
    if yt.get("long_uploads") == "allowed":
        health_pts += 4
    waiting = sum(1 for v in vids if v.get("status") in ("review", "script_review", "refs", "music", "gate"))
    running = sum(1 for v in vids if v.get("status") in ("running", "queued", "uploading"))
    errors = sum(1 for v in vids[:10] if v.get("status") == "error")
    if errors == 0:
        health_pts += 4
    elif errors >= 3:
        health_pts = max(0, health_pts - 4)
    if running > 0 or waiting > 0:
        health_pts = min(20, health_pts + 2)

    score = max(0, min(100, int(round(rpm_pts + momentum_pts + strat_pts + health_pts))))
    tier = "S" if score >= 78 else "A" if score >= 62 else "B" if score >= 45 else "C"

    reasons = [rpm_label]
    if today_gain >= 100:
        reasons.append(f"+{today_gain:,} view hôm nay")
    elif month_gain >= 1000:
        reasons.append(f"+{month_gain:,} view tháng này")
    if cfg.get("explainer_graphics"):
        reasons.append("Đồ hoạ bản đồ/dữ liệu (0 credit Flow)")
    if len(connected_plats) >= 2:
        reasons.append(f"Đa nền tảng ({len(connected_plats)})")
    if waiting:
        reasons.append(f"{waiting} video chờ bạn duyệt")

    if waiting:
        next_action = f"Duyệt {waiting} video đang chờ"
    elif errors:
        next_action = f"Xử lý {errors} video lỗi"
    elif running == 0 and pub_count == 0:
        next_action = "Tạo video mở màn"
    elif running == 0:
        next_action = "Đưa thêm 1–2 video vào hàng đợi"
    elif not connected_plats:
        next_action = "Kết nối YouTube / nền tảng phát hành"
    else:
        next_action = "Đang sản xuất ổn định"

    avatar_url = next((p.get("avatar_url") for p in plats if p.get("avatar_url")), "")
    return {
        "channel_id": cid,
        "name": ch["name"],
        "language": lang,
        "content_type": cfg.get("content_type") or "facts",
        "format": cfg.get("format") or "long",
        "avatar_url": avatar_url,
        "score": score,
        "tier": tier,
        "parts": {"rpm": rpm_pts, "momentum": momentum_pts, "strategy": strat_pts, "health": health_pts},
        "subs": subs,
        "subs_text": str(yt.get("subs_text") or ""),
        "subs_today": subs_today,
        "views": total_views,
        "yt_views": yt_views,
        "fb_views": fb_views,
        "today_views": today_gain,
        "month_views": month_gain,
        "avg_views": int(round(avg_views)),
        "likes": tot_likes,
        "yt_likes": yt_likes,
        "fb_likes": fb_likes,
        "comments": tot_comments,
        "yt_comments": yt_comments,
        "fb_comments": fb_comments,
        "fb_videos": len(fb_vids),
        "videos": len(vids),
        "waiting": waiting,
        "running": running,
        "errors": errors,
        "platforms": connected_plats,
        "reasons": reasons[:4],
        "next_action": next_action,
    }


@router.get("/api/studio/opportunities")
def studio_opportunities():
    """Ranked channels by Opportunity Score (highest first), skipping handed-over channels."""
    channels = [c for c in db.list_channels() if not (c.get("config") or {}).get("handed_over")]
    all_vids = db.list_videos()
    by_ch: dict[int, list[dict]] = {}
    for v in all_vids:
        by_ch.setdefault(v["channel_id"], []).append(v)
    ranked = [opportunity_of(c, by_ch.get(c["id"], [])) for c in channels]
    ranked.sort(key=lambda x: (-x["score"], -x["waiting"], -x["views"], x["name"]))
    return {"items": ranked, "generated_at": int(time.time())}


# ------------------------------------------------------------------ 3. Smart Source / Douyin Recommender
@router.get("/api/studio/channels/{cid}/sources/recommend")
def recommend_sources(cid: int):
    """Rank a channel's source groups (Douyin / Bilibili / audio-story links) by proven channel views,
    remaining unseen episodes, and series momentum so the owner sees the #1 best pick at a glance."""
    ch = db.get_channel(cid)
    if not ch:
        raise HTTPException(404, "Không tìm thấy kênh.")
    vids = db.list_videos(cid)
    taken = {(v["meta"].get("source") or {}).get("key") for v in vids}
    raw_groups = vietsub.source_groups(ch["config"])
    groups = vietsub.crawl_groups(ch["config"], taken)
    num = lambda d, k: int((d or {}).get(k) or 0)  # noqa: E731
    items = []
    for idx, (g, (name, links)) in enumerate(zip(groups, raw_groups)):
        keys = {vietsub._known_key(u) or u for u in links}
        mine = sorted(
            (v for v in vids if (v["meta"].get("source") or {}).get("key") in keys
             or (v["meta"].get("source") or {}).get("series") == name),
            key=lambda v: -v["id"],
        )
        posted = [v for v in mine if v.get("youtube_id") or (v["meta"].get("fb") or {}).get("video_id")]
        yt_s = [v["meta"].get("stats") or {} for v in posted]
        fb_s = [(v["meta"].get("fb") or {}).get("stats") or {} for v in posted]
        views = sum(num(x, "viewCount") for x in yt_s) + sum(num(x, "views") for x in fb_s)
        likes = sum(num(x, "likeCount") for x in yt_s) + sum(num(x, "likes") for x in fb_s)
        comments = sum(num(x, "commentCount") for x in yt_s) + sum(num(x, "comments") for x in fb_s)
        avg_views = (views / len(posted)) if posted else 0.0
        total_links = int(g.get("total") or len(links))
        done_links = int(g.get("done") or 0)
        remaining = max(0, total_links - done_links)
        shot = next((v for v in mine if (jobs.project_dir(v["id"]) / "thumbnail.jpg").exists()), None)

        # Scoring: unavailable/exhausted sources always sink; proven high-view sources with remaining episodes rise to #1
        if remaining == 0:
            score = 0
            reason = "Đã làm hết video trong nhóm này"
        else:
            score = 35
            if posted:
                if avg_views >= 10000:
                    score += 45
                elif avg_views >= 3000:
                    score += 35
                elif avg_views >= 800:
                    score += 24
                elif avg_views >= 200:
                    score += 14
                else:
                    score += 5
                if (likes + comments * 3) / max(1, views) >= 0.04:
                    score += 8
            else:
                score += 18  # Fresh untapped group
            if g.get("series") and posted and remaining > 0:
                score += 10  # Keep momentum on an active series
            if remaining >= 3:
                score += 4
            score = min(100, score)
            if posted and avg_views >= 800:
                reason = f"Hiệu suất tốt ({int(avg_views):,} view/tập · còn {remaining} tập mới)"
            elif posted:
                reason = f"Đang làm dở ({len(posted)} đã đăng · còn {remaining} tập mới)"
            else:
                reason = f"Nguồn mới chưa khai thác (còn {remaining} video)"

        items.append({
            "index": idx,
            "pick": g.get("pick") or name or f"group_{idx}",
            "name": g.get("name") or name or f"Nhóm #{idx + 1}",
            "note": g.get("note") or "",
            "series": bool(g.get("series")),
            "total": total_links,
            "done": done_links,
            "remaining": remaining,
            "posted": len(posted),
            "views": views,
            "avg_views": int(round(avg_views)),
            "likes": likes,
            "comments": comments,
            "score": score,
            "reason": reason,
            "thumb": f"/thumb/{shot['id']}/thumbnail.jpg?w=320" if shot else "",
            "links": links,
        })
    items.sort(key=lambda x: (-x["score"], -x["views"], -x["remaining"], x["index"]))
    top_n = 0
    for rank, it in enumerate(items, 1):
        it["rank"] = rank
        it["recommended"] = it["remaining"] > 0 and top_n < 3
        if it["recommended"]:
            top_n += 1
    return {
        "channel_id": cid,
        "recommended": [it for it in items if it["recommended"]],
        "groups": items,
        "total_links": sum(it["total"] for it in items),
        "remaining_links": sum(it["remaining"] for it in items),
    }


# ------------------------------------------------------------------ 4. Chrome Extension Bridge (/api/ext/*)
def _ext_cast_items(cid: int) -> list[dict]:
    ch = db.get_channel(cid) or {}
    cfg = ch.get("config") or {}
    style_ref = flowdraw.style_base(cid, cfg, person=True)
    style_url = f"/api/ext/file?path={style_ref}" if style_ref and style_ref.exists() else ""
    out = []
    for c in cast.load(cid):
        name = str(c.get("name") or "").strip()
        if not name:
            continue
        sl = cast.slug(name)
        look = str(c.get("look") or c.get("description") or "").strip()
        views = {}
        for vw in ("portrait", "front", "left", "right", "back"):
            f = sets.pic(cid, name, vw)
            views[vw] = {
                "exists": f.exists(),
                "url": f"/api/channels/{cid}/cast/{sl}/view/{vw}.jpg" if vw != "portrait" else f"/api/ext/cast/{cid}/{sl}/portrait",
                "mtime": int(f.stat().st_mtime) if f.exists() else 0,
            }
        front_prompt = (
            f"Full-body character reference sheet of {name}, standing straight facing forward on a clean neutral light grey "
            f"background, head to shoes clearly visible, consistent proportions and outfit: {look}. "
            "No text, no labels, no watermark."
        )
        out.append({
            "name": name,
            "slug": sl,
            "look": look,
            "prompt": front_prompt,
            "views": views,
            "ref_urls": [u for u in [views["front"]["url"] if views["front"]["exists"] else "", style_url] if u],
        })
    return out


@router.get("/api/ext/ping")
def ext_ping():
    return {"ok": True, "app": "VideoFactory Studio", "version": "2.0", "channels": len(db.list_channels())}


@router.get("/api/ext/workspace")
def ext_workspace():
    chans = [c for c in db.list_channels() if not (c.get("config") or {}).get("handed_over")]
    vids = db.list_videos()[:80]
    return {
        "channels": [
            {"id": c["id"], "name": c["name"], "language": (c.get("config") or {}).get("language") or "vi",
             "content_type": (c.get("config") or {}).get("content_type") or "facts",
             "flow_url": (c.get("config") or {}).get("flow_url") or ""}
            for c in chans
        ],
        "videos": [
            {"id": v["id"], "channel_id": v["channel_id"], "title": v.get("title") or v.get("topic") or f"Video #{v['id']}",
             "status": v.get("status") or "", "updated_at": v.get("updated_at") or 0}
            for v in vids
        ],
    }


@router.get("/api/ext/channels/{cid}/cast")
def ext_channel_cast(cid: int):
    if not db.get_channel(cid):
        raise HTTPException(404, "Không tìm thấy kênh.")
    return {"channel_id": cid, "cast": _ext_cast_items(cid)}


@router.get("/api/ext/cast/{cid}/{slug}/portrait")
def ext_cast_portrait(cid: int, slug: str):
    from fastapi.responses import FileResponse

    who = next((c for c in cast.load(cid) if cast.slug(c["name"]) == slug), None)
    if not who:
        raise HTTPException(404)
    f = cast.portrait(cid, who["name"])
    if not f.exists():
        raise HTTPException(404)
    return FileResponse(f, headers={"Cache-Control": "no-store"})


@router.get("/api/ext/file")
def ext_safe_file(path: str):
    """Serve an approved local reference image inside config.DATA for the Chrome Extension to attach to Flow."""
    from fastapi.responses import FileResponse

    p = Path(path).resolve()
    data_root = config.DATA.resolve()
    if data_root not in p.parents or not p.is_file() or p.suffix.lower() not in (".png", ".jpg", ".jpeg", ".webp", ".mp4"):
        raise HTTPException(403, "Đường dẫn không hợp lệ.")
    return FileResponse(p, headers={"Cache-Control": "no-store"})


@router.get("/api/ext/videos/{vid}/items")
def ext_video_items(vid: int):
    """Everything the Chrome Extension Side Panel needs for human-in-the-loop generation:
    Characters (cast), Scene Images (scenes), and Video Clips (clips), with editable prompts & reference URLs."""
    v = db.get_video(vid)
    if not v:
        raise HTTPException(404, "Không tìm thấy video.")
    cid = v["channel_id"]
    ch = db.get_channel(cid) or {}
    cfg = ch.get("config") or {}
    sb = jobs.load_storyboard(vid) or {}
    proj = jobs.project_dir(vid)

    # 1. Cast
    cast_items = _ext_cast_items(cid)

    # 2. Scene images
    scenes_out = []
    style_place = flowdraw.style_base(cid, cfg, person=False)
    for i, sc in enumerate(sb.get("scenes") or []):
        _, img_f = jobs.scene_files(vid, i)
        refs = []
        for nm in (sc.get("cast") or [])[:2]:
            for vw in ("front", "portrait"):
                pf = sets.pic(cid, str(nm), vw)
                if pf.exists():
                    refs.append({"label": str(nm), "url": f"/api/ext/file?path={pf}"})
                    break
        if style_place and style_place.exists():
            refs.append({"label": "Style mẫu", "url": f"/api/ext/file?path={style_place}"})
        scenes_out.append({
            "index": i,
            "scene_no": i + 1,
            "chapter": sc.get("chapter") or "",
            "narration": sc.get("narration") or "",
            "prompt": sc.get("image_prompt") or "",
            "has_graphic": bool(sc.get("graphic")),
            "has_image": img_f.exists(),
            "image_url": f"/thumb/{vid}/images/{img_f.name}?w=640" if img_f.exists() else "",
            "refs": refs,
            "cast": sc.get("cast") or [],
        })

    # 3. Video clips (prefer flow/prompts/*.txt when packed by flow_pack, else storyboard scenes with video_prompt)
    clips_out = []
    flow_prompts_dir = proj / "flow" / "prompts"
    if flow_prompts_dir.is_dir():
        assets_map = {}
        aj = proj / "flow" / "assets.json"
        if aj.exists():
            try:
                for it in json.loads(aj.read_text(encoding="utf-8")).get("items") or []:
                    if it.get("name") and it.get("file"):
                        assets_map[it["name"]] = it["file"]
            except Exception:  # noqa: BLE001
                pass
        for pf in sorted(flow_prompts_dir.glob("*.txt")):
            txt = pf.read_text(encoding="utf-8")
            cid_stem = pf.stem
            dur_m = re.search(r"^# duration:\s*(\d+)", txt, re.M)
            sc_m = re.search(r"^# scenes:\s*(.+)$", txt, re.M)
            body = "\n".join(ln for ln in txt.splitlines() if not ln.startswith("# ")).strip()
            refs = []
            for ref_name in dict.fromkeys(re.findall(r"@([A-Za-z0-9_]+)", body)):
                fp = assets_map.get(ref_name)
                if fp and Path(fp).exists():
                    refs.append({"label": f"@{ref_name}", "url": f"/api/ext/file?path={fp}"})
            clip_f = proj / "flow" / "clips" / f"{cid_stem}.mp4"
            clips_out.append({
                "id": cid_stem,
                "source": "flow_pack",
                "scenes": sc_m.group(1).strip() if sc_m else cid_stem,
                "duration": int(dur_m.group(1)) if dur_m else 8,
                "prompt": body,
                "raw": txt,
                "has_clip": clip_f.exists(),
                "clip_url": f"/api/ext/file?path={clip_f}" if clip_f.exists() else "",
                "refs": refs,
            })
    else:
        for i, sc in enumerate(sb.get("scenes") or []):
            vp = str(sc.get("video_prompt") or "").strip()
            if not vp:
                continue
            cf = jobs.clip_file(vid, i)
            _, img_f = jobs.scene_files(vid, i)
            clips_out.append({
                "id": f"s{i + 1:03d}",
                "source": "storyboard",
                "scene_index": i,
                "scenes": str(i + 1),
                "duration": 6,
                "prompt": vp,
                "has_clip": cf.exists(),
                "clip_url": f"/api/ext/file?path={cf}" if cf.exists() else "",
                "refs": [{"label": f"Cảnh {i + 1}", "url": f"/api/ext/file?path={img_f}"}] if img_f.exists() else [],
            })

    meta = v.get("meta") or {}
    scenes_done = sum(1 for s in scenes_out if s["has_image"] or s["has_graphic"])
    clips_done = sum(1 for c in clips_out if c["has_clip"])
    cast_done = sum(1 for c in cast_items if (c.get("views") or {}).get("front", {}).get("exists"))
    return {
        "video": {
            "id": vid,
            "channel_id": cid,
            "title": v.get("title") or v.get("topic") or "",
            "status": v.get("status") or "",
            "flow_url": cfg.get("flow_url") or "",
            "flow_wait": meta.get("flow_wait"),
        },
        "summary": {
            "scenes_done": scenes_done,
            "scenes_total": len(scenes_out),
            "clips_done": clips_done,
            "clips_total": len(clips_out),
            "cast_done": cast_done,
            "cast_total": len(cast_items),
            "all_images_ready": len(scenes_out) > 0 and scenes_done >= len(scenes_out),
            "all_clips_ready": len(clips_out) == 0 or clips_done >= len(clips_out),
        },
        "cast": cast_items,
        "scenes": scenes_out,
        "clips": clips_out,
        "thumbnail": _ext_thumb_item(vid, cid, cfg, sb, proj),
    }


def _ext_thumb_item(vid: int, cid: int, cfg: dict, sb: dict, proj) -> dict:
    """The video's thumbnail picture, drawn on Flow by hand like a scene (#129, owner 2026-12-19: the thumbnail on
    Flow, not on the 4090): its words (the people in the reference pictures, no text in the picture) and references."""
    want = [str(n) for n in (sb.get("thumbnail_cast") or [])][:2]
    if not want:   # the scenes' main people
        seen: dict = {}
        for sc in sb.get("scenes") or []:
            for n in sc.get("cast") or []:
                seen[n] = seen.get(n, 0) + 1
        want = [n for n, _ in sorted(seen.items(), key=lambda x: -x[1])][:1]
    refs = []
    for nm in want:
        for vw in ("front", "portrait"):
            pf = sets.pic(cid, nm, vw)
            if pf.exists():
                refs.append({"label": nm, "url": f"/api/ext/file?path={pf}"})
                break
    words = str(sb.get("thumbnail_prompt") or "").strip()
    if refs:
        words += " The people are " + " and ".join(r["label"] for r in refs) + ", exactly as in the reference pictures: the same faces, hair and clothes."
    words += " A YouTube thumbnail picture, 16:9: no text, letters or signs."
    bg = proj / "thumb_bg.png"
    return {"prompt": words.strip(), "has_bg": bg.exists(), "lines": list(sb.get("thumbnail_lines") or []),
            "image_url": f"/api/ext/file?path={bg}" if bg.exists() else "", "refs": refs}


_ACTIVE_PUSH: dict = {"nonce": 0}


def set_active_push(
    cid: int = 0,
    vid: int = 0,
    tab: str = "scenes",
    scene_index: int = -1,
    slug: str = "",
    clip_id: str = "",
    auto_inject: bool = False,
) -> dict:
    """Record the latest item pushed from Video Factory (or pipeline pause) so the Chrome Extension jumps right to it."""
    global _ACTIVE_PUSH
    _ACTIVE_PUSH = {
        "nonce": int(time.time() * 1000),
        "ts": int(time.time()),
        "cid": int(cid or 0),
        "vid": int(vid or 0),
        "tab": tab if tab in ("cast", "scenes", "clips") else "scenes",
        "scene_index": int(scene_index if scene_index is not None else -1),
        "slug": str(slug or ""),
        "clip_id": str(clip_id or ""),
        "auto_inject": bool(auto_inject),
    }
    return dict(_ACTIVE_PUSH)


@router.get("/api/ext/active")
def ext_get_active():
    return dict(_ACTIVE_PUSH)


@router.post("/api/ext/active")
def ext_set_active(body: dict):
    return set_active_push(
        cid=int(body.get("cid") or 0),
        vid=int(body.get("vid") or 0),
        tab=str(body.get("tab") or "scenes"),
        scene_index=int(body.get("scene_index") if body.get("scene_index") is not None else -1),
        slug=str(body.get("slug") or ""),
        clip_id=str(body.get("clip_id") or ""),
        auto_inject=bool(body.get("auto_inject", True)),
    )


@router.post("/api/ext/channels/{cid}/cast/prompt")
def ext_update_cast_prompt(cid: int, body: dict):
    """Save a human-edited character description directly on the channel even before any video exists."""
    slug = str(body.get("slug") or "")
    prompt = str(body.get("prompt") or "").strip()
    if not prompt:
        raise HTTPException(400, "Mô tả nhân vật không được để trống.")
    items = cast.load(cid)
    who = next((c for c in items if cast.slug(c["name"]) == slug), None)
    if not who:
        raise HTTPException(404, "Không tìm thấy nhân vật.")
    who["look"] = prompt
    cast.save(cid, items)
    return {"ok": True}


@router.post("/api/ext/videos/{vid}/continue")
def ext_continue_video(vid: int, body: dict | None = None):
    """Owner finished drawing/approving Flow images or clips via Chrome Extension -> resume video pipeline."""
    v = db.get_video(vid)
    if not v:
        raise HTTPException(404, "Không tìm thấy video.")
    meta = dict(v.get("meta") or {})
    fw = meta.get("flow_wait") or {}
    stage = str((body or {}).get("stage") or fw.get("stage") or "images")
    force = bool((body or {}).get("force"))
    sb = jobs.load_storyboard(vid) or {}
    scenes = sb.get("scenes") or []

    if stage == "images":
        missing = [i for i in range(len(scenes)) if not jobs.scene_files(vid, i)[1].exists()]
        if missing and not force:
            nums = ", ".join(str(i + 1) for i in missing[:8]) + ("…" if len(missing) > 8 else "")
            raise HTTPException(400, f"Còn {len(missing)} cảnh chưa có ảnh (Cảnh {nums}). Hãy lưu đủ ảnh hoặc xác nhận bỏ qua cảnh thiếu.")
        if missing and force:
            # Fill skipped scenes with nearest existing scene image (or dark frame) so FFmpeg render never fails
            existing = [jobs.scene_files(vid, i)[1] for i in range(len(scenes)) if jobs.scene_files(vid, i)[1].exists()]
            if existing:
                for i in missing:
                    _, dst = jobs.scene_files(vid, i)
                    dst.parent.mkdir(parents=True, exist_ok=True)
                    dst.write_bytes(existing[0].read_bytes())
        meta["flow_images_done"] = True
        if (meta.get("flow_wait") or {}).get("stage") == "images":
            meta.pop("flow_wait", None)
        db.update_video(vid, meta=meta, error="")
        db.log(vid, "Đã xác nhận đủ ảnh Google Flow từ Chrome Extension → tiếp tục dựng video.")
        jobs.enqueue(vid)
        return {"ok": True, "stage": "images", "resumed": True}

    if stage == "clips":
        meta["flow_clips_done"] = True
        if (meta.get("flow_wait") or {}).get("stage") == "clips":
            meta.pop("flow_wait", None)
        db.update_video(vid, meta=meta, error="")
        db.log(vid, "Đã xác nhận xong clip Google Flow từ Chrome Extension → tiếp tục dựng video.")
        jobs.enqueue(vid)
        return {"ok": True, "stage": "clips", "resumed": True}

    raise HTTPException(400, "stage phải là images hoặc clips.")


def _refresh_flow_wait(vid: int) -> None:
    """Keep meta.flow_wait progress count in sync whenever an image or clip is uploaded from Extension."""
    v = db.get_video(vid)
    if not v:
        return
    meta = dict(v.get("meta") or {})
    fw = meta.get("flow_wait")
    if not isinstance(fw, dict):
        return
    sb = jobs.load_storyboard(vid) or {}
    n = len(sb.get("scenes") or [])
    if fw.get("stage") == "images" and n:
        missing = [i for i in range(n) if not jobs.scene_files(vid, i)[1].exists()]
        fw = {**fw, "missing": missing, "total": n, "done": n - len(missing)}
        meta["flow_wait"] = fw
        step_txt = (f"Đã đủ {n}/{n} ảnh Google Flow — bấm 'Dựng tiếp' để xuất video"
                    if not missing else f"Chờ vẽ thủ công trên Google Flow ({len(missing)}/{n} ảnh cảnh qua Chrome Extension)")
        db.update_video(vid, step=step_txt, meta=meta)
    elif fw.get("stage") == "clips":
        prev = list(fw.get("missing") or [])
        missing = [i for i in prev if not jobs.clip_file(vid, int(i)).exists()]
        total = int(fw.get("total") or len(prev))
        fw = {**fw, "missing": missing, "done": max(0, total - len(missing))}
        meta["flow_wait"] = fw
        db.update_video(vid, meta=meta)


@router.post("/api/ext/videos/{vid}/prompt")
def ext_update_prompt(vid: int, body: dict):
    """Save a human-edited prompt from the Chrome Extension back into storyboard.json or flow/prompts/*.txt."""
    v = db.get_video(vid)
    if not v:
        raise HTTPException(404, "Không tìm thấy video.")
    kind = str(body.get("kind") or "")
    prompt = str(body.get("prompt") or "").strip()
    if not prompt:
        raise HTTPException(400, "Prompt không được để trống.")
    if kind == "cast":
        cid = v["channel_id"]
        slug = str(body.get("slug") or "")
        items = cast.load(cid)
        who = next((c for c in items if cast.slug(c["name"]) == slug), None)
        if not who:
            raise HTTPException(404, "Không tìm thấy nhân vật.")
        who["look"] = prompt
        cast.save(cid, items)
        return {"ok": True}
    sb = jobs.load_storyboard(vid) or {}
    if kind == "thumbnail":   # the words the panel adds (people, no text) are added again when it is shown
        for cut in (" The people are ", " A YouTube thumbnail picture"):
            prompt = prompt.split(cut)[0].strip() or prompt
        sb["thumbnail_prompt"] = prompt
        jobs.save_storyboard(vid, sb)
        return {"ok": True}
    if kind == "scene":
        idx = int(body.get("index", -1))
        scenes = sb.get("scenes") or []
        if not 0 <= idx < len(scenes):
            raise HTTPException(404, "Không tìm thấy cảnh.")
        scenes[idx]["image_prompt"] = prompt
        jobs.save_storyboard(vid, sb)
        return {"ok": True}
    if kind == "clip":
        clip_id = str(body.get("clip_id") or "")
        pf = jobs.project_dir(vid) / "flow" / "prompts" / f"{clip_id}.txt"
        if pf.exists():
            headers = [ln for ln in pf.read_text(encoding="utf-8").splitlines() if ln.startswith("# ")]
            pf.write_text("\n".join([*headers, prompt]) + "\n", encoding="utf-8")
            return {"ok": True}
        idx = int(body.get("scene_index", -1))
        scenes = sb.get("scenes") or []
        if 0 <= idx < len(scenes):
            scenes[idx]["video_prompt"] = prompt
            jobs.save_storyboard(vid, sb)
            return {"ok": True}
        raise HTTPException(404, "Không tìm thấy clip.")
    raise HTTPException(400, "Loại prompt không hợp lệ (cast | scene | clip).")


def _decode_data_url(data_url: str) -> bytes:
    payload = data_url.split(",", 1)[-1]
    return base64.b64decode(payload)


@router.post("/api/ext/upload")
async def ext_upload_result(
    kind: str = Form(...),
    cid: int = Form(0),
    vid: int = Form(0),
    slug: str = Form(""),
    view: str = Form("front"),
    scene_index: int = Form(-1),
    clip_id: str = Form(""),
    data_url: str = Form(""),
    file: UploadFile | None = File(None),
):
    """Save an approved image or video clip directly from Google Flow (via the Chrome Extension) into Video Factory."""
    raw = await file.read() if file is not None else (_decode_data_url(data_url) if data_url else b"")
    if not raw:
        raise HTTPException(400, "Chưa có dữ liệu ảnh hoặc clip để lưu.")

    if kind == "cast":
        who = next((c for c in cast.load(cid) if cast.slug(c["name"]) == slug), None)
        if not who:
            raise HTTPException(404, "Không tìm thấy nhân vật.")
        target = sets.pic(cid, who["name"], view if view in ("portrait", "front", "left", "right", "back") else "front")
        target.parent.mkdir(parents=True, exist_ok=True)
        if target.exists():
            jobs.keep_version(target, "ext-flow")
        target.write_bytes(raw)
        return {"ok": True, "saved": str(target)}

    if kind == "scene":
        if not db.get_video(vid) or scene_index < 0:
            raise HTTPException(400, "Thiếu video hoặc chỉ số cảnh.")
        _, target = jobs.scene_files(vid, scene_index)
        target.parent.mkdir(parents=True, exist_ok=True)
        if target.exists():
            jobs.keep_version(target, "ext-flow")
        target.write_bytes(raw)
        db.log(vid, f"Chrome Extension đã lưu ảnh cảnh {scene_index + 1} từ Google Flow.")
        _refresh_flow_wait(vid)
        return {"ok": True, "saved": str(target), "url": f"/thumb/{vid}/images/{target.name}?w=640"}

    if kind == "clip":
        if not db.get_video(vid):
            raise HTTPException(404, "Không tìm thấy video.")
        proj = jobs.project_dir(vid)
        if clip_id and (proj / "flow" / "prompts" / f"{clip_id}.txt").exists():
            target = proj / "flow" / "clips" / f"{clip_id}.mp4"
        elif scene_index >= 0:
            target = jobs.clip_file(vid, scene_index)
        else:
            raise HTTPException(400, "Thiếu clip_id hoặc scene_index.")
        target.parent.mkdir(parents=True, exist_ok=True)
        if target.exists():
            jobs.keep_version(target, "ext-flow")
        target.write_bytes(raw)
        db.log(vid, f"Chrome Extension đã lưu clip {target.name} từ Google Flow.")
        _refresh_flow_wait(vid)
        return {"ok": True, "saved": str(target)}

    if kind == "thumbnail":
        if not db.get_video(vid):
            raise HTTPException(404, "Không tìm thấy video.")
        proj = jobs.project_dir(vid)
        target = proj / "thumb_bg.png"
        if target.exists():
            jobs.keep_version(target, "ext-flow")
        target.write_bytes(raw)
        db.log(vid, "Chrome Extension đã lưu ảnh nền thumbnail từ Google Flow.")
        return {"ok": True, "saved": str(target)}

    raise HTTPException(400, "kind phải là cast | scene | clip | thumbnail.")


# ------------------------------------------------------------------ 5. Peer GPU Lease & Prompt Studio (/api/studio/peers/*)
@router.get("/api/studio/peers/catalog")
def studio_peer_catalog():
    return {
        "workflows": peer_studio._workflow_entries(),
        "styles": peer_studio.PROMPT_STYLES,
        "aspects": peer_studio.ASPECT_PRESETS,
        "leases": peer_studio.list_leases(),
    }


@router.get("/api/studio/peers/leases")
def studio_peer_leases():
    return {"leases": peer_studio.list_leases()}


@router.post("/api/studio/peers/borrow")
def studio_peer_borrow(body: dict):
    try:
        lease = peer_studio.borrow_peer(str(body.get("url") or body.get("name") or ""), float(body.get("hours") or 2.0))
        return {"ok": True, "lease": lease, "leases": peer_studio.list_leases()}
    except ValueError as e:
        raise HTTPException(400, str(e)) from None


@router.post("/api/studio/peers/release")
def studio_peer_release(body: dict):
    res = peer_studio.return_peer(str(body.get("url") or body.get("name") or ""))
    return {**res, "leases": peer_studio.list_leases()}


@router.get("/api/studio/peers/models")
def studio_peer_models(url: str = ""):
    if not url:
        return peer_studio.probe_comfy_models(str(config.get("comfy_url") or "http://127.0.0.1:8188"))
    return peer_studio.peer_models(url)


@router.post("/api/studio/peers/enhance-prompt")
def studio_peer_enhance_prompt(body: dict):
    try:
        return peer_studio.enhance_prompt(
            str(body.get("prompt") or ""),
            style_id=str(body.get("style") or "raw"),
            cid=int(body.get("cid") or 0),
        )
    except ValueError as e:
        raise HTTPException(400, str(e)) from None


@router.get("/api/studio/peers/draws")
def studio_peer_draws(limit: int = 24):
    return {"draws": peer_studio.list_peer_draws(limit=max(1, min(80, int(limit or 24))))}


@router.post("/api/studio/peers/draw")
def studio_peer_draw(body: dict):
    try:
        return peer_studio.start_peer_draw(body or {})
    except ValueError as e:
        raise HTTPException(400, str(e)) from None


@router.get("/api/studio/peers/draws/{draw_id}/image")
def studio_peer_draw_image(draw_id: str, dl: int = 0):
    from fastapi.responses import FileResponse

    p = peer_studio.draw_image_path(draw_id)
    if not p:
        raise HTTPException(404, "Không tìm thấy ảnh này.")
    return FileResponse(p, filename=f"vf_peer_{draw_id}.png" if dl else None, headers={"Cache-Control": "max-age=3600"})


@router.delete("/api/studio/peers/draws/{draw_id}")
def studio_peer_draw_delete(draw_id: str):
    return peer_studio.delete_peer_draw(draw_id)


@router.post("/api/studio/draws/apply")
def studio_draw_apply(body: dict):
    try:
        res = peer_studio.apply_studio_image(body or {})
        if res.get("target") == "brand" and body.get("cid"):
            ch = db.get_channel(int(body["cid"]))
            if ch:
                res["platforms"] = channel_platforms(ch)
        return res
    except ValueError as e:
        raise HTTPException(400, str(e)) from None


# ------------------------------------------------------------------ 6. Platform Branding: AI Suggest & Avatar/Cover Gen
@router.post("/api/studio/channels/{cid}/platforms/{pid}/suggest")
def studio_platform_suggest(cid: int, pid: str):
    if pid not in PLATFORM_IDS:
        raise HTTPException(404, "Nền tảng không hợp lệ.")
    meta = next((p for p in PLATFORMS if p["id"] == pid), {})
    try:
        sug = peer_studio.ai_suggest_platform(cid, pid, platform_name=meta.get("name", pid))
        return {"ok": True, "suggest": sug}
    except ValueError as e:
        raise HTTPException(400, str(e)) from None


@router.post("/api/studio/channels/{cid}/platforms/{pid}/art/generate")
def studio_platform_art_generate(cid: int, pid: str, body: dict):
    if pid not in PLATFORM_IDS:
        raise HTTPException(404, "Nền tảng không hợp lệ.")
    try:
        return peer_studio.start_platform_art(cid, pid, body or {})
    except ValueError as e:
        raise HTTPException(400, str(e)) from None


@router.get("/api/studio/platforms/art/tasks/{tid}")
def studio_platform_art_task(tid: str):
    return peer_studio.get_platform_art_task(tid)


@router.post("/api/studio/channels/{cid}/platforms/{pid}/art/upload")
async def studio_platform_art_upload(
    cid: int,
    pid: str,
    kind: str = Form("cover"),
    apply_all: int = Form(0),
    push_youtube: int = Form(0),
    draw_id: str = Form(""),
    data_url: str = Form(""),
    file: UploadFile | None = File(None),
):
    if pid not in PLATFORM_IDS:
        raise HTTPException(404, "Nền tảng không hợp lệ.")
    raw = b""
    if file is not None:
        raw = await file.read(peer_studio.MAX_UPLOAD + 1)
        if len(raw) > peer_studio.MAX_UPLOAD:
            raise HTTPException(400, "Ảnh quá lớn (tối đa 20 MB).")
    elif draw_id:
        dp = peer_studio.draw_image_path(draw_id)
        if dp:
            raw = dp.read_bytes()
    elif data_url:
        raw = _decode_data_url(data_url)
    if not raw:
        raise HTTPException(400, "Chưa có dữ liệu ảnh để lưu.")
    try:
        res = peer_studio.save_platform_art_bytes(
            cid=cid,
            pid=pid,
            kind=kind,
            raw_bytes=raw,
            apply_all=bool(apply_all),
            push_youtube=bool(push_youtube),
        )
        return {**res, "platforms": channel_platforms(db.get_channel(cid))}
    except ValueError as e:
        raise HTTPException(400, str(e)) from None


@router.post("/api/studio/channels/{cid}/platforms/{pid}/art/sync")
def studio_platform_art_sync(cid: int, pid: str, body: dict | None = None):
    if pid not in PLATFORM_IDS:
        raise HTTPException(404, "Nền tảng không hợp lệ.")
    try:
        res = peer_studio.sync_platform_art(cid, pid, url=str((body or {}).get("url") or ""))
        return {**res, "platforms": channel_platforms(db.get_channel(cid))}
    except Exception as e:  # noqa: BLE001
        raise HTTPException(400, str(e)) from None
