"""The reference pictures of an episode, made before its scenes and shown to the owner (gates.py) - the owner's way of
working with the review stops (channel setting owner_gates, Rơm Vàng 2026-12-06):

- each character: a set of five pictures - a head-and-shoulders portrait with the face large and sharp, then the whole
  body from the front, the left, the right and the back, all drawn from that one face, and checked to be the same person.
  Before the first set the art director gives every character marks of their own that nobody else in the cast shares
  (hair colour and style, build, main colour of the clothes, one sign seen from afar), so a glance tells who is who.
  An approved set is kept for the channel (cast.json "sheet_ok") and never drawn again.
- the episode's main places (in two scenes or more), from the camera positions the director says its scenes need, and
  the main objects the story keeps coming back to (a stake, a hoe). Kept in the channel's library (cast/<id>/sets/):
  once approved, a later episode that goes back there draws from them instead of making them again.

The scenes are then drawn from these: at most two characters' faces, the place from that camera position, one object.
"""
from __future__ import annotations

import copy
import hashlib
import json
import math
import re
import time
from pathlib import Path

from . import activity, cast, config, cutout, floorplan, layout, llm
from .pipeline.script import SHOTS

RULES = 1   # how a character set is drawn: a set approved under older rules is still kept (the owner approved it)
VIEWS = ("portrait", "front", "left", "right", "back")
VIEW_VI = {"portrait": "chân dung", "front": "toàn thân trước", "left": "nghiêng trái", "right": "nghiêng phải", "back": "phía sau",
           "hands": "bàn tay", "feet": "bàn chân"}
# a character's hands and feet, drawn before the scenes that show only them (the owner, 2026-12-09: "có một số cảnh chỉ
# có bàn tay, bàn chân thì model cũng phải vẽ trước bàn tay, bàn chân của nhân vật đó"): only for who has such a scene
PARTS = ("hands", "feet")
TURN = {"left": "seen from the side, in profile, facing LEFT of the frame",
        "right": "seen from the side, in profile, facing RIGHT of the frame",
        "back": "seen from BEHIND, back to the camera: the back of the head, the hair and the back of the clothes"}

# a stoop named in a look ("sharply hunched") drew an upright front and back view four times (Bà Nhung, Tập 4,
# 2026-12-07): each view is told how the stoop shows from where it looks
_STOOP = re.compile(r"\b(hunch\w*|stoop\w*|bent (forward|over|double)|bowed back|hump\w*)", re.I)
_STOOP_SEEN = {
    "front": "Her stoop shows from the front: the head carried low and pushed forward, level with or below the shoulders, "
             "the chin jutting out, the rounded upper back rising above the shoulders behind the head, shoulders rounded "
             "and dropped forward, knees a little bent",
    "side": "Her stoop shows from the side: the upper back curved forward into a rounded hump at the shoulders, the neck "
            "and head pushed forward ahead of the chest, the hips and legs under her, knees a little bent",
    "back": "Her stoop shows from behind: the upper back curved into a rounded hump, the head dropped forward and low "
            "so it sits below the top of the hump, shoulders rounded forward, knees a little bent"}


def posture(look: str, view: str) -> str:
    """How a stooped character's posture shows from this view ('' for one standing upright)."""
    if not _STOOP.search(look or ""):
        return ""
    s = _STOOP_SEEN["side" if view in ("left", "right") else "back" if view == "back" else "front"]
    return s if re.search(r"\b(woman|girl|she)\b", look, re.I) else s.replace("Her ", "His ")


# --- where things are kept ----------------------------------------------------------------------------------------
def pic(cid: int, name: str, view: str) -> Path:
    return cast.portrait(cid, name) if view == "portrait" else cast.angle(cid, name, view)


def _lib_dir(cid: int) -> Path:
    d = cast._dir(cid) / "sets"
    d.mkdir(parents=True, exist_ok=True)
    return d


def library(cid: int) -> dict:
    try:
        return json.loads((_lib_dir(cid) / "library.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {"places": {}, "objects": {}}


def save_library(cid: int, lib: dict) -> None:
    (_lib_dir(cid) / "library.json").write_text(json.dumps(lib, ensure_ascii=False, indent=1), encoding="utf-8")


def plate(cid: int, place: str, angle: str, gone=(), hour: str = "") -> Path:
    """A place's picture from one angle; with `gone`, the place after the story tore those landmarks down (its own
    picture: Tập 4's garden scenes after the duck pen was pulled up copied the pen, whole, from the one plate); with
    `hour` (dusk, night), the place in that light."""
    tail = ("__gone_" + hashlib.sha1("|".join(sorted(map(str, gone))).encode()).hexdigest()[:8]) if gone else ""
    return _lib_dir(cid) / f"{cast.slug(place)}__{cast.slug(angle)}{tail}{'__' + hour if hour else ''}.png"


_NIGHT = re.compile(r"\b(night|midnight|lamplight|moonlight|moonlit|kerosene lamp|oil lamp|lamp flame|candlelight|candle|lamplit)\b")
_DUSK = re.compile(r"\b(dusk|evening|twilight|sunset|nightfall|dawn|first light)\b")
_DAY = re.compile(r"\b(morning|noon|midday|afternoon|daytime|daylight)\b")


def hour_of(sc: dict) -> str:
    """'night', 'dusk' or '' (day) for a scene: its words, else its staged moment ('day 1 lamp-lighting'). Tập 4's night
    rooms (53-71) were drawn from the rooms' daylight pictures, sunny windows behind a lamp's flame."""
    moment = str((sc.get("staged") or {}).get("time") or "").lower()
    if sc.get("spec"):
        # a spec scene: the hour its director wrote in `light` ("late night, warm lamp light"), else the staged moment -
        # never a lamp or a candle named among its things (#129 scene 130: the church's candle stand in the afternoon
        # brought the night picture of the nave and "a dark night scene"), never the words it replaced
        light = str(sc["spec"].get("light") or "").lower()
        if re.search(r"\b(?:night|midnight|moonlight|moonlit)\b", light) or (not _DAY.search(light) and re.search(r"night|lamp|moon|candle", moment)):
            return "night"
        if _DUSK.search(light) or (not _DAY.search(light) and re.search(r"dusk|evening|twilight|dawn|sunset", moment)):
            return "dusk"
        return ""
    words_ = (words(sc) + " " + (sc.get("image_prompt") or "")).lower()
    if _NIGHT.search(words_) or re.search(r"night|lamp|moon|candle", moment):
        return "night"
    if _DUSK.search(words_) or re.search(r"dusk|evening|twilight|dawn|sunset", moment):
        return "dusk"
    return ""


def scene_plate(cid: int, sc: dict) -> Path | None:
    """The place picture a scene is drawn from: its angle, in the state the story has left the place in by then (the
    torn-down landmarks' picture when it is drawn) and in its hour (the night picture), each when drawn; else the place
    as built. None without a setup."""
    setup = sc.get("setup") or ""
    if "|" not in setup:
        return None
    place, angle = setup.split("|", 1)
    gone = tuple((sc.get("staged") or {}).get("torn") or [])
    hour = hour_of(sc)
    tries = [(gone, hour)] if gone and hour else []
    tries += [(gone, "")] if gone else [((), hour)] if hour else []
    for g, h in tries:
        f = plate(cid, place, angle, g, h)
        if f.exists():
            return f
    return plate(cid, place, angle)


def one_view(cfg: dict) -> bool:
    """One picture per place (owner 2026-12-17: Tập 6's banyan drawn from three cameras did not read as one place; the
    AI-drama makers keep one master picture of a place and let the video model turn the camera inside a clip). On by
    default for a channel drawn on Flow; `one_view_per_place: false` brings back a picture per camera."""
    from . import flowdraw
    v = cfg.get("one_view_per_place")
    return bool(v) if v is not None else flowdraw.on(cfg)


def main_angle(sb: dict, place: str) -> str | None:
    """The camera of a place that the most scenes are taken from: its one master picture."""
    for p in (sb.get("sets") or {}).get("places") or []:
        if p.get("name") == place and p.get("angles"):
            return max(p["angles"], key=lambda a: len(a.get("scenes") or []))["id"]
    return None


def angle_view(sb: dict, setup: str) -> str:
    """The words for a camera of a place ("from the well, looking at the banyan"), its id if it has none."""
    place, _, angle = (setup or "").partition("|")
    for p in (sb.get("sets") or {}).get("places") or []:
        if p.get("name") == place:
            for a in p.get("angles") or []:
                if a.get("id") == angle:
                    return str(a.get("view") or angle.replace("_", " "))
    return angle.replace("_", " ")


def master_plate(cid: int, sb: dict, sc: dict) -> Path | None:
    """The master picture of a scene's place (one_view), in the scene's hour and state like scene_plate."""
    setup = sc.get("setup") or ""
    if "|" not in setup:
        return None
    place = setup.split("|", 1)[0]
    main = main_angle(sb, place)
    return scene_plate(cid, {**sc, "setup": f"{place}|{main}"}) if main else None


HOUR_VI = {"night": "ban đêm", "dusk": "chập tối"}


def plate_state(cid: int, sc: dict) -> dict | None:
    """The place picture of a scene as the drawing will take it (scene_plate) and whether it is the one of the scene's
    own state: {"file", "want" (in words), "exact", "have" (in words, when another stands in)}. None for a close view
    or a scene with no setup. The owner, 2026-12-09: "cảnh đêm thì phải dùng đúng ảnh cảnh đêm, cảnh chuồng vịt đã mất
    đi thì phải đúng ảnh" - scene_plate falls back to the day picture, or the place still whole, when the one of the
    state was never drawn, and Tập 4's night rooms and pen-less yard came out wrong from it."""
    setup = sc.get("setup") or ""
    if "|" not in setup or close_only(sc):
        return None
    place, angle = setup.split("|", 1)
    gone = tuple((sc.get("staged") or {}).get("torn") or [])
    hour = hour_of(sc)
    f = scene_plate(cid, sc)
    say = lambda g, h: " · ".join([place, *([HOUR_VI[h]] if h else []), *([f"đã dỡ {', '.join(map(str, g))}"] if g else [])])  # noqa: E731
    exact = bool(f and f == plate(cid, place, angle, gone, hour) and f.exists())
    have = ""
    if f and f.exists() and not exact:
        g_ = gone if "__gone_" in f.name else ()
        h_ = next((h for h in HOUR_VI if f.stem.endswith("__" + h)), "")
        have = say(g_, h_)
    return {"file": f, "want": say(gone, hour), "exact": exact, "have": have}


def thing(cid: int, name: str) -> Path:
    return _lib_dir(cid) / f"obj__{cast.slug(name)}.png"


# --- the art director's part ---------------------------------------------------------------------------------------
MARKS_SCHEMA = {"type": "object", "properties": {"cast": {"type": "array", "items": {"type": "object", "properties": {
    "name": {"type": "string"}, "face": {"type": "string"}, "look": {"type": "string"},
    "marks_vi": {"type": "array", "items": {"type": "string"}}},
    "required": ["name", "face", "look", "marks_vi"], "additionalProperties": False}}},
    "required": ["cast"], "additionalProperties": False}


def give_marks(ch: dict, sb: dict, names: list[str], log, notes: dict[str, str] | None = None) -> list[str]:
    """Every character in `names` without marks (or with an owner's note) gets a look of their own: hair colour and
    style, build, the main colour of the clothes and one sign seen from afar, none of them shared with anyone else in
    the cast. Returns the names changed (their old pictures are dropped)."""
    from .pipeline import script

    cid = ch["id"]
    people = cast.load(cid)
    notes = notes or {}
    todo = [c for c in people if c["name"] in names and (c["name"] in notes or not c.get("marks_vi"))]
    if not todo:
        return []
    others = [c for c in people if c not in todo and (c.get("marks_vi") or c.get("sheet_ok"))]
    rows = "\n".join(f"- {c['name']}: {c.get('look', '')}" + (f"\n  OWNER'S CORRECTION (must be followed): {notes[c['name']]}" if c["name"] in notes else "")
                     for c in todo)
    fixed = "\n".join(f"- {c['name']}: {c.get('look', '')}" for c in others)
    out = script._ask(
        script._system(ch),
        "You are the art director fixing how each recurring character looks, once, for the whole series. A viewer must "
        "tell every character from every other one at a glance - even small in a wide shot, even from behind. Rewrite "
        "the characters below. For each give:\n"
        "- `look`: 45-80 words of English a painter can follow every time: age and gender first, build and height, face "
        "(shape, skin, eyes, brows, one feature of their own), HAIR COLOUR AND HAIR STYLE (always both, exactly: 'jet-black "
        "hair in a low tight bun', 'grey hair cropped very short'), then the clothes they ALWAYS wear with exact colours "
        "(top, bottom, footwear). Only what never changes: no hat, tool, basket or bowl that belongs to a moment (those "
        "go in the scenes), no expression, no pose.\n"
        "- `face`: 25-45 words for a head-and-shoulders portrait: age, gender, face, hair colour and style, the collar "
        "and colour of the top. Nothing below the shoulders.\n"
        "- `marks_vi`: 3-4 short Vietnamese phrases, the signs that tell this person apart at a glance (dáng người, "
        "màu và kiểu tóc, màu áo chủ đạo, một nét riêng).\n"
        "Rules: ONE outfit for the whole series, and in it one signature piece in a clear colour of its own (a maroon "
        "diamond-pattern sweater vest, an olive-green pith helmet, a navy zip jacket, a turmeric-yellow blouse) that "
        "nobody else wears - worn and patched as life leaves it, but never faded so pale that it reads grey from across "
        "the yard: the viewer knows them by it at a glance, as in a good animated series; no two characters share the "
        "main colour of their top, nor the same hair colour AND style, nor the same "
        "build AND height; a sign seen from afar or from behind for each (a bun, a stoop, a bald crown, a big frame, a "
        "patched shoulder). Say how the top is worn (tucked into the trousers, or loose over them) and whether a hat "
        "is always on, so no picture tucks or uncovers it by chance. Keep each person's age, gender, role and the time and place of the story "
        f"({sb.get('period_look') or sb.get('setting') or ''}): clothes and hair as people there really had them. Keep "
        "what the old look got right; change what clashes with another character. An owner's correction is followed "
        "exactly.\n\nCharacters to write:\n" + rows
        + (f"\n\nAlready fixed (do not change; do not copy their colours, hair or build):\n{fixed}" if fixed else ""),
        MARKS_SCHEMA, max_tokens=6000, role="director")
    got = {str(c.get("name")): c for c in out.get("cast") or []}
    changed = []
    for c in people:
        new = got.get(c["name"])
        if c in todo and new and new.get("look") and new.get("face"):
            c["look"] = " ".join(str(new["look"]).split())[:900]
            c["face"] = " ".join(str(new["face"]).split())[:500]
            c["marks_vi"] = [str(x).strip()[:80] for x in new.get("marks_vi") or []][:4]
            c.pop("sheet_ok", None)
            changed.append(c["name"])
    cast.save(cid, people)
    for name in changed:
        for v in VIEWS:
            pic(cid, name, v).unlink(missing_ok=True)
    if changed:
        log("Đạo diễn đặt dấu nhận diện riêng cho: " + ", ".join(changed) + ".")
    return changed


# the camera moves a still picture can have (render's motions)
CAMERA = ("zoom_in", "zoom_out", "pan_left", "pan_right", "pan_up", "pan_down", "push_tl", "push_tr", "push_bl", "push_br", "drift_diag", "punch_in")

SETS_SCHEMA = {"type": "object", "properties": {
    "places": {"type": "array", "items": {"type": "object", "properties": {
        "name": {"type": "string"}, "look": {"type": "string"},
        "angles": {"type": "array", "items": {"type": "object", "properties": {
            "id": {"type": "string"}, "view": {"type": "string"}, "view_vi": {"type": "string"}, "scenes": {"type": "array", "items": {"type": "integer"}}},
            "required": ["id", "view", "view_vi", "scenes"], "additionalProperties": False}}},
        "required": ["name", "look", "angles"], "additionalProperties": False}},
    "objects": {"type": "array", "items": {"type": "object", "properties": {
        "name": {"type": "string"}, "name_vi": {"type": "string"}, "look": {"type": "string"}, "size": {"type": "string"},
        "scenes": {"type": "array", "items": {"type": "integer"}}},
        "required": ["name", "name_vi", "look", "size", "scenes"], "additionalProperties": False}},
    "fixes": {"type": "array", "items": {"type": "object", "properties": {"index": {"type": "integer"}, "image_prompt": {"type": "string"}},
                                         "required": ["index", "image_prompt"], "additionalProperties": False}},
    "variants": {"type": "array", "items": {"type": "object", "properties": {
        "name": {"type": "string"}, "label_vi": {"type": "string"}, "look": {"type": "string"}, "scenes": {"type": "array", "items": {"type": "integer"}}},
        "required": ["name", "label_vi", "look", "scenes"], "additionalProperties": False}},
    "shots": {"type": "array", "items": {"type": "object", "properties": {
        "index": {"type": "integer"}, "clip": {"type": "string", "enum": ["lipsync", "motion"]},
        "shot": {"type": "string"}, "camera": {"type": "string", "enum": list(CAMERA)}, "video_prompt": {"type": "string"},
        "acting": {"type": "array", "items": {"type": "object", "properties": {"who": {"type": "string"}, "face": {"type": "string"}},
                                              "required": ["who", "face"], "additionalProperties": False}},
        "people": {"type": "array", "items": {"type": "object", "properties": {
            "who": {"type": "string"}, "x": {"type": "number"}, "feet": {"type": "number"}, "size": {"type": "number"},
            "pose": {"type": "string", "enum": ["stand", "walk", "sit", "kneel", "crouch", "lie"]},
            "facing": {"type": "string", "enum": ["front", "back", "left", "right"]}},
            "required": ["who", "x", "feet", "size", "pose", "facing"], "additionalProperties": False}},
        "things": {"type": "array", "items": {"type": "object", "properties": {
            "what": {"type": "string"}, "x": {"type": "number"}, "y": {"type": "number"}, "w": {"type": "number"}, "h": {"type": "number"}},
            "required": ["what", "x", "y", "w", "h"], "additionalProperties": False}},
        "horizon": {"type": "number"}, "restage": {"type": "boolean"}},
        "required": ["index", "clip", "shot", "camera", "video_prompt", "acting", "people", "things", "horizon", "restage"], "additionalProperties": False}}},
    "required": ["places", "objects", "fixes", "variants", "shots"], "additionalProperties": False}

# how every scene is shot. The owner, 2026-12-10, after Tập 4 (stills between clips "rất loạn") and a study of the
# animated channel "Hiên Nhà 199x" (408 shots in 20 min: every one moving, about 3 s, one small action, the camera
# still, hard cuts, conversations cut wide -> two-shot -> speaker -> listener): every scene is a short clip.
SHOT_GRAMMAR = (
    "CUTTING A CONVERSATION, as animated films do: when the story comes to a place, open on a `wide` or `establishing` "
    "view that shows where we are and who is there; then the two people together (`medium` two-shot from the side, or "
    "`over_shoulder`); then the one who speaks (`close` or `medium`), and cut to the one who LISTENS while the line "
    "goes on or right after it - their face reacting (frowns, looks down, holds back a laugh) tells the viewer what "
    "the line means. Back and forth between the two (shot / reverse shot), the camera returning to the same few "
    "positions so the viewer never loses where everyone stands; a `wide` again when someone comes in, leaves or the "
    "talk turns. A cutaway to the thing they talk about (`object`, `hands`) gives the eye a rest. The same framing "
    "twice in a row is right for shot / reverse shot between two people (close on one, close on the other); never "
    "the same person in the same framing twice in a row.")
SHOT_RULES = (
    "EVERY scene is a short moving clip (about 3 seconds of picture per cut): never a still picture, because stills "
    "between clips look dead and the episode reads as a mess. What moves is SMALL and ONE thing - a single action a "
    "person really does in two or three seconds: pours tea, lifts the cup, turns her head to him, points at the gate, "
    "shakes his head, wipes her hands on her shirt, steps through the doorway, lowers his eyes; for a picture without "
    "people, the life of the place (steam rising from the pot, leaves stirring, the ducks waddling, smoke from the "
    "kitchen roof). Never a big action in one clip (a fight, a chase, a throw across the yard, a fall): break it into "
    "small clips of one step each - the hand grabs the stake; the stake lands by her feet; her face. The camera stands "
    "STILL in every clip: no pan, no zoom, no push; the change of view is the CUT to the next scene.\n"
    "- `lipsync`: the one who speaks is seen from the front or three-quarter, face large enough for the mouth to read "
    "(`close` or `medium`), saying their own line in this scene.\n"
    "- `motion`: every other scene - the listener reacting, two people seen together, the place, an object, hands at "
    "work, someone walking in.\n"
    "`video_prompt` for both: one plain sentence in positive words of the ONE small movement, its speed and "
    "direction, who stays still, and 'the camera steady' (the clip model draws every thing a sentence names, even after "
    "'no' or 'nobody': name only what is there). For lipsync it is how the speaker's BODY acts the line besides the "
    "lips (leans forward and jabs a finger at her, turns her face away and lowers her eyes): the lips alone make a clip "
    "that stands still. Whatever moves has its cause in the sentence: a hand that holds it, or the frame edge it comes "
    "in from, on the side the story sends it from ('the stake flies in over the fence from the right edge and lands "
    "at her feet'). An object never drops, rises, rolls or bounces with nothing behind it - the owner found a stake "
    "that jumped up off the bricks by itself frightening (Tập 4 scene 1). A thing lying on the ground that the moment "
    "is about (a stake, a basket set down) stays exactly where it lies: the sentence says it lies still and the "
    "movement is someone else's (the clip model makes a moving ground object vanish or reshape: Tập 4 scenes 1, 18, "
    "83). Frame a clip with a closed background where you can (a wall, a hedge, the house front behind the people): "
    "over an open gate, a yard or a field the clip model walks strangers in (Tập 4 scenes 22, 46, 83), so there the "
    "sentence names who is in the picture and that the rest of the place stays empty and still.\n"
    "`still`: true only for a scene with no spoken line where NOTHING has to happen for the story - smoke or steam "
    "rising, mist drifting, a lamp flickering, leaves stirring, people standing still, a place or an object seen - so "
    "one picture tells it (owner, Tập 5: 28 of 109 narrated scenes). Any scene where someone does something (lifts, "
    "turns, walks, laughs, shouts, lights, hands over, a face changing in the beat) is false: it stays a clip.\n"
    "CROWDS: the clip model keeps at most TWO named people true to their pictures in one clip; anyone more is "
    "painted in from words and drifts from clip to clip (owner, Tập 5: 46 of 107 clips had 3-8 people). So write few "
    "scenes with many named people, and when a scene has them, shoot it so at most two are seen clearly: the one "
    "speaking and the one listening, `close`, `medium` or `over`; the others only at the frame's edge, from behind, "
    "cut by the frame, or out of the picture and heard. Show the whole group at most once a place - one `wide` or "
    "`establishing` scene from far enough that faces are small - and let another person's reaction be a scene of its "
    "own, cut to from another angle, never a third face squeezed into the speaker's frame.\n"
    "`shot`: the framing of this scene (one of: " + ", ".join(SHOTS) + "), chosen by the conversation cutting below; "
    "when it differs from the scene's current framing, rewrite that scene's picture description in `fixes` for the new "
    "framing (otherwise the old framing stands). `camera`: the slow move used only if this clip cannot be made (the "
    "picture is shown alone then); neighbouring scenes never repeat it.\n"
    + SHOT_GRAMMAR + "\n"
    "`acting`: for each character in the picture whose face must show something (crying, furious, scared, laughing, "
    "ashamed), `who` (their name as in the scene) and `face`: English words for the expression and body language "
    "('crying, tears on her cheeks, mouth trembling, shoulders hunched'). Leave it empty for calm faces.\n"
    "`people`: the blocking of the picture as a film director draws it on a storyboard - one entry for EVERY person the "
    "picture shows, so their number is exact: `who` (the character's name exactly as in the cast list, or 'extra' for a "
    "person with no name), `x` (0 = left edge, 1 = right edge: the centre of the person), `feet` (0 = top, 1 = bottom "
    "edge: where their feet or seat touch the ground; above 1 when the frame cuts them at the waist or chest), `size` "
    "(how tall they would be standing, as a part of the frame's height: about 0.9 for a full figure filling the frame, "
    "1.4 for a waist-up close view, 0.3 for someone far away), `pose` and `facing` (front = towards the camera, back = "
    "their back to the camera, left / right = seen from the side, looking to that side of the picture). Every named "
    "character the picture's words describe is in it, by name. Two people keep their sides of the picture in every "
    "scene of the same place (rule h: over the right-hand person's shoulder, their back is at the right edge). An empty "
    "list for a picture of a place or an object with nobody, and for hands-only views.\n"
    "`things`: the objects the action is about and the big things that shape the picture (the food tray, the mat, the "
    "fence, the stake, a bed), at most 6: `what` (a few English words) and the box it fills in the frame (`x`, `y` = its "
    "top-left corner, `w`, `h`, all 0-1 of the frame). A tray in front of a sitting man lies on the ground before his "
    "knees; an object held is in the hands. The object the scene is about is always seen whole: its box never sits on "
    "a person's body unless it is held or lies in front of them, nearer to the camera (lower in the frame than their "
    "feet); an object lying on the ground by someone's feet needs their feet in the frame (`feet` at most 0.95, a "
    "full-figure or wider shot). `horizon`: where the eye level / horizon line crosses the frame (0-1 from "
    "the top), or -1 when no horizon shows (a close view, a wall behind). `restage`: true only when this scene places "
    "the people of its place anew on purpose (another day, they have moved, a new conversation), so they may take new "
    "sides; false when it runs on from how the place was last seen (rules h and k).")

# a character seen at another time of life (young, old) is drawn as a look of its own, approved once and kept
VARIANT_RULES = (
    "`variants`: a character shown at a clearly different time of life in some scenes (as a young man, as a child, "
    "grown old): `name` exactly as in the cast, `label_vi` (short Vietnamese: 'lúc trẻ', 'lúc nhỏ', 'lúc già'), `look` "
    "(45-80 words of English: their age then, the same face features, hair colour and style of that time, the clothes "
    "of that time) and the `scenes`. Write those scenes' picture descriptions in `fixes` with that look. None when "
    "every scene shows the character at the same age. Never a variant only for other clothes (dressed up for a visit, "
    "a white shirt for the market): each character keeps their ONE outfit in every scene so the viewer always knows "
    "them - only a costume the story itself turns on (a wedding dress, a soldier's uniform when he leaves) changes it.")

# what the owner found wrong in the pictures of Rơm Vàng Tập 4 (2026-12-06), for the director to correct in the scenes
SCENE_RULES = (
    "a) a person spoken to, answered or looked at in the scene is IN the picture (a line said to Thảo shows Thảo); "
    "b) a hat, tool, basket, bowl or anything held belongs to the moment: it is in the scene only when the scene needs it "
    "(nobody eats wearing a conical hat; a hat is for the sun or the road); "
    "c) people who are not named characters are told apart: each with an age, build and clothes of their own (never "
    "'four people in black'); "
    "d) customs of the place and time are kept: people eat sitting on a mat or a low bed, not standing; men and women, "
    "old and young, dress as they did there and then; "
    "e) each character in the scene keeps ONLY their own clothes and hair (one woman's headscarf never on another); "
    "f) one moment in one place: never two places side by side, never a row of people facing the camera unless the "
    "scene is a line-up; "
    "g) whoever speaks to someone in the picture looks at that person: over that person's shoulder (the listener near "
    "the camera at one side, seen from behind, the speaker beyond them turned towards them, three-quarter, the mouth "
    "seen) or both seen from the side facing each other; never the listener behind the speaker's back while the "
    "speaker faces the camera (Tập 4: Thảo spoke to Huệ looking at the audience); "
    "h) the 180-degree line: in one place, two people keep their sides of the picture in every scene there - if Thảo is "
    "on the left of Huệ in the first, she is on the left in all the next ones, the camera never crossing the line between "
    "them. Over Huệ's shoulder, Huệ's back is at the RIGHT edge and Thảo beyond her on the left, turned to the right; over "
    "Thảo's shoulder, Thảo's back is at the LEFT edge. The description's words and the `people` x say the same sides "
    "(Tập 4: Thảo and Huệ swapped sides from one line to the next); "
    "i) what the words put behind, in front of or beside a person is drawn there as the camera sees it: 'behind Thảo are "
    "sixty ducks' shows Thảo facing the camera (front or three-quarter) with the ducks beyond her, never Thảo seen from "
    "behind looking at them; "
    "j) a scene in another place shows only that place: nothing of the scene before (its people, food, objects, light) "
    "comes along unless the story brings it; "
    "k) back in a place seen before, the people and things are where they were left there, as the story left them, "
    "even after scenes elsewhere - unless the story has moved them (another day, someone got up, walked off); "
    "l) the light is the story's hour and weather and nothing else: every scene of one stretch (the same place and "
    "time) has the same light - for day scenes soft even daylight with gentle shadows, the colours clear and true; "
    "never a light chosen for mood alone (golden rim light, dark dramatic shadows, a coloured glow) that makes one "
    "scene look unlike its neighbours; the light changes only when the story's time changes (dusk comes, a lamp is "
    "lit).")


def side_breaks(scenes: list[dict], shots: dict[int, dict]) -> list[str]:
    """Where two named people swap sides of the picture between scenes of the same place (the 180-degree line, rule h).
    `shots`: the director's entries by scene index, each with its `people`. Each place remembers its sides through the
    scenes elsewhere (back in the yard, the people are where they were: rule k); a shot with `restage` (the director
    places them anew on purpose: another day, they moved) starts that place's sides again."""
    out: list[str] = []
    sides: dict[str, dict[tuple[str, str], tuple[bool, int]]] = {}
    for i, sc in enumerate(scenes):
        place = sc.get("place") or ""
        shot = shots.get(i) or {}
        figs = [f for f in layout.people(shot.get("people")) if f["who"] != "extra"]
        if not place:
            continue
        if shot.get("restage") or place not in sides:
            sides[place] = {}
        side = sides[place]
        xs = {f["who"]: f["x"] for f in figs}
        for a in sorted(xs):
            for b in sorted(xs):
                if a >= b or abs(xs[a] - xs[b]) < 0.08:
                    continue
                left = xs[a] < xs[b]
                if (a, b) not in side:
                    side[(a, b)] = (left, i)
                elif side[(a, b)][0] != left:
                    first = side[(a, b)][1]
                    l_, r_ = (a, b) if side[(a, b)][0] else (b, a)
                    out.append(f"scene {i}: {r_} is on the left of {l_}, but in scene {first} {l_} was on the left of {r_}")
    return out


_PERSON = {"type": "object", "properties": {
    "who": {"type": "string"}, "x": {"type": "number"}, "feet": {"type": "number"}, "size": {"type": "number"},
    "pose": {"type": "string", "enum": ["stand", "walk", "sit", "kneel", "crouch", "lie"]},
    "facing": {"type": "string", "enum": ["front", "back", "left", "right"]}},
    "required": ["who", "x", "feet", "size", "pose", "facing"], "additionalProperties": False}
_THING = {"type": "object", "properties": {
    "what": {"type": "string"}, "x": {"type": "number"}, "y": {"type": "number"}, "w": {"type": "number"}, "h": {"type": "number"}},
    "required": ["what", "x", "y", "w", "h"], "additionalProperties": False}
REVIEW_SCHEMA = {"type": "object", "properties": {"scenes": {"type": "array", "items": {"type": "object", "properties": {
    "index": {"type": "integer"}, "problem": {"type": "string"}, "image_prompt": {"type": "string"},
    "people": {"type": "array", "items": _PERSON}, "things": {"type": "array", "items": _THING}, "restage": {"type": "string"}},
    "required": ["index", "problem", "image_prompt", "people", "things", "restage"], "additionalProperties": False}}},
    "required": ["scenes"], "additionalProperties": False}
REVIEW_PART = 30


def _compass_dir(st: dict) -> str:
    d = st["camera"]["dir"]
    return _compass({"x": 0, "y": 0, "to_x": d[0], "to_y": d[1]})


def review(ch: dict, sb: dict, log) -> int:
    """A second look at the director's whole plan before anything is drawn (the owner, 2026-12-07: a review step of
    every scene, the prompts too, since a prompt's words can make the picture wrong). Each part of REVIEW_PART scenes is
    read with the scenes before it, the narration, the description exactly as the drawing model reads it and the
    blocking; a scene found wrong comes back rewritten with its people and things. Returns how many were corrected."""
    from .threads import Pool as ThreadPoolExecutor

    from .pipeline import images, script

    scenes = sb["scenes"]
    cast_rows = "\n".join(f"- {c['name']}: {c.get('look', '')}" for c in cast.load(ch["id"])
                          if c["name"] in {x for sc in scenes for x in sc.get("cast") or []}) or "(none)"

    def row(i: int, full: bool) -> str:
        sc = scenes[i]
        who = "; ".join(f"{f['who']} {f['pose']} facing {f['facing']} x={f['x']:.2f} feet={f['feet']:.2f} size={f['size']:.2f}"
                        for f in layout.people(sc.get("layout")))
        what = "; ".join(f"{t['what']} x={t['x']:.2f} y={t['y']:.2f} w={t['w']:.2f} h={t['h']:.2f}" for t in layout.things(sc.get("things")))
        head = (f"{i}: [{sc.get('shot', '')}] {sc.get('clip') or 'still'} place={sc.get('place') or '-'} "
                f"setup={sc.get('setup') or '-'} cast={sc.get('cast') or []} speaks={sc.get('speakers') or []}"
                + (" RESTAGED" if sc.get("restage") else "")
                + (f" FLOOR-PLAN({st['time']}, {st['frame']}" + (f" on {st['on']}" if st.get("on") else "")
                   + (f" over {st['over']}" if st.get("over") else "") + f", camera looking {_compass_dir(st)} from "
                   f"({st['camera']['x']:.0f}, {st['camera']['y']:.0f}) m, angle {st.get('view')})"
                   if (st := sc.get("staged")) and st.get("camera") else ""))
        if not full:
            return f"{head} | people: {who or 'none'}" + (f" | things: {what}" if what else "")
        return (f"{head}\n  narration: {sc.get('narration', '')}\n  picture (as the drawing model reads it): "
                f"{images.positive(sc.get('image_prompt') or '')}\n  people: {who or 'none'}\n  things: {what or 'none'}"
                + (f"\n  clip: {sc['video_prompt']}" if sc.get("video_prompt") else ""))

    story = "\n".join(f"{i}: {sc.get('narration', '')[:160]}" for i, sc in enumerate(scenes))
    site = (sb.get("sets") or {}).get("site") or {}

    def part(a: int) -> list[dict]:
        b = min(len(scenes), a + REVIEW_PART) - 1
        before = "\n".join(row(i, False) for i in range(max(0, a - 12), a))
        got = script._ask(
            script._system(ch),
            "You are the film's script supervisor and art director. The director has planned every picture; nothing is "
            "drawn yet. Check scenes " f"{a} to {b} one by one and find every scene whose picture would come out wrong or "
            "illogical:\n"
            "1) the story: the picture does not show what this moment of the story is about, or shows it against the "
            "script's intent;\n"
            "2) continuity with the scenes before: who is there, their sides of the picture (the 180-degree line), clothes, "
            "objects, food, light and time of day; back in a place seen before, people and things are where they were left "
            "unless the story moved them; a scene in another place carries nothing of the one before;\n"
            "3) space: where things are in this place, what is behind or in front of whom, sizes, eye level;\n"
            "4) the words of the picture's description, which the drawing model follows literally: it draws every thing "
            "named, even after 'no', 'not' or 'without' ('no people' adds people); words that contradict the blocking "
            "(left/right, who faces whom, the number of people, standing or sitting); a person described but not in the "
            "blocking or in the blocking but not described; two moments or two places in one picture; things out of the "
            "story's time and place; a description too vague to draw;\n"
            f"5) the director's rules: {SCENE_RULES}\n"
            "A scene marked FLOOR-PLAN has its people and things COMPUTED from the place's floor plan and camera: "
            "that blocking is right and fixed (who is in view, their sides, sizes); when its words contradict it, rewrite "
            "the words to match the blocking, and give its `people` and `things` as empty lists.\n"
            "For each scene found wrong: `index`, `problem` (short English), `image_prompt` (the whole description "
            "rewritten, same style and length, every character's look words kept exactly as written, only positive words "
            "naming what is there), `people` and `things` (the whole corrected lists for that scene, same format as given; "
            "empty lists for nobody / no object boxes). Leave out the scenes that are fine; an empty list when all are.\n\n"
            "6) the staging against the story and THE MAP: the camera looks the wrong way for what the scene is about "
            "(a thing thrown over the garden fence, and the camera faces the front gate's hedge), the scene is in the "
            "wrong place, someone who must be seen is behind the camera. The words cannot fix that: give `restage`, "
            "the change the director must make, in one plain English sentence ('look west toward the bamboo fence to "
            "the back garden, Thảo in front of it'); '' when the staging is right.\n"
            + (f"THE MAP of the places: {site['about']}\n" + "\n".join(w for p in (sb.get("sets") or {}).get("plans") or {}
                                                                    if (w := site_words(site, p))) + "\n\n" if site.get("about") else "")
            + f"The cast:\n{cast_rows}\n\nThe whole story (narration by scene):\n{story}\n\n"
            f"How the scenes just before are staged:\n{before or '(the first scenes)'}\n\n"
            "The scenes to check:\n" + "\n".join(row(i, True) for i in range(a, b + 1)),
            REVIEW_SCHEMA, max_tokens=50000, role="director")
        return [x for x in got.get("scenes") or [] if a <= int(x.get("index", -1)) <= b]

    log(f"Review lại kế hoạch của đạo diễn: {len(scenes)} cảnh, từng phần {REVIEW_PART} cảnh (cả lời dẫn ảnh).")
    with ThreadPoolExecutor(4) as ex:
        found = [x for got in ex.map(part, range(0, len(scenes), REVIEW_PART)) for x in got]
    fixed = 0
    for x in found:
        i = int(x["index"])
        sc = scenes[i]
        if len(str(x.get("image_prompt") or "")) > 40:
            sc["image_prompt"] = " ".join(str(x["image_prompt"]).split())
        figs, objs = layout.people(x.get("people")), layout.things(x.get("things"))
        if sc.get("staged"):   # computed from the floor plan: only the words are corrected
            figs, objs = [], []
        if figs:
            sc["layout"] = figs
        elif not sc.get("cast") and not sc.get("staged"):   # (an empty list for a scene with its cast is a words-only fix)
            sc.pop("layout", None)
        if objs:
            sc["things"] = objs
        sc.setdefault("review_notes", []).append(str(x.get("problem") or "")[:300])
        if str(x.get("restage") or "").strip() and sc.get("staged"):   # for the director (stage(..., notes))
            sc["restage_note"] = " ".join(str(x["restage"]).split())[:400]
        fixed += 1
    breaks = side_breaks([{**sc, "place": "" if sc.get("staged") else sc.get("place")} for sc in scenes],
                         {i: {"people": sc.get("layout"), "restage": sc.get("restage")} for i, sc in enumerate(scenes)})
    log(f"Review sửa {fixed} cảnh" + (f"; còn đổi bên khung hình: {'; '.join(breaks[:4])}" if breaks else "; không còn ai đổi bên khung hình") + ".")
    return fixed


# --- the floor plan: one space per place, the blocking computed from it (floorplan.py) -----------------------------
_LANDMARK = {"type": "object", "properties": {
    "what": {"type": "string"}, "x": {"type": "number"}, "y": {"type": "number"}, "w": {"type": "number"}, "d": {"type": "number"},
    "h": {"type": "number"}, "z": {"type": "number"}}, "required": ["what", "x", "y", "w", "d", "h", "z"], "additionalProperties": False}
# a plan's landmark says itself whether people stand on one side or the other of it (a counter, a fence), a spot
# whether it is the keeper's (behind the counter), and the plan what a picture of the place must never show: the
# clip prompts and checks read these, never a word list fitted to one place (Tập 5's tea stall, 2026-12-12)
_PLAN_LANDMARK = {"type": "object", "properties": {
    **_LANDMARK["properties"], "divides": {"type": "boolean"}, "prop": {"type": "boolean"}},
    "required": [*_LANDMARK["required"], "divides", "prop"], "additionalProperties": False}
PLANS_SCHEMA = {"type": "object", "properties": {"plans": {"type": "array", "items": {"type": "object", "properties": {
    "place": {"type": "string"}, "size": {"type": "number"}, "indoor": {"type": "boolean"},
    "landmarks": {"type": "array", "items": _PLAN_LANDMARK},
    "spots": {"type": "array", "items": {"type": "object", "properties": {
        "id": {"type": "string"}, "x": {"type": "number"}, "y": {"type": "number"},
        "pose": {"type": "string", "enum": ["stand", "sit"]}, "about": {"type": "string"}, "keeper": {"type": "boolean"}},
        "required": ["id", "x", "y", "pose", "about", "keeper"], "additionalProperties": False}},
    "never": {"type": "string"},
    "cams": {"type": "array", "items": {"type": "object", "properties": {
        "angle": {"type": "string"}, "view": {"type": "string"}, "x": {"type": "number"}, "y": {"type": "number"},
        "to_x": {"type": "number"}, "to_y": {"type": "number"}},
        "required": ["angle", "view", "x", "y", "to_x", "to_y"], "additionalProperties": False}}},
    "required": ["place", "size", "indoor", "landmarks", "spots", "cams", "never"], "additionalProperties": False}}},
    "required": ["plans"], "additionalProperties": False}
_MOVE = {"type": "object", "properties": {
    "who": {"type": "string"}, "spot": {"type": "string"}, "x": {"type": "number"}, "y": {"type": "number"},
    "pose": {"type": "string", "enum": list(floorplan.POSES)}, "faces": {"type": "string"}, "on": {"type": "string"}},
    "required": ["who", "spot", "x", "y", "pose", "faces", "on"], "additionalProperties": False}
STAGE_SCHEMA = {"type": "object", "properties": {"scenes": {"type": "array", "items": {"type": "object", "properties": {
    "index": {"type": "integer"}, "angle": {"type": "string"}, "time": {"type": "string"}, "restage": {"type": "boolean"},
    "frame": {"type": "string", "enum": [*floorplan.FRAMES, "none"]}, "on": {"type": "string"}, "over": {"type": "string"},
    "moves": {"type": "array", "items": _MOVE}, "leaves": {"type": "array", "items": {"type": "string"}},
    "put": {"type": "array", "items": _LANDMARK}, "take": {"type": "array", "items": {"type": "string"}}},
    "required": ["index", "angle", "time", "restage", "frame", "on", "over", "moves", "leaves", "put", "take"],
    "additionalProperties": False}},
    "extras": {"type": "array", "items": {"type": "object", "properties": {"who": {"type": "string"}, "look": {"type": "string"}},
                                          "required": ["who", "look"], "additionalProperties": False}}},
    "required": ["scenes", "extras"], "additionalProperties": False}
STAGE_PART = 30
PLAN_RULES = (
    "Metres on the ground: x to the EAST, y to the NORTH, the place inside 0..size on both. A yard is about 15-25 m, a "
    "room 4-6 m. `landmarks`: everything fixed that a picture of the place shows and that must stay where it is from "
    "shot to shot - buildings and their doors, verandas, the haystacks, the gate, fences and hedges, the well, beds "
    "and daybeds, a kitchen hearth, and the chairs, stools and benches at every table, desk or bar where someone "
    "of the story sits (each its own landmark, `h` about 0.45, a bar stool 0.75): `what` (a few English words, the same name every time), the centre `x`, `y`, the "
    "footprint `w` (east-west) and `d` (north-south) and the height `h`, all in metres, and `z` how high above the floor "
    "it begins (0 for what stands on the ground; a wall shelf about 1.4, a window opening about 1.0, a hanging lamp "
    "about 1.8). Long fences or walls are long "
    "thin boxes. A veranda's pillars hold up its roof: give that roof as its own landmark ('veranda roof', its `z` "
    "the pillars' height) reaching back to the house. Bamboo grows as separate clumps 2-3 m across in gardens and "
    "behind houses, standing 2 m or more back from any wall, fence or house - never a bamboo hedge running along a "
    "wall or lining a lane like a wall. `cams`: the place's camera angles, one for each angle id given (same id), each the spot where the "
    "camera stands (`x`, `y`) and the point it looks at (`to_x`, `to_y`), and `view` (what it sees, in English, as the "
    "angle describes it; correct it if the plan shows otherwise). Two angles of one place look from clearly different "
    "spots and directions (the reverse angle sees the other side: the gate instead of the house). `indoor`: true for a "
    "room. `spots`: the named places where people of the story stand or sit there - 6 to 14, each `id` (short English: "
    "'mat_north', 'veranda_edge', 'pen_gate'), `x`, `y`, `pose` (stand or sit) and `about` (a few words: 'on the mat, "
    "north side of the tray'). Seats around a meal tray 0.8-1.2 m apart; people who talk stand 1-2.5 m apart. A spot "
    "is never inside a building, a wall or a hedge. `divides`: true for a landmark people stand on one side or the "
    "other of and do not cross in a scene (a shop counter, a low wall, a fence between two yards), false for "
    "everything else (a bench, a bed, a table people sit around). `prop`: true for a small thing a person stands "
    "or sits at and handles, that a picture must show exactly where the plan puts it (a telephone, a kettle, a "
    "stool, a bicycle, a hand cart, a basket), false for the building and the big things (walls, doors, posts, "
    "trees, beds, counters). `keeper`: true for a spot of whoever keeps the "
    "place, on the far side of a dividing landmark from the visitors (the seller behind the counter), else false; "
    "a keeper spot's `about` names who keeps it when the story says so ('Mrs Lee behind the counter'). "
    "`never`: one or two sentences, in English, of what a picture of this place must never show because it is not "
    "there (an asphalt road, a river, mountains, electric lights in 1950), and what must always be seen when its "
    "side is in view (the big tree by the road); '' when nothing needs saying.")
STAGE_RULES = (
    "For every scene give how it is staged in its place's floor plan; the picture is then computed from it, so where "
    "people are is said ONCE and stays until someone moves:\n"
    "- `time`: a short English label of the moment ('day 1 noon feast', 'night of day 1', '1986 wedding'); scenes of the "
    "same moment in the same place use EXACTLY the same label, so a flashback and the present keep separate stagings "
    "and coming back to the present finds everyone where they were left.\n"
    "- `restage`: true when this place at this time is set anew (the first scene of a new conversation there, another "
    "day): everyone there is then given in `moves`.\n"
    "- `moves`: each person who arrives, gets up, sits down, walks somewhere or turns to someone in this scene: "
    "`who` (the cast name exactly, or a short English label under 30 characters for an unnamed person, kept IDENTICAL "
    "across every part: 'elderly male guest'), `spot` (the id of one of the plan's spots - always use one when a spot "
    "fits; then `x`, `y` are 0), or `spot` '' and `x`, `y` in metres, `pose`, `faces` (the name of the person or "
    "landmark they look at, or north/south/east/west), `on` (for sit, kneel or lie: what exactly they sit, kneel or "
    "lie on, as this story's place and time has it - a landmark's name, 'a chair at the kitchen table', 'a bar stool "
    "at the bar', 'a straw mat', 'the bare ground' - never left to the painter; '' when standing or walking). "
    "Everyone else stays as they were. People talking stand or sit "
    "1-2.5 m apart (never along the camera's sightline where the nearer hides the farther); people at a meal sit around "
    "the tray on the mat; nobody inside a building's footprint unless the place is that room. Never put a visitor or "
    "customer on a `keeper: true` spot (or behind a `divides: true` counter/fence where only the place's keeper stands); "
    "anyone handling a `prop` (telephone, kettle, bicycle...) must stand or sit at a spot within 1.2 m of that prop.\n"
    "- `leaves`: who walks out of the place in this scene. `put` / `take`: movable things that lie there (the tray of "
    "food, the mat, the basket of eggs, the stake on the ground) as landmarks, put or taken away by the story; the "
    "same name every time. `take` may also name a fixed landmark of the plan that the story tears down or carries "
    "away (the duck pen pulled up): from that scene on it is gone from the place, and the place is drawn again in "
    "that state; `put` what is left of it (one leaning stake, stakes lying on the ground). A flashback to before it "
    "was built takes it too; it stands again by itself when the story comes back to a moment it was there; `put` it "
    "by its own name when the story builds it again.\n"
    "- Flow clip limit (at most TWO Character references per clip): frame dialogue and reaction scenes so at most ONE "
    "or TWO people are in view (`medium`, `close`, or `over_shoulder`); show three or more people only in a single "
    "`wide` establishing shot when entering a place or when everyone moves, never two crowded shots in a row. After a "
    "wide group shot, frame the speaker or listener in `medium`/`close`/`over_shoulder`, or show hands/things (`insert` "
    "with nobody else behind).\n"
    "- What the drawing gets wrong, so stage around it: a face under a third of the frame's height is smeared (come "
    "closer on whom the line is about); five or more people in one frame come out with wrong faces and strangers; a "
    "close-up of one with others beside them at a slant draws them at different sizes on the same bench (frame the "
    "one alone); a look at hands seen from a person's own eyes stands the mat or the floor up over the others (show "
    "the hands from the side, nobody behind); whoever speaks turns toward the camera or three-quarter to the listener, "
    "never with their back to the camera (in `over_shoulder`, put the camera over the LISTENER's shoulder onto the "
    "SPEAKER's face).\n"
    "- The first scene of a place at a moment (a restage, coming into a new place) is normally `wide`, so the viewer "
    "sees who is where before the closer shots - unless its line is a strong moment that needs the face.\n"
    "- `angle`: the camera angle id of the place this scene is seen from (the shot then stays on that side of the "
    "people: keep the SAME angle's side across consecutive dialogue scenes so multi-shot Flow clips keep one background "
    "and never cross the 180-degree line). `frame`: `wide` (the place and "
    "everyone there), `medium` (`on` one person, from the knees or waist up, with whoever is near them), `close` (`on` "
    "one face), `over_shoulder` (looking at `on` over the shoulder of `over`, who is near the camera, their back seen) "
    "- for a talk, over the listener's shoulder at the speaker, or medium on the speaker. `insert` for a close picture "
    "of hands or a thing IN a planned place, which keeps the place and whoever else is there in the background: `on` "
    "is the person whose hands (seen from just behind them, looking where they face - give them `faces` towards what "
    "they handle or look at) or the name of a thing or landmark (a thing must first be put down with `put`, where it "
    "lies). `none` ONLY for a picture outside every floor plan: a memory far away, a place without a plan. `on` and "
    "`over` are '' when not used.\n"
    "Who is in a picture follows from the plan: everyone in the place within the camera's view is drawn, so a person "
    "the scene's story needs in the picture must be placed where this angle and frame see them, and a person who has "
    "left must be in `leaves`.\n"
    "- Covering a talk (after how editors cut dialogue): a line that ends in a question or a cry (? !) is answered on "
    "the face of the one it is said to - the next scene, their answer or their silence, is framed on them (`medium`, "
    "`close`, or over the asker's shoulder), so the viewer sees it land; a talk of more than four lines goes back once "
    "to a shot of both (`wide` or `medium` on the two) in its middle or at its end, so the viewer remembers who is "
    "where; the listener's reaction without words is framed on the listener, never on the one who just spoke.\n"
    "- `extras`: each unnamed person who first appears in these scenes (not the ones listed as known): `who` their label "
    "exactly as in `moves`, `look` their fixed look in English - sex, age, build, face and hair, clothes and colours - "
    "clearly unlike every cast member's, so a guest is never taken for one of them. [] when none is new.")


def close_angles(plans: dict) -> list[str]:
    """Two angles of one place that would show the same picture: their cameras within 4 m of each other and looking
    within 45 degrees of the same way (the reverse angle must see the other side)."""
    import math

    out = []
    for place, plan in plans.items():
        cams = list((plan.get("cams") or {}).items())
        for k, (a, x) in enumerate(cams):
            for b, y in cams[k + 1:]:
                da = math.atan2(x["to_y"] - x["y"], x["to_x"] - x["x"])
                db = math.atan2(y["to_y"] - y["y"], y["to_x"] - y["x"])
                turn = abs((math.degrees(da - db) + 180) % 360 - 180)
                if turn < 45 and math.hypot(x["x"] - y["x"], x["y"] - y["y"]) < 4:
                    out.append(f"in {place}, angles '{a}' and '{b}' stand {math.hypot(x['x'] - y['x'], x['y'] - y['y']):.1f} m apart "
                               f"and look only {turn:.0f} degrees apart: they would draw the same picture - put the second "
                               "where it sees the other side")
    return out


def _cut(s: str, n: int) -> str:
    """At most n characters, cut at a word."""
    return s if len(s) <= n else s[:n].rsplit(" ", 1)[0].rstrip(",;") + "."


def _parse_plans(got: dict, places: list[dict]) -> dict:
    out = {}
    for x in got.get("plans") or []:
        p = next((q for q in places if q["name"] == x.get("place")), None)
        if not p:
            continue
        cams = {cast.slug(str(c.get("angle") or "")): {k: float(c[k]) for k in ("x", "y", "to_x", "to_y")} | {"view": str(c.get("view") or "")[:300]}
                for c in x.get("cams") or []}
        spots = {cast.slug(str(t.get("id") or "")): {"x": float(t["x"]), "y": float(t["y"]), "pose": t.get("pose") or "stand",
                                                     "about": str(t.get("about") or "")[:80], "keeper": bool(t.get("keeper"))}
                 for t in x.get("spots") or [] if t.get("id")}
        out[p["name"]] = {"size": float(x.get("size") or 20), "indoor": bool(x.get("indoor")),
                          "landmarks": [{**m, "what": " ".join(str(m["what"]).split())[:60], "divides": bool(m.get("divides")),
                                         "prop": bool(m.get("prop"))} for m in x.get("landmarks") or []],
                          "spots": spots, "cams": cams, "never": _cut(" ".join(str(x.get("never") or "").split()), 400)}
    return out


# --- the site map: every place of the story on one map, and how they connect -------------------------------------
# Tập 4 (the owner, 2026-12-07, "nên có map, sơ đồ nhà"): each place had a plan of its own and nothing said where the
# back garden lay from the courtyard. Scene 1's stake "flies over the fence" from the garden where Huệ drives stakes;
# the director turned the camera to the front gate's hedge, and the stake came in from the lane.
SITE_SCHEMA = {"type": "object", "properties": {
    "about": {"type": "string"},
    "places": {"type": "array", "items": {"type": "object", "properties": {
        "place": {"type": "string"}, "x": {"type": "number"}, "y": {"type": "number"}, "w": {"type": "number"},
        "d": {"type": "number"}, "inside": {"type": "string"}},
        "required": ["place", "x", "y", "w", "d", "inside"], "additionalProperties": False}},
    "links": {"type": "array", "items": {"type": "object", "properties": {
        "from": {"type": "string"}, "to": {"type": "string"}, "what": {"type": "string"},
        "side": {"type": "string", "enum": ["north", "south", "east", "west"]}, "at": {"type": "number"},
        "seen": {"type": "string"}},
        "required": ["from", "to", "what", "side", "at", "seen"], "additionalProperties": False}}},
    "required": ["about", "places", "links"], "additionalProperties": False}
SITE_RULES = (
    "Metres on the ground, x to the EAST, y to the NORTH, the same compass as every place's floor plan. `places`: every "
    "place of the story that lies near the others (a homestead's yard, house rooms, kitchen, garden, well, the lane, the "
    "river landing if it is close), each with the south-west corner (`x`, `y`) and size (`w` east-west, `d` "
    "north-south) of its ground on the map; a room is inside its building (`inside`: the place that holds it, the house "
    "or '' when none is on the map - then give the room where it lies in the house). A place far away (another village, "
    "a town) is left out. `links`: every way between two places and every border a thing or a voice crosses in the "
    "story - a gate, a door, a path along a gable, a bamboo fence between a yard and a garden - one for EACH side: `from` "
    "the place it is seen from, `to` the place beyond, `what` (a few English words: 'bamboo fence to the back garden', "
    "'plank back door', 'gap in the hedge to the lane'), `side` the edge of `from` it is on, `at` where along that edge "
    "(0 = the west or south end, 1 = the east or north end), `seen` how it looks from `from` (English, a few words). "
    "`about`: the layout in a few plain sentences, as a location manager tells a crew (what is north of what, which way "
    "the house faces, how one goes from the yard to the garden). Lay it out so that what the story says happens across "
    "places can happen: a thing thrown over a fence lands in the place on the other side of that fence, someone seen "
    "through a door is in the place beyond it.")


def site_ask(ch: dict, sb: dict, log) -> dict:
    """The director's map of all the story's nearby places: where each lies and how they connect (SITE_RULES)."""
    from .pipeline import script

    places = (sb.get("sets") or {}).get("places") or []
    if len(places) < 2:
        return {}
    scenes = sb["scenes"]
    rows = "\n".join(f"- '{p['name']}': {p.get('look', '')}" for p in places)
    story = "\n".join(f"{i}: [{sc.get('place') or '-'}] {sc.get('narration', '')[:160]}" for i, sc in enumerate(scenes))
    got = script._ask(
        script._system(ch),
        "You are the director and location manager. Before the floor plan of each place is drawn, draw the MAP of all "
        f"the story's places that lie together, so every plan and every shot agrees on where things are. {SITE_RULES}\n\n"
        f"The places:\n{rows}\n\nThe whole story (narration by scene, with the place of each):\n{story}",
        SITE_SCHEMA, max_tokens=20000, role="director")
    names = {p["name"] for p in places}
    out = {"about": " ".join(str(got.get("about") or "").split())[:1200],
           "places": {x["place"]: {k: (float(x[k]) if k != "inside" else str(x[k])) for k in ("x", "y", "w", "d", "inside")}
                      for x in got.get("places") or [] if x.get("place") in names},
           "links": [{"from": x["from"], "to": x["to"], "what": " ".join(str(x["what"]).split())[:60], "side": x["side"],
                      "at": min(1.0, max(0.0, float(x.get("at") or .5))), "seen": str(x.get("seen") or "")[:160]}
                     for x in got.get("links") or [] if x.get("from") in names]}
    log(f"Đạo diễn vẽ sơ đồ khu nhà: {len(out['places'])} địa điểm, {len(out['links'])} lối/rào nối các nơi.")
    return out


def site_words(site: dict, place: str) -> str:
    """What lies around `place` and how one gets there, for the director's plans and staging and the plan's review."""
    if not site:
        return ""
    ways = [f"on its {x['side']} side ({round(x['at'] * 100)}% along it): {x['what']} to {x['to']} ({x['seen']})"
            for x in site.get("links") or [] if x["from"] == place]
    return (f"Around '{place}': " + "; ".join(ways) + ".") if ways else ""


def site_links_in(plans: dict, site: dict) -> list[str]:
    """Each link of the map a place's plan has no landmark for, added on the edge the map puts it (a fence or a door
    the plan forgot would leave the stake's fence out of every picture). Returns what was added."""
    added = []
    for x in (site or {}).get("links") or []:
        plan = plans.get(x["from"])
        if not plan:
            continue
        s = float(plan.get("size") or 20)
        # matched by what it is (fence, gate, path), not its stuff: the courtyard's "woven-bamboo gate" is no fence
        heads = _heads(re.split(r"\b(?:to|into|toward|towards|onto)\b", x["what"].lower())[0])
        if any(heads & _heads(str(m.get("what") or "")) for m in plan.get("landmarks") or []):
            continue
        door = bool(re.search(r"\b(?:door|gate|gap|opening|path)\b", x["what"].lower()))
        length = 2.0 if door else s * .5
        along, edge = x["at"] * s, {"north": s - .3, "south": .3, "east": s - .3, "west": .3}[x["side"]]
        ns = x["side"] in ("north", "south")
        # a path or a gap lies on the ground (the river landing's "path up to the village" stood as a wall 2 m high)
        flat = bool(re.search(r"\b(?:path|gap|opening|track|steps?|paving|paved|yard|ground|bricks)\b", x["what"].lower())) \
            and not re.search(r"\b(?:door|gate|wall|fence|hedge)\b", x["what"].lower())
        plan.setdefault("landmarks", []).append({
            "what": x["what"], "x": round(along if ns else edge, 2), "y": round(edge if ns else along, 2),
            "w": length if ns else .4, "d": .4 if ns else length, "h": .05 if flat else 2.0 if door else 1.8, "z": 0})
        added.append(f"{x['from']}: {x['what']}")
    return added


def draw_site(sb: dict, out: Path) -> Path | None:
    """The map for the owner: each place's ground and its landmarks where the map puts it, the links in red."""
    from PIL import Image, ImageDraw, ImageFont

    sets_ = sb.get("sets") or {}
    site, plans = sets_.get("site") or {}, sets_.get("plans") or {}
    if not site.get("places"):
        return None
    xs = [v["x"] for v in site["places"].values()] + [v["x"] + v["w"] for v in site["places"].values()]
    ys = [v["y"] for v in site["places"].values()] + [v["y"] + v["d"] for v in site["places"].values()]
    x0, y0, span = min(xs) - 2, min(ys) - 2, max(max(xs) - min(xs), max(ys) - min(ys)) + 4
    px = 1100
    k = px / span
    img = Image.new("RGB", (px, px), (245, 240, 228))
    d = ImageDraw.Draw(img)
    try:
        font, big = ImageFont.truetype("C:/Windows/Fonts/segoeui.ttf", 12), ImageFont.truetype("C:/Windows/Fonts/segoeuib.ttf", 16)
    except OSError:
        font = big = ImageFont.load_default()
    P = lambda x, y: ((x - x0) * k, px - (y - y0) * k)   # noqa: E731
    for name, v in sorted(site["places"].items(), key=lambda kv: bool(kv[1].get("inside"))):
        a, b = P(v["x"], v["y"] + v["d"]), P(v["x"] + v["w"], v["y"])
        d.rectangle([a, b], outline=(90, 90, 90), width=2, fill=(232, 226, 210) if not v.get("inside") else (222, 214, 236))
        plan = plans.get(name) or {}
        s = float(plan.get("size") or max(v["w"], v["d"]) or 1)
        for m in plan.get("landmarks") or []:
            if floorplan.ground(m):
                continue
            mx, my = v["x"] + float(m["x"]) * v["w"] / s, v["y"] + float(m["y"]) * v["d"] / s
            mw, md = float(m.get("w") or .5) * v["w"] / s, float(m.get("d") or .5) * v["d"] / s
            d.rectangle([P(mx - mw / 2, my + md / 2), P(mx + mw / 2, my - md / 2)], fill=(200, 185, 150), outline=(120, 100, 70))
            if mw * k > 40 or md * k > 40:
                d.text(P(mx - mw / 2, my + md / 2), str(m["what"])[:26], fill=(60, 40, 20), font=font)
        d.text((a[0] + 4, a[1] + 2), name, fill=(20, 20, 120), font=big)
    for x in site.get("links") or []:
        v = site["places"].get(x["from"])
        if not v:
            continue
        ns = x["side"] in ("north", "south")
        lx = v["x"] + (x["at"] * v["w"] if ns else (v["w"] if x["side"] == "east" else 0))
        ly = v["y"] + ((v["d"] if x["side"] == "north" else 0) if ns else x["at"] * v["d"])
        c = P(lx, ly)
        d.ellipse([c[0] - 6, c[1] - 6, c[0] + 6, c[1] + 6], fill=(200, 40, 40))
        d.text((c[0] + 8, c[1] - 8), x["what"][:30], fill=(160, 20, 20), font=font)
    d.text((10, px - 20), "Bắc ↑   Đông →", fill=(0, 0, 0), font=big)
    out.parent.mkdir(parents=True, exist_ok=True)
    img.save(out)
    return out


def sketch(sb: dict, i: int, out: Path, render: Path | None = None) -> Path | None:
    """Scene i's storyboard sketch, before it is drawn (the owner, 2026-12-07: "phác thảo từng cảnh", look first, draw
    after): on the left the place seen from above with everyone there and the shot's camera in red, on the right the
    frame as the drawing will get it - the 3D blockout seen from the shot's camera when there is one (`render`,
    blockout.py), else people as figure boxes and things as blocks - the people's names on it, the scene's words under."""
    from PIL import Image, ImageDraw, ImageFont

    sc = sb["scenes"][i]
    st = sc.get("staged") or {}
    plan = ((sb.get("sets") or {}).get("plans") or {}).get(sc.get("place") or "")
    if not st or not plan:
        return None
    tmp = out.parent / "_parts"
    tmp.mkdir(parents=True, exist_ok=True)
    top = floorplan.draw(room_walls(plan), st.get("present") or [], st.get("lying") or [], {}, tmp / f"{i:03d}_top.png", st.get("camera"))
    img = Image.new("RGB", (640 + 960 + 30, 700), (255, 255, 255))
    img.paste(Image.open(top).convert("RGB").resize((640, 640)), (10, 10))
    d = ImageDraw.Draw(img)
    try:
        font = ImageFont.truetype("C:/Windows/Fonts/segoeui.ttf", 15)
    except OSError:
        font = ImageFont.load_default()
    # the frame: each thing a labelled block, each person a labelled figure box, as the drawing's boxes place them
    # (drawn on a canvas of its own: a near shoulder's box runs past the frame's edges)
    full, d = img, None
    img = Image.new("RGB", (960, 540), (236, 242, 248))
    if render and render.exists():
        img = Image.open(render).convert("RGB").resize((960, 540))
    d = ImageDraw.Draw(img)
    fx, fy, fw, fh = 0, 0, 960, 540
    if render and render.exists():
        pass
    elif sc.get("horizon") is not None:
        hy = fy + float(sc["horizon"]) * fh
        d.line([fx, hy, fx + fw, hy], fill=(150, 170, 200), width=1)
    for t in ([] if render and render.exists() else layout.things(sc.get("things"))):
        box = [fx + t["x"] * fw, fy + t["y"] * fh, fx + (t["x"] + t["w"]) * fw, fy + (t["y"] + t["h"]) * fh]
        d.rectangle(box, fill=(214, 200, 168), outline=(110, 90, 60), width=2)
        d.text((box[0] + 4, box[1] + 3), t["what"][:40], fill=(60, 40, 20), font=font)
    as_ = sc.get("cast_as") or {}
    for f in layout.people(sc.get("layout")):
        top_, half = f["feet"] - f["size"], f["size"] * .2
        box = [fx + (f["x"] - half) * fw, fy + top_ * fh, fx + (f["x"] + half) * fw, fy + f["feet"] * fh]
        d.rectangle(box, outline=(200, 40, 40), width=1 if render and render.exists() else 3)
        d.text((max(2, box[0] + 4), max(fy + 2, box[1] + 3)), f"{as_.get(f['who'], f['who'])} ({f['pose']}, {f['facing']})"[:40],
               fill=(180, 20, 20), font=font)
    (out.parent / "frame").mkdir(parents=True, exist_ok=True)
    img.save(out.parent / "frame" / out.name)   # the frame alone, the board's panel (review.js)
    full.paste(img, (660, 10))
    img = full
    d = ImageDraw.Draw(img)
    d.rectangle([660, 10, 660 + 960, 10 + 540], outline=(0, 0, 0), width=2)
    text = (f"Cảnh {i + 1} · {sc.get('place')} · máy nhìn {_compass_dir(st) if st.get('camera') else '?'} · "
            f"{st.get('frame', '')}" + (f" vào {st['on']}" if st.get("on") else "") + f"\n{sc.get('narration', '')}")
    y = 560
    for line in text.split("\n"):
        while line and y < 690:
            d.text((660, y), line[:105], fill=(20, 20, 20), font=font)
            line, y = line[105:], y + 20
    out.parent.mkdir(parents=True, exist_ok=True)
    img.save(out)
    return out


def sketches(sb: dict, folder: Path, renders: dict[int, Path] | None = None) -> int:
    """Every staged scene's sketch and the map of the places, in `folder` (projects/<vid>/sketch). Returns how many.
    `renders`: each scene's 3D blockout (blockout.scenes), shown as its frame."""
    n = 0
    renders = renders or {}
    for i in range(len(sb["scenes"])):
        try:
            n += bool(sketch(sb, i, folder / f"{i:03d}.png", renders.get(i)))
        except (OSError, KeyError, ValueError, TypeError):
            continue
    draw_site(sb, folder / "site.png")
    return n


def _plans_ask(ch: dict, sb: dict, log, site: dict | None = None) -> dict:
    """The director's floor plan of each main place: its fixed landmarks in metres and where each camera angle stands."""
    from .pipeline import script

    places = (sb.get("sets") or {}).get("places") or []
    scenes = sb["scenes"]
    rows = []
    for p in places:
        angles = "\n".join(f"    angle '{a['id']}': {a.get('view', '')} (scenes {', '.join(str(i) for i in a['scenes'][:12])})"
                           for a in p["angles"])
        said = "\n".join(f"    {i}: {scenes[i].get('narration', '')[:150]} | picture: {scenes[i].get('image_prompt', '')[:220]}"
                         for i in sorted({i for a in p["angles"] for i in a["scenes"]})[:14])
        around = site_words(site or {}, p["name"])
        rows.append(f"- place '{p['name']}': {p.get('look', '')}\n" + (f"  {around}\n" if around else "") + f"{angles}\n  some scenes there:\n{said}")
    mapped = (f"\n\nTHE MAP of the places (keep it: each link is a landmark of its plan, on the side the map puts it): "
              f"{site['about']}" if site and site.get("about") else "")
    got = script._ask(
        script._system(ch),
        "You are the director and production designer. Before the episode is shot, draw the FLOOR PLAN (seen from "
        "above) of each main place, as a film crew does for each set, so every shot there keeps the same space: the "
        f"same house behind, the haystack on the same side, the gate where it was. {PLAN_RULES}{mapped}\n\nThe places:\n"
        + "\n".join(rows), PLANS_SCHEMA, max_tokens=50000, role="director")
    out = _parse_plans(got, places)
    same = close_angles(out)
    if same:   # checked on the plan before anything is drawn (a duplicate plate costs GPU time and misleads every scene)
        log(f"Sơ đồ có {len(same)} cặp góc máy gần như trùng nhau (giữ nguyên, không vẽ lại sơ đồ).")   # no second ask (owner 2026-12-13: fix where found, no back-and-forth, tokens)
    for name, plan in out.items():   # roofs the pillars stand under, bamboo as clumps (floorplan.tidy)
        fixed = floorplan.tidy(plan)
        if fixed:
            log(f"Sơ đồ {name}: " + "; ".join(fixed) + ".")
    log(f"Đạo diễn vẽ sơ đồ mặt bằng cho {len(out)}/{len(places)} địa điểm chính (vị trí nhà, đống rơm, cổng... và chỗ đặt máy).")
    return out


def _state_rows(state: dict) -> str:
    rows = []
    for (place, t), s in state.items():
        who = "; ".join(f"{p['who']} {p['pose']} at ({p['x']:.1f}, {p['y']:.1f}) facing {p['faces']}" for p in s["people"].values())
        what = "; ".join(f"{m['what']} at ({m['x']:.1f}, {m['y']:.1f})" for m in s["things"].values())
        rows.append(f"- {place} / '{t}': {who or 'nobody'}" + (f" | lying there: {what}" if what else ""))
    return "\n".join(rows)


def _off_angles(camera: dict | None, cams: dict) -> float:
    """How many degrees a computed camera looks away from the nearest of the place's angles."""
    if not camera or not cams:
        return 0.0
    d = camera["dir"]
    return min(abs((math.degrees(math.atan2(d[1], d[0]) - math.atan2(c["to_y"] - c["y"], c["to_x"] - c["x"])) + 180) % 360 - 180) for c in cams.values())


def _compass(cam: dict) -> str:
    """Which way a camera angle looks: 'east', 'north-west'."""
    a = math.degrees(math.atan2(float(cam["to_y"]) - float(cam["y"]), float(cam["to_x"]) - float(cam["x"]))) % 360
    return ("east", "north-east", "north", "north-west", "west", "south-west", "south", "south-east")[int((a + 22.5) // 45) % 8]


COVER_OFF = 35   # degrees a shot's camera may look away from the picture of its place it is drawn on


def cam_id(cams: dict, angle) -> str:
    """The plan's own id of the angle named, '' when it has none: as written, or written another way (the director
    writes "looking_north_east" for the plan's "looking_north-east"). Tập 4 (2026-12-08): every angle with a hyphen
    was slugged into an id the plan did not have, and the scene silently took the place's first angle - scene 1's
    camera stood behind the haystack and Thảo was hidden."""
    a = str(angle or "").strip()
    if a in cams:
        return a
    s = cast.slug(a) if a else ""
    return next((k for k in cams if cast.slug(k) == s), "") if s else ""


def _cover_angle(sb: dict, place: str, cams: dict, camera: dict, plan: dict | None = None) -> str:
    """A new angle of `place` looking the way `camera` looks, from where it stands: added to the plan's cams and to the
    place's angles (its picture is drawn later, like every angle's). Returns its id."""
    d = camera["dir"]
    x, y = float(camera["x"]), float(camera["y"])
    if (plan or {}).get("indoor"):
        # a room's picture is taken from inside it: a shot's camera pulled back through the wall (the inner room looking
        # south stood at y 5.07 of a 5 m room) gave a 3D view of the wall's inside, all grey, and the model drew a house
        # outside in a field (Tập 4)
        size = float(plan.get("size") or 0) or 5.0
        x, y = min(max(x, .4), size - .4), min(max(y, .4), size - .4)
    probe = {"x": x, "y": y, "to_x": x + d[0] * 10, "to_y": y + d[1] * 10}
    way = _compass(probe)
    # an id as the director's angles are written (a slug): "looking_north-east" was read back as "looking_north_east",
    # not found, and the scene staged from the place's first angle (cam_id)
    stem = cast.slug(f"looking_{way}")
    n = 1 + sum(1 for k in cams if cast.slug(k) == stem or re.fullmatch(re.escape(stem) + r"_\d+", cast.slug(k)))   # not north_east for north
    aid = stem + (f"_{n}" if n > 1 else "")
    cams[aid] = {**{k: round(float(v), 2) for k, v in probe.items()}, "view": f"{place}, seen looking {way} from inside it"}
    for p in (sb.get("sets") or {}).get("places") or []:
        if p.get("name") == place and not any(a.get("id") == aid for a in p.get("angles") or []):
            p.setdefault("angles", []).append({"id": aid, "view": cams[aid]["view"], "view_vi": f"nhìn về hướng {way}", "scenes": []})
    return aid


FACE_MIN = 0.36   # a figure this share of the frame's height has a face of ~40 px in a 768 px picture: drawn, not smeared
CROWD_N = 3       # named people in view that make a crowded shot
CROWD_RUN = 2     # crowded shots in a row before the next is framed on one person
CLOSE_KEEP = 0.6  # in a close-up, others under this share of its person's size are left out of the frame


def _solid(lm: dict) -> bool:
    """A thing nobody stands inside: not a floor, road, veranda or opening one walks on or through."""
    h, area = float(lm.get("h") or 0), float(lm.get("w") or 0) * float(lm.get("d") or 0)
    return (h >= 0.3 and float(lm.get("z") or 0) <= 0.5 and not (h <= 0.6 and area >= 4)
            and not re.search(r"\b(open|opening|gap|door|doorway|gate|entrance|stage$|stage floor|stage platform)\b", str(lm.get("what") or ""), re.I))


def _inside(plan: dict, x: float, y: float) -> bool:
    return any(_solid(lm) and abs(x - float(lm["x"])) < float(lm.get("w") or 0) / 2 - 0.05
               and abs(y - float(lm["y"])) < float(lm.get("d") or 0) / 2 - 0.05 for lm in plan.get("landmarks") or [])


def beside(plan: dict, at: tuple[float, float], k: int) -> tuple[float, float]:
    """Where the k-th extra person given an already-taken spot stands: 0.6 m off it, on the same side of any counter,
    never inside a thing. Tập 5 scenes 56-96: the villager nudged 0.6 m east of the telephone spot stood inside the
    counter, and every clip there was told so."""
    from .flow_pack import _axes, dividers
    def side(x: float, y: float) -> tuple[int, ...]:
        out = []
        for lm in dividers(plan):
            across, _, c0, _, _, _ = _axes(lm)
            out.append(1 if {"x": x, "y": y}[across] > c0 else -1)
        return tuple(out)
    d = 0.6 * k
    for dx, dy in ((d, 0), (-d, 0), (0, d), (0, -d), (d, d), (-d, d), (d, -d), (-d, -d)):
        x, y = at[0] + dx, at[1] + dy
        if not _inside(plan, x, y) and side(x, y) == side(*at):
            return (round(x, 2), round(y, 2))
    return (at[0] + d, at[1])


def one_body(people: dict[str, dict], who: str) -> str:
    """One person on the floor however many outfits the story gives them (Tập 5 scenes 56-96 had "Cường" and
    "Cường (áo trắng)" both standing at the stall, two Cuongs in every check). The name to move: the outfit name wins
    whichever comes last - a plain "Cường" moved after "Cường (áo trắng)" is still him in the white shirt (a re-stage
    once left scene 64 with a plain Cuong on the stool and the white shirt gone)."""
    base = who.split(" (")[0].strip()
    same = [w for w in people if w != who and w.split(" (")[0].strip() == base]
    keep = who if "(" in who or not any("(" in w for w in same) else next(w for w in same if "(" in w)
    for w in same + [who]:
        if w != keep and w in people:
            people.pop(w)
    return keep


def wanted_here(who: str, here: dict) -> bool:
    """Whether a wanted person stands here under any of their names (outfits)."""
    base = who.split(" (")[0].strip()
    return who in here or any(w.split(" (")[0].strip() == base for w in here)


def free_spots(plan: dict, who: str, taken: list[tuple[float, float]]) -> dict[str, dict]:
    """The plan's spots nobody stands at, without another person's own place: a keeper spot (`keeper: true` or
    described as "behind" something like "Bà Tư behind the counter") is only for whom its `about` names."""
    from .dreamina_pack import _ascii, _fold_ascii
    base = who.split(" (")[0].strip()
    forms = {f for f in (base.lower(), _ascii(base).lower()) if f}

    def _named_for_who(about: str) -> bool:
        if not forms or not about:
            return False
        raw, asc = about.lower(), _fold_ascii(about).lower()
        return any(re.search(rf"(?<!\w){re.escape(f)}(?!\w)", raw)
                   or re.search(rf"(?<!\w){re.escape(f)}(?!\w)", asc) for f in forms)

    all_spots = [s for s in (plan.get("spots") or {}).values() if isinstance(s, dict)]
    flagged = any("keeper" in s for s in all_spots)
    out = {}
    for k, s in (plan.get("spots") or {}).items():
        if not all(abs(s["x"] - a) > .3 or abs(s["y"] - b) > .3 for a, b in taken):
            continue
        about = str(s.get("about") or "")
        is_keeper = bool(s.get("keeper")) if flagged else bool(re.search(r"\bbehind\b", about, re.I))
        if is_keeper and not _named_for_who(about):
            continue
        out[k] = s
    return out


def _apply_stage(sb: dict, plans: dict, staged: dict[int, dict], aspect: float, log=None) -> list[str]:
    """Run the staging through the scenes in order, keeping who is where in each place and moment, and compute each
    staged scene's blocking (layout, things, horizon). Returns what was impossible or missing."""
    scenes = sb["scenes"]
    state: dict[tuple[str, str], dict] = {}
    torn: dict[str, set[str]] = {}   # landmarks the story has torn down, per place, from that scene on
    # ...taken in which moment: a moment's first scene. Tập 4: the 1986 wedding (a flashback, before the duck pen was
    # built) took the pen away at scene 35, and every garden scene after it - the pen standing, full of ducks, until
    # it is pulled up at 131 - was staged without it. Coming back to a moment seen before that one ends the flashback
    # and stands its takes up again.
    torn_at: dict[tuple[str, str], int] = {}
    first_seen: dict[str, int] = {}
    framed_keys: set[tuple[str, str]] = set()   # (place, moment) already shown once (rule f keeps the first one wide)
    from . import rig

    tall = {rig._base(c["name"]): rig.body(c)[1] for c in sb.get("cast") or [] if isinstance(c, dict) and c.get("name")}
    framed_keys_last: dict[str, tuple[str, str]] = {}   # the (place, moment) of the shot before
    crowd_run = {"n": 0}   # crowded shots in a row so far
    issues: list[str] = []
    for i, sc in enumerate(scenes):
        x = staged.get(i)
        place = sc.get("place") or ""
        if not x or place not in plans or x.get("frame") == "none":
            sc.pop("staged", None)
            continue
        plan = plans[place]
        if sb.get("cutout"):   # the cut-out way: every shot from where the place's plate was drawn (floorplan._locked)
            plan = {**plan, "locked": True}
        moment = str(x.get("time") or "").strip() or "-"
        here_ = first_seen.setdefault(moment, i)
        for p_, w in [k for k, at in torn_at.items() if here_ < at]:   # back in the present, in any place
            torn.get(p_, set()).discard(w)
            torn_at.pop((p_, w), None)
        key_ = (place, moment)
        if x.get("restage") or key_ not in state:
            state[key_] = {"people": {}, "things": {}}
        s = state[key_]
        for m in x.get("moves") or []:
            who = " ".join(str(m.get("who") or "").split())[:40]
            if not who:
                continue
            spot = (plan.get("spots") or {}).get(cast.slug(str(m.get("spot") or ""))) if m.get("spot") else None
            at = (spot["x"], spot["y"]) if spot else (float(m.get("x") or 0), float(m.get("y") or 0))
            who = one_body(s["people"], who)
            if spot and cast.slug(str(m.get("spot"))) not in free_spots(plan, who, []):   # scene 39: a customer at Ba Tu's own place
                issues.append(f"scene {i}: {who} is put at '{m.get('spot')}' ({spot.get('about')}), another person's place")
                others_xy = [(q["x"], q["y"]) for w, q in s["people"].items() if w != who]
                alt_spots = list(free_spots(plan, who, others_xy).values())
                if alt_spots:
                    alt = min(alt_spots, key=lambda sp_: math.hypot(sp_["x"] - at[0], sp_["y"] - at[1]))
                    at = (alt["x"], alt["y"])
            taken = [q for w, q in s["people"].items() if w != who and abs(q["x"] - at[0]) < .3 and abs(q["y"] - at[1]) < .3]
            if spot and taken:   # two people given one spot: the second stands beside it
                at = beside(plan, at, len(taken))
            s["people"][who] = {"who": who, "x": at[0], "y": at[1], "pose": m.get("pose") or (spot or {}).get("pose") or "stand",
                                "faces": str(m.get("faces") or ""),
                                **({"on": str(m["on"]).strip()[:80]} if str(m.get("on") or "").strip() else {})}
        for who in x.get("leaves") or []:
            leave_base = str(who).split(" (")[0].strip()
            for k_who in [k_w for k_w in list(s["people"]) if k_w == str(who) or k_w.split(" (")[0].strip() == leave_base]:
                s["people"].pop(k_who, None)
        for t in x.get("put") or []:
            if str(t["what"]) in torn.get(place, set()):   # built again (the pen put up when the ducks came back)
                torn[place].discard(str(t["what"]))
                torn_at.pop((place, str(t["what"])), None)
                continue
            s["things"][str(t["what"])] = {**t}
        for w in x.get("take") or []:
            s["things"].pop(str(w), None)
            if any(str(m["what"]) == str(w) for m in plan.get("landmarks") or []):
                torn.setdefault(place, set()).add(str(w))
                torn_at[(place, str(w))] = here_
        if torn.get(place):   # Tập 4 152-155: the pen pulled up at 125-130 stood whole again in the afternoon
            plan = {**plan, "landmarks": [m for m in plan.get("landmarks") or [] if str(m["what"]) not in torn[place]]}
        cams = plan["cams"]
        angle = cam_id(cams, x.get("angle"))
        if angle not in cams:
            angle = next(iter(cams), "")
        if not angle:
            continue
        # each named person as tall as their look makes them (the cut-out sheet is that tall): a close-up is framed on
        # their own eyes
        people = [{**p, "height": tall[rig._base(p["who"])]} if rig._base(p["who"]) in tall else p for p in s["people"].values()]
        for msg in floorplan.check(plan, people):
            issues.append(f"scene {i}: {msg}")
        shot = {"frame": x.get("frame") or "wide", "on": x.get("on") or "", "over": x.get("over") or ""}
        shot["angle"] = angle
        if shot["frame"] == "insert" and shot["on"] in s["people"] and whole_person(sc):
            # the scene's own words paint the person whole (crouching, seen from the front): hands seen from behind them
            # gave both people drawn whole and one of them small (the owner on Tập 4 scene 4), or a second pair of hands
            # (142, 144): a medium view of them
            shot["frame"] = "medium"
            sc["shot"] = "medium"   # and the picture is drawn as one: with faces, not as hands (scene 4 again: Thảo's
            # face came out a stranger's, the scene still drawn as "hands" without anyone's portrait)
        if shot["frame"] != "insert" and (sc.get("shot") in ("hands", "object") or shot["frame"] == "close") and sc.get("shot") != shot["frame"]:
            sc["shot"] = shot["frame"]   # the picture is drawn as it is framed (a "hands" scene framed over a shoulder: with faces)
        for k in ("on", "over"):
            if k == "on" and shot["frame"] == "insert" and (shot[k] in s["things"] or any(m["what"] == shot[k] for m in plan.get("landmarks") or [])):
                continue   # a close picture of a thing lying there
            if shot[k] and shot[k] not in s["people"]:
                issues.append(f"scene {i}: `{k}` {shot[k]} is not in {place} at '{key_[1]}' (place them in `moves`)")
        if shot["frame"] == "over_shoulder" and floorplan.apart(people, shot["on"], shot["over"]) > 12:
            issues.append(f"scene {i}: {shot['on']} and {shot['over']} are {floorplan.apart(people, shot['on'], shot['over']):.0f} m apart "
                          "for an over-the-shoulder shot (people talking stand 1-2.5 m apart: move one of them, or frame it medium)")
        props = {w_[-1] for p in sc.get("props") or [] if (w_ := re.findall(r"[a-z]{3,}", str(p).lower()))}
        words = (sc.get("image_prompt") or "").lower()
        keep = props | {w for t in s["things"] for w in re.findall(r"[a-z]{4,}", t.lower()) if w in words}
        out = floorplan.frame(plan, cams[angle], shot, people, list(s["things"].values()), aspect, keep)
        seen = {f["who"] for f in out["people"]}
        # rule a: the one spoken to is in the picture - a medium or close view of the speaker that leaves out someone of
        # the scene's cast near them becomes a look over that person's shoulder
        # who the picture is meant to show: the scene's cast and the people of the director's own blocking (a line said
        # to Thảo has Thảo in it even when only the speaker is in the cast)
        want = x.get("want") or sorted({*(sc.get("cast") or []), *(f["who"] for f in layout.people(sc.get("layout")) if f["who"] != "extra")})
        gone = [w for w in want if w in s["people"] and w not in seen and w != shot["on"]]
        if shot["frame"] in ("medium", "close") and shot["on"] in s["people"] and gone:
            w = min(gone, key=lambda w: floorplan.apart(people, shot["on"], w))
            if floorplan.apart(people, shot["on"], w) <= 6:
                shot = {**shot, "frame": "over_shoulder", "over": w, "auto": "rule a", "was": shot["frame"]}
                if sc.get("shot") not in ("hands", "object"):
                    sc["shot"] = "over_shoulder"
                out = floorplan.frame(plan, cams[angle], shot, people, list(s["things"].values()), aspect, keep)
                seen = {f["who"] for f in out["people"]}
        if shot["frame"] in ("medium", "close") and any(f["who"] == shot["on"] and f["facing"] == "back" for f in out["people"]):
            # a close of the back of someone's head: from the nearest angle on their face's side (Tập 4 scene 88)
            a0 = math.atan2(cams[angle]["to_y"] - cams[angle]["y"], cams[angle]["to_x"] - cams[angle]["x"])
            ordered_cams = sorted(cams, key=lambda k: abs((math.degrees(math.atan2(cams[k]["to_y"] - cams[k]["y"], cams[k]["to_x"] - cams[k]["x"]) - a0) + 180) % 360 - 180))
            for k in ordered_cams:
                o2 = floorplan.frame(plan, cams[k], shot, people, list(s["things"].values()), aspect, keep)
                if any(f["who"] == shot["on"] and f["facing"] != "back" for f in o2["people"]):
                    angle, out = k, o2
                    shot = {**shot, "angle": k, "auto": f"face seen from {k}"}
                    seen = {f["who"] for f in out["people"]}
                    break
        if shot["frame"] == "medium" and shot["on"] in s["people"]:
            # a medium of someone in a row keeps the row whole: the one sitting beside them is not cut out of one shot
            # and back in the next (Tập 4 scenes 29-30: the third elder of the groom's side gone in the medium; 98:
            # Huệ alone with Thảo 1.8 m from her)
            row = [w for w in s["people"] if w not in seen and w != shot["on"] and floorplan.apart(people, shot["on"], w) <= 2.0]
            if row:
                them = [s["people"][w] for w in dict.fromkeys([shot["on"], *row, *(v for v in seen if v in s["people"] and floorplan.apart(people, shot["on"], v) <= 2.0)])]
                at = [sum(p["x"] for p in them) / len(them), sum(p["y"] for p in them) / len(them)]
                # seen square on, from the angle's side: taken from where the angle stands, the row ran away from the
                # camera and the near elder came out twice the size of the far one (the owner on scene 30 against 29)
                a_, b_ = max(((p, q) for p in them for q in them), key=lambda pq: math.hypot(pq[0]["x"] - pq[1]["x"], pq[0]["y"] - pq[1]["y"]))
                span = math.hypot(a_["x"] - b_["x"], a_["y"] - b_["y"]) or 1.0
                n = (-(b_["y"] - a_["y"]) / span, (b_["x"] - a_["x"]) / span)
                c_ = cams[angle]
                if (c_["x"] - at[0]) * n[0] + (c_["y"] - at[1]) * n[1] < 0:
                    n = (-n[0], -n[1])
                tries = [{"lens": lens, "place": [at[0] + n[0] * d, at[1] + n[1] * d]}
                         for lens in (46, 60) for d in [max(2.5, (span / 2 + .7) / math.tan(math.radians(lens / 2)))]]
                tries += [{"lens": lens} if lens else {} for lens in (None, 60, 72)]
                for t_ in tries:
                    o2 = floorplan.frame(plan, cams[angle], {**shot, "at": at, **t_}, people, list(s["things"].values()), aspect, keep)
                    # (never from inside the house behind them: scene 30's square-on camera stood in the house, the
                    # guard then fell back to the angle's wide view and lost the stout elder)
                    if {f["who"] for f in o2["people"]} >= {shot["on"], *row} and not floorplan.stuck(plan, o2["camera"]):
                        shot, out = {**shot, "at": at, **t_, "auto": "row kept"}, o2
                        seen = {f["who"] for f in out["people"]}
                        break
        elif shot["frame"] == "over_shoulder" and shot["on"] in s["people"] and floorplan.apart(people, shot["on"], shot["over"]) > 3.5:
            # looking across the yard at someone among others: those within 3 m of them stay in the picture (the
            # owner on Tập 4 scene 149, "thiếu người" - the meal beside the daybed cut out)
            near = {w for w in s["people"] if w not in seen and w != shot["over"] and floorplan.apart(people, shot["on"], w) <= 3.0}
            for lens in (46, 60, 72) if near else ():
                o2 = floorplan.frame(plan, cams[angle], {**shot, "lens": lens}, people, list(s["things"].values()), aspect, keep)
                if {f["who"] for f in o2["people"]} >= near | {shot["on"]}:
                    shot, out = {**shot, "lens": lens, "auto": "group kept"}, o2
                    seen = {f["who"] for f in out["people"]}
                    break
        elif shot["frame"] == "wide" and not shot["on"]:
            # a wide view shows everyone who is there (the meal's wide shot without Lâm, Tập 4 scene 12): turned to the
            # middle of them, then a wider lens
            gone = [w for w in s["people"] if w not in seen]
            if gone:
                them = list(s["people"].values())
                at = [sum(p["x"] for p in them) / len(them), sum(p["y"] for p in them) / len(them)]
                c = cams[angle]
                turn = math.degrees(math.atan2(at[1] - c["y"], at[0] - c["x"]) - math.atan2(c["to_y"] - c["y"], c["to_x"] - c["x"]))
                tries = ([{"at": at}] if abs((turn + 180) % 360 - 180) <= 40 else []) + [{"lens": 74}, {"at": at, "lens": 74}, {"at": at, "lens": 84}]
                for t_ in tries:   # (a pan, never the angle turned round: that is another angle, _autofix)
                    if t_.get("at") and abs((turn + 180) % 360 - 180) > 40:
                        continue
                    o2 = floorplan.frame(plan, cams[angle], {**shot, **t_}, people, list(s["things"].values()), aspect, keep)
                    # (never at the cost of the one the scene is about: scene 97's turn kept more of the meal and lost
                    # Huệ, who speaks)
                    must = {w for w in [*(sc.get("speakers") or []), *(sc.get("cast") or [])] if w in seen}
                    if len(o2["people"]) > len(out["people"]) and must <= {f["who"] for f in o2["people"]}:
                        shot, out = {**shot, **t_, "auto": "turned"}, o2
                    if len(out["people"]) == len(people):
                        break
                seen = {f["who"] for f in out["people"]}
            # two people alone, seen from far along the line between them: the far one a child beside the near one
            # (Tập 4 scenes 72, 79: the old woman at 0.7 of Huệ's size across the well) - taken square on to the two
            figs = {f["who"]: f["size"] for f in out["people"]}
            if len(s["people"]) == 2 and len(figs) == 2 and max(figs.values()) > 1.4 * min(figs.values()):
                a_, b_ = s["people"].values()
                span = math.hypot(a_["x"] - b_["x"], a_["y"] - b_["y"]) or 1.0
                at = [(a_["x"] + b_["x"]) / 2, (a_["y"] + b_["y"]) / 2]
                n = (-(b_["y"] - a_["y"]) / span, (b_["x"] - a_["x"]) / span)
                c_ = cams[angle]
                if (c_["x"] - at[0]) * n[0] + (c_["y"] - at[1]) * n[1] < 0:
                    n = (-n[0], -n[1])
                for lens in (60, 74, 84):
                    d = max(2.5, (span / 2 + 1.2) / math.tan(math.radians(lens / 2)))
                    t_ = {"frame": "medium", "on": a_["who"], "at": at, "lens": lens, "place": [at[0] + n[0] * d, at[1] + n[1] * d]}
                    o2 = floorplan.frame(plan, cams[angle], {**shot, **t_}, people, list(s["things"].values()), aspect, keep)
                    f2 = {f["who"]: f["size"] for f in o2["people"]}
                    if len(f2) == 2 and max(f2.values()) <= 1.3 * min(f2.values()) and not floorplan.stuck(plan, o2["camera"])                             and _off_angles(o2["camera"], cams) <= (55 if plan.get("indoor") else 85):   # (a wall some angle has drawn)
                        shot, out = {**shot, **t_, "auto": "two square on", "was": "wide"}, o2
                        seen = set(f2)
                        break
        if shot["frame"] in ("over_shoulder", "medium", "close") and floorplan.stuck(plan, out["camera"]):
            # a camera that would stand in a wall or on a bed: from the angle's place instead, on the two of them
            them = [s["people"][w] for w in (shot["on"], shot["over"]) if w in s["people"]]
            if them:
                at = [sum(p["x"] for p in them) / len(them), sum(p["y"] for p in them) / len(them)]
                for t_ in ({"frame": "wide", "at": at, "lens": 46}, {"frame": "wide", "at": at}, {"frame": "wide", "at": at, "lens": 74}):
                    o2 = floorplan.frame(plan, cams[angle], {**shot, **t_, "on": ""}, people, list(s["things"].values()), aspect, keep)
                    if {f["who"] for f in o2["people"]} >= {p["who"] for p in them}:
                        shot, out = {**shot, **t_, "on": "", "over": "", "auto": f"camera was in {floorplan.stuck(plan, out['camera'])}", "was": shot["frame"]}, o2
                        if sc.get("shot") not in ("hands", "object"):
                            sc["shot"] = "wide"
                        seen = {f["who"] for f in out["people"]}
                        break
        # rule f: a face to read. Someone who speaks in this scene, turned to the camera, as a figure under FACE_MIN of
        # the frame's height has a face of a few dozen pixels, which the models smear (Tập 4: 39, 54, 109, 147, 166,
        # rejected and kept or flagged by the owner, and no rewrite of the words helped while the shot stayed wide).
        # A scene asked to come closer on someone (x["closer"]: the owner's note, a redraw for a face) is framed so too.
        # The scene's own people count, spoken or narrated (those five were all narration); a crowd around one person the
        # scene is about counts too (147: "Ông gập sổ, dắt xe ra ngõ" with five small faces around him - the owner: leave
        # the others out). The first shot of a place and moment stays wide: it shows who is where.
        about = [w for w in dict.fromkeys([*(sc.get("speakers") or []), *(sc.get("cast") or [])]) if w in s["people"]]
        # (and the first after a cut away to another place or moment: the meal seen again after the flashback)
        first_here = key_ not in framed_keys or framed_keys_last.get("k") != key_
        framed_keys.add(key_)
        framed_keys_last["k"] = key_
        small = [f for f in out["people"] if f["who"] in about and f["facing"] != "back" and f["size"] < FACE_MIN]
        crowd = [f for f in out["people"] if f["who"] not in about and f["facing"] != "back" and f["size"] < FACE_MIN]
        if len(about) == 1 and crowd and shot["frame"] == "wide" and not small:
            small = [f for f in out["people"] if f["who"] == about[0]]
        # ... and a run of crowded shots is broken (the owner, 2026-12-08: "ảnh nhiều người mà lại dồn theo nhiều scene
        # khác nhau thì nên tránh các layout nhiều người liên tục quá nhiều cảnh liên tiếp, rất dễ gây sai" - Tập 4
        # 108-120, three or four people in nearly every shot: faces wrong, a stranger, seats changing from shot to shot):
        # from the third crowded shot in a row, the one the scene is about is framed alone
        many = len([f for f in out["people"] if f["who"] != "extra"]) >= CROWD_N
        crowd_run["n"] = crowd_run["n"] + 1 if many else 0
        if many and crowd_run["n"] > CROWD_RUN and not small and shot["frame"] != "insert":
            small = [f for f in out["people"] if f["who"] in about][:1]
        near_on = str(x.get("closer") or "") if str(x.get("closer") or "") in s["people"] else ""
        if (small and not first_here or near_on) and shot["frame"] != "insert":
            who = near_on or min(small, key=lambda f: f["size"])["who"]
            had = next((f["size"] for f in out["people"] if f["who"] == who), 0.0)
            for fr in ("medium", "close"):
                o2 = floorplan.frame(plan, cams[angle], {**shot, "frame": fr, "on": who, "over": ""}, people,
                                     list(s["things"].values()), aspect, keep)
                got_ = next((f for f in o2["people"] if f["who"] == who), None)
                if got_ and got_["size"] >= max(FACE_MIN, had * 1.3) and not floorplan.stuck(plan, o2["camera"]):
                    shot, out = {**shot, "frame": fr, "on": who, "over": "", "auto": "face to read", "was": shot["frame"]}, o2
                    seen = {f["who"] for f in out["people"]}
                    if len([f for f in out["people"] if f["who"] != "extra"]) < CROWD_N:
                        crowd_run["n"] = 0
                    break
            if shot.get("auto") == "face to read" and fr != (sc.get("shot") or "") and sc.get("shot") not in ("hands", "object"):
                sc["shot"] = shot["frame"]
        for who in sc.get("cast") or []:
            if who not in s["people"]:
                issues.append(f"scene {i}: {who} is in the scene's cast but not placed in {place} at '{key_[1]}'")
            elif who not in seen and shot["frame"] != "insert" and (shot["frame"] == "wide" or who in (shot["on"], *(sc.get("speakers") or []))):
                issues.append(f"scene {i}: {who} is out of the camera's view ({angle}, {shot['frame']})")
        if shot["frame"] != "insert":
            # someone of the scene standing right behind a nearer person, as this camera sees them: the drawing cannot
            # show them there and moves them (Tập 5 trial scene 2: Bà Sửu behind Cường, drawn at the counter 4 times)
            # (any of the story's characters in view, not only the scene's cast: Bà Sửu waiting in the queue was not in
            # scene 2's cast, and was drawn anyway; a nameless villager hidden is no loss)
            named = {*(sc.get("cast") or []), *(sc.get("speakers") or []),
                     *(c.get("name") for c in sb.get("cast") or [] if isinstance(c, dict) and c.get("name"))}
            for far, near_ in floorplan.behind(out["people"], aspect, skip=(str(shot.get("over") or ""),)):
                if far in named:
                    issues.append(f"scene {i}: {far} stands right behind {near_} as the camera sees them, mostly hidden "
                                  f"({angle}, {shot['frame']}): move {far} at least 1 m to one side of {near_}, or turn the camera")
        if shot["frame"] == "insert":
            # a look at hands or a thing has nobody behind it but whose hands they are: Tập 4's inserts 100, 114, 118 and
            # 120 kept four or five people of the meal behind the tray - the mat drawn standing over them, wrong faces, a
            # stranger, two arms from nobody
            # (but the one whose hands they are looks at stays: Tập 4 22, Thảo's hands with Huệ at the gate behind)
            faces_ = str((s["people"].get(shot["on"]) or {}).get("faces") or "")
            out = {**out, "people": [f for f in out["people"] if f["who"] in (shot["on"], faces_)]}
        elif shot["frame"] == "close" and shot["on"] and not shot.get("over"):
            # a close-up is of its one person: someone beside them, seen from a slant, comes out a third of their size on
            # the same bench (Tập 4 106: Cường close, Bà Nhung and Ông Khoát beside him on the daybed - "ông Cường to quá")
            big = next((f["size"] for f in out["people"] if f["who"] == shot["on"]), 0.0)
            if big:
                out = {**out, "people": [f for f in out["people"] if f["who"] == shot["on"] or f["size"] >= CLOSE_KEEP * big]}
        if shot["frame"] in ("close", "medium") and shot["on"] and not shot.get("over"):
            # the shot's person is never hidden behind a nearer one: whoever stands between them and the camera steps
            # out of this shot, as a film crew clears the foreground for a close-up (Tập 5 demo scenes 15 and 19: Bà Sửu
            # close, a villager of the queue nearer the camera covered all but her hair bun; the director was told and
            # left it). In a medium, only someone the scene does not need (a speaker or the scene's cast stays).
            keep_ = {shot["on"], *(sc.get("speakers") or []), *([] if shot["frame"] == "close" else sc.get("cast") or [])}
            cleared = sorted({near_ for far, near_ in floorplan.behind(out["people"], aspect) if far == shot["on"] and near_ not in keep_})
            # ... nor has a stranger's head standing up out of theirs: the queue's old villager right behind Bà Sửu's
            # close-up (Tập 5 demo scenes 15 and 19, 2026-12-11) - one head on top of the other, a totem
            cleared += sorted({far for far, near_ in floorplan.behind(out["people"], aspect)
                               if near_ == shot["on"] and far not in keep_ and rig._base(far) not in tall} - set(cleared))
            if cleared:
                out = {**out, "people": [f for f in out["people"] if f["who"] not in cleared]}
                shot = {**shot, "cleared": cleared}
        # someone the scene does not need, cut by the frame's side (or, in a wide shot, by its foot: nearer than the
        # frame takes in), steps out of the shot: a stranger's half body at the edge belongs to no one in the scene
        # (Tập 5 demo scene 4, the owner: the old villager at the right edge "k ăn nhập vs cảnh... rất vô hồn")
        # (a stranger only: a named character leaving the queue between two shots is a fault of its own - Bà Sửu at
        # the edge of the same scene's wide shot was cleared with it, the next scene she laughs in the queue)
        need_ = {shot["on"], shot.get("over"), *(sc.get("speakers") or []), *(sc.get("cast") or [])}
        edge_ = sorted(f["who"] for f in out["people"] if f["who"] not in need_ and rig._base(f["who"]) not in tall
                       and floorplan.cut_by_frame(f, aspect, shot["frame"] == "wide"))
        if edge_:
            out = {**out, "people": [f for f in out["people"] if f["who"] not in edge_]}
            shot = {**shot, "cleared": sorted({*(shot.get("cleared") or []), *edge_})}
        sc["layout"] = [{k: f[k] for k in ("who", "x", "feet", "size", "pose", "facing", "seat") if k in f} for f in out["people"]]
        if shot["frame"] == "insert" and shot["on"] in s["people"]:
            # whose hands they are sits on the daybed's edge, knees bent and feet down, the book on the lap (Tập 4 scene
            # 112: Ông Khoát's legs drawn straight out along the daybed under the book)
            me = [{"who": shot["on"], "pose": s["people"][shot["on"]].get("pose")}]
            floorplan.seats(me, people, plan)
            shot = {**shot, **({"seat": me[0]["seat"]} if me[0].get("seat") else {}), "pose": me[0]["pose"] or "stand"}
        sc["things"] = [{k: t[k] for k in ("what", "x", "y", "w", "h", "front", "on") if k in t} for t in out["things"]]
        if out["horizon"] is None:
            sc.pop("horizon", None)
        else:
            sc["horizon"] = out["horizon"]
        if not sc["layout"]:
            sc.pop("layout")
        if not sc["things"]:
            sc.pop("things")
        # the place's picture is the one of the angle that looks the way this camera really looks: an over-the-shoulder
        # turned round by rule a sees the house the angle has behind it (Tập 4 scene 10 would have got the gate's view)
        if not out["camera"]:
            issues.append(f"scene {i}: the insert's `on` {shot['on']} is neither a person nor a thing in {place}")
            continue
        d = out["camera"]["dir"]
        off = lambda k: abs((math.degrees(math.atan2(d[1], d[0]) - math.atan2(cams[k]["to_y"] - cams[k]["y"], cams[k]["to_x"] - cams[k]["x"])) + 180) % 360 - 180)   # noqa: E731
        view = min(cams, key=off)
        view = view if off(angle) - off(view) > 30 else angle
        if plan.get("locked"):
            # the cut-out way: the shot stands where its angle's plate is drawn from and turns inside it; that plate,
            # warped, is the picture's background (Tập 5 trial scene 9: the plate of another angle behind the shot)
            view = angle
            for p_ in (sb.get("sets") or {}).get("places") or []:   # its plate drawn with the others (draw_places)
                if p_.get("name") == place and not any(a.get("id") == angle for a in p_.get("angles") or []):
                    way = _compass(cams[angle])
                    p_.setdefault("angles", []).append({"id": angle, "view": cams[angle].get("view") or f"{place}, seen looking {way}",
                                                        "view_vi": f"nhìn về hướng {way}", "scenes": []})
        elif off(view) > COVER_OFF and shot["frame"] != "insert":
            # no picture of the place looks this way: the background would be another side of it (Tập 4: 48 of 164
            # shots, up to 123 degrees off - two people at the kitchen door, then by the water tank in the same
            # moment). The shot's own camera becomes a new angle of the place; its picture is drawn with the others
            view = _cover_angle(sb, place, cams, out["camera"], plan)
        # (a room's wall is a different wall; an open yard seen 60 degrees round still shows the yard; a place of one angle
        # cannot be helped by moving people)
        if shot["frame"] in ("over_shoulder", "medium", "close") and len(cams) > 1 and off(view) > (55 if plan.get("indoor") else 85):
            # no picture of the place looks that way: its background is made up and the place changes from the wide
            # shot (Tập 4 scenes 85-86: Thảo and Lâm stood north-south in a kitchen seen only east and west)
            dirs = ", ".join(f"{k} looks {_compass(cams[k])}" for k in cams)
            issues.append(f"scene {i}: the camera on {shot['on']} looks {off(view):.0f} degrees away from every angle of {place} "
                          f"({dirs}): place the two who talk along the line an angle looks, one nearer its camera")
        sc["setup"] = f"{place}|{view}"
        sc["staged"] = {"angle": angle, "view": view, "time": key_[1], **shot, "camera": out["camera"], "want": want,
                        "present": [dict(p) for p in people], "lying": list(s["things"].values()),
                        **({"torn": sorted(torn[place])} if torn.get(place) else {})}
    for p in (sb.get("sets") or {}).get("places") or []:   # the angles' scenes follow the staging (the plates' captions)
        for a in p["angles"]:
            a["scenes"] = sorted({*[i for i in a["scenes"] if not scenes[i].get("staged")],
                                  *[i for i, sc in enumerate(scenes) if sc.get("staged") and sc.get("setup") == f"{p['name']}|{a['id']}"]})
    return issues


STAGED_KEYS = ("staged", "layout", "things", "horizon", "setup", "shot")


def risks(sb: dict, i: int) -> list[str]:
    """What in scene i's staging is known to come out wrong in the drawing (Tập 4's redraws, 2026-12-08), in a few
    words for the owner's storyboard review (the owner: "đạo diễn nên né các pattern mà ảnh gen dễ lỗi"). The staging
    already steers around most (rule f, the crowd run, inserts and close-ups of one); what is left is shown."""
    scenes = sb.get("scenes") or []
    sc = scenes[i]
    st = sc.get("staged") or {}
    if not st:
        return []
    def named(s_):
        return [f for f in s_.get("layout") or [] if isinstance(f, dict) and f.get("who") and f["who"] != "extra"]
    ppl, frame, out = named(sc), st.get("frame") or "", []
    about = set(sc.get("speakers") or []) | set(sc.get("cast") or [])
    if len(ppl) >= 5:
        out.append(f"{len(ppl)} người trong khung: dễ sai mặt, thêm người lạ")
    small = [f["who"] for f in ppl if f["who"] in about and f.get("facing") != "back" and float(f.get("size") or 0) < FACE_MIN]
    if small and frame != "insert":
        out.append("mặt nhỏ, dễ méo: " + ", ".join(small[:4]))
    run = 0
    for s_ in reversed(scenes[:i + 1]):
        if len(named(s_)) < CROWD_N:
            break
        run += 1
    if run > CROWD_RUN:
        out.append(f"cảnh đông người thứ {run} liền nhau: dễ lệch chỗ ngồi giữa các cảnh")
    looks_at = next((str(x.get("faces") or "") for x in st.get("present") or [] if x.get("who") == st.get("on")), "")
    if frame == "insert" and any(f["who"] not in (st.get("on"), looks_at) for f in ppl):
        out.append("cảnh cận tay mà vẫn có người phía sau")
    sizes = [(f["who"], float(f.get("size") or 0)) for f in ppl if f.get("facing") != "back"]
    if frame not in ("over_shoulder", "insert", "wide") and len(sizes) >= 2:
        hi, lo = max(sizes, key=lambda x: x[1]), min(sizes, key=lambda x: x[1])
        if lo[1] > .25 and hi[1] > 2.2 * lo[1]:
            out.append(f"{hi[0]} to gấp {hi[1] / lo[1]:.0f} lần {lo[0]} trong cùng khung")
    back = [w for w in sc.get("speakers") or [] if any(f["who"] == w and f.get("facing") == "back" for f in ppl)
            and not (frame == "over_shoulder" and st.get("over") == w)]
    if back:
        out.append("người nói quay lưng: " + ", ".join(back))
    seen = {f["who"] for f in ppl}
    gone = [w for w in sc.get("cast") or [] if w not in seen]
    if gone and frame not in ("insert",) and (sc.get("shot") or "") not in ("hands", "object"):
        out.append("không thấy trong khung: " + ", ".join(gone[:4]))
    extras = sum(1 for f in sc.get("layout") or [] if isinstance(f, dict) and f.get("who") == "extra")
    if extras >= 3:
        out.append(f"{extras} người qua đường: dễ thành nhân vật lạ")
    other = elsewhere(sb, sc)
    if other:
        out.append(f"lời tả ở {other} nhưng cảnh đặt ở {sc.get('place') or '?'}")
    return out


def elsewhere(sb: dict, sc: dict) -> str:
    """Another of the story's places that the scene's own words open in, when the scene is set somewhere else: Tập 4's
    scene 90 said "Inside a dim smoke-blackened thatched kitchen hut" but was set in the courtyard, and was drawn there
    with the whole family around (the owner, 2026-12-08). '' when the words fit the place."""
    first = re.split(r"(?<=[.!?])\s+", words(sc).strip(), maxsplit=1)[0].lower()
    core = lambda n: re.sub(r"^(?:the|a|an)\s+", "", str(n or "").lower()).strip()   # noqa: E731
    here = core(sc.get("place"))
    if not first or (here and here in first):
        return ""
    return next((p["name"] for p in sb.get("places") or [] if isinstance(p, dict) and p.get("name")
                 and core(p["name"]) != here and len(core(p["name"])) > 4 and core(p["name"]) in first), "")


def come_closer(sb: dict, wants: dict[int, str], aspect: float = 16 / 9) -> list[int]:
    """Scenes staged again with the camera in on one person ({scene: cast name}): a face too small to draw, a crowd
    around the one the scene is about (the owner's notes on Tập 4 39, 54, 147). The whole staging is run on a copy -
    a person's place carries from scene to scene - and only these scenes' blockings are taken from it, the rest of the
    episode keeping theirs (its pictures are drawn). The request stays in the director's staging, for any later
    reframe. Returns the scenes that came closer."""
    raw = (sb.get("sets") or {}).get("staged_raw") or {}
    wants = {i: w for i, w in wants.items() if str(i) in raw and w}
    if not wants:
        return []
    trial = copy.deepcopy(sb)
    for i, w in wants.items():
        trial["sets"]["staged_raw"][str(i)]["closer"] = w
    reframe(trial, aspect)
    done = []
    for i, w in wants.items():
        got = trial["scenes"][i]
        if (got.get("staged") or {}).get("auto") == "face to read" and (got["staged"].get("on") == w):
            for k in STAGED_KEYS:
                if k in got:
                    sb["scenes"][i][k] = copy.deepcopy(got[k])
                else:
                    sb["scenes"][i].pop(k, None)
            raw[str(i)]["closer"] = w
            done.append(i)
    return done


def blocking_words(sc: dict, looks: dict[str, str]) -> str:
    """The scene's computed blocking as the picture check reads it: the named people left to right, each by their
    look (the checker does not know names), where in the frame and which way they face. '' when fewer than two named
    people are blocked, or the scene was not computed from a floor plan. A spec scene: its spec's people and sides
    (scenespec.py), never the old staging's boxes."""
    if sc.get("spec"):
        from . import scenespec

        return scenespec.blocking(sc["spec"], looks)
    if not sc.get("staged"):
        return ""
    as_ = sc.get("cast_as") or {}
    figs = sorted((f for f in layout.people(sc.get("layout")) if f["who"] != "extra"), key=lambda f: f["x"])
    if not figs:
        return ""
    sizes = size_words(sc, figs, as_)
    if len(figs) < 2:
        return sizes
    where = lambda x: "at the left edge" if x < .2 else "on the left" if x < .42 else "in the middle" if x < .58 else "on the right" if x < .8 else "at the right edge"   # noqa: E731
    face = {"front": "facing the viewer", "back": "seen from behind", "left": "turned to the left", "right": "turned to the right"}
    rows = []
    for f in figs:
        name = as_.get(f["who"], f["who"])
        look = " ".join(str(looks.get(name) or looks.get(f["who"]) or "").split(",")[0].split()[:14])
        rows.append(f"{name}" + (f" ({look})" if look else "") + f" {where(f['x'])}, {face[f['facing']]}")
    return "Left to right: " + "; ".join(rows) + ". " + sizes


def size_words(sc: dict, figs: list[dict], as_: dict) -> str:
    """How tall each named person stands in the frame and where the camera's eye level is, measured from the scene's 3D
    staging (the camera computed on the floor plan), for the picture check (the owner, 2026-12-09: "hay bị lỗi kích
    thước nhân vật và góc chiếu"): Tập 4 drew Bà Nhung, sitting behind Huệ, as tall as her shoulders (scene 15), and
    Cường twice the size of the two on the daybed - the check had only "on the left, facing the viewer" to go by."""
    W, H = 1000, 1000
    rows = []
    for f in figs:
        if f.get("facing") == "back" and f["size"] < .15:
            continue
        top = max(0.0, layout.box(f, W, H, 0)[1] / H)
        tall = min(1.0, f["size"] * {"sit": .62, "kneel": .74, "crouch": .6, "lie": .3}.get(f["pose"], 1.0))
        cut = " (cut by the bottom edge)" if f["feet"] > 1.0 else ""
        rows.append((as_.get(f["who"], f["who"]), top, tall, cut, f))
    out = []
    if rows:
        out.append("Sizes in the frame: " + "; ".join(f"{n} {POSE_WORDS.get(f['pose'], 'standing')}, the top of the head about "
                                                       f"{round(top * 100)}% down from the top edge, about {round(tall * 100)}% of the frame's height{cut}"
                                                       for n, top, tall, cut, f in rows) + ".")
    if len(rows) >= 2:
        big, small = max(rows, key=lambda r: r[2]), min(rows, key=lambda r: r[2])
        if small[2] > .05 and big[2] / small[2] >= 1.3:
            out.append(f"{big[0]} looks about {big[2] / small[2]:.1f} times as tall as {small[0]} here (nearer, or standing while the other sits).")
        elif small[2] > .05:
            out.append(f"{big[0]} and {small[0]} look about the same height here.")
    hz = sc.get("horizon")
    pitch = float(((sc.get("staged") or {}).get("camera") or {}).get("pitch") or 0)
    if hz is not None:
        out.append(f"The camera's eye level (the horizon) is about {round(float(hz) * 100)}% down from the top"
                   + (", the camera looking down on the place" if pitch < -.12 else ", the camera looking up" if pitch > .12 else "") + ".")
    if out:
        out.append("Reject only a clear miss: a person half again as tall or as short as this, the bigger and the smaller "
                   "swapped, or the camera seeing from a clearly different height.")
    return " ".join(out)


def staged_breaks(scenes: list[dict], staged: dict[int, dict]) -> list[str]:
    """side_breaks over the computed blockings, each place and moment ('1986 wedding') remembering its own sides: two
    angles on opposite sides of a conversation cross the 180-degree line."""
    # the line is kept from one shot to the next of the same place and moment (within 6 scenes): an opening wide shot
    # seeds the left/right order of the people there, while reverse dialogue shots only judge the active talkers so a
    # quiet bystander in the background never triggers a false break.
    out, last = [], {}
    _b = lambda w: str(w or "").split(" (")[0].strip()  # noqa: E731
    for i, sc in enumerate(scenes):
        st = sc.get("staged")
        if not st:
            continue
        k = (sc.get("place"), st["time"])
        if (staged.get(i) or {}).get("restage"):
            last.pop(k, None)
        talk = {_b(st.get("on")), _b(st.get("over")), *(_b(w) for w in (sc.get("speakers") or []))} - {""}
        figs = {_b(f["who"]): f["x"] for f in sc.get("layout") or []
                if f["size"] >= .25 and f.get("who") != "extra" and (not talk or _b(f["who"]) in talk)}
        if k in last and i - last[k][0] <= 6 and talk:
            j, prev = last[k]
            for a in sorted(figs):
                for b in sorted(figs):
                    if a < b and a in prev and b in prev and min(abs(figs[a] - figs[b]), abs(prev[a] - prev[b])) >= .08 \
                            and (figs[a] < figs[b]) != (prev[a] < prev[b]):
                        out.append(f"scene {i}: {a} and {b} swap sides from scene {j}")
        if len(figs) >= 2 and (talk or k not in last):
            last[k] = (i, {**(last[k][1] if k in last and not talk else {}), **figs})
    return out


def reframe(sb: dict, aspect: float = 16 / 9, fix: bool = False) -> tuple[int, list[str]]:
    """Each staged scene's blocking computed again from what it keeps (who was where, what lay there, what was torn
    down, the angle and the frame) - after a change of the projection, with no new staging asked. fix: what code can
    correct is corrected first (_autofix: the angle that sees who the scene must show). Returns the scenes reframed and
    the corrections."""
    plans = (sb.get("sets") or {}).get("plans") or {}
    raw = (sb.get("sets") or {}).get("staged_raw")
    if raw:   # the director's own staging, as it was given
        staged = {int(k): copy.deepcopy(v) for k, v in raw.items()}
        fixed = []
        if fix:
            staged, fixed = _autofix(sb, plans, staged, aspect)
        _apply_stage(sb, plans, staged, aspect)
        sb["sets"]["staged_raw"] = {str(i): x for i, x in staged.items()}
        return sum(1 for sc in sb["scenes"] if sc.get("staged")), fixed
    staged = {}
    for i, sc in enumerate(sb["scenes"]):
        st = sc.get("staged")
        if st and sc.get("place") in plans:
            staged[i] = {"angle": st["angle"], "time": f"{st['time']}#{i}", "restage": True, "want": st.get("want"),
                         "frame": (st.get("auto") and st.get("was")) or st["frame"],
                         "on": st.get("on") or "", "over": "" if st.get("auto") else st.get("over") or "", "moves": st["present"], "leaves": [],
                         # (the duck pen pulled down at scene 120 stays down: reframed without it, it stood whole again)
                         "put": st["lying"], "take": list(st.get("torn") or [])}
    fixed: list[str] = []
    if fix:
        staged, fixed = _autofix(sb, plans, staged, aspect)
    _apply_stage(sb, plans, staged, aspect)
    for i, x in staged.items():   # the moment's own name back (the #i only kept each scene's state its own)
        if sb["scenes"][i].get("staged"):
            sb["scenes"][i]["staged"]["time"] = x["time"].rsplit("#", 1)[0]
    return len(staged), fixed


def _autofix(sb: dict, plans: dict, staged: dict[int, dict], aspect: float) -> tuple[dict[int, dict], list[str]]:
    """What code can correct in a staging by itself, with the exact change (StoryBlender, arXiv 2604.03315: engine
    checks that return the fix converge where a model's own second look does not): someone the scene must show who was
    never placed is put at the free spot nearest the person they are with; a scene that swaps the sides of the talk,
    or misses someone it must show, takes the place's other angle when that one is right. Returns the corrected
    staging and one line per change (the hints for the director, the log)."""
    trial = copy.deepcopy(sb)
    staged = copy.deepcopy(staged)
    _apply_stage(trial, copy.deepcopy(plans), staged, aspect)
    notes: list[str] = []
    for i, sc in enumerate(trial["scenes"]):
        st = sc.get("staged")
        if not st or i not in staged:
            continue
        plan = plans[sc["place"]]
        here = {q["who"]: q for q in st["present"]}
        for w in st.get("want") or []:
            if wanted_here(w, here) or not here:
                continue
            mate = here.get(st.get("on") or "") or next((here[v] for v in st["want"] if v in here), None) or next(iter(here.values()))
            taken = [(q["x"], q["y"]) for q in here.values()]
            free = list(free_spots(plan, w, taken).items())
            near = min(free, key=lambda kt: abs(((kt[1]["x"] - mate["x"]) ** 2 + (kt[1]["y"] - mate["y"]) ** 2) ** .5 - 1.4), default=None)
            if near and ((near[1]["x"] - mate["x"]) ** 2 + (near[1]["y"] - mate["y"]) ** 2) ** .5 < 4:
                move = {"who": w, "spot": near[0], "x": 0, "y": 0, "pose": near[1]["pose"], "faces": mate["who"]}
                where = f"at spot '{near[0]}'"
            else:
                bx, by = beside(plan, (mate["x"], mate["y"]), 2)
                move = {"who": w, "spot": "", "x": bx, "y": by, "pose": "stand", "faces": mate["who"]}
                where = f"beside {mate['who']} at ({bx:.1f}, {by:.1f})"
            staged[i] = {**staged[i], "moves": [*(staged[i].get("moves") or []), move]}
            here[w] = {"who": w, "x": 0, "y": 0}
            notes.append(f"scene {i}: {w} must be in the picture but was never placed - put {where}, facing {mate['who']}")
    _apply_stage(trial, copy.deepcopy(plans), staged, aspect)

    def wrong(t: dict, k: int) -> int:   # what is wrong with scene k: sides swapped, people it must show missing
        sc = t["scenes"][k]
        st = sc.get("staged") or {}
        seen = {f["who"] for f in sc.get("layout") or []}
        here = {q["who"] for q in st.get("present") or []}
        return sum(1 for m in staged_breaks(t["scenes"], staged) if m.startswith(f"scene {k}:")) + \
            sum(1 for w in st.get("want") or [] if w in here and w not in seen)

    def turn(t: dict, k: int, d0: list[float]) -> float:   # degrees between scene k's camera and the way it looked
        d = ((t["scenes"][k].get("staged") or {}).get("camera") or {}).get("dir") or d0
        return abs((math.degrees(math.atan2(d[1], d[0]) - math.atan2(d0[1], d0[0])) + 180) % 360 - 180)

    for i in sorted(staged):
        sc = trial["scenes"][i]
        if not sc.get("staged") or not wrong(trial, i):
            continue
        # of the angles that do better, the one looking most nearly the way the shot looked: Thảo hidden behind the
        # haystack (Tập 4 scene 1) is seen from the yard looking the same way at the garden fence the stake came over,
        # not from the veranda turned round to the gate
        d0 = ((sc["staged"].get("camera") or {}).get("dir")) or [0.0, 1.0]
        best, now = None, (wrong(trial, i), 0.0)
        for aid in plans[sc["place"]]["cams"]:
            if aid == sc["staged"]["angle"]:
                continue
            alt = {**staged, i: {**staged[i], "angle": aid}}
            t2 = copy.deepcopy(sb)
            _apply_stage(t2, copy.deepcopy(plans), alt, aspect)
            got = (wrong(t2, i), turn(t2, i, d0))
            if got[0] < now[0] or (best and got < now):
                best, now = aid, got
        if best:
            notes.append(f"scene {i}: use angle '{best}' (from '{sc['staged']['angle']}' it swaps the talk's sides or misses someone it must show)")
            staged[i] = {**staged[i], "angle": best}
            _apply_stage(trial, copy.deepcopy(plans), staged, aspect)
    return staged, notes


def stage(ch: dict, sb: dict, log, aspect: float = 16 / 9, notes: dict[int, str] | None = None, keep_plans: bool = False,
          progress=None) -> int:
    """The floor plans and the staging of every scene in them: the director says where people are once, who moves and
    which angle and frame each shot uses; the blocking is computed (floorplan.frame). Returns the staged scenes.
    `notes`: the review's changes to the staging of some scenes (review's `restage`): the map and the plans made
    before are kept, every scene is staged again with those notes. keep_plans: the map and plans made before are kept
    (a staging that failed is run again without drawing the places anew). progress(dict): called after each part with
    what is staged so far; kept in sets["stage_progress"], a run stopped midway goes on from the next part (2026-12-13:
    a restart threw away an hour of Tập 6's staging and began it again)."""
    from .pipeline import script

    from . import rig

    sets = sb.get("sets") or {}
    if not sets.get("places"):
        return 0
    if rig.cutout(ch.get("config") or {}):
        sb["cutout"] = True
    else:
        sb.pop("cutout", None)
    notes = notes or {}
    resume = sets.get("stage_progress") if sets.get("plans") and not notes else None
    if (notes or keep_plans or resume) and sets.get("plans"):
        site, plans = sets.get("site") or {}, sets["plans"]
        log(f"Đạo diễn dàn lại theo {len(notes)} góp ý của review (giữ sơ đồ khu nhà và sơ đồ từng nơi)." if notes
            else f"Dàn cảnh tiếp từ chỗ đã dừng ({len(resume['staged'])} cảnh đã dàn, giữ sơ đồ)." if resume
            else "Đạo diễn dàn lại cảnh trên sơ đồ khu nhà và sơ đồ từng nơi đã có.")
    else:
        try:   # the map of the places first: every plan and every shot agrees on what lies beyond each fence and door
            site = site_ask(ch, sb, log)
        except script.ScriptError as e:
            log(f"Chưa vẽ được sơ đồ khu nhà ({str(e)[:120]}); mỗi địa điểm một sơ đồ riêng như trước.")
            site = {}
        plans = _plans_ask(ch, sb, log, site)
        if not plans:
            return 0
        added = site_links_in(plans, site)
        if added:
            log("Thêm vào sơ đồ các lối/rào mà bản đồ khu nhà có: " + "; ".join(added[:6]) + ".")
    sets["site"] = site
    for p in sets["places"]:   # a new angle the plan added gets its place in the list (its plate is drawn later)
        for aid, c in (plans.get(p["name"]) or {}).get("cams", {}).items():
            if not any(a["id"] == aid for a in p["angles"]):
                p["angles"].append({"id": aid, "view": c["view"], "view_vi": "", "scenes": []})
            else:
                a = next(a for a in p["angles"] if a["id"] == aid)
                a["view"] = c["view"] or a["view"]
    sets["plans"] = plans
    scenes = sb["scenes"]
    # a picture of hands or a thing with no place, between two scenes of one place, is in that place (Tập 4 scene 23:
    # the grain measure drawn in a basket in another village, between two courtyard scenes)
    for i, sc in enumerate(scenes):
        if not sc.get("place"):
            before = next((scenes[j].get("place") for j in range(i - 1, max(-1, i - 3), -1) if scenes[j].get("place")), "")
            after = next((scenes[j].get("place") for j in range(i + 1, min(len(scenes), i + 3)) if scenes[j].get("place")), "")
            prev = next((scenes[j] for j in range(i - 1, max(-1, i - 3), -1) if scenes[j].get("place")), {})
            # or the hands of the people of the scene just before, going on there (Tập 4 scene 165: the old woman
            # puts the measure in her daughter's hands, in her room, before the film cuts to the paddies)
            goes_on = bool(sc.get("cast")) and set(sc["cast"]) <= set(prev.get("cast") or []) | {
                p["who"] for p in (prev.get("staged") or {}).get("present") or []}
            if before and (before == after or goes_on) and before in plans:
                sc["place"] = before
            elif sc.get("cast"):
                # back from a cutaway: the last place these people were together (Tập 4 scenes 169-171, the old
                # woman and Huệ talking in her room again after three pictures of 1987-1989)
                back = next((scenes[j] for j in range(i - 1, max(-1, i - 9), -1) if scenes[j].get("place") in plans
                             and set(sc["cast"]) <= set(scenes[j].get("cast") or []) | {p["who"] for p in (scenes[j].get("staged") or {}).get("present") or []}), None)
                if back:
                    sc["place"] = back["place"]
    cast_rows = "\n".join(f"- {c['name']}: {c.get('look', '')[:160]}" for c in cast.load(ch["id"])
                          if c["name"] in {x for sc in scenes for x in sc.get("cast") or []}) or "(none)"
    story = "\n".join(f"{i}: {sc.get('narration', '')[:140]}" for i, sc in enumerate(scenes))
    plan_rows = json.dumps(plans, ensure_ascii=False)
    if site.get("about"):   # what lies beyond each fence and door: a thing thrown over the garden fence comes from there
        plan_rows += ("\n\nTHE MAP of the places (where they lie from each other): " + site["about"] + "\n"
                      + "\n".join(w for p in plans if (w := site_words(site, p))) + "\nStage each scene so what the "
                      "story says comes from another place comes from ITS side: the camera looks toward that fence, door or "
                      "path when the scene is about what comes through it.")
    staged: dict[int, dict] = {}
    # an unnamed person (a guest, a neighbour) keeps one look: drawn from a bare 'villager' each time, the stout guest
    # came and went and the thin guest was drawn as Thảo (Tập 4 scenes 9-16)
    extras: dict[str, str] = dict(sets.get("extras") or {}) if notes else {}
    # the review's notes restage only the parts they are about; every other part keeps the staging it had (Tập 6: one
    # note on scene 19 sent all 184 scenes through the director again, an hour of calls for one change)
    prior = {int(k): v for k, v in (sets.get("staged_raw") or {}).items()} if notes else {}
    redo = {i // STAGE_PART for i in notes}
    if resume:   # the parts a stopped run finished
        prior = {int(k): v for k, v in (resume.get("staged") or {}).items()}
        extras.update(resume.get("extras") or {})
    log(f"Đạo diễn dàn cảnh trên sơ đồ mặt bằng: {len(scenes)} cảnh, từng phần {STAGE_PART} cảnh nối tiếp nhau.")

    def row(i: int) -> str:
        sc = scenes[i]
        return (f"{i}: [{sc.get('shot', '')}] {sc.get('clip') or 'still'} place={sc.get('place') or '-'} cast={sc.get('cast') or []} "
                f"speaks={sc.get('speakers') or []}\n  narration: {sc.get('narration', '')}\n  picture: {sc.get('image_prompt', '')[:500]}"
                + (f"\n  THE SCRIPT SUPERVISOR'S NOTE (stage it so): {notes[i]}" if i in notes else ""))

    for a in range(0, len(scenes), STAGE_PART):
        b = min(len(scenes), a + STAGE_PART) - 1
        if prior and a // STAGE_PART not in redo and any(i in prior for i in range(a, b + 1)):
            staged.update({i: prior[i] for i in range(a, b + 1) if i in prior})
            log(f"Giữ nguyên cảnh {a + 1}-{b + 1} đã dàn.")
            continue

        def ask(note: str = "", a: int = a, b: int = b) -> list[dict]:
            done = {i: x for i, x in staged.items() if i < a}
            trial = copy.deepcopy(sb)
            _apply_stage(trial, copy.deepcopy(plans), done, aspect)
            state: dict = {}
            for i in sorted(done):
                st = trial["scenes"][i].get("staged")
                if st:
                    state[(trial["scenes"][i]["place"], st["time"])] = {"people": {p["who"]: p for p in st["present"]},
                                                                         "things": {t["what"]: t for t in st["lying"]}}
            got = script._ask(
                script._system(ch),
                note + "You are the film's director. Every main place has its floor plan (below). " + STAGE_RULES
                + f"\n\nGive one entry for EVERY scene from {a} to {b}.\n\nThe floor plans:\n{plan_rows}\n\nThe cast:\n{cast_rows}\n\n"
                f"The whole story (narration by scene):\n{story}\n\nWho is where now, by place and moment (continue from "
                f"it):\n{_state_rows(state) or '(nobody placed yet)'}\n\nThe unnamed people so far and their looks (keep the "
                "same label and look):\n" + ("\n".join(f"- {k}: {v}" for k, v in extras.items()) or "(none yet)")
                + "\n\nThe scenes to stage:\n" + "\n".join(row(i) for i in range(a, b + 1)), STAGE_SCHEMA, max_tokens=50000, role="director")
            for e in got.get("extras") or []:
                k = " ".join(str(e.get("who") or "").split())[:40]
                if k and e.get("look") and k not in extras:
                    extras[k] = " ".join(str(e["look"]).split())[:300]
            return [x for x in got.get("scenes") or [] if a <= int(x.get("index", -1)) <= b]

        def problems(got: list[dict], a: int = a, b: int = b) -> list[str]:
            trial = copy.deepcopy(sb)
            issues = _apply_stage(trial, copy.deepcopy(plans), {**{i: x for i, x in staged.items() if i < a}, **{int(x["index"]): x for x in got}}, aspect)
            inside = [m for m in issues if a <= int(m.split()[1].rstrip(":")) <= b]
            return inside + [m for m in staged_breaks(trial["scenes"], staged | {int(x["index"]): x for x in got}) if a <= int(m.split()[1].rstrip(":")) <= b]

        got = ask()
        bad = problems(got)
        # what the check finds is corrected by code at the end (_autofix), not sent back to the director (owner,
        # 2026-12-13: fix where it is found, no back-and-forth; Tập 6 asked most parts two or three times)
        if bad:
            log(f"Cảnh {a + 1}-{b + 1}: {len(bad)} chỗ chưa hợp lý trên sơ đồ, code sửa ở bước cuối.")
        staged.update({int(x["index"]): x for x in got})
        log(f"Đạo diễn dàn xong cảnh {a + 1}-{b + 1} / {len(scenes)} trên sơ đồ.")
        sets["stage_progress"] = {"staged": {str(i): x for i, x in staged.items()}, "extras": dict(extras)}
        if progress:
            progress(sets["stage_progress"])
    filled = fill_unstaged(sb, plans, staged)   # every scene of a planned place is staged
    if filled:
        log(f"Code dàn thêm {len(filled)} cảnh đạo diễn bỏ sót trong các địa điểm có sơ đồ.")
    staged, fixed = _autofix(sb, plans, staged, aspect)   # what is still wrong, corrected by code
    if fixed:
        log(f"Code tự sửa {len(fixed)} chỗ dàn cảnh: " + "; ".join(fixed[:4]) + ("..." if len(fixed) > 4 else ""))
    issues = _apply_stage(sb, plans, staged, aspect, log)
    # the director's own staging kept: a later fix of the computing is run again on it (reframe) - rebuilt from the
    # computed result instead, the code's own changes (a medium turned square on) came back as the director's choice
    sets["staged_raw"] = {str(i): x for i, x in staged.items()}
    sets["extras"] = extras
    sets.pop("stage_progress", None)
    n = sum(1 for sc in scenes if sc.get("staged"))
    breaks = staged_breaks(scenes, staged)
    log(f"Dàn cảnh trên sơ đồ: {n}/{len(scenes)} cảnh tính từ vị trí máy quay" + (f"; còn {len(issues)} chỗ: {'; '.join(issues[:3])}" if issues else "")
        + (f"; đổi bên: {len(breaks)}" if breaks else "") + ".")
    return n


# --- one truth per picture: every scene of a planned place staged, its words written from the computed blocking -------
# (Tập 4, 2026-12-07: the owner asked for the whole flow to be reviewed. All 181 briefs rebuilt: in 37 scenes the
# director's words, written before the staging, painted other people, another view or another hour than the boxes
# computed from the floor plan; 22 scenes of planned places were never staged and drawn from words alone)
def fill_unstaged(sb: dict, plans: dict, staged: dict[int, dict]) -> list[int]:
    """A scene in a planned place the director left out (or framed `none`) is staged from where everyone already is
    there: hands -> an insert on their owner, a thing -> an insert on it where it lies, a face -> a close, an empty
    view -> a wide. Its people do not move. Returns the scenes added. Left as written: a scene whose cast is not in
    the place at that moment (a memory of another time)."""
    scenes = sb["scenes"]
    trial = copy.deepcopy(sb)
    _apply_stage(trial, copy.deepcopy(plans), staged, 16 / 9)
    added = []
    for i, sc in enumerate(scenes):
        place = sc.get("place") or ""
        if place not in plans or (staged.get(i) and staged[i].get("frame") != "none"):
            continue
        j = next((j for j in [*range(i - 1, -1, -1), *range(i + 1, len(scenes))]
                  if scenes[j].get("place") == place and trial["scenes"][j].get("staged")), None)
        if j is None:
            continue
        st = trial["scenes"][j]["staged"]
        here = [p["who"] for p in st.get("present") or []]
        if any(w not in here for w in sc.get("cast") or []):
            continue
        who = next(iter(sc.get("cast") or []), "")
        names = [str(t["what"]) for t in st.get("lying") or []] + [str(m["what"]) for m in plans[place].get("landmarks") or []
                                                                     if str(m["what"]) not in (st.get("torn") or [])]
        what = ""
        for p in sc.get("props") or []:
            q = re.sub(r"^(the|a|an)\s+", "", str(p).lower()).strip()
            what = next((n for n in names if q and (q in n.lower() or n.lower() in q)), "")
            if what:
                break
        shot = sc.get("shot") or ""
        put = None
        if shot == "pov":   # through someone's eyes: nobody's place in the frame can be computed
            continue
        if shot == "hands" and who:
            frame, on = "insert", who
        elif shot in ("hands", "object") and what:
            frame, on = "insert", what
        elif shot in ("hands", "object"):
            # a thing nobody placed lies by the one who holds it; with nobody there, the scene stays as written (a
            # wide view of everyone in place of the thing would be a worse picture than its words alone)
            name = re.sub(r"^(the|a|an)\s+", "", str(next(iter(sc.get("props") or []), "")).strip(), flags=re.I)
            at = next((p for p in st.get("present") or [] if p["who"] == who), None)
            if not (name and at):
                continue
            put = {"what": name, "x": at["x"] + .3, "y": at["y"] - .3, "w": .25, "d": .25, "h": .15}
            frame, on = "insert", name
        elif shot == "close" and who:
            frame, on = "close", who
        elif who and shot not in ("wide", "establishing", "aerial"):
            frame, on = "medium", who
        else:
            frame, on = "wide", ""
        x = {"index": i, "angle": st.get("angle") or "", "time": str(st.get("time") or ""), "restage": False, "frame": frame,
             "on": on, "over": "", "moves": [], "leaves": [], "put": [], "take": [], "filled": True}
        if j > i:   # the place is first seen here: its people and things as the next scene there has them
            x["moves"] = [{"who": p["who"], "spot": "", "x": p["x"], "y": p["y"], "pose": p.get("pose") or "stand",
                           "faces": p.get("faces") or ""} for p in st.get("present") or []]
            x["put"] = [dict(t) for t in st.get("lying") or []]
        if put:
            x["put"] = [*x["put"], put]
        staged[i] = x
        added.append(i)
    return added


def blocking_key(sc: dict) -> str:
    """What the words of a staged scene were written for: its frame, who is in view and how, what was taken down."""
    st = sc.get("staged") or {}
    rows = sorted((f["who"], f.get("pose"), f.get("facing"), f.get("seat") or "", round(float(f.get("x") or 0), 1))
                  for f in layout.people(sc.get("layout")))
    return json.dumps([st.get("frame"), st.get("on"), st.get("over"), rows, sorted(st.get("torn") or [])], ensure_ascii=False)


def words(sc: dict) -> str:
    """The words the drawing model and the picture check read for this scene: a spec's compiled words (scenespec.py),
    else those written from its computed blocking (reword) while that blocking stands, else the director's own."""
    if (sc.get("spec") or {}).get("words"):
        return sc["spec"]["words"]
    if sc.get("staged") and sc.get("staged_prompt") and sc.get("staged_for") == blocking_key(sc):
        return sc["staged_prompt"]
    return sc.get("image_prompt") or ""


# --- the words are the one truth -------------------------------------------------------------------------------
# A scene's words are mended after it was blocked (the brief review, the owner's notes), but the drawing also reads the
# blocking: its figures (boxes, faces, "exactly N people"), its things and its shot. Left as they were, they put back
# what the words took out (Wattenbüll #129, 2026-12-18, 13 pictures: Hilde drawn in Merle's place (33), the sailor's
# cap the words removed (14), four people for a two-man scene (236), a stranger's face in a "hands" shot whose words
# show the whole man (111), Hilde with no face picture and another woman's clothes (174), a second Jonas standing where
# the words seat him (154)). fit_to_words makes the blocking agree with the words; the drawing calls it on every scene
# and the mends call it when they change the words.

_NEG_CLAUSE = re.compile(r"\b(?:no|not|never|without|nobody|none|neither|nor|nothing|nowhere)\b|n't\b", re.I)
_WHOLE = re.compile(r"\bseen from (?:the )?(?:waist|knees?|hips?|chest|behind|side|front)\b|\bover[- ]the[- ]shoulder (?:view|shot)\b|"
                    r"\b(?:medium|wide|full[- ]length) (?:view|shot) of\b", re.I)


def without_negatives(text: str) -> str:
    """The words without their clauses of what is NOT there: the image models sample at CFG 1 and draw what a clause
    names even after "no" (#129: "no cap, no hat" drew a cap; "no thermos flask" a thermos; "no other people" a
    second Hilde). A sentence made only of such clauses goes whole."""
    out = []
    for sent in re.split(r"(?<=[.!?])\s+", str(text or "").strip()):
        end = sent[-1] if sent and sent[-1] in ".!?" else ""
        body = sent[:-1] if end else sent
        bits = re.split(r"([,;:])\s*", body)   # each clause with the mark that ends it, kept as written
        keep = [(c.strip(), bits[k + 1] if k + 1 < len(bits) else "") for k, c in enumerate(bits[::2]) for k in [k * 2]
                if c.strip() and not _NEG_CLAUSE.search(c)]
        if keep:
            text_ = "".join(c + (m + " " if j < len(keep) - 1 else "") for j, (c, m) in enumerate((c, m or ",") for c, m in keep))
            out.append(text_ + end)
    return " ".join(out)


def _mentions(text: str, c: dict) -> bool:
    name = str(c.get("name") or "")
    first = name.split()[0] if name else ""
    return bool(name) and (name in text or (len(first) >= 3 and re.search(rf"\b{re.escape(first)}\b", text) is not None)
                           or any(len(t) >= 40 and t in text for t in ((c.get("look") or "")[:60], (c.get("face") or "")[:60])))


def named_in(cid: int, sb: dict, text: str) -> list[str]:
    """The characters the words name: by name or first name, by their look written out, or by an age only they have."""
    # a character at another time of life ("Hilde Janssen (lúc trẻ)") only by their whole name; by first name or look
    # only this episode's characters
    here = set(cast_in(sb)) if sb.get("scenes") else None
    found = [c["name"] for c in cast.load(cid) if c.get("name") and (
        c["name"] in text if "(" in c["name"] or (here is not None and c["name"] not in here) else _mentions(text, c))]
    return list(dict.fromkeys(found + described(cid, sb, text)))


def _pose_in(text: str, name: str) -> str:
    """'sit' / 'stand' when the sentence that names someone seats or stands them."""
    first = name.split()[0]
    for sent in re.split(r"(?<=[.!?])\s+", text):
        if re.search(rf"\b{re.escape(first)}\b", sent):
            if re.search(r"\b(?:sits?|sitting|seated)\b", sent):
                return "sit"
            if re.search(r"\b(?:stands?|standing)\b", sent):
                return "stand"
    return ""


_GARMENT = r"cardigan|coat|jacket|sweater|jumper|apron|overalls?|dress|shirt|blouse|vest|waistcoat|beanie|scarf|shawl"
_COLOURS = ("black|white|grey|gray|blue|navy|red|green|yellow|brown|caramel|beige|cream|orange|purple|violet|lilac|pink|"
            "burgundy|maroon|tan|khaki|olive|teal|charcoal")
_COLOUR = re.compile(rf"\b(?:{_COLOURS})\b", re.I)
_MODS = (r"(?:(?:dark|light|pale|deep|bright|warm|soft|[a-z]+-(?:blue|brown|grey|gray|red|green)|" + _COLOURS +
         r"|knitted|knit|wool|woollen|woolen|cotton|quilted|oilskin|thick|heavy|worn|old|long|short) )+")


def keep_costume(cid: int, sb: dict, text: str) -> str:
    """The clothes' colours as each character's look gives them. Words rewritten by the review or a note gave Hilde
    "a dark blue knitted cardigan" though her look says "always a warm caramel-brown knitted cardigan" (#129 scenes
    81, 119, 171, 2026-12-18). Mended sentence by sentence, in a sentence that names one character only."""
    looks = {c["name"]: str(c.get("look") or "") for c in cast.load(cid) if c.get("name")}
    out = []
    for sent in re.split(r"(?<=[.!?])\s+", text):
        who = named_in(cid, sb, sent)
        if len(who) == 1 and looks.get(who[0]):
            for m in re.finditer(rf"\b({_MODS})({_GARMENT})\b", looks[who[0]], re.I):
                garment, right = m.group(2).lower(), (m.group(1) + m.group(2)).strip()
                want = {c.lower() for c in _COLOUR.findall(right)}

                def mend(x: re.Match, right=right, want=want) -> str:
                    got = {c.lower() for c in _COLOUR.findall(x.group(1))}
                    return right if got and not got <= want else x.group(0)

                sent = re.sub(rf"\b({_MODS})({garment})\b", mend, sent, flags=re.I)
        out.append(sent)
    return " ".join(out)


def fit_to_words(cid: int, sb: dict, sc: dict) -> tuple[dict, bool]:
    """(the scene with its blocking made to agree with its words, whether its people boxes still hold). Nothing is
    changed in `sc` itself. The words are words(sc) without their negative clauses.
    - a "hands"/"object" shot whose words show the person whole (seen from the knees up, from behind) is a medium view:
      it gets the face, not only a hands picture;
    - a blocked figure neither in the cast nor named by the words leaves the blocking (Hilde in Merle's place);
    - a figure the words seat or stand gets that pose (a standing Jonas box under "Jonas sits");
    - a small thing lying in the blocking that the words do not name leaves it (the sailor's cap);
    - someone of the cast with no box of their own: the boxes do not hold (drawn from faces, scene_refs)."""
    staged_words = bool(sc.get("staged") and sc.get("staged_prompt") and sc.get("staged_for") == blocking_key(sc))
    raw = words(sc)
    text = keep_costume(cid, sb, without_negatives(raw))
    out = copy.deepcopy(sc)
    if raw != text:
        out["staged_prompt" if staged_words else "image_prompt"] = text
    st = out.get("staged") or {}
    shot = out.get("shot") or ""
    if (shot in ("hands", "object") or st.get("frame") == "insert") and _WHOLE.search(text):
        out["shot"] = "medium"
        if st.get("frame") == "insert":
            st["frame"] = "medium"
    names = named_in(cid, sb, text)
    listed = list(out.get("cast") or [])
    figs = out.get("layout") or []
    kept = []
    for f in figs:
        who = str((f or {}).get("who") or "extra")
        if who != "extra" and who not in listed and who not in names:
            continue
        if who != "extra":
            pose = _pose_in(text, who)
            if pose and isinstance(f, dict) and f.get("pose") != pose:
                f = {**f, "pose": pose}
        kept.append(f)
    if figs:
        out["layout"] = kept
    boxed = {str((f or {}).get("who")) for f in kept}
    # the boxes hold when everyone of the cast has one; with no figure at all only for a close view (hands, a thing):
    # a person shown with no box would be drawn from words alone, with no face picture (111: a stranger; 33: Merle)
    holds = all(n in boxed for n in listed) if kept else (not listed or close_only(out))
    lying = {str(t.get("what")) for t in st.get("lying") or [] if isinstance(t, dict)}
    low = text.lower()

    def said(what: str) -> bool:
        head = re.sub(r"[^a-z\s'-]", " ", what.lower()).split()
        return bool(head) and head[-1].strip("'") in low

    if out.get("things"):
        out["things"] = [t for t in out["things"] if not (isinstance(t, dict) and str(t.get("what")) in lying and not said(str(t.get("what"))))]
    if st.get("lying"):
        st["lying"] = [t for t in st["lying"] if not isinstance(t, dict) or said(str(t.get("what")))]
    if staged_words:   # the words still belong to the blocking they now agree with
        out["staged_for"] = blocking_key(out)
    return out, holds


_HANDS = re.compile(r"\b(?:hands?|fingers?|palms?|fists?|knuckles?|forearms?|thumbs?|wrists?)\b", re.I)
_SOMEONE = re.compile(r"\b\d+-year-old\b|\b(?:man|woman|men|women|boy|girl|people|crowd|villagers?|family|guests?|figures?)\b", re.I)
BLUR_BEHIND = "Behind, only a soft out-of-focus blur of the place's colours."


_FEET = re.compile(r"\b(?:foot|feet|toes?|heels?|ankles?|sandals?|barefoot|soles?)\b", re.I)


def parts_of(cid: int, sc: dict) -> list[tuple[str, str]]:
    """The hands or feet a close view shows, and whose: [(character, part)]. The one the shot is on, else the scene's
    first character with a picture."""
    if not close_only(sc):
        return []
    as_ = sc.get("cast_as") or {}
    names = [x for x in [(sc.get("staged") or {}).get("on") or "", *(sc.get("cast") or [])] if x and x != "extra"]
    owner = next((as_.get(x, x) for x in names if cast.find(cid, as_.get(x, x))), None)
    if not owner:
        return []
    w = words(sc)
    return [(owner, part) for part, rx in (("hands", _HANDS), ("feet", _FEET)) if rx.search(w)]


def parts_needed(cid: int, sb: dict) -> dict[str, list[str]]:
    """{character: [hands, feet]} the episode's close views need."""
    out: dict[str, list[str]] = {}
    for sc in sb.get("scenes") or []:
        for name, part in parts_of(cid, sc):
            if part not in out.setdefault(name, []):
                out[name].append(part)
    return out


def part_refs(cid: int, sc: dict) -> list[tuple[str, Path]]:
    """The close view's own hands or feet pictures, labelled for the drawing."""
    out = []
    for name, part in parts_of(cid, sc):
        f = pic(cid, name, part)
        if f.exists():
            out.append((f"{name}'s {part} - the very same skin, age, build and nails"
                        + (", and the cuffs of the same sleeves at the wrists" if part == "hands" else ", the same trouser hems and footwear")
                        + f": the {part} in this picture are these {part}", f))
    return out


def close_only(sc: dict) -> bool:
    """A view of hands or a thing up close (an insert): what it is about fills the frame, nobody else is in it."""
    return (sc.get("shot") or "") in ("hands", "object") or (sc.get("staged") or {}).get("frame") == "insert"


def hands_words(sc: dict) -> bool:
    """The picture's words show hands: only then the owner's-eye hands view and a box of hands (Tập 4 scene 39, a foot
    stepping onto a boat, got two hands from the bottom edge three times)."""
    return bool(_HANDS.search(words(sc)))


def only_what_is_close(text: str, names: list[str] | None = None) -> str:
    """An insert's words without the people around: the director wrote the whole New Year meal behind a hand on a basket
    (Tập 4 scenes 100, 103, 114, 118, 120: the owner, "toàn nhân vật lạ, nên tập trung vào đôi tay và thúng"), and every
    one of them was drawn, faces and all, looking at the camera. A sentence about the hands' owner (it names the hands)
    stays; one about anyone else goes, and the background is said to be a soft blur."""
    named = re.compile(r"(?<![\w])(?:" + "|".join(re.escape(n) for n in names) + r")(?![\w])") if names else None
    parts = re.split(r"(?<=[.!?])\s+", str(text or "").strip())
    keep = [p for p in parts if _HANDS.search(p) or not (_SOMEONE.search(p) or (named and named.search(p)))]
    if len(keep) == len(parts):
        return str(text or "")
    return " ".join(keep + [BLUR_BEHIND]).strip()


def without_torn(text: str, gone: list[str] | tuple[str, ...]) -> str:
    """A place's words without what the story has pulled down by this scene: the back garden's look still said "a duck
    pen ... in the middle, full of rice-straw nests" after the pen was dismantled, and Tập 4's scenes 141, 155, 172 and
    176 drew it again however their own words put it. The clause naming the landmark goes (', with a duck pen of ...')."""
    out = str(text or "")
    for name in gone or []:
        head = re.split(r"\s+(?:with|of|and|for|in|on)\s+", str(name).lower().strip())[0].split()
        noun = " ".join(head[-2:]) if len(head) >= 2 else " ".join(head)
        if not noun:
            continue
        out = re.sub(r",?\s*(?:with\s+|and\s+)?(?:(?:a|an|the|one|its)\s+)?[^,.;:]*?\b" + re.escape(noun) + r"s?\b[^.;]*", "", out, flags=re.I)
    return re.sub(r"\s+([.,;:])", r"\1", re.sub(r"\s{2,}", " ", out)).strip()


def place_look(sb: dict, sc: dict) -> str:
    """The words for the scene's place that go with its picture: the place as the story has left it (what is pulled down
    by then left out), and none for an insert (the whole yard's look made a hand on a basket a wide view of the yard)."""
    if close_only(sc):
        return ""
    here = next((p.get("look", "") for p in sb.get("places") or [] if p.get("name") == sc.get("place")), "")
    # the set the scene is staged in, when it is another place than the script's (or the script's list has none): #129
    # scene 40 stood in "Broder's shipyard office" and got the look of "Broder Hansen's shipyard" - slipway, puddles,
    # mud flats - and the office was drawn with no walls; the belfry and the guest room had no look at all
    staged_in = (sc.get("setup") or "|").split("|", 1)[0]
    drawn = {p.get("name"): p.get("look", "") for p in (sb.get("sets") or {}).get("places") or [] if isinstance(p, dict)}
    if staged_in and staged_in != sc.get("place") and drawn.get(staged_in):
        here = drawn[staged_in]
    elif not here:
        here = drawn.get(sc.get("place")) or ""
    return without_torn(here, (sc.get("staged") or {}).get("torn") or [])


def props_now(sc: dict) -> list[str]:
    """The scene's main objects that still stand: a prop the story has pulled down by now is not drawn from its picture."""
    gone = (sc.get("staged") or {}).get("torn") or []
    return [x for x in sc.get("props") or [] if not gone or without_torn(x, gone) == x]


def drawn_words(sc: dict, sb: dict | None = None) -> str:
    """words(sc) as the picture is drawn and checked: an insert's without the people around it."""
    text = words(sc)
    if not close_only(sc) or sc.get("spec"):   # (a spec's words are compiled for its view: nobody around to take out)
        return text
    owner = (sc.get("staged") or {}).get("on") or ""
    others = [c["name"] for c in (sb or {}).get("cast") or [] if isinstance(c, dict) and c.get("name") and c["name"] != owner]
    return only_what_is_close(text, others)


_NEG = re.compile(r"\b(?:no|not|never|without|nobody|none|neither|nor)\b|n't\b", re.I)
_CLOSE = re.compile(r"\b(?:close-?up|tight close|extreme close)\b", re.I)
_HIGH = re.compile(r"\b(?:aerial|bird'?s[- ]eye|high view|from above|seen from behind and above)\b", re.I)


def words_off(sc: dict, text: str, names: list[str] | None = None) -> list[str]:
    """Where a staged scene's words disagree with its computed blocking ([] when they fit): a person of the picture
    the words leave out, one the words name who is not in view, negative words (the model draws what they name), a view
    the frame is not, a look said again (the box rows carry each person's look)."""
    st = sc.get("staged") or {}
    figs = layout.people(sc.get("layout"))
    inview = {f["who"] for f in figs} | ({st["on"]} if st.get("frame") == "insert" and st.get("on") else set())
    must = {w for w in [*(sc.get("cast") or []), *(sc.get("speakers") or []), st.get("on") or "", st.get("over") or ""] if w in inview}
    has = lambda n: bool(re.search(r"(?<![\w])" + re.escape(n) + r"(?![\w])", text))   # noqa: E731
    off = [f"{w} is in the picture but not in the words" for w in sorted(must) if not has(w)]
    off += [f"{n} is in the words but not in the picture" for n in (names if names is not None else sc.get("cast") or [])
            if n not in inview and has(n)]
    neg = sorted({m.group(0).lower() for m in _NEG.finditer(text)})
    if neg:
        off.append("negative words (" + ", ".join(neg) + "): say only what is there")
    frame = st.get("frame")
    if frame in ("wide", "medium", "over_shoulder") and _CLOSE.search(text):
        off.append(f"the words ask a close view, the picture is {frame}")
    if frame and frame != "wide" and _HIGH.search(text):
        off.append(f"the words ask a high view, the picture is {frame} at eye level")
    if re.search(r"\b\d{1,3}-year-old\b", text):
        off.append("a person's look is said again in the words: name them only")
    return off


REWORD_SCHEMA = {"type": "object", "properties": {"scenes": {"type": "array", "items": {"type": "object", "properties": {
    "index": {"type": "integer"}, "image_prompt": {"type": "string"}}, "required": ["index", "image_prompt"],
    "additionalProperties": False}}}, "required": ["scenes"], "additionalProperties": False}
REWORD_PART = 15
_FRAME_WORDS = {"wide": "a wide view of the place with everyone listed", "medium": "a medium view, people from the knees or waist up",
                "close": "a tight close-up of one face", "over_shoulder": "a look over the near person's shoulder at the one faced",
                "insert": "a close picture of hands or a thing, the place soft behind"}


def _picture_row(i: int, sc: dict, plans: dict) -> str:
    """One staged scene as computed, for the writer of its words."""
    st = sc["staged"]
    where = lambda x: "far left" if x < .2 else "left" if x < .42 else "middle" if x < .58 else "right" if x < .8 else "far right"   # noqa: E731
    face = {"front": "facing the viewer", "back": "seen from behind", "left": "turned to the left", "right": "turned to the right"}
    ppl = "; ".join(f"{f['who']} - {f['pose']}" + (f" on the {f['seat']}" if f.get("seat") else "") + f", {face[f['facing']]}, {where(f['x'])}"
                    + (", near the camera" if f["size"] >= 2.4 else ", far" if f["size"] < .45 else "") for f in layout.people(sc.get("layout")))
    things = "; ".join(str(t["what"]) + (f" (on the {t['on']})" if t.get("on") else "") for t in layout.things(sc.get("things")))
    hands = f" The hands are {st['on']}'s, seen from just behind them." if st.get("frame") == "insert" and any(p["who"] == st.get("on") for p in st.get("present") or []) else ""
    return (f"{i}: {_FRAME_WORDS.get(st.get('frame'), st.get('frame'))}" + (f", on {st['on']}" if st.get("on") else "")
            + (f", over {st['over']}'s shoulder" if st.get("over") else "") + f". Place: {sc.get('place')}, moment: {str(st.get('time') or '').split('#')[0]}."
            + hands + f"\n  people in view (ONLY these): {ppl or 'nobody'}\n  things in view: {things or 'none'}"
            + (f"\n  taken down, gone from the place: {', '.join(st['torn'])}" if st.get("torn") else "")
            + f"\n  narration: {sc.get('narration', '')}\n  the director's earlier words (for the action, mood, props and light only): {(sc.get('image_prompt') or '')[:900]}")


def reword(ch: dict, sb: dict, log, only: set[int] | None = None) -> int:
    """The words of every staged scene written again FROM its computed blocking, so words and boxes say one thing: the
    people in view by name only (their looks are in the box rows), what each does, the things, the light; positive
    words only. Kept as `staged_prompt` (the director's `image_prompt` stays for every other use) with the blocking it
    was written for; words that do not fit (words_off) are left out (no second ask). Returns how many were kept."""
    from .threads import Pool as ThreadPoolExecutor

    from .pipeline import script

    scenes = sb["scenes"]
    plans = (sb.get("sets") or {}).get("plans") or {}
    todo = [i for i, sc in enumerate(scenes) if sc.get("staged") and (only is None or i in only)]
    if not todo:
        return 0
    names = [c["name"] for c in cast.load(ch["id"])]

    def ask(part: list[int], note: str = "") -> dict[int, str]:
        got = script._ask(
            script._system(ch),
            note + "You write the picture descriptions an image model draws from. Each scene below is already STAGED: who "
            "is in view, where, in which pose and which way they face was computed from the place's floor plan, and the "
            "model gets that as boxes. Write each scene's description so that it says exactly the same picture:\n"
            "- name ONLY the people listed in view, each by their name exactly as given (their looks are supplied "
            "separately: say nothing of age, face, hair or clothes); everyone listed who matters to the moment is named;\n"
            "- say what each one does, their pose as listed (sitting where listed, standing, walking), their expression "
            "and gaze, what is in their hands - taken from the narration and the director's earlier words;\n"
            "- the view is the one given (wide, medium, close-up, over a shoulder, hands or a thing): no other view words;\n"
            "- hands or a thing up close: only those hands (whose they are, in a few words) and that thing fill the frame; "
            "nobody else is described, behind them only a soft blur of the place's colours;\n"
            "- the things in view that matter, where they lie; a thing listed as taken down is gone: describe what is "
            "left in its place (holes, a pile of stakes) only if the earlier words do;\n"
            "- the hour and light of the moment;\n"
            "- only positive words that name what IS there: the model draws everything named, even after 'no', 'not' "
            "or 'without';\n"
            "- 40-90 words, plain concrete English, one moment, nothing readable or written in the picture.\n"
            "Give `index` and `image_prompt` for EVERY scene listed.\n\nThe scenes:\n" + "\n".join(_picture_row(i, scenes[i], plans) for i in part),
            REWORD_SCHEMA, max_tokens=30000, role="director")
        return {int(x["index"]): " ".join(str(x.get("image_prompt") or "").split()) for x in got.get("scenes") or [] if int(x.get("index", -1)) in part}

    def part(part_: list[int]) -> dict[int, str]:
        got = ask(part_)
        bad = {i: words_off(scenes[i], t, names) for i, t in got.items() if words_off(scenes[i], t, names)}
        bad.update({i: ["no description given"] for i in part_ if len(got.get(i, "")) < 30})
        return {i: t for i, t in got.items() if len(t) >= 30 and not words_off(scenes[i], t, names)}

    log(f"Viết lại lời tả ảnh theo đúng bố cục đã tính: {len(todo)} cảnh.")
    parts = [todo[k:k + REWORD_PART] for k in range(0, len(todo), REWORD_PART)]
    with ThreadPoolExecutor(4) as ex:
        kept = {i: t for got in ex.map(part, parts) for i, t in got.items()}
    for i, t in kept.items():
        scenes[i]["staged_prompt"], scenes[i]["staged_for"] = t, blocking_key(scenes[i])
    left = [i + 1 for i in todo if i not in kept]
    log(f"Lời tả khớp bố cục: {len(kept)}/{len(todo)} cảnh" + (f"; chưa khớp, giữ lời cũ: {left[:20]}" if left else "") + ".")
    return len(kept)


def fill_variants(scenes: list[dict], variants: list[dict], gap: int = 4) -> int:
    """A character at another time of life in the scenes between two of its variant's scenes (at most `gap` apart): the
    director listed the scenes where the young bride speaks, and the ones where she only listens in the same flashback
    kept today's face (Tập 4, 2026-12-07: scenes 34, 36, 38). Returns how many scenes were given the variant."""
    n = 0
    for v in variants:
        idx = sorted(v["scenes"])
        for a, b in zip(idx, idx[1:]):
            if b - a > gap:
                continue
            for i in range(a + 1, b):
                sc = scenes[i]
                there = {f["who"] for f in layout.people(sc.get("layout"))} | set(sc.get("cast") or [])
                if v["base"] in there and (sc.get("cast_as") or {}).get(v["base"]) != v["name"]:
                    sc["cast_as"] = {**(sc.get("cast_as") or {}), v["base"]: v["name"]}
                    if v["base"] not in (sc.get("cast") or []):
                        sc["cast"] = [*(sc.get("cast") or []), v["base"]]
                    v["scenes"] = sorted({*v["scenes"], i})
                    n += 1
    return n


PLAN_ALL = 40   # scenes the director plans in one answer; a whole episode (~180) is planned in parts of PART
PART = 30


def _staging(shots: list[dict], scenes: list[dict], before: int) -> str:
    """How the scenes before `before` were staged, for the next part to continue from: for each place the scene that
    set its sides (the first, or the last restaged) and the last time it was seen (a return finds people where they
    were left), and the last 40 scenes."""
    by = {int(x.get("index", -1)): x for x in shots}
    first: dict[str, int] = {}
    last: dict[str, int] = {}
    for i in sorted(by):
        place = scenes[i].get("place") if i < len(scenes) else ""
        if i < before and place and layout.people(by[i].get("people")):
            if place not in first or by[i].get("restage"):
                first[place] = i
            last[place] = i
    keep = sorted({*first.values(), *last.values(), *[i for i in by if before - 40 <= i < before]})
    rows = []
    for i in keep:
        x = by[i]
        who = "; ".join(f"{f['who']} {f['pose']} facing {f['facing']} at x={f['x']:.2f}" for f in layout.people(x.get("people")))
        what = "; ".join(f"{t['what']} at x={t['x']:.2f} y={t['y']:.2f}" for t in layout.things(x.get("things")))
        rows.append(f"{i}: place={scenes[i].get('place') or '-'} [{scenes[i].get('shot', '')}] {x.get('clip', '')}"
                    + (" RESTAGED" if x.get("restage") else "") + f" | people: {who or 'none'}"
                    + (f" | things: {what}" if what else ""))
    return "HOW THE SCENES BEFORE THIS PART ARE STAGED (continue from it):\n" + "\n".join(rows) + "\n" if rows else ""


def _plan_parts(ask, scenes: list[dict], by, swap_note: str, log) -> dict:
    """A whole episode: the places, angles and objects first, from every scene; then the shots part after part, each
    reading the whole script (the story's intent), the decided places and how the scenes before it were staged, so the
    blocking runs on from scene to scene as one director's (the owner, 2026-12-07: a scene's logic is the script's
    intent, the scenes before it and the space)."""
    n = len(scenes)
    log(f"Đạo diễn đọc cả {n} cảnh: chọn địa điểm, góc máy và đồ vật trước, rồi dàn cảnh từng phần {PART} cảnh nối tiếp nhau.")
    out = ask("THIS CALL: the whole episode's `places`, `objects` and `variants` only. Give `fixes` and `shots` as empty "
              "lists: they are asked part by part next, with these places fixed.\n\n")
    out["shots"], out["fixes"] = [], []
    decided = json.dumps({k: out.get(k) or [] for k in ("places", "objects", "variants")}, ensure_ascii=False)
    for a in range(0, n, PART):
        b = min(n, a + PART) - 1

        def part(extra: str = "", a: int = a, b: int = b) -> dict:
            got = ask(extra + f"THIS CALL: one part of the episode. The places, their camera angles and the objects are "
                      f"DECIDED (use them as they are): {decided}\n{_staging(out['shots'], scenes, a)}"
                      f"Give `shots` (one per scene) and `fixes` ONLY for scenes {a} to {b}. They continue the scenes "
                      "before them: in the same place the same people stay where they were (who sits or stands where, "
                      "on which side, what lies on the ground) unless the story moves them, and the camera keeps to its "
                      "side of them, as one director keeps continuity from shot to shot; the story's intent decides "
                      "what each picture shows. Give `places`, `objects` and `variants` as empty lists.\n\n")
            return {k: [x for x in got.get(k) or [] if a <= int(x.get("index", -1)) <= b] for k in ("shots", "fixes")}

        got = part()
        inside = lambda g, a=a, b=b: [x for x in side_breaks(scenes, by({"shots": out["shots"] + g["shots"]}))   # noqa: E731
                                      if a <= int(x.split()[1].rstrip(":")) <= b]
        br = inside(got)
        if br:
            log(f"Cảnh {a + 1}-{b + 1}: nhân vật đổi bên khung hình ở {len(br)} chỗ (sai trục 180°), giữ nguyên.")   # no second ask (owner 2026-12-13: fix where found, no back-and-forth, tokens)
        out["shots"] += got["shots"]
        out["fixes"] += got["fixes"]
        log(f"Đạo diễn dàn xong cảnh {a + 1}-{b + 1} / {n}.")
    return out


def plan(ch: dict, sb: dict, log) -> dict:
    """The director reads the episode and says which main places must be drawn, from which camera positions (only
    those its scenes need), and which main objects. The channel's library is offered first: a place or object it
    already has keeps its name and angle ids, so it is not drawn again. Sets sb["sets"] and each scene's
    "setup" (place|angle) and "props"."""
    from .pipeline import script

    lib = library(ch["id"])
    scenes = sb["scenes"]
    rows = "\n".join(f"{i}: [{sc.get('shot', '')}] place={sc.get('place', '')} cast={sc.get('cast') or []} speaks={sc.get('speakers') or []} "
                     f"| {sc.get('narration', '')[:240]} | picture: {sc.get('image_prompt', '')[:300]}"
                     for i, sc in enumerate(scenes))
    known = "\n".join(f"- place '{n}': {p.get('look', '')[:200]} | angles: " + "; ".join(f"{a}: {x.get('view', '')}" for a, x in (p.get("angles") or {}).items())
                      for n, p in (lib.get("places") or {}).items())
    known += "\n" + "\n".join(f"- object '{n}': {o.get('look', '')[:160]}" for n, o in (lib.get("objects") or {}).items())
    places = "\n".join(f"- {p['name']}: {p.get('look', '')}" for p in sb.get("places") or [])
    cast_rows = "\n".join(f"- {c['name']}: {c.get('look', '')}" for c in cast.load(ch["id"]) if c["name"] in {x for sc in scenes for x in sc.get("cast") or []}) or "(none)"
    ask = lambda note="": script._ask(   # noqa: E731
        script._system(ch),
        note + "You are the director preparing the reference pictures for this episode before any scene is drawn. Read every "
        "scene and decide:\n"
        "1) `places`: only the MAIN places - where two scenes or more happen. For each, its `look` (30-60 words of "
        "English: the layout, buildings, ground, materials, colours, plants, the time and place of the story; an empty, "
        "deserted place, described only by what is there) and its `angles`: the camera positions the scenes there really need - usually 1 to 3, never one per "
        "scene: scenes seen from about the same side share one. Each angle: `id` (short English slug, e.g. "
        "'from_gate'), `view` (English: where the camera stands and what is seen behind, e.g. 'from the gate, looking "
        "across the yard to the house's front porch'), `view_vi` (the same in short Vietnamese) and the `scenes` "
        "(indexes) drawn from it. Close shots of a face need no angle.\n"
        "2) `objects`: only the MAIN objects the story keeps coming back to or turns on (the stake that is always "
        "talked about, the hoe someone fights over) - at most 4, none if there is none. Never clothes, food, everyday "
        "things in the background. `look`: 15-40 words of English (material, size, colour, wear), `name_vi`, `scenes`. "
        "`size`: its size against a grown person's body in a few plain words, never in centimetres (the painter compares, "
        "it does not measure) - the size only, never how it is held: 'as tall as a forearm and as thick as a wrist', "
        "'as wide as a palm', 'as long as an arm'.\n"
        "Use a library place or object when it is the same thing: then keep its exact name, its look and the ids of "
        "its angles that fit, and add only the angles still missing.\n"
        "3) `fixes`: the scenes whose picture description breaks one of these rules, each with its description "
        f"rewritten (the same style and length; every character's look words kept exactly as written): {SCENE_RULES} "
        "Leave out the scenes that are fine.\n"
        f"4) {VARIANT_RULES}\n"
        f"5) `shots`: one entry per scene, every scene. {SHOT_RULES}\n\n"
        f"The episode's places as written: \n{places}\n\nThe channel's library:\n{known.strip() or '(empty)'}\n\n"
        f"The cast:\n{cast_rows}\n\nScenes:\n{rows}",
        SETS_SCHEMA, max_tokens=50000, role="director")
    # the 180-degree line checked in code (rule h): a plan that swaps two people's sides is made once more with the
    # swaps named, and the one with fewer swaps is kept
    by = lambda o: {int(x.get("index", -1)): x for x in o.get("shots") or []}   # noqa: E731
    swap_note = ("YOUR FIRST PLAN BROKE RULE h) (the 180-degree line): {}. Keep every person on their side of the picture "
                 "in all the scenes of a place, in the `people` x and in the description's words (rewrite those scenes in "
                 "`fixes`).\n\n")
    if len(scenes) <= PLAN_ALL:
        out = ask()
        breaks = side_breaks(scenes, by(out))
        if breaks:
            pass   # no second ask (owner 2026-12-13: fix where found, no back-and-forth, tokens)
    else:
        out = _plan_parts(ask, scenes, by, swap_note, log)
        breaks = side_breaks(scenes, by(out))
    if breaks:
        log("Còn đổi bên: " + "; ".join(breaks[:6]))
    sets = {"places": [], "objects": []}
    setup: dict[int, str] = {}
    props: dict[int, list[str]] = {}
    for p in out.get("places") or []:
        name = " ".join(str(p.get("name") or "").split())[:80]
        angles = []
        for a in p.get("angles") or []:
            aid = cast.slug(str(a.get("id") or "")) or "view"
            idx = [int(i) for i in a.get("scenes") or [] if 0 <= int(i) < len(scenes)]
            if name and idx:
                angles.append({"id": aid, "view": str(a.get("view") or "")[:300], "view_vi": str(a.get("view_vi") or "")[:200], "scenes": idx})
                for i in idx:
                    setup[i] = f"{name}|{aid}"
        if angles and sum(len(a["scenes"]) for a in angles) >= 2:
            sets["places"].append({"name": name, "look": str(p.get("look") or "")[:700], "angles": angles})
    for o in (out.get("objects") or [])[:4]:
        name = " ".join(str(o.get("name") or "").split())[:60]
        idx = [int(i) for i in o.get("scenes") or [] if 0 <= int(i) < len(scenes)]
        if name and idx:
            sets["objects"].append({"name": name, "name_vi": str(o.get("name_vi") or name)[:60], "look": str(o.get("look") or "")[:400],
                                    "size": " ".join(str(o.get("size") or "").split())[:120], "scenes": idx})
            for i in idx:
                props.setdefault(i, []).append(name)
    fixed = 0
    rewritten: set[int] = set()
    for f in out.get("fixes") or []:
        i = int(f.get("index", -1))
        if 0 <= i < len(scenes) and len(str(f.get("image_prompt") or "")) > 40:
            scenes[i]["image_prompt"] = " ".join(str(f["image_prompt"]).split())
            rewritten.add(i)
            fixed += 1
    reframed = 0
    for x in out.get("shots") or []:   # the conversation cutting (SHOT_GRAMMAR): a new framing only with its new words
        i = int(x.get("index", -1))
        if 0 <= i < len(scenes) and x.get("shot") in SHOTS and x["shot"] != scenes[i].get("shot") and i in rewritten:
            scenes[i]["shot"] = x["shot"]
            reframed += 1
    if reframed:
        log(f"Đạo diễn đổi khung hình {reframed} cảnh theo cách cắt hội thoại (toàn cảnh → hai người → người nói → người nghe).")
    if fixed:
        log(f"Đạo diễn sửa mô tả ảnh của {fixed} cảnh (người được nói tới phải có mặt, đồ vật theo tình huống, phong tục...).")
    names = {x for sc in scenes for x in sc.get("cast") or []}
    sets["variants"] = []
    variant_of: dict[int, dict[str, str]] = {}
    for v in out.get("variants") or []:
        base = str(v.get("name") or "")
        idx = [int(i) for i in v.get("scenes") or [] if 0 <= int(i) < len(scenes)]
        if base in names and idx and v.get("look"):
            vname = f"{base} ({str(v.get('label_vi') or 'thời khác').strip()[:30]})"
            sets["variants"].append({"base": base, "name": vname, "label_vi": str(v.get("label_vi") or ""), "look": " ".join(str(v["look"]).split())[:900], "scenes": idx})
            for i in idx:
                variant_of.setdefault(i, {})[base] = vname
    shots = {int(x.get("index", -1)): x for x in out.get("shots") or []}
    for i, sc in enumerate(scenes):
        for k_ in ("clip", "acting", "cast_as", "layout", "things", "horizon", "restage", "review_notes"):
            sc.pop(k_, None)
        x = shots.get(i)
        if x:
            # every scene a clip (SHOT_RULES); a lipsync scene nobody can be heard speaking in moves without lip sync
            sc["clip"] = x.get("clip") if x.get("clip") in ("lipsync", "motion") else "motion"
            if x.get("camera") in CAMERA:   # the picture's move if its clip cannot be made
                sc["motion"] = x["camera"]
            if len(str(x.get("video_prompt") or "")) > 10:   # lipsync: how the body acts the line
                sc["video_prompt"] = " ".join(str(x["video_prompt"]).split())
            acting = {str(a.get("who")): " ".join(str(a.get("face") or "").split())[:200] for a in x.get("acting") or [] if a.get("who") and a.get("face")}
            if acting:
                sc["acting"] = acting
            figs = layout.people(x.get("people"))
            if figs:
                sc["layout"] = figs
            objs = layout.things(x.get("things"))
            if objs:
                sc["things"] = objs
            if layout._horizon(x.get("horizon")) is not None:
                sc["horizon"] = float(x["horizon"])
            if x.get("restage"):   # the director places this place's people anew (rule h starts again here)
                sc["restage"] = True
            # a narrated scene where nothing has to happen is one picture (owner, 2026-12-11)
            if x.get("still") and not sc.get("speakers"):
                sc["still"] = True
            else:
                sc.pop("still", None)
        if i in variant_of:
            sc["cast_as"] = variant_of[i]
    fill_variants(scenes, sets["variants"])
    if shots:
        n_ = {k_: sum(1 for sc in scenes if (sc.get("clip") or "still") == k_) for k_ in ("lipsync", "motion", "still")}
        log(f"Đạo diễn chọn cách quay: {n_['lipsync']} cảnh nhép miệng, {n_['motion']} cảnh clip chuyển động"
            + (f", {n_['still']} cảnh chưa có lựa chọn (ảnh tĩnh)." if n_["still"] else "."))
    for i, sc in enumerate(scenes):
        sc.pop("setup", None)
        sc.pop("props", None)
        if i in setup and any(p["name"] == setup[i].split("|")[0] for p in sets["places"]):
            sc["setup"] = setup[i]
        if i in props:
            sc["props"] = props[i]
    sb["sets"] = sets
    log(f"Đạo diễn chọn {len(sets['places'])} địa điểm chính ({sum(len(p['angles']) for p in sets['places'])} góc máy) "
        f"và {len(sets['objects'])} đồ vật chính cho tập này.")
    return sets


# --- drawing ------------------------------------------------------------------------------------------------------
def plain_style(style: str) -> str:
    """The channel's style without its scene-backdrop words, for a picture on a plain studio background (a character
    sheet, an object): with 'rice-field greens' and 'watercolour backgrounds... blurred behind the people' every sheet
    of Tập 4 stood in a rice field and the check had each drawn three times (2026-12-07). Weather and street words too:
    'sea mist' and 'wet cobblestones' stood Jonas (channel 63, 2026-12-18) on a wet reflecting floor."""
    return ", ".join(c for c in re.split(r",\s*", style or "")
                     if c and not re.search(r"background|backdrop|field|landscape|scenery|behind the|\b(mist|fog|rain|wet|"
                                            r"cobble\w*|brick|thatch|weathered wood|windows? and lamps?|lantern|street|quay|"
                                            r"harbour)\b", c, re.I))


def _gen(ch: dict, sb: dict, prompt: str, w: int, h: int, out: Path, refs: list[Path] | None = None, people: bool = True,
         plain: bool = False) -> None:
    from PIL import Image

    from . import jobs
    from .pipeline import images

    cfg = ch["config"]
    if plain:   # a plain studio background: the style's backdrop words left out
        cfg = {**cfg, "style_prompt": plain_style(str(cfg.get("style_prompt") or ""))}
        # ... and nothing learned about the story's places: "small window openings closed by plank shutters", a rule
        # for its houses, was added to every character sheet and stood behind Bà Nhung (the owner, 2026-12-07: "các
        # nhân vật bị dính background phía sau"); every scene then copies that backdrop with the person
        sb = {**sb, "learned": [], "ref_style": ""}
    tmp = out.with_suffix(".tmp.png")
    neg = jobs._negative(cfg, sb) + ("" if people else ", people, person, figure")
    from . import flowdraw

    if flowdraw.on(cfg):   # drawn on Google Flow by the Playwright tool (free Edit), no ComfyUI and no Claude
        flowdraw.draw(ch["id"], cfg, jobs._full_prompt(cfg, prompt, sb, era=False, people=people), w, h, tmp, refs, person=plain)
    # on whichever ComfyUI is free, like the scenes: with the pictures on the owner's other machines ("peer") never here
    for attempt in range(0 if flowdraw.on(cfg) else 3):   # a peer that fails (out of memory, gone) is left for a while: the next try leases another
        try:
            with images.drawing_on():
                images.generate(jobs._full_prompt(cfg, prompt, sb, era=False, people=people), neg, w, h, tmp, backend="comfyui", refs=refs or None)
            break
        except images.ImageError:
            if attempt == 2:
                raise
    if out.suffix.lower() == ".jpg":
        Image.open(tmp).convert("RGB").save(out, "JPEG", quality=92)
        tmp.unlink(missing_ok=True)
    else:
        tmp.replace(out)
    if plain:   # a character's sheet: the person alone on plain grey, whatever the model painted behind them
        cutout.plain(out)


def _draw_view(ch: dict, sb: dict, who: dict, view: str, fault: str = "") -> None:
    from .pipeline import images

    images._tls.label = f"Ảnh mẫu {who['name']} · {VIEW_VI[view]}"   # the machines board says what a lent machine draws
    try:
        _draw_view_once(ch, sb, who, view, fault)
    finally:
        images._tls.label = None


def _draw_view_once(ch: dict, sb: dict, who: dict, view: str, fault: str = "") -> None:
    cid = ch["id"]
    head = pic(cid, who["name"], "portrait")
    front = pic(cid, who["name"], "front")
    first = who["look"].split(",")[0]
    fix = f" Important: {fault}." if fault else ""
    stoop = posture(who["look"], view)
    stoop = f" {stoop}." if stoop and view != "portrait" else ""
    if view == "portrait":
        prompt = (f"Head-and-shoulders portrait of {who.get('face') or who['look']}. The face large and sharp, filling most of the "
                  "frame from the top of the head to the collarbones, looking straight at the camera, neutral relaxed expression, "
                  f"plain light grey studio background, soft even light, one person only.{fix}")
        _gen(ch, sb, prompt, 1024, 1024, head, plain=True)
    elif view == "front":
        prompt = (f"The reference image is the face of {first}. Full-length character reference of this SAME person - identical "
                  f"face, hair colour and hair style, and age - {who['look']}: standing in the posture the description gives (stooped, hunched or upright), front view, the WHOLE body from "
                  f"the top of the head to the feet in frame, arms relaxed at the sides, plain light grey studio background, soft "
                  f"even light, one person only.{stoop}{fix}")
        _gen(ch, sb, prompt, 832, 1216, front, refs=[head], plain=True)
    else:
        prompt = (f"The reference images show the face of {first}, then the same person full length from the front. Character "
                  f"turnaround view of this SAME person - identical hair colour and style, body and the very same clothes - "
                  f"{who['look']}: {TURN[view]}, standing in that same posture, the WHOLE body from the top of the head to the feet in frame, "
                  f"plain light grey studio background, soft even light, one person only.{stoop}{fix}")
        _gen(ch, sb, prompt, 832, 1216, pic(cid, who["name"], view), refs=[head, front], plain=True)


def _draw_part(ch: dict, sb: dict, who: dict, part: str, fault: str = "") -> None:
    """A character's two hands (or feet and lower legs) close up on plain grey, from their face and full-length pictures:
    the close views of hands at work were drawn from words alone, a stranger's hands (age, skin, sleeves) each time."""
    from .pipeline import images

    cid = ch["id"]
    head, front = pic(cid, who["name"], "portrait"), pic(cid, who["name"], "front")
    first = who["look"].split(",")[0]
    fix = f" Important: {fault}." if fault else ""
    refs = [f for f in (head, front) if f.exists()]
    if part == "hands":
        what = ("a close-up of this SAME person's two hands and forearms only, resting side by side, palms down, seen from "
                "just above: the skin, age, build and wear of the hands the description and the references give them, the "
                "nails, the cuffs of the very same sleeves at the wrists, a correct left hand and right hand with five "
                "fingers each")
    else:
        what = ("a close-up of this SAME person's two feet and lower legs only, from the knees down, standing side by side, "
                "seen from the front and a little above: the very same trouser or skirt hems and the same footwear, or bare "
                "feet, as the full-length reference shows, the skin and age of the description")
    prompt = (f"The reference images show the face of {first}, then the same person full length. {what[0].upper() + what[1:]} - "
              f"{who['look']}. Plain light grey studio background, soft even light.{fix}")
    images._tls.label = f"Ảnh mẫu {who['name']} · {VIEW_VI[part]}"
    try:
        _gen(ch, sb, prompt, 1216, 832, pic(cid, who["name"], part), refs=refs or None, plain=True)
    finally:
        images._tls.label = None


def draw_parts(ch: dict, sb: dict, log, check=lambda: None) -> list[tuple[str, str]]:
    """The hands and feet the episode's close views need, for each character who has none drawn yet."""
    cid = ch["id"]
    made = []
    for name, parts in parts_needed(cid, sb).items():
        who = cast.find(cid, name)
        todo = [x for x in parts if who and not pic(cid, name, x).exists()]
        if not todo:
            continue
        log(f"Vẽ trước {' và '.join(VIEW_VI[x] for x in todo)} của {name} cho các cảnh chỉ thấy {' và '.join(VIEW_VI[x] for x in todo)}.")
        for x in todo:
            check()
            _draw_part(ch, sb, who, x)
            made.append((name, x))
    return made


CHECK_SCHEMA = {"type": "object", "properties": {"views": {"type": "array", "items": {"type": "object", "properties": {
    "view": {"type": "string", "enum": list(VIEWS)}, "ok": {"type": "boolean"}, "fault": {"type": "string"}},
    "required": ["view", "ok", "fault"], "additionalProperties": False}}}, "required": ["views"], "additionalProperties": False}


def _check_set(ch: dict, who: dict, files: dict[str, Path], tests: list[dict] | None = None) -> dict[str, str]:
    """{view: fault} for the pictures of a set that are wrong: not the same person as the portrait (face, hair colour
    and style, age, build, clothes), a portrait whose face is small or that shows more than head and shoulders, a body
    cut off, another person, the wrong side shown, a background that is not plain."""
    from .pipeline import script

    names = [v for v in VIEWS if v in files]
    with llm.time_limit(script.review_limit(1.5)):   # five pictures; past it: llm.ReviewTimeout, the sheet is kept
        return _check_set_ask(who, files, tests, names)


def _check_set_ask(who: dict, files: dict[str, Path], tests: list[dict] | None, names: list[str]) -> dict[str, str]:
    from .pipeline import script

    out = script._ask(
        "You check character reference sheets for an illustrated video. Be strict about identity, lenient about style.",
        f"The images are, in order: {', '.join(names)} of ONE character: {who['look']}\n"
        "For each image say ok=false with a short fault (English, what to change) when: it is not clearly the same "
        "person as the portrait (face, hair colour, hair style, age, build) or the clothes differ from the front view; "
        "it does not show what the character's description above says - their headwear (a hat, helmet or headscarf "
        "the description gives them must be on the head), the clothes and each colour named, their build and posture "
        "(tiny, hunched, burly, tall): every scene copies these pictures, so a helmet missing here is missing in "
        "every scene; "
        "the portrait does not show a large, sharp face (head and shoulders only, the face filling much of the frame); "
        "a full-length view cuts off the head or feet; there is more than one person; the left/right/back view faces "
        "the wrong way; the background is not plain. Otherwise ok=true, fault ''. Each fault in one sentence, written "
        "as what the redrawn picture must show, in plain positive words ('a smooth youthful forehead and firm cheeks', "
        "'the headscarf knotted under the chin'): the fault is read by the picture model, which draws every thing it "
        "names, so never name what to remove ('reduce the wrinkles' draws wrinkles)."
        # the director's tests of this character (app/scenetests.py), checked on top of the list above
        + (("\nTHE DIRECTOR'S TESTS for this character, written before the sheet was drawn so that the intent is not "
            "misread. Check every one on every view where it can be seen; a view that plainly fails a (must) test is "
            "ok=false, its fault saying what the test asks:\n" + "\n".join(
                f"- {t['what']}{' (must)' if t.get('must') else ''}" for t in tests)) if tests else ""),
        CHECK_SCHEMA, max_tokens=4000, role="reviewer", images=[files[v] for v in names])
    return {str(r.get("view")): str(r.get("fault") or "wrong") for r in out.get("views") or [] if not r.get("ok")}


def draw_sets(ch: dict, sb: dict, names: list[str], log, check=lambda: None, qa: bool = True) -> list[str]:
    """The five pictures of every character in `names` not approved yet; each set checked (twice redrawn at most).
    Returns the names whose sets are new (to be shown to the owner)."""
    cid = ch["id"]
    new = []
    for name in names:
        who = cast.find(cid, name)
        if not who or who.get("sheet_ok"):
            continue
        missing = [v for v in VIEWS if not pic(cid, name, v).exists()]
        if not missing:
            new.append(name)
            continue
        log(f"Vẽ bộ ảnh nhân vật {name}: " + ", ".join(VIEW_VI[v] for v in missing) + ".")
        faults: dict[str, str] = {}
        key = f"sheet:{cid}:{name}"
        for attempt in range(3):
            todo = [v for v in VIEWS if v in missing or v in faults]
            activity.begin(key, f"Vẽ ảnh mẫu {name}" + (f" (lượt {attempt + 1})" if attempt else ""), total=len(todo))
            for k, v in enumerate(todo):
                check()
                _draw_view(ch, sb, who, v, faults.get(v, ""))
                activity.step(key, k + 1)
            missing = []
            if not qa:
                break
            try:
                from . import scenetests

                faults = _check_set(ch, who, {v: pic(cid, name, v) for v in VIEWS}, scenetests.for_set(sb, f"cast:{name}", who.get("look") or ""))
            except llm.QuotaError:
                raise
            except Exception as e:  # noqa: BLE001 - the owner looks at it anyway
                log(f"Chưa kiểm được bộ ảnh {name} ({e}).")
                faults = {}
            if not faults:
                break
            if "portrait" in faults:   # every other view is drawn from the face: a new face takes them all again
                faults = {v: faults.get(v, "") for v in VIEWS}
            log(f"Bộ ảnh {name} chưa khớp ({'; '.join(f'{VIEW_VI[k]}: {x}' for k, x in faults.items() if x)}): vẽ lại lượt {attempt + 2}.")
        activity.end(key)
        new.append(name)
    return new


WALL = re.compile(r"\bwalls?\b")


def room_walls(plan: dict) -> dict:
    """An indoor plan closed on all four sides: a wall added along each side no wall of the plan runs along. The
    director's plans of Tập 4's rooms each had one wall, the one the first angle looks at; a view turned 45 degrees
    from it had nothing at its side, and Bà Nhung's room was drawn as a porch corner open to the yard. The added walls
    stand just outside the room, so the door and window on a side stay in front of them. Outdoor plans are left alone."""
    if not plan.get("indoor"):
        return plan
    s = float(plan.get("size") or 5)
    marks = list(plan.get("landmarks") or [])
    walls = [m for m in marks if WALL.search(str(m.get("what") or "").lower()) and float(m.get("h") or 0) >= 1.5]
    stuff = re.sub(r"\b(?:north|south|east|west|back|front|side|rear|left|right)\b\s*", "", str(walls[0]["what"])).strip() if walls else "plain wall"
    h = max((float(m.get("h") or 0) for m in walls), default=2.8)
    sides = {"north": (s / 2, s + .1, s + .2, .2), "south": (s / 2, -.1, s + .2, .2),
             "west": (-.1, s / 2, .2, s + .2), "east": (s + .1, s / 2, .2, s + .2)}
    for side, (x, y, w, d) in sides.items():
        along_x = side in ("north", "south")
        if any((float(m.get("w") or 0) >= float(m.get("d") or 0)) == along_x
               and abs(float(m["y" if along_x else "x"]) - (y if along_x else x)) <= .6 for m in walls):
            continue
        marks.append({"what": f"{side} {stuff}"[:60], "x": x, "y": y, "w": w, "d": d, "h": h})
    return {**plan, "landmarks": marks}


# a close view's place picture: the line, shading and colours of every picture of the story, the place far behind
CLOSE_PLACE = ("{place} far behind, softly blurred: the drawing style to keep - the same line art, flat shading and "
               "colours as this picture")


def far_words(depth: float) -> str:
    """How far a landmark stands from the camera, in words the drawing model places by. Boxes alone are flat: Tập 4's
    courtyard hedge 14 m away was drawn against the house, and the yard's gate right at the kitchen door 3 m away."""
    if depth < 3:
        return "close to the camera"
    if depth < 7:
        return f"about {round(depth)} m from the camera"
    return f"far back, about {round(depth)} m from the camera, standing on its own behind everything nearer"


def plate_view(sets: dict, place: str, angle: str, size: tuple[int, int]) -> list[dict]:
    """The landmarks this angle's camera sees on the floor plan (floorplan.frame's things), a room with its walls."""
    from .blockout import _OPENING

    plan = room_walls((sets.get("plans") or {}).get(place) or {})
    cam = (plan.get("cams") or {}).get(angle)
    if not cam:
        return []
    # an opening is no thing to draw (the tea stall's "open front ... onto the road" was boxed and drawn as a hut)
    plan = {**plan, "landmarks": [m for m in plan.get("landmarks") or [] if not _OPENING.search(str(m.get("what") or ""))]}
    w, h = size
    # (an empty place has room for more than a scene's six: the garden's banana clump, seventh from the gable, was
    # left out of the words and drawn as a mossy boulder where the 3D view had it)
    return floorplan.frame(plan, cam, {"frame": "wide"}, [], [], w / h, cap=10)["things"]


def buildings_seen(plan: dict | None, angle: str) -> set[str]:
    """The buildings (a house, a hut) an angle's camera sees on the floor plan."""
    from . import blockout

    cam = ((plan or {}).get("cams") or {}).get(angle)
    if not cam:
        return set()
    return {t["what"] for t in floorplan.frame(plan, cam, {"frame": "wide"}, [], [], 1216 / 832, cap=20)["things"]
            if any(m["what"] == t["what"] and blockout.kind(m["what"], float(m.get("h") or 0), bool(plan.get("indoor"))) == "building"
                   for m in plan.get("landmarks") or [])}


def building_look(sets: dict, here: str, building: str) -> str:
    """' <its outside, in its own place's words>' when the building seen from `here` is another place of the story
    (the courtyard's 'thatched kitchen hut' is the place 'the thatched kitchen'), else ''. Tập 4: the courtyard's one
    line, "a separate thatched kitchen", drew the kitchen seen up close with a clay-tile roof; the kitchen's own look
    has its thick rice-straw thatch and smoke-blackened mud walls."""
    mine = _heads(building)
    for p in sets.get("places") or []:
        if p["name"] == here or not (mine & _heads(re.sub(r"^the\s+", "", p["name"].lower()))):
            continue
        if ((sets.get("plans") or {}).get(p["name"]) or {}).get("indoor"):
            # a room's look is its inside: "Hilde's red-brick cottage" seen from the village lane matched the place
            # "Hilde's kitchen" and was drawn as white cupboards and a stove standing in the lane (2026-12-18)
            continue
        first = re.split(r"(?<=[.!?])\s+", str(p.get("look") or "").strip())[0]
        return f" The {building} as it looks from outside: {first[0].lower() + first[1:]}" if first else ""
    return ""


def far_side(plan: dict | None, angle: str) -> str:
    """The farthest standing landmark an angle's camera sees (a hedge, a fence, a grove): what closes its view."""
    cam = ((plan or {}).get("cams") or {}).get(angle)
    # (by water the far side is the water and its banks, not the reeds in front of it)
    if not cam or any(re.search(r"\b(?:river|pond|lake|sea|canal)\b", str(m["what"]).lower()) for m in plan.get("landmarks") or []):
        return ""
    tall = {m["what"] for m in plan.get("landmarks") or [] if float(m.get("h") or 0) >= 1.2
            and not floorplan.OPENING.search(str(m["what"]).lower())}
    seen = [t for t in floorplan.frame(plan, cam, {"frame": "wide"}, [], [], 1216 / 832, cap=20)["things"] if t["what"] in tall]
    # the widest of what stands back (not the haystack near the camera): the courtyard looking south-east named a short
    # far piece of the south hedge, when the east hedge filled the back of the picture
    back = [t for t in seen if t["depth"] >= 6] or seen
    return max(back, key=lambda t: t["w"])["what"] if back else ""


def plate_boxes(sets: dict, place: str, angle: str, size: tuple[int, int]) -> str:
    """The place's landmarks as FLUX 3 layout boxes, seen from this angle's camera on the floor plan ('' without a
    plan): two angles of a place then show it from two sides instead of one picture twice. A room gets its four walls;
    each box says how far back it stands."""
    w, h = size
    rows = [{"id": _slug(t["what"], n), "bbox": layout.grid([t["x"] * w, t["y"] * h, (t["x"] + t["w"]) * w, (t["y"] + t["h"]) * h], w, h),
             "desc": f"{t['what']}, {far_words(float(t.get('depth') or 0))}"} for n, t in enumerate(plate_view(sets, place, angle, size), 1)]
    return layout.layout_table(rows) if rows else ""


_STUFF = {"brick", "bricks", "bamboo", "stone", "wooden", "wood", "straw", "clay", "mud", "plank", "tile", "tiles", "thatch",
          "thatched", "lime", "mossy", "dark", "low", "tall", "round", "square", "worn", "woven", "split", "packed", "red",
          "east", "west", "north", "south", "side", "front", "back", "small", "big", "old", "single", "storey", "plain"}


_PREP = r"\b(?:with|of|on|around|along|beside|under|in|near|by|behind|across|at|to|from|over|against|into)\b"


def _heads(what: str) -> set[str]:
    """The nouns a landmark is called by in a place's look: 'thatched kitchen hut' -> {kitchen, hut}."""
    # (where it is is not what it is: "mustard rows near the house" named the house and "the", and the look's sentence
    # on the house's back wall stayed in the garden's view out from the back door - a house was drawn there, Tập 4)
    core = re.split(_PREP, what.lower())[0]
    words = [x.rstrip("s") for x in re.findall(r"[a-z]+", core) if x not in _STUFF and x not in ("the", "and") and len(x) > 2]
    return set(words[-2:])


def look_for_view(look: str, plan: dict, seen: list[str]) -> str:
    """The place's look less what this camera does not see: a sentence about a landmark out of view is left out, and a
    clause of it where the sentence is also about what is in view. Tập 4: the courtyard's look, "in front of a low
    single-storey house ... veranda pillars", drew the house into the view from the veranda looking out at the gate."""
    from . import blockout

    marks = [m for m in plan.get("landmarks") or [] if not floorplan.ground(m) and not floorplan.inner_part(m, plan)]
    # where the place lies ("the garden behind the house") said in a view with no building in it: the back garden
    # looking north at its hedge got the house drawn in (Tập 4). The building's words go with the words placing it
    unseen_b = {w for m in marks if m["what"] not in seen and blockout.kind(m["what"], float(m.get("h") or 0), bool(plan.get("indoor"))) == "building"
                for w in re.findall(r"[a-z]+", m["what"].lower()) if w not in ("the", "of", "and", "with")}
    # (the words of what is in view, up to its first "near/of ...": "mustard rows near the house" is no house in view)
    unseen_b -= {w for x in seen for w in re.findall(r"[a-z]+", re.split(_PREP, x.lower())[0])}
    unseen_b &= {"house", "home", "hut", "hall", "building", "cottage", "shed", "kitchen", "barn", "temple", "shrine", "school"}
    if unseen_b:
        alts = "|".join(sorted(unseen_b))
        look = re.sub(rf"\s+(?:behind|beside|next to|near|by|in front of|against|around)\s+(?:the|a|an)\s+(?:[\w-]+\s+){{0,2}}?(?:{alts})s?\b",
                      "", look, flags=re.I)
    # ... and a big tree out of view, its words placing the place ("beside a packed-earth road under a huge old banyan
    # tree"): the tea stall seen looking west, the banyan behind the camera, got the banyan drawn huge in it (Tập 5,
    # 2026-12-10)
    indoor = bool(plan.get("indoor"))
    unseen_t = {w for m in marks if m["what"] not in seen and blockout.shape(m, plan, indoor) in ("tree", "trunk", "canopy")
                for w in re.findall(r"[a-z]+", m["what"].lower()) if blockout._TREE.search(w) or w == "tree"}
    unseen_t -= {w for x in seen for w in re.findall(r"[a-z]+", x.lower())}
    if unseen_t:
        alts = "|".join(sorted(unseen_t | {"tree"}))
        look = re.sub(rf"\s+(?:under|beneath|below|behind|beside|next to|near|by|in front of|against|around|in the shade of)\s+"
                      rf"(?:the|a|an|its)\s+(?:[\w-]+\s+){{0,3}}?(?:{alts})(?:\s+trees?)?s?\b", "", look, flags=re.I)
    inn =set().union(*(_heads(x) for x in seen)) if seen else set()
    out_ = set().union(*(_heads(m["what"]) for m in marks if m["what"] not in seen)) - inn if marks else set()
    # a word that only says what kind an unseen thing is, and that names part of a thing in view, is no sign of it: the
    # kitchen's "rice bin" behind the camera took "rice straw and firewood are heaped in a corner" out of the hearth's view
    last = {w.rstrip("s") for m in marks if m["what"] not in seen
            for w in re.findall(r"[a-z]+", re.split(r"\b(?:with|of|on|around|along|beside|under|in|near|by|behind|across|at|to|from|over|against|into)\b",
                                                    m["what"].lower())[0])[-1:]}
    out_ -= {w.rstrip("s") for x in seen for w in re.findall(r"[a-z]+", x.lower())} - last
    if not out_:
        return look
    has = lambda text, nouns: any(re.search(rf"\b{n}s?\b", text.lower()) for n in nouns)   # noqa: E731
    kept = []
    for s in re.split(r"(?<=[.!?])\s+", look.strip()):
        if not has(s, out_):
            kept.append(s)
            continue
        if not has(s, inn):
            continue
        # a clause about what is out of view (the first thing it names) goes, with the words describing it after it ("a
        # tall round haystack, a thick column of packed straw, ..."), up to the next clause about what is in view: "a
        # woven-bamboo gate in a bamboo hedge" put a gate at the kitchen door of a view that sees the hedge only
        parts, dropping = [], False
        # (and at a semicolon: the kitchen's "...; a low bright doorway looks out onto the courtyard" stayed in the view
        # of the hearth, the doorway behind the camera)
        for x in re.split(r",\s+|;\s+|\s+(?=(?:in front of|beside|next to|with|and an?)\b)", s.rstrip(". ")):
            first = _first_named(x, out_ | inn)
            if first in out_:
                dropping = True
            elif first or not dropping:
                parts.append(x)
                dropping = False
        if parts:
            text = re.sub(r"^(?:and|with)\s+", "", ", ".join(parts).rstrip(","))
            kept.append(text[:1].upper() + text[1:] + ".")
    return " ".join(kept)


def _first_named(text: str, nouns: set[str]) -> str:
    """Which of `nouns` the text names first ('' for none). A noun that only says what kind the next one is does not
    count: "a narrow wall shelf holds the lamp" is about the shelf - read as about the wall in view, the shelf stayed in
    the look of the view to the door and the lamp was drawn by the door (Bà Nhung's room, Tập 4)."""
    low = text.lower()
    alts = "|".join(map(re.escape, nouns))
    at = [(m.start(), n) for n in nouns for m in re.finditer(rf"\b{n}s?\b", low)
          if not re.match(rf"(?:{alts})s?\b", low[m.end():].lstrip())]
    return min(at)[1] if at else ""


def same_view(a: Path, b: Path, limit: float = 24.0) -> bool:
    """Two pictures of one view (a small grey thumbnail differs by less than `limit` of 255 on average). Tập 4: copies
    of the reference came out at 19 and 21, truly other views at 25-52."""
    from PIL import Image, ImageChops, ImageStat

    try:
        x, y = (Image.open(p).convert("L").resize((48, 27)) for p in (a, b))
    except OSError:
        return False
    return ImageStat.Stat(ImageChops.difference(x, y)).mean[0] < limit


def turned_from(plan: dict | None, a: str, b: str) -> float:
    """How many degrees the camera of angle `a` looks away from that of angle `b` in a floor plan (0 when unknown)."""
    cams = (plan or {}).get("cams") or {}
    if a not in cams or b not in cams:
        return 0.0
    x, y = cams[a], cams[b]
    d = math.degrees(math.atan2(x["to_y"] - x["y"], x["to_x"] - x["x"]) - math.atan2(y["to_y"] - y["y"], y["to_x"] - y["x"]))
    return abs((d + 180) % 360 - 180)


OVERHEAD = 1.8   # a landmark this high off the ground (a roof, an awning) is above a camera standing under it


def outside_room(plan: dict | None, angle: str) -> bool:
    """A room's camera standing outside it: off the plan's floor, or with a wall (a dividing landmark at least 2 m high)
    between it and the middle of the room (the pub's 'from the quay' camera, in front of its front wall)."""
    cam = ((plan or {}).get("cams") or {}).get(angle)
    if not (plan or {}).get("indoor") or not cam:
        return False
    size = float(plan.get("size") or 0)
    x, y = float(cam["x"]), float(cam["y"])
    if size and not (0 <= x <= size and 0 <= y <= size):
        return True
    mid = size / 2
    walls = [m for m in plan.get("landmarks") or [] if m.get("divides") and float(m.get("h") or 0) >= 2]
    for i in range(1, 50):
        px, py = x + (mid - x) * i / 50, y + (mid - y) * i / 50
        if any(abs(px - float(m["x"])) <= float(m.get("w") or 0) / 2 and abs(py - float(m["y"])) <= max(float(m.get("d") or 0), .2) / 2
               for m in walls):
            return True
    return False


def under(m: dict, cam: dict) -> bool:
    """The camera stands on (or in) this landmark's footprint."""
    return abs(float(cam["x"]) - float(m["x"])) < float(m.get("w") or 0) / 2 and abs(float(cam["y"]) - float(m["y"])) < float(m.get("d") or 0) / 2


def shared_standing(plan: dict | None, a: str, b: str) -> list[str]:
    """The standing landmarks (a building, a pillar, a pen - not the floor, the yard's bricks or a mat) that the cameras
    of angles `a` and `b` both see on the floor plan."""
    cams = (plan or {}).get("cams") or {}
    if a not in cams or b not in cams:
        return []
    # (not one a camera stands on: from the old woman's bed looking at the door, the bed is under the camera, and the
    # reference of the bed seen from the door was copied - Tập 4 scenes 59-64 then had her sitting on the floor)
    tall = {m["what"] for m in plan.get("landmarks") or [] if float(m.get("h") or 0) >= .3 and not any(under(m, cams[k]) for k in (a, b))}
    seen = [{t["what"] for t in floorplan.frame(plan, cams[k], {"frame": "wide"}, [], [], 1216 / 832)["things"]} & tall for k in (a, b)]
    return sorted(seen[0] & seen[1])


def place_blockout(sb: dict, place: str, angle: str, plate_file: Path, depth: bool = False) -> Path | None:
    """The angle's 3D blockout (blockout.angle_job) beside its plate, None without Blender or a plan camera. depth: its
    depth too, beside it (plate_depth)."""
    from . import blockout

    try:
        job = blockout.angle_job(sb, place, angle, 1216, 832, plate_file.with_name(plate_file.stem + ".blockout.png"))
        if job and depth:
            job["depth_out"] = str(plate_depth(plate_file))
        return next(iter(blockout.render([job] if job else [])), None)
    except (OSError, ValueError, KeyError, TypeError) as e:   # noqa: F841 - drawn from the plan's words and boxes then
        return None


def plate_depth(plate_file: Path) -> Path:
    """Where a plate's 3D depth is kept (place_blockout(depth=True))."""
    return plate_file.with_name(plate_file.stem + ".blockout_depth.png")


ON_3D_TRIES = 3   # a cut-out plate drawn on its 3D's depth until it keeps the layout (cutout_scene.layout_fit)
# the depth ControlNet's strength for a plate. Tried on the tea stall from the road, two seeds each (2026-12-11): 0.6
# drew a hut of its own; 0.75-0.85 a finished stall with its roof, posts and counter where the 3D has them; 1.0 a
# blurred copy of the depth itself (the picture check rejected it as unfinished)
PLATE_DEPTH = .85
# how much Klein paints it again (the channel's look): none. At 0.55 it drew its own stall again; at 0.4 (FLUX 3 Klein
# distilled, 4 steps) it left a blurred unfinished picture. Z-Image draws in the channel's style words well enough
PLATE_REPAINT = 0.0


def _draw_on_3d(ch: dict, sb: dict, prompt: str, depth: Path, refs: list[Path], out: Path, log, what: str) -> float | None:
    """A place picture for the cut-out way, drawn on its 3D's depth (Z-Image Turbo with the Fun ControlNet Union: the
    layout where the 3D has it), then painted again by FLUX 3 Klein (denoise 0.55) in the channel's look, with the
    place's first picture for its materials. The cut-out way stands its people in that 3D: a plate drawn from the 3D
    as a loose reference drew its own layout (Tập 5 demo, along the counter: a short counter across the frame where the
    3D's runs away from the camera; Bà Tư, at the 3D counter's middle, stood at the drawn one's corner). Drawn again
    (another seed) while its depth agrees with the 3D's less than cutout_scene.LAYOUT_FIT; returns the agreement."""
    from . import cutout_scene, jobs
    from .pipeline import images, rigdraw

    cfg = ch["config"]
    # the period look in words: Z-Image takes no reference picture, and the tea stall looking west, without it, had a
    # red American barn across the road (2026-12-11)
    full = jobs._full_prompt(cfg, prompt, sb, era=True, people=False)
    best, fit = None, None
    for k in range(ON_3D_TRIES):
        seed = 4242 + 977 * k
        tmp, got = out.with_suffix(".ctl.png"), out.with_suffix(f".try{k}.png")
        with images.drawing_on():
            rigdraw.control(None, depth, full, 1216, 832, seed, tmp, strength=PLATE_DEPTH)
            if PLATE_REPAINT > 0:
                rigdraw.repaint(tmp, full, refs, 1216, 832, seed, got, denoise=PLATE_REPAINT)
            else:
                tmp.replace(got)
        tmp.unlink(missing_ok=True)
        f = cutout_scene.layout_fit(got, depth)
        log(f"{what}: vẽ theo 3D lần {k + 1}, khớp bố cục {f if f is None else round(f, 2)}.")
        if best is None or (f or 0) > (fit or 0):
            if best:
                best.unlink(missing_ok=True)
            best, fit = got, f
        else:
            got.unlink(missing_ok=True)
        if f is None or f >= cutout_scene.LAYOUT_FIT:
            break
    best.replace(out)
    return fit


def state_plates(sb: dict) -> dict[tuple[str, str, tuple[str, ...], str], list[int]]:
    """Each place picture the story's changes call for: (place, angle, the landmarks torn down by then, the hour:
    'night', 'dusk' or '') -> its scenes. The torn-down ones come first: an hour's picture of a changed place is drawn
    from the changed place."""
    out: dict[tuple[str, str, tuple[str, ...], str], list[int]] = {}
    for i, sc in enumerate(sb.get("scenes") or []):
        gone = tuple(sorted((sc.get("staged") or {}).get("torn") or []))
        hour = hour_of(sc)
        if (gone or hour) and "|" in (sc.get("setup") or "") and (sc.get("shot") or "") not in ("hands", "object"):
            place, angle = sc["setup"].split("|", 1)
            if gone and hour:   # (its day picture first)
                out.setdefault((place, angle, gone, ""), [])
            out.setdefault((place, angle, gone, hour), []).append(i)
    return dict(sorted(out.items(), key=lambda kv: (bool(kv[0][3]), kv[0][:3])))


HOUR_LOOK = {
    # positive words only (CFG 1), and no lamp drawn into the place: a scene's own lamp is where its words put it (Tập 4
    # scene 67 was rejected for a second lit lamp copied from the place picture)
    "night": {"in": "at night: the room in deep shadow, its walls and floor lit only by a dim warm amber glow from low on "
                    "one side, the window and door openings dark blue-black night",
              "out": "at night: a deep blue-black night sky, the place lit only by faint cold moonlight, dark shapes and "
                     "long soft shadows, the house's openings dark"},
    "dusk": {"in": "at dusk: the room dim and grey, cool fading light at the window and door openings, deep shadows in the "
                   "corners",
             "out": "at dusk: a fading grey-violet sky low over the place, dim cool light, long soft shadows, colours muted"},
}


def _where(pic: Path, gone, hint: list[float]) -> list[float] | None:
    """[left, top, right, bottom] (parts of the width and height) of the pulled-down things in a place picture, as the AI
    sees them; None when it cannot say or finds nothing."""
    from .pipeline import script

    what = " and the ".join(gone)
    schema = {"type": "object", "properties": {"found": {"type": "boolean"}, "left": {"type": "number"}, "top": {"type": "number"},
                                               "right": {"type": "number"}, "bottom": {"type": "number"}},
              "required": ["found", "left", "top", "right", "bottom"]}
    try:
        out = script._ask(
            "You locate one thing in an illustration. Answer with the tightest box around ALL of it - every post, rail, "
            "gate, net, nest and animal that belongs to it - as parts of the picture's width and height (0 = left or top "
            "edge, 1 = right or bottom edge). Nothing else around it: not the hedge, the house, the trees or the rows.",
            f"Where is the {what} in this picture? A rough 3D layout puts it near left {hint[0]:.2f}, top {hint[1]:.2f}, "
            f"right {hint[2]:.2f}, bottom {hint[3]:.2f}, but the picture may have it a little elsewhere: look at the picture. "
            "found = false if it is not in the picture at all.", schema, max_tokens=2000, images=[pic])
    except Exception:  # noqa: BLE001 - no AI now: the layout's box
        return None
    box = [float(out.get(k) or 0) for k in ("left", "top", "right", "bottom")]
    if not out.get("found") or not (0 <= box[0] < box[2] <= 1 and 0 <= box[1] < box[3] <= 1):
        return None
    return box


def _painted_out(sb: dict, place: str, angle: str, gone, base: Path, out: Path) -> Path:
    """The built place picture with what was pulled down covered by the ground around it: where it stood is where the
    3D layout of the place changes once it is gone (rendered with and without it), widened a little; that area is
    filled with the earth's own colour (the brown around it, not the green rows or hedges), with grain, its edges
    feathered. Returns `out` (or `base` when the layouts show no change)."""
    import random
    import statistics

    from PIL import Image, ImageChops, ImageDraw, ImageFilter

    from . import blockout

    pic = Image.open(base).convert("RGB")
    w, h = pic.size
    with_it = out.with_name(out.stem + ".with.png")
    without = out.with_name(out.stem + ".without.png")
    jobs_ = [j for j in (blockout.angle_job(sb, place, angle, w, h, with_it), blockout.angle_job(sb, place, angle, w, h, without, tuple(gone))) if j]
    if len(jobs_) < 2:
        return base
    blockout.render(jobs_)
    if not (with_it.exists() and without.exists()):
        return base
    diff = ImageChops.difference(Image.open(with_it).convert("RGB").resize((w, h)), Image.open(without).convert("RGB").resize((w, h)))
    box = diff.convert("L").point(lambda v: 255 if v > 24 else 0).getbbox()
    for x in (with_it, without):
        x.unlink(missing_ok=True)
    if not box:
        return base
    # the picture was drawn FROM the layout, not on it: the pen stood a little apart from where the layout has it (the
    # back door view's patch missed half of it, the hedge view's covered the house). The AI finds it in the picture
    # itself, told roughly where the layout puts it; the layout's own box only when it cannot
    seen = _where(base, gone, [box[0] / w, box[1] / h, box[2] / w, box[3] / h])
    if seen:
        box = (int(seen[0] * w), int(seen[1] * h), int(seen[2] * w), int(seen[3] * h))
    mx, my = int((box[2] - box[0]) * .04) + 6, int((box[3] - box[1]) * .05) + 6
    x0, y0, x1, y1 = max(0, box[0] - mx), max(0, box[1] - my), min(w, box[2] + mx), min(h, box[3] + my)
    px = pic.load()
    ring = [px[x, y] for y in range(y0, min(h, y1 + 40), 3) for x in list(range(max(0, x0 - 60), x0)) + list(range(x1, min(w, x1 + 60)))]
    ring += [px[x, y] for y in range(y1, min(h, y1 + 25)) for x in range(x0, x1, 3)]
    earth = [c for c in ring if c[0] > c[1] + 8 and c[0] < 200] or ring
    if not earth:
        return base
    col = tuple(int(statistics.median(c[k] for c in earth)) for k in range(3))
    fill = Image.new("RGB", (w, h), col)
    fp, rnd = fill.load(), random.Random(1)
    for y in range(y0, y1):
        for x in range(x0, x1):
            n = rnd.randint(-18, 18)
            fp[x, y] = tuple(max(0, min(255, col[k] + n)) for k in range(3))
    mask = Image.new("L", (w, h), 0)
    ImageDraw.Draw(mask).rectangle((x0, y0, x1, y1), fill=255)
    Image.composite(fill.filter(ImageFilter.GaussianBlur(1.2)), pic, mask.filter(ImageFilter.GaussianBlur(8))).save(out)
    return out


def draw_state_plates(ch: dict, sb: dict, log, check=lambda: None) -> list[dict]:
    """The place as the story has left it and in the hour of its scenes, from each angle a scene looks from (the owner,
    2026-12-08: "khi dựng địa điểm ban đầu thì dựng cả địa điểm trong tình trạng thay đổi nếu có"). Drawn from the place
    as built (or as changed, for an hour of a changed place), from the same camera, with the 3D layout of what still
    stands: the same buildings and trees, the torn-down landmarks' ground bare, the light of the hour. Returns the
    pictures drawn."""
    from .pipeline import images
    from .threads import Pool

    cid = ch["id"]
    plans = (sb.get("sets") or {}).get("plans") or {}

    def one(item) -> list[dict]:
        (place, angle, gone, hour), idx = item
        f = plate(cid, place, angle, gone, hour)
        base = plate(cid, place, angle, gone) if hour and gone else plate(cid, place, angle)
        if f.exists() or not base.exists():
            return []
        check()
        view = (((library(cid)["places"].get(place) or {}).get("angles") or {}).get(angle) or {}).get("view", "")
        ref = base
        if gone and not hour:
            # what is pulled down is painted out of the built picture first (where it stood found by the 3D layout with
            # and without it), then that picture is drawn again: given the picture with the pen in it and words saying
            # bare ground, the model drew the pen again (Tập 4's back door view); given the 3D layout as well, the bamboo
            # hedge drawn as grey boxes came out as plastered walls (the gable view). Neither is given any more.
            try:
                ref = _painted_out(sb, place, angle, gone, base, f.with_name(f.stem + ".cleaned.png"))
            except (OSError, ValueError, KeyError, TypeError):
                ref = base
        head = "The reference image is "
        if hour:
            light = HOUR_LOOK[hour]["in" if (plans.get(place) or {}).get("indoor") else "out"]
            prompt = (f"{head}this same place from this same camera: draw it again exactly - the same buildings, walls, "
                      f"furniture, trees, materials and drawing style, each thing where it stands - {light}. "
                      "A deserted, quiet, empty place.")
            what = {"night": "ban đêm", "dusk": "lúc chập tối"}[hour]
        else:
            # positive words only (CFG 1): what the ground there IS, not what is missing
            prompt = (f"{head}this same place from this same camera: draw it again exactly - the same buildings, hedges, "
                      f"trees, materials, colours, light and drawing style, each thing where it stands. The plain smeared "
                      "patch is bare, flat, trampled earth with a little scattered straw, open and empty. A deserted, "
                      "quiet, empty place.")
            what = f"sau khi {', '.join(gone)} bị dỡ"
        _gen(ch, sb, prompt, 1216, 832, f, refs=[ref], people=False)
        log(f"Vẽ {place} - góc {view or angle} {what}" + (f" (cảnh {', '.join(str(i + 1) for i in idx[:8])})." if idx else "."))
        return [{"place": place, "angle": angle, "gone": list(gone), "hour": hour, "file": f, "scenes": idx}]

    # drawn side by side, one per lent machine (2026-12-18: Wattenbüll's 33 night and dusk plates went one by one on the
    # 5070 while the 4090 waited); a changed place at an hour is drawn from that changed place, so those come second
    items = list(state_plates(sb).items())
    try:
        n = max(1, min(4, images.helper_slots()))
    except Exception:  # noqa: BLE001
        n = 1
    new = []
    with Pool(n) as ex:
        for group in ([x for x in items if not (x[0][2] and x[0][3])], [x for x in items if x[0][2] and x[0][3]]):
            new += [r for got in ex.map(one, group) for r in got]
    return new


def ref_texts(ch: dict, sb: dict, names: list[str]) -> list[tuple[str, str]]:
    """[(key, what the picture must look like)] of the reference pictures still to be drawn for this episode: the
    characters `names` whose sheets are not approved, the places' angles and the objects not approved - what the
    director writes tests for (app/scenetests.py)."""
    cid = ch["id"]
    lib = library(cid)
    out = []
    for name in names:
        who = cast.find(cid, name)
        if who and not who.get("sheet_ok") and who.get("look"):
            out.append((f"cast:{name}", f"{name}: {who['look']}"))
    plan = sb.get("sets") or {}
    for p in plan.get("places") or []:
        done = (lib["places"].get(p["name"]) or {}).get("angles") or {}
        for a in p.get("angles") or []:
            if a.get("scenes") and not (done.get(a["id"]) or {}).get("ok"):
                out.append((f"place:{p['name']}|{a['id']}", f"{p['name']}: {p.get('look', '')} Seen from {a.get('view', '')}."))
    for o in plan.get("objects") or []:
        if not (lib["objects"].get(o["name"]) or {}).get("ok"):
            out.append((f"object:{o['name']}", f"{o['name']}: {o.get('look', '')}"))
    return out


def _ref_fault(ch: dict, sb: dict, f: Path, key: str, text: str, intended: str, log) -> str:
    """A place or object picture just drawn, checked like a scene's picture - the usual list, and the director's tests
    for it. Returns what must change ('' when it passed or could not be checked)."""
    from . import scenetests
    from .pipeline import script

    if not (config.get("image_qa") and script.has_key()):
        return ""
    try:
        ok, problem, _ = script.check_image_scored(f, {"image_prompt": intended, "narration": f"Reference picture of {text}",
                                                       "tests_image": scenetests.for_set(sb, key, text)})
    except llm.QuotaError:
        raise
    except Exception as e:  # noqa: BLE001 - the owner looks at it anyway
        log(f"Chưa soát được ảnh mẫu {key.split(':', 1)[-1]} ({str(e)[:100]}).")
        return ""
    return "" if ok else (problem or "redraw it as described")


def draw_places(ch: dict, sb: dict, log, check=lambda: None) -> list[dict]:
    """The planned places from their camera positions, and the main objects: what the library has approved is taken
    as it is; the rest drawn into the library (not approved yet). Returns the new items (to be shown to the owner)."""
    from . import rig

    import threading

    from .pipeline import images
    from .threads import Pool

    cid = ch["id"]
    lib = library(cid)
    sets = sb.get("sets") or {}
    lock = threading.Lock()   # the places are drawn side by side (one per lent machine): one writer of the library at a time

    def keep() -> None:
        with lock:
            save_library(cid, lib)

    def one_place(p: dict) -> list[dict]:
        mine = []
        with lock:
            entry = lib["places"].setdefault(p["name"], {"look": p["look"], "angles": {}})
            if not entry.get("ok_any"):
                entry["look"] = p["look"]
        first_id = next((a for a, x in entry["angles"].items() if x.get("ok") and plate(cid, p["name"], a).exists()), None)
        first = plate(cid, p["name"], first_id) if first_id else None
        fp = (sets.get("plans") or {}).get(p["name"])
        main = main_angle(sb, p["name"]) if one_view(ch.get("config") or {}) else None
        for a in p["angles"]:
            if main and a["id"] != main:   # one master picture per place: the video model turns the camera
                continue
            have = entry["angles"].get(a["id"]) or {}
            f = plate(cid, p["name"], a["id"])
            if have.get("ok") and f.exists():
                continue
            if not a.get("scenes"):
                # no scene is taken from it: a camera made for a staging that was later changed (Tập 4, 2026-12-08: 12
                # of 50 angles - the courtyard looking north-west, the kitchen looking south - would have been drawn
                # for nothing)
                continue
            if not f.exists():
                check()
                fix = f" Important: {have['fix']}." if have.get("fix") else ""
                table = plate_boxes(sets, p["name"], a["id"], (1216, 832))
                # a camera turned round from the reference's, seeing nothing standing that the reference shows: given the
                # reference, the model drew its house again (Tập 4: "from the veranda" showed the veranda's house, the
                # room seen from the bed and the kitchen seen from the hearth were the first views copied). Those are
                # drawn from the plan's words and boxes alone; a turned view that shares a pillar or the duck pen with
                # the reference keeps it (it came out right)
                # a camera of a room standing outside its walls (the pub seen from the quay, Wattenbüll 2026-12-18): told
                # it stood inside the closed room, with the room's own look, it drew the bar room
                outside = outside_room(fp, a["id"])
                ref = first if first and not outside and (turned_from(fp, a["id"], first_id) < 100 or shared_standing(fp, a["id"], first_id)) else None
                # the look less what this camera does not see (the house drawn into the view out to the gate, Tập 4)
                seen = [t["what"] for t in plate_view(sets, p["name"], a["id"], (1216, 832))]
                look = look_for_view(entry["look"], fp, seen) if fp and seen else entry["look"]
                if outside:   # the room's look is its inside: from out here only its outer front shows
                    look = f"The outside of {p['name']}, seen from the open air: {a['view']}." + (f" In view: {'; '.join(seen)}." if seen else "")
                # the place built in 3D from its plan and seen from this angle's camera (blockout.py): the model keeps
                # where the house, the fences and the haystack stand (Tập 4: the yard's fences drawn at the kitchen door
                # and against the house from the plan's words and boxes alone; with the blockout, where the plan has them)
                on3d = rig.cutout(ch.get("config") or {})
                bo = place_blockout(sb, p["name"], a["id"], f, depth=on3d)
                if bo and ref and buildings_seen(fp, first_id) - buildings_seen(fp, a["id"]):
                    # the 3D view gives the layout; a reference showing a building this camera does not see brought it
                    # in anyway (the courtyard toward the kitchen: the veranda's house drawn as a second hut, Tập 4)
                    ref = None
                if bo:
                    # (no "building, roof" for a view without one: named, a house was drawn into the courtyard's view of
                    # its hedge, Tập 4)
                    # (and none of the yard's words for a room: Bà Nhung's room looking west at its plain wall and side
                    # door was drawn twice as a house front outside, weeds at its foot, Tập 4)
                    # (no "bed" in it: named for every room, a bed was drawn into the pub and up the tower stairs, 2026-12-18)
                    kinds = ("the outer wall, its door and its windows" if outside
                             else "every wall, doorway, window and piece of furniture of the room" if (fp or {}).get("indoor")
                             else "every building, roof, fence, hedge, haystack and well" if buildings_seen(fp, a["id"])
                             else "every fence, hedge, haystack, tree and well")
                    head = (f"Image 1 is a rough grey-box 3D model of {p['name']} seen from this exact camera ({a['view']}). "
                            f"Keep the layout, the perspective and the place and size of {kinds} exactly as in image 1; draw "
                            "them as the real things, finished. "
                            + ("Image 2 shows this same place from another side: the same buildings, materials and colours. " if ref else ""))
                elif ref:
                    head = (f"The reference image shows {p['name']} from another side: draw this SAME place - same buildings, "
                            f"materials and colours - from THIS camera position: {a['view']}. ")
                else:
                    head = f"{p['name']}, {a['view']}: "
                prompt = f"{head}{look} A deserted, quiet, empty place, {'' if bo or ref else 'eye-level, '}clear daylight.{fix}"
                on_ = [m["what"] for m in (fp or {}).get("landmarks") or [] if float(m.get("h") or 0) >= .3 and (fp or {}).get("cams", {}).get(a["id"])
                       and under(m, fp["cams"][a["id"]])]
                if outside:
                    prompt += (" Seen from OUTSIDE in the open air, the camera standing in front of the building: its outer "
                               "front wall with the door and the windows across the back of the picture, the sky above it.")
                elif (fp or {}).get("indoor"):   # the kitchen's two views were the hut drawn from outside in a field (Tập 4, 85-89)
                    # positive words only (the models sample at CFG 1: "never the building seen from outside" names it).
                    # Bà Nhung's room seen north-west was drawn as a porch corner open to the yard (Tập 4, 2026-12-07)
                    prompt += (" Seen from INSIDE the closed room, the camera standing in it: solid walls close on the left, "
                               "on the right and behind what it looks at, meeting in the room's corners, the dark underside "
                               "of the roof above; daylight comes in only through the small window and the doorway.")
                if on_:   # seen from the bed: its near edge only, the room in front
                    prompt += f" The camera is on the {on_[0]}: only its near edge shows, along the bottom of the picture."
                cam = (fp or {}).get("cams", {}).get(a["id"])
                over = [m["what"] for m in (fp or {}).get("landmarks") or [] if cam and under(m, cam) and float(m.get("z") or 0) >= OVERHEAD]
                if over:   # the camera under the stall's roof, looking out: the roof was drawn as a hut standing in front
                    # of the camera, three times (Tập 5's tea stall looking west, 2026-12-11)
                    prompt += (f" The camera stands under the {over[0]}, looking out: only its underside and its front edge show, "
                               "across the top of the picture; below it, the open view out.")
                bs = sorted(set(buildings_seen(fp, a["id"])) - set(over)) if bo and not (fp or {}).get("indoor") else []
                if bs:   # how many buildings: the courtyard toward the kitchen got a second hut beside the one the 3D
                    # view had, twice (Tập 4); said positively - the models sample at CFG 1
                    prompt += (f" The only building in this picture is the {bs[0]}." if len(bs) == 1 else
                               " The only buildings in this picture are the " + ", the ".join(bs) + ".")
                    for b in bs:   # a building that is a place of its own looks as that place says it does
                        prompt += building_look(sets, p["name"], b)
                elif bo and not (fp or {}).get("indoor"):
                    # no building in view: what closes the far side, said - the courtyard looking south-east at the
                    # hedge got a house drawn in front of it (Tập 4)
                    far = far_side(fp, a["id"])
                    if far:
                        prompt += f" The far side of this picture is only the {far} with the open sky above it."
                # drawn on the 3D's depth, the depth says where things stand: no table of them (Z-Image writes words it
                # is given - the tea stall looking west came with "palm-thatch roof ..." lettered over the road, 2026-12-11)
                on_depth = f"{prompt.replace(head, p['name'] + ', ' + a['view'] + ': ')}"
                if table:   # the floor plan seen from this camera: where each building and landmark stands in the frame
                    prompt += " Where each thing stands in this picture: " + table
                if on3d and bo and plate_depth(f).exists():
                    _draw_on_3d(ch, sb, on_depth, plate_depth(f), [first] if first else [], f,
                                log, f"Địa điểm {p['name']} - góc {a['view_vi'] or a['view']}")
                else:
                    _gen(ch, sb, prompt, 1216, 832, f, refs=([bo] if bo else []) + ([ref] if ref else []) or None, people=False)
                if not (on3d and bo) and ref and same_view(ref, f):   # the reference copied (Tập 4: both courtyard angles one picture)
                    _gen(ch, sb, prompt.replace(head, (head.split("Image 2")[0] if bo else f"{p['name']} seen from {a['view']}: ")),
                         1216, 832, f, refs=[bo] if bo else None, people=False)
                    log(f"Góc {a['view_vi'] or a['id']} chép y góc đầu: vẽ lại không dùng ảnh mẫu.")
                log(f"Vẽ địa điểm {p['name']} - góc {a['view_vi'] or a['view']}.")
                # what this camera sees on the plan, for the check: a hut, a shed or a big tree the plan does not put in
                # this view is a fault (Tập 5's tea stall, 2026-12-10: the banyan and a straw-roofed shed drawn into
                # nearly every direction, a hut where the open front was)
                standing = (f" Standing in this view, from the place's floor plan: {'; '.join(seen)}. A building, hut, shed, "
                            "roofed structure or big tree that is none of these is a fault." if seen and fp and not fp.get("indoor") else "")
                bad = _ref_fault(ch, sb, f, f"place:{p['name']}|{a['id']}", f"{p['name']}: {p.get('look', '')} Seen from {a.get('view', '')}.{standing}", prompt, log)
                if bad:   # the usual list or the director's tests failed: drawn once more with what must change
                    log(f"Ảnh địa điểm {p['name']} - góc {a['view_vi'] or a['view']} chưa đạt ({bad[:160]}): vẽ lại.")
                    if on3d and bo and plate_depth(f).exists():
                        _draw_on_3d(ch, sb, f"{on_depth} Important: {bad}.", plate_depth(f),
                                    [first] if first and first != f else [], f, log, f"Địa điểm {p['name']} - góc {a['view_vi'] or a['view']}")
                    else:
                        _gen(ch, sb, f"{prompt} Important: {bad}.", 1216, 832, f, refs=([bo] if bo else []) + ([ref] if ref else []) or None, people=False)
            first, first_id = first or f, first_id or a["id"]
            with lock:
                entry["angles"][a["id"]] = {**have, "view": a["view"], "view_vi": a["view_vi"], "ok": False, "at": time.time()}
            mine.append({"kind": "place", "place": p["name"], "angle": a["id"], "file": f, "title": f"{p['name']} - {a['view_vi'] or a['view']}",
                         "scenes": a["scenes"]})
        keep()
        return mine

    def one_object(o: dict) -> list[dict]:
        have = lib["objects"].get(o["name"]) or {}
        f = thing(cid, o["name"])
        if have.get("ok") and f.exists():
            if o.get("size") and not have.get("size"):   # an approved object of before the sizes: its size is added
                with lock:
                    lib["objects"][o["name"]] = {**have, "size": o["size"]}
                keep()
            return []
        if not f.exists():
            check()
            fix = f" Important: {have['fix']}." if have.get("fix") else ""
            # positive words only: the drawing models sample at CFG 1 and draw what is named, "no hands" included (a
            # stake was drawn held in a hand twice, the second time from "remove the hand", 2026-12-06)
            words = (f"Catalogue illustration of a single object lying alone on a plain light grey studio background: "
                     f"{o['look']}. The whole object, centred, isolated, soft even light, a still life.{fix}")
            _gen(ch, sb, words, 1024, 1024, f, people=False, plain=True)
            log(f"Vẽ đồ vật chính: {o['name_vi']}.")
            bad = _ref_fault(ch, sb, f, f"object:{o['name']}", f"{o['name']}: {o.get('look', '')}", words, log)
            if bad:   # the usual list or the director's tests failed: drawn once more with what must change
                log(f"Ảnh đồ vật {o['name_vi']} chưa đạt ({bad[:160]}): vẽ lại.")
                _gen(ch, sb, f"{words} Important: {bad}.", 1024, 1024, f, people=False, plain=True)
        with lock:
            lib["objects"][o["name"]] = {**have, "look": o["look"], "name_vi": o["name_vi"], "ok": False, "at": time.time(),
                                         **({"size": o["size"]} if o.get("size") else {})}
        keep()
        return [{"kind": "object", "name": o["name"], "file": f, "title": o["name_vi"], "scenes": o["scenes"]}]

    # each machine lent for pictures draws a place of its own (the angles of one place stay in turn: the later ones are
    # drawn from the first); 2026-12-18 the 4090 sat idle while the 5070 drew Wattenbüll's 13 places one by one
    try:
        n = max(1, min(4, images.helper_slots()))
    except Exception:  # noqa: BLE001
        n = 1
    with Pool(n) as ex:
        futs = [ex.submit(one_place, p) for p in sets.get("places") or []] + [ex.submit(one_object, o) for o in sets.get("objects") or []]
        return [x for fu in futs for x in fu.result()]


def approve(ch: dict, sb: dict, names: list[str] | None = None, keys: set[str] | None = None) -> None:
    """The owner approved: the characters' sets (names) or the episode's places and objects (names None) are kept for
    the channel and reused by later episodes."""
    cid = ch["id"]
    if names is not None:
        people = cast.load(cid)
        for c in people:
            if c["name"] in names and all(pic(cid, c["name"], v).exists() for v in VIEWS):
                c["sheet_ok"] = RULES
        cast.save(cid, people)
        return
    lib = library(cid)
    for p in (sb.get("sets") or {}).get("places") or []:
        e = lib["places"].get(p["name"]) or {}
        for a in p["angles"]:
            if keys is not None and f"place:{p['name']}|{a['id']}" not in keys:   # only what the owner was shown
                continue
            if a["id"] in (e.get("angles") or {}) and plate(cid, p["name"], a["id"]).exists():
                e["angles"][a["id"]].update(ok=True)
                e["ok_any"] = True
    for o in (sb.get("sets") or {}).get("objects") or []:
        if (keys is None or f"object:{o['name']}" in keys) and o["name"] in lib["objects"] and thing(cid, o["name"]).exists():
            lib["objects"][o["name"]]["ok"] = True
    save_library(cid, lib)


def note_place(ch: dict, kind: str, key: str, note: str) -> None:
    """An owner's note on a place picture (key 'place|angle') or an object (key name): drawn again with it."""
    from . import flowdraw

    cid = ch["id"]
    # a note that only takes something out is done by erasing it from the picture itself (app/erase_note.py): drawn
    # again from a reference the model kept the far second tower whatever the words said (Wattenbüll, 2026-12-18)
    pic = plate(cid, *key.split("|", 1)) if kind == "place" and "|" in key else thing(cid, key) if kind != "place" else None
    if pic is not None and pic.exists() and not flowdraw.on(ch.get("config") or {}):
        from . import erase_note

        if erase_note.apply(pic, note) is None:
            for g in pic.parent.glob(f"{pic.stem}__*.png"):   # its night and changed pictures: drawn again from it
                g.unlink(missing_ok=True)
            return
    # (Flow's Nano Banana reads the owner's Vietnamese as it is: no Claude call to translate it)
    if not note.isascii() and not flowdraw.on(ch.get("config") or {}):   # the picture model reads English: the owner's words are put into a painter's instruction
        from .pipeline import script

        try:
            note = str(script._ask("You translate an owner's correction of a reference picture into one short English instruction for an image "
                                   "model. The model draws every thing a sentence names, even after 'no' or 'without' or 'remove': describe "
                                   "only what the picture SHOULD show, in positive words, and never name what must go (not 'remove the "
                                   "hand' but 'the stake alone, lying on a plain background').",
                                   note, {"type": "object", "properties": {"text": {"type": "string"}}, "required": ["text"], "additionalProperties": False},
                                   max_tokens=300).get("text") or note)
        except llm.QuotaError:
            raise
        except Exception:  # noqa: BLE001 - drawn with the owner's own words
            pass
    lib = library(cid)
    if kind == "place":
        place, angle = key.split("|", 1)
        a = ((lib["places"].get(place) or {}).get("angles") or {}).get(angle)
        if a is not None:
            a["fix"] = note
        f = plate(cid, place, angle)
        f.unlink(missing_ok=True)
        # its night, dusk and changed pictures were drawn from the faulty one: drawn again from the new (Wattenbüll,
        # 2026-12-18: the pub's night plate kept the beds the owner's note took out of the day picture)
        for g in f.parent.glob(f"{f.stem}__*.png"):
            g.unlink(missing_ok=True)
    else:
        if key in lib["objects"]:
            lib["objects"][key]["fix"] = note
        thing(cid, key).unlink(missing_ok=True)
    save_library(cid, lib)


# --- the scenes, drawn from them -----------------------------------------------------------------------------------
def described_in(cid: int, sb: dict, sc: dict) -> list[str]:
    """The characters the picture's words describe though the scene does not list them in its cast."""
    prompt, listed = words(sc), sc.get("cast") or []   # the words the picture is drawn from (#129: image_prompt was stale)
    seen = [c["name"] for c in cast.load(cid) if c.get("look") and c["name"] not in listed
            and any(len(t) >= 40 and t in prompt for t in (c["look"][:60], (c.get("face") or "")[:60]))]
    # the director rarely copies a look word for word ("a burly, thick-necked 50-year-old man" for Cường): a character
    # of this episode is also known by the age their look gives, when no one else in the episode has that age. Without
    # their face the drawing model gave them the one face it had (Tập 4: a second Thảo, Bà Nhung three times, Cường
    # with another face)
    return seen + [n for n in described(cid, sb, prompt) if n not in seen and n not in listed]


def scene_refs(ch: dict, sb: dict, sc: dict, size: tuple[int, int] | None = None) -> tuple[list[tuple[str, Path]], str]:
    """(labelled references, lead text) for one scene: at most two characters' faces (who speaks first), the place
    from this scene's camera position, one main object; never more than four pictures."""
    cid = ch["id"]
    refs: list[tuple[str, Path]] = []
    as_ = sc.get("cast_as") or {}
    acting = sc.get("acting") or {}
    speak = [w for w in sc.get("speakers") or [] if w in (sc.get("cast") or [])]
    # a character the picture's words describe though the scene does not list them (Huệ standing behind Thảo in Tập 4's
    # scene 6) gets their face too: drawn from words alone she came out as a second Thảo
    # ... but an insert is the hands or the thing alone: nobody else's face (Tập 4 group A, the owner, 2026-12-08)
    seen = [] if close_only(sc) else described_in(cid, sb, sc)
    # the director's blocking names everyone the picture shows: each named one gets their face too
    figs = layout.people(sc.get("layout"))
    seen += [f["who"] for f in figs if not close_only(sc) and f["who"] not in seen and f["who"] not in (sc.get("cast") or []) and cast.find(cid, f["who"])]
    feel = []
    # a view with no face in it (hands at work, an object up close): no portrait and no wide view of the place - given
    # a face and a whole garden for "only the hands", the picture came out as those references pasted together (Tập 4
    # scene 18); the object's own picture is what it needs
    shot = sc.get("shot") or ""
    # - unless the picture's words show a character's face all the same (Tập 4 scene 28: Bà Nhung sits behind the betel
    # box facing the viewer; with no picture of her, a young woman in green was drawn in her place, twice)
    faceless = shot in ("hands", "object") and not seen
    for base in ([] if faceless else list(dict.fromkeys(speak + list(sc.get("cast") or []) + seen))[:3]):
        name = as_.get(base, base)
        who = cast.find(cid, name)
        f = pic(cid, name, "portrait")
        if who and f.exists():
            now = acting.get(base) or acting.get(name) or ""
            refs.append((f"who {who['look'].split(',')[0]} ({base}) is - their face shape, features and hair" + (f"; in THIS scene {base} is {now}" if now else ""), f))
            if now:
                feel.append(f"{base}: {now}")
    # the blocking as stick figures (the channel's "layout_sketch"): how many people and where, before the place and the
    # object, which give way when four pictures are already given
    if (figs or sc.get("things")) and shot != "object" and ch.get("config", {}).get("layout_sketch") and len(refs) < 4:
        w, h = size or (1344, 768)
        f = layout.file_for(figs, w, h, config.DATA / "tmp" / "layouts", sc.get("things"), sc.get("horizon"))
        if f:
            refs.append((layout.describe(figs, sc.get("things"), sc.get("horizon")), f))
    setup = sc.get("setup") or ""
    if setup and shot not in ("hands", "object") and len(refs) < 4:
        place, angle = setup.split("|", 1)
        f = scene_plate(cid, sc)
        view = (((library(cid)["places"].get(place) or {}).get("angles") or {}).get(angle) or {}).get("view", "")
        if f.exists():   # a close view: for the drawing style (scene_boxes)
            refs.append((CLOSE_PLACE.format(place=place) if shot == "close" else f"{place}, the place where this scene happens{lit_by(sc)}, seen {view}", f))
    for t_, f in part_refs(cid, sc):   # the hands or feet of a close view: the character's own (drawn before the scenes)
        if len(refs) < 4:
            refs.append((t_, f))
    for name in props_now(sc):
        f = thing(cid, name)
        if f.exists() and len(refs) < 4:
            refs.append((OBJECT_REF.format(name=name if name.lower().startswith(("the ", "a ", "an ")) else f"the {name}"), f))
            break
    if not refs:
        return [], (HANDS_VIEW + " The scene:" if shot == "hands" and not body_shown(sc) and hands_words(sc) else "")
    # Positive words only. The drawing models sample at CFG 1: "never copy a portrait's framing" and "never add anyone"
    # gave pictures that were the references pasted side by side and the same woman drawn three times (Tập 4, 2026-12-06)
    names = [] if faceless else list(dict.fromkeys(speak + list(sc.get("cast") or []) + seen))[:3]
    lead = ("The reference images show, in order, " + "; ".join(f"({k + 1}) {t}" for k, (t, _) in enumerate(refs)) + ". "
            "Paint ONE single full-frame illustration of the scene below, one continuous view filling the whole frame. "
            + (f"{' and '.join(names)} {'each appear' if len(names) > 1 else 'appears'} exactly once, with the face, features "
               "and hair of their reference and with the expression, gaze, pose, body language and clothes this scene gives "
               "them. " if names else "")
            + ("The setting and the object look as in their references. " if len(refs) > len(feel) else ""))
    if feel:
        lead += "Expressions in this picture: " + "; ".join(feel) + ". "
    if shot == "hands" and not body_shown(sc) and hands_words(sc):
        lead += HANDS_VIEW + " "
    return refs, lead + "The scene:"


# A hands-only view, seen as their owner sees them. Left to itself the model put the arms in from the top edge, as if
# the woman stood across the fence among the ducks, with hands drawn as she would see them: mirrored, thumbs outward
# (Tập 4 scene 18, Klein, 2026-12-07)
def whole_person(sc: dict) -> bool:
    """A hands scene whose words paint its person whole: the owner seen from outside (body_shown), or a prompt that
    opens on a person's full look rather than on hands ('A thin, angular 26-year-old Vietnamese woman ...')."""
    head = (sc.get("image_prompt") or "")[:140]
    return body_shown(sc) or (bool(re.search(r"\d+-year-old", head)) and not re.search(r"hand|finger|palm|forearm|wrist", head[:80].lower()))


def body_shown(sc: dict) -> bool:
    """The scene's own words show the hands' owner from outside (crouching, seen from the chin down): then the owner's-eye
    hands view would add a second pair of hands from the bottom edge (Tập 4 scenes 146, 153, 173)."""
    return bool(re.search(r"\bseen from (the )?(chin|neck|waist|chest|shoulders?|side|front|knees?)\b|\b(crouch|kneel|squat|stoop)",
                          (sc.get("image_prompt") or "").lower()))


HANDS_VIEW = ("The hands are seen the way their owner sees them, from just behind and above: the forearms reach into the "
              "picture from its bottom edge, the left hand on the left and the right hand on the right, each a correct "
              "left or right hand with five fingers.")   # palm up or down is the scene's own (a clip held in an open palm)


POSE_WORDS = {"stand": "standing", "walk": "walking", "sit": "sitting on the ground", "kneel": "kneeling", "crouch": "crouching", "lie": "lying down"}


def pose_words(sc: dict, f: dict) -> str:
    """A figure's pose in words, for someone the blocking seats on nothing named: where the scene's own words seat
    them ("Knut sits at a small square table": sitting at a small square table), plain "sitting" when they say
    nowhere - where someone sits is the director's to say (the staging's `on`, a spec's `on`), never the code's guess. The old
    default "sitting on the ground" put Knut, Merle, Hilde and Jonas on the floor of a German pub and kitchen in about
    50 scenes of #129 (owner 2026-12-18)."""
    if f.get("pose") != "sit":
        return POSE_WORDS[f["pose"]]
    first = str(f.get("who") or "").split()[0] if f.get("who") and f.get("who") != "extra" else ""
    for sent in re.split(r"(?<=[.!?])\s+", words(sc)):
        if first and not re.search(rf"\b{re.escape(first)}\b", sent):
            continue
        m = re.search(r"\b(?:sits?|sitting|seated|kneels?|kneeling)\b\s+(?:[A-Z][\w'-]+\s+){0,3}((?:on|upon|at|by|behind|in)\s+(?:a|an|the|his|her|their)\s+[^,.;]+)", sent)
        if m:
            return f"sitting {m.group(1).strip()}"
        if first:
            break
    return "sitting"


FACING_WORDS = {"front": "facing the viewer", "back": "seen from behind, back to the viewer", "left": "seen from the side, turned to the left",
                "right": "seen from the side, turned to the right"}


def scene_regions(ch: dict, sb: dict, sc: dict, size: tuple[int, int]) -> tuple[list[tuple[str, Path]], str, list[dict]]:
    """The scene drawn region by region (the channel's "regions"): (the whole picture's references - the place and the
    object, no face -, the lead text, the regions). Each person of the director's blocking gets a region: their box,
    their own words (look, pose, facing, expression) and only their own face. ([], "", []) when the scene is not
    blocked: it is drawn as before (scene_refs)."""
    figs = layout.people(sc.get("layout"))
    if not figs or (sc.get("shot") or "") in ("hands", "object"):
        return [], "", []
    cid, w, h = ch["id"], size[0], size[1]
    as_ = sc.get("cast_as") or {}
    acting = sc.get("acting") or {}
    regs = []
    for f, mask in layout.regions(figs, w, h, config.DATA / "tmp" / "layouts"):
        name = as_.get(f["who"], f["who"])
        who = cast.find(cid, name) if f["who"] != "extra" else None
        face = pic(cid, name, "portrait") if who else None
        look = (who or {}).get("look") or "a villager of the story's time and place, in plain everyday clothes"
        feel = positive_only(acting.get(f["who"]) or acting.get(name) or "")
        text = f"{look}, {pose_words(sc, f)}, {FACING_WORDS[f['facing']]}" + (f", {feel}" if feel else "")
        if face is not None and face.exists() and f["facing"] != "back":
            text = "The person in the reference image, " + text
            regs.append({"text": text, "mask": mask, "refs": [face], "who": f["who"]})
        else:
            regs.append({"text": text, "mask": mask, "refs": [], "who": f["who"]})
    base: list[tuple[str, Path]] = []
    setup = sc.get("setup") or ""
    if setup and (sc.get("shot") or "") != "close":
        place, angle = setup.split("|", 1)
        f = scene_plate(cid, sc)
        if f.exists():
            base.append((f"{place}, the place where this scene happens{lit_by(sc)}", f))
    for name in props_now(sc):
        f = thing(cid, name)
        if f.exists():
            base.append((f"the {name}", f))
            break
    where = lambda x: "on the left" if x < .38 else ("on the right" if x > .62 else "in the middle")   # noqa: E731
    n = len(figs)
    lead = (("The reference images show " + "; ".join(f"({k + 1}) {t}" for k, (t, _) in enumerate(base)) + ". ") if base else "") + (
        f"Paint ONE single full-frame illustration of the scene below, one continuous view filling the whole frame, with exactly "
        f"{n} {'people' if n > 1 else 'person'}: " + ", ".join(f"{'a villager' if f['who'] == 'extra' else f['who']} {where(f['x'])}"
                                                           for f in sorted(figs, key=lambda f: f["x"])) + ". The scene:")
    return base, lead, regs


def _slug(name: str, n: int) -> str:
    import unicodedata
    plain = unicodedata.normalize("NFKD", name.replace("đ", "d").replace("Đ", "D")).encode("ascii", "ignore").decode()
    return (re.sub(r"[^a-z0-9]+", "_", plain.lower()).strip("_") or "person") + f"_{n}"


def _who(f: dict, as_: dict) -> str:
    return "a villager" if f["who"] == "extra" else as_.get(f["who"], f["who"])


def _overlap(t: dict, b: list[float], w: int, h: int) -> bool:
    """Does an object's box (0-1) overlap a person's pixel box [left, top, right, bottom]?"""
    return t["x"] * w < b[2] and (t["x"] + t["w"]) * w > b[0] and t["y"] * h < b[3] and (t["y"] + t["h"]) * h > b[1]


# an object's own picture among the references: what it gives and what it does not (#129: Klein copies a reference
# literally - the thermos of its catalogue picture, filling that picture, came out bigger than a head)
OBJECT_REF = "{name}: its look and colour; its size in this picture is the one the scene's words give"


def body_size(cm: float, tall: bool = False) -> str:
    """A small thing's size said against the body: the picture models do not measure centimetres, they compare (#129: a
    thermos "about thirty centimetres tall" drawn bigger than a head, beer glasses bigger than faces)."""
    part = ("a thumb" if cm <= 6 else "a fist" if cm <= 11 else "a hand" if cm <= 22 else "a forearm" if cm <= 38
            else "a forearm and hand together")
    if cm <= 11:
        return f"about the size of {part}"
    return f"about as {'tall' if tall else 'long'} as {part}"


def sized(sc: dict, plan: dict | None, what: str) -> str:
    """The real size of a small or slender thing, from the floor plan or the things lying in the place: the picture
    model blows them up (Tập 4 174-176: a pen stake drawn as thick as a bamboo trunk; 135-144: duck eggs the size of a
    fist). Nothing for big things, which their box already sizes against the people and the place."""
    t = next((x for x in [*((sc.get("staged") or {}).get("lying") or []), *((plan or {}).get("landmarks") or [])]
              if str(x.get("what")) == what), None)
    if not t:
        return ""
    w, d, h = (float(t.get(k) or 0) for k in ("w", "d", "h"))
    thick = max(w, d)
    if not thick or not h:
        return ""
    if h >= 4 * thick and thick <= .3:
        return f", slender: about {h:.1f} m tall and only {max(1, round(thick * 100))} cm thick"
    if max(thick, h) <= .5:
        # its longest side by its own name (a 30 cm tall flask was "about 30 cm across", and drawn as wide as that),
        # and against the body, which the model can compare
        cm = max(1, round(max(thick, h) * 100))
        return (f", small: about {cm} cm {'tall' if h >= thick else 'across'}, {body_size(cm, h >= thick)}, "
                "in true scale to the people and things around it")
    if min(w, d) >= 1.5 and h <= 1.5 and not re.search(r"\b(?:wall|house|hut|hedge|fence|path|courtyard|yard|field|rows?|bed of|pond|river)\b", what.lower()):
        # a low wide thing drawn as a toy: the owner on Tập 4 scene 4, "chuồng vịt quá bé" (a 4 x 3 m pen for sixty ducks)
        return f", large: about {max(w, d):.0f} m long and {min(w, d):.0f} m wide, as big as that beside the people"
    return ""


def positive_only(text: str) -> str:
    """An acting note without its negative clauses ("stern, not looking up" -> "stern"): the model draws what a clause
    names, even after "not" or "no"."""
    return ", ".join(c.strip() for c in str(text or "").split(",") if c.strip() and not _NEG.search(c))


def lit_by(sc: dict) -> str:
    """For the place's daylight picture used in a scene at dusk or night: take its layout, not its light. Tập 4 scene
    172 (Huệ alone in the garden at dusk) came out in bright noon light, like the place picture."""
    # (a lamp lit in a room says night as well: Tập 4 scenes 41, 45 and 53, "the kerosene lamp is the only light", came
    # out with a sunlit green window behind the flame, like the room's daylight picture)
    # (a spec scene: its hour (hour_of) and its own light and background, never the words the spec replaced - #129 scene
    # 227's indoor talk was told "the sky, weather and light are this scene's own: rain" from its old words)
    spec = sc.get("spec") or {}
    said = f"{spec.get('light') or ''} {spec.get('background') or ''}" if spec else (sc.get("image_prompt") or "")
    m = re.search(r"\b(dusk|night|evening|twilight|lamplight|moonlight|dawn|kerosene lamp|oil lamp|lamp flame|candlelight|candle)\b",
                  said.lower()) \
        or re.search(r"(dusk|night|evening|twilight|lamp|moon|dawn)", str((sc.get("staged") or {}).get("time") or "").lower())
    # (the staged moment too: "day 1 lamp-lighting" - words written from the blocking may leave the hour out)
    # positive words only: the image models sample at CFG 1, where "no longer standing" or "not daylight" draws the thing
    # named (the owner, 2026-12-07: "không còn đứng nữa là negative")
    if spec:
        m = re.match(r"(night|dusk)", hour_of(sc))
    out = f" (its layout and buildings, lit by this scene's own {m.group(1)} light)" if m else ""
    # the weather too: Tập 4 scene 29 (a cold misty winter morning) came out twice under the place picture's blue sky
    w = list(dict.fromkeys(x.lower() for x in re.findall(r"\b(winter|misty|mist|foggy|fog|overcast|rainy|rain|drizzle|"
                                                          r"stormy|storm|cloudy|snowy|cold)\b", said, re.I)))
    if w:
        out = (out[:-1] + "; " if out else " (its layout and buildings; ") + f"the sky, weather and light are this scene's own: {' '.join(w[:4])})"
    gone = (sc.get("staged") or {}).get("torn") or []
    if gone:   # Tập 4 172-176: the duck pen pulled up at 125 stood whole again, copied from the place picture
        out = (out[:-1] + "; " if out else " (") + "its house, walls and trees only; the open ground is exactly as this scene describes it)"
    return out


def part_of(plan: dict | None, what: str) -> str:
    """', part of the low house - one building, not a second one' for a wall or gable that touches a larger building of
    the floor plan. Tập 4 scene 128: the back garden's gable wall was drawn as a second small house beside the first."""
    ms = {str(m["what"]): m for m in (plan or {}).get("landmarks") or []}
    m = ms.get(what)
    if not m or float(m.get("h") or 0) < 2:
        return ""
    box = lambda q: (float(q["x"]) - float(q.get("w") or 0) / 2, float(q["y"]) - float(q.get("d") or 0) / 2,   # noqa: E731
                     float(q["x"]) + float(q.get("w") or 0) / 2, float(q["y"]) + float(q.get("d") or 0) / 2)
    a = box(m)
    for k, q in ms.items():
        b = box(q)
        if k != what and float(q.get("h") or 0) >= 2 and (b[2] - b[0]) * (b[3] - b[1]) > 2 * (a[2] - a[0]) * (a[3] - a[1])                 and a[0] <= b[2] + .2 and b[0] <= a[2] + .2 and a[1] <= b[3] + .2 and b[1] <= a[3] + .2                 and re.search(r"house|hut|kitchen|building|shed|barn|temple|hall|room", k.lower()):
            return f", part of the {k}: one single building with it"
    return ""


def ref_views(cid: int, sc: dict, figs: list[dict] | None = None, turn: bool | None = None) -> list[tuple[str, str, str, Path]]:
    """Who of the scene gets a reference picture in the drawing, and which: [(who in the layout, character, view,
    picture)]. The one the shot is on, who speaks, the scene's cast, then the larger in the frame - at most
    scene_people_refs. `ref_views: turn`: each by the view the camera sees (the full length from the front, the side
    or behind), the portrait only for a face that fills the frame. The 3D try-out with the characters
    (blockout.previz_job) shows these very pictures: what the owner reviews is what the model gets."""
    figs = layout.people(sc.get("layout")) if figs is None else figs
    as_ = sc.get("cast_as") or {}
    st0 = sc.get("staged") or {}
    first_ = [st0.get("on") or "", *(sc.get("speakers") or []), *(sc.get("cast") or [])]
    turn = config.get("ref_views") == "turn" if turn is None else turn
    out: list[tuple[str, str, str, Path]] = []
    for f in sorted(figs, key=lambda f: (first_.index(f["who"]) if f["who"] in first_ else 99, -f["size"])):
        name = as_.get(f["who"], f["who"])
        if f["who"] == "extra" or any(o[0] == f["who"] for o in out) or not cast.find(cid, name) or len(out) >= int(config.get("scene_people_refs") or 3):
            continue
        view = "portrait" if not turn or (f["size"] >= 1.3 and f["facing"] != "back") else f["facing"]
        if view == "back" and not turn:
            continue
        file = pic(cid, name, view)
        if (view == "portrait" and f["facing"] == "back") or not file.exists():
            continue
        out.append((f["who"], name, view, file))
    return out


_HOLD = r"(?:grips?|gripping|holds?|holding|clutch\w*|raises?|raising|lifts?|lifting|cradles?|cradling|turns?|turning|clasps?|clasping)"


def held_in_words(sc: dict, objs: list[dict], heads: dict) -> dict | None:
    """The thing the words put in the hands ("his right hand grips a half-empty glass of beer"): the hands' box must
    reach it. Boxed apart from the hands, the glass got a third hand of its own beside the two lying flat (#129 scene
    201, owner 2026-12-18: "thừa tay")."""
    text = words(sc).lower()
    for t in objs:
        noun = (re.findall(r"[a-z]{3,}", heads.get(id(t)) or t["what"].lower()) or [""])[-1]
        if noun and re.search(rf"\b{_HOLD}\b[^.;]{{0,50}}\b{re.escape(noun)}\b", text):
            return t
    return None


def scene_boxes(ch: dict, sb: dict, sc: dict, size: tuple[int, int]) -> tuple[list[tuple[str, Path]], str, str]:
    """The scene laid out with FLUX 3 Image's own boxes (layout.layout_table): (the references - each blocked person's
    face, then the place -, the caption's head citing every element as <id>, the table to append after the whole
    prompt). Each person's box row carries their look, pose and facing, and which reference image is their face; each
    object of the blocking gets its own box. ([], "", "") when the scene is not blocked."""
    figs, objs = layout.people(sc.get("layout")), layout.things(sc.get("things"))
    if (sc.get("shot") or "") in ("hands", "object"):
        if described_in(ch["id"], sb, sc):   # a face in it all the same: drawn with that face (scene_refs; Tập 4 scene 28)
            return [], "", ""
        figs = []   # a close shot of hands or a thing: only the objects are placed
    if not figs and not objs:
        return [], "", ""
    cid, w, h = ch["id"], size[0], size[1]
    as_ = sc.get("cast_as") or {}
    plan_ = ((sb.get("sets") or {}).get("plans") or {}).get(sc.get("place") or "")
    acting = sc.get("acting") or {}
    refs: list[tuple[str, Path]] = []
    rows, cites, seen = [], [], {}
    # who gets a reference picture: the one the shot is on, who speaks, the scene's cast, then the larger in the frame
    # (left to right, the three leftmost got them and Ông Khoát, speaking on the right of Tập 4 scenes 97 and 107, was
    # drawn from words alone). `ref_views: turn`: each by the view the camera sees - full length from the front, the
    # side or behind - and the portrait only for a face that fills the frame
    tied: dict[str, int] = {}
    for who, name, view, file in ref_views(cid, sc, figs):
        refs.append((f"{name}'s face" if view == "portrait" else f"{name}, full length, {TURN.get(view, 'seen from the front')}", file))
        tied[who] = len(refs)
    for f in sorted(figs, key=lambda f: f["x"]):
        name = as_.get(f["who"], f["who"])
        who = cast.find(cid, name) if f["who"] != "extra" else None
        extra = ((sb.get("sets") or {}).get("extras") or {}).get(f["who"]) if not who else None
        label = name if who else f["who"] if extra else "a villager"
        seen[label] = seen.get(label, 0) + 1
        rid = _slug(label, seen[label])
        look = (who or {}).get("look") or extra or "a villager of the story's time and place, in plain everyday clothes"
        feel = positive_only(acting.get(f["who"]) or acting.get(name) or "")
        tie = f"{name}, the person of reference image {tied[f['who']]}: " if f["who"] in tied else ""
        facing = FACING_WORDS[f["facing"]]
        others = [o for o in figs if o is not f]
        if f["facing"] == "front" and others and f["who"] in (sc.get("speakers") or []):
            # the one who speaks looks at the one spoken to, not at the audience (Tập 4 scene 6)
            o = min(others, key=lambda o: abs(o["x"] - f["x"]))
            facing = f"turned three-quarter towards {_who(o, as_)} on the {'right' if o['x'] > f['x'] else 'left'}, looking at them as they speak, face and mouth seen"
        # on its seat, never squatting on the ground (Tập 4 scene 78: Huệ on her stool in every shot, squatting in the close)
        pose = (f"sitting on {f['seat']}" if floorplan.GROUND.search(f["seat"]) and not re.search(r"\b(?:mats?|rugs?|carpets?)\b", f["seat"])
                else f"sitting on the edge of the {f['seat']}" if re.search(r"bed|veranda|plank", f["seat"])
                else f"sitting cross-legged on the {f['seat']}, the woven mat under them" if re.search(r"\b(?:mats?|rugs?|carpets?)\b", f["seat"])
                else f"sitting on the {f['seat']}, raised above the ground") if f.get("seat") else pose_words(sc, f)
        desc = f"{tie}{look}, {pose}, {facing}" + (f", {feel}" if feel else "")
        rows.append({"id": rid, "bbox": layout.grid(layout.box(f, w, h, 0.08), w, h), "desc": desc})
        cites.append(f"{label} <{rid}>")
    # the scene's own props by their head noun ("the bamboo stake": stake) - by any word, "bamboo hedge with gate" was
    # taken for the stake and told to stand in front of Thảo (Tập 4 scene 1)
    props = {w_[-1] for p in sc.get("props") or [] if (w_ := re.findall(r"[a-z]{3,}", str(p).lower()))}
    heads = {}
    for n, t in enumerate(objs, 1):
        rid = _slug(t["what"], n)
        near = [f for f in figs if _overlap(t, layout.box(f, w, h, 0.08), w, h)]
        head = re.split(r"\s(?:on|in|with|by|near|of|behind|under|at|held|holding)\s", t["what"].lower())[0]   # "brass tray on mat": a tray
        heads[id(t)] = head
        key = bool(props & set(re.findall(r"[a-z]{3,}", head)))   # one of the scene's own props
        spread = bool(re.search(r"\b(?:mat|mats|rug|carpet|bed|cot|blanket|cloth|sheet|floor|platform|bench|hammock|veranda|porch|"
                                r"terrace|steps?|stairs)\b", head))
        # a mat, a bed: the ones sitting or lying on it; a veranda, steps: anyone on it (a woman standing by the meal was
        # put on the mat, Tập 4 scene 10)
        low = not re.search(r"\b(?:veranda|porch|terrace|steps?|stairs|floor|platform)\b", head)
        under = [f for f in near if spread and t["y"] < f["feet"] < t["y"] + t["h"]
                 and not (low and f["pose"] in ("stand", "walk"))]
        # in front of someone: it reaches lower in the frame than their feet (nearer to the camera); or the scene's own
        # prop on someone the frame cuts at the waist, where nothing can be lower than their feet (Tập 4 scene 1). Not
        # the prop alone: a duck pen the woman faces was put in front of her (scene 5)
        before = [f for f in near if f not in under and (t["y"] + t["h"] >= f["feet"] - 0.005 or (key and f["feet"] > 1.0))]
        if "front" in t:   # the floor plan knows: only those it really stands between the camera and (scene 129)
            before = [f for f in near if f not in under and f["who"] in t["front"]]
        where = ((f", in front of {' and '.join(_who(f, as_) for f in before)}, nearer to the viewer than "
                  f"{'them' if len(before) > 1 else 'that person'}, nothing covering it") if before else "") + (
                 f", with {' and '.join(_who(f, as_) for f in under)} on it" if under else "")
        if (sc.get("shot") or "") == "hands" and re.search(r"\bhands?\b", head):   # the director boxed the hand itself
            where += ", a correct left or right hand with five fingers"
        rows.append({"id": rid, "bbox": layout.grid([t["x"] * w, t["y"] * h, (t["x"] + t["w"]) * w, (t["y"] + t["h"]) * h], w, h),
                     "desc": f"the {t['what']}{where}{part_of(plan_, t['what'])}{sized(sc, plan_, t['what'])}" + (f", lying on the {t['on']}" if t.get("on") else "") + (", fully visible, the thing this picture is about" if key else "")})
        cites.append(f"the {t['what']} <{rid}>" + (f" in front of {' and '.join(_who(f, as_) for f in before)}" if before else ""))
    if (sc.get("shot") or "") == "hands" and hands_words(sc) and not any(re.search(r"\bhands?\b", x) for x in heads.values()):
        # the hands get a box of their own, from the bottom edge up to the thing they hold: without one the arms came in
        # from the top, mirrored (Tập 4 scene 18)
        held = next((t for t in objs if re.search(r"\b(?:held|holding|grip\w*)\b", t["what"].lower())), None) or next(
            (t for t in objs if props & set(re.findall(r"[a-z]{3,}", heads[id(t)]))), None) or held_in_words(sc, objs, heads)
        box = ([max(0.0, held["x"] - .15) * w, (held["y"] + held["h"] * .3) * h, min(1.0, held["x"] + held["w"] + .15) * w, h]
               if held else [.25 * w, .45 * h, .75 * w, h])
        owner = cast.find(cid, as_.get(c, c)) if (c := next(iter(sc.get("cast") or []), None)) else None
        whose = ((owner or {}).get("look") or "").split(",")[0].strip()
        st_ = sc.get("staged") or {}
        sat = (f", sitting on the edge of the {st_['seat']}, knees bent over its edge and feet on the ground, the thing held over "
               f"the lap" if st_.get("seat") else ", sitting, knees bent" if st_.get("pose") == "sit" else "")
        rows.append({"id": "hands_1", "bbox": layout.grid(box, w, h),
                     "desc": f"the two hands and forearms{' of ' + whose[0].lower() + whose[1:] if whose else ''}{sat}, " + HANDS_VIEW[0].lower() + HANDS_VIEW[1:-1]})
        cites.insert(0, "the two hands <hands_1>" + (f" holding the {held['what']}" if held and "held" not in held["what"] else ""))
    # the place in 3D from this shot's own camera, nobody in it (blockout.py): where the house, the fences and the
    # haystack stand in THIS frame. The plate is the angle's camera, not the shot's: a medium shot 3 m from Thảo saw the
    # plate's whole yard re-arranged around her (Tập 4, 2026-12-07)
    lay = None
    if config.get("blockout_refs") and (sc.get("shot") or "") not in ("hands", "object"):
        from . import blockout
        lay = blockout.scene_ref(sb, sc, w, h)
        if lay:
            refs.append((blockout.LAYOUT_REF.format(place=sc.get("place") or "the place"), lay))
    setup = sc.get("setup") or ""
    if setup and (sc.get("shot") or "") not in ("hands", "object") and len(refs) - bool(lay) < len(tied) + 1 + (len(tied) < 3):   # as scene_refs: no wide place for a hands view
        place, angle = setup.split("|", 1)
        f = scene_plate(cid, sc)
        if f.exists():
            # a close view gets it too, for the drawing style alone: with only a face to go by, Tập 4 scene 6 came out
            # in another, softer and more painted style than the scenes around it (the owner, 2026-12-07)
            refs.append((CLOSE_PLACE.format(place=place) if (sc.get("shot") or "") == "close"
                         else f"{place}, the place where this scene happens{lit_by(sc)}", f))
    for t_, f in part_refs(cid, sc):   # a close view's hands or feet: the character's own, drawn before the scenes
        if len(refs) - bool(lay) < 4:
            refs.append((t_, f))
    for name in props_now(sc):   # the main object's own picture, as scene_refs gives it
        f = thing(cid, name)
        if f.exists() and len(refs) - bool(lay) < 4:
            bare = re.sub(r"^(?i:the)\s+", "", name)
            refs.append((OBJECT_REF.format(name=f"the {bare}"), f))
            break
    n = len(figs)
    count = (f"with exactly {n} {'people' if n > 1 else 'person'}, each in their own box" if n
             else "of the hands and objects below, each object in its own box")
    head = (("The reference images show " + "; ".join(f"({k + 1}) {t}" for k, (t, _) in enumerate(refs)) + ". ") if refs else "") + (
        f"One single full-frame illustration {count}: " + ", ".join(cites) + ". The scene:")
    if (sc.get("shot") or "") in ("hands", "object") and plan_ and plan_.get("indoor"):   # a room; a garden has no furniture to invent (scene 173)
        # a close look at a thing invents a surface for it (Tập 4 scene 159: a wooden table in the old woman's room)
        head = head.replace(". The scene:", ". Only the furniture named here is in the place; around it bare floor and walls. The scene:")
    if (sc.get("shot") or "") == "object":   # zoomed right in (the owner on scene 163): the place behind only a blur
        head = head.replace(". The scene:", ". A close view: the thing fills the middle of the picture, the place behind "
                            "it soft and out of focus. The scene:")
    if ((sc.get("staged") or {}).get("frame") or sc.get("shot")) == "close" and figs:
        # the owner, 2026-12-07: "Nếu đã zoom sát người thì góc máy sát hẳn" - a close that still showed half the yard
        # had its people missing and the place turned round (Tập 4 scenes 99, 101, 106: no place picture for a close)
        head = head.replace(". The scene:", ". A TIGHT close-up: the face and shoulders fill the picture; behind them only a "
                            "soft, out-of-focus blur of the place's colours, a plain quiet backdrop. The scene:")
    return refs, head, layout.layout_table(rows)


# Each person of a crowded or wide scene drawn again on their own (the owner, 2026-12-07: the rented 4090's wide scenes
# 12, 97, 107 had wrong faces, people in the wrong place, people missing). FLUX 3 Klein takes about four reference
# pictures (scene_people_refs: 3 faces and the place), so from the fourth person on a crowd was drawn from words, and
# every face was a few dozen pixels. As ComfyUI's FaceDetailer / ADetailer do: the person's box is cut out, drawn large
# from their own sheet alone, and pasted back with a feathered edge; an empty box gets its person drawn in.
DETAIL_SIDE = 1024        # the long side a person's cut-out is drawn at
DETAIL_SMALL = 0.55       # a person whose figure is shorter than this share of the frame is drawn again
DETAIL_FEATHER = 0.12     # the soft edge of the pasted box, as a share of its smaller side


def detail_people(ch: dict, sb: dict, sc: dict, picture: Path, size: tuple[int, int], log=None) -> int:
    """Draw again, one by one, the scene's named people whose figure is small or who had no reference picture in the
    whole picture (more people than scene_people_refs), each in their own box of the director's blocking, from their
    own sheet. Returns how many were drawn again. The picture is changed in place; outside the boxes nothing moves."""
    from PIL import Image, ImageDraw, ImageFilter

    from . import jobs
    from .pipeline import images

    if (sc.get("shot") or "") in ("hands", "object"):
        return 0
    figs = [f for f in layout.people(sc.get("layout")) if f["who"] != "extra"]
    if not figs or not picture.exists():
        return 0
    cid, (w, h) = ch["id"], size
    as_ = sc.get("cast_as") or {}
    crowd = len(figs) > int(config.get("scene_people_refs") or 3)
    cfg = ch.get("config") or {}
    done = 0
    for f in sorted(figs, key=lambda f: -f["size"]):
        name = as_.get(f["who"], f["who"])
        who = cast.find(cid, name)
        if not who:
            continue
        l_, t_, r_, b_ = layout.box(f, w, h, 0.08)
        if b_ - t_ < 24 or r_ - l_ < 16:
            continue
        if not crowd and (b_ - t_) / h >= DETAIL_SMALL:
            continue   # large and with its face given in the whole picture: as drawn
        view = f["facing"] if f["facing"] in ("left", "right", "back") else "front"
        sheet = pic(cid, name, view)
        if not sheet.exists():
            sheet = pic(cid, name, "front")
        if not sheet.exists():
            continue
        # the cut-out: the box and a margin around it (the model sees where the person stands), drawn large
        mx, my = (r_ - l_) * .35, (b_ - t_) * .2
        L, T, R, B = int(max(0, l_ - mx)), int(max(0, t_ - my)), int(min(w, r_ + mx)), int(min(h, b_ + my))
        k = DETAIL_SIDE / max(R - L, B - T)
        cw, ch_ = max(256, round((R - L) * k / 16) * 16), max(256, round((B - T) * k / 16) * 16)
        whole = Image.open(picture).convert("RGB")
        if whole.size != (w, h):
            whole = whole.resize((w, h))
        crop = picture.with_name(picture.stem + f".cut{done}.png")
        whole.crop((L, T, R, B)).resize((cw, ch_), Image.LANCZOS).save(crop)
        out = picture.with_name(picture.stem + f".person{done}.png")
        pose = (f"sitting on the {f['seat']}" if f.get("seat") else pose_words(sc, f))
        prompt = ("Image 1 is a part cut from a larger illustration. Paint image 1 again: the very same framing, background, "
                  "ground, light, colours and painting style, every thing in it where it is, at the same size. The person in "
                  f"the middle of it is {name}, the person of image 2: {who.get('look') or ''} - {pose}, "
                  f"{FACING_WORDS[f['facing']]}, the same place and size in the frame as in image 1, with {name}'s own face, "
                  "hair and clothes from image 2. Only that one person in the middle; anyone at the edges stays as they are.")
        try:
            images.generate(jobs._full_prompt(cfg, prompt, sb, era=False, people=True), jobs._negative(cfg, sb), cw, ch_, out,
                            backend="comfyui", refs=[crop, sheet])
            new = Image.open(out).convert("RGB").resize((R - L, B - T), Image.LANCZOS)
        except Exception as e:  # noqa: BLE001 - the whole picture as drawn is still a picture
            if log:
                log(f"Chưa vẽ lại được {name} trong cảnh ({e}).")
            continue
        finally:
            crop.unlink(missing_ok=True)
        out.unlink(missing_ok=True)
        # pasted inside the person's own box only, its edge soft
        mask = Image.new("L", (R - L, B - T), 0)
        fe = max(2, int(min(r_ - l_, b_ - t_) * DETAIL_FEATHER))
        ImageDraw.Draw(mask).rectangle([l_ - L + fe, t_ - T + fe, r_ - L - fe, b_ - T - fe], fill=255)
        mask = mask.filter(ImageFilter.GaussianBlur(fe / 2))
        whole.paste(new, (L, T), mask)
        whole.save(picture)
        done += 1
    if done and log:
        log(f"Vẽ lại từng người cho rõ mặt, đúng chỗ: {done} người.")
    return done


def described(cid: int, sb: dict, prompt: str) -> list[str]:
    """The episode's characters a picture's words describe by age ("a 26-year-old Vietnamese woman" is Huệ), an age
    only one of them has."""
    names = set(cast_in(sb))
    by_age: dict[str, list[str]] = {}
    for c in cast.load(cid):
        m = re.search(r"\b(\d{1,3})-year-old", c.get("look") or "") if c.get("name") in names else None
        if m:
            by_age.setdefault(m.group(1), []).append(c["name"])
    return [who[0] for age, who in by_age.items() if len(who) == 1 and re.search(rf"\b{age}-year-old", prompt or "")]


def key(sb: dict) -> str:
    """Changes when the episode's planned sets change (a stored plan made for other scenes is made again). A narrator's
    "Swantje sagt:" put before a line (narrator_intro: one voice reads everyone) is not a new scene: #141, 2026-12-21,
    adding them sent all 238 scenes back to staging."""
    def line(sc: dict) -> str:
        t, intro = sc.get("narration", ""), sc.get("narrator_intro") or ""
        return (t[len(intro):].lstrip() if intro and t.startswith(intro) else t)[:80]

    return hashlib.sha1(json.dumps([line(sc) for sc in sb.get("scenes") or []]).encode()).hexdigest()[:12]


def cast_in(sb: dict) -> list[str]:
    """The characters the pictures show, a character at another time of life under its own name ("Khoát (lúc trẻ)")."""
    return list(dict.fromkeys((sc.get("cast_as") or {}).get(x, x) for sc in sb.get("scenes") or [] for x in sc.get("cast") or []))


def safe(text: str) -> str:
    return re.sub(r"\s+", " ", text or "").strip()
