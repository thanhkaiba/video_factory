"""A film made on Google Flow (owner 2026-12-11: "đổi luồng sang dùng google flow"): its Characters and Scenes, and one
prompt per clip.

Flow speaks a character's lines itself, in the voice saved on that Character, lips in sync (the Tập 5 trial read
Vietnamese well); the narrator is not Flow's: narration scenes are filmed silent but for ambience and the channel's
narrator voice is laid over them when the film is put together. Lines Flow speaks have their numbers written out
(dreamina_pack.spoken_vi: "1991" was read "một nghìn"); subtitles keep the digits.

Who is in a clip comes from each scene's staged.present (never by hand: the first trial prompt said "only these two
people" over a queue of villagers); a nameless person of the staging is played by a villager of the channel's pool
(cutout_scene.stand_in), the same one for that label through the whole film.

    python -m app.flow_pack <project id> <series> --out D:/VideoFactory/flow_tap5 [--max 10] [--scenes 1-19]
                            [--narrator-elevenlabs]   (narration laid over silent clips instead of read by Flow)
writes out/assets.json (Characters with picture, info and voice; Scenes with picture), out/prompts/clipNNN.txt and
out/clips.json (what assemble reads: scenes, seconds, lines with who said them and when).
"""
from __future__ import annotations

import json
import math
import re
import sys
import wave
from pathlib import Path

from . import cast, config, sets
from . import cutout_scene
from .dreamina_pack import (_channel, LOCK, _ascii, _base, _fold_ascii, _look, element_name, manifest, spoken,
                            spoken_vi)  # noqa: F401 - re-exported

# The look (owner 2026-12-11, from docs/research/style-2026-12-11/style_choice.md: keep semi-realistic 2D, the look of
# the winning Làng Mình Năm Ấy and Quê Nhà 199X): daylight bright and warm, muted only for night, rain and sad beats;
# weathered faces drawn with a few clean lines and a clearly drawn mouth (lip sync must read); detailed period sets
# instead of "simple watercolor background"; the camera still, one small movement a shot, as the leaders cut.
STYLE = ("2D hand-drawn animated film, semi-realistic people, clean closed dark-brown outlines of even "
         "weight, cel shading with one or two soft shadow tones. Daytime scenes are bright and warm: clear sunlight, "
         "soft blue-violet shadows, colours a step brighter than life; muted blue-grey only at night, in rain or in a "
         "sad moment. Faces keep their age and hard life in two to four clean lines, never dense texture, with a "
         "clearly drawn mouth whose open and closed shapes read. Detailed painterly gouache backgrounds true to the "
         "time and place given below. Camera still in every shot; one small natural movement per shot.")
_DAY_CLAUSE = ("Daytime scenes are bright and warm: clear sunlight, soft blue-violet shadows, colours a step brighter "
               "than life; muted blue-grey only at night, in rain or in a sad moment.")


def style_for_light(light: str) -> str:
    """STYLE matched to the clip's actual hour so night and dusk clips never open with 'clear sunlight'."""
    low = (light or "").lower()
    if ": night" in low or low.startswith("night"):
        return STYLE.replace(_DAY_CLAUSE, "Night scenes use muted deep blue-grey shadows and warm local lamp or "
                                          "moonlight pools under a dark night sky.")
    if ": dusk" in low or low.startswith("dusk"):
        return STYLE.replace(_DAY_CLAUSE, "Dusk and evening scenes use soft muted blue-violet twilight, gentle low "
                                          "fading light and warm indoor glow.")
    return STYLE
# (the period and the region are the storyboard's own: _era(sb), the "Time: ..." of every clip)
# the language is the channel's (speech(): its `language`, languages.json's name for it)
SOUND_TALK = ("Sound: only the {lang} lines written here, each spoken by its own character in their own voice, "
              "over quiet natural ambience. Absent from sound and picture: music, narrator, other voices, subtitles, "
              "on-screen text.")
SOUND_NARRATED = ("Sound: only the {lang} words written here - the characters' lines in their own voices and the "
                  "narrator's lines as an off-screen voice-over in the narrator's voice - over quiet natural ambience. Absent "
                  "from sound and picture: music, other voices, subtitles, on-screen text.")
# the narrator read by Flow (owner 2026-12-11: "Lời dẫn dùng google flow luôn đc k"): one saved voice, never seen
def narrator_voice(sp: dict) -> dict:
    """The Flow narrator in the channel's own language and accent (channel `voice_accent`, `flow_narrator_preset`)."""
    return {"preset": sp.get("narrator_preset") or "Charon",
            "describe": (f"Off-screen storyteller of the story, speaking {sp['accent']}: a warm, calm middle-aged voice, "
                         "unhurried, slightly smiling, clear, the same steady voice and pace in every clip.")}


def speech(cid: int = 0) -> dict:
    """The channel's spoken language: its name for the prompt, how fast it is said (languages.json units_per_sec, in
    words or characters), the accent its voices speak with (channel `voice_accent`, else the language's name). Tập 5
    wrote "Vietnamese" and "northern Vietnamese (Hà Nội countryside accent)" into every channel's prompts."""
    from . import db, languages

    cfg = {}
    if cid:
        try:
            cfg = (db.get_channel(cid) or {}).get("config") or {}
        except Exception:  # noqa: BLE001 - a storyboard without a channel row: the app's default language
            cfg = {}
    code = str(cfg.get("language") or db.CHANNEL_DEFAULTS.get("language") or "vi")
    try:
        lang = languages.get(code)
    except languages.LanguageError:
        lang = {"name": code, "unit": "words", "units_per_sec": 2.8}
    return {"code": code, "name": str(lang["name"]), "unit": str(lang.get("unit") or "words"),
            # how fast a video model's characters say it (Flow, Tập 5 trial: 2.8 words/s), else the narrator's TTS pace
            "rate": float(lang.get("video_units_per_sec") or lang.get("units_per_sec") or 2.8),
            # the narrator's own pace (ElevenLabs, Tập 5: 3.2 words/s), else the language's TTS pace
            "narrator_rate": float(lang.get("narrator_units_per_sec") or lang.get("units_per_sec") or 2.8), "accent": str(cfg.get("voice_accent") or lang["name"]),
            "narrator_preset": str(cfg.get("flow_narrator_preset") or "")}


def units(text: str, sp: dict) -> int:
    """How long a line is in the language's own unit: words, or characters for a language written without spaces."""
    return len(text.split()) if sp.get("unit") != "characters" else len("".join(text.split()))
SOUND_QUIET = ("Sound: nobody speaks, mouths stay closed; quiet natural ambience only. Absent from sound and picture: "
               "music, narrator, subtitles, on-screen text.")
CAMERA = {"close": "close-up on {on}", "medium": "medium shot of {on}", "object": "insert close-up of the {on}",
          "hands": "insert close-up of {on}'s hands", "establishing": "wide establishing shot", "wide": "wide shot",
          "over": "over-the-shoulder shot of {on}", "over_shoulder": "over-the-shoulder shot of {on}"}
MAX_SHOTS = 4   # Omni 1.2 Flash makes at most 10 s a clip (Flow said so, 2026-12-17; the guides' 15 s is Seedance)
# Omni 1.2 Flash takes "up to 3 images per character for up to 2 characters" a request; a third Character makes the
# generation fail with "invalid argument" (Tập 5 clip 1, 2026-12-11). The owner chose: the two who matter most go in as
# Characters, everyone else is written into the prompt from their character sheet, as close as words can draw them.
MAX_CHARS = 2

# Flow's preset voices (Gemini's) by the cast's timbre: a Character's voice is a preset plus a performance description
PRESETS = {"man": ["Algenib", "Charon", "Orus", "Iapetus", "Alnilam", "Schedar"],
           "old_man": ["Rasalgethi", "Algieba", "Sadaltager", "Enceladus"],
           "young_man": ["Puck", "Fenrir", "Achird", "Umbriel"],
           "woman": ["Kore", "Achernar", "Erinome", "Despina"],
           "old_woman": ["Gacrux", "Vindemiatrix", "Sulafat"],
           "young_woman": ["Leda", "Aoede", "Laomedeia", "Callirrhoe"]}


def _wav_len(f: Path) -> float:
    with wave.open(str(f)) as w:
        return w.getnframes() / float(w.getframerate())


def _quote(text: str) -> str:
    return (text or "").strip().strip("“”\"").strip()


FEATURES = ("moustache", "beard", "goatee", "glasses", "spectacles", "eyepatch", "scar", "beret", "bald")


def features(look: str) -> set[str]:
    """The things a face is known by (a moustache, glasses...) in a description."""
    return {f for f in FEATURES if re.search(rf"\b{f}\b", look or "", re.I)}


def stand_ins(sb: dict, cid: int, pool: list[dict] | None = None, looks: dict[str, str] | None = None) -> dict[str, str]:
    """Every nameless label of the staging -> the pool villager who plays it, the most seen labels first. One villager
    may play two labels that are never in a scene together (the post office worker is alone at his pole): kept apart
    only from the labels they share a scene with, a pool of three men covers Tập 5's five nameless men. A villager who
    shares a face feature with a named person in the same scenes is passed over while another fits: Nguoi lang 4's
    thick black moustache beside Cuong's made s066's villager read as Cuong with black hair."""
    people = [c for c in sb.get("cast") or [] if isinstance(c, dict) and c.get("name")]
    if looks is None:
        looks = {}
        if cid:
            try:
                looks.update({c["name"]: c.get("description") or c.get("look") or "" for c in cast.load(cid)
                              if isinstance(c, dict) and c.get("name")})
            except Exception:  # noqa: BLE001
                pass
        for c in people:
            if c.get("description") or c.get("look"):
                looks[c["name"]] = c.get("description") or c.get("look") or ""
            else:
                looks.setdefault(c["name"], "")
    count: dict[str, int] = {}
    near: dict[str, set[str]] = {}
    beside: dict[str, set[str]] = {}   # the named people each label shares a scene with
    for sc in sb.get("scenes") or []:
        allw = [w for p in (sc.get("staged") or {}).get("present") or [] if isinstance(w := p.get("who"), str) and w]
        here = [w for w in allw if not cutout_scene.named(cid, w, people)]
        for w in here:
            count[w] = count.get(w, 0) + 1
            near.setdefault(w, set()).update(x for x in here if x != w)
            beside.setdefault(w, set()).update(x for x in allw if x not in here)
    pool = cutout_scene.extras(cid) if pool is None else pool
    # a video already made keeps who played whom (storyboard "stand_in_pin": Tập 5 keeps Nguoi lang 4 in the queue,
    # the clips s005, s009, s062, s070 have him)
    out: dict[str, str] = {k: v for k, v in (sb.get("stand_in_pin") or {}).items() if k in count}
    for label in sorted(count, key=lambda k: (-count[k], k)):
        if label in out:
            continue
        known = set().union(*[features(looks.get(n) or looks.get(_base(n)) or "") for n in beside.get(label, ())] or [set()])
        unlike = [p for p in pool if not (features(p.get("look") or "") & known)]
        taken = {out[x] for x in near.get(label, ()) if x in out}
        got = cutout_scene.stand_in(label, unlike, taken) or cutout_scene.stand_in(label, pool, taken)
        if got:
            out[label] = got
    return out


def marks(description: str) -> str:
    """The hair and face hair of a Character, said again in every clip: Flow's Character holds one full-body picture,
    so from behind or in a close-up it guessed black hair for grey-haired Cuong (Tập 5 s009, s011, s049); 
    "salt-and-pepper" also read as dark, so it is said as grey."""
    # a bracket's own commas cut it in two and left it open ("pith helmet (a rigid rounded dome, thin grey hair ...",
    # Tập 6 prompts): what is said in brackets is dropped before the split
    flat = re.sub(r"\s*\([^()]*\)", "", description)
    parts = [c.strip() for c in re.split(r"[.;,]", flat)
             if re.search(r"\b(hair|moustache|beard|goatee|bald|bun|braid|headscarf)\b", c, re.I)
             or (re.search(r"\b(hat|helmet|cap|turban|beret)\b", c, re.I) and not re.search(r"year-old", c))]
    parts = [re.sub(r"^(?:he|she|they)\s+wears?\s+", "", c, flags=re.I) for c in parts]
    if any(re.search(r"\bunder it\b", c, re.I) for c in parts):
        parts.sort(key=lambda c: 0 if re.search(r"\b(hat|helmet|cap|turban|beret)\b", c, re.I)
                   else 1 if re.search(r"\bhair\b", c, re.I) else 2)
    else:
        parts.sort(key=lambda c: not re.search(r"\bhair\b", c, re.I))   # the hair first: it is what went wrong
    out = ", ".join(parts)
    out = re.sub(r"salt-and-pepper", "grey", out, flags=re.I)
    if re.search(r"\bhair\b", out, re.I):
        out += ", the same hair colour seen from behind"
    # grey hair beside a black moustache: Flow kept drawing Cuong's hair black in close-ups (Tập 5 s001, s011 shot 2;
    # owner 2026-12-12), the "black" of the moustache taking the head too
    grey = next((m.group(1) for m in [re.search(r"\b(grey|gray|white|silver)\b[^,]*\bhair\b", out, re.I)] if m), "")
    dark = [m.group(1) for m in re.finditer(r"\bblack\s+(moustache|beard|goatee|brows|eyebrows)\b", out, re.I)]
    if grey and dark:
        out += f", the hair on the head is {grey.lower()}, never black, only the {' and '.join(dark)} black"
    # the clothes too: seen from behind, s123's Cuong (ao may o) got a grey long-sleeved shirt for his white sleeveless
    # undershirt - the picture is all Flow has of them, and a back view does not match it to a face
    wear = [c.strip() for c in re.split(r"[.;]", description)
            if re.search(r"\b(shirt|undershirt|singlet|vest|blouse|tunic|jacket|coat|dress|ao dai|áo)\b", c, re.I)
            and not re.search(r"year-old", c)]
    if wear:
        w = re.sub(r"^(?:he|she|they)\s+wears?\s+", "", wear[0], flags=re.I)
        out = (out + "; " if out else "") + "wears " + w[0].lower() + w[1:] + ", the same clothes seen from behind"
    return _clauses(out, 600)


def _clauses(text: str, cap: int) -> str:
    """`text` cut to `cap` characters at the end of a whole clause: cut mid-word it left "seen from )" in 31 of
    Tập 5's prompts once the grey-hair words made Cuong's marks longer."""
    if len(text) <= cap:
        return text
    cut = text[:cap]
    end = max(cut.rfind(", "), cut.rfind("; "))
    return cut[:end] if end > 0 else cut.rsplit(" ", 1)[0]


def same_depth(text: str) -> str:
    """The clip starts on the place picture and keeps its depth: words that put people far off ("far behind",
    "small in the background") made Flow shrink and push back the stall it began with, mid-shot and with the camera
    still (Tập 5 s040b). Where people stand is said without a distance the picture does not have."""
    text = re.sub(r"\b(?:small and )?(?:far|way|well) back (on|at|in)\b", r"\1", text)   # "sits small and far back on the right"
    text = re.sub(r"\b(?:far|way|well) (behind|back)\b", r"\1", text)
    # "Ba Suu smaller behind him" drew a grown woman half Cuong's height at the same counter (Tập 5 s018)
    text = re.sub(r"\b(?:much |a little )?(?:smaller|tiny|little) (behind|back)\b", r"\1", text)
    text = re.sub(r"\bfarther back, small in the picture\b", "in the background", text)
    text = re.sub(r"\b(?:small|tiny|far) in the (background|distance)\b", r"in the \1", text)
    return re.sub(r"\bin the far (background|distance)\b", r"in the \1", text)


def view_of(description: str) -> str:
    """Where a place picture looks from, out of its description's first clause ("Bà Tư's tea stall, from the
    packed-earth road, looking east into the open front of the stall: ..." gives "from the packed-earth road, looking
    east into the open front of the stall")."""
    first = description.split(". ")[0].split(":")[0]
    parts = [x.strip() for x in first.split(",")]
    rest = [x for x in parts[1:] if x and x != parts[0]]
    return ", ".join(rest)[:200]


AGE_WORDS = {"young", "old", "older", "elderly", "middle-aged"}
BUILD = {"big": r"big|burly|heavy|heavy-set|large|stocky|broad", "burly": r"burly|big|heavy|heavy-set|broad",
         "heavy": r"heavy|heavy-set|burly|stout", "stocky": r"stocky|thickset|squat", "thin": r"thin|skinny|bony|lean",
         "skinny": r"skinny|thin|bony", "lean": r"lean|thin|wiry", "slim": r"slim|slender|thin", "tall": r"tall",
         "short": r"short", "plump": r"plump|round|chubby", "fat": r"fat|plump|heavy", "stooped": r"stooped|hunched|bent",
         "hunched": r"hunched|stooped", "bald": r"bald", "grey-haired": r"grey|gray|salt-and-pepper|white",
         "white-haired": r"white|silver"}
ADJ = "|".join(sorted(AGE_WORDS | set(BUILD) | {"village", "two", "three", "other"}, key=len, reverse=True))
GARMENTS = (
    r"padded\s+jacket|jacket|shirt|blouse|coat|vest|waistcoat|tunic|robe|dress|gown|"
    r"pith\s+helmet|conical\s+hat|straw\s+hat|hat|cap|helmet|turban|beret|headscarf|scarf|shawl|"
    r"trousers|pants|shorts|skirt|apron|uniform|sweater|cardigan|raincoat|poncho|suit|clothes|"
    r"ao\s+ba\s+ba|ao\s+dai"
)
NOUN = re.compile(
    rf"\b([Tt]he|[Aa]n?)\s+((?:(?:{ADJ})\s+)*)"
    r"(man|woman|lady|boy|girl|villager|customer|neighbour|neighbor|elder|guest|worker|clerk|soldier|peasant)\b"
    rf"(['’]s)?(?:\s+in\s+(?:(?:(?:an?|the)\s+)?((?:[a-z-]+\s+){{0,3}}(?:{GARMENTS}))\b"
    r"|(?!the\b|front\b|back\b|place\b|line\b|charge\b|silence\b|tears\b|turn\b|time\b)([a-z-]+)\b))?"
)


def _sex_age(d: str) -> tuple[bool, int] | None:
    m = re.search(r"(\d+)-year-old[^,.]*?\b(woman|man|girl|boy|lady)\b", d or "", re.I)
    if m:
        return (m.group(2).lower() in ("woman", "girl", "lady"), int(m.group(1)))
    m2 = re.search(r"\b(woman|man|girl|boy|lady)\b[^.]{0,30}?\b(?:aged|in (?:his|her|their))\s+(\d+)s?\b", d or "", re.I)
    if m2:
        return (m2.group(1).lower() in ("woman", "girl", "lady"), int(m2.group(2)))
    return None


def name_people(text: str, framed: list[str], looks: dict[str, str]) -> str:
    """The director's "the young woman", "the burly man", "the old man in indigo" turned into the one person in the
    shot it can mean (sex and age from their sheet, build from its body sentence only - s004's "thin old man" took
    Nguoi lang 2 for his thin goatee - and colour/garment from anywhere); left as it is when none or two fit, for
    prompt_check to stop. Flow cannot tell who a common noun is and drew a stranger for it (Tập 5 s038, s020)."""
    def fits(who: str, adj: list[str], noun: str, wear_words: str) -> bool:
        d = looks.get(who) or looks.get(_base(who)) or ""
        sa = _sex_age(d)
        if noun in ("man", "woman", "lady", "boy", "girl"):
            if not sa or sa[0] != (noun in ("woman", "lady", "girl")):
                return False
        elif not sa:
            return False
        age = sa[1]
        if noun in ("boy", "girl") and age >= 18 or noun in ("man", "woman", "lady", "elder") and age < 16:
            return False
        if noun == "elder" and age < 55:
            return False
        body = next((s for s in re.split(r"(?<=\.)\s+", d) if "year-old" in s), d)   # "A 50-year-old man, tall and burly."
        for a in adj:
            a = a.lower()
            if a == "young" and age >= 40 or a in ("old", "older", "elderly") and age < 55:
                return False
            if a == "middle-aged" and not 38 <= age <= 60:
                return False
            if a in BUILD and not re.search(rf"\b(?:{BUILD[a]})\b", d if a.endswith("-haired") else body, re.I):
                return False
        if wear_words:
            tokens = [tok for tok in wear_words.split() if len(tok) > 2]
            if tokens and not all(re.search(rf"\b{re.escape(tok)}\b", d, re.I) for tok in tokens):
                return False
        return True

    def one(m: re.Match) -> str:
        adj, noun, poss = m.group(2).split(), m.group(3).lower(), m.group(4) or ""
        wear_words = (m.group(5) or m.group(6) or "").strip()
        if any(a.lower() in ("two", "three", "other") for a in adj):
            return m.group(0)
        who = [w for w in framed if fits(w, adj, noun, wear_words)]
        return _ascii(who[0]) + poss if len(who) == 1 else m.group(0)
    return NOUN.sub(one, text)


def look_alike(a: str, b: str) -> bool:
    """Two sheet descriptions ("A 55-year-old Vietnamese woman, ...") of the same sex within 20 years of age: a video
    model mixes such two up when one is painted into the place and the other comes from a reference."""
    x, y = _sex_age(a), _sex_age(b)
    return bool(x and y and x[0] == y[0] and abs(x[1] - y[1]) <= 20)


def crowd_note(crowd_el: str, painted: list[str], chars: list[str], rest: str = "") -> str:
    """The place picture with people already painted in. Tập 5 s005: the model handed the telephone to the moustached
    villager painted in the front and put Ba Suu's blouse on Ba Tu, so a painted person is said to be none of the
    Characters, who look only like their own references."""
    return (f"@{crowd_el} is the place with " + ", ".join(painted) + " already in it, drawn there exactly as they must "
            "look; keep them as drawn there, where they stand, with their own faces and clothes"
            + (f"; none of them is {' or '.join(chars)}, who look only like their own references. " if chars else ". ")
            + rest)


def one_each(names: list[str]) -> list[str]:
    """One name per person: the staging of Tập 5 placed Cường twice in ten scenes, once by his plain name and once in
    his outfit ("Cường (áo trắng)"), so clip s095 drew him and described him again; the outfit's name is kept."""
    out: list[str] = []
    for w in names:
        dressed = next((x for x in names if x != w and _base(x) == _base(w) and "(" in x), None)
        w = dressed if dressed and "(" not in w else w
        if w not in out:
            out.append(w)
    return out


def _present(sc: dict, stand_in: dict[str, str]) -> list[str]:
    seen = []
    for p in (sc.get("staged") or {}).get("present") or []:
        w = p.get("who")
        if isinstance(w, str) and w:
            w = stand_in.get(w, w)
            if w not in seen:
                seen.append(w)
    # A layout can be ready before 3D staging. A voice alone need not be on screen.
    if not seen:
        seen = [q["who"] for q in sc.get("layout") or [] if isinstance(q, dict) and q.get("who")]
        if not seen and sc.get("shot") not in ("object", "hands") and (sc.get("staged") or {}).get("frame") != "insert":
            seen = [x for x in sc.get("cast") or [] if isinstance(x, str) and x]
            if not seen:
                seen = [x for x in sc.get("acting") or {} if x and x != "extra"]
        seen = [stand_in.get(x, x) for x in seen]
    return one_each(seen)


def focus(sc: dict, framed: list[str]) -> str:
    """A close-up can have other people at the edges without focusing on them."""
    if sc.get("shot") in ("close", "extreme_close"):
        for name in [*(sc.get("speakers") or []), *(sc.get("cast") or [])]:
            who = next((x for x in framed if isinstance(name, str) and _base(x) == _base(name)), "")
            if who:
                return who
    return ""


def _in_frame(sc: dict, stand_in: dict[str, str]) -> list[str]:
    """For an overcrowded stage, frame only the named principals and foreground listeners
    if the director explicitly asked for a tighter view. Preserve numbered ensembles."""
    visible = _camera_cast(sc, stand_in)
    if len(visible) <= 3:
        return visible
    picture = str(sc.get("image_prompt") or "")
    action = " ".join([str(sc.get("video_prompt") or ""), *(str(t.get("what") or "") for t in sc.get("tests") or [] if t.get("must"))])
    if not re.search(r"\b(alone|only|blurred heads|over the shoulder)\b", picture+" "+action, re.I):
        return visible
    if re.search(r"\b(?:[4-9]|\d{2,}|four|five|six|seven|eight|nine|ten) (?:small |whole )*(?:figures|people|men|women|villagers)\b", picture+" "+action, re.I):
        return visible
    mentioned = set()
    text = picture + " " + action
    for w in sorted(visible, key=lambda n: -len(_base(n))):
        text, count = re.subn(r"(?<!\w)" + re.escape(_base(w)) + r"(?!\w)", " ", text, flags=re.I)
        if count:
            mentioned.add(w)
    required = {_base(w) for w in [*(sc.get("speakers") or []), *(sc.get("acting") or {})] if isinstance(w, str)}
    if 1 <= len(mentioned) <= 3 and required <= {_base(w) for w in mentioned}:
        return [w for w in visible if w in mentioned]
    return visible


def _camera_cast(sc: dict, stand_in: dict[str, str]) -> list[str]:
    """Who the staged camera sees: nobody in an insert; else everyone standing within its field of view (a few degrees
    of slack), with the shot's subject and over-the-shoulder person always in. Without a camera, everyone present.
    Tập 5's telephone insert listed the four people at the stall as "the only people who appear" (2026-12-11)."""
    st = sc.get("staged") or {}
    here = _present(sc, stand_in)
    # the storyboard's layout is the picture the director placed people in: trust it over the camera cone, which
    # counted Hanh and Nguoi lang 2 standing far behind a close-up of Cuong (Tập 5 s085: the words-only Nguoi lang 2
    # gave Cuong his grey suit jacket) and dropped Ba Suu the insert of Cuong's wrist shows beyond it (s062)
    lay = [stand_in.get(q.get("who") or "", q.get("who") or "") for q in sc.get("layout") or [] if isinstance(q, dict)]
    lay = [w for w in lay if w]
    if lay:
        keep = [stand_in.get(st.get(k) or "", st.get(k) or "") for k in ("on", "over")]
        dressed = {_base(x): x for x in here if "(" in x}
        out = []
        known = {_base(x) for x in here}
        keep = [x for x in keep if x and _base(x) in known]   # "on" may be a thing (the telephone), never cast
        for w in keep + lay:
            w = dressed.get(w, w) if "(" not in w else w
            if w not in out and (_base(w) in known or w in keep):
                out.append(w)
        return one_each(out)
    if st.get("frame") == "insert" or sc.get("shot") == "object":
        return []
    cam = st.get("camera") or {}
    if not st.get("present") or not cam.get("dir") or not cam.get("hfov"):
        return here
    dx, dy = cam["dir"]
    norm = math.hypot(dx, dy) or 1.0
    keep = {stand_in.get(st.get(k) or "", st.get(k) or "") for k in ("on", "over")} - {""}
    seen = []
    for q in st.get("present") or []:
        w = q.get("who")
        if not isinstance(w, str) or not w:
            continue
        w = stand_in.get(w, w)
        vx, vy = (q.get("x") or 0) - cam.get("x", 0), (q.get("y") or 0) - cam.get("y", 0)
        d = math.hypot(vx, vy)
        ang = math.degrees(math.acos(max(-1.0, min(1.0, (vx * dx + vy * dy) / ((d or 1.0) * norm))))) if d > 0.05 else 180
        if (w in keep or ang <= cam["hfov"] / 2 + 5) and w not in seen:
            seen.append(w)
    dressed = {_base(x): x for x in here if "(" in x}
    return one_each([dressed.get(w, w) if "(" not in w else w for w in seen])


SEAT = re.compile(r"\b(bench|seat|stool|bed|mat|cot|hammock|chair|armchair|sofa|couch|daybed)\b", re.I)


def dividers(plan: dict | None) -> list[dict]:
    """The things people stand on one side or the other of: the plan's own word for it (a landmark's `divides`, the
    director's: a counter, a low wall, a fence between yards). A plan made before it said so is read by shape: long,
    low but waist-high, standing on the ground (a shelf on legs is not one), never a seat (Tập 5 s079/s081: "the low
    split-bamboo bench runs across the near foreground")."""
    marks = [lm for lm in (plan or {}).get("landmarks") or [] if isinstance(lm, dict)]
    if any("divides" in lm for lm in marks):
        return [lm for lm in marks if lm.get("divides")]
    out = []
    for lm in marks:
        w, d, h = float(lm.get("w") or 0), float(lm.get("d") or 0), float(lm.get("h") or 0)
        if 0.7 <= h <= 1.3 and max(w, d) >= 2 and min(w, d) <= 1 and float(lm.get("z") or 0) <= 0.3 \
                and not SEAT.search(str(lm.get("what") or "")):
            out.append(lm)
    return out


def _axes(lm: dict) -> tuple[str, str, float, float, float, float]:
    """(the axis crossing it, the axis along it, its middle on each, half its thickness, half its length)."""
    w, d = float(lm.get("w") or 0), float(lm.get("d") or 0)
    across = "x" if w < d else "y"
    along = "y" if across == "x" else "x"
    return across, along, float(lm[across]), float(lm[along]), min(w, d) / 2, max(w, d) / 2


# What a place's pictures must never show is the place's own (its floor plan's `never`, written by the director):
# one sentence for every clip of every place ("no water anywhere", "the big banyan tree stays visible") was the tea
# stall's of Tập 5 and told the mine office and Tập 4's duck pond the same (2026-12-12). "Only one X" is said of each
# prop or dividing thing the plan has once (a telephone said "beside him" while the place picture already had one on
# the counter became two: Tập 5 clip 3).
PROP_MAX = 1.5    # m: a thing of the place this small is a prop a person stands at (a telephone, a kettle, a stool)
PROP_TOP = 2.0    # m: anything taller (a post, a wall, a door) is the building
PROP_REACH = 1.5  # m: a thing that begins higher (a hanging bulb, a roof) is out of reach


def is_prop(lm: dict) -> bool:
    """A small thing of the place a person stands at and handles: the plan's own word for it (a landmark's `prop`,
    the director's: a telephone, a kettle, a bicycle, a hand cart), else, for a plan made before, its size and height
    (never a word list)."""
    if "prop" in lm:
        return bool(lm.get("prop")) and not lm.get("divides")
    try:
        size = max(float(lm.get("w") or 0), float(lm.get("d") or 0))
        thin, h = min(float(lm.get("w") or 0), float(lm.get("d") or 0)), float(lm.get("h") or 0)
        return 0 < size <= PROP_MAX and h < PROP_TOP and float(lm.get("z") or 0) <= PROP_REACH \
            and not lm.get("divides") and h >= 0.05 and not (thin <= 0.2 and h >= 0.8)   # a panel of a wall: door, window
    except (TypeError, ValueError):
        return False


def place_rules(plan: dict | None) -> str:
    """What every clip of this place says of it: the plan's `never`, and "only one" of each prop or dividing thing
    the plan has exactly once."""
    marks = [m for m in (plan or {}).get("landmarks") or [] if isinstance(m, dict) and m.get("what")]
    names = [str(m["what"]) for m in marks]
    div = [id(m) for m in dividers(plan)]
    once = [str(m["what"]) for m in marks if names.count(str(m["what"])) == 1 and (id(m) in div or is_prop(m))
            and not plural(str(m["what"]))]
    out = str((plan or {}).get("never") or "").strip()
    # Google's guide: no "no"/"don't" - what must not be drawn is listed as nouns (a "No river, ..." sentence)
    out = re.sub(r"(^|(?<=[.;]\s))No (?=[^.;]+)", r"\1Absent from every shot: ", out)
    if once:
        out = (out.rstrip(".") + ". " if out else "") + "Only one of each: " + ", ".join(f"one {w}" for w in once) + "."
    return out


def keeper_side(plan: dict | None, lm: dict) -> tuple[int, list[str]]:
    """Which side of a divider is the keeper's (+1/-1, 0 when the plan says nothing): the side of a spot described as
    "behind" it ("Bà Tư behind the counter"), and the words of those spots (who belongs there)."""
    across, along, c0, a0, half, length = _axes(lm)
    sign, about = 0, []
    spots = [sp for sp in ((plan or {}).get("spots") or {}).values() if isinstance(sp, dict)]
    flagged = any("keeper" in sp for sp in spots)   # the plan's own word (sets.PLAN_RULES); older plans: "behind" in its words
    for sp in spots:
        if not (sp.get("keeper") if flagged else re.search(r"\bbehind\b", str(sp.get("about") or ""), re.I)):
            continue
        v = float(sp.get(across) or 0) - c0
        if abs(v) > half / 2 and abs(float(sp.get(along) or 0) - a0) <= length + 0.5:
            sign = 1 if v > 0 else -1
            about.append(str(sp.get("about") or ""))
    return sign, about


def away_shot(sc: dict, on: str, here: list[str]) -> bool:
    """The shot's subject is somewhere else (Tập 5 s085: Thinh on the mine's telephone, staged at the empty stall):
    not staged here, and either nobody is staged here or the director's picture is of that one person alone. A busy
    scene that lost its subject is not an away shot but a staging fault (a re-stage once lost Cuong from scene 64)."""
    if not on or not sc.get("image_prompt") or any(_base(on) == _base(x) for x in here):
        return False
    alone = re.search(rf"exactly one person\b[^.]*\b{re.escape(_base(on))}", str(sc["image_prompt"]), re.I)
    return not here or bool(alone)


def side_thing(plan: dict, lm: dict, sign: int) -> str:
    """The nearest sizeable thing on one side of a divider, to name that side by ("the packed-earth road side", "the
    bamboo shelf of clay jars side"): "the customers' side" was itself a word for people Flow could draw."""
    across, along, c0, a0, half, length = _axes(lm)
    span = {"x": "w", "y": "d"}
    best, dist = "", 1e9
    for o in plan.get("landmarks") or []:
        # within reach of a person (a shelf on legs, z 0.6, yes; a roof, a canopy, a hanging bulb no), big enough to name
        if o is lm or float(o.get("z") or 0) >= 1.2 or float(o.get("w") or 0) * float(o.get("d") or 0) < 0.5:
            continue
        v = float(o.get(across) or 0) - c0
        # facing it across its length (a bench off its end is no name for that side)
        if (v > 0) != (sign > 0) or abs(v) <= half + 0.3 or abs(float(o.get(along) or 0) - a0) > length + 0.5:
            continue
        # how far its near edge is: the paddy beyond the stall's back is farther than the shelf (Tập 5 named the
        # keeper's side "the flooded rice paddy side" in prompts that say "no water anywhere")
        edge = abs(v) - float(o.get(span[across]) or 0) / 2
        if edge < dist:
            best, dist = str(o.get("what") or ""), edge
    return best


def sides_of(sc: dict, plan: dict | None, stand_in: dict[str, str], framed: list[str],
             plate_angle: str = "") -> list[dict]:
    """Which side of a divider (see dividers()) each person in the shot stands on, from the place's floor plan.
    [{"what", "front": [...], "behind": [...], "cam": "front"|"behind"|"along"}]: "behind" is the keeper's side (a spot
    the plan describes as behind it), so the words never depend on where the camera is - Tập 5 s034's picture was
    drawn from the customers' side while the staged camera stood behind the counter, and "the camera's side" said the
    opposite of the picture. Without a keeper's spot the sides are "a" and "b". At most one divider: the one most of
    them stand at (two gave the clip check two answers for one person, s079). Someone standing in the counter's own
    footprint is the staging's fault (staging_check), not a side; someone past its ends is on neither side."""
    if not plan or not framed:
        return []
    st = sc.get("staged") or {}
    cams = plan.get("cams") or {}
    view_key = plate_angle or st.get("view") or ""
    cam = cams.get(view_key) or st.get("camera") or {}   # the plate's own camera: the picture Flow keeps
    spot = {stand_in.get(q.get("who") or "", q.get("who") or ""): q for q in st.get("present") or [] if isinstance(q, dict)}
    spot_base = {_base(k): v for k, v in spot.items() if k}
    best: dict | None = None
    for lm in dividers(plan):
        across, along, c0, a0, half, length = _axes(lm)
        sign, _ = keeper_side(plan, lm)
        side: dict[int, list[str]] = {}
        for who in framed:
            q = spot.get(who) or spot_base.get(_base(who))
            if not q or abs(float(q.get(along) or 0) - a0) > length + 0.5:
                continue
            v = float(q.get(across) or 0) - c0
            if abs(v) >= half / 2:
                side.setdefault(1 if v > 0 else -1, []).append(who)
        if not side:
            continue
        def cam_side(c: dict) -> str:
            if c.get(across) is None:
                return ""
            cv = float(c[across]) - c0
            return "along" if abs(cv) <= half else "behind" if (cv > 0) == (sign > 0) else "front"
        shot_cam = cam_side(st.get("camera") or {})
        plate_cam = cam_side(cam)
        if sign:
            got = {"what": str(lm.get("what") or "counter"), "front": side.get(-sign, []), "behind": side.get(sign, []),
                   # the plate's camera and the shot's on different sides: no words about the camera at all (s034
                   # said "past Ba Tu's shoulder" and "the counter between the camera and Ba Tu" in one shot)
                   "cam": plate_cam if not shot_cam or shot_cam == plate_cam else "",
                   "front_lm": side_thing(plan, lm, -sign), "behind_lm": side_thing(plan, lm, sign)}
        else:
            got = {"what": str(lm.get("what") or "counter"), "a": side.get(1, []), "b": side.get(-1, [])}
            if not (got["a"] and got["b"]):
                continue
        if best is None or sum(len(v) for v in side.values()) > best["_n"]:
            best = {**got, "_n": sum(len(v) for v in side.values())}
    if best is None:
        return []
    best.pop("_n")
    return [best]


def sides_words(sc: dict, plan: dict | None, stand_in: dict[str, str], framed: list[str],
                plate_angle: str = "") -> str:
    """sides_of() in words for Flow. Tập 5's opening at the tea stall: the shots over Cuong's shoulder from behind the
    counter never said the counter was between the camera and him, and Flow put Cuong, then Ba Suu, on Ba Tu's side of
    it, with a second table and telephone for the customers (owner, 2026-12-12). The sides are the place's own (in
    front of it, behind it), as the owner's hand-written fixes said them ("on the road side", "inside the stall")."""
    out = []
    names = lambda xs: ", ".join(_ascii(x) for x in xs)
    verb = lambda xs: "stands" if len(xs) == 1 else "stand"
    for s in sides_of(sc, plan, stand_in, framed, plate_angle=plate_angle):
        what = s["what"]
        if "front" in s:
            front, behind = s["front"], s["behind"]
            fw = f", on the {s['front_lm']} side" if s.get("front_lm") else ""
            bw = f", on the {s['behind_lm']} side" if s.get("behind_lm") else ""
            if front and behind:
                out.append(f"{names(front)} {verb(front)} in front of the {what}{fw}; {names(behind)} "
                           f"{verb(behind)} behind it{bw}; nobody crosses it or stands past either end of it, and there is "
                           f"only one {what}.")
            elif front:
                out.append(f"{names(front)} {verb(front)} in front of the {what}{fw}, never behind it or past "
                           f"either end of it; there is only one {what}.")
            else:
                out.append(f"{names(behind)} {verb(behind)} behind the {what}{bw}, never in front of it or past "
                           f"either end of it; there is only one {what}.")
            if s["cam"] == "behind" and front:
                # s020 (owner, 2026-12-12): the stall's counter stops at a post inside the picture; Cuong, put beside its
                # open end, was inside the stall in shot 1 and beyond the counter in shot 2
                out.append(f"The camera is behind the {what}, looking out over it: the {what} is in the near foreground "
                           f"and {names(front)} {'is' if len(front) == 1 else 'are'} beyond it, the {what} in front of "
                           f"{'him or her' if len(front) == 1 else 'each of them'}; nobody stands beside "
                           "either end of it.")
            elif s["cam"] == "front" and behind:
                out.append(f"The {what} is between the camera and {names(behind)}.")
        else:
            out.append(f"The {what} stands between them: {names(s['a'])} on one side of it, "
                       f"{names(s['b'])} on the other; nobody crosses it or stands past either end of it, and there is "
                       f"only one {what}.")
    return " ".join(out)


def same_place_before(scenes: list[dict], i: int, reach: int = 3) -> int | None:
    """For an insert (a thing, nobody in it): the scene just before at the same place and time, whose place picture it
    keeps. Tập 5 s003, the telephone right after Cuong shouted into it at the stall, took the place's "looking west"
    picture and Flow drew it on a window ledge over open fields, nothing of the stall around it (owner, 2026-12-12)."""
    sc = scenes[i]
    st = sc.get("staged") or {}
    if not (st.get("frame") == "insert" or sc.get("shot") == "object"):
        return None
    for j in range(i - 1, max(-1, i - 1 - reach), -1):
        pj = scenes[j]
        sj = pj.get("staged") or {}
        if pj.get("place") != sc.get("place") or str(sj.get("time") or "") != str(st.get("time") or ""):
            return None
        if not (sj.get("frame") == "insert" or pj.get("shot") == "object"):
            return j if _looks_alike(st.get("camera") or {}, sj.get("camera") or {}) else None
    return None


def _looks_alike(a: dict, b: dict, slack: float = 10.0) -> bool:
    """Two staged cameras looking within the second's half field of view (+slack degrees) of each other, or either
    without a direction. s077's bulb insert would have taken scene 74's picture with the bulb 124 degrees behind it."""
    if not a.get("dir") or not b.get("dir"):
        return True
    (ax, ay), (bx, by) = a["dir"], b["dir"]
    cos = (ax * bx + ay * by) / ((math.hypot(ax, ay) or 1) * (math.hypot(bx, by) or 1))
    return math.degrees(math.acos(max(-1.0, min(1.0, cos)))) <= float(b.get("hfov") or 60) / 2 + slack


def pick_refs(order: list[str], speaks: dict[str, int], subject: dict[str, int], framed: dict[str, int],
              k: int = MAX_CHARS, weight: dict[str, int] | None = None,
              on_screen: set[str] | None = None) -> list[str]:
    """The k people of a clip who go in as Characters: on-screen people always outrank unseen off-screen voices, then
    who speaks most, who the camera is on, who is seen most, and who matters most in the whole episode (`weight`)."""
    weight = weight or {}
    rank = sorted(order, key=lambda x: (-(1 if on_screen is None or x in on_screen else 0),
                                        -speaks.get(x, 0), -subject.get(x, 0), -framed.get(x, 0),
                                        -weight.get(x, 0), order.index(x)))
    return rank[:k]


def where_words(spot: dict) -> str:
    """A storyboard layout entry (x 0-1, size as part of the frame height, facing) in plain picture words."""
    x, size = float(spot.get("x", 0.5)), float(spot.get("size", 0.5))
    side = "on the left" if x < 0.33 else "in the middle" if x < 0.67 else "on the right"
    depth = ("close to the camera, seen from the waist up" if size > 1.2 else "in the middle distance" if size >= 0.6
             else "farther back, small in the picture")
    facing = {"front": "facing the viewer", "back": "with the back to the viewer", "left": "turned to the left",
              "right": "turned to the right"}.get(str(spot.get("facing") or ""), "")
    pose = {"sit": "sitting", "squat": "squatting", "lie": "lying"}.get(str(spot.get("pose") or ""), "standing")
    return ", ".join(w for w in (pose, side, depth, facing) if w)


def crowd_spec(scenes_of_clip: list[dict], crowd: list[str], stand_in: dict[str, str], view: str = "") -> dict[str, str]:
    """Where each crowd person stands, from the clip's scene whose storyboard layout shows most of them (the
    widest): {person: words}. A person no layout places gets no words (the picture puts them by the others).
    Only scenes seen from the plate's own side (`view`) count: s141's plate behind the counter took its people from
    scene 143, shot from the road, and painted Ba Tu outside the counter facing the camera; Flow then drew a second
    Ba Tu with her back to it where shot 1 wanted her."""
    if view:
        scenes_of_clip = [sc for sc in scenes_of_clip if (sc.get("staged") or {}).get("view") == view] or scenes_of_clip[:1]
    best: dict[str, str] = {}
    for sc in scenes_of_clip:
        got = {}
        for spot in sc.get("layout") or []:
            who = stand_in.get(spot.get("who") or "", spot.get("who") or "")
            if who in crowd and who not in got:
                got[who] = where_words(spot)
        if len(got) > len(best):
            best = got
    # someone the camera looks past (staged "over") stands where the shot puts them, near the camera with their back to
    # it: s160's plate painted Hanh in the middle distance and Flow added a second Hanh in the near foreground
    for sc in scenes_of_clip:
        over = stand_in.get((sc.get("staged") or {}).get("over") or "", (sc.get("staged") or {}).get("over") or "")
        if over in crowd:
            spot = next((q for q in sc.get("layout") or [] if stand_in.get(q.get("who") or "", q.get("who")) == over), {})
            others_x = [float(q.get("x", 0.5)) for q in sc.get("layout") or []
                        if stand_in.get(q.get("who") or "", q.get("who")) != over]
            default_x = 0.1 if others_x and sum(others_x) / len(others_x) > 0.55 else 0.9
            best[over] = where_words({**spot, "size": 1.5, "facing": "back",
                                      "x": spot.get("x", default_x) if spot.get("x", 0.5) != 0.5 else default_x})
    return best


def _light_kind(light: str) -> str:
    l = (light or "").lower()
    return "night" if "night" in l else "dusk" if ("dusk" in l or "evening" in l) else "day"


def drawn(spec: dict) -> dict:
    """What a crowd plate is painted from: the people and where they stand, the place picture, day or night, and who
    is on which side - not the wording (a reworded side sentence took the approval of 8 good plates). A part the spec
    does not have (older specs had no light, no sides) is None."""
    light = spec.get("light")
    return {"people": sorted([str(p.get("who")), str(p.get("where") or "")] for p in spec.get("people") or []),
            "plate": spec.get("plate"), "place": spec.get("place"),
            "light": _light_kind(str(light)) if light else None, "sides": spec.get("sides_of")}


def load_approved(folder: Path) -> dict[str, dict]:
    """{plate key: drawn() of the spec it was painted from}. approved.json is a plain list of keys (as the owner's
    approvals were written): each is tied to the spec on disk next to it, the one the plate was drawn from - which
    write_crowd_spec() never overwrites once approved."""
    f = folder / "approved.json"
    if not f.exists():
        return {}
    out = {}
    for k in json.loads(f.read_text(encoding="utf-8")):
        sf = folder / f"{k}.json"
        if sf.exists():
            try:
                out[k] = drawn(json.loads(sf.read_text(encoding="utf-8")))
            except ValueError:
                pass
    return out


def crowd_ok(approved: dict[str, dict], key: str, spec: dict) -> bool:
    """The plate approved for `key` still fits `spec`: every part the approved spec had is the same."""
    if key not in approved:
        return False
    new = drawn(spec)
    return all(v is None or new.get(k) == v for k, v in approved[key].items())


def write_crowd_spec(folder: Path, key: str, spec: dict, approved: dict[str, dict]) -> bool:
    """Write a crowd plate's spec. An approved plate whose spec changed in what is drawn is held (True): its own spec
    file stays (the one it was painted from) and the new spec waits as <key>.pending.json for the plate to be drawn
    again. Approvals are never edited here (Tập 5 s141: approved by name, the plate of the old spec stayed in use)."""
    folder.mkdir(parents=True, exist_ok=True)
    if key in approved and not crowd_ok(approved, key, spec):
        (folder / f"{key}.pending.json").write_text(json.dumps(spec, ensure_ascii=False, indent=1), encoding="utf-8")
        return True
    if key not in approved:
        (folder / f"{key}.json").write_text(json.dumps(spec, ensure_ascii=False, indent=1), encoding="utf-8")
    (folder / f"{key}.pending.json").unlink(missing_ok=True)
    return False


def crowd_people(scenes_of_clip: list[dict], crowd: list[str], stand_in: dict[str, str], view: str) -> list[str]:
    """Who a crowd plate may hold: the crowd people framed in a scene seen from the plate's own side. s141's Ba Suu,
    only in shot 3 from the road, was painted into the plate behind the counter, where the script has nobody."""
    if not view:
        return crowd
    seen = set()
    for sc in scenes_of_clip:
        if (sc.get("staged") or {}).get("view") != view:
            continue
        st = sc.get("staged") or {}
        for w in [q.get("who") for q in sc.get("layout") or [] if isinstance(q, dict)] + [st.get("on"), st.get("over")]:
            if w:
                seen.add(stand_in.get(w, w))
    return [x for x in crowd if x in seen]


def short_look(description: str) -> str:
    """A painted person in a few words: their head (hair, headscarf) and what they wear, enough for Flow to tell two
    painted people apart (Tập 5 s141 had only "Ba Tu is already painted", "Ba Suu is already painted")."""
    bits = [c.strip() for c in re.split(r"[.;]", description)
            if re.search(r"\b(headscarf|scarf|hat|hair|bun|braid)\b", c, re.I) and not re.search(r"year-old", c)][:1]
    bits += [re.sub(r"^(?:he|she|they)\s+wears?\s+", "", c.strip(), flags=re.I) for c in re.split(r"[.;]", description)
             if re.search(r"\b(shirt|undershirt|singlet|vest|blouse|tunic|jacket|coat|dress)\b", c, re.I)
             and not re.search(r"year-old", c)][:1]
    return _clauses(", ".join(b[0].lower() + b[1:] for b in bits if b), 140)


def painted_words(who: str, description: str, crowd_el: str) -> str:
    look = short_look(description)
    return (f"{_ascii(who)}{f' ({look})' if look else ''} is already painted in @{crowd_el}: draw {_ascii(who)} only "
            f"there, exactly once, never a second copy anywhere.")


def described(name: str, look: str, seen: bool, voice: str = "") -> str:
    """A person with no reference picture in this clip, drawn from their character sheet's words."""
    if seen:
        return f"{name} has no reference picture: draw {name} exactly as this description: {look.strip()}"
    return (f"{name} is only heard from off screen, never seen"
            + (f"; {name}'s voice: {voice.strip()}" if voice.strip() else "") + ".")


def _speaker(sc: dict, here: list[str]) -> str:
    """Who says this scene's line, as the person standing there ("Cường" speaking is the "Cường (áo trắng)" present)."""
    sp = [s for s in sc.get("speakers") or [] if isinstance(s, str)]
    if not sp:
        return ""
    return next((n for n in here if _base(n) == _base(sp[0])), sp[0])


def _era(sb: dict) -> str:
    """The period look's first sentence (where and when), whole: cut at a fixed length it ended mid-word."""
    look = str(sb.get("period_look") or "")
    return (look.split(": ")[0].split(". ")[0].strip().rstrip(".") + ".") if look else ""


def moved_view(st: dict) -> bool:
    """The restager moved the camera only to get it out of something ("camera was in banyan canopy"): that view is not
    the director's (s062 shot 2). Its other rules are: "rule a" turns the camera round over the shoulder of the one
    spoken to, and s009 shot 2, told to keep the clip's view from the road, got a second stall behind the villagers."""
    return str(st.get("auto") or "").startswith("camera was in")


REACH = 1.2   # m on the floor plan: within arm's reach of a thing, a step at most
FACING_REACH = 2.4   # m: a prop the staging has someone face (handle, look at) this near is the one they stand at
AT_RE = re.compile(r"(.+?) (?:stands right at|sits right beside) the (.+?), close enough")   # at_thing's words, parsed
QUANTITY = {"pair", "set", "pile", "stack", "bundle", "bunch", "heap", "row", "couple", "piece", "sack", "string"}


def near_prop(plan: dict | None, x: float, y: float, sitting: bool = False) -> dict | None:
    """The prop of the place within reach of a spot (the nearest), or None: any small thing of the floor plan
    (is_prop: the plan's own `prop`, else its size and height: a telephone, a kettle, a stool, a bicycle), not only the
    telephone (owner, 2026-12-12: "sau này không phải điện thoại thì có check không"); posts, walls and doors are too
    tall, a hanging lamp too high, a counter is a divider. Someone `sitting` is never tied to a seat (the stool under
    them: "Cuong stands right at the wooden stool" while he sat on it)."""
    best, dist = None, REACH
    for lm in (plan or {}).get("landmarks") or []:
        if not isinstance(lm, dict) or not is_prop(lm) or (sitting and SEAT.search(str(lm.get("what") or ""))):
            continue
        try:
            d = math.hypot(x - float(lm["x"]), y - float(lm["y"]))
        except (KeyError, TypeError, ValueError):
            continue
        if d <= dist:
            best, dist = lm, d
    return best


def noun(thing: str) -> str:
    """The word a thing is called by: 'black rotary-dial telephone' -> 'telephone', 'bamboo shelf of clay jars' ->
    'shelf', 'pair of wooden clogs' -> 'clogs'."""
    parts = re.split(r"\s+(?:of|with|for|on|in|by)\s+", thing.strip().lower())
    words = re.findall(r"[a-z]+", parts[0]) or [thing.lower()]
    if words[-1] in QUANTITY and len(parts) > 1:
        words = re.findall(r"[a-z]+", parts[1]) or words
    return words[-1]


def plural(thing: str) -> bool:
    """'soot-blackened aluminium pots': several of them, never 'only one'."""
    n = noun(thing)
    return n.endswith("s") and not n.endswith(("ss", "us", "is"))


def edge_gap(lm: dict, p: dict) -> float:
    """How far a staged person stands from the edge of a landmark's footprint (0 inside it); far when unknown."""
    try:
        dx = max(0.0, abs(float(p["x"]) - float(lm["x"])) - float(lm.get("w") or 0) / 2)
        dy = max(0.0, abs(float(p["y"]) - float(lm["y"])) - float(lm.get("d") or 0) / 2)
    except (KeyError, TypeError, ValueError):
        return 0.0 if "x" not in p else 99.0
    return math.hypot(dx, dy)


def at_words(who: str, what: str, sitting: bool) -> str:
    return (f"{who} sits right beside the {what}" if sitting else f"{who} stands right at the {what}") + \
        ", close enough to touch it; it is in the shot beside them"


def at_thing(sc: dict, here: list[str], names, plan: dict | None = None, stand_in: dict[str, str] | None = None) -> list[str]:
    """Who the staging puts at a thing of the place, said in words: s110 put Ba Tu mid-counter with the telephone at
    the far end of the place picture, and Flow gave her a second receiver out of nowhere.

    With the place's floor plan: whoever stands or sits within reach of any prop of the place (near_prop) in every
    shot that frames them, whether the shot speaks of it or not (Cuong stays 1 m from the stall's telephone in all 25
    stall scenes, yet only the shots that named it said so: by his hand in s004, across the counter in s020, owner
    2026-12-12); and whoever the staging has face a prop of the plan within FACING_REACH (Ba Suu 1.6 m from the
    telephone whose receiver she holds, s058-s072). A bigger thing they face is said only when the shot names it.
    Nameless people are named as the stand-in who plays them (Nguoi lang 2 by the stool, s006)."""
    stand_in = stand_in or {}
    text = " ".join([sc.get("video_prompt") or ""] + [t.get("what") or "" for t in sc.get("tests") or []]).lower()
    people = {_base(n) for n in here}
    st = sc.get("staged") or {}
    actor = lambda w: _base(stand_in.get(w, w))  # noqa: E731
    out = []
    for p in st.get("present") or []:
        who = str(p.get("who") or "")
        if actor(who) in people and isinstance(p.get("x"), (int, float)) and isinstance(p.get("y"), (int, float)):
            sitting = str(p.get("pose") or "") == "sit"
            lm = near_prop(plan, p["x"], p["y"], sitting)
            if lm:
                out.append(names(at_words(actor(who), lm["what"], sitting)))
    labels = {_base(str(q.get("who") or "")) for q in st.get("present") or [] if isinstance(q, dict)}
    marks = {str(m.get("what") or ""): m for m in (plan or {}).get("landmarks") or [] if isinstance(m, dict)}
    marks.update({str(t.get("what") or ""): {**t, "prop": True} for t in st.get("lying") or [] if isinstance(t, dict)})
    for p in st.get("present") or []:
        thing, who = str(p.get("faces") or ""), str(p.get("who") or "")
        if not thing or actor(who) not in people or _base(thing) in people | labels or thing in ("north", "south", "east", "west"):
            continue   # a person they look at is no thing they stand at (s100: "the thin neighbour woman")
        lm = marks.get(thing)
        if plan and lm is None:
            continue
        if str(p.get("pose") or "") == "sit" and SEAT.search(thing):   # the bed they sit on (s053)
            continue
        if lm is not None and is_prop(lm):
            try:
                far = math.hypot(float(p["x"]) - float(lm["x"]), float(p["y"]) - float(lm["y"])) > FACING_REACH
            except (KeyError, TypeError, ValueError):
                far = False
            if far:
                continue
        elif not re.search(rf"\b{re.escape(noun(thing))}(?:e?s)?\b", text):   # a bigger thing: only when the shot names it
            continue
        elif lm is not None and edge_gap(lm, p) > REACH:   # and they stand at it (s118: Ba Tu 3.45 m from the doors)
            continue
        out.append(names(at_words(actor(who), thing, str(p.get("pose") or "") == "sit")))
    return list(dict.fromkeys(out))


def stand_ins_named(t: str, stand_in: dict[str, str]) -> str:
    """Each stand-in label ("the village man in the queue") turned into its actor's name, without the article, longest
    label first so a shorter one never lands inside a longer one (s004's movement read "the Nguoi lang 2")."""
    for label, who in sorted(stand_in.items(), key=lambda kv: -len(kv[0])):
        t = re.sub(rf"\b(?:[Tt]he|[Aa]n?) {re.escape(label)}", _ascii(who), t).replace(label, _ascii(who))
    return t


def _replace_cast_names(t: str, people_list: list[str]) -> str:
    """Replace full outfit names ('Cường (áo trắng)') and base names ('Cường') longest-first with plain ASCII names,
    then fold any remaining Vietnamese diacritics without cutting parenthetical phrases."""
    pairs: dict[str, str] = {}
    for n in people_list:
        if not n:
            continue
        asc = _ascii(n)
        pairs[n] = asc
        pairs[_base(n)] = asc
        if "(" in n:
            pairs[f"{asc} ({n.split('(', 1)[1]}"] = asc
    for raw, asc in sorted(pairs.items(), key=lambda kv: -len(kv[0])):
        if raw and raw != asc:
            t = re.sub(rf"(?<!\w){re.escape(raw)}(?!\w)", asc, t)
    return _fold_ascii(t)


def director(sc: dict, stand_in: dict[str, str], here: list[str], framed: list[str] | None = None,
             plan: dict | None = None) -> str:
    """What the director asked of a shot beyond its camera and movement, in the shot's own words: the checks that must
    hold (where each person stands, what they hold - the 'tests' the pictures were judged by), each face's acting and
    the sound effect at its moment. Owner 2026-12-11: "Nhớ đảm bảo các cảnh đủ ý đạo diễn"."""
    def names(t: str) -> str:
        t = stand_ins_named(t, stand_in)
        return _replace_cast_names(t, list(here) + list(stand_in.values()))
    out = []
    must = [names(t["what"]).rstrip(".") for t in sc.get("tests") or [] if t.get("must") and t.get("what")]
    # only who the frame shows: s003's empty telephone insert said "Cuong stands right at the telephone"
    active = here if framed is None else framed
    must += [x for x in at_thing(sc, active, names, plan, stand_in) if x not in must]
    if must:
        out.append("Must show: " + "; ".join(must) + ".")
    extras_here = [w for w in active if w in set(stand_in.values())]
    def act_who(n: str) -> str:
        if n == "extra" and len(extras_here) == 1:
            return _ascii(extras_here[0])
        return _ascii(stand_in.get(n, n))
    acting = "; ".join(f"{act_who(n)}: {names(str(v))}" for n, v in (sc.get("acting") or {}).items()
                       if n != "extra" or len(extras_here) == 1)
    if acting:
        out.append(f"Acting: {acting}.")
    if sc.get("sfx"):
        out.append(f"Sound effect at {float(sc.get('sfx_at') or 0):.1f}s into the shot: {sc['sfx']}.")
    if sc.get("place_sound"):
        out.append(f"Ambience: {sc['place_sound']}.")
    return " ".join(out)


def no_sides(vp: str) -> str:
    """The movement line without where people stand: the checks ("Must show") place them, and the movement line was
    written for an older staging - s156's "the man at the left edge stays still" against "Cuong is at the right edge"
    drew a stranger at the left edge."""
    vp = re.sub(r",? (?:at|on) the (?:far )?(?:left|right)(?: edge| side)?(?: of the frame)?\b", "", vp)
    return re.sub(r"\s+,", ",", vp)


def clip_light(shots: list[str], when: str) -> str:
    """One light for every shot of a clip, the darkest any shot asks for: the place pictures are daylight, and a shot
    whose checks named no light was drawn in daylight between night shots (Tập 5 s088 shot 1; s070, s062 by day on a
    Sunday evening)."""
    text = " ".join(shots)
    # any case: the director writes "it is night:" (s056, s079, s081, s083 got dusk and night together)
    m = re.search(r"\bit is night[^;.]*", text, re.I) or re.search(r"\bit is (?:dusk|evening)[^;.]*", text, re.I)
    if m:
        return f"Light in every shot, the same from the first frame to the last: {m.group(0)[6:]}."
    if re.search(r"\b(evening|dusk|sunset)\b", when or "", re.I):
        return "Light in every shot, the same from the first frame to the last: dusk, the sky dimming, low light."
    if re.search(r"\b(night|midnight)\b", when or "", re.I):
        return ("Light in every shot, the same from the first frame to the last: night, dark sky, lit only by the "
                "lights the place itself has.")
    return ""


def one_light(shots: list[str], light: str) -> list[str]:
    """Every shot says the clip's one light: s056's clip light was night while shot 2's checks still said "it is dusk:
    dim sky", and the prompt carried both."""
    m = re.search(r":\s*(night|dusk)\b", light or "", re.I)
    if not m:
        return shots
    target = m.group(1).lower()
    other = "dusk|evening" if target == "night" else "night"
    out = []
    for s in shots:
        s = re.sub(rf"\bit is (?:{other})\b", f"it is {target}", s, flags=re.I)
        if target == "night":
            s = re.sub(r"\bat (?:dusk|evening)\b", "at night", s, flags=re.I)
            s = re.sub(r"\bdusk,\s*the sky dimming\b", "night, dark sky", s, flags=re.I)
        else:
            s = re.sub(r"\bat night\b", "at dusk", s, flags=re.I)
            s = re.sub(r"\bnight,\s*dark sky\b", "dusk, the sky dimming", s, flags=re.I)
        out.append(s)
    return out


# a scene with no words (`silent`): what its text says happens in the picture, nobody reads it (owner 2026-12-13: the
# narrator told gestures the clip already acts - "bà Nhung nhíu mày", "ông Cường thẳng lưng")
SILENT_S = 2.5


def seconds_of(sc: dict, wav: Path | None, flow_narrates: bool = False, sp: dict | None = None) -> float:
    """How long a scene lasts: its narrator line as voiced, else as Flow or the narrator will say it, at the
    channel's language's pace (speech()); a silent scene its beat."""
    if sc.get("silent"):
        return float(sc.get("silent_s") or SILENT_S)
    if wav and wav.is_file() and not sc.get("speakers") and not flow_narrates:
        return round(_wav_len(wav) + 0.3, 2)
    sp = sp or speech()
    n = units(_quote(spoken(sc.get("narration") or "", sp["code"])), sp)
    rate = sp["rate"] if sc.get("speakers") or flow_narrates else sp.get("narrator_rate") or sp["rate"]
    delivery = " ".join(str(sc.get(k) or "") for k in ("delivery", "acting", "video_prompt"))
    if sc.get("speakers"):
        if re.search(r"\b(sing|sings|singing|sung|chants?|chanting|hát|ngâm)\b", delivery, re.I):
            rate *= 0.52
        elif re.search(r"\b(sobs?|sobbing|hesitates?|halting|stammers?|ngập ngừng|nức nở)\b", delivery, re.I):
            rate *= 0.8
    return round(max(2.0, n / rate + (0.8 if sc.get("speakers") or flow_narrates else 0.4)), 2)


def groups(sb: dict, cid: int, first: int, last: int, max_s: float, audio: Path, flow_narrates: bool = False,
           pinned: list[list[int]] | None = None) -> list[list[int]]:
    """Consecutive scenes in one clip while they share a place, light, camera side, fit `max_s`, stay within MAX_SHOTS
    shots. A scene the director
    keeps still (`still`: nothing has to happen in it, owner 2026-12-11) is no clip: it breaks the run. `pinned`: scene
    groups (0-based) already made as clips; they stay exactly as they are, a still one too."""
    scenes = sb.get("scenes") or []
    sp = speech(cid)
    stand_in = stand_ins(sb, cid)
    pin = {i: g for g in pinned or [] for i in g}
    out: list[list[int]] = []
    cur: list[int] = []
    t = 0.0
    place = None

    def _is_away(sc_: dict) -> bool:
        st_ = sc_.get("staged") or {}
        on_ = stand_in.get(st_.get("on") or "", st_.get("on") or "")
        return bool(on_ and away_shot(sc_, on_, _present(sc_, stand_in)))

    def _is_empty_insert(sc_: dict) -> bool:
        st_ = sc_.get("staged") or {}
        return (st_.get("frame") == "insert" or sc_.get("shot") == "object") and not _in_frame(sc_, stand_in)

    def _breaks_clip(prev_idx: list[int], sc_: dict) -> bool:
        first_sc, prev_sc = scenes[prev_idx[0]], scenes[prev_idx[-1]]
        if _is_away(prev_sc) or _is_away(sc_):
            return True
        if sets.hour_of(prev_sc) != sets.hour_of(sc_):
            return True
        if _is_empty_insert(prev_sc) != _is_empty_insert(sc_):
            return True
        cam0 = (first_sc.get("staged") or {}).get("camera") or {}
        cam1 = (sc_.get("staged") or {}).get("camera") or {}
        if not _looks_alike(cam1, cam0, slack=35.0):
            return True
        # one person past the two Characters is described in words: the owner approved such a clip (Tập 6 trial
        # 2026-12-17, Lam beside Ba Suu and Ong Khoat), and splitting there made scenes 19-22 four clips (18 s billed)
        # instead of two (15 s); a fourth person in one clip is one too many
        cur_chars = {_base(x) for j in prev_idx for x in _in_frame(scenes[j], stand_in)}
        new_chars = {_base(x) for x in _in_frame(sc_, stand_in)}
        return bool(cur_chars and new_chars and len(cur_chars | new_chars) > MAX_CHARS + 1)

    for i in range(first - 1, last):
        sc = scenes[i]
        if i in pin or sc.get("still"):
            if cur:
                out.append(cur)
                cur, t = [], 0.0
            if i in pin and pin[i][0] == i:
                out.append(list(pin[i]))
            place = None
            continue
        d = seconds_of(sc, audio / f"{i:03d}.wav", flow_narrates, sp)
        p = (sc.get("setup") or "").split("|")[0]
        if cur and (p != place or t + d > max_s or len(cur) >= MAX_SHOTS or _breaks_clip(cur, sc)):
            out.append(cur)
            cur, t = [], 0.0
        cur.append(i)
        t += d
        place = p
    if cur:
        out.append(cur)
    return out


def stills(sb: dict, first: int, last: int, pinned: list[list[int]] | None = None) -> list[int]:
    """The scenes shown as one still picture each (0-based): the director's `still` ones not already made as clips."""
    pin = {i for g in pinned or [] for i in g}
    return [i for i in range(first - 1, last) if (sb.get("scenes") or [])[i].get("still") and i not in pin]


def voice_of(who: dict | None, used: dict[str, str], accent: str = "") -> dict:
    """A Flow voice for a Character: a preset by timbre (each different from the others' while presets last) and the
    script's own words on how they speak."""
    timbre = str((who or {}).get("timbre") or "man")
    names = PRESETS.get(timbre) or PRESETS["man"]
    preset = next((n for n in names if n not in used.values()), names[0])
    how = str((who or {}).get("voice") or "").strip()
    return {"preset": preset, "describe": (f"Speaks {accent}. " if accent else "") + how}


def assets(pid: int, series: str, stand_in: dict[str, str], spec: str | None = None) -> tuple[list[dict], list[str]]:
    """Characters (picture, info, voice) and Scenes (place pictures) for Flow, from the Dreamina manifest's names."""
    sb = json.loads((config.DATA / "projects" / str(pid) / "storyboard.json").read_text(encoding="utf-8"))
    cid = _channel(pid, sb)
    items, missing = manifest(pid, series, spec, stand_in)
    accent = speech(cid)["accent"]
    used: dict[str, str] = {}
    pool = {p["name"]: p for p in cutout_scene.extras(cid)}
    for it in items:
        if it["type"] != "Character":
            continue
        who = cast.find(cid, it["who"]) or next((c for c in cast.load(cid) if _base(c.get("name", "")) == _base(it["who"])), None)
        if not who and it["who"] in pool:
            p = pool[it["who"]]
            who = {"timbre": ("old_" if p.get("age", 45) >= 60 else "") + ("woman" if p.get("woman") else "man")}
        v = voice_of(who, {k: x for k, x in used.items() if _base(k) != _base(it["who"])}, accent)
        # outfit variants share one voice (cast.voice_of): the second Cường takes the first one's preset
        same = next((x for k, x in used.items() if _base(k) == _base(it["who"])), None)
        it["voice"] = {**v, "preset": same} if same else v
        used[it["who"]] = it["voice"]["preset"]
        it["voice_name"] = element_name(series, "voice", _base(it["who"]))
    return items, missing


def plan(pid: int, series: str, out: Path, first: int = 1, last: int | None = None, max_s: float = 10.0,
         flow_narrates: bool = True) -> list[dict]:
    sb = json.loads((config.DATA / "projects" / str(pid) / "storyboard.json").read_text(encoding="utf-8"))
    cid = _channel(pid, sb)
    scenes = sb.get("scenes") or []
    last = last or len(scenes)
    audio = config.DATA / "projects" / str(pid) / "audio"
    stand_in = stand_ins(sb, cid)
    sp = speech(cid)
    from . import db
    ch_cfg = (db.get_channel(cid) or {}).get("config") or {}
    spec = f"{first}-{last}"
    items, missing = assets(pid, series, stand_in, spec)
    manifest_scenes = [it for it in items if it["type"] == "Scene"]
    (out / "prompts").mkdir(parents=True, exist_ok=True)
    # plates looked at and refused (out/skip_places.json: Scene names): left out of Flow, the clip's words carry the place
    # (Tập 5's tea stall "along_counter" had mountains and an asphalt road, the two faults the prompt forbids)
    # {refused Scene: the good Scene of the same place that stands in for it, or null}: Tập 5's tea stall lost its
    # banyan, grew mountains, flooded fields and a brighter style in five of its eight angles (owner, 2026-12-11)
    skip = json.loads((out / "skip_places.json").read_text(encoding="utf-8")) if (out / "skip_places.json").exists() else {}
    if isinstance(skip, list):
        skip = {k: None for k in skip}
    items = [it for it in items if it["name"] not in skip]
    # a place redrawn after its picture was already uploaded (out/versions.json {Scene name: n}) goes up again as
    # "<name>_v<n>": the old upload stays in Flow untouched and "@" finds only the new one
    ver = json.loads((out / "versions.json").read_text(encoding="utf-8")) if (out / "versions.json").exists() else {}
    for it in items:
        if it["type"] == "Scene" and ver.get(it["name"]):
            it["name"] = f"{it['name']}_v{ver[it['name']]}"
    skip = {k: (f"{v}_v{ver[v]}" if v and ver.get(v) else v) for k, v in skip.items()}
    plates = {Path(it["image"]).stem: it["name"] for it in items if it["type"] == "Scene"}
    if flow_narrates and not any(it["type"] == "Voice" for it in items):
        items.append({"name": element_name(series, "voice", "narrator"), "type": "Voice", "who": "narrator",
                      "voice": narrator_voice(sp), "voice_name": element_name(series, "voice", "narrator")})
    (out / "assets.json").write_text(json.dumps({"stand_in": stand_in, "items": items, "missing": missing},
                                                ensure_ascii=False, indent=1), encoding="utf-8")
    clips = []
    plans = (sb.get("sets") or {}).get("plans") or {}   # each place's floor plan: who stands on which side of what
    # the narrator is a saved Flow voice, picked from "@" like a Character (out/voices.json "narrator".name)
    vj = out / "voices.json"
    narrator = (json.loads(vj.read_text(encoding="utf-8")).get("narrator") or {}).get("name") if vj.exists() else None
    narrator = narrator or element_name(series, "voice", "narrator")
    sheet = {it["who"]: it for it in items if it["type"] == "Character"}
    plate_img = {it["name"]: it["image"] for it in items if it["type"] == "Scene"}
    plate_view = {it["name"]: view_of(it.get("description") or "") for it in items if it["type"] == "Scene"}
    plate_angle_of = {it["name"]: str(it.get("who") or "").split("__")[1] if "__" in str(it.get("who") or "") else ""
                      for it in items if it["type"] == "Scene"}
    people = {_base(c.get("name") or "") for c in cast.load(cid)} - {""}   # a Character sheet may be a thing (the telephone)
    people |= {_base(str(c.get("name") or "")) for c in sb.get("cast") or [] if isinstance(c, dict) and c.get("name")}

    def _resolved_plate(i_: int) -> tuple[Path | None, str]:
        sc_ = scenes[i_]
        f_ = sets.scene_plate(cid, sc_)
        back_ = same_place_before(scenes, i_)
        if back_ is not None:
            f_ = sets.scene_plate(cid, scenes[back_]) or f_
        turned_ = ""
        if (not f_ or not f_.exists()) and sets.one_view(ch_cfg):
            m_ = sets.master_plate(cid, sb, sc_)
            if m_ and m_.exists():
                f_ = m_
                pl_name, _, ang_id = (sc_.get("setup") or "").partition("|")
                if ang_id and ang_id != sets.main_angle(sb, pl_name):
                    turned_ = sets.angle_view(sb, sc_.get("setup") or "")
        return f_, turned_

    approved_crowds = load_approved(out / "crowd")
    held_crowds: list[str] = []   # approved plates whose spec changed in what is drawn: drawn again, looked at again
    weight: dict[str, int] = {}   # each person's lines in the whole episode: a main character outranks a villager
    for sc in scenes:
        w = _speaker(sc, _present(sc, stand_in))
        if w:   # one person in two outfits ("Cường (áo trắng)") is still one person
            weight[_base(w)] = weight.get(_base(w), 0) + 1
    pj = out / "pinned.json"   # scene groups already made as clips (1-based), kept as they are
    pinned = [[i - 1 for i in g] for g in json.loads(pj.read_text(encoding="utf-8"))] if pj.exists() else []
    for k, idx in enumerate(groups(sb, cid, first, last, max_s, audio, flow_narrates, pinned), 1):
        name = f"s{idx[0] + 1:03d}"   # named by its first scene: a regrouping elsewhere never renames it
        t, shots, shot_spans, lines, cast_seen, place_el = 0.0, [], [], [], [], ""
        talk = narrated = False
        place_note = ""
        voiced = []   # speakers heard but never seen in this clip: their Character goes in for the voice only
        when = ""
        speaks, subject, seen_n = {}, {}, {}
        last_view_sig = ""
        # what the plan says this clip must put in words, worked out apart from the words themselves, for the prompt
        # check to find in them (a sentence lost on the way to the prompt is caught)
        want_props: list[str] = []
        want_dividers: list[str] = []
        clip_framed = {w for j in idx for w in _in_frame(scenes[j], stand_in)}
        for i in idx:
            sc = scenes[i]
            d = seconds_of(sc, audio / f"{i:03d}.wav", flow_narrates, sp)
            here = _present(sc, stand_in)
            framed = _in_frame(sc, stand_in)
            st = sc.get("staged") or {}
            on = stand_in.get(st.get("on") or "", st.get("on") or "")
            # the subject is not at this place at all: the storyboard had no picture for where he is and staged the
            # scene at the stall with nobody there (Tập 5 s085: Thinh on the mine's telephone became "no person, the
            # road is empty"); the director's own picture words for the shot say where it is
            away = _base(on) in people and away_shot(sc, on, here)
            if away:
                framed = [on]
            for n in framed:
                seen_n[n] = seen_n.get(n, 0) + 1
                if n not in cast_seen:
                    cast_seen.append(n)
            f, turned = _resolved_plate(i)
            if f and not place_el:
                own = element_name(series, "scene", next((it["id"] for it in manifest_scenes if Path(it["image"]).stem == f.stem), ""))
                if f.stem in plates:
                    place_el = plates[f.stem]
                elif skip.get(own):
                    place_el = skip[own]
                    seen_from = str((sc.get("staged") or {}).get("view") or (sc.get("setup") or "").split("|")[-1]).replace("_", " ")
                    place_note = f"@{place_el} shows this same place from another side; this clip sees it {seen_from}, the same buildings and trees."
            if on:
                subject[on] = subject.get(on, 0) + 1
            over = stand_in.get(st.get("over") or "", st.get("over") or "")
            # a shot of nobody in particular (a two-shot) said "close-up on the scene" (Tập 6 trial): it names who is seen
            seen = ((", ".join(_ascii(x) for x in framed[:-1]) + " and " + _ascii(framed[-1])) if len(framed) > 1
                    else _ascii(framed[0]) if framed else "the place")
            shot_kind = sc.get("shot") or ""
            target = focus(sc, framed) or on
            on_label = _ascii(target) if target else seen
            if shot_kind == "object":
                if on and _base(on) in people:
                    cam = f"insert close-up on {on_label}"
                else:
                    clean_thing = re.sub(r"^(?:the|a|an)\s+", "", on_label, flags=re.I)
                    cam = CAMERA["object"].format(on=clean_thing)
            else:
                cam = CAMERA.get(shot_kind, "shot of {on}").format(on=on_label)
            # only while the staging still looks over that shoulder: s161, moved out of the banyan canopy to a wide view,
            # kept a stale "over" Hanh, and Flow drew her twice (in the foreground from behind and laughing beside Cuong)
            if over and (shot_kind in ("close", "medium", "over", "over_shoulder") or st.get("frame") == "over_shoulder") \
                    and over in here and st.get("frame", "over_shoulder") == "over_shoulder":
                cam += f", seen past {_ascii(over)}'s shoulder in the near foreground"
            vp = sc.get("video_prompt") or ""
            vp = stand_ins_named(vp, stand_in)
            vp = _replace_cast_names(vp, here + ([on] if away else []))
            if not on:   # a wide shot names no subject: the one doing its movement is the first person its sentence names
                pos = {n: vp.find(_ascii(n)) for n in framed if _ascii(n) in vp}
                if pos:
                    actor = min(pos, key=pos.get)
                    subject[actor] = subject.get(actor, 0) + 1
            if away:   # its checks were written for the empty stall, not for the director's picture
                elsewhere = stand_ins_named(str(sc["image_prompt"]), stand_in)
                elsewhere = _replace_cast_names(elsewhere, [on] + here)
                elsewhere = name_people(elsewhere, [on], {on: (sheet.get(on) or {}).get("description") or ""})
                notes = f"This shot is in another place, not at @{place_el or 'the place'}: {elsewhere}".rstrip() + " " \
                    + director(dict(sc, tests=[], place_sound=""), stand_in, [on], [on])
                notes = notes.strip()
            else:
                notes = director(sc, stand_in, here, framed, plans.get(sc.get("place") or ""))
                want_props += [m.group(2) for x in at_thing(sc, framed, lambda s: s, plans.get(sc.get("place") or ""), stand_in)
                               for m in [AT_RE.match(x)] if m]
                if st.get("frame") == "insert" or sc.get("shot") == "object":
                    # an insert says nothing of who is beyond the thing it shows: s062's wrist insert lost Ba Suu
                    beyond = [f"{_ascii(w)} {where_words(q)}" for q in sc.get("layout") or [] if isinstance(q, dict)
                              for w in [stand_in.get(q.get("who") or "", q.get("who") or "")]
                              if w in framed and w != on and _ascii(w) not in notes]
                    if beyond:
                        notes = (notes + " Beyond it, softly out of focus: " + "; ".join(beyond) + ".").strip()
                # someone at the place the camera does not frame: each Flow clip is made alone, so a shot that leaves
                # them out reads as "not here", and they popped in at the next shot that framed them (Tập 6 trial,
                # Lam beside Ba Suu): the shot says they are here, just outside its frame
                # only who another shot of this clip shows: naming the others invited Flow to draw them
                off = [_ascii(w) for w in here if w not in framed and w != on and w in clip_framed]
                if off and framed:
                    notes = (notes + " " + " and ".join(off) + (" is" if len(off) == 1 else " are")
                             + " here too, just outside this shot's frame (seen in another shot of this clip).").strip()
            who = "" if sc.get("silent") else _speaker(sc, here + ([on] if away else []))
            text = _quote(sc.get("narration") or "")
            if sc.get("silent"):   # its text is what happens; nobody says it
                say = " Nobody speaks in this shot: it is the action alone, with its own sounds."
            elif who:
                talk = True
                speaks[who] = speaks.get(who, 0) + 1
                deliv = next((s.get("delivery") for s in sc.get("speech") or [] if isinstance(s, dict) and s.get("delivery")), "")
                lay_face = next((str(q.get("facing") or "") for q in sc.get("layout") or [] if isinstance(q, dict)
                                 and _base(stand_in.get(q.get("who") or "", q.get("who") or "")) == _base(who)), "")
                if who not in framed:
                    face = "unseen, off screen"
                elif (who == over and st.get("frame") == "over_shoulder") or lay_face == "back":
                    face = "seen from behind, back to the camera"
                elif lay_face in ("left", "right"):
                    face = f"turned to the {lay_face}"
                elif who == on:
                    face = "facing the camera"
                else:
                    face = "off to the side" if on else "in the picture"
                if who not in framed and who not in voiced:
                    voiced.append(who)
                listeners = [_ascii(x) for x in framed if _base(x) != _base(who)]
                quiet_others = f" ({', '.join(listeners)}: mouth closed, listening silently.)" if listeners else ""
                # Google's guide (2026-12-17): a line as "Speaker: words", no quotation marks (they invite lettering)
                say = f' {_ascii(who)} ({face}, in {sp["name"]}{", " + deliv if deliv else ""}): {spoken(text, sp["code"])}{quiet_others}'
            elif flow_narrates and text:
                narrated = True
                tone = f", {sc['delivery']}" if sc.get("delivery") else ""
                # the model gave the narrator's words to Cường holding the receiver (Tập 5 clip 3): name every one
                # in the picture as silent, and the voice as nobody's on screen; no quotation marks to avoid lettering
                mute = ", ".join(_ascii(x) for x in framed)
                say = ((f" {mute}: mouths stay closed the whole shot, no lip movement, silent"
                        + " (the narrator's words are nobody's in the picture: whoever holds or handles something only listens)"
                        + ";"
                        if framed else "")
                       + f" Voice-over (V.O.) only, a disembodied narrator unseen off screen in the voice @{narrator}"
                       f" (in {sp['name']}{tone}): {spoken(text, sp['code'])}")
            else:   # the narrator (if any) is laid over later: everyone seen stays silent
                mute = ", ".join(_ascii(x) for x in framed)
                say = (f" {mute}: mouths stay closed the whole shot, silent." if mute and text else "") + " Nobody speaks in this shot."
            # after a cut Flow drew the stall's open back and the road behind Ba Tu, who stood behind its counter
            # facing the road (Tập 5 s031 shot 2), and a first shot that is a close-up never started on the place
            # picture at all: Ba Suu shouted in front of village houses, not the stall (s060 shot 1): every shot keeps
            # the place picture's view and what is behind
            # a shot staged from another side of the place (its own plate is another picture) was told to look the way
            # the clip's picture does: Tập 5 s085 shot 3, over Cuong's shoulder from the road, was set behind the counter
            own_el = plates.get(f.stem, "") if f else ""
            if away:
                keep, view_sig = "", "away"
            elif turned and place_el:
                view_sig = f"turn:{turned}"
                keep = (f"Same camera angle ({turned}) on @{place_el}. " if view_sig == last_view_sig else
                        f"The camera {'now ' if shots else ''}looks at this same place from another side ({turned}): "
                        f"the same buildings and trees as in @{place_el}, seen from there. ")
            elif place_el and own_el and own_el != place_el and plate_view.get(own_el) and not moved_view(st):
                # (a view the restager moved by itself - "camera was in banyan canopy" - is not the director's: s062
                # shot 2's picture and checks are still over Cuong's shoulder from the road)
                view_sig = f"own:{own_el}"
                keep = (f"Same camera side ({plate_view[own_el]}) on @{place_el}. " if view_sig == last_view_sig else
                        f"The camera {'now ' if shots else ''}looks at this same place from another side ({plate_view[own_el]}): "
                        f"the same buildings and trees as in @{place_el}, seen from there. ")
            else:
                view_sig = f"base:{place_el}"
                if place_el and not place_note and plate_view.get(place_el):
                    keep = (f"Same camera side and background as @{place_el}. " if shots and view_sig == last_view_sig else
                            f"The camera {'still ' if shots else ''}looks the way @{place_el} does ({plate_view[place_el]}), so "
                            f"behind them is exactly what that picture shows. ")
                else:
                    keep = ""
            last_view_sig = view_sig
            if "Must show:" in notes:
                vp = no_sides(vp)
            if not away:   # the one person a common noun can mean, by name
                looks_here = {w: (sheet.get(w) or {}).get("description") or "" for w in framed}
                vp, notes = name_people(vp, framed, looks_here), name_people(notes, framed, looks_here)
            if not away and not (st.get("frame") == "insert" or sc.get("shot") == "object"):
                p_ang = plate_angle_of.get(place_el, "") if not turned and (not own_el or own_el == place_el) else ""
                want_dividers += [s["what"] for s in sides_of(sc, plans.get(sc.get("place") or ""), stand_in, framed, plate_angle=p_ang)]
                sw = sides_words(sc, plans.get(sc.get("place") or ""), stand_in, framed, plate_angle=p_ang)
                if sw:
                    notes = (notes + " " + sw).strip()
            if len(framed) < len(_camera_cast(sc, stand_in)):
                cam = f"tighter view of {seen}, framing out the rest of the gathering"
            if len(framed) > 3:
                notes += " Keep bodies separated in depth, with distinct silhouettes and hands close to their owners."
            if framed and shot_kind not in ("object", "hands") and st.get("frame") != "insert":
                notes += f" In this shot only: {seen}, each once."
            shot_spans.append((t, t + d))
            shots.append(f"Shot {len(shots) + 1} ({t:.1f}-{t + d:.1f}s): {'hard cut to ' if shots else ''}{cam}. {keep}{vp}"
                         + (f" {notes}" if notes else "") + say)
            when = when or str(st.get("time") or "")
            if not sc.get("silent"):
                lines.append({"scene": i + 1, "at": round(t, 2), "seconds": d, "text": text, "callout": sc.get("callout") or "",
                              "who": who or "narrator", "wav": str(audio / f"{i:03d}.wav").replace("\\", "/")})
            t += d
        voiced = [x for x in voiced if x not in cast_seen]
        n = len(cast_seen)
        refd = pick_refs(cast_seen + voiced, speaks, subject, seen_n,
                         weight={x: weight.get(_base(x), 0) for x in cast_seen + voiced},
                         on_screen=set(cast_seen))
        words = []
        for x in cast_seen + voiced:
            if x in refd:
                mk = marks((sheet.get(x) or {}).get("description") or "")
                words.append(f"@{element_name(series, 'char', x)} is {_ascii(x)}" + (f" ({mk})" if mk else "") + "."
                             if x in cast_seen else
                             f"@{element_name(series, 'char', x)} is {_ascii(x)}, only heard from off screen, never seen.")
            else:
                sh = sheet.get(x) or {}
                words.append(described(_ascii(x), sh.get("description") or "", x in cast_seen,
                                       ((sh.get("voice") or {}).get("describe") or "")))
        who_is = " ".join(words)
        everyone_else = [x for x in cast_seen if x not in refd]
        # a painted person who could pass for one of the Characters stays out of the place picture (words only):
        # Tập 5 s005/s040 swapped the painted Ba Tu with the Character Ba Suu even when told they were different
        crowd = [x for x in everyone_else
                 if not any(look_alike((sheet.get(x) or {}).get("description") or "",
                                       (sheet.get(r) or {}).get("description") or "") for r in refd if r in cast_seen)]
        key = name if crowd == everyone_else else f"{name}_v2"   # a plate drawn before the rule keeps its own name
        crowd_el = ""
        # the scenes seen on the clip's place picture: the crowd plate is that picture with people painted in
        f0, _ = _resolved_plate(idx[0])
        on_plate = [i for i in idx if (lambda g: g is not None and f0 is not None and g.stem == f0.stem)(_resolved_plate(i)[0])] \
            if f0 is not None else []
        on_plate = on_plate or idx[:1]
        same_view = [dict(scenes[i], staged={**(scenes[i].get("staged") or {}), "view": "plate"}) for i in on_plate]
        crowd = crowd_people(same_view, crowd, stand_in, "plate")
        light_line = clip_light(shots, when)
        if crowd and place_el:
            spots = crowd_spec(same_view, crowd, stand_in)
            crowd_el = element_name(series, "crowd", key)
            (out / "crowd").mkdir(exist_ok=True)
            spec = {
                "clip": key, "upload": crowd_el, "place": place_el, "plate": plate_img.get(place_el, ""),
                "people": [{"who": x, "name": _ascii(x), "char": element_name(series, "char", x),
                            "look": (sheet.get(x) or {}).get("description") or "", "where": spots.get(x, "")}
                           for x in crowd],
                "leave_out": [_ascii(x) for x in refd if x in cast_seen],
                # who stands on which side of the counter: s011's plate put a villager on Ba Tu's side of it
                # (from the scenes seen from the plate's own side, everyone of them: s141's Ba Suu, only in shot 3,
                # had no side)
                "sides": " ".join(dict.fromkeys(w for w in (sides_words(
                    scenes[i], plans.get(scenes[i].get("place") or ""), stand_in,
                    [x for x in _in_frame(scenes[i], stand_in) if x in crowd or x in refd])
                    for i in on_plate) if w)),
                "sides_of": [s for i in on_plate
                             for s in sides_of(scenes[i], plans.get(scenes[i].get("place") or ""), stand_in,
                                               [x for x in _in_frame(scenes[i], stand_in) if x in crowd or x in refd])],
                # the props and dividers of the place, kept clear for the clip's own Characters (the stall's
                # counter and telephone; whatever the plan of another place has)
                "keep_clear": list(dict.fromkeys(
                    str(m["what"]) for i in on_plate for m in (plans.get(scenes[i].get("place") or "") or {}).get("landmarks") or []
                    if isinstance(m, dict) and m.get("what") and (is_prop(m) or any(m is d for d in dividers(plans.get(scenes[i].get("place") or "")))))),
                # the plate is painted on the place picture, which is daytime: s162's clip opened in daylight
                "light": light_line}
            if write_crowd_spec(out / "crowd", key, spec, approved_crowds):
                held_crowds.append(key)
            if not crowd_ok(approved_crowds, key, spec):
                crowd_el = ""
        if crowd_el:   # painted people are not described again: s141's painted Ba Tu came out twice (owner, 2026-12-12)
            words = [painted_words(x, (sheet.get(x) or {}).get("description") or "", crowd_el) if x in crowd else w
                     for x, w in zip(cast_seen + voiced, words)]
            who_is = " ".join(words)
        if crowd_el:   # the place with the crowd already in it, drawn from their sheets: the Characters join them
            place_note = crowd_note(crowd_el, [_ascii(x) for x in crowd], [_ascii(x) for x in cast_seen if x in refd],
                                    place_note.replace(f"@{place_el} shows", "It shows") if place_note else "")
            if place_el:
                shots = [s.replace(f"@{place_el}", f"@{crowd_el}") for s in shots]
        seconds = min(max_s, max(4, math.ceil(round(t, 3))))
        if shots and seconds > t + 0.35:
            s0, s1 = shot_spans[-1]
            shots[-1] = shots[-1].replace(f"({s0:.1f}-{s1:.1f}s):", f"({s0:.1f}-{float(seconds):.1f}s):", 1)
            if not shots[-1].endswith("."):
                shots[-1] += "."
            shots[-1] += " Hold the final pose calmly in quiet ambience until the shot ends."
        norm_shots = [same_depth(s) for s in one_light(shots, light_line)]
        header_block = " ".join(x for x in (style_for_light(light_line), light_line) if x)
        cast_block = " ".join(x for x in (
            f"@{place_el} is the place." if place_el and not place_note else place_note,
            ("Time: " + "; ".join(x for x in (when, _era(sb)) if x)) if when else _era(sb),
            who_is) if x)
        footer_block = " ".join(x for x in (
            LOCK,
            (f"Only these {n} people appear: " + ", ".join(_ascii(x) for x in cast_seen) + ".") if n
            else "No people appear.",
            " ".join(dict.fromkeys(place_rules(plans.get(scenes[i].get("place") or "")) for i in idx)),
            (SOUND_NARRATED if narrated else SOUND_TALK if talk else SOUND_QUIET).format(lang=sp["name"])) if x)
        prompt = "\n".join(x for x in (header_block, cast_block, *norm_shots, footer_block) if x)
        head = [f"# duration: {seconds}", f"# seconds: {t:.2f}", f"# scenes: {idx[0] + 1}-{idx[-1] + 1}",
                f"# language: {sp['code']}",
                # the props someone is put at and the dividers people are put on a side of, from the plan (the same
                # framing the shots used), for the prompt check to find in the words; ";" between names
                "# props: " + "; ".join(dict.fromkeys(want_props)),
                "# dividers: " + "; ".join(dict.fromkeys(want_dividers)),
                f"# place: {crowd_el or place_el}", "# cast: " + ", ".join(element_name(series, "char", x) for x in refd),
                "# described: " + ", ".join(_ascii(x) for x in cast_seen + voiced if x not in refd)]
        (out / "prompts" / f"{name}.txt").write_text("\n".join(head) + "\n" + prompt + "\n", encoding="utf-8")
        clips.append({"clip": name, "file": f"clips/{name}.mp4", "seconds": seconds, "trim": round(t, 2),
                      "scenes": [idx[0] + 1, idx[-1] + 1], "talk": talk, "narrated": narrated, "lines": lines,
                      "beats": [{"scene": j + 1, "at": round(a, 3), "seconds": round(b - a, 3),
                                 "silent": bool(scenes[j].get("silent"))} for j, (a, b) in zip(idx, shot_spans)],
                      "refs": ([crowd_el or place_el] if place_el else []) + [element_name(series, "char", x) for x in refd]
                      + ([f"{narrator}"] if narrated else []),
                      "described": [x for x in cast_seen + voiced if x not in refd]})
    (out / "clips.json").write_text(json.dumps(clips, ensure_ascii=False, indent=1), encoding="utf-8")
    (out / "crowd").mkdir(exist_ok=True)
    (out / "crowd" / "held.json").write_text(json.dumps(held_crowds), encoding="utf-8")
    # the still scenes: one picture each with everyone the storyboard places in it, drawn on the place's picture
    still_list = []
    for i in stills(sb, first, last, pinned):
        sc = scenes[i]
        f = sets.scene_plate(cid, sc)
        own = element_name(series, "scene", next((it["id"] for it in manifest_scenes if f and Path(it["image"]).stem == f.stem), ""))
        place_el = plates.get(f.stem, "") if f else ""
        place_el = place_el or (skip.get(own) or "")
        people = []
        spots = {stand_in.get(q["who"], q["who"]): q for q in sc.get("layout") or [] if isinstance(q, dict) and q.get("who")}
        for who in _in_frame(sc, stand_in):
            spot = spots.get(who)
            if who in sheet and all(x["who"] != who for x in people):
                people.append({"who": who, "name": _ascii(who), "char": element_name(series, "char", who),
                               "look": sheet[who].get("description") or "", "where": where_words(spot) if spot else ""})
        still_list.append({"still": f"s{i + 1:03d}", "scene": i + 1, "seconds": seconds_of(sc, audio / f"{i:03d}.wav", sp=sp),
                           "wav": "" if sc.get("silent") else str(audio / f"{i:03d}.wav").replace("\\", "/"),
                           "text": "" if sc.get("silent") else sc.get("narration") or "", "silent": bool(sc.get("silent")),
                           "place": place_el, "plate": plate_img.get(place_el, ""), "shot": sc.get("shot") or "",
                           "picture": sc.get("image_prompt") or "", "people": people,
                           "upload": element_name(series, "still", f"s{i + 1:03d}")})
    (out / "stills.json").write_text(json.dumps(still_list, ensure_ascii=False, indent=1), encoding="utf-8")
    return clips


def lint(out: Path, staging: list[dict] | None = None) -> dict:
    """Both checks on what plan() wrote: the storyboard's staging (staging_check, given) and every prompt
    (prompt_check), into out/lint.json: {"staging": [...], "prompts": {clip: [...]}}."""
    from . import prompt_check
    hj = out / "crowd" / "held.json"
    got = {"staging": staging or [], "prompts": prompt_check.check_dir(out),
           # approved crowd plates whose spec changed in what is drawn: not used until drawn again (not a fault)
           "crowd_held": json.loads(hj.read_text(encoding="utf-8")) if hj.exists() else []}
    (out / "lint.json").write_text(json.dumps(got, ensure_ascii=False, indent=1), encoding="utf-8")
    return got


def main(argv: list[str]) -> int:
    if len(argv) < 2:
        print(__doc__)
        return 2
    out = Path(argv[argv.index("--out") + 1]) if "--out" in argv else Path("flow_out")
    mx = float(argv[argv.index("--max") + 1]) if "--max" in argv else 10.0
    a, b = 1, None
    if "--scenes" in argv:
        s = argv[argv.index("--scenes") + 1]
        a, _, e = s.partition("-")
        a, b = int(a), int(e or a)
    clips = plan(int(argv[0]), argv[1], out, a, b, mx, "--narrator-elevenlabs" not in argv)
    print(json.dumps({"clips": len(clips), "seconds": round(sum(c["trim"] for c in clips), 1),
                      "billed_seconds": sum(c["seconds"] for c in clips)}, ensure_ascii=False))
    # the staging and every prompt checked each time (Tập 5: faults went into paid clips unseen); a fault stops here
    # unless the owner lets it through (--allow-faults); the sender reads out/lint.json and holds those clips back
    from . import staging_check
    sb = json.loads((config.DATA / "projects" / argv[0] / "storyboard.json").read_text(encoding="utf-8"))
    cid = _channel(int(argv[0]), sb)
    first, last = a, b or len(sb.get("scenes") or [])
    staged = [f for f in staging_check.check(sb, cid, staging_check.looks_of(sb, cid)) if first <= f["scene"] <= last]
    got = lint(out, staged)
    for f in got["staging"]:
        print(f"DÀN CẢNH cảnh {f['scene']}: " + " | ".join(f["faults"]), file=sys.stderr)
    for clip, fl in got["prompts"].items():
        print(f"PROMPT {clip}: " + " | ".join(fl), file=sys.stderr)
    if got["crowd_held"]:
        print("ẢNH ĐÁM ĐÔNG cần vẽ lại (spec đổi): " + ", ".join(got["crowd_held"]), file=sys.stderr)
    guessed = {k: sorted(v) for k, v in staging_check.keepers(sb, stand_ins(sb, cid)).items() if v}
    if guessed:   # the plan's keeper spots name nobody: who the storyboard keeps there is taken for the keeper
        print("CHÚ Ý: người giữ quán suy ra từ dàn cảnh (sơ đồ không ghi tên): "
              + "; ".join(f"{k}: {', '.join(v)}" for k, v in guessed.items()), file=sys.stderr)
    # a plan made before places said what they must never show: its clips carry no such words (not a fault)
    bare = [k for k, v in ((sb.get("sets") or {}).get("plans") or {}).items() if isinstance(v, dict) and "never" not in v]
    if bare:
        print("CHÚ Ý: sơ đồ chưa có câu 'never' (điều hình không được có): " + "; ".join(bare), file=sys.stderr)
    bad = bool(got["staging"] or got["prompts"])
    if bad:
        print(f"{len(got['staging'])} cảnh lỗi dàn cảnh, {len(got['prompts'])} prompt lỗi: xem {out / 'lint.json'}",
              file=sys.stderr)
    return 1 if bad and "--allow-faults" not in argv else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
