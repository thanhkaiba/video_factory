"""The storyboard's staging looked over before any picture or clip is made from it.

Tập 5 (Fable's review, 2026-12-12): the prompt writer trusted `scene.staged.present` whole, and in places it was wrong
from the start: scene 39 stood a customer at Bà Tư's own place behind the counter, one old man had two labels, a
villager stood inside the counter, Cường and Cường (áo trắng) were both present, and the villager who stood in for a
nameless man had Cường's thick black moustache (s066 was taken for Cường with black hair). Every one of those went
straight into the prompts. This finds them, scene by scene, in plain words.

    python -m app.staging_check <project id>
"""
from __future__ import annotations

import json
import re
import sys

from . import config
from .sets import _solid
from .dreamina_pack import _ascii, _base, _channel, _fold_ascii
from .flow_pack import SEAT, away_shot, _axes, dividers, features as _features, keeper_side, noun, stand_ins


_EN_SHORT_WORDS = {"an", "in", "on", "at", "to", "by", "as", "or", "is", "it", "of", "up", "no", "so", "do", "go", "he", "me", "we"}
_AN_FOLLOW_OK = {"at", "in", "on", "is", "and", "or", "inside", "outside", "under", "over", "alone", "only"}


def _name_in_text(who_name: str, text: str) -> bool:
    """Whole-word match for a character name (with or without Vietnamese diacritics) inside `text`, without mistaking
    the English article 'An' ('An elderly keeper...', 'by an open shelf') for the Vietnamese name An / Ân."""
    base = _base(who_name).strip()
    if not base or not text:
        return False
    asc = _ascii(base).strip()
    if asc.lower() in _EN_SHORT_WORDS:
        # Must appear Capitalized in raw or ASCII-folded text, and if 'An' starts a clause before a vowel word, only allow prepositions/conjunctions
        for hay in (text, _fold_ascii(text)):
            for m in re.finditer(rf"(?<!\w){re.escape(asc)}(?!\w)", hay):
                after = hay[m.end():]
                at_clause_start = m.start() == 0 or bool(re.search(r"[.!?;:]\s*$", hay[:m.start()]))
                if asc == "An" and at_clause_start:
                    nxt = re.match(r"\s+([a-z]+)\b", after)
                    if nxt and nxt.group(1)[0] in "aeiou" and nxt.group(1) not in _AN_FOLLOW_OK:
                        continue
                return True
        return False
    forms = {f for f in (base.lower(), asc.lower()) if f}
    hay_raw, hay_asc = text.lower(), _fold_ascii(text).lower()
    return any(re.search(rf"(?<!\w){re.escape(f)}(?!\w)", hay_raw)
               or re.search(rf"(?<!\w){re.escape(f)}(?!\w)", hay_asc) for f in forms)


def faults(sc: dict, plan: dict | None, stand_in: dict[str, str], looks: dict[str, str] | None = None,
           pinned: set[str] | None = None, known: set[str] | None = None) -> list[str]:
    """The staging faults of one scene. `looks` holds everyone's description (named cast and the villagers who stand
    in for the nameless), by name. `known`: the keepers of this place (keepers())."""
    looks = looks or {}
    st = sc.get("staged") or {}
    present = [q for q in st.get("present") or [] if isinstance(q, dict) and isinstance(q.get("who"), str) and q["who"]]
    out: list[str] = []
    # one person twice: two outfits of one Character, two labels played by one villager, or duplicate entries
    seen: dict[str, str] = {}
    for q in present:
        who = q["who"]
        one = _base(stand_in.get(who, who))
        if one in seen:
            out.append(f"{one} is present twice, as '{seen[one]}' and '{who}'" if seen[one] != who
                       else f"{one} is present twice in the same scene")
        seen.setdefault(one, who)
    # two people on one spot (scenes 34-38: Lam and the old villager both at (7.3, 7.3))
    for k, q in enumerate(present):
        for r in present[k + 1:]:
            if abs(float(q.get("x") or 0) - float(r.get("x") or 0)) < 0.35 and abs(float(q.get("y") or 0) - float(r.get("y") or 0)) < 0.35:
                out.append(f"{q['who']} and {r['who']} stand on the same spot ({float(q.get('x') or 0):.1f}, {float(q.get('y') or 0):.1f})")
    # the shot's subject or over-shoulder person is not there (scene 64 lost "Cường (áo trắng)" from his close-up)
    on = str(st.get("on") or "")
    over = str(st.get("over") or "")
    names = {_base(stand_in.get(q["who"], q["who"])) for q in present} | {_base(q["who"]) for q in present}
    if on and _base(stand_in.get(on, on)) not in names and not away_shot(sc, stand_in.get(on, on), [q["who"] for q in present]) and (
            "(" in on or on in looks or _base(on) in looks or on in stand_in or on in stand_in.values()):
        out.append(f"the shot is on {on}, who is not present")
    if on and over and _base(stand_in.get(on, on)) == _base(stand_in.get(over, over)):
        out.append(f"the shot is on {on} over their own shoulder ({over})")
    elif over and st.get("frame", "over_shoulder") == "over_shoulder" and _base(stand_in.get(over, over)) not in names and (
            "(" in over or over in looks or _base(over) in looks or over in stand_in or over in stand_in.values()):
        out.append(f"the shot looks over {over}'s shoulder, who is not present")
    plan_size = float((plan or {}).get("size") or 0)
    for q in present:
        who, x, y = q["who"], float(q.get("x") or 0), float(q.get("y") or 0)
        if plan_size > 0 and (x < -1.0 or y < -1.0 or x > plan_size + 1.0 or y > plan_size + 1.0):
            out.append(f"{who} stands outside the {sc.get('place') or 'place'} floor plan ({x:.1f}, {y:.1f})")
        # standing in a thing's own footprint (sitting on a seat is fine)
        for lm in (plan or {}).get("landmarks") or []:
            if not _solid(lm):
                continue
            if str(q.get("pose") or "") == "sit" and SEAT.search(str(lm.get("what") or "")):   # flow_pack's one list of seats
                continue
            if (abs(x - float(lm["x"])) < float(lm.get("w") or 0) / 2 - 0.05
                    and abs(y - float(lm["y"])) < float(lm.get("d") or 0) / 2 - 0.05):
                out.append(f"{who} stands inside the {lm.get('what')} ({x:.1f}, {y:.1f})")
        # on the keeper's side of a counter without being its keeper
        for lm in dividers(plan):
            sign, about = keeper_side(plan, lm)
            if not sign:
                continue
            across, along, c0, a0, half, length = _axes(lm)
            if keeper_spot(lm, sign, x, y):
                keepers = " ".join(about)
                said = " ".join([str(sc.get("image_prompt") or "")] + [str(x.get("what") or "") for x in sc.get("tests") or []
                                                                       if isinstance(x, dict)])
                # the director's words put them there: inside, behind the divider, or at a thing of the keeper's
                # side ("before the shelf of clay jars"), read from the plan, never a word fitted to one stall
                # (only things a person works at: not the roof, a post, a hanging bulb, the paddy beyond)
                theirs = [str(m.get("what") or "") for m in (plan or {}).get("landmarks") or []
                          if m is not lm and isinstance(m, dict) and m.get("what")
                          and float(m.get("h") or 0) > 0.3 and float(m.get("z") or 0) < 1.2
                          and float(m.get("z") or 0) + float(m.get("h") or 0) < 2.5
                          and abs(float(m.get(along) or 0) - a0) <= length + 1
                          and ((float(m.get(across) or 0) - c0) > half) == (sign > 0) and abs(float(m.get(across) or 0) - c0) > half]
                where = "|".join([rf"behind the {re.escape(str(lm.get('what') or ''))}"]   # "the soot-dark bamboo shelf"
                                 + [rf"(?:before|at|by|beside|near) the [^.;,]*?\b{re.escape(noun(w))}\b" for w in theirs])
                meant = any((_name_in_text(who, s) or _name_in_text(stand_in.get(who, who), s))
                            and re.search(rf"\b(inside the|{where})", s, re.I)
                            for s in re.split(r"(?<=[.;])\s+", said))
                # the keeper: named in the keeper spot's words (with or without diacritics, whole-word), or keepers()
                is_named_keeper = _name_in_text(who, keepers) or _name_in_text(stand_in.get(who, who), keepers)
                if not is_named_keeper and not meant and _base(stand_in.get(who, who)) not in (known or set()):
                    out.append(f"{who} stands behind the {lm.get('what')}, the keeper's side ({'; '.join(about)})")
    # a stand-in who shares a known feature with a Character in the same scene
    named = [q["who"] for q in present if q["who"] not in stand_in]
    for q in present:
        actor = stand_in.get(q["who"])
        if not actor or q["who"] in (pinned or set()):   # the owner kept this one (storyboard stand_in_pin)
            continue
        for n in named:
            same = _features(looks.get(actor, "")) & _features(looks.get(n, "") or looks.get(_base(n), ""))
            if same:
                out.append(f"{actor} (playing '{q['who']}') has {', '.join(sorted(same))} like {_base(n)} in the same "
                           "scene: the two are taken for each other")
    return list(dict.fromkeys(out))


def keeper_spot(lm: dict, sign: int, x: float, y: float) -> bool:
    """(x, y) is on the keeper's side of the divider `lm` (keeper_side's sign), along its length."""
    across, along, c0, a0, half, length = _axes(lm)
    v = {"x": x, "y": y}[across] - c0
    return abs({"x": x, "y": y}[along] - a0) <= length + 0.5 and abs(v) >= half / 2 and (v > 0) == (sign > 0)


KEEPER_SPOT = 0.6   # m: standing this near a keeper spot of the plan is standing on it


def keepers(sb: dict, stand_in: dict[str, str]) -> dict[str, set[str]]:
    """{place: the people the storyboard keeps on the plan's keeper spots}, for a plan whose keeper spots name nobody
    of the cast ("the seller's place"): on the keeper's side in most of their scenes at that place, and on a keeper
    spot in at least two of them (Bà Tư stands on her spot in 46 of her 133 stall scenes and moves about behind the
    counter in the rest). A plan whose keeper spot names its keeper ("Bà Tư behind the counter") is never guessed at:
    a mistake the staging repeats would otherwise become the keeper. A customer put there once (scene 39) is not
    one."""
    plans = (sb.get("sets") or {}).get("plans") or {}
    from .dreamina_pack import _ascii
    cast_names = {_base(str(c.get("name") or "")) for c in sb.get("cast") or [] if isinstance(c, dict) and c.get("name")}
    cast_names |= {_base(v) for v in stand_in.values()}
    # whole words, with or without diacritics ("Ba Tu behind the counter"; never "An" inside "Another")
    # (a name written in another script, 健二, is matched as it is written: _ascii folds it to nothing)
    forms = {f for n in cast_names if n for f in (_ascii(n).lower().strip(), n.lower().strip()) if f}
    named = re.compile(r"(?<!\w)(?:" + "|".join(sorted(map(re.escape, forms), key=len, reverse=True)) + r")(?!\w)") \
        if forms else None
    there: dict[str, dict[str, list[int]]] = {}
    for sc in sb.get("scenes") or []:
        place = sc.get("place") or ""
        plan = plans.get(place)
        # the keeper spots as keeper_side() reads them: the plan's `keeper` flag, or for a plan made before it, the
        # spots its words put "behind"
        every = [s for s in ((plan or {}).get("spots") or {}).values() if isinstance(s, dict)]
        flagged = any("keeper" in s for s in every)
        spots = [s for s in every if (s.get("keeper") if flagged else re.search(r"\bbehind\b", str(s.get("about") or ""), re.I))]
        if not spots or (named and any(named.search(_ascii(str(s.get("about") or "")).lower())
                                       or named.search(str(s.get("about") or "").lower()) for s in spots)):
            continue
        sides = [(lm, keeper_side(plan, lm)[0]) for lm in dividers(plan)] if plan else []
        sides = [(lm, s) for lm, s in sides if s]
        if not sides:
            continue
        for q in (sc.get("staged") or {}).get("present") or []:
            if not isinstance(q, dict) or not q.get("who"):
                continue
            try:
                x, y = float(q.get("x")), float(q.get("y"))
            except (TypeError, ValueError):
                continue
            who = _base(stand_in.get(q["who"], q["who"]))
            n = there.setdefault(place, {}).setdefault(who, [0, 0, 0])   # on the keeper's side, scenes, on a keeper spot
            n[1] += 1
            n[0] += any(keeper_spot(lm, s, x, y) for lm, s in sides)
            n[2] += any(((x - float(s["x"])) ** 2 + (y - float(s["y"])) ** 2) ** 0.5 <= KEEPER_SPOT for s in spots)
    return {place: {w for w, (k, n, on) in people.items() if on >= 2 and k * 2 > n} for place, people in there.items()}


def check(sb: dict, cid: int, looks: dict[str, str] | None = None) -> list[dict]:
    """[{scene (1-based), faults}] for every scene with any."""
    stand_in = stand_ins(sb, cid, looks=looks)
    plans = (sb.get("sets") or {}).get("plans") or {}
    known = keepers(sb, stand_in)
    out = []
    for i, sc in enumerate(sb.get("scenes") or []):
        f = faults(sc, plans.get(sc.get("place") or ""), stand_in, looks, set(sb.get("stand_in_pin") or {}),
                   known.get(sc.get("place") or ""))
        if f:
            out.append({"scene": i + 1, "faults": f})
    return out


def looks_of(sb: dict, cid: int) -> dict[str, str]:
    from . import cast, cutout_scene
    looks: dict[str, str] = {}
    if cid:
        try:
            looks.update({c["name"]: c.get("description") or c.get("look") or "" for c in cast.load(cid)
                          if isinstance(c, dict) and c.get("name")})
        except Exception:  # noqa: BLE001
            pass
    for c in sb.get("cast") or []:
        if isinstance(c, dict) and c.get("name") and (c.get("description") or c.get("look") or c["name"] not in looks):
            looks[c["name"]] = c.get("description") or c.get("look") or ""
    looks.update({p["name"]: p.get("look") or "" for p in cutout_scene.extras(cid)})
    return looks


def main(argv: list[str]) -> int:
    sys.stdout.reconfigure(encoding="utf-8")
    pid = int(argv[0])
    sb = json.loads((config.DATA / "projects" / str(pid) / "storyboard.json").read_text(encoding="utf-8"))
    cid = _channel(pid, sb)
    found = check(sb, cid, looks_of(sb, cid))
    for f in found:
        print(f"cảnh {f['scene']}: " + " | ".join(f["faults"]))
    print(f"{len(found)} cảnh có lỗi dàn cảnh")
    return 1 if found else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
