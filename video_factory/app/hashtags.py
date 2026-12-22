"""The hashtags a video goes out with, on every place it is posted (owner, 2026-12-22: "khi đăng FB, YouTube, Shorts,
Reels nhớ hashtag các từ khoá hot"). A Vietsub video had none at all, and every Short only #shorts.

What is hot is asked of the viewers, not guessed: YouTube's own search box completes the video's main phrases with what
people type most, in the channel's language and country; the AI then picks, among those and the video's own names, the
few that are true of this video, written the way people there write them. Chosen once for a video (meta "hot_tags").
Nothing here stops a post: no answer means the video's own tags."""
from __future__ import annotations

import json
import re
import urllib.parse
import urllib.request

COUNTRY = {"vi": "VN", "ja": "JP", "de": "DE", "pl": "PL", "ro": "RO", "en": "US", "fr": "FR", "es": "ES", "it": "IT", "pt": "BR", "ko": "KR", "th": "TH", "id": "ID", "zh": "TW"}
MOST = {"youtube": 5, "shorts": 5, "facebook": 6, "reels": 6}   # (YouTube shows the first three; a wall of them reads as spam)
_TAG = re.compile(r"#[^\s#.,;:!?()\[\]\"'“”、。]+")


def suggestions(phrase: str, lang: str) -> list[str]:
    """What people type on YouTube after this phrase, the most typed first ([] when it cannot be asked)."""
    q = urllib.parse.urlencode({"client": "firefox", "ds": "yt", "hl": lang, "gl": COUNTRY.get(lang, ""), "q": phrase[:80]})
    try:
        with urllib.request.urlopen(urllib.request.Request(f"https://suggestqueries.google.com/complete/search?{q}",
                                                           headers={"User-Agent": "Mozilla/5.0"}), timeout=8) as r:
            raw = r.read()
            got = json.loads(raw.decode(r.headers.get_content_charset() or "utf-8", errors="replace"))
        return [str(x).strip() for x in got[1] if str(x).strip()][:10]
    except Exception:  # noqa: BLE001
        return []


def clean(words) -> list[str]:
    """Hashtags without their sign: one word each, letters and digits only, no doubles."""
    out, seen = [], set()
    for w in words or []:
        w = re.sub(r"[^\w]", "", str(w).replace("&", ""), flags=re.UNICODE)[:40]
        if len(w) > 1 and not w.isdigit() and w.casefold() not in seen and w.casefold() not in ("shorts", "reels"):
            seen.add(w.casefold())
            out.append(w)
    return out


SCHEMA = {"type": "object", "properties": {"hashtags": {"type": "array", "items": {"type": "string"}}}, "required": ["hashtags"], "additionalProperties": False}


def choose(title: str, description: str, tags: list[str], lang: str, niche: str = "", ask=None, suggest=suggestions) -> list[str]:
    """6 hashtags, the strongest first."""
    seeds = list(dict.fromkeys([*[t for t in tags or [] if str(t).strip()][:6], *([re.split(r"[:|–-]", re.sub(r"\[[^\]]*\]", "", title))[0].strip()] if title else [])]))[:7]
    found = {s: got for s in seeds if (got := suggest(s, lang))}
    if ask is None:
        from .pipeline import script

        ask = (lambda *a, **k: script._ask(*a, **k)) if script.has_key() else None
    if ask is not None:
        from . import languages

        try:
            name = languages.get(lang)["name"]
            out = ask(
                f"You choose the hashtags one video is posted with on YouTube, Shorts, Facebook and Reels, for viewers who read {name}. "
                "Return exactly 6, without '#', the strongest first: 1-2 that name this video's own film, series, place or subject, and "
                "4-5 that are searched a lot right now in its kind (the search box's completions below show what people really type; "
                "earlier = typed more). Each must be true of THIS video: never a trend, a star, a film or a news story it is not "
                f"about - that is misleading and gets a video limited. One joined word each, written the way {name} viewers write "
                "hashtags (Vietnamese: lower case, usually without accents, as in phimhoathinh, reviewphim; Japanese: as the words "
                "are written). No generic filler (viral, fyp, trending, xuhuong).",
                f"TITLE: {title}\nABOUT: {str(description or '')[:700]}\nCHANNEL: {niche[:200]}\nTAGS: {', '.join(tags or [])}\n\n"
                "WHAT PEOPLE TYPE:\n" + ("\n".join(f"- {s}: {' | '.join(v[:8])}" for s, v in found.items()) or "(not known)"),
                SCHEMA, max_tokens=800)
            got = clean(out.get("hashtags"))
            if len(got) >= 3:
                return got[:6]
        except Exception as e:  # noqa: BLE001 - its own tags below
            from . import llm

            if isinstance(e, llm.QuotaError):
                pass
    return clean([t for t in tags or [] if len(str(t)) <= 24])[:6]


def with_tags(text: str, tags: list[str], kind: str) -> str:
    """The post's words with its hashtags on the last line: those already in it count, none twice, never a wall."""
    text = str(text or "").rstrip()
    have = [t[1:].casefold() for t in _TAG.findall(text)]
    own = {"shorts": "shorts", "reels": "reels"}.get(kind)
    add = [t for t in clean(tags) if t.casefold() not in have][:max(0, MOST[kind] - len([h for h in have if h != own]))]
    if own and own not in have:
        add.insert(0, own)
    if not add:
        return text
    head, _, last = text.rpartition("\n")
    line = " ".join("#" + t for t in add)
    if last.strip() and all(w.startswith("#") for w in last.split()):   # (the line of hashtags that is there goes on)
        return f"{head}\n{last.rstrip()} {line}" if head else f"{last.rstrip()} {line}"
    return f"{text}\n\n{line}" if text else line


def of(vid: int, log=None) -> list[str]:
    """The video's hashtags, chosen the first time they are asked for and kept."""
    from . import db

    v = db.get_video(vid) or {}
    m = v.get("meta") or {}
    if m.get("hot_tags"):
        return list(m["hot_tags"])
    ch = db.get_channel(v.get("channel_id")) or {}
    cfg = ch.get("config") or {}
    lang = str((cfg.get("sub_lang") if cfg.get("content_type") == "vietsub" else "") or cfg.get("language") or "vi")
    try:
        got = choose(v.get("title") or v.get("topic") or "", m.get("description") or "", m.get("tags") or [], lang, str(cfg.get("niche") or ""))
    except Exception:  # noqa: BLE001 - a post never waits for its hashtags
        got = clean(m.get("tags"))[:6]
    if got:
        db.update_video(vid, meta={**db.get_video(vid)["meta"], "hot_tags": got})
        if log:
            log("Hashtag: " + " ".join("#" + t for t in got))
    return got
