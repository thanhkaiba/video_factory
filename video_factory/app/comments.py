"""Replies to the comments under each published video.

Per channel (`auto_reply`): off, draft (the AI writes each reply and the owner sends it from the video's
page) or auto (replies are posted by themselves). For every video the comments are read from YouTube, the
ones nobody from the channel has answered yet are shown to the AI together with what the video is about,
and it writes a short reply in the commenter's language - or decides that this comment should not be
answered (spam, abuse, a sensitive personal matter, nothing to say).

What was seen, drafted, sent or skipped is kept in data/comments/<video id>.json, so nothing is answered twice.
"""
from __future__ import annotations

import json
import threading
import time

from . import config, db, llm
from .pipeline import facebook, youtube

MODES = ("off", "draft", "auto")
_lock = threading.Lock()
_last_scan: dict[int, float] = {}

RULE = 2  # how replies are decided; comments skipped under an older rule are weighed again (2: every viewer gets an answer)

REPLY_SCHEMA = {
    "type": "object",
    "properties": {"replies": {"type": "array", "items": {"type": "object", "properties": {
        "id": {"type": "string"}, "action": {"type": "string", "enum": ["reply", "skip"]}, "reply": {"type": "string"}, "why": {"type": "string"},
    }, "required": ["id", "action", "reply", "why"], "additionalProperties": False}}},
    "required": ["replies"], "additionalProperties": False,
}


def _file(vid: int):
    d = config.DATA / "comments"
    d.mkdir(parents=True, exist_ok=True)
    return d / f"{vid}.json"


def load(vid: int) -> dict:
    try:
        return json.loads(_file(vid).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {"items": {}, "scanned": 0}


def _save(vid: int, data: dict) -> None:
    tmp = _file(vid).with_suffix(".tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8")
    tmp.replace(_file(vid))


def _sent_today(cid: int, add: int = 0) -> int:
    """Replies this channel posted today (YouTube's daily allowance is shared with uploads, so it is capped)."""
    f = config.DATA / "comments" / "_sent.json"
    f.parent.mkdir(parents=True, exist_ok=True)
    try:
        data = json.loads(f.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        data = {}
    day = time.strftime("%Y-%m-%d")
    row = data.get(str(cid)) or {}
    n = (row.get("n", 0) if row.get("day") == day else 0) + add
    if add:
        data[str(cid)] = {"day": day, "n": n}
        f.write_text(json.dumps(data), encoding="utf-8")
    return n


def _write(ch: dict, v: dict, items: list[dict]) -> dict[str, dict]:
    """One AI call for a batch of comments -> {comment id: {"action", "reply", "why"}}."""
    from . import jobs

    cfg = ch["config"]
    sb = jobs.load_storyboard(v["id"]) or {}
    story = " ".join(sc.get("narration", "") for sc in sb.get("scenes", []))[:2500]
    system = (
        f"You answer viewers' comments for the YouTube channel \"{ch['name']}\", writing as the channel itself. "
        f"The channel is about: {cfg.get('niche', '')}.\n"
        "Every viewer who comments gets an answer: decide reply, or (rarely) skip.\n"
        "REPLY in the language the comment is written in, the way a warm, attentive creator would: one or two "
        "short sentences, specific to what THIS viewer said (pick up their point, their question, their "
        "feeling), never a template. Answer a question from what the video actually says; when the video does "
        "not say, say so plainly instead of inventing. Thank praise briefly and add something - a detail, a "
        "question back, what comes next. Take fair criticism on board without defending. Vary the wording "
        "from one reply to the next: no two replies may open the same way. At most one emoji, usually none. No "
        "links, no hashtags, no asking for likes or subscriptions in every reply, no promises about dates or "
        "future videos unless the owner's notes say so, nothing about how the videos are made.\n"
        "A comment that is only an emoji, a laugh or one word (\":D\", \"haha\", a heart, \"first\") still gets a short, "
        "warm reply in the viewer's language: a thank-you with a small touch from the video, never the same words twice.\n"
        "SKIP (action skip, empty reply) only when the comment is spam or an advertisement, contains a link or a "
        "contact, is abuse, hate or bait for a fight, is about politics or religion, or touches a serious personal "
        "matter (illness, self-harm, a death, legal or money trouble) that deserves the owner's own words.\n"
        "`why`: a few words, in the channel owner's language, on why you replied that way or skipped."
        + (f"\nThe owner's own notes on how to answer: {cfg['reply_style']}" if cfg.get("reply_style") else "")
    )
    listing = "\n".join(f"[{c['id']}] {c['author']}: {c['text'][:600]}" + (f"   (this viewer wrote again inside a thread; answer THIS line, without repeating what the channel already said. The thread so far: {c['context'][:900]})" if c.get("context") else "")
                        for c in items)
    content = f"VIDEO: {v['title']}\nDescription: {str(v['meta'].get('description') or '')[:500]}\nWhat the video says: {story}\n\nCOMMENTS:\n{listing}"
    with llm.channel(cfg):
        got = llm.ask(system, content, REPLY_SCHEMA, role="writer", max_tokens=6000)
    out = {}
    for r in got.get("replies") or []:
        if isinstance(r, dict) and r.get("id"):
            text = str(r.get("reply") or "").strip()[:500]
            out[str(r["id"])] = {"action": "reply" if r.get("action") == "reply" and text else "skip", "reply": text, "why": str(r.get("why") or "")[:160]}
    return out


def scan(vid: int, log=print) -> dict:
    """Read the video's comments and handle the new ones according to the channel's mode. Returns counts."""
    v = db.get_video(vid)
    ch = db.get_channel(v["channel_id"]) if v else None
    fb = (v["meta"].get("fb") or {}).get("video_id") if v else ""
    if not v or not ch or not (v["youtube_id"] or fb):
        raise ValueError("Video này chưa đăng lên YouTube hay Facebook.")
    mode = ch["config"].get("auto_reply") or "off"
    with _lock:
        threads, errors = [], []
        if v["youtube_id"]:
            try:
                threads += [{**t, "platform": "youtube"} for t in youtube.comment_threads(ch["id"], v["youtube_id"])]
            except Exception as e:  # noqa: BLE001 - one platform failing must not hide the other
                errors.append(str(e))
        if fb and facebook.info(ch["id"])["connected"]:
            try:
                threads += [{**t, "id": "fb:" + t["id"], "platform": "facebook"} for t in facebook.comment_threads(ch["id"], fb)]
            except Exception as e:  # noqa: BLE001
                errors.append(str(e))
        if errors and not threads:
            raise ValueError(errors[0])
        data = load(vid)
        items = data["items"]
        # comments skipped under the older rule (an emoji or one word got no answer) are weighed once more under this one
        if data.get("rule", 1) < RULE:
            for c in items.values():
                if c.get("status") == "skipped":
                    c["status"] = "new"
            data["rule"] = RULE
        fresh = []
        # a viewer's line inside a thread that no longer has the last word there (the owner answered it on YouTube, or
        # it was removed) is not waiting for an answer any more
        if v["youtube_id"] and not errors:
            live = {t["id"] for t in threads}
            for c in items.values():
                if c.get("parent") and c.get("platform") == "youtube" and c["status"] in ("new", "draft") and c["id"] not in live:
                    c["status"] = "answered"
        for t in threads:
            old = items.get(t["id"])
            if old:
                old.update(likes=t["likes"], text=t["text"] if old["status"] in ("new", "draft") else old["text"])
                if t["answered"] and old["status"] in ("new", "draft"):
                    old["status"] = "answered"  # the owner replied on YouTube meanwhile
                continue
            items[t["id"]] = {**t, "status": "answered" if t["answered"] else "new", "reply": "", "why": "", "seen": time.time()}
            if not t["answered"] and not t["own"]:
                fresh.append(items[t["id"]])
            elif t["own"]:
                items[t["id"]]["status"] = "answered"
        counts = {"new": len(fresh), "sent": 0, "drafts": 0, "skipped": 0}
        todo = [c for c in items.values() if c["status"] == "new"][:25] if mode in ("draft", "auto") else []
        if todo and llm.ready("writer"):
            written = _write(ch, v, todo)
            cap = int(ch["config"].get("reply_daily") or 30)
            for c in todo:
                w = written.get(c["id"])
                if not w:
                    continue
                c["why"] = w["why"]
                if w["action"] == "skip":
                    c["status"] = "skipped"
                    counts["skipped"] += 1
                    continue
                c["reply"] = w["reply"]
                # inside a thread a reply names the viewer it answers, as YouTube itself does
                if c.get("parent") and str(c.get("author") or "").startswith("@") and not c["reply"].startswith("@"):
                    c["reply"] = f"{c['author']} {c['reply']}"
                if mode == "auto" and _sent_today(ch["id"]) < cap:
                    try:
                        _post(ch["id"], c["id"], c["reply"])
                        c.update(status="sent", sent=time.time())
                        _sent_today(ch["id"], 1)
                        counts["sent"] += 1
                        continue
                    except (youtube.YouTubeError, facebook.FacebookError) as e:
                        c["why"] = f"Chưa gửi được: {e}"[:200]
                c["status"] = "draft"
                counts["drafts"] += 1
        data["scanned"] = time.time()
        _save(vid, data)
    if counts["new"] or counts["sent"]:
        log(f"Bình luận: {counts['new']} mới, đã trả lời {counts['sent']}, chờ bạn duyệt {counts['drafts']}, bỏ qua {counts['skipped']}.")
    if counts["drafts"]:
        db.notify(vid, "review", f"{counts['drafts']} câu trả lời bình luận chờ duyệt: {v['title']}")
    return counts


def _post(cid: int, comment_id: str, text: str) -> None:
    """Send a reply to where the comment lives. On Facebook the Page also likes the comment first (YouTube has no
    way for an application to heart a comment: that stays a click in YouTube Studio)."""
    if comment_id.startswith("fb:"):
        try:
            facebook.like(cid, comment_id[3:])
        except Exception:  # noqa: BLE001 - the reply matters more than the like
            pass
        facebook.reply(cid, comment_id[3:], text)
    else:
        youtube.reply(cid, comment_id.split(".")[0], text)   # a reply to a reply goes under the thread's first comment


def send(vid: int, comment_id: str, text: str) -> None:
    """The owner sends (an edited) reply."""
    v = db.get_video(vid)
    text = text.strip()[:1000]
    if not text:
        raise ValueError("Câu trả lời đang trống.")
    with _lock:
        data = load(vid)
        c = data["items"].get(comment_id)
        if not c:
            raise KeyError("Không có bình luận này")
        if c["status"] == "sent":
            raise ValueError("Bình luận này đã được trả lời.")
        _post(v["channel_id"], comment_id, text)
        c.update(status="sent", reply=text, sent=time.time())
        _sent_today(v["channel_id"], 1)
        _save(vid, data)


def skip(vid: int, comment_id: str) -> None:
    with _lock:
        data = load(vid)
        c = data["items"].get(comment_id)
        if not c:
            raise KeyError("Không có bình luận này")
        if c["status"] != "sent":
            c["status"] = "skipped"
        _save(vid, data)


def view(vid: int) -> dict:
    data = load(vid)
    order = {"draft": 0, "new": 1, "sent": 2, "answered": 3, "skipped": 4}
    rows = sorted(data["items"].values(), key=lambda c: (order.get(c["status"], 9), -c.get("at", 0)))
    return {"scanned": data.get("scanned", 0), "items": rows}


def ai_note(v: dict, ch: dict, log=print) -> bool:
    """The channel's own note under a public video, once: the pictures and voices were made with AI from historical
    sources, some details may differ, corrections are welcome - with a few of the sources the research used. Honest
    about what the video is (viewers of history channels notice), and a place for their corrections. True when posted."""
    import re

    from . import jobs
    from .pipeline import script

    if v["meta"].get("ai_note_id") or not v["youtube_id"] or v["status"] != "published":
        return False
    sb = jobs.load_storyboard(v["id"]) or {}
    research = jobs.project_dir(v["id"]) / "research.txt"
    urls = []
    try:
        found = []
        for u in re.findall(r"https?://[^\s\]]+", research.read_text(encoding="utf-8")) if research.exists() else []:
            u = u.rstrip(".,;:'\"")
            while u.endswith(")") and u.count("(") < u.count(")"):   # "(source: https://...)" closes the brief's own bracket
                u = u[:-1]
            found.append(u)
        urls = list(dict.fromkeys(found))[:3]
    except OSError:
        urls = []
    with llm.channel(ch["config"]):
        text = script.ai_note_text(ch, sb, urls)
    if not text:
        return False
    cid = youtube.post_comment(ch["id"], v["youtube_id"], text)
    db.update_video(v["id"], meta={**db.get_video(v["id"])["meta"], "ai_note_id": cid or "posted"})
    log("Đã đăng bình luận giải thích cách làm video (AI dựng lại từ tư liệu). Muốn ghim thì ghim trong YouTube Studio.")
    return True


def _due(v: dict, days: int, every_min: int = 0) -> bool:
    """A video is read often while it is new and rarely afterwards; after `days` it is left alone.
    every_min > 0: the channel's own pace (minutes between two reads), whatever the video's age."""
    at = float(v["meta"].get("published_at") or v.get("updated_at") or 0)
    age = time.time() - at
    if age > days * 86400:
        return False
    every = max(5, every_min) * 60 if every_min else 3600 if age < 2 * 86400 else 3 * 3600 if age < 7 * 86400 else 12 * 3600
    return time.time() - max(_last_scan.get(v["id"], 0), load(v["id"]).get("scanned", 0)) >= every


_complained: dict[int, float] = {}


def _complain(ch: dict, e: Exception) -> None:
    """A channel's round failed: said in the log of its newest video, at most once an hour."""
    if time.time() - _complained.get(ch["id"], 0) < 3600:
        return
    _complained[ch["id"]] = time.time()
    vs = db.list_videos(ch["id"])
    if vs:
        db.log(max(v["id"] for v in vs), f"Vòng đọc bình luận của kênh gặp lỗi: {type(e).__name__}: {str(e)[:200]}")


def intro_comment(v: dict, ch: dict, mode: str, log=print) -> None:
    """The channel's own comment under a new video: the owner's words ({title}, {link}), or a short one the AI writes
    about the episode in the channel's language (a question that invites viewers to answer)."""
    from .pipeline import youtube

    cfg, link = ch["config"], f"https://youtu.be/{v['youtube_id']}"
    title = v.get("title") or v.get("topic") or ""
    if mode == "text":
        text = str(cfg.get("video_comment_text") or "").replace("{title}", title).replace("{link}", link).strip()
    else:
        with llm.channel(cfg):
            out = llm.ask("You write the channel's own first comment under its new YouTube video.",
                          f"Language: {cfg.get('language') or 'vi'}. Video title: {title}. Topic: {v.get('topic') or ''}.\n"
                          "Write ONE short, warm comment (at most 2 sentences, under 220 characters) in that language, as the channel: "
                          "thank viewers and ask one concrete question about this episode they would want to answer. No hashtags, no links.",
                          {"type": "object", "properties": {"text": {"type": "string"}}, "required": ["text"]}, max_tokens=400)
        text = str(out.get("text") or "").strip()
    if not text:
        return
    cid = youtube.post_comment(ch["id"], v["youtube_id"], text)
    db.update_video(v["id"], meta={**db.get_video(v["id"])["meta"], "intro_comment_id": cid or "posted"})
    log("Đã đăng bình luận của kênh dưới video.")


def _channel_round(ch: dict) -> None:
    """One channel's turn: its note under each public video that has none, then its viewers' comments."""
    cfg = ch["config"]
    if cfg.get("handed_over") and not cfg.get("hub_key"):
        return  # another machine answers for this channel now
    if cfg.get("ai_note_comment") and ch.get("yt_connected"):   # the channel's note, once per public video
        for v in db.list_videos(ch["id"]):
            if v["status"] == "published" and v["youtube_id"] and not v["meta"].get("ai_note_id") and time.time() - float(v["meta"].get("ai_note_failed_at") or 0) > 6 * 3600:   # a failed try is made again later
                try:
                    ai_note(v, ch, lambda m, vid=v["id"]: db.log(vid, m))
                except llm.QuotaError:
                    raise
                except Exception as e:  # noqa: BLE001 - said once, not tried every round
                    db.update_video(v["id"], meta={**db.get_video(v["id"])["meta"], "ai_note_failed": str(e)[:200], "ai_note_failed_at": time.time()})
                    db.log(v["id"], f"Chưa đăng được bình luận giải thích: {str(e)[:200]}")
    mode = cfg.get("video_comment") or "off"
    if mode != "off" and ch.get("yt_connected"):   # the channel's own comment under each new video, once
        for v in db.list_videos(ch["id"]):
            m = v["meta"]
            if v["status"] == "published" and v["youtube_id"] and not m.get("intro_comment_id") and time.time() - float(m.get("intro_comment_failed_at") or 0) > 6 * 3600:
                try:
                    intro_comment(v, ch, mode, lambda t, vid=v["id"]: db.log(vid, t))
                except llm.QuotaError:
                    raise
                except Exception as e:  # noqa: BLE001
                    db.update_video(v["id"], meta={**db.get_video(v["id"])["meta"], "intro_comment_failed_at": time.time()})
                    db.log(v["id"], f"Chưa đăng được bình luận của kênh: {str(e)[:200]}")
    # (a channel kept on the server: every machine answers on the videos it made itself, which no other machine has)
    if (cfg.get("auto_reply") or "off") == "off" or not (ch.get("yt_connected") or facebook.info(ch["id"])["connected"]):
        return
    for v in db.list_videos(ch["id"]):
        if v["status"] == "published" and (v["youtube_id"] or (v["meta"].get("fb") or {}).get("video_id")) and _due(v, int(cfg.get("reply_days") or 14), int(cfg.get("comment_every") or 0)):
            _last_scan[v["id"]] = time.time()
            try:
                scan(v["id"], lambda m, vid=v["id"]: db.log(vid, m))
            except llm.QuotaError:
                raise  # the AI is out for now: stop this round, try again later
            except Exception as e:  # noqa: BLE001 - one video's comments must not stop the others
                db.log(v["id"], f"Chưa đọc được bình luận: {str(e)[:200]}")


def _loop() -> None:
    time.sleep(90)
    while True:
        try:
            from . import cloud

            if cloud.gate():  # not a working worker right now (unpaired, revoked, cut off)
                time.sleep(120)
                continue
            for ch in db.list_channels():
                try:
                    _channel_round(ch)
                except llm.QuotaError:
                    raise  # the AI is out for now: stop this round, try again later
                except Exception as e:  # noqa: BLE001 - one channel that fails must not cost the others their round
                    _complain(ch, e)
        except Exception:  # noqa: BLE001 - never let the loop die
            pass
        time.sleep(60 if any(int(c["config"].get("comment_every") or 0) for c in db.list_channels()) else 600)  # a channel with its own pace is looked at every minute


def start() -> None:
    threading.Thread(target=_loop, daemon=True).start()
