"""The paper look of the explainers' maps (channel setting `map_look`: "paper"). The owner, 2026-12-22, sent a Reel of one
paper map under a travelling camera: "kiểu Vox này cũng hay, áp dụng cho kênh tiếng Nhật thì tốt".

What makes it: ONE printed map (hatched land, ruled sea, water lines along the coast), black ink and ONE colour; the
place the story is about is inked in from below; names are typed on yellow strips, the title on a torn note, figures cut
out letter by letter; what matters gets a circle drawn by hand; the paper never lies quite still.

Only the clothes of geomap.py's map: its box, lanes, stops, flight and timing are used as they are. This module gives the
CSS laid over geomap.CSS, the elements added to a card, and the script that fills and moves them."""
from __future__ import annotations

from pathlib import Path

INK, PAPER, NOTE, SPOT = "#1b1a18", "#e9e5da", "#f6f2e7", "#eeb01f"
# faces for the title (a book face) and the hand-written words, the first that is on this machine; else the video's own
FACES = {"ja": {"book": ("yumindb.ttf", "BIZ-UDMinchoM.ttc"), "hand": ("UDDigiKyokashoN-B.ttc", "UDDigiKyokashoN-R.ttc")},
         "": {"book": ("georgiab.ttf", "timesbd.ttf"), "hand": ("segoeprb.ttf", "comicbd.ttf")}}

CSS = f"""
@font-face {{ font-family: VFBook; src: url(assets/fonts/book.ttf); }}
@font-face {{ font-family: VFHand; src: url(assets/fonts/hand.ttf); }}
.paper.stage {{ background: {PAPER} url(assets/paper.jpg) 50% 50% / cover; }}
.paper .relief, .paper .far, .paper .tint, .paper .vig, .paper .globe, .paper .rflow, .paper .ring, .paper .bar {{ display: none; }}
.paper .w {{ fill: none; stroke-linejoin: round; }}
.paper .wi {{ stroke: rgba(27,26,24,.5); }}
.paper .wp {{ stroke: {PAPER}; }}
.paper .landp {{ fill: {PAPER}; }}
.paper .gr {{ fill: none; stroke: rgba(27,26,24,.42); stroke-width: calc(var(--u) * 1.3); stroke-dasharray: calc(var(--u) * 12) calc(var(--u) * 9); }}
.paper .coast {{ stroke: {INK}; stroke-width: calc(var(--u) * 2.8); stroke-linejoin: round; filter: none; }}
.paper .border {{ stroke: rgba(27,26,24,.6); stroke-width: calc(var(--u) * 1.6); stroke-dasharray: calc(var(--u) * 9) calc(var(--u) * 6); }}
.paper .hotland {{ fill: {SPOT}; stroke: {INK}; stroke-width: calc(var(--u) * 3.4); }}
.paper .rglow {{ stroke: {PAPER}; stroke-width: calc(var(--u) * 13); filter: none; }}
.paper .rline {{ stroke: {INK}; stroke-width: calc(var(--u) * 5); }}
.paper .was {{ stroke: {INK}; }}
.paper .sig {{ fill: {SPOT}; stroke: {INK}; stroke-width: .35; }}
.paper .ship .hull {{ fill: #fffdf6; stroke: {INK}; stroke-width: 2.4; }}
.paper .ship .deck {{ fill: #77736a; }}
.paper .ship .pipe {{ stroke: {INK}; }}
.paper .ship .brdg {{ fill: {SPOT}; stroke: {INK}; }}
.paper .ship .wake {{ fill: rgba(27,26,24,.14); }}
.paper .stop {{ width: calc(var(--u) * 18); height: calc(var(--u) * 18); margin: calc(var(--u) * -9) 0 0 calc(var(--u) * -9); background: {INK}; border: calc(var(--u) * 3) solid {NOTE}; box-shadow: none; }}
.paper .stop.hot {{ background: {INK}; box-shadow: none; }}
.paper .circ {{ fill: none; stroke: {INK}; stroke-width: calc(var(--u) * 4.5); stroke-linecap: round; }}
.paper .old {{ background: {INK}; border: none; width: calc(var(--u) * 10); height: calc(var(--u) * 10); margin: calc(var(--u) * -5) 0 0 calc(var(--u) * -5); opacity: .6; }}
.paper .olbl {{ font-family: VFBook, serif; color: rgba(27,26,24,.75); text-shadow: 0 0 calc(var(--u) * 5) {PAPER}, 0 0 calc(var(--u) * 5) {PAPER}, 0 0 calc(var(--u) * 9) {PAPER}; letter-spacing: .1em; }}
.paper .lead {{ stroke: {INK}; }}
.paper .lead.hot {{ stroke: {INK}; }}
.paper .lbl {{ padding: calc(var(--u) * 5) calc(var(--u) * 14); background: {SPOT}; color: {INK}; border: none; border-radius: 0; font-family: VFBody, sans-serif; font-size: calc(var(--u) * 30);
  letter-spacing: .06em; box-shadow: 0 0 0 calc(var(--u) * 3) {NOTE}, 0 calc(var(--u) * 5) calc(var(--u) * 7) rgba(27,26,24,.35); }}
.paper .lbl.hot {{ background: {INK}; color: {SPOT}; }}
.paper .hdr {{ left: 3.6%; top: 4.2%; max-width: 60%; filter: drop-shadow(0 calc(var(--u) * 7) calc(var(--u) * 9) rgba(27,26,24,.34)); }}
.paper .tbox {{ position: relative; background: {NOTE} url(assets/paper.jpg) 20% 30% / 180%; border: none; padding: calc(var(--u) * 34) calc(var(--u) * 44) calc(var(--u) * 26) calc(var(--u) * 34); transform: rotate(-.6deg); }}
.paper .title {{ font-family: VFBook, serif; font-weight: 700; font-size: calc(var(--u) * 56); color: {INK}; line-height: 1.22; }}
.paper .title .c {{ opacity: 0; }}
.paper .sub {{ font-family: VFHand, VFBody, sans-serif; font-size: calc(var(--u) * 36); color: {INK}; margin-top: calc(var(--u) * 8); transform: rotate(-1.4deg); transform-origin: 0 50%; }}
.paper .sub span {{ background: linear-gradient(transparent 62%, rgba(238,176,31,.85) 62%, rgba(238,176,31,.85) 92%, transparent 92%); }}
.paper .fig {{ position: absolute; left: 0; top: calc(var(--u) * -6); background: {SPOT}; color: {INK}; font-size: calc(var(--u) * 21); font-weight: 700; padding: calc(var(--u) * 3) calc(var(--u) * 12); letter-spacing: .12em; }}
.paper .src {{ background: {NOTE}; color: rgba(27,26,24,.82); border-radius: 0; }}
.paper .note {{ background: none; box-shadow: none; padding: 0; display: flex; gap: calc(var(--u) * 3); font-size: calc(var(--u) * 58); filter: drop-shadow(0 calc(var(--u) * 5) calc(var(--u) * 5) rgba(27,26,24,.4)); }}
.paper .tile {{ display: inline-block; padding: calc(var(--u) * 2) calc(var(--u) * 9); line-height: 1.25; font-family: VFHead, sans-serif; }}
.paper .tile.b {{ font-family: VFBook, serif; }}
.paper .grain {{ position: absolute; inset: -4%; background: url(assets/paper.jpg) 50% 50% / cover; mix-blend-mode: multiply; opacity: .5; }}
"""


def defs(k: int, u: float) -> str:
    """The printed patterns: ruled sea, hatched land, the dots of the one colour."""
    return (f'<defs><pattern id="seap{k}" width="{64 * u:.2f}" height="{13 * u:.2f}" patternUnits="userSpaceOnUse">'
            f'<path d="M0 {6 * u:.2f} Q {16 * u:.2f} {3.4 * u:.2f} {32 * u:.2f} {6 * u:.2f} T {64 * u:.2f} {6 * u:.2f}" fill="none" stroke="{INK}" stroke-opacity=".34" stroke-width="{1.15 * u:.2f}"/></pattern>'
            f'<pattern id="landp{k}" width="{17 * u:.2f}" height="{17 * u:.2f}" patternUnits="userSpaceOnUse" patternTransform="rotate(-62)">'
            f'<path d="M0 {8 * u:.2f} H {17 * u:.2f}" stroke="{INK}" stroke-opacity=".26" stroke-width="{1.2 * u:.2f}"/></pattern>'
            f'<pattern id="dotp{k}" width="{7 * u:.2f}" height="{7 * u:.2f}" patternUnits="userSpaceOnUse" patternTransform="rotate(45)">'
            f'<circle cx="{3.5 * u:.2f}" cy="{3.5 * u:.2f}" r="{1.5 * u:.2f}" fill="{INK}" fill-opacity=".34"/></pattern></defs>')


def under(k: int, u: float) -> str:
    """What lies under the coastline: the sea, three water lines along every shore, the land."""
    water = "".join(f'<path class="w wi" stroke-width="{a * u:.2f}"/><path class="w wp" stroke-width="{(a - 2.2) * u:.2f}"/>' for a in (54, 35, 18))
    return (defs(k, u) + f'<rect class="sea" fill="url(#seap{k})" x="-400%" y="-400%" width="900%" height="900%"/>{water}<path class="landp"/><path class="landh" fill="url(#landp{k})"/><path class="gr"/>')


# called by geomap's card(): `ready` as soon as the shapes are there, `play` where the timeline is built
SCRIPT = r"""
function paperReady(box, d, k, fpath, land, hotShape, U, W, H, B) {
  const q = (s) => box.querySelector(s), qa = (s) => box.querySelectorAll(s);
  // the land as filled ground: a speck of an island wound the wrong way round means "all the world but it" to d3 and
  // covered the whole sea with land
  if (!TOPO._ground) TOPO._ground = {type: "MultiPolygon", coordinates: land.features.flatMap(f => f.geometry.type === "Polygon" ? [f.geometry.coordinates] : f.geometry.coordinates)
    .filter(p => d3.geoArea({type: "Polygon", coordinates: p}) < 6)};
  const shape = fpath(TOPO._ground);
  qa(".w, .landp, .landh").forEach(p => p.setAttribute("d", shape));
  const span = B.lon1 - B.lon0, step = [1, 2, 5, 10, 15, 30].find(s => span / s <= 9) || 30;
  q(".gr").setAttribute("d", fpath(d3.geoGraticule().step([step, step]).extent([[-180, -85], [180, 85.1]])()));
  const dots = q(".hotdots"); dots.setAttribute("d", q(".hotland").getAttribute("d") || "");
  // the title typed letter by letter, the figure cut out of papers
  const ti = q(".title"); if (ti) ti.innerHTML = [...ti.textContent].map(c => `<span class="c">${c === " " ? "&nbsp;" : c}</span>`).join("");
  const sb = q(".sub"); if (sb) sb.innerHTML = `<span>${sb.innerHTML}</span>`;
  const nt = q(".note");
  if (nt) {
    const kinds = [["#1b1a18", "#eeb01f"], ["#f6f2e7", "#1b1a18"], ["#1b1a18", "#f6f2e7"], ["#eeb01f", "#1b1a18"], ["#f6f2e7", "#1b1a18"]];
    nt.innerHTML = [...d.note].map((c, i) => { const [bg, fg] = kinds[(i * 2 + d.note.length) % 5], r = ((i * 37) % 9 - 4) * 0.9, y = ((i * 53) % 7 - 3) * U;
      return c === " " ? `<span style="width:${10 * U}px"></span>` : `<span class="tile ${i % 3 === 1 ? "b" : ""}" style="background:${bg};color:${fg};transform:rotate(${r}deg) translateY(${y}px)">${c}</span>`; }).join("");
  }
}
// a circle drawn by hand round a place: not quite closed, not quite round
function paperCircle(box, x, y, r) {
  const pts = [];
  for (let i = 0; i <= 26; i++) { const a = -2.2 + i / 26 * 6.75, m = 1 + 0.05 * Math.sin(a * 2.3) - 0.012 * i / 4; pts.push([x + Math.cos(a) * r * 1.22 * m, y + Math.sin(a) * r * m]); }
  const p = document.createElementNS("http://www.w3.org/2000/svg", "path");
  p.setAttribute("class", "circ"); 
  p.setAttribute("d", pts.slice(1, -1).reduce((o, a, i) => { const b = pts[i + 2]; return o + ` Q ${a[0]} ${a[1]} ${(a[0] + b[0]) / 2} ${(a[1] + b[1]) / 2}`; }, `M ${pts[0][0]} ${pts[0][1]}`));
  box.querySelector(".leads").append(p);
  const L = p.getTotalLength(); p.style.strokeDasharray = L + " " + L; return [p, L];
}
function paperHot(box, H) {   // the ground's colour, inked in from below: the clip's rectangle and its ends
  const r = box.querySelector(".hotclip rect"); let b = {y: 0, height: H, x: 0, width: 0};
  try { b = box.querySelector(".hotland").getBBox(); } catch (e) {}
  const y0 = Math.max(-H, b.y - 6), y1 = Math.min(2 * H, b.y + b.height + 6);
  r.setAttribute("x", b.x - 10); r.setAttribute("width", b.width + 20); r.setAttribute("y", y0); r.setAttribute("height", y1 - y0);
  return [r, y0, y1];
}
"""


def texture(w: int, h: int, out: Path) -> None:
    """A sheet of printed paper: fibres, a few soft stains, two folds, a little darker toward the edges."""
    import numpy as np
    from PIL import Image

    rng = np.random.default_rng(7)
    a = np.zeros((h, w), np.float32)
    for size, amp in ((1, 3.2), (3, 3.0), (60, 2.6), (260, 3.0)):
        n = rng.normal(0, 1, (max(2, h // size), max(2, w // size))).astype(np.float32)
        im = Image.fromarray(n).resize((w, h), Image.BICUBIC)
        a += amp * np.asarray(im)
    y, x = np.mgrid[0:h, 0:w].astype(np.float32)
    for c, along, other in ((0.34, x, w), (0.67, x, w), (0.5, y, h)):   # folds: a dark hair beside a light one
        t = along - c * other
        a += -7 * np.exp(-(t / 1.6) ** 2) + 5 * np.exp(-((t - 4) / 3.0) ** 2)
    r = np.sqrt(((x - w / 2) / (w / 2)) ** 2 + ((y - h / 2) / (h / 2)) ** 2)
    a -= 9 * np.clip(r - 0.75, 0, 1) ** 1.5
    base = np.array([233, 229, 218], np.float32)
    out.parent.mkdir(parents=True, exist_ok=True)
    Image.fromarray(np.clip(base + a[..., None] * np.array([1, 1, 1.08], np.float32), 0, 255).astype(np.uint8)).save(out, quality=90)


def dress(project: Path, w: int, h: int, lang: str) -> None:
    """The look's own files put into a map's project."""
    import shutil

    texture(w, h, project / "assets" / "paper.jpg")
    fonts = project / "assets" / "fonts"
    for name, files in (FACES.get(lang) or FACES[""]).items():
        src = next((p for f in files if (p := Path("C:/Windows/Fonts") / f).exists()), None)
        src = src or fonts / ("head.ttf" if name == "book" else "body.ttf")
        if src.exists():   # (of a .ttc collection the browser takes the first face)
            shutil.copyfile(src, fonts / f"{name}.ttf")
