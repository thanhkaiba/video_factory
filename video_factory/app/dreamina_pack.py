"""A film's Dreamina Elements, named so no two films (or two Cườngs) ever share one.

Name = <series>_<kind>_<id>, at most 40 characters, lowercase ASCII:
  - char:  id is cast.slug(name), the id the app already keys every cast picture by, so "Cường" (cuong),
           "Cường (áo trắng)" (cuong_ao_trang) and "Cường (áo may ô)" (cuong_ao_may_o) stay apart;
  - scene: id is the place's initials plus its plate's view and state, one Element per plate the scenes use
           ("Bà Tư's tea stall|from_behind_counter" -> btsts_from_behind_counter; its night plate adds _night);
  - prop:  id is the prop's slug (a prop with no picture of its own is listed as missing).
Too long a name keeps its start and ends in a short hash of the whole, so it stays unique.

    python -m app.dreamina_pack <project id> <series> [--scenes 1-19] [--out elements.json]
                                [--as "village man in the queue=Người làng 2"] ...
writes the manifest D:/VideoFactory/tools/dreamina_web/elements.py push reads.
"""
from __future__ import annotations

import hashlib
import json
import re
import sys
from pathlib import Path

from . import cast, config, sets

NAME_MAX = 40
KINDS = {"char": "Character", "scene": "Scene", "prop": "Prop"}


def _channel(pid: int, sb: dict) -> int:
    """The film's channel: the storyboard's own note of it, else the video's row (a storyboard saved without it gave
    channel 0, and every cast picture and plate was "missing")."""
    if sb.get("_channel"):
        return int(sb["_channel"])
    from . import db
    return int((db.get_video(pid) or {}).get("channel_id") or 0)


def element_name(series: str, kind: str, ident: str) -> str:
    series = cast.slug(series)
    ident = cast.slug(ident)
    name = f"{series}_{kind}_{ident}"
    if len(name) <= NAME_MAX:
        return name
    tag = hashlib.md5(name.encode()).hexdigest()[:5]
    return name[: NAME_MAX - len(tag) - 1].rstrip("_") + "_" + tag


def _scenes(sb: dict, spec: str | None) -> list[dict]:
    scenes = sb.get("scenes") or []
    if not spec:
        return scenes
    a, _, b = spec.partition("-")
    return scenes[int(a) - 1: int(b or a)]


def _base(name: str) -> str:
    return name.split(" (")[0].strip()


def _people(scenes: list[dict], stand_in: dict[str, str]) -> list[str]:
    """Everyone seen in these scenes, in the costume they wear there: a speaker named only "Cường" is the
    "Cường (áo trắng)" standing in the scene, not a second Cường. stand_in maps a staging role
    ("village man in the queue") to the cast member who plays it."""
    seen: list[str] = []
    for sc in scenes:
        present = [p.get("who") for p in (sc.get("staged") or {}).get("present") or [] if isinstance(p.get("who"), str)]
        names = list(present)
        if not present:
            names.extend(q["who"] for q in sc.get("layout") or [] if isinstance(q, dict) and q.get("who"))
            if not names:
                names.extend(n for n in sc.get("acting") or {} if n != "extra")
        for n in list(sc.get("speakers") or []) + list(sc.get("cast") or []):
            if isinstance(n, str) and not any(_base(m) == _base(n) for m in present):
                names.append(n)
        for n in names:
            n = stand_in.get(n, n).strip()
            if n and n not in seen:
                seen.append(n)
    return seen


def _look(sb: dict, cid: int, name: str) -> str:
    for c in (sb.get("cast") or []) + cast.load(cid):
        if c.get("name") == name and c.get("look"):
            return c["look"]
    extras = config.DATA / "cast" / str(cid) / "extras.json"
    if extras.exists():
        for c in json.loads(extras.read_text(encoding="utf-8")):
            if c.get("name") == name:
                return c.get("look", "")
    return ""


def _initials(name: str) -> str:
    return "".join(w[0] for w in cast.slug(name).split("_") if w)


def _plates(sb: dict, cid: int, scenes: list[dict]) -> list[tuple[str, Path, str]]:
    """(id, plate file, description) for each place picture these scenes are drawn on, in first-use order."""
    ch_cfg = {}
    if cid:
        try:
            from . import db
            ch_cfg = (db.get_channel(cid) or {}).get("config") or {}
        except Exception:  # noqa: BLE001
            ch_cfg = {}
    use_one = sets.one_view(ch_cfg) if cid else False
    places = {p.get("name"): p for p in (sb.get("sets") or {}).get("places") or []}
    out: dict[Path, tuple[str, Path, str]] = {}
    for sc in scenes:
        f = sets.scene_plate(cid, sc)
        place, angle = ((sc.get("setup") or "").split("|", 1) + [""])[:2]
        if (not f or not f.is_file()) and use_one and place:
            m = sets.master_plate(cid, sb, sc)
            if m and m.is_file():
                f = m
                angle = sets.main_angle(sb, place) or angle
        if not f or f in out:
            continue
        state = f.stem.split("__", 2)[2] if f.stem.count("__") >= 2 else ""
        ident = "_".join(cast.slug(x) for x in (_initials(place), angle, state) if x)
        pl = places.get(place) or {}
        view = next((a.get("view") for a in pl.get("angles") or [] if a.get("id") == angle), "") or angle
        out[f] = (ident, f, f"{place}, {view}. {pl.get('look', '')}".strip())
    return list(out.values())


def _picture(cid: int, name: str) -> Path | None:
    d = config.DATA / "cast" / str(cid)
    s = cast.slug(name)
    for p in (d / "dreamina" / f"{s}.png", d / f"{s}_body.jpg", d / f"{s}.jpg"):  # cuts/ are see-through: no
        if p.is_file():
            return p
    return None


def manifest(pid: int, series: str, spec: str | None = None,
             stand_in: dict[str, str] | None = None) -> tuple[list[dict], list[str]]:
    sb = json.loads((config.DATA / "projects" / str(pid) / "storyboard.json").read_text(encoding="utf-8"))
    cid = _channel(pid, sb)
    items: list[dict] = []
    missing: list[str] = []
    for who in _people(_scenes(sb, spec), stand_in or {}):
        pic = _picture(cid, who)
        if not pic:
            missing.append(f"char {who}: chưa có ảnh")
            continue
        items.append({"name": element_name(series, "char", who), "type": KINDS["char"], "id": cast.slug(who),
                      "who": who, "image": str(pic).replace("\\", "/"), "description": _look(sb, cid, who)})
    for ident, f, desc in _plates(sb, cid, _scenes(sb, spec)):
        if not f.is_file():
            missing.append(f"scene {ident}: chưa có ảnh {f.name}")
            continue
        items.append({"name": element_name(series, "scene", ident), "type": KINDS["scene"], "id": ident,
                      "who": f.stem, "image": str(f).replace("\\", "/"), "description": desc})
    for what in dict.fromkeys(pr for sc in _scenes(sb, spec) for pr in sc.get("props") or [] if isinstance(pr, str)):
        missing.append(f"prop {what}: chưa có ảnh riêng (đang nằm sẵn trong ảnh bối cảnh)")
    return items, missing


def main(argv: list[str]) -> int:
    if len(argv) < 2:
        print(__doc__)
        return 2
    spec = argv[argv.index("--scenes") + 1] if "--scenes" in argv else None
    out = Path(argv[argv.index("--out") + 1]) if "--out" in argv else Path("elements.json")
    stand_in = dict(a.split("=", 1) for i, a in enumerate(argv) if i and argv[i - 1] == "--as")
    items, missing = manifest(int(argv[0]), argv[1], spec, stand_in)
    out.write_text(json.dumps(items, ensure_ascii=False, indent=1), encoding="utf-8")
    for e in items:
        print(f"{e['name']:42s} {e['who']:28s} {e['image']}")
    for m in missing:
        print("THIẾU", m)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))


# ---------------------------------------------------------------------------------------------------------------
# Seedance prompts, one per segment, written from the director's own scene notes (shot, staging, acting, video_prompt)

STYLE = ("2D hand-drawn cel animation, clean outlines, flat colors with soft shading, simple watercolor background, "
         "same drawing style as the character references.")
LOCK = ("Keep every character exactly like their reference image: same face, hair, clothes and drawing style. "
        "Faces show the emotion written for each shot, natural and not exaggerated; nobody glares at or scolds "
        "another person unless the shot says so. Every thing already in the place picture appears once, where it "
        "stands there; never draw a second copy of it.")
# What a place's pictures must never show is its own: flow_pack.place_rules (2026-12-12).
SPEAK = ("Lips move only where @AUDIO has speech, in sync with it; generate no other voices or words. "
         "Natural ambient sound only. No music, no narration, no subtitles, no on-screen text.")
QUIET = ("No one speaks in this clip: mouths stay closed, generate NO speech and no voices. "
         "Natural ambient sound only. No music, no narration, no subtitles, no on-screen text.")
CAMERA = {"close": "close-up on {on}", "medium": "medium shot of {on}", "object": "insert close-up of the {on}",
          "establishing": "wide establishing shot", "group_back": "wide shot from behind the group, looking at {on}",
          "over_shoulder": "over-the-shoulder shot from behind {over} onto {on}"}


def _fold_ascii(text: str) -> str:
    """Fold Vietnamese diacritics to plain ASCII without stripping parenthetical clauses."""
    import unicodedata
    plain = (text or "").replace("đ", "d").replace("Đ", "D")
    return unicodedata.normalize("NFKD", plain).encode("ascii", "ignore").decode()


def _ascii(name: str) -> str:
    return _fold_ascii(_base(name)).strip()


def _wav_len(f: Path) -> float:
    import wave
    with wave.open(str(f)) as w:
        return w.getnframes() / float(w.getframerate())


def _seen(sc: dict, stand_in: dict[str, str]) -> list[str]:
    """Who can be seen in the shot: the one it is on, the one it looks past, and anyone its own words name."""
    st = sc.get("staged") or {}
    present = [p.get("who") for p in st.get("present") or [] if isinstance(p.get("who"), str)]
    words = (sc.get("video_prompt") or "") + " " + json.dumps(sc.get("acting") or {}, ensure_ascii=False)
    wide = sc.get("shot") in ("establishing", "group_back")
    out = []
    for n in present:
        if n in (st.get("on"), st.get("over")) or wide or _base(n) in words:
            out.append(stand_in.get(n, n))
    return list(dict.fromkeys(out))


def plan(pid: int, series: str, groups: list[tuple[int, int]], stand_in: dict[str, str], out: Path,
         when: str = "") -> list[dict]:
    """Write out/prompts/segNN.txt + out/voice/segNN_ref.wav (the segment's on-screen speech at its own seconds, the
    audio reference Seedance lip-syncs to) and return the segments list assemble.py reads."""
    import subprocess
    sb = json.loads((config.DATA / "projects" / str(pid) / "storyboard.json").read_text(encoding="utf-8"))
    cid = _channel(pid, sb)
    audio = config.DATA / "projects" / str(pid) / "audio"
    scenes = sb.get("scenes") or []
    plates = {f: ident for ident, f, _ in _plates(sb, cid, scenes)}
    (out / "prompts").mkdir(parents=True, exist_ok=True)
    (out / "voice").mkdir(parents=True, exist_ok=True)
    segs = []
    for k, (a, b) in enumerate(groups, 1):
        seg = f"seg{k:02d}"
        t, shots, refs, lines, talk, cast_seen = 0.0, [], [], [], [], []
        for i in range(a - 1, b):
            sc = scenes[i]
            wav = audio / f"{i:03d}.wav"
            d = _wav_len(wav) + 0.15
            st = sc.get("staged") or {}
            plate = sets.scene_plate(cid, sc)
            scene_el = element_name(series, "scene", plates.get(plate, "")) if plate in plates else ""
            if scene_el and scene_el not in refs:
                refs.append(scene_el)
            seen = _seen(sc, stand_in)
            for n in seen:
                el = element_name(series, "char", n)
                if el not in refs:
                    refs.append(el)
                if n not in cast_seen:
                    cast_seen.append(n)
            on = stand_in.get(st.get("on") or "", st.get("on") or "")
            over = stand_in.get(st.get("over") or "", st.get("over") or "")
            cam = CAMERA.get(sc.get("shot") or "", "shot of {on}").format(on=_ascii(on) if on in seen else (on or "the scene"),
                                                                            over=_ascii(over) if over else "")
            if over and sc.get("shot") in ("close", "medium") and over in seen:
                cam += f", seen past {_ascii(over)}'s shoulder in the near foreground"
            acting = "; ".join(f"{_ascii(n)}: {v}" for n, v in (sc.get("acting") or {}).items())
            vp = sc.get("video_prompt") or ""
            for n in seen:
                vp = vp.replace(_base(n), _ascii(n))
            speakers = [stand_in.get(s, s) for s in sc.get("speakers") or []]
            speak = ""
            if speakers:
                who = next((n for n in seen if _base(n) == _base(speakers[0])), speakers[0])
                talk.append((t, wav))
                if who == on:
                    speak = f" {_ascii(who)} says the words heard in @AUDIO at this moment, lips in sync with them."
                else:
                    speak = f" {_ascii(who)} speaks with their back to the camera; no lips are seen."
            else:
                speak = " Nobody speaks in this shot; mouths stay closed."
            shots.append(f"Shot {len(shots) + 1} ({t:.1f}-{t + d:.1f}s): {'hard cut to ' if shots else ''}{cam}. {vp}"
                         + (f" Acting: {acting}." if acting else "") + speak)
            text = (sc.get("narration") or "").strip().strip("“”\"")
            lines.append({"at": round(t, 2), "file": str(wav).replace("\\", "/"), "text": text})
            t += d
        seconds = max(4, min(15, int(t) + (1 if t - int(t) > 0.1 else 0)))  # a clip 0.1 s short of the voice is fine
        names = [n for n in cast_seen]
        who_is = " ".join(f"@{element_name(series, 'char', n)} is {_ascii(n)}." for n in names)
        where = " ".join(f"@{r} is the place." for r in refs if "_scene_" in r)
        ref_wav = None
        if talk:
            ref_wav = out / "voice" / f"{seg}_ref.wav"
            ins, mix = [], []
            for j, (at, w) in enumerate(talk):
                ins += ["-i", str(w)]
                ms = int(at * 1000)
                mix.append(f"[{j}:a]adelay={ms}|{ms}[v{j}]")
            graph = ";".join(mix) + ";" + "".join(f"[v{j}]" for j in range(len(talk))) + \
                f"amix=inputs={len(talk)}:duration=longest,volume={len(talk)},apad=whole_dur={max(2.0, seconds)}[o]"
            subprocess.run(["ffmpeg", "-v", "error", "-y", *ins, "-filter_complex", graph, "-map", "[o]", "-t",
                            f"{max(2.0, seconds)}", "-ar", "44100", "-ac", "1", str(ref_wav)], check=True)
        n_people = len(names)
        from .flow_pack import place_rules   # (flow_pack imports this module)
        plans = (sb.get("sets") or {}).get("plans") or {}
        rules = " ".join(dict.fromkeys(place_rules(plans.get(scenes[i].get("place") or "")) for i in range(a - 1, b)))
        prompt = " ".join(x for x in (
            STYLE, when, where, who_is, " ".join(shots), LOCK,
            f"Only these {n_people} people appear, no other people." if n_people else "No people appear.",
            rules, SPEAK if talk else QUIET) if x)
        head = [f"# model: Seedance 2.0 Mini", "# mode: Omni reference", "# ratio: 16:9", f"# duration: {seconds}",
                f"# seconds: {t:.2f}", f"# scenes: {a}-{b}"]
        if ref_wav:
            head.append(f"# audio: {str(ref_wav).replace(chr(92), '/')}")
        (out / "prompts" / f"{seg}.txt").write_text("\n".join(head) + "\n" + prompt + "\n", encoding="utf-8")
        segs.append({"seg": seg, "clip": f"clips/{seg}.mp4", "seconds": seconds, "trim": round(t, 2),
                     "scenes": [a, b], "refs": refs, "audio_ref": bool(ref_wav), "lines": lines})
    (out / "segments.json").write_text(json.dumps(segs, ensure_ascii=False, indent=1), encoding="utf-8")
    return segs


# ---------------------------------------------------------------------------------------------------------------
# Lines a video model speaks itself: numbers written the way they are read (owner 2026-12-11: "1991" was read
# "một nghìn" by Flow). Subtitles keep the digits; only the words the model is asked to say are spelled out.

_DIGITS = ["không", "một", "hai", "ba", "bốn", "năm", "sáu", "bảy", "tám", "chín"]


def _under_1000(n: int, full: bool) -> str:
    h, t, u = n // 100, n // 10 % 10, n % 10
    out = []
    if full or h:
        out += [_DIGITS[h], "trăm"]
    if t == 0:
        if u and out:
            out.append("linh")
    elif t == 1:
        out.append("mười")
    else:
        out += [_DIGITS[t], "mươi"]
    if u:
        out.append("mốt" if u == 1 and t > 1 else "lăm" if u == 5 and t > 0 else _DIGITS[u])
    return " ".join(out)


def read_number(n: int) -> str:
    """Northern Vietnamese reading: 1991 -> 'một nghìn chín trăm chín mươi mốt', 2005 -> 'hai nghìn không trăm linh năm'."""
    if n == 0:
        return "không"
    parts, units = [], ["", "nghìn", "triệu", "tỷ"]
    groups = []
    while n:
        groups.append(n % 1000)
        n //= 1000
    for i in range(len(groups) - 1, -1, -1):
        g = groups[i]
        if not g:
            continue
        parts.append((_under_1000(g, full=i < len(groups) - 1) + (" " + units[i] if units[i] else "")).strip())
    return " ".join(parts)


def spoken(text: str, lang: str) -> str:
    """The words a model should say, in the channel's language: Vietnamese digits are spelled out (the model read
    "1991" as "một nghìn"); another language keeps them as written."""
    return spoken_vi(text) if lang == "vi" else text


def spoken_vi(text: str) -> str:
    """The words a model should say for a line: thousand-grouped numbers (1.500), decimals (1,5), percentages (30%)
    and plain digit runs spelled out."""
    import re
    text = re.sub(r"\b\d{1,3}(?:\.\d{3})+\b", lambda m: read_number(int(m.group().replace(".", ""))), text)
    text = re.sub(r"\b(\d+),(\d+)\b", lambda m: f"{read_number(int(m.group(1)))} phẩy {read_number(int(m.group(2)))}", text)
    text = re.sub(r"(\d+)\s*%", lambda m: f"{read_number(int(m.group(1)))} phần trăm", text)
    return re.sub(r"\d+", lambda m: read_number(int(m.group())), text)
