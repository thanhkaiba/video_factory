"""Picture posts ("Bài đăng"): one drawing of the old days with two of the channel's people talking, their words in
comic speech bubbles, and a status written for Facebook (YouTube's community posts have no API).

The owner, 2026-12-14 ("ảnh hóng hớt giữa các nhân vật và cùng câu nói … chỉ có minh hoạ chuyện xưa thôi, k chia
khung"; "Ngon nghẻ thì thành tính năng create post trên portal"): the three hand-made Rơm Vàng posts became this.

A post lives in data/channels/<cid>/posts/<id>/post.json with its pictures beside it:
- write(): the AI writes it (who, the scene for Flow, the lines, the status) - one call;
- draw(): Flow draws the scene from the people's body sheets (flowdraw), the AI says where each speaker's mouth is,
  bubbles are placed above the heads (the owner drags them on the page if they are off);
- render(): bubbles + the channel's mark (set over Flow's sparkle) -> post.jpg; fast, run on every drag;
- publish(): the owner approves -> a photo post on the channel's Facebook Page.
Nothing is posted without the owner pressing the button (owner-approves-every-picture).
"""
from __future__ import annotations

import json
import re
import threading
import time
from pathlib import Path

from . import brand, cast, config, db

W, H = 1080, 1350          # Facebook's tallest feed picture (4:5)
WRAP = 400                 # a bubble's words wrap at this width
FONT_B = r"C:\Windows\Fonts\segoeuib.ttf"
MARKS = Path(__file__).parent / "static" / "art" / "flowmark"
STYLE = ("Draw a NEW picture in exactly the drawing style of these character sheets - the same faces, bodies and "
         "clothes. A scene from village life of the old days, warm and a little funny, like a picture-story post. "
         "Portrait composition: the people and the action fill the lower two thirds; the top third is calm and plain "
         "(sky, a wall or foliage) so words can be set on it. No text, no letters, no speech bubbles, no frame, no panels.")
_busy: dict[str, str] = {}   # post id -> what is being done to it right now (this process)
_lock = threading.Lock()


class PostError(Exception):
    pass


# ------------------------------------------------------------------ storage
def _root(cid: int) -> Path:
    return config.DATA / "channels" / str(cid) / "posts"


def folder(cid: int, pid: str) -> Path:
    if not re.fullmatch(r"[0-9a-z_-]{1,40}", pid or ""):
        raise PostError("Không có bài đăng này.")
    return _root(cid) / pid


def load(cid: int, pid: str) -> dict:
    f = folder(cid, pid) / "post.json"
    if not f.exists():
        raise PostError("Không có bài đăng này.")
    p = json.loads(f.read_text(encoding="utf-8"))
    p["busy"] = _busy.get(f"{cid}/{pid}", "")
    return p


def save(cid: int, p: dict) -> dict:
    d = folder(cid, p["id"])
    d.mkdir(parents=True, exist_ok=True)
    keep = {k: v for k, v in p.items() if k != "busy"}
    tmp = d / "post.json.tmp"
    tmp.write_text(json.dumps(keep, ensure_ascii=False, indent=1), encoding="utf-8")
    tmp.replace(d / "post.json")
    return p


def all_of(cid: int) -> list[dict]:
    out = []
    root = _root(cid)
    for d in sorted(root.iterdir(), reverse=True) if root.exists() else []:
        if (d / "post.json").exists():
            try:
                out.append(load(cid, d.name))
            except (PostError, ValueError):
                pass
    return out


def picture(cid: int, pid: str, which: str = "post") -> Path:
    return folder(cid, pid) / {"post": "post.jpg", "clean": "clean.png"}[which]


# ------------------------------------------------------------------ writing
def _people(cid: int) -> list[dict]:
    """The channel's people who have a body sheet (Flow draws from it)."""
    out = []
    for c in cast.load(cid):
        if cast.body(cid, c["name"]).exists():
            out.append({"name": c["name"], "look": c.get("look", ""), "voice": c.get("voice", ""), "age": cast._age(c)})
    return out


SCHEMA = {"type": "object", "properties": {
    "topic": {"type": "string"},
    "people": {"type": "array", "items": {"type": "string"}},
    "scene": {"type": "string"},
    "lines": {"type": "array", "items": {"type": "object", "properties": {"who": {"type": "string"}, "said": {"type": "string"}},
                                          "required": ["who", "said"]}},
    "status": {"type": "string"}},
    "required": ["topic", "people", "scene", "lines", "status"]}


def write(cid: int, idea: str = "") -> dict:
    """A new post written by the AI (one call), saved as a draft waiting for its picture."""
    from . import llm

    ch = db.get_channel(cid) or {}
    cfg = ch.get("config") or {}
    people = _people(cid)
    if len(people) < 2:
        raise PostError("Kênh cần ít nhất 2 nhân vật có ảnh toàn thân (trang Nhân vật) để vẽ bài đăng.")
    used = [p.get("topic", "") for p in all_of(cid)][:30]
    system = (
        "You write picture posts for a Facebook page of a video channel. Each post is ONE drawing of the old days "
        "(the era and place of the channel) where two of the channel's people talk, with their words in speech bubbles, "
        "and a short status under it. The joke or the feeling comes from an everyday memory of those days that the "
        "page's viewers lived through: funny, or quietly thoughtful. Write the lines and the status in the channel's "
        "language, as those people really talked: the right words for each person to call themselves and the other, "
        "fitting their ages and how they are related (two old women neighbours call each other 'bà' and themselves "
        "'tôi', never 'cháu'). Exactly TWO lines, one each, and SHORT: at most 12 words a line (a bubble must not hide the picture) - the punchline in few words, the rest of the memory goes in the status. The status: 2-4 short lines that bring back the memory, "
        "one question that invites viewers to share theirs, then 3-5 hashtags starting with the channel's own tag. "
        "Never number the post or mention an episode.\n"
        "people: exactly 2 names, copied from the list, the first one is drawn from the first sheet.\n"
        "scene: in English, for the drawing model, 3-5 sentences: time of day, place, what each person does, where they "
        "stand, the props of the era. Name nobody: say 'the person from the first sheet', 'the person from the second "
        "sheet', and their age if it differs from the sheet. Both faces clearly visible, neither in the top third.\n"
        "lines: exactly 2 lines in the order spoken, one by each person; 'who' is one of the two names.\n"
        "topic: a few words naming the memory (used to avoid repeating it).")
    prompt = (f"Channel: {ch.get('name', '')}\nWhat it is about: {cfg.get('niche') or cfg.get('topics') or ''}\n"
              f"Language: {cfg.get('language') or 'vi'}\n\nPeople (name, age, look, how they talk):\n"
              + "\n".join(f"- {p['name']} ({p['age'] or '?'}): {p['look']} | {p['voice']}" for p in people)
              + (f"\n\nMemories already used, pick another:\n- " + "\n- ".join(u for u in used if u) if any(used) else "")
              + (f"\n\nThe owner's idea for this post: {idea.strip()}" if idea.strip() else ""))
    got = llm.ask(system, prompt, SCHEMA, role="writer", max_tokens=4000)
    names = {p["name"] for p in people}
    who = [n for n in got.get("people", []) if n in names][:2]
    if len(who) < 2:
        raise PostError("AI chọn nhân vật không có trong danh sách, bấm viết lại.")
    lines = [{"who": l["who"] if l.get("who") in who else who[0], "said": str(l.get("said", "")).strip()}
             for l in got.get("lines", []) if str(l.get("said", "")).strip()][:2]
    pid = time.strftime("%Y%m%d-%H%M%S").lower()
    p = {"id": pid, "at": time.time(), "idea": idea.strip(), "topic": got.get("topic", ""), "people": who,
         "scene": got.get("scene", ""), "lines": lines, "status": got.get("status", "").strip(), "state": "draft",
         "layout": None, "mark": None, "wrap": WRAP, "fb": None, "error": ""}
    return save(cid, p)


def edit(cid: int, pid: str, body: dict) -> dict:
    """The owner's changes: lines, status, scene, people, bubble places, the mark's place."""
    p = load(cid, pid)
    for k in ("status", "scene", "topic"):
        if isinstance(body.get(k), str):
            p[k] = body[k].strip()
    if isinstance(body.get("lines"), list):
        p["lines"] = [{"who": str(l.get("who", "")), "said": str(l.get("said", "")).strip()} for l in body["lines"]
                      if str(l.get("said", "")).strip()][:4]
    if isinstance(body.get("people"), list):
        p["people"] = [str(n) for n in body["people"]][:3]
    if isinstance(body.get("layout"), list):
        p["layout"] = [[int(round(float(v))) for v in s[:4]] for s in body["layout"]]
    if isinstance(body.get("mark"), list) and len(body["mark"]) == 2:
        p["mark"] = [int(round(float(v))) for v in body["mark"]]
    if body.get("wrap"):
        p["wrap"] = max(240, min(700, int(body["wrap"])))
    save(cid, p)
    if picture(cid, pid, "clean").exists():
        render(cid, pid)
    return load(cid, pid)


# ------------------------------------------------------------------ drawing
def _run(cid: int, pid: str, what: str, fn) -> None:
    key = f"{cid}/{pid}"
    with _lock:
        if _busy.get(key):
            raise PostError("Bài này đang được làm, chờ chút.")
        _busy[key] = what

    def go():
        try:
            fn()
        except Exception as e:   # the page shows it
            p = load(cid, pid)
            p["error"] = str(e)[:400]
            if p.get("state") == "drawing":
                p["state"] = "draft"
            save(cid, p)
        finally:
            _busy.pop(key, None)

    threading.Thread(target=go, daemon=True, name=f"post-{pid}").start()


def start_draw(cid: int, pid: str) -> dict:
    load(cid, pid)
    _run(cid, pid, "drawing", lambda: draw(cid, pid))
    return load(cid, pid)


def draw(cid: int, pid: str, log=lambda m: None) -> dict:
    """Flow draws the scene; the AI finds the speakers' mouths; bubbles are placed; post.jpg is made."""
    from . import flowdraw

    p = load(cid, pid)
    ch = db.get_channel(cid) or {}
    refs = [cast.body(cid, n) for n in p["people"]]
    if not all(r.exists() for r in refs):
        raise PostError("Thiếu ảnh toàn thân của " + ", ".join(n for n, r in zip(p["people"], refs) if not r.exists()))
    p.update(state="drawing", error="")
    save(cid, p)
    d = folder(cid, pid)
    raw = d / "flow.png"
    if raw.exists():   # a redraw: the old picture is kept, never deleted
        old = d / "_old"
        old.mkdir(exist_ok=True)
        raw.replace(old / f"flow_{int(time.time())}.png")
    flowdraw.draw(cid, ch.get("config") or {}, STYLE + " " + p["scene"], W, H, raw, refs=refs, person=True, log=log)
    from PIL import Image

    corner: list = []
    im = unmark(Image.open(raw).convert("RGB"), corner)
    im.save(picture(cid, pid, "clean"))
    p = load(cid, pid)
    p["mark"] = [min(W - 76, corner[0][0]), min(H - 76, corner[0][1])] if corner else [W - 100, H - 100]
    p["spots"] = {k: list(v) for k, v in speakers(cid, p).items()}   # kept: a new line placed again without asking
    p["layout"] = place(p["lines"], {k: tuple(v) for k, v in p["spots"].items()}, p.get("wrap") or WRAP)
    p["state"] = "ready"
    save(cid, p)
    render(cid, pid)
    return load(cid, pid)


def _hp(im):
    import numpy as np
    from PIL import ImageFilter

    g = im.convert("L")
    return np.asarray(g, np.float32) - np.asarray(g.filter(ImageFilter.GaussianBlur(10)), np.float32)


def find_mark(im, which: str, box: tuple[int, int, int, int], least: float) -> tuple[int, int] | None:
    """Where Flow's mark sits inside `box` (the centre), by matching the saved mark's shape (edges only, so the
    picture under the see-through mark does not matter); None when nothing matches well enough."""
    import numpy as np
    from numpy.lib.stride_tricks import sliding_window_view
    from PIL import Image

    tpl = MARKS / f"{which}.png"
    if not tpl.exists():
        return None
    t = _hp(Image.open(tpl).convert("RGB"))[::2, ::2]
    t = (t - t.mean()) / (t.std() + 1e-3)
    a = _hp(im.crop(box))[::2, ::2]
    if a.shape[0] < t.shape[0] or a.shape[1] < t.shape[1]:
        return None
    win = sliding_window_view(a, t.shape)
    m, sd = win.mean(axis=(2, 3)), win.std(axis=(2, 3)) + 1e-3
    c = ((win * t).mean(axis=(2, 3)) - m * t.mean()) / sd
    y, x = np.unravel_index(np.argmax(c), c.shape)
    if float(c.max()) < least:
        return None
    return box[0] + x * 2 + t.shape[1], box[1] + y * 2 + t.shape[0]


BIG_AT = (900, 1216)   # where Flow's big sparkle has sat on every 1080x1350 picture so far (4 of 4, 2026-12-14)


def _star(size: int, strength: float):
    """The sparkle's see-through map at `size` px: its measured shape (big_alpha.png), at `strength`."""
    import numpy as np
    from PIL import Image

    m = Image.open(MARKS / "big_alpha.png").convert("L")
    m = np.asarray(m if m.width == size else m.resize((size, size), Image.LANCZOS), np.float32) / 255.0
    return np.clip(m / 0.298, 0, 1) * strength


def _fit(px, near, sizes, strengths, reach):
    """The sparkle that, taken off, leaves the fewest edges on its own outline: (left, top, map), or None when no
    try makes the outline clearly fainter (no mark there: a picture's own edges do not fade, they double)."""
    import numpy as np

    best = None
    for size in sizes:
        for st in strengths:
            a = _star(size, st)
            edge = (a > 0) & (a < a.max() * .95)
            if edge.sum() < 20:
                continue
            for dy in range(-reach, reach + 1):
                for dx in range(-reach, reach + 1):
                    x0, y0 = near[0] - size // 2 + dx, near[1] - size // 2 + dy
                    if x0 < 0 or y0 < 0:
                        continue
                    P = px[y0:y0 + size, x0:x0 + size]
                    if P.shape[:2] != a.shape:   # at the picture's edge: only the part inside counts
                        h, w = P.shape[:2]
                        if h < size * .6 or w < size * .6:
                            continue
                        aa, ee = a[:h, :w], edge[:h, :w]
                    else:
                        aa, ee = a, edge
                    q = (P - 255 * aa[..., None]) / (1 - aa[..., None])
                    g = np.hypot(*np.gradient(q.mean(-1)))[ee].mean()
                    plain = np.hypot(*np.gradient(P.mean(-1)))[ee].mean()
                    r = g / max(plain, 1e-3)
                    if best is None or r < best[0]:
                        best = (r, x0, y0, aa)
    return best if best and best[0] < .85 else None   # measured: a real mark .54-.71, none 1.6+


def unmark(im, spots: list | None = None):
    """Flow's marks taken off a 1080x1350 picture.

    Each is white laid over the picture at a fixed strength (the big sparkle: 0.30 inside, soft for 2 px at the
    edge, measured 2026-12-14 on three posts), so, like the Gemini watermark removers (reverse alpha blending:
    original = (seen - a*255) / (1 - a)), the picture under it comes back instead of being smudged. The big one
    sits at BIG_AT; the little corner star (on some answers only, its size and strength vary) is looked for in the
    bottom-right corner."""
    import numpy as np
    from PIL import Image, ImageFilter

    px = np.asarray(im, np.float32).copy()
    found = []
    big = _fit(px, BIG_AT, [112], [0.298], 8)
    if not big:
        guess = find_mark(im, "big", (W // 2, H // 2, W, H), .2)
        big = _fit(px, guess, [112], [0.298], 4) if guess else None
    if big:
        found.append(big)
    guess = find_mark(im, "small", (W - 220, H - 140, W, H), .3)
    # sizes are of the map's box: the star itself spans 0.64 of it (a 56-88 px box: a star 36-56 px wide)
    small = _fit(px, guess, range(56, 100, 4), (.45, .55, .6, .65, .75), 6) if guess else None
    if small:
        found.append(small)
        if spots is not None:
            spots.append((small[1] + small[3].shape[1] // 2, small[2] + small[3].shape[0] // 2))
    for _, x0, y0, a in found:
        h, w = a.shape
        q = (px[y0:y0 + h, x0:x0 + w] - 255 * a[..., None]) / (1 - a[..., None])
        px[y0:y0 + h, x0:x0 + w] = np.clip(q, 0, 255)
    out = Image.fromarray(px.round().astype(np.uint8))
    for _, x0, y0, a in found:   # the thin edge softened a touch
        h, w = a.shape
        ring = Image.fromarray((((a > 0) & (a < a.max() * .85)) * 255).astype(np.uint8)).filter(ImageFilter.MaxFilter(3))
        out.paste(out.crop((x0, y0, x0 + w, y0 + h)).filter(ImageFilter.MedianFilter(3)), (x0, y0), ring)
    return out


def rub(im, at: tuple[int, int], size: tuple[int, int]):
    """A small patch filled with the colour around it (each row from its own left and right ends, so a sky or
    water gradient goes on), edges soft: enough for the little star on a plain corner."""
    import numpy as np
    from PIL import Image, ImageDraw, ImageFilter

    w, h = size
    x0, y0 = max(4, at[0] - w // 2), max(4, at[1] - h // 2)
    x1, y1 = min(im.width - 4, x0 + w), min(im.height, y0 + h)
    px = np.asarray(im, np.float32)
    left = px[y0:y1, x0 - 4:x0].mean(1)
    right = px[y0:y1, x1:x1 + 4].mean(1) if x1 + 4 <= im.width else left
    t = np.linspace(0, 1, x1 - x0)[None, :, None]
    fill = left[:, None, :] * (1 - t) + right[:, None, :] * t
    patch = Image.fromarray(fill.round().astype(np.uint8)).filter(ImageFilter.GaussianBlur(2))
    mask = Image.new("L", (x1 - x0, y1 - y0), 0)
    ImageDraw.Draw(mask).rounded_rectangle((3, 3, x1 - x0 - 4, y1 - y0 + 10), 12, fill=255)
    im = im.copy()
    im.paste(patch, (x0, y0), mask.filter(ImageFilter.GaussianBlur(3)))
    return im


SPOTS = {"type": "object", "properties": {"spots": {"type": "array", "items": {"type": "object", "properties": {
    "who": {"type": "string"}, "mouth_x": {"type": "number"}, "mouth_y": {"type": "number"},
    "head_top_y": {"type": "number"}}, "required": ["who", "mouth_x", "mouth_y", "head_top_y"]}}}, "required": ["spots"]}


def speakers(cid: int, p: dict) -> dict[str, tuple[int, int, int]]:
    """{name: (mouth x, mouth y, top of the head y)} in the 1080x1350 picture, said by the AI looking at it."""
    from . import llm

    looks = {c["name"]: c.get("look", "") for c in cast.load(cid)}
    who = list(dict.fromkeys(l["who"] for l in p["lines"]))
    try:
        got = llm.ask("You locate people in a drawing. Coordinates are fractions of the width (x) and height (y), 0 at "
                      "the top-left.", "The picture shows these people:\n"
                      + "\n".join(f"- {n}: {looks.get(n, '')}" for n in who)
                      + "\nFor each, give the centre of the mouth and the y of the top of the head.",
                      SPOTS, role="writer", images=[picture(cid, p["id"], "clean")], max_tokens=1500)
    except Exception:   # no places: the bubbles go in the top band, the owner drags them
        return {}
    out = {}
    for s in got.get("spots", []):
        if s.get("who") in who:
            out[s["who"]] = (int(float(s["mouth_x"]) * W), int(float(s["mouth_y"]) * H), int(float(s["head_top_y"]) * H))
    return out


def _size(said: str, wrap: int) -> tuple[int, int]:
    from PIL import Image, ImageDraw, ImageFont

    d = ImageDraw.Draw(Image.new("RGB", (8, 8)))
    f = ImageFont.truetype(FONT_B, 40)
    rows = _wrap(d, said, f, wrap)
    return int(max(d.textlength(r, font=f) for r in rows) + 88), len(rows) * 50 + 60


def _faces(spots: dict) -> list[tuple[int, int, int, int]]:
    """A box around each located head (from the top of the head to below the chin), padded."""
    out = []
    for mx, my, top in spots.values():
        hh = max(60, (my - top) * 1.5)
        out.append((int(mx - hh * .75), int(top - 20), int(mx + hh * .75), int(my + hh * .45)))
    return out


def place(lines: list[dict], spots: dict, wrap: int) -> list[list[int]]:
    """[cx, cy, tx, ty] per line: the free spot nearest to just above the speaker's head that covers no face and no
    earlier bubble (the owner, 2026-12-14: "Chữ che mặt r"); the tail reaches towards the mouth."""
    faces = _faces(spots)
    taken: list[tuple[int, int, int, int]] = []
    out = []
    hit = lambda b, o, pad: b[0] < o[2] + pad and o[0] < b[2] + pad and b[1] < o[3] + pad and o[1] < b[3] + pad
    for k, l in enumerate(lines):
        bw, bh = _size(l["said"], wrap)
        mx, my, top = spots.get(l["who"], (W // 2, H // 2, 140 + k * 260 + 260))
        want = (mx, top - 50 - bh // 2)
        best = None
        for cy in range(bh // 2 + 14, H - bh // 2 - 14, 12):
            for cx in range(bw // 2 + 14, W - bw // 2 - 13, 12):
                box = (cx - bw // 2, cy - bh // 2, cx + bw // 2, cy + bh // 2)
                if any(hit(box, f, 10) for f in faces) or any(hit(box, t, 18) for t in taken):
                    continue
                d = (cx - want[0]) ** 2 + (cy - want[1]) ** 2 * 1.4 + (60000 if cy > my else 0)   # rather above than below
                if best is None or d < best[0]:
                    best = (d, cx, cy, box)
        if best is None:   # no free room: top band, the owner drags it
            cx, cy = min(max(bw // 2 + 14, mx), W - bw // 2 - 14), bh // 2 + 14 + k * (bh + 20)
            box = (cx - bw // 2, cy - bh // 2, cx + bw // 2, cy + bh // 2)
        else:
            _, cx, cy, box = best
        taken.append(box)
        out.append([int(cx), int(cy), int(mx), int(my)])
    return out


# ------------------------------------------------------------------ the finished picture
def _wrap(draw, text, font, width):
    rows, cur = [], ""
    for w in text.split():
        t = f"{cur} {w}".strip()
        if draw.textlength(t, font=font) <= width or not cur:
            cur = t
        else:
            rows.append(cur)
            cur = w
    return rows + [cur] if cur else rows or [""]


def bubbles(im, lines: list[dict], layout: list, wrap: int = WRAP):
    """Comic speech bubbles: white, a dark outline, the words centred, a tail reaching towards the speaker's mouth.
    No names: the tail says who speaks. Drawn at twice the size and shrunk, for smooth edges."""
    from PIL import Image, ImageDraw, ImageFont

    S = 2
    big = im.resize((im.width * S, im.height * S), Image.LANCZOS)
    d = ImageDraw.Draw(big)
    f = ImageFont.truetype(FONT_B, 40 * S)
    ink, paper, lw = (25, 20, 18), (255, 255, 255), 4 * S
    for k, l in enumerate(lines):
        spot = layout[k] if layout and k < len(layout) else (W // 2, 140 + k * 240, W // 2, H // 2)
        cx, cy, tx, ty = [v * S for v in spot]
        rows = _wrap(d, l["said"], f, wrap * S)
        bw = max(d.textlength(r, font=f) for r in rows) + 2 * 44 * S
        bh = len(rows) * 50 * S + 2 * 30 * S
        x0 = min(max(14 * S, cx - bw / 2), big.width - bw - 14 * S)
        y0 = min(max(14 * S, cy - bh / 2), big.height - bh - 14 * S)
        x1, y1 = x0 + bw, y0 + bh
        mx, my = (x0 + x1) / 2, (y0 + y1) / 2
        dx, dy = tx - mx, ty - my
        n = max(1.0, (dx * dx + dy * dy) ** 0.5)
        reach = max(20 * S, min(n - min(bw, bh) / 2 - 10 * S, 110 * S))
        ex, ey = mx + dx / n * (min(bw, bh) / 2 - 8 * S), my + dy / n * (min(bw, bh) / 2 - 8 * S)
        tip = (ex + dx / n * reach, ey + dy / n * reach)
        px, py = -dy / n * 26 * S, dx / n * 26 * S
        r = min(bh / 2, 60 * S)
        d.polygon([(ex + px, ey + py), (ex - px, ey - py), tip], fill=ink)
        d.rounded_rectangle((x0, y0, x1, y1), r, fill=ink)
        d.polygon([(ex + px * .72, ey + py * .72), (ex - px * .72, ey - py * .72),
                   (tip[0] - dx / n * lw * 1.6, tip[1] - dy / n * lw * 1.6)], fill=paper)
        d.rounded_rectangle((x0 + lw, y0 + lw, x1 - lw, y1 - lw), r - lw, fill=paper)
        for i, row in enumerate(rows):
            d.text((mx - d.textlength(row, font=f) / 2, y0 + 26 * S + i * 50 * S), row, font=f, fill=ink)
    return big.resize(im.size, Image.LANCZOS)


def render(cid: int, pid: str) -> Path:
    from PIL import Image

    p = load(cid, pid)
    im = bubbles(Image.open(picture(cid, pid, "clean")).convert("RGB").resize((W, H)), p["lines"], p.get("layout") or [],
                 p.get("wrap") or WRAP)
    wm = brand.file(cid)
    if wm.exists():   # the channel's mark, set over Flow's sparkle
        m = Image.open(wm).convert("RGBA")
        m.thumbnail((140, 140))
        mx, my = p.get("mark") or (W - 110, H - 110)
        im.paste(m, (min(W - m.width - 6, max(6, mx - m.width // 2)), min(H - m.height - 6, max(6, my - m.height // 2))), m)
    out = picture(cid, pid)
    im.save(out, quality=93)
    return out


# ------------------------------------------------------------------ posting
def publish(cid: int, pid: str) -> dict:
    """The owner approved: a photo post with its status on the channel's Facebook Page."""
    from .pipeline import facebook as F

    p = load(cid, pid)
    if p.get("fb"):
        raise PostError("Bài này đã đăng Facebook rồi.")
    if not picture(cid, pid).exists():
        raise PostError("Bài chưa có ảnh.")
    page = F.page(cid)
    if not page or not page.get("page_id"):
        raise PostError("Kênh chưa kết nối Facebook Page (trang Nhân sự).")
    img = picture(cid, pid)
    r = F.call("POST", f"{page['page_id']}/photos", {"caption": p["status"], "published": "true"}, token=page["token"],
               files={"source": (img.name, img.read_bytes())}, kind="publish", cid=cid)
    post_id = r.get("post_id") or r.get("id")
    p.update(fb={"id": post_id, "url": f"https://www.facebook.com/{post_id}", "at": time.time()}, state="posted", error="")
    return save(cid, p)


def remove(cid: int, pid: str) -> None:
    """A draft the owner throws away: moved to posts/_bin (never deleted)."""
    d = folder(cid, pid)
    if (_busy.get(f"{cid}/{pid}")):
        raise PostError("Bài này đang được vẽ.")
    b = _root(cid) / "_bin"
    b.mkdir(parents=True, exist_ok=True)
    d.replace(b / pid)
