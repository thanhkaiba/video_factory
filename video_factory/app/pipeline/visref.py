"""Pictures to draw from, found before drawing (a story set in the past).

The art director's words alone leave an image model to its habits: a bare "sword" comes out European, two armies
in the same clothes, a river that could be anywhere. So, once per video, after the director:

1. research() - the AI looks the period's arms, armour, dress and landscapes up on the web, corrects each side's look
   with the right terms, and names searches that find real reference pictures (museum pieces, period paintings and
   scrolls, photographs of the real place);
2. fetch() - those pictures are taken from Wikimedia Commons (free files, no account), a few per side or place;
3. jobs.py draws from them: one costume reference per side (a soldier dressed and armed as in the photos), and the
   place pictures; every scene that shows that side or place is then drawn with those references.

Nothing here may stop a video: what cannot be found or fetched leaves the drawing as it was.
"""

from __future__ import annotations

import json
import re
import urllib.parse
import urllib.request
from pathlib import Path

UA = {"User-Agent": "VideoFactory/1.0 (reference pictures for an illustration pipeline)"}
PER_QUERY = 2
MAX_FILES = 18


def needed(sb: dict) -> bool:
    """Only a story in another time, with sides or places to get right."""
    return bool(sb.get("period_look")) and bool(sb.get("factions") or sb.get("places"))


def research(sb: dict, log=print) -> None:
    from .. import llm

    if sb.get("visual_refs") is not None or not needed(sb):
        return
    sides = "\n".join(f"- {f['name']}: {f['look']}" for f in sb.get("factions") or [])
    places = "\n".join(f"- {p['name']}: {p.get('look', '')}" for p in sb.get("places") or [])
    system = (
        "You are the visual researcher of a history documentary illustrated by an AI image model. Image models fall "
        "back on medieval Europe (cross-guard swords, knight helmets, plate armour, stone castles) and draw every army "
        "alike. Check how these people really looked against reputable sources - museum collections, archaeology, "
        "period paintings and scrolls, scholarly reconstructions - and give the illustrator words and pictures to draw "
        "from. Never present a guess as a fact."
    )
    prompt = (
        f"Setting: {sb.get('setting', '')}\nLook of the period: {sb.get('period_look', '')}\n\n"
        f"SIDES as the director described them:\n{sides or '(none)'}\n\nPLACES:\n{places or '(none)'}\n\n"
        "1. For each side, rewrite its look in 40-70 words of English with the correct period terms, each item by "
        "shape, material and colour (blade form and guard, armour construction, headgear shape, shields, bows, banners, "
        "clothes and colours), true to that people and century and clearly different from the other side.\n"
        "2. Give searches for Wikimedia Commons that find REAL reference pictures: for each side 2-3 (an actual museum "
        "helmet, armour or sword of that people and century; a period painting, scroll or relief showing them), for each "
        "place 1-2 (a photograph of the real landscape or site today). English, 2-6 words each, specific (e.g. 'Moko "
        "Shurai Ekotoba Mongol soldiers', 'Yuan dynasty iron helmet', 'Bach Dang river', 'Ha Long Bay karst'). Search for "
        "PICTURES of things (an object, a painting, a statue, a landscape), never documents or texts.\n\n"
        "Answer in exactly this layout, one item per line, nothing else:\n"
        "SIDE: <side name exactly as given> | <corrected look>\n"
        "REF: <side or place name exactly as given> | <search>"
    )
    log("AI tra cứu trang phục, vũ khí và địa hình của thời đó để vẽ cho đúng...")
    try:
        text, _ = llm.research(system, prompt)
    except Exception as e:  # noqa: BLE001 - drawn from the director's words, as before
        log(f"Chưa tra cứu được hình ảnh thời đó: {str(e)[:160]}")
        sb["visual_refs"] = []
        return
    names = {f["name"].lower(): f for f in sb.get("factions") or []}
    known = set(names) | {p["name"].lower() for p in sb.get("places") or []}
    refs = []
    for line in text.splitlines():
        m = re.match(r"\s*[-*]?\s*(SIDE|REF)\s*:\s*(.+?)\s*\|\s*(.+?)\s*$", line, re.I)
        if not m:
            continue
        kind, who, what = m.group(1).upper(), m.group(2).strip(), m.group(3).strip()
        if kind == "SIDE" and who.lower() in names and len(what.split()) >= 15:
            names[who.lower()]["look"] = " ".join(what.split()[:80])
        elif kind == "REF" and who.lower() in known and 2 <= len(what) <= 80:
            refs.append({"for": who, "query": what})
    sb["visual_refs"] = refs[:14]
    log(f"Tra cứu hình ảnh: {len(names)} phe được chỉnh lại trang phục, {len(sb['visual_refs'])} từ khoá ảnh tham khảo.")


def _commons(query: str, n: int) -> list[str]:
    """Picture links on Wikimedia Commons for a search (photos and paintings, not maps, diagrams or icons)."""
    params = {"action": "query", "format": "json", "generator": "search", "gsrsearch": f"filetype:bitmap {query}", "gsrnamespace": 6,
              "gsrlimit": 10, "prop": "imageinfo", "iiprop": "url|size|mime", "iiurlwidth": 1024}
    url = "https://commons.wikimedia.org/w/api.php?" + urllib.parse.urlencode(params)
    with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=30) as r:
        got = json.loads(r.read())
    pages = sorted(((got.get("query") or {}).get("pages") or {}).values(), key=lambda p: p.get("index", 99))
    out = []
    for p in pages:
        ii = (p.get("imageinfo") or [{}])[0]
        title = str(p.get("title") or "").lower()
        if ii.get("mime") not in ("image/jpeg", "image/png") or min(ii.get("width") or 0, ii.get("height") or 0) < 400:
            continue
        if re.search(r"\b(map|diagram|chart|logo|icon|flag|coat of arms|stamp|coin|records?|reports?|documents?|letters?|manuscripts?|"
                     r"page|pages|text|decree|edict|inscription|calligraphy|book|vol\.|volume|scan|newspaper|certificate)\b", title):
            continue
        out.append(ii.get("thumburl") or ii.get("url"))
        if len(out) >= n:
            break
    return [u for u in out if u]


def fetch(sb: dict, folder: Path, log=print) -> dict[str, list[Path]]:
    """The reference pictures, by side or place name (kept in the video's folder: fetched once)."""
    out: dict[str, list[Path]] = {}
    refs = sb.get("visual_refs") or []
    if not refs:
        return out
    folder.mkdir(parents=True, exist_ok=True)
    total = 0
    for k, ref in enumerate(refs):
        have = sorted(folder.glob(f"{k:02d}_*.jpg"))
        if not have and total < MAX_FILES:
            try:
                for j, link in enumerate(_commons(ref["query"], PER_QUERY)):
                    with urllib.request.urlopen(urllib.request.Request(link, headers=UA), timeout=60) as r:
                        raw = r.read()
                    if len(raw) > 5000:
                        f = folder / f"{k:02d}_{j}.jpg"
                        _save_jpeg(raw, f)
                        have.append(f)
            except Exception as e:  # noqa: BLE001
                log(f"Không lấy được ảnh tham khảo '{ref['query']}': {str(e)[:120]}")
        total += len(have)
        if have:
            out.setdefault(ref["for"].lower(), []).extend(have)
    if out:
        log(f"Ảnh tham khảo thật (Wikimedia Commons): {sum(len(v) for v in out.values())} ảnh cho {len(out)} phe / địa điểm.")
    return out


def _save_jpeg(raw: bytes, path: Path) -> None:
    import io

    from PIL import Image

    im = Image.open(io.BytesIO(raw)).convert("RGB")
    im.thumbnail((1024, 1024))
    im.save(path, "JPEG", quality=90)
