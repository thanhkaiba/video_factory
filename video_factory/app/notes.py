"""What becomes a notification, and how repeats are folded together (the owner, 2026-12-09: the bell was spam - 52
notifications for one episode, "Video lỗi: <title>" ten times over as the queue retried, "GPU thuê: đã bấm trả máy",
"Vẽ ảnh chậm hơn dự tính"...).

The rule: one notification per thing the owner must act on or wants to know has ended -
  review     a stop is waiting for the owner (a step to review, a script, the music, reference pictures)
  step       a step is done and the next waits for the owner to choose its machine and go (the per-step flow;
             its own voice, sounds/notify_step.m4a; pass link= to the stop's page)
  error     something stopped a video, or needs the owner's hand (money left on a rented machine, a pull request)
  done       a video is made and waits to be watched
  published  a video went out
Everything routine (a step slower than planned, a cover picture's warning, a rental given back on purpose, a story
split in parts) is written in the video's log only. The same thing again for the same video within a while (the queue
retrying every 15 minutes) updates the notification already there - its text, its time, a count - instead of adding
one; it is unread again, but no new pop-up or sound (a review stop asked again does pop up: the owner must act again).
A video that is done or published marks its older errors read.

Each notification carries a link to the exact page where the owner acts (db column `link`, a hash of the app's page)."""
from __future__ import annotations

import re

KINDS = ("review", "step", "error", "done", "published", "info")
# seconds a notification takes in the same thing again (by kind)
WINDOW = {"error": 12 * 3600, "review": 3 * 3600, "step": 3 * 3600, "done": 3600, "published": 3600, "info": 6 * 3600}

# (kind or "*", the start of the text) -> written in the log, not notified
ROUTINE = (
    ("warn", ""),                                  # a step slower than planned, a video like the channel's last one
    ("*", "Ảnh bìa:"),                             # the cover picture's warning while uploading: the video goes on
    ("*", "Câu chuyện được chia"),                 # the other parts are queued: each one notifies at its own script stop
    ("*", "GPU thuê: Đã bấm trả máy"),             # the owner gave the machine back on purpose
    ("*", "GPU thuê: Máy GPU thuê được trả ngay"),
)

# a gate's title (gates.STEPS) -> the review page's step
GATE_STEPS = {"Ảnh các cảnh và lồng tiếng": "images", "Hai clip đầu": "clips", "Giọng đọc": "voice", "Tiếng động": "sound",
              "Ảnh các cảnh": "images", "Clip": "clips"}


def routine(kind: str, text: str) -> bool:
    t = str(text or "")
    return any((k == "*" or k == kind) and t.startswith(head) for k, head in ROUTINE)


def kind_of(kind: str, text: str) -> str:
    """Old kinds folded into the four the owner sees (plus info for this machine's own news)."""
    t = str(text or "")
    if kind == "error" and t.startswith("Tự sửa lỗi đã đổi cài đặt"):
        return "info"    # nothing stopped: a setting changed, undone on the self-repair page
    return kind if kind in KINDS else "info"


def key_of(kind: str, text: str) -> str:
    """What makes two notifications of one video "the same thing": every error of a video is one (the latest says
    what is wrong now); a review is the stop it asks about; the rest by their first words."""
    if kind == "error":
        return "error"
    head = str(text or "").split("\n", 1)[0]
    head = re.split(r"[(\[]", head, 1)[0]
    head = re.sub(r"\d+", "#", head).strip(" .:")
    return f"{kind}:{head[:80]}"


def link_of(video_id: int | None, kind: str, text: str) -> str:
    """The page where the owner acts on it."""
    t = str(text or "")
    if not video_id:
        if t.startswith("Tự sửa lỗi"):
            return "#/selfheal"
        if "GPU" in t or "Tắt máy" in t:
            return "#/system"
        return ""
    if kind == "review":
        m = re.match(r"Đến lượt bạn duyệt: ([^(]+?)\s*\(", t)
        if m:
            title = m.group(1).strip()
            if title == "Kịch bản hình ảnh":
                return f"#/review/{video_id}/board"
            step = GATE_STEPS.get(title)
            return f"#/review/{video_id}?step={step}" if step else f"#/v/{video_id}"
        return f"#/v/{video_id}"
    if kind == "done":
        return f"#/review/{video_id}?step=final"
    return f"#/v/{video_id}"


def plan(video_id: int | None, kind: str, text: str, link: str | None = None) -> dict | None:
    """None: log only. Else {kind, key, link, window} for db.notify."""
    if routine(kind, text):
        return None
    k = kind_of(kind, text)
    if str(text or "").startswith("Tự sửa lỗi chưa xử lý được") and video_id:
        k = "error"   # the same fault as the video's error: folded into it
    return {"kind": k, "key": key_of(k, text), "link": link if link is not None else link_of(video_id, k, text),
            "window": WINDOW.get(k, 3600)}


# What the owner is asked to do is over once the video has moved on: those notifications go by themselves
# (owner, 2026-12-09: "thông báo có thông minh để tự xoá nếu đã làm rồi").
WAITING = ("gate", "review", "script_review", "refs", "music")


def resolved(note: dict, video: dict | None) -> bool:
    """True when the thing this notification asked for is done or no longer possible: its video is gone; a stop
    (step / review) the video is no longer waiting at; an error the video got past (run again, done, published);
    "done" once the video went out. Published and info notes stay until the owner clears them."""
    vid, kind = note.get("video_id"), note.get("kind") or ""
    if not vid:
        return False
    if video is None:
        return True
    st = video.get("status") or ""
    if kind == "step":
        return not (st == "gate" and (video.get("meta") or {}).get("step_wait"))
    if kind == "review":
        return st not in WAITING
    if kind == "error":
        return st != "error"
    if kind == "done":
        return st in ("published", "scheduled")
    return False


def stale_ids(rows: list[dict], video_of) -> list[int]:
    """The ids to take away: resolved ones, and for each video every stop (step / review) but its newest (an older stop
    was answered when the video reached the next). `video_of(id)` gives a video or None."""
    out, seen_stop, cache = [], set(), {}
    for r in sorted(rows, key=lambda r: (r.get("ts") or 0, r.get("id") or 0), reverse=True):
        vid = r.get("video_id")
        if vid and vid not in cache:
            cache[vid] = video_of(vid)
        if r.get("kind") in ("step", "review") and vid:
            if vid in seen_stop:
                out.append(r["id"])
                continue
            seen_stop.add(vid)
        if resolved(r, cache.get(vid) if vid else None):
            out.append(r["id"])
    return out
