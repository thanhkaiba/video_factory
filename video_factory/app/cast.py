"""The fixed look of each channel's recurring characters: a written description plus one portrait.

The art-direction pass decides a look the first time a character appears and reuses it afterwards, so
the same person is described the same way in every video. The portrait is what image models that
accept reference pictures are shown, which keeps the face itself the same from scene to scene."""
from __future__ import annotations

import json
import re
import unicodedata
from pathlib import Path

from . import config


_VARIANT = re.compile(r"^(.+?)\s*\(([^()]+)\)\s*$")


def person(name: str, people: list[dict]) -> str:
    """The one person a cast name stands for. A variant - "Cường (áo trắng)", "Khoát (lúc trẻ)" - is its base
    character: the same man in the story, with one voice; only the picture's look differs. Tập 5 (2026-12-10) listed
    Cường under three names and the voice step was about to design three voices for one man. A name is a variant when
    its cast entry says `variant_of`, or when it is "Base (label)" and Base is in the cast."""
    name = str(name or "").strip()
    for c in people:
        if c.get("name") == name and c.get("variant_of"):
            return str(c["variant_of"])
    m = _VARIANT.match(name)
    if m and any(c.get("name") == m.group(1).strip() for c in people):
        return m.group(1).strip()
    return name


_AGE = re.compile(r"(\d{1,3})[- ]year[- ]old", re.I)
_YOUNG = re.compile(r"\b(?:child|boy|girl|kid|toddler|baby)\b|lúc nhỏ|lúc bé", re.I)
VOICE_AGE_GAP = 15   # years between a person and their variant from which the variant's voice is made apart


def _age(c: dict) -> int | None:
    m = _AGE.search(str(c.get("look") or ""))
    if m:
        return int(m.group(1))
    return 10 if _YOUNG.search(f"{c.get('name', '')} {c.get('look', '')}") else None


def voice_of(name: str, people: list[dict]) -> str:
    """Whose voice a cast name speaks with. Another outfit is the same voice ("Cường (áo trắng)" reads as Cường); the
    same person far apart in age (owner, 2026-12-10: "cùng 1 người nhưng 2 độ tuổi xa nhau có thể giọng khác chút") -
    a child, or 15+ years from the look the cast gives them - gets a voice of their own, made as that person at that
    age."""
    base = person(name, people)
    if base == name:
        return name
    me = next((c for c in people if c.get("name") == name), {})
    them = next((c for c in people if c.get("name") == base), {})
    a, b = _age(me), _age(them)
    if a is not None and b is not None and abs(a - b) >= VOICE_AGE_GAP:
        return name
    return base


def _dir(cid: int) -> Path:
    d = config.DATA / "cast" / str(cid)
    d.mkdir(parents=True, exist_ok=True)
    return d


def slug(name: str) -> str:
    text = unicodedata.normalize("NFKD", name.replace("đ", "d").replace("Đ", "D")).encode("ascii", "ignore").decode()
    plain = re.sub(r"[^a-z0-9]+", "_", text.lower()).strip("_")
    if plain and len(plain) >= max(1, len(name.strip()) // 3):
        return plain
    import hashlib  # a name in another script (太郎, Иван): a stable id of its own instead of one shared fallback

    return (plain + "_" if plain else "nv_") + hashlib.md5(name.strip().encode("utf-8")).hexdigest()[:8]


def load(cid: int | None) -> list[dict]:
    if not cid:
        return []
    try:
        return json.loads((_dir(cid) / "cast.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return []


def save(cid: int, cast: list[dict]) -> None:
    (_dir(cid) / "cast.json").write_text(json.dumps(cast, ensure_ascii=False, indent=1), encoding="utf-8")


def merge(cid: int | None, new: list[dict]) -> list[dict]:
    """Add characters seen for the first time; a look that is already fixed stays as it is."""
    if not cid:
        return new
    cast = load(cid)
    known = {slug(c["name"]) for c in cast}
    for c in new:
        if c.get("name") and c.get("look") and slug(c["name"]) not in known:
            cast.append({"name": c["name"], "look": c["look"], "voice": str(c.get("voice") or ""), "timbre": str(c.get("timbre") or "")})
            known.add(slug(c["name"]))
        elif c.get("voice"):  # an older entry without a voice gets one; a fixed voice stays
            old = next((x for x in cast if slug(x["name"]) == slug(c.get("name") or "")), None)
            if old is not None and not old.get("voice"):
                old["voice"] = str(c["voice"])
            if old is not None and not old.get("timbre") and c.get("timbre"):
                old["timbre"] = str(c["timbre"])
    save(cid, cast)
    return cast


def facts(cid: int | None) -> list[str]:
    """Lasting things earlier episodes established about this channel's world (who owes whom, who knows what...)."""
    if not cid:
        return []
    try:
        return [str(x) for x in json.loads((_dir(cid) / "facts.json").read_text(encoding="utf-8"))]
    except (OSError, ValueError):
        return []


def save_facts(cid: int, items: list[str]) -> None:
    clean = list(dict.fromkeys(x.strip() for x in items if x and x.strip()))[-24:]  # the newest episodes' (3 each)
    (_dir(cid) / "facts.json").write_text(json.dumps(clean, ensure_ascii=False, indent=1), encoding="utf-8")


def devices(cid: int | None) -> list[str]:
    """The story machinery earlier episodes already used (how the truth came out, the evidence, the place of the
    showdown, the shape of the ending, a prop or gesture leaned on): never used again, so episode 3 is not episode 1."""
    if not cid:
        return []
    try:
        return [str(x) for x in json.loads((_dir(cid) / "devices.json").read_text(encoding="utf-8"))]
    except (OSError, ValueError):
        return []


def save_devices(cid: int, items: list[str]) -> None:
    clean = list(dict.fromkeys(x.strip() for x in items if x and x.strip()))[-40:]
    (_dir(cid) / "devices.json").write_text(json.dumps(clean, ensure_ascii=False, indent=1), encoding="utf-8")


SERIAL = re.compile(r"^\[S:([\w-]+)\]\s*")


def serial_tag(story: str) -> str:
    """The mark in front of a fact or a device of one story told in several parts (videos)."""
    return f"[S:{story}] " if story else ""


def _split(items: list[str], story: str) -> tuple[list[str], list[str]]:
    """(this story's own entries, every other entry), the marks taken off."""
    mine, others = [], []
    for x in items:
        m = SERIAL.match(x)
        (mine if story and m and m.group(1) == story else others).append(SERIAL.sub("", x))
    return mine, others


def not_own(items: list[str], own=()) -> list[str]:
    """The entries not written by the video at hand: `own` is what that video saved (its meta's bible_saved) and its
    storyboard's own facts and devices. #134, 2026-12-19: its own facts, saved by a run stopped half way, came back to
    it as "Tập 1" and the review scored the script 3/10 for retelling an earlier episode - itself."""
    mine = [str(o).strip() for o in own or () if str(o).strip()]
    return [x for x in items if not any(x == o or x.endswith(o) for o in mine)]


def bible(cid: int | None, story: str = "", own=()) -> str:
    """The series bible for the writer: how each character talks, what is already true in this world, and the story
    machinery already used (not to be used again). `story`: this video is a later part of a story told in several
    videos - what the earlier parts set up is the story so far, carried on, not machinery to avoid. `own`: what the
    video at hand saved itself (not_own): never shown to it as an earlier episode's."""
    voices = [f"- {c['name']}: {c['voice']}" for c in load(cid) if c.get("voice")]
    so_far, known = _split(not_own(facts(cid), own), story)
    same, used = _split(not_own(devices(cid), own), story)
    known, used = [f"- {x}" for x in known], [f"- {x}" for x in used]
    parts = []
    if voices:
        parts.append("HOW EACH RECURRING CHARACTER TALKS (keep it the same in every episode):\n" + "\n".join(voices))
    if so_far or same:
        parts.append("THE STORY SO FAR - this video continues a story whose earlier parts are already made. Carry their "
                     "threads, objects and evidence on and pay them off; do not retell them, and do not contradict them:\n"
                     + "\n".join(f"- {x}" for x in [*so_far, *same]))
    if known:
        parts.append("ESTABLISHED IN EARLIER EPISODES (do not contradict it). Mention it only where this story needs it, "
                     "in passing: an object, record or detail from an earlier episode is never again what the plot turns "
                     "on, and is not described again:\n" + "\n".join(known))
    if used:
        parts.append("ALREADY USED IN EARLIER EPISODES - the viewer has seen these and is bored by them. Do NOT use any "
                     "of them again, not even renamed (another notebook is still a notebook): find a different kind of "
                     "conflict, a different way the truth comes out (or does not), a different place for the high point, a "
                     "different shape of ending, different recurring images and gestures, a different opening:\n" + "\n".join(used))
    return "\n\n".join(parts)


def portrait(cid: int, name: str) -> Path:
    return _dir(cid) / f"{slug(name)}.jpg"


def body(cid: int, name: str) -> Path:
    """The character standing, head to shoes (drawn from the portrait): keeps build and clothes the same in wider shots."""
    return _dir(cid) / f"{slug(name)}_body.jpg"


ANGLES = ("front", "left", "right", "back")


def angle(cid: int, name: str, view: str) -> Path:
    """One of the four turnaround views (front = the full-length picture, then left, right and back)."""
    return body(cid, name) if view == "front" else _dir(cid) / f"{slug(name)}_{view}.jpg"


def find(cid: int | None, name: str) -> dict | None:
    return next((c for c in load(cid) if slug(c["name"]) == slug(name)), None)


def remove(cid: int, name: str) -> None:
    save(cid, [c for c in load(cid) if slug(c["name"]) != slug(name)])
    portrait(cid, name).unlink(missing_ok=True)


def rename(cid: int, old: str, new: str) -> None:
    """A character's new name; their pictures follow it (the portrait, the full-length picture, the turnaround views)."""
    new = " ".join(str(new or "").split())[:60]
    if not new:
        raise ValueError("Cần tên mới.")
    items = load(cid)
    who = next((c for c in items if slug(c["name"]) == slug(old)), None)
    if not who:
        raise ValueError("Không thấy nhân vật này.")
    if slug(new) != slug(old) and any(slug(c["name"]) == slug(new) for c in items):
        raise ValueError(f"Đã có nhân vật tên {new}.")
    a, b = slug(old), slug(new)
    if a != b:
        d = _dir(cid)
        for tail in ["", "_body"] + [f"_{v}" for v in ANGLES if v != "front"]:
            f = d / f"{a}{tail}.jpg"
            if f.exists():
                f.replace(d / f"{b}{tail}.jpg")
    who["name"] = new
    save(cid, items)


def view(cid: int) -> list[dict]:
    return [{**c, "slug": slug(c["name"]), "has_portrait": portrait(cid, c["name"]).exists()} for c in load(cid)]
