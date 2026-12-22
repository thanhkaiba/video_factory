"""Several scenes share one master picture, each scene its own cut of it (the channel's `picture_reuse`).

The owner, 2026-12-19: a 30-40 minute story is one picture per 3-6 s sentence (script.py), 300-400 pictures a video -
slow to draw, and every picture is another chance of a fault (a person twice, an extra hand, a face turned wrong, a
wrong scale, a cast that changes). The scene rhythm stays (the picture still changes every few seconds), but a run of
scenes at one place and one moment with the same people is drawn ONCE: the first scene of the run is the master, its
prompt widened to hold the whole run's moment, and each following scene shows a view of it - the whole picture, a
medium cut (~70 %) or a close cut on someone (~58 %, never under FLOOR, so the enlargement stays sharp).

A follower is never drawn, never sent to the picture check and never redrawn by itself: its picture is cut from its
master's whenever the master's picture is new (jobs._reuse_sync), and an owner's note on it goes to the master
(route_owner). Anything about a group that does not hold (no master, an index out of range) and the scene is drawn the
plain way.

sc["reuse"] = {"from": master index, "view": "wide" | "medium" | "close", "focus": "left" | "center" | "right" |
"speaker"} on each follower; the master carries nothing but its widened prompt.
"""
from __future__ import annotations

import hashlib
import re
from pathlib import Path

VIEWS = ("wide", "medium", "close")
FOCUS = ("left", "center", "right", "speaker")
MOST = 5   # scenes in one group, the master included
# the part of the master's width (and height) each view keeps
SHARE = {"wide": 1.0, "medium": 0.70, "close": 0.58}
FLOOR = 0.55   # never a smaller cut: a 1920 px picture cut to 1056 px and enlarged back is still sharp
# the followers' views when no AI plans them (the fallback): the cuts alternate so neighbours never look the same
CYCLE = (("medium", "center"), ("close", "speaker"), ("wide", "center"), ("close", "speaker"))


def master_of(scenes: list[dict], i: int) -> int | None:
    """The master scene of follower i, or None when i is drawn itself - also when its group does not hold together
    (master out of range or itself a follower, another scene of a different group in between, too far back)."""
    if not 0 <= i < len(scenes) or not isinstance(scenes[i], dict):
        return None
    r = scenes[i].get("reuse")
    if not isinstance(r, dict):
        return None
    try:
        m = int(r.get("from"))
    except (TypeError, ValueError):
        return None
    if not 0 <= m < i or isinstance(scenes[m].get("reuse"), dict):
        return None
    if r.get("hold"):   # a picture held through a chapter (plan_chapters): its scenes need not be next to each other
        return m
    if i - m >= MOST:
        return None
    for k in range(m + 1, i):   # the scenes in between follow the same master
        rk = scenes[k].get("reuse")
        if not isinstance(rk, dict) or str(rk.get("from")) != str(m):
            return None
    return m


def groups(scenes: list[dict]) -> dict[int, list[int]]:
    """{master: [its followers, in order]} for every group that holds together."""
    out: dict[int, list[int]] = {}
    for i in range(len(scenes)):
        m = master_of(scenes, i)
        if m is not None:
            out.setdefault(m, []).append(i)
    return out


def view_of(sc: dict) -> tuple[str, str]:
    r = sc.get("reuse") if isinstance(sc.get("reuse"), dict) else {}
    v, f = str(r.get("view") or "medium"), str(r.get("focus") or "center")
    return (v if v in VIEWS else "medium"), (f if f in FOCUS else "center")


# --- the plan --------------------------------------------------------------------------------------------------------
def _place(sc: dict) -> str:
    return str(sc.get("setup") or "").split("|", 1)[0] or str(sc.get("place") or "")


_STOP = {"the", "a", "an", "of", "in", "at", "on", "to", "by", "near", "outside", "inside", "his", "her", "their", "its"}


def _place_words(p: str) -> set[str]:
    return {w for w in re.findall(r"\w+", p.lower()) if w not in _STOP}


def same_place(a: str, b: str) -> bool:
    """Two scenes' places are one place: either unknown, one name inside the other ("the prison gate" / "the Łódź
    prison gate"), or most words shared."""
    wa, wb = _place_words(a), _place_words(b)
    if not wa or not wb:
        return True
    return wa <= wb or wb <= wa or len(wa & wb) / len(wa | wb) >= 0.5


def _guard(scenes: list[dict], idx: list[int]) -> list[int]:
    """The leading part of a proposed group that really is one moment: cut where the place changes or someone not in
    the master's picture comes in (the AI's grouping is checked by code where the storyboard says so)."""
    m = scenes[idx[0]]
    place, cast_ = _place(m), set(m.get("cast") or [])
    out = [idx[0]]
    for j in idx[1:]:
        sc = scenes[j]
        if place and _place(sc) and _place(sc) != place:
            break
        if m.get("cast") is not None and set(sc.get("cast") or []) - cast_:
            break
        out.append(j)
    return out


def fallback(scenes: list[dict], drawn: set[int] = frozenset()) -> list[list[int]]:
    """Without the AI: consecutive scenes with the same staged setup and the same people, when the storyboard has those
    fields; nothing grouped otherwise."""
    out: list[list[int]] = []
    run: list[int] = []

    def key(sc: dict):
        return (str(sc.get("setup") or ""), tuple(sorted(sc.get("cast") or [])))

    for i, sc in enumerate(scenes):
        k = key(sc)
        if i in drawn or not k[0]:
            if len(run) > 1:
                out.append(run)
            run = []
            continue
        if run and key(scenes[run[0]]) == k and len(run) < MOST:
            run.append(i)
        else:
            if len(run) > 1:
                out.append(run)
            run = [i]
    if len(run) > 1:
        out.append(run)
    return out


PLAN_SCHEMA = {
    "type": "object",
    "properties": {"groups": {"type": "array", "items": {"type": "object", "properties": {
        "scenes": {"type": "array", "items": {"type": "integer"}},
        "master_prompt": {"type": "string"},
        "views": {"type": "array", "items": {"type": "object", "properties": {
            "index": {"type": "integer"}, "view": {"type": "string", "enum": list(VIEWS)},
            "focus": {"type": "string", "enum": list(FOCUS)}},
            "required": ["index", "view", "focus"], "additionalProperties": False}}},
        "required": ["scenes", "master_prompt", "views"], "additionalProperties": False}}},
    "required": ["groups"], "additionalProperties": False,
}


def _ask_plan(ch: dict, scenes: list[dict], drawn: set[int]) -> list[dict]:
    from . import figure_style
    from .pipeline import script

    cfg = ch.get("config") or {}
    rows = "\n".join(
        f"[{i}]{' (already drawn: never in a group)' if i in drawn else ''} place: {_place(sc) or '-'} | people: "
        f"{', '.join(sc.get('cast') or []) or '-'} | shot: {sc.get('shot') or '-'}\n    narration: {str(sc.get('narration') or '')[:200]}\n"
        f"    picture: {str(sc.get('image_prompt') or '')[:260]}"
        for i, sc in enumerate(scenes))
    system = (
        "You are the picture editor of a long narrated story video: one picture per sentence, the picture changing "
        "every 3-6 seconds. Drawing a new picture for every sentence is slow and every picture risks a fault, so "
        "runs of sentences that happen at ONE place, at ONE moment, with the SAME people share one master picture, "
        "and each sentence of the run shows its own cut of it (the whole picture, a medium cut of about 70 %, or a "
        "close cut of about 58 % on one person or thing).\n"
        "Return `groups`: each 2-5 CONSECUTIVE scene indexes. Never across a change of place, of time of day or of "
        "light, never when a new person comes into the picture, and never when a scene needs something the master "
        "moment cannot show (another action, an object close-up not in that moment, a flashback). A scene that "
        "fits no group is left out. Aim to draw 3-5 times fewer pictures where the story allows it: a long talk "
        "between the same people in one room, someone alone in one place, a stretch of thought.\n"
        "`master_prompt`: the master picture in English, 45-90 words, written for the whole group: everyone and "
        "everything the group's cuts need, spread across the frame (who stands left, centre, right), wide enough "
        "(a medium-wide view) that a close cut on one person still holds them whole from the chest up. Keep the "
        "first scene's people, place, light and period words; spell out every person's look as the scene's picture "
        "does (never a name or pronoun alone), start with the subject and the action, framing and light at the end. "
        + script.PEOPLE_RULE + (" " + figure_style.rule(cfg) if figure_style.rule(cfg) else "") + "\n"
        "`views`: one for each scene of the group after the first: `view` wide, medium or close, and `focus` left, "
        "center, right or speaker (the one who talks in that sentence) - the cut that best fits that sentence; two "
        "neighbouring scenes never get the same view and focus.")
    out = script._ask(system, f"SCENES\n{rows}\n\nReturn the groups.", PLAN_SCHEMA, max_tokens=32000, role="director")
    return list(out.get("groups") or [])


def plan(ch: dict, sb: dict, drawn: set[int] | None = None, log=print, ask=None) -> int:
    """Group the storyboard's scenes (one AI call; the fallback without it) and mark each follower. Scenes that
    already have a picture are never grouped. Returns how many pictures are saved (the followers)."""
    scenes = sb.get("scenes") or []
    drawn = set(drawn or ())
    for i, sc in enumerate(scenes):   # a plan made again: the old grouping of the scenes still to draw goes
        if i not in drawn:
            sc.pop("reuse", None)
    # a map or a chart is its own picture, drawn by code: never a cut of another, never cut for another (#133: maps
    # were made crops of the map before them, so the scene's own map never showed)
    drawn |= {i for i, sc in enumerate(scenes) if sc.get("graphic")}
    asked: list[dict] | None = None
    if ask is None:
        from .pipeline import script

        ask = _ask_plan if script.has_key() else None
    if ask is not None:
        try:
            asked = ask(ch, scenes, drawn)
        except Exception as e:  # noqa: BLE001 - grouped by the storyboard's own fields instead
            from . import llm

            if isinstance(e, llm.QuotaError):
                raise
            log(f"Chưa chia nhóm dùng chung ảnh được ({str(e)[:120]}); chia theo bối cảnh và nhân vật.")
    proposals: list[tuple[list[int], str, dict]] = []
    if asked is not None:
        for g in asked:
            try:
                idx = sorted({int(x) for x in g.get("scenes") or []})
            except (TypeError, ValueError):
                continue
            views = {}
            for v in g.get("views") or []:
                try:
                    views[int(v.get("index"))] = (str(v.get("view") or ""), str(v.get("focus") or ""))
                except (TypeError, ValueError):
                    continue
            proposals.append((idx, str(g.get("master_prompt") or "").strip(), views))
    else:
        proposals = [(idx, "", {}) for idx in fallback(scenes, drawn)]
    taken: set[int] = set()
    saved = 0
    for idx, prompt, views in sorted(proposals, key=lambda p: p[0][0] if p[0] else -1):
        if not 2 <= len(idx) <= MOST or idx != list(range(idx[0], idx[0] + len(idx))) or idx[0] < 0 or idx[-1] >= len(scenes):
            continue
        if taken & set(idx) or drawn & set(idx):
            continue
        idx = _guard(scenes, idx)
        if len(idx) < 2:
            continue
        taken |= set(idx)
        m = idx[0]
        for k, j in enumerate(idx[1:]):
            v, f = views.get(j, CYCLE[k % len(CYCLE)])
            scenes[j]["reuse"] = {"from": m, "view": v if v in VIEWS else "medium", "focus": f if f in FOCUS else "center"}
            scenes[j].pop("alt_prompt", None)   # (a cut of another picture has no second camera position)
        if prompt:
            scenes[m]["image_prompt"] = prompt
        saved += len(idx) - 1
    sb["reuse_planned"] = True
    if saved:
        log(f"Dùng chung ảnh: {saved} cảnh cắt khung từ ảnh gốc của cảnh trước, chỉ vẽ {len(scenes) - saved}/{len(scenes)} ảnh.")
    return saved


# --- one picture held through a passage (the channel's `picture_hold` "chapter") ------------------------------------
# The owner, 2026-12-19, after measuring the winners of the Polish, Romanian and Japanese channels' genres: a long
# narrated story needs no picture for every sentence. Each chapter (a long one in passages of PASSAGE_SEC) is held on
# one establishing picture of its place and mood, with a few key moments of its own; the opening minute is cut faster.
# The scenes between show the same picture (view "wide", "hold": True): the render makes each such run one long clip
# with a slow camera move (render.assemble), so the picture does not jump at every sentence.
PASSAGE_SEC = 210.0   # an establishing picture is held at most about this long (3-4 minutes) before the next passage
HOOK_SEC = 60.0       # the opening minute: cut faster, `hook` key moments
KEY_HOLD = 8          # a key moment stays at most this many sentences (about 30-40 s), then back to the passage's picture


def est_sec(sc: dict) -> float:
    """A scene's spoken length before it is voiced: by its words (by its characters for a language without spaces)."""
    t = str(sc.get("narration") or "")
    words = len(t.split())
    return 0.6 + (words / 2.6 if words > 2 else len(t) / 7.0)


def passages(scenes: list[dict]) -> list[list[int]]:
    """The scene indexes cut into the opening minute, then chapter by chapter, a chapter longer than PASSAGE_SEC in
    even parts."""
    out: list[list[int]] = []
    hook: list[int] = []
    t = 0.0
    i = 0
    while i < len(scenes) and t < HOOK_SEC and len(scenes) > 12:
        hook.append(i)
        t += est_sec(scenes[i])
        i += 1
    if hook:
        out.append(hook)
    chapters: list[list[int]] = []
    for j in range(i, len(scenes)):
        if chapters and str(scenes[j].get("chapter") or "") == str(scenes[chapters[-1][-1]].get("chapter") or ""):
            chapters[-1].append(j)
        else:
            chapters.append([j])
    for c in chapters:
        total = sum(est_sec(scenes[j]) for j in c)
        parts = max(1, round(total / PASSAGE_SEC + 0.25))
        size = -(-len(c) // parts)
        out.extend(c[k:k + size] for k in range(0, len(c), size))
    return [p for p in out if p]


def _opening(scenes: list[dict], parts: list[list[int]], p: int) -> bool:
    """Is passage p the opening minute (passages() makes it the first one of a video longer than 12 scenes)?"""
    return p == 0 and len(parts) > 1 and len(scenes) > 12


HOLD_SCHEMA = {
    "type": "object",
    "properties": {"passages": {"type": "array", "items": {"type": "object", "properties": {
        "passage": {"type": "integer"},
        "master_prompt": {"type": "string"},
        "keys": {"type": "array", "items": {"type": "object", "properties": {
            "index": {"type": "integer"}, "hold": {"type": "integer"}},
            "required": ["index", "hold"], "additionalProperties": False}}},
        "required": ["passage", "master_prompt", "keys"], "additionalProperties": False}}},
    "required": ["passages"], "additionalProperties": False,
}


def _ask_hold(ch: dict, scenes: list[dict], parts: list[list[int]], keys: int, hook: int) -> list[dict]:
    from . import figure_style
    from .pipeline import script

    cfg = ch.get("config") or {}
    rows = []
    for p, idx in enumerate(parts):
        rows.append(f"PASSAGE {p} (scenes {idx[0]}-{idx[-1]}){' - THE OPENING MINUTE' if _opening(scenes, parts, p) else ''}")
        rows += [f"  [{i}] place: {_place(scenes[i]) or '-'} | {str(scenes[i].get('narration') or '')[:170]}" for i in idx]
    system = (
        "You are the picture editor of a long narrated story video. Its pictures do NOT change at every sentence: each "
        "passage (a chapter or part of one, 2-4 minutes) is held on ONE establishing picture of its main place and "
        "mood, and only its few strongest moments get a picture of their own.\n"
        "For every passage return `master_prompt`: that establishing picture in English, 40-80 words - the passage's "
        "main place at its time of day and light, the mood, the objects that matter in it, people only small or seen "
        "as the channel draws them, no single action that happens in only one sentence; start with the place, light "
        "and framing at the end.\n"
        f"`keys`: the passage's {max(0, keys)} strongest moments at most (a discovery, a turn, a confrontation, the "
        "object the story hinges on), each an `index` from that passage (never its first scene) and `hold`: for how "
        f"many sentences that picture stays (1-{KEY_HOLD}, the moment's own sentences). Fewer keys where the passage "
        "is quiet. "
        + (f"The opening minute (passage 0 when it is marked so) is cut faster: up to {hook} keys, hold 1-3. " if hook else "")
        + script.PEOPLE_RULE + (" " + figure_style.rule(cfg) if figure_style.rule(cfg) else ""))
    out = script._ask(system, "\n".join(rows) + "\n\nReturn every passage.", HOLD_SCHEMA, max_tokens=32000, role="director")
    return list(out.get("passages") or [])


def _fallback_keys(scenes: list[dict], idx: list[int], keys: int) -> list[tuple[int, int]]:
    """Without the AI: the passage's peak scenes first, then evenly spread ones."""
    pool = [i for i in idx[1:]]
    if not pool or keys <= 0:
        return []
    peak = [i for i in pool if scenes[i].get("tension") == "peak"]
    step = max(1, len(pool) // (keys + 1))
    even = [pool[k] for k in range(step - 1, len(pool), step)]
    out: list[int] = []
    for i in peak + even:
        if i not in out and len(out) < keys:
            out.append(i)
    return [(i, 3) for i in sorted(out)]


FEW_PICTURES = 16   # so few pictures are each drawn as they were written


def plan_chapters(ch: dict, sb: dict, drawn: set[int] | None = None, log=print, ask=None, keys: int | None = None,
                  hook: int | None = None) -> int:
    """Hold each passage on one picture with a few key moments (see above). Scenes already drawn keep their picture
    and are never made to follow another. Returns how many pictures are saved."""
    scenes = sb.get("scenes") or []
    drawn = set(drawn or ())
    gfx = {i for i, sc in enumerate(scenes) if sc.get("graphic")}   # a map or chart: its own picture (see plan)
    cfg = ch.get("config") or {}
    keys = int(cfg.get("chapter_keys") or 3) if keys is None else keys
    hook = int(cfg.get("hook_pictures") or 5) if hook is None else hook
    for i, sc in enumerate(scenes):
        if i not in drawn:
            sc.pop("reuse", None)
    if 2 * len(gfx) >= len(scenes) and len(scenes) - len(gfx) <= FEW_PICTURES:
        # maps and charts carry the video: its handful of pictures are the scenes the writer placed on purpose (JP #144,
        # 2026-12-22: 12 pictures, five briefs rewritten and three scenes held, the engineer who comes back lost)
        sb["reuse_planned"] = True
        return 0
    drawn |= gfx
    parts = passages(scenes)
    asked: list[dict] | None = None
    if ask is None:
        from .pipeline import script

        ask = _ask_hold if script.has_key() else None
    if ask is not None:
        try:
            asked = ask(ch, scenes, parts, keys, hook)
        except Exception as e:  # noqa: BLE001 - the keys picked by code instead
            from . import llm

            if isinstance(e, llm.QuotaError):
                raise
            log(f"Chưa chọn được cảnh chính cho từng đoạn ({str(e)[:120]}); chọn theo độ căng của cảnh.")
    by_part: dict[int, dict] = {}
    for g in asked or []:
        try:
            by_part[int(g.get("passage"))] = g
        except (TypeError, ValueError):
            continue
    saved = 0
    for p, idx in enumerate(parts):
        opening = hook > 0 and _opening(scenes, parts, p)
        most = hook if opening else keys
        g = by_part.get(p)
        picks: list[tuple[int, int]] = []
        if g is not None:
            for k in g.get("keys") or []:
                try:
                    i, h = int(k.get("index")), int(k.get("hold"))
                except (TypeError, ValueError):
                    continue
                if i in idx[1:] and all(i != q for q, _ in picks):
                    picks.append((i, max(1, min(3 if opening else KEY_HOLD, h))))
            picks = sorted(picks)[:max(0, most)]
        else:
            picks = _fallback_keys(scenes, idx, most)
        picks = [(k, h) for k, h in picks if k not in gfx]
        m = next((i for i in idx if i not in gfx), None)   # the passage's picture: its first scene that is no map
        if m is None:
            continue
        if g is not None and str(g.get("master_prompt") or "").strip() and m not in drawn:
            scenes[m]["image_prompt"] = str(g["master_prompt"]).strip()
        own = {m, *(i for i, _ in picks)}
        for i in idx:
            if i in own or i in drawn:
                continue
            src = m
            for k, h in picks:
                if k < i < k + h:   # (a key's `hold` counts its own sentence)
                    src = k
            if not same_place(_place(scenes[i]), _place(scenes[src])):
                # #142 (2026-12-21): two doctors reporting to the prison gate were shown the court corridor held from
                # the passage's start. The story moved there (this sentence and the next at that place): it holds an
                # earlier picture of ITS place, or is drawn. A passing mention (one sentence) keeps the passage's
                # picture - narration names many places, and the owner chose few pictures (#142: 173 mentions, 14 moves).
                here = _place(scenes[i])
                alt = next((j for j in reversed(idx) if j < i and (j in own or j in drawn) and j not in gfx
                            and same_place(here, _place(scenes[j]))), None)
                nxt = i + 1 if i + 1 in idx else None
                if alt is not None:
                    src = alt
                elif nxt is not None and not same_place(_place(scenes[nxt]), _place(scenes[src])) \
                        and same_place(_place(scenes[nxt]), here):
                    own.add(i)
                    continue
            scenes[i]["reuse"] = {"from": src, "view": "wide", "focus": "center", "hold": True}
            scenes[i].pop("alt_prompt", None)
            saved += 1
    sb["reuse_planned"] = True
    if saved:
        log(f"Ảnh theo chương: {len(parts)} đoạn, mỗi đoạn một ảnh nền và vài cảnh chính - vẽ {len(scenes) - saved}/{len(scenes)} ảnh, "
            f"{saved} câu giữ ảnh của đoạn.")
    return saved


# --- the cut ---------------------------------------------------------------------------------------------------------
def box(size: tuple[int, int], view: str, focus: str, face: tuple | None = None) -> tuple[int, int, int, int]:
    """The part of a (w, h) master a follower shows: (left, top, right, bottom). Never under FLOOR of the width or the
    height; `face` (left, top, width, height): the face a close cut centres on."""
    w, h = size
    share = 1.0 if view == "wide" else max(FLOOR, SHARE.get(view, SHARE["medium"]))
    bw, bh = max(1, round(w * share)), max(1, round(h * share))
    if face is not None:
        fx, fy, fw, fh = face[:4]
        cx, cy = fx + fw / 2, fy + fh / 2 + 0.15 * bh   # the face in the upper part of the cut: the head with room below
    else:
        cx = {"left": 0.35, "right": 0.65}.get(focus, 0.5) * w
        cy = (0.45 if view == "close" else 0.5) * h
    left = min(max(0, round(cx - bw / 2)), w - bw)
    top = min(max(0, round(cy - bh / 2)), h - bh)
    return left, top, left + bw, top + bh


def _face(master: Path, size: tuple[int, int], view: str, focus: str) -> tuple | None:
    """The face a cut centres on: the largest one on its side (YuNet: facesize.py), None without the detector or a
    face there (a silhouette channel has none: the cut goes by its side)."""
    if view == "wide" or (view == "medium" and focus != "speaker"):
        return None
    try:
        from . import facesize

        found = facesize.faces(master)
    except Exception:  # noqa: BLE001 - no detector here
        return None
    w = size[0]
    side = {"left": lambda c: c < w / 2, "right": lambda c: c >= w / 2}.get(focus, lambda c: True)
    for f in found or []:   # largest first
        if side(f[0] + f[2] / 2):
            return f
    return None


def cut(master: Path, out: Path, view: str, focus: str) -> tuple[int, int, int, int]:
    """Write a follower's picture: its view of the master, enlarged back to the master's size (Lanczos). Returns the
    box. A sidecar (.src) keeps which master picture it was cut from (fresh())."""
    from PIL import Image

    with Image.open(master) as im:
        im = im.convert("RGB")
        b = box(im.size, view, focus, _face(master, im.size, view, focus))
        pic = im if b == (0, 0, *im.size) else im.crop(b).resize(im.size, Image.LANCZOS)
        tmp = out.with_suffix(".cut.png")
        pic.save(tmp)
    tmp.replace(out)
    out.with_suffix(".src").write_text(_sum(master), encoding="ascii")
    return b


def _sum(f: Path) -> str:
    return hashlib.sha1(f.read_bytes()).hexdigest()


def fresh(master: Path, follower: Path) -> bool:
    """The follower's picture was cut from the master's current picture (a master drawn again, an erased fault, a
    restored version: cut again). A follower picture newer than its master with its sidecar is taken as it is (the
    master was not touched since), else the sidecar's sum is compared."""
    side = follower.with_suffix(".src")
    if not follower.exists() or not side.exists():
        return False
    try:
        if follower.stat().st_mtime_ns >= master.stat().st_mtime_ns:
            return True
        return side.read_text(encoding="ascii").strip() == _sum(master)
    except OSError:
        return False


# --- the owner's notes -----------------------------------------------------------------------------------------------
def route_owner(scenes: list[dict], owner: dict[int, dict], grp: dict[int, list[int]] | None = None) -> tuple[dict[int, dict], set[int]]:
    """An owner's picture note on a follower is about its master's picture (the follower is only a cut of it): it is
    moved to the master, which is drawn again and its group cut again. A clip note stays on its own scene (each scene
    has its own clip). Returns (the notes, the masters that got a follower's note)."""
    grp = groups(scenes) if grp is None else grp
    of = {j: m for m, fs in grp.items() for j in fs}
    out: dict[int, dict] = {}
    moved: set[int] = set()
    for i, n in sorted(owner.items()):
        m = of.get(i)
        if m is None or n.get("image") is None:
            out[i] = {**out.get(i, {}), **n}
            continue
        rest = {k: v for k, v in n.items() if k not in ("image", "learn")}
        if rest:
            out[i] = {**out.get(i, {}), **rest}
        had = out.get(m, {})
        said = [str(x).strip() for x in (had.get("image"), n.get("image")) if x is not None and str(x).strip()]
        out[m] = {**had, "image": "; ".join(dict.fromkeys(said)),
                  **({"learn": True} if n.get("learn") or had.get("learn") else {})}
        moved.add(m)
    return out, moved
