"""One truth per scene: the director's scene spec, and the code that turns it into the picture's words and references.

Why (#129 Wattenbüll, 2026-12-18, the owner: "đạo diễn chỉ là 1 con agent viết xong kịch bản và biến"): a scene held
five truths written by six or seven LLM calls that remembered nothing of each other - the writer's image_prompt, the
staging's present/layout/things, the words written from the staging, the brief review's words, the owner-fix words -
and the drawing glued them back together. They disagreed: two Merles (a back-turned box with no face over Merle's),
four people for a two-person line, a cap the words took away still boxed, a thermos held twice, people on the floor of
a pub because nobody had said what they sit on, a hand lifted in a face close-up, a navy cardigan for a woman who always
wears caramel-brown, hands with a thermos for a line about the clock being right at ten.

Here the director writes one spec per scene - what the viewer must get from the picture (`point`) and what visible
thing carries it (`carrier`), the framing, each person (pose, what they sit on, side, depth, facing, doing, holding,
expression), each prop once and where it is, the background and the light - with the episode's book in front of them:
the characters' fixed looks, the objects' looks and sizes, the places' fixed things and who sits where (`spec_seating`,
kept for the whole episode). Code checks the spec (lint) and compiles it, never an LLM: each person once, their look
copied whole from the cast, their face picture once; each prop once with its real size; no negative words; no boxes.
A spec that fails the check goes back to the director once with the faults; still failing, it is reported and the
scene keeps its old path. Owner notes on a spec scene rewrite its spec, not its words.
"""
from __future__ import annotations

import json
import re
from pathlib import Path

from . import cast, sets

FRAMES = ("wide", "medium", "close", "over_shoulder", "hands", "object")
POSES = ("stand", "walk", "sit", "kneel", "crouch", "lie")
SIDES = ("left", "center", "right")
DEPTHS = ("near", "middle", "far")
FACING = ("viewer", "left", "right", "away")
MAX_PEOPLE = 3

_S = {"type": "string"}
PERSON = {"type": "object", "properties": {
    "who": _S, "pose": {"type": "string", "enum": list(POSES)}, "on": _S, "side": {"type": "string", "enum": list(SIDES)},
    "depth": {"type": "string", "enum": list(DEPTHS)}, "facing": {"type": "string", "enum": list(FACING)},
    "doing": _S, "holding": _S, "expression": _S},
    "required": ["who", "pose", "on", "side", "depth", "facing", "doing", "holding", "expression"], "additionalProperties": False}
PROP = {"type": "object", "properties": {"what": _S, "where": _S, "size": _S}, "required": ["what", "where", "size"], "additionalProperties": False}
SCENE = {"type": "object", "properties": {
    "scene": {"type": "integer"}, "point": _S, "carrier": _S, "frame": {"type": "string", "enum": list(FRAMES)},
    "camera": _S, "people": {"type": "array", "items": PERSON}, "props": {"type": "array", "items": PROP}, "background": _S, "light": _S},
    "required": ["scene", "point", "carrier", "frame", "camera", "people", "props", "background", "light"], "additionalProperties": False}
KEYS = ("point", "carrier", "frame", "camera", "people", "props", "background", "light")
SEAT = {"type": "object", "properties": {"place": _S, "who": _S, "on": _S}, "required": ["place", "who", "on"], "additionalProperties": False}
SIZE = {"type": "object", "properties": {"object": _S, "size": _S}, "required": ["object", "size"], "additionalProperties": False}
# what the director decides once for the episode, before any scene (write): who sits on what in each place, and each of
# the book's objects' size against the body
BOOK_SCHEMA = {"type": "object", "properties": {"seating": {"type": "array", "items": SEAT}, "sizes": {"type": "array", "items": SIZE}},
               "required": ["seating", "sizes"], "additionalProperties": False}
SPECS_SCHEMA = {"type": "object", "properties": {"seating": {"type": "array", "items": SEAT}, "scenes": {"type": "array", "items": SCENE}},
                "required": ["seating", "scenes"], "additionalProperties": False}

_NEG = re.compile(r"\b(?:no|not|never|without|nobody|none|neither|nor|nothing|nowhere|n't|instead of|rather than)\b", re.I)
_HANDY = re.compile(r"\b(?:hand|hands|finger|fingers|palm|fist|wave|waves|waving|gestur\w*|point(?:s|ing)?|raises?|raising|lifts?|lifting|"
                    r"holds?|holding|grips?|gripping|clutch\w*|reach\w*|touch\w*|rubs?|rubbing)\b", re.I)
_TEXTY = re.compile(r"\b(?:written|writing|reads?|reading|words?|letters?|label|sign|headline|note says|inscription|entry|entries|"
                    r"\d{1,2}\s*uhr)\b", re.I)
_QUOTE = re.compile(r'["\u201c\u201e]([^"\u201c\u201d\u201e]{1,80})["\u201d\u201c]')
# a person said in words has no face picture: the model draws a stranger (#129 scenes 56, 61, 138: wrong faces behind)
_ANYONE = re.compile(r"\b(?:someone|somebody|anyone|another (?:person|man|woman|guest)|the others?|strangers?|people|persons?|crowd|"
                     r"guests?|customers?|villagers?|onlookers?|bystanders?|figures?|men|women|man|woman|boy|girl|child(?:ren)?|"
                     r"policem[ae]n|officers?|fisherm[ae]n)\b", re.I)
# a size said in numbers: the model does not measure (#129: "about thirty centimetres tall" drew a thermos bigger than a
# head, "0.3 litre" beer glasses bigger than faces) - a size is said against the body
_UNITS = re.compile(r"\d|\b(?:cm|mm|centimet\w+|millimet\w+|metres?|meters?|inch(?:es)?|foot|feet|litres?|liters?|ml)\b", re.I)
_HEADWEAR = re.compile(r"\b(?:cap|beanie|hat|scarf|headscarf|hood|bun|ponytail|hair)\b", re.I)
_GARMENT = re.compile(r"\b(?:cardigan|blouse|skirt|trousers|jeans|coat|jacket|vest|sweater|jumper|turtleneck|shirt|apron|uniform|"
                      r"oilskin|overalls|workwear|dungarees|cap|beanie|scarf|boots|shoes|dress|cuffs?|sleeves?)\b", re.I)


# --- the book: what the director is given -------------------------------------------------------------------------
def _looks(cid: int, sb: dict) -> dict[str, str]:
    out = {str(c["name"]): str(c.get("look") or "") for c in sb.get("cast") or [] if isinstance(c, dict) and c.get("name")}
    for c in cast.load(cid):
        out.setdefault(c["name"], c.get("look") or "")
    return out


def _objects(cid: int) -> dict[str, str]:
    return {k: str((o or {}).get("look") or "") for k, o in (sets.library(cid).get("objects") or {}).items()}


_HELD = re.compile(r"\b(?:held|holds?|holding|carried|carry|gripped|grips?|clasped|lifted)\b", re.I)


def size_only(text) -> str:
    """A size phrase without its clauses of how the thing is held ("as tall as a forearm, held in one hand" -> "as tall
    as a forearm"): copied into a scene where the thing stands on a table, "held in one hand" is a hand drawn on it."""
    return ", ".join(c.strip() for c in " ".join(str(text or "").split()).rstrip(".").split(",") if c.strip() and not _HELD.search(c))


def sizes(cid: int, sb: dict) -> dict[str, str]:
    """Each object's size against the body ("as tall as a forearm"), written once by the director: the library's
    (sets.plan) or this episode's (write's first call). Code copies it into every scene that shows it."""
    out = {k: size_only(v) for k, v in (sb.get("spec_sizes") or {}).items()}
    out.update({k: size_only(o.get("size")) for k, o in (sets.library(cid).get("objects") or {}).items() if isinstance(o, dict)
                and size_only(o.get("size"))})
    return {k: v for k, v in out.items() if v}


def _fixed(sb: dict, place: str) -> list[str]:
    plan = ((sb.get("sets") or {}).get("plans") or {}).get(place) or {}
    return list(dict.fromkeys(str(m.get("what")) for m in plan.get("landmarks") or [] if m.get("what")))


def _places(sb: dict) -> list[str]:
    """Every place of the episode: the drawn sets' (the belfry, the guest room - #129's script list had neither) and the script's."""
    return list(dict.fromkeys(str(p.get("name") or "") for p in [*((sb.get("sets") or {}).get("places") or []), *(sb.get("places") or [])]
                              if isinstance(p, dict)))


def place_of(sc: dict) -> str:
    """Where a scene is drawn: the set it is staged in (its plan, cameras and pictures), else the script's place."""
    return (sc.get("setup") or "|").split("|", 1)[0] or str(sc.get("place") or "")


def book(cid: int, sb: dict) -> str:
    """The episode's book as the director reads it: who looks how (always the same clothes), the objects and their real
    sizes, each place's fixed things, and who already sits where."""
    looks = _looks(cid, sb)
    out = ["CHARACTERS (their look is fixed and is added to the picture by code, word for word - never describe it):"]
    out += [f"- {n}: {l}" for n, l in looks.items()]
    objs, size = _objects(cid), sizes(cid, sb)
    if objs:
        out.append("OBJECTS (use these exact names in props; their look and their size are added by code - their `size` stays ''):")
        out += [f"- {n}: {l}" + (f" Size: {size[n]}." if size.get(n) else "") for n, l in objs.items()]
    out.append("PLACES and their fixed things (seats people use must be one of these, or ordinary furniture such a place has):")
    for name in _places(sb):
        if name:
            p = {"name": name}
            out.append(f"- {p['name']}: {', '.join(_fixed(sb, p['name'])) or '(none listed)'}")
            cams = cameras(cid, sb, p["name"])
            if cams:
                out.append("  its cameras: " + "; ".join(f"{a} = {v}" for a, v in cams.items()))
    seating = sb.get("spec_seating") or {}
    if seating:
        out.append("SEATING ALREADY DECIDED (keep it, unless the story moves someone):")
        out += [f"- {place}: " + "; ".join(f"{w} on {on}" for w, on in who.items()) for place, who in seating.items()]
    return "\n".join(out)


# --- the check -----------------------------------------------------------------------------------------------------
def lint(cid: int, sb: dict, sc: dict, spec: dict) -> list[str]:
    """What is wrong with a spec, in plain words for the director ([] = fit to draw). Code only, no guessing."""
    looks = _looks(cid, sb)
    frame, people, props = spec.get("frame"), spec.get("people") or [], spec.get("props") or []
    out = []
    if frame not in FRAMES:
        return [f"frame '{frame}' is not one of {', '.join(FRAMES)}"]
    for p in people:
        for k, allowed in (("pose", POSES), ("side", SIDES), ("depth", DEPTHS), ("facing", FACING)):
            if p.get(k) not in allowed:
                out.append(f"{p.get('who')}'s {k} '{p.get(k)}' is not one of {', '.join(allowed)}")
    if out:
        return out
    place = (sc.get("setup") or "|").split("|", 1)[0]
    cams = cameras(cid, sb, place) if place else {}
    if cams and frame not in ("hands", "object") and spec.get("camera") not in cams:
        out.append(f"camera '{spec.get('camera')}' is not a camera of {place}: one of {', '.join(cams)}")
    if not str(spec.get("point") or "").strip() or not str(spec.get("carrier") or "").strip():
        out.append("point and carrier must both be said")
    if len(people) > MAX_PEOPLE:
        out.append(f"{len(people)} people: at most {MAX_PEOPLE} in one picture")
    names = [p.get("who") for p in people]
    for n in names:
        if n not in looks:
            out.append(f"'{n}' is not a character of the book (use the exact name)")
    if len(set(names)) != len(names):
        out.append("the same person is listed twice")
    for p in people:
        if p.get("pose") in ("sit", "kneel", "lie") and not str(p.get("on") or "").strip():
            out.append(f"{p.get('who')} {p.get('pose')}s on nothing: say what on (a chair, a bar stool, the bench...)")
        if p.get("facing") == "away" and frame != "over_shoulder":
            out.append(f"{p.get('who')} has the back to the camera outside an over-shoulder view: turn them or leave them out")
        held = str(p.get("holding") or "").strip()
        if held and not any(_same(held, x.get("what")) for x in props):
            out.append(f"{p.get('who')} holds '{held}' which is not in props")
    if frame == "close":
        if len(people) != 1:
            out.append("a close view shows exactly one person")
        elif _HANDY.search(str(people[0].get("doing") or "")) or str(people[0].get("holding") or "").strip():
            out.append("a close view is the face and shoulders: nothing done with the hands, nothing held (make it medium, or drop the gesture)")
        if props:   # a thing beside a face that fills the picture comes out bigger than the head (#129 scene 262's thermos)
            out.append("a close view has no props: the face alone (make it medium to show a thing)")
    # a line spoken on screen (lip-synced) needs its speaker's face in the picture
    speaker = next(iter(sc.get("speakers") or []), "")
    if sc.get("clip") == "lipsync" and speaker in looks and speaker not in seen({"frame": frame, "people": people}, faces_only=True):
        out.append(f"{speaker} speaks this line on screen: {speaker} must be in people with the face seen (not a hands or object view)")
    if frame == "over_shoulder":
        if len(people) != 2 or sum(p.get("facing") == "away" for p in people) != 1:
            out.append("an over-shoulder view has two people, exactly one of them with the back to the camera, near")
    if frame == "hands":
        if len(people) != 1:
            out.append("a hands view has exactly one person: the hands' owner")
        carrier = str(spec.get("carrier") or "")
        if not (re.search(r"\bhands?\b", carrier, re.I) or any(_same(carrier, x.get("what")) for x in props)):
            out.append("a hands view's carrier must be those hands or a prop in them")
    if frame == "object":
        if not props:
            out.append("an object view needs its object in props")
        if people:   # (their words were compiled into a picture that gave them no face picture)
            out.append("an object view shows the thing alone: people stays empty (make it hands or medium to show who holds it)")
    # people who are together are drawn at one scale: the same depth (#129: two people side by side, one of them tiny)
    if frame == "medium" and len({p.get("depth") for p in people}) > 1:
        out.append("a medium view has everyone at the same depth (waist up, the same distance from the camera): give them "
                   "one depth, or make it over_shoulder (one near with the back to the camera) or wide")
    elif frame == "wide":
        for k, a in enumerate(people):
            for b in people[k + 1:]:
                if a.get("depth") != b.get("depth") and _together(sc, a, b):
                    out.append(f"{a.get('who')} and {b.get('who')} are together (they talk, or sit at the same thing): give them the same depth")
    # a thing's size is said against the body, once: the book's objects have theirs; any other thing in a picture with
    # people says it (#129 scenes 207, 242: a beer glass standing on the table before Knut, drawn bigger than his head)
    objs_ = _objects(cid)
    for x in props:
        size = str(x.get("size") or "").strip()
        what = str(x.get("what") or "")
        if size and _UNITS.search(size):
            out.append(f"the size of '{what}' is in numbers: say it against the body (as tall as a hand, fits in one palm, as long as a forearm)")
        if size and _NEG.search(size):
            out.append(f"negative words in the size of '{what}'")
        if not size and people and frame != "object" and what.strip() and not any(_same(k_, what) for k_ in objs_):
            out.append(f"'{what}' is drawn beside people: give its `size` against the body (as tall as a hand, fits in one palm, "
                       "as long as a forearm, as high as a seated person's chest)")
    if frame in ("wide", "medium") and not people and not props:
        out.append("an empty picture: say what is in it")
    listed = []
    for x in props:
        what = str(x.get("what") or "").strip()
        if not what or not str(x.get("where") or "").strip():
            out.append("each prop needs what and where")
        elif any(_same(what, y) for y in listed):
            out.append(f"'{what}' is listed twice: each thing once")
        listed.append(what)
    hold_by = {}
    for p in people:
        if (h := str(p.get("holding") or "").strip()):
            for x in props:
                if _same(h, x.get("what")):
                    hold_by.setdefault(x.get("what"), []).append(p.get("who"))
    out += [f"'{w}' is held by {' and '.join(ws)}: one thing, one hand" for w, ws in hold_by.items() if len(ws) > 1]
    for k in ("point", "carrier", "background", "light"):
        if _NEG.search(str(spec.get(k) or "")) and k in ("background", "light"):
            out.append(f"negative words in {k}: say only what is there")
    for p in people:
        for k in ("doing", "holding", "expression", "on"):
            if _NEG.search(str(p.get(k) or "")):
                out.append(f"negative words in {p.get('who')}'s {k}: say only what is there")
        for k in ("doing", "expression"):
            if _GARMENT.search(str(p.get(k) or "")):
                out.append(f"{p.get('who')}'s {k} describes clothes: their clothes come from the book, never the spec")
    for x in props:
        if _NEG.search(f"{x.get('what')} {x.get('where')}"):
            out.append(f"negative words in prop '{x.get('what')}'")
    # everyone the words name is drawn: a person named who is not in `people` comes out as a stranger with no face
    # picture, or as a second copy of someone (#129: 29, 105, 119 the same person twice; 56, 61, 138 wrong faces behind)
    here = {str(n) for n in names}
    others = [n for n in looks if n not in here and "(" not in n]
    said = [(f"{p.get('who')}'s {k}", str(p.get(k) or "")) for p in people for k in ("doing", "on", "expression")]
    said += [("background", str(spec.get("background") or ""))] + [(f"prop '{x.get('what')}'", f"{x.get('what')} {x.get('where')}") for x in props]
    if frame in ("object", "hands"):
        said.append(("carrier", str(spec.get("carrier") or "")))
    for where, text in said:
        t = _QUOTE.sub(" ", text)
        for n in others:
            if _named(t, n, here):
                out.append(f"{where} names {n}, who is not in people: put them in people, or say only a direction (to the left, up to the right)")
        for n in here:   # their own name inside their own act is fine; a second mention as another body is not checked here
            t = re.sub(rf"\b{re.escape(n)}\b|\b{re.escape(_first(n))}\b", " ", t)
        if (m := _ANYONE.search(t)):
            out.append(f"{where} says '{m.group(0)}': a person outside `people` is drawn as a stranger - say only a direction "
                       "(looking up to the right), or name things, never unnamed people")
    # writing is drawn only as the exact words the story needs read, in double quotes, a few of them (owner 2026-12-18:
    # "app đang cấm chữ đọc được trong ảnh????" - the notebook's "22 Uhr - stimmt" is the clue of scene 130)
    # (the carrier is drawn only in an object view, where it names the thing: elsewhere it is the director's own note -
    # "Hilde tells him the letter K meant him" refused a face, #129 scene 227, twice, with nothing said of where)
    texty = [(f"prop '{x.get('what')}'", f"{x.get('what')} {x.get('where')}") for x in props]
    if frame == "object":
        texty.append(("carrier", str(spec.get("carrier") or "")))
    quoted = [q for _, t in texty for q in _QUOTE.findall(t)]
    if any(len(q.split()) > 6 for q in quoted):
        out.append("quoted writing is at most 6 words")
    if not quoted:
        for where, t in texty:
            if (m := _TEXTY.search(t)):
                out.append(f"{where} speaks of writing ('{m.group(0)}'): give the exact words to be read in double quotes (at most 6 "
                           "words), or say the thing without its writing and let a face or an act carry the line")
                break
    return out


def _together(sc: dict, a: dict, b: dict) -> bool:
    """Two people of a picture the scene has together: one's act names the other, both speak the line, or they sit on
    the same thing."""
    for p, q in ((a, b), (b, a)):
        said = " ".join(str(p.get(k) or "") for k in ("doing", "on", "expression"))
        if _named(said, str(q.get("who") or ""), set()):
            return True
    if {a.get("who"), b.get("who")} <= set(sc.get("speakers") or []):
        return True
    return bool(_norm(a.get("on"))) and _norm(a.get("on")) == _norm(b.get("on"))


# faults of scale the code can settle itself when the director leaves them in after being asked again: a spec with
# only these is still drawn from (the old path - boxes, five truths - is the worse picture)
SOFT = re.compile(r"give its `size`|is in numbers|same depth\b")


def settle(sc: dict, spec: dict) -> dict:
    """A spec with its scale faults settled by code: the people of a medium view, and those a wide view has together,
    at one depth (the first one's); a size said in numbers left out."""
    people = [dict(p) for p in spec.get("people") or []]
    if spec.get("frame") == "medium" and people:
        for p in people:
            p["depth"] = people[0].get("depth")
    elif spec.get("frame") == "wide":
        for k, a in enumerate(people):
            for b in people[k + 1:]:
                if a.get("depth") != b.get("depth") and _together(sc, a, b):
                    b["depth"] = a.get("depth")
    props = [{**x, "size": "" if _UNITS.search(str(x.get("size") or "")) else str(x.get("size") or "")} for x in spec.get("props") or []]
    return {**spec, "people": people, "props": props}


def same_depth(spec: dict) -> list[list[dict]]:
    """The people of a wide or medium picture whose faces show, grouped by depth: each group of two or more is drawn at
    one scale (said in the words, and measured in the finished picture: facesize.py)."""
    if spec.get("frame") not in ("wide", "medium"):
        return []
    by: dict[str, list[dict]] = {}
    for p in spec.get("people") or []:
        if p.get("who") and p.get("facing") != "away":
            by.setdefault(str(p.get("depth")), []).append(p)
    return [g for g in by.values() if len(g) >= 2]


def _named(text: str, name: str, here: set[str]) -> bool:
    """`text` names the character `name` (whole name, or a first name no one of the picture shares)."""
    first = _first(name)
    if re.search(rf"\b{re.escape(name)}\b", text):
        return True
    return len(first) >= 3 and not any(_first(h) == first for h in here) and re.search(rf"\b{re.escape(first)}\b(?!')", text) is not None


def _same(a, b) -> bool:
    a, b = _norm(a), _norm(b)
    return bool(a and b) and (a == b or a in b or b in a)


def _norm(x) -> str:
    return re.sub(r"^(?:the|a|an)\s+", "", re.sub(r"[^a-z0-9' ]+", " ", str(x or "").lower())).strip()


# --- the compiler --------------------------------------------------------------------------------------------------
DEPTH_WORDS = {"near": "in the foreground", "middle": "in the middle ground", "far": "in the background"}
SIDE_WORDS = {"left": "on the left", "center": "in the centre", "right": "on the right"}
FACE_WORDS = {"viewer": "facing the viewer", "left": "turned to the left", "right": "turned to the right",
              "away": "seen from behind"}
POSE = {"stand": "standing", "walk": "walking", "sit": "sitting", "kneel": "kneeling", "crouch": "crouching", "lie": "lying"}
FRAME_WORDS = {
    "wide": "A wide view: everyone seen whole from head to feet, small in the place.",
    "medium": "A medium view: the people seen from the waist up, close enough to read their faces.",
    "close": "A head-and-shoulders view: {who}'s face and shoulders fill the picture.",
    # the one beyond is the picture's subject, large: "in the background" drew them tiny (#129 scene 227)
    "over_shoulder": ("An over-the-shoulder view: the camera stands close behind {near}, whose back of the head and near "
                      "shoulder fill the {side} edge of the picture, dark and soft; past that shoulder {far} is seen "
                      "from the waist up, large and sharp, the subject of the picture."),
    "hands": ("A close view of the two hands of {who}, {whose}, seen the way their owner sees them, from just behind and "
              "above: the forearms reach into the picture from its bottom edge, the left hand on the left and the right "
              "hand on the right, each a correct hand with five fingers, in the sleeves of {sleeves}."),
    "object": "A close view of {carrier}, filling the picture.",
}
# a channel whose people are silhouettes or painted (figure_style.py; owner, 2026-12-19): the framing without the faces
# to read - "close enough to read their faces" asked for the very detail the style leaves out
FIGURE_FRAME = {
    "medium": "A medium view: the people seen from the waist up.",
    "close": "A head-and-shoulders view of {who}.",
}
# bodies said in positive words where bodies show (jobs.BODY_WORDS is for a whole figure: "drawn whole ... two legs"
# fights a waist-up view)
MEDIUM_BODY = "Each person has natural anatomy: one head, two arms, two hands with five fingers."
INDOORS = "Indoors, inside {place}: its walls and ceiling close the view on every side."


def _first(name: str) -> str:
    return name.split()[0] if name else name


def sleeves(look: str) -> str:
    """The clothes of the upper body in a look ("a warm caramel-brown knitted cardigan, buttoned, worn loose over a cream
    blouse"): what shows of a hands-only view and of a back turned to the camera. The sentence that says what they
    always wear; never the hair's sentence for a cap named in it (Knut's "hair showing under a beanie that is always
    on" gave his back no yellow oilskin, #129 scene 227)."""
    sents = [x.strip() for x in re.split(r"(?<=[.;])\s+", look) if x.strip()]
    worn = [x for x in sents if _GARMENT.search(_HEADWEAR.sub(" ", x))]
    for sent in [x for x in worn if re.match(r"(?:always|wears?|wearing|dressed|in an?)\b", x, re.I)] or worn:
        return re.sub(r"^(?:always|wears?|wearing|dressed in)\s+", "", sent.rstrip(".;"), flags=re.I)
    m = _GARMENT.search(look)
    return m.group(0) if m else "their own clothes"


def _thing(name: str, objs: dict[str, str], size: dict[str, str] | None = None, own: str = "") -> str:
    """A thing as the words name it: with the book's look, and its size against the body (`size`: the book's, `own`:
    the spec's for a thing not in the book) - None/'' where no body is in the picture to measure it by (a hand named
    for a size is drawn: a stake "as thick as a wrist" came out held in a hand, 2026-12-06)."""
    key = next((k for k in objs if _same(k, name)), None)
    big = ((size or {}).get(key) if key else "") or (own if size is not None else "")
    bits = [objs[key].rstrip(".")] if key and objs[key] else []
    big = size_only(big)
    if big:
        bits.append(f"its size: {big}")
    return f"{name} ({'; '.join(bits)})" if bits else name


def _prop_for(held: str, props: list[dict]) -> dict | None:
    """The prop a person's `holding` names (the same thing under a shorter name: "the notebook")."""
    return next((x for x in props if _norm(x.get("what")) == _norm(held)), None) or next((x for x in props if _same(held, x.get("what"))), None)


def indoor(sb: dict, sc: dict) -> bool:
    return bool((((sb.get("sets") or {}).get("plans") or {}).get(place_of(sc)) or {}).get("indoor"))


def words(cid: int, sb: dict, spec: dict, sc: dict | None = None, figure: str = "") -> str:
    """The picture's words, compiled from the spec: the framing, each person once with their look as far as the view
    shows it, each prop once with its look and size, the background and the light. Positive words only. `sc`: the
    scene, for what its place is (a room is said to be a room: #129's clock room and office were drawn outdoors).
    `figure`: the channel's figure_style (figure_style.py) - its people's faces and hands are not drawn in detail, so no
    face's expression and no fingers are named (the style's own words come with jobs._full_prompt)."""
    looks, objs = _looks(cid, sb), _objects(cid)
    frame, props = spec["frame"], spec.get("props") or []
    people = (spec.get("people") or []) if frame != "object" else []   # (an object view: the thing alone)
    # sizes are said against the body only where a body is in the picture
    size = sizes(cid, sb) if people else None
    own = {id(x): str(x.get("size") or "") for x in props}
    who0 = people[0]["who"] if people else ""
    held = [x for x in (_prop_for(p["holding"], props) for p in people if p.get("holding")) if x]
    away = next((p for p in people if p.get("facing") == "away"), None)
    beyond = next((p for p in people if p is not away), None)
    carrier = str(spec.get("carrier") or "").strip().rstrip(".")
    if re.match(r"(?:The|A|An) ", carrier):
        carrier = carrier[0].lower() + carrier[1:]
    out = [((figure and FIGURE_FRAME.get(frame)) or FRAME_WORDS[frame]).format(
        who=who0, carrier=_thing(carrier, objs, size), sleeves=sleeves(looks.get(who0, "")),
        whose="a " + looks.get(who0, "").split(",")[0].strip().rstrip(".") if looks.get(who0) else "their own",
        near=away["who"] if away else "", far=beyond["who"] if beyond else "", side=(away or {}).get("side", "left") if (away or {}).get("side") != "center" else "left")]
    if sc is not None and frame not in ("hands", "object") and indoor(sb, sc):
        out.append(INDOORS.format(place=place_of(sc)))
    after: list[str] = []
    for p in people:
        n = p["who"]
        prop = _prop_for(p["holding"], props) if p.get("holding") else None
        what = (prop or {}).get("what") or p.get("holding") or ""
        named = _thing(what, objs, size, own.get(id(prop), "")) if what else ""
        holding = f"holding {named}" if what else ""
        # the act already has the thing in the hand ("holding the receiver to his ear"): said again as "holding a
        # receiver" it was a second receiver (two thermos flasks, #129 scene 258) - then only what the thing is
        noun = _head(what)
        if what and noun and re.search(rf"\b{re.escape(noun)}\b", str(p.get("doing") or ""), re.I):
            holding = ""
            after.append(f"The {noun} in {_first(n)}'s hand is {named}.")
        if frame == "hands":
            act = ", ".join(x for x in [p.get("doing"), holding] if x)
            if act:
                out.append(f"The hands are {act}.")
            continue
        turned = frame == "over_shoulder" and p is away
        # (a face close-up names no chair or table: named, they pull the camera back and are drawn)
        bits = [POSE[p["pose"]] + (f" on {p['on']}" if p.get("on") and p["pose"] in ("sit", "kneel", "lie") and frame != "close" else "")]
        if frame not in ("close", "over_shoulder"):
            bits.append(f"{DEPTH_WORDS[p['depth']]} {SIDE_WORDS[p['side']]}")
        bits.append("seen from behind, in the near foreground" if turned else FACE_WORDS[p["facing"]])
        if p.get("doing"):
            bits.append(str(p["doing"]))
        if holding:
            bits.append(holding)
        look = looks.get(n, "")
        if frame == "wide":   # small in the place: the face is the reference picture's, its fine words only length
            look = far(look)
        if frame == "close":   # a head-and-shoulders view: shoes, skirt and stockings named pulled the camera back
            look = upper(look)
        elif turned:   # a back: the clothes of the upper body and the hair, no face words
            look = "; ".join(dict.fromkeys(x for x in (sleeves(look), _hair(look)) if x))
        elif frame in ("medium", "over_shoulder"):   # from the waist up: the legs' and feet's clothes are out of view
            look = upper(look, build=True)
        sent = f"{n}: {look.rstrip('.')}." if look else f"{n}."
        sent += f" {_first(n)} is " + ", ".join(b for b in bits if b) + "."
        if p.get("expression") and not turned and p.get("facing") != "away" and not figure:
            sent += f" {_first(n)}'s face: {p['expression']}."
        out.append(sent)
    # people the spec has at the same depth are one scale, said plainly (and measured afterwards: facesize.py)
    for g in same_depth({**spec, "people": people}):
        out.append(f"{' and '.join(p['who'] for p in g)} are at the same distance from the camera, drawn at one scale: "
                   "their heads the same size.")
    out += after
    acts = " ".join(str(p.get("doing") or "") for p in people)
    for x in props:
        if any(x is h for h in held):
            continue
        named, noun = _thing(x["what"], objs, size, own.get(id(x), "")), _head(x["what"])
        # a thing someone's act already names ("her hand resting on the notebook"): said again on its own it is a second
        # one - then only what that thing is
        if noun and re.search(rf"\b{re.escape(noun)}\b", acts, re.I):
            out.append(f"The {noun} is {named}, {x['where']}.")
        else:
            out.append(f"{named}, {x['where']}.")
    if people and props and frame != "hands":
        out.append("Each thing is drawn at its true size beside the people.")
    if spec.get("background"):
        out.append(f"Behind: {spec['background']}.")
    if spec.get("light"):
        out.append(f"Light: {spec['light']}.")
    if frame == "medium" and people and not figure:
        out.append(MEDIUM_BODY)
    text = " ".join(re.sub(r"\s+", " ", s).strip() for s in out if s)
    return sets.without_negatives(re.sub(r"\.{2,}", ".", text))


_LEGS = r"skirt|trousers|jeans|stockings|tights|socks|shoes|boots|sandals|clogs|slippers|legs?|feet|knees?(?!-)|hips"
_LOWER = re.compile(rf"\b(?:{_LEGS}|belly|waist|height|tall|short and|medium height|build|stocky|slim|plump|lanky|frame[d]?)\b", re.I)
_LOWER_ONLY = re.compile(rf"\b(?:{_LEGS})\b", re.I)


def upper(look: str, build: bool = False) -> str:
    """A look as far as a head-and-shoulders view shows it: the clauses about the legs, feet, height and build go.
    `build`: a waist-up view - the height and build stay, only the legs' and feet's clothes go."""
    drop = _LOWER_ONLY if build else _LOWER
    return sets.without_negatives(". ".join(
        ", ".join(c.strip() for c in re.split(r"[,;]\s*", s.rstrip(".")) if c.strip() and not drop.search(c))
        for s in re.split(r"(?<=\.)\s+", look) if s.strip()).replace("..", ".")).strip()


_FACE = re.compile(r"\b(?:face|eyes?|brows?|eyebrows?|nose|cheeks?|chin|jaw|lips?|skin|freckles|stubble|wrinkles?)\b", re.I)


def far(look: str) -> str:
    """A look for a wide view, people small in the place: without the sentences that are only the face's fine detail
    (three whole looks made a 4,200-character prompt; the face comes from each person's picture)."""
    keep = [x for x in re.split(r"(?<=\.)\s+", look) if x.strip() and not (_FACE.search(x) and not _GARMENT.search(x)
                                                                           and not re.search(r"\b(?:hair|bald|beard)\b", x, re.I))]
    return " ".join(keep) or look


def _head(what: str) -> str:
    """The noun a thing is called by: the last word before its first comma or 'with/of/on' ("an old cream-coloured
    telephone receiver, the size of a hand" -> receiver)."""
    first = re.split(r",|\bwith\b|\bof\b|\bon\b|\bopen\b|\(", _QUOTE.sub(" ", str(what or "")))[0]
    got = re.findall(r"[A-Za-z][A-Za-z'-]+", first)
    return got[-1].lower() if got else ""


def _hair(look: str) -> str:
    """The hair and headwear of a look, as a back view shows them: the clauses that name them, no face words."""
    pat = re.compile(r"\b(?:hair|bald|beanie|cap|hat|headscarf|bun|ponytail|braid)\b", re.I)
    return ", ".join(c.strip() for c in re.split(r"[,;.]\s+", look) if pat.search(c) and not _NEG.search(c)).rstrip(".")


def cameras(cid: int, sb: dict, place: str) -> dict[str, str]:
    """The cameras of a place a scene can be drawn from, {id: what it looks at}: those whose picture is drawn, and for a
    room only those standing inside it (#129 scenes 227, 234, 236: a talk at the pub's table drawn from the picture
    of the pub's front seen from the quay - "the bar outdoors")."""
    plan = ((sb.get("sets") or {}).get("plans") or {}).get(place) or {}
    return {a: str(cam.get("view") or a) for a, cam in (plan.get("cams") or {}).items()
            if sets.plate(cid, place, a).exists() and not (plan.get("indoor") and sets.outside_room(plan, a))}


def camera_of(cid: int, sb: dict, sc: dict, spec: dict | None = None) -> str:
    """The camera a spec scene is drawn from: the director's (`camera`), else the staging's; when that one cannot be
    used (it stands outside the room, its picture is not drawn), the usable camera most scenes of the place use."""
    setup = sc.get("setup") or ""
    if "|" not in setup:
        return ""
    place, angle = setup.split("|", 1)
    can = cameras(cid, sb, place)
    want = str((spec or {}).get("camera") or "")
    if want in can:
        return want
    if angle in can or not can:
        return angle
    used = [str(x.get("setup")).split("|", 1)[1] for x in sb.get("scenes") or [] if str(x.get("setup") or "").startswith(place + "|")]
    return max(can, key=lambda a: used.count(a))


def plate_for(cid: int, sb: dict, sc: dict, spec: dict) -> Path | None:
    """The place picture a spec scene is drawn from: its camera's (camera_of), in the scene's hour and state."""
    cam = camera_of(cid, sb, sc, spec)
    if not cam:
        return None
    return sets.scene_plate(cid, {**sc, "setup": sc["setup"].split("|", 1)[0] + "|" + cam})


def refs(cid: int, sb: dict, sc: dict, spec: dict) -> tuple[list[tuple[str, Path]], str]:
    """The reference pictures for a spec, at most four: each person's face once (their back view's hair and clothes
    for the one turned away), the place's picture for views that show it, the props' own pictures."""
    looks = _looks(cid, sb)
    frame, people = spec["frame"], spec.get("people") or []
    out: list[tuple[str, Path]] = []
    if frame == "hands" and people:
        n = people[0]["who"]
        f = sets.pic(cid, n, "hands")
        if f.exists() and _sheet_ok(f):
            out.append((f"{n}'s hands - the very same skin, age, build and nails", f))
    elif frame != "object":
        for p in people[:MAX_PEOPLE]:
            n = p["who"]
            f = cast.portrait(cid, n)
            if f.exists():
                first = looks.get(n, "").split(",")[0]
                out.append((f"who {first} ({n}) is - their face shape, features, hair and clothes"
                            + ("; in THIS picture seen from behind" if p.get("facing") == "away" else ""), f))
    if frame not in ("hands", "object") and len(out) < 4:
        f = plate_for(cid, sb, sc, spec)
        place = (sc.get("setup") or "|").split("|", 1)[0]
        if f and f.exists():
            out.append((sets.CLOSE_PLACE.format(place=place) if frame == "close" else f"{place}, the place where this scene happens{sets.lit_by(sc)}", f))
    objs = _objects(cid)
    for x in spec.get("props") or []:
        if len(out) >= 4:
            break
        key = next((k for k in objs if _same(k, x.get("what"))), None)
        f = sets.thing(cid, key) if key else None
        if f and f.exists() and all(f != g for _, g in out):
            out.append((sets.OBJECT_REF.format(name=f"the {key}" if not key.lower().startswith(("the ", "a ", "an ")) and "'s " not in key else key), f))
    names = [p["who"] for p in people if frame not in ("hands", "object")]
    lead = ("The reference images show, in order, " + "; ".join(f"({k + 1}) {t}" for k, (t, _) in enumerate(out)) + ". "
            "Paint ONE single full-frame illustration of the scene below, one continuous view filling the whole frame. "
            + (f"{' and '.join(names)} {'each appear' if len(names) > 1 else 'appears'} exactly once, with the face, features, "
               "hair and clothes of their reference and the pose, gaze and expression this scene gives them. " if names else "")
            ) if out else ""
    return out, lead + ("The scene:" if out else "")


def _sheet_ok(f: Path) -> bool:
    """A hands sheet that came out as scattered fragments (Broder's, #129) is no reference: a mostly empty picture."""
    try:
        from PIL import Image

        im = Image.open(f).convert("L").resize((64, 64))
        px = list(im.getdata())
        bg = max(set(px), key=px.count)
        return sum(abs(v - bg) > 24 for v in px) > 64 * 64 * 0.18
    except Exception:  # noqa: BLE001 - unreadable: not used
        return False


def seen(spec: dict, faces_only: bool = False) -> list[str]:
    """Who the spec's picture shows (nobody's face in a hands or object view); `faces_only`: those whose face is seen."""
    if spec.get("frame") in ("hands", "object"):
        return []
    return [p["who"] for p in spec.get("people") or [] if p.get("who") and not (faces_only and p.get("facing") == "away")]


def blocking(spec: dict, looks: dict[str, str]) -> str:
    """The spec's people as the picture check reads a blocking: left to right, each by their look's first words (the
    checker does not know names), their side and which way they face. '' with fewer than two people."""
    people = [p for p in spec.get("people") or [] if p.get("who")] if spec.get("frame") not in ("hands", "object") else []
    if len(people) < 2:
        return ""
    rows = []
    for p in sorted(people, key=lambda p: SIDES.index(p["side"]) if p.get("side") in SIDES else 1):
        look = " ".join(str(looks.get(p["who"]) or "").split(",")[0].split()[:14])
        rows.append(p["who"] + (f" ({look})" if look else "") + f" {SIDE_WORDS.get(p.get('side'), '')}, {FACE_WORDS.get(p.get('facing'), '')}")
    return "Left to right: " + "; ".join(rows) + "."


def _plainly(text: str, looks: dict[str, str], names: list[str]) -> str:
    """Words for a clip model, which knows no names: each person of the picture called by the first words of their look
    ("the 71-year-old German woman")."""
    for n in sorted(names, key=len, reverse=True):
        first = str(looks.get(n) or "").split(",")[0].strip().rstrip(".")
        call = f"the {first[0].lower() + first[1:]}" if first and len(first.split()) <= 8 else n
        text = re.sub(rf"\b{re.escape(n)}\b(?:'s\b)?|\b{re.escape(_first(n))}\b(?:'s\b)?",
                      lambda m: call + ("'s" if m.group(0).endswith("'s") else ""), text)
    return text


def motion(cid: int, sb: dict, spec: dict) -> str:
    """The clip's motion line of a spec scene: who moves and how, from the spec's own people and what they do - one
    plain sentence in positive words, the camera steady, only the people of the picture in it. The director's old
    line was written for the old picture idea (#129 scene 262: "her back still in the foreground" for what is now a
    face alone), and the clip model draws whatever the line names."""
    looks = _looks(cid, sb)
    frame = spec.get("frame")
    people = [p for p in spec.get("people") or [] if p.get("who")] if frame != "object" else []
    names = [p["who"] for p in people]
    act = lambda p: sets.positive_only(str(p.get("doing") or "")).strip().rstrip(".")   # noqa: E731
    if not people:
        return "Everything in the picture holds still in its own light, the camera steady."
    if frame == "hands":
        return _plainly(f"The two hands: {act(people[0]) or 'resting'}, one small slow movement, everything else holds still, "
                        "the camera steady.", looks, names)
    parts = []
    for p in people:
        if p.get("facing") == "away":
            parts.append(f"{p['who']}, seen from behind, holds still")
        else:   # (the act as the director wrote it - "head turned a little aside", "leaning forward": no verb is put before it)
            parts.append(f"{p['who']}: {act(p)}" if act(p) else f"{p['who']} breathes and blinks")
    only = " and ".join(names)
    said = _plainly("; ".join(parts) + f"; only {only} {'are' if len(names) > 1 else 'is'} in the picture, the camera steady.", looks, names)
    return said[0].upper() + said[1:]


def apply(cid: int, sb: dict, sc: dict, spec: dict) -> None:
    """Make the spec the scene's truth: its compiled words are what everyone reads (sets.words), its people the cast,
    its framing the shot, its people's acts the clip's motion line."""
    spec = {**spec, "words": words(cid, sb, spec, sc)}
    sc["spec"] = spec
    sc["shot"] = spec["frame"]   # (the frames are shot names)
    sc["cast"] = [p["who"] for p in spec.get("people") or []] if spec["frame"] != "object" else []
    sc.pop("alt_prompt", None)
    if sc.get("video_prompt") or sc.get("clip") == "lipsync":   # a scene the director gave a clip (a still stays one)
        sc["video_prompt"] = motion(cid, sb, spec)


# --- the director ---------------------------------------------------------------------------------------------------
RULES = (
    "You are the film's director. For each scene below write its picture as a SPEC - the one truth the picture is drawn "
    "from; code turns it into the painter's words and gives each person their face picture. Rules:\n"
    "- point: one sentence, what the viewer must understand from THIS picture for THIS line. carrier: the visible thing "
    "that carries it (whose face and what expression, which act, which object in which state).\n"
    "- A line of reasoning, realising, remembering or feeling: the face of the one who thinks it (close or medium), "
    "never hands or an object put in for variety. hands/object views only when the line is about that act or thing.\n"
    "- Writing is drawn only when the story needs it read (a clue in a notebook, a sign): give the exact words in double "
    "quotes, at most 6 words, in the prop's what (Hinrich's clock notebook, open at the line \"22 Uhr - stimmt\"); "
    "no other writing anywhere.\n"
    "- frame: wide (whole bodies, place around), medium (waist up), close (ONE face and shoulders, nothing done with the "
    "hands, no props), over_shoulder (exactly two: one near with the back to the camera, one beyond facing it), hands (one "
    "person's hands only), object (one thing alone: people stays empty).\n"
    "- people: ONLY who is seen in this picture, at most 3, each once, with the exact names of the book. Someone who "
    "was in the room in the last scene is NOT in this picture unless this picture needs them. side/depth place them; "
    "people who talk with each other, or whom the line has together, share ONE depth (in a medium view everyone "
    "does): they are drawn at one scale. facing 'away' only for the near person of an "
    "over_shoulder view. Whoever speaks the line, or is the one it is about, is in the picture with the face seen.\n"
    "- The painter draws EVERY person the words name. So a person who is not in `people` is never named or hinted at "
    "anywhere (doing, expression, props, background): 'looking up to the right', never 'looking at Jonas' or 'at "
    "someone beside him'; never guests, a crowd or figures in the background.\n"
    "- Keep each person on the same side of the picture through the consecutive scenes of one talk in one place (SIDES "
    "SO FAR), unless the story moves them.\n"
    "- pose sit/kneel/lie needs `on`: exactly what on, as the place really has it (a wooden chair at the kitchen table, "
    "a bar stool at the bar, a pew) - the floor or ground only where people there truly sit on it. Keep the seating of "
    "the book; add new seats to `seating`.\n"
    "- doing: the act in a few words (in a close view only the head's turn and the gaze); a thing in the hand is "
    "named in `holding`, and `doing` calls it by its plain noun at most once. holding: a prop's exact name from "
    "props, or ''. expression: the face. NEVER "
    "describe looks, age, hair or clothes anywhere (the book's look is added by code, word for word).\n"
    "- props: each thing once, with where it is ('on the kitchen table beside the cup', 'in Hilde's right hand'); "
    "the book's object names when it is one of them; only things the picture needs, at most 4. `size`: for a thing "
    "that is NOT one of the book's objects, its size against a grown person's body in a few plain words - never in "
    "centimetres or litres, the painter compares and does not measure ('as tall as a hand', 'as wide as a palm', 'as "
    "long as a forearm', 'as high as a seated person's shoulder'), the size only, never how it is held; '' only for the book's objects (theirs is added "
    "by code) and in an object view. A small thing stands where its size reads: beside or in the hands of the "
    "person, never alone at the front edge of the picture.\n"
    "- camera: the id of one of the place's cameras (THE BOOK); the picture of the place seen from it is given to the "
    "painter. The staging's camera when it is one of them, unless another shows better what is behind these people; "
    "the same camera through the consecutive scenes of one talk unless the view turns round. '' for hands and "
    "object views and for a place with no cameras.\n"
    "- background: what of the place that camera sees behind the people, things only (the place's fixed things). "
    "light: the scene's hour first, as its `time` gives it (morning, noon, afternoon, dusk, night), then where the "
    "light comes from.\n"
    "- Only positive words: say what is there, never what is not (no 'no', 'not', 'without').\n"
    "- An OWNER NOTE says what was wrong with the last picture: the spec must make that fault impossible.\n"
)


def _row(sb: dict, i: int, note: str, refused: dict | None = None) -> str:
    scenes = sb["scenes"]
    sc = scenes[i]
    st = sc.get("staged") or {}
    near = lambda k: scenes[k].get("narration", "") if 0 <= k < len(scenes) else ""   # noqa: E731
    there = ", ".join(f"{p['who']} ({p.get('pose', '')})" for p in st.get("present") or [] if p.get("who"))
    # the nearest earlier spec of the same place: who was on which side (people swapping sides from one picture of a
    # talk to the next is the fault the owner sees first)
    last = next((scenes[k]["spec"] for k in range(i - 1, max(-1, i - 7), -1)
                 if scenes[k].get("spec") and place_of(scenes[k]) == place_of(sc)), None)
    sides = "; ".join(f"{p['who']} {p.get('side')}" + (f", {p['pose']} on {p['on']}" if p.get("on") else "")
                      for p in (last or {}).get("people") or [] if p.get("who"))
    if sides and (last or {}).get("camera"):
        sides += f" (camera {last['camera']})"
    was = refused or sc.get("spec")
    old = json.dumps({k: v for k, v in was.items() if k not in ("words", "scene")}, ensure_ascii=False) if was else sets.words(sc)
    cam = (sc.get("setup") or "|").split("|", 1)[1]
    # a picture held through a passage (reuse.plan_chapters): it is on screen for all of the passage's sentences, so it
    # is written for the passage - #141 (2026-12-21): written for its first line, 20 of 24 such pictures left out people
    # who talk in their passage (picture 201: Inken alone, held through 15 lines of her quarrel with her father)
    held = [k for k, x in enumerate(scenes) if (x.get("reuse") or {}).get("hold") and (x.get("reuse") or {}).get("from") == i]
    passage = ""
    if held:
        who = list(dict.fromkeys([*(sc.get("speakers") or []), *(sc.get("cast") or []),
                                  *(p for k in held for p in [*(scenes[k].get("speakers") or []), *(scenes[k].get("cast") or [])])]))
        lines = " | ".join(str(scenes[k].get("narration") or "")[:90] for k in held[:12])
        passage = (f"  THIS PICTURE STAYS ON SCREEN through {len(held) + 1} sentences (THE LINE and: {lines}). Write the "
                   f"passage, not THE LINE: a view of the place wide enough for everyone there in these sentences "
                   f"({', '.join(who) or 'nobody named'}), each in a pose that lasts (sitting, standing, listening), "
                   "no gesture or object that belongs to one sentence only.\n")
    return (f"SCENE {i}\n  place: {place_of(sc) or '?'}; time: {st.get('time') or ''}; the staging's camera: {cam or '-'}\n"
            f"  before: {near(i - 2)} {near(i - 1)}\n  THE LINE: {sc.get('narration', '')}\n  after: {near(i + 1)}\n"
            f"  speakers: {', '.join(sc.get('speakers') or []) or '-'}"
            + (" (spoken on screen: the speaker's face must be seen)" if sc.get("clip") == "lipsync" and sc.get("speakers") else "")
            + f"; in the room by the staging: {there or '-'}\n"
            + (f"  SIDES SO FAR in this place: {sides}\n" if sides else "")
            + (f"  your last spec of this scene: {old}\n" if was else f"  the old picture idea: {old}\n")
            + passage
            + (f"  OWNER NOTE: {note}\n" if note else ""))


SEAT_RULES = (
    "You are the film's director. Before the scenes are drawn, decide the things below ONCE for the whole episode; "
    "every picture then keeps them.\n"
    "- `seating`: for the place given, each person who sits, kneels or lies there: exactly what on, as the place "
    "really has it (a wooden chair at the kitchen table, a bar stool at the bar, a pew) - one seat each for the whole "
    "episode, people who talk together at the same table, the floor or ground only where people there truly sit on "
    "it. [] when no place is given.\n"
    "- `sizes`: for each OBJECT given, its size against a grown person's body in a few plain words, never in "
    "centimetres or litres - the painter compares, it does not measure ('as tall as a forearm and as thick as a "
    "wrist', 'as wide as a palm', 'as long as an arm'). The size only, never how it is held or carried. [] when no "
    "object is given.\n"
    "Only positive words.\n"
)
NEAR = 6   # scenes of one place this close together are one talk: written in turn, each seeing the sides of the last


def chains(sb: dict, todo: list[int], batch: int = 8) -> list[list[list[int]]]:
    """The scenes to write, as work that can go side by side: each chain is a list of batches written in turn (the
    scenes of one place near each other - a later batch reads the sides and camera of the one before), and chains do
    not read each other. Short chains are put together into one batch (one call)."""
    scenes = sb["scenes"]
    runs: dict[str, list[list[int]]] = {}
    for i in sorted(todo):
        mine = runs.setdefault(place_of(scenes[i]), [])
        if mine and i - mine[-1][-1] <= NEAR:
            mine[-1].append(i)
        else:
            mine.append([i])
    out, small = [], []
    for run in sorted((r for rs in runs.values() for r in rs), key=lambda r: r[0]):
        if len(run) >= batch:
            out.append([run[k:k + batch] for k in range(0, len(run), batch)])
        elif small and len(small[-1]) + len(run) <= batch:
            small[-1] += run
        else:
            small.append(list(run))
    return sorted(out + [[part] for part in small], key=lambda c: c[0][0])


def write(ch: dict, sb: dict, todo: list[int], notes: dict[int, str] | None = None, log=print, batch: int = 8, workers: int | None = None) -> dict:
    """The director writes the specs of scenes `todo` (indexes), checked by code; a scene whose spec fails goes back
    once with its faults. Applies the good ones to sb. Returns {"done": [...], "failed": {i: [faults]}}.

    First the episode's book is completed in small calls (who sits on what in each place, each object's size against
    the body); then the scenes are written several batches at a time (#129: 270 scenes were 34 calls one after the
    other). The AI's quota running out stops it all (llm.QuotaError, raised on)."""
    import threading

    from . import config, llm
    from .pipeline import script
    from .threads import Pool

    cid, notes = ch["id"], notes or {}
    scenes = sb["scenes"]
    todo = [i for i in dict.fromkeys(todo) if 0 <= i < len(scenes)]
    done, failed = [], {}
    lock = threading.Lock()   # the book (seating, sizes) is read and added to by several batches at once
    halt = threading.Event()
    workers = max(1, int(workers or config.get("spec_parallel") or 4))

    def seat(rows: list[dict], change: bool) -> None:
        with lock:
            for s in rows or []:
                if s.get("place") and s.get("who") and s.get("on"):
                    at = sb.setdefault("spec_seating", {}).setdefault(str(s["place"]), {})
                    if change or str(s["who"]) not in at:   # decided once; only an owner's note moves someone
                        at[str(s["who"])] = " ".join(str(s["on"]).split())[:160]

    def the_book() -> str:
        with lock:
            return book(cid, sb)

    def decide(place: str, objects: list[str]) -> None:
        """One small call: the seating of one place, or the sizes of the book's objects."""
        rows = ""
        if place:
            idxs = [i for i in todo if place_of(scenes[i]) == place]
            sitters = sorted({p["who"] for i in idxs for p in (scenes[i].get("staged") or {}).get("present") or []
                              if p.get("who") and p.get("pose") in ("sit", "kneel", "lie")})
            rows = (f"PLACE: {place}\n  its fixed things: {', '.join(_fixed(sb, place)) or '(none listed)'}\n"
                    f"  its look: {next((str(p.get('look') or '') for p in [*((sb.get('sets') or {}).get('places') or []), *(sb.get('places') or [])] if isinstance(p, dict) and p.get('name') == place), '')}\n"
                    f"  who sits, kneels or lies there in the episode: {', '.join(sitters)}\n"
                    "  some of the lines spoken there:\n" + "\n".join(f"  - {scenes[i].get('narration', '')}" for i in idxs[:14]))
        if objects:
            objs = _objects(cid)
            rows += "\nOBJECTS:\n" + "\n".join(f"- {n}: {objs.get(n, '')}" for n in objects)
        got = script._ask(script._system(ch), SEAT_RULES + "\n" + rows, BOOK_SCHEMA, max_tokens=2500, role="director")
        seat([{**s, "place": place} for s in got.get("seating") or []] if place else [], False)
        with lock:
            for s in got.get("sizes") or []:
                name, size = str(s.get("object") or ""), size_only(s.get("size"))[:120]
                key = next((k for k in objects if _same(k, name)), None)
                if key and size and not _UNITS.search(size) and not _NEG.search(size):
                    sb.setdefault("spec_sizes", {})[key] = size

    def ask(idxs: list[int], faults: dict[int, list[str]], refused: dict[int, dict] | None = None) -> dict[int, dict]:
        rows = "\n".join(_row(sb, i, notes.get(i, ""), (refused or {}).get(i))
                         + ("  THAT SPEC WAS REFUSED, mend exactly this: " + "; ".join(faults[i]) + "\n" if faults.get(i) else "")
                         for i in idxs)
        got = script._ask(script._system(ch), RULES + "\nTHE BOOK\n" + the_book() + "\n\nSCENES\n" + rows,
                          SPECS_SCHEMA, max_tokens=12000, role="director")
        seat(got.get("seating") or [], any(notes.get(i) for i in idxs))
        return {int(s.get("scene", -1)): s for s in got.get("scenes") or [] if int(s.get("scene", -1)) in idxs}

    def one(part: list[int]) -> None:
        try:
            specs = ask(part, {})
        except llm.QuotaError:   # the run waits for the quota (jobs): never drawn on the old path for that
            raise
        except Exception as e:  # noqa: BLE001 - left on the old path, said
            log(f"Đạo diễn chưa viết được bản mô tả cho {len(part)} cảnh ({str(e)[:120]}).")
            with lock:
                failed.update({i: [f"no answer: {str(e)[:80]}"] for i in part})
            return
        faults = {i: (lint(cid, sb, scenes[i], specs[i]) if i in specs else ["no spec returned"]) for i in part}
        again = [i for i in part if faults[i]]
        if again:
            try:
                specs.update({i: s for i, s in ask(again, faults, specs).items()})
            except llm.QuotaError:
                raise
            except Exception as e:  # noqa: BLE001
                log(f"Hỏi lại đạo diễn chưa được ({str(e)[:120]}).")
            faults.update({i: (lint(cid, sb, scenes[i], specs[i]) if i in specs else ["no spec returned"]) for i in again})
        with lock:
            for i in part:
                if [f for f in faults[i] if not SOFT.search(f)]:
                    failed[i] = faults[i]
                else:   # (only faults of scale left: settled by code - never the old path for a missing size)
                    spec = {key: specs[i].get(key, "") for key in KEYS}
                    apply(cid, sb, scenes[i], settle(scenes[i], spec) if faults[i] else spec)
                    done.append(i)

    def chain(parts: list[list[int]]) -> None:
        for part in parts:
            if halt.is_set():
                return
            one(part)

    def together(jobs_: list) -> None:
        """Run the calls side by side; the quota running out (or any error of ours) stops the rest and is raised on."""
        if not jobs_:
            return
        with Pool(max_workers=min(workers, len(jobs_)), thread_name_prefix="spec") as pool:
            futs = [pool.submit(fn, *a) for fn, *a in jobs_]
            err = None
            for fut in futs:
                try:
                    fut.result()
                except BaseException as e:  # noqa: BLE001 - the first one is raised once the running calls are back
                    if err is None or isinstance(e, llm.QuotaError):
                        err = e
                    halt.set()
                    for x in futs:
                        x.cancel()
            if err is not None:
                raise err

    # 1. the book, once: the seats of each place someone sits in (not decided yet), the objects' sizes still missing
    seated = sb.get("spec_seating") or {}
    need = []
    for place in dict.fromkeys(place_of(scenes[i]) for i in todo):
        sitters = {p["who"] for i in todo if place_of(scenes[i]) == place for p in (scenes[i].get("staged") or {}).get("present") or []
                   if p.get("who") and p.get("pose") in ("sit", "kneel", "lie")}
        if place and sitters - set(seated.get(place) or {}):
            need.append((decide, place, []))
    unsized = [k for k in _objects(cid) if k not in sizes(cid, sb)]
    if unsized:
        need.append((decide, "", unsized))

    def quietly(fn, *a) -> None:
        try:
            fn(*a)
        except llm.QuotaError:
            raise
        except Exception as e:  # noqa: BLE001 - the scenes are still written: each batch then seats its own people
            log(f"Chưa quyết được chỗ ngồi/kích thước đồ vật trước ({str(e)[:100]}).")

    together([(quietly, *j) for j in need])
    # 2. the scenes, several batches at a time
    together([(chain, c) for c in chains(sb, todo, batch)])
    done.sort()
    failed = dict(sorted(failed.items()))
    if done:
        log(f"Đạo diễn viết bản mô tả cho {len(done)} cảnh (một sự thật mỗi cảnh, code soát và dịch ra lệnh vẽ).")
    if failed:
        log("Bản mô tả còn lỗi sau một lần hỏi lại, giữ đường cũ: " + "; ".join(f"cảnh {i + 1}: {', '.join(f[:2])}" for i, f in failed.items()))
    return {"done": done, "failed": failed}


def brief(ch: dict, cfg: dict, sb: dict, sc: dict, full_prompt, note: str = "") -> tuple[str, list]:
    """The drawing's prompt and references for a spec scene (jobs._set_brief): compiled now, from the spec and the book
    as they stand."""
    from . import figure_style

    cid, spec = ch["id"], sc["spec"]
    text = words(cid, sb, spec, sc, figure_style.style(cfg))
    people = bool(spec.get("people")) and spec["frame"] != "object"
    # (a redraw's note is a checker's sentence: its clauses of what is NOT there would be drawn, like any other's)
    note = sets.without_negatives(note) if note else ""
    shows_place = spec["frame"] not in ("hands", "object", "close")
    # (`compiled`: these words are the spec's, positive and checked - "the tower foot", "the clock face" and its "two
    # hands" are things, not bodies, and stay in a picture with nobody in it)
    prompt = full_prompt(cfg, text + (f" {note}" if note else ""), sb, place_look=sets.place_look(sb, sc) if shows_place else "",
                         people=people, named=True, body=spec["frame"] == "wide", compiled=True, hour=sets.hour_of(sc))
    got, lead = refs(cid, sb, sc, spec)
    return (f"{lead} {prompt}" if lead else prompt), got


def dump(sb: dict, idxs: list[int]) -> str:
    return json.dumps({i: (sb["scenes"][i].get("spec") or {}) for i in idxs}, ensure_ascii=False, indent=1)
