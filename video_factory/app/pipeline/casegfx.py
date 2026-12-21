"""True-crime graphics for the case channels (owner, 2026-12-21: "triển hết, nhất là bảng điều tra có hiệu ứng, từng
chương có hiệu ứng, có đường đo, có gạch chéo, có ghim"), drawn by the same HyperFrames + GSAP renderer as motion.py:

    case_board     the investigation board: cork, pinned cards (silhouettes - never a real face), red strings between
                   people with a tag on each, a red X over who was cleared, stamps, a slow push toward the focus. A
                   board later in the video keeps what the earlier one had: only what is new is pinned, strung, crossed.
    case_doc       a document on the desk (newspaper, police report, verdict, letter): typed line by line, one line
                   marked in yellow, names under black bars, a stamp at the end
    case_timeline  dates along a line, drawn one by one, the current one lit; a counter rolled up under it
    case_phone     a phone: messages popping in (typing dots first) or a call log with a missed call in red
    case_testimony two statements side by side that do not agree, the clash between them
    chapter_file   a chapter's way in: a case folder slides in, its cover opens on the chapter's number and title

Kept here (motion.py registers them): CSS, markup and tweens per kind. Every visible word comes from the scene's spec, in
the channel's language. Nothing here may stop a video: a spec that cannot be drawn is no graphic (motion.py's rules).
"""
from __future__ import annotations

import hashlib
import html
from pathlib import Path

KINDS = ("case_board", "case_doc", "case_timeline", "case_phone", "case_testimony")
FRAMES = {"case_board": 270, "case_doc": 240, "case_timeline": 240, "case_phone": 240, "case_testimony": 210,
          "chapter_file": 126}
FILE_STAMP = {"en": "Case file", "ro": "Dosar", "pl": "Akta sprawy", "de": "Akte", "vi": "Hồ sơ", "es": "Expediente",
              "fr": "Dossier", "it": "Fascicolo", "pt": "Processo", "ja": "捜査資料", "ko": "수사 기록", "zh": "案卷"}
# photographic surfaces drawn once on the 4090 (owner, 2026-12-21: "bảng điều tra cần đẹp thì bảo 4090 vẽ cho"),
# shipped with the app; a kind without its picture keeps the CSS surface
TEXTURES = {"case_board": ("cork",), "case_doc": ("desk", "paper"), "chapter_file": ("folder",)}
TEX_DIR = Path(__file__).resolve().parents[1] / "static" / "case"


def texture(name: str) -> Path | None:
    p = TEX_DIR / f"{name}.jpg"
    return p if p.exists() else None


def textures_sig() -> str:
    return ";".join(f"{p.name}:{p.stat().st_size}" for p in sorted(TEX_DIR.glob("*.jpg"))) if TEX_DIR.exists() else ""


def copy_textures(kind: str, assets: Path) -> None:
    import shutil

    for name in TEXTURES.get(kind, ()):
        if texture(name):
            shutil.copyfile(texture(name), assets / f"{name}.jpg")


def _tx(name: str) -> str:
    return " tex" if texture(name) else ""


ROLES = ("victim", "suspect", "witness", "police", "other")


def _e(s) -> str:
    return html.escape(str(s or ""), quote=True)


def _tilt(name: str, span: float = 4.0) -> float:
    """A card's own small tilt, the same every time it is pinned (seeded by the name)."""
    h = int(hashlib.sha1(str(name).encode("utf-8")).hexdigest()[:6], 16)
    return round((h % 1000) / 1000 * 2 * span - span, 2)


# ------------------------------------------------------------------ the board
SLOTS = {
    1: [(50, 52)],
    2: [(30, 52), (70, 52)],
    3: [(20, 52), (50, 46), (80, 52)],
    4: [(25, 34), (75, 34), (25, 76), (75, 76)],
    5: [(18, 34), (50, 30), (82, 34), (32, 76), (68, 76)],
    6: [(17, 33), (50, 31), (83, 33), (17, 76), (50, 78), (83, 76)],
    7: [(13, 33), (38, 30), (62, 30), (87, 33), (24, 77), (50, 78), (76, 77)],
    8: [(13, 33), (38, 30), (62, 30), (87, 33), (13, 77), (38, 78), (62, 78), (87, 77)],
}
CARD_W, CARD_H = 12.2, 27.0   # a card, in % of the frame's width and height
PIN_DY = 0.5   # the pin, % below the card's top


def board_layout(people: list[dict]) -> list[tuple[float, float]]:
    n = max(1, min(8, len(people)))
    return SLOTS[n][: len(people)]


def _silhouette(role: str) -> str:
    """Head and shoulders, no face: the board shows who, never what they look like (a real person's face is never drawn)."""
    fill = {"victim": "#2b2f36", "suspect": "#1d2026", "police": "#27313f"}.get(role, "#30353d")
    return (f'<svg class="sil" viewBox="0 0 100 100" preserveAspectRatio="xMidYMax meet"><rect width="100" height="100" fill="#c9c3b6"/>'
            f'<circle cx="50" cy="40" r="19" fill="{fill}"/><path d="M12 100 C14 72 30 63 50 63 C70 63 86 72 88 100 Z" fill="{fill}"/></svg>')


def _board(v: dict) -> str:
    people = [p for p in (v.get("people") or []) if isinstance(p, dict) and str(p.get("name") or "").strip()][:8]
    slots = board_layout(people)
    pos = {}
    cards = []
    for p, (cx, cy) in zip(people, slots):
        name, role = str(p["name"]).strip(), str(p.get("role") or "other")
        role = role if role in ROLES else "other"
        pos[name.lower()] = (cx, cy)
        cls = ["card", f"r-{role}", "new" if p.get("is_new") else "old"]
        if name.lower() == str(v.get("focus") or "").strip().lower():
            cls.append("focus")
        cross = ""
        if p.get("crossed"):
            cls.append("crossed")
            cross = ('<svg class="xx" viewBox="0 0 100 100" preserveAspectRatio="none">'
                     f'<path class="x1 {"now" if p.get("cross_now") else "was"}" d="M10 14 L90 86" pathLength="100"/>'
                     f'<path class="x2 {"now" if p.get("cross_now") else "was"}" d="M90 12 L12 88" pathLength="100"/></svg>')
        stamp = f'<div class="stamp {"now" if p.get("stamp_now") else "was"}">{_e(p.get("stamp"))}</div>' if p.get("stamp") else ""
        tag = f'<div class="tag">{_e(p.get("tag"))}</div>' if p.get("tag") else ""
        cards.append(f'<div class="{" ".join(cls)}" style="left:{cx - CARD_W / 2:.2f}%; top:{cy - CARD_H / 2:.2f}%; --r:{_tilt(name)}deg">'
                     f'<div class="ring"></div><div class="paper"><div class="ph">{_silhouette(role)}</div>'
                     f'<div class="nm{" long" if len(name) > 15 else ""}">{_e(name)}</div>{tag}</div>{cross}{stamp}<div class="pin"></div></div>')
    strings, tags, placed = [], [], []
    for k, ln in enumerate(v.get("links") or []):
        if not isinstance(ln, dict):
            continue
        a, b = pos.get(str(ln.get("a") or "").strip().lower()), pos.get(str(ln.get("b") or "").strip().lower())
        if not a or not b or a == b:
            continue
        ax, ay = a[0] * 19.2, (a[1] - CARD_H / 2 + PIN_DY) * 10.8
        bx, by = b[0] * 19.2, (b[1] - CARD_H / 2 + PIN_DY) * 10.8
        mx, my = (ax + bx) / 2, (ay + by) / 2 + abs(bx - ax) * 0.10 + 18   # a string sags between its pins
        state = "new" if ln.get("is_new") else "old"
        strings.append(f'<path class="str {state}" d="M{ax:.1f} {ay:.1f} Q{mx:.1f} {my:.1f} {bx:.1f} {by:.1f}" pathLength="100"/>')
        if ln.get("label"):
            def at(u: float) -> tuple[float, float]:
                return (((1 - u) ** 2 * ax + 2 * (1 - u) * u * mx + u ** 2 * bx) / 19.2,
                        ((1 - u) ** 2 * ay + 2 * (1 - u) * u * my + u ** 2 * by) / 10.8)

            def clear(x: float, y: float) -> bool:
                return all(not (abs(x - cx) < CARD_W / 2 + 4 and abs(y - cy) < CARD_H / 2 + 3) for cx, cy in pos.values()) \
                    and all(abs(x - ox) > 7 or abs(y - oy) > 4 for ox, oy in placed)
            tx, ty = next((p for p in (at(u) for u in (0.5, 0.4, 0.6, 0.3, 0.7, 0.22, 0.78)) if clear(*p)), at(0.5))
            placed.append((tx, ty))
            tags.append(f'<div class="ltag {state}" style="left:{tx:.2f}%; top:{ty:.2f}%; --r:{_tilt(ln.get("label"), 6)}deg">{_e(ln.get("label"))}</div>')
    fx, fy = pos.get(str(v.get("focus") or "").strip().lower(), (50, 52))
    note = (f'<div class="note"><div class="nlab">{_e(v.get("label"))}</div><div class="ntit">{_e(v.get("title"))}</div></div>'
            if v.get("title") or v.get("label") else "")
    return (f'<div class="cork{_tx("cork")}"></div><div class="bd" data-fx="{fx:.1f}" data-fy="{fy:.1f}">'
            f'<svg class="strings" viewBox="0 0 1920 1080" preserveAspectRatio="none">{"".join(strings)}</svg>'
            f'{"".join(cards)}{"".join(tags)}</div>{note}<div class="vig"></div>')


BOARD_CSS = """
.cork { position: absolute; inset: 0; background-color: #8a5a2e;
  background-image: radial-gradient(rgba(40,20,5,.35) 1px, transparent 1.6px), radial-gradient(rgba(255,220,170,.18) 1px, transparent 1.8px),
    radial-gradient(ellipse at 50% 40%, rgba(255,214,150,.28) 0%, rgba(0,0,0,0) 60%), linear-gradient(180deg, #94643a, #6d4422);
  background-size: calc(var(--u) * 7) calc(var(--u) * 7), calc(var(--u) * 11) calc(var(--u) * 11), 100% 100%, 100% 100%;
  background-position: 0 0, calc(var(--u) * 3) calc(var(--u) * 4), 0 0, 0 0; }
.cork.tex { background: url(assets/cork.jpg) center / cover no-repeat; }
.bd { position: absolute; inset: 0; }
.strings { position: absolute; inset: 0; width: 100%; height: 100%; overflow: visible; z-index: 1; }
.str { fill: none; stroke: #c1121f; stroke-width: 5; stroke-linecap: round; stroke-dasharray: 100; stroke-dashoffset: 0;
  filter: drop-shadow(0 4px 3px rgba(0,0,0,.45)); }
.card { position: absolute; width: 12.2%; height: 27%; transform: rotate(var(--r)); z-index: 2; }
.paper { position: absolute; inset: 0; background: #f3eee3; padding: 5.5% 5.5% 0; box-sizing: border-box;
  box-shadow: 0 calc(var(--u) * 12) calc(var(--u) * 22) rgba(0,0,0,.5); }
.ph { width: 100%; height: 66%; overflow: hidden; }
.sil { width: 100%; height: 100%; display: block; }
.nm { font-family: VFHead, sans-serif; font-weight: 900; color: #1b1b1b; font-size: calc(var(--u) * 27); line-height: 1.08; margin-top: 5%;
  text-align: center; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
.nm.long { white-space: normal; font-size: calc(var(--u) * 22); max-height: 2.2em; margin-top: 3%; }
.ph { transition: none; }
.tag { margin: 3% auto 0; width: fit-content; max-width: 96%; padding: calc(var(--u) * 2) calc(var(--u) * 10); font-size: calc(var(--u) * 19); font-weight: 800;
  letter-spacing: .06em; text-transform: uppercase; color: #fff; background: #6c757d; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
.r-victim .tag { background: #9d0208; } .r-suspect .tag { background: #e85d04; } .r-witness .tag { background: #1d6fa5; } .r-police .tag { background: #343a40; }
.pin { position: absolute; left: 50%; top: 0.5%; width: calc(var(--u) * 30); height: calc(var(--u) * 30); margin-left: calc(var(--u) * -15); margin-top: calc(var(--u) * -14);
  border-radius: 50%; background: radial-gradient(circle at 35% 30%, #ff8a8a 0%, #e01e37 38%, #7a0010 100%); z-index: 5;
  box-shadow: calc(var(--u) * 4) calc(var(--u) * 7) calc(var(--u) * 6) rgba(0,0,0,.55); }
.r-witness .pin { background: radial-gradient(circle at 35% 30%, #9fd3ff 0%, #1d6fa5 40%, #082a45 100%); }
.r-police .pin { background: radial-gradient(circle at 35% 30%, #f1f1f1 0%, #8d99ae 40%, #2b2d42 100%); }
.ring { position: absolute; inset: -5%; border: calc(var(--u) * 5) solid #ffd23f; border-radius: calc(var(--u) * 6); opacity: 0;
  box-shadow: 0 0 calc(var(--u) * 30) rgba(255,210,63,.75); }
.xx { position: absolute; inset: 2%; width: 96%; height: 96%; overflow: visible; z-index: 4; }
.xx path { fill: none; stroke: #d00000; stroke-width: 7; stroke-linecap: round; stroke-dasharray: 100; opacity: .92; }
.xx path.now { stroke-dashoffset: 100; }   /* drawn by the tween; a scaling-free stroke broke the dash and showed it at once */
.crossed .paper { filter: grayscale(.6) brightness(.86); }
.stamp { position: absolute; left: 4%; right: 4%; top: 38%; text-align: center; transform: rotate(-14deg); z-index: 4;
  font-family: VFHead, sans-serif; font-weight: 900; font-size: calc(var(--u) * 30); letter-spacing: .08em; text-transform: uppercase; color: #c1121f;
  border: calc(var(--u) * 5) solid #c1121f; padding: calc(var(--u) * 4) 0; background: rgba(243,238,227,.25); mix-blend-mode: multiply; }
.ltag { position: absolute; transform: translate(-50%, -50%) rotate(var(--r)); z-index: 4; background: #fffbea; color: #222; padding: calc(var(--u) * 5) calc(var(--u) * 14);
  font-family: VFHead, sans-serif; font-weight: 800; font-size: calc(var(--u) * 24); white-space: nowrap; box-shadow: 0 calc(var(--u) * 5) calc(var(--u) * 10) rgba(0,0,0,.4); }
.note { position: absolute; left: 2.5%; top: 3.5%; width: 21%; min-height: 13%; padding: calc(var(--u) * 16) calc(var(--u) * 20); box-sizing: border-box; z-index: 6;
  background: linear-gradient(180deg, #ffe680, #ffd84d); transform: rotate(-3deg); box-shadow: 0 calc(var(--u) * 10) calc(var(--u) * 18) rgba(0,0,0,.45); color: #222; }
.nlab { font-weight: 800; font-size: calc(var(--u) * 22); letter-spacing: .12em; text-transform: uppercase; color: #8a1c1c; }
.ntit { font-family: VFHead, sans-serif; font-weight: 900; font-size: calc(var(--u) * 32); line-height: 1.12; margin-top: calc(var(--u) * 6); }
.vig { position: absolute; inset: 0; background: radial-gradient(ellipse at 50% 45%, rgba(0,0,0,0) 45%, rgba(0,0,0,.62) 100%); z-index: 9; }"""

BOARD_JS = """
const bd = q(".bd")[0];
gsap.set(bd, { transformOrigin: bd.dataset.fx + "% " + bd.dataset.fy + "%" });
tl.fromTo(bd, { scale: 1.0, rotation: -0.4 }, { scale: 1.09, rotation: 0.3, duration: 8.6, ease: "sine.inOut" }, t);
tl.fromTo(q(".cork, .bd"), { opacity: 0 }, { opacity: 1, duration: 0.45, ease: "power1.out" }, t);
tl.fromTo(q(".note"), { opacity: 0, y: -40, rotation: -12 }, { opacity: 1, y: 0, rotation: -3, duration: 0.55, ease: "back.out(1.8)" }, t + 0.25);
const fresh = q(".card.new");
fresh.forEach((c, n) => {
  const at = t + 0.6 + n * 0.38;
  tl.fromTo(c, { opacity: 0, y: -60, scale: 1.12 }, { opacity: 1, y: 0, scale: 1, duration: 0.5, ease: "power3.out" }, at);
  tl.fromTo(c.querySelector(".pin"), { scale: 2.2, y: -26, opacity: 0 }, { scale: 1, y: 0, opacity: 1, duration: 0.32, ease: "bounce.out" }, at + 0.32);
});
let at = t + 0.8 + fresh.length * 0.38;
q(".str.new").forEach((s, n) => { tl.fromTo(s, { strokeDashoffset: 100 }, { strokeDashoffset: 0, duration: 0.6, ease: "power2.inOut" }, at + n * 0.42); });
q(".ltag.new").forEach((g, n) => { tl.fromTo(g, { opacity: 0, scale: 0.6 }, { opacity: 1, scale: 1, duration: 0.35, ease: "back.out(2)" }, at + 0.45 + n * 0.42); });
at += Math.max(1, q(".str.new").length) * 0.42 + 0.4;
q(".card").forEach((c) => {
  const x = c.querySelectorAll(".xx path.now");
  if (x.length) {
    tl.fromTo(x[0], { strokeDashoffset: 100 }, { strokeDashoffset: 0, duration: 0.3, ease: "power2.in" }, at);
    tl.fromTo(x[1], { strokeDashoffset: 100 }, { strokeDashoffset: 0, duration: 0.3, ease: "power2.in" }, at + 0.32);
    tl.fromTo(c.querySelector(".paper"), { filter: "grayscale(0) brightness(1)" }, { filter: "grayscale(.6) brightness(.86)", duration: 0.5 }, at + 0.2);
    at += 0.75;
  }
  const st = c.querySelector(".stamp.now");
  if (st) { tl.fromTo(st, { opacity: 0, scale: 2.4 }, { opacity: 1, scale: 1, duration: 0.28, ease: "power4.in" }, at); at += 0.5; }
});
const f = q(".card.focus .ring")[0];
if (f) { tl.fromTo(f, { opacity: 0, scale: 1.1 }, { opacity: 1, scale: 1, duration: 0.4, ease: "power2.out" }, Math.min(at, t + 6.2));
  tl.to(f, { opacity: 0.45, duration: 0.5, ease: "sine.inOut", yoyo: true, repeat: 3 }, Math.min(at, t + 6.2) + 0.45); }"""


# ------------------------------------------------------------------ the document
def _doc(v: dict) -> str:
    style = str(v.get("doc_type") or "report")
    style = style if style in ("newspaper", "report", "verdict", "letter") else "report"
    redact = [str(w).strip() for w in (v.get("redact") or []) if str(w or "").strip()]
    lines = [str(x) for x in (v.get("lines") or []) if str(x or "").strip()][:6]
    try:
        hi = int(v.get("highlight"))
    except (TypeError, ValueError):
        hi = -1
    rows = []
    for n, ln in enumerate(lines):
        text = _e(ln)
        for w in sorted(redact, key=len, reverse=True):
            text = text.replace(_e(w), f'<span class="rd">{_e(w)}<i></i></span>')
        rows.append(f'<div class="ln{" hi" if n == hi else ""}"><span class="mk"></span><span class="tx">{text}</span></div>')
    head = (f'<div class="mast">{_e(v.get("head"))}</div><div class="dline">{_e(v.get("date"))}</div>' if style == "newspaper"
            else f'<div class="dhead">{_e(v.get("head"))}</div><div class="dline">{_e(v.get("date"))}</div>')
    stamp = f'<div class="dsw"><div class="dstamp">{_e(v.get("stamp"))}</div></div>' if v.get("stamp") else ""
    # every line on one line: the type is as big as the longest line lets it be (a wrapped line lost its end, typed)
    longest = max((len(x) for x in lines), default=20)
    fs = max(20.0, min(34.0 if style != "newspaper" else 36.0, 1560.0 / max(longest, 1)))
    return (f'<div class="desk{_tx("desk")}"></div><div class="dwrap" data-hi="{max(hi, 0)}" data-n="{len(lines)}"><div class="sheet s-{style}{_tx("paper")}" style="--fs:{fs:.1f}">{head}'
            f'<div class="rule"></div><div class="lines">{"".join(rows)}</div>{stamp}<div class="fill"><i></i><i></i></div></div></div><div class="vig"></div>')


DOC_CSS = """
.desk { position: absolute; inset: 0; background: radial-gradient(ellipse at 50% 30%, #5b3a22 0%, #2a170b 70%, #140a04 100%); }
.desk.tex { background: url(assets/desk.jpg) center / cover no-repeat; }
.sheet.tex { background: url(assets/paper.jpg) center / cover no-repeat; }
.dwrap { position: absolute; inset: 0; }
.sheet { position: absolute; left: 22%; right: 22%; top: 7%; bottom: -6%; background: #f6f1e4; box-sizing: border-box; padding: 4.2% 5% 0;
  box-shadow: 0 calc(var(--u) * 30) calc(var(--u) * 60) rgba(0,0,0,.65); color: #1e1e1e;
  background-image: linear-gradient(rgba(0,0,0,.025) 1px, transparent 1px); background-size: 100% calc(var(--u) * 46); }
.s-newspaper { background-color: #ece6d6; }
.mast { font-family: Georgia, 'Times New Roman', serif; font-weight: 900; font-size: calc(var(--u) * 74); text-align: center; letter-spacing: .02em; }
.dhead { font-family: VFHead, sans-serif; font-weight: 900; font-size: calc(var(--u) * 46); text-align: center; text-transform: uppercase; letter-spacing: .08em; }
.dline { text-align: center; font-size: calc(var(--u) * 24); color: #555; margin-top: calc(var(--u) * 8); }
.rule { height: calc(var(--u) * 4); background: #1e1e1e; margin: calc(var(--u) * 16) 0 calc(var(--u) * 26); }
.s-newspaper .rule { height: calc(var(--u) * 7); border-bottom: calc(var(--u) * 2) solid #1e1e1e; background: transparent; border-top: calc(var(--u) * 2) solid #1e1e1e; }
.ln { position: relative; font-family: 'Courier New', Courier, monospace; font-size: calc(var(--u) * var(--fs)); line-height: 1.38; margin-bottom: calc(var(--u) * 14);
  white-space: nowrap; width: fit-content; }
.s-newspaper .ln { font-family: Georgia, 'Times New Roman', serif; }
.s-newspaper .ln:first-child { font-weight: 900; font-size: calc(var(--u) * var(--fs) * 1.3); line-height: 1.15; white-space: normal; width: auto; }
.tx { position: relative; z-index: 1; }
.mk { position: absolute; left: -1%; right: -1%; top: 8%; bottom: 4%; background: #ffe14d; opacity: .85; transform-origin: 0 50%; transform: scaleX(0); z-index: 0; mix-blend-mode: multiply; }
.rd { position: relative; display: inline-block; }
.rd i { position: absolute; left: -3%; right: -3%; top: 12%; bottom: 8%; background: #111; transform-origin: 0 50%; transform: scaleX(0); }
.dsw { display: flex; justify-content: flex-end; margin-top: calc(var(--u) * 30); padding-right: 4%; }
.dstamp { transform: rotate(-12deg); font-family: VFHead, sans-serif; font-weight: 900; font-size: calc(var(--u) * 58);
  letter-spacing: .08em; text-transform: uppercase; color: #b5121b; border: calc(var(--u) * 7) solid #b5121b; padding: calc(var(--u) * 6) calc(var(--u) * 26); mix-blend-mode: multiply; opacity: 0; }
.vig { position: absolute; inset: 0; background: radial-gradient(ellipse at 50% 45%, rgba(0,0,0,0) 50%, rgba(0,0,0,.55) 100%); }
/* the rest of the page: more text too small to read (columns on a newspaper), so the sheet is never half empty */
.fill { display: flex; gap: 5%; margin-top: calc(var(--u) * 34); height: calc(var(--u) * 900); opacity: .55; }
.fill i { flex: 1; background: repeating-linear-gradient(180deg, #8d8a82 0 calc(var(--u) * 9), transparent calc(var(--u) * 9) calc(var(--u) * 26)); }
.sheet:not(.s-newspaper) .fill i + i { display: none; }
.sheet:not(.s-newspaper) .fill { opacity: .3; }"""

DOC_JS = """
const w = q(".dwrap")[0], hiRow = q(".ln")[+w.dataset.hi];
tl.fromTo(q(".desk"), { opacity: 0 }, { opacity: 1, duration: 0.4 }, t);
tl.fromTo(q(".sheet"), { y: "60%", rotation: -6, opacity: 0 }, { y: "0%", rotation: -1.2, opacity: 1, duration: 0.8, ease: "power3.out" }, t + 0.1);
gsap.set(w, { transformOrigin: "50% " + (25 + 5 * +w.dataset.n) + "%" });   // the middle of what is written, the stamp kept in sight
tl.fromTo(w, { scale: 1 }, { scale: 1.1, duration: 7.2, ease: "sine.inOut" }, t + 0.6);
let at = t + 0.9;
q(".ln").forEach((ln) => {
  const tx = ln.querySelector(".tx"), d = Math.min(1.1, 0.25 + tx.textContent.length * 0.018);
  tl.fromTo(tx, { clipPath: "inset(0 100% 0 0)" }, { clipPath: "inset(0 0% 0 0)", duration: d, ease: "steps(" + Math.max(6, Math.round(tx.textContent.length / 2)) + ")" }, at);
  at += d + 0.12;
});
if (hiRow) tl.fromTo(hiRow.querySelector(".mk"), { scaleX: 0 }, { scaleX: 1, duration: 0.6, ease: "power2.inOut" }, at + 0.1);
q(".rd i").forEach((b, n) => tl.fromTo(b, { scaleX: 0 }, { scaleX: 1, duration: 0.25, ease: "power2.out" }, at + 0.5 + n * 0.18));
tl.fromTo(q(".dstamp"), { opacity: 0, scale: 2.6 }, { opacity: 0.92, scale: 1, duration: 0.3, ease: "power4.in" }, at + 1.2);"""


# ------------------------------------------------------------------ the timeline
def _timeline(v: dict, odo) -> str:
    evs = [e for e in (v.get("events") or []) if isinstance(e, dict) and (e.get("date") or e.get("label"))][:6]
    n = max(1, len(evs))
    try:
        now = int(v.get("now"))
    except (TypeError, ValueError):
        now = n - 1
    now = max(0, min(n - 1, now))
    xs = [10 + 80 * (k / (n - 1) if n > 1 else 0.5) for k in range(n)]
    items = "".join(f'<div class="ev {"up" if k % 2 == 0 else "dn"}{" now" if k == now else ""}" style="left:{x:.2f}%">'
                    f'<div class="dot"></div><div class="lbl"><div class="dt">{_e(e.get("date"))}</div><div class="tt">{_e(e.get("label"))}</div></div></div>'
                    for k, (e, x) in enumerate(zip(evs, xs)))
    c = v.get("counter") if isinstance(v.get("counter"), dict) else {}
    counter = (f'<div class="cnt"><div class="cnum odo">{odo(str(c.get("display") or ""))}</div><div class="clab">{_e(c.get("label"))}</div></div>'
               if c.get("display") else "")
    return (f'<div class="tlbg"></div><div class="thdr"><div class="ttl">{_e(v.get("title"))}</div></div>'
            f'<div class="track{" withc" if counter else ""}" data-now="{xs[now]:.2f}"><div class="axis"></div><div class="fill"></div>{items}</div>{counter}')


TIMELINE_CSS = """
.tlbg { position: absolute; inset: 0; background: radial-gradient(circle at 50% 35%, #2a1418 0%, #0d0709 70%); }
.thdr { position: absolute; left: 6%; right: 6%; top: 7%; text-align: center; }
.ttl { font-family: VFHead, sans-serif; font-weight: 900; font-size: calc(var(--u) * 54); color: #fff; opacity: 0; }
.track { position: absolute; left: 0; right: 0; top: 52%; height: 0; }
.track.withc { top: 44%; }
.axis, .fill { position: absolute; left: 6%; right: 6%; height: calc(var(--u) * 6); margin-top: calc(var(--u) * -3); border-radius: calc(var(--u) * 3); }
.axis { background: rgba(255,255,255,.18); transform-origin: 0 50%; }
.fill { background: linear-gradient(90deg, #ffd23f, #e63946); transform-origin: 0 50%; transform: scaleX(0); }
.ev { position: absolute; top: 0; width: 0; }
.dot { position: absolute; width: calc(var(--u) * 30); height: calc(var(--u) * 30); left: calc(var(--u) * -15); top: calc(var(--u) * -15); border-radius: 50%;
  background: #1a0d10; border: calc(var(--u) * 6) solid #ffd23f; box-sizing: border-box; transform: scale(0); }
.ev.now .dot { background: #e63946; border-color: #fff; box-shadow: 0 0 calc(var(--u) * 30) #e63946; }
.lbl { position: absolute; left: calc(var(--u) * -190); width: calc(var(--u) * 380); text-align: center; opacity: 0; }
.up .lbl { bottom: calc(var(--u) * 34); } .dn .lbl { top: calc(var(--u) * 34); }
.dt { font-family: VFHead, sans-serif; font-weight: 900; font-size: calc(var(--u) * 44); color: #ffd23f; }
.tt { font-size: calc(var(--u) * 36); line-height: 1.25; color: #e8e3e4; margin-top: calc(var(--u) * 6); }
.ev.now .dt { color: #ff5a67; } .ev.now .tt { color: #fff; font-weight: 700; }
.cnt { position: absolute; left: 0; right: 0; bottom: 8%; text-align: center; opacity: 0; }
.cnum { font-family: VFHead, sans-serif; font-weight: 900; font-size: calc(var(--u) * 120); color: #fff; justify-content: center; }
.clab { font-family: VFHead, sans-serif; font-weight: 800; font-size: calc(var(--u) * 36); color: #ffd23f; letter-spacing: .06em; }
.dg { display: inline-block; height: 1.12em; line-height: 1.12em; overflow: hidden; vertical-align: bottom; }
.strip { display: flex; flex-direction: column; } .strip span { display: block; height: 1.12em; line-height: 1.12em; text-align: center; }
.odo { display: inline-flex; align-items: flex-end; white-space: nowrap; line-height: 1.12em; } .odo .ch { display: inline-block; height: 1.12em; line-height: 1.12em; }"""

TIMELINE_JS = """
tl.fromTo(q(".tlbg"), { opacity: 0 }, { opacity: 1, duration: 0.4 }, t);
tl.fromTo(q(".ttl"), { opacity: 0, y: 22 }, { opacity: 1, y: 0, duration: 0.5, ease: "power3.out" }, t + 0.15);
tl.fromTo(q(".axis"), { scaleX: 0 }, { scaleX: 1, duration: 0.7, ease: "power3.inOut" }, t + 0.3);
const evs = q(".ev"), nowx = +q(".track")[0].dataset.now;
evs.forEach((e, n) => {
  const at = t + 0.9 + n * 0.55;
  tl.fromTo(e.querySelector(".dot"), { scale: 0 }, { scale: 1, duration: 0.35, ease: "back.out(2.6)" }, at);
  tl.fromTo(e.querySelector(".lbl"), { opacity: 0, y: e.classList.contains("up") ? 18 : -18 }, { opacity: 1, y: 0, duration: 0.4, ease: "power2.out" }, at + 0.1);
  if (e.classList.contains("now")) {
    tl.fromTo(q(".fill"), { scaleX: 0 }, { scaleX: (nowx - 6) / 88, duration: 0.5 + n * 0.55, ease: "power1.inOut" }, t + 0.9);
    tl.to(e.querySelector(".dot"), { scale: 1.35, duration: 0.45, ease: "sine.inOut", yoyo: true, repeat: 5 }, at + 0.4);
  }
});
const cnt = q(".cnt")[0];
if (cnt) { const at = t + 1.2 + evs.length * 0.55;
  tl.fromTo(cnt, { opacity: 0, y: 30 }, { opacity: 1, y: 0, duration: 0.5, ease: "power3.out" }, at);
  q(".cnt .strip").forEach((s, n, all) => tl.fromTo(s, { yPercent: 0 }, { yPercent: -5 * +s.dataset.i, duration: 1.4 + 0.12 * (all.length - n), ease: "power1.out" }, at + 0.1)); }"""


# ------------------------------------------------------------------ the phone
def _phone(v: dict) -> str:
    mode = "calls" if str(v.get("mode")) == "calls" else "sms"
    rows = []
    for it in (v.get("items") or [])[:6]:
        if not isinstance(it, dict):
            continue
        if mode == "sms":
            side = "out" if str(it.get("side")) == "out" else "in"
            rows.append(f'<div class="msg {side}">' + ('<div class="typing"><i></i><i></i><i></i></div>' if side == "in" else "")
                        + f'<div class="bub">{_e(it.get("text"))}</div><div class="mt">{_e(it.get("time"))}</div></div>')
        else:
            miss = " miss" if it.get("missed") else ""
            rows.append(f'<div class="call{miss}"><div class="ci">{"✕" if miss else "✆"}</div><div class="cw"><div class="cn">{_e(it.get("who"))}</div>'
                        f'<div class="cd">{_e(it.get("dur"))}</div></div><div class="ct">{_e(it.get("time"))}</div></div>')
    return (f'<div class="pbg"></div><div class="pside"><div class="plab">{_e(v.get("label"))}</div><div class="ptit">{_e(v.get("title"))}</div></div>'
            f'<div class="phone"><div class="scr"><div class="ptop">{_e(v.get("owner"))}</div><div class="plist {mode}">{"".join(rows)}</div></div></div>')


PHONE_CSS = """
.pbg { position: absolute; inset: 0; background: radial-gradient(circle at 70% 45%, #16202e 0%, #070a10 70%); }
.pside { position: absolute; left: 5%; top: 30%; width: 40%; }
.plab { font-weight: 800; letter-spacing: .14em; text-transform: uppercase; font-size: calc(var(--u) * 26); color: #ff5a67; opacity: 0; }
.ptit { font-family: VFHead, sans-serif; font-weight: 900; font-size: calc(var(--u) * 62); line-height: 1.12; color: #fff; margin-top: calc(var(--u) * 14); opacity: 0; }
.phone { position: absolute; left: 50%; top: 4%; width: calc(var(--u) * 640); height: 92%; border-radius: calc(var(--u) * 64); background: #0b0b0d;
  border: calc(var(--u) * 12) solid #2a2c31; box-sizing: border-box; box-shadow: 0 calc(var(--u) * 40) calc(var(--u) * 90) rgba(0,0,0,.7); }
.scr { position: absolute; inset: calc(var(--u) * 14); border-radius: calc(var(--u) * 48); background: #f2f3f5; overflow: hidden; }
.ptop { height: calc(var(--u) * 110); background: #e5e7eb; display: flex; align-items: flex-end; justify-content: center; padding-bottom: calc(var(--u) * 16); box-sizing: border-box;
  font-family: VFHead, sans-serif; font-weight: 800; font-size: calc(var(--u) * 40); color: #111; }
.plist { padding: calc(var(--u) * 22); display: flex; flex-direction: column; gap: calc(var(--u) * 14); }
.msg { display: flex; flex-direction: column; max-width: 86%; opacity: 0; }
.msg.out { align-self: flex-end; align-items: flex-end; } .msg.in { align-self: flex-start; }
.bub { padding: calc(var(--u) * 14) calc(var(--u) * 20); border-radius: calc(var(--u) * 26); font-size: calc(var(--u) * 44); line-height: 1.25; color: #111; background: #fff;
  box-shadow: 0 calc(var(--u) * 2) calc(var(--u) * 4) rgba(0,0,0,.12); }
.msg.out .bub { background: #2f7cf6; color: #fff; }
.mt { font-size: calc(var(--u) * 26); color: #888; margin: calc(var(--u) * 4) calc(var(--u) * 8) 0; }
.typing { display: flex; gap: calc(var(--u) * 8); padding: calc(var(--u) * 16) calc(var(--u) * 20); background: #fff; border-radius: calc(var(--u) * 26); width: fit-content; }
.typing i { width: calc(var(--u) * 12); height: calc(var(--u) * 12); border-radius: 50%; background: #9aa0a6; display: block; }
.call { display: flex; align-items: center; gap: calc(var(--u) * 22); background: #fff; border-radius: calc(var(--u) * 24); padding: calc(var(--u) * 22) calc(var(--u) * 24); opacity: 0; }
.ci { width: calc(var(--u) * 72); height: calc(var(--u) * 72); border-radius: 50%; background: #2a9d8f; color: #fff; display: flex; align-items: center; justify-content: center; font-size: calc(var(--u) * 38); }
.call.miss .ci { background: #e63946; } .call.miss .cn { color: #e63946; }
.cw { flex: 1; } .cn { font-family: VFHead, sans-serif; font-weight: 800; font-size: calc(var(--u) * 42); color: #111; } .cd { font-size: calc(var(--u) * 30); color: #777; }
.ct { font-size: calc(var(--u) * 34); color: #555; font-weight: 700; }"""

PHONE_JS = """
tl.fromTo(q(".pbg"), { opacity: 0 }, { opacity: 1, duration: 0.4 }, t);
tl.fromTo(q(".phone"), { y: "70%", rotation: 6, opacity: 0 }, { y: "0%", rotation: 0, opacity: 1, duration: 0.8, ease: "power3.out" }, t + 0.1);
tl.fromTo(q(".plab"), { opacity: 0, x: -20 }, { opacity: 1, x: 0, duration: 0.4 }, t + 0.5);
tl.fromTo(q(".ptit"), { opacity: 0, y: 24 }, { opacity: 1, y: 0, duration: 0.5, ease: "power3.out" }, t + 0.65);
let at = t + 1.1;
q(".msg, .call").forEach((m) => {
  const ty = m.querySelector(".typing"), b = m.querySelectorAll(".bub, .mt");
  if (ty) { tl.fromTo(m, { opacity: 0 }, { opacity: 1, duration: 0.2 }, at);
    tl.fromTo(ty.querySelectorAll("i"), { y: 0 }, { y: -8, duration: 0.18, ease: "sine.inOut", yoyo: true, repeat: 3, stagger: 0.08 }, at);
    tl.set(ty, { display: "none" }, at + 0.85); tl.fromTo(b, { opacity: 0, scale: 0.8 }, { opacity: 1, scale: 1, duration: 0.3, ease: "back.out(2)", immediateRender: false }, at + 0.85);
    at += 1.35; }
  else { tl.fromTo(m, { opacity: 0, y: 26, scale: 0.92 }, { opacity: 1, y: 0, scale: 1, duration: 0.35, ease: "back.out(2)" }, at); at += 0.7; }
});
q(".call.miss .ci").forEach((c) => tl.to(c, { scale: 1.2, duration: 0.3, yoyo: true, repeat: 5, ease: "sine.inOut" }, at));"""


# ------------------------------------------------------------------ two statements
def _testimony(v: dict) -> str:
    def side(s: dict, k: str) -> str:
        s = s if isinstance(s, dict) else {}
        return (f'<div class="qc {k}"><div class="qm">“</div><div class="qt">{_e(s.get("quote"))}</div>'
                f'<div class="qw">— {_e(s.get("who"))}</div></div>')
    return (f'<div class="tbg"></div><div class="thd">{_e(v.get("title"))}</div>'
            f'<div class="qrow">{side(v.get("left"), "l")}<div class="vs"><div class="vsl"></div><div class="vst">{_e(v.get("clash") or "≠")}</div></div>'
            f'{side(v.get("right"), "r")}</div>')


TESTIMONY_CSS = """
.tbg { position: absolute; inset: 0; background: radial-gradient(circle at 50% 40%, #1d1a22 0%, #08070a 72%); }
.thd { position: absolute; left: 6%; right: 6%; top: 7%; text-align: center; font-family: VFHead, sans-serif; font-weight: 900; font-size: calc(var(--u) * 54); color: #fff; opacity: 0; }
.qrow { position: absolute; left: 4%; right: 4%; top: 20%; bottom: 8%; display: grid; grid-template-columns: 1fr calc(var(--u) * 250) 1fr; align-items: center; }
.qc { position: relative; background: #f3eee3; color: #1b1b1b; padding: calc(var(--u) * 44) calc(var(--u) * 46); box-shadow: 0 calc(var(--u) * 24) calc(var(--u) * 50) rgba(0,0,0,.6); opacity: 0; }
.qc.l { transform: rotate(-1.5deg); } .qc.r { transform: rotate(1.5deg); }
.qm { position: absolute; left: calc(var(--u) * 18); top: calc(var(--u) * -40); font-family: Georgia, serif; font-size: calc(var(--u) * 170); color: #c1121f; line-height: 1; }
.qt { font-family: Georgia, 'Times New Roman', serif; font-size: calc(var(--u) * 54); line-height: 1.35; font-style: italic; }
.qw { margin-top: calc(var(--u) * 28); font-family: VFHead, sans-serif; font-weight: 800; font-size: calc(var(--u) * 38); color: #6b0f1a; }
.vs { position: relative; height: 70%; display: flex; align-items: center; justify-content: center; }
.vsl { position: absolute; top: 0; bottom: 0; left: 50%; width: calc(var(--u) * 6); margin-left: calc(var(--u) * -3); background: linear-gradient(180deg, transparent, #e63946, transparent); transform-origin: 50% 50%; }
.vst { position: relative; background: #e63946; color: #fff; font-family: VFHead, sans-serif; font-weight: 900; font-size: calc(var(--u) * 30); line-height: 1.15; padding: calc(var(--u) * 12) calc(var(--u) * 14);
  text-transform: uppercase; text-align: center; width: calc(var(--u) * 210); box-sizing: border-box; overflow-wrap: anywhere; box-shadow: 0 0 calc(var(--u) * 30) rgba(230,57,70,.6); opacity: 0; }"""

TESTIMONY_JS = """
tl.fromTo(q(".tbg"), { opacity: 0 }, { opacity: 1, duration: 0.4 }, t);
tl.fromTo(q(".thd"), { opacity: 0, y: 20 }, { opacity: 1, y: 0, duration: 0.5, ease: "power3.out" }, t + 0.15);
tl.fromTo(q(".qc.l"), { opacity: 0, x: -80 }, { opacity: 1, x: 0, duration: 0.6, ease: "power3.out" }, t + 0.5);
tl.fromTo(q(".qc.r"), { opacity: 0, x: 80 }, { opacity: 1, x: 0, duration: 0.6, ease: "power3.out" }, t + 2.2);
tl.fromTo(q(".vsl"), { scaleY: 0 }, { scaleY: 1, duration: 0.5, ease: "power3.inOut" }, t + 3.4);
tl.fromTo(q(".vst"), { opacity: 0, scale: 2 }, { opacity: 1, scale: 1, duration: 0.3, ease: "power4.in" }, t + 3.7);
tl.to(q(".vst"), { x: 4, duration: 0.05, yoyo: true, repeat: 7, ease: "none" }, t + 4.0);"""


# ------------------------------------------------------------------ the chapter's case folder
def _chapter_file(v: dict) -> str:
    return (f'<div class="cfdim"></div><div class="folder"><div class="ftab">{_e(v.get("label"))}</div><div class="fin{_tx("folder")}">'
            f'<div class="fnum">{_e(v.get("num"))}</div><div class="ftt">{_e(v.get("title"))}</div></div>'
            f'<div class="fcover{_tx("folder")}"><div class="fstamp">{_e(v.get("stamp"))}</div></div></div>')


CHAPTER_FILE_CSS = """
.cfdim { position: absolute; inset: 0; background: rgba(5,4,3,.72); }
.folder { position: absolute; left: 18%; right: 18%; top: 14%; bottom: 12%; perspective: calc(var(--u) * 1800); }
.ftab { position: absolute; left: 6%; top: calc(var(--u) * -54); height: calc(var(--u) * 58); padding: 0 calc(var(--u) * 30); background: #d9b46a; border-radius: calc(var(--u) * 10) calc(var(--u) * 10) 0 0;
  display: flex; align-items: center; font-family: VFHead, sans-serif; font-weight: 900; font-size: calc(var(--u) * 30); letter-spacing: .1em; text-transform: uppercase; color: #3b2a10; }
.fin { position: absolute; inset: 0; background: #e8d3a2; border-radius: calc(var(--u) * 8); box-shadow: 0 calc(var(--u) * 30) calc(var(--u) * 70) rgba(0,0,0,.7);
  display: flex; flex-direction: column; align-items: center; justify-content: center; padding: 0 8%; box-sizing: border-box; }
.fnum { font-family: VFHead, sans-serif; font-weight: 900; font-size: calc(var(--u) * 150); line-height: 1; color: #8a1c1c; }
.ftt { font-family: VFHead, sans-serif; font-weight: 900; font-size: calc(var(--u) * 76); line-height: 1.12; color: #241a0c; text-align: center; margin-top: calc(var(--u) * 18); }
.fcover { position: absolute; inset: 0; background: linear-gradient(160deg, #d8b468, #c49a4b); border-radius: calc(var(--u) * 8); transform-origin: 50% 0%;
  display: flex; align-items: center; justify-content: center; backface-visibility: hidden; }
.fin.tex { background: url(assets/folder.jpg) center / cover no-repeat; }
.fcover.tex { background: url(assets/folder.jpg) center / cover no-repeat; }
.fstamp { font-family: VFHead, sans-serif; font-weight: 900; font-size: calc(var(--u) * 64); letter-spacing: .12em; text-transform: uppercase; color: #a4161a;
  border: calc(var(--u) * 8) solid #a4161a; padding: calc(var(--u) * 8) calc(var(--u) * 34); transform: rotate(-10deg); mix-blend-mode: multiply; }"""

CHAPTER_FILE_JS = """
tl.fromTo(q(".cfdim"), { opacity: 0 }, { opacity: 1, duration: 0.35 }, t);
tl.fromTo(q(".folder"), { y: "120%", rotation: -4 }, { y: "0%", rotation: -1, duration: 0.6, ease: "power3.out" }, t + 0.05);
tl.fromTo(q(".fstamp"), { opacity: 0, scale: 2.4 }, { opacity: 1, scale: 1, duration: 0.25, ease: "power4.in" }, t + 0.6);
tl.fromTo(q(".fcover"), { rotationX: 0, opacity: 1 }, { rotationX: -100, duration: 0.7, ease: "power2.inOut" }, t + 1.15);
tl.to(q(".fcover"), { opacity: 0, duration: 0.15 }, t + 1.7);   // (its edge stayed over the folder's top, upside down)
tl.fromTo(q(".fnum"), { opacity: 0, scale: 1.5 }, { opacity: 1, scale: 1, duration: 0.45, ease: "back.out(1.8)" }, t + 1.55);
tl.fromTo(q(".ftt"), { opacity: 0, y: 24 }, { opacity: 1, y: 0, duration: 0.5, ease: "power3.out" }, t + 1.75);
tl.to(q(".folder"), { y: "-130%", rotation: 3, duration: 0.5, ease: "power3.in" }, t + 3.55);
tl.to(q(".cfdim"), { opacity: 0, duration: 0.35 }, t + 3.7);"""


CSS = {"case_board": BOARD_CSS, "case_doc": DOC_CSS, "case_timeline": TIMELINE_CSS, "case_phone": PHONE_CSS,
       "case_testimony": TESTIMONY_CSS, "chapter_file": CHAPTER_FILE_CSS}
TWEENS = {"case_board": BOARD_JS, "case_doc": DOC_JS, "case_timeline": TIMELINE_JS, "case_phone": PHONE_JS,
          "case_testimony": TESTIMONY_JS, "chapter_file": CHAPTER_FILE_JS}


def markup(kind: str, v: dict, odo) -> str:
    if kind == "case_board":
        return _board(v)
    if kind == "case_doc":
        return _doc(v)
    if kind == "case_timeline":
        return _timeline(v, odo)
    if kind == "case_phone":
        return _phone(v)
    if kind == "case_testimony":
        return _testimony(v)
    if kind == "chapter_file":
        return _chapter_file(v)
    return ""


# ------------------------------------------------------------------ the boards of one video, kept continuous
def continue_boards(scenes: list[dict]) -> None:
    """A board later in the video shows what the earlier ones had, and animates only what is new: a person pinned
    for the first time, a string not there before, a cross or a stamp put on now. In scene order, in place."""
    seen_p: dict[str, dict] = {}
    seen_l: set[tuple] = set()
    for sc in scenes:
        g = sc.get("graphic")
        if not isinstance(g, dict) or g.get("kind") != "case_board":
            continue
        for p in g.get("people") or []:
            key = str(p.get("name") or "").strip().lower()
            was = seen_p.get(key)
            p["is_new"] = was is None
            p["cross_now"] = bool(p.get("crossed")) and not (was or {}).get("crossed")
            p["stamp_now"] = bool(p.get("stamp")) and (was or {}).get("stamp") != p.get("stamp")
            seen_p[key] = {"crossed": bool(p.get("crossed")), "stamp": p.get("stamp")}
        for ln in g.get("links") or []:
            key = tuple(sorted((str(ln.get("a") or "").strip().lower(), str(ln.get("b") or "").strip().lower())))
            ln["is_new"] = key not in seen_l
            seen_l.add(key)
