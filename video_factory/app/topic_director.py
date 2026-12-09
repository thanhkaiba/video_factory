"""The director proposes the next video's topic from how the channel's earlier videos did.

The owner, 2026-12-09: "Tạo video" opens with the director's proposal already there - what the earlier episodes say
(who kept the viewers, who lost them, what the comments ask for, what the series has already used) and 3-5 topics
with why and a working title. One AI call, kept for a few hours per channel; the chosen proposal's reasons go into
the new video's notes for the writer.

What it reads, all of it optional (a missing piece is left out, never guessed):
- each earlier video: title, topic, the owner's notes, when it went up, its length and what it cost (meta);
- YouTube numbers: views/likes/comments (meta.stats) and, when the channel's sign-in carries the Analytics permission,
  the share of each video watched, the seconds watched and the subscribers it brought (youtube.video_report);
- the comments the app read under each video (comments.py);
- the series: story machinery already used (cast.devices) and what earlier episodes established (cast.facts);
- the channel's topic lines (pillars), audience and the owner's script rules.
"""
from __future__ import annotations

import hashlib
import json
import time

from . import cast, config, db, llm
from .pipeline import script

CACHE_SEC = 4 * 3600
MAX_VIDEOS = 10       # the newest earlier videos weighed
GONE = ("cancelled",)

SCHEMA = {
    "type": "object",
    "properties": {
        "assessment": {"type": "string"},
        "keep": {"type": "array", "items": {"type": "string"}},
        "change": {"type": "array", "items": {"type": "string"}},
        "proposals": {"type": "array", "items": {"type": "object", "properties": {
            "topic": {"type": "string"}, "title": {"type": "string"}, "why": {"type": "string"},
        }, "required": ["topic", "title", "why"], "additionalProperties": False}},
    },
    "required": ["assessment", "keep", "change", "proposals"],
    "additionalProperties": False,
}


def _cache_file(cid: int):
    return config.DATA / "director" / f"topics_{cid}.json"


def _label(v: dict) -> str:
    ep = (v.get("meta") or {}).get("episode")
    return f"Tập {ep}" if ep else f"Video #{v['id']}"


def _day(ts) -> str:
    try:
        return time.strftime("%Y-%m-%d", time.localtime(float(ts)))
    except (TypeError, ValueError):
        return ""


def _comments(v: dict, limit: int = 6) -> list[str]:
    """The viewers' own words under a video, most liked first (what the app's comment replies read)."""
    try:
        from . import comments

        items = list((comments.load(v["id"]).get("items") or {}).values())
    except Exception:
        items = []
    items = [x for x in items if isinstance(x, dict) and not x.get("own") and str(x.get("text") or "").strip()]
    items.sort(key=lambda x: -int(x.get("likes") or 0))
    return [" ".join(str(x["text"]).split())[:200] for x in items[:limit]]


def _analytics(cid: int, made: list[dict]) -> tuple[dict, str]:
    """({youtube id: numbers}, why there are none). Never raises: no permission, no sign-in or no network is a reason."""
    ids, since = [], ""
    for v in made:
        m = v.get("meta") or {}
        ids += [x for x in (v.get("youtube_id"), m.get("teaser_id")) if x]
        d = _day(m.get("published_at"))
        since = min(since, d) if since and d else (since or d)
    if not ids:
        return {}, "chưa có video nào lên YouTube"
    try:
        from .pipeline import youtube

        return youtube.video_report(cid, ids, since or "2020-01-01"), ""
    except Exception as e:   # the scope missing (connected before Analytics was asked), the network, the quota
        return {}, str(e)[:200]


def gather(ch: dict) -> dict:
    """Everything the director weighs, as plain data (no AI): {made: [...], planned: [...], analytics_note, ...}."""
    cid = ch["id"]
    vids = [v for v in db.list_videos(cid) if v.get("status") not in GONE]
    made = [v for v in vids if v.get("youtube_id") or v.get("status") == "published"][:MAX_VIDEOS]
    planned = [v for v in vids if v not in made and not v.get("youtube_id")][:6]
    numbers, why_none = _analytics(cid, made)
    rows = []
    for v in made:
        m = v.get("meta") or {}
        st = m.get("stats") or {}
        a = numbers.get(v.get("youtube_id") or "") or {}
        t = numbers.get(m.get("teaser_id") or "") or {}
        cost = m.get("cost") or {}
        rows.append({
            "id": v["id"], "label": _label(v), "title": v.get("title") or "", "topic": v.get("topic") or "",
            "notes": " ".join(str(v.get("notes") or "").split())[:400], "published": _day(m.get("published_at")),
            "minutes": round(float(m.get("duration") or 0) / 60, 1),
            "cost_usd": round(float(cost.get("ai_cost_usd") or 0) + sum(float((s or {}).get("api_usd") or 0) for s in (cost.get("steps") or {}).values()), 2) if isinstance(cost, dict) else 0,
            "views": int(a.get("views") or st.get("viewCount") or 0), "likes": int(st.get("likeCount") or 0),
            "comments_n": int(st.get("commentCount") or 0),
            "watched_pct": round(a["avp"], 1) if a.get("avp") is not None and a else None,
            "watched_sec": round(a["avd"]) if a.get("avd") is not None and a else None,
            "subs": a.get("subs") if a else None,
            "short": {"views": t.get("views"), "watched_pct": round(t["avp"], 1)} if t.get("avp") is not None and t else None,
            "comments": _comments(v),
        })
    serial = ch["config"].get("content_type") in script.STORY_KINDS
    return {
        "made": rows,
        "planned": [{"label": _label(v), "topic": v.get("topic") or "", "notes": " ".join(str(v.get("notes") or "").split())[:300]} for v in planned],
        "analytics": bool(numbers), "analytics_note": "" if numbers else why_none,
        "devices": cast.devices(cid) if serial else [], "facts": cast.facts(cid) if serial else [],
    }


def _brief(ch: dict, g: dict, count: int) -> str:
    cfg = ch["config"]
    lines = [f"Channel: {ch['name']}", f"Kind: {cfg.get('content_type', '')}, "
             + (f"Shorts of {cfg.get('duration_sec')} s" if cfg.get("format") == "short" else f"long videos of about {cfg.get('duration_min')} min"),
             f"Language of the videos: {cfg.get('language', 'vi')}"]
    for k, name in (("niche", "What the channel is"), ("audience", "Audience"), ("topics", "Topic lines (pillars)"),
                    ("script_rules", "The owner's rules for the scripts"), ("title_rules", "The owner's rules for titles")):
        if str(cfg.get(k) or "").strip():
            lines.append(f"{name}: {' '.join(str(cfg[k]).split())[:1200]}")
    lines.append("\nEARLIER VIDEOS, newest first" + ("" if g["analytics"] else
                 f" (no YouTube Analytics: {g['analytics_note'] or 'none'} - judge by views, likes and comments only)") + ":")
    for r in g["made"]:
        nums = [f"{r['views']} views", f"{r['likes']} likes", f"{r['comments_n']} comments"]
        if r["watched_pct"] is not None:
            nums.append(f"watched {r['watched_pct']}% on average ({r['watched_sec']} s)")
        if r["subs"] is not None:
            nums.append(f"{r['subs']} new subscribers")
        if r["short"]:
            nums.append(f"its Short: {r['short']['views']} views, watched {r['short']['watched_pct']}%")
        lines.append(f"- {r['label']} \"{r['title']}\" (up {r['published'] or '?'}, {r['minutes']} min, cost {r['cost_usd']} USD): "
                     + ", ".join(nums) + f"\n  topic: {r['topic'][:300]}"
                     + (f"\n  owner's notes: {r['notes']}" if r["notes"] else "")
                     + (("\n  viewers wrote: " + " | ".join(r["comments"])) if r["comments"] else ""))
    if not g["made"]:
        lines.append("(none yet: propose a strong first video)")
    if g["planned"]:
        lines.append("\nALREADY QUEUED OR BEING MADE (do not propose these again):")
        lines += [f"- {p['label']}: {p['topic'][:300]}" for p in g["planned"]]
    if g["devices"]:
        lines.append("\nSTORY MACHINERY THE SERIES ALREADY USED (never again, not even renamed):")
        lines += [f"- {cast.SERIAL.sub('', x)}" for x in g["devices"][-30:]]
    if g["facts"]:
        lines.append("\nESTABLISHED IN EARLIER EPISODES (a new episode may build on it, never contradict it):")
        lines += [f"- {cast.SERIAL.sub('', x)}" for x in g["facts"][-16:]]
    lines.append(f"\nPropose {count} topics.")
    return "\n".join(lines)


SYSTEM = (
    "You are the channel's director. Before the owner makes the next video you look at how the earlier ones did and "
    "propose what to make next, to keep the viewers the channel has and win more. Read the numbers as a producer "
    "would: the share of a video watched and the seconds watched say whether the story held people; views say whether "
    "the title, thumbnail and topic drew them; subscribers and comments say whether it made them come back. Few views "
    "early on mean little - say so rather than over-read them.\n"
    "Write in plain Vietnamese for the owner (no jargon, no English terms):\n"
    "- `assessment`: 2-4 sentences comparing the earlier videos with their numbers ('Tập 3 giữ người xem 41%, Tập 2 "
    "31%: mở đầu bằng xung đột giữ tốt hơn...'); when there are no numbers, say what you judge from instead.\n"
    "- `keep`: 1-3 short things to keep doing. `change`: 1-3 short things to change.\n"
    "- `proposals`: each a new video that follows from that judgement: `topic` (what the writer is given: the "
    "situation, the conflict or question, the angle - 1-3 sentences, in the channel's video language), `title` (a "
    "working title in the channel's video language), `why` (one sentence in Vietnamese: why this topic, tied to what "
    "the earlier videos showed). A series continues its world but never repeats its machinery; never propose a topic "
    "already made or queued."
)


def _key(ch: dict) -> str:
    vids = [(v["id"], v.get("status"), v.get("youtube_id")) for v in db.list_videos(ch["id"])]
    return hashlib.sha1(json.dumps([vids, ch["config"].get("topics"), ch["config"].get("niche")], ensure_ascii=False, default=str).encode()).hexdigest()[:16]


def propose(ch: dict, count: int = 4, fresh: bool = False) -> dict:
    """{assessment, keep, change, proposals: [{topic, title, why}], analytics, analytics_note, based_on, at, cached}.
    Kept CACHE_SEC per channel (and until a video of the channel is added, removed or goes up)."""
    count = max(3, min(5, int(count or 4)))
    f, key = _cache_file(ch["id"]), _key(ch)
    if not fresh:
        try:
            old = json.loads(f.read_text(encoding="utf-8"))
            if old.get("key") == key and time.time() - float(old.get("at") or 0) < CACHE_SEC:
                return {**old["out"], "at": old["at"], "cached": True}
        except (OSError, ValueError, KeyError, TypeError):
            pass
    if not script.has_key():
        return {"assessment": "", "keep": [], "change": [], "proposals": [], "analytics": False, "analytics_note": "",
                "based_on": 0, "error": "Chưa cấu hình AI ở trang Cài đặt nên đạo diễn chưa đề xuất được chủ đề."}
    g = gather(ch)
    role = "director" if llm.ready("director") else "writer"
    out = script._ask(SYSTEM, _brief(ch, g, count), SCHEMA, max_tokens=4000, role=role)
    props = [{"topic": str(p.get("topic") or "").strip(), "title": str(p.get("title") or "").strip()[:100],
              "why": str(p.get("why") or "").strip()} for p in out.get("proposals") or [] if str(p.get("topic") or "").strip()][:5]
    res = {"assessment": str(out.get("assessment") or "").strip(),
           "keep": [str(x).strip() for x in out.get("keep") or [] if str(x).strip()][:3],
           "change": [str(x).strip() for x in out.get("change") or [] if str(x).strip()][:3],
           "proposals": props, "analytics": g["analytics"], "analytics_note": g["analytics_note"], "based_on": len(g["made"])}
    now = time.time()
    try:
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_text(json.dumps({"at": now, "key": key, "out": res}, ensure_ascii=False, indent=1), encoding="utf-8")
    except OSError:
        pass
    return {**res, "at": now, "cached": False}


def note_for(why: str = "", advice: str = "") -> str:
    """What goes into the new video's notes for the writer when the owner took a proposal."""
    parts = []
    if why.strip():
        parts.append(f"Đạo diễn đề xuất chủ đề này vì: {why.strip()}")
    if advice.strip():
        parts.append(f"Nhận xét của đạo diễn về các tập trước: {advice.strip()}")
    return "\n".join(parts)
