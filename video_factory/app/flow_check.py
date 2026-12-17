"""A made clip looked at against its script before it goes into the episode.

Tập 5 (owner, 2026-12-12): 18 clips had people on the wrong side of the tea stall's counter, a second Ba Tu, a stranger,
a second table and telephone, Cuong with black hair or the wrong shirt, a night scene in daylight, a scene in another
place. None of that was caught before the owner watched the episode. Here three frames of every scene in a clip are
shown to the visual AI with what the script says about that scene; its answer is compared here, in code, with the
staging: who may be seen, which side of a counter each one stands on, how many of each thing the place has only one
of (its floor plan's props and dividers: one telephone, one counter, one kettle), the light, the place.

    python -m app.flow_check <project id> <flow out dir> s020 [s141 ...] [--file s020=path.mp4]
    python -m app.flow_check <project id> <flow out dir> --picture s020=crowd/block_s020.png [s004=...]

    python -m app.flow_check <project id> <flow out dir> --plate "Bà Tư's tea stall|from_behind_counter"=<png>

--plate checks a place picture against the place's floor plan before any clip uses it: the things of the place stand
left and right of each other as the plan puts them from that camera (2026-12-12: along_counter was painted mirrored,
road and counter swapped, and from_behind_counter had the telephone at the far left where the plan has it beside
Cuong, so the clips moved it about).

--picture checks a still picture a clip starts from (its place, crowd or blocking picture) before a credit is spent on
it, against the clip's first scene: the same people and sides, each one by the prop the plan stands them at (s020,
2026-12-12: Cuong stood at the counter's open end, away from the telephone, and the clip carried it).
"""
from __future__ import annotations

import json
import re
import subprocess
import sys
import tempfile
from pathlib import Path

from . import config, llm
from .flow_pack import AT_RE, focus, _ascii, _base, _in_frame, at_thing, dividers, is_prop, noun, plural, sides_of, stand_ins
from .dreamina_pack import _channel

SYSTEM = ("You check frames of a 2D hand-drawn animated film against its script. Answer only from what you see in the "
          "frames; when you cannot tell, say so (\"unsure\"). Never guess to please the script.")

SCHEMA = {
    "type": "object",
    "properties": {
        "frames": {"type": "array", "items": {
            "type": "object",
            "properties": {
                "frame": {"type": "integer"},
                "people": {"type": "array", "items": {
                    "type": "object",
                    "properties": {
                        "who": {"type": "string", "description": "one of the listed names, or 'unknown' for anyone who matches none of them"},
                        "side": {"type": "string", "enum": ["front", "behind", "end", "a", "b", "none", "unsure"],
                                 "description": "which side of the dividing thing (see the brief) this person stands on; "
                                                "'end' = past the end of it, where it stops, with none of it between "
                                                "them and the camera"},
                        "hair": {"type": "string", "description": "hair colour as seen, one word: black, grey, white, "
                                                                  "brown, blonde, red, covered, unsure"},
                        "clothes": {"type": "string"},
                        "by_thing": {"type": "string", "enum": ["yes", "no", "not seen", "unsure"],
                                     "description": "is this person within arm's reach of the thing the brief names "
                                                    "for them ('not seen' when that thing is not in the frame)"},
                    },
                    "required": ["who", "side", "hair", "clothes"]}},
                "counts": {"type": "array", "description": "how many of each thing the brief names you see in this frame",
                           "items": {"type": "object", "properties": {"what": {"type": "string"}, "n": {"type": "integer"}},
                                     "required": ["what", "n"]}},
                "anatomy": {"type": "string", "description": "specific visible anatomy fault, or empty string"},
                "continuity": {"type": "string", "description": "specific mismatch against the reference, or empty string"},
                "lip_sync": {"type": "string", "description": "wrong visible speaker or lip motion, or empty string"},
                "divider_ends": {"type": "boolean", "description": "the dividing thing (see the brief) stops inside "
                                 "the picture with open ground beside its end, where a person could stand on neither "
                                 "side of it"},
                "light": {"type": "string", "enum": ["day", "dusk", "night", "unsure"]},
                "place_ok": {"type": "boolean", "description": "the frame shows the place described in the brief"},
                "place_seen": {"type": "string"},
            },
            "required": ["frame", "people", "counts", "light", "place_ok", "place_seen", "anatomy", "continuity", "lip_sync"]}},
    },
    "required": ["frames"],
}


def norm(name: str) -> str:
    return _ascii(_base(str(name or ""))).strip().lower()


def _light(time_words: str) -> str:
    t = time_words.lower()
    return "night" if "night" in t or "midnight" in t else "dusk" if any(w in t for w in ("evening", "dusk")) else "day"


def _frames(video: Path, times: list[float], dst: Path) -> list[Path]:
    out = []
    for k, t in enumerate(times):
        f = dst / f"f{k}.jpg"
        subprocess.run([config.find_tool("ffmpeg") or "ffmpeg", "-v", "error", "-y", "-ss", f"{t:.2f}", "-i", str(video),
                        "-frames:v", "1", "-vf", "scale=960:-2", "-q:v", "3", str(f)], check=True)
        out.append(f)
    return out


def expect(sb: dict, cid: int, scene_no: int) -> dict:
    """What the script says one scene shows: who, which side of what, the light, the place."""
    sc = sb["scenes"][scene_no - 1]
    stand_in = stand_ins(sb, cid)
    framed = _in_frame(sc, stand_in)
    plan = ((sb.get("sets") or {}).get("plans") or {}).get(sc.get("place") or "")
    st = sc.get("staged") or {}
    on = stand_in.get(st.get("on") or "", st.get("on") or "")
    on = focus(sc, framed) or on
    here = {_base(x) for x in framed} | {_base(q.get("who") or "") for q in st.get("present") or [] if isinstance(q, dict)}
    place = sc.get("place") or ""
    # the subject is somewhere else (flow_pack's "away": s085, Thinh at the mine's telephone): judged on that picture
    if on and _base(on) not in here and sc.get("image_prompt") and any(_base(on) == _base(c.get("name") or "")
                                                                       for c in sb.get("cast") or [] if isinstance(c, dict)):
        framed, place, plan = [on], f"elsewhere, as the director drew it: {sc['image_prompt'][:300]}", None
    marks = [m for m in (plan or {}).get("landmarks") or [] if isinstance(m, dict) and m.get("what")]
    names = [str(m["what"]) for m in marks]
    div = [id(m) for m in dividers(plan)]
    return {"scene": scene_no, "people": framed, "sides": sides_of(sc, plan, stand_in, framed),
            # what the place has only one of (dreamina_pack.place_rules' "only one"): two drawn is a fault
            "once": [w for m in marks for w in [str(m["what"])] if names.count(w) == 1 and (id(m) in div or is_prop(m))
                     and not plural(w)]
            if not str(place).startswith("elsewhere") else [],
            "light": _light(str(st.get("time") or "")), "place": place,
            "insert": st.get("frame") == "insert" or sc.get("shot") == "object",
            "close": sc.get("shot") in ("close", "extreme_close"), "on": on,
            # who stands at which prop of the place (flow_pack.at_thing, the same words the prompt said)
            "at": [[m.group(1), m.group(2)] for x in at_thing(sc, framed, lambda s: s, plan, stand_in)
                   for m in [AT_RE.match(x)] if m]}


def brief(exp: dict, looks: dict[str, str]) -> str:
    who = "; ".join(f"{_ascii(_base(x))}: {looks.get(x) or looks.get(_base(x)) or ''}".strip() for x in exp["people"])
    out = [f"The place: {exp['place']}. Light the script asks for: {exp['light']}."]
    # (Tập 5 s072's insert of hands at the telephone; s020's over-the-shoulder backs: lessons, not words for the AI)
    out.append("List only people whose head or body is in the frame; a hand or forearm reaching in at the edge is not a "
               "person to list.")
    out.append(f"People the script allows in this shot: {who or 'nobody (an insert of a thing)'}. A close shot may show "
               "fewer of them; anyone else is 'unknown'. Name a person only when face, hair and clothes match the "
               "description; someone seen from behind, whose face does not show (an over-the-shoulder shot), is named "
               "by hair, build and clothes; two people "
               "may match the same description only if they really look alike.")
    for s in exp["sides"]:
        if "front" in s:   # named by the place, not the camera: the AI has a landmark to judge by
            fw = f" (the {s['front_lm']} side)" if s.get("front_lm") else ""
            bw = f" (the {s['behind_lm']} side)" if s.get("behind_lm") else ""
            out.append(f"Dividing thing: the {s['what']}. side 'front' = in front of it{fw}; 'behind' = behind it{bw}; "
                       f"'end' = standing past the end of the {s['what']}, where it stops, so none of it is between them "
                       "and the camera (their legs show where it would be).")
        else:
            out.append(f"Dividing thing: the {s['what']}. Say 'a' for one side of it and 'b' for the other, the same "
                       "letter for people on the same side; the check compares who shares a side. 'end' = standing past "
                       f"the end of the {s['what']}, where it stops, on neither side.")
    if not exp["sides"]:
        out.append("There is no dividing thing to judge here: side 'none' for everyone.")
    if exp.get("once"):
        out.append("counts: for each of these things give how many you see in the frame (0 when none): "
                   + "; ".join(exp["once"]) + ".")
    for who, thing in exp.get("at") or []:
        out.append(f"{_ascii(_base(who))} must stand by the {thing}: by_thing 'yes' when within arm's reach of it, "
                   "'no' when it is further, 'not seen' when it is not in the frame.")
    out.append("Inspect each body separately, including hands in inserts. Report extra, missing or fused limbs, "
               "impossible joints, duplicate heads, distorted faces, broken grips and objects through bodies. "
               "Respect natural crops, occlusion, costumes and foreshortening. Report clear defects only. "
               "Check face, wardrobe, prop ownership and layout continuity across frames, accounting for camera cuts. "
               "Do not infer speech from a single still. Use empty strings for absent faults.")
    return " ".join(out)


def judge(exp: dict, seen: list[dict], hair: dict[str, str], picture: bool = False) -> list[str]:
    """Faults, in the owner's words, from what the AI saw against what the script says. A person the script puts in
    the shot and no frame shows is missing (a close shot needs only its subject). `picture`: a still picture a clip
    starts from. `hair`: {person: the hair colour their description gives} (hair_colours)."""
    faults: list[str] = []
    allowed = {norm(x) for x in exp["people"]}
    if not seen:
        return ["không có khung hình để kiểm tra"]
    need = set() if exp.get("insert") else {norm(exp["on"])} if exp.get("close") and exp.get("on") else allowed
    for fr in seen:
        n = fr.get("frame", 0)
        for p in fr.get("people") or []:
            p["who"] = norm(p.get("who")) if norm(p.get("who")) in allowed else p.get("who")
        for key, label in (("anatomy", "sai cơ thể"), ("continuity", "mất liên tục"), ("lip_sync", "sai khẩu hình")):
            if fr.get(key):
                faults.append(f"khung {n}: {label}: {fr[key]}")
        names = [p["who"] for p in fr.get("people") or []]
        missing = sorted(x for x in need - set(names) if x)
        unknown = [p for p in fr.get("people") or [] if p["who"] not in allowed]
        if unknown and missing:
            faults.append(f"khung {n}: thiếu {', '.join(missing)}, thấy {len(unknown)} người không nhận ra")
        elif missing:
            faults.extend(f"khung {n}: thiếu {x}" for x in missing)
        elif unknown:
            faults.append(f"khung {n}: thừa {len(unknown)} người lạ ({', '.join(str(p.get('clothes') or '?')[:40] for p in unknown)})")
        twice = sorted({x for x in names if names.count(x) > 1 and x in allowed})
        if twice:
            faults.append(f"khung {n}: {', '.join(twice)} xuất hiện hai lần")
        # a second telephone, counter, kettle: anything the place has once, matched by its noun ("telephone" for
        # "black rotary-dial telephone"); one the AI left uncounted is said, never passed in silence
        counted = set()
        for c in fr.get("counts") or []:
            said = str(c.get("what") or "").strip().lower()
            what = next((w for w in exp.get("once") or [] if w.lower() == said), None) or \
                next((w for w in exp.get("once") or [] if said and same_thing(noun(w), noun(said))), None)
            if what is None:
                continue
            counted.add(what)
            try:
                k = int(c.get("n") or 0)
            except (TypeError, ValueError):
                k = 0
            if k > 1:
                faults.append(f"khung {n}: có {k} cái {what} (chỉ được một)")
        if not exp.get("insert") and not exp.get("close"):   # a close shot shows a face, not the place's things
            left = [w for w in exp.get("once") or [] if w not in counted]
            if left:
                faults.append(f"khung {n}: AI không đếm {', '.join(left)}: xem lại")
        # the prop by the person the script stands at it (s004: the telephone by Cuong's hand; s020: across the counter)
        at = {norm(w): th for w, th in exp.get("at") or []}
        for p in fr.get("people") or []:
            if p["who"] in at and p.get("by_thing") == "no":
                faults.append(f"khung {n}: {p['who']} đứng xa {at[p['who']]} (kịch bản: ngay cạnh, với tay tới)")
            elif p["who"] in at and p.get("by_thing") == "not seen" and not exp.get("close"):
                faults.append(f"khung {n}: không thấy {at[p['who']]} cạnh {p['who']}")
        # (divider_ends is reported, not judged: the stall's counter really stops at its post, where the telephone is,
        # in the plan's own view from behind it; the fault is a person past that end, or away from their prop)
        if exp["light"] != "day" and fr.get("light") == "day":
            faults.append(f"khung {n}: kịch bản là {exp['light']} mà hình là ban ngày")
        if exp["light"] == "day" and fr.get("light") == "night":
            faults.append(f"khung {n}: kịch bản là ban ngày mà hình là ban đêm")
        if not fr.get("place_ok", True):
            faults.append(f"khung {n}: sai bối cảnh ({str(fr.get('place_seen') or '')[:80]})")
        for p in fr.get("people") or []:
            got = hair_word(str(p.get("hair") or ""))
            want = hair.get(p["who"])
            if want and got in HAIR and got != want and {got, want} != {"grey", "white"}:
                faults.append(f"khung {n}: {p['who']} tóc {HAIR[got]} (phải {HAIR[want]})")
            for s in exp["sides"]:
                if "front" in s:
                    want = "front" if p["who"] in {norm(x) for x in s["front"]} else "behind" if p["who"] in {norm(x) for x in s["behind"]} else ""
                    # past the counter's end is neither side: s020 (owner, 2026-12-12) had Cuong beside its open end,
                    # inside the stall to the eye, then beyond it in the next shot; "unsure" for someone the script
                    # puts on a side is said too, for a person to look at, never passed in silence
                    if want and p.get("side") == "unsure":
                        faults.append(f"khung {n}: không rõ {p['who']} đứng phía nào {s['what']} (phải '{want}'): xem lại")
                    elif want and p.get("side") not in (want, "none"):
                        faults.append(f"khung {n}: {p['who']} đứng sai phía {s['what']} (thấy '{p['side']}', phải '{want}')")
        for s in exp["sides"]:   # no keeper's side: people the script keeps apart must not share a letter
            if "a" in s:
                for p in fr.get("people") or []:   # past its end is neither side, here too (a fence between yards)
                    if p.get("side") == "end" and p["who"] in {norm(x) for x in s["a"] + s["b"]}:
                        faults.append(f"khung {n}: {p['who']} đứng ở đầu {s['what']}, không ở phía nào")
                side = {p["who"]: p.get("side") for p in fr.get("people") or [] if p.get("side") in ("a", "b")}
                a = {side[norm(x)] for x in s["a"] if norm(x) in side}
                b = {side[norm(x)] for x in s["b"] if norm(x) in side}
                if a & b:
                    faults.append(f"khung {n}: người hai bên {s['what']} lại đứng cùng một phía")
    return list(dict.fromkeys(faults))


def beats(entry: dict) -> list[dict]:
    """Older packs only timed dialogue. Interpolate silent spans between known starts."""
    if entry.get("beats"):
        return entry["beats"]
    first, last = entry["scenes"][0], entry["scenes"][-1]
    starts = {x["scene"]: float(x["at"]) for x in entry.get("lines") or []}
    starts[first] = 0.0
    starts[last + 1] = float(entry.get("trim") or entry["seconds"])
    keys = sorted(starts)
    result = []
    for a, b in zip(keys, keys[1:]):
        step = (starts[b] - starts[a]) / (b - a)
        result.extend({"scene": i, "at": starts[a] + (i-a)*step, "seconds": step} for i in range(a, b))
    return result


def inspect_frames(exp, looks, frames, context="", previous=None):
    if not frames or any(not f.is_file() for f in frames):
        return [], ["không trích đủ khung hình"]
    prompt = brief(exp, looks) + f" {context} Report exactly {len(frames)} frames numbered from 0 in order."
    if previous:
        prompt += " Last image is an extra reference from the preceding shot at this location. Do not report it as a frame."
    got = llm.ask(SYSTEM, prompt, SCHEMA, role="visual", images=frames + ([previous] if previous else []), max_tokens=5000)
    seen = got.get("frames") or []
    issues = [] if [x.get("frame") for x in seen] == list(range(len(frames))) else ["chưa kiểm tra đủ khung hình"]
    if any(any(k not in fr for k in ("anatomy", "continuity", "lip_sync", "people")) for fr in seen):
        issues.append("thiếu kiểm tra người, cơ thể, liên tục hoặc khẩu hình")
    return seen, issues


def check_clip(pid: int, out: Path, clip: str, video: Path | None = None) -> dict:
    sb, cid, entry, looks, hair = _setup(pid, out, clip)
    video = video or out / entry["file"]
    plan = ((sb.get("sets") or {}).get("plans") or {})
    st = video.stat()
    stamp = [st.st_size, st.st_mtime_ns]
    report = {"clip": clip, "scenes": []}
    with tempfile.TemporaryDirectory() as tmp:
        previous = None
        previous_place = None
        # Compare the boundary with the preceding clip too, when available.
        entries = json.loads((out / "clips.json").read_text(encoding="utf-8"))
        first = beats(entry)[0]["scene"]
        prior = next((x for x in entries if x["scenes"][-1] == first - 1), None)
        if prior and (out / prior["file"]).exists():
            from .timeline import seconds
            path = out / prior["file"]
            previous_place = sb["scenes"][first-2].get("place")
            previous = _frames(path, [max(0, seconds(path) - 0.25)], Path(tmp))[0]
            if previous.is_file():
                previous = previous.rename(Path(tmp) / "previous.jpg")
            else:
                previous = None
        for ln in beats(entry):
            scene = ln["scene"]
            sc = sb["scenes"][scene-1]
            exp = _expect_here(sb, cid, scene, plan)
            a, d = float(ln["at"]), float(ln["seconds"])
            folder = Path(tmp) / str(scene)
            folder.mkdir(exist_ok=True)
            frames = _frames(video, [a + d * x for x in (0.12, 0.5, 0.88)], folder)
            speaker = next((x["who"] for x in entry["lines"] if x["scene"] == scene), "silent")
            context = f"Speaker: {speaker}. Action: {sc.get('video_prompt', '')}. Flag clear wrong-speaker mouth movement."
            seen, faults = inspect_frames(exp, looks, frames, context, previous if previous_place and previous_place == sc.get("place") else None)
            faults += judge(exp, seen, hair)
            report["scenes"].append({"scene": scene, "faults": faults, "seen": seen})
            previous, previous_place = frames[-1] if frames[-1].is_file() else None, sc.get("place")
    report["faults"] = [f"cảnh {s['scene']}: {f}" for s in report["scenes"] for f in s["faults"]]
    from .pipeline import filmqa
    lines = [(clip, l["at"], l["at"] + l["seconds"], l["text"]) for l in entry["lines"]
             if l.get("text") and (entry.get("narrated") or l["who"] != "narrator")]
    report["faults"].extend(filmqa.speech(video, lines))
    st = video.stat()
    if stamp != [st.st_size, st.st_mtime_ns]:
        raise ValueError("Clip đã đổi trong lúc kiểm tra")
    report["source"] = stamp
    return report


def check_picture(pid: int, out: Path, clip: str, picture: Path) -> dict:
    """The picture a clip starts from, against the clip's first scene, before a credit is spent on the clip."""
    sb, cid, entry, looks, hair = _setup(pid, out, clip)
    plan = ((sb.get("sets") or {}).get("plans") or {})
    scene = beats(entry)[0]["scene"]
    exp = _expect_here(sb, cid, scene, plan)
    seen, faults = inspect_frames(exp, looks, [Path(picture)])
    faults += judge(exp, seen, hair, picture=True)
    return {"clip": clip, "picture": str(picture), "scene": scene, "faults": [f"ảnh {clip}: {f}" for f in faults],
            "seen": seen}



def _expect_here(sb: dict, cid: int, scene: int, plan: dict) -> dict:
    exp = expect(sb, cid, scene)
    marks = [str(lm.get("what")) for lm in (plan.get(exp["place"]) or {}).get("landmarks") or []][:10]
    if marks:
        exp["place"] += " (" + ", ".join(dict.fromkeys(marks)) + "; a close shot may show only a corner of it or what lies behind the people)"
    return exp


def _setup(pid: int, out: Path, clip: str):
    sb = json.loads((config.DATA / "projects" / str(pid) / "storyboard.json").read_text(encoding="utf-8"))
    cid = _channel(pid, sb)
    entry = next((c for c in json.loads((out / "clips.json").read_text(encoding="utf-8")) if c["clip"] == clip), None)
    if entry is None:
        raise SystemExit(f"{clip}: không có trong clips.json")
    # the people as the clips were made with them: out/assets.json, flow_pack's own list (every Character's description)
    items = json.loads((out / "assets.json").read_text(encoding="utf-8")).get("items") or []
    chars = [it for it in items if it.get("type") == "Character"]
    looks = {it["who"]: (it.get("description") or "")[:420] for it in chars}
    looks.update({_base(it["who"]): v for it in chars for v in [looks[it["who"]]] if _base(it["who"]) not in looks})
    return sb, cid, entry, looks, hair_colours(chars)


HAIR = {"black": "đen", "grey": "xám", "white": "bạc trắng", "brown": "nâu", "blonde": "vàng", "red": "đỏ"}
_HAIR_WORD = {"gray": "grey", "silver": "white", "salt-and-pepper": "grey", "blond": "blonde", "auburn": "red",
              "ginger": "red", **{k: k for k in HAIR}}


# the short words people say for a thing (the check's own: the AI answers "phone" for the telephone)
SHORT = {"phone": "telephone", "bike": "bicycle", "cycle": "bicycle", "tv": "television", "fridge": "refrigerator"}


def same_thing(a: str, b: str) -> bool:
    """Two nouns for one thing: the same word, its plural, or a short word for it ("phone", "telephone"); never "pot"
    for "teapot", "stool" for "toadstool", "table" for "vegetable"."""
    a, b = a.lower(), b.lower()
    return a == b or a in (b + "s", b + "es") or b in (a + "s", a + "es") or SHORT.get(a) == b or SHORT.get(b) == a


def hair_word(said: str) -> str:
    """The AI's hair answer as one of HAIR: 'Jet black.' -> black, 'dark grey' -> grey, 'gray' -> grey."""
    words = {_HAIR_WORD[w] for x in re.findall(r"[a-z-]+", said.lower()) for w in [x] + x.split("-") if w in _HAIR_WORD}
    if len(words) == 1:
        return words.pop()
    return "mixed" if words else said.strip().lower()   # "black hair with grey streaks": two colours, no judgement


def hair_colours(chars: list[dict]) -> dict[str, str]:
    """{person: the one hair colour their Character description gives}, for every Character (Flow drew Cuong's grey
    hair black): a clause naming two colours ("grey-streaked black hair") or a covered head ("hair hidden under a
    scarf") gives none, so nothing is judged."""
    out = {}
    for it in chars:
        d = str(it.get("description") or "")
        for clause in re.split(r"[.;,]", d):
            if not re.search(r"\bhair\b", clause, re.I):
                continue
            if re.search(r"\b(hidden|covered|under (?:a|an|her|his|their) [\w -]*?(?:scarf|hat|cap|turban|kerchief))\b", clause, re.I):
                break
            # the colour words just before "hair" ("short grey hair"; not "a white shirt with black hair"'s shirt)
            lead = re.findall(r"[a-z-]+", re.split(r"\bhair\b", clause.lower())[0])[-3:]
            words = {_HAIR_WORD[w] for x in lead for w in x.split("-") + [x] if w in _HAIR_WORD}
            if len(words) == 1:
                out[norm(it["who"])] = words.pop()
            break
    return out


PLATE_SCHEMA = {"type": "object", "properties": {"things": {"type": "array", "items": {"type": "object", "properties": {
    "what": {"type": "string"},
    "x": {"type": "number", "description": "the horizontal position of the middle of this thing in the picture, 0 = the "
                                           "left edge, 1 = the right edge; -1 when it is not in the picture"}},
    "required": ["what", "x"]}}}, "required": ["things"]}
FLAT = 0.15    # m: a thing this low is the ground of the picture (a road, a field, a mat), not one of its objects
OVERHEAD = 2.0  # m: a thing that begins this high is overhead (a roof, an awning): seen across the whole top


def _seen_middle(lm: dict, cam: dict, dx: float, dy: float, hfov: float) -> float | None:
    """The angle of the middle of the part of a landmark's footprint in the camera's view (None when none of it is):
    points along its long axis, those in front of the camera and within the view, the middle of their angles."""
    import math
    w, d = float(lm.get("w") or 0), float(lm.get("d") or 0)
    x0, y0 = float(lm["x"]), float(lm["y"])
    n = 1 if max(w, d) < 1 else 21
    angs = []
    for k in range(n):
        f = 0.0 if n == 1 else k / (n - 1) - 0.5
        px, py = (x0 + f * w, y0) if w >= d else (x0, y0 + f * d)
        rx, ry = px - float(cam["x"]), py - float(cam["y"])
        fwd, lat = rx * dx + ry * dy, rx * dy - ry * dx
        if fwd <= 0.3:
            continue
        a = math.degrees(math.atan2(lat, fwd))
        if abs(a) <= hfov / 2 + 5:
            angs.append(a)
    return (min(angs) + max(angs)) / 2 if angs else None


def plate_layout(plan: dict, cam: dict, hfov: float = 75.0) -> dict[str, float]:
    """Where the floor plan puts each thing of the place from a place picture's camera: its angle in degrees, minus to
    the left, plus to the right (a camera facing +y has +x on its right: along_counter, the road at the left)."""
    dx, dy = float(cam["to_x"]) - float(cam["x"]), float(cam["to_y"]) - float(cam["y"])
    n = (dx * dx + dy * dy) ** 0.5 or 1.0
    dx, dy = dx / n, dy / n
    out: dict[str, float] = {}
    seen: dict[str, int] = {}
    for lm in plan.get("landmarks") or []:
        what = str(lm.get("what") or "")
        if not what or float(lm.get("h") or 0) < FLAT or float(lm.get("z") or 0) >= OVERHEAD:
            continue
        seen[what] = seen.get(what, 0) + 1
        # a long thing (the road beside the stall, 14 m) is judged by the middle of the part the camera sees, not by
        # its centre, which may lie out of the picture
        ang = _seen_middle(lm, cam, dx, dy, hfov)
        if ang is not None:
            out[what] = ang
    return {w: a for w, a in out.items() if seen[w] == 1}   # four "bamboo post"s: which one is which cannot be told


def plate_faults(expected: dict[str, float], seen: dict[str, float]) -> list[str]:
    """Pairs of things the picture has the other way round from the plan (both in it, clearly apart in both)."""
    out = []
    names = [w for w in expected if 0 <= seen.get(w, -1) <= 1]
    for i, a in enumerate(names):
        for b in names[i + 1:]:
            want, got = expected[a] - expected[b], seen[a] - seen[b]
            if abs(want) >= 15 and abs(got) >= 0.1 and (want > 0) != (got > 0):
                left, right = (a, b) if want < 0 else (b, a)
                out.append(f"ngược phía so với sơ đồ: {left} phải ở bên trái {right}")
    return out


def check_plate(sb: dict, place: str, angle: str, picture: Path) -> dict:
    plan = ((sb.get("sets") or {}).get("plans") or {}).get(place) or {}
    cam = (plan.get("cams") or {}).get(angle)
    if not cam:
        raise SystemExit(f"{place}|{angle}: sơ đồ không có góc này")
    expected = plate_layout(plan, cam, float(cam.get("hfov") or 75.0))
    got = llm.ask(SYSTEM, "This is a picture of a place. For each of these things give where its middle is across the "
                  "picture (0 left edge, 1 right edge, -1 not in the picture): " + "; ".join(expected) + ".",
                  PLATE_SCHEMA, role="visual", images=[Path(picture)], max_tokens=1500)
    seen = {}
    for it in got.get("things") or []:
        w = next((k for k in expected if k.lower() == str(it.get("what") or "").strip().lower()), None)
        if w is not None:
            seen[w] = float(it.get("x", -1))
    return {"place": place, "angle": angle, "picture": str(picture), "expected": expected, "seen": seen,
            "faults": plate_faults(expected, seen)}


def main(argv: list[str]) -> int:
    sys.stdout.reconfigure(encoding="utf-8")
    pid, out = int(argv[0]), Path(argv[1])
    files = dict(a.split("=", 1) for a in argv[argv.index("--file") + 1:] if "=" in a) if "--file" in argv else {}
    if "--plate" in argv:   # a place picture against its floor plan
        sb = json.loads((config.DATA / "projects" / str(pid) / "storyboard.json").read_text(encoding="utf-8"))
        bad = 0
        for a in argv[argv.index("--plate") + 1:]:
            key, f = a.rsplit("=", 1)
            place, angle = key.split("|", 1)
            r = check_plate(sb, place, angle, Path(f))
            print(f"{key}: " + ("ỔN" if not r["faults"] else "LỖI\n  " + "\n  ".join(r["faults"])), flush=True)
            bad += bool(r["faults"])
        return 1 if bad else 0
    if "--picture" in argv:   # the pictures clips start from, before any credit
        pics = dict(a.split("=", 1) for a in argv[argv.index("--picture") + 1:] if "=" in a)
        bad = 0
        for c, f in pics.items():
            r = check_picture(pid, out, c, out / f if not Path(f).is_absolute() else Path(f))
            print(f"{c} ({f}): " + ("ỔN" if not r["faults"] else "LỖI\n  " + "\n  ".join(r["faults"])), flush=True)
            bad += bool(r["faults"])
        return 1 if bad else 0
    clips = [a for a in argv[2:] if not a.startswith("--") and "=" not in a]
    bad = 0
    for c in clips:
        r = check_clip(pid, out, c, Path(files[c]) if c in files else None)
        (out / "clips" / f"{c}.check.json").write_text(json.dumps(r, ensure_ascii=False, indent=1), encoding="utf-8")
        print(f"{c}: " + ("ỔN" if not r["faults"] else "LỖI\n  " + "\n  ".join(r["faults"])), flush=True)
        bad += bool(r["faults"])
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
