"""What the picture checks of a channel keep rejecting, learned once and used for every picture after it.

The image model adds the same wrong things again and again (a pendulum clock on a 1980s village wall, glass
windows, Chinese barrel-tile roofs): the check rejects each picture, the picture is drawn again, and the next
scene comes out with the same fault. Here the rejections are read while the pictures are being drawn; a fault
behind several of them becomes a rule of the channel:

    {"avoid": "pendulum wall clock",                 named to the picture check and in the negative prompt
     "instead": "bare damp-stained lime-washed walls",   written into the prompt of a scene that shows such a place
     "where": ["wall", "house", "interior"],         the words of a scene's prompt that call for it ([] = every scene)
     "about": [],                                    the thing the rule is about, when it says how ONE thing must look
                                                     (["tanker", "ship"]): said only in a scene that has it, whatever
                                                     `where` says; [] = the model's own habit, in any video
     "period": true,                                 wrong only because of the story's time (skipped in a present-day story)
     "hits": 57}

The positive words matter most: the image workflows sample at CFG 1, where a negative prompt does nothing, and an
image model draws what a prompt names even after "no" - so `instead` says what is there, never the unwanted thing.

Rules are kept per channel: on the server for a channel kept there (vf/<uid>/hub/learn/<key>, read by every
machine that makes its videos), else in this machine's data folder. The art director reads them too, so the
prompts it writes stop inviting the fault in the first place."""
from __future__ import annotations

import json
import re
import threading
import time
import urllib.parse

from . import config

MAX_RULES = 12
FIRST = 8     # rejections before the first lesson of a video
EVERY = 20    # new rejections before the next one
# A rule learned in one video holds for that video at once; for the channel's next videos only once it is established:
# seen in two videos, or behind many rejections. One story's own fault (straw drawn where its threshed grain should be)
# must not follow every later story of the channel.
SETTLED_VIDEOS = 2
SETTLED_HITS = 15
_cache: dict = {}   # channel key -> (when read, rules)
_cache_lock = threading.Lock()


def _local_file(ch: dict):
    return config.DATA / "learn" / f"images_{ch['id']}.json"


def _never_file(ch: dict):
    return config.DATA / "learn" / f"never_{ch['id']}.json"


def local_never(ch: dict) -> list[str]:
    try:
        got = json.loads(_never_file(ch).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return []
    return [str(n) for n in got if isinstance(n, str) and n.strip()] if isinstance(got, list) else []


def strike(ch: dict, phrases: list[str]) -> list[str]:
    """The owner strikes rules out: never used and never learned again on this channel (kept on this machine; the hub,
    when there was one, had its own "never"). Tập 4 (2026-12-08): "Vietnam in the 1990s was not so poor it had no
    gutters" - the drainpipe and glass-window rules had the checks reject good pictures."""
    keep = list(dict.fromkeys([*local_never(ch), *(p.strip() for p in phrases if p and p.strip())]))
    f = _never_file(ch)
    f.parent.mkdir(parents=True, exist_ok=True)
    f.write_text(json.dumps(keep, ensure_ascii=False, indent=1), encoding="utf-8")
    key = _hub_url(ch) or f"local:{ch['id']}"
    _never[key] = keep
    with _cache_lock:
        _cache.pop(key, None)
    save(ch, load(ch, fresh=True))
    return keep


def _lessons_file(cid: int):
    return config.DATA / "learn" / f"check_lessons_{cid}.json"


def lessons(cid: int) -> list[str]:
    """What the picture check learned about its wrong rejections, as rules for its later checks (saved on Tập 4,
    2026-12-08, when an advocate argued with the check; the debate is gone since 2026-12-09 - one reviewer - but its
    lessons are still read)."""
    try:
        got = json.loads(_lessons_file(cid).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return []
    return [str(x) for x in got if isinstance(x, str) and x.strip()] if isinstance(got, list) else []


def add_lesson(cid: int, text: str) -> list[str]:
    text = " ".join(str(text or "").split())[:200]
    if not text:
        return lessons(cid)
    keep = [text, *[x for x in lessons(cid) if x.lower() != text.lower()]][:24]
    f = _lessons_file(cid)
    f.parent.mkdir(parents=True, exist_ok=True)
    f.write_text(json.dumps(keep, ensure_ascii=False, indent=1), encoding="utf-8")
    return keep


# What the channel's rejected pictures taught about WRITING a picture's words (the owner, Tập 4, 2026-12-08: "check and
# learn at once, so a run on a rented GPU does not draw again and again"): most rejections were not the model's habits
# but briefs that left out the season, put a fence between the camera and the hands, or showed a face with no picture of
# it. Read by the brief review before any picture is drawn (preflight.py) and by the director writing the next briefs.
BRIEF_LESSONS_MAX = 30


def _brief_file(cid: int):
    return config.DATA / "learn" / f"brief_lessons_{cid}.json"


def brief_lessons(cid: int) -> list[str]:
    try:
        got = json.loads(_brief_file(cid).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return []
    return [str(x) for x in got if isinstance(x, str) and x.strip()] if isinstance(got, list) else []


def add_brief_lessons(cid: int, texts: list[str]) -> list[str]:
    """The newest first; one said again moves to the front; at most BRIEF_LESSONS_MAX."""
    new = [" ".join(str(t or "").split())[:240] for t in texts]
    new = [t for t in new if t]
    if not new:
        return brief_lessons(cid)
    seen, keep = set(), []
    for t in [*new, *brief_lessons(cid)]:
        if t.lower() not in seen:
            seen.add(t.lower())
            keep.append(t)
    keep = keep[:BRIEF_LESSONS_MAX]
    f = _brief_file(cid)
    f.parent.mkdir(parents=True, exist_ok=True)
    f.write_text(json.dumps(keep, ensure_ascii=False, indent=1), encoding="utf-8")
    return keep


def brief_note(cid: int | None) -> str:
    got = brief_lessons(cid) if cid else []
    if not got:
        return ""
    return ("WHAT THIS CHANNEL'S REJECTED PICTURES TAUGHT ABOUT WRITING A PICTURE'S WORDS (each cost a picture drawn again):\n"
            + "\n".join(f"- {t}" for t in got) + "\n\n")


def _owner_file(ch: dict, kind: str = ""):
    return config.DATA / "learn" / f"owner_{kind + '_' if kind else ''}faults_{ch['id']}.json"


def owner_faults(ch: dict, kind: str = "") -> list[str]:
    """What the owner rejected pictures (kind "") or AI clips (kind "clip") of this channel for, in their words, newest
    first (the video page's ⚑, the review stops' notes)."""
    try:
        got = json.loads(_owner_file(ch, kind).read_text(encoding="utf-8"))
        return [str(x) for x in got if str(x).strip()][:16]
    except (OSError, ValueError):
        return []


def add_owner_faults(ch: dict, notes: list[str], kind: str = "") -> list[str]:
    """Remember the owner's new picture (or clip) faults; every later check of the channel looks hard for them."""
    new = [n.strip() for n in notes if n and n.strip()]
    if not new:
        return owner_faults(ch, kind)
    keep = (new + [x for x in owner_faults(ch, kind) if x not in new])[:16]
    f = _owner_file(ch, kind)
    f.parent.mkdir(parents=True, exist_ok=True)
    f.write_text(json.dumps(keep, ensure_ascii=False, indent=1), encoding="utf-8")
    return keep


def _hub_url(ch: dict) -> str | None:
    from . import cloud

    key = str((ch.get("config") or {}).get("hub_key") or "")
    if not key or not (cloud.pairing() or config.get("cloud_enabled")):
        return None
    cfg = cloud._settings()
    return f"{cfg['url']}/vf/{urllib.parse.quote(cfg['uid'], safe='')}/hub/learn/{urllib.parse.quote(key, safe='')}"


# Rules the owner struck out (hub doc's "never": avoid phrases, e.g. "wall clocks"): never used and never learned
# again. Video #81's check took the story's own wall clock for a fault and the channel learned "avoid wall clocks".
_never: dict = {}   # hub url or local key -> [phrases]


def _struck(avoid: str, never: list[str]) -> bool:
    return any(named({"avoid": n}, avoid) or named({"avoid": avoid}, n) for n in never or [])


def clean(rules, never: list[str] | None = None) -> list[dict]:
    out, seen = [], set()
    for r in rules if isinstance(rules, list) else []:
        if not isinstance(r, dict):
            continue
        avoid = " ".join(str(r.get("avoid") or "").split())[:80]
        if not avoid or avoid.lower() in seen or _struck(avoid, never):
            continue
        seen.add(avoid.lower())
        where = [w.strip().lower()[:30] for w in (r.get("where") or []) if isinstance(w, str) and w.strip()][:12]
        try:
            hits, videos = max(0, int(r.get("hits") or 0)), max(0, int(r.get("videos") or 0))
        except (TypeError, ValueError):
            hits, videos = 0, 0
        out.append({"avoid": avoid, "instead": " ".join(str(r.get("instead") or "").split())[:140], "where": where,
                    "period": bool(r.get("period", True)), "hits": hits, "videos": videos})
        if isinstance(r.get("about"), list):   # (missing: a rule from before 2026-12-22, sorted by scoped())
            out[-1]["about"] = [w.strip().lower()[:30] for w in r["about"] if isinstance(w, str) and w.strip()][:8]
    out.sort(key=lambda r: (-settled(r), -r["hits"]))   # the established ones are never pushed out by one story's faults
    return out[:MAX_RULES]


def settled(rule: dict) -> bool:
    return int(rule.get("videos") or 0) >= SETTLED_VIDEOS or int(rule.get("hits") or 0) >= SETTLED_HITS


def load(ch: dict, fresh: bool = False) -> list[dict]:
    """The channel's rules (the server's copy for a channel kept there, read at most every 10 minutes)."""
    url = _hub_url(ch)
    key = url or f"local:{ch['id']}"
    with _cache_lock:
        hit = _cache.get(key)
    if hit and not fresh and time.time() - hit[0] < 600:
        return list(hit[1])
    rules = None
    if url:
        from . import cloud

        try:
            got = cloud._db("GET", url)
            got = got if isinstance(got, dict) else {}
            _never[key] = [str(n) for n in got.get("never") or [] if isinstance(n, str) and n.strip()]
            rules = clean(got.get("rules"), _never[key])
        except Exception:  # noqa: BLE001 - the server is not reachable: this machine's last copy
            rules = None
    if not url:   # a channel kept on this machine: the rules the owner struck out, kept beside its rules
        _never[key] = local_never(ch)
    if rules is None:
        try:
            rules = clean(json.loads(_local_file(ch).read_text(encoding="utf-8")), _never.get(key))
        except (OSError, ValueError):
            rules = []
    else:
        _write_local(ch, rules)
    with _cache_lock:
        _cache[key] = (time.time(), rules)
    return list(rules)


def _write_local(ch: dict, rules: list[dict]) -> None:
    try:
        f = _local_file(ch)
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_text(json.dumps(rules, ensure_ascii=False, indent=1), encoding="utf-8")
    except OSError:
        pass


def save(ch: dict, rules: list[dict]) -> None:
    url = _hub_url(ch)
    never = _never.get(url or f"local:{ch['id']}") or []
    rules = clean(rules, never)
    _write_local(ch, rules)
    if url:
        from . import cloud

        try:
            cloud._db("PUT", url, {"rules": rules, "never": never, "at": cloud.now_ms(), "by": cloud.worker_id()})
        except Exception:  # noqa: BLE001 - kept here; sent with the next lesson
            pass
    with _cache_lock:
        _cache[url or f"local:{ch['id']}"] = (time.time(), rules)


def apply(sb: dict, rules: list[dict], mine: set | None = None) -> None:
    """The rules that hold for this video, kept with its storyboard: the channel's established ones, and those this very
    video taught (`mine`: their `avoid`, lower-case); a period rule only in a story set in the past."""
    past = bool(sb.get("period_look"))
    sb["learned"] = [r for r in clean(rules) if (past or not r.get("period")) and (settled(r) or r["avoid"].lower() in (mine or set()))]


def _calls_for(rule: dict, prompt: str) -> bool:
    """A scene that shows what the rule is about; for a rule about no one thing, a place where the fault appears. A
    subject's rule stays with its subject (owner, 2026-12-22, JP #144: a video on gas taught how a flow controller
    looks, and "panel" in a street scene of a video on cables was enough to paint one there)."""
    low = prompt.lower()
    return any(re.search(r"\b" + re.escape(w), low) for w in rule.get("about") or rule.get("where") or [])


def applies(rule: dict, prompt: str, also: str = "") -> bool:
    """The rule's `instead` belongs in this scene. A rule on how a thing looks is for the scenes that name it; a rule
    against a thing is not for a scene that asks for it."""
    return _calls_for(rule, prompt) and (bool(rule.get("about")) or not named(rule, f"{prompt} {also}"))


def _phrases(avoid: str) -> list[re.Pattern]:
    """How a scene would name the thing a rule avoids: 'wall clocks and pendulum clocks' -> wall clock(s), pendulum
    clock(s); 'curved barrel roof tiles' -> barrel roof tile(s); 'plastic buckets and basins' -> plastic bucket(s),
    plastic basin(s). The last words of each part, so 'a glass-chimney lamp' does not name 'glass-paned windows'."""
    parts = [p.split() for p in re.split(r"\s+(?:and|or)\s+|,\s*", avoid.lower()) if p.strip()]
    out = []
    for n, words in enumerate(parts):
        if n and len(words) == 1 and len(parts[0]) > 1:
            words = [parts[0][0], *words]
        words = words[-3:]
        last = re.escape(words[-1].rstrip("s"))
        out.append(re.compile(r"\b" + r"[\s-]+".join([*map(re.escape, words[:-1]), last]) + r"(?:e?s)?\b"))
    return out


def named(rule: dict, text: str) -> bool:
    """The scene itself asks for the thing the rule avoids (the story's wall clock that shows the hour, a place
    described with one): then it is not a fault in that scene."""
    low = (text or "").lower()
    return bool(low) and any(p.search(low) for p in _phrases(rule.get("avoid") or ""))


# How things are really held or worn, for every channel: the image model gets these wrong on its own.
# The owner, 2026-12-07, Tập 4 scene 167: "tư thế gánh sai, gánh trên vai" - Thảo held the carrying pole at her waist.
BUILTIN = [
    {"instead": "the carrying pole rests across one shoulder, one basket hanging in front of the body and one behind, "
                "one hand on the pole in front", "where": ["carrying pole", "shoulder pole", "yoke", "gánh"]},
]


# Things every picture of a place has anyway: a rule may say how they look ("overcast sky", "whitewashed walls")
# without bringing anything new into the scene.
_ALWAYS = {"sky", "wall", "floor", "ground", "foreground", "background", "light", "water", "sea", "ceiling", "road",
           "street", "grass", "field", "room", "place"}
_PLAIN = {"one", "the", "and", "with", "only", "single", "exactly", "extra", "second", "duplicate", "small", "large",
          "big", "each", "every", "more", "than", "two", "its", "their", "all", "any", "described", "plain", "bare"}


def _words(text: str) -> set[str]:
    return {w.rstrip("s") for w in re.findall(r"[a-z][a-z-]+", (text or "").lower()) if len(w) > 2} - _PLAIN


def _for_scene(rule: dict, prompt: str) -> str:
    """A rule's `instead` words for this scene: a part that names the very kind of thing the rule avoids ("one tower
    clock" in the rule against "extra small wall clocks") is said only in a scene that has such a thing already (a
    tower, a telephone): said anywhere else it puts that thing in. #141 (2026-12-21): a rule learned at #129's church
    gave every school room and kitchen of the next video a clock, and the check rejected each one. A rule against a
    missing thing ("a berth without loading arms") names what should be there, and keeps it."""
    avoid = str(rule.get("avoid") or "")
    instead = str(rule.get("instead") or "")
    if rule.get("about"):   # (the scene has the thing: applies)
        return instead
    if re.search(r"\b(without|missing|lacking|no)\b", avoid, re.I):
        return instead
    bad, have = _words(avoid) - _ALWAYS, _words(prompt)
    # a thing drawn the wrong size or shape ("oversized gas flow controller"): its `instead` describes that very thing, so
    # it is said only where the scene has it. JP #144 (2026-12-22): a street with blank sign "panels" was given the small
    # steel block with a pipe at each end, and the check rejected it three times for the box the rule had put there
    wrong = re.match(r"(over-?sized|huge|giant|tiny|undersized|distorted|misshapen|deformed)\b", avoid, re.I)
    if wrong and not (bad - _words(wrong.group(0))) & have:
        return ""
    keep = []
    for part in [p.strip() for p in instead.split(",") if p.strip()]:
        named_bad = (_words(part) - _ALWAYS) & bad
        if named_bad and not named_bad & have:   # ("two hands" of a clock dial is no reason: the scene must have the clock)
            continue
        keep.append(part)
    return ", ".join(keep)


def fixes(sb: dict | None, prompt: str, also: str = "") -> str:
    """The positive words of the rules this scene's prompt calls for, for its prompt. Only a rule tied to places
    (`where`): words added to every picture would put baskets and walls into a close shot of a hand. Not a rule whose
    thing the scene itself names ('bare walls' would fight the wall clock it asks for)."""
    out = [_for_scene(r, prompt) for r in (sb or {}).get("learned") or [] if r.get("instead") and applies(r, prompt, also)]
    out = [o for o in out if o]
    out += [r["instead"] for r in BUILTIN if _calls_for(r, prompt)]
    return ", ".join(dict.fromkeys(out))


def avoids(sb: dict | None, text: str = "") -> list[str]:
    """The things the channel's model keeps adding; with `text` (a scene's own words), without those it asks for."""
    return [r["avoid"] for r in (sb or {}).get("learned") or [] if not named(r, text)]


def hard_avoids(sb: dict | None, text: str = "") -> list[str]:
    """The learned faults a picture is rejected for: only those wrong for the story's time and place (a pendulum clock
    in a 1980s village). A rule that is not about the period (wall clocks, framed pictures, a window's view) only
    steers the drawing words (`instead`). #141 (2026-12-21): told "reject a picture that shows one" for every learned
    rule, the check rejected the ordinary furnishing of every room; each rejection added to the rule's hits, the rule
    grew stronger, and 27 of 62 pictures were kept with a "fault" no viewer sees. A real fault of any story (garbled
    letters, a broken body) the check finds by itself."""
    return [r["avoid"] for r in (sb or {}).get("learned") or [] if r.get("period") and not named(r, text)]


def check_note(sb: dict | None, text: str = "") -> str:
    """For the picture check: what this image model keeps adding here that is wrong for the story's period - except
    what the scene (`text`: its prompt and its place's look) asks for. Video #81's script hangs a wall clock in the
    granary yard to show the hour of the deadline; the check, told clocks were a fault, rejected every scene there."""
    a = hard_avoids(sb, text)
    return f"The image model keeps adding these, wrong here (reject a picture that shows one): {', '.join(a)}\n" if a else ""


def director_note(rules: list[dict]) -> str:
    """For the art director: the faults the channel's pictures kept being rejected for, and what to write instead
    (it decides the story's period itself, so a rule that holds only in the past says so). Established rules only."""
    rules = [r for r in rules if settled(r)]
    if not rules:
        return ""
    lines = "\n".join(f"- {r['avoid']} (rejected {r['hits']} times{', only in a story set in the past' if r.get('period') else ''}"
                      + (f"; only for a scene with {' / '.join(r['about'][:3])}: do not bring one in" if r.get("about") else "") + ")"
                      + (f": where such a thing could be seen, describe {r['instead']}" if r.get("instead") else "") for r in rules)
    return ("FAULTS THE IMAGE MODEL KEEPS ADDING ON THIS CHANNEL (its pictures were rejected for them again and again). Write every "
            "prompt so it does not invite them: never name the unwanted thing (the model draws what is named, even after 'no'), "
            f"describe what is there instead:\n{lines}\n\n")


def scoped(ch: dict, rules: list[dict], log=print) -> list[dict]:
    """The channel's older rules told once what each is about (`about`), then kept so. Not told: used as before."""
    if not any("about" not in r for r in rules):
        return rules
    from . import llm
    from .pipeline import script

    try:
        with llm.channel(ch.get("config")):
            got = script.image_rule_subjects([r["avoid"] + (f" -> {r['instead']}" if r.get("instead") else "") for r in rules])
    except Exception as e:  # noqa: BLE001 - asked again at the next video
        log(f"Chưa phân loại được quy tắc vẽ của kênh ({str(e)[:120]}).")
        return rules
    if len(got) != len(rules):
        return rules
    rules = clean([r if "about" in r else {**r, "about": a} for r, a in zip(rules, got)])
    save(ch, rules)
    tied = [r["avoid"] for r in rules if r.get("about")]
    if tied:
        log(f"Quy tắc vẽ của kênh: {len(tied)}/{len(rules)} quy tắc chỉ dùng khi cảnh có đúng vật đó ({', '.join(tied)[:160]}).")
    return rules


class Learner:
    """Reads the rejections of one video's pictures as they come and turns a repeated fault into a rule, used by
    the pictures still to be drawn (the storyboard's `learned`) and by the channel's next videos."""

    def __init__(self, ch: dict, sb: dict, log, on: bool = True):
        """on: learn from this video's rejections (the picture check is on); the known rules are used either way."""
        self.ch, self.sb, self.log, self.on = ch, sb, log, on
        self.problems: list[str] = []
        self.cases: list[tuple[int, str]] = []   # (scene, reason), for the lessons on writing a picture's words
        self.used = 0
        self.rules = scoped(ch, load(ch), log)
        self.mine: set[str] = set(sb.get("learned_mine") or [])   # the rules this video was rejected for (each counted once for it)
        # the keys a lesson writes exist from the start: the lesson thread then only replaces values, never adds a key
        # while the storyboard is being saved by the drawing thread (a dict growing mid-save fails the save)
        sb.setdefault("learned_mine", sorted(self.mine))
        sb.setdefault("learned", [])
        self._thread: threading.Thread | None = None
        self._lock = threading.Lock()

    def add(self, i: int, problem: str) -> None:
        if not self.on or not problem:
            return
        with self._lock:
            self.problems.append(problem)
            self.cases.append((i, problem))
            due = len(self.problems) - self.used >= (EVERY if self.used else FIRST)
            if due and not (self._thread and self._thread.is_alive()):
                self._thread = threading.Thread(target=self._lesson, daemon=True, name="learn-images")
                self._thread.start()

    def _lesson(self) -> None:
        from . import llm
        from .pipeline import script

        with self._lock:
            batch, upto = self.problems[self.used:], len(self.problems)
            cases = self.cases[self.used:upto]
        if not batch:
            return
        self._brief_lesson(cases)
        try:
            with llm.channel(self.ch.get("config")):
                rules = script.learn_image_faults(batch, self.rules, self.sb)
        except Exception as e:  # noqa: BLE001 - a lesson not learned costs nothing: the checks go on as before
            self.log(f"Chưa rút được kinh nghiệm từ ảnh bị loại ({str(e)[:120]}).")
            with self._lock:
                self.used = upto   # not asked again for the same rejections
            return
        old = {r["avoid"].lower(): r for r in self.rules}
        fresh = []
        for r in clean(rules):
            key, was = r["avoid"].lower(), old.get(r["avoid"].lower())
            r["videos"] = int((was or {}).get("videos") or 0)
            if r["hits"] > int((was or {}).get("hits") or 0) and key not in self.mine:   # this video was rejected for it
                self.mine.add(key)
                r["videos"] += 1
            fresh.append(r)
        # a known rule the answer left out is kept as it was: one lesson that found nothing (or merged badly) must not
        # wipe what the channel learned over many videos
        back = {r["avoid"].lower() for r in fresh}
        fresh += [r for k, r in old.items() if k not in back]
        self.rules = clean(fresh)
        with self._lock:
            self.used = upto
        save(self.ch, self.rules)
        self.sb["learned_mine"] = sorted(self.mine)   # kept with the storyboard: a video resumed later still uses its own lessons
        apply(self.sb, self.rules, self.mine)
        new = [r["avoid"] for r in self.rules if r["avoid"].lower() not in old]
        if new:
            self.log(f"Rút kinh nghiệm từ {len(batch)} ảnh bị loại: từ giờ dặn máy vẽ tránh {', '.join(new)} "
                     "(dùng ngay cho các ảnh còn lại; thành quy tắc của kênh khi gặp lại ở video sau hoặc bị loại nhiều lần).")

    def _brief_lesson(self, cases: list[tuple[int, str]]) -> None:
        """What these rejections teach about writing a picture's words (brief_lessons), for the review before drawing
        and the next videos' director. A lesson not learned costs nothing."""
        from . import llm
        from .pipeline import script

        cid = self.ch.get("id")
        scenes = self.sb.get("scenes") or []
        rows = [{"scene": i + 1, "narration": scenes[i].get("narration", ""), "shot": scenes[i].get("shot", ""),
                 "words": _active_words(scenes[i]), "rejected_because": why} for i, why in cases if 0 <= i < len(scenes)]
        if not cid or not rows:
            return
        try:
            with llm.channel(self.ch.get("config")):
                got = script.learn_brief_faults(rows, brief_lessons(cid))
        except Exception as e:  # noqa: BLE001
            self.log(f"Chưa rút được bài học viết lời tả ({str(e)[:120]}).")
            return
        if got:
            add_brief_lessons(cid, got)
            self.log("Học cách viết lời tả: " + " | ".join(t[:90] for t in got[:3]))

    def finish(self) -> None:
        """The video's pictures are drawn: what is still unread is learned now, before the next video starts."""
        if not self.on:
            return
        if self._thread and self._thread.is_alive():
            self._thread.join(timeout=300)
            if self._thread.is_alive():   # still asking: a second lesson beside it would save over its answer
                return
        if len(self.problems) - self.used >= 3:
            self._lesson()


def _active_words(sc: dict) -> str:
    from . import sets

    return sets.words(sc)
