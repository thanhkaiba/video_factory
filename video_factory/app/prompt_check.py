"""Every Flow prompt looked over before it is sent: the faults Tập 5's prompts carried into paid clips.

Each rule is one fault that cost a clip (Fable's review and the owner's notes, 2026-12-11/12):
- a Character's words cut mid-word ("the same clothes seen from )": 31 prompts);
- a person named by a common noun ("the young man behind her"): Flow cannot tell who it is and draws a stranger
  (s038's soldier with a black moustache, 9 of the 18 faulty clips);
- two lights in one clip ("dusk, the sky dimming" and "it is night"): s056, s079, s081, s083;
- "No person appears" with someone stood at a thing in the same prompt (s003);
- more than two Characters (Flow takes two);
- "Only these N people appear" with another number of names;
- a reference nobody uploaded;
- a painted person also described to be drawn again (s141 came out with two Ba Tu);
- digits in a line the model speaks ("1991" read as "một nghìn");
- people put on a side of a divider (the "# dividers:" line) with no word that nobody stands past its end (s020: Cuong beside the counter's
  open end, inside the stall to the eye in shot 1, beyond the counter in shot 2);
- a prop of the place someone stands at (the "# props:" line flow_pack writes from the floor plan) with no word that
  they stand right at it (s004/s020: the telephone by Cuong's hand in one clip, across the counter from him in the
  next); any small thing of the plan, never a word list of telephones (owner, 2026-12-12).

    python -m app.prompt_check <flow out dir>      (every prompts/*.txt against assets.json)
"""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path

ADJ = (r"young|old|older|elderly|middle-aged|stocky|thin|tall|short|fat|plump|bald|big|burly|heavy|heavy-set|lean|"
       r"slim|skinny|stooped|hunched|village|grey-haired|white-haired|two|three|other|second|first")
GARMENTS = (
    r"padded\s+jacket|jacket|shirt|blouse|coat|vest|waistcoat|tunic|robe|dress|gown|"
    r"pith\s+helmet|conical\s+hat|straw\s+hat|hat|cap|helmet|turban|beret|headscarf|scarf|shawl|"
    r"trousers|pants|shorts|skirt|apron|uniform|sweater|cardigan|raincoat|poncho|suit|clothes|"
    r"ao\s+ba\s+ba|ao\s+dai"
)
PERSON = (rf"\b(?:[Tt]he|[Aa]n?)\s+(?:(?:{ADJ})\s+)*(?:man|woman|men|women|boy|girl|lady|ladies|villager|villagers|"
          r"customer|customers|stranger|neighbour|neighbor|elder|elders|guest|guests|worker|clerk|soldier|peasant)\b"
          rf"(?!['’]\s*side)(?:['’]s)?(?:\s+in\s+(?:(?:(?:an?|the)\s+)?(?:[a-z-]+\s+){{0,3}}(?:{GARMENTS})\b"
          r"|(?!the\b|front\b|back\b|place\b|line\b|charge\b|silence\b|tears\b|turn\b|time\b)[a-z-]+\b))?")
MAX_CHARACTERS = 2


def _spoken_segments(body: str, lang_name: str = "Vietnamese") -> list[str]:
    """Every utterance spoken by a character or V.O. narrator in `body` (both legacy quoted and unquoted formats)."""
    out = list(re.findall(r'says in [A-Z][\w ]*?(?:, [^:"]*)?: "([^"]*)"', body))
    pat = re.compile(
        rf"\([^)\n]*?\bin {re.escape(lang_name)}\b[^)\n]*?\):\s*([^\n]+?)"
        r"(?=\s*\([^)\n]*?:\s*mouth closed|\s+Shot \d+\s*\(|\s+Keep every character|\s+Only these \d+|\s+No people appear|$)"
    )
    out += [m.group(1).strip() for m in pat.finditer(body)]
    return out


def faults(text: str, assets: list[str]) -> list[str]:
    """Faults of one prompt (its "# ..." header lines included), in plain words; [] when it is clean."""
    out: list[str] = []
    head = {m.group(1): m.group(2).strip() for m in re.finditer(r"^# (\w+): ?(.*)$", text, re.M)}
    body = "\n".join(ln for ln in text.splitlines() if not ln.startswith("# "))
    # cut off
    if body.count("(") != body.count(")") or re.search(r"\b(?:from|the|of|a|an|and|with|to|in|at)\s*\)", body):
        out.append("words cut off mid-sentence (a Character's description ends in '... from )' or a bracket is open)")
    # people by a common noun (excluding the character sheet definitions themselves)
    scan_body = re.sub(r"draw [A-Z][\w ]*? exactly as this description:[^\n]*?(?=\n|Shot \d+\s*\(|@[A-Za-z0-9_]+ is |$)", "", body)
    for m in dict.fromkeys(x.group(0) for x in re.finditer(PERSON, scan_body)):
        out.append(f"'{m}' names nobody: Flow draws a stranger for it; use the person's name")
    # two lights, or daytime sunlight left inside a night/dusk clip
    light_hdr = " ".join(re.findall(r"Light in every shot[^.]*\.", body))
    light = light_hdr + " " + body
    if re.search(r"\bit is night\b|\bnight, dark sky\b", light, re.I) and re.search(r"\bdusk\b|\bsky dimming\b", light, re.I):
        out.append("night and dusk in one clip: one light only")
    if re.search(r"\b(?:night, dark sky|it is night|dusk, the sky dimming|it is dusk)\b", light_hdr, re.I) \
            and re.search(r"\bclear sunlight\b|\bbright daylight\b", body, re.I):
        out.append("daytime 'clear sunlight' mixed with night or dusk in one clip: use night/dusk style")
    # nobody in the frame, yet someone stands at a thing in the same shot (or in a single-block prompt)
    shot_blocks = re.findall(r"Shot \d+\s*\([^)]*\):.*?(?=\nShot \d+\s*\(|\nKeep every character|$)", body, re.S)
    blocks_to_check = shot_blocks if shot_blocks else [body]
    if re.search(r"\bNo people appear\.", body) and re.search(r"\b(?:stands right at|sits right beside)\b", body):
        out.append("'No person appears' and someone 'stands right at' a thing in the same prompt")
    elif any(re.search(r"\bNo person appears\b|\bNo people appear\b", b)
             and re.search(r"\b(?:stands right at|sits right beside)\b", b) for b in blocks_to_check):
        out.append("'No person appears' and someone 'stands right at' a thing in the same prompt")
    if re.search(r"\bNo people appear\.", body) and re.search(
            r"\b(?:Acting:|(?:exactly|only) (?:\d+|one|two|three|four|five|six) (?:people|person|men|women)\b)", body, re.I):
        out.append("No people appear conflicts with the requested cast or acting")
    # Characters (header and actual @..._char_... chips in body)
    cast = [c.strip() for c in head.get("cast", "").split(",") if c.strip()]
    char_refs = list(dict.fromkeys(re.findall(r"@([A-Za-z0-9]+_char_[A-Za-z0-9_]+)", body)))
    if len(cast) > MAX_CHARACTERS:
        out.append(f"{len(cast)} Characters: Flow takes {MAX_CHARACTERS}")
    elif len(char_refs) > MAX_CHARACTERS:
        out.append(f"{len(char_refs)} Characters in prompt body: Flow takes {MAX_CHARACTERS}")
    m = re.search(r"Only these (\d+) people appear: ([^.;]+)[.;]", body)
    if m and int(m.group(1)) != len([x for x in m.group(2).split(",") if x.strip()]):
        out.append(f"'Only these {m.group(1)} people appear' names {len(m.group(2).split(','))} people")
    # clip duration overflow
    if head.get("duration") and head.get("seconds"):
        try:
            dur_s, need_s = float(head["duration"]), float(head["seconds"])
            if need_s > dur_s + 0.02:
                out.append(f"spoken timing ({need_s:.2f}s) exceeds clip duration ({dur_s:.1f}s): speech will be cut off")
        except ValueError:
            pass
    # a reference nobody uploaded, or two conflicting place/crowd plates in one clip
    names = set(assets)
    refs_in_body = list(dict.fromkeys(re.findall(r"@([A-Za-z0-9_]+)", body)))
    for ref in refs_in_body:
        if names and ref not in names:
            out.append(f"@{ref} is not among the uploaded references")
    want_place = head.get("place", "").strip()
    if want_place:
        place_refs = [r for r in refs_in_body if re.search(r"_(?:scene|crowd)_", r)]
        for r in place_refs:
            if r != want_place:
                out.append(f"@{r} conflicts with '# place: {want_place}' (two different place/crowd plates in one clip)")
    # painted and described again
    for who in re.findall(r"(\b[A-Z][\w ]{1,30}?) (?:\([^)]*\) )?is already painted in @", body):
        if re.search(rf"draw {re.escape(who.strip())} exactly as this description", body):
            out.append(f"{who.strip()} is painted in the place picture and also described to be drawn: drawn twice")
    # a side of a divider (the "# dividers:" flow_pack writes from its own side sentences), but its ends left open
    if "scenes" in head and "dividers" not in head:
        out.append("no '# dividers:' line: written before the dividers' ends were checked; write the clip again "
                   "with flow_pack")
    for what in [x.strip() for x in head.get("dividers", "").split(";") if x.strip()]:
        said = [s for s in re.split(r"(?<!\d)[.\n]\s*", body) if re.search(rf"\b{re.escape(what)}(?!\w)", s)]
        if not any(re.search(r"\b(?:past|beside) (?:either end|its end|the end)\b", s) for s in said):
            out.append(f"people are put on a side of the {what} but nothing says nobody stands past its end: "
                       "Flow puts them beside its open end, on neither side")
    # a prop of the place someone stands at, but no word puts them there
    if "scenes" in head and "props" not in head:
        out.append("no '# props:' line: written before the props people stand at were checked; write the clip again "
                   "with flow_pack")
    for prop in [x.strip() for x in head.get("props", "").split(";") if x.strip()]:
        if not re.search(rf"\b(?:stands? right at|sits? right beside) the {re.escape(prop)}(?!\w)", body):
            out.append(f"someone stands at the {prop} on the floor plan but nothing says they stand right at it: Flow "
                       "puts it anywhere, by them in one clip and across from them in the next")
    # digits in speech: a Vietnamese line is said as its words (dreamina_pack.spoken; other languages keep digits)
    if head.get("language", "vi") == "vi":
        for said in _spoken_segments(body, "Vietnamese"):
            if re.search(r"\d", said):
                out.append(f"digits in a spoken line ('{said[:40]}'): write them as words")
    return out


def check_dir(out: Path) -> dict[str, list[str]]:
    """{clip: faults} for every prompt in out/prompts with any, against out/assets.json."""
    aj = out / "assets.json"
    assets = [it["name"] for it in json.loads(aj.read_text(encoding="utf-8")).get("items") or []] if aj.exists() else []
    crowd = [d.get("upload") for f in (out / "crowd").glob("*.json") if (out / "crowd").exists()
             for d in [json.loads(f.read_text(encoding="utf-8"))] if isinstance(d, dict)] if (out / "crowd").exists() else []
    voices = out / "voices.json"
    extra = [v.get("name") for v in json.loads(voices.read_text(encoding="utf-8")).values()
             if isinstance(v, dict) and v.get("name")] if voices.exists() else []
    known = assets + [c for c in crowd if c] + extra
    got = {}
    for f in sorted((out / "prompts").glob("*.txt")):
        fl = faults(f.read_text(encoding="utf-8"), known)
        if fl:
            got[f.stem] = fl
    return got


def main(argv: list[str]) -> int:
    sys.stdout.reconfigure(encoding="utf-8")
    got = check_dir(Path(argv[0]))
    for clip, fl in got.items():
        print(f"{clip}: " + " | ".join(fl))
    print(f"{len(got)} prompt có lỗi")
    return 1 if got else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
